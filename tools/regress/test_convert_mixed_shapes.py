#!/usr/bin/env python3
# 꼴이 섞인 파트의 차수 올림 — 솔리드는 rc 1 · 셸 convert 는 사각 · 삼각을 둘 다 올리는지 보는 회귀 시험(사용자 결정 F4-1 (가) · δ8a M9)
"""꼴이 섞인 파트의 차수 올림(δ8a M9 · 2026-12-09 · 사용자 결정 F4-1 (가)).

왜 이 시험이 있나.

  한 파트(한 섹션)에 육면체 · 사면체 · 오면체(솔리드)나 사각 · 삼각(셸)이 섞였을 때 convert(hex20 · tet10 · quad8 · tria6)와 elform 의 올림이 한
  꼴만 2차로 올리고 섹션 ELFORM 을 그 꼴의 2차 수로 바꿨다 — 나머지 꼴은 1차 카드로 2차 ELFORM 아래 남았다(rc 0). 한 *SECTION_SOLID 는 2차
  육면체(23)와 2차 사면체(16 · 17)를 함께 담을 수 없다. 결정 — 솔리드는 그 꼴이 아닌 요소가 남는 파트이면 rc 1(「파트에 꼴이 섞였다(사면체 N 개 ·
  첫 EID …) — 그 꼴만 올리면 나머지가 2차 ELFORM 아래 남는다 — target_pid(s) 로 빼거나 꼴마다 파트를 나눠 돌리라」 · 쓰지 않는다), 셸 convert
  (quad8 · tria6)는 elform 23 · 24 와 같이 그 파트의 사각 · 삼각을 둘 다 올린다.

덱 — PID 1 육면체 + 사면체(SECID 1 · 1) · PID 2 육면체만(SECID 2 · 1) · PID 3 육면체 + 오면체(SECID 3 · 1) · PID 4 사면체만(SECID 4 · 10) ·
PID 11 사각 + 삼각 셸(SECID 11 · 2) · PID 12 사각만(SECID 12 · 2) · PID 13 삼각만(SECID 13 · 2).

무엇을 보나.
  X-1 ★hex20 PID 1 — rc 1 · 글 「파트에 꼴이 섞였다(PID 1 — 사면체 1 개 · 첫 EID 2)」 · 산출 없음
  X-2 ★hex20 PID 3 — rc 1 · 「오면체 1 개」
  X-3 ★tet10 PID 1 — rc 1 · 「육면체 1 개 · 첫 EID 1」
  X-4 ★elform 23 PID 1 · elform 17 PID 1 · elform 16 PID 1 — 셋 다 rc 1(elform 글)
  X-5 ★hex20 모든 파트 — rc 1(PID 1, 3 — 사면체 1 · 오면체 1)
  X-6 hex20 PID 2 · tet10 PID 4 — 섞이지 않은 파트는 rc 0 그대로(육면체 20 절점 · 사면체 10 절점)
  X-7 ★elform 23 섹션만(이미 20 절점인 *ELEMENT_SOLID_H20 육면체 + 1차 사면체 한 파트) — rc 1(섹션이 23 이 되면 사면체가 그 아래 남는다)
  Y-1 ★quad8 PID 11 — rc 0 · 사각 8 절점 · 삼각 6 절점(Vol_I 꼴 N1 N2 N3 N3 m12 m23 m31 m31) · 섹션 23 · 글 「삼각형 1 개도 6 절점으로」
  Y-2 ★tria6 PID 11 — rc 0 · 둘 다 올림 · 섹션 24
  Y-3 ★quad8 PID 11 산출의 *NODE · *ELEMENT_SHELL = elform 23 PID 11 산출 · tria6 = elform 24
  Y-4 quad8 PID 13(삼각만) — 「no QUAD4 elements found」 · 덱 그대로 / tria6 PID 12(사각만) — 「no TRIA3」
  Y-5 ★quad8 모든 파트 — PID 11 · 12 를 올리고 PID 13(삼각만)은 그대로
  Y-6 ★사각이 이미 8 절점인 섞인 파트 — quad8 이 삼각만 6 절점으로(「1 already second-order」 · 섹션 23 · 맞닿은 모서리는 사각의 중간절점 32 · 2026-12-24)
  Y-7 ★같은 실행의 elform 2 가 6 절점 삼각을 내린 섞인 파트에 quad8 — rc 1(F2-2 글 · 그 삼각 EID) — 두 걸음은 rc 0 으로 둘 다 올린다
  Y-8 되읽기 info --strict rc 0(Y 산출)
  시작 판(3c451cd4)에서 빨강 — ★.

usage: test_convert_mixed_shapes.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-700:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def nd(i, x, y, z):
    return "%8d%16.6f%16.6f%16.6f" % (i, x, y, z)


CUBE = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
TAIL = ["*MAT_ELASTIC", "         1 7.850e-09  210000.0      0.30", "*END", ""]


def solid_deck():
    L = ["*KEYWORD", "*NODE"]
    L += [nd(k + 1, x, y, z) for k, (x, y, z) in enumerate(CUBE)]                         # PID 1 육면체 1-8
    L += [nd(9, 2, 0, 0), nd(10, 2, 1, 0), nd(11, 2, 0, 1)]                                # PID 1 사면체(2 · 3 · 6 쪽에 붙음)
    L += [nd(21 + k, 4 + x, y, z) for k, (x, y, z) in enumerate(CUBE)]                    # PID 2 육면체 21-28
    L += [nd(31 + k, 8 + x, y, z) for k, (x, y, z) in enumerate(CUBE)]                    # PID 3 육면체 31-38
    L += [nd(41, 10, 0, 0), nd(42, 10, 1, 0), nd(43, 10, 0, 1), nd(44, 10, 1, 1)]          # PID 3 오면체(32 33 41 · 36 37 44 …)
    L += [nd(51, 14, 0, 0), nd(52, 15, 0, 0), nd(53, 14, 1, 0), nd(54, 14, 0, 1)]          # PID 4 사면체
    L += ["*ELEMENT_SOLID",
          "%8d%8d" % (1, 1) + "".join("%8d" % n for n in range(1, 9)),
          "%8d%8d" % (2, 1) + "".join("%8d" % n for n in (2, 9, 3, 6, 6, 6, 6, 6)),
          "%8d%8d" % (3, 2) + "".join("%8d" % n for n in range(21, 29)),
          "%8d%8d" % (4, 3) + "".join("%8d" % n for n in range(31, 39)),
          "%8d%8d" % (5, 3) + "".join("%8d" % n for n in (32, 41, 42, 42, 36, 43, 44, 44)),
          "%8d%8d" % (6, 4) + "".join("%8d" % n for n in (51, 52, 53, 54, 54, 54, 54, 54))]
    for t, pid in (("hextet", 1), ("hex", 2), ("hexpenta", 3), ("tet", 4)):
        L += ["*PART", t, "%10d%10d%10d" % (pid, pid, 1)]
    L += ["*SECTION_SOLID", "%10d%10d" % (1, 1), "*SECTION_SOLID", "%10d%10d" % (2, 1),
          "*SECTION_SOLID", "%10d%10d" % (3, 1), "*SECTION_SOLID", "%10d%10d" % (4, 10)]
    return "\n".join(L + TAIL)


def h20_deck():
    """이미 20 절점인 육면체(*ELEMENT_SOLID_H20) + 1차 사면체가 한 파트(섹션 1)."""
    L = ["*KEYWORD", "*NODE"] + [nd(k + 1, x, y, z) for k, (x, y, z) in enumerate(CUBE)]
    mids = [(0.5, 0, 0), (1, 0.5, 0), (0.5, 1, 0), (0, 0.5, 0), (0.5, 0, 1), (1, 0.5, 1), (0.5, 1, 1), (0, 0.5, 1),
            (0, 0, 0.5), (1, 0, 0.5), (1, 1, 0.5), (0, 1, 0.5)]
    L += [nd(9 + k, *p) for k, p in enumerate(mids)]                                     # 9-20
    L += [nd(21, 2, 0, 0), nd(22, 2, 1, 0), nd(23, 2, 0, 1)]
    L += ["*ELEMENT_SOLID_H20", "%8d%8d" % (1, 1), "".join("%8d" % n for n in range(1, 11)), "".join("%8d" % n for n in range(11, 21)),
          "*ELEMENT_SOLID", "%8d%8d" % (2, 1) + "".join("%8d" % n for n in (2, 21, 3, 6, 6, 6, 6, 6))]
    L += ["*PART", "mix", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SOLID", "%10d%10d" % (1, 1)]
    return "\n".join(L + TAIL)


def shell_deck(quad8_already=False, tria6_first=False):
    L = ["*KEYWORD", "*NODE"]
    L += [nd(1, 0, 0, 0), nd(2, 1, 0, 0), nd(3, 1, 1, 0), nd(4, 0, 1, 0), nd(5, 2, 0, 0)]  # PID 11 사각 1-4 · 삼각 2 5 3
    L += [nd(11, 4, 0, 0), nd(12, 5, 0, 0), nd(13, 5, 1, 0), nd(14, 4, 1, 0)]          # PID 12 사각
    L += [nd(21, 7, 0, 0), nd(22, 8, 0, 0), nd(23, 7, 1, 0)]                           # PID 13 삼각
    if quad8_already:
        L += [nd(31, 0.5, 0, 0), nd(32, 1, 0.5, 0), nd(33, 0.5, 1, 0), nd(34, 0, 0.5, 0)]
    if tria6_first:
        L += [nd(41, 1.5, 0, 0), nd(42, 1.5, 0.5, 0), nd(43, 1, 0.5, 0)]
    q = "%8d%8d%8d%8d%8d%8d" % (1, 11, 1, 2, 3, 4) + ("".join("%8d" % n for n in (31, 32, 33, 34)) if quad8_already else "")
    t = "%8d%8d%8d%8d%8d%8d" % (2, 11, 2, 5, 3, 3) + ("".join("%8d" % n for n in (41, 42, 43, 43)) if tria6_first else "")
    L += ["*ELEMENT_SHELL", q, t, "%8d%8d%8d%8d%8d%8d" % (3, 12, 11, 12, 13, 14), "%8d%8d%8d%8d%8d%8d" % (4, 13, 21, 22, 23, 23)]
    for name, pid in (("mixed", 11), ("quads", 12), ("trias", 13)):
        L += ["*PART", name, "%10d%10d%10d" % (pid, pid, 1)]
    ef11 = 23 if quad8_already else (24 if tria6_first else 2)
    for sid, ef in ((11, ef11), (12, 2), (13, 2)):
        L += ["*SECTION_SHELL", "%10d%10d" % (sid, ef), "     1.000     1.000     1.000     1.000"]
    return "\n".join(L + TAIL)


def block(text, kw):
    out, on = [], False
    for l in text.split("\n"):
        if l.startswith("*"):
            on = l.split()[0].upper() == kw
            continue
        if on and l.strip() and not l.startswith("$"):
            out.append(l.rstrip())
    return out


def shell_card(text, eid):
    for l in block(text, "*ELEMENT_SHELL"):
        f = [l[i:i + 8].strip() for i in range(0, len(l), 8)]
        if f and f[0] == str(eid):
            return [int(x) for x in f[2:] if x]
    return None


def sec_elform(text, sid):
    lines = text.split("\n")
    for i, l in enumerate(lines):
        if l.startswith("*SECTION_"):
            j = i + 1
            while j < len(lines) and (not lines[j].strip() or lines[j].startswith("$")):
                j += 1
            if j < len(lines) and lines[j][:10].strip() == str(sid):
                return lines[j][10:20].strip()
    return None


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="mixshape_")
    outs = []
    try:
        decks = {"s.k": solid_deck(), "h.k": h20_deck(), "y.k": shell_deck(), "ya.k": shell_deck(quad8_already=True),
                 "yt.k": shell_deck(tria6_first=True)}
        for n, t in decks.items():
            with open(os.path.join(d, n), "w", newline="\n") as f:
                f.write(t)

        def go(name, base, ops):
            with open(os.path.join(d, name + ".yaml"), "w", newline="\n") as f:
                f.write("base_model: %s\noutput: %s_o\noperations:\n%s" % (base, name, ops))
            p = os.path.join(d, name + "_o.k")
            if os.path.exists(p):
                os.remove(p)
            rc, out = run(binary, d, "assemble", name + ".yaml")
            t = open(p).read() if os.path.exists(p) else ""
            return rc, out, t

        def cv(kind, pid=None):
            return "  - type: %s\n" % kind + ("    target_pid: %d\n" % pid if pid else "")

        def ef(v, pid=None):
            return "  - type: elform\n    target_elform: %s\n" % v + ("    target_pid: %d\n" % pid if pid else "")

        TAILMSG = "만 올리면 나머지가 2차 ELFORM 아래 남는다 — target_pid(s) 로 빼거나 꼴마다 파트를 나눠 돌리십시오(사용자 결정 F4-1) — 출력 파일을 쓰지 않았습니다"
        rc, out, t = go("x1", "s.k", cv("hex20", 1))
        check("X-1 ★hex20 PID 1(육면체 + 사면체) — rc 1 · 꼴이 섞였다 · 산출 없음",
              rc == 1 and "hex20: 파트에 꼴이 섞였다(PID 1 — 사면체 1 개 · 첫 EID 2) — 그 꼴(육면체)" + TAILMSG in out and not t, (rc, out[-500:]))
        rc, out, t = go("x2", "s.k", cv("hex20", 3))
        check("X-2 ★hex20 PID 3(육면체 + 오면체) — rc 1 · 오면체 1 개",
              rc == 1 and "hex20: 파트에 꼴이 섞였다(PID 3 — 오면체 1 개 · 첫 EID 5)" in out and not t, (rc, out[-500:]))
        rc, out, t = go("x3", "s.k", cv("tet10", 1))
        check("X-3 ★tet10 PID 1 — rc 1 · 육면체 1 개 · 첫 EID 1",
              rc == 1 and "tet10: 파트에 꼴이 섞였다(PID 1 — 육면체 1 개 · 첫 EID 1) — 그 꼴(사면체)" + TAILMSG in out and not t, (rc, out[-500:]))
        r4 = [go("x4_%s" % v, "s.k", ef(v, 1)) for v in ("23", "17", "16")]
        check("X-4 ★elform 23 · 17 · 16 PID 1 — 셋 다 rc 1(elform 글)",
              all(r[0] == 1 and "elform: 파트에 꼴이 섞였다(PID 1 — " in r[1] and not r[2] for r in r4), [(r[0], r[1][-300:]) for r in r4])
        rc, out, t = go("x5", "s.k", cv("hex20"))
        check("X-5 ★hex20 모든 파트 — rc 1(PID 1, 3 — 사면체 1 · 오면체 1)",
              rc == 1 and "hex20: 파트에 꼴이 섞였다(PID 1, 3 — 사면체 1 개 · 오면체 1 개 · 첫 EID 2)" in out and not t, (rc, out[-500:]))
        rc, out, t = go("x6a", "s.k", cv("hex20", 2))
        rc2, out2, t2 = go("x6b", "s.k", cv("tet10", 4))
        check("X-6 섞이지 않은 파트(hex20 PID 2 · tet10 PID 4) — rc 0 그대로",
              rc == 0 and "HEX20: converted 1 elements, added 12" in out and sec_elform(t, 2) == "23" and
              rc2 == 0 and "TET10: converted 1 elements, added 6" in out2 and sec_elform(t2, 4) == "17", (rc, out[-300:], rc2, out2[-300:]))
        rc, out, t = go("x7", "h.k", ef("23"))
        check("X-7 ★elform 23 섹션만(20 절점 _H20 육면체 + 1차 사면체) — rc 1",
              rc == 1 and "elform: 파트에 꼴이 섞였다(PID 1 — 사면체 1 개 · 첫 EID 2)" in out and not t, (rc, out[-500:]))

        rc, out, t = go("y1", "y.k", cv("quad8", 11))
        outs.append("y1_o.k") if t else None
        check("Y-1 ★quad8 PID 11 — 사각 8 절점 · 삼각 6 절점(Vol_I 꼴) · 섹션 23 · 글",
              rc == 0 and len(shell_card(t, 1) or []) == 8 and (shell_card(t, 2) or [0] * 8)[2] == (shell_card(t, 2) or [0] * 8)[3] == 3 and
              len(set((shell_card(t, 2) or [])[4:])) == 3 and sec_elform(t, 11) == "23" and
              "QUAD8: 사각 · 삼각이 섞인 파트(PID 11)의 삼각형 1 개도 6 절점으로 올렸다" in out, (rc, shell_card(t, 1), shell_card(t, 2), sec_elform(t, 11), out[-500:]))
        rc, out, t2 = go("y2", "y.k", cv("tria6", 11))
        outs.append("y2_o.k") if t2 else None
        check("Y-2 ★tria6 PID 11 — 둘 다 올림 · 섹션 24",
              rc == 0 and len(shell_card(t2, 1) or []) == 8 and len(set((shell_card(t2, 2) or [])[4:])) == 3 and sec_elform(t2, 11) == "24" and
              "TRIA6: 사각 · 삼각이 섞인 파트(PID 11)의 사각형 1 개도 8 절점으로 올렸다" in out, (rc, shell_card(t2, 1), shell_card(t2, 2), out[-500:]))
        _, _, e23 = go("y3a", "y.k", ef("23", 11))
        _, _, e24 = go("y3b", "y.k", ef("24", 11))
        same = all(block(t, k) == block(e23, k) for k in ("*NODE", "*ELEMENT_SHELL")) and all(block(t2, k) == block(e24, k) for k in ("*NODE", "*ELEMENT_SHELL"))
        check("Y-3 ★quad8 = elform 23 · tria6 = elform 24(PID 11 의 *NODE · *ELEMENT_SHELL)", bool(t and t2 and e23 and e24) and same and
              sec_elform(e23, 11) == "23" and sec_elform(e24, 11) == "24", (block(t, "*ELEMENT_SHELL"), block(e23, "*ELEMENT_SHELL")))
        src = decks["y.k"]
        rc, out, t = go("y4a", "y.k", cv("quad8", 13))
        rc2, out2, t3 = go("y4b", "y.k", cv("tria6", 12))
        check("Y-4 quad8 PID 13(삼각만) · tria6 PID 12(사각만) — 덱 그대로",
              rc == 0 and "QUAD8: no QUAD4 elements found in part 13" in out and block(t, "*ELEMENT_SHELL") == block(src, "*ELEMENT_SHELL") and
              rc2 == 0 and "TRIA6: no TRIA3 elements found in part 12" in out2 and block(t3, "*ELEMENT_SHELL") == block(src, "*ELEMENT_SHELL"), (out[-300:], out2[-300:]))
        rc, out, t = go("y5", "y.k", cv("quad8"))
        outs.append("y5_o.k") if t else None
        check("Y-5 ★quad8 모든 파트 — PID 11 · 12 올림 · PID 13(삼각만) 그대로",
              rc == 0 and len(shell_card(t, 1) or []) == 8 and len(set((shell_card(t, 2) or [])[4:])) == 3 and len(shell_card(t, 3) or []) == 8 and
              shell_card(t, 4) == [21, 22, 23, 23] and sec_elform(t, 13) == "2" and "QUAD8: converted 2 elements" in out, (shell_card(t, 4), out[-400:]))
        rc, out, t = go("y6", "ya.k", cv("quad8", 11))
        outs.append("y6_o.k") if t else None
        check("Y-6 ★사각이 이미 8 절점 — 삼각만 6 절점으로 · 1 already · 섹션 23",
              rc == 0 and shell_card(t, 1) == [1, 2, 3, 4, 31, 32, 33, 34] and (shell_card(t, 2) or [])[6:] == [32, 32] and len(set(shell_card(t, 2)[4:])) == 3 and sec_elform(t, 11) == "23" and
              "QUAD8: converted 0 elements, added 2 mid-edge nodes, ELFORM -> 23 (1 already second-order — unchanged)" in out, (shell_card(t, 1), shell_card(t, 2), out[-400:]))
        rc, out, t = go("y7", "yt.k", ef("2", 11) + cv("quad8", 11))
        rc2, out2, _ = go("y7a", "yt.k", ef("2", 11))
        with open(os.path.join(d, "y7b.yaml"), "w", newline="\n") as f:
            f.write("base_model: y7a_o.k\noutput: y7b_o\noperations:\n" + cv("quad8", 11))
        rc3, out3 = run(binary, d, "assemble", "y7b.yaml")
        t7b = open(os.path.join(d, "y7b_o.k")).read() if rc3 == 0 else ""
        check("Y-7 ★elform 2 → quad8(섞인 파트 · 앞 op 이 6 절점 삼각을 내림) — 한 번에 rc 1 F2-2 · 두 걸음 rc 0 둘 다 올림",
              rc == 1 and "quad8: 같은 실행의 앞 op(" in out and "차수를 바꾼 요소(EID 2 · PID 11)" in out and not t and
              rc2 == 0 and rc3 == 0 and len(shell_card(t7b, 1) or []) == 8 and len(set((shell_card(t7b, 2) or [])[4:])) == 3, (rc, out[-400:], rc3, out3[-300:]))
        if t7b:
            outs.append("y7b_o.k")
        bad = []
        for o in outs:
            r, oo = run(binary, d, "info", o, "--strict")
            if r != 0:
                bad.append((o, oo[-300:]))
        check("Y-8 되읽기 info --strict rc 0(%d 산출)" % len(outs), len(outs) == 5 and not bad, (outs, bad))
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
