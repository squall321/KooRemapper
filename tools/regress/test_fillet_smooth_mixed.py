#!/usr/bin/env python3
# fillet 의 매끄럽게(smooth_iter)가 쐐기 · 사면체의 안쪽 절점도 옮기고, 옮기면 뒤집히는 자리는 두는지 잰다
"""**섞인 파트의 매끄럽게** (2026-12-23).

왜 이 시험이 있나.

  fillet 은 겉 모서리를 둥글린 뒤 파트의 안쪽 절점을 이웃 절점의 가운데로 옮긴다(smooth_iter 번). 예전엔 육면체만 세어, 쐐기 · 사면체와 맞닿은 몸 안의 면을
  겉면으로 보고 그 절점을 붙들었고 쐐기 · 사면체 쪽 안쪽 절점은 하나도 옮기지 않았다(쐐기뿐인 파트는 아무 일도 하지 않았다).

  신탁은 고정점이다 — 많이 돌리면 옮길 수 있는 절점은 저마다 요소의 모서리로 이어진 이웃의 평균 자리에 있다.

usage: test_fillet_smooth_mixed.py <KooRemapper 바이너리>
"""
import itertools
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N, SIZE = [], [0], 4
TETS = ((0, 1, 2, 6), (0, 2, 3, 6), (0, 3, 7, 6), (0, 7, 4, 6), (0, 4, 5, 6), (0, 5, 1, 6))
EDGES = ((0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7))


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:600]))


def nid(x, y, z):
    return 1 + x + (SIZE + 1) * (y + (SIZE + 1) * z)


def grid(kind):
    """안쪽 절점을 흔든 정육면체(4 x 4 x 4 칸) — kind(x) 가 그 줄의 꼴(S 육면체 · W 선 쐐기 · V 사면체)"""
    rnd, xyz, el = random.Random(7), {}, []
    for z, y, x in itertools.product(range(SIZE + 1), repeat=3):
        inside = all(0 < v < SIZE for v in (x, y, z))
        xyz[nid(x, y, z)] = tuple(v + (rnd.uniform(-0.2, 0.2) if inside else 0.0) for v in (x, y, z))
    for z, y, x in itertools.product(range(SIZE), repeat=3):
        q = [nid(x + a, y + b, z + c) for c in (0, 1) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]
        a, b, c, d, e, f, g, h = q
        k = kind(x)
        el += [tuple(q)] if k == "S" else [(a, b, c, c, e, f, g, g), (a, c, d, d, e, g, h, h)] if k == "W" else [tuple(q[i] for i in t) + (q[t[3]],) * 4 for t in TETS]
    return xyz, el


