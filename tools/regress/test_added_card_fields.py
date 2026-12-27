#!/usr/bin/env python3
# 우리가 새로 쓰는 카드의 칸 자리 — squeeze 팽창 카드의 PID · 배터리 파우치 초기 응력의 T · 배터리 집전체의 G 를 매뉴얼의 칸과 견준다
"""**새 카드의 칸 자리** (2026-12-23) — 셋 다 rc 0 으로 다른 뜻의 덱을 냈다.

  A squeeze 의 swelling — `*MAT_ADD_THERMAL_EXPANSION`(Vol_II 2-139)의 첫 칸은 PID 인데 MID 를 적었다. PID ≠ MID 면 다른 파트가 팽창한다
  B battery pouch_expand_ratio — `*INITIAL_STRESS_SHELL` Card 2(Vol_I 28-95)는 T SIGXX SIGYY SIGZZ SIGXY SIGYZ SIGZX EPS 다. T 없이 응력부터
    적어 SIGXX 가 T 로, SIGYY 가 SIGXX 로 읽히고 SIGYY 는 0 이었다
  C battery materials.al_cc · cu_cc — 준 E · nu 가 *MAT_JOHNSON_COOK 의 E · PR 칸에만 가고 G 는 프리셋이라 G = E / 2(1 + nu) 가 깨졌다.
    merge_cc 의 섞은 집전체(Cu 0.4 + Al 0.6)에는 아예 닿지 않았다. 주지 않은 덱은 예전 글자 그대로다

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
            # *INITIAL_TEMPERATURE 는 열 해석만 읽고(Vol_I 28-115) 팽창은 온도가 바뀐 만큼이다(Vol_II 2-140) — 카드만으로는 부풀지 않는다고 말한다
            w = [l for l in out.splitlines() if "[WARN]" in l and "swelling" in l]
            check("A squeeze swelling%s — 구조 해석만으로는 부풀지 않는다는 [WARN] 한 줄 · *LOAD_THERMAL_VARIABLE 을 말한다" % (" · LONG" if long else ""),
                  len(w) == 1 and "*LOAD_THERMAL_VARIABLE" in w[0], out[-400:])

        src = open(os.path.join(REPO, "examples", "battery", "swell", "stacked", "stacked_swell.yaml"), encoding="utf-8").read()
        src = re.sub(r"(?m)^output:.*$", "output: o", src).replace("n_unit_cells: 11", "n_unit_cells: 1").replace("tier: 0", "tier: -1")
        go = lambda more, n=1: run("battery", "b.yaml", b_yaml=src.replace("n_unit_cells: 1", "n_unit_cells: %d" % n) + "\n" + more)

        # B
        rc, out, t = go("pouch_expand_ratio: 0.002\n")
        ex = blocks(t, "*INITIAL_STRESS_SHELL")
        want = [["%.1f" % x, "138.0", "138.0", "0.0", "0.0", "0.0", "0.0", "0.0"] for x in (-1, -.5, 0, .5, 1)]   # 파우치 재질의 E 69000 × 0.002(2026-12-26 — 전엔 70000)
        check("B 파우치 초기 응력 — 요소마다 NPLANE 1 · NTHICK 5 와 다섯 줄", rc == 0 and ex and all(len(L) == 6 and cells(L[0])[1:3] == ["1", "5"] for L in ex), (rc, ex[:1], out[-300:]))
        flat = sum([cells(l) for l in L[1:]] == want for L in ex)   # 윗면 · 아랫면 — 옆면은 그 면의 두 축이다(test_battery_given_values.py)
        check("B 다섯 줄이 T -1 ~ 1 · 여덟 칸 · 윗면 · 아랫면은 SIGXX = SIGYY = 138 · 나머지 0", ex and flat > .5 * len(ex) and all([cells(l)[0] for l in L[1:]] == [w[0] for w in want] and all(len(cells(l)) == 8 for l in L[1:]) for L in ex), (flat, len(ex), ex[:1]))

        # C
        def jc(more):
            rc, out, t = go(more, 2)   # 섞은 집전체는 단위셀 사이에 있다 — 하나뿐인 덱에는 그 재질 카드가 없다(2026-12-28)
            return rc, {L[0].strip(): [float(x) for x in cells(L[1])[1:5]] for L in blocks(t, "*MAT_JOHNSON_COOK_TITLE")}, out, t
        near = lambda a, x: a is not None and abs(a / x - 1) < 1e-5
        rc, base, out, t0 = jc("merge_cc: true\n")
        AL, CU, MIX = "Al1050", "Cu_Foil", "CuAl_CC_Composite"
        check("C 주지 않은 덱 — 예전 글자 그대로(G 26923.0 · 41791.0 · 32009.0)", rc == 0 and all(s in t0 for s in (
            "   26923.0   69000.0    0.3300", "   41791.0  110000.0    0.3400", "95.2040E-09   32009.0   85400.0    0.3340")), (rc, base, out[-300:]))
        for name, y, al, cu in (("al_cc E 50000", "  al_cc:\n    E: 50000.0\n", (2.7e-9, 50000, .33), None), ("al_cc nu 0.2", "  al_cc:\n    nu: 0.2\n", (2.7e-9, 69000, .2), None),
                                ("al_cc E 0.069(GPa)", "  al_cc:\n    E: 0.069\n", (2.7e-9, .069, .33), None), ("cu_cc E 90000 · nu 0.25", "  cu_cc:\n    E: 90000.0\n    nu: 0.25\n", None, (8.96e-9, 90000, .25)),
                                ("al_cc 프리셋과 같은 E", "  al_cc:\n    E: 69000.0\n", (2.7e-9, 69000, .33), None),
                                ("둘 다", "  al_cc:\n    E: 50000.0\n    rho: 3.0e-9\n  cu_cc:\n    E: 90000.0\n", (3.0e-9, 50000, .33), (8.96e-9, 90000, .34))):
            rc, r, out, t = jc("merge_cc: true\nmaterials:\n" + y)
            for n, v in ((AL, al), (CU, cu)):
                got = r.get(n, [None] * 4)
                if v:
                    check("C %s — %s 의 G 가 E / 2(1 + nu) = %.6g" % (name, n, v[1] / 2 / (1 + v[2])), rc == 0 and near(got[1], v[1] / 2 / (1 + v[2])) and near(got[2], v[1]) and near(got[3], v[2]), (rc, r, out[-300:]))
                else:
                    check("C %s — 주지 않은 %s 는 그대로" % (name, n), rc == 0 and got == base.get(n), (rc, got))
            a, c = al or (2.7e-9, 69000, .33), cu or (8.96e-9, 110000, .34)
            ro, e, nu = (.4 * x + .6 * z for x, z in zip(c, a))
            got = r.get(MIX, [None] * 4)
            check("C %s — 섞은 집전체 RO %.4g · G %.6g · E %.6g · nu %.4g" % (name, ro, e / 2 / (1 + nu), e, nu), rc == 0 and abs(got[0] / ro - 1) < 1e-4 and near(got[1], e / 2 / (1 + nu)) and near(got[2], e) and near(got[3], nu), (rc, got, out[-300:]))
        rc, r, out, t = jc("merge_cc: true\nmaterials:\n  al_cc:\n    rho: 2.7e-9\n    name: Al1050\n")
        check("C 이름 · 프리셋과 같은 rho 만 준 덱은 바이트 그대로", rc == 0 and t == t0, (rc, r))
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
