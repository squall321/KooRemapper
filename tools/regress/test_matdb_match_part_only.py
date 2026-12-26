#!/usr/bin/env python3
# match_part 만 적은 matdb 규칙이 그 파트만 새 MID 로 옮기고 같은 재질을 쓰는 다른 파트를 그대로 두는지 산출의 밀도로 재는 회귀 시험
"""**match_part 만 있는 규칙** (2026-12-26 · 다시 검토 3번).

왜 이 시험이 있나.

  `match_part: "Cover"` 만 적으면(이름 · 번호 없이 — 재질은 자동 맞춤) 그 파트의 MID 를 가진 재질을 제자리에서 갈아, 같은 MID 를 쓰는 다른 파트의 재질까지 바뀌었다(rc 0).
  이름이나 번호를 함께 적은 규칙은 그 파트만 새 MID 로 옮긴다 — 같은 키가 두 뜻이었다.

무엇을 보나(★ 는 옛 바이너리에서 빨갛다) — 파트마다 산출에서 받은 재질을 DB 항목의 밀도로 읽는다. 단독과 assemble 을 늘 같이 잰다.
  A-1 ★같은 MID 를 쓰는 맨 *PART · *PART_CONTACT · *PART_COMPOSITE 의 층 · 인클루드의 파트가 있으면 맞은 파트만 새 MID 로 — 나머지는 옛 재질 그대로
  A-2 맞은 파트만 쓰는 재질이면 전처럼 제 MID 를 지킨다 · 맞은 파트들이 다 나눠 쓰면 그대로 나눠 쓴다
  A-3 ★규칙마다 제 재질 — 재질 종류가 다른 두 규칙 · 이름을 적은 규칙과 함께 · target_pids 와 함께
  A-4 ★새 MID 가 DB 에 있는 번호와 같아도 그 번호의 항목을 넣지 않는다(파트가 쓰던 번호로 맞춘다)
  A-5 ★옛 재질의 *MAT_ADD_EROSION 은 새 MID 로 베끼지 않는다 — [WARN] 으로 말한다
  A-6 산출이 `info --strict` 를 지난다

usage: test_matdb_match_part_only.py <KooRemapper 바이너리>
"""
import json
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import Case, Grid, deck, rows, warned  # noqa: E402
from test_matdb_mid_and_match import DB, db  # noqa: E402

E, R = "ELASTIC", "RIGID"
PARTS = [(1, "Cover A", 103), (2, "Frame", 103), (3, "Cover B", 103), (5, "Plate", 101), (7, "Cover C", 650), (8, "Alone", 640), (9, "Pair x", 700), (10, "Pair y", 700)]


def body(extra=(), mids=(), layer=700):
    """파트마다 육면체 하나 — 3 은 *PART_CONTACT, 4 는 층마다 재질을 적는 *PART_COMPOSITE(층 101 · layer), 6 은 인클루드에"""
    g, els, cards = Grid(), [], []
    for i, (p, t, m) in enumerate(PARTS):
        els += rows(i + 1, p, g.hexa(0, 0, 3 * i))
        cards += ["*PART_CONTACT" if p == 3 else "*PART", t, ("c", p, 1, m)] + ([("c", 0.2, 0.1)] if p == 3 else [])
    els += rows(90, 6, g.hexa(5, 0, 0))
    shell = ["*ELEMENT_SHELL"] + rows(91, 4, g.quad(9, 0, 0))
    mats = [x for m in sorted({m for _, _, m in PARTS} | set(mids)) for x in ("*MAT_ELASTIC", ("c", m, "9.0e-9", "1000.0", "0.3"))]
    return deck(["*INCLUDE", "inc.k"] + cards + ["*PART_COMPOSITE", "Layers", ("c", 4, 2), ("c", 101, 0.1, 0.0, 0, layer, 0.1, 0.0, 0), "*SECTION_SOLID", ("c", 1, 1)] + mats + list(extra) +
                ["*ELEMENT_SOLID"] + els + shell, g)


INC = "*KEYWORD\n*PART\nIn include\n%10d%10d%10d\n*END\n" % (6, 1, 650)


