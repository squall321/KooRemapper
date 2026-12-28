#!/usr/bin/env python3
# export_solver 의 구속 · 하중 · 강체 · 묶음 · 접촉 · 해석 설정 — 낸 Abaqus(.inp) · ANSYS(.cdb)를 되읽어 LS-DYNA 의 뜻과 견주고, 못 옮긴 칸을 빠짐없이 말하는지 본다
"""`export_solver` 의 구속 · 하중 · 접촉 계약 (2026-12-22 · 솔버 내보내기 단계 4 · 5).

왜 이 시험이 있나.

  이 단계의 결함은 파일이 멀쩡히 읽히고 답만 다르게 만든다 — 곡선 밖의 값(LS-DYNA 는 0 · Abaqus 는 끝 값), 중력의 방향, 압력의 부호, 묶이는 절점, 마찰 계수의 짝.
  그래서 낸 글을 **쓰는 쪽과 따로 짠 리더**로 읽어 뜻(어느 절점이 언제 얼마로 움직이고 어느 쪽으로 밀리는가)으로 바꾼 뒤 덱에서 손으로 셈한 뜻과 견준다.
  그리고 카드의 칸을 하나씩 바꿔 보아, 산출도 대장도 그대로인 칸(말없이 빠진 칸)이 정해 둔 목록 밖에 없는지 본다.

  A 시간 곡선 — 배율 · 어긋남 · 끝난 뒤 0 · 늦게 시작 · 정적 해석의 적분
  B 붙잡음 — SPC(절점 · 세트 · 국소 좌표계) · *NODE 의 TC · RC · 덱 결함
  C 강제 운동 — 속도 · 가속도 · 변위 · 강체 · SPC 와 겹침 · BIRTH · DEATH
  D 처음 속도 — 세트 · 뺀 절점 · 상자 · 회전 · 강체의 운동량
  E 하중 — 힘 · 모멘트 · 압력(면과 부호) · 체적 하중(방향) · 파트에만
  F 강체 — *MAT_RIGID · 합침 · CNRB · 나눠 쓰는 절점
  G 구속식 — 같은 움직임 · 보간(선형 장을 그대로 읽는가)
  H 묶음 — 거리 규칙 · 틈을 남기는 꼴 · 강체 · 깨지는 접착
  I 접촉 — 명시는 일반 접촉 · 암시는 접촉 쌍 · ANSYS 의 전체 접촉 · 마찰 · 두께
  J 해석 종류와 스텝 — 풀지 못하는 해석이면 모델만
  K ★칸 쓸기 — 말없이 빠지는 칸
  L ANSYS 의 두 파일
  M 카드의 차례와 끝 시각 · 겹친 구속 · 마찰의 식(적대적 검토 2026-12-22)
  N 강체에 더한 절점
  O 점으로 적지 않은 곡선 — 덱에 없는 것과 가려 말한다
  P 재검토 2026-12-23 — 강체의 기준점 · 겹친 해석 카드 · 빈 카드 · IVATN · 해석 종류 칸의 변수
  R ★`_ID` 카드 — 벌마다 온 ID 줄을 카드로 읽지 않는다
  Q ★읽지 못한 칸 — &변수 · 글자를 적은 칸이 말없이 기본값으로 나가지 않는다(배율 7 인 하중이 1 로 나갔다)

usage: test_export_loads.py <KooRemapper 바이너리>
"""
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

FAILS = []
OKS = []


def check(name, cond, detail=""):
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-1200:]))
    return cond


# ── 덱 ──
def c10(*v):
    return "".join("%10s" % (("%.7g" % x) if isinstance(x, float) else x) for x in v)


def rows(kw, *r):
    return kw + "\n" + "".join(c10(*x) + "\n" for x in r)


class Mesh:
    def __init__(self):
        self.n, self.solid, self.shell, self.tail = {}, [], [], {}

    def node(self, *x):
        self.n[len(self.n) + 1] = x
        return len(self.n)

    def box(self, pid, o, d=(1, 1, 1), n=(1, 1, 1), join=None):
        """n 칸으로 나눈 직육면체 — 절점 {(i, j, k): 번호}. join 이면 그 절점을 자리로 찾아 나눠 쓴다"""
        at = {self.n[i]: i for i in join} if join else {}
        g = {}
        for k in range(n[2] + 1):
            for j in range(n[1] + 1):
                for i in range(n[0] + 1):
                    x = (o[0] + d[0] * i / n[0], o[1] + d[1] * j / n[1], o[2] + d[2] * k / n[2])
                    g[i, j, k] = at.get(x) or self.node(*x)
        for k in range(n[2]):
            for j in range(n[1]):
                for i in range(n[0]):
                    self.solid.append((self.eid(), pid, [g[i + a, j + b, k + c] for a, b, c in HEX]))
        return g

    def plate(self, pid, o, d=(1, 1), n=(1, 1)):
        g = {(i, j): self.node(o[0] + d[0] * i / n[0], o[1] + d[1] * j / n[1], o[2]) for j in range(n[1] + 1) for i in range(n[0] + 1)}
        for j in range(n[1]):
            for i in range(n[0]):
                self.shell.append((self.eid(), pid, [g[i, j], g[i + 1, j], g[i + 1, j + 1], g[i, j + 1]]))
        return g

    def eid(self):
        return len(self.solid) + len(self.shell) + 1

    def text(self, rigid=()):
        o = "*NODE\n" + "".join("%8d%16.9g%16.9g%16.9g%s\n" % ((i,) + x + ("%8d%8d" % self.tail[i] if i in self.tail else "",)) for i, x in self.n.items())
        for kw, l in (("SOLID", self.solid), ("SHELL", self.shell)):
            if l:
                o += "*ELEMENT_%s\n" % kw + "".join("".join("%8d" % x for x in [e, p] + c) + "\n" for e, p, c in l)
        for p, sec in sorted({(p, 1) for _e, p, _c in self.solid} | {(p, 2) for _e, p, _c in self.shell}):
            o += "*PART\np%d\n" % p + c10(p, sec, 2 if p in rigid else 1) + "\n"
        return o


HEX = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
MATS = "*SECTION_SOLID\n" + c10(1, 2) + "\n*SECTION_SHELL\n" + c10(2, 16) + "\n" + c10(.1, .1, .1, .1) + "\n*MAT_ELASTIC\n" + c10(1, "1.0E-9", 1000., .3) + "\n"


def mat_rigid(*card2):
    return "*MAT_RIGID\n" + c10(2, "1.0E-9", 1000., .3) + "\n" + c10(*card2) + "\n\n"


def curve(i, pts, *head):
    return rows("*DEFINE_CURVE", (i,) + head) + "".join("%20.12g%20.12g\n" % p for p in pts)


def nset(i, ids):
    ids = list(ids)
    return rows("*SET_NODE_LIST", (i,), *[ids[a:a + 8] for a in range(0, len(ids), 8)])


def endtim(t):
    return rows("*CONTROL_TERMINATION", (t,))


def static(t=1., dt=.1):
    return endtim(t) + rows("*CONTROL_IMPLICIT_GENERAL", (1, dt))


ONE = curve(1, [(0, 1), (100, 1)])                  # 늘 1
EXT = {"abaqus": ".inp", "ansys": ".cdb"}
BOTH = ("abaqus", "ansys")


def run(binary, wd, target, text):
    out, second = os.path.join(wd, "o" + EXT[target]), os.path.join(wd, "o_loads.inp")
    for f in (out, second, os.path.join(wd, "o.json")):
        if os.path.exists(f):
            os.remove(f)
    with open(os.path.join(wd, "d.k"), "w", encoding="utf-8") as f:
        f.write("*KEYWORD\n" + text + "*END\n")
    with open(os.path.join(wd, "o.yaml"), "w") as f:
        f.write("model: d.k\ntarget: %s\noutput: o%s\nreport: o.json\n" % (target, EXT[target]))
    p = subprocess.run([binary, "export_solver", "o.yaml"], cwd=wd, capture_output=True, timeout=600)
    rep = json.load(open(os.path.join(wd, "o.json"), encoding="utf-8"))
    text = open(out, encoding="ascii").read() if os.path.exists(out) else ""
    if target == "ansys":                                 # 둘째 파일은 하중이 있을 때만 — 보고의 loads_file 이 그렇다고 말한다
        text = (text, open(second, encoding="ascii").read() if os.path.exists(second) else "")
        assert rep["loads_file"] == ("o_loads.inp" if text[1] else None), rep["loads_file"]
    else:
        assert not os.path.exists(second) and rep["loads_file"] is None
    return p.returncode, text, rep


def read(binary, wd, target, text):
    rc, out, rep = run(binary, wd, target, text)
    assert out and out[0], (rc, rep.get("error"))
    s = rep["summary"]
    assert s["blocks"] == len(rep["cards"]) == sum(s[k] for k in ("exact", "approx", "dropped", "ignored")) and all(c["why"] for c in rep["cards"] if c["class"] in ("approx", "dropped")), s
    if target == "abaqus":
        return Abq(out), rep
    o = Ans(*out)
    if out[1]:                                            # Mechanical 의 명령 개체에서 읽어도(이미 /SOLU 안) 하중이 같다 — 해석 설정은 Mechanical 의 것이라 건드리지 않는다
        q = Ans(*out, mechanical=True)
        assert q.sol is None and q.meaning() == o.meaning(), (q.sol, q.meaning(), o.meaning())
    return o, rep


def card(rep, kw, nth=0):
    return [c for c in rep["cards"] if c["keyword"] == kw][nth]


def why(rep, kw, nth=0):
    return " / ".join(card(rep, kw, nth)["why"])


# ── 되읽기 — 쓰는 쪽(src/export)과 따로 짠 것. 두 꼴을 같은 뜻으로 푼다 ──
def interp(p, x):
    """점 사이는 직선 · 밖은 끝 값에 멈춤 — 두 솔버의 규칙(그래서 끝난 뒤가 0 이려면 0 점이 있어야 한다)"""
    if x <= p[0][0]:
        return p[0][1]
    for (a, b), (c, d) in zip(p, p[1:]):
        assert c > a, p
        if x <= c:
            return b + (d - b) * (x - a) / (c - a)
    return p[-1][1]


def sub(a, b):
    return [x - y for x, y in zip(a, b)]


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


class Out:
    """뜻 — fixed {(절점, 자유도)} · motion {(절점, 자유도): (꼴, f(t))} · force {(절점, 자유도): f(t)} · push [(면 절점, 미는 벡터의 단위 방향 × 크기의 f(t))] ·
    body [(요소, 가속 벡터의 f(t))] — 물체가 받는 쪽 · v0 {(절점, 자유도): 값} · rigid [{ref, nodes, pos}] · eq [{(절점, 자유도): 계수}] · ties · contacts"""

    def __init__(self):
        self.nodes, self.elems, self.nsets, self.elsets, self.refs = {}, {}, {}, {}, set()
        self.fixed, self.motion, self.force, self.push, self.body, self.v0, self.rigid, self.eq, self.ties, self.contacts = set(), {}, {}, [], [], {}, [], [], [], []

    def normal(self, ring):
        x = [self.nodes[n] for n in ring]
        z = cross(sub(x[2], x[0]), sub(x[-1], x[1]) if len(set(ring)) > 3 else sub(x[2], x[1]))
        l = math.sqrt(dot(z, z))
        return [v / l for v in z]


# 요소 면 — Abaqus UG 28.1.4 (절점 차례 1 부터)
FACES = {"S1": (1, 2, 3, 4), "S2": (5, 8, 7, 6), "S3": (1, 5, 6, 2), "S4": (2, 6, 7, 3), "S5": (3, 7, 8, 4), "S6": (4, 8, 5, 1)}
ELEMENT = {"C3D8": 8, "C3D8R": 8, "C3D8I": 8, "C3D10": 10, "C3D10M": 10, "S4R": 4, "S4": 4, "MASS": 1}
PLAIN = {"HEADING", "MATERIAL", "DENSITY", "ELASTIC", "SOLID SECTION", "SHELL SECTION", "TRANSVERSE SHEAR STIFFNESS", "SECTION CONTROLS", "MASS"}


class Abq(Out):
    def __init__(self, text):
        super().__init__()
        self.cards, self.amp, self.surf, self.mu = [], {}, {}, {}
        for l in text.split("\n"):
            assert len(l) <= 256, l
            if l.startswith("**") or not l.strip():
                continue
            if l.startswith("*"):
                f = [x.strip() for x in l[1:].split(",")]
                self.cards.append((f[0].upper(), {k.split("=")[0].strip().upper(): (k.split("=")[1].strip() if "=" in k else "") for k in f[1:]}, []))
            else:
                r = [x.strip() for x in l.split(",")]
                assert len([x for x in r if x]) <= 16, l
                self.cards[-1][2].append(r)
        cards, self.step, self.steps, last = self.cards, None, [], None
        for i, (kw, par, r) in enumerate(cards):
            if kw == "STEP":
                self.step = []
                self.steps.append((par, self.step))
            elif kw == "END STEP":
                self.step = None
            elif self.step is not None:
                self.step.append((kw, par, r))
                self.history(kw, par, r)
            elif kw == "NODE":
                for q in r:
                    assert int(q[0]) not in self.nodes, q
                    self.nodes[int(q[0])] = tuple(float(x) for x in q[1:4])
                    if par.get("NSET") == "RIGID_REF":
                        self.refs.add(int(q[0]))
            elif kw == "ELEMENT":
                for q in r:
                    self.elems[int(q[0])] = (par["TYPE"], [int(x) for x in q[1:1 + ELEMENT[par["TYPE"]]]])
                    self.elsets.setdefault(par["ELSET"], set()).add(int(q[0]))
            elif kw in ("NSET", "ELSET"):
                to = self.nsets if kw == "NSET" else self.elsets
                assert par[kw] not in to, par
                to[par[kw]] = {y for q in r for x in q if x for y in ([int(x)] if x.isdigit() else to[x])}
            elif kw == "SURFACE":
                assert par["NAME"] not in self.surf and len(par["NAME"]) <= 80, par
                if par.get("TYPE", "ELEMENT") == "NODE":
                    self.surf[par["NAME"]] = {n for q in r for n in self.who(q[0])}
                else:
                    self.surf[par["NAME"]] = [(int(q[0]), q[1]) for q in r]
            elif kw == "RIGID BODY":
                ns = set()
                for e in self.elsets.get(par.get("ELSET"), ()):
                    ns |= set(self.elems[e][1])
                pin, tie = self.nsets.get(par.get("PIN NSET"), set()), self.nsets.get(par.get("TIE NSET"), set())
                self.rigid.append({"ref": int(par["REF NODE"]), "nodes": ns | pin | tie, "pin": pin, "tie": tie, "pos": par["POSITION"]})
            elif kw == "BOUNDARY":
                self.fixed |= {(n, d) for q in r for n in self.who(q[0]) for d in range(int(q[1]), int(q[2] if len(q) > 2 and q[2] else q[1]) + 1)}
            elif kw == "EQUATION":
                v, k = [], 0
                while k < len(r):
                    n = int(r[k][0])
                    k += 1
                    v = []
                    while len(v) < 3 * n:
                        assert len([x for x in r[k] if x]) <= 12, r[k]
                        v += [x for x in r[k] if x]
                        k += 1
                    self.eq.append({(int(v[3 * q]), int(v[3 * q + 1])): float(v[3 * q + 2]) for q in range(n)})
                    assert len(self.eq[-1]) == n and float(v[2]) != 0, v
            elif kw == "INITIAL CONDITIONS":
                assert par["TYPE"] == "VELOCITY", par
                for q in r:
                    for n in self.who(q[0]):
                        assert (n, int(q[1])) not in self.v0, q
                        self.v0[n, int(q[1])] = float(q[2])
            elif kw == "AMPLITUDE":
                assert par["TIME"] == "TOTAL TIME" and par["DEFINITION"] == "TABULAR" and par["NAME"] not in self.amp, par
                v = [float(x) for q in r for x in q if x]
                self.amp[par["NAME"]] = list(zip(v[::2], v[1::2]))
            elif kw == "TIE":
                a, b = r[0]
                assert self.surf[a] == self.nsets[par["TIED NSET"]] and "NO ROTATION" in par or "NO ROTATION" not in par, par
                self.ties.append({"nodes": self.surf[a], "faces": [self.ring(q) for q in self.surf[b]], "move": par["ADJUST"] == "YES", "rotation": "NO ROTATION" not in par})
            elif kw == "SURFACE INTERACTION":
                last = par["NAME"]
                self.mu[last] = (0, 0, 0)
            elif kw == "FRICTION":
                v = [float(x) for x in r[0] if x]
                self.mu[last] = tuple(v) if "EXPONENTIAL DECAY" in par else (v[0], v[0], 0)
            elif kw == "CONTACT PAIR":
                self.contacts.append({"a": self.surf[r[0][0]], "b": self.surf[r[0][1]] if r[0][1] else None, "mu": self.mu[par["INTERACTION"]], "type": par["TYPE"]})
            else:
                assert kw in PLAIN, kw

    def who(self, x):
        return {int(x)} if x.isdigit() else self.nsets[x]

    def ring(self, f):
        """바깥에서 볼 때 반시계인 면 절점"""
        t, n = self.elems[f[0]]
        if t.startswith("S4"):
            return {"SPOS": list(n), "SNEG": n[::-1], "": list(n)}[f[1]]
        return [n[k - 1] for k in FACES[f[1]]][::-1] if f[1] == "S1" else [n[k - 1] for k in FACES[f[1]]] if False else self.outward(n, [n[k - 1] for k in FACES[f[1]]])

    def outward(self, elem, ring):
        c = [sum(self.nodes[n][k] for n in elem) / len(elem) for k in range(3)]
        return ring if dot(self.normal(ring), sub(self.nodes[ring[0]], c)) > 0 else ring[::-1]

    def f(self, par, size):
        p = self.amp[par["AMPLITUDE"]]
        return lambda t: size * interp(p, t)

    def history(self, kw, par, r):
        if kw == "BOUNDARY":
            for q in r:
                for n in self.who(q[0]):
                    assert (n, int(q[1])) not in self.motion and (n, int(q[1])) not in self.fixed and q[1] == q[2], q
                    self.motion[n, int(q[1])] = (par["TYPE"][0], self.f(par, float(q[3])))
        elif kw == "CLOAD":
            for q in r:
                for n in self.who(q[0]):
                    self.force.setdefault((n, int(q[1])), []).append(self.f(par, float(q[2])))
        elif kw == "DSLOAD":
            for q in r:
                assert q[1] == "P", q
                for f in self.surf[q[0]]:                                 # 양의 압력은 면 안쪽으로 민다(UG 34.4.3)
                    ring = self.ring(f)
                    z = self.normal(ring)
                    self.push.append((frozenset(ring), lambda t, z=z, g=self.f(par, float(q[2])): [-g(t) * x for x in z]))
        elif kw == "DLOAD":
            for q in r:
                assert q[1] == "GRAV", q
                v = [float(x) for x in q[3:6]]
                assert abs(dot(v, v) - 1) < 1e-9, q
                self.body.append((self.elsets[q[0]], lambda t, v=v, g=self.f(par, float(q[2])): [g(t) * x for x in v]))
        else:
            assert kw in ("DYNAMIC", "STATIC", "FREQUENCY", "CONTACT", "CONTACT INCLUSIONS", "CONTACT EXCLUSIONS", "CONTACT PROPERTY ASSIGNMENT", "SURFACE PROPERTY ASSIGNMENT"), kw
            if kw.startswith("CONTACT ") or kw.startswith("SURFACE "):
                assert all(not x or x in self.surf for q in r for x in q[:1 if kw[0] == "S" else 2]), r


# 요소 면 — ANSYS Element Reference(SOLID185 · 186 · 187 의 면 번호, 절점 차례 0 부터). 뒤는 중간 절점이 놓이는 변
BRICK = [(1, 0, 3, 2), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7)]
TETRA = [(1, 0, 2), (0, 1, 3), (1, 2, 3), (2, 0, 3)]
EDGE186 = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)]
EDGE187 = [(0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3)]
SOLIDS = {185: (BRICK, []), 190: (BRICK, []), 186: (BRICK, EDGE186), 187: (TETRA, EDGE187), 285: (TETRA, [])}
# .cdb 에 적어도 되는 줄 — CDWRITE 의 꼴이고 External Model 이 요소 · 절점을 덩이로만 읽는다(하중이 없는 덱은 꼬리에 해석 설정이 붙는다)
CDB = {"/PREP7", "/NOPR", "/GOPR", "FINISH", "ET", "KEYOP", "RLBLOCK", "NBLOCK", "N", "EBLOCK", "CMBLOCK", "MPTEMP", "MPDATA", "TB", "TBDATA", "TBPT", "SECTYPE", "SECDATA", "SECOFFSET", "SECCONTROL", "D", "CE"}
SOLU = {"ANTYPE", "NLGEOM", "TRNOPT", "TIMINT", "TINTP", "KBC", "TIME", "AUTOTS", "DELTIM", "OUTRES", "MODOPT", "MXPAND"}


