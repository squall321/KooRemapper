#!/usr/bin/env python3
# *KEYWORD 줄이 없는 인클루드를 op 마다 주 덱의 칸 폭으로 읽는지 — 줄이 있는 같은 인클루드와 산출이 같은지 재는 회귀 시험
"""**머리 줄이 없는 인클루드의 칸 폭** (2026-12-26 · 다시 검토 4번).

왜 이 시험이 있나.

  LS-DYNA 는 `*KEYWORD` 줄이 없는 인클루드를 주 덱의 폭으로 읽는다(LONG=Y 면 스무 칸). 덱 전체의 번호를 세는 op 여럿은 그런 파일을 열 칸으로 읽어 번호를 0 이나 빈 칸으로 보았다 —
  새로 낸 재질 · 섹션 · 세트 번호가 인클루드의 것과 겹치거나(rc 0 — 솔버는 같은 번호 둘에 멈춘다), 인클루드의 파트가 쓰는 재질을 지웠다. 같은 인클루드에 `*KEYWORD LONG=Y` 줄만 더하면 맞았다.

무엇을 보나(★ 는 옛 바이너리에서 빨갛다)
  W-1 ★LONG=Y 주 덱 — 머리 줄이 없는 인클루드의 산출이 `*KEYWORD LONG=Y` 를 단 인클루드의 산출과 같다(op 마다)
  W-2 그 산출의 새 번호가 인클루드의 번호와 겹치지 않는다
  W-3 I10=Y 주 덱 — 머리 줄이 없는 인클루드의 요소 번호(열 칸)를 센다
  W-4 제 머리 줄을 단 인클루드는 그 폭으로 읽는다(주 덱이 LONG 이고 인클루드가 표준이어도) · 표준 덱은 전과 같다
  W-5 ★info --strict 도 그렇다 — 표준 덱이 끌어온 LONG 인클루드의 섹션 · 재질을 찾고, 정말 없는 재질은 그대로 막는다
  W-6 ★iga 가 IGA 파일에 베끼는 인클루드의 재질 — 줄이 그 파일에서 읽힐 폭과 같으면 키워드에 부호가 없고, 다르면 `-` 하나만 붙는다(훑으려고 단 부호를 싣지 않는다)

usage: test_include_width_inherit.py <KooRemapper 바이너리>
"""
import os
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import FMTS, STEEL, Case, Grid, deck, rows  # noqa: E402
from test_part_card_left_align import BUNDLE  # noqa: E402
from test_stacked_material_refusal import CC  # noqa: E402


def main_deck(fmt):
    """파트 1(6 x 3 x 1 육면체) · 파트 2 — 재질은 STEEL 하나를 나눠 쓴다"""
    g, els = Grid(), []
    for i in range(6):
        for j in range(3):
            els += rows(len(els) + 1, 1, g.hexa(i * 0.5, j * 0.5, 0, 0.5, 0.5, 0.5))
    els = [e for e in els]
    els += rows(100, 2, g.hexa(0, 0, 3))
    return deck(["*INCLUDE", "inc.k", "*PART", "p1", ("c", 1, 1, 1, 0, 0), "*PART", "p2", ("c", 2, 1, 1, 0, 0), "*SECTION_SOLID", ("c", 1, 1)] + STEEL + ["*ELEMENT_SOLID"] + els, g, fmt)


