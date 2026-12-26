# 덱 요지 — 단위 · 질량 · 시간 간격 어림 · 해석 설정 · 눈에 띄는 것의 셈과 REST · 목록의 요지 칸 · 작은 그림을 시험한다
"""계획 docs/01-plan/features/console-insight-1226.plan.md. 앞쪽은 메타만으로 셈을(값은 손으로 셌다), 뒤쪽은 실제 덱을 올려 REST 를 본다."""
from __future__ import annotations

import math
import shutil
import struct
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest
from sqlalchemy import update

from app.config import settings
from app.models import SessionFile
from app.modules.sessions.deck_overview import brief, overview
from group_helpers import auth, client, drop, make_user

pytestmark = pytest.mark.asyncio(loop_scope="session")

STEEL, ALU, GLASS = (7.85e-9, 210000.0, 0.3), (2.7e-9, 70000.0, 0.33), (2.45e-9, 72000.0, 0.22)
RUN = {"endtim": 0.002, "tssfac": 0, "dt2ms": 0, "d3plot_dt": 5e-5, "velocity": {"vector": [0, 0, -5420.0], "keyword": "*INITIAL_VELOCITY_GENERATION", "rows": 1, "local": False},
       "spin": False, "unread": []}
CARDS = {"*KEYWORD": 1, "*CONTROL_TERMINATION": 1, "*DATABASE_BINARY_D3PLOT": 1, "*INITIAL_VELOCITY_GENERATION": 1, "*END": 1}


def part(pid, title, mat=STEEL, length=1.0, mass=1e-6, kind="solid", keyword="*MAT_PIECEWISE_LINEAR_PLASTICITY", sigy=300.0, shares=(), box=((0, 0, 0), (100, 50, 5)), **more):
    rho, e, nu = mat
    return {"pid": pid, "title": title, "elem_class": kind, "n_elems": 10, "n_node": 40, "bbox_min": list(box[0]), "bbox_max": list(box[1]), "thickness": 1.0 if kind == "shell" else None,
            "mass": mass, "mass_reason": None if mass else "재질 밀도를 모른다", "dt_len": {"min": length, "eid": pid * 100} if length else None, "dt_len_reason": None,
            "edge_len": {"min": length or 0.0, "p50": 1, "max": 2}, "shares_nodes_with": list(shares),
            "material": {"mid": pid, "kfile": {"keyword": keyword, "rho": rho, "E": e, "nu": nu, "sigy": sigy}}, **more}


def meta(*parts, contacts=((1, "AUTOMATIC_SINGLE_SURFACE", None),), run=RUN, cards=CARDS, **more):
    """contacts — (번호, 형, 든 파트들 — None 이면 전부)."""
    recipe = [{"pid": p["pid"], "deck": {"contacts": [{"id": c, "type": k, "side": "slave"} for c, k, who in contacts if who is None or p["pid"] in who], "connections": []}} for p in parts]
    mm = {"parts": list(parts), "connectivity": {"single_surface": [], "contact_edges": []}, "orphan_nodes": 0, "element_id_collisions": 0, "materials": {}, "run": run,
          "modeling_recipe": {"parts": recipe, "deck": {"unresolved": []}}}
    return {"nodes": 100, "elements": 10 * len(parts), "keyword_counts": cards, "keyword_counts_whole": True, "modelmeta": mm | more.pop("mm", {}), **more}


def codes(o, level=None):
    return [r["code"] for r in o["findings"] if level in (None, r["level"])]


def state(o):
    return {r["key"]: r["state"] for r in o["ready"]}


def said(o):
    return {r["key"]: r["text"] for r in o["ready"]}


async def test_units_mass_and_time_step_are_what_a_hand_count_gives():
    o = overview(meta(part(1, "frame", ALU, 1.0, 1.2e-5), part(2, "glass", GLASS, 0.4, 6e-6, "shell"), part(3, "screw", STEEL, 0.5, 2e-6)))
    assert o["measured"] and o["unit"] == {"density": "ton/mm³", "system": "ton · mm · s", "mixed": False}
    assert o["facts"]["mass_g"] == pytest.approx(20.0) and o["facts"]["size_mm"] == [100, 50, 5] and o["facts"]["parts"] == 3
    assert [(p["pid"], round(p["share"], 2)) for p in o["mass_parts"]] == [(1, 0.6), (2, 0.3), (3, 0.1)]
    solid = lambda m, length: 0.9 * length / math.sqrt(m[1] * (1 - m[2]) / ((1 + m[2]) * (1 - 2 * m[2])) / m[0])
    shell = 0.9 * 0.4 / math.sqrt(GLASS[1] / (GLASS[0] * (1 - GLASS[2] ** 2)))
    t = o["time_step"]
    assert [(r["pid"], r["element"]) for r in t["parts"]] == [(2, 200), (3, 300), (1, 100)] and t["basis"] == "element" and t["poisson_assumed"] == 0
    assert t["seconds"] == pytest.approx(shell) and t["parts"][1]["dt"] == pytest.approx(solid(STEEL, 0.5)) and t["parts"][2]["dt"] == pytest.approx(solid(ALU, 1.0))
    assert t["gain"] == pytest.approx(solid(STEEL, 0.5) / shell) and t["cycles"] == pytest.approx(0.002 / shell) and t["per_ms"] == pytest.approx(1e-3 / shell)


