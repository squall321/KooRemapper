#!/usr/bin/env python3
# disconnect czm · mefem 이 2차 셸(N5-N8 에 절점)의 코너만 고쳐 중간절점을 버리지 않고 rc 1 로 멈추는지 보는 회귀 시험(δ8a M10)
"""disconnect czm · mefem 과 2차 셸(δ8a M10 · 2026-12-06).

왜 이 시험이 있나.

  czm · mefem 은 경계 절점을 파트마다 나눠 셸 카드를 고쳐 쓴다. 셸의 새 절점 표는 코너 넷뿐이라 8 절점 사각 · 6 절점 삼각 셸(카드의 N5-N8 에 절점)은
  코너만 고쳐 쓰고 N5-N8 을 버렸다 — ELFORM 23 · 24 섹션 아래 4 절점 카드 · 옛 중간절점 고아(rc 0). 셸의 중간절점을 나눠 묶는 길은 정하지 않았으므로
  솔리드의 「27 · 64 절점은 rc 1」 과 같은 규칙으로 멈춘다. 같은 assemble 에서 앞 op(quad8)이 올린 셸도 나눠야 하면 같은 글로 rc 1 이고 나누지 않는
  셸은 그대로다(두 걸음과 같다).

무엇을 보나.
  D-1 ★겹친 8 절점 셸 둘(PID 1 · 2) — czm · mefem rc 1 · 「2차 셸(EID 2 · PID 2 …)은 나누지 못한다」 · 산출 없음
  D-2 ★육면체 둘 사이 경계 절점을 쓰는 8 절점 셸 — czm rc 1
  D-3 대조 — 같은 덱의 4 절점 셸이면 rc 0
  D-4 ★같은 assemble 의 quad8 → czm(그 셸을 나눠야 한다) — rc 1 · 같은 글(두 걸음과 같다)
  D-5 같은 assemble 의 quad8(경계 밖 셸) → czm(솔리드 경계) — rc 0 · 두 걸음과 같은 산출
  시작 판(3c451cd4)에서 빨강 — ★.

usage: test_disconnect_second_order_shell.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
TAIL = ["*MAT_ELASTIC", "         1 7.850e-09  210000.0      0.30", "*END", ""]
SEC = "     1.000     1.000     1.000     1.000"


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-500:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def nd(i, x, y, z):
    return "%8d%16.6f%16.6f%16.6f" % (i, x, y, z)


def pair(second):
    base = [(1, 0, 0, 0), (2, 1, 0, 0), (3, 1, 1, 0), (4, 0, 1, 0), (5, .5, 0, 0), (6, 1, .5, 0), (7, .5, 1, 0), (8, 0, .5, 0)]
    ns = range(1, 9) if second else range(1, 5)
    L = ["*KEYWORD", "*NODE"] + [nd(*p) for p in base] + ["*ELEMENT_SHELL"] + ["%8d%8d" % (e, e) + "".join("%8d" % n for n in ns) for e in (1, 2)]
    for p in (1, 2):
        L += ["*PART", "s%d" % p, "%10d%10d%10d" % (p, p, 1)]
    for p in (1, 2):
        L += ["*SECTION_SHELL", "%10d%10d" % (p, 23 if second else 2), SEC]
    return "\n".join(L + TAIL)


def solid_shell(second):
    pts = [(1, 0, 0, 0), (2, 1, 0, 0), (3, 1, 1, 0), (4, 0, 1, 0), (5, 0, 0, 1), (6, 1, 0, 1), (7, 1, 1, 1), (8, 0, 1, 1), (9, 2, 0, 0), (10, 2, 1, 0),
           (11, 2, 0, 1), (12, 2, 1, 1), (13, .5, 0, 1), (14, 1, .5, 1), (15, .5, 1, 1), (16, 0, .5, 1)]
    sh = (5, 6, 7, 8, 13, 14, 15, 16) if second else (5, 6, 7, 8)
    L = ["*KEYWORD", "*NODE"] + [nd(*p) for p in pts]
    L += ["*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % n for n in (1, 2, 3, 4, 5, 6, 7, 8)), "%8d%8d" % (3, 3) + "".join("%8d" % n for n in (2, 9, 10, 3, 6, 11, 12, 7)),
          "*ELEMENT_SHELL", "%8d%8d" % (2, 2) + "".join("%8d" % n for n in sh)]
    L += ["*PART", "h", "%10d%10d%10d" % (1, 1, 1), "*PART", "s", "%10d%10d%10d" % (2, 2, 1), "*PART", "h3", "%10d%10d%10d" % (3, 3, 1),
          "*SECTION_SOLID", "%10d%10d" % (1, 1), "*SECTION_SHELL", "%10d%10d" % (2, 23 if second else 2), SEC, "*SECTION_SOLID", "%10d%10d" % (3, 1)]
    return "\n".join(L + TAIL)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="disc_so_shell_")
    try:
        def go(tag, text, ops):
            sub = os.path.join(d, tag)
            os.makedirs(sub)
            with open(os.path.join(sub, "m.k"), "w", newline="\n") as f:
                f.write(text)
            with open(os.path.join(sub, "c.yaml"), "w", newline="\n") as f:
                f.write("base_model: m.k\noutput: o\noperations:\n" + ops)
            rc, out = run(binary, sub, "assemble", "c.yaml")
            return rc, out, os.path.exists(os.path.join(sub, "o.k"))

        dis = "  - type: disconnect\n    mode: %s\n    target_pid: 0\n    failure_strain: 0.085\n"
        word = "2차 셸(EID 2 · PID 2 · 카드의 N5-N8 에 절점)은 나누지 못한다"
        for m in ("czm", "mefem"):
            rc, out, wrote = go("p2_" + m, pair(True), dis % m)
            check("D-1 ★겹친 8 절점 셸 둘 — %s rc 1 · 「%s」 · 산출 없음" % (m, word[:20]), rc == 1 and word in out and not wrote, (rc, out[-400:]))
        rc, out, wrote = go("ss2", solid_shell(True), dis % "czm")
        check("D-2 ★경계 절점을 쓰는 8 절점 셸 — czm rc 1", rc == 1 and word in out and not wrote, (rc, out[-400:]))
        bad = []
        for tag, text in (("p1", pair(False)), ("ss1", solid_shell(False))):
            rc, out, wrote = go(tag, text, dis % "czm")
            if rc != 0 or not wrote:
                bad.append((tag, rc, out[-300:]))
        check("D-3 대조 — 4 절점 셸이면 czm rc 0", not bad, bad)
        rc, out, wrote = go("chain", pair(False), "  - type: quad8\n    target_pid: 2\n" + dis % "czm")
        check("D-4 ★같은 assemble 의 quad8 → czm(그 셸을 나눠야 한다) — rc 1 · 같은 글", rc == 1 and word in out and not wrote, (rc, out[-400:]))
        # D-5 — 경계 밖 셸(PID 2 · 육면체 둘과 떨어진 사각)을 quad8 로 올린 뒤 솔리드 경계 czm
        far = solid_shell(False).replace("%8d%8d%8d%8d%8d%8d" % (2, 2, 5, 6, 7, 8), "%8d%8d%8d%8d%8d%8d" % (2, 2, 13, 14, 15, 16))
        rc1, out1, w1 = go("far1", far, "  - type: quad8\n    target_pid: 2\n" + dis % "czm")
        rca, outa, wa = go("far_a", far, "  - type: quad8\n    target_pid: 2\n")
        same = False
        if wa:
            rcb, outb, wb = go("far_b", open(os.path.join(d, "far_a", "o.k")).read(), dis % "czm")
            same = rc1 == 0 and rcb == 0 and open(os.path.join(d, "far1", "o.k")).read() == open(os.path.join(d, "far_b", "o.k")).read()
        check("D-5 같은 assemble 의 quad8(경계 밖 셸) → czm — rc 0 · 두 걸음과 같은 산출", same, (rc1, out1[-300:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f[:500])
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
