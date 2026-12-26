#!/usr/bin/env python3
# database 가 이미 있는 출력 카드를 두 벌 내지 않는지 — 한 assemble 에 두 번 적은 것 · 인클루드에 든 것을 단독과 함께 잰다
"""**database 의 카드가 두 벌** (2026-12-26).

왜 이 시험이 있나 — database 는 덱에 이미 있는 `*DATABASE_…` 카드를 다시 넣지 않는다고 말한다. 그런데 주 덱의 글만 보아, 한 assemble 에 두 번 적으면 앞 op 이
더한 카드를 못 보고 같은 카드를 두 벌 냈고, 인클루드에 든 카드도 단독 · assemble 이 한 벌 더 냈다(모두 rc 0 · 말 없음).

무엇을 보나 — 카드마다 덱(주 덱 + 인클루드) 전체에서 한 번인지.
  D-1 ★한 assemble 에 같은 설정을 두 번 — 산출이 한 번 적은 것과 같은 카드 · 둘째가 그대로 둔 카드의 수를 말한다
  D-2 ★설정이 다르면 앞에 없는 카드만 더한다 — 값은 앞의 것이 남는다
  D-3 ★인클루드에 든 카드 — 단독 · assemble 이 건너뛴다. 그 파일의 `*END` 뒤에 적힌 것은 있는 카드가 아니다
  D-4 겹칠 것이 없으면 전과 같다 — 단독과 같은 카드 · 그대로 두었다는 말이 없다

usage: test_database_twice.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
FAILS, N = [], [0]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-600:]))


def cards(text):
    """{키워드: [첫 자료 줄 …]} — *DATABASE_ 카드만 · *END 까지"""
    out, cur = {}, None
    for l in (text or "").splitlines():
        if l[:1] == "*":
            cur = l.split()[0].upper()
            if cur == "*END":
                break
            if cur.startswith("*DATABASE_"):
                out.setdefault(cur, []).append(None)
        elif l[:1] != "$" and cur in out and out[cur][-1] is None:
            out[cur][-1] = l
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b, d = os.path.abspath(sys.argv[1]), tempfile.mkdtemp(prefix="dbt_")
    base = open(os.path.join(REPO, "examples", "disconnect", "two_hex_2part.k"), encoding="utf-8").read()
    ops = lambda *items: "base_model: m.k\noutput: o.k\noperations:\n" + "".join("  - type: database\n" + "".join("    %s\n" % x for x in it) for it in items)

    def run(cmd, text, deck=base, **files):
        for f in os.listdir(d):
            os.remove(os.path.join(d, f))
        for n, t in dict({"m.k": deck, "c.yaml": text}, **{k + ".k": v for k, v in files.items()}).items():
            open(os.path.join(d, n), "w", encoding="utf-8").write(t)
        p = subprocess.run([b, cmd, "c.yaml"], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
        o = os.path.join(d, "o.k")
        out = p.stdout + p.stderr
        return p.returncode, cards(open(o, encoding="utf-8").read()) if os.path.exists(o) else None, [l[l.index("이미 있는 카드"):] for l in out.splitlines() if "이미 있는 카드" in l], out
    try:
        alone = run("database", "model: m.k\noutput: o.k\npreset: drop\ndt: 1.0e-5\n")
        once = run("assemble", ops(["preset: drop", "dt: 1.0e-5"]))
        check("D-4 한 번 — 단독과 같은 카드 · 저마다 한 장 · 그대로 두었다는 말이 없다", once[0] == alone[0] == 0 and once[1] and sorted(once[1]) == sorted(alone[1]) and
              all(len(v) == 1 for v in once[1].values()) and not once[2], (once[0], alone[0], once[2], once[3][-300:]))
        n = len(once[1] or {})
        two = run("assemble", ops(["preset: drop", "dt: 1.0e-5"], ["preset: drop", "dt: 1.0e-5"]))
        check("D-1 ★같은 설정을 두 번 — 카드 %d 장이 저마다 한 장" % n, two[0] == 0 and two[1] == once[1], (two[0], {k: len(v) for k, v in (two[1] or {}).items() if len(v) > 1}))
        check("D-1 ★둘째가 그대로 둔 카드의 수를 말한다", len(two[2]) == 1 and two[2][0].startswith("이미 있는 카드 %d 개" % n), (two[2], two[3][-400:]))
        two = run("assemble", ops(["preset: minimal", "dt: 1.0e-5"], ["preset: drop", "dt: 2.0e-5"]))
        small = run("assemble", ops(["preset: minimal", "dt: 1.0e-5"]))
        check("D-2 ★minimal 뒤 drop — 앞에 없는 카드만 더한다", two[0] == 0 and two[1] and sorted(two[1]) == sorted(once[1]) and all(len(v) == 1 for v in two[1].values()), (two[0], two[3][-300:]))
        check("D-2 ★앞의 값이 남고 뒤의 값은 새 카드에만", two[1] and all(two[1][k] == v for k, v in small[1].items()) and "2e-05" in two[1]["*DATABASE_NODOUT"][0], two[1])

        sub = "*KEYWORD\n*DATABASE_GLSTAT\n   1.00E-4         0         0         1\n*DATABASE_BINARY_D3PLOT\n   1.00E-3\n*END\n*DATABASE_NODOUT\n   1.00E-4\n"
        host = base.replace("*KEYWORD\n", "*KEYWORD\n*INCLUDE\nsub.k\n", 1)
        assert host != base
        for how, r in (("단독", run("database", "model: m.k\noutput: o.k\npreset: drop\ndt: 1.0e-5\n", host, sub=sub)), ("assemble", run("assemble", ops(["preset: drop", "dt: 1.0e-5"]), host, sub=sub))):
            check("D-3 ★%s — 인클루드에 든 두 카드는 더하지 않는다" % how, r[0] == 0 and r[1] and not {"*DATABASE_GLSTAT", "*DATABASE_BINARY_D3PLOT"} & set(r[1]), (r[0], sorted(r[1] or {}), r[3][-300:]))
            check("D-3 %s — 나머지는 다 더한다(그 파일의 *END 뒤에 적힌 NODOUT 도)" % how, r[1] and set(once[1]) - set(r[1]) <= {"*DATABASE_GLSTAT", "*DATABASE_BINARY_D3PLOT"} and all(len(v) == 1 for v in r[1].values()),
                  sorted(set(once[1]) - set(r[1] or {})))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d — %d 항" % (len(FAILS), N[0]))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % N[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
