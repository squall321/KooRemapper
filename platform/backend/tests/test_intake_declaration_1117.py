# 외부 적재의 공식 답(capabilities.intake) · environment 칸 · inspect sha256 이 응답에 실리는지(2026-11-17 사용자 결정)
"""외부 적재 공식 답 · 환경 칸 · inspect 지문 (2026-11-17 · 결정 문서 D4 · D5 · 리스크 앱 RK-06).

왜 이 시험이 있나.

  게이트웨이 11-17 점검 — `/system/capabilities` 는 적재를 말하지 않았고, 적재 주소 · 토큰 · 크기 상한은 MCP 도구의 글 안에만
  있었다. 사용 쪽은 주소를 추측하다 401 에 멈췄다. 이제 capabilities 가 `intake` 묶음으로 답하고(게이트웨이 카탈로그가 그대로
  싣는다), 리포트 응답마다 어느 환경(dev · prod)의 report_id 인지 싣고, inspect 가 덱 지문(sha256)을 낸다. DB 없이 라우트 함수를
  바로 부른다.
"""
import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from starlette.requests import Request  # noqa: E402

from app.config import settings  # noqa: E402
from app.modules.reports.schemas import ReportListItem, ReportRead  # noqa: E402
from route_walk import flat_routes  # noqa: E402


def _request() -> Request:
    return Request({"type": "http", "method": "GET", "path": "/api/v1/system/capabilities", "headers": [],
                    "query_string": b"", "scheme": "http", "server": ("127.0.0.1", 8700), "client": ("127.0.0.1", 1)})


def _caps():
    from app.modules.system import routes as sysr
    resp = asyncio.run(sysr.capabilities(_request(), None))
    import json
    return json.loads(resp.body)["data"]


def test_capabilities_declares_intake(monkeypatch):
    monkeypatch.setattr(settings, "public_base", "")
    it = _caps()["intake"]
    assert it["method"] == "POST" and it["path"] == "/api/v1/reports/intake", it
    assert it["token"] == "kr_pat" and it["portal_auth_required"] is False, it
    # 묶음 적재(11-20 · DF-01) — 캠페인 길이 생겼고, 한 호출에 리포트 하나인 것은 그대로다
    assert it["batch"] is True and it["reports_per_call"] == 1, it
    assert it["campaign"] == {"create": "/api/v1/campaigns", "manifest": "/api/v1/campaigns/{campaign_id}/runs",
                              "status": "/api/v1/campaigns/{campaign_id}/ingest-status",
                              # ② 출처 · 유효성(DF-02 · DF-03 · 11-22)
                              "provenance": "/api/v1/campaigns/{campaign_id}/provenance",
                              "health": "/api/v1/campaigns/{campaign_id}/health",
                              "health_thresholds": "/api/v1/campaigns/{campaign_id}/health-thresholds",
                              "report_health": "/api/v1/reports/{report_id}/health",
                              # ③ 추출 완전성 · 삭제 관문(DF-04 · 11-22)
                              "required_extractions": "/api/v1/campaigns/{campaign_id}/required-extractions",
                              "deletion_clearance": "/api/v1/campaigns/{campaign_id}/deletion-clearance",
                              "report_extraction": "/api/v1/reports/{report_id}/extraction",
                              # ④ 보고서용 묶음(DF-13 · 11-22)
                              "bundles": "/api/v1/bundles",
                              "bundle": "/api/v1/bundles/{bundle_id}",
                              "bundle_diff": "/api/v1/bundles/{bundle_id}/diff",
                              "latest_bundle": "/api/v1/campaigns/{campaign_id}/bundles/latest",
                              # ⑤ 캠페인 분석(DF-05 · 06 · 08 ~ 12 · 11-22) — 판정 · 비 · 격자는 읽을 때 센다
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
                              # ⑥ 핫스팟 자리 · 덱 세션(DF-07 · DF-15 · 11-22)
                              "frame_offset": "/api/v1/campaigns/{campaign_id}/frame-offset",
                              "hotspot_sites": "/api/v1/campaigns/{campaign_id}/hotspot-sites",
                              "rename_session_part": "/api/v1/sessions/{session_id}/parts/{part_id}",
                              # ⑦ 캠페인 목록 · 하나 · 고치기 · 지우기 · 설정 한 번에 · 바뀐 것 목록(12-03)
                              "list": "/api/v1/campaigns", "get": "/api/v1/campaigns/{campaign_id}",
                              "update": "/api/v1/campaigns/{campaign_id}", "delete": "/api/v1/campaigns/{campaign_id}",
                              "settings": "/api/v1/campaigns/{campaign_id}/settings", "changes": "/api/v1/changes",
                              "form_fields": ["campaign_id", "run_key"],
                              "states": ["pending", "received", "skipped", "rejected"]}, it
    monkeypatch.setattr(settings, "ratelimit_enabled", True)
    assert _caps()["intake"]["rate_limit_per_min"] == settings.ratelimit_upload_per_min
    monkeypatch.setattr(settings, "ratelimit_enabled", False)
    assert _caps()["intake"]["rate_limit_per_min"] is None       # 한도를 껐으면 숫자를 내지 않는다
    assert it["max_upload_mb"] == settings.max_upload_mb and it["max_report_mb"] == settings.max_report_mb, it
    assert it["public_url"] is None, it   # 주소를 모르면 지어내지 않는다


