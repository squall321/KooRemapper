#!/usr/bin/env python3
# restack 의 새 솔리드 층이 대상 파트의 요소식을 물려받을 수 있을 때만 물려받는지 재는 회귀 시험
"""**새 층이 물려받는 요소식** (2026-12-26 · 판을 합치며 찾은 결함 A3).

왜 이 시험이 있나 — restack 은 새 층의 *SECTION_SOLID 에 대상 파트의 ELFORM 을 옮겨 적는다. 그 요소식이 무엇이든 그랬다. 사용자 정의 요소식(101 ~ 105)과 옵션 섹션(_EFG · _SPG …)은
딸린 카드가 있어야 하는데 수만 적었고, 페리다이나믹(48)은 요소마다 제 절점이 있어야 하는데 이웃과 나눠 쓰는 층에 주었고, 응집 요소식(19 ~ 22)은 보통 재질의 층에 주었다. 모두 rc 0 이고
말이 없었다. 접착층의 COHOFF · GASKETT 과 ALE 의 AET 는 버려졌다.

무엇을 보나(★ 는 옛 바이너리에서 빨갛다). 덱은 두 층짜리 육면체 파트 하나, 폭 셋(표준 · I10 · 쉼표) × 섹션 제목 있음 · 없음
  R-1 ★딸린 카드가 따라야 하는 요소식 · 페리다이나믹 — rc 1 · 산출 없음 · 요소식과 할 일을 말한다
  R-2 ★응집 요소식인데 층의 재질이 응집 재질이 아니면 rc 1 — 어느 층의 어느 재질인지 말한다. 셸 층의 재질은 묻지 않는다
  R-3 응집 재질(*MAT_COHESIVE_… · 번호 이름 · *MAT_ADD_COHESIVE 를 단 재질 · 사용자 정의 재질)의 층은 물려받는다. ★COHOFF 는 일곱째 · GASKETT 은 여덟째 칸 그대로다(Vol_I 41-84)
  R-4 ★ALE · 오일러 · 음향 — 물려주되 [WARN]. AET 는 셋째 칸 그대로
  R-5 보통 요소식은 말없이 물려준다 — 섹션 카드의 글자가 예전과 같다. 셸 층 · 두께 셸 층은 대상의 솔리드 요소식과 상관없다
  R-7 ★한 키워드 아래 쌓인 옵션 섹션(_EFG) — 둘째 벌을 쓰는 파트도 첫 벌과 같이 rc 1(2026-12-26 — 첫 벌만 보고 둘째 벌의 새 층에 맨 *SECTION_SOLID ELFORM 41 을 주었다)
  R-8 ★대상의 *PART 가 인클루드에만 있으면 쓰기 전에 rc 1 · 그 파일과 할 일을 말한다(2026-12-26 — 덱을 쓴 뒤 「가리키는 자리가 1 건」 이라고만 했다). `flatten_includes: true` 와
      `pid_refs: warn` 은 rc 0
  R-9 ★그 카드의 번호를 `&변수` · `<식>` 으로 적어도 같다(2026-12-28)
  R-6 사슬 — ★elform 1 다음의 restack 은 바뀐 요소식을 본다 · ★disconnect full 다음의 restack 은 rc 1. 두 걸음과 같은 답이다

usage: test_restack_element_form.py <KooRemapper 바이너리>
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import STEEL, Case, Grid, deck, elform, rows, warned  # noqa: E402

ELASTIC = "*MAT_ELASTIC\n         1  7.85E-09  200000.0       0.3"
PLASTIC = "*MAT_PIECEWISE_LINEAR_PLASTICITY\n         1  7.85E-09  200000.0       0.3     250.0\n\n\n"
CZM = "*MAT_COHESIVE_MIXED_MODE\n         1  1.10E-09         0       1.0    1000.0    1000.0       1.0       1.0\n       1.0      30.0      30.0      30.0"
CZM138 = CZM.replace("*MAT_COHESIVE_MIXED_MODE", "*MAT_138")
WRAPPED = ELASTIC + "\n*MAT_ADD_COHESIVE\n         1       0.0       1.0       0.1"
USER = "*MAT_USER_DEFINED_MATERIAL_MODELS\n         1  1.10E-09        43         8         4         0         3         4\n         0         0         0         0         0         0         0         0\n" + "       1.0       1.0       1.0       1.0       1.0       1.0       1.0       1.0"


def model(ef, fmt="표준", title=False, opt="", more=(), rest=()):
    """2 x 1 x 2 육면체 파트 — *SECTION_SOLID<opt> 의 Card 1 은 SECID · ef · rest(셋째 칸부터), 딸린 카드는 more"""
    g, els = Grid(), []
    for k in range(4):
        els += rows(k + 1, 1, g.hexa(k % 2, 0, k // 2))
    cards = ["*PART", "p", ("c", 1, 1, 1), "*SECTION_SOLID%s%s" % (opt, "_TITLE" if title else "")] + (["glue, 0.1 mm"] if title else [])
    return deck(cards + [("c", 1, ef) + tuple(rest)] + [("c",) + tuple(m) for m in more] + STEEL + ["*ELEMENT_SOLID"] + els, g, fmt)


def pair(opt="", fmt="표준", title=False, more=(), efs=(41, 41)):
    """위의 파트가 둘 — 섹션 1 · 2 가 한 *SECTION_SOLID<opt> 아래 쌓였다"""
    g, els = Grid(), []
    for k in range(8):
        els += rows(k + 1, k // 4 + 1, g.hexa(k % 2, 0, 10 * (k // 4) + k % 4 // 2))
    cards = ["*PART", "p", ("c", 1, 1, 1), "*PART", "q", ("c", 2, 2, 1), "*SECTION_SOLID%s%s" % (opt, "_TITLE" if title else "")]
    for s, ef in enumerate(efs, 1):
        cards += (["glue %d" % s] if title else []) + [("c", s, ef)] + [("c",) + tuple(m) for m in more]
    return deck(cards + STEEL + ["*ELEMENT_SOLID"] + els, g, fmt)


def restack(*layers, kind="solid"):
    """층 — 재질 글이거나 (종류, 재질 글)"""
    y = "  - type: restack\n    target_pid: 1\n    direction: z\n    element_type: %s\n    layers:\n" % kind
    for lay in layers:
        et, card = lay if isinstance(lay, tuple) else (None, lay)
        y += "      - thickness: %.1f\n        num_elements: 1\n%s        material_card: |\n%s" % (2.0 / len(layers), "        element_type: %s\n" % et if et else "", "".join("          %s\n" % l for l in card.split("\n")))
    return y


def sections(d):
    """새 층의 섹션 — [(키워드, Card 1 의 글)]. 원 섹션(SECID 1)은 뺀다(제목이 있는 섹션은 원 섹션뿐이다)"""
    out, kw = [], ""
    for l in d.text.splitlines():
        if l.startswith("*"):
            kw = l.split()[0]
        elif kw.startswith("*SECTION") and not kw.endswith("_TITLE") and l.strip() and l[0] != "$":
            if l.split()[0].split(",")[0] != "1":
                out.append((kw, l.rstrip()))
            kw = ""
    return out


def cells(line):
    return [line[i:i + 10].strip() for i in range(0, 80, 10)]


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    c = Case(sys.argv[1], "restack_form")
    forms = [(f, t) for f in ("표준", "I10", "쉼표") for t in (False, True)]

    def each(name, ef, words, layers=(ELASTIC, ELASTIC), wants=None, **kw):
        """폭 셋 × 제목 있음 · 없음에서 같은 답인가 — words 가 있으면 rc 1 이고 글에 그 낱말이 다 있다. 아니면 wants(산출, 글)"""
        bad = []
        for fmt, title in forms:
            c.put("m.k", model(ef, fmt, title, **kw))
            rc, log, d = c.op("m.k", restack(*layers))
            said = [l for l in log.splitlines() if "restack:" in l]
            if (rc != 1 or d is not None or not any(all(w in l for w in words) for l in said)) if words else (rc != 0 or not wants(d, log) or c.strict()):
                bad.append((fmt, title, rc, d and sections(d), " | ".join(said)[-400:] or log[-300:]))
        c.check(name, not bad, bad[:2])

    zero = [(1, 0, 0, 1), ("0.0", "0.0", "0.0", "8.0")]
    each("R-1 ★사용자 정의 요소식 101(적분점 · 재질 상수 카드) — rc 1", 101, ("ELFORM 101", "덧카드", "출력 파일을 쓰지 않았습니다"), more=zero)
    each("R-1 ★105 — rc 1", 105, ("ELFORM 105", "덧카드"), more=zero)
    each("R-1 ★페리다이나믹 48 — rc 1 이고 restack 을 먼저 하라고 말한다", 48, ("ELFORM 48", "disconnect full", "먼저"), opt="_PERI", more=[("1.01", 1)])
    each("R-1 ★*SECTION_SOLID_EFG 41 — rc 1", 41, ("*SECTION_SOLID_EFG", "덧카드"), opt="_EFG", more=[("1.1", "1.1", "1.1", 0, 0, 3, 2)])
    each("R-1 ★*SECTION_SOLID_SPG 47 — rc 1", 47, ("*SECTION_SOLID_SPG", "덧카드"), opt="_SPG", more=[("1.6", "1.6", "1.6", 0, 0, 15)])

    for ef in (19, 20, -19):
        each("R-2 ★응집 요소식 %d · 보통 재질의 층 — rc 1 이고 층 · 재질 · 할 일을 말한다" % ef, ef, ("ELFORM %d" % ef, "층 1", "*MAT_ELASTIC", "elform"))
    each("R-2 ★둘째 층만 보통 재질이면 그 층을 말한다", 19, ("층 2", "*MAT_PIECEWISE_LINEAR_PLASTICITY"), layers=(CZM, PLASTIC))
    tail = lambda ef, k, v: lambda d, log: [(kw, cells(l)[1], cells(l)[k]) for kw, l in sections(d)] == [("*SECTION_SOLID", str(ef), v)] * 2 and not warned(log, "restack")
    for tag, card in (("*MAT_COHESIVE_MIXED_MODE", CZM), ("번호 이름 *MAT_138", CZM138), ("*MAT_ADD_COHESIVE 를 단 재질", WRAPPED), ("사용자 정의 재질", USER)):
        each("R-3 %s 의 층은 응집 요소식 19 를 물려받는다" % tag, 19, None, layers=(card, card), wants=tail(19, 6, ""))
    each("R-3 ★20 의 COHOFF -0.5 는 일곱째 칸 그대로", 20, None, layers=(CZM, CZM), wants=tail(20, 6, "-0.5"), rest=("", "", "", "", "-0.5"))
    each("R-3 ★19 의 GASKETT 0.25 는 여덟째 칸 그대로", 19, None, layers=(CZM, CZM), wants=tail(19, 7, "0.25"), rest=("", "", "", "", "", "0.25"))
    each("R-3 셸 층의 재질은 묻지 않는다 — 솔리드 층은 응집 재질 · 셸 층은 탄성", 19, None, layers=(CZM, ("shell", ELASTIC)),
         wants=lambda d, log: [(kw, cells(l)[1]) for kw, l in sections(d)] == [("*SECTION_SOLID", "19"), ("*SECTION_SHELL", "2")])

    for ef, word, rest in ((11, "ALE", (5,)), (7, "ALE", (4,)), (5, "ALE", ()), (8, "음향", ())):
        each("R-4 ★%s 요소식 %d — 물려주고 [WARN]%s" % (word, ef, " · AET %d 도" % rest[0] if rest else ""), ef, None, rest=rest,
             wants=lambda d, log, ef=ef, word=word, rest=rest: [cells(l)[1:3] for _, l in sections(d)] == [[str(ef), str(rest[0]) if rest else ""]] * 2 and warned(log, "restack", word, "ELFORM %d" % ef))

    for ef in (1, 2, -1, 10, 15):
        each("R-5 보통 요소식 %d — 말없이 물려주고 섹션 카드는 두 칸이다" % ef, ef, None, wants=lambda d, log, ef=ef: [l.split() for _, l in sections(d)] == [[l.split()[0], str(ef)] for _, l in sections(d)] and
             len(sections(d)) == 2 and not warned(log, "restack"))
    for kind, sec in (("shell", "*SECTION_SHELL"), ("tshell", "*SECTION_TSHELL")):
        bad = []
        for ef, kw in ((19, {}), (101, {"more": zero}), (48, {"opt": "_PERI", "more": [("1.01", 1)]})):
            c.put("m.k", model(ef, **kw))
            rc, log, d = c.op("m.k", restack(ELASTIC, ELASTIC, kind=kind))
            if rc or [k for k, _ in sections(d)] != [sec] * 2 or warned(log, "요소식"):
                bad.append((ef, rc, d and sections(d), log[-300:]))
        c.check("R-5 %s 층은 대상이 19 · 101 · 48 이어도 짓는다" % kind, not bad, bad)

    c.put("m.k", model(19))
    (rc, log, d), (rc2, log2, d2) = c.both("m.k", elform(1), restack(ELASTIC, ELASTIC))
    c.check("R-6 elform 1 다음 restack — 두 걸음과 같고 새 층은 1", rc == rc2 == 0 and [cells(l)[1] for _, l in sections(d)] == [cells(l)[1] for _, l in sections(d2)] == ["1", "1"], (rc, rc2, log[-300:], log2[-300:]))
    c.put("m.k", model(2))
    (rc, log, d), (rc2, log2, d2) = c.both("m.k", elform(19), restack(ELASTIC, ELASTIC))
    c.check("R-6 ★elform 19 다음 restack — 두 걸음과 같이 rc 1", rc == rc2 == 1 and d is None and d2 is None and "ELFORM 19" in log and "ELFORM 19" in log2, (rc, rc2, log[-300:], log2[-300:]))
    (rc, log, d), (rc2, log2, d2) = c.both("m.k", "  - type: disconnect\n    mode: full\n    target_pid: 1\n", restack(ELASTIC, ELASTIC))
    c.check("R-6 ★disconnect full 다음 restack — 두 걸음과 같이 rc 1", rc == rc2 == 1 and d is None and d2 is None and "ELFORM 48" in log2, (rc, rc2, log[-300:], log2[-300:]))

    second = restack(ELASTIC, ELASTIC).replace("target_pid: 1", "target_pid: 2")
    bad = []
    for fmt, title in forms:
        for opt, ef, more in (("_EFG", 41, [("1.1", "1.1", "1.1", 0, 0, 3, 2)]), ("_SPG", 47, [("1.6", "1.6", "1.6", 0, 0, 15)])):
            c.put("m.k", pair(opt, fmt, title, more, (ef, ef)))
            for pid, y in ((1, restack(ELASTIC, ELASTIC)), (2, second)):
                rc, log, d = c.op("m.k", y)
                if rc != 1 or d is not None or not any("PID %d 의 섹션(SECID %d)" % (pid, pid) in l and "*SECTION_SOLID%s" % opt in l for l in log.splitlines()):
                    bad.append((fmt, title, opt, pid, rc, d and sections(d), log[-300:]))
    c.check("R-7 ★쌓인 *SECTION_SOLID_EFG · _SPG 의 첫 벌 · 둘째 벌 — 둘 다 rc 1 이고 옵션 이름을 말한다(폭 셋 · 제목)", not bad, bad[:2])
    c.put("m.k", pair(efs=(1, 2)))
    rc, log, d = c.op("m.k", second)
    c.check("R-7 쌓인 맨 *SECTION_SOLID 의 둘째 벌은 그대로 물려준다(ELFORM 2)", rc == 0 and [l.split()[1] for _, l in sections(d)][-2:] == ["2", "2"], (rc, d and sections(d), log[-300:]))

    bad = []
    for fmt in ("표준", "I10", "쉼표"):
        for head in (True, False):
            whole = pair(efs=(1, 1), fmt=fmt)
            L = whole.split("\n")
            at = L.index("q") - 1
            c.put("part.k", "\n".join(([L[0]] if head else []) + L[at:at + 3] + (["*END"] if head else [])) + "\n")
            c.put("m.k", "\n".join(L[:at] + ["*INCLUDE", "part.k"] + L[at + 3:]))
            rc, log, d = c.op("m.k", second)
            flat = c.op("m.k", second, extra="flatten_includes: true\n")
            warn = c.op("m.k", second.replace("    direction", "    pid_refs: warn\n    direction"))
            if rc != 1 or d is not None or not all(w in log for w in ("PID 2 의 *PART 카드가 인클루드", "part.k", "flatten_includes: true", "출력 파일을 쓰지 않았습니다")) or "model 로" in log or flat[0] != 0 or warn[0] != 0:
                bad.append((fmt, head, rc, d is not None, flat[0], warn[0], log[-500:]))
    c.check("R-8 ★대상의 *PART 가 인클루드에만 — 쓰기 전에 rc 1 · 파일과 할 일을 말한다(그 카드뿐인 파일을 model 로 주라고 하지 않는다) · 펼치거나 pid_refs: warn 이면 rc 0(폭 셋 · 머리 줄 유무)", not bad, bad[:2])

    bad = []
    par = lambda v: ["*PARAMETER", "%-10s%10s" % ("I      sid", v)]
    L = pair(efs=(1, 1)).split("\n")
    at = L.index("q") - 1
    head, card, tail = L[:at], L[at:at + 3], L[at + 3:]
    for cell in ("&sid", "<sid+0>"):
        named = card[:2] + [("%10s" % cell) + card[2][10:]]
        for where, main, inc, says in (("정의가 인클루드에", [], par(2), "인클루드 「part.k」 안에 있다"), ("정의가 주 덱에", par(2), [], "인클루드 「part.k」 안에 있다"), ("정의가 없다", [], [], "매개변수(" + cell + ")인데")):
            c.put("part.k", "\n".join(["*KEYWORD"] + inc + named + ["*END"]) + "\n")
            c.put("m.k", "\n".join(head + main + ["*INCLUDE", "part.k"] + tail))
            rc, log, d = c.op("m.k", second)
            if rc != 1 or d is not None or "PID 2 의 *PART 카드" not in log or says not in log or "아직 가리키는 자리가" in log:
                bad.append((cell, where, rc, d is not None, log[-500:]))
        c.put("m.k", "\n".join(head + par(2) + named + tail))                       # 주 덱의 카드는 그대로 돈다
        rc, log, d = c.op("m.k", second)
        if rc != 0 or d is None:
            bad.append((cell, "주 덱", rc, log[-500:]))
    c.check("R-9 ★인클루드의 *PART 번호가 변수 · 식이어도 쓰기 전에 rc 1 · 그 파일을 말한다. 값을 못 정하면 그 칸을 말한다. 주 덱에 적은 카드는 전과 같이 rc 0", not bad, bad[:2])
    return c.done()


if __name__ == "__main__":
    sys.exit(main())
