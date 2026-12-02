# 두 과제 단면 그림(같은 그룹 보기 C1) — 다른 세션 · 다른 주인의 두 덱을 같은 그룹 사람이 한 평면으로 잘라 본다 · 안 보이는 덱은 404
"""계획 docs/01-plan/features/group-view-1202.plan.md §2 C1. 엔진은 `section` 그대로 — 잡 없이 API 가 그리고 캐시에 둔다."""
from __future__ import annotations

import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest

from group_helpers import auth, client, drop, make_user
from test_surface_mesh import _deck

pytestmark = pytest.mark.asyncio(loop_scope="session")


async def _one_deck(c, owner, name):
    s = (await c.post("/api/v1/sessions", json={"name": name}, headers=auth(owner))).json()["data"]
    up = await c.post(f"/api/v1/sessions/{s['id']}/files", files=[("files", (f"{name}.k", _deck())), ("files", ("n.txt", b"x\n"))],
                      headers=auth(owner))
    ids = {f["filename"]: f["id"] for f in up.json()["data"]}
    return {"session_id": s["id"], "file_id": ids[f"{name}.k"]}, {"session_id": s["id"], "file_id": ids["n.txt"]}


async def test_a_group_member_compares_two_decks_of_two_other_people_on_one_plane(db):
    a, b, c_, other = (await make_user(db, "G1"), await make_user(db, "G1"), await make_user(db, "G1"), await make_user(db, "G2"))
    try:
        async with client() as c:
            x, txt = await _one_deck(c, b, "taskA")
            y, _ = await _one_deck(c, c_, "taskB")
            body = {"a": x, "b": y, "axis": "z", "at": 0.5, "mode": "overlay"}
            r = await c.post("/api/v1/section-compare", json=body, headers=auth(a))
            assert r.status_code == 200, r.text
            d = r.json()["data"]
            assert d["svg"].lstrip().startswith(("<svg", "<?xml")) and d["cache"] == "miss", d["svg"][:80]
            assert d["summary"]["axis"] == "z" and abs(d["summary"]["at"] - 0.5) < 1e-6 and "compare" in d["summary"], d["summary"].keys()
            assert (d["a"]["filename"], d["b"]["filename"]) == ("taskA.k", "taskB.k")
            assert (await c.post("/api/v1/section-compare", json=body, headers=auth(a))).json()["data"]["cache"] == "hit"
            one = (await c.post("/api/v1/section-compare", json={"a": x}, headers=auth(a))).json()["data"]
            assert one["b"] is None and "compare" not in one["summary"] and one["summary"]["axis"] in ("x", "y", "z")
            # 안 보이는 덱 · 기하 없는 덱 · 틀린 인자
            assert (await c.post("/api/v1/section-compare", json=body, headers=auth(other))).status_code == 404
            assert (await c.post("/api/v1/section-compare", json={"a": txt}, headers=auth(a))).status_code == 422
            assert (await c.post("/api/v1/section-compare", json={**body, "axis": "w"}, headers=auth(a))).status_code == 422
            assert (await c.post("/api/v1/section-compare", json={**body, "width": 100}, headers=auth(a))).status_code == 422
            # 한쪽 주인이 닫으면 그 덱은 404
            await c.patch(f"/api/v1/sessions/{y['session_id']}", json={"visibility": "private"}, headers=auth(c_))
            assert (await c.post("/api/v1/section-compare", json=body, headers=auth(a))).status_code == 404
    finally:
        await drop(a, b, c_, other)
