# 덱 왕복 — 돌려받은 덱을 원본과 견주는 셈 · 계보(kind app) · 주 덱 칸 · 덱 묶음 목록을 시험한다
"""계획 docs/01-plan/features/forge-roundtrip-1224.plan.md. 앞쪽은 메타만으로 셈을, 뒤쪽은 실제 덱을 올려 REST 를 본다."""
from __future__ import annotations

import copy
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest

from app.modules.sessions.deck_compare import compare, density_unit
from group_helpers import auth, client, drop, make_user

pytestmark = pytest.mark.asyncio(loop_scope="session")

TIE, SELF = "TIED_SURFACE_TO_SURFACE_OFFSET", "AUTOMATIC_SINGLE_SURFACE"


def meta(parts: dict, contacts=(), cards=(), **more) -> dict:
    """parts {pid: (title, box, rho, E, mass)} · contacts [(id, type, title, slave, master)] → 업로드 메타의 꼴."""
    rows = [{"pid": i, "title": t, "elem_class": "solid", "n_elems": 8, "n_node": 27, "bbox_min": list(b[0]), "bbox_max": list(b[1]),
             "thickness": None, "mass": m, "material": {"mid": i, "kfile": {"keyword": "*MAT_ELASTIC_TITLE", "rho": r, "E": e}}}
            for i, (t, b, r, e, m) in parts.items()]
    recipe = [{"pid": i, "deck": {"contacts": [{"id": c, "type": k, "side": s, "via": "part"} for c, k, _, *sides in contacts
                                               for s, pids in zip(("slave", "master"), sides) if i in pids],
                                  "connections": []}} for i in [*parts, *cards]]
    single = [{"cid": c, "type": k, "title": t} for c, k, t, *_ in contacts]
    return {"nodes": 100, "elements": 8 * len(parts), "modelmeta": {
        "parts": rows, "connectivity": {"single_surface": single, "contact_edges": []}, "orphan_nodes": 0, "element_id_collisions": 0, "materials": {},
        "modeling_recipe": {"parts": recipe, "deck": {"unresolved": []}}}, **more}


BASE, CELL = ((0, 0, 0), (100, 100, 2)), ((20, 20, 2), (60, 80, 6))
PARTS = {1: ("base", BASE, 2.7e-9, 70000, 5.4e-5), 2: ("rail", ((90, 0, 2), (95, 100, 6)), 2.7e-9, 70000, 5.4e-6), 10: ("cell", CELL, 2.6e-9, 1500, 2.5e-5)}
CONTACTS = [(1, SELF, "all", {1, 2, 10}, set()), (2, TIE, "cell to base", {10}, {1}), (3, TIE, "rail to base", {2}, {1})]


def swapped(rho=2.4e-9, e=900.0, box=CELL, mass=2.4e-5, new=(101, 102), contacts=None, **more):
    parts = {i: p for i, p in PARTS.items() if i != 10}
    parts |= {i: (f"new {i}", box, rho, e, mass / len(new)) for i in new}
    return meta(parts, contacts or [(1, SELF, "all", {1, 2, *new}, set()), (2, TIE, "cell to base", set(new[:1]), {1}), CONTACTS[2]], cards=(10,), **more)


def codes(r, level=None):
    return [c["code"] for c in r["checks"] if level in (None, c["level"])]


async def test_a_clean_swap_says_what_changed_and_raises_nothing():
    r = compare(meta(PARTS, CONTACTS), swapped())
    assert r["verdict"] == "ok" and codes(r) == ["empty_part"], r["checks"]
    assert [p["pid"] for p in r["parts"]["removed"]["items"]] == [10] and [p["pid"] for p in r["parts"]["added"]["items"]] == [101, 102]
    assert r["parts"]["same"] == 2 and r["parts"]["changed"]["total"] == 0
    rows = {c["id"]: c for c in r["contacts"]["changed"]["items"]}
    assert set(rows) == {1, 2} and all(c["follows"] for c in rows.values()) and r["contacts"]["same"] == 1
    assert rows[2]["slave"] == {"removed": [10], "removed_total": 1, "added": [101], "added_total": 1}
    assert r["replaced"]["center_shift"] == 0 and r["replaced"]["mass"] == [2.5e-5, pytest.approx(2.4e-5)]
    assert "파트 3 → 4개(없어짐 1 · 새로 2 · 바뀜 0)" in r["summary"]


async def test_mass_is_said_in_grams_when_both_decks_use_one_unit():
    r = compare(meta(PARTS, CONTACTS), swapped())
    assert "질량 84.40 g → 83.40 g" in r["summary"], r["summary"]
    assert r["totals"]["mass_g"] == pytest.approx([84.4, 83.4]) and r["totals"]["mass"] == pytest.approx([8.44e-5, 8.34e-5])
    assert r["replaced"]["mass_g"] == pytest.approx([25.0, 24.0])
    assert r["parts"]["removed"]["items"][0]["mass_g"] == pytest.approx(25.0) and r["parts"]["removed"]["items"][0]["mass"] == pytest.approx(2.5e-5)
    assert r["totals"]["size_mm"] == r["totals"]["size"] and r["totals"]["size"][0]
    # 새 파트의 밀도만 다른 단위로 적혔으면 합계의 단위를 지어내지 않는다
    odd = compare(meta(PARTS, CONTACTS), swapped(rho=2.4e-6))
    assert odd["totals"]["mass_g"] is None and odd["replaced"]["mass_g"] is None and " g" not in odd["summary"], odd["summary"]
    assert odd["totals"]["size_mm"] is None and odd["parts"]["added"]["items"][0]["mass_g"] is None
    # 미터 덱은 크기를 mm 로 옮긴다
    si = meta({i: (t, box, 7850.0, 2.1e11, m) for i, (t, box, _, _, m) in PARTS.items()}, CONTACTS)
    metre = compare(si, si)
    assert metre["totals"]["size_mm"][0] == pytest.approx([v * 1000 for v in metre["totals"]["size"][0]])


def absent(m: dict, cid: int, side: str, pid: int) -> dict:
    m["modelmeta"]["modeling_recipe"]["deck"]["unresolved"].append(
        {"what": "contact", "keyword": "*CONTACT_" + TIE + "_ID", "id": cid, "side": side, "why": f"덱에 없는 파트 {pid}"})
    return m


async def test_a_contact_that_names_a_missing_part():
    lone = (7, TIE, "cell to frame", {10}, set())                                    # 접촉 7 의 master 가 덱에 없는 파트 77
    old = absent(meta(PARTS, [*CONTACTS, lone]), 7, "master", 77)
    same = compare(old, copy.deepcopy(old))
    assert same["verdict"] == "ok" and codes(same) == ["contact_side_empty"] and same["checks"][0]["level"] == "info"
    assert "접촉 7(cell to frame)의 master 쪽(파트 77)" in same["checks"][0]["message"] and "원본에도 있던" in same["checks"][0]["message"]
    came = compare(meta(PARTS, CONTACTS), old)                                       # 새로 온 접촉이면 경고
    assert came["verdict"] == "check" and "새 접촉이 덱에 없는 파트" in came["checks"][0]["message"], came["checks"]
    lost = compare(meta(PARTS, [*CONTACTS, (7, TIE, "cell to frame", {10}, {2})]), old)   # 원본에서는 걸리던 접촉
    assert codes(lost, "warn")[0] == "contact_side_empty" and "77 번이 덱에 없음" in lost["checks"][0]["message"], lost["checks"]
    both = absent(absent(meta(PARTS, CONTACTS), 8, "slave", 78), 8, "master", 79)    # 두 면이 다 없는 접촉은 표에 줄이 없다
    assert "접촉 8의 master 쪽(파트 79) · 접촉 8의 slave 쪽(파트 78)" in compare(meta(PARTS, CONTACTS), both)["checks"][0]["message"]


async def test_faults_the_source_already_had_are_said_as_notes():
    bad = {"count": 2, "grade": "certain", "damaged": 1, "top": []}
    r = compare(meta(PARTS, CONTACTS, ref_dangling=bad), meta(PARTS, CONTACTS, ref_dangling=bad))
    assert r["verdict"] == "ok" and codes(r, "info") == ["ref_dangling"]
    assert "없는 것을 가리키는 카드 2건 · 망가진 카드 1건" in r["checks"][0]["message"] and "원본에도 있던" in r["checks"][0]["message"]


async def test_the_same_deck_has_no_difference():
    m = meta(PARTS, CONTACTS)
    r = compare(m, copy.deepcopy(m), same_file=True)
    assert r["verdict"] == "ok" and codes(r) == ["same_file"] and r["replaced"] is None
    assert r["contacts"]["same"] == 3 and r["parts"]["same"] == 3


@pytest.mark.parametrize("code, more", [
    ("density_unit", dict(rho=2.4e-6)),                                              # kg/mm³ 로 적음
    ("density_unit", dict(rho=2400.0)),                                              # kg/m³
    ("modulus_unit", dict(e=9e8)),                                                   # Pa 로 적음
    ("out_of_place", dict(box=((20, 20, 40), (60, 80, 44)))),                        # 원본 밖
    ("out_of_place", dict(box=((61, 20, 2), (89, 80, 6)))),                          # 원본 안이지만 옛 자리와 겹치지 않는다
    ("mass_shift", dict(mass=9e-5)),
    ("contact_side_empty", dict(contacts=[(1, SELF, "all", {1, 2, 101, 102}, set()), (2, TIE, "cell to base", {10}, {1}), CONTACTS[2]])),
    ("contact_lost", dict(contacts=[(1, SELF, "all", {1, 2, 101, 102}, set()), (2, TIE, "cell to base", {101}, {1})])),      # rail 의 묶기
    ("contact_lost", dict(contacts=[(1, SELF, "all", {1, 2, 101, 102}, set()), CONTACTS[2]])),                              # base 가 셀과 묶이던 것
])
async def test_each_mistake_is_named(code, more):
    r = compare(meta(PARTS, CONTACTS), swapped(**more))
    assert r["verdict"] == "check" and code in codes(r, "warn"), r["checks"]
    assert set(codes(r, "warn")) == {code}, r["checks"]


async def test_a_broken_deck_is_an_error():
    bad = swapped(ref_dangling={"count": 2, "grade": "certain", "damaged": 0, "top": [{"line": 5, "keyword": "*PART", "what": "MID 77"}]})
    bad["modelmeta"]["element_id_collisions"] = 40
    r = compare(meta(PARTS, CONTACTS), bad, missing_b=["cell.k"])
    assert r["verdict"] == "broken" and set(codes(r, "error")) == {"include_missing", "element_collision", "ref_dangling"}
    assert any("cell.k" in c["message"] for c in r["checks"]) and any("MID 77" in c["message"] for c in r["checks"])
    # 원본에도 있던 흠은 새 덱의 탓이 아니다
    old = copy.deepcopy(bad)
    assert "error" not in {c["level"] for c in compare(old, bad)["checks"]}