async def test_the_run_settings_become_a_drop_height_and_a_frame_count():
    o = overview(meta(part(1, "frame"), part(2, "glass")))
    v = o["run"]["velocity"]
    assert v["m_s"] == pytest.approx(5.42) and v["drop_height_m"] == pytest.approx(5.42 ** 2 / 2 / 9.80665) and v["direction"] == "-Z" and o["run"]["frames"] == 40
    assert set(state(o).values()) == {"ok"} and "-Z 방향 5.42 m/s" in o["headline"] and "2.00 ms 동안" in o["headline"], (o["headline"], o["ready"])
    tilted = overview(meta(part(1, "a"), run=RUN | {"velocity": {"vector": [3000.0, 0, -4000.0], "local": False}}))
    assert tilted["run"]["velocity"]["direction"] == "+X-Z" and tilted["run"]["velocity"]["m_s"] == pytest.approx(5.0)
    assert "few_frames" in codes(overview(meta(part(1, "a"), run=RUN | {"d3plot_dt": 4e-4}))) and "few_frames" not in codes(o)


async def test_what_a_run_still_needs_names_the_operation_that_adds_it():
    bare = overview(meta(part(1, "a"), part(2, "b"), contacts=(), run={"endtim": None, "velocity": None, "spin": False, "unread": []}, cards={"*KEYWORD": 1, "*END": 1}))
    # d3plot 카드가 없어도 LS-DYNA 는 종료 시간의 20분의 1마다 쓴다(Vol_I 16-32)
    assert state(bare) == {"end": "missing", "motion": "missing", "contact": "missing", "output": "ok", "files": "ok"}
    assert {r["key"]: r["op"] for r in bare["ready"] if r["op"]} == {"end": "explicit", "motion": "load", "contact": "contact"} and "20분의 1" in said(bare)["output"]
    assert bare["headline"].endswith("해석 설정이 없는 모델입니다.")
    # 카드를 다 세지 못했으면 없다고 말하지 않는다
    blind = overview(meta(part(1, "a"), run=None, cards=None))
    assert state(blind)["end"] == state(blind)["output"] == state(blind)["motion"] == "unknown" and state(blind)["contact"] == "ok"
    # 옛 측정(run 칸이 없다) — 카드의 수로만 안다
    old = overview(meta(part(1, "a"), run=None))
    assert set(state(old).values()) == {"ok"} and old["run"]["end"] is None and old["time_step"]["cycles"] is None


async def test_the_values_on_the_cards_decide_not_just_their_presence():
    two = (part(1, "a"), part(2, "b"))
    at = lambda **run: overview(meta(*two, run=RUN | run))
    # 종료 시간 0 — 종료 단계만 있으면 단정하지 않는다
    assert state(at(endtim=0))["end"] == "missing" and "0 입니다" in said(at(endtim=0))["end"]
    assert state(at(endtim=0, endcyc=1000))["end"] == "unknown" and "1,000" in said(at(endtim=0, endcyc=1000))["end"]
    # 초기 속도 카드가 있어도 값이 0 이면 움직이지 않는다 — 못 읽은 칸이 있으면 카드로만 본다
    still = at(velocity=None)
    assert state(still)["motion"] == "missing" and "모두 0" in said(still)["motion"]
    assert state(at(velocity=None, unread=["*INITIAL_VELOCITY_GENERATION VZ &v0"]))["motion"] == "ok"
    for card in ("*RIGIDWALL_PLANAR_MOVING", "*RIGIDWALL_GEOMETRIC_SPHERE_MOTION_DISPLAY", "*LOAD_THERMAL_LOAD_CURVE", "*INITIAL_VELOCITY_GENERATION_START_TIME", "*BOUNDARY_PRESCRIBED_MOTION_RIGID_ID"):
        assert state(overview(meta(*two, run=RUN | {"velocity": None}, cards={"*KEYWORD": 1, card: 1})))["motion"] == "ok", card
    for card in ("*RIGIDWALL_PLANAR", "*PART_INERTIA", "*INITIAL_VELOCITY_NODE"):
        assert state(overview(meta(*two, run=RUN | {"velocity": None}, cards={"*KEYWORD": 1, card: 1})))["motion"] == "missing", card
    # 그림의 장 수 — NPLTC 는 DT 를 덮고, 간격이 곡선이면 셈하지 않는다
    assert at(d3plot_dt=0.002, d3plot_npltc=100, d3plot_lcdt=0)["run"]["frames"] == 100 and at(d3plot_dt=5e-5, d3plot_npltc=0, d3plot_lcdt=0)["run"]["frames"] == 40
    curved = at(d3plot_dt=0.002, d3plot_npltc=0, d3plot_lcdt=5)
    assert curved["run"]["frames"] is None and "곡선 5번" in said(curved)["output"] and "few_frames" not in codes(curved)
    assert state(at(d3plot_dt=0, d3plot_npltc=0, d3plot_lcdt=0))["output"] == "unknown"
    # 고유값 해석은 하중이 없어도 된다
    modal = overview(meta(*two, run=RUN | {"velocity": None}, cards={"*KEYWORD": 1, "*CONTROL_TERMINATION": 1, "*CONTROL_IMPLICIT_EIGENVALUE": 1}))
    assert state(modal)["motion"] == "ok" and modal["purpose"] == "고유진동을 구하는 덱입니다."


