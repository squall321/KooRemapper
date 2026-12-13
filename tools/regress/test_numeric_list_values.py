#!/usr/bin/env python3
# 수 목록 칸(direction · curve 항목 · wrap center · indent points 항목)이 괄호 목록 꼴 · 원소 수가 아니면 「<키> 를 수 목록으로 읽지 못했다」 rc 1 인지 보는 회귀 시험(사용자 결정 Q5)
"""수 목록 칸 — 괄호 목록 꼴 · 원소 수(2026-12-13 · 사용자 결정 Q5).

왜 이 시험이 있나.

  load · boundary · rbe 의 `direction`(수 셋) · load `curve` 항목 · wrap `center` · indent `points` 항목(수 둘)은 `[a, b(, c)]` 꼴일 때만
  읽고 그 밖의 꼴은 말없이 버렸다 — boundary 의 `direction: z` 는 방향 영벡터로 면을 골랐고(rc 0), 곡선 점 · center(자동 중심으로) ·
  points 항목이 빠졌으며 `[0, 1]` 은 남은 칸을 0 으로 채웠다. 결정 Q5 — 「괄호 목록 꼴이 아닌 수 목록 값이면 「<키> 를 수 목록으로 읽지
  못했다」 로 rc 1 을 낸다(산출 없음).」(util/YamlComment.h yamlRealList · 원소마다는 Q3 의 수 칸 한 규칙)

무엇을 보나.
  L 자리 넷 × 두 리더(assemble · 단독 — 단독 load · boundary · rbe 는 load_boundary.cpp · wrap · indent 는 standalone_ops) × 변형
    (괄호 아님 · 소괄호 · 빈 목록 · 원소가 모자람 · 원소가 넘침 · 빈 칸) → rc 1 · 「<키> 를 수 목록으로 읽지 못했다」 · 산출 없음
  M 원소가 수가 아니면(「[0, 0, 1x]」) Q3 글 「<키> 를 수로 읽지 못했다」(두 리더 모두)
  N 받는 꼴 — 맞는 목록 · 따옴표 원소 · YAML 흐름 목록의 끝 쉼표(「[0, 0, 1,]」)는 rc 0 · 산출
  O YAML null(`null` · `~` · 빈 값 · 값 없는 대시 줄)도 같은 글로 rc 1(2026-12-13 사용자 결정 「… C++ 의 엄격 읽기는 그대로 두어, 사람이 손으로
    쓴 YAML 의 `key:`(값 빠뜨림)는 rc 1 로 알린다」 — 두 리더) · center 를 빼면 자동 중심 rc 0
  시작 판(69b52a1f)에서 L · M 은 빨강(rc 0 산출이거나 다른 글).

usage: test_numeric_list_values.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
HERE = os.path.dirname(os.path.abspath(__file__))
DECK = os.path.normpath(os.path.join(HERE, "..", "..", "examples", "indent", "small", "block.k"))
A = "base_model: m.k\noutput: o\noperations:\n"
S = "model: m.k\noutput: o\n"
LOAD_I = "  - part: 1\n    mode: pressure\n    value: 1.0\n    direction: %s\n    select: direction\n    angle: 45.0\n"
CURVE_I = "  - part: 1\n    mode: pressure\n    value: 1.0\n    direction: [0, 0, 1]\n    select: direction\n    angle: 45.0\n    curve:\n      - [0.0, 0.0]\n      - %s\n"
BND_I = "  - part: 1\n    dof: xyz\n    select: direction\n    direction: %s\n    angle: 45.0\n"
RBE_I = "  - part: 1\n    select: direction\n    direction: %s\n    angle: 45.0\n    type: rbe3\n    mode: face\n"
WRAP = "target_pid: 1\naxis: z\ntension: 1.0\ncenter: %s\n"
IND = ("target_pid: 1\nplane: xy\ndirection: -z\ndepth: 0.5\nr1: 0.3\nr2: 0.7\nshape:\n  type: polygon\n  points:\n"
       "    - [2, 2]\n    - [8, 2]\n    - %s\n")


def ind(text, n):
    return "".join((" " * n + l) if l else l for l in text.splitlines(True))


def sites():
    """(이름, 명령, 키, 원소 수, YAML 틀(%s 자리에 값))"""
    return [
        ("assemble load direction", "assemble", "direction", 3, A + "  - type: load\n    loads:\n" + ind(LOAD_I, 4)),
        ("assemble load curve 항목", "assemble", "curve", 2, A + "  - type: load\n    loads:\n" + ind(CURVE_I, 4)),
        ("assemble boundary direction", "assemble", "direction", 3, A + "  - type: boundary\n    boundaries:\n" + ind(BND_I, 4)),
        ("assemble rbe direction", "assemble", "direction", 3, A + "  - type: rbe\n    constraints:\n" + ind(RBE_I, 4)),
        ("assemble wrap center", "assemble", "center", 2, A + "  - type: wrap\n" + ind(WRAP, 4)),
        ("assemble indent points 항목", "assemble", "points", 2, A + "  - type: indent\n" + ind(IND, 4)),
        ("단독 load direction", "load", "direction", 3, S + "loads:\n" + LOAD_I),
        ("단독 load curve 항목", "load", "curve", 2, S + "loads:\n" + CURVE_I),
        ("단독 boundary direction", "boundary", "direction", 3, S + "boundaries:\n" + BND_I),
        ("단독 rbe direction", "rbe", "direction", 3, S + "rbe:\n" + RBE_I),
        ("단독 wrap center", "wrap", "center", 2, S + WRAP),
        ("단독 indent points 항목", "indent", "points", 2, S + IND),
    ]


def variants(n, key):
    short = "[0]" if n == 3 else "[2]"
    longer = "[0, 0, 1, 0]" if n == 3 else "[2, 9, 1]"
    bare = {"direction": "z", "curve": "0.001 1.0", "center": "5", "points": "8, 6"}[key]
    hole = "[0, , 1]" if n == 3 else "[8, ]"
    paren = {"direction": "(0, 0, 1)", "curve": "(0.001, 1.0)", "center": "(5, 5)", "points": "(8, 6)"}[key]
    return [("괄호 아님", bare), ("소괄호", paren), ("빈 목록", "[]"), ("원소가 모자람", short), ("원소가 넘침", longer), ("빈 칸", hole)]


def good(n, key):
    return {"direction": "[0, 0, 1]", "curve": "[0.001, 1.0]", "center": "[5, 5]", "points": "[8, 6]"}[key]


def run(binary, root, cmd, yaml):
    d = tempfile.mkdtemp(dir=root)
    shutil.copy(DECK, os.path.join(d, "m.k"))
    open(os.path.join(d, "x.yaml"), "w", encoding="utf-8").write(yaml)
    p = subprocess.run([binary, cmd, "x.yaml"], cwd=d, capture_output=True, text=True, timeout=120, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr, os.path.exists(os.path.join(d, "o.k"))


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-300:]))
    if not cond:
        print("  %-90s FAIL" % name)
    return cond


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="numlist_")
    try:
        print("[L 자리 넷 × 두 리더 × 변형]")
        for name, cmd, key, n, tpl in sites():
            for vlabel, v in variants(n, key):
                rc, out, outk = run(binary, root, cmd, tpl % v)
                check("L %s · %s(%s)" % (name, vlabel, v), rc == 1 and ("%s 를 수 목록으로 읽지 못했다" % key) in out and not outk, (rc, out[-250:]))
        print("  L %d 칸" % (len(sites()) * 6))
        print("[M 수가 아닌 원소는 Q3 글]")
        for name, cmd, key, n, tpl in sites():
            v = "[0, 0, 1x]" if n == 3 else "[8, 6x]"
            rc, out, outk = run(binary, root, cmd, tpl % v)
            check("M %s · %s" % (name, v), rc == 1 and ("%s 를 수로 읽지 못했다" % key) in out and not outk, (rc, out[-250:]))
        print("[N 받는 꼴]")
        for name, cmd, key, n, tpl in sites():
            g = good(n, key)
            quoted = g.replace("1.0", "'1.0'").replace("[5, 5]", "['5', \"5\"]").replace("[8, 6]", "['8', 6]").replace("[0, 0, 1]", "[0, '0', 1]")
            trailing = g[:-1] + ",]"
            for label, v in (("맞는 목록", g), ("따옴표 원소", quoted), ("끝 쉼표", trailing)):
                rc, out, outk = run(binary, root, cmd, tpl % v)
                check("N %s · %s(%s) — rc 0 · 산출" % (name, label, v), rc == 0 and outk and "수 목록으로" not in out, (rc, out[-250:]))
        print("[O YAML null 도 rc 1(사용자 결정 12-13)]")
        for name, cmd, key, n, tpl in sites():
            for v in ("null", "~", ""):
                rc, out, outk = run(binary, root, cmd, tpl % v)
                check("O %s: %r — rc 1 · 수 목록으로" % (name, v), rc == 1 and ("%s 를 수 목록으로 읽지 못했다" % key) in out and not outk,
                      (rc, out[-250:]))
        for name, cmd, idx in (("assemble load curve", "assemble", 1), ("단독 load curve", "load", 7)):
            tpl = sites()[idx][4]
            y = tpl.replace("      - %s\n", "      -   # 나중에 채움\n      - [0.001, 1.0]\n") if cmd == "load" else \
                tpl.replace("          - %s\n", "          -   # 나중에 채움\n          - [0.001, 1.0]\n")
            rc, out, outk = run(binary, root, cmd, y)
            check("O %s — 값 없는 대시 줄도 rc 1 · 수 목록으로" % name, rc == 1 and "curve 를 수 목록으로 읽지 못했다" in out and not outk,
                  (rc, out[-250:]))
        for name, cmd, idx in (("assemble wrap", "assemble", 4), ("단독 wrap", "wrap", 10)):
            y = sites()[idx][4].replace("    center: %s\n", "").replace("center: %s\n", "")
            rc, out, outk = run(binary, root, cmd, y)
            check("O %s — center 를 빼면 자동 중심 · rc 0 · 산출" % name, rc == 0 and outk, (rc, out[-250:]))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f[:300])
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
