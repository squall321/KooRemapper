from __future__ import annotations

import asyncio
import json
import logging
import shutil
import sys
from collections import OrderedDict
from pathlib import Path
from types import SimpleNamespace
from typing import Optional

import ulid
from sqlalchemy import Text, case, cast, func, literal_column, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ImpactReport, Job, Session, SessionFile, User
from app.modules.auto import services as auto_svc
from app.shared import visibility as vis
from app.runner.kfile_inspect import inspect_kfile
from app.runner.kfile_modelmeta import run_modelmeta
from app.shared import storage

logger = logging.getLogger(__name__)


async def create_session(
    db: AsyncSession, user_id: int, name: str, description: str | None, visibility: str | None = None,
    derived_from: dict | None = None,
) -> Session:
    """visibility 를 주지 않으면 모델 기본(private) — 사람이 만드는 길(REST · MCP)만 같은 그룹을 넘긴다(내부가 만드는 세션은 넓히지 않는다)."""
    sid = ulid.new().str
    row = Session(
        id=sid,
        user_id=user_id,
        name=name,
        description=description,
        storage_path=storage.session_rel_dir(user_id, sid),
    )
    if visibility:
        row.visibility = visibility
    if derived_from:
        row.derived_from = derived_from
    db.add(row)
    await db.commit()
    await db.refresh(row)
    storage.ensure_session_dir(user_id, sid)
    return row


async def list_sessions(db: AsyncSession, viewer: User) -> list[tuple[Session, int]]:
    """내 세션 + 내가 볼 수 있는 공개 세션(회사·부서·팀).

    예전에는 user_id 로만 걸렀다. 그러면 조직이 공개해 둔 레퍼런스 모델도 안 보이고,
    게이트웨이 서비스 계정으로 조회하는 심의는 아무것도 못 본다.
    """
    rows = (
        await db.execute(
            select(Session, func.count(SessionFile.id))
            .outerjoin(SessionFile, SessionFile.session_id == Session.id)
            .where(vis.visible_filter(viewer))
            .group_by(Session.id)
            .order_by(Session.updated_at.desc(), Session.id.desc())   # 같은 때는 id — offset 쪽이 겹치거나 빠지지 않게
        )
    ).all()
    return [(s, c) for s, c in rows]


async def get_owned_session(
    db: AsyncSession, user_id: int, session_id: str
) -> Optional[Session]:
    """쓰기·삭제용 — 소유자 본인만. 공개 세션이어도 남이 고치지는 못한다."""
    row = await db.get(Session, session_id)
    if row is None or row.user_id != user_id:
        return None
    return row


async def get_viewable_session(
    db: AsyncSession, viewer: User, session_id: str
) -> Optional[Session]:
    """읽기용 — 내 것이거나, 공개 범위에 걸리는 남의 세션."""
    row = await db.get(Session, session_id)
    if row is None:
        return None
    if row.user_id == viewer.id:
        return row
    owner = await db.get(User, row.user_id)
    return row if vis.can_view(viewer, row, owner) else None


async def get_viewable_file(
    db: AsyncSession, viewer: User, session_id: str, file_id: int
) -> Optional[SessionFile]:
    """읽기용 파일 — 세션이 보이면 그 안의 파일도 보인다. 부른 사람이 낸 자동 실행의 실행 세션이면 그 파일도(세션은 비공개 그대로 —
    auto/services.submitted_run_sessions)."""
    sess = await get_viewable_session(db, viewer, session_id)
    if sess is None:
        if not await auto_svc.is_submitted_run_session(db, viewer, session_id):
            return None
    f = await db.get(SessionFile, file_id)
    if f is None or f.session_id != session_id:
        return None
    return f


def service_reads_linked(viewer: User, session: Session | None) -> bool:
    """게이트웨이 서비스 계정(KOORM_AUTO_SERVICE_EMAILS)의 묶인 세션 파일 읽기 — 사용자 결정 12-19(PY A2) 「StepForge 에 묶인
    세션(linked_cad.project_id 가 있는 세션)의 파일 목록 · 읽기 · 내려받기도 공개 범위와 상관없이 된다(쓰기는 파생 하나뿐)」.
    자동 사슬 단계 2(세션 덱 → StepForge 덱 등록 — 포털 HB-RL2 W1)가 이것으로 받는다. 세션 보기 · 쓰기 · 다른 읽기(표면 · 단면 · 찾기)는
    넓히지 않는다 — 파일 목록 · 파일 하나 · inspect · 내려받기 넷만 이 판정을 쓴다."""
    cad = session.linked_cad if session is not None and isinstance(session.linked_cad, dict) else {}
    return bool(cad.get("project_id")) and auto_svc.is_service(viewer)


async def get_listable_session(db: AsyncSession, viewer: User, session_id: str) -> Optional[Session]:
    """파일 목록용 — 보이는 세션, 또는 서비스 계정이 읽는 묶인 세션(service_reads_linked)."""
    sess = await get_viewable_session(db, viewer, session_id)
    if sess is not None:
        return sess
    row = await db.get(Session, session_id)
    return row if service_reads_linked(viewer, row) else None


