from __future__ import annotations

import asyncio
from pathlib import Path

import ulid
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import PlainTextResponse
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Job, Session, SessionFile, User
from app.modules.jobs.access import viewable_job
from app.modules.jobs.schemas import ExportSolverCreate, JobCreate, JobRead
from app.modules.sessions.services import get_owned_session, get_viewable_session
from app.runner import catalog, confine, export_solver
from app.config import settings
from app.shared import diagnostics, storage, visibility
from app.shared.affiliation import verified_affiliation
from app.shared.auth import get_current_user
from app.shared.responses import OFFSET_MAX, ok
from app.worker import postprocess_return
from app.worker.runner_loop import cancel_queued, request_cancel

router = APIRouter(tags=["jobs"])


async def _require_session(db, user, session_id):
    s = await get_owned_session(db, user.id, session_id)
    if s is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "세션을 찾을 수 없습니다.")
    return s


async def _require_job(db, user, job_id) -> Job:
    """쓰기(취소) 관문 — 잡 주인만."""
    job = await db.get(Job, job_id)
    if job is None or job.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "작업을 찾을 수 없습니다.")
    return job


async def _require_viewable_job(db, user, job_id) -> Job:
    """읽기 관문 — 술어는 jobs/access.viewable_job 하나(산출 묶음 받기와 같다)."""
    job = await viewable_job(db, user, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "작업을 찾을 수 없습니다.")
    return job


PLAT_SMARTTWIN = "plat:smarttwin"


async def _plat_gate(request: Request, db, user: User, session_id: str, body, entry: dict):
    """stcx 로 나가는 잡의 권한 관문 — 스위치(`stcx_require_plat`)가 켜져 있고 요청자의 검증된 권한에 `plat:smarttwin` 이 없으면 잡을
    내지 않고 막은 기록(실패한 잡 — 누가 · 언제 · 무엇을)을 남긴 뒤 403 을 돌려준다. 꺼져 있거나 다른 op 이면 None(사용자 결정 12-03 D6).

    이 라우트(잡 만들기)에만 있다 — 자동 파이프라인(auto_submit → drop.submit)은 제출 계정(서비스 신원) 명의로 잡을 바로 넣어 이 관문을
    지나지 않는다. 막지 않는 것이 결정이다(사용자 결정 12-03 「자동 파이프라인은 빼고 문서로」 — config `stcx_require_plat` · TOOLS.md)."""
    from app.shared.affiliation import verified_plats
    from app.shared.responses import fail
    if not settings.stcx_require_plat or entry.get("invocation") != "external" \
            or body.operation == postprocess_return.OPERATION:
        return None
    plats = verified_plats(request.headers, user.email, settings.heax_gateway_secret)
    if PLAT_SMARTTWIN in plats:
        return None
    why = (f"권한 없음 — 포털에서 SmartTwin 권한({PLAT_SMARTTWIN})을 요청하십시오. 게이트웨이가 서명한 권한에 없습니다"
           f"(받은 권한: {', '.join(plats) or '없음'})")
    job = Job(id=ulid.new().str, session_id=session_id, user_id=user.id, operation=body.operation, args=body.args or {},
              status="failed", error_summary=why, finished_at=func.clock_timestamp())
    db.add(job)
    await db.commit()
    return fail(why, status_code=status.HTTP_403_FORBIDDEN, data={"error": "plat_required", "job_id": job.id})


