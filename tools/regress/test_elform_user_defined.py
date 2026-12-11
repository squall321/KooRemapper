#!/usr/bin/env python3
# elform 이 덧카드가 따라야 하는 ELFORM(사용자 정의 101 ~ 105 · 셸 201 IGA)을 건너뛰고 경고하는지 보는 회귀 시험(사용자 결정 F4-2 (가) · δ8a M11)
"""elform 과 덧카드가 따라야 하는 ELFORM(δ8a M11 · 2026-12-09 · 사용자 결정 F4-2 (가)).

왜 이 시험이 있나.

  ELFORM 101 ~ 105(사용자 정의 요소)는 섹션 Card 1 뒤에 「NIPP NXDOF IUNF IHGF ITAJ LMC NHSV ILOC」 카드와 적분점 카드 NIPP 장이 따라야 하고
  (Vol_I *SECTION_SOLID · *SECTION_SHELL · 부록 C), 셸 201 은 IGA 셸(*ELEMENT_SHELL_NURBS_PATCH 같은 다른 요소 키워드)이다. 셋 다 Vol_I 목록 안의
  수라 G1-1 이 막지 않았다 — elform 101 은 덧카드 없는 「1 101」 섹션을, 101 섹션에 elform 2 는 ELFORM 칸만 고쳐 덧카드가 남은 1차 섹션(되읽기
  strict rc 1)을 냈다(rc 0). 결정 — 101 ~ 105 · 셸 201 은 「목록에 없는 수」 와 같이 건너뛰고 까닭을 경고하며, 101 ~ 105 섹션을 다른 수로 바꾸는
  파트도 건너뛴다(rc 0 · 섹션 그대로).

덱 — PID 1 육면체(SECID 1 · *SECTION_SOLID 1) · PID 2 사각 셸(SECID 2 · *SECTION_SHELL 2) · PID 3 육면체(SECID 3 · *SECTION_SOLID 101 + Card 2 ·
적분점 한 장) · PID 4 사각 셸(SECID 4 · *SECTION_SHELL 103 + Card 5 · 적분점 한 장) · PID 5 사면체(SECID 5 · *SECTION_SOLID 101 + 덧카드).

무엇을 보나.
  U-1 ★elform 101 PID 1 — 섹션 그대로 · [WARN] 「덧카드가 따라야 하는 ELFORM(101)」 · 끝 글 *SECTION_SOLID 0
  U-2 ★elform 105 PID 2 — 셸 섹션 그대로 · [WARN]
  U-3 ★elform 201 PID 2 — 셸 섹션 그대로 · [WARN] 「덧카드가 따라야 하는 ELFORM(201)」
  U-4 elform 201 PID 1 — 솔리드 목록에 없는 수(앞 판 그대로 · G1-1) · 섹션 그대로
  U-5 ★elform 2 PID 3(섹션 101) — 섹션 묶음 바이트 그대로 · [WARN] 「섹션이 덧카드가 따르는 ELFORM(101 ~ 105)이다」
  U-6 ★elform 16 PID 4(셸 섹션 103) — 섹션 묶음 바이트 그대로 · [WARN]
  U-7 ★elform 17 PID 5(사면체 · 섹션 101) — 올리지 않는다(새 절점 0 · 4 절점 카드 그대로) · 섹션 그대로
  U-8 ★elform 2 모든 파트 — PID 1 · 2 만 2 · 101/103 섹션 셋 그대로 · 끝 글 *SECTION_SOLID 1 · *SECTION_SHELL 1 · 경고 한 줄(PID 3, 4, 5 — 까닭마다 한 줄)
  U-9 되읽기 info --strict rc 0(U-1 ~ U-8 산출)
  시작 판(3c451cd4)에서 빨강 — U-1 ~ U-3 · U-5 ~ U-8 의 ★.

usage: test_elform_user_defined.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-600:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def nd(i, x, y, z):
    return "%8d%16.6f%16.6f%16.6f" % (i, x, y, z)


SEC101 = ["*SECTION_SOLID", "%10d%10d" % (3, 101), "%10d%10d%10d%10d" % (1, 0, 0, 1), "%10.1f%10.1f%10.1f%10.1f" % (0.0, 0.0, 0.0, 8.0)]
SEC103 = ["*SECTION_SHELL", "%10d%10d" % (4, 103), "     1.000     1.000     1.000     1.000",
          "%10d%10d%10d%10d" % (1, 0, 0, 1), "%10.1f%10.1f%10.1f" % (0.0, 0.0, 4.0)]
SEC101T = ["*SECTION_SOLID", "%10d%10d" % (5, 101), "%10d%10d%10d%10d" % (1, 0, 0, 1), "%10.2f%10.2f%10.2f%10.4f" % (0.25, 0.25, 0.25, 0.1667)]


def deck():
    c = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
    L = ["*KEYWORD", "*NODE"]
    L += [nd(k + 1, x, y, z) for k, (x, y, z) in enumerate(c)]                        # 육면체 PID 1 · 1-8
    L += [nd(11, 3, 0, 0), nd(12, 4, 0, 0), nd(13, 4, 1, 0), nd(14, 3, 1, 0)]          # 사각 셸 PID 2
    L += [nd(21 + k, 6 + x, y, z) for k, (x, y, z) in enumerate(c)]                   # 육면체 PID 3 · 21-28
    L += [nd(31, 9, 0, 0), nd(32, 10, 0, 0), nd(33, 10, 1, 0), nd(34, 9, 1, 0)]        # 사각 셸 PID 4
    L += [nd(41, 12, 0, 0), nd(42, 13, 0, 0), nd(43, 12, 1, 0), nd(44, 12, 0, 1)]      # 사면체 PID 5
    L += ["*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % n for n in range(1, 9)),
          "%8d%8d" % (3, 3) + "".join("%8d" % n for n in range(21, 29)),
          "%8d%8d" % (5, 5) + "".join("%8d" % n for n in (41, 42, 43, 44, 44, 44, 44, 44))]
    L += ["*ELEMENT_SHELL", "%8d%8d%8d%8d%8d%8d" % (2, 2, 11, 12, 13, 14), "%8d%8d%8d%8d%8d%8d" % (4, 4, 31, 32, 33, 34)]
    for t, pid in (("hexp", 1), ("quadp", 2), ("udsolid", 3), ("udshell", 4), ("udtet", 5)):
        L += ["*PART", t, "%10d%10d%10d" % (pid, pid, 1)]
    L += ["*SECTION_SOLID", "%10d%10d" % (1, 1), "*SECTION_SHELL", "%10d%10d" % (2, 2), "     1.000     1.000     1.000     1.000"]
    L += SEC101 + SEC103 + SEC101T
    L += ["*MAT_ELASTIC", "         1 7.850e-09  210000.0      0.30", "*END", ""]
    return "\n".join(L)


def block_of(text, sid):
    """SECID sid 의 섹션 블록(키워드 줄 + 데이터 줄 — 주석 뺌)."""
    lines = text.split("\n")
    for i, l in enumerate(lines):
        if not l.startswith("*SECTION_"):
            continue
        j = i + 1
        rows = []
        while j < len(lines) and not lines[j].startswith("*"):
            if lines[j].strip() and not lines[j].startswith("$"):
                rows.append(lines[j].rstrip())
            j += 1
        if rows and rows[0][:10].strip() == str(sid):
            return [l.split()[0]] + rows
    return None


def elform_of(text, sid):
    b = block_of(text, sid)
    return b[1][10:20].strip() if b else None


def count_nodes(text):
    on, n = False, 0
    for l in text.split("\n"):
        if l.startswith("*"):
            on = l.split()[0].upper() == "*NODE"
            continue
        if on and l.strip() and not l.startswith("$"):
            n += 1
    return n


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="elform_ud_")
    outs = []
    try:
        src = deck()
        with open(os.path.join(d, "m.k"), "w", newline="\n") as f:
            f.write(src)

        def go(name, ef, pid=None):
            ops = "  - type: elform\n    target_elform: %s\n" % ef + ("    target_pid: %d\n" % pid if pid else "")
            with open(os.path.join(d, name + ".yaml"), "w", newline="\n") as f:
                f.write("base_model: m.k\noutput: %s_o\noperations:\n%s" % (name, ops))
            rc, out = run(binary, d, "assemble", name + ".yaml")
            p = os.path.join(d, name + "_o.k")
            t = open(p).read() if rc == 0 and os.path.exists(p) else ""
            if t:
                outs.append(name + "_o.k")
            return rc, out, t

        W = "[WARN] elform: 파트 1 개(PID %d)는 섹션을 그대로 두고 건너뛰었다 — 덧카드가 따라야 하는 ELFORM(%s) — elform 은 그 카드를 짓지 않는다"
        rc, out, t = go("u1", "101", 1)
        check("U-1 ★elform 101 PID 1 — 섹션 그대로 · [WARN] 덧카드 · *SECTION_SOLID 0",
              rc == 0 and elform_of(t, 1) == "1" and (W % (1, "101")) in out and "*SECTION_SOLID 0 part(s)" in out, (rc, elform_of(t, 1), out[-500:]))
        rc, out, t = go("u2", "105", 2)
        check("U-2 ★elform 105 PID 2 — 셸 섹션 그대로 · [WARN]",
              rc == 0 and elform_of(t, 2) == "2" and (W % (2, "105")) in out and "*SECTION_SHELL 0 part(s)" in out, (rc, elform_of(t, 2), out[-500:]))
        rc, out, t = go("u3", "201", 2)
        check("U-3 ★elform 201 PID 2 — 셸 섹션 그대로 · [WARN] 201",
              rc == 0 and elform_of(t, 2) == "2" and (W % (2, "201")) in out, (rc, elform_of(t, 2), out[-500:]))
        rc, out, t = go("u4", "201", 1)
        check("U-4 elform 201 PID 1 — 솔리드 목록에 없는 수(G1-1) · 섹션 그대로",
              rc == 0 and elform_of(t, 1) == "1" and "목록에 없는 ELFORM(201)" in out, (rc, elform_of(t, 1), out[-500:]))
        W2 = "[WARN] elform: 파트 1 개(PID %d)는 섹션을 그대로 두고 건너뛰었다 — 섹션이 덧카드가 따르는 ELFORM(101 ~ 105)이다 — elform 은 그 카드를 지우지 않는다"
        rc, out, t = go("u5", "2", 3)
        check("U-5 ★elform 2 PID 3(섹션 101) — 묶음 바이트 그대로 · [WARN]",
              rc == 0 and block_of(t, 3) == block_of(src, 3) and (W2 % 3) in out and "*SECTION_SOLID 0 part(s)" in out, (rc, block_of(t, 3), out[-500:]))
        rc, out, t = go("u6", "16", 4)
        check("U-6 ★elform 16 PID 4(셸 섹션 103) — 묶음 바이트 그대로 · [WARN]",
              rc == 0 and block_of(t, 4) == block_of(src, 4) and (W2 % 4) in out, (rc, block_of(t, 4), out[-500:]))
        rc, out, t = go("u7", "17", 5)
        check("U-7 ★elform 17 PID 5(사면체 · 섹션 101) — 올리지 않는다 · 섹션 그대로",
              rc == 0 and count_nodes(t) == count_nodes(src) and block_of(t, 5) == block_of(src, 5) and (W2 % 5) in out and "TET10" not in out,
              (rc, count_nodes(t), out[-500:]))
        rc, out, t = go("u8", "2")
        check("U-8 ★elform 2 모든 파트 — PID 1 · 2 만 2 · 101/103 섹션 그대로 · 셈 1 · 1",
              rc == 0 and elform_of(t, 1) == "2" and elform_of(t, 2) == "2" and all(block_of(t, s) == block_of(src, s) for s in (3, 4, 5)) and
              "*SECTION_SOLID 1 part(s), *SECTION_SHELL 1 part(s)" in out and "파트 3 개(PID 3, 4, 5)는 섹션을 그대로 두고 건너뛰었다" in out,
              (rc, [elform_of(t, s) for s in (1, 2)], out[-600:]))
        bad = []
        for o in outs:
            rc2, o2 = run(binary, d, "info", o, "--strict")
            if rc2 != 0:
                bad.append((o, o2[-300:]))
        check("U-9 되읽기 info --strict rc 0(%d 산출)" % len(outs), len(outs) == 8 and not bad, (len(outs), bad))
    finally:
        shutil.rmtree(d, ignore_errors=True)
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
