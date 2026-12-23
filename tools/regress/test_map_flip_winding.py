#!/usr/bin/env python3
# map · replace 의 거울(flip)과 매핑 부호 맞추기가 모든 솔리드 꼴의 감김 · 2차 중간절점 차례 · 재질 방향을 바르게 쓰는지 좌표로 재는 회귀 시험
"""거울(홀수 축)은 모든 솔리드의 부호 있는 부피를 뒤집는다 — 절점 차례도 함께 바꿔야 한다(사용자 결정 2026-12-22).

왜 이 시험이 있나.

  `map --flip-z` · `--flip-input-z`(와 replace 의 flip · 고리 prestress 의 뒤집은 기준)는 절점 여덟이 다 다른 8 절점 육면체만 차례를
  바꿨다. 20 절점 육면체 · 사면체 · 쐐기 · 피라미드 · 옵션 변형(`_ORTHO` · `_H20` …) · 두께 셸은 rc 0 으로 음수 부피가 나갔다. 평판에
  육면체가 없으면 매핑 부호 맞추기도 걸리지 않아, 축이 바뀌는 매핑에서 사면체 덱이 통째로 음수로 나갔다.

신탁 — 산출 덱을 이 시험의 제 리더로 다시 읽어 요소마다 부호 있는 부피(육면체 꼴은 가우스점 여덟의 야코비안 · 사면체는 세 모서리의 곱)를
재고, 2차 요소는 중간절점마다 가장 가까운 모서리 가운데가 매뉴얼 그림 19-31 의 그 모서리인지 본다. 거울은 부피를 바꾸지 않으므로 뒤집지
않은 산출과 요소마다 부피가 같아야 한다.
  A ★꼴 전수 × 뒤집기(출력 x · y · z · xy · xyz · 입력 x · z · xz · 둘 다)  B 육면체는 예전 차례 그대로(5 ~ 8 · 1 ~ 4)
  C ★축이 바뀌는 매핑(육면체 없는 덱)  D 10 절점 사면체 평판은 예전부터 거절(rc 1 · 산출 없음)
  E ★`_ORTHO` 의 A · D 도 거울  F ★뒤집을 수 없는 꼴은 rc 1 · 산출 없음 · 까닭  G ★고리 prestress — 뒤집어도 응력이 같다
  H ★replace flip · flip_input(육면체 · 사면체 · prestress)  I ★칸 폭 · 콤마 · 제목 줄 · 감김이 섞인 평판 · force-positive

usage: test_map_flip_winding.py <KooRemapper 바이너리>
"""
import glob
import math
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
HEXE = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)]
TETE = [(0, 1), (1, 2), (2, 0), (1, 3), (2, 3), (0, 3)]


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-600:]))
    print("  %-110s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


# ── 덱 짓기 ──────────────────────────────────────────────────────────────────
def sub(a, b): return [a[k] - b[k] for k in range(3)]
def cross(a, b): return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
def dot(a, b): return sum(a[k] * b[k] for k in range(3))
def ints(v): return "".join("%8d" % x for x in v)


class Deck:
    def __init__(self, size=(40.0, 12.0, 4.0), n=(4, 3, 2)):
        self.P, self.at, self.cells = {}, {}, []
        self.size, self.n = size, n
        for k in range(n[2]):
            for j in range(n[1]):
                for i in range(n[0]):
                    q = lambda a, b, c: self.node([size[0] * a / n[0], size[1] * b / n[1], size[2] * c / n[2]])
                    self.cells.append([q(i + a, j + b, k + c) for a, b, c in
                                       ((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1))])

    def node(self, p):
        key = tuple(round(x, 6) for x in p)
        if key not in self.at:
            self.at[key] = len(self.P) + 1
            self.P[self.at[key]] = list(p)
        return self.at[key]

    def mid(self, ids): return self.node([sum(self.P[i][k] for i in ids) / len(ids) for k in range(3)])

    def tets(self):
        out = []
        for c in self.cells:
            ring = (1, 2, 3, 7, 4, 5)
            for q in range(6):
                t = [c[0], c[ring[q]], c[ring[(q + 1) % 6]], c[6]]
                a, b, d = (sub(self.P[t[k]], self.P[t[0]]) for k in (1, 2, 3))
                if dot(a, cross(b, d)) < 0: t[1], t[2] = t[2], t[1]
                out.append(t)
        return out

    def text(self, blocks, elform=1, extra="", tshell=False):
        L = ["*KEYWORD", "*NODE"]
        L += ["%8d%16.9f%16.9f%16.9f" % (i, *p) for i, p in sorted(self.P.items())]
        for kw, cards in blocks: L += [kw] + cards
        L += ["*PART", "box", "%10d%10d%10d" % (1, 1, 1)]
        L += (["*SECTION_TSHELL", "%10d%10d" % (1, 1), ""] if tshell else ["*SECTION_SOLID", "%10d%10d" % (1, elform)])
        L += ["*MAT_ELASTIC", "%10d%10s%10s%10s" % (1, "7.85e-9", "210000.0", "0.3")]
        return "\n".join(L) + "\n" + extra + "*END\n"


def one(eid, nodes): return [ints([eid, 1] + nodes)]
def two(eid, nodes): return [ints([eid, 1])] + [ints(nodes[q:q + 10]) for q in range(0, len(nodes), 10)]


ORTHO = ["%16.8e%16.8e%16.8e" % (0.6, 0.0, 0.8), "%16.8e%16.8e%16.8e" % (0.0, 1.0, 0.0)]
BETA0 = ["%16.8e%16.8e%16.8e" % (30.0, 0.0, 0.0), "%16.8e%16.8e%16.8e" % (0.0, 0.0, 0.0)]


def shape(name, size=(40.0, 12.0, 4.0), n=(4, 3, 2)):
    D = Deck(size, n)
    cards, kw, ef, ts = [], "*ELEMENT_SOLID", 1, False
    def hexes(): return [list(c) for c in D.cells]
    def h20(c): return c + [D.mid([c[a], c[b]]) for a, b in HEXE]
    def t10(t): return t + [D.mid([t[a], t[b]]) for a, b in TETE]
    if name == "hex":
        for c in hexes(): cards += one(len(cards) + 1, c)
    elif name in ("hex20", "hex20_kw"):
        ef = 23
        if name == "hex20_kw": kw = "*ELEMENT_SOLID_H20"
        for e, c in enumerate(hexes()): cards += two(e + 1, h20(c))
    elif name == "hex27":
        ef = 24
        F = [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), tuple(range(8))]
        for e, c in enumerate(hexes()): cards += two(e + 1, h20(c) + [D.mid([c[q] for q in f]) for f in F])
    elif name == "tet":
        ef = 13
        for t in D.tets(): cards += one(len(cards) + 1, t + [t[3]] * 4)
    elif name == "tet_two":
        ef = 13
        for e, t in enumerate(D.tets()): cards += two(e + 1, t + [t[3]] * 4)
    elif name == "tet10":
        ef = 16
        for e, t in enumerate(D.tets()): cards += two(e + 1, t10(t))
    elif name == "tet_conv":
        ef, kw = 16, "*ELEMENT_SOLID_TET4TOTET10"
        for e, t in enumerate(D.tets()): cards += one(e + 1, t + [t[3]] * 4)
    elif name in ("wedge_a", "wedge_b"):
        ef = 15
        for c in hexes():
            for w in ((0, 1, 2, 4, 5, 6), (0, 2, 3, 4, 6, 7)):
                a = [c[q] for q in w]
                if name == "wedge_a": v = [a[0], a[1], a[2], a[2], a[3], a[4], a[5], a[5]]
                else: v = [a[3], a[4], a[1], a[0], a[5], a[5], a[2], a[2]]   # 매뉴얼 그림 — N5 = N6 · N7 = N8
                cards += one(len(cards) + 1, v)
    elif name == "pyramid":
        for c in hexes():
            m = D.mid(c)
            for f in ((0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)):
                cards += one(len(cards) + 1, [c[q] for q in f] + [m] * 4)
    elif name in ("ortho", "ortho_tet", "ortho_beta", "ortho_tet_beta"):
        kw = "*ELEMENT_SOLID_ORTHO"
        tet = "tet" in name
        if tet: ef = 13
        for e, t in enumerate([t + [t[3]] * 4 for t in D.tets()] if tet else hexes()):
            cards += two(e + 1, t) + (BETA0 if "beta" in name else ORTHO)
    elif name == "dof":
        kw = "*ELEMENT_SOLID_DOF"
        for e, c in enumerate(hexes()): cards += two(e + 1, c) + [" " * 16 + ints([1000 + q for q in c])]
    elif name in ("tshell", "tshell_beta0", "tshell_beta", "tshell_comp"):
        ts = True
        kw = {"tshell": "*ELEMENT_TSHELL", "tshell_comp": "*ELEMENT_TSHELL_COMPOSITE"}.get(name, "*ELEMENT_TSHELL_BETA")
        for e, c in enumerate(hexes()):
            cards += one(e + 1, c)
            if "beta" in name: cards += ["%16.4f" % (30.0 if name == "tshell_beta" else 0.0)]
            if name == "tshell_comp": cards += ["%10d%10s%10s%10d%10d%10s%10s" % (1, "0.5", "30.0", 0, 1, "0.5", "0.0")]
    elif name == "mixed":   # 육면체 반 · 사면체 반
        nh = len(D.cells) // 2
        for c in hexes()[:nh]: cards += one(len(cards) + 1, c)
        keep = {tuple(c) for c in D.cells[nh:]}
        D.cells = [c for c in D.cells if tuple(c) in keep]
        for t in D.tets(): cards += one(len(cards) + 1, t + [t[3]] * 4)
    return D.text([(kw, cards)], ef, tshell=ts)


