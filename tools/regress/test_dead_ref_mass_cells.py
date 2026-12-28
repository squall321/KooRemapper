#!/usr/bin/env python3
# restack · merge · fillet 회귀 — *ELEMENT_MASS 가 비운 파트 · 지운 절점을 가리키는지를 그 카드의 칸 표로 본다
"""*ELEMENT_MASS 의 끊긴 참조 (2026-12-28).

왜 이 시험이 있나.

  비운 파트 · 지운 절점을 찾는 걸음이 *ELEMENT_MASS 줄을 10 칸으로 잘라 모든 칸을 비운 파트 · 지운 절점 · 지운 요소와 견주었다. 카드는 8 칸 표고 칸 뜻이
  다르다(EID NID MASS PID · 얹는 질량은 PID ADDMASS FINMASS LCID MWD — Vol_I 19-64 ~ 19-67). 그래서 요소 번호 · 질량값 1 · 곡선 번호 1 · 세트 번호 1 이 비운 파트
  1 로 잡혀 멀쩡한 덱이 종료 코드 1 이 됐고, 여덟 자리 절점 번호는 칸이 어긋나 지운 절점에 붙은 질량을 말없이 남겼다.

무엇을 보나.
  1. 파트 칸이 아닌 1 은 말하지 않는다(rc 0 · 줄 그대로) — 폭 셋 · 쉼표 · 키워드의 `+`
  2. 파트 칸의 1 은 말한다(rc 1) — 실수 꼴 1.0 도
  3. restack 이 지운 절점에 붙은 질량 — 여덟 자리 번호도 뺀다. 8 칸 표를 10 칸씩 맞춰 쓴 줄은 게시 판이 읽던 대로 읽는다.
     단독 merge 는 질량이 쓰는 절점을 남기지만 그 절점을 쓰던 요소가 모두 합쳐졌으면 질량이 떠 있다고 말한다(게시 판은 절점 번호가 지운 요소 번호와 같을 때만 말했다)

usage: test_dead_ref_mass_cells.py <KooRemapper 바이너리>
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_fillet_pidrefs as FIL  # noqa: E402
from elem_decks import Case  # noqa: E402

FMTS = {"표준": (8, 10, 16, "*KEYWORD"), "I10": (10, 10, 16, "*KEYWORD I10=Y"), "LONG": (20, 20, 20, "*KEYWORD LONG=Y")}


def mass(iw, rw, *v):
    """EID NID MASS PID(또는 PID ADDMASS FINMASS LCID MWD) — 글로 준 칸은 실수 칸 폭"""
    return "".join("%*s" % (rw if isinstance(x, str) else iw, x) for x in v)


def model(fmt, rows, base=0, pids=(1, 1)):
    """z 로 쌓은 육면체 둘(파트 pids) · 떨어진 육면체(파트 9) — 가운데 면의 절점은 base+5 ~ base+8"""
    iw, cw, rw, head = FMTS[fmt]
    nl = lambda n, p: "%*d" % (iw, n) + "".join("%*.6f" % (rw, v) for v in p)  # noqa: E731
    c = lambda *v: "".join("%*s" % (cw, x) for x in v)  # noqa: E731
    sq = ((0, 0), (1, 0), (1, 1), (0, 1))
    N = [nl(base + 1 + z * 4 + k, (x, y, z)) for z in range(3) for k, (x, y) in enumerate(sq)]
    N += [nl(base + 101 + z * 4 + k, (x + 5, y, z)) for z in range(2) for k, (x, y) in enumerate(sq)]
    el = lambda e, p, n: "".join("%*d" % (iw, v) for v in [e, p] + [base + n + j for j in range(8)])  # noqa: E731
    L = [head, "*NODE"] + N + ["*ELEMENT_SOLID", el(1, pids[0], 1), el(2, pids[1], 5), el(301, 9, 101)]
    for p in sorted(set(pids)) + [9]:
        L += ["*PART", "p%d" % p, c(p, 1, 1)]
    L += ["*SECTION_SOLID", c(1, 1), "*MAT_ELASTIC", c(1, "7.8e-9", "2.0e5", "0.3")] + rows(iw, rw, c, base) + ["*END", ""]
    return "\n".join(L)


LAYER = "    thickness: 0.6666666666\n    num_elements: 1\n    material_card: |\n      *MAT_ELASTIC\n        MID001  7.85E-09    210000       0.3\n"
CURVE = lambda c: ["*DEFINE_CURVE", c(1), "%20s%20s" % (0, 0), "%20s%20s" % (1, 1)]  # noqa: E731
# 파트를 가리키지 않는 1 · 2 — 요소 번호 · 질량값 · 곡선 · MWD · 세트 번호 · 행렬 값
QUIET = {
    "요소 번호 1": lambda iw, rw, c, b: ["*ELEMENT_MASS", mass(iw, rw, 1, b + 101, "2.5e-3")],
    "질량값 1": lambda iw, rw, c, b: ["*ELEMENT_MASS", mass(iw, rw, 9001, b + 101, "1")],
    "쉼표 · 질량값 1": lambda iw, rw, c, b: ["*ELEMENT_MASS", "9001,%d,1" % (b + 101)],
    "다른 파트 9": lambda iw, rw, c, b: ["*ELEMENT_MASS", mass(iw, rw, 1, b + 101, "1", 9)],
    "_PART 의 곡선 1": lambda iw, rw, c, b: ["*ELEMENT_MASS_PART", mass(iw, rw, 9, "0.5", "0.0", 1, 0)] + CURVE(c),
    "_PART 의 MWD 1": lambda iw, rw, c, b: ["*ELEMENT_MASS_PART", mass(iw, rw, 9, "0.5", "0.0", 0, 1)],
    "_PART_SET 의 세트 1": lambda iw, rw, c, b: ["*SET_PART_LIST", c(1), c(9), "*ELEMENT_MASS_PART_SET", mass(iw, rw, 1, "0.5", "0.0", 0, 0)],
    "_NODE_SET 의 세트 1": lambda iw, rw, c, b: ["*SET_NODE_LIST", c(1), c(b + 101, b + 102), "*ELEMENT_MASS_NODE_SET", mass(iw, rw, 9001, 1, "0.5")],
    "_MATRIX 의 좌표계 · 값 1": lambda iw, rw, c, b: ["*ELEMENT_MASS_MATRIX", c(9001, b + 101, 0), c(1, 0), c(0), c(1)],
    "`+` · 요소 번호 5": lambda iw, rw, c, b: ["*ELEMENT_MASS+", mass(20, 20, 5, b + 101, "5")],
}
SAID = {
    "파트 칸 1": lambda iw, rw, c, b: ["*ELEMENT_MASS", mass(iw, rw, 9001, b + 101, "2.5e-3", 1)],
    "파트 칸 1.0": lambda iw, rw, c, b: ["*ELEMENT_MASS", "9001,%d,2.5e-3,1.0" % (b + 101)],
    "_NODE_SET 의 파트 칸 1": lambda iw, rw, c, b: ["*SET_NODE_LIST", c(7), c(b + 101), "*ELEMENT_MASS_NODE_SET", mass(iw, rw, 9001, 7, "0.5", 1)],
    "_PART 의 파트 1": lambda iw, rw, c, b: ["*ELEMENT_MASS_PART", mass(iw, rw, 1, "0.5", "0.0", 0, 0)],
    "공백으로 가른 줄의 파트 1": lambda iw, rw, c, b: ["*ELEMENT_MASS", "9001 %d 2.5e-3 1" % (b + 101)],
}


def main():
    c = Case(sys.argv[1], "massref")

    def run(op, text):
        if os.path.exists(c.path("o.k")):
            os.remove(c.path("o.k"))
        c.put("m.k", text)
        if op == "restack":
            c.put("c.yaml", "model: m.k\noutput: o.k\ntarget_pid: 1\ndirection: z\nlayers:\n" + "".join("  - title: L%d\n" % k + LAYER for k in range(3)))
        else:
            c.put("c.yaml", 'model: m.k\noutput: o.k\ndirection: z\nmethod: vrh\nmerge:\n  - pids: [1, 2]\n    name: "one"\n')
        rc, log = c.run(op, "c.yaml")
        t = open(c.path("o.k"), encoding="utf-8").read() if os.path.exists(c.path("o.k")) else ""
        return rc, log, [l for l in t.splitlines() if not l.startswith("$")]

    pids = {"restack": (1, 1), "merge": (1, 2)}
    print("1. 파트 칸이 아닌 1")
    for op in pids:
        for fmt in FMTS if op == "merge" else ("표준", "I10"):   # restack 은 long 덱을 거절한다
            bad = []
            for name, rows in QUIET.items():
                text = model(fmt, rows, pids=pids[op])
                rc, log, t = run(op, text)
                want = [l for l in text.splitlines() if "9001" in l or "2.5e-3" in l]
                if rc != 0 or "*ELEMENT_MASS" in log or not all(l in t for l in want):
                    bad.append((name, rc, [l for l in log.splitlines() if "MASS" in l][:2]))
            c.check("%s · %s — 말하지 않고 rc 0(카드 %d)" % (op, fmt, len(QUIET)), not bad, bad)
    print("2. 파트 칸의 1")
    for fmt in ("표준", "I10"):
        for name, rows in SAID.items():
            rc, log, t = run("restack", model(fmt, rows))
            c.check("restack · %s · %s — rc 1 이고 그 줄을 말한다" % (fmt, name), rc == 1 and "[PID]" in log and "*ELEMENT_MASS" in log, log[-500:])
    rc, log, t = run("merge", model("표준", SAID["파트 칸 1"], pids=(1, 2)))
    c.check("merge · 파트 칸 1 — 말한다", "*ELEMENT_MASS" in log, log[-500:])
    print("3. 지운 절점에 붙은 질량")
    for base in (0, 10000000):
        for fmt in ("표준", "I10"):
            rows = lambda iw, rw, cc, b: ["*ELEMENT_MASS", mass(iw, rw, 9001, b + 5, "2.5e-3"), mass(iw, rw, b + 6, b + 101, "3.5e-3")]  # noqa: E731
            rc, log, t = run("restack", model(fmt, rows, base))
            c.check("restack · %s · 절점 %d — 그 줄만 빼고 rc 1" % (fmt, base + 5), rc == 1 and "[NODE]" in log and not any("2.5e-3" in l for l in t) and any("3.5e-3" in l for l in t), log[-500:])
    ten = {"번호 8001": (8001, "1.000"), "번호 80": (80, "1.000"), "번호 8001 · 질량 1": (8001, "1"), "번호 80 · 질량 1": (80, "1")}
    for name, (eid, m) in ten.items():
        rows = lambda iw, rw, cc, b: ["*ELEMENT_MASS", "%10d%10d%10s" % (eid, 6, m), "%10d%10d%10s" % (eid + 1, 101, m)]  # noqa: E731
        rc, log, t = run("restack", model("표준", rows))
        c.check("restack · 10 칸씩 맞춘 줄 · %s — 지운 절점의 줄만 빠진다" % name,
                rc == 1 and "[NODE]" in log and not any(l.startswith("%10d%10d" % (eid, 6)) for l in t) and any(l.startswith("%10d%10d" % (eid + 1, 101)) for l in t), log[-500:])
    for n, want in ((5, 1), (1, 0)):   # 5 는 합친 덩이 속 절점(질량만 남아 떠 있다), 1 은 새 육면체의 꼭짓점
        rows = lambda iw, rw, cc, b: ["*ELEMENT_MASS", mass(iw, rw, 9001, b + n, "2.5e-3")]  # noqa: E731
        rc, log, t = run("merge", model("표준", rows, pids=(1, 2)))
        c.check("merge · 질량이 붙은 절점 %d — rc %d · 절점과 질량은 남는다" % (n, want),
                rc == want and ("새 메시와 이어지지 않습니다" in log) == bool(want) and any("2.5e-3" in l for l in t) and any(l.startswith("%8d " % n) and l.count(".") == 3 for l in t), log[-500:])
    print("4. fillet")
    F = {"요소 번호 1": (["*ELEMENT_MASS", mass(8, 16, 1, 9, "2.5e-3")], False), "질량값 1": (["*ELEMENT_MASS", mass(8, 16, 9001, 9, "1")], False), "파트 칸 1": (["*ELEMENT_MASS", mass(8, 16, 9001, 9, "2.5e-3", 1)], True)}
    for i, (name, (rows, want)) in enumerate(F.items()):
        rc, log, t = FIL.one(c.b, c.d, "f%d" % i, FIL.deck(rows))
        c.check("fillet · %s — %s" % (name, "rc 1 이고 말한다" if want else "rc 0 이고 말하지 않는다"), rc == int(want) and any("*ELEMENT_MASS" in l for l in FIL.pidref(t)) == want, log[-400:])
    c.done()
    return 1 if c.fails else 0


if __name__ == "__main__":
    sys.exit(main())
