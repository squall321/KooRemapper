#!/usr/bin/env python3
# prestress · replace 가 낸 초기 응력이 지금 자리의 전역 성분인지 따로 셈해 견주는 회귀 시험
"""**변형 메시에 얹는 초기 응력의 성분** (2026-12-24 · 사용자 결정).

왜 이 시험이 있나 — *INITIAL_STRESS_SOLID 는 지금 자리의 전역 좌표 성분(코시 응력)을 받는데, prestress 와 assemble 의 replace 는 편 메시 좌표의 응력
(2차 피올라 · 키르히호프)을 그대로 적었다. 굽혀서 돌아간 요소는 응력의 방향이 틀렸다(rc 0). 전의 시험들은 카드의 꼴과 von Mises 만 봤다.

신탁 — 요소마다 두 메시의 절점에서 F 를 이 시험이 직접 셈하고 S = C : E, σ = F · S · Fᵀ / det F 를 견준다(돌린 요소는 돌린 응력).

무엇을 보나
  R-1 ★통째로 돌리기만 한 요소는 응력이 0 이다 · 늘인 뒤 돌린 요소의 응력은 돌리지 않은 요소의 응력을 그만큼 돌린 것이다 — 육면체 · 쐐기 · 사면체 × 축 셋
  R-2 ★전단이 섞인 일반 변형 — 여섯 성분이 직접 셈한 값과 같다 · von Mises 도 그 응력의 것이다(CSV)
  R-3 ★실제로 굽힌 메시 — prestress · map 의 잇기(prestress 구획) · assemble 의 replace(dynain · 덱 내장)
  R-4 --strain engineering 은 전과 같은 식(작은 변형률 · 회전을 무시한다) · 작은 변형에서는 두 식이 만난다
  R-5 ★기준과 변형 메시 사이에 뒤집힌 요소는 응력을 적지 않고 수와 까닭을 말한다

usage: test_initial_stress_global_frame.py <KooRemapper 바이너리>
"""
import csv
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS, N = [], [0]
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
E, NU = 210000.0, 0.3
SG = [(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1), (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]
PAIR = ((0, 0), (1, 1), (2, 2), (0, 1), (1, 2), (0, 2))


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-118s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-600:]))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


