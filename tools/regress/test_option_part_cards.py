#!/usr/bin/env python3
# *PART_CONTACT · *PART_INERTIA 로 적힌 파트를 대상으로 줬을 때 까닭과 재질이 맞는지 재는 회귀 시험
"""옵션이 붙은 파트 카드 (2026-12-26 · 미룬 결함 75번).

왜 이 시험이 있나.

  리더의 파트 표에는 맨 *PART 만 있다. 대상이 *PART_CONTACT 같은 카드면 formstrain · elform · hex20 이 「파트가 없다」 거나 「*PART_COMPOSITE」 라고 말했다.
  같은 까닭으로 extract_surface 는 새 셸 파트에 MID 0 을 적었고, iga 는 값이 모두 0 인 재질을 적었다.

무엇을 보나(★ 는 옛 바이너리에서 빨갛다).
  O-1 ★파트를 적은 elform · quad8 · hex20 · formstrain — rc 1 · 산출 없음 · 글이 그 카드의 키워드를 말하고 「not found」 도 「*PART_COMPOSITE」 도 없다
  O-2 ★파트를 적지 않은 elform 은 그 파트를 두고 [WARN] 이 키워드를 말하며 맨 *PART 는 바꾼다. quad8 · hex20 은 섹션을 못 바꾸므로 예전처럼 rc 1 이고 이제 제 키워드로 말한다
  O-3 ★extract_surface(assemble · 단독)의 새 셸 파트가 원천의 MID 를 받는다
  O-4 ★iga 의 재질이 원천의 *MAT 그대로다 — *PART 가 인클루드에 있어도
  O-5 ★파트를 적지 않은 formstrain 도 건너뛴 파트를 말한다

usage: test_option_part_cards.py <KooRemapper 바이너리>
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import Case, Deck, Grid, deck, elform, rows, step, warned  # noqa: E402

CARD = {"*PART_CONTACT": [("c", "0.1", "0.1", "0.0", "0.0", "0.0")],
        "*PART_INERTIA": [("c", "0.0", "0.0", "0.0", "1.0", 0), ("c",) + ("1.0",) * 6, ("c",) + ("0.0",) * 6]}


def make(kw, solid, extra=()):
    g, els = Grid(), []
    for p in (1, 2):
        for i in range(2):
            els += rows(len(els) + 1, p, g.hexa(i, 0, 3 * p) if solid else g.quad(i, 0, 3 * p))
    sec = [x for s in (1, 2) for x in (["*SECTION_SOLID", ("c", s, 1)] if solid else ["*SECTION_SHELL", ("c", s, 16, "1.0", 3), ("c",) + ("0.4",) * 4])]
    part = [kw, "c", ("c", 2, 2, 7)] + CARD.get(kw, [])
    return deck(["*PART", "a", ("c", 1, 1, 7)] + (["*INCLUDE", "p.k"] if extra else part) + sec + ["*MAT_ELASTIC", ("c", 7, "1.0e-9", "1234.0", "0.3")] +
                ["*ELEMENT_SOLID" if solid else "*ELEMENT_SHELL"] + els, g)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    c = Case(sys.argv[1], "option_part")
    form = step("formstrain", 2, radius=5.0, bend_axis="x", bend_center=1.0, yield_stress=200, hardening_modulus=500)
    for kw in CARD:
        bad, keep = [], []
        for solid, ops in ((False, (elform(2, 2), step("quad8", 2), form)), (True, (elform(2, 2), step("hex20", 2)))):
            c.put("m.k", make(kw, solid))
            for op in ops:
                rc, log, d = c.op("m.k", op)
                err = " ".join(l for l in log.splitlines() if "[ERROR]" in l)
                if rc != 1 or d is not None or kw not in err or "not found" in err or "*PART_COMPOSITE" in err:
                    bad.append((op.split("\n")[0], rc, err[:300]))
            before = Deck(c.path("m.k"))
            for op, ef in ((elform(2, 0), 2), (step("hex20" if solid else "quad8", 0), 23)):
                rc, log, d = c.op("m.k", op)
                if ef == 23:
                    good = rc == 1 and d is None and kw in log and "*PART_COMPOSITE" not in log
                else:
                    good = rc == 0 and d.elform(1) == ef and d.elform(2) == before.elform(2) and d.of(2) == before.of(2) and warned(log, "PID 2", kw)
                if not good:
                    keep.append((op.split("\n")[0], rc, d and d.secs, log[-300:]))
        c.check("O-1 ★%s 파트를 적은 다섯 단계 — rc 1 · 산출 없음 · 제 키워드로 말한다" % kw, not bad, bad[:3])
        c.check("O-2 ★%s — 파트를 적지 않은 elform 은 그 파트를 두고 [WARN] · quad8 · hex20 은 rc 1 · 제 키워드로" % kw, not keep, keep[:2])
        c.put("m.k", make(kw, True))
        rc, log, d = c.op("m.k", step("extract_surface", 2, face="top", output_pid=9, thickness=0.1))
        rc2, log2 = c.run("extract-surface", "m.k", "s.k", "--face", "top", "--thickness", "0.1", "--output-pid", "9", "--pid", "2")
        mids = [x.parts.get(9, ("", 0, 0))[2] if x else None for x in (d, Deck(c.path("s.k")) if rc2 == 0 else None)]
        c.check("O-3 ★%s 에서 뽑은 셸 파트의 MID — assemble · 단독 모두 7" % kw, rc == rc2 == 0 and mids == [7, 7], (rc, rc2, mids, log[-200:], log2[-200:]))
        c.put("m.k", make(kw, False))
        plain = c.op("m.k", "  - type: formstrain\n")
        c.put("m.k", make(kw, False).replace("*MAT_ELASTIC\n%10d%10s%10s%10s\n" % (7, "1.0e-9", "1234.0", "0.3"), "*MAT_024\n%10d%10s%10s%10s%10s\n\n\n\n" % (7, "1.0e-9", "1234.0", "0.3", "20.0")))
        rc, log, _ = c.op("m.k", "  - type: formstrain\n")
        c.check("O-5 ★%s — 파트를 적지 않은 formstrain 이 건너뛴 셸 파트를 [WARN] 으로 말한다(항복 응력이 없는 재질이면 말하지 않는다)" % kw,
                rc == plain[0] == 0 and warned(log, "PID 2", kw) and not warned(plain[1], "PID 2", kw), (rc, log[-300:], plain[1][-200:]))
    for tag, text in [(kw, make(kw, True)) for kw in CARD] + [("인클루드의 *PART", make("*PART", True, ("p",)))]:
        c.put("m.k", text)
        c.put("p.k", deck(["*PART", "c", ("c", 2, 2, 7)], []))
        for f in os.listdir(c.d):
            if "_iga_" in f:
                os.remove(c.path(f))
        rc, log, _ = c.op("m.k", "  - type: iga\n    targets:\n      - target_pid: 2\n        element_size: 0.5\n")
        out = [open(c.path(f), encoding="utf-8").read() for f in os.listdir(c.d) if "_iga_" in f]
        c.check("O-4 ★iga · %s — 재질 카드에 원천의 E(1234)가 있다" % tag, rc == 0 and out and "1234" in out[0].split("*MAT", 1)[-1][:300], (rc, out and out[0].split("*MAT", 1)[-1][:200], log[-300:]))
    return c.done()


if __name__ == "__main__":
    sys.exit(main())
