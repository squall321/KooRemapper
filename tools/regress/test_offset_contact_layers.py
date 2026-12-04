#!/usr/bin/env python3
# offset connection_mode contact 가 num_layers > 1 에서 원본 면만 떼고 층 사이는 잇는지 보는 회귀 시험(2026-12-04 · 「열셋 모두 고친다」 10)
"""offset contact · 여러 층(사용자 결정 2026-12-04 「열셋 모두 고친다」 10).

왜 이 시험이 있나.

  connection_mode: contact 는 돋은 층을 원본 면에서 떼려고 절점을 복제한다. 예전엔 모든 층 요소의 아랫면(N1-N4)을 복제해 num_layers > 1 이면
  둘째 층부터 앞 층 윗면에서 떨어졌다 — 층마다 따로 떠 있는 덱(층 사이 접촉도 없다 · rc 0). 이제 원본 면의 절점만 복제한다.

무엇을 보나(덱 — 셸 판 2 x 1(PID 1) · solid offset 두께 1 · num_layers 3 · contact).
  C-1 ★첫 층 아랫면은 원본 절점이 아니다(복제 · 자리는 원본 그대로 1e-9) · 원본 절점을 쓰는 새 요소가 없다
  C-2 ★둘째 · 셋째 층 아랫면 절점 = 앞 층 윗면 절점(층 사이를 잇는다)
  C-3 ★복제 절점 수 = 원본 면 절점 수(6) · info --strict rc 0

usage: test_offset_contact_layers.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []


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


DECK = "\n".join(["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (k + 1, x, y, 0.0) for k, (x, y) in enumerate(
    [(0, 0), (1, 0), (2, 0), (0, 1), (1, 1), (2, 1)])] + [
    "*PART", "plate", "%10d%10d%10d" % (1, 1, 1),
    "*SECTION_SHELL", "%10d%10d%10.1f%10d" % (1, 2, 1.0, 2), "%10.1f%10.1f%10.1f%10.1f" % (0.1, 0.1, 0.1, 0.1),
    "*MAT_ELASTIC", "%10d%10.2e%10.1f%10.2f" % (1, 7.8e-9, 210000.0, 0.3),
    "*ELEMENT_SHELL", "%8d%8d%8d%8d%8d%8d" % (1, 1, 1, 2, 5, 4), "%8d%8d%8d%8d%8d%8d" % (2, 1, 2, 3, 6, 5),
    "*END", ""])

YAML = """base_model: m.k
output: o
operations:
  - type: offset
    source_pid: 1
    element_type: solid
    thickness: 1.0
    num_layers: 3
    offset_direction: +normal
    connection_mode: contact
    material_card: |
      *MAT_ELASTIC
           @MID@       2.0      1000      0.35
"""


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="offset_contact_")
    try:
        write(os.path.join(d, "m.k"), DECK)
        write(os.path.join(d, "o.yaml"), YAML)
        rc, out = run(binary, d, "assemble", "o.yaml")
        t = open(os.path.join(d, "o.k"), encoding="utf-8").read() if rc == 0 else ""
        xyz, hexes, kw = {}, [], None
        for l in t.split("\n"):
            if l.startswith("*"):
                kw = l.split()[0].upper()
                continue
            if not l.strip() or l.startswith("$"):
                continue
            if kw == "*NODE":
                xyz[int(l[:8])] = tuple(float(l[8 + 16 * k:24 + 16 * k]) for k in range(3))
            elif kw == "*ELEMENT_SOLID" and len(l.rstrip()) >= 80:
                f = [int(l[k:k + 8]) for k in range(0, 80, 8)]
                hexes.append(f[2:10])
        check("C-0 rc 0 · 새 육면체 6(2 면 × 3 층)", rc == 0 and len(hexes) == 6, (rc, len(hexes), out[-300:]))
        zb = lambda h: round(sum(xyz[n][2] for n in h[:4]) / 4, 6)
        layers = {}
        for h in hexes:
            layers.setdefault(zb(h), []).append(h)
        zs = sorted(layers)
        src = {k + 1: (x, y, 0.0) for k, (x, y) in enumerate([(0, 0), (1, 0), (2, 0), (0, 1), (1, 1), (2, 1)])}
        l1 = layers.get(zs[0], []) if zs else []
        bottom1 = {n for h in l1 for n in h[:4]}
        check("C-1 ★첫 층 아랫면은 원본 절점이 아니다 · 자리는 원본 그대로(1e-9) · 원본 절점을 쓰는 새 요소 없음",
              len(zs) == 3 and bottom1 and not (bottom1 & set(src)) and
              all(any(max(abs(xyz[n][q] - p[q]) for q in range(3)) < 1e-9 for p in src.values()) for n in bottom1) and
              not any(set(h) & set(src) for h in hexes), (zs, sorted(bottom1)))
        ok = len(zs) == 3
        for a, b in zip(zs, zs[1:]):
            top = {n for h in layers[a] for n in h[4:]}
            bot = {n for h in layers[b] for n in h[:4]}
            ok = ok and bot and bot <= top
        check("C-2 ★둘째 · 셋째 층 아랫면 절점 = 앞 층 윗면 절점(층 사이를 잇는다)", ok, {z: [h[:4] for h in layers[z]] for z in zs})
        check("C-3 ★복제 절점 수 = 원본 면 절점 수 6", len(bottom1) == 6, sorted(bottom1))
        rc2, o2 = run(binary, d, "info", "o.k", "--strict")
        check("C-3 되읽기 info --strict rc 0", rc2 == 0, o2[-300:])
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
