#!/usr/bin/env python3
# refine 이 응집 솔리드를 면 방향으로만 나누는지 · 쪼갠 면의 세그먼트를 자식 면으로 바꾸는지 · 인클루드에만 있는 파트와 두 줄 두께 셸에서 멈추는지를 값으로 재는 회귀 시험
"""refine 쪼개기 둘째 판 — 사용자 결정 넷 (2026-12-23).

왜 이 시험이 있나 — 모두 rc 0 이었다.

  A. 응집 솔리드(*SECTION_SOLID ELFORM ±19 ~ ±22)를 육면체로 쪼개 두께 방향이 두 · 세 겹이 되었다. 안쪽 겹은 맞붙은 솔리드가 없고 두께 0 이면 겹친 절점이다.
     결정 「면 방향으로만 나눈다 — 육면체는 4개나 9개, 쐐기도 4개나 9개로만 나누고 두께 방향은 한 겹을 지킵니다」
  B. *SET_SEGMENT · *LOAD_SEGMENT … 의 면이 부모의 꼭짓점 그대로라 압력 · 접촉이 새 절점에 걸리지 않았다.
     결정 「면도 같이 나눈다 — 면 하나를 자식 면 4개나 9개 줄로 바꿉니다」
  C. 파트를 적지 않은 단계가 인클루드에만 있는 파트를 못 고치고 [WARN] 만 냈다. 결정 「멈추고 말한다」
  D. 두 줄로 적은 *ELEMENT_TSHELL 을 말 없이 버렸다. 결정 「멈추고 말한다 — info 는 경고만 냅니다」

usage: test_refine_layers_segments.py <KooRemapper 바이너리>
"""
import collections
import os
import random
import shutil
import sys

from test_refine_review_1223 import CUBE, HEX, Box, last, refine
from test_refine_split_shapes import FACES, SHAPES, deck, form, read, rings, slots, surface

FAILS = []


def check(name, ok, detail=""):
    print("  %-110s %s" % (name, "OK" if ok else "FAIL"))
    if not ok:
        FAILS.append("%s   %s" % (name, detail))


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def ring(v):
    """적힌 네 칸 → 이어진 같은 절점을 하나로."""
    v = [x for x in v if x]
    return [x for i, x in enumerate(v) if x != v[i - 1]]


def load(v, N, p=(1.0,) * 4):
    """면 하나에 고른(또는 꼭짓점마다 다른) 압력을 건 힘과 원점 모멘트 — 삼각형은 평면 · 사각형은 쌍선형 면을 2×2 가우스로(정확)."""
    X = [N[k] for k in v]
    F, M = [0.0] * 3, [0.0] * 3
    if len(X) == 3:
        n = tuple(.5 * c for c in cross(sub(X[1], X[0]), sub(X[2], X[0])))
        pts = [(((.5, .5, 0), (0, .5, .5), (.5, 0, .5))[k], n, 1 / 3) for k in range(3)]
    else:
        pts = []
        for a in (.5 - .5 / 3 ** .5, .5 + .5 / 3 ** .5):
            for b in (.5 - .5 / 3 ** .5, .5 + .5 / 3 ** .5):
                ds = tuple((1 - b) * (X[1][i] - X[0][i]) + b * (X[2][i] - X[3][i]) for i in range(3))
                dt = tuple((1 - a) * (X[3][i] - X[0][i]) + a * (X[2][i] - X[1][i]) for i in range(3))
                pts.append((((1 - a) * (1 - b), a * (1 - b), a * b, (1 - a) * b), cross(ds, dt), .25))
    for w, n, g in pts:
        x = tuple(sum(q * P[i] for q, P in zip(w, X)) for i in range(3))
        f = tuple(-g * sum(q * r for q, r in zip(w, p)) * c for c in n)   # 양의 압력은 바깥 법선의 반대쪽
        for i, (c, m) in enumerate(zip(f, cross(x, f))):
            F[i] += c
            M[i] += m
    return F + M


def total(rows, N, values=None):
    out = [0.0] * 6
    for k, r in enumerate(rows):
        v = ring(r)
        p = (1.0,) * len(v)
        if values:
            p = [next(q for n, q in zip(r, values[k]) if n == x) for x in v]
        out = [a + b for a, b in zip(out, load(v, N, p))]
    return out


def near(a, b, tol=1e-6):
    return max(abs(x - y) for x, y in zip(a, b)) < tol * max(1.0, max(abs(x) for x in b))


def cells(line, w):
    return [c.strip() for c in line.split(",")] if "," in line else [line[i:i + w].strip() for i in range(0, len(line.rstrip()), w)]


def cards(path, kw):
    """[(키워드 줄, [카드 줄 …])] — kw 로 시작하는 블록."""
    out = []
    for ln in open(path, encoding="utf-8", errors="replace"):
        ln = ln.rstrip("\n")
        if ln[:1] == "*":
            out.append((ln.strip(), []))
        elif ln[:1] != "$" and out and ln.strip():
            out[-1][1].append(ln)
    return [b for b in out if b[0].startswith(kw)]


# ── [A] 응집 솔리드 ──
def sandwich(gap=0.0, seed=5):
    """솔리드(PID 1) · 응집(PID 2) · 솔리드(PID 3) — 면 안은 사각 셋과 삼각 둘 · 응집의 아래 · 위 절점은 같은 자리(gap 0)의 다른 절점."""
    rng = random.Random(seed)
    xy = {(i, j): (i + rng.uniform(-.15, .15), j + rng.uniform(-.15, .15)) for i in range(3) for j in range(3)}
    N, at = {}, {}
    ids = list(range(1, 200))
    rng.shuffle(ids)
    for lay, z in enumerate((0.0, 1.0, 1.0 + gap, 2.0 + gap)):
        for (i, j), (x, y) in xy.items():
            n = at[lay, i, j] = ids[len(N)]
            N[n] = (x, y, z + (.1 * x * y if lay in (1, 2) else 0))
    quads = [((0, 0), (1, 0), (1, 1), (0, 1)), ((1, 0), (2, 0), (2, 1), (1, 1)), ((0, 1), (1, 1), (1, 2), (0, 2))]
    tris = [((1, 1), (2, 1), (2, 2)), ((1, 1), (2, 2), (1, 2))]
    E = {}
    for pid, lo in ((1, 0), (2, 1), (3, 2)):
        E[pid] = [tuple(at[lay, i, j] for lay in (lo, lo + 1) for i, j in q) for q in quads]
        E[pid] += [tuple(at[lay, i, j] for lay in (lo, lo + 1) for i, j in t + t[2:]) for t in tris]
    return N, E


def solid_deck(N, E, secs, **kw):
    return deck(N, [("*ELEMENT_SOLID", pid, e) for pid, e in E.items()], secs=secs, **kw)


def layers_ok(tag, o, N0, E0, pid, ratio, below=None, above=None):
    """응집 자식의 수 · 접힘 꼴 · 한 겹 · 이웃 솔리드와 같은 절점 번호."""
    N, E, _ = read(o)
    mine = [e[2] for e in E if e[1] == pid]
    want = collections.Counter(slots(e) for e in E0)
    got = collections.Counter(slots(e) for e in mine)
    check("%s — 자식 %d 개 = 부모 %d × %d · 카드의 접힘 꼴 그대로" % (tag, len(mine), len(E0), ratio ** 2), got == {k: v * ratio ** 2 for k, v in want.items()}, got)
    low, up = collections.Counter(frozenset(e[:4]) for e in mine), collections.Counter(frozenset(e[4:]) for e in mine)
    for name, side, other in (("아래 면(N1 ~ N4)", low, below), ("위 면(N5 ~ N8)", up, above)):
        if other is not None:
            F = surface([e[2] for e in E if e[1] == other])
            old = [frozenset(x) for x in (e[:4] if side is low else e[4:] for e in E0)]
            check("%s — %s %d 개가 저마다 이웃 솔리드(PID %d) 자식의 면이다(같은 절점 번호)" % (tag, name, len(side), other),
                  len(side) == len(mine) and all(F.get(f) == 1 for f in side) and not any(f in side for f in old), [sorted(f) for f in side if F.get(f) != 1][:3])
    return N, mine


