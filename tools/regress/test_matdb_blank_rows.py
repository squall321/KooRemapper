#!/usr/bin/env python3
# 재질 DB 카드의 빈 데이터 줄(칸이 모두 기본값인 카드)을 matdb 가 산출에 그대로 싣는지 재는 회귀 시험
"""**DB 카드의 빈 줄** (2026-12-26 · 다시 검토 10번).

왜 이 시험이 있나.

  *MAT_RIGID 의 둘째 카드(CMO)와 셋째 카드(LCO)는 비어 있어도 와야 한다. DB 카드 끝의 주석을 떼는 셈이 글자가 없는 줄을 건너뛰어 그 빈 카드까지 지웠다 — 산출의 재질이 한 줄
  짜리가 되어, 다음 키워드 앞에서 카드가 모자란 덱이 rc 0 으로 나갔다.

무엇을 보나(★ 는 옛 바이너리에서 빨갛다) — 단독과 assemble, 표준과 LONG=Y.
  R-1 둘째 · 셋째 카드가 비었거나 셋째만 빈 강체 — 산출의 카드가 셋이다. ★주석이 사이나 끝에 있어도 같다
  R-2 DB 카드 끝의 주석 줄은 산출에 싣지 않고, 카드 하나짜리 재질에는 빈 줄이 생기지 않는다

usage: test_matdb_blank_rows.py <KooRemapper 바이너리>
"""
import json
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import STEEL, Case, Grid, deck, rows  # noqa: E402

ONE, CARD2 = "%10d%10s%10s%10s" % (1, "7.8e-9", "2.1e5", "0.3"), "%10.1f%10d%10d" % (1, 7, 7)
CARDS = {   # 이름 → (DB 의 글, 재질, 산출의 데이터 줄 — 빈 줄은 "")
    "둘째 · 셋째가 비었다": ("*MAT_RIGID\n" + ONE + "\n\n\n", "MAT_RIGID", ["", ""]),
    "★둘째 · 셋째가 비었고 주석이 사이에 있다": ("*MAT_RIGID\n$#     mid        ro\n" + ONE + "\n$#     cmo\n\n$#     lco\n\n", "MAT_RIGID", ["", ""]),
    "★둘째 · 셋째가 비었고 끝에 주석이 있다": ("*MAT_RIGID\n" + ONE + "\n\n\n$ ─── 다음 재질\n$\n", "MAT_RIGID", ["", ""]),
    "셋째만 비었다": ("*MAT_RIGID_TITLE\nmy tool\n" + ONE + "\n" + CARD2 + "\n\n", "MAT_RIGID", [CARD2.strip(), ""]),
    "카드 하나": ("*MAT_ELASTIC\n" + ONE + "\n", "MAT_ELASTIC", []),
    "카드 하나 · 끝에 주석": ("*MAT_ELASTIC\n" + ONE + "\n$ ───\n", "MAT_ELASTIC", []),
}


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    c = Case(sys.argv[1], "blank_rows")
    for fmt in ("표준", "LONG"):
        g = Grid()
        c.put("m.k", deck(["*PART", "p1", ("c", 1, 1, 1), "*SECTION_SOLID", ("c", 1, 1)] + STEEL + ["*ELEMENT_SOLID"] + rows(1, 1, g.hexa(0, 0, 0)), g, fmt))
        for name, (card, kind, want) in CARDS.items():
            c.put("db.json", json.dumps({"materials": {"1": {"name": "MyTool", "tag": "tool", "category": "metal", "mat_type": kind, "cards_structural": {kind: card}}}}))
            keys = ["database: db.json", "mat_type: " + kind, "materials:", "  - mid: 1", "    match: MyTool"]
            for chain in (False, True):
                if os.path.exists(c.path("o.k")):
                    os.remove(c.path("o.k"))
                c.put("c.yaml", "base_model: m.k\noutput: o\noperations:\n  - type: matdb\n" + "".join("    " + k + "\n" for k in keys) if chain else "model: m.k\noutput: o.k\n" + "\n".join(keys) + "\n")
                rc, log = c.run("assemble" if chain else "matdb", "c.yaml")
                L = open(c.path("o.k"), encoding="utf-8").read().split("\n") if os.path.exists(c.path("o.k")) else []
                at = next((i for i, l in enumerate(L) if l.split(" ")[0] in ("*" + kind, "*" + kind + "_TITLE")), len(L))
                block = L[at + 1:next((i for i in range(at + 1, len(L)) if L[i][:1] == "*"), len(L))]
                data = [l for l in block if l[:1] != "$"][int(L[at].split(" ")[0].endswith("_TITLE")) if L else 0:]
                rest = [" ".join(l.split()) for l in data[1:]]
                c.check("%s %s · %s · %s — 데이터 줄 %d" % ("R-1" if kind == "MAT_RIGID" else "R-2", name, fmt, "assemble" if chain else "단독", len(want) + 1),
                        rc == 0 and rest == [" ".join(w.split()) for w in want] and not any("───" in l for l in block), (rc, block, log[-300:]))
    return c.done()


if __name__ == "__main__":
    sys.exit(main())