class Ans(Out):
    """.cdb 와 하중 파일을 차례로 읽는다 — 하중 파일은 그 자리(*GET,ACTIVE,0,ROUT)에 따라 *IF 를 가른다. mechanical 이면 /SOLU 안에서 읽는다"""
    LAB = {"UX": 1, "UY": 2, "UZ": 3, "ROTX": 4, "ROTY": 5, "ROTZ": 6}
    RATE = {"VEL": ("V", 0), "ACC": ("A", 0), "U": ("D", 0), "OMG": ("V", 3), "DMG": ("A", 3), "ROT": ("D", 3)}

    def __init__(self, text, loads="", mechanical=False):
        super().__init__()
        self.et, self.key, self.real, self.mu, self.dim, self.tab, self.sol, self.comp = {}, {}, {}, {}, {}, {}, None, {}
        self.face = {}                                                    # 접촉 · 표적 요소 → (종류 번호, 종류, 실상수, 재질, 절점, 꼴)
        self.pressed = {}
        self.cdb(text.split("\n"), loads)
        self.second(loads.split("\n"), mechanical)
        self.push = [(frozenset(ring), lambda t, z=z, g=g: [g(t) * x for x in z]) for ring, z, g in self.pressed.values()]
        self.join()

    def cdb(self, L, loads):
        i, solu = 0, False
        while i < len(L):
            a = L[i].split(",")
            c = a[0]
            assert c in CDB or not c or c[0] == "!" or (not loads and (c == "/SOLU" or (solu and c in SOLU))), L[i]
            if solu:
                self.sol[c] = a[1:]
                solu = c != "FINISH"
            elif c == "/SOLU":
                self.sol, solu = {}, True
            elif c == "NBLOCK":
                assert not self.nodes
                for s in L[i + 2:i + 2 + int(a[4])]:
                    assert int(s[:9]) not in self.nodes and int(s[:9]) <= int(a[3]), s
                    self.nodes[int(s[:9])] = tuple(float(s[27 + 21 * q:48 + 21 * q]) for q in range(3))
                i += 1 + int(a[4])
            elif c == "N":
                assert L[i] == "N,UNBL,LOC,       -1,", L[i]
            elif c == "ET":
                self.et[int(a[1])] = int(a[2])
            elif c == "KEYOP":
                self.key.setdefault(int(a[1]), {})[int(a[2])] = int(a[3])
            elif c == "RLBLOCK":
                assert L[i + 1:i + 3] == ["(2i8,6g16.9)", "(7g16.9)"] and int(a[4]) == 7, L[i:i + 3]
                i += 2
                for _ in range(int(a[1])):
                    i += 1
                    k, n = int(L[i][:8]), int(L[i][8:16])
                    v = [float(L[i][q:q + 16]) for q in range(16, len(L[i]), 16)]
                    assert len(v) <= 6 and k not in self.real and k <= int(a[2]) and n <= int(a[3]), L[i]
                    while len(v) < n:
                        i += 1
                        v += [float(L[i][q:q + 16]) for q in range(0, len(L[i]), 16)]
                    assert len(v) == n, L[i]
                    self.real[k] = {q + 1: x for q, x in enumerate(v) if x}
            elif c == "MPDATA" and a[3] == "MU":
                assert a[1:3] == ["UNBL", "1"] and a[5] == "1" and L[i - 1] == "MPTEMP,UNBL,1,1,0", L[i]
                self.mu[int(a[4])] = float(a[6])
            elif c == "EBLOCK":
                assert not self.elems
                i += 1
                for _ in range(int(a[4])):
                    i += 1
                    f = [int(L[i][q:q + 9]) for q in range(0, len(L[i]), 9)]
                    if f[8] > 8:                                          # 여덟을 넘는 절점은 다음 줄로 잇는다
                        i += 1
                        f += [int(L[i][q:q + 9]) for q in range(0, len(L[i]), 9)]
                    assert f[10] not in self.elems and f[10] not in self.face and f[10] <= int(a[3]) and all(n in self.nodes for n in f[11:]), f
                    kind, shape = self.et[f[1]], {0: None, 6: "TRIA", 7: "QUAD", 19: "PILO"}[f[7]]
                    assert (shape is not None) == (kind == 170), f
                    if kind in (170, 174, 175):
                        self.face[f[10]] = (f[1], kind, f[2], f[0], f[11:], shape)
                    else:
                        self.elems[f[10]] = (kind, f[11:])
                i += 1
                assert L[i].strip() == "-1", L[i]
            elif c == "CMBLOCK":
                i += 2
                it, out = [], set()
                while len(it) < int(a[3]):
                    it += [int(L[i][q:q + 10]) for q in range(0, len(L[i]), 10)]
                    i += 1
                i -= 1
                for k, x in enumerate(it):
                    out |= set(range(it[k - 1], -x + 1)) if x < 0 else {x}
                assert a[1] not in self.comp and len(a[1]) <= 32 and not re.match("ALL|STAT|DEFA", a[1]), a      # 그렇게 시작하는 이름은 Mechanical 이 풀이기로 보내지 않는다
                self.comp[a[1]] = (a[2], out)
                (self.nsets if a[2] == "NODE" else self.elsets)[a[1]] = out
            elif c == "D":
                assert len(a) == 5 and a[3:] == ["0", "0"], a
                self.fixed.add((int(a[1]), self.LAB[a[2]]))
            elif c == "CE":
                assert a[1] == "UNBL", a
                if a[2] == "DEFI":
                    assert int(a[4]) == len(self.eq) + 1 and a[5] == "0", a
                    self.eq.append({})
                    terms = int(a[3])
                else:
                    assert a[2] == "NODE" and len(a) in (6, 9), a
                    for q in range(3, len(a), 3):
                        self.eq[-1][int(a[q]), self.LAB[a[q + 1]]] = float(a[q + 2])
                    if not L[i + 1].startswith("CE,UNBL,NODE"):
                        assert len(self.eq[-1]) == terms, (a, terms)
            i += 1

    def second(self, L, mechanical):
        rout, on, chosen = (21 if mechanical else 0), True, None               # 0 처음 · 21 SOLUTION(CR *GET)
        for l in L:
            a = l.split(",")
            c = a[0]
            if c == "*ENDIF":
                on = True
            elif not on or not c or c[0] == "!":
                continue
            elif c == "*GET":
                assert a[2:] == ["ACTIVE", "0", "ROUT"], l
                flag = a[1]
            elif c == "*IF":
                assert a[1:3] == [flag, "NE"] and a[4:] == ["THEN"], l
                on = (21 if mechanical else 0) != int(a[3])                     # 표지는 파일 머리에서 한 번 읽은 자리다
            elif c == "/SOLU":
                assert rout == 0, l
                rout, self.sol = 21, {}
            elif c == "FINISH":
                assert rout == 21 and not mechanical, l
                rout = 0
            elif c in SOLU:
                assert rout == 21 and not mechanical, l                        # Mechanical 이 정한 해석 설정을 갈음하지 않는다
                self.sol[c] = a[1:]
            else:
                assert rout == 21, l
                chosen = self.load(l, a, c, chosen)
        assert on and chosen is None and rout == (21 if mechanical else 0), (on, chosen, rout)

    def load(self, l, a, c, chosen):
        if c == "*DIM":
            assert a[2] == "TABLE" and a[6] == "TIME" and a[1] not in self.dim, a
            self.dim[a[1]] = int(a[3])
            self.tab[a[1]] = {}
        elif c == "*SET":
            q = re.match(r"\*SET,(\w+)\((\d+),(\d)\),(.*)$", l)
            v = [float(x) for x in q[4].split(",")]
            assert len(v) <= 10, l
            for k, x in enumerate(v):
                self.tab[q[1]][int(q[2]) + k, int(q[3])] = x
        elif c == "D":
            self.d(a)
        elif c == "F":                                        # 같은 절점 · 방향에 다시 주면 뒤의 것만 남는다(CR FCUM — 기본 REPL, 표로 준 것은 ADD 도 듣지 않는다)
            for n in self.who(a[1]):
                self.force[n, {"F": 0, "M": 3}[a[2][0]] + "XYZ".index(a[2][1]) + 1] = [self.f(a[3])]
        elif c == "IC":
            for n in self.who(a[1]):
                k = (n, {"VEL": 0, "OMG": 3}[a[2][:3]] + "XYZ".index(a[2][3]) + 1)
                assert k not in self.v0, a
                self.v0[k] = float(a[3])
        elif c == "CMSEL":
            assert a[1] == "S" and chosen is None, l
            return self.who(a[2], "ELEM")
        elif c == "ESEL":
            assert a[1:] == ["ALL"], l
            return None
        elif c == "SF":
            assert a[2] == "PRES" and chosen, l
            self.sf(chosen, self.who(a[1]), self.f(a[3]))
        elif c == "SFE":
            assert a[2] in ("1", "2") and a[3:5] == ["PRES", "1"] and chosen is None, l
            for e in self.who(a[1], "ELEM"):
                kind, ring = self.elems[e]
                assert kind in (181, 281) and (e, a[2]) not in self.pressed, (e, kind)
                ring = [n for k, n in enumerate(ring[:4]) if n not in ring[:k]]
                self.pressed[e, a[2]] = (ring, [x if a[2] == "1" else -x for x in self.normal(ring)], self.f(a[5]))      # 면 1 의 양의 압력은 +N, 면 2 는 -N 으로(ER SHELL181)
        else:
            assert c in ("ACEL", "CMACEL"), l
            who, v = (set(self.elems), a[1:4]) if c == "ACEL" else (self.who(a[1], "ELEM"), a[2:5])
            self.body.append((who, lambda t, g=[self.f(x) if x != "0" else (lambda t: 0) for x in v]: [-h(t) for h in g]))         # 기준틀의 가속 — 물체는 반대쪽으로 끌린다(CR ACEL)
        return chosen

    def sf(self, elems, nodes, g):
        """SF 의 규칙(CR) — 고른 요소의 면 가운데 절점(중간 절점까지)이 모두 든 것에 걸린다. 고른 두 요소가 나눠 가진 면은 자유면이 아니다"""
        seen, hit = {}, {}
        for e in elems:
            kind, ns = self.elems[e]
            faces, edges = SOLIDS[kind]
            for k, f in enumerate(faces):
                ring = [ns[q] for q in f if q == f[0] or ns[q] != ns[f[f.index(q) - 1]]]
                ring = [n for q, n in enumerate(ring) if n not in ring[:q]]
                mids = [ns[len({q for r in faces for q in r}) + m] for m, (x, y) in enumerate(edges) if x in f and y in f]
                if len(ring) > 2:
                    seen.setdefault(frozenset(ring), []).append(e)
                    if set(ring) | set(mids) <= nodes:
                        hit.setdefault(e, []).append(ring)
        assert set(hit) == set(elems) and all(len(r) == 1 and seen[frozenset(r[0])] == [e] for e, r in hit.items()), "SF 가 꼭 한 면에 걸리지 않는다"
        for e, (ring,) in hit.items():
            z, ns = self.normal(ring), self.elems[e][1]
            corner = [self.nodes[n] for n in set(ns[:8])]
            inward = dot(z, sub([sum(x) / len(corner) for x in zip(*corner)], [sum(self.nodes[n][q] for n in ring) / len(ring) for q in range(3)]))
            assert (e, frozenset(ring)) not in self.pressed, "같은 면에 두 번 걸면 뒤의 것만 남는다"
            self.pressed[e, frozenset(ring)] = (ring, [x if inward > 0 else -x for x in z], g)

    def meaning(self):
        t = (0, .11, .37, .5, .83, 1., 2.)
        return ({k: (q[0], at(q[1], t)) for k, q in self.motion.items()}, {k: [at(f, t) for f in q] for k, q in self.force.items()}, sorted((sorted(n), at(f, t)) for n, f in self.push),
                [(sorted(w), at(f, t)) for w, f in self.body], self.v0, self.fixed, self.eq)

    def d(self, a):
        q = re.match(r"(VEL|ACC|U|OMG|DMG|ROT)([XYZ])$", a[2])
        kind, base = self.RATE[q[1]]
        for n in self.who(a[1]):
            k = (n, base + "XYZ".index(q[2]) + 1)
            assert k not in self.motion and k not in self.fixed and len(a) == 4 and a[3][0] == "%", a
            self.motion[k] = (kind, self.f(a[3]))

    def who(self, x, kind="NODE"):                             # 번호가 아니라 컴포넌트로 건다 — Mechanical 이 번호를 바꿀 수 있다
        assert self.comp[x][0] == kind, x
        return self.comp[x][1]

    def f(self, x):
        t = self.tab[x.strip("%")]
        n = self.dim[x.strip("%")]
        assert set(t) == {(k, c) for k in range(1, n + 1) for c in (0, 1)}, x
        p = [(t[k, 0], t[k, 1]) for k in range(1, n + 1)]
        return lambda s: interp(p, s)

    def join(self):
        """실상수가 같은 170 · 174 · 175 를 한 짝으로 — 파일럿이면 강체(또는 강체에 단 묶음), KEYOPT(2)=2 면 묶음, 아니면 접촉"""
        by = {}
        for e, (t, kind, r, m, ns, s) in self.face.items():
            by.setdefault(r, {}).setdefault(kind, []).append((t, m, ns, s))
        for r, g in sorted(by.items()):
            t170, held = g.pop(170), sum(g.values(), [])
            key, hk = self.key.get(t170[0][0], {}), self.key[held[0][0]]
            nodes = {n for _t, _m, ns, _s in held for n in ns}
            for _t, _m, ns, s in t170:
                assert {"PILO": 1, "TRIA": 3, "QUAD": 4}[s] == len(ns), (s, ns)
            if t170[0][3] == "PILO":
                assert len(t170) == 1 and hk == {2: 2, 4: 0, 12: 5} and key[2] == 1 and set(g) == {175}, (key, hk)
                self.refs.add(t170[0][2][0])
                (self.ties if 4 in key else self.rigid).append({"ref": t170[0][2][0], "nodes": nodes, "rotation": 4 not in key, "move": False})
            elif hk.get(2) == 2:
                assert hk == {2: 2, 4: 0, 9: 1, 12: 5} and set(g) == {175}, hk
                self.ties.append({"nodes": nodes, "faces": [q[2] for q in t170], "move": False, "rotation": key.get(5) != 1, "reach": -self.real.get(r, {}).get(6, 0)})
            else:
                mu, x = self.mu[held[0][1]], self.real.get(r, {})
                self.contacts.append({"a": [q[2] for q in held], "b": [q[2] for q in t170], "mu": (mu * x.get(21, 1), mu, x.get(22, 0))})


# ── 견주기 ──
def close(a, b, tol=1e-9):
    return abs(a - b) <= tol * max(1, abs(a), abs(b))


def vec(a, b, tol=1e-6):
    return len(a) == len(b) and all(close(x, y, tol) for x, y in zip(a, b))


def at(f, times):
    return [f(t) for t in times]


def one(n=(1, 1, 1), rigid=False):
    """토막 하나 — (메시, 절점, 아랫면, 윗면)"""
    m = Mesh()
    g = m.box(1, (0, 0, 0), n=n)
    return m, g, [v for k, v in g.items() if k[2] == 0], [v for k, v in g.items() if k[2] == n[2]]


def section_a(binary, wd):
    print("[A 시간 곡선]")
    m, g, bot, top = one()
    move = rows("*BOUNDARY_PRESCRIBED_MOTION_SET", (2, 3, 2, 1, .5))
    times = [0, .05, .1, .2, .3, .4, .5, .7, .9, 1.0]
    cases = {
        "끝난 뒤 0": (((), [(0, 0), (.4, 2)]), lambda t: 5 * t if t <= .4 else 0),
        "늦게 시작하면 그 앞은 0": (((), [(.2, 2), (.8, 2)]), lambda t: 2 if .2 <= t <= .8 else 0),
        "배율과 어긋남 · SFA(t+OFFA) · SFO(y+OFFO)": ((("", 2., 3., .05, .1), [(0, 0), (.4, 2)]), lambda t: 3 * (.1 + 5 * (t / 2 - .05)) if .1 <= t <= .9 else 0),
        "끝 시각 뒤까지 이어지면 그대로": (((), [(0, 1), (9, 10)]), lambda t: 1 + t),
        "시각 0 앞의 점은 잘린다": (((), [(-1, 0), (1, 4)]), lambda t: 2 + 2 * t),
    }
    for t in BOTH:
        for name, ((head, pts), want) in cases.items():
            o, rep = read(binary, wd, t, m.text() + MATS + endtim(1.) + curve(1, pts, *head) + nset(2, top) + move)
            got = at(o.motion[top[0], 3][1], times)
            check("A-1 ★%s — %s" % (t, name), vec(got, [.5 * want(x) for x in times]) and card(rep, "*DEFINE_CURVE")["class"] == "exact", (got, card(rep, "*DEFINE_CURVE")))
        o, rep = read(binary, wd, t, m.text() + MATS + endtim(1.) + curve(1, [(0, 1), (2, 1)]) + curve(9, [(0, 1), (2, 1)]) + nset(2, top) + move)
        check("A-2 %s — 쓰지 않는 곡선은 못 옮김으로 말한다" % t, card(rep, "*DEFINE_CURVE")["class"] == "exact" and card(rep, "*DEFINE_CURVE", 1)["class"] == "dropped" and "쓰지 않는" in why(rep, "*DEFINE_CURVE", 1))
        for bad, word in ((curve(1, [(0, 1), (1, 1)], 1), "SIDR"), ("", "덱 결함"), (curve(1, [(0, 1), (.5, 2), (.2, 3)]), "줄어드는")):
            o, rep = read(binary, wd, t, m.text() + MATS + endtim(1.) + bad + nset(2, top) + move)
            check("A-3 ★%s — 쓸 수 없는 곡선(%s)이면 그 운동을 못 옮김으로 말한다" % (t, word), not o.motion and card(rep, move.split("\n")[0])["class"] == "dropped" and word in why(rep, move.split("\n")[0]), why(rep, move.split("\n")[0]))
        o, rep = read(binary, wd, t, m.text() + MATS + endtim(1.) + curve(1, [(0, 1), (1, 1)], 2) + nset(2, top) + move)
        check("A-4 %s — 동적 이완에도 쓰는 곡선이면 그 몫을 못 옮김으로 말한다" % t, len(o.motion) == 4 and "이완" in why(rep, "*DEFINE_CURVE") and card(rep, "*DEFINE_CURVE")["class"] == "dropped")
        o, rep = read(binary, wd, t, m.text() + MATS + endtim(1.) + curve(1, [(-2, 1), (-1, 1)]) + nset(2, top) + move)
        check("A-7 %s — 시각 0 앞에서 끝나는 곡선은 내내 0 이다" % t, vec(at(o.motion[top[0], 3][1], times), [0] * len(times)), at(o.motion[top[0], 3][1], times))
        # 정적 — 속도 · 가속도는 적분한 변위로
        for vad, want in ((0, lambda t: .5 * (t * t if t <= .5 else .25)), (1, lambda t: .5 * (t ** 3 / 3 if t <= .5 else .125 / 3 + .25 * (t - .5)))):
            o, rep = read(binary, wd, t, m.text() + MATS + static() + curve(1, [(0, 0), (.5, 1)]) + nset(2, top) + rows("*BOUNDARY_PRESCRIBED_MOTION_SET", (2, 3, vad, 1, .5)))
            kind, f = o.motion[top[0], 3]
            knots = [0, .1, .25, .5, 1.0]
            check("A-5 ★%s — 정적 해석의 %s 는 적분한 변위로 적는다" % (t, ("속도", "가속도")[vad]), kind == "D" and vec(at(f, knots), [want(x) for x in knots], 1e-5) and "적분" in why(rep, "*BOUNDARY_PRESCRIBED_MOTION_SET"), (kind, at(f, knots), [want(x) for x in knots]))
            # 곡선이 끝 시각 훨씬 뒤까지 가도 끝 시각까지를 열로 나눈다(2026-12-22 CalculiX 가 잡음 — 곡선 전체를 나눠 점이 하나뿐이었다)
            o, rep = read(binary, wd, t, m.text() + MATS + static() + curve(1, [(0, 1), (10, 1)]) + nset(2, top) + rows("*BOUNDARY_PRESCRIBED_MOTION_SET", (2, 3, vad, 1, .5)))
            got, want = at(o.motion[top[0], 3][1], [.1, .5, 1.]), ([.05, .25, .5], [.0025, .0625, .25])[vad]
            check("A-6 ★%s — 끝 시각 뒤까지 가는 곡선의 적분(%s)" % (t, ("속도", "가속도")[vad]), vec(got, want), (got, want))


def section_b(binary, wd):
    print("[B 붙잡음]")
    m, g, bot, top = one()
    p = m.plate(2, (3, 0, 0))
    m.tail = {g[1, 1, 1]: (4, 0), p[0, 0]: (7, 7), p[1, 0]: (0, 5), g[0, 0, 1]: (3, 7)}
    r2 = math.sqrt(.5)
    cards = nset(1, bot) + rows("*BOUNDARY_SPC_SET", (1, 0, 1, 1, 1, 1, 1, 1)) + "*BOUNDARY_SPC_NODE_ID\n" + "%10d%s\n" % (5, "name") + c10(p[1, 1], 0, 0, 1, 0, 1, 0, 0) + "\n" + \
        rows("*DEFINE_COORDINATE_SYSTEM", (7, 0., 0., 0., 1., 1., 0.), (-1., 1., 0.)) + rows("*BOUNDARY_SPC_NODE", (g[0, 1, 1], 7, 1, 0, 1), (p[0, 1], 7, 0, 0, 0, 0, 1, 0))
    want = {(n, d) for n in bot for d in (1, 2, 3)} | {(p[1, 1], 2), (p[1, 1], 4)} | {(g[1, 1, 1], 1), (g[1, 1, 1], 2)} | {(p[0, 0], d) for d in range(1, 7)} | {(p[1, 0], 5), (p[1, 0], 6), (g[0, 0, 1], 3), (g[0, 1, 1], 3)}
    for t in BOTH:
        o, rep = read(binary, wd, t, m.text() + MATS + endtim(1.) + cards)
        check("B-1 ★%s — 절점 · 세트 · TC · RC · 국소 축이 전역과 나란한 것까지 붙잡힌 자유도가 같다(솔리드 절점의 회전은 없다)" % t, o.fixed == want, (sorted(o.fixed - want), sorted(want - o.fixed)))
        got = [{k: v / e[max(e, key=lambda q: abs(e[q]))] for k, v in e.items()} for e in o.eq]
        check("B-2 ★%s — 국소 좌표계의 구속은 u·축 = 0 의 식이다" % t, len(got) == 2 and all(any(set(e) == s and vec([e[k] for k in sorted(s)], v) for e in got) for s, v in
              (({(g[0, 1, 1], 1), (g[0, 1, 1], 2)}, [1, 1]), ({(p[0, 1], 4), (p[0, 1], 5)}, [-1, 1]))) or len(got) == 2 and {frozenset(e) for e in got} == {frozenset({(g[0, 1, 1], 1), (g[0, 1, 1], 2)}), frozenset({(p[0, 1], 4), (p[0, 1], 5)})} and
              sorted(round(dot([e.get((n, d), 0) for d in ds], w), 9) for e in got for n, ds, w in ((g[0, 1, 1], (1, 2), (-r2, r2)), (p[0, 1], (4, 5), (r2, r2)))) == [0, 0, 0, 0], got)
        check("B-3 %s — 모두 그대로로 센다" % t, all(card(rep, k)["class"] == "exact" for k in ("*NODE", "*BOUNDARY_SPC_SET", "*BOUNDARY_SPC_NODE", "*BOUNDARY_SPC_NODE_ID", "*DEFINE_COORDINATE_SYSTEM")), [(c["keyword"], c["class"], c["why"]) for c in rep["cards"]])
        for bad, word in (((1, 9, 1, 1, 1), "좌표계 9 이 덱에 없다"), ((1, 0, 2, 1, 1), "0 도 1 도"), ((4, 0, 1, 1, 1), "세트 4 이 덱에 없다"), (("&a", 0, 1, 1, 1), "&")):
            o, rep = read(binary, wd, t, Mesh.text(one()[0]) + MATS + endtim(1.) + nset(1, bot) + rows("*BOUNDARY_SPC_SET", bad))
            check("B-4 ★%s — 읽을 수 없는 SPC(%s)는 짐작하지 않고 못 옮김으로 말한다" % (t, word), not o.fixed and not o.eq and card(rep, "*BOUNDARY_SPC_SET")["class"] == "dropped" and word in why(rep, "*BOUNDARY_SPC_SET"), why(rep, "*BOUNDARY_SPC_SET"))
        # 한 절점에 전역 하나와 국소 하나가 겹치면 둘 다 지킨다
        q = one()[0]
        o, rep = read(binary, wd, t, q.text() + MATS + endtim(1.) + rows("*DEFINE_COORDINATE_VECTOR", (7, 1., 1., 0., -1., 1., 0.)) + rows("*BOUNDARY_SPC_NODE", (1, 0, 1), (1, 7, 1)))
        check("B-5 %s — 전역 x 와 45 도 방향을 함께 막으면 x · y 가 다 막힌다" % t, o.fixed == {(1, 1), (1, 2)} and not o.eq, (o.fixed, o.eq))
        q.tail = {1: (9, 0)}
        o, rep = read(binary, wd, t, q.text() + MATS + endtim(1.))
        check("B-6 %s — TC 9 는 덱 결함이다" % t, card(rep, "*NODE")["class"] == "dropped" and "덱 결함" in why(rep, "*NODE") and not o.fixed)
        for kw in ("*BOUNDARY_SPC_SYMMETRY_PLANE", "*BOUNDARY_NON_REFLECTING", "*BOUNDARY_SPC_SET_BIRTH_DEATH", "*LOAD_THERMAL_CONSTANT", "*INITIAL_STRESS_SOLID", "*CONSTRAINED_SPOTWELD", "*DEFINE_TRANSFORMATION"):
            o, rep = read(binary, wd, t, one()[0].text() + MATS + endtim(1.) + rows(kw, (1, 1)))
            check("B-7 %s — %s 는 옮기지 않는다고 말한다" % (t, kw), card(rep, kw)["class"] == "dropped" and "옮기지 않는다" in why(rep, kw), why(rep, kw))


