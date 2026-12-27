#!/usr/bin/env python3
# matdb 의 damping_apply_to_all_parts 가 덱에 있는 파트에만 감쇠를 거는지 보는 회귀 시험
"""**모든 파트의 기본 감쇠** (2026-12-26 · mat-6).

왜 이 시험이 있나 — 파트 번호를 세는 걸음이 키워드가 글자 그대로 `*PART` 일 때만 제목 줄을 건넜다. `*PART +`(20 칸) · `*PART %` · 뒤에 `$` 글이 붙은 `*PART` 에서는 제목 「77 mm plate」 의
77 을 PID 로 세어, 없는 파트 77 에 감쇠 카드와 세트를 더했다(rc 0).

무엇을 보나(★ 는 옛 바이너리에서 빨갛다)
  D-1 ★제목이 수로 시작해도 감쇠를 받는 파트는 덱의 1 · 2 · 3 이다 — 키워드의 폭 부호 · 붙은 글 · 폭 넷 · 한 *PART 에 쌓인 짝 · 짧은 쉼표 카드. 단독과 assemble
  D-2 옵션 꼴(*PART_CONTACT · _INERTIA)과 층 파트(*PART_COMPOSITE)는 전과 같이 세지 않는다
  D-3 ★첫 *END 뒤의 *PART 는 덱에 없는 파트다(2026-12-28) — 기본 감쇠도, 맞은 재질의 감쇠 · 열팽창 카드도 받지 않는다. *END 앞의 파트는 그대로다

usage: test_matdb_default_damping_parts.py <KooRemapper 바이너리>
"""
import os
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import FMTS, STEEL, Case, Grid, deck, rows  # noqa: E402

WIDE = lambda *v: "".join("%20s" % x for x in v)
NARROW = lambda *v: "".join("%10s" % x for x in v)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    c = Case(sys.argv[1], "alldamp")

    def model(kw, fmt="표준", card=None, one=False, more=()):
        g, els, L = Grid(), [], []
        for p, title in ((1, "77 mm plate"), (2, "88"), (3, "3 1 1")):
            els += rows(p, p, g.hexa(0, 0, 3 * p))
            L += ([] if one and p > 1 else [kw]) + [title, card(p, 1, 1) if card else ("c", p, 1, 1)]
        return deck(L + list(more) + ["*SECTION_SOLID", ("c", 1, 1)] + STEEL + ["*ELEMENT_SOLID"] + els, g, fmt)

    def damped(text, cmd):
        c.put("m.k", text)
        if os.path.exists(c.path("o.k")):
            os.remove(c.path("o.k"))
        y = "mat_type: MAT_ELASTIC\ndamping_preset: smartphone_drop\ndamping_apply_to_all_parts: true\n"
        c.put("a.yaml", "model: m.k\noutput: o.k\n" + y if cmd == "matdb" else "base_model: m.k\noutput: o\noperations:\n  - type: matdb\n" + "".join("    %s\n" % l for l in y.splitlines()))
        rc, log = c.run(cmd, "a.yaml")
        o = open(c.path("o.k"), encoding="utf-8").read() if rc == 0 else ""
        # 감쇠 카드가 가리키는 세트의 멤버 — 산출의 *SET_PART_LIST 에서 센다
        sets, L = {}, [l for l in o.split("\n") if not l.startswith("$")]
        for i, l in enumerate(L):
            if l.startswith("*SET_PART"):
                j = i + 1 + ("_TITLE" in l)
                sets[int(L[j].split()[0])] = {int(v) for v in L[j + 1].split() if int(v)}
        got = set()
        for i, l in enumerate(L):
            if l.startswith("*DAMPING_PART_MASS_SET"):
                got |= sets.get(int(L[i + 1].split()[0]), {-1})
        return rc, got, log

    forms = [("*PART", f, None) for f in FMTS] + [("*PART +", "표준", WIDE), ("*PART+", "표준", WIDE), ("*PART -", "LONG", NARROW), ("*PART %", "I10", None), ("*PART   $ my parts", "표준", None),
                                                 ("*PART", "표준", lambda *v: ",".join(map(str, v)))]
    for cmd in ("matdb", "assemble"):
        bad = []
        for kw, fmt, card in forms:
            for one in (False, True):
                rc, got, log = damped(model(kw, fmt, card, one), cmd)
                if rc != 0 or got != {1, 2, 3}:
                    bad.append((kw, fmt, one, rc, got, log[-200:]))
        c.check("D-1 ★%s — 감쇠를 받는 파트는 1 · 2 · 3 뿐이다(%d 꼴 × 나눔 · 쌓음)" % (cmd, len(forms)), not bad, bad[:4])
    more = ["*PART_CONTACT", "77 pad", ("c", 11, 1, 1), ("c", 0.2, 0.1), "*PART_INERTIA", "88 box", ("c", 12, 1, 1), ("c", 0, 0, 0, "1.0"), ("c", 1, 0, 0, 1, 0, 1), ("c", 0, 0, 0),
            "*PART_COMPOSITE", "99 ply", ("c", 13, 2), ("c", 1, "0.1", 0, "", 1, "0.1", 0)]
    rc, got, log = damped(model("*PART", more=more), "assemble")
    c.check("D-2 옵션 꼴 · 층 파트는 전과 같이 세지 않는다", rc == 0 and got == {1, 2, 3}, (rc, got, log[-400:]))
    # 첫 *END 뒤는 LS-DYNA 가 읽지 않는다 — 규칙이 고른 재질(MID 1)의 파트로도, 나머지 파트로도 세지 않는다
    tail = "*PART\nold\n" + NARROW(9, 1, 1) + "\n*PART\nold 2\n" + NARROW(10, 1, 5) + "\n"
    for cmd in ("matdb", "assemble"):
        base = model("*PART").rstrip("\n") + "\n"
        (rc0, got0, _), (rc, got, log) = damped(base, cmd), damped(base + tail, cmd)
        warm = "thermal: true\nmaterials:\n  - mid: 1\n    match: STS304\n"
        y = "mat_type: MAT_ELASTIC\n" + warm
        c.put("m.k", base + tail)
        c.put("a.yaml", "model: m.k\noutput: o.k\n" + y if cmd == "matdb" else "base_model: m.k\noutput: o\noperations:\n  - type: matdb\n" + "".join("    %s\n" % l for l in y.splitlines()))
        rc2, log2 = c.run(cmd, "a.yaml")
        L = [l for l in open(c.path("o.k"), encoding="utf-8").read().split("\n") if not l.startswith("$")]
        exp = {int(L[i + 1].split()[0]) for i, l in enumerate(L) if l.startswith("*MAT_ADD_THERMAL_EXPANSION")}
        c.check("D-3 ★%s — *END 뒤의 파트 9 · 10 은 감쇠도 열팽창 카드도 받지 않는다" % cmd, (rc0, rc, rc2) == (0, 0, 0) and got == got0 == {1, 2, 3} and exp == {1, 2, 3}, (got0, got, exp, log2[-300:]))
    return c.done()


if __name__ == "__main__":
    sys.exit(main())