async def test_a_deck_that_was_not_measured_is_said_not_guessed():
    r = compare(meta(PARTS, CONTACTS), {"modelmeta": {"error": "boom"}})
    assert r["verdict"] == "broken" and codes(r) == ["not_measured"] and r["parts"] is None and "boom" in r["checks"][0]["message"]
    old = meta(PARTS, CONTACTS)
    del old["modelmeta"]["modeling_recipe"]                                          # 접촉 표가 생기기 전 판이 잰 파일
    r = compare(old, swapped())
    assert r["contacts"] is None and "contacts_unknown" in codes(r) and r["parts"]["added"]["total"] == 2


async def test_unknown_mass_is_said_and_not_counted():
    b = swapped()
    b["modelmeta"]["parts"][-1]["mass"] = None
    r = compare(meta(PARTS, CONTACTS), b)
    assert codes(r, "info").count("mass_unknown") == 1 and "mass_shift" not in codes(r) and r["replaced"]["mass_unknown"] == [[], [102]]


async def test_contacts_without_ids_are_matched_when_their_numbers_shift():
    """`_ID` 없는 접촉은 덱 차례가 번호다 — 앞에 하나 끼면 번호가 다 밀린다."""
    a = meta(PARTS, [(1, SELF, "", {1, 2, 10}, set()), (2, TIE, "", {10}, {1}), (3, TIE, "", {2}, {1})])
    b = swapped(contacts=[(1, TIE, "", {101}, {102}), (2, SELF, "", {1, 2, 101, 102}, set()), (3, TIE, "", {101}, {1}), (4, TIE, "", {2}, {1})])
    r = compare(a, b)
    assert r["contacts"]["added"]["total"] == 1 and r["contacts"]["removed"]["total"] == 0, r["contacts"]
    assert not codes(r, "warn"), r["checks"]


async def test_changed_values_and_long_lists_are_cut_with_their_totals():
    many = {i: (f"p{i}", ((i, 0, 0), (i + 1, 1, 1)), 1e-9, 100.0, 1e-9) for i in range(1, 121)}
    a, b = meta(many), meta(many)
    for p in b["modelmeta"]["parts"]:
        p["n_elems"] = 16
    r = compare(a, b, limit=10)
    assert r["parts"]["changed"]["total"] == 120 and len(r["parts"]["changed"]["items"]) == 10
    assert r["parts"]["changed"]["items"][0]["changes"] == {"elements": [8, 16]}


@pytest.mark.parametrize("rho, unit", [(7.85e-9, "ton/mm³"), (3e-11, "ton/mm³"), (7.85e-6, "kg/mm³"), (1.93e-5, "kg/mm³"), (7.85e-3, "g/mm³"),
                                       (7.85, "g/cm³"), (7850.0, "kg/m³"), (30.0, "kg/m³"), (1e6, None), (1e-15, None)])
async def test_density_units_do_not_overlap(rho, unit):
    assert density_unit(rho)[0] == unit


# ── 적대적 검토(12-24)에서 나온 것 ───────────────────────────────────────────────────────────────────────────────
async def test_elements_without_their_nodes_break_the_deck():
    good, bad = meta(PARTS, CONTACTS, valid=True), swapped(valid=False, mesh_errors={"count": 24, "top": ["요소 900 → 절점 77"]})
    r = compare(good, bad)
    assert r["verdict"] == "broken" and codes(r, "error") == ["mesh_invalid"] and "요소 900 → 절점 77" in r["checks"][0]["message"]
    assert codes(compare(good, swapped(valid=False)), "error") == ["mesh_invalid"]                    # 수를 남기기 전에 잰 파일
    assert "mesh_invalid" not in codes(compare(good, swapped(valid=False, info_error="timeout")))      # 점검을 끝내지 못한 것은 걸린 것이 아니다
    assert "mesh_invalid" not in codes(compare(good, bad, missing_b=["cell.k"]), "error")              # 절점이 빠진 파일에 있을 수 있다
    old = meta(PARTS, CONTACTS, valid=False, mesh_errors={"count": 24, "top": []})
    assert codes(compare(old, bad), "info").count("mesh_invalid") == 1 and compare(old, bad)["verdict"] == "ok"


@pytest.mark.parametrize("slave, warns", [({2}, True), ({2, 101}, False)])
async def test_a_new_part_left_out_of_a_shared_tie_is_said(slave, warns):
    """묶는 접촉의 세트에 다른 파트가 남아 있으면 접촉 수는 줄지 않는다 — 상대로 본다."""
    a = meta(PARTS, [(1, SELF, "all", {1, 2, 10}, set()), (2, TIE, "glue", {2, 10}, {1})])
    r = compare(a, swapped(contacts=[(1, SELF, "all", {1, 2, 101, 102}, set()), (2, TIE, "glue", slave, {1})]))
    assert ("contact_lost" in codes(r, "warn")) is warns, r["checks"]


async def test_replacing_two_tied_parts_with_one_is_not_a_lost_tie():
    two = {**PARTS, 11: ("cell 2", CELL, 2.6e-9, 1500, 1e-6)}
    a = meta(two, [(1, SELF, "all", {1, 2, 10, 11}, set()), (2, TIE, "x", {10}, {1}), (3, TIE, "y", {11}, {1})])
    b = swapped(new=(101,), mass=2.6e-5, contacts=[(1, SELF, "all", {1, 2, 101}, set()), (2, TIE, "x", {101}, {1})])
    assert not codes(compare(a, b), "warn"), compare(a, b)["checks"]


async def test_a_shell_put_on_another_reference_plane_is_in_place():
    """셸의 상자는 절점 면이라 두께가 없다 — 가운데 면의 셸을 아랫면이 기준인 셸로 바꾸면 상자가 두께만큼 어긋난다."""
    def deck(m, thick, pids):
        for row in m["modelmeta"]["parts"]:
            if row["pid"] in pids:
                row |= {"elem_class": "shell", "thickness": thick}
        return m
    flat = lambda z: ((20, 20, z), (60, 80, z))
    a = deck(meta({**PARTS, 10: ("cell", flat(3.15), 2.6e-9, 1500, 2.5e-6)}, CONTACTS), .3, {10})
    for thick in (.3, None):                                                                            # 두께를 모르는 적층 셸도
        assert "out_of_place" not in codes(compare(a, deck(swapped(box=flat(3.0), mass=2.5e-6), thick, {101, 102})))
    assert "out_of_place" in codes(compare(a, deck(swapped(box=flat(5.0), mass=2.5e-6), .3, {101, 102})))


async def test_a_part_that_kept_its_pid_is_checked_for_place_and_mass():
    a = meta(PARTS, CONTACTS)
    keep = lambda box=CELL, mass=2.5e-5, extra=None: meta({**PARTS, 10: ("cell", box, 2.6e-9, 1500, mass), **(extra or {})}, CONTACTS)
    r = compare(a, keep(((20000, 20000, 2000), (60000, 80000, 6000)), 2.5e4))
    assert codes(r, "warn") == ["mass_shift", "out_of_place"] and r["replaced"]["kept"] == [10] and r["replaced"]["mass"] == [2.5e-5, 2.5e4]
    r = compare(a, keep(((61, 20, 2), (89, 80, 6))))                                                    # 원본 안에서 옮겨짐
    assert codes(r, "warn") == ["out_of_place"] and "10(cell)" in r["checks"][0]["message"]
    r = compare(a, keep(mass=2.5e-6, extra={101: ("jelly roll", CELL, 2.4e-9, 900, 2.2e-5)}))             # 껍데기만 남기고 속을 새로 넣음
    assert "mass_shift" not in codes(r) and r["replaced"]["mass"] == [2.5e-5, pytest.approx(2.45e-5)]


async def test_a_sum_with_unknown_parts_is_only_a_lower_bound():
    a = swapped()
    a["modelmeta"]["parts"][-1]["mass"] = None
    assert "mass_shift" not in codes(compare(a, meta(PARTS, CONTACTS)))                                  # 1.2e-5 + ? → 2.5e-5


async def test_an_inserted_contact_does_not_shift_the_pairs():
    parts = {i: (f"p{i}", ((i, 0, 0), (i + 1, 1, 1)), 1e-9, 100.0, 1e-9) for i in range(1, 9)}
    a = meta(parts, [(1, TIE, "", {1}, {2}), (2, TIE, "", {3}, {4}), (3, TIE, "", {5}, {6})])
    b = meta(parts, [(1, TIE, "", {7}, {8}), (2, TIE, "", {1}, {2}), (3, TIE, "", {3}, {4}), (4, TIE, "", {5}, {6})])
    for m in (a, b):                                                                                    # `_ID` 가 없는 접촉은 표에 번호가 없다
        for c in m["modelmeta"]["connectivity"]["single_surface"]:
            c["cid"] = None
    r = compare(a, b)["contacts"]
    assert r["same"] == 3 and r["changed"]["total"] == 0 and [c["slave"] for c in r["added"]["items"]] == [[7]]


async def test_parts_of_beams_are_named():
    a, b = meta(PARTS, CONTACTS, cards=(50, 51)), meta(PARTS, CONTACTS, cards=(51, 60, 61))
    for m, beams in ((a, (50, 51)), (b, (51, 60))):
        for p in m["modelmeta"]["modeling_recipe"]["parts"]:
            p["deck"]["section"] = "beam" if p["pid"] in beams else "solid"
    r = compare(a, b)
    assert r["verdict"] == "check" and [(c["code"], c["pids"]) for c in r["checks"]] == [("part_without_elements", [61]), ("line_part", [50]), ("line_part", [60])]


async def test_values_the_older_reader_left_blank_are_not_changes():
    old, new = meta(PARTS, CONTACTS), meta(PARTS, CONTACTS)
    old["modelmeta"]["parts"][0].update(n_node=None, mass=None)
    r = compare(old, new)
    assert r["parts"]["changed"]["items"][0]["changes"] == {"nodes": [None, 27], "mass": [None, 5.4e-5]}
    new["modelmeta"]["modeling_recipe"]["source"] = {"deck_by": "dynaforge@9"}
    assert compare(old, new)["parts"]["changed"]["total"] == 0