async def test_an_end_time_that_is_not_a_number_is_not_an_end_time():
    """열한 글자로 적어 칸에서 잘린 종료 시간을 「있음」 이라 했다 — &변수 는 값이 있는 것이다."""
    at = lambda text: overview(meta(part(1, "a"), part(2, "b"), run=RUN | {"endtim": None, "unread": [f"*CONTROL_TERMINATION ENDTIM {text}"]}))
    assert state(at("2.0e-"))["end"] == "unknown" and "(2.0e-)" in said(at("2.0e-"))["end"]
    assert state(at("&tend"))["end"] == "ok"


async def test_what_was_not_read_is_unknown_not_absent():
    two = (part(1, "a"), part(2, "b"))
    none = {"endtim": None, "velocity": None, "spin": False, "unread": []}
    here = {"*KEYWORD": 1, "*INCLUDE": 1}
    lost = overview(meta(*two, contacts=(), run=none), missing=["setup.k"], cards=here)
    assert state(lost) == {"end": "unknown", "motion": "unknown", "contact": "unknown", "output": "unknown", "files": "missing"} and "빠져 있어" in said(lost)["end"]
    assert not any(r["op"] for r in lost["ready"]) and "해석 설정이 없는" not in lost["headline"]
    # 끝까지 세지 않은 파일이 있다 — 센 데까지에 있는 것은 있다
    part_way = overview(meta(*two, contacts=(), run=None), cards=here | {"*LOAD_BODY_Z": 1}, whole=False)
    assert state(part_way)["motion"] == "ok" and state(part_way)["end"] == "unknown" and "다 세지 못해" in said(part_way)["end"]
    # 인클루드의 수를 건네지 않으면 이 파일의 수가 다라고 보지 않는다
    assert state(overview(meta(*two, run=none, cards=here, includes=["setup.k"])))["end"] == "unknown"


async def test_the_floor_is_not_part_of_the_product():
    phone = [part(i, f"p{i}", ALU, 1.0, 5e-5) for i in (1, 2, 3, 4)]
    chips = [part(i, f"chip{i}", ALU, 0.05 + i * 1e-4, 5e-8) for i in range(10, 16)]
    floor = part(90, "FLOOR", STEEL, 5.0, 0.014, box=((-250, -250, -20), (250, 250, -10)))
    alone, onto = overview(meta(*phone, *chips)), overview(meta(*phone, *chips, floor))
    for k in ("core_mass_g", "size_mm"):
        assert onto["facts"][k] == pytest.approx(alone["facts"][k]), k
    assert [b["pid"] for b in onto["facts"]["bulk"]] == [90] and onto["facts"]["mass_g"] == pytest.approx(14200.3) and not alone["facts"]["bulk"]
    # 바닥판까지 합치면 휴대폰의 부품이 모두 1% 가 안 된다 — 가벼운 묶음이 같아야 한다
    assert onto["time_step"]["light"]["count"] == alone["time_step"]["light"]["count"] == 6 and onto["time_step"]["light"]["share"] == pytest.approx(alone["time_step"]["light"]["share"])
    assert {p["pid"] for p in onto["mass_parts"][:4]} == {1, 2, 3, 4} and sum(p["share"] for p in onto["mass_parts"]) <= 1
    assert "90번 FLOOR 14.0 kg 빼고 200 g" in onto["headline"] and "제품의" in next(r for r in onto["findings"] if r["code"] == "small_element")["detail"]
    # 무거운 부품 하나가 제품의 절반인 것은 바닥이 아니다
    bulk = lambda *p: [b["pid"] for b in overview(meta(*p))["facts"]["bulk"]]
    assert bulk(part(1, "housing", ALU, 1.0, 6e-5), *phone[1:]) == []
    # 나머지의 몇 배나 무거워도 제품과 크기가 같은 하우징은 제품이다 — 바닥만 뺀다(12-26 — 하우징까지 빼 질량이 여섯에 하나로 보였다)
    body, glass, cell = part(2, "BODY", ALU, 1.0, 1.7e-4), part(1, "GLASS", GLASS, 1.0, 2.6e-5), part(3, "BATTERY", ALU, 1.0, 7.6e-6, box=((20, 10, 1), (60, 40, 4)))
    assert bulk(body, glass, cell, floor) == [90] and bulk(body, glass, cell) == []
    # 바닥이 두 장이어도, 작아도 강체인 충돌체도 뺀다
    assert bulk(*phone, floor, part(91, "MARBLE", STEEL, 5.0, 0.006, box=((-250, -250, -40), (250, 250, -20)))) == [90, 91]
    assert bulk(glass, cell, part(8, "BALL", STEEL, 1.0, 1.3e-4, keyword="*MAT_RIGID", box=((40, 20, 5), (70, 50, 35)))) == [8]
    # 제품의 상자 안에 든 강체(내부 부품을 대신한 덩어리)는 아무리 무거워도 제품의 질량이다
    inner = part(9, "INNER_MASS", STEEL, 1.0, 1.5e-4, keyword="*MAT_RIGID", box=((5, 5, 1), (95, 45, 4)))
    o = overview(meta(part(1, "FRAME", ALU, 1.0, 2.5e-5), part(2, "GLASS", GLASS, 1.0, 2.0e-5), inner))
    assert o["facts"]["bulk"] == [] and o["facts"]["core_mass_g"] == pytest.approx(195.0) and brief(o)["bulk"] == 0 and brief(onto)["bulk"] == 1


