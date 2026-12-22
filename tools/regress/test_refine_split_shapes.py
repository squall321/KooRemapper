#!/usr/bin/env python3
# refine 이 쐐기 · 피라미드 · 사면체를 바르게 나누는지 자식의 수 · 방향 · 부피 · 이웃과 맞물림 · 카드 꼴을 재는 회귀 시험
"""refine 의 쐐기 · 피라미드 · 사면체 1:3 (2026-12-22).

왜 이 시험이 있나.

  refine 은 쐐기(ratio 2 · 3)와 사면체 1:3 을 말 없이 건너뛰었고(육면체와 섞인 파트면 매달린 절점), 피라미드는 육면체로 쪼개 같은 자리에 겹친 절점을 만들었다.
  `target_pids: [1, 2]` 의 1:3 은 두 파트가 나눠 쓰던 면에, 솔리드 면에 붙은 셸은 면 가운데에 겹친 절점을 만들었다. 모두 rc 0 이었다.

무엇을 보나
  A. 꼴마다 — 자식 수 · 자식 꼴 · 코너 부피가 모두 양수 · 부피의 합 = 부모 · 새 절점 수
  B. 네 꼴과 셸이 섞인 메시 — 겹친 절점 없음 · 안쪽 면은 정확히 둘이 나눠 씀 · 겉면 수 = 부모 겉면 × ratio² (매달린 절점이 있으면 겉면이 남는다) · 두 번 refine
  C. 찌그러뜨린 부모 무작위 — 부모의 코너 부피가 양수면 자식도 양수(밑면이 평면이 아닌 피라미드의 뒤집힌 자식은 총 부피만)
  D. 여덟 칸의 접힘 꼴 전부(닫힌 쐐기 · 피라미드 · 사면체) — 부피와 자식의 접힘 꼴
  E. `target_pids` 1:3 · 솔리드 위 셸(사각 · 삼각) · 다른 변이 접힌 삼각 셸(1 2 3 1 …)
  F. 물려받기 — 두께 셸 쐐기 · `_ORTHO` · `_TET4TOTET10` · 목록 절점 세트 · 초기 속도 · SPC
  G. 거절(rc 1 · 산출 없음) — 고유 절점 7 · 납작한 꼴 · 두께 셸 피라미드 · 사면체 · 변환 옵션 피라미드 · 정의되지 않은 절점

usage: test_refine_split_shapes.py <KooRemapper 바이너리>
"""
import collections
import itertools
import os
import random
import shutil
import subprocess
import sys
import tempfile

FAILS = []
FACES = ((0, 4, 7, 3), (1, 2, 6, 5), (0, 1, 5, 4), (3, 7, 6, 2), (0, 3, 2, 1), (4, 5, 6, 7))   # 육면체 여섯 면 — 바깥 감김


def check(name, ok, detail=""):
    print("  %-100s %s" % (name, "OK" if ok else "FAIL"))
    if not ok:
        FAILS.append("%s   %s" % (name, detail))


def det(a, b, c, d):
    """(b-a) · ((c-a) × (d-a))"""
    u, v, w = ([q[i] - a[i] for i in range(3)] for q in (b, c, d))
    return u[0] * (v[1] * w[2] - v[2] * w[1]) - u[1] * (v[0] * w[2] - v[2] * w[0]) + u[2] * (v[0] * w[1] - v[1] * w[0])


def rings(e):
    """접힌 여덟 칸의 면 고리(바깥 감김) — 접혀 없어진 면은 뺀다. 꼬인 면이 있으면 None."""
    if len(set(e)) == 4 and len(set(e[3:])) == 1:   # 매뉴얼 표준 사면체 — 넷째 칸까지 접혀 k- 면이 네 점이라 약속으로 안다
        a, b, c, d = e[:4]
        return [(a, c, b), (a, b, d), (b, c, d), (a, d, c)]
    out = []
    for f in FACES:
        r = [e[k] for i, k in enumerate(f) if e[k] != e[f[i - 1]]]
        if len(r) < 3:
            continue
        if len(set(r)) != len(r):
            return None
        out.append(tuple(r))
    return out


def form(e):
    r = rings(e)
    if r is None:
        return "?"
    ed = collections.Counter((q[i], q[(i + 1) % len(q)]) for q in r for i in range(len(q)))
    if any(v != 1 or (b, a) not in ed for (a, b), v in ed.items()):
        return "?"
    tri, quad = [set(q) for q in r if len(q) == 3], [set(q) for q in r if len(q) == 4]
    key = (len(set(e)), len(tri), len(quad))
    if key == (6, 2, 3) and tri[0] & tri[1] or key == (5, 4, 1) and any(t <= quad[0] for t in tri):   # 두 삼각이 붙은 꼴 · 꼭대기 없는 꼴
        return "?"
    return {(8, 0, 6): "육면체", (6, 2, 3): "쐐기", (5, 4, 1): "피라미드", (4, 4, 0): "사면체"}.get(key, "?")


