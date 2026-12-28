# 자리마다 부품 앱의 상세를 켠 덱 — 구성(setconfig/1)과 묶음(setdetail/1)으로 새 세션에 짓고, 기록(setdeck/1)을 두고 잇는다
"""규격 HWAXPortal docs/forge-cad/contract.md(0.3.9) 7절과 9절의 덱 쪽 시험. 계획 docs/01-plan/features/setdeck-1228.plan.md.

덱과 조각은 회귀 시험(tools/regress/test_place_fragment*.py)의 것을 쓴다. 잡은 실제 바이너리로 `_execute` 를 직접 돌린다.
"""
from __future__ import annotations

import asyncio
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.models import Job, Session, SessionFile
from app.runner.kfile_inspect import inspect_kfile
from app.shared import storage
import app.runner.catalog  # noqa: F401  (kooremapper_core 를 sys.path 에 넣는다)
from kooremapper_core import setdeck as core
from tests import pressfit_samples as S
from tests.test_derive_carryover import _call, _drop, _files, _prior, _run_job, _user

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools" / "regress"))
import test_place_fragment as T  # noqa: E402
import test_place_fragment_slots as TS  # noqa: E402

pytestmark = pytest.mark.asyncio(loop_scope="session")
sha = lambda b: hashlib.sha256(b).hexdigest()
text = lambda lines: ("\n".join(lines) + "\n").encode()
PHONE = text(TS.phone())
CHIP = text(TS.FRAG)                                              # 원점이 바닥 가운데 · 파트 1(chip 1) · 2(chip 2)
LEFT, RIGHT = "/phone/set.step/frame/left", "/phone/set.step/frame/right"
AT = {LEFT: (6, 4, 1), RIGHT: (14, 4, 1)}
PIDS = {LEFT: 40, RIGHT: 41}
GROUPS = ["body", "cover"]


def seat(x, y, z):
    return [1, 0, 0, x, 0, 1, 0, y, 0, 0, 1, z, 0, 0, 0, 1]


def bundle(item="chip-7", version=3, levels=("full",), groups=GROUPS, deck=CHIP, frame="own", deck_frame=None, units="ton-mm-s", state="installed",
           bad_sha=False, decks=None, edit=None, **row):
    doc = {"schema": "setdetail/1", "made_by": {"app": "interconnect_forge", "commit": "c0"}, "part": {"item": item, "version": version, "name": "chip"},
           "slot": None, "state": state, "formed": {"how": ["bent"], "shape": True, "stress": False}, "frame": frame, "units": "mm",
           "step": {"file": "detail.step", "sha256": sha(b"step")}, "groups": [],
           "bodies": [{"name": "die", "group": "body", "body_uid": "uid-die"}, {"name": "lid", "group": "cover", "body_uid": "uid-lid"}],
           "decks": decks if decks is not None else [
               {"level": v, "file": f"detail_{v}.k", "extra_file": None, "sha256": "0" * 64 if bad_sha else sha(deck), "units": units, "frame": deck_frame or frame,
                "placement": None, "groups": list(groups), "parts": [{"pid": 1, "body": "die"}, {"pid": 2, "body": "lid"}], "connect": [], **row} for v in levels],
           "dropped": [], "assumptions": []}
    if edit:
        edit(doc)
    raw = json.dumps(doc).encode()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("setdetail.json", raw)
        z.writestr("detail.step", b"step")
        for d in doc["decks"]:
            z.writestr(d["file"], deck)
    return buf.getvalue(), sha(raw), item, version


def slot(path, pack=None, use="detail", status="ok", pids=None, shared=(), groups=GROUPS, placement=None, why=None, **detail):
    row = {"slot": path, "rel": path.split("/", 2)[2], "use": use, "deck_pids": [PIDS[path]] if pids is None else pids, "deck_pids_why": why,
           "deck_pids_shared_with": None if shared is None else list(shared), "status": status, "wanted_groups": None, "newer": None}
    if pack:
        row["detail"] = {"app": "interconnect_forge", "item": pack[2], "version": pack[3], "sha256": pack[1], "step_sha256": sha(b"step"), "groups": list(groups),
                         "placement": placement or seat(*AT[path]), "bodies": [], **detail}
    return row


def config(*slots, name="칩 넣음", deck=PHONE, **kw):
    return json.dumps({"schema": "setconfig/1", "id": "cfg-1", "project": "prj-1", "revision": "R2", "name": name, "shape_key": "s", "choice_key": "k1",
                       "deck_sha256": sha(deck) if deck else None, "slots": list(slots), "built": {"state": "none"}, **kw}).encode()


async def ask(u, sid, conf, *packs, choices=None, **data):
    files = [("config", ("setconfig.json", conf, "application/json"))] + [("bundles", (f"b{i}.zip", p[0], "application/zip")) for i, p in enumerate(packs)]
    if choices is not None:
        data["choices"] = json.dumps(choices)
    r = await _call(u, "POST", f"/sessions/{sid}/set-deck", files=files, data=data)
    return r, (r.json().get("data") or {})


async def made(db, u, sid, conf, *packs, **kw):
    """짓고 잡까지 돌린 뒤의 (응답, 켠 덱의 바이트, 기록)."""
    r, got = await ask(u, sid, conf, *packs, **kw)
    assert r.status_code == 201, r.text
    await _run_job(got["job_id"])
    await fresh(db)
    job = await db.get(Job, got["job_id"])
    assert job.status == "succeeded", job.error_summary
    files = await _files(db, got["session_id"])
    read = lambda n: storage.abs_path(files[n].rel_path).read_bytes()
    assert {n for n, f in files.items() if f.kind == "input"} == {"phone_on.k", "phone_on.setdeck.json"}, {n: f.kind for n, f in files.items()}
    return got, read("phone_on.k"), json.loads(read("phone_on.setdeck.json"))


async def fresh(db):
    """러너가 다른 DB 세션에서 바꾼 행을 다시 읽는다 — 시험이 들고 있는 행을 만료시키면 async 밖에서 못 읽는다."""
    for row in list(db.identity_map.values()):
        await db.refresh(row)


async def _count(db, u):
    return (await db.execute(select(func.count()).select_from(Session).where(Session.user_id == u.id))).scalar_one()


async def seeded(db, u, files=None, **kw):
    """파일을 바로 심은 세션 — 올릴 때 재는 메타도 잰다."""
    base = await _prior(db, u, files or [("phone.k", PHONE)], **kw)
    for f in (await _files(db, base.id)).values():
        f.meta = inspect_kfile(storage.abs_path(f.rel_path))
    await db.commit()
    return base


async def with_phone(db, files=None, **kw):
    u = await _user(db)
    return u, await seeded(db, u, files, **kw)


# ── 끄기 · 켜기 ───────────────────────────────────────────────────────────

async def test_nothing_switched_on_gives_the_original_deck_and_no_new_session(db):
    u, base = await with_phone(db)
    try:
        pack = bundle()
        for conf in (config(), config(slot(LEFT, use="original")), config(slot(LEFT, pack, use="original"))):
            r, got = await ask(u, base.id, conf)
            assert r.status_code == 200 and got["state"] == "off" and got["session_id"] == base.id and got["created"] is False, r.text
            f = await db.get(SessionFile, got["file_id"])
            assert storage.abs_path(f.rel_path).read_bytes() == PHONE
        assert await _count(db, u) == 1
        assert (await _call(u, "GET", f"/sessions/{base.id}/set-deck")).json()["data"]["state"] == "none"
    finally:
        await _drop([u])


