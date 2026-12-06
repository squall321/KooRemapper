#!/usr/bin/env python3
# 대상 파트가 대상 밖 파트와 나눠 쓰는 섹션을 바꿀 때 대상 파트만 섹션 사본으로 옮기는지 보는 회귀 시험(사용자 결정 G2 (가) · δ7a N4)
"""나눠 쓰는 섹션(δ7a N4 · 2026-12-06 · 사용자 결정 G2 (가)).

왜 이 시험이 있나.

  convert(hex20 · tet10 · quad8 · tria6) · elform · disconnect full 은 대상 파트의 섹션을 고친다. 그 섹션을 대상 밖 파트도 쓰면 그 파트도 함께
  바뀌었다 — convert 는 대상 밖 파트의 1차 요소를 2차 ELFORM 아래 두었고(되읽기 「기하를 믿을 수 없는 2차 솔리드」), elform 은 그 파트의
  공식까지 바꿨으며, disconnect full 은 대상 밖 파트도 *SECTION_SOLID_PERI 아래로 보냈다(rc 0). 결정 — 바뀌는 파트와 안 바뀌는 파트가 한 섹션을
  나눠 쓰면 바뀌는 파트들만 새 SECID(인클루드까지 본 가장 큰 번호 다음)의 섹션 사본으로 옮기고 그 사본만 바꾼다(사본은 원 묶음의 키워드 · 제목 ·
  나머지 칸 그대로 · SECID 만 새 번호). 그 섹션을 쓰는 파트가 모두 바뀌면 사본 없이 그대로 바꾼다.

무엇을 보나(덱 — PID 1 · 2 가 SECID 1 을 나눠 쓴다).
  S-1 ★hex20 PID 1 — PID 1 은 SECID 2(*SECTION_SOLID 2 23) · PID 2 는 SECID 1 ELFORM 1 그대로 · 되읽기 strict rc 0 · 「기하를 믿을 수 없는」 없음
  S-2 ★tet10 · quad8 · tria6 PID 1 — 사본 섹션(셸은 두께 카드까지 그대로) · PID 2 그대로
  S-3 ★elform 2 PID 1 — 사본 ELFORM 2 · PID 2 는 1
  S-4 elform target_pids [1, 2] · 모든 파트 — 사본 없이 SECID 1 을 그대로 바꾼다(섹션 수 그대로)
  S-5 ★disconnect full PID 1 — *SECTION_SOLID_PERI 는 새 SECID 2 · *SECTION_SOLID 1 은 PID 2 몫으로 그대로
  S-6 ★`*SECTION_SHELL_TITLE` · 뒤 칸(NIP · PROPT …) — 사본이 키워드 · 제목 · 나머지 칸 그대로(SECID · ELFORM 만 다르다)
  S-7 ★LONG 덱(*KEYWORD LONG=Y) — 사본이 20 칸 · PART 카드의 SECID 칸도 20 칸 자리
  S-8 ★새 SECID 는 인클루드까지 본 가장 큰 번호 다음 — 인클루드에 SECID 7 이면 8
  S-9 ★한 처리에서 섹션 둘이 갈리면 원 SECID 차례로 번호 — SECID 1(PID 1 · 2) · 3(PID 3 · 4)에 target_pids [3, 1] → 1 의 사본 4 · 3 의 사본 5
  S-10 ★대상 밖 파트가 인클루드에만 있어도 사본 — 인클루드 파트(PID 9)가 SECID 1 을 쓴다(주 덱 PID 2 는 SECID 2)
  S-11 ★elform 16 모든 파트 — 육면체 파트와 사면체 파트가 SECID 1 을 나눠 쓰면 사면체 파트만 사본(16) · 육면체 파트는 1 그대로(G1 건너뜀)
  S-12 같은 assemble 의 elform 2 → elform 3(PID 1) = 두 걸음(사본 SECID 2 가 3)
  S-13 되읽기 info --strict rc 0(산출 전부)
  S-14 ★나눠 쓰는 SECID 가 덱 어디에도 정의되지 않았으면(섹션 없는 덱) 사본 없이 예전처럼 — rc 0 · 파트 카드 그대로(2026-12-06 — a8661b24 는
       「섹션을 찾지 못했다」 rc 1 이라 저장소 예제 squeeze_interference 의 hex20 PID 1 이 막혔다)
  시작 판(3c451cd4)에서 빨강 — ★.

usage: test_shared_section_copy.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
MAT = ["*MAT_ELASTIC", "         1 7.850e-09  210000.0      0.30"]


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-700:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def nd(i, x, y, z):
    return "%8d%16.6f%16.6f%16.6f" % (i, x, y, z)


def hexes(n, ox=0.0, base=0):
    c = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
    return [nd(base + k + 1, ox + x, y, z) for k, (x, y, z) in enumerate(c)]


def deck(kind, sec_lines=None, parts=None, head="*KEYWORD", extra=()):
    """kind — hex · tet · quad · tria · hextet(PID 1 육면체 · PID 2 사면체) · four(PID 1 · 2 → SECID 1, PID 3 · 4 → SECID 3)"""
    L = [head, "*NODE"]
    if kind in ("hex", "four"):
        L += hexes(0, 0.0, 0) + hexes(0, 3.0, 10)
        el = ["*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % n for n in range(1, 9)), "%8d%8d" % (2, 2) + "".join("%8d" % n for n in range(11, 19))]
        if kind == "four":
            L += hexes(0, 6.0, 20) + hexes(0, 9.0, 30)
            el += ["%8d%8d" % (3, 3) + "".join("%8d" % n for n in range(21, 29)), "%8d%8d" % (4, 4) + "".join("%8d" % n for n in range(31, 39))]
    elif kind == "hextet":
        L += hexes(0, 0.0, 0) + [nd(11, 5, 0, 0), nd(12, 6, 0, 0), nd(13, 5, 1, 0), nd(14, 5, 0, 1)]
        el = ["*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % n for n in range(1, 9)), "%8d%8d%8d%8d%8d%8d%8d%8d%8d%8d" % (2, 2, 11, 12, 13, 14, 14, 14, 14, 14)]
    elif kind == "tet":
        L += [nd(1, 0, 0, 0), nd(2, 1, 0, 0), nd(3, 0, 1, 0), nd(4, 0, 0, 1), nd(11, 5, 0, 0), nd(12, 6, 0, 0), nd(13, 5, 1, 0), nd(14, 5, 0, 1)]
        el = ["*ELEMENT_SOLID", "%8d%8d%8d%8d%8d%8d%8d%8d%8d%8d" % (1, 1, 1, 2, 3, 4, 4, 4, 4, 4), "%8d%8d%8d%8d%8d%8d%8d%8d%8d%8d" % (2, 2, 11, 12, 13, 14, 14, 14, 14, 14)]
    else:
        L += [nd(1, 0, 0, 0), nd(2, 1, 0, 0), nd(3, 1, 1, 0), nd(4, 0, 1, 0), nd(11, 5, 0, 0), nd(12, 6, 0, 0), nd(13, 6, 1, 0), nd(14, 5, 1, 0)]
        if kind == "quad":
            el = ["*ELEMENT_SHELL", "%8d%8d%8d%8d%8d%8d" % (1, 1, 1, 2, 3, 4), "%8d%8d%8d%8d%8d%8d" % (2, 2, 11, 12, 13, 14)]
        else:
            el = ["*ELEMENT_SHELL", "%8d%8d%8d%8d%8d%8d" % (1, 1, 1, 2, 3, 3), "%8d%8d%8d%8d%8d%8d" % (2, 2, 11, 12, 13, 13)]
    L += el
    if parts is None:
        parts = [(1, 1), (2, 1)] + ([(3, 3), (4, 3)] if kind == "four" else [])
    for pid, sid in parts:
        L += ["*PART", "p%d" % pid, "%10d%10d%10d" % (pid, sid, 1)]
    if sec_lines is None:
        if kind in ("quad", "tria"):
            sec_lines = ["*SECTION_SHELL", "%10d%10d" % (1, 2), "     1.000     1.000     1.000     1.000"]
        else:
            sec_lines = ["*SECTION_SOLID", "%10d%10d" % (1, 10 if kind == "tet" else 1)]
            if kind == "four":
                sec_lines += ["*SECTION_SOLID", "%10d%10d" % (3, 1)]
    L += sec_lines + MAT + list(extra) + ["*END", ""]
    return "\n".join(L)


def blocks(text):
    out, cur = [], None
    for l in text.split("\n"):
        if l.startswith("*"):
            cur = [l.strip().upper(), []]
            out.append(cur)
            continue
        if cur is not None and l.strip() and not l.startswith("$"):
            cur[1].append(l.rstrip())
    return out


def part_sec(text, fw=10):
    """PID → SECID"""
    r = {}
    for kw, rows in blocks(text):
        if kw.startswith("*PART"):
            for k in range(0, len(rows) - 1, 2):
                c = rows[k + 1]
                r[int(c[0:fw])] = int(c[fw:2 * fw])
    return r


def sections(text, fw=10):
    """SECID → (키워드, ELFORM, 데이터 줄들)"""
    r = {}
    for kw, rows in blocks(text):
        if kw.startswith("*SECTION_"):
            t = 1 if "_TITLE" in kw else 0
            c = rows[t]
            r[int(c[0:fw])] = (kw, int(c[fw:2 * fw]), rows)
    return r


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="shared_sec_")
    outs = []
    try:
        def go(tag, model_text, ops, files=()):
            sub = os.path.join(d, tag)
            os.makedirs(sub)
            with open(os.path.join(sub, "m.k"), "w", newline="\n") as f:
                f.write(model_text)
            for name, text in files:
                with open(os.path.join(sub, name), "w", newline="\n") as f:
                    f.write(text)
            with open(os.path.join(sub, "c.yaml"), "w", newline="\n") as f:
                f.write("base_model: m.k\noutput: o\noperations:\n" + ops)
            rc, out = run(binary, sub, "assemble", "c.yaml")
            p = os.path.join(sub, "o.k")
            t = open(p).read() if rc == 0 and os.path.exists(p) else ""
            if t:
                outs.append(sub)
            return rc, out, t

        # S-1
        rc, out, t = go("s1", deck("hex"), "  - type: hex20\n    target_pid: 1\n")
        ps, ss = part_sec(t), sections(t)
        check("S-1 ★hex20 PID 1 — PID 1 → SECID 2(23) · PID 2 → SECID 1(1)", rc == 0 and ps.get(1) == 2 and ps.get(2) == 1 and
              ss.get(2, ("", 0))[1] == 23 and ss.get(1, ("", 0))[1] == 1, (rc, ps, {k: v[:2] for k, v in ss.items()}, out[-400:]))
        rc2, info = run(binary, os.path.join(d, "s1"), "info", "o.k", "--strict") if t else (1, "")
        check("S-1 ★되읽기 strict rc 0 · 「기하를 믿을 수 없는」 없음 · 글 「새 섹션(SECID 2 · 원 섹션 사본)」", rc2 == 0 and "믿을 수 없는" not in info and
              "새 섹션(SECID 2 · 원 섹션 사본)으로 옮겨" in out, (rc2, info[-300:], out[-300:]))
        # S-2
        for kind, op, ef in (("tet", "tet10", 17), ("quad", "quad8", 23), ("tria", "tria6", 24)):
            rc, out, t = go("s2_" + kind, deck(kind), "  - type: %s\n    target_pid: 1\n" % op)
            ps, ss = part_sec(t), sections(t)
            base = sections(deck(kind))[1]
            check("S-2 ★%s PID 1 — 사본 SECID 2(%d · 뒤 카드 그대로) · PID 2 그대로" % (op, ef), rc == 0 and ps.get(1) == 2 and ps.get(2) == 1 and
                  ss.get(2, ("", 0))[1] == ef and ss.get(1) == base and ss.get(2, ("", 0, []))[2][1:] == base[2][1:], (rc, ps, ss, out[-300:]))
        # S-3
        rc, out, t = go("s3", deck("hex"), "  - type: elform\n    target_pid: 1\n    target_elform: 2\n")
        ps, ss = part_sec(t), sections(t)
        check("S-3 ★elform 2 PID 1 — 사본 SECID 2 ELFORM 2 · PID 2 는 SECID 1 ELFORM 1", rc == 0 and ps == {1: 2, 2: 1} and ss.get(2, ("", 0))[1] == 2 and
              ss.get(1, ("", 0))[1] == 1, (rc, ps, ss, out[-300:]))
        # S-4
        for tag, ops in (("s4a", "  - type: elform\n    target_pids: [1, 2]\n    target_elform: 2\n"), ("s4b", "  - type: elform\n    target_elform: 2\n"),
                         ("s4c", "  - type: hex20\n    target_pids: [1, 2]\n")):
            rc, out, t = go(tag, deck("hex"), ops)
            ps, ss = part_sec(t), sections(t)
            check("S-4 사본 없이 그대로 바꾼다(%s)" % ops.strip().replace("\n", " ")[:60], rc == 0 and ps == {1: 1, 2: 1} and list(ss) == [1] and
                  ss[1][1] in (2, 23) and "원 섹션 사본" not in out, (rc, ps, ss, out[-300:]))
        # S-5
        rc, out, t = go("s5", deck("hex"), "  - type: disconnect\n    mode: full\n    target_pid: 1\n")
        ps, ss = part_sec(t), sections(t)
        check("S-5 ★disconnect full PID 1 — PERI 는 새 SECID 2 · *SECTION_SOLID 1 은 PID 2 몫으로 그대로", rc == 0 and ps == {1: 2, 2: 1} and
              ss.get(2, ("",))[0] == "*SECTION_SOLID_PERI" and ss.get(1, ("",))[0] == "*SECTION_SOLID" and ss[1][1] == 1, (rc, ps, ss, out[-300:]))
        # S-6
        tsec = ["*SECTION_SHELL_TITLE", "shared shell", "%10d%10d%10.3f%10d%10.1f%10d%10d" % (1, 2, 0.833, 5, 1.0, 0, 0), "%10.3f%10.3f%10.3f%10.3f" % (1.5, 1.5, 1.5, 1.5)]
        rc, out, t = go("s6", deck("quad", sec_lines=tsec), "  - type: quad8\n    target_pid: 1\n")
        ss = sections(t)
        c = ss.get(2, ("", 0, ["", "", ""]))
        check("S-6 ★_TITLE 사본 — 키워드 · 제목 · 나머지 칸 그대로(SECID · ELFORM 만)", rc == 0 and c[0] == "*SECTION_SHELL_TITLE" and c[2][0] == "shared shell" and
              c[2][1][20:] == tsec[2][20:] and c[2][2] == tsec[3] and c[1] == 23 and ss.get(1, ("", 0))[1] == 2, (rc, ss, out[-300:]))
        # S-7
        lng = deck("hex", head="*KEYWORD LONG=Y",
                   parts=[], sec_lines=["*PART", "p1", "%20d%20d%20d" % (1, 1, 1), "*PART", "p2", "%20d%20d%20d" % (2, 1, 1), "*SECTION_SOLID", "%20d%20d" % (1, 1)])
        lng = lng.replace(MAT[1], "%20d%20.3e%20.1f%20.2f" % (1, 7.85e-9, 210000.0, 0.3))
        rc, out, t = go("s7", lng, "  - type: elform\n    target_pid: 1\n    target_elform: 2\n")
        ps, ss = part_sec(t, 20), sections(t, 20)
        check("S-7 ★LONG 덱 — 사본 20 칸(SECID 2 ELFORM 2) · PART 1 의 SECID 칸 20 칸 자리", rc == 0 and ps == {1: 2, 2: 1} and ss.get(2, ("", 0))[1] == 2 and
              ss.get(1, ("", 0))[1] == 1, (rc, ps, ss, out[-400:]))
        # S-8
        inc = "*KEYWORD\n*SECTION_SOLID\n%10d%10d\n*END\n" % (7, 1)
        rc, out, t = go("s8", deck("hex", extra=["*INCLUDE", "sec7.k"]), "  - type: elform\n    target_pid: 1\n    target_elform: 2\n", files=[("sec7.k", inc)])
        ps, ss = part_sec(t), sections(t)
        check("S-8 ★새 SECID 는 인클루드까지 본 가장 큰 번호 다음(인클루드 SECID 7 → 8)", rc == 0 and ps.get(1) == 8 and ss.get(8, ("", 0))[1] == 2, (rc, ps, ss, out[-300:]))
        # S-9
        rc, out, t = go("s9", deck("four"), "  - type: elform\n    target_pids: [3, 1]\n    target_elform: 2\n")
        ps, ss = part_sec(t), sections(t)
        check("S-9 ★섹션 둘이 갈리면 원 SECID 차례로(1 → 4 · 3 → 5)", rc == 0 and ps == {1: 4, 2: 1, 3: 5, 4: 3} and ss.get(4, ("", 0))[1] == 2 and
              ss.get(5, ("", 0))[1] == 2 and ss[1][1] == 1 and ss[3][1] == 1, (rc, ps, {k: v[:2] for k, v in ss.items()}, out[-300:]))
        # S-10
        incp = "*KEYWORD\n*PART\npinc\n%10d%10d%10d\n*END\n" % (9, 1, 1)
        rc, out, t = go("s10", deck("hex", parts=[(1, 1), (2, 2)], sec_lines=["*SECTION_SOLID", "%10d%10d" % (1, 1), "*SECTION_SOLID", "%10d%10d" % (2, 1)],
                                    extra=["*INCLUDE", "p9.k"]), "  - type: elform\n    target_pid: 1\n    target_elform: 2\n", files=[("p9.k", incp)])
        ps, ss = part_sec(t), sections(t)
        check("S-10 ★대상 밖 파트가 인클루드에만 — 사본(PID 1 → SECID 3 · 원 SECID 1 은 ELFORM 1)", rc == 0 and ps.get(1) == 3 and ss.get(3, ("", 0))[1] == 2 and
              ss.get(1, ("", 0))[1] == 1 and "PID 9" in out, (rc, ps, ss, out[-300:]))
        # S-11
        rc, out, t = go("s11", deck("hextet"), "  - type: elform\n    target_elform: 16\n")
        ps, ss = part_sec(t), sections(t)
        check("S-11 ★elform 16 모든 파트 — 사면체 파트만 사본 16 · 육면체 파트는 SECID 1 ELFORM 1", rc == 0 and ps == {1: 1, 2: 2} and ss.get(2, ("", 0))[1] == 16 and
              ss[1][1] == 1, (rc, ps, {k: v[:2] for k, v in ss.items()}, out[-400:]))
        # S-12
        rc, out, t = go("s12", deck("hex"), "  - type: elform\n    target_pid: 1\n    target_elform: 2\n  - type: elform\n    target_pid: 1\n    target_elform: 3\n")
        sub2 = os.path.join(d, "s12b")
        os.makedirs(sub2)
        shutil.copy(os.path.join(d, "s3", "o.k"), os.path.join(sub2, "m.k"))
        with open(os.path.join(sub2, "c.yaml"), "w", newline="\n") as f:
            f.write("base_model: m.k\noutput: o\noperations:\n  - type: elform\n    target_pid: 1\n    target_elform: 3\n")
        rcb, outb = run(binary, sub2, "assemble", "c.yaml")
        tb = open(os.path.join(sub2, "o.k")).read() if rcb == 0 else ""
        check("S-12 같은 assemble 의 elform 2 → 3 = 두 걸음(사본 SECID 2 가 3)", rc == 0 and rcb == 0 and part_sec(t) == part_sec(tb) == {1: 2, 2: 1} and
              {k: v[1] for k, v in sections(t).items()} == {k: v[1] for k, v in sections(tb).items()} == {1: 1, 2: 3}, (rc, rcb, sections(t), sections(tb)))
        # S-14 — 섹션이 없는 덱(*SECTION 블록 없음)
        nosec = deck("hex", sec_lines=[])
        rc, out, t = go("s14", nosec, "  - type: hex20\n    target_pid: 1\n")
        check("S-14 ★정의 없는 SECID — rc 0 · 사본 없이 · 파트 카드 그대로", rc == 0 and part_sec(t) == {1: 1, 2: 1} and not sections(t) and
              "원 섹션 사본" not in out, (rc, part_sec(t), sections(t), out[-300:]))
        if outs and outs[-1].endswith("s14"):
            outs.pop()   # 섹션 없는 입력 — 되읽기 strict 는 입력부터 rc 1
        # S-13
        bad = []
        for sub in outs:
            rc, info = run(binary, sub, "info", "o.k", "--strict")
            if rc != 0:
                bad.append((sub, info[-300:]))
        check("S-13 되읽기 info --strict rc 0(%d 덱)" % len(outs), outs and not bad, bad)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f[:700])
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
