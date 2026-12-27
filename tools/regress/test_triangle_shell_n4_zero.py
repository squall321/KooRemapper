#!/usr/bin/env python3
# N4 를 0 으로 적은 삼각형 셸이 N4 = N3 으로 적은 삼각형과 같은 산출을 내는지 op 마다 재는 회귀 시험
"""**N4 = 0 인 삼각형 셸** (2026-12-28 · 미룬 결함).

왜 이 시험이 있나 — LS-DYNA 는 셸의 N4 가 0 이면 N4 = N3 인 삼각형으로 읽는다. 리더는 0 을 절점 번호로 넘겨 op 마다 뜻이 갈렸다. `info` 는 「없는 절점 0」 이라 하고 `--strict` 가 rc 1 이었고,
`warpage` 는 응력을 틀리게 냈고, `section` 은 단면 조각을 잃었고, `offset` 의 솔리드 층은 원점 자리에 쓰이지 않는 절점 하나를 더 지었다(모두 rc 0). `extract-surface` 와 `offset` 의 다른 층은
요소와 절점의 차례만 달랐고, `load` 는 세그먼트의 N4 를, `meshtables` 는 N4 칸을 0 으로 적었다.

무엇을 보나(★ 는 옛 바이너리에서 빨갛다) — 삼각형과 사각형이 섞인 셸 판 둘과 육면체 파트를, N4 = N3 으로 적은 덱과 N4 = 0 으로 적은 덱으로 짓고 산출을 견준다. 앞의 요소 카드에 남은 0 만 N3 으로 읽는다
  Z-1 ★info --strict 가 rc 0 이고 「없는 절점」 이라 하지 않는다 · 칸 폭 넷
  Z-2 ★offset(솔리드 · 두께 셸 · 셸) · warpage · section · extract-surface · load · meshtables 의 산출이 같다 · 칸 폭 넷
  Z-3 refine · tria6 · quad8 · elform · disconnect 의 산출이 같다(칸 폭 넷 · 두께 · COMPOSITE 옵션)
  Z-4 ★N4 칸이 빈 카드(고정 칸)도 같다

usage: test_triangle_shell_n4_zero.py <KooRemapper 바이너리>
"""
import glob
import math
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import FMTS, STEEL, Case, Grid, deck  # noqa: E402

PLY = {"": None, "_THICKNESS": ("t", 0.6, 0.7, 0.8, 0.9), "_COMPOSITE": ("c", 1, 0.5, 0, "", 1, 0.5, 90)}


def model(n4, fmt, opt=""):
    """n4 — 삼각형의 넷째 칸을 어떻게 적나("N3" · "0" · "빈 칸")"""
    ew, cw, _ = FMTS[fmt]
    g, tris = Grid(), []
    for x0, pid in ((0, 1), (3, 3)):
        for x in range(3):
            for y in range(2):
                q = g.quad(x0 + x, y, 0)
                for ns in ((q[0], q[1], q[2]), (q[0], q[2], q[3])) if (x, y) in ((0, 0), (1, 1), (2, 1)) else (q,):
                    tris.append((len(tris) + 1, pid) + tuple(ns))
    more = PLY[opt] and (",".join(str(v) for v in PLY[opt][1:]) if not ew else "".join("%*s" % (cw if PLY[opt][0] == "c" else 20 if ew == 20 else 16, v) for v in PLY[opt][1:]))
    cards = ["*PART", "a", ("c", 1, 1, 1), "*PART", "b", ("c", 2, 2, 1), "*PART", "c", ("c", 3, 1, 1), "*SECTION_SHELL", ("c", 1, 16, "1.0", 3), ("c",) + ("0.5",) * 4,
             "*SECTION_SOLID", ("c", 2, 1)] + STEEL + ["*ELEMENT_SHELL" + opt]
    for e in tris:
        cards += [("e",) + e + ({"N3": (e[4],), "0": (0,), "빈 칸": ("",)}[n4] if len(e) == 5 else ())] + ([more] if more else [])
    cards.append("*ELEMENT_SOLID")
    cards += [("e", 90 + x * 2 + y, 2) + tuple(g.hexa(x, y, 2)) for x in range(3) for y in range(2)]
    return deck(cards, g, fmt)


def close(text):
    """요소 카드에 남은 N4 = 0 · 빈 칸을 N3 으로"""
    out, sec, w = [], "", 8
    for l in text.splitlines():
        if l[:1] == "*":
            sec = l
            w = (20 if "LONG" in l else 10 if "I10" in l else 8) if l.startswith("*KEYWORD") else w
        elif sec.startswith("*ELEMENT_SHELL") and l[:1] != "$":
            f = l.split(",") if "," in l else [l[i:i + w] for i in range(0, 6 * w, w)]
            if len(f) > 5 and f[0].strip().isdigit() and f[1].strip().isdigit() and "." not in "".join(f[:6]) and f[5].strip() in ("", "0") and f[4].strip() not in ("", "0"):
                l = ",".join(f[:5] + [f[4]] + f[6:]) if "," in l else "".join(f[:5]) + f[4] + l[6 * w:]
        out.append(l.rstrip())
    return "\n".join(out)


