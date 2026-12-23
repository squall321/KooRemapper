#!/usr/bin/env python3
# 우리가 새로 쓰는 카드의 칸 자리 — squeeze 팽창 카드의 PID · 배터리 파우치 초기 응력의 T 를 매뉴얼의 칸과 견준다
"""**새 카드의 칸 자리** (2026-12-23) — 둘 다 rc 0 으로 다른 뜻의 덱을 냈다.

  A squeeze 의 swelling — `*MAT_ADD_THERMAL_EXPANSION`(Vol_II 2-139)의 첫 칸은 PID 인데 MID 를 적었다. PID ≠ MID 면 다른 파트가 팽창한다
  B battery pouch_expand_ratio — `*INITIAL_STRESS_SHELL` Card 2(Vol_I 28-95)는 T SIGXX SIGYY SIGZZ SIGXY SIGYZ SIGZX EPS 다. T 없이 응력부터
    적어 SIGXX 가 T 로, SIGYY 가 SIGXX 로 읽히고 SIGYY 는 0 이었다

usage: test_added_card_fields.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FAILS, N = [], [0]
I8 = lambda *v: "".join("%8d" % x for x in v)
I10 = lambda *v: "".join("%10s" % x for x in v)


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-105s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:600]))


def blocks(text, kw):
    """그 키워드 블록마다 (키워드, 데이터 줄들) — 제목 줄도 데이터 줄로 센다"""
    out, on = [], False
    for l in (text or "").splitlines():
        if l[:1] == "*":
            on = l.split()[0] == kw
            if on:
                out.append([])
        elif on and l[:1] != "$":
            out[-1].append(l)
    return out


def cells(line, w=10):
    return [line[i:i + w].strip() for i in range(0, len(line.rstrip()), w)]


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="acf_")

    def run(*args, **files):
        for f in os.listdir(d):
            if f.startswith("o"):
                os.remove(os.path.join(d, f))
        for n, t in files.items():
            open(os.path.join(d, n.replace("_k", ".k").replace("_yaml", ".yaml")), "w", encoding="utf-8").write(t)
        p = subprocess.run([b] + list(args), capture_output=True, text=True, timeout=600, cwd=d, encoding="utf-8", errors="replace")
        made = {f: open(os.path.join(d, f), encoding="utf-8").read() for f in os.listdir(d) if f.startswith("o") and f.endswith(".k")}
        return p.returncode, p.stdout + p.stderr, "\n".join(t for _, t in sorted(made.items()))

    try:
        # A — PID 5 의 MID 가 7, PID 7 의 MID 가 5 인 두 요소 덱(엇갈림) · PID 5 만 팽창
        for long in (False, True):
            w = (lambda *v: "".join("%20s" % x for x in v)) if long else I10
            pts = [(x, y, z) for z in (0, 1, 2) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
            o = ["*KEYWORD LONG=Y" if long else "*KEYWORD", "*NODE"] + [("%20d%20.6f%20.6f%20.6f" if long else "%8d%16.6f%16.6f%16.6f") % ((i + 1,) + p) for i, p in enumerate(pts)] + ["*ELEMENT_SOLID"]
            for e, pid in ((1, 5), (2, 7)):
                n = [4 * (e - 1) + i for i in range(1, 9)]
                o += [w(e, pid), w(*n)] if long else [I8(e, pid, *n)]
            for pid, mid in ((5, 7), (7, 5)):
                o += ["*PART", "P", w(pid, 1, mid)]
            o += ["*SECTION_SOLID", w(1, 1), "*MAT_ELASTIC", w(5, "1e-9", 1000.0, 0.3), "*MAT_ELASTIC", w(7, "1e-9", 1000.0, 0.3), "*END"]
            rc, out, t = run("squeeze", "m.k", "s.yaml", "o", m_k="\n".join(o) + "\n", s_yaml="parts:\n  - pid: 5\n    swelling: 0.05\n")
            ex = blocks(t, "*MAT_ADD_THERMAL_EXPANSION")
            c = cells(ex[0][0], 20 if long else 10) if ex else []
            check("A squeeze swelling%s — 첫 칸 PID 5(MID 7 이 아니다) · LCID 0 · MULT 0.05 · 카드 한 장" % (" · LONG" if long else ""), rc == 0 and len(ex) == 1 and len(ex[0]) == 1 and c[:2] == ["5", "0"] and float(c[2]) == 0.05, (rc, ex, out[-300:]))

        src = open(os.path.join(REPO, "examples", "battery", "swell", "stacked", "stacked_swell.yaml"), encoding="utf-8").read()
        src = re.sub(r"(?m)^output:.*$", "output: o", src).replace("n_unit_cells: 11", "n_unit_cells: 1").replace("tier: 0", "tier: -1")
        go = lambda more: run("battery", "b.yaml", b_yaml=src + "\n" + more)

        # B
        rc, out, t = go("pouch_expand_ratio: 0.002\n")
        ex = blocks(t, "*INITIAL_STRESS_SHELL")
        want = [["%.1f" % x, "140.0", "140.0", "0.0", "0.0", "0.0", "0.0", "0.0"] for x in (-1, -.5, 0, .5, 1)]
        check("B 파우치 초기 응력 — 요소마다 NPLANE 1 · NTHICK 5 와 다섯 줄", rc == 0 and ex and all(len(L) == 6 and cells(L[0])[1:3] == ["1", "5"] for L in ex), (rc, ex[:1], out[-300:]))
        check("B 다섯 줄이 T -1 ~ 1 · SIGXX = SIGYY = 140 · 나머지 0(여덟 칸)", ex and all([cells(l) for l in L[1:]] == want for L in ex), ex[:1])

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
