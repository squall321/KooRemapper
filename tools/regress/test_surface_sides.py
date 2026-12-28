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

벌어진 옆벽(2026-12-26 · 검토 1 · 2번) — 옆벽이 1 도만 벌어져 있어도 둥글린 모서리를 타고 옆벽이 모두 윗면으로 나갔다. 각진 모서리의 사면체 상자도 15 도부터 그랬다.
  F-11 ★위 모서리를 둥글리거나 모따기한 상자 · 각진 상자, 벌어진 각 2 ~ 20 도, 육면체와 사면체 — 옆벽이 한 장도 들지 않고 둥글린 면은 모두 든다. assemble 과 단독이 같다
  F-12 ★위아래를 다 둥글린 상자 · 기울인 상자 · 둥근 기둥도 같다
  F-13 80 도로 휜 판과 공은 한 장도 잃지 않는다 · [WARN] 도 없다(각도만 보고 자르면 휜 판이 빈다)
  F-14 ★위아래를 둥글린 기둥 · 상자를 7 ~ 40 도 기울여도 옆벽이 들지 않고 둥글린 면은 빠지지 않는다(2026-12-28 — 전엔 옆벽이 섞였다). 두 비탈이 30 도인 지붕은 제 축이 없어 그대로 z 축으로
       가른다
  F-15 ★둥글린 상자의 mid_surface 도 옆벽을 쓰지 않는다
  F-16 ★한 띠에서 일부만 옆벽으로 보았으면 [WARN] 으로 말한다(메시가 고르지 않은 잘린 공 — 말없이 24% 를 잃었다)
  F-17 ★휜 판의 끝 벽 — 한쪽 끝을 눕힌 50 ~ 75 도 호, 가운데를 맞춘 100 ~ 150 도 호의 윗면 · 아랫면에 끝 벽이 들지 않는다(전엔 45 도 넘게 기운 끝의 벽이 들었다)
       거친 물결의 각진 마루 너머 자락은 끝 벽이 아니다 — 가파른 면이 딸려 있다
  F-18 그릇의 테는 윗면이다 — 위를 똑바로 보는 테는 빼지 않고, 그 장수를 말한다. 비틀며 굽힌 네모 막대(예제 bendtwist)에서도 위를 보는 면을 빼지 않는다
  F-19 윗면을 빼지 않는다 — 비탈 45 도 · 48 도의 둥글린 사다리꼴 · 다리가 짧은 75 ~ 85 도 꺾은 판 · 바닥이 평평한 거친 돔 · 넓은 벽에 얹힌 두 단 모따기(22 · 47 도) · 사면체로 채운 공.
       둥글림보다 낮은 옆벽을 꺾이는 차례로 골라 빼던 규칙(2026-12-26 — 게시하지 않았다)이 이 꼴들의 맨 아래 줄을 말없이 뺐다. 낮은 옆벽은 설명서에 적은 한계다
  F-20 ★모서리를 둥글리거나 모따기한 상자를 simple_bent 로 — 상세를 늘린 양이 손으로 잰 펴진 길이(가운데 줄의 꺾은선)와 1.5%p 안에서 같고, 옮기지 못한 절점은 네 모퉁이의
       기둥뿐이다. 전엔 펴기를 모퉁이에서 시작해 23 ~ 27% 를 늘리고 절점의 셋째 몫을 평판 자리에 남겼다
  F-21 ★폭이 두께의 두 배쯤인 평판의 끝을 60 ~ 88 도로 꺾은 ㄷ 꼴 · 한쪽만 꺾은 ㄱ 꼴 · 눌러 만든 컵 — 다리와 벽이 윗면 · 아랫면에 남는다(2026-12-28 — 전엔 다리의 끝 벽이 반대쪽
       본면으로 보여 다리를 옆벽으로 뺐다 · 말이 없었다)
  F-22 ★두께가 반지름의 0.4 배 · 0.6 배인 두꺼운 호의 끝 벽도 옆면이다(2026-12-28 — 전엔 겉면이 끝 벽의 두 배가 넘을 때만 갈라, 끝 벽이 말없이 윗면에 남았다)
  F-23 ★둥글림보다 낮은 벌어진 벽은 가려지지 않아 윗면에 두되 [WARN] 으로 말한다(2026-12-28 — 전엔 말이 없었다). 벽이 곧으면 옆면이고, 벽이 없는 돔 · 꺾은 판에는 말하지 않는다
  F-24 ★모서리를 둥글린 판을 45 도 넘게 기울인 것 — 끝 벽에서 판까지 매끄럽게 이어져 가르지 못하는데 말이 없는 쪽이 있었다(2026-12-28). 면은 그대로 두고 [WARN] 으로 말한다
  F-25 ★발이 달린 판 — 안쪽 벽의 구배가 18 도를 넘으면 발바닥을 판의 끝으로 보아 바깥 벽을 말없이 윗면에 두었다(2026-12-28)
  F-26 ★옆벽이 20 도 벌어진 상자를 기울인 것 — 제 축으로 세워 가른다(2026-12-28 — 전엔 벽의 구배가 12 도를 넘으면 세우지 않았다)
  F-27 꺾은 판은 다리의 축으로 세우지 않는다 — 45 도 다리 둘 · 90 도 ㄱ 꼴 · Z 꼴 · 70 ~ 75 도 다리의 채널과 해트를 기울여도 다리가 모두 윗면 · 아랫면에 있고, [WARN] 도 끝 벽이라는 말도 없다
       (기울인 몸을 세우는 규칙의 첫 판이 한 다리를 옆벽으로 뺐다 — 게시하지 않았다). 턱이 있는 상자도 세우지 않는다
  F-28 F-21 · F-25 · F-26 의 고침이 닿지 말아야 할 꼴 — 좁은 각뿔대 · 모서리를 크게 딴 상자 · 두 조각으로 둥글린 상자를 기울인 것은 전부터 맞았다(고침의 첫 판이 말없이 틀리게 했다 — 게시하지 않았다)