def asm(body, head=""):
    return ("assemble", "c.yaml"), "base_model: m.k\noutput: out\n%soperations:\n%s" % (head, body)


MAT = "    material_card: |\n      *MAT_ELASTIC\n           @MID@  7.85E-09  2.10E+05       0.3\n"
OFFSET = "  - type: offset\n    source_pid: 1\n    element_type: %s\n    thickness: 1.0\n    num_layers: 1\n    offset_direction: +z\n    connection_mode: contact\n    new_pid: 10\n" + MAT
STAR = {
    "offset solid": asm(OFFSET % "solid"), "offset tshell": asm(OFFSET % "tshell"), "offset shell": asm(OFFSET % "shell"),
    "warpage": asm("  - type: warpage\n    target_pid: 1\n    dat_file: w.dat\n    plane: xy\n    deflection_axis: +z\n    unit: um\n    mode: prestress\n", "material:\n  E: 210000\n  nu: 0.3\n"),
    "section": (("section", "c.yaml"), "model: m.k\noutput: out\naxis: x\n"),
    "extract-surface": (("extract-surface", "m.k", "out.k", "--face", "all", "--pid", "1", "--output-pid", "10", "--thickness", "0.5"), ""),
    "load": (("load", "c.yaml"), "model: m.k\noutput: out.k\nloads:\n  - part: 1\n    mode: pressure\n    value: 1.0\n    direction: [0, 0, 1]\n    select: direction\n    angle: 45.0\n"
             "    curve:\n      - [0.0, 0.0]\n      - [0.001, 1.0]\n"),
    "meshtables": (("meshtables", "c.yaml"), "model: m.k\noutput: out\n"),
}
PLAIN = {
    "refine": asm("  - type: refine\n"), "tria6": asm("  - type: tria6\n    target_pid: 1\n"), "quad8": asm("  - type: quad8\n    target_pid: 1\n"),
    "elform 24": asm("  - type: elform\n    target_pid: 1\n    target_elform: 24\n"), "elform 4": asm("  - type: elform\n    target_pid: 1\n    target_elform: 4\n"),
    "disconnect": asm("  - type: disconnect\n    mode: full\n    target_pid: 1\n"),
}


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    c = Case(sys.argv[1], "n4_zero")

    def go(op, text):
        """(rc, {산출 이름: 글})"""
        for f in glob.glob(c.path("*")):
            os.remove(f)
        cmd, y = op
        c.put("m.k", text)
        c.put("c.yaml", y)
        c.put("w.dat", "".join("%g %g %g\n" % (x / 2, y / 2, 10 * math.sin(x / 2)) for x in range(13) for y in range(5)))
        rc, log = c.run(*cmd)
        return rc, {os.path.basename(f): close(open(f, encoding="utf-8", errors="replace").read()) for f in glob.glob(c.path("out*"))}, log

    bad = []
    for fmt in FMTS:
        rc, _, log = go((("info", "m.k", "--strict"), ""), model("0", fmt))
        if rc or "non-existent node" in log or "Mesh is valid" not in log:
            bad.append((fmt, rc, [l for l in log.splitlines() if "non-existent" in l][:2]))
    c.check("Z-1 ★info --strict — 칸 폭 넷", not bad, bad[:2])

    def same(ops, tag, fmts, opts, n4):
        for name, op in ops.items():
            bad = []
            for fmt in fmts:
                for opt in opts:
                    a, b = go(op, model("N3", fmt, opt)), go(op, model(n4, fmt, opt))
                    refused = fmt == "LONG" and a[0] == b[0] == 1 and "long 포맷" in a[2]   # 요소 · 절점을 더하는 op 은 LONG 덱을 받지 않는다
                    if not refused and (a[0] or b[0] or not a[1] or a[1] != b[1]):
                        diff = [(x, y) for f in a[1] for x, y in zip(a[1][f].splitlines(), b[1].get(f, "").splitlines()) if x != y][:1]
                        bad.append((fmt, opt, a[0], b[0], diff or a[2][-200:]))
            c.check("%s %s" % (tag, name), not bad, bad[:2])
    same(STAR, "Z-2 ★", FMTS, ("",), "0")
    same(PLAIN, "Z-3", FMTS, PLY, "0")
    same(dict(STAR, **{"refine": PLAIN["refine"]}), "Z-4 ★빈 칸", ("표준", "LONG"), ("",), "빈 칸")
    return c.done()


if __name__ == "__main__":
    sys.exit(main())
