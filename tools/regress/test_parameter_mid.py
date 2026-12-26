#!/usr/bin/env python3
# MID 를 &변수 로 적은 파트를 matswap · matdb · extract_surface 가 그 값의 재질로 세는지 산출로 재는 회귀 시험
"""**&변수 로 적은 MID** (2026-12-26 · 다시 검토 5번).

왜 이 시험이 있나.

  `*PART` 의 MID 칸이 `&M` 이면 0 으로 읽었다. `mid: 1` 로 재질을 갈면 그 파트만 옛 재질로 남고, matdb 가 파트마다 넣는 카드(TMID · 열팽창 · 감쇠)에서도 빠졌다 — rc 0 이고
  「N parts targeted」 의 수가 하나 모자랄 뿐이었다. 파트의 다른 칸만 고칠 때도 `&변수` 를 0 으로 덮었다.

무엇을 보나(★ 는 옛 바이너리에서 빨갛다) — 네 파트가 재질 1 을 쓴다. 1 은 숫자로, 2 는 주 덱의 `*PARAMETER`, 3 은 인클루드의 `*PARAMETER`(쉼표 꼴), 4 는 옵션 꼴 *PART_CONTACT 에서.
  M-1 ★matswap `mid: 1` — 네 파트가 다 새 재질을 쓴다 · 옛 재질은 남지 않는다
  M-2 ★값이 둘이거나 식(_EXPRESSION)이거나 남의 파일의 `_LOCAL` 이거나 없는 이름이면 그 파트를 [WARN] 으로 말하고 카드를 그대로 둔다 · 제 파일의 `_LOCAL` 은 푼다
  M-3 ★matswap `pid` 로 고른 파트의 번들에 없는 칸(SECID · HGID 의 `&변수`)을 그대로 둔다(단독 · assemble · 자리 인자)
  M-4 ★matdb — `&M` 파트에도 TMID · 열팽창 · 감쇠가 들어간다 · target_pid 로 고른 `&M` 파트만 새 MID 로 옮긴다 · 나머지는 옛 재질
  M-5 ★extract_surface — 새 셸 파트의 MID 가 `&M` 의 값이다

usage: test_parameter_mid.py <KooRemapper 바이너리>
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import STEEL, Case, Grid, deck, rows  # noqa: E402
from test_part_card_left_align import BUNDLE, ids, num, part  # noqa: E402

NEW_E = 77777.0   # BUNDLE 의 탄성률
ONLY_MAT = "*PARAMETER\nI MID1             1\n*MAT_ELASTIC\n     &MID1   2.7E-09   77777.0      0.33\n*PART\nnew_part\n         1         0     &MID1\n*END\n"
MAIN = ["*PARAMETER", "I M2               1I S1               1", "I H1               7"]
INC = "*KEYWORD\n*PARAMETER\nI M3,1\n*END\n"


def body(params=MAIN, mid2="&M2"):
    g, els = Grid(), []
    for i in range(4):
        els += rows(i + 1, i + 1, g.hexa(0, 0, 3 * i))
    cards = [x for p in (1, 2, 3) for x in ("*PART", "p%d" % p, ("c", p, "&S1", {1: 1, 2: mid2, 3: "&m3"}[p], 0, "&H1"))]
    return deck(list(params) + ["*INCLUDE", "inc.k"] + cards + ["*PART_CONTACT", "p4", ("c", 4, "&S1", "&M2" if params is MAIN else 1, 0, "&H1"), ("c", 0.2, 0.1), "*SECTION_SOLID", ("c", 1, 1)] + STEEL +
                ["*HOURGLASS", ("c", 7, 4, "0.05"), "*ELEMENT_SOLID"] + els, g)


def cells(text, title):
    l = part(text, title)
    return [l[i:i + 10].strip() for i in range(0, 80, 10)]


def stiff(text):
    """탄성 재질 — 번호 → 탄성률"""
    L = [l for l in text.split("\n") if not l.startswith("$")]
    at = [i + 1 + ("_TITLE" in l) for i, l in enumerate(L) if l.startswith("*MAT_ELASTIC")]
    return {num(L[i][:10]): float(L[i][20:30]) for i in at}


def pids_of(text, kw, at=0):
    """그 키워드 블록마다 첫 카드의 at 째 칸"""
    L = [l for l in text.split("\n") if not l.startswith("$")]
    return sorted(num(L[i + 1][10 * at:10 * at + 10]) for i, l in enumerate(L) if l.split(" ")[0] == kw)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    c = Case(sys.argv[1], "param_mid")

    def go(chain, op, keys, text, inc=INC):
        if os.path.exists(c.path("o.k")):
            os.remove(c.path("o.k"))
        c.put("m.k", text)
        c.put("inc.k", inc)
        c.put("c.yaml", "base_model: m.k\noutput: o\noperations:\n  - type: %s\n%s" % (op, "".join("    %s\n" % k for k in keys)) if chain else
              "model: m.k\noutput: o.k\n" + ("swaps:\n  - %s\n%s" % (keys[0], "".join("    %s\n" % k for k in keys[1:])) if op == "matswap" else "".join(k + "\n" for k in keys)))
        rc, log = c.run("assemble" if chain else op, "c.yaml")
        return rc, log, open(c.path("o.k"), encoding="utf-8").read() if os.path.exists(c.path("o.k")) else ""

    c.put("b.k", BUNDLE)
    c.put("only.k", ONLY_MAT)
    told = lambda log, *w: [l for l in log.splitlines() if "[WARN]" in l and all(x in l for x in w)]
    for chain in (False, True):
        tag = "assemble" if chain else "단독"
        rc, log, o = go(chain, "matswap", ["bundle: b.k", "mid: 1"], body())
        got = {t: cells(o, t)[2] for t in ("p1", "p2", "p3", "p4")} if o else {}
        c.check("M-1 ★matswap mid 1 · %s — 네 파트가 다 번들 재질을 쓰고 옛 재질은 남지 않는다(다른 파트가 없어 번호 1 을 다시 쓴다)" % tag, rc == 0 and set(got.values()) == {"1"} and stiff(o) == {1: NEW_E}, (rc, got, o and stiff(o), log[-300:]))
        for name, params, mid2, inc, solved in (
                ("값이 둘", MAIN + ["*PARAMETER", "I M2               9"], "&M2", INC, False), ("식", ["*PARAMETER_EXPRESSION", "I M2       1+0"] + MAIN[:1] + ["I S1               1I H1               7"], "&M2", INC, False),
                ("인클루드의 _LOCAL", MAIN, "&LO", INC.replace("*END", "*PARAMETER_LOCAL\nI LO               1\n*END"), False), ("없는 이름", MAIN, "&NO", INC, False),
                ("주 덱의 _LOCAL", MAIN + ["*PARAMETER_LOCAL", "I LO               1"], "&LO", INC, True)):
            t = body(list(params), mid2).replace("       &M2         0       &H1\n       0.2", "         1         0       &H1\n       0.2")
            rc, log, o = go(chain, "matswap", ["bundle: b.k", "mid: 1"], t, inc)
            if solved:
                c.check("M-2 ★matswap mid 1 · %s · %s — 그 값으로 푼다" % (name, tag), rc == 0 and o and cells(o, "p2")[2] == "1" and stiff(o) == {1: NEW_E} and not told(log, "PID 2"), (rc, o and (cells(o, "p2"), stiff(o)), log[-300:]))
            else:
                c.check("M-2 ★matswap mid 1 · %s · %s — PID 2 를 [WARN] 으로 말하고 그 카드와 옛 재질을 둔다 · 나머지는 바꾼다" % (name, tag), rc == 0 and o and told(log, "PID 2(" + mid2 + ")") and
                        cells(o, "p2")[2] == mid2 and cells(o, "p1")[2] == "2" and 1 in ids(o, "*MAT_ELASTIC", 10), (rc, o and (cells(o, "p2"), cells(o, "p1")), told(log, "PID 2"), log[-300:]))
        rc, log, o = go(chain, "matswap", ["bundle: only.k", "pid: 2"], body())
        c.check("M-3 ★matswap pid 2 · 재질만 든 번들 · %s — SECID · HGID 칸의 &변수 를 그대로 둔다" % tag, rc == 0 and o and cells(o, "p2")[:5] == ["2", "&S1", "2", "0", "&H1"], (rc, o and cells(o, "p2"), log[-300:]))
    if os.path.exists(c.path("o.k")):
        os.remove(c.path("o.k"))
    c.put("m.k", body())
    c.put("inc.k", INC)
    rc, log = c.run("matswap", "m.k", "only.k", "2", "o.k")
    o = open(c.path("o.k"), encoding="utf-8").read() if os.path.exists(c.path("o.k")) else ""
    c.check("M-3 ★matswap 자리 인자 — 같다", rc == 0 and o and cells(o, "p2")[:5] == ["2", "&S1", "2", "0", "&H1"], (rc, o and cells(o, "p2"), log[-300:]))

    for chain in (False, True):
        tag = "assemble" if chain else "단독"
        rc, log, o = go(chain, "matdb", ["mat_type: MAT_ELASTIC", "thermal: true", "materials:", "  - mid: 1", "    match: Glass"], body())
        exp, damp, tm = pids_of(o, "*MAT_ADD_THERMAL_EXPANSION"), pids_of(o, "*DAMPING_PART_STIFFNESS"), {t: cells(o, t)[7] if o else "" for t in ("p1", "p2", "p3", "p4")}
        members = {num(l[i:i + 10]) for b in o.split("*SET_PART_LIST")[1:] for l in [x for x in b.split("\n*")[0].split("\n")[1:] if x[:1] != "$"][1:] for i in range(0, 80, 10)}
        c.check("M-4 ★matdb mid 1 · thermal · %s — 네 파트에 다 열팽창 · TMID · 감쇠가 들어간다" % tag, rc == 0 and exp == [1, 2, 3, 4] and all(tm.values()) and len(set(tm.values())) == 1 and
                {1, 2, 3, 4} <= (members | set(damp)), (rc, exp, damp, sorted(members), tm, log[-300:]))
        rc, log, o = go(chain, "matdb", ["mat_type: MAT_ELASTIC", "target_pid: 2", "materials:", "  - mid: 1", "    match: Glass"], body())
        c.check("M-4 ★matdb target_pid 2 · %s — 그 파트만 새 MID · 재질 1 과 나머지 칸은 그대로" % tag, rc == 0 and o and cells(o, "p2")[2] == "2" and cells(o, "p1")[2] == "1" and
                cells(o, "p3")[2].upper() == "&M3" and ids(o, "*MAT_ELASTIC", 10) == {1, 2}, (rc, o and [cells(o, t) for t in ("p1", "p2", "p3")], log[-400:]))
    rc, log, o = go(True, "extract_surface", ["target_pid: 2", "face: top", "thickness: 0.1", "output_pid: 90"], body())
    L = o.split("\n")
    card = next((l for l in L if l[:10].strip() == "90" and len(l.split()) >= 3 and "." not in l), "")
    c.check("M-5 ★assemble extract_surface — 새 셸 파트의 MID 가 &M2 의 값 1 이다", rc == 0 and card[20:30].strip() == "1", (rc, card, log[-400:]))
    return c.done()


if __name__ == "__main__":
    sys.exit(main())
