#!/usr/bin/env python3
# offset 의 prestress_mode: dual_offset 이 식이 정해질 때까지 멈추는지 재는 회귀 시험
"""dual_offset 의 멈춤 (2026-12-27 · 사용자 결정).

왜 이 시험이 있나.

  이 모드의 초기 응력은 식이 정해지지 않았다. 새 층의 바깥 면이 안쪽 면과 **똑같이** 움직이는 것으로 보아 평면 원천 · czm · contact 면 늘 0 이고, 휜 원천의
  값도 맞는지 모른다. 전엔 0 인 요소 수를 [WARN] 으로만 말하고 덱을 rc 0 으로 냈다 — 이제 식이 정해질 때까지 rc 1 로 멈춘다.

무엇을 보나 — 평판 · 휜 판 × 솔리드 · 셸 원천 × tied · contact · czm. 단독 offset 과 assemble 이 같다.
  1. ★rc 1 · 산출 없음 · 까닭과 층만 짓는 길을 말한다.
  2. 그 길(prestress_mode · inner_offset · outer_offset 을 뺀 설정 · +z)은 층을 짓고 초기 응력을 쓰지 않는다.

usage: test_offset_dual_stress.py <KooRemapper 바이너리>
"""
import math
import os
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

    def go(conn, alone, dual):
        for f in ("o.k", "o.dynain"):
            if os.path.exists(os.path.join(d, f)):
                os.remove(os.path.join(d, f))
        body = OP % conn + (CZM if conn == "czm" else "")
        if not dual:
            body = "".join(l + "\n" for l in body.splitlines() if not l.startswith(("prestress_mode", "inner_offset", "outer_offset")))
            body = body.replace("offset_direction: +normal", "offset_direction: +z")   # 솔리드 원천의 보통 층은 축이나 국소 법선을 달라고 한다
        mat = "material:\n  E: 10000.0\n  nu: 0.3\n"
        y = "model: m.k\noutput: o\n" + mat + body if alone else "base_model: m.k\noutput: o\n" + mat + "operations:\n  - type: offset\n" + "".join("    " + l + "\n" for l in body.splitlines())
        with open(os.path.join(d, "c.yaml"), "w") as f:
            f.write(y)
        r = subprocess.run([b, "offset" if alone else "assemble", "c.yaml"], cwd=d, capture_output=True, text=True, errors="replace", timeout=120)
        made = [open(os.path.join(d, f), errors="replace").read() for f in ("o.k", "o.dynain") if os.path.exists(os.path.join(d, f))]
        return r.returncode, r.stdout + r.stderr, made

    try:
        for alone in (True, False):
            how = "단독" if alone else "assemble"
            for curved in (0, 1):
                for shell in (0, 1):
                    with open(os.path.join(d, "m.k"), "w") as f:
                        f.write(deck(curved, shell))
                    bad, built = [], []
                    for conn in ("tied", "contact", "czm"):
                        rc, log, made = go(conn, alone, True)
                        if rc != 1 or made or "dual_offset 은 지금 쓸 수 없다" not in log or "thickness 로 짓는다" not in log:
                            bad.append((conn, rc, len(made), log[-300:]))
                        rc, log, made = go(conn, alone, False)
                        if rc != 0 or not made or "*INITIAL_STRESS" in "".join(made) or made[0].count("*PART") < 2:
                            built.append((conn, rc, len(made), log[-300:]))
                    src = "휜 판" if curved else "평판", "셸" if shell else "솔리드"
                    check("★%s — %s · %s 원천: rc 1 · 산출 없음 · 까닭과 다른 길을 말한다" % ((how,) + src), not bad, bad)
                    check("%s — %s · %s 원천: 세 칸을 빼면 층을 짓고 초기 응력은 쓰지 않는다" % ((how,) + src), not built, built)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%d 항 · 실패 %d" % (N[0], len(FAILS)))
    for f in FAILS:
        print("FAIL", f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
