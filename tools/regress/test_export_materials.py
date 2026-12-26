#!/usr/bin/env python3
# export_solver 의 재질 · 섹션 · 곡선 — Abaqus(.inp) · ANSYS(.cdb)에 적은 상수를 그 솔버의 식으로 셈해 LS-DYNA 의 식과 견주고, 못 옮긴 칸을 빠짐없이 말하는지 본다
"""`export_solver` 의 재질 · 섹션 계약 (2026-12-22 · 솔버 내보내기 단계 3).

왜 이 시험이 있나.

  재질 카드는 솔버마다 같은 낱말로 다른 식을 쓴다(오그덴의 μ, 이완 항의 기준, 소성 곡선의 끝). 숫자를 그대로 옮기면 파일은 멀쩡히 읽히고 답만 다르다.
  그래서 낸 상수를 **대상의 식**에 넣어 셈한 값과 덱의 상수를 **LS-DYNA 의 식**에 넣어 셈한 값을 견준다. 그리고 카드의 칸을 하나씩 바꿔 보아, 산출도 대장도
  그대로인 칸(말없이 빠진 칸)이 정해 둔 목록 밖에 없는지 본다.

  A 탄성 · 소성 — 곡선의 배율과 끝 늘림 · EPS/ES · ETAN · 표(속도) · 로그 속도 · BETA · C/P · FAIL
  B 고무 · 점탄성 — 27 · 77 둘 · 181 · 6 · 76 — 에너지와 이완 함수로 견준다
  C 강체 · 균열 — 기준 절점 · 구속 · 암시 덱에서는 균열을 못 쓴다
  D 못 받는 재질 — 카드의 밀도 · E · 푸아송비로 탄성(유리는 0.25) · 흐르는 파트와 재질 카드가 없는 파트는 재질 없이 · 값을 못 읽으면 rc 1
  E 섹션 — 두께마다 나눔 · 적분점 · 기준면 · 전단 · 층 · 두께 셸 · 응집 · 보 · 모래시계
  F 곡선 · 상태식 · 파트의 대장
  G ★칸 쓸기 — 말없이 빠지는 칸
  H 폼(57 · 181 의 PR 이 0 과 0.49 사이) — 시험 자료를 넘기고 맞춤은 Abaqus 가 한다
  J ANSYS 가 받지 못하는 시험 곡선 고무 · 폼 — 처음 기울기나 카드 값으로 셈한 탄성
  I 대상이 받지 않는 꼴 — 내려가는 곡선 · 이동 경화에 얹은 속도 의존 · 이산 · 안전띠 요소만 쓰는 재질

usage: test_export_materials.py <KooRemapper 바이너리>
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
    print("  %-90s %s" % (name, "OK" if cond else "FAIL"))
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-900:]))
    return cond


def close(a, b, tol=1e-9):
    return abs(a - b) <= tol * max(1e-30, abs(a), abs(b))


# ── 덱 ──
HEX = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]


def c10(*v):
    return "".join("%10s" % x for x in v)


def curve(i, pts, sfa="", sfo="", offa="", offo="", sidr="", dattyp="", lcint=""):
    return "*DEFINE_CURVE\n" + c10(i, sidr, sfa, sfo, offa, offo, dattyp, lcint) + "\n" + "".join("%20.12g%20.12g\n" % p for p in pts)


def deck(parts, cards, control="*CONTROL_TERMINATION\n" + c10(1.0) + "\n"):
    """parts = [(요소 족, SECID, MID, 덧붙일 칸 …)] — 파트마다 정육면체(셸은 그 바닥) 하나. 번호는 1 부터"""
    o = "*KEYWORD\n" + control + "*NODE\n"
    for k in range(len(parts)):
        o += "".join("%8d%16.8f%16.8f%16.8f\n" % (8 * k + i, x + 2 * k, y, z) for i, (x, y, z) in enumerate(HEX, 1))
    for k, p in enumerate(parts):
        n = {"SHELL": 4, "BEAM": 2, "DISCRETE": 2, "SEATBELT": 2}.get(p[0], 8)
        o += "*ELEMENT_%s\n" % p[0] + "".join("%8d" % x for x in [k + 1, k + 1] + [8 * k + i for i in range(1, n + 1)]) + "\n"
        if p[1] is not None:
            o += "*PART\np%d\n" % (k + 1) + c10(k + 1, *p[1:]) + "\n"
    return o + cards + "*END\n"


SOLID = "*SECTION_SOLID\n" + c10(1, 2) + "\n"


def run(binary, wd, target, text):
    ext = {"abaqus": ".inp", "ansys": ".cdb", "openradioss": ".k"}[target]
    out = os.path.join(wd, "o" + ext)
    for f in (out, os.path.join(wd, "o.json")):
        if os.path.exists(f):
            os.remove(f)
    with open(os.path.join(wd, "d.k"), "w", encoding="utf-8") as f:
        f.write(text)
    with open(os.path.join(wd, "o.yaml"), "w") as f:
        f.write("model: d.k\ntarget: %s\noutput: o%s\nreport: o.json\n" % (target, ext))
    p = subprocess.run([binary, "export_solver", "o.yaml"], cwd=wd, capture_output=True, timeout=600)
    rep = json.load(open(os.path.join(wd, "o.json"), encoding="utf-8"))
    text = open(out, encoding="ascii").read() if os.path.exists(out) else ""
    return p.returncode, text, rep


def card(rep, kw, nth=0):
    return [c for c in rep["cards"] if c["keyword"].startswith(kw)][nth]


def why(rep, kw, nth=0):
    return " / ".join(card(rep, kw, nth)["why"])


# ── 되읽기 — 쓰는 쪽과 따로 짠 것 ──
PHYSICS = {"MATERIAL", "DENSITY", "ELASTIC", "PLASTIC", "CYCLIC HARDENING", "RATE DEPENDENT", "DAMAGE INITIATION", "DAMAGE EVOLUTION", "HYPERELASTIC", "UNIAXIAL TEST DATA",
           "VOLUMETRIC TEST DATA", "HYPERFOAM", "LOW DENSITY FOAM", "VISCOELASTIC", "BRITTLE CRACKING", "BRITTLE SHEAR"}
SECTION = {"SOLID SECTION", "SHELL SECTION", "COHESIVE SECTION", "TRANSVERSE SHEAR STIFFNESS", "SECTION CONTROLS", "RIGID BODY", "BOUNDARY"} | {"STEP", "DYNAMIC", "STATIC", "END STEP"}      # 스텝은 test_export_loads.py 가 본다


class Inp:
    def __init__(self, text):
        self.cards, self.mats, self.elsets, self.elems, self.nodes = [], {}, {}, {}, {}
        cur = None
        for l in text.split("\n"):
            if l.startswith("**") or not l.strip():
                continue
            if l.startswith("*"):
                f = [x.strip() for x in l[1:].split(",")]
                kw = f[0].upper()
                par = {k.split("=")[0].strip().upper(): (k.split("=")[1].strip() if "=" in k else "") for k in f[1:]}
                assert kw in PHYSICS | SECTION | {"HEADING", "NODE", "ELEMENT", "MASS", "ELSET", "NSET", "SURFACE"}, l
                rows = []
                if kw == "MATERIAL":
                    cur = self.mats.setdefault(par["NAME"], [])
                elif kw in PHYSICS:
                    cur.append((kw, par, rows))
                else:
                    self.cards.append((kw, par, rows))
            else:
                rows.append([x.strip() for x in l.split(",")])
        for kw, par, rows in self.cards:
            if kw == "ELEMENT":
                self.elsets.setdefault(par["ELSET"], set()).update(int(r[0]) for r in rows)
                self.elems.update({int(r[0]): par["TYPE"] for r in rows})
            elif kw == "ELSET":
                self.elsets.setdefault(par["ELSET"], set()).update(int(x) for r in rows for x in r if x.isdigit())
            elif kw == "NODE":
                self.nodes.update({int(r[0]): tuple(float(x) for x in r[1:4]) for r in rows})

    def mat(self, mid):
        return next(v for k, v in self.mats.items() if re.match(r"M%d(_|$)" % mid, k))

    def get(self, mid, kw):
        """재질의 그 카드 [(옵션, 수의 줄)]"""
        return [(par, [[float(x) for x in r if x] for r in rows]) for k, par, rows in self.mat(mid) if k == kw]

    def sections(self):
        """요소 → 섹션 카드(둘 이상 걸리면 안 된다)"""
        out = {}
        for i, (kw, par, rows) in enumerate(self.cards):
            if kw in ("SOLID SECTION", "SHELL SECTION", "COHESIVE SECTION"):
                nxt = self.cards[i + 1] if i + 1 < len(self.cards) else (None, None, None)
                for e in self.elsets[par["ELSET"]]:
                    assert e not in out, (e, par)
                    out[e] = (kw, par, rows, nxt[2] if nxt[0] == "TRANSVERSE SHEAR STIFFNESS" else None)
        return out


class Cdb:
    def __init__(self, text):
        self.mp, self.tb, self.sec, self.ctl, self.off, self.elem, self.et = {}, {}, {}, {}, {}, {}, {}
        L, i, tb, sec = text.split("\n"), 0, None, 0
        while i < len(L):
            a = L[i].split(",")
            if a[0] == "ET":
                self.et[int(a[1])] = int(a[2])
            elif a[0] == "MPDATA":                                            # Mechanical 의 재질 가져오기는 MP 줄을 받지 않는다 — 온도 하나의 표로 적는다
                assert a[1:3] == ["UNBL", "1"] and a[5] == "1" and L[i - 1] == "MPTEMP,UNBL,1,1,0", L[i]
                self.mp[a[3], int(a[4])] = float(a[6])
            elif a[0] == "TB":
                tb = self.tb.setdefault((a[1], int(a[2])), {"opt": a[3:], "data": [], "pt": []})
            elif a[0] == "TBDATA":
                assert len(a) <= 8 and int(a[1]) == len(tb["data"]) + 1, L[i]
                tb["data"] += [float(x) for x in a[2:]]
            elif a[0] == "TBPT":
                tb["pt"].append((float(a[2]), float(a[3])))
            elif a[0] == "SECTYPE":
                sec = int(a[1])
                self.sec[sec] = []
            elif a[0] == "SECDATA":
                self.sec[sec].append((float(a[1]), int(a[2]), float(a[3]), int(a[4])))
            elif a[0] == "SECCONTROL":
                self.ctl[sec] = a[1:]
            elif a[0] == "SECOFFSET":
                self.off[sec] = ",".join(a[1:])
            elif a[0] == "EBLOCK":
                i += 1
                for _ in range(int(a[4])):
                    i += 1
                    f = [int(L[i][q:q + 9]) for q in range(0, 99, 9)]
                    if self.et[f[1]] not in (170, 174, 175):                 # 접촉 · 표적 요소는 test_export_loads.py 가 본다
                        self.elem[f[10]] = (f[0], self.et[f[1]], f[3])       # 재질 · 요소 · 섹션
                    i += f[8] > 8                                            # 절점 아홉째부터는 다음 줄
            i += 1


# ── 식 ──
def interp(p, x):
    """점 사이는 직선 · 밖은 멈춤(대상의 규칙)"""
    if x <= p[0][0]:
        return p[0][1]
    for (a, b), (c, d) in zip(p, p[1:]):
        if x <= c:
            return b + (d - b) * (x - a) / (c - a)
    return p[-1][1]


def dyna(p, x):
    """LS-DYNA — 밖을 끝 기울기로 늘린다"""
    (a, b), (c, d) = (p[-2], p[-1]) if x > p[-1][0] else (p[0], p[1])
    return interp(p, x) if p[0][0] <= x <= p[-1][0] else b + (d - b) * (x - a) / (c - a)


STRETCH = [(1.3, 1 / 1.3 ** .5, 1 / 1.3 ** .5), (0.6, 1.2, 1 / .72), (2.0, 1.0, 0.5), (1.5, 1.5, 1 / 2.25)]      # 부피 그대로


def ogden(pairs, scale):
    return [sum(scale(m, a) * (x ** a + y ** a + z ** a - 3) for m, a in pairs) for x, y, z in STRETCH]


def poly(c):
    """c = {(i, j): Cij}"""
    out = []
    for x, y, z in STRETCH:
        a, b = x * x + y * y + z * z - 3, x ** -2 + y ** -2 + z ** -2 - 3
        out.append(sum(v * a ** i * b ** j for (i, j), v in c.items()))
    return out


def same(a, b, tol=1e-9):
    return len(a) == len(b) and all(close(x, y, tol) for x, y in zip(a, b))


E, NU = 210000.0, 0.3
MAT24 = "*MAT_PIECEWISE_LINEAR_PLASTICITY\n"
YC = [(0.0, 200.0), (0.05, 300.0), (0.2, 400.0)]
AT = [0, .01, .05, .1, .2, .3, .5, .9]


def section_a(binary, wd):
    print("[A 탄성 · 소성]")
    ep = lambda et: E * et / (E - et)
    m = lambda i, *x: c10(i, "7.85E-9", 210000.0, 0.3, *x) + "\n"
    slow, fast = [(0.0, 200.0), (0.1, 250.0)], [(0.0, 300.0), (0.1, 350.0)]
    cards = SOLID + "*MAT_ELASTIC_TITLE\nsteel - A\n" + m(1)
    cards += MAT24 + m(2) + c10("", "", 7) + "\n\n\n" + curve(7, [(x / 2 - .01, y / 4 - 5) for x, y in YC], 2.0, 4.0, 0.01, 5.0)              # 배율과 밀기
    cards += "*MAT_024\n" + m(3) + "\n" + c10(*[x for x, _ in YC]) + "\n" + c10(*[y for _, y in YC]) + "\n"                                  # 숫자 이름 · EPS/ES
    cards += MAT24 + m(4, 200.0, 1000.0) + "\n\n\n"
    cards += MAT24 + m(5) + c10("", "", 20) + "\n\n\n" + "*DEFINE_TABLE\n" + c10(20, 2.0, 5.0) + "\n%20.1f\n%20.1f\n" % (0, 495) + curve(21, slow) + curve(22, fast)
    cards += MAT24[:-1] + "_LOG_INTERPOLATION\n" + m(6) + c10("", "", 30, "", 1.0) + "\n\n\n" + "*DEFINE_TABLE_2D\n" + c10(30) + "\n%20.1f%20d\n%20.1f%20d\n" % (0, 21, 100, 22)
    cards += MAT24 + m(7) + c10("", "", 40) + "\n\n\n" + "*DEFINE_TABLE_2D\n" + c10(40) + "\n%20.1f%20d\n%20.1f%20d\n" % (-2, 21, 3, 22)      # 음수 — 속도의 자연로그
    cards += MAT24 + m(8, 200.0, 1000.0, 0.15, 1e-7) + c10(40.0, 5.0) + "\n\n\n"
    cards += MAT24 + m(9, 200.0) + c10("", "", "", 50) + "\n\n\n" + curve(50, [(0, 1), (100, 1.5)])
    for i, b in ((10, 1.0), (11, 0.0), (12, 0.25)):
        cards += "*MAT_PLASTIC_KINEMATIC\n" + m(i, 200.0, 2000.0, b) + "\n"
    cards += MAT24 + m(13) + c10("", "", 51) + "\n\n\n" + curve(51, [(0, 400), (.1, 300), (.2, 200)])                                         # 끝이 내려간다
    n = 13
    parts = [("SOLID", 1, i) for i in range(1, n + 1)]
    rc, text, rep = run(binary, wd, "abaqus", deck(parts, cards))
    a = Inp(text)
    check("A-1 .inp — 재질 %d 개 · 파트마다 섹션 하나 · 밀도 · E · 푸아송비" % n, rc == 3 and len(a.mats) == n and set(a.sections()) == set(range(1, n + 1)) and
          all(a.get(i, "DENSITY")[0][1] == [[7.85e-9]] and a.get(i, "ELASTIC")[0][1] == [[E, NU]] for i in range(1, n + 1)), rep["summary"])
    pl = lambda i, k=0: [(q[1], q[0]) for q in a.get(i, "PLASTIC")[k][1]]
    for i, ref, name in ((2, lambda x: dyna(YC, x), "배율(SFA · SFO · OFFA · OFFO)을 먹인 LCSS"), (3, lambda x: dyna(YC, x), "EPS · ES 여덟 점"),
                         (4, lambda x: 200 + ep(1000) * x, "SIGY · ETAN"), (10, lambda x: 200 + ep(2000) * x, "BETA 1")):
        check("A-2 ★.inp — %s: 끝 늘림까지 LS-DYNA 와 같은 응력" % name, all(close(interp(pl(i), x), ref(x)) for x in AT), pl(i))
    check("A-3 .inp — BETA 0 은 이동 경화이고 같은 곡선", a.get(11, "PLASTIC")[0][0].get("HARDENING") == "KINEMATIC" and all(close(interp(pl(11), x), 200 + ep(2000) * x) for x in AT))
    par, row = a.get(12, "PLASTIC")[0]
    cyc = [(q[1], q[0]) for q in a.get(12, "CYCLIC HARDENING")[0][1]]
    # KW *PLASTIC — PARAMETERS 는 (σ0, C, γ), 뒷응력 = C·εp(γ 0)
    check("A-4 ★.inp — BETA 0.25: 크기 몫 25 % · 이동 몫 75 % 로 나누고 처음 늘일 때의 합은 같다", par["HARDENING"] == "COMBINED" and par["DATA TYPE"] == "PARAMETERS" and row[0][2] == 0 and
          close(row[0][1], .75 * ep(2000)) and all(close(interp(cyc, x) + row[0][1] * x, 200 + ep(2000) * x) for x in AT[:-1]), (par, row, cyc))
    r5 = a.get(5, "PLASTIC")
    check("A-5 ★.inp — 속도 표: 가장 느린 속도 아래도 그 곡선 · 속도 사이는 직선", [p.get("RATE") for p, _ in r5] == [None, "10.", "1000."] and
          all(close(interp(pl(5, k), x), dyna(c, x)) for k, c in enumerate((slow, slow, fast)) for x in AT) and "STRAIN RATE REGULARIZATION=LINEAR" in text, r5)
    r6, r7 = [p.get("RATE") for p, _ in a.get(6, "PLASTIC")], [p.get("RATE") for p, _ in a.get(7, "PLASTIC")]
    check("A-6 .inp — 로그 보간 옵션 · 음수 값은 속도의 자연로그", r6 == [None, "100."] and close(float(r7[1]), math.exp(-2)) and close(float(r7[2]), math.exp(3)) and
          text.count("REGULARIZATION=LOGARITHMIC") == 2, (r6, r7))
    check("A-7 .inp — C · P 는 거듭제곱 꼴(1 + (속도/C)^(1/P)) · LCSR 은 배율 표 · FAIL 은 손상", a.get(8, "RATE DEPENDENT") == [({"TYPE": "POWER LAW"}, [[40.0, 5.0]])] and
          a.get(9, "RATE DEPENDENT") == [({"TYPE": "YIELD RATIO"}, [[1.0, 0.0], [1.5, 100.0]])] and a.get(8, "DAMAGE INITIATION")[0][1][0][0] == .15 and a.get(8, "DAMAGE EVOLUTION"))
    k8, k13 = why(rep, MAT24[:-1], 5), pl(13)
    check("A-8 ★말 — 속도의 뜻 · 지우는 때 · TDEL 은 못 옮김", card(rep, MAT24[:-1], 5)["class"] == "dropped" and all(w in k8 for w in ("변형률 속도", "0.15", "TDEL")) and
          "소성 변형률 속도로 고른다" in why(rep, MAT24[:-1], 2), k8)
    check("A-9 .inp — 끝이 내려가는 곡선은 0 이 되기 전까지만 늘리고 그 곡선에 말한다", min(y for _, y in k13) > 0 and close(interp(k13, .3), 100) and
          "내려가" in " ".join(w for c in rep["cards"] if c["keyword"] == "*DEFINE_CURVE" for w in c["why"]), k13)
    check("A-10 옮긴 재질이 쓴 곡선 · 표는 그대로다", card(rep, "*DEFINE_TABLE")["class"] == "exact" and card(rep, "*DEFINE_CURVE")["class"] == "exact")
    ends = [([(.05, 250), (.15, 300)], [(0, 225), (.05, 250), (.15, 300)]), ([(-.02, 100), (-.01, 190), (.02, 250), (.1, 300)], [(0, 210), (.02, 250), (.1, 300)])]
    for pts, want in ends:
        a2 = Inp(run(binary, wd, "abaqus", deck([("SOLID", 1, 1)], SOLID + MAT24 + m(1) + c10("", "", 7) + "\n\n\n" + curve(7, pts)))[1])
        got = [(q[1], q[0]) for q in a2.get(1, "PLASTIC")[0][1]]
        check("A-17 ★.inp — 소성 변형률 0 이 아닌 데서 시작하는 곡선(%g): 0 에서의 응력을 두 점의 직선으로" % pts[0][0], same([x for q in got[:3] for x in q], [x for q in want for x in q]), got)
    rate = SOLID + MAT24 + m(1, 200.0, 1000.0) + c10(40.0, 5.0, "", "", 1.0) + "\n\n\n*MAT_PLASTIC_KINEMATIC\n" + m(2, 200.0, 2000.0, 1.0) + c10(40.0, 5.0) + "\n"
    for t in ("abaqus", "ansys"):
        rc, text, rep = run(binary, wd, t, deck([("SOLID", 1, 1), ("SOLID", 1, 2)], rate))
        got = [Inp(text).get(i, "RATE DEPENDENT")[0][1][0] for i in (1, 2)] if t == "abaqus" else [Cdb(text).tb["RATE", i]["data"][::-1] for i in (1, 2)]
        w = why(rep, MAT24[:-1]), why(rep, "*MAT_PLASTIC_KINEMATIC")
        check("A-18 ★%s — 003 의 SRC · SRP 도 거듭제곱 꼴로 · 024 의 VP 1 은 SIGY 에만 곱하는 차이를, VP 0 은 속도의 차이를 말한다" % t, same(got[1], [40.0, 5.0 if t == "abaqus" else .2]) and same(got[0], got[1]) and
              "SIGY 에만" in w[0] and "전체 변형률 속도" not in w[0] and "전체 변형률 속도(VP 0)" in w[1], (got, w))
    rc, text, rep = run(binary, wd, "ansys", deck(parts, cards))
    b = Cdb(text)
    check("A-11 .cdb — 요소의 재질 번호 · DENS · EX · PRXY", {e: v[0] for e, v in b.elem.items()} == {i: i for i in range(1, n + 1)} and
          all((b.mp["DENS", i], b.mp["EX", i], b.mp["PRXY", i]) == (7.85e-9, E, NU) for i in range(1, n + 1)), b.mp)
    for i, ref in ((2, lambda x: dyna(YC, x)), (3, lambda x: dyna(YC, x)), (4, lambda x: 200 + ep(1000) * x), (5, lambda x: dyna(slow, x)), (10, lambda x: 200 + ep(2000) * x), (11, lambda x: 200 + ep(2000) * x)):
        t = b.tb["PLASTIC", i]
        check("A-12 ★.cdb — 재질 %d: TB,PLASTIC 이 LS-DYNA 와 같은 응력" % i, t["opt"][0] == "1" and int(t["opt"][1]) == len(t["pt"]) and t["opt"][2] == ("KINH" if i == 11 else "MISO") and
              all(close(interp(t["pt"], x), ref(x)) for x in AT), t)
    ch, mi = b.tb["CHABOCHE", 12]["data"], b.tb["PLASTIC", 12]["pt"]
    check("A-13 .cdb — BETA 0.25 는 CHABOCHE 와 MISO 의 합이 같고 근사라 말한다", ch[0] == 200 and all(close(interp(mi, x) + ch[1] * x, 200 + ep(2000) * x) for x in AT[:-1]) and
          "CHABOCHE" in why(rep, "*MAT_PLASTIC_KINEMATIC", 2), (ch, mi))
    check("A-14 .cdb — PERZYNA(m = 1/P · γ = C)", b.tb["RATE", 8]["opt"][2] == "PERZYNA" and same(b.tb["RATE", 8]["data"], [.2, 40.0]), b.tb.get(("RATE", 8)))
    check("A-15 ★.cdb — 버린 것을 말한다(속도마다의 곡선 · FAIL · LCSR · 표)", "가장 느린" in why(rep, MAT24[:-1], 2) and "지우는" in why(rep, MAT24[:-1], 5) and
          "LCSR" in why(rep, MAT24[:-1], 6) and card(rep, "*DEFINE_TABLE")["class"] == "dropped", [why(rep, MAT24[:-1], q) for q in range(8)])
    rc, text, rep = run(binary, wd, "ansys", deck([("SOLID", 1, 7), ("SOLID", 1, 100000)], SOLID + MAT24 + m(100000, 200.0, 1000.0) + "\n\n\n" + MAT24 + m(7, 200.0, 1000.0) + "\n\n\n"))
    big = Cdb(text)
    check("A-19 ★.cdb — TB 의 재질 번호는 100000 보다 작아야 한다: 넘는 MID 가 있으면 다시 매기고 말한다", {e: v[0] for e, v in big.elem.items()} == {1: 1, 2: 2} and {k for k in big.tb} == {("PLASTIC", 1), ("PLASTIC", 2)} and
          "! material 2 = deck MID 100000" in text and "99999" in why(rep, MAT24[:-1]), (big.elem, list(big.tb), why(rep, MAT24[:-1])))
    dense = [(k * .002, 200 + 300 * (k * .002) ** .5) for k in range(251)]
    rc, text, rep = run(binary, wd, "ansys", deck([("SOLID", 1, 1)], SOLID + MAT24 + m(1) + c10("", "", 7) + "\n\n\n" + curve(7, dense)))
    pt = Cdb(text).tb["PLASTIC", 1]["pt"]
    worst = max(abs(interp(pt, x) - y) / y for x, y in dense)
    said = float(re.search(r"응력의 (\S+) %", why(rep, MAT24[:-1])).group(1)) / 100
    check("A-16 .cdb — 점이 100 개를 넘으면 솎고 남은 어긋남을 바르게 말한다", len(pt) == 100 and worst < 2e-3 and abs(worst - said) < 1e-6, (len(pt), worst, said))


def section_b(binary, wd):
    print("[B 고무 · 점탄성]")
    K = lambda g, nu: 2 * g * (1 + nu) / (3 * (1 - 2 * nu))
    test = [(-.4, -4.0), (-.1, -.65), (0, 0), (.1, .55), (.6, 2.3), (1.5, 5.0)]
    og = [(.62, 1.3), (.0012, 5.0), (-.01, -2.0)]
    cards = SOLID + "*MAT_MOONEY-RIVLIN_RUBBER\n" + c10(1, 1e-9, .495, .75, .25) + "\n\n"
    cards += "*MAT_HYPERELASTIC_RUBBER\n" + c10(2, 1e-9, .495, 0) + "\n" + c10(.5, .1, .02, -.01, .003, .002) + "\n" + c10(.3, 100.0) + "\n" + c10(.1, 5.0) + "\n"
    cards += "*MAT_OGDEN_RUBBER\n" + c10(3, 1e-9, .495, 0) + "\n" + c10(*[q[0] for q in og]) + "\n" + c10(*[q[1] for q in og]) + "\n"
    cards += "*MAT_SIMPLIFIED_RUBBER/FOAM\n" + c10(4, 1e-9, 2000.0) + "\n" + c10(2.0, 4.0, .5, 9) + "\n" + c10("", "", "", "", 1.0) + "\n" + c10(.3, 100.0) + "\n" + \
             curve(9, [(2 * x, 2 * y) for x, y in test])                                                                                        # 시편 — 길이 2 · 단면 2
    cards += "*MAT_VISCOELASTIC\n" + c10(5, 1e-9, 2000.0, 470.0, 200.0, 500.0) + "\n"
    cards += "*MAT_GENERAL_VISCOELASTIC\n" + c10(6, 1e-9, 2000.0) + "\n\n" + c10(200.0) + "\n" + c10(170.0, 500.0) + "\n" + c10(100.0, 2.0) + "\n"
    cards += "*MAT_HYPERELASTIC_RUBBER\n" + c10(7, 1e-9, .49, 0) + "\n" + c10(.5, .1) + "\n"
    cards += "*MAT_OGDEN_RUBBER\n" + c10(8, 1e-9, .5, 0) + "\n" + c10(1.0) + "\n" + c10(2.0) + "\n"
    relax = lambda t: 200 + 270 * math.exp(-500 * t)
    relax2 = lambda t: 200 + 170 * math.exp(-500 * t) + 100 * math.exp(-2 * t)
    H2 = {(1, 0): .5, (0, 1): .1, (1, 1): .02, (2, 0): -.01, (0, 2): .003, (3, 0): .002}
    G2, G3 = 2 * .6, sum(m * a for m, a in og) / 2
    parts = [("SOLID", 1, i) for i in range(1, 9)]
    rc, text, rep = run(binary, wd, "abaqus", deck(parts, cards))
    a = Inp(text)
    order = {1: [(1, 0), (0, 1)], 2: [(1, 0), (0, 1), (2, 0), (1, 1), (0, 2)], 3: [(1, 0), (0, 1), (2, 0), (1, 1), (0, 2), (3, 0), (2, 1), (1, 2), (0, 3)]}      # KW *HYPERELASTIC POLYNOMIAL 의 차례

    def hyper(i):
        par, rows = a.get(i, "HYPERELASTIC")[0]
        v = [x for r in rows for x in r]
        n = int(par.get("N", 1))
        assert all(len(r) == 8 for r in rows[:-1]), rows
        if "OGDEN" in par:
            return ogden(list(zip(v[0:2 * n:2], v[1:2 * n:2])), lambda m, x: 2 * m / x ** 2), v[2 * n:]
        return poly(dict(zip(order[n], v))), v[len(order[n]):]
    w, d = hyper(1)
    check("B-1 ★.inp — 27(무니 · 리블린)의 에너지와 K", rc == 3 and same(w, poly({(1, 0): .75, (0, 1): .25})) and close(2 / d[0], K(2.0, .495)), (w, d))
    check("B-2 27 의 부피 식이 다르다고 말한다", card(rep, "*MAT_MOONEY")["class"] == "approx" and "부피 식" in why(rep, "*MAT_MOONEY"))
    w, d = hyper(2)
    check("B-3 ★.inp — 77_H: 덱의 C11 · C20 차례를 바꿔 적는다(에너지로 본다)", same(w, poly(H2)) and close(2 / d[0], K(G2, .495)) and d[1:] == [0, 0], (w, d))
    w, d = hyper(3)
    check("B-4 ★.inp — 77_O: μ 의 뜻이 다르다(Σμ/α → Σ2μ/α²) · K", same(w, ogden(og, lambda m, x: m / x)) and close(2 / d[0], K(G3, .495)), (w, d))
    # 고무 위에 얹는 이완 — 장기 상수 × (1 + ΣGi/G e^-βt) 가 되려면 비율이 Gi/(G + ΣGi)
    vis = [(q[0], q[2]) for q in a.get(2, "VISCOELASTIC")[0][1]]
    total = 1 / (1 - sum(g for g, _ in vis))
    check("B-5 ★.inp — 77_H 의 이완: 장기 상수 기준이고 순간/장기 비가 (G+ΣGi)/G", "MODULI=LONG TERM" in text and close(total, (G2 + .4) / G2) and same(sorted(t for _, t in vis), [.01, .2]), vis)
    par, rows = a.get(4, "UNIAXIAL TEST DATA")[0]
    vol = a.get(4, "VOLUMETRIC TEST DATA")[0][1]
    check("B-6 ★.inp — 181: 시편 치수로 나눈 공칭 응력 · 변형률의 인장 쪽 · 부피 자료의 기울기가 KM", "MARLOW" in a.get(4, "HYPERELASTIC")[0][0] and
          same([x for r in rows for x in r], [0, 0, .55, .1, 2.3, .6, 5.0, 1.5]) and close((vol[1][0] - vol[0][0]) / (vol[0][1] - vol[1][1]), 2000), (rows, vol))
    check("B-7 181 — 압축 쪽 점을 버렸다고 말한다", "압축" in why(rep, "*MAT_SIMPLIFIED") and card(rep, "*MAT_SIMPLIFIED")["class"] == "approx")
    for i, f, name in ((5, relax, "6"), (6, relax2, "76")):
        (ela,), vis = a.get(i, "ELASTIC")[0][1], a.get(i, "VISCOELASTIC")[0][1]
        g0 = ela[0] / 2 / (1 + ela[1])
        check("B-8 ★.inp — %s번: G(t) 와 부피 탄성 계수" % name, a.get(i, "ELASTIC")[0][0] == {"MODULI": "INSTANTANEOUS"} and close(ela[0] / 3 / (1 - 2 * ela[1]), 2000) and
              all(close(g0 * (1 - sum(g * (1 - math.exp(-t / tau)) for g, _k, tau in vis)), f(t)) for t in (0, 1e-3, .01, .5, 10)), (ela, vis))
    check("B-9 .inp — PR 0.5 는 D1 0 으로 적고 하이브리드 요소가 있어야 한다고 말한다", hyper(8)[1] == [0] and "하이브리드" in why(rep, "*MAT_OGDEN", 1), hyper(8))
    check("B-14 77_O — 부피 식이 K(J-1-lnJ) 에서 바뀐다고 말한다(부피가 거의 그대로면 같아 분류는 그대로)", "K(J-1-lnJ)" in why(rep, "*MAT_OGDEN") and "K(J-1-lnJ)" not in why(rep, "*MAT_HYPERELASTIC"))
    rate = SOLID + "*MAT_SIMPLIFIED_RUBBER/FOAM\n" + c10(1, 1e-9, 2000.0) + "\n" + c10(1.0, 1.0, 1.0, 9) + "\n\n*DEFINE_TABLE\n" + c10(9) + "\n%20.6g\n%20.6g\n" % (.01, 10) + curve(11, test) + \
        curve(12, [(x, 1.5 * y) for x, y in test])
    _, text2, rep2 = run(binary, wd, "abaqus", deck([("SOLID", 1, 1)], rate))
    check("B-15 ★.inp — 181 의 속도 표: 가장 느린 곡선 하나이고 그렇게 말한다", same([x for r in Inp(text2).get(1, "UNIAXIAL TEST DATA")[0][1] for x in r], [0, 0, .55, .1, 2.3, .6, 5.0, 1.5]) and
          "가장 느린 것(0.01)" in why(rep2, "*MAT_SIMPLIFIED"), (text2[-900:], why(rep2, "*MAT_SIMPLIFIED")))
    rc2, text2, rep2 = run(binary, wd, "abaqus", deck([("SOLID", 1, 1)], SOLID + "*MAT_VISCOELASTIC\n" + c10(1, 1e-9, 2000.0, 470.0, -200.0, 500.0) + "\n"))
    check("B-16 006 — 음수 칸은 온도 곡선 번호라 옮기지 않고, 카드에 E 가 없어 멈춘다", rc2 == 1 and not text2 and "온도" in why(rep2, "*MAT_VISCO"), (rc2, why(rep2, "*MAT_VISCO")))
    gen = lambda *terms: SOLID + "*MAT_GENERAL_VISCOELASTIC\n" + c10(1, 1e-9, 2000.0) + "\n\n" + "".join(c10(*t) + "\n" for t in terms)
    rc2, text2, rep2 = run(binary, wd, "abaqus", deck([("SOLID", 1, 1)], gen((200.0,), (-50.0, 500.0))))
    _, _, rep3 = run(binary, wd, "abaqus", deck([("SOLID", 1, 1)], gen((200.0, 500.0))))
    check("B-17 76 — 음수 이완 항은 옮기지 않고 멈춘다 · 남는 항이 없으면 오래된 뒤의 강성이 0 이라고 말한다", rc2 == 1 and not text2 and "음수 이완 항" in why(rep2, "*MAT_GENERAL") and
          "남는 항" in why(rep3, "*MAT_GENERAL") and "남는 항" not in why(rep, "*MAT_GENERAL"), (why(rep2, "*MAT_GENERAL"), why(rep3, "*MAT_GENERAL")))
    rc, text, rep = run(binary, wd, "ansys", deck([p for p in parts if p[2] != 4], cards.replace(c10(4, 1e-9), c10(4, 1e-9))))
    b = Cdb(text)

    def tb(i):
        t = b.tb["HYPER", i]
        v, n = t["data"], int(t["opt"][1])
        if t["opt"][2] == "OGDEN":
            return ogden(list(zip(v[0:2 * n:2], v[1:2 * n:2])), lambda m, x: m / x), v[2 * n:]
        return poly(dict(zip([(1, 0), (0, 1), (2, 0), (1, 1), (0, 2), (3, 0), (2, 1), (1, 2), (0, 3)][:n], v))), v[n:]
    up = (G2 + .4) / G2
    check("B-10 ★.cdb — 27 · 77_O 의 에너지와 d = 2/K", same(tb(1)[0], poly({(1, 0): .75, (0, 1): .25})) and close(tb(1)[1][0], 2 / K(2.0, .495)) and same(tb(3)[0], ogden(og, lambda m, x: m / x)), (tb(1), tb(3)))
    check("B-11 ★.cdb — 77_H: 상수가 t = 0 의 값이라 이완 몫만큼 키우고 비율로 내린다", same(tb(2)[0], [up * x for x in poly(H2)]) and
          same(sorted(b.tb["PRONY", 2]["data"][0::2]), sorted([.3 / (G2 + .4), .1 / (G2 + .4)])) and close(tb(2)[1][0], 2 / K(G2, .495)), (tb(2), b.tb["PRONY", 2]))
    for i, f, name in ((5, relax, "6"), (6, relax2, "76")):
        e, nu, v = b.mp["EX", i], b.mp["PRXY", i], b.tb["PRONY", i]["data"]
        check("B-12 ★.cdb — %s번: MP 는 t = 0 의 값 · PRONY 는 비율과 시간" % name, close(e / 3 / (1 - 2 * nu), 2000) and
              all(close(e / 2 / (1 + nu) * (1 - sum(g * (1 - math.exp(-t / tau)) for g, tau in zip(v[0::2], v[1::2]))), f(t)) for t in (0, 1e-3, .5, 10)), (e, nu, v))
    rc, text, rep = run(binary, wd, "ansys", deck(parts, cards))
    check("B-13 ★.cdb — 시험 곡선 고무(181)는 확인하지 못해 못 옮김이고 셈한 탄성으로 대신한다(J 절)", rc == 3 and ("EX", 4) in Cdb(text).mp and ("HYPER", 4) not in Cdb(text).tb and
          "확인하지 못했다" in why(rep, "*MAT_SIMPLIFIED") and card(rep, "*MAT_SIMPLIFIED")["class"] == "dropped", (rc, rep["error"]))


def section_c(binary, wd):
    print("[C 강체 · 균열]")
    r = lambda i, *card2: "*MAT_RIGID\n" + c10(i, "7.85E-9", 210000.0, .3) + "\n" + c10(*card2) + "\n\n"
    cards = SOLID + r(1, 1.0, 7, 4) + r(2, 2.0, 3, 0, "", 5.0, 6.0, 7.0) + r(3, -1.0, 9, 111111) + r(4, 0.0, 7, 7)
    rc, text, rep = run(binary, wd, "abaqus", deck([("SOLID", 1, i) for i in range(1, 5)], cards))
    a = Inp(text)
    rb = [(par, None) for kw, par, _r in a.cards if kw == "RIGID BODY"]
    fixed = [sorted(d for kw, _p, rows in a.cards if kw == "BOUNDARY" for q in rows if q[0] == p["REF NODE"] for d in range(int(q[1]), int(q[2]) + 1)) for p, _ in rb]
    ref = [a.nodes[int(p["REF NODE"])] for p, _ in rb]
    check("C-1 ★.inp — 파트마다 강체와 새 기준 절점(질량 중심) · CON1 · CON2 의 구속", rc == 3 and len(rb) == 4 and fixed == [[1, 2, 3, 4, 5], [3], [], []] and
          [p["POSITION"] for p, _ in rb] == ["CENTER OF MASS", "INPUT", "CENTER OF MASS", "CENTER OF MASS"] and same(ref[0], (.5, .5, .5)) and same(ref[1], (5, 6, 7)), (rb, ref))
    check("C-2 .inp — 기준 절점은 덱의 절점과 겹치지 않는다", len({p["REF NODE"] for p, _ in rb}) == 4 and min(int(p["REF NODE"]) for p, _ in rb) == 33)
    check("C-3 ★국소 좌표계의 구속은 못 옮김으로 말한다", card(rep, "*MAT_RIGID", 2)["class"] == "dropped" and "CMO -1" in why(rep, "*MAT_RIGID", 2) and card(rep, "*MAT_RIGID")["class"] == "approx")
    said = [("ALIAS" in why(run(binary, wd, "abaqus", deck([("SOLID", 1, 1)], SOLID + "*MAT_RIGID\n" + c10(1, "7.85E-9", 210000.0, .3, "", "", "", x) + "\n\n\n"))[2], "*MAT_RIGID")) for x in ("0.0", "vda1", 12)]
    check("C-8 ALIAS 는 이름이거나 번호일 때만 못 옮김이다(0 은 빈 칸)", said == [False, True, True], said)
    rc, text, rep = run(binary, wd, "ansys", deck([("SOLID", 1, i) for i in range(1, 5)], cards))
    check("C-4 ★.cdb — 파일럿 절점에 묶고(값은 test_export_loads.py), 요소는 탄성으로 낸다고 말한다", card(rep, "*MAT_RIGID")["class"] == "approx" and "파일럿" in why(rep, "*MAT_RIGID") and Cdb(text).mp["EX", 1] == E and len(re.findall(r"(?m)^[ \d]{63}       19        1        0", text)) == 4, why(rep, "*MAT_RIGID"))
    crack = SOLID + "*MAT_ORIENTED_CRACK\n" + c10(1, 2.5e-9, 70000.0, .22, "", "", 50.0) + "\n\n"
    rc, text, rep = run(binary, wd, "abaqus", deck([("SOLID", 1, 1)], crack))
    bc = Inp(text).get(1, "BRITTLE CRACKING")[0][1]
    check("C-5 .inp — 균열 응력 FS 에서 갈라지고, 응력이 0 이 되는 벌어짐은 정해야 하는 값이라고 말한다", bc[0] == [50.0, 0.0] and bc[1][0] == 0 and close(bc[1][1], 2 * 50 / 70000) and
          "쓰는 사람이 정해야" in why(rep, "*MAT_ORIENTED"), bc)
    imp = "*CONTROL_TERMINATION\n" + c10(1.0) + "\n*CONTROL_IMPLICIT_GENERAL\n" + c10(1, .1) + "\n"
    for t, ctl in (("abaqus", imp), ("ansys", imp)):
        rc, text, rep = run(binary, wd, t, deck([("SOLID", 1, 1)], crack, ctl))
        check("C-6 ★%s — 암시 덱의 균열 재질은 탄성으로 대신하고 못 옮김으로 말한다" % t, rc == 3 and "BRITTLE" not in text and card(rep, "*MAT_ORIENTED")["class"] == "dropped" and
              "대신 탄성 재질" in why(rep, "*MAT_ORIENTED") and "FS" not in text, why(rep, "*MAT_ORIENTED"))
        got = Inp(text).get(1, "ELASTIC")[0][1][0] if t == "abaqus" else [Cdb(text).mp["EX", 1], Cdb(text).mp["PRXY", 1]]
        check("C-7 %s — 그 탄성은 카드의 E · 푸아송비" % t, got == [70000.0, .22], got)


def section_d(binary, wd):
    print("[D 못 받는 재질]")
    cards = SOLID + "*MAT_3-PARAMETER_BARLAT\n" + c10(1, "2.7E-9", 69000.0, .33, 2, 100.0, 100.0) + "\n\n\n\n\n"
    cards += "*MAT_ELASTIC_PERI\n" + c10(2, "2.5E-9", 70000.0, 1.0) + "\n"
    cards += "*MAT_NULL\n" + c10(3, "1.0E-9") + "\n*EOS_GRUNEISEN\n" + c10(5, 1.5e6) + "\n\n*SECTION_SOLID\n" + c10(2, 11) + "\n"
    cards += "*MAT_MADE_UP_THING\n" + c10(4, 1.0, 1.0, .3) + "\n"                    # 쓰는 요소가 없다
    parts = [("SOLID", 1, 1), ("SOLID", 1, 2), ("SOLID", 2, 3, 5), ("SOLID", 1, 77), ("SOLID", None)]
    for t in ("abaqus", "ansys"):
        rc, text, rep = run(binary, wd, t, deck(parts, cards))
        if t == "abaqus":
            a = Inp(text)
            has = {e: a.get(int(re.match(r"M(\d+)", s[1]["MATERIAL"]).group(1)), "ELASTIC")[0][1][0] for e, s in a.sections().items()}
        else:
            b = Cdb(text)
            has = {e: [b.mp["EX", v[0]], b.mp["PRXY", v[0]]] for e, v in b.elem.items() if ("EX", v[0]) in b.mp}
        check("D-1 ★%s — 못 받는 재질은 카드의 E · 푸아송비로, 유리는 0.25 로 탄성을 넣는다 · 흐르는 파트 · 카드 없는 재질 · 파트 카드 없는 요소는 재질 없이" % t,
              rc == 3 and has == {1: [69000.0, .33], 2: [70000.0, .25]}, (rc, has))
        check("D-2 ★%s — 못 옮김으로 센다" % t, all(card(rep, k)["class"] == "dropped" and w in why(rep, k) for k, w in
              (("*MAT_3-PAR", "대신 탄성 재질"), ("*MAT_ELASTIC_PERI", "0.25"), ("*MAT_NULL", "흐르는"), ("*EOS_", "흐르는"), ("*MAT_MADE_UP", "쓰는 요소가 없다"))),
              [(c["keyword"], c["class"], c["why"]) for c in rep["cards"] if c["keyword"][:4] in ("*MAT", "*EOS")])
        P = [c for c in rep["cards"] if c["keyword"] == "*PART"]
        check("D-3 ★%s — 재질 없이 낸 파트는 *PART 가 못 옮김으로 말한다" % t, [c["class"] for c in P] == ["exact", "exact", "dropped", "dropped"] and "흐르는" in " ".join(P[2]["why"]) and
              "MID 77" in " ".join(P[3]["why"]), P)
        d = rep["target_detail"]
        check("D-4 %s — 보고의 재질 표와 재질 없는 파트" % t, [m["as"] for m in d["materials"]] == ["substitute_elastic", "substitute_elastic", "none", "none"] and sorted(d["parts_without_material"]) == [3, 4, 5], d)
        if t == "ansys":
            nos = {b.elem[e][0] for e in (3, 4, 5)}
            check("D-5 ★ansys — 재질 없는 요소의 번호는 정의하지 않은 것이다(덱의 재질 1 을 물려받지 않는다)", len(nos) == 1 and not any(k[1] in nos for k in list(b.mp) + list(b.tb)) and
                  "is not defined" in text and d["undefined_material"] in nos, (nos, b.elem))
        rc, text, rep = run(binary, wd, t, deck([("SOLID", 1, 1)], SOLID + "*MAT_3-PARAMETER_BARLAT\n" + c10(1, "2.7E-9", -12, .33) + "\n\n\n\n\n"))
        check("D-6 ★%s — 대신 넣을 값도 읽지 못하면(E 가 곡선 번호) 쓰지 않는다" % t, rc == 1 and not text and "BARLAT 1" in rep["error"], (rc, rep["error"]))
        rc, text, rep = run(binary, wd, t, deck([("SOLID", 1, 1)], SOLID + MAT24 + c10(1, "7.8E-9", 210000.0, .3) + "\n" + c10("", "", 99) + "\n\n\n"))
        check("D-7 %s — 아는 재질이라도 곡선이 덱에 없으면 탄성으로 대신하고 까닭을 말한다" % t, rc == 3 and "LCSS 99" in why(rep, MAT24[:-1]) and "대신 탄성" in why(rep, MAT24[:-1]), why(rep, MAT24[:-1]))
        two = SOLID + "".join("*MAT_ELASTIC\n" + c10(1, ro, e, .3) + "\n" for ro, e in ((0, 210000.0), ("1.0E-9", 5.0)))
        rc, text, rep = run(binary, wd, t, deck([("SOLID", 1, 1)], two))
        ela = [x for x in (Inp(text).get(1, "ELASTIC")[0][1][0] if t == "abaqus" else [Cdb(text).mp["EX", 1]])][0]
        check("D-8 %s — 같은 MID 를 두 번 정의하면 앞 카드를 쓰고 뒤 카드를 못 옮김으로 · 밀도가 없으면 그렇게 말한다" % t, ela == 210000.0 and card(rep, "*MAT_ELASTIC", 1)["class"] == "dropped" and
              "두 번 정의" in why(rep, "*MAT_ELASTIC", 1) and "밀도가 없는" in why(rep, "*MAT_ELASTIC"), (ela, [c for c in rep["cards"] if c["keyword"][:4] == "*MAT"]))
        # 재질 표에 빠져 있던 이름 — 첫 카드에 밀도 · E · 푸아송비가 있으면 탄성으로(Vol_II), 없으면 까닭이 사실이어야 한다
        for kw, row in [("*MAT_" + x, c10(1, "7.8E-9", 210000.0, .3, 300.0, 1000.0)) for x in ("081", "PLASTICITY_WITH_DAMAGE", "PLASTICITY_WITH_DAMAGE_STOCHASTIC", "082", "PLASTICITY_WITH_DAMAGE_ORTHO", "082_RCDC", "PLASTICITY_WITH_DAMAGE_ORTHO_RCDC", "120_JC", "GURSON_RCDC",
                        "122_TAB", "HILL_3R_TABULATED", "216", "ELASTIC_PHASE_CHANGE", "238", "PERT_PIECEWISE_LINEAR_PLASTICITY", "001_FLUID")] + [("*MAT_" + x, c10(1, "7.8E-9", 9.0, 9.0, 210000.0, .3)) for x in ("187", "SAMP-1")]:
            rc, text, rep = run(binary, wd, t, deck([("SOLID", 1, 1)], SOLID + kw + "\n" + row + "\n" + "\n".join([c10(0.0)] * 6) + "\n"))
            ela = (Inp(text).get(1, "ELASTIC")[0][1][0] if t == "abaqus" else [Cdb(text).mp["EX", 1], Cdb(text).mp["PRXY", 1]]) if text else None
            check("D-9 ★%s %s — 그 값의 탄성으로 대신하고 못 옮김으로 말한다" % (t, kw), rc == 3 and ela == [210000.0, .3] and card(rep, kw)["class"] == "dropped" and "대신 탄성 재질" in why(rep, kw), (rc, ela, rep["error"]))
        for kw, word in (("*MAT_012", "나란히 있는 재질이 아니다"), ("*MAT_FABRIC", "나란히 있는 재질이 아니다"), ("*MAT_ANISOTROPIC_ELASTIC", "나란히 있는 재질이 아니다"), ("*MAT_002_ANIS", "나란히 있는 재질이 아니다"), ("*MAT_054", "나란히 있는 재질이 아니다"), ("*MAT_MADE_UP_THING", "자리를 모르는 재질")):
            rc, text, rep = run(binary, wd, t, deck([("SOLID", 1, 1)], SOLID + kw + "\n" + c10(1, "7.8E-9", 210000.0, .3) + "\n" + "\n".join([c10(0.0)] * 6) + "\n"))
            check("D-10 ★%s %s — 탄성으로 바꿀 값을 모르면 쓰지 않고, 표에 없는 재질을 「없다」 고 단정하지 않는다" % (t, kw), rc == 1 and not text and word in rep["error"], (rc, rep["error"]))
        # 허니컴의 E · 푸아송비는 다 눌린 뒤의 값이다(Vol_II 2-271 · 2-872) — 값은 그대로 쓰되 그렇게 말하고, 눌리기 전의 계수를 함께 적는다
        for kw in ("*MAT_026", "*MAT_HONEYCOMB", "*MAT_126", "*MAT_MODIFIED_HONEYCOMB"):
            rows = c10(1, "1.0E-10", 210000.0, .3, 300.0, .05) + "\n" + c10(11, 12, 13, 14) + "\n" + c10(901.0, 302.0, 303.0, 104.0) + "\n\n\n"
            rc, text, rep = run(binary, wd, t, deck([("SOLID", 1, 1)], SOLID + kw + "\n" + rows))
            ela = (Inp(text).get(1, "ELASTIC")[0][1][0] if t == "abaqus" else [Cdb(text).mp["EX", 1], Cdb(text).mp["PRXY", 1]]) if text else None
            check("D-11 ★%s %s — 대신 넣은 E 가 다 눌린 뒤의 값이라고 말하고 눌리기 전의 계수를 적는다" % (t, kw), rc == 3 and ela == [210000.0, .3] and card(rep, kw)["class"] == "dropped" and
                  all(x in why(rep, kw) for x in ("다 눌린 뒤의 값", "EAAU 901", "EBBU 302", "ECCU 303")), (rc, ela, why(rep, kw)))
        rc, text, rep = run(binary, wd, t, deck([("SOLID", 1, 1)], SOLID + "*MAT_081\n" + c10(1, "7.8E-9", 210000.0, .3, 300.0) + "\n" + "\n".join([c10(0.0)] * 6) + "\n"))
        check("D-12 %s — 다른 재질에는 그 말을 하지 않는다" % t, rc == 3 and "눌린" not in why(rep, "*MAT_081"), why(rep, "*MAT_081"))


def section_e(binary, wd):
    print("[E 섹션]")
    G = E / 2.6
    ela = "*MAT_ELASTIC\n" + c10(1, "7.85E-9", 210000.0, .3) + "\n*MAT_ELASTIC\n" + c10(2, "1.0E-9", 1000.0, .25) + "\n"
    sh = lambda i, ef, c1, c2: "*SECTION_SHELL\n" + c10(i, ef, *c1) + "\n" + c10(*c2) + "\n"
    cards = ela + sh(1, 2, (0.833, 5), (.5, .5, .5, .5, 1.0, .25)) + sh(2, 16, ("", 3), (.4, .4, .4, .4, -1.0)) + sh(3, 2, ("", 1), (.3, .3, .3, .3)) + sh(4, 2, (), (0.0,))
    cards += "*SECTION_TSHELL\n" + c10(5, 1, "", 2) + "\n*SECTION_SOLID\n" + c10(6, 1) + "\n*SECTION_SOLID\n" + c10(7, 19) + "\n*SECTION_BEAM\n" + c10(8, 1) + "\n" + c10(1.0, 1.0, 1.0, 1.0) + "\n"
    cards += "*PART_COMPOSITE\nlayers\n" + c10(9, 16, "", 1.0) + "\n" + c10(1, .1, 0.0, "", 2, .3, 90.0) + "\n" + c10(1, .2, 45.0) + "\n"
    cards += "*HOURGLASS\n" + c10(3, 5, .05) + "\n*HOURGLASS\n" + c10(4, 6, .1) + "\n*CONTROL_HOURGLASS\n" + c10(1, .1) + "\n"
    parts = [("SHELL", 1, 1, "", 3), ("SHELL", 2, 1), ("SHELL", 3, 1), ("SHELL", 4, 1), ("TSHELL", 5, 1), ("SOLID", 6, 1, "", 4), ("SOLID", 7, 2), ("BEAM", 8, 1), ("SHELL", None), ("SHELL", 1, 2), ("SOLID", 6, 1)]
    text0 = deck(parts, cards)
    n4 = "".join("%8d" % x for x in [50, 1, 9, 10, 11, 12]) + "\n" + "%16.4f" * 4 % (.7, .7, .7, .7) + "\n" + "".join("%8d" % x for x in [51, 1, 1, 2, 3, 4]) + "\n" + "%16.4f" * 4 % (.1, .2, .3, .4) + "\n"
    text0 = text0.replace("*END\n", "*ELEMENT_SHELL_THICKNESS\n" + n4 + "*END\n")
    rc, text, rep = run(binary, wd, "abaqus", text0)
    a = Inp(text)
    S = a.sections()
    get = lambda e: (S[e][0], {k: S[e][1].get(k) for k in ("SECTION INTEGRATION", "OFFSET", "DENSITY", "STACK DIRECTION", "CONTROLS")}, [[float(x) for x in r if x and x[0] != "M"] for r in S[e][2]], S[e][3])
    kw, par, row, k = get(1)
    check("E-1 ★.inp — 셸: 두께 · 적분점 · 기준면(NLOC 1 → 0.5) · 덧붙은 질량(MAREA) · SHRF·G·t", rc == 3 and kw == "SHELL SECTION" and row == [[.5, 5]] and par["OFFSET"] == "0.5" and par["DENSITY"] == "0.25" and
          par["SECTION INTEGRATION"] == "GAUSS" and close(float(k[0][0]), .833 * G * .5) and close(float(k[0][1]), .833 * G * .5), get(1))
    check("E-2 ★.inp — 요소 카드의 두께마다 섹션이 따로다 · 절점마다 다르면 평균", get(50)[2] == [[.7, 5]] and get(51)[2] == [[.25, 5]] and close(float(get(50)[3][0][0]), .833 * G * .7) and
          "평균" in why(rep, "*ELEMENT_SHELL_THICKNESS"), (get(50), get(51)))
    check("E-3 .inp — NLOC -1 · NIP 3 · SHRF 빈 칸은 1.0", get(2)[1]["OFFSET"] == "-0.5" and get(2)[2] == [[.4, 3]] and close(float(get(2)[3][0][0]), G * .4), get(2))
    check("E-4 .inp — NIP 1 은 적을 수 없어 두 점이고 말한다", get(3)[2] == [[.3, 2]] and "NIP 1" in why(rep, "*SECTION_SHELL", 2), get(3))
    check("E-5 ★.inp — 두께를 모르는 셸 · 보에는 섹션을 걸지 않고 *PART 와 파일이 말한다", 4 not in S and 8 not in S and card(rep, "*PART", 3)["class"] == "dropped" and "두께" in why(rep, "*PART", 3) and
          "단면" in why(rep, "*PART", 7) and "** P4_p4: shell thickness is not known" in text and "** P8_p8: beam section" in text and card(rep, "*SECTION_SHELL", 3)["class"] == "dropped", why(rep, "*PART", 3))
    check("E-6 .inp — 두께 셸은 쌓는 방향 3 · 정식 1 의 가우스 2 점은 LS-DYNA 가 3 점으로 바꾼다", get(5)[1]["STACK DIRECTION"] == "3" and same(get(5)[2][0], [1.0, 3]), get(5))
    check("E-7 .inp — 응집 요소에 연속체 재질을 건 것을 말한다", get(7)[0] == "COHESIVE SECTION" and S[7][1]["RESPONSE"] == "CONTINUUM" and "떨어지는" in why(rep, "*SECTION_SOLID", 1), get(7))
    ply = [r for r in S[9][2]]
    check("E-8 ★.inp — 층: 아래부터 두께 · 재질 · 각 · 전단은 층마다의 G·t 합", "COMPOSITE" in S[9][1] and [(float(r[0]), r[2], float(r[3])) for r in ply] == [(.1, "M1", 0), (.3, "M2", 90), (.2, "M1", 45)] and
          close(float(S[9][3][0][0]), G * .3 + 400 * .3) and get(9)[1]["OFFSET"] == "0.5" and "심프슨" in why(rep, "*PART_COMPOSITE"), S[9])
    ctl = {par["NAME"]: par["HOURGLASS"] for kw, par, _r in a.cards if kw == "SECTION CONTROLS"}
    check("E-9 ★.inp — 모래시계: 파트의 카드(5 → STIFFNESS · 6 → ENHANCED), 없으면 *CONTROL_HOURGLASS(1 → VISCOUS · 솔리드만)", [ctl.get(get(e)[1]["CONTROLS"]) for e in (1, 6, 11)] == ["STIFFNESS", "ENHANCED", "VISCOUS"] and
          get(3)[1]["CONTROLS"] is None and get(2)[1]["CONTROLS"] is None, ctl)
    check("E-10 모래시계 카드는 근사다 · 셸에 점성꼴이 없다고 말한다", [card(rep, "*HOURGLASS", q)["class"] for q in (0, 1)] == ["approx"] * 2 and card(rep, "*CONTROL_HOURGLASS")["class"] == "approx" and
          "점성꼴" in why(rep, "*CONTROL_HOURGLASS"), why(rep, "*CONTROL_HOURGLASS"))
    rc, text, rep = run(binary, wd, "ansys", text0)
    b = Cdb(text)
    s = lambda e: (b.sec[b.elem[e][2]], b.off.get(b.elem[e][2]), b.ctl.get(b.elem[e][2]))
    check("E-11 ★.cdb — 셸 섹션: 두께 · 재질 · 점 수 · 기준면 · 전단 · 덧붙은 질량", s(1)[0] == [(.5, 1, 0, 5)] and s(1)[1] == "TOP" and close(float(s(1)[2][0]), .833 * G * .5) and s(1)[2][2:] == ["0", "0.25"], s(1))
    check("E-12 ★.cdb — 같은 SECID 를 다른 재질이 쓰면 섹션이 따로다 · 요소마다의 두께도", s(10)[0] == [(.5, 2, 0, 5)] and s(50)[0] == [(.7, 1, 0, 5)] and s(51)[0][0][0] == .25, (s(10), s(50)))
    check("E-13 .cdb — 점 수 1 은 그대로 · 두께 셸은 비율 1", s(3)[0] == [(.3, 1, 0, 1)] and s(5)[0] == [(1.0, 1, 0, 3)] and b.elem[5][1] == 190, (s(3), s(5)))
    check("E-14 ★.cdb — 층마다 한 줄", s(9)[0] == [(.1, 1, 0, 1), (.3, 2, 90, 1), (.2, 1, 45, 1)] and s(9)[1] == "TOP", s(9))
    check("E-15 ★.cdb — 두께를 모르는 셸 · 솔리드는 정의하지 않은 섹션을 가리킨다 · 보 · 응집은 *PART 가 말한다", not {b.elem[e][2] for e in (4, 6, 7, 8)} & set(b.sec) and
          all(w in why(rep, "*PART", q) for q, w in ((3, "두께"), (6, "TB,CZM"), (7, "단면"))), b.elem)
    # 읽지 못한 칸 — 정의가 있는 변수라도 이 두 대상은 풀지 않는다. 두께 하나를 모르면 두께를 모르는 섹션이고(T1 로 메우지 않는다), SHRF 를 모르면 가로 전단을 적지 않는다
    var = "*PARAMETER\nR v             1.2\n"
    for t in ("abaqus", "ansys"):
        def shell(c1, c2):
            _rc, text, rep = run(binary, wd, t, deck([("SHELL", 1, 1), ("SOLID", 6, 1)], var + ela + sh(1, 2, c1, c2) + "*SECTION_SOLID\n" + c10(6, 1) + "\n"))
            if t == "abaqus":
                q = Inp(text).sections().get(1)
                return q and float(q[2][0][0]), q and [float(x) for x in q[2][0][1:2]], q and q[3], why(rep, "*SECTION_SHELL"), card(rep, "*SECTION_SHELL")["class"]
            b = Cdb(text)
            n = b.elem[1][2]
            return n in b.sec and b.sec[n][0][0], n in b.sec and [b.sec[n][0][3]], b.ctl.get(n), why(rep, "*SECTION_SHELL"), card(rep, "*SECTION_SHELL")["class"]
        full = shell((.8, 5), (1.0, 1.2, 1.2, 1.4))
        check("E-17 %s — 절점마다 다른 두께는 평균" % t, close(full[0], 1.2) and full[1] == [5] and full[2], full)
        for k in range(4):
            got = shell((.8, 5), [("&v" if q == k else x) for q, x in enumerate((1.0, 1.2, 1.2, 1.4))])
            check("E-18 ★%s — T%d 가 변수면 두께를 다른 칸으로 메우지 않고 섹션을 걸지 않는다" % (t, k + 1), not got[0] and got[4] == "dropped" and "두께" in got[3], got)
        got = shell(("&v", 5), (1.0, 1.2, 1.2, 1.4))
        check("E-19 ★%s — SHRF 가 변수면 가로 전단을 적지 않고(배율 1 로 적었다) 까닭을 말한다" % t, close(got[0], 1.2) and not got[2] and got[4] == "dropped" and "&v" in got[3] and "변수를 값으로 풀지 않는다" in got[3], got)
        got = shell((.8, "&v"), (1.0, 1.2, 1.2, 1.4))
        check("E-20 %s — NIP 이 변수면 기본 2 점으로 둔 것을 말한다" % t, got[1] == [2 if t == "abaqus" else 3] and got[4] == "dropped" and "기본 2 점으로 두었다" in got[3], got)
    small = deck([("SHELL", 1, 1), ("SHELL", 2, 1)], ela + sh(1, 2, (), (.5, .5, .5, .5)) + sh(2, 2, ("", 3, "", -7), (.4, .4, .4, .4)))
    for t in ("abaqus", "ansys"):
        rc, text, rep = run(binary, wd, t, small)
        pts = Inp(text).sections()[1][2][0][1] if t == "abaqus" else str(Cdb(text).sec[Cdb(text).elem[1][2]][0][3])
        check("E-16 %s — NIP 빈 칸은 LS-DYNA 의 기본 2 점(ANSYS 는 홀수로 올려 3) · 사용자 적분 규칙(IRID)은 옮기지 않았다고 말한다" % t, pts == ("2" if t == "abaqus" else "3") and "QR/IRID -7" in why(rep, "*SECTION_SHELL", 1),
              (pts, why(rep, "*SECTION_SHELL", 1)))
    hg = SOLID.replace(c10(1, 2), c10(1, 1)) + "*HOURGLASS\n" + c10(3, 1, .1) + "\n" + ela
    kinds = []
    for control in ("*CONTROL_TERMINATION\n" + c10(1.0) + "\n", "*CONTROL_IMPLICIT_GENERAL\n" + c10(1, .1) + "\n"):
        rc, text, rep = run(binary, wd, "abaqus", deck([("SOLID", 1, 1, "", 3)], hg, control))
        kinds.append(([p["HOURGLASS"] for kw, p, _r in Inp(text).cards if kw == "SECTION CONTROLS"], "점성꼴" in why(rep, "*HOURGLASS")))
    check("E-17 ★.inp — 점성꼴 모래시계(IHQ 1)는 Explicit 에만 있어 암시 덱에는 적지 않고 말한다", kinds == [(["VISCOUS"], False), ([], True)], kinds)


def section_h(binary, wd):
    print("[H 폼 — 57 · 181 의 PR 이 0 과 0.49 사이]")
    FOAM, IMPL = "*MAT_LOW_DENSITY_FOAM\n", "*CONTROL_IMPLICIT_GENERAL\n" + c10(1, .1) + "\n"
    c = [(0, 0), (.1, .05), (.5, .08), (.8, .9), (.9, 3.0)]
    foam = lambda r1=(), r2=(), pts=c: SOLID + FOAM + c10(1, 6e-11, .5, 9, *r1) + "\n" + c10(*r2) + "\n" + curve(9, pts, sfo=2.0)
    one = [("SOLID", 1, 1)]
    rc, text, rep = run(binary, wd, "abaqus", deck(one, foam()))
    a = Inp(text)
    way = {p["DIRECTION"]: r for p, r in a.get(1, "UNIAXIAL TEST DATA")}
    check("H-1 ★.inp — 명시 덱의 57: 압축 곡선은 절대값 그대로(배율을 먹여) · 인장은 E 의 직선", rc == 3 and a.get(1, "LOW DENSITY FOAM") == [({}, [])] and
          same([x for r in way["COMPRESSION"] for x in r], [x for e, s in c for x in (2 * s, e)]) and way["TENSION"] == [[0, 0], [.5, 1]] and card(rep, FOAM[:-1])["class"] == "approx", way)
    check("H-2 57 — 점성(DAMP 의 기본 0.05)과 Abaqus 의 늦게 따라오는 변형을 말한다", "DAMP 0.05" in why(rep, FOAM[:-1]) and "이완 시간" in why(rep, FOAM[:-1]), why(rep, FOAM[:-1]))
    rc, text, rep = run(binary, wd, "abaqus", deck(one, foam((.02, .1, 10.0), (5.0, 1, "", 3.0, 2.0, 7.0, 1.0))))
    par, w = Inp(text).get(1, "LOW DENSITY FOAM")[0][0], why(rep, FOAM[:-1])
    check("H-3 ★.inp — TC · FAIL 은 TENSION CUTOFF · FAIL=YES 이고 요소를 지우는 차이를 말한다", float(par["TENSION CUTOFF"]) == .02 and par["FAIL"] == "YES" and "요소를 지운다" in w, (par, w))
    check("H-4 ★57 — 이력 제하 · 속도 효과 · 기준 형상은 못 옮김이고 접촉 강성도 말한다", card(rep, FOAM[:-1])["class"] == "dropped" and all(x in w for x in ("HU 0.1", "ED", "REF", "KCON")), w)
    rc, text, rep = run(binary, wd, "abaqus", deck(one, foam((.02,)), IMPL))
    a = Inp(text)
    (par, _), (p2, rows) = a.get(1, "HYPERFOAM")[0], a.get(1, "UNIAXIAL TEST DATA")[0]
    w = why(rep, FOAM[:-1])
    check("H-5 ★.inp — 암시 덱의 57: 하이퍼폼에 압축 자료만 음수로, 0 점은 빼고 · 푸아송비 0", rc == 3 and par == {"N": "2", "TEST DATA INPUT": "", "POISSON": "0."} and not p2 and
          same(sorted(x for r in rows for x in r), sorted(x for e, s in c[1:] for x in (-2 * s, -e))) and [r[1] for r in rows] == sorted(r[1] for r in rows), (par, rows))
    check("H-6 ★암시 덱의 57 — 맞춤의 어긋남 · 인장 · 인장 한계를 말한다", all(x in w for x in ("13 %", "인장은", "TC 0.02")) and card(rep, FOAM[:-1])["class"] == "dropped", w)
    down = [(0, 0), (.1, .5), (.5, .4), (.8, .9)]
    rc, text, rep = run(binary, wd, "abaqus", deck(one, foam(pts=down)))
    check("H-7 ★명시 덱의 57 — 응력이 줄어드는 곡선은 못 받고, 카드에 푸아송비가 없어 파일을 쓰지 않는다", rc == 1 and not text and "줄어드는" in why(rep, FOAM[:-1]) and "FOAM 1" in rep["error"], (rc, rep["error"]))
    rc, text, rep = run(binary, wd, "abaqus", deck(one, foam(pts=[(0, 0), (.1, .5), (.5, .5), (.8, .9)])))
    check("H-8 57 — 응력이 같은 이웃 점은 확인하지 못했다고 말한다", rc == 3 and "같은 이웃 점" in why(rep, FOAM[:-1]))
    rc, text, rep = run(binary, wd, "abaqus", deck(one, foam(pts=[(-.2, -.1), (.2, .3), (.8, .9)])))
    rows = {p["DIRECTION"]: r for p, r in Inp(text).get(1, "UNIAXIAL TEST DATA")}["COMPRESSION"]
    check("H-9 57 — 0 앞에서 시작하는 곡선은 (0, 0) 으로 적고 그 자리의 응력을 말한다", rows[0] == [0, 0] and len(rows) == 3 and "응력 0.2" in why(rep, FOAM[:-1]), (rows, why(rep, FOAM[:-1])))
    rc, text, rep = run(binary, wd, "abaqus", deck(one, foam(("1.0E20",), pts=[(.1, .25), (.8, .9)])))
    a = Inp(text)
    rows = {p["DIRECTION"]: r for p, r in a.get(1, "UNIAXIAL TEST DATA")}["COMPRESSION"]
    check("H-15 57 — 0 뒤에서 시작하는 곡선은 (0, 0) 을 앞에 더한다 · TC 의 기본 1e20 은 인장 한계가 아니다", same([x for r in rows for x in r], [0, 0, .5, .1, 1.8, .8]) and a.get(1, "LOW DENSITY FOAM")[0][0] == {}, rows)
    table = "*DEFINE_TABLE\n" + c10(9) + "\n%20.6g\n%20.6g\n" % (20, 80) + curve(11, c) + curve(12, c)
    rc, text, rep = run(binary, wd, "abaqus", deck(one, SOLID + FOAM + c10(1, 6e-11, .5, 9) + "\n\n" + table))
    check("H-10 57 — 온도마다의 곡선(표)은 옮기지 않는다고 말하고 멈춘다", rc == 1 and "온도" in why(rep, FOAM[:-1]), (rc, why(rep, FOAM[:-1])))
    shell = "*SECTION_SHELL\n" + c10(2, 2) + "\n" + c10(1.0, 1.0, 1.0, 1.0) + "\n*SECTION_SHELL\n" + c10(3, 16) + "\n" + c10(1.0, 1.0, 1.0, 1.0) + "\n"
    said = []
    for sec, control in ((2, ""), (2, IMPL), (3, IMPL)):
        rc, text, rep = run(binary, wd, "abaqus", deck([("SHELL", sec, 1)], foam() + shell, control))
        said.append("받는다고 적은 요소가 아니다" in why(rep, FOAM[:-1]) and card(rep, FOAM[:-1])["class"] == "dropped")
    check("H-11 ★폼을 받지 않는 요소에 걸면 말한다 — *LOW DENSITY FOAM 은 솔리드만 · *HYPERFOAM 은 S4 를 뺀 셸까지", said == [True, False, True], said)
    test = [(-.4, -4.0), (-.1, -.65), (0, 0), (.1, .55), (.6, 2.3)]
    rubber = SOLID + "*MAT_SIMPLIFIED_RUBBER/FOAM\n" + c10(1, 1e-9, 0) + "\n" + c10(1.0, 1.0, 1.0, 9, "", "", "", .2) + "\n" + c10("", "", "", "", 1.0) + "\n" + c10(1.1, 100.0) + "\n" + curve(9, test)
    rc, text, rep = run(binary, wd, "abaqus", deck(one, rubber))
    a = Inp(text)
    par, rows, vis = a.get(1, "HYPERFOAM")[0][0], a.get(1, "UNIAXIAL TEST DATA")[0][1], a.get(1, "VISCOELASTIC")
    check("H-12 ★.inp — 181 의 폼 갈래(PR 0.2): 하이퍼폼에 압축 · 인장 자료를 함께, 카드의 PR 로", rc == 3 and par == {"N": "2", "TEST DATA INPUT": "", "POISSON": "0.2", "MODULI": "LONG TERM"} and
          same([x for r in rows for x in r], [x for e, s in test if e for x in (s, e)]) and "맞추는 일을 Abaqus 에" in why(rep, "*MAT_SIMPLIFIED"), (par, rows))
    g = 5.5 / 2 / 1.2                                                      # 처음 기울기 0.55/0.1 · PR 0.2
    check("H-13 181 폼의 이완 — 비율은 Gi/(G + ΣGi)", len(vis) == 1 and close(vis[0][1][0][0], 1.1 / (g + 1.1)) and close(vis[0][1][0][2], .01), vis)
    for cards, kw in ((foam(), FOAM[:-1]), (rubber, "*MAT_SIMPLIFIED")):
        rc, text, rep = run(binary, wd, "ansys", deck(one, cards))
        check("H-14 ★.cdb — %s 의 폼은 못 옮김이고 셈한 탄성으로 대신한다(J 절)" % kw, rc == 3 and not Cdb(text).tb and card(rep, kw)["class"] == "dropped" and "폼 거동" in why(rep, kw), (rc, rep["error"]))


def section_j(binary, wd):
    print("[J ANSYS — 시험 곡선으로 준 고무(27 · 77 · 181) · 폼(57 · 181)은 셈한 탄성으로 대신한다(사용자 결정 2026-12-23)]")
    one = [("SOLID", 1, 1)]
    test = [(-.4, -4.0), (-.1, -.65), (0, 0), (.1, .55), (.6, 2.3), (1.5, 5.0)]      # 처음 기울기 5.5
    r181 = lambda km=2000.0, pr="", ro=1e-9, sp=(2.0, 4.0, .5), lc=9, kw="*MAT_SIMPLIFIED_RUBBER/FOAM\n", tail="": \
        SOLID + kw + c10(1, ro, km) + "\n" + c10(*sp, lc, "", "", "", pr) + "\n" + tail
    bent = curve(9, [(2 * x, 2 * y) for x, y in test])                                # 시편 — 길이 2 · 단면 2
    rubber = lambda k, s=5.5: (3 * k * s / (3 * k + s / 3), (3 * k - 2 * s / 3) / (2 * (3 * k + s / 3)))            # G = S/3 · E = 9KG/(3K+G) · ν = (3K-2G)/(2(3K+G))
    squeeze = [(0, 0), (.1, .05), (.5, .08), (.8, .9), (.9, 3.0)]
    f57 = lambda e=.5, lc=9, ro=6e-11, more=(), kw="*MAT_LOW_DENSITY_FOAM\n": SOLID + kw + c10(1, ro, e, lc, *more) + "\n\n"
    push = curve(9, squeeze, sfo=2.0)                                                 # 처음 기울기 1.0
    table = lambda pts: "*DEFINE_TABLE\n" + c10(9) + "\n%20.6g\n%20.6g\n" % (.01, 10) + curve(11, pts) + curve(12, [(x, 3 * y) for x, y in pts])
    away, c20 = "&hu", lambda *v: "".join("%20s" % x for x in v)
    M27, M77H, M77O = "*MAT_MOONEY-RIVLIN_RUBBER\n", "*MAT_HYPERELASTIC_RUBBER\n", "*MAT_OGDEN_RUBBER\n"
    # 상수를 시험 곡선에 맞추는 꼴 — 27 은 LCID · 77 은 N > 0(PR < 0 이면 Card 2 가 먼저다)
    r27 = lambda pr=.495, sp=(2.0, 4.0, .5), lc=9, ro=1e-9, kw=M27, ab=("", ""): SOLID + kw + c10(1, ro, pr, *ab) + "\n" + c10(*sp, lc) + "\n"
    r77 = lambda kw, pr=.495, sp=(2.0, 4.0, .5), lc=9, data="", two=None, n=2, ro=1e-9, more=(): \
        SOLID + kw + c10(1, ro, pr, n, *more) + "\n" + (c10(*two) + "\n" if two else "") + c10(*sp, lc, data) + "\n"
    byPr = lambda s=5.5, nu=.495, times=3: (2 * s / times * (1 + nu), nu, 1e-9)       # G = S/3(단축) · S/6(이축) · S/4(순수 전단)
    byD1 = lambda d1, s=5.5: rubber(2 / d1, s) + (1e-9,)                              # K = 2/D1

    cases = [("181 고무 — 시편 치수로 나눈 처음 기울기와 KM", r181() + bent, rubber(2000.0) + (1e-9,), ("처음 기울기 5.5", "KM 2000", "곡선 9")),
             ("181 고무 — 번호 이름 · 제목 · 배율", r181(km=30.0, sp=(1.0, 1.0, 1.0), kw="*MAT_181_TITLE\nseal\n") + curve(9, test, sfo=2.0), rubber(30.0, 11.0) + (1e-9,), ("처음 기울기 11",)),
             ("181 고무 — 속도 표는 가장 느린 곡선", r181(sp=(1.0, 1.0, 1.0)) + "\n" + table(test), rubber(2000.0) + (1e-9,), ("표 9", "가장 느린", "0.01")),
             ("181 고무 — PR 0.49 이상은 비압축 고무다(PR 은 시간 간격에만)", r181(pr=.495) + bent, rubber(2000.0) + (1e-9,), ("KM 2000",)),
             ("181 고무 — 이완 항은 넣지 않는다", r181(tail=c10("", "", "", "", 1.0) + "\n" + c10(1.1, 100.0) + "\n") + bent, rubber(2000.0) + (1e-9,), ("이완",)),
             ("181 폼(PR 0.2) — 처음 기울기와 카드의 PR", r181(km=0, pr=.2) + bent, (5.5, .2, 1e-9), ("처음 기울기", "PR")),
             ("57 — 압축 곡선의 처음 기울기(음해법의 E) · 옆으로 퍼지지 않아 0", f57() + push, (1.0, 0, 6e-11), ("압축 곡선 9 의 처음 기울기", "카드의 E 0.5", "푸아송비 0")),
             ("57 — 번호 이름 · 쉼표 줄", SOLID + "*MAT_057\n1,6.0E-11,0.5,9\n\n" + push, (1.0, 0, 6e-11), ("처음 기울기",)),
             ("57 — 카드의 E 가 0 이어도 곡선으로 셈한다", f57(e=0) + push, (1.0, 0, 6e-11), ("처음 기울기",)),
             ("57 — 0 뒤에서 시작하는 곡선은 첫 두 점의 기울기", f57() + curve(9, [(.1, .25), (.8, .95)]), (1.0, 0, 6e-11), ("처음 기울기",)),
             ("57 — 0 앞에서 시작하는 곡선", f57() + curve(9, [(-.2, -.1), (.2, .3), (.8, .9)]), (1.0, 0, 6e-11), ("처음 기울기",)),
             ("57 — 온도마다의 곡선(표)은 못 읽어 카드의 E", f57() + table(squeeze), (.5, 0, 6e-11), ("카드의 E", "인장")),
             ("57 — 곡선이 덱에 없으면 카드의 E", f57(lc=77), (.5, 0, 6e-11), ("카드의 E", "인장")),
             ("57 — 처음이 평평한 곡선은 카드의 E", f57() + curve(9, [(0, 0), (.1, 0), (.8, .9)]), (.5, 0, 6e-11), ("카드의 E", "인장")),
             ("181 — _WITH_FAILURE 의 첫 두 줄도 같다", r181(kw="*MAT_SIMPLIFIED_RUBBER/FOAM_WITH_FAILURE\n", tail=c10(1.0, 2.0) + "\n") + bent, rubber(2000.0) + (1e-9,), ("처음 기울기 5.5",)),
             ("181 — 키워드의 + (LONG 줄)", SOLID + "*MAT_SIMPLIFIED_RUBBER/FOAM +\n" + c20(1, 1e-9, 2000.0) + "\n" + c20(2.0, 4.0, .5, 9) + "\n" + bent, rubber(2000.0) + (1e-9,), ("처음 기울기 5.5",)),
             ("57 — 제목 · 카드의 E 가 변수여도 곡선으로 셈한다", f57(e=away, kw="*MAT_LOW_DENSITY_FOAM_TITLE\nfoam\n") + push, (1.0, 0, 6e-11), ("처음 기울기",)),
             ("57 — 다른 칸이 변수여도 E 는 셈한다", f57(more=("", away)) + push, (1.0, 0, 6e-11), ("처음 기울기",)),
             ("27 — 시편 치수로 나눈 처음 기울기와 카드의 PR", r27() + bent, byPr(), ("단축 시험 곡선 9", "처음 기울기 5.5", "세 배", "카드의 PR")),
             ("27 — 번호 이름 · 제목 · 배율 · 치수 0 은 1", r27(pr=.4997, sp=("", "", ""), kw="*MAT_027_TITLE\nseal\n") + curve(9, test, sfo=2.0), byPr(11.0, .4997), ("처음 기울기 11",)),
             ("27 — A · B 가 함께 적혀 있어도(변수여도) 곡선이 이긴다", r27(ab=(away, 9.0)) + bent, byPr(), ("처음 기울기 5.5",)),
             ("27 — 키워드의 + (LONG 줄)", SOLID + M27[:-1] + " +\n" + c20(1, 1e-9, .495) + "\n" + c20(2.0, 4.0, .5, 9) + "\n" + bent, byPr(), ("처음 기울기 5.5",)),
             ("27 — 압축만 잰 곡선", r27(sp=(1.0, 1.0, 1.0)) + curve(9, [(-.4, -4.0), (-.1, -.65), (0, 0)]), byPr(6.5), ("처음 기울기 6.5",)),
             ("77_H — 단축(DATA 0) · 다른 칸이 변수여도", r77(M77H, more=("", away)) + bent, byPr(), ("단축 시험 곡선 9", "처음 기울기 5.5", "세 배", "카드의 PR")),
             ("77_H — 번호 이름 · 제목 · DATA 1", r77("*MAT_077_H_TITLE\nseal\n", data=1) + bent, byPr(), ("단축",)),
             ("77_H — 쉼표 줄", SOLID + "*MAT_077_H\n1,1.0E-9,0.495,1\n2.0,4.0,0.5,9\n" + bent, byPr(), ("처음 기울기 5.5",)),
             ("77_O — 단축(DATA 빈 칸)", r77(M77O) + bent, byPr(), ("단축 시험 곡선 9", "세 배")),
             ("77_O — 이축(DATA 2)은 여섯 배", r77(M77O, data=2) + bent, byPr(times=6), ("등이축 시험 곡선 9", "여섯 배")),
             ("77_O — 순수 전단(DATA 3)은 네 배", r77("*MAT_077_O\n", data=3) + bent, byPr(times=4), ("순수 전단 시험 곡선 9", "네 배")),
             ("77_O — PR 이 음수면 둘째 줄은 Card 2 이고 PR 은 절댓값", r77(M77O, pr=-.495, data=3, two=(7, 0, 0, 0, 0)) + bent, byPr(times=4), ("네 배", "카드의 PR")),
             ("77_O — 이축 곡선과 함께 맞추면 LCID1 은 단축이다(DATA 는 쓰이지 않는다)", r77(M77O, pr=-.495, data=2, two=(0, 9, 0, 1.0)) + bent, byPr(), ("단축 시험 곡선 9", "세 배")),
             ("77_H — 평면 곡선과 함께 맞춰도 같다", r77(M77H, pr=-.495, data=3, two=(0, 0, 9, 0, .5)) + bent, byPr(), ("단축 시험 곡선 9", "세 배")),
             ("77_H — D1 이 있으면 PR 대신 부피 탄성 계수 2/D1", r77(M77H, pr=-.4, two=(0, 0, 0, 0, 0, .1)) + bent, byD1(.1), ("2/D1", "20 ", "처음 기울기 5.5")),
             ("77_O — D1 이 있으면 PR 은 쓰지 않아 0.5 밖이어도 된다", r77(M77O, pr=-1.0, two=(0, 0, 0, 0, 0, .1)) + bent, byD1(.1), ("2/D1",))]
    for name, cards, (e, nu, ro), words in cases:
        rc, text, rep = run(binary, wd, "ansys", deck(one, cards))
        kw = [x["keyword"] for x in rep["cards"] if x["keyword"].startswith("*MAT_")][0]
        b, w = Cdb(text) if text else None, why(rep, kw)
        check("J-1 ★%s" % name, rc == 3 and b and close(b.mp["EX", 1], e) and close(b.mp.get(("PRXY", 1), -9), nu) and close(b.mp["DENS", 1], ro) and not b.tb and card(rep, kw)["class"] == "dropped", (rc, rep["error"], b and b.mp, e, nu))
        check("J-2 ★%s — 셈한 값과 까닭, 재질을 직접 넣어야 한다는 말" % name, all(x in w for x in words + ("대신 탄성 재질(", "E %.6g " % e, "푸아송비 %.6g)" % nu, "큰 변형", "ANSYS 에서 직접")), w)
    for name, cards in (("27", r27()), ("181", r181())):
        rc, text, rep = run(binary, wd, "ansys", deck(one, cards + bent))
        c = [x for x in rep["cards"] if x["keyword"] == "*DEFINE_CURVE"][0]
        check("J-3 ★%s — 그 곡선은 탄성을 셈하는 데만 썼다고 말한다" % name, c["class"] == "dropped" and "셈하는 데만" in " ".join(c["why"]) and "쓰지 않는 곡선" not in " ".join(c["why"]), c)
    check("J-4 보고의 재질 줄은 substitute_elastic 이고 파트는 재질을 갖는다", rep["target_detail"]["materials"][0]["as"] == "substitute_elastic" and rep["target_detail"]["parts_without_material"] == [] and card(rep, "*PART")["class"] == "exact", rep["target_detail"]["materials"])
    for name, cards, word in (("181 — 곡선이 덱에 없다", r181(lc=77), "곡선"), ("181 — 처음 기울기가 0", r181(sp=(1.0, 1.0, 1.0)) + curve(9, [(0, 0), (.1, 0), (.6, 2.3)]), "기울기"), ("181 — 고무인데 KM 이 0", r181(km=0) + bent, "KM"),
                              ("181 — 시편 길이가 변수", r181(sp=("&sgl", 1.0, 1.0)) + bent, "변수"), ("181 — 밀도가 없다", r181(ro=0) + bent, "밀도"), ("57 — 곡선도 E 도 없다", f57(e=0, lc=77), "E"), ("57 — 밀도가 없다", f57(ro=0) + push, "밀도"),
                              ("27 — 곡선이 덱에 없다", r27(lc=77), "곡선"), ("27 — 처음 기울기가 0", r27(sp=(1.0, 1.0, 1.0)) + curve(9, [(0, 0), (.1, 0), (.6, 2.3)]), "기울기"), ("27 — 밀도가 없다", r27(ro=0) + bent, "밀도(RO)"),
                              ("27 — PR 0.5(비압축)", r27(pr=.5) + bent, "PR 0.5"), ("27 — PR 이 없다", r27(pr="") + bent, "PR"), ("27 — PR 이 변수", r27(pr=away) + bent, "변수"), ("27 — 시편 폭이 변수", r27(sp=(1.0, away, 1.0)) + bent, "변수"),
                              ("77_H — 곡선 번호가 없다", r77(M77H, lc="") + bent, "LCID1"), ("77_H — 곡선 번호 칸이 정수가 아니다", r77(M77H, lc=8.6457) + bent, "8.6457"), ("77_H — 이축 자료는 이 카드에 없다", r77(M77H, data=2) + bent, "DATA 2"),
                              ("77_O — 모르는 시험 종류", r77(M77O, data=4) + bent, "DATA 4"), ("77_O — 시험 종류가 변수", r77(M77O, data=away) + bent, "변수"),
                              ("77_O — 이축 곡선은 있는데 비중이 0 이라 어느 말이 맞는지 모른다", r77(M77O, pr=-.495, data=2, two=(0, 9)) + bent, "DATA 2"), ("77_O — D1 이 변수", r77(M77O, pr=-.495, two=(0, 0, 0, 0, 0, away)) + bent, "변수")):
        rc, text, rep = run(binary, wd, "ansys", deck(one, cards))
        check("J-5 ★%s: 셈할 수 없어 파일을 쓰지 않고 까닭을 말한다" % name, rc == 1 and not text and " 1 — " in (rep["error"] or "") and word in rep["error"].split(" 1 — ", 1)[-1], (rc, rep["error"]))
    for name, kw, cards in (("27", M27, c10(1, 1e-9, .495, .75, .25) + "\n" + c10(1.0, 1.0, 1.0) + "\n"), ("77_H", M77H, c10(1, 1e-9, .495) + "\n" + c10(.75, .25) + "\n"),
                            ("77_O", M77O, c10(1, 1e-9, .495) + "\n" + c10(2.0) + "\n" + c10(2.0) + "\n")):
        rc, text, rep = run(binary, wd, "ansys", deck(one, SOLID + kw + cards + bent))
        b = Cdb(text) if text else None
        check("J-6 상수를 적은 %s 는 제 카드(TB,HYPER)로 옮긴다 — 탄성으로 바꾸지 않는다" % name, rc == 3 and b and ("HYPER", 1) in b.tb and ("EX", 1) not in b.mp and card(rep, kw[:-1])["class"] != "dropped" and
              rep["target_detail"]["materials"][0]["as"] != "substitute_elastic", (rc, rep["error"], b and (b.tb, b.mp)))
        rc, text, rep = run(binary, wd, "ansys", deck(one, SOLID + kw + cards.replace("0.495", "&pr  ") + bent))
        check("J-7 상수를 적은 %s 를 읽지 못하면 전처럼 파일을 쓰지 않는다" % name, rc == 1 and not text and "나란히" in rep["error"], (rc, rep["error"]))
    for target in ("abaqus", "ansys"):
        rc, text, rep = run(binary, wd, target, deck(one, SOLID + M77H + c10(1, 1e-9, .495) + "\n" + c10(9, 9, 0, 0, 0, 0, 1.0) + "\n" + bent))
        check("J-8 ★THERML 이 있는 77_H 는 상수 칸이 곡선 번호다 — 번호를 상수로 적지 않는다(%s)" % target, rc == 1 and not text and "THERML" in why(rep, M77H[:-1]), (rc, why(rep, M77H[:-1]), text and [l for l in text.split("\n") if "HYPER" in l]))


def section_i(binary, wd):
    print("[I 대상이 받지 않는 꼴 — 내려가는 곡선 · 이동 경화와 속도 · 이산 · 안전띠]")
    m = lambda i, *x: c10(i, "7.85E-9", 210000.0, 0.3, *x) + "\n"
    tail = [(0, 200.0), (.05, 250.0), (.3, 160.0), (.6, 160.0)]                  # 내려갔다가 평평하다 — 끝 늘림이 0 으로 가지 않는다
    dip = [(0, 200.0), (.05, 230.0), (.1, 220.0), (.3, 300.0)]                    # 가운데만 내려간다
    cards = SOLID + "".join(MAT24 + m(i) + c10("", "", 6 + i) + "\n\n\n" for i in (1, 2, 3)) + curve(7, tail) + curve(8, dip) + curve(9, YC)
    rc, text, rep = run(binary, wd, "ansys", deck([("SOLID", 1, i) for i in (1, 2, 3)], cards))
    L, b = text.split("\n"), Cdb(text)
    at = {i: next(k for k, l in enumerate(L) if l.startswith("TB,PLASTIC,%d," % i)) for i in (1, 2, 3)}
    # CR TBEO — 「TBEO,NEGSLOPE,1 … multilinear isotropic or kinematic hardening」 은 TB 바로 뒤, TBPT 앞이다
    check("I-1 ★.cdb — 내려가는 구간이 있는 곡선(끝 · 가운데)에만 TBEO,NEGSLOPE,1 을 TB 와 TBPT 사이에 적고 말한다", [L[at[i] + 1] == "TBEO,NEGSLOPE,1" for i in (1, 2, 3)] == [True, True, False] and
          text.count("NEGSLOPE") == 2 and all(close(interp(b.tb["PLASTIC", i]["pt"], x), dyna(c, x)) for i, c in ((1, tail), (2, dip), (3, YC)) for x in AT) and
          ["내려가는" in why(rep, MAT24[:-1], q) for q in range(3)] == [True, True, False], ([L[at[i] + 1] for i in (1, 2, 3)], [why(rep, MAT24[:-1], q) for q in range(3)]))
    ep = E * 2000 / (E - 2000)
    rate = SOLID + "".join("*MAT_PLASTIC_KINEMATIC\n" + m(i, 200.0, 2000.0, beta) + c10(*cp) + "\n" for i, beta, cp in ((1, 0.0, (40.0, 5.0)), (2, 0.0, ()), (3, 0.25, (40.0, 5.0))))
    parts = [("SOLID", 1, i) for i in (1, 2, 3)]
    rc, text, rep = run(binary, wd, "ansys", deck(parts, rate))
    b = Cdb(text)
    ch, mi = b.tb.get(("CHABOCHE", 1), {"data": [0, 0, 0]})["data"], b.tb["PLASTIC", 1]
    # MR 8.1 의 조합표에 이동 경화(KINH)와 RATE 는 없고, CHABOCHE + 등방 + RATE 는 있다(8.2.3 의 보기)
    check("I-2 ★.cdb — BETA 0 에 C · P: CHABOCHE(이동 몫 전부) + 평평한 MISO + PERZYNA 로 내고 근사라 말한다", same(ch, [200, ep, 0]) and mi["opt"][2] == "MISO" and
          all(y == 200 for _, y in mi["pt"]) and same(b.tb["RATE", 1]["data"], [.2, 40.0]) and "CHABOCHE" in why(rep, "*MAT_PLASTIC_KINEMATIC") and
          b.tb["PLASTIC", 2]["opt"][2] == "KINH" and ("CHABOCHE", 2) not in b.tb, (ch, mi, why(rep, "*MAT_PLASTIC_KINEMATIC")))
    a = Inp(run(binary, wd, "abaqus", deck(parts, rate))[1])
    par, row = a.get(1, "PLASTIC")[0]
    cyc = [y for y, _ in a.get(1, "CYCLIC HARDENING")[0][1]] if a.get(1, "CYCLIC HARDENING") else []
    # KW *RATE DEPENDENT 45826 — 「only as a suboption of … HARDENING=ISOTROPIC; COMBINED; JOHNSON COOK …」. KINEMATIC 은 없다
    check("I-3 ★.inp — BETA 0 에 C · P: *RATE DEPENDENT 를 받지 않는 KINEMATIC 대신 COMBINED(크기 몫 0)로", par.get("HARDENING") == "COMBINED" and same(row[0], [200, ep, 0]) and cyc and set(cyc) == {200.0} and
          a.get(1, "RATE DEPENDENT")[0][1] == [[40.0, 5.0]] and a.get(2, "PLASTIC")[0][0].get("HARDENING") == "KINEMATIC", (par, row, cyc))
    # 요소를 옮기지 않는 족(이산 · 안전띠)만 쓰는 재질 — 탄성으로 대신할 값이 없어도 멈출 까닭이 없다
    soft = SOLID + "*MAT_ELASTIC\n" + m(1) + "*MAT_SPRING_ELASTIC\n" + c10(2, 5.0) + "\n*SECTION_DISCRETE\n" + c10(2) + "\n" + c10(0) + "\n*MAT_SEATBELT\n" + c10(3, 1e-6, 7, 7, 1.0) + "\n*SECTION_SEATBELT\n" + c10(3) + "\n" + curve(7, [(0, 0), (1, 1)])
    parts = [("SOLID", 1, 1), ("DISCRETE", 2, 2), ("SEATBELT", 3, 3)]
    load = "*LOAD_BODY_Z\n" + c10(5, 9810.0) + "\n" + curve(5, [(0, 1), (1, 1)]) + "*LOAD_BODY_PARTS\n" + c10(6) + "\n*SET_PART_LIST\n" + c10(6) + "\n" + c10(1, 2, 3) + "\n"
    for t in ("abaqus", "ansys"):
        rc, text, rep = run(binary, wd, t, deck(parts, soft))
        got = [card(rep, kw) for kw in ("*MAT_SPRING_ELASTIC", "*MAT_SEATBELT") if rep.get("cards")]
        check("I-4 ★%s — 이산 · 안전띠 요소만 쓰는 재질은 읽지 못해도 멈추지 않고, 그렇다고 말한다" % t, rc == 3 and text and len(got) == 2 and all(c["class"] == "dropped" and "이산 · 안전띠" in " ".join(c["why"]) for c in got) and
              card(rep, "*MAT_ELASTIC")["class"] == "exact", (rc, rep.get("error"), got))
        rc, text, rep = run(binary, wd, t, deck(parts, soft + load))
        if t == "abaqus":
            L = text.split("\n")
            who = L[L.index(next(l for l in L if l.startswith("*ELSET, ELSET=GRAV"))) + 1:] if "GRAV1" in text else []
            sets = set(re.findall(r"ELSET=(\w+)", text))
            ok = bool(who) and all(n.strip() in sets for n in who[:next((k for k, l in enumerate(who) if l.startswith("*")), 0)])
        else:
            side = os.path.join(wd, "o_loads.inp")
            cdb, ok = Cdb(text), False
            num = [int(x) for l in text.split("\n")[text.split("\n").index(next((l for l in text.split("\n") if l.startswith("CMBLOCK,BODY_PARTS")), "")) + 2:][:1] for x in l.split()] if "CMBLOCK,BODY_PARTS" in text else []
            ok = bool(num) and set(num) <= set(cdb.elem)
        check("I-5 ★%s — *LOAD_BODY_PARTS 의 세트에 이산 · 안전띠 파트가 있어도 없는 요소 · 세트를 가리키지 않는다" % t, ok, rep.get("error"))
    # 보는 요소를 낸다 — 재질을 읽지 못하면 그대로 멈춘다
    rc, text, rep = run(binary, wd, "ansys", deck([("SOLID", 1, 1), ("BEAM", 2, 2)], SOLID + "*SECTION_BEAM\n" + c10(2, 6) + "\n\n*MAT_ELASTIC\n" + m(1) + "*MAT_LINEAR_ELASTIC_DISCRETE_BEAM\n" + c10(2, 1e-9, 5.0, 5.0, 5.0) + "\n\n"))
    check("I-6 .cdb — 요소를 내는 보 파트의 읽지 못한 재질은 그대로 rc 1", rc == 1 and not text, (rc, rep.get("error")))
    # 한 키워드 아래 쌓인 재질 — 둘째를 읽지 않으니 세 대상이 같은 말을 한다
    said = {t: card(run(binary, wd, t, deck([("SOLID", 1, 1), ("SOLID", 1, 2)], SOLID + "*MAT_ELASTIC\n" + c10(1, "7.85E-9", 210000.0, .3) + "\n" + c10(2, "2.7E-9", 70000.0, .33) + "\n"))[2], "*MAT_ELASTIC") for t in ("abaqus", "ansys", "openradioss")}
    check("I-7 쌓인 재질 카드 — 세 대상이 모두 못 옮김이고 같은 말이다", all(c["class"] == "dropped" and "쌓인" in " ".join(c["why"]) and "MID 2" in " ".join(c["why"]) for c in said.values()) and len({tuple(c["why"]) for c in said.values()}) == 1, said)


def section_f(binary, wd):
    print("[F 곡선 · 상태식 · 파트의 대장]")
    ela = "*MAT_ELASTIC\n" + c10(1, "7.85E-9", 210000.0, .3) + "\n"
    crack = lambda c1: "*MAT_ORIENTED_CRACK\n" + c10(2, 2.5e-9, 70000.0, .22, "", "", 50.0) + "\n\n*EOS_LINEAR_POLYNOMIAL\n" + c10(5, 0.0, c1) + "\n" + c10(0.0, 1.0) + "\n"
    K = 70000 / 3 / (1 - .44)
    for t in ("abaqus", "ansys"):
        rc, text, rep = run(binary, wd, t, deck([("SOLID", 1, 1, 6), ("SOLID", 1, 2, 5)], SOLID + ela + crack("%.6g" % K) + "*EOS_LINEAR_POLYNOMIAL\n" + c10(6, 0.0, 1.0) + "\n\n" + curve(9, [(0, 0), (1, 1)])))
        check("F-1 ★%s — 상태식: C1 이 E · 푸아송비의 부피 탄성과 같으면 그대로 · 상태식을 쓰지 않는 재질의 것은 뜻 없음" % t, [card(rep, "*EOS_", q)["class"] for q in (0, 1)] == ["exact", "ignored"],
              [c for c in rep["cards"] if c["keyword"][:4] == "*EOS"])
        check("F-2 ★%s — 옮긴 재질이 쓰지 않는 곡선은 못 옮김이다" % t, card(rep, "*DEFINE_CURVE")["class"] == "dropped" and "쓰지 않는 곡선" in why(rep, "*DEFINE_CURVE"))
        rc, text, rep = run(binary, wd, t, deck([("SOLID", 1, 2, 5)], SOLID + crack("9.0E4")))
        check("F-3 ★%s — C1 이 다르면 못 옮김으로 말한다" % t, card(rep, "*EOS_")["class"] == "dropped" and "다르다" in why(rep, "*EOS_"), why(rep, "*EOS_"))
        rc, text, rep = run(binary, wd, t, deck([("SOLID", 1, 1, "", "", 3, 1, 7), ("SOLID", 9, 1)], SOLID + ela))
        check("F-4 %s — 파트의 중력 곡선 · 적응 · 열 재질 · 덱에 없는 섹션을 말한다" % t, all(w in why(rep, "*PART") for w in ("GRAV", "ADPOPT", "TMID")) and "SECID 9" in why(rep, "*PART", 1), why(rep, "*PART"))
        for bad, word in ((curve(7, YC, dattyp=6), "DATTYP 6"), (curve(7, YC, sidr=1), "SIDR"), (curve(7, [(0, 200), (.2, 300), (.1, 400)]), "줄어드는"), ("*DEFINE_CURVE\n" + c10(7) + "\n%20s%20s\n" % ("&a", 200.0), "변수")):
            rc, text, rep = run(binary, wd, t, deck([("SOLID", 1, 1)], SOLID + MAT24 + c10(1, "7.8E-9", 210000.0, .3) + "\n" + c10("", "", 7) + "\n\n\n" + bad))
            check("F-5 %s — 쓸 수 없는 곡선(%s)은 재질을 탄성으로 대신하고 까닭을 말한다" % (t, word), rc == 3 and word in why(rep, MAT24[:-1]) and "대신 탄성" in why(rep, MAT24[:-1]), why(rep, MAT24[:-1]))
        rc, text, rep = run(binary, wd, t, deck([("SOLID", 1, 1)], SOLID + MAT24 + c10(1, "7.8E-9", 210000.0, .3) + "\n" + c10("", "", 7) + "\n\n\n" + curve(7, [(0, 200), (.1, 300), (.1, 350), (.2, 400)], lcint=200)))
        check("F-6 %s — 계단 곡선은 점을 밀었다고 · LCINT 는 옮기지 않았다고 그 곡선이 말한다" % t, card(rep, "*DEFINE_CURVE")["class"] == "approx" and all(w in why(rep, "*DEFINE_CURVE") for w in ("밀었다", "LCINT 200")), why(rep, "*DEFINE_CURVE"))
        s = rep["summary"]
        check("F-7 %s — 못 옮김 · 근사마다 까닭이 있고 분류의 합이 카드 수다" % t, all(c["why"] for c in rep["cards"] if c["class"] in ("dropped", "approx")) and s["blocks"] == len(rep["cards"]) == sum(s[k] for k in ("exact", "approx", "dropped", "ignored")))


# 말없이 지나도 되는 칸 — 까닭이 있는 것만. "카드 줄.칸" 이고, 여기 없는 칸이 산출도 대장도 바꾸지 않으면 그 칸을 말없이 버린 것이다
BLANK, NOUSE = "설명서에 빈 칸이다", "함께 있어야 뜻이 있는 칸(곡선 번호 · 속도 상수 · VISCO)이 비어 있다"
SAID = "거동째 옮기지 않았다고 이미 말한 카드다"
CELLS = {
    "*MAT_ELASTIC": ([[1, 7.85e-9, 210000., .3]], {"1.7": "유체 옵션(_FLUID)의 칸", "1.8": BLANK}, {}),
    "*MAT_RIGID": ([[1, 7.85e-9, 210000., .3], [1, 1, 1], []], dict({"2.%d" % c: "CMO 1 에서는 지정 점을 쓰지 않는다" for c in range(4, 8)}, **{"2.8": BLANK, "3.7": BLANK, "3.8": BLANK}), {}),
    "*MAT_PIECEWISE_LINEAR_PLASTICITY": ([[1, 7.85e-9, 210000., .3, 200., 1000.], [], [], []],
                                         dict({"2.5": NOUSE, "2.6": BLANK, "2.7": BLANK, "2.8": BLANK, "3.1": "EPS 가 하나뿐이면 표가 아니다"}, **{"4.%d" % c: "EPS 가 없는 ES" for c in range(1, 9)}), {}),
    "*MAT_PLASTIC_KINEMATIC": ([[1, 7.85e-9, 210000., .3, 200., 1000., .5], []], dict({"1.8": BLANK, "2.4": NOUSE}, **{"2.%d" % c: BLANK for c in range(5, 9)}), {}),
    "*MAT_MOONEY-RIVLIN_RUBBER": ([[1, 1e-9, .495, .75, .25], []], dict({"1.7": BLANK, "1.8": BLANK, "2.1": NOUSE, "2.2": NOUSE, "2.3": NOUSE}, **{"2.%d" % c: BLANK for c in range(5, 9)}), {}),
    "*MAT_HYPERELASTIC_RUBBER": ([[1, 1e-9, .495, 0], [.5, .1], [.3, 100.]], {"1.5": "이완 곡선에서 맞출 때의 항 수", "2.8": BLANK, "3.4": NOUSE, "3.6": BLANK, "3.7": BLANK, "3.8": BLANK}, {}),
    "*MAT_OGDEN_RUBBER": ([[1, 1e-9, .495, 0], [.62], [1.3], [.3, 100.]],
                          dict({"1.5": "이완 곡선에서 맞출 때의 항 수"}, **{"%d.%d" % (r, c): "짝(μ · α)이 비어 0 인 항" for r in (2, 3) for c in range(2, 9)}, **{"4.%d" % c: BLANK for c in range(4, 9)}), {}),
    "*MAT_SIMPLIFIED_RUBBER/FOAM": ([[1, 1e-9, 2000.], [1., 1., 1., 9], ["", "", "", "", 1.], [.3, 100.]],
                                    dict({"2.5": "표일 때의 칸", "2.6": "표일 때의 칸", "2.7": "표일 때의 칸", "3.3": NOUSE, "3.4": NOUSE, "3.6": "이력 변수를 내는 스위치", "3.7": BLANK, "3.8": BLANK}, **{"4.%d" % c: BLANK for c in range(3, 9)}), None),
    "*MAT_LOW_DENSITY_FOAM": ([[1, 6e-11, 10., 9], []], {"1.7": "이력 제하(HU)가 없다", "2.1": "이력 제하(HU)가 없다", "2.2": "인장 한계(TC)가 없다", "2.5": "속도 효과(ED)가 없다", "2.8": BLANK}, None),
    "*MAT_VISCOELASTIC": ([[1, 1e-9, 2000., 470., 200., 500.]], {"1.7": BLANK, "1.8": BLANK}, {}),
    "*MAT_GENERAL_VISCOELASTIC": ([[1, 1e-9, 2000.], [], [200.], [270., 500.]],
                                  dict({"1.6": "이동 상수 A · B 가 없다"}, **{"2.%d" % c: NOUSE for c in (2, 3, 4, 6, 7, 8)}, **{"%d.%d" % (r, c): BLANK for r in (3, 4) for c in range(4, 9)}), {}),
    "*MAT_ORIENTED_CRACK": ([[1, 2.5e-9, 70000., .22, "", "", 50.], []], {"2.%d" % c: BLANK for c in range(3, 9)}, dict({"1.%d" % c: SAID for c in (5, 6, 8)}, **{"2.1": SAID, "2.2": SAID})),
}
OUTPUT, SETYP = "출력을 고르는 칸", "2 차원 요소의 칸"
CELLS_SECTION = {
    "*SECTION_SOLID": ("SOLID", [[1, 2]], {"1.3": "AET 는 ELFORM 7 · 11 · 12 에서만 뜻이 있다(Vol_I 227920)"}, {}),
    "*SECTION_SHELL": ("SHELL", [[1, 2], [.5, .5, .5, .5]], {"1.5": OUTPUT, "1.8": SETYP}, {}),
    "*SECTION_TSHELL": ("TSHELL", [[1, 1]], {"1.5": OUTPUT}, {}),
    "*PART": ("SOLID", [[1, 1, 1]], {"1.4": "부른 상태식 카드가 덱에 없다", "1.5": "완전 적분 요소라 모래시계 카드가 뜻이 없다"}, {}),
    "*PART_COMPOSITE": ("SHELL", [[1, 2], [1, .2, 0., "", 1, .3, 90.]], {}, {}),
    "*HOURGLASS": ("SOLID", [[5, 5, .05]], {"1.4": "옛 칸(IBQ)"}, {"1.7": "계수의 뜻이 다르다고 이미 말했다", "1.8": "계수의 뜻이 다르다고 이미 말했다"}),
}


def section_g(binary, wd):
    print("[G 칸 쓸기]")
    curves = curve(7, YC) + curve(8, [(0, 1), (100, 1.5)]) + curve(9, [(-.4, -4), (-.1, -.65), (0, 0), (.1, .55), (.6, 2.3), (1.5, 5)])
    part, solid, ela = ("*PART", [[1, 1, 1]]), ("*SECTION_SOLID", [[1, 2]]), ("*MAT_ELASTIC", CELLS["*MAT_ELASTIC"][0])

    def snap(target, elem, cards):
        body = "".join(kw + "\n" + ("p\n" if kw.startswith("*PART") else "") + "".join(c10(*r) + "\n" for r in rows) for kw, rows in cards)
        rc, text, rep = run(binary, wd, target, deck([(elem, None)], body + curves))
        return rc, "\n".join(l for l in text.split("\n") if l[:2] != "**" and l[:1] != "!"), [(c["keyword"], c["class"], c["why"]) for c in rep["cards"]], rep.get("error")
    n = 0
    jobs = [(kw, "SOLID", rows, both, ansys, lambda r, kw=kw: [part, solid, (kw, r)]) for kw, (rows, both, ansys) in CELLS.items()]
    for kw, (elem, rows, both, extra) in CELLS_SECTION.items():
        jobs.append((kw, elem, rows, dict(both, **extra), {}, {
            "*PART": lambda r: [("*PART", r), solid, ela], "*PART_COMPOSITE": lambda r: [("*PART_COMPOSITE", r), ela],
            "*HOURGLASS": lambda r: [("*PART", [[1, 1, 1, 0, 5]]), ("*SECTION_SOLID", [[1, 1]]), ela, ("*HOURGLASS", r)]}.get(kw, lambda r, kw=kw: [part, (kw, r), ela])))
    for kw, elem, rows, both, ansys, make in jobs:
        for t in ("abaqus", "ansys"):
            if t == "ansys" and ansys is None:
                continue
            base, silent = snap(t, elem, make(rows)), []
            zero = snap(t, elem, make([[0.0 if x == "" else x for x in list(r) + [""] * (8 - len(r))] for r in rows]))
            check("G ★%s — %s: 빈 칸에 0.0 을 적은 덱은 빈 칸과 같다(0 은 기본값이다)" % (t, kw), zero == base, [(x, y) for x, y in zip(zero, base) if x != y])
            for r in range(len(rows)):
                for c in range(8):
                    if r == c == 0:
                        continue
                    old = rows[r][c] if c < len(rows[r]) else ""
                    same_all = True
                    for v in ((1, 7, -1., .4) if old == "" else (old * 1.1 if isinstance(old, float) and old else old + 1,)):
                        new = [list(x) + [""] * (8 - len(x)) for x in rows]
                        new[r][c] = v
                        n += 1
                        if snap(t, elem, make(new)) != base:
                            same_all = False
                            break
                    if same_all:
                        silent.append("%d.%d" % (r + 1, c + 1))
            allow = dict(both, **(ansys if t == "ansys" else {}))
            check("G ★%s — %s: 말없이 지나는 칸은 까닭이 적힌 것뿐이다" % (t, kw), not set(silent) - set(allow), sorted(set(silent) - set(allow)))
            check("G %s — %s: 까닭 목록에 남는 것이 없다" % (t, kw), not set(allow) - set(silent), sorted(set(allow) - set(silent)))
    print("  (칸 쓸기 %d 번)" % n)


def main():
    if len(sys.argv) != 2:
        print("usage: test_export_materials.py <KooRemapper 바이너리>")
        return 2
    binary = os.path.abspath(sys.argv[1])
    wd = tempfile.mkdtemp(prefix="expmat_")
    try:
        for f in (section_a, section_b, section_c, section_d, section_e, section_f, section_h, section_i, section_j, section_g):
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