async def get_readable_file(db: AsyncSession, viewer: User, session_id: str, file_id: int) -> Optional[SessionFile]:
    """파일 하나 · inspect · 내려받기용 — get_viewable_file 에 서비스 계정의 묶인 세션 읽기(service_reads_linked)를 더한다."""
    f = await get_viewable_file(db, viewer, session_id, file_id)
    if f is not None:
        return f
    if not service_reads_linked(viewer, await db.get(Session, session_id)):
        return None
    f = await db.get(SessionFile, file_id)
    return f if f is not None and f.session_id == session_id else None


async def set_visibility(
    db: AsyncSession, user_id: int, session_id: str, level: str
) -> Optional[Session]:
    """공개 범위 변경 — 소유자만. 잘못된 값은 예외로 구분한다."""
    if not vis.is_valid(level):
        raise ValueError(f"visibility 는 {'|'.join(vis.LEVELS)} 중 하나여야 합니다: {level!r}")
    row = await get_owned_session(db, user_id, session_id)
    if row is None:
        return None
    row.visibility = level
    await db.commit()
    await db.refresh(row)
    return row


async def list_files(db: AsyncSession, session_id: str) -> list[SessionFile]:
    return list(
        (
            await db.execute(
                select(SessionFile)
                .where(SessionFile.session_id == session_id)
                .order_by(SessionFile.id.asc())
            )
        ).scalars()
    )


async def get_owned_file(
    db: AsyncSession, user_id: int, session_id: str, file_id: int
) -> Optional[SessionFile]:
    sess = await get_owned_session(db, user_id, session_id)
    if sess is None:
        return None
    f = await db.get(SessionFile, file_id)
    if f is None or f.session_id != session_id:
        return None
    return f


async def add_uploaded_file(
    db: AsyncSession,
    session: Session,
    *,
    filename: str,
    raw: bytes,
    kind: str = "input",
) -> SessionFile:
    """Persist an uploaded file to disk, inspect it, and record metadata.

    ⚠ 하위 경로를 **살린다**(`safe_relpath`). 예전에는 `safe_filename` 으로 눕혀서 `sub/part.k` 가
    `part.k` 가 됐는데, KooRemapper 는 `*INCLUDE` 줄을 출력 덱에 그대로 보존하므로 산출물이
    존재하지 않는 `sub/part.k` 를 가리키게 됐다. LS-DYNA 는 인클루드를 따라가므로 그 덱은 깨진다.
    """
    safe = storage.safe_relpath(filename)
    sess_dir = storage.ensure_session_dir(session.user_id, session.id)
    # 자리를 원자적으로 잡는다(이름이 겹치면 foo_1.k, … — `storage.reserve_name`). 잡은 자리의 파일은 이 올리기가 만든 것이다
    safe, dest, fd = storage.reserve_name(sess_dir, safe)
    rel = f"{session.storage_path}/{safe}"
    box = {"fd": fd}                    # 쓰기 쓰레드와 아래 정리 가운데 먼저 꺼낸 쪽이 닫는다(`storage.write_reserved`)
    try:
        # Offload the blocking I/O + `info` subprocess (up to 120s) off the event loop
        # so one upload doesn't stall the single-process API for all other requests.
        await asyncio.to_thread(storage.write_reserved, box, raw)
        # 덱 검사(info · modelmeta — 덱 하나에 최대 240초)가 도는 동안 트랜잭션을 열어 두지 않는다 — 세션을 읽은(부르는 쪽) 트랜잭션을
        # 여기서 끝낸다(바뀐 것 목록의 울타리 · 검토 3차). 부르는 쪽은 모두 이 앞에서 쓴 것을 커밋했다. 파일 행은 예전처럼 검사 뒤 한
        # 트랜잭션에서 넣는다 — 검사가 깨지면 행이 없다(반쯤 등록된 파일이 보이지 않는다). 읽은 객체는 만료되지 않는다.
        await db.commit()
        meta = await asyncio.to_thread(inspect_kfile, dest)
        sha = await asyncio.to_thread(storage.sha256_of, dest)
        row = SessionFile(
            session_id=session.id,
            filename=safe,
            rel_path=rel,
            kind=kind,
            size_bytes=dest.stat().st_size,
            sha256=sha,
            meta=meta,
        )
        db.add(row)
        await db.flush()                # 행 넣기의 거절(세션이 그사이 지워져 FK …)은 굳히기 전에 여기서 난다
    except BaseException:
        # 쓰기 · 검사 · 지문 · 행 넣기가 깨졌다(끊김 · 취소 포함) — 행은 굳지 않으니 방금 쓴 파일도 지운다(자리는 위에서 O_EXCL 로 이
        # 올리기가 만들었다 — 남의 파일이 아니다). 예전엔 행 없는 파일이 남아 같은 이름의 다음 올리기가 옆 이름으로 비켜 갔다. 굳히는 문장
        # (아래 commit)이 깨진 것은 굳었는지 몰라 건드리지 않는다. 쓰기가 시작하기 전에 끊겼으면(실행기 줄에서 취소) 쓰기 일이 돌지 않아 fd 가
        # 아직 상자에 있다 — 닫는다(고침 커밋 적대 검토 12-04 RVX4 — 예전엔 지워진 파일의 fd 가 프로세스에 남았다)
        storage.close_unwritten(box)
        dest.unlink(missing_ok=True)
        raise
    await db.commit()
    await db.refresh(row)
    await _reinspect_includers(db, session, safe, row.id)
    return row


