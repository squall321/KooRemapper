#!/usr/bin/env python3
# 이미 초기 응력을 가진 덱에 응력을 쓰는 op 을 또 돌리면 두 벌이 된 요소 수를 경고로 말하는지 재는 회귀 시험
"""**초기 응력 두 벌** (사용자 결정 2026-12-23 「덱을 지금처럼 쓰고 경고로 알린다」).

왜 이 시험이 있나.

  bend 의 산출에 squeeze 를 또 돌리면 산출은 앞 단계의 *INITIAL_STRESS_SOLID 를 그대로 싣고 새 카드를 더한다. 같은 요소에 카드가 두 벌인데
  아무 말이 없었다. 이제 몇 개 요소가 그런지와 한 번에 돌리는 법을 [WARN] 한 줄로 말한다. 덱과 종료 코드는 그대로다.

신탁은 이 시험이 따로 짓는다 — 산출과 그 인클루드를 LS-DYNA 처럼 따라가며 카드의 요소를 세고(카드 길이는 NINT · NPLANE · NHISV · LARGE 로), 두 번 넘게 나온
요소의 수를 경고의 수와 견준다.

  A 응력을 쓰는 op 마다(assemble) × dynain 파일 · 덱에 심기 — 경고의 수 = 신탁의 수 · rc 0
  B 두 걸음과 한 번에 — 경고가 권하는 법대로 돌리면 요소마다 카드 한 장이고 값은 두 응력의 합이다
  C 경고가 없어야 하는 때 — 처음 도는 덱 · 다른 요소의 카드 · 다른 족의 카드 · 첫 *END 뒤 · strip 으로 지운 뒤
  D 기존 카드의 꼴 — NINT 8 · 이력 변수 · LONG · I10 · % · + · 콤마 · 인클루드(겹친 것까지) · 펼치기 · 읽지 못하는 블록은 모른다고 말한다
  E 단독 op — squeeze · bend · indent · warpage · prestress · map 의 prestress. prestress 가 권하는 법도 돌려 본다
  F 옛 카드 줄은 그대로 남는다

usage: test_initial_stress_twice.py <KooRemapper 바이너리>
"""
import collections
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]
SOL, SHL = "*INITIAL_STRESS_SOLID", "*INITIAL_STRESS_SHELL"


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:700]))


def deck(cards=(), w=8, head="*KEYWORD", nx=4, ny=4, nz=2, rise=0.0):
    """PID 1 — nx x ny x nz 육면체(높이마다 0.25) · PID 3 — z 5 의 휜 셸 판(요소 번호 101 부터 · 소성 재질)"""
    I = lambda *v: "".join(str(x).rjust(w) for x in v)
    c = lambda *v: "".join(str(x).rjust(20 if w == 20 else 10) for x in v)
    L, nid = [head, "*NODE"], {}

    def node(p):
        nid[p] = len(nid) + 1
        L.append(I(nid[p]) + "".join(("%.6f" % x).rjust(20 if w == 20 else 16) for x in p))

    for k in range(nz + 1):
        for j in range(ny + 1):
            for i in range(nx + 1):
                node((float(i), float(j), 0.25 * k + rise * i * i))
    S = lambda i, j: (float(i), float(j), 5 + 0.1 * (i - 1.5) ** 2)
    for j in range(ny + 1):
        for i in range(nx + 1):
            node(S(i, j))
    L.append("*ELEMENT_SOLID")
    e = 0
    Q = ((0, 0), (1, 0), (1, 1), (0, 1))
    for k in range(nz):
        for j in range(ny):
            for i in range(nx):
                e += 1
                L.append(I(e, 1, *[nid[float(i + a), float(j + b), 0.25 * (k + h) + rise * (i + a) ** 2] for h in (0, 1) for a, b in Q]))
    L.append("*ELEMENT_SHELL")
    for j in range(ny):
        for i in range(nx):
            L.append(I(101 + j * nx + i, 3, *[nid[S(i + a, j + b)] for a, b in Q]))
    L += ["*PART", "box", c(1, 1, 1), "*SECTION_SOLID", c(1, 1), "*MAT_ELASTIC", c(1, "7.85e-9", "210000.0", "0.3")]
    L += ["*PART", "plate", c(3, 3, 3), "*SECTION_SHELL", c(3, 2, "1.0", 2), c("0.1", "0.1", "0.1", "0.1")]
    L += ["*MAT_PIECEWISE_LINEAR_PLASTICITY", c(3, "7.85e-9", "210000.0", "0.3", "200.0", "1000.0"), c("0.0", "0.0", 0, 0, "0.0"), c(*["0.0"] * 8), c(*["0.0"] * 8)]
    return "\n".join(L + list(cards) + ["*END"]) + "\n"


