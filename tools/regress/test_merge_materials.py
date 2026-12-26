#!/usr/bin/env python3
# merge 가 섞는 재질의 E · 푸아송비 칸과 열팽창 카드(읽기 · 섞기 · 쓰기)를 단독과 assemble 두 길로 잰다
"""**merge 의 재질과 열팽창** (2026-12-23).

왜 이 시험이 있나 — 셋 다 rc 0 으로 말없이 틀렸다.

  A `*MAT_ADD_THERMAL_EXPANSION`(Vol_II 2-139)은 자료 카드가 한 장이다 — PID · LCID · MULT. LCID 가 0 이면 계수는 상수이고 그 값이 MULT 다.
    merge 는 첫 칸에 새 **MID** 를, MULT 에 1.0 을, α 를 매뉴얼에 없는 둘째 줄에 썼다 — LS-DYNA 는 α = 1.0 을 읽는다. 읽을 때도 첫 칸을 MID 로 ·
    α 를 둘째 줄에서 찾아, 매뉴얼대로 적은 덱의 α 를 말없이 버렸다(그 카드는 새 PID 로 옮겨 같은 PID 에 둘이 되기도 했다)
  B 옛 판이 쓴 꼴(LCID 0 · MULT 1.0 + 둘째 줄 α)의 덱은 알아보고 그 뜻대로 읽되 [WARN] 으로 말한다
  C assemble 의 merge 는 모르는 재질의 넷째 칸을 무조건 PR 로 읽었다 — *MAT_LOW_DENSITY_FOAM 의 LCID 가 푸아송비 73.5 가 되었다. 재질마다의
    칸은 정본 표(src/export/rules/materials.inc)가 안다 — 표에 없으면 두 길 다 rc 1

usage: test_merge_materials.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]
KW = "*MAT_ADD_THERMAL_EXPANSION"
I8 = lambda *v: "".join("%8s" % x for x in v)
I10 = lambda *v: "".join("%10s" % x for x in v)
I20 = lambda *v: "".join("%20s" % x for x in v)
PATHS = ("merge", "assemble")


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-105s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:700]))


def yml(cmd, groups=((1, 2),), method="voigt", more=""):
    if cmd == "merge":
        return "model: m.k\noutput: o.k\ndirection: z\nmethod: %s\n%smerge:\n" % (method, more) + "".join("  - pids: [%s]\n    name: G%d\n" % (", ".join(map(str, g)), i) for i, g in enumerate(groups))
    return "base_model: m.k\noutput: o.k\n%soperations:\n" % more + "".join("  - type: merge\n    target_pids: [%s]\n    direction: z\n    method: %s\n    name: G%d\n" % (", ".join(map(str, g)), method, i) for i, g in enumerate(groups))


def elastic(mid, e=1000.0, w=I10):
    return ["*MAT_ELASTIC", w(mid, "1.000E-09", e, 0.3)]


def plate(layers, cards=(), mid=lambda p: p, mats=None, long=False):
    """한 칸 기둥 — layers [(PID, 두께)]. mid(PID) 가 그 파트의 MID, mats 를 주면 재질 카드는 그것뿐"""
    w, n = (I20, 20) if long else (I10, 10)
    z = [0.0]
    for _, t in layers:
        z.append(z[-1] + t)
    pts = [(0, 0), (1, 0), (1, 1), (0, 1)]
    e = (lambda *v: "".join("%20d" % x for x in v)) if long else (lambda *v: I8(*v))
    o = ["*KEYWORD LONG=Y" if long else "*KEYWORD", "*NODE"]
    o += [("%20d%20.6f%20.6f%20.6f" if long else "%8d%16.6f%16.6f%16.6f") % (1 + i + 4 * k, x, y, z[k]) for k in range(len(z)) for i, (x, y) in enumerate(pts)]
    o += ["*ELEMENT_SOLID"]
    for k, (pid, _) in enumerate(layers):
        nodes = [1 + i + 4 * (k + c) for c in (0, 1) for i in range(4)]
        o += [e(k + 1, pid), e(*nodes)] if long else [e(k + 1, pid, *nodes)]
    pids = sorted({p for p, _ in layers})
    for p in pids:
        o += ["*PART", "P%d" % p, w(p, p, mid(p)), "*SECTION_SOLID", w(p, 1)]
    o += sum((elastic(m, w=w) for m in sorted({mid(p) for p in pids})), []) if mats is None else mats
    return "\n".join(o + list(cards) + ["*END"]) + "\n"


def blocks(text):
    """(키워드, 데이터 줄들) — _TITLE 의 제목 줄은 뺀다"""
    out = []
    for l in (text or "").splitlines():
        if l[:1] == "*":
            out.append((l.split()[0], []))
        elif l[:1] != "$" and out:
            out[-1][1].append(l)
    return [(kw, L[1:] if kw.endswith("_TITLE") else L) for kw, L in out]


def cells(line, w=10):
    if "," in line:
        return [x.strip() for x in line.split(",")]
    return [line[i:i + w].strip() for i in range(0, len(line), w)]


def newpart(text, old, w=10):
    """합친 파트의 (PID, MID) — 원래 없던 *PART"""
    r = [cells(L[1], w) for kw, L in blocks(text) if kw == "*PART"]
    return [(int(c[0]), int(c[2])) for c in r if int(c[0]) not in old]


def expansions(text, w=10):
    return [(kw, [cells(l, w) for l in L]) for kw, L in blocks(text) if kw.startswith(KW)]


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="mmat_")
    o = os.path.join(d, "o.k")

    def run(deck, cmd, y, **files):
        if os.path.exists(o):
            os.remove(o)
        for n, t in dict({"m.k": deck, "c.yaml": y}, **{k.replace("_k", ".k"): v for k, v in files.items()}).items():
            open(os.path.join(d, n), "w").write(t)
        p = subprocess.run([b, cmd, "c.yaml"], capture_output=True, text=True, timeout=300, cwd=d, encoding="utf-8", errors="replace")
        return p.returncode, p.stdout + p.stderr, open(o).read() if os.path.exists(o) else None

    def alone(name, cmd, deck, y, want, old=(1, 2), w=10, lcid=0, **files):
        """합친 파트의 열팽창 카드가 꼭 한 장 — 제목 없는 키워드 · 자료 줄 하나 · 첫 칸 새 PID · LCID · MULT = want(없음이면 카드가 없다)"""
        rc, out, t = run(deck, cmd, y, **files)
        new = newpart(t, old, w)
        ex = [(kw, L) for kw, L in expansions(t, w) if new and any(c[0] in (str(new[0][0]), str(new[0][1])) for c in L)]
        if want is None:
            return check("%s — %s: 합친 파트에 열팽창 카드가 없다" % (name, cmd), rc == 0 and len(new) == 1 and not ex, (rc, ex, out[-400:])), (rc, out, t)
        ok = rc == 0 and len(new) == 1 and len(ex) == 1 and ex[0][0] == KW and len(ex[0][1]) == 1
        c = ex[0][1][0] if ok else []
        ok = ok and int(c[0]) == new[0][0] and int(c[1]) == lcid and abs(float(c[2]) / want - 1) < 1e-3
        check("%s — %s: 카드 한 장 · 첫 칸 새 PID · LCID %d · MULT %.4g" % (name, cmd, lcid, want), ok, (rc, new, ex, out[-400:]))
        return None, (rc, out, t)

    def refused(name, cmd, deck, y, *words, **files):
        rc, out, t = run(deck, cmd, y, **files)
        check("%s — %s: rc 1 · 출력 없음 · 까닭" % (name, cmd), rc == 1 and t is None and all(x in out for x in words), (rc, out[-500:]))

    exp = lambda pid, mult, lcid=0, w=I10: [KW, w(pid, lcid, mult)]
    old = lambda i, a, title=True, mult="1.0": [KW + "_TITLE", "t"] * title + [KW] * (not title) + [I10(i, 0, mult), "%10s" % a]
    L13 = [(1, 1), (2, 3)]           # 두께 1 : 3
    swap = lambda p: 3 - p           # PID 1 ↔ MID 2 · PID 2 ↔ MID 1 — 첫 칸을 MID 로 읽으면 α 가 바뀐다
    MIX = 0.25 * 1.2e-5 + 0.75 * 2.3e-5
    two = exp(1, "1.2E-05") + exp(2, "2.3E-05")
    try:
        for cmd in PATHS:
            y = yml(cmd)
            alone("A 1.2e-5 · 2.3e-5 를 부피 1 : 3 으로", cmd, plate(L13, two), y, MIX)
            _, (rc, out, t) = alone("A PID 와 MID 가 엇갈린 덱", cmd, plate(L13, two, swap), y, MIX)
            check("A %s — 합친 파트들의 옛 카드는 지웠다(열팽창 카드가 덱에 하나) · 옮겼다는 줄이 있다" % cmd, len(expansions(t)) == 1 and "열팽창" in out, (expansions(t), out[-400:]))
            alone("A 한 파트만 카드가 있으면 나머지는 0 으로", cmd, plate(L13, exp(2, "2.0E-05")), y, 0.75 * 2.0e-5)
            alone("A 두 파트가 한 재질을 써도 카드는 파트의 것", cmd, plate(L13, exp(1, "4.0E-05"), lambda p: 1), y, 0.25 * 4.0e-5)
            alone("A 카드가 없는 덱", cmd, plate(L13), y, None)
            keep = exp(3, "9.9E-06")
            rc, out, t = run(plate(L13 + [(3, 1)], keep + two), cmd, y)
            check("A %s — 합치지 않는 파트의 카드는 바이트 그대로" % cmd, rc == 0 and "\n".join(keep) + "\n" in t and len(expansions(t)) == 2, (rc, expansions(t), out[-300:]))
            alone("A 쉼표로 적은 카드", cmd, plate(L13, [KW, "1,0,1.2e-5", KW, "2,0,2.3e-5"]), y, MIX)
            if cmd == "merge":      # assemble 은 LONG 덱에 요소를 더하는 op 을 받지 않는다(rc 1)
                alone("A LONG 덱", cmd, plate(L13, exp(1, "1.2E-05", w=I20) + exp(2, "2.3E-05", w=I20), long=True), y, MIX, w=20)
                alone("A LONG 덱의 빈 LCID", cmd, plate(L13, exp(1, "1.2E-05", "", I20) + exp(2, "2.3E-05", "", I20), long=True), y, MIX, w=20)
            alone("A 매뉴얼의 일곱 칸을 다 적은 카드", cmd, plate(L13, [KW, I10(1, 0, "1.2E-05", 0, "0.0", 0, "0.0"), KW, I10(2, 0, "2.3E-05", 0, "0.0", 0, "0.0")]), y, MIX)
            curve = ["*DEFINE_CURVE", I10(7), I20("0.0", "1.0E-05"), I20("100.0", "2.0E-05")]
            alone("A 같은 곡선 — 곡선은 두고 배율만 섞는다", cmd, plate(L13, exp(1, "1.0", 7) + exp(2, "2.0", 7) + curve), y, 1.75, lcid=7)
            alone("A 곡선의 빈 MULT 는 기본값 1.0", cmd, plate(L13, exp(1, "", 7) + exp(2, "2.0", 7) + curve), y, 1.75, lcid=7)
            refused("A 곡선이 갈린다", cmd, plate(L13, exp(1, "1.0", 7) + exp(2, "1.0", 8) + curve), y, "PID 1", "PID 2", "LCID")
            refused("A 곡선과 상수가 섞였다", cmd, plate(L13, exp(1, "1.0", 7) + exp(2, "2.3E-05") + curve), y, "PID 1", "PID 2", "LCID")
            refused("A MULT 가 & 변수", cmd, plate(L13, exp(1, "&a") + exp(2, "2.3E-05")), y, "PID 1", "&a")
            refused("A LCID · MULT 가 둘 다 0", cmd, plate(L13, exp(1, "0.0") + exp(2, "2.3E-05")), y, "PID 1", "MULT")
            refused("A 한 파트에 값이 다른 카드가 둘", cmd, plate(L13, exp(1, "9.0E-06") + two), y, "PID 1", "둘")
            alone("A 한 파트에 같은 카드가 둘", cmd, plate(L13, exp(1, "1.2E-05") + two), y, MIX)
            alone("A 매뉴얼 꼴 뒤의 PID 없는 줄은 계수가 아니다", cmd, plate(L13, [KW, I10(1, 0, "1.2E-05"), I10("5.0E-01")] + exp(2, "2.3E-05")), y, MIX)
            alone("A 배율 1.0 뒤의 PID 0 인 카드도", cmd, plate(L13, [KW, I10(1, 0, "1.0"), I10(0, 0, "2.3E-05")]), y, 0.25)
            refused("A 배율 1.0 뒤에 번호만 적은 카드도", cmd, plate(L13, [KW, I10(1, 0, "1.0"), I10(2)]), y, "PID 2", "MULT")
            refused("A 카드가 인클루드에 있다", cmd, plate(L13, ["*INCLUDE", "i.k"]), y, "i.k", "flatten_includes", i_k="\n".join(["*KEYWORD"] + two + ["*END"]) + "\n")
            alone("A 인클루드를 펼치면 읽는다", cmd, plate(L13, ["*INCLUDE", "i.k"]), yml(cmd, more="flatten_includes: true\n"), MIX, i_k="\n".join(["*KEYWORD"] + two + ["*END"]) + "\n")
            # B — 옛 판이 쓴 꼴. 첫 칸은 MID 다
            for title in (True, False):
                _, (rc, out, t) = alone("B 옛 꼴(%s) — 둘째 줄을 α 로, 첫 칸을 MID 로" % ("제목 있음" if title else "제목 없음"), cmd, plate(L13, old(2, "1.200E-05", title) + old(1, "2.300E-05", title), swap), y, MIX)
                check("B %s — 경고가 옛 꼴 두 장을 센다 · 옛 카드가 남지 않는다" % cmd, any("[WARN]" in l and KW in l and "2 장" in l for l in out.splitlines()) and len(expansions(t)) == 1 and "2.300E-05\n" not in (t or ""), (expansions(t), out[-500:]))
            rc, out, t = run(plate(L13 + [(3, 1)], old(3, "9.900E-06") + two), cmd, y)
            check("B %s — 합치지 않는 파트의 옛 꼴 카드는 그대로 두고 경고한다" % cmd, rc == 0 and "\n".join(old(3, "9.900E-06")) in t and any("[WARN]" in l and KW in l and "1 장" in l for l in out.splitlines()), (rc, out[-500:]))
            alone("B 옛 꼴 — 그 번호의 재질을 쓰는 파트가 없으면 첫 칸은 PID", cmd, plate(L13, old(1, "1.200E-05") + old(2, "2.300E-05"), lambda p: p + 10), y, MIX)
            alone("B 옛 꼴이 한 파트에 둘이면 뒤 카드(전의 merge 는 섞은 카드를 뒤에 적었다)", cmd, plate(L13, old(1, "9.000E-06") + old(1, "1.200E-05") + old(2, "2.300E-05")), y, MIX)
            rc, out, t = run(plate(L13 + [(3, 1)], old(1, "1.200E-05") + old(2, "2.300E-05"), lambda p: 1 if p == 3 else p), cmd, y)
            new = newpart(t, (1, 2, 3))
            r = [L for _, L in expansions(t)]
            check("B %s — 합치지 않는 파트도 쓰는 재질의 옛 카드는 남기고 rc 1 · 합친 PID 로 바꾸지 않는다" % cmd,
                  rc == 1 and new and "\n".join(old(1, "1.200E-05")) in t and [L[0][0] for L in r].count(str(new[0][0])) == 1 and "(left)" in out, (rc, new, r, out[-500:]))
            rc, out, t = run(plate(L13, two), cmd, y)
            check("B %s — 매뉴얼 꼴에는 경고가 없다" % cmd, rc == 0 and not any("[WARN]" in l and KW in l for l in out.splitlines()), out[-500:])
        y = yml("merge", ((1, 2), (3, 4)))
        rc, out, t = run(plate(L13 + [(3, 1), (4, 1)], two + exp(3, "1.0E-05") + exp(4, "3.0E-05")), "merge", y)
        got = {int(c[0]): float(c[2]) for _, L in expansions(t) for c in L}
        new = [p for p, _ in newpart(t, (1, 2, 3, 4))]
        check("A 단독의 두 묶음 — 묶음마다 제 파트의 α", len(new) == 2 and sorted(got) == sorted(new) and abs(got[new[0]] / MIX - 1) < 1e-3 and abs(got[new[1]] / 2.0e-5 - 1) < 1e-3, (rc, new, got, out[-400:]))

        # C — 재질. 층 1 이 그 재질 · 층 2 는 E 1000 · nu 0.3 · 두께 반반
        L11 = [(1, 1), (2, 1)]
        def mixed(cmd, card):
            rc, out, t = run(plate(L11, mats=card + elastic(2)), cmd, yml(cmd))
            new = newpart(t, (1, 2))
            r = [cells(L[0]) for kw, L in blocks(t) if kw.startswith("*MAT_ELASTIC") and new and cells(L[0])[0] == str(new[0][1])]
            return rc, out, (tuple(float(x) for x in r[0][1:4]) if len(r) == 1 else None)

        mat = lambda kw, *c: [kw, I10(1, *c)]
        for name, card, e, nu in (("*MAT_ELASTIC", mat("*MAT_ELASTIC", "1.0E-09", 3000.0, 0.2), 3000, .2), ("*MAT_001", mat("*MAT_001", "1.0E-09", 3000.0, 0.2), 3000, .2),
                                  ("*MAT_024", mat("*MAT_024", "1.0E-09", 3000.0, 0.2, 100.0), 3000, .2), ("*MAT_PLASTIC_KINEMATIC", mat("*MAT_PLASTIC_KINEMATIC", "1.0E-09", 3000.0, 0.2, 100.0), 3000, .2),
                                  ("*MAT_003_TITLE", ["*MAT_003_TITLE", "x", I10(1, "1.0E-09", 3000.0, 0.2, 100.0)], 3000, .2),
                                  ("*MAT_JOHNSON_COOK(E · PR 이 넷째 · 다섯째 칸)", mat("*MAT_JOHNSON_COOK", "1.0E-09", 1250.0, 3000.0, 0.2), 3000, .2),
                                  ("*MAT_RIGID", mat("*MAT_RIGID", "1.0E-09", 3000.0, 0.2), 3000, .2),
                                  ("*MAT_VISCOELASTIC(GI 로)", mat("*MAT_VISCOELASTIC", "1.0E-09", 2000.0, 900.0, 600.0, 1.0), 9 * 2000 * 600 / 6600., (6000 - 1200) / (2 * 6600.)),
                                  ("*MAT_076(BETAI 0 의 합으로)", ["*MAT_076", I10(1, "1.0E-09", 2000.0), "", I10(400.0, 0.0), I10(200.0, 0.0), I10(99.0, 1.0)], 9 * 2000 * 600 / 6600., (6000 - 1200) / (2 * 6600.)),
                                  ("쉼표로 적은 *MAT_024", ["*MAT_024", "1,1.0E-9,3000.,0.2,100."], 3000, .2)):
            for cmd in PATHS:
                rc, out, got = mixed(cmd, card)
                want = (1e-9, (e + 1000) / 2, (nu + .3) / 2)
                check("C %s — %s: E %.6g · nu %.4g(손셈 반반)" % (name, cmd, want[1], want[2]), rc == 0 and got and all(abs(g - x) <= 1e-3 * x for g, x in zip(got, want)), (rc, got, out[-400:]))
        foam = ["*MAT_LOW_DENSITY_FOAM", I10(1, "1.0E-10", 50.0, 73, "1.0E+20", 1.0)]
        for name, card, words in (("*MAT_LOW_DENSITY_FOAM(넷째 칸은 LCID)", foam, ("LOW_DENSITY_FOAM",)), ("*MAT_057", ["*MAT_057"] + foam[1:], ("LOW_DENSITY_FOAM",)),
                                  ("*MAT_LOW_DENSITY_FOAM(LCID 0)", ["*MAT_LOW_DENSITY_FOAM", I10(1, "1.0E-10", 50.0, 0)], ("LOW_DENSITY_FOAM",)),
                                  ("*MAT_ELASTIC_FLUID", mat("*MAT_ELASTIC_FLUID", "1.0E-09", 0.0, 0.0, 0.0, 0.0, 2000.0), ("ELASTIC_FLUID",)),
                                  ("*MAT_ELASTIC_FLUID(E · PR 을 적었다)", mat("*MAT_ELASTIC_FLUID", "1.0E-09", 100.0, 0.3, 0.0, 0.0, 2000.0), ("ELASTIC_FLUID", "전단 강성")),
                                  ("*MAT_ELASTIC_PERI(푸아송비 칸이 없다)", mat("*MAT_ELASTIC_PERI", "1.0E-09", 3000.0, 5.0), ("ELASTIC_PERI",)),
                                  ("*MAT_HONEYCOMB(E 는 다 눌린 뒤의 값)", mat("*MAT_HONEYCOMB", "1.0E-10", 70000.0, 0.3), ("HONEYCOMB",)),
                                  ("*MAT_ORTHOTROPIC_ELASTIC", mat("*MAT_ORTHOTROPIC_ELASTIC", "1.0E-09", 3000.0, 2000.0, 1000.0), ("ORTHOTROPIC_ELASTIC",)),
                                  ("E 0", mat("*MAT_ELASTIC", "1.0E-09", 0.0, 0.3), ("MID 1",)), ("E 가 음수(곡선 번호)", mat("*MAT_ELASTIC", "1.0E-09", -7, 0.3), ("MID 1",)),
                                  ("E 가 & 변수", mat("*MAT_ELASTIC", "1.0E-09", "&e", 0.3), ("MID 1", "&e")), ("PR 이 0.5 를 넘는다", mat("*MAT_ELASTIC", "1.0E-09", 3000.0, 73.0), ("MID 1", "PR")),
                                  ("BETAI 가 0 인 항이 없는 *MAT_076", ["*MAT_076", I10(1, "1.0E-09", 2000.0), "", I10(400.0, 1.0)], ("MID 1",)),
                                  ("재질 카드가 없다", [], ("MID 1",))):
            for cmd in PATHS:
                refused("C " + name, cmd, plate(L11, mats=card + elastic(2)), yml(cmd), *words)
        # 옛 꼴은 info 도 말한다 — 의심 줄이라 --strict 의 rc 는 그대로(2026-12-26)
        for name, cards, lines in (("옛 꼴 둘(제목 있음 · 없음)", old(1, "1.2E-05") + old(2, "2.3E-05", False), 2), ("매뉴얼 꼴", two, 0), ("매뉴얼 꼴 · MULT 1.0", exp(1, "1.0") + exp(2, "1.0", 7), 0)):
            t = plate(L13, cards)
            with open(os.path.join(d, "m.k"), "w") as f:
                f.write(t)
            p = subprocess.run([b, "info", "--strict", "m.k"], capture_output=True, text=True, timeout=300, cwd=d, encoding="utf-8", errors="replace")
            hit = [l.strip() for l in (p.stdout + p.stderr).splitlines() if "의심 line" in l and KW in l]
            at = [i + (3 if "_TITLE" in l else 2) for i, l in enumerate(t.split("\n")) if l.startswith(KW)]
            check("B info — %s: 의심 줄 %d · rc 0" % (name, lines), p.returncode == 0 and len(hit) == lines and all("line %d " % n in h for n, h in zip(at, hit)), (p.returncode, hit, at, p.stdout[-300:]))
        jc = lambda m: ["*MAT_JOHNSON_COOK", I20(m, "1.0E-09", "", 3000.0, 0.2)]
        rc, out, t = run(plate(L11, mats=jc(1) + jc(2), long=True), "merge", yml("merge"))
        r = [cells(L[0], 20) for kw, L in blocks(t) if kw.startswith("*MAT_ELASTIC")]
        check("C LONG 덱 · 빈 G 칸의 *MAT_JOHNSON_COOK — E 3000 · nu 0.2", rc == 0 and len(r) == 1 and float(r[0][2]) == 3000 and float(r[0][3]) == .2, (rc, r, out[-400:]))
        for cmd in PATHS:
            rc, out, t = run(plate(L11 + [(3, 1)], mats=elastic(1) + elastic(2) + ["*MAT_LOW_DENSITY_FOAM", I10(3, "1.0E-10", 50.0, 73)]), cmd, yml(cmd))
            check("C 합치지 않는 파트의 재질은 읽지 못해도 된다 — %s" % cmd, rc == 0 and t, (rc, out[-400:]))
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
