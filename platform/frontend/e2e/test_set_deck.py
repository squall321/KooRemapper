# 업무 세트 상세 — 원본 덱 올리기 → 구성과 묶음 놓기 → 구성에 없는 파트 번호 고르기 → 켠 덱의 새 세션(자리의 표) → 원본과 견주기
import hashlib
import io
import json
import os
import re
import sys
import zipfile
from pathlib import Path

from playwright.sync_api import expect

from conftest import open_tab, session_id_from

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools" / "regress"))
import test_place_fragment as T  # noqa: E402
import test_place_fragment_slots as TS  # noqa: E402

text = lambda lines: ("\n".join(lines) + "\n").encode()
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def _files(tmp_path, phone: bytes):
    chip = text(T.solid_frag(pids=(1, 2), size=(4, 4, 1)))
    doc = json.dumps({"schema": "setdetail/1", "made_by": {"app": "interconnect_forge", "commit": "c0"}, "part": {"item": "chip-7", "version": 3, "name": "chip"}, "slot": None,
                      "state": "installed", "formed": {"how": [], "shape": True, "stress": False}, "frame": "own", "units": "mm", "step": {"file": "detail.step", "sha256": sha(b"s")},
                      "groups": [], "bodies": [{"name": "die", "group": "body"}, {"name": "lid", "group": "body"}], "dropped": [], "assumptions": [],
                      "decks": [{"level": "full", "file": "detail_full.k", "extra_file": None, "sha256": sha(chip), "units": "ton-mm-s", "frame": "own", "placement": None,
                                 "groups": ["body"], "parts": [{"pid": 1, "body": "die"}, {"pid": 2, "body": "lid"}], "connect": []}]}).encode()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("setdetail.json", doc)
        z.writestr("detail_full.k", chip)
    (tmp_path / "chip.zip").write_bytes(buf.getvalue())
    row = {"slot": "/prj/set.step/frame/left", "rel": "set.step/frame/left", "use": "detail", "deck_pids": [], "deck_pids_why": "같은 이름의 파트가 둘입니다", "deck_pids_shared_with": None,
           "status": "ok", "wanted_groups": None, "newer": None,
           "detail": {"app": "interconnect_forge", "item": "chip-7", "version": 3, "sha256": sha(doc), "step_sha256": sha(b"s"), "groups": ["body"],
                      "placement": [1, 0, 0, 6, 0, 1, 0, 4, 0, 0, 1, 1, 0, 0, 0, 1], "bodies": []}}
    (tmp_path / "setconfig.json").write_text(json.dumps({"schema": "setconfig/1", "id": "c1", "project": "prj", "revision": "R1", "name": "왼쪽 칩", "shape_key": "s", "choice_key": "k",
                                                         "deck_sha256": sha(phone), "slots": [row], "built": {"state": "none"}}), encoding="utf-8")
    return [str(tmp_path / "setconfig.json"), str(tmp_path / "chip.zip")]


def test_set_deck(open_as, stack, tmp_path):
    page = open_as("me")
    phone = text(TS.phone())
    (tmp_path / "phone.k").write_bytes(phone)
    base = stack.new_session("me", f"E2E 세트 {stack.tag}", (tmp_path / "phone.k",))
    page.goto(f"/sessions/{base}?tab=revision")
    panel = page.get_by_role("tabpanel", name="과제 · 개정")
    with page.expect_file_chooser() as fc:
        panel.get_by_role("button", name="구성과 묶음 고르기").click()
    fc.value.set_files(_files(tmp_path, phone))
    expect(panel.get_by_text("구성 setconfig.json · 묶음 1개")).to_be_visible()
    build = panel.get_by_role("button", name="덱 짓기")
    build.click()

    # 구성이 번호를 말하지 않았다 — 고르고, 그 번호를 나눠 쓰지 않는다고 확인해야 짓는다
    ask = panel.get_by_role("group", name="골라야 할 것")
    ask.get_by_label(re.compile("원본 덱의 파트 번호")).fill("40")
    expect(ask.get_by_text("40 holder")).to_be_visible()
    build.click()
    ask.get_by_role("checkbox").check()
    if shots := os.environ.get("KOORM_E2E_SHOTS"):
        page.screenshot(path=f"{shots}/set_ask.png", full_page=True)
    build.click()
    expect(page).not_to_have_url(re.compile(rf"/sessions/{base}\b"))
    made = session_id_from(page)

    # 켠 덱 — 다 지어지면 표가 저절로 나온다. 원본 세션에는 아무것도 더해지지 않는다
    table = panel.get_by_role("table", name="켠 상세")
    expect(table).to_be_visible(timeout=90_000)
    for words in ("set.step/frame/left", "chip-7", "40(holder)", "42(die) · 43(lid)"):
        expect(table).to_contain_text(words)
    if shots:
        page.screenshot(path=f"{shots}/set_on.png", full_page=True)
    assert [f["filename"] for f in stack.rest("me", "GET", f"/sessions/{base}")["data"]["files"]] == ["phone.k"]
    kinds = {f["filename"]: f["kind"] for f in stack.rest("me", "GET", f"/sessions/{made}")["data"]["files"]}
    assert kinds["phone_on.k"] == kinds["phone_on.setdeck.json"] == "input"

    # 원본과 견주기 — 원본은 계보에서, 자리의 표가 함께
    page.get_by_role("link", name=re.compile("원본과 무엇이 다른지 보기")).first.click()
    slots = page.get_by_role("table", name="자리마다 켠 상세")
    expect(slots).to_contain_text("set.step/frame/left")
    expect(slots).to_contain_text("원래 부품")
    if shots:
        page.screenshot(path=f"{shots}/set_compare.png", full_page=True)
    open_tab(page, "개요")
    expect(page.get_by_text("자리마다 상세를 켬")).to_be_visible()