def include(fmt, header, eid=9001):
    """파트 50 의 재질 40 · 섹션 30 · 시간꼴 20 · 세트 60 — 다 새로 낼 번호보다 크다"""
    pts = [(9001 + i, (20 + (i % 4 in (1, 2)), i % 4 // 2, i // 4)) for i in range(8)]
    t = deck(["*PART", "p50", ("c", 50, 30, 40, 0, 20), "*SECTION_SOLID", ("c", 30, 1), "*MAT_ELASTIC", ("c", 40, "7.85e-9", "2000.0", "0.3"), "*HOURGLASS", ("c", 20, 4, "0.05"),
              "*EOS_GRUNEISEN", ("c", 15, 1, 1), ("c", 1), "*SET_PART_LIST", ("c", 60), ("c", 50), "*DEFINE_CURVE", ("c", 70), "%20s%20s" % (0, 1), "%20s%20s" % (1, 1), "*ELEMENT_SOLID"] +
             rows(eid, 50, [n for n, _ in pts]), pts, fmt)
    return t if header else t.split("\n", 1)[1]


def new_ids(text, w):
    """산출에 정의된 (종류, 번호) — 재질 · 섹션 · 시간꼴 · 상태식 · 세트"""
    out, L = [], [l for l in text.split("\n") if not l.startswith("$")]
    for i, l in enumerate(L):
        m = re.match(r"\*(MAT_(?!ADD|THERMAL)|SECTION|HOURGLASS|EOS|SET_PART|DEFINE_CURVE)", l)
        if m:
            c = L[i + 1 + ("_TITLE" in l.split()[0])]
            out.append((m.group(1)[:4], int(float((c.split(",")[0] if "," in c else c[:w]) or 0))))
    return out


OPS = {
    "matswap · 단독": ("model: m.k\noutput: o.k\nswaps:\n  - bundle: b.k\n    pid: 1\n", ("matswap", "c.yaml")),
    "matswap · assemble": ("base_model: m.k\noutput: o\noperations:\n  - type: matswap\n    bundle: b.k\n    pid: 1\n", ("assemble", "c.yaml")),
    "matswap · 자리 인자": ("", ("matswap", "m.k", "b.k", "1", "o.k")),
    "matdb · 단독": ("model: m.k\noutput: o.k\nmat_type: MAT_ELASTIC\nthermal: true\nmaterials:\n  - match_part: p1\n    match: Glass\n", ("matdb", "c.yaml")),
    "matdb · assemble": ("base_model: m.k\noutput: o\noperations:\n  - type: matdb\n    mat_type: MAT_ELASTIC\n    thermal: true\n    materials:\n      - match_part: p1\n        match: Glass\n", ("assemble", "c.yaml")),
    "ale · 단독": ("model: m.k\noutput: o.k\nale_parts:\n  - pid: 1\n    material: air\n", ("ale", "c.yaml")),
    "cclip": (CC, ("cclip", "c.yaml")),
    "contact · 단독": ("model: m.k\noutput: o.k\ncontacts:\n  - action: create\n    type: auto\n    slave: { pids: [1, 2] }\n    master: { pids: [2] }\n", ("contact", "c.yaml")),
    "contact · assemble": ("base_model: m.k\noutput: o\noperations:\n  - type: contact\n    actions:\n      - action: create\n        type: auto\n        slave: { pids: [1, 2] }\n        master: { pids: [2] }\n", ("assemble", "c.yaml")),
    "extract-surface": ("", ("extract-surface", "m.k", "o.k", "--face", "top", "--thickness", "0.1", "--output-pid", "90")),
}
I10 = {   # 요소 · 절점을 더하는 assemble op 은 LONG=Y 덱을 받지 않는다 — 인클루드의 요소 번호를 I10=Y 로 잰다
    "extract-surface": OPS["extract-surface"],
    "extract_surface · assemble": ("base_model: m.k\noutput: o\noperations:\n  - type: extract_surface\n    target_pid: 1\n    face: top\n    thickness: 0.1\n    output_pid: 90\n", ("assemble", "c.yaml")),
    "refine · assemble": ("base_model: m.k\noutput: o\noperations:\n  - type: refine\n    target_pid: 1\n    ratio: 2\n", ("assemble", "c.yaml")),
}


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    c = Case(sys.argv[1], "incwidth")
    c.put("b.k", BUNDLE)

    def go(op, text, inc, OPS=OPS):
        for f in ("o.k",):
            if os.path.exists(c.path(f)):
                os.remove(c.path(f))
        c.put("m.k", text)
        c.put("inc.k", inc)
        c.put("c.yaml", OPS[op][0])
        rc, log = c.run(*OPS[op][1])
        o = open(c.path("o.k"), encoding="utf-8").read() if os.path.exists(c.path("o.k")) else None
        return rc, log, o and "\n".join(l for l in o.split("\n") if "Date" not in l)

    RED = ("matswap · 자리 인자", "matdb · 단독", "ale · 단독", "extract-surface")   # 옛 바이너리가 열 칸으로 읽던 op(나머지는 전에도 맞았다)
    for op in OPS:
        bare, head = go(op, main_deck("LONG"), include("LONG", False)), go(op, main_deck("LONG"), include("LONG", True))
        c.check("W-1 %s%s · LONG=Y — 머리 줄이 없어도 산출이 같다" % ("★" if op in RED else "", op), bare[0] == head[0] == 0 and bare[2] and bare[2] == head[2],
                (bare[0], head[0], [(a, b) for a, b in zip((bare[2] or "").split("\n"), (head[2] or "").split("\n")) if a != b][:4], bare[1][-300:]))
        ids = new_ids(bare[2] or "", 20) + new_ids("\n".join(include("LONG", True).split("\n")), 20)
        c.check("W-2 %s · LONG=Y — 새 번호가 인클루드의 번호와 겹치지 않는다" % op, len(ids) == len(set(ids)), sorted(x for x in set(ids) if ids.count(x) > 1))
        std = go(op, main_deck("표준"), include("표준", False)), go(op, main_deck("표준"), include("표준", True))
        c.check("W-4 %s · 표준 덱 — 머리 줄이 있든 없든 같다" % op, std[0][0] == std[1][0] == 0 and std[0][2] and std[0][2] == std[1][2], (std[0][0], std[1][0], std[0][1][-300:]))
        own = go(op, main_deck("LONG"), include("표준", True))
        c.check("W-4 %s · LONG=Y 덱 + 표준 머리 줄을 단 인클루드 — 그 폭으로 읽는다(LONG 인클루드와 같은 산출)" % op, own[0] == 0 and own[2] == head[2],
                (own[0], [(a, b) for a, b in zip((own[2] or "").split("\n"), (head[2] or "").split("\n")) if a != b][:4], own[1][-300:]))
    for op in I10:
        got = [go(op, main_deck("I10"), include("I10", h, 1200000001), I10) for h in (False, True)]
        c.check("W-3 %s · I10=Y — 인클루드의 요소 번호 1200000001 을 열 칸으로 센다" % op, got[0][0] == got[1][0] == 0 and got[0][2] and got[0][2] == got[1][2],
                (got[0][0], got[1][0], got[0][1][-300:], [(a, b) for a, b in zip((got[0][2] or "").split("\n"), (got[1][2] or "").split("\n")) if a != b][:4]))
    c.put("m.k", main_deck("표준"))
    c.put("inc.k", include("LONG", True))
    rc, log = c.run("info", "m.k", "--strict")
    c.check("W-5 ★info --strict — 표준 덱 + LONG 머리 줄을 단 인클루드의 정의를 찾는다(rc 0)", rc == 0 and "정의되지 않" not in log, (rc, log[-300:]))
    c.put("inc.k", include("LONG", True).replace("%20d%20d%20d" % (50, 30, 40), "%20d%20d%20d" % (50, 30, 77)))
    rc, log = c.run("info", "m.k", "--strict")
    c.check("W-5 ★info --strict — 그 인클루드의 정말 없는 재질 77 하나만 막는다(rc 1)", rc == 1 and "재질 77" in log and "섹션 30" not in log, (rc, log[-300:]))
    for fmt, header, want, w in (("LONG", False, "*MAT_ELASTIC", 20), ("LONG", True, "*MAT_ELASTIC", 20), ("표준", True, "*MAT_ELASTIC-", 10)):
        c.put("m.k", main_deck("LONG").replace("%20d%20d%20d" % (1, 1, 1), "%20d%20d%20d" % (1, 1, 40), 1))
        c.put("inc.k", include(fmt, header))
        c.put("c.yaml", "base_model: m.k\noutput: ig\noperations:\n  - type: iga\n    targets:\n      - target_pid: 1\n        element_size: 1.0\n")
        rc, log = c.run("assemble", "c.yaml")
        L = open(c.path("ig_iga_p1.k"), encoding="utf-8").read().split("\n") if os.path.exists(c.path("ig_iga_p1.k")) else []
        at = next((i for i, l in enumerate(L) if l.startswith("*MAT_")), None)
        row = next(l for l in L[at + 1:] if not l.startswith("$")) if at is not None else ""
        c.check("W-6 %siga · LONG=Y 덱 + %s 인클루드(머리 줄 %s) — 베낀 재질의 키워드가 `%s` 이고 E 2000 이 제 칸에 있다" % ("" if header else "★", fmt, "있음" if header else "없음", want),
                rc == 0 and at is not None and L[at] == want and row[2 * w:3 * w].strip() == "2000.0", (rc, at is not None and L[at:at + 3], log[-300:]))
    return c.done()


if __name__ == "__main__":
    sys.exit(main())
