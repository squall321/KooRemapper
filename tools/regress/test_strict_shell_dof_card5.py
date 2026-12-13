#!/usr/bin/env python3
# info --strict 가 Card 5(NS1-NS4)가 빠진 *ELEMENT_SHELL_DOF 를 망가진 카드로 잡는지 보는 회귀 시험(2026-12-04 · F5)
"""셸 `_DOF` 의 Card 5 빠짐(사용자 결정 2026-12-04 「열셋 모두 고친다」 F5).

왜 이 시험이 있나.

  *ELEMENT_SHELL_DOF 는 요소마다 Card 5(NS1-NS4 — 칸 1 · 2 는 빈칸 · Vol_I 162243-162261)가 꼭 온다. Card 5 가 빠진 덱은 LS-DYNA 가 다음
  요소의 Card 1 을 Card 5 로 읽는다(요소가 반으로 준다 · 그 절점을 스칼라 절점으로 묶는다). e485f2d9 전의 quad8 · tria6 · 셸 내림이 바로
  그 덱(Card 5 를 버린 _DOF 블록)을 rc 0 으로 냈는데 info --strict 도 그 덱을 지나보냈다 — 파트 · 절점 참조는 다 있어 보인다.

무엇을 보나.
  S-1 ★Card 5 를 다 버린 블록(요소 넷 · Card 1 만) — --strict rc 1 · 「Card 5 … 빠졌다」
  S-2 ★마지막 요소의 Card 5 만 없다(블록이 Card 5 앞에서 끝난다) — rc 1
  S-3 대조 — 바른 블록(칸 1 · 2 빈칸) · 칸 1 · 2 에 0 을 쓴 블록 · 콤마 Card 5 는 rc 0

usage: test_strict_shell_dof_card5.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


def deck(dof_rows):
    pts = [(0, 0, 0), (1, 0, 0), (2, 0, 0), (0, 1, 0), (1, 1, 0), (2, 1, 0), (0, 2, 0), (1, 2, 0), (2, 2, 0)]
    return "\n".join(["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (i + 1, *p) for i, p in enumerate(pts)] +
                     ["*NODE_SCALAR", "%8d%5d" % (901, 1), "%8d%5d" % (902, 1)] +
                     ["*ELEMENT_SHELL_DOF"] + dof_rows +
                     ["*PART", "quads", "%10d%10d%10d" % (1, 1, 1),
                      "*SECTION_SHELL", "%10d%10d" % (1, 16), "%10.3f%10.3f%10.3f%10.3f" % (0.1, 0.1, 0.1, 0.1),
                      "*MAT_ELASTIC", "%10d%10.3e%10.1f%10.2f" % (1, 7.85e-9, 210000.0, 0.3), "*END", ""])


C1 = ["%8d%8d%8d%8d%8d%8d" % (1, 1, 1, 2, 5, 4), "%8d%8d%8d%8d%8d%8d" % (2, 1, 2, 3, 6, 5),
      "%8d%8d%8d%8d%8d%8d" % (3, 1, 4, 5, 8, 7), "%8d%8d%8d%8d%8d%8d" % (4, 1, 5, 6, 9, 8)]
NS = "%16s%8d%8d%8d%8d" % ("", 901, 902, 0, 0)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="strict_sdof_")
    try:
        cases = {
            "good": [r for c in C1 for r in (c, NS)],
            "zeros": [r for c in C1 for r in (c, "%8d%8d%8d%8d%8d%8d" % (0, 0, 901, 902, 0, 0))],
            "comma": [r for c in C1 for r in (c, ",,901,902,0,0")],
            "nocard5": list(C1),
            "lastmissing": [r for c in C1[:3] for r in (c, NS)] + [C1[3]],
        }
        for k, rows in cases.items():
            write(os.path.join(d, k + ".k"), deck(rows))
        print("[S-1] Card 5 를 다 버린 블록")
        rc, out = run(binary, d, "info", "nocard5.k", "--strict")
        check("S-1 ★--strict rc 1 · 「Card 5 … 빠졌다」", rc == 1 and "Card 5" in out and "빠졌다" in out, out[-500:])
        print("[S-2] 마지막 요소의 Card 5 만 없다")
        rc, out = run(binary, d, "info", "lastmissing.k", "--strict")
        check("S-2 ★--strict rc 1 · 「Card 5 … 빠졌다 1건」", rc == 1 and "빠졌다 1건" in out, out[-500:])
        print("[S-3] 대조")
        for k in ("good", "zeros", "comma"):
            rc, out = run(binary, d, "info", k + ".k", "--strict")
            check("S-3 %s — --strict rc 0 · Card 5 글 없음" % k, rc == 0 and "Card 5" not in out, out[-400:])
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f[:400])
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
