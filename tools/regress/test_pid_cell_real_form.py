#!/usr/bin/env python3
# 비운 파트의 번호를 실수 꼴(40.0 · 4.0e1)로 적은 카드도 정수로 적은 카드와 똑같이 옮기거나 말하는지 보는 회귀 시험
"""번호 칸의 실수 꼴 정수 (2026-12-28).

왜 이 시험이 있나.

  비운 파트를 가리키는 카드를 옮기는 걸음은 번호 칸을 숫자 글자로만 읽었다. LS-DYNA 는 정수 칸의 `40.0` 을 40 으로 읽으므로, 그렇게 적은
  세트 · 접촉 · 초기 속도 · 강제 운동 · 이력 · 강체 묶음은 요소가 없는 파트를 가리킨 채 종료 코드 0 으로 남았다.

무엇을 보나.
  1. place_fragment — 카드 열여덟을 `40` · `40.0` · `4.0e1` · 쉼표 `40.` 으로 적어 산출(옮긴 카드 · 종료 코드)이 `40` 과 같다
  2. restack · fillet · cnrb2spring — 같은 카드를 실수 꼴로 적어도 `1` 로 적은 것과 같다
  3. 칸 뜻을 모르는 줄은 그대로 — 배율 · 질량 `40.0` 을 파트 40 으로 의심하지 않는다. `_ID` 이력의 제목과 `_COLUMN` 의 속성 칸도 번호가 아니다

★ 는 12-27 게시 판(d7fbea2f)에서 빨간 항이다 — 23.

usage: test_pid_cell_real_form.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_cnrb2spring as CNRB  # noqa: E402
import test_fillet_pidrefs as FIL  # noqa: E402
import test_place_fragment as PF  # noqa: E402

FAILS = []
c10 = PF.c10
FORMS = ("40.0", "4.0e1", "40.")


def check(name, ok, detail=""):
    print("  %-100s %s" % (name, "OK" if ok else "FAIL"))
    if not ok:
        FAILS.append("%s   %s" % (name, str(detail)[-900:]))


CURVE = ["*DEFINE_CURVE", c10(7), "%20s%20s" % (0, 0), "%20s%20s" % (1, 1)]
# 키워드 → (파트 번호를 적은 카드 줄, 뒤에 붙는 줄)
CARDS = {
    "*SET_PART_LIST": lambda p: [c10(50), c10(1, p)],
    "*SET_PART_LIST_GENERATE": lambda p: [c10(70), c10(p, p)],
    "*SET_PART_COLUMN": lambda p: [c10(71), c10(p, 0.5)],
    "*SET_PART_GENERAL": lambda p: [c10(72), c10("PART", p, 1)],
    "*SET_NODE_GENERAL": lambda p: [c10(72), c10("PART", p)],
    "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE": lambda p: [c10(p, 1, 3, 3), c10(0.1), c10(1.0)],
    "*INITIAL_VELOCITY_GENERATION": lambda p: [c10(p, 2, 0.0, 0.0, 0.0, -1000.0), c10(0, 0, 0)],
    "*BOUNDARY_PRESCRIBED_MOTION_RIGID": lambda p: [c10(p, 3, 0, 7, "1.0")] + CURVE,
    "*DATABASE_HISTORY_PART": lambda p: [c10(1, p)],
    "*DATABASE_HISTORY_PART_ID": lambda p: [c10(p) + "holder top"],
    "*CONSTRAINED_RIGID_BODIES": lambda p: [c10(1, p)],
    "*DAMPING_PART_STIFFNESS": lambda p: [c10(p, 0.1)],
    "*DAMPING_PART_MASS": lambda p: [c10(p, 7, 1.0, 0)] + CURVE,
    "*LOAD_GRAVITY_PART": lambda p: [c10(p, 3, 7)] + CURVE,
    "*DEFORMABLE_TO_RIGID": lambda p: [c10(p, 0)],
    "*PART_MOVE": lambda p: ["%8s%16s%16s%16s%8s" % (p, 0, 0, 0, 0)],
    "*MAT_ADD_THERMAL_EXPANSION": lambda p: [c10(p, 0, 1e-5)],
    "*CONTACT_ENTITY": lambda p: [c10(p, 1, 50, 2)] + [c10(0)] * 5,
}


def phone(rows):
    d = PF.deck(contact=False)
    return d[:d.index("*SET_PART_LIST")] + rows + ["*END"]


def number(cell):
    try:
        return float(cell)
    except ValueError:
        return cell


def placed(rows, kw):
    """→ (종료 코드, 산출의 그 카드(칸의 값), 화면이 그 카드를 말하나)"""
    rc, log, o, _, _ = PF.run({"phone.k": phone(rows), "part.k": PF.solid_frag()})
    return rc, [[[number(x) for x in PF.cells(l)] for l in d] for d in o.of(kw)] if o else None, any(kw in l for l in log.splitlines()), log


def part_1():
    print("1. place_fragment")
    for kw, card in CARDS.items():
        want = placed([kw] + card(40), kw)
        bad = []
        for form in FORMS:
            got = placed([kw] + card(form), kw)
            if got[:3] != want[:3]:
                bad.append((form, got[:3], want[:3], got[3][-300:]))
        check("%s%s — 실수 꼴로 적은 40 도 40 과 같다(rc %d)" % ("" if kw == "*MAT_ADD_THERMAL_EXPANSION" else "★", kw, want[0]), not bad, bad[:2])
    want = placed(["*SET_PART_LIST", "50", "1,40"], "*SET_PART_LIST")
    got = placed(["*SET_PART_LIST", "50", "1,40.0"], "*SET_PART_LIST")
    check("★*SET_PART_LIST — 쉼표로 적은 줄도 같다", got[:3] == want[:3] and got[0] == 0, (got[:3], want[:3]))


def restack(binary, root, tag, rows):
    n1, e1 = PF.box(1, 1, 1, (0, 0, 0), (1, 1, 1))
    n2, e2 = PF.box(101, 101, 2, (0, 0, 2), (1, 1, 3))
    L = ["*KEYWORD", "*NODE"] + n1 + n2 + ["*ELEMENT_SOLID"] + e1 + e2 + ["*PART", "p", c10(1, 1, 1), "*PART", "q", c10(2, 1, 1), "*SECTION_SOLID", c10(1, 1),
         "*MAT_ELASTIC", c10(1, "7.8e-9", "2.e5", "0.3")] + rows + ["*END", ""]
    d = os.path.join(root, tag)
    os.makedirs(d)
    layer = "    thickness: 0.5\n    num_elements: 1\n    material_card: |\n      *MAT_ELASTIC\n        MID001  7.85E-09    210000       0.3\n"
    CNRB.w(os.path.join(d, "a.k"), "\n".join(L))
    CNRB.w(os.path.join(d, "r.yaml"), "model: a.k\noutput: o.k\ntarget_pid: 1\ndirection: z\nlayers:\n  - title: L1\n" + layer + "  - title: L2\n" + layer)
    p = subprocess.run([binary, "restack", "r.yaml"], cwd=d, capture_output=True, text=True, timeout=120)
    t = open(os.path.join(d, "o.k"), encoding="utf-8").read() if os.path.exists(os.path.join(d, "o.k")) else ""
    return p.returncode, t, p.stdout + p.stderr


def part_2(binary, root):
    print("2. restack · fillet · cnrb2spring")
    refs = {"*SET_PART_LIST": lambda p: [c10(50), c10(2, p)], "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE": lambda p: [c10(p, 2, 3, 3), c10(0.1), c10(1.0)],
            "*DATABASE_HISTORY_PART": lambda p: [c10(p)], "*DAMPING_PART_STIFFNESS": lambda p: [c10(p, 0.1)]}
    for i, (kw, card) in enumerate(refs.items()):
        def body(t):
            return [b for b in PF.blocks(t.splitlines()) if b[0].startswith(kw) or b[0].startswith("*SET_PART")]
        a, b = (restack(binary, root, "rs%d%s" % (i, x), [kw] + card(x)) for x in ("1", "1.0"))
        same = a[0] == b[0] and [x for x in body(a[1])] == [x for x in body(b[1])] if a[0] == 0 else a[0] == b[0] and kw in b[2]
        check("%srestack %s 1.0 — 1 과 같다(rc %d)" % ("" if "DAMPING" in kw else "★", kw, a[0]), same, (a[0], b[0], body(a[1]), body(b[1])))
    for i, (kw, card) in enumerate({"*SET_PART_LIST": lambda p: [c10(7), c10(p, 2)], "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE": lambda p: [c10(p, 2, 3, 3), c10(0.1), c10(1.0)],
                                    "*DAMPING_PART_MASS": lambda p: [c10(p, 0, 1.0)]}.items()):
        a, b = (FIL.one(binary, root, "f%d%s" % (i, x), FIL.deck([kw] + card(x))) for x in ("1", "1.0"))
        ref = [[l.replace("1.0 ", "  1 ") for l in FIL.pidref(t)] for t in (a[2], b[2])]
        check("%sfillet %s 1.0 — 1 과 같다(rc %d)" % ("" if "DAMPING" in kw else "★", kw, a[0]), a[0] == b[0] and len(ref[0]) == len(ref[1]) > 0 and ref[0][0] == ref[1][0], (a[0], b[0], ref))
    rcs = []
    for x in ("1201", "1201.0"):
        d = os.path.join(root, "c" + x)
        os.makedirs(d)
        CNRB.w(os.path.join(d, "a.k"), CNRB.shell_deck(extra_cards="*DAMPING_PART_STIFFNESS\n" + c10(x, 0.1)))
        CNRB.w(os.path.join(d, "a.yaml"), "model: a.k\noutput: o.k\naxis: z\n")
        rcs.append(CNRB.run(binary, d, "cnrb2spring", "a.yaml"))
    check("cnrb2spring — 지운 CNRB 의 파트를 1201.0 으로 적은 감쇠 카드도 rc 1", [r[0] for r in rcs] == [1, 1] and "*DAMPING_PART_STIFFNESS" in rcs[1][1], [r[0] for r in rcs])


def part_3():
    print("3. 번호가 아닌 칸")
    quiet = {
        "배율 40.0": ["*DEFINE_TRANSFORMATION", c10(5), c10("SCALE", "40.0", "40.0", "40.0")],
        "곡선의 배율": ["*DEFINE_CURVE", c10(9, 0, "40.0", "40.0"), "%20s%20s" % (0, 0), "%20s%20s" % ("40.0", "40.0")],
        "집중질량": ["*ELEMENT_MASS", "900,1,40.0,1"],
        "이력 _ID 의 제목": ["*DATABASE_HISTORY_PART_ID", c10(1) + "40 40.0"],
        "_COLUMN 의 속성": ["*SET_PART_COLUMN", c10(71), c10(1, "40.0", 0, 0, 0)],
    }
    for name, rows in quiet.items():
        rc, out, _, log = placed(rows, rows[0])
        said = [l for l in log.splitlines() if rows[0] in l and "40" in l and ("[WARN]" in l or "[ERROR]" in l)]
        check("%s — 파트 40 으로 읽지 않는다(rc 0 · 카드 그대로 · 말 없음)" % name, rc == 0 and out == [[[number(x) for x in PF.cells(l)] for l in rows[1:]]] and not said, (rc, out, said, log[-400:]))


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    PF.BIN = binary = os.path.abspath(sys.argv[1])
    PF.ROOT = root = tempfile.mkdtemp(prefix="pid_real_")
    try:
        part_1()
        part_2(binary, root)
        part_3()
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("\n실패 %d" % len(FAILS))
    for f in FAILS:
        print("  - " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