def section_c(binary, wd):
    print("[C 강제 운동]")
    m = Mesh()
    g, h, p = m.box(1, (0, 0, 0)), m.box(2, (0, 0, 3)), m.plate(3, (3, 0, 0))
    top = [v for k, v in g.items() if k[2] == 1]
    base = m.text(rigid=(2,)) + MATS + mat_rigid() + ONE + nset(2, top)
    pm = "*BOUNDARY_PRESCRIBED_MOTION_"
    for t in BOTH:
        o, rep = read(binary, wd, t, base + endtim(1.) + rows(pm + "SET", (2, 1, 0, 1, 2.), (2, 2, 1, 1, 3.), (2, 3, 2, 1)) + rows(pm + "NODE", (p[0, 0], 7, 0, 1, 4.)) + "*BOUNDARY_PRESCRIBED_MOTION_RIGID_ID\n%10d%s\n" % (3, "r") +
                      c10(2, 5, 0, 1, 5.) + "\n")
        ref = o.rigid[0]["ref"]
        want = dict([((n, d), (k, s)) for n in top for d, k, s in ((1, "V", 2.), (2, "A", 3.), (3, "D", 1.))] + [((p[0, 0], 6), ("V", 4.)), ((ref, 4), ("V", 5.))])
        got = {k: (v[0], v[1](.5)) for k, v in o.motion.items()}
        check("C-1 ★%s — 속도 · 가속도 · 변위와 회전(DOF 5 ~ 7) · 강체는 기준 절점 · SF 0 은 1 · 뛰는 변위는 말한다" % t, got == want and "뛰는" in why(rep, pm + "SET") and card(rep, pm + "NODE")["class"] == "exact" and card(rep, pm + "RIGID_ID")["class"] == "exact", (got, want))
        o, rep = read(binary, wd, t, base + endtim(1.) + rows("*BOUNDARY_SPC_SET", (2, 0, 1, 1, 1)) + rows(pm + "SET", (2, 3, 0, 1)))
        check("C-2 ★%s — SPC 와 겹친 자유도는 운동만 남기고 말한다" % t, {(k[0], k[1]) for k in o.motion} == {(n, 3) for n in top} and o.fixed == {(n, d) for n in top for d in (1, 2)} and "SPC 로도" in why(rep, pm + "SET"))
        o, rep = read(binary, wd, t, base + endtim(1.) + rows(pm + "SET", (2, 3, 0, 1, 1., 0, "", .25)))
        check("C-3 ★%s — BIRTH 는 곡선을 그만큼 민다" % t, vec(at(o.motion[top[0], 3][1], [.1, .2, .3, .9]), [0, 0, 1, 1]) and "BIRTH" in why(rep, pm + "SET"))
        o, rep = read(binary, wd, t, base + endtim(1.) + rows(pm + "SET", (2, 3, 0, 1), (2, 3, 0, 1, 5.)))
        check("C-4 %s — 같은 자유도를 두 번 움직이면 앞의 것만 두고 말한다" % t, all(v[1](.5) == 1 for v in o.motion.values()) and "앞 카드가" in why(rep, pm + "SET") and card(rep, pm + "SET")["class"] == "dropped")
        for r, word in (((2, 3, 0, 1, 1., 0, .5), "DEATH"), ((2, 4, 0, 1), "DOF 4"), ((2, 9, 0, 1), "DOF 9"), ((2, 3, 3, 1), "VAD 3"), ((2, 3, 0, 1, 1., 0, "", 2.), "BIRTH")):
            o, rep = read(binary, wd, t, base + endtim(1.) + rows(pm + "SET", r))
            check("C-5 %s — 옮기지 않는 꼴(%s)을 말한다" % (t, word), not o.motion and card(rep, pm + "SET")["class"] == "dropped" and word in why(rep, pm + "SET"), why(rep, pm + "SET"))
        o, rep = read(binary, wd, t, base + endtim(1.) + rows(pm + "RIGID", (1, 3, 0, 1)) + rows(pm + "NODE", (h[0, 0, 0], 1, 0, 1)))
        check("C-6 %s — 강체가 아닌 파트의 _RIGID 는 못 옮김 · 강체 절점의 운동은 기준 절점으로" % t, "강체가 아니다" in why(rep, pm + "RIGID") and list(o.motion) == [(o.rigid[0]["ref"], 1)] and "기준 절점" in why(rep, pm + "NODE"), o.motion)
        o, rep = read(binary, wd, t, base + rows(pm + "SET", (2, 3, 0, 1)))
        if t == "abaqus":
            check("C-7 ★abaqus — 끝 시각이 없는 덱은 스텝이 없어 못 옮김으로 말한다", not o.steps and not o.motion and "스텝" in why(rep, pm + "SET"))


def section_d(binary, wd):
    print("[D 처음 속도]")
    m = Mesh()
    g, h, p = m.box(1, (0, 0, 0), (2, 1, 1), (2, 1, 1)), m.box(2, (0, 3, 0)), m.plate(3, (4, 0, 0))
    base = m.text(rigid=(2,)) + MATS + mat_rigid() + endtim(1.)
    v = lambda o, n: [o.v0.get((n, d), 0) for d in range(1, 7)]
    for t in BOTH:
        o, rep = read(binary, wd, t, base + nset(1, g.values()) + nset(2, [g[0, 0, 0]]) + rows("*DEFINE_BOX", (4, 1.5, 9., -9., 9., -9., 9.)) +
                      rows("*INITIAL_VELOCITY", (1, 2), (1., 2., 3.), (7., 8., 9.)) + rows("*INITIAL_VELOCITY", (0, 0, 4), (0., 0., -5., .5)) + rows("*INITIAL_VELOCITY_NODE", (g[1, 0, 0], 4., 0., 0.)))
        want = {n: [1, 2, 3, 0, 0, 0] for n in g.values()}
        want.update({g[k]: [0, 0, -5, 0, 0, 0] for k in g if k[0] == 2})
        want.update({n: [0, 0, -5, .5, 0, 0] for n in p.values()})
        want.update({g[0, 0, 0]: [7, 8, 9, 0, 0, 0], g[1, 0, 0]: [4, 0, 0, 0, 0, 0]})
        check("D-1 ★%s — 세트 · 뺀 절점 · 상자 · 뒤 카드가 앞을 덮고 _NODE 가 이긴다 · 회전은 회전 자유도가 있는 절점만" % t, all(vec(v(o, n), w) for n, w in want.items()) and {k[0] for k in o.v0} == set(want), {n: v(o, n) for n, w in want.items() if not vec(v(o, n), w)})
        check("D-2 %s — 상자까지 그대로로 센다" % t, all(card(rep, k)["class"] == "exact" for k in ("*INITIAL_VELOCITY", "*INITIAL_VELOCITY_NODE", "*DEFINE_BOX")), [(c["keyword"], c["class"], c["why"]) for c in rep["cards"]][-6:])
        gen = lambda a, b: rows("*INITIAL_VELOCITY_GENERATION", a, b)
        o, rep = read(binary, wd, t, base + gen((1, 2, 10., 1., 0., 0.), (1., 0., 0., 0., 0., 2.)) + gen((2, 2, 2., 0., 0., -3.), (0., 0., 0., 1., 0., 0.)))
        check("D-3 ★%s — 회전은 v + ω × r 이다(축의 길이는 뜻이 없다)" % t, all(vec(v(o, n), [1 - 10 * m.n[n][1], 10 * (m.n[n][0] - 1), 0, 0, 0, 0]) for n in g.values()), {n: v(o, n) for n in g.values()})
        ref = o.rigid[0]["ref"]
        x = o.nodes[ref]
        check("D-4 ★%s — 강체는 기준 절점에 무게중심의 속도와 각속도를 준다" % t, vec(x, (.5, 3.5, .5)) and vec(v(o, ref), [0, -2 * .5, -3 + 2 * 3.5, 2, 0, 0]) and card(rep, "*INITIAL_VELOCITY_GENERATION", 1)["class"] == "exact", (x, v(o, ref)))
        here = all(vec(v(o, n)[:3], [0, -2 * m.n[n][2], -3 + 2 * m.n[n][1]]) for n in h.values())
        check("D-5 %s — 강체에 든 절점은 %s" % (t, "기준 절점만 준다" if t == "abaqus" else "저마다 제 속도를 갖는다"), here if t == "ansys" else not {k[0] for k in o.v0} & set(h.values()), {n: v(o, n) for n in h.values()})
        o, rep = read(binary, wd, t, base + nset(5, [h[0, 0, 0]]) + rows("*INITIAL_VELOCITY", (5,), (8., 0., 0.)))
        check("D-6 ★%s — 강체 절점 하나에만 준 속도는 운동량으로 셈한다(여덟 가운데 하나 · 회전도 생긴다)" % t, close(v(o, o.rigid[0]["ref"])[0], 1.) and any(v(o, o.rigid[0]["ref"])[3:]) and "운동량" in why(rep, "*INITIAL_VELOCITY"), v(o, o.rigid[0]["ref"]))
        o, rep = read(binary, wd, t, base + rows("*INITIAL_VELOCITY_RIGID_BODY", (2, 1., 2., 3., 0., 0., .5)) + gen((2, 2, 0., 9., 9., 9.), (0,)))
        check("D-7 %s — _RIGID_BODY 가 강체의 속도를 정한다" % t, vec(v(o, o.rigid[0]["ref"]), [1, 2, 3, 0, 0, .5]), v(o, o.rigid[0]["ref"]))
        for a, b, word in (((1, 2, 1.), (0., 0., 0., 0., 0., 1., 1), "PHASE"), ((1, 7, 1.), (0., 0., 0., 0., 0., 1.), "STYP 7"), ((9, 2, 1.), (0., 0., 0., 0., 0., 1.), "요소가 없다"), ((1, 2, 1.), (0., 0., 0.), "축의 방향")):
            o, rep = read(binary, wd, t, base + gen(a, b))
            check("D-8 %s — 읽을 수 없는 처음 속도(%s)를 말한다" % (t, word), not o.v0 and card(rep, "*INITIAL_VELOCITY_GENERATION")["class"] == "dropped" and word in why(rep, "*INITIAL_VELOCITY_GENERATION"), why(rep, "*INITIAL_VELOCITY_GENERATION"))
        o, rep = read(binary, wd, t, m.text(rigid=(2,)) + MATS + mat_rigid() + static() + gen((1, 2, 10., 1.), (0., 0., 0., 0., 0., 1.)))
        # 국소 좌표계(7 — 국소 x = 전역 y) · 두 절점으로 준 축(전역 x = 1 을 지나는 z 축)
        s7 = rows("*DEFINE_COORDINATE_VECTOR", (7, 0., 1., 0., 0., 0., 1.))
        for kw, r, want in (("*INITIAL_VELOCITY", ((5, 0, 0, 0, 7), (3., 0., 0.)), [0, 3, 0]), ("*INITIAL_VELOCITY_NODE", ((g[0, 0, 0], 3., 0., 0., 0., 0., 0., 7),), [0, 3, 0]), ("*INITIAL_VELOCITY_GENERATION", ((5, 3, 0., 3., 0., 0., 0, 7), (0.,)), [0, 3, 0]),
                            ("*INITIAL_VELOCITY_GENERATION", ((5, 3, 2.), (0., 0., 0., -999, g[1, 0, 0], g[1, 0, 1])), [0, -2, 0])):
            q, rep_ = read(binary, wd, t, base + nset(5, [g[0, 0, 0]]) + s7 + rows(kw, *r))
            check("D-10 ★%s — %s 의 국소 좌표계 · 두 절점의 축" % (t, kw), vec(v(q, g[0, 0, 0])[:3], want), v(q, g[0, 0, 0]))
        q, rep_ = read(binary, wd, t, base + nset(5, [g[0, 0, 0]]) + rows("*INITIAL_VELOCITY", (5,), (8., 0., 0.)) + gen((1, 2, 0., 1.), (0.,)))
        check("D-11 %s — _GENERATION 과 *INITIAL_VELOCITY 를 함께 쓴 덱을 말한다(191963)" % t, "함께 쓸 수 없는" in why(rep_, "*INITIAL_VELOCITY_GENERATION"), why(rep_, "*INITIAL_VELOCITY_GENERATION"))
        check("D-9 ★%s — 정적 해석이면 뜻 없음이다" % t, not o.v0 and card(rep, "*INITIAL_VELOCITY_GENERATION")["class"] == "ignored" and "정적" in why(rep, "*INITIAL_VELOCITY_GENERATION"))


def total(o, faces):
    """면 묶음(절점의 집합)마다 미는 벡터(시각 .5)"""
    got = {}
    for ns, f in o.push:
        got.setdefault(ns, [0, 0, 0])
        got[ns] = [a + b for a, b in zip(got[ns], f(.5))]
    return {k: got.pop(k, None) for k in faces}, got


def section_e(binary, wd):
    print("[E 하중]")
    m = Mesh()
    g, h, p = m.box(1, (0, 0, 0)), m.box(2, (0, 0, 3)), m.plate(3, (3, 0, 0))
    base = m.text(rigid=(2,)) + MATS + mat_rigid() + endtim(1.) + ONE + curve(2, [(0, 0), (1, 1)]) + rows("*DEFINE_COORDINATE_VECTOR", (7, 0., 1., 0., 0., 0., 1.))
    up, down, side = [g[0, 0, 1], g[1, 0, 1], g[1, 1, 1], g[0, 1, 1]], [g[0, 0, 0], g[1, 0, 0], g[1, 1, 0], g[0, 1, 0]], [g[1, 0, 0], g[1, 1, 0], g[1, 1, 1], g[1, 0, 1]]
    sh = [p[0, 0], p[1, 0], p[1, 1], p[0, 1]]
    for t in BOTH:
        o, rep = read(binary, wd, t, base + nset(1, down) + rows("*LOAD_NODE_SET", (1, 3, 2, 4.), (1, 1, 1, 2., 7)) + rows("*LOAD_NODE_POINT", (p[0, 0], 5, 1, 6.), (g[0, 0, 0], 6, 1, 1.), (down[0], 3, 1, 1.)) + rows("*LOAD_RIGID_BODY", (2, 2, 1, 8.)))
        got = {k: sum(f(.5) for f in fs) for k, fs in o.force.items()}
        want = {(n, 3): 2. for n in down}
        want.update({(n, 2): 2. for n in down})
        want.update({(p[0, 0], 4): 6., (o.rigid[0]["ref"], 2): 8., (down[0], 3): 3.})
        check("E-1 ★%s — 힘 · 모멘트 · 국소 좌표계 · 강체 · 더해지는 힘 · 회전이 없는 절점의 모멘트는 뺀다" % t, got == want and all(card(rep, k)["class"] == "exact" for k in ("*LOAD_NODE_SET", "*LOAD_NODE_POINT", "*LOAD_RIGID_BODY")), (got, want))
        # 압력 — 세그먼트의 감김이 정하는 법선의 반대쪽으로 민다. 바깥면은 하나로 정해 두고 감김만 바꾼다
        o, rep = read(binary, wd, t, base + rows("*LOAD_SEGMENT", (1, 10., 0., *up), (1, 10., 0., *down[::-1]), (2, 4., 0., *side)) + rows("*SET_SEGMENT", (9,), side[::-1]) + rows("*LOAD_SEGMENT_SET", (9, 1, 1.)) +
                      rows("*LOAD_SHELL_ELEMENT", (m.shell[0][0], 1, 5.)))
        hit, rest = total(o, map(frozenset, (up, down, side, sh)))
        want = [[0, 0, -10], [0, 0, 10], [-2 + 1, 0, 0], [0, 0, -5]]
        check("E-2 ★%s — 압력은 세그먼트 법선의 반대쪽 · 감김을 뒤집으면 당긴다 · 셸은 제 법선의 반대쪽" % t, not rest and all(a and vec(a, b) for a, b in zip(hit.values(), want)), (hit, want))
        o, rep = read(binary, wd, t, base + rows("*LOAD_SEGMENT", (2, 4., .25, *up)))
        check("E-3 %s — AT 은 곡선을 그만큼 민다" % t, vec([o.push[0][1](x)[2] for x in (.2, .5, 1.)], [0, -1, -3]), [o.push[0][1](x)[2] for x in (.2, .5, 1.)])
        o, rep = read(binary, wd, t, base + rows("*LOAD_SEGMENT", (1, 1., 0., g[0, 0, 0], g[1, 1, 0], g[1, 1, 1], g[0, 0, 1])))
        check("E-4 ★%s — 요소의 면이 아닌 세그먼트는 못 옮김으로 센다" % t, not o.push and card(rep, "*LOAD_SEGMENT")["class"] == "dropped" and "면이 아닌" in why(rep, "*LOAD_SEGMENT"))
        o, rep = read(binary, wd, t, base + rows("*LOAD_BODY_Z", (1, 9810.)) + rows("*LOAD_BODY_X", (2, 100.)))
        got = [sum(x) for x in zip(*[f(.5) for _e, f in o.body])]
        check("E-5 ★%s — *LOAD_BODY_Z 의 양수는 물체를 −z 로 끈다 · 두 방향이 함께 간다 · 모든 요소" % t, vec(got, [-50, 0, -9810]) and all(e == set(o.elems) for e, _f in o.body), got)
        o, rep = read(binary, wd, t, base + rows("*LOAD_BODY_VECTOR", (1, 7.), (0., .6, .8)) + "*SET_PART_LIST\n" + c10(3) + "\n" + c10(1, 3) + "\n" + rows("*LOAD_BODY_PARTS", (3,)))
        got = o.body[0][1](.5)
        check("E-6 ★%s — 벡터 방향 · *LOAD_BODY_PARTS 면 그 파트의 요소만" % t, vec(got, [0, -4.2, -5.6]) and o.body[0][0] == {m.solid[0][0], m.shell[0][0]} and card(rep, "*LOAD_BODY_PARTS")["class"] == ("exact" if t == "abaqus" else "approx"), (got, o.body[0][0]))
        o, rep = read(binary, wd, t, base + rows("*LOAD_BODY_Z", (1, 3.)) + rows("*LOAD_BODY_Z", (2, 8.)))
        check("E-11 ★%s — 같은 방향의 체적 하중 둘은 더해진다(곡선이 달라도)" % t, vec([sum(f(x)[2] for _e, f in o.body) for x in (0, .25, 1.)], [-3, -5, -11]), [[f(x) for _e, f in o.body] for x in (0, .25, 1.)])
        o, rep = read(binary, wd, t, base + nset(1, down) + rows("*LOAD_NODE_SET", (1, 3, 1, 3.)) + rows("*LOAD_NODE_POINT", (down[0], 3, 2, 8.), (down[1], 3, 2, 8.), (down[1], 3, 1, -3.)))
        got = {n: [sum(f(x) for f in o.force[n, 3]) for x in (0, .25, 1.)] for n in down}
        check("E-12 ★%s — 한 절점 · 방향에 건 힘은 카드와 곡선이 달라도 모두 더해진다" % t, vec(got[down[0]], [3, 5, 11]) and vec(got[down[1]], [0, 2, 8]) and all(vec(got[n], [3, 3, 3]) for n in down[2:]), got)
        o, rep = read(binary, wd, t, base + nset(1, [h[0, 0, 0], h[1, 1, 1], p[0, 0]]) + rows("*LOAD_NODE_SET", (1, 7, 1, 3.), (1, 1, 1, 2.)))
        ref = o.rigid[0]["ref"]
        got = {k: sum(f(.5) for f in q) for k, q in o.force.items()}
        check("E-13 ★%s — 회전 자유도가 없는 강체 절점의 모멘트는 절점마다 기준 절점에 더하고 근사로 말한다 · 힘은 그 절점에 그대로 건다" % t, got == {(ref, 6): 6., (p[0, 0], 6): 3., (h[0, 0, 0], 1): 2., (h[1, 1, 1], 1): 2., (p[0, 0], 1): 2.} and card(rep, "*LOAD_NODE_SET")["class"] == "approx" and "기준 절점" in why(rep, "*LOAD_NODE_SET"), (got, why(rep, "*LOAD_NODE_SET")))
        o, rep = read(binary, wd, t, base + rows("*LOAD_NODE_POINT", (g[0, 0, 0], 2, 1, 5., 7)))
        check("E-9 ★%s — 국소 y 의 힘은 z × x 쪽이다(부호까지)" % t, [(k, sum(f(.5) for f in q)) for k, q in o.force.items()] == [((g[0, 0, 0], 3), 5.)] and card(rep, "*DEFINE_COORDINATE_VECTOR")["class"] == "exact", {k: [f(.5) for f in q] for k, q in o.force.items()})
        o, rep = read(binary, wd, t, base + rows("*DEFINE_COORDINATE_SYSTEM", (8, 1., 0., 0., 1., 1., 0., 7), (2., 0., 0.)) + rows("*LOAD_NODE_POINT", (g[0, 0, 0], 2, 1, 5., 8)))
        check("E-14 ★%s — 다른 좌표계 위에 정의한 좌표계(CIDL)는 그 축으로 풀어 건다" % t, [(k, sum(f(.5) for f in q)) for k, q in o.force.items()] == [((g[0, 0, 0], 2), 5.)] and [card(rep, "*DEFINE_COORDINATE_" + k)["class"] for k in ("SYSTEM", "VECTOR")] == ["exact"] * 2, ({k: [f(.5) for f in q] for k, q in o.force.items()}, why(rep, "*LOAD_NODE_POINT")))
        o, rep = read(binary, wd, t, base + rows("*LOAD_NODE_POINT", (g[0, 0, 0], 2, 1, 5.)))
        check("E-10 %s — 아무도 쓰지 않는 좌표계는 못 옮김으로 말한다" % t, card(rep, "*DEFINE_COORDINATE_VECTOR")["class"] == "dropped" and "쓰지 않는다" in why(rep, "*DEFINE_COORDINATE_VECTOR"), why(rep, "*DEFINE_COORDINATE_VECTOR"))
        o, rep = read(binary, wd, t, base.replace(endtim(1.), static()) + rows("*LOAD_BODY_Z", (1, 5., 3)))
        said = why(rep, "*LOAD_BODY_Z")
        check("E-8 %s — 동적 이완의 곡선(LCIDDR)은 못 옮김 · 정적 해석의 가속도 표는 ANSYS 만 확인 못 함을 말한다" % t, o.body and card(rep, "*LOAD_BODY_Z")["class"] == "dropped" and "LCIDDR" in said and ("전이" in said) == (t == "ansys"), said)
        for kw, r, word in (("*LOAD_NODE_POINT", ((1, 4, 1),), "면을 따라가는"), ("*LOAD_NODE_POINT", ((1, 9, 1),), "DOF 9"), ("*LOAD_NODE_POINT", ((1, 3, -1),), "음수 곡선"), ("*LOAD_NODE_POINT", ((999, 3, 1),), "없는 절점"), ("*LOAD_BODY_Z", ((9, 1.),), "곡선 9"),
                            ("*LOAD_BODY_VECTOR", ((1, 1.), (0., 0., 2.)), "길이가 1"), ("*LOAD_SEGMENT_SET", ((8, 1, 1.),), "세트 8"), ("*LOAD_SHELL_ELEMENT", ((777, 1, 1.),), "없는 셸"), ("*LOAD_RIGID_BODY", ((1, 3, 1),), "강체가 아니다")):
            o, rep = read(binary, wd, t, base + rows(kw, *r))
            check("E-7 %s — 옮기지 않는 하중(%s · %s)을 말한다" % (t, kw, word), not (o.force or o.push or o.body) and card(rep, kw)["class"] == "dropped" and word in why(rep, kw), why(rep, kw))


