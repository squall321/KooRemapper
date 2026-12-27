# 억지끼움 REST — 세션에 올린 부품 정보 · 설치 정보를 검사하고 pressmap 설정을 파일로 남기는 길의 시험
from __future__ import annotations

import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest
import yaml

import pressfit_samples as S
from group_helpers import auth, client, drop, make_user

pytestmark = pytest.mark.asyncio(loop_scope="session")

DECK = b"*KEYWORD\n*NODE\n       1             0.0             0.0             0.0\n*END\n"
FOAM = S.hand("FOAM", (0.30, {"curve_file": "foam.csv"}))
TAPE = S.hand("TAPE", (0.05, {"modulus_MPa": 1.0}))
STACK = S.hand("STACK", (0.05, {"modulus_MPa": 1.0}), (0.30, {"curve": [[0, 0], [0.5, 0.25]]}), (0.05, {"modulus_MPa": 1.0}))


async def session(c, user, files) -> tuple[str, dict[str, int]]:
    sid = (await c.post("/api/v1/sessions", json={"name": "억지끼움 시험"}, headers=auth(user))).json()["data"]["id"]
    r = await c.post(f"/api/v1/sessions/{sid}/files", files=[("files", (name, raw)) for name, raw in files.items()], headers=auth(user))
    assert r.status_code in (200, 201), r.text
    return sid, {f["filename"]: f["id"] for f in r.json()["data"]}


async def listed(c, user, sid) -> list[tuple[str, str]]:
    got = (await c.get(f"/api/v1/sessions/{sid}", headers=auth(user))).json()["data"]["files"]
    return [(f["filename"], f["kind"]) for f in got]


def rows(**change) -> list[dict]:
    got = {"below": {"path": "/판/프레임", "pids": [10]}, "low": {"path": "/판/테이프 아래", "pids": [20], "files": ["tape.json"]}, "foam": {"path": "/판/폼", "pids": [30], "files": ["foam.json"], "method": "refgeom"},
           "high": {"path": "/판/테이프 위", "pids": [40], "files": ["tape.json"]}, "above": {"path": "/판/유리", "pids": [50]}} | change
    return [r for r in got.values() if r]


FILES = {"set.k": DECK, "cad.zip": S.zipped(S.install()), "tape.json": S.raw(TAPE), "foam.json": S.raw(FOAM), "foam.csv": S.curve_csv((0, 0), (0.5, 0.25)), "stack.json": S.raw(STACK),
         "board.zip": S.zipped({k: S.raw(v) for k, v in S.board().items()})}


async def test_check_reads_parts_and_bundles_and_writes_nothing(db):
    me, other = await make_user(db), await make_user(db)
    try:
        async with client() as c:
            sid, ids = await session(c, me, FILES)
            before = await listed(c, me, sid)
            url = f"/api/v1/sessions/{sid}/pressfit/check"

            async def check(*files, **more):
                return await c.post(url, json={"files": list(files), **more}, headers=auth(me))
            got = (await check("foam.json")).json()["data"]
            assert got["ok"] and got["press_ready"] and got["laws"] == [{"layer": 1, "kind": "curve", "points": 2, "strain_max": 0.5, "pressure_max_MPa": 0.25}]
            r = (await check(ids["board.zip"])).json()
            assert not r["data"]["ok"] and r["data"]["app"] == "PCBForge" and "thickness_basis" in r["message"]
            got = (await check("board.zip", extra={"thickness_basis": "installed"})).json()["data"]
            assert got["ok"] and got["view"]["layers"][0]["name"] == "아랫면 잉크"
            got = (await check("cad.zip")).json()["data"]
            assert got["kind"] == "setinstall" and got["seats"][0]["height_mm"]["p50"] == 0.3
            assert (await check("없음.json")).status_code == 404
            assert (await check("cad.zip", extra={"thickness_basis": "free"})).status_code == 422
            assert (await check("foam.json", 모름=1)).status_code == 422
            assert await listed(c, me, sid) == before                                  # 읽기만 한다(MCP 의 읽기 표지와 같다)
            assert (await c.post(url, json={"files": ["foam.json"]}, headers=auth(other))).status_code == 404
    finally:
        await drop(me, other)


