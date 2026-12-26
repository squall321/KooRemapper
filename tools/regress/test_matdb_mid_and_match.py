#!/usr/bin/env python3
# matdb 규칙에 mid 와 match 를 함께 적으면 mid 는 덱의 재질 번호, match 는 넣을 DB 재질의 이름인지 재는 회귀 시험(사용자 결정 A4)
"""matdb `mid` + `match`(사용자 결정 2026-12-23).

왜 이 시험이 있나.

  도움말 사례가 `mid: 1` · `match: "SUS304"` 다. 그런데 mid 가 있으면 match 를 버리고 DB 의 1 번을 넣어, 강판이 DB 1 번(테이프)이 되고 rc 0 이었다.

  사용자가 고른 문장 — 「match를 따른다 — mid는 덱의 재질 번호로, match는 넣을 DB 재질의 이름으로 읽습니다. 도움말 사례가 적힌 그대로 됩니다. DB에 없는
  이름이면 종료 코드 1로 멈춥니다. mid만 적은 규칙은 지금과 같습니다. 둘을 같이 적던 설정은 결과가 달라집니다.」

  이름 견줌은 match 만 적은 규칙과 같다(이름 · 태그 · 대소문자 무시). 글자 그대로 같은 것이 먼저이고, 없으면 그 글을 품은 첫 것(DB 번호 차례)을 넣고 몇 개
  가운데 고른 것인지 말한다. `match: "*"`(all)는 이름이 아니라 mid 만 적은 것과 같다.

모델 — 파트 여섯. Alu Frame 이라는 파트가 둘이고 재질이 다르다(101 · 104). Alu Plate 는 101 을 나눠 쓴다. 106 은 제목 없는 재질. 단독 matdb 와 assemble 두 길을 같이 잰다.

usage: test_matdb_mid_and_match.py <KooRemapper 바이너리>
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
FAILS, N = [], [0]
PARTS = [(1, "Alu Frame", 101), (2, "OCA film", 102), (3, "Glass GG5", 103), (4, "Alu Frame", 104), (5, "Alu Plate", 101), (6, "Blank", 106)]
# DB — 열쇠 · 이름 · 태그 · 밀도(파트가 어느 항목을 받았는지 밀도로 읽는다)
DB = {101: ("Tape", "", 1.01e-9), 103: ("GG5", "", 1.03e-9), 640: ("STS_TAG old", "", 6.4e-9), 650: ("Steel plus", "", 6.5e-9), 700: ("Steel", "STS_TAG", 7.0e-9), 701: ("Steel two", "", 7.01e-9)}


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-112s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:900]))


def db():
    def card(kw, k):
        o = ["*%s_TITLE" % kw, "db %d" % k, "%10d%10s%10s%10s" % (k, "%.2e" % DB[k][2], "2.0e5", "0.3")]
        return "\n".join(o + (["%10.1f%10d%10d" % (1, 7, 7), ""] if kw == "MAT_RIGID" else []))
    return json.dumps({"materials": {str(k): {"name": n, "tag": t, "category": "metal", "mat_type": "MAT_ELASTIC",
                                              "cards_structural": {kw: card(kw, k) for kw in ("MAT_ELASTIC", "MAT_RIGID")}} for k, (n, t, _) in DB.items()}})


def deck():
    o = ["*KEYWORD", "*NODE"]
    for p, _, _ in PARTS:
        o += ["%8d%16.6f%16.6f%16.6f" % (p * 10 + i, x, y, z + 2 * p) for i, (x, y, z) in enumerate(
            [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)])]
    o += ["*ELEMENT_SOLID"] + ["%8d%8d" % (p, p) + "".join("%8d" % (p * 10 + i) for i in range(8)) for p, _, _ in PARTS]
    o += ["*SECTION_SOLID", "%10d%10d" % (1, 1)]
    for p, t, m in PARTS:
        o += ["*PART", t, "%10d%10d%10d" % (p, 1, m)]
    for m, t in ((101, "Alu Frame"), (102, "OCA film"), (103, "Glass GG5"), (104, "Alu other"), (106, "")):
        o += (["*MAT_ELASTIC_TITLE", t] if t else ["*MAT_ELASTIC"]) + ["%10d%10s%10s%10s" % (m, "9.0e-9", "1000.0", "0.3")]
    return "\n".join(o + ["*END"]) + "\n"


def got(path):
    """파트 → (DB 열쇠 또는 0(옛 재질), 재질 종류)"""
    dens = {("%.2e" % v[2]): k for k, v in DB.items()}
    parts, mats, L = {}, {}, [l for l in open(path, encoding="utf-8").read().split("\n") if l[:1] != "$"]
    for i, l in enumerate(L):
        if l == "*PART":
            parts[int(L[i + 2][:10])] = int(L[i + 2][20:30])
        elif l.startswith(("*MAT_ELASTIC", "*MAT_RIGID")):
            r = L[i + (2 if l.endswith("_TITLE") else 1)]
            mats[int(r[:10])] = (dens.get("%.2e" % float(r[10:20]), 0), l[5:].replace("_TITLE", ""))
    return {p: mats.get(m, (None, None)) for p, m in parts.items()}


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="mdmid_")
    for f, t in (("m.k", deck()), ("db.json", db())):
        with open(os.path.join(d, f), "w") as h:
            h.write(t)

    def go(rules, chain, top):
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
    old = {p: (0, E) for p, _, _ in PARTS}
    # 이름 · 규칙 · 맨 위 줄 · 파트별 답(None 이면 rc 1 · 산출 없음) · 콘솔에 있어야 할 글
    rows = [
        ("★M-1 mid 101 + 이름 그대로 — 101 을 쓰는 두 파트만 Steel(700)", [{"mid": 101, "match": "Steel"}], (), {**old, 1: (700, E), 5: (700, E)},
         ["mid: 101 · match: Steel → DB Steel (MID=700)"]),
        ("★M-2 mid + 태그 그대로(대소문자 무시) — 그 글을 품기만 한 앞 번호(640)보다 먼저", [{"mid": 101, "match": "sts_tag"}], (), {**old, 1: (700, E), 5: (700, E)}, []),
        ("★M-3 mid + 이름의 일부 — 번호가 가장 작은 것을 넣고 몇 개 가운데인지 말한다", [{"mid": 102, "match": "teel"}], (), {**old, 2: (650, E)},
         ["DB Steel plus (MID=650)", "재질 3 개 가운데 첫 것"]),
        ("★M-4 DB 에 그 번호가 없어도 이름으로 넣는다(덱의 102 는 DB 에 없다)", [{"mid": 102, "match": "GG5"}], (), {**old, 2: (103, E)}, []),
        ("★M-5 제목 없는 재질도 번호로 고른다", [{"mid": 106, "match": "Steel two"}], (), {**old, 6: (701, E)}, []),
        ("★M-6 DB 에 없는 이름이면 rc 1 · 산출 없음 · 이름과 번호를 말한다", [{"mid": 101, "match": "SUS999"}], (), None, ["SUS999", "mid: 101", "출력 파일을 쓰지 않았습니다"]),
        ("★M-7 두 규칙 — 번호마다 제 이름", [{"mid": 101, "match": "Steel"}, {"mid": 103, "match": "Steel two", "mat_type": "MAT_RIGID"}], (),
         {**old, 1: (700, E), 5: (700, E), 3: (701, R)}, []),
        ("★M-8 뒤에 적은 * 는 나머지에만", [{"mid": 103, "match": "Steel"}, {"match": "*"}], (), {**old, 3: (700, E), 1: (101, E), 5: (101, E)}, []),
        ("★M-9 match_part 와 셋을 함께 — 그 제목이고 덱의 번호가 mid 인 파트만", [{"match_part": "*Frame*", "mid": 104, "match": "Steel"}], (), {**old, 4: (700, E)}, []),
        ("★M-10 target_pids 와 함께 — 고른 파트만(나눠 쓰는 재질은 새 번호로)", [{"mid": 101, "match": "Steel"}], ("target_pids: [5]",), {**old, 5: (700, E)}, []),
        ("M-11 mid 만 — 예전 그대로 DB 의 그 번호", [{"mid": 101}], (), {**old, 1: (101, E), 5: (101, E)}, []),
        ("M-12 mid 만 · DB 에 없는 번호 — 예전 그대로 바꾸지 않는다", [{"mid": 102}], (), old, ["No materials matched"]),
        ("M-13 mid + * 는 mid 만과 같다", [{"mid": 101, "match": "*"}], (), {**old, 1: (101, E), 5: (101, E)}, []),
        ("M-14 mid + all 도 같다", [{"mid": 103, "match": "all"}], (), {**old, 3: (103, E)}, []),
        ("M-15 match 만 · 이름 그대로 — 예전 그대로 제목 있는 재질 전부", [{"match": "Steel"}], (), {p: ((700, E) if p != 6 else (0, E)) for p in old}, []),
        ("M-16 match 만 · DB 에 없는 이름 — 예전 그대로 rc 0", [{"match": "SUS999"}], (), old, ["No materials matched"]),
        ("M-17 match_part + mid — 예전 그대로 DB 의 그 번호", [{"match_part": "Glass*", "mid": 101}], (), {**old, 3: (101, E)}, []),
        ("M-18 match_part + match — 예전 그대로(품은 첫 것)", [{"match_part": "Glass*", "match": "teel"}], (), {**old, 3: (650, E)}, []),
        ("★M-21 match_part + DB 에 없는 이름이면 rc 1 · 산출 없음 — 예전엔 이름을 버리고 제목으로 자동 맞춤했다", [{"match_part": "*Frame*", "match": "nosuch"}], (), None,
         ["「nosuch」", "match_part: *Frame*", "읽은 DB", "출력 파일을 쓰지 않았습니다"]),
        ("★M-22 맞는 파트가 없어도 · 다른 규칙이 맞아도 그 이름을 말하고 rc 1", [{"mid": 103}, {"match_part": "nope*", "match": "nosuch"}], (), None, ["「nosuch」", "match_part: nope*"]),
        ("M-23 match_part + * 는 이름이 아니다 — 그 파트만 자동 맞춤", [{"match_part": "Glass*", "match": "*"}], (), {**old, 3: (103, E)}, []),
        ("M-25 match_part + all 도 이름이 아니다", [{"match_part": "Glass*", "match": "all"}], (), {**old, 3: (103, E)}, []),
        ("M-24 match_part 만 — 자동 맞춤 그대로", [{"match_part": "Glass*"}], (), {**old, 3: (103, E)}, []),
        ("M-19 덱에 없는 mid + 이름 — 바꾸지 않고 그렇다고 말한다", [{"mid": 999, "match": "Steel"}], (), old, ["No materials matched"]),
        ("★P-1 덱에 없는 mid 규칙 — 다른 규칙이 맞았어도 [WARN] 으로 그 번호를 말한다", [{"mid": 999, "match": "Steel"}, {"mid": 101}], (), {**old, 1: (101, E), 5: (101, E)},
         ["[WARN] [matdb] materials 규칙의 mid: 999 — 덱에 없는 재질 번호"]),
        ("★P-2 mid 만 적은 규칙도 · 여럿이면 한 줄에", [{"mid": 640}, {"mid": 103}, {"mid": 998}], (), {**old, 3: (103, E)}, ["mid: 640, 998 — 덱에 없는"]),
        ("★P-3 하나도 안 맞을 때도 까닭을 말한다", [{"mid": 700}], (), old, ["No materials matched", "mid: 700 — 덱에 없는"]),
        ("★P-4 match_part 와 셋을 함께 적은 규칙의 mid 도", [{"match_part": "*Frame*", "mid": 997, "match": "Steel"}, {"mid": 103}], (), {**old, 3: (103, E)}, ["mid: 997 — 덱에 없는"]),
        ("P-5 덱에 있는 mid 면 말하지 않는다(DB 에 없는 번호여도)", [{"mid": 102}, {"mid": 103}], (), {**old, 3: (103, E)}, ["!덱에 없는 재질 번호"]),
        ("P-6 match_part + mid 의 mid 는 DB 의 번호다 — 덱에 없어도 말하지 않는다", [{"match_part": "Glass*", "mid": 640}], (), {**old, 3: (640, E)}, ["!덱에 없는 재질 번호"]),
        ("P-6b 그 규칙이 맞는 파트가 없어도 — 덱의 번호가 아니다", [{"match_part": "nope*", "mid": 640}, {"mid": 103}], (), {**old, 3: (103, E)}, ["!덱에 없는 재질 번호"]),
        ("★P-7 정의한 재질이 없는 번호라도 그 파트를 옮겼으면 말하지 않는다", [{"match_part": "Bare*", "mid": 107, "match": "Steel"}], (), {**old, 7: (700, E)}, ["!덱에 없는 재질 번호"]),
        ("★P-8 어느 제목에도 맞지 않는 match 규칙 — 다른 규칙이 맞았어도 말한다(미룬 결함 12)", [{"match": "Zirconia"}, {"mid": 103}], (), {**old, 3: (103, E)},
         ["[WARN] [matdb] materials 규칙 1 개가 아무것도 바꾸지 않았다: match: Zirconia — 제목에 그 글이 있는 재질이 없다"]),
        ("★P-9 맞는 파트가 없는 match_part 규칙도 · 여럿이면 한 줄에", [{"match_part": "nope*", "match": "Steel"}, {"match": "Zirconia"}, {"mid": 103}], (), {**old, 3: (103, E)},
         ["materials 규칙 2 개가 아무것도 바꾸지 않았다: match_part: nope* — 제목이 맞는 파트가 없다 / match: Zirconia"]),
        ("★P-10 target_pids 가 고르지 않은 재질을 가리키는 mid 규칙", [{"mid": 101, "match": "Steel"}, {"mid": 103}], ("target_pids: [3]",), {**old, 3: (103, E)},
         ["아무것도 바꾸지 않았다: mid: 101 — 고른 파트가 쓰지 않는 재질이다"]),
        ("★P-11 DB 에 없는 번호만 적은 mid 규칙은 그 까닭을", [{"mid": 102}, {"mid": 103}], (), {**old, 3: (103, E)}, ["아무것도 바꾸지 않았다: mid: 102 — 재질 DB 에 그 번호가 없다"]),
        ("P-12 뒤의 규칙이 이긴 규칙은 말하지 않는다 — 재질을 고르기는 했다", [{"match": "GG5", "mat_type": "MAT_RIGID"}, {"mid": 103, "match": "Steel"}], (),
         {**{p: ((103, R) if p != 6 else (0, E)) for p in old}, 3: (700, R)}, ["!아무것도 바꾸지 않았다"]),
        ("P-13 남은 재질이 없는 * 는 말하지 않는다", [{"match": "Steel"}, {"mid": 106, "match": "Steel"}, {"match": "*"}], (), {p: (700, E) for p in old}, ["!아무것도 바꾸지 않았다"]),
        ("★U-1 쓰는 파트가 없는 재질(108)을 지우면 번호를 말한다(미룬 결함 93)", [{"mid": 103}], (), {**old, 3: (103, E)}, ["[matdb] 쓰는 파트가 없는 재질 1 개를 지웠다 — MID=108"]),
        ("U-2 지운 재질이 없으면 말하지 않는다", [{"mid": 103}], (), {**old, 3: (103, E)}, ["!쓰는 파트가 없는 재질"]),
        ("★G-1 match_part 에 빈칸이 든 제목을 그대로 — 그 제목의 파트 둘", [{"match_part": "Alu Frame", "match": "Steel two"}], (), {**old, 1: (701, E), 4: (701, E)}, []),
        ("★G-2 대소문자 · 앞뒤 빈칸은 상관없다", [{"match_part": " alu FRAME ", "match": "Steel two"}], (), {**old, 1: (701, E), 4: (701, E)}, []),
        ("G-3 토막 맞춤은 그대로 — 토막이 모두 맞으면(차례 상관없이)", [{"match_part": "*Frame* Alu*", "match": "Steel two"}], (), {**old, 1: (701, E), 4: (701, E)}, []),
        ("G-4 제목의 앞 토막만 적은 것은 예전 그대로 맞지 않는다", [{"match_part": "Alu", "match": "Steel two"}, {"match_part": "Alu Fr", "match": "Steel two"}], (), old, ["No materials matched"]),
    ]
    try:
        plain = open(os.path.join(d, "m.k")).read()
        for name, rules, top, want, says in rows:
            with open(os.path.join(d, "m.k"), "w") as h:   # P-7 — 정의한 재질이 없는 107 을 가리키는 파트를 · U-1 — 쓰는 파트가 없는 재질 108 을 더한다
                more = "*PART\nBare box\n%10d%10d%10d\n" % (7, 1, 107) if "P-7" in name else "*MAT_ELASTIC_TITLE\nunused\n%10d%10s%10s%10s\n" % (108, "9.0e-9", "1000.0", "0.3") if "U-1" in name else ""
                h.write(plain.replace("*END", more + "*END"))
            for chain in (False, True):
                r = go(rules, chain, top)
                ok = (r[0] == 1 and r[1] is None if want is None else r[0] == 0 and r[1] == want) and all((s[1:] not in r[2]) if s[0] == "!" else s in r[2] for s in says)
                check("%s [%s]" % (name, "assemble" if chain else "단독"), ok, (r[0], r[1], r[2][-500:]))
        print("[도움말 사례 — 묶음 DB]")
        shutil.copy(os.path.join(REPO, "materials", "material_db.json"), os.path.join(d, "real.json"))
        with open(os.path.join(d, "c.yaml"), "w") as h:
            h.write('model: m.k\noutput: o.k\ndatabase: real.json\nmat_type: MAT_ELASTIC\nmaterials:\n  - mid: 101\n    match: "SUS304"\n')
        p = subprocess.run([b, "matdb", "c.yaml"], capture_output=True, text=True, timeout=300, cwd=d, encoding="utf-8", errors="replace")
        T = open(os.path.join(d, "o.k"), encoding="utf-8").read().split("\n") if p.returncode == 0 else []
        titles = [T[i + 1] for i, l in enumerate(T) if l.startswith("*MAT_ELASTIC_TITLE")]
        check('★M-20 mid + match: "SUS304" → 이름에 SUS304 가 든 재질이 들어간다', p.returncode == 0 and any("SUS304" in t for t in titles), (p.returncode, titles, p.stdout[-400:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%d FAIL / %d" % (len(FAILS), N[0]) if FAILS else "\nALL PASS — %d 항" % N[0])
    for f in FAILS:
        print("FAIL: " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
