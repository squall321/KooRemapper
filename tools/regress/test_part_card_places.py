#!/usr/bin/env python3
# 파트 카드를 손으로 세던 자리들이 옵션 꼴 · 쌓인 묶음 · 번호처럼 읽히는 제목에서도 맞게 읽는지 보는 회귀
"""파트 카드를 읽는 자리(2026-12-26).

  여러 op 이 파트 카드를 저마다 세어 옵션이 붙은 꼴(`*PART_CONTACT` · `_INERTIA`), 한 키워드 아래 쌓인 묶음, `*PART +`, 「2         1」 처럼 번호로 읽히는 제목에서 틀렸다. 이제 공용
  걸음(`part_cards::parts`)이 읽는다.
  I  iga `target_name` — 맨 *PART 의 제목만 보아 「matched 0 parts」(rc 1) · `"*"` 는 그런 파트를 말없이 뺐다. 인클루드 안의 파트도 고른다
  L  load · boundary · rbe 의 `part: 제목` — 쌓인 둘째 파트부터 · `*PART +` 를 못 찾았다(rc 1). 번호로 고른 산출과 같다
  R  restack — `*PART_CONTACT` 파트의 HGID · TMID 를 새 층에 물려주지 않았다(rc 0). 쌓인 `*PART_INERTIA` 의 둘째 파트와 옵션 꼴의 강체는 나누지 않는다(rc 1)
  M  merge — 옵션 꼴은 단독 · assemble 이 같은 까닭으로 멈춘다(단독은 `_CONTACT` 를 없는 파트라 했고 `_INERTIA` 의 질량을 말없이 잃었다). 번호처럼 읽히는 제목도 제목이다
  C  cleanup-nodes · extract-parts — 이웃 파트의 제목 「2         1」 을 카드로 읽어 20 절점 파트가 쓰는 절점을 지웠다(rc 0)
  S  extract-surface --output-pid — 옵션 꼴 · 층 파트가 이미 쓰는 번호를 받았다(rc 0)
  K  cclip — 새 CNRB 의 번호가 옵션 꼴 · 빈 제목 뒤 파트의 번호와 겹쳤다(rc 0)
사용: python3 -B tools/regress/test_part_card_places.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from elem_decks import STEEL, Case, Deck, Grid, deck, rows  # noqa: E402

CONTACT = ("c", "0.1", "0.1", "0.0", "0.0", "0.0")
INERTIA = [("c", "0.0", "0.0", "0.0", "1.0", 0), ("c",) + ("1.0",) * 6, ("c",) + ("0.0",) * 6]
PLY = ["*PART_COMPOSITE", "x", ("c", 50, 2, "0.0", "0.0", "0.0", 0, 0, 0), ("c", 1, "0.5", "0.0", 0, 1, "0.5", "0.0", 0)]
FMTS = ("표준", "LONG", "쉼표")
LAYERS = "    element_type: solid\n    layers:\n" + "".join("      - thickness: 0.5\n        material_card: |\n          *MAT_ELASTIC\n          %10d  7.85E-09  2.10E+05       0.3\n" % k for k in (7, 8))


def forms(names, card, fmt="표준"):
    """같은 파트들을 꼴마다 — {꼴: 카드들}. card — SECID 뒤의 칸들"""
    P = [(i + 1, n) for i, n in enumerate(names)]
    out = {"*PART": [x for p, n in P for x in ("*PART", n, ("c", p) + card)], "쌓인 *PART": ["*PART"] + [x for p, n in P for x in (n, ("c", p) + card)]}
    for kw, ex in (("*PART_CONTACT", [CONTACT]), ("*PART_INERTIA", INERTIA)):
        out[kw] = [x for p, n in P for x in [kw, n, ("c", p) + card] + ex]
        out["쌓인 " + kw] = [kw] + [x for p, n in P for x in [n, ("c", p) + card] + ex]
    if fmt == "표준":
        out["*PART +"] = [x for p, n in P for x in ("*PART +", n, "".join("%20s" % v for v in (p,) + card))]
    return out


def body(text):
    return [l for l in text.splitlines() if l[:1] != "$"]


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    c = Case(sys.argv[1], "partplace")
    g, els = Grid(), []
    for p in (1, 2, 3):   # 두께 1 인 층 셋 — 파트 1 · 2 · 3
        for i in range(2):
            els += rows(len(els) + 1, p, g.hexa(i, 0, p - 1))
    tail = ["*SECTION_SOLID", ("c", 1, 2)] + STEEL + ["*HOURGLASS", ("c", 5, 4, "0.05"), "*ELEMENT_SOLID"] + els

    def clear(*names):
        for f in names or [f for f in os.listdir(c.d) if "_iga_" in f]:
            if os.path.exists(c.path(f)):
                os.remove(c.path(f))

    def include(cards, fmt="표준"):
        """카드만 든 인클루드 p.k"""
        t = deck(cards, [(9001, (50, 50, 50))], fmt)
        c.put("p.k", t[:t.index("*NODE")] + "*END\n")
    try:
        for fmt in FMTS:
            for name, part in forms(("base", "cover", "lid"), (1, 1, 0, 5, 0, 0, 9), fmt).items():
                tag = "%s · %s" % (fmt, name)
                c.put("m.k", deck(part + tail, g, fmt))
                got = []
                for pat in ("cover", "*"):
                    clear()
                    rc, log, _ = c.op("m.k", '  - type: iga\n    targets:\n      - target_name: "%s"\n        element_size: 0.5\n' % pat)
                    got.append((rc, sum("_iga_" in f for f in os.listdir(c.d))))
                clear()
                c.check("I %s — iga 는 제목으로 하나, * 로 셋을 고른다" % tag, got == [(0, 1), (0, 3)], got)

                bad = []
                for op, key, more in (("load", "loads", "        mode: pressure\n        value: 1.0\n        direction: [0, 1, 0]\n        curve: [[0, 0], [1, 1]]\n"),
                                      ("boundary", "boundaries", "        direction: [0, 1, 0]\n        dof: xyz\n"), ("rbe", "rbe", "        type: rbe2\n        direction: [0, 1, 0]\n")):
                    for pid, title in ((2, "cover"), (3, "LID")) if (op, fmt) != ("rbe", "LONG") else ():   # 대소문자를 가리지 않는다 · rbe 는 LONG 덱을 받지 않는다
                        text = "%s:\n  - part: %%s\n%s" % (key, more.replace("        ", "    "))
                        inner = "  - type: %s\n    " % op + text.rstrip().replace("\n", "\n    ") + "\n"
                        for way in ("단독", "assemble"):
                            out = []
                            for who in (pid, title):
                                if way == "단독":
                                    clear("out.k")
                                    c.put("a.yaml", "model: m.k\noutput: out.k\n" + text % who)
                                    rc, log = c.run(op, "a.yaml")
                                    out.append((rc, body(open(c.path("out.k"), encoding="utf-8").read()) if os.path.exists(c.path("out.k")) else None, log[-200:]))
                                else:
                                    rc, log, d = c.op("m.k", inner % who)
                                    out.append((rc, d and body(d.text), log[-200:]))
                            if out[0][0] or out[1][0] or not out[0][1] or out[0][1] != out[1][1]:
                                bad.append((op, way, title, out[0][0], out[1][0], out[1][2]))
                c.check("L %s — load · boundary · rbe 가 제목으로 고른 산출이 번호로 고른 것과 같다" % tag, not bad, bad)

                rc, log, d = c.op("m.k", "  - type: restack\n    target_pid: 2\n    direction: z\n" + LAYERS)
                if "INERTIA" in name:
                    c.check("R %s — 질량을 카드에 박은 파트는 나누지 않는다(rc 1 · 산출 없음)" % tag, rc == 1 and d is None and "*PART_INERTIA" in log, (rc, log[-300:]))
                elif fmt != "LONG":   # assemble 의 restack · merge 는 LONG 덱을 받지 않는다
                    L = body(d.text) if d else []
                    new = [re.split(r"[\s,]+", L[i + 2].strip()) for i, l in enumerate(L[:-2]) if l.startswith("*PART")]
                    new = [v[4:5] + v[7:8] for v in new if v[0] in ("4", "5")]
                    c.check("R %s — 새 층 둘이 HGID 5 · TMID 9 를 물려받는다" % tag, rc == 0 and new == [["5", "9"]] * 2, (rc, new, log[-300:]))

                c.put("mg.yaml", "model: m.k\noutput: mg.k\ndirection: z\nmethod: vrh\nmerge:\n  - pids: [1, 2]\n    name: H\n")
                clear("mg.k")
                rc, log = c.run("merge", "mg.yaml")
                rc2, log2, d2 = c.op("m.k", "  - type: merge\n    pids: [1, 2]\n    direction: z\n    method: vrh\n    name: H\n")
                made = os.path.exists(c.path("mg.k"))
                if "_" in name:
                    kw = "*PART_" + name.split("_")[1]
                    why = [re.search(r"PID 1 의 [^\n]*", t) for t in (log, log2)]
                    c.check("M %s — 단독 · assemble 이 그 키워드를 대는 같은 글로 멈춘다(산출 없음)" % tag,
                            rc == rc2 == 1 and not made and d2 is None and all(why) and why[0].group(0) == why[1].group(0) and kw in why[0].group(0), (rc, rc2, made, log[-300:], log2[-300:]))
                else:
                    c.check("M %s — 단독 · assemble 이 합친다" % tag, rc == 0 and made and len(Deck(c.path("mg.k")).elems) == 4 and (fmt == "LONG" or rc2 == 0 and len(d2.elems) == 4), (rc, rc2, log[-300:], log2[-300:]))

        for name, part in forms(("base", "cover", "lid"), (1, 1)).items():
            include(part)
            c.put("m.k", deck(["*INCLUDE", "p.k"] + tail, g))
            clear()
            rc, log, _ = c.op("m.k", '  - type: iga\n    targets:\n      - target_name: "cover"\n        element_size: 0.5\n')
            c.check("I 인클루드 · %s — iga 는 인클루드 안의 제목으로도 고른다" % name, (rc, sum("_iga_" in f for f in os.listdir(c.d))) == (0, 1), (rc, log[-300:]))
        clear()

        q = Grid()   # 층 파트는 카드에 MID 가 없다 — 감쌀 수 없다(베낄 재질 하나가 없다) — 제목이면 빼고 그렇게 말한다
        cell, sheet = rows(1, 1, q.hexa(0, 0, 0)), rows(21, 50, q.quad(0, 0, 3))
        c.put("m.k", deck(["*PART", "a", ("c", 1, 1, 1)] + PLY + ["*SECTION_SOLID", ("c", 1, 2)] + STEEL + ["*ELEMENT_SOLID"] + cell + ["*ELEMENT_SHELL"] + sheet, q))
        got = []
        for sel in ('target_name: "*"', 'target_name: "x"', "target_pid: 50"):
            clear()
            rc, log, _ = c.op("m.k", "  - type: iga\n    targets:\n      - %s\n        element_size: 0.5\n" % sel)
            got.append((rc, sorted(f for f in os.listdir(c.d) if "_iga_" in f), "PID 50 은 층마다 재질을 적는 파트라" in log))
        clear()
        c.check("I 층 파트 — \"*\" 는 빼고 말한다 · 그 제목만 적으면 rc 1 과 까닭 · 번호로 적어도 rc 1(2026-12-28 — 전엔 물성 0 인 재질로 감쌌다)", got == [(0, ["out_iga_p1.k"], True), (1, [], True), (1, [], False)], got)

        for fmt in FMTS:   # 옵션 꼴의 강체도 강체다 — *PART_CONTACT + *MAT_RIGID
            c.put("m.k", deck(forms(("base", "cover", "lid"), (1, 1))["*PART_CONTACT"] + ["*SECTION_SOLID", ("c", 1, 2), "*MAT_RIGID", ("c", 1, "7.85e-9", "210000.0", "0.3"), ("c", "0.0", 0, 0), ("c", "0.0"), "*ELEMENT_SOLID"] + els, g, fmt))
            rc, log, d = c.op("m.k", "  - type: restack\n    target_pid: 2\n    direction: z\n" + LAYERS)
            c.check("R %s — *PART_CONTACT 로 적은 강체도 나누지 않는다(rc 1 · 산출 없음)" % fmt, rc == 1 and d is None and "*MAT_RIGID" in log, (rc, log[-300:]))

        for fmt in FMTS:   # 번호로 읽히는 제목 — 파트 1 의 제목이 「파트 2 · 섹션 1」 로 읽힌다. 파트 2 는 20 절점(섹션 1), 파트 1 은 8 절점(섹션 2)
            for title in ("2         1", "                   2                   1", "2 1", "2, 1"):
                bad = []
                for kw, ex in (("*PART", []), ("*PART_CONTACT", [CONTACT]), ("*PART_INERTIA", INERTIA)):
                    for quad in (1, 2):   # 20 절점 파트가 제목의 주인이거나 그 제목이 가리키는 파트다
                        q, e = Grid(), []
                        for k in range(6):   # 파트마다 떨어진 요소 셋
                            ns = q.hexa(3 * (k % 3), 0, 3 * (k // 3))
                            e += rows(k + 1, 1 + k // 3, ns + q.mids(ns) if 1 + k // 3 == quad else ns, True)
                        free = q.node((99, 9, 9))
                        part = [x for p, n in ((1, title), (2, "b")) for x in [kw, n, ("c", p, 1 if p == quad else 2, 1)] + ex]
                        c.put("m.k", deck(part + ["*SECTION_SOLID", ("c", 1, 23), "*SECTION_SOLID", ("c", 2, 1)] + STEEL + ["*ELEMENT_SOLID"] + e, q, fmt))
                        c.put("c.yaml", "model: m.k\noutput: o.k\nmode: safe\n")
                        c.put("x.yaml", "model: m.k\noutput: x.k\nparts: [2]\n")
                        clear("o.k", "x.k")
                        r1, r2 = c.run("cleanup-nodes", "c.yaml"), c.run("extract-parts", "x.yaml")
                        left = set(Deck(c.path("o.k")).nodes) if os.path.exists(c.path("o.k")) else set()
                        cut = Deck(c.path("x.k")) if os.path.exists(c.path("x.k")) else None
                        if (r1[0], left) != (0, set(dict(q.pts)) - {free}) or kw == "*PART" and (r2[0], cut and (len(cut.elems), len(cut.nodes))) != (0, (3, 60 if quad == 2 else 24)):   # 옵션 꼴은 떼지 않는다
                            bad.append((kw, quad, r1[0], len(q.pts) - len(left), r2[0], cut and (len(cut.elems), len(cut.nodes))))
                c.check("C %s · 제목 %r — 남는 절점 하나만 지우고 파트 2 를 그대로 떼어 낸다" % (fmt, title.strip()), not bad, bad)
                q = Grid()   # 파트 1 만 20 절점(섹션 1) — 제목을 카드로 읽으면 파트 2 의 섹션이 1 이 된다
                ns = q.hexa(10, 0, 0)
                e = rows(1, 1, ns + q.mids(ns), True)
                for p in (2, 3):
                    for i in range(3):
                        e += rows(len(e) + 1, p, q.hexa(3 * i, 0, p - 2))
                c.put("m.k", deck([x for p, n in ((1, title), (2, "b"), (3, "d")) for x in ("*PART", n, ("c", p, 1 if p == 1 else 2, 1))] + ["*SECTION_SOLID", ("c", 1, 23), "*SECTION_SOLID", ("c", 2, 1)] + STEEL + ["*ELEMENT_SOLID"] + e, q, fmt))
                c.put("mg.yaml", "model: m.k\noutput: mg.k\ndirection: z\nmethod: vrh\nmerge:\n  - pids: [2, 3]\n    name: H\n")
                clear("mg.k")
                rc, log = c.run("merge", "mg.yaml")
                rc2, log2, d2 = c.op("m.k", "  - type: merge\n    pids: [2, 3]\n    direction: z\n    method: vrh\n    name: H\n")
                n = len(Deck(c.path("mg.k")).elems) if os.path.exists(c.path("mg.k")) else 0
                c.check("M %s · 제목 %r — 단독 · assemble 이 파트 2 · 3 을 합친다" % (fmt, title.strip()), rc == 0 and n == 4 and (fmt == "LONG" or rc2 == 0 and len(d2.elems) == 4), (rc, rc2, n, log[-250:], log2[-250:]))

        one = Grid()
        cell = rows(1, 1, one.hexa(0, 0, 0))
        for fmt in FMTS:
            bad = []
            for name, extra in (("*PART", ["*PART", "x", ("c", 50, 1, 1)]), ("쌓인 *PART", ["*PART", "y", ("c", 49, 1, 1), "x", ("c", 50, 1, 1)]), ("*PART_CONTACT", ["*PART_CONTACT", "x", ("c", 50, 1, 1), CONTACT]),
                                ("*PART_INERTIA", ["*PART_INERTIA", "x", ("c", 50, 1, 1)] + INERTIA), ("*PART_COMPOSITE", PLY)):
                include(extra, fmt)
                for where, more in (("주 덱", extra), ("인클루드", ["*INCLUDE", "p.k"])):
                    c.put("m.k", deck(["*PART", "a", ("c", 1, 1, 1)] + more + ["*SECTION_SOLID", ("c", 1, 1)] + STEEL + ["*ELEMENT_SOLID"] + cell, one, fmt))
                    clear("s.k")
                    rc, log = c.run("extract-surface", "m.k", "s.k", "--output-pid", "50", "--thickness", "0.1")
                    if rc != 1 or os.path.exists(c.path("s.k")) or "50" not in log:
                        bad.append((name, where, rc, log[-200:]))
            c.check("S %s — 덱의 어느 파트든 이미 쓰는 --output-pid 는 rc 1 · 산출 없음" % fmt, not bad, bad)

        EX = os.path.normpath(os.path.join(HERE, "..", "..", "examples", "cclip"))
        shutil.copy2(os.path.join(EX, "gen_board.yaml"), c.d)
        c.run("generate", "box", "gen_board.yaml")
        board = open(c.path("clip_board.k"), encoding="utf-8").read().splitlines()
        end = next(i for i, l in enumerate(board) if l.strip().upper() == "*END")
        c.put("c.yaml", open(os.path.join(EX, "cclip.yaml"), encoding="utf-8").read().replace("model: clip_board.k", "model: deck.k").replace("output: clip_board_cclip", "output: out").replace("attach: none", "attach: cnrb"))
        PC, OPT = "%10d%10d%10d", "       0.1       0.1       0.0       0.0       0.0"
        IN = ["       0.0       0.0       0.0       1.0         0", "       1.0" * 6, "       0.0" * 6]
        for name, block in (("*PART", ["*PART", "x", PC % (90, 1, 1)]), ("쌓인 *PART_CONTACT", ["*PART_CONTACT"] + [l for p in (88, 89, 90) for l in ("x", PC % (p, 1, 1), OPT)]),
                            ("쌓인 *PART_INERTIA", ["*PART_INERTIA"] + [l for p in (89, 90) for l in ["x", PC % (p, 1, 1)] + IN]), ("빈 제목", ["*PART", "", PC % (90, 1, 1)]),
                            ("*PART +", ["*PART +", "x", "%20d%20d%20d" % (90, 1, 1)]), ("*PART_COMPOSITE", ["*PART_COMPOSITE", "x", "%10d%10d%10s%10s%10s" % (90, 2, "0.0", "0.0", "0.0"), "%10d%10s%10s" % (1, "0.5", "0.0")])):
            bad = []
            for where in ("주 덱", "인클루드"):
                c.put("p.k", "\n".join(["*KEYWORD"] + block + ["*END", ""]))
                c.put("deck.k", "\n".join(board[:end] + (block if where == "주 덱" else ["*INCLUDE", "p.k"]) + board[end:]) + "\n")
                clear("out.k")
                rc, log = c.run("cclip", "c.yaml")
                L = body(open(c.path("out.k"), encoding="utf-8").read()) if os.path.exists(c.path("out.k")) else []
                new = [int(L[i + 1][:10]) for i, l in enumerate(L) if l.startswith("*CONSTRAINED_NODAL_RIGID")]
                if rc or not new or min(new) <= 90:
                    bad.append((where, rc, new[:4], log[-200:]))
            c.check("K %s 90 — cclip 의 새 CNRB 번호가 90 보다 크다(주 덱 · 인클루드)" % name, not bad, bad)
    finally:
        rc = c.done()
    return rc


if __name__ == "__main__":
    sys.exit(main())
