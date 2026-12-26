# 리포트를 견준 결론 — 최댓값과 가운뎃값이 반대로 말할 때 · 같은 방향끼리의 셈 · 견주면 안 되는 까닭을 실제 셈으로 잰다
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
import ulid
from fastapi import HTTPException
from sqlalchemy import delete
from starlette.requests import Request

from app.models import ImpactCase, ImpactReport, Session, User
from app.modules.reports import routes
from app.reports.compare import change, compare
from app.shared import security, storage

PARTS = [{"part_id": 1, "name": "Front\\Metal"}, {"part_id": 2, "name": "PKG\\Motor"}, {"part_id": 3, "name": "PCB"}]
FACE = {"F1_Back": (0, 0), "F2_Front": (0, 180), "F3_Right": (0, -90), "F4_Left": (0, 90), "F5_Top": (90, 0), "F6_Bottom": (-90, 0)}
RING = {f"P{i:04d}": (20, -175 + 18 * i) for i in range(20)}      # 여섯 면과 겹치지 않는 스무 방향


def _rep(name, values, at=None, *, motor=100.0, kind="sphere", **kw):
    """{방향 이름: 파트 1 의 응력} 의 리포트 — 파트 2 는 motor, 파트 3 은 50."""
    at = {**FACE, **(at or {})}
    cases = [{"case_key": f"{name}-{n}", "identity": {"angle": {"name": n, "roll": at[n][0], "pitch": at[n][1]}},
              "parts_metrics": {"1": {"peak_stress": v}, "2": {"peak_stress": motor}, "3": {"peak_stress": 50.0}}} for n, v in values.items()]
    return {"id": name, "kind": kind, "drop_height": 1500.0, "parts": PARTS, "summary": {}, "sim_params": {}, "cases": cases, **kw}


def _texts(o):
    return {p["key"]: p["text"] for p in o["points"]}


def test_same_directions_are_compared_one_by_one():
    old = _rep("a", dict(zip(FACE, (300, 310, 290, 305, 1300, 320))))
    new = _rep("b", dict(zip(FACE, (200, 210, 190, 500, 650, 325))), motor=150.0)
    r = compare([old, new])
    o = r["others"][0]
    assert (r["base"], r["metric"], r["unit"], o["id"], o["same_set"], o["same_places"]) == ("a", "peak_stress", "MPa", "b", True, 6)
    assert o["headline"] == "최악 응력이 50% 낮습니다 — 1,300 → 650 MPa."
    t = _texts(o)
    assert t["same"] == "같은 방향 6개끼리 견주면 1개에서 높아지고 4개에서 낮아졌습니다(방향마다의 최댓값)."      # 왼쪽 305 → 500 하나만 높다 · 아래쪽 320 → 325 는 비슷하다
    assert t["parts"] == "견준 파트 3개 가운데 1개가 높아지고 1개가 낮아졌습니다. 가장 크게 높아진 파트는 PKG · Motor입니다(100 → 150 MPa). 가장 크게 낮아진 파트는 Front · Metal입니다(1,300 → 650 MPa)."
    assert t["worst"] == "가장 나쁜 파트는 두 리포트 모두 Front · Metal입니다." and t["where"] == "가장 나쁜 방향도 같습니다 — F5_Top(위쪽, 덱 -Y)." and "middle" not in t and o["caveats"] == []
    row = r["parts"][0]
    assert row["part_id"] == 1 and row["by"]["a"] == {"value": 1300.0, "mid": 307.5, "case_key": "a-F5_Top", "where": "F5_Top(위쪽, 덱 -Y)", "safety_factor": None} and row["by"]["b"]["value"] == 650.0


