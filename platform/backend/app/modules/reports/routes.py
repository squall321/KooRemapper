# 충격 리포트 인제스트/조회 REST 라우트 (/api/v1).
from __future__ import annotations

import asyncio
import gzip
import hashlib
import io
import logging
import zlib

from fastapi import (APIRouter, Depends, File, Form, HTTPException, Query, Request,
                     UploadFile, status)
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models import ImpactReport, SessionFile, User
from app.modules.campaigns import services as camp_svc
from app.modules.reports import bridges, services as svc
from app.modules.reports.schemas import CaseRead, ReportListItem, ReportRead
from app.modules.sessions import services as sess_svc
from app.shared.auth import get_current_user
from app.shared.affiliation import verified_affiliation
from app.shared.identity import shown_names, shown_note
from app.shared.ratelimit import rate_limit
from app.reports import bundle as bundle_mod
from app.reports.cad_bundle import CadBundleError
from app.reports.compare import COMPARE_MAX
from app.reports.onto_package import OntoPackageError
from app.reports.render_result import RenderResultError
from app.shared import storage
from app.shared.responses import OFFSET_MAX, fail, ok

logger = logging.getLogger("koorm.reports")

router = APIRouter(tags=["reports"])

_KINDS = {"deep", "sphere", "impact"}


def _maybe_gunzip(raw: bytes, filename: str | None, cap_mb: int | None = None) -> tuple[bytes, str | None]:
    """gzip(.gz) 업로드면 서버에서 압축 해제한다 — 대용량 리포트는 압축으로 올려 전송을 줄인다.

    gzip 매직바이트(1f 8b) 또는 .gz 확장자로 감지. 압축 해제 크기는 cap_mb(미지정 시
    max_report_mb) 로 상한(스트리밍 읽기라 zip-bomb 이 메모리를 다 먹기 전에 끊는다) —
    scenario/K파일은 작은 상한을 넘겨 증폭을 막는다. .gz 를 벗긴 파일명 반환.
    """
    is_gz = raw[:2] == b"\x1f\x8b" or (filename or "").lower().endswith(".gz")
    if not is_gz:
        return raw, filename
    limit_mb = cap_mb if cap_mb is not None else settings.max_report_mb
    cap = limit_mb * 1024 * 1024
    out = bytearray()
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as gz:
            while True:
                chunk = gz.read(1024 * 1024)
                if not chunk:
                    break
                out += chunk
                if len(out) > cap:
                    raise HTTPException(
                        status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        f"압축 해제 크기가 상한(최대 {limit_mb}MB)을 넘었습니다.",
                    )
    except (OSError, EOFError, zlib.error) as exc:  # 손상된 gzip(zlib.error 는 OSError 하위 아님)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"gzip 압축 해제 실패: {exc}")
    name = filename[:-3] if (filename or "").lower().endswith(".gz") else filename
    return bytes(out), name


async def _read_upload(
    file: UploadFile, *, what: str = "파일", decompress_cap_mb: int | None = None,
) -> tuple[bytes, str | None]:
    """업로드를 읽어 전송 상한 검사 후 .gz 면 서버에서 해제한다(ingest·intake 공용).
    decompress_cap_mb: 압축 해제 상한(리포트=기본 max_report_mb, K파일·scenario=작게)."""
    cap = settings.max_upload_mb * 1024 * 1024
    if file.size is not None and file.size > cap:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            f"{what}이 너무 큽니다 (전송 최대 {settings.max_upload_mb}MB — 대용량은 .gz 로 올리십시오)",
        )
    raw = await file.read()
    if len(raw) > cap:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            f"{what}이 너무 큽니다 (전송 최대 {settings.max_upload_mb}MB — 대용량은 .gz 로 올리십시오)",
        )
    return _maybe_gunzip(raw, file.filename, cap_mb=decompress_cap_mb)


async def _require_session(db, user, session_id):
    s = await sess_svc.get_owned_session(db, user.id, session_id)
    if s is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "세션을 찾을 수 없습니다.")
    return s


async def _require_report(db, user, report_id, request: Request | None = None):
    """읽기 관문 — 소유자거나 같은 소속(게이트웨이 서명 검증)이거나 리포트가 든 세션이 보이면(같은 그룹 보기 · 12-02), 또는 리포트가 부른
    사람이 낸 자동 실행의 실행 세션에 들었으면(12-03 「낸 사람에게 그 리포트 읽기」) 연다.

    소속은 요청마다 새로 검증한다. 리포트 쪽 값은 반입 때 얼린 것이라 소유자가 소속을 옮겨도
    과거 리포트의 공유 범위는 움직이지 않는다(요청서 §8).
    """
    aff = ""
    if request is not None:
        aff = verified_affiliation(request.headers, user.email, settings.heax_gateway_secret)
    r = await svc.get_readable_report(db, user.id, report_id, aff, viewer=user)
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "리포트를 찾을 수 없습니다.")
    return r


async def _require_owned_report(db, user, report_id):
    """수정·삭제 관문 — 소유자만(요청서 §7)."""
    r = await svc.get_owned_report(db, user.id, report_id)
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "리포트를 찾을 수 없습니다.")
    return r


@router.post(
    "/sessions/{session_id}/reports",
    dependencies=[Depends(rate_limit("upload", settings.ratelimit_upload_per_min))],
)
async def ingest_report(
    request: Request,
    session_id: str,
    file: UploadFile = File(...),
    scenario: UploadFile | None = File(default=None),
    kind: str | None = Form(default=None),
    label: str | None = Form(default=None),
    kfile_id: int | None = Form(default=None),
    project: str | None = Form(default=None),
    dev_rev: str | None = Form(default=None),
    variation: str | None = Form(default=None),
    doe: str | None = Form(default=None),
    focus: str | None = Form(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """낙하/충격 리포트 HTML 을 받아 구조화 저장한다.

    kind(deep|sphere|impact) 를 주면 자동판별을 덮어쓴다. 데이터는 HTML 에 임베드된
    ``const … = {…}`` 를 파싱해 공통 스키마로 정규화된다.

    선택 동반물: scenario(시뮬 조건 scenario.json — 조건 요약 + template 로 K파일
    자동매칭), kfile_id(원본 K파일 수동 지정), project/dev_rev/variation/doe(과제 메타).

    과제(project — 없으면 리포트에 박힌 과제 이름)와 dev_rev 가 있으면 반입 때 개정에 이어진다 — 받기 뒤 자동 잇기와 **같은 판정**이다
    (11-12). 이름이 허브 과제 하나로 풀리면 그 과제의 판에, 허브 과제와 맞는데 하나로 정해지지 않으면 잇지 않고, 허브가 모르는 이름만
    글자 그대로의 판에 잇는다. 응답의 `task_links` 는 그 뒤에 도는 반입 뒤 잇기가 센 수다 — 이름이 허브 과제 하나로 풀려 반입 때
    이어졌으면 `already` 다. ★`candidates`(고를 후보가 있다) · `unmatched`(없다)는 하나로 풀리지 않은 이름의 수고 선이 있는지와
    따로다 — 허브가 모르는 이름은 글자 그대로 이어진 채, 하나로 정해지지 않은 이름은 잇지 않은 채 센다. 선은
    `GET /reports/{id}/revision` 의 `linked` 로 본다(재검토 11-14). 과제·개정 기능이 꺼져 있으면 `task_links` 는 `skipped: off` 이고,
    반입 때 잇기는 판정 없이 어느 이름이든 글자 그대로의 판에 잇는다(거울에 허브 과제가 남아 있어도 — 개정 보기는 그때 409 다).
    """
    s = await _require_session(db, user, session_id)
    if kind is not None and kind not in _KINDS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"kind 는 {sorted(_KINDS)} 중 하나여야 합니다.")
    raw, up_name = await _read_upload(file, what="파일")   # 전송 상한 + .gz 서버 해제
    scenario_raw, sc_name = (None, None)
    if scenario is not None:
        scenario_raw, sc_name = await _read_upload(scenario, what="scenario 파일",
                                                   decompress_cap_mb=settings.max_upload_mb)
    try:
        report = await svc.ingest_report(
            db, s, filename=up_name or "report.html", raw=raw, kind_hint=kind, label=label,
            scenario_raw=scenario_raw,
            scenario_filename=sc_name,
            kfile_id=kfile_id, project=project, dev_rev=dev_rev, variation=variation, doe=doe,
            focus=focus,
            # 읽기 공유 범위는 반입 시점 값으로 얼린다(요청서 §8)
            shared_affiliation=verified_affiliation(
                request.headers, user.email, settings.heax_gateway_secret),
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))
    return ok(
        # 반입 뒤 과제 잇기 결과(SRC-09) — 이은 수 · 이미 이어진 수 · 후보 · 못 붙임 · 이름 없음, 깨졌으면 `error`(반입은 그대로다) ·
        # 기능이 꺼져 있으면 `skipped: off`. 인제스트 때 잇기가 같은 판정으로 먼저 이으므로(11-12) 붙는 이름은 대개 `already` 1 이다 —
        # `linked` 는 그 뒤에 새로 잇거나 옮긴 수다(예전엔 과제코드 · 별칭으로 적힌 반입을 글자 그대로 이은 뒤 여기서 옮겨 `linked` 1 이었다)
        {**ReportRead.model_validate(report).model_dump(), "task_links": getattr(report, "auto_task_links", None)},
        message=f"{report.kind} 리포트 인제스트 완료 ({report.n_cases} 케이스)",
        status_code=201,
    )