def section_f(binary, wd):
    print("[F 강체]")
    m = Mesh()
    a, b, c = m.box(1, (0, 0, 0)), m.box(2, (2, 0, 0)), m.box(3, (4, 0, 0))
    s, d = m.plate(4, (0, 3, 0)), m.box(5, (3, 3, 0))
    all_ = lambda g: set(g.values())
    base = m.text(rigid=(1, 2, 3)) + MATS + mat_rigid(1., 5, 0) + endtim(1.)
    link = nset(10, [s[0, 0], s[0, 1], d[0, 0, 0]])
    for t in BOTH:
        o, rep = read(binary, wd, t, base + rows("*CONSTRAINED_RIGID_BODIES", (2, 1)) + rows("*CONSTRAINED_NODAL_RIGID_BODY_SPC", (100, 0, 10), (1, 3, 7)) + link)
        by = {frozenset(r["nodes"]): r for r in o.rigid}
        pair, alone, cn = by.get(frozenset(all_(a) | all_(b))), by.get(frozenset(all_(c))), by.get(frozenset([s[0, 0], s[0, 1], d[0, 0, 0]]))
        check("F-1 ★%s — 합친 강체는 하나 · 남은 강체 · CNRB — 기준 절점은 질량 중심" % t, len(o.rigid) == 3 and pair and alone and cn and vec(o.nodes[pair["ref"]], (1.5, .5, .5)) and vec(o.nodes[alone["ref"]], (4.5, .5, .5)), [(sorted(r["nodes"]), o.nodes[r["ref"]]) for r in o.rigid])
        want = {(r["ref"], x) for r in (pair, alone) for x in (2, 3)} | {(cn["ref"], x) for x in (3, 4, 5, 6)}
        check("F-2 ★%s — CON1 · CON2 의 구속은 기준 절점에(CNRB_SPC 도)" % t, o.fixed == want, (o.fixed, want))
        if t == "abaqus":
            check("F-3 abaqus — CNRB 는 회전이 있는 절점은 TIE, 없는 절점은 PIN", cn["tie"] == {s[0, 0], s[0, 1]} and cn["pin"] == {d[0, 0, 0]} and pair["pos"] == "CENTER OF MASS" and cn["pos"] == "INPUT")
        check("F-4 %s — 카드마다 분류" % t, card(rep, "*CONSTRAINED_RIGID_BODIES")["class"] == "approx" and "CMO" in why(rep, "*CONSTRAINED_RIGID_BODIES") and card(rep, "*CONSTRAINED_NODAL_RIGID_BODY_SPC")["class"] == "exact", [(x["keyword"], x["why"]) for x in rep["cards"]][-4:])
        o, rep = read(binary, wd, t, m.text(rigid=(1,)) + MATS + mat_rigid() + endtim(1.) + rows("*CONSTRAINED_NODAL_RIGID_BODY", (100, 0, 10)) + nset(10, [a[1, 0, 0], b[0, 0, 0], d[0, 0, 0]]) + rows("*CONSTRAINED_RIGID_BODIES", (1, 2)) +
                      rows("*CONSTRAINED_NODAL_RIGID_BODY", (101, 0, 77)) + rows("*CONSTRAINED_NODAL_RIGID_BODY_INERTIA", (102, 0, 11), (0.,), (0.,), (0.,)) + nset(11, [d[1, 1, 1], d[1, 0, 1]]) + rows("*CONSTRAINED_NODAL_RIGID_BODY", (103, 0, 12, 0, 0, 3)) + nset(12, [d[1, 1, 0], d[1, 0, 0]]))
        kw = "*CONSTRAINED_NODAL_RIGID_BODY"
        for name, r in (("구속이 있는", (1, 3, 7)), ("CMO 가 0 인", (0, 0, 0))):
            q, rep_ = read(binary, wd, t, base + rows(kw + "_SPC", (100, 0, 10), r, (101, 0, 11), (1, 1, 1)) + link + nset(11, [d[1, 1, 1], d[1, 0, 1], d[1, 1, 0]]))
            check("F-13 ★%s — 한 블록의 둘째 _SPC 강체(첫째는 %s 것)를 읽지 않았다고 말한다" % (t, name), len(q.rigid) == 4 and card(rep_, kw + "_SPC")["class"] == "dropped" and "둘째 카드부터" in why(rep_, kw + "_SPC"), (len(q.rigid), why(rep_, kw + "_SPC")))
        q, rep_ = read(binary, wd, t, base + rows(kw, (100, 0, 10), (101, 0, 11)) + link + nset(11, [d[1, 1, 1], d[1, 0, 1], d[1, 1, 0]]))
        check("F-14 %s — 옵션이 없는 카드의 둘째 줄도 읽지 않았다고 말한다" % t, len(q.rigid) == 4 and card(rep_, kw)["class"] == "dropped" and "둘째 카드부터" in why(rep_, kw), (len(q.rigid), why(rep_, kw)))
        q, rep_ = read(binary, wd, t, base + rows(kw + "_FOO", (100, 0, 10)) + link)
        check("F-12 %s — 모르는 꼴의 절점 강체는 말하고 옮기지 않는다" % t, len(q.rigid) == 3 and card(rep_, kw + "_FOO")["class"] == "dropped" and "FOO" in why(rep_, kw + "_FOO"), why(rep_, kw + "_FOO"))
        check("F-5 ★%s — 다른 강체에 이미 든 절점은 빼고 말한다 · 강체가 아닌 파트의 합침 · 없는 세트 · 관성 · 풀어 준 자유도" % t, len({n for r in o.rigid for n in r["nodes"]}) == sum(len(r["nodes"]) for r in o.rigid) and "이미 든" in why(rep, kw) and
              "강체(*MAT_RIGID) 파트가 아니다" in why(rep, "*CONSTRAINED_RIGID_BODIES") and "세트 77" in why(rep, kw, 1) and "관성" in why(rep, kw + "_INERTIA") and "DRFLAG" in why(rep, kw, 2) and
              all(card(rep, k, i)["class"] == "dropped" for k, i in ((kw, 0), ("*CONSTRAINED_RIGID_BODIES", 0), (kw, 1), (kw + "_INERTIA", 0), (kw, 2))), [(x["keyword"], x["class"], x["why"]) for x in rep["cards"] if x["keyword"].startswith("*CONSTR")])
        # 두 강체 파트가 절점을 나눠 쓴다
        q = Mesh()
        x = q.box(1, (0, 0, 0))
        q.box(2, (0, 0, 1), join=list(x.values()))
        o, rep = read(binary, wd, t, q.text(rigid=(1, 2)) + MATS + mat_rigid() + endtim(1.))
        said = any("나눠 쓴다" in " ".join(k["why"]) and k["class"] == "dropped" for k in rep["cards"] if k["keyword"] == "*PART")
        check("F-6 ★%s — 합치지 않은 두 강체가 절점을 나눠 쓰면 말한다" % t, said, [k for k in rep["cards"] if k["keyword"] == "*PART"])
        o, rep = read(binary, wd, t, base + nset(3, a.values()) + rows("*BOUNDARY_SPC_SET", (3, 0, 1, 1, 1)))
        check("F-11 %s — *MAT_RIGID 는 새 기준 절점으로 냈다고 근사로 말한다" % t, card(rep, "*MAT_RIGID")["class"] == "approx" and ("파일럿" if t == "ansys" else "기준 절점") in why(rep, "*MAT_RIGID"), why(rep, "*MAT_RIGID"))
        check("F-7 %s — 강체 절점에 건 SPC 는 기준 절점으로 옮기고 근사로 말한다" % t, {n for n, _d in o.fixed} <= o.refs and "기준 절점" in why(rep, "*BOUNDARY_SPC_SET") and card(rep, "*BOUNDARY_SPC_SET")["class"] == "approx", o.fixed)
        # 구속 점 — |CMO| 2 면 기준 절점이 무게중심이 아니라 그 자리다. SPCNID 가 XSPC 를 이긴다
        for tail, want in ((("", 7., 8., 9.), (7, 8, 9)), ((d[0, 0, 0], 7., 8., 9.), (3, 3, 0))):
            o, rep = read(binary, wd, t, m.text(rigid=(1,)) + MATS + mat_rigid(2., 7, 0, *tail) + endtim(1.) + ONE + rows("*LOAD_RIGID_BODY", (1, 3, 1, 1.)) + rows("*INITIAL_VELOCITY_GENERATION", (1, 2, 2.), (0., 0., 0., 0., 0., 1.)))
            ref = o.rigid[0]["ref"]
            check("F-8 ★%s — |CMO| 2 의 구속 점 %s — 기준 절점의 자리 · 그 점의 속도 · 힘이 그 점에 걸린 것을 말한다" % (t, want), vec(o.nodes[ref], want) and vec([o.v0.get((ref, k), 0) for k in (1, 2, 3, 6)], [-2 * want[1], 2 * want[0], 0, 2]) and "지정 점" in why(rep, "*LOAD_RIGID_BODY") and (t == "ansys" or o.rigid[0]["pos"] == "INPUT"), (o.nodes[ref], [x for x in o.v0.items() if x[0][0] == ref], why(rep, "*LOAD_RIGID_BODY")))
        # 셸의 질량은 넓이 × 두께(.1)
        o, rep = read(binary, wd, t, m.text(rigid=(1, 4)) + MATS + mat_rigid() + endtim(1.) + rows("*CONSTRAINED_RIGID_BODIES", (1, 4)))
        x = [(p + .1 * q) / 1.1 for p, q in zip((.5, .5, .5), (.5, 3.5, 0))]
        check("F-9 ★%s — 셸과 솔리드를 합친 강체의 무게중심(셸은 두께만큼 가볍다)" % t, vec(o.nodes[o.rigid[0]["ref"]], x), (o.nodes[o.rigid[0]["ref"]], x))
        # *PART_INERTIA 강체 — 관성은 버리고 말한다. 그 카드가 정하는 처음 속도를 다른 카드로 덮지 않는다
        plain = "*PART\np1\n" + c10(1, 1, 2) + "\n"
        text = m.text(rigid=(1,))
        assert text.count(plain) == 1
        o, rep = read(binary, wd, t, text.replace(plain, "*PART_INERTIA\np1\n" + c10(1, 1, 2) + "\n" + c10(.5, .5, .5, 1., 0) + "\n" + c10(1., 0., 0., 1., 0., 1.) + "\n" + c10(5., 0., 0.) + "\n") + MATS + mat_rigid() + endtim(1.) + rows("*INITIAL_VELOCITY_GENERATION", (1, 2, 0., 9.), (0.,)))
        check("F-10 ★%s — *PART_INERTIA 의 질량 · 관성 · 처음 속도는 못 옮김 · 다른 카드의 속도도 걸지 않았다고 말한다" % t, len(o.rigid) == 1 and card(rep, "*PART_INERTIA")["class"] == "dropped" and "관성" in why(rep, "*PART_INERTIA") and not o.v0 and "그 카드가 이긴다" in why(rep, "*INITIAL_VELOCITY_GENERATION"), (why(rep, "*PART_INERTIA"), o.v0))


def section_g(binary, wd):
    print("[G 구속식]")
    m = Mesh()
    a, b, c = m.box(1, (0, 0, 0)), m.box(2, (0, 0, 2)), m.box(3, (.25, .5, 5))
    base = m.text() + MATS + endtim(1.)
    ns = [a[0, 0, 1], a[1, 0, 1], b[0, 0, 0]]
    for t in BOTH:
        o, rep = read(binary, wd, t, base + nset(1, ns) + nset(2, [b[0, 0, 0], b[1, 1, 1]]) + rows("*CONSTRAINED_NODE_SET", (1, 4), (2, 1)) + rows("*BOUNDARY_SPC_NODE", (a[1, 0, 1], 0, 0, 1)))
        keep = {d: {frozenset(n for n, k in e if k == d) for e in o.eq if any(k == d for _n, k in e)} for d in (1, 2, 3)}
        chain = {n for e in keep[1] for n in e}
        check("G-1 ★%s — 겹치는 세트는 한 묶음(x 넷 · y 셋) · z 는 묶지 않는다" % t, chain == set(ns) | {b[1, 1, 1]} and len(keep[1]) == 3 and len(keep[2]) == 2 and not keep[3] and all(sorted(e.values()) == [-1, 1] for e in o.eq), o.eq)
        lead = {list(e)[1] for e in o.eq if list(e)[1][1] == 2}
        check("G-2 ★%s — 붙잡힌 절점이 남는 쪽이다(지워진 자유도는 다시 나오지 않는다)" % t, lead == {(a[1, 0, 1], 2)} and len({list(e)[0] for e in o.eq}) == len(o.eq) and not {list(e)[0] for e in o.eq} & ({k for e in o.eq for k in list(e)[1:]} | o.fixed), o.eq)
        for dof, word in ((12456, "DOF 12456"), (8, "전위"), (0, "DOF 0")):
            o, rep = read(binary, wd, t, base + nset(1, ns) + rows("*CONSTRAINED_NODE_SET", (1, dof)))
            check("G-3 ★%s — %s 는 짐작하지 않는다" % (t, word), not o.eq and card(rep, "*CONSTRAINED_NODE_SET")["class"] == "dropped" and word in why(rep, "*CONSTRAINED_NODE_SET"))
        o, rep = read(binary, wd, t, base + nset(1, ns) + rows("*CONSTRAINED_TIED_NODES_FAILURE", (1, .2)))
        check("G-4 ★%s — 깨지는 절점 묶음은 깨지지 않는 식으로 · 근사로 말한다" % t, len(o.eq) == 6 and card(rep, "*CONSTRAINED_TIED_NODES_FAILURE")["class"] == "approx" and "깨짐" in why(rep, "*CONSTRAINED_TIED_NODES_FAILURE"))
        # 보간 — 어떤 강체 운동이든 그대로 읽어야 하고, 무게의 평균을 따라야 한다
        dep, ind = c[0, 0, 0], [a[i, j, 1] for i in (0, 1) for j in (0, 1)] + [b[0, 0, 1]]
        o, rep = read(binary, wd, t, base + rows("*CONSTRAINED_INTERPOLATION", (1, dep, 123), *[(n, 123, w) for n, w in zip(ind, (1., 2., 1., 1., 3.))]))
        move = lambda n, u, w: [p + q for p, q in zip(u, cross(w, m.n[n]))]
        worst = 0
        for u, w in (((1, 2, 3), (0, 0, 0)), ((0, 0, 0), (.1, 0, 0)), ((0, 0, 0), (0, .2, 0)), ((0, 0, 0), (0, 0, .3))):
            worst = max([worst] + [abs(sum(k * move(n, u, w)[d - 1] for (n, d), k in e.items())) for e in o.eq])
        mean = [sum(k for (n, d), k in e.items() if d == q + 1 and n != dep) for q, e in enumerate(o.eq)]
        check("G-5 ★%s — 보간은 독립 절점의 강체 운동을 그대로 읽는다(평행 이동 · 회전 셋)" % t, len(o.eq) == 3 and worst < 1e-9 and vec(mean, [-1, -1, -1]) and all((dep, q + 1) in e for q, e in enumerate(o.eq)), (worst, mean))
        o, rep = read(binary, wd, t, base + rows("*CONSTRAINED_INTERPOLATION", (1, dep, 123), *[(n, 123) for n in ind]) + rows("*BOUNDARY_SPC_NODE", (dep, 0, 0, 0, 1)))
        check("G-7 ★%s — 이미 붙잡힌 자유도의 식은 적지 않고 말한다" % t, sorted(d for e in o.eq for n, d in e if n == dep) == [1, 2] and (dep, 3) in o.fixed and "이미 다른 구속이" in why(rep, "*CONSTRAINED_INTERPOLATION") and card(rep, "*CONSTRAINED_INTERPOLATION")["class"] == "dropped", (o.eq, why(rep, "*CONSTRAINED_INTERPOLATION")))
        o, rep = read(binary, wd, t, base + rows("*CONSTRAINED_INTERPOLATION", (1, dep, 123), *[(n, 123) for n in ind + [99999]]))
        check("G-8 %s — 덱에 없는 독립 절점은 빼고 말한다" % t, len(o.eq) == 3 and "덱에 없는 독립 절점" in why(rep, "*CONSTRAINED_INTERPOLATION") and card(rep, "*CONSTRAINED_INTERPOLATION")["class"] == "dropped", why(rep, "*CONSTRAINED_INTERPOLATION"))
        o, rep = read(binary, wd, t, base + rows("*SET_NODE_INTERSECT", (1,)) + rows("*CONSTRAINED_NODE_SET", (1, 7)))
        check("G-9 ★%s — 멤버를 풀지 못한 세트를 쓰는 카드는 못 옮김으로 말한다" % t, not o.eq and "멤버를 정하지 못했다" in why(rep, "*CONSTRAINED_NODE_SET") and card(rep, "*CONSTRAINED_NODE_SET")["class"] == "dropped", why(rep, "*CONSTRAINED_NODE_SET"))
        o, rep = read(binary, wd, t, base + rows("*CONSTRAINED_INTERPOLATION", (1, dep, 129), (ind[0], 123)))
        check("G-6 %s — DDOF 129 는 덱 결함이다" % t, not o.eq and "덱 결함" in why(rep, "*CONSTRAINED_INTERPOLATION"))


def section_h(binary, wd):
    print("[H 묶음]")
    # 두께 1 인 토막 위에 틈 g 로 놓인 토막 — 묶임 거리 max(.6 (0 + 1), .05 대각선) = .6 (Vol_I 73299-73325)
    kw = "*CONTACT_TIED_SURFACE_TO_SURFACE"
    for t in BOTH:
        for gap, tied in ((0., 4), (.55, 4), (.65, 0)):
            m = Mesh()
            m.box(1, (-1, -1, 0), (3, 3, 1), (3, 3, 1))
            u = m.box(2, (.2, .2, 1 + gap), (.5, .5, 1))
            o, rep = read(binary, wd, t, m.text() + MATS + endtim(1.) + rows(kw + "_CONSTRAINED_OFFSET", (2, 1, 3, 3), (), ()))
            low = {u[i, j, 0] for i in (0, 1) for j in (0, 1)}
            check("H-1 ★%s — 틈 %.2f: LS-DYNA 의 거리(.6) 안의 절점만 묶는다" % (t, gap), (len(o.ties) == 1 and o.ties[0]["nodes"] == low and not o.ties[0]["move"]) if tied else (not o.ties and card(rep, kw + "_CONSTRAINED_OFFSET")["class"] == "dropped"), o.ties)
            if tied and t == "ansys":
                check("H-2 ★ansys — 찾는 거리(PINB)가 틈보다 크다(틈 %.2f)" % gap, o.ties[0]["reach"] > gap - 1e-12 if gap else True, o.ties)
        m = Mesh()
        m.box(1, (-1, -1, 0), (3, 3, 1), (3, 3, 1))
        u = m.box(2, (.2, .2, 1.1), (.5, .5, 1))
        top = [u[i, j, 1] for i in (0, 1) for j in (0, 1)]
        low = {u[i, j, 0] for i in (0, 1) for j in (0, 1)}
        body = m.text() + MATS + endtim(1.)
        for sfx, move, word in (("", True, None), ("_CONSTRAINED_OFFSET", False, None), ("_OFFSET", False, "용수철"), ("_ID", True, None), ("_MPP", True, None)):
            head = "         1x\n" if sfx == "_ID" else c10(100) + "\n" if sfx == "_MPP" else ""
            o, rep = read(binary, wd, t, body + kw + sfx + "\n" + head + c10(2, 1, 3, 3) + "\n\n\n")
            check("H-3 ★%s — %s: 절점 넷 · %s" % (t, kw + sfx, "면으로 옮김" if move else "틈을 남김"), len(o.ties) == 1 and o.ties[0]["nodes"] == low and (o.ties[0]["move"] == move if t == "abaqus" else not move or "옮기지 않고" in why(rep, kw + sfx)) and (not word or word in why(rep, kw + sfx)) and not o.ties[0]["rotation"], (o.ties, why(rep, kw + sfx)))
        o, rep = read(binary, wd, t, body + nset(5, list(low)[:3]) + rows("*CONTACT_TIED_NODES_TO_SURFACE", (5, 1, 4, 3), (), ("", "", -.05, -.05)))
        check("H-4 ★%s — 절점 세트 · SAST · SBST 가 음수면 .6(|SAST| + |SBST|) = .06 이라 틈 .1 은 묶이지 않는다" % t, not o.ties and "묶을 절점이 하나도 없다" in why(rep, "*CONTACT_TIED_NODES_TO_SURFACE"))
        o, rep = read(binary, wd, t, body + rows("*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_TIEBREAK", (2, 1, 3, 3), (), (), (2, 10., 10.)))
        k = card(rep, "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_TIEBREAK")
        check("H-5 ★%s — 깨지는 접착은 깨지지 않는 묶음 · 근사(사용자 결정)" % t, len(o.ties) == 1 and o.ties[0]["nodes"] == low and k["class"] == "approx" and "깨지지 않는 묶음" in " ".join(k["why"]), k)
        o, rep = read(binary, wd, t, body + rows("*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_TIEBREAK", (2, 1, 3, 3), (), (), (4, 10., 10.)))
        check("H-6 %s — 미끄러지는 접착(OPTION 4)은 못 옮김" % t, not o.ties and "OPTION 4" in why(rep, "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_TIEBREAK"))
        # 강체 — 구속식 꼴은 강체에 묶이지 않고 용수철 꼴은 묶인다
        body = m.text(rigid=(1,)) + MATS + mat_rigid() + endtim(1.)
        o, rep = read(binary, wd, t, body + rows(kw, (2, 1, 3, 3), (), ()))
        check("H-7 ★%s — 주 면이 강체면 구속식 꼴은 묶지 않고 말한다(73415)" % t, not o.ties and card(rep, kw)["class"] == "dropped" and "강체" in why(rep, kw), why(rep, kw))
        o, rep = read(binary, wd, t, body + rows(kw + "_OFFSET", (2, 1, 3, 3), (), ()))
        check("H-8 ★%s — _OFFSET 은 강체에도 묶는다%s" % (t, " — 강체의 파일럿에 병진만 단다" if t == "ansys" else ""), len(o.ties) == 1 and o.ties[0]["nodes"] == low and (t == "abaqus" or o.ties[0]["ref"] == o.rigid[0]["ref"]), o.ties)
        for ctl in (endtim(1.), static()):
            body = m.text(rigid=(2,)) + MATS + mat_rigid() + ctl
            o, rep = read(binary, wd, t, body + rows(kw, (2, 1, 3, 3), (), ()))
            check("H-12 ★%s — 강체의 절점은 구속식 꼴로 묶이지 않는다(67038)" % t, not o.ties and "구속식" in why(rep, kw) and card(rep, kw)["class"] == "dropped", why(rep, kw))
            o, rep = read(binary, wd, t, body + rows(kw + "_OFFSET", (2, 1, 3, 3), (), ()))
            free = t == "abaqus" and ctl == endtim(1.)
            check("H-13 ★%s — 용수철 꼴이면 Abaqus/Explicit 만 강체 절점을 묶고 나머지는 말한다" % t, len(o.ties) == free and (free or "종속으로 받지 않는다" in why(rep, kw + "_OFFSET")), why(rep, kw + "_OFFSET"))
        # 납작한 주 면 — .6 × 두께(.06)보다 .05 × 대각선(.707)이 크다
        for gap in (.5, .8):
            s = Mesh()
            s.box(1, (0, 0, 0), (10, 10, .1))
            q = s.box(2, (2, 2, .1 + gap))
            o, rep = read(binary, wd, t, s.text() + MATS + endtim(1.) + rows(kw + "_OFFSET", (2, 1, 3, 3), (), ()))
            check("H-14 ★%s — 얇은 요소는 대각선의 .05 가 묶임 거리다(틈 %.1f)" % (t, gap), len(o.ties) == (gap < .7) and "묶임 거리 안에 면이 없는 절점" in why(rep, kw + "_OFFSET"), (o.ties, why(rep, kw + "_OFFSET")))
        # 앞 묶음이 묶은 절점 · 식이 지운 절점
        body = m.text() + MATS + endtim(1.)
        o, rep = read(binary, wd, t, body + rows(kw, (2, 1, 3, 3), (), ()) + rows(kw, (2, 1, 3, 3), (), ()))
        check("H-9 ★%s — 한 절점을 두 번 묶지 않는다" % t, len(o.ties) == 1 and "이미 묶은" in why(rep, kw, 1) and card(rep, kw, 1)["class"] == "dropped", o.ties)
        o, rep = read(binary, wd, t, body + rows(kw, (2, 1, 3, 3), (), ()) + nset(6, sorted(low)[:2]) + rows("*CONSTRAINED_NODE_SET", (6, 7)))
        dep = {list(e)[0][0] for e in o.eq}
        check("H-10 ★%s — 식이 이미 지운 절점은 묶지 않는다" % t, len(dep) == 1 and not dep & o.ties[0]["nodes"] and len(o.ties[0]["nodes"]) == 3 and "이미 정하는" in why(rep, kw), (o.eq, o.ties))
        low4, big = [u[0, 0, 0], u[1, 0, 0], u[1, 1, 0], u[0, 1, 0]], [q for q in m.solid[:9]]
        tops = rows("*SET_SEGMENT", (11,), low4) + rows("*SET_SEGMENT", (12,), *[q[2][4:8] for q in big])
        o, rep = read(binary, wd, t, body + tops + rows(kw, (11, 12, 0, 0), (), ()))
        check("H-15 ★%s — 세그먼트 세트끼리의 묶음 — 절점 넷이 적힌 면에 묶인다" % t, len(o.ties) == 1 and o.ties[0]["nodes"] == low, o.ties)
        # 10 절점 사면체 — 면의 중간 절점도 묶는다. 면을 나눠 쓰는 두 사면체는 중간 절점까지 묶을 것이 없다
        TET, TMID = [(.2, .2, 1.1), (.7, .2, 1.1), (.2, .7, 1.1), (.2, .2, 3.1)], ((0, 1), (1, 2), (2, 0), (1, 3), (2, 3), (0, 3))
        ten = lambda q, x: x + [q.node(*[(a + b) / 2 for a, b in zip(q.n[x[i]], q.n[x[j]])]) for i, j in TMID]
        card10 = lambda e, p, x: "*ELEMENT_SOLID\n%8d%8d\n" % (e, p) + "".join("%8d" % n for n in x) + "\n*PART\nt\n" + c10(p, 3, 1) + "\n"
        q = Mesh()
        q.box(1, (-1, -1, 0), (3, 3, 1), (3, 3, 1))
        x = ten(q, [q.node(*y) for y in TET])
        sec = MATS + "*SECTION_SOLID\n" + c10(3, 16) + "\n"
        o, rep = read(binary, wd, t, q.text() + card10(50, 2, x) + sec + endtim(1.) + rows(kw, (2, 1, 3, 3), (), ()))
        check("H-16 ★%s — 10 절점 사면체는 면의 중간 절점까지 여섯을 묶는다" % t, len(o.ties) == 1 and o.ties[0]["nodes"] == set(x[:3] + x[4:7]), o.ties)
        # 요소의 마지막 코너가 드는 면 — 세그먼트로 고르면 물은 절점이 그 면의 여섯뿐이다
        r = Mesh()
        r.box(1, (-1, -1, 0), (3, 3, 1), (3, 3, 1))
        y = ten(r, [r.node(*TET[k]) for k in (0, 2, 3, 1)])
        o, rep = read(binary, wd, t, r.text() + card10(50, 2, y) + sec + endtim(1.) + rows("*SET_SEGMENT", (11,), (y[0], y[1], y[3], y[3])) + rows(kw, (11, 1, 0, 3), (), ()))
        check("H-18 ★%s — 세그먼트로 고른 2 차 면은 코너 셋과 그 사이의 중간 절점 셋이다" % t, len(o.ties) == 1 and o.ties[0]["nodes"] == {y[k] for k in (0, 1, 3, 4, 7, 9)} and rep["target_detail"]["loads"]["ties"][0]["nodes"] == 6, (o.ties, rep["target_detail"]["loads"]["ties"]))
        low1 = q.node(.2, .2, 1.05)
        y = [x[0], x[2], x[1], low1, x[6], x[5], x[4]] + [q.node(*[(a + b) / 2 for a, b in zip(q.n[k], q.n[low1])]) for k in (x[2], x[1], x[0])]
        o, rep = read(binary, wd, t, q.text() + card10(50, 2, x) + card10(51, 3, y) + sec + endtim(1.) + rows(kw, (2, 3, 3, 3), (), ()))
        check("H-17 ★%s — 주 면과 나눠 쓰는 중간 절점은 제 면에 묶지 않는다" % t, not o.ties and "이미 나눠 쓰는" in why(rep, kw), (o.ties, why(rep, kw)))
        s = Mesh()
        s.box(1, (0, 0, 0))
        q = s.plate(2, (.2, .2, 1.02), (.5, .5))
        o, rep = read(binary, wd, t, s.text() + MATS + endtim(1.) + nset(3, q.values()) + rows("*CONTACT_TIED_SHELL_EDGE_TO_SURFACE", (3, 1, 4, 3), (), ()))
        check("H-11 %s — 셸 모서리 묶음은 회전까지(솔리드 면이면 회전이 안 묶인다고 말한다)" % t, len(o.ties) == 1 and o.ties[0]["rotation"] and "회전" in why(rep, "*CONTACT_TIED_SHELL_EDGE_TO_SURFACE"), (o.ties, why(rep, "*CONTACT_TIED_SHELL_EDGE_TO_SURFACE")))


