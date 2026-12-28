#!/usr/bin/env python3
# place_fragment 의 slots — 자리 여럿을 한 번에 바꿔도 끈 자리가 그대로인지, 한 자리라도 틀리면 아무것도 쓰지 않는지 보는 회귀 시험
"""켠 자리만 상세로 바뀌는 덱(2026-12-28 · 규격 HWAXPortal docs/forge-cad/contract.md 7절).

왜 이 시험이 있나.

  세트의 자리마다 부품 앱의 상세를 넣을지 말지를 사람이 고른다. 덱은 늘 원본에서 다시 짓고, 켠 자리만 바뀐다. 조각을 하나씩 넣는 실행 여럿을 이으면
  가운데에서 멈췄을 때 반만 켠 덱이 남고, 보고서가 흩어진다.

무엇을 보나.
  A. 두 자리를 한 번에 넣은 덱 = 하나씩 두 번 넣은 덱(바이트)
  B. 끈 자리 — 부품 · 요소 · 절점 · 재질 · 섹션의 줄이 그대로 · 같은 설정이면 같은 바이트
  C. 보고서 — 자리마다의 비운 부품 · 새 부품 · 옮긴 접촉과 세트의 번호와 제목. 번호 없는 접촉은 null
  D. 한 자리라도 넣지 못하면 덱도 보고서도 임시 파일도 없다. 거절 글에 자리의 이름이 있다
  E. 인클루드 · 자리마다 다른 단위 · 플랫폼이 쓰는 YAML 꼴
  F. 설정이 틀린 것 — 파트를 나눠 쓰는 두 자리 · 같은 이름 · 빠진 칸 · 맨 위에 적은 칸

usage: test_place_fragment_slots.py <KooRemapper 바이너리>
"""
import json
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_place_fragment as T  # noqa: E402

check, c10 = T.check, T.c10


def phone(contact_b=True, share=False):
    """바닥판(1) 위에 자리표시 솔리드 둘(40 · 41)."""
    L = T.deck(share=share)
    n, e = T.box(201, 201, 41, (12, 2, 1), (16, 6, 3)) if not share else T.box(201, 201, 41, (14, 2, 1), (18, 6, 3))
    i = L.index("*ELEMENT_SOLID"); L[i:i] = n
    i = L.index("*PART"); L[i:i] = e
    i = L.index("*SECTION_SOLID"); L[i:i] = ["*PART", "holder B", c10(41, 1, 2, 0, 0, 0, 0, 0)]
    if contact_b:                                        # 번호도 제목도 없는 접촉
        L[-1:-1] = ["*CONTACT_TIED_SURFACE_TO_SURFACE", c10(41, 1, 3, 3), c10(0.1), c10(1.0, 1.0)]
    L[-1:-1] = ["*SET_PART_LIST_TITLE", "right side", c10(60, 0.0, 0.0, 0.0, 0.0), c10(41)]
    return L


FRAG = T.solid_frag(pids=(1, 2), size=(4, 4, 1))
FILES = {"phone.k": phone(), "a.k": FRAG, "b.k": FRAG}
A = """  - slot: left
    fragment: a.k
    target_pid: 40
    at: [6, 4, 1]
"""
B = """  - slot: right
    fragment: b.k
    target_pid: 41
    at: [14, 4, 1]
"""
TOP = "model: phone.k\noutput: out\n"


def go(body, files=None):
    rc, log, d = T.go(files or FILES, {}, raw=body)
    read = lambda n: open(os.path.join(d, n), "rb").read() if os.path.exists(os.path.join(d, n)) else None  # noqa: E731
    rep = read("out_place_fragment.json")
    return rc, log, d, read("out.k"), json.loads(rep) if rep else None


def one(frag, pid, at, files, model="phone.k"):
    return go("model: %s\noutput: out\nfragment: %s\ntarget_pid: %d\nat: %s\n" % (model, frag, pid, at), files)


def lines_of(raw, pid):
    """그 부품의 요소 · 절점 · *PART · 섹션 · 재질 줄."""
    L = raw.decode("utf-8").splitlines()
    out, kw, nodes = [], "", set()
    for i, l in enumerate(L):
        if l.startswith("*"):
            kw = l.strip()
        elif kw == "*ELEMENT_SOLID" and l[:1] != "$" and int(l[8:16]) == pid:
            out.append(l)
            nodes |= {int(l[k:k + 8]) for k in range(16, 80, 8)}
        elif kw == "*PART" and l[:1] != "$" and l[:10].strip() == str(pid):
            out += [L[i - 1], l]
    kw = ""
    for l in L:
        if l.startswith("*"):
            kw = l.strip()
        elif kw == "*NODE" and l[:1] != "$" and int(l[:8]) in nodes:
            out.append(l)
    return out


