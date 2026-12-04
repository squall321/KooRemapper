#!/usr/bin/env python3
# 두께 셸(*ELEMENT_TSHELL) 카드 기존 결함 — 두 줄 카드 읽기 · refine/split 의 육면체 쪼갬을 보는 회귀 시험(2026-12-04)
"""두께 셸 카드 기존 결함(사용자 결정 2026-12-04 「열셋 모두 고친다」 F4 · 6).

왜 이 시험이 있나.

  F4 리더는 *ELEMENT_TSHELL 을 솔리드처럼 읽어 「EID PID」 만 든 줄 뒤의 줄을 절점 줄로 끌어왔다(두 줄 꼴). Vol_I *ELEMENT_TSHELL 의
     Card 1 은 한 줄(EID PID N1-N8)뿐이고 정본 카드 걸음(elementCardSpan) · LS-DYNA 도 줄마다 카드로 읽는다 — info --strict 는 그 줄을
     「파트 N 이 정의되지 않았다」 로 내면서 리더(op · info 의 요소 수 · 3D 뷰어)는 요소를 보았다(StepForge forms.k 꼴 · 말뭉치 8 덱).

무엇을 보나(덱 — 솔리드 파트 1 · 한 줄 두께 셸 파트 2 · 두 줄 꼴 두께 셸 파트 3).
  R-1 ★info — 요소 수는 한 줄 카드만(1 + 2 = 3 · 예전 5) · --strict 는 두 줄 꼴의 절점 줄을 「정의되지 않은 파트」 로(그대로)
  R-2 ★modelmeta — 파트 3 의 요소 0(예전 2) · 파트 2 는 2

usage: test_tshell_card_defects.py <KooRemapper 바이너리>
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
PTS = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]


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


def read(path):
    return open(path, encoding="utf-8", errors="replace").read()


def node_line(nid, p):
    return "%8d%16.6f%16.6f%16.6f" % (nid, p[0], p[1], p[2])


def card(eid, pid, ns):
    return "%8d%8d" % (eid, pid) + "".join("%8d" % v for v in ns)


def deck_forms():
    """파트 1 — 솔리드 육면체 · 파트 2 — 한 줄 두께 셸 둘 · 파트 3 — 두 줄 꼴 두께 셸 둘(LS-DYNA 는 줄마다 카드로 읽는다)."""
    n = []
    for k, x0 in enumerate((0.0, 2.0, 3.0, 6.0, 7.0)):
        n += [node_line(10 * k + j + 1, (x0 + p[0], p[1], p[2])) for j, p in enumerate(PTS)]
    return "\n".join(["*KEYWORD", "*NODE"] + n + [
        "*PART", "solid", "         1         1         1",
        "*PART", "tshell one line", "         2         2         1",
        "*PART", "tshell two lines", "         3         2         1",
        "*SECTION_SOLID", "         1         1",
        "*SECTION_TSHELL", "         2         1       1.0         3",
        "*MAT_ELASTIC", "         1    7.8e-9  210000.0       0.3",
        "*ELEMENT_SOLID", card(1, 1, range(1, 9)),
        "*ELEMENT_TSHELL", card(2, 2, range(11, 19)), card(3, 2, range(21, 29)),
        "*ELEMENT_TSHELL", "%8d%8d" % (4, 3), "".join("%8d" % v for v in range(31, 39)),
        "%8d%8d" % (5, 3), "".join("%8d" % v for v in range(41, 49)),
        "*END", ""])


def modelmeta(binary, d, deck):
    write(os.path.join(d, "mm.yaml"), "model: %s\noutput: mm\ndetect: false\n" % deck)
    rc, out = run(binary, d, "modelmeta", "mm.yaml")
    fs = glob.glob(os.path.join(d, "mm*modelmeta*.json")) or glob.glob(os.path.join(d, "*modelmeta*.json"))
    j = json.load(open(fs[0])) if fs else {}
    for f in fs:
        os.remove(f)
    return rc, {p.get("pid"): p.get("n_elems") for p in j.get("parts", []) if isinstance(p, dict)}, out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="tshell_card_")
    try:
        write(os.path.join(d, "f.k"), deck_forms())
        print("[R-1] info — 두 줄 꼴 두께 셸")
        rc, out = run(binary, d, "info", "f.k")
        m = re.search(r"Elements:\s+(\d+)", out)
        check("R-1 ★리더 요소 수는 한 줄 카드만 — 3(예전 5)", m is not None and int(m.group(1)) == 3, out[-400:])
        rc, out = run(binary, d, "info", "f.k", "--strict")
        check("R-1 --strict 는 두 줄 꼴 절점 줄을 「파트 … 정의되지 않았습니다」 로(rc 1 그대로)",
              rc == 1 and len(re.findall(r"파트 (32|42) 이 정의되지 않았습니다", out)) == 2, out[-500:])
        print("[R-2] modelmeta")
        rc, parts, out = modelmeta(binary, d, "f.k")
        check("R-2 ★modelmeta 파트 3 요소 0 · 파트 2 요소 2", rc == 0 and parts.get(2) == 2 and not parts.get(3), (rc, parts, out[-300:]))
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