# ── 3 × 3 ────────────────────────────────────────────────────────────────────
def mul(A, B): return [[sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
def tr(A): return [[A[j][i] for j in range(3)] for i in range(3)]
def scale(A, s): return [[A[i][j] * s for j in range(3)] for i in range(3)]
def det(A): return sum(A[0][i] * (A[1][(i + 1) % 3] * A[2][(i + 2) % 3] - A[1][(i + 2) % 3] * A[2][(i + 1) % 3]) for i in range(3))
def inv(A):
    d = det(A)
    return [[(A[(j + 1) % 3][(i + 1) % 3] * A[(j + 2) % 3][(i + 2) % 3] - A[(j + 1) % 3][(i + 2) % 3] * A[(j + 2) % 3][(i + 1) % 3]) / d for j in range(3)] for i in range(3)]


def rot(axis, deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return {"x": [[1, 0, 0], [0, c, -s], [0, s, c]], "y": [[c, 0, s], [0, 1, 0], [-s, 0, c]], "z": [[c, -s, 0], [s, c, 0], [0, 0, 1]]}[axis]


def hooke(e):
    lam, mu = E * NU / (1 + NU) / (1 - 2 * NU), E / 2 / (1 + NU)
    t = e[0][0] + e[1][1] + e[2][2]
    return [[(lam * t if i == j else 0.0) + 2 * mu * e[i][j] for j in range(3)] for i in range(3)]


def cauchy(F):
    C = mul(tr(F), F)
    S = hooke([[(C[i][j] - (i == j)) / 2 for j in range(3)] for i in range(3)])
    return scale(mul(mul(F, S), tr(F)), 1 / det(F))


def gradient(X, x):
    """절점 자리 둘에서 요소 가운데의 F — 사면체는 넷, 나머지는 여덟(겹친 절점 그대로)"""
    if len(X) == 4:
        J = lambda P: [[P[k + 1][i] - P[0][i] for k in range(3)] for i in range(3)]
    else:
        J = lambda P: [[sum(P[n][i] * SG[n][k] / 8 for n in range(8)) for k in range(3)] for i in range(3)]
    return mul(J(x), inv(J(X)))


def six(M): return [M[a][b] for a, b in PAIR]
def mises(s): return math.sqrt(((s[0] - s[1]) ** 2 + (s[1] - s[2]) ** 2 + (s[2] - s[0]) ** 2) / 2 + 3 * (s[3] ** 2 + s[4] ** 2 + s[5] ** 2))


def close(got, want, floor=1.0):
    """적힌 값은 네 자리 — 가장 큰 성분에 견준 차이"""
    big = max([abs(v) for v in want] + [floor])
    return all(abs(a - b) <= 2e-3 * big for a, b in zip(got, want))


# ── 덱 ───────────────────────────────────────────────────────────────────────
HEX = ([(0, 0, 0), (2, 0, 0), (2, 1.5, 0), (0, 1.5, 0), (0, 0, 1), (2, 0, 1), (2, 1.5, 1), (0, 1.5, 1)], [1, 2, 3, 4, 5, 6, 7, 8])
WEDGE = ([(0, 0, 0), (2, 0, 0), (2, 1.5, 0), (0, 1.5, 0), (1, 0, 1), (1, 1.5, 1)], [1, 2, 3, 4, 5, 5, 6, 6])
TET = ([(0, 0, 0), (2, 0, 0), (0, 1.5, 0), (0, 0, 1)], [1, 2, 3, 4, 4, 4, 4, 4])
SHAPES = {"육면체": HEX, "쐐기": WEDGE, "사면체": TET}


def deck(P, conn):
    return ("*KEYWORD\n*NODE\n" + "".join("%8d%16.9g%16.9g%16.9g\n" % (i + 1, *p) for i, p in enumerate(P)) + "*ELEMENT_SOLID\n" +
            "".join("%8d%8d%s\n" % (e + 1, 1, "".join("%8d" % n for n in c)) for e, c in enumerate(conn)) +
            "*PART\nbody\n%10d%10d%10d\n*SECTION_SOLID\n%10d%10d\n*MAT_ELASTIC\n%10d%10s%10.1f%10.4f\n*END\n" % (1, 1, 1, 1, 1, 1, "7.85E-9", E, NU))


def moved(P, F, t=(3.0, -2.0, 5.0)):
    return [tuple(sum(F[i][k] * p[k] for k in range(3)) + t[i] for i in range(3)) for p in P]


def write(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


def read_mesh(path):
    P, T, kw = {}, {}, ""
    for l in open(path, encoding="utf-8", errors="replace"):
        l = l.rstrip("\r\n")
        if l[:1] == "*":
            kw = l.split()[0]
        elif l[:1] == "$" or not l.strip():
            continue
        elif kw == "*NODE":
            P[int(l[:8])] = tuple(float(l[8 + 16 * i:24 + 16 * i]) for i in range(3))
        elif kw == "*ELEMENT_SOLID":
            v = [int(l[i:i + 8]) for i in range(0, min(len(l), 80), 8) if l[i:i + 8].strip()]
            T[v[0]] = v[2:10]
    return P, T


def stresses(path):
    out, on, eid = {}, False, None
    for l in open(path, encoding="utf-8", errors="replace"):
        l = l.rstrip("\r\n")
        if l[:1] == "*":
            on, eid = l.startswith("*INITIAL_STRESS_SOLID"), None
        elif on and l[:1] != "$" and l.strip():
            if eid is None:
                eid = int(l[:10])
            else:
                out[eid], eid = [float(l[10 * k:10 * k + 10]) for k in range(6)], None
    return out


def wanted(refP, refT, defP, defT):
    out = {}
    for e, c in refT.items():
        k = [c[i] for i in range(4)] if c[3] == c[4] == c[7] else c
        dk = [defT[e][i] for i in range(4)] if len(k) == 4 else defT[e]
        out[e] = six(cauchy(gradient([refP[n] for n in k], [defP[n] for n in dk])))
    return out


def one(binary, d, shape, F, *flags):
    """요소 하나를 F 로 옮겨 prestress 를 돌린다 — (rc, 말, 응력, CSV 줄)"""
    P, c = SHAPES[shape]
    write(os.path.join(d, "r.k"), deck(P, [c]))
    write(os.path.join(d, "x.k"), deck(moved(P, F), [c]))
    for f in ("o", "o.k", "o.csv"):
        if os.path.exists(os.path.join(d, f)):
            os.remove(os.path.join(d, f))
    rc, out = run(binary, d, "prestress", *flags, "--csv", "r.k", "x.k", "o")
    p, q = os.path.join(d, "o"), os.path.join(d, "o.csv")
    rows = [r for r in csv.DictReader(l for l in open(q, encoding="utf-8") if not l.startswith("#"))] if os.path.exists(q) else []
    return rc, out, stresses(p).get(1) if os.path.exists(p) else None, rows


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="isgf_")
    try:
        print("[R-1] 돌리기만 한 요소 · 늘인 뒤 돌린 요소")
        U = [[1.01, 0, 0], [0, 0.996, 0], [0, 0, 1.003]]
        for shape in SHAPES:
            base = one(binary, d, shape, U)[2]
            check("%s — 돌리지 않은 요소의 응력이 직접 셈한 값이다" % shape, base and close(base, six(cauchy(U))), (base, six(cauchy(U))))
            for axis, deg in (("x", 90), ("y", 30), ("z", 45)):
                Q = rot(axis, deg)
                got = one(binary, d, shape, Q)[2]
                check("%s · %s 축 %d 도 — 돌리기만 하면 응력 0" % (shape, axis, deg), got and all(abs(v) < 1.0 for v in got), got)
                got = one(binary, d, shape, mul(Q, U))[2]
                want = six(mul(mul(Q, cauchy(U)), tr(Q)))
                check("★%s · %s 축 %d 도 — 늘인 뒤 돌리면 응력도 그만큼 돈다" % (shape, axis, deg), got and close(got, want), (got, want))

        print("[R-2] 전단이 섞인 일반 변형")
        F = mul(rot("y", 25), mul(rot("z", -35), [[1.02, 0.015, 0.0], [0.004, 0.985, -0.01], [0.0, 0.006, 1.01]]))
        for shape in SHAPES:
            rc, out, got, rows = one(binary, d, shape, F)
            want = six(cauchy(F))
            check("★%s — 여섯 성분이 직접 셈한 값이다" % shape, rc == 0 and got and close(got, want), (got, want))
            vm = [float(v) for r in rows for k, v in r.items() if k and "mises" in k.lower().replace("_", "").replace(" ", "") and "stress" in k.lower()]
            check("★%s — CSV 의 von Mises 응력도 그 응력의 것이다" % shape, vm and abs(vm[0] - mises(want)) <= 2e-3 * mises(want), (vm, mises(want), rows[:1]))

        print("[R-3] 실제로 굽힌 메시")
        run(binary, d, "generate", "--dim-i", "20", "--dim-j", "5", "arc", "demo")
        rc, out = run(binary, d, "prestress", "--E", "210000", "--nu", "0.3", "demo_flat.k", "demo_bent.k", "demo_pre")
        got = stresses(os.path.join(d, "demo_pre"))
        want = wanted(*read_mesh(os.path.join(d, "demo_flat.k")), *read_mesh(os.path.join(d, "demo_bent.k")))
        bad = [(e, got.get(e), want[e]) for e in want if e not in got or not close(got[e], want[e])]
        turned = [e for e in want if abs(want[e][3]) + abs(want[e][4]) + abs(want[e][5]) > 0.02 * max(map(abs, want[e]))]
        check("★prestress — 굽힌 메시의 요소 %d 개가 모두 직접 셈한 값이다(축과 어긋난 요소 %d 개)" % (len(want), len(turned)), rc == 0 and want and turned and not bad, bad[:1])
        write(os.path.join(d, "m.yaml"), "bent: demo_bent.k\nflat: demo_flat.k\noutput: mapped.k\nprestress:\n  enabled: true\n  output: mp.dynain\n  E: 210000\n  nu: 0.3\n")
        rc, out = run(binary, d, "map", "m.yaml")
        if check("map 의 잇기 rc 0 · 응력 파일", rc == 0 and os.path.exists(os.path.join(d, "mp.dynain")), (out[-400:], os.listdir(d))):
            got = stresses(os.path.join(d, "mp.dynain"))
            want = wanted(*read_mesh(os.path.join(d, "demo_flat.k")), *read_mesh(os.path.join(d, "mapped.k")))
            bad = [(e, got.get(e), want[e]) for e in want if e not in got or not close(got[e], want[e])]
            check("★map 의 잇기 — 요소 %d 개" % len(want), want and not bad, bad[:1])
        part2 = "*ELEMENT_SOLID\n%8d%8d%s\n*PART\nother\n%10d%10d%10d\n*END\n" % (2, 2, "".join("%8d" % n for n in range(9, 17)), 2, 1, 1)
        write(os.path.join(d, "base.k"), deck(HEX[0] + [(x + 50, yy, z) for x, yy, z in HEX[0]], [HEX[1]]).replace("*END\n", part2))
        y = ("base_model: base.k\noutput: rep\n%soperations:\n  - type: replace\n    target_pid: 1\n    detail_flat: " + os.path.join(REPO, "tests", "test_shell_flat.k") +
             "\n    shell_bent: " + os.path.join(REPO, "tests", "test_shell_bent.k") + "\n    prestress: true\nmaterial:\n  E: 210000.0\n  nu: 0.3\n")
        flat = read_mesh(os.path.join(REPO, "tests", "test_shell_flat.k"))
        for name, extra in (("dynain", ""), ("덱 내장", "dynain_embed: true\n")):
            write(os.path.join(d, "a.yaml"), y % extra)
            rc, out = run(binary, d, "assemble", "a.yaml")
            deckf = os.path.join(d, "rep.k")
            got = stresses(os.path.join(d, "rep.dynain") if not extra else deckf) if rc == 0 else {}
            P, T = read_mesh(deckf) if rc == 0 else ({}, {})
            shift = min(got) - min(flat[1]) if got else 0
            new = {e - shift: c for e, c in T.items() if e in got}
            want = wanted(*flat, P, new) if set(new) == set(flat[1]) else {}
            bad = [(e, got[e + shift], want[e]) for e in want if not close(got[e + shift], want[e])]
            turned = [e for e in want if abs(want[e][3]) + abs(want[e][4]) + abs(want[e][5]) > 0.02 * max(map(abs, want[e]))]
            check("★replace(%s) — 새 요소 %d 개가 모두 직접 셈한 값이다(축과 어긋난 요소 %d 개)" % (name, len(want), len(turned)), want and turned and not bad, (bad[:1], out[-300:]))

        print("[R-4] --strain engineering")
        F = [[1.01, 0.004, 0.0], [0.002, 0.996, 0.0], [0.0, 0.003, 1.002]]
        small = six(hooke([[(F[i][j] + F[j][i]) / 2 - (i == j) for j in range(3)] for i in range(3)]))
        got = one(binary, d, "육면체", F, "--strain", "engineering")[2]
        check("engineering — 작은 변형률의 응력 그대로", got and close(got, small), (got, small))
        tiny = [[1 + (F[i][j] - (i == j)) / 100 if i == j else F[i][j] / 100 for j in range(3)] for i in range(3)]
        a, b = one(binary, d, "육면체", tiny, "--strain", "engineering")[2], one(binary, d, "육면체", tiny)[2]
        check("변형이 작으면 두 식이 만난다", a and b and close(a, b), (a, b))

        print("[R-5] 뒤집힌 요소")
        P, c = HEX
        two = P + [(x + 4, yy, z) for x, yy, z in P]
        conn = [c, [n + 8 for n in c]]
        flip = [p for p in moved(P, U, (0, 0, 0))] + [(x, yy, -z) for x, yy, z in two[8:]]
        write(os.path.join(d, "r2.k"), deck(two, conn))
        write(os.path.join(d, "x2.k"), deck(flip, conn))
        rc, out = run(binary, d, "prestress", "r2.k", "x2.k", "o2")
        got = stresses(os.path.join(d, "o2")) if os.path.exists(os.path.join(d, "o2")) else {}
        check("★뒤집힌 요소는 응력을 적지 않고 나머지는 적는다(rc 0)", rc == 0 and set(got) == {1} and close(got[1], six(cauchy(U))), (rc, got))
        check("★뒤집힌 요소의 수 · 번호 · 까닭을 말한다", "Invalid elements: 1" in out and re.search("첫 요소 2: .*뒤집힌 요소", out), out[-500:])
        shell = "*ELEMENT_SHELL\n%8d%8d%8d%8d%8d%8d\n" % (1, 1, 1, 2, 3, 4)
        for n, src in (("r4.k", two), ("x4.k", flip)):
            write(os.path.join(d, n), deck(src, conn).replace("*ELEMENT_SOLID\n%8d" % 1, shell + "*ELEMENT_SOLID\n%8d" % 100).replace("\n%8d%8d%8d" % (2, 1, 9), "\n%8d%8d%8d" % (101, 1, 9)))
        rc, out = run(binary, d, "prestress", "r4.k", "x4.k", "o4")
        check("셸이 섞인 덱 — 무효 둘 중 뒤집힌 솔리드 101 의 까닭을 말한다(셸이 가리지 않는다)", rc == 0 and "Invalid elements: 2" in out and re.search("첫 요소 101: .*뒤집힌 요소", out), out[-500:])
        write(os.path.join(d, "r3.k"), deck(P, [c]))
        write(os.path.join(d, "x3.k"), deck([(x, yy, -z) for x, yy, z in P], [c]))
        rc, out = run(binary, d, "prestress", "r3.k", "x3.k", "o3")
        err = [l for l in out.split("\n") if "[ERROR]" in l]
        check("★모두 뒤집혔으면 rc 1 · 파일 없음 · 오류 줄이 까닭을 말한다(「솔리드 전용」 이 아니다)",
              rc == 1 and not os.path.exists(os.path.join(d, "o3")) and len(err) == 1 and "요소 1: " in err[0] and "뒤집힌 요소" in err[0] and "전용" not in err[0], (rc, err))

        print("[R-6] 10 절점 사면체")
        C = {1: (0, 0, 0), 2: (2, 0, 0), 3: (0, 2, 0), 4: (0, 0, 2)}
        C.update({5 + k: tuple((p + q) / 2 for p, q in zip(C[i], C[j])) for k, (i, j) in enumerate(((1, 2), (2, 3), (1, 3), (1, 4), (2, 4), (3, 4)))})
        for name, scale in (("r5.k", 1.0), ("x5.k", 1.1)):
            nodes = "".join("%8d%16.8f%16.8f%16.8f\n" % (n, x * scale, yy, z) for n, (x, yy, z) in C.items())
            write(os.path.join(d, name), "*KEYWORD\n*NODE\n%s*PART\nt\n%10d%10d%10d\n*SECTION_SOLID\n%10d%10d\n*MAT_ELASTIC\n%10d%10s%10s%10s\n*ELEMENT_SOLID\n%8d%8d\n%s\n*END\n"
                  % (nodes, 1, 1, 1, 1, 16, 1, "7.85e-9", "2.1e5", "0.3", 7, 1, "".join("%8d" % n for n in C)))
        rc, out = run(binary, d, "prestress", "r5.k", "x5.k", "o5")
        err = [l for l in out.split("\n") if "[ERROR]" in l]
        check("★오류 줄이 10 절점 사면체라고 말한다(예전엔 「솔리드 전용」 이었다) · rc 1 · 파일 없음",
              rc == 1 and not os.path.exists(os.path.join(d, "o5")) and len(err) == 1 and "요소 7: 10 절점 사면체" in err[0] and "전용" not in err[0] and "elform" in out, (rc, out[-500:]))
        for name in ("r5", "x5"):
            write(os.path.join(d, "e.yaml"), "model: %s.k\noutput: %s4.k\ntarget_elform: 10\n" % (name, name))
            rc, out = run(binary, d, "elform", "e.yaml")
        rc2, out2 = run(binary, d, "prestress", "r54.k", "x54.k", "o6")
        got = stresses(os.path.join(d, "o6")) if os.path.exists(os.path.join(d, "o6")) else {}
        check("안내대로 두 메시를 elform 으로 내리면 같은 요소 번호로 응력이 나온다", rc == 0 and rc2 == 0 and set(got) == {7}, (rc, rc2, got, out[-200:], out2[-300:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)

    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), N[0]))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % N[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
