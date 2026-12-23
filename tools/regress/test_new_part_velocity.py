#!/usr/bin/env python3
# apply_carryover_plan 의 new_part_velocity(report · inherit)가 새 파트에 맞닿은 이웃 파트의 초기 속도를 거는지 보는 회귀 시험
"""새 파트가 맞닿은 이웃의 초기 속도를 물려받기(사용자 결정 2026-12-23).

왜 이 시험이 있나 (2026-12-23).

  CAD 개정에 새로 생긴 파트는 덱의 초기 속도 카드에 들지 않아 낙하 해석에서 그 파트만 멈춘 채 풀린다. 기본 `report` 는 지금처럼 경고만 하고,
  `inherit` 는 맞닿은 이웃 파트의 초기 속도를 새 카드로 건다. 원래 카드 · 세트는 그대로 두고, 이웃들의 속도가 다르면 고르지 않고 말한다.

신탁(이 시험이 따로 짓는다 — 바이너리의 보고를 믿지 않는다).
  · 덱은 정육면체 파트들이다(test_new_part_contacts.py 의 덱) — B=1(x 0~1) · Q=2(x 1~2) · R=3(x 9~10 · 멂) · 새 파트 N=10
  · 새 카드의 값은 이 시험이 손으로 적은 칸과 같아야 하고, 새 절점 세트의 멤버는 산출 덱의 *ELEMENT 에서 읽은 N 의 절점과 같아야 한다
  · 새 블록을 뺀 나머지 줄은 report 산출과 같아야 한다

usage: test_new_part_velocity.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_new_part_contacts as T                                                                     # noqa: E402
from test_new_part_contacts import Deck_with, blocks, check, contact, far, fields, go, include_case, near, warned   # noqa: E402

INH = "new_part_velocity: inherit\n"
KIND = "new_part_no_initial_velocity"
V = fields("0.0", "0.0", "-5000.0")
Z = fields("0.0")
CONTACT_ALL = contact("AUTOMATIC_SINGLE_SURFACE", 0, 0, 5, 0)


def on_q(base=1000, pid=10, **kw):
    """Q(2)에만 닿는 새 파트 — B 의 모서리(x 1 · y 1)에서 0.25 떨어진다(닿음 여유 0.025)"""
    return near(pid=pid, x=1.25, base=base, **kw)


def sets_of(deck=None):
    """절점 세트 21 · 22 · 23 은 파트 1 · 2 · 3 의 절점 전부 · 파트 세트 51 은 파트 1 2"""
    d = deck or T.Deck()
    L = []
    for sid, pid in ((21, 1), (22, 2), (23, 3)):
        ns = d.of[pid][0]
        L += ["*SET_NODE_LIST", fields(sid)] + [fields(*ns[k:k + 8]) for k in range(0, len(ns), 8)]
    return L + ["*SET_PART_LIST", fields(51), fields(1, 2)]


SETS = None


def nodes_in(lines, pid):
    """산출 덱의 그 파트 절점 — *ELEMENT_SOLID 에서 읽는다(표준 여덟 칸 · i10 열 칸)"""
    out, w = set(), 10 if "I10=Y" in lines[0] else 8
    for b in blocks(lines, "*ELEMENT_SOLID"):
        for l in b[1:]:
            f = [int(l[k:k + w]) for k in range(0, len(l.rstrip()), w)]
            if f[1] == pid:
                out.update(f[2:])
    return sorted(out)


def toks(line, w=10):
    if "," in line:
        t = [x.strip() for x in line.split(",")]
    else:
        t = [line[k:k + w].strip() for k in range(0, len(line), w)]
    while t and t[-1] in ("", "0", "0.0"):
        t.pop()
    return t


def vel(rep, k=0):
    return (rep.get("added") or [{}])[k].get("velocity")


def fresh(o, base):
    """report 산출(base)에 없던 끝의 블록들 — (새 블록의 줄, 나머지가 report 산출과 같은가)"""
    head = [l for l in base if not l.startswith("$")]
    got = [l for l in o or [] if not l.startswith("$")]
    cut = next((i for i, l in enumerate(head) if l.upper().startswith("*END")), len(head))
    n = len(got) - len(head)
    return got[cut:cut + n], n >= 0 and got[:cut] + got[cut + n:] == head


def case(b, name, extra, *new, opt=INH, **kw):
    """(보고, 새 줄들, 나머지 그대로인가, 산출, 콘솔, rc)"""
    d = Deck_with(CONTACT_ALL + SETS + extra)
    new = new or (on_q(),)
    r0 = go(b, name + "_r", d, *new, opt="", **kw)
    rc, out, rep, o = go(b, name, d, *new, opt=opt, **kw)
    add, same = fresh(o, r0[3] or [])
    return rep, add, same and r0[0] == 0, o, out, rc


def std_ok(add, o, value, sid=52, pid=10, icid=None):
    """새 절점 세트 + *INITIAL_VELOCITY 한 묶음 — 멤버는 N 의 절점 전부"""
    if not add or add[0] != "*SET_NODE_LIST" or toks(add[1]) != [str(sid)] or "*INITIAL_VELOCITY" not in add:
        return False
    k = add.index("*INITIAL_VELOCITY")
    members = [int(t) for l in add[2:k] for t in toks(l)]
    c1 = [str(sid)] + (["0", "0", "0", str(icid)] if icid else [])
    return members == nodes_in(o, pid) and len(members) == 27 and toks(add[k + 1]) == c1 and toks(add[k + 2]) == value and len(add) == k + 3


# ── A 기본값 · 칸 ────────────────────────────────────────────────────────────
def part_a(b):
    print("A 기본값은 지금 그대로 · 칸이 받는 값")
    extra = ["*INITIAL_VELOCITY", fields(22), V]
    d = Deck_with(CONTACT_ALL + SETS + extra)
    r = [go(b, "a%d" % k, d, near(x=1.25, like=2), opt=o) for k, o in enumerate(("", "new_part_velocity: report\n"))]
    check("A-1 안 적은 것과 report 가 같은 덱을 낸다 · 경고 한 줄 · 새 카드 없음", r[0][0] == 0 and r[1][0] == 0 and r[0][3] == r[1][3] and
          len(blocks(r[0][3], "*INITIAL_VELOCITY")) == 1 and all(len(warned(x[2], KIND)) == 1 for x in r), [x[1][-300:] for x in r])
    check("A-2 보고 policy 에 고른 값 · report 면 velocity 칸이 없다", [x[2].get("policy", {}).get("new_part_velocity") for x in r] == ["report"] * 2 and
          all(vel(x[2]) is None for x in r), [x[2].get("policy") for x in r])
    for k, bad in enumerate(("yes", "", "null", "Inherit")):
        rc, out, rep, o = go(b, "a3%d" % k, d, opt="new_part_velocity: %s\n" % bad)
        check("A-3 new_part_velocity: '%s' — rc 1 · 받는 값을 말한다 · 산출 없음" % bad, rc == 1 and "report · inherit" in out and o is None, out[-300:])
    rc, out, rep, o = go(b, "a4", d, opt="new_part_speed: inherit\n")
    check("A-4 모르는 키의 거절 글이 새 칸도 댄다", rc == 1 and "new_part_velocity" in out, out[-300:])


# ── B 표준 갈래(*INITIAL_VELOCITY …) ─────────────────────────────────────────
def part_b(b):
    print("B 표준 갈래 — 새 절점 세트와 새 *INITIAL_VELOCITY")
    want = ["0.0", "0.0", "-5000.0"]
    rep, add, same, o, out, rc = case(b, "b1", ["*INITIAL_VELOCITY", fields(22), V], near(x=1.25, like=2))
    check("B-1 이웃 Q 의 절점 세트 카드 — 새 세트(가장 큰 번호 위) · 새 카드 · 나머지 줄 그대로", rc == 0 and same and std_ok(add, o, want), (out[-300:], add))
    check("B-2 보고 — 걸었다 · 이웃 PID · 카드 · 세트 · 경고 없음 · 콘솔 한 줄", vel(rep) == {"inherited": True, "from": [2], "keyword": "*INITIAL_VELOCITY", "set": 52, "why": None} and
          not warned(rep, KIND) and rep["policy"]["new_part_velocity"] == "inherit" and re.search(r"새 파트 PID 10 .*PID 2 .*초기 속도", out), (vel(rep), rep.get("warnings"), out[-300:]))
    row = [r for r in T.contacts_of(rep)["review"] if r["what"] == "missing_in_card"]
    check("B-3 원래 카드에 새 파트가 없다는 줄은 새 카드를 걸었다고 잇는다", len(row) == 1 and "added[].velocity" in row[0]["why"], row)
    for tag, extra, val, icid in (
            ("B-4 뒤에 적은 카드가 이긴다", ["*INITIAL_VELOCITY", fields(22), fields("1.0"), "*INITIAL_VELOCITY", fields(22), V], want, None),
            ("B-5 한 블록의 두 묶음도 뒤가 이긴다", ["*INITIAL_VELOCITY", fields(22), fields("1.0"), fields(22), V], want, None),
            ("B-6 빼는 세트의 절점은 그 값(VXE)이다", ["*INITIAL_VELOCITY", fields(21, 22), fields("1.0"), V], want, None),
            ("B-7 회전 · 좌표계 칸도 옮긴다", ["*INITIAL_VELOCITY", fields(22, 0, 0, 0, 7), fields("1.0", 0, 0, "0.5", 0, "2.0")], ["1.0", "0", "0", "0.5", "0", "2.0"], 7),
            ("B-8 매개변수 값은 이름 그대로", ["*PARAMETER", "R       vz   -5000.0", "*INITIAL_VELOCITY", fields(22), fields(0, 0, "&vz")], ["0", "0", "&vz"], None),
            ("B-9 쉼표 꼴 카드", ["*INITIAL_VELOCITY", "22", "0.0,0.0,-5000.0"], want, None),
            ("B-10 스무 칸 꼴(+) 카드", ["*INITIAL_VELOCITY+", "%20d" % 22, "%20s%20s%20s" % ("0.0", "0.0", "-5000.0")], want, None),
            ("B-11 다른 파트만 담는 카드는 Q 의 것이 아니다", ["*INITIAL_VELOCITY", fields(22), V, "*INITIAL_VELOCITY", fields(23), fields("9.0")], want, None)):
        rep, add, same, o, out, rc = case(b, tag[:4].strip().lower().replace("-", ""), extra)
        check(tag, rc == 0 and same and std_ok(add, o, val, icid=icid) and vel(rep)["from"] == [2] and not warned(rep, KIND), (out[-300:], add, vel(rep)))
    long20 = "-5.0000000000E+03"
    rep, add, same, o, out, rc = case(b, "b12", ["*INITIAL_VELOCITY+", "%20d" % 22, "%20s%20s%20s" % ("0.0", "0.0", long20)])
    k = add.index("*INITIAL_VELOCITY+") if "*INITIAL_VELOCITY+" in add else 0
    check("B-12 열 칸을 넘는 글자는 스무 칸 꼴로 적는다", rc == 0 and same and k and toks(add[k + 1], 20) == ["52"] and toks(add[k + 2], 20) == ["0.0", "0.0", long20], (out[-300:], add))
    qn = T.Deck().of[2][0]
    node = ["*INITIAL_VELOCITY_NODE"] + [fields(n, "0.0", "0.0", "-5000.0") for n in qn]
    rep, add, same, o, out, rc = case(b, "b13", node + ["*INITIAL_VELOCITY", fields(22), fields("1.0")])
    check("B-13 _NODE 카드가 차례와 상관없이 이긴다 · 절점마다 적었어도 값이 하나면 물려준다", rc == 0 and same and std_ok(add, o, want), (out[-300:], add, vel(rep)))


    r = [go(b, "b14" + o[:1], Deck_with(CONTACT_ALL + SETS + ["*INITIAL_VELOCITY", fields(22), V], i10=True), on_q(), opt=o) for o in ("", INH)]
    add, same = fresh(r[1][3], r[0][3] or [])
    check("B-14 i10 덱", r[1][0] == 0 and same and std_ok(add, r[1][3], want), (r[1][1][-300:], add))


# ── C 고르지 않는다 ──────────────────────────────────────────────────────────
def none(rep, add, same, rc, *words):
    """더하지 않고 · 경고 한 줄 · 까닭에 그 낱말들"""
    w, v = warned(rep, KIND), vel(rep) or {}
    return (rc == 0 and same and add == [] and v.get("inherited") is False and v.get("keyword") is None and v.get("set") is None and len(w) == 1 and
            all(x in (v.get("why") or "") for x in words) and (v.get("why") or "?") in w[0]["detail"])


def part_c(b):
    print("C 이웃의 속도가 다르거나 모르면 고르지 않고 말한다")
    A, B = "*INITIAL_VELOCITY", "PID 1"
    both = near()   # B(1) · Q(2) 둘에 닿는다
    rep, add, same, o, out, rc = case(b, "c1", [A, fields(21), V, A, fields(22), fields("1.0")], both)
    check("C-1 두 이웃의 값이 다르다 — 둘 다 댄다", none(rep, add, same, rc, B, "PID 2", "다르") and vel(rep)["from"] == [1, 2], (out[-300:], add, vel(rep)))
    rep, add, same, o, out, rc = case(b, "c2", [A, fields(22), V], both)
    check("C-2 한 이웃만 속도가 있다 — 고르지 않는다", none(rep, add, same, rc, B, "PID 2"), (out[-300:], add, vel(rep)))
    rep, add, same, o, out, rc = case(b, "c3", [A, fields(21), V, A, fields(22), fields(0, "0.", "-5.0E+03")], both)
    check("C-3 글자가 달라도 값이 같으면 물려준다", rc == 0 and same and std_ok(add, o, ["0.0", "0.0", "-5000.0"]) and vel(rep)["from"] == [1, 2], (out[-300:], add, vel(rep)))
    qn = T.Deck().of[2][0]
    for tag, extra, words in (
            ("C-4 이웃의 절점 일부에만 건다", [A, fields(24), V, "*SET_NODE_LIST", fields(24), fields(*qn[:4])], ("PID 2", "절점마다")),
            ("C-5 상자가 붙은 카드", [A, fields(22, 0, 3), V], ("PID 2", "상자")),
            ("C-6 풀지 못하는 절점 세트", [A, fields(24), V, "*SET_NODE_GENERAL", fields(24), fields("PART", 2)], ("세트 24",)),
            ("C-7 세트 번호가 매개변수", [A, fields("&ns"), V], ("*INITIAL_VELOCITY",)),
            ("C-8 두 갈래를 섞은 덱", [A, fields(22), V, "*INITIAL_VELOCITY_GENERATION", fields(3, 2, 0, "1.0"), Z], ("*INITIAL_VELOCITY_GENERATION",)),
            ("C-9 읽지 못하는 값", [A, fields(22), fields(0, 0, "abc")], ("PID 2",)),
            ("C-10 모든 절점 가운데 상자 안의 것 — 새 파트가 드는지 모른다", [A, fields(0, 0, 3), V], ("상자",)),
            ("C-12 읽지 않는 꼴의 카드", [A + "_SET", fields(22), V], ("*INITIAL_VELOCITY_SET", "읽지 않는 꼴")),
            ("C-13 PHASE 가 매개변수", ["*INITIAL_VELOCITY_GENERATION", fields(2, 2, 0, "1.0"), fields(0, 0, 0, 0, 0, 0, "&ph")], ("PHASE",)),
            ("C-14 빼는 세트를 풀지 못한다", [A, fields(22, 24), V, fields("1.0"), "*SET_NODE_GENERAL", fields(24), fields("PART", 2)], ("PID 2", "세트 24")),
            ("C-16 두 갈래를 섞은 덱은 NSID 0 이 있어도 모른다", [A, fields(0), V, "*INITIAL_VELOCITY_GENERATION", fields(3, 2, 0, "1.0"), Z], ("섞은",))):
        rep, add, same, o, out, rc = case(b, tag[:4].strip().lower().replace("-", ""), extra)
        check(tag, none(rep, add, same, rc, *words), (out[-300:], add, vel(rep), warned(rep, KIND)))
    rep, add, same, o, out, rc = case(b, "c15", ["*INITIAL_VELOCITY_GENERATION", fields(1, 2, 0, "1.0"), Z, fields(2, 2, 0, "1.0"), fields(0, 0, 0, 0, 0, 0, 1)], both)
    check("C-15 두 이웃의 값은 같고 거는 때(PHASE)가 다르다", none(rep, add, same, rc, B, "PID 2", "다르"), (out[-300:], add, vel(rep)))
    rep, add, same, o, out, rc = case(b, "c11", [A, fields(22), V], far())
    check("C-11 맞닿은 이웃이 없다", none(rep, add, same, rc, "맞닿은") and vel(rep)["from"] == [], (out[-300:], add, vel(rep)))


# ── D 걸 것이 없다 ───────────────────────────────────────────────────────────
def quiet(rep, add, same, rc, word):
    v = vel(rep) or {}
    return rc == 0 and same and add == [] and v.get("inherited") is False and word in (v.get("why") or "") and not warned(rep, KIND)


def part_d(b):
    print("D 이미 걸렸거나 걸 속도가 없다 — 카드도 경고도 없다")
    A = "*INITIAL_VELOCITY"
    for tag, extra, word in (("D-1 NSID 0 은 새 파트도 담는다", [A, fields(0), V], "이미"),
                             ("D-2 범위 세트가 새 절점까지 담는다", ["*SET_NODE_LIST_GENERATE", fields(25), fields(1, 99999), A, fields(25), V], "이미"),
                             ("D-3 _GENERATION ID 0", ["*INITIAL_VELOCITY_GENERATION", fields(0, 0, 0, "1.0"), Z], "이미"),
                             ("D-8 범위 파트 세트가 새 파트 번호까지 담는다", ["*SET_PART_LIST_GENERATE", fields(54), fields(1, 99), "*INITIAL_VELOCITY_GENERATION", fields(54, 1, 0, "1.0"), Z], "이미"),
                             ("D-9 _NODE 카드가 새 파트의 절점을 적었다", [A + "_NODE", fields(1001, "1.0")], "이미"),
                             ("D-4 초기 속도 카드가 없는 덱", [], "덱에 초기 속도 카드가 없다"),
                             ("D-5 이웃이 멈춰 있다(다른 파트만 움직인다)", [A, fields(23), V], "없다"),
                             ("D-6 이웃에 0 을 적었다", [A, fields(22), fields("0.0", 0, "0")], "없다")):
        rep, add, same, o, out, rc = case(b, tag[:3].lower().replace("-", ""), extra)
        check(tag, quiet(rep, add, same, rc, word), (out[-300:], add, vel(rep), warned(rep, KIND)))
    rep, add, same, o, out, rc = case(b, "d7", [A, fields(23), V], on_q(like=3))
    w = warned(rep, KIND)
    check("D-7 닮은 옛 파트는 움직이고 맞닿은 이웃은 멈췄다 — 걸지 않고 경고에 둘 다 적는다", rc == 0 and same and add == [] and len(w) == 1 and
          "닮은 옛 파트 PID 3" in w[0]["detail"] and vel(rep)["why"] in w[0]["detail"], (add, vel(rep), w))


# ── E _GENERATION 갈래 ───────────────────────────────────────────────────────
def part_e(b):
    print("E _GENERATION 갈래 — 새 파트 번호로 같은 갈래의 카드")
    G = "*INITIAL_VELOCITY_GENERATION"
    axis = fields("1.5", "0.5", "0.5", 0, 0, "1.0")
    for tag, extra, want in (
            ("E-1 파트 번호(STYP 2)", [G, fields(2, 2, 0, 0, 0, "-5000.0"), Z], [[["10", "2", "0", "0", "0", "-5000.0"], []]]),
            ("E-2 파트 세트(STYP 1)", [G, fields(51, 1, 0, 0, 0, "-5000.0"), Z], [[["10", "2", "0", "0", "0", "-5000.0"], []]]),
            ("E-3 절점 세트(STYP 3)", [G, fields(22, 3, 0, 0, 0, "-5000.0"), Z], [[["10", "2", "0", "0", "0", "-5000.0"], []]]),
            ("E-4 회전축 · 각속도 · 좌표계", [G, fields(2, 2, "3.0", "1.0", 0, 0, 0, 7), axis], [[["10", "2", "3.0", "1.0", "0", "0", "0", "7"], ["1.5", "0.5", "0.5", "0", "0", "1.0"]]]),
            ("E-5 각속도 0 이면 축은 뜻이 없다", [G, fields(2, 2, 0, "1.0"), axis], [[["10", "2", "0", "1.0"], []]]),
            ("E-6 뒤의 카드가 덮는다", [G, fields(51, 1, 0, "1.0"), Z, G, fields(2, 2, 0, "2.0"), Z], [[["10", "2", "0", "2.0"], []]]),
            ("E-7 PHASE 0 · 1 두 장이면 두 장", [G, fields(2, 2, 0, "1.0"), Z, fields(2, 2, 0, "1.0"), fields(0, 0, 0, 0, 0, 0, 1)],
             [[["10", "2", "0", "1.0"], []], [["10", "2", "0", "1.0"], ["0", "0", "0", "0", "0", "0", "1"]]]),
            ("E-8 시작 시간 카드가 있어도", [G + "_START_TIME", fields("0.001"), G, fields(2, 2, 0, "1.0"), fields(0, 0, 0, 0, 0, 0, 1)],
             [[["10", "2", "0", "1.0"], ["0", "0", "0", "0", "0", "0", "1"]]])):
        rep, add, same, o, out, rc = case(b, tag[:3].lower().replace("-", ""), extra)
        got = [[toks(x[k]), toks(x[k + 1])] for x in blocks(add + ["*END"], G) for k in range(1, len(x) - 1, 2)]
        num = lambda c: [[[t if not re.match(r"^-?0?\.?0+$", t) else "0" for t in l] for l in g] for g in c]
        check(tag + " — 절점 세트는 짓지 않는다", rc == 0 and same and num(got) == num(want) and "*SET_NODE_LIST" not in add and
              vel(rep) == {"inherited": True, "from": [2], "keyword": G, "set": None, "why": None} and not warned(rep, KIND), (out[-300:], add, vel(rep)))


# ── F 강체의 속도 ────────────────────────────────────────────────────────────
def inertia(pid, *v):
    return ["*PART_INERTIA", "part %d" % pid, fields(pid, 1, 1), fields("0.0", "0.0", "0.0", "1.0"), fields("1.0", 0, 0, "1.0", 0, "1.0"), fields(*v)]


def part_f(b):
    print("F 강체 이웃 — _RIGID_BODY · *PART_INERTIA")
    A = "*INITIAL_VELOCITY"
    want = ["0.0", "0.0", "-5000.0"]
    rb = ["*INITIAL_VELOCITY_RIGID_BODY", fields(2, "0.0", "0.0", "-5000.0")]
    rep, add, same, o, out, rc = case(b, "f1", rb + [A, fields(22), fields("1.0")])
    check("F-1 _RIGID_BODY 가 다른 카드를 이긴다", rc == 0 and same and std_ok(add, o, want), (out[-300:], add, vel(rep)))
    rep, add, same, o, out, rc = case(b, "f2", ["*INITIAL_VELOCITY_RIGID_BODY", fields(2, 0, 0, "1.0", 0, 0, "3.0")])
    check("F-2 강체의 회전 속도는 옮기지 않는다", none(rep, add, same, rc, "PID 2", "회전"), (out[-300:], add, vel(rep)))
    on_r = near(x=9.25, like=3)

    class Inert(T.Deck):   # R(3)의 *PART 를 *PART_INERTIA 로 갈음한 덱
        def lines(self):
            L, plain = super().lines(), ["*PART"] + T.part_lines(3)
            k = next(i for i in range(len(L)) if L[i:i + 3] == plain)
            return L[:k] + self.inert + L[k + 3:]

    for tag, v, extra, ok in (
            ("F-3 *PART_INERTIA 의 속도가 절점의 것을 이긴다", want, [A, fields(23), fields("1.0")], want),
            ("F-4 IRIGID -2 면 절점의 것이 이긴다", ["1.0"], [A, fields(23, 0, 0, -2), V], want),
            ("F-5 IRIGID 파트 세트가 그 파트를 담으면 절점의 것", ["1.0"], ["*SET_PART_LIST", fields(53), fields(3), A, fields(23, 0, 0, 53), V], want),
            ("F-6 IRIGID 파트 세트에 그 파트가 없으면 *PART_INERTIA", want, [A, fields(23, 0, 0, 51), fields("1.0")], want),
            ("F-7 *PART_INERTIA 가 0 이면 멈춘 이웃이다", ["0.0"], [A, fields(23), V], None),
            ("F-14 초기 속도가 *PART_INERTIA 에만 있다(첫 칸만 0 이 아니다)", ["1.0", "0.0", "0.0"], [], ["1.0"]),
            ("F-9 IRIGID -1 이면 절점의 것이 이긴다", ["1.0"], [A, fields(23, 0, 0, -1), V], want),
            ("F-8 덮는 카드와 아닌 카드가 함께 걸리면 모른다", ["1.0"], [A, fields(23), V, A, fields(23, 0, 0, -2), fields("2.0")], "PID 3")):
        d = Inert()
        d.extra, d.inert = CONTACT_ALL + SETS + extra, inertia(3, *v)
        name = tag[:4].strip().lower().replace("-", "")
        r0 = go(b, name + "r", d, on_r, opt="")
        rc, out, rep, o = go(b, name, d, on_r, opt=INH)
        add, same = fresh(o, r0[3] or [])
        sid = 54 if "53" in "".join(extra) else 52
        good = (std_ok(add, o, ok, sid=sid) if isinstance(ok, list) else none(rep, add, same, rc, ok) if ok else add == [] and "없다" in (vel(rep) or {}).get("why", ""))
        check(tag, rc == 0 and same and good, (out[-300:], add, vel(rep), warned(rep, KIND)))


    G = "*INITIAL_VELOCITY_GENERATION"
    row = lambda k: [G, fields(3, 2, 0, "2.0"), fields(0, 0, 0, 0, 0, 0, 0, k)]
    for tag, extra, head, ok in (("F-10 _GENERATION 의 IRIGID 1 — 카드의 것이 이긴다", row(1), None, "2.0"), ("F-11 _GENERATION 의 IRIGID 0 — *PART_INERTIA 의 것", row(0), None, "1.0"),
                                 ("F-12 _GENERATION 의 다른 IRIGID 는 모른다", row(2), None, None),
                                 ("F-13 *PART_INERTIA 의 다른 꼴은 읽지 않는다", [A, fields(23), V], "*PART_INERTIA_CONTACT", None)):
        d = Inert()
        d.extra, d.inert = CONTACT_ALL + SETS + extra, inertia(3, "1.0")
        if head:
            d.inert = [head] + d.inert[1:] + [fields("0.2")]
        name = tag[:4].strip().lower().replace("-", "")
        r0 = go(b, name + "r", d, on_r, opt="")
        rc, out, rep, o = go(b, name, d, on_r, opt=INH)
        add, same = fresh(o, r0[3] or [])
        good = (add and add[0] == G and toks(add[1])[:4] == ["10", "2", "0", ok] and len(add) == 3 and vel(rep)["inherited"] is True) if ok else none(rep, add, same, rc, "PID 3")
        check(tag, rc == 0 and same and good, (out[-300:], add, vel(rep), warned(rep, KIND)))


# ── G 인클루드 · 다른 칸과 함께 ──────────────────────────────────────────────
def part_g(b):
    print("G 인클루드 · new_part_contacts 와 함께 · 새 파트 둘 · 거절 · 다시 적용")
    A = "*INITIAL_VELOCITY"
    q = ["*SET_NODE_LIST_GENERATE", fields(26), fields(T.Deck().of[2][0][0], T.Deck().of[2][0][-1])]
    b_too = ["*SET_NODE_LIST_GENERATE", fields(27), fields(1, T.Deck().of[2][0][-1])]   # 1 · 2 의 절점(include_case 의 새 파트는 둘에 닿는다)
    rc, out, rep, o, d, same = include_case(b, "g1", [], b_too + [A, fields(27), V], opt=INH)
    r0 = include_case(b, "g1r", [], b_too + [A, fields(27), V], opt="")
    add, rest = fresh(o, r0[3] or [])
    check("G-1 인클루드 안의 카드 — 새 카드는 주 덱에 · 인클루드는 그대로", rc == 0 and same and rest and std_ok(add, o, ["0.0", "0.0", "-5000.0"], sid=28), (out[-300:], add, vel(rep)))
    rc, out, rep, o, d, same = include_case(b, "g2", [], ["*PARAMETER_LOCAL", "R       vz   -5000.0"] + b_too + [A, fields(27), fields(0, 0, "&vz")], opt=INH)
    r0 = include_case(b, "g2r", [], ["*PARAMETER_LOCAL", "R       vz   -5000.0"] + b_too + [A, fields(27), fields(0, 0, "&vz")], opt="")
    add, rest = fresh(o, r0[3] or [])
    check("G-2 인클루드의 지역 매개변수를 쓰는 값은 주 덱으로 옮기지 않는다", none(rep, add, rest and same, rc, "매개변수"), (out[-300:], add, vel(rep)))
    axis = ["*PARAMETER_LOCAL", "R       xc       0.5"] + ["*INITIAL_VELOCITY_GENERATION", fields(1, 2, "3.0"), fields("&xc", 0, 0, 0, 0, "1.0"), fields(2, 2, "3.0"), fields("&xc", 0, 0, 0, 0, "1.0")]
    r = [include_case(b, "g10" + k, [], axis, opt=o) for k, o in (("", INH), ("r", ""))]
    add, rest = fresh(r[0][3], r[1][3] or [])
    check("G-10 회전축이 인클루드의 지역 매개변수여도 옮기지 않는다", none(r[0][2], add, rest and r[0][5], r[0][0], "회전축", "*PARAMETER_LOCAL"), (r[0][1][-300:], add, vel(r[0][2])))

    pair = contact("AUTOMATIC_SURFACE_TO_SURFACE", 51, 3, 2, 3, cid=5) + ["*DAMPING_PART_MASS_SET", fields(51, 0)]
    d = Deck_with(sets_of() + pair + [A, fields(21), V, A, fields(22), V])
    rc, out, rep, o = go(b, "g3", d, near(), opt="new_part_contacts: inherit\n" + INH)
    sids = sorted(toks(x[1])[0] for x in blocks(o, "*SET_"))
    check("G-3 접촉과 속도를 함께 — 새 세트 번호가 겹치지 않는다", rc == 0 and sids == ["21", "22", "23", "51", "52", "53"] and len(blocks(o, "*CONTACT_")) == 1 and
          len(T.contacts_of(rep)["inherited"]) == 1 and vel(rep)["inherited"] is True and vel(rep)["set"] in (52, 53) and len(blocks(o, A)) == 3, (out[-300:], sids, vel(rep)))
    rc, out, rep, o = go(b, "g4", d, near(), opt=INH)
    check("G-4 속도만 물려받는다 — 접촉은 report 그대로", rc == 0 and T.contacts_of(rep)["inherited"] == [] and len(T.contacts_of(rep)["inheritable"]) == 1 and
          len(blocks(o, "*SET_PART")) == 1 and vel(rep)["inherited"] is True, (out[-300:], vel(rep)))
    rep, add, same, o, out, rc = case(b, "g5", [A, fields(22), V], on_q(), on_q(base=2000, pid=11, y=2.5))
    # 11 은 어디에도 닿지 않는다 — 10 만 물려받는다
    check("G-5 새 파트 둘 — 하나는 걸고 닿지 않은 하나는 말한다", rc == 0 and same and std_ok(add, o, ["0.0", "0.0", "-5000.0"]) and vel(rep, 0)["inherited"] is True and
          vel(rep, 1)["inherited"] is False and [w["pid"] for w in warned(rep, KIND)] == [11], (out[-300:], add, vel(rep, 1)))
    rep, add, same, o, out, rc = case(b, "g6", [A, fields(22), V], on_q(), near(pid=11, x=1.25, y=-1.0, base=2000))
    add = add + ["*END"]
    got = blocks(add, A)
    check("G-6 새 파트 둘이 같은 이웃에 닿는다 — 저마다 세트와 카드", rc == 0 and same and [toks(x[1]) for x in got] == [["52"], ["53"]] and
          sorted(int(t) for x in blocks(add, "*SET_NODE")[1:] for l in x[2:] for t in toks(l)) == nodes_in(o, 11), (out[-300:], add))
    d = Deck_with(CONTACT_ALL + SETS + [A, fields(22), V])
    rc, out, rep, o = go(b, "g7", d, on_q(), opt=INH, rows={3: {"action": "delete"}, 2: {"action": "replace"}})
    check("G-7 거절되는 계획 — 덱을 쓰지 않고 velocity 도 싣지 않는다", rc == 1 and o is None and vel(rep) is None and rep["policy"]["new_part_velocity"] == "inherit", (rc, out[-300:], vel(rep)))
    # 다시 적용 — 산출 덱에 또 새 파트를 넣는다(N 의 위에 닿는다). 먼저 건 카드는 그대로고 새 파트의 것만 는다
    r1 = go(b, "g8", d, on_q(), opt=INH)

    class Again:
        pids = [1, 2, 3, 10]

        @staticmethod
        def text():
            return "\n".join(r1[3])

    base = max(nodes_in(r1[3], 10)) + 1000
    r2 = go(b, "g8b", Again, on_q(base=base, pid=11, y=2.0), opt=INH)
    v = blocks(r2[3], A)
    check("G-8 산출 덱에 다시 — 먼저 건 카드는 한 번씩 · 새 파트의 것만 는다(이웃은 앞서 넣은 파트)", r1[0] == 0 and r2[0] == 0 and [toks(x[1])[0] for x in v] == ["22", "52", "53"] and
          all(toks(x[2]) == ["0.0", "0.0", "-5000.0"] for x in v) and vel(r2[2])["from"] == [10], (r2[1][-400:], v, vel(r2[2])))
    r3 = go(b, "g9", Again, on_q(), opt=INH)
    check("G-9 같은 새 파트를 다시 넣으면 거절된다 — 카드가 겹치지 않는다", r3[0] == 1 and r3[3] is None and "added_pid_exists" in str(r3[2].get("problems")), (r3[1][-300:],))


def main():
    global SETS
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    b = os.path.abspath(sys.argv[1])
    SETS = sets_of()
    T.TMP = tempfile.mkdtemp(prefix="npv_")
    try:
        for f in (part_a, part_b, part_c, part_d, part_e, part_f, part_g):
            try:
                f(b)
            except Exception as e:   # 한 묶음이 터져도 나머지를 본다
                check("%s 가 예외 없이 돈다" % f.__name__, False, repr(e))
    finally:
        shutil.rmtree(T.TMP, ignore_errors=True)
    print("\n%d OK · %d FAIL" % (len(T.OKS), len(T.FAILS)))
    for f in T.FAILS:
        print("FAIL", f)
    if not T.FAILS:
        print("ALL PASS")
    return 1 if T.FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
