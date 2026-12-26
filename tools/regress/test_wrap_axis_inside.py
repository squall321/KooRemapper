#!/usr/bin/env python3
# wrap 이 감는 축이 지나가는 요소(쓴 응력에 뜻이 없다)를 말하는지, 축이 모서리 · 면을 지나거나 속이 빈 원통이면 조용한지 보는 회귀
"""감는 축이 요소 안을 지나갈 때(2026-12-26).

  1. 속이 찬 상자의 칸 수가 홀수면 가운데 요소 안을 축이 지나간다 — 후프 방향도 반지름 두께도 정해지지 않아 값이 반올림에 달린다(한 번에와 두 걸음이
     수천 배 달랐다). 카드는 그대로 쓰고 [WARN] 한 줄이 그 요소의 수와 첫 번호를 말한다. 한 번에(indent → wrap) 돌려도 두 걸음이어도 같은 수다.
  2. 짝수 상자(축이 요소 모서리를 지난다) · 한쪽만 짝수(축이 면을 지난다) · 속이 빈 원통 · center 를 옮긴 상자는 조용하다.
사용: python3 -B tools/regress/test_wrap_axis_inside.py <KooRemapper 바이너리>
"""
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_results_on_removed_elements as T   # noqa: E402 — 그 시험의 덱 · 단계 글 그대로

FAILS, N = [], [0]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:900]))


def ring(cells, layers=1):
    """속이 빈 원통 — 안쪽 반지름 5 · 한 겹 두께 0.5 · 축 z. 파트 하나"""
    nodes, el, ids = [], [], {}
    for k in range(2):
        for r in range(layers + 1):
            for a in range(cells):
                ids[k, r, a] = len(ids) + 1
                th, rad = 2 * math.pi * a / cells, 5 + 0.5 * r
                nodes.append("%8d%16.8f%16.8f%16.8f" % (ids[k, r, a], rad * math.cos(th), rad * math.sin(th), 2.0 * k))
    for r in range(layers):
        for a in range(cells):
            b = (a + 1) % cells
            c = [ids[(k,) + q] for k in (0, 1) for q in ((r, a), (r + 1, a), (r + 1, b), (r, b))]
            el += ["*ELEMENT_SOLID", "".join("%8d" % x for x in [len(el) // 2 + 1, 1] + c)]
    head = ["*KEYWORD", "*NODE"] + nodes + ["*PART", "p", T.g(1, 1, 1), "*SECTION_SOLID", T.g(1, 1), "*MAT_ELASTIC", T.g(1, 7.85e-9, 2.1e5, 0.3)]
    return "\n".join(head + el + ["*END"]) + "\n"


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="wrapaxis_")

    def put(name, text):
        with open(os.path.join(d, name), "w") as f:
            f.write(text)

    def asm(base, ops, out):
        put("c.yaml", "base_model: %s\noutput: %s\ndynain_embed: true\noperations:\n%s" % (base, out, ops))
        r = subprocess.run([b, "assemble", "c.yaml"], cwd=d, capture_output=True, text=True, errors="replace", timeout=120)
        said = [l for l in (r.stdout + r.stderr).splitlines() if "감는 축이 솔리드" in l]
        m = re.search(r"솔리드 (\d+) 개\(첫 EID (\d+)\)", said[0]) if said else None
        path = os.path.join(d, out + ".k")
        cards = len(re.findall(r"^\s*\d+", "\n".join(open(path).read().split("*INITIAL_STRESS_SOLID")[1:]).split("*END")[0], re.M)) if os.path.exists(path) else 0
        return r.returncode, len(said), (int(m[1]), int(m[2])) if m else None, cards, r.stdout[-300:]

    wrap = lambda axis, extra="": "  - type: wrap\n    target_pids: [1]\n    axis: %s\n    tension: 100.0\n%s" % (axis, extra)
    box = lambda size, h=1.0: T.deck({1: ((0, 0, 0), size, h)})
    try:
        print("[1] 축이 요소 안을 지난다")
        for name, size, h, axis, want in (("3×3×2 · 축 z", (3, 3, 2), 1.3, "z", (2, 5)), ("5×5×3 · 축 z", (5, 5, 3), 0.8, "z", (3, 13)), ("2×3×3 · 축 x", (2, 3, 3), 1.0, "x", (2, 9))):
            put("m.k", box(size, h))
            rc, n, got, cards, out = asm("m.k", wrap(axis), "one")
            check("★%s — [WARN] 한 줄 · 요소 %d 개 · 첫 번호 %d" % ((name,) + want), rc == 0 and n == 1 and got == want, (rc, n, got, out))
        put("m.k", box((3, 3, 2), 1.3))
        one = asm("m.k", T.STRESS["indent"] + wrap("z"), "one")
        a = asm("m.k", T.STRESS["indent"], "s")
        two = asm("s.k", wrap("z"), "two")
        check("★indent → wrap 을 한 번에 돌려도 두 걸음이어도 같은 요소를 말한다", one[:3] == two[:3] == (0, 1, (2, 5)) and a[0] == 0, (one, a, two))

        print("[2] 조용한 자리")
        for name, text, axis, extra in (("짝수 상자 — 축이 요소 모서리를 지난다", box((4, 4, 2), 1.0), "z", ""), ("짝수 상자 · 칸 1.3", box((4, 4, 2), 1.3), "z", ""), ("짝수 상자 · 칸 0.7 · 축 y", box((6, 2, 4), 0.7), "y", ""),
                                        ("3×4 — 축이 요소의 면을 지난다", box((3, 4, 1), 1.0), "z", ""), ("속이 빈 원통 16 칸", ring(16), "z", ""), ("속이 빈 원통 4 칸 · 두 겹", ring(4, 2), "z", ""),
                                        ("홀수 상자인데 center 를 밖으로 옮겼다", box((3, 3, 2), 1.3), "z", "    center: [-20.0, -20.0]\n")):
            put("m.k", text)
            rc, n, got, cards, out = asm("m.k", wrap(axis, extra), "one")
            check("%s — 말이 없다" % name, rc == 0 and n == 0, (rc, n, got, out))
        for k in range(6):   # 원점에서 먼 상자 — 축이 지나는 절점의 방향이 반올림으로 정해져도 말하지 않는다
            put("m.k", T.deck({1: ((13.7 * k + 0.1, -7.3 * k, 0.3), (4, 4, 2), 0.37)}))
            rc, n, got, cards, out = asm("m.k", wrap("z"), "one")
            check("원점에서 먼 짝수 상자 %d — 말이 없다" % k, rc == 0 and n == 0, (rc, n, got))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), N[0]))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % N[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
