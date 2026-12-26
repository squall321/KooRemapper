#!/usr/bin/env python3
# 메시 리더가 짧은 재질 줄(PR 칸 앞에서 끝난 것)과 쌓인 006 · 027 의 E · nu 를 읽는지 재는 회귀 시험
"""메시 리더의 재질 카드 (2026-12-26).

왜 이 시험이 있나 — 메시를 읽는 공용 리더가 재질의 E · nu 를 싣고, neutralaxis · section · cclip · modelmeta 가 그 값을 쓴다. 2026-12-26 전 판은
  · 네 칸이 다 있는 줄만 읽어, PR 칸 앞에서 끝난 재질(빈 칸은 0 — Vol_II 2-146)을 몰랐다 — neutralaxis 가 「E 를 못 읽었다」 며 rc 1 이었다
  · 수가 아닌 칸을 앞자리 수로 읽었다(`2.1x5` → 2.1 · rc 0)
  · 한 키워드 아래 쌓인 *MAT_VISCOELASTIC(006) · *MAT_MOONEY-RIVLIN_RUBBER(027)의 첫 재질만 읽어, 둘째부터 modelmeta 의 E · nu 가 없었다

무엇을 보나
  M-1 001 · 020 · 024 의 짧은 줄 — neutralaxis 의 글이 PR 에 0 을 적은 덱과 바이트까지 같다(고정 칸 · 쉼표 · 제목 · LONG=Y). 중립축은 손 계산. section 의 단면에도
      그 E 가 실린다(재질이 인클루드에 있는 덱도)
  M-2 수로 읽을 수 없는 E 는 읽지 않는다 — 그 파트를 빼고 말한다
  M-3 쌓인 006 · 027 · 001 · 024 — 재질 셋의 E · nu 가 손 계산과 같다(고정 칸 · 쉼표 · 제목 · 빈 제목 · LONG=Y)
  M-4 027 의 Card 2 를 재질로 읽지 않는다(빈 카드도 카드다)

usage: test_reader_material_cards.py <KooRemapper 바이너리>
"""
import json
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import Case, Grid, deck  # noqa: E402

TAIL = {"*MAT_ELASTIC": [], "*MAT_001": [], "*MAT_RIGID": [("c", "0.0"), ("c", "0.0")], "*MAT_020": [("c", "0.0"), ("c", "0.0")],
        "*MAT_PIECEWISE_LINEAR_PLASTICITY": [("c", "0.0")] * 3, "*MAT_024": [("c", "0.0")] * 3}


def layers(n):
    """두께 0.5 의 솔리드 층 n 장(파트마다 하나 · 재질도 저마다) — (절점, 재질을 뺀 카드)"""
    g, cards = Grid(), ["*ELEMENT_SOLID"]
    for p in range(n):
        cards.append(("e", p + 1, p + 1) + tuple(g.hexa(0, 0, 0.5 * p, 1, 1, 0.5)))
    for p in range(1, n + 1):
        cards += ["*PART", "layer %d" % p, ("c", p, 1, p)]
    return g, cards + ["*SECTION_SOLID", ("c", 1, 1)]


