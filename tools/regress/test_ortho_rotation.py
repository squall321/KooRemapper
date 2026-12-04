#!/usr/bin/env python3
# map · unfold · bend · warpage 가 `_ORTHO` 의 재질 방향(A · D)을 요소의 국소 회전으로 돌리는지 수치로 재는 회귀 시험(2026-12-04)
"""`_ORTHO` A · D — 형상과 함께 돌린다(2026-12-04 · 사용자 결정 「형상과 함께 돌린다」).

왜 이 시험이 있나.

  `*ELEMENT_SOLID_ORTHO` 의 Card 4 · 5 는 재질 축을 정하는 **전역** 벡터 a · d 다(Vol_I *ELEMENT_SOLID Remark 5 — 「The computed axes do
  not depend on the element」). map · bend · unfold · warpage 가 절점만 옮기고 a · d 를 원문 그대로 두어, 굽힌 판의 재질 축이 평판의 전역
  방향에 남았다. 이제 요소마다 변형 전 · 후 요소 틀로 국소 회전 R = T_후 · T_전ᵀ 을 재 a · d 를 R 로 돌린다.

신탁 — 이 시험이 덱 절점 좌표로 요소 틀 · R 을 따로 잰다(요소 틀은 LS-DYNA 가 솔리드 재질 축 AOPT = 0 에 쓰는 절점 1 · 2 · 4 의 틀:
x = n1→n2 · z = x × (n1→n4) · y = z × x — 변형 전 카드의 차례로 고른 세 절점을 같은 번호로 찾는다).
  O-1 ★map(평판 → 호) — 돌린 a · d == R · (원래 a · d)(1e-6) · 변형된 요소 틀에서 a 의 성분이 변형 전 틀에서와 같다(1e-6) · 호 요소라
      실제로 돌았다(a 가 원래와 1° 넘게 다르다) · Card 1 은 원문 그대로
  O-2 ★unfold(호 → 평판) — 같은 셈(펼친 메시는 절점 차례를 다시 늘어놓아도 번호가 같다)
  O-3 ★bend(deform) · ★warpage(deform) — 같은 셈(변형 파트의 `_ORTHO` 요소)
  O-4 d = 0(A1 = BETA — 요소 기준 각)이면 A · D 줄이 원문 그대로(map)
  O-5 warpage prestress(형상을 바꾸지 않는다) — A · D 줄이 원문 그대로

usage: test_ortho_rotation.py <KooRemapper 바이너리>
"""
import importlib.util
import math
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
HERE = os.path.dirname(os.path.abspath(__file__))


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


TV = load("test_variant_elements")


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-500:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


def read(path):
    return open(path, encoding="utf-8", errors="replace").read()


# ── 3×3 셈 ────────────────────────────────────────────────────────────────
def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def unit(a):
    n = math.sqrt(sum(x * x for x in a))
    return [x / n for x in a]


def frame(p1, p2, p4):
    """요소 틀(LS-DYNA AOPT = 0 의 절점 1 · 2 · 4): x = n1→n2 · z = x × (n1→n4) · y = z × x — 행이 축."""
    x = unit([p2[k] - p1[k] for k in range(3)])
    z = unit(cross(x, [p4[k] - p1[k] for k in range(3)]))
    y = cross(z, x)
    return [x, y, z]


def rotation(b, a):
    """변형 전 · 후 절점 1 · 2 · 4 좌표 → R = T_후 · T_전ᵀ(열이 축인 T)."""
    T0, T1 = frame(*b), frame(*a)
    return [[sum(T1[k][r] * T0[k][c] for k in range(3)) for c in range(3)] for r in range(3)]


def apply(R, v):
    return [sum(R[r][c] * v[c] for c in range(3)) for r in range(3)]


def angle(a, b):
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
    c = max(-1.0, min(1.0, sum(x * y for x, y in zip(a, b)) / (na * nb)))
    return math.degrees(math.acos(c))


def triple(l):
    if "," in l:
        return [float(t) for t in l.split(",")[:3]]
    return [float(l[16 * k:16 * k + 16]) for k in range(3)]


def nodes_of(path):
    nd, kw = {}, None
    for l in read(path).split("\n"):
        if l.startswith("*"):
            kw = l.split()[0]
            continue
        if kw == "*NODE" and l.strip() and not l.startswith("$"):
            nd[int(l[:8])] = [float(l[8 + 16 * q:24 + 16 * q]) for q in range(3)]
    return nd