def part_a(box):
    print("\n[A] 응집 솔리드 — 면 방향으로만 · 두께 방향은 한 겹")
    N0, E0 = sandwich()
    for ratio in (2, 3):
        for ef in (19, -19, 20, -20, 21, -21, 22, -22) if ratio == 2 else (19, 20):
            rc, o, log = box.run(solid_deck(N0, E0, {2: ef}), refine(ratio))
            tag = "ELFORM %d · 두께 0 · 1:%d" % (ef, ratio)
            if rc or not o:
                check(tag + " — rc 0", False, last(log, "ERROR"))
                continue
            N, mine = layers_ok(tag, o, N0, E0[2], 2, ratio, 1, 3)
            if ef not in (19, 20):
                continue
            check("%s — 짝(1-5 · 2-6 · 3-7 · 4-8)은 같은 자리의 다른 절점이다(합치지 않았다)" % tag,
                  all(e[k] != e[k + 4] and max(map(abs, sub(N[e[k]], N[e[k + 4]]))) < 1e-8 for e in mine for k in range(4)))
            _, E, _ = read(o)
            F = surface([e[2] for e in E])
            used = sum(v == 1 for v in F.values())
            base = sum(v == 1 for v in surface([e for p in (1, 2, 3) for e in E0[p]]).values())
            side = 8   # 응집의 옆면(가로 바깥 변) — ratio 조각
            check("%s — 겉면 %d 개(매달린 절점 없음) · [WARN] 없음" % (tag, used), used == (base - side) * ratio ** 2 + side * ratio and "[WARN]" not in log, (used, base, last(log, "WARN")))
            n = lambda e: cross(sub(N[e[1]], N[e[0]]), sub(N[e[-1]], N[e[0]]))
            P = {frozenset(e[:4]): e for e in E0[2]}
            up = sum(dot(n(ring(e[:4])), (0, 0, 1)) > 0 for e in mine)
            check("%s — 자식의 아래 면 감김이 부모와 같다(법선이 위 면 쪽)" % tag, up == len(mine) and all(dot(cross(sub(N0[e[1]], N0[e[0]]), sub(N0[e[2]], N0[e[0]])), (0, 0, 1)) > 0 for e in P.values()), up)
            check("%s — 콘솔이 부모와 자식의 수를 말한다" % tag, "응집 육면체 3 → 육면체 %d(면 방향으로만" % (3 * ratio ** 2) in log and "응집 쐐기 2 → 쐐기 %d(면 방향으로만" % (2 * ratio ** 2) in log, last(log, "응집", "→"))
        rc, o, log = box.run(solid_deck(N0, E0, {2: 19}), refine(ratio, "    target_pids: [2, 3, 1]\n"))
        if check("target_pids 셋(PID 마다 한 번씩) 1:%d — rc 0 · [WARN] 없음" % ratio, rc == 0 and o and "[WARN]" not in log, last(log, "ERROR", "WARN")) or o:
            layers_ok("target_pids 셋 1:%d" % ratio, o, N0, E0[2], 2, ratio, 1, 3)
        rc, o, log = box.run(solid_deck(N0, E0, {2: 2}), refine(ratio))
        n = len([1 for e in read(o)[1] if e[1] == 2]) if o else 0
        check("ELFORM 2 인 같은 파트 1:%d — 예전대로 %d 개(세 방향)" % (ratio, 5 * ratio ** 3), rc == 0 and n == 5 * ratio ** 3 and "응집" not in log, n)

    print("\n[A2] 두께 있는 응집 요소 · 균열 끝 · 돌려 접은 쐐기 · 나란한 변")
    for name, card, kw in (("육면체", HEX, {}), ("돌려 접은 쐐기(N1 = N2)", (1, 1, 3, 4, 5, 5, 7, 8), {}), ("쐐기(N1 = N4)", (1, 2, 3, 1, 5, 6, 7, 5), {}),
                           ("균열 끝(N5 = N1 · N6 = N2)", (1, 2, 3, 4, 1, 2, 7, 8), {}), ("쐐기의 균열 끝(N5 = N1)", (1, 2, 3, 3, 1, 6, 7, 7), {})):
        for ratio in (2, 3):
            rc, o, log = box.run(deck(CUBE, [("*ELEMENT_SOLID", 1, [card])], secs={1: 19}), refine(ratio))
            tag = "%s 1:%d" % (name, ratio)
            if rc or not o:
                check(tag + " — rc 0", False, last(log, "ERROR"))
                continue
            N, E, _ = read(o)
            mine = [e[2] for e in E]
            unit = lambda a, b: tuple(x / dot(sub(b, a), sub(b, a)) ** .5 for x in sub(b, a)) if a != b else (0, 0, 0)
            down = [slots(e[:4]) for e in mine]
            z = {(N[e[k]][2], N[e[k + 4]][2]) for e in mine for k in range(4) if e[k] != e[k + 4]}
            check("%s — 자식 %d · 아래 면의 접힘 꼴 그대로 · 두께 방향 한 겹(z %s)" % (tag, len(mine), sorted(z)[-1:]),
                  len(mine) == ratio ** 2 and set(down) == {slots(card[:4])} and all(a == 0 for a, _ in z) and (len({b for _, b in z}) == 1 or "균열" in name), (len(mine), set(down), z))
            k = next(q for q in (1, 2, 3) if card[q] != card[0])
            check("%s — N1 → N%d 이 부모와 나란하다(재질축)" % (tag, k + 1), all(abs(abs(dot(unit(N[e[0]], N[e[k]]), unit(CUBE[card[0]], CUBE[card[k]]))) - 1) < 1e-6 for e in mine))
            if "균열" in name:
                tip = [n for n in set(card[:4]) & set(card[4:])]
                edge = {n for e in mine for n in e if set(e[:4]) >= {n} and set(e[4:]) >= {n}}
                line = lambda p: all(abs(p[i] - CUBE[tip[0]][i]) < 1e-9 for i in (1, 2))
                check("%s — 균열 끝의 절점은 아래와 위가 함께 쓴다(%d 개)" % (tag, len(edge)), edge == {n for n, p in N.items() if line(p) and (len(tip) > 1 or n in tip)}, sorted(edge))

    print("\n[A3] 응집인지 아는 길 — 섹션 · 인클루드 · 같은 실행의 elform · 재질")
    text = solid_deck(N0, E0, {2: 19})
    sec = "*SECTION_SOLID\n%10d%10d\n" % (2, 19)
    part = "*PART\np2\n%10d%10d%10d\n" % (2, 2, 1)
    assert sec in text and part in text
    coh = "*MAT_COHESIVE_MIXED_MODE_TITLE\ntim\n%10d%10s\n" % (7, "1.0E-9")
    p7 = part.replace("%10d%10d%10d" % (2, 2, 1), "%10d%10d%10d" % (2, 2, 7))
    inc = "*KEYWORD\n%s*END\n"
    cases = [("섹션이 인클루드에", text.replace(sec, "*INCLUDE\nf.k\n"), {"f.k": inc % sec}, "", 20, False),
             ("*PART 와 섹션이 인클루드에", text.replace(sec, "*INCLUDE\nf.k\n").replace(part, ""), {"f.k": inc % (part + sec)}, "", 20, False),
             ("섹션이 없고 재질이 *MAT_COHESIVE_…_TITLE", text.replace(sec, "").replace(part, p7) .replace("*END", coh + "*END"), None, "", 20, True),
             ("ELFORM 이 & 이고 재질이 *MAT_186", text.replace(sec, "*SECTION_SOLID\n%10d%10s\n" % (2, "&ef")).replace(part, p7).replace("*END", coh.replace("COHESIVE_MIXED_MODE_TITLE\ntim", "186") + "*END")
              .replace("*NODE", "*PARAMETER\nIef               2\n*NODE", 1), None, "", 20, True),
             ("섹션이 ELFORM 2 면 재질이 응집이라도 섹션을 따른다", text.replace(sec, sec.replace("19", " 2")).replace(part, p7).replace("*END", coh + "*END"), None, "", 40, False),
             ("인클루드의 섹션이 ELFORM 2 면 재질이 응집이라도 섹션을 따른다", text.replace(sec, "*INCLUDE\nf.k\n").replace(part, p7).replace("*END", coh + "*END"), {"f.k": inc % sec.replace("19", " 2")}, "", 40, False),
             ("섹션이 없고 재질이 *MAT_ELASTIC", text.replace(sec, ""), None, "", 40, False),
             ("ELFORM 칸이 빈 섹션", text.replace(sec, "*SECTION_SOLID\n%10d\n" % 2), None, "", 40, False),
             ("같은 실행의 앞 elform 이 19 로", text.replace(sec, sec.replace("19", " 2")), None, "  - type: elform\n    target_pid: 2\n    target_elform: \"19\"\n", 20, False),
             ("같은 실행의 앞 elform 이 19 → 2 로", text, None, "  - type: elform\n    target_pid: 2\n    target_elform: \"2\"\n", 40, False)]
    for name, t, files, first, want, warned in cases:
        rc, o, log = box.run(t, first + refine(), files=files)
        n = len([1 for e in read(o)[1] if e[1] == 2]) if o else 0
        said = [x for x in log.splitlines() if "[WARN]" in x and "응집 재질" in x and "PID 2" in x]
        check("%s — PID 2 가 %d 개%s" % (name, want, " · 재질로 알았다고 [WARN]" if warned else ""), rc == 0 and n == want and bool(said) == warned, (rc, n, last(log, "ERROR", "WARN")))
    sh = deck(CUBE, [("*ELEMENT_SHELL", 1, [(1, 2, 3, 4)]), ("*ELEMENT_TSHELL", 2, [HEX])], secs={1: 20, 2: 2})
    rc, o, log = box.run(sh, refine())
    got = collections.Counter(e[0] for e in read(o)[1]) if o else {}
    check("셸 섹션의 ELFORM 20 · 두께 셸은 응집이 아니다 — 셸 4 · 두께 셸 8", rc == 0 and got == {"*ELEMENT_SHELL": 4, "*ELEMENT_TSHELL": 8} and "응집" not in log, (rc, got))

    ortho = deck(CUBE, [("*ELEMENT_SOLID", 1, [HEX])], secs={1: 19}, extra=["*MAT_ADD_COHESIVE", "%10d" % 1]).replace(
        "*MAT_ELASTIC\n         1  7.85E-9   210000.       0.3", "*MAT_ORTHOTROPIC_ELASTIC\n         1    1.0E-9     100.0     100.0      50.0       0.1       0.1       0.1\n      40.0      40.0      40.0       0.0\n\n")
    rc, o, log = box.run(ortho, refine())
    check("재질축이 요소 절점(AOPT 0)인 응집 육면체 — 자식의 축은 부모와 같다 · [WARN] 없음", "ORTHOTROPIC" in ortho and rc == 0 and "[WARN]" not in log, last(log, "WARN", "ERROR"))

    print("\n[A4] 못 나누는 꼴 · 옆에서 만나는 솔리드")
    for name, card in (("아래 사각 · 위 삼각", (1, 2, 3, 4, 5, 6, 7, 7)), ("아래와 위가 다른 짝에서 접힘", (1, 2, 3, 3, 5, 5, 6, 7)), ("아래 면이 변으로 접힘", (1, 2, 2, 1, 5, 6, 7, 8)), ("사면체 꼴", (1, 2, 3, 5, 5, 5, 5, 5))):
        rc, o, log = box.run(deck(CUBE, [("*ELEMENT_SOLID", 1, [HEX, card])], secs={1: 20}), refine())
        check("응집 · %s — rc 1 · 산출 없음 · 첫 요소 2 · 까닭" % name, rc == 1 and not o and "응집 요소의 아래 면(N1 ~ N4)과 위 면(N5 ~ N8)" in log and "첫 요소 2" in log, (rc, last(log, "ERROR")))
    N = {**CUBE, **{8 + i: (x + 1, y, z) for i, (x, y, z) in CUBE.items() if i in (2, 3, 6, 7)}}
    side = deck(N, [("*ELEMENT_SOLID", 1, [HEX]), ("*ELEMENT_SOLID", 4, [(2, 10, 11, 3, 6, 14, 15, 7)])], secs={1: 19})
    warn = lambda log: [x.strip() for x in log.splitlines() if "[WARN]" in x]
    rc, o, log = box.run(side, refine())
    check("옆면을 나눠 쓰는 솔리드도 쪼갬 — [WARN] 하나(응집 요소 1개 · PID 1 · 매달린 절점)",
          rc == 0 and len(warn(log)) == 1 and all(w in warn(log)[0] for w in ("응집 요소 1개(PID 1 1개)", "옆면", "매달린 절점")), warn(log))
    rc, o, log = box.run(side, refine(2, "    target_pids: [4]\n"))
    check("그 솔리드만 쪼갬 — 예전의 매달린 절점 [WARN](PID 1 1개)", rc == 0 and len(warn(log)) == 1 and "PID 1 1개" in warn(log)[0] and "옆면" not in warn(log)[0], warn(log))
    rc, o, log = box.run(side, refine(2, "    target_pids: [1]\n"))
    check("응집만 쪼갬 — 쪼갠 것은 면 안의 모서리뿐이라 이웃과 나눠 쓰는 변 둘만 매달린다([WARN] PID 4 1개)", rc == 0 and len(warn(log)) == 1 and "PID 4 1개" in warn(log)[0], warn(log))
    N = {**CUBE, **{20 + i: (x + 1, y + 1, z) for i, (x, y, z) in CUBE.items() if i not in (1, 5)}}
    post = deck(N, [("*ELEMENT_SOLID", 1, [HEX]), ("*ELEMENT_SOLID", 4, [(3, 22, 23, 24, 7, 26, 27, 28)])], secs={1: 19})
    rc, o, log = box.run(post, refine(2, "    target_pids: [1]\n"))
    check("두께 방향 모서리 하나만 나눠 쓰는 이웃 — 그 모서리는 나누지 않으니 [WARN] 없음", rc == 0 and not warn(log), warn(log))
    stack = {**CUBE, **{i + 8: (x, y, z + 1) for i, (x, y, z) in CUBE.items() if i > 4}, 20: (1, 0, .5)}
    rc, o, log = box.run(deck(stack, [("*ELEMENT_SOLID", 1, [HEX])], secs={1: 19}, extra=["*ELEMENT_BEAM", "%8d%8d%8d%8d" % (9, 9, 2, 6)]), refine())
    check("이웃이 없는 응집 하나 — [WARN] 없음", rc == 0 and not warn(log), warn(log))


