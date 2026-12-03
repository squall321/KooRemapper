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
from app.models import Job, Recipe, RecipeVersion, Session
from app.shared import storage
from group_helpers import auth, client, drop, make_user

pytestmark = pytest.mark.asyncio(loop_scope="session")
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