async def test_one_of_two_slots_changes_only_that_slot_and_leaves_a_record(db):
    u, base = await with_phone(db)
    try:
        pack = bundle()
        before = {n: (f.sha256, f.kind) for n, f in (await _files(db, base.id)).items()}
        got, deck, rec = await made(db, u, base.id, config(slot(LEFT, pack), slot(RIGHT, use="original")), pack)
        assert got["state"] == "final" and [s["slot"] for s in got["on"]] == [LEFT] and got["cad_only"] == [] == got["refit"]
        for pid in (1, 41):                                                     # 바닥판과 끈 자리의 요소 · 절점 줄
            assert TS.lines_of(deck, pid) == TS.lines_of(PHONE, pid) and TS.lines_of(deck, pid)
        assert not TS.lines_of(deck, 40)
        assert {n: (f.sha256, f.kind) for n, f in (await _files(db, base.id)).items()} == before
        assert rec["schema"] == "setdeck/1" and rec["later"] == [] and rec["config"] == {"id": "cfg-1", "project": "prj-1", "revision": "R2", "name": "칩 넣음", "choice_key": "k1"}
        assert rec["base"] == {"files": [{"file": "phone.k", "sha256": sha(PHONE)}]} and rec["deck"] == {"files": [{"file": "phone_on.k", "sha256": sha(deck)}]}
        s, = rec["slots"]
        assert (s["slot"], s["rel"], s["app"], s["item"], s["version"], s["level"], s["groups"]) == (LEFT, "set.step/frame/left", "interconnect_forge", "chip-7", 3, "full", GROUPS)
        assert s["deck_sha256"] == sha(CHIP) and s["pids_out"] == [{"pid": 40, "name": "holder"}]
        assert s["pids_in"] == [{"pid": 42, "name": "chip 1", "body": "die", "body_uid": "uid-die"}, {"pid": 43, "name": "chip 2", "body": "lid", "body_uid": "uid-lid"}]
        assert {"id": 11, "title": "holder on plate", "keyword": "*CONTACT_TIED_SURFACE_TO_SURFACE_ID"} in s["contacts"]
        assert any(x["id"] == 50 for x in s["sets"])
        assert s["mass_delta_g"] == pytest.approx((32 * 8.9e-9 - 32 * 7.8e-9) * 1e6, rel=1e-4)
        # 새 세션 — 계보와 보기
        new = await db.get(Session, got["session_id"])
        d = new.derived_from
        assert d["kind"] == "setdeck" and d["session_id"] == base.id and d["files"] == [{"filename": "phone.k", "sha256": sha(PHONE)}]
        assert (new.task_key, new.dev_rev, new.visibility, new.linked_cad) == (base.task_key, base.dev_rev, base.visibility, base.linked_cad)
        look = (await _call(u, "GET", f"/sessions/{new.id}/set-deck")).json()["data"]
        assert look["state"] == "on" and look["record"] == rec and look["base_session_id"] == base.id and look["job"]["state"] == "done"
        line = (await _call(u, "GET", f"/sessions/{new.id}/lineage")).json()["data"]
        assert line["derived_from"]["kind"] == "setdeck" and line["job"]["state"] == "done" and line["head_session_id"] is None
    finally:
        await _drop([u])


async def test_off_and_on_again_gives_the_same_session_and_the_same_bytes(db):
    u, base = await with_phone(db)
    try:
        pack = bundle()
        both = config(slot(RIGHT, pack), slot(LEFT, pack))
        got, deck, rec = await made(db, u, base.id, both, pack)
        assert [s["slot"] for s in rec["slots"]] == [LEFT, RIGHT] and [p["pid"] for s in rec["slots"] for p in s["pids_in"]] == [42, 43, 44, 45]
        assert (await ask(u, base.id, config(slot(LEFT, use="original"))))[1]["state"] == "off"
        r, again = await ask(u, base.id, config(slot(LEFT, pack), slot(RIGHT, pack)), pack)       # 적은 차례가 달라도 path 의 차례로 넣는다
        assert r.status_code == 200 and again["session_id"] == got["session_id"] and again["created"] is False
        # 켠 덱의 세션을 주어도 그 원본에서 짓는다
        r, on = await ask(u, got["session_id"], both, pack)
        assert on["session_id"] == got["session_id"] and on["base_session_id"] == base.id
        # 지은 세션을 지우고 다시 지어도 바이트까지 같다
        assert (await _call(u, "DELETE", f"/sessions/{got['session_id']}")).status_code == 200
        await fresh(db)
        _, deck2, rec2 = await made(db, u, base.id, both, pack)
        assert deck2 == deck and rec2 == rec
        # 조각만 다시 낸 묶음이면 새로 짓는다 — choice_key 는 그대로다
        other = bundle(deck=CHIP.replace(b"120000.", b"110000."))
        r, new = await ask(u, base.id, config(slot(LEFT, other), slot(RIGHT, other)), other)
        assert r.status_code == 201, r.text
    finally:
        await _drop([u])


async def test_renaming_the_project_keeps_the_choice(db):
    u, base = await with_phone(db)
    try:
        pack = bundle()
        first = config(slot(LEFT, pack, pids=[], shared=None))
        _, got = await ask(u, base.id, first, pack, choices={"slots": {LEFT: {"pids": [40], "alone": True}}})
        renamed = slot(LEFT, pack, pids=[], shared=None) | {"slot": LEFT.replace("/phone/", "/phone B/")}
        r, again = await ask(u, base.id, config(renamed), pack)
        assert r.status_code == 200 and again["session_id"] == got["session_id"], r.text
    finally:
        await _drop([u])


# ── 덱에 넣지 못한 자리 ─────────────────────────────────────────────────────

async def test_slots_that_cannot_enter_the_deck_keep_the_original_mesh_with_a_reason(db):
    u, base = await with_phone(db)
    try:
        pack, bare, other = bundle(), bundle(item="bare", decks=[]), bundle(item="other", groups=["body"])
        got, deck, rec = await made(db, u, base.id, config(slot(LEFT, pack), slot(RIGHT, bare)), pack, bare)
        assert got["state"] == "draft" and rec["cad_only"][0]["slot"] == RIGHT and "내지 않았습니다" in rec["cad_only"][0]["why"] and rec["cad_only"][0]["groups"] == GROUPS
        assert TS.lines_of(deck, 41) == TS.lines_of(PHONE, 41)
        _, got = await ask(u, base.id, config(slot(LEFT, other)), other)                         # 고른 묶음과 조각의 묶음이 다르다 — 몸체를 골라 빼지 않는다
        assert got["state"] == "off" and "고른 묶음" in got["cad_only"][0]["why"], got
        for status in ("refit", "moved"):
            _, got = await ask(u, base.id, config(slot(LEFT, pack, status=status)))              # 묶음이 없어도 된다
            assert got["state"] == "off" and got["refit"] == [{"slot": LEFT, "status": status}]
        got, _, rec = await made(db, u, base.id, config(slot(LEFT, pack, status="waiting"), slot(RIGHT, pack, status="refit")), pack)
        assert rec["refit"] == [RIGHT] and [s["slot"] for s in rec["slots"]] == [LEFT] and got["state"] == "draft"
        lost = bundle(item="lost", edit=lambda d: d["decks"][0].update(frame="world"))
        _, got = await ask(u, base.id, config(slot(LEFT, lost)), lost)                           # STEP 은 부품 좌표인데 덱은 세트 좌표 · 처음 자리를 모른다
        assert got["state"] == "off" and "놓을 자리" in got["cad_only"][0]["why"]
    finally:
        await _drop([u])


async def test_refusals_say_which_slot_and_build_nothing(db):
    u, base = await with_phone(db)
    try:
        pack = bundle()
        flat, inch, broken = bundle(state="flat"), bundle(units="lbf-in-s"), bundle(bad_sha=True)
        mirror = seat(6, 4, 1)
        mirror[0] = -1
        big = [2 * v if i % 5 == 0 and i < 11 else v for i, v in enumerate(seat(6, 4, 1))]
        for conf, packs, code, word in (
                (config(slot(LEFT, flat)), [flat], 400, "not_installed"), (config(slot(LEFT, inch)), [inch], 400, "bad_units"),
                (config(slot(LEFT, broken)), [broken], 400, "bundle_mismatch"), (config(slot(LEFT, pack)), [], 400, "bundle_mismatch"),
                (config(slot(LEFT, pack[:1] + ("f" * 64,) + pack[2:])), [pack], 400, "bundle_mismatch"),
                (config(slot(LEFT, pack, placement=mirror)), [pack], 400, "mirrored"), (config(slot(LEFT, pack, placement=big)), [pack], 400, "bad_placement"),
                (config(slot(LEFT, pack, shared=[RIGHT])), [pack], 409, "pid_shared"),                                     # 상세가 없는 자리와 나눠 쓴다
                (config(slot(LEFT, pack), slot(RIGHT, use="original", pids=[40])), [pack], 409, "pid_shared"),
                (config(slot(LEFT, pack, pids=[77])), [pack], 422, "bad_choice"),
                (b"{}", [], 400, "unreadable"), (config(slot(LEFT, pack), slot(LEFT, pack)), [pack], 400, "unreadable"),
                (config(slot(LEFT, pack, status="odd")), [pack], 400, "unreadable"), (config(slot(LEFT, pack)), [(b"not a zip",)], 400, "unreadable")):
            r, got = await ask(u, base.id, conf, *packs)
            assert r.status_code == code and got["error"] == word, (word, r.text)
        assert await _count(db, u) == 1
    finally:
        await _drop([u])


