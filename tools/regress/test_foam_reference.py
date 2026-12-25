#!/usr/bin/env python3
# 기준 형상 카드(*INITIAL_FOAM_REFERENCE_GEOMETRY)가 메시와 함께 가는지 — 강체 이동 · 새 절점 · 변형 · 없어진 절점을 손 계산으로 견준다
"""기준 형상 카드를 메시와 맞추는 정본(parser/FoamReference.h · 2026-12-25).

왜 이 시험이 있나.
  이 카드는 절점마다 응력이 없을 때의 자리를 적는다. 부품 앱이 굽은 회로 기판을 이 카드로 낸다. 예전엔 메시를 옮기고 · 쪼개고 · 굽히는 명령이 줄을
  그대로 두고 아무 말도 하지 않아, 덱은 멀쩡해 보이고 그 기판만 없던 응력을 안고 시작했다.

신탁 — 굽은 판(z = 0.02 x²)의 줄은 평판 자리(z = 0 · 전체를 (0.3, 0, 0) 밀어 줄 ≠ 절점). 명령이 한 이동 · 회전 · 보간을 이 시험이 따로 셈한다.

usage: test_foam_reference.py <KooRemapper 바이너리>
"""
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
CARD = "*INITIAL_FOAM_REFERENCE_GEOMETRY"
BEND = """base_model: deck.k
output: out
material:
  E: 210000
  nu: 0.3
operations:
  - type: bend
    target_pid: 1
    plane: xy
    mode: deform
    source: formula
    expression: "0.5 * sin(pi*x1/L1)"
"""
REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
FAILS = []