def _norm_include(p: str) -> str:
    """덱에 적힌 인클루드 경로를 세션 파일명과 견줄 수 있는 꼴로 normalize."""
    return storage.safe_relpath(p)


async def _reinspect_includers(db: AsyncSession, session: Session, new_filename: str, skip_id: int) -> list[str]:
    """방금 올라온 파일을 `*INCLUDE` 하는 덱의 meta 를 다시 잰다(2026-10-17 · 사용자 결정 「권장대로」).

    meta 는 업로드 순간 한 번, 그때 세션에 있는 인클루드 닫힘까지 잰다. 그래서 마스터를 인클루드보다 먼저 올리면 그
    meta 가 주 덱만 본 값으로 굳었다(살아 있는 스택 실측 — 절점 0 vs 198). 잡 결과는 실행 때 닫힘을 다시 읽어 맞았지만
    파일 목록 · inspect · 화면 · 업로드 때 잰 `ref_dangling` 이 틀렸다. 가리키는 덱만 다시 재므로 비용은 그 덱의 검사
    한 번이다(큰 마스터면 그 업로드가 그만큼 걸린다). 맞춤 규칙은 `include_status` 와 같다(경로 · 이름).
    """
    base = new_filename.rsplit("/", 1)[-1]
    targets = []
    for f in await list_files(db, session.id):
        if f.id == skip_id or not isinstance(f.meta, dict):
            continue
        incs = f.meta.get("includes") or []
        if not any(_norm_include(r) == new_filename or _norm_include(r).rsplit("/", 1)[-1] == base for r in incs):
            continue
        targets.append(f)
    if not targets:
        return []
    # 읽기는 끝났다 — 가리키는 덱을 다시 재는 동안(덱마다 최대 240초) 트랜잭션을 열어 두지 않는다(울타리). 잰 값은 끝에 한 트랜잭션에서
    # 적는다(예전처럼 한 커밋 — 재다 깨지면 아무것도 바꾸지 않는다).
    await db.commit()
    metas = [await asyncio.to_thread(inspect_kfile, storage.abs_path(f.rel_path)) for f in targets]
    redone: list[str] = []
    for f, meta in zip(targets, metas):
        # 출처(같은 그룹 공유로 가져온 파일)는 잰 값이 아니다 — 다시 재도 남긴다(12-01 — 덱 · 인클루드를 함께 가져오면 덱의 출처가 사라졌다)
        if isinstance(meta, dict) and "imported_from" in f.meta:
            meta["imported_from"] = f.meta["imported_from"]
        f.meta = meta
        redone.append(f.filename)
    await db.commit()
    return redone


def unread_includes(meta) -> list[str]:
    """바이너리가 따라가지 않는 인클루드 카드(`*INCLUDE_TRANSFORM` 따위)가 부르는 이름 — 그 파일의 내용은 이 덱의 메타에 없다."""
    mm = meta.get("modelmeta") if isinstance(meta, dict) else None
    closure = mm.get("include_closure") if isinstance(mm, dict) else None
    rows = closure.get("not_followed") if isinstance(closure, dict) else None
    return list(dict.fromkeys(str(r["name"]) for r in rows or [] if isinstance(r, dict) and r.get("name")))


def unfound_includes(meta) -> set[str]:
    """바이너리가 이 덱에서 따라가려다 못 찾은 이름 — 세션에 이름이 비슷한 파일이 있어도 그 내용은 덱에 들지 않았다."""
    mm = meta.get("modelmeta") if isinstance(meta, dict) else None
    closure = mm.get("include_closure") if isinstance(mm, dict) else None
    rows = closure.get("names") if isinstance(closure, dict) else None
    return {str(r["name"]) for r in rows or [] if isinstance(r, dict) and r.get("name") and r.get("found") is False}


def _called(meta, unread: bool) -> list[str]:
    return [*((meta.get("includes") or []) if isinstance(meta, dict) else []), *(unread_includes(meta) if unread else [])]


def called_names(meta) -> list[str]:
    """덱 하나가 부르는 파일 이름 전부 — 따라가 읽은 것(`meta.includes`)과 따라가지 않은 카드의 것."""
    return _called(meta, True)


def pulled_in(files, root: str, *, unread: bool = True, skip: frozenset | set = frozenset()) -> set[str]:
    """덱 root 와, 그 덱이 인클루드로(여러 겹이어도) 끌어오는 세션 파일의 이름. 맞춤 — root 의 폴더에서 적힌 길(바이너리가 찾는 차례) → 세션의 길 → 이름.
    unread 를 끄면 따라가지 않는 카드(`*INCLUDE_TRANSFORM` 따위)의 파일은 세지 않는다. skip 은 따라가지 않을 이름 — 바이너리가 못 찾은 것(`unfound_includes`)을
    주면 이름만 같은 파일을 덱의 것으로 세지 않는다."""
    by_name = {f.filename: f for f in files}
    folder = root.rpartition("/")[0]
    seen: set[str] = set()
    todo = [root]
    while todo:
        name = todo.pop()
        if name in seen or name not in by_name:
            continue
        seen.add(name)
        for raw in _called(by_name[name].meta, unread):
            if raw in skip:
                continue
            exact = [n for n in (_norm_include(f"{folder}/{raw}"), _norm_include(raw)) if n in by_name]
            todo += exact[:1] or [n for n in by_name if n.rsplit("/", 1)[-1] == _norm_include(raw).rsplit("/", 1)[-1]]
    return seen