def volume(e, N):
    """면을 둘러 잰 부피(사각 면은 쌍선형 조각 — 두 대각선 나눔의 평균)."""
    o = N[e[0]]
    v = 0.0
    for r in rings(e) or ():
        p = [N[k] for k in r]
        if len(p) == 3:
            v += det(o, *p) / 6
        else:
            v += (det(o, p[0], p[1], p[2]) + det(o, p[0], p[2], p[3]) + det(o, p[0], p[1], p[3]) + det(o, p[1], p[2], p[3])) / 12
    return v


def corners(e, N):
    """면 셋이 만나는 꼭짓점마다의 모서리 부피(바깥 감김 — 방향이 맞으면 양수). 피라미드의 꼭대기(넷이 만남)는 뺀다."""
    nxt = collections.defaultdict(dict)
    for r in rings(e) or ():
        for i, k in enumerate(r):
            nxt[k][r[(i + 1) % len(r)]] = r[i - 1]
    out = []
    for k, m in nxt.items():
        if len(m) == 3:
            a = next(iter(m))
            out.append(-det(N[k], N[a], N[m[a]], N[m[m[a]]]))
    return out


def worst(e, N):
    """가장 작은 코너 부피 — 닫힌 꼴이 아니면 -1."""
    return min(corners(e, N)) if form(e) != "?" else -1.0


# ── 덱 ──
def deck(N, blocks, extra=(), secs=None):
    """blocks: (키워드, pid, [요소 여덟 칸 …], [요소마다 덧카드 줄 …] 또는 None)."""
    L = ["*KEYWORD", "*NODE"] + ["%8d%16.9f%16.9f%16.9f" % ((i,) + tuple(p)) for i, p in sorted(N.items())]
    eid = 0
    pids = {}
    for kw, pid, E, *more in blocks:
        L.append(kw)
        pids[pid] = "SHELL" if kw.startswith("*ELEMENT_SHELL") else "TSHELL" if kw.startswith("*ELEMENT_TSHELL") else "SOLID"
        for e in E:
            eid += 1
            L.append("%8d%8d" % (eid, pid) + "".join("%8d" % v for v in e))
            L += more[0] if more else []
    for pid, sec in pids.items():
        L += ["*PART", "p%d" % pid, "%10d%10d%10d" % (pid, pid, 1), "*SECTION_" + sec, "%10d%10d" % (pid, (secs or {}).get(pid, 2 if sec == "SHELL" else 1))]
        if sec == "SHELL":
            L.append("%10.2f" % 0.1 * 4)
    return "\n".join(L + ["*MAT_ELASTIC", "         1  7.85E-9   210000.       0.3"] + list(extra) + ["*END", ""])


def read(path):
    """절점 · 요소 [(키워드, pid, 칸 …, 덧카드 줄)] · 카드 블록."""
    N, E, blocks, k = {}, [], [], ""
    for ln in open(path, encoding="utf-8", errors="replace"):
        ln = ln.rstrip("\n")
        if ln[:1] == "*":
            k = ln.split()[0]
            blocks.append((k, []))
            head, rows = None, 0
            continue
        if not ln.strip() or ln[0] == "$":
            continue
        if k == "*NODE":
            N[int(ln[:8])] = tuple(float(ln[8 + 16 * i:24 + 16 * i] or 0) for i in range(3))
        elif k.startswith("*ELEMENT_"):
            if rows:   # 덧카드(_ORTHO 의 A · D · _THICKNESS 의 두께)
                E[-1][3].append(ln)
                rows -= 1
                continue
            v = [int(ln[i:i + 8]) for i in range(0, len(ln), 8) if ln[i:i + 8].strip()]
            if len(v) == 2:   # 두 줄 꼴 — 절점은 다음 줄
                head = v
                continue
            E.append((k, (head or v)[1], tuple(v if head else v[2:]), []))
            head, rows = None, 2 if k.endswith("_ORTHO") else 1 if k.endswith("_THICKNESS") else 0
        blocks[-1][1].append(ln)
    return N, E, blocks


class Box:
    def __init__(self, binary):
        self.b, self.d = binary, tempfile.mkdtemp(prefix="refsplit_")

    def run(self, text, ratio, item=""):
        """(rc, 산출 경로 또는 None, 콘솔)."""
        d = self.d
        open(os.path.join(d, "m.k"), "w").write(text)
        open(os.path.join(d, "r.yaml"), "w").write("base_model: m.k\noutput: o\noperations:\n  - type: refine\n    ratio: %d\n%s" % (ratio, item))
        o = os.path.join(d, "o.k")
        if os.path.exists(o):
            os.remove(o)
        p = subprocess.run([self.b, "refine", "r.yaml"], cwd=d, capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL)
        return p.returncode, o if os.path.exists(o) else None, p.stdout + p.stderr


