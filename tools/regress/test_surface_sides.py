#!/usr/bin/env python3
# extract_surface 의 윗면 · 아랫면이 기울기와 상관없이 같은 면인지 셸 수와 자리로 재는 회귀 시험
"""윗면 · 아랫면 고르기 (2026-12-26 · 미룬 결함 30번).

왜 이 시험이 있나.

  face: top · bottom 이 법선의 부호만 봐서 판이 0.001 도만 기울어도 옆면의 반이 윗면에 들었다. 여덟 장이어야 할 셸이 열두세 장이었고, 사면체 판은 기울지
  않아도 그랬다. replace 의 simple_bent 도 같은 면을 기준 셸로 썼다. 모두 rc 0 이고 말이 없었다.

무엇을 보나(★ 는 옛 바이너리에서 빨갛다).
  F-1 ★4 x 2 육면체 판을 일곱 가지로 기울여 — 윗면 여덟 · 아랫면 여덟 · all 은 스물여덟 그대로 · 고른 수를 말한다. assemble 과 단독이 같다
  F-2 ★같은 판의 사면체 메시 — 윗면 열여섯 · 아랫면 열여섯
  F-3 ★능선이 있는 판 — 45 도보다 가파른 윗면도 빠지지 않는다. 기울여도 같다
  F-4 ★50 도로 기운 판 — 가르지 못하므로 위를 보는 면을 모두 넣고 [WARN]
  F-8 ★셸뿐인 파트 · F-9 ★셸 덱을 준 simple_bent — 위아래가 없으므로 rc 1 이고 까닭을 말한다(반올림 오차로 고르지 않는다)
  F-5 ★mid_surface — 0.001 도 기울어도 여덟 장이고 판의 가운데에 있다
  F-6 ★replace 의 simple_bent — 0.001 도 기운 기준과 그대로의 기준이 같은 메시를 낸다
  F-7 ★위로 솟은 자리의 비탈(60 도)은 윗면에 들고 판의 옆면은 들지 않는다
  F-10 ★파트를 적지 않고 돌릴 때 솔리드에 붙은 셸(윗면 · 가운데 · 아랫면)이 솔리드의 자유면을 가리지 않는다 — 셸이 없는 덱과 같은 면. 떨어진 셸은 all 만 옮긴다. 단독이 assemble 과 같다

usage: test_surface_sides.py <KooRemapper 바이너리>
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import math  # noqa: E402

from elem_decks import SIX, STEEL, Case, Deck, Grid, deck, rows, step, warned  # noqa: E402


def plate(ax=0.0, ay=0.0, up=None, tet=False, n=(4, 2)):
    """n 장의 판(z 0 ~ 0.5)을 x · y 축으로 ax · ay 도 돌린다. up(x, y) 이면 윗면을 그만큼 올린다"""
    g, els = Grid(), []
    for i in range(n[0]):
        for j in range(n[1]):
            h = g.hexa(i, j, 0, 1, 1, 0.5)
            for ns in ([[h[a] for a in t] + [h[t[3]]] * 4 for t in SIX] if tet else [h]):
                els += rows(len(els) + 1, 1, ns)
    pts = []
    for k, (x, y, z) in g.pts:
        z += up(x, y) if up and z > 0.4 else 0
        a, b = math.radians(ax), math.radians(ay)
        y, z = y * math.cos(a) - z * math.sin(a), y * math.sin(a) + z * math.cos(a)
        x, z = x * math.cos(b) + z * math.sin(b), -x * math.sin(b) + z * math.cos(b)
        pts.append((k, (x, y, z)))
    top = {k for k, p in g.pts if p[2] > 0.4}
    return deck(["*PART", "p", ("c", 1, 1, 1), "*SECTION_SOLID", ("c", 1, 10 if tet else 1)] + STEEL + ["*ELEMENT_SOLID"] + els, pts), top


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    c = Case(sys.argv[1], "surface_sides")

    def pull(face, *more):
        """assemble · 단독이 뽑은 셸 파트 — (rc, 셸의 절점 자리 묶음, 글)"""
        rc, log, d = c.op("m.k", step("extract_surface", 1, output_pid=9, thickness=0.1, **({"face": face} if face != "mid" else {"mid_surface": "true"})))
        rc2, log2 = c.run("extract-surface", "m.k", "s.k", *(("--face", face) if face != "mid" else ("--mid-surface",)), "--thickness", "0.1", "--output-pid", "9")
        s = Deck(c.path("s.k")) if rc2 == 0 else None
        at = lambda x: sorted(tuple(sorted(tuple(round(v, 5) for v in x.nodes[n]) for n in set(ns))) for _, pid, ns in x.elems.values() if pid == 9) if x else None
        return rc, rc2, at(d), at(s), log, log2
    ridge = lambda h: lambda x, y: h if abs(x - 2) < 0.1 else 0.0
    tilts = ((0, 0), (0.001, 0), (0, 0.001), (0.001, 0.001), (5, 3), (30, 0), (40, 0))
    for tag, kw, cases, want in (("F-1 ★육면체 판", {}, tilts, 8), ("F-2 ★사면체 판", {"tet": True}, ((0, 0), (0.001, 0), (5, 3), (30, 0)), 16),
                                 ("F-3 ★높이 0.6 의 능선", {"up": ridge(0.6)}, ((0, 0), (0.001, 0), (0, 0.001)), 8), ("F-3 ★높이 1.5 의 능선(56 도)", {"up": ridge(1.5)}, ((0, 0), (0.001, 0), (0, 0.001)), 8)):
        bad = []
        for ax, ay in cases:
            text, top = plate(ax, ay, **kw)
            c.put("m.k", text)
            pos = {tuple(round(v, 5) for v in p) for n, p in Deck(c.path("m.k")).nodes.items() if n in top}
            for face in ("top", "bottom"):
                rc, rc2, a, s, log, log2 = pull(face)
                right = a is not None and all(set(q) <= pos for q in a) if face == "top" else a is not None and not any(set(q) & pos for q in a)
                if rc or rc2 or len(a) != want or a != s or not right or "윗면 %d" % want not in log or "윗면 %d" % want not in log2 or "[WARN]" in log:
                    bad.append((ax, ay, face, rc, rc2, a and len(a), s and len(s), log[-250:]))
        c.check("%s — %d 가지 기울기에서 윗면 · 아랫면 %d 장씩 · 자리 · 글 · 단독도" % (tag, len(cases), want), not bad, bad[:3])
    c.put("m.k", plate(0.001, 0)[0])
    c.check("F-1 all 은 자유면 스물여덟 모두", [len(x) for x in pull("all")[2:4]] == [28, 28])
    c.put("m.k", plate(50, 0)[0])
    rc, rc2, a, s, log, log2 = pull("top")
    c.check("F-4 ★50 도 기운 판 — 위를 보는 면(윗면 여덟 + 옆면 넷)을 모두 넣고 [WARN] 이 45 도를 말한다", rc == rc2 == 0 and len(a) == 12 and a == s and warned(log, "45°") and warned(log2, "45°"),
            (rc, rc2, a and len(a), log[-300:]))
    c.put("m.k", plate(0.001, 0)[0])
    rc, rc2, a, s, log, log2 = pull("mid")
    c.check("F-5 ★mid_surface · 0.001 도 — 여덟 장 · z 0.25 근처", rc == rc2 == 0 and len(a) == len(s) == 8 and all(abs(p[2] - 0.25) < 1e-3 for q in a + s for p in q), (rc, rc2, a and len(a), s and len(s), log[-300:], log2[-300:]))
    c.put("m.k", plate()[0])
    c.put("det.k", plate(up=lambda x, y: 0.0, n=(4, 2))[0])
    got = []
    for ay in (0, 0.001):
        c.put("ref.k", plate(0, ay)[0])
        rc, log, d = c.op("m.k", step("replace", 1, detail_flat="det.k", simple_bent="ref.k"))
        got.append((rc, sorted(d.nodes.values()) if d else None, log[-300:]))
    c.check("F-6 ★replace simple_bent — 0.001 도 기운 기준도 같은 메시(자리 1e-3)", got[0][0] == got[1][0] == 0 and len(got[0][1]) == len(got[1][1]) and
            all(abs(p - q) < 1e-3 for a, b in zip(sorted(got[0][1], key=lambda t: [round(v, 2) for v in t]), sorted(got[1][1], key=lambda t: [round(v, 2) for v in t])) for p, q in zip(a, b)),
            [(g[0], g[1] and len(g[1]), g[2]) for g in got])
    bump = lambda x, y: 1.74 if 2 <= x <= 3 and 2 <= y <= 3 else 0.0   # 5 x 5 판의 가운데 한 장이 솟고 둘레 여덟 장이 비탈이다
    c.put("m.k", plate(0, 0.001, up=bump, n=(5, 5))[0])
    rc, rc2, a, s, log, log2 = pull("top")
    c.check("F-7 ★솟은 자리의 비탈은 윗면 — 스물다섯 장 모두 · 옆면은 들지 않는다", rc == rc2 == 0 and len(a) == 25 and a == s, (rc, rc2, a and len(a), log[-300:]))
    g, bad = Grid(), []                                                       # 휜 셸 여덟 장 — 예전엔 반올림 오차로 몇 장을 윗면이라 했다
    arc = lambda i, y: g.node((10 * math.sin(0.1 * i), y, 10 * math.cos(0.1 * i)))
    els = [r for i in range(8) for r in rows(i + 1, 1, [arc(i, 0), arc(i + 1, 0), arc(i + 1, 1), arc(i, 1)])]
    c.put("m.k", deck(["*PART", "p", ("c", 1, 1, 1), "*SECTION_SHELL", ("c", 1, 2, "1.0", 3), ("c",) + ("0.4",) * 4] + STEEL + ["*ELEMENT_SHELL"] + els, g))
    for face in ("top", "bottom", "mid"):
        rc, rc2, a, s, log, log2 = pull(face)
        if (rc, rc2, a, s) != (1, 1, None, None) or "솔리드가 없다(셸 8 장)" not in log or "솔리드가 없다(셸 8 장)" not in log2:
            bad.append((face, rc, rc2, log[-300:], log2[-300:]))
    c.put("ref.k", open(c.path("m.k"), encoding="utf-8").read())
    c.check("F-8 ★셸뿐인 파트의 top · bottom · mid_surface — rc 1 · 산출 없음 · 까닭. all 은 여덟 장 그대로", not bad and [len(x) for x in pull("all")[2:4]] == [8, 8], bad[:2])
    c.put("m.k", plate()[0])
    rc, log, d = c.op("m.k", step("replace", 1, detail_flat="det.k", simple_bent="ref.k"))
    c.check("F-9 ★simple_bent 에 셸 덱 — rc 1 · 까닭 · shell_bent 로 주라고 말한다", rc == 1 and d is None and "솔리드가 없다" in log and "shell_bent" in log, (rc, log[-300:]))
    bad = []                                                                  # 두 층 솔리드 판(2 x 2 x 2)에 셸 넉 장을 붙인다 — 층 사이에 붙은 셸은 어느 자유면도 아니다
    for z in (None, 0, 1, 2):
        for apart in (False, True):
            g, els, sh = Grid(), [], []
            for k in range(8):
                els += rows(k + 1, 1, g.hexa(k % 2, k // 2 % 2, k // 4))
            for k in range(4 if z is not None else 0):
                sh += rows(11 + k, 2, g.quad(k % 2, k // 2, z))
            sh += rows(20, 2, g.quad(10, 0, 5)) if apart else []
            c.put("m.k", deck(["*PART", "p", ("c", 1, 1, 1), "*PART", "s", ("c", 2, 2, 1), "*SECTION_SOLID", ("c", 1, 1), "*SECTION_SHELL", ("c", 2, 2, "1.0", 3), ("c",) + ("0.1",) * 4] + STEEL +
                              ["*ELEMENT_SOLID"] + els + (["*ELEMENT_SHELL"] + sh if sh else []), g))
            for face, want in (("top", 4), ("bottom", 4), ("mid", 4), ("all", 24 + apart)):
                how = {"mid_surface": "true"} if face == "mid" else {"face": face}
                rc, log, d = c.op("m.k", step("extract_surface", 0, output_pid=9, thickness=0.1, **how))
                rc2, log2 = c.run("extract-surface", "m.k", "s.k", *(("--mid-surface",) if face == "mid" else ("--face", face)), "--thickness", "0.1", "--output-pid", "9")
                s = Deck(c.path("s.k")) if rc2 == 0 else None
                at = lambda x: sorted(tuple(sorted(x.nodes[n] for n in ns)) for _, pid, ns in x.elems.values() if pid == 9) if x else []
                flat = {"top": 2, "bottom": 0, "mid": 1}.get(face)
                if rc or rc2 or len(at(s)) != want or at(d) != at(s) or (flat is not None and any(abs(p[2] - flat) > 1e-6 for q in at(s) for p in q)):
                    bad.append((z, apart, face, rc, rc2, len(at(d)), len(at(s)), log2[-200:]))
    c.check("F-10 ★솔리드에 붙은 셸이 자유면을 가리지 않는다 — 붙은 자리 셋과 없음 · 떨어진 셸 · 단독과 assemble · 서른두 판", not bad, bad[:3])
    return c.done()


if __name__ == "__main__":
    sys.exit(main())