def deck_row(files) -> dict:
    """주 덱 칸 — `main_deck` {file_id, filename, parts, elements} 와 `top_decks`(다른 덱이 부르지 않는 덱의 이름). 주 덱은 그 덱이 딱
    하나일 때만 정한다. 입력 파일만 본다(잡의 산출 · 이월 묶음은 뺀다). parts 는 덱 비교와 같이 요소가 있는 파트의 수다 — 12-26 전의 `info` 는
    층 파트(*PART_COMPOSITE)를 빼고 요소 없는 *PART 를 셌다. 표가 없는 옛 메타만 그 수를 쓴다."""
    top = auto_svc.top_decks([f for f in files if f.kind == "input"])
    one = top[0] if len(top) == 1 else None
    meta = one.meta if one is not None and isinstance(one.meta, dict) else {}
    table = (meta.get("modelmeta") or {}).get("parts")
    parts = (table if isinstance(table, int) else len(table) if isinstance(table, list) else 0) or meta.get("parts")
    return {"main_deck": {"file_id": one.id, "filename": one.filename, "parts": parts, "elements": meta.get("elements")}
            if one is not None else None, "top_decks": [f.filename for f in top]}


_KEPT: OrderedDict[str, dict] = OrderedDict()          # 세션 → {version, row, brief} — 파일이 그대로면 다시 읽지 않는다(파일 하나의 메타가 수백 KB 다)
KEPT_MAX = 2000
BRIEF_STEP = 10                                        # 요지를 셀 때 한 번에 읽는 메타의 수


async def deck_rows(db: AsyncSession, session_ids: list[str]) -> dict[str, dict]:
    """세션마다의 주 덱 칸(목록 한 쪽)."""
    return {sid: got["row"] for sid, got in (await _decks(db, session_ids)).items()}


async def deck_briefs(db: AsyncSession, session_ids: list[str]) -> dict[str, dict]:
    """세션마다 덱 하나의 요지(목록 한 줄) — 주 덱, 못 정하면 후보 가운데 요소가 가장 많은 덱(`guessed` 가 true)."""
    return {sid: got["brief"] for sid, got in (await _decks(db, session_ids, brief=True)).items() if got["brief"]}


async def _decks(db: AsyncSession, session_ids: list[str], *, brief: bool = False) -> dict[str, dict]:
    """세션마다 센 것 — 파일의 행이 그대로면 앞서 센 것이다. 입력 파일이 없는 세션은 없다."""
    if not session_ids:
        return {}
    versions = await _versions(db, session_ids)
    out = {sid: got for sid, v in versions.items() if (got := _KEPT.get(sid)) and got["version"] == v and (not brief or "brief" in got)}
    light = await _light_files(db, [sid for sid in versions if sid not in out])
    for sid, files in light.items():
        out[sid] = {"version": versions[sid], "row": deck_row(files)}
    if brief:
        await _count_briefs(db, light, out)
    for sid, got in out.items():
        _KEPT[sid] = got
        _KEPT.move_to_end(sid)
    while len(_KEPT) > KEPT_MAX:
        _KEPT.popitem(last=False)
    return out


async def _versions(db: AsyncSession, session_ids: list[str]) -> dict[str, tuple]:
    """입력 파일이 있는 세션마다 파일 행의 판 — 행을 고치면 xmin 이나 ctid 가 바뀐다. 덱이 작업의 산출을 부를 수 있어 산출도 센다. 메타는 읽지 않는다."""
    F = SessionFile
    got: dict[str, list] = {}
    decks: set[str] = set()
    mark = literal_column(f"{F.__tablename__}.xmin::text || {F.__tablename__}.ctid::text")
    for sid, fid, kind, v in (await db.execute(select(F.session_id, F.id, F.kind, mark).where(F.session_id.in_(session_ids)).order_by(F.id))).all():
        got.setdefault(sid, []).append((fid, v))
        if kind == "input":
            decks.add(sid)
    return {sid: tuple(v) for sid, v in got.items() if sid in decks}


async def _count_briefs(db: AsyncSession, light: dict[str, list], out: dict[str, dict]) -> None:
    from app.modules.sessions import deck_overview

    picks = {}
    for sid, files in light.items():
        out[sid]["brief"] = None
        if top := auto_svc.top_decks([f for f in files if f.kind == "input"]):
            best = max(top, key=lambda f: (f.meta.get("elements") or 0, -f.id))
            picks[best.id] = (sid, best, len(top) > 1, deck_overview.closure(sys.modules[__name__], files, best))

    def work(rows) -> None:
        for fid, raw in rows:
            sid, f, guessed, (missing, cards, whole) = picks[fid]
            o = deck_overview.overview(json.loads(raw) if raw else None, missing=missing, cards=cards, whole=whole)
            out[sid]["brief"] = {"file_id": fid, "filename": f.filename, "guessed": guessed, **deck_overview.brief(o)}
    ids = list(picks)
    for i in range(0, len(ids), BRIEF_STEP):               # 글로 받아 다른 스레드에서 푼다 — 큰 메타를 푸는 동안 다른 요청을 세우지 않는다
        rows = (await db.execute(select(SessionFile.id, cast(SessionFile.meta, Text)).where(SessionFile.id.in_(ids[i:i + BRIEF_STEP])))).all()
        await asyncio.to_thread(work, rows)