async def test_the_small_wordings():
    big = lambda n: {**(m := meta(PARTS, CONTACTS)), "modelmeta": {**m["modelmeta"], "parts": [{**p, "n_elems": n} for p in m["modelmeta"]["parts"]]}}
    assert compare(big(1_000_000), big(1_000_009))["parts"]["changed"]["total"] == 3                      # 수는 어림하지 않는다
    r = compare(meta(PARTS, CONTACTS), swapped(ref_dangling={"count": 0, "grade": "certain", "damaged": 2, "top": []}))
    assert "망가진 카드가 0건에서 2건으로 늘었습니다" in r["checks"][0]["message"] and "없는 것을" not in r["checks"][0]["message"]
    r = compare(meta(PARTS, CONTACTS), {"modelmeta": {"error": "=====\n KooRemapper 1.8\n" + "x" * 400 + "\n[ERROR] read failed: 줄 7\n"}})
    assert r["checks"][0]["message"].endswith("[ERROR] read failed: 줄 7")
    b = swapped()
    b["modelmeta"]["parts"][-1].update(mass=None, mass_reason="부피가 0 이다")
    assert any("부피가 0 이다" in c["message"] for c in compare(meta(PARTS, CONTACTS), b)["checks"])
    many = [(i, TIE, f"t{i}", {10}, {1}) for i in range(1, 41)]
    r = compare(meta(PARTS, many), swapped(contacts=many))
    assert codes(r).count("contact_side_empty") == 6 and "35개 더" in r["checks"][5]["message"]


async def test_a_half_fixed_unit_system_is_still_reported():
    """kg · mm · ms 로 적힌 부품의 밀도만 고치면 탄성계수가 GPa 로 남아 1,000배 무르다 — 처음 쓰는 AI 가 이 덱을 「이상 없음」 으로 받았다."""
    a = meta({**PARTS, 10: ("chip", CELL, 2.0e-9, 20000, 2.5e-5)}, CONTACTS)
    r = compare(a, swapped(rho=1.9e-6, e=22.0, mass=2.4e-2))
    line = next(c["message"] for c in r["checks"] if c["code"] == "density_unit")
    assert "GPa" in line and "함께" in line and "modulus_unit" not in codes(r)
    r = compare(a, swapped(rho=1.9e-9, e=22.0))                      # 밀도만 고친 덱
    assert codes(r, "warn") == ["modulus_unit"] and r["verdict"] == "check", r["checks"]
    assert codes(compare(a, swapped(rho=1.9e-9, e=22000.0)), "warn") == []
    # 금속의 밀도면 한 파트만 물러도 안다 — 고무 · 접착제는 말하지 않는다
    mixed = swapped()
    mixed["modelmeta"]["parts"][-1]["material"]["kfile"].update(rho=7.4e-9, E=45.0)
    r = compare(meta(PARTS, CONTACTS), mixed)
    assert codes(r, "warn") == ["modulus_unit"] and next(c["pids"] for c in r["checks"] if c["code"] == "modulus_unit") == [102]
    mixed["modelmeta"]["parts"][-1]["material"]["kfile"].update(rho=1.1e-9, E=1.0)
    assert codes(compare(meta(PARTS, CONTACTS), mixed), "warn") == []
    mixed["modelmeta"]["parts"][-1]["material"]["kfile"].update(rho=1.1329e-8, E=16000.0)      # 납
    assert codes(compare(meta(PARTS, CONTACTS), mixed), "warn") == []


async def test_a_part_that_sticks_out_of_the_model_is_named_with_the_side_and_the_distance():
    r = compare(meta(PARTS, CONTACTS), swapped(box=((20, -2, 2), (60, 58, 6))))
    line = next(c for c in r["checks"] if c["code"] == "sticks_out")
    assert "Y 아래쪽으로 2)" in line["message"] and line["pids"] == [101, 102] and r["verdict"] == "check", r["checks"]
    assert "sticks_out" not in codes(compare(meta(PARTS, CONTACTS), swapped(box=((20, -.1, 2), (60, 58, 6)))))
    # 셸은 기준면이 아랫면이면 두께만큼 나갈 수 있다
    b = swapped(box=((20, 20, 2), (60, 80, 6.3)))
    for p in b["modelmeta"]["parts"][2:]:
        p.update(elem_class="shell", thickness=.3)
    assert "sticks_out" not in codes(compare(meta(PARTS, CONTACTS), b))


async def test_a_file_included_twice_and_a_cut_off_deck_are_reported():
    base = meta(PARTS, CONTACTS, keyword_counts={"*PART": 3, "*END": 1})
    b = swapped(keyword_counts={"*PART": 3})
    b["modelmeta"]["include_closure"] = {"names": [{"name": "cell.k", "what": "followed"}, {"name": "cell.k", "what": "cycle"}], "not_followed": []}
    r = compare(base, b, newer=[("phone.k", "phone_1.k")])
    assert codes(r, "error") == ["include_repeated"] and codes(r, "warn") == ["newer_upload", "end_missing"], r["checks"]
    assert "phone.k → phone_1.k" in next(c["message"] for c in r["checks"] if c["code"] == "newer_upload")
    # 원본에도 있던 것은 말하지 않는다 · 훑기가 덱 끝까지 못 갔으면 *END 를 말하지 않는다
    base["modelmeta"]["include_closure"] = b["modelmeta"]["include_closure"]
    assert not {"include_repeated", "end_missing"} & set(codes(compare(base, {**b, "truncated_scan": True})))


async def test_a_new_part_without_elements_is_a_warning_and_the_emptied_old_part_is_not():
    """부품 파일의 꼬리(요소)가 잘리면 *PART 만 남는다 — 자리를 내준 옛 *PART(정상)와 갈라 말한다."""
    b = swapped()
    b["modelmeta"]["modeling_recipe"]["parts"] += [{"pid": 103, "deck": {"section": "solid"}}, {"pid": 104, "deck": {"section": "tshell"}}]
    r = compare(meta(PARTS, CONTACTS), b)
    rows = [(c["code"], c["pids"]) for c in r["checks"]]
    assert rows == [("part_without_elements", [103]), ("empty_part", [10]), ("empty_part", [104])] and r["verdict"] == "check", r["checks"]


async def test_a_kept_part_left_out_of_a_shared_contact_is_said():
    """접촉이 그대로 있어도 남은 파트가 그 세트에서 빠지면 그 파트는 아무것에도 닿지 않는다 — 묶는 접촉만 보던 자리다."""
    a = meta(PARTS, [(1, SELF, "all", {1, 2, 10}, set())])
    r = compare(a, swapped(contacts=[(1, SELF, "all", {1, 101, 102}, set())]))
    line = next(c for c in r["checks"] if c["code"] == "contact_lost")
    assert r["verdict"] == "check" and line["pids"] == [2] and "접촉 1(all)에서 빠졌습니다" in line["message"], r["checks"]
    # 다른 접촉으로 옮긴 파트는 빠진 것이 아니다 · 세트를 풀지 못한 접촉은 말하지 않는다
    assert not codes(compare(a, swapped(contacts=[(1, SELF, "all", {1, 101, 102}, set()), (5, SELF, "rails", {1, 2}, set())])), "warn")
    b = swapped(contacts=[(1, SELF, "all", {1, 101, 102}, set())])
    b["modelmeta"]["modeling_recipe"]["deck"]["unresolved"] = [{"what": "contact", "id": 1, "side": "slave"}]
    assert "contact_lost" not in codes(compare(a, b))


async def test_a_place_left_empty_is_said():
    """없어진 파트 자리에 아무것도 오지 않았다 — 요소 줄이 빠진 덱은 *PART 만 남는다."""
    a, b = meta(PARTS, CONTACTS), swapped()
    b["modelmeta"]["parts"] = [p for p in b["modelmeta"]["parts"] if p["pid"] != 2]                 # 레일의 요소가 빠졌다
    rows = {c["code"]: c for c in compare(a, b)["checks"]}
    assert rows["part_gone"]["pids"] == [2] and rows["empty_part"]["pids"] == [2, 10] and "새 부품으로 바꿔 넣었으면" in rows["empty_part"]["message"]
    r = compare(a, meta({i: p for i, p in PARTS.items() if i != 10}, [(1, SELF, "all", {1, 2}, set()), CONTACTS[2]]))       # 빼기만 했다
    assert r["verdict"] == "check" and codes(r, "warn") == ["part_gone"], r["checks"]
    # 두 파트를 하나로 합쳐도 자리를 이어받았으면 말하지 않는다
    two = {1: PARTS[1], 10: ("a", ((20, 20, 2), (40, 80, 6)), 2.6e-9, 1500, 1.2e-5), 11: ("b", ((40, 20, 2), (60, 80, 6)), 2.6e-9, 1500, 1.2e-5)}
    one = {1: PARTS[1], 10: ("a", CELL, 2.6e-9, 1500, 2.4e-5)}
    assert "part_gone" not in codes(compare(meta(two), meta(one)))


async def test_yield_stress_poisson_ratio_and_friction_are_compared():
    a, b = meta(PARTS, CONTACTS), meta(PARTS, CONTACTS)
    for m, sigy, nu in ((a, 200.0, .3), (b, .2, .45)):
        m["modelmeta"]["parts"][0]["material"]["kfile"].update(sigy=sigy, nu=nu)
    for m, fs in ((a, .2), (b, .9)):
        m["modelmeta"]["connectivity"]["single_surface"][0]["fs"] = fs
    r = compare(a, b)
    assert r["parts"]["changed"]["items"] == [{"pid": 1, "title": "base", "changes": {"poisson": [.3, .45], "yield": [200.0, .2]}}]
    assert codes(r, "warn") == ["modulus_unit"] and "항복응력" in r["checks"][0]["message"]
    [row] = r["contacts"]["changed"]["items"]
    assert row["friction"] == [.2, .9] and row["follows"] is None and "slave" not in row and r["contacts"]["same"] == 2
    # `_ID` 가 없는 접촉은 표에 번호가 없어 형으로 찾는다 — 같은 형이 둘이고 값이 갈리면 어느 것인지 모른다(예전엔 늘 모름이라 마찰이 바뀌어도 말이 없었다)
    single = [m["modelmeta"]["connectivity"]["single_surface"] for m in (a, b)]
    for rows in single:
        rows[0]["cid"] = None
    [row] = compare(a, b)["contacts"]["changed"]["items"]
    assert row["friction"] == [.2, .9]
    for rows in single:
        rows[1].update(cid=None, type=rows[0]["type"], fs=.5)
    assert compare(a, b)["contacts"]["changed"]["items"] == []


def layered(core=23.86, rho=1.712e-9, t=0.24, angle=0.0, plies=3, damp="0.1", materials=True) -> dict:
    """층 파트 2 와, 읽는 값이 밀도뿐인 직교 재질의 파트 1."""
    m = meta({1: ("sheet", BASE, 2.7e-9, None, 5.4e-5), 2: ("spreader", CELL, None, None, 1e-6)})["modelmeta"]
    m["parts"][0]["material"] = {"mid": 5, "kfile": {"keyword": "*MAT_ORTHOTROPIC_ELASTIC", "rho": 2.7e-9}}
    m["parts"][1] |= {"material": {"mid": 0, "kfile": {}}, "layers": [[11, 0.08, 0], [12, t, angle], [11, 0.08, 0]][:plies]}
    m["materials"] = {"5": {"keyword": "*MAT_ORTHOTROPIC_ELASTIC", "rho": 2.7e-9, "cards": ["2.7e-09,1000,2000,3000", f"{damp},0,0.3"]},
                      "11": {"keyword": "*MAT_ELASTIC_TITLE", "name": "wall", "rho": 8.9e-9, "E": 120000, "nu": 0.34, "cards": ["8.9e-09,120000,0.34"]},
                      "12": {"keyword": "*MAT_ELASTIC_TITLE", "name": "core", "rho": rho, "E": core, "nu": 0, "cards": [f"{rho},{core}"]}}
    if not materials:
        del m["materials"]
    return {"nodes": 100, "elements": 16, "modelmeta": m}


