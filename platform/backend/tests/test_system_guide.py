# 길잡이 표 REST(GET /system/guide — 12-03 콘솔 UX U1) — MCP get_guide 와 같은 guide.json 하나를 읽고, 못 읽으면 빈 표 대신 503
"""계획 docs/01-plan/features/console-ux-1203.plan.md U1. 정본은 platform/mcp_server/guide.json 하나다 — 사본을 두지 않는다. API 인스턴스는
리포를 /workspace 로 붙여 같은 파일을 본다(infra/scripts/start.sh)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest

from group_helpers import auth, client, drop, make_user

pytestmark = pytest.mark.asyncio(loop_scope="session")
_GUIDE = Path(__file__).resolve().parents[2] / "mcp_server" / "guide.json"


async def test_guide_is_the_mcp_guide_json_without_comments(db):
    from app.modules.system import routes as sys_routes
    assert sys_routes._GUIDE_JSON.resolve() == _GUIDE.resolve(), "MCP 가 읽는 바로 그 파일이어야 한다(사본 금지)"
    u = await make_user(db)
    try:
        async with client() as c:
            assert (await c.get("/api/v1/system/guide")).status_code == 401
            r = await c.get("/api/v1/system/guide", headers=auth(u))
            assert r.status_code == 200, r.text
            want = {k: v for k, v in json.loads(_GUIDE.read_text(encoding="utf-8")).items() if not k.startswith("_")}
            got = r.json()["data"]
            assert got == want and "_comment" not in got
            assert [w["key"] for w in got["workflows"]] == [w["key"] for w in want["workflows"]]
            assert all(w["steps"] and w["title"] for w in got["workflows"])
    finally:
        await drop(u)


async def test_unreadable_guide_is_503_not_an_empty_table(db, monkeypatch, tmp_path):
    from app.modules.system import routes as sys_routes
    u = await make_user(db)
    try:
        async with client() as c:
            monkeypatch.setattr(sys_routes, "_GUIDE_JSON", tmp_path / "없음.json")
            r = await c.get("/api/v1/system/guide", headers=auth(u))
            assert r.status_code == 503 and "guide.json" in r.json()["message"], r.text
            bad = tmp_path / "bad.json"
            bad.write_text("{ 깨진", encoding="utf-8")
            monkeypatch.setattr(sys_routes, "_GUIDE_JSON", bad)
            r = await c.get("/api/v1/system/guide", headers=auth(u))
            assert r.status_code == 503 and r.json()["success"] is False
    finally:
        await drop(u)
