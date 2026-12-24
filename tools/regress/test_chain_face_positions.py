#!/usr/bin/env python3
# 한 assemble 에서 앞 op 이 옮긴 자리를 겉면 · 맞닿음 · 곡률로 읽는 뒤 op 이 읽는지 — 한 번에 · 두 걸음 견주기 회귀 시험
"""앞 op 이 옮긴 자리를 뒤 op 이 읽는가 — 메시로 자리를 읽는 op (15차 검토 A2 · 2026-12-23).

왜 이 시험이 있나.

  도움말은 「절점 자리도 쌓인다 — 뒤 op 은 앞 op 이 옮긴 자리를 읽는다」 고 약속한다. 새 절점을 짓는 op 들은 그랬지만(test_chain_moved_nodes),
  면을 고르는 load · boundary · rbe 와 contact 의 맞닿음 찾기 · 마주 보는 면 고르기 · formstrain 의 곡률은 주 덱을 읽은 메시의 절점을 바로 읽었다.
  squeeze 로 넓이가 0.8 배가 된 면에 force 100 을 걸면 합이 80 이었고, bend 로 45° 돌아간 면을 +z 면으로 골랐으며, 떼어 놓은 두 파트를 맞닿았다고
  묶었다(모두 rc 0 · 경고 없음).

무엇을 보나.
  1. 옮기는 op(update · squeeze · bend · indent) × 자리를 읽는 op 을 한 assemble 로 돌린 산출과, 옮긴 덱을 다음 base_model 로 준 산출이 같다 —
     키워드마다 카드 모음(수는 유효 숫자 다섯). 한쪽이 멈추면 다른 쪽도 멈춘다. update 는 응력을 짓지 않아 응력 카드까지 견준다.
  2. 따로 잰 답 — force 는 옮긴 면의 넓이(적은 방향으로 비친 것)로 나눈 압력이라 그 방향의 합이 준 값이고, rbe3 의 주 절점은 옮긴 면의 가운데다.

usage: test_chain_face_positions.py <KooRemapper 바이너리>
"""
import collections
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:900]))