def part_ab():
    print("A · B. 한 번에 넣기와 끈 자리")
    rc, log, d, both, rep = go(TOP + "slots:\n" + A + B)
    check("두 자리를 한 번에 넣는다", rc == 0 and both is not None, log)
    _, _, _, first, _ = one("a.k", 40, "[6, 4, 1]", FILES)
    _, _, _, second, _ = one("b.k", 41, "[14, 4, 1]", {**FILES, "mid.k": first}, model="mid.k")
    check("하나씩 두 번 넣은 덱과 바이트까지 같다", both == second)
    check("남은 파일은 덱과 보고서뿐이다", sorted(f for f in os.listdir(d) if f not in FILES and f != "c.yaml") == ["out.k", "out_place_fragment.json"], os.listdir(d))
    rc, log, _, left, _ = go(TOP + "slots:\n" + A)
    base = ("\n".join(FILES["phone.k"]) + "\n").encode()
    check("왼쪽만 켜면 오른쪽 부품의 줄이 그대로다", rc == 0 and lines_of(left, 41) == lines_of(base, 41) and len(lines_of(base, 41)) == 11, lines_of(left, 41))
    check("왼쪽만 켜면 바닥판의 줄이 그대로다", lines_of(left, 1) == lines_of(base, 1))
    after = left.decode().splitlines()
    i = after.index("*CONTACT_TIED_SURFACE_TO_SURFACE")
    check("오른쪽만 적은 접촉과 세트가 그대로다", after[i:i + 4] == FILES["phone.k"][FILES["phone.k"].index("*CONTACT_TIED_SURFACE_TO_SURFACE"):][:4]
          and after[after.index("right side") + 2] == c10(41))
    check("같은 설정이면 같은 바이트다", go(TOP + "slots:\n" + A)[3] == left)
    check("자리 하나짜리 slots 는 그냥 넣은 것과 같다", left == first)
    return rep


def part_c(rep):
    print("C. 보고서")
    s = rep["slots"]
    check("자리의 이름과 차례", rep["format"] == "kooremapper.place_fragment_slots" and [x["slot"] for x in s] == ["left", "right"])
    check("모델과 산출의 이름은 원래 덱과 끝 덱의 것이다", {(x["result"]["model"], x["result"]["output"]) for x in s} == {("phone.k", "out.k")}, [x["result"]["model"] for x in s])
    a, b = s[0]["result"], s[1]["result"]
    check("비운 부품의 번호 · 제목 · 질량", [(p["pid"], p["title"]) for p in a["removed_parts"]] == [(40, "holder")] and T.near(a["removed_parts"][0]["mass"], 32 * 7.8e-9), a["removed_parts"])
    check("새 부품", [p["pid"] for p in a["new_parts"]] == [42, 43] and [p["pid"] for p in b["new_parts"]] == [44, 45])
    refs = [(r["keyword"], r.get("id"), r.get("title")) for r in a["references"]]
    check("접촉의 번호와 제목", ("*CONTACT_TIED_SURFACE_TO_SURFACE_ID", 11, "holder on plate") in refs, refs)
    check("제목 없는 세트는 번호만", ("*SET_PART_LIST", 50, None) in refs, refs)
    refs = [(r["keyword"], r.get("id"), r.get("title")) for r in b["references"]]
    check("번호 없는 접촉은 null 이다", ("*CONTACT_TIED_SURFACE_TO_SURFACE", None, None) in refs, refs)
    check("제목 붙은 세트", ("*SET_PART_LIST_TITLE", 60, "right side") in refs or ("*SET_PART_LIST", 60, "right side") in refs, refs)
    check("줄 번호는 원래 덱을 읽은 첫 자리에만 있다", all(r["line"] for r in a["references"]) and all(r["line"] is None for r in b["references"]))


def stops(name, body, words, files=None):
    rc, log, d, out, rep = go(body, files)
    left = sorted(f for f in os.listdir(d) if f not in (files or FILES) and f != "c.yaml")
    miss = [w for w in words if w not in log]
    check(name, rc == 1 and not left and not miss, "rc=%d 남은 것=%s 빠진 말=%s\n%s" % (rc, left, miss, log))