@router.post("/sessions/{session_id}/jobs")
async def create_job(
    request: Request,
    session_id: str,
    body: JobCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    job = await _submit(request, session_id, body, user, db)
    if isinstance(job, Response):                                # 권한 관문이 막았다(막은 기록까지 남긴 403)
        return job
    return ok(JobRead.model_validate(job).model_dump(), message="작업이 큐에 등록되었습니다.", status_code=201)


@router.post("/sessions/{session_id}/export_solver")
async def submit_export(
    request: Request,
    session_id: str,
    body: ExportSolverCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """덱을 다른 솔버의 파일로 내보내는 잡(export_solver)을 건다 — 산출은 변환 파일과 보고(카드마다 그대로 · 근사 · 못 옮김 · 뜻 없음).
    target 이 ansys 이고 덱에 시간 하중 · 초기 속도 · 해석 설정이 있으면 하중 파일 `<덱>_ansys_loads.inp` 가 하나 더 선다(.cdb 다음에 읽는다).

    잡 검사는 `POST /sessions/{id}/jobs` 와 같다 — 빠진 인클루드는 `model` 이 끌어오는 것만 보고 422 로 막는다. 답은 그 잡에 `export` 를 더한 것이다 — {file, report(끝나면 세션에 서는 파일의 이름), loads_file(ansys 의
    하중 파일 이름 — 하중이 없는 덱이면 산출에 없다 · 다른 대상은 null), outputs(끝난 뒤 산출의 번호를 주는 길)}. 근사 · 못 옮김이 있으면 종료 코드 3 이고
    잡은 성공이며 수가 warnings 에 있다. strict 를 켜면 그때 파일을 쓰지 않고 잡이 실패한다(보고는 남는다)."""
    await _require_session(db, user, session_id)
    names = export_solver.output_names(body.model, body.target)
    taken = (await db.execute(select(SessionFile.filename).where(
        SessionFile.session_id == session_id, SessionFile.kind == "input", SessionFile.filename.in_([n for n in names if n])))).scalars().all()
    if taken:
        raise HTTPException(status.HTTP_409_CONFLICT, f"내보낸 파일이 덮을 입력 파일이 세션에 있습니다: {', '.join(taken)} — 이름을 바꾸거나 지우십시오.")
    args = {"model": body.model, "target": body.target, "strict": body.strict, "output": names[0], "report": names[1]}
    job = await _submit(request, session_id, JobCreate(operation=export_solver.OPERATION, args=args, allow_missing_includes=body.allow_missing_includes), user, db)
    export = {"file": names[0], "report": names[1], "loads_file": names[2], "outputs": f"/api/v1/jobs/{job.id}/outputs"}
    return ok({**JobRead.model_validate(job).model_dump(), "export": export},
              message="내보내기 작업이 큐에 등록되었습니다.", status_code=201)


async def _submit(request: Request, session_id: str, body: JobCreate, user: User, db: AsyncSession) -> Job | Response:
    """검사를 지난 잡 하나를 큐에 넣는다. 권한 관문이 막으면 그 응답."""
    await _require_session(db, user, session_id)
    entry = catalog.get_operation(body.operation)
    if entry is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"알 수 없는 오퍼레이션: {body.operation}")
    if body.operation == postprocess_return.OPERATION:
        # 비운 선택 칸을 null 로 보내는 손님(MCP 를 바로 부르는 Claude 등)이 있다 — 없는 칸과 같게 받는다. 포털 절차 엔진은
        # 칸째 뺀다(W-102). 필수 칸(job_key · sim_type)이 null 이면 아래 검증이 「빠졌다」 로 거절한다.
        body.args = {k: v for k, v in body.args.items() if v is not None}
    errs = catalog.validate_args(body.operation, body.args)
    if errs:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "인자 검증 실패: " + "; ".join(errs))
    if body.operation == postprocess_return.OPERATION:
        # 과제 메타는 반입이 쓰는 검사(build_eng_meta — dev_rev 는 parse_stage)를 지금 그대로 돌린다. 안 그러면 예약은 받고,
        # 클러스터 잡이 끝난 며칠 뒤 반입에서 「stage 형식 오류」로 실패한다(포털 반대 검토 10-29 — `pv` · `DV1` · `dv1 `).
        from app.modules.reports.services import build_eng_meta

        try:
            build_eng_meta(*(body.args.get(k) for k in ("project", "dev_rev", "variation", "doe")))
        except ValueError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"인자 검증 실패: 과제 메타 — {exc}")
        # 과제 이름(project) — 판 확정과 같은 규칙(R-09)으로 허브 과제 하나로 풀어 그 과제명을 싣는다. 못 풀면 거절하고 후보를 낸다.
        # 허브 거울이 빈 박스는 예전처럼 글자 그대로다(사용자 결정 12-03 B14 「R-09 와 같게」 · 요청 7-4).
        if isinstance(body.args.get("project"), str) and body.args["project"].strip():
            from app.modules.ontology import services as onto_svc

            got = await onto_svc.resolve_confirm_task(db, body.args["project"])
            if not got["ok"]:
                names = " · ".join(c["key"] for c in got["candidates"]) or "없음"
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                    f"인자 검증 실패: task_unresolved: project {got['detail']} — 후보: {names}")
            body.args["project"] = got["key"]

    blocked = await _plat_gate(request, db, user, session_id, body, entry)
    if blocked is not None:
        return blocked

    if body.operation == export_solver.OPERATION:
        try:
            known = await asyncio.to_thread(export_solver.binary_knows)
        except OSError:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "KooRemapper 바이너리를 띄우지 못했습니다 — 내보낼 수 없습니다.") from None
        if not known:
            raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "이 서버의 KooRemapper 바이너리는 export_solver 를 모릅니다 — 새 바이너리를 깔아야 합니다.")

    # gmsh 가 필요한 op 은 **큐에 넣기 전에** 확인한다(P1-9). 예전에는 그냥 넣었고, 잡이 한참
    # 돌다 `Gmsh failed (exit 32512)` 로 죽었다 — 사람은 자기 덱이 잘못된 줄 안다.
    # ⚠ 파일이 있다고 gmsh 인 것은 아니다. 탐지기가 `--version` 을 실제로 돌린다.
    # meshfix `preview: true` 는 gmsh 를 부르지 않는다(지울 절점을 가리키는 카드를 미리 짚기만 한다) — 그 잡까지 막으면
    # 카탈로그의 약속(「gmsh 없이」)과 어긋난다.
    if entry.get("requires_gmsh") and not (body.operation == "meshfix" and bool(body.args.get("preview"))):
        from app.config import settings as _settings
        from app.runner.gmsh_probe import probe as _gmsh_probe

        g = _gmsh_probe(_settings.kooremapper_bin)
        if not g["available"]:
            detail = ("이 오퍼레이션(%s)은 gmsh 가 필요한데 이 서버에서 gmsh 를 실행할 수 없습니다."
                      % body.operation)
            if g["rejected"]:
                detail += " 건너뛴 후보: " + "; ".join(g["rejected"])
            detail += (" — 서버에 gmsh 를 설치하고 KOOREMAPPER_GMSH 를 가리키거나, "
                       "바이너리 옆 bin/gmsh/ 에 두십시오.")
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail)

    # Pre-check that file-typed args reference files that exist in the session,
    # so the user gets a clear error instead of a worker failure later.
    from app.modules.sessions.services import list_files

    names = {f.filename for f in await list_files(db, session_id)}
    missing = [
        f"{p['name']}={body.args[p['name']]}"
        for p in entry.get("params", [])
        if p.get("type") == "file" and body.args.get(p["name"]) and body.args[p["name"]] not in names
    ]
    if missing:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "세션에 없는 입력 파일: " + ", ".join(missing) + " (먼저 업로드하십시오)",
        )

    # 세션 폴더 밖을 가리키는 인자 · `*INCLUDE` 는 까닭을 적어 거절한다(사용자 결정 12-22) — `allow_missing_includes` 로도 넘지 못한다.
    # 그 스위치는 이름만 적은 인클루드가 아직 없을 때의 것이다. 덱을 읽는 동안 트랜잭션을 열어 두지 않는다.
    if entry.get("invocation") != "external":
        await db.commit()
        refused = await asyncio.to_thread(confine.refusal, storage.session_abs_dir(user.id, session_id), body.args)
        if refused:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, refused)

    # 참조된 `*INCLUDE` 가 세션에 있는지 — **여기서 막지 않으면 아무도 못 막는다.**
    # 덱을 고쳐 쓰는 op 은 주 덱만 고치므로(분석 op 은 2026-10-16 부터 함께 읽는다) 그대로 성공하고, 산출물에는 그 `*INCLUDE` 줄이
    # 보존된다(실측). 깨진 덱은 LS-DYNA 에 넣고 나서야 드러나고, 그때는 해석 시간을 이미 썼다.
    # 다만 인클루드를 클러스터에 따로 두는 운용도 있으므로 `allow_missing_includes` 로 넘어갈 수 있다.
    # 후처리 예약은 세션의 덱을 읽지도 고치지도 않는다 — 파일 인자가 없어 아래 `or inc` 가 세션의 **모든** 덱을
    # 보게 되는데, 그러면 상관없는 덱 하나 때문에 예약이 막힌다(MCP 에는 넘기는 길도 없다).
    if not body.allow_missing_includes and body.operation != postprocess_return.OPERATION:
        from app.modules.sessions.services import include_status

        way = ("클러스터에 따로 두는 운용이면 잡 생성 요청 본문에 allow_missing_includes=true 를 주면 넘어갈 수 "
               "있습니다(REST 전용 — MCP run_operation 에는 없습니다).")
        if body.operation == export_solver.OPERATION:      # 산출에 인클루드 줄이 남지 않는다 — 내보낼 덱이 끌어오는 것만 본다
            hit = await include_status(db, session_id, body.args["model"])
            way = ("내보내기는 인클루드를 펼쳐 쓰므로 빠진 채로는 파일을 쓰지 못합니다 — allow_missing_includes=true 를 주면 "
                   "잡은 걸리지만 그 까닭으로 실패합니다.")
        else:
            inc = await include_status(db, session_id)
            used = {body.args.get(p["name"]) for p in entry.get("params", []) if p.get("type") == "file"}
            hit = {k: v for k, v in inc.items() if k in used} or inc
        if hit:
            detail = "; ".join(f"{k} → {', '.join(v['missing'])}" for k, v in hit.items())
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "덱이 참조하는 *INCLUDE 가 세션에 없습니다: " + detail
                + " — 그 파일도 올리십시오(하위 폴더면 경로째로). " + way,
            )
    # 덱이 정의되지 않은 것을 가리키면 LS-DYNA 가 **키워드 단계에서** 죽는다 — 해석 시간을
    # 쓰기도 전에다. `info` 는 그것을 보고만 하고 rc=0 으로 끝내므로(그 rc 는 계약이다) 막는
    # 자리는 여기다. 실측: 추적 덱 489장 중 40장이 이 부류이고 40장 전부 rc=0 으로 나갔다.
    # 위 인클루드 게이트와 **같은 패턴**이다. 단정 등급만 막는다 — `*INCLUDE` 를 못 읽었으면
    # 그 안에 정의됐을 수 있어 단정하면 오탐이고, 오탐 한 번에 사람은 게이트를 통째로 끈다.
    dangling_warnings: list[str] = []
    from app.modules.sessions.services import dangling_status

    dang = await dangling_status(db, session_id)
    used = {body.args.get(p["name"]) for p in entry.get("params", []) if p.get("type") == "file"}
    # ⚠ **`or dang` 폴백을 쓰지 않는다.** 위 인클루드 게이트에는 그 폴백이 있는데(빠진 인클루드는
    # 세션 어디에 있어도 산출물을 깨뜨리므로 그쪽은 맞다) 이 축에서는 반대다 — 이 잡이 **쓰지도
    # 않는 덱** 때문에 경고가 붙는다. 실사용 실측(2026-09-27): 막힌 덱이 1장이라도 있는 study
    # 폴더가 51/230 이고 그 폴더의 덱 총수는 **515/938** 이다. 폴더 하나를 세션 하나로 올리는
    # 정상 운용에서 개별로 걸리는 147장의 **3.5배**가 함께 물든다.
    hit = {k: v for k, v in dang.items() if k in used}
    if hit:
        detail = "; ".join(
            f"{k} → {v['count']}건"
            + (f"(망가진 카드 {v['damaged']}건 포함)" if v.get("damaged") else "")
            + (" · " + ", ".join(f"line {i['line']} {i['keyword']}" for i in v["top"][:3]) if v.get("top") else "")
            for k, v in hit.items()
        )
        msg = ("덱이 정의되지 않은 것을 가리킵니다: " + detail
               + " — LS-DYNA 가 키워드 단계에서 멈춥니다. "
                 "`KooRemapper info <덱> --strict` 로 전부 볼 수 있습니다.")
        if body.allow_dangling_refs:
            # 기본 경로 — 막지 않는다. 다만 **조용히 지나가지도 않는다.** P1-8 의 개행 경고와
            # 같은 자리(`job.warnings`)에 남겨 화면에서 보이게 한다.
            dangling_warnings.append(msg)
        else:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, msg)
    external_ref = None
    if body.operation == postprocess_return.OPERATION:
        # 후처리 예약은 소속을 지금 검증해 얼린다 — 반입 때는 요청(헤더)이 없다. 신원(kst_)은 인자로 받지 않고
        # 워커가 KooSlurm 위임 창구에서 잡 소유자의 것을 받는다(사용자 결정 10-29).
        external_ref = {"affiliation": verified_affiliation(request.headers, user.email, settings.heax_gateway_secret)}
    job = Job(
        id=ulid.new().str,
        session_id=session_id,
        user_id=user.id,
        operation=body.operation,
        args=body.args,
        status="queued",
        warnings=dangling_warnings or None,
        external_ref=external_ref,
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)
    return job