def section_i(binary, wd):
    print("[I 접촉]")
    m = Mesh()
    a, b = m.box(1, (-1, -1, 0), (3, 3, 1), (3, 3, 1)), m.box(2, (.2, .2, 1.1), (.5, .5, 1))
    s = m.plate(3, (.2, .2, 3), (.5, .5))
    kw, one_ = "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE", "*CONTACT_AUTOMATIC_SINGLE_SURFACE"
    body = m.text() + MATS
    fr = (.3, .2, 5.)
    imp = static()
    e2 = m.solid[-1][0]
    steps = lambda o, k: [x for x in o.steps[0][1] if x[0] == k]
    o, rep = read(binary, wd, "abaqus", body + endtim(1.) + rows(one_, (0, 0), fr, ()))
    inc = steps(o, "CONTACT INCLUSIONS")[0]
    check("I-1 ★abaqus — 명시 덱의 전체 접촉은 일반 접촉(ALL EXTERIOR) · 마찰 셋이 그대로", "ALL EXTERIOR" in inc[1] and o.mu[steps(o, "CONTACT PROPERTY ASSIGNMENT")[0][2][0][2]] == fr and not o.contacts)
    o, rep = read(binary, wd, "abaqus", body + endtim(1.) + rows(kw, (2, 1, 3, 3), fr, ()) + rows(one_, (0, 0), (.1,), ()))
    asg = steps(o, "CONTACT PROPERTY ASSIGNMENT")[0][2]
    check("I-2 ★abaqus — 전체 접촉을 먼저 적어 좁은 접촉의 마찰이 이긴다", [x[:2] == ["", ""] for x in asg] == [True, False] and [o.mu[x[2]] for x in asg] == [(.1, .1, 0), fr] and "겹치는 면" in why(rep, kw), asg)
    o, rep = read(binary, wd, "abaqus", body + endtim(1.) + rows(kw, (2, 1, 3, 3), fr, ("", "", .4, "", "", .5)))
    inc, thick = steps(o, "CONTACT INCLUSIONS")[0], steps(o, "SURFACE PROPERTY ASSIGNMENT")[0]
    left, right = [o.surf[x] for x in inc[2][0]]
    check("I-3 ★abaqus — 두 면의 접촉은 그 두 면만 · 접촉 두께와 배율", {e for e, _f in left} == {e2} and len(left) == 6 and len(right) == 30 and [x[1:] for x in thick[2]] == [["0.4", "1."], ["ORIGINAL", "0.5"]], (inc, thick))
    o, rep = read(binary, wd, "abaqus", body + endtim(1.) + rows(one_, (0, 0), fr, ()) + rows("*CONTACT_TIED_SURFACE_TO_SURFACE_OFFSET", (2, 1, 3, 3), (), ()))
    exc = steps(o, "CONTACT EXCLUSIONS")[0][2][0]
    check("I-4 ★abaqus — 묶인 면끼리는 일반 접촉에서 뺀다", [(e, f) for e, f in o.surf[exc[0]]] == [(e2, "S1")] and len(o.surf[exc[1]]) == 30 and "뺐다" in why(rep, "*CONTACT_TIED_SURFACE_TO_SURFACE_OFFSET"), exc)
    for t, ctl in (("abaqus", imp), ("ansys", imp), ("ansys", endtim(1.))):
        o, rep = read(binary, wd, t, body + ctl + rows(kw, (2, 1, 3, 3), fr, ()))
        c = o.contacts[0] if o.contacts else {}
        n = lambda q: len(q)
        check("I-5 ★%s%s — 접촉 쌍 하나 · 여섯 면 대 서른 면 · 마찰 셋" % (t, "" if ctl == imp else "(명시 덱)"), len(o.contacts) == 1 and n(c["a"]) == 6 and n(c["b"]) == 30 and vec(c["mu"], fr) and card(rep, kw)["class"] == "approx", c.get("mu"))
        if t == "ansys":
            ok = True
            for ring in c["a"] + c["b"]:
                cen = [.45, .45, 1.6] if ring[0] in b.values() else [.5, .5, .5]
                x = o.nodes[ring[0]]
                ok = ok and dot(o.normal(ring), sub(x, cen)) > 0
            check("I-6 ★ansys — 접촉 · 표적 요소의 법선이 모두 바깥쪽이다", ok)
        o, rep = read(binary, wd, t, body + ctl + rows(kw, (3, 2, 3, 3), (.1,), ()))
        c = o.contacts[0]
        shell = [o.ring(q) for q in c["a"]] if t == "abaqus" else c["a"]
        check("I-7 ★%s — 접촉 쌍의 셸은 상대를 보는 쪽(아래) 하나만 · 그렇게 말한다" % t, len(shell) == 1 and o.normal(shell[0])[2] < 0 and "쪽 면 하나만" in why(rep, kw), shell)
        o, rep = read(binary, wd, t, body + ctl + rows(one_, (0, 0), fr, ()))
        if t == "ansys":
            check("I-8 ★ansys — 전체 접촉은 못 옮김으로 말한다(사용자 결정)", not o.contacts and card(rep, one_)["class"] == "dropped" and "전체 접촉" in why(rep, one_))
        else:
            c = o.contacts[0]
            check("I-8 ★abaqus — 암시 덱의 전체 접촉은 모든 파트의 바깥면 하나로 된 제 안의 접촉 · 셸은 한쪽만 낸다고 말한다", c["b"] is None and len(c["a"]) == 37 and card(rep, one_)["class"] == "dropped" and "양의 쪽" in why(rep, one_), (len(c["a"]), why(rep, one_)))
    for t in BOTH:
        for r1, r2, r3, word in (((2, 1, 3, 3), fr, ("", "", "", "", "", "", 2.), None), ((2, 1, 3, 3), ("", "", "", "", "", "", .01), (), "BT"), ((0, 1, 3, 3), (), (), "SURFA"), ((2, 9, 3, 3), (), (), "SURFB"),
                                 ((2, 1, 3, 3), ("", "", "", "", "", "", ""), None, "필수 카드"), ((7, 1, 2, 3), (), (), "세트 7"), ((2, 1, 9, 3), (), (), "종류 9")):
            text = body + imp + (rows(kw, r1, r2, r3) if r3 is not None else rows(kw, r1))
            if word is None and r3:
                o, rep = read(binary, wd, t, text)
                check("I-9 %s — SFSF 는 마찰 계수에 곱한다" % t, vec(o.contacts[0]["mu"], (.6, .4, 5.)), o.contacts[0]["mu"])
            elif word:
                o, rep = read(binary, wd, t, text)
                check("I-10 %s — 옮기지 않는 접촉(%s)을 말한다" % (t, word), not o.contacts and card(rep, kw)["class"] == "dropped" and word in why(rep, kw), why(rep, kw))
        o, rep = read(binary, wd, t, body + imp + rows(kw, (2, 1, 3, 3), ("", "", "", "", "", "", "", .5), ()))
        check("I-11 ★%s — 끝나기 전에 꺼지는 접촉(DT)은 못 옮김" % t, not o.contacts and "DT" in why(rep, kw))
        o, rep = read(binary, wd, t, body + imp + rows(kw, (2, 1, 3, 3), (2., .1), ()))
        check("I-12 %s — FS 2(마찰표)는 마찰 없이 내고 말한다" % t, o.contacts[0]["mu"][0] == 0 and "FS 2" in why(rep, kw) and card(rep, kw)["class"] == "dropped")
        for other in ("*CONTACT_ERODING_SURFACE_TO_SURFACE", "*CONTACT_2D_AUTOMATIC_SURFACE_TO_SURFACE", "*CONTACT_SPOTWELD", "*CONTACT_AUTOMATIC_BEAMS_TO_SURFACE", "*CONTACT_DRAWBEAD", "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_TIED", "*CONTACT_AUTOMATIC_SINGLE_SURFACE_TIEBREAK",
                      "*CONTACT_AUTOMATIC_GENERAL_TIEBREAK", "*CONTACT_RIGID_BODY_ONE_WAY_TO_RIGID_BODY", "*CONTACT_TIED_SURFACE_TO_SURFACE_FAILURE"):
            o, rep = read(binary, wd, t, body + imp + rows(other, (2, 1, 3, 3), (), ()))
            check("I-13 %s — %s 는 옮기지 않는다고 말한다" % (t, other), not o.contacts and not o.ties and card(rep, other)["class"] == "dropped" and "옮기지 않는다" in why(rep, other), why(rep, other))
        q = Mesh()
        q.box(1, (-1, -1, 0), (3, 3, 1), (3, 3, 1))
        w = [q.node(*x) for x in ((0, 0, 1.1), (1, 0, 1.1), (0, 1, 1.1), (0, 0, 2.1))]
        q.solid.append((q.eid(), 2, w + [w[3]] * 4))
        if t == "ansys":
            o, rep = read(binary, wd, t, q.text() + MATS + imp + rows(kw, (2, 1, 3, 3), fr, ()))
            tri = o.contacts[0]["a"]
            check("I-19 ★ansys — 삼각 접촉 요소는 넷째 절점이 셋째와 같다", len(tri) == 4 and all(len(x) == 4 and x[2] == x[3] and len(set(x)) == 3 for x in tri), tri)
        o, rep = read(binary, wd, t, body + imp + rows(kw, (2, 1, 3, 3), fr))
        check("I-15 ★%s — 필수 카드가 둘뿐이면 덱 결함이다" % t, not o.contacts and "덱 결함" in why(rep, kw) and card(rep, kw)["class"] == "dropped", why(rep, kw))
        o, rep = read(binary, wd, t, body + imp + rows(kw, (2, 1, 3, 3), fr, (), (2, .1)))
        check("I-16 %s — 선택 카드를 옮기지 않았다고 말한다" % t, len(o.contacts) == 1 and "선택 카드" in why(rep, kw), why(rep, kw))
        o, rep = read(binary, wd, t, body + imp + rows("*SET_PART_LIST", (4,), (1, 3)) + rows(kw, (4, 1, 6, 3), fr, ()))
        check("I-17 ★%s — 종류 6 은 세트의 파트를 뺀 나머지다" % t, len(o.contacts[0]["a"]) == 6 and len(o.contacts[0]["b"]) == 30, (len(o.contacts[0]["a"]), len(o.contacts[0]["b"])))
        # 면을 고르는 꼴마다 — 고른 면이 그 면인지 절점으로 본다(세그먼트는 카드에 적힌 그대로가 답이다)
        low = [b[0, 0, 0], b[1, 0, 0], b[1, 1, 0], b[0, 1, 0]]
        top = [[a[i, j, 1], a[i + 1, j, 1], a[i + 1, j + 1, 1], a[i, j + 1, 1]] for i in range(3) for j in range(3)]
        sets = rows("*SET_SEGMENT", (11,), low) + rows("*SET_SEGMENT", (12,), *top) + rows("*SET_SEGMENT", (13,), low, [b[0, 0, 0], b[1, 1, 0], b[1, 1, 1], b[0, 0, 1]]) + rows("*SET_PART_LIST", (4,), (1, 3)) + rows("*DEFINE_BOX", (8, .19, .71, .19, .71, 1.05, 1.7))
        ringset = lambda o, faces: {frozenset(o.ring(q) if t == "abaqus" else q) for q in faces}
        want = {(11, 0): {frozenset(low)}, (12, 0): {frozenset(q) for q in top}}
        o, rep = read(binary, wd, t, body + sets + imp + rows(kw, (11, 12, 0, 0), fr, ()))
        check("I-20 ★%s — 세그먼트 세트끼리의 접촉은 적힌 그 면들이다" % t, len(o.contacts) == 1 and ringset(o, o.contacts[0]["a"]) == want[11, 0] and ringset(o, o.contacts[0]["b"]) == want[12, 0], o.contacts)
        o, rep = read(binary, wd, t, body + sets + imp + rows(kw, (13, 12, 0, 0), fr, ()))
        check("I-21 ★%s — 옮긴 요소의 면이 아닌 세그먼트는 뺐다고 수와 함께 말한다" % t, ringset(o, o.contacts[0]["a"]) == want[11, 0] and "세그먼트는 뺐다" in why(rep, kw) and card(rep, kw)["class"] == "dropped", why(rep, kw))
        two = Mesh()
        two.box(2, (.2, .2, 1.1), (.5, .5, 1))
        two.plate(3, (.2, .2, 3), (1., .5), (2, 1))
        o, rep = read(binary, wd, t, two.text() + MATS + imp + rows("*SET_SHELL_LIST", (6,), (two.shell[1][0],)) + rows(kw, (6, 2, 1, 3), fr, ()))
        check("I-22 ★%s — 셸 세트에 든 셸만" % t, ringset(o, o.contacts[0]["a"]) == {frozenset(two.shell[1][2])} and len(o.contacts[0]["b"]) == 6, o.contacts)
        o, rep = read(binary, wd, t, body + sets + imp + rows(kw, (2, 4, 3, 2), fr, ()))
        check("I-23 ★%s — 파트 세트(셸은 상대를 보는 쪽 하나)" % t, len(o.contacts[0]["a"]) == 6 and len(o.contacts[0]["b"]) == 31, len(o.contacts[0]["b"]))
        o, rep = read(binary, wd, t, body + sets + imp + rows(kw, (2, 1, 3, 3, 8), fr, ()))
        check("I-24 ★%s — 상자로 고른 면은 상자 안에 다 든 면만 · 근사로 말한다" % t, ringset(o, o.contacts[0]["a"]) == want[11, 0] and "상자" in why(rep, kw), o.contacts)
        o, rep = read(binary, wd, t, body + sets + imp + rows(kw, (2, 1, 3, 3, -8), fr, ()))
        check("I-25 %s — 접촉 부피로 고른 면은 못 옮김" % t, not o.contacts and "접촉 부피" in why(rep, kw), why(rep, kw))
        o, rep = read(binary, wd, t, body + sets + imp + rows(one_, (0, 0, 5, 0, 8), fr, ()))
        if t == "abaqus":
            check("I-26 ★abaqus — 모든 파트(종류 5)를 상자로 좁힌 면", len(o.contacts) == 1 and ringset(o, o.contacts[0]["a"]) == want[11, 0] and o.contacts[0]["b"] is None, o.contacts)
            o, rep = read(binary, wd, t, body + endtim(1.) + rows(one_, (0, 0, 5), fr, ()))
            check("I-27 abaqus — 상자 없는 종류 5 는 모형 전체다", "ALL EXTERIOR" in steps(o, "CONTACT INCLUSIONS")[0][1], o.steps)
            o, rep = read(binary, wd, t, body + rows("*SET_SEGMENT", (14,), m.shell[0][2]) + endtim(1.) + rows(kw, (14, 1, 0, 3), fr, ()))
            check("I-28 ★abaqus — 일반 접촉의 셸 세그먼트는 양쪽 면이다(66841)", o.surf[steps(o, "CONTACT INCLUSIONS")[0][2][0][0]] == [(m.shell[0][0], "")], o.surf)
        # 접촉 이름마다 — 갈래와 그 이름 때문에 하는 말(66900-67063)
        ns = nset(5, [b[0, 0, 0], b[1, 0, 0], b[1, 1, 0], b[0, 1, 0]])
        for name, first, kind, word in (("SURFACE_TO_SURFACE", 3, "contact", "한쪽만 보는"), ("ONE_WAY_SURFACE_TO_SURFACE", 3, "contact", "한쪽만 보는"), ("NODES_TO_SURFACE", 4, "contact", "한쪽만 보는"), ("AUTOMATIC_NODES_TO_SURFACE", 4, "contact", "벌점"),
                                        ("AUTOMATIC_ONE_WAY_SURFACE_TO_SURFACE", 3, "contact", "벌점"), ("FORMING_ONE_WAY_SURFACE_TO_SURFACE", 3, "contact", "벌점"), ("AUTOMATIC_SURFACE_TO_SURFACE_MORTAR", 3, "contact", "MORTAR"),
                                        ("AUTOMATIC_SURFACE_TO_SURFACE_THERMAL", 3, "contact", "THRM"), ("TIED_SURFACE_TO_SURFACE_THERMAL", 3, "tie", "THRM"), ("TIED_SHELL_EDGE_TO_SURFACE_BEAM_OFFSET", 4, "tie", "용수철"), ("TIED_SURFACE_TO_SURFACE_BEAM_OFFSET", 3, None, "옮기지 않는다"),
                                        ("TIEBREAK_NODES_TO_SURFACE", 4, "tie", "깨지지 않는"), ("AUTOMATIC_ONE_WAY_SURFACE_TO_SURFACE_TIEBREAK", 3, "tie", "깨지지 않는"), ("FORMING_SINGLE_SURFACE", 3, None, "옮기지 않는다")):
            k = "*CONTACT_" + name
            o, rep = read(binary, wd, t, body + ns + imp + rows(k, (5 if first == 4 else 2, 1, first, 3), (), (), *([(2, 1., 1.)] if "TIEBREAK" in name else [()])))
            check("I-30 ★%s — %s" % (t, k), (len(o.contacts), len(o.ties)) == (kind == "contact", kind == "tie") and word in why(rep, k), (len(o.contacts), len(o.ties), why(rep, k)))
        # 한쪽이 「전부」 인 두 면 접촉 — 쌍에서는 상대 파트를 뺀 나머지, 일반 접촉에서는 이름 없는 면
        o, rep = read(binary, wd, t, body + imp + rows(kw, (2, 0, 3, 5), fr, ()))
        check("I-31 ★%s — 모든 파트를 상대로 하는 접촉은 제 파트를 뺀 나머지 면이다" % t, len(o.contacts) == 1 and sorted((len(o.contacts[0]["a"]), len(o.contacts[0]["b"]))) == [6, 31] and "나머지 파트" in why(rep, kw), (o.contacts and (len(o.contacts[0]["a"]), len(o.contacts[0]["b"])), why(rep, kw)))
        if t == "abaqus":
            o, rep = read(binary, wd, t, body + endtim(1.) + rows(kw, (2, 0, 3, 5), fr, ()))
            pair = steps(o, "CONTACT INCLUSIONS")[0][2][0]
            check("I-32 ★abaqus — 일반 접촉에서 「전부」 쪽은 이름을 비운다", pair[0] == "" and len(o.surf[pair[1]]) == 6, pair)
            o, rep = read(binary, wd, t, body + ns + endtim(1.) + rows("*CONTACT_AUTOMATIC_NODES_TO_SURFACE", (5, 1, 4, 3), fr, ()) + rows(one_, (0, 0), (), ()))
            inc = steps(o, "CONTACT INCLUSIONS")[0]
            check("I-34 ★abaqus — 절점 대 면이 전체 접촉과 함께 있으면 둘 다 적는다", "ALL EXTERIOR" not in inc[1] and inc[2][0] == ["", ""] and o.surf[inc[2][1][0]] == {b[0, 0, 0], b[1, 0, 0], b[1, 1, 0], b[0, 1, 0]} and len(o.surf[inc[2][1][1]]) == 30, inc)
            o, rep = read(binary, wd, t, body + endtim(1.) + rows("*CONTACT_AUTOMATIC_GENERAL", (0, 0), fr, ()))
            check("I-33 abaqus — GENERAL 도 모형 전체의 일반 접촉이고 보끼리는 대상의 규칙이라고 말한다", "ALL EXTERIOR" in steps(o, "CONTACT INCLUSIONS")[0][1] and "대상의 규칙" in why(rep, "*CONTACT_AUTOMATIC_GENERAL"), why(rep, "*CONTACT_AUTOMATIC_GENERAL"))
        for cid, cls in ((-1, "dropped"), (1, "ignored")):
            o, rep = read(binary, wd, t, body + imp + "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID\n         1x\n" + c10(2, 1, 3, 3) + "\n\n\n" + rows("*CONTACT_ADD_WEAR", (cid, 0), (1.,)))
            check("I-29 %s — 마모 카드(CID %d)는 %s" % (t, cid, cls), card(rep, "*CONTACT_ADD_WEAR")["class"] == cls and len(o.contacts) == 1, why(rep, "*CONTACT_ADD_WEAR"))
        o, rep = read(binary, wd, t, body + imp + nset(5, b.values()) + rows(kw, (5, 1, 4, 3), fr, ()))
        check("I-18 %s — 면 대 면 접촉의 절점 세트는 쓸 수 없는 꼴이라고 말한다" % t, not o.contacts and "절점 세트를 쓸 수 없는" in why(rep, kw), why(rep, kw))
        o, rep = read(binary, wd, t, m.text(rigid=(2,)) + MATS + mat_rigid() + imp + rows(kw, (2, 1, 3, 3), fr, ()))
        check("I-14 ★%s — 강체가 SURFA 면 두 면을 바꿔 변형하는 쪽을 종속으로" % t, len(o.contacts[0]["a"]) == 30 and len(o.contacts[0]["b"]) == 6 and "바꿔" in why(rep, kw))


