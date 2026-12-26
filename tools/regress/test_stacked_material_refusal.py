#!/usr/bin/env python3
# 묶음의 카드 수를 모르는 재질 블록에 재질이 쌓였을 때 matswap · matdb · cclip 이 남의 재질을 잃지 않는지 산출로 재는 회귀 시험
"""**가르지 못하는 재질 묶음** (2026-12-26 · 다시 검토 2번).

왜 이 시험이 있나.

  한 키워드 아래 재질 여럿을 쌓은 블록에서 묶음 한 벌의 카드 수를 모르면(이 표에 없는 재질 꼴) 옛 재질을 지울 때 블록 끝까지 지웠다. 다른 파트가 쓰는 재질까지 사라진 덱이
  rc 0 으로 나갔다. matdb 는 그 블록에 든 재질을 아예 보지 못해 규칙이 가리킨 파트를 말없이 건너뛰었다.

무엇을 보나(★ 는 옛 바이너리에서 빨갛다)
  U-1 ★matswap(단독 · assemble · 자리 인자) — 다른 파트가 쓰는 재질이 같이 지워질 자리면 rc 1 이고 산출이 없다. 그 번호와 「제 키워드로」 를 말한다
  U-2 ★matdb — 같다 · ★규칙이 가리킨 파트의 재질이 가르지 못한 자리에 있으면 rc 1
  U-3 ★cclip — 클립의 옛 재질을 지울 때도 같다
  U-4 거짓 거절이 없다 — 쌓인 재질을 아무도 쓰지 않거나, 같이 바꾸거나, 다른 데에도 정의돼 있으면 rc 0 · 그 재질의 둘째 카드가 우연히 같은 수로 시작해도 rc 0
  U-5 재질마다 제 키워드로 떼면 그대로 돈다
  U-6 ★쉼표로 쌓은 *MAT_ELASTIC — 산출이 나오면 다른 파트의 재질이 그대로 있고, 못 가르면 rc 1 이다(말없이 잃지 않는다)

usage: test_stacked_material_refusal.py <KooRemapper 바이너리>
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import Case, Grid, deck, rows  # noqa: E402
from test_part_card_left_align import BUNDLE, ids  # noqa: E402

RUBBER = ["*MAT_BLATZ-KO_RUBBER", ("c", 1, "1.0e-9", "5.0"), ("c", 2, "1.1e-9", "6.0")]                    # 카드 하나짜리를 둘 쌓았다 — 카드 수 표에 없는 꼴
APART = ["*MAT_BLATZ-KO_RUBBER", ("c", 1, "1.0e-9", "5.0"), "*MAT_BLATZ-KO_RUBBER", ("c", 2, "1.1e-9", "6.0")]
JC = ["*MAT_JOHNSON_COOK", ("c", 1, "7.8e-9", "8.0e4", "2.1e5", "0.3"), ("c", 2, "300.0", "0.26", "0.014", "1.03"), ("c", "4.5e8", "0.0", "0.0"), ("c", 0, 0),
      "*MAT_ELASTIC", ("c", 2, "1.0e-9", "1000.0", "0.3")]                                                    # 둘째 카드가 2 로 시작한다
COMMA = ["*MAT_ELASTIC", "1,1.0e-9,1000.0,0.3", "2,1.0e-9,2000.0,0.3"]
CC = """model: m.k
output: o
mode: analytic
attach: none
stress_output: embed
free_output: false
calibration:
  point: {deflection: 0.15, force: 1.2}
  tolerance: 0.05
clips:
  - pid: 1
    overtravel: 0.15
