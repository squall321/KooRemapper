#!/usr/bin/env python3
# info 가 번호를 `&변수` · `<식>` 으로 적은 재질 · 섹션도 정의로 세는지 — 없는 번호는 그대로 말한다
"""`info --strict` 의 파트 → 섹션 · 재질 판정은 카드 첫 칸의 수만 정의로 모았다. 번호를 `&m` 으로 적은 재질을 쓰는 파트를 「재질 1 이 정의되지 않았습니다」 라며 rc 1 로
막았다(LS-DYNA 는 *PARAMETER 의 값으로 읽는다). 이제 값으로도 센다.

usage: test_info_parameter_ids.py <KooRemapper 바이너리>
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import FMTS, Case, Grid, deck, rows  # noqa: E402

G = Grid()
CUBE = rows(1, 1, G.hexa(0, 0, 0))
# 이름 → (카드의 줄, 그 파트가 정의를 못 찾을 때의 글)
KINDS = {
    "재질": (["*MAT_ELASTIC", ("c", "@", "7.85e-9", "210000.0", "0.3")], "재질 7 이 정의되지 않았습니다"),
    "재질 _TITLE": (["*MAT_ELASTIC_TITLE", "steel", ("c", "@", "7.85e-9", "210000.0", "0.3")], "재질 7 이 정의되지 않았습니다"),
    "섹션": (["*SECTION_SOLID", ("c", "@", 1)], "섹션 7 이 정의되지 않았습니다"),
    "섹션 _TITLE": (["*SECTION_SOLID_TITLE", "solid", ("c", "@", 1)], "섹션 7 이 정의되지 않았습니다"),
    "열 재질": (["*MAT_THERMAL_ISOTROPIC", ("c", "@", 0), ("c", "460.0", "50.0")], "열 재질(TMID) 7 이 정의되지 않았습니다"),
}
FORMS = {"&변수": "&v", "<식>": "<v+0>", "실수 식": "<1.*v>"}


def param(value, fmt):
    w = 20 if fmt == "LONG" else 10
    return ["*PARAMETER", ("%-" + str(w) + "s%" + str(w) + "d") % ("I v", value)]


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    t = Case(sys.argv[1], "info_par")

    def model(kind, fmt, cell, cards=True):
        """번호 7 을 cell 로 적은 카드 하나와, 그 번호를 쓰는 파트"""
        body, _ = KINDS[kind]
        sec, mid, tmid = (7 if kind.startswith("섹션") else 1), (7 if kind.startswith("재질") else 1), (7 if kind == "열 재질" else 0)
        L = ["*ELEMENT_SOLID", *CUBE, "*PART", "p", ("c", 1, sec, mid, 0, 0, 0, 0, tmid)]
        if sec == 1:
            L += ["*SECTION_SOLID", ("c", 1, 1)]
        if mid == 1:
            L += ["*MAT_ELASTIC", ("c", 1, "7.85e-9", "210000.0", "0.3")]
        card = [c if isinstance(c, str) else tuple(cell if v == "@" else v for v in c) for c in body]
        return deck(L + (card if cards else []), G, fmt), deck(card, [], fmt).replace("*NODE\n", "")

    def info(text, inc=None):
        t.put("m.k", text)
        if inc:
            t.put("inc.k", inc)
        rc, log = t.run("info", "m.k", "--strict")
        return rc, "정의되지 않았습니다" in log, log

    def with_param(text, value, fmt, after=False):
        head, rest = text.split("\n", 1)
        p = "\n".join(param(value, fmt)) + "\n"
        return head + "\n" + (rest.replace("*END", p + "*END") if after else p + rest)

    for kind, (_, why) in KINDS.items():
        strict = kind != "열 재질"                                   # 없는 TMID 는 단정하지 않는다(의심 줄 · rc 0)
        for fmt in FMTS:
            rc, said, log = info(model(kind, fmt, 7)[0])
            t.check("%s · %s — 수로 적은 번호(견줄 것)" % (kind, fmt), rc == 0 and not said, log[-400:])
            for form, cell in FORMS.items():
                rc, said, log = info(with_param(model(kind, fmt, cell)[0], 7, fmt))
                t.check("%s · %s — %s 로 적은 번호도 정의다" % (kind, fmt, form), rc == 0 and not said, [l for l in log.splitlines() if "정의되지" in l])
            rc, said, log = info(with_param(model(kind, fmt, "&v")[0], 8, fmt))
            t.check("%s · %s — 값이 다른 번호면 여전히 말한다" % (kind, fmt), rc == int(strict) and why in log, (rc, log[-400:]))
        rc, said, log = info(with_param(model(kind, "표준", "&v")[0], 7, "표준", after=True))
        t.check("%s — 변수의 정의가 카드 뒤에 있어도" % kind, rc == 0 and not said, [l for l in log.splitlines() if "정의되지" in l])
        main_deck, card = model(kind, "표준", "&v", cards=False)
        head, rest = main_deck.split("\n", 1)
        for where, m, i in (("카드와 정의가 인클루드에", main_deck, with_param(card, 7, "표준")), ("카드는 인클루드 · 정의는 주 덱에", with_param(main_deck, 7, "표준"), card)):
            h, r = m.split("\n", 1)
            rc, said, log = info(h + "\n*INCLUDE\ninc.k\n" + r, i)
            t.check("%s — %s" % (kind, where), rc == 0 and not said, [l for l in log.splitlines() if "정의되지" in l])
        rc, said, log = info(model(kind, "표준", 8)[0])
        t.check("%s — 수로 적은 다른 번호면 여전히 말한다" % kind, rc == int(strict) and why in log, (rc, log[-400:]))
    return t.done()


if __name__ == "__main__":
    sys.exit(main())
