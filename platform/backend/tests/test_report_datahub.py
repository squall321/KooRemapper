# DataHub 등재 레코드 빌더(순수 함수) 검증 — 네트워크 불필요.
"""Unit tests for app.reports.datahub record building (no network).

Verifies the generic sim_report envelope: eng_meta shape (DoeRef-safe), domain
discriminators land in durable places (inputs + tags + attachment.extra), and
stage parsing rules.
"""
from __future__ import annotations

import pytest

from app.models import ImpactCase, ImpactReport
from app.reports import datahub


def _report():
    r = ImpactReport(
        id="01TESTREPORT0000000000000",
        session_id="s", user_id=1, kind="sphere",
        generator="koo_sphere_report", project_name="Test_001",
        doe_strategy="cuboid_26", test_dir="/x",
        sim_params={"yield_stress": 800}, parts=[{"part_id": 1, "name": "Front\\Metal", "group": "Front"}],
        findings=[{"severity": "CRITICAL", "title": "t", "detail": "d", "recommendation": "r"}],
        summary={"worst_stress": {"value": 1046.2}}, n_cases=1,
    )
    c = ImpactCase(
        report_id=r.id, case_key="Run_x", identity={"angle": {"name": "E01"}},
        parts_metrics={"1": {"peak_stress": 1046.2}}, max_stress=1046.2, max_g=4.9e5,
    )
    return r, [c]


def test_parse_stage_rules():
    assert datahub.parse_stage("dv1") == {"phase": "dv", "round": "1"}
    assert datahub.parse_stage("pre") == {"phase": "pre"}
    assert datahub.parse_stage("pvr") == {"phase": "pv", "round": "r"}
    for bad in ("dv", "pre1", "xx", ""):
        with pytest.raises(datahub.DataHubError):
            datahub.parse_stage(bad)


def test_build_record_generic_envelope():
    r, cases = _report()
    rec = datahub.build_record(
        r, cases, sim_id="SIM-MX-CAE-2026-0000000001",
        project="S26-DROP", stage="dv1", variation="antA",
        doe="fullangle26:Test_001", unit="mm-t-s", title=None, html_name="report.html",
    )
    assert rec["data_type"] == "SIM" and rec["doc_type"] == "sim_report"
    assert rec["source_system"] == "DynaForge"
    # DoeRef 안전: study/case/factors 만.
    doe = rec["content"]["eng_meta"]["doe"]
    assert set(doe) <= {"study", "case", "factors"}
    assert doe["study"] == "fullangle26" and doe["case"] == "Test_001"
    assert doe["factors"]["strategy"] == "cuboid_26"
    assert rec["content"]["eng_meta"]["dev_revision"] == {"phase": "dv", "round": "1"}
    assert rec["content"]["eng_meta"]["design_variation"] == "antA"
    # 도메인 판별자는 생존 위치 3곳에.
    assert rec["content"]["inputs"]["sim_domain"] == "drop_impact"
    assert rec["content"]["inputs"]["report_kind"] == "sphere"
    assert "sim:drop_impact" in rec["tags"] and "kind:sphere" in rec["tags"]
    assert rec["content"]["attachments"][0]["extra"]["report_kind"] == "sphere"
    # 첨부 경로 규약(zip 내 경로와 일치해야 함).
    assert rec["content"]["attachments"][0]["file_path"] == "SIM-MX-CAE-2026-0000000001/report.html"
    assert rec["content"]["attachments"][0]["kind"] == "document"
    # 파트 → components, 최악 케이스 요약.
    assert len(rec["content"]["components"]) == 1
    assert rec["content"]["outputs"]["worst_cases"][0]["max_stress"] == 1046.2


