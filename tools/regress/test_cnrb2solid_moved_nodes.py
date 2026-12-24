#!/usr/bin/env python3
# assemble 의 cnrb2solid 이 같은 실행의 앞 op 이 옮긴 절점 자리를 읽는지 — 한 번에 · 두 걸음 견주기 회귀 시험(δ8a M15 · M7 과 같은 규칙)
"""cnrb2solid 과 앞 op 이 옮긴 절점(δ8a M15 · 2026-12-12).

왜 이 시험이 있나.

  cnrb2solid 은 덱 줄(rawLines_)의 *NODE 에서 구멍 절점 자리를 읽는다. 같은 assemble 의 앞 op(bend · warpage · indent …)이 옮긴 주 덱 절점은
  modifiedNodePositions_ 에만 있어, 볼트를 옛 구멍 자리 · 옛 고리 묶음으로 지었다(rc 0 — bend → cnrb2solid 한 번에 솔리드 24 · 두 걸음 236).
  M7(2026-12-05)이 다른 op 들에 세운 규칙대로 지금 자리를 읽는다.

덱 — examples/cnrb2solid/bolt_simple.k(셸 판 PID 1 · 구멍 고리 CNRB 하나).

무엇을 보나.
  N-1 ★warpage(deform) → cnrb2solid — 한 번에 · 두 걸음의 요소(키워드 · PID · 코너 자리) · 쓰인 절점 자리가 같다
  N-2 warpage(prestress — 절점을 옮기지 않는다) → cnrb2solid — 산출의 *NODE · *ELEMENT_SOLID 가 cnrb2solid 만 돌린 것과 같다(옮긴 절점이 없으면 그대로)
  N-3 assemble 의 cnrb2solid 만 = 단독 cnrb2solid(*NODE · *ELEMENT_SOLID 바이트 같다)
  시작 판(3c451cd4)에서 빨강 — N-1. 앞 op 은 처음에 bend 였다 — bend 가 셸 파트를 받지 않게 되어(2026-12-23) 같은 규칙을 쓰는 warpage 로 바꿨다.

usage: test_cnrb2solid_moved_nodes.py <KooRemapper 바이너리>
"""
import collections
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
HERE = os.path.dirname(os.path.abspath(__file__))
DECK = os.path.join(HERE, "..", "..", "examples", "cnrb2solid", "bolt_simple.k")
_spec = importlib.util.spec_from_file_location("moved", os.path.join(HERE, "test_chain_moved_nodes.py"))
MV = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(MV)
CA = MV.CA


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-600:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


def sig(text):
    xyz, elems = CA.parse(text)
    c = collections.Counter()
    for kw, eid, pid, nodes, ex in elems:
        c[(kw, pid, tuple(sorted(str(xyz.get(n, ("?", n))) for n in set(nodes[:8]) if n > 0)))] += 1
    return c


def block(text, kw):
    out, on = [], False
    for l in text.split("\n"):
        if l.startswith("*"):
            on = l.split()[0].upper() == kw
            continue
        if on and l.strip() and not l.startswith("$"):
            out.append(l.rstrip())
    return out


HDR = "material:\n  E: 210000.0\n  nu: 0.3\noperations:\n"
WARP = "  - type: warpage\n    target_pid: 1\n    dat_file: w.dat\n    plane: xy\n    deflection_axis: \"+z\"\n    unit: mm\n    mode: %s\n"
GRID = "".join(" ".join("%.4f" % (0.08 * i * i) for i in range(5)) + "\n" for _ in range(5))   # x 의 제곱으로 처진다
CN = "  - type: cnrb2solid\n"


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="cnrb_moved_")
    try:
        dx, dy = os.path.join(root, "X"), os.path.join(root, "Y")
        for d in (dx, dy):
            os.makedirs(d)
            shutil.copy(DECK, os.path.join(d, "m.k"))
            write(os.path.join(d, "w.dat"), GRID)
        write(os.path.join(dx, "x.yaml"), "base_model: m.k\noutput: x\n" + HDR + WARP % "deform" + CN)
        write(os.path.join(dy, "a.yaml"), "base_model: m.k\noutput: a\n" + HDR + WARP % "deform")
        write(os.path.join(dy, "y.yaml"), "base_model: a.k\noutput: y\n" + HDR + CN)
        rx, ox = run(binary, dx, "assemble", "x.yaml")
        ra, oa = run(binary, dy, "assemble", "a.yaml")
        ry, oy = run(binary, dy, "assemble", "y.yaml") if ra == 0 else (ra, oa)
        tx = open(os.path.join(dx, "x.k"), encoding="utf-8").read() if rx == 0 else ""
        ty = open(os.path.join(dy, "y.k"), encoding="utf-8").read() if ry == 0 else ""
        check("N-1 ★warpage(deform) → cnrb2solid — 한 번에 = 두 걸음(요소 · 쓰인 절점 자리)",
              rx == 0 and ry == 0 and "Converted 1 CNRB" in ox and sig(tx) == sig(ty) and MV.nodes_used(tx) == MV.nodes_used(ty),
              (rx, ry, len(block(tx, "*ELEMENT_SOLID")), len(block(ty, "*ELEMENT_SOLID")), ox[-300:]))

        d2 = os.path.join(root, "S")
        os.makedirs(d2)
        shutil.copy(DECK, os.path.join(d2, "m.k"))
        write(os.path.join(d2, "w.dat"), GRID)
        write(os.path.join(d2, "s.yaml"), "base_model: m.k\noutput: s\n" + HDR + WARP % "prestress" + CN)
        write(os.path.join(d2, "c.yaml"), "base_model: m.k\noutput: c\n" + HDR + CN)
        rs, os_ = run(binary, d2, "assemble", "s.yaml")
        rc, oc = run(binary, d2, "assemble", "c.yaml")
        ts = open(os.path.join(d2, "s.k"), encoding="utf-8").read() if rs == 0 else ""
        tc = open(os.path.join(d2, "c.k"), encoding="utf-8").read() if rc == 0 else ""
        check("N-2 warpage(prestress) → cnrb2solid — *NODE · *ELEMENT_SOLID 가 cnrb2solid 만과 같다",
              rs == 0 and rc == 0 and block(ts, "*NODE") == block(tc, "*NODE") and block(ts, "*ELEMENT_SOLID") == block(tc, "*ELEMENT_SOLID") and
              block(tc, "*ELEMENT_SOLID"), (rs, rc, os_[-300:]))

        write(os.path.join(d2, "st.yaml"), "model: m.k\noutput: st.k\n")
        rt, ot = run(binary, d2, "cnrb2solid", "st.yaml")
        tt = open(os.path.join(d2, "st.k"), encoding="utf-8").read() if rt == 0 else ""
        check("N-3 assemble 의 cnrb2solid 만 = 단독 cnrb2solid(*NODE · *ELEMENT_SOLID)",
              rt == 0 and rc == 0 and block(tt, "*NODE") == block(tc, "*NODE") and block(tt, "*ELEMENT_SOLID") == block(tc, "*ELEMENT_SOLID") and
              block(tt, "*ELEMENT_SOLID"), (rt, ot[-300:]))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f[:600])
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