async def test_a_bundle_of_another_place_fails_with_the_name_of_the_slot(db):
    u, base = await with_phone(db)
    try:
        pack = bundle()
        _, got = await ask(u, base.id, config(slot(LEFT, pack, placement=seat(600, 4, 1))), pack)
        await _run_job(got["job_id"])
        await fresh(db)
        look = (await _call(u, "GET", f"/sessions/{got['session_id']}/set-deck")).json()["data"]
        assert look["state"] == "failed" and LEFT in look["job"]["detail"] and "만나지 않는다" in look["job"]["detail"], look
        assert "phone_on.k" not in await _files(db, got["session_id"])
        r, again = await ask(u, base.id, config(slot(LEFT, pack, placement=seat(600, 4, 1))), pack)     # 실패한 것은 다시 짓는다
        assert r.status_code == 201 and again["session_id"] != got["session_id"]
    finally:
        await _drop([u])


# ── 사람이 고르는 것 ────────────────────────────────────────────────────────

async def test_what_the_configuration_does_not_say_is_asked_once(db):
    u, base = await with_phone(db)
    try:
        pack = bundle(levels=("full", "coarse"))
        conf = config(slot(LEFT, pack, pids=[], shared=None, why="덱의 파트를 가르지 못함"))
        r, got = await ask(u, base.id, conf, pack)
        assert r.status_code == 422 and got["error"] == "choice_needed"
        assert [(n["slot"], n["what"], n["options"]) for n in got["needs"]] == [(LEFT, "level", ["full", "coarse"]), (LEFT, "pids", None)] and "가르지 못함" in got["needs"][1]["why"]
        r, got = await ask(u, base.id, conf, pack, choices={"slots": {LEFT: {"level": "coarse", "pids": [40]}}})
        assert r.status_code == 422 and [n["what"] for n in got["needs"]] == ["alone"]
        r, got = await ask(u, base.id, conf, pack, choices={"slots": {LEFT: {"level": "coarse", "pids": [40], "alone": True}}})
        assert r.status_code == 201 and got["on"][0]["level"] == "coarse" and got["on"][0]["pids"] == [40]
        r, again = await ask(u, base.id, conf, pack)                                           # 한 번 고른 것은 다음에도 쓴다
        assert r.status_code == 200 and again["session_id"] == got["session_id"]
        for bad in ({"slots": {LEFT: {"level": "none"}}}, {"slots": {"/x": {"level": "full"}}}, {"slots": {LEFT: {"pids": [7]}}}):
            r, got = await ask(u, base.id, conf, pack, choices=bad)
            assert r.status_code == 422 and got["error"] == "bad_choice", r.text
        assert (await ask(u, base.id, conf, pack, choices={"slot": 1}))[0].status_code == 422
    finally:
        await _drop([u])


async def test_numbers_read_from_another_deck_or_not_fully_checked_are_not_trusted(db):
    u, base = await with_phone(db)
    try:
        pack = bundle()
        r, got = await ask(u, base.id, config(slot(LEFT, pack), deck=b"another deck"), pack)
        assert r.status_code == 422 and [n["what"] for n in got["needs"]] == ["pids"] and "다른 덱" in got["needs"][0]["why"]
        for kw in ({"shared": None}, {"why": "일부만 찾음"}):
            r, got = await ask(u, base.id, config(slot(LEFT, pack, **kw)), pack)
            assert r.status_code == 422 and [(n["what"], n["pids"]) for n in got["needs"]] == [("alone", [40])], r.text
    finally:
        await _drop([u])


async def test_units_are_read_from_the_densities_or_asked(db):
    odd = PHONE.replace(b"2.7e-9", b"2.7e-6")                                                  # 바닥판만 kg/mm³ 크기
    u, base = await with_phone(db, [("phone.k", odd)])
    try:
        pack, kg = bundle(), bundle(item="kg", deck=CHIP.replace(b"8.9e-9", b"8.9e-6").replace(b"120000.", b"120."), units="kg-mm-ms")
        r, got = await ask(u, base.id, config(slot(LEFT, pack), deck=odd), pack)
        assert r.status_code == 422 and got["needs"][0]["what"] == "deck_units" and "t-mm-s" in got["needs"][0]["options"]
        r, got = await ask(u, base.id, config(slot(LEFT, pack), deck=odd), pack, choices={"deck_units": "t-mm-s"})
        assert r.status_code == 201, r.text
        two = await seeded(db, u)
        got, deck, rec = await made(db, u, two.id, config(slot(LEFT, kg), slot(RIGHT, pack)), kg, pack)       # 자리마다 단위가 달라도 덱의 단위로 바뀐다
        a, b = (s["mass_delta_g"] for s in rec["slots"])
        assert a == pytest.approx(b, rel=1e-4)
    finally:
        await _drop([u])


# ── 자리의 좌표 · 인클루드 ──────────────────────────────────────────────────────

async def test_every_way_of_saying_the_place_gives_the_same_deck(db):
    u, base = await with_phone(db)
    try:
        own = bundle()
        _, want, _ = await made(db, u, base.id, config(slot(LEFT, own)), own)
        turned = seat(6, 4, 1)
        moved = text([ln for ln in T.solid_frag(pids=(1, 2), size=(4, 4, 1))])
        world = moved                                                       # 세트 좌표로 낸 조각 — 절점을 (6, 4, 1) 만큼 옮긴 것
        lines = world.decode().splitlines()
        i, j = lines.index("*NODE") + 1, lines.index("*ELEMENT_SOLID")
        world = text(lines[:i] + [T.nline(int(ln[:8]), tuple(float(ln[8 + 16 * k:24 + 16 * k]) + turned[4 * k + 3] for k in range(3))) for ln in lines[i:j]] + lines[j:])
        nodes = lambda raw: sorted(tuple(round(float(ln[8 + 16 * k:24 + 16 * k]), 9) for k in range(3)) for ln in raw.decode().split("*NODE")[1].split("*ELEMENT")[0].splitlines()[1:])
        there = lambda d: d.update(slot={"at": "prj-1", "part": LEFT, "taken_as": "x", "placement": turned})
        one = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
        for pack, where in ((bundle(item="w", frame="world", deck=world), one),                                   # 둘 다 세트 좌표
                            (bundle(item="wo", frame="world", deck_frame="own", edit=there), one),                # STEP 은 세트, 덱은 부품 좌표 — 부품을 줄 때의 자리로
                            (bundle(item="wp", frame="world", deck_frame="own", placement=turned), one),          # 덱을 STEP 으로 옮기는 행렬
                            (bundle(item="ow", frame="own", deck_frame="world", deck=world, edit=there), turned)):
            _, deck, _ = await made(db, u, base.id, config(slot(LEFT, pack, placement=where)), pack)
            assert nodes(deck) == nodes(want), pack[2]
    finally:
        await _drop([u])


async def test_a_deck_with_includes_becomes_one_file_and_a_missing_one_stops(db):
    lines = TS.phone()
    i, j = lines.index("*NODE"), lines.index("*PART")
    main, mesh = text(lines[:i] + ["*INCLUDE", "mesh/body.k"] + lines[j:]), text(["*KEYWORD"] + lines[i:j] + ["*END"])
    u, base = await with_phone(db, [("model/phone.k", main), ("model/mesh/body.k", mesh)])
    try:
        pack = bundle()
        got, deck, rec = await made(db, u, base.id, config(slot(LEFT, pack), deck=main), pack)
        assert b"*INCLUDE" not in deck and TS.lines_of(deck, 41) == TS.lines_of(PHONE, 41)
        assert [f["file"] for f in rec["base"]["files"]] == ["model/phone.k", "model/mesh/body.k"] and len(rec["deck"]["files"]) == 1
        gone = await seeded(db, u, [("model/phone.k", main)])
        r, got = await ask(u, gone.id, config(slot(LEFT, pack), deck=main), pack)
        assert r.status_code == 409 and got["error"] == "include_missing" and "body.k" in r.text
    finally:
        await _drop([u])


