#!/usr/bin/env python3
# 뒤 네 절점이 중간절점이 아닌 셸(두께 방향 코너를 적은 1차 셸)에 2차 요소식을 주면 멈추거나 그대로 두는지 재는 회귀 시험
"""1차 요소식 아래 8 절점으로 적은 셸 (2026-12-26 · 미룬 결함 61번).

왜 이 시험이 있나.

  1차 ELFORM(16 …)의 *ELEMENT_SHELL 이 N5 ~ N8 에 두께 방향의 윗면 코너를 적을 수 있다. 그 파트에 elform 23 · 24 나 quad8 · tria6 을 걸면 요소가 이미 2차인 줄
  알고 섹션 번호만 바꿨다. LS-DYNA 는 23 · 24 아래에서 그 네 절점을 모서리의 중간절점으로 읽으므로 요소가 망가진다. rc 0 이고 경고도 없었다.

무엇을 보나(★ 는 옛 바이너리에서 빨갛다).
  C-1 ★파트를 적은 elform 23 · 24 · quad8 · tria6 — rc 1 · 산출 없음 · 까닭과 빠져나갈 길(먼저 1차 요소식)을 말한다. 폭 넷
  C-2 ★파트를 적지 않으면 — rc 0 · 그 파트의 섹션과 요소는 그대로 · [WARN]. 다른 파트는 올린다
  C-3 ★단독 elform · convert 도 assemble 과 같다
  C-4 뒤 네 절점이 정말 모서리 가운데면 예전과 같다(elform 은 섹션만 바꾸고 quad8 · tria6 은 그대로 둔다)
  C-5 말한 길(먼저 elform 2)을 따르면 뒤 절점이 없는 4 절점 셸이 되고, 그 산출은 23 으로 오른다

usage: test_elform_thick_shell_corners.py <KooRemapper 바이너리>
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import FMTS, QUADM, STEEL, Case, Deck, Grid, deck, elform, step, warned  # noqa: E402


def make(kinds, tri=False, fmt="표준"):
    """kinds — PID 차례로 thick(뒤가 윗면 코너) · mid(뒤가 모서리 가운데) · plain(1차). 섹션은 모두 ELFORM 16"""
    g, cards, els = Grid(), [], []
    for p, kind in enumerate(kinds, 1):
        cards += ["*PART", "p%d" % p, ("c", p, p, 1), "*SECTION_SHELL", ("c", p, 16, "1.0", 3), ("c", "0.1", "0.1", "0.1", "0.1")]
        for i in range(2):
            q, up = g.quad(i, 3 * p, 0), g.quad(i, 3 * p, 0.1)
            if tri:
                q, up = [q[0], q[1], q[2], q[2]], [up[0], up[1], up[2], up[2]]   # 삼각 — N3 = N4 · 뒤는 1-2 · 2-3 · 3-1 · 3-1
                back = up if kind == "thick" else g.mids(q[:3], ((0, 1), (1, 2), (2, 0), (2, 0)))
            else:
                back = up if kind == "thick" else g.mids(q, QUADM)
            els.append(("e", len(els) + 1, p) + tuple(q) + (tuple(back) if kind != "plain" else ()))
    return deck(cards + STEEL + ["*ELEMENT_SHELL"] + els, g, fmt)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    c = Case(sys.argv[1], "thick_corners")
    for tri, ops in ((False, (("elform 23", lambda p: elform(23, p)), ("quad8", lambda p: step("quad8", p)))),
                     (True, (("elform 24", lambda p: elform(24, p)), ("tria6", lambda p: step("tria6", p))))):
        shape = "삼각" if tri else "사각"
        for name, op in ops:
            bad = []
            for fmt in FMTS:
                c.put("m.k", make(["thick"], tri, fmt))
                rc, log, d = c.op("m.k", op(1))
                if rc != 1 or d is not None or "모서리 가운데" not in log or "먼저 elform" not in log:
                    bad.append((fmt, rc, log[-400:]))
            c.check("C-1 ★%s 셸 · %s(PID 1) — rc 1 · 산출 없음 · 까닭과 길 · 폭 넷" % (shape, name), not bad, bad[:2])
            c.put("m.k", make(["thick", "plain"], tri))
            before = Deck(c.path("m.k"))
            rc, log, d = c.op("m.k", op(0))
            up = 24 if tri else 23
            c.check("C-2 ★%s 셸 · %s(파트를 적지 않음) — PID 1 은 그대로 · [WARN] · PID 2 는 오른다" % (shape, name),
                    rc == 0 and d.elform(1) == 16 and d.of(1) == before.of(1) and d.elform(2) == up and all(len(ns) > (6 if not tri else 5) for _, _, ns in d.of(2).values()) and
                    warned(log, "PID 1", "모서리 가운데"), (rc, d and d.secs, log[-500:]))
            alone = [c.op("m.k", op(p), cmd="elform" if "elform" in name else "convert") for p in (1, 0)]
            c.check("C-3 ★%s 셸 · 단독 %s — 적으면 rc 1 · 안 적으면 assemble 과 같은 덱" % (shape, name),
                    alone[0][0] == 1 and alone[1][0] == 0 and d is not None and alone[1][2].shape() == d.shape(), (alone[0][0], alone[1][0], alone[0][1][-300:]))
            c.put("m.k", make(["mid"], tri))
            before = Deck(c.path("m.k"))
            rc, log, d = c.op("m.k", op(1))
            want = up if "elform" in name else 16   # quad8 · tria6 은 이미 2차인 파트를 예전부터 그대로 둔다
            c.check("C-4 %s 셸 · %s — 뒤 절점이 모서리 가운데면 예전 그대로(섹션 %d · 요소 그대로)" % (shape, name, want), rc == 0 and d.elform(1) == want and d.of(1) == before.of(1), (rc, log[-400:]))
    c.put("m.k", make(["thick"]))
    rc, log, d = c.op("m.k", elform(2), "low")
    rc2, log2, d2 = c.op("low.k", elform(23))
    c.check("C-5 먼저 elform 2 → 그 산출에 elform 23 — 4 절점으로 내렸다가 8 절점으로 · strict 통과",
            rc == rc2 == 0 and all(len(ns) == 4 for _, _, ns in d.of(1).values()) and d2.elform(1) == 23 and all(len(ns) == 8 for _, _, ns in d2.of(1).values()) and c.strict() == 0,
            (rc, rc2, log[-200:], log2[-300:]))
    return c.done()


if __name__ == "__main__":
    sys.exit(main())