def ortho_cards(path):
    """EID → (Card 1, 절점 줄, A 줄, D 줄) — *ELEMENT_SOLID_ORTHO 두 줄 꼴."""
    out, kw, rows = {}, None, []
    for l in read(path).split("\n") + ["*END"]:
        if l.startswith("*"):
            if kw == "*ELEMENT_SOLID_ORTHO":
                for k in range(0, len(rows) - 3, 4):
                    out[int(rows[k][:8])] = tuple(rows[k:k + 4])
            kw, rows = l.split()[0], []
            continue
        if kw == "*ELEMENT_SOLID_ORTHO" and l.strip() and not l.startswith("$"):
            rows.append(l.rstrip())
    return out


def judge(tag, before_k, after_k, n_want):
    """O-x 신탁 — 전 덱 · 후 덱의 ORTHO 카드와 절점으로."""
    nb, na = nodes_of(before_k), nodes_of(after_k)
    cb, ca = ortho_cards(before_k), ortho_cards(after_k)
    bad, turned, frames = [], 0, []
    for eid, (c1, nl, al, dl) in cb.items():
        if eid not in ca:
            bad.append((eid, "없음"))
            continue
        ids = [int(nl[k:k + 8]) for k in range(0, 64, 8)]
        pick = (ids[0], ids[1], ids[3])   # 변형 전 카드의 절점 1 · 2 · 4
        R = rotation([nb[n] for n in pick], [na[n] for n in pick])
        a0, d0, a1, d1 = triple(al), triple(dl), triple(ca[eid][2]), triple(ca[eid][3])
        ra, rd = apply(R, a0), apply(R, d0)
        err = max(max(abs(p - q) for p, q in zip(ra, a1)), max(abs(p - q) for p, q in zip(rd, d1)))
        if err > 1e-6:
            bad.append((eid, round(err, 9), a1, ra))
        if angle(a0, a1) > 1.0:
            turned += 1
        # 요소 틀에서의 성분 — 변형 전 틀에서 a 의 성분 == 변형 후 틀에서 돌린 a 의 성분
        T0, T1 = frame(*[nb[n] for n in pick]), frame(*[na[n] for n in pick])
        c0 = [sum(T0[k][q] * a0[q] for q in range(3)) for k in range(3)]
        c1 = [sum(T1[k][q] * a1[q] for q in range(3)) for k in range(3)]
        frames.append(max(abs(p - q) for p, q in zip(c0, c1)))
    check("★%s — 돌린 a · d == R · (원래 a · d)(R = 시험이 덱 절점으로 잰 국소 회전 · 1e-6) · 요소 %d 개" % (tag, len(cb)),
          len(cb) == n_want and not bad, bad[:3])
    check("★%s — 변형된 요소 틀(절점 1 · 2 · 4)에서 a 의 성분이 변형 전 틀에서와 같다(최대 차 %.2g ≤ 1e-6) · 실제로 돌았다(%d 개 > 0)"
          % (tag, max(frames) if frames else -1, turned), frames and max(frames) <= 1e-6 and turned > 0, (frames, turned))
    same = all(ca.get(e, (None,))[0] == c[0] for e, c in cb.items())
    return same


