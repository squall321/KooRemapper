# 캠페인 목록 · 하나 · 고치기 · 지우기(GET /campaigns · GET · PATCH · DELETE /campaigns/{id}) — 주인만 · 쪽 · 만들기와 같은 검사 · 지우면 리포트는 남는다
"""계획 docs/01-plan/features/finish-all-1203.plan.md 갈래 α(B4).

지우기는 캠페인의 행(런 · 무리 · 기준값 · 자리 · 자리 지표)만 FK 로 함께 지우고, 런에 묶였던 리포트 · 세션과 캠페인을 담은 묶음 판은 남긴다.
"""
from __future__ import annotations

import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest
import ulid
from sqlalchemy import func, select, update

from app.config import settings
from app.database import SessionLocal
from app.models import (Campaign, CampaignPartGroup, CampaignRun, CampaignSite, CampaignSiteMetric, CriteriaBinding, ImpactReport,
                        ReportBundle, Session)
from app.shared import storage
from group_helpers import auth, client, drop, make_user

pytestmark = pytest.mark.asyncio(loop_scope="session")
API = "/api/v1/campaigns"
GROUPS = [{"group_key": "front", "part_ids": [1, 2]}]
CRITERIA = [{"group_key": "front", "metric_axis": "von_mises", "criterion_value": 100, "unit": "MPa"}]
SITES = [{"site_id": "T01", "face": "TOP", "col": 1, "row": 1, "x_mm": 0, "y_mm": 0,
          "metrics": [{"part": "7", "metric": "board_strain_ue", "value": 660}, {"part": "8", "metric": "board_strain_ue", "value": 1}]}]
# 만들기가 422 로 거절하는 몸 — 고치기도 같은 것을 거절해야 한다(같은 검사)
BAD = [
    {"thicknes_axis": "Z"},                     # 모르는 칸
    {"dev_rev": "dv"},                          # 차수 없는 개발단계
    {"name": "   "},                            # 빈 이름
    {"name": "x" * 256},
    {"project": "p" * 65},
    {"thickness_axis": "W"},
    {"drop_height_mm": -1},
    {"duration_ms": -0.5},
    {"impactor": {"mass": 1}},                  # 충격자의 모르는 열쇠
    {"impactor": {"mass_g": -1}},
]


@pytest.fixture(autouse=True)
def _no_ratelimit():
    prev = settings.ratelimit_enabled
    settings.ratelimit_enabled = False
    yield
    settings.ratelimit_enabled = prev


def _name(tag: str = "") -> str:
    return f"crud-{tag}{uuid.uuid4().hex[:8]}"


async def _create(c, u, **fields) -> dict:
    r = await c.post(API, json={"name": _name(), **fields}, headers=auth(u))
    assert r.status_code == 201, r.text
    return r.json()["data"]


async def test_only_the_owner_reads_changes_or_deletes_a_campaign(db):
    u, other = await make_user(db), await make_user(db)
    try:
        async with client() as c:
            cid = (await _create(c, u))["campaign_id"]
            for call in (c.get(f"{API}/{cid}", headers=auth(other)),
                         c.patch(f"{API}/{cid}", json={"project": "남"}, headers=auth(other)),
                         c.delete(f"{API}/{cid}", headers=auth(other))):
                r = await call
                assert r.status_code == 404 and "캠페인을 찾을 수 없습니다" in r.json()["message"], r.text
            assert cid not in {x["campaign_id"] for x in (await c.get(API, headers=auth(other))).json()["data"]["campaigns"]}
            # 남이 건드린 뒤에도 그대로 — 주인은 읽고 지울 수 있다
            d = (await c.get(f"{API}/{cid}", headers=auth(u))).json()["data"]
            assert d["project"] is None and d["campaign_id"] == cid
            assert (await c.get(f"{API}/NOPE", headers=auth(u))).status_code == 404
            # /campaigns/compare 는 그대로 비교 라우트다 — 캠페인 하나 라우트가 「compare」 를 id 로 받지 않는다
            r = await c.get(f"{API}/compare", headers=auth(u))
            assert r.status_code == 422 and "캠페인을 찾을 수 없습니다" not in r.text, r.text
    finally:
        await drop(u, other)


