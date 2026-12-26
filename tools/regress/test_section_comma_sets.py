#!/usr/bin/env python3
# 쉼표로 적은 *SECTION_SHELL · _SOLID · _TSHELL 에 쌓인 둘째 섹션부터도 읽고 고치는지 재는 회귀 시험
"""쉼표로 적은 쌓인 섹션 (2026-12-26).

왜 이 시험이 있나 — 한 키워드 아래 섹션을 여럿 쌓을 수 있고 카드는 쉼표로도 적는다. 2026-12-26 전 판은 쉼표 Card 1 의 섹션이 몇 줄인지 몰라 둘째 섹션부터 읽지 못했다
(rc 0) — modelmeta 의 두께 · 질량이 비었고 elform 은 그 섹션을 고치지 않고 지나갔다.

무엇을 보나
  K-1 modelmeta — 파트 셋의 두께 · 질량이 손 계산과 같다(고정 칸 · 쉼표 · 제목 · 층마다 각을 적은 섹션 · LONG=Y · 섹션이 인클루드에 있는 덱)
  K-2 elform — 둘째 · 셋째 파트의 ELFORM 을 바꾸면 그 섹션의 그 칸만 바뀐다. 산출을 되읽어 미정의 참조가 없다

usage: test_section_comma_sets.py <KooRemapper 바이너리>
"""
import json
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import Case, Grid, deck  # noqa: E402

RHO, KW = 7.85e-9, {"shell": "*SECTION_SHELL", "solid": "*SECTION_SOLID", "tshell": "*SECTION_TSHELL"}
FORMS = {"shell": {1: (2, 3, 0.5), 2: (16, 5, 0.8), 3: (2, 7, 1.1)},   # SECID: (ELFORM, NIP, 두께)
         "solid": {1: (1, 0, 0), 2: (2, 0, 0), 3: (-1, 0, 0)}, "tshell": {1: (1, 3, 0), 2: (2, 5, 0), 3: (5, 7, 0)}}
TO = {"shell": 10, "solid": 3, "tshell": 3}                            # elform 이 바꿔 넣는 값


def section(fam, sid, angles):
    """섹션 하나의 카드 — 칸의 목록"""
    ef, nip, t = FORMS[fam][sid]
    if fam == "solid":
        return [[sid, ef]]
    if fam == "tshell":
        return [[sid, ef, 1.0, nip] + ([0, 0, 1] if angles else [])] + ([[0, 90, 0, 90, 0, 90, 0][:nip]] if angles else [])
    return [[sid, ef, 1.0, nip, 1.0, 0, int(angles)], [t] * 4] + ([[0, 90, 0, 90, 0, 90, 0][:nip]] if angles else [])


def model(fam, comma, title, angles):
    """파트 셋(요소 둘씩 · 넓이나 부피 2) — (절점, 섹션을 뺀 카드, 섹션 블록)"""
    g, cards = Grid(), ["*ELEMENT_SHELL" if fam == "shell" else "*ELEMENT_SOLID" if fam == "solid" else "*ELEMENT_TSHELL"]
    for p in range(3):
        for i in range(2):
            ns = g.quad(5.0 * p + i, 0, 0) if fam == "shell" else g.hexa(5.0 * p + i, 0, 0)
            cards.append(("e", 10 * p + i + 1, p + 1) + tuple(ns))
    for p in (1, 2, 3):
        cards += ["*PART", "part %d" % p, ("c", p, p, 1)]
    cards += ["*MAT_ELASTIC", ("c", 1, RHO, "210000.0", "0.3")]
    sec = [KW[fam] + ("_TITLE" if title else "")]
    for s in (1, 2, 3):
        sec += ["sheet, no %d" % s] if title else []                  # 제목의 쉼표는 칸이 아니다
        sec += [",".join(str(v) for v in r) if comma else ("c",) + tuple(r) for r in section(fam, s, angles)]
    return g, cards, sec


def table(text, fam):
    """덱의 섹션 카드 — 제목을 뺀 줄마다 칸의 값"""
    out, on, w = [], False, 20 if "LONG=Y" in text.split("\n", 1)[0] else 10
    for l in text.splitlines():
        if l.startswith("*"):
            on = l.startswith(KW[fam])
        elif on and l.strip() and l[0] != "$" and not l.startswith("sheet,"):
            f = [v.strip() for v in l.split(",")] if "," in l else [l[i:i + w].strip() for i in range(0, len(l.rstrip()), w)]
            out.append([float(v or 0) for v in f])
    return out


def main(binary):
    c = Case(binary, "sec_comma")
    for fam in ("shell", "solid", "tshell"):
        want = {p: (FORMS[fam][p][2] or None, 2 * (FORMS[fam][p][2] or 1) * RHO) for p in (1, 2, 3)}
        for name, comma, title, angles, fmt, inc in (
                ("고정 칸", 0, 0, 0, "표준", 0), ("쉼표", 1, 0, 0, "표준", 0), ("쉼표 · 제목", 1, 1, 0, "표준", 0), ("쉼표 · 층마다 각", 1, 0, 1, "표준", 0),
                ("쉼표 · 제목 · 층마다 각", 1, 1, 1, "표준", 0), ("LONG=Y", 0, 1, 0, "LONG", 0), ("LONG=Y · 쉼표", 1, 0, 0, "LONG", 0), ("쉼표 · 인클루드", 1, 0, 0, "표준", 1)):
            if angles and fam == "solid":
                continue
            star = "★" if comma else ""
            g, cards, sec = model(fam, comma, title, angles)
            c.put("m.k", deck(cards + (["*INCLUDE", "s.k"] if inc else sec), g, fmt))
            if inc:
                c.put("s.k", "\n".join(sec) + "\n")
            c.put("mm.yaml", "model: m.k\ndetect: false\noutput: mm\n")
            rc, log = c.run("modelmeta", "mm.yaml")
            parts = json.load(open(c.path("mm_modelmeta.json"), encoding="utf-8"))["parts"] if rc == 0 else []
            got = {q["pid"]: (q.get("thickness"), q.get("mass")) for q in parts}
            near = lambda a, b: a == b if None in (a, b) else abs(a - b) <= 1e-5 * b
            c.check("K-1 %s%s · %s — 파트 셋의 두께 · 질량이 손 계산과 같다" % (star, KW[fam], name), set(got) == set(want) and all(near(x, y) for p in want for x, y in zip(got[p], want[p])), (got, want, log[-300:]))
            if inc:
                continue
            before = table(open(c.path("m.k"), encoding="utf-8").read(), fam)
            for p in (2, 3):
                rc, log, o = c.op("m.k", "  - type: elform\n    target_pids: [%d]\n    target_elform: %d\n" % (p, TO[fam]))
                after = table(o.text, fam) if o else None
                step = len(before) // 3
                must = [r[:] for r in before]
                must[(p - 1) * step][1] = float(TO[fam])
                trim = lambda t: [[v for v in r] + [0.0] * (8 - len(r)) for r in t] if t else t   # 적지 않은 뒤의 칸은 0 이다
                c.check("K-2 %s%s · %s — 파트 %d 의 ELFORM 만 바뀐다" % (star, KW[fam], name, p), rc == 0 and trim(after) == trim(must) and c.strict() == 0, (rc, after, must, log[-300:]))
    return c.done()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
