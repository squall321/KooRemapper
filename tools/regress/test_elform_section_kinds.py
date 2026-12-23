#!/usr/bin/env python3
# elform 의 숫자 · 별칭을 대상 파트마다 그 섹션 종류(솔리드 · 셸 · 두께 셸)의 ELFORM 으로 읽는지 보는 회귀 시험(사용자 결정 G1-1 · G1-2 (가))
"""elform 과 섹션 종류(δ7a N1 · N2 · N12 · 2026-12-06 · 사용자 결정 G1-1 · G1-2 (가)).

왜 이 시험이 있나.

  같은 숫자 ELFORM 이 *SECTION_SOLID · *SECTION_SHELL · *SECTION_TSHELL 에서 다른 요소를 뜻한다(2 = 완전적분 솔리드 · Belytschko-Tsay 셸 ·
  두께 셸 2 × 2 적분, 16 = 10 절점 사면체 · 차수 그대로인 완전적분 셸). 예전 elform 은 숫자를 한 종류 표로만 읽었다 — 대상에 4 절점 셸이 하나라도
  있으면 셸로 보고 솔리드 섹션은 그대로 둔 채 「changed to 2 for 5 part(s)」 라 말했고(N1), 셸 별칭 16 이 사면체를 10 절점으로 올렸으며(N12),
  *SECTION_TSHELL 은 어떤 수에도 그대로인데 세었다(N2). 결정 — 숫자는 파트마다 그 섹션 종류의 ELFORM 으로 읽어 따로 적용하고(차수 올림은 그 뜻이
  서는 종류 · 꼴에만), 그 종류의 Vol_I 목록에 없는 수인 파트는 섹션을 그대로 두고 경고, 끝 글은 종류마다 센다(rc 0). *SECTION_TSHELL 은
  1 · 2 · 3 · 5 · 6 · 7 이면 바꾸고 그 밖의 수 · 모든 별칭은 건너뛰고 경고. 별칭은 제 종류의 파트에만.

덱 — PID 1 육면체(SECID 1 · *SECTION_SOLID 1) · PID 4 사면체(SECID 4 · 10) · PID 2 사각 셸(SECID 2 · *SECTION_SHELL 2) · PID 5 삼각 셸(SECID 5 · 2) ·
PID 3 두께 셸(SECID 3 · *SECTION_TSHELL 1) · PID 6 사각 + 삼각 셸 한 파트(SECID 6 · 2).

무엇을 보나.
  E-1 ★3 모든 파트 — 섹션 여섯이 모두 3 · 끝 글 「*SECTION_SOLID 2 · *SECTION_SHELL 3 · *SECTION_TSHELL 1」 · 절점 그대로
  E-2 ★16 모든 파트 — 사면체만 10 절점(+6) · 셸 셋은 16(4 절점 그대로) · 육면체 · 두께 셸은 섹션 그대로 + 경고
  E-3 ★23 모든 파트 — 육면체 20 절점(+12) · 사각 셸 8 절점 · 사각 + 삼각 파트는 둘 다 올림 · 삼각만 파트 · 사면체 · 두께 셸은 그대로 + 경고
  E-4 ★24 모든 파트 — 삼각 셸 6 절점 · 사각 + 삼각 파트 둘 다 올림 · 솔리드는 그대로(27 절점으로 못 올린다) · 사각만 파트 그대로
  E-5 ★솔리드 별칭 fully_integrated — 솔리드 둘만 2 · 셸 · 두께 셸은 그대로 + 경고
  E-6 ★셸 별칭 fully_integrated_shell — 셸 셋만 16 · 사면체는 올리지 않는다(새 절점 0)
  E-7 ★두께 셸 2 · `*SECTION_TSHELL_TITLE` 2 — 두께 셸 섹션이 2 · 끝 글 *SECTION_TSHELL 1
  E-8 ★두께 셸 13 · 별칭 hex20 — 두께 셸 섹션 그대로 · 경고 · 셈 0(rc 0)
  E-9 ★2차 내림 — 10 절점 사면체 파트에 13(4 절점으로 내림) · 16(섹션만 · 10 절점 그대로) · 8 절점 사각 셸 파트에 16(4 절점으로 내림 · 예전엔 아무것도 안 했다)
  E-10 되읽기 info --strict rc 0(E-1 ~ E-9 산출)
  시작 판(3c451cd4)에서 빨강 — E-1 ~ E-9 의 ★.

usage: test_elform_section_kinds.py <KooRemapper 바이너리>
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


def deck(tshell_title=False):
    L = ["*KEYWORD", "*NODE"]
    c = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
    L += [nd(k + 1, x, y, z) for k, (x, y, z) in enumerate(c)]                       # 육면체 1-8
    L += [nd(21, 10, 0, 0), nd(22, 11, 0, 0), nd(23, 10, 1, 0), nd(24, 10, 0, 1)]     # 사면체
    L += [nd(31, 3, 0, 0), nd(32, 4, 0, 0), nd(33, 4, 1, 0), nd(34, 3, 1, 0)]         # 사각 셸
    L += [nd(41, 13, 0, 0), nd(42, 14, 0, 0), nd(43, 14, 1, 0)]                       # 삼각 셸
    L += [nd(51 + k, 6 + x, y, z) for k, (x, y, z) in enumerate(c)]                   # 두께 셸 51-58
    L += [nd(61, 20, 0, 0), nd(62, 21, 0, 0), nd(63, 21, 1, 0), nd(64, 20, 1, 0), nd(65, 22, 0, 0)]   # 사각 + 삼각 한 파트
    L += ["*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % n for n in range(1, 9)),
          "%8d%8d" % (2, 4) + "".join("%8d" % n for n in (21, 22, 23, 24, 24, 24, 24, 24))]
    L += ["*ELEMENT_SHELL", "%8d%8d%8d%8d%8d%8d" % (11, 2, 31, 32, 33, 34), "%8d%8d%8d%8d%8d%8d" % (12, 5, 41, 42, 43, 43),
          "%8d%8d%8d%8d%8d%8d" % (13, 6, 61, 62, 63, 64), "%8d%8d%8d%8d%8d%8d" % (14, 6, 62, 65, 63, 63)]
    L += ["*ELEMENT_TSHELL", "%8d%8d" % (21, 3) + "".join("%8d" % n for n in range(51, 59))]
    for t, pid in (("hexp", 1), ("tetp", 4), ("quadp", 2), ("triap", 5), ("tshp", 3), ("mixp", 6)):
        L += ["*PART", t, "%10d%10d%10d" % (pid, pid, 1)]
    L += ["*SECTION_SOLID", "%10d%10d" % (1, 1), "*SECTION_SOLID", "%10d%10d" % (4, 10)]
    for sid in (2, 5, 6):
        L += ["*SECTION_SHELL", "%10d%10d" % (sid, 2), "     1.000     1.000     1.000     1.000"]
    L += (["*SECTION_TSHELL_TITLE", "thick"] if tshell_title else ["*SECTION_TSHELL"]) + ["%10d%10d%10.3f%10d" % (3, 1, 1.0, 2)]
    L += ["*MAT_ELASTIC", "         1 7.850e-09  210000.0      0.30", "*END", ""]
    return "\n".join(L)


def sections(text):
    """SECID → (키워드, ELFORM)"""
    out = {}
    lines = text.split("\n")
    for i, l in enumerate(lines):
        u = l.strip().upper()
        if not l.startswith("*SECTION_"):
            continue
        j = i + 1
        while j < len(lines) and lines[j].startswith("$"):
            j += 1
        if "_TITLE" in u:
            j += 1
        c = lines[j]
        out[int(c[0:10])] = (u.replace("_TITLE", ""), int(c[10:20]))
    return out


def block(text, kw):
    out, on = [], False
    for l in text.split("\n"):
        if l.startswith("*"):
            on = l.split()[0].upper() == kw
            continue
        if on and l.strip() and not l.startswith("$"):
            out.append(l.rstrip())
    return out


def elnodes(text, kw, eid, lines=1):
    """그 키워드 블록에서 EID 카드의 절점 칸 수(0 이 아닌 · 두 줄 꼴은 다음 줄까지)"""
    rows = block(text, kw)
    for k, r in enumerate(rows):
        f = r.split()
        if f and f[0] == str(eid):
            if len(f) == 2:   # 여러 줄 꼴(EID PID / 절점 열 칸씩 — 20 절점은 두 줄)
                ns = []
                for r2 in rows[k + 1:k + 1 + lines]:
                    ns += [x for x in r2.split() if x != "0"]
                return len(ns)
            return len(set(x for x in f[2:] if x != "0"))
    return None


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="elform_kinds_")
    outs = []
    try:
        for name, src in (("m.k", deck()), ("mt.k", deck(True))):
            with open(os.path.join(d, name), "w", newline="\n") as f:
                f.write(src)
        base = deck()
        nbase = len(block(base, "*NODE"))

        def go(tag, target, pid=None, model="m.k"):
            cfg = "base_model: %s\noutput: %s_o\noperations:\n  - type: elform\n" % (model, tag)
            if pid:
                cfg += "    target_pid: %d\n" % pid
            cfg += "    target_elform: %s\n" % target
            with open(os.path.join(d, tag + ".yaml"), "w", newline="\n") as f:
                f.write(cfg)
            rc, out = run(binary, d, "assemble", tag + ".yaml")
            p = os.path.join(d, tag + "_o.k")
            t = open(p).read() if rc == 0 and os.path.exists(p) else ""
            if t:
                outs.append(tag + "_o.k")
            return rc, out, t

        # E-1
        rc, out, t = go("e1", "3")
        s = sections(t) if t else {}
        check("E-1 ★3 — 섹션 여섯이 모두 3", rc == 0 and all(s.get(k, (0, 0))[1] == 3 for k in (1, 2, 3, 4, 5, 6)), (rc, s, out[-400:]))
        check("E-1 ★끝 글 — 솔리드 2 · 셸 3 · 두께 셸 1 · 절점 그대로",
              "changed to 3 — *SECTION_SOLID 2 part(s), *SECTION_SHELL 3 part(s), *SECTION_TSHELL 1 part(s)" in out and
              len(block(t, "*NODE")) == nbase, out[-400:])
        # E-2
        rc, out, t = go("e2", "16")
        s = sections(t) if t else {}
        check("E-2 ★16 — 사면체 10 절점(+6) · 섹션 4 = 16", rc == 0 and s.get(4, (0, 0))[1] == 16 and len(block(t, "*NODE")) == nbase + 6 and
              elnodes(t, "*ELEMENT_SOLID", 2) == 10, (rc, s, out[-400:]))
        check("E-2 ★셸 셋 16(4 절점 그대로) · 육면체 · 두께 셸 섹션 그대로", s.get(2, (0, 0))[1] == 16 and s.get(5, (0, 0))[1] == 16 and s.get(6, (0, 0))[1] == 16
              and s.get(1, (0, 0))[1] == 1 and s.get(3, (0, 0))[1] == 1 and elnodes(t, "*ELEMENT_SHELL", 11) == 4, s)
        check("E-2 ★경고 — 육면체 파트(사면체 없음) · 두께 셸(Vol_I 목록 밖) · 끝 글 1 · 3 · 0",
              "파트 1 개(PID 1)는 섹션을 그대로 두고 건너뛰었다 — *SECTION_SOLID 파트에 사면체가 없다" in out and
              "파트 1 개(PID 3)는 섹션을 그대로 두고 건너뛰었다 — *SECTION_TSHELL 파트다 — Vol_I *SECTION_TSHELL 목록에 없는 ELFORM(16)이다" in out and
              "*SECTION_SOLID 1 part(s), *SECTION_SHELL 3 part(s), *SECTION_TSHELL 0 part(s)" in out, out[-700:])
        # E-3
        rc, out, t = go("e3", "23")
        s = sections(t) if t else {}
        check("E-3 ★23 — 육면체 20 절점 · 섹션 1 = 23", rc == 0 and s.get(1, (0, 0))[1] == 23 and elnodes(t, "*ELEMENT_SOLID_H20", 1, 2) == 20, (rc, s, out[-400:]))
        check("E-3 ★사각 셸 8 절점 · 사각 + 삼각 파트 둘 다 올림(8 · 6 절점) · 섹션 2 · 6 = 23",
              s.get(2, (0, 0))[1] == 23 and s.get(6, (0, 0))[1] == 23 and elnodes(t, "*ELEMENT_SHELL", 11) == 8 and
              elnodes(t, "*ELEMENT_SHELL", 13) == 8 and elnodes(t, "*ELEMENT_SHELL", 14) == 6, (s, block(t, "*ELEMENT_SHELL")))
        check("E-3 ★삼각만 파트 · 사면체 · 두께 셸 그대로 + 경고 · 절점 +12 +4 +6(사각 + 삼각은 모서리 하나 공유)",
              s.get(5, (0, 0))[1] == 2 and s.get(4, (0, 0))[1] == 10 and s.get(3, (0, 0))[1] == 1 and
              "*SECTION_SHELL 파트에 사각형이 없다" in out and "*SECTION_SOLID 파트에 8 · 20 절점 육면체가 없다" in out and
              len(block(t, "*NODE")) == nbase + 12 + 4 + 6, (len(block(t, "*NODE")) - nbase, out[-700:]))
        # E-4
        rc, out, t = go("e4", "24")
        s = sections(t) if t else {}
        check("E-4 ★24 — 삼각 셸 6 절점 · 사각 + 삼각 파트 둘 다 · 섹션 5 · 6 = 24", rc == 0 and s.get(5, (0, 0))[1] == 24 and s.get(6, (0, 0))[1] == 24 and
              elnodes(t, "*ELEMENT_SHELL", 12) == 6 and elnodes(t, "*ELEMENT_SHELL", 13) == 8, (rc, s, out[-400:]))
        check("E-4 ★솔리드 섹션 그대로(27 절점으로 못 올린다) · 사각만 파트 그대로 + 경고",
              s.get(1, (0, 0))[1] == 1 and s.get(4, (0, 0))[1] == 10 and s.get(2, (0, 0))[1] == 2 and
              "ELFORM(24)은 27 절점 육면체이다 — 이 바이너리는 그 차수로 올리지 못한다" in out and "*SECTION_SHELL 파트에 삼각형이 없다" in out, (s, out[-700:]))
        # E-5
        rc, out, t = go("e5", "fully_integrated")
        s = sections(t) if t else {}
        check("E-5 ★솔리드 별칭 — 솔리드 둘만 2 · 셸 · 두께 셸 그대로 + 경고", rc == 0 and s.get(1, (0, 0))[1] == 2 and s.get(4, (0, 0))[1] == 2 and
              s.get(3, (0, 0))[1] == 1 and "별칭 'fully_integrated' 은 솔리드 별칭이다" in out and
              "*SECTION_SOLID 2 part(s), *SECTION_SHELL 0 part(s), *SECTION_TSHELL 0 part(s)" in out, (rc, s, out[-600:]))
        # E-6
        rc, out, t = go("e6", "fully_integrated_shell")
        s = sections(t) if t else {}
        check("E-6 ★셸 별칭 — 셸 셋만 16 · 사면체 그대로(새 절점 0)", rc == 0 and all(s.get(k, (0, 0))[1] == 16 for k in (2, 5, 6)) and
              s.get(4, (0, 0))[1] == 10 and len(block(t, "*NODE")) == nbase and "TET10: converted" not in out, (rc, s, out[-600:]))
        # E-7
        for tag, model in (("e7", "m.k"), ("e7t", "mt.k")):
            rc, out, t = go(tag, "2", 3, model)
            s = sections(t) if t else {}
            check("E-7 ★두께 셸 2(%s) — *SECTION_TSHELL ELFORM 2 · 끝 글 두께 셸 1" % model, rc == 0 and s.get(3) == ("*SECTION_TSHELL", 2) and
                  "*SECTION_TSHELL 1 part(s)" in out, (rc, s, out[-400:]))
        # E-8
        for tag, target in (("e8", "13"), ("e8a", "hex20")):
            rc, out, t = go(tag, target, 3)
            s = sections(t) if t else {}
            check("E-8 ★두께 셸 %s — 섹션 그대로 · 경고 · 셈 0(rc 0)" % target, rc == 0 and s.get(3) == ("*SECTION_TSHELL", 1) and
                  "파트 1 개(PID 3)는 섹션을 그대로 두고 건너뛰었다" in out and "*SECTION_TSHELL 0 part(s)" in out, (rc, s, out[-400:]))
        # E-9 — 2차 덱을 이 바이너리로 짓고(사면체 17 · 사각 셸 23) 그것을 내린다
        rc0, out0, _ = go("q", "17", 4)
        with open(os.path.join(d, "q2.yaml"), "w", newline="\n") as f:
            f.write("base_model: q_o.k\noutput: q2_o\noperations:\n  - type: elform\n    target_pid: 2\n    target_elform: 23\n")
        rc1, out1 = run(binary, d, "assemble", "q2.yaml")
        ok2 = rc0 == 0 and rc1 == 0 and os.path.exists(os.path.join(d, "q2_o.k"))
        check("E-9 2차 덱 짓기(사면체 17 · 사각 셸 23)", ok2, (rc0, rc1, out0[-300:], out1[-300:]))
        if ok2:
            n2 = len(block(open(os.path.join(d, "q2_o.k")).read(), "*NODE"))
            rc, out, t = go("e9a", "13", 4, "q2_o.k")
            s = sections(t) if t else {}
            check("E-9 ★10 절점 사면체 파트에 13 — 4 절점으로 내림 · 섹션 13", rc == 0 and s.get(4, (0, 0))[1] == 13 and elnodes(t, "*ELEMENT_SOLID", 2) == 4 and
                  "downgrade to 13 (1 elements)" in out, (rc, s, block(t, "*ELEMENT_SOLID"), out[-400:]))
            rc, out, t = go("e9b", "16", 4, "q2_o.k")
            s = sections(t) if t else {}
            check("E-9 ★10 절점 사면체 파트에 16 — 섹션만 16 · 10 절점 그대로 · 절점 그대로", rc == 0 and s.get(4, (0, 0))[1] == 16 and
                  elnodes(t, "*ELEMENT_SOLID", 2) == 10 and len(block(t, "*NODE")) == n2, (rc, s, out[-400:]))
            rc, out, t = go("e9c", "16", 2, "q2_o.k")
            s = sections(t) if t else {}
            check("E-9 ★8 절점 사각 셸 파트에 16 — 4 절점으로 내림 · 섹션 16(예전엔 아무것도 안 했다)", rc == 0 and s.get(2, (0, 0))[1] == 16 and
                  elnodes(t, "*ELEMENT_SHELL", 11) == 4 and "downgrade to 16 (1 elements)" in out, (rc, s, block(t, "*ELEMENT_SHELL"), out[-400:]))
        # E-10
        bad = []
        for o in outs:
            rc, out = run(binary, d, "info", o, "--strict")
            if rc != 0:
                bad.append((o, out[-300:]))
        check("E-10 되읽기 info --strict rc 0(%d 덱)" % len(outs), outs and not bad, bad)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%d OK, %d FAIL" % (len(OKS), len(FAILS)))
    for f in FAILS:
        print("FAIL:", f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
