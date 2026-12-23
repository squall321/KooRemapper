#!/usr/bin/env python3
# load · boundary · rbe 의 direction 이 바깥 법선으로 한쪽 면만 고르는지 · 고를 면이 없으면 멈추는지 재는 회귀 시험
"""**방향으로 면 고르기 — 적은 방향의 면만** (사용자 결정 2026-12-23).

왜 이 시험이 있나.

  `direction` 은 「그 방향의 면」 을 약속하는데 |법선 · 방향| 을 봐 솔리드의 마주 보는 두 면을 다 골랐다. +z 로 압력 10 을 걸면 윗면과 아랫면에 걸려
  합이 0 이었고, 아랫면을 고정하라는 boundary 는 윗면까지 고정했다. 맞는 면이 없으면 WARNING 한 줄 뒤 하중 없는 덱을 rc 0 으로 냈다.

  이제 솔리드 · 두께 셸의 면은 바깥 법선이 적은 방향을 향하는 것만 고른다. 셸은 요소 감김에 따라 법선이 뒤집히므로 예전처럼 양쪽을 본다.

신탁은 이 시험이 따로 짓는다 — 요소 꼴마다 손으로 적은 면 목록에서, 몸의 가운데에서 먼 쪽을 바깥으로 보아 방향과의 각을 잰다(요소 번호 차례를 보지 않는다).

usage: test_direction_outward.py <KooRemapper 바이너리>
"""
import math
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]

# 몸의 꼴 — (절점 자리, 면 — 자리 번호). 면마다 기울기가 달라 방향 하나에 한 면만 맞는 꼴을 고른다
HEX = ([(0, 0, 0), (2, 0, 0), (2, 1, 0), (0, 1, 0), (0.2, 0.1, 1), (1.7, 0, 1.1), (1.8, 0.9, 1), (0.1, 1, 0.9)],
       [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])
TET = ([(0, 0, 0), (1.2, 0, 0), (0, 1.1, 0), (0.1, 0.1, 1)], [(0, 1, 2), (0, 1, 3), (1, 2, 3), (2, 0, 3)])
WEDGE = ([(0, 0, 0), (1, 0, 0), (0, 1.4, 0), (0, 0, 2), (1, 0.1, 2), (0, 1.3, 2.1)], [(0, 1, 2), (3, 4, 5), (0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5)])
PYR = ([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0.45, 0.4, 0.5)], [(0, 1, 2, 3), (0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)])
EDGES = {"tet10": ((0, 1), (1, 2), (2, 0), (1, 3), (2, 3), (0, 3)),
         "hex20": ((0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7))}
WAYS = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1), (1, 1, 1), (-1, -2, 0.5)]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:700]))


def sub(a, b):
    return [x - y for x, y in zip(a, b)]


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def mean(ps):
    return [sum(c) / len(ps) for c in zip(*ps)]


def normal(ps):
    """면의 넓이 벡터(뉴얼)"""
    n = [0.0, 0.0, 0.0]
    for p, q in zip(ps, ps[1:] + ps[:1]):
        n = [n[0] + (p[1] - q[1]) * (p[2] + q[2]), n[1] + (p[2] - q[2]) * (p[0] + q[0]), n[2] + (p[0] - q[0]) * (p[1] + q[1])]
    return [v / 2 for v in n]


def outward(body, face):
    ps = [body[0][i] for i in face]
    n = normal(ps)
    s = dot(n, sub(mean(ps), mean(body[0])))
    return n if s > 0 else [-v for v in n]


def hits(n, way, angle, both=False):
    c = dot(n, way) / math.sqrt(dot(n, n) * dot(way, way))
    assert abs(abs(c) - abs(math.cos(math.radians(angle)))) > 1e-6 or angle == 180.0, "한계 각에 걸친 면 — 반올림이 답을 가른다"
    return (abs(c) if both else c) >= math.cos(math.radians(angle)) - 1e-12


