#!/usr/bin/env python3
# matdb 의 match_part 글롭이 쉘 글롭과 같은지 · 인클루드 파일의 재질과 파트를 두면 말하는지 재는 회귀 시험(2026-12-23)
"""**matdb — match_part 의 끝 글자 · 인클루드에 남은 재질** (2026-12-23).

왜 이 시험이 있나.

  · `match_part: "*A"` 가 제목 「tape A」 의 파트를 고르지 않았다 — 마지막 토막을 처음 나온 자리(tape 의 a)에서만 찾고 끝이 아니라고 버렸다.
  · matdb 는 주 덱의 카드만 고친다. 그런데 `match: "*"` · 이름 규칙 · 규칙 없음은 인클루드 파일의 재질을, match_part 는 인클루드 파일의 파트를 말없이 두었다
    (rc 0 — 모두 바꾼 줄 안다). `mid:` 와 `target_pid` 는 전부터 rc 1 로 말한다.
무엇을 보나
  G 글롭 — 글자 a · b 로 된 제목 서른(네 글자까지) × a · b · * 로 된 틀 서른여섯(세 글자까지) + 긴 틀 몇. 고른 파트가 파이썬 fnmatch 와 같다
  T 빈칸으로 나눈 토막은 저마다 제목 전체에 견준다 · 대소문자는 가리지 않는다
  I 인클루드 — 규칙이 맞는 재질 · 파트가 거기 있으면 [WARN] 한 줄이 그 번호를 댄다. 맞는 것이 없으면 · 펼치면(flatten_includes) · 주 덱에 다 있으면 말하지 않는다

usage: test_matdb_glob_include.py <KooRemapper 바이너리>
"""
import fnmatch
import importlib.util
import itertools
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("wild", os.path.join(HERE, "test_matdb_wildcard.py"))
W = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(W)
FAILS, N = [], [0]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:900]))


