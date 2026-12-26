#!/usr/bin/env python3
# 파트를 나눠 2차로 올린 덱이 한 번에 올린 덱과 같은지 — 이미 2차인 이웃의 중간절점을 다시 쓰는지 절점 번호로 잰다
"""**이미 2차인 이웃의 중간절점** (2026-12-24 · 사용자 결정).

왜 이 시험이 있나 — 파트마다 따로 hex20 · tet10 · quad8 · tria6(· elform)을 걸면 맞닿은 면의 중간절점이 같은 자리에 두 벌 생겼다(rc 0 · 말 없음). 코너만
이어지고 중간절점은 떨어진 채라 그 면이 벌어지거나 파고든다. 한 번에 올리거나 한 실행에서 단계로 나누면 맞았다.

무엇을 보나 — 모서리는 절점 번호로만 맞춘다(같은 자리의 다른 번호를 잇지 않는다).
  N-1 ★세 파트를 나눠 올린 덱 = 한 번에 올린 덱 — 절점 수 · 요소의 코너 · 모서리마다 중간절점 하나(번호의 차례는 달라도 된다). 꼴 넷 × 길 넷 × 차례 셋
  N-2 ★이웃의 카드 꼴(`_H20` · 옵션 없는 옛 꼴 · I10 덱) · 솔리드 면에 붙은 셸 · 옛 차례의 10 절점 사면체
  N-3 ★굽은 모서리 — 한가운데가 아닌 이웃의 중간절점도 그 번호를 쓰고 자리를 옮기지 않는다
  N-4 ★이웃 둘이 다른 중간절점을 쓰는 모서리(전 판이 만든 덱) — 작은 번호를 쓰고 [WARN] 한 줄. 옛 두 벌은 그대로 둔다
  N-5 번호가 다른 겹친 자리(뗀 면)는 잇지 않는다
  N-6 ★이웃이 인클루드에만 있을 때 — 읽히면 쓰고, 못 읽은 인클루드가 있으면 [WARN]
  N-7 ★내릴 때(elform 1) — 이웃이 쓰는 중간절점은 「쓰지 않는다」 로 세지 않는다 · cleanup-nodes 가 그 수만큼 지운다 · 이미 내린 이웃의 것은 다시 쓰지 않는다
  N-8 차례를 모르는 이웃(27 절점)은 [WARN] · 같은 실행의 뒤 op(boundary)이 다시 쓴 중간절점까지 고른다 · 응집 이웃의 [WARN] 은 새 중간절점만 센다
  N-9 ★이웃이 중간절점 칸에 적은 절점이 모서리의 1/4 ~ 3/4 밖이면 다시 쓰지 않는다 — 8 절점으로 적은 1차 셸(뒤 네 칸이 윗면의 코너) · 섹션이 1차 ELFORM 인 8 절점 셸도
  N-10 ★같은 실행의 앞뒤 단계 — 올린 뒤 이웃을 replace 해도 다시 쓴 절점이 남고, disconnect 가 뗀 이웃의 것은 다시 쓰지 않는다

usage: test_second_order_neighbor_mids.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]
HEX = ((0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7))
TET = ((0, 1), (1, 2), (2, 0), (1, 3), (2, 3), (0, 3))
UP = {"hex": ("hex20", 23), "tet": ("tet10", 17), "quad": ("quad8", 23), "tria": ("tria6", 24)}


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:700]))


def ints(*v, w=8):
    return "".join("%*d" % (w, x) for x in v)


def node(n, p, w=8):
    return "%*d%16.6f%16.6f%16.6f" % ((w, n) + tuple(p))


def grid():
    """2 x 1 x 3 상자의 절점 — (i, j, k) → 번호, 그리고 {번호: 자리}"""
    g = lambda i, j, k: k * 6 + j * 3 + i + 1
    return g, {g(i, j, k): (float(i), float(j), float(k)) for k in range(4) for j in range(2) for i in range(3)}


def cells(shape, p):
    """파트 p(1 ~ 3)의 요소 코너 — 솔리드는 z 로, 셸은 y = 0 면을 z 로 쌓는다"""
    g, _ = grid()
    k, out = p - 1, []
    for i in range(2):
        c = [g(i, 0, k), g(i + 1, 0, k), g(i + 1, 1, k), g(i, 1, k), g(i, 0, k + 1), g(i + 1, 0, k + 1), g(i + 1, 1, k + 1), g(i, 1, k + 1)]
        q = (c[0], c[1], c[5], c[4])
        if shape == "hex":
            out.append(c)
        elif shape == "tet":
            out += [[c[a] for a in t] + [c[t[3]]] * 4 for t in ((0, 1, 2, 6), (0, 2, 3, 6), (0, 3, 7, 6), (0, 7, 4, 6), (0, 4, 5, 6), (0, 5, 1, 6))]
        else:
            out += [list(q)] if shape == "quad" else [[q[0], q[1], q[2], q[2]], [q[0], q[2], q[3], q[3]]]
    return out


def part(p, shape, elform=None):
    sh = shape in ("quad", "tria")
    o = ["*PART", "P%d" % p, ints(p, p, 1, w=10)]
    if sh:
        return o + ["*SECTION_SHELL", "%10d%10d%10s%10d" % (p, elform or 2, "1.0", 3), "%10s" % "0.5" * 4]
    return o + ["*SECTION_SOLID", ints(p, elform or (13 if shape == "tet" else 1), w=10)]


def deck(shapes, nodes=None, elform=None, extra=(), skip=()):
    """파트마다 꼴 — shapes = {파트: 꼴}. skip 의 파트는 요소 카드를 빼고 요소 번호만 비운다. 돌려주는 것: 글, {파트: 요소 줄}"""
    pos = nodes or grid()[1]
    o, e, by = ["*KEYWORD", "*NODE"] + [node(n, x) for n, x in sorted(pos.items())], 0, {}
    for p, s in sorted(shapes.items()):
        by[p] = []
        for c in cells(s, p):
            e += 1
            by[p].append(ints(e, p, *c))
        if p not in skip:
            o += ["*ELEMENT_SHELL" if s in ("quad", "tria") else "*ELEMENT_SOLID"] + by[p]
    for p, s in sorted(shapes.items()):
        o += part(p, s, (elform or {}).get(p))
    return "\n".join(o + ["*MAT_ELASTIC", "%10d%10s%10.1f%10.2f" % (1, "1.0E-9", 1000, 0.3)] + list(extra) + ["*END"]) + "\n", by


def read(text):
    """(절점 {번호: 자리}, 요소 {(H|S, EID): (PID, 절점들)}, 카드가 든 키워드) — I10 덱도 읽는다"""
    nodes, elems, words, on, head = {}, {}, [], None, None
    w = 10 if text.startswith("*KEYWORD I10=Y") else 8
    for l in text.splitlines():
        if l[:1] == "*":
            u = l.split()[0]
            on = "N" if u == "*NODE" else "H" if u.startswith("*ELEMENT_SOLID") else "S" if u.startswith("*ELEMENT_SHELL") else None
            head = None
            if on in ("H", "S"):
                words.append(u)
        elif on is None or l[:1] == "$" or not l.strip():
            continue
        elif on == "N":
            nodes[int(l[:w])] = tuple(float(l[w + 16 * k:w + 16 * (k + 1)]) for k in range(3))
        else:
            v = [int(l[i:i + w]) for i in range(0, len(l.rstrip()), w)]
            if len(v) == 2:
                head = v[0]
                elems[on, head] = (v[1], [])
            elif head:
                elems[on, head][1].extend(v)
            else:
                elems[on, v[0]] = (v[1], v[2:])
    return nodes, elems, words


def mids(elems):
    """({요소: (PID, 코너)}, {모서리: {중간절점: [요소]}})"""
    core, use = {}, {}
    for k, (p, n) in elems.items():
        if k[0] == "S":
            tri = n[3] in (n[2], 0)
            c, m, E = n[:4], n[4:8], ((0, 1), (1, 2), (2, 0)) if tri else ((0, 1), (1, 2), (2, 3), (3, 0))
        else:
            nc = {20: 8, 10: 4}.get(len(n), len(n))
            c, m, E = n[:nc], n[nc:], HEX if len(n) == 20 else TET if len(n) == 10 else ()
        core[k] = (p, tuple(c))
        for (a, b), x in zip(E, m):
            if x:
                use.setdefault(frozenset((c[a], c[b])), {}).setdefault(x, []).append(k)
    return core, use


def doubled(text):
    return sum(len(v) > 1 for v in mids(read(text)[1])[1].values())


def same(a, b):
    """두 덱이 번호만 다르고 같은가 — 절점 수 · 코너 · 모서리마다 중간절점 하나 · 그 자리. 다르면 까닭"""
    (na, ea, _), (nb, eb, _) = read(a), read(b)
    (ca, ua), (cb, ub) = mids(ea), mids(eb)
    if len(na) != len(nb):
        return "절점 %d · %d" % (len(na), len(nb))
    if ca != cb:
        return "요소의 코너가 다르다"
    if set(ua) != set(ub):
        return "중간절점이 있는 모서리 %d · %d" % (len(ua), len(ub))
    if any(len(v) != 1 for u in (ua, ub) for v in u.values()):
        return "한 모서리에 중간절점이 두 벌 — %d · %d 곳" % tuple(sum(len(v) > 1 for v in u.values()) for u in (ua, ub))
    if any(na[next(iter(ua[k]))] != nb[next(iter(ub[k]))] for k in ua):
        return "중간절점의 자리가 다르다"
    if len({next(iter(v)) for v in ua.values()}) != len(ua):
        return "한 중간절점을 두 모서리가 쓴다"
    return ""


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b, d = os.path.abspath(sys.argv[1]), tempfile.mkdtemp(prefix="som_")

    def call(op, text, cfg, **files):
        for f in os.listdir(d):
            os.remove(os.path.join(d, f))
        for n, t in dict(files, m=text).items():
            open(os.path.join(d, n + ".k"), "w").write(t)
        open(os.path.join(d, "c.yaml"), "w").write(cfg)
        r = subprocess.run([b, op, "c.yaml"], cwd=d, capture_output=True, text=True, timeout=120)
        o = os.path.join(d, "o.k")
        return r.returncode, open(o).read() if os.path.exists(o) else "", r.stdout + r.stderr

    def ops(text, *steps, cmd="assemble", **files):
        y = "base_model: m.k\noutput: o\nmaterial:\n  E: 1000\n  nu: 0.3\noperations:\n" + "".join(
            "  - type: %s\n" % s[0] + "".join("    %s: %s\n" % kv for kv in s[1].items()) for s in steps)
        return call(cmd, text, y, **files)

    up = lambda shape, p=None: (UP[shape][0], {"target_pid": p} if p else {})
    ef = lambda n, p=None: ("elform", dict({"target_elform": n}, **({"target_pid": p} if p else {})))
    warns = lambda r, word: [l.strip() for l in r[2].splitlines() if "[WARN]" in l and word in l]
    loose = lambda r: sum(int(m) for m in re.findall(r"더는 쓰지 않는 중간절점 (\d+) 개", r[2]))
    TWO, NEAR = "서로 다른 중간절점", "이미 2차인 이웃"

    try:
        # ── N-1 나눠 올린 것 = 한 번에 ──
        for shape in ("hex", "tet", "quad", "tria"):
            text = deck({1: shape, 2: shape, 3: shape})[0]
            one = ops(text, up(shape))
            check("바탕 — %s 를 한 번에 올리면 모서리마다 중간절점 하나" % shape, one[0] == 0 and not doubled(one[1]) and not same(one[1], one[1]), one[2][-300:])
            for way, step in (("assemble %s" % UP[shape][0], lambda t, p: ops(t, up(shape, p))), ("convert", lambda t, p: ops(t, up(shape, p), cmd="convert")),
                              ("assemble elform %d" % UP[shape][1], lambda t, p: ops(t, ef(UP[shape][1], p))),
                              ("elform", lambda t, p: ops(t, ef(UP[shape][1], p), cmd="elform"))):
                for order in ((1, 2, 3), (3, 1, 2), (1, 3, 2)):
                    t, log = text, []
                    for p in order:
                        r = step(t, p)
                        t = r[1]
                        log.append(r)
                    why = same(t, one[1]) if t else "산출이 없다"
                    check("N-1 ★%s — %s 를 파트 %s 차례로 셋에 나눠도 한 번에 올린 것과 같다" % (shape, way, " · ".join(map(str, order))), not why, why or log[-1][2][-300:])
                    if order == (1, 2, 3):
                        check("N-1   %s — %s 는 다시 쓴 수를 말하고 첫 걸음에는 말하지 않는다 · [WARN] 없음" % (shape, way),
                              NEAR not in log[0][2] and all(NEAR in r[2] for r in log[1:]) and not any(warns(r, "중간절점") for r in log), log[1][2][-400:])
            two = ops(ops(text, up(shape, 2))[1], up(shape))
            check("N-1 ★%s — 가운데만 올린 덱에 파트를 적지 않고 걸어도 같다" % shape, not same(two[1], one[1]), same(two[1], one[1]))

        # ── N-2 카드 꼴 · 셸 표면 · 옛 차례 ──
        hexa = deck({1: "hex", 2: "hex", 3: "hex"})[0]
        whole = ops(hexa, up("hex"))[1]
        mid = ops(hexa, up("hex", 2))[1]
        old = mid.replace("*ELEMENT_SOLID_H20", "*ELEMENT_SOLID")
        check("바탕 — 옛 꼴(옵션 없는 두 줄 카드)의 덱이 섰다", "_H20" in mid and "_H20" not in old)
        r = ops(old, up("hex"))
        check("N-2 ★이웃이 옛 꼴 카드여도 같다", not same(r[1], whole), same(r[1], whole))
        lk = ["*KEYWORD I10=Y", "*NODE"] + [node(n, x, 10) for n, x in sorted(grid()[1].items())]
        e = 0
        for p in (1, 2, 3):
            lk.append("*ELEMENT_SOLID")
            for c in cells("hex", p):
                e += 1
                lk += [ints(e, p, w=10), ints(*(c + [0, 0]), w=10)]
        lk = "\n".join(lk + [l for p in (1, 2, 3) for l in part(p, "hex")] + ["*MAT_ELASTIC", "%10d%10s%10.1f%10.2f" % (1, "1.0E-9", 1000, 0.3), "*END"]) + "\n"
        a = ops(lk, up("hex"))
        r = ops(ops(lk, up("hex", 1))[1], up("hex"))
        check("N-2 ★I10 덱도 같다", a[0] == r[0] == 0 and len(read(a[1])[0]) == 70 and not same(r[1], a[1]), (len(read(a[1])[0]), same(r[1], a[1]) if r[1] else r[2][-300:]))
        skin = deck({1: "hex", 2: "hex", 3: "hex"})[0].replace("*SECTION_SOLID\n" + ints(1, 1, w=10), "@", 1)
        tail = "\n".join(["*ELEMENT_SHELL"] + [ints(90 + i, 9, *c) for i, c in enumerate(cells("quad", 1))] + part(9, "quad")) + "\n*END\n"
        skin = skin.replace("@", "*SECTION_SOLID\n" + ints(1, 1, w=10)).replace("*END\n", tail)
        a = ops(skin, up("hex"), up("quad"))
        for tag, steps in (("솔리드 먼저", (up("hex"), up("quad"))), ("셸 먼저", (up("quad"), up("hex")))):
            r = ops(ops(skin, steps[0])[1], steps[1])
            check("N-2 ★솔리드 면에 붙은 셸 — %s 올린 두 걸음이 한 실행과 같다" % tag, a[0] == r[0] == 0 and not same(r[1], a[1]), same(r[1], a[1]) if r[1] else r[2][-300:])
        tets = deck({1: "tet", 2: "tet", 3: "tet"})[0]
        t10 = ops(tets, up("tet", 1))[1]

        def reorder(text, perm):
            """10 절점 줄의 중간절점 여섯을 다른 차례로 적는다"""
            o = []
            for l in text.split("\n"):
                v = [l[i:i + 8] for i in range(0, 80, 8)]
                o.append("".join(v[:4] + [v[4 + k] for k in perm]) if len(l) == 80 and "." not in l and len(set(v)) == 10 else l)
            return "\n".join(o)
        full10 = ops(tets, up("tet"))[1]
        by_edge = {k: next(iter(v)) for k, v in mids(read(t10)[1])[1].items()}
        for tag, perm in (("뒤 셋이 옛 차례(1-4 · 2-4 · 3-4)", (0, 1, 2, 5, 3, 4)), ("여섯이 거꾸로", (5, 4, 3, 2, 1, 0))):
            bad = reorder(t10, perm)
            r = ops(bad, up("tet", 2))
            _, use = mids({k: v for k, v in read(r[1])[1].items() if v[0] == 2})
            hit = [k for k in use if k in by_edge]
            check("N-2 ★이웃 사면체의 중간절점이 %s여도 자리로 가려 그 모서리의 것을 쓴다" % tag, bad != t10 and r[0] == 0 and len(hit) == 9 and all(set(use[k]) == {by_edge[k]} for k in hit),
                  (r[0], len(hit), r[2][-300:]))
        check("바탕 — 사면체 한 번에는 절점 105", len(read(full10)[0]) == 105, len(read(full10)[0]))

        # ── N-3 굽은 모서리 ──
        pos, el, _ = read(mid)
        g, base = grid()
        top = {k: v for k, v in mids(el)[1].items() if all(base[n][2] == 2.0 for n in k)}
        moved = {next(iter(v)): tuple(round(x + s, 6) for x, s in zip(pos[next(iter(v))], (0.15, 0.1, 0.2))) for v in top.values()}
        bent = "\n".join(node(int(l[:8]), moved[int(l[:8])]) if len(l) == 56 and l[:8].strip().isdigit() and int(l[:8]) in moved else l for l in mid.split("\n"))
        r = ops(bent, up("hex", 3))
        n3, e3, _ = read(r[1])
        use = mids({k: v for k, v in e3.items() if v[0] == 3})[1]
        check("바탕 — 굽은 윗면의 중간절점 일곱", len(moved) == 7 and bent != mid, len(moved))
        check("N-3 ★한가운데가 아닌 이웃의 중간절점도 그 번호를 쓰고 자리는 그대로다", all(set(use[k]) == set(v) for k, v in top.items()) and all(n3[m] == x for m, x in moved.items())
              and len(n3) == 44 + 13, (len(n3), r[2][-300:]))

        q8 = ops(deck({1: "quad", 2: "quad", 3: "quad"})[0], up("quad", 1))[1]
        e8 = read(q8)[1]
        rim = {m for k, v in mids(e8)[1].items() if all(base[n][2] == 1.0 for n in k) for m in v}
        bare = "\n".join(ints(k[1], 1, *[0 if m in rim else m for m in v[1]]) for k, v in sorted(e8.items()) if v[0] == 1)
        flat = q8.replace("\n".join(ints(k[1], 1, *v[1]) for k, v in sorted(e8.items()) if v[0] == 1), bare)
        r = ops(flat, up("quad", 2))
        check("N-3 이웃의 카드에 그 모서리의 중간절점이 0 이면 새로 짓는다", flat != q8 and len(rim) == 2 and r[0] == 0 and "added 7 mid-edge" in r[2] and not any(0 in v[1] for v in read(r[1])[1].values() if v[0] == 2),
              (len(rim), r[0], r[2][-300:]))

        # ── N-4 이웃 둘이 다른 중간절점 ──
        def split_mids(text, p, add):
            """파트 p 의 요소가 쓰는 중간절점을 모두 제 사본(번호 + add)으로 — 전 판이 파트마다 올린 덱"""
            ns, es, _ = read(text)
            own = {m for v in mids({k: x for k, x in es.items() if x[0] == p})[1].values() for m in v}
            o, on, h = [], None, 0
            for l in text.split("\n"):
                if l[:1] == "*":
                    on, h = l, 0
                    o.append(l)
                    continue
                if on and on.startswith("*ELEMENT_SOLID") and l.strip() and l[:1] != "$":
                    v = [int(l[i:i + 8]) for i in range(0, len(l.rstrip()), 8)]
                    if len(v) == 2:
                        h = v[1]
                    elif h == p:
                        l = ints(*[x + add if x in own else x for x in v])
                o.append(l)
            t = "\n".join(o)
            return t.replace("*ELEMENT_SOLID", "\n".join(node(m + add, ns[m]) for m in sorted(own)) + "\n*ELEMENT_SOLID", 1)
        # 파트 1 · 2 가 2차(맞닿은 z = 1 면에 두 벌)이고 그 면의 모서리에 닿는 셸 띠(파트 9)를 올린다
        strip = "\n".join(["*ELEMENT_SHELL"] + [ints(90 + i, 9, g(i, 0, 1), g(i + 1, 0, 1), g(i + 1, 1, 1), g(i, 1, 1)) for i in range(2)] + part(9, "quad")) + "\n*END\n"
        clean = ops(hexa, ("hex20", {"target_pids": [1, 2]}))[1]
        for who in (2, 1):
            dup = split_mids(clean, who, 500).replace("*END\n", strip)
            r = ops(dup, up("quad", 9))
            use = mids({k: v for k, v in read(r[1])[1].items() if k[0] == "S"})[1]
            low = {k: min(v) for k, v in mids({k: v for k, v in read(dup)[1].items() if k[0] == "H"})[1].items()}
            check("바탕 — 맞닿은 면의 일곱 모서리가 두 벌인 덱(큰 번호는 파트 %d)" % who, doubled(dup) == 7, doubled(dup))
            check("N-4 ★작은 번호의 중간절점을 쓴다 · 새 절점 0(큰 번호는 파트 %d)" % who, r[0] == 0 and len(use) == 7 and all(set(v) == {low[k]} for k, v in use.items())
                  and len(read(r[1])[0]) == len(read(dup)[0]), (r[0], use, r[2][-300:]))
            w = warns(r, TWO)
            check("N-4 ★[WARN] 한 줄 — 모서리 7 곳과 첫 모서리의 두 번호를 말한다(큰 번호는 파트 %d)" % who, len(w) == 1 and "7 곳" in w[0] and re.search(r"의 \d\d · 5\d\d\)", w[0]) is not None, w or r[2][-400:])
            check("N-4 옛 두 벌은 고치지 않는다(큰 번호는 파트 %d)" % who, doubled(r[1]) == 7, doubled(r[1]))
        check("N-4 두 벌이 없는 덱에는 그 [WARN] 이 없다", not warns(ops(clean, up("hex", 3)), TWO))

        # ── N-5 뗀 면 ──
        pos5 = dict(grid()[1])
        cut = {n: n + 100 for n, x in grid()[1].items() if x[2] == 1.0}
        pos5.update({m: grid()[1][n] for n, m in cut.items()})
        lines = deck({1: "hex", 2: "hex", 3: "hex"}, nodes=pos5)[0].split("\n")
        k = [i for i, l in enumerate(lines) if len(l) == 80 and l[8:16].strip() == "1" and "." not in l and int(l[:8]) <= 2 and l[16:].strip()]
        for i in k[:2]:
            v = [int(lines[i][j:j + 8]) for j in range(0, 80, 8)]
            lines[i] = ints(*(v[:2] + [cut.get(x, x) for x in v[2:]]))
        torn = "\n".join(lines)
        a = ops(torn, up("hex"))
        r = ops(ops(torn, up("hex", 1))[1], up("hex"))
        u1 = {m for v in mids({q: x for q, x in read(r[1])[1].items() if x[0] == 1})[1].values() for m in v}
        u2 = {m for v in mids({q: x for q, x in read(r[1])[1].items() if x[0] == 2})[1].values() for m in v}
        check("N-5 자리가 겹쳐도 번호가 다른 면은 잇지 않는다 — 두 걸음 = 한 번에 · 파트 1 과 2 가 나누는 절점 0", len(k) == 2 and not same(r[1], a[1]) and len(read(r[1])[0]) == 24 + 6 + 46 + 7
              and not (u1 & u2), (len(k), same(r[1], a[1]), len(read(r[1])[0]), len(u1 & u2)))

        apart = lambda x: len(set.intersection(*({n for v in read(x)[1].values() if v[0] == p for n in v[1]} for p in (1, 2))))
        dis = ("disconnect", {"target_pid": 2, "mode": "full"})
        r, a = ops(mid, dis, up("hex", 1)), ops(ops(mid, dis)[1], up("hex", 1))
        check("N-5 ★2차인 이웃을 같은 실행에서 disconnect 로 뗀 뒤 올려도 잇지 않는다 — 두 걸음과 같다", r[0] == a[0] == 0 and not same(r[1], a[1]) and apart(mid) > 0 and apart(r[1]) == 0,
              (r[0], a[0], apart(r[1]) if r[1] else "", r[2][-300:]))
        # 파트 2 의 윗모서리 하나만 나누는 덩이(파트 5) — czm 이 파트 1 · 2 를 떼어도 그 모서리는 그대로다
        up2 = {101 + 2 * k + i: (float(i), 2.0, 2.0 + k) for k in range(2) for i in range(2)}
        edge = "*ELEMENT_SOLID\n%s\n%s\n*END\n" % (ints(50, 5, g(0, 1, 2), g(1, 1, 2), 102, 101, g(0, 1, 3), g(1, 1, 3), 104, 103), "\n".join(part(5, "hex")))
        pair = ops(deck({1: "hex", 2: "hex"}, nodes={**grid()[1], **up2})[0].replace("*END\n", edge), ("hex20", {"target_pids": [1, 2]}))[1]
        czm = ("disconnect", {"target_pid": 0, "mode": "czm", "failure_strain": 0.085})
        r, a = ops(pair, czm, up("hex", 5)), ops(ops(pair, czm)[1], up("hex", 5))
        check("N-5 ★같은 실행의 czm 뒤 — 떼지 않은 모서리의 중간절점은 다시 쓴다(두 걸음과 같다)", r[0] == a[0] == 0 and not same(r[1], a[1]) and "added 11 mid-edge" in r[2], (r[0], a[0], r[2][-500:]))

        # ── N-6 인클루드 ──
        p1 = ops(hexa, up("hex", 1))[1]
        n1, e1, _ = read(p1)
        h20 = "\n".join(l for i in (1, 2) for l in (ints(i, 1), ints(*e1["H", i][1][:10]), ints(*e1["H", i][1][10:])))
        midn = sorted(m for v in mids(e1)[1].values() for m in v)
        cards = "\n".join(node(m, n1[m]) for m in midn)
        rest = deck({1: "hex", 2: "hex", 3: "hex"}, elform={1: 23}, skip=(1,))[0]
        inc = "*KEYWORD\n*ELEMENT_SOLID_H20\n%s\n*END\n" % h20
        inc2 = "*KEYWORD\n*NODE\n%s\n*ELEMENT_SOLID_H20\n%s\n*END\n" % (cards, h20)
        main_nodes = rest.replace("*ELEMENT_SOLID", cards + "\n*ELEMENT_SOLID", 1)
        want = {k: set(v) for k, v in mids(e1)[1].items()}
        for tag, m, i in (("중간절점은 주 덱에", main_nodes, inc), ("중간절점도 인클루드에", rest, inc2)):
            r = ops(m.replace("*NODE", "*INCLUDE\np1.k\n*NODE", 1), up("hex", 2), p1=i)
            use = mids({q: x for q, x in read(r[1])[1].items() if x[0] == 2})[1]
            hit = [q for q in use if q in want]
            check("N-6 ★이웃의 요소가 인클루드에 — %s: 맞닿은 일곱 모서리가 그 번호다 · 새 절점 13" % tag, r[0] == 0 and len(hit) == 7 and all(set(use[q]) == want[q] for q in hit)
                  and "added 13 mid-edge" in r[2] and not warns(r, "읽지 못한 인클루드"), (r[0], len(hit), r[2][-400:]))
        for shape, word, tag, touch in (("hex", "*ELEMENT_SOLID", "옵션 없는 20 절점 카드(섹션은 주 덱에)", 7), ("tet", "*ELEMENT_SOLID", "10 절점 사면체", 9), ("quad", "*ELEMENT_SHELL", "8 절점 셸", 2), ("tria", "*ELEMENT_SHELL", "6 절점 셸", 2)):
            src = deck({1: shape, 2: shape, 3: shape})[0]
            ns, es, _ = read(ops(src, up(shape, 1))[1])
            es = {k: v for k, v in es.items() if v[0] == 1}
            have = mids(es)[1]
            body = "\n".join(ints(k[1], 1, *v[1]) if k[0] == "S" else "\n".join([ints(k[1], 1)] + [ints(*v[1][i:i + 10]) for i in range(0, len(v[1]), 10)]) for k, v in sorted(es.items()))
            m = deck({1: shape, 2: shape, 3: shape}, elform={1: UP[shape][1]}, skip=(1,))[0].replace("*NODE\n", "*INCLUDE\np1.k\n*NODE\n%s\n" % "\n".join(node(x, ns[x]) for v in have.values() for x in v), 1)
            r = ops(m, up(shape, 2), p1="*KEYWORD\n%s\n%s\n*END\n" % (word, body))
            use = mids({q: x for q, x in read(r[1])[1].items() if x[0] == 2})[1]
            hit = [q for q in use if q in have]
            check("N-6 ★이웃이 인클루드의 %s — 맞닿은 %d 모서리가 그 번호다" % (tag, touch), r[0] == 0 and len(hit) == touch and all(set(use[q]) == set(have[q]) for q in hit), (r[0], len(hit), r[2][-400:]))
            if word != "*ELEMENT_SHELL":
                continue
            # 그 파일에 셸과 번호가 같은 솔리드도 있다(LS-DYNA 는 족마다 번호를 따로 둔다) — 한 표로 읽으면 뒤에 적은 족만 남아 셸의 중간절점을 못 봤다(2026-12-26)
            far = "*NODE\n%s\n*PART\nfar\n%s\n*SECTION_SOLID\n%s\n" % ("\n".join(node(900001 + i, (50 + a, b_, c)) for i, (a, b_, c) in enumerate((x, y, z) for z in (0, 1) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1)))), ints(9, 9, 1, w=10), ints(9, 1, w=10))
            sol = "*ELEMENT_SOLID\n%s\n" % "\n".join(ints(k[1], 9, *range(900001, 900009)) for k in sorted(es))
            for order, text in (("뒤", "%s\n%s\n%s" % (word, body, sol)), ("앞", "%s%s\n%s\n" % (sol, word, body))):
                r = ops(m, up(shape, 2), p1="*KEYWORD\n%s%s*END\n" % (far, text))
                use = mids({q: x for q, x in read(r[1])[1].items() if x[0] == 2})[1]
                hit = [q for q in use if q in have]
                check("N-6 ★%s %s에 번호가 같은 솔리드가 있는 인클루드 — 맞닿은 %d 모서리가 그 번호다" % (tag, order, touch), r[0] == 0 and len(hit) == touch and all(set(use[q]) == set(have[q]) for q in hit), (r[0], len(hit), r[2][-400:]))
        ns, es, _ = read(t10)
        have = mids(es)[1]
        lines = []
        for k, v in sorted(es.items()):
            if v[0] == 1:
                lines += [ints(k[1], 1), ints(*(v[1][:4] + [v[1][4 + q] for q in (5, 4, 3, 2, 1, 0)]))]
        own = {x for v in have.values() for x in v}
        body = "*KEYWORD\n*NODE\n%s\n*ELEMENT_SOLID\n%s\n*END\n" % ("\n".join(node(x, ns[x]) for x in sorted(own)), "\n".join(lines))
        r = ops(deck({1: "tet", 2: "tet", 3: "tet"}, elform={1: 17}, skip=(1,))[0].replace("*NODE", "*INCLUDE\np1.k\n*NODE", 1), up("tet", 2), p1=body)
        use = mids({q: x for q, x in read(r[1])[1].items() if x[0] == 2})[1]
        hit = [q for q in use if q in have]
        check("N-6 ★인클루드의 사면체가 다른 차례여도 인클루드의 자리로 가린다", r[0] == 0 and len(hit) == 9 and all(set(use[q]) == set(have[q]) for q in hit), (r[0], len(hit), r[2][-400:]))
        gap = "읽지 못한 인클루드"
        for tag, card in (("없는 파일", "*INCLUDE\nnone.k"), ("따라가지 않는 *INCLUDE_TRANSFORM", "*INCLUDE_TRANSFORM\np1.k\n%s\n%s\n%s\n%s" % (ints(0, 0, 0, 0, 0, 0, 0, w=10), ints(0, w=10), "%10.1f%10.1f%10.1f%10d" % (1, 1, 1, 0), ints(0, w=10)))):
            r = ops(hexa.replace("*NODE", card + "\n*NODE", 1), up("hex", 2), p1=inc)
            check("N-6 ★%s — 전처럼 짓고 [WARN] 한 줄" % tag, r[0] == 0 and len(warns(r, gap)) == 1 and "added 20 mid-edge" in r[2], (r[0], warns(r, gap), r[2][-400:]))
        both = "\n".join(l[:8] + ints(1) + l[16:] if len(l) == 48 and l[8:16] == ints(2) else l for l in deck({1: "quad", 2: "tria"})[0].replace("*NODE", "*INCLUDE\nnone.k\n*NODE", 1).split("\n"))
        r = ops(both, ef(23, 1))
        check("N-6 한 elform 이 한 파트의 사각 · 삼각을 따로 올려도 그 [WARN] 은 한 줄이다", r[0] == 0 and r[2].count("converted") == 2 and len(warns(r, gap)) == 1, (r[0], warns(r, gap), r[2][-400:]))
        r = ops(whole.replace("*NODE", "*INCLUDE\nnone.k\n*NODE", 1).replace("*END\n", strip), up("quad", 9))
        check("N-6 새로 지은 중간절점이 없으면 그 [WARN] 이 없다", r[0] == 0 and "added 0 mid-edge" in r[2] and not warns(r, gap), (r[0], warns(r, gap), r[2][-300:]))
        r = ops(whole.replace("*NODE", "*INCLUDE\nnone.k\n*NODE", 1), ef(1, 3))
        check("N-7 내릴 때 읽지 못한 인클루드가 있으면 그 줄에 덧붙인다", r[0] == 0 and loose(r) == 13 and "읽지 못한 인클루드의 요소가" in r[2] and "읽지 못한" not in ops(whole, ef(1, 3))[2], r[2][-400:])
        check("N-6 인클루드가 없으면 그 [WARN] 이 없다 · 올릴 것이 없어도 없다", not warns(ops(hexa, up("hex", 2)), gap)
              and not warns(ops(whole.replace("*NODE", "*INCLUDE\nnone.k\n*NODE", 1), up("hex")), gap))

        # ── N-7 내릴 때 ──
        steps3 = hexa
        for p in (1, 2, 3):
            steps3 = ops(steps3, up("hex", p))[1]
        r = ops(steps3, ef(1, 2))
        check("N-7 ★가운데를 내리면 이웃이 쓰지 않는 여섯만 센다 — 셋에 나눠 올린 덱", r[0] == 0 and loose(r) == 6, (loose(r), r[2][-300:]))
        kept = {m for v in mids(read(r[1])[1])[1].values() for m in v}
        z = call("cleanup-nodes", r[1], "model: m.k\noutput: o.k\nmode: safe\n")
        check("N-7   cleanup-nodes 가 바로 그 여섯을 지우고 이웃의 중간절점은 남는다", z[0] == 0 and len(read(z[1])[0]) == 64 and kept <= set(read(z[1])[0]), z[2][-300:])
        r = ops(mid, up("hex", 1), ef(1, 2))
        a = ops(ops(mid, up("hex", 1))[1], ef(1, 2))
        check("N-7 ★한 실행에서 이웃을 올린 뒤 내려도 나눠 쓴 일곱은 세지 않는다 — 두 걸음과 같은 수 13", r[0] == a[0] == 0 and loose(r) == loose(a) == 13, (loose(r), loose(a), r[2][-300:]))
        full = ops(pair, up("hex", 5))[1]
        r, a = ops(full, czm, ef(1, 5)), ops(ops(full, czm)[1], ef(1, 5))
        check("N-7 ★같은 실행의 czm 이 고친 이웃이 쓰는 하나도 세지 않는다 — 두 걸음과 같은 수 11", r[0] == a[0] == 0 and loose(r) == loose(a) == 11, (r[0], loose(r), loose(a), r[2][-300:]))
        r = ops(mid, ef(1, 2), up("hex", 1))
        a = ops(ops(mid, ef(1, 2))[1], up("hex", 1))
        new = lambda x: {m for v in mids({q: y for q, y in read(x[1])[1].items() if y[0] == 1})[1].values() for m in v}
        gone = {m for v in mids(read(mid)[1])[1].values() for m in v}
        check("N-7 먼저 내린 이웃의 중간절점은 다시 쓰지 않는다 — 한 실행 · 두 걸음", r[0] == a[0] == 0 and not (new(r) & gone) and not (new(a) & gone) and len(new(r)) == 20, (len(new(r) & gone), len(new(a) & gone)))
        r = ops(main_nodes.replace("*NODE", "*INCLUDE\np1.k\n*NODE", 1), up("hex", 2), p1=inc)
        r = ops(r[1], ef(1, 2), p1=inc)
        check("N-7 ★이웃이 인클루드에 있어도 그 이웃이 쓰는 일곱은 세지 않는다 — 13", r[0] == 0 and loose(r) == 13, (loose(r), r[2][-300:]))

        # ── N-8 그 밖 ──
        g27 = lambda x: "\n".join([ints(1, 1), ints(*x[:10]), ints(*x[10:20]), ints(*x[20:])])
        hexs = deck({1: "hex", 2: "hex", 3: "hex"}, elform={1: 24}, skip=(1,))[0]
        extra = {900 + i: (0.5 + 0.01 * i, 0.5, 0.5) for i in range(7)}
        c27 = e1["H", 1][1] + sorted(extra)
        d27 = hexs.replace("*ELEMENT_SOLID", cards + "\n" + "\n".join(node(n, x) for n, x in extra.items()) + "\n*ELEMENT_SOLID_H27\n" + g27(c27) + "\n*ELEMENT_SOLID", 1)
        r = ops(d27, up("hex", 2))
        check("N-8 ★27 절점 이웃 — 전처럼 새로 짓고 [WARN] 한 줄이 그 수와 첫 EID 를 말한다", r[0] == 0 and "added 20 mid-edge" in r[2] and len(warns(r, "차례를 모")) == 1 and "EID 1" in warns(r, "차례를 모")[0],
              (r[0], warns(r, "차례를 모"), r[2][-400:]))
        for word, ef27 in (("*ELEMENT_SOLID_T20", 13), ("*ELEMENT_SOLID", 27)):
            t20 = {900 + i: (0.05 * i, 0.3, 0.7) for i in range(16)}
            c20 = [g(0, 0, 1), g(1, 0, 1), g(0, 1, 1), g(0, 0, 0)] + sorted(t20)
            d20 = deck({1: "hex", 2: "hex", 3: "hex"}, elform={1: ef27}, skip=(1,))[0].replace(
                "*ELEMENT_SOLID", "\n".join(node(n, x) for n, x in t20.items()) + "\n%s\n%s\n%s\n%s\n*ELEMENT_SOLID" % (word, ints(1, 1), ints(*c20[:10]), ints(*c20[10:])), 1)
            r = ops(d20, up("hex", 2))
            w = warns(r, "차례를 모")
            check("N-8 ★20 절점 사면체 이웃(%s · ELFORM %d)을 육면체로 읽지 않는다 — 새로 짓고 [WARN]" % (word, ef27), r[0] == 0 and "added 20 mid-edge" in r[2] and len(w) == 1 and "EID 1" in w[0], (r[0], w, r[2][-400:]))
        check("N-8 맞닿지 않은 파트를 올리면 그 [WARN] 이 없다", not warns(ops(d27, up("hex", 3)), "차례를 모"))
        bc = ("boundary", {"boundaries": "\n      - part: 1\n        dof: xyz\n        select: direction\n        direction: [0, 0, 1]"})
        r, a = ops(mid, up("hex", 1), bc), ops(ops(mid, up("hex", 1))[1], bc)

        def spc(text):
            """절점 세트의 멤버 — 제목 줄과 SID 줄은 뺀다"""
            head, out = None, set()   # head — 아직 건너뛸 줄 수(None 은 세트 밖)
            for l in text.split("\n"):
                if l[:1] == "*":
                    head = (2 if "_TITLE" in l else 1) if l.startswith("*SET_NODE") else None
                elif head is not None and l.strip() and l[:1] != "$":
                    if head == 0:
                        out |= {int(x) for x in l.split() if int(x)}
                    head = max(0, head - 1)
            return out
        check("N-8 ★같은 실행의 뒤 boundary 가 다시 쓴 중간절점까지 고른다 — 두 걸음과 같은 절점 13", spc(r[1]) == spc(a[1]) and len(spc(r[1])) == 13, (len(spc(r[1])), len(spc(a[1])), r[2][-300:]))
        r = ops(ops(d27, up("hex", 2))[1].replace("*END\n", strip), up("quad", 9))
        check("N-8 27 절점 이웃이 있어도 새로 지은 중간절점이 없으면 그 [WARN] 이 없다", r[0] == 0 and "added 0 mid-edge" in r[2] and not warns(r, "차례를 모"), (r[0], r[2][-300:]))
        coh = deck({1: "hex", 2: "hex", 3: "hex"}, elform={2: 19})[0]
        one = ops(coh, up("hex"))
        num = lambda x: [int(m) for m in re.findall(r"새 중간절점 (\d+) 개는 그 파트에 이어지지 않는다", x[2])]
        two = ops(ops(coh, up("hex", 1))[1], up("hex"))
        check("N-8 응집 이웃의 [WARN] 은 이번에 지은 것만 센다 — 한 번에 14 · 파트 1 을 먼저 올렸으면 7", num(one) == [14] and num(two) == [7], (num(one), num(two), two[2][-300:]))
        # 파트 1(2차)과 응집 파트 2 의 모서리를 나누는 덩이(파트 5) — 그 모서리의 중간절점은 이웃의 것이라 세지 않는다
        more = {101 + 2 * k + i: (float(i), 2.0, float(k)) for k in range(2) for i in range(2)}
        lump = "*ELEMENT_SOLID\n%s\n%s\n*END\n" % (ints(50, 5, g(0, 1, 0), g(1, 1, 0), 102, 101, g(0, 1, 1), g(1, 1, 1), 104, 103), "\n".join(part(5, "hex")))
        coh2 = deck({1: "hex", 2: "hex"}, nodes={**grid()[1], **more}, elform={1: 23, 2: 19}, skip=(1,))[0].replace("*END\n", lump)
        h = "*ELEMENT_SOLID_H20\n" + h20 + "\n*ELEMENT_SOLID"
        for tag, m, i in (("절점도 주 덱", coh2.replace("*ELEMENT_SOLID", cards + "\n" + h, 1), "*KEYWORD\n*END\n"),
                          ("절점은 인클루드", coh2.replace("*ELEMENT_SOLID", h, 1).replace("*NODE", "*INCLUDE\np1.k\n*NODE", 1), "*KEYWORD\n*NODE\n%s\n*END\n" % cards)):
            r = ops(m, up("hex"), p1=i)
            check("N-8 ★다시 쓴 중간절점(이웃의 %s)은 응집 이웃의 [WARN] 에 세지 않는다" % tag, r[0] == 0 and "added 8 mid-edge" in r[2] and NEAR in r[2] and num(r) == [], (r[0], num(r), r[2][-500:]))

        # ── N-9 이웃이 중간절점 칸에 적은 절점이 그 모서리의 것이 아니다 ──
        own_nodes = lambda x: {n for ns in own(x).values() for n in ns[1]}
        OFF, own = "1/4 ~ 3/4 밖", lambda x: {q: v for q, v in read(x[1])[1].items() if v[0] == 2}
        plain, by = deck({1: "quad", 2: "quad"}, elform={1: 16})
        fatten = lambda l: l + ints(*[int(x) + 3 for x in l.split()[2:]])   # 두께 셸을 셸로 바꿔 적은 꼴 — 뒤 네 칸이 윗면(y = 1)의 코너
        fat = plain.replace("\n".join(by[1]), "\n".join(map(fatten, by[1])))
        a = ops(plain, up("quad", 2))
        for tag, r in (("주 덱", ops(fat, up("quad", 2))), ("elform", ops(fat, ef(23, 2))),
                       ("인클루드", ops(plain.replace("\n".join(by[1]) + "\n", "").replace("*NODE", "*INCLUDE\np1.k\n*NODE", 1), up("quad", 2),
                                     p1="*KEYWORD\n*ELEMENT_SHELL\n%s\n*END\n" % "\n".join(map(fatten, by[1]))))):
            w = warns(r, OFF)
            check("N-9 ★8 절점으로 적은 1차 셸 이웃(%s) — 뒤 네 칸을 중간절점으로 쓰지 않는다: 이웃이 1차일 때와 같다" % tag,
                  fat != plain and a[0] == r[0] == 0 and len(own(a)) == 2 and own(r) == own(a) and NEAR not in r[2], (own(a), own(r), r[2][-400:]))
            check("N-9 ★[WARN] 한 줄이 두 모서리와 첫 모서리의 번호를 말한다(%s)" % tag, len(w) == 1 and "2 곳" in w[0] and "절점 7 - 8 의 11" in w[0], w or r[2][-400:])
        good = ops(plain, up("quad", 1))[1]
        r = ops(good.replace("*PART", "*ELEMENT_SHELL\n%s\n*PART" % (ints(900, 1) + fatten(by[1][0])[16:]), 1), up("quad", 2))
        check("N-9 같은 모서리에 옳은 중간절점을 쓰는 이웃이 따로 있으면 그것을 쓰고 [WARN] 이 없다", r[0] == 0 and "added 5 mid-edge" in r[2] and not warns(r, OFF) and not warns(r, TWO), (r[0], r[2][-400:]))
        rim = {next(iter(v)): k for k, v in mids(read(good)[1])[1].items() if all(base[n][2] == 1.0 for n in k)}
        for t, n in ((0.25, 5), (0.75, 5), (0.2, 7), (0.8, 7)):
            at = {m: (min(base[n][0] for n in k) + t, 0.0, 1.0) for m, k in rim.items()}
            q = "\n".join(node(int(l[:8]), at[int(l[:8])]) if len(l) == 56 and l[:8].strip().isdigit() and int(l[:8]) in at else l for l in good.split("\n"))
            r = ops(q, up("quad", 2))
            check("N-9 ★이웃의 중간절점이 모서리의 %.2f 자리 — %s" % (t, "다시 쓴다" if n == 5 else "새로 짓고 [WARN]"), len(rim) == 2 and r[0] == 0 and "added %d mid-edge" % n in r[2]
                  and len(warns(r, OFF)) == (n == 7), (r[0], warns(r, OFF), r[2][-300:]))
        # 층이 비스듬하면 윗면 코너가 모서리의 1/4 ~ 3/4 안에 든다 — 섹션의 ELFORM 으로 가린다
        lean = {n: (x, y, z) for n, (x, y, z) in base.items()}
        seven = lean[7], lean[8]
        lean[11] = tuple((u + v) / 2 + w for u, v, w in zip(seven[0], seven[1], (0.1, 0.3, 0.0)))
        skew = lambda ef1: deck({1: "quad", 2: "quad"}, nodes=lean, elform={1: ef1})[0].replace("\n".join(by[1]), "\n".join(map(fatten, by[1])))
        r = ops(skew(16), up("quad", 2))
        check("N-9 ★섹션이 1차 ELFORM(16)인 8 절점 셸은 1/4 ~ 3/4 안의 절점도 중간절점으로 쓰지 않는다", r[0] == 0 and 11 not in own_nodes(r) and len(warns(r, OFF)) == 1, (own(r), r[2][-400:]))
        r = ops(skew(23), up("quad", 2))
        check("N-9   같은 카드라도 섹션이 2차(23)면 그 절점을 쓴다", r[0] == 0 and 11 in own_nodes(r), (own(r), r[2][-400:]))

        # ── N-10 같은 실행의 앞뒤 단계(12-24 적대적 검토) ──
        holes = lambda r: sorted({n for _, ns in read(r[1])[1].values() for n in ns if n > 0} - set(read(r[1])[0]))
        hexes = deck({1: "hex", 2: "hex"})[0]
        half = ops(hexes, up("hex", 2))[1]
        lid = "\n".join(["*ELEMENT_SHELL"] + [ints(90 + i, 9, *c) for i, c in enumerate(cells("quad", 1))] + part(9, "quad")) + "\n*END\n"
        lidded = ops(hexes.replace("*END\n", lid), up("quad", 9))[1]
        box = [node(4 * z + 2 * y + x + 1, (x, y, z)) for z in (0, 1) for y in (0, 1) for x in (0, 1)]
        new = {"flat": "\n".join(["*KEYWORD", "*NODE"] + box + ["*ELEMENT_SOLID", ints(1, 1, 1, 2, 4, 3, 5, 6, 8, 7)] + part(1, "hex") + ["*END"]) + "\n",
               "bent": "\n".join(["*KEYWORD", "*NODE"] + [node(2 * y + x + 1, (x, y, 0.1 * x)) for y in (0, 1) for x in (0, 1)] + ["*ELEMENT_SHELL", ints(1, 1, 1, 2, 4, 3), "*END"]) + "\n"}
        swap = lambda p: ("replace", {"target_pid": p, "detail_flat": "flat.k", "shell_bent": "bent.k", "prestress": "false", "pid_refs": "warn"})
        for tag, text, steps in (("2차 셸을 replace", lidded, (up("hex", 1), swap(9))), ("2차 솔리드를 replace 하고 1차로", half, (up("hex", 1), swap(2), ef(1, 2)))):
            r = ops(text, *steps, **new)
            check("N-10 ★올린 뒤 이웃(%s)해도 올린 요소가 없는 절점을 가리키지 않는다" % tag, r[0] == 0 and r[1] and not holes(r), (r[0], holes(r) if r[1] else "", r[2][-500:]))
        # czm 은 2차끼리 맞붙은 면만 나눈다 — 그 경계에 붙은 1차 셸(가장 낮은 PID 라 원래 절점을 지닌다)을 뒤에 올린다
        pair = ops(deck({2: "hex", 3: "hex"})[0], up("hex"))[1]
        skin1 = pair.replace("*END\n", "\n".join(["*ELEMENT_SHELL"] + [ints(90 + i, 1, *c) for i, c in enumerate(cells("quad", 2))] + part(1, "quad")) + "\n*END\n")
        for mode, text, step in (("mefem", half, up("hex", 1)), ("czm", skin1, up("quad", 1))):
            cut = ("disconnect", {"target_pid": 0, "mode": mode, "failure_strain": 0.1})
            one, first = ops(text, cut, step), ops(text, cut)
            two = ops(first[1], step) if first[1] else first
            def shared(x):
                """PID 1 이 다른 파트와 나누는 절점 수"""
                of = lambda want: {n for q, ns in read(x[1])[1].values() if (q == 1) == want for n in ns if n > 0}
                return len(of(True) & of(False)) if x[1] else -1
            check("N-10 ★disconnect %s 로 뗀 이웃의 중간절점은 다시 쓰지 않는다 — 나누는 절점 수가 나눠 돌린 덱과 같다" % mode,
                  one[0] == two[0] == 0 and shared(one) == shared(two) >= 0, (one[0], two[0], shared(one), shared(two), one[2][-400:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%s — %d 항" % ("ALL PASS" if not FAILS else "FAIL %d" % len(FAILS), N[0]))
    for f in FAILS:
        print("  - " + f.replace("\n", " ⏎ "))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
