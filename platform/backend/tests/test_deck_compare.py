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
        "parts": rows, "connectivity": {"single_surface": single, "contact_edges": []}, "orphan_nodes": 0, "element_id_collisions": 0,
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
            for body in ({"a": pick("one.k"), "b": {"session_id": ret["id"]}}, {"b": {"session_id": ret["id"]}}):
                r = await c.post("/api/v1/deck-compare", json=body, headers=auth(u))
                assert r.status_code == 422 and ("flat.k" if "a" in body else "lost.k") in r.text, r.text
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
