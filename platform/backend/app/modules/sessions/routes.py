from __future__ import annotations

import asyncio
import logging
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, Request, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Session, SessionFile, User
from app.modules.ontology import services as onto_svc
from app.modules.auto import services as auto_svc
from app.modules.sessions import deck_compare, deck_overview
from app.modules.sessions import services as svc
from app.modules.sessions.schemas import (
    VariantPromote,
    VariantsSubmit,
    DeckCompare,
    FileImport,
    FileRead,
    PartRename,
    AttachmentChoice,
    AttachmentFollow,
    SectionCompare,
    SessionCreate,
    SessionRead,
    SessionUpdate,
    public_origin,
)
from app.config import settings
from app.runner import section_view, surfmesh, thumbnail
from app.runner.kfile_inspect import shell_contact_plane
from app.shared import part_search, storage
from app.shared import visibility as vis
from app.shared.auth import get_current_user
from app.shared.ratelimit import rate_limit
from app.reports.datahub import DataHubError, parse_stage
from app.shared.responses import OFFSET_MAX, fail, ok

log = logging.getLogger(__name__)
router = APIRouter(tags=["sessions"])


BRIEF_MAX = 60             # 요지는 덱의 메타 전체를 읽는다 — 한 번에 이만큼만


# ── sessions ────────────────────────────────────────────────────────
def _revision_warning(label: str | None, cad: dict | None) -> str | None:
    """덱 판 라벨과 연결된 CAD 판이 둘 다 있고(앞뒤 공백 · 대소문자를 빼고) 다르면 경고 글(DF-15)."""
    rev = (cad or {}).get("revision")
    if not label or not rev or label.strip().casefold() == str(rev).strip().casefold():
        return None
    return f"덱 판 「{label}」 과 연결된 CAD 판 「{rev}」 이 다릅니다 — 리포트를 근거로 쓰기 전에 판을 맞추십시오"


def _session_out(s, *, viewer: User | None = None, owner: User | None = None, **extra) -> dict:
    """세션 응답 — 환경 · 덱 판 · CAD 연결 · 판 경고를 싣는다(DF-15 — 모든 세션 응답에 environment).

    같은 그룹 공유(12-01) — `mine`(부른 사람이 주인인가 — 아니면 읽기 전용) · `owner`(주인 이메일 · 이름)."""
    d = SessionRead.model_validate(s).model_dump()
    d["environment"] = settings.environment
    d["revision_warning"] = _revision_warning(s.deck_revision_label, s.linked_cad)
    if viewer is not None:
        d["mine"] = s.user_id == viewer.id
        who = viewer if s.user_id == viewer.id else owner
        d["owner"] = {"email": who.email, "display_name": who.display_name} if who is not None else None
    d.update(extra)
    return d


async def _owners(db: AsyncSession, user_ids: set[int]) -> dict[int, User]:
    if not user_ids:
        return {}
    return {u.id: u for u in (await db.execute(select(User).where(User.id.in_(user_ids)))).scalars()}


@router.get("/sessions")
async def list_sessions(
    limit: int = Query(200, ge=1, le=1000),
    offset: int = Query(0, ge=0, le=OFFSET_MAX),
    q: str | None = Query(None, max_length=200, description="이름 · 설명 · 과제에 든 글(대소문자 무시) — 비우면 모두"),
    scope: str = Query("all", pattern="^(all|mine|shared)$", description="all 보이는 것 모두 · mine 내 세션 · shared 공유받은 세션"),
    brief: bool = Query(False, description=f"행마다 덱의 요지(brief)와 작업 · 리포트 수(activity)를 싣는다 — 앞의 {BRIEF_MAX}줄까지"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """보이는 세션(내 것 · 같은 그룹 · 전사 공개)을 최근 수정 순으로 한 쪽 — {items, total(자르기 전 전체 수), truncated(이 쪽 뒤에 더
    있다), limit, offset}. 행의 main_deck 은 주 덱 {file_id, filename, parts, elements} — 다른 덱이 부르지 않는 입력 덱이 딱 하나가 아니면 null.
    다음 쪽은 offset 을 offset + limit 로. `q` · `scope` 는 자르기 전에 거른다(total 은 거른 뒤의 수) — 콘솔의
    세션 찾기와 가져갈 세션 · 두 번째 덱 고르기가 200 개를 넘어서도 찾게(12-03 콘솔 UX)."""
    every = await svc.list_sessions(db, user)
    if scope != "all":
        every = [(s, n) for s, n in every if (s.user_id == user.id) == (scope == "mine")]
    needle = (q or "").strip().casefold()
    if needle:
        # 칸마다 따로 본다 — 이어 붙이면 띄어 쓴 글이 두 칸에 걸쳐 맞았다
        every = [(s, n) for s, n in every
                 if any(needle in x.casefold() for x in (s.name, s.description, s.task_key) if x)]
    rows = every[offset : offset + limit]
    owners = await _owners(db, {s.user_id for s, _ in rows if s.user_id != user.id})
    shown = [s.id for s, _ in rows[:BRIEF_MAX]] if brief else []
    briefs, done = await svc.deck_briefs(db, shown), await svc.activity(db, shown)
    decks = await svc.deck_rows(db, [s.id for s, _ in rows])
    data = []
    for s, count in rows:
        data.append(_session_out(s, viewer=user, owner=owners.get(s.user_id), file_count=count,
                                 main_deck=(decks.get(s.id) or {}).get("main_deck"),
                                 **({"brief": briefs.get(s.id), "activity": done.get(s.id)} if brief else {})))
    return ok({"items": data, "total": len(every), "truncated": offset + len(rows) < len(every), "limit": limit,
               "offset": offset})


@router.post("/sessions")
async def create_session(
    body: SessionCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """새 세션. 부품 앱이 고친 덱을 돌려줄 때는 derived_from 에 원본 세션 · 앱 · 항목을 적는다 — 계보에 이어지고 `/deck-compare` 가 원본을 스스로
    찾는다. 원본 세션의 과제 · 개발 단계는 물려받지 않는다(사람이 정한다). visibility 를 비우면 같은 그룹 공개이고, derived_from 이 있으면 원본보다
    넓게 열지 않는다(원본이 비공개면 비공개)."""
    origin, level = None, body.visibility or vis.DEPARTMENT   # 사용자 결정 12-01 — 같은 그룹 공개로 시작
    if body.derived_from is not None:
        src = await svc.get_viewable_session(db, user, body.derived_from.session_id)
        if src is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                f"derived_from.session_id: 세션 {body.derived_from.session_id} 이 없거나 볼 수 없습니다 — 덱을 가져간 세션의 id 를 적으십시오.")
        if body.visibility is None:
            level = max(level, src.visibility or vis.PRIVATE, key=vis.LEVELS.index)
        origin = {"kind": "app", **body.derived_from.model_dump(exclude_none=True), "by": user.email,
                  "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    s = await svc.create_session(db, user.id, body.name, body.description,
                                 visibility=level, derived_from=origin)
    return ok(_session_out(s, viewer=user), message="세션 생성됨", status_code=201)


async def _require_session(db, user, session_id):
    """쓰기·삭제용 — 소유자만. 공개 세션이어도 남이 고치지는 못한다."""
    s = await svc.get_owned_session(db, user.id, session_id)
    if s is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "세션을 찾을 수 없습니다.")
    return s


async def _require_viewable(db, user, session_id):
    """읽기용 — 내 것이거나 공개 범위에 걸리는 세션."""
    s = await svc.get_viewable_session(db, user, session_id)
    if s is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "세션을 찾을 수 없습니다.")
    return s


async def _require_viewable_file(db, user, session_id, file_id):
    f = await svc.get_viewable_file(db, user, session_id, file_id)
    if f is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "파일을 찾을 수 없습니다.")
    return f