async def test_the_list_is_mine_newest_first_with_total_paging_and_filters(db):
    u, other = await make_user(db), await make_user(db)
    try:
        async with client() as c:
            made = [await _create(c, u, project="P-A" if i % 2 else "P-B") for i in range(5)]
            odd = await _create(c, u, name=f"Drop 50%_Odd {uuid.uuid4().hex[:6]}")
            await _create(c, other)
            newest_first = [odd["campaign_id"], *[m["campaign_id"] for m in reversed(made)]]
            r = await c.post(f"{API}/{made[0]['campaign_id']}/runs", headers=auth(u),
                             json={"runs": [{"run_key": "a"}, {"run_key": "b"}, {"run_key": "c"}]})
            assert r.status_code == 200, r.text

            seen, total = [], None
            for off in (0, 2, 4, 6):
                d = (await c.get(API, params={"limit": 2, "offset": off}, headers=auth(u))).json()["data"]
                total = d["total"]
                assert d["limit"] == 2 and d["offset"] == off and len(d["campaigns"]) == min(2, max(0, 6 - off)), d
                seen += [x["campaign_id"] for x in d["campaigns"]]
            assert total == 6 and seen == newest_first, (total, seen)
            runs = {x["campaign_id"]: (x["runs_listed"], x["runs_reported"])
                    for x in (await c.get(API, params={"limit": 200}, headers=auth(u))).json()["data"]["campaigns"]}
            assert runs[made[0]["campaign_id"]] == (3, 0) and runs[made[1]["campaign_id"]] == (0, 0), runs
            # 과제 · 이름 일부(대소문자 무시 · % 와 _ 는 글자 그대로)
            d = (await c.get(API, params={"project": "P-A"}, headers=auth(u))).json()["data"]
            assert d["total"] == 2 and {x["campaign_id"] for x in d["campaigns"]} == {made[1]["campaign_id"], made[3]["campaign_id"]}
            for q, want in (("drop 50", [odd["campaign_id"]]), ("%_", [odd["campaign_id"]]), ("_odd", [odd["campaign_id"]]),
                            ("crud-", [m["campaign_id"] for m in reversed(made)]), ("없는 이름", [])):
                d = (await c.get(API, params={"q": q}, headers=auth(u))).json()["data"]
                assert [x["campaign_id"] for x in d["campaigns"]] == want and d["total"] == len(want), (q, d)
            for params in ({"limit": 0}, {"limit": 201}, {"offset": -1}):
                assert (await c.get(API, params=params, headers=auth(u))).status_code == 422, params
    finally:
        await drop(u, other)


async def test_get_one_has_the_create_fields_and_the_run_counts(db):
    u = await make_user(db)
    try:
        async with client() as c:
            made = await _create(c, u, project="P1", dev_rev="dv1", thickness_axis="x", impactor={"mass_g": 32.5},
                                 health_thresholds={"energy_ratio_max": 1.2}, required_extractions=[{"field": "stress"}])
            cid = made["campaign_id"]
            await c.post(f"{API}/{cid}/runs", headers=auth(u), json={"runs": [{"run_key": "a"}, {"run_key": "b"}]})
            d = (await c.get(f"{API}/{cid}", headers=auth(u))).json()["data"]
            for k in ("name", "project", "dev_rev", "thickness_axis", "impactor", "health_thresholds", "required_extractions"):
                assert d[k] == made[k], k
            assert d["thickness_axis"] == "X" and d["environment"] == settings.environment
            assert d["counts"] == {"listed": 2, "pending": 2, "received": 0, "skipped": 0, "rejected": 0, "with_report": 0}, d
    finally:
        await drop(u)


