#!/usr/bin/env python3
# 섹션을 읽고 물려주는 자리 — restack 의 음수 ELFORM · *PART_COMPOSITE 옆의 섹션 · 쉼표로 적은 나눠 쓰는 섹션을 재는 회귀 시험
"""섹션의 ELFORM 을 읽는 세 자리 (2026-12-26 · 미룬 결함 32 · 41 · 94번).

왜 이 시험이 있나.

  restack 은 새 층에 원천의 ELFORM 을 물려주는데 양수만 물려줘 -1 · -2 가 말없이 1 이 됐다. 한 파트만 바꾸는 op 은 섹션을 나눠 쓰는 다른 파트가 있으면 사본을 짓는데,
  *PART_COMPOSITE 의 둘째 칸(ELFORM)을 섹션 번호로 읽어 쓸데없는 사본을 지었다. 나눠 쓰는 섹션이 쉼표 줄이면 사본을 짓지 못해 rc 1 이었다.

무엇을 보나(★ 는 옛 바이너리에서 빨갛다).
  E-1 ★restack 의 새 층이 솔리드 -1 · -2 · -18 과 셸 -16 을 물려받는다. 1 · 2 · 16 은 그대로고, 0 은 1 이다
  E-2 ★ELFORM 16 인 *PART_COMPOSITE 셋(맨 것 · _LONG · _TSHELL) 옆에서 SECID 16 의 파트를 elform 2 — 사본이 없고 섹션이 바뀐다
  E-3 ★쉼표로 적은 나눠 쓰는 섹션 — elform 2 · hex20 이 rc 0 이고 고정 폭 덱과 같은 결과다(사본 하나 · 옆 파트는 그대로). _TITLE 도

usage: test_section_users_elform.py <KooRemapper 바이너리>
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import STEEL, Case, Grid, deck, elform, rows, step  # noqa: E402

LAYER = "      - thickness: %s\n        material_card: |\n          *MAT_ELASTIC\n          %10d    1.0e-9    1000.0       0.3\n"


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    c = Case(sys.argv[1], "section_users")
    for solid, efs in ((True, ((-1, -1), (-2, -2), (-18, -18), (1, 1), (2, 2), (0, 1))), (False, ((-16, -16), (16, 16), (2, 2)))):
        bad = []
        for ef, want in efs:
            g = Grid()
            els = [r for i in range(2) for r in rows(i + 1, 1, g.hexa(i, 0, 0) if solid else g.quad(i, 0, 0))]
            sec = ["*SECTION_SOLID", ("c", 1, ef)] if solid else ["*SECTION_SHELL", ("c", 1, ef, "1.0", 3), ("c",) + ("1.0",) * 4]
            c.put("m.k", deck(["*PART", "a", ("c", 1, 1, 1)] + sec + STEEL + ["*ELEMENT_SOLID" if solid else "*ELEMENT_SHELL"] + els, g))
            rc, log, d = c.op("m.k", step("restack", 1, element_type="solid" if solid else "shell") + "    layers:\n" + LAYER % ("0.4", 11) + LAYER % ("0.6", 12))
            new = [d.elform(p) for p in d.parts if d.of(p) and p != 1] if d else []
            if rc != 0 or len(new) != 2 or set(new) != {want}:
                bad.append((ef, want, rc, new, log[-200:]))
        c.check("E-1 ★restack %s 층 — ELFORM %s 를 물려받는다" % ("솔리드" if solid else "셸", " · ".join(str(e) for e, _ in efs)), not bad, bad[:3])
    for comp in ("*PART_COMPOSITE", "*PART_COMPOSITE_LONG", "*PART_COMPOSITE_TSHELL"):
        g = Grid()
        els = [r for p in (1, 2) for i in range(2) for r in rows(10 * p + i, p, g.quad(i, 0, 3 * p))]
        ply = [("c", 1, "0.2", "0.0", 0), ("c", 1, "0.2", "90.0", 0)] if comp.endswith("_LONG") else [("c", 1, "0.2", "0.0", 0, 1, "0.2", "90.0", 0)]
        c.put("m.k", deck(["*PART", "a", ("c", 1, 16, 1), comp, "c", ("c", 2, 16, "0.833", "0.0", "0.0", 0, 0, 0)] + ply +
                          ["*SECTION_SHELL", ("c", 16, 16, "1.0", 3), ("c",) + ("0.4",) * 4] + STEEL + ["*ELEMENT_SHELL"] + els, g))
        rc, log, d = c.op("m.k", elform(2))
        c.check("E-2 ★%s 옆 — 섹션 하나 그대로 SECID 16 이 ELFORM 2 가 된다" % comp, rc == 0 and d.secn == 1 and d.parts[1][1] == 16 and d.elform(1) == 2, (rc, d and (d.secs, d.parts), log[-300:]))
    for title in (False, True):
        for name, op, ef in (("elform 2", elform(2), 2), ("hex20", step("hex20", 1), 23)):
            got = []
            for comma in (True, False):
                g = Grid()
                els = [r for p in (1, 2) for i in range(2) for r in rows(10 * p + i, p, g.hexa(i, 0, 3 * p))]
                sec = ["*SECTION_SOLID_TITLE", "ttl"] if title else ["*SECTION_SOLID"]
                c.put("m.k", deck(["*PART", "a", ("c", 1, 1, 1), "*PART", "b", ("c", 2, 1, 1)] + sec + ["1,1" if comma else ("c", 1, 1)] + STEEL + ["*ELEMENT_SOLID"] + els, g))
                got.append(c.op("m.k", op))
            (rc, log, d), (rc2, _, d2) = got
            c.check("E-3 ★쉼표로 적은 나눠 쓰는 섹션%s · %s(PID 1) — rc 0 · 사본 하나 · 옆 파트는 1 · 고정 폭과 같다" % (" _TITLE" if title else "", name),
                    rc == rc2 == 0 and d.secn == 2 and (d.elform(1), d.elform(2)) == (ef, 1) and d.shape() == d2.shape() and c.strict() == 0, (rc, rc2, d and d.secs, log[-400:]))
    return c.done()


if __name__ == "__main__":
    sys.exit(main())
