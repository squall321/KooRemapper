# 세션 찾기(GET /sessions 의 q · scope — 12-03 콘솔 UX U1) — 자르기 전에 걸러 total 이 거른 뒤의 수이고, 200 개 너머도 찾는다
"""계획 docs/01-plan/features/console-ux-1203.plan.md U1. q 는 이름 · 설명 · 과제(task_key)에 든 글(대소문자 무시), scope 는 all · mine ·
shared. 가져갈 내 세션 고르기(scope=mine)와 두 번째 덱 고르기(q)가 쓴다."""
from __future__ import annotations

import sys
import uuid
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest

from group_helpers import auth, client, drop, make_user

pytestmark = pytest.mark.asyncio(loop_scope="session")


async def test_q_and_scope_filter_before_paging(db):
    tag = uuid.uuid4().hex[:10]
    dept = f"SS{tag}"
    a, b = await make_user(db, dept), await make_user(db, dept)
    try:
        async with client() as c:
            async def mk(u, name, desc=None):
                r = await c.post("/api/v1/sessions", json={"name": name, "description": desc}, headers=auth(u))
                assert r.status_code == 201, r.text
                return r.json()["data"]["id"]
            own1 = await mk(a, f"Bracket-{tag} 첫째")
            own2 = await mk(a, "커버", desc=f"bracket-{tag.upper()} 들어 있음")      # 설명에 · 대소문자 다르게
            await mk(a, "관계없는 세션")
            shared = await mk(b, f"공유 BRACKET-{tag}")                          # 같은 그룹 — a 에게 보인다

            def ids(r):
                assert r.status_code == 200, r.text
                return [x["id"] for x in r.json()["data"]["items"]], r.json()["data"]
            got, page = ids(await c.get("/api/v1/sessions", params={"q": f"bracket-{tag}"}, headers=auth(a)))
            assert set(got) == {own1, own2, shared} and page["total"] == 3
            got, page = ids(await c.get("/api/v1/sessions", params={"q": f"bracket-{tag}", "scope": "mine"}, headers=auth(a)))
            assert set(got) == {own1, own2} and page["total"] == 2
            got, page = ids(await c.get("/api/v1/sessions", params={"q": f"bracket-{tag}", "scope": "shared"}, headers=auth(a)))
            assert got == [shared] and page["items"][0]["mine"] is False
            got, page = ids(await c.get("/api/v1/sessions", params={"q": f"bracket-{tag}", "limit": 2}, headers=auth(a)))
            assert len(got) == 2 and page["total"] == 3 and page["truncated"] is True
            got2, page = ids(await c.get("/api/v1/sessions", params={"q": f"bracket-{tag}", "limit": 2, "offset": 2}, headers=auth(a)))
            assert len(got2) == 1 and not set(got) & set(got2) and page["truncated"] is False
            # mine 은 남의 공개 세션을 빼고 내 것은 모두(글 없이)
            got, page = ids(await c.get("/api/v1/sessions", params={"scope": "mine"}, headers=auth(a)))
            assert page["total"] == 3 and shared not in got
            got, _ = ids(await c.get("/api/v1/sessions", params={"q": "   "}, headers=auth(b)))     # 빈 글은 거르지 않는다
            assert shared in got
            assert (await c.get("/api/v1/sessions", params={"scope": "theirs"}, headers=auth(a))).status_code == 422
            # 칸마다 따로 본다 — 이름(커버)과 설명(bracket-…)에 걸친 글은 맞지 않는다
            got, page = ids(await c.get("/api/v1/sessions", params={"q": f"커버 bracket-{tag}"}, headers=auth(a)))
            assert own2 not in got and page["total"] == 0
    finally:
        await drop(a, b)