def test_worst_value_and_the_middle_can_disagree_when_the_directions_differ():
    """방향이 스물인 판의 최댓값 하나가 결론을 뒤집는다 — 최댓값은 낮아졌는데 가운뎃값은 높아졌다."""
    old = _rep("a", {n: (4900 if i == 3 else 300 + i) for i, n in enumerate(RING)}, RING)
    new = _rep("b", {n: 500 + i for i, n in enumerate(FACE)})
    o = compare([old, new])["others"][0]
    assert o["headline"] == "최악 응력은 90% 낮지만(4,900 → 505 MPa), 방향의 가운뎃값은 62% 높습니다(310 → 502 MPa)."
    assert _texts(o)["middle"] == "최댓값은 한 방향이 정하고, 가운뎃값은 전체의 경향입니다." and "same" not in _texts(o) and not o["same_set"]
    assert o["caveats"] == ["떨어뜨린 방향이 다릅니다(20개 · 6개, 같은 방향 0개) — 방향이 많을수록 최댓값은 커지기 쉽습니다."]
    # 같은 방향인데 하나만 튄 경우 — 최댓값은 낮아졌지만 나머지는 모두 높아졌다
    spike, rest = _rep("a", dict(zip(FACE, (1300, 300, 300, 300, 300, 300)))), _rep("b", dict(zip(FACE, (450, 450, 450, 450, 450, 450))))
    assert compare([spike, rest])["others"][0]["headline"] == "최악 응력은 65% 낮지만(1,300 → 450 MPa), 같은 방향끼리 견주면 가운뎃값이 50% 높습니다."
    # 경향이 최댓값의 차이를 받쳐 주지 않는 것도 말한다 — 한 방향만 낮아지고 나머지는 그대로
    calm = _rep("b", dict(zip(FACE, (650, 300, 300, 300, 300, 300))))
    assert compare([spike, calm])["others"][0]["headline"] == "최악 응력은 50% 낮지만(1,300 → 650 MPa), 같은 방향끼리 견주면 가운뎃값이 거의 같습니다."
    # 가운뎃값이 같은 쪽을 가리키면 따로 말한다
    lower = _rep("b", {n: 150 + i for i, n in enumerate(FACE)})
    o = compare([old, lower])["others"][0]
    assert o["headline"] == "최악 응력이 97% 낮습니다 — 4,900 → 155 MPa." and _texts(o)["middle"].startswith("방향의 가운뎃값은 51% 낮습니다 — 310 → 152 MPa. 최댓값은")


def test_a_report_with_few_directions_is_judged_at_the_directions_it_shares():
    """한 방향만 푼 리포트의 최댓값이 낮은 것은 설계 탓이 아니다 — 같은 방향의 값을 견주어 말한다."""
    old = _rep("a", dict(zip(FACE, (300, 310, 290, 305, 1300, 320))))
    o = compare([old, _rep("b", {"F1_Back": 296})])["others"][0]
    assert o["headline"] == "최악 응력은 77% 낮지만(1,300 → 296 MPa), 같은 방향 1개에서는 거의 같습니다(300 → 296 MPa)." and "same" not in _texts(o)
    assert o["caveats"] == ["떨어뜨린 방향이 다릅니다(6개 · 1개, 같은 방향 1개) — 방향이 많을수록 최댓값은 커지기 쉽습니다."]
    o = compare([old, _rep("b", {"F1_Back": 150})])["others"][0]
    assert o["headline"] == "최악 응력이 88% 낮습니다 — 1,300 → 150 MPa." and _texts(o)["same"] == "같은 방향은 하나이고, 거기서는 50% 낮습니다(300 → 150 MPa)."
    o = compare([old, _rep("b", {"F1_Back": 600, "F2_Front": 620, "F3_Right": 100})])["others"][0]
    assert o["headline"] == "최악 응력은 52% 낮지만(1,300 → 620 MPa), 같은 방향 3개에서는 2.0배입니다." and _texts(o)["same"] == "같은 방향 3개끼리 견주면 2개에서 높아지고 1개에서 낮아졌습니다(방향마다의 최댓값)."