@router.get("/sessions/{session_id}/jobs")
async def list_session_jobs(
    session_id: str,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0, le=OFFSET_MAX),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """세션의 잡 이력을 최신순으로 한 쪽 — {items, total(자르기 전 전체 수), truncated(이 쪽 뒤에 더 있다), limit, offset}."""
    if await get_viewable_session(db, user, session_id) is None:   # 읽기는 보이면(같은 그룹 보기 · 12-02)
        raise HTTPException(status.HTTP_404_NOT_FOUND, "세션을 찾을 수 없습니다.")
    total = (await db.execute(select(func.count()).select_from(Job).where(Job.session_id == session_id))).scalar_one()
    rows = (
        await db.execute(
            select(Job)
            .where(Job.session_id == session_id)
            .order_by(Job.created_at.desc(), Job.id.desc())      # 같은 때는 id — offset 쪽이 겹치거나 빠지지 않게
            .limit(limit)
            .offset(offset)
        )
    ).scalars().all()
    return ok({"items": [JobRead.model_validate(j).model_dump() for j in rows], "total": total,
               "truncated": offset + len(rows) < total, "limit": limit, "offset": offset})


_STATUS_FILTER = {
    "active": ("queued", "running"),
    "queued": ("queued",), "running": ("running",), "succeeded": ("succeeded",), "failed": ("failed",), "canceled": ("canceled",),
}