async def test_two_decks_in_the_session_are_told_apart_by_the_fingerprint_or_asked(db):
    other = PHONE.replace(b"holder B", b"holder C")
    u, base = await with_phone(db, [("a.k", other), ("phone.k", PHONE)])
    try:
        pack = bundle()
        r, got = await ask(u, base.id, config(slot(LEFT, pack)), pack)
        assert r.status_code == 201, r.text
        r, got = await ask(u, base.id, config(slot(LEFT, pack), deck=None), pack)
        assert r.status_code == 422 and got["needs"][0]["what"] == "deck" and [o["filename"] for o in got["needs"][0]["options"]] == ["a.k", "phone.k"]
        r, got = await ask(u, base.id, config(slot(LEFT, pack), deck=None), pack, choices={"deck_file_id": got["needs"][0]["options"][1]["file_id"]})
        assert r.status_code == 200, r.text                                 # 지문으로 고른 것과 같은 덱이다
    finally:
        await _drop([u])


# ── 켠 덱을 더 고친 작업 ─────────────────────────────────────────────────────

async def run(db, u, sid, op, **args):
    r = await _call(u, "POST", f"/sessions/{sid}/jobs", json={"operation": op, "args": args})
    assert r.status_code in (200, 201, 202), r.text
    jid = r.json()["data"]["id"]
    await _run_job(jid)
    await fresh(db)
    return await db.get(Job, jid)


async def test_a_later_job_keeps_the_record_only_while_every_part_is_still_there(db):
    u, base = await with_phone(db)
    try:
        pack = bundle()
        got, deck, rec = await made(db, u, base.id, config(slot(LEFT, pack)), pack)
        sid = got["session_id"]
        job = await run(db, u, sid, "strip", model="phone_on.k", output="light.k", keywords=["*INITIAL_VELOCITY_GENERATION"])
        assert job.status == "succeeded", job.error_summary
        files = await _files(db, sid)
        new = json.loads(storage.abs_path(files["light.setdeck.json"].rel_path).read_bytes())
        assert files["light.setdeck.json"].kind == "output" and new["slots"] == rec["slots"] and new["base"] == rec["base"]
        assert new["deck"]["files"] == [{"file": "light.k", "sha256": files["light.k"].sha256}]
        assert [(x["tool"], x["from_sha256"]) for x in new["later"]] == [("strip", sha(deck))]
        look = (await _call(u, "GET", f"/sessions/{sid}/set-deck?file_id={files['light.k'].id}")).json()["data"]
        assert look["state"] == "on" and look["record"]["later"][0]["tool"] == "strip"
        # 켠 부품 하나를 뺀 덱에는 잇지 않고 그렇게 말한다
        job = await run(db, u, sid, "extract-parts", model="phone_on.k", output="less.k", parts=[1, 41, 42])
        assert job.status == "succeeded", job.error_summary
        assert "less.setdeck.json" not in await _files(db, sid) and any("43(chip 2)" in w for w in job.warnings), job.warnings
        # 켠 덱을 손으로 바꿔 올리면 기록과 덱이 다르다
        f = (await _files(db, sid))["phone_on.k"]
        f.sha256 = "0" * 64
        await db.commit()
        assert (await _call(u, "GET", f"/sessions/{sid}/set-deck?file_id={f.id}")).json()["data"]["state"] == "mismatch"
    finally:
        await _drop([u])


async def test_the_switched_off_deck_gets_an_empty_record_only_after_a_switched_on_one_exists(db):
    u, base = await with_phone(db)
    try:
        job = await run(db, u, base.id, "strip", model="phone.k", output="early.k", keywords=["*INITIAL_VELOCITY_GENERATION"])
        assert job.status == "succeeded" and "early.setdeck.json" not in await _files(db, base.id)
        pack = bundle()
        await made(db, u, base.id, config(slot(LEFT, pack)), pack)
        await run(db, u, base.id, "strip", model="phone.k", output="late.k", keywords=["*INITIAL_VELOCITY_GENERATION"])
        files = await _files(db, base.id)
        rec = json.loads(storage.abs_path(files["late.setdeck.json"].rel_path).read_bytes())
        assert rec["slots"] == [] and rec["config"] is None and [x["tool"] for x in rec["later"]] == ["strip"]
        assert rec["base"]["files"] == [{"file": "phone.k", "sha256": sha(PHONE)}]
        look = (await _call(u, "GET", f"/sessions/{base.id}/set-deck?file_id={files['late.k'].id}")).json()["data"]
        assert look["state"] == "off"
        # 자리를 비운 기록이 붙은 덱은 끈 덱이라 여기서 다시 켤 수 있다
        r, _ = await ask(u, base.id, config(slot(LEFT, pack)), pack)
        assert r.status_code == 200, r.text
    finally:
        await _drop([u])


async def test_a_promoted_variant_carries_the_record(db):
    u, base = await with_phone(db)
    try:
        pack = bundle()
        got, _, rec = await made(db, u, base.id, config(slot(LEFT, pack)), pack)
        sid = got["session_id"]
        var = [{"name": "dz", "kind": "deck_param", "target": "pid:43", "param": "move", "direction": [0, 0, 1], "bounds": [0, 1]}]
        r = await _call(u, "POST", f"/sessions/{sid}/variants", json={"model": "phone_on.k", "variables": var, "candidates": [{"values": {"dz": 0.25}}]})
        assert r.status_code < 400, r.text
        await _run_job(r.json()["data"]["id"])
        await fresh(db)
        job = await db.get(Job, r.json()["data"]["id"])
        f = next((f for f in (await _files(db, sid)).values() if f.kind == "variant"), None)
        assert f is not None, job.error_summary
        r = await _call(u, "POST", f"/sessions/{sid}/variants/{f.id}/promote", json={})
        child = r.json()["data"]["session_id"]
        look = (await _call(u, "GET", f"/sessions/{child}/set-deck")).json()["data"]
        assert look["state"] == "on" and [x["tool"] for x in look["record"]["later"]] == ["deck_variants"] and look["record"]["slots"] == rec["slots"], look
    finally:
        await _drop([u])


# ── 견주기 ───────────────────────────────────────────────────────────────

async def test_two_switched_on_decks_are_compared_by_place_not_by_number(db):
    u, base = await with_phone(db)
    try:
        pack = bundle()
        both, _, rec = await made(db, u, base.id, config(slot(LEFT, pack), slot(RIGHT, pack)), pack)
        left, *_ = await made(db, u, base.id, config(slot(LEFT, pack)), pack)
        right, *_ = await made(db, u, base.id, config(slot(RIGHT, pack)), pack)
        assert [[p["pid"] for p in s["pids_in"]] for s in rec["slots"]] == [[42, 43], [44, 45]]
        pids = lambda rows: [p["pid"] for p in rows["items"]]

        async def compare(a, b):
            r = await _call(u, "POST", "/deck-compare", json={"a": {"session_id": a}, "b": {"session_id": b}} if a else {"b": {"session_id": b}})
            assert r.status_code == 200, r.text
            return r.json()["data"]
        # 오른쪽만 켠 덱의 42 · 43 은 둘 다 켠 덱의 44 · 45 다 — 같은 부품이라 바뀐 것이 없다
        got = await compare(right["session_id"], both["session_id"])
        assert (pids(got["parts"]["removed"]), pids(got["parts"]["added"]), got["parts"]["changed"]["total"], got["parts"]["same"]) == ([40], [42, 43], 0, 3), got["parts"]
        assert any(c["code"] == "paired_by_place" for c in got["checks"])
        assert [(x["slot"], x["a"] is None, x["b"]["item"], x["same"]) for x in got["set"]["slots"]] == [("set.step/frame/left", True, "chip-7", False),
                                                                                                         ("set.step/frame/right", False, "chip-7", True)]
        assert got["set"]["same_base"] is True
        # 서로 다른 자리만 켠 두 덱 — 번호는 같아도 다른 부품이고, 답에는 원래 번호가 나온다
        got = await compare(left["session_id"], right["session_id"])
        assert (pids(got["parts"]["removed"]), pids(got["parts"]["added"]), got["parts"]["changed"]["total"]) == ([41, 42, 43], [40, 42, 43], 0), got["parts"]
        assert "10000000000" not in json.dumps(got)
        # 원본과는 계보로 — 자리의 표도 나온다
        got = await compare(None, left["session_id"])
        assert got["a"]["session_id"] == base.id and pids(got["parts"]["removed"]) == [40] and pids(got["parts"]["added"]) == [42, 43]
        assert [x["slot"] for x in got["set"]["slots"]] == ["set.step/frame/left"] and got["set"]["same_base"] is None
        # 같은 자리의 새 판 — 바뀐 부품은 새 덱의 번호로 적고 옛 번호를 곁에 둔다
        heavy = bundle(version=4, deck=text(T.solid_frag(pids=(1, 2), size=(4, 4, 1), rho="9.9e-9")))
        newer, *_ = await made(db, u, base.id, config(slot(LEFT, pack), slot(RIGHT, heavy)), pack, heavy)
        got = await compare(right["session_id"], newer["session_id"])
        rows = {x["pid"]: x for x in got["parts"]["changed"]["items"]}
        assert {i: x["pid_a"] for i, x in rows.items()} == {44: 42, 45: 43} and all(x["changes"].keys() <= {"density", "mass"} for x in rows.values()), rows
        assert [(x["a"]["version"], x["b"]["version"]) for x in got["set"]["slots"] if x["a"]] == [(3, 4)]
        # 켠 뒤에 밖에서 고친 덱
        f = (await _files(db, newer["session_id"]))["phone_on.k"]
        f.sha256 = "0" * 64
        await db.commit()
        got = await compare(right["session_id"], newer["session_id"])
        assert any(c["code"] == "record_mismatch" and c["level"] == "warn" for c in got["checks"])
    finally:
        await _drop([u])