async def test_an_implicit_deck_has_no_element_size_limit_on_its_steps():
    tiny = (part(1, "frame", ALU, 1.0, 1.2e-5), part(2, "tiny", STEEL, 0.02, 1e-9))
    explicit = overview(meta(*tiny))
    assert explicit["time_step"]["cycles"] > 1000 and "small_element" in codes(explicit) and not explicit["run"]["implicit"]
    still = RUN | {"velocity": None, "endtim": 1.0}
    o = overview(meta(*tiny, run=still, cards=CARDS | {"*CONTROL_IMPLICIT_GENERAL": 1}))
    assert o["time_step"] is None and o["run"]["implicit"] and "small_element" not in codes(o) and brief(o)["dt_s"] is None
    assert o["purpose"] == "1.00 s 동안 암시 해석으로 푸는 덱입니다." and said(o)["end"] == "종료 시간 1.00 s"
    # 카드가 있어도 IMFLAG 가 0(기본값) · 2 · 6 이면 양해로 푼다. 1 · 4 · 곡선(음수)은 암시, 값을 재지 않은 옛 측정(None)은 카드로만 본다
    flagged = lambda v, **c: overview(meta(*tiny, run=still | {"imflag": v}, cards=CARDS | {"*CONTROL_IMPLICIT_GENERAL": 1} | c))
    assert [flagged(v)["run"]["implicit"] for v in (0, 2, 6, 1, 4, 5, -7, None)] == [False] * 3 + [True] * 5
    o = flagged(0)
    assert o["time_step"]["cycles"] > 1000 and "암시" not in o["purpose"] and "small_element" in codes(o)
    assert flagged(1, **{"*CONTROL_IMPLICIT_EIGENVALUE": 1})["purpose"].startswith("고유진동") and "고유진동" not in flagged(6, **{"*CONTROL_IMPLICIT_EIGENVALUE": 1})["purpose"]
    # 예하중만 암시로 푸는 동적 이완(IDRFLG 5)의 본 해석은 양해다
    assert overview(meta(*tiny, cards=CARDS | {"*CONTROL_IMPLICIT_GENERAL": 1, "*CONTROL_DYNAMIC_RELAXATION": 1}))["time_step"]["cycles"] == explicit["time_step"]["cycles"]


async def test_velocities_in_different_directions_are_not_called_a_drop():
    """마주 오는 두 물체의 덱을 「-Z 방향 … 낙하」 라고 하지 않는다 — 가장 빠른 속도와 방향이 다른 속도가 함께 있다고 말한다."""
    two = (part(1, "a", ALU), part(2, "b", ALU))
    way = lambda mixed: overview(meta(*two, run=RUN | {"velocity": RUN["velocity"] | {"rows": 2, "mixed": mixed}}))
    one, both = way(False), way(True)
    assert "낙하" in one["purpose"] and "낙하" in said(one)["motion"]
    assert both["purpose"] == "서로 다른 방향의 초기 속도로 2.00 ms 동안 푸는 덱입니다." and state(both)["motion"] == "ok", both["purpose"]
    assert "가장 빠른 속도가 -Z 방향" in said(both)["motion"] and "방향이 다른 속도도 있습니다" in said(both)["motion"] and "낙하" not in said(both)["motion"]


async def test_a_negative_end_time_is_not_an_end_time():
    o = overview(meta(part(1, "frame", ALU), part(2, "glass", GLASS), run=RUN | {"endtim": -0.002}))
    assert (state(o)["end"], said(o)["end"]) == ("missing", "종료 시간이 -0.002 입니다") and o["time_step"]["cycles"] is None and o["run"]["frames"] is None and "동안" not in o["purpose"]


