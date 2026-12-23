# 표 묶음을 SQLite 한 파일로 지어 캐시에 두고, 질의를 읽기 전용으로 돌린다 — 덱은 바이너리 `decktables` + 업로드 때 잰 파트 기하 · 접촉 쌍, 큰 표는 `meshtables`, 내보내기 보고는 그 JSON
"""설계 docs/02-design/features/deck-odata-1222.design.md §3 · §5.

캐시 자리 · 동시 상한 · 지우기 · 바이너리 거절의 꼴은 표면(`runner/surfmesh`)과 같다 — `<storage>/.cache/odata/<열쇠 앞 둘>/<열쇠>/tables.sqlite`.
열쇠는 덱 지문 · 세션 파일 지문 묶음(인클루드가 바뀌면 다시 짓는다) · 파트 기하 · 접촉 쌍 · 칸 정본(edm.py) · 바이너리다. 쪽을 잇는 표(`$skiptoken`)에
이 열쇠의 앞이 들어 있어, 쪽을 넘기는 사이 덱이 바뀌면 410 으로 끝난다(두 덱의 줄을 섞지 않는다).

덱의 표는 파일이 둘이다 — 카드 표와, 덱만큼 큰 표(절점 · 요소 · 세트 멤버). 큰 쪽은 그 표를 처음 청할 때만 짓는다. 짓기는 청한 요청의 것이 아니라
열쇠마다 하나인 뒷일이고, 요청은 `BUILD_WAIT_S` 까지 기다리다 503 + Retry-After 로 물러난다(앞단이 60초에 끊는다 · 규격의 202 는 받는 쪽이
`Prefer: respond-async` 를 보냈을 때만 쓸 수 있다). 기다리는 이가 없어도 짓기는 끝나고, 다음 요청이 그 결과나 까닭을 받는다.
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
from app.modules.odata.edm import BOOL, DECK, INT, NUM, PARTS, SQL_TYPE, EntitySet, Feed
from app.modules.odata.query import ODataError, Query
from app.runner import confine, surfmesh
from app.runner.binary import run_kooremapper
from app.runner.export_solver import REPORT_FORMAT

log = logging.getLogger(__name__)
BUILD_TIMEOUT_S = 300
BUILD_WAIT_S = 45                  # 요청 하나가 짓기를 기다리는 시간 — 앞단(nginx)의 60초보다 짧게
RETRY_AFTER_S = 30                 # Power Query 는 503 을 이만큼 쉬고 세 번까지 다시 부른다(받아들이는 상한 120초)
MAX_REPORT_BYTES = 64 << 20        # 내보내기 보고 — 사람이 올린 .json 일 수 있고 통째로 읽는다(실물은 수백 KB)
MAX_PAGE_BYTES = 1_000_000         # 한 쪽의 글자 — Microsoft 의 OData 리더는 따로 풀지 않으면 응답 하나를 1 MiB 까지만 읽는다(MaxReceivedMessageSize 기본)
_QUERIES = asyncio.Semaphore(4)
_BUILDS: dict[str, asyncio.Task] = {}   # 열쇠 → 짓는 중이거나, 끝났지만 아무도 결과를 받지 못한 짓기
_BIG = asyncio.Semaphore(1)        # 큰 표는 하나씩 짓는다 — 덱만큼 메모리를 쓰고, 카드 표 · 3D 표면의 자리(surfmesh._SEM)를 막지 않게 따로 센다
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


def contact_pairs(modelmeta: dict | None, contacts: list[dict]) -> tuple[list[dict], list[dict]]:
    """업로드 때 푼 접촉(`modelmeta.connectivity`) → (ContactPairs 의 줄, Notes 에 더할 줄). `contacts` 는 지금 덱의 Contacts 줄이다 — 쌍도 까닭도 남지 않은
    접촉까지 줄 하나씩은 있게 한다."""
    def note(text: str) -> dict:
        return {"kind": "contact_pairs", "text": text}

    c = (modelmeta or {}).get("connectivity")
    if not isinstance(c, dict) or "contact_edges" not in c:
        return [], [note("업로드 때 접촉 쌍을 재지 못한 덱이라 ContactPairs 가 비었습니다")] if contacts else []
    rows, notes = [], []
    names = {p["pid"]: p.get("title") for p in (modelmeta or {}).get("parts") or [] if isinstance(p, dict) and "pid" in p}

    def add(src: dict, kind: str, **cells) -> None:
        rows.append({"contact": src["contact"] + 1, "kind": kind, **{k: src.get(k) for k in ("cid", "type", "title")}, **cells})

    for e in c["contact_edges"]:
        add(e, "pair", **{k: e.get(k) for k in ("a", "a_title", "b", "b_title", "fs")})
    for u in c.get("unresolved_detail") or []:
        add(u, "unresolved", **{k: u.get(k) for k in ("side", "sid", "styp", "why")})
    for s in c.get("single_surface") or []:
        for pid in s.get("pids") or []:
            add(s, "single", a=pid, a_title=names.get(pid))
        i = s["contact"]
        if not s.get("pids") and i < len(contacts) and contacts[i].get("ss_kind") == "all":
            add(s, "all")
    if c.get("contacts_total") != len(contacts):
        notes.append(note(f"업로드 때 잰 접촉은 {c.get('contacts_total')}개, 지금 덱의 접촉은 {len(contacts)}개입니다 — ContactPairs 의 contact 가 Contacts 의 row 와 어긋날 수 있습니다"))
    else:
        cut = bool(c.get("edges_truncated"))
        if cut:
            notes.append(note(f"접촉 쌍이 너무 많아 {len(c['contact_edges']):,}쌍에서 멈췄습니다 — 그 뒤 접촉의 쌍은 ContactPairs 에 없습니다"))
        seen = {r["contact"] for r in rows}
        for i, k in enumerate(contacts):
            if i + 1 not in seen:
                add({"contact": i, **k}, "none", why="쌍의 상한을 넘어 풀지 않았습니다" if cut else "서로 다른 두 파트의 쌍이 없습니다 — 면에 든 파트가 없거나 두 면이 같은 파트입니다")
    rows.sort(key=lambda r: r["contact"])                      # 덱의 접촉 차례 — 같은 접촉 안은 풀린 차례
    return rows, notes


def _tsv(path: Path, es: EntitySet, want: int):
    """`meshtables` 의 표 하나 → 줄. 첫 줄의 칸 이름이 정본(edm.py)과 다르면 멈춘다. 정수는 SQLite 가 칸의 꼴로 바꾸고, 실수만 여기서 읽는다(SQLite 의
    글자 → 실수는 마지막 자리가 어긋날 수 있다)."""
    real = [i for i, c in enumerate(es.cols) if c.type == NUM]
    n = 0
    with path.open(encoding="ascii") as f:
        if f.readline().rstrip("\n").split("\t") != [c.name for c in es.cols]:
            raise ODataError(501, "BinaryMismatch", "이 KooRemapper 바이너리의 표 칸이 이 서버와 다릅니다 — 같은 판의 바이너리를 깔아야 합니다.")
        for line in f:
            v = line.rstrip("\n").split("\t")
            for i in real:
                if v[i]:
                    v[i] = float(v[i])
            n += 1
            yield v
    if n != want:
        raise _failed(f"{es.name} 의 줄 수가 다릅니다({n:,} · {want:,}).")


def _create_big(path: Path, feed: Feed, doc: dict, work: Path) -> None:
    """큰 표 — 한 줄씩 흘려 넣고, 넣은 글은 바로 지운다(디스크에 두 벌이 겹치는 때를 줄인다)."""
    db = sqlite3.connect(path)
    try:
        db.execute("PRAGMA journal_mode=OFF")
        db.execute("PRAGMA synchronous=OFF")
        for es in feed.big(True):
            _table(db, es)
            if es.source in doc and isinstance(doc[es.source], list):
                db.executemany(f'INSERT INTO "{es.name}" VALUES ({", ".join("?" * len(es.cols))})', [[r.get(c.name) for c in es.cols] for r in doc[es.source]])
                continue
            tsv = work / f"t_{es.source}.tsv"
            cells = ", ".join(["NULLIF(?, '')"] * len(es.cols))                # 빈 칸은 null
            db.executemany(f'INSERT INTO "{es.name}" VALUES ({cells})', _tsv(tsv, es, doc[es.source]))
            tsv.unlink()
        db.commit()
    finally:
        db.close()


def _table(db: sqlite3.Connection, es: EntitySet) -> None:
    db.execute(f'CREATE TABLE "{es.name}" (' + ", ".join(f'"{c.name}" {SQL_TYPE[c.type]}' + (" PRIMARY KEY" if c.name == es.key else "") for c in es.cols) + ")")


def _create(path: Path, feed: Feed, doc: dict, metrics: dict[int, dict]) -> None:
    db = sqlite3.connect(path)
    try:
        db.execute("PRAGMA journal_mode=OFF")
        db.execute("PRAGMA synchronous=OFF")
        for es in feed.big(False):
            _table(db, es)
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


def _deck_doc(op: str, deck: Path, work: Path) -> dict:
    cfg = work / "t.yaml"
    cfg.write_text(f"model: {surfmesh.yaml_path(deck)}\noutput: {surfmesh.yaml_path(work / 't')}\n", encoding="utf-8")
    try:
        res = run_kooremapper([op, str(cfg)], cwd=work, decks=[deck], timeout=BUILD_TIMEOUT_S)
    except FileNotFoundError:
        raise ODataError(503, "BinaryMissing", "KooRemapper 바이너리가 없습니다 — 덱 표를 지을 수 없습니다.") from None
    text, js = confine.one_reason((res.stdout or "") + "\n" + (res.stderr or "")), work / f"t_{op}.json"
    if "Unknown command" in text:
        raise ODataError(501, "BinaryTooOld", "이 KooRemapper 바이너리는 덱 표를 모릅니다 — 새 바이너리를 깔아야 합니다.")
    if res.timed_out:
        raise ODataError(504, "Timeout", f"덱 표 짓기가 {BUILD_TIMEOUT_S}초를 넘겼습니다.")
    if res.exit_code != 0 or not js.exists():
        last = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.startswith("===")][-2:]
        raise _failed(" / ".join(last)[-400:] or "까닭 모름")
    doc = json.loads(js.read_text(encoding="utf-8"))
    for n in doc.get("notes") or []:                       # 못 읽은 인클루드의 까닭
        n["text"] = confine.one_reason(n["text"])
    return doc


def _build(feed: Feed, big: bool, path: Path, d: Path, modelmeta: dict | None) -> None:
    work = d / "work"
    shutil.rmtree(work, ignore_errors=True)                # 짓다 죽은 앞 프로세스의 것
    work.mkdir(parents=True)
    try:
        if big:
            _create_big(work / "t.sqlite", feed, _deck_doc("meshtables", path, work), work)
        elif feed is DECK:
            doc = _deck_doc("decktables", path, work)
            pairs, notes = contact_pairs(modelmeta, doc["contacts"])
            doc["contact_pairs"], doc["notes"] = _numbered(pairs), _numbered(doc["notes"] + notes)
            _create(work / "t.sqlite", feed, doc, part_metrics(modelmeta))
        else:
            _create(work / "t.sqlite", feed, _export_doc(path), {})
        (work / "t.sqlite").replace(d / "tables.sqlite")
    except sqlite3.OperationalError as e:                  # 디스크가 찼다 · 쓸 수 없다 — 덱의 탓이 아니다
        log.error("odata table build could not write — %s", e)
        raise ODataError(507, "InsufficientStorage", "서버의 디스크에 덱 표를 쓰지 못했습니다 — 운영자가 저장 자리를 비워야 합니다.") from None
    except (sqlite3.Error, OverflowError) as e:            # 칸에 넣을 수 없는 값(묶음 · 64비트를 넘는 수) — 보고 JSON 은 사람이 올린 것일 수 있다
        log.warning("odata table build failed — %s", e)
        raise _failed("칸의 꼴이 어긋납니다.") from None


def _numbered(rows: list[dict]) -> list[dict]:
    return [{**r, "row": i} for i, r in enumerate(rows, 1)]


async def _make(feed: Feed, big: bool, path: Path, d: Path, modelmeta: dict | None) -> None:
    async with _BIG if big else surfmesh._SEM:             # 카드 표는 표면 · 단면과 같은 자리 둘을 나눠 쓴다
        try:
            await asyncio.to_thread(_build, feed, big, path, d, modelmeta)
        except surfmesh.SurfMeshError as e:
            raise ODataError(e.status, "DeckUnreadable", e.message) from None
        finally:
            shutil.rmtree(d / "work", ignore_errors=True)
    (d / "done.json").write_text("{}", encoding="utf-8")
    surfmesh.prune(keep=d)


async def get_store(feed: Feed, big: bool, path: Path, *, file_sha: str, session_sig: str, modelmeta: dict | None) -> Store:
    """캐시에서 꺼내거나 짓는다 — 같은 열쇠는 한 번만. 기다릴 만큼 기다려도 끝나지 않으면 503 + Retry-After(짓기는 이어진다)."""
    measured = None if big else [part_metrics(modelmeta), (modelmeta or {}).get("connectivity")]
    raw = json.dumps([file_sha, session_sig, measured, [feed.name, [[s.name, [(c.name, c.type) for c in s.cols]] for s in feed.big(big)]], surfmesh._bin_identity()])
    key = hashlib.sha256(raw.encode()).hexdigest()[:40]
    d = surfmesh.cache_root().parent / "odata" / key[:2] / key
    task = _BUILDS.get(key)
    if task is None:
        if (d / "done.json").exists():
            (d / "done.json").touch()
            return Store(d / "tables.sqlite", key)
        task = _BUILDS[key] = asyncio.create_task(_make(feed, big, path, d, modelmeta))
    await asyncio.wait({task}, timeout=BUILD_WAIT_S)       # 이 요청이 끊겨도 짓기는 끊기지 않는다
    if not task.done():
        raise ODataError(503, "Building", "덱 표를 짓고 있습니다 — 잠시 뒤에 다시 부르십시오.", retry_after=RETRY_AFTER_S)
    if _BUILDS.get(key) is task:
        del _BUILDS[key]
    task.result()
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


def _out(es: EntitySet, names: list[str], row: tuple, wide: bool) -> dict:
    """한 줄 — `wide` 면 64비트 정수를 글자로(IEEE754Compatible)."""
    kinds = es.by_name
    return {n: v if v is None else bool(v) if kinds[n].type == BOOL else str(v) if wide and kinds[n].type == INT else v for n, v in zip(names, row)}


def _texts(es: EntitySet, names: list[str], rows: list[tuple], wide: bool) -> list[str]:
    """줄마다 JSON 글 — 한 쪽의 글자 한도에 닿으면 거기서 끊는다(적어도 한 줄). 남은 줄은 다음 쪽이 낸다."""
    out, size = [], 0
    for r in rows:
        t = json.dumps(_out(es, names, r[1:], wide), ensure_ascii=False, separators=(",", ":"))
        size += len(t.encode()) + 1
        if out and size > MAX_PAGE_BYTES:
            break
        out.append(t)
    return out


@dataclass
class Page:
    rows: list[str]                # 줄마다 JSON 글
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


async def page(store: Store, es: EntitySet, q: Query, size: int, wide: bool) -> Page:
    """한 쪽 — 줄 수(`size`)나 글자 한도 가운데 먼저 닿는 데까지. 차례를 주지 않으면 열쇠 차례로 걸어 「열쇠 > 마지막」 으로 잇고(깊은 쪽도 같은 값), 주면 열쇠를 끝에 붙여 자리(OFFSET)로 잇는다."""
    emitted, last = _read_token(q.skiptoken, store) if q.skiptoken is not None else (0, 0)
    room = size if q.top is None else min(size, q.top - emitted)
    order_by = [] if q.order[:1] == [(es.key, False)] else q.order            # 열쇠 오름차순은 차례를 주지 않은 것과 같다
    names = q.select or [c.name for c in es.cols]
    jobs = [(f'SELECT COUNT(*) FROM "{es.name}" WHERE {q.where}', q.params)] if q.count else []
    if room > 0:
        where, params, offset = q.where, list(q.params), q.skip
        if not order_by and emitted:
            where, offset = f'({q.where}) AND "{es.key}" > ?', 0
            params.append(last)
        elif order_by:
            offset += emitted
        order = "".join(f'"{n}" {"DESC" if down else "ASC"}, ' for n, down in order_by)
        cols = ", ".join(f'"{n}"' for n in [es.key, *names])
        jobs.append((f'SELECT {cols} FROM "{es.name}" WHERE {where} ORDER BY {order}"{es.key}" LIMIT ? OFFSET ?', [*params, room + 1, offset]))
    got = await _ask(store, jobs) if jobs else []
    rows = got[-1] if room > 0 else []
    texts = await asyncio.to_thread(_texts, es, names, rows[:max(room, 0)], wide)
    done = emitted + len(texts)
    more = len(rows) > len(texts) > 0 and (q.top is None or done < q.top)
    return Page(texts, got[0][0][0] if q.count else None, f"{store.key[:12]}~{done}~{rows[len(texts) - 1][0]}" if more else None)


async def count(store: Store, es: EntitySet, q: Query) -> int:
    return (await _ask(store, [(f'SELECT COUNT(*) FROM "{es.name}" WHERE {q.where}', q.params)]))[0][0][0]


async def one(store: Store, es: EntitySet, key: int, select: list[str] | None, wide: bool) -> dict | None:
    names = select or [c.name for c in es.cols]
    rows = (await _ask(store, [("SELECT " + ", ".join(f'"{n}"' for n in names) + f' FROM "{es.name}" WHERE "{es.key}" = ?', [key])]))[0]
    return _out(es, names, rows[0], wide) if rows else None
