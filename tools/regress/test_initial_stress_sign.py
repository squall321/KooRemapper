#!/usr/bin/env python3
# squeeze · indent 가 적는 초기 응력의 부호가 그 형상을 만든 변형과 같은지 재는 회귀 시험
"""**초기 응력의 부호** (2026-12-27 · 사용자 결정).

왜 이 시험이 있나.

  squeeze 는 파트를 줄이고 인장(+)을 적었다. OpenRadioss 로 요소 하나를 풀면 줄어든 요소가 더 줄어들었고, 부호를 뒤집으면 원래 크기로 돌아왔다.
  indent 는 direction 이 + 축이면 형상만 뒤집히고 응력은 - 방향 그대로라 굽은 쪽과 반대였다. 셸은 T = +1 을 늘 전역 + 쪽으로 보아, 법선이 반대인 셸은
  - 방향이 거꾸로였다. 모두 rc 0 이었다.

무엇을 보나 — 산출의 절점에서 변형을 다시 재고 그 변형의 응력(훅의 법칙)과 견준다. 응력은 인장이 양수다.
  N-1 ★squeeze — 재 본 변형률의 응력과 같다. 줄이면 압축 · 늘리면 인장 · 섞인 세 축. 단독 · assemble · 앞 처리가 새로 지은 요소
  N-2 ★squeeze strain_mode — *INITIAL_STRAIN_SOLID 도 재 본 변형률과 같은 부호 · 같은 값
  N-3 ★indent — 오목한 쪽이 압축이다. - 방향 · + 방향 × 솔리드 · 셸 · 법선이 아래인 셸 × 단독 · assemble
  N-4 indent 의 + 방향 응력은 - 방향의 부호를 뒤집은 값이다

usage: test_initial_stress_sign.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]
E, NU = 210000.0, 0.3


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-700:]))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def brick(nx, ny, nz, dx, dy, dz, shell=False, down=False):
    """nx × ny × nz 요소의 판 — 셸이면 z 한 층의 면(down 이면 법선이 -z)"""
    g = lambda *v: "".join("%10s" % x for x in v)
    o, idx = ["*KEYWORD", "*NODE"], {}
    for k in range(1 if shell else nz + 1):
        for j in range(ny + 1):
            for i in range(nx + 1):
                idx[i, j, k] = n = len(idx) + 1
                o.append("%8d%16.8f%16.8f%16.8f" % (n, i * dx, j * dy, k * dz))
    o.append("*ELEMENT_SHELL" if shell else "*ELEMENT_SOLID")
    eid = 0
    for k in range(1 if shell else nz):
        for j in range(ny):
            for i in range(nx):
                q = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)][::-1 if down else 1]
                eid += 1
                o.append("".join("%8d" % x for x in [eid, 1] + [idx[a, b, c] for c in ((k,) if shell else (k, k + 1)) for a, b in q]))
    o += ["*PART", "p", g(1, 1, 1)] + (["*SECTION_SHELL", g(1, 2), g(1.0, 1.0, 1.0, 1.0)] if shell else ["*SECTION_SOLID", g(1, 1)])
    return "\n".join(o + ["*MAT_ELASTIC", g(1, "7.85e-9", "2.1e5", "0.3"), "*END"]) + "\n"


def read(path):
    """(절점 자리, 요소의 절점) — 고정 칸"""
    at, el, kw = {}, {}, ""
    for l in open(path, encoding="utf-8", errors="replace"):
        l = l.rstrip("\n")
        if l[:1] == "*":
            kw = l.split()[0].upper()
        elif l[:1] == "$" or not l.strip():
            continue
        elif kw == "*NODE":
            at[int(l[:8])] = tuple(float(l[8 + 16 * i:24 + 16 * i]) for i in range(3))
        elif kw.startswith("*ELEMENT_S"):
            v = [int(l[i:i + 8]) for i in range(0, len(l), 8) if l[i:i + 8].strip()]
            el[v[0]] = v[2:]
    return at, el


def initial(paths, want):
    """{요소: [값 줄(실수들)]} — want 카드. 여러 파일(덱 · dynain)을 본다"""
    out, kw, eid = {}, "", None
    for p in paths:
        if not os.path.exists(p):
            continue
        left = 0
        for l in open(p, encoding="utf-8", errors="replace"):
            if l[:1] == "*":
                kw, left = l.split()[0].upper(), 0
            elif l[:1] == "$" or not l.strip() or not kw.startswith(want):
                continue
            elif left == 0:
                eid, left = int(l[:10]), max(1, int(l[10:18 if "STRAIN" in want else 20]))
                if want.endswith("SHELL"):
                    left *= int(l[20:30])
            else:
                out.setdefault(eid, []).append([float(l[i:i + 10]) for i in range(0, len(l.rstrip("\n")), 10) if l[i:i + 10].strip()])
                left -= 1
    return out


def hooke(e):
    lam, mu = E * NU / ((1 + NU) * (1 - 2 * NU)), E / (2 * (1 + NU))
    return [lam * sum(e) + 2 * mu * x for x in e]


def size(at, nodes):
    P = [at[n] for n in nodes]
    return [max(p[a] for p in P) - min(p[a] for p in P) for a in range(3)]


def close(a, b, rel=2e-3):
    top = max(map(abs, list(a) + list(b)))
    return top > 0 and all(abs(x - y) <= rel * top for x, y in zip(a, b))


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="sign_")
    put = lambda f, t: open(os.path.join(d, f), "w", newline="\n").write(t)
    P = lambda f: os.path.join(d, f)
    mat = "material:\n  E: 210000.0\n  nu: 0.3\n"
    try:
        put("m.k", brick(2, 2, 2, 1.0, 1.0, 1.0))
        at0, el0 = read(P("m.k"))
        for eps in ((-0.01, 0.0, 0.0), (0.01, 0.0, 0.0), (0.0, 0.0, -0.02), (-0.004, 0.006, -0.01), (-0.01, -0.01, -0.01)):
            word = "eps %s" % (eps,)
            axes = "".join("    eps_%s: %s\n" % (a, v) for a, v in zip("xyz", eps))
            for how in ("단독", "assemble", "단독 strain_mode"):
                for f in ("o.k", "o.dynain"):
                    if os.path.exists(P(f)):
                        os.remove(P(f))
                if how == "assemble":
                    put("c.yaml", "base_model: m.k\noutput: o\n" + mat + "operations:\n  - type: squeeze\n    target_pid: 1\n" + axes)
                    rc, out = run(b, d, "assemble", "c.yaml")
                else:
                    put("c.yaml", ("strain_mode: true\n" if "strain" in how else mat) + "parts:\n  - pid: 1\n" + axes)
                    rc, out = run(b, d, "squeeze", "m.k", "c.yaml", "o")
                if not check("%s · %s — rc 0" % (word, how), rc == 0 and os.path.exists(P("o.k")), out):
                    continue
                at, _ = read(P("o.k"))
                kind = "*INITIAL_STRAIN_SOLID" if "strain" in how else "*INITIAL_STRESS_SOLID"
                got, bad = initial([P("o.k"), P("o.dynain")], kind), []
                for e, ns in el0.items():
                    s0, s1 = size(at0, ns), size(at, ns)
                    real = [y / x - 1.0 for x, y in zip(s0, s1)]   # 산출의 형상에서 잰 변형률
                    want = real if "strain" in how else hooke(real)
                    if e not in got or not close(got[e][0][:3], want):
                        bad.append((e, got.get(e), want))
                check("★%s %s · %s — 적힌 %s = 산출의 형상에서 잰 %s" % ("N-2" if "strain" in how else "N-1", word, how, *(("변형률",) * 2 if "strain" in how else ("응력", "변형의 응력"))), not bad and len(got) == len(el0), bad[:2])

        # 앞 처리가 새로 지은 요소(refine)도 같은 규칙 — 새 요소의 응력은 그 파트의 변형률에서 나온다
        put("c.yaml", "base_model: m.k\noutput: o\n" + mat + "operations:\n  - type: refine\n    target_pid: 1\n    ratio: 2\n  - type: squeeze\n    target_pid: 1\n    eps_x: -0.01\n    eps_y: 0.0\n    eps_z: 0.0\n")
        rc, out = run(b, d, "assemble", "c.yaml")
        got = initial([P("o.k"), P("o.dynain")], "*INITIAL_STRESS_SOLID") if rc == 0 else {}
        check("★N-1 앞 처리가 새로 지은 요소 — 줄이면 압축이다", rc == 0 and len(got) > 8 and all(close(v[0][:3], hooke([-0.01, 0, 0])) for v in got.values()), (rc, len(got), list(got.items())[:1], out[-300:]))

        shape = "plane: xy\ndirection: \"%s\"\ndepth: 0.4\nr1: 2.0\nr2: 2.0\nbottom_ratio: 1.0\nstress: true\nshape:\n  type: polygon\n  points:\n    - [8, -30]\n    - [40, -30]\n    - [40, 30]\n    - [8, 30]\n"
        for kind, text in (("솔리드 네 층", brick(40, 3, 4, 0.5, 0.5, 0.25)), ("셸", brick(40, 3, 1, 0.5, 0.5, 1.0, shell=True)),
                           ("셸 법선 -z", brick(40, 3, 1, 0.5, 0.5, 1.0, shell=True, down=True))):
            put("p.k", text)
            at0, el0 = read(P("p.k"))
            shell, face = kind.startswith("셸"), -1 if "-z" in kind else 1   # T = +1 은 법선 쪽이다
            card = "*INITIAL_STRESS_SHELL" if shell else "*INITIAL_STRESS_SOLID"
            both = {}
            for how in ("단독", "assemble"):
                for sgn in ("-z", "+z"):
                    for f in ("i.k", "i.dynain"):
                        if os.path.exists(P(f)):
                            os.remove(P(f))
                    keys = "target_pid: 1\n" + shape % sgn
                    put("c.yaml", "model: p.k\noutput: i\n" + mat + keys if how == "단독" else
                        "base_model: p.k\noutput: i\n" + mat + "operations:\n  - type: indent\n" + "".join("    " + l + "\n" for l in keys.splitlines()))
                    rc, out = run(b, d, "indent" if how == "단독" else "assemble", "c.yaml")
                    if not check("%s · %s · %s — rc 0" % (kind, sgn, how), rc == 0 and os.path.exists(P("i.k")), out):
                        continue
                    at, _ = read(P("i.k"))
                    w = {n: at[n][2] - at0[n][2] for n in at0}   # 판의 처짐
                    xs = sorted({round(p[0], 6) for p in at0.values()})
                    line = {x: sum(w[n] for n in w if abs(at0[n][0] - x) < 1e-6) / sum(1 for n in w if abs(at0[n][0] - x) < 1e-6) for x in xs}
                    h = xs[1] - xs[0]
                    curv = {x: (line[xs[i - 1]] - 2 * line[x] + line[xs[i + 1]]) / h ** 2 for i, x in enumerate(xs) if 0 < i < len(xs) - 1}
                    got, wrong, seen = initial([P("i.k"), P("i.dynain")], card), [], 0
                    for e, rows in got.items():
                        cx = sum(at0[n][0] for n in el0[e]) / len(el0[e])
                        near = [curv[x] for x in curv if abs(x - cx) < 0.51 * h]
                        if len(near) < 2 or min(map(abs, near)) < 0.05 or near[0] * near[1] < 0:
                            continue   # 곡률이 작거나 부호가 바뀌는 자리는 견주지 않는다
                        zs = [(face * r[0], r[1]) for r in rows if abs(r[0]) > 0.5] if shell else [(sum(at0[n][2] for n in el0[e]) / 8 - 0.5, rows[0][0])]
                        for z, s in zs:
                            seen += 1
                            if s * (-z * near[0]) <= 0:   # 굽힘 변형률 -z·w'' 와 같은 부호 — w'' > 0 이면 위쪽이 오목해 압축이다
                                wrong.append((e, z, near[0], s))
                    check("★N-3 %s · %s · %s — 오목한 쪽이 압축이다(%d 자리)" % (kind, sgn, how, seen), seen >= 12 and not wrong, (len(wrong), wrong[:3]))
                    both[how, sgn] = got
                if (how, "-z") in both and (how, "+z") in both:
                    A, B = both[how, "-z"], both[how, "+z"]
                    pick = (lambda r: r[1:7]) if shell else (lambda r: r[:6])
                    same = A.keys() == B.keys() and len(A) > 0 and all(abs(x + y) <= 1e-3 * max(1.0, abs(x)) for e in A for r, q in zip(A[e], B[e]) for x, y in zip(pick(r), pick(q)))
                    check("★N-4 %s · %s — + 방향의 응력은 - 방향의 부호를 뒤집은 값이다" % (kind, how), same, (len(A), len(B), list(A.items())[:1], list(B.items())[:1]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%d 항 · 실패 %d" % (N[0], len(FAILS)))
    for f in FAILS:
        print("FAIL", f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