# ── 누가 · 어떤 꼴로 ────────────────────────────────────────────────────────

async def test_the_new_session_belongs_to_the_caller_and_a_private_original_is_not_seen(db):
    u, base = await with_phone(db, visibility="company")
    v = await _user(db)
    try:
        pack = bundle()
        r, got = await ask(v, base.id, config(slot(LEFT, pack)), pack)
        new = await db.get(Session, got["session_id"])
        assert r.status_code == 201 and new.user_id == v.id and new.visibility == "department"
        shut = await seeded(db, u, visibility="private")
        for sid in (shut.id, "NONE"):
            assert (await ask(v, sid, config(slot(LEFT, pack)), pack))[0].status_code == 404
            assert (await _call(v, "GET", f"/sessions/{sid}/set-deck")).status_code == 404
    finally:
        await _drop([v, u])


async def test_the_json_form_points_at_files_already_in_a_session(db):
    u, base = await with_phone(db)
    try:
        pack = bundle()
        drop = await _prior(db, u, [("in/setconfig.json", config(slot(LEFT, pack))), ("in/b.zip", pack[0])])
        ids = {n: f.id for n, f in (await _files(db, drop.id)).items()}
        body = {"files_session_id": drop.id, "config_file_id": ids["in/setconfig.json"], "bundle_file_ids": [ids["in/b.zip"]], "name": "켠 폰"}
        r = await _call(u, "POST", f"/sessions/{base.id}/set-deck", json=body)
        assert r.status_code == 201 and (await db.get(Session, r.json()["data"]["session_id"])).name == "켠 폰", r.text
        assert (await _call(u, "POST", f"/sessions/{base.id}/set-deck", json=body | {"config_file_id": 1 << 30})).status_code == 404
        assert (await _call(u, "POST", f"/sessions/{base.id}/set-deck", json=body | {"extra": 1})).status_code == 422
        assert (await _call(u, "POST", f"/sessions/{base.id}/set-deck")).status_code == 422
    finally:
        await _drop([u])


async def test_a_deck_the_part_app_switched_on_itself_is_not_an_original(db):
    u, base = await with_phone(db)
    try:
        pack = bundle()
        _, deck, rec = await made(db, u, base.id, config(slot(LEFT, pack)), pack)
        back = await seeded(db, u, [("phone_on.k", deck)])
        name = "phone_on.setdeck.json"
        raw = json.dumps({**rec, "config": None}).encode()
        r = await _call(u, "POST", f"/sessions/{back.id}/files", files=[("files", (name, raw, "application/json"))])
        assert r.status_code == 201, r.text
        assert (await _call(u, "GET", f"/sessions/{back.id}/set-deck")).json()["data"]["state"] == "on"
        r, got = await ask(u, back.id, config(slot(RIGHT, pack), deck=deck), pack)
        assert r.status_code == 409 and got["error"] == "already_on"
    finally:
        await _drop([u])


async def test_a_record_that_does_not_know_the_place_is_read_and_compared_by_app_and_item(db):
    """부품 앱이 파일로 받은 형상을 폰 덱에 넣은 기록 — slot 과 rel 이 null 이다. 견주는 열쇠는 app 과 item, 보이는 이름은 빠진 부품이다."""
    u, base = await with_phone(db)
    try:
        sessions, heavy = [], bundle(version=4, deck=text(T.solid_frag(pids=(1, 2), size=(4, 4, 1), rho="9.9e-9")))
        for n, pack in enumerate((bundle(), heavy)):
            _, deck, rec = await made(db, u, base.id, config(slot(LEFT, pack)), pack)
            (row,) = rec["slots"]
            told = {**rec, "config": None, "slots": [{k: v for k, v in {**row, "slot": None, "rel": None}.items() if k not in ("groups", "contacts", "sets") or n}]}
            del told["later"]                                                            # 앱이 빼고 보낸 목록은 빈 목록이다
            sessions.append(back := await seeded(db, u, [("phone_on.k", deck)]))
            r = await _call(u, "POST", f"/sessions/{back.id}/files", files=[("files", ("phone_on.setdeck.json", json.dumps(told).encode(), "application/json"))])
            assert r.status_code == 201, r.text
            seen = (await _call(u, "GET", f"/sessions/{back.id}/set-deck")).json()["data"]
            assert seen["state"] == "on" and seen["record"]["slots"][0]["slot"] is None and isinstance(seen["record"]["slots"][0]["contacts"], list) and seen["record"]["later"] == []
        got = (await _call(u, "POST", "/deck-compare", json={"a": {"session_id": sessions[0].id}, "b": {"session_id": sessions[1].id}})).json()["data"]
        (row,) = got["set"]["slots"]
        assert row["slot"] is None and row["replaced"] == [p["name"] for p in rec["slots"][0]["pids_out"]] and (row["a"]["version"], row["b"]["version"], row["same"]) == (3, 4, False)
        assert got["parts"]["removed"]["total"] == got["parts"]["added"]["total"] == 0 and got["parts"]["changed"]["total"] == 2
        job = await run(db, u, sessions[1].id, "strip", model="phone_on.k", output="light.k", keywords=["*INITIAL_VELOCITY_GENERATION"])
        assert "light.setdeck.json" in await _files(db, sessions[1].id), job.warnings
        nameless = {**told, "slots": [{**told["slots"][0], "app": None}]}
        assert core.read_record(json.dumps(nameless).encode()) is None                    # 자리도 항목도 없으면 읽지 않는다
        twice = {"slots": told["slots"] * 2}
        assert [x["same"] for x in core.slot_table(twice, {"slots": told["slots"]})] == [True, False]
    finally:
        await _drop([u])


async def test_a_part_that_stands_for_several_bodies_keeps_a_row_for_each(db):
    """적층 셸 · 등가 판 — 파트 하나가 몸체 여럿이다(규격 0.3.9). 몸체마다 한 줄을 적고, 한 몸체를 끈 구성과 견주어도 같은 파트다."""
    def sheet(version, *names):
        def named(doc):
            doc["bodies"] = [{"name": n, "group": "body", "body_uid": f"uid-{n}"} for n in (*names, "lid")]
        return bundle(version=version, edit=named, parts=[{"pid": 1, "body": n} for n in (*names, names[0])] + [{"pid": 2, "body": "lid"}])      # 같은 줄이 두 번 와도 한 줄이다
    u, base = await with_phone(db)
    try:
        full, bare = sheet(3, "graphite_1", "graphite_2", "adhesive_1"), sheet(4, "graphite_1", "graphite_2")
        got, _, rec = await made(db, u, base.id, config(slot(LEFT, full)), full)
        (row,) = rec["slots"]
        assert row["pids_in"] == [{"pid": 42, "name": "chip 1", "body": n, "body_uid": f"uid-{n}"} for n in ("graphite_1", "graphite_2", "adhesive_1")] + [
            {"pid": 43, "name": "chip 2", "body": "lid", "body_uid": "uid-lid"}]
        assert row["mass_delta_g"] == pytest.approx((32 * 8.9e-9 - 32 * 7.8e-9) * 1e6, rel=1e-4)              # 질량은 파트마다 한 번
        at = "/phone 상세/set.step/frame/left/"
        uids = {at + n: f"uid-{n}" for n in ("graphite_1", "graphite_2", "adhesive_1", "lid")}
        assert core.body_pids(rec, uids) == ({p: [43 if p.endswith("lid") else 42] for p in uids}, [])
        less, _, rec2 = await made(db, u, base.id, config(slot(LEFT, bare)), bare)
        assert core.same_parts(rec, rec2) == {42: 42, 43: 43}
        r = await _call(u, "POST", "/deck-compare", json={"a": {"session_id": got["session_id"]}, "b": {"session_id": less["session_id"]}})
        parts = r.json()["data"]["parts"]
        assert (parts["removed"]["total"], parts["added"]["total"], parts["changed"]["total"]) == (0, 0, 0), parts
        assert [p["pid"] for p in core.lost_parts(rec, {})] == [42, 43]                                       # 남지 않은 파트도 번호마다 한 번만 말한다
    finally:
        await _drop([u])


