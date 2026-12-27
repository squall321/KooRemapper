#!/usr/bin/env python3
# pressmap 이 자리에 맞춰 층을 누르고 초기응력을 적는 일을 손 계산으로 견주는 회귀 시험
"""자리에 맞춰 누르기 (2026-12-27).

왜 이 시험이 있나.

  폼 · 테이프는 눌리지 않은 두께로 그려져 단단한 부품과 겹쳐 있다. 자리마다 남은 높이가 달라 한 비율로 누를 수 없고, 누른 두께와 적은 응력이
  어긋나면 해석이 첫 걸음에 튄다. 부호를 거꾸로 적어도 덱은 멀쩡해 보인다.

무엇을 보나(값은 모두 손으로 푼 것).
  A. 손 계산 — 0.05(1.0 MPa) · 0.30(0.5) · 0.05(1.0) 를 0.30 자리에. 압축은 음수 · 절점 자리 · 번호는 그대로 · 이력과 지도
  B. 30도 기울인 같은 것 — 응력은 −p n⊗n 으로 돈다
  C. 꺾인 압축 곡선 — 손 풀이의 압력
  D. drawn: installed — 자유 메시를 다시 누르면 원래 덱(1e-9)
  E. 반지름 5 의 원통에 감긴 테이프 — 단단한 면의 메시가 서로 어긋나도 두께 오차 1 % 안
  F. 거절 — 정해진 끝 코드 · 덱을 남기지 않는다 · 까닭은 stderr 의 [ERROR]
  G. 두께가 그대로인 층(솔리드 · 셸) · 틈
  H. 일부만 덮인 테이프 · 이음(blend)
  I. 기준 형상(refgeom) — 자유 좌표 · 스위치 · 한 요소에 한 방법
  J. 설치 정보(setinstall) — zip · 폴더 · 짝 짓기 · 지문 · 높이 견주기
  K. 덱의 꼴 — 인클루드 · I10 · LONG · 쉼표 줄 · 플랫폼이 내는 YAML · 같은 입력이면 같은 바이트
  L. 쐐기 · 사면체 · 완전 적분

usage: test_pressmap.py <KooRemapper 바이너리>
"""
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

BIN = ""
FAILS = []


def check(name, ok, detail=""):
    print("  %-104s %s" % (name, "OK" if ok else "FAIL"))
    if not ok:
        FAILS.append("%s   %s" % (name, str(detail)[-1200:]))


def near(a, b, tol):
    return a is not None and abs(a - b) <= tol


def num(v, w):
    """칸 안에 가장 자세히."""
    for p in range(w, -1, -1):
        s = "%.*f" % (p, v)
        if len(s) < w:
            return s.rjust(w)
    raise ValueError(v)


class Deck:
    """손으로 짓는 덱 — 파트마다 판(육면체 격자)이나 셸 면. f 로 자리를 굽히거나 돌린다."""

    def __init__(self, f=None, iw=8, rw=16, comma=False):
        self.f = f or (lambda x, y, z: (x, y, z))
        self.iw, self.rw, self.comma = iw, rw, comma
        self.nodes, self.solid, self.shell, self.parts, self.mats, self.extra = [], [], [], [], [], []
        self.pos = {}
        self.eid = 0

    def node(self, p):
        n = len(self.nodes) + 1
        p = self.f(*p)
        self.pos[n] = p
        self.nodes.append("%d,%.13f,%.13f,%.13f" % ((n,) + tuple(p)) if self.comma else "%*d%s%s%s" % ((self.iw, n) + tuple(num(v, self.rw) for v in p)))
        return n

    def card(self, *v):
        w = 20 if self.iw == 20 else 10
        return "".join(str(x).rjust(w) for x in v)

    def part(self, pid, elform=1, mat=None, shell=None, nloc=0):
        """shell — 두께(셸 파트). mat — 재질 글(MID 는 pid 와 같다)."""
        self.parts += ["*PART", "part %d" % pid, self.card(pid, pid, pid)]
        if shell is None:
            self.parts += ["*SECTION_SOLID", self.card(pid, elform)]
        else:
            self.parts += ["*SECTION_SHELL", self.card(pid, 2, 1.0, 3, nloc), self.card(shell, shell, shell, shell)]
        self.mats += mat or ["*MAT_ELASTIC", self.card(pid, "1.0E-9", 1000.0, 0.3)]

    def grid(self, xs, ys, zs):
        return [[[self.node((x, y, z)) for z in zs] for y in ys] for x in xs]

    def plate(self, pid, xs, ys, zs, wedge=False, tet=False):
        g = self.grid(xs, ys, zs)
        i8 = lambda *v: "".join("%*d" % (self.iw, x) for x in v)
        for i in range(len(xs) - 1):
            for j in range(len(ys) - 1):
                for k in range(len(zs) - 1):
                    a = [g[i][j][k], g[i + 1][j][k], g[i + 1][j + 1][k], g[i][j + 1][k]]
                    b = [g[i][j][k + 1], g[i + 1][j][k + 1], g[i + 1][j + 1][k + 1], g[i][j + 1][k + 1]]
                    if wedge:
                        rows = [[a[0], a[1], a[2], a[2], b[0], b[1], b[2], b[2]], [a[0], a[2], a[3], a[3], b[0], b[2], b[3], b[3]]]
                    elif tet:   # 여섯 사면체로 — 모두 a0 – b2 를 나눠 쓴다
                        c = a + b
                        rows = [[c[p] for p in t] + [c[t[3]]] * 4 for t in ((0, 1, 2, 6), (0, 2, 3, 6), (0, 3, 7, 6), (0, 7, 4, 6), (0, 4, 5, 6), (0, 5, 1, 6))]
                    else:
                        rows = [a + b]
                    for r in rows:
                        self.eid += 1
                        self.solid.append(i8(self.eid, pid, *r))
        return g

    def sheet(self, pid, xs, ys, z):
        g = [[self.node((x, y, z)) for y in ys] for x in xs]
        for i in range(len(xs) - 1):
            for j in range(len(ys) - 1):
                self.eid += 1
                self.shell.append("".join("%*d" % (self.iw, v) for v in (self.eid, pid, g[i][j], g[i + 1][j], g[i + 1][j + 1], g[i][j + 1])))
        return g

    def text(self, include=None):
        head = {8: "*KEYWORD", 10: "*KEYWORD I10=Y", 20: "*KEYWORD LONG=Y"}[self.iw]
        L = [head, "*TITLE", "press"] + self.parts + self.mats + self.extra
        mesh = ["*NODE"] + self.nodes + (["*ELEMENT_SOLID"] + self.solid if self.solid else []) + (["*ELEMENT_SHELL"] + self.shell if self.shell else [])
        if include is None:
            return "\n".join(L + mesh + ["*END", "꼬리 글"]) + "\n", ""
        return "\n".join(L + ["*INCLUDE", include, "*END"]) + "\n", "\n".join(mesh) + "\n"


def line(a, b, n):
    return [a + (b - a) * i / n for i in range(n + 1)]


class Work:
    def __init__(self):
        self.dir = tempfile.mkdtemp(prefix="pressmap_")

    def __enter__(self):
        return self

    def __exit__(self, *a):
        shutil.rmtree(self.dir, ignore_errors=True)

    def path(self, n):
        return os.path.join(self.dir, n)

    def write(self, n, s):
        with open(self.path(n), "wb") as f:
            f.write(s if isinstance(s, bytes) else s.encode("utf-8"))

    def read(self, n):
        with open(self.path(n), encoding="utf-8") as f:
            return f.read()

    def json(self, n):
        return json.loads(self.read(n))

    def run(self, op, yaml, name="c.yaml"):
        self.write(name, yaml)
        r = subprocess.run([BIN, op, self.path(name)], capture_output=True, text=True, cwd=self.dir, timeout=600)
        self.out, self.err = r.stdout, r.stderr
        return r.returncode

    def clear(self):
        for f in os.listdir(self.dir):
            if f.startswith("out"):
                os.remove(self.path(f))

    def made(self):
        """덱으로 보이는 산출"""
        return sorted(f for f in os.listdir(self.dir) if f.startswith("out") and not f.endswith("_pressmap.json"))