async def _campaign_run(
    campaign_id: str | None = Form(default=None),       # 캠페인 런의 것으로 받을 때 — run_key 와 함께 온다(DF-01)
    run_key: str | None = Form(default=None),           # 그 캠페인의 런 목록에 있는 열쇠
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """intake 의 `campaign_id` · `run_key` 를 런 하나로 푼다 — 안 왔으면 None(지금까지의 intake 그대로).

    런을 찾은 뒤 라우트에서 난 4xx 는 그 글을 런의 거절 까닭으로 적고 그대로 다시 던진다(받음 + 건너뜀 + 거절 = 목록 수가 맞으려면
    거절도 행에 남아야 한다). 5xx 는 적지 않는다 — 런 상태는 앞 그대로다. 런을 찾기 전의 오류(하나만 옴 · 남의 캠페인 · 목록에 없는
    열쇠)는 적을 런이 없다.
    """
    campaign_id, run_key = (campaign_id or "").strip(), (run_key or "").strip()
    if not campaign_id and not run_key:
        yield None
        return
    if not campaign_id or not run_key:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "campaign_id 와 run_key 는 함께 보내십시오.")
    if await camp_svc.get_owned(db, user.id, campaign_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "캠페인을 찾을 수 없습니다.")
    run_id = await camp_svc.find_run_id(db, campaign_id, run_key)
    if run_id is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"run_key {run_key!r} 가 이 캠페인의 런 목록에 없습니다 — POST /campaigns/{campaign_id}/runs 로 목록을 먼저 올리십시오.")
    try:
        yield {"id": run_id, "campaign_id": campaign_id, "run_key": run_key}
    except HTTPException as exc:
        if 400 <= exc.status_code < 500:
            await db.rollback()                           # 잠금 · 반쯤 쓴 것을 놓고 적는다(뒤로는 run_id 만 쓴다)
            await camp_svc.mark(db, run_id, "rejected", str(exc.detail))
        raise


async def _answer_held_run(db: AsyncSession, run: dict, sha: str):
    """런이 이미 리포트를 가졌을 때의 답 — 같은 지문이면 건너뜀(200), 다르면 거절(409). 안 가졌으면 None."""
    got = await camp_svc.held(db, run["id"])
    if got is None:
        return None
    report_id, have, session_id = got
    base = {"campaign_id": run["campaign_id"], "run_key": run["run_key"], "report_id": report_id,
            "session_id": session_id, "content_sha256": have, "environment": settings.environment}
    if have == sha:
        await camp_svc.mark(db, run["id"], "skipped")
        return ok({**base, "ingest_state": "skipped"}, message="같은 내용의 리포트를 이미 받았습니다 — 건너뜁니다.")
    why = (f"이 런은 이미 다른 내용의 리포트를 가졌습니다 — 가진 것 sha256 {have} · 온 것 sha256 {sha}. "
           "가진 리포트는 그대로 둡니다.")
    await camp_svc.mark(db, run["id"], "rejected", why)
    return fail(why, status_code=status.HTTP_409_CONFLICT,
                data={**base, "ingest_state": "rejected", "offered_sha256": sha})


@router.post(
    "/reports/intake",
    dependencies=[Depends(rate_limit("upload", settings.ratelimit_upload_per_min))],
)
async def report_intake(
    request: Request,
    file: UploadFile = File(...),                       # 리포트 HTML(.gz) 또는 **번들**(.zip/.tar(.gz))
    kfile: UploadFile | None = File(default=None),      # 원본 K파일(.gz 가능) — 리포트와 함께 올려 링크
    scenario: UploadFile | None = File(default=None),   # 시뮬 조건 scenario.json(.gz 가능)
    session_id: str | None = Form(default=None),        # 기존 세션에 넣을 때
    session_name: str | None = Form(default=None),      # 새 세션 이름(미지정 시 자동)
    kind: str | None = Form(default=None),
    label: str | None = Form(default=None),
    project: str | None = Form(default=None),
    dev_rev: str | None = Form(default=None),
    variation: str | None = Form(default=None),
    doe: str | None = Form(default=None),
    focus: str | None = Form(default=None),
    run: dict | None = Depends(_campaign_run),          # 폼 칸 campaign_id · run_key — 캠페인 런의 것으로 받는다(DF-01)
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """**한 번에 반입** — (세션 생성/지정) + K파일 + 리포트 + scenario 를 한 호출로.

    지금까지는 세 번 불러야 했다(세션 생성 → K 업로드 → 리포트 인제스트+kfile_id 링크).
    "전각도 낙하/전위치 충격/deep 리포트를 K파일과 함께" 올리는 걸 한 호출로 얇게 조립한다
    (안에서 하는 일은 기존 경로 그대로 — 로직 복제 없음). 파일은 전부 .gz 로 올려 전송을 줄일
    수 있다(서버가 해제). 반환: session_id·report_id·kfile_id.

    `campaign_id` · `run_key` 가 오면 그 캠페인 런의 것으로 받는다(DF-01). 런이 리포트를 안 가졌으면 지금과 똑같이 받고 런에
    묶는다(201 · `ingest_state: "received"`). 가졌으면 아무것도 저장하지 않고 답한다 — 리포트 HTML 의 sha256 이 같으면 건너뜀
    (200 · `"skipped"`), 다르면 거절(409 · `"rejected"`).
    """
    if kind is not None and kind not in _KINDS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"kind 는 {sorted(_KINDS)} 중 하나여야 합니다.")
    # ① 모든 업로드를 먼저 읽고 검증(전송상한+gz 해제) — 아무것도 영속되기 전에 크기/gz 실패를
    #    반려해 orphan 세션·파일을 안 남긴다(원샷 원자성). K파일·scenario 는 작은 해제 상한.
    raw, up_name = await _read_upload(file, what="리포트")
    # ★번들이면 리포트 HTML 과 **사이드카 미디어**를 함께 푼다. 결과 이미지는 HTML 안에
    #   임베드되지 않으므로(옆에 딸린 파일이다), HTML 하나만 올리면 그림이 애초에 들어오지
    #   않는다 — LLM 도 화면도 결과를 볼 수 없다. 가드는 전부 `app/reports/bundle.py` 에 있다.
    bundle_media: list[dict] = []
    bundle_onto: dict | None = None
    bundle_info: dict | None = None
    if bundle_mod.looks_like_bundle(up_name, raw):
        try:
            b = bundle_mod.extract(raw, up_name)
        except bundle_mod.BundleError as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))
        raw, up_name = b["html"], b["html_name"]
        bundle_media = b["media"]
        bundle_onto = b.get("ontology")
        bundle_info = {"html_name": b["html_name"], "n_html": b["n_html"],
                       "n_media": len(b["media"]), "skipped": b["skipped"]}
        if b.get("note"):
            bundle_info["note"] = b["note"]
    # 캠페인 런 — 지문은 저장할 HTML 바이트의 것이다(.gz 는 푼 뒤 · 묶음은 그 안의 HTML). 이미 가진 런은 세션 · K 파일을 만들기 전에 답한다.
    sha: str | None = None
    if run is not None:
        sha = await asyncio.to_thread(lambda: hashlib.sha256(raw).hexdigest())
        answered = await _answer_held_run(db, run, sha)
        if answered is not None:
            return answered
    k_raw, k_name = (None, None)
    if kfile is not None:
        k_raw, k_name = await _read_upload(kfile, what="K파일", decompress_cap_mb=settings.max_upload_mb)
    scenario_raw, sc_name = (None, None)
    if scenario is not None:
        scenario_raw, sc_name = await _read_upload(scenario, what="scenario 파일",
                                                   decompress_cap_mb=settings.max_upload_mb)
    # ② 세션 확정 — 기존 지정 우선(소유 검증), 없으면 신규 생성(이름: session_name>project>label).
    created_here = not session_id
    if session_id:
        s = await _require_session(db, user, session_id)
    else:
        s = await sess_svc.create_session(
            db, user.id, name=(session_name or project or label or "report intake"),
            description="report intake",
        )
    # ③ K 저장 + 인제스트 — 실패하면 이번 호출이 만든 것(신규 세션 또는 방금 넣은 K)을 되돌린다.
    kfile_id: int | None = None
    krow = None
    try:
        if k_raw is not None:
            krow = await sess_svc.add_uploaded_file(db, s, filename=k_name or "model.k", raw=k_raw, kind="input")
            kfile_id = krow.id
        report = await svc.ingest_report(
            db, s, filename=up_name or "report.html", raw=raw, kind_hint=kind, label=label,
            scenario_raw=scenario_raw, scenario_filename=sc_name,
            kfile_id=kfile_id, project=project, dev_rev=dev_rev, variation=variation, doe=doe,
            focus=focus,
            shared_affiliation=verified_affiliation(
                request.headers, user.email, settings.heax_gateway_secret),
            campaign_run_id=run["id"] if run else None,
        )
        media_summary: dict | None = None
        if bundle_media:
            # 매핑 정본은 리포트 자신(`set_report.media`)이다 — 서비스가 읽는다.
            media_summary = await svc.attach_media(
                db, s, report, media=bundle_media, html=raw)
        # 반입은 여기서 굳었다(ingest_report · attach_media 가 커밋했다) — 응답은 지금 값으로 짓는다. 꾸러미 싣기가 깨져 세션을 되감으면
        # 객체가 만료되므로 그 뒤에 다시 읽지 않는다(검토 2차 11-11 항목 2).
        payload = {"session_id": s.id, "report_id": report.id, "kfile_id": kfile_id,
                   "kind": report.kind, "n_cases": report.n_cases, "label": report.label,
                   "source_kfile_id": report.source_kfile_id,
                   "task_links": getattr(report, "auto_task_links", None),   # 반입 뒤 과제 잇기(SRC-09)
                   "environment": settings.environment}                      # dev · prod · unknown(D5)
        if run is not None:
            payload.update(campaign_id=run["campaign_id"], run_key=run["run_key"], ingest_state="received",
                           content_sha256=sha)
        onto_summary: dict | None = None
        if bundle_onto:
            # 후처리 꾸러미(같은 이름 줄기) — 실패해도 리포트 반입은 막지 않고 까닭을 돌려준다(사용자 결정 10-31 (가))
            try:
                got = await svc.attach_ontology(db, report, bundle_onto["data"], filename=bundle_onto["name"])
                onto_summary = {"ok": True, "loaded": got["counts"]["loaded"], "warnings": got["warnings"],
                                "bridges": got.get("bridges")}
            except OntoPackageError as exc:
                onto_summary = {"ok": False, "why": str(exc)}
            except Exception as exc:  # noqa: BLE001 — 굳은 반입을 500 으로 바꾸면 클라이언트가 다시 보내 리포트 · 세션이 둘이 된다
                logger.exception("번들 반입 %s: 꾸러미 싣기 실패 — 반입은 그대로다", payload["report_id"])
                await db.rollback()
                # 까닭(error)이 무엇이든 맞는 글 하나 — 굳히다 깨져 실렸는지 모를 때도(OntoAttachError.unknown), 꾸러미 탓이라 다시 붙여도
                # 깨질 때도 있다. 예전 글은 「싣지 못했다 · 꾸러미만 다시 붙인다」 고만 했다(검토 3차 11-14 결함 7 · 11).
                onto_summary = {"ok": False, "error": bridges.short_error(exc),
                                "why": "꾸러미 싣기가 깨졌습니다(까닭은 error) — 리포트는 반입됐습니다. 번들을 다시 보내지 말고 "
                                       f"GET /reports/{payload['report_id']}/cae 로 실렸는지 보고, 안 실렸으면 꾸러미만 "
                                       f"POST /reports/{payload['report_id']}/cae 로 붙이십시오 — 까닭이 꾸러미에 있으면 다시 붙여도 "
                                       "실패합니다"}
    except (ValueError, camp_svc.RunTaken) as exc:
        if created_here:
            await sess_svc.delete_session(db, s)          # 신규 세션+K 통째로 정리(cascade+rmtree)
        elif krow is not None:
            await sess_svc.delete_file(db, krow)          # 기존 세션엔 방금 넣은 K만 회수
        if isinstance(exc, camp_svc.RunTaken):
            # 같은 런이 동시에 와 먼저 간 쪽이 리포트를 가졌다 — 이쪽은 아무것도 쓰지 않았으니 가진 것으로 답한다(리포트는 하나)
            answered = await _answer_held_run(db, run, sha)
            if answered is not None:
                return answered
            raise HTTPException(status.HTTP_409_CONFLICT, "같은 런이 동시에 올라왔습니다 — 다시 올리십시오.")
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))
    if bundle_info:
        payload["bundle"] = bundle_info
    if media_summary:
        payload["media"] = media_summary
    if onto_summary:
        payload["ontology"] = onto_summary
    return ok(
        payload,
        message=f"{payload['kind']} 리포트 반입 완료 ({payload['n_cases']} 케이스"
                + ("· K파일 링크" if kfile_id else "") + ")",
        status_code=201,
    )