def test_build_record_without_doe():
    r, cases = _report()
    rec = datahub.build_record(
        r, cases, sim_id="SIM-MX-CAE-2026-0000000002",
        project="P", stage="pre", variation=None, doe=None, unit="mm-t-s",
        title=None, html_name="r.html",
    )
    # doe 미지정이면 eng_meta.doe 없음(DoeRef.study 필수라 빈 doe 를 만들지 않는다).
    assert "doe" not in rec["content"]["eng_meta"]
    # doe_strategy 는 inputs 에 항상 보존.
    assert rec["content"]["inputs"]["doe_strategy"] == "cuboid_26"


def test_build_record_attaches_a_registered_hub_expert():
    """등재 레코드는 허브에 등록된 전문가 밑으로 간다(HWAX 요청서 10-15 K6-1 나).

    예전 키 dynaforge-report 는 허브에 등록된 적이 없어, 적재가 이름=키·설명 0자의 빈 전문가를
    말없이 만들었다(2026-08-15 스모크 등재). 이 등재는 낙하 해석이라 있는 전문가로 돌린다.
    """
    r, cases = _report()
    rec = datahub.build_record(
        r, cases, sim_id="SIM-MX-CAE-2026-0000000003",
        project="P", stage="dv1", variation=None, doe=None, unit="mm-t-s",
        title=None, html_name="r.html",
    )
    assert rec["agents"] == ["sim-drop-impact"]
    assert datahub.HUB_AGENT == "sim-drop-impact"


def test_build_record_carries_hotspot_summary_only_when_given():
    # 결정 7A(10-24) — 핫스팟 요약은 content.outputs.hotspots 에. 안 주면 키를 두지 않는다(빈 목록을 지어내지 않는다).
    r, cases = _report()
    kw = dict(sim_id="SIM-MX-CAE-2026-0000000002", project="S26-DROP", stage="dv1", variation=None,
              doe=None, unit="mm-t-s", title=None, html_name="report.html")
    hs = {"n_clusters": 3, "criteria": ["max_shear"], "parts": [1],
          "envelope": [{"part_id": 1, "criterion": "max_shear", "worst_angle": "E01", "stress_max": 812.0, "n_angles": 2}]}
    rec = datahub.build_record(r, cases, hotspots=hs, **kw)
    assert rec["content"]["outputs"]["hotspots"] == hs
    rec2 = datahub.build_record(r, cases, **kw)
    assert "hotspots" not in rec2["content"]["outputs"]


@pytest.mark.parametrize("kind,canned,expect", [
    ("sphere", {"available": True, "n_clusters": 5, "criteria": ["max_shear"], "parts": [1, 2], "order": "stress_max",
                "order_note": "n", "envelope": [{"part_id": 1}], "envelope_note": "e", "clusters": [{"x": 1}]},
     {"envelope": [{"part_id": 1}], "envelope_note": "e"}),
    ("deep", {"available": True, "n_clusters": 2, "criteria": ["x_tension"], "parts": [3], "order": "stress_max",
              "order_note": "n", "clusters": [{"part_id": 3}], "truncated": {"returned": 1, "total": 2}},
     {"clusters": [{"part_id": 3}], "truncated": {"returned": 1, "total": 2}}),
    ("deep", {"available": False, "n_records": 0, "clusters": []}, None),
    ("impact", {"available": True, "clusters": [{"part_id": 9}]}, None),
])
async def test_datahub_hotspot_summary_follows_the_hotspots_route(monkeypatch, kind, canned, expect):
    # 등재 요약은 `/hotspots` 와 같은 계산을 쓴다(베끼지 않는다) — sphere 는 포락, deep 은 군집, 없으면 None.
    from app.modules.reports import services
    calls = []

    async def fake_hotspots(db, report, **kw):
        calls.append(kw)
        return canned
    monkeypatch.setattr(services, "hotspots", fake_hotspots)
    r, _ = _report()
    r.kind = kind
    got = await services._datahub_hotspot_summary(None, r)
    if expect is None:
        assert got is None
    else:
        for k, v in expect.items():
            assert got[k] == v
        assert got["n_clusters"] == canned["n_clusters"] and got["criteria"] == canned["criteria"]
        assert ("envelope" in got) == (kind == "sphere") and ("clusters" in got) == (kind == "deep")
        assert calls == [{"top": services._DATAHUB_HOTSPOT_TOP}]