def section_j(binary, wd):
    print("[J 해석 종류와 스텝]")
    m, g, bot, top = one()
    body = m.text() + MATS + ONE + nset(1, bot) + rows("*BOUNDARY_SPC_SET", (1, 0, 1, 1, 1)) + rows("*LOAD_NODE_POINT", (top[0], 3, 1, 1.))
    auto = rows("*CONTROL_IMPLICIT_AUTO", (1, "", "", .001, .3))
    dyn = rows("*CONTROL_IMPLICIT_DYNAMICS", (1, .6, .3025))
    eig = rows("*CONTROL_IMPLICIT_EIGENVALUE", (7,))
    head = lambda o: [(k, p, r) for k, p, r in o.steps[0][1] if k in ("DYNAMIC", "STATIC", "FREQUENCY")][0]
    o, rep = read(binary, wd, "abaqus", body + endtim(.02))
    check("J-1 ★abaqus — 명시 해석", head(o) == ("DYNAMIC", {"EXPLICIT": ""}, [["", "0.02"]]) and "NLGEOM" not in o.steps[0][0], o.steps)
    o, rep = read(binary, wd, "abaqus", body + static(2., .25))
    check("J-2 ★abaqus — 정적 · 간격 고정(IAUTO 0)", head(o) == ("STATIC", {"DIRECT": ""}, [["0.25", "2."]]) and o.steps[0][0]["NLGEOM"] == "YES", o.steps)
    o, rep = read(binary, wd, "abaqus", body + static(2., .25) + auto)
    check("J-3 abaqus — 자동 간격 · DTMIN · DTMAX", head(o) == ("STATIC", {}, [["0.25", "2.", "0.001", "0.3"]]) and card(rep, "*CONTROL_IMPLICIT_AUTO")["class"] == "exact", o.steps)
    o, rep = read(binary, wd, "abaqus", body + static(2., .25) + rows("*CONTROL_IMPLICIT_AUTO", (0,)))
    check("J-14 abaqus — IAUTO 0 이면 카드가 있어도 간격 고정", head(o) == ("STATIC", {"DIRECT": ""}, [["0.25", "2."]]), o.steps)
    o, rep = read(binary, wd, "abaqus", body + endtim(2.) + rows("*CONTROL_IMPLICIT_GENERAL", (1,)))
    check("J-15 abaqus — DT0 이 비면 끝 시각의 1/100 로 두고 말한다", head(o)[2] == [["0.02", "2."]] and "DT0" in why(rep, "*CONTROL_IMPLICIT_GENERAL") and card(rep, "*CONTROL_IMPLICIT_GENERAL")["class"] == "approx", o.steps)
    o, rep = read(binary, wd, "abaqus", body + static(2., .25) + dyn)
    check("J-4 ★abaqus — 암시 동적 · 뉴마크 상수", head(o)[1]["BETA"] == "0.3025" and head(o)[1]["GAMMA"] == "0.6" and head(o)[1]["ALPHA"] == "0.", o.steps)
    o, rep = read(binary, wd, "abaqus", m.text() + MATS + static(2., .25) + eig)
    check("J-5 ★abaqus — 고유치", head(o) == ("FREQUENCY", {}, [["7", ""]]) and o.force == {}, o.steps)
    o, rep = read(binary, wd, "ansys", body + static(2., .25) + auto)
    check("J-6 ★ansys — 정적 · 시각과 간격", o.sol["ANTYPE"] == ["STATIC"] and o.sol["TIME"] == ["2."] and o.sol["DELTIM"] == ["0.25", "0.001", "0.3"] and o.sol["AUTOTS"] == ["ON"] and o.sol["NLGEOM"] == ["ON"] and o.sol["KBC"] == ["1"], o.sol)
    o, rep = read(binary, wd, "ansys", body + static(2., .25) + dyn)
    check("J-7 ansys — 동적 · 뉴마크 상수(TINTP 의 ALPHA · DELTA)", o.sol["ANTYPE"] == ["TRANS"] and o.sol["TINTP"] == ["", "0.3025", "0.6"] and o.sol["AUTOTS"] == ["OFF"], o.sol)
    o, rep = read(binary, wd, "ansys", m.text() + MATS + static(2., .25) + eig)
    check("J-8 ansys — 고유치", o.sol["ANTYPE"] == ["MODAL"] and o.sol["MODOPT"] == ["LANB", "7"], o.sol)
    o, rep = read(binary, wd, "ansys", body + endtim(.02))
    check("J-9 ★ansys — 명시 해석이면 모델만(시간 표는 싣고 해석 설정과 끝 시각은 뺀다)", o.sol == {} and card(rep, "*CONTROL_TERMINATION")["class"] == "dropped" and "모델만" in why(rep, "*CONTROL_TERMINATION") and (top[0], 3) in o.force, why(rep, "*CONTROL_TERMINATION"))
    o, rep = read(binary, wd, "abaqus", body + endtim(1.) + rows("*CONTROL_IMPLICIT_GENERAL", (-1, .1)))
    check("J-10 ★abaqus — 풀이를 오가는 덱이면 스텝 없이 모델만 · 하중은 못 옮김으로 말한다", not o.steps and not o.force and card(rep, "*LOAD_NODE_POINT")["class"] == "dropped" and "스텝" in why(rep, "*LOAD_NODE_POINT") and o.fixed and card(rep, "*CONTROL_IMPLICIT_GENERAL")["class"] == "dropped", [(c["keyword"], c["class"], c["why"]) for c in rep["cards"]][-6:])
    for t in BOTH:
        o, rep = read(binary, wd, t, body)
        check("J-11 %s — 끝 시각이 없는 덱은 스텝을 쓰지 않는다" % t, not (o.steps if t == "abaqus" else o.sol) and o.fixed)
        o, rep = read(binary, wd, t, body + static() + rows("*CONTROL_IMPLICIT_SOLUTION", (1,)))
        lin = o.steps[0][0]["NLGEOM"] == "NO" if t == "abaqus" else o.sol["NLGEOM"] == ["OFF"]
        check("J-12 %s — 선형 해석(NSOLVR 1)이면 기하 비선형을 끈다" % t, lin and "선형" in why(rep, "*CONTROL_IMPLICIT_SOLUTION"))
        o, rep = read(binary, wd, t, body + static() + rows("*CONTROL_IMPLICIT_SOLUTION", (12, 11, 15)))
        check("J-13 %s — 풀이 기법은 뜻 없음 · 명시 덱의 암시 카드도" % t, card(rep, "*CONTROL_IMPLICIT_SOLUTION")["class"] == "ignored")


# 말없이 지나도 되는 칸 — 까닭이 있는 것만. "카드 줄.칸" 이고, 여기 없는 칸이 산출도 대장도 바꾸지 않으면 그 칸을 말없이 버린 것이다
BLANK, INT = "설명서에 빈 칸이다", "정수 칸이라 0.4 는 0 이다"
blank = lambda line, *cs: {"%d.%d" % (line, c): BLANK for c in cs}
VEC, TURN, PRINT = "DOF 4 · 8(벡터)에서만 쓰는 칸", "각속도(RX · RY · RZ)의 회전 중심", "출력을 고르는 칸"
TIED = "묶음은 마찰 · 점성 마찰 칸을 쓰지 않는다"
CNRB = {"1.2": "출력 · 풀어 준 자유도의 좌표계 — 자유도를 풀면 그것을 말한다", "1.5": PRINT, "1.8": BLANK}
CONTACT = {"1.7": PRINT, "1.8": PRINT, "3.8": "점성 마찰(VC)의 배율 — VC 를 옮기지 않았다고 말한다"}
TECH = "평형을 찾는 풀이 기법 — 대상의 기본을 따른다"
CELLS = {
    "*BOUNDARY_SPC_SET": (([2, "", 1, 0, 1, 1, 0, 1],), {}),
    "*BOUNDARY_SPC_NODE": (([25, "", 1, 0, 1, 1, 0, 1],), {}),
    "*BOUNDARY_PRESCRIBED_MOTION_SET": (([2, 3, 0, 1, .5],), {"1.6": VEC}),
    "*BOUNDARY_PRESCRIBED_MOTION_NODE": (([25, 6, 0, 1, .5],), {"1.6": VEC}),
    "*BOUNDARY_PRESCRIBED_MOTION_RIGID": (([2, 3, 0, 1, .5],), {"1.6": VEC}),
    "*INITIAL_VELOCITY": (([2, 3], [1., 2., 3., .1, .2, .3], [4., 5., 6., .1, .2, .3]), dict(blank(1, 6, 7, 8), **blank(2, 7, 8), **blank(3, 7, 8))),
    "*INITIAL_VELOCITY_NODE": (([25, 1., 2., 3., .1, .2, .3],), {}),
    "*INITIAL_VELOCITY_GENERATION": (([3, 2, 5., 1., 2., 3.], [.1, .2, .3, 1., 0., .5]), {}),
    "*INITIAL_VELOCITY_RIGID_BODY": (([2, 1., 2., 3., .1, .2, .3],), {}),
    "*LOAD_NODE_SET": (([2, 3, 1, 2.],), {"1.6": VEC, "1.7": VEC, "1.8": VEC}),
    "*LOAD_NODE_POINT": (([25, 6, 1, 2.],), {"1.6": VEC, "1.7": VEC, "1.8": VEC}),
    "*LOAD_RIGID_BODY": (([2, 3, 1, 2.],), {"1.6": VEC, "1.7": VEC, "1.8": VEC}),
    "*LOAD_SEGMENT": (([1, 2., .1, 5, 6, 8, 7],), {}),
    "*LOAD_SEGMENT_SET": (([5, 1, 2., .1],), blank(1, 5, 6, 7, 8)),
    "*LOAD_SHELL_ELEMENT": (([4, 1, 2., .1],), blank(1, 5, 6, 7, 8)),
    "*LOAD_BODY_Z": (([1, 2.],), dict({"1.4": TURN, "1.5": TURN, "1.6": TURN}, **blank(1, 8))),
    "*LOAD_BODY_VECTOR": (([1, 2.], [0., .6, .8]), dict({"1.4": TURN, "1.5": TURN, "1.6": TURN}, **blank(1, 8), **blank(2, 4, 5, 6, 7, 8))),
    "*CONSTRAINED_NODAL_RIGID_BODY": (([100, "", 4],), CNRB),
    "*CONSTRAINED_NODAL_RIGID_BODY_SPC": (([100, "", 4], [1, 2, 3]), dict({"2.%d" % c: "CMO 1 에서는 지정 점을 쓰지 않는다" for c in (4, 5, 6, 7)}, **CNRB, **blank(2, 8))),
    "*CONSTRAINED_EXTRA_NODES_SET": (([2, 4],), dict({"1.3": "관성 카드가 있는 강체에서만 뜻이 있다 — 그 관성은 옮기지 않았다고 *PART_INERTIA 가 말한다"}, **blank(1, 4, 5, 6, 7, 8))),
    "*CONSTRAINED_EXTRA_NODES_NODE": (([2, 7],), dict({"1.3": "관성 카드가 있는 강체에서만 뜻이 있다 — 그 관성은 옮기지 않았다고 *PART_INERTIA 가 말한다"}, **blank(1, 4, 5, 6, 7, 8))),
    "*CONSTRAINED_RIGID_BODIES": (([2, 5],), dict({"1.3": "이끄는 파트가 *PART_INERTIA 일 때만 뜻이 있다 — 그 관성은 옮기지 않았다고 *PART_INERTIA 가 말한다"}, **blank(1, 4, 5, 6, 7, 8))),
    "*CONSTRAINED_NODE_SET": (([4, 2],), blank(1, 4, 5, 6, 7, 8)),
    "*CONSTRAINED_TIED_NODES_FAILURE": (([4, .1],), dict({"1.3": "깨짐을 재는 요소의 종류 — 깨짐을 옮기지 않았다고 늘 말한다"}, **blank(1, 4, 5, 6, 7, 8))),
    "*CONSTRAINED_INTERPOLATION": (([1, 25, 123], [1, 123, 1.], [2, 123, 1.], [3, 123, 1.], [5, 123, 1.]),
                                   dict({"1.7": "암시 해석에서 이 식을 푸는 법", "1.8": BLANK}, **{"%d.%d" % (r, c): "병진만 쓰는 독립 절점(IDOF 123)의 회전 무게" for r in (2, 3, 4, 5) for c in (6, 7, 8)})),
    "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE": (([3, 1, 3, 3], [.2, .1, 5.], []), CONTACT),
    "*CONTACT_TIED_SURFACE_TO_SURFACE_OFFSET": (([6, 1, 3, 3], [], []), dict(CONTACT, **{"2.2": TIED, "2.3": TIED, "2.4": TIED, "3.5": "솔리드인 종속 쪽은 두께를 0 으로 센다", "3.7": TIED})),
    "*CONTROL_TERMINATION": (([1.],), blank(1, 7, 8)),
    "*CONTROL_IMPLICIT_GENERAL": (([1, .1],), {}),
    "*CONTROL_IMPLICIT_AUTO": (([1],), {}),
    "*CONTROL_IMPLICIT_DYNAMICS": (([1],), {}),
    "*CONTROL_IMPLICIT_EIGENVALUE": (([5],), {"1.4": "LFLAG 가 0 이면 쓰지 않는다", "1.6": "RFLAG 가 0 이면 쓰지 않는다", "1.7": "고유치를 뽑는 법", "1.8": "고유치를 뽑는 법"}),
    "*CONTROL_IMPLICIT_SOLUTION": (([1],), {"1.%d" % c: TECH for c in range(2, 9)}),
    "*DEFINE_COORDINATE_SYSTEM": (([7, 0., 0., 0., 1., .5, 0.], [-1., 1., .3]), blank(2, 4, 5, 6, 7, 8)),
    "*DEFINE_COORDINATE_VECTOR": (([7, 1., .5, 0., -1., 1., .3],), {}),
    "*DEFINE_COORDINATE_NODES": (([7, 1, 6, 3],), blank(1, 7, 8)),
    "*DEFINE_BOX": (([4, .19, .58, .19, .58, 1.05, 1.7],), blank(1, 8)),
}


def sweep_deck():
    """칸 쓸기의 바탕 — (메시 · 재질 · 세트, 카드마다의 해석 설정, 카드마다 함께 있어야 하는 카드)"""
    m = Mesh()
    m.box(1, (0, 0, 0))                                                       # 절점 1 ~ 8
    m.box(2, (3, 0, 0))                                                       # 강체 9 ~ 16
    m.box(3, (0, 0, 1.6))                                                     # 17 ~ 24
    m.plate(4, (0, 3, 0))                                                     # 셸 25 ~ 28
    m.box(5, (6, 0, 0))                                                       # 강체 29 ~ 36
    m.box(6, (.2, .2, 1.1), (.4, .4, .7))                                     # 37 ~ 44 — 1 위에 틈 .1
    fixed = m.text(rigid=(2, 5)) + MATS + mat_rigid() + ONE + nset(2, [5, 6, 7, 8, 25, 26]) + nset(3, [6, 25]) + nset(4, [7, 8, 27]) + "*SET_SEGMENT\n" + c10(5) + "\n" + c10(5, 6, 8, 7) + "\n"
    ctl = {"*CONTROL_IMPLICIT_EIGENVALUE": static(), "*CONTROL_IMPLICIT_SOLUTION": static(), "*CONTROL_IMPLICIT_AUTO": static(), "*CONTROL_IMPLICIT_DYNAMICS": static(), "*CONTROL_IMPLICIT_GENERAL": endtim(1.), "*CONTROL_TERMINATION": rows("*CONTROL_IMPLICIT_GENERAL", (1, .1))}
    more = {k: rows("*BOUNDARY_SPC_NODE", (1, 7, 0, 1, 0)) for k in CELLS if k.startswith("*DEFINE_COORDINATE")}
    more["*DEFINE_BOX"] = rows("*INITIAL_VELOCITY", (0, 0, 4), (1.,))
    return fixed, ctl, more


def section_k(binary, wd):
    print("[K 칸 쓸기]")
    fixed, ctl, more = sweep_deck()
    n = 0

    def snap(target, control, kw, r):
        _rc, text, rep = run(binary, wd, target, fixed + control + more.get(kw, "") + rows(kw, *r))
        return "\n".join(l for l in "".join(text).split("\n") if l[:2] != "**" and l[:1] != "!"), [(c["keyword"], c["class"], c["why"]) for c in rep["cards"]], rep.get("error")
    for kw, (base, allow) in CELLS.items():
        for t in BOTH:
            for control in [ctl[kw]] if kw in ctl else [endtim(1.), static()] if kw.startswith("*CONTACT") else [static() if t == "ansys" and not kw.startswith(("*INITIAL", "*DEFINE_BOX")) else endtim(1.)]:
                name = "%s%s — %s" % (t, "(암시)" if "IMPLICIT" in control + kw else "", kw)
                first, silent = snap(t, control, kw, base), []
                check("K-1 %s: 바탕 카드를 옮긴다" % name, not first[2] and [c for c in first[1] if c[0] == kw][0][1] in ("exact", "approx"), [c for c in first[1] if c[0] == kw])
                zero = snap(t, control, kw, [[0.0 if x == "" else x for x in list(r) + [""] * (8 - len(r))] for r in base])
                check("K-2 ★%s: 빈 칸에 0.0 을 적은 덱은 빈 칸과 같다(0 은 기본값이다)" % name, zero == first, [(x, y) for x, y in zip(zero, first) if x != y])
                for r in range(len(base)):
                    for c in range(8):
                        if r == c == 0:
                            continue
                        old = base[r][c] if c < len(base[r]) else ""
                        tries = (1, 7, -1., .4) if old == "" else (old * 1.1 if isinstance(old, float) and old else old + 1,)
                        dull = []
                        for v in tries:
                            new = [list(x) + [""] * (8 - len(x)) for x in base]
                            new[r][c] = v
                            n += 1
                            if snap(t, control, kw, new) == first:
                                dull.append(v)
                        if os.environ.get("SWEEP") and dull:
                            print("      %d.%d %s" % (r + 1, c + 1, dull))
                        if len(dull) == len(tries):
                            silent.append("%d.%d" % (r + 1, c + 1))
                check("K-3 ★%s: 말없이 지나는 칸은 까닭이 적힌 것뿐이다" % name, not set(silent) - set(allow), sorted(set(silent) - set(allow)))
                check("K-4 %s: 까닭 목록에 남는 것이 없다" % name, not set(allow) - set(silent), sorted(set(allow) - set(silent)))
    print("  (칸 쓸기 %d 번)" % n)


def section_l(binary, wd):
    print("[L ANSYS 의 두 파일 — .cdb 와 하중 파일]")
    # 닫힌 면 전체의 압력 — 모서리 요소는 걸 면이 둘 셋이라 SF 한 번으로는 걸 수 없다(되읽개가 SF 마다 요소 하나에 면 하나인지 본다)
    for n in ((3, 2, 2), (1, 1, 1), (3, 1, 2)):
        m = Mesh()
        g = m.box(1, (0, 0, 0), n=n)
        want = {}
        for axis in range(3):
            u, v = [q for q in range(3) if q != axis]
            for side in (0, n[axis]):
                for a in range(n[u]):
                    for b in range(n[v]):
                        key = []
                        for x, y in ((a, b), (a + 1, b), (a + 1, b + 1), (a, b + 1)):
                            q = [0, 0, 0]
                            q[axis], q[u], q[v] = side, x, y
                            key.append(g[tuple(q)])
                        want[frozenset(key)] = (key, [(1 if side == 0 else -1) * (k == axis) for k in range(3)])
        segs = []
        for key, inward in want.values():                    # 덱의 감김을 바깥 법선에 맞춘다
            x = [m.n[k] for k in key]
            segs.append(key if dot(cross(sub(x[2], x[0]), sub(x[3], x[1])), inward) < 0 else key[::-1])
        body = m.text() + MATS + endtim(1.) + curve(2, [(0, 0), (1, 1)]) + rows("*SET_SEGMENT", (9,), *segs) + rows("*LOAD_SEGMENT_SET", (9, 2, 8.))
        o, rep = read(binary, wd, "ansys", body)
        got, rest = total(o, want)
        check("L-1 ★닫힌 면 전체의 압력(%d×%d×%d) — 면마다 꼭 한 번, 안쪽으로" % n, not rest and len(o.push) == len(want) and all(a and vec(a, [4 * x for x in want[k][1]]) for k, a in got.items()), (rest, got))
    tet = "*NODE\n" + "".join("%8d%16.9g%16.9g%16.9g\n" % (i + 1, *x) for i, x in enumerate([(0, 0, 0), (2, 0, 0), (0, 2, 0), (0, 0, 2), (1, 0, 0), (1, 1, 0), (0, 1, 0), (1, 0, 1), (0, 1, 1), (0, 0, 1)])) + \
        "*ELEMENT_SOLID\n%8d%8d\n" % (1, 1) + "".join("%8d" % x for x in range(1, 11)) + "\n*PART\np1\n" + c10(1, 3, 1) + "\n*SECTION_SOLID\n" + c10(3, 16) + "\n" + MATS
    o, rep = read(binary, wd, "ansys", tet + endtim(1.) + ONE + rows("*LOAD_SEGMENT", (1, 3., 0., 1, 3, 2)))
    comp = [q for k, (_t, q) in o.comp.items() if k == "PRESS1_N"]
    check("L-2 ★10 절점 사면체 — SF 의 묶음에 중간 절점까지 든다(없으면 면이 걸리지 않는다)", comp == [{1, 2, 3, 5, 6, 7}] and len(o.push) == 1 and vec(o.push[0][1](.5), [0, 0, 3]) and "나뉨이 다르다" in why(rep, "*LOAD_SEGMENT"), (comp, [f(.5) for _r, f in o.push]))

    m, g, bot, top = one()
    held = nset(1, bot) + rows("*BOUNDARY_SPC_SET", (1, 0, 1, 1, 1))
    load = nset(2, top) + rows("*LOAD_NODE_SET", (2, 1, 1, 2.))
    second, first = os.path.join(wd, "o_loads.inp"), os.path.join(wd, "o.cdb")

    def again(cards, strict=False):                          # 앞 산출을 지우지 않고 다시 낸다
        with open(os.path.join(wd, "d.k"), "w") as f:
            f.write("*KEYWORD\n" + m.text() + MATS + static() + ONE + held + cards + "*END\n")
        with open(os.path.join(wd, "o.yaml"), "w") as f:
            f.write("model: d.k\ntarget: ansys\noutput: o.cdb\nreport: o.json\n" + ("strict: true\n" if strict else ""))
        p = subprocess.run([binary, "export_solver", "o.yaml"], cwd=wd, capture_output=True, timeout=600)
        return p.returncode, p.stdout.decode("utf-8", "replace"), json.load(open(os.path.join(wd, "o.json"), encoding="utf-8"))
    rc, out, rep = again(load)
    a, b = open(first).read(), open(second).read()
    check("L-3 ★하중이 있으면 둘이다 — 화면 · 보고 · .cdb 머리가 둘째 파일을 말하고, 해석 설정은 둘째에만 있다", rep["loads_file"] == "o_loads.inp" and "o_loads.inp" in out and "_loads.inp" in a and "/SOLU" not in a and "\nANTYPE,STATIC\n" in b, out)
    check("L-4 ★하중 파일은 어디에도 절점 · 요소 번호를 쓰지 않고 7 비트 글자뿐이다", not re.search(r"(?m)^(D|F|IC|SF|SFE|CMACEL|CMSEL,S),\d", b) and b.isascii(), b)
    rc, out, rep = again(load, strict=True)
    check("L-5 strict 로 멈추면 앞 두 파일을 건드리지 않는다", rc == 1 and (open(first).read(), open(second).read()) == (a, b) and rep["loads_file"] is None, (rc, rep["loads_file"]))
    rc, out, rep = again("")
    c = open(first).read()
    check("L-6 ★하중이 없는 덱을 같은 이름으로 다시 내면 앞 실행의 하중 파일을 지우고 말한다 · 해석 설정은 .cdb 꼬리에", not os.path.exists(second) and "지웠다" in out and rep["loads_file"] is None and "/SOLU\nANTYPE,STATIC\n" in c and c.endswith("OUTRES,ALL,ALL\nFINISH\n"), out)
    with open(second, "w") as f:
        f.write("! mine\n")
    again("")
    check("L-7 우리가 쓰지 않은 같은 이름의 파일은 남긴다", open(second).read() == "! mine\n")
    os.replace(os.path.join(wd, "d.k"), second)
    keep = open(second).read()
    with open(os.path.join(wd, "o.yaml"), "w") as f:
        f.write("model: o_loads.inp\ntarget: ansys\noutput: o.cdb\nreport: o.json\n")
    p = subprocess.run([binary, "export_solver", "o.yaml"], cwd=wd, capture_output=True, timeout=600)
    check("L-8 ★입력 덱의 이름이 하중 파일의 이름과 같으면 쓰지 않고 멈춘다", p.returncode == 1 and open(second).read() == keep, p.returncode)
    os.remove(second)
    # 번호 칸이 꽉 찬 덱 — 파일럿 절점 · 표적 요소는 아래의 빈 번호를 받는다
    top_ = 999999999
    m, g, bot, top = one()
    text = m.text(rigid=(1,)).replace("*NODE\n", "*NODE\n%d,5.,5.,5.\n" % top_)
    o, rep = read(binary, wd, "ansys", text + MATS + mat_rigid() + endtim(1.))
    check("L-9 ★절점 번호가 상한에 닿은 덱 — 파일럿은 빈 번호를 받고 칸이 붙지 않는다", o.rigid and o.rigid[0]["ref"] not in o.rigid[0]["nodes"] and o.rigid[0]["ref"] < top_ and top_ in o.nodes, o.rigid)
    m = Mesh()
    for k in (1, 2):                                       # 강체 둘 — 상한 바로 아래라 앞의 것은 상한을, 뒤의 것은 빈 번호를 받는다
        m.box(k, (0, 0, 2. * k))
    text = m.text(rigid=(1, 2))
    for t in ("abaqus", "ansys"):
        for top, name in ((top_, "닿은"), (top_ - 1, "하나 모자란")):
            o, rep = read(binary, wd, t, text.replace("*NODE\n", "*NODE\n%d,5.,5.,5.\n" % top) + MATS + mat_rigid() + endtim(1.))
            ref = [r["ref"] for r in o.rigid]
            check("L-9b ★%s — 상한에 %s 덱의 강체 둘: 기준 절점이 상한을 넘지 않고 서로 다른 빈 번호다" % (t, name), len(set(ref)) == 2 and (top == top_ or max(ref) == top_) and max(ref) <= top_ and
                  top not in ref and not set(ref) & set(m.n) and all(r in o.nodes for r in ref) and top in o.nodes, (ref, sorted(o.nodes)[-3:]))
    # Mechanical 로 오지 않는 것 — 보고가 센다
    m = Mesh()
    a_, b_, p_ = m.box(1, (0, 0, 0)), m.box(2, (0, 0, 1.02)), m.plate(3, (0, 0, 2.2))
    cards = m.text() + MATS + static() + rows("*CONTACT_TIED_SURFACE_TO_SURFACE", (1, 2, 3, 3), (), ()) + rows("*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE", (2, 3, 3, 3), (.3, .2, 5.), ())
    o, rep = read(binary, wd, "ansys", cards)
    miss = {q["what"]: q["count"] for q in rep["target_detail"]["mechanical"]["not_imported"]}
    check("L-10 ★보고가 Mechanical 로 오지 않는 것을 센다(마찰 감쇠 · 묶음의 찾는 거리 · 셸 두께)", miss == {"friction_decay": 1, "tie_search_distance": 1, "contact_shell_thickness": 1} | ({"tie_translation_only": 1} if not o.ties[0]["rotation"] else {}) and rep["target_detail"]["mechanical"]["checked"] is False, miss)