def solid_cards(eids, w=10, kw=SOL, nint=1):
    out = [kw]
    for e in eids:
        out.append("".join(str(x).rjust(w) for x in (e, nint, 0, 0, 0, 0, 0, 0)))
        out += ["".join(str(x).rjust(w) for x in ("1.0", "2.0", "3.0", "0.5", "0.25", "0.125", "0.0"))] * nint
    return out


def shell_cards(eids, w=10):
    out = [SHL]
    for e in eids:
        out.append("".join(str(x).rjust(w) for x in (e, 1, 2, 0, 0, 0, 0, 0)))
        out += ["".join(str(x).rjust(w) for x in (t, "1.0", "2.0", "0.0", "0.5", "0.0", "0.0", "0.0")) for t in ("-1.0", "1.0")]
    return out


def stresses(path, seen=None):
    """산출과 그 인클루드의 초기 응력 카드 — (솔리드 · 셸, 요소) → 카드마다의 첫 응력 줄. 첫 *END 앞만 · 인클루드는 산출 폴더에서"""
    got = collections.defaultdict(list)
    w = 10

    def walk(p):
        nonlocal w
        kw, rows, fw = "", [], w

        def close():
            nonlocal w
            k = kw.rstrip("+%-")
            if k in (SOL, SHL):
                i = 0
                while i < len(rows):
                    f = [int(float(x)) if x else 0 for x in cut(rows[i], fw, 8)]
                    if k == SOL:
                        eid, nint, nh, large = f[:4]
                        n = nint if not large else nint * (2 + max(0, math.ceil((nh - 3) / 5)))
                    else:
                        eid, np, nt, nh = f[:4]
                        n = np * nt * (1 + math.ceil(nh / 8))
                    got[k == SOL, eid].append([float(x or 0) for x in cut(rows[i + 1], fw, 7)])
                    i += 1 + n
            elif k == "*INCLUDE":                                  # 이름 끝의 + — 그 파일은 모두 20 칸이다
                was, w = w, fw
                for r in rows:
                    walk(os.path.join(os.path.dirname(path), r.strip()))
                w = was

        for l in open(p, encoding="utf-8-sig", errors="replace"):
            l = l.rstrip("\r\n")
            if l[:1] == "*":
                close()
                kw, rows = l.split()[0].upper(), []
                if kw == "*KEYWORD" and "LONG=Y" in l.upper():
                    w = 20
                fw = 20 if l.rstrip().endswith("+") else w
                if kw == "*END":
                    return
            elif l[:1] != "$" and l.strip():
                rows.append(l)
        close()

    def cut(l, fw, n):
        f = l.split(",") if "," in l else [l[i * fw:(i + 1) * fw] for i in range(n)]
        return [x.strip() for x in (f + [""] * n)[:n]]

    walk(path)
    return got


def warned(out):
    """(솔리드 + 셸, 솔리드, 셸) — 경고가 없으면 None"""
    m = re.findall(r"^\[WARN\] 초기 응력 카드가 두 벌인 요소 (\d+) 개\(솔리드 (\d+) · 셸 (\d+) · 첫 요소 \d+\)", out, re.M)
    return tuple(int(x) for x in m[0]) if len(m) == 1 else (None if not m else "둘 넘게")


def doubled(path):
    g = stresses(path)
    a = sum(len(v) > 1 for (s, _), v in g.items() if s)
    b = sum(len(v) > 1 for (s, _), v in g.items() if not s)
    return (a + b, a, b) if a + b else None