def part_d():
    print("D. 한 자리라도 넣지 못하면 아무것도 쓰지 않는다")
    bad = T.solid_frag(pids=(1,), extra=["*LOAD_BODY_Z", c10(1, 9810.0)])
    stops("둘째 자리의 조각에 하중이 있으면 멈춘다", TOP + "slots:\n" + A + B, ["자리 right", "LOAD_BODY"], {**FILES, "b.k": bad})
    glued = {**FILES, "phone.k": phone(share=True)}
    stops("이웃과 절점을 나눠 쓰는 자리는 이웃을 대고 멈춘다", TOP + "slots:\n" + A, ["자리 left", "rib"], glued)
    seg = phone()
    seg[-1:-1] = ["*SET_SEGMENT_TITLE", "top face", c10(70), c10(205, 206, 207, 208)]
    stops("둘째 자리의 메시에 건 세트는 번호와 제목을 대고 멈춘다", TOP + "slots:\n" + A + B, ["자리 right", "70", "top face"], {**FILES, "phone.k": seg})
    stops("없는 파트", TOP + "slots:\n" + A + B.replace("41", "77"), ["자리 right", "77"])
    stops("앞 자리가 넣은 파트는 원래 덱에 없는 번호다", TOP + "slots:\n" + A + B.replace("41", "42"), ["자리 right", "42", "원래 덱에 없다", "자리 left"])
    far = B.replace("at: [14, 4, 1]", "at: [60, 4, 1]")
    assert far != B
    stops("딴 자리에 놓인 조각은 자리의 이름을 대고 멈춘다", TOP + "slots:\n" + A + far, ["자리 right", "만나지 않는다"])
    rc, log, *_ = one("b.k", 41, "[60, 4, 1]", FILES)
    check("조각 하나짜리는 전처럼 알리기만 한다", rc == 0 and "만나지 않는다" in log, log)


def part_e():
    print("E. 인클루드 · 단위 · 플랫폼의 YAML")
    L = FILES["phone.k"]
    i, j = L.index("*NODE"), L.index("*PART")
    split = {"phone.k": L[:i] + ["*INCLUDE", "mesh.k"] + L[j:], "mesh.k": ["*KEYWORD"] + L[i:j] + ["*END"], "a.k": FRAG, "b.k": FRAG}
    stops("부품이 인클루드 안에 있으면 펼치라고 한다", TOP + "slots:\n" + A, ["flatten_includes"], split)
    rc, log, _, out, _ = go(TOP + "flatten_includes: true\nslots:\n" + A + B, split)
    check("펼쳐서 한 파일로 넣는다", rc == 0 and out is not None and b"*INCLUDE" not in out, log)
    cards = {"phone.k": L[:-1] + ["*INCLUDE", "more.k", "*END"], "more.k": ["*KEYWORD", "*DEFINE_CURVE", c10(900), "%20.1f%20.1f" % (0, 0), "%20.1f%20.1f" % (1, 1), "*END"], "a.k": FRAG, "b.k": FRAG}
    rc, log, _, out, _ = go(TOP + "slots:\n" + A + B, cards)
    check("부품이 주 덱에 있으면 인클루드를 남긴다", rc == 0 and out.count(b"*INCLUDE") == 1, log)
    kg = T.solid_frag(pids=(1, 2), size=(4, 4, 1), rho="8.9e-6", mat=["*MAT_ELASTIC_TITLE", "copper", c10(1, "8.9e-6", "120.", "0.34")])
    unit = TOP + "deck_units: t-mm-s\nslots:\n" + A + "    fragment_units: t-mm-s\n" + B + "    fragment_units: kg-mm-ms\n"
    rc, log, _, out, rep = go(unit, {**FILES, "b.k": kg})
    mass = [x["result"]["placed"]["mass"] for x in rep["slots"]] if rep else []
    check("자리마다 제 단위에서 덱의 단위로 바꾼다", rc == 0 and len(mass) == 2 and T.near(mass[0], mass[1]), (mass, log))
    for name, deck, frag in (("조각", "t-mm-s", "kg-mm-ms"), ("조각", "t-mm-s", "g-mm-ms"), ("덱", "kg-mm-ms", "t-mm-s")):
        stops("%s의 단위를 틀리게 적으면(%s → %s) 밀도로 알아보고 멈춘다" % (name, frag, deck), TOP + "deck_units: " + deck + "\nslots:\n" + A + "    fragment_units: " + frag + "\n", ["자리 left", "밀도", "fragment_units" if name == "조각" else "deck_units"])
    # 덱(강철)과 견주지 않고 적은 단위로 읽은 밀도만 본다 — 재질이 서로 다르면 1000 배 어긋난 것이 견준 값에서는 100 배 남짓으로 보인다
    def rho(value, name, units):
        frag = T.solid_frag(pids=(1, 2), size=(4, 4, 1), rho=value, mat=["*MAT_ELASTIC_TITLE", name, c10(1, value, "1.0", "0.1")])
        return TOP + "deck_units: t-mm-s\nslots:\n" + A + "    fragment_units: " + units + "\n", {**FILES, "a.k": frag}
    for value, name, units in (("2.0e-11", "foam", "t-mm-s"), ("3.0e-8", "foam", "kg-mm-ms"), ("3.0e-5", "foam", "g-mm-ms"), ("1.93e-8", "tungsten", "t-mm-s"), ("22.6e-6", "osmium", "kg-mm-ms"), ("1.2e-6", "plastic", "kg-mm-ms")):
        rc, log, *_ = go(*rho(value, name, units))
        check("단위가 맞는 %s(%s · %s)은 넣는다" % (name, value, units), rc == 0, log)
    for value, name, units, real in (("7.85e-9", "steel", "kg-mm-ms", "t-mm-s"), ("1.93e-8", "tungsten", "kg-mm-ms", "t-mm-s"), ("1.2e-6", "plastic", "t-mm-s", "kg-mm-ms"), ("1.2e-6", "plastic", "g-mm-ms", "kg-mm-ms"), ("2700.", "aluminium", "g-mm-ms", "kg-m-s")):
        conf, files = rho(value, name, units)
        stops("%s(%s)의 단위를 %s 로 적으면 멈추고 %s 라고 말한다" % (name, value, units, real), conf, ["자리 left", "fragment_units", "밀도로 보면 " + real], files)
    dumped = "model: phone.k\noutput: out\nslots:\n- slot: left\n  fragment: a.k\n  target_pids:\n  - 40\n  at:\n  - 6\n  - 4\n  - 1\n- slot: right\n  fragment: b.k\n  target_pids:\n  - 41\n  at:\n  - 14\n  - 4\n  - 1\n"
    check("플랫폼이 쓰는 꼴(들여 쓰지 않은 대시)도 같은 덱이다", go(dumped)[3] == go(TOP + "slots:\n" + A + B)[3])


