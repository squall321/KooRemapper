#!/usr/bin/env python3
# extract-parts · info 회귀 — 재질 · 스프링 · 셸 · 보 · 섹션 카드가 가리키는 좌표계 · 스프링 방향 정의를 같이 싣고, 없는 정의를 가리키면 말한다
#
# 예전엔 *DEFINE_COORDINATE_* · *DEFINE_SD_ORIENTATION 을 버려 산출이 없는 정의를 가리키는데 「미정의 참조 0」 이라 했다(2026-12-28).
#   ① 실은 카드가 가리키는 정의만 · 그 정의가 적힌 좌표계와 절점까지(폭 넷 · 제목 꼴 · 번호 다시 매기기)
#   ② 정의의 절점이 덱에 없거나 정의 자체가 없으면 말한다
#   ③ 가리키는 칸의 자리 — 셸 MCID · 보 CID · 파트 관성 · 섹션 · 강체 재질
#   ④ info 는 정의가 없는 좌표계를 의심으로 말하고 rc 는 그대로다
#   ⑤ *PART_INERTIA 의 NODEID(질량 중심을 잡는 절점) — info 가 없는 절점을 말하고, 뽑은 덱에는 그 절점이 같이 온다
import json
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import FMTS, Case, Deck, Grid, deck  # noqa: E402

ORTHO = ("c", 1, "1.6e-9", "1.0e5", "1.0e4", "1.0e4", "0.02", "0.02", "0.3")


def model(fmt="표준", cid="-7.0", nodes=(901, 902, 903), titled=False, defs=True, vid=3):
    """파트 1(솔리드 · 재질의 AOPT 가 좌표계 7) · 2(스프링 · VID 3) · 3(솔리드). 좌표계 7 은 좌표계 8 에 적혀 있고 8 은 떠 있는 세 절점으로 잡는다"""
    g = Grid()
    h, h3 = g.hexa(0, 0, 0), g.hexa(3, 0, 0)
    pts = g.pts + [(901, (9.0, 0.0, 0.0)), (902, (10.0, 0.0, 0.0)), (903, (9.0, 1.0, 0.0)), (904, (9.0, 0.0, 1.0))]
    t = ["제목"] if titled else []
    T = "_TITLE" if titled else ""
    D = ["*DEFINE_COORDINATE_SYSTEM" + T] + t + [("c", 7, 0, 0, 0, 1, 0, 0, 8), ("c", 0, 1, 0)] + t + [("c", 77, 0, 0, 0, 1, 0, 0), ("c", 0, 1, 0)] + \
        ["*DEFINE_COORDINATE_NODES" + T] + t + [("c", 8) + tuple(nodes) + (1,)] + \
        ["*DEFINE_SD_ORIENTATION" + T] + t + [("c", 3, 2, 0, 0, 0, h[0], 904)] + t + [("c", 33, 0, 1, 0, 0)] + ["*DEFINE_VECTOR", ("c", 5, 0, 0, 0, 1, 0, 0)]
    cards = ["*PART", "a", ("c", 1, 1, 1), "*PART", "s", ("c", 2, 2, 2), "*PART", "b", ("c", 3, 1, 3), "*SECTION_SOLID", ("c", 1, 1),
             "*SECTION_DISCRETE", ("c", 2, 0), ("c", 0), "*MAT_ORTHOTROPIC_ELASTIC", ORTHO, ("c", "5.0e3", "5.0e3", "3.0e3", cid), ("c", 0, 0, 0, 1, 0, 0), ("c", 0, 0, 0, 0, 1, 0),
             "*MAT_SPRING_ELASTIC", ("c", 2, "100.0"), "*MAT_ELASTIC", ("c", 3, "7.8e-9", "2.1e5", "0.3")] + (D if defs else []) + \
            ["*DEFINE_FUNCTION", ("c", 4), "f(t)=t", "*ELEMENT_DISCRETE", ("e", 50, 2, h[0], h[6], vid), "*ELEMENT_SOLID", ("e", 1, 1) + tuple(h), ("e", 2, 3) + tuple(h3)]
    return deck(cards, pts, fmt)


def ids(text, kw):
    """그 키워드(제목 꼴 포함) 블록의 데이터 줄 — 칸으로"""
    out, on, long_ = [], False, "LONG=Y" in text
    for l in text.splitlines():
        if l.startswith("*"):
            on = l.split()[0].replace("_TITLE", "") == kw
        elif on and not l.startswith("$") and l != "제목":
            w = 20 if long_ else 10
            out.append([int(float(v or 0)) for v in (l.split(",") if "," in l else [l[i:i + w].strip() for i in range(0, len(l), w)])])
    return out