@router.get("/sessions/{session_id}/reports")
async def list_reports(
    session_id: str,
    kfile_id: int | None = Query(default=None, description="이 K파일에 매달린 리포트만(1 K:N 결과)"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if await sess_svc.get_viewable_session(db, user, session_id) is None:   # 같은 그룹 보기(12-02) — 읽기는 보이면
        raise HTTPException(status.HTTP_404_NOT_FOUND, "세션을 찾을 수 없습니다.")
    rows = await svc.list_reports(db, session_id, kfile_id=kfile_id)
    return ok([ReportListItem.model_validate(r).model_dump() for r in rows])


class ReportMetaPatch(BaseModel):
    # 시맨틱: None=유지, ""=삭제, 값=설정. 길이는 DataHub 등재 검증과 정합하게 제한.
    label: str | None = Field(default=None, max_length=255)
    project: str | None = Field(default=None, max_length=64)   # 과제명
    dev_rev: str | None = Field(default=None, max_length=8)    # 개발단계 (pre|dv1..dvr|pv..|pra|mp)
    variation: str | None = Field(default=None, max_length=64)  # 설계안
    doe: str | None = Field(default=None, max_length=128)       # DOE 참조 study[:case]
    focus: str | None = Field(default=None, max_length=64)      # 초점 라벨(camera-detail 등)
    kfile_id: int | None = None     # 원본 K파일(세션 내 file id)


@router.patch("/reports/{report_id}")
async def patch_report_meta(
    request: Request,
    report_id: str,
    body: ReportMetaPatch,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """과제명·rev·설계안·DOE·원본 K파일 링크를 수동 설정(부분 갱신).

    project 나 dev_rev 를 주면 **기계가 이은** 개정 연결이 따라간다 — 자동 잇기와 **같은 판정**이다(11-12). 이름이 허브 과제 하나로
    풀리면 그 과제의 판으로(이미 거기면 그대로), 허브 과제와 맞는데 하나로 정해지지 않으면 어디로도 가지 않고(있던 연결은 그대로다 —
    그 연결이 메타 글자와 다른 판이면 `GET /reports/{id}/revision` 의 `mismatch` 가 말하고, 메타 글자 그대로의 판이면 `mismatch` 는
    비어 있다 — 그때는 그 응답의 `ambiguous` · `task_candidates` 로만 보이고, 그만 쓴 과제만 맞는 이름은 그것도 비어 있을 수 있다),
    허브가 모르는 이름이면 글자 그대로의 판으로 간다. 사람이 확정한 연결 · 사람이 끊은 리포트는 그대로다(메타만 저장된다). 설계안 ·
    DOE 만 고치면 연결을 보지 않는다. ★이 응답은 연결이 어떻게 됐는지 싣지 않는다(잇지 않은 까닭은 서버 로그에만 남는다) — 개정
    보기(`GET /reports/{id}/revision`)로 확인한다(재검토 11-14). 과제·개정 기능이 꺼져 있으면 판정 없이 어느 이름이든 글자 그대로의
    판으로 간다(개정 보기는 그때 409 다).
    """
    r = await _require_owned_report(db, user, report_id)
    try:
        r = await svc.update_report_meta(
            db, r, label=body.label, project=body.project, dev_rev=body.dev_rev,
            variation=body.variation, doe=body.doe, kfile_id=body.kfile_id, focus=body.focus,
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))
    except bridges.ReportGone:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "리포트를 찾을 수 없습니다 — 그사이 지워졌습니다")
    return ok(ReportRead.model_validate(r).model_dump(), message="메타 갱신됨")


@router.post(
    "/reports/{report_id}/scenario",
    dependencies=[Depends(rate_limit("upload", settings.ratelimit_upload_per_min))],
)
async def attach_report_scenario(
    request: Request,
    report_id: str,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """리포트에 시뮬 조건(scenario.json)을 첨부 — 조건 요약 캐시 + K파일 자동매칭."""
    r = await _require_owned_report(db, user, report_id)   # 리포트를 바꾸는 일이라 소유자만
    raw = await file.read()
    if len(raw) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            f"파일이 너무 큽니다 (최대 {settings.max_upload_mb}MB)",
        )
    try:
        r = await svc.attach_scenario(db, r, raw=raw, filename=file.filename)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))
    return ok(ReportRead.model_validate(r).model_dump(), message="시뮬 조건(scenario) 첨부됨")