def test_directions_are_matched_by_where_they_fall_not_by_name():
    """이름이 달라도 같은 쪽으로 떨어지면 짝이고, 이름이 같아도 다른 쪽이면 짝이 아니다. 하나는 한 번만 쓴다."""
    names = {f"Run{i}": v for i, v in enumerate(FACE.values())}
    a, b = _rep("a", {n: 100 for n in FACE}), _rep("b", {n: 100 for n in names}, names)
    assert compare([a, b])["others"][0]["same_places"] == 6
    turned = {"F1_Back": (0, 40), "F2_Front": (0, 140), "F3_Right": (0, -50), "F4_Left": (30, 90), "F5_Top": (50, 0), "F6_Bottom": (-50, 0)}
    assert compare([a, _rep("b", {n: 100 for n in FACE}, turned)])["others"][0]["same_places"] == 0
    twice = _rep("b", {n: 100 for n in ("F1_Back", "X1", "X2")}, {"X1": (0, 1), "X2": (1, 0)})
    assert compare([a, twice])["others"][0]["same_places"] == 1


def test_reasons_not_to_trust_the_comparison_are_said():
    a = _rep("a", {n: 100 for n in FACE})
    b = _rep("b", {n: 100 for n in FACE}, drop_height=1000.0, parts=[{"part_id": 1, "name": "FRONT\\metal"}, {"part_id": 2, "name": "Battery"}, {"part_id": 9, "name": "New"}])
    for c in b["cases"]:
        c["parts_metrics"]["9"] = c["parts_metrics"].pop("3")
    o = compare([a, b])["others"][0]
    assert o["headline"] == "최악 응력이 거의 같습니다 — 100 → 100 MPa." and _texts(o)["parts"] == "견준 파트 2개가 모두 비슷합니다(±10% 안)."
    assert o["caveats"] == ["낙하 높이가 다릅니다(1.50 m · 1.00 m) — 설계가 같아도 값이 달라집니다.",
                            "번호는 같은데 이름이 다른 파트가 1개입니다(예: 2번 PKG · Motor · Battery) — 번호로 맞췄으니 같은 부품인지 확인하십시오.",
                            "한쪽에만 있는 파트 2개는 견주지 않았습니다."]
    # 단위가 다르면 기준의 단위로 바꾼다
    si = _rep("b", {n: 2.0e8 for n in FACE}, motor=1.0e8, summary={"unit_system": {"id": "SI"}})
    r = compare([a, si])
    assert r["others"][0]["headline"] == "최악 응력이 2.0배입니다 — 100 → 200 MPa." and r["parts"][0]["by"]["b"]["value"] == pytest.approx(200.0)
    assert r["others"][0]["caveats"][-1] == "응력 단위가 다른 리포트입니다(MPa · Pa) — MPa로 바꿔 적었습니다."


def test_only_parts_in_both_reports_decide_the_conclusion():
    """가장 나쁘던 파트가 새 리포트에 없으면(부품을 갈아 번호가 바뀐 개정) 나머지가 다 높아졌는데도 최악값은 낮아져 보인다 — 다 있는 파트로만 견준다."""
    old = _rep("a", dict(zip(FACE, (900, 1046, 880, 905, 1000, 920))), motor=373.0)
    new = _rep("b", {n: 1 for n in FACE}, motor=522.0)
    for c in new["cases"]:
        c["parts_metrics"] = {"2": c["parts_metrics"]["2"], "3": {"peak_stress": 70.0}, "8": {"peak_stress": 300.0}}
    o = compare([old, new])["others"][0]
    assert o["headline"] == "두 리포트에 다 있는 파트로 보면 최악 응력이 40% 높습니다 — 373 → 522 MPa." and o["ratio"] == pytest.approx(522 / 373)
    assert _texts(o)["same"] == "같은 방향 6개끼리 견주면 6개에서 높아지고 0개에서 낮아졌습니다(방향마다의 최댓값)."
    assert _texts(o)["worst"] == "두 리포트에 다 있는 파트 가운데 가장 나쁜 파트는 두 리포트 모두 PKG · Motor입니다."
    assert o["caveats"] == ["한쪽에만 있는 파트 2개는 견주지 않았습니다. 그 가운데 가장 큰 값은 기준 리포트에만 있는 Front · Metal(1,046 MPa)입니다."]
    # 다 있는 파트가 하나도 없으면 견주지 않는다
    for c in new["cases"]:
        c["parts_metrics"] = {"8": {"peak_stress": 300.0}}
    o = compare([old, new])["others"][0]
    assert o["headline"] == "번호가 같은 파트가 하나도 없어 견주지 못했습니다." and o["ratio"] is None and o["points"] == [] and len(o["caveats"]) == 1


