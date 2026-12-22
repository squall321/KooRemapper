#!/usr/bin/env python3
# 이미 있는 *CONTROL · *SECTION_SHELL 카드를 고치는 op 다섯이 덱이 선언한 칸 폭(LONG 20 · `+`)의 칸에 쓰는지 보는 회귀 시험
"""있는 *CONTROL 카드 고치기의 칸 폭 (2026-12-22).

왜 이 시험이 있나.

  `kw_patchControlField` · `kw_modifyTermination` · `kw_modifyTimestep` · `kw_readEndtime` · `kw_checkShellElform` · `kw_removeDrCurves`(kw_util.h — 마지막 것은 지금 dr_curves.cpp ·
  implicit · relax · modal · optimize · stabilize 가 쓴다)가 카드를 늘 10 칸으로 잘랐다. `*KEYWORD LONG=Y` 덱(모든 칸 20 — Vol_I 2-29)과
  키워드 끝 `+` 에서 ENDTIM 0.25 가 「0.25       0.5」 한 칸으로, TSSFAC 가 DTINIT 칸으로, HGEN · RWEN 이 한 칸으로 들어갔고 ELFORM 16 은
  찾지 못했다. rc 는 0 이었다. *CONTROL_CONTACT 둘째 카드를 끼울 때도 10 칸 카드를 그대로 끼웠다.
  *SECTION_SHELL_TITLE 의 제목 줄이 비어 있으면 SECID 줄을 제목으로 세어 ELFORM 을 찾지 못했다.
  DR 곡선(SIDR = 1) 지우기는 LONG 덱에서 하나도 못 찾았고, 표준 덱에서는 *DEFINE_CURVE_TRIM 의 둘째 칸 TCTYPE 1 을 SIDR 로 읽어 도려내기
  곡선을 지웠다.

무엇을 보나.
  A. 같은 덱을 네 꼴(표준 · LONG · `+` · 쉼표)로 쓰고 op 여섯 벌을 돌려 고친 카드를 값으로 풀면 표준과 같다
  B. 표준 덱의 고친 값이 준 값 그대로다(A 가 둘 다 틀린 채 같은 것을 가린다)
  C. *SECTION_SHELL_TITLE 의 빈 제목 줄
  D. DR 곡선 지우기 — SIDR 1 인 곡선만(맨 · _TITLE · _SMOOTH · _FUNCTION), SIDR 0 과 _TRIM 은 남는다

usage: test_control_card_width.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS = []
BIN = ""
OPS = [
    ("stabilize", "strength 12", "stabilize: explicit\nlevel: 12\nconfirm_erosion: true\n"),
    ("stabilize", "수동 칸", "stabilize: explicit\nlevel: 0\nhgen: 2\nrwen: 2\nslnten: 2\nrylen: 2\nosu: 1\ninn: 4\nihq: 6\nqh: 0.05\nshlthk: 2\n"
     "islchk: 2\nnsbcs: 5\nxpene: 3.0\ntssfac: 0.5\nbwc: 1\nmiter: 2\nbulk_q1: 2.0\nbulk_q2: 0.1\n"),
    ("implicit", "endtime · fix_shell_elform", "level: 5\nendtime: 0.25\nfix_shell_elform: true\n"),
    ("implicit", "덱의 ENDTIM 을 읽는다", "level: 5\nfix_shell_elform: true\n"),
    ("relax", "endtime · fix_shell_elform", "level: 3\nmode: implicit\nendtime: 0.25\nfix_shell_elform: true\n"),
    ("modal", "fix_shell_elform", "nmode: 5\nfix_shell_elform: true\n"),
    ("optimize", "rubber", "optimize: rubber\npids: [1]\ntssfac: 0.6\n"),
]


def check(name, cond, detail=""):
    print("  %-96s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-700:]))
    return cond


def curves(form):
    w = 20 if form in ("long", "plus") else 10
    sfx = "+" if form == "plus" else ""

    def c(*v):
        return ",".join(map(str, v)) if form == "comma" else "".join(("%%%ds" % w) % x for x in v)

    out = []
    for kw, lcid, flag in (("", 11, 1), ("_TITLE", 12, 1), ("_SMOOTH", 13, 1), ("_FUNCTION", 14, 1), ("_FUNCTION_TITLE", 15, 1),
                           ("", 21, 0), ("_TRIM", 22, 1), ("_FUNCTION", 23, 0)):
        out += ["*DEFINE_CURVE" + kw + sfx] + ([""] if kw.endswith("_TITLE") else []) + [c(lcid, flag)]
        out += ["SIN(TIME)"] if "_FUNCTION" in kw else ["%20.4f%20.4f" % (0, 0), "%20.4f%20.4f" % (1, 1)]
    return "\n".join(out) + "\n"


def deck(form, title=None, card2=False):
    lng = form == "long"
    w = 20 if form in ("long", "plus") else 10
    sfx = "+" if form == "plus" else ""

    def c(*v):
        return ",".join(map(str, v)) if form == "comma" else "".join(("%%%ds" % w) % x for x in v)

    node = "%20d%20.4f%20.4f%20.4f" if lng else "%8d%16.4f%16.4f%16.4f"
    iw = "%20d" if lng else "%8d"
    out = ["*KEYWORD LONG=Y" if lng else "*KEYWORD"]
    for kw, card in (("TERMINATION", c("0.5", 0, "0.0", "0.0", "0.0")), ("TIMESTEP", c("0.0", "0.9", 0, "0.0", "-1.0E-7", 0, 0, 0)),
                     ("ENERGY", c(1, 1, 1, 1)), ("ACCURACY", c(0, 1, 0)), ("SHELL", c("20.0", 0, -1, 0, 2, 2, 1)),
                     ("CONTACT", c("0.1", "0.0", 0, 0, 0, 0, 1, 0)), ("HOURGLASS", c(1, "0.1")), ("BULK_VISCOSITY", c("1.2", "0.03"))):
        out += ["*CONTROL_" + kw + sfx, card]
        if kw == "CONTACT" and card2:
            out.append(c(0, 0, 10, 0, "4.0", 0, 0, 0))
    out.append("*NODE")
    out += [node % n for n in ((1, 0, 0, 0), (2, 1, 0, 0), (3, 1, 1, 0), (4, 0, 1, 0))]
    out += ["*ELEMENT_SHELL", "".join(iw % x for x in (1, 1, 1, 2, 3, 4)), "*PART", "p", ("%20d" * 3 if lng else "%10d" * 3) % (1, 1, 1)]
    out += ["*SECTION_SHELL" + ("_TITLE" if title is not None else "") + sfx] + ([title] if title is not None else [])
    out += [c(1, 16, "1.0", 5), c("1.0", "1.0", "1.0", "1.0"), "*MAT_ELASTIC" + sfx, c(1, "7.85E-9", "2.1E5", "0.3"), "*END"]
    return "\n".join(out) + "\n"


def cards(path):
    """*CONTROL · *SECTION_SHELL · *DEFINE_CURVE 카드를 제 폭으로 잘라 값으로 — {키워드: [[칸…]…]}. 뒤쪽 0 · 빈 칸은 뗀다"""
    out, kw, w, lng, title = {}, "", 10, False, False
    for ln in open(path, encoding="utf-8", errors="replace"):
        ln = ln.rstrip("\n")
        if ln.startswith("*"):
            if ln.startswith("*KEYWORD"):
                lng = "LONG=Y" in ln
            kw = ln.split()[0]
            w = 20 if lng or kw.endswith("+") else 10
            kw = kw.rstrip("+")
            title = kw.endswith("_TITLE")
            kw = kw[:-6] if title else kw
            continue
        if ln.startswith("$"):
            continue
        if title:
            title = False
            continue
        if not ln.strip() or not re.match(r"\*(CONTROL|SECTION_SHELL|DEFINE_CURVE)", kw):
            continue
        ww = 20 if kw == "*DEFINE_CURVE" and out.get(kw) else w
        row = []
        for x in (ln.split(",") if "," in ln else [ln[i:i + ww] for i in range(0, len(ln), ww)]):
            x = x.strip()
            try:
                row.append(float(x or 0))
            except ValueError:
                row.append("?" + x)
        while row and row[-1] == 0:
            row.pop()
        out.setdefault(kw, []).append(row)
    return out


def run(d, op, yaml, text):
    for f in os.listdir(d):
        os.remove(os.path.join(d, f))
    with open(os.path.join(d, "m.k"), "w", encoding="utf-8") as f:
        f.write(text)
    with open(os.path.join(d, "c.yaml"), "w", encoding="utf-8") as f:
        f.write("model: m.k\noutput: o.k\n" + yaml)
    p = subprocess.run([BIN, op, "c.yaml"], cwd=d, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    o = os.path.join(d, "o.k")
    return p.returncode, (cards(o) if os.path.exists(o) else {}), p.stdout + p.stderr


def cell(cs, kw, card, field):
    try:
        row = cs[kw][card]
    except (KeyError, IndexError):
        return None
    return row[field] if field < len(row) else 0.0


def main():
    global BIN
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    BIN = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="ctlw_")
    try:
        print("== A. 네 꼴이 같은 값")
        std = {}
        for op, label, yaml in OPS:
            rc0, a, log = run(d, op, yaml, deck("std"))
            check("%s(%s) 표준 덱 rc 0" % (op, label), rc0 == 0 and a, log)
            std[(op, label)] = a
            for form in ("long", "plus", "comma"):
                rc, b, log = run(d, op, yaml, deck(form))
                diff = [(k, a.get(k), b.get(k)) for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]
                check("%s(%s) %s — 고친 카드가 표준과 같다" % (op, label, form), rc == rc0 and not diff, diff or log)

        op, label, yaml = OPS[1]
        a = run(d, op, yaml, deck("std", card2=True))[1]
        check("둘째 카드가 이미 있는 *CONTROL_CONTACT — NSBCS 5 · XPENE 3 으로 고친다", cell(a, "*CONTROL_CONTACT", 1, 2) == 5 and cell(a, "*CONTROL_CONTACT", 1, 4) == 3, a)
        for form in ("long", "plus", "comma"):
            b = run(d, op, yaml, deck(form, card2=True))[1]
            check("둘째 카드가 이미 있는 %s — 표준과 같다" % form, a and a.get("*CONTROL_CONTACT") == b.get("*CONTROL_CONTACT"), b.get("*CONTROL_CONTACT"))

        print("== B. 표준 덱의 값")
        s = std[("stabilize", "수동 칸")]
        want = [("*CONTROL_ENERGY", 0, i, 2) for i in range(4)] + [
            ("*CONTROL_ACCURACY", 0, 0, 1), ("*CONTROL_ACCURACY", 0, 1, 4), ("*CONTROL_HOURGLASS", 0, 0, 6), ("*CONTROL_HOURGLASS", 0, 1, 0.05),
            ("*CONTROL_CONTACT", 0, 0, 0.1), ("*CONTROL_CONTACT", 0, 2, 2), ("*CONTROL_CONTACT", 0, 3, 2), ("*CONTROL_CONTACT", 1, 2, 5),
            ("*CONTROL_CONTACT", 1, 4, 3), ("*CONTROL_TIMESTEP", 0, 1, 0.5), ("*CONTROL_TIMESTEP", 0, 4, -1e-7),
            ("*CONTROL_BULK_VISCOSITY", 0, 0, 2), ("*CONTROL_BULK_VISCOSITY", 0, 1, 0.1)]
        bad = [(k, c, f, v, cell(s, k, c, f)) for k, c, f, v in want if cell(s, k, c, f) != v]
        check("stabilize 수동 칸 %d 이 준 값" % len(want), not bad, bad)
        i = std[("implicit", "endtime · fix_shell_elform")]
        check("implicit — ENDTIM 0.25 · ELFORM 2", cell(i, "*CONTROL_TERMINATION", 0, 0) == 0.25 and cell(i, "*SECTION_SHELL", 0, 1) == 2, i)
        o = std[("optimize", "rubber")]
        check("optimize — TSSFAC 0.6 · DTINIT 그대로 0", cell(o, "*CONTROL_TIMESTEP", 0, 1) == 0.6 and cell(o, "*CONTROL_TIMESTEP", 0, 0) == 0, o)

        print("== C. 빈 제목 줄")
        for form in ("std", "long"):
            for t in ("sec", ""):
                rc, b, log = run(d, "modal", "nmode: 5\nfix_shell_elform: true\n", deck(form, t))
                check("%s *SECTION_SHELL_TITLE 제목 「%s」 — ELFORM 16 → 2" % (form, t), rc == 0 and cell(b, "*SECTION_SHELL", 0, 1) == 2, b.get("*SECTION_SHELL"))

        print("== D. DR 곡선")
        for form in ("std", "long", "plus", "comma"):
            rc, _, log = run(d, "modal", "nmode: 5\n", deck(form).replace("*END\n", curves(form) + "*END\n"))
            left = []
            if rc == 0:
                txt = open(os.path.join(d, "o.k"), encoding="utf-8").read().split("\n")
                for n, ln in enumerate(txt):
                    if ln.startswith("*DEFINE_CURVE"):
                        left.append(int(re.split(r"[,\s]+", txt[n + 1 + (("_TITLE" in ln) and 1 or 0)].strip() or "0")[0]))
            check("%s — SIDR 1 다섯만 지우고 21 · 22(_TRIM) · 23(_FUNCTION · SIDR 0)은 남는다" % form, left == [21, 22, 23], (left, log))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%s" % ("FAILED %d" % len(FAILS) if FAILS else "ALL PASS"))
    for f in FAILS:
        print("  - " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