usage: test_surface_sides.py <KooRemapper 바이너리>
"""
import itertools
import os
import re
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


def solid(n, at, tet=False, tilt=0.0, ring=False, skip=None):
    """n = (x, y, z) 장의 격자를 at(i, j, k) 자리로 옮긴 솔리드 — y 축으로 tilt 도 돌린다. ring 이면 x 로 한 바퀴 이어진다. skip(i, k) 인 칸은 비운다. (덱, 가장 위 · 가장 아래 격자층의 절점)"""
    a, ids, pts, els = math.radians(tilt), {}, [], []

    def node(i, j, k):
        q = (i % n[0] if ring else i, j, k)
        if q not in ids:
            ids[q] = len(ids) + 1
            x, y, z = at(*q)
            pts.append((ids[q], tuple(round(v, 4) for v in (x * math.cos(a) + z * math.sin(a), y, -x * math.sin(a) + z * math.cos(a)))))
        return ids[q]
    for i in range(n[0]):
        for j in range(n[1]):
            for k in range(n[2]):
                if skip and skip(i, k):
                    continue
                h = [node(i + p, j + q, k + r) for r in (0, 1) for p, q in ((0, 0), (1, 0), (1, 1), (0, 1))]
                for ns in ([[h[b] for b in t] + [h[t[3]]] * 4 for t in SIX] if tet else [h]):
                    els += rows(len(els) + 1, 1, ns)
    layer = lambda k: {v for q, v in ids.items() if q[2] == k}
    return deck(["*PART", "p", ("c", 1, 1, 1), "*SECTION_SOLID", ("c", 1, 10 if tet else 1)] + STEEL + ["*ELEMENT_SOLID"] + els, pts), layer(n[2]), layer(0)


def block(draft, top=0.0, bottom=0.0, cut=False, parts=4):
    """20 x 12 x 3 상자의 격자 — 옆벽이 위로 draft 도 좁아지고 위 · 아래 모서리를 parts 조각으로 둥글린다(cut 이면 한 조각 모따기). 맨 위 · 맨 아래 층이 곧 윗면 · 아랫면이다"""
    m, parts = max(top, bottom), 1 if cut else parts

    def axis(w):
        arc = [w - m + m * math.sin(math.pi / 2 * k / parts) for k in range(1, parts + 1)] if m else []
        return [-v for v in reversed(arc)] + [(w - m) * (k / 3 - 1) for k in range(7)] + arc
    X, Y = axis(10.0), axis(6.0)

    def drop(v, w, r):                                      # 모서리에서 v 만큼 간 자리가 r 로 둥글린 면에서 내려앉은 깊이
        e = abs(v) - (w - r)
        return 0.0 if r == 0 or e < 1e-9 else e if cut else r - math.sqrt(max(r * r - e * e, 0.0))

    def at(i, j, k):
        x, y = X[i], Y[j]
        hi, lo = (min(drop(x, 10.0, r) + drop(y, 6.0, r), r) for r in (top, bottom))
        z = lo + (3 - hi - lo) * k / 4
        t = z * math.tan(math.radians(draft))
        return x * (10 - t) / 10, y * (6 - t) / 6, z
    return (len(X) - 1, len(Y) - 1, 4), at


def bar(draft, x, y, high, cut=0.0):
    """x · y · high 의 한 층짜리 토막 — 옆벽이 위로 draft 도 좁아지고, 위아래 모서리를 cut 만큼 한 조각으로 딴다"""
    n = 6 if cut else 4

    def line(i, w):
        return (math.copysign(w, i - 1), cut) if cut and i in (0, n) else ((w - cut) * ((i - (cut > 0)) / 2 - 1), 0.0)

    def at(i, j, k):
        w = high * k * math.tan(math.radians(draft))
        (a, p), (b, q) = line(i, x / 2 - w), line(j, y / 2 - w)
        return a, b, high - max(p, q) if k else max(p, q)
    return (n, n, 1), at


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
    # ── 벌어진 옆벽(검토 1 · 2번) — 격자의 맨 위 층이 윗면이고 맨 아래 층이 아랫면이다. 옆벽은 그 사이의 층이다
    def within(a, layer, pos):                              # 절점이 모두 그 층에 있는 셸의 수
        spots = {tuple(round(v, 5) for v in pos[k]) for k in layer}
        return sum(set(q) <= spots for q in a)

    def cells(tag, kinds, faces=("top", "bottom")):
        bad = []
        for n, at, tet, tilt, ring in kinds:
            text, over, under = solid(n, at, tet, tilt, ring)
            c.put("m.k", text)
            pos = Deck(c.path("m.k")).nodes
            for face, layer in (("top", over), ("bottom", under)):
                if face not in faces:
                    continue
                rc, rc2, a, s, log, log2 = pull(face)
                want = n[0] * n[1] * (2 if tet else 1)
                if rc or rc2 or a != s or len(a) != want or within(a, layer, pos) != want or "[WARN]" in log + log2:
                    bad.append((n, tet, tilt, face, rc, rc2, a and len(a), want, "[WARN]" in log))
        c.check(tag, not bad, bad[:4])
    both = [False, True]
    for tag, kw in (("위 모서리를 둥글린", dict(top=0.8)), ("모따기한", dict(top=0.8, cut=True)), ("각진", {})):
        cells("F-11 ★%s 상자 — 벌어진 각 2 · 5 · 12 · 20 도, 육면체 · 사면체 모두 옆벽이 들지 않는다" % tag, [block(d, **kw) + (tet, 0.0, False) for d in (2, 5, 12, 20) for tet in both])

    def post(draft):                                        # 반지름 4 · 높이 3 인 기둥의 고리 격자(구멍 반지름 1) — 바깥 위아래를 0.8 로 둥글리고 위로 draft 도 좁아진다
        def at(i, j, k):
            r = ([1.0, 2.0, 3.2] + [3.2 + 0.8 * math.sin(math.pi / 8 * m) for m in (1, 2, 3, 4)])[j]
            z = 0.8 - math.sqrt(max(0.64 - max(r - 3.2, 0.0) ** 2, 0.0))
            z += (3 - 2 * z) * k / 4
            r, a = 1 + (r - 1) * (1 - z * math.tan(math.radians(draft)) / 3), 2 * math.pi * i / 36
            return r * math.cos(a), r * math.sin(a), z
        return (36, 6, 4), at
    cells("F-12 ★위아래를 다 둥글린 상자 · 7 도 기울인 상자 · 둥근 기둥", [block(d, 0.8, 0.8) + (tet, 0.0, False) for d in (2, 5) for tet in both] +
          [block(2, 0.8) + (tet, 7.0, False) for tet in both] + [post(3) + (tet, 0.0, True) for tet in both])

    def bent(i, j, k):                                      # 가운데 10 은 곧고 양끝이 80 도로 휘어 내려간 두께 0.5 의 판(안쪽 반지름 1.5 · 곧은 비탈 3)
        q, turn = (i - 12) * 0.5, math.radians(80)
        e = max(abs(q) - 1.5, 0.0) * 1.0
        a = min(e / 2.0, turn)
        x, z = min(abs(q), 1.5) + 2.0 * math.sin(a), 2.0 * math.cos(a) - 2.0
        x, z = x + max(e - 2.0 * turn, 0.0) * math.cos(a), z - max(e - 2.0 * turn, 0.0) * math.sin(a)
        d = 0.5 * (k - 1)
        return math.copysign(1, q) * (x + d * math.sin(a)), float(j), z + d * math.cos(a)

    def ball(i, j, k):                                      # 정육면체 격자의 껍질을 공의 껍질로
        p = [v / 4 - 1 for v in (i, j, k)]
        q, r = max(abs(v) for v in p), math.sqrt(sum(v * v for v in p))
        return tuple(3 * q * v / r for v in p) if r else (0.0, 0.0, 0.0)
    got = []
    for n, at in (((24, 3, 1), bent), ((8, 8, 8), ball)):
        for tet in both:
            text, over, under = solid(n, at, tet)
            c.put("m.k", text)
            pos = Deck(c.path("m.k")).nodes
            for face, s in (("top", 1), ("bottom", -1)):
                rc, rc2, a, b, log, log2 = pull(face)
                want = n[0] * n[1] * (2 if tet else 1)       # 공은 위로 든 면 — 위 한 장과 옆 넷의 위 반
                full = len(a) == want * 3 if at is ball else within(a, over if s > 0 else under, pos) == want
                got.append((rc, rc2, a == b, full, "[WARN]" in log + log2, len(a)))
    c.check("F-13 80 도로 휜 판의 겉은 모두 · 공은 위 반 · 아래 반 그대로 · [WARN] 없음", all(g[:5] == (0, 0, True, True, False) for g in got), got)

    cells("F-14 ★위아래를 둥글린 기둥 · 상자를 7 · 15 · 30 · 40 도 기울인 것", [q + (tet, t, r) for t in (7.0, 15.0, 30.0, 40.0) for q, r in ((post(0), True), (block(0, 0.8, 0.8), False)) for tet in both])
    roof = lambda i, j, k: (i - 3.0, 2.0 * j, (3 - abs(i - 3.0)) * math.tan(math.radians(30)) * (2 * k - 1) + 0.5 * k)
    cells("F-14 위아래가 다 30 도 지붕인 기둥 — 두 비탈이 모두 윗면 · 아랫면이다", [((6, 2, 1), roof, tet, 0.0, False) for tet in both])
    n, at = block(5, 0.8)
    c.put("m.k", solid(n, at)[0])
    rc, rc2, a, s, log, log2 = pull("mid")
    c.check("F-15 ★둥글린 상자의 mid_surface — 윗면만큼의 셸이고 단독과 같다", rc == rc2 == 0 and a == s and len(a) == n[0] * n[1], (rc, rc2, a and len(a), n[0] * n[1], log[-300:]))

    def drum(i, j, k):                                      # 공을 세로로 늘려 위아래를 자른 꼴 — 절점을 0.1 안에서 흔들어 메시를 고르지 않게 한다
        shake = lambda a, b: 0.1 * math.sin(12.9898 * i * a + 78.233 * j * b + 37.719 * k)
        x, y, z = ball(i, j, k)
        return x + shake(1, 1), y + shake(1, 2), max(-2.2, min(2.2, 1.6 * z + shake(2, 1)))
    c.put("m.k", solid((8, 8, 8), drum, True)[0])
    logs = [log for face in ("top", "bottom") for log in pull(face)[4:]]
    c.check("F-16 ★고르지 않은 메시의 잘린 공 — 한 띠에서 일부만 옆벽으로 보았으면 남은 면을 [WARN]", all(warned(log, "PID 1", "가리지 못해") for log in logs), logs[0][-300:])

    def arc(deg, mid, thick=1.0):                           # y 축 둘레로 휜 판 — 반지름 5 · 두께 thick(두 층), 안쪽 면이 위다. mid 면 호의 가운데가 z 축을 본다
        def at(i, j, k):
            a, r = math.radians(deg) * (i / 16 - (0.5 if mid else 0)), 5.0 - thick * k / 2
            return r * math.sin(a), float(j), 5.0 - r * math.cos(a)
        return (16, 4, 2), at
    cells("F-17 ★한쪽 끝을 눕힌 50 · 60 · 75 도 호 · 가운데를 맞춘 100 · 120 · 150 도 호 — 끝 벽이 들지 않는다", [arc(d, d >= 100) + (tet, 0.0, False) for d in (50, 60, 75, 100, 120, 150) for tet in both])
    cells("F-22 ★두꺼운 호의 끝 벽 — 두께 2 의 60 도 호 · 두께 3 의 120 도 호", [arc(60, False, 2.0) + (tet, 0.0, False) for tet in both] + [arc(120, True, 3.0) + (tet, 0.0, False) for tet in both])

    def wavy(waves, nx, long):                              # 높이 1.8 의 물결을 거칠게 나눈 두께 0.5 의 판 — 마루가 각지고 비탈이 직각에 가깝게 꺾인다
        def at(i, j, k):
            x, f = long * (i / nx - 0.5), 2 * math.pi * waves / long
            s, h = 1.8 * f * math.cos(f * x), 0.5 * (k - 0.5)
            q = math.sqrt(1 + s * s)
            return x - h * s / q, 1.5 * j, 1.8 * math.sin(f * x) + h / q
        return (nx, 4, 1), at
    bad = []
    for n, at in (wavy(2, 24, 6.0), wavy(1, 9, 8.0)):
        for tet in both:
            text, over, under = solid(n, at, tet)
            c.put("m.k", text)
            pos = Deck(c.path("m.k")).nodes
            for face, layer in (("top", over), ("bottom", under)):
                rc, rc2, a, s, _, _ = pull(face)
                if rc or rc2 or a != s or within(a, layer, pos) != n[0] * 4 * (2 if tet else 1):
                    bad.append((n, tet, face, rc, rc2, a and within(a, layer, pos)))
    c.check("F-17 거친 물결 둘 — 각진 마루 너머의 자락을 끝 벽으로 보지 않는다(겉 96 · 36 장 모두)", not bad, bad)

    def bowl(i, j, k):                                      # 반구 껍질(안쪽 반지름 3 · 두께 1)을 엎지 않은 그릇 — 테는 z = 0 에서 위를 본다
        x, y = (2 * (v / 8) - 1 for v in (i, j))
        q, r = max(abs(x), abs(y)), math.hypot(x, y)
        a, r = q * math.pi / 2, (x / r, y / r) if r else (0.0, 0.0)
        return tuple((4 - k / 2) * math.sin(a) * v for v in r) + (-(4 - k / 2) * math.cos(a),)
    got = []
    for tet in both:
        c.put("m.k", solid((8, 8, 2), bowl, tet)[0])
        m = 2 if tet else 1
        rc, rc2, a, s, log, log2 = pull("top")
        got.append((rc, rc2, a == s, len(a) - 64 * m == 32 * 2 * m, all(("장은 판의 끝 벽" if tet else "64 장은 판의 끝 벽") in t for t in (log, log2)), len(a), log[-200:]))
    c.check("F-18 그릇의 테(둘레 32 칸 · 두 층)는 윗면에 들고 그 수를 말한다", all(g[:2] == (0, 0) and all(g[2:5]) for g in got), got)
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../examples/bendtwist/bendtwist_bent.k"), encoding="utf-8") as f:
        c.put("m.k", f.read())
    got = []
    for face in ("all", "top"):
        rc, log = c.run("extract-surface", "m.k", "s.k", "--face", face, "--thickness", "0.1", "--output-pid", "9")
        got.append({tuple(sorted(ns)): ns for _, pid, ns in Deck(c.path("s.k")).elems.values()} if rc == 0 else {})

    def up(ns):                                             # 바깥 법선의 z(all 은 솔리드 밖을 보게 감는다)
        p, q, r, s = (where[n] for n in ns)
        u, v = [r[a] - p[a] for a in range(3)], [s[a] - q[a] for a in range(3)]
        w = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        return w[2] / math.hypot(*w)
    where = Deck(c.path("m.k")).nodes
    want = {k for k, ns in got[0].items() if up(ns) > math.cos(math.radians(44))}
    c.check("F-18 비틀며 굽힌 네모 막대 — z 축에서 44 도 안을 보는 면이 모두 윗면에 있다", len(got[0]) == 250 and len(want) > 40 and want <= set(got[1]), (len(got[0]), len(want), len(want - set(got[1])), len(got[1])))

    def path(start, parts):                                 # 단면의 줄 — parts 의 (조각 수, 길이, 꺾는 각). 꺾으면 길이는 반지름이다. (x, z, 그 자리의 기울기)
        x, z, a = 0.0, 0.0, math.radians(start)
        out = [(x, z, a)]
        for n, size, turn in parts:
            d = math.radians(turn) / n
            for _ in range(n):
                step = size / n if not turn else 2 * size * math.sin(abs(d) / 2)
                x, z, a = x + step * math.cos(a + d / 2), z + step * math.sin(a + d / 2), a + d
                out.append((x, z, a))
        return out

    def hill(slope, side, r, n):                            # 비탈 slope 도 · 길이 side, 모서리를 반지름 r 로 n 조각 둥글린 사다리꼴 기둥 — 가운데 줄에서 바깥 줄로 한 층
        C = path(slope, [(3, side, 0), (n, r, -slope), (4, 4.0, 0), (n, r, -slope), (3, side, 0)])
        foot = lambda i: C[-1][0] * (0.15 + 0.7 * i / (len(C) - 1))
        return (len(C) - 1, 4, 1), lambda i, j, k: (foot(i) + (C[i][0] - foot(i)) * k, 1.5 * j, C[i][1] * k)

    def brace(turn, leg):                                   # 가운데 2 는 곧고 양 끝이 반지름 1.5 로 turn 도 꺾여 길이 leg 의 다리로 내려가는 두께 1 의 판
        C = path(turn, [(2, leg, 0), (4, 1.5, -turn), (6, 2.0, 0), (4, 1.5, -turn), (2, leg, 0)])
        return (len(C) - 1, 4, 1), lambda i, j, k: (C[i][0] - (k - 0.5) * math.sin(C[i][2]), float(j), C[i][1] + (k - 0.5) * math.cos(C[i][2]))

    def dome(i, j, k):                                      # 코사인 돔(반지름 5 · 높이 3.5)을 네 줄로 — 아래가 평평하고 가운데 축에 반지름 0.15 의 구멍
        a, r, z = -math.pi * i / 12, max(0.25, 1.25 * j), 3.5 * math.cos(math.pi / 8 * j)
        r, z = 0.15 + (r - 0.15) * k, 3.5 * (1 - j / 4) * (1 - k) + z * k
        return r * math.cos(a), r * math.sin(a), z

    def keeps(tag, kinds, faces):
        bad = []
        for n, at, tet, ring in kinds:
            text, over, under = solid(n, at, tet, 0.0, ring)
            c.put("m.k", text)
            pos = Deck(c.path("m.k")).nodes
            for face, layer in (("top", over), ("bottom", under)):
                if face in faces:
                    rc, rc2, a, s, _, _ = pull(face)
                    want = n[0] * n[1] * (2 if tet else 1)
                    if rc or rc2 or a != s or within(a, layer, pos) != want:
                        bad.append((n, tet, face, rc, rc2, a and within(a, layer, pos), want))
        c.check(tag, not bad, bad[:4])
    keeps("F-19 비탈 45 · 48 도의 둥글린 사다리꼴 — 비탈까지 모두 윗면이다", [hill(*q) + (tet, False) for q in ((45, 2, 1, 3), (45, 8, 1, 4), (48, 4, 0.5, 2)) for tet in both], ("top",))
    keeps("F-19 75 · 80 · 85 도로 꺾인 짧은 다리의 판 — 겉은 모두 윗면 · 아랫면이다", [brace(q, g) + (tet, False) for q in (75, 80, 85) for g in (0.4, 0.8) for tet in both], ("top", "bottom"))
    keeps("F-21 ★60 · 75 · 88 도로 꺾은 ㄷ 꼴의 좁은 판 — 다리까지 모두 윗면 · 아랫면이다", [brace(q, g) + (tet, False) for q in (60, 75, 88) for g in (1.5, 3.0) for tet in both], ("top", "bottom"))

    def lip(turn, leg, around=0):                           # 길이 3 의 두께 1 판에서 한쪽 끝만 반지름 1 로 꺾는다. around 면 축 둘레로 한 바퀴 돌린 컵이고 안쪽이 윗면이다
        C = path(0, [(3, 3.0, 0), (4, 1.0, turn), (3, leg, 0)])
        flat = lambda i, k: (C[i][0] - (k - 0.5) * math.sin(C[i][2]), C[i][1] + (k - 0.5) * math.cos(C[i][2]))
        spin = lambda i, j, k: ((1 + flat(j, k)[0]) * math.cos(math.pi * i / 12), (1 + flat(j, k)[0]) * math.sin(math.pi * i / 12), flat(j, k)[1])
        return ((24, len(C) - 1, 1), spin) if around else ((len(C) - 1, 4, 1), lambda i, j, k: (flat(i, k)[0], float(j), flat(i, k)[1]))
    keeps("F-21 ★한쪽만 꺾은 ㄱ 꼴 — 60 · 75 · 85 도, 위로 · 아래로", [lip(q * way, 2.0) + (tet, False) for q in (60, 75, 85) for way in (1, -1) for tet in both], ("top", "bottom"))
    keeps("F-21 ★벽이 80 · 85 도로 선 컵 — 안쪽은 윗면, 바깥은 아랫면이다", [lip(q, 1.0, 1) + (tet, True) for q in (80, 85) for tet in both], ("top", "bottom"))
    keeps("F-19 바닥이 평평한 거친 돔 — 맨 아래 고리도 윗면이다", [((24, 4, 1), dome, tet, True) for tet in both], ("top",))

    def tablet(draft, high, parts):                         # 반지름 6 의 원판(가운데 구멍 1) — 바깥 벽은 높이 high 로 draft 도 기울고, 위 모서리는 그 벽에 접하는 반지름 1 의 호 parts 조각이다
        rim = [(6 + x, z) for x, z, _ in path(90 + draft, [(1, high, 0), (parts, 1.0, 90 - draft)])][::-1]
        over, under = [(1.0 + v, rim[0][1]) for v in (0, 1, 2)] + rim[:-1], [(1.0 + v, 0.0) for v in (0, 1, 2)] + [(x, 0.0) for x, _ in rim[:-2]] + [(6.0, 0.0)]
        return (24, len(over) - 1, 1), lambda i, j, k: ((under, over)[k][j][0] * math.cos(math.pi * i / 12), (under, over)[k][j][0] * math.sin(math.pi * i / 12), (under, over)[k][j][1])
    got = []
    for draft, high, parts in ((3, 0.2, 4), (6, 0.3, 4), (6, 0.1, 6), (0, 0.2, 4)):
        for tet in both:
            n, at = tablet(draft, high, parts)
            text, over, _ = solid(n, at, tet, 0.0, True)
            c.put("m.k", text)
            rc, rc2, a, s, log, log2 = pull("top")
            want = n[0] * n[1] * (2 if tet else 1)
            got.append((draft, tet, rc, rc2, a == s, a and within(a, over, Deck(c.path("m.k")).nodes) == want, *(warned(q, "PID 1", "가리지 못해") for q in (log, log2)), a and len(a) - want))
    c.check("F-23 ★반지름 1 의 둥글림 아래 높이 0.1 ~ 0.3 의 벌어진 벽 — 윗면은 다 들고 [WARN] 이 있다. 벽이 곧으면 옆면이고 말이 없다",
            all(g[2:6] == (0, 0, True, True) and g[6:8] == ((True, True) if g[0] else (False, False)) and (g[0] or g[8] == 0) for g in got), got)
    quiet = []
    for (n, at), tet, ring in [((24, 4, 1), tet, True) and (((24, 4, 1), dome), tet, True) for tet in both] + [(brace(q, 0.8), tet, False) for q in (75, 85) for tet in both] + [(lip(85, 1.0, 1), False, True)]:
        c.put("m.k", solid(n, at, tet, 0.0, ring)[0])
        quiet += [(n, tet, face) for face in ("top", "bottom") for g in [pull(face)] if "가리지 못해" in g[4] + g[5]]
    c.check("F-23 벽이 없는 돔 · 꺾은 판 · 컵에는 그 [WARN] 이 없다", not quiet, quiet)

    bad = []
    for tilt, counts in ((50.0, ((174, 150), (371, 347))), (60.0, ((180, 180), (278, 337))), (70.0, ((175, 161), (282, 323)))):
        for tet in both:
            c.put("m.k", solid(*block(0, 0.4, 0.4), tet, tilt)[0])
            for face, want in zip(("top", "bottom"), counts[tet]):
                rc, rc2, a, s, log, log2 = pull(face)
                if rc or rc2 or a != s or len(a) != want or not warned(log, "PID 1", "45°", "기운 판인지") or not warned(log2, "PID 1", "45°", "기운 판인지"):
                    bad.append((tilt, tet, face, rc, rc2, a and len(a), log[-250:]))
    c.check("F-24 ★모서리를 둥글린 판을 50 · 60 · 70 도 기울인 것 — 면은 그대로 두고 가리지 못한다고 [WARN] 으로 말한다", not bad, bad[:3])

    def feet(draft):                                        # 20 x 8 x 1 의 판 양 끝에 폭 3 · 높이 2 의 발 — 바깥 벽은 5 도, 안쪽 벽은 draft 도 벌어지고 바깥 위 모서리는 0.4 로 둥글다
        X = [2.33 * k for k in range(3)] + [7.0, 8.3, 9.6] + [9.6 + 0.4 * math.sin(math.pi / 8 * k) for k in (1, 2, 3, 4)]
        X = [-v for v in X[:0:-1]] + X

        def at(i, j, k):
            x = abs(X[i])
            z = k if k < 3 else 3 - (0.4 - math.sqrt(max(0.16 - max(x - 9.6, 0.0) ** 2, 0.0)))
            lean = max(x - 7.0, 0.0) / 3 * z * math.tan(math.radians(5)) - ((2 - z) * math.tan(math.radians(draft)) if x == 7.0 and k < 2 else 0.0)
            return math.copysign(x - lean, X[i]), 2.0 * j, float(z)
        return (len(X) - 1, 4, 3), at, lambda i, k: k < 2 and max(abs(X[i]), abs(X[i + 1])) < 7.1
    bad = []
    for draft in (2, 18, 25):
        for tet in both:
            n, at, skip = feet(draft)
            text, over, under = solid(n, at, tet, skip=skip)
            c.put("m.k", text)
            pos = Deck(c.path("m.k")).nodes
            rc, rc2, a, s, log, log2 = pull("top")
            want = n[0] * n[1] * (2 if tet else 1)
            if rc or rc2 or a != s or len(a) != want or within(a, over, pos) != want or "[WARN]" in log + log2:
                bad.append((draft, tet, rc, rc2, a and len(a), want, "[WARN]" in log))
    c.check("F-25 ★양 끝에 발이 달린 판 — 안쪽 벽이 18 · 25 도 벌어져도 발의 바깥 벽이 윗면에 들지 않는다", not bad, bad)
    cells("F-26 ★옆벽이 20 도 벌어지고 위 모서리를 둥글린 · 각진 상자를 기울인 것", [block(20, top) + (tet, t, False) for top in (0.8, 0.4, 0.0) for t in (15.0, 20.0, 25.0) for tet in both])

    # 게시한 판이 맞던 꼴을 두꺼운 휜 판 · 발 · 기운 상자의 고침이 말없이 틀리게 한 것(검토 2026-12-28)
    cells("F-28 구배 14 도의 좁은 각뿔대를 기울인 것 — 비스듬히 자른 조각을 다리의 끝으로 보지 않는다", [bar(14, 3, 28, 4, 0.1) + (False, t, False) for t in (17.0, 21.0, 25.0)])
    cells("F-28 모서리를 크게 딴 상자를 기울인 것 — 모따기의 모퉁이 조각을 발바닥으로 보지 않는다", [bar(0, 14, 24, 8, 2) + (True, t, False) for t in (13.0, 17.0, 21.0, 25.0)])
    cells("F-28 모따기가 윗면보다 넓은 토막을 기울인 것 — 모따기를 윗면으로 보아 세우지 않는다", [bar(0, *q) + (False, t, False) for q in ((7, 16, 8, 3.2), (5.5, 12, 6, 2.4)) for t in (13.0, 17.0)])
    cells("F-28 위아래를 두 조각으로 둥글린 구배 4 도 상자를 기울인 것 — 세워 놓은 답에 옆벽이 남으면 세우지 않는다", [block(4, 0.4, 0.8, parts=2) + (False, t, False) for t in (21.0, 25.0, 29.0)], ("top",))

    def fold(start, parts, t=0.5, wide=10.0):               # 두께 t · 폭 wide 의 판을 parts 대로 꺾은 것
        C = path(start, parts)
        return (len(C) - 1, 3, 1), lambda i, j, k: (C[i][0] - (k - 0.5) * t * math.sin(C[i][2]), wide * j / 3, C[i][1] + (k - 0.5) * t * math.cos(C[i][2]))
    trap = lambda leg, tilt: fold(leg + tilt, [(4, 10, 0), (3, 1.5, -leg), (4, 4, 0), (3, 1.5, -leg), (4, 10, 0)])
    zed = fold(41, [(2, 10, 0), (2, 1.5, -90), (2, 10, 0), (2, 1.5, 90), (2, 10, 0)], 0.2, 4.0)
    hat = lambda tilt: fold(tilt, [(2, 3, 0), (3, 1, 75), (2, 3, 0), (3, 1, -75), (4, 4, 0), (3, 1, -75), (2, 3, 0), (3, 1, 75), (2, 3, 0)], 0.5, 8.0)
    channel = lambda tilt: fold(70 + tilt, [(2, 3, 0), (3, 1.5, -70), (4, 6, 0), (3, 1.5, -70), (2, 3, 0)], 0.5, 8.0)
    for tag, shapes in (("45 도 다리 둘을 2 · 5 · 10 도 기울인 것", [trap(45, t) for t in (2, 5, 10)]), ("43 도 다리 둘", [trap(43, 0)]),
                        ("90 도 ㄱ 꼴을 30 · 40 도 기울인 것", [fold(t, [(4, 10, 0), (3, 1.5, -90), (3, 6, 0)]) for t in (30, 40)]), ("90 도씩 되꺾은 Z 꼴", [zed]),
                        ("75 도 해트 · 70 도 채널을 2 · 5 도 기울인 것", [f(t) for f in (hat, channel) for t in (2, 5)])):
        cells("F-27 %s — 다리까지 모두 윗면 · 아랫면이고 [WARN] 이 없다" % tag, [q + (tet, 0.0, False) for q in shapes for tet in both])
    c.put("m.k", solid(*trap(43, 0))[0])
    c.check("F-27 43 도 다리의 끝을 「z 축에서 15° 안」 인 끝 벽이라 하지 않는다", not any("끝 벽" in t for face in ("top", "bottom") for t in pull(face)[4:]))
    got = []                                                # 한쪽이 낮은 턱 상자 — 옆벽이 위로 5 도 좁아지고 턱의 벽도 그렇다
    tread = lambda i, j, k: ((2.0 * i - 7) * (1 - k * math.tan(math.radians(5)) / 7), (2.0 * j - 7) * (1 - k * math.tan(math.radians(5)) / 7), float(k))
    for tet in both:
        c.put("m.k", solid((7, 7, 3), tread, tet, 20.0, skip=lambda i, k: k >= 2 and i >= 5)[0])
        got += [(face, rc, rc2, len(a), a == s, "[WARN]" in log + log2) for face in ("top", "bottom") for rc, rc2, a, s, log, log2 in [pull(face)]]
    c.check("F-27 턱이 있는 상자를 20 도 기울인 것 — 위로 49 · 아래로 49 장이고 턱의 벽은 들지 않는다", [g[1:] for g in got] == [(0, 0, 49 * q, True, False) for q in (1, 1, 2, 2)], got)
    step1 = 0.2 * math.tan(math.radians(22))
    step2 = step1 + 0.4 * math.tan(math.radians(47))
    inset, high = (step2, step1, 0.0, 0.0, 0.0, step1, step2), (0.0, 0.4, 0.6, 2.1, 3.6, 3.8, 4.2)
    got = []
    for tet in both:
        c.put("m.k", solid((10, 6, 6), lambda i, j, k: ((i / 5 - 1) * (10 - inset[k]), (j / 3 - 1) * (6 - inset[k]), high[k]), tet)[0])
        got += [(tet, face, want * (2 if tet else 1), rc, rc2, a == s, a and len(a)) for face, want in (("top", 60 + 2 * 32), ("bottom", 60 + 2 * 32)) for rc, rc2, a, s, _, _ in [pull(face)]]
    c.check("F-19 넓은 벽에 얹힌 위아래 두 단 모따기(22 · 47 도)는 윗면 · 아랫면이다 — 쪽마다 두 줄 32 장씩", all(g[3:5] == (0, 0) and g[5] and g[6] == g[2] for g in got), got)

    g, f = (1 + math.sqrt(5)) / 2, math.radians(25)         # 정이십면체를 한 번 나눈 공(80 장) — y 축으로 25 도 돌린다
    ball = [(-1, g, 0), (1, g, 0), (-1, -g, 0), (1, -g, 0), (0, -1, g), (0, 1, g), (0, -1, -g), (0, 1, -g), (g, 0, -1), (g, 0, 1), (-g, 0, -1), (-g, 0, 1)]
    mid, tris = {}, []

    def half(i, j):
        if (min(i, j), max(i, j)) not in mid:
            mid[min(i, j), max(i, j)] = len(ball)
            ball.append(tuple(p + q for p, q in zip(ball[i], ball[j])))
        return mid[min(i, j), max(i, j)]
    for i, j, k in [t for t in itertools.combinations(range(12), 3) if all(abs(math.dist(ball[p], ball[q]) - 2) < 1e-9 for p, q in itertools.combinations(t, 2))]:
        x, y, z = half(i, j), half(j, k), half(k, i)
        tris += [(i, x, z), (j, y, x), (k, z, y), (x, y, z)]
    pts = [(1, (0.0, 0.0, 0.0))]
    for n, p in enumerate(ball):
        x, y, z = (4 * v / math.hypot(*p) for v in p)
        pts.append((n + 2, tuple(round(v, 4) for v in (x * math.cos(f) + z * math.sin(f), y, -x * math.sin(f) + z * math.cos(f)))))
    c.put("m.k", deck(["*PART", "p", ("c", 1, 1, 1), "*SECTION_SOLID", ("c", 1, 10)] + STEEL + ["*ELEMENT_SOLID"] + [r for n, t in enumerate(tris) for r in rows(n + 1, 1, [1] + [v + 2 for v in t] + [t[2] + 2] * 4)], pts))
    got = [(face, rc, rc2, a == s, a and len(a), "윗면 40 · 아랫면 40 · 옆면 0" in log2) for face in ("top", "bottom") for rc, rc2, a, s, _, log2 in [pull(face)]]
    c.check("F-19 사면체로 채운 공(80 장)은 위 40 장 · 아래 40 장이다 — 낱장이 벽으로 빠지지 않는다", len(tris) == 80 and all(g[1:] == (0, 0, True, 40, True) for g in got), (len(tris), got))

    c.put("det.k", solid((12, 6, 2), lambda i, j, k: (20.0 * i / 12, 2.0 * j, k / 2))[0])
    bad = []
    for kw in (dict(draft=2, top=0.8), dict(draft=0, top=0.8), dict(draft=2, top=0.3), dict(draft=2, top=0.8, cut=True)):
        n, at = block(**kw)
        row = lambda ps: sum(math.dist(p, q) for p, q in zip(ps, ps[1:]))
        want = (row([at(i, n[1] // 2, 4) for i in range(n[0] + 1)]) / 20 - 1, row([at(n[0] // 2, j, 4) for j in range(n[1] + 1)]) / 12 - 1)
        c.put("ref.k", solid(n, at)[0])
        c.put("m.k", solid(n, at)[0])
        rc, log, d = c.op("m.k", step("replace", 1, detail_flat="det.k", simple_bent="ref.k", prestress="false"))
        said = re.search(r"정합이 디테일을 늘렸습니다: ([+-][\d.]+)% / ([+-][\d.]+)%", log)
        left = re.search(r"절점 273 개 가운데 (\d+) 개가 펼친 셸 밖", log)
        if rc or not said or any(abs(float(s) - 100 * w) > 1.5 for s, w in zip(said.groups(), want)) or not left or int(left[1]) > 12:
            bad.append((kw, rc, [round(100 * w, 2) for w in want], said and said.groups(), left and left[1]))
    c.check("F-20 ★둥글린 상자 셋 · 모따기한 상자의 simple_bent — 늘린 양이 펴진 길이와 같고 옮기지 못한 절점은 모퉁이뿐", not bad, bad)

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
