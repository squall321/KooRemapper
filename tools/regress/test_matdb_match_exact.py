#!/usr/bin/env python3
# matdb 규칙 `match` 가 DB 이름 · 태그와 글자 그대로 같을 때 제목 있는 재질 전부를 그 재질로 바꾸는 규격(사용자 결정 J6)을 재는 회귀 시험
"""matdb `match` — DB 이름 · 태그 그대로(2026-12-05 · 사용자 결정 J6 (나) · 이어서 태그 (가)).

왜 이 시험이 있나.

  `match` 는 「파트 title 과 DB 의 name/tag 부분 문자열 매칭(대소문자 무시)」 이다. 거기에 더해 `match` 가 어떤 DB 항목의 이름이나 태그와
  글자 그대로 같으면(대소문자 무시) — 예전 판은 「그 항목이 모델 블록과 맞는가」 를 제목이 그 이름 · 태그를 품는지로 다시 보았는데, 빈
  태그(묶음 DB 525 가운데 493)는 늘 참이라 제목 있는 재질 **전부**가 바뀌었고 태그가 있는 항목은 제목이 품을 때만 바뀌었다(같은 꼴의 규칙이
  태그 유무로 「전부」 와 「없음」 으로 갈렸다). 사용자 결정으로 「전부」 를 규격으로 삼았다 — 이름 그대로 · 태그 그대로 모두, 태그 유무와
  상관없이 제목 있는 재질 전부를 그 DB 재질로 바꾼다. 제목 없는 재질은 지금처럼 MID 가 그 DB 열쇠일 때만이다. 단독 `matdb` 와 assemble
  `- type: matdb` 두 길을 같이 잰다.

무엇을 보나(모델 — two_cubes: 제목 있는 재질 Steel_Top MID 1 · Steel_Bottom MID 2 / 제목 없는 판은 같은 재질의 *MAT_ELASTIC).
  E-1 ★이름 그대로 · 태그 있는 항목 → 둘 다(예전엔 둘 다 그대로 · 「No materials matched」)
  E-2 ★태그 그대로 · 태그 있는 항목 → 둘 다(예전엔 둘 다 그대로)
  E-3 이름 그대로 · 태그 빈 항목 → 둘 다(예전과 같다)
  E-4 태그 그대로 · 이름 빈 항목 → 둘 다(예전과 같다)
  E-5 ★이름 그대로 · 열쇠가 모델 MID 2 인 항목 → 둘 다(예전엔 MID 2 만)
  E-6 제목 없는 재질 · 이름 그대로 → 열쇠가 그 MID 인 것만(MID 2) · 열쇠가 모델에 없는 항목이면 그대로
  E-7 이름의 일부 → 제목이 품지 않으니 그대로 · 빈 match → 그대로(규칙이 없는 것과 같다)

usage: test_matdb_match_exact.py <KooRemapper 바이너리>
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
EX = os.path.normpath(os.path.join(HERE, "..", "..", "examples"))
FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def db():
    def card(key):
        return "\n".join(["*MAT_ELASTIC_TITLE", "db %s" % key, "$      MID       RHO         E        PR", "%10d 7.800E-09  200000.0    0.3000" % key])
    ents = {700: ("Alloy_X", ""), 701: ("Alloy_Y", "ALY_TAG"), 702: ("", "ONLYTAG"), 2: ("Key_Two", "KEY2TAG")}
    return json.dumps({"materials": {str(k): {"name": n, "tag": t, "category": "metal", "mat_type": "MAT_ELASTIC",
                                              "cards_structural": {"MAT_ELASTIC": card(k)}} for k, (n, t) in ents.items()}}, indent=1)


def mats(text):
    """산출의 구조 재질 — (제목 또는 「」, MID) 를 나온 차례로."""
    out = []
    L = text.split("\n")
    for i, l in enumerate(L):
        if l in ("*MAT_ELASTIC", "*MAT_ELASTIC_TITLE"):
            rest = [x for x in L[i + 1:i + 5] if not x.startswith("$")]
            title = rest.pop(0) if l.endswith("_TITLE") else ""
            out.append((title, int(rest[0][:10])))
    return out


def run(binary, top, tag, way, deck, rule):
    d = os.path.join(top, "%s_%s" % (tag, way))
    os.makedirs(d)
    open(os.path.join(d, "m.k"), "w").write(deck)
    open(os.path.join(d, "db.json"), "w").write(db())
    if way == "alone":
        cfg, argv, out = "model: m.k\noutput: o.k\ndatabase: db.json\nmat_type: MAT_ELASTIC\nmaterials:\n  - match: %s\n" % rule, ["matdb", "c.yaml"], "o.k"
    else:
        cfg = ("base_model: m.k\noutput: o\noperations:\n  - type: matdb\n    database: db.json\n    mat_type: MAT_ELASTIC\n"
               "    materials:\n      - match: %s\n" % rule)
        argv, out = ["assemble", "c.yaml"], "o.k"
    open(os.path.join(d, "c.yaml"), "w").write(cfg)
    p = subprocess.run([binary, *argv], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    path = os.path.join(d, out)
    return p.returncode, (mats(open(path, encoding="utf-8").read()) if os.path.exists(path) else None), p.stdout + p.stderr


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    top = tempfile.mkdtemp(prefix="mdexact_")
    cubes = open(os.path.join(EX, "matswap", "two_cubes.k"), encoding="utf-8").read()
    untitled = re.sub(r"\*MAT_ELASTIC_TITLE\n(Steel_Top|Steel_Bottom)\n", "*MAT_ELASTIC\n", cubes)
    same = [("Steel_Top", 1), ("Steel_Bottom", 2)]
    rows = [
        ("E-1 ★이름 그대로(Alloy_Y) · 태그 있는 항목 → 제목 있는 재질 둘 다 db 701", cubes, '"Alloy_Y"', [("db 701", 1), ("db 701", 2)]),
        ("E-2 ★태그 그대로(ALY_TAG) · 태그 있는 항목 → 둘 다 db 701", cubes, '"ALY_TAG"', [("db 701", 1), ("db 701", 2)]),
        ("E-3 이름 그대로(Alloy_X) · 태그 빈 항목 → 둘 다 db 700", cubes, '"Alloy_X"', [("db 700", 1), ("db 700", 2)]),
        ("E-4 태그 그대로(ONLYTAG) · 이름 빈 항목 → 둘 다 db 702", cubes, '"ONLYTAG"', [("db 702", 1), ("db 702", 2)]),
        ("E-5 ★이름 그대로(Key_Two) · 열쇠가 모델 MID 2 → 둘 다 db 2", cubes, '"Key_Two"', [("db 2", 1), ("db 2", 2)]),
        ("E-6a 제목 없는 재질 · 이름 그대로(Key_Two) → 열쇠가 그 MID 인 MID 2 만", untitled, '"Key_Two"', [("", 1), ("db 2", 2)]),
        ("E-6b 제목 없는 재질 · 이름 그대로(Alloy_X — 열쇠 700) → 그대로", untitled, '"Alloy_X"', [("", 1), ("", 2)]),
        ("E-7a 이름의 일부(Alloy) → 제목이 품지 않으니 그대로", cubes, '"Alloy"', same),
        ("E-7b 빈 match → 그대로(규칙이 없는 것과 같다)", cubes, '""', same),
    ]
    try:
        for k, (name, deck, rule, want) in enumerate(rows):
            for way in ("alone", "assemble"):
                rc, got, out = run(binary, top, "r%d" % k, way, deck, rule)
                check("%s [%s]" % (name, "단독" if way == "alone" else "assemble"), rc == 0 and got == want, (rc, got, out[-300:]))
    finally:
        shutil.rmtree(top, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d  (OK %d)" % (len(FAILS), len(OKS)))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
