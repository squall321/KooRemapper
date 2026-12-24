#!/usr/bin/env python3
# offset 의 prestress_mode: dual_offset 이 0 인 초기 응력을 쓰면서 응력을 줬다고 말하지 않는지 재는 회귀 시험
"""dual_offset 의 초기 응력 (15차 후속 · 2026-12-23).

왜 이 시험이 있나.

  이 모드는 새 층의 안쪽 면이 inner_offset 만큼 움직이고 바깥 면도 **똑같이** 움직이는 것으로 보고 변형률을 센다. 평면 원천이면 평행 이동이라 늘 0 이고, czm ·
  contact 는 새 안쪽 면을 이미 움직인 자리에 지어 이동이 없다. 그런데 「Prestress calculated for N elements」 · 「Dual offset prestress completed」 라고 말하고 0 인
  *INITIAL_STRESS_SOLID 를 썼다(rc 0 · 경고 없음). 바깥 면이 어디로 줄어드는지 정한 문서가 없어 값은 고치지 않는다 — 0 인 요소의 수를 [WARN] 으로 말한다.

무엇을 보나 — 평판 · 휜 판 × 솔리드 · 셸 원천 × tied · contact · czm. 단독 offset 과 assemble 이 같다.
  1. [WARN] 의 「N 개 가운데 M 개에서 0」 이 산출의 카드를 세어 본 수와 같다. 응력을 셌다는 옛 글이 없다.
  2. 층은 그대로 짓는다(새 요소 수 = 초기 응력 카드 수 · 옛 판과 같은 덱).

usage: test_offset_dual_stress.py <KooRemapper 바이너리>
"""
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:900]))


def deck(curved, shell, nx=6, ny=3):
    """한 겹 판 — 휜 것은 반지름 10 의 원호"""
    g = lambda *v: "".join("%10s" % x for x in v)
    o, idx, layers = ["*KEYWORD", "*NODE"], {}, (0,) if shell else (0, 1)
    for k in layers:
        for j in range(ny + 1):
            for i in range(nx + 1):
                idx[i, j, k] = n = len(idx) + 1
                a = math.radians(10 * i)
                x, z = ((10 + k) * math.sin(a), (10 + k) * math.cos(a)) if curved else (i, k)
                o.append("%8d%16.8f%16.8f%16.8f" % (n, x, j, z))
    o.append("*ELEMENT_SHELL" if shell else "*ELEMENT_SOLID")
    for j in range(ny):
        for i in range(nx):
            q = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
            o.append("".join("%8d" % x for x in [1 + i + j * nx, 1] + [idx[a, c, k] for k in layers for a, c in q]))
    o += ["*PART", "p", g(1, 1, 1)] + (["*SECTION_SHELL", g(1, 2), g(1.0, 1.0, 1.0, 1.0)] if shell else ["*SECTION_SOLID", g(1, 1)])
    return "\n".join(o + ["*MAT_ELASTIC", g(1, "7.85e-9", "2.1e5", "0.3"), "*END"]) + "\n"


OP = """source_pid: 1
thickness: 1.2
element_type: solid
offset_direction: +normal
connection_mode: %s
prestress_mode: dual_offset
inner_offset: -0.2
outer_offset: 1.0
new_pid: 13
material_card: |
  *MAT_ELASTIC
       @MID@       1.0     10000       0.3
"""
CZM = """czm_material_card: |
  *MAT_COHESIVE_MIXED_MODE
  @CZM_MID@   1.0e-9       0.0       1.0    1000.0    1000.0      0.10      0.10
         2.0      50.0      50.0
"""


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="dual_")

    def go(conn, alone):
        for f in ("o.k", "o.dynain"):
            if os.path.exists(os.path.join(d, f)):
                os.remove(os.path.join(d, f))
        body = OP % conn + (CZM if conn == "czm" else "")
        mat = "material:\n  E: 10000.0\n  nu: 0.3\n"
        y = "model: m.k\noutput: o\n" + mat + body if alone else "base_model: m.k\noutput: o\n" + mat + "operations:\n  - type: offset\n" + "".join("    " + l + "\n" for l in body.splitlines())
        with open(os.path.join(d, "c.yaml"), "w") as f:
            f.write(y)
        r = subprocess.run([b, "offset" if alone else "assemble", "c.yaml"], cwd=d, capture_output=True, text=True, errors="replace", timeout=120)
        cards, on = [], False
        if os.path.exists(os.path.join(d, "o.dynain")):
            for l in open(os.path.join(d, "o.dynain"), errors="replace"):
                if l[:1] == "*":
                    on = l.startswith("*INITIAL_STRESS_SOLID")
                elif on and l[:1] != "$":
                    cards.append(l)
        peak = [max(abs(float(l[k:k + 10])) for k in range(0, 60, 10)) for l in cards[1::2]]
        return r.returncode, r.stdout + r.stderr, peak

    try:
        for alone in (True, False):
            how = "단독" if alone else "assemble"
            for curved in (0, 1):
                for shell in (0, 1):
                    with open(os.path.join(d, "m.k"), "w") as f:
                        f.write(deck(curved, shell))
                    bad = []
                    for conn in ("tied", "contact", "czm"):
                        rc, log, peak = go(conn, alone)
                        zero = sum(1 for p in peak if p < 1e-6)
                        warn = [l for l in log.splitlines() if "[WARN]" in l and "dual_offset" in l]
                        said = [tuple(map(int, m)) for l in warn for m in re.findall(r"새 요소 (\d+) 개 가운데 (\d+) 개에서 0", l)]
                        if rc != 0 or not peak or said != ([(len(peak), zero)] if zero else []) or len(warn) != (1 if zero else 0) or "Prestress calculated" in log or \
                                "prestress completed" in log or (zero != len(peak) and not (curved and not shell and conn == "tied")):
                            bad.append((conn, rc, len(peak), zero, said, warn, log[-300:]))
                    check("★%s — %s · %s 원천: 0 인 요소 수를 [WARN] 한 줄로 말하고 응력을 줬다고 하지 않는다" % (how, "휜 판" if curved else "평판", "셸" if shell else "솔리드"), not bad, bad)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%d 항 · 실패 %d" % (N[0], len(FAILS)))
    for f in FAILS:
        print("FAIL", f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
