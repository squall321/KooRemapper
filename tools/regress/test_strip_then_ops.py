#!/usr/bin/env python3
# assemble 에서 strip 뒤의 op 이 지운 요소 · 절점 · 파트 · 재질을 보지 않는지 — 한 번에 · 두 걸음 견주기
"""**strip 뒤의 op** (2026-12-23).

왜 이 시험이 있나.

  assemble 의 strip 은 덱 줄만 지우고 처음 읽은 메시를 그대로 두었다. 그래서 `*ELEMENT` 를 지운 뒤의 refine · convert · split · merge … 가 지운
  요소를 쪼개거나 합쳐 덱에 되살렸고(rc 0), `*NODE` 를 지운 뒤에도 하중 · 경계가 없는 절점을 가리키는 카드를 냈다. 같은 두 걸음(strip 의
  산출을 다음 base_model 로)은 rc 1 이거나 다른 덱이었다. 이제 뒤 op 은 남은 줄을 다시 읽은 메시를 본다.

  A 지운 것마다 · op 마다 — 한 번에와 두 걸음의 rc 가 같고, rc 0 이면 키워드마다 카드 줄 수 · 파트마다 요소 수가 같다(새 번호는 다를 수 있다 —
    한 실행의 번호 커서는 내리지 않는다). 겹친 요소 번호가 없다
  B 값 — 지운 요소가 되살아나지 않는다 · 남긴 요소는 쪼개진다 · 메시와 무관한 카드를 지우면 예전 그대로다
  C 솔리드와 셸이 같은 번호를 쓰는 덱에서 셸을 지우면 솔리드가 쪼개진다(리더의 요소 표는 번호 하나에 요소 하나라 처음엔 셸만 보였다)
  D 리더가 요소를 잃는 덱의 거절은 맨 앞에 이어진 strip 이 끝난 뒤에 판정한다 — 그때도 잃으면 rc 1 · 덱 없음. strip 이 첫 단계가 아니면 읽은 자리에서
    거절한다. strip 하나뿐인 설정 · strip 이 여럿인 설정 · 절점 칸이 모자란 카드도 같다

usage: test_strip_then_ops.py <KooRemapper 바이너리>
"""
import collections
import itertools
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-96s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:500]))


I8 = lambda *v: "".join("%8d" % x for x in v)
I10 = lambda *v: "".join("%10s" % x for x in v)


def deck(shell_from=None):
    """PID 1 · 2 — z 로 쌓은 2 x 2 육면체 판 · PID 3 — 맨 위 면의 셸(번호는 shell_from 부터)"""
    L, nid = ["*KEYWORD", "*NODE"], {}
    for z, y, x in itertools.product(range(3), repeat=3):
        nid[x, y, z] = len(nid) + 1
        L.append("%8d%16.6f%16.6f%16.6f" % (nid[x, y, z], x, y, z))
    L.append("*ELEMENT_SOLID")
    eid = 0
    for z, y, x in itertools.product(range(2), repeat=3):
        eid += 1
        L.append(I8(eid, z + 1, *[nid[x + a, y + b, z + c] for c in (0, 1) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]))
    L.append("*ELEMENT_SHELL")
    eid = eid if shell_from is None else shell_from - 1
    for y, x in itertools.product(range(2), repeat=2):
        eid += 1
        L.append(I8(eid, 3, *[nid[x + a, y + b, 2] for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]))
    for p in (1, 2, 3):
        L += ["*PART", "p%d" % p, I10(p, p, p)]
        L += ["*SECTION_SOLID", I10(p, 1)] if p < 3 else ["*SECTION_SHELL", I10(p, 2, "1.0", 3), I10(*["0.1"] * 4)]
        L += ["*MAT_ELASTIC", I10(p, "7.85e-9", "%.1f" % (1000.0 * p), "0.3")]
    L += ["*SET_NODE_LIST", I10(7), I10(1, 2, 3)]
    return "\n".join(L + ["*END"]) + "\n"


