#!/usr/bin/env python3
# refine 의 자식 요소마다 부호 있는 넓이 · 부피를 재어 모두 부모와 같은 방향이고 합이 부모와 같은지 보는 회귀 시험
"""refine 자식의 방향과 크기 (2026-12-22).

왜 이 시험이 있나.

  QUAD4 1:3 은 변 n3 → n0 의 두 1/3 절점을 바꿔 써, 부모 하나의 아홉 자식 가운데 왼쪽 세 칸이 틀렸다 — 가운데 것은 제 몸이 꼬인 나비꼴(넓이 0),
  위 · 아래 둘은 넓이가 1.5 배였다. 합은 부모와 같아서 합만 보는 시험은 못 잡았다. TET4 1:2 는 안쪽 팔면체를 나눈 넷 가운데 둘이 음의 부피였다.
  둘 다 rc 0 이었다.

무엇을 보나 — 요소 꼴(사각 · 비틀린 사각 · 거꾸로 감은 사각 · 삼각 · 육면체 · 사면체 · 두께 셸) × ratio 2 · 3 마다
  A. 자식 수  B. 자식마다 부호가 부모와 같고 코너 야코비안(사각은 코너 외적)도 모두 양수  C. 크기의 합 = 부모
  D. 곧은 부모(평행사변형 · 평행육면체 · 사면체)면 자식 크기가 모두 같다(1/4 · 1/9 · 1/8 · 1/27)  E. 같은 자리의 절점이 둘 없다

usage: test_refine_child_orientation.py <KooRemapper 바이너리>
"""
import math
import os
import shutil
import subprocess
import sys
import tempfile

FAILS = []


def check(name, ok, detail=""):
    print("  %-92s %s" % (name, "OK" if ok else "FAIL"))
    if not ok:
        FAILS.append("%s   %s" % (name, detail))


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


SG = [(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1), (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]


def hexa(X):
    """(부피, 코너 야코비안의 최소)."""
    def jac(r, s, t):
        d = [[0.0] * 3 for _ in range(3)]
        for (a, b, c), x in zip(SG, X):
            g = (a * (1 + b * s) * (1 + c * t) / 8, b * (1 + a * r) * (1 + c * t) / 8, c * (1 + a * r) * (1 + b * s) / 8)
            for i in range(3):
                for k in range(3):
                    d[i][k] += g[i] * x[k]
        return dot(d[0], cross(d[1], d[2]))
    g = 1 / math.sqrt(3)
    return sum(jac(r, s, t) for r in (-g, g) for s in (-g, g) for t in (-g, g)), min(jac(*q) for q in SG)


def size(kind, N, e, n):
    """(부호 있는 크기, 가장 나쁜 코너) — 셸은 법선 n 쪽이 양수."""
    X = [N[i] for i in e if i]
    if kind == "SHELL":
        if len(e) < 4 or e[3] in (0, e[2]):
            a = dot(cross(sub(X[1], X[0]), sub(X[2], X[0])), n) / 2
            return a, a
        a = dot(cross(sub(X[2], X[0]), sub(X[3], X[1])), n) / 2
        return a, min(dot(cross(sub(X[(i + 1) % 4], X[i]), sub(X[(i + 3) % 4], X[i])), n) for i in range(4))
    if len(set(e)) == 4:
        v = dot(sub(X[1], X[0]), cross(sub(X[2], X[0]), sub(X[3], X[0]))) / 6
        return v, v
    return hexa(X[:8])


# 이름: (키워드, 절점, 요소, 셸 법선, 곧은 부모인가, {ratio: 부모마다 자식 수})
CASES = {
    "사각": ("SHELL", [(0, 0, 0), (3, 0, 0), (3, 2, 0), (0, 2, 0)], [(1, 2, 3, 4)], (0, 0, 1), True, {2: 4, 3: 9}),
    "비틀린 사각": ("SHELL", [(0, 0, 0), (3, .3, 0), (3.4, 2.5, .2), (-.2, 2, 0)], [(1, 2, 3, 4)], (0, 0, 1), False, {2: 4, 3: 9}),
    "거꾸로 감은 사각": ("SHELL", [(0, 0, 0), (3, 0, 0), (3, 2, 0), (0, 2, 0)], [(4, 3, 2, 1)], (0, 0, -1), True, {2: 4, 3: 9}),
    "이웃한 사각 둘": ("SHELL", [(0, 0, 0), (3, 0, 0), (3, 2, 0), (0, 2, 0), (6, 0, 0), (6, 2, 0)], [(1, 2, 3, 4), (3, 2, 5, 6)], (0, 0, 1), True, {2: 4, 3: 9}),
    "삼각": ("SHELL", [(0, 0, 0), (3, 0, 0), (0, 2, 0)], [(1, 2, 3, 3)], (0, 0, 1), True, {2: 4, 3: 9}),
    "육면체": ("SOLID", [(0, 0, 0), (1, 0, 0), (1.2, 1, 0), (.2, 1, 0), (0, .1, 1), (1, .1, 1), (1.2, 1.1, 1), (.2, 1.1, 1)],
            [(1, 2, 3, 4, 5, 6, 7, 8)], None, True, {2: 8, 3: 27}),
    "사면체": ("SOLID", [(0, 0, 0), (1, 0, 0), (0, 1, 0), (.3, .2, 1)], [(1, 2, 3, 4, 4, 4, 4, 4)], None, True, {2: 8}),
    "이웃한 사면체 둘": ("SOLID", [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 1)],
                 [(1, 2, 3, 4, 4, 4, 4, 4), (2, 5, 3, 4, 4, 4, 4, 4)], None, False, {2: 8}),
    "두께 셸": ("TSHELL", [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, .2), (1, 0, .2), (1, 1, .2), (0, 1, .2)],
             [(1, 2, 3, 4, 5, 6, 7, 8)], None, True, {2: 8, 3: 27}),
}


