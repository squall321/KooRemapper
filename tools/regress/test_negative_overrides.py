#!/usr/bin/env python3
# implicit · relax 의 덮는 칸(dctol · dt0 · drtol …)에 음수를 적으면 쓰지 않는다고 말하는지 보는 회귀 시험
"""**level 의 값을 덮는 칸의 음수** (2026-12-26).

왜 이 시험이 있나 — implicit 의 `dctol` · `dt0` 와 relax 의 `drtol` 같은 칸은 0 보다 큰 수만 level 이 정한 값을 덮는다. LS-DYNA 카드에서 음수는 곡선 번호를 뜻하는
칸이 있어(`*CONTROL_IMPLICIT_SOLUTION` 의 DCTOL · ECTOL · RCTOL — Vol_I) 그렇게 적을 수 있는데, 아무 말 없이 level 의 값을 적었다(rc 0).

무엇을 보나.
  N-1 ★칸마다 — 음수면 [WARN] 한 줄에 그 칸과 값 · level · 산출은 그 칸을 적지 않은 것과 같다
  N-2 ★여러 칸 — 한 줄에 모두
  N-3 0 과 양수에는 이 말이 없다 — 양수는 산출에 들어간다 · 음수가 뜻이 있는 칸(nsolvr: -2)도 말이 없다
  N-4 strip: true 는 그 칸을 쓰지 않으므로 말이 없다
  N-5 ★implicit 의 endtime: 0 — 시간 간격(DT0 · DTMAX)이 그 몫이라 0 이 됐다. 이제 [WARN] 한 줄 · 산출은 적지 않은 것과 같다(덱의 ENDTIM 이 있든 0 이든 없든 · LONG 도)

usage: test_negative_overrides.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import STEEL, Grid, deck as small, rows  # noqa: E402

REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
FAILS, N = [], [0]
# 명령 → {칸: 0 보다 큰 보기 값}
KEYS = {
    "implicit": {"endtime": "2.5", "dctol": "0.0123", "ectol": "0.0234", "rctol": "0.0345", "dt0": "0.00456", "dtmax": "0.0567", "kfail": "7", "lsolvr": "30", "stab_scale": "0.0678"},
    "relax": {"endtime": "2.5", "nrcyck": "123", "drtol": "0.0123", "drfctr": "0.876", "tssfdr": "0.765", "irelal": "1", "edttl": "0.0234"},
}
EXTRA = {"implicit": "stab: true\n", "relax": ""}   # stab_scale 은 stab 이 켜졌을 때 쓴다


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-600:]))


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b, d = os.path.abspath(sys.argv[1]), tempfile.mkdtemp(prefix="neg_")
    deck = open(os.path.join(REPO, "examples", "disconnect", "two_hex_2part.k"), encoding="utf-8").read()
    if "*CONTROL_TERMINATION" not in deck:
        deck = deck.replace("*KEYWORD\n", "*KEYWORD\n*CONTROL_TERMINATION\n%10s\n" % "0.5", 1)

    def run(cmd, keys, level=3):
        for f in os.listdir(d):
            os.remove(os.path.join(d, f))
        text = "model: m.k\noutput: o.k\nlevel: %d\n%s" % (level, EXTRA[cmd]) + "".join("%s: %s\n" % kv for kv in keys)
        for n, t in (("m.k", deck), ("c.yaml", text)):
            open(os.path.join(d, n), "w", encoding="utf-8").write(t)
        p = subprocess.run([b, cmd, "c.yaml"], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
        o = os.path.join(d, "o.k")
        out = p.stdout + p.stderr
        return p.returncode, open(o, encoding="utf-8").read() if os.path.exists(o) else None, [l.strip() for l in out.splitlines() if "음수는 쓰지 않는다" in l], out
    try:
        for cmd, keys in KEYS.items():
            base = run(cmd, [])
            check("%s — 칸을 적지 않은 산출이 있다 · 음수 말이 없다" % cmd, base[0] == 0 and base[1] and not base[2], base[3])
            for k, good in keys.items():
                r = run(cmd, [(k, "-5")])
                check("N-1 ★%s %s: -5 — [WARN] 한 줄 · 산출은 적지 않은 것과 같다" % (cmd, k),
                      r[0] == 0 and r[1] == base[1] and len(r[2]) == 1 and r[2][0].startswith("[WARN] [%s] %s: -5 — " % (cmd, k)) and "level 3 의 값" in r[2][0], (r[0], r[1] == base[1], r[2], r[3][-300:]))
                z, p = run(cmd, [(k, "0")]), run(cmd, [(k, good)])
                check("N-3 %s %s: 0 · %s — 말이 없다 · 양수는 산출에 들어간다" % (cmd, k, good), z[0] == p[0] == 0 and not z[2] and not p[2] and p[1] != base[1], (z[0], p[0], z[2], p[2], p[1] == base[1]))
            r = run(cmd, [(k, "-1") for k in keys])
            check("N-2 ★%s 의 모든 칸이 음수 — 한 줄에 모두 · 산출은 적지 않은 것과 같다" % cmd,
                  r[0] == 0 and r[1] == base[1] and len(r[2]) == 1 and all(" %s: -1" % k in r[2][0] for k in keys), (r[0], r[2], r[3][-300:]))
            s = run(cmd, [("strip", "true")] + [(k, "-1") for k in keys])
            check("N-4 %s strip: true — 말이 없다" % cmd, s[0] == 0 and not s[2], (s[0], s[2], s[3][-300:]))
        r = run("implicit", [("nsolvr", "-2")])
        check("N-3 implicit nsolvr: -2 — 뜻이 있는 음수다 · 말이 없고 산출에 들어간다", r[0] == 0 and not r[2] and r[1] != run("implicit", [])[1], (r[0], r[2], r[3][-300:]))

        def gaps(text):
            """산출의 DT0 · DTMAX — (수, 수)"""
            L = text.splitlines()
            w = 20 if "LONG=Y" in L[0] else 10
            card = lambda kw: next(l for l in L[next(i for i, l in enumerate(L) if l.startswith(kw)) + 1:] if l[:1] != "$")
            return float(card("*CONTROL_IMPLICIT_GENERAL")[w:2 * w]), float(card("*CONTROL_IMPLICIT_AUTO")[4 * w:5 * w])

        for fmt in ("표준", "LONG"):
            for name, card in (("ENDTIM 0.5", ["*CONTROL_TERMINATION", ("c", "0.5")]), ("ENDTIM 0", ["*CONTROL_TERMINATION", ("c", "0.0")]), ("ENDTIM 없음", [])):
                g = Grid()
                deck = small(card + ["*PART", "a", ("c", 1, 1, 1), "*SECTION_SOLID", ("c", 1, 1)] + STEEL + ["*ELEMENT_SOLID"] + rows(1, 1, g.hexa(0, 0, 0)), g, fmt)
                base, r = run("implicit", []), run("implicit", [("endtime", "0")])
                w = [l for l in r[3].splitlines() if "[WARN] [implicit] endtime: 0 은 쓰지 않는다" in l]
                check("N-5 ★%s · 덱의 %s · endtime: 0 — [WARN] 한 줄 · DT0 · DTMAX 가 0 보다 크다 · 산출은 적지 않은 것과 같다" % (fmt, name),
                      r[0] == base[0] == 0 and len(w) == 1 and r[1] == base[1] and min(gaps(r[1])) > 0, (r[0], w, r[1] == base[1], gaps(r[1]) if r[1] else None))
        s = run("implicit", [("strip", "true"), ("endtime", "0")])
        check("N-5 strip: true — 그 칸을 쓰지 않으므로 말이 없다", s[0] == 0 and "endtime: 0" not in s[3], (s[0], s[3][-300:]))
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