# ── 다음 SIM 번호 — 허브 목록을 끝까지 넘긴다(B6, 12-03) ──────────────────────────────────────────────

import httpx  # noqa: E402

_REAL_CLIENT = httpx.AsyncClient          # 가짜를 두 번 끼워도 진짜 위에 하나만 얹는다


def _fake_hub(monkeypatch, ids: list[str], *, report_total: bool = True):
    """허브 GET /api/records 흉내 — 한 쪽에 100 건까지(limit le=100), 갱신 시각 내림차순(= 주어진 차례)으로 offset 부터 자른다."""
    seen: list[dict] = []

    def handle(req: httpx.Request) -> httpx.Response:
        q = dict(req.url.params)
        seen.append(q)
        limit, offset = int(q["limit"]), int(q.get("offset", 0))
        assert limit <= 100, "허브는 limit 100 을 넘으면 422 다"
        body = {"items": [{"id": i} for i in ids[offset:offset + limit]], "limit": limit, "offset": offset}
        if report_total:
            body["total"] = len(ids)
        return httpx.Response(200, json=body)

    class Client(_REAL_CLIENT):
        def __init__(self, *a, **kw):
            super().__init__(*a, transport=httpx.MockTransport(handle), **kw)
    monkeypatch.setattr(datahub.httpx, "AsyncClient", Client)
    return seen


def _sim(seq: int, team: str = "MX", group: str = "CAE") -> str:
    from datetime import date
    return f"SIM-{team}-{group}-{date.today().year}-{seq:010d}"


async def test_next_sim_id_pages_past_the_first_hundred_and_uses_max_not_count(monkeypatch):
    """250 건 · 번호에 틈(11 ~ 20 없음) · 가장 큰 번호(260)는 셋째 쪽에 있다 — 첫 100 건만 보면 260 을 못 봐 겹친다."""
    seqs = [s for s in range(1, 261) if not 11 <= s <= 20]
    assert len(seqs) == 250
    order = sorted(seqs, key=lambda s: (s == 260, s))         # 260 이 맨 뒤(셋째 쪽)
    ids = [_sim(s) for s in order]
    ids.insert(5, _sim(999, team="XX"))                         # 다른 팀의 큰 번호는 세지 않는다(허브가 안 걸렀어도)
    seen = _fake_hub(monkeypatch, ids)
    got = await datahub._next_sim_id("http://hub")
    assert got == _sim(261), got
    assert [int(q["offset"]) for q in seen] == [0, 100, 200], seen
    first = seen[0]
    assert (first["data_type"], first["team"], first["group"], first["include_deleted"]) == ("SIM", "MX", "CAE", "true")


async def test_next_sim_id_without_a_total_stops_on_a_short_page(monkeypatch):
    seen = _fake_hub(monkeypatch, [_sim(s) for s in range(150, 0, -1)], report_total=False)
    assert await datahub._next_sim_id("http://hub") == _sim(151)
    assert [int(q["offset"]) for q in seen] == [0, 100]


async def test_next_sim_id_refuses_rather_than_guess_past_the_cap(monkeypatch):
    monkeypatch.setattr(datahub, "_MAX_PAGES", 2)
    _fake_hub(monkeypatch, [_sim(s) for s in range(1, 202)])
    with pytest.raises(datahub.DataHubError, match="상한 200 건을 넘습니다"):
        await datahub._next_sim_id("http://hub")
    _fake_hub(monkeypatch, [_sim(s) for s in range(1, 202)], report_total=False)
    with pytest.raises(datahub.DataHubError, match="2 쪽"):
        await datahub._next_sim_id("http://hub")


async def test_next_sim_id_on_an_empty_hub_is_one(monkeypatch):
    _fake_hub(monkeypatch, [])
    assert await datahub._next_sim_id("http://hub") == _sim(1)