async def test_layers_and_every_material_field_are_compared():
    def changes(**kv):
        r = compare(layered(), layered(**kv))
        return {p["pid"]: p["changes"] for p in r["parts"]["changed"]["items"]}, r

    assert changes() == ({}, compare(layered(), layered()))
    assert changes(core=35.79)[0] == {2: {"layer.2.modulus": [23.86, 35.79]}}
    assert changes(t=0.3, angle=45.0)[0] == {2: {"layer.2.thickness": [0.24, 0.3], "layer.2.angle": [0.0, 45.0]}}
    assert changes(plies=2)[0] == {2: {"material": ["층 3개", "층 2개"]}}
    assert changes(damp="0.25")[0] == {1: {"material_card.2.1": [0.1, 0.25]}}          # 읽는 값(밀도)은 같고 다른 칸만 다르다
    assert compare(layered(damp="7.733-4"), layered(damp="7.733e-04"))["parts"]["changed"]["total"] == 0
    got, r = changes(rho=1.712e-6)                                                     # 층 하나만 kg/mm³ 로 적음
    assert "layer.2.density" in got[2] and codes(r, "warn") == ["density_unit"], r["checks"]
    many = layered()
    many["modelmeta"]["materials"]["5"]["cards"] = ["1,2,3,4,5,6,7,8"]
    cut = compare(layered(), many)["parts"]["changed"]["items"][0]["changes"]
    assert len(cut) == 7 and cut["more_cells"] == [None, 4], cut


async def test_a_stack_put_the_other_way_up_is_said():
    """첫 층이 셸의 아랫면이다(Vol_I 37-26). 같은 층을 뒤집어 쌓으면 두께와 질량이 그대로라 다른 줄에는 걸리지 않는다."""
    def stack(*layers, pid=2, **kv) -> dict:
        m = layered(**kv)
        m["modelmeta"]["materials"] |= {"13": {**m["modelmeta"]["materials"]["11"], "name": "copper"}}       # 값은 11 과 같고 이름만 다르다
        m["modelmeta"]["parts"][1] |= {"pid": pid, "layers": [list(x) for x in layers]}
        m["modelmeta"]["modeling_recipe"]["parts"][1]["pid"] = pid
        return m
    up, down = stack((11, .08, 0), (11, .08, 90), (12, .24, 0)), stack((12, .24, 0), (11, .08, 90), (11, .08, 0))
    r = compare(up, down)
    assert r["parts"]["changed"]["items"] == [{"pid": 2, "title": "spreader", "changes": {"layer_order": ["1 · 2 · 3", "3 · 2 · 1"]}}]
    assert codes(r, "warn") == ["layer_order"] and r["verdict"] == "check" and "2(spreader) 3 · 2 · 1" in r["checks"][0]["message"], r["checks"]
    # 차례만 다르고 뒤집은 것은 아니다 · 이름이 달라진 층은 그 칸도 말한다
    assert compare(up, stack((11, .08, 90), (11, .08, 0), (12, .24, 0)))["parts"]["changed"]["items"][0]["changes"] == {"layer_order": ["1 · 2 · 3", "2 · 1 · 3"]}
    assert compare(up, stack((12, .24, 0), (13, .08, 90), (11, .08, 0)))["parts"]["changed"]["items"][0]["changes"] == {
        "layer_order": ["1 · 2 · 3", "3 · 2 · 1"], "layer.2.name": ["wall", "copper"]}
    # 새 번호로 갈아 끼운 부품 — 없어진 파트와 자리가 겹치고 층이 같을 때 견준다
    r = compare(up, stack((12, .24, 0), (11, .08, 90), (11, .08, 0), pid=102))
    assert codes(r, "warn") == ["layer_order"] and r["checks"][0]["pids"] == [102], r["checks"]
    far = stack((12, .24, 0), (11, .08, 90), (11, .08, 0), pid=102)
    far["modelmeta"]["parts"][1] |= {"bbox_min": [70, 20, 2], "bbox_max": [90, 80, 6]}
    for same in (stack((11, .08, 0), (11, .08, 90), (12, .24, 0), pid=102), far, stack((12, .24, 0), (11, .08, 90), (11, .09, 0), pid=102)):
        assert "layer_order" not in codes(compare(up, same))
    # 앞뒤가 같은 적층은 뒤집어도 같다
    assert compare(layered(), layered())["parts"]["changed"]["total"] == 0 and codes(compare(layered(), stack((11, .08, 0), (12, .24, 0), (11, .08, 0)))) == []


def faced(m: dict, via: str = "part_set", **thick) -> dict:
    """파트마다 상자의 투영 면적(솔리드 — 한쪽 면)을 넣고, 접촉의 두 쪽을 가리킨 꼴을 적는다."""
    for p in m["modelmeta"]["parts"]:
        x, y, z = (b - a for a, b in zip(p["bbox_min"], p["bbox_max"]))
        p["proj"] = {"x": y * z, "y": x * z, "z": x * y}
    for p in m["modelmeta"]["modeling_recipe"]["parts"]:
        for c in p["deck"]["contacts"]:
            c["via"] = via
    return m


async def test_the_area_held_by_a_tied_contact_is_compared():
    def tie(*boxes, slave=None, via="part_set", base=BASE) -> dict:
        parts = {1: ("base", base, *PARTS[1][2:]), 2: PARTS[2]} | {101 + k: (f"new {k}", b, 2.6e-9, 1500, 2.5e-5 / len(boxes)) for k, b in enumerate(boxes)}
        new = {101 + k for k in range(len(boxes))}
        return faced(meta(parts, [(1, SELF, "all", {1, 2, *new}, set()), (2, TIE, "cell to base", slave or new, {1}), CONTACTS[2]], cards=(10,)), via)

    def area(b, a=None):
        r = compare(a or faced(meta(PARTS, CONTACTS)), b)
        return next((c.get("area") for c in r["contacts"]["changed"]["items"] if c["id"] == 2), None), [(c["level"], c["message"]) for c in r["checks"] if c["code"] == "tied_area"]

    assert area(tie(CELL)) == (None, [])                                                            # 같은 자리 · 같은 크기
    assert area(tie(((20, 20, 2), (40, 80, 6)), ((40, 20, 2), (60, 80, 6)))) == (None, [])          # 둘로 나눠도 넓이는 같다
    assert area(tie(((20, 20, 2), (60, 80, 3)), ((20, 20, 3), (60, 80, 6)))) == (None, [])          # 위층은 바닥에 닿지 않는다
    lap = tie(((20, 20, 2), (60, 80, 6)), ((20, 20, 2), (60, 80, 5)), ((20, 20, 2), (60, 80, 4)), base=((30, 30, 0), (50, 60, 2)))
    assert area(lap)[0] == [2400, 600]                                                              # 같은 높이에서 겹친 셋을 세 번 세지 않는다
    assert area(tie(((20, 20, 2), (50, 80, 6)))) == ([2400, 1800], [])                              # 두 배 안쪽은 접촉 줄에만
    got, [(level, text)] = area(tie(((20, 20, 2), (35, 80, 6))))
    assert got == [2400, 900] and level == "info" and "접촉 2(cell to base) 2400 → 900" in text
    # 파트가 그대로여도 크기가 바뀌었으면 말한다
    small = faced(meta({**PARTS, 10: ("cell", ((20, 20, 2), (35, 80, 6)), 2.6e-9, 1500, 2.5e-5)}, CONTACTS))
    assert area(small)[0] == [2400, 900]
    # 두 방향으로 떨어진 두 쪽은 묶일 수 없다 — 세그먼트 세트로 적었어도 파트가 떨어져 있으면 마찬가지다
    aside = dict(base=((85, 0, 0), (100, 100, 1.5)))
    for via in ("part_set", "segment_set"):
        got, [(level, text)] = area(tie(CELL, via=via, **aside), faced(meta(PARTS, CONTACTS), via))
        assert level == "warn" and "접촉 2(cell to base)." in text and got == ([2400, 0] if via == "part_set" else None), (got, text)
    assert area(tie(CELL, **aside), tie(CELL, **aside))[1] == []                                    # 원본도 그랬다
    lost = tie(CELL, **aside)
    lost["modelmeta"]["modeling_recipe"]["deck"]["unresolved"].append({"what": "contact", "id": 2, "side": "slave", "why": "세트가 없다"})
    assert area(lost)[1] == [] and area(tie(CELL, slave={1}, **aside))[1] == []                     # 못 푼 면이 있다 · 한 파트가 저와 묶였다
    # 셀 수 없으면 말하지 않는다 — 면의 일부만 적은 접촉 · 서로 파고든 상자 · 투영 면적을 재지 못한 파트
    half = ((20, 20, 2), (35, 80, 6))
    assert area(tie(half, via="segment_set"), faced(meta(PARTS, CONTACTS), "segment_set")) == (None, [])
    assert area(tie(((20, 20, 1), (35, 80, 6)))) == (None, [])
    blank = tie(half)
    blank["modelmeta"]["parts"][-1]["proj"] = None
    assert area(blank) == (None, []) and area(tie(half), meta(PARTS, CONTACTS)) == (None, [])