async def test_one_part_that_sets_the_time_step_is_called_out():
    parts = [part(i, f"p{i}", ALU, 1.0) for i in (1, 2, 3)]
    o = overview(meta(*parts, part(9, "sliver", ALU, 0.1)))
    row = next(r for r in o["findings"] if r["code"] == "small_element")
    assert row["pids"] == [9] and " 10배" in row["title"] and "900번(길이 0.1)" in row["detail"]
    assert "25%라 질량 스케일링" in row["detail"] and row["op"] is None and o["time_step"]["light"] is None and o["time_step"]["after"] == []      # 질량의 4분의 1 이면 가볍지 않다
    assert "small_element" not in codes(overview(meta(*parts, part(9, "near", ALU, 0.5))))
    # 질량 스케일링이 간격을 잡아 주면 말하지 않고, 간격은 그 값이다
    scaled = overview(meta(*parts, part(9, "sliver", ALU, 0.1), run=RUN | {"dt2ms": -1e-7}))
    assert "small_element" not in codes(scaled) and scaled["time_step"]["scaled"] and scaled["time_step"]["seconds"] == pytest.approx(0.9e-7)
    # 강체는 시간 간격을 정하지 않는다
    rigid = overview(meta(*parts, part(9, "floor", STEEL, 0.01, keyword="*MAT_RIGID_TITLE")))
    assert rigid["time_step"]["rigid"] == [9] and rigid["time_step"]["governing"]["pid"] == 1 and "small_element" not in codes(rigid)


async def test_an_old_measurement_uses_the_shortest_edge_and_says_so():
    p = part(1, "a", ALU, 0.8)
    del p["dt_len"], p["shares_nodes_with"]
    o = overview(meta(p, part(2, "b", ALU, 2.0), contacts=((1, "AUTOMATIC_SINGLE_SURFACE", {2}),)))
    assert o["time_step"]["basis"] == "edge" and o["time_step"]["governing"]["length"] == 0.8 and o["time_step"]["governing"]["element"] is None
    assert next(r for r in o["findings"] if r["code"] == "part_alone")["level"] == "info"        # 절점을 함께 쓰는지 모른다


async def test_a_part_that_touches_nothing_unless_it_shares_nodes():
    hold = ((1, "AUTOMATIC_SURFACE_TO_SURFACE", {1, 2}),)
    lone = overview(meta(part(1, "a"), part(2, "b"), part(3, "loose"), contacts=hold))
    row = next(r for r in lone["findings"] if r["code"] == "part_alone")
    assert row["pids"] == [3] and row["level"] == "warn" and "3번 loose" in row["title"]
    assert "part_alone" not in codes(overview(meta(part(1, "a"), part(2, "b"), part(3, "welded", shares=(1,)), contacts=hold)))
    assert "part_alone" not in codes(overview(meta(part(1, "a"), part(2, "b"), part(3, "floor", keyword="*MAT_RIGID"), contacts=hold)))


async def test_a_wrong_unit_shows_up_in_density_modulus_and_size():
    good = [part(i, f"p{i}", ALU) for i in (1, 2, 3)]
    o = overview(meta(*good, part(9, "kg", (2.7e-6, 70000.0, 0.3))))
    row = next(r for r in o["findings"] if r["code"] == "density_unit")
    assert row["pids"] == [9] and "kg/mm³" in row["detail"] and o["unit"]["mixed"]
    assert codes(overview(meta(*good, part(9, "pa", (7.85e-9, 2.1e11, 0.3)))), "warn")[0] == "modulus_unit"
    assert codes(overview(meta(*good, part(9, "gpa", (7.85e-9, 210.0, 0.3)))), "warn")[0] == "modulus_unit"
    assert "size_odd" in codes(overview(meta(part(1, "metre", box=((0, 0, 0), (0.15, 0.07, 0.008))))))
    kg = overview(meta(part(1, "a", (7.85e-6, 210.0, 0.3), 1.0, 0.0195), run=RUN | {"endtim": 2.0, "d3plot_dt": 0.05, "velocity": {"vector": [0, 0, -5.42], "local": False}}))
    assert kg["unit"]["system"] == "kg · mm · ms" and kg["facts"]["mass_g"] == pytest.approx(19.5) and kg["run"]["velocity"]["m_s"] == pytest.approx(5.42) and kg["run"]["end_s"] == pytest.approx(0.002)


async def test_broken_decks_say_so_first():
    m = meta(part(1, "a"), part(2, "b", mass=None), mm={"element_id_collisions": 7, "duplicate_parts": [1], "orphan_nodes": 12},
             ref_dangling={"count": 2, "damaged": 0, "grade": "certain", "top": [{"line": 9, "keyword": "*PART", "what": "MID 5"}]}, mesh_errors={"count": 3, "top": ["요소 1 → 절점 9"]})
    o = overview(m, missing=["battery.k"])
    assert codes(o, "error") == ["include_missing", "element_collision", "part_duplicate"] and state(o)["files"] == "missing"
    assert codes(o)[-1] == "orphan_nodes" and "mass_unknown" in codes(o, "warn")
    assert "ref_dangling" in codes(o, "info")                                     # 빠진 파일 안에 정의가 있을 수 있다
    whole = overview(m)
    assert codes(whole, "error")[:2] == ["mesh_invalid", "ref_dangling"] and "9행 *PART MID 5" in next(r for r in whole["findings"] if r["code"] == "ref_dangling")["detail"]
    b = brief(whole)
    assert b["errors"] == 4 and b["top"] == whole["findings"][0]["title"] and b["mass_g"] == pytest.approx(1.0)