def check(name, cond, detail=""):
    print("  %-88s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-900:]))


def bent(x):
    return 0.02 * x * x


def flat(p):   # 굽은 자리 → 응력이 없던 자리
    return (p[0] + 0.3, p[1], p[2] - bent(p[0]))


def deck(head="*KEYWORD", w=8, card=CARD, extra=(), ref=True, comma=False):
    """판(PID 1 · 6×2×2 솔리드 · 굽음 · 줄 있음)과 옆 상자(PID 2 · 줄 없음)"""
    rw = 20 if w == 20 else 16
    num = lambda v: ("%." + str(rw - 8) + "e") % v
    line = lambda n, p: ("%*d" % (w, n)) + "".join(num(c).rjust(rw) for c in p)
    nodes, elems, nid = {}, [], 0
    for pid, (nx, ny, nz), at, f in ((1, (6, 2, 2), (0.0, 0.0, 0.0), bent), (2, (1, 1, 1), (0.0, 20.0, 0.0), lambda x: 0.0)):
        ids = {}
        for k in range(nz + 1):
            for j in range(ny + 1):
                for i in range(nx + 1):
                    nid += 1
                    x = at[0] + 2.0 * i
                    nodes[nid] = (x, at[1] + 2.0 * j, at[2] + 0.5 * k + f(x))
                    ids[i, j, k] = nid
        for k in range(nz):
            for j in range(ny):
                for i in range(nx):
                    c = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
                    elems.append((len(elems) + 1, pid, [ids[i + a, j + b, k + d] for a, b, d in c]))
    board = {n: flat(p) for n, p in nodes.items() if n <= 63}
    c10 = 20 if w == 20 else 10
    row = lambda *v: "".join(str(x).rjust(c10) for x in v)
    L = [head, "*NODE"] + [line(n, p) for n, p in nodes.items()] + ["*ELEMENT_SOLID"]
    L += ["".join(("%*d" % (w, v)) for v in [e, p] + c) for e, p, c in elems]
    for p in (1, 2):
        L += ["*PART", "P%d" % p, row(p, p, p), "*SECTION_SOLID", row(p, 1), "*MAT_ELASTIC", row(p, "7.85E-09", "2.1E+05", "0.3")]
    if ref:
        L += [card] + (["%*d" % (w, 100)] if card.endswith("_RAMP") else []) + ["$     nid               x               y               z"]
        L += [",".join([str(n)] + [repr(c) for c in p]) if comma else line(n, p) for n, p in board.items()]
    return L + list(extra) + ["*END"], nodes, board


def under(nodes, first=101, pid=2):
    """판의 바닥 절점 21 개를 나눠 쓰는 아래 부품(PID 2 · 줄 없음)의 카드"""
    low = {n + first - 1: (nodes[n][0], nodes[n][1], nodes[n][2] - 1.0) for n in range(1, 22)}
    L = ["*NODE"] + ["%8d%16.8e%16.8e%16.8e" % ((n,) + p) for n, p in low.items()] + ["*ELEMENT_SOLID"]
    for j in range(2):
        for i in range(6):
            q = [1 + i + a + 7 * (j + b) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]
            L.append("".join("%8d" % v for v in [101 + i + 6 * j, pid] + [n + first - 1 for n in q] + q))
    return L


def table(path, kw):
    out, on, w, skip = {}, False, 8, False
    for l in open(path, encoding="utf-8").read().splitlines():
        if l.startswith("*"):
            u = l.strip().upper()
            if u.startswith("*KEYWORD"):
                w = 20 if "LONG=Y" in u else 10 if "I10=Y" in u else 8
            on, skip = u in (kw, kw + "_RAMP"), u.endswith("_RAMP")
            continue
        if not on or l.startswith("$") or not l.strip():
            continue
        if skip:
            skip = False
            continue
        if "," in l:
            f = l.split(",")
            out[int(f[0])] = tuple(float(x) for x in f[1:4])
            continue
        rw = 20 if w == 20 else 16
        out[int(l[:w])] = tuple(float(l[w + rw * k:w + rw * (k + 1)] or 0) for k in range(3))
    return out


def near(a, b, tol=2e-6):
    return set(a) == set(b) and all(max(abs(p - q) for p, q in zip(a[n], b[n])) <= tol for n in a)


def main():
    if len(sys.argv) != 2:
        print("usage: test_foam_reference.py <KooRemapper 바이너리>")
        return 2
    binary = os.path.abspath(sys.argv[1])
    top = tempfile.mkdtemp(prefix="foamref_")

    def go(name, op, yaml, lines, files=None):
        d = os.path.join(top, name)
        os.makedirs(d)
        for f, body in dict(files or {}, **{"deck.k": lines}).items():
            with open(os.path.join(d, f), "w", encoding="utf-8", newline="\n") as h:
                h.write("\n".join(body) + "\n")
        with open(os.path.join(d, "c.yaml"), "w", encoding="utf-8") as h:
            h.write(yaml)
        p = subprocess.run([binary, op, "c.yaml"], cwd=d, capture_output=True, text=True, timeout=600)
        return p.returncode, p.stdout + p.stderr, d

    warns = lambda log: [l for l in log.splitlines() if CARD in l and "WARN" in l]
    try:
        base, nodes, board = deck()
        # ── A. 강체 이동 — 줄이 메시와 같은 이동 · 회전을 받는다 ─────────────────────────────────────
        def variants(name, lines, var, val):
            return go(name, "deck_variants", "model: deck.k\nvariables: v.json\ncandidates: c.json\noutput: variants\nreport: r.json\n", lines,
                      {"v.json": [json.dumps([var])], "c.json": [json.dumps([{"values": {var["name"]: val}}])]})

        def made(d):
            hit = [os.path.join(r, f) for r, _, fs in os.walk(os.path.join(d, "variants")) for f in fs if f.endswith(".k")]
            return hit[0] if hit else None

        def rotated(p, deg, piv):
            c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
            x, z = p[0] - piv[0], p[2] - piv[2]
            return (c * x + s * z + piv[0], p[1], -s * x + c * z + piv[2])   # +y 축

        for tag, (head, w, card, comma) in {"표준": ("*KEYWORD", 8, CARD, False), "I10": ("*KEYWORD I10=Y", 10, CARD, False),
                                            "_RAMP": ("*KEYWORD", 8, CARD + "_RAMP", False), "콤마 줄": ("*KEYWORD", 8, CARD, True)}.items():
            L, N, B = deck(head, w, card, comma=comma)
            rc, log, d = variants("rot" + str(len(os.listdir(top))), L, {"name": "r", "param": "rotate", "target": "pid:1", "axis": [0, 1, 0],
                                                                         "pivot": [1, 0, 2], "bounds": [-180, 180]}, 37.0)
            f = made(d)
            check("A deck_variants 회전(%s) — 줄도 같은 회전 · 경고 없음" % tag,
                  rc == 0 and f and near(table(f, CARD), {n: rotated(p, 37.0, (1, 0, 2)) for n, p in B.items()}) and not warns(log), (rc, log))
            if f and card != CARD:
                check("A _RAMP 의 첫 줄(NDTRRG)은 그대로다", open(f).read().split(card + "\n")[1].splitlines()[0] == "%8d" % 100)
        rc, log, d = variants("move", base, {"name": "m", "param": "move", "target": "pid:1", "direction": [0, 0, 1], "bounds": [-9, 9]}, 1.25)
        f = made(d)
        check("A deck_variants 이동 — 줄도 같은 이동", rc == 0 and f and near(table(f, CARD), {n: (p[0], p[1], p[2] + 1.25) for n, p in board.items()}), (rc, log))
        rc, log, d = variants("other", base, {"name": "m", "param": "move", "target": "pid:2", "direction": [0, 0, 1], "bounds": [-9, 9]}, 1.25)
        f = made(d)
        check("A 줄이 없는 옆 파트만 옮기면 줄은 바이트 그대로다", rc == 0 and f and [l for l in base if l in open(f).read()][-64:] == base[-64:] and not warns(log), (rc, log))

        # 이웃이 절점을 나눠 쓰면 이웃 요소는 늘어난다 — 판은 강체로 움직였으니 줄도 간다
        move = {"name": "m", "param": "move", "target": "pid:1", "direction": [0, 0, 1], "bounds": [-9, 9]}
        glued = deck(extra=under(nodes))[0]
        rc, log, d = variants("glued", glued, move, -0.1)
        f = made(d)
        check("A 줄 없는 이웃과 절점을 나눠 쓰는 판을 옮겨도 줄이 같이 간다", rc == 0 and f and near(table(f, CARD), {n: (p[0], p[1], p[2] - 0.1) for n, p in board.items()}) and not warns(log), (rc, log))
        # _RAMP 의 첫 줄은 비어도 카드다(NDTRRG 0) — 첫 절점의 줄을 그 카드로 읽지 않는다
        L = deck("*KEYWORD", 8, CARD + "_RAMP")[0]
        L[L.index(CARD + "_RAMP") + 1] = ""
        rc, log, d = variants("ramp0", L, dict(move), 1.25)
        f = made(d)
        got = {int(l[:8]): float(l[40:56]) for l in open(f).read().split(CARD + "_RAMP\n\n")[1].splitlines() if l[:1] not in "$*"} if f else {}
        check("A _RAMP 의 빈 첫 줄 — 절점 63 개의 줄이 다 옮겨진다", rc == 0 and near({n: (z,) for n, z in got.items()}, {n: (p[2] + 1.25,) for n, p in board.items()}), (rc, log, got))
        # 변형하는 후보 — 줄은 그대로고 화면과 보고가 말한다. 이미 있는 덱을 다시 쓸 때도 말한다
        sq = {"name": "ez", "param": "op", "op": {"type": "squeeze", "target_pid": 1, "eps_z": 0.0}, "field": "eps_z", "material": {"E": 210000, "nu": 0.3}, "bounds": [-0.2, 0.0]}
        rc, log, d = variants("squeeze", base, sq, -0.1)
        rep = json.load(open(os.path.join(d, "r.json"), encoding="utf-8")) if rc == 0 else {}
        said = lambda r: [w for w in r.get("warnings", []) if w["kind"] == "foam_reference" and CARD in w["detail"]]
        check("A deck_variants 가 변형한 후보는 경고한다(화면 · 보고)", rc == 0 and len(warns(log)) == 1 and len(said(rep)) == 1 and rep["candidates"][0]["file"] in said(rep)[0]["detail"], (rc, rep, log))
        p = subprocess.run([binary, "deck_variants", "c.yaml"], cwd=d, capture_output=True, text=True, timeout=600)
        rep = json.load(open(os.path.join(d, "r.json"), encoding="utf-8"))
        check("A 이미 있는 덱(existing)이어도 경고한다", p.returncode == 0 and rep["counts"]["existing"] == 1 and len(said(rep)) == 1, (p.returncode, rep))

        # ── B. 새 절점 — 부모의 줄로 보간한다 ─────────────────────────────────────────────────
        def mesh_flat(path, edge):   # 새 절점의 기준 자리 — 옛 절점의 줄을 모서리로 이어 셈한다(굽은 자리의 쌍선형 보간과 같은 가중)
            got, out = table(path, "*NODE"), table(path, CARD)
            return got, out

        rc, log, d = go("refine", "refine", "model: deck.k\noutput: out\nrefine:\n  target_pid: 1\n", base)
        out = os.path.join(d, "out.k")
        ok = rc == 0 and os.path.isfile(out)
        N, F = (table(out, "*NODE"), table(out, CARD)) if ok else ({}, {})
        used = {n for n in N if n <= 63 or n > 71}
        # 원 요소는 x 로 2 폭 · 안은 직선 — 옛 격자 사이의 높이는 두 끝의 평균이라 기준 자리의 z 는 그 요소의 바닥에서 잰 높이다
        def lin(x):
            i = min(int(x // 2.0), 5)
            t = (x - 2.0 * i) / 2.0
            return (1 - t) * bent(2.0 * i) + t * bent(2.0 * i + 2.0)

        check("B refine — 새 절점마다 줄이 생기고 기준 자리는 부모 안 보간", ok and len(F) > 63 and near(F, {n: (N[n][0] + 0.3, N[n][1], N[n][2] - lin(N[n][0])) for n in used}) and not warns(log),
              (rc, len(F), len(N), log))
        rc, log, d = go("convert", "convert", "model: deck.k\noutput: out\nconvert:\n  target_pid: 1\n  type: hex20\n", base)
        out = os.path.join(d, "out.k")
        ok = rc == 0 and os.path.isfile(out)
        N, F = (table(out, "*NODE"), table(out, CARD)) if ok else ({}, {})
        check("B convert(20 절점) — 중간절점의 줄도 부모 안 보간", ok and len(F) > 63 and near(F, {n: (N[n][0] + 0.3, N[n][1], N[n][2] - lin(N[n][0])) for n in F}),
              (rc, len(F), log))
        check("B convert(20 절점) — 이 카드를 받는다고 매뉴얼에 적힌 꼴이 아니라고(ELFORM 23) 말한다", len(warns(log)) == 1 and "ELFORM 23(PID 1)" in warns(log)[0] and "1 · 2 · 10 · 15" in warns(log)[0], log)
        rc, log, d = go("mixed", "assemble", "base_model: deck.k\noutput: out\noperations:\n  - type: refine\n    target_pid: 1\n" + BEND.split("operations:\n")[1], base)
        check("B 처리를 이어도 새 절점에 줄이 있고, 굽힘은 경고한다", rc == 0 and len(table(os.path.join(d, "out.k"), CARD)) > 63 and len(warns(log)) == 1, (rc, log))

        turned = {n: rotated(p, 37.0, (1, 0, 2)) for n, p in nodes.items()}
        dyn = ["*KEYWORD", "*NODE"] + ["%8d%16.8e%16.8e%16.8e" % ((n,) + p) for n, p in turned.items()] + ["*END"]
        for tag, ratio in (("1:2", ""), ("1:3", "    ratio: 3\n")):
            rc, log, d = go("turn_refine" + tag[-1], "assemble", "base_model: deck.k\noutput: out\noperations:\n  - type: update\n    dynain: d.k\n  - type: refine\n    target_pid: 1\n" + ratio,
                            base, {"d.k": dyn})
            F = table(os.path.join(d, "out.k"), CARD) if rc == 0 else {}
            check("B 돌린 뒤 쪼갠 판(%s) — 옛 절점의 줄도 돌고 새 절점의 줄이 생긴다" % tag, rc == 0 and len(F) > 63 and near({n: F[n] for n in board if n in F}, {n: rotated(p, 37.0, (1, 0, 2)) for n, p in board.items()}, 2e-5)
                  and not warns(log), (rc, len(F), log))

        # ── C. 변형 · 없어진 절점 — 줄은 그대로 두고 수와 까닭을 말한다 ───────────────────────────────
        rc, log, d = go("bend", "bend", BEND, base)
        F = table(os.path.join(d, "out.k"), CARD) if rc == 0 else {}
        N = table(os.path.join(d, "out.k"), "*NODE") if rc == 0 else {}
        off = sum(1 for n in board if N and max(abs(a - b) for a, b in zip(N[n], nodes[n])) > 1e-4)
        w = warns(log)
        check("C bend — 줄은 그대로 · 경고 한 줄에 옮긴 절점 수", rc == 0 and near(F, board, 1e-9) and len(w) == 1 and "절점 %d 개" % off in w[0], (rc, off, w or log))
        rc, log, d = go("incl", "bend", BEND,
                        deck(ref=False, extra=["*INCLUDE", "ref.k"])[0], {"ref.k": base[base.index(CARD):-1]})
        check("C 카드가 인클루드에 있어도 경고한다", rc == 0 and len(warns(log)) == 1, (rc, log))
        # 주 덱에도 카드가 있고 *INCLUDE 가 1 MB 뒤에 있는 덱 — 인클루드의 줄을 놓치지 않는다
        rows2 = [CARD] + ["%8d%16.8e%16.8e%16.8e" % ((n,) + p) for n, p in nodes.items() if n > 63]
        far = rows2 + ["$" + "-" * 78] * 15000 + ["*INCLUDE", "ref.k"]
        rc, log, d = go("far", "bend", BEND, deck(ref=False, extra=far)[0], {"ref.k": base[base.index(CARD):-1]})
        check("C 주 덱의 카드 뒤 1 MB 에 있는 인클루드의 줄도 본다", rc == 0 and len(warns(log)) == 1 and "변형" in warns(log)[0], (rc, log[-900:]))
        # 판이 가운데 층이고 줄이 인클루드에 있다 — 층을 떼면 판의 절점이 모두 새 번호가 되어 줄이 하나도 안 남는다
        thin, tn = ["*KEYWORD", "*NODE"], {}
        for k in range(4):
            for j in range(3):
                for i in range(4):
                    tn[len(tn) + 1] = (2.0 * i, 2.0 * j, 0.5 * k)
        thin += ["%8d%16.8e%16.8e%16.8e" % ((n,) + p) for n, p in tn.items()] + ["*ELEMENT_SOLID"]
        for k, pid in enumerate((1, 3, 2)):
            for j in range(2):
                for i in range(3):
                    q = [1 + i + a + 4 * (j + b) + 12 * (k + c) for c in (0, 1) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]
                    thin.append("".join("%8d" % v for v in [1 + i + 3 * j + 6 * k, pid] + q))
        for p in (1, 2, 3):
            thin += ["*PART", "P%d" % p, "%10d%10d%10d" % (p, p, p), "*SECTION_SOLID", "%10d%10d" % (p, 1), "*MAT_ELASTIC", "%10d%10s%10s%10s" % (p, "7.85E-09", "2.1E+05", "0.3")]
        mid = [CARD] + ["%8d%16.8e%16.8e%16.8e" % ((n, p[0] + 0.3) + p[1:]) for n, p in tn.items() if 13 <= n <= 36]
        cut = "base_model: deck.k\noutput: out\noperations:\n  - type: disconnect\n    mode: %s\n    target_pid: %d\n    cohesive_part_id: 99\n"
        rc, log, d = go("alone", "disconnect", cut % ("mefem", 0), thin + ["*INCLUDE", "ref.k", "*END"], {"ref.k": mid})
        check("C 줄을 모두 잃은 파트를 말한다", rc == 0 and len(warns(log)) == 1 and "줄이 없는 새 절점" in warns(log)[0], (rc, log[-900:]))
        rc, log, d = go("neighbour", "disconnect", cut % ("full", 2), glued)
        check("C 줄이 없던 이웃을 떼는 데엔 경고하지 않는다", rc == 0 and not warns(log), (rc, log[-900:]))
        rc, log, d = go("none", "bend", BEND, deck(ref=False)[0])
        check("C 카드가 없는 덱은 아무 말도 하지 않는다", rc == 0 and CARD not in log, (rc, log))
        rc, log, d = go("restack", "restack", "base_model: deck.k\noutput: out\noperations:\n  - type: restack\n    target_pid: 2\n    direction: z\n    element_type: solid\n    layers:\n"
                        "      - thickness: 0.25\n        material_card: |\n          *MAT_ELASTIC\n              MID001  7.85E-09  2.10E+05       0.3\n"
                        "      - thickness: 0.25\n        material_card: |\n          *MAT_ELASTIC\n              MID002  1.20E-09  3.00E+03      0.45\n", base)
        check("C 다른 파트를 나누면 줄은 그대로 · 경고 없음", rc == 0 and near(table(os.path.join(d, "out.k"), CARD), board, 1e-9) and not warns(log), (rc, log))

        # ── D. 도움말 사례의 덱마다 줄을 심고 돌린다 — 어긋난 산출은 말없이 나가지 않는다 ─────────────────────
        #   새 op 이 어느 쪽인지는 산출을 재서 정한다
        sys.path[:0] = [os.path.join(REPO, "tools", "help"), os.path.dirname(os.path.abspath(__file__))]
        import test_deck_bom as T
        from ops_help import OPS

        def split_nodes(path):   # 공백으로 적은 *NODE 줄도 읽는다
            try:
                return table(path, "*NODE")
            except ValueError:
                out, on = {}, False
                for l in open(path, encoding="utf-8"):
                    if l.startswith("*"):
                        on = l.strip().upper() == "*NODE"
                    elif on and not l.startswith("$") and l.split():
                        f = l.replace(",", " ").split()
                        out[int(f[0])] = tuple(float(x) for x in f[1:4])
                return out

        def inject(run, decks):
            for rel in decks:
                p = os.path.join(run, rel)
                L = open(p, encoding="utf-8", errors="replace").read().splitlines()
                N = split_nodes(p)
                if not N or table(p, CARD):
                    continue
                end = next((k for k, l in enumerate(L) if l.strip().upper().startswith("*END")), len(L))
                card = [CARD] + ["%8d" % n + "".join("%16.8g" % c for c in x) for n, x in N.items()]
                with open(p, "w", encoding="utf-8", newline="\n") as h:
                    h.write("\n".join(L[:end] + card + L[end:]) + "\n")

        seen = {"맞음": [], "경고": []}
        # 줄이 든 요소를 새 형상으로 바꾸지 않고 따로 짓거나(표면 · 기준 셸) 제 말로 알리는 것(extract-parts 의 ★초기상태) · 꾸러미가 덱의 sha 를 쥔 것
        apart = {"extract-surface", "refshell", "extract-parts", "generate", "generate-var", "battery"}
        for spec in OPS:
            root = tempfile.mkdtemp(dir=top)
            try:
                c = T.Case(binary, root, spec)
            except RuntimeError:
                continue
            if not c.cmd or spec["name"] in apart:
                continue
            rc, log, outs = c.go(patch=lambda run: inject(run, c.decks))
            outs = [o for o in outs if o.lower().endswith(".k") and split_nodes(os.path.join(c.run, o))]
            if rc or not outs:
                continue
            main_out = os.path.join(c.run, outs[-1])
            N, F = split_nodes(main_out), table(main_out, CARD)
            big = max(abs(v) for x in N.values() for v in x)
            bad = not F or any(n not in N or max(abs(a - b) for a, b in zip(F[n], N[n])) > 1e-5 * big for n in F)
            seen["경고" if bad else "맞음"].append(spec["name"])
            if bad and not warns(log):
                check("D %s — 어긋난 산출이 경고 없이 나갔다" % spec["name"], False, log[-600:])
        print("     경고 — %s\n     맞음 — %s" % (" ".join(seen["경고"]), " ".join(seen["맞음"])))
        check("D 변형하는 op 은 다 경고했다(여덟 이상) · 메시를 안 바꾸는 op 은 그대로 맞는다(열다섯 이상)", len(seen["경고"]) >= 8 and len(seen["맞음"]) >= 15, seen)
    finally:
        shutil.rmtree(top, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL — %d 항" % len(FAILS))
        for f in FAILS:
            print("  -", f)
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
