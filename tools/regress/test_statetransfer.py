#!/usr/bin/env python3
# statetransfer 가 dynain 의 좌표 · 응력을 표에 있는 부품에만 번호로 옮기는 일을 손으로 지은 상태와 견주는 회귀 시험
"""이완이 끝난 상태를 낙하 덱으로 (2026-12-27).

왜 이 시험이 있나.

  dynain 을 통째로 *INCLUDE 하면 절점 · 요소가 두 번 정의되고, 공백으로 나눠 읽으면 붙은 수(음수 · 큰 지수)가 한 칸이 된다. 자세가 다른 덱에 좌표만
  돌리고 응력 텐서를 돌리지 않으면 솔버는 아무 말 없이 다른 초기응력으로 떨어뜨린다. 옮긴 요소가 몇 개인지 세지 않으면 빈 파일을 끌어온 것도 모른다.

무엇을 보나.
  A. 옮기기 — 좌표 · 응력 0.1 % 안 · 표 밖의 부품과 절점은 글자까지 그대로 · 두 번 정의 0 · 옛 응력은 바꾸고 센다
  B. 강체 절점은 원래 자리
  C. 회전 — 90° · 30° 에서 좌표는 R x, 응력은 R σ Rᵀ. matrix 로 줘도 같다. 틀린 행렬은 거절
  D. 이력 변수가 있으면 돌릴 때 거절하고 history: keep 으로만 지난다
  E. 짝 없는 요소 · 다른 연결 · 다른 파트 · 응력 없는 요소 · 셸은 거절 — unmatched: allow 는 앞의 둘과 셸만
  F. 붙은 수 · CRLF · LARGE 0 · LONG 덱
  G. 기준 형상으로 가는 부품 — 줄을 옮기고(돌리고) 응력은 걷는다. 일부만이면 거절
  H. 이력 — relaxed → applied · 수 · 지문. 방법이 이력과 다르면 거절
  I. 설정 — 모르는 키 · 빠진 키 · 입력을 덮는 산출 · 너무 큰 이동
  J. 뒤집힌 요소는 자체 검사에 걸린다(5)

usage: test_statetransfer.py <KooRemapper 바이너리>
"""
import hashlib
import json
import math
import sys

import relax_decks as R

CORE = (20, 30, 40)
CONF = "model: drop.k\ndynain: dynain\noutput: out.k\nparts: [20, 30, 40]\n"
OLD = [-9.0, -9.0, -9.0, 0.0, 0.0, 0.0]


def shift(n, p):
    """솔버가 푼 자리 — 조금 옮기고 조금 눌렀다"""
    return (p[0] + 1e-3 * math.sin(n), p[1] - 2e-3, p[2] - 0.004 * p[2])


def stress(e):
    k = e % 1000
    return [[-0.01 * k - 0.1, -0.02 * k, -0.5 - 1e-3 * k, 0.03, -0.04 * k, 0.005 * k]]


def deck(blocks=None, extra=(), names=True):
    blocks = blocks or R.stack()
    L = ["*KEYWORD", "*TITLE", "drop"] + R.MATS
    for pid, b in blocks.items():
        name, _, _, mid = R.LAYERS.get(pid, ("other", 0, 0, 1))
        L += R.part(pid, name, mid)
    L += R.mesh(blocks.values())
    L += ["*INITIAL_VELOCITY", R.c10(0), R.c10(0.0, 0.0, -5000.0)]
    return "\n".join(L + list(extra) + ["*END", ""])


def rot(axis, deg):
    n = math.sqrt(sum(a * a for a in axis))
    u, q = [a / n for a in axis], math.radians(deg)
    X = [[0, -u[2], u[1]], [u[2], 0, -u[0]], [-u[1], u[0], 0]]
    return [[(i == j) * math.cos(q) + math.sin(q) * X[i][j] + (1 - math.cos(q)) * u[i] * u[j] for j in range(3)] for i in range(3)]


