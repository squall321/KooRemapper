#!/usr/bin/env python3
# examples/quadratic 의 예제 설정을 다시 돌린 산출이 저장소의 *_result.k 와 바이트로 같고 솔리드 부피가 모두 양수인지 보는 회귀 시험
"""quadratic 예제의 산출 (2026-12-22).

왜 이 시험이 있나.

  refine 이 자식 방향을 부모와 맞추게 고친 뒤(12-22) `refine_quad_1to3_result.k` · `refine_tet_1to2_result.k` 가 앞 판의 산출로 남아 있었다. 예제를
  따라 돌린 사람은 저장소와 다른 덱을 얻는다. `tet_test.k`(「면 하나를 나눠 쓰는 TET4 둘 — refine 시험」)의 요소 2 는 절점 차례가 뒤집혀 부피가
  음수였고(1 2 3 5 — 5 는 z = -1), 그 산출도 16 가운데 8 이 음수였다.

무엇을 보나.
  1. 폴더의 설정 하나하나를 임시 폴더에서 돌린 산출 = 저장소의 산출(바이트)
  2. 입력 · 산출의 솔리드 요소 부피가 모두 양수(사면체 · 육면체의 첫 모서리 셋)
  3. tet 예제는 여전히 면 하나를 나눠 쓰는 두 요소이고, 나눈 뒤 부피 합이 그대로다

usage: test_quadratic_examples.py <KooRemapper 바이너리>
"""
import glob
import os
import shutil
import subprocess
import sys
import tempfile

FAILS = []
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, "examples", "quadratic")


def check(name, cond, detail=""):
    print("  %-88s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-500:]))
    return cond


def solids(path):
    """(요소 절점 여덟, 모서리 셋의 스칼라 삼중곱 ÷ 6) — 표준 8 칸 덱, 한 줄 꼴과 머리 줄이 따로인 꼴(20 절점)"""
    nodes, elems, kw, head = {}, [], "", 0     # head — 0 한 줄 꼴 · 1 머리 줄(EID PID)을 막 읽음 · 2 그 요소의 뒤 줄
    for ln in open(path, encoding="utf-8"):
        if ln.startswith("*"):
            kw, head = ln.split()[0], 0
        elif ln.startswith("$") or not ln.strip():
            continue
        elif kw == "*NODE":
            nodes[int(ln[:8])] = [float(ln[8 + 16 * i:24 + 16 * i]) for i in range(3)]
        elif kw.startswith("*ELEMENT_SOLID"):
            f = [int(x) for x in ln.split()]
            if len(f) == 2 and head != 1:
                head = 1
            elif head == 0:
                elems.append(f[2:])
            elif head == 1:
                elems.append(f[:8])
                head = 2
    out = []
    for q in elems:
        a, b, c, d = (nodes[q[0]], nodes[q[1]], nodes[q[2]], nodes[q[3]]) if len(set(q)) == 4 else (nodes[q[0]], nodes[q[1]], nodes[q[3]], nodes[q[4]])
        u, v, w = ([p[i] - a[i] for i in range(3)] for p in (b, c, d))
        out.append((q, (u[0] * (v[1] * w[2] - v[2] * w[1]) - u[1] * (v[0] * w[2] - v[2] * w[0]) + u[2] * (v[0] * w[1] - v[1] * w[0])) / 6))
    return out


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="quadex_")
    try:
        for f in glob.glob(os.path.join(SRC, "*")):
            if not f.endswith("_result.k"):
                shutil.copy(f, d)
        yamls = sorted(glob.glob(os.path.join(d, "*.yaml")))
        check("설정이 아홉 이상이다", len(yamls) >= 9, yamls)
        for y in yamls:
            p = subprocess.run([binary, "assemble", os.path.basename(y)], cwd=d, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
            out = [ln.split(":", 1)[1].strip() + ".k" for ln in open(y, encoding="utf-8") if ln.startswith("output:")][0]
            a, b = os.path.join(d, out), os.path.join(SRC, out)
            same = p.returncode == 0 and os.path.exists(a) and os.path.exists(b) and open(a, "rb").read() == open(b, "rb").read()
            check("%s — 다시 돌린 산출 = 저장소의 %s" % (os.path.basename(y), out), same, p.stdout + p.stderr)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    for f in sorted(glob.glob(os.path.join(SRC, "*.k"))):
        s = solids(f)
        if s:
            check("%s — 솔리드 %d 의 부피가 모두 양수" % (os.path.basename(f), len(s)), all(v > 0 for _, v in s), [q for q, v in s if v <= 0])
    t = solids(os.path.join(SRC, "tet_test.k"))
    r = solids(os.path.join(SRC, "refine_tet_1to2_result.k"))
    check("tet_test.k — 면 하나를 나눠 쓰는 사면체 둘", len(t) == 2 and len(set(t[0][0]) & set(t[1][0])) == 3, t)
    check("refine_tet_1to2 — 열여섯 · 부피 합이 그대로", len(r) == 16 and abs(sum(v for _, v in r) - sum(v for _, v in t)) < 1e-9, (len(r), sum(v for _, v in r)))
    print("\n%s" % ("FAILED %d" % len(FAILS) if FAILS else "ALL PASS"))
    for f in FAILS:
        print("  - " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
