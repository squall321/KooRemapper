#!/usr/bin/env python3
# matswap 번들이 덱의 머리(*KEYWORD · *TITLE)와 *END 를 지녀도 맨 번들과 같은 산출을 내는지 보는 회귀 — 진입 셋(YAML · 옛 자리 인자 · assemble)
"""matswap 번들의 머리와 끝(2026-12-26).

  번들은 흔히 온전한 덱 파일이다. 예전엔 `*KEYWORD`(_ID · _JOBID 는 그 줄까지) · `*TITLE` 묶음 · `*END` 뒤의 카드가 모두 산출 덱 가운데에 들어갔고(rc 0), LONG=Y 번들은
  표준 덱 가운데에 20 칸 카드를 적었다.
  H  머리의 꼴마다 — 맨 번들과 산출이 같다(주석 줄은 빼고 견준다) · 모델의 칸 폭 셋
  E  첫 *END 뒤 — 쓰지 않는다(LS-DYNA 도 거기서 읽기를 멈춘다) · [WARN] 한 줄이 키워드 수를 말한다
  L  LONG=Y 번들 — rc 1 · 산출 없음 · 까닭
  K  번호를 글자로 적은 번들 곡선 — 덱에 같은 번호(곡선 · 표)가 있으면 [WARN] 이 그 번호를 말한다
  X  동봉한 번들(examples/matswap/rubber.k) — 머리를 붙여도 같다
사용: python3 -B tools/regress/test_matswap_bundle_head.py <KooRemapper 바이너리>
"""
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from elem_decks import FMTS, STEEL, Case, Grid, deck, rows, warned  # noqa: E402

BODY = "*MAT_ELASTIC\n%10d%10s%10s%10s\n" % (1, "1.0E-9", "1234.0", "0.45")
HEADS = (("*KEYWORD", "*KEYWORD\n"), ("주석 · *KEYWORD · 주석", "$ made by x\n*KEYWORD\n$ note\n"), ("*KEYWORD 뒤에 *TITLE", "*KEYWORD\n*TITLE\nmy rubber\n"),
         ("*TITLE 에 주석 줄", "*KEYWORD\n*TITLE\n$# title\nmy rubber\n"), ("*KEYWORD_ID", "*KEYWORD_ID\nproj  run1\n"), ("*KEYWORD_JOBID", "*KEYWORD_JOBID\njob7\n"), ("I10=Y", "*KEYWORD I10=Y\n"))
