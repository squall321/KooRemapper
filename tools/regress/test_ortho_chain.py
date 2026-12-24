#!/usr/bin/env python3
# 한 assemble 에서 단계를 이을 때 옵션 요소에 딸린 값(_ORTHO 의 A · D · _DOF 의 NS · 셸 두께 …)이 두 걸음과 같고 요소를 따라가는지 재는 회귀 시험(2026-12-23)
"""**옵션 요소에 딸린 값 × 단계 잇기** (2026-12-23).

왜 이 시험이 있나.

  `*ELEMENT_SOLID_ORTHO` 의 A · D 는 전역 벡터라 옮기는 op 이 요소의 국소 회전으로 돌린다. 그 돌린 값이 읽은 메시의 덧카드에 적혀 있었다.
    · 옮긴 뒤 strip 이 메시 카드를 지우면 메시를 다시 읽어 돌린 A · D 가 원문으로 돌아갔다(rc 0 · 두 걸음은 돌린 값)
    · refine · split 이 더한 자식은 그 메시에 없어, 뒤에 옮겨도 A · D 가 돌지 않았다(rc 0)
    · 20 · 10 절점으로 올린 `_ORTHO` · `_DOF` 요소의 disconnect full 은 한 번에는 20 절점 카드 그대로 나뉘지 않았고, 덱에 2차로 적힌 것은 맨
      *ELEMENT_SOLID 로 나가 A · D · NS 를 잃었다(둘 다 rc 0)
  이제 지금의 A · D 는 한 표(ModelAssembler::orthoNow_)에 살고, 새 요소는 부모의 지금 값을 물려받아 저마다 돈다.

신탁 — 요소 틀(절점 1 · 2 · 4: x = n1→n2 · z = x × (n1→n4) · y = z × x)에서 잰 A · D 의 성분은 옮기기 전후로 같다(부모의 성분은 덱에서, 자식의 성분은
옮기지 않은 산출에서 이 시험이 따로 잰다).
  A 옮기고 strip — squeeze · bend · warpage · indent × 지우는 카드 둘. 돌린 값이 남는다 · 두 걸음과 같다 · 안 옮긴 파트의 원문은 그대로
  B 쪼개고 옮긴다 — refine · split × squeeze · bend · indent × 육면체 · 사면체 · 쐐기. 자식마다 돈다
  C 옮기고 쪼개고 또 옮긴다 — 자식은 부모의 돌린 값에서 이어 돈다 · 쪼갠 것을 또 쪼개도 같다 · 가운데 strip 이 들어도 같다
  D 올리고(hex20 · tet10 · elform 23) disconnect full — 한 번에와 두 걸음 모두 여덟 절점 `_ORTHO` · `_DOF` 카드로 나뉘고 A · D · NS 가 남는다
  E 뒤집힌 자식을 fillet 이 사면체로 나눈다 — 사면체도 부모의 돌린 값을 받는다
  F fillet 의 `_TET4TOTET10` 자식 뒤의 strip — 자식의 키워드가 그대로다
  G 딸린 값이 요소 틀 · 절점 기준인 카드(셸 _THICKNESS · _BETA · _MCID · 두께 셸 _BETA · 솔리드 _DOF)는 같은 차례에서 두 걸음과 같다

usage: test_ortho_chain.py <KooRemapper 바이너리>
"""
import itertools
import math
import os
import re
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
        FAILS.append("%s   %s" % (name, str(detail).strip()[:600]))


I8 = lambda *v: "".join("%8d" % x for x in v)
I10 = lambda *v: "".join("%10s" % x for x in v)
R16 = lambda *v: "".join("%16.8f" % x for x in v)
HEX, TET, WEDGE, INV, DOF, THK, BET, MCI, TSH, PLAIN, CONV = 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11
ORIGIN = {p: 20.0 * p for p in range(1, 12)}


