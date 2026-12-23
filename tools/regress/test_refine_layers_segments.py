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
        for part in (part_a,):
            part(box)
    finally:
        shutil.rmtree(box.d, ignore_errors=True)
    print("\n%s" % ("모두 통과" if not FAILS else "실패 %d\n  " % len(FAILS) + "\n  ".join(map(str, FAILS))))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
