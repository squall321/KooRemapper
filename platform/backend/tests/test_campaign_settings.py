# 캠페인 설정 한 번에(PATCH /campaigns/{id}/settings · 사용자 결정 12-02) — 준 구역만 · 모두 검사한 뒤 한 커밋 · 하나라도 틀리거나 쓰다 실패하면 아무것도
"""계획 docs/01-plan/features/mcp-guide-1202.plan.md §2 A.

구역마다 PUT 을 차례로 부르면 중간에 실패할 때 앞의 것만 바뀐 채 남는다 — 한 번 바꾸기는 그러지 않는다. 검사 · 저장 꼴은 구역 PUT 과 같다.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest

from app.config import settings
from app.database import SessionLocal
from app.models import Campaign
from app.modules.campaigns import analysis as A
from group_helpers import auth, client, drop, make_user

pytestmark = pytest.mark.asyncio(loop_scope="session")

GROUPS = [{"group_key": "front", "part_ids": [2, 1, 1]}, {"group_key": "pcb", "part_ids": [3]}]
CRITERIA = [{"group_key": "front", "metric_axis": "von_mises", "criterion_value": 100, "unit": "MPa"}]
SITES = [{"site_id": "T01", "face": "TOP", "col": 1, "row": 1, "x_mm": 0, "y_mm": 0,
          "metrics": [{"part": "7", "metric": "board_strain_ue", "value": 660}]}]


@pytest.fixture(autouse=True)
def _no_ratelimit():
    prev = settings.ratelimit_enabled
    settings.ratelimit_enabled = False
    yield
    settings.ratelimit_enabled = prev


async def _state(cid: str) -> dict:
    async with SessionLocal() as db:
        c = await db.get(Campaign, cid)
        return {"thr": c.health_thresholds, "req": c.required_extractions, "pair": c.pair_rule, "off": c.frame_offset,
                "groups": await A.part_groups(db, cid), "crit": await A.criteria(db, cid), "sites": await A.sites(db, cid)}


async def _campaign(c, u) -> str:
    r = await c.post("/api/v1/campaigns", json={"name": "settings-patch"}, headers=auth(u))
    assert r.status_code == 201, r.text
    return r.json()["data"]["campaign_id"]


async def test_given_sections_change_together_and_the_rest_stay(db):
    u = await make_user(db)
    try:
        async with client() as c:
            cid = await _campaign(c, u)
            assert (await c.put(f"/api/v1/campaigns/{cid}/frame-offset", json={"dx": 1, "dy": 2, "dz": 3}, headers=auth(u))).status_code == 200
            r = await c.patch(f"/api/v1/campaigns/{cid}/settings", headers=auth(u), json={
                "health_thresholds": {"hg_over_ie_max": 0.15}, "part_groups": GROUPS, "criteria": CRITERIA, "sites": SITES,
                "required_extractions": [{"field": "von_mises"}],
                "pair_rule": {"metrics": [{"metric": "MET-STRESS", "max_diff_pct": 3}], "max_failed_pairs": 0}})
            assert r.status_code == 200, r.text
            d = r.json()["data"]
            assert d["changed"] == ["health_thresholds", "required_extractions", "part_groups", "criteria", "sites", "pair_rule"]
            st = await _state(cid)
            assert st["thr"] == {"hg_over_ie_max": 0.15} and st["req"] and st["pair"]["metrics"][0]["metric"] == "peak_stress"
            assert [g["part_ids"] for g in st["groups"]] == [[1, 2], [3]], "저장 꼴은 구역 PUT 과 같다(정렬 · 겹침 없이)"
            assert st["crit"][0]["unit"] == "MPa" and [s["site_id"] for s in st["sites"]] == ["T01"]
            assert st["off"]["dx"] == 1, "주지 않은 구역은 그대로"
            # 빈 목록이면 지운다(구역 PUT 과 같은 뜻) · null 은 그대로
            r = await c.patch(f"/api/v1/campaigns/{cid}/settings", headers=auth(u), json={"sites": [], "criteria": None})
            assert r.status_code == 200 and r.json()["data"]["changed"] == ["sites"], r.text
            st = await _state(cid)
            assert st["sites"] == [] and len(st["crit"]) == 1
    finally:
        await drop(u)


async def test_a_bad_section_or_a_failed_write_changes_nothing(db, monkeypatch):
    u, other = await make_user(db), await make_user(db)
    try:
        async with client() as c:
            cid = await _campaign(c, u)
            before = await _state(cid)
            # 뒤 구역이 검사에서 틀리면(같은 site_id 둘) — 앞 구역도 안 바뀐다
            r = await c.patch(f"/api/v1/campaigns/{cid}/settings", headers=auth(u), json={
                "health_thresholds": {"hg_over_ie_max": 0.2}, "part_groups": GROUPS,
                "sites": [{"site_id": "A"}, {"site_id": "A"}]})
            assert r.status_code == 422 and "site_id" in r.json()["message"], r.text
            assert await _state(cid) == before
            # 쓰다 실패하면(앞 구역은 이미 flush 됨) — 되돌려서 아무것도 안 바뀐다
            async def boom(*a, **k):
                raise RuntimeError("자리 쓰기 실패(시험)")
            monkeypatch.setattr(A, "set_sites", boom)
            r = await c.patch(f"/api/v1/campaigns/{cid}/settings", headers=auth(u), json={
                "health_thresholds": {"hg_over_ie_max": 0.2}, "part_groups": GROUPS, "criteria": CRITERIA, "sites": SITES})
            assert r.status_code == 500, r.text
            assert await _state(cid) == before, "쓰다 실패했는데 앞 구역이 바뀐 채 남았다"
            monkeypatch.undo()
            # 빈 몸 · 모르는 칸 · 남의 캠페인
            assert (await c.patch(f"/api/v1/campaigns/{cid}/settings", headers=auth(u), json={})).status_code == 422
            assert (await c.patch(f"/api/v1/campaigns/{cid}/settings", headers=auth(u), json={"site": []})).status_code == 422
            assert (await c.patch(f"/api/v1/campaigns/{cid}/settings", headers=auth(other),
                                  json={"sites": []})).status_code == 404
    finally:
        await drop(u, other)


async def test_get_settings_reads_every_section_in_the_patch_shape(db):
    """GET /campaigns/{id}/settings — 일곱 구역의 지금 값이 PATCH 가 받는 꼴이라 그대로 돌려보내면 아무것도 바뀌지 않는다(콘솔 설정 폼)."""
    u, other = await make_user(db), await make_user(db)
    try:
        async with client() as c:
            cid = await _campaign(c, u)
            r = await c.get(f"/api/v1/campaigns/{cid}/settings", headers=auth(u))
            assert r.status_code == 200, r.text
            d = r.json()["data"]
            assert d["sections"] == ["health_thresholds", "required_extractions", "part_groups", "criteria", "sites", "pair_rule",
                                     "frame_offset"]
            assert d["health_thresholds"]["changed"] == [] and d["required_extractions"] is None
            assert d["part_groups"] == d["criteria"] == d["sites"] == [] and d["pair_rule"] is None and d["frame_offset"] is None
            body = {"health_thresholds": {"hg_over_ie_max": 0.15}, "part_groups": GROUPS, "criteria": CRITERIA, "sites": SITES,
                    "required_extractions": [{"field": "von_mises", "parts": [3, 1]}],
                    "pair_rule": {"metrics": [{"metric": "MET-STRESS", "max_diff_pct": 3}], "max_failed_pairs": 0},
                    "frame_offset": {"dx": 1.5, "dy": -2, "dz": 0, "source": "덱 원점 메모"}}
            assert (await c.patch(f"/api/v1/campaigns/{cid}/settings", headers=auth(u), json=body)).status_code == 200
            d = (await c.get(f"/api/v1/campaigns/{cid}/settings", headers=auth(u))).json()["data"]
            assert d["health_thresholds"]["values"]["hg_over_ie_max"] == 0.15 and d["health_thresholds"]["changed"] == ["hg_over_ie_max"]
            assert d["required_extractions"] == [{"field": "von_mises", "parts": [1, 3], "states": "all"}]
            assert [g["part_ids"] for g in d["part_groups"]] == [[1, 2], [3]] and d["criteria"][0]["metric_axis"] == "von_mises"
            assert d["sites"][0]["site_id"] == "T01" and d["sites"][0]["metrics"][0]["value"] == 660
            assert d["pair_rule"]["metrics"][0]["metric"] == "peak_stress" and d["frame_offset"]["source"] == "덱 원점 메모"
            # 읽은 그대로 돌려보내면 — 받고(검사 통과) · 저장 값이 그대로다
            before = await _state(cid)
            again = {k: d[k] for k in d["sections"] if d[k] is not None}
            again["health_thresholds"] = d["health_thresholds"]["values"]
            r = await c.patch(f"/api/v1/campaigns/{cid}/settings", headers=auth(u), json=again)
            assert r.status_code == 200, r.text
            assert await _state(cid) == before
            # 남의 캠페인 · 없는 캠페인은 404
            assert (await c.get(f"/api/v1/campaigns/{cid}/settings", headers=auth(other))).status_code == 404
            assert (await c.get("/api/v1/campaigns/01NOPE000000000000000000/settings", headers=auth(u))).status_code == 404
    finally:
        await drop(u, other)
