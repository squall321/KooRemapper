#!/usr/bin/env python3
# matdb 의 `match: "*"`(all)가 앞 규칙이 고르지 않은 재질에만 걸리는지 — 적은 자리와 상관없이 같은 답인지 재는 회귀 시험
"""matdb `match: "*"` — 나머지 재질에만(사용자 결정 2026-12-23).

왜 이 시험이 있나.

  도움말의 예시는 이름 규칙을 적고 끝에 `match: "*"` 를 둔다(「나머지는 알아서」). 그런데 규칙은 뒤의 것이 이겨, 그 `*` 가 앞에서 고른 재질까지 다시 골라
  덮었다 — `match_part: "*Frame*"` 로 AL7003H(밀도 2.70e-9)를 준 파트가 `*` 의 자동 매칭으로 AL6061 이 됐다(rc 0). mat_type 과 thermal 도 함께 덮였다.

  이제 `*` 는 이름 · 번호 · match_part 규칙이 하나도 고르지 않은 재질에만 걸린다. 규칙을 적은 차례와 상관없다. 이름을 적은 규칙끼리는 전처럼 뒤의 것이 이긴다.
  `match_part` 에 `match: "*"` 를 함께 적은 것은 그 파트의 규칙이다. `all` 은 어느 규칙에서나 `*` 와 같다(2026-12-26 · 미룬 결함 44 — 예전엔 match_part 와 함께 적은
  `match: all` 을 이름으로 읽어, 이름에 「all」 이 든 첫 DB 재질(Alloy …)을 넣었다 · rc 0).

모델 — 파트 다섯. Alu Frame 과 Alu Plate 는 재질 101 을 나눠 쓴다(match_part 가 새 MID 를 주는 앞 단계). 단독 matdb 와 assemble 두 길을 같이 잰다.

usage: test_matdb_wildcard.py <KooRemapper 바이너리>
"""
import itertools
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]
PARTS = [(1, "Alu Frame", 101), (2, "OCA film", 102), (3, "Glass GG5", 103), (4, "Alu Plate", 101), (5, "Mystery", 105)]
# DB — 열쇠 · 이름 · 태그 · 밀도(파트가 어느 항목을 받았는지 밀도로 읽는다). Alu 는 제목이 품는 이름(자동 매칭) · AL7003H 는 규칙으로만 고른다. 규칙의 글은 DB 이름의
# 일부로 적는다(이름 그대로면 제목 있는 재질 전부를 고른다 — test_matdb_match_exact)
# 650 은 이름에 「all」 이 든다 — 제목이 품지 않으니 자동 매칭으로는 고르지 않는다
DB = {650: ("Alloy base", "", 6.5e-9), 700: ("AL7003H", "", 2.7e-9), 701: ("Alu", "", 5.43e-9), 702: ("OCA", "", 1.1e-9), 703: ("Glass", "", 2.5e-9), 103: ("GG5", "", 2.44e-9)}


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:900]))


def db():
    def card(kw, k):
        o = ["*%s_TITLE" % kw, "db %d" % k, "%10d%10s%10s%10s" % (k, "%.2e" % DB[k][2], "2.0e5", "0.3")]
        return "\n".join(o + (["%10.1f%10d%10d" % (1, 7, 7), ""] if kw == "MAT_RIGID" else []))
    return json.dumps({"materials": {str(k): {"name": n, "tag": t, "category": "metal", "mat_type": "MAT_ELASTIC",
                                              "cards_structural": {kw: card(kw, k) for kw in ("MAT_ELASTIC", "MAT_RIGID")},
                                              "card_thermal": "*MAT_THERMAL_ISOTROPIC_TITLE\ndb %d\n%10d%10.1f%10.1f%10.1f\n%10s%10s" % (k, k, 0, 0, 0, "8.9e8", "155.0")}
                                     for k, (n, t, _) in DB.items()}})