def text(xyz, el):
    o = ["*KEYWORD", "*NODE"] + ["%8d%16.8f%16.8f%16.8f" % ((k,) + v) for k, v in sorted(xyz.items())] + ["*ELEMENT_SOLID"]
    o += ["%8d%8d" % (i + 1, 1) + "".join("%8d" % v for v in e) for i, e in enumerate(el)]
    return "\n".join(o + ["*PART", "p", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SOLID", "%10d%10d" % (1, 1), "*MAT_ELASTIC", "%10d%10s%10s%10s" % (1, "7.85e-9", "2.1e5", "0.3"), "*END"]) + "\n"


def nodes(path):
    out, kw = {}, ""
    if os.path.exists(path):
        for l in open(path):
            if l[:1] == "*":
                kw = l.split()[0]
            elif kw == "*NODE" and l[:1] != "$" and l.strip():
                out[int(l[:8])] = tuple(float(l[8 + 16 * i:24 + 16 * i]) for i in range(3))
    return out


def off(xyz, el, n):
    """절점 n 이 요소의 모서리로 이어진 이웃의 평균 자리에서 떨어진 거리"""
    near = set()
    for e in el:
        for a, b in EDGES:
            if n in (e[a], e[b]) and e[a] != e[b]:
                near.add(e[b] if e[a] == n else e[a])
    return max(abs(xyz[n][i] - sum(xyz[k][i] for k in near) / len(near)) for i in range(3))


def tetvol(xyz, t):
    a, b, c, d = (xyz[k] for k in t[:4])
    u, v, w = ([p[i] - a[i] for i in range(3)] for p in (b, c, d))
    return (u[0] * (v[1] * w[2] - v[2] * w[1]) - u[1] * (v[0] * w[2] - v[2] * w[0]) + u[2] * (v[0] * w[1] - v[1] * w[0])) / 6


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="fsm_")
    o = os.path.join(d, "o.k")

    def run(xyz, el, it):
        if os.path.exists(o):
            os.remove(o)
        open(os.path.join(d, "m.k"), "w").write(text(xyz, el))
        open(os.path.join(d, "c.yaml"), "w").write("base_model: m.k\noutput: o.k\noperations:\n  - type: fillet\n    target_pid: 1\n    radius: 0.05\n    smooth_iter: %d\n" % it)
        p = subprocess.run([b, "assemble", "c.yaml"], capture_output=True, text=True, timeout=300, cwd=d, encoding="utf-8", errors="replace")
        return p.returncode, p.stdout + p.stderr, nodes(o)

    try:
        inside = [nid(x, y, z) for x, y, z in itertools.product(range(1, SIZE), repeat=3)]
        wall = {nid(SIZE // 2, y, z) for y, z in itertools.product(range(1, SIZE), repeat=2)}     # 육면체의 사각 면과 사면체의 삼각 면 둘이 만난다
        for name, kind, held in (("육면체뿐", lambda x: "S", set()), ("육면체 절반 · 쐐기 절반", lambda x: "SW"[x >= SIZE // 2], set()), ("쐐기뿐", lambda x: "W", set()),
                                 ("육면체 절반 · 사면체 절반", lambda x: "SV"[x >= SIZE // 2], wall)):
            xyz, el = grid(kind)
            rc, out, got = run(xyz, el, 400)
            far = max(off(got, el, n) for n in inside if n not in held) if got else None
            still = max([max(abs(p - q) for p, q in zip(xyz[n], got[n])) for n in held] or [0.0]) if got else None
            check("A %s — 안쪽 절점 %d 개가 이웃의 평균 자리에 있다" % (name, len(inside) - len(held)), rc == 0 and got and far < 1e-4 and still < 1e-6, (rc, far, still, out[-300:]))
            if held:
                check("A %s — 면이 맞지 않는 경계의 절점 9 개는 그대로 · 사면체가 뒤집히지 않는다" % name, got and still < 1e-6 and min(tetvol(got, e) for e in el if len(set(e)) == 4) > 0, (rc, still))
        xyz, el = grid(lambda x: "V")
        rc, out, got = run(xyz, el, 10)
        check("B 사면체뿐인 파트는 예전 그대로 옮기지 않는다", rc == 0 and got and max(max(abs(p - q) for p, q in zip(xyz[n], got[n])) for n in xyz) < 1e-6, (rc, out[-300:]))

        # 오목한 몸 — 가운데 절점(0, 0.5, 0)을 이웃의 평균(0, 2.25, 0)으로 옮기면 사면체가 뒤집힌다
        V = [(0.0, 0.0), (4.0, 4.0), (0.0, 1.0), (-4.0, 4.0)]
        xyz = {1: (0.0, 0.5, 0.0)}
        xyz.update({2 + i + 4 * k: (x, y, z) for k, z in enumerate((-1.0, 1.0)) for i, (x, y) in enumerate(V)})
        lo, hi = [2, 3, 4, 5], [6, 7, 8, 9]
        skin = [(lo[i], lo[(i + 1) % 4], hi[(i + 1) % 4]) for i in range(4)] + [(lo[i], hi[(i + 1) % 4], hi[i]) for i in range(4)]
        skin += [(lo[0], lo[2], lo[1]), (lo[0], lo[3], lo[2]), (hi[0], hi[1], hi[2]), (hi[0], hi[2], hi[3])]
        el = []
        for f in skin:
            t = f + (1,)
            el.append((t if tetvol(xyz, t) > 0 else (f[0], f[2], f[1], 1)) + (1,) * 4)
        cube = {20 + i: (x + 20.0, y, z) for i, (x, y, z) in enumerate([(a, c, e) for e in (0.0, 1.0) for a, c in ((0, 0), (1, 0), (1, 1), (0, 1))])}
        xyz.update(cube)
        rc, out, got = run(xyz, el + [tuple(sorted(cube))], 5)
        check("C 옮기면 사면체가 뒤집히는 절점은 그 자리에 둔다 — 모두 양의 부피", rc == 0 and got and got[1] == xyz[1] and min(tetvol(got, e) for e in el) > 0, (rc, got.get(1), out[-300:]))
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