async def test_config_is_kept_in_the_session(db):
    me, other = await make_user(db), await make_user(db)
    try:
        async with client() as c:
            sid, _ = await session(c, me, FILES)
            before = await listed(c, me, sid)
            url, base = f"/api/v1/sessions/{sid}/pressfit/config", {"setinstall": "cad.zip", "model": "set.k", "parts": rows()}
            r = (await c.post(url, json=base, headers=auth(me))).json()                 # 두께 기준을 아무도 적지 않았다
            assert r["data"]["ready"] is False and [n["field"] for n in r["data"]["needs"]] == ["drawn"] and "만들지 않았습니다" in r["message"]
            assert r["data"]["files"] == [] and await listed(c, me, sid) == before

            got = (await c.post(url, json={**base, "drawn": "free"}, headers=auth(me))).json()["data"]
            assert got["ready"] and [f["filename"] for f in got["files"]] == ["pressmap.yaml"]
            assert got["config"]["layers"][1] == {"pid": 30, "part_uid": "FOAM", "law": {"curve": "foam.csv"}, "method": "refgeom"}      # 올린 곡선을 그대로 가리킨다
            assert got["preview"][0]["pressure_MPa"]["p50"] == pytest.approx(1 / 7, abs=1e-6)
            assert await listed(c, me, sid) == [*before, ("pressmap.yaml", "generated")]
            text = (await c.get(f"/api/v1/sessions/{sid}/files/{got['files'][0]['id']}/download", headers=auth(me))).text
            assert text == got["yaml"] and yaml.safe_load(text) == got["config"]

            again = (await c.post(url, json={**base, "drawn": "free"}, headers=auth(me))).json()["data"]
            assert again["files"] == got["files"] and len(await listed(c, me, sid)) == len(before) + 1       # 같은 내용이면 새 파일이 없다
            assert (await c.post(url, json=base, headers=auth(other))).status_code == 404
            assert (await c.post(url, json={**base, "model": "foam.json"}, headers=auth(me))).status_code == 422
            assert (await c.post(url, json={**base, "output": "../x.k"}, headers=auth(me))).status_code == 422
    finally:
        await drop(me, other)


async def test_a_stacked_part_gets_its_curve_file(db):
    """테이프 - 폼 - 테이프가 한 파트면 합친 곡선을 만들어 두고, 이름이 겹쳐 바뀌면 설정이 바뀐 이름을 가리킨다."""
    me = await make_user(db)
    line = [("P1", -1.0, 0.0), ("P3", 0.0, 0.40), ("P5", 0.30, 1.0)]
    try:
        async with client() as c:
            sid, _ = await session(c, me, {**FILES, "one.zip": S.zipped(S.install(rows=line)), "press_curve_30.csv": S.curve_csv((0, 0), (0.1, 9))})
            body = {"setinstall": "one.zip", "model": "set.k", "drawn": "free", "parts": rows(low=None, high=None, foam={"path": "/판/폼", "pids": [30], "files": ["stack.json"]})}
            got = (await c.post(f"/api/v1/sessions/{sid}/pressfit/config", json=body, headers=auth(me))).json()["data"]
            assert [f["filename"] for f in got["files"]] == ["pressmap.yaml", "press_curve_30_1.csv"]
            assert got["config"]["layers"] == [{"pid": 30, "part_uid": "STACK", "law": {"curve": "press_curve_30_1.csv"}, "method": "stress"}] and "press_curve_30_1.csv" in got["yaml"]
            assert got["preview"][0]["pressure_MPa"]["p50"] == pytest.approx(1 / 7, abs=1e-6)
    finally:
        await drop(me)
