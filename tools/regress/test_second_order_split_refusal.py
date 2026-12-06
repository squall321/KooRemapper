#!/usr/bin/env python3
# refine · split · offset 이 2차 셸 · 맨 2차 솔리드를 쪼개거나 원천으로 쓰지 않고 rc 1 인지 보는 회귀 시험(사용자 결정 G4 · δ7a N7)
"""2차 요소 쪼개기 거절(사용자 결정 2026-12-05 G4 (가) — 솔리드 2차의 「거절 유지」 와 같은 규칙).

왜 이 시험이 있나.

  refine 이 8 절점 사각 · 6 절점 삼각 셸(카드의 N5-N8 에 절점)을 코너로만 쪼개 4 절점 자식을 ELFORM 23 · 24 섹션 아래 두고 옛 중간절점을 고아로
  남겼다(rc 0 · `_THICKNESS` 의 THIC5-8 도 버렸다). offset 도 2차 셸 원천을 코너만 읽어 중간절점과 이어지지 않은 층을 지었다(rc 0). 맨 2차 솔리드
  카드(ELFORM 23 의 20 절점)는 refine · split 이 왕복 검증에 우연히 걸려 rc 1 이었다. 결정 — refine 은 대상에 2차 셸이 있으면 솔리드 2차와 같은 글
  꼴로 rc 1(산출 없음 · 「target_pid(s) 로 그 파트를 빼거나 먼저 1차로 내리라」), offset 은 원천이 2차 셸이면 element_type 이 무엇이든 rc 1.

무엇을 보나.
  Q-1 ★refine — 8 절점 사각 셸 · 6 절점 삼각(Vol_I 꼴 · 옛 꼴) — rc 1 · 글 「2차 요소가 있다(… 셸 …」 · 「먼저 1차로 내린다」 · 산출 없음
  Q-2 refine 이 같은 덱의 1차 파트만 고르면 rc 0
  Q-3 ★offset — 원천이 8 절점 사각 셸 · 옛 꼴 삼각 · element_type solid · shell · tshell — rc 1 · 「2차 셸이 있다」
  Q-4 ★refine · split — 맨 2차 솔리드 카드(ELFORM 23 의 20 절점 두 줄 카드) — rc 1 · 「맨 2차 솔리드 카드」(예전엔 왕복 검증)
  Q-5 ★split — 맨 10 절점 사면체 파트는 거절하지 않는다(split 은 육면체 · 오면체만 쪼갠다) — rc 0 · 「no target HEX8/PENTA6」 · 덱 그대로.
      refine 은 사면체도 쪼개므로 같은 파트에 rc 1 그대로(2026-12-06 — 9b567541 이 split 에도 사면체를 세어 rc 1 이었다 · 같은 assemble 의
      tet10 → split 은 rc 0 이라 165 칸 표의 한 칸이 갈렸다)
  시작 판(3c451cd4)에서 빨강 — Q-1 · Q-3 · Q-4. 9b567541 판에서 빨강 — Q-5.

usage: test_second_order_split_refusal.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
MAT = ["*MAT_ELASTIC", "%10d%10.2e%10.1f%10.2f" % (1, 7.8e-9, 210000.0, 0.3)]
OFFMAT = "    material_card: |\n      *MAT_ELASTIC\n           @MID@  7.85E-09    210000       0.3\n"


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-500:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


def shell_deck(kind):
    nodes = {1: (0, 0, 0), 2: (1, 0, 0), 3: (1, 1, 0), 4: (0, 1, 0), 5: (0.5, 0, 0), 6: (1, 0.5, 0), 7: (0.5, 1, 0), 8: (0, 0.5, 0), 9: (0.5, 0.5, 0),
             21: (5, 0, 0), 22: (6, 0, 0), 23: (6, 1, 0), 24: (5, 1, 0)}
    if kind == "q8":
        c = (1, 2, 3, 4, 5, 6, 7, 8)
    elif kind == "t6":
        c = (1, 2, 3, 3, 5, 6, 9, 9)
    else:   # 옛 꼴
        c = (1, 2, 3, 5, 6, 9, 0, 0)
    L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (i, *p) for i, p in sorted(nodes.items())]
    L += ["*ELEMENT_SHELL", "%8d%8d" % (1, 1) + "".join("%8d" % v for v in c), "%8d%8d%8d%8d%8d%8d" % (2, 2, 21, 22, 23, 24)]
    L += ["*PART", "q", "%10d%10d%10d" % (1, 1, 1), "*PART", "l", "%10d%10d%10d" % (2, 2, 1),
          "*SECTION_SHELL", "%10d%10d" % (1, 23 if kind == "q8" else 24), "%10.3f%10.3f%10.3f%10.3f" % (1, 1, 1, 1),
          "*SECTION_SHELL", "%10d%10d" % (2, 2), "%10.3f%10.3f%10.3f%10.3f" % (1, 1, 1, 1)] + MAT + ["*END", ""]
    return "\n".join(L)


def hex20_deck():
    pts = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
    mids = []
    E = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)]
    for a, b in E:
        mids.append(tuple((pts[a][k] + pts[b][k]) / 2 for k in range(3)))
    allp = pts + mids
    L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (k + 1, *p) for k, p in enumerate(allp)]
    L += ["*ELEMENT_SOLID", "%8d%8d" % (1, 1), "".join("%8d" % v for v in range(1, 11)), "".join("%8d" % v for v in range(11, 21))]
    L += ["*PART", "h20", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SOLID", "%10d%10d" % (1, 23)] + MAT + ["*END", ""]
    return "\n".join(L)


def tet10_deck():
    pts = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)]
    E = [(0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3)]
    allp = pts + [tuple((pts[a][k] + pts[b][k]) / 2 for k in range(3)) for a, b in E]
    L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (k + 1, *p) for k, p in enumerate(allp)]
    L += ["*ELEMENT_SOLID", "%8d%8d" % (1, 1), "".join("%8d" % v for v in range(1, 11))]
    L += ["*PART", "t10", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SOLID", "%10d%10d" % (1, 16)] + MAT + ["*END", ""]
    return "\n".join(L)


def one(binary, root, name, deck, ops):
    d = os.path.join(root, name)
    os.makedirs(d)
    write(os.path.join(d, "m.k"), deck)
    write(os.path.join(d, "c.yaml"), "base_model: m.k\noutput: o\noperations:\n" + ops)
    rc, out = run(binary, d, "assemble", "c.yaml")
    return rc, out, os.path.exists(os.path.join(d, "o.k"))


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="so_split_")
    try:
        for kind, word in (("q8", "8 절점 사각 셸"), ("t6", "6 절점 삼각 셸"), ("old", "6 절점 삼각 셸")):
            rc, out, wrote = one(binary, root, "r_" + kind, shell_deck(kind), "  - type: refine\n    target_pid: 1\n    ratio: 2\n")
            check("Q-1 ★refine — %s(%s) — rc 1 · 「2차 요소가 있다」 · 「먼저 1차로 내린다」 · 산출 없음" % (word, kind),
                  rc == 1 and "2차 요소가 있다(" + word in out and "먼저 1차로 내린다" in out and not wrote, (rc, out[-400:]))
        rc, out, wrote = one(binary, root, "r_other", shell_deck("q8"), "  - type: refine\n    target_pid: 2\n    ratio: 2\n")
        check("Q-2 refine 이 1차 파트(PID 2)만 — rc 0", rc == 0 and wrote, (rc, out[-300:]))
        for kind in ("q8", "old"):
            for et in ("solid", "shell", "tshell"):
                ops = ("  - type: offset\n    source_pid: 1\n    element_type: %s\n    thickness: 0.2\n    num_layers: 1\n    connection_mode: none\n" % et) + OFFMAT
                rc, out, wrote = one(binary, root, "o_%s_%s" % (kind, et), shell_deck(kind), ops)
                check("Q-3 ★offset — 원천 2차 셸(%s) · element_type %s — rc 1 · 「2차 셸이 있다」" % (kind, et), rc == 1 and "2차 셸이 있다" in out and not wrote, (rc, out[-400:]))
        for op in ("refine", "split"):
            ops = "  - type: refine\n    target_pid: 1\n    ratio: 2\n" if op == "refine" else "  - type: split\n    target_pid: 1\n    divisions: 2\n    direction: z\n"
            rc, out, wrote = one(binary, root, "h_" + op, hex20_deck(), ops)
            check("Q-4 ★%s — 맨 2차 솔리드 카드(ELFORM 23 · 20 절점) — rc 1 · 「맨 2차 솔리드 카드」" % op, rc == 1 and "맨 2차 솔리드 카드" in out and not wrote, (rc, out[-400:]))
        rc, out, wrote = one(binary, root, "t_split", tet10_deck(), "  - type: split\n    target_pid: 1\n    divisions: 2\n    direction: z\n")
        same = wrote and [l for l in open(os.path.join(root, "t_split", "o.k")).read().split("\n") if l.startswith(" ") and len(l.split()) == 10] == \
            [l for l in tet10_deck().split("\n") if l.startswith(" ") and len(l.split()) == 10]
        check("Q-5 ★split — 맨 10 절점 사면체 파트 — rc 0 · 「no target HEX8/PENTA6」 · 카드 그대로", rc == 0 and "no target HEX8/PENTA6" in out and same, (rc, out[-400:]))
        rc, out, wrote = one(binary, root, "t_refine", tet10_deck(), "  - type: refine\n    target_pid: 1\n    ratio: 2\n")
        check("Q-5 refine — 같은 파트는 rc 1 그대로 · 「맨 2차 솔리드 카드」", rc == 1 and "맨 2차 솔리드 카드" in out and not wrote, (rc, out[-400:]))
    finally:
        shutil.rmtree(root, ignore_errors=True)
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
