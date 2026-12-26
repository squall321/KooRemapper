#!/usr/bin/env python3
# 사면체 · 오면체만 받는 요소식을 그 꼴이 없는 파트에 주면 건너뛰고 말하는지 재는 회귀 시험
"""한 꼴만 받는 1차 요소식 (2026-12-26 · 미룬 결함 57번).

왜 이 시험이 있나.

  ELFORM 4 · 10 · 13 · 42 · 60 은 4 절점 사면체, 15 · 21 · 22 · 115 는 6 절점 오면체다(Vol_I *SECTION_SOLID). 20 절점 육면체 파트에 13 을 주면 앞 네 절점
  (아랫면)만 남긴 부피 0 사면체를 썼고, 8 절점 육면체 파트는 섹션만 바꿔 LS-DYNA 가 앞 네 절점만 읽게 됐다. 둘 다 rc 0 이고 아무 말이 없었다.

무엇을 보나(★ 는 옛 바이너리에서 빨갛다).
  S-1 ★20 절점 육면체 파트 + 아홉 요소식 — rc 0 · 섹션과 요소가 그대로 · [WARN] 이 PID 와 까닭을 말한다. 폭 넷(표준 · I10 · LONG · 쉼표)
  S-2 ★8 절점 육면체 파트도 같다 · 파트를 적지 않아도 · 단독 elform 도
  S-3 ★육면체와 사면체가 섞인 파트 — rc 1 · 산출 없음 · 육면체 수를 말한다
  S-4 사면체 파트는 예전처럼 바꾼다 — 10 절점은 네 코너로 내리고 부피가 그대로다. ★15 절점 사면체(ELFORM 26)도 같다
  S-5 ★사면체와 오면체가 섞인 파트 — rc 0 · [WARN] 이 ESORT 를 말한다
  S-6 ★육면체 파트와 사면체 파트가 있는 덱에 파트를 적지 않은 elform 13 — 사면체 파트만 바뀐다
  S-7 ★피라미드가 섞인 사면체 파트 — rc 1 의 글이 피라미드라고 말한다(육면체 6 개라고 했다). elform · tet10

usage: test_elform_shape_only.py <KooRemapper 바이너리>
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import FMTS, HEXM, SIX, STEEL, TETM, Case, Deck, Grid, deck, elform, rows, warned  # noqa: E402

TET, PENTA = (4, 10, 13, 42, 60), (15, 21, 22, 115)


def make(parts, fmt="표준"):
    """parts — [(PID, ELFORM, 꼴 …)]. 꼴 — hex · hex20 · tet · tet10 · tet15 · penta · pyra. 파트마다 y 로 띄운다"""
    g, cards, els, eid = Grid(), [], [], 0
    for pid, ef, *kinds in parts:
        cards += ["*PART", "p%d" % pid, ("c", pid, pid, 1), "*SECTION_SOLID", ("c", pid, ef)]
        for i, kind in enumerate(kinds):
            h = g.hexa(i, 3 * pid, 0)
            if kind in ("hex", "hex20"):
                cells = [h + (g.mids(h, HEXM) if kind == "hex20" else [])]
            elif kind == "pyra":
                cells = [h[:4] + [g.node((i + 0.5, 3 * pid + 0.5, 1))] * 4]
            elif kind == "penta":
                cells = [[h[0], h[1], h[5], h[4], h[3], h[3], h[7], h[7]]]   # 오면체 — 앞 네 절점이 사각 면, N5 = N6 · N7 = N8 이 맞은편 모서리
            else:
                cells = []
                for t in SIX:
                    c = [h[a] for a in t]
                    m = g.mids(c, TETM) if kind != "tet" else []
                    if kind == "tet15":
                        P = dict(g.pts)
                        at = lambda *k: g.node(tuple(sum(P[c[a]][j] for a in k) / len(k) for j in range(3)))
                        m += [at(0, 1, 2), at(0, 1, 3), at(1, 2, 3), at(0, 2, 3), at(0, 1, 2, 3)]
                    cells.append(c + (m or [c[3]] * 4))
            for ns in cells:
                eid += 1
                els += rows(eid, pid, ns, len(ns) > 8)
    return deck(cards + STEEL + ["*ELEMENT_SOLID"] + els, g, fmt)


def volume(d, pid):
    """사면체 파트의 부피 합 — 음수 요소가 있으면 None"""
    total = 0.0
    for _, _, ns in d.of(pid).values():
        a, b, c, e = (d.nodes[n] for n in ns[:4])
        u, v, w = ([q[j] - a[j] for j in range(3)] for q in (b, c, e))
        vol = ((u[1] * v[2] - u[2] * v[1]) * w[0] + (u[2] * v[0] - u[0] * v[2]) * w[1] + (u[0] * v[1] - u[1] * v[0]) * w[2]) / 6
        if vol <= 1e-9:
            return None
        total += vol
    return total


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    c = Case(sys.argv[1], "shape_only")
    for kind, own, tag in (("hex20", 23, "S-1 ★20 절점 육면체"), ("hex", 1, "S-2 ★8 절점 육면체")):
        for fmt in FMTS:
            c.put("m.k", make([(1, own, kind, kind)], fmt))
            before, bad = Deck(c.path("m.k")), []
            for ef in TET + PENTA:
                for pid, cmd in ((1, "assemble"), (0, "assemble"), (1, "elform")):
                    rc, log, d = c.op("m.k", elform(ef, pid), cmd=cmd)
                    word = "사면체가 없다" if ef in TET else "응집 파트에만" if ef in (21, 22) and not pid else "오면체가 없다"   # 21 · 22 는 응집 오면체 — 파트를 안 적으면 그 까닭이 먼저
                    if rc != 0 or d is None or d.shape() != before.shape() or not warned(log, "PID 1", word):
                        bad.append((ef, pid, cmd, rc, log[-300:]))
            c.check("%s · %s 덱 — 아홉 요소식 모두 섹션 · 요소 그대로 · [WARN]" % (tag, fmt), not bad, bad[:2])
    for ef, mix in ((13, ("hex", "tet")), (10, ("hex20", "tet10")), (15, ("hex", "penta"))):
        c.put("m.k", make([(1, 1, *mix)]))
        rc, log, d = c.op("m.k", elform(ef))
        c.check("S-3 ★%s + elform %d — rc 1 · 산출 없음 · 육면체 수를 말한다" % (" · ".join(mix), ef), rc == 1 and d is None and "꼴이 섞였다" in log and "육면체 1 개" in log, (rc, log[-400:]))
    for kind, own in (("tet", 10), ("tet10", 16), ("tet15", 26)):
        c.put("m.k", make([(1, own, kind, kind)]))
        bad = []
        for ef in TET:
            rc, log, d = c.op("m.k", elform(ef))
            vol = volume(d, 1) if d else None
            if rc != 0 or d.elform(1) != ef or len(d.of(1)) != 12 or any(len(set(ns)) != 4 for _, _, ns in d.of(1).values()) or vol is None or abs(vol - 2) > 1e-6:
                bad.append((ef, rc, vol, log[-300:]))
        c.check("S-4 %s%s 파트 — 다섯 요소식을 받고 4 절점 · 부피 2 그대로" % ("★" if kind == "tet15" else "", kind), not bad, bad[:2])
    c.put("m.k", make([(1, 10, "tet", "penta")]))
    rc, log, d = c.op("m.k", elform(13))
    c.check("S-5 ★사면체 · 오면체가 섞인 파트 + elform 13 — rc 0 · ELFORM 13 · [WARN] 이 ESORT 를 말한다", rc == 0 and d.elform(1) == 13 and warned(log, "PID 1", "오면체 1 개", "ESORT"), (rc, log[-400:]))
    c.put("m.k", make([(1, 1, "hex", "hex"), (2, 10, "tet"), (3, 23, "hex20")]))
    before = Deck(c.path("m.k"))
    rc, log, d = c.op("m.k", elform(13, 0))
    c.check("S-6 ★파트를 적지 않은 elform 13 — 사면체 파트(PID 2)만 13 · 육면체 둘은 그대로 · [WARN]",
            rc == 0 and (d.elform(1), d.elform(2), d.elform(3)) == (1, 13, 23) and d.shape()[0] == before.shape()[0] and warned(log, "PID 1, 3", "사면체가 없다"),
            (rc, d and d.secs, log[-400:]))
    for op, name, mix, want in ((elform(13), "elform 13", ("tet", "pyra", "pyra"), ("피라미드 2 개",)), (elform(13), "elform 13", ("tet", "hex", "pyra"), ("육면체 1 개", "피라미드 1 개")),
                                ("  - type: tet10\n    target_pid: 1\n", "tet10", ("tet", "pyra"), ("피라미드 1 개",))):
        c.put("m.k", make([(1, 10, *mix)]))
        rc, log, d = c.op("m.k", op)
        c.check("S-7 ★%s + %s — rc 1 · 「%s」" % (" · ".join(mix), name, " · ".join(want)),
                rc == 1 and d is None and all(w in log for w in want) and ("육면체" in log) == (len(want) == 2), (rc, log[-400:]))
    return c.done()


if __name__ == "__main__":
    sys.exit(main())
