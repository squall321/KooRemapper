# Python 클라이언트(동기 · 비동기)가 쪽 객체로 바뀐 세션 목록 · 세션 잡 이력을 예전처럼 리스트로 돌려주고 쪽 넘김 · 전체 수를 따로 주는지(B2 · 검토 2차)
"""GET /sessions · /sessions/{id}/jobs 는 {items, total, truncated, limit, offset} 이다(B2). 클라이언트의 list_sessions · list_session_jobs 는
예전처럼 리스트를 돌려준다(쓰는 쪽 코드가 깨지지 않게) — limit · offset 을 넘기고, 전체 수 · 잘림은 *_page 가 준다. 맨 목록을 내던 옛 서버도
그대로 받는다. 망 없이 MockTransport 로 잰다(DB 없음)."""
import asyncio
import importlib.util
import sys
from pathlib import Path

sys.dont_write_bytecode = True

import httpx

_CLIENT = Path(__file__).resolve().parents[2] / "clients" / "python" / "kooremapper" / "__init__.py"
_spec = importlib.util.spec_from_file_location("kooremapper_client_pages", _CLIENT)
kr_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(kr_mod)


def _server(old: bool = False):
    """세션 셋 · 잡 셋을 쪽으로 내는 가짜 서버 — 받은 질의를 들고 있다. old 면 예전처럼 맨 목록."""
    asked: list[tuple[str, dict]] = []
    rows = {"/api/v1/sessions": [{"id": f"S{i}", "name": f"s{i}"} for i in range(3)],
            "/api/v1/sessions/S0/jobs": [{"id": f"J{i}", "status": "succeeded"} for i in range(3)]}

    def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        asked.append((request.url.path, params))
        every = rows[request.url.path]
        if old:
            return httpx.Response(200, json={"success": True, "data": every})
        limit, offset = int(params.get("limit", 200)), int(params.get("offset", 0))
        page = every[offset:offset + limit]
        return httpx.Response(200, json={"success": True, "data": {"items": page, "total": len(every),
                                                                   "truncated": offset + len(page) < len(every),
                                                                   "limit": limit, "offset": offset}})
    return handler, asked


def _sync(handler):
    c = kr_mod.KooRemapper("http://t", token="kr_x")
    c._c = httpx.Client(base_url="http://t/api/v1", transport=httpx.MockTransport(handler))
    return c


def test_sync_lists_stay_lists_and_page_through_with_totals():
    handler, asked = _server()
    c = _sync(handler)
    got = c.list_sessions()
    assert [s.id for s in got] == ["S0", "S1", "S2"], "리스트가 아니다 — 예전 꼴이 깨졌다"
    assert asked[-1] == ("/api/v1/sessions", {}), "주지 않은 쪽 칸을 실었다"
    assert [s.id for s in c.list_sessions(limit=2, offset=1)] == ["S1", "S2"]
    assert asked[-1][1] == {"limit": "2", "offset": "1"}
    page = c.list_sessions_page(limit=2)
    assert ([s.id for s in page.items], page.total, page.truncated, page.limit, page.offset) == (["S0", "S1"], 3, True, 2, 0)
    jobs = c.list_session_jobs("S0", limit=1, offset=2)
    assert [j.id for j in jobs] == ["J2"]
    jp = c.list_session_jobs_page("S0", limit=2)
    assert (jp.total, jp.truncated, [j.id for j in jp.items]) == (3, True, ["J0", "J1"])


def test_async_lists_stay_lists_and_page_through_with_totals():
    async def go():
        handler, asked = _server()
        c = kr_mod.AsyncKooRemapper("http://t", token="kr_x")
        c._c = httpx.AsyncClient(base_url="http://t/api/v1", transport=httpx.MockTransport(handler))
        try:
            assert [s.id for s in await c.list_sessions()] == ["S0", "S1", "S2"]
            page = await c.list_sessions_page(limit=1, offset=1)
            assert ([s.id for s in page.items], page.total, page.truncated) == (["S1"], 3, True)
            assert [j.id for j in await c.list_session_jobs("S0", offset=1)] == ["J1", "J2"]
            jp = await c.list_session_jobs_page("S0")
            assert (jp.total, jp.truncated) == (3, False)
            assert asked[-1] == ("/api/v1/sessions/S0/jobs", {})
        finally:
            await c._c.aclose()
    asyncio.run(go())


def test_an_old_server_that_sends_a_bare_list_still_works():
    handler, _ = _server(old=True)
    c = _sync(handler)
    assert [s.id for s in c.list_sessions()] == ["S0", "S1", "S2"]
    assert [j.id for j in c.list_session_jobs("S0")] == ["J0", "J1", "J2"]


def test_the_page_object_carries_the_five_fields_as_attributes():
    """*_page 는 서버의 쪽 객체 칸 다섯을 속성으로 그대로 준다(page.total · page.truncated …)."""
    handler, _ = _server()
    page = _sync(handler).list_sessions_page()
    assert sorted(vars(page)) == ["items", "limit", "offset", "total", "truncated"], sorted(vars(page))
