#!/usr/bin/env python3
# info --strict 가 두께 · OFFSET 덧카드(Card 2 · 3 · 4)가 빠진 *ELEMENT_SHELL_THICKNESS · _OFFSET 블록을 망가진 카드로 세는지 보는 회귀 시험(δ7a N10)
"""info --strict 와 셸 덧카드(δ7a N10 · 2026-12-06 — 441f5800 의 _DOF Card 5 와 같은 꼴).

왜 이 시험이 있나.

  `*ELEMENT_SHELL_THICKNESS` · `_BETA` · `_MCID` 는 요소마다 Card 2(THIC1-4 + BETA · MCID · 실수 칸 16)를, 중간절점이면 Card 3(THIC5-8)을,
  `_OFFSET` 은 Card 4(OFFSET)를 갖는다(Vol_I *ELEMENT_SHELL). 카드가 빠지면 LS-DYNA 는 다음 요소의 Card 1 을 그 카드로 읽는다. 예전 --strict 는
  파트 · 절점 참조가 다 있어 보여 그 덱을 지나보냈다. 말뭉치(저장소 339 · /data 554)에서 이 키워드가 든 덱 9 — 새 판 · 시작 판 rc 같음 · 새
  발견 0.

무엇을 보나.
  T-1 ★THICKNESS — 모든 요소의 Card 2 를 버린 블록 → strict rc 1 · 「셸 덧카드 … 빠졌다」
  T-2 ★THICKNESS — 마지막 요소만 Card 2 가 없다(블록이 끝난다) → rc 1
  T-3 ★OFFSET — Card 4 를 버린 블록 → rc 1
  T-4 ★THICKNESS 8 절점 셸 — Card 3(THIC5-8)을 버린 블록 → rc 1
  T-5 대조 — 바른 THICKNESS(16 칸 실수 · D 지수 · 빈 칸) · 콤마 Card 2 · THICKNESS_OFFSET · 8 절점 + Card 3 → rc 0 · 발견 없음
  T-6 대조 — LONG 덱(20 칸)은 단정하지 않는다(rc 0)
  시작 판(3c451cd4)에서 빨강 — ★.

usage: test_strict_shell_option_cards.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
WORD = "셸 덧카드(두께 Card 2 · 3 · OFFSET Card 4)가 빠졌다"


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-500:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def nd(i, x, y, z, w=8):
    return ("%" + str(w) + "d%16.6f%16.6f%16.6f") % (i, x, y, z) if w == 8 else "%20d%20.6f%20.6f%20.6f" % (i, x, y, z)


def deck(kw, cards, nodes8=False, head="*KEYWORD", w=8):
    n = [(1, 0, 0, 0), (2, 1, 0, 0), (3, 1, 1, 0), (4, 0, 1, 0), (5, 2, 0, 0), (6, 2, 1, 0), (7, .5, 0, 0), (8, 1, .5, 0), (9, .5, 1, 0), (10, 0, .5, 0)]
    L = [head, "*NODE"] + [nd(*p, w=w) for p in n] + [kw] + cards
    if w == 8:
        L += ["*PART", "s", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SHELL", "%10d%10d" % (1, 23 if nodes8 else 2), "     1.000     1.000     1.000     1.000"]
        L += ["*MAT_ELASTIC", "         1 7.850e-09  210000.0      0.30"]
    else:
        L += ["*PART", "s", "%20d%20d%20d" % (1, 1, 1), "*SECTION_SHELL", "%20d%20d" % (1, 2), "%20.3f%20.3f%20.3f%20.3f" % (1, 1, 1, 1)]
        L += ["*MAT_ELASTIC", "%20d%20.3e%20.1f%20.2f" % (1, 7.85e-9, 210000.0, 0.3)]
    return "\n".join(L + ["*END", ""])


C1 = "%8d%8d%8d%8d%8d%8d" % (1, 1, 1, 2, 3, 4)
C2 = "%8d%8d%8d%8d%8d%8d" % (2, 1, 2, 5, 6, 3)
TH = "%16.4f%16.4f%16.4f%16.4f" % (1.5, 1.5, 1.5, 1.5)
OFF = "%16.4f" % 0.25
Q8 = "%8d%8d%8d%8d%8d%8d%8d%8d%8d%8d" % (1, 1, 1, 2, 3, 4, 7, 8, 9, 10)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="strict_shopt_")
    try:
        def strict(tag, text):
            with open(os.path.join(d, tag + ".k"), "w", newline="\n") as f:
                f.write(text)
            return run(binary, d, "info", tag + ".k", "--strict")

        rc, out = strict("t1", deck("*ELEMENT_SHELL_THICKNESS", [C1, C2]))
        check("T-1 ★THICKNESS 의 Card 2 를 다 버림 → rc 1 · 「셸 덧카드 … 빠졌다」", rc == 1 and WORD in out, out[-500:])
        rc, out = strict("t2", deck("*ELEMENT_SHELL_THICKNESS", [C1, TH, C2]))
        check("T-2 ★마지막 요소만 Card 2 가 없다 → rc 1", rc == 1 and WORD in out and "블록이 덧카드 앞에서 끝난다" in out, out[-500:])
        rc, out = strict("t3", deck("*ELEMENT_SHELL_OFFSET", [C1, C2]))
        check("T-3 ★OFFSET 의 Card 4 를 버림 → rc 1", rc == 1 and WORD in out, out[-500:])
        rc, out = strict("t4", deck("*ELEMENT_SHELL_THICKNESS", [Q8, TH, C2, TH], nodes8=True))
        check("T-4 ★8 절점 셸의 Card 3(THIC5-8)을 버림 → rc 1", rc == 1 and WORD in out and "Card 3" in out, out[-500:])
        goods = [("THICKNESS 16 칸", deck("*ELEMENT_SHELL_THICKNESS", [C1, TH, C2, "%16s%16s%16s%16s" % ("1.5D+00", "", "1.5", "1.5")])),
                 ("콤마 Card 2", deck("*ELEMENT_SHELL_THICKNESS", [C1, "1.5,1.5,1.5,1.5", C2, "1.5,1.5,1.5,1.5,30.0"])),
                 ("THICKNESS_OFFSET", deck("*ELEMENT_SHELL_THICKNESS_OFFSET", [C1, TH, OFF, C2, TH, OFF])),
                 ("8 절점 + Card 3", deck("*ELEMENT_SHELL_THICKNESS", [Q8, TH, TH, C2, TH], nodes8=True))]
        bad = []
        for name, text in goods:
            rc, out = strict("g%d" % len(bad), text)
            if rc != 0 or WORD in out:
                bad.append((name, rc, out[-300:]))
        check("T-5 대조 — 바른 블록 넷 rc 0 · 발견 없음", not bad, bad)
        rc, out = strict("t6", deck("*ELEMENT_SHELL_THICKNESS", ["%20d%20d%20d%20d%20d%20d" % (1, 1, 1, 2, 3, 4), "%20d%20d%20d%20d%20d%20d" % (2, 1, 2, 5, 6, 3)],
                                    head="*KEYWORD LONG=Y", w=20))
        check("T-6 대조 — LONG 덱은 단정하지 않는다(발견 없음)", WORD not in out, out[-300:])
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f[:500])
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