def turned(M, s):
    S = [[s[0], s[3], s[5]], [s[3], s[1], s[4]], [s[5], s[4], s[2]]]
    T = [[sum(M[i][k] * S[k][l] * M[j][l] for k in range(3) for l in range(3)) for j in range(3)] for i in range(3)]
    return [T[0][0], T[1][1], T[2][2], T[0][1], T[1][2], T[2][0]]


def apply(M, p, c=(0, 0, 0), t=(0, 0, 0)):
    return tuple(sum(M[i][k] * (p[k] - c[k]) for k in range(3)) + c[i] + t[i] for i in range(3))


def close(a, b, rel=1e-3):
    big = max(max(abs(x) for x in b), 1e-30)
    return all(abs(x - y) <= rel * big for x, y in zip(a, b))


def setup(r, dyn_blocks=None, extra=(), d=None, **k):
    r.fresh()
    B = R.stack()
    old = ["*INITIAL_STRESS_SOLID"] + [l for pid in (20, 30, 50) for e in B[pid].elems for l in (R.c10(e, 1), R.c10(*OLD))]
    r.write("drop.k", d or deck(B, list(old) + list(extra)))
    src = dyn_blocks or [B[p] for p in (10, 20, 30, 40, 50)]
    r.write("dynain", R.dynain(src, k.get("shift", shift), k.get("stress", stress), k.get("hist", ()), k.get("rows", ()), k.get("more", ())))
    return B


