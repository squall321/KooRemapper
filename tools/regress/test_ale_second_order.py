#!/usr/bin/env python3
# ale 가 20 · 10 절점 파트의 요소식만 바꾸고 2차 카드를 남기는 대신 멈추는지 잰다
"""**ale 는 1차 솔리드만** (2026-12-23).

왜 이 시험이 있나 — ale 는 ale_parts 파트의 섹션 ELFORM 을 11 로 바꾼다. 그 파트의 요소가 20 절점(*ELEMENT_SOLID_H20 · 옵션 없는 두 줄 카드) · 10 절점
사면체면 카드는 그대로 남아, 8 절점 요소식 아래 2차 카드인 덱을 rc 0 으로 냈다(옛 꼴은 둘째 줄이 다음 요소로 읽힌다). 파일을 쓰지 않고 rc 1 로
멈추고, 먼저 elform 으로 1차로 내리는 길을 말한다. 그 길이 정말 통하는지도 잰다.

usage: test_ale_second_order.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]
I10 = lambda *v: "".join("%10s" % x for x in v)
I8 = lambda *v: "".join("%8d" % x for x in v)
HEX = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
HEDGE = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)]
TEDGE = [(0, 1), (1, 2), (2, 0), (1, 3), (2, 3), (0, 3)]
TET = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:700]))


def part(pid, kind, elform, keyword):
    """파트 하나(요소 둘 — 둘은 이어지지 않는다)의 절점 줄 · 요소 블록"""
    nodes, rows = [], [keyword]
    for e in range(2):
        eid, base = 10 * pid + e + 1, 1000 * pid + 100 * e
        c = HEX if kind != "tet" else TET
        at = [(x + 3 * e, y + 5 * pid, z) for x, y, z in c]
        for a, b in HEDGE if kind == "hex20" else TEDGE if kind == "tet" else []:
            at.append(tuple((at[a][k] + at[b][k]) / 2 for k in range(3)))
        ids = [base + k + 1 for k in range(len(at))]
        nodes += ["%8d%16.4f%16.4f%16.4f" % ((i,) + p) for i, p in zip(ids, at)]
        if kind == "tet4":
            ids = ids[:4] + [ids[3]] * 4
        rows += [I8(eid, pid)] + [I8(*ids[k:k + 10]) for k in range(0, len(ids), 10)] if kind != "hex8" else [I8(eid, pid, *ids)]
    return nodes, rows, ["*PART", "P%d" % pid, I10(pid, pid, 1), "*SECTION_SOLID", I10(pid, elform)]


def deck(p1, include=False):
    """PID 1 은 p1, PID 2 는 8 절점(ELFORM 1). include 면 PID 1 의 절점 · 요소가 i.k 에 있다"""
    n1, e1, c1 = part(1, *p1)
    n2, e2, c2 = part(2, "hex8", 1, "*ELEMENT_SOLID")
    tail = c1 + c2 + ["*MAT_ELASTIC", I10(1, "1e-9", 1000.0, 0.3)]
    if include:
        return "\n".join(["*KEYWORD", "*NODE"] + n2 + e2 + tail + ["*INCLUDE", "i.k", "*END"]) + "\n", "\n".join(["*KEYWORD", "*NODE"] + n1 + e1 + ["*END"]) + "\n"
    return "\n".join(["*KEYWORD", "*NODE"] + n1 + n2 + e1 + e2 + tail + ["*END"]) + "\n", ""


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="aso_")

    def run(op, text, inc, body, keep=False):
        for f in os.listdir(d):
            if not keep:
                os.remove(os.path.join(d, f))
        for n, t in (("m.k", text), ("i.k", inc), ("c.yaml", body)):
            if t:
                open(os.path.join(d, n), "w").write(t)
        p = subprocess.run([b, op, "c.yaml"], capture_output=True, text=True, timeout=120, cwd=d, encoding="utf-8", errors="replace")
        o = os.path.join(d, "o.k")
        return p.returncode, p.stdout + p.stderr, open(o).read() if os.path.exists(o) else None

    ale = lambda pid, more="": "model: m.k\noutput: o.k\nale_parts:\n  - pid: %d\n    material: water\n%s" % (pid, more)
    forms = (("*ELEMENT_SOLID_H20", ("hex20", 23, "*ELEMENT_SOLID_H20"), "20"), ("옛 꼴 20 절점(ELFORM 23)", ("hex20", 23, "*ELEMENT_SOLID"), "20"),
             ("10 절점 사면체(ELFORM 16)", ("tet", 16, "*ELEMENT_SOLID"), "10"), ("10 절점 사면체(ELFORM 17)", ("tet", 17, "*ELEMENT_SOLID"), "10"),
             ("10 절점 카드에 ELFORM 13", ("tet", 13, "*ELEMENT_SOLID"), "10"))
    try:
        for name, p1, n in forms:
            for where, inc, more in (("주 덱", False, ""), ("인클루드의 요소", True, ""), ("인클루드를 펼쳐서", True, "flatten_includes: true\n")):
                text, i = deck(p1, inc)
                rc, out, L = run("ale", text, i, ale(1, more))
                err = " ".join(l for l in out.splitlines() if "[ERROR]" in l)
                check("%s · %s — rc 1 · 출력 없음 · PID 와 수 · elform 의 길" % (name, where), rc == 1 and L is None and "PID 1" in err and n + " 절점 2 개" in err and "첫 EID 11" in err and "elform" in err,
                      (rc, L is None, out[-500:]))
            text, i = deck(p1)
            rc, out, L = run("ale", text, i, ale(2))
            check("%s — 1차인 PID 2 만 바꾸면 그대로 된다" % name, rc == 0 and L and I10(2, 11) in L and I10(1, p1[1]) in L, (rc, out[-400:]))
            rc, out, L = run("ale", text, i, ale(2, "fsi_pids: [1]\n"))
            check("%s — 구조 쪽(fsi_pids)이면 막지 않는다" % name, rc == 0 and L is not None, (rc, out[-400:]))
        for name, p1, down in (("*ELEMENT_SOLID_H20", forms[0][1], 1), ("옛 꼴 20 절점", forms[1][1], 1), ("10 절점 사면체", forms[2][1], 10)):
            text, i = deck(p1)
            rc, out, L = run("elform", text, i, "base_model: m.k\noutput: o\noperations:\n  - type: elform\n    target_elform: %d\n    target_pid: 1\n" % down)
            rc2, out2, L2 = run("ale", L or "", "", ale(1)) if L else (None, "", None)
            back = subprocess.run([b, "info", "o.k", "--strict"], capture_output=True, text=True, timeout=120, cwd=d, encoding="utf-8", errors="replace").stdout if L2 else ""
            check("%s — 말한 길(elform %d → ale)이 통한다" % (name, down), rc == 0 and rc2 == 0 and L2 and I10(1, 11) in L2 and "Elements:                4" in back, (rc, rc2, out2[-300:], back[-500:]))
        # LS-DYNA 가 읽으며 2차로 올리는 변환 옵션 — 카드는 1차지만 요소는 2차가 된다
        for kw, kind, ef in (("*ELEMENT_SOLID_H8TOH20", "hex8_2", 23), ("*ELEMENT_SOLID_TET4TOTET10", "tet4", 16)):
            text, i = deck((kind, ef, kw))
            rc, out, L = run("ale", text, i, ale(1))
            err = " ".join(l for l in out.splitlines() if "[ERROR]" in l)
            check("변환 옵션 %s — rc 1 · 출력 없음 · 옵션을 떼라고 말한다" % kw, rc == 1 and L is None and "PID 1" in err and kw in err and "옵션을 떼" in err, (rc, out[-500:]))
        text, i = deck(("hex8", 1, "*ELEMENT_SOLID"))
        rc, out, L = run("ale", text, i, ale(1))
        check("8 절점 파트는 예전처럼 바뀐다", rc == 0 and L and I10(1, 11) in L, (rc, out[-400:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)

    print()
    if FAILS:
        print("FAIL %d (OK %d)" % (len(FAILS), N[0] - len(FAILS)))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % N[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