def section_m(binary, wd):
    print("[M 카드의 차례와 끝 시각 — 말없이 틀리던 자리]")
    import itertools
    m, g, bot, top = one()
    body = m.text() + MATS + ONE + nset(1, bot) + nset(2, top)
    pm, kw = rows("*BOUNDARY_PRESCRIBED_MOTION_SET", (2, 3, 2, 1)), "*BOUNDARY_PRESCRIBED_MOTION_SET"
    said = lambda rep: sorted((c["keyword"], c["class"], tuple(c["why"])) for c in rep["cards"])

    def step(t, o):
        return [x for p, s in o.steps for x in [p] + [q for q in s if q[0] in ("DYNAMIC", "STATIC", "FREQUENCY")]] if t == "abaqus" else o.sol
    # 해석 카드는 어느 차례로 적혀도 같은 모델과 같은 대장이다 — 끝 시각으로 판단하는 칸(DT0 0 · TDYDTH · TDYBUR)이 있는 카드까지
    dyn = rows("*CONTROL_IMPLICIT_DYNAMICS", (1, .6, .38, 0., .5, .6))
    groups = {"동적": (endtim(1.), rows("*CONTROL_IMPLICIT_GENERAL", (1,)), dyn, rows("*CONTROL_IMPLICIT_AUTO", (1,))),
              "정적": (endtim(.01), rows("*CONTROL_IMPLICIT_GENERAL", (1,)), rows("*CONTROL_IMPLICIT_SOLUTION", (1,)), rows("*CONTROL_IMPLICIT_AUTO", (1,))),
              "고유치": (endtim(1000.), rows("*CONTROL_IMPLICIT_GENERAL", (1,)), rows("*CONTROL_IMPLICIT_EIGENVALUE", (5,)))}
    for t in BOTH:
        for name, cards in groups.items():
            got = []
            for order in itertools.permutations(cards):
                o, rep = read(binary, wd, t, body + "".join(order[:-1]) + (pm if name != "고유치" else "") + order[-1])
                got.append((step(t, o), said(rep), {k: at(f, (0, .3, 1.)) for k, (_q, f) in o.motion.items()}))
            check("M-1 ★%s — 해석 카드의 차례를 바꿔도 산출과 대장이 같다(%s · %d 가지)" % (t, name, len(got)), all(x == got[0] for x in got), [x[:2] for x in got if x != got[0]][:1] + [got[0][:2]])
        o, rep = read(binary, wd, t, body + dyn + rows("*CONTROL_IMPLICIT_GENERAL", (1,)) + endtim(1000.))
        k = card(rep, "*CONTROL_IMPLICIT_DYNAMICS")
        dt = float(step(t, o)[1][2][0][0]) if t == "abaqus" else float(o.sol["DELTIM"][0])
        check("M-2 ★%s — 끝 시각 카드가 뒤에 와도 동적 항을 끄는 시각을 말하고, 처음 간격은 말한 대로 끝 시각의 1/100 이다" % t, k["class"] == "dropped" and "TDYDTH" in " ".join(k["why"]) and close(dt, 10.) and "1/100" in why(rep, "*CONTROL_IMPLICIT_GENERAL"), (k, dt))
        # 같은 카드가 둘이면 뒤의 것 하나로 한결같이
        o, rep = read(binary, wd, t, body + endtim(5.) + rows("*CONTROL_IMPLICIT_SOLUTION", (1,)) + static(2., .25) + rows("*CONTROL_IMPLICIT_SOLUTION", (12,)) + pm)
        lin = o.steps[0][0]["NLGEOM"] == "NO" if t == "abaqus" else o.sol["NLGEOM"] == ["OFF"]
        end = step(t, o)[1][2][0][1] if t == "abaqus" else o.sol["TIME"][0]
        check("M-3 ★%s — 해석 카드가 두 번이면 뒤의 것만 쓰고, 앞의 것은 근사로 말한다" % t, end == "2." and not lin and [card(rep, "*CONTROL_TERMINATION", q)["class"] for q in (0, 1)] == ["approx", "exact"] and "또 있다" in why(rep, "*CONTROL_TERMINATION") and "또 있다" in why(rep, "*CONTROL_IMPLICIT_SOLUTION"), (end, lin, [(c["keyword"], c["class"], c["why"]) for c in rep["cards"] if "CONTROL" in c["keyword"]]))
        # 끝 시각을 모르는 덱 — 없는 덱과 읽지 못한 덱(&변수). 시각이 드는 칸은 말없이 버리지 않는다
        for what, ctl in (("없는", ""), ("변수인", rows("*CONTROL_TERMINATION", ("&tend",))), ("변수인 정적", rows("*CONTROL_TERMINATION", ("&tend",)) + rows("*CONTROL_IMPLICIT_GENERAL", (1, .1)))):
            for text, k, word in ((rows(kw, (2, 3, 2, 1, 1., 0, .5)), kw, "DEATH"), (rows("*CONSTRAINED_NODE_SET", (2, 7, .5)), "*CONSTRAINED_NODE_SET", "TF")):
                o, rep = read(binary, wd, t, body + ctl + text)
                check("M-4 ★%s — 끝 시각이 %s 덱의 %s 는 못 옮김으로 말한다" % (t, what, word), not o.motion and not o.eq and card(rep, k)["class"] == "dropped" and (word in why(rep, k) or "스텝" in why(rep, k)), (o.motion, o.eq, card(rep, k)))
            o, rep = read(binary, wd, t, body + ctl + rows(kw, (2, 3, 2, 1, 1., 0, 1e28)) + rows("*CONSTRAINED_NODE_SET", (1, 7, 1e20)))
            check("M-5 %s — 기본값(1e28 · 1e20)은 끝 시각이 %s 덱에서도 시각이 아니다" % (t, what), len(o.eq) == 9 and (t == "abaqus" or len(o.motion) == 4), (o.eq, card(rep, kw), card(rep, "*CONSTRAINED_NODE_SET")))
            if ctl:
                k = card(rep, "*CONTROL_TERMINATION")
                check("M-6 ★%s — 끝 시각이 %s 덱은 스텝을 쓰지 않고 까닭을 말한다" % (t, what), not (o.steps if t == "abaqus" else o.sol) and k["class"] == "dropped" and ("&tend" in " ".join(k["why"]) or t == "ansys" and "정적" not in what), (step(t, o), k))
        if t == "ansys":
            o, rep = read(binary, wd, t, body + ctl + rows(kw, (2, 3, 0, 1)))
            check("M-7 ★ansys — 끝 시각을 모르는 정적 덱의 속도는 적분하지 않고 못 옮김으로 말한다", not o.motion and card(rep, kw)["class"] == "dropped" and "적분" in why(rep, kw), (card(rep, kw), {k: at(f, (0, 1)) for k, (_q, f) in o.motion.items()}))
        # OFFA — LS-DYNA 가 만드는 두 0 점은 옮긴 첫 점이 그 뒤일 때만 뜻이 있다
        for offa, pts, want, cls in ((.25, [(-1, 0), (1, 4)], lambda x: 2 * (x + .75) if x < 1.25 else 0, "approx"), (.25, [(0, 1), (.5, 1)], lambda x: 1 if .25 <= x <= .75 else 0, "exact"), (.5, [(-.2, 1), (.3, 1)], lambda x: 1 if .3 <= x <= .8 else 0, "approx"),
                                     (.25, [(.1, 1), (.5, 1)], lambda x: min(1, (x - .24975) / .10025) if .24975 <= x <= .75 else 0, "exact")):
            o, rep = read(binary, wd, t, m.text() + MATS + endtim(2.) + curve(1, pts, 0, "", "", offa) + nset(2, top) + rows("*LOAD_NODE_SET", (2, 3, 1, 2.)))
            f = [q for (_n, _d), q in o.force.items()][0][0]
            tabs = list(o.amp.values())[0] if t == "abaqus" else [v for (k, c), v in sorted(o.tab["TAB1"].items()) if c == 0]
            tabs = [x[0] for x in tabs] if t == "abaqus" else tabs
            xs = (0, .1, .2, .28, .34, .4, .7, .78, 1.2, 1.3, 1.9)
            check("M-8 ★%s — OFFA %g · 첫 점 %g — 시간이 거꾸로 가지 않고 값이 덱의 것이다" % (t, offa, pts[0][0]), tabs == sorted(set(tabs)) and vec(at(f, xs), [2 * want(x) for x in xs], 1e-5) and card(rep, "*DEFINE_CURVE")["class"] == cls, (tabs, at(f, xs), [2 * want(x) for x in xs], card(rep, "*DEFINE_CURVE")))
        # 국소 좌표계의 구속도 강제 운동과 겹치면 전역 구속과 같은 말을 한다
        cs = rows("*DEFINE_COORDINATE_VECTOR", (8, 1., 1., 0., -1., 1., 0.))
        for spc in (rows("*BOUNDARY_SPC_NODE", (top[0], 0, 1, 1)), rows("*BOUNDARY_SPC_NODE", (top[0], 8, 1, 1))):
            o, rep = read(binary, wd, t, m.text() + MATS + endtim(1.) + ONE + cs + spc + rows("*BOUNDARY_PRESCRIBED_MOTION_NODE", (top[0], 1, 2, 1)))
            words = " ".join(why(rep, k) for k in ("*BOUNDARY_SPC_NODE", "*BOUNDARY_PRESCRIBED_MOTION_NODE"))
            check("M-9 ★%s — SPC(%s)와 강제 운동이 같은 자유도에 겹치면 운동만 걸고 말한다" % (t, "국소" if spc.split()[2] == "8" else "전역"), o.fixed == {(top[0], 2)} and set(o.motion) == {(top[0], 1)} and "SPC 로도" in words, (o.fixed, set(o.motion), words))
        # 마찰 — 말한 식과 산출이 다르면 말한다
        q = Mesh()
        q.box(1, (-1, -1, 0), (3, 3, 1), (3, 3, 1))
        q.box(2, (.2, .2, 1.1), (.5, .5, 1))
        con = "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE"
        for (fs, fd, dc), word in (((.3, 0., 5.), "FS 로 냈다"), ((0., .2, 5.), "FD 로 냈다"), ((.1, .2, 5.), "보다 크다"), ((.3, .2, 5.), ""), ((.3, .2, 0.), "")):
            o, rep = read(binary, wd, t, q.text() + MATS + static() + rows(con, (2, 1, 3, 3), (fs, fd, dc), ()))
            a, b, c = o.contacts[0]["mu"]
            mu = lambda v, a=a, b=b, c=c: b + (a - b) * math.exp(-c * v)
            true = lambda v: fd + (fs - fd) * math.exp(-dc * v)
            same = vec([mu(v) for v in (0, .1, 1.)], [true(v) for v in (0, .1, 1.)])
            # ANSYS 의 FACT 0 은 1 이다 — 되읽개는 0 을 없는 칸으로 읽는다
            check("M-10 ★%s — 마찰 FS %g · FD %g · DC %g — 식이 같거나 다르다고 말한다" % (t, fs, fd, dc), (same and (word in why(rep, con) or t == "abaqus" and word != "보다 크다")) or (not same and t == "ansys" and word and word in why(rep, con)), ((a, b, c), why(rep, con)))
        # 처음 속도 · 구속을 푸는 카드의 차례는 위의 순열이 본다. 동적 암시 해석의 표는 둥글리지 않는다
    o, rep = read(binary, wd, "abaqus", body + static() + rows("*CONTROL_IMPLICIT_DYNAMICS", (1,)) + pm)
    amps = [p for k, p, _r in o.cards if k == "AMPLITUDE"]
    check("M-11 ★abaqus — 직접 적분 동적 해석의 시간 표는 SMOOTH=0 이다(기본 0.25 는 꼭대기를 깎는다)", amps and all(float(p.get("SMOOTH", .25)) == 0 for p in amps), amps)


def section_n(binary, wd):
    print("[N 강체에 더한 절점 — *CONSTRAINED_EXTRA_NODES]")
    m = Mesh()
    a, b, s = m.box(1, (0, 0, 0)), m.box(2, (3, 0, 0)), m.plate(3, (0, 3, 0))
    far = m.node(9., 9., 9.)
    base = m.text(rigid=(2,)) + MATS + mat_rigid() + endtim(1.)
    kw = "*CONSTRAINED_EXTRA_NODES_"
    hold = [a[1, 0, 0], a[1, 1, 0]]
    turning = [s[0, 0], s[1, 0]]
    for t in BOTH:
        o, rep = read(binary, wd, t, base + nset(7, hold + turning) + rows(kw + "SET", (2, 7)) + rows(kw + "NODE", (2, far)))
        want = set(b.values()) | set(hold) | set(turning) | {far}
        r = o.rigid[0] if o.rigid else {"nodes": set()}
        check("N-1 ★%s — 더한 절점이 강체 파트의 절점과 한 강체에 든다" % t, len(o.rigid) == 1 and r["nodes"] == want and card(rep, kw + "SET")["class"] == "exact" and card(rep, kw + "NODE")["class"] == "exact", (sorted(want - r["nodes"]), [(c["keyword"], c["class"], c["why"]) for c in rep["cards"]][-3:]))
        if t == "abaqus" and o.rigid:
            check("N-2 ★abaqus — 회전이 있는 절점은 TIE, 없는 절점은 PIN", r["tie"] == set(turning) and r["pin"] == set(hold) | {far}, r)
        # 무게중심 — 강체 토막(질량 1) + 더한 절점에 모인 연성 요소의 몫(솔리드 1/8 씩 둘 · 셸 두께 .1 의 1/4 씩 둘)
        w = [(1., (3.5, .5, .5))] + [(1 / 8, m.n[n]) for n in hold] + [(.1 / 4, m.n[n]) for n in turning]
        c = [sum(k * x[i] for k, x in w) / sum(k for k, _x in w) for i in range(3)]
        check("N-3 ★%s — 무게중심은 더한 절점의 질량까지 센다" % t, o.rigid and vec(o.nodes[r["ref"]], c), (o.rigid and o.nodes[r["ref"]], c))
        o, rep = read(binary, wd, t, base + ONE + nset(7, hold) + rows(kw + "SET", (2, 7)) + rows("*BOUNDARY_SPC_NODE", (hold[0], 0, 1)) + rows("*LOAD_NODE_POINT", (hold[1], 3, 1, 5.)))
        check("N-4 %s — 더한 절점에 건 구속은 기준 절점으로 · 힘은 그 절점에" % t, o.fixed == {(o.rigid[0]["ref"], 1)} and list(o.force) == [(hold[1], 3)], (o.fixed, o.force))
        for r, word in (((1, 7), "강체(*MAT_RIGID) 파트가 아니다"), ((9, 7), "강체(*MAT_RIGID) 파트가 아니다"), ((2, 77), "세트 77")):
            o, rep = read(binary, wd, t, base + nset(7, hold) + rows(kw + "SET", r))
            check("N-5 %s — 읽을 수 없는 카드(%s)는 못 옮김으로 말한다" % (t, word), card(rep, kw + "SET")["class"] == "dropped" and word in why(rep, kw + "SET") and o.rigid[0]["nodes"] == set(b.values()), why(rep, kw + "SET"))
        o, rep = read(binary, wd, t, base + nset(7, hold) + rows("*CONSTRAINED_NODAL_RIGID_BODY", (100, 0, 7)) + rows(kw + "SET", (2, 7)))
        nodes = [n for q in o.rigid for n in q["nodes"]]
        check("N-6 %s — 한 절점이 강체 둘에 들지 않고, 뺀 쪽이 말한다" % t, len(nodes) == len(set(nodes)) and "dropped" in (card(rep, kw + "SET")["class"], card(rep, "*CONSTRAINED_NODAL_RIGID_BODY")["class"]), o.rigid)
        for iv, vz in ((0, None), (1, -4.)):
            o, rep = read(binary, wd, t, base + nset(7, hold) + rows(kw + "SET", (2, 7)) + rows("*INITIAL_VELOCITY_GENERATION", (2, 2, 0., 0., 0., -4., iv), (0.,)))
            got = o.v0.get((o.rigid[0]["ref"], 3), 0)
            check("N-7 ★%s — 파트에 준 처음 속도(IVATN %d)는 %s" % (t, iv, "더한 절점까지 간다" if iv else "더한 절점에 가지 않아 운동량으로 줄고, 그렇게 말한다"), close(got, vz) if iv else -4 < got < -3 and "운동량" in why(rep, "*INITIAL_VELOCITY_GENERATION"), (got, why(rep, "*INITIAL_VELOCITY_GENERATION")))