def test_every_campaign_path_in_the_declaration_is_a_route_with_its_method():
    """적재 선언의 캠페인 주소가 모두 있는 라우트다 — 이름이 말하는 메서드(list · get 은 GET, update 는 PATCH, delete 는 DELETE)까지."""
    from app.main import create_app
    routes = {}
    for r in flat_routes(create_app()):
        for m in getattr(r, "methods", None) or ():
            routes.setdefault(r.path, set()).add(m)
    camp = _caps()["intake"]["campaign"]
    missing = sorted(k for k, v in camp.items() if isinstance(v, str) and v not in routes)
    assert not missing, missing
    for key, method in (("list", "GET"), ("get", "GET"), ("update", "PATCH"), ("delete", "DELETE"), ("settings", "PATCH"),
                        ("changes", "GET"), ("create", "POST"), ("manifest", "POST")):
        assert method in routes[camp[key]], (key, routes[camp[key]])


def test_capabilities_public_url_from_public_base(monkeypatch):
    monkeypatch.setattr(settings, "public_base", "https://portal.example:8088/")
    it = _caps()["intake"]
    assert it["public_url"] == "https://portal.example:8088/apps/kooremapper_api/api/v1/reports/intake", it


def test_environment_words(monkeypatch):
    for raw, word in (("development", "dev"), ("production", "prod"), ("Production ", "prod"), ("staging", "unknown")):
        monkeypatch.setattr(settings, "app_env", raw)
        assert settings.environment == word, (raw, settings.environment)


def test_report_responses_carry_environment(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    now = datetime.now(timezone.utc)
    # 필수 칸만 채운 행 — 없는 선택 칸은 스키마 기본값이 된다(from_attributes)
    row = SimpleNamespace(id="r1", session_id="s1", kind="sphere", label=None, source_file_id=None, generator=None,
                          generator_version=None, project_name=None, test_dir=None, sim_params=None, parts=None,
                          findings=None, summary=None, n_cases=1, created_at=now)
    for schema in (ReportRead, ReportListItem):
        dumped = schema.model_validate(row).model_dump()
        assert dumped["environment"] == "prod", (schema.__name__, dumped.get("environment"))


def test_inspect_carries_the_file_sha256(monkeypatch):
    from app.modules.sessions import routes as sr

    async def fake_get(db, user, session_id, file_id):
        return SimpleNamespace(filename="deck.k", sha256="ab" * 32, meta={"modelmeta": {"element_id_collisions": 3}})

    monkeypatch.setattr(sr.svc, "get_viewable_file", fake_get)
    import json
    d = json.loads(asyncio.run(sr.inspect_file("s1", 1, None, None)).body)["data"]
    assert d["sha256"] == "ab" * 32 and d["meta"]["modelmeta"]["element_id_collisions"] == 3, d