async def test_patch_changes_only_what_is_sent_and_null_clears(db):
    u = await make_user(db)
    try:
        async with client() as c:
            made = await _create(c, u, project="P1", dev_rev="dv1", drop_height_mm=1000, impactor={"mass_g": 32.5},
                                 health_thresholds={"energy_ratio_max": 1.2})
            cid, other_name = made["campaign_id"], (await _create(c, u))["name"]
            new = _name("new-")
            r = await c.patch(f"{API}/{cid}", headers=auth(u), json={
                "name": f"  {new} ", "dev_rev": "pv2", "thickness_axis": "y", "drop_height_mm": None,
                "impactor": {"height_mm": 200}, "analysis_method": "drop"})
            assert r.status_code == 200, r.text
            d = r.json()["data"]
            assert d["name"] == new and d["dev_rev"] == "pv2" and d["thickness_axis"] == "Y" and d["drop_height_mm"] is None
            assert d["impactor"] == {"mass_g": None, "height_mm": 200.0, "ke_mj": None}, "충격자는 통째로 바뀐다(만들기와 같은 꼴)"
            assert d["project"] == "P1" and d["health_thresholds"] == made["health_thresholds"], "안 준 칸 · 설정은 그대로"
            assert d["changed"] == ["name", "dev_rev", "analysis_method", "drop_height_mm", "thickness_axis", "impactor"], d["changed"]
            async with SessionLocal() as s:
                row = await s.get(Campaign, cid)
                assert row.name == new and row.drop_height_mm is None and row.thickness_axis == "Y"
            # 같은 값이면 바뀐 칸이 없다 · 빈 몸 · 설정 칸 · 이름 null 은 거절
            assert (await c.patch(f"{API}/{cid}", headers=auth(u), json={"dev_rev": "pv2"})).json()["data"]["changed"] == []
            for body in ({}, {"health_thresholds": {"energy_ratio_max": 1.5}}, {"required_extractions": []}, {"name": None}):
                assert (await c.patch(f"{API}/{cid}", headers=auth(u), json=body)).status_code == 422, body
            # 내 다른 캠페인과 같은 이름 — 409 와 그 id, 아무것도 안 바뀐다
            other_id = next(x["campaign_id"] for x in (await c.get(API, headers=auth(u))).json()["data"]["campaigns"]
                            if x["name"] == other_name)
            r = await c.patch(f"{API}/{cid}", headers=auth(u), json={"name": other_name, "project": "P9"})
            assert r.status_code == 409 and r.json()["data"] == {"campaign_id": other_id} and other_id in r.json()["message"], r.text
            d = (await c.get(f"{API}/{cid}", headers=auth(u))).json()["data"]
            assert d["name"] == new and d["project"] == "P1"
    finally:
        await drop(u)


@pytest.mark.parametrize("bad", BAD, ids=[next(iter(b)) + f"-{i}" for i, b in enumerate(BAD)])
async def test_patch_refuses_what_create_refuses(db, bad):
    u = await make_user(db)
    try:
        async with client() as c:
            cid = (await _create(c, u))["campaign_id"]
            made = await c.post(API, headers=auth(u), json={"name": _name(), **bad})
            patched = await c.patch(f"{API}/{cid}", headers=auth(u), json=bad)
            assert made.status_code == 422 and patched.status_code == 422, (made.text, patched.text)
            assert made.json()["message"] == patched.json()["message"], "같은 까닭 글이어야 한다(만들기와 같은 검사)"
            d = (await c.get(f"{API}/{cid}", headers=auth(u))).json()["data"]
            assert d["project"] is None and d["drop_height_mm"] is None and d["dev_rev"] is None
    finally:
        await drop(u)


async def test_delete_takes_the_campaign_rows_and_leaves_reports_and_bundles(db):
    u = await make_user(db)
    try:
        async with client() as c:
            cid = (await _create(c, u))["campaign_id"]
            r = await c.post(f"{API}/{cid}/runs", headers=auth(u), json={"runs": [{"run_key": "a"}, {"run_key": "b"}]})
            assert r.status_code == 200, r.text
            r = await c.patch(f"{API}/{cid}/settings", headers=auth(u), json={"part_groups": GROUPS, "criteria": CRITERIA, "sites": SITES})
            assert r.status_code == 200, r.text
            # 런 a 가 리포트를 가졌고, 묶음 판 하나가 이 캠페인을 담았다
            sid, rid, bid = ulid.new().str, ulid.new().str, ulid.new().str
            async with SessionLocal() as s:
                s.add(Session(id=sid, user_id=u.id, name="crud", storage_path=storage.session_rel_dir(u.id, sid)))
                await s.flush()
                s.add(ImpactReport(id=rid, session_id=sid, user_id=u.id, kind="sphere"))
                await s.flush()
                await s.execute(update(CampaignRun).where(CampaignRun.campaign_id == cid, CampaignRun.run_key == "a").values(
                    report_id=rid, ingest_state="received", ingested_at=datetime.now(timezone.utc)))
                s.add(ReportBundle(bundle_id=bid, version=1, created_by=u.id, campaign_ids=[cid], spec={}, as_of=datetime.now(timezone.utc),
                                   basis={}, tables=[], figures=[], sources={}, citation={}))
                await s.commit()
                site_rows = list((await s.execute(select(CampaignSite.id).where(CampaignSite.campaign_id == cid))).scalars())
            assert len(site_rows) == 1

            r = await c.delete(f"{API}/{cid}", headers=auth(u))
            assert r.status_code == 200, r.text
            d = r.json()["data"]
            assert d["removed"] == {"runs": 2, "part_groups": 1, "criteria": 1, "sites": 1, "site_metrics": 2}, d
            assert d["kept"] == {"reports": 1, "bundles": 1} and d["campaign_id"] == cid, d
            async with SessionLocal() as s:
                async def n(model, *where) -> int:
                    return (await s.execute(select(func.count()).select_from(model).where(*where))).scalar_one()
                assert await n(Campaign, Campaign.id == cid) == 0
                for model in (CampaignRun, CampaignPartGroup, CriteriaBinding, CampaignSite):
                    assert await n(model, model.campaign_id == cid) == 0, model.__tablename__
                assert await n(CampaignSiteMetric, CampaignSiteMetric.site_row_id.in_(site_rows)) == 0
                assert await n(ImpactReport, ImpactReport.id == rid) == 1, "리포트가 캠페인과 함께 지워졌다"
                assert await n(Session, Session.id == sid) == 1
                assert await n(ReportBundle, ReportBundle.bundle_id == bid) == 1
            # 두 번째 지우기 · 읽기 · 고치기는 404, 리포트는 캠페인 밖 리포트로 읽힌다
            for call in (c.delete(f"{API}/{cid}", headers=auth(u)), c.get(f"{API}/{cid}", headers=auth(u)),
                         c.patch(f"{API}/{cid}", json={"project": "x"}, headers=auth(u))):
                assert (await call).status_code == 404
            r = await c.get(f"/api/v1/reports/{rid}/health", headers=auth(u))
            assert r.status_code == 200 and r.json()["data"]["campaign"] is None, r.text
    finally:
        await drop(u)