def section_o(binary, wd):
    print("[O 점으로 적지 않은 곡선]")
    m = Mesh()
    m.box(1, (0, 0, 0))
    base = m.text() + MATS + endtim(1.) + rows("*LOAD_NODE_POINT", (1, 1, 55, 1.))
    steel = m.text() + rows("*MAT_PIECEWISE_LINEAR_PLASTICITY", (1, "7.85E-9", 2.1e5, .3), (0, 0, 55)) + "\n\n" + endtim(1.)
    line = lambda *v: curve(55, [(0, 1), (1, 1)]).replace(c10(55), c10(55, *v), 1)
    forms = {"*DEFINE_CURVE_SMOOTH": rows("*DEFINE_CURVE_SMOOTH", (55, 0, 1., 0, 1., .1)), "*DEFINE_CURVE_FUNCTION": rows("*DEFINE_CURVE_FUNCTION", (55,)) + "SIN(TIME)\n",
             "*DEFINE_FUNCTION": rows("*DEFINE_FUNCTION", (55,)) + "f(t)=2.*t\n", "*DEFINE_CURVE_FUNCTION_TITLE": "*DEFINE_CURVE_FUNCTION_TITLE\nramp\n" + c10(55) + "\nTIME\n"}
    for t in BOTH:
        for kw, text in forms.items():
            said = kw.replace("_TITLE", "")
            o, rep = read(binary, wd, t, base + text)
            w = why(rep, "*LOAD_NODE_POINT")
            check("O-1 ★%s — %s 로 정의한 곡선은 「덱에 없다」 가 아니라 그 이름을 말한다" % (t, kw), not o.force and card(rep, "*LOAD_NODE_POINT")["class"] == "dropped" and said in w and "덱 결함" not in w and "덱에 없다" not in w, w)
            w = why(read(binary, wd, t, steel + text)[1], "*MAT_PIECEWISE_LINEAR_PLASTICITY")
            check("O-2 ★%s — 재질의 곡선도 같다(%s)" % (t, kw), said in w and "덱에 없다" not in w, w)
        o, rep = read(binary, wd, t, base)
        check("O-3 %s — 정말 없는 곡선은 덱 결함이다" % t, why(rep, "*LOAD_NODE_POINT").startswith("덱 결함") and "55" in why(rep, "*LOAD_NODE_POINT"), why(rep, "*LOAD_NODE_POINT"))
        smooth = rows("*SET_NODE_LIST_SMOOTH", (77,), (1, 2, 3)) + rows("*BOUNDARY_SPC_SET", (77, 0, 1, 1, 1))
        w = why(read(binary, wd, t, base + smooth)[1], "*BOUNDARY_SPC_SET")
        check("O-5 ★%s — *SET_NODE_LIST_SMOOTH 의 세트는 「덱에 없다」 가 아니라 읽지 않는 꼴이라고 말한다" % t, "77" in w and "_SMOOTH" in w and "덱에 없다" not in w and "덱 결함" not in w, w)
        w = why(read(binary, wd, t, base + smooth.replace(c10(77), c10(78), 1))[1], "*BOUNDARY_SPC_SET")
        check("O-6 %s — 정말 없는 세트는 덱 결함이다" % t, "세트 77 이 덱에 없다" in w and w.startswith("덱 결함"), w)
        # 카드를 읽지 못한 세트를 더하는 세트 — 남은 것만으로 다 풀었다고 하면 구속이 덱보다 적은 절점에 걸린다
        spc, two, both = rows("*BOUNDARY_SPC_SET", (10, 0, 1, 1, 1)), nset(2, (5, 6)), rows("*SET_NODE_ADD", (10,), (1, 2))
        press, seg = rows("*LOAD_SEGMENT_SET", (10, 1, 1.)) + ONE, lambda i, *q: rows("*SET_SEGMENT", (i,), *q)
        blind, some = rows("*SET_NODE_LIST", (1,), (1, "&nope", 3)), "*SET_NODE_LIST_COLLECT"
        for name, sets, kw, use, word in (("변수를 쓴 세트", blind + two + both, "*SET_NODE_ADD", spc, "변수 참조"), ("번호가 변수인 세트", rows("*SET_NODE_LIST", ("&sid",), (1, 2, 3)) + two + both, "*SET_NODE_ADD", spc, "번호를 읽지 못한"),
                                          ("겹쳐 더한 세트", blind + two + rows("*SET_NODE_ADD", (9,), (1, 2)) + rows("*SET_NODE_ADD", (10,), (9, 2)), "*SET_NODE_ADD", spc, "변수 참조"),
                                          ("앞 블록을 읽지 못한 _COLLECT", rows(some, (10,), (1, "&nope", 3)) + rows(some, (10,), (5, 6)), some, spc, "변수 참조"),
                                          ("뒤 블록을 읽지 못한 _COLLECT", rows(some, (10,), (5, 6)) + rows(some, (10,), (1, "&nope", 3)), some, spc, "변수 참조"),
                                          ("세그먼트 세트", seg(1, (1, 2, "&nope", 4)) + seg(2, (5, 6, 7, 8)) + rows("*SET_SEGMENT_ADD", (10,), (1, 2)), "*SET_SEGMENT_ADD", press, "변수 참조"),
                                          ("매끈한 세트", rows("*SET_NODE_LIST_SMOOTH", (1,), (1, 2, 3)) + two + both, "*SET_NODE_ADD", spc, "_SMOOTH")):
            o, rep = read(binary, wd, t, base + sets + use)
            on = use.split("\n")[0]
            check("O-7 ★%s — 읽지 못한 것을 더한 세트와 그 세트에 건 카드는 옮기지 않고 까닭을 말한다(%s)" % (t, name),
                  all(card(rep, k)["class"] == "dropped" and word in why(rep, k) for k in (kw, on)) and "덱에 없" not in why(rep, kw).replace("덱에 없는 번호가 그것인지", ""), (why(rep, kw), why(rep, on)))
        o, rep = read(binary, wd, t, base + two + rows("*SET_NODE_ADD", (10,), (7, 2)) + spc)
        check("O-8 %s — 정말 없는 세트를 더하면 전처럼 나머지로 만들고 그 번호를 말한다" % t, card(rep, "*SET_NODE_ADD")["class"] == "approx" and "세트 7" in why(rep, "*SET_NODE_ADD") and card(rep, "*BOUNDARY_SPC_SET")["class"] == "exact", why(rep, "*SET_NODE_ADD"))
        o, rep = read(binary, wd, t, base + rows("*SET_NODE_LIST", ("&sid",), (1, 2, 3)) + two + nset(1, (3, 4)) + both + spc)
        check("O-9 %s — 더하는 세트가 다 있으면 번호를 읽지 못한 다른 세트는 상관없다" % t, card(rep, "*SET_NODE_ADD")["class"] == "exact" and card(rep, "*BOUNDARY_SPC_SET")["class"] == "exact", (why(rep, "*SET_NODE_ADD"), why(rep, "*BOUNDARY_SPC_SET")))
        # 번호를 읽지 못한 세트는 번호의 범위로 더하는 세트(Vol_I 43-48)와 같은 번호를 모으는 _COLLECT(43-2)에만 들 수 있다 — 종류째로 가르면 멀쩡한 세트까지 빠지고 모자란 세트는 지나간다
        plist = lambda i, *q: rows("*SET_PART_LIST", (i,), q)
        padd = lambda i, *q: rows("*SET_PART_ADD", (i,), q)
        three = Mesh()
        for i in (1, 2, 3):
            three.box(i, (0, 0, 3 * i))
        pbase, move = three.text() + MATS + endtim(1.), rows("*INITIAL_VELOCITY_GENERATION", (4, 1, 0., 0., 0., -4., 0), (0.,))
        hidden, wide = plist("&psid", 1) + plist(2, 1) + plist(3, 2), padd(9, 2, -3)
        o, rep = read(binary, wd, t, pbase + hidden + padd(4, 2, 3) + wide + move)
        check("O-10 ★%s — 다른 세트가 번호의 범위로 더해도, 이름을 댄 세트만 더하는 세트는 그대로다" % t, card(rep, "*SET_PART_ADD")["class"] == "exact" and card(rep, "*SET_PART_ADD", 1)["class"] == "dropped" and "세트 4" not in why(rep, "*INITIAL_VELOCITY_GENERATION") and len(o.v0) > 0, (why(rep, "*SET_PART_ADD"), why(rep, "*INITIAL_VELOCITY_GENERATION")))
        o, rep = read(binary, wd, t, base + rows("*SET_NODE_LIST", ("&sid",), (1, 2)) + two + nset(3, (7, 8)) + rows("*SET_NODE_ADD", (10,), (2, 3)) + rows("*SET_NODE_ADD", (9,), (2, -3)) + spc)
        check("O-10 ★%s — 다른 절점 세트가 잘못 적은 음수를 들고 있어도 같다" % t, card(rep, "*SET_NODE_ADD")["class"] == "exact" and card(rep, "*BOUNDARY_SPC_SET")["class"] == "exact", (why(rep, "*SET_NODE_ADD"), why(rep, "*BOUNDARY_SPC_SET")))
        for name, sets in (("스스로 범위를 적은", padd(4, 2, -3)), ("범위를 적은 세트를 더한", wide + padd(4, 9)), ("두 겹 위의", wide + padd(8, 9) + padd(4, 8, 2)),
                           ("★한 블록만 범위인 _COLLECT", rows("*SET_PART_LIST_COLLECT", (4,), (3,)) + rows("*SET_PART_ADD_COLLECT", (4,), (2, -3)))):
            o, rep = read(binary, wd, t, pbase + hidden + sets + move)
            check("O-11 %s — %s 세트에는 번호를 읽지 못한 세트가 들 수 있다 — 옮기지 않고 말한다" % (t, name), "번호를 읽지 못한" in why(rep, "*INITIAL_VELOCITY_GENERATION") and not o.v0, why(rep, "*INITIAL_VELOCITY_GENERATION"))
        for name, other, want in (("모으는", some, "dropped"), ("모으지 않는", "*SET_NODE_LIST", "exact")):
            o, rep = read(binary, wd, t, base + rows(some, (10,), (5, 6)) + rows(other, ("&sid",), (1, 2)) + spc)
            check("O-12 %s%s — 번호를 읽지 못한 %s 세트가 있으면 같은 번호를 모으는 세트의 멤버가 %s" % ("★" if want == "dropped" else "", t, name, "다인지 알 수 없다고 말한다" if want == "dropped" else "다 있다"),
                  card(rep, "*BOUNDARY_SPC_SET")["class"] == want and ("번호를 읽지 못한" in why(rep, "*BOUNDARY_SPC_SET")) == (want == "dropped") and card(rep, some)["class"] == want, (why(rep, some), why(rep, "*BOUNDARY_SPC_SET")))
        w = why(read(binary, wd, t, base + rows("*SET_NODE_LIST", ("&sid",), (1, 2, 3)) + spc)[1], "*BOUNDARY_SPC_SET")
        check("O-13 ★%s — 번호를 읽지 못한 세트가 있으면 「덱에 없다」 고 덱 탓을 하지 않는다" % t, "세트 10" in w and "번호를 읽지 못한 *SET_NODE_LIST" in w and "덱 결함" not in w and "덱에 없다" not in w, w)
        # 번호 칸의 글 — 그 칸을 말없이 버리거나(`abc`) 앞의 숫자만 읽어(`3x`) 덱보다 적거나 다른 절점에 걸었다(2026-12-26)
        ten = rows("*BOUNDARY_SPC_SET", (10, 0, 1, 1, 1))
        for name, text in (("글", rows("*SET_NODE_LIST", (10,), (1, 2, "abc", 4))), ("숫자 뒤의 글", rows("*SET_NODE_LIST", (10,), (1, 2, "3x", 4))), ("소수", rows("*SET_NODE_LIST", (10,), (1, 2, "3.5", 4))),
                           ("쉼표로 적은", "*SET_NODE_LIST\n10\n1,2,abc,4\n"), ("_GENERATE", rows("*SET_NODE_LIST_GENERATE", (10,), (1, "4x"))), ("_COLUMN", rows("*SET_NODE_COLUMN", (10,), (1,), ("2x",)))):
            rep = read(binary, wd, t, base + text + ten)[1]
            kw, word = text.split("\n")[0], next(q for q in ("abc", "3x", "3.5", "4x", "2x") if q in text)
            check("O-14 ★%s — 세트의 번호 칸에 적은 %s: 세트와 그 세트에 건 카드를 옮기지 않고 까닭을 말한다" % (t, name), all(card(rep, k)["class"] == "dropped" and word in why(rep, k) for k in (kw, "*BOUNDARY_SPC_SET")),
                  (why(rep, kw), why(rep, "*BOUNDARY_SPC_SET")))
        for name, text in (("실수로 적은 정수(3.0)", rows("*SET_NODE_LIST", (10,), (1, 2, "3.0", 4))), ("SOLVER 칸의 이름", rows("*SET_NODE_LIST", (10, 0., 0., 0., 0., "MECH"), (1, 2)))):
            rep = read(binary, wd, t, base + text + ten)[1]
            check("O-15 %s — %s 은 그대로 읽는다" % (t, name), card(rep, "*BOUNDARY_SPC_SET")["class"] == "exact", (why(rep, text.split("\n")[0]), why(rep, "*BOUNDARY_SPC_SET")))
        for kw, text in (("*SET_NODE_GENERAL", rows("*SET_NODE_GENERAL", (10,), ("NODE", 1, 2))), ("*SET_NODE_COLUMN", rows("*SET_NODE_COLUMN", (10,), (1, 0.5), (2, 0.5)))):
            w = why(read(binary, wd, t, base + text + ten)[1], kw)
            check("O-15 %s — %s 의 이름 · 값 칸은 번호 칸이 아니다" % (t, kw), "번호가 아닌 글" not in w, w)
        for d, word in ((1, "가로축이 늘지 않는"), (6, "다각형"), (-2, "직물")):
            w = why(read(binary, wd, t, base + line(0, 0, 0, 0, 0, d))[1], "*LOAD_NODE_POINT")
            check("O-4 %s — DATTYP %d 인 곡선의 까닭은 응력이 아니라 그 자료의 뜻을 말한다" % (t, d), word in w and "응력 곡선이 아니다" not in w, w)


def section_p(binary, wd):
    print("[P 재검토 2026-12-23]")
    m = Mesh()
    a, b = m.box(1, (0, 0, 0), (10, 10, 10)), m.box(2, (0, 0, 20), (10, 10, 10))
    base = m.text(rigid=(2,)) + MATS + mat_rigid() + endtim(1.)
    top = [a[i, j, 1] for i in (0, 1) for j in (0, 1)]
    spin = rows("*INITIAL_VELOCITY_GENERATION", (2, 2, 100., 0., 0., 0., 1), (0., 5., 25., 1., 0., 0.))          # 강체 토막의 가운데를 지나는 x 축 둘레
    for name, extra, pos in (("없는", "", "CENTER OF MASS"), ("_SET", nset(7, top) + rows("*CONSTRAINED_EXTRA_NODES_SET", (2, 7)), "INPUT"),
                             ("_NODE", "".join(rows("*CONSTRAINED_EXTRA_NODES_NODE", (2, n)) for n in top), "INPUT")):
        o, rep = read(binary, wd, "abaqus", base + extra + spin)
        r = o.rigid[0]
        # Abaqus 가 기준 절점을 두는 자리(UG 2.4.1) — CENTER OF MASS 면 강체의 요소만으로 셈한 무게중심(토막의 가운데), INPUT 이면 적힌 좌표
        at_ref = (5., 5., 25.) if r["pos"] == "CENTER OF MASS" else o.nodes[r["ref"]]
        v, w = [[o.v0.get((r["ref"], d), 0) for d in k] for k in ((1, 2, 3), (4, 5, 6))]
        got = [[x + y for x, y in zip(v, cross(w, sub(p, at_ref)))] for p in ((5., 5., 25.), (5., 5., 30.), (0., 0., 20.))]
        check("P-1 ★abaqus — 더한 절점이 %s 강체의 점마다 처음 속도가 덱의 것이다(기준 절점이 놓이는 자리에서 셈한다)" % name, r["pos"] == pos and all(vec(x, y, 1e-9) for x, y in zip(got, ((0, 0, 0), (0, -500, 0), (0, 500, -500)))), (r["pos"], at_ref, v, w, got))
    gen, sol = "*CONTROL_IMPLICIT_GENERAL", "*CONTROL_IMPLICIT_SOLUTION"
    one_box = Mesh()
    one_box.box(1, (0, 0, 0))
    body = one_box.text() + MATS
    for t in BOTH:
        cls = lambda rep, kw: [c["class"] for c in rep["cards"] if c["keyword"] == kw]
        for first, want in ((1, "approx"), ("&imf", "approx"), (0, "ignored")):
            o, rep = read(binary, wd, t, body + endtim(1.) + rows(gen, (first, .1)) + rows(gen, (0,)))
            check("P-2 ★%s — 뒤의 IMFLAG 0 이 이긴 덱은 앞 카드(IMFLAG %s)를 %s" % (t, first, "썼다고 하지 않고 말한다" if want == "approx" else "뜻 없음으로 둔다"), cls(rep, gen) == [want, "ignored"] and ("또 있다" in why(rep, gen)) == (want == "approx") and rep["analysis"]["type"] == "explicit", (rep["analysis"], [(c["keyword"], c["class"], c["why"]) for c in rep["cards"] if "CONTROL" in c["keyword"]]))
        o, rep = read(binary, wd, t, body + endtim(1.) + endtim(0.))
        check("P-3 ★%s — 뒤의 끝 시각 0 이 이긴 덱도 앞 카드를 말한다" % t, cls(rep, "*CONTROL_TERMINATION") == ["approx", "ignored"] and "또 있다" in why(rep, "*CONTROL_TERMINATION") and not (o.steps if t == "abaqus" else o.sol), [(c["keyword"], c["class"], c["why"]) for c in rep["cards"] if "CONTROL" in c["keyword"]])
        for form, blank in (("빈 줄", "\n"), ("데이터 없는", "")):
            for kw in ("*CONTROL_TERMINATION", gen, "*CONTROL_IMPLICIT_AUTO", "*CONTROL_IMPLICIT_DYNAMICS"):
                o, rep = read(binary, wd, t, body + static(1., .1) + rows("*CONTROL_IMPLICIT_AUTO", (1,)) + rows("*CONTROL_IMPLICIT_DYNAMICS", (1,)) + kw + "\n" + blank)
                w = why(rep, kw, 1)
                check("P-4 ★%s — 뒤에 붙은 %s %s 는 쓰지 않았다고만 말한다(스텝은 앞 카드의 것이다)" % (t, form, kw), (o.steps if t == "abaqus" else o.sol) and cls(rep, kw)[1] == "ignored" and "데이터 줄이 없" in w and "스텝을 쓰지 않았다" not in w and "푸는 덱이 아니" not in w, (w, cls(rep, kw)))
        o, rep = read(binary, wd, t, body + "*CONTROL_TERMINATION\n")
        check("P-5 %s — 끝 시각 카드가 데이터 없는 하나뿐이면 스텝을 쓰지 않는다" % t, not (o.steps if t == "abaqus" else o.sol) and "스텝을 쓰지 않았다" in why(rep, "*CONTROL_TERMINATION"), why(rep, "*CONTROL_TERMINATION"))
        o, rep = read(binary, wd, t, body + endtim(0.) + rows(gen, (1,)) + rows("*CONTROL_IMPLICIT_EIGENVALUE", (5,)))
        w = why(rep, "*CONTROL_TERMINATION")
        check("P-6 ★%s — 고유치 덱의 끝 시각 0 은 「스텝을 쓰지 않았다」 가 아니다" % t, (o.steps if t == "abaqus" else o.sol) and "고유치" in w and "스텝을 쓰지 않았다" not in w, w)
        # IVATN 1 — 실제로 더해진 절점이 있을 때만 걸었다고 한다
        vel = lambda pid, styp: rows("*INITIAL_VELOCITY_GENERATION", (pid, styp, 0., 0., 0., -4., 1), (0.,))
        extra = nset(7, top) + rows("*CONSTRAINED_EXTRA_NODES_SET", (2, 7))
        for name, text, more in (("강체가 없는 덱", body + endtim(1.) + vel(1, 2), False), ("절점 세트(STYP 3)", base + extra + nset(8, b.values()) + vel(8, 3), False),
                                 ("묶인 것이 없는 강체", base + vel(2, 2), False), ("절점을 더한 강체", base + extra + vel(2, 2), True)):
            o, rep = read(binary, wd, t, text)
            w = why(rep, "*INITIAL_VELOCITY_GENERATION")
            check("P-7 ★%s — IVATN 1 의 말(%s)" % (t, name), ("더한 절점에만 걸었다" in w) == more and ("걸지 않았다" in w) != more and "IVATN" in w, w)
        # 해석 종류를 정하는 칸이 변수면 까닭은 「풀지 못하는 해석」 이 아니다
        for kw, cards in ((gen, rows(gen, ("&imf", .1))), ("*CONTROL_IMPLICIT_EIGENVALUE", rows(gen, (1, .1)) + rows("*CONTROL_IMPLICIT_EIGENVALUE", ("&neig",)))):
            var = "&imf" if kw == gen else "&neig"
            for end in (1., 0.):
                o, rep = read(binary, wd, t, body + endtim(end) + cards)
                w = [why(rep, k) for k in (kw, "*CONTROL_TERMINATION")] + [rep["analysis"]["note"] or ""]
                check("P-8 ★%s — %s 의 %s 를 읽지 못한 덱(끝 시각 %g)은 모델만 옮기고 까닭이 그 변수다" % (t, kw, var, end), rep["analysis"]["model_only"] is True and not (o.steps if t == "abaqus" else o.sol) and all(var in x and "풀지 못한다" not in x for x in w) and cls(rep, kw) == ["dropped"], (rep["analysis"], w))


def section_q(binary, wd):
    print("[Q 읽지 못한 칸은 기본값으로 나가지 않는다]")
    fixed, ctl, more = sweep_deck()
    var = "*PARAMETER\nR %-8s%10s\n"
    # 배율 7 을 변수로 적은 하중 — 정의가 있어도 이 두 대상은 풀지 않으므로 배율 1 로 적지 않고 못 옮김으로 말한다
    for t in BOTH:
        for kw, who in (("*LOAD_NODE_POINT", 25), ("*LOAD_NODE_SET", 2), ("*LOAD_RIGID_BODY", 2)):
            text = fixed + (static() if t == "ansys" else endtim(1.))
            o, _rep = read(binary, wd, t, text + rows(kw, (who, 3, 1, 7.)))
            check("Q-1 %s — %s 의 배율 7 은 그대로 옮긴다" % (t, kw), o.force and all(sum(f(.5) for f in q) == 7 for q in o.force.values()), o.force)
            for cell, r, name in ((4, (who, 3, 1, "&sf"), "SF"), (5, (who, 3, 1, 7., "&sf"), "CID")):
                o, rep = read(binary, wd, t, text + var % ("sf", 7.) + rows(kw, r))
                w = why(rep, kw)
                check("Q-2 ★%s — %s 의 %s 가 변수면 그 하중을 쓰지 않고 까닭을 말한다" % (t, kw, name), not o.force and card(rep, kw)["class"] == "dropped" and "&sf" in w and "변수를 값으로 풀지 않는다" in w and "모르는 변수" not in w, (o.force, w))
    # 카드가 없는 산출과 같아지는 칸이라 아래의 쓸기로는 안 잡힌다
    for t in BOTH:
        w = why(read(binary, wd, t, fixed + static() + var % ("v", 1.) + rows("*CONTROL_IMPLICIT_AUTO", ("&v",)))[1], "*CONTROL_IMPLICIT_AUTO")
        check("Q-5 %s — IAUTO 가 변수면 간격 고정으로 두었다고 말한다" % t, "IAUTO" in w and "두었다" in w, w)
    # 칸 쓸기 — 칸을 (정의가 있는) &변수나 글자로 바꾼 산출이, 그 칸을 비운 산출과 같으면서 값을 적은 산출 · 카드가 없는 산출과는 다르면 읽지 못한 칸을 기본값으로 적은 것이다
    n = 0
    for kw, (base, _allow) in CELLS.items():
        for t in BOTH:
            control = ctl[kw] if kw in ctl else static() if kw.startswith("*CONTACT") or (t == "ansys" and not kw.startswith(("*INITIAL", "*DEFINE_BOX"))) else endtim(1.)

            def text(r, head=""):
                _rc, out, rep = run(binary, wd, t, fixed + control + more.get(kw, "") + head + (rows(kw, *r) if r else ""))
                return "\n".join(l for l in "".join(out).split("\n") if l[:2] != "**" and l[:1] != "!"), rep
            none, wrong, silent, told = text(None)[0], [], [], []
            for r in range(len(base)):
                for c in range(8):
                    old = base[r][c] if c < len(base[r]) else ""

                    def put(v):
                        new = [list(x) + [""] * (8 - len(x)) for x in base]
                        new[r][c] = v
                        return new
                    empty = text(put(""))[0]
                    for v in [old] if old != "" else (1, 7, .4):
                        n += 1
                        if text(put(v))[0] == empty:
                            continue
                        for cell in ("&v", "abc"):
                            got, rep = text(put(cell), var % ("v", v))
                            k = [x for x in rep["cards"] if x["keyword"] == kw]
                            if got == empty and got != none:
                                wrong.append("%d.%d=%s %s" % (r + 1, c + 1, v, cell))
                                told.append("".join(" / ".join(x["why"]) for x in k))
                            if k and k[0]["class"] not in ("dropped", "approx"):
                                silent.append("%d.%d %s" % (r + 1, c + 1, cell))
                        break
            check("Q-3 ★%s: %s — 읽지 못한 칸을 기본값으로 적지 않는다(푸는 법을 정하는 칸은 둔 값을 말한다)" % (t, kw), not wrong or (kw.startswith("*CONTROL_IMPLICIT") and all("읽지 못했다" in w and "두었다" in w for w in told)), (wrong, told))
            check("Q-4 ★%s: %s — 읽지 못한 칸이 있는 카드는 그렇다고 말한다" % (t, kw), not silent, silent)
    print("  (칸 쓸기 %d 번)" % n)


def section_r(binary, wd):
    print("[R `_ID` 카드 — 벌마다 온 ID 줄]")
    # 둘째 벌의 ID 줄을 압력 카드로 읽어 「세그먼트 세트 2 이 덱에 없다」 며 못 옮김이라 했고, 구속 · 강제 운동 · 묶음은 둘째 벌부터 뺐다(2026-12-28)
    m = Mesh()
    g = m.box(1, (0, 0, 0))
    up, down = [g[0, 0, 1], g[1, 0, 1], g[1, 1, 1], g[0, 1, 1]], [g[0, 0, 0], g[0, 1, 0], g[1, 1, 0], g[1, 0, 0]]
    base = m.text() + MATS + endtim(1.) + ONE + curve(2, [(0, 0), (1, 1)]) + nset(11, up) + nset(12, down[:2]) + rows("*SET_SEGMENT", (13,), up) + rows("*SET_SEGMENT", (14,), down)
    kinds = {"*LOAD_SEGMENT_SET": ((13, 1, 3.), (14, 2, 8.)), "*LOAD_SEGMENT": ((1, 3., 0., *up), (2, 8., 0., *down)), "*BOUNDARY_SPC_SET": ((11, 0, 1), (12, 0, 0, 1)),
             "*BOUNDARY_SPC_NODE": ((up[0], 0, 1), (down[0], 0, 0, 1)), "*BOUNDARY_PRESCRIBED_MOTION_SET": ((11, 1, 2, 1, 1.), (12, 2, 2, 2, 1.)), "*CONSTRAINED_NODE_SET": ((11, 1), (12, 2))}
    def sense(o):
        x = (.25, .5, 1.)
        return {k: (q[0], at(q[1], x)) for k, q in o.motion.items()}, sorted((sorted(n), at(f, x)) for n, f in o.push), o.fixed, o.eq

    for t in BOTH:
        for kw, (a, b) in kinds.items():
            want = sense(read(binary, wd, t, base + rows(kw, a, b))[0])
            for name, x, y in (("글", c10(1) + "first\n", c10(2) + "second\n"), ("번호만", c10(1) + "\n", c10(2) + "\n"), ("숫자 하나", c10(1, 100) + "\n", c10(2, 200) + "\n"), ("ID 줄 하나", c10(1) + "first\n", "")):
                o, rep = read(binary, wd, t, base + kw + "_ID\n" + x + c10(*a) + "\n" + y + c10(*b) + "\n")
                check("R-1 ★%s — %s_ID · 둘째 벌의 제목이 %s: _ID 없이 적은 덱과 같은 뜻이고 그대로로 센다" % (t, kw, name), any(want) and sense(o) == want and card(rep, kw + "_ID")["class"] in ("exact", "approx") and "없다" not in why(rep, kw + "_ID"), (sense(o), want, why(rep, kw + "_ID")))


def main():
    if len(sys.argv) != 2:
        print("usage: test_export_loads.py <KooRemapper 바이너리>")
        return 2
    binary = os.path.abspath(sys.argv[1])
    wd = tempfile.mkdtemp(prefix="expload_")
    try:
        for f in (section_a, section_b, section_c, section_d, section_e, section_f, section_g, section_h, section_i, section_j, section_k, section_l, section_m, section_n, section_o, section_p, section_q, section_r):
            try:
                f(binary, wd)
            except Exception as e:
                import traceback
                traceback.print_exc()
                check("%s 끝까지" % f.__name__, False, repr(e))
    finally:
        shutil.rmtree(wd, ignore_errors=True)
    print("\n통과 %d · 실패 %d" % (len(OKS), len(FAILS)))
    for x in FAILS:
        print("FAIL  " + x)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
