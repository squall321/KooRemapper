#!/usr/bin/env python3
# relaxbundle 이 눌린 부품과 이웃만 잘라 낸 이완 묶음을 손으로 지은 적층 덱과 견주는 회귀 시험
"""눌린 부품만 잘라 균형을 푸는 덱 (2026-12-27).

왜 이 시험이 있나.

  손으로 자르면 안쪽 접촉 하나가 조용히 빠지고, 받칠 것이 없는 부품은 풀이 첫머리에 날아가고, 잘린 자리를 붙들지 않으면 이웃이 통째로 밀린다. 풀이가
  끝나도 그 결과는 멀쩡해 보인다. 그래서 무엇을 넣고 뺐는지를 원래 덱과 숫자로 견준다.

무엇을 보나.
  A. 자르기 — 맞는 부품만 · 원래 번호 그대로 · 안쪽 접촉 수가 원래와 같다 · 하중 · 속도 · 바닥 · 다른 풀이 카드는 없다
  B. 접촉 — 눌러 넣으며 붙는 짝은 일반 접촉으로, 눌린 부품끼리 붙은 짝은 그대로. keep · install_cids · 섞인 짝은 거절
  C. 떼어 낸 자리 — 절점을 나누던 곳 · 바깥 겹의 바깥면 · 강체. fix_far_boundary: false
  D. 떠 있는 부품 — 4 와 그 이름
  E. 초기응력 · 기준 형상 — 묶음의 것만, 덱 안의 것과 따로 낸 파일
  F. 풀이 카드 — 암시적 · 명시적 · 이완 시간의 어림을 손 계산과 견준다 · 너무 길면 거절
  G. 구속 · 세트 — 강체에 붙은 절점, 묶음 밖을 뺀 세트
  H. 꼴 — CRLF · LONG=Y · 인클루드로 나뉜 덱
  I. 설정 오류 · 앞서 낸 묶음을 덮지 않는다
  J. 낸 묶음에서 다시 잘라도 같은 부품이다

usage: test_relaxbundle.py <KooRemapper 바이너리>
"""
import math
import sys

import relax_decks as R

c10 = R.c10
CORE = (20, 30, 40)
CONF = "model: full.k\ncore: [20, 30, 40]\noutput: bundle/\n"
BASE = R.Block(70, 70000, 70000, (-1, -1, -1.0), (7, 7, 0.0), (4, 4, 1))         # 아래 판(10) 밑의 강체
FAR = [R.Block(90 + i, 90000 + 1000 * i, 90000 + 1000 * i, (30 + 5 * i, 0, 0), (32 + 5 * i, 2, 1), (2, 2, 1)) for i in range(3)]


def blocks():
    B = dict(R.stack())
    side = R.Block(60, 60000, 60000, (6, 0, 1.3), (9, 6, 2.1), (3, 6, 1))        # 위 판(50)과 절점을 나누는 옆 부품
    same = {p: n for n, p in B[50].nodes.items()}
    turn = {n: same[p] for n, p in side.nodes.items() if p in same}
    side.elems = {e: [turn.get(n, n) for n in ns] for e, ns in side.elems.items()}
    side.nodes = {n: p for n, p in side.nodes.items() if n not in turn}
    B.update({b.pid: b for b in [side, BASE] + FAR})
    return B, set(turn.values())


def contact(kind, a, b, cid=0, name="", sa=3, sb=3):
    return ["*CONTACT_%s%s" % (kind, "_ID" if cid else "")] + ([c10(cid) + name] if cid else []) + [c10(a, b, sa, sb), c10("", "", "", "", "", "", 0.0, "1.0E20"), c10(1.0, 1.0)]


CONTACTS = [contact("TIED_SURFACE_TO_SURFACE", 10, 20, 101, "tape to low plate"), contact("TIED_SURFACE_TO_SURFACE", 20, 30, 102, "tape to foam"),
            contact("TIED_SURFACE_TO_SURFACE", 30, 40, 103, "foam to tape"), contact("TIED_SURFACE_TO_SURFACE", 40, 50, 104, "tape to up plate"),
            contact("AUTOMATIC_SINGLE_SURFACE", 0, 0, sa=0, sb=0), contact("AUTOMATIC_SURFACE_TO_SURFACE", 10, 70, 106, "low plate to base"),
            contact("AUTOMATIC_SURFACE_TO_SURFACE", 90, 91, 107, "far pair"), contact("TIED_SURFACE_TO_SURFACE", 91, 92, 108, "far tie")]