def nodes(text, iw=8, rw=16):
    out, on = {}, False
    for l in text.splitlines():
        if l.startswith("*"):
            on = l.split()[0] == "*NODE"
            continue
        if not on or not l or l[0] == "$":
            continue
        if "," in l:
            f = l.split(",")
            out[int(f[0])] = tuple(float(v) for v in f[1:4])
        else:
            out[int(l[:iw])] = tuple(float(l[iw + rw * k:iw + rw * (k + 1)]) for k in range(3))
    return out


def stresses(text, w=10):
    """요소 → 적분점마다 여섯 성분"""
    out, on, left, eid = {}, False, 0, 0
    for l in text.splitlines():
        if l.startswith("*"):
            on = l.strip() == "*INITIAL_STRESS_SOLID"
            continue
        if not on or l.startswith("$"):
            continue
        f = [l[w * k:w * (k + 1)] for k in range(8)]
        if left == 0:
            eid, left = int(f[0]), int(f[1])
            assert eid not in out, "요소 %d 의 카드가 둘이다" % eid
            out[eid] = []
        else:
            out[eid].append(tuple(float(v) for v in f[:6]))
            left -= 1
    return out


def refs(text, iw=8, rw=16):
    out, on = {}, False
    for l in text.splitlines():
        if l.startswith("*"):
            on = l.strip() == "*INITIAL_FOAM_REFERENCE_GEOMETRY"
        elif on and l and l[0] != "$":
            out[int(l[:iw])] = tuple(float(l[iw + rw * k:iw + rw * (k + 1)]) for k in range(3))
    return out


def elems(text, pid):
    return [int(l[:8]) for l in text.split("*ELEMENT_SOLID")[1].split("*")[0].splitlines() if l and int(l[8:16]) == pid]


XS, YS = line(0, 4, 4), line(0, 2, 2)
E_TAPE, E_FOAM = 1.0, 0.5
P = 1 / 7.0        # Σ t·p/E = 0.1  →  0.05p + 0.6p + 0.05p = 0.1
LAYERS = """layers:
  - {pid: 20, law: {modulus_MPa: 1.0}, method: stress}
  - {pid: 30, law: {modulus_MPa: 0.5}, method: stress}
  - {pid: 40, law: {modulus_MPa: 1.0}, method: stress}
"""
SEAT = "seats:\n  - {name: seat1, hard: [10, 50], order: [20, 30, 40], normal: auto}\n"


def cfg(body="", drawn="free", layers=LAYERS, seats=SEAT):
    return "model: set.k\noutput: out.k\n" + ("drawn: %s\n" % drawn if drawn else "") + seats + layers + body


def stack(f=None, elform=1, top=0.30, xs=XS, ys=YS, **kw):
    """아래 판 · 테이프 0.05 · 폼 0.30 · 테이프 0.05(모두 자유 두께로 이어 그림) · 위 판(top 에서 시작해 겹친다)"""
    d = Deck(f, **kw)
    d.part(10)
    d.part(20, elform)
    d.part(30, elform)
    d.part(40, elform)
    d.part(50)
    d.g = {10: d.plate(10, xs, ys, line(-1, 0, 1)), 20: d.plate(20, xs, ys, line(0, 0.05, 1)), 30: d.plate(30, xs, ys, line(0.05, 0.35, 3)), 40: d.plate(40, xs, ys, line(0.35, 0.40, 1)),
           50: d.plate(50, xs, ys, line(top, top + 1, 1))}
    return d


def section_a():
    print("A. 손 계산")
    with Work() as w:
        d = stack()
        src = d.text()[0]
        w.write("set.k", src)
        rc = w.run("pressmap", cfg())
        check("끝 코드 0", rc == 0, w.out + w.err)
        if rc:
            return
        rep, man = w.json("out_pressmap.json"), w.json("out.prestress.json")
        s = rep["seats"][0]
        check("압력 0.142857 MPa(±0.1 %)", near(s["pressure_MPa"]["p50"], P, 1e-3 * P) and near(s["pressure_MPa"]["max"], P, 1e-3 * P), s)
        check("자리 높이 0.30 · 눌림 0.10", near(s["seat_height_mm"]["p50"], 0.30, 1e-9) and near(s["press_mm"]["p50"], 0.10, 1e-9), s)
        comp = [y["compression"] for y in rep["layers"]]
        check("압축률 14.2857 % · 28.5714 % · 14.2857 %", all(near(a, b, 1e-6) for a, b in zip(comp, (1 / 7.0, 2 / 7.0, 1 / 7.0))), comp)
        out, init = w.read("out.k"), w.read("out_prestress.k")
        z = {20: (0, 0.05 * 6 / 7), 30: (0.05 * 6 / 7, 0.05 * 6 / 7 + 0.3 * 5 / 7), 40: (0.05 * 6 / 7 + 0.3 * 5 / 7, 0.30)}
        N, bad = nodes(out), []
        for pid, (lo, hi) in z.items():
            for row in d.g[pid]:
                for col in row:
                    for k, n in enumerate(col):
                        want = (d.pos[n][0], d.pos[n][1], lo + (hi - lo) * k / (len(col) - 1))
                        if max(abs(a - b) for a, b in zip(N[n], want)) > 1e-9:
                            bad.append((pid, n, N[n], want))
        check("층의 절점 자리 — z' = z_아래 + Σt(1−ε) + s·t(1−ε)", not bad, bad[:3])
        check("단단한 파트는 그대로 · 절점 수가 같다", len(N) == len(d.pos) and all(max(abs(a - b) for a, b in zip(N[n], d.pos[n])) < 1e-12 for pid in (10, 50) for r in d.g[pid] for c in r for n in c))
        S = stresses(init)
        soft = [e for pid in (20, 30, 40) for e in elems(src, pid)]
        check("초기응력은 무른 층의 모든 요소에 한 장씩 · 적분점 1", sorted(S) == sorted(soft) and all(len(v) == 1 for v in S.values()), len(S))
        check("압축은 음수 — 법선 성분 −0.142857 · 나머지 다섯은 0", all(near(p[0][2], -P, 1e-6) and max(abs(p[0][k]) for k in (0, 1, 3, 4, 5)) < 1e-12 for p in S.values()), list(S.items())[:2])
        keep = lambda t: [l for l in t.split("*NODE")[1].split("*ELEMENT_SOLID")[1].splitlines()]
        check("요소 줄 · *END 뒤의 글은 그대로이고 끝에 *INCLUDE 하나", "*INCLUDE\nout_prestress.k\n*END\n꼬리 글\n" in out and [l for l in keep(src) if l and l[0] == " "] == [l for l in keep(out) if l and l[0] == " "], out[-300:])
        check("요소마다의 힘 = 압력 × 넓이(1.142857 N)", all(near(p["normal_force_N"], P * 8, 1e-6) and near(p["area_mm2"], 8, 1e-9) for p in man["parts"]), man["parts"])
        check("이력 — 꼴 · 상태 · 요소 수 · 확인 못 한 재질", man["schema"] == "prestress.manifest/1" and man["state"] == "pressed" and man["counts"] == {"written": len(soft), "in_deck": len(soft), "read_by_solver": None}
              and all(m["verified"] is False for m in man["materials"]) and man["judge"] is None, man["counts"])
        fields = {a["field"] for a in man["assumptions"]}
        check("직선으로 본 법칙과 확인 못 한 재질이 가정에 있다", {"materials[%d].%s" % (m, k) for m in (20, 30, 40) for k in ("law", "verified")} <= fields, fields)
        check("이력의 지문이 실제 파일과 같다", all(hashlib.sha256(open(w.path(o["name"]), "rb").read()).hexdigest() == o["sha256"] for o in man["outputs"]) and
              all(hashlib.sha256(open(w.path(o["name"]), "rb").read()).hexdigest() == o["sha256"] for o in man["inputs"]), man["outputs"])
        rows = w.read("out_pressmap.csv").splitlines()
        check("지도 CSV — 줄마다 한 행(층 셋 × 절점 15)", len(rows) == 1 + 3 * len(XS) * len(YS) and all(r.split(",")[10] == "pressed" for r in rows[1:]), rows[:2])
        check("남은 겹침이 없다", rep["residual_overlap"]["max_mm"] < 1e-9, rep["residual_overlap"])
        check("입력 덱은 그대로", w.read("set.k") == src)
        w.run("pressmap", cfg(seats="seats:\n  - {hard: [10, 50]}\n"))
        s = w.json("out_pressmap.json")["seats"][0]
        check("order 를 비우면 덱에서 정한다", s["order"] == [20, 30, 40] and s["order_from"] == "deck", s)
        w.run("pressmap", cfg(seats="seats:\n  - {hard: [50, 10]}\n"))
        s = w.json("out_pressmap.json")["seats"][0]
        check("아래와 위를 거꾸로 적으면 차례도 뒤집힌다 · 압력은 같다", s["order"] == [40, 30, 20] and near(s["pressure_MPa"]["p50"], P, 1e-6), s)
        w.run("pressmap", cfg("extra_gap_mm: 0.02\n"))
        rep = w.json("out_pressmap.json")
        p2 = 0.12 / 0.7
        top = max(nodes(w.read("out.k"))[n][2] for r in d.g[40] for c in r for n in c)
        check("extra_gap_mm 만큼 더 누르고 위쪽에 틈을 남긴다", near(rep["seats"][0]["pressure_MPa"]["p50"], p2, 1e-6) and near(top, 0.28, 1e-9), (rep["seats"][0], top))


