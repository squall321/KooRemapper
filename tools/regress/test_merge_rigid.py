#!/usr/bin/env python3
# merge 가 강체 재질의 파트를 섞을 때 말하는지 재는 회귀 시험
"""강체 재질과 merge (2026-12-26 · 미룬 결함 62번).

왜 이 시험이 있나.

  merge 는 파트들의 E · 푸아송비 · 밀도를 부피로 섞어 탄성 재질 하나를 쓴다. *MAT_RIGID 의 E 는 접촉 강성에만 쓰는 수라, 섞으면 강체가 사라지고 섞은 E 에 그 수가
  든다. 아무 말이 없었다.

무엇을 보나(★ 는 옛 바이너리에서 빨갛다).
  G-1 ★*MAT_RIGID · *MAT_020_TITLE · *MAT_RIGID_DISCRETE — 단독 merge 와 assemble 의 merge 가 [WARN] 으로 PID 와 재질의 키워드를 말한다. rc 0 이고 산출은 나온다
  G-2 탄성끼리면 그 글이 없다

usage: test_merge_rigid.py <KooRemapper 바이너리>
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import Case, Grid, deck, rows, warned  # noqa: E402

E1 = ("c", 1, "7.8e-9", "210000.0", "0.3")
MATS = {"*MAT_RIGID": ["*MAT_RIGID", E1, ("c", 1, 7, 7), ""], "*MAT_020": ["*MAT_020_TITLE", "t", E1, "", ""], "*MAT_RIGID_DISCRETE": ["*MAT_RIGID_DISCRETE", E1], "": ["*MAT_ELASTIC", E1]}


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    c = Case(sys.argv[1], "merge_rigid")
    for kw, mat in MATS.items():
        g, els = Grid(), []
        for p in (1, 2):
            for i in range(2):
                els += rows(len(els) + 1, p, g.hexa(i, 0, p - 1))
        c.put("m.k", deck(["*PART", "a", ("c", 1, 1, 1), "*PART", "b", ("c", 2, 1, 2), "*SECTION_SOLID", ("c", 1, 1)] + mat +
                          ["*MAT_ELASTIC", ("c", 2, "1.0e-9", "1000.0", "0.3"), "*ELEMENT_SOLID"] + els, g))
        rc, log, d = c.op("m.k", "  - type: merge\n    pids: [1, 2]\n    direction: z\n    method: voigt\n")
        c.put("s.yaml", "model: m.k\noutput: s.k\ndirection: z\nmethod: voigt\nmerge:\n  - pids: [1, 2]\n    name: G0\n")
        rc2, log2 = c.run("merge", "s.yaml")
        ok = rc == rc2 == 0 and d is not None and os.path.exists(c.path("s.k"))
        if kw:
            say = [warned(t, "PID 1(MID 1 *MAT_", "가 강체다") for t in (log, log2)]
            c.check("G-1 ★%s 파트를 섞는다 — assemble · 단독 둘 다 [WARN] · rc 0" % kw, ok and say == [True, True], (rc, rc2, say, log[-300:], log2[-300:]))
        else:
            c.check("G-2 탄성끼리 — 강체 글이 없다", ok and "강체다" not in log + log2, (rc, rc2, log[-300:]))
    return c.done()


if __name__ == "__main__":
    sys.exit(main())