class Deck:
    def __init__(self):
        self.nodes, self.cards, self.parts = {}, [], []

    def box(self, pid, o, n, wedge=False):
        """단위 육면체 격자(또는 그것을 둘로 나눈 쐐기) — 절점을 다른 파트와 나누지 않는다"""
        a, ids = len(self.nodes), {}
        for k in range(n[2] + 1):
            for j in range(n[1] + 1):
                for i in range(n[0] + 1):
                    a += 1
                    ids[i, j, k] = a
                    self.nodes[a] = (o[0] + i, o[1] + j, o[2] + k)
        for k in range(n[2]):
            for j in range(n[1]):
                for i in range(n[0]):
                    c = [ids[i + x, j + y, k + z] for z in (0, 1) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
                    for e in ([[c[0], c[1], c[5], c[4], c[3], c[3], c[7], c[7]], [c[1], c[2], c[6], c[5], c[3], c[3], c[7], c[7]]] if wedge else [c]):
                        self.cards.append(("*ELEMENT_SOLID", pid, e))
        self.parts.append(pid)

    def plate(self, pid, z, nx=4, ny=2):
        """포물선으로 휜 셸 판"""
        a, ids = len(self.nodes), {}
        for j in range(ny + 1):
            for i in range(nx + 1):
                a += 1
                ids[i, j] = a
                self.nodes[a] = (i, j, z - 0.1 * (i - 2) ** 2)
        for j in range(ny):
            for i in range(nx):
                self.cards.append(("*ELEMENT_SHELL", pid, [ids[i, j], ids[i + 1, j], ids[i + 1, j + 1], ids[i, j + 1]]))
        self.parts.append(pid)

    def text(self):
        g = lambda *v: "".join("%10s" % x for x in v)
        o = ["*KEYWORD", "*NODE"] + ["%8d%16.8f%16.8f%16.8f" % ((n,) + p) for n, p in self.nodes.items()]
        for i, (kw, pid, c) in enumerate(self.cards):
            o += [kw, "".join("%8d" % x for x in [i + 1, pid] + c)]
        for p in self.parts:
            shell = any(q == p and kw == "*ELEMENT_SHELL" for kw, q, _ in self.cards)
            o += ["*PART", "p%d" % p, g(p, p, p)]
            o += ["*SECTION_SHELL", g(p, 2), g(0.1, 0.1, 0.1, 0.1)] if shell else ["*SECTION_SOLID", g(p, 1)]
            o += ["*MAT_PIECEWISE_LINEAR_PLASTICITY", g(p, 7.85e-9, 2.1e5, 0.3, 200.0, 1000.0), g(0, 0, 0, 0), g(*[0.0] * 8), g(*[0.0] * 8)] if shell else [
                "*MAT_ELASTIC", g(p, 7.85e-9, 2.1e5, 0.3)]
        return "\n".join(o + ["*END"]) + "\n"


def blocks(path):
    """(키워드, 자료 줄) — 곁의 .dynain 인클루드는 펼친다"""
    out, cur = [], None
    for l in open(path, errors="replace"):
        l = l.rstrip("\n")
        if l[:1] == "*":
            cur = (l.split()[0], [])
            out.append(cur)
        elif l[:1] != "$" and cur:
            cur[1].append(l)
    res = []
    for kw, rows in out:
        if kw == "*INCLUDE":
            res += blocks(os.path.join(os.path.dirname(path), rows[0].strip()))
        elif kw not in ("*KEYWORD", "*END"):
            res.append((kw, rows))
    return res


def num(t):
    try:
        v = float(t)
    except ValueError:
        return t
    return "0" if abs(v) < 1e-9 else "%.5g" % v


def bag(path):
    m = collections.defaultdict(collections.Counter)
    for kw, rows in blocks(path):
        for l in rows:
            t = [l[:8].strip()] + [l[8 + 16 * i:24 + 16 * i].strip() for i in range(3)] if kw == "*NODE" else l.split()
            m[kw][tuple(num(x) for x in t)] += 1
    return m


def differ(a, b):
    return ["%s -%s +%s" % (k, list((a[k] - b[k]).items())[:2], list((b[k] - a[k]).items())[:2]) for k in sorted(set(a) | set(b)) if a[k] != b[k]]


FACE = "        direction: [0, 0, %d]\n        angle: %d\n"
MOVE = {
    "update": "  - type: update\n    dynain: u.k\n",
    "squeeze": "  - type: squeeze\n    target_pid: %(p)d\n    eps_x: 0.1\n    eps_y: -0.2\n    eps_z: -0.3\n",
    "bend": "  - type: bend\n    target_pid: %(p)d\n    plane: zx\n    mode: deform\n    source: formula\n    expression: \"0.3*x1*x1\"\n",
    "indent": "  - type: indent\n    target_pid: %(p)d\n    plane: xy\n    direction: -z\n    depth: 0.4\n    r1: 0.5\n    r2: 0.4\n    stress: false\n    shape:\n"
              "      type: polygon\n      points:\n        - [0, 0]\n        - [2, 0]\n        - [2, 2]\n        - [0, 2]\n"}
# bend 는 솔리드만 받는다(2026-12-23) — 셸 판(PID 3)은 warpage 로 휜다. 격자는 x 의 제곱
WARP = "  - type: warpage\n    target_pid: 3\n    dat_file: w.dat\n    plane: xy\n    deflection_axis: \"+z\"\n    unit: mm\n    mode: deform\n"
GRID = "".join(" ".join("%.5f" % (0.3 * (0.4 * i) ** 2) for i in range(11)) + "\n" for _ in range(6))
LOAD = "  - type: load\n    loads:\n      - part: %(p)d\n"
RBE = "  - type: rbe\n    constraints:\n      - part: %(p)d\n"
DETECT = "  - type: contact\n    contacts:\n      - action: detect\n%s        tolerance: 0.15\n        normal_angle: 20\n        auto_create: true\n        contact_type: tied\n"
READ = {
    "load force": LOAD + "        mode: force\n        value: 100\n" + FACE % (1, 40),
    "load pressure": LOAD + "        mode: pressure\n        value: 10\n" + FACE % (1, 25),
    "boundary": "  - type: boundary\n    boundaries:\n      - part: %(p)d\n        dof: xyz\n" + FACE % (1, 25),
    "rbe2 spider": RBE + "        type: rbe2\n" + FACE % (1, 25),
    "rbe3 face": RBE + "        type: rbe3\n        mode: face\n" + FACE % (1, 40),
    "rbe3 all": RBE + "        type: rbe3\n        mode: face\n        select: all\n",
    "contact facing": "  - type: contact\n    contacts:\n      - action: create\n        type: automatic_surface_to_surface\n"
                      "        slave: { pid: 1, as_segment: true, facing: true }\n        master: { pid: 2, as_segment: true, facing: true }\n",
    "contact detect 짝": DETECT % "        slave: { pid: 1 }\n        master: { pid: 2 }\n",
    "contact detect 전체": DETECT % "        scope: all\n",
    "formstrain": "  - type: formstrain\n    target_pid: 3\n    min_curvature: 0.0001\n",
    "formstrain 전체": "  - type: formstrain\n    min_curvature: 0.0001\n",
    "extract_surface": "  - type: extract_surface\n    target_pid: %(p)d\n    new_pid: 33\n    thickness: 0.1\n",
    "bend": "  - type: bend\n    target_pid: %(p)d\n    plane: xy\n    mode: deform\n    source: formula\n    expression: \"0.05*x1*x1\"\n",
    "restack auto": "  - type: restack\n    target_pid: 4\n    direction: auto\n    element_type: solid\n    pid_refs: warn\n    layers:\n"
                    + "      - thickness: 0.5\n        material_card: |\n          *MAT_ELASTIC\n               @MID@  7.85E-09    210000       0.3\n" * 2}
PARTS = {"contact facing": (1, 2), "contact detect 짝": (1, 2), "contact detect 전체": (2,), "formstrain": (3,), "formstrain 전체": (3,), "restack auto": (4,),
         "extract_surface": (1,), "bend": (1,)}


def moved(p):
    """update 의 절점 파일 — 옮긴 자리(PID 1 ~ 3 은 전단 · 눌림 · PID 4 · 5 는 y 축으로 90° 돌림 — 얇은 축이 바뀐다)"""
    x, y, z = p
    return (x * 1.05, y * 0.8, z * 0.6 + 0.1 * x + 0.05 * y) if x < 9 else (z, y, -x)


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="chainface_")
    dk = Deck()
    dk.box(1, (0, 0, 0), (4, 2, 1))
    dk.box(2, (0, 0, 1), (4, 2, 1))
    dk.plate(3, -1.0)
    dk.box(4, (10, 0, 0), (6, 3, 2))
    dk.box(5, (20, 0, 0), (2, 2, 1), wedge=True)

    def write(name, text):
        with open(os.path.join(d, name), "w") as f:
            f.write(text)

    def run(base, out, ops):
        for f in (out + ".k", out + ".dynain"):
            if os.path.exists(os.path.join(d, f)):
                os.remove(os.path.join(d, f))
        write(out + ".yaml", "base_model: %s\noutput: %s\noperations:\n%s" % (base, out, ops))
        r = subprocess.run([b, "assemble", out + ".yaml"], cwd=d, capture_output=True, text=True, errors="replace", timeout=120)
        return r.returncode, r.stdout + r.stderr

    write("m.k", dk.text())
    write("w.dat", GRID)
    write("u.k", "*KEYWORD\n*NODE\n" + "".join("%8d%16.8f%16.8f%16.8f\n" % ((n,) + moved(p)) for n, p in dk.nodes.items()) + "*END\n")
    one, two = os.path.join(d, "one.k"), os.path.join(d, "two.k")
    try:
        for rd, ry in READ.items():
            bad, ran, stop = [], 0, 0
            for mv, my in MOVE.items():
                if (rd == "bend" and mv != "update") or (rd == "restack auto" and mv in ("squeeze", "bend", "indent")):
                    continue                                    # 응력 × 응력은 카드 벌 수가 다르다 · 나머지는 돌출체가 아니게 된다
                for p in PARTS.get(rd, (1, 3, 5)):
                    if p == 3 and mv in ("squeeze", "indent"):
                        continue                                # 솔리드만 받는 op · 판이 얇다
                    mv_y, rd_y = (WARP if p == 3 and mv == "bend" else my % {"p": p} if "%(" in my else my), (ry % {"p": p} if "%(" in ry else ry)
                    rc1, l1 = run("m.k", "one", mv_y + rd_y)
                    rc0, l0 = run("m.k", "s1", mv_y)
                    rc2, l2 = run("s1.k", "two", rd_y) if rc0 == 0 else (99, l0)
                    ran += 1
                    if rc1 != rc2 or rc0:
                        bad.append((mv, p, rc1, rc0, rc2, [x for x in (l1 + l2).splitlines() if "[ERROR]" in x][:2]))
                    elif rc1:
                        stop += 1
                    else:
                        x, y = bag(one), bag(two)
                        if mv == "bend":                        # 휨의 응력 카드 — 셸 파트에서는 합치는 길이 갈린다(자리와 상관없다)
                            for kw in ("*INITIAL_STRESS_SOLID", "*INITIAL_STRESS_SHELL"):
                                x.pop(kw, None), y.pop(kw, None)
                        df = differ(x, y)
                        if df:
                            bad.append((mv, p, df[:2]))
            check("%s — 앞 op 이 옮긴 자리로(한 번에 = 두 걸음 · %d 가지 · 둘 다 멈춤 %d)" % (rd, ran, stop), not bad and ran > stop, bad[:3])

        # 따로 잰 답 — 두 걸음이 함께 틀려도 잡는다
        bad = []
        for p, z in ((1, 1), (4, 2)):
            for mv in ("update", "squeeze"):
                rc, log = run("m.k", "one", (MOVE[mv] % {"p": p} if mv != "update" else MOVE[mv]) + READ["load force"] % {"p": p})
                xyz, seg, sf = {}, [], None
                for kw, rows in blocks(one) if rc == 0 else []:
                    if kw == "*NODE":
                        xyz.update({int(l[:8]): [float(l[8 + 16 * i:24 + 16 * i]) for i in range(3)] for l in rows})
                    elif kw.startswith("*SET_SEGMENT"):
                        seg = [[int(x) for x in l.split()[:4]] for l in rows[2:]]
                    elif kw == "*LOAD_SEGMENT_SET":
                        sf = float(rows[0][20:30])
                area = 0.0
                for s in seg:
                    q = [xyz[n] for n in s]
                    u, v = [q[2][i] - q[0][i] for i in range(3)], [q[3][i] - q[1][i] for i in range(3)]
                    c = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
                    area += c[2] / 2                            # force 는 적은 방향(+z)의 힘이다 — 그 방향으로 비친 넓이
                if sf is None or abs(sf * area - 100.0) > 0.05:
                    bad.append((mv, p, rc, sf, area, log[-200:]))
        check("load force — 옮긴 면으로 나눈다(압력 × 산출 덱에서 +z 로 비친 넓이 = 준 값 100)", not bad, bad)
        rc, log = run("m.k", "one", MOVE["update"] + READ["rbe3 face"] % {"p": 1})
        want = sorted(tuple(round(sum(moved((i + x, j + y, 1))[k] for x in (0, 1) for y in (0, 1)) / 4, 5) for k in range(3)) for i in range(4) for j in range(2))
        got = sorted(tuple(round(float(l[8 + 16 * i:24 + 16 * i]), 5) for i in range(3)) for kw, rows in (blocks(one) if rc == 0 else []) if kw == "*NODE"
                     for l in rows if int(l[:8]) > len(dk.nodes))
        check("rbe3 face — 주 절점은 옮긴 면의 가운데", got == want, (rc, got[:2], want[:2], log[-200:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    if FAILS:
        print("\nFAIL %d / %d" % (len(FAILS), N[0]))
        for f in FAILS:
            print("  -", f)
        return 1
    print("\nALL PASS — %d 항" % N[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
