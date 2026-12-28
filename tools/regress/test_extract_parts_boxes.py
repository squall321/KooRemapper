#!/usr/bin/env python3
# extract-parts 회귀 — 실은 카드가 가리키는 상자(*DEFINE_BOX)와 점용접 연결(*DEFINE_CONNECTION_PROPERTIES)의 정의를 같이 싣고, 없으면 말한다
#
# 예전엔 두 정의를 늘 버려, 산출의 점용접 재질(CON_ID)과 세분 · SPH · 섹션 카드(BOXID)가 없는 번호를 가리키는데 rc 0 이고 말이 없었다(2026-12-28).
#   ① 상자 — 번호를 적는 카드마다 그 상자만(폭 넷) · 국부 상자의 빈 줄 · 번호의 범위 · 번호가 아닌 칸
#   ② 점용접 연결 — CON_ID 의 부호 · 쌓인 재질 · 덧붙이는 카드(_ADD)는 산출에 싣는 재질의 두 줄만
#   ③ 정의가 입력 덱에도 없으면 말하고 rc 0 · info 는 두 번호를 말하지 않는다
import json
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import FMTS, Case, Grid, deck  # noqa: E402


def blocks(text, kw):
    """그 키워드 블록마다 데이터 줄 — 칸(글)으로"""
    out, on, w = [], False, 20 if "LONG=Y" in text else 10
    for l in text.splitlines():
        if l.startswith("*"):
            on = l.split()[0] == kw
            if on:
                out.append([])
        elif on and not l.startswith("$"):
            out[-1].append([v.strip() for v in (l.split(",") if "," in l else [l[i:i + w] for i in range(0, len(l.rstrip()), w)])])
    return out


g = Grid()
H1, H3 = g.hexa(0, 0, 0), g.hexa(3, 0, 0)
STEEL = ["*MAT_ELASTIC", ("c", 1, "7.8e-9", "2.1e5", "0.3"), "*MAT_ELASTIC", ("c", 3, "7.8e-9", "2.1e5", "0.3")]
BOX = lambda i: ("c", i, i, "9.0", i, "9.0", i, "9.0")  # noqa: E731
BOXES = ["*DEFINE_BOX", BOX(3), BOX(4), "*DEFINE_BOX_TITLE", "상자 제목", BOX(6), "*DEFINE_BOX_LOCAL", BOX(5), ("c", 1, 0, 0, 0, 1, 0), "", BOX(7), ("c", 0, 1, 0, 0, 0, 1), ("c", 1, 1, 1)]


def base(sec="*SECTION_SOLID", rows=(), mat=None, mid=1):
    """파트 1(솔리드 · 섹션 1) · 3(솔리드 · 섹션 3 · 재질 3)"""
    return ["*PART", "a", ("c", 1, 1, mid), "*PART", "b", ("c", 3, 3, 3), sec, ("c", 1, 1)] + list(rows) + ["*SECTION_SOLID", ("c", 3, 1)] + (STEEL if mat is None else mat) + \
           ["*ELEMENT_SOLID", ("e", 1, 1) + tuple(H1), ("e", 2, 3) + tuple(H3)]