async def test_the_plane_the_shell_contact_is_measured_from_is_compared(tmp_path):
    """`*CONTROL_SHELL` 셋째 카드의 셋째 칸(CNTCO · Vol_I 12-510 ~ 512) — 카드가 있어도 종류만 세면 값이 바뀐 것을 모른다."""
    from app.runner.kfile_inspect import shell_contact_plane

    r = compare(meta(PARTS, CONTACTS), swapped(), cntco=(1, 0))
    assert codes(r, "warn") == ["contact_plane"] and "CNTCO 1 → 0" in r["checks"][0]["message"], r["checks"]
    for more in (dict(cntco=(1, 1)), dict(cntco=(None, 1)), dict(cntco=(0, None)), dict(cntco=(0, 1), missing_a=["x.k"]), dict(cntco=(0, 1), missing_b=["x.k"]), {}):
        assert "contact_plane" not in codes(compare(meta(PARTS, CONTACTS), swapped(), **more)), more

    def read(*texts) -> int | None:
        files = []
        for n, text in enumerate(texts):
            (f := tmp_path / f"{n}.k").write_text(text)
            files.append((f, text.upper().count("*CONTROL_SHELL")))
        return shell_contact_plane(files)
    one, two = "        20         2\n", "         1\n"
    card = lambda v: "*CONTROL_SHELL\n" + one + two + f"         0         0{v:>10}\n"
    wide = lambda v, kw="*CONTROL_SHELL": f"{kw}\n{20:20d}{2:20d}\n{1:20d}\n{0:20d}{0:20d}{v:>20}{7:20d}\n"
    assert read("*KEYWORD\n" + card(1) + "*END\n") == 1
    assert read("*KEYWORD\n*control_shell\n$ a\n" + one + "$ b\n" + two + "$ c\n0,0,3\n*END\n") == 3                 # 주석 · 쉼표 · 작은 글자
    assert read("*KEYWORD\n*CONTROL_SHELL\n" + one + "*NODE\n         0         0         2\n") == 0                    # 셋째 카드가 없다
    assert read("*KEYWORD\n" + card("")) == 0 and read("*KEYWORD\n") == 0
    assert read("*KEYWORD LONG=Y\n" + wide(2)) == 2 and read("*KEYWORD\n" + wide(2, "*CONTROL_SHELL +")) == 2 and read("*KEYWORD\n" + wide(2, "*CONTROL_SHELL+")) == 2
    assert read("*KEYWORD LONG=S\n" + card(1)) == 1 and read("*KEYWORD long = yes\n" + card(1).replace("SHELL", "SHELL -")) == 1
    assert read("*KEYWORD LONG=Y\n*INCLUDE\nb.k\n", wide(4)) == 4 and read("*KEYWORD\n*INCLUDE\nb.k\n", "*KEYWORD LONG=Y\n" + wide(4)) == 4
    assert read("*KEYWORD\n" + card(1) + card(1)) == 1 and read("*KEYWORD\n" + card(1), card(2)) is None                # 두 장이 다르면 모른다
    assert read("*KEYWORD\n" + card("&plane")) is None and read("*KEYWORD\n*END\n" + card(1)) == 0
    assert shell_contact_plane([(tmp_path / "gone.k", 1)]) is None


async def test_the_plane_set_on_a_contact_card_is_compared():
    """접촉마다의 SHLOFF(선택 카드 G · Vol_I 11-122) — 표에는 0 이 아닐 때만 있다. 그 칸을 읽지 않은 예전 판의 메타에는 shloff_read 가 없어 0 과 가른다."""
    def run(x, y, *, row=1, no_id=(), read=(True, True), **more):
        decks = meta(PARTS, CONTACTS), meta(PARTS, CONTACTS)
        for m, v, k in zip(decks, (x, y), read):
            conn = m["modelmeta"]["connectivity"]
            conn.update({"shloff_read": True} if k else {})
            conn["single_surface"][row].update({} if v == 0 else {"shloff": v})
            for i in no_id:
                conn["single_surface"][i]["cid"] = None
        r = compare(*decks, **more)
        said = [c["message"] for c in r["checks"] if c["code"] == "contact_plane"]
        return [c["shloff"] for c in r["contacts"]["changed"]["items"] if "shloff" in c], said

    for x, y in ((1, 0), (0, 1)):
        rows, said = run(x, y)
        assert rows == [[x, y]] and len(said) == 1 and f"SHLOFF, 접촉 2(cell to base) {x} → {y}" in said[0], (rows, said)
    assert run(1, 0, no_id=(1,))[0] == [[1, 0]]                                        # `_ID` 가 없는 접촉은 형으로 찾는다
    assert run(1, 0, no_id=(1, 2)) == ([], [])                                         # 같은 형이 둘이고 값이 갈리면 어느 것인지 모른다
    assert run(1, 1) == run(0, 0) == ([], [])
    for read in ((False, True), (True, False), (False, False)):                       # 예전 판이 잰 메타 — 없는 칸은 0 이 아니라 모름이다
        assert run(1, 0, read=read) == ([], []) and run(0, 1, read=read) == ([], []) and run(0, 0, read=read) == ([], []), read
    assert run(None, 0) == run(1, None) == ([], [])                                    # `&변수` 나 자리를 모르는 형
    for k in (1, 3):                                                                   # CNTCO 1 · 3 이면 0 도 기준면이라 접촉면은 그대로다
        assert run(1, 0, cntco=(k, k)) == ([[1, 0]], [])
    assert len(run(1, 0, cntco=(2, 2))[1]) == len(run(1, 0, cntco=(1, None))[1]) == 1
    assert ["CNTCO" in m.split(".")[0] for m in run(1, 0, cntco=(0, 1))[1]] == [True]  # 그 접촉은 그대로이고 CNTCO 줄만 남는다


async def test_a_file_read_before_the_material_table_is_not_called_equal():
    r = compare(layered(materials=False), layered(core=35.79))
    assert codes(r) == ["materials_not_compared"] and "원본" in r["checks"][0]["message"] and r["verdict"] == "ok", r["checks"]


async def test_a_reused_part_number_is_an_error():
    b = swapped()
    b["modelmeta"]["duplicate_parts"] = [2]
    r = compare(meta(PARTS, CONTACTS), b)
    assert r["verdict"] == "broken" and codes(r, "error") == ["part_duplicate"] and r["checks"][0]["pids"] == [2]
    old = copy.deepcopy(b)
    assert "part_duplicate" not in codes(compare(old, b))


async def test_card_kinds_that_disappeared_are_named():
    """하중 · 구속 · 해석 설정 · 집중 질량은 파트 표에 없다 — 종류째 없어졌으면 말한다. 부품과 함께 바뀌는 재질 · 섹션 카드는 뺀다."""
    base = meta(PARTS, CONTACTS, keyword_counts={"*INITIAL_VELOCITY_GENERATION": 1, "*ELEMENT_MASS": 1, "*CONTROL_TERMINATION": 1, "*MAT_ELASTIC": 3, "*END": 1})
    b = swapped(keyword_counts={"*CONTROL_TERMINATION": 1, "*INITIAL_STRESS_SOLID": 1, "*END": 1})
    r = compare(base, b)
    assert codes(r, "warn") == ["card_gone"] and "*ELEMENT_MASS, *INITIAL_VELOCITY_GENERATION." in r["checks"][0]["message"], r["checks"]
    # 이름만 다른 같은 종류 · 인클루드로 옮긴 카드 · 앞부분만 센 파일은 말하지 않는다
    assert "card_gone" not in codes(compare(base, b, cards_b={"*INITIAL_VELOCITY": 1, "*ELEMENT_MASS_PART": 1, "*CONTROL_TERMINATION": 1}))
    assert "card_gone" not in codes(compare(base, {**b, "truncated_scan": True}))
    assert "card_gone" in codes(compare(base, {**b, "truncated_scan": True, "keyword_counts_whole": True}))


async def test_a_part_fragment_is_named_instead_of_compared():
    """부품 앱의 조각을 덱과 견주면 없어진 파트 수백 개를 늘어놓지 않고 place_fragment 를 말한다. 덱을 고쳐 온 것이면 그대로 견준다."""
    base = meta(PARTS, CONTACTS, keyword_counts={"*CONTROL_TERMINATION": 1, "*INITIAL_VELOCITY_GENERATION": 1, "*MAT_ELASTIC": 3, "*END": 1})
    one = {1: PARTS[1]}
    piece = meta(one, [], keyword_counts={"*MAT_ELASTIC": 1, "*SET_SEGMENT_TITLE": 2, "*END": 1})
    r = compare(base, piece)
    assert codes(r) == ["part_fragment"] and r["verdict"] == "check" and "place_fragment" in r["checks"][0]["message"] and r["totals"] is None, r
    assert "part_fragment" not in codes(compare(base, meta(one, [], keyword_counts={"*CONTROL_TERMINATION": 1, "*END": 1})))
    assert "part_fragment" not in codes(compare(base, meta(PARTS, CONTACTS, keyword_counts={"*MAT_ELASTIC": 3, "*END": 1})))
    assert "part_fragment" not in codes(compare(piece, piece))


async def test_a_cut_off_include_is_said_only_when_something_else_shows_it():
    """인클루드는 *END 없이도 바르다."""
    a, b = meta(PARTS, CONTACTS), swapped()
    assert "end_missing" not in codes(compare(a, b, no_end=[("cell.k", True)]))
    assert "줄바꿈 없이" in next(c["message"] for c in compare(a, b, no_end=[("cell.k", False)])["checks"] if c["code"] == "end_missing")
    b["modelmeta"]["orphan_nodes"] = 16
    assert "cell.k" in next(c["message"] for c in compare(a, b, no_end=[("cell.k", True)])["checks"] if c["code"] == "end_missing")


async def test_a_cut_contact_table_does_not_invent_renamed_contacts():
    a, b = meta(PARTS, CONTACTS), meta(PARTS, CONTACTS)
    b["modelmeta"]["connectivity"].update(single_surface=[], edges_truncated=True)
    r = compare(a, b)
    assert r["contacts"]["changed"]["total"] == 0 and r["contacts"]["same"] == 3 and codes(r) == ["contacts_partial"], r["contacts"]


async def test_a_deck_of_beams_says_why_it_cannot_be_compared():
    m = {"modelmeta": {"parts": [], "modeling_recipe": {"parts": [{"pid": 5, "deck": {"section": "beam"}}], "deck": {"unresolved": []}}}}
    assert "빔 · 스프링" in compare(m, m)["checks"][0]["message"]


async def test_big_files_are_counted_to_their_end(tmp_path):
    """앞 8 MB 만 세면 뒤에 있는 하중 · 해석 설정 · *END 가 없는 덱으로 보인다."""
    from app.runner.kfile_inspect import _scan_keywords
    f = tmp_path / "big.k"
    text = "*KEYWORD\n*TITLE\n a\n" + "$ pad\n  *PART\n* x\n" * 40 + "*CONTROL_TERMINATION\n 1.0\n*NODE\n*NODE\n*END\n"
    f.write_text(text)
    small, big = _scan_keywords(f), _scan_keywords(f, max_bytes=60)
    assert big["keyword_counts"] == small["keyword_counts"] == {"*KEYWORD": 1, "*TITLE": 1, "*CONTROL_TERMINATION": 1, "*NODE": 2, "*END": 1}
    assert big["truncated_scan"] and not small["truncated_scan"] and big["final_newline"] and big["keyword_counts_whole"]
    f.write_text(text.rstrip("\n"))
    assert not _scan_keywords(f, max_bytes=60)["final_newline"]


async def test_the_address_of_the_item_takes_no_control_characters():
    from pydantic import ValidationError

    from app.modules.sessions.schemas import AppOrigin
    assert AppOrigin(session_id="S", app="A", url="https://x/y").url == "https://x/y"
    with pytest.raises(ValidationError):
        AppOrigin(session_id="S", app="A", url="https://x/\x00")