def bent(kind="straight", n=(8, 3, 2), size=(40.0, 12.0, 4.0)):
    D = Deck(size, n)
    if kind == "arc":
        R = 40.0
        for i, p in D.P.items():
            t, r = p[0] / R, R + p[2] - size[2] / 2
            D.P[i] = [r * math.sin(t), p[1], r * math.cos(t) - R]
            # 두께 방향이 +z 인 오른손 요소 그대로
    cards = []
    for c in D.cells: cards += one(len(cards) + 1, c)
    return D.text([("*ELEMENT_SOLID", cards)])


# ── 산출 읽기 ────────────────────────────────────────────────────────────────
def parse(path):
    """절점 좌표 · 요소(번호 → (키워드, 절점, 덧카드)) — 이 시험의 덱 꼴(8 · 10 · 20 칸 · 요소 줄은 콤마도)만 읽는다."""
    P, E, kw, sec, body = {}, {}, "", 0, []
    lines = [l.rstrip("\r\n") for l in open(path, encoding="utf-8", errors="replace")]
    head = next((l for l in lines if l.startswith("*KEYWORD")), "")
    w = 20 if "LONG=Y" in head else 10 if "I10=Y" in head else 8
    rw = max(w, 16)
    for l in lines:
        if l.startswith("*END"): break
        if l.startswith("*"): kw = l.split()[0].upper(); body.append((kw, []))
        elif l[:1] != "$" and body: body[-1][1].append(l)
    for kw, L in body:
        if kw == "*NODE":
            for l in L:
                if l.strip(): P[int(l[:w])] = [float(l[w + rw * q:w + rw + rw * q]) for q in range(3)]
        elif kw == "*SECTION_SOLID": sec = int(L[0].split()[1])
    nn = {16: 10, 17: 10, 23: 20, 24: 27}.get(sec, 8)
    f = lambda l: [int(t) for t in (l.split(",") if "," in l else [l[q:q + w] for q in range(0, len(l.rstrip()), w)]) if t.strip()]
    for kw, L in body:
        if not kw.startswith("*ELEMENT_SOLID") and not kw.startswith("*ELEMENT_TSHELL"): continue
        i = 0
        while i < len(L):
            a = f(L[i]); i += 1
            if not a: continue
            if len(a) == 2:
                want = 4 if "TET4TO" in kw else nn
                nodes = []
                while len(nodes) < want and i < len(L): nodes += f(L[i]); i += 1
            else: nodes = a[2:]
            extra = 2 if "ORTHO" in kw else 1 if kw.endswith(("_DOF", "_BETA", "_COMPOSITE")) else 0
            E[a[0]] = (kw, nodes, L[i:i + extra]); i += extra
    return P, E


