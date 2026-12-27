#!/usr/bin/env python3
# refine 과 2차 변환이 이미 2차인 이웃의 중간절점을 다시 쓰는지 절점 번호로 재는 회귀 시험
"""refine 과 이웃의 중간절점 (2026-12-26 · 미룬 결함 31 · 59번).

왜 이 시험이 있나.

  2차 파트 옆의 1차 파트를 refine(1:2) 하면 맞닿은 면의 모서리 가운데마다 새 절점을 지어, 이웃의 중간절점과 같은 자리에 절점이 둘이었다. 두 파트는 코너에서만
  이어졌다. 경계 면의 셸을 refine 한 뒤 옆 솔리드를 2차로 올리면 이웃의 중간절점 대신 refine 이 지은 절점을 썼다. 모두 rc 0 이고 말이 없었다.

무엇을 보나(★ 는 옛 바이너리에서 빨갛다).
  R-1 ★20 절점 이웃 옆의 refine 1:2 — 같은 자리의 절점 짝이 없고, 맞닿은 면의 모서리 넷에서 이웃의 번호를 쓰며, 그 수를 말한다. 폭 셋(LONG 덱에는 요소를 더하지 않는다) · 단독도
  R-2 ★굽은 모서리 — 이웃의 중간절점을 옮기지 않고 그 자리에서 이어진다
  R-3 ★8 절점 셸 옆의 4 절점 셸도 같다
  R-4 1:3 과 1차 이웃에는 그 글이 없고 짝도 없다
  R-6 ★그 이웃이 인클루드에 있을 때 — 쪼갠 면을 나눠 쓰는 요소가 쪼개지지 않았다고 말한다. 머리 줄(*KEYWORD)이 없어 덱의 폭을 물려받는 파일도(2026-12-26 — I10 덱에서 건너뛰었다)
  R-5 ★경계 셸을 refine 한 뒤 옆 솔리드를 hex20 — 짝이 없고 두 걸음과 같다
  R-7 ★제 *KEYWORD 로 폭이 다른 인클루드의 이웃도(2026-12-28 — 그 파일을 건너뛰고 말하지 않았다)

usage: test_refine_neighbor_mids.py <KooRemapper 바이너리>
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import HEXM, QUADM, STEEL, Case, Grid, deck, rows, step, warned  # noqa: E402


def make(kinds, shell=False, bow=0.0, fmt="표준"):
    """x 로 이어진 파트들 — hex20 · hex · quad8 · quad. shell 이면 x = 1 면에 셸 파트 3. bow 면 그 면의 세로 모서리 중간절점을 x 로 옮긴다"""
    g, cards, body = Grid(), [], []
    for p, kind in enumerate(kinds, 1):
        solid = kind.startswith("hex")
        cards += ["*PART", "p%d" % p, ("c", p, p, 1)] + (["*SECTION_SOLID", ("c", p, 23 if kind == "hex20" else 1)] if solid else
                                                         ["*SECTION_SHELL", ("c", p, 23 if kind == "quad8" else 2, "1.0", 3), ("c", "0.1", "0.1", "0.1", "0.1")])
        ns = g.hexa(p - 1, 0, 0) if solid else g.quad(p - 1, 0, 0)
        if kind == "hex20":
            m = g.mids(ns, HEXM)
            for n, (a, b) in zip(m, HEXM):
                if bow and {a, b} in ({1, 5}, {2, 6}):
                    g.pts[n - 1] = (n, (g.pts[n - 1][1][0] + bow,) + g.pts[n - 1][1][1:])
            body += ["*ELEMENT_SOLID_H20"] + rows(p, p, ns + m, True)
        else:
            body += ["*ELEMENT_SOLID" if solid else "*ELEMENT_SHELL"] + rows(p, p, ns + (g.mids(ns, QUADM) if kind == "quad8" else []))
    if shell:
        cards += ["*PART", "s", ("c", 3, 3, 1), "*SECTION_SHELL", ("c", 3, 2, "1.0", 3), ("c", "0.1", "0.1", "0.1", "0.1")]
        body += ["*ELEMENT_SHELL"] + rows(3, 3, [g.node(q) for q in ((1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1))])
    return deck(cards + STEEL + body, g, fmt)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    c = Case(sys.argv[1], "refine_mids")
    fine = lambda p, r=2: step("refine", p, ratio=r)
    said = "이미 2차인 이웃의 중간절점을 다시 썼다"

    def share(d, a, b):
        return {n for _, _, ns in d.of(a).values() for n in ns} & {n for _, _, ns in d.of(b).values() for n in ns}
    bad = []
    for fmt in ("표준", "I10", "쉼표"):
        for cmd in ("assemble", "refine"):
            c.put("m.k", make(("hex20", "hex"), fmt=fmt))
            rc, log, d = c.op("m.k", fine(2), cmd=cmd)
            if rc != 0 or d.twins() or len(share(d, 1, 2)) != 8 or "4 곳은 " + said not in log or c.strict() != 0:
                bad.append((fmt, cmd, rc, d and (d.twins(), len(share(d, 1, 2))), log[-300:]))
    c.check("R-1 ★20 절점 이웃 옆 refine 1:2 — 짝 0 · 나눠 쓰는 절점 여덟(코너 넷 + 중간 넷) · 글 · strict · 폭 셋 · 단독도", not bad, bad[:2])
    c.put("m.k", make(("hex20", "hex"), bow=0.1))
    rc, log, d = c.op("m.k", fine(2))
    ends = sorted(round(d.nodes[n][0], 6) for n in share(d, 1, 2)) if d else []
    c.check("R-2 ★굽은 모서리 — 세로 모서리 둘의 이웃 중간절점(x = 1.1)을 그대로 쓴다", rc == 0 and len(ends) == 8 and ends[-2:] == [1.1, 1.1], (rc, ends, log[-300:]))
    c.put("m.k", make(("quad8", "quad")))
    rc, log, d = c.op("m.k", fine(2))
    c.check("R-3 ★8 절점 셸 옆의 4 절점 셸 — 짝 0 · 나눠 쓰는 절점 셋 · 글", rc == 0 and not d.twins() and len(share(d, 1, 2)) == 3 and said in log, (rc, d and d.twins(), log[-300:]))
    for kinds, ratio, tag in ((("hex20", "hex"), 3, "20 절점 이웃 · 1:3"), (("hex", "hex"), 2, "1차 이웃 · 1:2")):
        c.put("m.k", make(kinds))
        rc, log, d = c.op("m.k", fine(2, ratio))
        c.check("R-4 %s — 그 글이 없고 짝도 없다" % tag, rc == 0 and said not in log and not d.twins(), (rc, d and d.twins(), log[-300:]))
    c.put("m.k", make(("hex20", "hex"), shell=True))
    one, two = c.both("m.k", fine(3), step("hex20", 2))
    c.check("R-5 ★경계 셸 refine → 옆 솔리드 hex20 — 짝 0 · 두 솔리드가 여덟 절점을 나눠 쓴다 · 두 걸음과 같다",
            one[0] == two[0] == 0 and not one[2].twins() and len(share(one[2], 1, 2)) == 8 and one[2].shape() == two[2].shape(),
            (one[0], two[0], one[2] and (one[2].twins(), len(share(one[2], 1, 2))), one[1][-300:]))
    bad = []
    for fmt in ("표준", "I10", "쉼표"):
        for head in (True, False):
            L = make(("hex20", "hex"), fmt=fmt).split("\n")
            s = next(i for i, l in enumerate(L) if l.startswith("*ELEMENT"))
            e = next(i for i in range(s + 1, len(L)) if L[i].startswith("*"))
            c.put("m.k", "\n".join(L[:s] + ["*INCLUDE", "inc.k"] + L[e:]))
            c.put("inc.k", "\n".join(([L[0]] if head else []) + L[s:e] + (["*END"] if head else [])) + "\n")
            rc, log, _ = c.op("m.k", fine(2))
            if rc != 0 or not warned(log, "나눠 쓰는 요소 1개(PID 1 1개)", "쪼개지 않았다"):
                bad.append((fmt, "머리 있음" if head else "머리 없음", rc, log[-400:]))
    c.check("R-6 ★인클루드의 20 절점 이웃 — 쪼개지 않은 요소 1개를 [WARN] 으로 말한다(폭 셋 · 머리 줄 유무)", not bad, bad[:2])
    bad = []
    for fmt, own in (("표준", "I10"), ("표준", "LONG"), ("I10", "표준"), ("I10", "LONG"), ("쉼표", "I10")):
        for kind in ("hex20", "hex"):
            L, I = (make((kind, "hex"), fmt=x).split("\n") for x in (fmt, own))
            cut = lambda X: (lambda s: (s, next(i for i in range(s + 1, len(X)) if X[i].startswith("*"))))(next(i for i, l in enumerate(X) if l.startswith("*ELEMENT")))
            (s, e), (si, ei) = cut(L), cut(I)
            c.put("m.k", "\n".join(L[:s] + ["*INCLUDE", "inc.k"] + L[e:]))
            c.put("inc.k", "\n".join([I[0]] + I[si:ei] + ["*END"]) + "\n")
            rc, log, _ = c.op("m.k", fine(2))
            if rc != 0 or not warned(log, "나눠 쓰는 요소 1개(PID 1 1개)", "쪼개지 않았다"):
                bad.append((fmt, own, kind, rc, log[-400:]))
    c.check("R-7 ★제 *KEYWORD 로 폭이 주 덱과 다른 인클루드의 이웃도 제 폭으로 읽어 말한다(폭 짝 다섯 · 1차 · 2차)", not bad, bad[:2])
    return c.done()


if __name__ == "__main__":
    sys.exit(main())