# ── [B] 세그먼트 ──
def block(n=2, seed=9, amp=.08):
    """PID 1(아래 겹) · PID 2(위 겹)의 비뚤어진 육면체 n × n × 2 와 옆에 떨어진 쐐기(PID 3)."""
    rng = random.Random(seed)
    N, at = {}, {}
    ids = list(range(1, 100))
    rng.shuffle(ids)
    for k in range(3):
        for j in range(n + 1):
            for i in range(n + 1):
                at[i, j, k] = q = ids[len(N)]
                N[q] = tuple(c + rng.uniform(-amp, amp) for c in (i, j, k))
    cube = lambda i, j, k: tuple(at[i + a, j + b, k + c] for a, b, c in ((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)))
    E = {k + 1: [cube(i, j, k) for j in range(n) for i in range(n)] for k in (0, 1)}
    wed = []
    for p in SHAPES["쐐기"][1]:
        wed.append(ids[len(N)])
        N[wed[-1]] = tuple(round(c + d, 9) for c, d in zip(p, (6, 0, 0)))
    E[3] = [tuple(wed[k - 1] for k in SHAPES["쐐기"][0])]
    return {k: tuple(round(c, 9) for c in p) for k, p in N.items()}, E


def top(e, turn=0):
    """육면체의 위 면(바깥 감김) — turn 칸 돌려 적는다."""
    f = [e[k] for k in (4, 5, 6, 7)]
    return tuple(f[turn:] + f[:turn])


def face_deck(cards_, ratio_pids=None, long=False, **kw):
    N, E = block()
    return N, E, solid_deck(N, E, {}, extra=cards_, **kw)


def seg(v, a=(), w=10):
    return "".join("%*d" % (w, x) for x in v) + "".join("%*s" % (w, x) for x in a)


