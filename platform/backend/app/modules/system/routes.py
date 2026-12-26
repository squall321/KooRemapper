"""System status + capabilities — powers the frontend status/parity view and the
MCP system tools. Shows what's healthy and what web/MCP each support."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import MCP_PUBLIC_URL_ENV, settings
from app.database import get_db
from app.models import ImpactReport, Job, User
from app.runner import catalog, confine
from app.shared.auth import get_current_user
from app.shared.features import ontology_state
from app.modules.campaigns.services import STATES as CAMPAIGN_STATES
from app.modules.users.routes import mcp_add_command, mcp_public_url
from app.shared.responses import ok
from app.shared.text import one_line
from app.worker.runner_loop import worker_state

router = APIRouter(tags=["system"])

APP_VERSION = "0.1.0"

# MCP 서버 소스 경로 — 도구 수를 하드코딩하지 않고 여기서 @mcp.tool( 을 세어 산출한다.
_MCP_SERVER_SRC = Path(__file__).resolve().parents[4] / "mcp_server" / "server.py"


def _mcp_tool_count() -> int | None:
    """MCP 서버 소스의 @mcp.tool( 개수(단일 소스). 소스를 못 찾으면 None.

    별도 프로세스라 런타임 introspection 이 어려워 소스를 직접 센다. None 이면 프론트는
    개수 없이 'MCP 도구' 로만 표시한다(하드코딩 리터럴을 두지 않기 위함).
    """
    try:
        src = _MCP_SERVER_SRC.read_text(encoding="utf-8")
    except OSError:
        return None
    # 줄 머리의 데코레이터만 센다 — 주석 · 설명 글 속의 같은 글자는 도구가 아니다(11-30 주석 한 줄이 127 을 128 로 셌다)
    return sum(1 for line in src.splitlines() if line.startswith("@mcp.tool("))


def _gmsh_available() -> bool:
    # next to the binary (findGmshExe convention) or on PATH
    bindir = settings.kooremapper_bin.parent
    for c in (bindir / "gmsh" / "gmsh.exe", bindir / "gmsh" / "gmsh"):
        if c.exists():
            return True
    return shutil.which("gmsh") is not None


#: 후처리 판을 볼 기간 · 응답에 싣는 줄 수 — 운영에서 「지금 어느 판이 도는가」 를 보는 칸이라 오래된 판은 뺀다. 자른 것은 전체 수 ·
#: 잘림으로 말한다(postprocess_versions_total · _truncated · observed_images_total · _truncated — B2).
POSTPROCESS_VERSION_DAYS = 90
POSTPROCESS_VERSION_MAX = 10


#: 남이 지은 글(꾸러미의 producer)을 목록에 낼 때의 상한 — 찍히는 글자 한 줄.
POSTPROCESS_TEXT_MAX = 80


def _one_line(v, cap: int = POSTPROCESS_TEXT_MAX) -> str | None:
    """찍히는 글자 한 줄 · 상한 — 줄바꿈 · 제어 문자는 빈칸으로 접는다. 비면 None(`app.shared.text.one_line`)."""
    return one_line(v, cap)


async def _postprocess_versions(db: AsyncSession) -> list[dict]:
    """최근 7-1 반입 리포트에 실려 온 후처리 판 — `ontology.producer` 의 서로 다른 {name, adapter, version} · 수 · 마지막 시각.
    최근 것부터 **모두** 낸다(응답에 싣는 줄 수는 system_status 가 자르고 전체 수를 함께 싣는다).

    왜(2026-11-12, 포털 낙하 파이프라인 (c)) — stcx 에 접속하지 않고도 운영에서 실제로 어느 후처리 판(예 v51)이
    도는지 본다. 꾸러미가 없거나 판이 빈 리포트는 세지 않는다 — 판을 모르는 것을 판이 없다고 하지 않는다.

    합친 판 검토(kooremapper-4a, 11-15)가 셋을 고쳤다 —
    · 후처리(koo_deep_report)가 쓰는 칸은 `tool` · `adapter` · `version` · `created_utc` 다(`name` 이 아니다 — 픽스처
      `cae_package_v14_min.json`). 이름은 `tool`(없으면 옛 `name`), 어댑터가 다르면 다른 줄이다. 빈 `version`(dev 호스트)은 건너뛴다.
    · **7-1 로 들어온 리포트(`external_job_key` 가 있는 것)만** 센다 — 손으로 붙이는 꾸러미의 producer 는 아무나 지을 수
      있어 「운영에서 실제로 도는 판」 이 아니고, 지어낸 판이 진짜 판을 목록에서 밀어낼 수 있다.
    · 그래도 남이 지은 글이다 — 로그인한 모두에게 나가므로 찍히는 글자 한 줄 · 80자로 접는다.
    """
    from datetime import datetime, timedelta, timezone
    prod = ImpactReport.ontology["producer"]
    # 앞부분만 가져온다 — 남이 지은 긴 글이 DB 에서 통째로 넘어오지 않게(어차피 80자로 접는다).
    head = POSTPROCESS_TEXT_MAX * 4
    tool = func.substr(func.coalesce(prod["tool"].astext, prod["name"].astext), 1, head)
    adapter = func.substr(prod["adapter"].astext, 1, head)
    ver = func.substr(prod["version"].astext, 1, head)
    last = func.max(ImpactReport.created_at)
    since = datetime.now(timezone.utc) - timedelta(days=POSTPROCESS_VERSION_DAYS)
    rows = (await db.execute(
        select(tool, adapter, ver, func.count(), last)
        .where(ImpactReport.external_job_key.is_not(None), ver.is_not(None), ver != "",
               ImpactReport.created_at >= since)
        .group_by(tool, adapter, ver).order_by(last.desc()))).all()
    # 접은 뒤 같아진 줄은 합친다 — 접기 전에는 달랐어도 사람에게는 같은 판이다.
    merged: dict[tuple, dict] = {}
    for n, a, v, c, t in rows:
        key = (_one_line(n), _one_line(a), _one_line(v))
        if key[2] is None:
            continue
        m = merged.setdefault(key, {"name": key[0], "adapter": key[1], "version": key[2], "n": 0, "last": None})
        m["n"] += c
        m["last"] = t if m["last"] is None or (t and t > m["last"]) else m["last"]
    out = sorted(merged.values(), key=lambda m: m["last"] or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    return [{"name": m["name"], "adapter": m["adapter"], "version": m["version"], "n": m["n"],
             "last_at": m["last"].isoformat() if m["last"] else None} for m in out]


async def _observed_images(db: AsyncSession) -> dict:
    """최근 7-1 반입 리포트가 관측한 이미지(⑥, 2026-11-24) — 칸(post · manifest_node_pre)마다 서로 다른 {sha256, version(,
    kooremapper_commit)} · 리포트 수 · 노드 수 · 마지막 시각. 기간은 `postprocess_versions` 와 같고, 칸마다 최근 것부터 모두 낸다(자르기는
    system_status).

    반입(`postprocess_return._digest`)이 고른 `reservation.manifest.images_observed` 를 센다 — `post` 는 리포트를 만든 노드의
    후처리 SIF, `manifest_node_pre` 는 매니페스트 노드에 깔려 있던 전처리 SIF(배포 상태 — 전처리가 쓴 판의 증거가 아니다)다.
    SIF 가 없던(present 가 true 가 아닌) 관측 · sha256 과 판을 둘 다 모르는 관측은 세지 않는다. sha256 · 커밋은 반입이 hex
    만 남기고 판 · 노드는 한 줄 80자로 접어 두어 접은 뒤 합칠 일이 없다 — 그래도 남이 지은 글이라 낼 때 한 번 더 접는다.
    """
    from datetime import datetime, timedelta, timezone
    since = datetime.now(timezone.utc) - timedelta(days=POSTPROCESS_VERSION_DAYS)
    head = POSTPROCESS_TEXT_MAX * 4
    last = func.max(ImpactReport.created_at)
    out: dict[str, list[dict]] = {}
    for field, role in (("manifest_node_pre", "pre"), ("post", "post")):
        obs = ImpactReport.reservation["manifest"]["images_observed"][field]
        sha = func.substr(obs["sha256"].astext, 1, 64)
        ver = func.substr(obs["version"].astext, 1, head)
        node = func.substr(obs["node"].astext, 1, head)
        keys = [sha, ver] + ([func.substr(obs["kooremapper_commit"].astext, 1, 40)] if role == "pre" else [])
        rows = (await db.execute(
            select(*keys, func.count(), func.count(func.distinct(node)), last)
            .where(ImpactReport.external_job_key.is_not(None), ImpactReport.created_at >= since,
                   obs["present"].astext == "true", or_(sha.is_not(None), ver.is_not(None)))
            .group_by(*keys).order_by(last.desc()))).all()
        out[field] = []
        for row in rows:
            n, nodes, t = row[-3:]
            line = {"sha256": _one_line(row[0], 64), "version": _one_line(row[1])}
            if role == "pre":
                line["kooremapper_commit"] = _one_line(row[2], 40)
            out[field].append({**line, "n": n, "nodes": nodes, "last_at": t.isoformat() if t else None})
    return out


@router.get("/system/status")
async def system_status(request: Request, _user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    _mcp_url = mcp_public_url(request)
    db_ok = True
    queued = running = 0
    try:
        await db.execute(text("SELECT 1"))
        queued = (await db.execute(select(func.count(Job.id)).where(Job.status == "queued"))).scalar_one()
        running = (await db.execute(select(func.count(Job.id)).where(Job.status == "running"))).scalar_one()
    except Exception:
        db_ok = False
    try:
        pp_versions = await _postprocess_versions(db) if db_ok else None
    except Exception:          # 덧붙인 칸이 상태 응답 전체를 깨지 않게 — 못 셌다는 것은 None 으로 말한다
        pp_versions = None
    try:
        observed_images = await _observed_images(db) if db_ok else None
    except Exception:          # 같은 까닭 — 못 셌으면 None
        observed_images = None
    cap = POSTPROCESS_VERSION_MAX
    return ok({
        "version": APP_VERSION,
        "env": settings.app_env,
        "api": {"ok": True, "port": settings.api_port},
        "database": {"ok": db_ok, "port": None},
        # 뒤 넷은 이 서버의 워커 고리 — alive 가 false 면 대기 잡이 돌지 않는다(note 가 까닭 · 심장 박동은 last_beat_at · beat_age_s)
        "worker": {"concurrency": settings.worker_concurrency, "queued": queued, "running": running, **worker_state()},
        "binary": {"present": settings.kooremapper_bin.exists()},
        "gmsh": {"available": _gmsh_available(), "note": "meshfix 전용"},
        # 작업 프로그램 가두기 — 커널 규칙(Landlock)이 서나. 관리자에게만 낸다(없는 박스는 경로 검사만 선다 · `runner/confine.py`)
        "confine": {"landlock_abi": confine.kernel_abi()} if _user.is_system_admin else None,
        # ⚠ 공개 주소는 **설정에 있을 때만** 낸다 — 예전엔 `http://<host>:<port>/mcp` 라는 자리표시자를
        # 줬는데, 사람은 그것을 주소로 읽고 `<host>` 만 자기 호스트로 바꿔 붙였다(포트·경로가 틀린 채).
        # 세 자리(여기·capabilities·토큰 화면)가 **같은 함수**를 써야 한 요청에서 서로 다른 답이 안 나온다.
        "mcp": {"port": settings.mcp_port,
                "url": _mcp_url or None,
                "url_note": None if _mcp_url
                else f"{MCP_PUBLIC_URL_ENV} 미설정 — 공개 주소를 모릅니다(지어내지 않습니다). "
                     "토큰 발급 화면의 접속 명령도 이 값이 있어야 나옵니다"},
        "rate_limit": {"enabled": settings.ratelimit_enabled},
        "signup": {"enabled": settings.allow_signup},
        "operations": len(catalog.operation_names()),
        # 최근 리포트가 실어 온 후처리 판 — None 이면 못 셌다, [] 이면 그 기간에 꾸러미 실린 리포트가 없다. 최근 것부터 10줄 · 전체 수 · 잘림
        "postprocess_versions": None if pp_versions is None else pp_versions[:cap],
        "postprocess_versions_total": None if pp_versions is None else len(pp_versions),
        "postprocess_versions_truncated": None if pp_versions is None else len(pp_versions) > cap,
        "postprocess_versions_window_days": POSTPROCESS_VERSION_DAYS,
        "observed_images": None if observed_images is None else {k: v[:cap] for k, v in observed_images.items()},
        "observed_images_total": None if observed_images is None else {k: len(v) for k, v in observed_images.items()},
        "observed_images_truncated": None if observed_images is None else any(len(v) > cap for v in observed_images.values()),
    })


# Capability parity matrix: which features are reachable via web and via MCP.
_PARITY = [
    {"feature": "세션 관리", "web": True, "mcp": True},
    {"feature": "파일 업로드/조회/다운로드", "web": True, "mcp": True, "note": "MCP는 로컬경로 업로드도 지원"},
    {"feature": "오퍼레이션 카탈로그/옵션", "web": True, "mcp": True},
    {"feature": "오퍼레이션 실행/Job/로그/취소", "web": True, "mcp": True},
    {"feature": "낙하/충격 리포트 인제스트/분석", "web": True, "mcp": True,
     "note": "웹은 업로드·원샷 반입·분석 7탭(ReportsPanel/ReportAnalysis)"},
    {"feature": "해석 온톨로지 보기·붙이기(리포트)", "web": True, "mcp": True,
     "note": "리포트 상세 「해석 온톨로지」(파트 판정 · 하중 경로 · 꾸러미 붙이기) · report_cae · attach_cae_package"},
    {"feature": "해석 온톨로지 질의(리포트를 건너)", "web": True, "mcp": True,
     "note": "find_cae_parts · find_cae_load_paths(REST /cae/parts · /cae/load-paths) — 웹은 「해석 온톨로지 찾기」(/reports/cae — 파트 판정 · "
             "하중 경로 탭)"},
    {"feature": "해석 온톨로지 코어 다리(cae → 코어 · 사람 선 확정)", "web": True, "mcp": True,
     "note": "보기는 report_cae 의 bridges(선 · 끊긴 사람 선 · 후보) — 확정 · 지우기는 REST POST · DELETE /reports/{id}/cae/bridges"
             "(리포트 주인 · 시스템 관리자). 웹은 리포트 화면 「자료 · 설정」 의 해석 온톨로지(코어 다리 — 보기 · 확정 · 지우기)"},
    {"feature": "캠페인 묶음 적재(런 목록 · 적재 상태)", "web": True, "mcp": True,
     "note": "create_campaign · ingest_campaign_manifest · campaign_ingest_status · list_campaigns · get_campaign · update_campaign · "
             "delete_campaign(REST /campaigns … — 지우기는 리포트를 남깁니다) — 리포트 본문은 REST intake 에 campaign_id · run_key 를 붙여 "
             "보냅니다. 웹은 캠페인 작업대(/campaigns — 새 캠페인 · 「개요」 · 「반입」 탭)"},
    {"feature": "캠페인 런 출처 · 유효성(설정 세대 · 건강 판정)", "web": True, "mcp": True,
     "note": "campaign_provenance · campaign_health_table · report_health · set_campaign_health_thresholds — 출처 · 건강 수치는 "
             "런 목록(ingest_campaign_manifest)에 싣습니다. 웹은 캠페인 「건강」 탭 · 리포트 화면 「개요」 의 「캠페인 런」"},
    {"feature": "캠페인 추출 완전성 · d3plot 삭제 허가(조회만)", "web": True, "mcp": True,
     "note": "campaign_deletion_clearance · report_extraction · set_campaign_required_extractions — 추출 목록은 런 목록에, 필수 "
             "목록은 캠페인에 싣습니다. 피크를 돌려주는 리포트 응답에 peak_provenance 가 실립니다. 지우기는 하지 않습니다. 웹은 캠페인 「건강」 탭"
             "(필수 추출 · d3plot 삭제 허가) · 리포트 화면 「개요」 의 「캠페인 런」(피크 출처)"},
    {"feature": "보고서용 묶음(캠페인 숫자 · 그림 재료 · 판)", "web": True, "mcp": True,
     "note": "build_report_bundle · report_bundle · report_bundle_diff(REST /bundles · /campaigns/{id}/bundles/latest) — 숫자마다 "
             "출처 경로 · 판마다 바뀐 숫자. 렌더는 하지 않습니다. 웹은 캠페인 「묶음」 탭"},
    {"feature": "캠페인 분석(각도 표 · 통계 · 피크 · 여유 · 구면 지도 · 자리 · 리비전 비교 · 설정 쌍)", "web": True, "mcp": True,
     "note": "campaign_angle_table · campaign_angle_stats · campaign_peak_table · campaign_part_margin · campaign_sphere_map · "
             "campaign_site_table · campaign_site_map · compare_campaigns · compare_config_pairs(쓰기 — set_campaign_part_groups · "
             "set_campaign_criteria · set_campaign_sites · import_part_map · set_campaign_pair_rule). 웹은 캠페인 「분석」 · 「비교」 · 「설정」 탭"},
    {"feature": "캠페인 핫스팟 자리(덱 좌표 · 각도 사이 되풀이)", "web": True, "mcp": True,
     "note": "campaign_hotspot_sites · set_campaign_frame_offset — 결과 틀 + 이동값 = 덱 틀, bbox 포함률. 웹은 캠페인 「분석」 탭의 「핫스팟 자리」 · "
             "「설정」 탭(이동값)"},
    {"feature": "바뀐 것 목록(사건 커서 — 포털 공통 계약 R1)", "web": True, "mcp": True,
     "note": "list_changes(REST GET /changes) — 세션 · 파일 · 잡 · 리포트 · 캠페인 런 · 자동 실행 · 레시피 실행 사건을 시각 차례로. "
             "게이트웨이가 묻고 이벤트로 다시 냅니다. 웹은 콘솔 알림(열려 있는 동안 커서로 이어 받습니다)"},
    {"feature": "파트 이름(*PART 제목 바꾸기)", "web": True, "mcp": True,
     "note": "rename_session_part(*PART 제목 제자리 바꾸기) — 웹은 파일 자세히 · 파트 연결도 표의 연필"},
    {"feature": "덱 세션 판 · CAD 연결", "web": False, "mcp": True,
     "note": "get_session 응답의 environment · deck_revision_label · linked_cad · revision_warning — 판 라벨 · 연결은 REST PATCH /sessions/{id} 와 "
             "get_session 응답뿐입니다(웹 화면에는 없습니다)"},
    {"feature": "내 정보(whoami)", "web": True, "mcp": True},
    {"feature": "시스템 상태", "web": True, "mcp": True},
    {"feature": "허브 기준정보 보기(온톨로지)", "web": True, "mcp": True,
     "note": "읽기 전용 — 정본은 SP 허브(ontology_types · ontology_find · ontology_object)"},
    {"feature": "허브 받기 관리(admin)", "web": True, "mcp": False,
     "note": "지금 받기 · 처음부터 · 강제 정리 · 합친 과제 옮기기 — 전사 데이터를 움직이므로 관리자 화면 전용"},
    {"feature": "MCP 토큰 발급", "web": True, "mcp": False, "note": "보안상 웹 전용"},
    {"feature": "사용자 관리(admin)", "web": True, "mcp": False},
]


# 대표 업무 표 — 정본은 MCP 서버 옆 guide.json 하나다(MCP get_guide 가 읽는 그 파일 · 백엔드 시험 test_mcp_guide.py 가 도구 이름을 대조).
# API · MCP 인스턴스 둘 다 리포를 /workspace 로 붙여(infra/scripts/start.sh) 같은 파일을 읽는다 — 위 도구 수 세기와 같은 길이다. 사본을 두지
# 않는다(두 벌이면 한쪽만 고쳐진다).
_GUIDE_JSON = _MCP_SERVER_SRC.parent / "guide.json"


@router.get("/system/guide")
async def guide(_user: User = Depends(get_current_user)):
    """대표 업무 다섯(guide.json) — 콘솔 길잡이 화면이 읽는다. 업무마다 key · title · purpose · steps(MCP 도구 이름 차례) · entry_tool ·
    writes · note. `_` 로 시작하는 칸(주석)은 싣지 않는다. 파일을 못 읽으면 503(빈 표로 답하지 않는다)."""
    try:
        raw = json.loads(_GUIDE_JSON.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            f"길잡이 표(guide.json)를 읽지 못했습니다 — {type(exc).__name__}")
    return ok({k: v for k, v in raw.items() if not k.startswith("_")})


@router.get("/system/capabilities")
async def capabilities(request: Request, _user: User = Depends(get_current_user)):
    return ok({
        "operations": len(catalog.operation_names()),
        # 하드코딩 대신 MCP 소스의 @mcp.tool( 을 세어 산출(None 이면 프론트가 개수 생략).
        "mcp_tools": _mcp_tool_count(),
        # 과제·개정 기능의 **스위치 상태**. 화면이 이것으로 숨기고, 포탈의 설정 항목이
        # 「켜졌나」를 여기서 확인한다. 꺼짐은 **사유와 함께** 낸다 — 꺼짐과 고장을 같은
        # 모양으로 만들지 않는다. 판정은 `shared/features.py` 한 곳에서만 한다.
        "ontology": ontology_state(),
        # 부품 찾기 LLM 보조가 켜졌나(KOORM_LLM_BASE_URL · _MODEL) — 꺼져 있으면 사전 · 흐린 일치만(get_guide 가 읽는다)
        "part_search_llm": bool(settings.llm_base_url and settings.llm_model),
        "parity": _PARITY,
        # ⚠ 주소를 모를 때 f-string 에 빈 값을 끼우면 **URL 칸만 빈 명령**이 나온다 — 화면이 그것을
        # 복사 버튼과 함께 그리고, 붙여넣으면 claude 가 `--header` 값을 URL 로 먹는다. 토큰 화면과
        # 같은 함수를 써서 그때는 명령 대신 '무엇을 설정해야 하는지' 를 낸다(요청서 ④ 고침 2).
        "mcp_url": mcp_public_url(request) or None,
        "mcp_add_hint": mcp_add_command(request, "kr_..."),
        "mcp_desktop_hint": "Claude Desktop은 mcp-remote 브리지 사용 (mcp_server/CLAUDE_DESKTOP.md)",
        # ★외부 적재의 공식 답(2026-11-17 · 결정 문서 D4) — 게이트웨이 카탈로그(GW-01)가 이것을 그대로 싣는다. 토큰은 이 서버가
        #   발급한 kr_ PAT(Authorization: Bearer)이고 API 가 스스로 검증하므로 포털 관문(portal_auth)이 필요 없다. 운영 게이트웨이가
        #   그 헤더를 실제로 넘기는지는 이 칸이 보증하지 않는다 — 401 이면 detail 글로 가른다(MCP `upload_instructions`).
        #   공개 주소는 운영자가 KOORM_PUBLIC_BASE 를 넣어야 채워진다(비면 null).
        #   ★`batch` 는 캠페인 묶음 적재(2026-11-20 · DF-01)가 있다는 뜻이다 — 런 목록을 먼저 올리고 런마다 이 길에
        #   `campaign_id` · `run_key` 를 붙여 보내면 같은 내용은 건너뛴다. 한 호출에 리포트 하나인 것은 그대로다
        #   (`reports_per_call`). 분당 한도는 올리기 길 전체가 토큰 하나에 나눠 쓴다(넘으면 429 `Retry-After`).
        "intake": {
            "method": "POST",
            "path": "/api/v1/reports/intake",
            "public_url": (settings.public_base.rstrip("/") + "/apps/kooremapper_api/api/v1/reports/intake")
                          if settings.public_base.strip() else None,
            "mcp_url": mcp_public_url(request) or None,
            "token": "kr_pat",
            "portal_auth_required": False,
            "max_upload_mb": settings.max_upload_mb,
            "max_report_mb": settings.max_report_mb,
            "batch": True,
            "reports_per_call": 1,
            "rate_limit_per_min": (settings.ratelimit_upload_per_min
                                   if settings.ratelimit_enabled and settings.ratelimit_upload_per_min > 0 else None),
            "campaign": {
                "create": "/api/v1/campaigns",
                "manifest": "/api/v1/campaigns/{campaign_id}/runs",
                "status": "/api/v1/campaigns/{campaign_id}/ingest-status",
                # ② 출처 · 유효성(DF-02 · DF-03 · 2026-11-22) — 런 목록이 provenance · config_generation · superseded_by · health 를 받는다
                "provenance": "/api/v1/campaigns/{campaign_id}/provenance",
                "health": "/api/v1/campaigns/{campaign_id}/health",
                "health_thresholds": "/api/v1/campaigns/{campaign_id}/health-thresholds",
                "report_health": "/api/v1/reports/{report_id}/health",
                # ③ 추출 완전성 · 삭제 관문(DF-04 · 2026-11-22) — 런 목록이 extraction 을 받는다 · 허가는 조회만
                "required_extractions": "/api/v1/campaigns/{campaign_id}/required-extractions",
                "deletion_clearance": "/api/v1/campaigns/{campaign_id}/deletion-clearance",
                "report_extraction": "/api/v1/reports/{report_id}/extraction",
                # ④ 보고서용 묶음(DF-13 · 2026-11-22) — 판은 주소(bundle_id)에 쌓인다
                "bundles": "/api/v1/bundles",
                "bundle": "/api/v1/bundles/{bundle_id}",
                "bundle_diff": "/api/v1/bundles/{bundle_id}/diff",
                "latest_bundle": "/api/v1/campaigns/{campaign_id}/bundles/latest",
                # ⑤ 캠페인 분석(DF-05 · 06 · 08 ~ 12 · 2026-11-22) — 판정 · 비 · 격자는 읽을 때 센다
                "part_groups": "/api/v1/campaigns/{campaign_id}/part-groups",
                "angle_table": "/api/v1/campaigns/{campaign_id}/angle-table",
                "angle_stats": "/api/v1/campaigns/{campaign_id}/angle-stats",
                "peaks": "/api/v1/campaigns/{campaign_id}/peaks",
                "criteria": "/api/v1/campaigns/{campaign_id}/criteria",
                "part_margin": "/api/v1/campaigns/{campaign_id}/part-margin",
                "sphere_map": "/api/v1/campaigns/{campaign_id}/sphere-map",
                "sites": "/api/v1/campaigns/{campaign_id}/sites",
                "site_map": "/api/v1/campaigns/{campaign_id}/site-map",
                "part_maps": "/api/v1/part-maps",
                "part_map": "/api/v1/part-maps/{map_id}",
                "compare": "/api/v1/campaigns/compare",
                "pair_rule": "/api/v1/campaigns/{campaign_id}/pair-rule",
                "config_pairs": "/api/v1/campaigns/{campaign_id}/config-pairs",
                # ⑥ 핫스팟 자리 · 덱 세션(DF-07 · DF-15 · 2026-11-22)
                "frame_offset": "/api/v1/campaigns/{campaign_id}/frame-offset",
                "hotspot_sites": "/api/v1/campaigns/{campaign_id}/hotspot-sites",
                "rename_session_part": "/api/v1/sessions/{session_id}/parts/{part_id}",
                # ⑦ 캠페인 목록 · 하나(GET) · 고치기(PATCH) · 지우기(DELETE) · 설정 한 번에 · 바뀐 것 목록(갈래 α B4 · B1 · 2026-12-03)
                "list": "/api/v1/campaigns",
                "get": "/api/v1/campaigns/{campaign_id}",
                "update": "/api/v1/campaigns/{campaign_id}",
                "delete": "/api/v1/campaigns/{campaign_id}",
                "settings": "/api/v1/campaigns/{campaign_id}/settings",
                "changes": "/api/v1/changes",
                "form_fields": ["campaign_id", "run_key"],
                "states": list(CAMPAIGN_STATES),
            },
        },
    })