@router.get("/jobs")
async def list_my_jobs(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0, le=OFFSET_MAX),
    status_: str | None = Query(None, alias="status", pattern="^(active|queued|running|succeeded|failed|canceled)$",
                                description="상태 하나 — active 는 queued · running 둘"),
    operation: str | None = Query(None, min_length=1, max_length=40, description="오퍼레이션 이름(같은 것만)"),
    scope: str = Query("mine", pattern="^(mine|all|shared)$",
                       description="mine 내가 낸 잡(기본) · all 공유받은 세션의 잡 포함 · shared 공유받은 세션의 잡만"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """잡을 세션을 건너 최신순으로 한 쪽 — {items, total(자르기 전 전체 수), truncated(이 쪽 뒤에 더 있다), limit, offset}.

    콘솔의 전체 작업 목록 · 대시보드의 최근 작업이 부른다. 줄마다 잡 칸(GET /jobs/{id} 와 같다)에 `session_name` 과 `mine`(내가 낸
    잡인가)을 더한다. 기본(`scope=mine`)은 내가 낸 잡만이다. `all` 은 공유받은 세션(보이는 남의 세션 — 같은 그룹 · 전사 공개, 세션 목록의
    scope 와 같은 판정)의 잡을 더하고, `shared` 는 그 잡만이다(사용자 결정 12-03 「내 잡 기본 + 공유 보기 거름」). 그 잡은 세션 화면
    (/sessions/{id}/jobs)에서 보이는 것과 같다 — 넓히는 것은 모아 보기뿐이다."""
    shared = and_(Session.user_id != user.id, visibility.visible_filter(user))
    conds = [{"mine": Job.user_id == user.id, "all": or_(Job.user_id == user.id, shared), "shared": shared}[scope]]
    if status_:
        conds.append(Job.status.in_(_STATUS_FILTER[status_]))
    if operation:
        conds.append(Job.operation == operation)
    total = (await db.execute(select(func.count()).select_from(Job).outerjoin(Session, Session.id == Job.session_id)
                              .where(*conds))).scalar_one()
    rows = (
        await db.execute(
            select(Job, Session.name)
            .outerjoin(Session, Session.id == Job.session_id)
            .where(*conds)
            .order_by(Job.created_at.desc(), Job.id.desc())      # 같은 때는 id — offset 쪽이 겹치거나 빠지지 않게
            .limit(limit)
            .offset(offset)
        )
    ).all()
    items = [{**JobRead.model_validate(j).model_dump(), "session_name": name, "mine": j.user_id == user.id} for j, name in rows]
    return ok({"items": items, "total": total, "truncated": offset + len(rows) < total, "limit": limit, "offset": offset})


import re

_PCT = re.compile(r"(\d{1,3})\s*%")


def _live_progress(stdout_path: str | None) -> int | None:
    """Parse the most recent NN% marker from a running job's stdout."""
    if not stdout_path:
        return None
    try:
        with open(stdout_path, "rb") as fh:
            try:
                fh.seek(-4096, 2)
            except OSError:
                fh.seek(0)
            tail = fh.read().decode("utf-8", "ignore")
    except OSError:
        return None
    matches = _PCT.findall(tail)
    if not matches:
        return None
    return min(100, int(matches[-1]))


@router.get("/jobs/{job_id}")
async def get_job(
    job_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    job = await _require_viewable_job(db, user, job_id)
    data = JobRead.model_validate(job).model_dump()
    if job.status == "running" and data.get("progress") is None:
        data["progress"] = _live_progress(job.stdout_path)
    return ok(data)


def _log_file(path: str | None) -> Path | None:
    """잡 로그 파일 — 저장소 폴더 안의 것만 연다(defense in depth). 밖이거나 없으면 None."""
    if not path:
        return None
    try:
        rp = Path(path).resolve()
    except OSError:
        return None
    return rp if settings.storage_dir.resolve() in rp.parents else None


@router.get("/jobs/{job_id}/logs", response_class=PlainTextResponse)
async def get_job_logs(
    job_id: str,
    which: str = Query("both", pattern="^(stdout|stderr|both)$"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    job = await _require_viewable_job(db, user, job_id)

    def _read(path: str | None) -> str:
        rp = _log_file(path)
        if rp is None:
            return ""
        try:
            with open(rp, encoding="utf-8", errors="ignore") as fh:
                return fh.read()
        except OSError:
            return ""

    if which == "stdout":
        return _read(job.stdout_path)
    if which == "stderr":
        return _read(job.stderr_path)
    return f"===== STDOUT =====\n{_read(job.stdout_path)}\n===== STDERR =====\n{_read(job.stderr_path)}"


LOG_CHUNK_DEFAULT = 256 * 1024
LOG_CHUNK_MAX = 2 * 1024 * 1024


def _utf8_complete(b: bytes) -> int:
    """끝에 걸친 덜 쓴 UTF-8 글자를 빼고 읽을 바이트 수 — 남긴 바이트는 다음 호출이 그 자리부터 읽는다(글자가 깨지지 않게)."""
    for k in range(1, min(4, len(b)) + 1):
        c = b[-k]
        if c & 0xC0 == 0x80:                        # 이어지는 바이트 — 더 앞에서 글자 머리를 찾는다
            continue
        if c < 0x80:
            return len(b)
        need = 2 if c & 0xE0 == 0xC0 else 3 if c & 0xF0 == 0xE0 else 4 if c & 0xF8 == 0xF0 else 1
        return len(b) if k >= need else len(b) - k
    return len(b)


def _log_chunk(path: str | None, offset: int, max_bytes: int) -> dict:
    """로그 파일 한 조각 — offset(바이트)부터 max_bytes 까지. offset -1 은 꼬리(끝에서 max_bytes · 첫 줄바꿈 뒤부터). offset 이 파일
    크기를 넘으면(파일이 새로 쓰였다) 처음부터 읽고 reset 을 참으로 한다. 돌려주는 next 를 다음 호출의 offset 으로 준다."""
    rp = _log_file(path)
    try:
        size = rp.stat().st_size if rp is not None and rp.is_file() else 0
    except OSError:
        size = 0
    reset = offset > size
    start = 0 if reset else (max(0, size - max_bytes) if offset < 0 else offset)
    data = b""
    if size and start < size:
        try:
            with open(rp, "rb") as fh:
                fh.seek(start)
                data = fh.read(max_bytes)
        except OSError:
            data = b""
        if offset < 0 and start > 0:                # 꼬리는 줄 머리부터 — 잘린 첫 줄은 버린다(읽은 만큼 앞으로)
            nl = data.find(b"\n")
            if 0 <= nl < len(data) - 1:
                start, data = start + nl + 1, data[nl + 1:]
    cut = _utf8_complete(data)
    nxt = start + cut
    return {"from": start, "next": nxt, "size": size, "text": data[:cut].decode("utf-8", errors="replace"),
            "eof": nxt >= size, "reset": reset}


@router.get("/jobs/{job_id}/logs/chunk")
async def get_job_log_chunk(
    job_id: str,
    stdout_offset: int = Query(-1, ge=-1, le=1 << 50, description="표준 출력의 읽을 자리(바이트) — 앞 호출의 stdout.next. -1 이면 꼬리"),
    stderr_offset: int = Query(-1, ge=-1, le=1 << 50, description="오류 출력의 읽을 자리(바이트) — 앞 호출의 stderr.next. -1 이면 꼬리"),
    max_bytes: int = Query(LOG_CHUNK_DEFAULT, ge=1024, le=LOG_CHUNK_MAX, description="출력마다 한 번에 읽는 상한(바이트)"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """로그를 이어 받는다 — 도는 잡의 로그를 매번 통째로 받지 않고 앞 호출 뒤에 붙은 만큼만(콘솔 작업 화면 · 12-03 콘솔 UX U2).

    {status, stdout, stderr} — 출력마다 {from(읽기 시작한 바이트) · next(다음 offset) · size(지금 파일 크기) · text · eof(끝까지 읽었다) ·
    reset(offset 이 크기를 넘어 처음부터 읽었다)}. 첫 호출은 -1(꼬리)로 끝에서 max_bytes 만 받는다 — from 이 0 보다 크면 앞부분을
    건너뛴 것이다(통째는 GET /jobs/{id}/logs). 끝에 걸친 덜 쓴 UTF-8 글자는 다음 조각으로 넘긴다. 읽기 판정은 /logs 와 같다."""
    job = await _require_viewable_job(db, user, job_id)
    return ok({"status": job.status, "stdout": _log_chunk(job.stdout_path, stdout_offset, max_bytes),
               "stderr": _log_chunk(job.stderr_path, stderr_offset, max_bytes)})


async def _assemble_diagnostic(db: AsyncSession, job: Job, deck_lines: bool) -> dict:
    """번들 본문을 만든다.

    ⚠ `Job.input_file_ids` 는 **아무도 채우지 않는다.** 리포 전체에 쓰는 코드가 없고 실측으로도
    잡 11건 중 **0건**이었다(`output_file_ids` 는 11건 다 있다). 처음 판이 그 칸만 보았기 때문에
    번들이 `입력 : (없음)` 이라고 거짓을 적었고 `deck_lines` 옵션이 **아무것도 담지 못했다** —
    사용자가 켤 수 있는 유일한 동의 장치가 죽어 있던 셈이다. 그래서 비어 있으면 세션의 `input`
    파일로 되돌아가고, **그 근거를 번들에 적는다**(추측을 사실처럼 적지 않는다).
    """
    in_ids = list(job.input_file_ids or [])
    out_ids = list(job.output_file_ids or [])
    basis = "job.input_file_ids"
    if in_ids:
        rows_in = list(
            (await db.execute(select(SessionFile).where(SessionFile.id.in_(in_ids)))).scalars()
        )
    else:
        rows_in = list(
            (await db.execute(
                select(SessionFile).where(
                    SessionFile.session_id == job.session_id,
                    SessionFile.kind == "input",
                )
            )).scalars()
        )
        basis = "세션의 input 파일 — `job.input_file_ids` 가 비어 있습니다(아무도 채우지 않습니다)"

    inputs: list[tuple[str, str]] = []
    for f in rows_in:
        try:
            # ⚠ `rel_path` 는 **스토리지 루트 기준**(`<user>/<session>/<name>`) 이다.
            # 세션 폴더에 다시 이어 붙이면 경로가 두 번 겹친다 — `abs_path` 가 정본이다.
            inputs.append((f.filename, str(storage.abs_path(f.rel_path))))
        except (ValueError, OSError):
            continue

    outputs: list[str] = []
    if out_ids:
        rows_out = (
            await db.execute(select(SessionFile).where(SessionFile.id.in_(out_ids)))
        ).scalars()
        by_id = {f.id: f for f in rows_out}
        outputs = [by_id[fid].filename for fid in out_ids if fid in by_id]

    return diagnostics.build(job, inputs=inputs, outputs=outputs, deck_lines=deck_lines,
                             inputs_basis=basis)


@router.get("/jobs/{job_id}/diagnostics")
async def get_job_diagnostics(
    job_id: str,
    deck_lines: bool = Query(
        False,
        description="에러가 가리키는 덱 줄을 함께 담는다. 기본은 담지 않는다(고객 모델이 IP 다).",
    ),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """이 잡 하나를 '재현 없이 고칠 수 있는' 한 덩어리로 낸다. `summary` 는 클립보드용이다."""
    job = await _require_viewable_job(db, user, job_id)
    diag = await _assemble_diagnostic(db, job, deck_lines)
    return ok({"diagnostic": diag, "summary": diagnostics.summary_text(diag)})


@router.get("/jobs/{job_id}/diagnostics.zip")
async def get_job_diagnostics_zip(
    job_id: str,
    deck_lines: bool = Query(False),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    job = await _require_viewable_job(db, user, job_id)
    diag = await _assemble_diagnostic(db, job, deck_lines)
    blob = diagnostics.zip_bytes(job, diag)
    return Response(
        content=blob,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="koorm-diag-{job.id}.zip"',
            "Content-Length": str(len(blob)),
        },
    )


@router.get("/jobs/{job_id}/outputs")
async def get_job_outputs(
    job_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    job = await _require_viewable_job(db, user, job_id)
    if not job.output_file_ids:
        return ok([])
    rows = (
        await db.execute(select(SessionFile).where(SessionFile.id.in_(job.output_file_ids)))
    ).scalars()
    from app.modules.sessions.schemas import FileRead

    return ok([FileRead.model_validate(f).model_dump() for f in rows])


@router.post("/jobs/{job_id}/cancel")
async def cancel_job(
    job_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    job = await _require_job(db, user, job_id)
    if job.status not in ("queued", "running"):
        raise HTTPException(status.HTTP_409_CONFLICT, f"취소할 수 없는 상태입니다: {job.status}")
    # 후처리 예약은 클러스터에 손대지 않는 기다림이다 — 여기서 끝낼 수 있다.
    if job.operation == postprocess_return.OPERATION:
        if await postprocess_return.cancel(db, job_id):
            return ok(message="취소됨 — 기다림만 멈췄습니다(클러스터 잡은 그대로입니다)")
        db.expire(job)              # 그사이 반입이 끝났다 — 지금 상태로 다시 본다
        return await cancel_job(job_id, user, db)
    # 아무도 집지 않은 잡은 여기서 끝낸다 — 워커에게 맡기면 워커가 멈춰 있을 때 queued 로 남는다.
    if job.status == "queued":
        if await cancel_queued(db, job_id):
            return ok(message="취소됨")
        db.expire(job)              # 그사이 워커가 집었거나 다른 요청이 끝냈다 — 지금 상태로 다시 본다
        return await cancel_job(job_id, user, db)
    # ⚠ 외부 잡은 **여기서 취소할 수 없다.** request_cancel 은 이 프로세스의 자식을
    #    죽이는 것인데, 그 잡은 다른 클러스터에서 돈다. 그대로 두면 "취소됨" 이라고
    #    답해 놓고 잡은 계속 도는 — 성공처럼 생긴 실패가 된다. 명시적으로 거절한다.
    if job.status == "running" and job.external_kind:
        raise HTTPException(
            status.HTTP_501_NOT_IMPLEMENTED,
            f"외부 잡({job.external_kind})은 여기서 취소할 수 없습니다 — 제출한 클러스터에서 취소하십시오.",
        )
    request_cancel(job_id)
    return ok(message="취소 요청됨")