def section_b():
    print("B. 30도 기울인 자리")
    a = math.radians(30)
    turn = lambda x, y, z: (x * math.cos(a) + z * math.sin(a) + 3, y - 1, -x * math.sin(a) + z * math.cos(a) + 2)
    with Work() as w:
        w.write("set.k", stack(turn).text()[0])
        rc = w.run("pressmap", cfg())
        check("끝 코드 0", rc == 0, w.out + w.err)
        if rc:
            return
        n = (math.sin(a), 0, math.cos(a))
        want = [-P * v for v in (n[0] * n[0], n[1] * n[1], n[2] * n[2], n[0] * n[1], n[1] * n[2], n[2] * n[0])]
        S = stresses(w.read("out_prestress.k"))
        check("응력 = −p n⊗n(여섯 성분)", len(S) == 40 and all(max(abs(x - y) for x, y in zip(v[0], want)) < 1e-6 for v in S.values()), list(S.items())[:1])
        check("압력은 기울이기 전과 같다", near(w.json("out_pressmap.json")["seats"][0]["pressure_MPa"]["max"], P, 1e-6))


def section_c():
    print("C. 꺾인 압축 곡선")
    with Work() as w:
        w.write("set.k", stack().text()[0])
        w.write("foam.csv", "compressive_strain,pressure_MPa\n0,0\n0.2,0.1\n0.6,0.5\n")
        layers = LAYERS.replace("{modulus_MPa: 0.5}", "{curve: foam.csv}")
        rc = w.run("pressmap", cfg(layers=layers))
        # 0.1p + 0.3(0.2 + (p − 0.1)) = 0.1  →  p = 0.175 · 폼 27.5 % · 테이프 17.5 %
        rep = w.json("out_pressmap.json")
        check("압력 0.175 · 폼 27.5 % · 테이프 17.5 %", rc == 0 and near(rep["seats"][0]["pressure_MPa"]["p50"], 0.175, 1e-9) and near(rep["layers"][1]["compression"], 0.275, 1e-9) and
              near(rep["layers"][0]["compression"], 0.175, 1e-9), w.err or rep["layers"])
        man = w.json("out.prestress.json")
        law = [m for m in man["materials"] if m["mid"] == 30][0]["laws"][0]
        check("이력에 곡선의 지문이 있고 직선 가정은 없다", law.get("curve_sha256") == hashlib.sha256(w.read("foam.csv").encode()).hexdigest() and "materials[30].law" not in {a["field"] for a in man["assumptions"]}, law)
        for name, body in (("머리글", "strain,pressure\n0,0\n0.5,1\n"), ("첫 줄 0,0", "compressive_strain,pressure_MPa\n0.1,0.1\n0.5,1\n"), ("늘기만", "compressive_strain,pressure_MPa\n0,0\n0.2,0.1\n0.4,0.1\n")):
            w.write("foam.csv", body)
            check("곡선 파일이 틀리면 1 — " + name, w.run("pressmap", cfg(layers=layers)) == 1 and "[ERROR]" in w.err, w.err)


def section_d():
    print("D. 이미 끼운 두께로 그린 덱")
    t = (0.05 * 6 / 7, 0.3 * 5 / 7, 0.05 * 6 / 7)
    d = Deck()
    for p in (10, 20, 30, 40, 50):
        d.part(p)
    z = [0, t[0], t[0] + t[1], sum(t)]
    d.plate(10, XS, YS, [-1, 0])
    for k, p in enumerate((20, 30, 40)):
        d.plate(p, XS, YS, line(z[k], z[k + 1], 3 if p == 30 else 1))
    d.plate(50, XS, YS, [0.3, 1.3])
    layers = LAYERS.replace("{pid: 20,", "{pid: 20, free_thickness_mm: 0.05,").replace("{pid: 30,", "{pid: 30, free_thickness_mm: 0.30,").replace("{pid: 40,", "{pid: 40, free_thickness_mm: 0.05,")
    with Work() as w:
        src = d.text()[0]
        w.write("set.k", src)
        rc = w.run("pressmap", cfg(drawn="installed", layers=layers))
        check("끝 코드 0", rc == 0, w.out + w.err)
        if rc:
            return
        rep = w.json("out_pressmap.json")
        check("압력 0.142857 · 압축률 28.5714 %", near(rep["seats"][0]["pressure_MPa"]["p50"], P, 1e-6) and near(rep["layers"][1]["compression"], 2 / 7.0, 1e-6), rep["seats"])
        check("낸 덱의 메시는 그대로 · 초기응력만 끌어온다", nodes(w.read("out.k")) == nodes(src) and "*INCLUDE\nout_prestress.k" in w.read("out.k"))
        free = w.read("out_free.k")
        F = nodes(free)
        check("자유 메시 — 같은 번호 · 초기응력을 끌어오지 않는다", sorted(F) == sorted(d.pos) and "*INCLUDE" not in free)
        w.write("set2.k", free)
        rc = w.run("pressmap", cfg().replace("set.k", "set2.k").replace("out.k", "back.k"), "c2.yaml")
        B = nodes(w.read("back.k")) if rc == 0 else {}
        gap = max(max(abs(a - b) for a, b in zip(B[n], d.pos[n])) for n in d.pos) if B else None
        check("자유 메시를 다시 누르면 원래 덱(1e-9 mm)", gap is not None and gap < 1e-9, gap or w.err)
        S1, S2 = stresses(w.read("out_prestress.k")), stresses(w.read("back_prestress.k")) if rc == 0 else {}
        check("두 길의 초기응력이 같다", len(S1) == 40 and sorted(S1) == sorted(S2) and all(max(abs(a - b) for a, b in zip(S1[e][0], S2[e][0])) < 1e-6 for e in S1))
        check("자유 두께를 안 적으면 1", w.run("pressmap", cfg(drawn="installed")) == 1 and "free_thickness_mm" in w.err, w.err)