async def test_light_parts_that_hold_the_time_step_are_counted_together():
    big = [part(i, f"big{i}", ALU, 1.0, 1e-5) for i in (1, 2, 3)]
    balls = [part(i, f"ball{i}", ALU, 0.02 + i * 1e-5, 1e-9) for i in range(10, 22)]
    o = overview(meta(*big, *balls))
    g = o["time_step"]["light"]
    assert g["count"] == 12 and g["pids"] == list(range(10, 22)) and g["share"] == pytest.approx(12e-9 / (3e-5 + 12e-9)) and g["gain"] == pytest.approx(1.0 / 0.0201)
    assert [r["pid"] for r in o["time_step"]["after"]] == [1, 2, 3]
    row = next(r for r in o["findings"] if r["code"] == "small_element")
    assert "가벼운 파트 12개가" in row["title"] and "49.8배" in row["title"] and "0.04%" in row["detail"] and row["op"] == "explicit" and row["pids"] == g["pids"]
    # 질량을 모르는 파트에서 멈춘다 — 가볍다고 지어내지 않는다
    assert overview(meta(*big, *balls[1:], part(10, "ball10", ALU, 0.001, None)))["time_step"]["light"] is None
    # 합이 1% 를 넘기 전까지만 센다
    heavier = [part(i, f"ball{i}", ALU, 0.02 + i * 1e-5, 1.2e-7) for i in range(10, 22)]
    assert overview(meta(*big, *heavier))["time_step"]["light"]["count"] == 2
    # 하나뿐이면 그 파트의 이름으로 말한다
    lone = next(r for r in overview(meta(*big, balls[0]))["findings"] if r["code"] == "small_element")
    assert lone["title"].startswith("10번 ball10 하나가") and lone["op"] == "explicit"


async def test_layers_average_and_unreadable_materials_are_left_out():
    m = meta(part(1, "stack", length=0.2, kind="shell", layers=[[11, 0.1, 0], [12, 0.3, 0]]), part(2, "foam", (1e-10, None, None), 0.05, keyword="*MAT_LOW_DENSITY_FOAM"),
             part(3, "guess", (7.85e-9, 210000.0, None), 5.0),
             mm={"materials": {"11": {"rho": 8.9e-9, "E": 110000.0, "nu": 0.3, "keyword": "*MAT_ELASTIC"}, "12": {"rho": 1.4e-9, "E": 3000.0, "nu": 0.3, "keyword": "*MAT_ELASTIC"}}})
    o = overview(m)
    rho, e = (0.1 * 8.9e-9 + 0.3 * 1.4e-9) / 0.4, (0.1 * 110000 + 0.3 * 3000) / 0.4
    row = o["time_step"]["governing"]
    assert row["pid"] == 1 and row["dt"] == pytest.approx(0.9 * 0.2 / math.sqrt(e / (rho * (1 - 0.09)))) and row["material"] == "층 2개"
    assert o["time_step"]["unknown"] == [2] and o["time_step"]["poisson_assumed"] == 1


async def test_a_file_that_is_not_a_deck_says_why():
    o = overview({"modelmeta": {"error": "[ERROR] no parts"}})
    assert o["measured"] is False and o["why"] and o["ready"] == [] and brief(o)["mass_g"] is None
    assert overview(None)["measured"] is False


def deck(name="frame", end=True) -> bytes:
    """정육면체 둘(파트 1 · 2 — 절점을 나누지 않는다)과 접촉 하나."""
    n, L = 1, ["*KEYWORD", "*NODE"]
    cubes = []
    for x0 in (0.0, 1.5):
        cubes.append(list(range(n, n + 8)))
        for z in (0.0, 1.0):
            for x, y in ((0, 0), (1, 0), (1, 1), (0, 1)):
                L.append(f"{n:8d}{x0 + x:16.4f}{float(y):16.4f}{z:16.4f}")
                n += 1
    L.append("*ELEMENT_SOLID")
    L += ["".join(f"{v:8d}" for v in (i + 1, i + 1, *c)) for i, c in enumerate(cubes)]
    for i in (1, 2):
        L += ["*PART", f"{name} {i}", f"{i:10d}{1:10d}{1:10d}"]
    L += ["*SECTION_SOLID", f"{1:10d}{1:10d}", "*MAT_ELASTIC", f"{1:10d}{'7.85E-9':>10s}{'210000.0':>10s}{'0.3':>10s}", "*CONTACT_AUTOMATIC_SINGLE_SURFACE", f"{0:10d}{0:10d}", "", ""]
    if end:
        L += ["*CONTROL_TERMINATION", f"{'0.001':>10s}"]
    return ("\n".join(L) + "\n*END\n").encode()


