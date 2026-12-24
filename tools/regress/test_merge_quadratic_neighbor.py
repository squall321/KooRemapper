#!/usr/bin/env python3
# 단독 merge 가 덱의 20 절점 카드를 한 요소로 읽고 이웃 요소를 덮거나 지우지 않는지 잰다
"""**단독 merge 와 20 절점 이웃** (2026-12-23).

왜 이 시험이 있나 — 단독 merge 는 옵션 없는 *ELEMENT_SOLID 의 20 절점 카드(EID PID / N1-N10 / N11-N20)를 두 줄짜리로 읽어 셋째 줄을 새 요소로 셌다.
「Elements: N」 이 불었고, N11 과 번호가 같은 진짜 요소는 그 헛요소에 덮여 합치지 않았고(rc 0), 지울 요소의 번호가 N11 과 같으면 이웃 20 절점 요소의
셋째 줄이 지워졌다. *ELEMENT_SOLID_H20 으로 적은 같은 덱은 처음부터 맞았다 — 두 꼴의 답이 같아야 한다.

usage: test_merge_quadratic_neighbor.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]
I10 = lambda *v: "".join("%10s" % x for x in v)
I8 = lambda *v: "".join("%8d" % x for x in v)
EDGES = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:700]))


def deck(form, eids, extra=(), first=False):
    """z 로 쌓은 파트 셋 — PID 1 · 2 는 8 절점(EID eids[0 · 1]), PID 3 은 그 위의 20 절점(EID eids[2] · 절점 9 ~ 28, N11 = 19). first 면 그 카드가 앞에 온다"""
    at = {}
    nid = lambda p: at.setdefault(p, len(at) + 1)
    lay = []
    for k in range(3):
        c = [(0, 0, k), (1, 0, k), (1, 1, k), (0, 1, k), (0, 0, k + 1), (1, 0, k + 1), (1, 1, k + 1), (0, 1, k + 1)]
        lay.append([nid(p) for p in c])
        if k == 2:
            lay[k] += [nid(tuple((c[a][q] + c[b][q]) / 2 for q in range(3))) for a, b in EDGES]
    o = ["*KEYWORD", "*NODE"] + ["%8d%16.4f%16.4f%16.4f" % ((i,) + tuple(p)) for p, i in at.items()]
    low = ["*ELEMENT_SOLID", I8(eids[0], 1, *lay[0]), I8(eids[1], 2, *lay[1])]
    top = ["*ELEMENT_SOLID" + form, I8(eids[2], 3), I8(*lay[2][:10]), I8(*lay[2][10:])]
    o += (top + low if first else low + top) + list(extra)
    for p, ef in ((1, 1), (2, 1), (3, 23)):
        o += ["*PART", "P%d" % p, I10(p, p, p), "*SECTION_SOLID", I10(p, ef), "*MAT_ELASTIC", I10(p, "1e-9", 1000.0 * p, 0.3)]
    return "\n".join(o + ["*END"]) + "\n"


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="mqn_")
    p = lambda n: os.path.join(d, n)

    def run(text):
        if os.path.exists(p("o.k")):
            os.remove(p("o.k"))
        open(p("m.k"), "w").write(text)
        open(p("c.yaml"), "w").write("model: m.k\noutput: o.k\ndirection: z\nmethod: vrh\nmerge:\n  - name: G\n    pids: [1, 2]\n    layers: 1\n")
        r = subprocess.run([b, "merge", "c.yaml"], capture_output=True, text=True, timeout=120, cwd=d, encoding="utf-8", errors="replace")
        out = r.stdout + r.stderr
        n = re.search(r"Nodes: \d+, Elements: (\d+)", out)
        return r.returncode, out, int(n.group(1)) if n else None, open(p("o.k")).read().splitlines() if os.path.exists(p("o.k")) else []

    def solids(L):
        """산출의 솔리드 카드 — EID → (PID, 절점들). 20 절점은 PID 3 뿐이다"""
        out, on, i = {}, False, 0
        while i < len(L):
            if L[i][:1] == "*":
                on = L[i].startswith("*ELEMENT_SOLID")
            elif on and L[i][:1] != "$":
                f = [int(L[i][k:k + 8]) for k in range(0, len(L[i].rstrip()), 8)]
                if len(f) == 2:
                    f += [int(x) for l in L[i + 1:i + 3] if l[:1] != "*" for x in l.split()]   # 깨진 덱(줄이 모자란다)도 센다
                    i += sum(l[:1] != "*" for l in L[i + 1:i + 3])
                out[f[0]] = (f[1], f[2:])
            i += 1
        return out

    BIG = ["*ELEMENT_BEAM", I8(50, 1, 1, 2, 3)]
    try:
        for form, kw in (("옛 꼴", ""), ("_H20", "_H20")):
            for name, eids in (("번호가 안 겹친다", (1, 2, 3)), ("N11 = 합칠 아래 요소의 번호", (19, 2, 3)), ("N11 = 합칠 위 요소의 번호", (1, 19, 3)), ("20 절점 카드가 먼저 · N11 = 합칠 요소의 번호", (19, 2, 3))):
                rc, out, n, L = run(deck(kw, eids, first="먼저" in name))
                E = solids(L)
                check("%s · %s — 요소 3 을 센다" % (form, name), rc == 0 and n == 3, (rc, n, out[-300:]))
                check("%s · %s — 두 층이 한 요소로 합친다" % (form, name), rc == 0 and [v for v in E.values() if v[0] == 4] == [(4, [1, 2, 3, 4, 9, 10, 11, 12])] and not any(v[0] in (1, 2) for v in E.values()), (rc, E))
                check("%s · %s — 이웃 20 절점 카드는 그대로다" % (form, name), E.get(eids[2]) == (3, list(range(9, 29))), E.get(eids[2]))
                check("%s · %s — 새 번호는 가장 큰 요소 번호 다음" % (form, name), max(eids) + 1 in E, sorted(E))
        rc, out, n, L = run(deck("", (1, 2, 3), BIG))
        check("다른 족의 번호 위에서 새 번호를 낸다(그대로)", rc == 0 and 51 in solids(L), sorted(solids(L)))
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