def got(path):
    """파트(층은 (4, 차례)) → (DB 열쇠 또는 0(옛 재질), 재질 종류) — 재질은 주 덱에서, 파트 6 은 인클루드의 650"""
    dens = {("%.2e" % v[2]): k for k, v in DB.items()}
    parts, mats, L = {6: 650}, {}, [l for l in open(path, encoding="utf-8").read().split("\n") if l[:1] != "$"]
    for i, l in enumerate(L):
        if l in ("*PART", "*PART_CONTACT"):
            parts[int(L[i + 2][:10])] = int(L[i + 2][20:30])
        elif l == "*PART_COMPOSITE":
            parts[(4, 1)], parts[(4, 2)] = int(L[i + 3][:10]), int(L[i + 3][40:50])
        elif l.startswith(("*MAT_ELASTIC", "*MAT_RIGID")):
            r = L[i + (2 if l.endswith("_TITLE") else 1)]
            mats[int(r[:10])] = (dens.get("%.2e" % float(r[10:20]), 0), l[5:].replace("_TITLE", ""))
    return {p: mats.get(m, (None, None)) for p, m in parts.items()}, parts


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    c = Case(sys.argv[1], "mpo")
    c.put("db.json", db())
    c.put("inc.k", INC)

    def go(rules, chain, top=(), text=None):
        if os.path.exists(c.path("o.k")):
            os.remove(c.path("o.k"))
        c.put("m.k", text or body())
        lines = ["database: db.json"] + list(top) + ["materials:"]
        for r in rules:
            lines += ["%s %s: %s" % ("  -" if i == 0 else "   ", k, json.dumps(v)) for i, (k, v) in enumerate(r.items())]
        c.put("c.yaml", "model: m.k\noutput: o.k\n" + "\n".join(lines) + "\n" if not chain else "base_model: m.k\noutput: o\noperations:\n  - type: matdb\n" + "\n".join("    " + l for l in lines) + "\n")
        rc, log = c.run("assemble" if chain else "matdb", "c.yaml")
        return (rc, log) + (got(c.path("o.k")) if os.path.exists(c.path("o.k")) else (None, None))

    old = {p: (0, E) for p in [x[0] for x in PARTS] + [6, (4, 1), (4, 2)]}
    part = lambda *t: [dict({"match_part": x}) for x in t]
    CASES = [
        ("A-1 ★Cover A — 같은 103 을 쓰는 Frame · Cover B(*PART_CONTACT)는 그대로", part("Cover A"), (), {1: (103, E)}),
        ("A-1 ★Cover B(*PART_CONTACT) — 맨 *PART 둘은 그대로", part("Cover B"), (), {3: (103, E)}),
        ("A-1 ★Plate — 같은 101 을 쓰는 *PART_COMPOSITE 의 층은 그대로", part("Plate"), (), {5: (101, E)}),
        ("A-1 ★Cover C — 같은 650 을 쓰는 인클루드의 파트는 그대로", part("Cover C"), (), {7: (650, E)}),
        ("A-2 Alone — 혼자 쓰는 640 은 제 번호를 지킨다", part("Alone"), (), {8: (640, E)}),
        ("A-3 ★재질 종류가 다른 두 규칙 — Cover A 는 강체 · Frame 은 탄성 · Cover B 는 그대로", [{"match_part": "Cover A", "mat_type": "MAT_RIGID"}, {"match_part": "Frame"}], (),
         {1: (103, R), 2: (103, E)}),
        ("A-3 ★이름을 적은 규칙과 함께 — Frame 은 이름으로(650 — 그 글을 품은 첫 것) · Cover A 는 자동(103) · Cover B 는 그대로", [{"match_part": "Frame", "match": "Steel"}, {"match_part": "Cover A"}], (),
         {2: (650, E), 1: (103, E)}),
        ("A-3 target_pids 와 함께 — 맞은 파트 가운데 고른 것만", part("Cover*"), ("target_pids: [1]",), {1: (103, E)}),
        ("A-3 ★맞은 두 파트(Cover A · B) — Frame 은 그대로 · Cover C 도 제 재질", part("Cover*"), (), {1: (103, E), 3: (103, E), 7: (650, E)}),
        ("A-3 ★match: \"*\" · all 도 이름이 아니다 — Cover A 만", [{"match_part": "Cover A", "match": "*"}], (), {1: (103, E)}),
    ]
    for name, rules, top, want in CASES:
        want = {**old, **want}
        for chain in (False, True):
            rc, log, have, _ = go(rules, chain, top)
            c.check("%s · %s" % (name, "assemble" if chain else "단독"), rc == 0 and have == want, (rc, {p: (want.get(p), (have or {}).get(p)) for p in want if want.get(p) != (have or {}).get(p)}, log[-300:]))
            s = c.run("info", "o.k", "--strict")
            c.check("A-6 %s · %s — 산출이 info --strict 를 지난다" % (name.split(" — ")[0][4:].lstrip("★"), "assemble" if chain else "단독"), s[0] == 0 and "정의되지" not in s[1], [l for l in s[1].splitlines() if "정의되지" in l or "ERROR" in l][:3])
    for chain in (False, True):
        tag = "assemble" if chain else "단독"
        rc, log, have, parts = go(part("Alone"), chain)
        c.check("A-2 혼자 쓰는 재질은 MID 가 그대로다 · %s" % tag, parts and parts[8] == 640, parts)
        rc, log, have, parts = go(part("Pair*"), chain)
        c.check("A-2 ★맞은 두 파트가 나눠 쓰던 700 — 층이 옛 700 을 쓰므로 둘은 새 MID 로 옮긴다 · %s" % tag, have == {**old, 9: (700, E), 10: (700, E)} and 700 not in (parts[9], parts[10]), (have, parts))
        rc, log, have, parts = go(part("Pair*"), chain, text=body(layer=101))
        c.check("A-2 700 을 쓰는 것이 맞은 두 파트뿐이면 번호를 그대로 두고 함께 바꾼다 · %s" % tag, have == {**old, 9: (700, E), 10: (700, E)} and parts[9] == parts[10] == 700, (have, parts))
        rc, log, have, parts = go(part("Cover A"), chain, text=body(mids=(699,)))
        c.check("A-4 ★새 MID 가 DB 에 있는 번호(701)가 되어도 103 의 항목을 넣는다 · %s" % tag, have and have[1] == (103, E) and have[2] == (0, E) and parts[1] == 701, (have, parts, log[-300:]))
        rc, log, have, parts = go(part("Cover A"), chain, text=body(["*MAT_ADD_EROSION", ("c", 103, 0.0, 0.0, 0.0, 0.2)]))
        c.check("A-5 ★옛 재질 103 의 *MAT_ADD_EROSION 을 새 MID 로 베끼지 않았다고 말한다 · %s" % tag, rc == 0 and have[1] == (103, E) and warned(log, "[matdb]", "103", "*MAT_ADD_"), (have, log[-500:]))
    return c.done()


if __name__ == "__main__":
    sys.exit(main())