"""


def body(mats, mids=(1, 2)):
    g, els = Grid(), []
    for i in range(6):
        for j in range(3):
            els += rows(len(els) + 1, 1, g.hexa(i * 0.5, j * 0.5, 0, 0.5, 0.5, 0.5))
    els += rows(len(els) + 1, 2, g.hexa(0, 0, 3))
    return deck(["*PART", "p1", ("c", 1, 1, mids[0], 0, 0), "*PART", "p2", ("c", 2, 1, mids[1], 0, 0), "*SECTION_SOLID", ("c", 1, 1)] + mats + ["*ELEMENT_SOLID"] + els, g)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    c = Case(sys.argv[1], "stacked_refusal")
    c.put("b.k", BUNDLE)
    SW = lambda sel: {"matswap 단독": ("model: m.k\noutput: o.k\nswaps:\n  - bundle: b.k\n    %s\n" % sel, ("matswap", "c.yaml")),
                      "matswap assemble": ("base_model: m.k\noutput: o\noperations:\n  - type: matswap\n    bundle: b.k\n    %s\n" % sel, ("assemble", "c.yaml")),
                      "matswap 자리 인자": ("", ("matswap", "m.k", "b.k", sel.split(": ")[1] if sel.startswith("pid") else "1", "o.k"))}
    MD = lambda rule: {"matdb 단독": ("model: m.k\noutput: o.k\nmat_type: MAT_ELASTIC\nmaterials:\n  - %s\n    match: Glass\n" % rule, ("matdb", "c.yaml")),
                       "matdb assemble": ("base_model: m.k\noutput: o\noperations:\n  - type: matdb\n    mat_type: MAT_ELASTIC\n    materials:\n      - %s\n        match: Glass\n" % rule, ("assemble", "c.yaml"))}

    def go(text, cfg):
        for f in ("o.k",):
            if os.path.exists(c.path(f)):
                os.remove(c.path(f))
        c.put("m.k", text)
        c.put("c.yaml", cfg[0])
        rc, log = c.run(*cfg[1])
        return rc, log, open(c.path("o.k"), encoding="utf-8").read() if os.path.exists(c.path("o.k")) else None

    said = lambda log, mid: [l for l in log.splitlines() if "[ERROR]" in l and "MID %d" % mid in l and "제 키워드로" in l]

    def mats(o):
        return {m for k in ("*MAT_ELASTIC", "*MAT_BLATZ", "*MAT_JOHNSON") for m in ids(o, k, 10)} | {int(l.split(",")[0]) for l in o.split("\n") if l.count(",") == 3}

    def used(o):   # 파트 2 의 MID
        L = [l for l in o.split("\n") if not l.startswith("$")]
        return int(L[L.index("p2") + 1][20:30])
    for name, cfg in SW("pid: 1").items():
        rc, log, o = go(body(RUBBER), cfg)
        c.check("U-1 ★%s · pid 1 — 파트 2 의 재질 2 를 잃는 자리라 rc 1 · 산출 없음 · 번호와 할 일을 말한다" % name, rc == 1 and o is None and said(log, 2), (rc, log[-600:]))
    for name, cfg in {k: v for k, v in SW("mid: 1").items() if "자리" not in k}.items():
        rc, log, o = go(body(RUBBER), cfg)
        c.check("U-1 ★%s · mid 1 — 같다" % name, rc == 1 and o is None and said(log, 2), (rc, log[-600:]))
    for name, cfg in MD("match_part: p1").items():
        rc, log, o = go(body(RUBBER), cfg)
        c.check("U-2 ★%s · match_part p1 — 재질 1 을 갈면 재질 2 를 잃는다 · rc 1" % name, rc == 1 and o is None and said(log, 2), (rc, log[-600:]))
    AUTO = {k: (t.replace("match: Glass", "mat_type: MAT_ELASTIC"), a) for k, (t, a) in MD("match_part: p2").items()}   # 재질을 적지 않은 규칙 — 자동 맞춤
    for rule, cfgs in (("match_part p2 만", AUTO), ("mid 2", MD("mid: 2"))):
        for name, cfg in cfgs.items():
            rc, log, o = go(body(RUBBER), cfg)
            c.check("U-2 ★%s · %s — 재질 2 를 가르지 못한다고 rc 1 로 말한다(말없이 건너뛰지 않는다)" % (name, rule), rc == 1 and o is None and said(log, 2), (rc, log[-600:]))
    for name, cfg in MD("match_part: p2").items():
        rc, log, o = go(body(RUBBER), cfg)
        c.check("U-2 %s · match_part p2 + 이름 — 파트 2 만 새 재질로 옮긴다 · 쌓인 블록은 그대로라 재질 1 이 남는다" % name, rc == 0 and o and used(o) in ids(o, "*MAT_ELASTIC", 10) and used(o) != 2 and 1 in mats(o),
                (rc, log[-500:], o and (used(o), mats(o))))
    rc, log, o = go(body(["*MAT_ELASTIC", ("c", 9, "7.8e-9", "2.1e5", "0.3")], (9, 9)), (CC, ("cclip", "c.yaml")))
    if c.check("U-3 (견줄 것) cclip 이 이 덱의 클립을 다시 짓는다", rc == 0 and o, (rc, log[-500:])):
        rc, log, o = go(body(["*MAT_BLATZ-KO_RUBBER", ("c", 1, "7.8e-9", "2.1e5"), ("c", 2, "1.1e-9", "6.0")]), (CC + "    material: {E: 210000.0, nu: 0.3, rho: 7.8e-9}\n", ("cclip", "c.yaml")))
        c.check("U-3 ★cclip — 클립의 재질 1 을 지우면 재질 2 를 잃는다 · 말없이 잃지 않는다", (rc == 1 and o is None) or (o and 2 in mats(o)), (rc, log[-600:], mats(o or "")))

    NOT = (("쌓인 재질 2 를 아무도 쓰지 않는다", RUBBER, (1, 1), "pid: 1"), ("쌓인 재질 둘을 같이 바꾼다", RUBBER, (1, 2), "swap_all: true"),
           ("재질 2 가 다른 데에도 정의돼 있다", RUBBER + ["*MAT_ELASTIC", ("c", 2, "1.0e-9", "1000.0", "0.3")], (1, 2), "pid: 1"), ("둘째 카드가 우연히 2 로 시작한다", JC, (1, 2), "pid: 1"),
           ("재질마다 제 키워드로 뗐다(U-5)", APART, (1, 2), "pid: 1"))
    for title, m, mids, sel in NOT:
        for name, cfg in SW(sel).items():
            if "자리" in name and sel.startswith("swap"):
                continue
            rc, log, o = go(body(m, mids), cfg)
            c.check("U-4 %s · %s — rc 0 이고 파트 2 의 재질이 산출에 있다" % (name, title), rc == 0 and o and used(o) in mats(o), (rc, log[-500:], o and (used(o), mats(o))))
    for name, cfg in MD("match_part: p2").items():
        rc, log, o = go(body(APART), cfg)
        c.check("U-5 %s · 재질마다 제 키워드로 떼면 파트 2 만 바뀐다" % name, rc == 0 and o and used(o) in ids(o, "*MAT_ELASTIC", 10) and 1 in ids(o, "*MAT_BLATZ", 10), (rc, log[-500:]))
    for name, cfg in list(SW("pid: 1").items()) + list(SW("mid: 1").items())[:2] + list(MD("match_part: p1").items()) + list(MD("mid: 1").items()):
        rc, log, o = go(body(COMMA), cfg)
        c.check("U-6 ★%s · 쉼표로 쌓은 *MAT_ELASTIC(%s) — 산출이면 파트 2 의 재질이 있고, 아니면 rc 1 로 말한다" % (name, "mid" if "mid: 1" in cfg[0] else "pid · 파트"),
                (rc == 0 and o and used(o) in mats(o)) or (rc == 1 and o is None and said(log, 2)), (rc, log[-500:], o and (used(o), mats(o))))
    return c.done()


if __name__ == "__main__":
    sys.exit(main())