@router.get("/reports/facets")
async def report_facets(
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """리포트 검색 facet — 어떤 kind·과제·rev·설계안·방향컨셉·초점·심각도·높이가 있나 + 건수.
    목표를 정하기 전 '먼저 뭐가 있나'를 보는 화면. 소유분 + 같은 소속 공유분(관리자는 전사)."""
    return ok(await svc.report_facets(
        db, user.id, is_admin=user.is_system_admin,
        affiliation=verified_affiliation(request.headers, user.email, settings.heax_gateway_secret), viewer=user,
    ))


@router.get("/reports/compare")
async def compare_reports(
    request: Request,
    ids: str = Query(max_length=400, description="견줄 리포트 id — 쉼표로 둘에서 여덟. 첫 것이 기준"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """리포트를 견준 결론 — 최악값이 얼마나 달라졌는지 · 같은 방향끼리도 그런지 · 어느 파트가 달라졌는지 · 견주어도 되는지를 문장으로, 파트별 값도 같이."""
    want = list(dict.fromkeys(x.strip() for x in ids.split(",") if x.strip()))
    if not 2 <= len(want) <= COMPARE_MAX:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"견줄 리포트는 둘에서 {COMPARE_MAX}개까지입니다.")
    return ok(await svc.compare_reports(db, [await _require_report(db, user, i, request) for i in want]))


def _parse_dt(v: str | None, field: str):
    if not v:
        return None
    from datetime import datetime
    try:
        return datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"{field} 형식 오류(ISO-8601): {v}")


@router.get("/reports")
async def find_reports(
    request: Request,
    kind: str | None = Query(default=None, pattern="^(deep|sphere|impact)$"),
    project: str | None = Query(default=None, description="과제 (eng_meta 또는 임베드 project_name)"),
    dev_rev: str | None = Query(default=None, description="개발단계 (dv1 등)"),
    variation: str | None = Query(default=None, description="설계안"),
    doe: str | None = Query(default=None, description="DOE 캠페인(study)"),
    session_id: str | None = Query(default=None),
    kfile_id: int | None = Query(default=None),
    focus: str | None = Query(default=None, description="초점 라벨(예 camera-detail)"),
    doe_strategy: str | None = Query(default=None, description="방향 컨셉(cuboid_26·fibonacci_162 등)"),
    scenario_type: str | None = Query(default=None, description="scenario source_type"),
    drop_height: float | None = Query(default=None, description="낙하 높이(±height_tol)"),
    height_tol: float = Query(1.0, ge=0),
    severity: str | None = Query(default=None, pattern="^(CRITICAL|WARNING|INFO)$", description="이 심각도 이상 소견 보유"),
    min_worst_stress: float | None = Query(default=None),
    min_worst_g: float | None = Query(default=None),
    has_part: str | None = Query(default=None, description="이 부품명을 포함한 리포트"),
    q: str | None = Query(default=None, description="라벨/과제 텍스트 검색"),
    since: str | None = Query(default=None, description="created_at ≥ (ISO)"),
    until: str | None = Query(default=None, description="created_at ≤ (ISO)"),
    external_job_key: str | None = Query(default=None, max_length=64,
                                         description="후처리 예약이 반입한 리포트의 잡 키(stcx:<Slurm 잡 id>) — 정확히 같음"),
    config_generation: str | None = Query(default=None, max_length=64,
                                          description="설정 세대(DF-02) — 부른 사람이 만든 캠페인에서 그 세대의 런에 묶인 리포트만"),
    sort: str = Query("created_at", pattern="^(created_at|worst_stress|worst_g|drop_height)$"),
    order: str = Query("desc", pattern="^(asc|desc)$"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0, le=OFFSET_MAX),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """조건으로 리포트 검색(결과 폭증 대비 다축 서버 필터). 소유분 + 같은 소속 공유분(관리자는 전사).

    같은 전각도라도 방향 컨셉(doe_strategy)·초점(focus)·조건(scenario_type)·높이별로
    각기 골라낼 수 있다. 전부 서버에서 걸러 슬라이스만 반환.
    """
    rows = await svc.find_reports(
        db, user.id, is_admin=user.is_system_admin,
        affiliation=verified_affiliation(request.headers, user.email, settings.heax_gateway_secret), viewer=user,
        sort=sort, order=order, limit=limit, offset=offset,
        session_id=session_id, kind=kind, project=project, dev_rev=dev_rev,
        variation=variation, doe=doe, kfile_id=kfile_id, focus=focus,
        doe_strategy=doe_strategy, scenario_type=scenario_type,
        drop_height=drop_height, height_tol=height_tol, severity=severity,
        min_worst_stress=min_worst_stress, min_worst_g=min_worst_g,
        has_part=has_part, q_text=q,
        since=_parse_dt(since, "since"), until=_parse_dt(until, "until"),
        external_job_key=external_job_key, config_generation=config_generation,
    )
    return ok([ReportListItem.model_validate(r).model_dump() for r in rows])


def _with_peak(data, pp: dict):
    """피크를 돌려주는 응답에 피크 출처 표지(DF-04)를 싣는다 — 객체면 `peak_provenance` 칸, 목록이면 항목(객체)마다(목록 꼴은 그대로).

    값은 그 리포트를 가진 캠페인 런의 추출 목록에서만 온다(리포트 생성기는 아직 내지 않는다) — 모르면 `known: false` · 네 칸 null.
    """
    if isinstance(data, dict):
        return {**data, "peak_provenance": pp}
    if isinstance(data, list):
        return [{**x, "peak_provenance": pp} if isinstance(x, dict) else x for x in data]
    return data


@router.get("/reports/{report_id}/extraction")
async def report_extraction(
    request: Request,
    report_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """리포트 하나(런 하나)의 추출 목록 · 피크 출처 표지 · 그 런의 d3plot 삭제 허가(DF-04 — 조회만).

    캠페인 런에 묶인 리포트면 그 캠페인의 필수 목록으로 허가를 센다. 캠페인은 만든 사람만 보므로 다른 사람에게는 `campaign` · `run_key` ·
    `clearance` 를 비우고 추출 · 표지만 준다. 캠페인 밖 리포트는 `extraction: null` · 표지 `known: false` 다.
    """
    r = await _require_report(db, user, report_id, request)
    got = await camp_svc.run_of_report(db, r.id)
    if got is None:
        return ok({"report_id": r.id, "campaign": None, "run_key": None, "extraction": None,
                   "peak_provenance": await camp_svc.peak_provenance_of(db, r.id), "clearance": None,
                   "environment": settings.environment})
    run, camp = got
    body = camp_svc.cleared_run(run, camp)
    mine = camp.created_by == user.id
    return ok({"report_id": r.id,
               "campaign": {"campaign_id": camp.id, "name": camp.name, "run_key": run.run_key} if mine else None,
               "run_key": run.run_key if mine else None,
               "extraction": body["extraction"], "peak_provenance": body["peak_provenance"],
               "clearance": body["clearance"] if mine else None,
               "environment": settings.environment})


@router.get("/reports/{report_id}/health")
async def report_health(
    request: Request,
    report_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """리포트 하나(런 하나)의 건강 수치 · 판정 · 판정에 쓴 문턱 묶음(DF-03).

    캠페인 런에 묶인 리포트면 그 캠페인의 문턱으로 판정한다. 캠페인은 만든 사람만 보므로 다른 사람(같은 소속 공유로 읽는 사람)에게는
    `campaign` 을 비우고 판정 · 수치만 준다. 캠페인 밖 리포트는 `campaign: null` · `health_missing`(invalid) 이다.
    """
    r = await _require_report(db, user, report_id, request)
    got = await camp_svc.run_of_report(db, r.id)
    if got is None:
        return ok({"report_id": r.id, "campaign": None, "run_key": None,
                   "validity": {"status": "invalid", "reasons": ["health_missing"]}, "health": None,
                   "excluded_by": ["health_missing"], "thresholds": None, "environment": settings.environment})
    run, camp = got
    body = camp_svc.judged_run(run, camp)
    mine = camp.created_by == user.id
    return ok({"report_id": r.id,
               "campaign": {"campaign_id": camp.id, "name": camp.name, "run_key": run.run_key} if mine else None,
               "run_key": run.run_key if mine else None,
               **{k: body[k] for k in ("validity", "health", "excluded_by", "config_generation", "superseded_by",
                                       "thresholds")},
               "environment": settings.environment})


@router.get("/reports/{report_id}")
async def get_report(
    request: Request,
    report_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    r = await _require_report(db, user, report_id, request)
    return ok(_with_peak(ReportRead.model_validate(r).model_dump(), await camp_svc.peak_provenance_of(db, r.id)))


@router.get("/reports/{report_id}/headline")
async def report_headline(
    request: Request,
    report_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """리포트가 말하는 결론 — 가장 나쁜 파트 · 방향 · 쏠림 · 앞 리포트와의 차이를 문장으로, 어디까지 믿을 수 있는지와 묶은 소견도 같이."""
    r = await _require_report(db, user, report_id, request)
    data = await svc.report_headline(db, r, user_id=user.id, affiliation=verified_affiliation(request.headers, user.email, settings.heax_gateway_secret), viewer=user)
    return ok(_with_peak(data, await camp_svc.peak_provenance_of(db, r.id)))


@router.get("/reports/{report_id}/query")
async def query_report_facts(
    request: Request,
    report_id: str,
    part_id: int | None = Query(default=None),
    category: str | None = Query(default=None),
    angle_name: str | None = Query(default=None),
    near_roll: float | None = Query(default=None),
    near_pitch: float | None = Query(default=None),
    near_yaw: float | None = Query(default=None),
    angle_tol_deg: float | None = Query(default=None, ge=0, le=180),
    metric: str = Query("peak_stress"),
    min_value: float | None = Query(default=None),
    max_value: float | None = Query(default=None),
    sort: str = Query("desc", pattern="^(asc|desc)$"),
    limit: int = Query(200, ge=1, le=5000),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """리포트 내부 fact 드릴다운 — 부품·각도(범주/이름/근접)·물리량·임계로 서버 필터.

    "특정 부품이 특정 각도(±허용)에서 응력 상위 N" 같은 데이터 질의를 한 콜로.
    반환은 (case_key·각도·부품·물리량·값·at_time) 평탄 fact 리스트(정렬·limit 적용).
    """
    r = await _require_report(db, user, report_id, request)
    try:
        return ok(_with_peak(await svc.query_facts(
            db, r, part_id=part_id, category=category, angle_name=angle_name,
            near_roll=near_roll, near_pitch=near_pitch, near_yaw=near_yaw,
            angle_tol_deg=angle_tol_deg, metric=metric,
            min_value=min_value, max_value=max_value, sort=sort, limit=limit,
        ), await camp_svc.peak_provenance_of(db, r.id)))
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))


@router.get("/reports/{report_id}/cases")
async def list_report_cases(
    request: Request,
    report_id: str,
    sort: str = Query("max_stress"),
    order: str = Query("desc", pattern="^(asc|desc)$"),
    limit: int = Query(50, ge=1, le=2000),
    offset: int = Query(0, ge=0, le=OFFSET_MAX),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """케이스 랭킹. sort ∈ {max_stress,max_g,max_disp,min_safety_factor}.

    sphere=최악 방향, impact=최악 위치, deep=단건.
    """
    r = await _require_report(db, user, report_id, request)
    rows = await svc.list_cases(db, report_id, sort=sort, order=order, limit=limit, offset=offset)
    return ok(_with_peak([CaseRead.model_validate(c).model_dump() for c in rows], await camp_svc.peak_provenance_of(db, r.id)))


@router.get("/reports/{report_id}/cases/{case_key}")
async def get_report_case(
    request: Request,
    report_id: str,
    case_key: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    r = await _require_report(db, user, report_id, request)
    c = await svc.get_case(db, report_id, case_key)
    if c is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "케이스를 찾을 수 없습니다.")
    return ok(_with_peak(CaseRead.model_validate(c).model_dump(), await camp_svc.peak_provenance_of(db, r.id)))


@router.get("/reports/{report_id}/parts")
async def report_part_risk(
    request: Request,
    report_id: str,
    part_id: int | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """파트별 최악값과 발생 케이스(각도/위치) + 최소 안전율."""
    r = await _require_report(db, user, report_id, request)
    return ok(_with_peak(await svc.part_risk(db, r, part_id), await camp_svc.peak_provenance_of(db, r.id)))


@router.get("/reports/{report_id}/directional")
async def report_directional(
    request: Request,
    report_id: str,
    part_id: int | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """방향 취약도 — 방향 범주(면/엣지/코너·F1~F6)별 최악. part_id 로 파트 한정."""
    r = await _require_report(db, user, report_id, request)
    return ok(_with_peak(await svc.directional(db, r, part_id), await camp_svc.peak_provenance_of(db, r.id)))


@router.get("/reports/{report_id}/scatter")
async def report_scatter(
    request: Request,
    report_id: str,
    metric: str = Query("peak_stress"),
    part_id: int | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """방향 섭동 산포 분석(sphere) — 26 정준방향별 metric 산포(mean/std/CoV/최악)·민감도."""
    r = await _require_report(db, user, report_id, request)
    try:
        return ok(_with_peak(await svc.scatter(db, r, metric=metric, part_id=part_id), await camp_svc.peak_provenance_of(db, r.id)))
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))


@router.get("/reports/{report_id}/part-energy")
async def report_part_energy(
    request: Request,
    report_id: str,
    part_id: int | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """파트별 에너지(내부/운동) 시계열 — deep matsum(있을 때). part_id 로 한 파트만.
    sphere/impact 는 파트별 에너지 시계열이 없어 note 반환(글로벌 에너지는 /energy)."""
    r = await _require_report(db, user, report_id, request)
    try:
        return ok(await svc.part_energy_series(db, r, part_id))
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))


@router.get("/reports/{report_id}/angle-stats")
async def report_angle_stats(
    request: Request,
    report_id: str,
    metric: str = Query("peak_stress"),
    part_id: int | None = Query(default=None),
    category: str | None = Query(default=None),
    angle_name: str | None = Query(default=None),
    near_lon: float | None = Query(default=None),
    near_lat: float | None = Query(default=None),
    tol_deg: float = Query(15.0, ge=0.0, le=180.0),
    top_parts: int = Query(5, ge=1, le=50),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """특정 각도군 표준 통계 — 선택(near/angle_name/category/전체) × 분포(mean/std/CoV/
    백분위/IQR/최악) + 부품별 위험·민감도 분해. 있는 물리량은 available_metrics 로 안내."""
    r = await _require_report(db, user, report_id, request)
    try:
        return ok(_with_peak(await svc.angle_group_stats(
            db, r, metric=metric, part_id=part_id, category=category, angle_name=angle_name,
            near_lon=near_lon, near_lat=near_lat, tol_deg=tol_deg, top_parts=top_parts), await camp_svc.peak_provenance_of(db, r.id)))
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))


@router.get("/reports/{report_id}/geometry")
async def report_geometry(
    request: Request,
    report_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """공간 컨텍스트(부품 위치 시각화) — impact=디바이스 외곽선+파트 footprint(XY)+z범위.
    sphere/deep 은 각도 기반이라 부품 형상은 원본 렌더(iframe)에만 있다."""
    r = await _require_report(db, user, report_id, request)
    try:
        return ok(await svc.geometry(db, r))
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))


@router.get("/reports/{report_id}/blocks")
async def report_blocks(
    request: Request,
    report_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """임베드 블록 **전수** 목록(원본 재파싱) — 이름·형태·크기·`read_by_parser`.

    ★`read_by_parser=false` 는 "쓸 수 없다" 가 아니라 "정규화가 아직 해석하지 않는다" 다.
    `/blocks/{name}` 으로 꺼낼 수 있다. 그 칸을 두는 이유는 **해석 여부를 숨기지 않으려는**
    것이다 — 전에는 생성기가 키를 늘려도 플랫폼이 조용히 뒤처졌다(핫스팟 군집이 그랬다).
    """
    r = await _require_report(db, user, report_id, request)
    return ok(await svc.blocks(db, r))


@router.get("/reports/{report_id}/blocks/{name}")
async def report_block(
    request: Request,
    report_id: str,
    name: str,
    path: str | None = Query(default=None, description="하위 경로 `a.b.0.c`"),
    limit: int | None = Query(default=None, ge=1, description="배열 앞에서 n 개"),
    max_bytes: int = Query(default=200_000, ge=1_000, le=4_000_000),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """블록 하나(또는 하위 경로). 크면 **잘랐다고 말한다** — 조용히 자르지 않는다."""
    r = await _require_report(db, user, report_id, request)
    return ok(await svc.block(db, r, name, path=path, limit=limit, max_bytes=max_bytes))


@router.get("/reports/{report_id}/hotspots")
async def report_hotspots(
    request: Request,
    report_id: str,
    criterion: str | None = Query(default=None, description="von_mises · max_principal · …"),
    part_id: int | None = Query(default=None),
    top: int = Query(default=20, ge=1, le=500),
    order: str = Query(default="stress_max"),
    case_key: str | None = Query(default=None, description="sphere — 한 각도 런(폴더)만"),
    view: str = Query(default="clusters", pattern="^(clusters|contract)$",
                      description="clusters 군집 그대로 · contract 이월 계약 §9 꼴(deck · pid · elem · xyz_mm · frame · quantity · value · unit · time_ms · run)"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """핫스팟 군집(deep · sphere) — 어디가 뜨거운가. 중심·반경·요소수·피크시각(deep 은 부피·피크요소까지).

    view=contract 는 같은 군집을 포털 이월 계약 §9 꼴로 낸다(DF-RL8 — 양 하나 · |값| 큰 차례로 top 개 · 빈 칸은 reason 한 줄).

    sphere 는 각도 런마다 실린 군집을 각도와 함께 내고, 파트 × 기준마다 전 각도에서 가장 센 군집(`envelope`)을 붙인다.
    ★`stress_*` 정렬은 **절대값**이다(`min_principal` 기준의 값은 음수다).
    ★`uniform=true` 레코드의 군집은 '가장 뜨거운 곳' 이 아니다(값이 고르다는 뜻) — 그렇게 적는다. sphere 압축본에는
      그 표시가 없다(`compact_note`).
    """
    r = await _require_report(db, user, report_id, request)
    if view == "contract":
        return ok(await svc.hotspots_contract(db, r, criterion=criterion, part_id=part_id, top=top, case_key=case_key))
    return ok(_with_peak(await svc.hotspots(db, r, criterion=criterion, part_id=part_id,
                                            top=top, order=order, case_key=case_key), await camp_svc.peak_provenance_of(db, r.id)))


@router.get("/reports/{report_id}/contact_profile")
async def report_contact_profile(
    request: Request,
    report_id: str,
    metric: str = Query(default="pf", pattern="^(pf|ti|tw)$",
                        description="pf=peak_force · ti=total_impulse · tw=total_work"),
    top: int = Query(default=30, ge=1, le=1000),
    case_key: str | None = Query(default=None, description="이 각도(위치)의 파트쌍 엣지를 함께"),
    matrix: bool = Query(default=False, description="히트맵용 pairs × 축 행렬(상한 있음)"),
    axis_top: int | None = Query(default=None, ge=1, le=5000,
                                 description="축 요약을 가장 센 각도(위치) 상위 N 개로"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """파트쌍 × 각도(위치) 접촉 스칼라(sphere · impact) — 어느 파트가 어느 파트를 언제 세게 미는가.

    ★None 은 '그 각도에 그 접촉이 없다' 이다(0 이 아니다). resolved=false 는 파트로 분해되지 않은 접촉이다.
    ★전 각도가 실린다 — 시계열 상세(`/energy`)가 상위 각도에만 있는 것과 다르다.
    """
    r = await _require_report(db, user, report_id, request)
    return ok(await svc.contact_profile(db, r, metric=metric, top=top, case_key=case_key,
                                        matrix=matrix, axis_top=axis_top))


@router.get("/reports/{report_id}/clusters")
async def report_behavior_clusters(
    request: Request,
    report_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """거동 아키타입 군집(impact) — 위치를 몇 가지 거동으로 묶은 결과.

    ★선언한 군집 수와 **실제로 쓰인** 수가 다르면 `degenerate` 로 말한다(실측 4 선언/1 사용).
    ★`is_mock=true` 면 합성이다 — 결론의 근거로 쓰면 안 된다.
    """
    r = await _require_report(db, user, report_id, request)
    return ok(await svc.behavior_clusters(db, r))


@router.get("/reports/{report_id}/analytics")
async def report_analytics(
    request: Request,
    report_id: str,
    block: str | None = Query(default=None, description="한 블록만 — doe_analysis 등"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """큰 분석 블록 요약 — `doe_analysis`·`deep_analytics`·`insights`·`physics` 등.

    ★요약을 **다시 계산하지 않는다**: 하위 분석이 들고 있는 생성기 `summary` 를 그대로 올린다
    (다시 계산하면 HTML 화면의 숫자와 조용히 갈린다).
    ★`available=false`·`empty=true` 는 "값이 0" 이 아니라 **계산되지 않았다**는 뜻으로 적는다.
    원본은 `/blocks/{name}?path=…` 로 끝까지 되짚을 수 있다.
    """
    r = await _require_report(db, user, report_id, request)
    return ok(await svc.analytics(db, r, block))


@router.get("/reports/{report_id}/media")
async def report_media(
    request: Request,
    report_id: str,
    case_key: str | None = Query(default=None),
    kind: str | None = Query(default=None, description="image | video"),
    role: str | None = Query(default=None, description="peak | view"),
    images_only: bool = Query(default=False, description="모델이 볼 수 있는 것만"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """리포트에 붙은 **결과 이미지·영상** 목록. 내용은 세션 파일 다운로드로 받는다.

    ★결과 이미지는 리포트 HTML 안에 없고 **옆에 딸린 파일**이다 — 리포트를 번들(.zip/.tar.gz)로
    올려야 함께 들어온다. 비어 있으면 그렇게 말한다.
    ★`can_llm_view` 가 모델이 볼 수 있는지를 가른다(png/jpeg/gif/webp 는 보고 mp4 는 못 본다).
    """
    r = await _require_report(db, user, report_id, request)
    return ok(svc.media_list(r, case_key=case_key, kind=kind, role=role,
                             images_only=images_only))


@router.get("/reports/{report_id}/energy")
async def report_energy(
    request: Request,
    report_id: str,
    case_key: str | None = Query(default=None),
    offset: int = Query(default=0, ge=0, le=OFFSET_MAX, description="상세가 없는 케이스를 물었을 때 싣는 available_case_keys 의 쪽 시작"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """에너지/접촉 상세(원본 재파싱). deep=에너지밸런스·접촉력, sphere/impact=하중경로 그래프.

    sphere/impact 는 HTML 압축본·중립 꼴을 둘 다 읽는다(`energy_flow.form`). `case_key` 에 상세가 없으면 **다른 각도로
    떨어지지 않고** null + 까닭이다 — 상세는 생성기가 상위 각도에만 싣는다(`detail_note`). 그때 상세가 있는 케이스를 offset 부터 200 개
    싣고 `available_case_keys_total`(전체 수) · `available_case_keys_truncated`(이 쪽 뒤에 더 있다)를 함께 싣는다. 실제로 쓴 케이스는
    `flow_case_key`.
    """
    r = await _require_report(db, user, report_id, request)
    try:
        return ok(await svc.case_energy(db, r, case_key, offset))
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))


@router.get("/reports/{report_id}/cases/{case_key}/series")
async def report_part_series(
    request: Request,
    report_id: str,
    case_key: str,
    part_id: int = Query(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """케이스·파트의 시계열(원본 재파싱, 다운샘플)."""
    r = await _require_report(db, user, report_id, request)
    try:
        return ok(await svc.part_series(db, r, case_key, part_id))
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))


@router.get("/reports/{report_id}/findings")
async def report_findings(
    request: Request,
    report_id: str,
    severity: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    r = await _require_report(db, user, report_id, request)
    items = r.findings or []
    if severity:
        sev = severity.upper()
        items = [f for f in items if (f.get("severity") or "").upper() == sev]
    return ok(_with_peak(items, await camp_svc.peak_provenance_of(db, r.id)))


class PublishDataHubBody(BaseModel):
    # 비우면 리포트에 수동 설정된 eng_meta(PATCH /reports/{id})를 기본값으로 쓴다.
    project: str | None = Field(default=None, max_length=64)  # 과제코드
    stage: str | None = Field(default=None, max_length=8)     # 개발단계 pre|dv1..dvr|pv..|pra|mp
    variation: str | None = None                               # 설계안
    doe: str | None = None                                     # DOE 참조 study[:case]
    unit: str = "mm-t-s"
    title: str | None = None


async def _upload_or_file(db, user: User, file: UploadFile | None, file_id: int | None, *, what: str) -> bytes:
    """업로드 본문 또는 먼저 올린 세션 파일(`file_id` — 부른 사람이 볼 수 있는 세션의 파일) 둘 중 하나의 바이트(사용자 결정 12-03 D7 —
    MCP 가 자기 박스 경로만 읽던 것을 「올리기 → 붙이기」 로도 쓴다). 둘 다거나 둘 다 없으면 422, 못 보는 파일은 404, 크기는 업로드
    상한과 같다."""
    if (file is None) == (file_id is None):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"{what} — file(업로드) · file_id(세션 파일) 가운데 하나만 주십시오")
    if file is not None:
        raw, _ = await _read_upload(file, what=what)
        return raw
    f = await db.get(SessionFile, file_id)
    if f is None or await sess_svc.get_viewable_session(db, user, f.session_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{what} — 세션 파일 {file_id} 를 찾을 수 없습니다")
    path = storage.abs_path(f.rel_path)
    size = path.stat().st_size if path.is_file() else None
    if size is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{what} — 세션 파일 {file_id} 가 디스크에 없습니다")
    if size > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            f"{what}이 너무 큽니다 (최대 {settings.max_upload_mb}MB)")
    return await asyncio.to_thread(path.read_bytes)


@router.post(
    "/reports/{report_id}/renders",
    dependencies=[Depends(rate_limit("upload", settings.ratelimit_upload_per_min))],
)
async def attach_render(
    report_id: str,
    file: UploadFile | None = File(None),
    file_id: int | None = Form(None, gt=0),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """SceneForge 렌더 결과(C-11 — `render_result.json` + mp4 · 정지 화면을 담은 zip)를 리포트에 더한다. 본문은 업로드(`file`) 또는
    먼저 올린 세션 파일(`file_id`) 하나.

    소유자만(리포트 수정은 소유자 — 요청서 §7). 기존 미디어를 지우지 않고 더하며, 같은 render_id 는 멱등이다.
    계약에 안 맞으면 422 — 아무것도 저장하지 않는다(전부 아니면 전무). 실패한 렌더(`ok: false`)는 기록만 남긴다.
    """
    r = await _require_owned_report(db, user, report_id)
    raw = await _upload_or_file(db, user, file, file_id, what="렌더 결과 묶음")
    try:
        summary = await svc.attach_render(db, r, raw)
    except RenderResultError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"렌더 결과를 받지 않았습니다: {exc}")
    msg = ("이미 받은 렌더입니다 — 바꾼 것이 없습니다" if summary["already"]
           else "렌더 결과를 붙였습니다" if summary["ok"] else "실패한 렌더를 기록했습니다(붙인 그림 없음)")
    return ok(summary, message=msg)


@router.post(
    "/reports/{report_id}/cad",
    dependencies=[Depends(rate_limit("upload", settings.ratelimit_upload_per_min))],
)
async def attach_cad(
    report_id: str,
    file: UploadFile | None = File(None),
    file_id: int | None = Form(None, gt=0),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """StepForge fe_cad 묶음(C-6 가중치 · C-7 glb — manifest.json + 적힌 파일을 담은 zip)을 리포트의 형상으로 붙인다. 본문은
    업로드(`file`) 또는 먼저 올린 세션 파일(`file_id`) 하나.

    소유자만(리포트 수정은 소유자). 리포트 하나에 묶음 하나 — 같은 묶음은 멱등, 다른 열쇠면 갈아 끼운다.
    받는 쪽 검사(파일 sha · 열쇠 · 가중치 배열 · glb 정점 수 · 이 리포트의 파트인가)에 안 맞으면 422 — 아무것도 저장하지 않는다.
    """
    r = await _require_owned_report(db, user, report_id)
    raw = await _upload_or_file(db, user, file, file_id, what="CAD 묶음")
    try:
        summary = await svc.attach_cad(db, r, raw)
    except CadBundleError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"CAD 묶음을 받지 않았습니다: {exc}")
    msg = ("이미 붙은 묶음입니다 — 바꾼 것이 없습니다" if summary["already"]
           else "CAD 묶음을 갈아 끼웠습니다" if summary.get("replaced") else "CAD 묶음을 붙였습니다")
    return ok(summary, message=msg)


@router.post(
    "/reports/{report_id}/cae",
    dependencies=[Depends(rate_limit("upload", settings.ratelimit_upload_per_min))],
)
async def attach_ontology(
    report_id: str,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """후처리 온톨로지 꾸러미(`<리포트 이름>.ontology.json`, `dynaforge.onto_package`)를 리포트에 싣는다 — 캠페인 수준만 행으로
    (사용자 결정 10-31 (가)). 소유자만. 받아들인 어휘 판 · 짝 HTML 지문 · 종류 · 런 키에 안 맞으면 422 — 아무것도 바꾸지 않는다.
    같은 바이트는 행을 그대로 둔다(멱등), 다른 꾸러미면 그 리포트의 행을 통째로 바꾼다. 어느 쪽이든 끝에 코어 다리(core-link SRC-08)를
    지금 거울로 다시 짓는다 — 응답 `bridges` 에 규칙 선 · 사람 선 · 끊긴 사람 선 수와 후보 · 못 붙인 객체 수(사람 선은 다시 붙여도 남는다).
    리포트가 그사이 지워졌으면 404, 싣는 쓰기가 깨지면 500 과 짧은 까닭 — 어느 쪽이든 아무것도 바뀌지 않는다(옛 꾸러미 · 행 그대로).
    ★굳히다(COMMIT) 깨지면 다시 읽어 정한다 — 굳었으면 여느 붙이기처럼 답하고, 다시 읽지도 못하면 500 이 「실렸는지 모른다」 와 확인하는
    길(GET · 같은 꾸러미 다시 붙이기)을 말한다. 굳히다 깨진 그 틈에 다른 붙이기가 굳었으면 답은 여느 500 인데 실려 있는 것은 그 붙이기의
    꾸러미다 — 글의 「옛 꾸러미 · 행 그대로」 가 그때는 맞지 않는다(재검토 11-15 RF-A-1, 글은 그대로 뒀다)."""
    r = await _require_owned_report(db, user, report_id)
    # 꾸러미 크기 상한(푼 뒤) — .gz 는 푸는 동안 끊고, 안 눌린 것도 같은 한도로 본다(사용자 결정 12-03 D9).
    raw, name = await _read_upload(file, what="온톨로지 꾸러미", decompress_cap_mb=settings.max_onto_package_mb)
    if len(raw) > settings.max_onto_package_mb * 1024 * 1024:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            f"온톨로지 꾸러미가 상한(최대 {settings.max_onto_package_mb}MB)을 넘었습니다.")
    try:
        summary = await svc.attach_ontology(db, r, raw, filename=name or "")
    except OntoPackageError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"온톨로지 꾸러미를 받지 않았습니다: {exc}")
    except bridges.ReportGone:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "리포트를 찾을 수 없습니다 — 그사이 지워졌습니다")
    except svc.OntoAttachError as exc:
        if exc.unknown:                     # 굳히다 깨졌고 다시 읽지도 못했다 — 「아무것도 안 바꿨다」 고 말할 수 없다
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR,
                                f"온톨로지 꾸러미가 {exc} · GET /reports/{report_id}/cae 로 확인하거나 같은 꾸러미를 다시 붙이십시오")
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR,
                            f"온톨로지 꾸러미를 싣지 못했습니다 — {exc} · 아무것도 바꾸지 않았습니다(옛 꾸러미 · 행 그대로)")
    loaded = summary["counts"]["loaded"]
    msg = ("이미 실은 꾸러미입니다 — 행은 그대로 둡니다" if summary["already"]
           else "해석 온톨로지를 실었습니다 — " + " · ".join(f"{t.removeprefix('cae_')} {n}" for t, n in loaded.items() if n))
    brief = bridges.brief(summary.get("bridges"))
    return ok(summary, message=f"{msg} · {brief}" if brief else msg)


@router.get("/reports/{report_id}/cae")
async def report_ontology(
    request: Request,
    report_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """리포트 하나의 해석 온톨로지(cae — 과제 · 개정 스위치와 무관하게 돈다) — 캠페인 · 파트 판정(위험한 것부터, 최악 런의 각도 · 위치) · 하중 경로(충격량 큰 것부터) ·
    접촉(양쪽 파트) · 소견 · 응력 집중. 리포트를 읽을 수 있는 사람만(소유 · 같은 소속). 안 실었으면 `loaded: false` 와 까닭.
    코어 다리의 사람 선을 확정한 사람 · 메모를 쓴 사람(`bridges.lines[]` · `stale[]` 의 `decided_by` · `note_by`)은 리포트 주인 · 시스템
    관리자 · 그 사람 자신에게만 이메일 그대로, 같은 소속으로 읽는 사람에게는 이름 · 가린 이메일이다(F-09). 사람 선의 메모(`note`)는 그
    메모를 쓴 사람(`note_by`) · 시스템 관리자만 본다 — 리포트 주인이어도 남이 쓴 메모는 칸이 빠지고 `note_hidden: true` 다(사용자 결정
    「쓴 사람 · 관리자만」). 쓴 사람이 안 적힌 옛 메모는 시스템 관리자만. 선의 `dst_state` 는 코어 끝이 살아 있지 않을 때의 처지(과제
    `task_state` 와 같은 낱말 — 그런 사람 선은 남는다). 선의 해석 쪽 이름은 둘이다 — `src_label` 은 지금 보이는 이름(해석 객체의
    label, 사라진 객체의 선은 확정 때 남긴 글), `confirmed_label` 은 사람 선을 확정할 때 남긴 부르는 글(규칙 선은 null — 사용자 결정
    D10 ④).
    `can_edit_bridges` — 부른 사람이 사람 선을 확정 · 지울 수 있나(`_require_bridge_editor` 와 같은 자리 — 리포트 주인 · 시스템 관리자).
    화면이 확정 · 지우기 단추를 그릴지 이것으로 정한다(서버 관문은 그대로 403 을 낸다)."""
    r = await _require_report(db, user, report_id, request)
    got = await svc.ontology_view(db, r)
    await _shown_bridge_people(db, user, r, got.get("bridges"))
    got["can_edit_bridges"] = bool(user.is_system_admin or r.user_id == user.id)
    return ok(got)


async def _shown_bridge_people(db, user: User, report: ImpactReport, view) -> None:
    """다리 보기(`lines` · `stale`)의 사람 칸을 보는 사람에 맞춘다(제자리에서) — `_shown_bridge_lines`."""
    if not isinstance(view, dict):
        return
    await _shown_bridge_lines(db, user, report, [ln for k in ("lines", "stale") for ln in view.get(k) or []])


async def _shown_bridge_lines(db, user: User, report: ImpactReport, lines: list) -> None:
    """다리 선의 사람 칸(제자리에서) — 메모(`note`)는 쓴 사람(`note_by`) · 시스템 관리자만(`shown_note` — 리포트 주인이어도 남의 메모는
    못 본다), 확정한 사람 · 메모를 쓴 사람(`decided_by` · `note_by`)은 리포트 주인은 제 리포트의 선을 그대로, 그 밖에는 `shown_names`.
    보기 · 확정 응답의 `line` · 지우기 응답의 `was` 가 이것을 지난다."""
    lines = [ln for ln in lines if isinstance(ln, dict)]
    for ln in lines:
        shown_note(user, ln)                # 메모를 가리는 것은 쓴 사람의 이메일(가리기 전 값)로 본다
    names = await shown_names(db, user, [ln.get(k) for ln in lines for k in ("decided_by", "note_by")],
                              full=report.user_id == user.id)
    for ln in lines:
        for k in ("decided_by", "note_by"):
            if ln.get(k):
                ln[k] = names[ln[k]]


# ── 코어 다리의 사람 선(core-link SRC-08) — 확정 · 지우기는 리포트 주인과 시스템 관리자(사용자 결정 11-10) ───────────────

class BridgeIn(BaseModel):
    src_key: str = Field(min_length=1, max_length=300,
                         description="해석 객체 key — report_cae 의 key(예 part/3 · finding/2 · campaign)")
    dst_key: str = Field(min_length=1, max_length=300,
                         description="코어 객체 key — 후보(candidates)의 key 또는 ontology_find 로 찾은 것")
    dst_type: str = Field(default="", max_length=80,
                          description="주면 다리의 끝 타입과 맞는지 본다(part · failure_mode · analysis_method)")
    relation: str = Field(default="", max_length=80,
                          description="주면 다리 이름과 맞는지 본다(maps_to · indicates · follows_method)")
    note: str = Field(default="", max_length=2000,
                      description="메모 — 쓴 사람(note_by)이 함께 적히고 그 사람 · 시스템 관리자만 본다. 비우면 옛 메모를 그대로 둔다")


async def _require_bridge_editor(db, user, report_id, request: Request) -> ImpactReport:
    """사람 선을 확정 · 지우는 관문 — 리포트 주인과 시스템 관리자(사용자 결정 11-10 — 꾸러미를 붙이는 사람과 같은 자리).

    읽을 수 있는데(같은 소속) 주인이 아니면 **403** 으로 무엇이 막혔는지 말한다. 읽지도 못하면 404 다 — 리포트가 있다는 것도
    알리지 않는다(다른 리포트 길과 같다). 관리자는 리포트 읽기 공유와 상관없이 된다.
    """
    if user.is_system_admin:
        r = await db.get(ImpactReport, report_id)
        if r is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "리포트를 찾을 수 없습니다.")
        return r
    r = await _require_report(db, user, report_id, request)
    if r.user_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            "코어 다리의 사람 선을 확정하거나 지우는 것은 리포트 주인과 시스템 관리자만 할 수 있습니다 — "
                            "리포트 주인에게 부탁하십시오(보기는 report_cae 의 bridges).")
    return r


def _refused(got: dict) -> HTTPException:
    return HTTPException(got["status"], f"{got['error']}: {got['detail']}")


@router.post("/reports/{report_id}/cae/bridges")
async def confirm_cae_bridge(
    request: Request,
    report_id: str,
    body: BridgeIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """코어 다리의 **사람 선**을 긋는다 — 해석 파트 → 코어 부품(maps_to) · 소견 → 고장모드(indicates) · 캠페인 → 해석 방법(follows_method).
    후보(report_cae 의 bridges.candidates)의 짝이든, 타입이 맞는 아무 짝이든 된다. 사람 선은 꾸러미를 다시 붙여도 남는다.

    리포트 주인과 시스템 관리자만(같은 소속 읽기 사용자는 403). 거절 — 해석 객체 없음 404 · 다리가 없는 타입 · 끝 타입이 다름(cae_part 는
    part 에만) · 거울에 없음 · 허브에서 사용 안 함 422 · 다대일(파트 · 캠페인)인데 다른 사람 선이 이미 있음 409(먼저 지운다).
    같은 짝의 규칙 선은 사람 선으로 오르고, 다대일이면 그 객체의 다른 규칙 선은 빠진다(사람이 이긴다). 같은 짝의 사람 선이 이미 있으면
    `already` — 그 객체를 부르는 글이 확정 때와 달라졌으면(renamed) 지금 글로 맞추고 `relabeled`(was · now)를 준다. 새 메모를 주면
    메모와 쓴 사람을 새로 적고 `noted` 를 준다(글이 그대로여도 — 그때 확정한 사람 · 때는 그대로). 리포트가 그사이
    지워졌으면 404. 응답 `bridges` 는 다시 지은 셈. 메모(`note`)를 주면 쓴 사람(`note_by`)을 함께 적는다 — 메모는 그 사람 · 시스템
    관리자만 본다(응답 `line` 도 보기와 같이 가린다)."""
    r = await _require_bridge_editor(db, user, report_id, request)
    if not isinstance(r.ontology, dict):
        raise HTTPException(status.HTTP_409_CONFLICT, "이 리포트에 실은 해석 온톨로지가 없습니다 — 꾸러미부터 붙이십시오(POST /reports/{id}/cae)")
    got = await bridges.confirm(db, r, src_key=body.src_key, dst_key=body.dst_key, dst_type=body.dst_type,
                                relation=body.relation, by=user.email, note=body.note)
    if not got.get("ok"):
        raise _refused(got)
    await db.commit()
    await _shown_bridge_lines(db, user, r, [got["line"]])
    line, re_ = got["line"], got.get("relabeled")
    msg = (f"이미 이은 사람 선입니다 — {line['src_key']} → {line['dst_key']}"
           + (f" (부르는 이름을 지금 것으로 맞췄습니다 — 「{re_['was']}」 → 「{re_['now']}」)" if re_ else "")
           + (" (메모를 새로 적었습니다)" if got.get("noted") else "") if got.get("already")
           else f"사람 선을 확정했습니다 — {line['src_key']} → {line['dst_key']}"
           + (" (규칙 선을 사람 선으로 올렸습니다)" if got.get("promoted_rule") else "")
           + (f" (규칙 선 {', '.join(got['replaced_rule'])} 는 빠졌습니다)" if got.get("replaced_rule") else ""))
    return ok(got, message=msg)


@router.delete("/reports/{report_id}/cae/bridges")
async def remove_cae_bridge(
    request: Request,
    report_id: str,
    src_key: str = Query(min_length=1, max_length=300, description="해석 객체 key(예 part/3) — 끊긴 사람 선(stale)도 된다"),
    dst_key: str = Query(min_length=1, max_length=300, description="코어 객체 key"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """코어 다리의 **사람 선**을 지운다 — 끊긴 사람 선(가리키던 해석 객체가 다시 반입에서 사라진 것)도 지운다. 리포트 주인과 시스템 관리자만.
    규칙 선은 지우지 않는다(409 — 다시 지으면 다시 선다). 지운 뒤 다리를 다시 짓는다 — 그 짝이 정확히 맞으면 규칙 선으로 다시 선다.
    리포트가 그사이 지워졌으면 404. 응답 `was` 는 보기의 선과 같은 꼴이다(코어 끝의 `dst_label` · `dst_active` · `dst_deprecated` ·
    `dst_state` 까지 — 지운 때의 거울로) — 메모 · 사람 칸은 보기와 같이 가린다."""
    r = await _require_bridge_editor(db, user, report_id, request)
    got = await bridges.remove(db, r, src_key=src_key, dst_key=dst_key)
    if not got.get("ok"):
        raise _refused(got)
    await db.commit()
    await _shown_bridge_lines(db, user, r, [got["was"]])
    was = got["was"]
    return ok(got, message=f"사람 선을 지웠습니다 — {was['src_key']} → {was['dst_key']}"
                           + (" (끊긴 사람 선)" if got.get("was_stale") else ""))


@router.get("/cae/parts")
async def find_cae_parts(
    request: Request,
    min_severity: str | None = Query(default=None, pattern="^(CRITICAL|WARNING|UNKNOWN|OK)$",
                                     description="이 판정 이상(CRITICAL > WARNING > UNKNOWN > OK)"),
    max_safety_factor: float | None = Query(default=None, ge=0, description="최소 안전율이 이 값 이하"),
    project: str | None = Query(default=None, description="과제(수동 메타 또는 리포트에 박힌 이름)"),
    kind: str | None = Query(default=None, pattern="^(deep|sphere|impact)$"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0, le=OFFSET_MAX),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """리포트를 건너 파트 판정을 찾는다 — 위험한 것부터(판정 · 안전율 · 최악 응력 순으로 매긴 뒤 자른다). **읽을 수 있는 리포트의 것만**
    (소유 · 같은 소속, 관리자는 전사 — 리포트 검색과 같은 술어). {items, total(걸린 전체 수 — 자르기 전), truncated(이 쪽 뒤에 더
    있다), limit, offset}."""
    q = dict(type_slug="cae_part", is_admin=user.is_system_admin,
             affiliation=verified_affiliation(request.headers, user.email, settings.heax_gateway_secret), viewer=user,
             project=project, kind=kind, min_severity=min_severity, max_safety_factor=max_safety_factor)
    total = await svc.count_cae_rows(db, user.id, **q)
    rows = await svc.find_cae_rows(db, user.id, **q, limit=limit, offset=offset)
    return ok({"items": rows, "total": total, "truncated": offset + len(rows) < total, "limit": limit, "offset": offset})


@router.get("/cae/load-paths")
async def find_cae_load_paths(
    request: Request,
    sort: str = Query(default="impulse_max", pattern="^(impulse_max|engage_ratio|peak_force_max|work_max)$"),
    min_engage_ratio: float | None = Query(default=None, ge=0, le=1, description="맞닿은 런의 비율 하한(0~1)"),
    project: str | None = Query(default=None, description="과제(수동 메타 또는 리포트에 박힌 이름)"),
    kind: str | None = Query(default=None, pattern="^(deep|sphere|impact)$"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0, le=OFFSET_MAX),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """리포트를 건너 하중 경로(파트 쌍)를 찾는다 — sort 가 큰 것부터. 읽을 수 있는 리포트의 것만. {items, total(걸린 전체 수 — 자르기
    전), truncated(이 쪽 뒤에 더 있다), limit, offset}."""
    q = dict(type_slug="cae_load_path", is_admin=user.is_system_admin,
             affiliation=verified_affiliation(request.headers, user.email, settings.heax_gateway_secret), viewer=user,
             project=project, kind=kind, min_engage_ratio=min_engage_ratio)
    total = await svc.count_cae_rows(db, user.id, **q)
    rows = await svc.find_cae_rows(db, user.id, **q, sort=sort, limit=limit, offset=offset)
    return ok({"items": rows, "total": total, "truncated": offset + len(rows) < total, "limit": limit, "offset": offset})


@router.post("/reports/{report_id}/publish-datahub")
async def publish_report_to_datahub(
    request: Request,
    report_id: str,
    body: PublishDataHubBody,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """리포트를 AI Data Hub 의 범용 sim_report 레코드로 등재한다(과제/개발단계/BOM 연계)."""
    from app.reports.datahub import DataHubError, parse_stage

    # 외부(DataHub)에 이 리포트 명의로 레코드를 만드는 일이라 소유자만 — 읽기 공유와는 다르다.
    r = await _require_owned_report(db, user, report_id)
    if not settings.datahub_url:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "datahub_url 이 설정되지 않았습니다.")
    # stage 형식 오류는 클라이언트 잘못 → 400 으로 먼저 걸러낸다.
    # (미지정이면 서비스가 리포트 eng_meta 로 폴백하므로 여기선 준 값만 검증)
    if body.stage:
        try:
            parse_stage(body.stage)
        except DataHubError as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))
    try:
        res = await svc.publish_to_datahub(
            db, r, hub_url=settings.datahub_url,
            project=body.project, stage=body.stage, variation=body.variation,
            doe=body.doe, unit=body.unit, title=body.title,
        )
    except ValueError as exc:  # 원본 HTML 없음 등
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))
    except DataHubError as exc:  # 업로드/네트워크 실패
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"DataHub 등재 실패: {exc}")
    return ok(res, message=f"DataHub 등재 완료: {res['record_id']}", status_code=201)


@router.delete("/reports/{report_id}")
async def delete_report(
    request: Request,
    report_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    r = await _require_owned_report(db, user, report_id)
    await svc.delete_report(db, r)
    return ok(message="리포트가 삭제되었습니다.")