needs_bin = pytest.mark.skipif(not (Path(settings.kooremapper_bin).exists() or shutil.which(settings.kooremapper_bin)), reason="바이너리가 없다")


@needs_bin
async def test_comparing_with_the_source_pairs_the_deck_of_the_same_name(db):
    me = await make_user(db)
    try:
        async with client() as c:
            async def new(name, files, **more):
                sid = (await c.post("/api/v1/sessions", json={"name": name, **more}, headers=auth(me))).json()["data"]["id"]
                await c.post(f"/api/v1/sessions/{sid}/files", files=[("files", (n, deck(t))) for n, t in files], headers=auth(me))
                return sid, {f["filename"]: f["id"] for f in (await c.get(f"/api/v1/sessions/{sid}", headers=auth(me))).json()["data"]["files"]}
            a, fa = await new("원본", [("ref.k", "ref"), ("phone.k", "frame")])
            b, fb = await new("돌아온 덱", [("phone.k", "frame"), ("coil.k", "coil")], derived_from={"session_id": a, "app": "MagneticsForge", "actor": "person"})
            got = await c.post("/api/v1/deck-compare", json={"b": {"session_id": b, "file_id": fb["phone.k"]}}, headers=auth(me))
            assert got.status_code == 200 and got.json()["data"]["a"]["file_id"] == fa["phone.k"], got.text
            # 이름이 같은 덱이 없으면 지어내지 않고 후보를 말한다
            lost = await c.post("/api/v1/deck-compare", json={"b": {"session_id": b, "file_id": fb["coil.k"]}}, headers=auth(me))
            assert lost.status_code == 422 and "ref.k" in lost.json()["message"]
            # 양쪽 다 후보가 여럿이어도 겹치는 이름이 하나면 그 짝이다 — 둘이 겹치면 고르지 않는다
            both = (await c.post("/api/v1/deck-compare", json={"b": {"session_id": b}}, headers=auth(me))).json()["data"]
            assert (both["a"]["file_id"], both["b"]["file_id"]) == (fa["phone.k"], fb["phone.k"])
            twin, _ = await new("둘 다 겹침", [("phone.k", "frame"), ("ref.k", "ref")], derived_from={"session_id": a, "app": "MagneticsForge", "actor": "person"})
            assert (await c.post("/api/v1/deck-compare", json={"b": {"session_id": twin}}, headers=auth(me))).status_code == 422
    finally:
        await drop(me)


@needs_bin
async def test_the_list_says_what_the_overview_says_and_follows_the_files(db):
    """목록의 요지는 센 것을 들고 있다가 다시 쓴다 — 파일이 바뀌면 다시 세고, 개요와 같은 수를 낸다."""
    me = await make_user(db)
    setup = b"*KEYWORD\n*CONTROL_TERMINATION\n     0.001\n*LOAD_BODY_Z\n         1       1.0\n*DEFINE_CURVE\n         1\n                 0.0              9810.0\n                 1.0              9810.0\n*END\n"
    try:
        async with client() as c:
            sid = (await c.post("/api/v1/sessions", json={"name": "인클루드"}, headers=auth(me))).json()["data"]["id"]
            put = lambda name, raw: c.post(f"/api/v1/sessions/{sid}/files", files=[("files", (name, raw))], headers=auth(me))
            await put("main.k", deck(end=False).replace(b"*KEYWORD\n", b"*KEYWORD\n*INCLUDE\nsub/setup.k\n", 1))

            async def both(guessed=False) -> dict:
                files = {f["filename"]: f["id"] for f in (await c.get(f"/api/v1/sessions/{sid}", headers=auth(me))).json()["data"]["files"]}
                o = (await c.get(f"/api/v1/sessions/{sid}/files/{files['main.k']}/overview", headers=auth(me))).json()["data"]
                rows = [(await c.get("/api/v1/sessions?brief=true", headers=auth(me))).json()["data"]["items"][0]["brief"] for _ in range(2)]      # 둘째는 들고 있던 것
                assert rows[0] == rows[1] == {"file_id": files["main.k"], "filename": "main.k", "guessed": guessed, **brief(o)}, (rows, o)
                return state(o) | {"files_n": len(files)}
            none = {"end": "unknown", "motion": "unknown", "contact": "ok", "output": "unknown", "files": "missing"}
            assert await both() == none | {"files_n": 1}
            assert (await put("setup.k", setup)).status_code == 201                      # 이름은 같지만 폴더가 다르다 — LS-DYNA 는 못 찾는다
            assert await both() == none | {"files_n": 2}
            got = (await put("sub/setup.k", setup)).json()["data"][0]["id"]
            # 이제 setup.k 는 아무도 부르지 않는 덱이라 주 덱의 후보가 둘이다
            whole = {"end": "ok", "motion": "ok", "contact": "ok", "output": "ok", "files": "ok", "files_n": 3}
            assert await both(guessed=True) == whole
            await db.execute(update(SessionFile).where(SessionFile.id == got).values(kind="output"))      # 덱이 부르는 것이 앞 작업의 산출이어도 있는 파일이다
            await db.commit()
            assert await both() == whole                                                 # 주 덱은 입력 파일에서만 고른다 — 산출을 빼면 후보가 하나다
            assert (await c.delete(f"/api/v1/sessions/{sid}/files/{got}", headers=auth(me))).status_code == 200
            assert (await both())["files_n"] == 2
    finally:
        await drop(me)


