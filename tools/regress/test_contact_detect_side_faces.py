#!/usr/bin/env python3
# contact detect 가 맞닿은 면만 고르고 옆면을 접촉에 넣지 않는지 손 셈과 견주는 회귀 시험
"""**맞닿은 면 옆의 옆면** (2026-12-26 · refs-1).

왜 이 시험이 있나.

  크기가 같은 블록 둘을 맞대면 두 블록의 옆면이 모서리를 나누며 나란히 선다. detect 는 두 면의 법선이 나란하고 가까우면 접촉으로 보았고, 옆면끼리는 같은 쪽을 보며
  거리가 0 이라 접촉 세트에 들었다(정육면체 둘이면 한쪽 한 면이 아니라 다섯 면). 큰 요소에서는 허용보다 멀리 떨어진 블록 사이에도 접촉이 생겼다.

무엇을 보나(★ 는 옛 바이너리에서 빨갛다) — 기대값은 덱의 자리에서 손으로 센 것이다. 단독과 assemble 을 늘 같이 잰다.
  D-1 ★맞댄 면만 고른다 — 정육면체 · 3x3x2 블록 · 틈 · 엇갈린 메시 · 옆으로 나란한 블록 · 사면체 · 5 도 · 40 도 기운 맞댐
  D-2 ★허용보다 멀리 떨어진 블록 사이에는 접촉을 만들지 않는다
  D-3 있어야 할 면을 잃지 않는다 — 큰 판 위의 작은 블록 · 어긋나게 놓은 블록 · 절점 차례가 뒤집힌 블록 · 셸을 얹은 블록 · 겹친 셸
  D-5 ★한쪽에 묶은 파트 가운데 열린 셸이 있어도 닫힌 블록의 옆면은 뺀다
  D-6 ★법선이 안쪽을 보는 닫힌 셸도 옆면을 뺀다 — 한쪽만 · 둘 다 · 한 장만 뒤집은 상자(2026-12-28)
  D-7 ★다른 파트의 요소가 커도 고르는 면이 같고, 허용보다 멀리 떨어진 면은 들지 않는다 — 단독은 덱 전체의 평균 칸, assemble 은 두 파트의 평균 칸으로 찾아 답이 달랐다
  D-8 ★꼭짓점이 모두 허용보다 멀어도 서로의 한가운데를 지나가는 면은 닿은 것이다
  D-9 ★솔리드와 거기 입힌 셸(절점을 나눈다)을 한쪽에 묶어도 입힌 자리의 면이 남는다. 솔리드 둘이 나눠 가진 면은 안쪽이라 빠진다
  D-10 휜 두 층의 틈이 허용 언저리(0.08 ~ 0.115)면 허용을 조금 넘은 조각도 남는다 — 조각마다 틈을 따로 재던 판은 감긴 층의 세그먼트 세트에 구멍을 냈다(2026-12-28 · 게시하지 않은 판만 빨갛다).
       떨어진 층(틈 0.2)에는 접촉이 없다
  D-11 부품이 많은 덱에서도 scope: all 의 시간은 파트 하나와 나머지를 묶어 묻는 것과 같은 자리수다 — 닿은 쌍마다 큰 파트의 칸을 다시 지어 스무 배 걸렸다(2026-12-28 · 게시하지 않은 판만 빨갛다)
  D-12 ★틈이 허용과 꼭 같은 면은 닿은 것이다 — 2.1 - 2.0 이 0.1 보다 조금 크게 나와 접촉이 말없이 빠졌다. 돌린 덱 · 원점에서 먼 덱 · 허용 0 도 같다
  D-4 끝끼리 맞댄 셸과 솔리드 옆면을 잇는 셸은 전과 같다(셸은 두께가 없는 면이라 끝의 이음을 가를 근거가 없다)

usage: test_contact_detect_side_faces.py <KooRemapper 바이너리>
"""
import math
import os
import sys
import time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from contact_decks import Runs, contacts  # noqa: E402