async def test_parts_are_paired_only_one_to_one():
    """모델 수준이 다르면 한 파트가 다른 덱의 여러 파트다 — 짝지으면 한쪽의 파트가 표와 질량의 합에서 사라진다."""
    def record(*rows, mark=None, name="part {}"):
        return {"slots": [{"slot": "/p/a", "rel": "a", "deck_sha256": mark, "pids_in": [{"pid": pid, "name": name.format(pid), "body": body} for pid, body in rows]}]}
    one, split = record((42, "g1"), (42, "g2"), (43, "lid")), record((52, "g1"), (53, "g2"), (54, "lid"))
    assert core.same_parts(one, split) == {43: 54} and core.same_parts(split, one) == {54: 43}
    # 몸체 하나가 파트 여럿으로 나뉜 쪽 — 그 파트들도 짝이 없다
    cut = record((62, "g1"), (63, "g1"), (62, "g2"), (64, "lid"))
    assert core.same_parts(one, cut) == {43: 64} and core.same_parts(cut, one) == {64: 43}
    assert core.same_parts(one, record((72, "g2"), (72, "glue"), (73, "lid"))) == {42: 72, 43: 73}            # 몸체가 늘고 줄어도 하나씩이면 같은 파트다
    # 적층 셸 — 파트가 여럿이고 파트마다 층이 다 들어 있다. 제목이 모두 맞아야 짝이다
    def zones(first, layers, mark, names=("zone a", "zone b", "zone c")):
        got = record(*((first + n, body) for n in range(3) for body in layers), mark=mark)
        for p in got["slots"][0]["pids_in"]:
            p["name"] = names[p["pid"] - first]
        return got
    full, bare = zones(42, ("pi", "cu", "glue"), "f1"), zones(52, ("pi", "cu"), "f2")
    assert core.same_parts(full, zones(62, ("pi", "cu", "glue"), "f1")) == {42: 62, 43: 63, 44: 64} and core.same_parts(full, bare) == {42: 52, 43: 53, 44: 54}
    assert core.same_parts(full, zones(52, ("pi", "cu"), "f2", ("zone c", "zone a", "zone b"))) == {42: 53, 43: 54, 44: 52}
    assert core.same_parts(full, zones(52, ("pi", "cu"), "f2", ("zone a", "zone b", "zone d"))) == {}
    # 제목이 겹치면 같은 조각일 때만 적힌 차례로 짝짓는다
    alike = ("zone", "zone", "zone")
    assert core.same_parts(zones(42, ("pi", "cu"), "f1", alike), zones(52, ("sheet",), "f1", alike)) == {42: 52, 43: 53, 44: 54}       # 몸체를 나눠 부르는 법만 다르다
    assert core.same_parts(zones(42, ("pi",), "f1", alike), zones(52, ("pi",), "f1", alike)) == {42: 52, 43: 53, 44: 54}
    assert core.same_parts(zones(42, ("pi",), "f1", alike), zones(52, ("pi",), "f2", alike)) == core.same_parts(zones(42, ("pi",), None, alike), zones(52, ("pi",), None, alike)) == {}
    pairs, on_a, on_b = core.pairing(one, split)
    assert (pairs, on_a, on_b) == ({43: 54}, {42, 43}, {52, 53, 54})


async def test_pressing_a_switched_on_deck_finds_the_bodies_in_its_record(db):
    """설치 정보의 상세 몸체(body_uid) — 덱의 파트 번호를 적지 않아도 켠 덱의 기록에서 찾는다. 기록이 덱과 맞지 않으면 쓰지 않고 말한다."""
    u, base = await with_phone(db)
    try:
        pack = bundle()
        got, _, record = await made(db, u, base.id, config(slot(LEFT, pack)), pack)
        pids = {p["body"]: p["pid"] for p in record["slots"][0]["pids_in"]}
        inner = "/phone 상세/set.step/frame/left/"
        roles = {"P1": ("/phone 상세/set.step/frame", "hard"), "P3": (inner + "die", "soft"), "P5": (inner + "lid", "hard")}
        rows = [("P1", -1.0, 0.0), ("P3", 0.0, 0.40), ("P5", 0.30, 1.0)]
        doc = json.loads(S.install(rows=rows, roles=roles)["setinstall.json"])
        parts = [{**p, **({"part_uid": "chip-7", "body_uid": f"uid-{p['name']}"} if p["key"] in ("P3", "P5") else {})} for p in doc["parts"] if p["key"] in roles]
        up = [("files", ("cad.zip", S.zipped(S.install(rows=rows, roles=roles, parts=parts)))), ("files", ("die.json", S.raw(S.hand("chip-7", (0.40, {"modulus_MPa": 1.0})))))]
        assert (await _call(u, "POST", f"/sessions/{got['session_id']}/files", files=up)).status_code in (200, 201)
        body = {"setinstall": "cad.zip", "model": "phone_on.k", "drawn": "free",
                "parts": [{"path": roles["P1"][0], "pids": [10]}, {"path": inner + "die", "files": ["die.json"]}, {"path": inner + "lid"}]}
        ask_config = lambda **kw: _call(u, "POST", f"/sessions/{got['session_id']}/pressfit/config", json={**body, **kw})
        out = (await ask_config()).json()["data"]
        assert out["ready"], out["needs"]
        assert out["config"]["seats"][0] == {"name": "seat1", "hard": [10, pids["lid"]], "order": [pids["die"]], "normal": "auto"}
        assert out["from_deck"] == [{"path": inner + b, "pids": [pids[b]]} for b in ("die", "lid")]
        assert not [w for w in out["warnings"] if w["field"] in ("setdeck", "setinstall: parts[].body_uid")]
        # 덱이 바뀌어 기록과 맞지 않으면 번호를 지어내지 않는다
        await fresh(db)
        f = (await _files(db, got["session_id"]))["phone_on.k"]
        path = storage.abs_path(f.rel_path)
        path.write_bytes(path.read_bytes() + b"$ later\n")
        f.sha256 = sha(path.read_bytes())
        await db.commit()
        out = (await ask_config()).json()["data"]
        assert not out["ready"] and {n["field"] for n in out["needs"]} == {inner + "die: pids", inner + "lid: pids"}
        assert any(w["field"] == "setdeck" and "phone_on.setdeck.json" in w["text"] for w in out["warnings"])
    finally:
        await _drop([u])


# ── 뒤에 덮어쓴 덱 · 큰 묶음 · 깨진 묶음 (검토 12-28) ──────────────────────────────────

async def test_a_deck_overwritten_by_a_later_job_is_never_described_by_the_old_record(db):
    """켠 덱과 같은 이름으로 낸 작업 — 상세의 부품이 빠졌으면 기록을 되살리지 않고, 같은 고름은 새로 짓는다."""
    u, base = await with_phone(db)
    try:
        pack = bundle()
        conf = config(slot(LEFT, pack))
        got, on, record = await made(db, u, base.id, conf, pack)
        sid, lid = got["session_id"], next(p["pid"] for p in record["slots"][0]["pids_in"] if p["body"] == "lid")
        keep = [p for p in (1, 41, 42, 43) if p != lid]
        job = await run(db, u, sid, "extract-parts", model="phone_on.k", output="less.k", parts=keep)
        assert job.status == "succeeded" and any("잇지 않았습니다" in w for w in job.warnings), (job.error_summary, job.warnings)
        job = await run(db, u, sid, "strip", model="less.k", output="phone_on.k", keywords=["*INITIAL_VELOCITY_GENERATION"])
        assert job.status == "succeeded", job.error_summary
        for _ in range(2):
            seen = (await _call(u, "GET", f"/sessions/{sid}/set-deck")).json()["data"]
            assert seen["state"] != "on" and seen["record"] is None
        f = (await _files(db, sid))["phone_on.k"]
        assert storage.abs_path(f.rel_path).read_bytes() != on
        seen = (await _call(u, "GET", f"/sessions/{sid}/set-deck", params={"file_id": f.id})).json()["data"]
        assert seen["state"] == "mismatch"
        again, deck, _ = await made(db, u, base.id, conf, pack)
        assert again["created"] and again["session_id"] != sid and deck == on
    finally:
        await _drop([u])