LOADS = ["*INITIAL_VELOCITY", c10(0), c10(0.0, 0.0, -5000.0), "*LOAD_BODY_Z", c10(7, 9810.0), "*RIGIDWALL_PLANAR", c10(0), c10(0, 0, -2, 0, 0, 1, 0.1),
         "*CONTROL_TERMINATION", c10(0.001), "*CONTROL_DYNAMIC_RELAXATION", c10(250, 0.001, 0.995), "*DATABASE_GLSTAT", c10("1.0E-6"), "*DAMPING_GLOBAL", c10(0, 10.0)]
MID = {60: 1, 70: 4, 90: 1, 91: 1, 92: 1}


def deck(B, contacts=None, extra=(), mats=None, skip=(), mid=None, stress=(30, 90)):
    mid = {**MID, **(mid or {})}
    L = ["*KEYWORD", "*TITLE", "full model"] + (mats or R.MATS)
    for pid, b in B.items():
        L += R.part(pid, R.LAYERS[pid][0] if pid in R.LAYERS else "part_%d" % pid, mid.get(pid, R.LAYERS.get(pid, (0, 0, 0, 1))[3]))
    L += R.mesh(B.values())
    for k in contacts if contacts is not None else CONTACTS:
        L += k
    if stress:
        L.append("*INITIAL_STRESS_SOLID")
        for p in stress:
            for e in B[p].elems:
                L += R.stress_card(e, [[-0.1, -0.1, -0.25 - e * 1e-6, 0, 0, 0]])
    return "\n".join(L + [x for x in LOADS if x not in skip] + list(extra) + ["*END", ""])


def pids(text):
    return {int(R.fixed(b[1], (10,))[0]) for b in R.cards(text).get("*PART", [])}


def elems(text):
    return {int(f[0]): (int(f[1]), tuple(int(x) for x in f[2:])) for b in R.cards(text).get("*ELEMENT_SOLID", []) for f in (R.fixed(l, (8,) * 10) for l in b)}


def held(text):
    """마지막 *BOUNDARY_SPC_SET 이 가리키는 절점 세트"""
    c = R.cards(text)
    if "*BOUNDARY_SPC_SET" not in c:
        return set()
    sid = int(R.fixed(c["*BOUNDARY_SPC_SET"][-1][0], (10,))[0])
    for b in c.get("*SET_NODE_LIST", []):
        if int(R.fixed(b[0], (10,))[0]) == sid:
            return {int(x) for l in b[1:] for x in R.fixed(l, (10,) * 8) if x}
    return set()


