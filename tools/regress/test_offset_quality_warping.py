#!/usr/bin/env python3
# offset 품질 보고의 뒤틀림(warping) 각이 평평한 면은 0 · 뒤틀린 면은 그 각으로 재지는지 보는 회귀 시험
"""offset 품질 보고 — 뒤틀림 각(2026-12-04 · δ4 가 본 기존 결함).

왜 이 시험이 있나.

  offset 이 새 요소의 품질을 보고하는데(`[INFO] Checking element quality…`), 뒤틀림 각(`ElementQualityChecker::computeWarpingAngle`)이
  사각 면을 두 삼각형 (n1, n2, n3) · (n3, n4, n1) 로 나눠 법선 사이 각을 잴 때 둘째 삼각형을 거꾸로 감았다((n1 − n3) × (n4 − n3)).
  그래서 **평평한 면이 180°** 로 재져 완벽한 육면체 offset 이 「[WARNING] 100 elements with warping > 45° · Max warping: 180.0°」 를
  냈고(옛 바이너리도 같다), 뒤틀린 면은 180° − 참값이었다. 둘째 삼각형을 같은 감김 (n4 − n3) × (n1 − n3) 으로 고쳤다. 겹친 절점으로
  넓이가 0 인 삼각형(쐐기 · 사면체를 퇴화 육면체로 담은 면)은 삼각형 하나라 평평하다 — 0°.

무엇을 보나.
  Q-1 ★도움말 사례(generate box 10×10 · offset +z 솔리드 두 층) — 뒤틀림 경고 · 「Max warping」 줄이 없다 · rc 0
  Q-2 ★윗면 한 꼭짓점을 0.5 올린 한 요소 상자(윗면이 뒤틀렸다) +z — 「warping > 30°」 경고 한 줄 · Max warping 이 시험이 따로 잰
      값(두 삼각형 법선 사이 각 36.9°)과 0.1° 안
  Q-3 쐐기 둘(반으로 자른 상자 — 퇴화 육면체) +z — 뒤틀림 경고 없음(겹친 절점 삼각형은 평평하다)

usage: test_offset_quality_warping.py <KooRemapper 바이너리>
"""
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
KR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KR, "tools", "help"))
from ops_help import OPS  # noqa: E402

FAILS, OKS = [], []
MAT = ("    material_card: |\n      *MAT_ELASTIC\n      $#     mid        ro         e        pr\n"
       "           @MID@  7.85E-09  2.10E+05       0.3\n")


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    print("  %-96s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def quality(out):
    """품질 보고의 뒤틀림 경고 줄 · Max warping 값(없으면 None)."""
    warn = [l for l in out.splitlines() if "warping >" in l]
    m = re.search(r"Max warping:\s*([0-9.]+)", out)
    return warn, (float(m.group(1)) if m else None)


def deck(points, conn):
    L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % ((i,) + p) for i, p in enumerate(points, start=1)]
    L += ["*ELEMENT_SOLID"] + ["%8d%8d" % (e, 1) + "".join("%8d" % n for n in c) for e, c in enumerate(conn, start=1)]
    L += ["*PART", "box", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SOLID", "%10d%10d" % (1, 1),
          "*MAT_ELASTIC", "%10d%10.3e%10.1f%10.2f" % (1, 7.85e-9, 210000.0, 0.3), "*END"]
    return "\n".join(L) + "\n"


def offset_yaml(direction="+z"):
    return ("base_model: box.k\noutput: out\noperations:\n  - type: offset\n    source_pid: 1\n    element_type: solid\n"
            "    thickness: 0.5\n    num_layers: 1\n    offset_direction: %s\n    connection_mode: none\n    new_pid: 10\n%s"
            % (direction, MAT))


def warp_angle(p1, p2, p3, p4):
    """두 삼각형 (p1, p2, p3) · (p3, p4, p1) 의 법선 사이 각(도) — 같은 감김."""
    sub = lambda a, b: [a[k] - b[k] for k in range(3)]
    cross = lambda a, b: [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
    n1, n2 = cross(sub(p2, p1), sub(p3, p1)), cross(sub(p4, p3), sub(p1, p3))
    c = sum(a * b for a, b in zip(n1, n2)) / math.sqrt(sum(a * a for a in n1) * sum(b * b for b in n2))
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="offq_")
    try:
        print("[Q-1 도움말 사례 — 평평한 육면체]")
        d = os.path.join(root, "q1")
        os.makedirs(d)
        spec = {o["name"]: o for o in OPS}["offset"]
        for fname, content in spec["files"].items():
            with open(os.path.join(d, fname), "w", newline="\n") as f:
                f.write(content)
        for c in spec["cmds"][:-1]:
            run(binary, d, *c.split()[1:])
        rc, out = run(binary, d, *spec["cmds"][-1].split()[1:])
        warn, mx = quality(out)
        check("★Q-1 offset +z 솔리드 두 층(상자 10×10) — 뒤틀림 경고 없음 · Max warping 줄 없음 · rc 0",
              rc == 0 and not warn and mx is None and "Checking element quality" in out, (rc, warn, mx))

        print("[Q-2 윗면이 뒤틀린 한 요소 상자]")
        pts = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1.5), (0, 1, 1)]
        d = os.path.join(root, "q2")
        os.makedirs(d)
        with open(os.path.join(d, "box.k"), "w") as f:
            f.write(deck([tuple(float(x) for x in p) for p in pts], [range(1, 9)]))
        with open(os.path.join(d, "o.yaml"), "w") as f:
            f.write(offset_yaml())
        rc, out = run(binary, d, "offset", "o.yaml")
        warn, mx = quality(out)
        want = warp_angle(pts[4], pts[5], pts[6], pts[7])
        check("★Q-2 뒤틀린 윗면 +z — 「warping > 30°」 한 줄 · Max warping %s ≈ %.1f°(시험이 잰 두 삼각형 법선 사이 각)" % (mx, want),
              rc == 0 and len(warn) == 1 and "> 30" in warn[0] and mx is not None and abs(mx - want) <= 0.1, (rc, warn, mx))

        print("[Q-3 쐐기 둘 — 퇴화 육면체]")
        pts = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
        conn = [[1, 2, 3, 3, 5, 6, 7, 7], [1, 3, 4, 4, 5, 7, 8, 8]]
        d = os.path.join(root, "q3")
        os.makedirs(d)
        with open(os.path.join(d, "box.k"), "w") as f:
            f.write(deck([tuple(float(x) for x in p) for p in pts], conn))
        with open(os.path.join(d, "o.yaml"), "w") as f:
            f.write(offset_yaml())
        rc, out = run(binary, d, "offset", "o.yaml")
        warn, mx = quality(out)
        check("Q-3 쐐기 둘 +z — 뒤틀림 경고 없음 · Max warping 줄 없음 · rc 0", rc == 0 and not warn and mx is None, (rc, warn, mx))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL — %d 항 실패 / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f)
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