HEX = ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))   # 바깥을 보는 감김
TETS = ((0, 1, 2, 6), (0, 2, 3, 6), (0, 3, 7, 6), (0, 7, 4, 6), (0, 4, 5, 6), (0, 5, 1, 6))


class Deck:
    """상자 격자를 이어 붙인 덱 — 파트마다 솔리드(육면체 · 사면체)나 셸 하나"""

    def __init__(self):
        self.xyz, self.solid, self.shell = [], [], []

    def grid(self, pid, n, lo, hi, kind="hex", move=lambda p: p):
        b, (ni, nj, nk) = len(self.xyz) + 1, n
        at = lambda i, j, k: b + i + (ni + 1) * (j + (nj + 1) * k)
        self.xyz += [move(tuple(a + (c - a) * t for a, c, t in zip(lo, hi, (i / ni, j / nj, k / max(nk, 1))))) for k in range(nk + 1) for j in range(nj + 1) for i in range(ni + 1)]
        for k in range(max(nk, 1)):
            for j in range(nj):
                for i in range(ni):
                    q = [at(i, j, k), at(i + 1, j, k), at(i + 1, j + 1, k), at(i, j + 1, k)]
                    if not nk:
                        self.shell.append((pid, q))
                        continue
                    c = q + [x + (ni + 1) * (nj + 1) for x in q]
                    self.solid += [(pid, [c[t] for t in tet] + [c[tet[3]]] * 4) for tet in TETS] if kind == "tet" else [(pid, c[4:] + c[:4] if kind == "inverted" else c)]
        return self

    def shell_box(self, pid, n, lo, hi, flip=lambda face: False):
        """닫힌 셸 상자 — 솔리드 격자의 겉면에 셸을 입히고 솔리드를 걷는다. 감김은 바깥을 보고, flip(면 번호) 이 참인 면은 뒤집는다"""
        first = len(self.solid)
        self.grid(pid, n, lo, hi)
        count = {}
        for _, c in self.solid[first:]:
            for f in HEX:
                count.setdefault(frozenset(c[k] for k in f), []).append([c[k] for k in f])
        del self.solid[first:]
        skin = [q for v in count.values() if len(v) == 1 for q in v]
        self.shell += [(pid, q[::-1] if flip(i) else q) for i, q in enumerate(skin)]
        return self

    def coat(self, pid, onto, z):
        """파트 onto 의 솔리드에서 z 높이에 놓인 면에 절점을 나누는 셸을 입힌다"""
        self.shell += [(pid, [c[k] for k in f]) for p, c in self.solid if p == onto for f in HEX if all(abs(self.xyz[c[k] - 1][2] - z) < 1e-9 for k in f)]
        return self

    def text(self):
        card = lambda w, *v: "".join("%*s" % (w, x) for x in v)
        L, shells = ["*KEYWORD"], {p for p, _ in self.shell}
        for p in sorted({p for p, _ in self.solid + self.shell}):
            L += ["*PART", "P%d" % p, card(10, p, p, 1)]
            L += ["*SECTION_SHELL", card(10, p, 2), card(10, 0.1, 0.1, 0.1, 0.1)] if p in shells else ["*SECTION_SOLID", card(10, p, 1)]
        L += ["*MAT_ELASTIC", card(10, 1, "7.8E-9", "2.0E5", "0.3"), "*NODE"] + ["%8d%16.9g%16.9g%16.9g" % ((i + 1,) + p) for i, p in enumerate(self.xyz)]
        for kw, rows, first in (("*ELEMENT_SOLID", self.solid, 1), ("*ELEMENT_SHELL", self.shell, 1 + len(self.solid))):
            L += ([kw] if rows else []) + [card(8, first + i, p, *n) for i, (p, n) in enumerate(rows)]
        return "\n".join(L + ["*END", ""])