async def test_running_a_step_again_under_the_same_name_keeps_one_record(db):
    u, base = await with_phone(db)
    try:
        pack = bundle()
        got, _, _ = await made(db, u, base.id, config(slot(LEFT, pack)), pack)
        for sid, model in ((got["session_id"], "phone_on.k"), (base.id, "phone.k")):       # 켠 덱과, 켠 덱을 지은 적 있는 원본
            first = None
            for _ in range(2):
                await run(db, u, sid, "strip", model=model, output="light.k", keywords=["*INITIAL_VELOCITY_GENERATION"])
                doc = json.loads(storage.abs_path((await _files(db, sid))["light.setdeck.json"].rel_path).read_bytes())
                assert [(x["tool"], x["from_sha256"]) for x in doc["later"]] == [("strip", sha(storage.abs_path((await _files(db, sid))[model].rel_path).read_bytes()))]
                first = first or doc
                assert doc == first
    finally:
        await _drop([u])


async def test_the_record_is_written_once_even_when_two_readers_finish_it_together(db):
    from app.database import SessionLocal
    from app.modules.sessions import setdeck as sd
    u, base = await with_phone(db)
    try:
        pack = bundle()
        got, _, _ = await made(db, u, base.id, config(slot(LEFT, pack)), pack)
        files = await _files(db, got["session_id"])
        files["phone_on.k"].kind = "output"                                       # 잡은 끝났고 아직 아무도 기록을 짓지 않은 때로 되돌린다
        await db.delete(files["phone_on.setdeck.json"])
        await db.commit()

        async def one():
            async with SessionLocal() as own:
                return await sd.finish(own, await own.get(Session, got["session_id"]))
        assert sorted(await asyncio.gather(one(), one(), one())) == [False, False, True]
        rows = (await db.execute(select(SessionFile.filename).where(SessionFile.session_id == got["session_id"], SessionFile.kind == "input"))).scalars().all()
        assert sorted(rows) == ["phone_on.k", "phone_on.setdeck.json"]
    finally:
        await _drop([u])


async def test_a_session_without_its_notes_can_still_be_read(db):
    u, base = await with_phone(db)
    try:
        pack = bundle()
        conf = config(slot(LEFT, pack, pids=[]))
        got, _, _ = await made(db, u, base.id, conf, pack, choices={"slots": {LEFT: {"pids": [40], "alone": True}}})
        notes = (await _files(db, got["session_id"]))["carryover/set/notes.json"]
        storage.abs_path(notes.rel_path).unlink()
        assert (await _call(u, "GET", f"/sessions/{got['session_id']}/set-deck")).json()["data"]["state"] == "on"
        r, _ = await ask(u, base.id, conf, pack)                                   # 앞서 고른 것을 잃었으니 다시 묻는다
        assert r.status_code == 422 and r.json()["data"]["error"] == "choice_needed"
    finally:
        await _drop([u])


async def test_the_second_file_of_a_fragment_counts_as_a_different_choice(db):
    """초기응력 · 기준 형상의 파일만 다시 낸 묶음은 다른 고름이다. 그 파일의 지문이 적힌 것과 다르거나 적혀 있지 않으면 거절한다."""
    u, base = await with_phone(db)
    try:
        def pack(z, told=None):
            line = f"{1:8d}{0.0:16.6f}{0.0:16.6f}{z:16.6f}"
            row = bundle()
            buf = io.BytesIO()
            with zipfile.ZipFile(io.BytesIO(row[0])) as old, zipfile.ZipFile(buf, "w") as new:
                doc = json.loads(old.read("setdetail.json"))
                extra = text(["*KEYWORD", "*INITIAL_FOAM_REFERENCE_GEOMETRY", line, "*END"])
                doc["decks"][0].update(extra_file="ref.k", extra_sha256=sha(extra) if told is None else told)
                raw = json.dumps(doc).encode()
                new.writestr("setdetail.json", raw)
                new.writestr("detail_full.k", old.read("detail_full.k"))
                new.writestr("ref.k", extra)
            return buf.getvalue(), sha(raw), row[2], row[3]
        a, b = pack(0.0), pack(0.01)
        for told, error in (("0" * 64, "bundle_mismatch"), ("", "unreadable")):
            bad = pack(0.0, told)
            r, got = await ask(u, base.id, config(slot(LEFT, bad)), bad)
            assert r.status_code == 400 and got["error"] == error, r.text
        r, x = await ask(u, base.id, config(slot(LEFT, a)), a)
        assert r.status_code == 201, r.text
        r, y = await ask(u, base.id, config(slot(LEFT, b)), b)
        assert r.status_code == 201 and y["session_id"] != x["session_id"], r.text
        r, z = await ask(u, base.id, config(slot(LEFT, a)), a)
        assert z["session_id"] == x["session_id"] and not z["created"]
    finally:
        await _drop([u])