# ── REST ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def brick(pid, box, first) -> tuple[str, str]:
    (x0, y0, z0), (x1, y1, z1) = box
    pts = [(x, y, z) for z in (z0, z1) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    nodes = "".join(f"{first + i:8d}{x:16.4f}{y:16.4f}{z:16.4f}\n" for i, (x, y, z) in enumerate(pts))
    return nodes, f"{first:8d}{pid:8d}" + "".join(f"{first + i:8d}" for i in range(8)) + "\n"


def cards(pids, rho=2.7e-9) -> str:
    return "".join(f"*PART\npart {i}\n{i:10d}{i:10d}{i:10d}\n*SECTION_SOLID\n{i:10d}{1:10d}\n*MAT_ELASTIC\n{i:10d}{rho:10.3e}{70000.0:10.1f}{0.3:10.2f}\n" for i in pids)


def deck(parts: dict, *, ties=(), include=(), rho=2.7e-9) -> bytes:
    mesh = [brick(i, b, 100 * i + 1) for i, b in parts.items()]
    text = "*KEYWORD\n" + cards(parts, rho) + "*CONTACT_AUTOMATIC_SINGLE_SURFACE_ID\n         1all\n" + "         0         0         5         0\n" + "\n" * 2
    text += "".join(f"*CONTACT_TIED_SURFACE_TO_SURFACE_OFFSET_ID\n{c:10d}tie\n{s:10d}{m:10d}         3         3\n\n\n" for c, s, m in ties)
    text += "*NODE\n" + "".join(n for n, _ in mesh) + "*ELEMENT_SOLID\n" + "".join(e for _, e in mesh)
    return (text + "".join(f"*INCLUDE\n{n}\n" for n in include) + "*END\n").encode()


ONE = {1: ((0, 0, 0), (100, 100, 2)), 10: ((20, 20, 2), (60, 80, 6))}


async def up(c, u, sid, *files):
    r = await c.post(f"/api/v1/sessions/{sid}/files", files=[("files", f) for f in files], headers=auth(u))
    assert r.status_code == 201, r.text
    return {f["filename"]: f for f in r.json()["data"]}


async def new(c, u, name, **more):
    r = await c.post("/api/v1/sessions", json={"name": name, **more}, headers=auth(u))
    assert r.status_code == 201, r.text
    return r.json()["data"]


async def test_a_returned_deck_is_compared_with_its_source_in_one_call(db):
    u, other = await make_user(db, "G1"), await make_user(db, "G2")
    try:
        async with client() as c:
            src = await new(c, u, "phone")
            took = await up(c, u, src["id"], ("phone.k", deck(ONE, ties=[(2, 10, 1)])))
            origin = {"session_id": src["id"], "app": "BatteryForge", "app_version": "abc123", "item": "job-7", "url": "/apps/batteryforge/#7", "actor": "ai",
                      "files": [{"filename": "phone.k", "sha256": took["phone.k"]["sha256"]}], "notes": ["접촉 2의 slave 를 새 파트로 옮김"]}
            ret = await new(c, u, "phone + cell", visibility="private", derived_from=origin)
            assert ret["derived_from"]["kind"] == "app" and "by" not in ret["derived_from"] and "files" not in ret["derived_from"]
            cell = {i: ((20, 20, 2 * k), (60, 80, 2 * k + 2)) for k, i in ((1, 101), (2, 102))}
            sub = deck(cell).replace(b"*CONTACT_AUTOMATIC_SINGLE_SURFACE_ID\n         1all\n         0         0         5         0\n\n\n", b"")
            main = deck({1: ONE[1]}, ties=[(2, 101, 1), (3, 101, 102)], include=["parts/cell.k"])
            await up(c, u, ret["id"], ("phone.k", main), ("parts/cell.k", sub))      # 한 요청이면 순서가 상관없다

            d = (await c.get(f"/api/v1/sessions/{ret['id']}", headers=auth(u))).json()["data"]
            assert d["main_deck"]["filename"] == "phone.k" and d["main_deck"]["parts"] == 3 and d["top_decks"] == ["phone.k"]
            assert d["derived_from"]["notes"] == origin["notes"] and d["derived_from"]["files"] == origin["files"] and "by" not in d["derived_from"]
            row = next(s for s in (await c.get("/api/v1/sessions", params={"q": "phone + cell"}, headers=auth(u))).json()["data"]["items"] if s["id"] == ret["id"])
            assert row["main_deck"] == d["main_deck"] and "notes" not in row["derived_from"] and row["derived_from"]["app"] == "BatteryForge"
            inc = (await c.get(f"/api/v1/sessions/{ret['id']}/includes", headers=auth(u))).json()["data"]
            assert inc["ok"] and {(f["filename"], f["role"]) for f in inc["files"]} == {("phone.k", "main"), ("parts/cell.k", "include")}
            assert all(len(f["sha256"]) == 64 and f["size_bytes"] for f in inc["files"])

            r = await c.post("/api/v1/deck-compare", json={"b": {"session_id": ret["id"]}}, headers=auth(u))
            assert r.status_code == 200, r.text
            r = r.json()["data"]
            assert r["a"] == {"session_id": src["id"], "session_name": "phone", "file_id": took["phone.k"]["id"], "filename": "phone.k"}
            assert r["verdict"] == "ok" and not r["checks"], r["checks"]
            assert [p["pid"] for p in r["parts"]["added"]["items"]] == [101, 102] and [p["pid"] for p in r["parts"]["removed"]["items"]] == [10]
            assert r["replaced"]["mass"][0] == pytest.approx(r["replaced"]["mass"][1], rel=1e-5)

            # 계보 — 앞 세션의 파생 목록에 앱 이름이 보이고, 머리로 세지 않는다
            kids = (await c.get(f"/api/v1/sessions/{src['id']}/lineage", params={"view": "children"}, headers=auth(u))).json()["data"]
            assert kids["children_total"] == 1 and {k: kids["children"]["items"][0][k] for k in ("kind", "app", "item", "head", "job_state")} == \
                {"kind": "app", "app": "BatteryForge", "item": "job-7", "head": False, "job_state": None}
            line = (await c.get(f"/api/v1/sessions/{ret['id']}/lineage", headers=auth(u))).json()["data"]
            assert line["derived_from"]["session_id"] == src["id"] and line["job"] is None and line["summary"] is None and line["head_session_id"] is None

            # 가져간 뒤 원본이 바뀌면 말한다. 남이 볼 수 없는 세션은 견줄 수 없다
            assert (await c.patch(f"/api/v1/sessions/{src['id']}/parts/1", json={"file_id": took["phone.k"]["id"], "title": "renamed"}, headers=auth(u))).status_code == 200
            again = (await c.post("/api/v1/deck-compare", json={"b": {"session_id": ret["id"]}}, headers=auth(u))).json()["data"]
            assert "source_changed" in [k["code"] for k in again["checks"]] and again["parts"]["changed"]["items"][0]["changes"]["title"] == ["renamed", "part 1"]
            assert (await c.post("/api/v1/deck-compare", json={"b": {"session_id": ret["id"]}}, headers=auth(other))).status_code == 404
    finally:
        await drop(u, other)


async def test_wrong_asks_are_told_which_field_and_how(db):
    u, other = await make_user(db, "G1"), await make_user(db, "G2")
    try:
        async with client() as c:
            hidden = await new(c, other, "theirs", visibility="private")
            r = await c.post("/api/v1/sessions", json={"name": "x", "derived_from": {"session_id": hidden["id"], "app": "A"}}, headers=auth(u))
            assert r.status_code == 422 and "derived_from.session_id" in r.text
            s = await new(c, u, "two decks")
            for bad in ({"url": "javascript:alert(1)"}, {"url": "//evil.example/x"}, {"url": "/\\evil.example/x"}, {"actor": "robot"}, {"files": [{"filename": "a.k", "sha256": "zz"}]}, {"notes": ["가" * 301]}, {"nope": 1}):
                r = await c.post("/api/v1/sessions", json={"name": "x", "derived_from": {"session_id": s["id"], "app": "A", **bad}}, headers=auth(u))
                assert r.status_code == 422, bad
            r = await c.post("/api/v1/deck-compare", json={"a": {"session_id": s["id"]}, "b": {"session_id": s["id"]}}, headers=auth(u))
            assert r.status_code == 422 and "올라온 덱이 없습니다" in r.text
            got = await up(c, u, s["id"], ("one.k", deck(ONE)), ("two.k", deck(ONE)), ("lost.k", deck(ONE, include=["gone.k"])))
            d = (await c.get(f"/api/v1/sessions/{s['id']}", headers=auth(u))).json()["data"]
            assert d["main_deck"] is None and d["top_decks"] == ["one.k", "two.k", "lost.k"]
            pick = lambda n: {"session_id": s["id"], "file_id": got[n]["id"]}
            r = await c.post("/api/v1/deck-compare", json={"a": pick("one.k"), "b": {"session_id": s["id"]}}, headers=auth(u))
            assert r.status_code == 422 and "b: " in r.text and "one.k" in r.text and str(got["two.k"]["id"]) in r.text
            # 앱이 참고용 덱도 같이 올린 세션 — 원본의 주 덱과 이름이 같은 덱을 고르고, 같은 이름이 없으면 후보를 말한다
            ret = await new(c, u, "returned", derived_from={"session_id": s["id"], "app": "A"})
            back = await up(c, u, ret["id"], ("flat.k", deck(ONE)), ("two.k", deck(ONE)))
            r = (await c.post("/api/v1/deck-compare", json={"a": pick("two.k"), "b": {"session_id": ret["id"]}}, headers=auth(u))).json()["data"]
            assert r["b"]["file_id"] == back["two.k"]["id"]
            r = await c.post("/api/v1/deck-compare", json={"a": pick("one.k"), "b": {"session_id": ret["id"]}}, headers=auth(u))
            assert r.status_code == 422 and "flat.k" in r.text, r.text
            # 양쪽 다 후보가 여럿이면 이름이 하나만 겹칠 때 그 짝이고, 겹치는 이름이 없으면 후보를 말한다
            r = (await c.post("/api/v1/deck-compare", json={"b": {"session_id": ret["id"]}}, headers=auth(u))).json()["data"]
            assert (r["a"]["file_id"], r["b"]["file_id"]) == (got["two.k"]["id"], back["two.k"]["id"])
            odd = await new(c, u, "no shared name", derived_from={"session_id": s["id"], "app": "A"})
            await up(c, u, odd["id"], ("p.k", deck(ONE)), ("q.k", deck(ONE)))
            r = await c.post("/api/v1/deck-compare", json={"b": {"session_id": odd["id"]}}, headers=auth(u))
            assert r.status_code == 422 and "lost.k" in r.text, r.text
            # 후보는 요소가 많은 차례다 — 콘솔이 먼저 보이는 덱이 맨 앞이라, 부르는 쪽이 다시 고를 때 같은 덱을 고른다
            await up(c, u, odd["id"], ("big.k", deck({**ONE, 20: ((0, 0, 20), (10, 10, 22))})))
            r = await c.post("/api/v1/deck-compare", json={"a": pick("one.k"), "b": {"session_id": odd["id"]}}, headers=auth(u))
            assert r.status_code == 422 and r.text.index("big.k, 요소 ") < r.text.index("p.k") < r.text.index("q.k"), r.text
            r = await c.post("/api/v1/deck-compare", json={"b": pick("two.k")}, headers=auth(u))
            assert r.status_code == 422 and "계보" in r.text
            r = (await c.post("/api/v1/deck-compare", json={"a": pick("one.k"), "b": pick("two.k")}, headers=auth(u))).json()["data"]
            assert r["verdict"] == "ok" and [k["code"] for k in r["checks"]] == ["same_file"]
            r = (await c.post("/api/v1/deck-compare", json={"a": pick("one.k"), "b": pick("lost.k")}, headers=auth(u))).json()["data"]
            assert r["verdict"] == "broken" and r["checks"][0]["code"] == "include_missing" and "gone.k" in r["checks"][0]["message"]
            assert (await c.post("/api/v1/deck-compare", json={"a": pick("one.k"), "b": {"session_id": s["id"], "file_id": 999999999}}, headers=auth(u))).status_code == 404
    finally:
        await drop(u, other)


async def test_a_part_behind_a_transform_include_is_said_not_missed(db):
    """방열 앱의 안내대로 `*INCLUDE_TRANSFORM` 으로 넣은 부품 — 바이너리가 그 카드를 따라가지 않으므로 못 봤다고 말하고, 그 파일을 주 덱으로 세지 않는다."""
    u = await make_user(db, "G1")
    try:
        async with client() as c:
            src = await new(c, u, "phone")
            await up(c, u, src["id"], ("phone.k", deck(ONE)))
            card = b"*INCLUDE_TRANSFORM\nvc.k\n    900000    900000    900000    900000    900000    900000    900000\n    900000\n       1.0       1.0       1.0                   1\n         0\n*END\n"
            main = deck({1: ONE[1]}).replace(b"*END\n", card)
            ret = await new(c, u, "phone + vc", derived_from={"session_id": src["id"], "app": "ThermalForge"})
            await up(c, u, ret["id"], ("phone.k", main))
            inc = (await c.get(f"/api/v1/sessions/{ret['id']}/includes", headers=auth(u))).json()["data"]
            assert not inc["ok"] and inc["missing_by_file"]["phone.k"]["missing"] == ["vc.k"]
            r = (await c.post("/api/v1/deck-compare", json={"b": {"session_id": ret["id"]}}, headers=auth(u))).json()["data"]
            assert r["verdict"] == "broken" and [k["code"] for k in r["checks"][:2]] == ["include_missing", "include_not_read"]

            await up(c, u, ret["id"], ("vc.k", deck({2: ONE[10]})))
            inc = (await c.get(f"/api/v1/sessions/{ret['id']}/includes", headers=auth(u))).json()["data"]
            assert inc["ok"] and {(f["filename"], f["role"]) for f in inc["files"]} == {("phone.k", "main"), ("vc.k", "include")}
            row = next(s for s in (await c.get("/api/v1/sessions", params={"q": "phone + vc"}, headers=auth(u))).json()["data"]["items"] if s["id"] == ret["id"])
            assert row["main_deck"]["filename"] == "phone.k"
            r = (await c.post("/api/v1/deck-compare", json={"b": {"session_id": ret["id"]}}, headers=auth(u))).json()["data"]
            assert r["verdict"] == "check" and "include_not_read" in [k["code"] for k in r["checks"]] and "vc.k" in r["checks"][0]["message"]
            # 원본에도 있던 카드면 참고로만 말한다
            same = (await c.post("/api/v1/deck-compare", json={"a": {"session_id": ret["id"]}, "b": {"session_id": ret["id"]}}, headers=auth(u))).json()["data"]
            assert same["verdict"] == "ok" and [(k["level"], k["code"]) for k in same["checks"]] == [("info", "include_not_read"), ("info", "same_file")]
    finally:
        await drop(u)


async def test_an_apply_job_run_by_hand_does_not_move_an_app_session(db):
    """부품 앱이 돌려준 세션에서 사용자가 적용 잡을 돌려도 그 산출이 입력 덱으로 올라가지 않는다(이월 파생의 걸음이 아니다)."""
    from types import SimpleNamespace
    from app.modules.sessions import derive as D
    assert await D.apply_job(None, SimpleNamespace(id="x", derived_from={"kind": "app", "session_id": "y"})) is None


async def test_an_include_the_reader_could_not_open_is_missing(db):
    """이름의 끝만 같은 파일은 덱이 부르는 파일이 아니다 — 폴더가 다르거나, 올릴 때 이름이 바뀐(공백 · 한글 → _) 파일."""
    u = await make_user(db, "G1")
    try:
        async with client() as c:
            src = await new(c, u, "phone")
            await up(c, u, src["id"], ("phone.k", deck(ONE)))
            cell = deck({101: ONE[10]})
            for name, sent in (("parts/cell.k", "cell.k"), ("my cell.k", "my cell.k"), ("셀.k", "셀.k")):
                ret = await new(c, u, "back", derived_from={"session_id": src["id"], "app": "A"})
                await up(c, u, ret["id"], ("phone.k", deck({1: ONE[1]}, include=[name])), (sent, cell))
                inc = (await c.get(f"/api/v1/sessions/{ret['id']}/includes", headers=auth(u))).json()["data"]
                assert not inc["ok"] and len(inc["missing_by_file"]["phone.k"]["missing"]) == 1, (name, inc)
                r = (await c.post("/api/v1/deck-compare", json={"b": {"session_id": ret["id"]}}, headers=auth(u))).json()["data"]
                assert r["verdict"] == "broken" and [k["code"] for k in r["checks"] if k["level"] == "error"] == ["include_missing"], (name, r["checks"])
                assert ("영문과 숫자" in r["checks"][0]["message"]) is (name != "parts/cell.k")
            # 여러 겹 — 안쪽 파일이 바깥 폴더의 파일을 불러도, 주 덱이 다 읽었으면 빠진 것이 없다
            ret = await new(c, u, "nested", derived_from={"session_id": src["id"], "app": "A"})
            await up(c, u, ret["id"], ("phone.k", deck({1: ONE[1]}, include=["parts/mid.k"])), ("parts/mid.k", b"*KEYWORD\n*INCLUDE\nleaf.k\n*END\n"), ("leaf.k", cell))
            d = (await c.get(f"/api/v1/sessions/{ret['id']}", headers=auth(u))).json()["data"]
            main = next(f for f in d["files"] if f["filename"] == "phone.k")["meta"]
            inc = (await c.get(f"/api/v1/sessions/{ret['id']}/includes", headers=auth(u))).json()["data"]
            assert main["parts"] == 2 and inc["ok"] is True, (main["parts"], main["modelmeta"]["include_closure"], inc)
            # 같은 이름을 두 파일이 불러도 한 번만 센다
            ret = await new(c, u, "twice", derived_from={"session_id": src["id"], "app": "A"})
            await up(c, u, ret["id"], ("phone.k", deck({1: ONE[1]}, include=["mid.k"])), ("mid.k", b"*KEYWORD\n*INCLUDE\nleaf.k\n*END\n"))
            r = (await c.post("/api/v1/deck-compare", json={"b": {"session_id": ret["id"]}}, headers=auth(u))).json()["data"]
            assert "파일 1개를" in r["checks"][0]["message"] and r["checks"][0]["message"].count("leaf.k") == 1
    finally:
        await drop(u)


async def test_elements_whose_nodes_were_not_moved_break_the_returned_deck(db):
    u = await make_user(db, "G1")
    try:
        async with client() as c:
            src = await new(c, u, "phone")
            await up(c, u, src["id"], ("phone.k", deck(ONE)))
            body = deck({1: ONE[1], 101: ONE[10]}).decode().splitlines(keepends=True)
            ret = await new(c, u, "back", derived_from={"session_id": src["id"], "app": "A"})
            await up(c, u, ret["id"], ("phone.k", "".join(x for x in body if not (x.startswith("   10104") and "." in x)).encode()))
            r = (await c.post("/api/v1/deck-compare", json={"b": {"session_id": ret["id"]}}, headers=auth(u))).json()["data"]
            assert r["verdict"] == "broken" and "mesh_invalid" in [k["code"] for k in r["checks"]], r["checks"]
            assert "요소 10101 → 절점 10104" in r["checks"][0]["message"]
    finally:
        await drop(u)


async def test_the_source_deck_that_changed_after_it_was_taken_is_still_the_source(db):
    """가져간 뒤 주 덱이 바뀌면 sha256 이 맞는 것은 안 바뀐 인클루드뿐이다 — 그 조각을 원본으로 고르지 않는다."""
    u = await make_user(db, "G1")
    try:
        async with client() as c:
            src = await new(c, u, "phone")
            took = await up(c, u, src["id"], ("phone.k", deck({1: ONE[1]}, include=["battery.k"])), ("battery.k", deck({10: ONE[10]})))
            files = [{"filename": n, "sha256": f["sha256"]} for n, f in took.items()]
            ret = await new(c, u, "back", derived_from={"session_id": src["id"], "app": "A", "files": files})
            await up(c, u, ret["id"], ("phone.k", deck({1: ONE[1]}, include=["battery.k"])), ("battery.k", deck({101: ONE[10]})))
            await c.patch(f"/api/v1/sessions/{src['id']}/parts/1", json={"file_id": took["phone.k"]["id"], "title": "renamed"}, headers=auth(u))
            r = (await c.post("/api/v1/deck-compare", json={"b": {"session_id": ret["id"]}}, headers=auth(u))).json()["data"]
            assert r["a"]["filename"] == "phone.k" and r["totals"]["parts"] == [2, 2] and [k["code"] for k in r["checks"] if k["level"] == "warn"] == ["source_changed"]
    finally:
        await drop(u)


async def test_a_returned_session_is_not_opened_wider_than_its_source(db):
    u, mate = await make_user(db, "G1"), await make_user(db, "G1")
    try:
        async with client() as c:
            made = {}
            for level in ("private", "team", "department", "company"):
                src = await new(c, u, level, visibility=level)
                made[level] = await new(c, u, "back", derived_from={"session_id": src["id"], "app": "A"})
            assert {k: v["visibility"] for k, v in made.items()} == {"private": "private", "team": "team", "department": "department", "company": "department"}
            assert (await c.get(f"/api/v1/sessions/{made['private']['id']}", headers=auth(mate))).status_code == 404
            src = await new(c, u, "s", visibility="private")
            assert (await new(c, u, "back", visibility="department", derived_from={"session_id": src["id"], "app": "A"}))["visibility"] == "department"   # 적으면 적은 대로
            for bad in ({"app": "  "}, {"app": "A\u0000"}, {"session_id": "a\u0000b"}, {"notes": ["x\u0000"]}, {"files": [{"filename": "a\u0000.k", "sha256": "0" * 64}]}):
                r = await c.post("/api/v1/sessions", json={"name": "x", "derived_from": {"session_id": src["id"], "app": "A", **bad}}, headers=auth(u))
                assert r.status_code == 422, bad
            assert (await c.post("/api/v1/deck-compare", json={"b": {"session_id": "a\u0000b"}}, headers=auth(u))).status_code == 422
    finally:
        await drop(u, mate)


async def test_a_file_uploaded_again_under_the_same_name_is_not_compared_in_silence(db):
    """같은 이름은 `_1` 이 붙고 덱은 옛 파일을 계속 부른다 — 고친 파일을 올리고도 옛 값을 보게 된다."""
    u = await make_user(db, "G1")
    try:
        async with client() as c:
            src = await new(c, u, "src")
            await up(c, u, src["id"], ("phone.k", deck(ONE)))
            ret = await new(c, u, "ret", derived_from={"session_id": src["id"], "app": "A"})
            cell = {101: ONE[10]}
            await up(c, u, ret["id"], ("phone.k", deck({1: ONE[1]}, include=["cell.k"])), ("cell.k", deck(cell)))
            ask = {"b": {"session_id": ret["id"]}}
            line = lambda d: next((k["message"] for k in d["checks"] if k["code"] == "newer_upload"), None)
            assert line((await c.post("/api/v1/deck-compare", json=ask, headers=auth(u))).json()["data"]) is None
            await up(c, u, ret["id"], ("cell.k", deck(cell)))                                       # 같은 내용이면 말하지 않는다
            assert line((await c.post("/api/v1/deck-compare", json=ask, headers=auth(u))).json()["data"]) is None
            await up(c, u, ret["id"], ("cell.k", deck(cell, rho=2.6e-9)))
            assert "cell.k → cell_2.k" in line((await c.post("/api/v1/deck-compare", json=ask, headers=auth(u))).json()["data"])
            # 원본 세션이 지워졌으면 그렇게 말한다
            assert (await c.delete(f"/api/v1/sessions/{src['id']}", headers=auth(u))).status_code in (200, 204)
            r = await c.post("/api/v1/deck-compare", json=ask, headers=auth(u))
            assert r.status_code == 404 and "계보에 적힌 원본" in r.json()["message"]
    finally:
        await drop(u)


async def test_a_truncated_part_file_and_a_lost_load_are_said_over_rest(db):
    u = await make_user(db, "G1")
    try:
        async with client() as c:
            src = await new(c, u, "src")
            load = b"*INITIAL_VELOCITY_GENERATION\n         1         2       0.0       0.0       0.0   -4900.0\n\n"
            await up(c, u, src["id"], ("phone.k", deck(ONE).replace(b"*NODE\n", load + b"*NODE\n", 1)))
            cell = deck({101: ONE[10], 102: ((60, 20, 2), (70, 80, 6))})
            main = deck({1: ONE[1]}, include=["cell.k"])
            ask = lambda sid: c.post("/api/v1/deck-compare", json={"b": {"session_id": sid}}, headers=auth(u))

            async def back(cell_bytes, main_bytes):
                ret = await new(c, u, "ret", derived_from={"session_id": src["id"], "app": "A"})
                await up(c, u, ret["id"], ("phone.k", main_bytes), ("cell.k", cell_bytes))
                return {k["code"]: k["message"] for k in (await ask(ret["id"])).json()["data"]["checks"]}
            whole = main.replace(b"*NODE\n", load + b"*NODE\n", 1)
            assert not {"end_missing", "card_gone"} & set(await back(cell, whole))
            assert not {"end_missing", "card_gone"} & set(await back(cell + load.replace(b"4900", b"1000"), main))       # 인클루드로 옮긴 하중
            assert "*INITIAL_VELOCITY_GENERATION" in (await back(cell, main))["card_gone"]
            cut = cell[:cell.rindex(b"\n", 0, cell.rindex(b"\n*END"))] + b"\n"                                           # 마지막 요소 줄과 *END 가 없다
            assert "cell.k" in (await back(cut, whole))["end_missing"]
    finally:
        await drop(u)


def sheet(pid: int, first: int, *layers) -> str:
    """층 셸 한 장(*PART_COMPOSITE) — layers 는 아랫면부터 (재질, 두께)."""
    rows = "".join(f"{m:10d}{t:10.3f}{0.0:10.1f}{0:10d}" + ("\n" if k % 2 or k + 1 == len(layers) else "") for k, (m, t) in enumerate(layers))
    pts = ((20, 20), (60, 20), (60, 80), (20, 80))
    return (f"*PART_COMPOSITE\nsheet {pid}\n{pid:10d}{2:10d}\n{rows}*NODE\n" + "".join(f"{first + i:8d}{x:16.4f}{y:16.4f}{8.0:16.4f}\n" for i, (x, y) in enumerate(pts))
            + f"*ELEMENT_SHELL\n{first:8d}{pid:8d}" + "".join(f"{first + i:8d}" for i in range(4)) + "\n")


async def test_a_turned_stack_a_smaller_joint_and_another_contact_plane_are_said_over_rest(db):
    """바이너리가 잰 투영 면적 · 층 표와, 인클루드에 든 `*CONTROL_SHELL` 의 값으로 — 세 가지 다 키워드 수와 질량으로는 보이지 않는다."""
    mats = f"*MAT_ELASTIC\n{31:10d}{8.9e-9:10.3e}{120000.0:10.1f}{0.34:10.2f}\n*MAT_ELASTIC\n{32:10d}{1.4e-9:10.3e}{3000.0:10.1f}{0.34:10.2f}\n"
    shell = lambda v: f"*KEYWORD\n*CONTROL_SHELL\n$ WRPANG\n        20         2\n         1\n         0         0{v:10d}\n*END\n".encode()
    whole = lambda parts, ties, extra: deck(parts, ties=ties, include=["control.k"]).replace(b"*END\n", (mats + extra).encode() + b"*END\n")
    u = await make_user(db, "G1")
    try:
        async with client() as c:
            src = await new(c, u, "src")
            await up(c, u, src["id"], ("phone.k", whole(ONE, [(2, 10, 1)], sheet(20, 9001, (31, .02), (32, .08)))), ("control.k", shell(1)))

            async def back(box, *layers, plane=1):
                ret = await new(c, u, "ret", derived_from={"session_id": src["id"], "app": "A"})
                await up(c, u, ret["id"], ("phone.k", whole({1: ONE[1], 101: box}, [(2, 101, 1)], sheet(120, 9001, *layers))), ("control.k", shell(plane)))
                r = (await c.post("/api/v1/deck-compare", json={"b": {"session_id": ret["id"]}}, headers=auth(u))).json()["data"]
                return r, {k["code"]: k["level"] for k in r["checks"] if k["code"] in ("layer_order", "tied_area", "contact_plane")}
            assert (await back(ONE[10], (31, .02), (32, .08)))[1] == {}
            r, said = await back(((20, 20, 2), (35, 80, 6)), (32, .08), (31, .02), plane=0)
            assert said == {"layer_order": "warn", "contact_plane": "warn", "tied_area": "info"} and r["verdict"] == "check", r["checks"]
            assert next(x["area"] for x in r["contacts"]["changed"]["items"] if x["id"] == 2) == [2400, 900]
    finally:
        await drop(u)


async def test_the_plane_set_on_a_contact_card_is_read_from_the_deck(db):
    """바이너리가 선택 카드 G 의 SHLOFF 를 접촉 표에 싣는다 — 카드 A ~ F 는 빈 줄이다."""
    plane = lambda v: deck(ONE, ties=[(2, 10, 1)]).replace(b"*NODE\n", b"\n" * 6 + b"%10d%10d\n*NODE\n" % (0, v), 1)
    u = await make_user(db, "G1")
    try:
        async with client() as c:
            s = await new(c, u, "s")
            got = await up(c, u, s["id"], ("a.k", plane(1)), ("b.k", plane(0)))
            of = lambda n: {"session_id": s["id"], "file_id": got[n]["id"]}
            r = (await c.post("/api/v1/deck-compare", json={"a": of("a.k"), "b": of("b.k")}, headers=auth(u))).json()["data"]
            assert [x["shloff"] for x in r["contacts"]["changed"]["items"]] == [[1, 0]] and [k["code"] for k in r["checks"]] == ["contact_plane"], r["checks"]
    finally:
        await drop(u)


async def test_a_job_is_not_blocked_by_a_file_behind_a_transform_include(db):
    """오퍼레이션은 `*INCLUDE_TRANSFORM` 을 그대로 두고 돈다 — 그 안에서 빠진 파일로 잡을 막지 않는다."""
    from types import SimpleNamespace

    from app.modules.sessions.services import pulled_in
    row = lambda i, n, inc=(), far=(): SimpleNamespace(id=i, filename=n, kind="input", meta={
        "includes": list(inc), "modelmeta": {"include_closure": {"not_followed": [{"keyword": "*INCLUDE_TRANSFORM", "name": x} for x in far]}}})
    files = [row(1, "phone.k", ["a.k"], ["part.k"]), row(2, "a.k"), row(3, "part.k", ["gone.k"])]
    assert pulled_in(files, "phone.k") == {"phone.k", "a.k", "part.k"} and pulled_in(files, "phone.k", unread=False) == {"phone.k", "a.k"}


async def test_the_part_count_of_the_main_deck_is_the_one_the_comparison_shows(db):
    """층 파트(*PART_COMPOSITE)를 세고 요소 없는 *PART 는 뺀다 — 세션 목록 · 세션 · 덱 비교가 같은 수를 말한다."""
    from types import SimpleNamespace

    from app.modules.sessions.services import deck_row
    m = {"parts": 1, **swapped()}
    f = SimpleNamespace(id=1, filename="phone.k", kind="input", meta=m)
    assert deck_row([f])["main_deck"]["parts"] == 4 == compare(meta(PARTS, CONTACTS), m)["totals"]["parts"][1]
    assert deck_row([SimpleNamespace(id=1, filename="phone.k", kind="input", meta={"parts": 7, "elements": 1})])["main_deck"]["parts"] == 7
    u = await make_user(db, "G1")
    try:
        async with client() as c:
            s = await new(c, u, "spare part")
            await up(c, u, s["id"], ("phone.k", deck(ONE).replace(b"*NODE\n", cards([77]).encode() + b"*NODE\n", 1)))      # 요소 없는 *PART 하나
            d = (await c.get(f"/api/v1/sessions/{s['id']}", headers=auth(u))).json()["data"]
            row = next(x for x in (await c.get("/api/v1/sessions", params={"q": "spare part"}, headers=auth(u))).json()["data"]["items"] if x["id"] == s["id"])
            table = d["files"][0]["meta"]["modelmeta"]["parts"]
            assert row["main_deck"]["parts"] == d["main_deck"]["parts"] == len(table) == 2 == d["files"][0]["meta"]["parts"]     # info 도 같은 수를 센다(12-26 — 전에는 3)
    finally:
        await drop(u)