def section_e():
    print("E. 원통에 감긴 테이프")
    R = 5.0
    roll = lambda s, y, z: ((R + z) * math.cos(s), y, (R + z) * math.sin(s))
    d = Deck(roll)
    for p in (10, 20, 30, 50):
        d.part(p)
    arc = lambda n: line(math.pi, 0, n)   # 오른손 차례가 되게 거꾸로 돈다
    d.plate(10, arc(72), line(0, 2, 2), [-1, 0])
    tape = d.plate(20, line(math.pi - 0.05, 0.05, 50), line(0.2, 1.8, 3), line(0, 0.1, 1))
    foam = d.plate(30, line(math.pi - 0.05, 0.05, 50), line(0.2, 1.8, 3), line(0.1, 0.4, 2))
    d.plate(50, arc(65), line(0, 2, 2), [0.3, 1.3])
    with Work() as w:
        w.write("set.k", d.text()[0])
        rc = w.run("pressmap", cfg(layers="layers:\n  - {pid: 20, law: {modulus_MPa: 1.0}}\n  - {pid: 30, law: {modulus_MPa: 0.5}}\n", seats="seats:\n  - {hard: [10, 50]}\n"))
        check("끝 코드 0", rc == 0, w.out + w.err)
        if rc:
            return
        N = nodes(w.read("out.k"))
        # 0.1p + 0.6p = 0.1 → p = 1/7. 두께 — 테이프 0.6/7 · 폼 1.5/7
        r = lambda n: math.hypot(N[n][0], N[n][2])
        got = {20: [r(c[-1]) - r(c[0]) for a in tape for c in a], 30: [r(c[-1]) - r(c[0]) for a in foam for c in a]}
        want = {20: 0.1 * 6 / 7, 30: 0.3 * 5 / 7}
        worst = max(abs(v / want[p] - 1) for p in got for v in got[p])
        check("두께 방향 오차 1 %% 안(가장 큰 것 %.3f %%)" % (100 * worst), worst < 0.01)
        ang = max(abs(math.atan2(N[n][2], N[n][0]) - math.atan2(d.pos[n][2], d.pos[n][0])) for a in tape + foam for c in a for n in c)
        check("절점은 반지름 방향으로만 움직인다", ang < 1e-9, ang)
        rep = w.json("out_pressmap.json")
        check("남은 겹침은 두 메시의 처짐(0.002) 안", rep["residual_overlap"]["max_mm"] < 2e-3, rep["residual_overlap"])


def refused(w, name, yaml, code, reason, report=True):
    rc = w.run("pressmap", yaml)
    ok = rc == code and "[ERROR]" in w.err and reason in w.err and not w.made()
    has = os.path.exists(w.path("out_pressmap.json"))
    if ok and report:
        rep = w.json("out_pressmap.json")
        ok = rep["ok"] is False and rep["exit_code"] == code and rep["output"] is None and any(reason == f["code"] for f in rep["refusals"])
    check("%d · %s — %s" % (code, reason, name), ok and has == report, (rc, w.err, w.made(), has))
    if has:
        os.remove(w.path("out_pressmap.json"))