def main():
    c = Case(sys.argv[1], "xpaxes")

    def run(text, parts="1, 2", extra=""):
        for f in ("o.k", "r.json"):
            if os.path.exists(c.path(f)):
                os.remove(c.path(f))
        c.put("m.k", text)
        c.put("c.yaml", "model: m.k\noutput: o.k\nreport: r.json\nparts: [%s]\n%s" % (parts, extra))
        rc, log = c.run("extract-parts", "c.yaml")
        t = open(c.path("o.k"), encoding="utf-8").read() if os.path.exists(c.path("o.k")) else ""
        return rc, log, t, json.load(open(c.path("r.json"), encoding="utf-8")) if os.path.exists(c.path("r.json")) else {}

    print("① 가리키는 정의만 싣는다")
    for fmt in FMTS:
        for titled in (False, True):
            rc, log, t, r = run(model(fmt, titled=titled))
            name = fmt + (" · 제목" if titled else "")
            c.check(name + " — 좌표계 7 과 그것이 적힌 8 · 스프링 방향 3 을 싣고 77 · 33 · 벡터 5 는 싣지 않는다",
                    rc == 0 and [x[0] for x in ids(t, "*DEFINE_COORDINATE_SYSTEM")] == [7, 0] and [x[:4] for x in ids(t, "*DEFINE_COORDINATE_NODES")] == [[8, 901, 902, 903]]
                    and [x[0] for x in ids(t, "*DEFINE_SD_ORIENTATION")] == [3] and "*DEFINE_VECTOR" not in t, log + t)
            c.check(name + " — 정의의 절점도 산출에 있고 요소에 붙어 있지 않다고 말한다", rc == 0 and {901, 902, 903, 904} <= set(Deck(c.path("o.k")).nodes)
                    and "좌표계 8 의 절점 901" in log and "스프링 방향 3 의 절점 904" in log and "돌지 않는다" in log, log)
            c.check(name + " — 버린 정의의 줄을 센다", r.get("dropped_keywords", {}).get("*DEFINE_VECTOR") == 2
                    and any(k.startswith("*DEFINE_SD_ORIENTATION") for k in r["dropped_keywords"]) and r.get("axes", {}).get("carried") == ["좌표계 7", "좌표계 8", "스프링 방향 3"], str(r.get("dropped_keywords")))
    rc, log, t, r = run(model())
    c.check("되읽기가 좌표계도 본다고 말한다", rc == 0 and "좌표계 전수" in log, log)
    c.check("산출이 가리키는 정의가 다 있다 — info 에 의심이 없다", "의심" not in c.run("info", "o.k", "--strict")[1])
    c.check("함수(*DEFINE_FUNCTION)는 곡선처럼 싣는다", "f(t)=t" in t, t)
    rc, log, t, r = run(model(), "3")
    c.check("가리키는 카드가 없으면 정의도 그 절점도 싣지 않는다", rc == 0 and "*DEFINE_COORDINATE" not in t and "*DEFINE_SD" not in t and len(Deck(c.path("o.k")).nodes) == 8, log + t)
    rc, log, t, r = run(model(), "1, 3", "include:\n  materials: false\nverify: false\n")
    c.check("재질을 싣지 않으면 재질이 가리키는 좌표계도 싣지 않는다", rc == 0 and "*MAT" not in t and "*DEFINE_COORDINATE" not in t, log + t)
    rc, log, t, r = run(model(), extra="renumber: true\n")
    D = Deck(c.path("o.k")) if rc == 0 else None
    where = {n: p for n, p in D.nodes.items()} if D else {}
    got = [where.get(n) for x in ids(t, "*DEFINE_COORDINATE_NODES") for n in x[1:4]] + [where.get(n) for x in ids(t, "*DEFINE_SD_ORIENTATION") for n in x[5:7]]
    c.check("번호를 다시 매겨도 정의의 절점은 같은 자리다", got == [(9, 0, 0), (10, 0, 0), (9, 1, 0), (0, 0, 0), (9, 0, 1)] and max(where) == len(where), "%s\n%s" % (got, log))
    lines = model().splitlines()
    k = lines.index("*DEFINE_COORDINATE_NODES")
    rc, log, t, r = run("\n".join(lines[:k + 1] + ["8,901,902,903,1"] + lines[k + 2:]) + "\n", extra="renumber: true\n")
    c.check("쉼표로 적은 정의는 번호를 제자리에 바꿔 쓸 수 없어 거절한다", rc == 1 and "콤마" in log and not t, log)

    print("② 없는 것을 가리킨다")
    rc, log, t, r = run(model(nodes=(901, 902, 999)))
    c.check("정의의 절점이 덱에 없으면 말하고 싣는다", rc == 0 and "좌표계 8 의 절점 999" in log and "입력 덱에 그 절점이 없다" in log and [8, 901, 902, 999, 1] in ids(t, "*DEFINE_COORDINATE_NODES"), log)
    rc, log, t, r = run(model(nodes=(901, 902, 999)), extra="renumber: true\n")
    c.check("그 덱의 번호를 다시 매기지는 않는다 — 다른 절점을 가리키게 된다", rc == 1 and "999" in log and not t, log)
    for fmt in FMTS:
        rc, log, t, r = run(model(fmt, defs=False))
        c.check(fmt + " — 정의가 입력에도 없으면 rc 0 이고 말한다", rc == 0 and "좌표계 7 의 정의가 입력 덱에 없다" in log and "스프링 방향 3 의 정의가 입력 덱에 없다" in log
                and "좌표계 전수" not in log and r.get("axes", {}).get("undefined") == ["좌표계 7", "스프링 방향 3"], log)
    rc, log, t, r = run(model(defs=False, cid="2.0", vid=0))
    c.check("가리키지 않으면(AOPT 2 · VID 0) 말이 없다", rc == 0 and "정의가 입력 덱에 없다" not in log and "좌표계 전수" in log, log)

    print("③ 가리키는 칸의 자리")
    COORD = ["*DEFINE_COORDINATE_SYSTEM"] + [x for i in (11, 12) for x in (("c", i, 0, 0, 0, 1, 0, 0), ("c", 0, 1, 0))]
    RIGID, STEEL = ("c", 1, "7.8e-9", "2.1e5", "0.3"), ["*MAT_ELASTIC", ("c", 1, "7.8e-9", "2.1e5", "0.3")]
    g = Grid()
    q, h = g.quad(0, 0, 0), g.hexa(3, 0, 0)
    P = ["*PART", "a", ("c", 1, 1, 1)]
    SH, SO = ["*SECTION_SHELL", ("c", 1, 2), ("c", "1.0", "1.0", "1.0", "1.0")], ["*SECTION_SOLID", ("c", 1, 1)]
    BE, HX = ["*ELEMENT_BEAM", ("e", 1, 1, q[0], q[1], q[2])], ["*ELEMENT_SOLID", ("e", 1, 1) + tuple(h)]
    wide = lambda *v: "".join("%16s" % x for x in v)  # noqa: E731  — 실수 칸 폭(표준 덱)
    cases = {
        "셸 _MCID": P + SH + STEEL + ["*ELEMENT_SHELL_MCID", ("e", 1, 1) + tuple(q), wide("1.0", "1.0", "1.0", "1.0", 11)],
        "보 _SCALAR": P + ["*SECTION_BEAM", ("c", 1, 6), ("c", "1.0", "1.0")] + STEEL + ["*ELEMENT_BEAM_SCALAR", ("e", 1, 1, q[0], q[1], q[2]), wide("1.0", "1.0", 11, 0, 0)],
        "*PART_INERTIA(IRCS 1)": P + ["*PART_INERTIA", "i", ("c", 2, 1, 1), ("c", 0, 0, 0, "1.0", 1), ("c", 1, 0, 0, 1, 0, 1), ("c", 0, 0, 0), ("c", 0, 0, 0, 0, 0, 0, 11)] + SO + ["*MAT_RIGID", RIGID, ("c", 0), ("c", 0)] + HX,
        "*SECTION_BEAM(ELFORM 6)": P + ["*SECTION_BEAM", ("c", 1, 6), ("c", "1.0", "1.0", 11)] + STEEL + BE,
        "*MAT_RIGID(CMO -1)": P + SO + ["*MAT_RIGID", RIGID, ("c", "-1.0", 11, 7), ("c", 0)] + HX,
        "*MAT_RIGID(LCO)": P + SO + ["*MAT_RIGID", RIGID, ("c", 0), ("c", 11)] + HX,
    }
    for name, cards in cases.items():
        rc, log, t, r = run(deck(cards + COORD, g), "1")
        c.check("%s — 좌표계 11 만 싣는다" % name, rc == 0 and [x[0] for x in ids(t, "*DEFINE_COORDINATE_SYSTEM")] == [11, 0], log + t)
    plain = {"*SECTION_BEAM(ELFORM 1)": P + ["*SECTION_BEAM", ("c", 1, 1), ("c", "1.0", "1.0", 11)] + STEEL + BE,
             "*MAT_RIGID(CMO 1)": P + SO + ["*MAT_RIGID", RIGID, ("c", "1.0", 11, 7), ("c", 0)] + HX,
             "*MAT_RIGID(A1 ~ V3)": P + SO + ["*MAT_RIGID", RIGID, ("c", 0), ("c", 11, 0, 0, 0, 1, 0)] + HX}
    for name, cards in plain.items():
        rc, log, t, r = run(deck(cards + COORD, g), "1")
        c.check("%s — 그 칸은 좌표계가 아니다" % name, rc == 0 and "*DEFINE_COORDINATE" not in t, log + t)

    print("④ info")

    def info(cards, pts=g):
        c.put("i.k", deck(cards, pts))
        return c.run("info", "i.k", "--strict")
    base = P + SO + STEEL + HX
    refer = {"좌표계 11": ["*BOUNDARY_SPC_NODE", ("c", h[0], 11, 1)], "벡터 11": ["*BOUNDARY_PRESCRIBED_MOTION_NODE", ("c", h[0], 4, 2, 1, "1.0", 11), "*DEFINE_CURVE", ("c", 1), "%20s%20s" % (0, 0), "%20s%20s" % (1, 1)]}
    for name, cards in refer.items():
        rc, log = info(base + cards)
        c.check("%s 이 없으면 의심으로 말하고 rc 0" % name, rc == 0 and "의심 line" in log and name + " 의 *DEFINE 을 덱에서 못 찾았습니다" in log, log)
        rc, log = info(base + cards + COORD + ["*DEFINE_VECTOR", ("c", 11, 0, 0, 0, 1, 0, 0)])
        c.check("%s 이 있으면 말이 없다" % name, rc == 0 and "의심" not in log, log)
    # 초기 속도 넷의 ICID — *INITIAL_VELOCITY_NODE 의 여덟째 칸만 안 보았다(2026-12-28)
    velocity = {"*INITIAL_VELOCITY": [("c", 0, 0, 0, 0, "%s"), ("c", 1, 0, 0)], "*INITIAL_VELOCITY_NODE": [("c", h[0], "11.0", 11, 11, 11, 11, 11, "%s")],
                "*INITIAL_VELOCITY_GENERATION": [("c", 1, 2, 11, 11, 11, 11, 0, "%s"), ("c", 11, 11, 11, 11, 11, 11)],
                "*INITIAL_VELOCITY_RIGID_BODY": [("c", 1, 11, 11, 11, 11, 11, 11, "%s")]}
    for kw, cards in velocity.items():
        for icid in (11, 0):
            rc, log = info(base + [kw] + [tuple(icid if x == "%s" else x for x in l) for l in cards])
            c.check("%s 의 ICID %d — %s" % (kw, icid, "없는 좌표계면 의심으로 말한다" if icid else "쓰지 않으면 속도 칸이 11 이어도 말이 없다"),
                    rc == 0 and (kw + ": 가리키는 좌표계 11 의" in log if icid else "의심" not in log), log)
    rc, log = info(base + ["*BOUNDARY_PRESCRIBED_MOTION_NODE", ("c", h[0], 3, 2, 1, "1.0", 11), "*DEFINE_CURVE", ("c", 1), "%20s%20s" % (0, 0), "%20s%20s" % (1, 1)])
    c.check("DOF 3 의 VID 칸은 쓰이지 않는다 — 말이 없다", rc == 0 and "의심" not in log, log)
    for head, want in ((["*PARAMETER", "I p,11"], False), ([], False)):
        rc, log = info(head + base + refer["좌표계 11"] + ["*DEFINE_COORDINATE_SYSTEM", ("c", "&p", 0, 0, 0, 1, 0, 0), ("c", 0, 1, 0)])
        c.check("정의의 번호가 &p — %s" % ("값으로 본다" if head else "값을 모르면 단정하지 않는다"), rc == 0 and ("의심" in log) == want, log)
    rc, log = info(["*PARAMETER", "I p,12"] + base + refer["좌표계 11"] + ["*DEFINE_COORDINATE_SYSTEM", ("c", "&p", 0, 0, 0, 1, 0, 0), ("c", 0, 1, 0)])
    c.check("정의의 번호가 &p 이고 값이 다르면 말한다", rc == 0 and "좌표계 11 의 *DEFINE" in log, log)
    print("⑤ *PART_INERTIA 의 NODEID")

    def inertia(node, ircs=0, both=False, extra=(), par=()):
        """파트 1 의 *PART_INERTIA(both 면 *PART 도 — extract-parts 는 *PART 에 적힌 파트만 고른다)와 파트 2. 관성 줄의 칸은 모두 절점에 없는 번호다"""
        card = ["*PART_INERTIA", "제목", ("c", 1, 1, 1), ("c", 777, 777, 777, "1.0", ircs, node), ("c", 777, 0, 0, 777, 0, 777), ("c", 777, 0, 0)] + ([("c", 1, 0, 0, 0, 1, 0)] if ircs else [])
        return list(par) + (["*PART", "a", ("c", 1, 1, 1)] if both else []) + card + ["*PART", "b", ("c", 2, 1, 1)] + SO + ["*MAT_RIGID", RIGID, ("c", 0), ("c", 0)] + \
            ["*ELEMENT_SOLID", ("e", 1, 1) + tuple(h), ("e", 2, 2) + tuple(h2)] + list(extra)
    g2 = Grid()
    h, h2 = g2.hexa(0, 0, 0), g2.hexa(3, 0, 0)
    far = g2.pts + [(901, (7.0, 8.0, 9.0))]
    said = "NODEID 가 가리키는 절점 "
    for fmt in FMTS:
        for ircs in (0, 1):
            for node, pts, bad in ((901, far, False), (h2[1], far, False), (999, far, True), (0, far, False)):
                c.put("i.k", deck(inertia(node, ircs), pts, fmt))
                rc, log = c.run("info", "i.k", "--strict")
                c.check("info · %s · IRCS %d · NODEID %d — %s" % (fmt, ircs, node, "의심으로 말하고 rc 0" if bad else "말이 없다"),
                        rc == 0 and (said + "999 의 *NODE 를" in log and log.count("의심 line") == 1 if bad else "의심" not in log), log[-900:])
    c.put("i.k", deck(inertia("&n", par=["*PARAMETER", "I n        999"]), far))
    c.check("info · NODEID 를 변수로 적었다", said + "999" in c.run("info", "i.k", "--strict")[1])
    c.put("i.k", deck(inertia(999, extra=["*INCLUDE", "n.k"]), far))
    c.put("n.k", deck([], [(999, (0.0, 0.0, 5.0))]))
    c.check("info · 절점이 인클루드에 있으면 말이 없다", "의심" not in c.run("info", "i.k", "--strict")[1])
    for fmt in FMTS:
        for node, at in ((901, (7, 8, 9)), (h2[1], (4, 0, 0)), (h[1], (1, 0, 0))):
            for again in (False, True):
                if again and fmt == "쉼표":
                    continue                                    # 쉼표로 적은 줄은 번호를 다시 매길 때 거절한다(위 ①)
                rc, log, t, r = run(deck(inertia(node, both=True), far, fmt), "1", "renumber: true\n" if again else "")
                D = Deck(c.path("o.k")) if rc == 0 else None
                got = ids(t, "*PART_INERTIA")[1][5] if rc == 0 else 0
                c.check("뽑기 · %s · NODEID %d%s — 그 자리의 절점이 산출에 있다" % (fmt, node, " · 번호를 다시 매긴다" if again else ""),
                        rc == 0 and D.nodes.get(got) == at and len(D.nodes) == (8 if node == h[1] else 9) and (node == h[1] or "질량 중심을 잡는 절점" in log), "%s %s" % (got, log + t))
    rc, log, t, r = run(deck(inertia(999, both=True), far), "1")
    c.check("뽑기 · 절점이 입력 덱에도 없으면 말하고 싣는다", rc == 0 and "NODEID 999 — 입력 덱에 그 절점이 없다" in log, log)
    rc, log, t, r = run(deck(inertia(999, both=True), far), "1", "renumber: true\n")
    c.check("뽑기 · 그 덱의 번호를 다시 매기지는 않는다", rc == 1 and "999" in log and not t, log)
    c.done()
    return 1 if c.fails else 0


if __name__ == "__main__":
    sys.exit(main())