def main():
    c = Case(sys.argv[1], "xpbox")

    def run(cards, fmt="표준", parts="1", extra=""):
        for f in ("o.k", "r.json"):
            if os.path.exists(c.path(f)):
                os.remove(c.path(f))
        c.put("m.k", deck(cards, g, fmt))
        c.put("c.yaml", "model: m.k\noutput: o.k\nreport: r.json\nparts: [%s]\n%s" % (parts, extra))
        rc, log = c.run("extract-parts", "c.yaml")
        t = open(c.path("o.k"), encoding="utf-8").read() if os.path.exists(c.path("o.k")) else ""
        return rc, log, t, json.load(open(c.path("r.json"), encoding="utf-8")) if os.path.exists(c.path("r.json")) else {}

    def got(t):
        """산출에 실린 상자의 번호"""
        n = [int(r[0]) for b in blocks(t, "*DEFINE_BOX") for r in b] + [int(r[0]) for b in blocks(t, "*DEFINE_BOX_TITLE") for r in b[1::2]]
        return sorted(n + [int(r[0]) for b in blocks(t, "*DEFINE_BOX_LOCAL") for r in b[0::3]])

    print("① 상자를 가리키는 칸")
    refer = {"*CONTROL_SPH": [("c", 7, "%s", 7, 7)], "*CONTROL_REFINE_SOLID": [("c", 1, 1, 7, "%s", 7)], "*CONTROL_REFINE_SHELL": [("c", 1, 1, 7, "%s", 7)],
             "*CONTROL_REFINE_ALE": [("c", 1, 1, 7, 7, "%s", 7)], "*CONTROL_REFINE_ALE2D": [("c", 1, 1, 7, 7, "%s", 7)], "*DEFINE_CURVE_FEEDBACK": [("c", 7, 1, "%s", 7), ("c", 1, 1)],
             "*CONTROL_2D_REMESHING_REGION": [("c", 2, 7), ("c", 1, "%s")]}
    for kw, rows in refer.items():
        for i, fmt in enumerate(FMTS):
            want = (3, 4, 6, 5)[i]
            rc, log, t, r = run(base() + [kw] + [tuple(want if v == "%s" else v for v in l) for l in rows] + BOXES, fmt)
            c.check("%s · %s — 상자 %d 만 싣는다" % (kw, fmt, want), rc == 0 and got(t) == [want] and r.get("axes", {}).get("carried") == ["상자 %d" % want] and "상자 %d" % want in log, log + t)
        rc, log, t, r = run(base() + [kw] + [tuple(0 if v == "%s" else v for v in l) for l in rows] + BOXES)
        c.check("%s · 번호가 0 — 상자를 싣지 않는다" % kw, rc == 0 and got(t) == [] and "가리키는 상자" not in log, log + t)
    spg = (("c", "1.5", "1.5", "1.5", 0, 0), ("c", 1, "0.3", 0, 3, 0, 0, 4, 0))
    for sec, rows in (("*SECTION_SOLID_SPG", spg), ("*SECTION_SOLID_SPG_TITLE", spg)):
        cards = base(sec, rows)
        if sec.endswith("_TITLE"):
            cards.insert(cards.index(sec) + 1, "입자 섹션")
        rc, log, t, r = run(cards + BOXES)
        c.check("%s — Card 2b.2 의 상자 4 만 싣는다" % sec, rc == 0 and got(t) == [4], log + t)
        rc, log, t, r = run(cards + BOXES, parts="3")
        c.check("%s — 그 섹션을 싣지 않으면 상자도 싣지 않는다" % sec, rc == 0 and got(t) == [], log + t)
    rc, log, t, r = run(base() + ["*CONTROL_SPH", ("c", 1, 5)] + BOXES)
    c.check("국부 상자 — 기본값을 적은 빈 셋째 줄까지 싣는다", rc == 0 and "*DEFINE_BOX_LOCAL\n" in t and [len(b) for b in blocks(t, "*DEFINE_BOX_LOCAL")] == [3], t)
    for lo, up, want in ((4, 6, [4, 5, 6]), (5, 0, [5]), (1, 99, [3, 4, 5, 6, 7])):
        rc, log, t, r = run(base() + ["*DATABASE_ALE_MAT", ("c", "1.0e-4", lo, up)] + BOXES)
        c.check("*DATABASE_ALE_MAT %d ~ %d — 그 범위의 상자" % (lo, up), rc == 0 and got(t) == want and "입력 덱에 없다" not in log, log + t)
    rc, log, t, r = run(base() + BOXES)
    c.check("가리키는 카드가 없으면 싣지 않고 버린 줄로 센다", rc == 0 and got(t) == [] and r.get("dropped_keywords", {}).get("*DEFINE_BOX") == 3, log + t)
    rc, log, t, r = run(["*PARAMETER", "I b          4"] + base() + ["*CONTROL_SPH", ("c", 1, "&b"), "*DEFINE_BOX", BOX(3), ("c", "&b", 0, 9, 0, 9, 0, 9)])
    c.check("번호를 변수로 적은 상자", rc == 0 and [r2[0] for b in blocks(t, "*DEFINE_BOX") for r2 in b] == ["&b"], log + t)
    rc, log, t, r = run(["*PARAMETER", "R x        0.5"] + base() + ["*CONTROL_SPH", ("c", 1, 7), "*DEFINE_BOX_LOCAL", BOX(7), ("c", "&x", 1, 0, 0, 0, 1), ("c", 1, 1, 1)])
    c.check("국부 상자의 값 칸을 변수로 적었다 — 번호 칸으로 말하지 않는다", rc == 0 and got(t) == [7] and not r.get("unresolved_cells"), log + str(r.get("unresolved_cells")))

    print("② 점용접 연결")

    # Card 3 은 RS ASFF (빈 칸) TRUE_T CON_ID RFILTF JTOL DMGOPT(Vol_II *MAT_100_DA). 예전엔 이 시험도 바이너리도 빈 칸을 세지 않아 TRUE_T 를 연결 번호로 읽었다. TRUE_T 에
    # 덱에 있는 다른 연결의 번호를 적어 그것을 가른다
    def weld(con, dmg=0, mid=1, true_t="6.0"):
        return [("c", mid, "7.8e-9", "2.1e5", "0.3"), ("c", "0.1"), ("c", "0.2", 0, "", true_t, con, 0, "-1.0", dmg)] + ([("c", "", "", "", 6)] if dmg == -1 else [])
    conn = lambda i: ["*DEFINE_CONNECTION_PROPERTIES", ("c", i, 1, 1, "", 3), ("c", "", 300, 1, "1.0", 1, 100, 100, 100), ""]  # noqa: E731
    add = lambda i, *mids: ["*DEFINE_CONNECTION_PROPERTIES_ADD", ("c", i)] + [l for m in mids for l in (("c", m, 300, 1, "1.0", 1, m, 100, 100), ("c", 1, 1, 1, 0, 0, 0, "0.1"))]  # noqa: E731
    CON = conn(5) + conn(6) + add(5, 3, 1, 2) + add(6, 1)
    M3 = STEEL[2:]

    def cons(t):
        return [b[0][0] for b in blocks(t, "*DEFINE_CONNECTION_PROPERTIES")], [(b[0][0], [r[0] for r in b[1::2]], len(b)) for b in blocks(t, "*DEFINE_CONNECTION_PROPERTIES_ADD")]
    for fmt in FMTS:
        rc, log, t, r = run(base(mat=["*MAT_SPOTWELD_DAIMLERCHRYSLER"] + weld(5) + M3) + CON, fmt)
        c.check("%s — 연결 5 와 산출에 싣는 재질 1 의 두 줄만" % fmt, rc == 0 and cons(t) == (["5"], [("5", ["1"], 3)]) and r.get("axes", {}).get("carried") == ["점용접 연결 5"], log + t)
        c.check("%s — 기본값을 적은 빈 Card 3 까지 싣는다" % fmt, [len(b) for b in blocks(t, "*DEFINE_CONNECTION_PROPERTIES")] == [3], t)
    rc, log, t, r = run(base(mat=["*MAT_100_DA"] + weld("-5.0") + M3) + CON, parts="1, 3")
    c.check("CON_ID 가 음수(파손을 끈다) — 연결 5 · 두 파트를 뽑으면 재질 3 · 1 의 줄", rc == 0 and cons(t) == (["5"], [("5", ["3", "1"], 5)]), log + t)
    for name, tail in (("", []), (" · 끝에 빈 줄", [""])):
        rc, log, t, r = run(base(mat=["*MAT_SPOTWELD_DAIMLERCHRYSLER_UNIAXIAL_TITLE", "용접"] + weld(5) + M3) + conn(5) + add(5, 3, 2) + tail)
        c.check("산출에 싣는 재질이 없는 덧붙임 카드는 싣지 않는다" + name, rc == 0 and cons(t) == (["5"], []) and "*DEFINE_CONNECTION_PROPERTIES_ADD" not in t, log + t)
    two = weld(5, dmg=-1) + weld(6, mid=2, true_t="5.0")
    rc, log, t, r = run(base(mat=["*MAT_100_DA"] + two + M3) + CON)
    c.check("한 키워드 아래 쌓인 재질(손상 줄 하나 더) — 연결 5 · 6", rc == 0 and cons(t)[0] == ["5", "6"], log + t)
    rc, log, t, r = run(base(mat=["*MAT_SPOTWELD_DAIMLERCHRYSLER"] + weld(5) + M3) + CON, parts="3")
    c.check("그 재질을 싣지 않으면 연결도 싣지 않는다", rc == 0 and cons(t) == ([], []), log + t)
    rc, log, t, r = run(base(mat=["*MAT_100_DA"] + weld(0, true_t="5.0") + M3) + CON)
    c.check("CON_ID 가 0 이고 TRUE_T 가 5.0 — 연결을 싣지 않는다", rc == 0 and cons(t) == ([], []) and not r.get("axes", {}).get("undefined"), log + t)
    rc, log, t, r = run(base() + CON)
    c.check("가리키는 재질이 없으면 싣지 않는다", rc == 0 and cons(t) == ([], []), log + t)

    print("③ 정의가 없다")
    rc, log, t, r = run(base(mat=["*MAT_100_DA"] + weld(5) + M3) + ["*CONTROL_SPH", ("c", 1, 3)])
    c.check("입력 덱에도 없으면 말하고 rc 0", rc == 0 and "가리키는 점용접 연결 5 의 정의가 입력 덱에 없다" in log and "가리키는 상자 3 의 정의가 입력 덱에 없다" in log
            and sorted(r.get("axes", {}).get("undefined", [])) == ["상자 3", "점용접 연결 5"], log + str(r.get("axes")))
    rc, log, t, r = run(base(mat=["*MAT_100_DA"] + weld(5) + M3) + add(5, 3))
    c.check("덧붙임 카드만 있는 연결 — 막지 않고 말한다", rc == 0 and "점용접 연결 5 의 정의가 입력 덱에 없다" in log, log)
    rc, log, t, r = run(base() + ["*CONTROL_REFINE_SOLID", ("c", 1, 1, 1, 3), "*DEFINE_BOX_ADAPTIVE", BOX(3), ("c", 1, 1)])
    c.check("다른 꼴의 상자를 가리키면 그 꼴은 싣지 않는다고 말한다", rc == 0 and "*DEFINE_BOX_ADAPTIVE" not in t and "_ADAPTIVE · _SPH 같은 다른 상자는 싣지 않는다" in log, log)
    c.put("i.k", deck(base(mat=["*MAT_100_DA"] + weld(5) + M3) + ["*CONTROL_SPH", ("c", 1, 3)], g))
    rc, log = c.run("info", "i.k", "--strict")
    c.check("info 는 두 번호를 말하지 않는다", rc == 0 and "상자 3" not in log and "점용접 연결" not in log, log)
    c.done()
    return 1 if c.fails else 0


if __name__ == "__main__":
    sys.exit(main())
