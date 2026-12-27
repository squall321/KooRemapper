#!/usr/bin/env python3
# extract-parts 가 뽑은 두 강체를 합치는 카드(*CONSTRAINED_RIGID_BODIES)를 산출에 싣는지 재는 회귀 시험
"""**extract-parts 와 강체를 합치는 카드** (2026-12-28 · 미룬 결함).

왜 이 시험이 있나 — `*CONSTRAINED_RIGID_BODIES` 로 한 몸이 된 두 강체를 함께 뽑아도 그 카드가 산출에 없었다. 덱은 읽히고 rc 0 인데 두 강체가 따로 움직인다. 보고의 `dropped_keywords` 에만 적혔다.

무엇을 보나(★ 는 옛 바이너리에서 빨갛다) — 강체 파트 넷(1 ~ 4)과 1 ← 2 · 1 ← 3 · 4 ← 3 카드, 파트 세트 9(2 · 3)를 1 에 합치는 _SET 카드. 칸 폭 셋(표준 · LONG · 쉼표)
  R-1 ★두 쪽이 다 뽑힌 줄만 바이트 그대로 실린다 · 한쪽만 뽑힌 줄과 주석은 싣지 않고 dropped_keywords 가 센다
  R-2 두 쪽이 다 뽑힌 줄이 없으면 키워드 줄도 없고, 버린 줄 수는 전과 같다
  R-3 ★_SET — 세트에 뽑힌 파트가 있으면 싣는다(세트는 뽑힌 파트만 남는다). 하나도 없거나 멤버를 못 읽는 세트(_GENERATE)면 싣지 않는다 · include.sets: none 이면 싣지 않는다
  R-4 ★인클루드 안의 카드도 같다 · 번호를 다시 매겨도 파트 번호는 그대로다
  R-5 산출이 info --strict 를 지난다

usage: test_extract_parts_rigid_merge.py <KooRemapper 바이너리>
"""
import json
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import Case, Grid, deck, rows  # noqa: E402

KW = "*CONSTRAINED_RIGID_BODIES"


def model(fmt, setkw="*SET_PART_LIST", members=(2, 3), inc=False):
    g, cards = Grid(), []
    for p in range(1, 5):
        cards += ["*PART", "body %d" % p, ("c", p, 1, 1)]
    cards += ["*SECTION_SOLID", ("c", 1, 1), "*MAT_RIGID", ("c", 1, "7.85e-9", "210000.0", "0.3"), ("c", 0), ("c", 0)]
    merge = [KW, "$ lead  second", ("c", 1, 2, 1), ("c", 1, 3), ("c", 4, 3), KW + "_SET", ("c", 1, 9)]
    cards += [setkw, ("c", 9), ("c",) + tuple(members)] + (["*INCLUDE", "merge.k"] if inc else merge) + ["*ELEMENT_SOLID"]
    for p in range(1, 5):
        cards += rows(p, p, g.hexa(3 * p, 0, 0), fmt == "LONG")
    text = deck(cards, g, fmt)
    only = deck(merge, Grid(), fmt).replace("*NODE\n", "")
    return text, only


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    c = Case(sys.argv[1], "ep_rigid")

    def go(text, only, parts, more=""):
        for f in ("o.k", "rep.json"):
            if os.path.exists(c.path(f)):
                os.remove(c.path(f))
        c.put("m.k", text)
        c.put("merge.k", only)
        c.put("c.yaml", "model: m.k\noutput: o.k\nparts: %s\nreport: rep.json\n%s" % (parts, more))
        rc, log = c.run("extract-parts", "c.yaml")
        out = open(c.path("o.k"), encoding="utf-8").read().splitlines() if os.path.exists(c.path("o.k")) else []
        got = {}
        for i, l in enumerate(out):
            if l.startswith(KW):
                j = i + 1
                while out[j][:1] != "*":
                    j += 1
                got[l] = [tuple(int(v) for v in x.replace(",", " ").split()) for x in out[i + 1:j]]
        dropped = json.load(open(c.path("rep.json"), encoding="utf-8")).get("dropped_keywords", {}) if os.path.exists(c.path("rep.json")) else {}
        return rc, got, {k: v for k, v in dropped.items() if k.startswith(KW)}, log, out

    for fmt in ("표준", "LONG", "쉼표"):
        text, only = model(fmt)
        src = text.splitlines()
        rc, got, dropped, log, out = go(text, only, [1, 2, 3])
        byte = all(l in src for i, l in enumerate(out) if i and out[i - 1].startswith(KW))
        c.check("R-1 ★1 · 2 · 3 을 뽑으면 1 ← 2 · 1 ← 3 이 실린다 · %s" % fmt, rc == 0 and got.get(KW) == [(1, 2, 1), (1, 3)] and dropped.get(KW) == 2 and byte, (rc, got, dropped, log[-200:]))
        c.check("R-3 ★_SET 도 실린다 · %s" % fmt, got.get(KW + "_SET") == [(1, 9)] and KW + "_SET" not in dropped, (got, dropped))
        c.check("R-5 info --strict · %s" % fmt, c.strict("o.k") == 0)
        rc, got, dropped, log, out = go(text, only, [2, 3])
        c.check("R-2 앞 강체가 빠지면 하나도 싣지 않는다 · %s" % fmt, rc == 0 and not got and dropped == {KW: 5, KW + "_SET": 2}, (rc, got, dropped))
    rc, got, dropped, log, out = go(*model("표준"), [1, 3])
    c.check("R-3 ★세트의 일부만 뽑아도 싣는다", rc == 0 and got == {KW: [(1, 3)], KW + "_SET": [(1, 9)]} and "         3" in out[out.index("*SET_PART_LIST") + 2], (got, out[:0]))
    rc, got, dropped, log, out = go(*model("표준"), [1, 4])
    c.check("R-3 세트의 파트를 하나도 뽑지 않으면 싣지 않는다", rc == 0 and not got and dropped == {KW: 5, KW + "_SET": 2}, (got, dropped))
    rc, got, dropped, log, out = go(*model("표준", "*SET_PART_LIST_GENERATE"), [1, 2, 3])
    c.check("R-3 ★멤버를 못 읽는 세트면 그 카드만 싣지 않는다", rc == 0 and got == {KW: [(1, 2, 1), (1, 3)]} and dropped.get(KW + "_SET") == 2, (got, dropped))
    rc, got, dropped, log, out = go(*model("표준"), [1, 2, 3], "include:\n  sets: none\n")
    c.check("R-3 ★include.sets: none 이면 _SET 은 싣지 않는다", rc == 0 and got == {KW: [(1, 2, 1), (1, 3)]}, (got, dropped, log[-200:]))
    rc, got, dropped, log, out = go(*model("표준", inc=True), [1, 2, 3], "renumber: true\n")
    c.check("R-4 ★인클루드 안의 카드 · 번호를 다시 매긴 덱", rc == 0 and got == {KW: [(1, 2, 1), (1, 3)], KW + "_SET": [(1, 9)]}, (rc, got, log[-300:]))
    return c.done()


if __name__ == "__main__":
    sys.exit(main())