def main():
    r = R.Runs(sys.argv[1], "statetransfer")
    print("A. 옮기기")
    B = setup(r)
    rc, out, err = r.run("statetransfer", CONF)
    r.check("끝 코드 0", rc == 0, out + err)
    was, now = r.text("drop.k"), r.text("out.k") if rc == 0 else ""
    N0, N1 = R.node_table(was), R.node_table(now)
    moved = {n for p in CORE for n in B[p].nodes}
    r.check("옮긴 절점이 dynain 의 자리다", all(max(abs(a - b) for a, b in zip(N1[n], shift(n, N0[n]))) < 1e-7 for n in moved))
    r.check("표 밖의 절점은 그대로다", all(N1[n] == N0[n] for n in N0 if n not in moved) and len(N0) == len(N1))
    S0, _ = R.stress_table(was)
    S1, twice = R.stress_table(now)
    r.check("응력이 0.1 % 안에서 같다", all(close(S1[e][0], stress(e)[0]) for p in CORE for e in B[p].elems))
    r.check("표 밖의 부품은 덱의 옛 응력 그대로다", all(S1[e] == S0[e] for e in B[50].elems) and not any(e in S1 for e in B[10].elems))
    r.check("초기응력 두 벌 0", not twice, twice)
    C0, C1 = R.cards(was), R.cards(now)
    r.check("절점 · 요소 블록이 늘지 않았다", len(C1["*NODE"]) == 1 and len(C1["*ELEMENT_SOLID"]) == 1 and C1["*ELEMENT_SOLID"] == C0["*ELEMENT_SOLID"])
    r.check("다른 카드는 그대로다", all(C1.get(k) == v for k, v in C0.items() if k not in ("*NODE", "*INITIAL_STRESS_SOLID")))
    rep = r.json("out.statetransfer.json")
    e = rep.get("elements", {})
    r.check("보고 — 옮긴 · 버린 · 바꾼 · 짝 없는 · 덱의 요소 수",
            (e.get("written"), e.get("dropped_other_parts"), e.get("replaced"), e.get("unmatched_in_deck"), e.get("deck_solids"), e.get("kept_from_deck")) == (108, 72, 72, 0, 180, 36), e)
    r.check("보고 — 솔버가 읽은 수는 null 이고 돌려 보지 못했다고 적는다", "read_by_solver" in e and e["read_by_solver"] is None and rep.get("not_verified"))
    r.check("보고 — 옮기지 않은 dynain 의 카드를 센다", rep.get("dynain_cards_not_copied", {}).get("*NODE", 0) > 0 and rep["dynain_cards_not_copied"].get("*ELEMENT_SOLID", 0) > 0, rep.get("dynain_cards_not_copied"))
    r.check("솔버 없이 두 번 돌리면 같은 바이트", r.run("statetransfer", CONF)[0] == 0 and r.text("out.k") == now)

    print("B. 강체")
    B = R.stack()
    lug = R.Block(60, 60000, 60000, (6.0, 0, 0.85), (7.0, 6.0, 1.25), (1, R.NY, 1))
    share = dict(zip(sorted(n for n, p in lug.nodes.items() if p[0] == 6.0), sorted(n for n, p in B[30].nodes.items() if p[0] == 6.0)))
    lug.elems = {q: [share.get(n, n) for n in ns] for q, ns in lug.elems.items()}
    lug.nodes = {n: p for n, p in lug.nodes.items() if n not in share}
    B[60] = lug
    r.fresh()
    r.write("drop.k", deck(B).replace(R.c10(60, 1, 1), R.c10(60, 1, 4)))
    r.write("dynain", R.dynain([B[p] for p in (20, 30, 40, 60)], shift, stress))
    rc, out, err = r.run("statetransfer", CONF)
    N0, N1 = R.node_table(r.text("drop.k")), R.node_table(r.text("out.k") if rc == 0 else "")
    r.check("강체에 붙은 절점은 원래 자리다", rc == 0 and all(N1[n] == N0[n] for n in list(share.values()) + list(lug.nodes)), out + err)
    r.check("강체가 이완 동안 움직였으면 말한다", "강체에 붙은 절점은 원래 자리를 지켰는데" in out + err, out + err)

    print("C. 회전")
    for deg in (90, 30):
        for how in ("axis", "matrix"):
            M, c, t = rot((1, 2, 0.5) if deg == 30 else (0, 0, 1), deg), (3.0, 3.0, 1.0), (10.0, -4.0, 2.5)
            put = "rotate: {axis: [%s], angle: %d" % ("1, 2, 0.5" if deg == 30 else "0, 0, 1", deg) if how == "axis" else "rotate: {matrix: [%s]" % ", ".join("%.15g" % x for q in M for x in q)
            r.fresh()
            Bp = R.stack()
            for b in Bp.values():
                b.nodes = {n: apply(M, p, c, t) for n, p in b.nodes.items()}
            r.write("drop.k", deck(Bp))
            r.write("dynain", R.dynain(R.stack().values(), shift, stress))
            rc, out, err = r.run("statetransfer", CONF + put + ", center: [3, 3, 1], translate: [10, -4, 2.5]}\n")
            base = R.stack()
            N1, S1 = (R.node_table(r.text("out.k")), R.stress_table(r.text("out.k"))[0]) if rc == 0 else ({}, {})
            r.check("%d° (%s) — 좌표가 R(x − c) + c + t" % (deg, how), rc == 0 and all(max(abs(a - b) for a, b in zip(N1[n], apply(M, shift(n, base[p].nodes[n]), c, t))) < 1e-6 for p in CORE for n in base[p].nodes), out + err)
            r.check("%d° (%s) — 응력이 R σ Rᵀ" % (deg, how), rc == 0 and all(close(S1[q][0], turned(M, stress(q)[0]), 1e-6) for p in CORE for q in base[p].elems))
    B = setup(r)
    r.check("회전 행렬이 아니면 1", r.run("statetransfer", CONF + "rotate: {matrix: [1, 0, 0, 0, 2, 0, 0, 0, 1]}\n")[0] == 1)
    r.check("축만 있고 각이 없으면 1", r.run("statetransfer", CONF + "rotate: {axis: [0, 0, 1]}\n")[0] == 1)

    print("D. 이력 변수")
    Bp = R.stack()
    M = rot((0, 0, 1), 90)
    B = setup(r, hist=(0.25, 1.5, 3.0, 4.0))
    rc, out, err = r.run("statetransfer", CONF)
    line = [b for b in R.cards(r.text("out.k")).get("*INITIAL_STRESS_SOLID", []) if len(b) == 108 * 4] if rc == 0 else []
    r.check("돌리지 않으면 이력 변수까지 그대로 옮긴다", rc == 0 and line and [float(x) for x in R.fixed(line[0][2], (16,) * 5)[2:]] == [0.25, 1.5, 3.0], (out + err, line[:1]))
    for b in Bp.values():
        b.nodes = {n: apply(M, p) for n, p in b.nodes.items()}
    r.write("drop.k", deck(Bp))
    turn = CONF + "rotate: {axis: [0, 0, 1], angle: 90}\n"
    r.write("out.k", "keep me\n")
    rc, out, err = r.run("statetransfer", turn)
    r.check("돌리는데 이력 변수가 있으면 4 · 있던 산출은 그대로", rc == 4 and "이력 변수" in err and r.text("out.k") == "keep me\n", (rc, err))
    r.check("history: keep 이면 지난다", r.run("statetransfer", turn + "history: keep\n")[0] == 0)

    print("E. 짝 없는 것")
    B = R.stack()
    lost = [B[p] for p in (20, 30, 40)]
    lost[1].elems = {q: ns for q, ns in lost[1].elems.items() if q != 30005}
    setup(r, dyn_blocks=lost)
    rc, out, err = r.run("statetransfer", CONF)
    r.check("덱의 요소가 dynain 에 없으면 4 · 번호를 댄다 · 덱을 남기지 않는다", rc == 4 and "30005" in err and "[ERROR]" in err and not r.has("out.k"), (rc, err))
    rep = r.json("out.statetransfer.json")
    r.check("거절 보고에 까닭과 수가 있다", rep.get("status") == "refused" and rep.get("exit") == 4 and rep["elements"]["unmatched_in_deck"] == 1, rep)
    rc, out, err = r.run("statetransfer", CONF + "unmatched: allow\n")
    S1 = R.stress_table(r.text("out.k"))[0] if rc == 0 else {}
    r.check("unmatched: allow — 그 요소는 옛 응력 그대로, 나머지는 옮긴다", rc == 0 and close(S1[30005][0], OLD) and close(S1[30006][0], stress(30006)[0]), out + err)
    setup(r, stress=lambda q: None if q == 40003 else stress(q))
    rc, _, err = r.run("statetransfer", CONF)
    r.check("응력이 없는 요소가 있으면 4", rc == 4 and "40003" in err, (rc, err))
    B = R.stack()
    B[30].elems[30007] = B[30].elems[30007][1:4] + B[30].elems[30007][:1] + [B[30].elems[30007][4]] + B[30].elems[30008][5:8]
    setup(r, dyn_blocks=list(B.values()))
    rc, _, err = r.run("statetransfer", CONF + "unmatched: allow\n")
    r.check("같은 번호가 다른 절점을 쓰면 allow 라도 4", rc == 4 and "30007" in err, (rc, err))
    B = R.stack()
    B[30].pid = 31
    setup(r, dyn_blocks=list(B.values()))
    rc, _, err = r.run("statetransfer", CONF + "unmatched: allow\n")
    r.check("같은 번호가 다른 파트면 allow 라도 4", rc == 4 and "다른 파트" in err, (rc, err))
    setup(r)
    rc, _, err = r.run("statetransfer", CONF.replace("40]", "40, 77]"))
    r.check("덱에 없는 부품이면 3", rc == 3 and "77" in err, (rc, err))
    shell = ["*PART", "lid", R.c10(61, 2, 1), "*SECTION_SHELL", R.c10(2, 2), R.c10(0.1, 0.1, 0.1, 0.1), "*ELEMENT_SHELL", R.elem(61001, 61, B[50].elems[50000][4:])]
    setup(r, extra=shell)
    rc, _, err = r.run("statetransfer", CONF.replace("40]", "40, 61]"))
    r.check("셸 부품은 4 — 응력을 옮기지 못한다고 말한다", rc == 4 and "솔리드가 아닌" in err, (rc, err))

    print("F. 꼴")
    big = lambda n, p: (p[0] - 1.0e-3, p[1], p[2])
    setup(r, shift=big, stress=lambda q: [[-1.234567891e-3, -2.345678912e2, -3.45678912e-12, -4.5678912e-1, -5.678912e1, -6.78912e-5]])
    d = r.text("dynain")
    line = d.split("*INITIAL_STRESS_SOLID\n")[1].split("\n")[1]
    rc, out, err = r.run("statetransfer", CONF)
    S1 = R.stress_table(r.text("out.k"))[0] if rc == 0 else {}
    r.check("붙은 수(칸 사이에 빈칸이 없다)를 고정 폭으로 읽는다", len(line.split()) == 1 and rc == 0 and close(S1[30000][0], [-1.234567891e-3, -2.345678912e2, -3.45678912e-12, -4.5678912e-1, -5.678912e1, -6.78912e-5], 1e-9), (line, out + err))
    B = setup(r)
    r.write("drop.k", r.text("drop.k").replace("\n", "\r\n"), newline="")
    r.write("dynain", r.text("dynain").replace("\n", "\r\n"), newline="")
    rc, out, err = r.run("statetransfer", CONF)
    t = r.text("out.k") if rc == 0 else ""
    r.check("CRLF 덱은 CRLF 로 나온다", rc == 0 and t.count("\r\n") == t.count("\n") > 100, out + err)
    setup(r)
    r.write("dynain", "\n".join(["*KEYWORD"] + R.mesh(R.stack().values()) + ["*INITIAL_STRESS_SOLID"] + [l for p in R.stack().values() for q in p.elems for l in (R.c10(q, 1), R.c10(-0.5, -0.25, -1.5, 0.125, 0.0, 0.0))] + ["*END", ""]))
    rc, out, err = r.run("statetransfer", CONF)
    r.check("LARGE 0 카드도 읽는다", rc == 0 and close(R.stress_table(r.text("out.k"))[0][30000][0], [-0.5, -0.25, -1.5, 0.125, 0, 0]), out + err)
    lng = ["*KEYWORD LONG=Y"]
    base = R.stack()
    for pid, b in base.items():
        lng += ["*PART", R.LAYERS[pid][0], "".join("%20s" % x for x in (pid, 1, 1))]
    lng += ["*MAT_ELASTIC", "".join("%20s" % x for x in (1, "7.85E-9", "2.0E5", 0.3)), "*SECTION_SOLID", "".join("%20s" % x for x in (1, 1)), "*NODE"]
    lng += ["%20d%20.12E%20.12E%20.12E" % ((n,) + p) for b in base.values() for n, p in b.nodes.items()] + ["*ELEMENT_SOLID"]
    lng += ["".join("%20d" % x for x in [q, b.pid] + ns) for b in base.values() for q, ns in b.elems.items()] + ["*END", ""]
    r.write("drop.k", "\n".join(lng))
    r.write("dynain", R.dynain(base.values(), shift, stress))
    rc, out, err = r.run("statetransfer", CONF)
    t = r.text("out.k") if rc == 0 else ""
    r.check("LONG=Y 덱 — 새 응력 카드는 보통 폭(-)이라고 적는다", rc == 0 and "*INITIAL_STRESS_SOLID-" in t.replace(" ", ""), out + err)
    j20 = lambda v, f="%20.12E": "".join(f % x for x in v)
    wide = ["*KEYWORD LONG=Y", "*NODE"] + ["%20d" % n + j20(shift(n, p)) for b in base.values() for n, p in b.nodes.items()]
    wide += ["*ELEMENT_SOLID"] + [j20([q, b.pid] + ns, "%20d") for b in base.values() for q, ns in b.elems.items()] + ["*INITIAL_STRESS_SOLID"]
    for b in base.values():
        for e in b.elems:
            v = [x + [0.0] for x in stress(e)]
            wide += [j20((e, len(v), 0, 1, 0), "%20d")] + [j20(x[k:k + 5]) for x in v for k in (0, 5)]
    wide += ["*INITIAL_FOAM_REFERENCE_GEOMETRY_RAMP", "%20d" % 77] + ["%20d" % n + j20((p[0], p[1], p[2] * 1.3)) for n, p in base[30].nodes.items()]
    r.write("dynain", "\n".join(wide + ["*END", ""]))
    want = sum(len(base[p].elems) for p in CORE if p != 30)
    for name, text in (("LONG=Y", "\n".join(lng)), ("보통 폭", deck(base))):
        r.write("drop.k", text)
        rc, out, err = r.run("statetransfer", CONF)
        t = r.text("out.k") if rc == 0 else ""
        x, w = R.cards(t.replace(" +", "+")), 20 if name == "LONG=Y" else 10
        got = x.get("*INITIAL_STRESS_SOLID" + ("" if w == 20 else "+"), [[]])[0]
        near = all(close([float(q) for q in R.fixed(got[i + 1], (20,) * 5) + R.fixed(got[i + 2], (20,))], stress(int(got[i][:20]))[0]) for i in range(0, len(got), 1 + 2 * len(stress(20000)))) if got else False
        r.check("LONG=Y dynain → %s 덱 — 카드의 폭을 바로 적는다" % name, rc == 0 and near and len(got) == want * (1 + 2 * len(stress(20000))), out + err)
        ramp = x.get("*INITIAL_FOAM_REFERENCE_GEOMETRY_RAMP", [[""]])[0]
        r.check("LONG=Y dynain → %s 덱 — 기준 형상과 걸음 수를 덱의 폭으로" % name, ramp[0] == "%*d" % (w, 77) and len(ramp) == 1 + len(base[30].nodes) and len(ramp[1]) == (80 if w == 20 else 56), ramp[:2])

    print("G. 기준 형상")
    B = R.stack()
    ref = {n: (p[0], p[1], p[2] * 1.3) for n, p in B[30].nodes.items()}
    foam = ["*INITIAL_FOAM_REFERENCE_GEOMETRY"] + [R.node(n, p) for n, p in ref.items()]
    r.fresh()
    r.write("drop.k", deck(B, foam))
    r.write("dynain", R.dynain(B.values(), shift, stress))
    rc, out, err = r.run("statetransfer", CONF)
    t = r.text("out.k") if rc == 0 else ""
    S1 = R.stress_table(t)[0]
    r.check("기준 형상 줄이 있는 부품은 응력을 넣지 않는다", rc == 0 and not any(q in S1 for q in B[30].elems) and all(q in S1 for q in B[20].elems), out + err)
    r.check("덱의 기준 형상 줄은 그대로다", R.cards(t).get("*INITIAL_FOAM_REFERENCE_GEOMETRY") == R.cards(r.text("drop.k")).get("*INITIAL_FOAM_REFERENCE_GEOMETRY"))
    M = rot((0, 0, 1), 90)
    Bp = R.stack()
    for b in Bp.values():
        b.nodes = {n: apply(M, p) for n, p in b.nodes.items()}
    r.write("drop.k", deck(Bp))
    r.write("ref.k", "\n".join(["*KEYWORD"] + foam + ["*END", ""]))
    rc, out, err = r.run("statetransfer", CONF + "reference: ref.k\nrotate: {axis: [0, 0, 1], angle: 90}\n")
    rows = {int(l[:8]): tuple(float(l[8 + 16 * k:24 + 16 * k]) for k in range(3)) for b in R.cards(r.text("out.k") if rc == 0 else "").get("*INITIAL_FOAM_REFERENCE_GEOMETRY", []) for l in b}
    r.check("reference 의 줄을 넣고 좌표와 함께 돌린다", rc == 0 and len(rows) == len(ref) and all(max(abs(a - b) for a, b in zip(rows[n], apply(M, ref[n]))) < 1e-6 for n in ref), out + err)
    half = ["*INITIAL_FOAM_REFERENCE_GEOMETRY"] + [R.node(n, p) for n, p in list(ref.items())[:70]]
    r.write("drop.k", deck(B, half))
    rc, _, err = r.run("statetransfer", CONF)
    r.check("요소 일부만 줄이 있으면 4", rc == 4 and "일부" in err, (rc, err))

    print("H. 이력")
    B = setup(r)
    man = {"schema": "prestress.manifest/1", "state": "relaxed", "made_by": {"tool": "relaxjudge", "version": "x"}, "inputs": [{"role": "setinstall", "name": "set.zip", "sha256": "a" * 64, "json_sha256": "b" * 64}], "outputs": [],
           "parts": [{"pid": p, "method": "stress", "elements": 36} for p in CORE], "materials": [], "assumptions": [{"field": "a", "value": 1, "why": "b", "by": "me"}], "judge": {"verdict": "pass"}, "own": 7}
    r.write("in.prestress.json", json.dumps(man))
    rc, out, err = r.run("statetransfer", CONF + "manifest: in.prestress.json\n")
    m = r.json("out.prestress.json")
    r.check("state 가 applied", rc == 0 and m.get("state") == "applied" and m.get("made_by", {}).get("tool") == "statetransfer", out + err)
    r.check("넣은 수 · 덱의 수 · 솔버가 읽은 수(null)", m.get("counts") == {"written": 108, "in_deck": 144, "read_by_solver": None}, m.get("counts"))
    r.check("앞의 칸은 지킨다 — 가정 · 판정 · 모르는 칸", m.get("assumptions") == man["assumptions"] and m.get("judge") == man["judge"] and m.get("own") == 7)
    r.check("앞 단계의 입력(설치 정보의 지문)을 지키고 읽은 파일 셋을 더한다 · 낸 덱의 지문", m.get("inputs", [None])[0] == man["inputs"][0] and [x["name"] for x in m["inputs"][1:]] == ["in.prestress.json", "drop.k", "dynain"] and m["outputs"][0]["sha256"] == hashlib.sha256(r.text("out.k").encode()).hexdigest(), (m.get("inputs"), m.get("outputs")))
    N1 = R.node_table(r.text("out.k"))
    txt = "".join("E %d %s\n" % (q, " ".join(map(str, ns))) for p in CORE for q, ns in sorted(B[p].elems.items()))
    txt += "".join("N %d %s\n" % (n, " ".join(str(int(math.floor(abs(x) * 1e6 + 0.5)) * (1 if x >= 0 else -1)) for x in N1[n])) for n in sorted(n for p in CORE for n in B[p].nodes))
    r.check("메시 지문 — 요소 · 절점 수와 셈", m.get("mesh") == {"sha256": hashlib.sha256(txt.encode()).hexdigest(), "elements": 108, "nodes": 294, "rounding_mm": 1e-6}, m.get("mesh"))
    less = dict(man, parts=man["parts"][:2])
    r.write("in.prestress.json", json.dumps(less))
    rc, out, err = r.run("statetransfer", CONF + "manifest: in.prestress.json\n")
    m2 = r.json("out.prestress.json")
    r.check("이력에 없던 부품을 옮기면 parts 에 더한다 — 관문이 그 요소까지 센다", rc == 0 and [(p["pid"], p["elements"], p["method"]) for p in m2.get("parts", [])] == [(20, 36, "stress"), (30, 36, "stress"), (40, 36, "stress")] and m2["mesh"] == m["mesh"], m2.get("parts"))
    man["state"] = "pressed"
    r.write("in.prestress.json", json.dumps(man))
    rc, out, err = r.run("statetransfer", CONF + "manifest: in.prestress.json\n")
    r.check("판정을 지나지 않은 이력이면 말한다", rc == 0 and "relaxed 가 아니라 pressed" in out + err, out + err)
    man["judge"] = {"verdict": "fail"}
    r.write("in.prestress.json", json.dumps(man))
    was = r.text("out.k")
    rc, _, err = r.run("statetransfer", CONF + "manifest: in.prestress.json\n")
    r.check("판정이 불합격인 이력이면 4 — 앞의 산출은 그대로", rc == 4 and "불합격" in err and r.text("out.k") == was, (rc, err))
    for verdict, says in (({"verdict": "undetermined"}, "undetermined"), (None, "없음"), ({"verdict": "pass"}, "")):
        man.update(judge=verdict, state="relaxed" if says == "" else "pressed")
        r.write("in.prestress.json", json.dumps(man))
        r.run("statetransfer", CONF + "manifest: in.prestress.json\n")
        _, out, err = r.run("prestressgate", "model: out.k\nmanifest: out.prestress.json\n", "g.yaml")
        r.check("관문이 판정 %s 을 %s" % (says or "pass", "말한다" if says else "말하지 않는다"), ("통과한 기록이 없는" in out + err) == bool(says) and says in out + err, out + err)
    man["parts"][1]["method"] = "refgeom"
    r.write("in.prestress.json", json.dumps(man))
    rc, _, err = r.run("statetransfer", CONF + "manifest: in.prestress.json\n")
    r.check("이력의 방법과 다르면 4", rc == 4 and "refgeom" in err, (rc, err))
    r.write("in.prestress.json", "{\"schema\": \"other/1\"}")
    r.check("이력이 아니면 1", r.run("statetransfer", CONF + "manifest: in.prestress.json\n")[0] == 1)

    print("I. 설정")
    setup(r)
    for name, conf, words in (("모르는 키", CONF + "rotat: 1\n", "rotate"), ("dynain 이 없다", CONF.replace("dynain: dynain\n", ""), "dynain"), ("parts 가 없다", CONF.replace("parts: [20, 30, 40]\n", ""), "parts"),
                              ("입력을 덮는 산출", CONF.replace("out.k", "drop.k"), "drop.k"), ("없는 파일", CONF.replace("dynain: dynain", "dynain: none"), "none"), ("history 의 모르는 값", CONF + "history: maybe\n", "history")):
        rc, _, err = r.run("statetransfer", conf)
        r.check("%s — 1 · 까닭을 stderr 에 · 아무것도 쓰지 않는다" % name, rc == 1 and words in err and "[ERROR]" in err and not r.has("out.k") and not r.has("out.statetransfer.json"), (rc, err))
    setup(r, shift=lambda n, p: (p[0] + 2.0, p[1], p[2]))
    rc, _, err = r.run("statetransfer", CONF)
    r.check("자리가 크게 다르면 4 — rotate · max_shift 를 권한다", rc == 4 and "rotate" in err and "max_shift" in err, (rc, err))
    r.check("max_shift 를 적으면 지난다", r.run("statetransfer", CONF + "max_shift: 3\n")[0] == 0)

    print("J. 자체 검사")
    B = setup(r, shift=lambda n, p: (p[0], p[1], p[2] - (0.6 if n in R.stack()[30].nodes and p[2] > 1.2 else 0)))
    rc, _, err = r.run("statetransfer", CONF)
    r.check("요소가 뒤집히면 5 · 덱을 남기지 않는다", rc == 5 and "뒤집힌" in err and not r.has("out.k") and r.json("out.statetransfer.json").get("status") == "failed", (rc, err))
    return r.done()


if __name__ == "__main__":
    sys.exit(main())