# 꼴마다 표준 카드와 좌표
SHAPES = {
    "쐐기": ((1, 2, 3, 3, 4, 5, 6, 6), [(0, 0, 0), (2, 0, 0), (0, 1.5, 0), (0, 0, 1), (2, 0, 1), (0, 1.5, 1)]),
    "쐐기(매뉴얼 표준)": ((1, 2, 3, 4, 5, 5, 6, 6), [(0, 0, 0), (2, 0, 0), (2, 1, 0), (0, 1, 0), (1, 0, 1.5), (1, 1, 1.5)]),
    "피라미드": ((1, 2, 3, 4, 5, 5, 5, 5), [(0, 0, 0), (2, 0, 0), (2, 2, 0), (0, 2, 0), (1.2, .8, 1.5)]),
    "사면체": ((1, 2, 3, 4, 4, 4, 4, 4), [(0, 0, 0), (1, 0, 0), (0, 1, 0), (.3, .2, 1)]),
}
WANT = {("쐐기", 2): {"쐐기": 8}, ("쐐기", 3): {"쐐기": 27}, ("피라미드", 2): {"피라미드": 6, "사면체": 4}, ("피라미드", 3): {"피라미드": 19, "사면체": 16},
        ("사면체", 2): {"사면체": 8}, ("사면체", 3): {"사면체": 27}}
NODES = {("쐐기", 2): 18, ("쐐기", 3): 40, ("피라미드", 2): 14, ("피라미드", 3): 30, ("사면체", 2): 10, ("사면체", 3): 20}


def slots(e):
    """같은 절점이 든 칸의 묶음 — 접힘 꼴."""
    return tuple(e.index(v) for v in e)


def part_a(box):
    print("\n[A] 꼴마다 자식 수 · 꼴 · 방향 · 부피 합 · 새 절점")
    for name, (card, xyz) in SHAPES.items():
        N0 = dict(enumerate(xyz, 1))
        f0, v0 = form(card), volume(card, N0)
        for ratio in (2, 3):
            tag = "%s 1:%d" % (name, ratio)
            rc, o, log = box.run(deck(N0, [("*ELEMENT_SOLID", 1, [card])]), ratio)
            if rc or not o:
                check(tag + " — rc 0 · 산출", False, log[-300:])
                continue
            N, E, _ = read(o)
            kinds = dict(collections.Counter(form(e[2]) for e in E))
            check("%s — 자식 %s" % (tag, " + ".join("%s %d" % kv for kv in WANT[f0, ratio].items())), kinds == WANT[f0, ratio], kinds)
            bad = [e[2] for e in E if form(e[2]) == "?" or volume(e[2], N) <= 0 or worst(e[2], N) <= 0]
            check("%s — 자식의 부피 · 코너 부피가 모두 양수" % tag, not bad, bad[:3])
            tot = sum(volume(e[2], N) for e in E if form(e[2]) != "?")
            check("%s — 부피의 합 = 부모 %.6f" % (tag, v0), abs(tot - v0) < 1e-6 * v0, tot)
            check("%s — 절점 %d 개 · 같은 자리에 둘 없음" % (tag, NODES[f0, ratio]),
                  len(N) == NODES[f0, ratio] == len({tuple(round(x, 6) for x in p) for p in N.values()}), len(N))
            check("%s — 같은 꼴의 자식은 부모의 접힘 꼴 그대로 · 피라미드의 사면체는 표준 꼴" % tag,
                  all(slots(e[2]) == (slots(card) if form(e[2]) == f0 else (0, 1, 2, 3, 3, 3, 3, 3)) for e in E), {slots(e[2]) for e in E})
            # 변의 방향 — 부모의 N1→N2 와 그 다음 변(쐐기 N1→N3 · 피라미드 N1→N4)이 자식에서도 나란하다(요소 번호로 정하는 재질축 AOPT 0)
            if f0 != "사면체":
                k2 = 3 if card[3] != card[2] else 2
                unit = lambda a, b: tuple((q - p) / max(1e-12, sum((v - u) ** 2 for u, v in zip(a, b)) ** .5) for p, q in zip(a, b))
                par = lambda a, b: abs(abs(sum(x * y for x, y in zip(a, b))) - 1) < 1e-6
                off = [e[2] for e in E if form(e[2]) == f0 and not all(par(unit(N[e[2][0]], N[e[2][k]]), unit(N0[card[0]], N0[card[k]])) for k in (1, k2))]
                check("%s — 같은 꼴의 자식은 N1→N2 · N1→N%d 이 부모와 나란하다" % (tag, k2 + 1), not off, off[:3])
            said = "%s 1 → %s" % (f0, " + ".join("%s %d" % (k, WANT[f0, ratio][k]) for k in ("쐐기", "피라미드", "사면체") if k in WANT[f0, ratio]))
            check("%s — 콘솔이 「%s」 를 말한다" % (tag, said), said in log, [x for x in log.splitlines() if "→" in x or "Refine" in x])


