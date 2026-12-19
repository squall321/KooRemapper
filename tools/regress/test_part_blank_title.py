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
  P-4 ~ P-6 matswap 의 *PART 훑기(검토 D12 — mw_getPartInfo · mw_getAllPartPids · mw_getPidsByMid · mw_isSharedExcludeSet · md_partThermalRefs)도
      빈 제목 파트를 잃지 않는다 — pid: 2 · swap_all · mids: [2, 3](예전엔 「PID 2 not found」 rc 1 · 「swap_all: 2 parts」 · 「found 1 part(s)」)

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
        # matswap — 세 파트 덱(PID 2 만 빈 제목) · 저장소 materials/rubber.k 번들
        L = ["*KEYWORD", "*NODE"]
        k = 1
        for x0 in (0, 2, 4):
            for z in (0, 1):
                for (x, y) in ((0, 0), (1, 0), (1, 1), (0, 1)):
                    L.append("%8d%16.6f%16.6f%16.6f" % (k, x + x0, y, z))
                    k += 1
        L += ["*ELEMENT_SOLID"] + ["%8d%8d" % (q, q) + "".join("%8d" % v for v in range(8 * (q - 1) + 1, 8 * q + 1)) for q in (1, 2, 3)]
        L += ["*PART", "first", card(1, 1, 1), "*PART", "", card(2, 1, 2), "*PART", "third", card(3, 1, 3), "*SECTION_SOLID", "%10d%10d" % (1, 1)]
        for m in (1, 2, 3):
            L += ["*MAT_ELASTIC", "%10d%10.3g%10.3g%10.3g" % (m, 7.85e-9, 2.1e5, 0.3)]
        with open(os.path.join(d, "m.k"), "w") as f:
            f.write("\n".join(L + ["*END"]) + "\n")
        repo = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
        shutil.copy(os.path.join(repo, "materials", "rubber.k"), os.path.join(d, "rubber.k"))

        def swap(name, line):
            with open(os.path.join(d, name + ".yaml"), "w") as f:
                f.write("model: m.k\noutput: %s_out.k\nswaps:\n  - bundle: rubber.k\n    %s\n" % (name, line))
            rc_, out_ = run(binary, d, "matswap", name + ".yaml")
            cards_ = {}
            path = os.path.join(d, name + "_out.k")
            if os.path.exists(path):
                ls = open(path).read().split("\n")
                for i, l in enumerate(ls):
                    if l.strip().upper() == "*PART":
                        j = i + 1
                        while ls[j].startswith("$"):
                            j += 1
                        cards_[int(ls[j + 1][:10])] = (ls[j].strip(), int(ls[j + 1][20:30]))
            return rc_, out_, cards_

        rc, out, cards_ = swap("pid2", "pid: 2")
        check("P-4 matswap pid: 2(빈 제목 파트) — rc 0 · 그 파트를 찾는다", rc == 0 and "not found" not in out and 2 in cards_, (rc, out[-200:], cards_))
        rc, out, cards_ = swap("all", "swap_all: true")
        check("P-5 matswap swap_all — 세 파트 모두(빈 제목 파트 포함)", rc == 0 and "swap_all: 3 parts" in out and len({m for _t, m in cards_.values()}) == 1 and
              cards_.get(2, ("", 2))[1] != 2, (rc, out[-200:], cards_))
        rc, out, cards_ = swap("mids", "mids: [2, 3]")
        check("P-6 matswap mids: [2, 3] — 두 파트(빈 제목 PID 2 포함)의 MID 를 바꾼다 · PID 1 은 그대로",
              rc == 0 and cards_.get(1, (None, 0))[1] == 1 and cards_.get(2, (None, 2))[1] != 2 and cards_.get(3, (None, 3))[1] != 3, (rc, out[-200:], cards_))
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