def deck(h8=False):
    """파트마다 20 mm 떨어진 상자(3 x 2 x 2 · 셸은 4 x 2 판). A · D 는 요소마다 다르다"""
    nodes, L, eid = [], [], 0

    def box(o, n):
        ids = {}
        for k, j, i in itertools.product(range(n[2] + 1), range(n[1] + 1), range(n[0] + 1)):
            nodes.append((o + i, j + 0.15 * i, k + 0.1 * i))   # 조금 기운 상자 — 축마다 다른 squeeze 도 요소를 돌린다
            ids[i, j, k] = len(nodes)
        return ids

    def hexes(ids, n):
        for k, j, i in itertools.product(range(n[2]), range(n[1]), range(n[0])):
            yield [ids[i + a, j + b, k + c] for c in (0, 1) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]

    def solid(kw, pid, conns, extra):
        nonlocal eid
        L.append(kw)
        for c in conns:
            eid += 1
            L.extend([I8(eid, pid), I8(*c)] + extra(eid))

    def ad(e):
        t = 0.2 + 0.1 * (e % 7)
        return [R16(math.cos(t), math.sin(t), 0.1), R16(-math.sin(t), math.cos(t), 0.0)]

    n = (3, 2, 2)
    solid("*ELEMENT_SOLID_ORTHO", HEX, hexes(box(ORIGIN[HEX], n), n), ad)
    solid("*ELEMENT_SOLID_ORTHO", TET, [[c[a], c[b], c[d], c[6]] + [c[6]] * 4 for c in hexes(box(ORIGIN[TET], (2, 1, 1)), (2, 1, 1))
                                        for a, b, d in ((0, 1, 2), (0, 2, 3), (0, 3, 7), (0, 7, 4), (0, 4, 5), (0, 5, 1))], ad)
    solid("*ELEMENT_SOLID_ORTHO", WEDGE, [w for c in hexes(box(ORIGIN[WEDGE], n), n)
                                          for w in ([c[0], c[1], c[5], c[4], c[3], c[3], c[7], c[7]], [c[1], c[2], c[6], c[5], c[3], c[3], c[7], c[7]])], ad)
    inv = list(hexes(box(ORIGIN[INV], n), n))
    inv[0] = inv[0][4:] + inv[0][:4]   # 뒤집힌 육면체 하나 — 쪼갠 자식도 뒤집힌다(E)
    solid("*ELEMENT_SOLID_ORTHO", INV, inv, ad)
    solid("*ELEMENT_SOLID_DOF", DOF, hexes(box(ORIGIN[DOF], n), n), lambda e: [" " * 16 + I8(*[90000 + e] * 8)])
    if h8:
        c = list(hexes(box(ORIGIN[CONV], n), n))
        c[0] = c[0][4:] + c[0][:4]
        solid("*ELEMENT_SOLID_H8TOH20", CONV, c, lambda e: [])
    for pid, kw, ex in ((THK, "*ELEMENT_SHELL_THICKNESS", lambda e: R16(0.1, 0.11, 0.12, 0.1 + e % 5 * 0.01)),
                        (BET, "*ELEMENT_SHELL_BETA", lambda e: R16(0.1, 0.1, 0.1, 0.1, 10.0 + e % 5)),
                        (MCI, "*ELEMENT_SHELL_MCID", lambda e: R16(0.1, 0.1, 0.1, 0.1) + "%16d" % 7)):
        ids = box(ORIGIN[pid], (4, 2, 0))
        L.append(kw)
        for j, i in itertools.product(range(2), range(4)):
            eid += 1
            L.extend([I8(eid, pid, ids[i, j, 0], ids[i + 1, j, 0], ids[i + 1, j + 1, 0], ids[i, j + 1, 0]), ex(eid)])
    L.append("*ELEMENT_TSHELL_BETA")
    for c in hexes(box(ORIGIN[TSH], (4, 2, 1)), (4, 2, 1)):
        eid += 1
        L.extend([I8(eid, TSH, *c), R16(0, 0, 0, 0, 5.0 + eid % 5)])
    L.append("*ELEMENT_SOLID")
    for c in hexes(box(ORIGIN[PLAIN], n), n):
        eid += 1
        L.append(I8(eid, PLAIN, *c))
    for p in range(1, 12 if h8 else 11):
        shell = p in (THK, BET, MCI)
        L += ["*PART", "p%d" % p, I10(p, p, p)]
        L += ["*SECTION_SHELL", I10(p, 2), I10(*["0.1"] * 4)] if shell else ["*SECTION_TSHELL", I10(p, 1)] if p == TSH else ["*SECTION_SOLID", I10(p, 23 if p == CONV else 1)]
        L += ["*MAT_ELASTIC", I10(p, "7.85e-9", "1000.0", "0.3")]
    L += ["*MAT_NULL", I10(77, "1.0e-9"), "*SECTION_BEAM", I10(88, 1), I10("1.0"), "*DEFINE_COORDINATE_SYSTEM", I10(7, 0, 0, 0, 1, 0, 0), I10(0, 1, 0), "*END"]
    return "\n".join(["*KEYWORD", "*NODE"] + ["%8d%s" % (i + 1, R16(*p)) for i, p in enumerate(nodes)] + L) + "\n"


