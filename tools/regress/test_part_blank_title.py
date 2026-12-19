#!/usr/bin/env python3
# *PART 의 빈 제목 줄을 리더가 카드로 읽어(빈 제목) 그 파트를 잃지 않는지 보는 회귀 시험 — info 의 Parts · modelmeta 의 재질
"""리더(KFileReader)의 *PART 빈 제목(2026-12-19).

왜 이 시험이 있나.
  Vol_I *PART 는 Card 1(HEADING) · Card 2(PID SECID MID …)가 짝이고 빈 줄도 카드다 — 제목을 비워 둘 수 있다. 리더는 빈 줄을 건너뛰어 다음 줄
  (카드)을 제목으로 삼고 그 파트를 잃었다(`info` 의 Parts 가 하나 모자라고 modelmeta 의 그 파트 MID 가 0). 저장소 · /data 말뭉치 888 덱 가운데
  69 덱이 빈 제목으로 쓴다(KooCAE 낙하 덱 · DropSet PID 23 · 24). 이월 적용(indexParts) · extract-parts · 레시피 덱 반쪽은 이미 빈 줄을 카드로
  읽었다 — 리더만 달랐다.

무엇을 보나.
  P-1 빈 제목 파트 — info Parts 2 · modelmeta 의 그 파트 MID 2 · 제목 빈 글자
  P-2 제목 · 카드 사이 주석 — 빈 제목 뒤 `$$` 주석 줄이 와도 카드를 읽는다(DropSet 꼴)
  P-3 카드 뒤 떠돌이 빈 줄 — 다음 파트의 PID 는 그대로 읽는다(제목만 비게 된다 — LS-DYNA 도 그 빈 줄을 제목으로 읽는다)

usage: test_part_blank_title.py <KooRemapper 바이너리>
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[:300]))
    print("  %-70s %s" % (name[:70], "OK" if cond else "FAIL"))


def deck(part_lines):
    L = ["*KEYWORD", "*NODE"]
    k = 1
    for x0 in (0, 2):
        for z in (0, 1):
            for (x, y) in ((0, 0), (1, 0), (1, 1), (0, 1)):
                L.append("%8d%16.6f%16.6f%16.6f" % (k, x + x0, y, z))
                k += 1
    L += ["*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % n for n in range(1, 9)),
          "%8d%8d" % (2, 2) + "".join("%8d" % n for n in range(9, 17))]
    L += part_lines
    L += ["*SECTION_SOLID", "%10d%10d" % (1, 1),
          "*MAT_ELASTIC", "%10d%10.3g%10.3g%10.3g" % (1, 7.85e-9, 2.1e5, 0.3),
          "*MAT_ELASTIC", "%10d%10.3g%10.3g%10.3g" % (2, 7.85e-9, 7.0e4, 0.3), "*END"]
    return "\n".join(L) + "\n"


def card(pid, sec, mid):
    return "%10d%10d%10d" % (pid, sec, mid)


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def probe(binary, d, name, parts):
    with open(os.path.join(d, name + ".k"), "w") as f:
        f.write(deck(parts))
    rc, out = run(binary, d, "info", name + ".k")
    n = [l.split()[-1] for l in out.splitlines() if l.strip().startswith("Parts:")]
    with open(os.path.join(d, name + ".yaml"), "w") as f:
        f.write("model: %s.k\noutput: %s\n" % (name, name))
    rc2, out2 = run(binary, d, "modelmeta", name + ".yaml")
    try:
        mm = json.load(open(os.path.join(d, name + "_modelmeta.json"), encoding="utf-8"))
        mat = {p["pid"]: (p.get("title"), (p.get("material") or {}).get("mid")) for p in mm["parts"]}
    except (OSError, ValueError, KeyError):
        mat = {}
    return (n[0] if n else None), mat


def main(binary):
    d = tempfile.mkdtemp(prefix="kr_pbt_")
    try:
        n, mat = probe(binary, d, "p1", ["*PART", "named", card(1, 1, 1), "*PART", "", card(2, 1, 2)])
        check("P-1 빈 제목 파트 — info Parts 2", n == "2", n)
        check("P-1 modelmeta 의 PID 2 — MID 2 · 빈 제목", mat.get(2) == ("", 2), mat)
        n, mat = probe(binary, d, "p2", ["*PART", "named", card(1, 1, 1), "*PART", "", "$$     PID     SECID       MID", card(2, 1, 2)])
        check("P-2 빈 제목 뒤 주석 줄 — 카드를 읽는다(Parts 2 · MID 2)", n == "2" and mat.get(2) == ("", 2), (n, mat))
        n, mat = probe(binary, d, "p3", ["*PART", "named", card(1, 1, 1), "", "second", card(2, 1, 2)])
        check("P-3 카드 뒤 떠돌이 빈 줄 — 다음 파트 PID · MID 는 그대로(Parts 2)", n == "2" and mat.get(2, (None, None))[1] == 2 and mat.get(1) == ("named", 1), (n, mat))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("")
    if FAILS:
        print("FAILED %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  ✗ " + f)
        sys.exit(1)
    print("ALL PASS — %d 항" % len(OKS))


if __name__ == "__main__":
    main(os.path.abspath(sys.argv[1]))