OPS = {
    "refine": "  - type: refine\n    target_pid: 1\n",
    "split": "  - type: split\n    target_pid: 1\n    direction: z\n    factor: 2\n",
    "hex20": "  - type: hex20\n    target_pid: 1\n",
    "merge": "  - type: merge\n    pids: [1, 2]\n    name: M\n    direction: z\n",
    "disconnect": "  - type: disconnect\n    mode: full\n    target_pid: 1\n",
    "offset": "  - type: offset\n    source_pid: 2\n    element_type: solid\n    offset_direction: +z\n    thickness: 0.5\n    num_layers: 1\n"
              "    connection_mode: none\n    material_card: |\n      *MAT_ELASTIC\n           @MID@  7.85E-09    210000       0.3\n",
    "load": "  - type: load\n    loads:\n      - part: 2\n        mode: pressure\n        value: 1.0\n        select: direction\n        direction: [0, 0, 1]\n",
    "boundary": "  - type: boundary\n    boundaries:\n      - part: 1\n        dof: xyz\n        select: all\n",
    "elform": "  - type: elform\n    target_pid: 1\n    target_elform: 2\n",
    "restack": "  - type: restack\n    target_pid: 1\n    direction: z\n    layers:\n      - thickness: 0.5\n        material_card: |\n          *MAT_ELASTIC\n"
               "               @MID@   7.85E-9    1000.0       0.3\n      - thickness: 0.5\n        material_card: |\n          *MAT_ELASTIC\n"
               "               @MID@   7.85E-9    2000.0       0.3\n",
}
STRIPS = ["*ELEMENT", "*ELEMENT_SOLID", "*ELEMENT_SHELL", "*NODE", "*PART", "*SECTION", "*MAT", "*SET_NODE"]


def run(binary, cwd, *args):
    p = subprocess.run([binary, *args], capture_output=True, text=True, timeout=300, cwd=cwd, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def shape(path):
    """(키워드 → 카드 줄 수, (족, PID) → 요소 수, 겹친 요소 번호)"""
    if not os.path.exists(path):
        return None
    cards, el, eids, kw = collections.Counter(), collections.Counter(), collections.Counter(), ""
    for l in open(path, encoding="utf-8", errors="replace"):
        l = l.rstrip("\n")
        if l[:1] == "*":
            kw = l.split()[0]
        elif l[:1] != "$" and l.strip():
            cards[kw] += 1
            if kw in ("*ELEMENT_SOLID", "*ELEMENT_SHELL"):
                f = [int(l[i:i + 8]) for i in range(0, len(l.rstrip()), 8)]
                if len(f) in (6, 10):
                    el[kw[9:], f[1]] += 1
                    eids[f[0]] += 1
    return cards, el, [e for e, k in eids.items() if k > 1]


def both(b, d, src, strip, op):
    """한 번에 · 두 걸음 — [(rc, 산출의 꼴, 출력)]"""
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d + "/one")
    sy = '  - type: strip\n    keywords: ["%s"]\n' % strip
    for at, name, base, ops in ((d + "/one", "x.yaml", "m.k", sy + op), (d, "s.yaml", "m.k", sy), (d, "y.yaml", "s.k", op)):
        if not os.path.exists(at + "/m.k"):
            open(at + "/m.k", "w").write(src)
        open(at + "/" + name, "w").write("base_model: %s\noutput: %s\noperations:\n%s" % (base, "s" if name == "s.yaml" else "o", ops))
    r1, o1 = run(b, d + "/one", "assemble", "x.yaml")
    rs, _ = run(b, d, "assemble", "s.yaml")
    r2, o2 = run(b, d, "assemble", "y.yaml")
    return (r1, shape(d + "/one/o.k"), o1), (r2 if rs == 0 else 99, shape(d + "/o.k"), o2)