async def _light_files(db: AsyncSession, session_ids: list[str]) -> dict[str, list]:
    """세션마다의 파일 — 입력 파일은 메타 전체가 아니라 쓰는 칸만 읽는다(파트 표는 DB 가 센 줄 수로). 산출은 이름만 읽고, 덱이 부르는 것만 같은 칸을 읽는다(일괄 작업의 산출이
    수백 개인 세션이 있다)."""
    if not session_ids:
        return {}
    F = SessionFile
    table, called = F.meta["modelmeta"]["parts"], F.meta["modelmeta"]["include_closure"]
    got: dict[str, list] = {}
    for sid, fid, name, kind in (await db.execute(select(F.session_id, F.id, F.filename, F.kind).where(F.session_id.in_(session_ids)).order_by(F.id))).all():
        got.setdefault(sid, []).append(SimpleNamespace(id=fid, filename=name, kind=kind, meta=None))
    base = lambda name: name.rsplit("/", 1)[-1]
    todo, where = {f.id: f for files in got.values() for f in files if f.kind == "input"}, (F.session_id.in_(session_ids), F.kind == "input")
    while todo:
        for fid, inc, parts, elems, cards, whole, cut, unread, names, rows in (await db.execute(
                select(F.id, F.meta["includes"], F.meta["parts"], F.meta["elements"], F.meta["keyword_counts"], F.meta["keyword_counts_whole"], F.meta["truncated_scan"],
                       called["not_followed"], called["names"], case((func.jsonb_typeof(table) == "array", func.jsonb_array_length(table)))).where(*where))).all():
            if fid in todo:
                todo[fid].meta = {"includes": inc, "parts": parts, "elements": elems, "keyword_counts": cards, "keyword_counts_whole": whole, "truncated_scan": cut,
                                  "modelmeta": {"include_closure": {"not_followed": unread, "names": names}, "parts": rows}}
        for f in todo.values():
            f.meta = f.meta or {}                      # 그사이 지워진 행
        todo = {}
        for files in got.values():
            wanted = {base(_norm_include(raw)) for f in files if f.meta for raw in _called(f.meta, True)}
            todo |= {f.id: f for f in files if f.meta is None and base(f.filename) in wanted}
        where = (F.id.in_(list(todo)),)
    for files in got.values():
        for f in files:
            f.meta = f.meta or {}
    return got


async def activity(db: AsyncSession, session_ids: list[str]) -> dict[str, dict]:
    """세션마다의 작업 수 · 도는 작업 수 · 마지막 작업과 리포트 수(목록 한 쪽)."""
    if not session_ids:
        return {}
    out = {sid: {"jobs": 0, "running": 0, "reports": 0, "last_job": None} for sid in session_ids}
    for sid, n, live in (await db.execute(select(Job.session_id, func.count(Job.id), func.count(Job.id).filter(Job.status.in_(("queued", "running"))))
                                          .where(Job.session_id.in_(session_ids)).group_by(Job.session_id))).all():
        out[sid] |= {"jobs": n, "running": live}
    for sid, jid, op, state, at in (await db.execute(select(Job.session_id, Job.id, Job.operation, Job.status, Job.created_at).distinct(Job.session_id)
                                                     .where(Job.session_id.in_(session_ids)).order_by(Job.session_id, Job.created_at.desc()))).all():
        out[sid]["last_job"] = {"id": jid, "operation": op, "status": state, "created_at": at}
    for sid, n in (await db.execute(select(ImpactReport.session_id, func.count(ImpactReport.id)).where(ImpactReport.session_id.in_(session_ids))
                                    .group_by(ImpactReport.session_id))).all():
        out[sid]["reports"] = n
    return out


def split_includes(f, have: set[str], *, unread: bool = False, top: bool = False) -> tuple[list[str], list[str]]:
    """파일 하나가 부르는 *INCLUDE 이름 → (세션에 없는 것, 있는 것). have 는 세션 파일의 이름들. 하위 경로 없이 올라온 것도 이름으로 맞춰
    본다(옛 세션은 평탄화돼 있다). unread 면 따라가지 않는 카드(`*INCLUDE_TRANSFORM` 따위)가 부르는 파일도 본다. top 이면 바이너리가 못 찾은
    이름은 이름이 맞는 파일이 있어도 없는 것이다 — 폴더가 다르거나 올릴 때 이름이 바뀐 파일은 LS-DYNA 도 못 찾는다(다른 덱이 부르는 조각은 혼자
    읽으면 폴더가 달라 못 찾을 수 있어 이 규칙을 쓰지 않는다)."""
    names = {n.rsplit("/", 1)[-1] for n in have}
    lost = unfound_includes(f.meta) if top else set()
    missing, satisfied = [], []
    for raw in _called(f.meta, unread):
        norm = _norm_include(raw)
        (satisfied if raw not in lost and (norm in have or norm.rsplit("/", 1)[-1] in names) else missing).append(raw)
    return missing, satisfied