MOVE = {
    "squeeze": lambda p: "  - type: squeeze\n    target_pid: %d\n    eps_x: 0.1\n    eps_y: -0.2\n    eps_z: -0.1\n" % p,
    "bend": lambda p: "  - type: bend\n    target_pid: %d\n    plane: xy\n    mode: deform\n    source: formula\n    expression: \"0.05*x1*x1+0.02*x2\"\n" % p,
    "warpage": lambda p: "  - type: warpage\n    target_pid: %d\n    dat_file: w.dat\n    plane: xy\n    unit: mm\n    deflection_axis: +z\n    mode: deform\n" % p,
    "indent": lambda p: "  - type: indent\n    target_pid: %d\n    plane: xy\n    direction: -z\n    depth: 0.3\n    r1: 0.5\n    r2: 0.4\n    stress: false\n    shape:\n"
                        "      type: polygon\n      points:\n        - [%g, 0.2]\n        - [%g, 0.2]\n        - [%g, 1.8]\n        - [%g, 1.8]\n"
                        % ((p,) + tuple(ORIGIN[p] + d for d in (0.5, 1.5, 1.5, 0.5))),
}
CUT = {
    "refine": lambda p: "  - type: refine\n    target_pid: %d\n    ratio: 2\n" % p,
    "split": lambda p: "  - type: split\n    target_pid: %d\n    divisions: 2\n    direction: z\n" % p,
}
UP = {
    "hex20": lambda p: "  - type: hex20\n    target_pid: %d\n" % p,
    "tet10": lambda p: "  - type: tet10\n    target_pid: %d\n" % p,
    "elform 23": lambda p: "  - type: elform\n    target_pid: %d\n    target_elform: 23\n" % p,
}
FULL = lambda p: "  - type: disconnect\n    target_pid: %d\n    mode: full\n" % p
FILLET = lambda p: "  - type: fillet\n    target_pid: %d\n    radius: 0.001\n    smooth_iter: 0\n    fix_jacobian: true\n" % p
STRIP = lambda kw: "  - type: strip\n    keywords: [\"%s\"]\n" % kw


def read(path):
    """(절점, EID → (키워드, PID, 절점들, 덧카드 값들))"""
    nd, el, kw, rows = {}, {}, "", []

    def flush():
        i, opt = 0, kw.split("_")[1:]
        while kw.startswith("*ELEMENT") and i < len(rows):
            f = [int(rows[i][k:k + 8] or 0) for k in range(0, len(rows[i]), 8)]
            i += 1
            c = f[2:]
            while opt[0] == "SOLID" and i < len(rows) and "." not in rows[i] and (not c or len(c) == 10):
                c += [int(rows[i][k:k + 8] or 0) for k in range(0, len(rows[i]), 8)]
                i += 1
            nx = 2 if "ORTHO" in opt else 1 if len(opt) > 1 and opt[1] in ("DOF", "THICKNESS", "BETA", "MCID") else 0
            ex = [tuple(round(float(x), 6) + 0.0 for x in l.split()) for l in rows[i:i + nx]]
            i += nx
            el.setdefault(f[0], []).append((kw, f[1], tuple(c), ex))

    for l in open(path, encoding="utf-8", errors="replace"):
        l = l.rstrip()
        if l[:1] == "*":
            flush()
            kw, rows = l.split()[0], []
        elif l and l[0] != "$":
            if kw == "*NODE":
                nd[int(l[:8])] = [float(l[8 + 16 * k:24 + 16 * k]) for k in range(3)]
            elif kw.startswith("*ELEMENT"):
                rows.append(l)
    return nd, el


def sub(a, b): return [x - y for x, y in zip(a, b)]
def dot(a, b): return sum(x * y for x, y in zip(a, b))
def cross(a, b): return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
def unit(a): return [x / math.sqrt(dot(a, a)) for x in a]


def local(nd, c, v):
    """벡터 v 를 요소 틀(절점 1 · 2 · 4)에서 잰 성분"""
    x = unit(sub(nd[c[1]], nd[c[0]]))
    z = unit(cross(x, sub(nd[c[3]], nd[c[0]])))
    return [dot(v, a) for a in (x, cross(z, x), z)]


