#!/usr/bin/env python3
# disconnect mode full 이 *ELEMENT_SOLID_ORTHO 요소의 재질 방향(A · D)을 지키는지 보는 회귀 시험(2026-12-04 · 「열셋 모두 고친다」 8)
"""disconnect full 과 `_ORTHO`(사용자 결정 2026-12-04 「열셋 모두 고친다」 8).

왜 이 시험이 있나.

  disconnect full 은 대상 요소를 지우고 같은 EID 로 새 절점을 써 맨 *ELEMENT_SOLID 에 다시 넣었다 — `_ORTHO` 요소의 A · D(재질 방향)가
  글 없이 사라졌다(rc 0). 이제 `_ORTHO` · `_DOF`(절점 수 · 변환 옵션이 없는 변형)는 제 카드에서 절점 줄만 새 절점으로 바꾼다(czm · mefem 과
  같은 쓰기 길 — 같은 요소다). 이월 적용의 바꿔 넣기(remesh)는 test_apply_carryover_plan H-2m ~ H-2o 가 본다.

무엇을 보나(덱 — `_ORTHO` 육면체 둘(PID 1 · A = (1,0,0) · D = (0,1,0)) · 맨 육면체 하나(PID 2)).
  O-1 ★full PID 1 — 두 요소가 *ELEMENT_SOLID_ORTHO 에 그대로(맨 *ELEMENT_SOLID 에 PID 1 없음) · A · D 줄이 원문 그대로
  O-2 ★두 요소가 서로 · PID 2 와 절점을 나눠 쓰지 않는다(자리는 옛 코너 그대로 1e-9) · *SECTION_SOLID_PERI(SECID 1). 원 절점은 사용자 결정 F2-3
      (2026-12-06)대로 — 대상 요소만 쓰는 원 절점은 EID 가 가장 작은 요소가 원 번호(요소 1 의 1 · 4 · 5 · 8 · 요소 2 의 9 ~ 12), PID 2 도 쓰는
      절점(2 · 3 · 6 · 7)은 PID 2 에 남고 대상 요소는 새 번호(이 전 판은 두 요소의 절점이 모두 새 번호였다)
  O-3 되읽기 info --strict rc 0

usage: test_disconnect_full_ortho.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
A_LINE, D_LINE = "%16.6f%16.6f%16.6f" % (1.0, 0.0, 0.0), "%16.6f%16.6f%16.6f" % (0.0, 1.0, 0.0)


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


def deck():
    pts = [(x, y, z) for z in (0.0, 1.0, 2.0) for (x, y) in ((0, 0), (1, 0), (1, 1), (0, 1))]
    pts += [(x + 1.0, y, z) for z in (0.0, 1.0) for (x, y) in ((0, 0), (1, 0), (1, 1), (0, 1))]
    return "\n".join(["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (k + 1, *p) for k, p in enumerate(pts)] + [
        "*PART", "ortho", "%10d%10d%10d" % (1, 1, 1),
        "*PART", "plain", "%10d%10d%10d" % (2, 2, 1),
        "*SECTION_SOLID", "%10d%10d" % (1, 1), "*SECTION_SOLID", "%10d%10d" % (2, 1),
        "*MAT_ELASTIC", "%10d%10.2e%10.1f%10.2f" % (1, 7.8e-9, 210000.0, 0.3),
        "*ELEMENT_SOLID_ORTHO",
        "%8d%8d" % (1, 1), "".join("%8d" % v for v in (1, 2, 3, 4, 5, 6, 7, 8)), A_LINE, D_LINE,
        "%8d%8d" % (2, 1), "".join("%8d" % v for v in (5, 6, 7, 8, 9, 10, 11, 12)), A_LINE, D_LINE,
        "*ELEMENT_SOLID",
        "%8d%8d" % (3, 2) + "".join("%8d" % v for v in (2, 13, 14, 3, 6, 17, 18, 7)),
        "*END", ""])


def blocks(text):
    out, kw = {}, None
    for l in text.split("\n"):
        if l.startswith("*"):
            kw = l.split()[0].upper()
            out.setdefault(kw, [])
            continue
        if kw and l.strip() and not l.startswith("$"):
            out[kw].append(l.rstrip())
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="disc_full_ortho_")
    try:
        write(os.path.join(d, "m.k"), deck())
        write(os.path.join(d, "f.yaml"), "base_model: m.k\noutput: f\noperations:\n  - type: disconnect\n    mode: full\n    target_pid: 1\n")
        rc, out = run(binary, d, "assemble", "f.yaml")
        t = open(os.path.join(d, "f.k"), encoding="utf-8").read() if rc == 0 else ""
        b = blocks(t)
        orows = b.get("*ELEMENT_SOLID_ORTHO", [])
        cards = [orows[i:i + 4] for i in range(0, len(orows), 4)]
        check("O-1 rc 0", rc == 0, out[-300:])
        check("O-1 ★두 요소가 *ELEMENT_SOLID_ORTHO 에 · A · D 원문 그대로 · 맨 *ELEMENT_SOLID 에 PID 1 없음",
              len(cards) == 2 and all(c[2] == A_LINE and c[3] == D_LINE for c in cards) and
              not [l for l in b.get("*ELEMENT_SOLID", []) if len(l) >= 16 and l[8:16].strip() == "1"], (orows, b.get("*ELEMENT_SOLID")))
        xyz = {}
        for l in b.get("*NODE", []):
            xyz[int(l[:8])] = tuple(float(l[8 + 16 * k:24 + 16 * k]) for k in range(3))
        old = {k + 1: p for k, p in enumerate([(x, y, z) for z in (0.0, 1.0, 2.0) for (x, y) in ((0, 0), (1, 0), (1, 1), (0, 1))])}
        ok, ns = len(cards) == 2, []
        for c, olds in zip(cards, ((1, 2, 3, 4, 5, 6, 7, 8), (5, 6, 7, 8, 9, 10, 11, 12))):
            nn = [int(c[1][k:k + 8]) for k in range(0, 64, 8)]
            ns += nn
            keep = {1, 4, 5, 8} if olds[0] == 1 else {9, 10, 11, 12}   # F2-3 — 원 번호를 쓰는 자리
            ok = ok and all((n == o) if o in keep else (n > 18) for n, o in zip(nn, olds)) and \
                all(n in xyz and max(abs(xyz[n][q] - old[o][q]) for q in range(3)) < 1e-9 for n, o in zip(nn, olds))
        check("O-2 ★두 요소가 서로 · PID 2 와 나눠 쓰지 않는다 · 원 절점은 F2-3 대로 · 자리는 옛 코너 그대로(1e-9)", ok and len(set(ns)) == 16 and
              not (set(ns) & {2, 3, 6, 7, 13, 14, 17, 18}), (cards, ns[:16]))
        check("O-2 *SECTION_SOLID_PERI SECID 1", any(l[:10].strip() == "1" for l in b.get("*SECTION_SOLID_PERI", [])), b.get("*SECTION_SOLID_PERI"))
        rc2, o2 = run(binary, d, "info", "f.k", "--strict")
        check("O-3 되읽기 info --strict rc 0", rc2 == 0, o2[-400:])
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
