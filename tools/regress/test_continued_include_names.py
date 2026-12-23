#!/usr/bin/env python3
# ` +` 로 이어 쓴 인클루드 이름을 안내 글이 한 이름으로 적는지 잰다(strain · section)
"""**이어 쓴 인클루드 이름** (2026-12-23).

왜 이 시험이 있나.

  LS-DYNA 는 긴 인클루드 이름을 ` +`(칸 띄고 더하기)로 세 줄까지 이어 쓴다. 닫힘은 그 이름을 한 이름으로 읽는데, 「주 덱에 *INCLUDE 가 있다」 는
  안내 글은 첫 줄만 적어(「sub/part_ +」) 없는 파일을 가리켰다.

usage: test_continued_include_names.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-90s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:600]))


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="cin_")
    try:
        def run(cmd, lines, *args):
            open(os.path.join(d, "m.k"), "w").write("\n".join(["*KEYWORD"] + lines + ["*NODE", "%8d%16.1f%16.1f%16.1f" % (1, 0, 0, 0), "*END"]) + "\n")
            p = subprocess.run([b, cmd, *args], capture_output=True, text=True, timeout=120, cwd=d, encoding="utf-8", errors="replace")
            return p.returncode, p.stdout + p.stderr

        open(os.path.join(d, "s.yaml"), "w").write("model: m.k\noutput: o.svg\naxis: z\n")
        # (이름, 카드, 안내에 있어야 할 이름, 있으면 안 되는 글)
        for name, card, want, bad in (("한 줄", ["*INCLUDE", "sub/part.k"], ["sub/part.k"], []),
                                      ("두 줄", ["*INCLUDE", "$ 이어 쓴 이름", "sub/part_ +", "name.k"], ["sub/part_name.k"], ["part_ +"]),
                                      ("세 줄", ["*INCLUDE", "sub/ +", "part_ +", "name.k"], ["sub/part_name.k"], ["sub/ +", "part_ +"]),
                                      ("이름이 끝나기 전에 다음 키워드", ["*INCLUDE", "sub/part_ +", "*INCLUDE", "other.k"], ["other.k"], [])):
            rc, out = run("strain", card, "m.k", "m.k", "o.csv")
            said = [l for l in out.splitlines() if "*INCLUDE 가" in l]
            check("A strain — %s 이름을 적고 멈춘다" % name, rc == 1 and said and (want[0] in said[0] or name.startswith("이름이")) and not any(x in out for x in bad), out[-500:])
            rc, out = run("section", card, "s.yaml")
            check("B section — %s 이름을 적고 멈춘다" % name, rc == 1 and all(any(l.strip().endswith(" " + w) or l.strip() == w for l in out.splitlines()) for w in want) and not any(x in out for x in bad), out[-900:])
    finally:
        shutil.rmtree(d, ignore_errors=True)

    print()
    if FAILS:
        print("FAIL %d (OK %d)" % (len(FAILS), N[0] - len(FAILS)))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % N[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