def is_tet(n): return len(n) in (4, 10) or (len(n) == 8 and n[3] == n[4] == n[5] == n[6] == n[7])


def volume(P, n):
    """부호 있는 부피와 가장 작은 야코비안"""
    p = [P[q] for q in n[:8]]
    if is_tet(n):
        v = dot(sub(p[1], p[0]), cross(sub(p[2], p[0]), sub(p[3], p[0]))) / 6.0
        return v, v
    S = [(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1), (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]
    g, V, lo = 1 / math.sqrt(3), 0.0, 1e99
    for gp in S:
        x = [s * g for s in gp]
        J = [[0.0] * 3 for _ in range(3)]
        for s, q in zip(S, p):
            d = [s[0] * (1 + s[1] * x[1]) * (1 + s[2] * x[2]) / 8, s[1] * (1 + s[0] * x[0]) * (1 + s[2] * x[2]) / 8,
                 s[2] * (1 + s[0] * x[0]) * (1 + s[1] * x[1]) / 8]
            for r in range(3):
                for c in range(3): J[r][c] += d[r] * q[c]
        j = dot(J[0], cross(J[1], J[2]))
        V += j; lo = min(lo, j)
    return V, lo


def mids_wrong(P, n):
    """중간절점 칸 가운데 가장 가까운 모서리 가운데가 매뉴얼의 그 모서리가 아닌 칸"""
    if len(n) not in (10, 20): return []
    E, nc = (TETE, 4) if len(n) == 10 else (HEXE, 8)
    M = [[(P[n[a]][k] + P[n[b]][k]) / 2 for k in range(3)] for a, b in E]
    bad = []
    for k in range(len(E)):
        d = [math.dist(m, P[n[nc + k]]) for m in M]
        if d.index(min(d)) != k: bad.append(k)
    return bad


def judge(path):
    P, E = parse(path)
    neg = [e for e, (_, n, _x) in E.items() if volume(P, n)[1] <= 0]
    bad = [e for e, (_, n, _x) in E.items() if mids_wrong(P, n)]
    return P, E, neg, bad


def vols(P, E): return {e: volume(P, n)[0] for e, (_, n, _x) in E.items()}


def same(a, b, rel=1e-6): return set(a) == set(b) and all(abs(a[k] - b[k]) <= rel * max(abs(a[k]), abs(b[k]), 1e-12) for k in a)


SHAPES = ["hex", "hex20", "hex20_kw", "tet", "tet_two", "tet_conv", "wedge_a", "wedge_b", "pyramid", "mixed", "ortho", "ortho_tet",
          "ortho_beta", "tshell", "tshell_beta0"]
FLIPS = [("출력 x", ["--flip-x"]), ("출력 y", ["--flip-y"]), ("출력 z", ["--flip-z"]), ("출력 xy", ["--flip-x", "--flip-y"]),
         ("출력 xyz", ["--flip-x", "--flip-y", "--flip-z"]), ("입력 x", ["--flip-input-x"]), ("입력 z", ["--flip-input-z"]),
         ("입력 xz", ["--flip-input-x", "--flip-input-z"]), ("입력 z + 출력 z", ["--flip-input-z", "--flip-z"])]


def flips(binary, d):
    print("A 꼴 전수 × 뒤집기 · B 육면체 차례 · E _ORTHO")
    write(os.path.join(d, "arc.k"), bent("arc"))
    write(os.path.join(d, "straight.k"), bent())
    for s in SHAPES:
        write(os.path.join(d, s + ".k"), shape(s))
        P0, E0 = parse(os.path.join(d, s + ".k"))
        rc, out = run(binary, d, "map", "arc.k", s + ".k", "o.k")
        Pn, En, neg, bad = judge(os.path.join(d, "o.k"))
        ref = vols(Pn, En)
        plain = [n for _, n, _x in En.values()] == [n for _, n, _x in E0.values()]
        check("A-0 %s — 뒤집지 않으면 연결 그대로 · 음수 없음" % s, rc == 0 and len(En) == len(E0) and plain and not neg and not bad,
              "rc %d · %d/%d 음수 %d 중간 %d\n%s" % (rc, len(En), len(E0), len(neg), len(bad), out[-300:]))
        for label, f in FLIPS:
            rc, out = run(binary, d, "map", *f, "arc.k", s + ".k", "o.k")
            P, E, neg, bad = judge(os.path.join(d, "o.k"))
            ok = rc == 0 and len(E) == len(E0) and not neg and not bad
            # 출력 거울은 부피를 바꾸지 않는다(입력 거울은 요소가 다른 자리로 간다 — 온 부피만)
            v = vols(P, E)
            ok = ok and (same(v, ref) if not any("input" in x for x in f) else abs(sum(v.values()) - sum(ref.values())) < 1e-3 * abs(sum(ref.values())))
            kw_ok = lambda a, b: a == b or (s == "hex20" and a == "*ELEMENT_SOLID_H20")   # 메시에서 새로 쓰는 20 절점 육면체(2026-12-23)
            ok = ok and all(kw_ok(E[e][0], E0[e][0]) and sorted(E[e][1]) == sorted(E0[e][1]) for e in E)
            check("A ★%s · %s — 부호 있는 부피 양수 · 중간절점 제자리 · 부피 같음" % (s, label), ok,
                  "rc %d · 음수 %d · 중간 %d / %d\n%s" % (rc, len(neg), len(bad), len(E), out[-200:]))
            if s in ("hex", "hex20", "hex20_kw", "ortho"):
                odd = len(f) % 2 == 1
                c = all(E[e][1][:8] == (E0[e][1][4:8] + E0[e][1][:4] if odd else E0[e][1][:8]) for e in E)
                check("B %s · %s — 코너는 아래 · 위 네 절점을 맞바꾼 차례" % (s, label), c)
            if s in ("wedge_a", "wedge_b", "pyramid"):
                form = lambda n: [n.index(q) for q in n]
                check("B ★%s · %s — 겹친 칸의 꼴 그대로(피라미드 N5 = … = N8)" % (s, label), all(form(E[e][1]) == form(E0[e][1]) for e in E))
            if s in ("tshell", "tshell_beta0") and len(f) % 2 == 1:
                check("B ★%s · %s — 두께 셸은 아래 네 절점이 아래에 남는다(층 차례)" % (s, label),
                      all(set(E[e][1][:4]) == set(E0[e][1][:4]) for e in E))
    # E — 곧은 기준(매핑이 항등)이라 A · D 가 거울 그대로다
    trip = lambda l: [float(l[16 * q:16 + 16 * q]) for q in range(3)]
    for s in ("ortho", "ortho_tet"):
        for label, f, m in [("출력 x", ["--flip-x"], (-1, 1, 1)), ("출력 z", ["--flip-z"], (1, 1, -1)), ("출력 xz", ["--flip-x", "--flip-z"], (-1, 1, -1)),
                            ("입력 z", ["--flip-input-z"], (1, 1, -1)), ("입력 xz", ["--flip-input-x", "--flip-input-z"], (-1, 1, -1)),
                            ("입력 z + 출력 x", ["--flip-input-z", "--flip-x"], (-1, 1, -1))]:
            rc, out = run(binary, d, "map", *f, "straight.k", s + ".k", "o.k")
            _, E = parse(os.path.join(d, "o.k"))
            want = [[m[0] * 0.6, 0.0, m[2] * 0.8], [0.0, m[1], 0.0]]
            err = max(abs(a - b) for e in E for w, l in zip(want, E[e][2]) for a, b in zip(w, trip(l)))
            check("E ★%s · %s — A · D 가 거울을 따른다" % (s, label), rc == 0 and err < 1e-6, "%g %s" % (err, E[1][2]))
    rc, _ = run(binary, d, "map", "--flip-z", "straight.k", "ortho_beta.k", "o.k")
    _, E = parse(os.path.join(d, "o.k"))
    check("E D = 0(A1 = BETA)인 육면체는 덧카드 그대로 — 위 · 아래 맞바꿈은 1-2-4 틀을 두께 방향으로만 뒤집는다",
          rc == 0 and all(x == BETA0 for _, _n, x in E.values()))


def permuted(binary, d):
    print("C 축이 바뀌는 매핑 · D 10 절점 사면체")
    # 평판의 긴 축이 y · 얇은 축이 z — 자리바꿈이 홀수라 부호 맞추기가 걸려야 한다
    place = {}
    for s in SHAPES:
        if s.startswith("ortho_beta"): continue
        write(os.path.join(d, "p.k"), shape(s, (12.0, 40.0, 4.0), (3, 4, 2)))
        for label, f in [("뒤집지 않음", []), ("출력 y", ["--flip-y"]), ("입력 y", ["--flip-input-y"])]:
            rc, out = run(binary, d, "map", *f, "arc.k", "p.k", "o.k")
            P, E, neg, bad = judge(os.path.join(d, "o.k"))
            check("C ★%s · 긴 축 y · %s — 음수 없음 · 중간절점 제자리" % (s, label), rc == 0 and E and not neg and not bad,
                  "rc %d 음수 %d 중간 %d / %d\n%s" % (rc, len(neg), len(bad), len(E), out[-200:]))
            if s == "hex": place[label] = P
            elif s in ("tet", "wedge_a"):   # 절점이 육면체 평판과 같은 덱 — 좌우가 뒤집힌 자리로 가지 않는다
                check("C ★%s · 긴 축 y · %s — 절점이 육면체 평판과 같은 자리로 간다" % (s, label), max(math.dist(P[q], place[label][q]) for q in place[label]) < 1e-6)
    write(os.path.join(d, "t10.k"), shape("tet10"))
    for label, f in [("뒤집지 않음", []), ("출력 z", ["--flip-z"])]:
        if os.path.exists(os.path.join(d, "o.k")): os.remove(os.path.join(d, "o.k"))
        rc, out = run(binary, d, "map", *f, "arc.k", "t10.k", "o.k")
        check("D 10 절점 사면체 평판 · %s — map 은 예전부터 받지 않는다" % label,
              rc == 1 and not os.path.exists(os.path.join(d, "o.k")) and "not a supported element type" in out, out[-300:])


def recut(t, w, comma=False):
    """8 칸 덱을 10 · 20 칸으로 — comma 면 요소 줄은 콤마로"""
    out, kw = [], ""
    for l in t.rstrip("\n").split("\n"):
        if l[:1] == "*":
            kw = l
            out.append({8: l, 10: "*KEYWORD I10=Y", 20: "*KEYWORD LONG=Y"}[w] if l == "*KEYWORD" else l)
        elif kw == "*NODE": out.append("%*d" % (w, int(l[:8])) + "".join("%*.9f" % (max(w, 16), float(l[8 + 16 * q:24 + 16 * q])) for q in range(3)))
        elif kw.startswith("*ELEMENT") and "." not in l:
            v = [l[q:q + 8].strip() for q in range(0, len(l), 8)]
            out.append(",".join(v) if comma else "".join(x.rjust(w) for x in v))
        elif kw.startswith("*ELEMENT") and w == 20: out.append("".join(l[q:q + 16].strip().rjust(20) for q in range(0, len(l), 16)))
        elif w == 20 and kw != "*PART" and l.strip(): out.append("".join(x.rjust(20) for x in l.split()))
        elif w == 20 and l.strip() and l != "box": out.append("".join(x.rjust(20) for x in l.split()))
        else: out.append(l)
    return "\n".join(out) + "\n"


def widths(binary, d):
    print("I 칸 폭 · 콤마 · 제목 · 감김이 섞인 평판 · force-positive")
    for s in ("hex20_kw", "tet_two", "ortho", "tshell", "tshell_beta0", "tet_conv"):
        for label, w, comma in [("i10", 10, False), ("long", 20, False), ("콤마", 8, True)]:
            write(os.path.join(d, "w.k"), recut(shape(s), w, comma))
            P0, E0 = parse(os.path.join(d, "w.k"))
            rc, out = run(binary, d, "map", "--flip-z", "arc.k", "w.k", "o.k")
            P, E, neg, bad = judge(os.path.join(d, "o.k")) if rc == 0 else ({}, {}, [], [])
            check("I ★%s · %s — 부호 있는 부피 양수 · 중간절점 제자리 · 절점 집합 그대로" % (s, label),
                  rc == 0 and len(E) == len(E0) > 0 and not neg and not bad and all(sorted(E[e][1]) == sorted(E0[e][1]) for e in E),
                  "rc %d · %d/%d 음수 %d 중간 %d\n%s" % (rc, len(E), len(E0), len(neg), len(bad), out[-300:]))
            if comma and s != "tet_two":   # 원본을 베끼는 블록 — 절점 칸만 바뀌고 줄의 꼴은 그대로(맨 `*ELEMENT_SOLID` 는 메시에서 새로 쓴다)
                count = lambda name: sum("," in l for l in open(os.path.join(d, name)))
                check("I ★%s · 콤마 — 요소 줄은 콤마 줄 그대로" % s, rc == 0 and count("o.k") == count("w.k") > 0, "%s / %s" % (count("o.k"), count("w.k")))
    head = "       3       1 cell stack no.7"   # 요소 번호로 시작하는 제목 — 요소 줄로 읽으면 절점 칸을 바꿔 쓴다
    t = shape("tshell").replace("*ELEMENT_TSHELL\n", "*ELEMENT_TSHELL_TITLE\n%s\n" % head)
    write(os.path.join(d, "w.k"), t)
    rc, out = run(binary, d, "map", "--flip-z", "arc.k", "w.k", "o.k")
    o = open(os.path.join(d, "o.k")).read()
    write(os.path.join(d, "o.k"), o.replace("*ELEMENT_TSHELL_TITLE\n%s\n" % head, "*ELEMENT_TSHELL\n"))
    P, E, neg, bad = judge(os.path.join(d, "o.k"))
    check("I ★`*ELEMENT_TSHELL_TITLE` — 제목 줄은 그대로 · 부피 양수", rc == 0 and "_TITLE\n%s\n" % head in o and len(E) == 24 and not neg, out[-300:])
    # 감김이 섞인 평판 — 기본은 원래 부호를 지키고, --force-positive 는 모두 양수
    for s in ("tet", "wedge_a", "ortho_tet", "tshell"):
        write(os.path.join(d, "w.k"), shape(s))
        P0, E0 = parse(os.path.join(d, "w.k"))
        L, flip, inside = [], set(), False
        two_line = s == "ortho_tet"
        lines = shape(s).split("\n")
        i = 0
        while i < len(lines):
            l = lines[i]
            if l[:1] == "*": inside = l.startswith("*ELEMENT")
            elif inside and "." not in l and len(l) == (16 if two_line else 80) and int(l[:8]) % 3 == 0:
                flip.add(int(l[:8]))
                k = i + 1 if two_line else i
                v = [int(lines[k][q:q + 8]) for q in range(0, len(lines[k]), 8)]
                b = 0 if two_line else 2
                v[b], v[b + 1] = v[b + 1], v[b]
                if s in ("wedge_a", "tshell"): v[b + 2], v[b + 3], v[b + 4], v[b + 5], v[b + 6], v[b + 7] = v[b + 3], v[b + 2], v[b + 5], v[b + 4], v[b + 7], v[b + 6]
                lines[k] = ints(v)
            i += 1
        write(os.path.join(d, "w.k"), "\n".join(lines))
        for label, f, want in [("그대로", [], flip), ("--flip-z", ["--flip-z"], flip), ("--force-positive", ["--force-positive"], set()),
                               ("--force-positive --flip-x", ["--force-positive", "--flip-x"], set())]:
            rc, out = run(binary, d, "map", *f, "arc.k", "w.k", "o.k")
            P, E, neg, bad = judge(os.path.join(d, "o.k"))
            check("I ★감김이 섞인 %s · %s — 음수 요소가 %s" % (s, label, "입력과 같다" if want else "없다"), rc == 0 and set(neg) == want,
                  "rc %d %s / %s" % (rc, sorted(neg)[:8], sorted(want)[:8]))


def refusals(binary, d):
    print("F 뒤집을 수 없는 꼴")
    for s, word in [("hex27", "27"), ("dof", "_DOF"), ("tshell_beta", "BETA"), ("tshell_comp", "COMPOSITE"), ("ortho_tet_beta", "BETA")]:
        write(os.path.join(d, s + ".k"), shape(s))
        for label, f in [("출력 z", ["--flip-z"]), ("입력 z", ["--flip-input-z"])]:
            for g in glob.glob(os.path.join(d, "r.k*")): os.remove(g)
            rc, out = run(binary, d, "map", *f, "arc.k", s + ".k", "r.k")
            check("F ★%s · %s — rc 1 · 산출 없음 · 까닭" % (s, label),
                  rc == 1 and not glob.glob(os.path.join(d, "r.k*")) and word in out and "EID" in out, "rc %d\n%s" % (rc, out[-400:]))
        for label, f in [("뒤집지 않음", []), ("출력 xz(짝수)", ["--flip-x", "--flip-z"])]:
            rc, out = run(binary, d, "map", *f, "arc.k", s + ".k", "r.k")
            check("F %s · %s — 그대로 된다" % (s, label), rc == 0 and os.path.exists(os.path.join(d, "r.k")), out[-300:])


def csv_vm(path):
    L = [l.strip().split(",") for l in open(path) if l.strip() and l[:1] != "#"]
    h = [x.strip().lower() for x in L[0]]
    c = [i for i, x in enumerate(h) if "mises" in x]
    e = next(i for i, x in enumerate(h) if "id" in x)
    return {int(r[e]): [float(r[i]) for i in c] for r in L[1:]}


def stress(path):
    """dynain 의 요소마다 응력 여섯(적분점 하나 · 10 칸)"""
    L, r, on, i = [l.rstrip("\n") for l in open(path) if l[:1] != "$"], {}, False, 0
    while i < len(L):
        if L[i][:1] == "*": on = L[i].startswith("*INITIAL_STRESS_SOLID")
        elif on:
            r[int(L[i][:10])] = [float(L[i + 1][q:q + 10]) for q in range(0, 60, 10)]; i += 1
        i += 1
    return r


def mirrored(v, base, m):
    """v 가 base 의 거울인가 — 전단 xy · yz · zx 만 부호가 바뀐다"""
    if not v or set(v) != set(base): return False
    g, top = (1, 1, 1, m[0] * m[1], m[1] * m[2], m[2] * m[0]), max(abs(x) for t in base.values() for x in t)
    return top > 1 and all(abs(a - s * b) <= 1e-3 * top for e in v for a, b, s in zip(v[e], base[e], g))


def chain(binary, d):
    print("G 고리 prestress · H replace")
    for s in ("hex", "hex20", "tet", "wedge_a", "ortho_tet", "tshell"):
        base = None
        for label, y in [("없음", ""), ("출력 z", "flip_z: true\n")]:
            write(os.path.join(d, "m.yaml"), "bent: arc.k\nflat: %s.k\noutput: m.k\n%sprestress:\n  enabled: true\n  output: m.dynain\n  csv: true\n" % (s, y))
            for g in glob.glob(os.path.join(d, "m.*csv")) + glob.glob(os.path.join(d, "m.dynain*")): os.remove(g)
            rc, out = run(binary, d, "map", "m.yaml")
            c = glob.glob(os.path.join(d, "m*.csv"))
            v = csv_vm(c[0]) if c else {}
            if base is None: base = v
            ok = rc == 0 and v and base and set(v) == set(base) and all(abs(a - b) <= 1e-6 * max(abs(b), 1e-9) for k in v for a, b in zip(v[k], base[k]))
            check("G %s%s · %s — 등가 응력 · 변형률이 뒤집지 않은 것과 같다" % ("" if label == "없음" else "★", s, label), ok, "rc %d %s\n%s" % (rc, c, out[-400:]))
            t = stress(os.path.join(d, "m.dynain")) if os.path.exists(os.path.join(d, "m.dynain")) else {}
            if label == "없음": tb = t
            check("G %s · %s — 응력 성분이 거울을 따른다(전단 yz · zx 만 부호)" % (s, label), mirrored(t, tb, (1, 1, 1 if label == "없음" else -1)))


def replace(binary, d):
    write(os.path.join(d, "shell.k"), shell_arc())
    model = shape("hex", (40.0, 12.0, 4.0), (8, 3, 2))
    write(os.path.join(d, "model.k"), model)
    for s in ("hex", "tet", "wedge_a", "pyramid"):
        # shellmap 규약 — 평판의 중립면이 z = 0
        t = shape(s)
        P, _ = parse_text(t)
        t = "\n".join(("%8d%16.9f%16.9f%16.9f" % (int(l[:8]), *[P[int(l[:8])][k] - (2.0 if k == 2 else 0.0) for k in range(3)])) if in_node else l
                      for in_node, l in node_lines(t)) + "\n"
        write(os.path.join(d, "det.k"), t)
        base = None
        for label, y in [("뒤집지 않음", ""), ("flip_z", "    flip_z: true\n"), ("flip_x", "    flip_x: true\n"), ("flip_xz", "    flip_x: true\n    flip_z: true\n"), ("flip_input_z", "    flip_input_z: true\n"),
                         ("flip_input_z + flip_z", "    flip_input_z: true\n    flip_z: true\n")]:
            write(os.path.join(d, "a.yaml"), "base_model: model.k\noutput: a.k\noperations:\n  - type: replace\n    target_pid: 1\n    shell_bent: shell.k\n"
                  "    detail_flat: det.k\n    prestress: true\n    E: 210000.0\n    nu: 0.3\n%s" % y)
            for g in glob.glob(os.path.join(d, "a.k")) + glob.glob(os.path.join(d, "a*dynain*")): os.remove(g)
            rc, out = run(binary, d, "assemble", "a.yaml")
            P, E, neg, bad = judge(os.path.join(d, "a.k")) if os.path.exists(os.path.join(d, "a.k")) else ({}, {}, [1], [])
            check("H %s%s · %s — 부호 있는 부피 양수" % ("" if s == "hex" else "★", s, label), rc == 0 and E and not neg,
                  "rc %d 음수 %d / %d\n%s" % (rc, len(neg), len(E), out[-500:]))
            t = stress(os.path.join(d, "a.dynain")) if os.path.exists(os.path.join(d, "a.dynain")) else {}
            if base is None: base = t
            if "input" in label: check("H %s · %s — 초기 응력이 모든 요소에 나온다" % (s, label), set(t) == set(E), "%d / %d" % (len(t), len(E)))
            else: check("H ★%s · %s — 초기 응력이 모든 요소에 나오고 거울을 따른다" % (s, label), set(t) == set(E) and
                        mirrored(t, base, (-1 if "_x" in label else 1, 1, -1 if "z" in label else 1)), "%d / %d" % (len(t), len(E)))


def parse_text(t):
    fd, p = tempfile.mkstemp(suffix=".k"); os.close(fd)
    try:
        write(p, t)
        return parse(p)
    finally: os.remove(p)


def node_lines(t):
    kw = ""
    for l in t.rstrip("\n").split("\n"):
        if l[:1] == "*": kw = l.strip()
        yield kw == "*NODE" and l[:1] not in "*$" and bool(l.strip()), l


def shell_arc(n=(8, 3), size=(40.0, 12.0), R=40.0):
    L, ids = ["*KEYWORD", "*NODE"], {}
    for j in range(n[1] + 1):
        for i in range(n[0] + 1):
            ids[i, j] = len(ids) + 1
            t = size[0] * i / n[0] / R
            L.append("%8d%16.9f%16.9f%16.9f" % (ids[i, j], R * math.sin(t), size[1] * j / n[1], R * math.cos(t) - R))
    L.append("*ELEMENT_SHELL")
    e = 0
    for j in range(n[1]):
        for i in range(n[0]):
            e += 1
            L.append(ints([e, 1, ids[i, j], ids[i + 1, j], ids[i + 1, j + 1], ids[i, j + 1]]))
    return "\n".join(L + ["*END"]) + "\n"


def main():
    if len(sys.argv) < 2:
        print(__doc__); return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="flipwind_")
    try:
        flips(binary, root); permuted(binary, root); widths(binary, root); refusals(binary, root); chain(binary, root); replace(binary, root)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("\n%d OK · %d FAIL" % (len(OKS), len(FAILS)))
    for f in FAILS: print("FAIL " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