def nodes_of(rows, w=10, at=0):
    return [tuple(int(c or 0) for c in cells(r, w)[at:at + 4]) for r in rows]


def same_load(tag, rows0, rows1, N0, N1, ratio, F, sign=True):
    """자식 줄의 수 · 새 메시의 겉면인가 · 총 힘과 원점 모멘트 · 부모마다 법선."""
    f0, f1 = total(rows0, N0), total(rows1, N1)
    check("%s — %d → %d 줄 · 저마다 새 메시의 겉면이다" % (tag, len(rows0), len(rows1)),
          len(rows1) == len(rows0) * ratio ** 2 and len({frozenset(r) for r in rows1}) == len(rows1) and all(F.get(frozenset(ring(r))) == 1 for r in rows1),
          [r for r in rows1 if F.get(frozenset(ring(r))) != 1][:3])
    check("%s — 단위 압력의 총 힘 · 원점 모멘트가 쪼개기 앞과 같다" % tag, near(f1, f0), (f0, f1))
    n = lambda r, N: cross(sub(N[ring(r)[1]], N[ring(r)[0]]), sub(N[ring(r)[-1]], N[ring(r)[0]]))
    bad = [r for k, r in enumerate(rows1) if dot(n(r, N1), n(rows0[k // ratio ** 2], N0)) <= 0]
    check("%s — 자식의 법선이 부모와 같은 쪽" % tag, not bad, bad[:3])


def part_b(box):
    print("\n[B] 세그먼트 — 자식 면 · 총 힘 · 모멘트 · 나머지 칸")
    N0, E = block()
    tops = [top(e, k) for k, e in enumerate(E[2])]
    tri = (E[3][0][4], E[3][0][5], E[3][0][6], E[3][0][6])   # 쐐기의 위 삼각 — N4 = N3
    tri2 = (E[3][0][0], E[3][0][2], E[3][0][1], 0)   # 아래 삼각 — 넷째 칸 0
    side = tuple(E[1][0][k] for k in (0, 1, 5, 4))
    wall = tuple(E[3][0][k] for k in (0, 1, 5, 4))
    attr = [("%d.5" % k, "0", "7", "") for k in range(4)]
    plain = ["*SET_SEGMENT", "%10d%10s%10s" % (11, "0.1", "0.2")] + [seg(t, a) for t, a in zip(tops, attr)]
    titled = ["*SET_SEGMENT_TITLE", "top faces 1 2 3 4", "%10d" % 12, seg(tri), seg(side, ("1.0",)), seg(wall)]
    loads = ["*LOAD_SEGMENT", "%10d%10s%10s" % (3, "2.5", "0.01") + seg(tops[0]), "%10d%10s%10s" % (4, "-1.0", "") + seg(tri), "%10d%10s%10s" % (5, "1.0", "") + seg(tri2)]
    extra = plain + titled + loads
    text = solid_deck(N0, E, {}, extra=extra)
    for ratio in (2, 3):
        rc, o, log = box.run(text, refine(ratio))
        if rc or not o:
            check("1:%d — rc 0" % ratio, False, last(log, "ERROR"))
            continue
        N, S, _ = read(o)
        F = surface([e[2] for e in S])
        r2 = ratio ** 2
        b = cards(o, "*SET_SEGMENT")
        check("1:%d — 묶음 둘 · 키워드 · 번호 줄 · 제목 줄 그대로" % ratio, [x[0] for x in b] == ["*SET_SEGMENT", "*SET_SEGMENT_TITLE"] and b[0][1][0] == plain[1] and b[1][1][:2] == titled[1:3], [x[1][:2] for x in b])
        same_load("SET 11(위 면 넷 · 돌려 적은 차례) 1:%d" % ratio, tops, nodes_of(b[0][1][1:]), N0, N, ratio, F)
        check("SET 11 1:%d — A1 ~ A4 는 부모의 것" % ratio, [tuple((cells(r, 10) + [""] * 4)[4:8]) for r in b[0][1][1:]] == [a for a in attr for _ in range(r2)], b[0][1][1:4])
        same_load("SET 12(삼각 N4 = N3 · 옆면 · 쐐기 옆면) 1:%d" % ratio, [tri, side, wall], nodes_of(b[1][1][2:]), N0, N, ratio, F)
        got = nodes_of(b[1][1][2:])[:r2]
        check("SET 12 1:%d — 삼각형의 자식은 N4 = N3 그대로" % ratio, all(r[2] == r[3] for r in got) and all(len(set(r)) == 4 for r in nodes_of(b[1][1][2 + r2:])), got[:3])
        L = [r for x in cards(o, "*LOAD_SEGMENT") for r in x[1]]
        same_load("*LOAD_SEGMENT 1:%d" % ratio, [tops[0], tri, tri2], nodes_of(L, at=3), N0, N, ratio, F)
        check("*LOAD_SEGMENT 1:%d — LCID · SF · AT 는 부모의 것 · 삼각형의 넷째 칸 0 은 0 그대로" % ratio,
              [tuple(cells(r, 10)[:3]) for r in L] == [x for x in (("3", "2.5", "0.01"), ("4", "-1.0", ""), ("5", "1.0", "")) for _ in range(r2)] and all(r[3] == 0 for r in nodes_of(L, at=3)[2 * r2:]), L[::r2])
        # 부모의 N1 → N2 와 자식의 N1 → N2 가 나란하다(미끄럼 · 전단 방향의 기준) — 평평한 쐐기의 면
        u = lambda a, b: tuple(x / dot(sub(b, a), sub(b, a)) ** .5 for x in sub(b, a))
        check("1:%d — 자식의 N1 → N2 가 부모와 나란하다" % ratio, all(abs(abs(dot(u(N[r[0]], N[r[1]]), u(N0[p[0]], N0[p[1]]))) - 1) < 1e-6 for p, q in ((tri, got), (wall, nodes_of(b[1][1][2:])[2 * r2:])) for r in q))
        said = [x for x in log.splitlines() if "세그먼트 10 개를 자식 면 %d 개로" % (10 * r2) in x]
        check("1:%d — 바꾼 면 수를 한 줄로 말한다" % ratio, len(said) == 1 and all(w in said[0] for w in ("*SET_SEGMENT 11(4 → %d)" % (4 * r2), "*SET_SEGMENT_TITLE 12(3 → %d)" % (3 * r2), "*LOAD_SEGMENT(3 → %d)" % (3 * r2))) and "[WARN]" not in log, (said, last(log, "WARN")))

    print("\n[B2] 일부만 쪼갬 · target_pids · 안쪽 면")
    inner = top(E[1][0])   # PID 1 과 PID 2 가 나눠 쓰는 면
    extra = ["*SET_SEGMENT", "%10d" % 11] + [seg(t) for t in tops] + ["*SET_SEGMENT", "%10d" % 12, seg(inner)] + ["*SET_SEGMENT", "%10d" % 13, seg(tri)]
    text = solid_deck(N0, E, {}, extra=extra)
    for item, want in (("    target_pid: 1\n", (4, 4, 1)), ("    target_pid: 2\n", (16, 4, 1)), ("    target_pids: [1, 2]\n", (16, 4, 1)), ("    target_pids: [2, 1, 3]\n", (16, 4, 4)), ("    target_pid: 3\n", (4, 1, 4))):
        rc, o, log = box.run(text, refine(2, item))
        b = cards(o, "*SET_SEGMENT") if o else []
        got = tuple(len(x[1]) - 1 for x in b)
        check("%s — 위 면 · 두 파트 사이 면 · 쐐기 면의 줄 수 %s" % (item.strip(), want), rc == 0 and got == want, (rc, got))
        keep = [r for x, w, k in zip(b, want, (4, 1, 1)) if w == k for r in x[1]]
        check("%s — 쪼개지 않은 요소의 면은 글자까지 그대로" % item.strip(), all(r in extra for r in keep) and (want[0] == 4) == (set(nodes_of(b[0][1][1:])) == set(tops)), keep[:3])
    N1, E1, _ = read(o)
    rc, o, log = box.run(solid_deck(N0, E, {}, extra=extra), refine(3, "    target_pids: [1, 2]\n"))
    N1, S, _ = read(o)
    cut = collections.Counter(frozenset(r) for e in S if e[1] in (1, 2) for r in rings(e[2]))
    rows1 = nodes_of(cards(o, "*SET_SEGMENT")[1][1][1:])
    check("안쪽 면 1:3 — 자식 아홉이 두 파트가 나눠 쓰는 면이다 · 총 힘 같음", len(rows1) == 9 and all(cut[frozenset(r)] == 2 for r in rows1) and near(total(rows1, N1), total([inner], N0)), rows1[:3])

    print("\n[B3] 카드 꼴 — LONG · 쉼표 · `+` · _ID · GENERAL · NONUNIFORM · FLUX")
    wide = lambda v, a=(): seg(v, a, 20)
    head = ["*SET_SEGMENT", "11,0.,0.,0.,0."] + [",".join(map(str, t)) + ",1.5" for t in tops]
    plus = ["*SET_SEGMENT+", "%20d" % 11] + [wide(t, ("1.5",)) for t in tops]
    for name, ex, w in (("쉼표 줄", head, 10), ("`+` 키워드(20 칸)", plus, 20)):
        rc, o, log = box.run(solid_deck(N0, E, {}, extra=ex), refine())
        N, S, _ = read(o)
        b = cards(o, "*SET_SEGMENT")[0]
        rows = nodes_of(b[1][1:], w)
        check("%s — 줄 16 · A1 1.5 · 총 힘 같음 · 꼴 그대로" % name, rc == 0 and len(rows) == 16 and near(total(rows, N), total(tops, N0)) and all(cells(r, w)[4] == "1.5" and ("," in r) == (w == 10) for r in b[1][1:]) and b[0] == ex[0], b[1][1:3])
    rc, o, log = box.run(solid_deck(N0, E, {}, extra=["*LOAD_SEGMENT_ID", "%10dskin pressure" % 77, "%10d%10s%10s" % (3, "2.5", "0.0") + seg(tops[0]), "*LOAD_SEGMENT_ID", "%10dother" % 78, "%10d%10s%10s" % (3, "1.0", "") + seg(tri)]), refine(3))
    b = cards(o, "*LOAD_SEGMENT")
    N, S, _ = read(o)
    rows = nodes_of([r for k, x in b for r in (x[1:] if k.endswith("_ID") else x)], at=3)
    check("*LOAD_SEGMENT_ID — 번호를 단 블록은 첫 자식만 · 나머지 여덟은 바로 뒤의 *LOAD_SEGMENT · 번호가 겹치지 않는다",
          [(k, len(x)) for k, x in b] == [("*LOAD_SEGMENT_ID", 2), ("*LOAD_SEGMENT", 8)] * 2 and [b[0][1][0][:10], b[2][1][0][:10]] == ["%10d" % 77, "%10d" % 78], [(k, len(x)) for k, x in b])
    check("*LOAD_SEGMENT_ID — 총 힘 같음", near(total(rows, N), total([tops[0], tri], N0)), len(rows))
    gen = ["*SET_SEGMENT_GENERAL", "%10d" % 21, "%-10s" % "PART" + "%10d" % 2, "%-10s" % "DSEG" + seg(tops[1]), "%-10s" % "SEG" + seg(side, ("4.0",))]
    rc, o, log = box.run(solid_deck(N0, E, {}, extra=gen), refine())
    rows = cards(o, "*SET_SEGMENT")[0][1]
    N, S, _ = read(o)
    d = nodes_of([r for r in rows if r.startswith("DSEG")], at=1)
    a = [r for r in rows if r.startswith("SEG")]
    check("GENERAL — PART 줄 그대로 · DSEG 4 줄(뺄 면의 자식) · SEG 4 줄(A1 4.0)", rows[1] == gen[2] and len(d) == len(a) == 4 and all(cells(r, 10)[5] == "4.0" for r in a) and near(total(d, N), total([tops[1]], N0))
          and near(total(nodes_of(a, at=1), N), total([side], N0)), rows)
    press = {0: 1.0, 1: 2.0, 2: 4.0, 3: 3.0}
    q = tops[2]
    non = ["*LOAD_SEGMENT_NONUNIFORM", "%10d%10s%10s%10s%10d" % (3, "2.0", "0.0", "", 0), seg(q), "".join("%10.1f" % press[k] for k in range(4)), "%10d%10s" % (3, "1.0"), seg(tops[3]), "%10.1f" % 5.0 * 4]
    rc, o, log = box.run(solid_deck(N0, E, {}, extra=non), refine(3))
    N, S, _ = read(o)
    L = [r for x in cards(o, "*LOAD_SEGMENT") for r in x[1]]
    rows, val = nodes_of(L[1::3]), [[float(c) for c in cells(r, 10)[:4]] for r in L[2::3]]
    check("NONUNIFORM 1:3 — 세 줄 묶음 18 개 · 첫 줄(LCID · SF)은 부모의 것", len(L) == 54 and L[0::3] == [non[1]] * 9 + [non[4]] * 9, L[:4])
    check("NONUNIFORM 1:3 — 꼭짓점 압력을 보간해 총 힘 · 모멘트가 쪼개기 앞의 쌍선형 분포와 같다", near(total(rows[:9], N, val[:9]), exact(q, N0, press)), (total(rows[:9], N, val[:9]), exact(q, N0, press)))
    check("NONUNIFORM 1:3 — 고른 압력은 글자까지 그대로", L[2 + 27::3] == [non[6]] * 9, L[29:33])
    flux = ["*BOUNDARY_FLUX_SEGMENT", seg(tri), "%10d%10.1f%10.1f%10.1f%10.1f%10d%10d" % (0, 1, 4, 7, 7, 0, 0)]
    rc, o, log = box.run(solid_deck(N0, E, {}, extra=flux), refine())
    N, S, _ = read(o)
    L = [r for x in cards(o, "*BOUNDARY_FLUX") for r in x[1]]
    f = lambda p, v=[N0[k] for k in tri[:3]]: next(1 * a + 4 * b + 7 * c for a, b, c in [bary(p, v)])
    check("*BOUNDARY_FLUX_SEGMENT 1:2 — 꼭짓점 유속이 부모의 선형 분포 위에 있다", len(L) == 8 and all(abs(float(cells(L[2 * k + 1], 10)[1 + j]) - f(N[n])) < 1e-6 for k in range(4) for j, n in enumerate(nodes_of(L[::2])[k])), L[:4])

    cardsets = {"*LOAD_BLAST_SEGMENT": ("%10d%s%10d" % (1, seg(tops[0]), 9), 1, 1), "*BOUNDARY_CONVECTION_SEGMENT": (seg(tops[0]) + "\n%10d%10s" % (3, "2.0"), 0, 2),
                "*BOUNDARY_RADIATION_SEGMENT": (seg(tops[0], ("1",)) + "\n%10d%10s" % (3, "2.0"), 0, 2),
                "*BOUNDARY_RADIATION_SEGMENT_VF_CALCULATE": (seg(tops[0], ("2", "0", "0")) + "\n%10d%10s" % (3, "0.5"), 0, 2)}
    for name, (card, at, per) in cardsets.items():
        rc, o, log = box.run(solid_deck(N0, E, {}, extra=[name] + card.split("\n")), refine(3))
        N, S, _ = read(o)
        L = cards(o, name)[0][1]
        rows = nodes_of(L[::per], at=at)
        rest = [[c for k, c in enumerate(cells(r, 10)) if not at <= k < at + 4] for r in L[::per]]
        check("%s 1:3 — 묶음 아홉 · 총 힘 같음 · 나머지 칸 · 딸린 줄은 부모의 것 · 말 없음" % name, len(L) == 9 * per and near(total(rows, N), total([tops[0]], N0))
              and all(x == [c for k, c in enumerate(cells(card.split("\n")[0], 10)) if not at <= k < at + 4] for x in rest) and (per == 1 or L[1::2] == [card.split("\n")[1]] * 9) and "[WARN]" not in log, (L[:4], last(log, "WARN")))
    view = ["*BOUNDARY_RADIATION_SEGMENT_VF_READ", seg(tops[0], ("2", "0", "0")), "%10d%10s" % (3, "0.5")]
    rc, o, log = box.run(solid_deck(N0, E, {}, extra=view), refine())
    w = [x for x in log.splitlines() if "[WARN]" in x]
    check("*BOUNDARY_RADIATION_SEGMENT_VF_READ — 나누되 viewfl 파일의 차례가 어긋난다고 [WARN]", rc == 0 and len(cards(o, view[0])[0][1]) == 8 and len(w) == 1 and "viewfl" in w[0], w)

    print("\n[B4] 셸 · 응집의 옆면 · 2 차원 선분 · LONG 덱")
    shell = deck(CUBE, [("*ELEMENT_SHELL", 1, [(5, 6, 7, 8), (1, 2, 3, 3)])], extra=["*SET_SEGMENT", "%10d" % 5, seg((8, 7, 6, 5)), seg((1, 2, 3, 3))])
    rc, o, log = box.run(shell, refine(3))
    N, S, _ = read(o)
    rows = nodes_of(cards(o, "*SET_SEGMENT")[0][1][1:])
    q = {frozenset(e[2][:4]) for e in S}
    check("셸 면(뒤집어 적은 사각 · 삼각) 1:3 — 18 줄이 저마다 셸 자식이고 감김은 세그먼트의 것", len(rows) == 18 and {frozenset(r) for r in rows} == q and near(total(rows, N), total([(8, 7, 6, 5), (1, 2, 3, 3)], CUBE)), rows[:3])
    for ratio in (2, 3):
        coh = deck(CUBE, [("*ELEMENT_SOLID", 1, [HEX])], secs={1: 19}, extra=["*SET_SEGMENT", "%10d" % 5, seg((1, 2, 6, 5)), seg((7, 3, 2, 6)), seg((5, 6, 7, 8))])
        rc, o, log = box.run(coh, refine(ratio))
        N, S, _ = read(o)
        rows = nodes_of(cards(o, "*SET_SEGMENT")[0][1][1:])
        F = surface([e[2] for e in S])
        check("응집의 옆면 둘 · 위 면 1:%d — %d · %d · %d 줄이 저마다 새 메시의 면 · 총 힘 같음" % (ratio, ratio, ratio, ratio ** 2),
              len(rows) == 2 * ratio + ratio ** 2 and all(F.get(frozenset(r)) == 1 for r in rows) and near(total(rows, N), total([(1, 2, 6, 5), (7, 3, 2, 6), (5, 6, 7, 8)], CUBE)), rows)
    N = {**CUBE, **{8 + i: (x + 1, y, z) for i, (x, y, z) in CUBE.items() if i in (2, 3, 6, 7)}}
    for order in ((1, 19), (19, 1)):   # 두 파트의 차례와 상관없이
        joint = deck(N, [("*ELEMENT_SOLID", 1, [HEX]), ("*ELEMENT_SOLID", 2, [(2, 10, 11, 3, 6, 14, 15, 7)])], secs=dict(zip((1, 2), order)), extra=["*SET_SEGMENT", "%10d" % 5, seg((2, 3, 7, 6))])
        rc, o, log = box.run(joint, refine())
        rows = nodes_of(cards(o, "*SET_SEGMENT")[0][1][1:])
        check("응집의 옆면이 쪼갠 솔리드의 면이기도 하면 솔리드 쪽 — 4 줄(ELFORM %d · %d)" % order, len(rows) == 4 and near(total(rows, read(o)[0]), total([(2, 3, 7, 6)], N)), rows)
    line = deck(CUBE, [("*ELEMENT_SHELL", 1, [(1, 2, 3, 4)])], secs={1: 13}, extra=["*LOAD_SEGMENT", "%10d%10s%10s%10d%10d%10d%10d" % (3, "1.0", "", 1, 2, 0, 0), "*SET_SEGMENT", "%10d" % 5, "%10d%10d" % (4, 3)])
    rc, o, log = box.run(line, refine(3))
    N, S, _ = read(o)
    L = nodes_of(cards(o, "*LOAD_SEGMENT")[0][1], at=3)
    M = [tuple(int(c) for c in cells(r, 10)[:2]) for r in cards(o, "*SET_SEGMENT")[0][1][1:]]
    run = lambda v, y: [N[a][:2] + N[b][:2] for a, b in v] and all(abs(N[a][0] - k / 3) < 1e-6 and abs(N[b][0] - (k + 1) / 3) < 1e-6 and N[a][1] == N[b][1] == y for k, (a, b) in enumerate(v))
    check("2 차원 덱의 선분(N3 = N4 = 0 · 빈 칸) 1:3 — 세 줄씩, 부모의 방향으로 잇는다", len(L) == len(M) == 3 and run([r[:2] for r in L], 0) and run(M, 1) and all(r[2:] == (0, 0) for r in L), (L, M))

    print("\n[B5] 같은 실행의 앞 단계가 지은 묶음 · 고치지 못하는 것은 [WARN]")
    base = solid_deck(N0, E, {})
    one = "      - part: 2\n        mode: pressure\n        value: 3.0\n        direction: [0, 0, 1]\n        select: direction\n        angle: 30.0\n"
    grip = "  - type: contact\n    contacts:\n      - action: create\n        type: tied\n        tolerance: 0.2\n        slave: { pid: 2, facing: true, as_segment: true }\n        master: { pid: 4, facing: true, as_segment: true }\n"
    N2 = {**N0, **{100 + k: (-1 + 4 * x, -1 + 4 * y, 2.12 + z) for k, (x, y, z) in CUBE.items()}}
    lid = deck(N2, [("*ELEMENT_SOLID", pid, e) for pid, e in E.items()] + [("*ELEMENT_SOLID", 4, [tuple(100 + k for k in HEX)])])
    for name, text, first in (("load(압력)", base, "  - type: load\n    loads:\n" + one), ("contact(tied · as_segment)", lid, grip)):
        rc, o0, log = box.run(text, first)
        old = [nodes_of(x[1][2 if "_TITLE" in x[0] else 1:]) for x in cards(o0, "*SET_SEGMENT")] if o0 else []
        n0 = read(o0)[0] if o0 else {}
        rc, o, log = box.run(text, first + refine(2, "    target_pid: 2\n"))
        now = [nodes_of(x[1][2 if "_TITLE" in x[0] else 1:]) for x in cards(o, "*SET_SEGMENT")] if o else []
        N = read(o)[0] if o else {}
        check("앞 %s 가 지은 *SET_SEGMENT — PID 2 의 면마다 자식 넷으로 · 총 힘 같음 · 다른 파트의 면은 그대로" % name,
              rc == 0 and old and len(old[0]) >= 4 and len(now) == len(old) and len(now[0]) == 4 * len(old[0]) and near(total(now[0], N), total(old[0], n0)) and now[1:] == old[1:], (rc, [len(x) for x in old], [len(x) for x in now], last(log, "ERROR")))
    cover = "  - type: offset\n    source_pid: 2\n    element_type: shell\n    thickness: 0.2\n    offset_direction: +z\n    connection_mode: tied\n    new_pid: 9\n    material_card: |\n      *MAT_ELASTIC\n      %10s%10s%10s%10s\n" % ("@MID@", "1.0E-9", "100.0", "0.3")
    rc, o0, log = box.run(base, cover)
    old = {int(x[1][0]): nodes_of(x[1][1:]) for x in cards(o0, "*SET_SEGMENT")} if o0 else {}
    n0 = read(o0)[0] if o0 else {}
    rc, o, log = box.run(base, cover + refine(2, "    target_pid: 2\n"))
    now = {int(x[1][0]): nodes_of(x[1][1:]) for x in cards(o, "*SET_SEGMENT")} if o else {}
    N = read(o)[0] if o else {}
    want = {sid: 4 if all(n in N0 for r in rows for n in r) else 1 for sid, rows in old.items()}
    check("앞 offset(셸 층 · tied)이 지은 *SET_SEGMENT(덧붙인 블록) — 원본 면은 자식 넷으로 · 새 층의 면은 그대로 · 총 힘 같음", rc == 0 and sorted(want.values()) == [1, 4]
          and set(now) == set(old) and all(len(now[k]) == want[k] * len(old[k]) and near(total(now[k], N), total(old[k], n0)) for k in old), (rc, want, {k: len(v) for k, v in now.items()}, last(log, "ERROR")))
    warn = lambda log: [x.strip() for x in log.splitlines() if "[WARN]" in x]
    inc = "*KEYWORD\n*SET_SEGMENT\n%10d\n%s\n%s\n%s\n*END\n" % (31, seg(tops[0]), seg(tops[1]), seg(tri))
    rc, o, log = box.run(base.replace("*END", "*INCLUDE\nseg.k\n*END"), refine(2, "    target_pid: 2\n"), files={"seg.k": inc})
    w = [x for x in warn(log) if "인클루드 안의 세그먼트" in x]
    check("인클루드 안의 세그먼트 — 고치지 않고 두 줄이 남는다고 말한다(쪼개지 않은 쐐기의 줄은 세지 않는다) · flatten_includes", rc == 0 and len(w) == 1 and "2 줄(「seg.k」 2 줄)" in w[0] and "flatten_includes" in w[0], warn(log))
    rc, o, log = box.run(base.replace("*END", "*INCLUDE\nseg.k\n*END"), refine(2, "    target_pid: 2\n"), files={"seg.k": inc}, head="flatten_includes: true\n")
    rows = nodes_of(cards(o, "*SET_SEGMENT")[0][1][1:]) if o else []
    check("펼치면 여덟 + 한 줄 · 말 없음", rc == 0 and len(rows) == 9 and not [x for x in warn(log) if "세그먼트" in x], (rc, len(rows), warn(log)))
    diag = (tops[0][0], tops[0][1], E[2][0][2], E[2][0][3])   # 요소를 비스듬히 가로지르는 넷 — 면이 아니다
    gen = "*SET_SEGMENT_GENERAL\n%10d\n%-10s%s%10s%10s%10s%10s\n"
    cross4 = (tops[0][0], tops[0][2], tops[0][1], tops[0][3])   # 요소의 면이지만 고리가 꼬였다
    cases = [("고리가 꼬인 네 절점", "*SET_SEGMENT\n%10d\n%s\n" % (41, seg(cross4)), "나누지 못해 그대로", seg(cross4)),
             ("요소의 면이 아닌 네 절점", "*SET_SEGMENT\n%10d\n%s\n" % (41, seg(diag)), "나누지 못해 그대로", seg(diag)),
             ("2차 면(8 절점)", "*LOAD_SEGMENT\n%10d%10s%10s%s%10d\n%10d%10d%10d\n" % (3, "1.0", "", seg(tops[0]), 1, 2, 3, 4), "나누지 못해 그대로", None),
             ("딸린 값이 & 인 NONUNIFORM", "*LOAD_SEGMENT_NONUNIFORM\n%10d%10s\n%s\n%10s%10s%10s%10s\n" % (3, "1.0", seg(tops[0]), "&pa", "1.0", "1.0", "1.0"), "나누지 못해 그대로", seg(tops[0])),
             ("GENERAL 의 PSLDF3(쪼갠 파트)", gen % ((42, "PSLDF3", "%10d" % 2) + ("",) * 4), "번호로 적은 *SET_SEGMENT_GENERAL PSLDF3", None),
             ("GENERAL 의 SET_SLDF2", gen % ((42, "SET_SLDF2", "%10d" % 2) + ("",) * 4), "번호로 적은 *SET_SEGMENT_GENERAL SET_SLDF2", None),
             ("칸이 & 인 줄", "*SET_SEGMENT\n%10d\n%10s%10d%10d%10d\n" % ((43, "&n1") + tops[0][1:]), "읽지 못한 면", None)]
    for name, card, word, keep in cases:
        rc, o, log = box.run(base.replace("*NODE", "*PARAMETER\nIn1      %10d\nRpa             1.0\n*NODE" % tops[0][0], 1).replace("*END", card + "*END"), refine(2, "    target_pid: 2\n"))
        w = [x for x in warn(log) if word in x]
        check("%s — [WARN] 하나 · 줄은 그대로" % name, rc == 0 and len(w) == 1 and o and all(x in open(o).read() for x in card.strip().split("\n")[1:]), (rc, warn(log), last(log, "ERROR")))
    rc, o, log = box.run(base.replace("*END", gen % ((42, "PSLDF3", "%10d" % 3) + ("",) * 4) + "*END"), refine(2, "    target_pid: 2\n"))
    check("쪼개지 않은 파트의 PSLDF3 은 말하지 않는다", rc == 0 and not [x for x in warn(log) if "번호로" in x], warn(log))
    ef = "*SET_SEGMENT\n%10d\n%s\n*LOAD_SEGMENT_SET_NONUNIFORM\n%10d%10d%10s%10s%10s%10s\n%10d%10.1f%10.1f%10.1f%10d%10.1f%10.1f%10.1f\n"
    ef = ef % (51, seg(tops[0]), 51, 3, "1.0", "", "", "EF2", 0, 1, 0, 0, 0, 0, 1, 0)
    rc, o, log = box.run(base.replace("*END", ef + "*END"), refine(2, "    target_pid: 2\n"))
    w = [x for x in warn(log) if "번호로 적은" in x and "EF2" in x]
    rc2, o, log2 = box.run(base.replace("*END", ef + "*END"), refine(2, "    target_pid: 3\n"))
    check("나눈 세트의 변을 번호로 적은 하중(EF2) — [WARN] · 나누지 않은 세트면 말 없음", rc == rc2 == 0 and len(w) == 1 and not [x for x in warn(log2) if "번호로" in x], (warn(log), warn(log2)))
    rc, o, log = box.run(base, refine())
    check("세그먼트가 없는 덱 — 세그먼트 말 없음", rc == 0 and "세그먼트" not in log, last(log, "세그먼트"))


# ── [C] 인클루드에만 있는 파트 ──
def part_c(box):
    print("\n[C] 파트를 적지 않은 단계 — 인클루드에만 있는 파트가 있으면 rc 1")
    N = {**CUBE, **{8 + i: (x + 3, y, z) for i, (x, y, z) in CUBE.items()}}
    whole = deck(N, [("*ELEMENT_SOLID", 1, [HEX])])
    other = "*KEYWORD\n*ELEMENT_SOLID\n%8d%8d%s\n*PART\nout\n%10d%10d%10d\n*END\n" % (90, 7, "".join("%8d" % v for v in range(9, 17)), 7, 1, 1)
    text = whole.replace("*END", "*INCLUDE\nother.k\n*END")
    ops = {"refine": "", "hex20": "", "split": "    direction: z\n    divisions: 2\n", "disconnect": "    mode: full\n", "elform(2차로 올림)": "    target_elform: \"23\"\n",
           "fillet": "    radius: 0.2\n"}
    for name, body in ops.items():
        op = name.split("(")[0]
        y = "  - type: %s\n%s" % (op, body)
        rc, o, log = box.run(text, y, files={"other.k": other})
        e = " ".join(x for x in log.splitlines() if "ERROR" in x)
        check("%s — rc 1 · 산출 없음 · PID 7 · 파일 이름 · 두 길" % name, rc == 1 and not o and all(w in e for w in ("PID 7", "other.k", "flatten_includes: true", "target_pid", "PID 1")), (rc, e[:300]))
        rc, o, log = box.run(text, y + ("    target_pid: 1\n"), files={"other.k": other})
        check("%s — target_pid 로 주 덱의 파트를 적으면 rc 0" % name, rc == 0 and o, (rc, last(log, "ERROR")))
        rc, o, log = box.run(text, y, files={"other.k": other}, head="flatten_includes: true\n")
        check("%s — 펼치면 rc 0" % name, rc == 0 and o, (rc, last(log, "ERROR")))
        rc, o, log = box.run(whole, y)
        check("%s — 인클루드가 없으면 rc 0" % name, rc == 0 and o, (rc, last(log, "ERROR")))
    for name, y, word in (("elform(섹션만)", "  - type: elform\n    target_elform: \"2\"\n", "PID 7"),
                          ("load(파트를 적은 단계)", "  - type: load\n    loads:\n      - part: 1\n        mode: pressure\n        value: 1.0\n        direction: [0, 0, 1]\n        select: direction\n", "")):
        rc, o, log = box.run(text, y, files={"other.k": other})
        check("%s — 요소를 고치지 않으니 전과 같이 rc 0" % name, rc == 0 and o and (not word or any("[WARN]" in x and word in x for x in log.splitlines())), (rc, last(log, "ERROR", "WARN")))
    # 파트 사이를 나누는 단계는 파트를 적는 길이 없다(한 파트를 적으면 「no inter-part faces」) — 펼치는 길만 말한다
    two = {**CUBE, **{8 + i: (x, y, z + 1) for i, (x, y, z) in CUBE.items() if z}}
    pair = deck({**two, **{20 + i: (x + 3, y, z) for i, (x, y, z) in CUBE.items()}}, [("*ELEMENT_SOLID", 1, [HEX]), ("*ELEMENT_SOLID", 2, [HEX[4:] + tuple(8 + v for v in HEX[4:])])])
    for mode in ("czm", "mefem"):
        y = "  - type: disconnect\n    mode: %s\n" % mode
        far = other.replace("".join("%8d" % v for v in range(9, 17)), "".join("%8d" % v for v in range(21, 29)))
        rc, o, log = box.run(pair.replace("*END", "*INCLUDE\nother.k\n*END"), y, files={"other.k": far})
        e = " ".join(x for x in log.splitlines() if "ERROR" in x)
        check("disconnect %s — rc 1 · PID 7 · 파일 이름 · 펼치는 길만" % mode, rc == 1 and not o and all(w in e for w in ("PID 7", "other.k", "flatten_includes: true", "나눌 면이 없다")) and "두 길" not in e, (rc, e[:300]))
        rc, o, log = box.run(pair.replace("*END", "*INCLUDE\nother.k\n*END"), y, files={"other.k": far}, head="flatten_includes: true\n")
        check("disconnect %s — 펼치면 rc 0" % mode, rc == 0 and o and "1 interface faces" in log, (rc, last(log, "ERROR")))
    cardonly = "*KEYWORD\n*MAT_ELASTIC\n%10d%10s%10s%10s\n*END\n" % (9, "1.0E-9", "100.0", "0.3")
    rc, o, log = box.run(text, refine(), files={"other.k": cardonly})
    check("요소가 없는 인클루드(재질만)는 상관없다 — rc 0", rc == 0 and o and len(read(o)[1]) == 8, (rc, last(log, "ERROR")))
    rc, o, log = box.run(text, "  - type: refine\n    ratio: 2\n", cmd="refine", files={"other.k": other})
    check("단독 refine 도 rc 1", rc == 1 and not o and "PID 7" in log, (rc, last(log, "ERROR")))


# ── [D] 두 줄로 적은 *ELEMENT_TSHELL ──
def part_d(box):
    print("\n[D] 두 줄로 적은 *ELEMENT_TSHELL — rc 1 · 줄 수 · info 는 [WARN]")
    N = {**CUBE, **{8 + i: (x + 3, y, z) for i, (x, y, z) in CUBE.items()}, **{16 + i: (x + 6, y, z) for i, (x, y, z) in CUBE.items()}}
    good = deck(N, [("*ELEMENT_SOLID", 1, [HEX]), ("*ELEMENT_TSHELL", 3, [tuple(range(9, 17)), tuple(range(17, 25))])])
    a, b = ("%8d%8d" % (k, 3) + "".join("%8d" % v for v in r) for k, r in ((2, range(9, 17)), (3, range(17, 25))))
    assert a in good and b in good
    split = lambda s: s[:16] + "\n" + s[16:]
    cases = [("둘 다 두 줄", good.replace(a, split(a)).replace(b, split(b)), 2, 2), ("하나만 두 줄", good.replace(b, split(b)), 1, 3),
             ("절점 줄이 열 칸(끝의 두 칸 0)", good.replace(b, split(b) + "%8d%8d" % (0, 0)), 1, 3),
             ("쉼표로 적은 두 줄", good.replace(b, "3,3\n17,18,19,20,21,22,23,24"), 1, 3)]
    for name, text, n, first in cases:
        for op, y in (("refine", refine()), ("split", "  - type: split\n    direction: z\n    divisions: 2\n")):
            rc, o, log = box.run(text, y)
            e = " ".join(x for x in log.splitlines() if "ERROR" in x)
            check("%s · %s — rc 1 · 산출 없음 · 요소 카드 %d개 · 첫 요소 %d · PID 3 · 두 줄 꼴 %d개" % (name, op, n, first, n),
                  rc == 1 and not o and all(w in e for w in ("요소 카드 %d개" % n, "첫 요소 %d" % first, "PID 3", "*ELEMENT_TSHELL 을 두 줄", "것 %d개" % n, "한 줄")), (rc, e[:400]))
        for cmd, arg in (("info", "m.k"), ("modelmeta", "c.yaml")):
            rc, log = box.cmd(text, cmd, arg, conf="model: m.k\noutput: mm\ndetect: false\n")
            w = [x for x in log.splitlines() if "[WARN]" in x and "두 줄" in x and "것 %d개" % n in x]
            check("%s · %s — rc 0 · [WARN] 한 줄" % (name, cmd), rc == 0 and len(w) == 1, (rc, last(log, "WARN")))
    rc, o, log = box.run(good, refine())
    check("한 줄로 적은 덱은 그대로 rc 0 · 두께 셸 자식 16", rc == 0 and o and sum(e[0] == "*ELEMENT_TSHELL" for e in read(o)[1]) == 16 and "모자란" not in log, (rc, last(log, "ERROR")))
    short = good.replace(b, b[:-16])   # 절점 여섯만 — 두 줄 꼴이 아니라 그냥 모자란 카드
    rc, o, log = box.run(short, refine())
    check("절점이 모자란 한 줄짜리 두께 셸 — rc 1 · 두 줄 꼴이라 말하지 않는다", rc == 1 and not o and "요소 카드 1개" in log and "두 줄" not in log, (rc, last(log, "ERROR")))
    solid = good.replace("%8d%8d" % (1, 1) + "".join("%8d" % v for v in HEX), "%8d%8d\n" % (1, 1) + "".join("%8d" % v for v in HEX))
    rc, o, log = box.run(solid, refine())
    check("두 줄로 적은 *ELEMENT_SOLID 는 전과 같이 읽는다(rc 0 · 솔리드 8)", solid != good and rc == 0 and o and sum(e[0] == "*ELEMENT_SOLID" for e in read(o)[1]) == 8, (rc, last(log, "ERROR")))


def bary(p, v):
    e1, e2, r = sub(v[1], v[0]), sub(v[2], v[0]), sub(p, v[0])
    a, b, c, d, e = dot(e1, e1), dot(e1, e2), dot(e2, e2), dot(e1, r), dot(e2, r)
    m = a * c - b * b
    u, w = (d * c - e * b) / m, (a * e - b * d) / m
    return 1 - u - w, u, w


def exact(v, N, press):
    """쌍선형 압력 × 쌍선형 면의 힘 · 모멘트 — 3 점 가우스(정확)."""
    X = [N[k] for k in v]
    out = [0.0] * 6
    for a, wa in ((.5 - .15 ** .5, 5 / 18), (.5, 8 / 18), (.5 + .15 ** .5, 5 / 18)):
        for b, wb in ((.5 - .15 ** .5, 5 / 18), (.5, 8 / 18), (.5 + .15 ** .5, 5 / 18)):
            w = ((1 - a) * (1 - b), a * (1 - b), a * b, (1 - a) * b)
            ds = tuple((1 - b) * (X[1][i] - X[0][i]) + b * (X[2][i] - X[3][i]) for i in range(3))
            dt = tuple((1 - a) * (X[3][i] - X[0][i]) + a * (X[2][i] - X[1][i]) for i in range(3))
            p = sum(w[k] * press[k] for k in range(4))
            f = tuple(-wa * wb * p * c for c in cross(ds, dt))
            x = tuple(sum(q * P[i] for q, P in zip(w, X)) for i in range(3))
            out = [s + t for s, t in zip(out, f + cross(x, f))]
    return out


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    box = Box(os.path.abspath(sys.argv[1]))
    try:
        for part in (part_a, part_b, part_c, part_d):
            part(box)
    finally:
        shutil.rmtree(box.d, ignore_errors=True)
    print("\n%s" % ("모두 통과" if not FAILS else "실패 %d\n  " % len(FAILS) + "\n  ".join(map(str, FAILS))))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