def mixed(rng=None, amp=0.0):
    """육면체 2 · 쐐기 2 · 피라미드 8 · 사면체 1 이 면을 나눠 쓰는 메시 + 겉면의 사각 · 삼각 셸. 앞 절점 번호는 섞어 준다(나눠 쓰는 면의 정본 차례)."""
    raw = {}

    def node(*p):
        return raw.setdefault(tuple(float(x) for x in p), len(raw))
    g = lambda i, j, k: node(i, j, k)
    cube = lambda i, j, k: [g(i, j, k), g(i + 1, j, k), g(i + 1, j + 1, k), g(i, j + 1, k), g(i, j, k + 1), g(i + 1, j, k + 1), g(i + 1, j + 1, k + 1), g(i, j + 1, k + 1)]
    hexes = [cube(0, 0, 0), cube(0, 1, 0)]
    c = cube(1, 0, 0)   # 가운데 절점 하나로 피라미드 여섯
    apex = node(1.5, .5, .5)
    pyr = [[c[k] for k in reversed(f)] + [apex] * 4 for f in FACES]
    w = cube(1, 1, 0)   # 쐐기 둘 — 하나는 정규 꼴 · 하나는 매뉴얼 표준(축이 z)
    wed = [[w[0], w[1], w[3], w[3], w[4], w[5], w[7], w[7]], [w[1], w[3], w[7], w[5], w[2], w[2], w[6], w[6]]]
    top1, top2 = node(.5, .5, 1.6), node(1.5, .5, 1.6)   # 육면체와 피라미드 묶음 위의 피라미드 둘 · 그 사이 사면체
    h, q = hexes[0], c
    pyr += [[h[4], h[5], h[6], h[7]] + [top1] * 4, [q[4], q[5], q[6], q[7]] + [top2] * 4]
    tet = [[q[4], q[7], top1, top2, top2, top2, top2, top2]]
    ids = list(range(1, len(raw) + 1))
    random.Random(7).shuffle(ids)
    to = {k: ids[k] for k in raw.values()}
    N = {to[k]: tuple(x + (rng.uniform(-amp, amp) if rng else 0) for x in p) for p, k in raw.items()}
    m = lambda es: [tuple(to[k] for k in e) for e in es]
    hexes, wed, pyr, tet = m(hexes), m(wed), m(pyr), m(tet)
    if volume(tet[0], N) < 0:
        a, b, *r = tet[0]
        tet[0] = (b, a) + tuple(r)
    shells = [(hexes[0][0], hexes[0][1], hexes[0][2], hexes[0][3]), (wed[0][0], wed[0][1], wed[0][2], wed[0][2])]
    return N, hexes, wed, pyr, tet, shells


def surface(E):
    """솔리드 요소의 면(절점 집합) → 나눠 쓰는 요소 수."""
    return collections.Counter(frozenset(r) for e in E for r in rings(e) or ())


def conform(tag, N, solids, shells, ratio, faces0, shells0, v0):
    dup = len(N) - len({tuple(round(x, 6) for x in p) for p in N.values()})
    check("%s — 같은 자리의 절점이 둘 없다" % tag, dup == 0, dup)
    F = surface(solids)
    used = sum(1 for v in F.values() if v == 1)
    check("%s — 면을 셋이 쓰지 않는다 · 겉면 %d = 부모 겉면 %d × %d (매달린 절점 없음)" % (tag, used, faces0, ratio * ratio),
          max(F.values()) <= 2 and used == faces0 * ratio * ratio, (used, max(F.values())))
    check("%s — 셸 자식 %d 개가 모두 솔리드 겉면이다" % (tag, len(shells)), len(shells) == shells0 * ratio * ratio and all(F.get(frozenset(s)) == 1 for s in shells),
          [s for s in shells if F.get(frozenset(s)) != 1][:3])
    tot = sum(volume(e, N) for e in solids)
    bad = [e for e in solids if volume(e, N) <= 0]
    check("%s — 자식의 부피가 모두 양수 · 합 = 부모 %.6f" % (tag, v0), not bad and abs(tot - v0) < 1e-5 * v0, (tot, bad[:2]))


def split_out(o):
    N, E, _ = read(o)
    return N, [e[2] for e in E if e[0] == "*ELEMENT_SOLID"], [e[2][:4] if e[2][3] != e[2][2] else e[2][:3] for e in E if e[0] == "*ELEMENT_SHELL"]