async def include_status(db: AsyncSession, session_id: str, root: str | None = None, *, unread: bool = False) -> dict:
    """세션 안의 덱들이 참조하는 `*INCLUDE` 가 실제로 올라와 있나.

    ⚠ 왜 필요한가 — 덱을 고쳐 쓰는 op 은 주 덱만 고치고 **출력 덱에 그 `*INCLUDE` 줄을 보존한다**(분석 op 은 함께 읽는다).
    그래서 인클루드가 빠져 있어도 그 op 은 **성공한다**. 깨진 것은 산출물이고, 그것을 LS-DYNA 에
    넣는 순간 드러난다 — 도구가 말해 주지 않으면 사람은 해석을 돌리고 나서야 안다.

    반환: {"<덱 파일명>": {"missing": [...], "satisfied": [...]}} — 빠진 게 없으면 항목을 내지 않는다. root 를 주면 그 덱과 그 덱이
    끌어오는 파일만 본다. unread 면 따라가지 않는 카드(`*INCLUDE_TRANSFORM` 따위)의 파일과 바이너리가 못 찾은 이름까지 본다 — 잡을 막는
    자리에서는 켜지 않는다(오퍼레이션은 그 카드를 그대로 두고 돈다).
    """
    files = await list_files(db, session_id)
    called = {_norm_include(raw).rsplit("/", 1)[-1] for f in files for raw in called_names(f.meta)} if unread else set()
    scope = None if root is None else pulled_in(files, root, unread=unread)
    have = {f.filename for f in files}
    out: dict[str, dict] = {}
    for f in files:
        if scope is not None and f.filename not in scope:
            continue
        missing, satisfied = split_includes(f, have, unread=unread, top=unread and f.filename.rsplit("/", 1)[-1] not in called)
        if missing:
            out[f.filename] = {"missing": missing, "satisfied": satisfied}
    return out


async def dangling_status(db: AsyncSession, session_id: str) -> dict:
    """세션 안의 덱들이 **정의되지 않은 것을 가리키나** (P1-5).

    ⚠ 왜 필요한가 — `info` 는 그것을 **보고만 하고 rc 를 올리지 않는다**(그 rc=0 은 계약이다).
    실측: 추적 덱 489장 중 40장에 실제 결함이 들어 있고 40장 전부 rc=0 으로 나갔다. 하류는
    rc 로만 판정하므로 LS-DYNA 에 가서야 터진다. 그래서 막는 자리는 **잡 제출**이다.

    **단정 등급만 낸다.** `*INCLUDE` 를 못 읽었으면 그 안에 정의됐을 수 있어 단정할 수 없고,
    그것을 막으면 오탐이다 — 오탐 한 번에 사람은 이 게이트를 통째로 끈다.

    ⚠ **다른 덱이 `*INCLUDE` 하는 파일은 단독으로 판정하지 않는다.** LS-DYNA 는 그 파일을 혼자
    읽지 않으므로 "이 덱 안에 정의가 없다" 는 것이 결함이 아니다 — 정의는 마스터 덱에 있다.

    실사용 1,967장 실측(2026-09-27): 단정 등급 **148장** 중 **147장이 오탐**이고 진성은 1장이다
    (오탐율 **99.3%**). 그 147장의 정체 — 122장이 같은/부모 폴더의 다른 덱이 `*INCLUDE` 하는
    파일, 13장이 마스터가 보관되지 않은 조각, 12장이 재료를 뒤에서 붙이는 파이프라인의 메시 전용
    입력 덱(그게 바로 KooRemapper op 의 입력이다). 이 면제가 그중 122장을 걷어낸다.

    반환: {"<덱 파일명>": {"count": n, "damaged": n, "top": [...]}} — 단정할 게 없으면 안 낸다.
    """
    files = await list_files(db, session_id)
    # 이 세션 안에서 **누군가가 인클루드하는** 이름들. 그 파일은 조각이므로 단독 판정에서 뺀다.
    included: set[str] = set()
    for f in files:
        for raw in called_names(f.meta):
            norm = _norm_include(raw)
            included.add(norm)
            included.add(norm.rsplit("/", 1)[-1])
    out: dict[str, dict] = {}
    for f in files:
        ref = (f.meta or {}).get("ref_dangling") if isinstance(f.meta, dict) else None
        if not isinstance(ref, dict) or ref.get("grade") != "certain":
            continue
        if f.filename in included or f.filename.rsplit("/", 1)[-1] in included:
            continue     # 조각이다 — 정의는 이 파일을 인클루드하는 마스터에 있다
        out[f.filename] = {
            "count": ref.get("count") or 0,
            "damaged": ref.get("damaged") or 0,
            "top": ref.get("top") or [],
        }
    return out