def test_two_single_drops_in_different_directions_are_not_a_design_change():
    o = compare([_rep("a", {"F1_Back": 522}), _rep("b", {"F5_Top": 664})])["others"][0]
    assert o["headline"] == "최악 응력이 27% 높습니다 — 522 → 664 MPa. 다만 두 리포트의 방향이 다릅니다."
    assert o["caveats"] == ["한 방향씩만 푼 리포트인데 그 방향이 다릅니다(F1_Back(뒷면, 덱 -Z) · F5_Top(위쪽, 덱 -Y)) — 설계가 같아도 값이 달라집니다."]
    same = compare([_rep("a", {"F1_Back": 522}), _rep("b", {"F1_Back": 664})])["others"][0]
    assert same["headline"] == "최악 응력이 27% 높습니다 — 522 → 664 MPa." and same["caveats"] == []


def test_impact_places_and_single_runs():
    def impact(name, rows):
        return {"id": name, "kind": "impact", "drop_height": None, "parts": PARTS, "summary": {}, "sim_params": {},
                "cases": [{"case_key": k, "identity": {"pos_id": k, "face": f, "pos_x": x, "pos_y": 0.0}, "parts_metrics": {"1": {"peak_g": g}}} for k, f, x, g in rows]}
    a = impact("a", [(f"P{i}", "F1", 10.0 * i, 100.0) for i in range(6)])
    b = impact("b", [(f"P{i}", "F1", 5.0 * i, 200.0) for i in range(12)])      # 이름은 겹쳐도 자리는 절반만 같다
    r = compare([a, b])
    o = r["others"][0]
    assert r["unit"] == "G" and o["same_places"] == 6 and not o["same_set"] and o["headline"] == "최악 가속도가 2.0배입니다 — 100 → 200 G."
    assert o["caveats"] == ["떨어뜨린 위치가 다릅니다(6개 · 12개, 같은 위치 6개) — 위치가 많을수록 최댓값은 커지기 쉽습니다."] and "위치의 가운뎃값은 2.0배입니다" in _texts(o)["middle"]
    one = lambda name, v: {"id": name, "kind": "deep", "drop_height": 1000.0, "parts": PARTS, "summary": {}, "sim_params": {}, "cases": [{"case_key": "single", "identity": {}, "parts_metrics": {"1": {"peak_stress": v, "safety_factor": 1.4}}}]}
    r = compare([one("a", 100.0), one("b", 130.0)])
    assert r["others"][0]["headline"] == "최악 응력이 30% 높습니다 — 100 → 130 MPa." and r["others"][0]["caveats"] == [] and set(_texts(r["others"][0])) == {"parts", "worst"}
    assert r["parts"][0]["by"]["a"]["safety_factor"] == 1.4 and r["parts"][0]["by"]["a"]["mid"] is None
    assert any("종류가 다른" in c for c in compare([_rep("a", {n: 1 for n in FACE}), one("b", 2.0)])["others"][0]["caveats"])


