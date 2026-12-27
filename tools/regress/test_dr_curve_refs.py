#!/usr/bin/env python3
# implicit · modal · explicit 이 지우는 이완 곡선(SIDR 1) — 가리키는 카드가 있으면 남기고 경고하는지 보는 회귀 시험
"""가리키는 카드가 있는 이완 곡선 (2026-12-22 · 사용자 결정).

왜 이 시험이 있나.

  세 op 은 SIDR 1 인 *DEFINE_CURVE 를 모두 지웠다. *LOAD_BODY 의 LCIDDR 처럼 그 곡선을 가리키는 카드가 덱에 남아 있어도 지워, 없는 곡선을
  가리키는 덱을 rc 0 으로 냈다. *DEFINE_TABLE 뒤에 차례로 놓인 곡선을 지우면 표가 그다음 곡선을 물었다(글 없음 · rc 0).

무엇을 보나.
  K. 카드마다 곡선 번호 칸에 5 를 적으면 곡선 5 는 남고 9 는 지워진다 · 경고 한 줄에 카드와 5 가 있다
  N. 같은 카드의 다른 칸(세트 · 파트 번호 · 수)에 5 가 있으면 5 도 지워진다 · 경고 없음
  T. 한 다리 건넌 참조 — 표가 차례로 무는 곡선 · 표(2D · 3D)의 점 카드 · 곡선 함수의 LCn(그 함수가 남을 때만)
  W. 칸 폭(LONG 20 · `+` · 쉼표) · `&이름` · 인클루드 안의 카드 · *END 뒤의 카드
  U. 표가 모르는 카드 — 곡선은 지우고, 같은 수가 있으면 그 카드를 경고 한 줄로 말한다 · 못 읽은 인클루드 · 값을 풀지 않는 &이름
  S. 이완을 꺼 둔 덱(IDRFLG -999) — 그 카드를 지우면 남은 SIDR 1 · 2 곡선이 이완을 켠다. 이완 카드 · D3DRLF · 곡선을 그대로 둔다(relax 의 strip 도)
  R. 켜진 이완 카드를 지우면 경고 한 줄 — 지웠다는 사실 · IDRFLG · 다시 넣는 법(2026-12-23 · 사용자 결정). 지우는 동작은 그대로. IDRFLG 0(돌지 않음) · -999(남긴다) 는 글 없음
  L. 지운 뒤에도 이완이 도는 덱 — 남은 SIDR 2 곡선 · 인클루드의 SIDR 1 · 2 곡선은 끄는 설정(IDRFLG -999)과 함께 경고 한 줄, 인클루드의 이완 카드는 세 op 이 같은 말
  I. relax mode: implicit 은 IMFLAG 0(음해법 이완 뒤 본 해석은 양해법 — Vol_I Remark 6) · implicit · modal(strip 도)이 지울 *CONTROL_IMPLICIT_* 가 인클루드에
     남으면 경고 한 줄(파일 · 카드 — 전엔 새 카드와 두 벌이 된 덱을 말없이 냈다)
  O. 쓰이지 않는 곡선은 지금처럼 지운다(글 하나 · 경고 없음) · keep_dr_curves: true 는 그대로 · 세 op 이 같다

usage: test_dr_curve_refs.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS = []
BIN = ""
OPS = {"explicit": "", "implicit": "level: 5\nendtime: 0.1\n", "modal": "nmode: 5\n"}      # relax 는 S 묶음에서만
KEPT, GUESS, BLIND = "가리키는 카드가 있어 남겼다", "곡선 칸을 모르는 카드", "가리키는지 모르는 자리"


def check(name, cond, detail=""):
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-900:]))
    return cond


class Form:
    """카드 한 장을 덱의 칸 폭으로 적는다"""
    def __init__(self, name):
        self.name = name
        self.w = 20 if name in ("long", "plus") else 10
        self.sfx = "+" if name == "plus" else ""

    def card(self, *v):
        if self.name == "comma":
            return ",".join(str(x) for x in v)
        return "".join(("%%%ds" % self.w) % x for x in v)

    def block(self, kw, *cards):
        return "\n".join([kw + self.sfx] + [c if isinstance(c, str) else self.card(*c) for c in cards]) + "\n"

    def curve(self, lcid, sidr, kind="", text=None):
        pts = [text] if text else ["%20.4f%20.4f" % (0, 0), "%20.4f%20.4f" % (1, 1)]
        return self.block("*DEFINE_CURVE" + kind, (lcid, sidr), *pts)


STD = Form("std")


def deck(body, form=STD):
    c = form.card
    lng = form.name == "long"
    node, iw = ("%20d%20.4f%20.4f%20.4f", "%20d") if lng else ("%8d%16.4f%16.4f%16.4f", "%8d")
    xyz = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
    out = ["*KEYWORD" + (" LONG=Y" if lng else ""), "*CONTROL_TERMINATION", c(1.0) if lng else STD.card(1.0),
           "*NODE"] + [node % ((i + 1,) + p) for i, p in enumerate(xyz)]
    out += ["*ELEMENT_SOLID", "".join(iw % x for x in (1, 1, 1, 2, 3, 4, 5, 6, 7, 8)), "*PART", "p", (c if lng else STD.card)(1, 1, 1),
            "*SECTION_SOLID", (c if lng else STD.card)(1, 1), "*MAT_ELASTIC", (c if lng else STD.card)(1, "1.0E-9", "1000.0", "0.3")]
    return "\n".join(out) + "\n" + body + "*END\n"


def run(d, op, text, yaml="", files=None):
    for f in os.listdir(d):
        os.remove(os.path.join(d, f))
    for name, body in dict(files or {}, **{"m.k": text, "c.yaml": "model: m.k\noutput: o.k\n" + OPS.get(op, "") + yaml}).items():
        with open(os.path.join(d, name), "w", encoding="utf-8") as f:
            f.write(body)
    p = subprocess.run([BIN, op, "c.yaml"], cwd=d, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    o = os.path.join(d, "o.k")
    left, out = [], ""
    if os.path.exists(o):
        out = open(o, encoding="utf-8").read()
        L = out.split("\n")
        for n, l in enumerate(L):
            if l.startswith("*DEFINE_CURVE") and "DUPLICATE" not in l:
                left.append(re.split(r"[,\s]+", L[n + 1 + ("_TITLE" in l)].strip())[0])
    log = p.stdout + p.stderr
    return p.returncode, left, [l for l in log.splitlines() if "WARN" in l and "곡선" in l], log, out


def loaded(form=STD, five=5):
    """[(키워드, 곡선 칸에 5 를 적은 블록)] · [(키워드, 다른 칸에 5 를 적은 블록)]"""
    b = form.block
    pos = [
        b("*LOAD_BODY_Z", (1, 1.0, five)), b("*LOAD_BODY_X", (five, 1.0)), b("*LOAD_BODY_RY", (1, 1.0, five)),
        b("*LOAD_BODY_VECTOR", (1, 1.0), (0, 0, 1), (1, 1.0, five), (0, 1, 0)),
        b("*LOAD_BODY_GENERALIZED", (1, 8, 1, five), (0, 0, 9.8)), b("*LOAD_BODY_GENERALIZED_SET_PART", (1, 0, five, 0), (0, 0, 9.8)),
        b("*LOAD_GRAVITY_PART", (1, 3, 1, 9.8, five)), b("*LOAD_GRAVITY_PART_SET", (1, 3, five, 9.8)),
        b("*LOAD_THERMAL_LOAD_CURVE", (1, five)), b("*LOAD_NODE_SET", (1, 3, 1), (2, 3, five)), b("*LOAD_NODE_POINT", (1, 3, five)),
        b("*LOAD_RIGID_BODY", (1, 3, five)), b("*LOAD_SEGMENT", (1, 1.0, 0, 1, 2, 3, 4, 6), (5, 6, 7), (five, 1.0, 0, 1, 2, 3, 4)),
        b("*LOAD_SEGMENT_SET", (1, 1), (2, five)), b("*LOAD_SEGMENT_SET_ID", "        11 side pressure", (2, five)),
        b("*LOAD_SHELL_SET", (1, five)), b("*LOAD_SHELL_ELEMENT", (1, five)), b("*LOAD_BEAM_SET", (1, 1, five)),
        b("*BOUNDARY_PRESCRIBED_MOTION_SET", (1, 3, 2, five)), b("*BOUNDARY_PRESCRIBED_MOTION_NODE", (1, 3, 2, five)),
        b("*BOUNDARY_PRESCRIBED_MOTION_RIGID", (1, 1, 4, 1), (0, 0, 0, 1, 2), (1, 2, 2, five)),
        b("*BOUNDARY_PRESCRIBED_MOTION_SET_ID", "        11 press", (1, 3, 2, five)),
        b("*INITIAL_STRESS_SECTION", (1, 1, five, 1)), b("*INITIAL_STRESS_SECTION", (1, 1, 1, 1, 0, 0, "-%s" % five if five == 5 else five)),
        b("*INITIAL_AXIAL_FORCE_BEAM", (1, five)), b("*DAMPING_GLOBAL", (five,)), b("*DAMPING_PART_MASS", (1, 1, 1.0, 1), (1, 1, 1), (2, five)),
        b("*MAT_PIECEWISE_LINEAR_PLASTICITY", (3, 1e-9, 1000.0, 0.3), (0, 0, five)), b("*MAT_ADD_THERMAL_EXPANSION", (1, five)),
        b("*CONTROL_TIMESTEP", (0, 0.9, 0, 0, 0, five)), b("*DATABASE_NODOUT", (0.1, 0, five)), b("*DATABASE_GLSTAT", (0.1, 0, five)),
        b("*DATABASE_BINARY_D3PLOT", (0.1, five)), b("*AIRBAG_LINEAR_FLUID", (1, 0), (1, 1, 0, 0, 0, 0, 0, five)),
        b("*CONTACT_AUTOMATIC_SINGLE_SURFACE", (1, 0, 3), (0.1,), (1.0, 1.0), (2, 0.1, five)),
        b("*CONTACT_AUTOMATIC_SINGLE_SURFACE", (1, 0, 3), (0.1,), (1.0, 1.0), (2, 0.1, 0, 0, 0, 0, "-5")) if five == 5 else "",
        b("*CONTACT_AUTOMATIC_SINGLE_SURFACE", (1, 0, 3), (0.1,), (1.0, 1.0), (2, 0.1), (0,), (0, 0, 0, "-5.0")) if five == 5 else "",
        b("*DEFINE_CURVE_DUPLICATE", (30, five)),
    ]
    neg = [
        b("*LOAD_NODE_SET", (five, 5, 1)), b("*LOAD_BODY_Z", (1, five, 0)), b("*LOAD_BODY_PARTS", (five,)),
        b("*LOAD_SEGMENT", (1, 1.0, 0, 5, 5, 5, 5, 5), (five, 6, 7)), b("*LOAD_SEGMENT_SET", (five, 1, 5.0)),
        b("*BOUNDARY_PRESCRIBED_MOTION_RIGID", (five, 1, 4, 1), (0, 0, 0, 5, 5)), b("*DAMPING_PART_MASS", (five, 1, 1.0, 1), (5, 5, 5)),
        b("*MAT_ELASTIC", (five, 1e-9, 1000.0, 0.3)), b("*CONTROL_TIMESTEP", (0, 0.9, 5)), b("*DATABASE_NODOUT", (0.1, five)),
        b("*CONTACT_AUTOMATIC_SINGLE_SURFACE", (five, 0, 3), (0.1,), (1.0, 1.0), (2, 0.1, 0, 0, 5, 5, 5)), b("*SET_NODE_LIST", (five,), (1, 5)),
        b("*PART", "p", (five, 5, 5)), b("*INITIAL_VELOCITY_NODE", (five, 1.0)), b("*DATABASE_HISTORY_NODE", (five,)),
        b("*MAT_VISCOELASTIC", (five, 1e-9, 5.0, 5.0)), b("*MAT_OGDEN_RUBBER", (five, 1e-9, 5.0, "5.0")), b("*CONTACT_AUTOMATIC_SINGLE_SURFACE", (1, 0, 3), (0.1,), (1.0, 1.0), (2,), (0,), (0, 0, 5.0, 5.0)),
    ]
    return pos, neg


def main():
    global BIN
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    BIN = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="drc_")
    base = STD.curve(1, 0)
    two = base + STD.curve(5, 1) + STD.curve(9, 1)
    try:
        print("== K. 가리키는 카드")
        pos, neg = loaded()
        for t in pos:
            kw = t.split("\n")[0]
            rc, left, warn, log, _ = run(d, "explicit", deck(two + t))
            check("K %s — 5 는 남고 9 는 지운다 · 경고 한 줄에 카드와 번호" % kw,
                  rc == 0 and left == ["1", "5"] and len(warn) == 1 and KEPT in warn[0] and "5(%s)" % kw in warn[0] and "9" not in warn[0].split("곡선 ")[-1].split(".")[0]
                  and "Removed : 1 *DEFINE_CURVE (SIDR=1)" in log, (rc, left, warn, log))
        print("== N. 다른 칸의 같은 수")
        for t in neg:
            rc, left, warn, log, _ = run(d, "explicit", deck(two + t))
            check("N %s — 둘 다 지운다 · 경고 없음" % t.split("\n")[0], rc == 0 and left == ["1"] and not warn and "Removed : 2 " in log, (rc, left, warn, log))

        print("== T. 한 다리 건넌 참조")
        table = STD.block("*DEFINE_TABLE", (10,), "%20.4f" % 0, "%20.4f" % 100) + STD.curve(5, 1) + STD.curve(6, 1)
        rc, left, warn, log, out = run(d, "explicit", deck(base + table + STD.curve(9, 1)))
        check("T *DEFINE_TABLE — 뒤따르는 VALUE 둘의 곡선 5 · 6 은 남고 9 는 지운다", rc == 0 and left == ["1", "5", "6"] and len(warn) == 1 and "5(*DEFINE_TABLE 10)" in warn[0]
              and "6(*DEFINE_TABLE 10)" in warn[0], (left, warn, log))
        table = STD.block("*DEFINE_TABLE_TITLE", "yield", (10,), "%20.4f" % 0) + STD.curve(5, 1, "_TITLE").replace("*DEFINE_CURVE_TITLE\n", "*DEFINE_CURVE_TITLE\nt\n") + STD.curve(6, 1)
        rc, left, warn, log, _ = run(d, "explicit", deck(base + table))
        check("T *DEFINE_TABLE_TITLE — VALUE 하나면 바로 뒤 곡선 5 만", left == ["1", "5"] and len(warn) == 1, (left, warn, log))
        for kw in ("*DEFINE_TABLE_2D", "*DEFINE_TABLE_3D", "*DEFINE_TABLE_2D_TITLE"):
            t = STD.block(kw, *(["yield"] if "TITLE" in kw else []), (10,), "%20.4f%20d" % (5, 1), "%20.4f%20d" % (100, 5))
            rc, left, warn, log, _ = run(d, "explicit", deck(two + t))
            check("T %s 점 카드의 5" % kw, left == ["1", "5"] and len(warn) == 1 and "5(%s)" % kw in warn[0], (left, warn, log))
        fn = STD.curve(7, 1, "_FUNCTION", "2.0*LC5+SIN(TIME)") + STD.curve(8, 1, "_FUNCTION", "LC9")
        rc, left, warn, log, _ = run(d, "explicit", deck(two + fn + STD.block("*LOAD_BODY_Z", (1, 1.0, 7))))
        check("T 남는 곡선 함수 7 의 LC5 는 남고, 지우는 함수 8 의 LC9 는 지운다", left == ["1", "5", "7"] and len(warn) == 1 and "7(*LOAD_BODY_Z)" in warn[0]
              and "5(*DEFINE_CURVE_FUNCTION 7)" in warn[0], (left, warn, log))
        # `_ID` 카드는 벌마다 ID 줄이 온다 — 둘째 벌의 ID 줄을 카드로 읽어, 제목이 `10mm` 면 DOF 10 의 덧카드가 있다고 보고 그 벌의 카드를 건너뛰었다(2026-12-28)
        two5 = STD.curve(5, 1) + STD.curve(9, 1)
        first, wide = "        11 first", "        12" + "x" * 60 + "20"
        for name, kw, cards, keep in (("제목이 10mm", "*BOUNDARY_PRESCRIBED_MOTION_SET_ID", (first, (1, 1, 2, 1), "        1210mm", (2, 2, 2, 5)), True),
                                      ("여덟째 칸까지 이어진 제목", "*LOAD_SEGMENT_ID", (first, (1, 1.0, 0, 1, 2, 3, 4), wide, (5, 1.0, 0, 5, 6, 7, 8)), True),
                                      ("첫 벌에 덧카드", "*BOUNDARY_PRESCRIBED_MOTION_SET_ID", (first, (1, 10, 2, 1), (0.0, 0.0), "        12 b", (2, 2, 2, 5)), True),
                                      ("ID 줄 하나에 카드 둘", "*LOAD_SEGMENT_SET_ID", (first, (1, 1, 1.0), (2, 5, 1.0)), True),
                                      ("ID 줄의 번호가 5", "*LOAD_SEGMENT_ID", (first, (1, 1.0, 0, 1, 2, 3, 4), "         5 b", (1, 1.0, 0, 5, 6, 7, 8)), False),
                                      ("제목의 넷째 낱말이 5", "*BOUNDARY_PRESCRIBED_MOTION_SET_ID", (first, (1, 1, 2, 1), "        12 drop test 5 mm", (2, 2, 2, 1)), False)):
            rc, left, warn, log, _ = run(d, "explicit", deck(STD.curve(1, 0) + two5 + STD.block(kw, *cards)))
            check("D %s · %s — 곡선 5 는 %s" % (kw, name, "남긴다" if keep else "아무도 가리키지 않아 지운다"), rc == 0 and left == (["1", "5"] if keep else ["1"]), (left, warn, log))
        chain = STD.curve(7, 1, "_FUNCTION", "LC5") + STD.curve(6, 1, "_FUNCTION", "LC7+LC7")
        rc, left, warn, log, _ = run(d, "explicit", deck(two + chain + STD.block("*LOAD_BODY_Z", (1, 1.0, 6))))
        check("T 함수가 함수를 부르면(6 → 7 → 5) 끝까지 남는다", left == ["1", "5", "7", "6"] and len(warn) == 1, (left, warn, log))
        rc, left, warn, log, _ = run(d, "explicit", deck(two + STD.curve(21, 0, "_FUNCTION", "ABS(lc5)*SLC9")))
        check("T SIDR 0 곡선 함수의 lc5 는 참조 · SLC9 는 아님", left == ["1", "5", "21"] and "5(*DEFINE_CURVE_FUNCTION 21)" in "".join(warn), (left, warn, log))

        print("== W. 칸 폭 · 이름 · 인클루드")
        for name in ("long", "plus", "comma"):
            f = Form(name)
            pos2, neg2 = loaded(f)
            two2 = f.curve(1, 0) + f.curve(5, 1) + f.curve(9, 1)
            bad = []
            for t, want in [(t, ["1", "5"]) for t in pos2] + [(t, ["1"]) for t in neg2]:
                rc, left, warn, log, _ = run(d, "explicit", deck(two2 + t, f))
                if rc != 0 or left != want or len(warn) != len(want) - 1:
                    bad.append((t.split("\n")[0], rc, left, warn))
            check("W %s — 카드 %d 벌이 표준과 같다" % (name, len(pos2) + len(neg2)), not bad, bad)
        t = STD.block("*PARAMETER", "I     drc         5") + STD.curve("&drc", 1) + STD.curve(9, 1) + STD.block("*LOAD_BODY_Z", (1, 1.0, "&DRC"))
        rc, left, warn, log, _ = run(d, "explicit", deck(base + t))
        check("W 곡선 번호와 칸이 같은 &이름", left == ["1", "&drc"] and len(warn) == 1, (left, warn, log))
        inc = STD.block("*INCLUDE", "a.k")
        rc, left, warn, log, _ = run(d, "explicit", deck(two + inc), files={"a.k": "*KEYWORD\n" + STD.block("*LOAD_BODY_Z", (1, 1.0, 5)) + "*END\n" + STD.block("*LOAD_BODY_X", (9, 1.0))})
        check("W 인클루드 안의 카드(그 파일의 *END 앞까지)", left == ["1", "5"] and len(warn) == 1 and "5(*LOAD_BODY_Z)" in warn[0], (left, warn, log))
        rc, left, warn, log, _ = run(d, "explicit", deck(two) + STD.block("*LOAD_BODY_Z", (1, 1.0, 5)))
        check("W *END 뒤의 카드는 세지 않는다", left == ["1"] and not warn, (left, warn, log))

        print("== U. 모르는 카드")
        jt = STD.block("*CONSTRAINED_JOINT_STIFFNESS_GENERALIZED", (1, 1, 1, 1, 1), (0, 5, 0), (0,), (0,))
        rc, left, warn, log, _ = run(d, "explicit", deck(two + jt))
        check("U 모르는 카드의 같은 수 — 지우고 그 카드를 말한다", rc == 0 and left == ["1"] and len(warn) == 1 and GUESS in warn[0] and "5(*CONSTRAINED_JOINT_STIFFNESS_GENERALIZED)" in warn[0]
              and "keep_dr_curves: true" in warn[0], (left, warn, log))
        rc, left, warn, log, _ = run(d, "explicit", deck(two + jt.replace("         5", "         4")))
        check("U 모르는 카드에 같은 수가 없으면 글이 없다", left == ["1"] and not warn, (left, warn, log))
        rc, left, warn, log, _ = run(d, "explicit", deck(two + STD.block("*INCLUDE", "none.k")))
        neg5 = STD.block("*MAT_OGDEN_RUBBER", (7, 1e-9, "-5.0"))
        rc2, left2, warn2, log2, _ = run(d, "explicit", deck(two + neg5))
        check("U 모르는 카드의 음수(-5.0) — 곡선 번호를 적는 꼴이라 말한다", left2 == ["1"] and len(warn2) == 1 and "5(*MAT_OGDEN_RUBBER)" in warn2[0], (left2, warn2, log2))
        check("U 못 읽은 인클루드 — 지우고 모른다고 말한다", left == ["1"] and len(warn) == 1 and BLIND in warn[0] and "none.k" in warn[0], (left, warn, log))
        prm = STD.block("*PARAMETER", "I     drc         5")
        rc, left, warn, log, _ = run(d, "explicit", deck(two + prm + STD.block("*LOAD_BODY_Z", (1, 1.0, "&drc"))))
        check("U 곡선 칸의 &이름 — 값을 풀지 않으므로 지우고 모른다고 말한다", left == ["1"] and len(warn) == 1 and BLIND in warn[0] and "&DRC(*LOAD_BODY_Z)" in warn[0], (left, warn, log))
        rc, left, warn, log, _ = run(d, "explicit", deck(base + prm + STD.curve("&drc", 1) + STD.block("*LOAD_BODY_Z", (1, 1.0, 5))))
        check("U 곡선 번호가 &이름 — 지우고 모른다고 말한다", left == ["1"] and len(warn) == 1 and BLIND in warn[0] and "곡선 번호 &DRC" in warn[0], (left, warn, log))
        rc, left, warn, log, _ = run(d, "explicit", deck(two + prm + STD.curve("&drc", 0) + STD.block("*LOAD_BODY_Z", ("&drc", 1.0))))
        check("U &이름이 이완 곡선이 아닌 곡선의 번호면 글이 없다", left == ["1", "&drc"] and not warn, (left, warn, log))
        rc, left, warn, log, _ = run(d, "explicit", deck(base + STD.block("*INCLUDE", "none.k")))
        check("U 지운 곡선이 없으면 인클루드 글도 없다", left == ["1"] and not warn, (left, warn, log))

        print("== S. 이완을 꺼 둔 덱(IDRFLG -999)")
        load = STD.block("*LOAD_BODY_Z", (1, 1.0, 5))
        def dr(flag, form=STD, sfx=""):
            return form.block("*CONTROL_DYNAMIC_RELAXATION" + sfx, (250, 0.001, 0.995, 0.5, 0.9, 0, 0.04, flag)) + form.block("*DATABASE_BINARY_D3DRLF", (0.1,))
        kw = lambda out: [l.strip() for l in out.splitlines() if l.startswith(("*CONTROL_DYNAMIC", "*DATABASE_BINARY_D3DRLF"))]
        for op in OPS:
            rc, left, warn, log, out = run(d, op, deck(two + load + dr(-999)))
            check("S %s — 이완 카드 · D3DRLF · 곡선 셋이 그대로 · 말 한 줄 · 이완이 돈다는 경고 없음" % op,
                  rc == 0 and len(kw(out)) == 2 and "-999" in out and left == ["1", "5", "9"] and not warn and log.count("IDRFLG -999") == 1, (rc, left, kw(out), log))
            rc, left, warn, log, out = run(d, op, deck(base + STD.curve(5, 2) + load + dr(-999)))
            check("S %s — SIDR 2 곡선만 있어도 끄는 카드를 남긴다" % op, rc == 0 and len(kw(out)) == 2 and left == ["1", "5"], (rc, left, kw(out), log))
            for flag in (1, 5, 0):
                rc, left, warn, log, out = run(d, op, deck(two + load + dr(flag)))
                check("S %s — IDRFLG %d 는 지금처럼 카드를 지운다 · 가리키는 곡선은 남기고 경고" % (op, flag), rc == 0 and not kw(out) and left == ["1", "5"] and len(warn) == 1 and "Kept" not in log, (rc, left, kw(out), log))
            rc, left, warn, log, out = run(d, op, deck(two + load + dr(-999) + dr(1)))
            check("S %s — 두 장이 갈리면(-999 · 1) 꺼 둔 덱으로 보지 않는다" % op, rc == 0 and not kw(out) and left == ["1", "5"], (rc, left, kw(out), log))
            rc, left, warn, log, out = run(d, op, deck(two + load + STD.block("*INCLUDE", "dr.k")), files={"dr.k": "*KEYWORD\n" + dr(-999) + "*END\n"})
            check("S %s — 끄는 카드가 인클루드 안이어도 곡선을 그대로 둔다 · 멈추지 않는다" % op, rc == 0 and left == ["1", "5", "9"] and not warn, (rc, left, log))
        for name in ("long", "plus", "comma"):
            f = Form(name)
            rc, left, warn, log, out = run(d, "explicit", deck(f.curve(1, 0) + f.curve(5, 1) + f.block("*LOAD_BODY_Z", (1, 1.0, 5)) + dr(-999, f), f))
            check("S 칸 폭 %s — -999 를 제 칸에서 읽는다" % name, rc == 0 and len(kw(out)) == 2 and left == ["1", "5"], (rc, left, kw(out), log))
        for flag, n in ((-999, 2), (1, 0)):
            rc, left, warn, log, out = run(d, "relax", deck(two + load + dr(flag)), "strip: true\n")
            check("S relax strip — IDRFLG %d 면 이완 카드 %d 장" % (flag, n), rc == 0 and len(kw(out)) == n and left == ["1", "5", "9"], (rc, left, kw(out), log))
        rc, left, warn, log, out = run(d, "relax", deck(two + load + dr(-999)))
        check("S relax — 이완을 걸라는 말이므로 -999 를 새 카드로 갈음한다", rc == 0 and len(kw(out)) == 2 and "-999" not in out, (rc, left, kw(out), log))

        print("== R. 켜진 이완을 지운 사실")
        gone = lambda log: [l for l in log.splitlines() if "WARN" in l and "켜진 동적 이완" in l]
        for op in OPS:
            back = "relax 를 걸어도 된다" if op == "explicit" else "relax 는 *CONTROL_IMPLICIT_* 를 지우므로"
            for flag in (1, 5, -1, 2, 3):
                rc, left, warn, log, out = run(d, op, deck(base + dr(flag)))
                g = gone(log)
                check("R %s — IDRFLG %d 를 지우면 경고 한 줄(값 · 다시 넣는 법) · rc 0 · 카드는 없다" % (op, flag),
                      rc == 0 and not kw(out) and len(g) == 1 and "IDRFLG %d)" % flag in g[0] and "*END 앞에 옮겨 적으" in g[0] and back in g[0] and not warn, (rc, kw(out), log))
            for flag, n in ((0, 0), (-999, 2)):
                rc, left, warn, log, out = run(d, op, deck(base + dr(flag)))
                check("R %s — IDRFLG %d 는 글 없음" % (op, flag), rc == 0 and len(kw(out)) == n and not gone(log) and not warn, (rc, kw(out), log))
            rc, left, warn, log, out = run(d, op, deck(base + STD.block("*CONTROL_DYNAMIC_RELAXATION")))
            check("R %s — 데이터가 빈 이완 카드(IDRFLG 기본 0)는 글 없음" % op, rc == 0 and not kw(out) and not gone(log), (rc, kw(out), log))
            rc, left, warn, log, out = run(d, op, deck(base + STD.block("*PARAMETER", "I     idr         1") + dr("&idr")))
            check("R %s — IDRFLG 가 &이름 이면 그 이름을 적는다" % op, rc == 0 and len(gone(log)) == 1 and "IDRFLG &idr)" in gone(log)[0], (rc, log))
            rc, left, warn, log, out = run(d, op, deck(base + dr(1)), "keep_dr_curves: true\n")
            check("R %s — keep_dr_curves: true 여도 카드는 지우므로 말한다" % op, rc == 0 and not kw(out) and len(gone(log)) == 1, (rc, kw(out), log))
            rc, left, warn, log, out = run(d, op, deck(base).replace("*END\n", "*END\n" + dr(1)))
            check("R %s — *END 뒤의 카드는 덱이 아니다 · 글 없음" % op, rc == 0 and not gone(log), (rc, log))
        for name in ("long", "plus", "comma"):
            f = Form(name)
            rc, left, warn, log, out = run(d, "implicit", deck(f.curve(1, 0) + dr(5, f), f))
            check("R 칸 폭 %s — IDRFLG 5 를 제 칸에서 읽는다" % name, rc == 0 and len(gone(log)) == 1 and "IDRFLG 5)" in gone(log)[0], (rc, log))
        rc, left, warn, log, out = run(d, "relax", deck(base + dr(1)), "strip: true\n")
        check("R relax strip — 지우라는 말이므로 글 없음", rc == 0 and not kw(out) and not gone(log), (rc, log))
        rc, left, warn, log, out = run(d, "relax", deck(base + dr(1)))
        check("R relax — 갈음하므로 글 없음", rc == 0 and len(kw(out)) == 2 and not gone(log), (rc, log))

        print("== L. 지운 뒤에도 이완이 도는 덱")
        STAY, INC = "이완 단계를 켜는 곡선이 남는다", "안에 남아 있다 — 주 덱만 고친다(인클루드 파일은 고치지 않는다)"
        stay = lambda log: [l for l in log.splitlines() if "WARN" in l and STAY in l]
        two2 = base + STD.curve(6, 2) + STD.curve(7, 2)
        wrap = lambda body: "*KEYWORD\n" + body + "*END\n"
        for op in list(OPS) + ["relax"]:
            y = "strip: true\n" if op == "relax" else ""
            for tag, extra in (("이완 카드 IDRFLG 1", dr(1)), ("이완 카드 없음", "")):
                rc, left, warn, log, out = run(d, op, deck(two2 + extra), y)
                s = stay(log)
                check("L %s — SIDR 2 곡선 · %s — 곡선 둘과 끄는 설정을 한 줄로 · 곡선은 그대로" % (op, tag),
                      rc == 0 and left == ["1", "6", "7"] and len(s) == 1 and "6(SIDR 2) · 7(SIDR 2)" in s[0] and "IDRFLG 를 -999" in s[0], (rc, left, log))
            rc, left, warn, log, out = run(d, op, deck(two2 + dr(-999)), y)
            check("L %s — 꺼 둔 덱은 글 없음" % op, rc == 0 and not stay(log), (rc, log))
            rc, left, warn, log, out = run(d, op, deck(base), y)
            check("L %s — SIDR 0 곡선만 남으면 글 없음" % op, rc == 0 and left == ["1"] and not stay(log), (rc, log))
            if op != "relax":
                rc, left, warn, log, out = run(d, op, deck(two2), "keep_dr_curves: true\n")
                check("L %s — keep_dr_curves: true(곡선을 남기라는 말)는 글 없음" % op, rc == 0 and not stay(log), (rc, log))
            else:
                rc, left, warn, log, out = run(d, op, deck(two + dr(1)), y)
                check("L relax strip — 지우지 않은 SIDR 1 곡선도 말한다", rc == 0 and len(stay(log)) == 1 and "5(SIDR 1) · 9(SIDR 1)" in stay(log)[0], (rc, log))
            inc = {"cv.k": wrap(STD.curve(20, 1) + STD.curve(21, 2) + STD.curve(22, 0))}
            rc, left, warn, log, out = run(d, op, deck(base + STD.block("*INCLUDE", "cv.k")), y, files=inc)
            check("L %s — 인클루드의 SIDR 1 · 2 곡선을 말한다" % op, rc == 0 and len(stay(log)) == 1 and "인클루드의 20(SIDR 1) · 인클루드의 21(SIDR 2)" in stay(log)[0] and "22" not in stay(log)[0], (rc, log))
            inc = {"dr.k": wrap(dr(1))}
            rc, left, warn, log, out = run(d, op, deck(base + STD.block("*INCLUDE", "dr.k")), y, files=inc)
            says = [l for l in log.splitlines() if INC in l]
            check("L %s — 인클루드의 이완 카드 — 같은 말(카드 · 파일) · %s" % (op, "rc 1" if op == "explicit" else "경고 · rc 0"),
                  rc == (1 if op == "explicit" else 0) and len(says) == 1 and "*CONTROL_DYNAMIC_RELAXATION · *DATABASE_BINARY_D3DRLF 가 인클루드 「dr.k」" in says[0]
                  and ("ERROR" if op == "explicit" else "WARN") in says[0], (rc, log))
            check("L %s — 인클루드에만 있는 켜진 카드는 지웠다고 하지 않는다(남아 있다)" % op, "켜진 동적 이완" not in log, (rc, log))
            rc, left, warn, log, out = run(d, op, deck(base + STD.block("*INCLUDE", "dr.k")), y, files={"dr.k": wrap(dr(-999))})
            check("L %s — 인클루드가 이완을 끄면 글 없음" % op, rc == 0 and not [l for l in log.splitlines() if INC in l], (rc, log))
        rc, left, warn, log, out = run(d, "implicit", deck(two2 + dr(1) + STD.block("*INCLUDE", "dr.k")), files={"dr.k": wrap(dr(-999))})
        check("L implicit — 남은 카드(인클루드)가 이완을 끄면 곡선 글은 없다", rc == 0 and not stay(log), (rc, log))

        print("== I. 음해법 카드")
        gen = lambda out: [l[:10].strip() for l in out.split("*CONTROL_IMPLICIT_GENERAL\n", 1)[-1].splitlines() if l[:1] != "$"][:1]
        rc, left, warn, log, out = run(d, "relax", deck(base), "mode: implicit\n")
        check("I relax mode: implicit — IDRFLG 5 와 IMFLAG 0(본 해석은 양해법)", rc == 0 and out.count("*CONTROL_IMPLICIT_GENERAL") == 1 and gen(out) == ["0"] and
              re.search(r"(?m)^\*CONTROL_DYNAMIC_RELAXATION\n(\$.*\n)*.{70} {9}5$", out), (rc, gen(out), log))
        rc, left, warn, log, out = run(d, "relax", deck(base))
        check("I relax mode: explicit — 음해법 카드가 없다", rc == 0 and "*CONTROL_IMPLICIT" not in out, (rc, log))
        rc, left, warn, log, out = run(d, "implicit", deck(base))
        check("I implicit — IMFLAG 1 그대로", rc == 0 and gen(out) == ["1"], (rc, gen(out), log))
        im = lambda *ks: {"im.k": wrap("".join(STD.block("*CONTROL_IMPLICIT_" + k, (1, 0.01)) for k in ks))}
        says = lambda log: [l for l in log.splitlines() if "WARN" in l and INC in l]
        inc = STD.block("*INCLUDE", "im.k")
        for op, y, name in (("implicit", "", "implicit"), ("modal", "", "modal"), ("modal", "strip: true\n", "modal")):
            rc, left, warn, log, out = run(d, op, deck(base + inc), y, files=im("GENERAL", "SOLUTION"))
            s = says(log)
            check("I %s %s— 인클루드의 GENERAL · SOLUTION 을 한 줄로 · rc 0" % (op, y.strip() and "strip "), rc == 0 and len(s) == 1 and
                  "%s: 지울 카드 *CONTROL_IMPLICIT_GENERAL · *CONTROL_IMPLICIT_SOLUTION 가 인클루드 「im.k」" % name in s[0], (rc, log))
            rc, left, warn, log, out = run(d, op, deck(base + inc), y, files=im("EIGENVALUE"))
            check("I %s %s— 인클루드의 EIGENVALUE 는 %s" % (op, y.strip() and "strip ", "말한다" if op == "modal" else "지우지 않는 카드라 말하지 않는다"),
                  rc == 0 and len(says(log)) == (op == "modal"), (rc, log))
            rc, left, warn, log, out = run(d, op, deck(base + STD.block("*CONTROL_IMPLICIT_GENERAL", (1, 0.01))), y)
            check("I %s %s— 주 덱에만 있으면 글 없음" % (op, y.strip() and "strip "), rc == 0 and not says(log), (rc, log))

        print("== O. 지금처럼 · 세 op")
        for op in OPS:
            rc, left, warn, log, _ = run(d, op, deck(two))
            check("O %s — 쓰이지 않는 곡선 둘을 지운다 · 글 하나" % op, rc == 0 and left == ["1"] and not warn and "[%s] Removed : 2 *DEFINE_CURVE (SIDR=1)" % op in log, (left, warn, log))
            rc, left, warn, log, _ = run(d, op, deck(two + STD.block("*LOAD_BODY_Z", (1, 1.0, 5))))
            check("O %s — 가리키는 곡선은 남는다" % op, rc == 0 and left == ["1", "5"] and len(warn) == 1 and "%s: 이완 곡선" % op in warn[0], (left, warn, log))
            rc, left, warn, log, _ = run(d, op, deck(two + STD.block("*LOAD_BODY_Z", (1, 1.0, 5))), "keep_dr_curves: true\n")
            check("O %s — keep_dr_curves: true 는 둘 다 남긴다 · 글 없음" % op, rc == 0 and left == ["1", "5", "9"] and not warn and "SIDR" not in log, (left, warn, log))
            rc, left, warn, log, _ = run(d, op, deck(two + STD.block("*CONTROL_IMPLICIT_GENERAL", (1, "-5"))))
            check("O %s — 그 op 이 지우거나 다시 쓰는 *CONTROL_IMPLICIT_GENERAL 은 세지 않는다" % op, rc == 0 and left == ["1"] and not warn, (left, warn, log))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%s" % ("FAILED %d" % len(FAILS) if FAILS else "ALL PASS"))
    for f in FAILS:
        print("  - " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