def lean(deg, z0):
    """(0, z0) 을 지나는 y 축 둘레로 기울인다 — 맞댄 모서리 x = 0 에서 벌어진다"""
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return lambda p: (c * p[0] - s * (p[2] - z0), p[1], z0 + s * p[0] + c * (p[2] - z0))


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    r = Runs(sys.argv[1], "csf")

    def sides(d, tol=0.1):
        """단독 · assemble 의 접촉 두 쪽의 면(절점 묶음) — 두 길이 다르면 그 말을 돌려준다"""
        res = [r.run([["action: detect", "scope: all", "auto_create: true", "contact_type: auto", "tolerance: %g" % tol]], asm=a, body=d.text()) for a in (False, True)]
        got = [None if rc else [s for _, two in contacts(text) for s in two] for rc, text, _ in res]
        return got[0] if got[0] == got[1] and got[0] is not None else "단독 %s · assemble %s" % tuple("rc %d" % x[0] if g is None else str([len(s) for s in g]) for x, g in zip(res, got))

    def on(d, faces, axis, value):
        """면의 절점이 모두 그 평면(축 · 값) 위에 있는가"""
        return all(abs(d.xyz[n - 1][axis] - value) < 1e-9 for f in faces for n in f)

    lower = lambda *n, **k: Deck().grid(1, n, (0, 0, 0), (3, 3, 2), **k)
    # (이름, 덱, 허용, 면 수, 두 쪽이 놓인 평면(축, 값) — None 이면 수만 본다)
    for name, d, tol, want, plane in (
            ("정육면체 둘은 한 면씩이다", Deck().grid(1, (1, 1, 1), (0, 0, 0), (1, 1, 1)).grid(2, (1, 1, 1), (0, 0, 1), (1, 1, 2)), 0.1, (1, 1), (2, 1, 1)),
            ("3x3x2 블록 둘은 아홉 면씩이다", lower(3, 3, 2).grid(2, (3, 3, 2), (0, 0, 2), (3, 3, 4)), 0.1, (9, 9), (2, 2, 2)),
            ("틈이 0.08 이어도 같다", lower(3, 3, 2).grid(2, (3, 3, 2), (0, 0, 2.08), (3, 3, 4)), 0.1, (9, 9), (2, 2, 2.08)),
            ("3x3 과 7x5 의 엇갈린 메시는 9 면과 35 면이다", lower(3, 3, 2).grid(2, (7, 5, 2), (0, 0, 2), (3, 3, 4)), 0.1, (9, 35), (2, 2, 2)),
            ("옆으로 나란한 블록은 맞댄 x = 3 면(3 x 2)이다", lower(3, 3, 2).grid(2, (3, 3, 2), (3, 0, 0), (6, 3, 2)), 0.1, (6, 6), (0, 3, 3)),
            ("사면체 블록은 삼각 면 18 개씩이다", lower(3, 3, 2, kind="tet").grid(2, (3, 3, 2), (0, 0, 2), (3, 3, 4), kind="tet"), 0.1, (18, 18), (2, 2, 2)),
            # 요소 한 줄마다 tan 5도 x 1 = 0.087 씩 벌어진다 — 벌어짐이 0.1 을 넘기 전에 시작하는 줄은 x = 0 과 x = 1 의 둘이다
            ("5 도 기운 맞댐은 벌어짐이 허용 안인 두 줄이다", lower(3, 3, 2).grid(2, (3, 3, 2), (0, 0, 2), (3, 3, 4), move=lean(5, 2)), 0.1, (6, 6), None),
            ("40 도 기운 맞댐은 맞댄 모서리의 한 줄이다", lower(3, 3, 2).grid(2, (3, 3, 2), (0, 0, 2), (3, 3, 4), move=lean(40, 2)), 0.1, (3, 3), None)):
        g = sides(d, tol)
        ok = isinstance(g, list) and tuple(len(s) for s in g) == want and (plane is None or (on(d, g[0], plane[0], plane[1]) and on(d, g[1], plane[0], plane[2])))
        r.check("D-1 ★" + name, ok, g if isinstance(g, str) else [len(s) for s in g])

    # 길쭉한 요소 — 나란한 옆면(z = 0 · z = 1)의 평면 거리는 0 이라 예전엔 0.6 떨어진 두 블록에 접촉을 만들었다
    far = Deck().grid(1, (1, 1, 1), (0, 0, 0), (1, 10, 1)).grid(2, (1, 1, 1), (1.6, 0, 0), (2.6, 10, 1))
    r.check("D-2 ★0.6 떨어진 블록 둘은 허용 0.1 에서 접촉이 없다", sides(far) == [], sides(far))

    under = lambda d, pid, faces: all(any(set(f) <= set(n) for p, n in d.solid + d.shell if p == pid) for f in faces)
    d = Deck().grid(1, (8, 8, 1), (0, 0, 0), (8, 8, 1)).grid(2, (2, 2, 2), (3, 3, 1), (5, 5, 3))
    g = sides(d)
    foot = {f for f in (g[0] if isinstance(g, list) and g else ()) if all(3 <= d.xyz[n - 1][0] <= 5 and 3 <= d.xyz[n - 1][1] <= 5 for n in f)}
    r.check("D-3 큰 판 위의 작은 블록 — 블록 밑의 네 면과 블록의 바닥 네 면이 다 있다", len(foot) == 4 and len(g[1]) == 4 and on(d, g[0], 2, 1) and on(d, g[1], 2, 1), g)
    d = lower(3, 3, 2).grid(2, (4, 4, 2), (0.37, 0.61, 2), (3.37, 3.61, 4))
    g = sides(d)
    r.check("D-3 어긋나게 놓은 블록 — 아래 9 면과 위 16 면", isinstance(g, list) and [len(s) for s in g] == [9, 16] and on(d, g[0], 2, 2) and on(d, g[1], 2, 2), g)
    d = lower(3, 3, 2).grid(2, (4, 4, 2), (0, 0, 2), (3, 3, 4), kind="inverted")
    g = sides(d)
    r.check("D-3 절점 차례가 뒤집힌 블록이어도 맞댄 면은 다 있다", isinstance(g, list) and len(g) == 2 and sum(on(d, [f], 2, 2) for f in g[0]) == 9 and sum(on(d, [f], 2, 2) for f in g[1]) == 16, g)
    for name, base, n in (("솔리드 위", lower(3, 3, 2), 9), ("셸 위", Deck().grid(1, (3, 3, 0), (0, 0, 2), (3, 3, 2)), 9)):
        d = base.grid(2, (4, 4, 0), (0, 0, 2.05), (3, 3, 2.05))
        g = sides(d)
        r.check("D-3 %s 0.05 에 얹은 셸 — 9 면과 16 면(두 셸의 법선은 같은 쪽이다)" % name, isinstance(g, list) and [len(s) for s in g] == [n, 16] and on(d, g[0], 2, 2), g)
    d = Deck().grid(1, (3, 3, 0), (0, 0, 0), (3, 3, 0)).grid(2, (3, 3, 0), (3, 0, 0), (6, 3, 0))
    g = sides(d)
    r.check("D-4 끝끼리 맞댄 셸 둘 — 이음의 세 면씩(전과 같다)", isinstance(g, list) and [len(s) for s in g] == [3, 3] and under(d, 1, g[0]), g)
    d = lower(3, 3, 1).grid(2, (3, 3, 0), (3, 0, 2), (6, 3, 2))
    g = sides(d)
    r.check("D-4 솔리드 윗면을 옆으로 잇는 셸 — 이음의 세 면씩(전과 같다)", isinstance(g, list) and [len(s) for s in g] == [3, 3], g)
    # D-5 — 한쪽에 여러 파트를 묶어도 닫힘은 이어진 면끼리 본다. 떨어진 셸 한 장이 끼면 그쪽 전체를 열린 면으로 보아 옆면이 남았다(2026-12-26)
    act = lambda pids, tol=0.1: [["action: detect", "auto_create: true", "contact_type: auto", "tolerance: %g" % tol, "slave: {pids: [%s]}" % ", ".join(map(str, pids)), "master: {pid: 2}"]]
    d = lower(3, 3, 2).grid(2, (3, 3, 2), (0, 0, 2), (3, 3, 4)).grid(3, (1, 1, 0), (20, 0, 0), (21, 1, 0))
    for pids in ((1,), (1, 3)):
        got = [None if rc else [s for _, two in contacts(text) for s in two] for rc, text, _ in (r.run(act(pids), asm=a, body=d.text()) for a in (False, True))]
        r.check("D-5 %s파트 %s 쪽과 파트 2 — 맞댄 아홉 면씩" % ("★" if len(pids) > 1 else "", " · ".join(map(str, pids))), all(g and [len(s) for s in g] == [9, 9] and on(d, g[0], 2, 2) and on(d, g[1], 2, 2) for g in got),
                [g and [len(s) for s in g] for g in got])
    # D-6 — 닫힌 셸은 어느 쪽으로 감아도 된다. 안쪽을 보는 상자의 옆면은 상대의 옆면과 맞은쪽을 본다고 나와 남았다(21 면)
    for name, one, two in (("둘 다 바깥을 보는", lambda i: False, lambda i: False), ("★한쪽이 안쪽을 보는", lambda i: False, lambda i: True), ("둘 다 안쪽을 보는", lambda i: True, lambda i: True),
                           ("★한쪽의 두 장 가운데 한 장이 뒤집힌", lambda i: i % 2 == 0, lambda i: False)):
        d = Deck().shell_box(1, (3, 3, 2), (0, 0, 0), (3, 3, 2), one).shell_box(2, (3, 3, 2), (0, 0, 2), (3, 3, 4), two)
        g = sides(d)
        r.check("D-6 %s 닫힌 셸 상자 둘 — 맞댄 아홉 면씩" % name, isinstance(g, list) and [len(s) for s in g] == [9, 9] and on(d, g[0], 2, 2) and on(d, g[1], 2, 2), g if isinstance(g, str) else [len(s) for s in g])
    # D-7 — 2 x 2 요소의 판(8 x 8) 위 (2.4, 3) ~ (4.4, 5) 에 요소 하나짜리 블록을 놓는다. 블록 밑은 판의 네 면이고, x = 2 까지의 면은 0.4 떨어졌다(허용 0.1). 옆면을 30 겹으로
    # 얇게 나눠 두 파트의 평균 칸이 작다 — 단독은 그 면까지 골라 6 면, assemble 은 4 면이었다
    d = Deck().grid(1, (4, 4, 30), (0, 0, 0), (8, 8, 0.3)).grid(2, (1, 1, 30), (2.4, 3, 0.3), (4.4, 5, 0.6))
    g = sides(d)
    r.check("D-7 ★요소 크기가 크게 다른 판과 블록 — 단독과 assemble 이 같다(블록 밑의 네 면과 블록의 한 면)", isinstance(g, list) and [len(s) for s in g] == [4, 1] and on(d, g[0], 2, 0.3), g if isinstance(g, str) else [len(s) for s in g])
    d = Deck().grid(1, (16, 16, 1), (0, 0, 0), (8, 8, 0.5)).grid(2, (5, 5, 1), (3.1, 3.1, 0.5), (5.1, 5.1, 1))
    g = sides(d, 0.05)
    r.check("D-7 ★x = 3 까지의 면은 블록에서 0.1 떨어졌다(허용 0.05) — x · y 가 3 ~ 5.5 인 25 면과 블록의 25 면", isinstance(g, list) and [len(s) for s in g] == [25, 25] and all(3 <= d.xyz[n - 1][a] <= 5.5 for f in g[0] for n in f for a in (0, 1)), g if isinstance(g, str) else [len(s) for s in g])
    # D-8 — 판(6 x 4 한 장)의 한가운데를 10 도 기운 판(4 x 6 한 장)이 지나간다. 꼭짓점은 상대 평면에서 sin 10 도 x 2 = 0.35 씩 떨어졌다
    c, s = math.cos(math.radians(10)), math.sin(math.radians(10))
    d = Deck().grid(1, (1, 1, 0), (-3, -2, 0), (3, 2, 0)).grid(2, (1, 1, 0), (-2, -3, 0), (2, 3, 0), move=lambda p: (c * p[0], p[1], s * p[0]))
    r.check("D-8 ★10 도로 엇갈려 지나가는 셸 두 장 — 한 면씩", isinstance(sides(d), list) and [len(x) for x in sides(d)] == [1, 1], sides(d))
    # D-9 — 솔리드 블록(파트 1)의 윗면에 절점을 나누는 셸(파트 3)을 입히고 그 위에 블록(파트 2)을 놓는다
    for name, d, pids in (("★셸을 입힌 솔리드", lower(3, 3, 2).grid(2, (3, 3, 2), (0, 0, 2.05), (3, 3, 4)).coat(3, 1, 2), (1, 3)),
                          ("★차례를 바꿔 적은 셸과 솔리드", lower(3, 3, 2).grid(2, (3, 3, 2), (0, 0, 2.05), (3, 3, 4)).coat(3, 1, 2), (3, 1)),
                          ("★같은 자리에 겹친 셸 둘", Deck().grid(4, (3, 3, 2), (0, 0, 0), (3, 3, 2)).coat(1, 4, 2).coat(3, 4, 2).grid(2, (3, 3, 2), (0, 0, 2.05), (3, 3, 4)), (1, 3))):
        got = [None if rc else [s for _, two in contacts(text) for s in two] for rc, text, _ in (r.run(act(pids), asm=a, body=d.text()) for a in (False, True))]
        r.check("D-9 %s — 맞댄 아홉 면씩" % name, all(g and [len(s) for s in g] == [9, 9] and on(d, g[0], 2, 2) and on(d, g[1], 2, 2.05) for g in got), [g and [len(s) for s in g] for g in got])
    # 절점을 나눠 맞붙은 솔리드 둘(파트 1 의 아래 반을 파트 3 으로) — 나눠 가진 면 z = 1 은 안쪽이라 그 면과 0.05 떨어진 셸은 닿지 않는다
    d = lower(3, 3, 2).grid(2, (3, 3, 0), (0, 0, 1.05), (3, 3, 1.05))
    d.solid = [(3 if i < 9 else p, n) for i, (p, n) in enumerate(d.solid)]
    got = [(rc, len(contacts(text or ""))) for rc, text, _ in (r.run(act((1, 3)), asm=a, body=d.text()) for a in (False, True))]
    r.check("D-9 맞붙은 솔리드 둘이 나눠 가진 면은 겉면이 아니다", all(rc == 0 and n == 0 for rc, n in got), got)
    # D-10 — 반지름 2 의 72 도 호(6 도씩 열두 조각 · 길이 1.5 의 두 줄)와 그 바깥 층. 바깥 층의 틈은 한쪽 끝 near 에서 z 축을 보는 끝 far 까지 고르게 벌어진다.
    # 틈이 0.115 인 조각도 이웃 조각의 평면에서는 2.115 cos 9도 - 2 cos 3도 = 0.092 다
    def arcs(near, far, nk):
        def bend(gap):
            def at(p):
                a, q = math.radians(p[0] * 6 - 72), 2 + (near + (far - near) * p[0] / 12 if gap else 0) + p[2]
                return q * math.sin(a), 1.5 * p[1], q * math.cos(a)
            return at
        return Deck().grid(1, (12, 2, nk), (0, 0, -0.3 if nk else 0), (12, 2, 0), move=bend(False)).grid(2, (12, 2, nk), (0, 0, 0), (12, 2, 0.3 if nk else 0), move=bend(True))
    for name, nk in (("셸", 0), ("솔리드", 1)):
        g = sides(arcs(0.08, 0.115, nk))
        r.check("D-10 휜 %s 두 층의 틈 0.08 ~ 0.115(허용 0.1) — 스물네 면씩 다 있다" % name, isinstance(g, list) and [len(x) for x in g] == [24, 24], g if isinstance(g, str) else [len(x) for x in g])
        g = sides(arcs(0.2, 0.2, nk))
        r.check("D-10 휜 %s 두 층의 틈 0.2 — 접촉이 없다" % name, g == [], g if isinstance(g, str) else [len(x) for x in g])
    # D-12 — 앞의 셋은 한 덱을 놓기만 다르게 한 것이다. 좌표가 500 쯤이면 덱에 적힌 자리수의 반올림도 크다
    for name, d, tol, want in (("★축에 나란한 블록 둘의 틈 0.1 · 허용 0.1", lower(3, 3, 2).grid(2, (3, 3, 2), (0, 0, 2.1), (3, 3, 4)), 0.1, [9, 9]),
                               ("★원점에서 500 떨어진 자리", Deck().grid(1, (3, 3, 2), (500, 500, 500), (503, 503, 502)).grid(2, (3, 3, 2), (500, 500, 502.1), (503, 503, 504)), 0.1, [9, 9]),
                               ("★30 도 돌려 맞댄 블록 둘 · 허용 0", Deck().grid(1, (3, 3, 2), (0, 0, 0), (3, 3, 2), move=lean(30, 0)).grid(2, (3, 3, 2), (0, 0, 2), (3, 3, 4), move=lean(30, 0)), 0, [9, 9]),
                               ("틈 0.1001 · 허용 0.1 은 닿지 않았다", lower(3, 3, 2).grid(2, (3, 3, 2), (0, 0, 2.1001), (3, 3, 4)), 0.1, [])):
        g = sides(d, tol)
        r.check("D-12 " + name, isinstance(g, list) and [len(s) for s in g] == want, g if isinstance(g, str) else [len(s) for s in g])
    # D-11 — 셸 150 x 150 장의 판 위에 네 면짜리 부품 400 개를 0.05 띄워 놓는다. 같은 덱을 두 길로 물어 견주므로 기계의 빠르기와 상관없다
    d = Deck().grid(1, (150, 150, 0), (0, 0, 0), (150, 150, 0))
    for i in range(400):
        x, y = i % 20 * 7.5 + 0.5, i // 20 * 7.5 + 0.5
        d.grid(i + 2, (2, 2, 1), (x, y, 0.05), (x + 2, y + 2, 1))
    body, took = d.text(), {}
    for name, keys in (("all", ["scope: all"]), ("one", ["slave: {pid: 1}", "master: {pids: [%s]}" % ", ".join(str(i + 2) for i in range(400))])):
        for _ in range(3):
            start = time.time()
            rc, text, _ = r.run([["action: detect", "auto_create: true", "contact_type: auto", "tolerance: 0.1"] + keys], body=body)
            took[name] = min(took.get(name, (9e9, 0)), (time.time() - start, 0 if rc else len(contacts(text or ""))))
    r.check("D-11 부품 400 개가 얹힌 판 — 접촉 400 쌍을 찾고, 판과 나머지를 한 번에 묻는 시간의 여덟 배 안이다", took["all"][1] == 400 and took["one"][1] == 1 and took["all"][0] < 8 * took["one"][0], took)
    return r.done()


if __name__ == "__main__":
    sys.exit(main())