CURVE = "*DEFINE_CURVE\n%10d\n%20s%20s\n%20s%20s\n" % (77, 0.0, 0.0, 1.0, 1.0)


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    c = Case(sys.argv[1], "mwhead")
    g = Grid()
    els = rows(1, 1, g.hexa(0, 0, 0)) + rows(2, 2, g.hexa(0, 0, 1))
    cards = ["*PART", "a", ("c", 1, 1, 1), "*PART", "b", ("c", 2, 1, 1), "*SECTION_SOLID", ("c", 1, 1)] + STEEL + ["*ELEMENT_SOLID"] + els

    def go(way, bundle, model="m.k"):
        """(rc, 글, 산출의 줄 — 주석은 빼고 · 없으면 None)"""
        c.put("r.k", bundle)
        if os.path.exists(c.path("out.k")):
            os.remove(c.path("out.k"))
        if way == "옛 자리 인자":
            rc, log = c.run("matswap", model, "r.k", 1, "out.k")
        else:
            one = way == "YAML"
            c.put("s.yaml", "model: %s\noutput: out.k\nswaps:\n  - pid: 1\n    bundle: r.k\n" % model if one else "base_model: %s\noutput: out\noperations:\n  - type: matswap\n    pid: 1\n    bundle: r.k\n" % model)
            rc, log = c.run("matswap" if one else "assemble", "s.yaml")
        made = os.path.exists(c.path("out.k"))
        return rc, log, [l for l in open(c.path("out.k"), encoding="utf-8").read().splitlines() if l[:1] != "$"] if made else None

    WAYS = ("YAML", "옛 자리 인자", "assemble")
    try:
        for fmt in FMTS:
            c.put("m.k", deck(cards, g, fmt))
            for way in WAYS:
                rc, log, want = go(way, BODY)
                c.check("H %s · %s — 맨 번들: 새 재질이 들어간다" % (fmt, way), rc == 0 and want and sum("1234" in l for l in want) == 1, (rc, log[-300:]))
                bad = []
                for name, head in HEADS:
                    for tail in ("", "*END\n"):
                        r = go(way, head + BODY + tail)
                        if r[0] != 0 or r[2] != want or "[WARN]" in r[1] and "[WARN]" not in log:
                            bad.append((name, repr(tail), r[0], [l for l in r[2] or [] if l not in want][:4], r[1][-150:] if r[2] == want else ""))
                c.check("★H %s · %s — 머리의 꼴 %d 가지 · *END 가 있고 없고 — 맨 번들과 산출이 같다" % (fmt, way, len(HEADS)), not bad, bad[:3])

        c.put("m.k", deck(cards, g))
        for way in WAYS:
            want = go(way, BODY)[2]
            rc, log, got = go(way, "*KEYWORD\n" + BODY + "*END\n" + CURVE + "*SECTION_SHELL\n" + "\n")
            c.check("★E %s — 첫 *END 뒤의 카드는 쓰지 않고 [WARN] 이 키워드 둘이라고 말한다" % way, rc == 0 and got == want and warned(log, "[matswap]", "첫 *END 뒤 키워드 2 개"), (rc, [l for l in got or [] if l not in want][:4], log[-300:]))
            rc, log, got = go(way, "*KEYWORD\n" + BODY + "*END\n\n$ 끝\n손으로 적은 메모\n")
            c.check("E %s — *END 뒤가 글뿐이면 말이 없다" % way, rc == 0 and got == want and not warned(log, "*END"), (rc, log[-300:]))
            rc, log, got = go(way, "*KEYWORD LONG=Y\n*MAT_ELASTIC\n%20d%20s%20s%20s\n*END\n" % (1, "1.0E-9", "1234.0", "0.45"))
            c.check("★L %s — LONG=Y 번들은 rc 1 · 산출 없음 · 파일과 까닭을 말한다" % way, rc == 1 and got is None and "r.k" in log and "LONG=Y" in log, (rc, got is None, log[-300:]))
            rc, log, got = go(way, "*KEYWORD LONG=S\n" + BODY)
            c.check("L %s — LONG=S(표준 폭)는 맨 번들과 같다" % way, rc == 0 and got == want, (rc, log[-300:]))

        # K 번호를 글자로 적은 번들 곡선 — 덱에 같은 번호가 있으면 둘 다 남으니 말한다(전엔 말이 없었다 · LS-DYNA 는 겹친 번호로 멈춘다)
        for own, hit in ((77, True), (78, False)):
            for card in ("*DEFINE_CURVE", "*DEFINE_TABLE"):
                c.put("k.k", deck(cards + [card, ("c", own)] + ([("c", 0.0, 0.0), ("c", 1.0, 1.0)] if card == "*DEFINE_CURVE" else [("c", 0.0)]), g))
                for way in WAYS:
                    rc, log, got = go(way, BODY + CURVE, "k.k")
                    c.check("★K %s · 덱의 %s %d — %s" % (way, card, own, "번호를 말한다" if hit else "말이 없다"), rc == 0 and got and bool(warned(log, "[matswap]", "덱에 이미 있다", " 77 ")) == hit, (rc, log[-300:]))

        ex = open(os.path.join(HERE, "..", "..", "examples", "matswap", "rubber.k"), encoding="utf-8").read()
        c.check("X 동봉한 번들은 머리 없이 시작한다", not ex.lstrip().upper().startswith("*KEYWORD"), ex[:60])
        cube = open(os.path.join(HERE, "..", "..", "examples", "matswap", "two_cubes.k"), encoding="utf-8").read()
        c.put("cubes.k", cube)
        for way in WAYS:
            want, got = go(way, ex, "cubes.k"), go(way, "*KEYWORD\n*TITLE\nrubber\n" + ex, "cubes.k")
            c.check("★X %s — 동봉한 번들에 머리를 붙여도 산출이 같다" % way, want[0] == got[0] == 0 and want[2] and got[2] == want[2], (want[0], got[0], [l for l in got[2] or [] if l not in (want[2] or [])][:4], got[1][-200:]))
    finally:
        rc = c.done()
    return rc


if __name__ == "__main__":
    sys.exit(main())
