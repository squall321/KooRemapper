# 잘리는 목록이 정직하게 말한다(B2) — total(자르기 전 전체 수) · truncated(이 쪽 뒤에 더 있다) · offset 쪽 넘김이 겹치거나 빠지지 않는다
"""계획 docs/01-plan/features/finish-all-1203.plan.md B2 · 사용자 결정 「total · truncated + offset」.

세션 목록 · 세션 잡 이력 · 레시피 검색 · 해석 온톨로지 질의 · 하중경로 케이스 열쇠 · 시스템 상태의 후처리 판이 상한에서 조용히 잘렸다.
공유 시험 DB 라 남의 행이 섞일 수 있는 목록(세션 · 시스템 상태)은 이 시험의 행이 맨 앞에 오게 두거나 「적어도」 로 견준다.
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
from sqlalchemy import delete

from app.database import SessionLocal
from app.models import ImpactReport, Job, OntoObject, Recipe, RecipeVersion, Session
from app.shared import storage
from group_helpers import auth, client, drop, make_user

pytestmark = [pytest.mark.asyncio(loop_scope="session"), pytest.mark.usefixtures("db")]   # DB 가 없으면 건너뛴다
API = "/api/v1"
FAR = datetime(2099, 1, 1, tzinfo=timezone.utc)


async def _user():
    async with SessionLocal() as s:
        return await make_user(s, f"B2-{uuid.uuid4().hex[:8]}")


async def _pages(c, u, path: str, limit: int, **params) -> tuple[list[dict], list[dict]]:
    """offset 을 limit 씩 올려 끝까지 — (행, 쪽 머리[total · truncated · limit · offset])."""
    rows, heads, offset = [], [], 0
    for _ in range(100):
        r = await c.get(f"{API}{path}", params={"limit": limit, "offset": offset, **params}, headers=auth(u))
        assert r.status_code == 200, r.text
        d = r.json()["data"]
        rows += d["items"]
        heads.append({k: d[k] for k in ("total", "truncated", "limit", "offset")})
        if not d["truncated"]:
            return rows, heads
        offset += limit
    raise AssertionError("쪽이 끝나지 않는다")


async def test_sessions_say_total_and_truncated_and_offset_pages_cover_each_once():
    """내 세션 다섯을 맨 앞(먼 앞날의 수정 시각 · 같은 시각 둘)에 두고 둘씩 넘긴다 — 첫 쪽은 truncated, 다섯이 차례대로 한 번씩 온다.
    total 은 자르기 전 전체 수다(공유 DB 의 전사 공개 세션도 보이므로 「적어도 다섯」)."""
    u = await _user()
    try:
        sids = []
        async with SessionLocal() as s:
            for i in range(5):
                sid = ulid.new().str
                s.add(Session(id=sid, user_id=u.id, name=f"b2-{i}", storage_path=storage.session_rel_dir(u.id, sid),
                              visibility="private", updated_at=FAR.replace(second=min(i, 3))))
                sids.append(sid)
            await s.commit()
        want = sorted(sids, key=lambda x: (min(sids.index(x), 3), x), reverse=True)    # 수정 시각 내림 · 같으면 id 내림
        async with client() as c:
            first = (await c.get(f"{API}/sessions", params={"limit": 2}, headers=auth(u))).json()["data"]
            assert first["total"] >= 5 and first["truncated"] is True and len(first["items"]) == 2, first
            assert (first["limit"], first["offset"]) == (2, 0)
            rows, heads = await _pages(c, u, "/sessions", 2)
            ids = [r["id"] for r in rows]
            assert ids[:5] == want, (ids[:5], want)
            assert len(ids) == len(set(ids)) == heads[0]["total"], "쪽이 겹치거나 빠졌다"
            assert all(h["truncated"] for h in heads[:-1]) and heads[-1]["truncated"] is False, heads
    finally:
        await drop(u)


async def test_session_jobs_say_total_and_truncated_and_offset_pages_cover_each_once():
    u = await _user()
    try:
        sid = ulid.new().str
        same = datetime.now(timezone.utc)
        async with SessionLocal() as s:
            s.add(Session(id=sid, user_id=u.id, name="b2-jobs", storage_path=storage.session_rel_dir(u.id, sid)))
            await s.flush()
            jids = [ulid.new().str for _ in range(5)]
            for i, jid in enumerate(jids):     # 셋은 같은 시각 — 쪽 사이 차례는 id 로 갈린다
                s.add(Job(id=jid, session_id=sid, user_id=u.id, operation="info", args={}, status="succeeded",
                          created_at=same if i < 3 else same.replace(year=2000 + i)))
            await s.commit()
        async with client() as c:
            first = (await c.get(f"{API}/sessions/{sid}/jobs", params={"limit": 2}, headers=auth(u))).json()["data"]
            assert (first["total"], first["truncated"], len(first["items"])) == (5, True, 2), first
            rows, heads = await _pages(c, u, f"/sessions/{sid}/jobs", 2)
            ids = [r["id"] for r in rows]
            assert sorted(ids) == sorted(jids) and len(ids) == 5, ids
            assert [h["truncated"] for h in heads] == [True, True, False] and {h["total"] for h in heads} == {5}, heads
            whole = (await c.get(f"{API}/sessions/{sid}/jobs", params={"limit": 5}, headers=auth(u))).json()["data"]
            assert whole["truncated"] is False and [r["id"] for r in whole["items"]] == ids, "쪽으로 넘긴 차례가 한 번에 받은 것과 다르다"
    finally:
        await drop(u)


async def test_recipe_search_says_total_and_truncated_and_offset_pages_cover_each_once():
    """내 초안 다섯(이 시험만의 태그)을 둘씩 — 걸린 전체 수 · 이 쪽 뒤에 더 있음 · 쪽마다 한 번씩(이름 차례)."""
    u = await _user()
    tag = f"b2{uuid.uuid4().hex[:10]}"
    ids: list[int] = []
    try:
        async with SessionLocal() as s:
            for i in range(5):
                rc = Recipe(name=f"b2_{tag}_{i}", created_by=u.id)
                s.add(rc)
                await s.flush()
                s.add(RecipeVersion(recipe_id=rc.id, version=1, code="def run(r, p):\n    return {}\n", code_sha256="0" * 64,
                                    meta={"title": tag, "tags": [tag]}, status="draft", created_by=u.id))
                ids.append(rc.id)
            await s.commit()
        async with client() as c:
            first = (await c.get(f"{API}/recipes", params={"q": tag, "limit": 2}, headers=auth(u))).json()["data"]
            assert (first["total"], first["truncated"], len(first["items"])) == (5, True, 2), first
            rows, heads = await _pages(c, u, "/recipes", 2, q=tag)
            assert [r["name"] for r in rows] == [f"b2_{tag}_{i}" for i in range(5)], rows
            assert [h["truncated"] for h in heads] == [True, True, False] and {h["total"] for h in heads} == {5}, heads
            whole = (await c.get(f"{API}/recipes", params={"q": tag, "limit": 5}, headers=auth(u))).json()["data"]
            assert whole["truncated"] is False and whole["total"] == 5
    finally:
        async with SessionLocal() as s:
            await s.execute(delete(Recipe).where(Recipe.id.in_(ids)))
            await s.commit()
        await drop(u)


@pytest.mark.parametrize("path,type_slug,prop", [("/cae/parts", "cae_part", "min_safety_factor"),
                                                 ("/cae/load-paths", "cae_load_path", "impulse_max")])
async def test_cae_queries_say_the_real_total_and_page_with_offset(path, type_slug, prop):
    """해석 온톨로지 질의의 total 은 돌려준 수가 아니라 걸린 전체 수다 — 이 시험만의 과제로 거른 다섯을 둘씩 넘긴다(차례 그대로 한 번씩)."""
    u = await _user()
    project = f"B2-{uuid.uuid4().hex[:10]}"
    try:
        sid, rid = ulid.new().str, ulid.new().str
        async with SessionLocal() as s:
            s.add(Session(id=sid, user_id=u.id, name="b2-cae", storage_path=storage.session_rel_dir(u.id, sid)))
            await s.flush()
            s.add(ImpactReport(id=rid, session_id=sid, user_id=u.id, kind="sphere", project_name=project))
            await s.flush()
            for i in range(5):       # 파트는 안전율이 작은 것부터, 경로는 충격량이 큰 것부터 — 0 · 1 · 2 · 3 · 4 차례가 되게
                val = 0.5 + i * 0.1 if prop == "min_safety_factor" else 50.0 - i
                s.add(OntoObject(type_slug=type_slug, key=f"{rid}/{type_slug}/{i}", label=f"o{i}", report_id=rid,
                                 properties={"severity": "CRITICAL", prop: val}))
            await s.commit()
        async with client() as c:
            first = (await c.get(f"{API}{path}", params={"project": project, "limit": 2}, headers=auth(u))).json()["data"]
            assert (first["total"], first["truncated"], len(first["items"])) == (5, True, 2), first
            rows, heads = await _pages(c, u, path, 2, project=project)
            assert [r["label"] for r in rows] == [f"o{i}" for i in range(5)], [r["label"] for r in rows]
            assert [h["truncated"] for h in heads] == [True, True, False] and {h["total"] for h in heads} == {5}, heads
            whole = (await c.get(f"{API}{path}", params={"project": project, "limit": 5}, headers=auth(u))).json()["data"]
            assert (whole["total"], whole["truncated"]) == (5, False), "꼭 찬 쪽을 「더 있다」 로 말했다"
    finally:
        await drop(u)            # 세션 → 리포트 → 온톨로지 객체(report_id FK)가 함께 간다


async def test_energy_flow_case_keys_say_total_and_truncated_and_page_with_offset(monkeypatch):
    """물은 케이스에 하중경로 상세가 없을 때 싣는 「상세가 있는 케이스」 는 한 쪽 200 개 — 250 개면 첫 쪽이 truncated 이고 offset 200 이
    나머지 50 을 준다(겹침 · 빠짐 없이 이름 차례). 원본 리포트 읽기는 대역이다(라우트 → 서비스 → 파서 배선을 잰다)."""
    from app.modules.reports import services as rsvc
    flows = {f"Run_{i:03d}": {"nodes": [], "edges": []} for i in range(250)}

    async def fake_load(_db, _report, **_kw):
        return {"energy_flows": flows}, "sphere"
    monkeypatch.setattr(rsvc, "_load_detail_data", fake_load)
    u = await _user()
    try:
        sid, rid = ulid.new().str, ulid.new().str
        async with SessionLocal() as s:
            s.add(Session(id=sid, user_id=u.id, name="b2-energy", storage_path=storage.session_rel_dir(u.id, sid)))
            await s.flush()
            s.add(ImpactReport(id=rid, session_id=sid, user_id=u.id, kind="sphere"))
            await s.commit()
        async with client() as c:
            got, offset = [], 0
            for want_trunc in (True, False):
                r = await c.get(f"{API}/reports/{rid}/energy", params={"case_key": "Run_nope", "offset": offset}, headers=auth(u))
                assert r.status_code == 200, r.text
                d = r.json()["data"]
                assert d["energy_flow"] is None and d["available_case_keys_total"] == 250 == d["n_flows"], d.keys()
                assert d["available_case_keys_truncated"] is want_trunc, (offset, d["available_case_keys_truncated"])
                got += d["available_case_keys"]
                offset += 200
            assert got == sorted(flows), "쪽이 겹치거나 빠졌다"
            assert (await c.get(f"{API}/reports/{rid}/energy", params={"offset": -1}, headers=auth(u))).status_code == 422
    finally:
        await drop(u)


async def test_system_status_says_how_many_versions_and_images_it_cut():
    """후처리 판 · 관측 이미지는 최근 것부터 10줄만 싣는다 — 판 열둘 · post 이미지 열하나를 7-1 반입 꼴로 넣으면 전체 수가 그 이상이고
    잘림이 참이다(공유 DB 의 남의 행이 더해질 수 있어 「적어도」). 줄 자체는 10 이다."""
    u = await _user()
    tag = uuid.uuid4().hex[:10]
    try:
        sid = ulid.new().str
        async with SessionLocal() as s:
            s.add(Session(id=sid, user_id=u.id, name="b2-status", storage_path=storage.session_rel_dir(u.id, sid)))
            await s.flush()
            for i in range(12):
                obs = {"present": True, "sha256": f"{i:02d}" * 32, "version": f"b2{tag}-{i}", "node": "cn-b2"}
                s.add(ImpactReport(
                    id=ulid.new().str, session_id=sid, user_id=u.id, kind="sphere", external_job_key=f"stcx:b2{tag}{i}",
                    ontology={"producer": {"tool": f"b2.{tag}", "adapter": "sphere", "version": f"v{i}"}},
                    reservation={"manifest": {"images_observed": {"post": obs} if i < 11 else {}}}))
            await s.commit()
        async with client() as c:
            d = (await c.get(f"{API}/system/status", headers=auth(u))).json()["data"]
        assert d["postprocess_versions_total"] >= 12 and d["postprocess_versions_truncated"] is True, d
        assert len(d["postprocess_versions"]) == 10
        assert d["observed_images_total"]["post"] >= 11 and d["observed_images_truncated"] is True, d["observed_images_total"]
        assert len(d["observed_images"]["post"]) == 10
        assert set(d["observed_images_total"]) == set(d["observed_images"]) == {"post", "manifest_node_pre"}
    finally:
        await drop(u)


# ── offset 상한(검토 2차) — bigint 를 넘는 offset 이 SQL OFFSET 에 닿아 500 이던 것 ─────────────────────────────────
def test_every_paging_offset_has_the_same_upper_bound_on_both_surfaces():
    """REST 의 offset 질의 칸은 모두 0 ~ OFFSET_MAX 이고 MCP 의 offset 인자도 모두 같은 상한(LIST_OFFSET_MAX)이다 — 새 쪽 넘김 라우트 · 도구가
    상한 없이 생기면 여기서 걸린다."""
    import re

    from app.main import create_app
    from app.shared.responses import OFFSET_MAX
    spec = create_app().openapi()
    seen, loose = [], []
    for path, ops in spec["paths"].items():
        for method, op in ops.items():
            for prm in op.get("parameters") or []:
                if prm.get("name") == "offset" and prm.get("in") == "query":
                    seen.append(f"{method.upper()} {path}")
                    sch = prm.get("schema") or {}
                    if (sch.get("minimum"), sch.get("maximum")) != (0, OFFSET_MAX):
                        loose.append((f"{method.upper()} {path}", sch))
    assert len(seen) >= 19, seen
    assert not loose, f"offset 상한이 없거나 다르다: {loose}"
    src = (Path(__file__).resolve().parents[2] / "mcp_server" / "server.py").read_text(encoding="utf-8")
    assert re.search(r"^LIST_OFFSET_MAX = 1_000_000\b", src, re.M) and OFFSET_MAX == 1_000_000
    tools = re.findall(r"^    offset: Annotated\[int, Field\(([^)]*?)(?:, description|\))", src, re.M)
    assert len(tools) >= 15 and all("le=LIST_OFFSET_MAX" in t for t in tools), tools


async def test_an_offset_past_the_bound_is_refused_not_a_500(monkeypatch):
    """10^20 · 상한 + 1 은 422 로 거절하고, 상한 그대로는 빈 쪽이다(검토 2차 — 세션 잡 이력 · /cae/parts · /cae/load-paths 가 500)."""
    from app.config import settings
    from app.shared.responses import OFFSET_MAX
    monkeypatch.setattr(settings, "ratelimit_enabled", False)
    u = await _user()
    try:
        async with client() as c:
            sid = (await c.post(f"{API}/sessions", json={"name": "off"}, headers=auth(u))).json()["data"]["id"]
            for path in (f"/sessions/{sid}/jobs", "/cae/parts", "/cae/load-paths", "/sessions", "/recipes", "/campaigns"):
                for bad in (10 ** 20, OFFSET_MAX + 1):
                    r = await c.get(f"{API}{path}", params={"offset": bad}, headers=auth(u))
                    assert r.status_code == 422, (path, bad, r.status_code, r.text[:200])
                r = await c.get(f"{API}{path}", params={"offset": OFFSET_MAX}, headers=auth(u))
                assert r.status_code == 200, (path, r.status_code, r.text[:200])
    finally:
        await drop(u)