def deck(kind, N, E):
    L = ["*KEYWORD", "*NODE"] + ["%8d%16.8f%16.8f%16.8f" % ((i + 1,) + tuple(p)) for i, p in enumerate(N)]
    L += ["*ELEMENT_" + kind] + ["%8d%8d" % (i + 1, 1) + "".join("%8d" % v for v in e) for i, e in enumerate(E)]
    L += ["*PART", "p", "%10d%10d%10d" % (1, 1, 1), "*SECTION_" + kind, "%10d%10d" % (1, 2 if kind == "SHELL" else 1)]
    if kind == "SHELL":
        L += ["%10.1f" % 1.0 * 4]
    return "\n".join(L + ["*MAT_ELASTIC", "         1  7.85E-9   210000.       0.3", "*END", ""])


def read(path):
    N, E, k = {}, [], ""
    for ln in open(path, encoding="utf-8", errors="replace"):
        ln = ln.rstrip("\n")
        if ln[:1] == "*":
            k = ln.split()[0]
        elif not ln.strip() or ln[0] == "$":
            continue
        elif k == "*NODE":
            N[int(ln[:8])] = tuple(float(ln[8 + 16 * i:24 + 16 * i] or 0) for i in range(3))
        elif k.startswith("*ELEMENT_"):
            E.append([int(ln[i:i + 8]) for i in range(16, len(ln), 8) if ln[i:i + 8].strip()])
    return N, E


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="refori_")
    try:
        for name, (kind, N, E, n, straight, counts) in CASES.items():
            for ratio, per in counts.items():
                open(os.path.join(d, "m.k"), "w").write(deck(kind, N, E))
                open(os.path.join(d, "r.yaml"), "w").write("base_model: m.k\noutput: o\noperations:\n  - type: refine\n    ratio: %d\n" % ratio)
                p = subprocess.run([binary, "refine", "r.yaml"], cwd=d, capture_output=True, text=True, timeout=300)
                tag = "%s 1:%d" % (name, ratio)
                if p.returncode != 0 or not os.path.exists(os.path.join(d, "o.k")):
                    check(tag + " — rc 0 · 산출", False, p.stdout[-300:])
                    continue
                N1, E1 = read(os.path.join(d, "o.k"))
                os.remove(os.path.join(d, "o.k"))
                parent = [size(kind, dict(enumerate(N, 1)), e, n)[0] for e in E]
                kids = [size(kind, N1, e, n) for e in E1]
                bad = [(e, k) for e, k in zip(E1, kids) if k[0] <= 1e-9 or k[1] < -1e-9]
                check("%s — 자식 %d 개가 모두 부모와 같은 방향(꼬임 · 음의 크기 없음)" % (tag, per * len(E)), len(E1) == per * len(E) and not bad, (len(E1), bad[:3]))
                want = sum(parent)
                check("%s — 크기의 합 = 부모 %.6f" % (tag, want), abs(sum(k[0] for k in kids) - want) < 1e-5 * want, sum(k[0] for k in kids))
                if straight:
                    one = want / len(E1) if E1 else 0
                    check("%s — 자식 크기가 모두 같다" % tag, all(abs(k[0] - one) < 1e-5 * want for k in kids), sorted(round(k[0], 6) for k in kids)[:4])
                seen = {tuple(round(v, 6) for v in x) for x in N1.values()}
                check("%s — 같은 자리의 절점이 둘 없다" % tag, len(seen) == len(N1), (len(seen), len(N1)))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print()
    if FAILS:
        print("--- 실패 %d건 ---" % len(FAILS))
        for f in FAILS:
            print("  " + f)
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
