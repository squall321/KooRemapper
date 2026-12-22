#!/usr/bin/env python3
# export_solver 의 확인용 예제(examples/export_solver) — 확인표의 기대값(덱에서 손셈한 값)을 낸 .inp · .cdb 를 되읽어 줄마다 견준다
"""사람이 ANSYS · Abaqus 로 열어 보며 채우는 확인표(README.md)의 기대값이 틀리면 멀쩡한 산출을 고치게 된다.

그래서 표의 「가」 절 줄마다 낸 두 파일을 쓰는 쪽과 따로 짠 리더(test_export_solver · _materials · _loads)로 되읽어 같은 값이 나오는지 본다. 표에 있는데 여기서 재지 않는
줄, 여기서 재는데 표에 없는 줄이 있어도 실패다. 「나」 절(풀이가 있어야 나오는 값)은 CalculiX 로 잰 것이라 줄이 있는지만 본다.

usage: test_export_examples.py <KooRemapper 바이너리>
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_export_loads as L          # noqa: E402
import test_export_materials as M      # noqa: E402
import test_export_solver as X         # noqa: E402

KIT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "examples", "export_solver")
DECKS = {"1": "01_elements", "2": "02_materials", "3": "03_contact_tie", "4": "04_rigid_drop", "5": "05_time_loads", "6": "06_second_order"}
LOADED = {"3", "4", "5", "6"}          # ANSYS 하중 파일이 서는 덱
SOLVED = {"5-21", "5-22", "5-23", "5-24", "6-21", "6-22", "3-21", "3-22"}
RHO = {"1": {p: 7.85e-9 for p in range(1, 6)}, "3": dict.fromkeys((1, 2, 3), 7.85e-9), "4": {1: 7.85e-9, 2: 1.2e-9}, "5": dict.fromkeys((1, 2, 3, 4), 7.85e-9),
       "6": dict.fromkeys((1, 2, 3), 7.85e-9), "2": dict(enumerate((2.7e-9, 7.85e-9, 7.85e-9, 1.2e-9, 1.1e-9, 7.85e-9, 8.96e-9), 1))}
X.CARDS |= {"PLASTIC", "HYPERELASTIC", "VISCOELASTIC"}
L.PLAIN |= {"PLASTIC"}
L.ELEMENT.update({"C3D20": 20, "S8R": 8})
FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail)[-600:]))
    print("  %-110s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def numbers(cell):
    return [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?(?:e-?\d+)?", cell)]


class Case:
    """낸 파일 하나 — 메시(리더 X) · 재질(M) · 하중(L)"""

    def __init__(self, binary, wd, key, target):
        name, ext = DECKS[key], {"abaqus": "inp", "ansys": "cdb"}[target]
        shutil.copy(os.path.join(KIT, name + ".k"), wd)
        with open(os.path.join(wd, "r.yaml"), "w") as f:
            f.write("model: %s.k\ntarget: %s\n" % (name, target))
        self.rc = subprocess.run([binary, "export_solver", "r.yaml"], cwd=wd, capture_output=True, timeout=600).returncode
        out, second = os.path.join(wd, "%s_%s.%s" % (name, target, ext)), os.path.join(wd, "%s_%s_loads.inp" % (name, target))
        self.rep = json.load(open(os.path.join(wd, "%s_%s_export.json" % (name, target)), encoding="utf-8"))
        self.loads = open(second, encoding="ascii").read() if os.path.exists(second) else None
        text = open(out, encoding="ascii").read()
        self.key, self.ansys, self.mesh = key, target == "ansys", (X.read_cdb if target == "ansys" else X.read_inp)(out)
        self.o = None if key in "16" else L.Ans(text, self.loads or "") if self.ansys else L.Abq(text) if key != "2" else None
        self.text = text
        self.m = (M.Cdb if self.ansys else M.Inp)(text) if key == "2" else None

    # ── 메시 ──
    def refs(self):                                                         # 우리가 지은 기준 절점은 요소에 없다
        used = {n for _s, c in self.mesh.elems.values() for n in c}
        return set(self.mesh.nodes) - used

    def nodes(self):
        return len(self.mesh.nodes) - len(self.refs())

    def count(self, *shapes):
        return sum(1 for s, _c in self.mesh.elems.values() if (s in shapes if shapes else s != "point1"))

    def thick(self):
        d = open(os.path.join(KIT, DECKS[self.key] + ".k")).read()
        t = float(re.search(r"\*SECTION_SHELL\n.*\n *([\d.]+)", d)[1])
        got = {self.mesh.thick[self.mesh.sec_of[e]] for e, (s, _c) in self.mesh.elems.items() if s in ("quad4", "tri3", "quad8")} if self.ansys else \
            {float(re.search(r"\*SHELL SECTION[^\n]*\n([\d.]+)", self.text)[1])}
        assert got == {t}, (got, t)
        return t

    def vol(self, pid):
        s = 0.0
        for e in self.mesh.parts[pid]:
            sh = self.mesh.elems[e][0]
            if sh in ("quad4", "tri3", "quad8"):
                z = X.normal(self.mesh, e)
                s += (sum(q * q for q in z) ** .5) * (.5 if sh == "tri3" else 1) * self.thick()
            else:
                s += X.volume(self.mesh, e)
        return s

    def mass(self):
        return sum(self.vol(p) * r for p, r in RHO[self.key].items()) + sum(self.mesh.mass.values())

    def fixed(self, dofs=3):
        """덱의 절점 가운데 세 방향이 모두 붙들린 것 — 기준 절점은 뺀다"""
        hold = set()
        if self.ansys:
            hold = {(int(a[1]), a[2]) for a in (l.split(",") for l in self.text.split("\n") if l.startswith("D,"))}
            return len({n for n, _d in hold if {(n, d) for d in ("UX", "UY", "UZ")} <= hold} - self.refs())
        sets, cur, out = {}, None, set()
        for l in self.text.split("\n"):
            if l.startswith("*"):
                k = l.split(",")[0]
                cur = (k, re.search(r"NSET=(\w+)", l)[1] if k == "*NSET" else None)
                if k == "*STEP":
                    break
            elif cur and cur[0] == "*NSET":
                sets.setdefault(cur[1], set()).update(y for x in l.split(",") if x.strip() for y in ([int(x)] if x.strip().isdigit() else sets[x.strip()]))
            elif l and cur and cur[0] == "*BOUNDARY":
                a = [x.strip() for x in l.split(",")]
                if int(a[1]) == 1 and int(a[2]) >= dofs:
                    out |= sets[a[0]] if a[0] in sets else {int(a[0])}
        return len(out - self.refs())

    # ── 하중 ──
    def pull(self, t):
        return sum(f(t) for (_n, d), fs in self.o.force.items() if d == 1 for f in fs)

    def push(self, t, axis):
        return sum(f(t)[axis] * self.area(ring) for ring, f in self.o.push)

    def area(self, ring):                                                   # 이 예제의 하중 면은 축에 나란한 네모다
        x = [self.mesh.nodes[n] for n in ring]
        s = sorted(max(p[k] for p in x) - min(p[k] for p in x) for k in range(3))
        assert s[0] == 0, x
        return s[1] * s[2]

    def gravity(self, t):
        part = {e: p for p, es in self.mesh.parts.items() for e in es}
        g = 0.0
        for who, f in self.o.body:
            for e in (who if isinstance(who, (set, frozenset, list, tuple)) else [who]):
                g += X.volume(self.mesh, e) * RHO[self.key][part[e]] * f(t)[0]
        return g

    def held(self, t):
        v = {f(t) for (_n, d), (k, f) in self.o.motion.items() if d == 1 and k == "D"}
        assert len(v) == 1, v
        return v.pop()


def face_push(c, t):
    """6 번 — 2차 요소의 끝 면에 걸린 압력의 합력(글에서 바로 읽는다: 면 수가 아니라 면의 넓이로)"""
    if c.ansys:
        tab = {m[1]: float(m[2]) for m in re.finditer(r"\*SET,(TAB\d+)\(1,1\),0\.,(-?[\d.]+)", c.loads)}
        val = {tab[m[2]] for m in re.finditer(r"SF,(\w+)_N,PRES,%(\w+)%", c.loads)}
        names = [m[1] for m in re.finditer(r"SF,(\w+)_N,PRES", c.loads)]
        faces = [[n for n in c.mesh.elems[e][1] if n in c.mesh.sets[k + "_N"]] for k in names for e in c.mesh.sets[k + "_E"]]
    else:
        val = {float(re.search(r"\*DSLOAD, AMPLITUDE=LC1\n\w+, P, (-?[\d.]+)", c.text)[1])}
        faces = [[c.mesh.elems[e][1][k] for k in X.SFACE[c.mesh.elems[e][0]][int(s[1]) - 1]] for e, s in c.mesh.surf["PRESS1"]]
    assert len(val) == 1, val
    area = 0.0
    for f in faces:
        x = [c.mesh.nodes[n] for n in f]
        x0 = x[0][0]
        assert all(p[0] == x0 for p in x), x
        lo = [min(p[k] for p in x) for k in (1, 2)]
        hi = [max(p[k] for p in x) for k in (1, 2)]
        corner = len(f) in (3, 6)
        area += (hi[0] - lo[0]) * (hi[1] - lo[1]) * (.5 if corner else 1)
    return -val.pop() * area * t


def material(c, mid):
    """[밀도, E, 푸아송비] 와 비선형의 수"""
    if c.ansys:
        lin = [c.m.mp.get((k, mid)) for k in ("DENS", "EX", "PRXY")]
        tb = {k: v for (k, i), v in c.m.tb.items() if i == mid}
        soft = {"PLASTIC": lambda v: v["pt"], "HYPER": lambda v: v["data"], "PRONY": lambda v: v["data"]}
        return lin, {k: soft[k](v) for k, v in tb.items()}
    lin = [c.m.get(mid, "DENSITY")[0][1][0][0]] + (c.m.get(mid, "ELASTIC")[0][1][0] if c.m.get(mid, "ELASTIC") else [None, None])
    return lin, {k: c.m.get(mid, k)[0][1] for k in ("PLASTIC", "HYPERELASTIC", "VISCOELASTIC") if c.m.get(mid, k)}


def plastic(c, soft):                                                        # [(소성 변형률, 응력)]
    return [(a, b) for a, b in soft["PLASTIC"]] if c.ansys else [(b, a) for a, b in (r[:2] for r in soft["PLASTIC"])]


def mats(c):
    """표 가-3 — 재질 번호 → 표의 수와 견줄 값들, 비선형이 덱의 뜻인가"""
    lin = {k: material(c, k) for k in range(1, 8)}
    p2, p3 = plastic(c, lin[2][1]), plastic(c, lin[3][1])
    slope = (p3[1][1] - p3[0][1]) / (p3[1][0] - p3[0][0])
    rub = next(iter(lin[4][1].values()))
    rub = rub if c.ansys else rub[0]
    pro = lin[5][1]["PRONY" if c.ansys else "VISCOELASTIC"]
    pro = pro if c.ansys else pro[0]
    return {"2-11": (lin[1][0], not lin[1][1]), "2-12": (lin[2][0], p2[:3] == [(0, 250), (.05, 350), (.2, 450)]),
            "2-13": (lin[3][0], p3[0] == (0, 300) and abs(slope / 1004.784689 - 1) < 1e-6), "2-14": (lin[4][0][:1], rub[:2] == [.3, .1]),
            "2-15": (lin[5][0], abs(pro[0] - .8) < 1e-9 and abs(pro[-1] - .01) < 1e-9), "2-16": (lin[6][0][:1], True), "2-17": (lin[7][0], not lin[7][1])}


def rigid_nodes(c):
    if c.o is not None:
        assert len(c.o.rigid) == 1, c.o.rigid
        return len(c.o.rigid[0]["nodes"])
    return c.rep["target_detail"]["loads"]["rigid_bodies"][0]["nodes"]


def mu(c):
    m = {round(v[0], 9) for v in ([x["mu"] for x in c.o.contacts] if c.ansys else c.o.mu.values()) if v[0]}
    assert len(m) == 1, m
    return m.pop()


def speed(c):
    v = {x for (_n, d), x in c.o.v0.items() if d == 3 and x}
    assert len(v) == 1, v
    return v.pop()


def all_same(l):
    assert max(l) - min(l) < 1e-9 * abs(l[0]), l
    return l[0]


ROWS = {
    "1-1": lambda c: c.nodes(), "1-2": lambda c: c.count("hex8", "wedge6", "tet4", "pyramid5"), "1-3": lambda c: c.count("quad4", "tri3"),
    "1-4": lambda c: c.vol(1), "1-5": lambda c: c.vol(2), "1-6": lambda c: c.vol(3), "1-7": lambda c: c.vol(4), "1-8": lambda c: c.vol(5), "1-9": lambda c: c.mass(),
    "1-10": lambda c: sum(c.mesh.mass.values()), "1-11": lambda c: c.fixed(),
    "2-1": lambda c: c.nodes(), "2-2": lambda c: c.count(), "2-3": lambda c: all_same([c.vol(p) for p in range(1, 8)]), "2-4": lambda c: c.mass(), "2-5": lambda c: c.fixed(), "2-6": rigid_nodes,
    "3-1": lambda c: c.nodes(), "3-2": lambda c: c.count(), "3-3": lambda c: c.vol(1), "3-4": lambda c: c.vol(2), "3-5": lambda c: c.vol(3), "3-6": lambda c: len(c.o.ties),
    "3-7": lambda c: len(c.o.ties[0]["nodes"]), "3-8": lambda c: len(c.rep["target_detail"]["loads"]["contacts"]), "3-9": mu, "3-10": lambda c: c.fixed(), "3-11": lambda c: -c.push(1., 2),
    "4-1": lambda c: c.nodes(), "4-2": lambda c: c.count(), "4-3": lambda c: c.vol(1) * RHO["4"][1], "4-4": lambda c: c.vol(2) * RHO["4"][2],
    "4-5": lambda c: len({n for (n, d), v in c.o.v0.items() if d == 3 and v}), "4-6": speed, "4-7": lambda c: .5 * c.vol(2) * RHO["4"][2] * speed(c) ** 2,
    "4-8": lambda c: len(c.rep["target_detail"]["loads"]["contacts"]), "4-9": mu, "4-10": rigid_nodes,
    "5-1": lambda c: c.nodes(), "5-2": lambda c: c.count(), "5-3": lambda c: all_same([c.vol(p) for p in range(1, 5)]), "5-4": lambda c: c.mass(), "5-5": lambda c: c.fixed(),
    "5-6": lambda c: c.pull(.5), "5-7": lambda c: c.pull(1.), "5-8": lambda c: -c.push(.5, 0), "5-9": lambda c: -c.push(1., 0), "5-10": lambda c: -c.gravity(1.),
    "5-11": lambda c: c.held(.5), "5-12": lambda c: c.held(1.),
    "6-1": lambda c: c.nodes(), "6-2": lambda c: c.count(), "6-3": lambda c: c.vol(1), "6-4": lambda c: c.vol(2), "6-5": lambda c: c.vol(3), "6-6": lambda c: c.mass(), "6-7": lambda c: c.fixed(),
    "6-8": lambda c: face_push(c, 1.),
}


def main():
    if len(sys.argv) != 2:
        print("usage: test_export_examples.py <KooRemapper 바이너리>")
        return 2
    binary = os.path.abspath(sys.argv[1])
    sheet = {}
    for l in open(os.path.join(KIT, "README.md"), encoding="utf-8"):
        c = [x.strip() for x in l.strip().strip("|").split("|")]
        if re.fullmatch(r"\d-\d+", c[0]):
            assert c[0] not in sheet, c[0]
            sheet[c[0]] = c
    mat = {"2-1%d" % k for k in range(1, 8)}
    check("확인표의 줄과 여기서 재는 줄이 같다", set(sheet) == set(ROWS) | mat | SOLVED, set(sheet) ^ (set(ROWS) | mat | SOLVED))
    check("본 값의 칸은 비어 있다", all(c[-1] == c[-2] == "" for c in sheet.values()))
    wd = tempfile.mkdtemp(prefix="exkit_")
    try:
        for key in DECKS:
            for target in ("abaqus", "ansys"):
                c = Case(binary, wd, key, target)
                dropped = [x["keyword"] for x in c.rep["cards"] if x["class"] == "dropped"]
                want = {("2", "abaqus"): ["*MAT_SIMPLIFIED_JOHNSON_COOK"], ("2", "ansys"): ["*MAT_SIMPLIFIED_JOHNSON_COOK"], ("4", "ansys"): ["*CONTROL_TERMINATION"]}
                check("%s %s — 파일을 썼고 못 옮긴 카드는 표가 말하는 것뿐" % (DECKS[key], target), c.rc in (0, 3) and dropped == want.get((key, target), []), (c.rc, dropped))
                check("%s %s — 하중 파일이 있고 없음" % (DECKS[key], target), (c.loads is not None) == (target == "ansys" and key in LOADED), c.rep["loads_file"])
                for row, fn in ROWS.items():
                    if row[0] == key:
                        want_v = numbers(sheet[row][2])[0]
                        try:
                            got = fn(c)
                        except Exception as e:  # noqa: BLE001 — 되읽지 못한 까닭을 그 줄의 실패로 적는다
                            got = "%s: %s" % (type(e).__name__, e)
                        check("%s %s — %s" % (row, target, sheet[row][1]), isinstance(got, (int, float)) and abs(got - want_v) <= 1e-3 * abs(want_v) + 1e-15, (got, want_v))
                if key == "2":
                    for row, (lin, ok) in mats(c).items():
                        want_v = numbers(sheet[row][2])
                        check("%s %s — 재질 %s" % (row, target, sheet[row][1]), len(lin) == len(want_v) and all(abs(a - b) <= 1e-3 * abs(b) for a, b in zip(lin, want_v)) and ok, (lin, want_v, ok))
    finally:
        shutil.rmtree(wd, ignore_errors=True)
    print("\n통과 %d · 실패 %d" % (len(OKS), len(FAILS)))
    for f in FAILS:
        print("  FAIL", f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