def parts_deck(titles):
    o = ["*KEYWORD", "*SECTION_SOLID", "%10d%10d" % (1, 1), "*MAT_ELASTIC", "%10d%10s%10s%10s" % (1, "9.0e-9", "1000.0", "0.3")]
    for p, t in enumerate(titles, 1):
        o += ["*PART", t, "%10d%10d%10d" % (p, 1, 1)]
    return "\n".join(o + ["*END"]) + "\n"


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b, d = os.path.abspath(sys.argv[1]), tempfile.mkdtemp(prefix="mdglob_")
    put = lambda f, t: open(os.path.join(d, f), "w").write(t)
    put("db.json", W.db())

    def go(model, body, chain=False, head=""):
        body = "database: db.json\nmat_type: MAT_ELASTIC\n" + body
        put("c.yaml", "%smodel: %s\noutput: o.k\n%s" % (head, model, body) if not chain else
            "%sbase_model: %s\noutput: o.k\noperations:\n  - type: matdb\n%s" % (head, model, re.sub(r"(?m)^(?=.)", "    ", body)))
        p = subprocess.run([b, "assemble" if chain else "matdb", "c.yaml"], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
        return p.returncode, p.stdout + p.stderr

    def picked(titles, pattern):
        put("p.k", parts_deck(titles))
        rc, out = go("p.k", "materials:\n  - match_part: \"%s\"\n    match: \"AL70\"\n" % pattern)
        return {m.group(1) for m in re.finditer(r'part "([^"]*)" \(MID', out)} if rc == 0 else "rc %d %s" % (rc, out[-200:])

    try:
        print("[G] 글롭 = fnmatch")
        titles = ["".join(x) for n in range(1, 5) for x in itertools.product("ab", repeat=n)]
        pats = [q for q in ("".join(x) for n in range(1, 4) for x in itertools.product("ab*", repeat=n)) if q.strip("*")] + ["*a*b", "a*ba", "*ab*a", "a*a*a", "*b*b*b"]
        bad = [(q, sorted(got ^ want)[:4] if isinstance(got, set) else got) for q in pats
               for got, want in [(picked(titles, q), {t for t in titles if fnmatch.fnmatchcase(t, q)})] if got != want]
        check("G 틀 %d x 제목 %d — 고른 파트가 같다" % (len(pats), len(titles)), not bad, "%d 틀이 다르다 %s" % (len(bad), bad[:5]))
        print("[T] 제목 그대로의 사례")
        real = ["tape A", "tape B", "Camera CAM", "CAM camera", "A"]
        for q, want in (("*A", {"tape A", "CAM camera", "A"}), ("tape*A", {"tape A"}), ("*tape* *A", {"tape A"}), ("*cam", {"Camera CAM"}),
                        ("*CAM* *A", {"CAM camera"}), ("Tape b", {"tape B"}), ("A", {"A"})):
            got = picked(real, q)
            check("T match_part \"%s\" → %s" % (q, ", ".join(sorted(want))), got == want, got)

        print("[I] 인클루드 파일의 재질 · 파트")
        whole = W.deck()
        m, p5, e = whole.index("*MAT_ELASTIC_TITLE\nGlass"), whole.index("*PART\nMystery"), whole.index("*END")
        first = whole.index("*MAT_ELASTIC_TITLE")
        put("whole.k", whole)
        put("mat.k", "*KEYWORD\n" + whole[m:e] + "*END\n")
        put("split.k", whole[:m] + "*INCLUDE\nmat.k\n*END\n")
        put("deep.k", "*KEYWORD\n*INCLUDE\nmat.k\n*END\n")
        put("split2.k", whole[:m] + "*INCLUDE\ndeep.k\n*END\n")
        put("part.k", "*KEYWORD\n" + whole[p5:first] + "*END\n")
        put("splitp.k", whole[:p5] + whole[first:e] + "*INCLUDE\npart.k\n*END\n")
        put("many.k", "*KEYWORD\n" + "".join("*MAT_ELASTIC\n%10d%10s%10s%10s\n" % (k, "9.0e-9", "1000.0", "0.3") for k in range(201, 214)) + "*END\n")
        put("splitm.k", whole[:e] + "*INCLUDE\nmany.k\n*END\n")
        rule = lambda *r: "materials:\n" + "".join("  - %s\n" % x for x in r)
        line = lambda out: [l for l in out.splitlines() if "인클루드 파일의" in l and "그대로 두었다" in l]
        rows = [
            ("match \"*\" — 재질 둘을 댄다", "split.k", rule('match: "*"'), "재질 2 개(MID 103, 105)"),
            ("match \"*\" 를 앞에 적어도", "split.k", rule('match: "*"', 'match: "Alu"'), "재질 2 개(MID 103, 105)"),
            ("규칙 없음(모두 자동)", "split.k", "", "재질 2 개(MID 103, 105)"),
            ("이름 규칙 — 맞는 것만", "split.k", rule('match: "lass"'), "재질 1 개(MID 103)"),
            ("인클루드의 인클루드", "split2.k", rule('match: "*"'), "재질 2 개(MID 103, 105)"),
            ("match_part — 인클루드의 파트", "splitp.k", rule('match_part: "Myst*"\n    match: "AL70"'), "파트 1 개(PID 5)"),
            ("열 개가 넘으면 앞의 열만", "splitm.k", rule('match: "*"'), "재질 13 개(MID 201, 202, 203, 204, 205, 206, 207, 208, 209, 210 …)"),
            ("이름 규칙이 인클루드의 것과 맞지 않으면 말이 없다", "split.k", rule('match: "oc"'), None),
            ("match_part 가 주 덱의 파트만 맞으면 말이 없다", "splitp.k", rule('match_part: "*Frame*"\n    match: "AL70"'), None),
            ("주 덱에 다 있으면 말이 없다", "whole.k", rule('match: "*"'), None),
        ]
        for name, model, body, want in rows:
            for chain in (False, True):
                rc, out = go(model, body, chain)
                l = line(out)
                ok = rc == 0 and (not l if want is None else len(l) == 1 and want in l[0] and "[WARN]" in l[0] and "flatten_includes" in l[0])
                check("I %s [%s]" % (name, "assemble" if chain else "단독"), ok, "rc %d %s %s" % (rc, l, out[-200:]))
        for chain in (False, True):
            rc, out = go("split.k", "target_pid: 1\n" + rule('match: "*"'), chain)
            check("I 파트를 고르면 다른 파트의 인클루드 재질은 말하지 않는다 [%s]" % ("assemble" if chain else "단독"), rc == 0 and not line(out), "rc %d %s" % (rc, line(out) or out[-200:]))
        rc, out = go("split.k", rule('match: "*"'), True, "flatten_includes: true\n")
        got = W.got(os.path.join(d, "o.k"))
        check("I flatten_includes 로 펼치면 말이 없고 그 재질도 바뀐다", rc == 0 and not line(out) and got[3][0] == 703, "rc %d %s %s" % (rc, line(out), got))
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