def section_f():
    print("F. 거절")
    with Work() as w:
        w.write("set.k", stack(top=-0.05).text()[0])
        refused(w, "단단한 것끼리 0.05 겹침", cfg(), 4, "hard_overlap")
        w.write("set.k", stack().text()[0])
        refused(w, "압력 상한", cfg("limits: {max_pressure_MPa: 0.1}\n"), 4, "pressure_limit")
        refused(w, "눌린 두께 80 %", cfg("limits: {min_thickness_ratio: 0.8}\n"), 4, "thickness_ratio")
        refused(w, "두께 기준 없음", cfg(drawn=None), 1, "drawn", report=False)
        refused(w, "drawn 의 다른 낱말", cfg(drawn="pressed"), 1, "drawn", report=False)
        refused(w, "없는 파트", cfg(seats="seats:\n  - {hard: [10, 77]}\n"), 3, "no_part")
        refused(w, "order 가 그린 차례와 반대", cfg(seats="seats:\n  - {hard: [10, 50], order: [30, 20, 40]}\n"), 4, "order_conflict")
        refused(w, "자리 안의 층이 order 에 없다", cfg(seats="seats:\n  - {hard: [10, 50], order: [20, 30]}\n"), 4, "order_unknown")
        w.write("foam.csv", "compressive_strain,pressure_MPa\n0,0\n0.1,0.05\n")
        refused(w, "곡선의 끝을 넘음", cfg(layers=LAYERS.replace("{modulus_MPa: 0.5}", "{curve: foam.csv}")), 4, "curve_end")
        refused(w, "초기응력과 기준 형상을 함께", cfg(layers=LAYERS.replace("method: stress}\n  - {pid: 40", "method: both}\n  - {pid: 40")), 1, "method", report=False)
        refused(w, "법칙이 없는 무른 층", cfg(layers="layers:\n  - {pid: 20}\n"), 1, "law", report=False)
        refused(w, "모르는 덱", cfg().replace("set.k", "none.k"), 1, "none.k", report=False)

        d = Deck(lambda x, y, z: (-x, y, z))   # 거울상 — 절점 차례가 거꾸로다
        for q, z in ((10, [-1, 0]), (20, [0, 0.05]), (30, [0.05, 0.35]), (40, [0.35, 0.4]), (50, [0.3, 1.3])):
            d.part(q)
            d.plate(q, XS, YS, z)
        w.write("set.k", d.text()[0])
        refused(w, "뒤집힌 요소", cfg(), 4, "inverted")

        d = Deck()   # 얇은 판 양쪽의 자리 둘 — 폼 20 은 판(0.20 ~ 0.25)을 넘어 0.30 까지 그려졌다
        for q, z in ((10, [-1, 0]), (20, line(0, 0.3, 3)), (50, [0.2, 0.25]), (60, line(0.25, 0.55, 3)), (90, [0.5, 1.5])):
            d.part(q)
            d.plate(q, XS, YS, z)
        w.write("set.k", d.text()[0])
        two = "layers:\n  - {pid: 20, law: {modulus_MPa: 0.5}}\n  - {pid: 60, law: {modulus_MPa: 0.5}}\n"
        refused(w, "판을 넘어간 층이 어느 자리의 것인지 모름", cfg(layers=two, seats="seats:\n  - {hard: [10, 50]}\n  - {hard: [50, 90]}\n"), 4, "order_unknown")
        rc = w.run("pressmap", cfg(layers=two, seats="seats:\n  - {hard: [10, 50], order: [20]}\n  - {hard: [50, 90], order: [60]}\n"))
        rep = w.json("out_pressmap.json")
        # 아래 0.3 → 0.2 (p = 0.5 / 3) · 위 0.3 → 0.25 (p = 0.5 / 6)
        check("자리마다 order 를 적으면 자리 둘을 따로 푼다", rc == 0 and near(rep["seats"][0]["pressure_MPa"]["max"], 0.5 / 3, 1e-9) and near(rep["seats"][1]["pressure_MPa"]["min"], 0.5 / 6, 1e-9)
              and rep["residual_overlap"]["max_mm"] < 1e-6, (w.err, rep["seats"]))
        w.clear()

        d = stack()   # 폼 안에 완전히 묻힌 얇은 파트
        d.part(60)
        d.plate(60, XS, YS, [0.18, 0.22])
        w.write("set.k", d.text()[0])
        more = LAYERS + "  - {pid: 60, law: {modulus_MPa: 1.0}}\n"
        refused(w, "묻힌 층의 차례를 모름", cfg(layers=more, seats="seats:\n  - {hard: [10, 50]}\n"), 4, "order_unknown")
        rc = w.run("pressmap", cfg(layers=more, seats="seats:\n  - {hard: [10, 50], order: [20, 30, 60, 40]}\n"))
        # Σt/E = 0.05 + 0.6 + 0.04 + 0.05 = 0.74 · C = 0.14
        check("차례를 적어 주면 된다", rc == 0 and near(w.json("out_pressmap.json")["seats"][0]["pressure_MPa"]["p50"], 0.14 / 0.74, 1e-9), w.err)
        rc = w.run("pressmap", cfg("limits: {max_pressure_MPa: 0.1}\n", layers=more, seats="seats:\n  - {hard: [10, 50], order: [20, 30, 60, 40]}\n"))
        check("거절인데 앞 산출이 남아 있으면 이번 결과가 아니라고 말한다", rc == 4 and "이번 결과가 아니다" in w.out, w.out)
    with Work() as w:
        d = stack()
        d.part(70, shell=0.1)
        d.sheet(70, XS, YS, 0.2)
        w.write("set.k", d.text()[0])
        refused(w, "셸 무른 층", cfg(layers=LAYERS + "  - {pid: 70, law: {modulus_MPa: 1.0}}\n"), 4, "shell_soft")
    with Work() as w:
        d = stack()
        d.extra = ["*INITIAL_STRESS_SOLID", d.card(elems(d.text()[0], 30)[0], 1, 0, 0), d.card(0.0, 0.0, -0.1, 0.0, 0.0, 0.0, 0.0)]
        w.write("set.k", d.text()[0])
        refused(w, "이미 초기응력이 있는 요소", cfg(), 4, "already_prestressed")
    with Work() as w:   # 위 판이 폼의 절점을 나눠 쓴다
        d = stack()
        g = d.g[40]
        d.part(80)
        a = [g[0][0][1], g[1][0][1], g[1][1][1], g[0][1][1]]
        top = [d.node((x, y, 2.0)) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
        d.solid.append("".join("%8d" % v for v in [9001, 80] + a + top))
        w.write("set.k", d.text()[0])
        refused(w, "옮길 절점을 다른 파트가 나눠 씀", cfg(), 4, "shared_node")
    with Work() as w:
        d = stack(top=0.5)
        w.write("set.k", d.text()[0])
        refused(w, "모두 틈이면 적을 초기응력이 없다", cfg(), 3, "no_pressure")


def section_g():
    print("G. 두께가 그대로인 층 · 틈")
    layers = "layers:\n  - {pid: 20, law: {modulus_MPa: 0.5}}\n  - {pid: 40, role: thin}\n  - {pid: 30, law: {modulus_MPa: 0.5}}\n"
    for name, shell in (("솔리드", False), ("셸", True)):
        d = Deck()
        for p in (10, 20, 30, 50):
            d.part(p)
        d.part(40, shell=0.1 if shell else None)
        d.plate(10, XS, YS, [-1, 0])
        d.plate(20, XS, YS, line(0, 0.2, 2))
        thin = [[[n] for n in r] for r in d.sheet(40, XS, YS, 0.25)] if shell else d.plate(40, XS, YS, line(0.2, 0.3, 2))
        d.plate(30, XS, YS, line(0.3, 0.5, 2))
        d.plate(50, XS, YS, [0.4, 1.4])
        with Work() as w:
            w.write("set.k", d.text()[0])
            rc = w.run("pressmap", cfg(layers=layers, seats="seats:\n  - {hard: [10, 50]}\n"))
            if rc:
                check(name + " — 끝 코드 0", False, w.err)
                continue
            N, rep = nodes(w.read("out.k")), w.json("out_pressmap.json")
            # C = 0.1 = 0.4 p / 0.5 → p = 0.125 · ε = 0.25. 아래 폼 0.15
            check(name + " — 압력 0.125 · 무른 층 25 %", near(rep["seats"][0]["pressure_MPa"]["p50"], 0.125, 1e-9) and near(rep["layers"][0]["compression"], 0.25, 1e-9), rep["seats"])
            if shell:
                check(name + " — 가운데면이 0.20 으로 내려간다", all(near(N[c[0]][2], 0.20, 1e-9) for r in thin for c in r), [N[c[0]] for r in thin for c in r][:2])
            else:
                check(name + " — 두께 0.10 그대로 0.15 ~ 0.25", all(near(N[c[0]][2], 0.15, 1e-9) and near(N[c[2]][2], 0.25, 1e-9) for r in thin for c in r))
            pids = {p["pid"] for p in w.json("out.prestress.json")["parts"]}
            check(name + " — 얇은 층에는 초기응력을 적지 않고 가정에 남긴다", pids == {20, 30} and "layers[40].stress" in w.read("out.prestress.json"), pids)
    with Work() as w:   # 앞쪽 반은 눌리고 뒤쪽 반은 자리가 높다
        d = stack()
        d.solid = [l for l in d.solid if int(l[8:16]) != 50]
        d.plate(50, [0, 2], YS, [0.3, 1.3])
        d.plate(50, [2.5, 4], YS, [0.6, 1.3])
        w.write("set.k", d.text()[0])
        rc = w.run("pressmap", cfg())
        s = w.json("out_pressmap.json")["seats"][0]
        N = nodes(w.read("out.k")) if rc == 0 else {}
        check("자리가 두께보다 높은 데는 누르지 않고 틈으로 적는다", rc == 0 and s["columns"]["pressed"] == 27 and s["columns"]["gap"] == 18 and all(near(N[n][2], d.pos[n][2], 1e-12) for x in (3, 4) for c in d.g[30][x] for n in c), (rc, s, w.err))
    with Work() as w:   # 한 파트가 층의 아래와 위를 다 감싼다
        d = stack()
        d.solid = [l for l in d.solid if int(l[8:16]) != 50]
        d.plate(10, XS, YS, [0.3, 1.3])
        w.write("set.k", d.text()[0])
        one = "seats:\n  - {hard: [10, 10], order: [20, 30, 40]%s}\n"
        refused(w, "아래와 위가 같은 파트인데 normal 이 없음", cfg(seats=one % ""), 1, "normal", report=False)
        rc = w.run("pressmap", cfg(seats=one % ", normal: [0, 0, 1]"))
        rep = w.json("out_pressmap.json")
        check("아래와 위가 같은 파트 — 압력도 남은 겹침도 같은 셈", rc == 0 and near(rep["seats"][0]["pressure_MPa"]["p50"], P, 1e-9) and rep["residual_overlap"]["max_mm"] < 1e-9, (w.err, rep["residual_overlap"]))


def section_h():
    print("H. 일부만 덮인 테이프")
    xs = line(0, 8, 16)
    d = Deck()
    for p in (10, 20, 50):
        d.part(p)
    d.plate(10, [0, 8], YS, [-1, 0])
    g = d.plate(20, xs, YS, line(0, 0.4, 2))
    d.plate(50, [0, 4], YS, [0.3, 1.3])
    layers, seats = "layers:\n  - {pid: 20, law: {modulus_MPa: 1.0}}\n", "seats:\n  - {hard: [10, 50]}\n"
    with Work() as w:
        w.write("set.k", d.text()[0])
        rc = w.run("pressmap", cfg(layers=layers, seats=seats))
        N = nodes(w.read("out.k")) if rc == 0 else {}
        top = [N[r[0][2]][2] for r in g] if N else []
        check("덮인 쪽은 0.30 · 덮이지 않은 쪽은 그대로 0.40", rc == 0 and all(near(z, 0.30 if x <= 4 else 0.40, 1e-9) for x, z in zip(xs, top)), top or w.err)
        s = w.json("out_pressmap.json")["seats"][0]["columns"]
        check("안 덮인 줄의 수를 적는다", s == {"pressed": 27, "gap": 0, "uncovered": 24}, s)
        S = stresses(w.read("out_prestress.k"))
        check("안 덮인 요소에는 초기응력이 없다", len(S) == (8 + 1) * 2 * 2, len(S))
        rc = w.run("pressmap", cfg("blend_mm: 2.0\n", layers=layers, seats=seats))
        N = nodes(w.read("out.k")) if rc == 0 else {}
        top = [N[r[0][2]][2] for r in g] if N else []
        # 거리 d 에서 덮인 쪽 움직임의 1 − 3u² + 2u³ (u = d/2)
        want = [0.3 if x <= 4 else 0.4 - 0.1 * (1 - (min(x - 4, 2) / 2) ** 2 * (3 - 2 * (min(x - 4, 2) / 2))) for x in xs]
        check("blend_mm 안에서 매끄럽게 이어진다", all(near(a, b, 1e-9) for a, b in zip(top, want)), list(zip(xs, top, want)))
        w.clear()
        refused(w, "이음 없이 계단이 지면 요소가 뒤틀린다", cfg("limits: {min_jacobian: 0.99}\n", layers=layers, seats=seats), 4, "jacobian")


FOAM57 = lambda d, mid: ["*MAT_LOW_DENSITY_FOAM", d.card(mid, "1.0E-10", 1.0, 900), "$ 둘째 카드", d.card(1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0), "*DEFINE_CURVE", d.card(900), "%20.4f%20.4f" % (0, 0), "%20.4f%20.4f" % (0.9, 0.9)]


def section_i():
    print("I. 기준 형상")
    layers = LAYERS.replace("{modulus_MPa: 0.5}, method: stress", "{modulus_MPa: 0.5}, method: refgeom")

    def build(mat=None, elform=1, top=0.3):
        d = Deck()
        for p in (10, 20, 40, 50):
            d.part(p)
        d.part(30, elform, mat(d, 30) if mat else None)
        d.plate(10, XS, YS, [-1, 0])
        d.plate(20, XS, YS, [0, 0.05])
        d.g = d.plate(30, XS, YS, line(0.05, 0.35, 3))
        d.plate(40, XS, YS, [0.35, 0.40])
        d.plate(50, XS, YS, [top, top + 1])
        return d

    with Work() as w:
        w.write("set.k", build(FOAM57, top=0.5).text()[0])
        refused(w, "모두 틈이면 기준 형상도 적지 않는다", cfg(layers=layers), 3, "no_pressure")
    with Work() as w:
        d = build(FOAM57)
        w.write("set.k", d.text()[0])
        rc = w.run("pressmap", cfg(layers=layers))
        check("끝 코드 0", rc == 0, w.err)
        if rc == 0:
            init, out = w.read("out_prestress.k"), w.read("out.k")
            foam = [n for r in d.g for c in r for n in c]
            R = refs(init)
            check("기준 형상은 폼의 모든 절점 · 누르기 전 자유 좌표", sorted(R) == sorted(foam) and all(max(abs(a - b) for a, b in zip(R[n], d.pos[n])) < 1e-12 for n in foam), len(R))
            S = stresses(init)
            check("폼에는 초기응력을 적지 않는다(테이프 둘만)", sorted(S) == sorted(elems(d.text()[0], 20) + elems(d.text()[0], 40)), len(S))
            card = out.split("*MAT_LOW_DENSITY_FOAM")[1].splitlines()[3]
            check("재질의 REF(둘째 카드 일곱째 칸)를 켠다", float(card[60:70]) == 1 and float(card[:10]) == 1, card)
            parts = {p["pid"]: p for p in w.json("out.prestress.json")["parts"]}
            check("이력의 방법이 파트마다 다르다", parts[30]["method"] == "refgeom" and parts[20]["method"] == "stress" and parts[30]["elements"] == 24, parts)
    for name, mat, elform, reason in (("REF 칸을 모르는 재질", None, 1, "refgeom_material"), ("기준 형상을 받지 않는 정식", FOAM57, 3, "refgeom_elform")):
        with Work() as w:
            w.write("set.k", build(mat, elform).text()[0])
            refused(w, name, cfg(layers=layers), 4, reason)
    with Work() as w:
        d = build(FOAM57)
        d.parts = [l if l != d.card(40, 40, 40) else d.card(40, 40, 30) for l in d.parts]
        w.write("set.k", d.text()[0])
        refused(w, "한 재질을 두 방법이 함께 씀", cfg(layers=layers), 4, "shared_material")


def bundle(d, cols, pids=True, key="P", sha=None, grid=1.0):
    """설치 정보 묶음 — cols: [(x, y, [(파트, 들어감, 나옴)…])] 법선 +z"""
    rows = ["column,x,y,z,nx,ny,nz,layer,part,enter_mm,leave_mm"]
    order = []
    for k, (x, y, st) in enumerate(cols):
        for m, (p, a, b) in enumerate(st):
            if p not in order:
                order.append(p)
            rows.append("%d,%r,%r,0.0,0,0,1,%d,%s%d,%r,%r" % (k + 1, x, y, m + 1, key, p, a, b))
    csv = "\n".join(rows) + "\n"
    role = lambda p: "hard" if p in (10, 50) else "soft"
    root = {"schema": "setinstall/1", "parts": [{"key": "%s%d" % (key, p), "name": "같은 이름", "path": "/set/part_%d" % p, "role": role(p), "body": "solid", "sheet_thickness_mm": None,
                                                 "part_uid": "uid-%d" % p, "deck_pids": [p] if pids else [], "thickness_basis": None} for p in order],
            "columns": {"file": "columns.csv", "sha256": sha or hashlib.sha256(csv.encode()).hexdigest(), "grid_mm": grid, "grid_source": "person", "count": len(cols), "truncated": False, "truncated_note": None},
            "overlaps": [], "order": [], "seats": [], "unresolved": []}
    return {"setinstall.json": json.dumps(root, ensure_ascii=False, indent=1).encode(), "columns.csv": csv.encode()}


def pack(w, name, files):
    with zipfile.ZipFile(w.path(name), "w", zipfile.ZIP_DEFLATED) as z:
        for n, b in files.items():
            z.writestr(zipfile.ZipInfo(n, (1980, 1, 1, 0, 0, 0)), b, zipfile.ZIP_DEFLATED)


def section_j():
    print("J. 설치 정보")
    st = lambda top: [(10, -1.0, 0.0), (20, 0.0, 0.05), (30, 0.05, 0.35), (40, 0.35, 0.40), (50, top, top + 1)]
    cols = [(x + 0.25, y + 0.25, st(0.32)) for x in line(0, 4, 4) for y in line(0, 2, 2)]
    src = "source: setinstall\nsetinstall: cad.zip\n"
    # 자리 높이 0.32 → C = 0.08 → p = 0.08/0.7
    p = 0.08 / 0.7
    with Work() as w:
        w.write("set.k", stack().text()[0])
        pack(w, "cad.zip", bundle(None, cols))
        rc = w.run("pressmap", cfg(src, seats="seats:\n  - {hard: [10, 50]}\n"))
        check("자리를 설치 정보에서 — 높이 0.32 의 압력", rc == 0 and near(w.json("out_pressmap.json")["seats"][0]["pressure_MPa"]["p50"], p, 1e-9), w.err)
        if rc == 0:
            s, man = w.json("out_pressmap.json")["seats"][0], w.json("out.prestress.json")
            check("차례도 설치 정보에서", s["order_from"] == "setinstall" and s["order"] == [20, 30, 40], s)
            check("덱에서 잰 자리(0.30)와의 차이를 적는다", near(s["setinstall_height_difference_mm"]["max"], 0.02, 1e-9), s)
            inp = [i for i in man["inputs"] if i["role"] == "setinstall"][0]
            check("이력에 묶음의 지문 · part_uid", len(inp["json_sha256"]) == 64 and {x["part_uid"] for x in man["parts"]} == {"uid-20", "uid-30", "uid-40"}, inp)
            one = w.read("out.k"), w.read("out_prestress.k")
            os.mkdir(w.path("cad"))
            for n, b in bundle(None, cols).items():
                w.write("cad/" + n, b)
            rc = w.run("pressmap", cfg(src.replace("cad.zip", "cad"), seats="seats:\n  - {hard: [10, 50]}\n"))
            check("풀린 폴더도 같은 덱", rc == 0 and (w.read("out.k"), w.read("out_prestress.k")) == one, w.err)
        rc = w.run("pressmap", cfg("setinstall: cad.zip\n"))
        s = w.json("out_pressmap.json")["seats"][0]
        check("source: deck 이면 덱의 자리로 풀고 견주기만 한다", rc == 0 and near(s["pressure_MPa"]["p50"], P, 1e-9) and near(s["setinstall_height_difference_mm"]["p50"], 0.02, 1e-9), (w.err, s))
        # 묶음의 아래는 StepForge 가 고른 기준 면이라 사람이 적은 아래와 다를 수 있다 — 뒤집어 읽는다
        up = nodes(one[0])
        for tail in ("", ", normal: [0, 0, -1]"):
            seats = "seats:\n  - {hard: [50, 10]%s}\n" % tail
            rc = w.run("pressmap", cfg(src, seats=seats))
            s = w.json("out_pressmap.json")["seats"][0]
            N = nodes(w.read("out.k")) if rc == 0 else {}
            check("위아래를 바꿔 적어도 같은 덱(설치 정보%s)" % tail, rc == 0 and s["order"] == [40, 30, 20] and all(max(abs(a - b) for a, b in zip(N[n], up[n])) < 1e-9 for n in up), (w.err, s))
            rc = w.run("pressmap", cfg("setinstall: cad.zip\n", seats=seats))
            s = w.json("out_pressmap.json")["seats"][0]
            check("위아래를 바꿔 적어도 높이를 견준다(덱%s)" % tail, rc == 0 and (s["setinstall_height_difference_mm"] or {}).get("columns", 0) > 0 and near(s["setinstall_height_difference_mm"]["max"], 0.02, 1e-9), (w.err, s))
        w.clear()
        for name, extra in (("설치 정보", src), ("덱", "")):
            refused(w, "사람이 준 normal 과 위아래가 반대면 거절(%s)" % name, cfg(extra, seats="seats:\n  - {hard: [50, 10], normal: [0, 0, 1]}\n"), 3, "no_target")
    with Work() as w:
        w.write("set.k", stack().text()[0])
        pack(w, "cad.zip", bundle(None, cols, pids=False))
        refused(w, "deck_pids 가 비었는데 짝을 안 적음", cfg(src), 1, "part_map", report=False)
        pm = "part_map:\n" + "".join("  - {part: \"/set/part_%d\", pid: %d}\n" % (k, k) for k in (10, 20, 30, 40, 50))
        rc = w.run("pressmap", cfg(src + pm))
        check("part_map 으로 path 를 PID 에 잇는다", rc == 0 and near(w.json("out_pressmap.json")["seats"][0]["pressure_MPa"]["p50"], p, 1e-9), w.err)
        parts = w.json("out.prestress.json")["parts"] if rc == 0 else []
        check("part_map 으로 이은 파트도 설치 정보의 part_uid 를 적는다", {x["part_uid"] for x in parts} == {"uid-20", "uid-30", "uid-40"} and not any("setinstall_part_uid" in x for x in parts), parts)
        w.clear()
        # 부품 정보 쪽(flatpart → pressmap 설정)이 쓰는 꼴 그대로
        w.write("foam.csv", "compressive_strain,pressure_MPa\n0,0\n0.1,0.05\n0.6,0.30\n")
        made = ("model: set.k\ndrawn: free\nsource: setinstall\nsetinstall: cad.zip\n" + pm +
                "seats:\n  - {name: seat1, hard: [10, 50], order: [20, 30, 40], normal: auto}\n"
                "layers:\n  - {pid: 20, part_uid: \"T-1\", law: {modulus_MPa: 1.0}, method: stress}\n"
                "  - {pid: 30, part_uid: \"FOAM-1\", law: {curve: foam.csv}, method: stress}\n"
                "  - {pid: 40, part_uid: \"uid-40\", law: {modulus_MPa: 1.0}, method: stress}\n"
                "limits: {max_pressure_MPa: 5, min_thickness_ratio: 0.3, min_jacobian: 0.3}\noutput: pressed.k\n")
        rc = w.run("pressmap", made)
        check("부품 정보 쪽이 만든 설정의 꼴", rc == 0 and near(w.json("pressed_pressmap.json")["seats"][0]["pressure_MPa"]["p50"], p, 1e-9) and "모르는 키" not in w.out + w.err, w.err)
        if rc == 0:
            parts = {x["pid"]: x for x in w.json("pressed.prestress.json")["parts"]}
            check("part_uid 는 설정의 것이 먼저 — 다르면 설치 정보의 것도 적는다", [(parts[k]["part_uid"], parts[k].get("setinstall_part_uid")) for k in (20, 30, 40)]
                  == [("T-1", "uid-20"), ("FOAM-1", "uid-30"), ("uid-40", None)], parts)
            warns = [x for x in w.json("pressed_pressmap.json")["warnings"] if "부품 번호가 다르다" in x]
            check("다른 부품 번호를 알린다", len(warns) == 2 and "T-1" in warns[0] and "uid-20" in warns[0], warns)
        w.clear()
        pack(w, "cad.zip", bundle(None, cols, sha="0" * 64))
        refused(w, "columns.csv 의 지문이 다름", cfg(src), 1, "지문", report=False)
        pack(w, "cad.zip", bundle(None, cols, grid=0.1))
        refused(w, "자리가 격자의 1.5 배보다 멀면 덮이지 않은 것", cfg(src), 3, "no_target")


def section_k():
    print("K. 덱의 꼴")
    ref = None
    with Work() as w:
        w.write("set.k", stack().text()[0])
        w.run("pressmap", cfg())
        ref = nodes(w.read("out.k"))
        first = {f: open(w.path(f), "rb").read() for f in os.listdir(w.dir)}
        w.run("pressmap", cfg())
        check("같은 입력이면 같은 바이트", all(open(w.path(f), "rb").read() == b for f, b in first.items()), sorted(first))
        plat = """model: set.k
output: out.k
drawn: free
seats:
- name: seat1
  hard:
  - 10
  - 50
  order:
  - 20
  - 30
  - 40
layers:
- pid: 20
  law:
    modulus_MPa: 1
  method: stress
- pid: 30
  law:
    modulus_MPa: 0.5
  method: stress
- pid: 40
  law:
    modulus_MPa: 1
  method: stress
"""
        rc = w.run("pressmap", plat, "p.yaml")
        check("플랫폼이 내는 줄 꼴 YAML 도 같은 덱", rc == 0 and open(w.path("out.k"), "rb").read() == first["out.k"], w.err)
        rc = w.run("pressmap", cfg("colour: red\n"))
        check("모르는 키는 경고", rc == 0 and "colour" in w.out, w.out[-400:])
        # 같은 모르는 키가 층 · 법칙 · 자리마다 되풀이돼도 경고 한 줄씩이고 덱은 같다(12-27 — 둘째 것부터 다른 칸으로 읽혀 멈췄다)
        memo = LAYERS.replace("{pid:", "{memo: x, pid:").replace("law: {", "law: {memo: x, ")
        rc = w.run("pressmap", cfg("limits: {memo: 1, note: 2}\n", layers=memo, seats=SEAT.replace("{name:", "{memo: x, name:")))
        check("같은 모르는 키가 여러 항목에 있어도 경고뿐", memo.count("memo") >= 4 and rc == 0 and open(w.path("out.k"), "rb").read() == first["out.k"]
              and [w.out.count("memo — " + k) for k in ("layers\n", "layers.law\n", "seats\n", "limits\n")] == [1, 1, 1, 1], (w.err, w.out[:600]))
    # 줄 뒤의 글은 그대로 남는다 — `$` 는 앞의 빈칸까지, 80 칸 뒤의 글은 그 칸에(당기면 솔버가 수로 읽는다)
    for name, col, memo in (("$ 뒤", 0, "   $ 메모, 하나"), ("80 칸 뒤", 80, "  memo, one")):
        with Work() as w:
            head, body = stack().text()[0].split("*NODE\n", 1)
            rows, rest = body.split("*ELEMENT", 1)
            w.write("set.k", head + "*NODE\n" + "".join(l.ljust(col) + memo + "\n" for l in rows.splitlines()) + "*ELEMENT" + rest)
            rc = w.run("pressmap", cfg())
            got = w.read("out.k").split("*NODE\n", 1)[1].split("*ELEMENT", 1)[0].splitlines() if rc == 0 else []
            plain = first["out.k"].decode("utf-8").split("*NODE\n", 1)[1].split("*ELEMENT", 1)[0].splitlines()
            check("절점 줄 뒤의 글(%s)이 그대로 남는다" % name, rc == 0 and got == [l.ljust(col) + memo for l in plain], (w.err, got[:3], got[-3:]))
    for name, kw in (("I10=Y", {"iw": 10}), ("LONG=Y", {"iw": 20, "rw": 20}), ("쉼표로 적은 절점", {"comma": True})):
        with Work() as w:
            d = stack(**kw)
            w.write("set.k", d.text()[0])
            rc = w.run("pressmap", cfg())
            N = nodes(w.read("out.k"), kw.get("iw", 8), kw.get("rw", 16)) if rc == 0 else {}
            S = stresses(w.read("out_prestress.k"), 20 if kw.get("iw") == 20 else 10) if rc == 0 else {}
            check(name + " 덱 — 같은 자리 · 같은 응력", rc == 0 and sorted(N) == sorted(ref) and all(max(abs(a - b) for a, b in zip(N[n], ref[n])) < 1e-9 for n in N) and len(S) == 40 and all(near(v[0][2], -P, 1e-6) for v in S.values()), w.err)
            check(name + " 덱 — 초기응력 파일의 머리", w.read("out_prestress.k").splitlines()[0] == {10: "*KEYWORD I10=Y", 20: "*KEYWORD LONG=Y"}.get(kw.get("iw"), "*KEYWORD"))
    with Work() as w:
        main, mesh = stack().text("mesh.k")
        w.write("set.k", main)
        w.write("mesh.k", mesh)
        refused(w, "옮길 절점이 인클루드에 있다", cfg(), 4, "node_in_include")
        rc = w.run("pressmap", cfg("flatten_includes: true\n"))
        N = nodes(w.read("out.k")) if rc == 0 else {}
        check("flatten_includes 로 한 덱으로 펼쳐 낸다", rc == 0 and all(max(abs(a - b) for a, b in zip(N[n], ref[n])) < 1e-9 for n in ref) and w.read("mesh.k") == mesh, w.err)


def section_l():
    print("L. 다른 요소 꼴")
    with Work() as w:
        w.write("set.k", stack(elform=2).text()[0])
        rc = w.run("pressmap", cfg())
        S = stresses(w.read("out_prestress.k")) if rc == 0 else {}
        check("완전 적분(ELFORM 2) — 적분점 여덟마다 한 줄", rc == 0 and all(len(v) == 8 and all(near(p[2], -P, 1e-6) for p in v) for v in S.values()), w.err)

    def other(kind, elform):
        d = Deck()
        for p in (10, 50):
            d.part(p)
        d.part(20, elform)
        d.plate(10, XS, YS, [-1, 0])
        d.g = d.plate(20, XS, YS, line(0, 0.4, 2), **{kind: True})
        d.plate(50, XS, YS, [0.3, 1.3])
        return d
    layers = "layers:\n  - {pid: 20, law: {modulus_MPa: 1.0}}\n"
    for kind, elform, n, normal in (("wedge", 15, 2, "auto"), ("tet", 10, 1, "[0, 0, 1]")):
        with Work() as w:
            d = other(kind, elform)
            w.write("set.k", d.text()[0])
            seats = "seats:\n  - {hard: [10, 50], normal: %s}\n" % normal
            # 얇은 층을 나눈 사면체는 누르기 전에도 야코비안이 0.15 다 — 하한을 낮춰 적는다
            rc = w.run("pressmap", cfg("limits: {min_jacobian: 0.05}\n", layers=layers, seats=seats))
            S = stresses(w.read("out_prestress.k")) if rc == 0 else {}
            N = nodes(w.read("out.k")) if rc == 0 else {}
            # C = 0.1 · t = 0.4 → ε = 0.25 = p
            ok = rc == 0 and len(S) == {"wedge": 32, "tet": 96}[kind] and all(len(v) == n and all(near(p[2], -0.25, 1e-6) for p in v) for v in S.values())
            check("%s — 적분점 %d · 압력 0.25" % ({"wedge": "쐐기(ELFORM 15)", "tet": "사면체(ELFORM 10)"}[kind], n), ok, w.err or list(S.items())[:2])
            check("  절점 자리", rc == 0 and all(near(N[c[k]][2], 0.15 * k, 1e-9) for r in d.g for c in r for k in range(3)), [N.get(c[1]) for c in d.g[0]] if N else "")
            if kind == "tet":
                w.clear()
                refused(w, "사면체 층에 normal 이 없음", cfg(layers=layers, seats="seats:\n  - {hard: [10, 50]}\n"), 4, "no_columns")


def main():
    global BIN
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    BIN = os.path.abspath(sys.argv[1])
    for f in (section_a, section_b, section_c, section_d, section_e, section_f, section_g, section_h, section_i, section_j, section_k, section_l):
        f()
    print()
    for f in FAILS:
        print("FAIL " + f)
    print("%s — 걸린 것 %d" % ("통과" if not FAILS else "실패", len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