BBOX = "    data_bbox:\n      x_min: -1\n      x_max: 5\n      y_min: -1\n      y_max: 5\n"
POLY = "    shape:\n      type: polygon\n      points:\n        - [1.0, 1.0]\n        - [3.0, 1.0]\n        - [3.0, 3.0]\n        - [1.0, 3.0]\n"
OP = {
    "squeeze": "  - type: squeeze\n    target_pid: 1\n    eps_x: -0.02\n",
    "squeeze2": "  - type: squeeze\n    target_pid: 1\n    eps_y: -0.01\n",
    "bend": "  - type: bend\n    target_pid: 1\n    plane: xy\n    mode: stress\n    source: formula\n    expression: \"0.01*x1*x1\"\n",
    "indent": "  - type: indent\n    target_pid: 1\n    plane: xy\n    direction: -z\n    depth: 0.1\n    r1: 0.5\n    r2: 0.5\n    stress: true\n" + POLY,
    "indent 셸": "  - type: indent\n    target_pid: 3\n    plane: xy\n    direction: -z\n    depth: 0.1\n    r1: 0.5\n    r2: 0.5\n    stress: true\n" + POLY,
    "formstrain": "  - type: formstrain\n    target_pid: 3\n",
    "warpage": "  - type: warpage\n    target_pid: 1\n    dat_file: w.dat\n    plane: xy\n    deflection_axis: \"+z\"\n    unit: mm\n    mode: prestress\n" + BBOX,
    "wrap": "  - type: wrap\n    target_pid: 1\n    axis: z\n    center: [2.0, 2.0]\n    tension: 100.0\n",
}
DAT = "\n".join(" ".join("%.9f" % (0.05 * (j / 14.0) ** 2) for j in range(15)) for _ in range(9)) + "\n"
MAT = "material:\n  E: 210000\n  nu: 0.3\n"


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    b = os.path.abspath(sys.argv[1])
    top = tempfile.mkdtemp(prefix="istwice_")
    k = [0]

    def room(files):
        k[0] += 1
        d = os.path.join(top, "r%d" % k[0])
        os.makedirs(d)
        for n, t in files.items():
            with open(os.path.join(d, n), "w", newline="\n") as f:
                f.write(t)
        return d

    def run(d, *args):
        p = subprocess.run([b, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
        return p.returncode, p.stdout + p.stderr

    def asm(d, base, ops, out="o", extra=""):
        with open(os.path.join(d, out + ".yaml"), "w") as f:
            f.write("base_model: %s\noutput: %s\n%s%soperations:\n%s" % (base, out, extra, MAT, ops))
        return run(d, "assemble", out + ".yaml")

    try:
        have = solid_cards(range(1, 21)) + shell_cards(range(101, 107))      # 솔리드 32 가운데 20 · 셸 16 가운데 6
        print("[A 응력을 쓰는 op 마다]")
        for name, op in OP.items():
            for embed in (False, True):
                d = room({"m.k": deck(have), "w.dat": DAT})
                rc, out = asm(d, "m.k", op, extra="dynain_embed: true\n" if embed else "")
                want = doubled(d + "/o.k") if rc == 0 else None
                check("A %s · %s — 경고의 수 = 산출에서 센 수(%s)" % (name, "덱에 심기" if embed else "dynain 파일", want and want[0]), rc == 0 and want and warned(out) == want, (rc, warned(out), want, out[-300:]))
        d = room({"m.k": deck(have), "w.dat": DAT})
        rc, out = asm(d, "m.k", OP["squeeze"] + OP["formstrain"])
        check("A 솔리드와 셸을 함께 쓰는 실행 — 둘을 갈라 센다(26 · 20 · 6)", rc == 0 and warned(out) == doubled(d + "/o.k") == (26, 20, 6), (rc, warned(out), doubled(d + "/o.k"), out[-300:]))
        check("A 첫 요소는 솔리드의 가장 작은 번호", "첫 요소 1)" in out, out[-300:])
        fine = "  - type: offset\n    source_pid: 3\n    element_type: solid\n    offset_direction: +normal\n    prestress_mode: dual_offset\n    inner_offset: -0.5\n    outer_offset: 0.5\n    new_pid: 10\n" \
               "    material_card: |\n      *MAT_ELASTIC\n           @MID@  7.85E-09    210000       0.3\n"
        rc, out = asm(d, "m.k", fine, "f")
        check("A offset dual_offset — 새 요소에만 쓰므로 겹치지 않는다 · 경고 없음", rc == 0 and len(stresses(d + "/f.k")) > 26 and doubled(d + "/f.k") is None and warned(out) is None, (rc, out[-300:]))

        print("[B 두 걸음과 한 번에]")
        for embed in (False, True):
            ex = "dynain_embed: true\n" if embed else ""
            d = room({"m.k": deck(), "w.dat": DAT})
            r1, o1 = asm(d, "m.k", OP["bend"], "a", ex)
            r2, o2 = asm(d, "a.k", OP["squeeze"], "b", ex)
            r3, o3 = asm(d, "m.k", OP["bend"] + OP["squeeze"], "c", ex)
            r4, o4 = asm(d, "m.k", OP["bend"], "x", ex)
            tag = "덱에 심기" if embed else "dynain 파일"
            check("B %s — 첫 걸음은 경고가 없다" % tag, r1 == 0 and warned(o1) is None and "두 벌" not in o1, (r1, o1[-300:]))
            two = stresses(d + "/b.k")
            check("B %s — 둘째 걸음은 32 요소가 두 벌 · 한 assemble 의 operations 를 권한다" % tag, r2 == 0 and warned(o2) == (32, 32, 0) == doubled(d + "/b.k") and
                  "한 assemble 의 operations" in o2 and (embed or "a.dynain" in o2), (r2, o2[-400:]))
            one = stresses(d + "/c.k")
            near = len(one) == 32 and all(len(v) == 1 and all(abs(v[0][i] - sum(t[i] for t in two[e])) <= 2e-3 * max(1.0, sum(abs(t[i]) for t in two[e])) for i in range(6)) for e, v in one.items())
            check("B %s — 권한 대로 한 번에 돌리면 요소마다 한 장 · 값은 두 응력의 합 · 경고 없음" % tag, r3 == 0 and near and warned(o3) is None, (r3, o3[-300:]))

        print("[C 경고가 없어야 하는 때]")
        for name, cards, op, tail in (
                ("다른 요소의 카드(셸 카드 · 솔리드를 고친다)", shell_cards(range(101, 107)), "squeeze", ""),
                ("다른 족의 같은 번호(셸 카드 1 ~ 6)", shell_cards(range(1, 7)), "squeeze", ""),
                ("다른 족의 같은 번호(솔리드 카드 101 ~ 106)", solid_cards(range(101, 107)), "formstrain", ""),
                ("첫 *END 뒤의 카드", [], "squeeze", "\n".join(solid_cards(range(1, 9)) + ["*END"]) + "\n"),
                ("초기 변형 · 다른 초기 조건 카드", ["*INITIAL_VELOCITY_GENERATION", "         1         2       0.0       0.0       0.0       1.0", "       0.0"], "squeeze", "")):
            d = room({"m.k": deck(cards) + tail})
            rc, out = asm(d, "m.k", OP[op])
            check("C %s" % name, rc == 0 and warned(out) is None and "두 벌" not in out, (rc, out[-300:]))
        d = room({"m.k": deck(have)})
        rc, out = asm(d, "m.k", "  - type: strip\n    keywords: [\"*INITIAL_STRESS_SOLID\"]\n" + OP["squeeze"])
        check("C 앞 단계가 strip 으로 옛 카드를 지웠다", rc == 0 and warned(out) is None and doubled(d + "/o.k") is None, (rc, out[-300:]))

        print("[D 기존 카드의 꼴]")
        hist = [SOL, "".join("%10s" % x for x in (3, 1, 8, 1, 0, 0, 0, 0))] + ["".join("%16s" % "1.0" for _ in range(5))] * 3      # LARGE 1 · NHISV 8 — 응력 두 줄(다섯씩) + 이력 한 줄
        comma = [SOL, "4,1,0,0,0,0,0,0", "1.0,2.0,3.0,0.5,0.25,0.125,0.0"]
        for name, src, extra, files in (
                ("NINT 8", deck(solid_cards((1, 2, 3), nint=8)), "", {}),
                ("이력 변수(LARGE 1 · NHISV 8) 뒤의 요소도 센다", deck(hist + solid_cards((7, 8))), "", {}),
                ("콤마", deck(comma), "", {}),
                ("키워드 끝의 +(20 칸)", deck(solid_cards((5, 6), 20, SOL + " +")), "", {}),
                ("키워드 끝의 %(10 칸)", deck(solid_cards((5, 6), 10, SOL + " %")), "", {}),
                ("LONG 덱", deck(solid_cards((5, 6), 20), 20, "*KEYWORD LONG=Y"), "", {}),
                ("I10 덱", deck(solid_cards((5, 6)), 10, "*KEYWORD I10=Y"), "", {}),
                ("한 요소에 이미 두 장", deck(solid_cards((5, 5, 6))), "", {}),
                ("인클루드", deck(["*INCLUDE", "i.k"]), "", {"i.k": "\n".join(["*KEYWORD"] + solid_cards((9, 10, 11)) + ["*END"]) + "\n"}),
                ("인클루드의 인클루드", deck(["*INCLUDE", "i.k"]), "", {"i.k": "*KEYWORD\n*INCLUDE\nj.k\n*END\n", "j.k": "\n".join(solid_cards((9, 10)) + ["*END"]) + "\n"}),
                ("인클루드를 펼쳐 고친다", deck(["*INCLUDE", "i.k"]), "flatten_includes: true\n", {"i.k": "\n".join(["*KEYWORD"] + solid_cards((9, 10, 11)) + ["*END"]) + "\n"})):
            d = room(dict(files, **{"m.k": src}))
            rc, out = asm(d, "m.k", OP["squeeze"], extra=extra)
            want = doubled(d + "/o.k") if rc == 0 else None
            check("D %s — 경고의 수 = 산출에서 센 수(%s)" % (name, want and want[0]), rc == 0 and want and warned(out) == want and
                  (("인클루드 「" in out.split("두 벌")[-1]) == (bool(files) and not extra)), (rc, warned(out), want, out[-400:]))
        for name, cards, known in (
                ("세트로 적은 카드만", ["*SET_SOLID", "%10d" % 9, "%10d%10d" % (1, 2)] + solid_cards((9,), kw=SOL + "_SET"), None),
                ("길이가 맞지 않는 블록만", solid_cards((1, 2))[:-1], None),
                ("세트로 적은 카드와 읽은 카드", solid_cards((3,), kw=SOL + "_SET") + solid_cards((4, 5)), (2, 2, 0))):
            d = room({"m.k": deck(cards)})
            rc, out = asm(d, "m.k", OP["squeeze"])
            check("D %s — 읽지 못한 블록 1 을 말한다" % name, rc == 0 and warned(out) == known and "1 블록은 요소를 읽지 못했다" in out and out.count("[WARN] 초기 응력") == 1, (rc, out[-400:]))

        print("[E 단독 op]")
        for name in ("squeeze", "bend", "indent", "warpage", "wrap"):
            body = "".join(l[4:] + "\n" for l in OP[name].splitlines()[1:])
            d = room({"m.k": deck(have), "w.dat": DAT, "c.yaml": "model: m.k\noutput: o\n" + MAT + body, "sq.yaml": "parts:\n  - pid: 1\n    eps_x: -0.02\n    eps_y: 0.0\n    eps_z: 0.0\n" + MAT})
            rc, out = run(d, "squeeze", "m.k", "sq.yaml", "o") if name == "squeeze" else run(d, name, "c.yaml")
            want = doubled(d + "/o.k") if rc == 0 else None
            check("E %s — 경고의 수 = 산출에서 센 수(%s)" % (name, want and want[0]), rc == 0 and want and warned(out) == want and "한 assemble 의 operations" in out, (rc, warned(out), want, out[-400:]))
        inc = "\n".join(["*KEYWORD"] + solid_cards((9, 10, 11)) + ["*END"]) + "\n"
        d = room({"m.k": deck(["*INCLUDE", "i.k"]), "i.k": inc, "sq.yaml": "parts:\n  - pid: 1\n    eps_x: -0.02\n    eps_y: 0.0\n    eps_z: 0.0\n" + MAT})
        rc, out = run(d, "squeeze", "m.k", "sq.yaml", "o")
        check("E squeeze · 기존 카드가 인클루드에 — 3 요소", rc == 0 and warned(out) == (3, 3, 0) == doubled(d + "/o.k") and "i.k" in out, (rc, out[-400:]))
        sq = "parts:\n  - pid: 1\n    eps_x: -0.02\n    eps_y: 0.0\n    eps_z: 0.0\n" + MAT
        for name, files, known in (
                ("첫 *END 뒤의 카드", {"m.k": deck() + "\n".join(solid_cards(range(1, 9)) + ["*END"]) + "\n"}, None),
                ("LONG 덱", {"m.k": deck(solid_cards((5, 6), 20), 20, "*KEYWORD LONG=Y")}, (2, 2, 0)),
                ("`*INCLUDE +` 가 끌어온 20 칸 카드", {"m.k": deck(["*INCLUDE +", "i.k"]), "i.k": "\n".join(solid_cards((9, 10), 20) + ["*END"]) + "\n"}, (2, 2, 0)),
                ("BOM 으로 시작하는 인클루드", {"m.k": deck(["*INCLUDE", "i.k"]), "i.k": "\ufeff" + "\n".join(solid_cards((9, 10)) + ["*END"]) + "\n"}, (2, 2, 0))):
            d = room(dict(files, **{"sq.yaml": sq}))
            rc, out = run(d, "squeeze", "m.k", "sq.yaml", "o")
            check("E squeeze · %s — 경고의 수 = 산출에서 센 수(%s)" % (name, known and known[0]), rc == 0 and warned(out) == known == doubled(d + "/o.k") and
                  ("두 벌" in out) == bool(known) and "읽지 못했다" not in out, (rc, warned(out), doubled(d + "/o.k"), out[-400:]))
        d = room({"m.k": deck(have), "sq.yaml": "strain_mode: true\nparts:\n  - pid: 1\n    eps_x: -0.02\n    eps_y: 0.0\n    eps_z: 0.0\n"})
        rc, out = run(d, "squeeze", "m.k", "sq.yaml", "o")
        check("E squeeze strain_mode — 응력을 쓰지 않으므로 경고 없음", rc == 0 and "두 벌" not in out, (rc, out[-300:]))
        box = lambda cards, rise: re.sub(r"(?s)\*ELEMENT_SHELL.*?(?=\*PART)", "", deck(cards, rise=rise))
        d = room({"ref.k": box((), 0.0), "def.k": box(solid_cards(range(1, 6)) + ["*INCLUDE", "i.k"], 0.01), "clean.k": box((), 0.01), "i.k": inc,
                  "s.yaml": "model: def.k\noutput: stripped.k\nflatten_includes: true\nkeywords: [\"*INITIAL_STRESS_SOLID\"]\n"})
        rc, out = run(d, "prestress", "ref.k", "def.k", "o.dynain")
        check("E prestress — 변형 메시의 카드(주 덱 5 · 인클루드 3)와 겹친 8 요소 · strip 을 권한다", rc == 0 and warned(out) == (8, 8, 0) == doubled(d + "/o.k") and
              "strip 으로 지우고" in out and "flatten_includes: true" in out, (rc, warned(out), out[-400:]))
        thin = box((), 0.0).replace("0.500000", "0.250000")     # 위층 16 요소의 두께가 0 — 셈하지 못해 카드를 쓰지 않는다
        d2 = room({"ref.k": thin, "def.k": box(solid_cards(range(1, 21)), 0.01)})
        rc, out = run(d2, "prestress", "ref.k", "def.k", "o.dynain")
        check("E prestress — 셈하지 못해 카드를 안 쓴 요소는 세지 않는다(20 가운데 16)", rc == 0 and warned(out) == (16, 16, 0) == doubled(d2 + "/o.k"),
              (rc, warned(out), doubled(d2 + "/o.k"), out[-300:]))
        rs, os_ = run(d, "strip", "s.yaml")
        r2, o2 = run(d, "prestress", "ref.k", "stripped.k", "p.dynain")
        r3, o3 = run(d, "prestress", "ref.k", "clean.k", "q.dynain")
        got = stresses(d + "/p.k") if r2 == 0 else {}
        check("E prestress 가 권한 대로 — strip 뒤 돌리면 요소마다 한 장 · 카드가 없던 메시와 같은 값 · 경고 없음", rs == r2 == r3 == 0 and len(got) == 32 and
              all(len(v) == 1 for v in got.values()) and got == stresses(d + "/q.k") and "두 벌" not in o2, (rs, r2, r3, len(got), o2[-300:], os_[-200:]))

        print("[F 옛 카드 줄은 그대로]")
        d = room({"m.k": deck(have)})
        rc, out = asm(d, "m.k", OP["squeeze"], extra="dynain_embed: true\n")
        text = open(d + "/o.k").read()
        check("F 옛 블록이 바이트 그대로 있고 새 블록이 그 뒤에 온다", rc == 0 and "\n".join(have) in text and text.index("\n".join(have)) < text.rindex(SOL) and text.count(SOL + "\n") == 2,
              (rc, text.count(SOL + "\n")))
    finally:
        shutil.rmtree(top, ignore_errors=True)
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