@router.get("/sessions/{session_id}")
async def get_session(
    session_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    s = await _require_viewable(db, user, session_id)
    files = await svc.list_files(db, session_id)
    owner = None if s.user_id == user.id else await db.get(User, s.user_id)
    return ok(_session_out(s, viewer=user, owner=owner, file_count=len(files), derived_from=public_origin(s.derived_from, full=True),
                           **svc.deck_row(files), files=[FileRead.model_validate(f).model_dump() for f in files]))


@router.patch("/sessions/{session_id}")
async def update_session(
    session_id: str,
    body: SessionUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    s = await _require_session(db, user, session_id)
    # 허브 과제 · 개발 단계 — 아무것도 바꾸기 전에 먼저 본다(거절이면 다른 칸도 그대로)
    task_key = dev_rev = None
    if "task_key" in body.model_fields_set and body.task_key is not None:
        got = await onto_svc.resolve_confirm_task(db, body.task_key)
        if not got["ok"]:
            names = " · ".join(c["key"] for c in got["candidates"]) or "없음"
            return fail(f"task_unresolved: {got['detail']} — 후보: {names}", status_code=status.HTTP_400_BAD_REQUEST,
                        data={"error": "task_unresolved", "ambiguous": got["ambiguous"], "candidates": got["candidates"]})
        task_key = got["key"]
    if "dev_rev" in body.model_fields_set and body.dev_rev is not None:
        dev_rev = body.dev_rev.strip()
        try:
            parse_stage(dev_rev)
        except DataHubError as exc:
            return fail(f"bad_dev_rev: {exc}", status_code=status.HTTP_400_BAD_REQUEST,
                        data={"error": "bad_dev_rev"})
    if body.name is not None:
        s.name = body.name
    if body.description is not None:
        s.description = body.description
    if body.status is not None:
        s.status = body.status
    if body.visibility is not None:
        # 이 세션을 조직에 여는 행위 — 소유자만 도달한다(_require_session).
        s.visibility = body.visibility
    # 덱 판 · CAD 연결(DF-15) — 보낸 칸만(null 이면 지운다)
    if "deck_revision_label" in body.model_fields_set:
        s.deck_revision_label = body.deck_revision_label.strip() if body.deck_revision_label else None
    if "linked_cad" in body.model_fields_set:
        s.linked_cad = body.linked_cad.model_dump() if body.linked_cad is not None else None
    if "task_key" in body.model_fields_set:
        s.task_key = task_key
    if "dev_rev" in body.model_fields_set:
        s.dev_rev = dev_rev
    await db.commit()
    await db.refresh(s)
    return ok(_session_out(s, viewer=user), message="수정됨")


@router.patch("/sessions/{session_id}/parts/{part_id}")
async def rename_session_part(
    session_id: str,
    part_id: int,
    body: PartRename,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """세션 덱 파일의 *PART 제목을 바꾼다(DF-15) — 그 파일 주 덱에서 「제목 줄 + PID 가 맞는 Card 1」 을 찾아 제목 줄만 고친다(줄 끝 꼴 · 다른
    바이트 그대로 · 제자리). 자리가 없거나(인클루드 안이면 그 파일을 file_id 로) 둘 이상이면 422. 제목은 70 자까지 · 출력 가능한 ASCII ·
    `*` · `$` 로 시작하지 않는다. 파일의 sha256 · 메타의 파트 제목(modelmeta)을 고친다. 세션 주인만.

    메타의 다른 두 자리도 맞춘다(사용자 결정 12-04).
    - 그 파일의 `part_titles`(올릴 때 글 훑기 — 파일 자세히의 「파트:」 줄) — 옛 제목이 한 곳뿐이면 그 자리를 고친다. 여럿이면 어느 것이 이
      파트인지 몰라 그대로 두고 `part_titles: "ambiguous"` 로 말한다(`updated` · 없으면 `absent`).
    - 그 파일을 *INCLUDE 하는 주 덱들의 메타 — modelmeta 는 인클루드 닫힘까지 잰 값이라 옛 제목이 남는다. 인클루드가 나중에 올라올 때와 같은
      길(`_reinspect_includers`)로 다시 잰다(`reinspected` — 다시 잰 덱 이름들)."""
    import asyncio
    import os

    from app.modules.sessions import part_title as PT
    sess = await _require_session(db, user, session_id)
    if part_id <= 0:
        raise HTTPException(422, "part_id 는 1 이상입니다.")
    f = await svc.get_owned_file(db, user.id, session_id, body.file_id)
    if f is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "파일을 찾을 수 없습니다.")
    path = storage.abs_path(f.rel_path)
    data = await asyncio.to_thread(path.read_bytes)
    try:
        new, info = PT.rename(data, part_id, body.title)
    except PT.TitleError as exc:
        raise HTTPException(422, str(exc))
    tmp = path.with_name(path.name + ".kr_tmp_rename")
    await asyncio.to_thread(tmp.write_bytes, new)
    os.replace(tmp, path)
    f.sha256 = await asyncio.to_thread(storage.sha256_of, path)
    f.size_bytes = len(new)
    # 안쪽 묶음(modelmeta)도 새 묶음으로 — 제자리에서 고치면 옛 값도 함께 바뀌어 JSON 칸이 「안 바뀜」 으로 보이고 저장되지 않는다
    meta = dict(f.meta or {})
    if isinstance(meta.get("modelmeta"), dict):
        meta["modelmeta"] = dict(meta["modelmeta"])
    for holder in (meta, meta.get("modelmeta") if isinstance(meta.get("modelmeta"), dict) else None):
        if holder is None or not isinstance(holder.get("parts"), list):
            continue
        holder["parts"] = [({**p, **{k: body.title for k in ("title", "name") if k in p}}
                            if isinstance(p, dict) and str(p.get("pid", p.get("part_id", p.get("id")))) == str(part_id) else p)
                           for p in holder["parts"]]
    # 파일 자세히의 「파트:」 줄(part_titles — 올릴 때 글 훑기 · PID 가 없다) — 옛 제목이 한 곳뿐이면 그 자리만, 여럿이면 그대로 두고 말한다
    part_line = "absent"
    if isinstance(meta.get("part_titles"), list):
        hits = [i for i, t in enumerate(meta["part_titles"]) if isinstance(t, str) and t.strip() == info["old_title"]]
        if len(hits) == 1:
            meta["part_titles"] = [body.title if i == hits[0] else t for i, t in enumerate(meta["part_titles"])]
            part_line = "updated"
        elif hits:
            part_line = "ambiguous"
    f.meta = meta
    await db.commit()
    # 이 파일을 인클루드하는 주 덱 — 그 메타(modelmeta)는 인클루드 닫힘까지 잰 값이라 옛 제목이 남는다. 인클루드가 나중에 올라올 때와 같은
    # 길로 다시 잰다(덱마다 검사 한 번 · 트랜잭션을 열어 두지 않는다)
    redone = await svc._reinspect_includers(db, sess, f.filename, f.id)
    msg = f"파트 {part_id} 제목 「{info['old_title']}」 → 「{body.title}」(줄 {info['line_no']})"
    if part_line == "ambiguous":
        msg += " — 파일 자세히의 파트 줄은 같은 제목이 여럿이라 그대로 두었습니다"
    if redone:
        msg += f" — 이 파일을 인클루드하는 덱 {len(redone)}개의 메타를 다시 쟀습니다"
    return ok({"session_id": session_id, "file_id": f.id, "part_id": part_id, "title": body.title, "old_title": info["old_title"],
               "line_no": info["line_no"], "sha256": f.sha256, "part_titles": part_line, "reinspected": redone,
               "environment": settings.environment}, message=msg)


# ── 파생 · 계보(DF-RL1 · DF-RL7) ─────────────────────────────────────────
def _derive_fail(e):
    return fail(f"{e.error}: {e.detail}", status_code=e.status, data={"error": e.error, "detail": e.detail, **e.extra})


@router.post(
    "/sessions/{session_id}/derive",
    dependencies=[Depends(rate_limit("upload", settings.ratelimit_upload_per_min))],
)
async def derive_session(
    request: Request,
    session_id: str,
    plan: UploadFile | None = File(None, description="StepForge 이월 계획 plan.json(multipart 꼴)"),
    files: list[UploadFile] | None = File(None, description="계획 files 표의 동반 파일(field_<PID>.bin · fragment_<PID>.k · section_<PID>.k) — 이름 그대로"),
    linked_cad: str | None = Form(None, max_length=400, description='JSON 글 {"project_id", "revision"} — 비우면 계획의 cad.new.project_id'),
    dev_rev: str | None = Form(None, min_length=1, max_length=8, description="개발 단계 — 비우면 앞 세션 것"),
    name: str | None = Form(None, min_length=1, max_length=255, description="새 세션 이름 — 비우면 「앞 세션 이름 (plan_key)」"),
    rebind: str | None = Form(None, pattern="^(refuse|geometric)$", description="적용 옵션 — 그대로 넘긴다(비우면 바이너리 기본 refuse)"),
    rebind_tol: float | None = Form(None, gt=0, description="적용 옵션 — 그대로 넘긴다"),
    shared_nodes: str | None = Form(None, pattern="^(refuse|follow)$", description="적용 옵션 — 그대로 넘긴다(비우면 바이너리 기본 refuse)"),
    new_part_contacts: str | None = Form(None, pattern="^(report|inherit)$",
                                         description="적용 옵션 — 새 파트가 닮은 옛 파트의 접촉을 물려받나(비우면 바이너리 기본 report — 덱은 그대로 · 목록과 경고만)"),
    new_part_velocity: str | None = Form(None, pattern="^(report|inherit)$",
                                         description="적용 옵션 — 새 파트에 맞닿은 이웃 파트의 초기 속도를 거나(비우면 바이너리 기본 report — 경고만)"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """이월 계획 묶음으로 앞 세션에서 새 세션을 짓고 적용 잡을 건다(포털 이월 계약 v1.7 §5 단계 4 · 5 · 사용자 결정 12-12 DF-RL 1 · 6).

    multipart 한 요청 — plan.json 과 동반 파일. 묶음은 새 세션의 `carryover/<plan_key>/`(종류 carryover — 입력 덱으로 세지 않는다)에 흘려
    쓰고 계획의 files 표(sha256 · bytes)로 대조한다. 앞 세션 입력 파일에서 계획 deck.sha256 인 덱을 찾아 새 세션에 복사하고(종류 carryover)
    그 세션에서 `apply_carryover_plan` 잡을 건다 — 잡이 성공하면 산출 덱이 입력(input)이 된다(인클루드 덱은 닫힘째 적용한 뒤 펼침 잡이
    한 파일로 펼쳐 그 덱이 입력이 되고, 원래 닫힘 · 인클루드 줄이 남은 산출은 carryover). 주인 · 보이기 · task_key 는 앞 세션 것,
    dev_rev 는 준 값 또는 앞 세션 것. 같은 열쇠(앞 세션 · 계획 sha256 · 옵션)면 새로 짓지 않고 그 세션을 돌려준다(created false).
    파일마다 512 MB · 묶음 합 2 GB — 넘으면 413 과 넘은 파일 목록. 앞 세션 주인, 서비스 계정은 StepForge 에 묶인 앞 세션만(검토 D2).

    JSON 꼴(application/json · 사용자 결정 12-19 A3) — `{bundle_session_id, bundle_file_ids, linked_cad?, dev_rev?, name?, rebind?, rebind_tol?,
    shared_nodes?, new_part_contacts?, new_part_velocity?}` — 묶음이 이미 올라간 세션 파일(부른 사람이 읽을 수 있는 것)을 가리키면 서버 안에서 복사한다(MCP derive_session_from_carryover)."""
    from pydantic import ValidationError

    from app.modules.sessions import derive as D
    from app.modules.sessions.schemas import DeriveRefs, LinkedCad
    if plan is None:
        if not (request.headers.get("content-type") or "").lower().startswith("application/json"):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                "plan(multipart 파일) 또는 JSON 본문 {bundle_session_id, bundle_file_ids, …} 가 필요합니다")
        try:
            body = DeriveRefs.model_validate_json(await request.body())
        except ValidationError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, exc.errors(include_url=False, include_context=False))
        if body.dev_rev is not None:
            try:
                parse_stage(body.dev_rev.strip())
            except DataHubError as exc:
                return fail(f"bad_dev_rev: {exc}", status_code=status.HTTP_400_BAD_REQUEST, data={"error": "bad_dev_rev"})
        try:
            got = await D.derive_from_refs(db, user, session_id, body)
        except D.DeriveError as e:
            return _derive_fail(e)
        msg = (f"파생 세션 {got['session_id']} 을 지었습니다 — 적용 잡 {got['job_id']}" if got["created"]
               else f"같은 열쇠의 파생 세션 {got['session_id']} 이 이미 있습니다(새로 짓지 않음)")
        return ok(got, message=msg, status_code=201 if got["created"] else 200)
    cad = None
    if linked_cad is not None and linked_cad.strip():
        try:
            cad = LinkedCad.model_validate_json(linked_cad).model_dump()
        except ValidationError as exc:
            return fail(f"bad_linked_cad: linked_cad 는 JSON 글 {{\"project_id\", \"revision\"}} 입니다({exc.error_count()} 곳 틀림)",
                        status_code=422, data={"error": "bad_linked_cad"})
    if dev_rev is not None:
        dev_rev = dev_rev.strip()
        try:
            parse_stage(dev_rev)
        except DataHubError as exc:
            return fail(f"bad_dev_rev: {exc}", status_code=status.HTTP_400_BAD_REQUEST, data={"error": "bad_dev_rev"})
    parts = [D.Part(f.filename or "", f.size, f.file) for f in (files or [])]
    try:
        got = await D.derive(db, user, session_id, D.Part(plan.filename or D.PLAN_NAME, plan.size, plan.file), parts,
                             linked_cad=cad, dev_rev=dev_rev, name=name,
                             options={"rebind": rebind, "rebind_tol": rebind_tol, "shared_nodes": shared_nodes,
                                      "new_part_contacts": new_part_contacts, "new_part_velocity": new_part_velocity})
    except D.DeriveError as e:
        return _derive_fail(e)
    msg = (f"파생 세션 {got['session_id']} 을 지었습니다 — 적용 잡 {got['job_id']}" if got["created"]
           else f"같은 열쇠의 파생 세션 {got['session_id']} 이 이미 있습니다(새로 짓지 않음)")
    return ok(got, message=msg, status_code=201 if got["created"] else 200)


# ── 자리의 상세를 켠 덱(sessions/setdeck.py) ─────────────────────────────────────
@router.post("/sessions/{session_id}/set-deck", dependencies=[Depends(rate_limit("upload", settings.ratelimit_upload_per_min))])
async def build_set_deck(
    request: Request,
    session_id: str,
    config: UploadFile | None = File(None, description="구성 setconfig/1 JSON"),
    bundles: list[UploadFile] | None = File(None, description="켠 자리의 묶음 setdetail/1 zip — 자리의 차례와 상관없다"),
    choices: str | None = Form(None, max_length=1_000_000, description='고른 것 JSON 글 {"slots": {"<slot>": {"pids", "level", "alone"}}, "deck_file_id", "deck_units"}'),
    name: str | None = Form(None, min_length=1, max_length=255, description="새 세션 이름 — 비우면 「원본 세션 이름 — 구성 이름」"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """세트의 자리마다 부품 앱의 상세를 켠 덱을 원본 세션에서 새 세션에 짓는다(HWAXPortal docs/forge-cad/contract.md 7절).

    multipart 한 요청 — `config` 와 켠 자리의 `bundles`. 원본 세션은 그대로이고, 켜지 않은 자리의 부품 · 요소 · 절점 · 재질도 그대로다. 잡이 끝나면 켠
    덱 `<원본>_on.k` 와 기록 `<원본>_on.setdeck.json`(setdeck/1)이 새 세션의 입력 파일이 된다. 켠 덱의 세션을 주면 그 원본에서 짓는다.

    201 새로 지음(session_id · job_id) · 200 같은 고름으로 지은 것이 있거나(그 세션), 켠 자리가 없어 원본 그대로인 것(`state` off · `file_id`). 덱에 넣지 못한
    자리는 원래 메시로 두고 `cad_only`(조각이 없음 · 고름이 다름 · 자리를 모름)와 `refit`(status moved · refit)에 적는다. 그때 새 세션의 state 는 draft 라 자동
    해석으로 가지 않는다.
    422 `choice_needed` — `needs[]` {slot, what: pids · level · alone · deck_units · deck, why, options} 를 사람이 고른 뒤 같은 요청에 `choices` 를 실어 다시 보낸다. 한 번
    고른 것은 같은 원본 덱에서 다음에도 쓴다. 덱을 만들지 않는 거절 — 400 unreadable · bundle_mismatch · not_installed · bad_units · mirrored · bad_placement, 409
    pid_shared · already_on · include_missing · base_gone, 413 too_large(묶음 합 1,000 MB). 이웃과 절점을 나눠 쓰는 자리처럼 이음을 옮길 수 없으면 잡이
    실패하고 까닭이 잡에 남는다.

    JSON 꼴(application/json) — `{files_session_id, config_file_id, bundle_file_ids, slots?, deck_file_id?, deck_units?, name?}` — 구성과 묶음이 세션 파일로
    올라가 있을 때(MCP build_set_deck)."""
    from pydantic import ValidationError

    from app.modules.sessions import derive as D
    from app.modules.sessions import setdeck
    from app.modules.sessions.schemas import SetDeckChoices, SetDeckRefs
    opened: list = []
    try:
        if config is None:
            if not (request.headers.get("content-type") or "").lower().startswith("application/json"):
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "config(multipart 파일) 또는 JSON 본문 {files_session_id, config_file_id, …} 가 필요합니다")
            got = SetDeckRefs.model_validate_json(await request.body())
            name = got.name

            async def _open(fid: int) -> D.Part:
                f = await svc.get_readable_file(db, user, got.files_session_id, fid)
                path = storage.abs_path(f.rel_path) if f is not None else None
                if path is None or not path.is_file():
                    raise D.DeriveError(404, "not_found", f"세션 {got.files_session_id} 에 읽을 수 있는 file_id={fid} 가 없습니다")
                opened.append(path.open("rb"))
                return D.Part(f.filename.rsplit("/", 1)[-1], path.stat().st_size, opened[-1])
            first = await _open(got.config_file_id)
            rest = [await _open(i) for i in dict.fromkeys(got.bundle_file_ids)]
        else:
            got = SetDeckChoices.model_validate_json(choices) if choices and choices.strip() else SetDeckChoices()
            first, rest = D.Part(config.filename or "setconfig.json", config.size, config.file), [D.Part(f.filename or "", f.size, f.file) for f in bundles or []]
        out = await setdeck.build(db, user, session_id, first, rest, choices={k: v.model_dump(exclude_none=True) for k, v in got.slots.items()},
                                  deck_file_id=got.deck_file_id, deck_units=got.deck_units, name=name)
    except ValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, exc.errors(include_url=False, include_context=False, include_input=False))
    except D.DeriveError as e:
        return _derive_fail(e)
    finally:
        for h in opened:
            h.close()
    left = f" 덱에 넣지 않은 자리 {len(out['cad_only']) + len(out['refit'])}곳." if out["cad_only"] or out["refit"] else ""
    msg = (f"켠 자리가 없어 원본 덱 그대로입니다(세션 {out['session_id']})." if out["state"] == "off" else
           f"자리 {len(out['on'])}곳의 상세를 켠 덱을 세션 {out['session_id']} 에 짓습니다." if out["created"] else
           f"같은 고름으로 지은 덱이 세션 {out['session_id']} 에 있습니다.") + left
    return ok(out, message=msg, status_code=201 if out["created"] else 200)


@router.get("/sessions/{session_id}/set-deck")
async def read_set_deck(session_id: str, file_id: int | None = Query(None, ge=1, description="볼 덱 — 비우면 주 덱"),
                        user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """이 세션의 덱에 어느 자리의 상세가 들어 있나 — `state` none(기록 없음) · building · failed · off(원본을 고친 덱) · on · mismatch(기록과 덱이 다름),
    `record`(setdeck/1 — 켠 자리마다 빠진 부품과 들어온 부품, 바뀐 접촉과 세트, 질량 차이, 덱에 넣지 못한 자리, 뒤에 더 고친 도구), `base_session_id`."""
    from app.modules.sessions import derive as D
    from app.modules.sessions import setdeck
    try:
        return ok(await setdeck.look(db, user, session_id, file_id))
    except D.DeriveError as e:
        return _derive_fail(e)


@router.get("/sessions/{session_id}/lineage")
async def session_lineage(
    session_id: str,
    view: str = Query("summary", pattern="^(summary|refusals|children)$",
                      description="summary 계보 · 적용 요약(1,500 자 안) · refusals 거절 줄 쪽 · children 이 세션의 파생 쪽"),
    cursor: str | None = Query(None, max_length=200, description="refusals · children 쪽 — 앞 응답의 next_cursor 그대로"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """세션의 계보 — 앞 세션(가까운 것부터 다섯) · 파생 수 · 계보의 머리(볼 수 없으면 null) · 지금 걸음 잡 상태 · 적용 요약 또는 쪽 보기(DF-RL1 ·
    DF-RL7). 읽으며 놓친 걸음을 민다 — 적용이 끝난 인클루드 덱 파생에 펼침 잡이 없으면 주인 이름으로 하나 건다(사용자 결정 12-20 Q-E — 그대로)."""
    from app.modules.sessions import derive as D
    try:
        return ok(await D.lineage(db, user, session_id, view=view, cursor=cursor))
    except D.DeriveError as e:
        return _derive_fail(e)


# ── 부착 검토 — 이웃이 바뀌었는데 그대로 둔 덱 전용 부품(sessions/attachment.py) ──────────────────
@router.get("/sessions/{session_id}/attachment-review")
async def attachment_review(session_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """이월 파생에 남은 부착 검토 — `status`(none · pending · chosen) · `rows`(그대로 둔 부품과, 닿은 이웃이 한 일) · `inherited`(앞 덱에서 정하지 않고
    넘어온 줄) · `candidates`(같은 앞 세션 · 같은 새 판에서 지은 안 — 이동 · 덱 · 잡 상태 · 정한 것). 보이는 세션이면 읽는다. pending 이면 자동 해석의
    확인(`/auto/check`)이 human_input 으로 멈춘다."""
    from app.modules.sessions import attachment as A
    return ok(await A.review(db, user, await _require_viewable(db, user, session_id)))


@router.post("/sessions/{session_id}/attachment-review")
async def choose_attachment(session_id: str, body: AttachmentChoice, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """이 세션의 덱을 쓰기로 정한다 — 세션 주인만(게이트웨이 서비스 계정은 403). 본 덱의 지문이 지금 것과 다르면 409. 같은 무리의 다른 안에 남긴 결정은
    풀리고, 이 세션이 `/auto/changes` 의 마지막에 다시 나온다."""
    from app.modules.sessions import attachment as A
    from app.modules.sessions import derive as D
    s = await _require_session(db, user, session_id)
    try:
        return ok(await A.choose(db, user, s, body.deck_sha256, body.note), message="쓸 덱을 정했습니다")
    except D.DeriveError as e:
        return _derive_fail(e)


@router.post(
    "/sessions/{session_id}/attachment-review/follow",
    dependencies=[Depends(rate_limit("upload", settings.ratelimit_upload_per_min))],
)
async def follow_attachment(session_id: str, body: AttachmentFollow, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """그대로 둔 부품을 옮긴 안을 새 세션으로 짓는다 — 이웃의 강체 이동을 따라가거나 제자리에서, 준 거리만큼 더. 이 세션과 앞 세션은 바뀌지 않는다. 같은
    이동이면 처음 지은 세션을 돌려준다(created false). 지은 안은 고르기 전까지 자동 해석의 원천이 아니다. 세션 주인만."""
    from app.modules.sessions import attachment as A
    from app.modules.sessions import derive as D
    s = await _require_session(db, user, session_id)
    try:
        got = await A.follow(db, user, s, [m.model_dump() for m in body.moves])
    except D.DeriveError as e:
        return _derive_fail(e)
    msg = "옮긴 안을 지었습니다 — 적용 잡이 덱을 만듭니다" if got["created"] else "같은 이동으로 지은 안이 이미 있습니다"
    return ok(got, message=msg, status_code=201 if got["created"] else 200)


@router.get(
    "/sessions/{session_id}/attachment-review/faces",
    dependencies=[Depends(rate_limit("surface", settings.ratelimit_upload_per_min))],
)
async def attachment_faces(session_id: str, pid: int = Query(..., ge=1, description="그대로 둔 부품"), leader: int = Query(..., ge=1, description="닿은 이웃"),
                           user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """두 부품을 묶는 TIED 접촉(`tie`)과, 원본 · 안마다 묶일 자리의 절점 수 · 새로 벗어난 수 · 겹친 넓이(`counts`), 위에서 본 윤곽(`drawing`). `preview` 는
    덱을 짓기 전에 미리 센 것 — 이웃을 따라 옮긴 자리와, 거기서 X · Y 로 더 옮겨 벗어난 절점을 줄인 자리다. 덱의 기하에서 센 수이고 솔버로 확인하지
    않았다(`solver_verified` 는 늘 false). 재지 못하면 `reason` 에 까닭."""
    from app.modules.sessions import attachment as A
    from app.modules.sessions import derive as D
    s = await _require_viewable(db, user, session_id)
    try:
        return ok(await A.faces(db, user, s, pid, leader))
    except D.DeriveError as e:
        return _derive_fail(e)


@router.get("/sessions/{session_id}/owner")
async def session_owner(session_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """세션 주인의 이메일과 공개 범위(visibility) — 자동 서비스 계정만, StepForge 과제에 묶인 세션(linked_cad.project_id)만. 그 밖은 까닭을
    가르지 않고 404(사용자 결정 12-22 「좁게 연다」 — 포털이 덱을 자동 등록하기 전에 주인의 StepForge 권한을 보려고 읽는다). 목록 · 계보 · MCP 에는
    싣지 않는다. 읽을 때마다 로그에 부른 계정과 세션 id 를 남긴다(주인 이메일은 남기지 않는다).
    공개 범위는 포털이 비공개 세션의 덱을 저절로 등록하지 않으려고 같은 때의 값으로 함께 본다(사용자 결정 12-22 「더한다」)."""
    from app.modules.auto.services import is_service
    from app.modules.sessions import derive as D
    s = await db.get(Session, session_id) if is_service(user) else None
    owner = await db.get(User, s.user_id) if s is not None and D._linked(s) else None
    if owner is None:
        raise HTTPException(status_code=404, detail="세션을 찾을 수 없습니다.")
    log.info("session owner read — by=%s session=%s", user.email, session_id)
    return ok({"session_id": s.id, "owner": {"email": owner.email}, "visibility": s.visibility})


# ── 일괄 덱(DF-RL4 · 5 플랫폼 몫 — 사용자 결정 12-19 E1 · E2 · E3) ──────────────────────
@router.post("/sessions/{session_id}/variants")
async def submit_variants(
    session_id: str,
    body: VariantsSubmit,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """일괄 덱 잡 하나를 건다 — 변수 · 후보를 세션의 variants/_in/<본문 sha256 앞 12>/ 에 generated 파일로 쓰고 deck_variants(output variants)를
    낸다. 후보 덱은 variants/<일괄 열쇠 12>/<값 지문 12>.k(파일 종류 variant — 입력 덱으로 세지 않는다 · 같은 값 지문은 다시 짓지 않는다).
    후보 하나라도 거절이면 잡은 실패(rc 1)지만 지은 덱은 남는다. 세션 주인만."""
    from app.modules.jobs.schemas import JobRead
    from app.modules.sessions import derive as D
    from app.modules.sessions import variants as V
    try:
        job = await V.submit(db, user, session_id, model=body.model, variables=body.variables, candidates=body.candidates, bases=body.bases)
    except D.DeriveError as e:
        return _derive_fail(e)
    return ok(JobRead.model_validate(job).model_dump(), message="일괄 덱 작업이 큐에 등록되었습니다.", status_code=201)


@router.post("/sessions/{session_id}/variants/{file_id}/promote")
async def promote_variant(
    session_id: str,
    file_id: int,
    body: VariantPromote | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """일괄 후보 덱 하나를 자식 세션으로 올린다 — 주인 · 보이기 · task_key · dev_rev 는 기준 세션 것, 후보 덱이 입력 덱, derived_from 은 기준
    세션 · 값 지문(plan_key 자리) · 연결 CAD 도 물려받는다. 같은 덱(같은 값 지문 · 같은 덱 sha256)을 다시 올리면 일괄이 달라도 처음 자식
    세션(created false — 사용자 결정 12-20 Q-A (나)). 세션 주인만."""
    from app.modules.sessions import derive as D
    from app.modules.sessions import variants as V
    try:
        got = await V.promote(db, user, session_id, file_id, name=body.name if body else None)
    except D.DeriveError as e:
        return _derive_fail(e)
    msg = f"후보를 세션 {got['session_id']} 으로 올렸습니다" if got["created"] else f"이미 올린 후보입니다 — 세션 {got['session_id']}"
    return ok(got, message=msg, status_code=201 if got["created"] else 200)


@router.get("/sessions/{session_id}/files/{file_id}/variant-candidates")
async def variant_candidates(
    session_id: str,
    file_id: int,
    cursor: str | None = Query(None, max_length=200, description="다음 쪽 — 앞 응답의 next_cursor 그대로"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """덱의 변수 후보(셸 두께 · 접촉 마찰 · 재질 · 파트 옮김 · 질량 더하기)를 20 줄 쪽으로 — 업로드 메타에서 읽는다(다시 재지 않는다)."""
    from app.modules.sessions import derive as D
    from app.modules.sessions import variants as V
    try:
        return ok(await V.candidates(db, user, session_id, file_id, cursor))
    except D.DeriveError as e:
        return _derive_fail(e)


@router.delete("/sessions/{session_id}")
async def delete_session(
    session_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    s = await _require_session(db, user, session_id)
    await svc.delete_session(db, s)
    return ok(message="세션이 삭제되었습니다.")


# ── files ───────────────────────────────────────────────────────────
@router.post(
    "/sessions/{session_id}/files",
    dependencies=[Depends(rate_limit("upload", settings.ratelimit_upload_per_min))],
)
async def upload_files(
    session_id: str,
    files: list[UploadFile] = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    s = await _require_session(db, user, session_id)
    cap = settings.max_upload_mb * 1024 * 1024
    created = []
    for uf in files:
        # Reject oversized parts BEFORE buffering the whole body into memory,
        # using the part's declared size when available.
        if uf.size is not None and uf.size > cap:
            raise HTTPException(
                status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                f"{uf.filename}: 파일이 너무 큽니다 (최대 {settings.max_upload_mb}MB)",
            )
        raw = await uf.read()
        if len(raw) > cap:  # fallback when size wasn't declared
            raise HTTPException(
                status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                f"{uf.filename}: 파일이 너무 큽니다 (최대 {settings.max_upload_mb}MB)",
            )
        # 이월 묶음 자리(carryover/ — 게이트웨이 artifact_to_dynaforge_session 이 그 접두로 올린다)는 종류 carryover — 입력 덱으로 세지 않아
        # 앞 세션의 deck_ready · 입력 지문이 그대로다(검토 결정 12-19 — 묶음 조각 .k 가 입력이 되어 deck_ready 가 false 로 바뀌었다)
        kind = "carryover" if storage.safe_relpath(uf.filename or "file").startswith("carryover/") else "input"
        row = await svc.add_uploaded_file(db, s, filename=uf.filename or "file", raw=raw, kind=kind)
        created.append(FileRead.model_validate(row).model_dump())
    # 인클루드가 빠져 있으면 **여기서** 귀띔한다 — 덱을 고쳐 쓰는 op 은 인클루드 안을 고치지 않아 그대로 성공하고,
    # 깨진 것은 산출물이라 LS-DYNA 에 넣고 나서야 드러난다. 막지는 않는다(순서가 달라 아직 안
    # 올라왔을 수 있다). 자세한 목록은 GET /sessions/{id}/includes, 강제는 잡 생성 때.
    # ⚠ data 는 **리스트 그대로** 둔다 — 프론트·MCP·회귀가 `data[0]` 을 읽는다.
    missing = await svc.include_status(db, session_id, unread=True)
    msg = f"{len(created)}개 파일 업로드됨"
    if missing:
        n = sum(len(v["missing"]) for v in missing.values())
        msg += f" — ⚠ 참조된 *INCLUDE {n}개가 세션에 없습니다 (GET /sessions/{session_id}/includes)"
    return ok(created, message=msg, status_code=201)


@router.post(
    "/sessions/{session_id}/files/import",
    dependencies=[Depends(rate_limit("upload", settings.ratelimit_upload_per_min))],
)
async def import_files(
    session_id: str,
    body: FileImport,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """보이는 남의 세션의 파일을 내 세션으로 가져온다(같은 그룹 공유 · 사용자 결정 12-01 「보기 · 받기 + 내 세션으로 가져오기」).

    원본 세션은 읽기 판정(보이면)으로, 대상 세션은 주인만. 원본은 건드리지 않는다. 파일은 원본 세션 안의 상대 경로 그대로(인클루드 꼴 —
    이름이 겹치면 업로드처럼 `_1`) 넣고 `meta.imported_from` 에 출처(세션 · 파일 · 주인 · sha256 · 때)를 남긴다. 하나라도 못 찾으면 아무것도
    가져오지 않는다."""
    target = await _require_session(db, user, session_id)
    if body.from_session_id == session_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "같은 세션입니다 — 가져올 것이 없습니다")
    src = await svc.get_viewable_session(db, user, body.from_session_id)
    if src is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "원본 세션을 찾을 수 없거나 볼 수 없습니다.")
    picked = []
    for fid in dict.fromkeys(body.file_ids):
        f = await svc.get_viewable_file(db, user, body.from_session_id, fid)
        if f is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"원본 세션에 file_id={fid} 가 없습니다.")
        picked.append(f)
    cap = settings.max_upload_mb * 1024 * 1024
    owner = await db.get(User, src.user_id)
    created = []
    for f in picked:
        path = storage.abs_path(f.rel_path)
        if not path.is_file():
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"{f.filename}: 원본 파일이 디스크에 없습니다.")
        if path.stat().st_size > cap:
            raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                                f"{f.filename}: 파일이 너무 큽니다 (최대 {settings.max_upload_mb}MB)")
        raw = await asyncio.to_thread(path.read_bytes)
        row = await svc.add_uploaded_file(db, target, filename=f.filename, raw=raw)
        row.meta = {**(row.meta or {}), "imported_from": {
            "session_id": src.id, "session_name": src.name, "file_id": f.id, "filename": f.filename,
            "owner": owner.email if owner is not None else None, "sha256": f.sha256,
            "at": datetime.now(timezone.utc).isoformat()}}
        await db.commit()
        await db.refresh(row)
        created.append(FileRead.model_validate(row).model_dump())
    missing = await svc.include_status(db, session_id, unread=True)
    msg = f"{len(created)}개 파일을 가져옴(원본 {src.name})"
    if missing:
        n = sum(len(v["missing"]) for v in missing.values())
        msg += f" — ⚠ 참조된 *INCLUDE {n}개가 세션에 없습니다 (GET /sessions/{session_id}/includes)"
    return ok(created, message=msg, status_code=201)


@router.get("/sessions/{session_id}/includes")
async def session_includes(
    session_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """이 세션의 덱 묶음 — 주 덱, 인클루드, 그리고 참조하는 `*INCLUDE` 가 실제로 올라와 있나.

    덱을 가져갈 때 이 한 번이면 된다 — `main_deck` · `top_decks`(주 덱을 못 정했을 때의 후보)와 `files`(입력 파일마다 file_id · 덱에서의 상대
    경로인 filename · sha256 · size_bytes · role main(주 덱) · include(주 덱이 부름) · other).

    덱을 고쳐 쓰는 op 은 주 덱만 고치고 **출력 덱에 그 `*INCLUDE` 줄을 보존한다**(분석 op 은 함께 읽는다) —
    그래서 인클루드가 빠져도 그 op 은 성공하고, 산출물을 LS-DYNA 에 넣을 때 깨진다. 실행 전에 이걸로 확인하라. `*INCLUDE_TRANSFORM` 처럼 따라가지
    않는 카드가 부르는 파일도 함께 본다."""
    await _require_viewable(db, user, session_id)
    st = await svc.include_status(db, session_id, unread=True)
    files = [f for f in await svc.list_files(db, session_id) if f.kind == "input"]
    deck = svc.deck_row(files)
    main = (deck["main_deck"] or {}).get("filename")
    pulled = svc.pulled_in(files, main) if main else set()
    return ok({"ok": not st, "missing_by_file": st, **deck,
               "files": [{"file_id": f.id, "filename": f.filename, "sha256": f.sha256, "size_bytes": f.size_bytes,
                          "role": "main" if f.filename == main else "include" if f.filename in pulled else "other"} for f in files]})


@router.get("/sessions/{session_id}/files")
async def list_files(
    session_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """파일 목록 — 보이는 세션, 또는 게이트웨이 서비스 계정이 읽는 StepForge 에 묶인 세션(사용자 결정 12-19 A2)."""
    if await svc.get_listable_session(db, user, session_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "세션을 찾을 수 없습니다.")
    files = await svc.list_files(db, session_id)
    return ok([FileRead.model_validate(f).model_dump() for f in files])


@router.get("/sessions/{session_id}/files/{file_id}")
async def get_file(
    session_id: str,
    file_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    f = await svc.get_readable_file(db, user, session_id, file_id)
    if f is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "파일을 찾을 수 없습니다.")
    return ok(FileRead.model_validate(f).model_dump())


@router.get("/sessions/{session_id}/files/{file_id}/inspect")
async def inspect_file(
    session_id: str,
    file_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Cached metadata (nodes/elements/parts/bbox/*INCLUDE/keywords/modelmeta)."""
    f = await svc.get_readable_file(db, user, session_id, file_id)
    if f is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "파일을 찾을 수 없습니다.")
    # sha256 은 파일 행의 것(덱 판을 가리는 지문 — 리스크 앱 RK-06 이 여기서 찾는다, 2026-11-17)
    return ok({"filename": f.filename, "sha256": f.sha256, "meta": f.meta or {}})


def _pid_list(pids: str | None) -> list[int] | None:
    if not pids:
        return None
    out = sorted({int(x) for x in pids.split(",")})
    if len(out) > 500:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "pids 는 500 개까지입니다.")
    return out


@router.get("/sessions/{session_id}/files/{file_id}/overview")
async def deck_overview_of_file(
    session_id: str,
    file_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """덱 하나의 요지 — 질량 · 크기 · 단위계(`unit` — 밀도의 크기로 짐작), 질량이 큰 파트, 재질 종류, 시간 간격(`time_step` — 가장 작은 요소의 길이 ÷
    음속 × 0.9 의 어림 · 정하는 파트 · 그 파트만 풀면 몇 배 빨라지는지), 해석 설정(`run`), 돌릴 준비(`ready[]` — ok · missing · unknown 과 채우는
    오퍼레이션 `op`), 눈에 띄는 것(`findings[]` — error · warn · info 차례), 한 줄 요지(`headline`). 올릴 때 잰 메타만 읽어 바로 답한다. 합격 · 불합격은
    가르지 않는다. K파일이 아니거나 재지 못했으면 `measured` 가 false 이고 까닭이 `why` 에 있다."""
    f = await _require_viewable_file(db, user, session_id, file_id)
    lost, cards, whole = deck_overview.closure(svc, await svc.list_files(db, session_id), f)
    return ok({"session_id": session_id, "file_id": f.id, "filename": f.filename,
               **await asyncio.to_thread(deck_overview.overview, f.meta, missing=lost, cards=cards, whole=whole)})


async def _surface_of(db, user, session_id: str, file_id: int) -> tuple[SessionFile, str, str]:
    """보이는 파일과 그 표면의 열쇠 조각 둘(덱의 지문 · 세션의 올린 파일 지문 묶음 — 인클루드가 바뀌면 다시 잰다)."""
    f = await svc.get_viewable_file(db, user, session_id, file_id)
    if f is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "파일을 찾을 수 없습니다.")
    files = await svc.list_files(db, session_id)
    return f, f.sha256 or f"file:{f.id}", surfmesh.session_signature([(x.filename, x.sha256) for x in files if x.kind == "input" or x.id == f.id])


async def _surface(db, user, session_id: str, file_id: int, mode: str, pids: str | None) -> tuple["surfmesh.SurfMesh", list[int] | None]:
    """보이는 파일의 표면을 캐시에서 꺼내거나 만든다."""
    f, sha, sig = await _surface_of(db, user, session_id, file_id)
    pl = _pid_list(pids)
    # 읽기는 끝났다 — 표면을 만드는 바이너리(캐시가 없으면 최대 surface_mesh_timeout_s)가 도는 동안 트랜잭션을 열어 두지 않는다(바뀐 것
    # 목록의 울타리가 그 시작에 멈춘다 · changes/services.py 머리글). 읽은 객체는 만료되지 않는다(expire_on_commit=False).
    await db.commit()
    try:
        sm = await surfmesh.get_surface(storage.abs_path(f.rel_path), file_sha=sha, session_sig=sig, mode=mode, pids=pl)
    except surfmesh.SurfMeshError as e:
        raise HTTPException(e.status, e.message)
    return sm, pl


@router.get("/sessions/{session_id}/files/{file_id}/surface-mesh",
            dependencies=[Depends(rate_limit("surface", settings.ratelimit_upload_per_min))])
async def surface_mesh(
    session_id: str,
    file_id: int,
    mode: str = Query("auto", pattern="^(auto|parts|outer)$", description="parts 파트별 경계면 · outer 겉면 · auto 파트별을 해 보고 넘치면 겉면"),
    pids: str | None = Query(None, pattern=r"^\d+(,\d+)*$", max_length=4000, description="이 파트들만(쉼표) — 큰 덱에서 고른 부품을 자세히"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """3D 뷰어 표면의 요지 — 파트 표(삼각형 구간 · bbox) · 셈 · 뺀 것 · 쓴 꼴(`mode_used` · `fallback`) · 바이너리 주소(`bin_url`).

    같은 그룹 보기 B(사용자 결정 12-02). 읽기 판정(보이면). 잡 없이 API 에서 바이너리 `surfmesh` 를 돌려 캐시에 둔다(같은 덱 · 같은 꼴은 한 번).
    """
    sm, pl = await _surface(db, user, session_id, file_id, mode, pids)
    q = f"?mode={sm.mode_used}" + (f"&pids={','.join(map(str, pl))}" if pl else "")
    return ok({**sm.summary, "mode_requested": mode, "mode_used": sm.mode_used, "fallback": sm.fallback, "cache": sm.cache,
               "bin_url": f"/sessions/{session_id}/files/{file_id}/surface-mesh.bin{q}"})


@router.get("/sessions/{session_id}/files/{file_id}/surface-mesh.bin")
async def surface_mesh_bin(
    session_id: str,
    file_id: int,
    mode: str = Query("auto", pattern="^(auto|parts|outer)$"),
    pids: str | None = Query(None, pattern=r"^\d+(,\d+)*$", max_length=4000),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """3D 뷰어 표면 바이너리(KRSM v1 — 꼭짓점 · 절점 번호 · 삼각형 · 요소 번호). 요지(`…/surface-mesh`)와 같은 열쇠의 캐시다."""
    sm, _ = await _surface(db, user, session_id, file_id, mode, pids)
    return FileResponse(sm.bin_path, media_type="application/octet-stream", filename="surface.krsm")


_THUMBS = asyncio.Semaphore(1)       # 표면을 동시에 둘까지 만드는 자리 가운데 작은 그림은 하나만 쓴다 — 목록을 여는 일이 3D 보기를 막지 않게


@router.get("/sessions/{session_id}/files/{file_id}/thumbnail.png", dependencies=[Depends(rate_limit("thumbnail", settings.ratelimit_upload_per_min * 6))])
async def deck_thumbnail(
    session_id: str,
    file_id: int,
    if_none_match: str | None = Header(None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """덱의 작은 그림(PNG 480 × 320 · 배경이 비친다) — 3D 뷰어의 겉면과 같은 표면 · 같은 파트 색. 덱이 같으면 한 번만 그린다. 그릴 면이 없거나 덱이 너무 크면
    까닭과 함께 4xx 다. 브라우저는 볼 때마다 묻고(ETag), 덱도 올린 파일도 그대로면 그리지 않고 304 다 — 하루 동안 묻지 않던 때는 인클루드를 올리거나 같은
    이름의 산출을 다시 낸 뒤에도 옛 그림이 보였다."""
    _, sha, sig = await _surface_of(db, user, session_id, file_id)
    tag = f'"{surfmesh.cache_key(sha, sig, "outer", None, settings.surface_mesh_outer_max_triangles)}-{thumbnail.VERSION}"'
    kept = {"Cache-Control": "private, no-cache", "ETag": tag}
    await db.commit()          # 차례를 기다리는 동안 DB 연결을 붙잡지 않는다(카드 스물넷이 한꺼번에 부른다)
    if if_none_match and tag in if_none_match:
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=kept)
    async with _THUMBS:
        sm, _ = await _surface(db, user, session_id, file_id, "outer", None)
        try:
            path = await asyncio.to_thread(thumbnail.ensure, sm.bin_path, sm.summary)
        except (ImportError, ValueError) as e:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"작은 그림을 그리지 못했습니다 — {e}")
    return FileResponse(path, media_type="image/png", headers=kept)


async def _deck_and_sig(db, user, ref) -> tuple:
    f = await svc.get_viewable_file(db, user, ref.session_id, ref.file_id)
    if f is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"덱을 찾을 수 없습니다(세션 {ref.session_id} · 파일 {ref.file_id}).")
    files = await svc.list_files(db, ref.session_id)
    sig = [f.sha256 or f"file:{f.id}", surfmesh.session_signature([(x.filename, x.sha256) for x in files if x.kind == "input" or x.id == f.id])]
    return f, sig


@router.post("/section-compare", dependencies=[Depends(rate_limit("surface", settings.ratelimit_upload_per_min))])
async def section_compare(
    body: SectionCompare,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """두 덱을 한 평면으로 잘라 단면 그림(SVG)과 요지 — 다른 세션 · 다른 과제의 덱도(둘 다 보이면). 엔진은 `section`.

    같은 그룹 보기 C1(사용자 결정 12-02 — 두 과제 단면 비교 「둘 다」 의 그림 쪽). 잡 없이 API 에서 그리고 캐시에 둔다. panels 는 덱마다 축 ·
    축척을 따로, overlay 는 같은 평면으로 겹친다(두 번째 덱이 점선). at 을 비우면 bbox 가운데.
    """
    fa, sa = await _deck_and_sig(db, user, body.a)
    fb, sb = (await _deck_and_sig(db, user, body.b)) if body.b else (None, None)
    params = body.model_dump(include={"axis", "at", "mode", "isotropic", "width", "height"})
    # 읽기는 끝났다 — 단면을 그리는 바이너리(캐시가 없으면 덱마다 한 번)가 도는 동안 트랜잭션을 열어 두지 않는다(_surface 와 같은 까닭 —
    # 바뀐 것 목록의 울타리가 그 시작에 멈춘다). 읽은 객체는 만료되지 않는다(expire_on_commit=False).
    await db.commit()
    try:
        summary, svg, cache = await section_view.compare(storage.abs_path(fa.rel_path), sa,
                                                         storage.abs_path(fb.rel_path) if fb else None, sb, params)
    except surfmesh.SurfMeshError as e:
        raise HTTPException(e.status, e.message)
    return ok({"summary": summary, "svg": svg, "cache": cache,
               "a": {"session_id": body.a.session_id, "file_id": fa.id, "filename": fa.filename},
               "b": {"session_id": body.b.session_id, "file_id": fb.id, "filename": fb.filename} if fb else None})


async def _pick_session(db, user, pick, what: str):
    s = await svc.get_viewable_session(db, user, pick.session_id)
    if s is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{what}: 세션 {pick.session_id} 이 없거나 볼 수 없습니다.")
    return s


async def _pick_deck(db, s, pick, what: str, *, taken: list[dict] | None = None, like: set[str] | None = None) -> tuple:
    """견줄 덱 하나 → (파일, 그 세션의 파일들). file_id 가 없으면 주 덱 — 부품 앱이 가져간 파일(taken)이 적혀 있으면 그 가운데서 먼저 찾고
    (가져간 뒤 바뀐 파일은 이름으로 — sha256 만 보면 안 바뀐 인클루드 조각을 원본으로 고른다), 후보가 여럿이면(앱이 참고용 덱도 같이 올린 세션) 다른 쪽의 덱과 이름이 같은 것(like)을 고른다 — 그런 것도 여럿이면 고르지 않는다."""
    files = await svc.list_files(db, s.id)
    if pick.file_id is not None:
        f = next((x for x in files if x.id == pick.file_id), None)
        if f is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"{what}: 세션 {s.id} 에 파일 {pick.file_id} 이 없습니다.")
        return f, files
    inputs = [f for f in files if f.kind == "input"]
    shas, names = ({t.get(k) for t in taken or []} for k in ("sha256", "filename"))
    top = auto_svc.top_decks([f for f in inputs if f.sha256 in shas or f.filename in names]) if taken else []
    if len(top) != 1:
        top = auto_svc.top_decks(inputs)
    if len(top) > 1 and like:
        top = [f for f in top if f.filename in like] or top
    if len(top) != 1:
        size = lambda f: (f.meta or {}).get("elements") or 0
        top = sorted(top, key=lambda f: (-size(f), f.id))                                     # 콘솔이 먼저 보이는 덱이 맨 앞이다
        names = " · ".join(f"{f.id}({f.filename}{f', 요소 {size(f):,}개' if size(f) else ''})" for f in top[:10])
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            f"{what}: 세션 {s.id} 의 주 덱을 하나로 정할 수 없습니다 — " + (f"file_id 를 적으십시오. 후보(요소가 많은 차례) {names}" if top else "올라온 덱이 없습니다."))
    return top[0], files


@router.post("/deck-compare")
async def compare_decks(
    body: DeckCompare,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """b(새 덱)가 a(원본)와 무엇이 다른지 — 합계, 없어진 · 새로 생긴 · 바뀐 파트와 접촉, 그리고 점검 줄.

    부품 앱이 돌려준 덱을 볼 때는 `{"b": {"session_id": …}}` 만 보내면 된다 — a 는 그 세션의 계보(derived_from)에서, 파일은 주 덱에서 찾는다
    (주 덱 후보가 여럿이면 다른 쪽과 이름이 같은 것 — 양쪽 다 여럿이면 이름이 하나만 겹칠 때 그것).
    올릴 때 잰 메타를 읽으므로 바로 답한다(`*CONTROL_SHELL` 만 그 카드가 든 파일에서 읽는다). 값은 덱 단위 그대로다. `verdict` — broken(error 가 있다) · check(warn 이 있다) · ok. `checks[]` 의
    낱말 — include_missing · include_not_read · include_repeated · newer_upload · end_missing · not_measured · mesh_invalid · ref_dangling · element_collision · part_duplicate ·
    contact_side_empty · contact_lost · card_gone · density_unit · modulus_unit · out_of_place · sticks_out · mass_shift · part_gone · part_without_elements · layer_order · contact_plane ·
    source_changed(warn 이상) · tied_area(두 쪽이 마주 보지 않으면 warn, 넓이만 달라졌으면 info) ·
    part_alone · mass_unknown · empty_part · line_part · orphan_nodes · contacts_unknown · contacts_partial · contact_unresolved · same_file(info). 두 값의 목록은 늘
    [a, b] 차례다. 세트에서 상세를 켠 덱(`<덱>.setdeck.json` 이 있는 덱)은 켠 부품을 자리와 몸체 이름으로 짝짓고(paired_by_place info · 바뀐 파트 줄의 `pid_a`), `set.slots[]` 에
    자리마다 두 덱이 고른 상세 {slot, replaced, a, b, same} 를 싣는다(기록이 없으면 `set` 은 null. 자리를 모르는 기록이면 `slot` 이 null 이고 `replaced` 가 원본에서 빠진 부품의 이름이다). 기록과 지문이 다르면 record_mismatch(warn). 견주지 않는 것 — 하중 곡선과 표의 값, 접촉의 마찰 말고 나머지 칸, 섹션의 옵션, 셸의 법선, 세트의 구성, 빔 · 스프링 · 집중 질량의 수와 값."""
    sb = await _pick_session(db, user, body.b, "b")
    origin = sb.derived_from if isinstance(sb.derived_from, dict) else {}
    pick, taken = body.a, None
    if pick is None:
        if not origin.get("session_id"):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                f"a: 세션 {sb.id} 에는 계보가 없어 원본을 찾을 수 없습니다 — a 에 원본 세션을 {{\"session_id\": …}} 로 적으십시오.")
        from app.modules.sessions.schemas import DeckPick
        pick, taken = DeckPick(session_id=origin["session_id"]), origin.get("files")
    if body.a is None and await svc.get_viewable_session(db, user, pick.session_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"a: 계보에 적힌 원본 세션 {pick.session_id} 이 지워졌거나 볼 수 없습니다 — a 에 견줄 세션을 적으십시오.")
    sa = await _pick_session(db, user, pick, "a")
    # 파일을 적은 쪽을 먼저 정한다 — 적지 않은 쪽의 후보가 여럿이면 그것과 이름이 같은 것이다
    if body.b.file_id is not None:
        fb, files_b = await _pick_deck(db, sb, body.b, "b")
        fa, files_a = await _pick_deck(db, sa, pick, "a", taken=taken, like={fb.filename} if sa.id != sb.id else None)
    else:
        theirs = {f.filename for f in auto_svc.top_decks([f for f in await svc.list_files(db, sb.id) if f.kind == "input"])} if sa.id != sb.id else None
        fa, files_a = await _pick_deck(db, sa, pick, "a", taken=taken, like=theirs)
        fb, files_b = await _pick_deck(db, sb, body.b, "b", like={fa.filename} if sa.id != sb.id else None)

    shas = {f.sha256 for f in files_a}
    moved = [t["filename"] for t in origin.get("files") or [] if t.get("sha256") not in shas] if sa.id == origin.get("session_id") else []
    # 같은 이름으로 다시 올린 파일은 `_1` 이 붙는다 — 덱이 부르는 것은 먼저 올린 것이라, 고친 파일을 올리고도 옛 파일을 본다
    used = svc.pulled_in(files_b, fb.filename)
    old = {f.filename: f for f in files_b if f.kind == "input" and f.filename in used}
    newer = []
    for f in sorted(files_b, key=lambda f: f.id):
        m = re.fullmatch(r"(.+)_\d+(\.[^./]+)", f.filename)
        was = old.get(m[1] + m[2]) if m and f.kind == "input" and f.filename not in used else None
        if was is not None and f.id > was.id and f.sha256 != was.sha256:
            newer.append((was.filename, f.filename))

    async def cntco(files, f, counts: dict | None) -> int | None:
        """셸의 접촉면을 정하는 CNTCO — `*CONTROL_SHELL` 이 없는 덱은 파일을 열지 않고 기본 0."""
        if counts is None:
            return None
        shell = lambda got: sum(n for k, n in got.items() if k.rstrip("+-%") == "*CONTROL_SHELL")
        rows = [(storage.abs_path(x.rel_path), shell(x.meta["keyword_counts"])) for x in deck_overview.deck_files(svc, files, f)]
        return await asyncio.to_thread(shell_contact_plane, rows) if shell(counts) else 0
    # 원본에도 있던 파일은 새 덱의 탓이 아니다
    no_end = [(f.filename, bool(f.meta.get("final_newline"))) for f in old.values() if f.id != fb.id and f.sha256 not in shas
              and (got := deck_compare.whole_counts(f.meta)) and not got.get("*END")]
    (missing_a, cards_a, whole_a), (missing_b, cards_b, whole_b) = deck_overview.closure(svc, files_a, fa), deck_overview.closure(svc, files_b, fb)
    cards_a, cards_b = cards_a if whole_a else None, cards_b if whole_b else None          # 다 세지 못한 덱끼리는 카드 수를 견주지 않는다
    from kooremapper_core import setdeck as core_set

    from app.modules.sessions import setdeck
    (set_a, rec_a), (set_b, rec_b) = await setdeck.record_of(db, files_a, fa), await setdeck.record_of(db, files_b, fb)
    out = await asyncio.to_thread(deck_compare.compare, fa.meta, fb.meta, missing_a=missing_a, missing_b=missing_b, moved=moved, newer=newer,
                               cards_a=cards_a, cards_b=cards_b, no_end=no_end, cntco=(await cntco(files_a, fa, cards_a), await cntco(files_b, fb, cards_b)),
                               same_file=bool(fa.sha256) and fa.sha256 == fb.sha256, placed=core_set.pairing(set_a, set_b),
                               stale=[f.filename for f, got in ((fa, set_a or not rec_a), (fb, set_b or not rec_b)) if not got], limit=body.limit)
    who = lambda s, f: {"session_id": s.id, "session_name": s.name, "file_id": f.id, "filename": f.filename}
    table = {"slots": core_set.slot_table(set_a, set_b), "same_base": core_set.same_base(set_a, set_b)} if set_a or set_b else None
    return ok({"a": who(sa, fa), "b": who(sb, fb), "set": table, **out})


@router.get("/sessions/{session_id}/files/{file_id}/parts/search")
async def search_parts(
    session_id: str,
    file_id: int,
    q: str = Query(..., min_length=1, max_length=200, description="찾을 부품 — 한글 · 영문 · 약어 · PID"),
    limit: int = Query(20, ge=1, le=100),
    llm: str = Query("auto", pattern="^(auto|off)$", description="auto 면 사전으로 다 채우는 파트가 없을 때 LLM 보조(설정이 있을 때만)"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """덱의 파트 표에서 부품을 찾는다 — 부품 사전(한글 ↔ 영문 · 약어) · 흐린 일치, 그래도 다 채우는 파트가 없으면 LLM 보조.

    같은 그룹 보기 D(사용자 결정 12-02 「사전 + LLM 보조」). 읽기 판정(보이면). 결과마다 점수 · 까닭. `llm.state` — off(설정 없음) ·
    skipped(사전으로 충분 · 끔) · ok · error(닿지 않음 · 늦음 · 꼴 틀림 — 사전 결과만 돌려준다, 그렇다고 `note` 에 적는다).
    """
    f = await svc.get_viewable_file(db, user, session_id, file_id)
    if f is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "파일을 찾을 수 없습니다.")
    parts = [p for p in (((f.meta or {}).get("modelmeta") or {}).get("parts") or []) if isinstance(p, dict) and "pid" in p]
    if not parts:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "이 파일에는 파트 표가 없습니다 — K파일(덱)이 아니거나 메타를 재지 못했습니다.")
    hits = part_search.search_lexicon(parts, q)
    on = bool(settings.llm_base_url and settings.llm_model)
    info: dict = {"state": "off" if not on else "skipped", "note": "", "why": ""}
    if on and llm == "auto" and (not hits or hits[0].score < part_search.FULL_AT):
        # 읽기는 끝났다(파일 · 파트 표) — LLM 을 기다리는 동안(최대 llm_timeout_s) 트랜잭션을 열어 두지 않는다(바뀐 것 목록의 울타리)
        await db.commit()
        res = await part_search.ask_llm(parts, q, base_url=settings.llm_base_url, model=settings.llm_model,
                                        api_key=settings.llm_api_key, timeout_s=settings.llm_timeout_s,
                                        cache_key=f.sha256 or f"file:{f.id}")
        info = {"state": res["state"], "note": res.get("note") or "", "why": res.get("why") or "", "cached": bool(res.get("cached"))}
        if res["state"] == "ok":
            by = {h.pid: h for h in hits}
            titles = {int(p["pid"]): str(p.get("title") or "") for p in parts}
            for rank, pid in enumerate(res["pids"]):
                sc = 0.88 - 0.01 * rank   # 사전으로 다 채운 것(0.9 이상)보다 아래, 반만 채운 것보다 위
                if pid in by:
                    by[pid].score = max(by[pid].score, sc)
                    by[pid].why.append("LLM")
                else:
                    by[pid] = part_search.Hit(pid, titles[pid], sc, "llm", ["LLM"])
            hits = sorted(by.values(), key=lambda h: (-h.score, h.pid))
    return ok({"query": q, "n_parts": len(parts), "total": len(hits), "items": [h.out() for h in hits[:limit]], "llm": info})


@router.post(
    "/sessions/{session_id}/files/{file_id}/connectivity",
    dependencies=[Depends(rate_limit("connectivity", settings.ratelimit_upload_per_min))],
)
async def file_connectivity(
    session_id: str,
    file_id: int,
    detect: bool = True,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """온디맨드 connectivity 재추출 — detect=true 면 기하 접촉쌍 탐지(무거움).

    *CONTACT 가 SINGLE_SURFACE(자기접촉)라 카드만으로 파트쌍이 안 나오는 모델에서
    실제 '어떤 파트가 어디에 닿나'를 기하 탐지로 뽑는다. 결과는 file.meta 에 저장.
    """
    f = await svc.get_owned_file(db, user.id, session_id, file_id)
    if f is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "파일을 찾을 수 없습니다.")
    mm = await svc.run_file_connectivity(db, f, detect=detect)
    return ok(mm, message="connectivity 추출 완료")


@router.get("/sessions/{session_id}/files/{file_id}/download")
async def download_file(
    session_id: str,
    file_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    f = await svc.get_readable_file(db, user, session_id, file_id)
    if f is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "파일을 찾을 수 없습니다.")
    path = storage.abs_path(f.rel_path)
    if not path.exists():
        raise HTTPException(status.HTTP_410_GONE, "파일 실물이 없습니다.")
    return FileResponse(path, filename=f.filename, media_type="application/octet-stream")


@router.delete("/sessions/{session_id}/files/{file_id}")
async def delete_file(
    session_id: str,
    file_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    f = await svc.get_owned_file(db, user.id, session_id, file_id)
    if f is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "파일을 찾을 수 없습니다.")
    await svc.delete_file(db, f)
    return ok(message="파일이 삭제되었습니다.")