def chain(b, d, src, ops):
    """strip 할 키워드(글) 또는 op 이름(OPS)을 차례로 적은 한 번의 실행 — (rc, 산출의 꼴, 출력). 산출 자리에 먼저 있던 파일은 '옛 산출'"""
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    open(d + "/m.k", "w").write(src)
    open(d + "/o.k", "w").write("옛 산출\n")
    body = "".join('  - type: strip\n    keywords: ["%s"]\n' % o if o[0] == "*" else OPS[o] for o in ops)
    open(d + "/x.yaml", "w").write("base_model: m.k\noutput: o\noperations:\n" + body)
    rc, out = run(b, d, "assemble", "x.yaml")
    same = open(d + "/o.k", encoding="utf-8", errors="replace").read() == "옛 산출\n"
    return rc, None if same else shape(d + "/o.k"), out


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="stp_")
    try:
        print("[A 한 번에와 두 걸음]")
        for s in STRIPS:
            bad = []
            done = 0
            for name, op in OPS.items():
                if s == "*PART" and name in ("restack", "offset"):   # `*PART` 가 없는 덱에서는 요소가 쓰는 PID 를 모르고 새 파트에 1 부터 준다 — 두 걸음 쪽이 틀리다
                    continue
                one, two = both(b, d + "/w", deck(), s, op)
                done += one[0] == 0
                if one[0] != two[0] or (one[1] and one[1][:2]) != (two[1] and two[1][:2]) or (one[1] and one[1][2] and name != "hex20"):
                    bad.append((name, one[0], two[0], one[1] and dict(one[1][1]), two[1] and dict(two[1][1]), one[2][-120:] if one[0] not in (0, 1) else ""))
            check("A %-15s 를 지운 뒤 op 들 — rc · 카드 줄 수 · 요소 수가 두 걸음과 같다(rc 0 인 op %d)" % (s, done), not bad, bad)

        print("[B 값]")
        one, _ = both(b, d + "/w", deck(), "*ELEMENT", OPS["refine"])
        check("B-1 `*ELEMENT` 를 지운 뒤 refine — 지운 요소가 되살아나지 않는다", one[1] is None or not one[1][1], one[1] and dict(one[1][1]))
        one, _ = both(b, d + "/w", deck(), "*ELEMENT_SHELL", OPS["refine"])
        check("B-2 셸만 지우면 PID 1 은 32 요소로 쪼개지고 PID 2 는 그대로 · 셸은 없다",
              one[0] == 0 and dict(one[1][1]) == {("SOLID", 1): 32, ("SOLID", 2): 4}, (one[0], one[1] and dict(one[1][1])))
        one, _ = both(b, d + "/w", deck(), "*NODE", OPS["load"])
        check("B-3 `*NODE` 를 지운 뒤 load — 없는 절점을 가리키는 세그먼트를 내지 않는다", one[1] is None or not any(k.startswith("*SET_SEGMENT") for k in one[1][0]),
              one[1] and dict(one[1][0]))
        one, _ = both(b, d + "/w", deck(), "*SET_NODE", OPS["refine"])
        check("B-4 세트만 지우면 메시는 그대로 — PID 1 이 32 요소", one[0] == 0 and one[1][1]["SOLID", 1] == 32, (one[0], one[1] and dict(one[1][1])))

        print("[C 솔리드와 셸이 같은 번호를 쓰는 덱]")
        one, two = both(b, d + "/w", deck(1), "*ELEMENT_SHELL", OPS["refine"])
        check("C 셸을 지우면 솔리드가 쪼개진다 — PID 1 은 32 요소 · 두 걸음과 같다",
              one[0] == 0 and one[1][:2] == two[1][:2] and one[1][1]["SOLID", 1] == 32, (one[0], one[1] and dict(one[1][1]), one[2][-200:]))

        print("[D 리더가 요소를 잃는 덱 — 거절은 맨 앞의 strip 들이 끝난 뒤에]")
        lost = "요소 번호가 겹쳐 리더가 앞 정의"
        SOL, SHL = {("SOLID", 1): 4, ("SOLID", 2): 4}, {("SHELL", 3): 4}
        REF = {("SOLID", 1): 32, ("SOLID", 2): 4}
        for name, ops, want in (
                ("D-1 strip 하나뿐 — 셸을 지우면 솔리드가 다 남는다", ["*ELEMENT_SHELL"], SOL),
                ("D-2 strip 하나뿐 — 솔리드를 지우면 셸이 다 남는다", ["*ELEMENT_SOLID"], SHL),
                ("D-3 strip 둘(세트 → 셸) 뒤 refine — 둘째 strip 이 겹침을 없앤다", ["*SET_NODE", "*ELEMENT_SHELL", "refine"], REF),
                ("D-4 strip 둘(셸 → 세트) 뒤 refine", ["*ELEMENT_SHELL", "*SET_NODE", "refine"], REF),
                ("D-5 strip 둘뿐(세트 → 셸)", ["*SET_NODE", "*ELEMENT_SHELL"], SOL),
                ("D-6 strip · refine · strip — 뒤의 strip 은 판정과 무관하다", ["*ELEMENT_SHELL", "refine", "*SET_NODE"], REF)):
            rc, sh, out = chain(b, d + "/w", deck(1), ops)
            check(name, rc == 0 and sh and dict(sh[1]) == want and not sh[2], (rc, sh and dict(sh[1]), out[-200:]))
        for name, ops in (
                ("D-7 strip 하나뿐 — 겹침이 남으면 거절", ["*SET_NODE"]),
                ("D-8 strip 뒤에도 겹침이 남은 채 refine", ["*SET_NODE", "refine"]),
                ("D-9 이어진 strip 둘이 다 끝나도 겹침이 남으면 거절", ["*SET_NODE", "*MAT", "refine"]),
                ("D-10 op 하나 지난 뒤의 strip 은 너무 늦다 — 판정은 맨 앞의 strip 들이 끝난 때", ["*SET_NODE", "refine", "*ELEMENT_SHELL"])):
            rc, sh, out = chain(b, d + "/w", deck(1), ops)
            check(name + " — rc 1 · 옛 산출 그대로 · 까닭", rc == 1 and sh is None and lost in out and "strip" in out.split("[ERROR]")[-1], (rc, sh and dict(sh[1]), out[-300:]))
        rc, sh, out = chain(b, d + "/w", deck(1), ["refine", "*ELEMENT_SHELL"])
        check("D-11 strip 이 첫 단계가 아니면 읽은 자리에서 거절 — rc 1 · 아무 단계도 돌지 않는다",
              rc == 1 and sh is None and "입력 덱의 " + lost in out and "Operation 1/" not in out, (rc, out[-300:]))
        short = deck().replace("*ELEMENT_SHELL", I8(99, 1, 1, 2, 5, 4, 10, 11, 14) + "\n*ELEMENT_SHELL")   # 절점 일곱 칸인 솔리드 카드
        rc, sh, out = chain(b, d + "/w", short, ["*ELEMENT_SOLID"])
        check("D-12 절점 칸이 모자란 카드 — 그 키워드를 지우면 돈다", rc == 0 and sh and dict(sh[1]) == SHL, (rc, sh and dict(sh[1]), out[-200:]))
        rc, sh, out = chain(b, d + "/w", short, ["*ELEMENT_SHELL", "refine"])
        check("D-13 절점 칸이 모자란 카드가 남으면 거절 — rc 1 · 옛 산출 그대로", rc == 1 and sh is None and "모자란 요소 카드 1개" in out, (rc, out[-300:]))
        nopart = deck(1).replace("*PART\np1\n" + I10(1, 1, 1) + "\n", "")      # 솔리드 넷이 *PART 카드가 없는 PID 4 를 쓴다
        nopart = "\n".join(l[:8] + I8(4) + l[16:] if len(l) == 80 and l[8:16] == I8(1) else l for l in nopart.split("\n"))
        OPS["restack2"] = OPS["restack"].replace("target_pid: 1", "target_pid: 2")
        rc, sh, out = chain(b, d + "/w", nopart, ["*ELEMENT_SHELL", "restack2"])
        check("D-14 겹쳐 가려졌던 요소의 PID(카드 없는 4)를 새 파트에 다시 내지 않는다",
              rc == 0 and sh and sh[1]["SOLID", 4] == 4 and max(p for _, p in sh[1]) > 4, (rc, sh and dict(sh[1]), out[-300:]))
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