def part_b(box):
    print("\n[B] 네 꼴과 셸이 섞인 메시 — 면 맞물림")
    rng = random.Random(11)
    N, hx, wd, py, tt, sh = mixed(rng, .08)
    solids = hx + wd + py + tt
    faces0 = sum(1 for v in surface(solids).values() if v == 1)
    v0 = sum(volume(e, N) for e in solids)
    ok = all(form(e) != "?" and volume(e, N) > 0 and worst(e, N) > 0 for e in solids)
    check("고정본 — 육면체 2 · 쐐기 2 · 피라미드 8 · 사면체 1 이 모두 양수이고 면이 맞물린다", ok and max(surface(solids).values()) == 2, [form(e) for e in solids])
    blocks = [("*ELEMENT_SOLID", 1, hx), ("*ELEMENT_SOLID", 2, wd), ("*ELEMENT_SOLID", 3, py), ("*ELEMENT_SOLID", 4, tt), ("*ELEMENT_SHELL", 5, sh)]
    for ratio in (2, 3):
        first = None
        for how, item in (("모든 파트", ""), ("target_pids 다섯(PID 마다 한 번씩)", "    target_pids: [1, 2, 3, 4, 5]\n")):
            tag = "섞인 메시 1:%d · %s" % (ratio, how)
            rc, o, log = box.run(deck(N, blocks), ratio, item)
            if rc or not o:
                check(tag + " — rc 0 · 산출", False, log[-300:])
                continue
            N1, s1, h1 = split_out(o)
            conform(tag, N1, s1, h1, ratio, faces0, len(sh), v0)
            first = open(o).read()
        for second in (2, 3) if first else ():
            rc, o2, log = box.run(first, second)
            tag = "섞인 메시 1:%d 뒤 1:%d(두 번)" % (ratio, second)
            if rc or not o2:
                check(tag + " — rc 0 · 산출", False, log[-300:])
                continue
            N2, s2, h2 = split_out(o2)
            conform(tag, N2, s2, h2, second, faces0 * ratio * ratio, len(sh) * ratio * ratio, v0)


def part_c(box):
    print("\n[C] 찌그러뜨린 부모 무작위")
    rng = random.Random(3)
    N, E, flat = {}, [], []
    while len(E) < 300:
        name = rng.choice(["쐐기", "쐐기(매뉴얼 표준)", "피라미드", "피라미드", "사면체"])
        card, xyz = SHAPES[name]
        amp = rng.choice([.1, .3, .5])
        base = len(N)
        p = {base + 1 + i: tuple(x + rng.uniform(-amp, amp) for x in q) for i, q in enumerate(xyz)}
        plane = name == "피라미드" and rng.random() < .5
        if plane:   # 밑면을 평면으로 — 네 점을 z = 0 에
            for i in range(4):
                p[base + 1 + i] = p[base + 1 + i][:2] + (0.0,)
        e = tuple(base + v for v in card)
        if worst(e, p) <= 0.02:
            continue
        N.update({k: tuple(round(x, 9) + (i == 0) * 6.0 * len(E) for i, x in enumerate(q)) for k, q in p.items()})
        E.append(e)
        flat.append(plane or name != "피라미드")
    for ratio in (2, 3):
        rc, o, log = box.run(deck(N, [("*ELEMENT_SOLID", 1, E)]), ratio)
        if rc or not o:
            check("무작위 1:%d — rc 0 · 산출" % ratio, False, log[-300:])
            continue
        N1, E1, _ = read(o)
        own = lambda e: int((min(N1[k][0] for k in e) + 1.5) // 6.0)   # 부모는 x 를 6 씩 띄워 두었다
        neg = [e[2] for e in E1 if volume(e[2], N1) <= 0]
        check("무작위 부모 300 · 1:%d — 자식 %d 개의 부피가 모두 양수" % (ratio, len(E1)), not neg, neg[:3])
        bad = [e[2] for e in E1 if flat[own(e[2])] and worst(e[2], N1) <= 0]
        check("무작위 부모 1:%d — 쐐기 · 사면체 · 밑면이 평면인 피라미드의 자식은 코너 부피도 모두 양수" % ratio, not bad, bad[:3])
        tot = collections.defaultdict(float)
        for e in E1:
            tot[own(e[2])] += volume(e[2], N1)
        off = [k for k, e in enumerate(E) if abs(tot[k] - volume(e, N)) > 1e-5]
        check("무작위 부모 1:%d — 부모마다 부피의 합이 같다" % ratio, not off, off[:3])


def folds():
    """육면체 모서리를 접어 얻는 닫힌 쐐기 · 피라미드 · 사면체 — 접힘 꼴(칸 → 코너)마다 부피가 양수인 좌표."""
    edges = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)]
    seen = {}
    for bits in range(1, 1 << 12):
        lab = list(range(8))
        for k, (a, b) in enumerate(edges):
            if bits >> k & 1:
                x, y = lab[a], lab[b]
                lab = [min(x, y) if v in (x, y) else v for v in lab]
        u = sorted(set(lab))
        e = tuple(u.index(v) + 1 for v in lab)
        if len(u) in (4, 5, 6) and e not in seen:
            f = form(e)
            if f != "?":
                seen[e] = f
    std = {"쐐기": SHAPES["쐐기"], "피라미드": SHAPES["피라미드"], "사면체": SHAPES["사면체"]}
    out = []
    for e, f in sorted(seen.items()):
        card, xyz = std[f]
        want = {frozenset(r) for r in rings(card)}
        for p in itertools.permutations(range(1, len(xyz) + 1)):
            m = tuple(p[v - 1] for v in e)
            if {frozenset(r) for r in rings(m)} == want:
                N = {k + 1: xyz[p[k] - 1] for k in range(len(xyz))}
                if worst(e, N) > 0:
                    out.append((e, f, N))
                    break
    return out