def ortho_flat(binary, d, ortho_d=(0.0, 0.0, 1.0)):
    """generate arc — 평판의 첫 육면체 셋을 _ORTHO(a = x · d 는 인자)로 옮긴 평판 flat_ortho.k."""
    run(binary, d, "generate", "--dim-i", "20", "--dim-j", "5", "arc", "demo")
    L = read(os.path.join(d, "demo_flat_fine.k")).split("\n")
    i = next(k for k, l in enumerate(L) if l.startswith("*ELEMENT_SOLID"))
    data, j = [], i + 1
    while len(data) < 3:
        if L[j].startswith("$") or not L[j].strip():
            j += 1
            continue
        data.append((j, L[j]))
        j += 1
    orth = ["*ELEMENT_SOLID_ORTHO"]
    for _jj, l in data:
        orth += [l[:16], l[16:].rstrip(), "%16.6f%16.6f%16.6f" % (1.0, 0.0, 0.0), "%16.6f%16.6f%16.6f" % tuple(ortho_d)]
    for jj, _ in reversed(data):
        del L[jj]
    end = L.index("*END")
    L[end:end] = orth
    write(os.path.join(d, "flat_ortho.k"), "\n".join(L))
    return orth


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="orot_")
    try:
        print("[O-1 map]")
        d = os.path.join(root, "o1")
        os.makedirs(d)
        orth = ortho_flat(binary, d)
        rc, out = run(binary, d, "map", "demo_bent.k", "flat_ortho.k", "o.k")
        if check("O-1 map — rc 0", rc == 0, out[-300:]):
            same = judge("O-1 map", os.path.join(d, "flat_ortho.k"), os.path.join(d, "o.k"), 3)
            check("O-1 Card 1 은 원문 그대로", same)

        print("[O-2 unfold]")
        d = os.path.join(root, "o2")
        os.makedirs(d)
        run(binary, d, "generate", "--dim-i", "20", "--dim-j", "5", "arc", "demo")
        L = read(os.path.join(d, "demo_bent.k")).split("\n")
        i = next(k for k, l in enumerate(L) if l.startswith("*ELEMENT_SOLID"))
        data, j = [], i + 1
        while len(data) < 3:
            if not L[j].startswith("$") and L[j].strip():
                data.append(j)
            j += 1
        blk = ["*ELEMENT_SOLID_ORTHO"]
        for jj in data:
            t = L[jj].split()
            blk += ["%8d%8d" % (int(t[0]), int(t[1])), "".join("%8d" % int(v) for v in t[2:10]),
                    "%16.6f%16.6f%16.6f" % (0.6, 0.8, 0.0), "%16.6f%16.6f%16.6f" % (0.0, 0.0, 1.0)]
        for jj in reversed(data):
            del L[jj]
        end = L.index("*END")
        L[end:end] = blk
        write(os.path.join(d, "bent_o.k"), "\n".join(L))
        rc, out = run(binary, d, "unfold", "bent_o.k", "flat_o.k")
        if check("O-2 unfold — rc 0", rc == 0, out[-300:]):
            judge("O-2 unfold", os.path.join(d, "bent_o.k"), os.path.join(d, "flat_o.k"), 3)

        print("[O-3 bend · warpage]")
        d = os.path.join(root, "o3")
        os.makedirs(d)
        write(os.path.join(d, "box.yaml"), TV.BOX)
        run(binary, d, "generate", "box", "box.yaml")
        txt, _cards = TV.with_variants(read(os.path.join(d, "box.k")))
        write(os.path.join(d, "m.k"), txt)
        write(os.path.join(d, "b.yaml"), "base_model: m.k\noutput: b\nmaterial:\n  E: 210000\n  nu: 0.3\noperations:\n  - type: bend\n"
                                         "    target_pid: 902\n    plane: xy\n    mode: deform\n    source: formula\n"
                                         "    expression: \"0.8 * sin(pi*x1/L1)\"\n")
        rc, out = run(binary, d, "bend", "b.yaml")
        if check("O-3 bend(deform) — rc 0", rc == 0, out[-300:]):
            judge("O-3 bend", os.path.join(d, "m.k"), os.path.join(d, "b.k"), 2)
        write(os.path.join(d, "warp.dat"), "0 10 40 90 160\n0 10 40 90 160\n0 10 40 90 160\n0 10 40 90 160\n0 10 40 90 160\n")
        for mode in ("deform", "prestress"):
            write(os.path.join(d, "w.yaml"), "base_model: m.k\noutput: w%s\nmaterial:\n  E: 210000\n  nu: 0.3\noperations:\n  - type: warpage\n"
                                             "    target_pid: 902\n    dat_file: warp.dat\n    plane: xy\n    deflection_axis: +z\n    unit: um\n"
                                             "    mode: %s\n    morph_factor: 2000\n" % (mode, mode))
            rc, out = run(binary, d, "warpage", "w.yaml")
            ok = check("O-3 warpage(%s) — rc 0" % mode, rc == 0, out[-300:])
            if ok and mode == "deform":
                judge("O-3 warpage", os.path.join(d, "m.k"), os.path.join(d, "wdeform.k"), 2)
            elif ok:
                same = ortho_cards(os.path.join(d, "m.k")) == ortho_cards(os.path.join(d, "wprestress.k"))
                check("O-5 warpage prestress(형상 그대로) — ORTHO 카드(A · D 줄까지) 원문 그대로", same)

        print("[O-4 d = 0 — A1 = BETA]")
        d = os.path.join(root, "o4")
        os.makedirs(d)
        orth = ortho_flat(binary, d, ortho_d=(0.0, 0.0, 0.0))
        rc, out = run(binary, d, "map", "demo_bent.k", "flat_ortho.k", "o.k")
        o = read(os.path.join(d, "o.k")) if rc == 0 else ""
        check("O-4 map — d 가 영벡터인 ORTHO 카드(A1 = BETA 각)는 A · D 줄까지 원문 그대로", rc == 0 and "\n".join(orth[1:]) in o, out[-300:])
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL — %d 항 실패 / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f)
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