async def test_broken_or_bloated_bundles_are_refused_with_a_reason(db, monkeypatch):
    from app.modules.sessions import setdeck as sd
    u, base = await with_phone(db)

    def zipped(raw):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("setdetail.json", raw)
        return buf.getvalue(), sha(raw), "chip-7", 3
    try:
        good = bundle()
        cases = [("unreadable", zipped(b"[" * 200_000)), ("bad_units", bundle(units=["ton-mm-s"])), ("unreadable", bundle(edit=lambda d: d["decks"][0].update(parts=7))),
                 ("too_large", zipped(b'{"x": [' + b"[]," * (core.DOC_MAX // 3) + b"[]]}"))]
        for error, pack in cases:
            r, _ = await ask(u, base.id, config(slot(LEFT, pack)), pack)
            assert r.status_code in (400, 413) and r.json()["data"]["error"] == error, r.text
        odd = bundle(edit=lambda d: d["bodies"].append({"name": ["x"], "body_uid": {}}))      # 쓰지 않는 줄이 이상해도 짓는다
        assert (await ask(u, base.id, config(slot(LEFT, odd)), odd))[0].status_code == 201
        r = await _call(u, "POST", f"/sessions/{base.id}/set-deck", files=[("config", ("c.json", b"[" * 200_000, "application/json"))])
        assert r.status_code == 400 and r.json()["data"]["error"] == "unreadable", r.text
        assert core.read_record(b"[" * 200_000) is None
        monkeypatch.setattr(sd, "UNPACKED_MAX", len(CHIP) + 10)
        before = await _count(db, u)
        r, _ = await ask(u, base.id, config(slot(LEFT, good), slot(RIGHT, good)), good)       # 묶음 하나를 두 자리가 쓰면 두 번 푼다
        assert r.status_code == 413 and r.json()["data"]["error"] == "too_large" and await _count(db, u) == before, r.text
        monkeypatch.setattr(core, "DOCS_MAX", 100)
        r, _ = await ask(u, base.id, config(slot(LEFT, good)), good)
        assert r.status_code == 413, r.text
    finally:
        await _drop([u])


async def test_a_job_that_changes_nothing_does_not_lose_the_record_of_the_next_one(db):
    """바이트가 같은 덱이 둘이면 지문이 맞는 기록도 둘이다 — 읽은 덱 옆의 것을 잇는다. 기록이 있는 덱을 둘 읽은 작업은 잇지 않고 말한다."""
    from app.modules.sessions import setdeck as sd
    u, base = await with_phone(db)
    try:
        pack = bundle()
        got, on, _ = await made(db, u, base.id, config(slot(LEFT, pack)), pack)
        sid = got["session_id"]
        await run(db, u, sid, "strip", model="phone_on.k", output="same.k", keywords=["*NOT_IN_DECK"])
        files = await _files(db, sid)
        assert storage.abs_path(files["same.k"].rel_path).read_bytes() == on
        for model, tools in (("phone_on.k", ["strip"]), ("same.k", ["strip", "strip"])):
            job = await run(db, u, sid, "strip", model=model, output="light.k", keywords=["*INITIAL_VELOCITY_GENERATION"])
            doc = json.loads(storage.abs_path((await _files(db, sid))["light.setdeck.json"].rel_path).read_bytes())
            assert [x["tool"] for x in doc["later"]] == tools, job.warnings
        files = await _files(db, sid)
        marks = {n: f.sha256 for n, f in files.items() if n.endswith(".k")}
        record, why = await sd._source(db, await db.get(Session, sid), list(files.values()), {"a": "phone_on.k", "b": "light.k"}, marks)
        assert record is None and "phone_on.k" in why and "light.k" in why
    finally:
        await _drop([u])


async def test_an_overwritten_deck_that_kept_every_part_is_still_shown_as_on(db):
    u, base = await with_phone(db)
    try:
        pack = bundle()
        got, _, _ = await made(db, u, base.id, config(slot(LEFT, pack)), pack)
        sid = got["session_id"]
        await run(db, u, sid, "strip", model="phone_on.k", output="light.k", keywords=["*INITIAL_VELOCITY_GENERATION"])
        await run(db, u, sid, "strip", model="light.k", output="phone_on.k", keywords=["*NOT_IN_DECK"])
        seen = (await _call(u, "GET", f"/sessions/{sid}/set-deck")).json()["data"]
        assert seen["state"] == "on" and seen["deck"]["filename"] == "phone_on.k" and [x["tool"] for x in seen["record"]["later"]] == ["strip", "strip"]
    finally:
        await _drop([u])


async def test_a_deck_whose_record_cannot_be_written_is_a_failed_build(db, monkeypatch):
    """기록을 짓지 못하면 까닭과 함께 실패로 두고, 같은 요청은 그 세션을 되돌려주지 않고 새로 짓는다."""
    from app.modules.sessions import setdeck as sd
    u, base = await with_phone(db)
    try:
        pack = bundle()
        conf = config(slot(LEFT, pack))
        dead = []
        for limit, said in (("NOTES_MAX", "notes.json"), ("REPORT_MAX", "보고서"), ("RECORD_MAX", "기록이")):
            with monkeypatch.context() as m:
                m.setattr(sd, limit, 10)
                r, got = await ask(u, base.id, conf, pack)
                assert r.status_code == 201 and got["session_id"] not in dead, r.text
                await _run_job(got["job_id"])
            await fresh(db)
            seen = (await _call(u, "GET", f"/sessions/{got['session_id']}/set-deck")).json()["data"]
            assert seen["state"] == "failed" and said in seen["job"]["detail"], seen
            assert (await _files(db, got["session_id"]))["phone_on.k"].kind == "output"
            dead.append(got["session_id"])
        got, _, _ = await made(db, u, base.id, conf, pack)
        assert got["session_id"] not in dead
    finally:
        await _drop([u])


async def test_one_bundle_in_many_places_stays_small():
    """묶음 하나를 여러 자리가 쓰면 몸체의 표도 하나다 — 자리마다 새로 만들면 650 KB 짜리 묶음이 자리 여덟에 1 GB 를 썼다."""
    many = [{"pid": i + 1, "body": f"b{i}"} for i in range(core.BODIES_MAX)]
    row = lambda n: {"slot": f"/p/s/{n}", "rel": f"s/{n}", "use": "detail", "status": "ok", "deck_pids": [n], "deck_pids_shared_with": []}

    def plan(places, **kw):
        raw, mark, item, version = bundle(**kw)
        got = core.read_bundle(io.BytesIO(raw), "b.zip")
        conf = core.read_config(json.dumps({"schema": "setconfig/1", "slots": [
            {**row(n), "detail": {"app": "a", "item": item, "version": version, "sha256": mark, "groups": GROUPS, "placement": seat(n, 0, 0)}} for n in range(1, places + 1)]}).encode())
        return core.make_plan(conf, [got], base_sha="0", base_parts=None, deck_units="t-mm-s")
    got = plan(4, edit=lambda d: d["decks"][0].update(parts=many))
    assert len(got.on) == 4 and len({id(s["bodies"]) for s in got.on}) == 1 and len(got.on[0]["bodies"]) == core.BODIES_MAX
    layered = [{"pid": 1, "body": p["body"]} for p in many]                                  # 파트 하나에 몸체 5,000개 — 한도는 번호가 아니라 줄로 센다
    assert len(plan(1, edit=lambda d: d["decks"][0].update(parts=[*many, *layered])).on) == 1  # 몸체는 5,000개여도 줄은 더 많을 수 있다
    for places, edit, error in ((5, lambda d: d["decks"][0].update(parts=many), "too_large"), (5, lambda d: d["decks"][0].update(parts=layered), "too_large"), (1, lambda d: d["decks"][0].update(parts=many * 4 + many[:1]), "unreadable"),
                                (1, lambda d: d["decks"][0].update(extra_file="detail_full.k"), "unreadable"), (1, lambda d: d.update(decks=d["decks"] * (core.DECKS_MAX + 1)), "unreadable")):
        with pytest.raises(core.SetDeckError) as e:
            plan(places, edit=edit)
        assert e.value.error == error, e.value.detail
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for i in range(core.ENTRIES_MAX + 1):
            z.writestr(f"f{i}", b"")
    with pytest.raises(core.SetDeckError) as e:
        core.read_bundle(buf, "b.zip")
    assert e.value.error == "too_large"


async def test_a_bundle_as_large_as_the_contract_allows_is_read():
    """규격의 한도(몸체 5,000개)를 채우고 모델 수준 넷을 낸 묶음 — 줄을 들여 쓴 것까지 읽는다."""
    bodies = [{"name": f"component_body_{i:05d}", "label": f"부품 {i} 의 몸체", "group": "body", "material": "SUS304 1/2H", "body_uid": f"0f8fad5b-d9cb-469f-a165-{i:012d}", "volume_mm3": 1.234567,
               "fill_ratio": 1, "mass_g": None} for i in range(core.BODIES_MAX)]
    parts = [{"pid": i + 1, "body": b["name"]} for i, b in enumerate(bodies)]
    raw, *_ = bundle(levels=("full", "grouped", "uniform", "lump"), edit=lambda d: (d.update(bodies=bodies), [x.update(parts=parts) for x in d["decks"]]))
    doc = json.loads(zipfile.ZipFile(io.BytesIO(raw)).read("setdetail.json"))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("setdetail.json", json.dumps(doc, ensure_ascii=False, indent=2))
    got = core.read_bundle(buf, "b.zip")
    assert len(got.doc["decks"]) == 4 and got.doc["decks"][0]["bodies"]["1"] == [{"body": bodies[0]["name"], "body_uid": bodies[0]["body_uid"]}]
    print("setdetail.json", got.size)


async def test_a_shared_number_stays_shared_when_the_person_adds_or_drops_numbers(db):
    u, base = await with_phone(db)
    try:
        pack = bundle()
        for told, chosen in (([40], [40, 41]), ([40, 41], [40])):
            conf = config(slot(LEFT, pack, pids=told, shared=["/phone/set.step/frame/right"]))
            r, _ = await ask(u, base.id, conf, pack, choices={"slots": {LEFT: {"pids": chosen, "alone": True}}})
            assert r.status_code == 409 and r.json()["data"]["error"] == "pid_shared", r.text
    finally:
        await _drop([u])


async def test_titles_that_are_not_utf8_do_not_drop_the_record(db):
    """옛 한글(CP949) 제목 — 보고서와 덱의 표가 서로 다르게 푼다. 번호와 ASCII 글자가 같으면 남아 있는 것이다."""
    u, base = await with_phone(db)
    try:
        chip = CHIP.replace(b"chip 1", "하나 1".encode("cp949"))
        assert chip != CHIP
        pack = bundle(deck=chip)
        got, _, record = await made(db, u, base.id, config(slot(LEFT, pack)), pack)
        job = await run(db, u, got["session_id"], "strip", model="phone_on.k", output="light.k", keywords=["*INITIAL_VELOCITY_GENERATION"])
        assert "light.setdeck.json" in await _files(db, got["session_id"]), job.warnings
        assert core.lost_parts(record, {p["pid"]: "다른 이름" for p in record["slots"][0]["pids_in"]})
    finally:
        await _drop([u])
