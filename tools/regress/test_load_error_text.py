#!/usr/bin/env python3
# load 가 하중을 걸지 못할 때 오류 줄에 까닭을 적는지 재는 회귀 시험
"""load 의 오류 글 (2026-12-23).

무엇이 문제였나.

  load 의 다섯 자리가 까닭을 화면에만 적고 빈 글로 끝나, 오류 줄이 `[ERROR]` 뿐이었다(rc 1). 작업의 오류 칸 · MCP 의 답에는 까닭이 실리지 않았다.

무엇을 보나.  단독 load 와 assemble 의 load 가 저마다 — rc 1 · 산출 없음 · `[ERROR]` 줄에 까닭과 「출력 파일을 쓰지 않았습니다」
  파트 이름이 덱에 없다 · part 가 없다 · direction 이 없다 · set_id 가 없다 · 비춘 넓이가 0 이다 · 고른 면의 절점이 덱에 없다

usage: test_load_error_text.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_load_tied_select as T  # noqa: E402 — 같은 덱(육면체 셋 · 세그먼트 세트 41 은 파트 1 의 윗면)

FAILS = []
CASES = (("이름이 덱에 없다", ["part: NO_SUCH", "mode: normal_pressure"], "제목에 「NO_SUCH」 가 든 *PART 가 주 덱에 없다"),
         ("part 가 없다", ["mode: normal_pressure"], "loads[] 항목에 part 가 없다"),
         ("direction 이 없다", ["part: 1", "mode: pressure"], "mode: pressure 에는 direction 이 필요하다"),
         ("set_id 가 없다", ["part: 1", "mode: pressure", "direction: [0, 0, 1]", "select: set"], "select: set 에는 set_id 가 필요하다"),
         ("비춘 넓이가 0", ["part: 1", "mode: force", "direction: [1, 0, 0]", "select: set", "set_id: 41"], "direction 에 비춘 넓이가 0"),
         ("좌표가 없다", ["part: 1", "mode: force", "direction: [0, 0, 1]", "select: set", "set_id: 49"], "고른 면의 절점 좌표를 찾지 못해"))


def check(name, cond, detail=""):
    print("  %-96s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-600:]))


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="lderr_")
    try:
        with open(os.path.join(d, "m.k"), "w") as f:
            f.write("\n".join(T.Form("std").mesh() + ["*SET_SEGMENT", T.Form("std").card(49), T.Form("std").card(901, 902, 903, 904), "*END"]) + "\n")
        for name, keys, why in CASES:
            item = ["- value: 1.0"] + ["  " + k for k in keys]
            for way, head, ind in (("load", "model: m.k\noutput: o.k\nloads:\n", "  "), ("assemble", "base_model: m.k\noutput: o\noperations:\n  - type: load\n    loads:\n", "      ")):
                with open(os.path.join(d, "c.yaml"), "w") as f:
                    f.write(head + "".join(ind + l + "\n" for l in item))
                p = subprocess.run([binary, way, "c.yaml"], cwd=d, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
                tail = [l.partition("[ERROR]")[2] for l in (p.stdout + p.stderr).splitlines()]   # 표지 뒤의 글 — 까닭을 화면에 따로 찍은 것은 세지 않는다
                err = [l for l in tail if why in l and "출력 파일을 쓰지 않았습니다" in l]
                check("%s · %s" % (way, name), p.returncode == 1 and len(err) == 1 and not os.path.exists(os.path.join(d, "o.k")), (p.returncode, p.stdout + p.stderr))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%s" % ("FAILED %d" % len(FAILS) if FAILS else "ALL PASS"))
    for f in FAILS:
        print("  - " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