def deck():
    o = ["*KEYWORD", "*NODE"]
    for p, _, _ in PARTS:
        o += ["%8d%16.6f%16.6f%16.6f" % (p * 10 + i, x, y, z + 2 * p) for i, (x, y, z) in enumerate(
            [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)])]
    o += ["*ELEMENT_SOLID"] + ["%8d%8d" % (p, p) + "".join("%8d" % (p * 10 + i) for i in range(8)) for p, _, _ in PARTS]
    o += ["*SECTION_SOLID", "%10d%10d" % (1, 1)]
    for p, t, m in PARTS:
        o += ["*PART", t, "%10d%10d%10d" % (p, 1, m)]
    for m, t in ((101, "Alu Frame"), (102, "OCA film"), (103, "Glass GG5"), (105, "Mystery")):
        o += ["*MAT_ELASTIC_TITLE", t, "%10d%10s%10s%10s" % (m, "9.0e-9", "1000.0", "0.3")]
    return "\n".join(o + ["*END"]) + "\n"


def got(path):
    """파트 → (DB 열쇠 또는 0(옛 재질), 재질 종류, 열 재질이 있는가)"""
    dens = {("%.2e" % float(v[2])): k for k, v in DB.items()}
    parts, mats, L = {}, {}, [l for l in open(path, encoding="utf-8").read().split("\n") if l[:1] != "$"]
    for i, l in enumerate(L):
        if l == "*PART":
            r = L[i + 2]
            parts[int(r[:10])] = (int(r[20:30]), int(r[70:80] or 0) if r[70:80].strip() else 0)
        elif l.startswith(("*MAT_ELASTIC", "*MAT_RIGID")):
            r = L[i + (2 if l.endswith("_TITLE") else 1)]
            mats[int(r[:10])] = (dens.get("%.2e" % float(r[10:20]), 0), l[5:].replace("_TITLE", ""))
    return {p: mats.get(m, (None, None)) + (t > 0,) for p, (m, t) in parts.items()}


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="mdwild_")
    for f, t in (("m.k", deck()), ("db.json", db())):
        with open(os.path.join(d, f), "w") as h:
            h.write(t)

    def go(rules, chain=False, top=()):
        if os.path.exists(os.path.join(d, "o.k")):
            os.remove(os.path.join(d, "o.k"))
        body = ["database: db.json"] + list(top) + ["materials:"]
        for r in rules:
            body += ["%s %s: %s" % ("  -" if i == 0 else "   ", k, json.dumps(v)) for i, (k, v) in enumerate(r.items())]
        y = "model: m.k\noutput: o.k\n" + "\n".join(body) if not chain else "base_model: m.k\noutput: o.k\noperations:\n  - type: matdb\n" + "\n".join("    " + l for l in body)
        with open(os.path.join(d, "c.yaml"), "w") as h:
            h.write(y + "\n")
        p = subprocess.run([b, "assemble" if chain else "matdb", "c.yaml"], capture_output=True, text=True, timeout=300, cwd=d, encoding="utf-8", errors="replace")
        o = os.path.join(d, "o.k")
        return p.returncode, got(o) if os.path.exists(o) else None, p.stdout + p.stderr

    E, R = "ELASTIC", "RIGID"
    old5 = (0, E, False)                                               # Mystery — 어느 DB 이름도 품지 않는다. 옛 재질 그대로
    star = {"match": "*"}
    frame = {"match_part": "*Frame*", "match": "AL7003H"}
    auto = {1: (701, E, False), 2: (702, E, False), 3: (703, E, False), 4: (701, E, False), 5: old5}
    rows = [
        ("W-1 match_part 로 고른 파트는 덮이지 않는다 · 나머지는 자동", [frame, star], (), {**auto, 1: (700, E, False)}),
        ("W-2 all 도 같다", [frame, {"match": "all"}], (), {**auto, 1: (700, E, False)}),
        ("W-3 이름 규칙의 mat_type · thermal 도 덮이지 않는다", [{"match": "oc", "mat_type": "MAT_RIGID", "thermal": True}, {"match": "*", "mat_type": "MAT_ELASTIC", "thermal": False}], (),
         {**auto, 2: (702, R, True)}),
        ("W-4 * 규칙의 mat_type · thermal 은 나머지에만", [{"match": "oc"}, {"match": "*", "mat_type": "MAT_RIGID", "thermal": True}], (),
         {1: (701, R, True), 2: (702, E, False), 3: (703, R, True), 4: (701, R, True), 5: old5}),
        ("W-5 mid 규칙도 덮이지 않는다", [{"mid": 103}, star], (), {**auto, 3: (103, E, False)}),
        ("W-6 match_part 와 함께 적은 * 는 그 파트의 규칙이다", [{"match_part": "*OCA*", "match": "*", "mat_type": "MAT_RIGID"}, {"match": "*", "mat_type": "MAT_ELASTIC"}], (), {**auto, 2: (702, R, False)}),
        ("★W-6b match_part 와 함께 적은 all 도 * 다 — 이름에 all 이 든 DB 재질을 넣지 않는다", [{"match_part": "*OCA*", "match": "all", "mat_type": "MAT_RIGID"}, {"match": "*", "mat_type": "MAT_ELASTIC"}], (),
         {**auto, 2: (702, R, False)}),
        ("★W-6c ALL · All 도 * 다(대소문자)", [{"match_part": "*OCA*", "match": "ALL", "mat_type": "MAT_RIGID"}, {"match": "All", "mat_type": "MAT_ELASTIC"}], (), {**auto, 2: (702, R, False)}),
        ("W-7 mid 와 함께 적은 * 는 그 번호의 규칙이다", [{"mid": 103, "match": "*", "mat_type": "MAT_RIGID"}, star], (), {**auto, 3: (103, R, False)}),
        ("W-8 규칙이 고르지 않은 재질의 전역 mat_type 은 * 가 고른 것에도 그대로", [frame, star], ("mat_type: MAT_RIGID",),
         {1: (700, R, False), 2: (702, R, False), 3: (703, R, False), 4: (701, R, False), 5: old5}),
    ]
    try:
        for name, rules, top, want in rows:
            bad = []
            for order in itertools.permutations(rules):
                for chain in (False, True):
                    r = go(order, chain, top)
                    if r[0] != 0 or r[1] != want:
                        bad.append((["%s" % x for x in order], "assemble" if chain else "단독", r[:2], r[2][-300:]))
            check(name + " — 적은 차례 · 두 길 모두", not bad, bad[:1])
        print("[이름을 적은 규칙끼리는 전처럼 뒤의 것이 이긴다]")
        glass, gg = {"match": "lass"}, {"match": "gg", "mat_type": "MAT_RIGID"}
        for chain in (False, True):
            w = "assemble" if chain else "단독"
            a, c = go([glass, gg, star], chain), go([gg, star, glass], chain)
            check("W-9 glass 뒤 gg — gg 가 이긴다 [%s]" % w, a[1] == {**auto, 3: (103, R, False)}, a[:2])
            check("W-9 gg 뒤 glass — glass 가 이긴다(사이의 * 와 상관없다) [%s]" % w, c[1] == {**auto, 3: (703, R, False)}, c[:2])
            e = go([star, {"match": "all", "mat_type": "MAT_RIGID"}], chain)
            check("W-10 * 규칙이 둘이면 뒤의 것이 이긴다 [%s]" % w, e[1] == {1: (701, R, False), 2: (702, R, False), 3: (703, R, False), 4: (701, R, False), 5: old5}, e[:2])
            f = go([star], chain)
            check("W-11 * 만 적으면 전처럼 모두 자동 매칭 [%s]" % w, f[1] == auto, f[:2])
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d (OK %d)" % (len(FAILS), N[0] - len(FAILS)))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % N[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