class Deck:
    """요소를 더해 가며 짓는 덱 — PID 마다 겉면(신탁)을 함께 든다"""

    def __init__(self):
        self.xyz, self.rows, self.faces, self.pids = [], [], {}, []

    def nodes(self, ps):
        a = len(self.xyz)
        self.xyz += [tuple(float(v) for v in p) for p in ps]
        return list(range(a + 1, a + 1 + len(ps)))

    def solid(self, pid, body, order, shift=(0, 0, 0), kw="*ELEMENT_SOLID", mids=None):
        """body 를 shift 만큼 옮겨 order(자리 번호의 차례)로 적는다"""
        ps = [tuple(a + b for a, b in zip(p, shift)) for p in body[0]]
        n = self.nodes(ps)
        c = [n[i] for i in order]
        for a, b in EDGES[mids] if mids else ():
            c += self.nodes([mean([ps[order[a]], ps[order[b]]])])
        self.add(pid, kw, c)
        for f in body[1]:
            self.faces.setdefault(pid, []).append((frozenset(n[i] for i in f), outward((ps, None), f), False))
        return n

    def shell(self, pid, ps):
        n = self.nodes(ps)
        self.add(pid, "*ELEMENT_SHELL", n + n[-1:] * (4 - len(n)))
        self.faces.setdefault(pid, []).append((frozenset(n), normal([tuple(map(float, p)) for p in ps]), True))
        return n

    def add(self, pid, kw, c):
        self.rows.append((kw, len(self.rows) + 1, pid, c))
        if pid not in self.pids:
            self.pids.append(pid)

    def text(self, tail=(), keep=lambda r: True, elform=1):
        o = ["*KEYWORD", "*NODE"] + ["%8d%16.8f%16.8f%16.8f" % ((i + 1,) + p) for i, p in enumerate(self.xyz)]
        o += self.elems(keep)
        for p in self.pids:
            kw = next(r[0] for r in self.rows if r[2] == p)
            sec = {"*ELEMENT_SHELL": ["*SECTION_SHELL", "%10d%10d" % (p, 2), "%10.3f" % 0.1], "*ELEMENT_TSHELL": ["*SECTION_TSHELL", "%10d%10d" % (p, 2)]}.get(
                kw, ["*SECTION_SOLID", "%10d%10d" % (p, elform)])
            o += ["*PART", "part %d" % p, "%10d%10d%10d" % (p, p, p)] + sec + ["*MAT_ELASTIC", "%10d%10s%10s%10s" % (p, "7.85e-9", "2.1e5", "0.3")]
        return "\n".join(o + list(tail) + ["*END"]) + "\n"

    def elems(self, keep=lambda r: True):
        o = []
        for kw, e, p, c in self.rows:
            if not keep((kw, e, p, c)):
                continue
            rows = ["%8d%8d" % (e, p)] + ["".join("%8d" % x for x in c[k:k + 10]) for k in range(0, len(c), 10)]
            o += [kw] + ([rows[0] + rows[1]] if len(c) <= 8 else rows)
        return o

    def want(self, pid, way, angle=45.0):
        """그 방향의 면들(코너 절점의 묶음)"""
        return {f for f, n, both in self.faces[pid] if hits(n, way, angle, both)}


OPS = {"load": "loads:\n  - part: %s\n    mode: pressure\n    value: 10.0\n    direction: [%s]\n    angle: %s\n",
       "boundary": "boundaries:\n  - part: %s\n    dof: fixed\n    direction: [%s]\n    angle: %s\n",
       "rbe": "rbe:\n  - part: %s\n    type: rbe2\n    mode: spider\n    select: direction\n    direction: [%s]\n    angle: %s\n"}
NONE = {"load": "하중을 걸 면이 없어", "boundary": "구속할 면이 없어", "rbe": "묶을 면이 없어"}


