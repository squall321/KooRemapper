# 표 묶음을 SQLite 한 파일로 지어 캐시에 두고, 질의를 읽기 전용으로 돌린다 — 덱은 바이너리 `decktables` + 업로드 때 잰 파트 기하, 내보내기 보고는 그 JSON
"""설계 docs/02-design/features/deck-odata-1222.design.md §3 · §5.

캐시 자리 · 동시 상한 · 지우기 · 바이너리 거절의 꼴은 표면(`runner/surfmesh`)과 같다 — `<storage>/.cache/odata/<열쇠 앞 둘>/<열쇠>/tables.sqlite`.
열쇠는 덱 지문 · 세션 파일 지문 묶음(인클루드가 바뀌면 다시 짓는다) · 파트 기하 · 칸 정본(edm.py) · 바이너리다. 쪽을 잇는 표(`$skiptoken`)에 이
열쇠의 앞이 들어 있어, 쪽을 넘기는 사이 덱이 바뀌면 410 으로 끝난다(두 덱의 줄을 섞지 않는다).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import shutil
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

from app.config import settings
from app.modules.odata.edm import BOOL, DECK, PARTS, SQL_TYPE, EntitySet, Feed
from app.modules.odata.query import ODataError, Query
from app.runner import surfmesh
from app.runner.binary import run_kooremapper
from app.runner.export_solver import REPORT_FORMAT

log = logging.getLogger(__name__)
BUILD_TIMEOUT_S = 300
MAX_REPORT_BYTES = 64 << 20        # 내보내기 보고 — 사람이 올린 .json 일 수 있고 통째로 읽는다(실물은 수백 KB)
_QUERIES = asyncio.Semaphore(4)
_VM_STEPS = 50_000                 # 이만큼 돌 때마다 시간 한도를 본다


@dataclass
class Store:
    path: Path
    key: str


def _failed(message: str) -> ODataError:
    return ODataError(422, "DeckUnreadable", "덱 표를 짓지 못했습니다 — " + message)


def part_metrics(modelmeta: dict | None) -> dict[int, dict]:
    """업로드 때의 modelmeta 파트 → 표 칸(PID 마다). 잰 것이 없으면 빈 표 — 그 칸은 null 로 간다."""
    out: dict[int, dict] = {}
    for p in (modelmeta or {}).get("parts") or []:
        if not isinstance(p, dict) or not isinstance(p.get("pid"), int):
            continue
        d = {k: p.get(k) for k in ("elem_class", "second_order", "n_elems", "volume", "area_ext", "mass", "mass_reason", "geometry_reason")}
        d["n_nodes"] = p.get("n_node")
        for m in ("min", "max"):
            xyz = p.get(f"bbox_{m}") or (None, None, None)
            d.update({f"bbox_{m}_{a}": v for a, v in zip("xyz", xyz)})
        proj, edge = p.get("proj") or {}, p.get("edge_len") or {}
        d.update({f"proj_{a}": proj.get(a) for a in "xyz"}, edge_min=edge.get("min"), edge_p50=edge.get("p50"), edge_max=edge.get("max"))
        out[p["pid"]] = d
    return out


def _create(path: Path, feed: Feed, doc: dict, metrics: dict[int, dict]) -> None:
    db = sqlite3.connect(path)
    try:
        db.execute("PRAGMA journal_mode=OFF")
        db.execute("PRAGMA synchronous=OFF")
        for es in feed.sets:
            cols = ", ".join(f'"{c.name}" {SQL_TYPE[c.type]}' + (" PRIMARY KEY" if c.name == es.key else "") for c in es.cols)
            db.execute(f'CREATE TABLE "{es.name}" ({cols})')
            rows = doc[es.source]
            if es is PARTS:
                rows = [{**r, **metrics.get(r["pid"], {})} for r in rows]
            db.executemany(f'INSERT INTO "{es.name}" VALUES ({", ".join("?" * len(es.cols))})', [[r.get(c.name) for c in es.cols] for r in rows])
        db.commit()
    finally:
        db.close()


def _export_doc(path: Path) -> dict:
    """솔버 내보내기 보고(`export_solver` 의 JSON) → 표의 줄. 까닭 목록은 한 글로 잇고, 대상 이름을 줄마다 싣는다(대상 넷의 보고를 이어 붙여 견주게)."""
    if path.stat().st_size > MAX_REPORT_BYTES:
        raise ODataError(413, "TooLarge", f"보고 파일이 {MAX_REPORT_BYTES >> 20} MB 를 넘습니다.")
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        if doc["format"] != REPORT_FORMAT or doc["version"] != 1:
            raise ValueError
        return {k: [{**r, "row": i, "target": doc.get("target"), "why": " · ".join(r.get("why") or []) or None}
                    for i, r in enumerate(doc.get(k) or [], 1)] for k in ("keywords", "cards")}
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        raise _failed("솔버 내보내기 보고(export_solver 판 1)가 아닙니다.") from None


def _deck_doc(deck: Path, work: Path) -> dict:
    cfg = work / "t.yaml"
    cfg.write_text(f"model: {surfmesh.yaml_path(deck)}\noutput: {surfmesh.yaml_path(work / 't')}\n", encoding="utf-8")
    try:
        res = run_kooremapper(["decktables", str(cfg)], cwd=work, timeout=BUILD_TIMEOUT_S)
    except FileNotFoundError:
        raise ODataError(503, "BinaryMissing", "KooRemapper 바이너리가 없습니다 — 덱 표를 지을 수 없습니다.") from None
    text, js = (res.stdout or "") + "\n" + (res.stderr or ""), work / "t_decktables.json"
    if "Unknown command" in text:
        raise ODataError(501, "BinaryTooOld", "이 KooRemapper 바이너리는 덱 표를 모릅니다 — 새 바이너리를 깔아야 합니다.")
    if res.timed_out:
        raise ODataError(504, "Timeout", f"덱 표 짓기가 {BUILD_TIMEOUT_S}초를 넘겼습니다.")
    if res.exit_code != 0 or not js.exists():
        last = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.startswith("===")][-2:]
        raise _failed(" / ".join(last)[-400:] or "까닭 모름")
    return json.loads(js.read_text(encoding="utf-8"))


def _build(feed: Feed, path: Path, d: Path, metrics: dict[int, dict]) -> None:
    work = d / "work"
    work.mkdir(parents=True, exist_ok=True)
    doc = _deck_doc(path, work) if feed is DECK else _export_doc(path)
    try:
        _create(work / "t.sqlite", feed, doc, metrics)
    except (sqlite3.Error, OverflowError) as e:            # 칸에 넣을 수 없는 값(묶음 · 64비트를 넘는 수) — 보고 JSON 은 사람이 올린 것일 수 있다
        log.warning("odata table build failed — %s", e)
        raise _failed("칸의 꼴이 어긋납니다.") from None
    (work / "t.sqlite").replace(d / "tables.sqlite")


async def get_store(feed: Feed, path: Path, *, file_sha: str, session_sig: str, modelmeta: dict | None) -> Store:
    """캐시에서 꺼내거나 짓는다 — 같은 열쇠는 한 번만(열쇠마다 잠금), 짓기는 표면 · 단면과 같은 자리 둘을 나눠 쓴다."""
    metrics = part_metrics(modelmeta)
    raw = json.dumps([file_sha, session_sig, metrics, [feed.name, [[s.name, [(c.name, c.type) for c in s.cols]] for s in feed.sets]], surfmesh._bin_identity()])
    key = hashlib.sha256(raw.encode()).hexdigest()[:40]
    d = surfmesh.cache_root().parent / "odata" / key[:2] / key
    async with surfmesh._LOCKS.setdefault("odata:" + key, asyncio.Lock()):
        if (d / "done.json").exists():
            (d / "done.json").touch()
            return Store(d / "tables.sqlite", key)
        async with surfmesh._SEM:
            try:
                await asyncio.to_thread(_build, feed, path, d, metrics)
            except surfmesh.SurfMeshError as e:
                raise ODataError(e.status, "DeckUnreadable", e.message) from None
            finally:
                shutil.rmtree(d / "work", ignore_errors=True)
        (d / "done.json").write_text("{}", encoding="utf-8")
        surfmesh.prune(keep=d)
        return Store(d / "tables.sqlite", key)


def _connect(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro&immutable=1", uri=True)
    db.execute("PRAGMA query_only=ON")
    for name, fn in (("u_lower", str.lower), ("u_upper", str.upper), ("u_trim", str.strip)):
        db.create_function(name, 1, lambda s, fn=fn: None if s is None else fn(str(s)), deterministic=True)
    stop = time.monotonic() + settings.odata_query_timeout_s
    db.set_progress_handler(lambda: time.monotonic() > stop, _VM_STEPS)
    return db


def _run(path: Path, jobs: list[tuple[str, list]]) -> list[list[tuple]]:
    db = _connect(path)
    try:
        return [db.execute(sql, params).fetchall() for sql, params in jobs]
    except sqlite3.OperationalError as e:
        if "interrupted" in str(e):
            raise ODataError(504, "Timeout", f"질의가 {settings.odata_query_timeout_s:g}초를 넘겨 멈췄습니다 — $filter 를 좁히십시오.") from None
        raise
    finally:
        db.close()


async def _ask(store: Store, jobs: list[tuple[str, list]]) -> list[list[tuple]]:
    async with _QUERIES:
        return await asyncio.to_thread(_run, store.path, jobs)


def _out(es: EntitySet, names: list[str], row: tuple) -> dict:
    return {n: (bool(v) if v is not None and es.by_name[n].type == BOOL else v) for n, v in zip(names, row)}


@dataclass
class Page:
    rows: list[dict]
    total: int | None
    next_token: str | None


def _read_token(token: str, store: Store) -> tuple[int, int]:
    """쪽 표 `<열쇠 앞 12>~<낸 줄 수>~<마지막 열쇠 값>` → (낸 줄 수, 마지막 열쇠 값)."""
    parts = token.split("~")
    try:
        head, emitted, last = parts[0], int(parts[1]), int(parts[2])
        ok = len(parts) == 3 and 0 < emitted < 2 ** 62 and -(2 ** 63) <= last < 2 ** 63
    except (ValueError, IndexError):
        ok = False
    if not ok:
        raise ODataError(400, "BadRequest", "$skiptoken 을 읽지 못했습니다 — 응답이 준 @odata.nextLink 를 그대로 쓰십시오.")
    if head != store.key[:12]:
        raise ODataError(410, "Gone", "쪽을 넘기는 사이 덱이 바뀌었습니다 — 처음부터 다시 받으십시오.")
    return emitted, last


async def page(store: Store, es: EntitySet, q: Query, size: int) -> Page:
    """한 쪽. 차례를 주지 않으면 열쇠 차례로 걸어 「열쇠 > 마지막」 으로 잇고(깊은 쪽도 같은 값), 주면 열쇠를 끝에 붙여 자리(OFFSET)로 잇는다."""
    emitted, last = _read_token(q.skiptoken, store) if q.skiptoken is not None else (0, 0)
    room = size if q.top is None else min(size, q.top - emitted)
    names = q.select or [c.name for c in es.cols]
    jobs = [(f'SELECT COUNT(*) FROM "{es.name}" WHERE {q.where}', q.params)] if q.count else []
    if room > 0:
        where, params, offset = q.where, list(q.params), q.skip
        if not q.order and emitted:
            where, offset = f'({q.where}) AND "{es.key}" > ?', 0
            params.append(last)
        elif q.order:
            offset += emitted
        order = "".join(f'"{n}" {"DESC" if down else "ASC"}, ' for n, down in q.order)
        cols = ", ".join(f'"{n}"' for n in [es.key, *names])
        jobs.append((f'SELECT {cols} FROM "{es.name}" WHERE {where} ORDER BY {order}"{es.key}" LIMIT ? OFFSET ?', [*params, room + 1, offset]))
    got = await _ask(store, jobs) if jobs else []
    rows = got[-1] if room > 0 else []
    done = emitted + min(len(rows), max(room, 0))
    more = len(rows) > room > 0 and (q.top is None or done < q.top)
    rows = rows[:max(room, 0)]
    return Page([_out(es, names, r[1:]) for r in rows], got[0][0][0] if q.count else None,
                f"{store.key[:12]}~{done}~{rows[-1][0]}" if more else None)


async def count(store: Store, es: EntitySet, q: Query) -> int:
    return (await _ask(store, [(f'SELECT COUNT(*) FROM "{es.name}" WHERE {q.where}', q.params)]))[0][0][0]


async def one(store: Store, es: EntitySet, key: int, select: list[str] | None) -> dict | None:
    names = select or [c.name for c in es.cols]
    rows = (await _ask(store, [("SELECT " + ", ".join(f'"{n}"' for n in names) + f' FROM "{es.name}" WHERE "{es.key}" = ?', [key])]))[0]
    return _out(es, names, rows[0]) if rows else None