def main(binary):
    c = Case(binary, "mat_cards")

    def meta(name="m.k"):
        c.put("mm.yaml", "model: %s\ndetect: false\noutput: mm\n" % name)
        rc, log = c.run("modelmeta", "mm.yaml")
        parts = json.load(open(c.path("mm_modelmeta.json"), encoding="utf-8"))["parts"] if rc == 0 else []
        return {q["pid"]: tuple(((q.get("material") or {}).get("kfile") or {}).get(k) for k in ("E", "nu")) for q in parts}

    near = lambda a, b: a is not None and abs(a - b) <= 1e-5 * abs(b) + 1e-12

    # ── M-1 PR 칸 앞에서 끝난 줄 ──
    g, base = layers(2)
    line = lambda comma, *v: ",".join(str(x) for x in v) if comma else ("c",) + v
    for kw in TAIL:
        for name, comma, title, fmt in (("고정 칸", 0, 0, "표준"), ("쉼표", 1, 0, "표준"), ("제목", 0, 1, "표준"), ("쉼표 · 제목", 1, 1, "표준"), ("LONG=Y", 0, 0, "LONG")):
            texts = []
            for nu in (("0.0",), (), ("",)):
                mats = []
                for mid, rho, E in ((1, "7.85e-9", "210000.0"), (2, "2.7e-9", "70000.0")):
                    mats += [kw + ("_TITLE" if title else "")] + (["mat, no %d" % mid] if title else []) + [line(comma, mid, rho, E, *nu)] + TAIL[kw]
                c.put("m.k", deck(base + mats, g, fmt))
                texts.append(c.run("neutralaxis", "m.k"))
            # 두께가 같은 두 층 — 중립축 = (210000 x 0.25 + 70000 x 0.75) / 280000 = 0.375
            axis = [l.split()[-1] for l in texts[0][1].splitlines() if l.startswith("Neutral axis:")]
            c.check("M-1 ★%s · %s — PR 칸 앞에서 끝난 줄도 0 을 적은 줄과 같은 답" % (kw, name), texts[0][0] == 0 and axis == ["0.375"] and texts[1] == texts[0] and texts[2] == texts[0], (axis, texts[1][0], texts[1][1][-300:]))
    short = ["*MAT_ELASTIC", "         1   7.85e-9  210000.0", "*MAT_ELASTIC", "2,2.7e-9,70000.0"]
    for name, inc in (("한 파일", 0), ("재질이 인클루드에 있는", 1)):
        c.put("m.k", deck(base + (["*INCLUDE", "s.k"] if inc else short), g))
        c.put("s.k", "\n".join(short) + "\n")
        c.put("sec.yaml", "model: m.k\noutput: cut\naxis: x\n")
        rc, log = c.run("section", "sec.yaml")
        E = {q["pid"]: q["E"] for q in json.load(open(c.path("cut_section.json"), encoding="utf-8"))["parts"]} if rc == 0 else log[-300:]
        c.check("M-1 ★section · %s 덱 — 단면의 파트마다 E 가 있다" % name, E == {1: 210000, 2: 70000}, E)

    # ── M-2 수가 아닌 E ──
    for bad in ("2.1x5", "&e1", "abc"):
        c.put("m.k", deck(base + ["*MAT_ELASTIC", ("c", 1, "7.85e-9", bad, "0.3"), "*MAT_ELASTIC", ("c", 2, "2.7e-9", "70000.0", "0.33")], g))
        rc, log = c.run("neutralaxis", "m.k")
        axis = [l.split()[-1] for l in log.splitlines() if l.startswith("Neutral axis:")]
        got = meta()
        c.check("M-2 %sE 가 %s 인 재질 — 그 파트를 빼고 말한다(modelmeta 도 E 가 없다)" % ("★" if bad == "2.1x5" else "", bad), rc == 0 and axis == ["0.75"] and "MID 1 의 E 를 못 읽었다" in log and got.get(1) == (None, None) and got.get(2) == (70000, 0.33), (rc, axis, got, log[-300:]))

    # ── M-3 쌓인 재질 ──
    g, base = layers(3)
    visc = lambda k: 9 * 2000 * k * 100 * k / (3 * 2000 * k + 100 * k)                             # E = 9 K G / (3 K + G) · G 는 GI
    want = {"006": {k: (visc(k), (3 * 2000 - 2 * 100) / (2 * (3 * 2000 + 100))) for k in (1, 2, 3)},
            "027": {k: (2 * 2 * (0.5 + 0.1) * k * (1 + 0.495), 0.495) for k in (1, 2, 3)},          # G = 2 (A + B) · E = 2 G (1 + nu)
            "001": {k: (1000 * k, 0.3) for k in (1, 2, 3)}, "024": {k: (1000 * k, 0.3) for k in (1, 2, 3)}}
    cells = {"006": lambda k: [(k, "1.2e-9", 2000.0 * k, 500.0 * k, 100.0 * k, "0.01")], "027": lambda k: [(k, "1.1e-9", "0.495", "%.2f" % (0.5 * k), "%.2f" % (0.1 * k)), ("0.0", "0.0", "0.0", 0)],
             "001": lambda k: [(k, "7.85e-9", 1000.0 * k, "0.3")], "024": lambda k: [(k, "7.85e-9", 1000.0 * k, "0.3", "10.0"), ("0.0",), ("0.0",), ("0.0",)]}
    for num, kw, old in (("006", "*MAT_VISCOELASTIC", 1), ("006", "*MAT_006", 1), ("027", "*MAT_MOONEY-RIVLIN_RUBBER", 1), ("027", "*MAT_027", 1), ("001", "*MAT_ELASTIC", 0), ("024", "*MAT_PIECEWISE_LINEAR_PLASTICITY", 0)):
        for name, comma, title, fmt in (("고정 칸", 0, None, "표준"), ("쉼표", 1, None, "표준"), ("제목", 0, "mat, no %d", "표준"), ("쉼표 · 제목", 1, "mat, no %d", "표준"), ("빈 제목", 0, "", "표준"), ("LONG=Y", 0, None, "LONG")):
            mats = [kw + ("_TITLE" if title is not None else "")]
            for k in (1, 2, 3):
                mats += [title % k if title else ""] if title is not None else []
                mats += [line(comma, *r) for r in cells[num](k)]
            c.put("m.k", deck(base + mats, g, fmt))
            got = meta()
            c.check("M-3 %s%s · %s — 쌓인 재질 셋의 E · nu 가 손 계산과 같다" % ("★" if old else "", kw, name), all(near(a, b) for k in (1, 2, 3) for a, b in zip(got.get(k) or (None, None), want[num][k])), (got, want[num]))

    # ── M-4 027 의 Card 2 ──
    for name, second, e1 in (("값이 든", ("c", 2, "1.1e-9", "0.4", 0, "9.0"), 3.588), ("곡선이 든", ("c", 2, "1.1e-9", "0.4", 9), None), ("빈", "", 3.588)):   # 넷째 칸이 LCID — 곡선이 있으면 E 를 모른다(Vol_II 2-279)
        mats = ["*MAT_027", ("c", 1, "1.1e-9", "0.495", "0.50", "0.10"), second, ("c", 3, "1.1e-9", "0.495", "1.50", "0.30"), ("c", "0.0"), "*MAT_ELASTIC", ("c", 2, "7.85e-9", "1000.0", "0.3")]
        c.put("m.k", deck(base + mats, g))
        got = meta()
        c.check("M-4 ★%s Card 2 뒤의 재질 — 셋이 저마다 제 값이다" % name, (near((got.get(1) or (None,))[0], e1) if e1 else (got.get(1) or (0,))[0] is None) and got.get(2) == (1000, 0.3) and near((got.get(3) or (None,))[0], 10.764), got)
    return c.done()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