def worst(ref, out, pid, kw="*ELEMENT_SOLID_ORTHO", parent=None):
    """(요소 수, 요소 틀에서 잰 A · D 성분의 가장 큰 어긋남, 원문과의 가장 큰 차) — ref 는 옮기지 않은 덱(자식이면 parent 의 성분을 쓴다)"""
    (nr, er), (no, eo) = ref, out
    n, bad, turn = 0, 0.0, 0.0
    for e, rows in eo.items():
        if rows[0][1] != pid:
            continue
        n += 1
        if len(rows) != 1 or rows[0][0] != kw or e not in er:
            return n, 9.0, 0.0
        (_, _, c, ex), (_, _, cr, xr) = rows[0], er[e][0]
        for v, w in zip(ex, xr):
            bad = max([bad] + [abs(p - q) for p, q in zip(local(no, c, v), local(nr, cr, w))])
            turn = max([turn] + [abs(p - q) for p, q in zip(v, w)])
    return n, bad, turn


class Box:
    def __init__(self, binary, root):
        self.b, self.root, self.k = binary, root, 0

    def chain(self, ops, src, two=False):
        """ops 를 한 번에(two 면 단계마다 앞 산출을 다음 base_model 로) — (rc, 산출, 출력)"""
        self.k += 1
        d = os.path.join(self.root, "%03d" % self.k)
        os.makedirs(d)
        open(d + "/m.k", "w").write(src)
        open(d + "/w.dat", "w").write("\n".join(" ".join(str(0.05 * (i - 2) ** 2 + 0.02 * j) for i in range(5)) for j in range(5)) + "\n")
        base, log = "m.k", ""
        for i, body in enumerate(ops if two else ["".join(ops)]):
            open(d + "/x.yaml", "w").write("base_model: %s\noutput: o%d\noperations:\n%s" % (base, i, body))
            p = subprocess.run([self.b, "assemble", "x.yaml"], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
            log += p.stdout + p.stderr
            base = "o%d.k" % i
            if p.returncode:
                return p.returncode, None, log
        return 0, read(d + "/" + base), log

    def both(self, tag, ops, src, pids):
        """한 번에와 두 걸음 — 파트 pids 의 요소 카드(키워드 · 절점 · 덧카드)와 절점이 같은가"""
        r1, o1, l1 = self.chain(ops, src)
        r2, o2, l2 = self.chain(ops, src, two=True)
        ok = r1 == 0 and r2 == 0
        why = "rc %d · %d  %s" % (r1, r2, [x for x in (l1 + l2).splitlines() if "[ERROR]" in x][:2])
        if ok:
            a, b = [{e: r for e, r in o[1].items() if r[0][1] in pids} for o in (o1, o2)]

            def near(x, y):
                return x[:3] == y[:3] and len(x[3]) == len(y[3]) and all(len(p) == len(q) and all(abs(u - v) < 2e-5 for u, v in zip(p, q)) for p, q in zip(x[3], y[3]))
            diff = [e for e in sorted(set(a) | set(b)) if e not in a or e not in b or len(a[e]) != 1 or len(b[e]) != 1 or not near(a[e][0], b[e][0])]
            ok, why = bool(a) and not diff, "%d 요소가 다르다 — %s" % (len(diff), [(e, a.get(e), b.get(e)) for e in diff[:1]])
        check("%s — 한 번에 = 두 걸음" % tag, ok, why)
        return o1 if r1 == 0 else None, o2 if r2 == 0 else None


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    binary, tmp = os.path.abspath(sys.argv[1]), tempfile.mkdtemp(prefix="ortho_chain_")
    try:
        x, src = Box(binary, tmp), deck()
        rc, ref, log = x.chain([STRIP("*SECTION_BEAM")], src)
        check("덱이 읽힌다", rc == 0 and len(ref[1]) > 100, log[-400:])
        if rc:
            return 1
        print("[A] 옮기고 strip")
        for mv, kw in [(m, "*MAT_NULL") for m in MOVE] + [("bend", "*SECTION_BEAM"), ("bend", "*DAMPING")]:
            o1, _ = x.both("A %s → strip %s" % (mv, kw), [MOVE[mv](HEX), STRIP(kw)], src, (HEX, TET))
            n, bad, turn = worst(ref, o1, HEX) if o1 else (0, 9, 0)
            check("A %s → strip %s — A · D 가 요소와 함께 돈 값이다" % (mv, kw), n == 12 and bad < 2e-5 and turn > 1e-2, (n, bad, turn))
            check("A %s → strip %s — 안 옮긴 파트의 A · D 는 원문 그대로" % (mv, kw), o1 and worst(ref, o1, TET)[2] == 0.0)
        print("[B] 쪼개고 옮긴다")
        for cut, mv, p in [(c, m, p) for c in CUT for m in ("squeeze", "bend", "indent") for p in (HEX, TET, WEDGE)]:
            if (cut, p) == ("split", TET):
                continue
            rc, un, _ = x.chain([CUT[cut](p)], src)
            o1, _ = x.both("B %s → %s PID %d" % (cut, mv, p), [CUT[cut](p), MOVE[mv](p)], src, (p,))
            n, bad, turn = worst(un, o1, p) if o1 and un else (0, 9, 0)
            want = {HEX: 12, TET: 12, WEDGE: 24}[p] * (8 if cut == "refine" else 2)
            check("B %s → %s PID %d — 자식 %d 개가 저마다 돈다" % (cut, mv, p, want), n == want and bad < 3e-5 and turn > 1e-2, (n, bad, turn))
        print("[C] 옮기고 쪼개고 또 옮긴다")
        ind, spl = MOVE["indent"](HEX), CUT["split"](HEX)
        for tag, ops in (("indent → split → indent", [ind, spl, ind]), ("indent → split → split → squeeze", [ind, spl, spl, MOVE["squeeze"](HEX)]),
                         ("split → indent → strip → indent", [spl, ind, STRIP("*MAT_NULL"), ind]), ("indent → refine → bend", [ind, CUT["refine"](HEX), MOVE["bend"](HEX)])):
            x.both("C " + tag, ops, src, (HEX,))
        rc, a, _ = x.chain([ind, spl], src)
        rc2, b, _ = x.chain([ind, spl, ind], src)
        n, bad, turn = worst(a, b, HEX) if not rc and not rc2 else (0, 9, 0)
        check("C indent → split → indent — 자식의 A · D 가 부모의 돌린 값에서 이어 돈다", n == 24 and bad < 3e-5 and turn > 1e-2, (n, bad, turn))
        print("[D] 올리고 disconnect full")
        for up, p, kw in (("hex20", HEX, "ORTHO"), ("elform 23", HEX, "ORTHO"), ("hex20", DOF, "DOF"), ("elform 23", DOF, "DOF"), ("tet10", TET, "ORTHO")):
            outs = x.both("D %s → disconnect full PID %d" % (up, p), [UP[up](p), FULL(p)], src, (p,))
            for how, o in zip(("한 번에", "두 걸음"), outs):
                rows = [(e, r[0]) for e, r in (o or ({}, {}))[1].items() if r[0][1] == p]
                used = [n for _, r in rows for n in set(r[2])]
                check("D %s → disconnect full PID %d %s — 여덟 칸 _%s 카드로 나뉜다" % (up, p, how, kw),
                      len(rows) == 12 and all(r[0] == "*ELEMENT_SOLID_" + kw and len(r[2]) == 8 for _, r in rows) and len(used) == len(set(used)), rows[:1])
                check("D %s → disconnect full PID %d %s — 덧카드가 원문 그대로" % (up, p, how), rows and all(r[3] == ref[1][e][0][3] for e, r in rows), rows[:1])
        o1, _ = x.both("D indent → hex20 → disconnect full", [ind, UP["hex20"](HEX), FULL(HEX)], src, (HEX,))
        n, bad, turn = worst(ref, o1, HEX) if o1 else (0, 9, 0)
        check("D indent → hex20 → disconnect full — 돌린 A · D 가 남는다", n == 12 and bad < 2e-5 and turn > 1e-2, (n, bad, turn))
        print("[E] 뒤집힌 자식 → 사면체")
        o1, _ = x.both("E split → indent → fillet", [CUT["split"](INV), MOVE["indent"](INV), FILLET(INV)], src, (INV,))
        rc, a, _ = x.chain([CUT["split"](INV), MOVE["indent"](INV)], src)
        dead = {e: r[0] for e, r in (a or ({}, {}))[1].items() if o1 and e not in o1[1]}
        tets = [r[0] for e, r in (o1 or ({}, {}))[1].items() if r[0][1] == INV and e not in a[1]]
        check("E 사면체가 지운 부모의 돌린 A · D 를 받는다", dead and tets and all(any(set(t[2]) <= set(d[2]) and t[3] == d[3] for d in dead.values()) for t in tets)
              and any(d[3] != r[0][3] for d in dead.values() for r in ref[1].values() if r[0][1] == INV), (len(dead), len(tets)))
        print("[F] fillet 의 사면체 자식 뒤 strip")
        o1, _ = x.both("F fillet → strip", [FILLET(CONV), STRIP("*MAT_NULL")], deck(h8=True), range(1, 40))
        kws = {r[0][0] for r in (o1 or ({}, {}))[1].values()}
        check("F _TET4TOTET10 자식의 키워드가 그대로다", "*ELEMENT_SOLID_TET4TOTET10" in kws, kws)
        print("[G] 다른 딸린 값")
        for p, ops in ((THK, "warpage"), (BET, "warpage"), (MCI, "warpage"), (TSH, "warpage"), (DOF, "squeeze")):
            o1, _ = x.both("G PID %d %s → strip" % (p, ops), [MOVE[ops](p), STRIP("*MAT_NULL")], src, (p,))
            check("G PID %d %s → strip — 덧카드가 원문 그대로" % (p, ops), o1 and all(r[0][3] == ref[1][e][0][3] for e, r in o1[1].items() if r[0][1] == p))
        for p in (THK, BET, MCI):
            x.both("G PID %d indent → refine → strip" % p, [MOVE["indent"](p), CUT["refine"](p), STRIP("*MAT_NULL")], src, (p,))
        print("[H] 나눈 연결 · 여럿을 하나로")
        rows, k = src.split("\n"), 0
        for i, l in enumerate(rows):   # HEX 의 뒤 여섯을 INV 로 — 두 _ORTHO 파트가 절점을 나눠 쓴다
            if l[8:] == I8(HEX) and int(l[:8]) > 6 and i:
                rows[i], k = I8(int(l[:8]), INV), k + 1
        near = "\n".join(rows)
        rc, un, _ = x.chain([FULL(INV)], near)
        o1, _ = x.both("H disconnect full(INV) → squeeze(HEX)", [FULL(INV), MOVE["squeeze"](HEX)], near, (HEX, INV))
        a, b = [worst(un, o1, p) if o1 and un else (0, 9, 9) for p in (HEX, INV)]
        check("H disconnect full 로 떨어진 이웃의 A · D 는 그대로다", k == 6 and a[0] == 6 and a[1] < 2e-5 and a[2] > 1e-2 and b[0] == 18 and b[2] == 0.0, (k, a, b))
        rc, _, log = x.chain([CUT["refine"](HEX), MOVE["squeeze"](HEX)], src)
        check("H refine → squeeze — 살아 있는 자식의 수만 말한다", rc == 0 and "요소 96 개를 요소의 국소 회전으로" in log, [l for l in log.splitlines() if "_ORTHO" in l])
        same = re.sub(r"(?m)^((?: +\d+){8}\n) .*\n .*$", lambda m: m.group(1) + R16(1, 0, 0.1) + "\n" + R16(0, 1, 0), src[:src.index("*ELEMENT_SOLID_DOF")]) + src[src.index("*ELEMENT_SOLID_DOF"):]
        layer = "      - thickness: 1.0\n        material_card: |\n          *MAT_ELASTIC\n               @MID@  7.85E-09    210000       0.3\n"
        for name, op in (("restack", "  - type: restack\n    target_pid: %d\n    direction: z\n    element_type: solid\n    pid_refs: warn\n    layers:\n%s" % (HEX, layer * 2)),
                         ("merge", "  - type: merge\n    pids: [%d]\n    direction: z\n    pid_refs: warn\n" % HEX)):
            o1, _ = x.both("H 모두 같은 A · D squeeze → %s" % name, [MOVE["squeeze"](HEX), op], same, range(1, 99))
            new = [r[0] for r in (o1 or ({}, {}))[1].values() if r[0][0] == "*ELEMENT_SOLID_ORTHO" and r[0][1] not in range(1, 5)]
            check("H squeeze → %s — 새 요소가 돌린 A · D 를 받는다" % name, new and len({tuple(r[3]) for r in new}) == 1 and new[0][3][0] != (1.0, 0.0, 0.1), new[:1])
            rc, _, log = x.chain([MOVE["bend"](HEX), op], same)
            check("H bend → %s — 요소마다 달라진 A · D 는 하나로 물려주지 못한다고 멈춘다" % name, rc == 1 and "부모마다 덧카드가 다르다" in log, "rc %d %s" % (rc, log[-300:]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("%d 항 · 실패 %d" % (N[0], len(FAILS)))
    for f in FAILS:
        print("FAIL " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
