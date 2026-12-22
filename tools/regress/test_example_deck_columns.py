#!/usr/bin/env python3
# 저장소의 예제 · 시험 덱에서 *BOUNDARY_SPC 의 CID 칸과 *PART 의 SECID 칸이 밀리지 않았는지 훑는 회귀 시험
"""예제 · 시험 덱의 칸 밀림 (2026-12-22).

왜 이 시험이 있나.

  예제 · 시험 덱 38 개의 *BOUNDARY_SPC_NODE 가 CID 칸을 빼고 「NID DOFX DOFY …」 로 적혀 있었다. LS-DYNA 는 둘째 칸을 CID 로 읽으므로(Vol_I
  *BOUNDARY_SPC Card 1 — NID CID DOFX … DOFRZ) 정의 안 된 좌표계 1 을 가리키고 X · Y 만 묶는 덱이었다. 덱 15 개의 *PART 는 칸 폭이 어긋나 SECID 가
  비고 MID 자리에 SECID 가 들어 있었다. 우리 op 이 쓰는 SPC 카드는 모두 CID 를 쓴다(이 시험이 아니라 코드로 확인).

무엇을 보나 — examples · tests · materials 의 .k 전부.
  A. *BOUNDARY_SPC_NODE · _SET 의 CID 가 0 이 아니면 그 덱에 *DEFINE_COORDINATE 가 있다
  B. *PART 의 SECID 칸이 비었거나 0 인 줄이 없다(매개변수 & 는 뺀다)
  C. replace_test 의 두 원본을 info --strict 로 읽으면 *PART 줄까지 다 검사하고 미정의 0 건이다(밀린 덱은 그 줄을 검사하지 못했다)

usage: test_example_deck_columns.py <KooRemapper 바이너리>
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FAILS = []


def check(name, ok, detail=""):
    print("  %-92s %s" % (name, "OK" if ok else "FAIL"))
    if not ok:
        FAILS.append("%s   %s" % (name, detail))


def cells(ln, w):
    return [c.strip() for c in (ln.split(",") if "," in ln else [ln[a:a + w] for a in range(0, 8 * w, w)])]


def scan(path):
    """(SPC 카드 수, CID 가 뜬 SPC 줄, *PART 카드 수, SECID 가 빈 *PART 줄)."""
    L = open(path, encoding="utf-8", errors="replace").read().split("\n")
    w = 20 if any(re.match(r"\*KEYWORD.*LONG=Y", ln, re.I) for ln in L[:50]) else 10
    coord = any(ln.upper().startswith("*DEFINE_COORDINATE") for ln in L)
    spc, part, badspc, badpart, k, n = 0, 0, [], [], "", 0
    for i, ln in enumerate(L):
        if ln[:1] == "*":
            k, n = ln.split()[0].upper().rstrip("+-%"), 0
            continue
        if ln[:1] == "$" or not ln.strip() and k != "*PART" or "&" in ln:
            continue
        n += 1
        c = cells(ln, w)
        if k in ("*BOUNDARY_SPC_NODE", "*BOUNDARY_SPC_SET"):
            spc += 1
            if len(c) > 1 and c[1] not in ("", "0") and not coord:
                badspc.append(i + 1)
        elif k == "*PART" and n % 2 == 0 and ln.strip():
            part += 1
            if len(c) < 2 or c[1] in ("", "0"):
                badpart.append(i + 1)
    return spc, badspc, part, badpart


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    decks = [os.path.join(a, f) for top in ("examples", "tests", "materials") for a, _, fs in os.walk(os.path.join(ROOT, top)) for f in fs if f.endswith(".k")]
    nspc = npart = 0
    bs, bp = [], []
    for p in sorted(decks):
        s, x, q, y = scan(p)
        nspc, npart = nspc + s, npart + q
        rel = os.path.relpath(p, ROOT)
        bs += [(rel, i) for i in x]
        bp += [(rel, i) for i in y]
    check("A SPC 카드 %d 장 — 정의 안 된 CID 를 가리키는 줄 0" % nspc, nspc > 100 and not bs, (len(bs), bs[:5]))
    check("B *PART 카드 %d 장 — SECID 가 빈 줄 0" % npart, npart > 300 and not bp, (len(bp), bp[:5]))
    for rel in ("examples/replace_test/base_model.k", "examples/replace_test/tshell_base.k"):
        r = subprocess.run([binary, "info", "--strict", os.path.join(ROOT, rel)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        check("C %s — info --strict rc 0 · 참조 무결성 OK" % rel, r.returncode == 0 and "참조 무결성 OK" in r.stdout and "검사하지 않은 자리" not in r.stdout,
              (r.returncode, [ln for ln in r.stdout.splitlines() if "참조" in ln or "검사하지" in ln][:4]))
    print()
    if FAILS:
        print("--- 실패 %d건 ---" % len(FAILS))
        for f in FAILS:
            print("  " + f)
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