# ── 지우기와 겹친 쓰기 — 읽은 뒤 다른 요청이 지웠으면 404(FK 위반 · StaleDataError 로 500 이던 것) ────────────────────────────
_WRITES = [
    ("patch", "", {"project": "x"}),
    ("delete", "", None),
    ("post", "/runs", {"runs": [{"run_key": "a"}]}),
    ("put", "/health-thresholds", {"hg_over_ie_max": 0.2}),
    ("put", "/required-extractions", {"required_extractions": [{"field": "von_mises"}]}),
    ("put", "/part-groups", {"groups": GROUPS}),
    ("put", "/criteria", {"criteria": [{"part_id": 1, "metric_axis": "von_mises", "criterion_value": 100, "unit": "MPa"}]}),
    ("put", "/sites", {"sites": SITES}),
    ("put", "/pair-rule", {"metrics": [{"metric": "MET-STRESS", "max_diff_pct": 3}]}),
    ("put", "/frame-offset", {"dx": 1, "dy": 2, "dz": 3}),
    ("patch", "/settings", {"part_groups": GROUPS, "criteria": CRITERIA, "sites": SITES, "health_thresholds": {"hg_over_ie_max": 0.2}}),
]


@pytest.mark.parametrize("method,path,body", _WRITES, ids=[f"{m} {p or '/'}" for m, p, _ in _WRITES])
async def test_a_write_that_loses_the_race_to_a_delete_is_404(db, monkeypatch, method, path, body):
    """라우트가 캠페인을 읽은 바로 뒤에 다른 요청이 지우고 커밋한다(읽기를 감싸 그 사이에 지운다). 쓰기는 404 「캠페인이 지워졌습니다」 고
    아무것도 남기지 않는다 — 잠그지 않으면 자식 행은 FK 위반, 캠페인 칸 고치기는 StaleDataError 로 500 이었다(지우기 둘은 200 · 0건)."""
    from sqlalchemy import delete as sql_delete

    from app.modules.campaigns import services as camp_svc
    u = await make_user(db)
    try:
        async with client() as c:
            cid = (await _create(c, u))["campaign_id"]
            real = camp_svc.get_owned

            async def read_then_lose(dbx, uid, campaign_id):
                got = await real(dbx, uid, campaign_id)
                async with SessionLocal() as other:          # 다른 요청의 지우기 — 이 요청이 읽은 뒤 · 쓰기 전에 커밋한다
                    await other.execute(sql_delete(Campaign).where(Campaign.id == campaign_id))
                    await other.commit()
                return got
            monkeypatch.setattr(camp_svc, "get_owned", read_then_lose)
            kw = {"json": body} if body is not None else {}
            r = await c.request(method.upper(), f"{API}/{cid}{path}", headers=auth(u), **kw)
            assert r.status_code == 404 and "캠페인이 지워졌습니다" in r.json()["message"], r.text
        async with SessionLocal() as s:
            for model in (Campaign, CampaignRun, CampaignPartGroup, CriteriaBinding, CampaignSite):
                col = model.id if model is Campaign else model.campaign_id
                assert (await s.execute(select(func.count()).select_from(model).where(col == cid))).scalar_one() == 0, model
    finally:
        await drop(u)