def part_f():
    print("F. 틀린 설정")
    stops("두 자리가 파트 하나를 나눠 쓴다", TOP + "slots:\n" + A + B.replace("target_pid: 41", "target_pids: [40, 41]"), ["40", "left", "right"])
    stops("같은 이름의 자리", TOP + "slots:\n" + A + B.replace("right", "left"), ["같은 이름"])
    stops("이름이 없는 자리", TOP + "slots:\n" + A.replace("slot: left", "align: bottom").replace("    at: [6, 4, 1]\n", ""), ["slot"])
    stops("비울 파트가 없는 자리", TOP + "slots:\n" + A.replace("    target_pid: 40\n", ""), ["target_pid"])
    stops("맨 위에 적은 조각", TOP + "fragment: a.k\nslots:\n" + A, ["fragment", "slots"])
    stops("덱의 단위만 적었다", TOP + "deck_units: t-mm-s\nslots:\n" + A, ["fragment_units"])
    stops("조각의 단위만 적었다", TOP + "slots:\n" + A + "    fragment_units: t-mm-s\n", ["deck_units"])
    stops("빈 목록", TOP + "slots:\n", ["비었다"])
    stops("한 줄 꼴의 목록", TOP + "slots: [{slot: left, fragment: a.k}]\n", ["slots"])
    rc, log, *_ = go(TOP + "slots:\n" + A + "    colour: red\n")
    check("모르는 칸은 말하고 넘어간다", rc == 0 and "colour" in log, log)


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    T.BIN = os.path.abspath(sys.argv[1])
    T.ROOT = tempfile.mkdtemp(prefix="place_slots_")
    try:
        part_c(part_ab())
        part_d()
        part_e()
        part_f()
    finally:
        shutil.rmtree(T.ROOT, ignore_errors=True)
    print()
    for f in T.FAILS:
        print("FAIL " + f)
    print("실패 %d 건" % len(T.FAILS))
    return 1 if T.FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