async def run_file_connectivity(
    db: AsyncSession, f: SessionFile, *, detect: bool = True
) -> dict:
    """온디맨드 connectivity 재추출 (detect=기하 탐지). 결과를 file.meta 에 갱신.

    modelmeta 는 별도 프로세스라 이벤트 루프를 막지 않게 스레드로 오프로드한다. 도는 동안(최대 300초) 트랜잭션을 열어 두지 않는다 — 파일 행을
    읽은 트랜잭션을 끝내고 부른 뒤 결과는 새 트랜잭션에서 적는다(바뀐 것 목록의 울타리 · 검토 3차). 읽은 객체는 만료되지 않는다.
    """
    p = storage.abs_path(f.rel_path)
    await db.commit()
    mm = await asyncio.to_thread(run_modelmeta, p, detect=detect, timeout=300)
    if mm is not None:
        meta = dict(f.meta or {})
        meta["modelmeta"] = mm
        f.meta = meta
        await db.commit()
        await db.refresh(f)
    return mm or {"error": "not a keyword deck"}


# ★지우기의 잠금 차례는 하나다 — 세션 행 → 리포트 행(id 차례) → 파일 행. 꾸러미 붙이기(세션 KEY SHARE → 리포트), 자동 잇기 회차 ·
#   받기 반영(리포트 id 차례), 리포트 지우기(리포트 → 그 파일들)와 같다. 파일 행 · 세션 행을 지우면 FK 연쇄(SET NULL · CASCADE)가 리포트
#   행에 닿는데, 그 차례가 위와 거꾸로면 교착이었다(검토 3차 11-14 SRC-08 결함 8 · 재검토 F-03 — main 에도 있던 것).
async def _lock_reports_of_session(db: AsyncSession, session_id: str) -> None:
    await db.execute(select(ImpactReport.id).where(ImpactReport.session_id == session_id)
                     .order_by(ImpactReport.id).with_for_update())


async def touch_inputs(db: AsyncSession, session_id: str) -> None:
    """입력 파일이 빠졌다 — 세션의 고친 때를 지금으로(DB 시계). auto_changes 는 세션의 고친 때와 남은 입력 파일의 때만 봐서, 빠진 것은 이 줄이
    없으면 어디에도 드러나지 않는다(포털 신고 12-23 — 옛 덱을 지워 덱이 하나가 됐는데 막힌 채였다)."""
    await db.execute(update(Session).where(Session.id == session_id).values(updated_at=func.clock_timestamp())
                     .execution_options(synchronize_session=False))


async def delete_file(db: AsyncSession, f: SessionFile) -> None:
    """파일 하나를 지운다 — 이 파일을 가리키는 리포트 행(원본 HTML · 시나리오 · K 파일 — FK SET NULL)을 먼저 id 차례로 잠그고 그다음 파일
    행이다(위 잠금 차례). 그사이 리포트 지우기가 이 파일 행까지 지웠으면 지울 행이 없다. 디스크 파일은 행이 굳은 뒤에 지운다 — 커밋이
    깨지면 행이 그대로라 파일도 그대로여야 한다(리포트 지우기의 꾸러미 파일과 같은 규칙 · 결함 10). 입력 파일이면 세션 행이 맨 앞이다."""
    fid, p = f.id, storage.abs_path(f.rel_path)
    if f.kind == "input":
        await touch_inputs(db, f.session_id)
    await db.execute(select(ImpactReport.id).where(or_(
        ImpactReport.source_file_id == fid, ImpactReport.scenario_file_id == fid, ImpactReport.source_kfile_id == fid))
        .order_by(ImpactReport.id).with_for_update())
    if (await db.execute(select(SessionFile.id).where(SessionFile.id == fid).with_for_update())).scalar_one_or_none() is not None:
        await db.delete(f)
    await db.commit()
    try:
        p.unlink(missing_ok=True)
    except OSError:
        pass


# 세션 삭제 시 도는 잡이 멈출 때까지 기다리는 상한. 사용자는 삭제를 눌렀으니 무한정 붙잡지
# 않는다 — 상한을 넘기면 삭제를 진행하고, 못 멈춘 잡은 러너가 로그에 남긴다(`_note_crash`).
# SIGTERM 뒤 5초에 SIGKILL 이 가므로(`request_cancel`) 8초면 프로세스가 죽고 러너가 상태를
# 쓸 틈까지 든다.
_STOP_WAIT_SEC = 8.0
_STOP_POLL_SEC = 0.25
# 지운 뒤에도 폴더가 남았을 때 한 번 더 지우기까지 두는 초(NFS `.nfs*` — `delete_session` 주석).
_RMTREE_RETRY_SEC = 1.0
_LIVE_STATUSES = ("queued", "running")