def part_d(box):
    print("\n[D] 여덟 칸의 접힘 꼴 전부")
    F = folds()
    cnt = collections.Counter(f for _, f, _ in F)
    check("접힘 꼴 — 쐐기 12 · 피라미드 54 · 사면체 103", cnt == {"쐐기": 12, "피라미드": 54, "사면체": 103}, cnt)
    for ratio in (2, 3):
        N, E = {}, []
        for i, (e, f, X) in enumerate(F):
            b = 6 * i
            N.update({b + k: (x + 5.0 * i, y, z) for k, (x, y, z) in X.items()})
            E.append(tuple(b + v for v in e))
        rc, o, log = box.run(deck(N, [("*ELEMENT_SOLID", 1, E)]), ratio)
        if rc or not o:
            check("접힘 꼴 1:%d — rc 0 · 산출" % ratio, False, log[-300:])
            continue
        N1, E1, _ = read(o)
        kids = collections.defaultdict(list)
        for e in E1:
            kids[int((min(N1[k][0] for k in e[2]) + 1e-6) // 5.0)].append(e[2])
        bad = []
        for i, (e, f, X) in enumerate(F):
            k = kids[i]
            if dict(collections.Counter(form(q) for q in k)) != WANT[f, ratio] or min(volume(q, N1) for q in k) <= 0 or min(worst(q, N1) for q in k) <= 0 or \
                    abs(sum(volume(q, N1) for q in k) - volume(e, X)) > 1e-5:
                bad.append(e)
        check("접힘 꼴 %d 가지 1:%d — 자식 수 · 꼴 · 양수 · 부피 합" % (len(F), ratio), not bad, bad[:4])
        turned = lambda e: slots(e) if form(e) != "쐐기" or not (e[2] == e[1] and e[6] == e[5] or e[3] == e[0] and e[7] == e[4] or e[1] == e[0] and e[5] == e[4]) else (0, 1, 2, 2, 4, 5, 6, 6)
        bad = [e for i, (e, f, X) in enumerate(F) for q in kids[i] if form(q) == f and slots(q) != turned(e)]
        check("접힘 꼴 1:%d — 자식이 부모의 접힘 꼴 그대로(밑 · 윗면의 같은 변이 접힌 쐐기 셋은 리더가 정규 꼴로 돌린다)" % ratio, not bad, sorted(set(bad))[:4])


def part_e(box):
    print("\n[E] 여러 PID · 솔리드 위 셸(전에는 겹친 절점)")
    g = {(i, j, k): 1 + i + 3 * j + 6 * k for k in range(2) for j in range(2) for i in range(3)}
    N = {v: tuple(map(float, k)) for k, v in g.items()}
    h = lambda i: tuple(g[p] for p in [(i, 0, 0), (i + 1, 0, 0), (i + 1, 1, 0), (i, 1, 0), (i, 0, 1), (i + 1, 0, 1), (i + 1, 1, 1), (i, 1, 1)])
    two = [("*ELEMENT_SOLID", 1, [h(0)]), ("*ELEMENT_SOLID", 2, [h(1)])]
    for ratio, nodes in ((2, 45), (3, 112)):
        for how, item in (("target_pids [1, 2]", "    target_pids: [1, 2]\n"), ("모든 파트", "")):
            rc, o, log = box.run(deck(N, two + [("*ELEMENT_SHELL", 3, [h(0)[4:8]])]), ratio, item)
            N1, s1, h1 = split_out(o) if o else ({}, [], [])
            check("육면체 두 파트 1:%d · %s — 나눠 쓰던 면의 절점이 하나(%d 개)" % (ratio, how, nodes), rc == 0 and len(N1) == nodes, (rc, len(N1)))
            if not item:
                F = surface(s1)
                check("솔리드 면에 붙은 셸 1:%d — 셸 자식 %d 개가 솔리드 자식의 면이다" % (ratio, ratio * ratio),
                      len(h1) == ratio * ratio and all(F.get(frozenset(s)) == 1 for s in h1), h1[:2])


    # 다른 변이 접힌 삼각 셸 — 사각으로 쪼개 겹친 절점을 만들던 꼴(말뭉치에 1 2 3 1 이 있다). 두께(THIC)도 그 코너의 것
    T = {1: (0., 0., 0.), 2: (3., 0., 0.), 3: (0., 2., 0.)}
    for card, thic in (((1, 2, 3, 1), (.1, .2, .4, .1)), ((1, 1, 2, 3), (.1, .1, .2, .4)), ((1, 2, 2, 3), (.1, .2, .2, .4)), ((1, 2, 3, 3), (.1, .2, .4, .4))):
        for ratio in (2, 3):
            rc, o, log = box.run(deck(T, [("*ELEMENT_SHELL_THICKNESS", 1, [card], ["%16.4f" * 4 % thic])]), ratio)
            N1, E1, _ = read(o) if o else ({}, [], [])
            tri = [e[2] for e in E1]
            area = [((N1[b][0] - N1[a][0]) * (N1[c][1] - N1[a][1]) - (N1[c][0] - N1[a][0]) * (N1[b][1] - N1[a][1])) / 2 for a, b, c, *_ in tri]
            want = lambda p: .1 + .1 * p[0] / 3 + .3 * p[1] / 2
            t_ok = all(abs(float(e[3][0][16 * k:16 * k + 16]) - want(N1[e[2][k]])) < 1e-4 for e in E1 for k in range(3) if e[3])
            check("삼각 셸 %s 1:%d — 삼각 %d 개 · 절점 %d · 넓이 고르게 · 두께는 자리의 것" % (" ".join(map(str, card)), ratio, ratio ** 2, (ratio + 1) * (ratio + 2) // 2),
                  rc == 0 and len(tri) == ratio ** 2 and len(N1) == (ratio + 1) * (ratio + 2) // 2 and all(e[3] == e[2] for e in tri) and
                  all(abs(a - 3.0 / ratio ** 2) < 1e-6 for a in area) and t_ok and all(e[3] for e in E1), (rc, tri[:3], len(N1), E1[:1]))


def part_f(box):
    print("\n[F] 물려받기 — 두께 셸 · 옵션 · 세트 · 초기 속도 · SPC")
    card, xyz = SHAPES["쐐기"]
    N0 = dict(enumerate(xyz, 1))
    for ratio in (2, 3):
        rc, o, log = box.run(deck(N0, [("*ELEMENT_TSHELL", 1, [card])]), ratio)
        N1, E1, _ = read(o) if o else ({}, [], [])
        # 두께 방향(축) — 자식의 아래 삼각이 부모와 같은 쪽을 본다
        ok = rc == 0 and len(E1) == ratio ** 3 and all(e[0] == "*ELEMENT_TSHELL" and slots(e[2]) == slots(card) and N1[e[2][0]][2] < N1[e[2][4]][2] for e in E1)
        check("두께 셸 쐐기 1:%d — 자식 %d 개도 *ELEMENT_TSHELL n1 n2 n3 n3 n4 n5 n6 n6 · 두께 방향 그대로" % (ratio, ratio ** 3), ok, (rc, [e[:3] for e in E1[:2]], log[-200:]))
        a = ["%16.4f%16.4f%16.4f" % (1, 0, 0), "%16.4f%16.4f%16.4f" % (0, 1, 0)]
        for name in ("쐐기", "피라미드", "사면체"):
            c, x = SHAPES[name]
            rc, o, log = box.run(deck(dict(enumerate(x, 1)), [("*ELEMENT_SOLID_ORTHO", 1, [c], a)]), ratio)
            N1, E1, _ = read(o) if o else ({}, [], [])
            check("_ORTHO %s 1:%d — 자식 %d 개 모두 같은 키워드 · A · D 카드" % (name, ratio, sum(WANT[name, ratio].values())),
                  rc == 0 and len(E1) == sum(WANT[name, ratio].values()) and all(e[0] == "*ELEMENT_SOLID_ORTHO" and [s.split() for s in e[3]] == [s.split() for s in a] for e in E1),
                  (rc, len(E1), [e[3] for e in E1[:1]]))
        c, x = SHAPES["사면체"]
        rc, o, log = box.run(deck(dict(enumerate(x, 1)), [("*ELEMENT_SOLID_TET4TOTET10", 1, [c])], secs={1: 16}), ratio)
        N1, E1, _ = read(o) if o else ({}, [], [])
        check("_TET4TOTET10 사면체 1:%d — 자식 %d 개도 _TET4TOTET10" % (ratio, ratio ** 3), rc == 0 and len(E1) == ratio ** 3 and all(e[0] == "*ELEMENT_SOLID_TET4TOTET10" for e in E1), (rc, len(E1)))

        # 세트 · 속도 · SPC — 피라미드 밑면(1 2 3 4)의 세트 · 옆면(1 2 5)의 SPC · 모든 절점의 강체 회전 속도 v = w × x
        c, x = SHAPES["피라미드"]
        X = dict(enumerate(x, 1))
        vel = lambda p: (-3.0 * p[1] + 1.0, 3.0 * p[0], 2.0)
        extra = ["*SET_NODE_LIST", "%10d" % 7, "%10d%10d%10d%10d" % (1, 2, 3, 4), "*BOUNDARY_SPC_NODE"] + ["%10d%10d%10d%10d%10d" % (i, 0, 1, 0, 1) for i in (1, 2, 5)]
        extra += ["*INITIAL_VELOCITY_NODE"] + ["%10d%10.4f%10.4f%10.4f" % ((i,) + vel(p)) for i, p in X.items()]
        rc, o, log = box.run(deck(X, [("*ELEMENT_SOLID", 1, [c])], extra), ratio)
        N1, E1, B = read(o) if o else ({}, [], [])
        val = lambda s, w=10: [s[i:i + w].strip() for i in range(0, len(s), w)]
        mem = {int(v) for k, r in B if k == "*SET_NODE_LIST" for ln in r[1:] for v in val(ln) if v and int(v)}
        base = {i for i, p in N1.items() if abs(p[2]) < 1e-9}
        check("피라미드 1:%d — 밑면 네 절점의 세트에 밑면의 새 절점이 모두(%d 개 · 그 밖은 없음)" % (ratio, (ratio + 1) ** 2), rc == 0 and mem == base and len(mem) == (ratio + 1) ** 2, (rc, sorted(mem ^ base)))
        side = {i for i, p in N1.items() if abs(det(X[1], X[2], X[5], p)) < 1e-6}
        spc = {int(val(ln)[0]): val(ln)[2:5] for k, r in B if k == "*BOUNDARY_SPC_NODE" for ln in r}
        check("피라미드 1:%d — 옆면(삼각) 세 절점의 SPC 를 그 면의 새 절점이 모두 받는다(%d 개)" % (ratio, (ratio + 1) * (ratio + 2) // 2),
              set(spc) == side and len(side) == (ratio + 1) * (ratio + 2) // 2 and all(v == ["1", "0", "1"] for v in spc.values()), (sorted(set(spc) ^ side), spc))
        iv = {int(val(ln)[0]): tuple(float(q) for q in val(ln)[1:4]) for k, r in B if k == "*INITIAL_VELOCITY_NODE" for ln in r}
        off = [i for i, p in N1.items() if i not in iv or max(abs(a - b) for a, b in zip(iv[i], vel(p))) > 2e-3]
        check("피라미드 1:%d — 새 절점의 초기 속도가 강체 회전 그대로(몸 안 절점까지 %d 개)" % (ratio, len(N1)), rc == 0 and len(iv) == len(N1) and not off, off[:4])


def part_g(box):
    print("\n[G] 나눌 법이 없는 꼴 — rc 1 · 산출 없음")
    cube = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
    N = dict(enumerate(cube, 1))
    tail = "출력 파일을 쓰지 않았습니다"
    cases = [("고유 절점 7(모서리 하나만 접힘)", "*ELEMENT_SOLID", (1, 2, 3, 4, 5, 6, 7, 7), {}, "고유 절점 7 개로 접힌 육면체"),
             ("납작한 꼴 1 2 2 2 3 4 4 4", "*ELEMENT_SOLID", (1, 2, 2, 2, 3, 4, 4, 4), {}, "고유 절점 4 개로 접힌 육면체"),
             ("두께 셸의 피라미드", "*ELEMENT_TSHELL", (1, 2, 3, 4, 5, 5, 5, 5), {}, "*ELEMENT_TSHELL 의 사면체 · 피라미드 꼴"),
             ("두께 셸의 사면체", "*ELEMENT_TSHELL", (1, 2, 3, 5, 5, 5, 5, 5), {}, "*ELEMENT_TSHELL 의 사면체 · 피라미드 꼴"),
             ("변환 옵션 피라미드 _H8TOH20", "*ELEMENT_SOLID_H8TOH20", (1, 2, 3, 4, 5, 5, 5, 5), {1: 23}, "변환 옵션을 단 피라미드")]
    for name, kw, e, secs, word in cases:
        for ratio in (2, 3):
            rc, o, log = box.run(deck(N, [(kw, 4, [e])], secs={4: secs[1]} if secs else None), ratio)
            line = [x for x in log.splitlines() if "refine:" in x]
            check("%s 1:%d — rc 1 · 까닭 · 첫 요소 1 · PID 4" % (name, ratio), rc == 1 and not o and any(word in x and "첫 요소 1 · PID 4" in x and tail in x for x in line), (rc, bool(o), line or log[-300:]))
    for name, e in (("쐐기", (1, 2, 3, 3, 5, 6, 99, 99)), ("피라미드", (1, 2, 3, 4, 99, 99, 99, 99)), ("사면체", (1, 2, 4, 99, 99, 99, 99, 99))):
        rc, o, log = box.run(deck(N, [("*ELEMENT_SOLID", 4, [e])]), 3)
        check("정의되지 않은 절점 99 를 가리키는 %s 1:3 — rc 1(자리를 짐작하지 않는다)" % name, rc == 1 and not o and "정의되지 않은 절점 1 개" in log and "첫째 절점 99 · 요소 1" in log, (rc, bool(o), log[-300:]))
    # 그 파트를 뺀 나머지는 돈다
    rc, o, log = box.run(deck({**N, **{8 + i: (x + 3, y, z) for i, (x, y, z) in N.items()}},
                              [("*ELEMENT_SOLID", 4, [(1, 2, 3, 4, 5, 6, 7, 7)]), ("*ELEMENT_SOLID", 5, [tuple(range(9, 17))])]), 2, "    target_pid: 5\n")
    check("그 꼴의 파트를 뺀 target_pid 는 그대로 돈다(rc 0 · 요소 1 + 8)", rc == 0 and o and len(read(o)[1]) == 9, (rc, log[-200:]))


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    box = Box(os.path.abspath(sys.argv[1]))
    try:
        for part in (part_a, part_b, part_c, part_d, part_e, part_f, part_g):
            part(box)
    finally:
        shutil.rmtree(box.d, ignore_errors=True)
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
