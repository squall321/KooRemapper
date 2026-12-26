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
  D. extract-parts 예제의 요소가 꼬이지 않았다 — 솔리드의 여덟 모서리와 셸의 네 모서리가 모두 바로 돈다(2026-12-26 — 절점 목록이 한 칸 밀려 육면체 둘의 부피가 음수이고 셸은
     나비꼴이었다)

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


def turned(folder, files):
    """(요소 수, 모서리 하나라도 거꾸로 도는 요소) — 절점 · 솔리드(두 줄) · 셸(한 줄) 카드만 읽는다."""
    nodes, elems, k, eid = {}, {}, "", 0
    for ln in "\n".join(open(os.path.join(folder, f), encoding="utf-8").read() for f in files).split("\n"):
        c = ln.split()
        if ln[:1] == "*":
            k, eid = c[0], 0
        elif ln[:1] == "$" or not c:
            continue
        elif k == "*NODE":
            nodes[int(c[0])] = [float(v) for v in c[1:4]]
        elif k == "*ELEMENT_SHELL":
            elems[int(c[0])] = [int(v) for v in c[2:6]]
        elif k == "*ELEMENT_SOLID" and not eid:
            eid = int(c[0])
        elif k == "*ELEMENT_SOLID":
            elems[eid], eid = [int(v) for v in c], 0
    minus = lambda a, b: [x - y for x, y in zip(a, b)]
    cross = lambda a, b: [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
    bad = []
    for e, ns in elems.items():
        x = [nodes[n] for n in ns]
        if len(x) == 4:
            turn = [cross(minus(x[(i + 1) % 4], x[i]), minus(x[(i + 3) % 4], x[i]))[2] for i in range(4)]
        else:
            turn = [sum(a * b for a, b in zip(cross(minus(x[p], x[i]), minus(x[q], x[i])), minus(x[r], x[i])))
                    for i, p, q, r in ((0, 1, 3, 4), (1, 2, 0, 5), (2, 3, 1, 6), (3, 0, 2, 7), (4, 7, 5, 0), (5, 4, 6, 1), (6, 5, 7, 2), (7, 6, 4, 3))]
        if min(turn) <= 0:
            bad.append(e)
    return len(elems), bad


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
    n, bad = turned(os.path.join(ROOT, "examples", "extract-parts"), ("assembly.k", "part2_include.k"))
    r = subprocess.run([binary, "info", os.path.join(ROOT, "examples/extract-parts/assembly.k")], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    check("D examples/extract-parts/assembly.k — 요소 %d 개가 꼬이지 않았다 · info 가 음수 야코비안을 말하지 않는다" % n,
          n == 3 and not bad and r.returncode == 0 and "All elements have positive Jacobian" in r.stdout, (n, bad, r.stdout[-300:]))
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
