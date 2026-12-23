#!/usr/bin/env python3
# merge 의 묶음 겹침 · 새 번호의 바닥 · 부피로 센 재질 비율 · 합친 부피를 단독과 assemble 두 길로 잰다
"""**merge 의 번호와 부피** (2026-12-23).

왜 이 시험이 있나.

  A 같은 PID 를 두 묶음에 적으면 두 묶음이 저마다 합쳐 같은 자리에 겹친 두 파트가 rc 0 으로 나갔다 — 멈춘다
  B 단독 merge 는 솔리드 번호만 보고 새 요소 번호를 내어 셸 · 보 · 인클루드의 요소와 겹쳤고, 새 PID · SECID · MID 도 주 덱의 카드만 보았다.
    요소만 있고 `*PART` 가 없는 PID 는 assemble 의 merge 도 다시 냈다

usage: test_merge_ids_volume.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]
SOLO = "model: m.k\noutput: o.k\ndirection: z\npid_refs: warn\nmerge:\n"
ASM = "base_model: m.k\noutput: o.k\noperations:\n  - type: merge\n    target_pids: [1, 2]\n    direction: z\n    pid_refs: warn\n    name: G\n"
ONE = SOLO + "  - pids: [1, 2]\n    name: G\n"
I10 = lambda *v: "".join("%10s" % x for x in v)
I8 = lambda *v: "".join("%8d" % x for x in v)


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-105s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:600]))


def plate(layers, extra=(), wide=None):
    """2 x 2 칸 판을 아래부터 쌓는다 — layers [(PID, 두께)], wide[k] 는 k 번째 면의 x 배율, 밀도는 PID x 1e-9 · E 는 PID x 1000"""
    z = [0.0]
    for _, t in layers:
        z.append(z[-1] + t)
    nid = lambda i, j, k: 1 + i + 3 * (j + 3 * k)
    o = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (nid(i, j, k), i * (wide or {}).get(k, 1.0), j, z[k]) for k in range(len(z)) for j in range(3) for i in range(3)]
    o += ["*ELEMENT_SOLID"]
    e = 1
    for k, (pid, _) in enumerate(layers):
        for j in range(2):
            for i in range(2):
                o.append(I8(e, pid, *(nid(i + a, j + b, k + c) for c in (0, 1) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1)))))
                e += 1
    for p in sorted({p for p, _ in layers}):
        o += ["*PART", "P%d" % p, I10(p, p, p), "*SECTION_SOLID", I10(p, 1), "*MAT_ELASTIC", I10(p, "%.3e" % (p * 1e-9), "%.1f" % (1000.0 * p), 0.3)]
    return "\n".join(o + list(extra) + ["*END"]) + "\n"


def cards(text):
    """(키워드, 데이터 줄들) — _TITLE 의 제목 줄은 뺀다"""
    out = []
    for l in text.splitlines():
        if l[:1] == "*":
            out.append((l.split()[0], []))
        elif l[:1] != "$" and out:
            out[-1][1].append(l)
    return [(kw, L[1:] if kw.endswith("_TITLE") else L) for kw, L in out]


def ids(text):
    """(요소 [(번호, PID)], *PART 의 (PID, SECID, MID), 섹션 번호, 재질 번호)"""
    el, part, sec, mat = [], [], [], []
    for kw, L in cards(text):
        if kw.startswith("*ELEMENT_"):
            el += [(int(l[:8]), int(l[8:16])) for l in L]
        elif kw == "*PART":
            part += [tuple(int(l[10 * i:10 * i + 10]) for i in range(3)) for l in L[1::2]]
        elif kw.startswith("*SECTION"):
            sec.append(int(L[0][:10]))
        elif kw.startswith("*MAT_"):
            mat.append(int(L[0][:10]))
    return el, part, sec, mat


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="miv_")
    o = os.path.join(d, "o.k")

    def run(deck, cmd, yml, inc=""):
        if os.path.exists(o):
            os.remove(o)
        for n, t in (("m.k", deck), ("c.yaml", yml), ("i.k", inc)):
            open(os.path.join(d, n), "w").write(t)
        p = subprocess.run([b, cmd, "c.yaml"], capture_output=True, text=True, timeout=300, cwd=d, encoding="utf-8", errors="replace")
        return p.returncode, p.stdout + p.stderr, open(o).read() if os.path.exists(o) else None

    try:
        d3 = plate([(1, 1), (2, 1), (3, 1)])
        rc, out, t = run(d3, "merge", SOLO + "  - pids: [1, 2]\n    name: G\n  - pids: [2, 3]\n    name: H\n")
        check("A 같은 PID 를 두 묶음에 — rc 1 · 산출 없음 · 어느 PID 가 어느 묶음에 들었는지 말한다", rc == 1 and t is None and "PID 2(1, 2 번째)" in out, (rc, out[-400:]))
        rc, out, t = run(d3, "merge", SOLO + "  - pids: [1, 2, 2]\n    name: G\n")
        check("A 한 묶음 안에 두 번 적은 PID 는 한 번으로 합친다", rc == 0 and t and len([1 for e in ids(t)[0] if e[1] == 4]) == 4, (rc, out[-400:]))

        shell = ["*ELEMENT_SHELL"] + [I8(9 + k, 9, 1, 2, 5, 4) for k in range(4)] + ["*PART", "S", I10(9, 9, 1), "*SECTION_SHELL", I10(9, 2), "%10.3f" % 0.1]
        incl = "\n".join(["*KEYWORD", "*NODE"] + ["%8d%16.1f%16.1f%16.1f" % (900 + i, i % 2, i // 2, 50) for i in range(4)] +
                         ["*ELEMENT_SHELL", I8(9, 3, 900, 901, 903, 902), "*PART", "I", I10(3, 3, 3), "*SECTION_SHELL", I10(3, 2), "%10.3f" % 0.1, "*MAT_ELASTIC", I10(3, "1e-9", 9.0, 0.3), "*END"]) + "\n"
        for name, extra, inc in (("셸 요소 9 ~ 12", shell, ""), ("보 요소 9(PID 3 — *PART 없음)", ["*ELEMENT_BEAM", I8(9, 3, 1, 2, 10)], ""),
                                 ("요소만 있는 PID 3", ["*ELEMENT_SHELL", I8(50, 3, 1, 2, 5, 4)], ""), ("재질 MID 3(합치지 않는 꼴)", ["*MAT_HONEYCOMB", I10(3, "1e-9")], ""),
                                 ("인클루드의 요소 9 · PID · SECID · MID 3", ["*INCLUDE", "i.k"], incl)):
            for cmd, yml in (("merge", ONE), ("assemble", ASM)):
                deck = plate([(1, 1), (2, 1)], extra)
                was = [a + c for a, c in zip(ids(deck), ids(inc))]
                rc, out, t = run(deck, cmd, yml, inc)
                now = ids(t) if t else ([], [], [], [])
                new = [p for p in now[1] if p not in was[1]]
                eids = [e for e in now[0] if new and e[1] == new[0][0]]
                every = [e for e, _ in now[0]] + [e for e, _ in ids(inc)[0]]
                check("B %s — %s 의 새 번호가 겹치지 않는다" % (name, cmd), rc == 0 and len(new) == 1 and len(eids) == 4 and len(set(every)) == len(every)
                      and new[0][0] not in {p for _, p in was[0]} | {p[0] for p in was[1]} and new[0][1] not in was[2] and new[0][2] not in was[3], (rc, new, eids, out[-300:]))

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
