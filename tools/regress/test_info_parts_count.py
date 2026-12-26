#!/usr/bin/env python3
# info 의 Parts 가 요소가 쓰는 파트 수(modelmeta 의 parts 와 같은 수)인지, 카드만 있는 파트를 따로 말하는지 보는 회귀 시험
"""**info 의 `Parts:` 와 modelmeta 의 파트 수** (2026-12-26 · 미룬 결함 [80]).

왜 이 시험이 있나 — info 는 리더가 읽은 맨 `*PART` 카드의 수를 적었다. `*PART_COMPOSITE` · `*PART_INERTIA` 는 빠지고 요소가 하나도 없는 파트는 들어, 같은 덱의 modelmeta
(요소가 쓰는 PID 의 수)와 달랐다. 플랫폼은 이미 modelmeta 의 수를 쓴다. `Parts:` 줄의 꼴(`Parts:` 뒤에 수 하나)은 플랫폼이 읽으니 그대로다.

무엇을 보나 — 덱 여덟 꼴에서 info 의 수 = modelmeta 의 `model.parts` = `parts[]` 의 길이 = 요소가 쓰는 PID 의 수. 카드만 있는 파트(인클루드의 것도)와 카드가 없는 덱은 `[INFO]` 한 줄.

usage: test_info_parts_count.py <KooRemapper 바이너리>
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS, N = [], [0]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:600]))


def ints(*v, w=10):
    return "".join("%*s" % (w, x) for x in v)


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="parts_")

    def go(text, **files):
        for f in glob.glob(os.path.join(d, "*")):
            os.remove(f)
        for n, t in dict({"m.k": text, "c.yaml": "model: m.k\ndetect: false\n"}, **{k + ".k": v for k, v in files.items()}).items():
            with open(os.path.join(d, n), "w") as f:
                f.write(t)
        call = lambda *a: subprocess.run([b, *a], capture_output=True, text=True, timeout=300, cwd=d, encoding="utf-8", errors="replace")
        p = call("info", "m.k")
        q = call("modelmeta", "c.yaml")
        out = p.stdout + p.stderr
        m = re.search(r"^Parts:\s+(\d+)$", out, re.M)      # 플랫폼(kfile_inspect.py)이 읽는 꼴
        j = json.load(open(glob.glob(os.path.join(d, "*_modelmeta.json"))[0], encoding="utf-8")) if q.returncode == 0 else {}
        note = [l for l in out.splitlines() if l.startswith("[INFO]") and "*PART" in l]
        return p.returncode, int(m.group(1)) if m else None, j.get("model", {}).get("parts"), len(j.get("parts", [])), note

    pts = "*NODE\n" + "\n".join("%8d%16.4f%16.4f%16.4f" % (4 * z + i + 1, x, y, z) for z in (0, 1) for i, (x, y) in enumerate(((0, 0), (1, 0), (1, 1), (0, 1)))) + "\n"
    solid = "*ELEMENT_SOLID\n%s\n" % ints(1, 1, *range(1, 9), w=8)
    shell = "*ELEMENT_SHELL\n%s\n" % ints(10, 2, 5, 6, 7, 8, w=8)
    mat = "*SECTION_SOLID\n%s\n*MAT_ELASTIC\n%s\n" % (ints(1, 1), ints(1, "7.85E-9", "210000.", "0.3"))
    part = lambda *p: "".join("*PART\np%d\n%s\n" % (i, ints(i, 1, 1)) for i in p)
    comp = "*PART_COMPOSITE\nsheet\n%s\n%s\n" % (ints(2, 2), ints(1, "0.5", "0.0", 0, 1, "0.5", "90.0", 0))
    inertia = "*PART_INERTIA\np1\n%s\n%s\n%s\n%s\n" % (ints(1, 1, 1), ints(0, 0, 0, "1.0", 0, 0), ints(1, 0, 0, 1, 0, 1), ints(0, 0, 0, 0, 0, 0))
    wrap = lambda t: "*KEYWORD\n%s%s*END\n" % (t, mat)
    idle, none = "솔리드 · 셸 요소가 없는 *PART 카드", "*PART 카드가 없다"
    try:
        for name, text, want, words, files in (
                ("맨 *PART 하나", pts + solid + part(1), 1, (), {}),
                ("*PART 와 *PART_COMPOSITE", pts + solid + shell + part(1) + comp, 2, (), {}),
                ("*PART_INERTIA", pts + solid + inertia, 1, (), {}),
                ("요소 없는 파트 둘", pts + solid + part(1, 5, 7), 1, (idle + " 2개(PID 5, 7)",), {}),
                ("요소 없는 파트 열 — 앞의 여덟만 적는다", pts + solid + part(*range(1, 12)), 1, (idle + " 10개(PID 2, 3, 4, 5, 6, 7, 8, 9 …)",), {}),
                ("인클루드의 요소 없는 파트", pts + solid + part(1) + "*INCLUDE\ni.k\n", 1, (idle + " 1개(PID 6)",), {"i": "*KEYWORD\n%s*END\n" % part(6)}),
                ("*PART 카드가 없는 덱", pts + solid, 1, (none,), {}),
                ("요소가 없는 덱", pts + part(1), 0, (idle + " 1개(PID 1)",), {}),
                ("못 읽은 인클루드가 있으면 그것도 말한다", pts + solid + "*INCLUDE\nnone.k\n", 1, (none, "읽지 못한 *INCLUDE"), {})):
            rc, n, m, k, note = go(wrap(text), **files)
            check("%s — info %d = modelmeta %d%s" % (name, want, want, " · [INFO] 한 줄" if words else " · 덧붙는 말 없음"),
                  rc == 0 and n == m == k == want and len(note) == (1 if words else 0) and all(w in note[0] for w in words), (rc, n, m, k, note))
    finally:
        shutil.rmtree(d, ignore_errors=True)

    print("\n%s — %d 항" % ("ALL PASS" if not FAILS else "FAIL %d" % len(FAILS), N[0]))
    for f in FAILS:
        print("  - " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
