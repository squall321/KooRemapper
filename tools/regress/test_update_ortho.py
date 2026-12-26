#!/usr/bin/env python3
# update 가 dynain 의 절점 줄을 꼴마다 읽는지, 요소를 돌리면 _ORTHO 카드의 A · D 도 같이 도는지 재는 회귀 시험
"""update 와 재질 축 (2026-12-26 · 미룬 결함 33번).

왜 이 시험이 있나. 절점을 옮기는 op 은 요소가 돈 만큼 _ORTHO 의 A · D 를 돌리는데, dynain 의 좌표로 옮기는 update 만 그대로 두었다. 재질 축이 말없이 틀어졌다.

무엇을 보나(★ 는 옛 바이너리에서 빨갛다).
  U-1 ★요소 하나를 z 축으로 30 도 돌린 dynain — 그 요소의 A · D 가 30 도 돌고 옆 요소는 그대로다. assemble 과 단독이 같다. 폭 셋
  U-2 쉼표 · 빈칸으로 가른 줄 · I10 · LONG 으로 적은 dynain 도 고정 칸 dynain 과 같은 덱을 낸다. 2026-12-26 전 판은 쉼표 dynain 을 「no *NODE data found」 라며 rc 1 로 멈췄다(공용 절점 줄
      읽기 `deckscan::splitNodeLine` 하나를 쓰면서 풀렸다)

usage: test_update_ortho.py <KooRemapper 바이너리>
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import math  # noqa: E402

from elem_decks import STEEL, Case, Deck, Grid, deck  # noqa: E402


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    c = Case(sys.argv[1], "update_ortho")
    s, k = math.sin(math.radians(30)), math.cos(math.radians(30))
    for fmt in ("표준", "I10", "쉼표"):
        g = Grid()
        A, B = g.hexa(0, 0, 0), g.hexa(3, 0, 0)
        cards = ["*PART", "a", ("c", 1, 1, 1), "*PART", "b", ("c", 2, 1, 1), "*SECTION_SOLID", ("c", 1, 1)] + STEEL + ["*ELEMENT_SOLID_ORTHO"]
        for e, ns in ((1, A), (2, B)):
            axes = ["1.0,0.0,0.0", "0.0,1.0,0.0"] if fmt == "쉼표" else ["%16s%16s%16s" % v for v in (("1.0", "0.0", "0.0"), ("0.0", "1.0", "0.0"))]
            cards += [("e", e, e), ("e",) + tuple(ns)] + axes
        c.put("m.k", deck(cards, g, fmt))
        P = dict(g.pts)
        c.put("d.dynain", deck([], [(n, (P[n][0] * k - P[n][1] * s, P[n][0] * s + P[n][1] * k, P[n][2])) for n in A], "표준" if fmt == "쉼표" else fmt))   # dynain 은 솔버가 쓰는 고정 폭
        rc, log, d = c.op("m.k", "  - type: update\n    dynain: d.dynain\n")
        c.put("u.yaml", "model: m.k\noutput: o2\ndynain: d.dynain\n")
        rc2, log2 = c.run("update", "u.yaml")
        want = {1: [[k, s, 0.0], [-s, k, 0.0]], 2: [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]}
        near = lambda x: all(abs(p - q) < 1e-4 for e in want for v, w in zip(x.extra.get(e, [[9] * 3] * 2), want[e]) for p, q in zip(v, w))
        ok = rc == rc2 == 0 and near(d) and near(Deck(c.path("o2.k")))
        c.check("U-1 ★30 도 돌린 요소의 A · D 가 돌고 옆 요소는 그대로 — assemble · 단독 · %s 덱" % fmt, ok, (rc, rc2, d and d.extra, log[-300:]))
    g = Grid()
    ns = g.hexa(0, 0, 0)
    c.put("m.k", deck(["*PART", "a", ("c", 1, 1, 1), "*SECTION_SOLID", ("c", 1, 1)] + STEEL + ["*ELEMENT_SOLID", ("e", 1, 1) + tuple(ns)], g))
    c.put("u.yaml", "model: m.k\noutput: o2\ndynain: d.dynain\n")
    want = {n: (p[0] + 0.25, p[1] * 1.5, p[2] - 0.125) for n, p in g.pts}
    for tag, head, form in (("고정 칸", "", "%8d%16.6f%16.6f%16.6f"), ("쉼표", "", "%d,%g,%g,%g"), ("쉼표와 빈칸 · TC RC", "", "%8d, %12.6f, %12.6f, %12.6f, 0, 0"), ("빈칸", "", "%d %g %g %g"),
                            ("I10", " I10=Y", "%10d%16.6f%16.6f%16.6f"), ("LONG", " LONG=Y", "%20d%20.6f%20.6f%20.6f")):
        c.put("d.dynain", "*KEYWORD%s\n*NODE\n%s*END\n" % (head, "".join(form % ((n,) + p) + "\n" for n, p in want.items())))
        rc, log, d = c.op("m.k", "  - type: update\n    dynain: d.dynain\n")
        rc2, log2 = c.run("update", "u.yaml")
        same = lambda x: set(x.nodes) == set(want) and all(abs(a - b) < 1e-6 for n in want for a, b in zip(x.nodes[n], want[n]))
        c.check("U-2 %s dynain — 절점 여덟이 모두 그 자리로 · assemble · 단독" % tag, rc == rc2 == 0 and same(d) and same(Deck(c.path("o2.k"))), (rc, rc2, log[-300:], log2[-300:]))
    return c.done()


if __name__ == "__main__":
    sys.exit(main())