@needs_bin
async def test_rest_overview_list_brief_and_thumbnail(db):
    me, other = await make_user(db), await make_user(db)
    try:
        async with client() as c:
            sid = (await c.post("/api/v1/sessions", json={"name": "요지"}, headers=auth(me))).json()["data"]["id"]
            await c.post(f"/api/v1/sessions/{sid}/files", files=[("files", ("a.k", deck())), ("files", ("small.k", deck("s", end=False).replace(b"       2       2", b"$      2       2"))),
                                                                 ("files", ("notes.txt", b"hello"))], headers=auth(me))
            files = {f["filename"]: f for f in (await c.get(f"/api/v1/sessions/{sid}", headers=auth(me))).json()["data"]["files"]}
            url = f"/api/v1/sessions/{sid}/files/{files['a.k']['id']}"
            d = (await c.get(f"{url}/overview", headers=auth(me))).json()["data"]
            assert d["measured"] and d["facts"]["parts"] == 2 and d["facts"]["mass_g"] == pytest.approx(2 * 7.85e-3), d
            assert state(d)["end"] == "ok" and state(d)["motion"] == "missing" and d["filename"] == "a.k"
            assert (await c.get(f"/api/v1/sessions/{sid}/files/{files['notes.txt']['id']}/overview", headers=auth(me))).json()["data"]["measured"] is False
            assert (await c.get(f"{url}/overview", headers=auth(other))).status_code == 404
            assert (await c.get(f"{url}/thumbnail.png", headers=auth(other))).status_code == 404

            plain = (await c.get("/api/v1/sessions", headers=auth(me))).json()["data"]["items"][0]
            assert "brief" not in plain and "activity" not in plain
            row = (await c.get("/api/v1/sessions?brief=true", headers=auth(me))).json()["data"]["items"][0]
            assert row["main_deck"] is None and row["brief"]["file_id"] == files["a.k"]["id"] and row["brief"]["guessed"] is True      # 덱이 둘 — 요소가 많은 쪽
            assert row["brief"]["mass_g"] == pytest.approx(2 * 7.85e-3) and row["activity"] == {"jobs": 0, "running": 0, "reports": 0, "last_job": None}

            got = await c.get(f"{url}/thumbnail.png", headers=auth(me))
            try:
                import numpy  # noqa: F401 — 운영 이미지에는 들어 있다
            except ImportError:
                assert got.status_code == 422
            else:
                assert got.status_code == 200 and got.content[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II", got.content[16:24]) == (480, 320)
    finally:
        await drop(me, other)


@needs_bin
async def test_a_thumbnail_is_asked_again_and_only_drawn_when_the_deck_changed(db, monkeypatch, tmp_path):
    """브라우저가 하루 동안 묻지 않아, 인클루드를 올린 뒤에도 옛 그림이 보였다 — 이제 볼 때마다 묻고 그대로면 304 다."""
    from app.runner import thumbnail
    drawn = []
    monkeypatch.setattr(thumbnail, "ensure", lambda mesh, summary: drawn.append(mesh) or png)
    png = tmp_path / "t.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n")
    me = await make_user(db)
    try:
        async with client() as c:
            sid = (await c.post("/api/v1/sessions", json={"name": "그림"}, headers=auth(me))).json()["data"]["id"]
            await c.post(f"/api/v1/sessions/{sid}/files", files=[("files", ("a.k", deck()))], headers=auth(me))
            fid = (await c.get(f"/api/v1/sessions/{sid}", headers=auth(me))).json()["data"]["files"][0]["id"]

            async def look(tag=None):
                return await c.get(f"/api/v1/sessions/{sid}/files/{fid}/thumbnail.png", headers=auth(me) | ({"If-None-Match": tag} if tag else {}))
            first = await look()
            assert first.status_code == 200 and first.headers["cache-control"] == "private, no-cache" and first.headers["etag"].endswith(f'-{thumbnail.VERSION}"')
            same = await look(first.headers["etag"])
            assert (same.status_code, same.content, same.headers["etag"], len(drawn)) == (304, b"", first.headers["etag"], 1)
            await c.post(f"/api/v1/sessions/{sid}/files", files=[("files", ("more.k", b"*KEYWORD\n*END\n"))], headers=auth(me))
            then = await look(first.headers["etag"])
            assert then.status_code == 200 and then.headers["etag"] != first.headers["etag"] and len(drawn) == 2
    finally:
        await drop(me)