async def _stop_live_jobs(session_id: str) -> list[str]:
    """이 세션의 로컬 잡에 취소를 넣고 멈출 때까지 짧게 기다린다.

    돌려주는 것은 **상한 안에 멈추지 않은** 잡 목록이다(빈 목록이면 다 멈췄다).
    """
    from app.database import SessionLocal
    from app.worker.runner_loop import cancel_queued, request_cancel  # 순환 임포트를 피해 함수 안에서 받는다

    async with SessionLocal() as probe:
        ids = list((await probe.execute(
            select(Job.id).where(
                Job.session_id == session_id,
                Job.status.in_(_LIVE_STATUSES),
                # ⚠ 외부 잡은 우리 자식이 아니라 다른 클러스터에서 돈다 — 신호를 보낼 자리가
                # 없으므로 기다리지 않는다. 붙잡으면 4시간짜리 하나 때문에 삭제가 멈춘다.
                Job.external_kind.is_(None),
            )
        )).scalars())
        # 아무도 집지 않은 잡은 그 자리에서 끝낸다 — 워커가 멈춰 있으면 그것을 상한까지 기다렸다
        ids = [jid for jid in ids if not await cancel_queued(probe, jid)]
    if not ids:
        return []
    for jid in ids:
        request_cancel(jid)

    left = ids
    waited = 0.0
    while waited < _STOP_WAIT_SEC:
        await asyncio.sleep(_STOP_POLL_SEC)
        waited += _STOP_POLL_SEC
        # ⚠ **새 세션으로** 읽는다. 요청 세션의 트랜잭션 안에서 읽으면 워커가 커밋한 상태 변화를
        # 언제 보게 될지가 격리 수준에 달린다 — 그 불확실성을 여기 두지 않는다.
        async with SessionLocal() as probe:
            left = list((await probe.execute(
                select(Job.id).where(Job.id.in_(ids), Job.status.in_(_LIVE_STATUSES))
            )).scalars())
        if not left:
            return []
    return left


async def delete_session(db: AsyncSession, session: Session) -> None:
    """세션과 그 파일을 지운다. **도는 잡을 먼저 멈춘다.**

    ⚠ 예전 판은 `rmtree` + `db.delete` 두 줄이라 도는 잡을 보지 않았고, 실측으로 두 가지가
    일어났다.

      · 자식 프로세스가 신호를 하나도 못 받는다. unlink 된 cwd 에서 계산을 계속하다 **끝에서**
        산출물 쓰기가 깨지고, 그동안 `worker_concurrency` 자리 하나를 최대 `job_timeout_sec`
        (기본 1800초) 물고 있어 다른 사용자의 큐가 좁아진다.
      · `sessions.id` FK 가 `ON DELETE CASCADE` 라 잡 행이 함께 사라진다. 그러면 러너의 `UPDATE`
        가 `StaleDataError` 를 내고 잡이 제품에서 **흔적 없이 사라진다** — 그렇게 사라진 잡 4건이
        로그에만 있고 DB 에는 없었으며 `error_summary='worker exception'` 인 잡은 **0건**이었다.

    이제 취소를 먼저 넣고 짧게 기다린다. 사용자 눈에는 그대로 지워지고 잡은 `canceled` 로 남는다.
    """
    stuck = await _stop_live_jobs(session.id)
    if stuck:
        # 상한 안에 못 멈춘 잡이 있다는 사실을 말한다 — 조용히 지우면 위의 옛 동작으로 되돌아간다.
        logger.warning(
            "session %s 삭제: 잡 %s 가 %.0f초 안에 멈추지 않았다 — 그대로 삭제한다"
            "(그 잡은 러너가 크래시 로그로 남긴다)",
            session.id, ",".join(stuck), _STOP_WAIT_SEC,
        )
    # 행 먼저 — 세션 행을 잠그고(붙이기의 KEY SHARE · 진행 중인 반입 뒤에 선다) 그 리포트 행을 id 차례로 잠근 뒤 지운다(위 잠금 차례).
    # 연쇄는 리포트를 힙 차례로 지워 자동 잇기 회차와 교착했다(재검토 F-03). 폴더는 행이 굳은 **뒤에** 지운다 — 예전엔 폴더부터 지우고 세션
    # 행 앞에서 기다려, 그새 붙이기가 다시 만든 폴더에 쓴 꾸러미 파일이 주인 없이 남았고(결함 9), 행 지우기가 깨지면(교착의 희생) 행은
    # 있는데 파일이 없는 세션이 남았다.
    sid, uid = session.id, session.user_id
    if (await db.execute(select(Session.id).where(Session.id == sid).with_for_update())).scalar_one_or_none() is None:
        await db.commit()
        return                  # 그사이 다른 지우기가 굳혔다 — 폴더도 그쪽이 지운다
    from app.modules.sessions.attachment import hand_down           # 부착 검토가 이 모듈을 부른다

    await hand_down(db, session)
    await _lock_reports_of_session(db, sid)
    await db.delete(session)
    await db.commit()
    d = storage.session_abs_dir(uid, sid)
    if d.exists():
        shutil.rmtree(d, ignore_errors=True)
        if d.exists():
            # NFS 에서는 다른 노드가 아직 쥔 파일이 `.nfs*` 로 남아 폴더가 지워지지 않는다(실행기로 원격에서 도는
            # 잡이 끝나는 중일 때). 잠깐 두고 한 번 더 지우고, 그래도 남으면 말한다 — 조용히 남기지 않는다.
            await asyncio.sleep(_RMTREE_RETRY_SEC)
            shutil.rmtree(d, ignore_errors=True)
            if d.exists():
                try:
                    left = list(d.rglob("*"))
                except OSError:
                    left = []
                logger.warning(
                    "session %s 삭제: 폴더가 남았다(항목 %d개, 그중 .nfs* %d개) — 다른 노드가 아직 파일을 "
                    "쥐고 있을 수 있다",
                    sid, len(left), sum(x.name.startswith(".nfs") for x in left),
                )