def main(binary):
    r = R.Runs(binary, "relaxbundle")

    def go(conf=CONF, text=None, extra=None, keep=False):
        if not keep:
            r.fresh()
        if text is not None:
            r.write("full.k", text)
        for n, t in (extra or {}).items():
            r.write(n, t)
        rc, out, err = r.run("relaxbundle", conf)
        return rc, (r.text("bundle/bundle.k") if r.has("bundle/bundle.k") else ""), r.json("bundle/bundle.json"), "%s %s" % (out, err)

    B, shared = blocks()
    full = deck(B)
    print("A. 자르기")
    rc, t, j, msg = go(text=full)
    c = R.cards(t)
    r.check("끝 코드 0 · 상태 ok", rc == 0 and j.get("status") == "ok", msg)
    r.check("맞는 부품만 — core 셋과 닿는 이웃 둘", pids(t) == {10, 20, 30, 40, 50} and {p["pid"]: p["ring"] for p in j["parts"]} == {10: 1, 20: 0, 30: 0, 40: 0, 50: 1}, (pids(t), msg))
    want = {e: (p, tuple(ns)) for p in (10, 20, 30, 40, 50) for e, ns in B[p].elems.items()}
    r.check("요소는 원래 번호 · 파트 · 연결 그대로", elems(t) == want, len(elems(t)))
    N = {n: p for p in (10, 20, 30, 40, 50) for n, p in B[p].nodes.items()}
    r.check("절점도 원래 번호와 자리 그대로 · 남의 절점은 없다", R.node_table(t) == N, len(R.node_table(t)))
    k = j["contact_counts"]
    r.check("접촉 수의 표 — 원래 8 · 두 쪽이 안쪽 5 · 묶음 5", (k["in_model"], k["both_sides_inside"], k["in_bundle"]) == (8, 5, 5) and sum(len(v) for q, v in c.items() if q.startswith("*CONTACT_")) == 5, k)
    r.check("형마다의 수", {q["type"]: (q["in_model"], q["in_bundle"]) for q in k["by_type"]} == {"TIED_SURFACE_TO_SURFACE": (5, 4), "AUTOMATIC_SINGLE_SURFACE": (1, 1), "AUTOMATIC_SURFACE_TO_SURFACE": (2, 0)}, k["by_type"])
    r.check("뺀 접촉에는 까닭이 있다", all(q.get("why") for q in j["contacts"] if q["action"] == "dropped") and sum(q["action"] == "dropped" for q in j["contacts"]) == 3, j["contacts"])
    r.check("하중 · 속도 · 바닥 · 감쇠가 없다", not [q for q in c if q.startswith(("*LOAD", "*RIGIDWALL", "*INITIAL_VELOCITY", "*DAMPING"))], list(c))
    r.check("뺀 카드가 보고에 있다", {"*INITIAL_VELOCITY", "*LOAD_BODY_Z", "*RIGIDWALL_PLANAR", "*DAMPING_GLOBAL", "*CONTROL_DYNAMIC_RELAXATION"} <= {d["keyword"] for d in j["dropped"]}, j["dropped"])
    r.check("원래 덱의 끝 시각 · 이완 카드가 남지 않는다", len(c["*CONTROL_TERMINATION"]) == 1 and "*CONTROL_DYNAMIC_RELAXATION" not in c, c.get("*CONTROL_TERMINATION"))
    r.check("재질 · 곡선 · 단면은 그대로", all(q in c for q in ("*MAT_ELASTIC", "*MAT_LOW_DENSITY_FOAM", "*DEFINE_CURVE", "*SECTION_SOLID")), list(c))
    r.check("솔버로 돌려 보지 못했다고 적는다", any("LS-DYNA" in s for s in j["not_verified"]) and any("초기응력" in s for s in j["not_verified"]), j.get("not_verified"))

    print("B. 접촉")
    act = {q["cid"]: (q["action"], q.get("type_in_bundle")) for q in j["contacts"]}
    r.check("눌러 넣으며 붙는 짝(10-20 · 40-50)은 일반 접촉으로", act[101] == act[104] == ("slid", "AUTOMATIC_SURFACE_TO_SURFACE"), act)
    r.check("눌린 부품끼리 붙은 짝(20-30 · 30-40)은 그대로", act[102] == act[103] == ("kept", "TIED_SURFACE_TO_SURFACE") and len(c.get("*CONTACT_TIED_SURFACE_TO_SURFACE_ID", [])) == 2, act)
    s = {int(R.fixed(b[0], (10,))[0]): b for b in c.get("*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID", [])}
    r.check("푼 접촉은 같은 번호 · 같은 두 부품 · 어림한 마찰", set(s) == {101, 104} and R.fixed(s[101][1], (10,) * 4) == ["10", "20", "3", "3"] and abs(float(R.fixed(s[101][2], (10,))[0]) - 0.2) < 1e-9, s)
    r.check("마찰이 어림이라고 적는다", sum("friction" in a["field"] for a in j["assumptions"]) == 2, j["assumptions"])
    one = [q for q in j["contacts"] if q["type"] == "AUTOMATIC_SINGLE_SURFACE"][0]
    r.check("번호 없는 접촉에 번호를 단다 — 판정이 rcforc 와 짝짓는다", one["interface"] > 108 and int(R.fixed(c["*CONTACT_AUTOMATIC_SINGLE_SURFACE_ID"][0][0], (10,))[0]) == one["interface"], one)
    rc, t2, j2, msg = go(CONF + "contact: {tied_install: keep}\n", full)
    r.check("keep — 묶는 접촉 넷이 그대로", rc == 0 and len(R.cards(t2).get("*CONTACT_TIED_SURFACE_TO_SURFACE_ID", [])) == 4, msg)
    rc, t2, j2, msg = go(CONF + "contact:\n  install_cids: [104]\n  friction: 0.35\n", full)
    r.check("install_cids — 적은 것만 푼다 · 마찰도 적은 값", rc == 0 and [q["cid"] for q in j2["contacts"] if q["action"] == "slid"] == [104] and "0.35" in "".join(R.cards(t2)["*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID"][0]), msg)
    rc, t2, j2, msg = go(CONF + "contact: {install_cids: [108]}\n", full)
    r.check("묶음에 없는 번호는 3", rc == 3 and "108" in msg and not t2, (rc, msg))
    both = ["*SET_PART_LIST", c10(5), c10(10, 30)]
    mixed = [contact("TIED_SURFACE_TO_SURFACE", 5, 20, 101, "both", sa=2)] + CONTACTS[2:]
    rc, t2, j2, msg = go(text=deck(B, mixed, both))
    r.check("한 접촉이 두 뜻으로 묶으면 4 — install_cids 를 말한다", rc == 4 and "install_cids" in msg and not t2 and j2["status"] == "refused", (rc, msg))
    rc, t2, j2, msg = go(CONF + "contact: {install_cids: [101]}\n", deck(B, mixed, both))
    r.check("적어 주면 간다", rc == 0 and [q["cid"] for q in j2["contacts"] if q["action"] == "slid"] == [101], msg)

    print("C. 떼어 낸 자리")
    low = {n for n, p in B[10].nodes.items() if p[2] == 0.0}
    up = {n for n, p in B[50].nodes.items() if abs(p[2] - 2.1) < 1e-9}
    b = j["boundary"]
    r.check("절점을 나누던 곳과 바깥면이 고정된다", held(t) == shared | low | up, (len(held(t)), len(shared | low | up)))
    r.check("수를 갈라 적는다", (b["nodes"], b["shared_with_removed_parts"], b["outer_faces"]) == (len(shared | low | up), len(shared), len(low | up)), b)
    r.check("눌린 부품까지의 거리와 이웃 두께 — 5 배보다 가까우면 경고", abs(b["distance_from_core_mm"]) < 0.81 and abs(b["neighbor_thickness_mm"] - 0.8) < 1e-9 and any("neighbors.rings" in w for w in j["warnings"]), (b, j["warnings"]))
    rc, t2, j2, msg = go("model: full.k\ncore: [20, 30, 40]\nneighbors: {rings: 2, touching: true}\noutput: bundle/\n", full)
    r.check("두 겹이면 옆 부품과 밑의 강체까지", rc == 0 and pids(t2) == {10, 20, 30, 40, 50, 60, 70}, msg)
    rigid = [m for m in R.cards(t2).get("*MAT_RIGID", [])]
    r.check("바깥 겹의 강체는 재질에서 고정한다(CMO 1 · 7 · 7)", j2["boundary"]["rigid_parts"] == [70] and rigid and [float(x) for x in R.fixed(rigid[0][1], (10,) * 3)] == [1.0, 7.0, 7.0], (rigid, j2.get("boundary")))
    r.check("강체의 절점에는 SPC 를 걸지 않는다", not held(t2) & set(B[70].nodes) and held(t2) <= set(B[60].nodes) | shared, held(t2))
    r.check("위 판과 나누는 절점은 이제 안쪽이다", not held(t2) & shared, held(t2) & shared)
    free = R.MATS[:]
    free[free.index(c10(1.0, 7, 7))] = c10(0.0, 0, 0)
    rc, t2, j2, msg = go(CONF.replace("output", "neighbors: {rings: 2}\noutput"), deck(B, mats=free))
    rigid = R.cards(t2).get("*MAT_RIGID", [])
    r.check("풀려 있던 강체도 붙든다", rc == 0 and rigid and [float(x) for x in R.fixed(rigid[0][1], (10,) * 3)] == [1.0, 7.0, 7.0], msg)
    rc, t2, j2, msg = go(CONF.replace("output", "neighbors: {rings: 2}\noutput"), deck(B, mats=free, mid={90: 4}))
    r.check("묶음 밖과 나눠 쓰던 강체 재질도 그대로 고정한다", rc == 0 and j2["boundary"]["rigid_parts"] == [70], msg)
    rc, t2, j2, msg = go(CONF + "fix_far_boundary: false\n", full)
    r.check("fix_far_boundary: false — 고정하지 않고 경고한다", rc in (0, 4) and (rc == 4 or (not held(t2) and any("fix_far_boundary" in w for w in j2["warnings"]))), (rc, msg))
    rc, t2, j2, msg = go(CONF.replace("output", "neighbors: {rings: 1, exclude: [50]}\noutput"), full)
    r.check("뺀 이웃은 들어오지 않고 말한다", rc == 0 and pids(t2) == {10, 20, 30, 40} and any("50" in w and "exclude" in w for w in j2["warnings"]), msg)

    print("D. 떠 있는 부품")
    rc, t2, j2, msg = go("model: full.k\ncore: [20, 30, 40, 90]\noutput: bundle/\n", full)
    r.check("붙은 데 없는 부품이 있으면 4 와 그 이름", rc == 4 and "PID 90 (part_90)" in msg and "PID 30" not in msg and not t2 and j2["status"] == "refused" and "PID 90" in " ".join(j2["reasons"]), (rc, msg))
    rc, t2, j2, msg = go(text=deck(B, CONTACTS[5:]))
    r.check("접촉이 하나도 없는 적층 — 눌린 부품 셋이 모두 떠 있다", rc == 4 and all("PID %d" % p in msg for p in CORE) and "PID 10 " not in msg, (rc, msg))
    edge = dict(B)
    edge[80] = R.Block(80, 80000, 80000, (-2, 0, 2.1), (0, 6, 3.0), (2, 6, 1))         # 위 판의 윗모서리에만 맞댄 부품
    rc, t2, j2, msg = go("model: full.k\ncore: [20, 30, 40, 80]\noutput: bundle/\n", deck(edge))
    r.check("모서리만 맞댄 것은 닿은 것이 아니다 — 그 부품도 떠 있다", rc == 4 and "PID 80 (part_80)" in msg and "PID 50" not in msg, (rc, msg))
    rc, t2, j2, msg = go("model: full.k\ncore: [30]\nneighbors: {rings: 0}\noutput: bundle/\n", full)
    r.check("이웃을 넣지 않으면 폼이 떠 있다", rc == 4 and "PID 30 (foam)" in msg, (rc, msg))

    print("E. 초기응력 · 기준 형상")
    S, twice = R.stress_table(t)
    r.check("묶음의 요소에 걸린 것만 · 값 그대로", set(S) == set(B[30].elems) and not twice and all(abs(S[e][0][2] - (-0.25 - e * 1e-6)) < 1e-9 for e in S) and j["initial"]["stress_elements"] == 36, (len(S), j["initial"]))
    ref = ["*INITIAL_FOAM_REFERENCE_GEOMETRY"] + [R.node(n, p) for q in (20, 90) for n, p in B[q].nodes.items()]
    more = "\n".join(["*KEYWORD", "*INITIAL_STRESS_SOLID"] + [l for e in list(B[40].elems) + list(B[91].elems) for l in R.stress_card(e, [[0, 0, -0.5, 0, 0, 0]])] + ref + ["*END", ""])
    rc, t2, j2, msg = go(CONF + "initial: press.k\n", full, {"press.k": more})
    S = R.stress_table(t2)[0]
    rows = [int(l[:8]) for q in R.cards(t2).get("*INITIAL_FOAM_REFERENCE_GEOMETRY", []) for l in q]
    r.check("따로 낸 파일에서도 묶음의 것만", rc == 0 and set(S) == set(B[30].elems) | set(B[40].elems) and sorted(rows) == sorted(B[20].nodes), (rc, len(S), len(rows), msg))
    r.check("파일의 지문을 적는다", len(j2["initial"]["files"]) == 1 and len(j2["initial"]["files"][0]["sha256"]) == 64 and j2["initial"]["reference_nodes"] == len(B[20].nodes), j2.get("initial"))
    inc = full.replace("*END", "*INCLUDE\npress.k\n*END")
    rc, t2, j2, msg = go(text=inc, extra={"press.k": more.replace("*KEYWORD\n", "").replace("*END\n", "")})
    r.check("덱이 끌어온 파일이면 적지 않아도 따라온다", rc == 0 and set(R.stress_table(t2)[0]) == set(B[30].elems) | set(B[40].elems) and "*INCLUDE" not in t2, msg)
    rc, t2, j2, msg = go(CONF + "initial: press.k\n", full, {"press.k": "\n".join(["*KEYWORD", "*INITIAL_STRESS_SOLID"] + R.stress_card(91000, [[0] * 6]) + ["*END", ""])})
    r.check("묶음과 상관없는 파일은 3", rc == 3 and not t2, (rc, msg))
    rc, t2, j2, msg = go(text=deck(B, stress=()))
    r.check("풀 응력이 없으면 경고한다", rc == 0 and any("초기응력도" in w for w in j2["warnings"]), msg)

    print("F. 풀이 카드")
    need = ("*CONTROL_IMPLICIT_GENERAL", "*CONTROL_IMPLICIT_AUTO", "*CONTROL_IMPLICIT_SOLUTION", "*CONTROL_IMPLICIT_STABILIZATION", "*INTERFACE_SPRINGBACK_LSDYNA", "*DATABASE_GLSTAT", "*DATABASE_MATSUM", "*DATABASE_RCFORC", "*DATABASE_NODOUT", "*DATABASE_HISTORY_NODE")
    r.check("암시적 — 풀이 · 상태 · 판정에 쓸 출력 카드가 다 있다", all(q in c for q in need), [q for q in need if q not in c])
    out = float(R.fixed(c["*CONTROL_IMPLICIT_STABILIZATION"][0][0], (10,) * 4)[3])
    r.check("안정화 스프링을 끝나기 전에 걷는다", abs(out - 0.5) < 1e-9 and float(R.fixed(c["*CONTROL_TERMINATION"][0][0], (10,))[0]) == 1.0 and j["solve"]["stabilization_until"] == 0.5, out)
    ps = {int(R.fixed(q[0], (10,))[0]): {int(x) for l in q[1:] for x in R.fixed(l, (10,) * 8) if x} for q in c.get("*SET_PART_LIST", [])}
    r.check("내보낼 파트 세트에 묶음의 파트가 모두 있다", ps.get(int(R.fixed(c["*INTERFACE_SPRINGBACK_LSDYNA"][0][0], (10,))[0])) == {10, 20, 30, 40, 50}, ps)
    watch = {int(x) for l in c["*DATABASE_HISTORY_NODE"][0] for x in R.fixed(l, (10,) * 8) if x}
    r.check("이동을 볼 절점은 눌린 부품의 것", len(watch) == 48 and all(any(n in B[p].nodes for p in CORE) for n in watch), len(watch))

    rc, t2, j2, msg = go(CONF + "solver: explicit\n", full)
    x = R.cards(t2)
    r.check("명시적 — 이완 카드", rc == 0 and "*CONTROL_DYNAMIC_RELAXATION" in x and not [q for q in x if q.startswith("*CONTROL_IMPLICIT")], msg)
    f = R.fixed(x["*CONTROL_DYNAMIC_RELAXATION"][0][0], (10,) * 8)
    es = j2["solve"]["estimate"]
    r.check("감쇠 0.995 · 이완 동안에도 이력을 낸다(IDRFLG -1) · 끝 시각은 어림한 값", float(f[2]) == 0.995 and int(f[7]) == -1 and abs(float(f[3]) / es["relax_time"] - 1) < 1e-3, (f, es))
    # 손 계산 — 옆면이 받쳐진 층은 판 전체가 굽고 받치는 층이 스프링이다. 폼의 E 는 압축 곡선의 처음 기울기(0.1 / 0.5)다
    E = {10: (7.85e-9, 2e5, 0.3, 0.8), 20: (1e-9, 1.0, 0.45, 0.05), 30: (3e-10, 0.2, 0.0, 0.4), 40: (1e-9, 1.0, 0.45, 0.05), 50: (7.85e-9, 2e5, 0.3, 0.8)}
    order, w2 = [10, 20, 30, 40, 50], {}
    for i, p in enumerate(order):
        ro, e, nu, h = E[p]
        k = sum(E[q][1] / E[q][3] for q in order[max(0, i - 1):i + 2] if q != p)
        w2[p] = 500.564 * e * h * h / (12 * (1 - nu * nu) * ro * R.SIDE ** 4) + k / (ro * h)
    got = {q["pid"]: q["omega2_bending"] + q["omega2_support"] for q in es["parts"]}
    r.check("부품마다의 ω² 이 손 계산과 같다", set(got) == set(w2) and all(abs(got[p] / w2[p] - 1) < 1e-6 for p in w2), (got, w2))
    dts = []
    for p in order:
        ro, e, nu, h = E[p]
        dts.append(0.9 * min(h, 1.0) / math.sqrt(e * (1 - nu) / ((1 + nu) * (1 - 2 * nu) * ro)))
    dt = min(dts)
    slow = min(w2[p] for p in CORE)
    tau = max((1 - 0.995) / (slow * dt), 2 * dt / (1 - 0.995))
    r.check("시간 증분 · τ · 이완 시간도", abs(es["time_step"] / dt - 1) < 1e-3 and abs(es["relax_time"] / (5 * tau) - 1) < 1e-3 and "formula" in es, (es["time_step"], dt, es["relax_time"], 5 * tau))
    rc, t2, j2, msg = go(CONF + "solver: explicit\nrelax_time: 2.0e-5\n", full)
    r.check("relax_time 을 적으면 그 값 · 짧으면 얼마나 풀리는지 말한다", rc == 0 and abs(float(R.fixed(R.cards(t2)["*CONTROL_DYNAMIC_RELAXATION"][0][0], (10,) * 7)[3]) - 2e-5) < 1e-9 and j2["solve"]["relax_time_from"] == "config" and any("%" in w for w in j2["warnings"]), msg)
    soft = [q if q != c10(2, "1.0E-9", 1.0, 0.45) else c10(2, "1.0E-9", "1.0E-6", 0.45) for q in R.MATS]
    soft = [q.replace("%20s" % 0.1, "%20s" % "1.0E-5").replace("%20s" % 2.0, "%20s" % "2.0E-4") for q in soft]      # 폼의 곡선도 만 배 무르다
    rc, t2, j2, msg = go(CONF + "solver: explicit\n", deck(B, mats=soft))
    r.check("터무니없이 길면 4 — 암시적으로 풀라고 말한다", rc == 4 and "implicit" in msg and not t2, (rc, msg))
    rc, t2, j2, msg = go(text=deck(B, mats=soft))
    r.check("같은 덱도 암시적이면 간다", rc == 0, msg)

    print("G. 구속 · 세트")
    glue = ["*SET_NODE_LIST", c10(8), c10(10000, 10001, 60021, 90000), "*CONSTRAINED_EXTRA_NODES_SET", c10(70, 8), "*SET_PART_LIST", c10(9), c10(20, 30, 90),
            "*DATABASE_CROSS_SECTION_SET", c10(1), "*BOUNDARY_SPC_SET", c10(8, 0, 1, 1, 1)]
    rc, t2, j2, msg = go(CONF.replace("output", "neighbors: {rings: 2, exclude: [90]}\noutput"), deck(B, extra=glue[:5]))
    x = R.cards(t2)
    sets = {int(R.fixed(q[0], (10,))[0]): [int(v) for l in q[1:] for v in R.fixed(l, (10,) * 8) if v] for q in x.get("*SET_NODE_LIST", [])}
    r.check("강체에 붙은 절점 세트 — 묶음 밖의 절점을 뺀다", rc == 0 and "*CONSTRAINED_EXTRA_NODES_SET" in x and sets.get(8) == [10000, 10001, 60021], (sets.get(8), msg))
    via = [contact("AUTOMATIC_SINGLE_SURFACE", 9, 0, 105, "by set", sa=2, sb=0)]
    rc, t2, j2, msg = go(text=deck(B, CONTACTS[:4] + via, glue[5:8]))
    x = R.cards(t2)
    sets = {int(R.fixed(q[0], (10,))[0]): [int(v) for l in q[1:] for v in R.fixed(l, (10,) * 8) if v] for q in x.get("*SET_PART_LIST", [])}
    r.check("접촉이 가리키는 파트 세트도 묶음의 것만", rc == 0 and sets.get(9) == [20, 30] and [q["a_pids"] for q in j2["contacts"] if q["cid"] == 105] == [[20, 30]], (sets, msg))
    rc, t2, j2, msg = go(text=deck(B, extra=["*SET_NODE_LIST", c10(8), c10(10000, 90000), "*BOUNDARY_SPC_SET", c10(8, 0, 1, 1, 1)]))
    x = R.cards(t2)
    r.check("원래 덱의 고정은 묶음의 절점만 남는다", rc == 0 and len(x["*BOUNDARY_SPC_SET"]) == 2 and j2["boundary"]["spc_kept_from_model"] == 1, msg)

    print("H. 덱의 꼴")
    r.fresh()
    r.write("full.k", full.replace("\n", "\r\n"), newline="")
    rc, t2, j2, msg = go(keep=True)
    r.check("CRLF 덱도 같은 묶음 · 줄 끝도 CRLF", rc == 0 and elems(t2.replace("\r", "")) == want and t2.count("\r\n") == t2.count("\n") == t2.count("\r"), msg)
    head, tail = full.split("*CONTACT_", 1)
    rc, t2, j2, msg = go(text="*KEYWORD\n*INCLUDE\nmesh.k\n*INCLUDE\njoin.k\n*END\n", extra={"mesh.k": head.replace("*KEYWORD\n", ""), "join.k": "*CONTACT_" + tail.replace("*END\n", "")})
    r.check("인클루드로 나뉜 덱도 같은 묶음", rc == 0 and elems(t2) == want and j2["contact_counts"]["in_bundle"] == 5, msg)
    c20 = lambda *v: "".join("%20s" % q for q in v)
    L = ["*KEYWORD LONG=Y", "*MAT_ELASTIC", c20(1, "7.85E-9", "2.0E5", 0.3), "*SECTION_SOLID", c20(1, 1)]
    for p in (10, 20, 30, 40, 50, 90):
        L += ["*PART", "part_%d" % p, c20(p, 1, 1)]
    L += ["*NODE"] + ["%20d%20.12E%20.12E%20.12E" % ((n,) + q) for p in (10, 20, 30, 40, 50, 90) for n, q in B[p].nodes.items()]
    L += ["*ELEMENT_SOLID"] + ["".join("%20d" % q for q in [e, p] + ns) for p in (10, 20, 30, 40, 50, 90) for e, ns in B[p].elems.items()]
    for cid, a, b_ in ((101, 10, 20), (102, 20, 30), (103, 30, 40), (104, 40, 50)):
        L += ["*CONTACT_TIED_SURFACE_TO_SURFACE_ID", c20(cid) + "tie", c20(a, b_, 3, 3), c20(0.0), c20(1.0, 1.0)]
    rc, t2, j2, msg = go(text="\n".join(L + ["*END", ""]))
    r.check("LONG=Y 덱 — 새로 적는 카드도 20 칸이다", rc == 0 and t2.startswith("*KEYWORD LONG=Y") and R.cards(t2)["*CONTROL_IMPLICIT_GENERAL"][0][0][:20].strip() == "1" and j2["contact_counts"]["in_bundle"] == 4, msg)

    print("I. 설정")
    for name, conf, code in (("모르는 키", CONF + "neighbours: {rings: 1}\n", 1), ("core 가 없다", "model: full.k\noutput: bundle/\n", 1), ("덱에 없는 부품", CONF.replace("30", "31"), 3), ("0.995 를 넘는 감쇠", CONF + "damping: 0.999\n", 1),
                             ("모르는 풀이", CONF + "solver: magic\n", 1), ("core 를 뺀다고도 적었다", CONF + "neighbors: {exclude: [20]}\n", 1), ("없는 덱", CONF.replace("full.k", "none.k"), 1)):
        rc, t2, j2, msg = go(conf, full)
        r.check("%s — %d · 덱이 없다" % (name, code), rc == code and "[ERROR]" in msg and not t2, (rc, msg))
    top = 2147483647
    two = CONF.replace("output", "neighbors: {rings: 2}\noutput")               # 아래 판(10)과 그 밑(70)이 강체 재질 하나를 나눠 쓴다 — 바깥 것만 고정하느라 재질을 베낀다
    for name, conf, at, room, top in (("세트", CONF, lambda n: {"extra": ["*SET_NODE_LIST", c10(n), c10(10001)]}, 2, top),
                                 ("곡선", CONF, lambda n: {"extra": ["*DEFINE_CURVE", c10(n), "%20s%20s" % (0.0, 1.0), "%20s%20s" % (1.0, 1.0)]}, 1, 999999999),   # 음수로 가리키는 칸이라 아홉 자리까지다
                                 ("접촉", CONF, lambda n: {"contacts": CONTACTS[:-1] + [contact("TIED_SURFACE_TO_SURFACE", 91, 92, n, "far tie")]}, 1, top),
                                 ("재질", two, lambda n: {"mid": {10: 4}, "extra": ["*MAT_ELASTIC", c10(n, "7.85E-9", "2.0E5", 0.3)]}, 1, top)):
        for n in (top - room, top - room + 1, top):
            rc, t2, j2, msg = go(conf, deck(B, **at(n)))
            if n == top - room:
                r.check("%s 번호가 %d — 한도까지 쓴다" % (name, n), rc == 0 and str(top) in t2 and "-21474" not in t2 and all(len(l) <= 80 for l in t2.split("\n")), (rc, msg))
            else:
                r.check("%s 번호가 %d — 넘친 번호를 쓰지 않고 4 · 까닭에 한도 · 덱이 없다" % (name, n), rc == 4 and str(top) in msg and "낮춘 뒤" in msg and not t2, (rc, msg))
    rc, t2, j2, msg = go(text=full)
    rc, t3, j3, msg = go(CONF.replace("40]", "40, 90]"), keep=True)
    r.check("거절해도 앞서 낸 덱은 그대로 · 기록은 거절이라고 적는다", rc == 4 and t3 == t2 and j3["status"] == "refused", (rc, msg))
    r.write("empty/note.txt", "x")
    rc, o, e = r.run("relaxjudge", "results: empty\nbundle: bundle/bundle.json\noutput: judge.json\n")
    r.check("거절된 묶음의 기록으로는 판정하지 않는다 — 1", rc == 1 and "refused" in e, (rc, e))

    print("J. 되풀이")
    rc, t2, j2, msg = go(text=full)
    rc, t3, j3, msg = go("model: bundle/bundle.k\ncore: [20, 30, 40]\noutput: again/\n", keep=True)
    r.check("낸 묶음은 다시 읽히는 덱이다", rc == 0 and elems(r.text("again/bundle.k")) == want, msg)
    return r.done()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
