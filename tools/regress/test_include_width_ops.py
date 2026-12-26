#!/usr/bin/env python3
# 칸 폭이 주 덱과 다른(또는 물려받는) 인클루드를 훑는 op 의 산출과 경고가 한 폭으로 적은 덱과 같은지 보는 회귀 시험
"""**인클루드의 칸 폭 — 줄을 훑는 op** (2026-12-26).

왜 이 시험이 있나 — 제 `*KEYWORD LONG=Y` · `I10=Y` 를 단 인클루드를 주 덱의 폭으로 훑는 op 이 있었다(모두 rc 0).
  이완 곡선 — 인클루드의 카드가 쓰는 곡선을 못 보고 `explicit` · `implicit` · `modal` 이 지워, 없는 곡선을 가리키는 덱이 나갔다.
  셸 두께 — 인클루드의 `*ELEMENT_SHELL_THICKNESS` 를 못 읽어 `stackdiagram` 이 섹션의 두께로 그렸다.
  `squeeze` 의 곡선 번호와 `rebind_entities_after_remesh` 의 겹친 번호는 맞았다 — 같은 읽기로 바꾸었으므로 함께 지킨다.

무엇을 보나 — 주 덱의 폭(8 · 10 · 20)마다 인클루드를 여러 폭으로 적은 산출 · 종료 코드 · 경고가, 주 덱의 폭으로 적은 것과 같다. 값의 기준은 한 폭의 덱을 손으로 센 것이다.

usage: test_include_width_ops.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]
# (주 덱의 폭, 인클루드의 폭) — None 은 제 *KEYWORD 가 없어 주 덱의 폭을 물려받는다
PAIRS = [(m, i) for m in (8, 10, 20) for i in (8, 10, 20, None)]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:900]))


class W:
    """칸 폭 하나로 카드를 적는다"""

    def __init__(self, main, own):
        self.i = own or main                                   # 절점 · 요소 번호의 칸
        self.c = 20 if self.i == 20 else 10                    # 그 밖의 카드의 칸
        self.head = "" if own is None else {8: "*KEYWORD\n", 10: "*KEYWORD I10=Y\n", 20: "*KEYWORD LONG=Y\n"}[own]

    def card(self, *v):
        return "".join(str(x).rjust(self.c) for x in v) + "\n"

    def node(self, n, p):
        return str(n).rjust(self.i) + "".join(("%.4f" % x).rjust(20 if self.i == 20 else 16) for x in p) + "\n"

    def elem(self, eid, pid, nodes):
        if self.i == 20:
            return self.card(eid, pid) + self.card(*nodes) if len(nodes) == 8 else self.card(eid, pid, *nodes)
        return "".join(str(x).rjust(self.i) for x in (eid, pid, *nodes)) + "\n"

    def points(self):
        return "".join("%20.4f%20.4f\n" % (t, t) for t in (0, 1))


def main_deck(w, body=""):
    pts = [(x, y, z) for z in (0, 1) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
    return (w.head + "*CONTROL_TERMINATION\n" + w.card(1.0) + "*NODE\n" + "".join(w.node(k + 1, p) for k, p in enumerate(pts)) + "*ELEMENT_SOLID\n" + w.elem(1, 1, list(range(1, 9))) +
            "*PART\nbox\n" + w.card(1, 1, 1) + "*SECTION_SOLID\n" + w.card(1, 1) + "*MAT_ELASTIC\n" + w.card(1, "1.0E-9", 1000.0, 0.3) + body + "*INCLUDE\npart.k\n*END\n")


def run(binary, args, files):
    d = tempfile.mkdtemp(prefix="iwo_")
    try:
        for name, text in files.items():
            open(os.path.join(d, name), "w", encoding="utf-8").write(text)
        p = subprocess.run([binary, *args], cwd=d, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, encoding="utf-8", errors="replace")
        made = {f: open(os.path.join(d, f), encoding="utf-8", errors="replace").read() for f in sorted(os.listdir(d)) if f not in files}
        return p.returncode, made, p.stdout + p.stderr
    finally:
        shutil.rmtree(d, ignore_errors=True)


def curves(text):
    """남은 *DEFINE_CURVE 의 번호"""
    L = [l for l in text.split("\n") if l[:1] != "$"]
    return [int(L[k + 1].split()[0]) for k, l in enumerate(L) if l.split(" ")[0] == "*DEFINE_CURVE"]


def warned(out, word):
    return sorted(re.sub(r"\s+", " ", l) for l in out.splitlines() if "WARN" in l and word in l)


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])

    print("[이완 곡선 — 인클루드의 하중이 곡선 7 을 쓴다. 곡선 8 은 아무도 안 쓴다]")
    for op, extra in (("explicit", ""), ("implicit", "level: 5\nendtime: 0.1\n"), ("modal", "nmode: 5\n")):
        bad = {}
        for m, i in PAIRS:
            w, c = W(m, m), W(m, i)
            body = "".join("*DEFINE_CURVE\n" + w.card(n, 1) + w.points() for n in (7, 8))
            inc = c.head + "*LOAD_BODY_Z\n" + c.card(7, 9810.0) + ("*END\n" if c.head else "")
            rc, made, out = run(b, [op, "c.yaml"], {"main.k": main_deck(w, body), "part.k": inc, "c.yaml": "model: main.k\noutput: o.k\n" + extra})
            left = curves(made.get("o.k", ""))
            if rc or left != [7]:
                bad[m, i] = (rc, left)
        check("★%s — 하중이 쓰는 곡선 7 은 남기고 8 만 지운다(주 덱 셋 × 인클루드 넷)" % op, not bad, bad)

    print("[이완을 꺼 둔 덱 — 끄는 카드(IDRFLG -999)가 인클루드에 있다]")
    bad = {}
    for m, i in PAIRS:
        w, c = W(m, m), W(m, i)
        inc = c.head + "*CONTROL_DYNAMIC_RELAXATION\n" + c.card(250, 0.001, 0.995, "1.0E+30", 0, 0, 0.04, -999) + ("*END\n" if c.head else "")
        rc, made, out = run(b, ["explicit", "c.yaml"], {"main.k": main_deck(w, "*DEFINE_CURVE\n" + w.card(7, 1) + w.points()), "part.k": inc, "c.yaml": "model: main.k\noutput: o.k\n"})
        if rc or curves(made.get("o.k", "")) != [7]:
            bad[m, i] = (rc, curves(made.get("o.k", "")))
    check("★explicit — 이완을 끈 덱의 곡선은 그대로 둔다", not bad, bad)

    print("[셸 두께 — 인클루드의 *ELEMENT_SHELL_THICKNESS 0.4, 섹션은 0.1]")
    for op, extra in (("stackdiagram", "axis: z\n"),):
        got = {}
        for m, i in PAIRS:
            w, c = W(m, m), W(m, i)
            plate = [(0, 0, 3), (1, 0, 3), (1, 1, 3), (0, 1, 3)]
            thick = "".join(str(x).rjust(20 if c.i == 20 else 16) for x in (0.4, 0.4, 0.4, 0.4)) + "\n"
            inc = (c.head + "*NODE\n" + "".join(c.node(k + 101, p) for k, p in enumerate(plate)) + "*ELEMENT_SHELL_THICKNESS\n" + c.elem(101, 2, [101, 102, 103, 104]) + thick +
                   "*PART\nplate\n" + c.card(2, 2, 1) + "*SECTION_SHELL\n" + c.card(2, 2) + c.card(0.1, 0.1, 0.1, 0.1) + ("*END\n" if c.head else ""))
            rc, made, out = run(b, [op, "c.yaml"], {"main.k": main_deck(w), "part.k": inc, "c.yaml": "model: main.k\noutput: o\n" + extra})
            got[m, i] = (rc, made)
        want = got[8, 8]
        check("전제 %s — 한 폭의 덱에서 그림이 나온다" % op, want[0] == 0 and any("svg" in t for t in want[1].values()) and any("0.4" in t for t in want[1].values()), want)
        bad = {k: (v[0], [n for n in v[1] if v[1][n] != want[1].get(n)]) for k, v in got.items() if v != want}
        check("★%s — 그림이 한 폭의 덱과 같다" % op, not bad, bad)

    print("[곡선 번호 — 인클루드에 곡선 12 가 있다]")
    bad = {}
    for m, i in PAIRS:
        w, c = W(m, m), W(m, i)
        inc = c.head + "*DEFINE_CURVE\n" + c.card(12, 0) + c.points() + ("*END\n" if c.head else "")
        rc, made, out = run(b, ["squeeze", "main.k", "s.yaml", "o"], {"main.k": main_deck(w), "part.k": inc, "s.yaml": "parts:\n  - pid: 1\n    swelling: 0.05\n"})
        if rc or curves(made.get("o.k", "")) != [13]:
            bad[m, i] = (rc, curves(made.get("o.k", "")))
    check("★squeeze — 부풀리는 곡선은 13 이다", not bad, bad)

    print("[겹친 번호 — 새 덱의 인클루드에 절점 세트 50 이 있고 옮길 블록도 50 을 쓴다]")
    bad = {}
    for m, i in PAIRS:
        w, c = W(m, m), W(m, i)
        inc = c.head + "*SET_NODE_LIST\n" + c.card(50) + c.card(1, 2) + ("*END\n" if c.head else "")
        rc, made, out = run(b, ["rebind_entities_after_remesh", "c.yaml"], {
            "old.k": main_deck(w).replace("*INCLUDE\npart.k\n", ""), "new.k": main_deck(w), "part.k": inc, "mine.k": w.head + "*SET_NODE_LIST\n" + w.card(50) + w.card(3, 4) + "*END\n",
            "c.yaml": "old_deck: old.k\nnew_deck: new.k\nentities: mine.k\noutput: o.k\n"})
        if rc != 1 or not re.search(r"50", out) or "겹" not in out:
            bad[m, i] = (rc, out[-200:])
    check("★rebind_entities_after_remesh — 겹친 세트 번호 50 을 말하고 rc 1", not bad, bad)

    print("\n%s %d / %d 항" % ("FAIL" if FAILS else "PASS", len(FAILS) if FAILS else N[0], N[0]))
    for f in FAILS:
        print(" - " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