def picked(path, corners):
    """산출이 고른 것 — 세그먼트(코너 묶음) · 절점 세트의 코너 절점 · 하중의 배율"""
    seg, node, sf, kw, k = set(), set(), None, "", 0
    for l in open(path):
        l = l.rstrip("\n")
        if l[:1] == "*":
            kw, k = l.split()[0], 0
        elif l[:1] != "$" and l.strip():
            k += 1
            if kw == "*SET_SEGMENT_TITLE" and k > 2:          # op 이 낸 세트(덱의 것은 제목이 없다)
                seg.add(frozenset(int(l[i:i + 10]) for i in range(0, 40, 10)) - {0})
            elif kw.startswith("*SET_NODE") and k > 2:
                node |= {int(x) for x in l.split()} & corners
            elif kw == "*LOAD_SEGMENT_SET" and k == 1:
                sf = float(l[20:30])
    return seg, node, sf


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="dirout_")
    o = os.path.join(d, "o.k")

    def go(op, text, pid=1, way=(0, 0, 1), angle=45.0, chain=False, body=None, inc=None):
        """(rc, 글, 산출의 자리 또는 None)"""
        for f in ("o.k", "i.k"):
            if os.path.exists(os.path.join(d, f)):
                os.remove(os.path.join(d, f))
        with open(os.path.join(d, "m.k"), "w") as f:
            f.write(text)
        if inc is not None:
            with open(os.path.join(d, "i.k"), "w") as f:
                f.write(inc)
        body = body or OPS[op] % (pid, ", ".join("%g" % v for v in way), angle)
        y = "base_model: m.k\noutput: o.k\noperations:\n  - type: %s\n" % op + "".join("    " + l + "\n" for l in body.splitlines()) if chain else \
            "model: m.k\noutput: o.k\n" + body
        with open(os.path.join(d, "c.yaml"), "w") as f:
            f.write(y)
        p = subprocess.run([b, "assemble" if chain else op, "c.yaml"], capture_output=True, text=True, timeout=300, cwd=d, encoding="utf-8", errors="replace")
        return p.returncode, p.stdout + p.stderr, o if os.path.exists(o) else None

    def right(op, D, r, pid, way, angle=45.0):
        """산출이 신탁과 같은가 — 맞는 면이 없으면 rc 1 · 까닭 · 산출 없음"""
        want = D.want(pid, way, angle)
        if not want:
            return r[0] == 1 and r[2] is None and any("[ERROR]" in l and NONE[op] in l and "출력 파일을 쓰지 않았습니다" in l for l in r[1].splitlines())
        if r[0] or not r[2]:
            return False
        corners = {n for f, _, _ in D.faces[pid] for n in f}
        seg, node, _ = picked(r[2], corners)
        return seg == want if op == "load" else node == {n for f in want for n in f}

    try:
        print("[A 요소 꼴마다 — 여덟 방향 · 세 op]")
        kinds = (("육면체", HEX, range(8), {}), ("육면체 · 거꾸로 적은 번호", HEX, (4, 5, 6, 7, 0, 1, 2, 3), {}), ("사면체", TET, (0, 1, 2, 3, 3, 3, 3, 3), {}),
                 ("사면체 · 거꾸로", TET, (0, 2, 1, 3, 3, 3, 3, 3), {}), ("쐐기", WEDGE, (0, 1, 2, 2, 3, 4, 5, 5), {}),
                 ("쐐기 · 사변형 면부터", WEDGE, (0, 1, 4, 3, 2, 2, 5, 5), {}), ("피라미드", PYR, (0, 1, 2, 3, 4, 4, 4, 4), {}),
                 ("10 절점 사면체", TET, range(4), {"mids": "tet10", "elform": 16}), ("20 절점 육면체", HEX, range(8), {"mids": "hex20", "elform": 23}),
                 ("두께 셸", HEX, range(8), {"kw": "*ELEMENT_TSHELL"}), ("두께 셸 쐐기", WEDGE, (0, 1, 2, 2, 3, 4, 5, 5), {"kw": "*ELEMENT_TSHELL"}))
        for name, body, order, kw in kinds:
            kw = dict(kw)
            ef = kw.pop("elform", 1)
            D = Deck()
            D.solid(1, body, list(order), **kw)
            for op in OPS:
                bad = [(w, r[0], r[1][-300:]) for w in WAYS for r in [go(op, D.text(elform=ef), way=w)] if not right(op, D, r, 1, w)]
                check("A %s · %s — 바깥 법선이 그 방향인 면만(맞는 면이 없으면 rc 1)" % (name, op), not bad, bad[:2])
        D = Deck()
        D.shell(1, [(0, 0, 0), (1, 0, 0.1), (1, 1, 0.1), (0, 1, 0)])
        D.shell(1, [(1, 1, 0.1), (1, 0, 0.1), (2, 0, 0.1)])           # 감김이 첫째와 반대인 세모
        for op in OPS:
            bad = [(w, r[0], r[1][-300:]) for w in WAYS for r in [go(op, D.text(), way=w)] if not right(op, D, r, 1, w)]
            check("A 셸(감김이 섞인 둘) · %s — 예전처럼 법선의 양쪽을 본다" % op, not bad, bad[:2])

        print("[B 섞인 파트 · 여러 요소]")
        D = Deck()
        D.solid(1, HEX, range(8))
        D.shell(1, [(5, 0, 3), (6, 0, 3), (6, 1, 3), (5, 1, 3)])
        for op in OPS:
            bad = [(w, r[0], r[1][-300:]) for w in ((0, 0, 1), (0, 0, -1), (1, 0, 0)) for r in [go(op, D.text(), way=w)] if not right(op, D, r, 1, w)]
            check("B 솔리드와 셸이 섞인 파트 · %s — 솔리드는 한쪽 · 셸은 양쪽" % op, not bad, bad[:2])
        D = Deck()                                                     # 2 × 1 × 2 막대 — 이웃과 절점을 나눠 쓴다(안쪽 면은 겉면이 아니다)
        ids = {(x, y, z): n for (x, y, z), n in zip([(x, y, z) for z in range(3) for y in range(2) for x in range(3)],
                                                    D.nodes([(x, y, z) for z in range(3) for y in range(2) for x in range(3)]))}
        for z in range(2):
            for x in range(2):
                c = [ids[x + a, b_, z + h] for h in (0, 1) for a, b_ in ((0, 0), (1, 0), (1, 1), (0, 1))]
                D.add(1, "*ELEMENT_SOLID", c if (x + z) % 2 else c[4:] + c[:4])       # 절반은 거꾸로 적은 번호
        at = {n: p for p, n in ids.items()}
        for ax in range(3):
            for end, s in ((0, -1.0), (max(p[ax] for p in ids), 1.0)):
                u, v = [a for a in range(3) if a != ax]
                for i in range(max(p[u] for p in ids)):
                    for j in range(max(p[v] for p in ids)):
                        f = frozenset(n for n, p in at.items() if p[ax] == end and p[u] in (i, i + 1) and p[v] in (j, j + 1))
                        D.faces.setdefault(1, []).append((f, [s if a == ax else 0.0 for a in range(3)], False))
        for op in OPS:
            bad = [(w, r[0], r[1][-300:]) for w in WAYS[:6] for c in (False, True) for r in [go(op, D.text(), way=w, chain=c)] if not right(op, D, r, 1, w)]
            check("B 번호 차례가 섞인 육면체 넷 · %s · 단독과 assemble — 한쪽 겉면만" % op, not bad, bad[:2])
        E = Deck()                                                     # 다른 파트가 윗면의 절점을 나눠 쓴다 — 이웃의 바깥(반대쪽)과 섞지 않는다
        a = E.solid(1, HEX, range(8))
        E.add(2, "*ELEMENT_SOLID", a[4:] + E.nodes([(0, 0, 2), (2, 0, 2), (2, 1, 2), (0, 1, 2)]))
        for op in OPS:
            bad = [(w, r[0], r[1][-300:]) for w in WAYS[:6] for r in [go(op, E.text(), way=w)] if not right(op, E, r, 1, w)]
            check("B 다른 파트와 절점을 나눠 쓰는 면 · %s — 제 파트의 바깥만 본다" % op, not bad, bad[:2])
        for hexfirst in (True, False):                                 # 육면체 윗면의 세모 절반에 사면체가 얹힌 파트 — 그 세모는 사면체의 면이라 바깥이 아래다
            E = Deck()
            a = E.nodes([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1), (0.6, 0.4, 1.8)])
            rows = [("*ELEMENT_SOLID", a[:8]), ("*ELEMENT_SOLID", [a[4], a[5], a[6]] + [a[8]] * 5)]
            for kw, c in rows if hexfirst else rows[::-1]:
                E.add(1, kw, c)
            box = [tuple(E.xyz[i - 1]) for i in a]
            for body in ((box[:8], HEX[1]), ([box[4], box[5], box[6], box[8]], TET[1])):
                at = {p: i for p, i in zip(box, a)}
                E.faces.setdefault(1, []).extend((frozenset(at[body[0][i]] for i in f), outward((body[0], None), f), False) for f in body[1])
            for op in OPS:
                bad = [(w, r[0], r[1][-300:]) for w in ((0, 0, 1), (0, 0, -1)) for r in [go(op, E.text(), way=w)] if not right(op, E, r, 1, w)]
                check("B 육면체 면의 세모 절반에 얹힌 사면체 · %s · %s 먼저 — 세모는 사면체의 바깥" % (op, "육면체" if hexfirst else "사면체"), not bad, bad[:2])
        for op in OPS:
            bad = []
            for w in WAYS[:6]:
                back = lambda r: r[1] > 2
                inc = "*KEYWORD\n" + "\n".join(D.elems(back)) + "\n*END\n"
                r = go(op, D.text(["*INCLUDE", "i.k"], keep=lambda r: r[1] <= 2), way=w, inc=inc)
                if not right(op, D, r, 1, w):
                    bad.append((w, r[0], r[1][-300:]))
            check("B 요소가 주 덱과 인클루드에 나뉜 파트 · %s — 같은 겉면" % op, not bad, bad[:2])

        print("[T select: tied 의 direction 도 같은 규칙]")
        segs = lambda sid, fs: ["*SET_SEGMENT", "%10d" % sid] + ["".join("%10d" % n for n in (list(f) + list(f)[-1:] * (4 - len(f)))) for f in fs]
        tie = lambda pid: ["*CONTACT_TIED_SURFACE_TO_SURFACE_ID", "%10d%-70s" % (5, "PID%d" % pid), "%10d%10d%10d%10d" % (71, 72, 0, 0), "%10.3f" % 0, "%10.1f" % 0]
        T = Deck()                                                     # 가운데 파트 1 이 위(파트 2) · 아래(파트 3) 둘에 묶인다 — 한 세트에 윗면과 밑면이 함께 있다
        a = T.solid(1, HEX, range(8))
        b2 = T.solid(2, HEX, range(8), shift=(0, 0, 1.2))
        b3 = T.solid(3, HEX, range(8), shift=(0, 0, -1.2))
        top, bot, tri = (a[4], a[7], a[6], a[5]), (a[0], a[1], a[2], a[3]), [(a[4], a[5], a[6]), (a[4], a[6], a[7])]
        T1 = segs(71, [top, bot]) + segs(72, [tuple(b2[:4]), tuple(b3[4:])]) + tie(1)
        for w, f in (((0, 0, 1), top), ((0, 0, -1), bot)):
            r = go("load", T.text(T1), body=OPS["load"] % (1, "%g, %g, %g" % w, 45.0) + "    select: tied\n")
            check("T 윗면과 밑면이 함께 든 tied 세트 · 방향 %s — 그쪽 면 하나(예전엔 둘 — 합이 0)" % (w,), r[0] == 0 and picked(r[2], set())[0] == {frozenset(f)}, r[:2])
        r = go("load", T.text(segs(71, tri) + segs(72, [tuple(b2[:4])]) + tie(1)), body=OPS["load"] % (1, "0, 0, 1", 45.0) + "    select: tied\n")
        check("T 사변형 면을 세모 둘로 나눠 적은 세그먼트도 바깥을 안다", r[0] == 0 and picked(r[2], set())[0] == {frozenset(t) for t in tri}, r[:2])
        r = go("load", T.text(segs(71, [(a[1], a[2], a[6], a[5])]) + segs(72, [tuple(b2[:4])]) + tie(1)), body=OPS["load"] % (1, "0, 0, 1", 45.0) + "    select: tied\n")
        check("T 다른 파트 쪽 면도 바깥이 반대면 「다른 파트 쪽에만」 이라고 하지 않는다", r[0] == 1 and r[2] is None and NONE["load"] in r[1] and "다른 파트 쪽에만" not in r[1], r[:2])
        L = Deck()                                                     # ㄴ자 파트 — 위로 어긋난 요소가 세모의 첫 절점만 나눠 쓴다. 그 요소의 바깥은 이 면의 바깥이 아니다
        l = L.nodes([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)])
        L.add(1, "*ELEMENT_SOLID", l)
        up = L.nodes([(2, 0, 1), (2, 1, 1), (1, 0, 2), (2, 0, 2), (2, 1, 2), (1, 1, 2)])
        L.add(1, "*ELEMENT_SOLID", [l[5], up[0], up[1], l[6]] + up[2:])
        l2 = L.solid(2, HEX, range(8), shift=(0, 0, 5))
        half = [(l[5], l[6], l[4]), (l[6], l[7], l[4])]
        for w, ok in (((0, 0, 1), True), ((0, 0, -1), False)):
            r = go("load", L.text(segs(71, half) + segs(72, [tuple(l2[:4])]) + tie(1)), body=OPS["load"] % (1, "%g, %g, %g" % w, 45.0) + "    select: tied\n")
            check("T 옆 요소가 세모의 첫 절점만 나눠 쓰는 ㄴ자 파트 · 방향 %s — 그 면을 가진 요소만 바깥을 말한다" % (w,),
                  (r[0] == 0 and picked(r[2], set())[0] == {frozenset(t) for t in half}) if ok else (r[0] == 1 and r[2] is None), r[:2])
        r = go("load", T.text(segs(71, tri) + segs(72, [tuple(b3[:4])]) + tie(1)), body=OPS["load"] % (1, "0, 0, -1", 45.0) + "    select: tied\n")
        check("T 부호를 거꾸로 적으면 rc 1 — 다른 파트 쪽에만 있다", r[0] == 1 and r[2] is None and "다른 파트 쪽에만" in r[1], r[:2])
        r = go("load", T.text(segs(71, [top]) + segs(72, [tuple(b2[:4])]) + tie(1)), body=OPS["load"] % (1, "1, 0, 0", 45.0) + "    select: tied\n")
        check("T 맞는 면이 어느 쪽에도 없으면 rc 1 — 면 수 · 방향", r[0] == 1 and r[2] is None and NONE["load"] in r[1] and "파트 1 쪽 면 1 개" in r[1] and "(1, 0, 0)" in r[1], r[:2])
        U = Deck()                                                     # 파트 1 의 요소 둘 — 하나는 주 덱 · 묶인 면을 가진 하나는 인클루드
        U.solid(1, HEX, range(8), shift=(5, 0, 0))
        u2 = U.solid(1, HEX, range(8))
        u3 = U.solid(2, HEX, range(8), shift=(0, 0, 1.2))
        inc = "*KEYWORD\n" + "\n".join(U.elems(lambda r: r[1] == 2)) + "\n*END\n"
        r = go("load", U.text(segs(71, [tuple(u2[4:])]) + segs(72, [tuple(u3[:4])]) + tie(1) + ["*INCLUDE", "i.k"], keep=lambda r: r[1] != 2), inc=inc,
               body=OPS["load"] % (1, "0, 0, 1", 45.0) + "    select: tied\n")
        check("T 묶인 면을 가진 요소가 인클루드에 있어도 제 파트의 면이다", r[0] == 0 and picked(r[2], set())[0] == {frozenset(u2[4:])}, r[:2])

        V = Deck()                                                     # 안쪽 면(제 파트의 요소가 양쪽에 있다) · 두께 0 인 응집 요소의 거꾸로 적은 세그먼트
        v = V.nodes([(x, y, z) for z in range(3) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))])
        V.add(1, "*ELEMENT_SOLID", v[:8])
        V.add(1, "*ELEMENT_SOLID", v[4:])
        v2 = V.solid(2, HEX, range(8), shift=(0, 0, 5))
        for w in ((0, 0, 1), (0, 0, -1)):
            r = go("load", V.text(segs(71, [v[4:8]]) + segs(72, [tuple(v2[:4])]) + tie(1)), body=OPS["load"] % (1, "%g, %g, %g" % w, 45.0) + "    select: tied\n")
            check("T 양쪽에 제 파트의 요소가 있는 안쪽 면 · 방향 %s — 바깥이 없어 양쪽을 본다" % (w,), r[0] == 0 and picked(r[2], set())[0] == {frozenset(v[4:8])}, r[:2])
        Z = Deck()
        z = Z.nodes([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)] * 2)
        Z.add(1, "*ELEMENT_SOLID", z)
        z2 = Z.solid(2, HEX, range(8), shift=(0, 0, 0.2))
        for w, ok in (((0, 0, 1), True), ((0, 0, -1), False)):
            r = go("load", Z.text(segs(71, [z[4:][::-1]]) + segs(72, [tuple(z2[:4])]) + tie(1), elform=19), body=OPS["load"] % (1, "%g, %g, %g" % w, 45.0) + "    select: tied\n")
            check("T 두께 0 인 응집 요소의 윗면을 거꾸로 감은 세그먼트 · 방향 %s — 요소 면의 바깥을 따른다" % (w,),
                  (r[0] == 0 and picked(r[2], set())[0] == {frozenset(z[4:])}) if ok else (r[0] == 1 and r[2] is None), r[:2])

        print("[W select: tied 의 감김 — 솔리드는 바깥 법선으로 맞춘다]")
        def rows(path):                                                # op 이 낸 세트의 면 — 적힌 차례 그대로
            out, kw, k = [], "", 0
            for l in open(path):
                kw, k = (l.split()[0], 0) if l[:1] == "*" else (kw, k + (l[:1] != "$" and bool(l.strip())))
                if kw == "*SET_SEGMENT_TITLE" and l[:1] not in "*$" and k > 2:
                    q = [int(l[i:i + 10]) for i in range(0, 40, 10)]
                    out.append(q[:3] if q[3] in (0, q[2]) else q)
            return out
        for name, body, order, kw in kinds:
            kw = dict(kw)
            ef = kw.pop("elform", 1)
            bad = []
            for back in (False, True):                                 # 면마다 한 바퀴 · 거꾸로 한 바퀴
                D = Deck()
                n = D.solid(1, body, list(order), **kw)
                far = D.solid(2, HEX, range(8), shift=(0, 0, 9))
                fs = [[n[i] for i in f] for f in body[1]]
                r = go("load", D.text(segs(71, [f[::-1] if back else f for f in fs]) + segs(72, [tuple(far[:4])]) + tie(1), elform=ef),
                       body="loads:\n  - part: 1\n    mode: normal_pressure\n    value: 10.0\n    select: tied\n")
                got = rows(r[2]) if r[2] else []
                want = {f: o for f, o, _ in D.faces[1]}
                off = [q for q in got if frozenset(q) not in want or dot(normal([D.xyz[i - 1] for i in q]), want[frozenset(q)]) <= 0]
                if r[0] or len(got) != len(fs) or off:
                    bad.append((back, r[0], got, off, r[1][-200:]))
            check("W %s — 어느 쪽으로 감아 적은 세그먼트든 바깥 법선으로 나간다" % name, not bad, bad)

        print("[C 각 · 힘 · 맞는 면이 없을 때]")
        D = Deck()
        D.solid(1, HEX, range(8))
        D.solid(2, HEX, range(8), shift=(9, 0, 0))
        Z = Deck()                                                     # 두께 0 인 응집 요소 — 위아래 면이 같은 자리다. 감김이 말하는 바깥을 따른다
        z = Z.nodes([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)] * 2)
        Z.add(1, "*ELEMENT_SOLID", z)
        for w, f in (((0, 0, 1), z[4:]), ((0, 0, -1), z[:4])):
            r = go("load", Z.text(elform=19), way=w)
            check("C 두께 0 인 응집 요소 · 방향 %s — 그쪽 면 하나" % (w,), r[0] == 0 and picked(r[2], set())[0] == {frozenset(f)}, r[:2])
        for ang in (10.0, 90.5, 180.0):
            r = go("load", D.text(), way=(0, 0, 1), angle=ang)
            check("C 각 %g° — 그 안의 면만(%d 개)" % (ang, len(D.want(1, (0, 0, 1), ang))), right("load", D, r, 1, (0, 0, 1), ang), r[:2])
        K = Deck()                                                     # 비스듬한 면이 방향과 정반대 — 반올림이 코사인을 -1 아래로 내려도 180° 는 겉면 전부다
        K.solid(1, ([(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)], TET[1]), (0, 1, 2, 3, 3, 3, 3, 3))
        r = go("load", K.text(), way=(-1, -1, -1), angle=180.0)
        check("C 각 180° · 비스듬한 면이 정반대 — 겉면 전부", right("load", K, r, 1, (-1, -1, -1), 180.0), r[:2])
        r = go("load", D.text(), body="loads:\n  - part: 1\n    mode: force\n    value: 8.0\n    direction: [0, 0, 1]\n")
        area = sum(abs(n[2]) for f, n, _ in D.faces[1] if f in D.want(1, (0, 0, 1)))
        sf = picked(r[2], set())[2] if r[2] else 0
        check("C 총 힘 8 — 그 면 하나의 비춘 넓이로 나눈다(예전엔 두 면이라 절반)", r[0] == 0 and abs(sf * area - 8.0) < 1e-3, (r[0], sf, area, r[1][-300:]))
        r = go("load", D.text(), body="loads:\n  - part: 1\n    mode: normal_pressure\n    value: 1.0\n")
        check("C normal_pressure 에 방향이 없으면 겉면 전부(그대로)", r[0] == 0 and len(picked(r[2], set())[0]) == 6, r[:2])
        for op in ("boundary", "rbe"):
            y = ("boundaries" if op == "boundary" else "rbe") + ":\n  - part: 1\n    select: all\n" + ("    dof: fixed\n" if op == "boundary" else "    type: rbe2\n    mode: spider\n")
            r = go(op, D.text(), body=y)
            check("C %s select: all 은 겉면 전부(그대로)" % op, r[0] == 0 and len(picked(r[2], set(range(1, 9)))[1]) == 8, r[:2])
        P = Deck()                                                     # 윗면이 없는 피라미드 — +z 10° 안에 면이 없고 -z 에는 밑면이 있다
        P.solid(1, PYR, (0, 1, 2, 3, 4, 4, 4, 4))
        P.solid(2, HEX, range(8), shift=(9, 0, 0))
        for op in OPS:
            for chain in (False, True):
                r = go(op, P.text(), way=(0, 0, 1), angle=10.0, chain=chain)
                err = " ".join(l for l in r[1].splitlines() if "[ERROR]" in l)
                check("C %s · %s — rc 1 · 산출 없음 · 겉면 수 · 방향 · 각 · 반대쪽 면 수를 말한다" % (op, "assemble" if chain else "단독"), r[0] == 1 and r[2] is None and
                      NONE[op] in err and "파트 1 의 겉면 5 개" in err and "(0, 0, 1)" in err and "10°" in err and "반대 방향에는 1 개" in err, r[:2])
        two = OPS["load"] % (2, "0, 0, 1", 45.0) + (OPS["load"] % (1, "0, 0, 1", 10.0)).split("\n", 1)[1]
        r = go("load", P.text(), body=two)
        check("C 항목 둘 가운데 하나만 면이 없어도 멈춘다", r[0] == 1 and r[2] is None and NONE["load"] in r[1], r[:2])
        S = Deck()
        S.shell(1, [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)])
        r = go("boundary", S.text(), way=(1, 0, 0))
        check("C 셸에 맞는 면이 없으면 반대쪽을 말하지 않는다(양쪽을 이미 봤다)", r[0] == 1 and NONE["boundary"] in r[1] and "반대 방향" not in r[1], r[:2])
        beam = D.text(["*PART", "beam", "%10d%10d%10d" % (5, 5, 1), "*SECTION_BEAM", "%10d%10d" % (5, 1), "%10.2f%10.2f" % (1, 1), "*ELEMENT_BEAM", "%8d%8d%8d%8d%8d" % (90, 5, 1, 9, 2)])
        for op in OPS:
            r = go(op, beam, pid=5)
            err = " ".join(l for l in r[1].splitlines() if "[ERROR]" in l)
            check("C 겉면이 없는 파트(빔) · %s — rc 1 · 산출 없음 · 까닭" % op, r[0] == 1 and r[2] is None and "파트 5 의 겉면을 찾지 못했다" in err and NONE[op] in err, r[:2])
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d (OK %d)" % (len(FAILS), N[0] - len(FAILS)))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % N[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