def test_a_base_of_zero_has_no_ratio():
    """두 리포트에 다 있는 파트의 기준 값이 0 이면 몇 배인지 말하지 않는다 — 셈이 멈추지도 않는다(최악 파트가 한쪽에만 있을 때 생긴다)."""
    old = _rep("a", dict.fromkeys(FACE, 900.0), motor=0.0)
    new = _rep("b", dict.fromkeys(FACE, 0.0), motor=120.0)
    for rep, drop in ((old, ("3",)), (new, ("1", "3"))):
        for c in rep["cases"]:
            for p in drop:
                del c["parts_metrics"][p]
    o = compare([old, new])["others"][0]                       # 다 있는 파트는 2 번 하나 — 0 → 120
    assert o["ratio"] is None and o["headline"] == "두 리포트에 다 있는 파트로 보면 최악 응력은 기준이 0이라 몇 배인지 셀 수 없습니다(0 → 120 MPa)."
    assert _texts(o)["parts"].endswith("(0 → 120 MPa).") and not {"worst", "where"} & set(_texts(o))
    for c in new["cases"]:
        c["parts_metrics"]["2"]["peak_stress"] = 0.0
        c["parts_metrics"]["4"] = {"peak_stress": 70.0}
    o = compare([old, new])["others"][0]
    assert o["ratio"] is None and o["headline"] == "두 리포트에 다 있는 파트로 보면 응력은 두 리포트 모두 0입니다."


def test_nothing_in_common_to_measure():
    empty = {"id": "b", "kind": "sphere", "drop_height": None, "parts": None, "summary": None, "sim_params": None, "cases": []}
    assert compare([_rep("a", {n: 1 for n in FACE}), empty]) == {"measured": False, "metric": None, "unit": None, "base": "a", "others": [], "parts": []}
    assert [change(r) for r in (1.05, 1.44, 4.7, 0.21)] == ["거의 같습니다", "44% 높습니다", "4.7배입니다", "79% 낮습니다"] and change(0.21, True) == "79% 낮지만"


@pytest.mark.asyncio(loop_scope="session")
async def test_route_needs_every_report_to_be_readable(db):
    made, ids = [], []
    request = Request({"type": "http", "headers": []})
    try:
        for i in range(2):
            u = User(email=f"cmp_{ulid.new().str}@kooremapper.test", password_hash=security.hash_password("x"), is_active=True)
            db.add(u)
            await db.commit()
            sid = ulid.new().str
            db.add(Session(id=sid, user_id=u.id, name="cmp", storage_path=storage.session_rel_dir(u.id, sid), visibility="private"))
            await db.commit()
            made.append((u, sid))
            for v in (100.0, 250.0):
                r = ImpactReport(id=ulid.new().str, session_id=sid, user_id=u.id, kind="sphere", n_cases=6, parts=PARTS, drop_height=1500.0)
                db.add(r)
                await db.flush()
                for c in _rep(r.id, {n: v for n in FACE})["cases"]:
                    db.add(ImpactCase(report_id=r.id, **c))
                ids.append(r.id)
        await db.commit()
        me = made[0][0]
        got = json.loads((await routes.compare_reports(request, ids=f"{ids[0]}, {ids[1]},{ids[0]}", user=me, db=db)).body)["data"]
        assert got["base"] == ids[0] and [o["id"] for o in got["others"]] == [ids[1]] and got["others"][0]["headline"] == "최악 응력이 2.5배입니다 — 100 → 250 MPa."
        for bad, code in ((f"{ids[0]},{ids[2]}", 404), (ids[0], 400), ("", 400), (",".join(f"x{i}" for i in range(9)), 400)):
            with pytest.raises(HTTPException) as e:
                await routes.compare_reports(request, ids=bad, user=me, db=db)
            assert e.value.status_code == code, bad
    finally:
        for u, sid in made:
            await db.execute(delete(ImpactReport).where(ImpactReport.user_id == u.id))
            await db.execute(delete(Session).where(Session.id == sid))
            await db.execute(delete(User).where(User.id == u.id))
        await db.commit()
