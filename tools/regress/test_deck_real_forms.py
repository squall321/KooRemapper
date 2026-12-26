#!/usr/bin/env python3
# 덱의 실수 칸(지수 글자를 뺀 `2.1+5`)과 빈 칸이 든 *NODE 줄을 고정 칸 · 쉼표 · I10 · LONG 에서 같은 값으로 읽는지 재는 회귀 시험
"""덱의 실수를 읽는 자리와 *NODE 줄의 칸 가르기 (2026-12-26 · 미룬 결함 14 · 84 · 51).

왜 이 시험이 있나.

  LS-DYNA 는 지수 글자를 뺀 실수(`2.1+5` = 2.1E+05 · `7.85-9`)를 받는다. 우리 리더는 자리마다 std::stod 를 불러 앞머리 2.1 만 읽었다(rc 0 · 말 없음).
  E 가 2.1 인 강철, 1.0 으로 읽힌 좌표 10 이 그대로 나갔다. 쉼표 줄에서는 `1.0+1` 을 「붙은 두 수」 로 보아 절점을 통째로 버렸다.
  *NODE 줄의 빈 칸은 0 이다(Vol_I 35-2). 리더는 낱말 차례로 읽어, 쉼표 줄의 빈 칸이 있으면 절점을 버리고(`5,,1.0,`), 고정 칸에 TC · RC 가 있으면
  뒤 좌표를 앞으로 당겨 읽었다(부피가 1/8 이 되고 rc 0).

무엇을 보나.
  R-1 재질의 E · nu · 밀도 — 고정 칸 · 쉼표 · I10 · LONG
  R-2 절점 좌표 — 네 꼴 · 좌표가 부호로 붙은 줄
  R-3 빈 좌표 칸 — 쉼표 · 쉼표+TC/RC · 고정 칸+TC/RC · 줄 끝을 잘라 낸 것 · I10 · LONG
  R-4 실수로 읽으면 안 되는 글 — `1-2` · `12-34` · `1.0-2.5`(앞머리만 수다 · 예전 그대로). 재질의 E 는 응력 op 과 같은 자로 읽어, 수가 아니면 값이 없다(전에는 앞머리였다)
  R-5 셸 두께 · 요소 두께 · 접촉 FS
  R-6 절점 줄을 읽는 다른 op 도 같은 답을 낸다 — cleanup-nodes · extract-parts · merge · cnrb2solid · cnrb2spring · shellmap

usage: test_deck_real_forms.py <KooRemapper 바이너리>
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

BIN = ""
FAILS = []


def check(name, ok, detail=""):
    print("  %-104s %s" % (name, "OK" if ok else "FAIL"))
    if not ok:
        FAILS.append("%s   %s" % (name, str(detail)[:400]))


class Form:
    """덱의 꼴 — 정수 칸 · 실수 칸 · 카드 칸의 폭(0 이면 쉼표)."""

    def __init__(self, name, iw, rw, cw, opt=""):
        self.name, self.iw, self.rw, self.cw, self.head = name, iw, rw, cw, "*KEYWORD" + opt

    def node(self, n, xyz, tail=()):
        if not self.iw:
            return ",".join(str(v) for v in (n, *xyz, *tail))
        return ("%%%ds" % self.iw) % n + "".join(("%%%ds" % self.rw) % v for v in xyz) + "".join(("%%%ds" % self.iw) % v for v in tail)

    def card(self, *v):
        return "".join(("%%%ds" % self.cw) % x for x in v) if self.cw else ",".join(map(str, v))

    def elem(self, *v):
        return "".join(("%%%ds" % self.iw) % x for x in v) if self.iw else ",".join(map(str, v))


FORMS = [Form("고정 칸", 8, 16, 10), Form("쉼표", 0, 0, 0), Form("I10", 10, 16, 10, " I10=Y"), Form("LONG", 20, 20, 20, " LONG=Y")]
FIX = FORMS[0]
CUBE = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]


def solid(f=FIX, txt=lambda v: "%.1f" % v, tail=(), mat=("*MAT_ELASTIC", "7.85E-9", "2.1E+5", "0.3"), line=None, rstrip=False):
    """한 변 1(또는 txt 가 정하는 크기)의 육면체 하나 — 파트 1."""
    nodes = [(line or f.node)(i, [txt(c) for c in p], tail) for i, p in enumerate(CUBE, 1)]
    if rstrip:
        nodes = [s.rstrip() for s in nodes]
    rest = {"*MAT_024": 3, "*MAT_RIGID": 2}.get(mat[0], 0)
    return "\n".join([f.head, "*NODE"] + nodes + ["*PART", "p", f.card(1, 1, 1), "*SECTION_SOLID", f.card(1, 1), mat[0], f.card(1, *mat[1:])]
                     + [f.card("0.0")] * rest + ["*ELEMENT_SOLID", f.elem(1, 1, 1, 2, 3, 4, 5, 6, 7, 8), "*END", ""])


class Dir:
    def __init__(self):
        self.d = tempfile.mkdtemp(prefix="dreal_")

    def __enter__(self):
        return self

    def __exit__(self, *a):
        shutil.rmtree(self.d, ignore_errors=True)

    def write(self, name, text):
        open(os.path.join(self.d, name), "w", encoding="utf-8").write(text)

    def read(self, name):
        p = os.path.join(self.d, name)
        return open(p, encoding="utf-8", errors="replace").read() if os.path.exists(p) else None

    def run(self, *a):
        p = subprocess.run([BIN, *a], cwd=self.d, capture_output=True, text=True, timeout=300, errors="replace")
        return p.returncode, p.stdout + p.stderr


def meta(text):
    """modelmeta 의 (첫 파트, 전체)."""
    with Dir() as w:
        w.write("m.k", text)
        w.write("c.yaml", "model: m.k\ndetect: false\n")
        rc, log = w.run("modelmeta", "c.yaml")
        j = glob.glob(os.path.join(w.d, "*_modelmeta.json"))
        out = json.load(open(j[0], encoding="utf-8")) if rc == 0 and j else {}
    return (out.get("parts") or [{}])[0], out


def info(text, *a):
    with Dir() as w:
        w.write("m.k", text)
        rc, log = w.run("info", *a, "m.k")
    g = lambda key: re.search(r"^%s:\s*(.*)$" % key, log, re.M)
    box = [tuple(float(v) for v in re.findall(r"-?[\d.]+", g(k).group(1))) if g(k) else None for k in ("Min bound", "Max bound")]
    return rc, int(g("Nodes").group(1)) if g("Nodes") else None, box, log


def near(a, b, tol=1e-6):
    return a is not None and abs(a - b) <= tol * max(abs(b), 1e-300)


def r1():
    print("[R-1] 재질의 E · nu · 밀도 — 지수 글자를 뺀 꼴")
    for f in FORMS:
        bad = []
        for kw in ("*MAT_ELASTIC", "*MAT_024", "*MAT_RIGID"):
            for e, want in (("2.1+5", 2.1e5), ("2.1000+5", 2.1e5), ("2.1D+05", 2.1e5), ("+2.1+05", 2.1e5), ("21.-1", 2.1)):
                p, _ = meta(solid(f, mat=(kw, "7.85-9", e, "3.0-1")))
                m = (p.get("material") or {}).get("kfile") or {}
                if not (near(m.get("E"), want) and near(m.get("nu"), 0.3) and near(m.get("rho"), 7.85e-9) and near(p.get("mass"), 7.85e-9)):
                    bad.append((kw, e, m, p.get("mass")))
        check("%s — 재질 셋 × 다섯 꼴의 E · nu · 밀도 · 질량" % f.name, not bad, bad[:3])


def r2():
    print("[R-2] 절점 좌표 — `1.0+1` 은 10 이다")
    for f in FORMS:
        for what, tail in (("", ()), (" · TC/RC", (0, 0))):
            rc, n, box, log = info(solid(f, txt=lambda v: "1.0+1" if v else "0.0", tail=tail))
            check("%s%s — 상자가 (0,0,0) ~ (10,10,10)" % (f.name, what), rc == 0 and n == 8 and box == [(0, 0, 0), (10, 10, 10)], (rc, n, box))
    for f in (FORMS[0], FORMS[2], FORMS[3]):
        full = lambda v, w=f.rw: ("-%%.%df+01" % (w - 6)) % 1.0 if v else ("%%%d.%dE" % (w, w - 9)) % 0.0
        rc, n, box, log = info(solid(f, txt=full, tail=(0, 0)))
        check("%s — 칸을 꽉 채워 부호로 붙은 `-1.000…+01` 줄은 칸대로" % f.name, rc == 0 and n == 8 and box == [(-10, -10, -10), (0, 0, 0)], (rc, n, box, full(1)))


def r3():
    print("[R-3] 빈 좌표 칸은 0 이다(Vol_I 35-2)")
    blank = lambda v: "1.0" if v else ""
    want = meta(solid())[0]
    cases = [("쉼표", solid(FORMS[1], blank)), ("쉼표 · TC/RC", solid(FORMS[1], blank, tail=(0, 0))),
             ("쉼표 뒤 빈칸", solid(FORMS[1], blank, line=lambda i, p, t: ", ".join(map(str, (i, *p, *t))))),
             ("고정 칸", solid(FIX, blank)), ("고정 칸 · TC/RC", solid(FIX, blank, tail=(0, 0))), ("고정 칸 · 줄 끝을 잘라 냄", solid(FIX, blank, rstrip=True))]
    cases += [("%s · %s" % (f.name, what), solid(f, blank, tail=t, rstrip=r)) for f in FORMS[2:] for what, t, r in (("TC/RC", (0, 0), False), ("줄 끝을 잘라 냄", (), True))]
    for name, text in cases:
        rc, n, box, log = info(text, "--strict")
        p = meta(text)[0]
        check("%s — 절점 8 · 상자 · 부피 1 · 질량이 0 을 적은 덱과 같다" % name, rc == 0 and n == 8 and box == [(0, 0, 0), (1, 1, 1)]
              and all(p.get(k) == want.get(k) and p.get(k) is not None for k in ("bbox_min", "bbox_max", "volume", "mass")), (rc, n, box, p.get("volume"), p.get("mass")))
    # 칸에 맞춰 쓰지 않은 줄은 예전처럼 낱말 차례다 — 8 칸 덱에 번호 10 칸 · 좌표 20 칸 · 빈칸 하나로 띄운 줄
    for name, line in (("번호 10 칸 · 좌표 20 칸", lambda i, p, t: "%10d%20s%20s%20s" % (i, *p)), ("빈칸 하나", lambda i, p, t: " ".join(map(str, (i, *p, *t)))),
                       ("번호 뒤 쉼표 · 좌표는 빈칸", lambda i, p, t: "%d, %s %s %s" % (i, *p))):
        for tail in ((), (0, 0)):
            rc, n, box, log = info(solid(FIX, line=line, tail=tail))
            check("칸에 맞춰 쓰지 않은 줄(%s%s)은 낱말 차례 그대로" % (name, " · TC/RC" if tail else ""), rc == 0 and n == 8 and box == [(0, 0, 0), (1, 1, 1)], (rc, n, box))


SHELL = """*KEYWORD
*NODE
       1             0.0             0.0             0.0
       2             2.0             0.0             0.0
       3             2.0             1.0             0.0
       4             0.0             1.0             0.0
*PART
p
         1         1         1
*SECTION_SHELL
         1         2
%s
*MAT_ELASTIC
         1   7.85E-9    2.1E+5       0.3
%s
*CONTACT_AUTOMATIC_SINGLE_SURFACE
         0         0         0         0         0         0         0         0
%s
         0         0         0         0         0         0         0         0
*END
"""


def r4():
    print("[R-4] 실수 하나가 아닌 글 — 섹션 두께는 앞머리만 수다(예전 그대로) · 재질의 E 는 읽지 않는다")
    for text, want in (("12-34", 12.0), ("1-2", 1.0), ("1.0-2.5", 1.0), ("2.1+5x", 2.1), ("1.0E0-2.0", 1.0), ("5.+1234", 5.0)):
        p, _ = meta(SHELL % ("%10s" % text * 4, "*ELEMENT_SHELL\n       1       1       1       2       3       4", "%10s" % "0.3"))
        check("두께 칸의 `%s` 는 %g" % (text, want), near(p.get("thickness"), want), p.get("thickness"))
        p, _ = meta(solid(mat=("*MAT_ELASTIC", "7.85E-9", text, "0.3")))
        k = (p.get("material") or {}).get("kfile") or {}
        check("E 칸의 `%s` 는 수가 아니다 — 앞머리를 E 로 보이지 않는다" % text, k.get("rho") == 7.85e-9 and "E" not in k, k)


def r5():
    print("[R-5] 셸 두께 · 요소 두께 · 접촉 FS")
    got = {}
    for name, t, thic, fs in (("E 로", "2.0E-1", "4.0E-1", "3.0E-1"), ("뺀 꼴", "2.0-1", "4.0-1", "3.0-1")):
        plain = SHELL % ("%10s%10s%10s%10s" % (t, t, t, t), "*ELEMENT_SHELL\n       1       1       1       2       3       4", "%10s" % fs)
        thick = SHELL % ("%10s%10s%10s%10s" % (t, t, t, t), "*ELEMENT_SHELL_THICKNESS\n       1       1       1       2       3       4\n" + ("%16s" % thic) * 4, "%10s" % fs)
        a, b = meta(plain), meta(thick)
        a[1].get("modeling_recipe", {}).pop("deck_sha256", None)
        got[name] = (a[0].get("thickness"), a[0].get("mass"), b[0].get("mass"), [c.get("fs") for c in a[1]["connectivity"]["single_surface"]], json.dumps(a[1], sort_keys=True))
    want = (0.2, 2 * 0.2 * 7.85e-9, 2 * 0.4 * 7.85e-9)
    check("섹션 두께 · 섹션 두께의 질량 · 요소 두께의 질량", all(near(x, y) for x, y in zip(got["뺀 꼴"][:3], want)), got)
    check("접촉 FS 는 0.3", got["뺀 꼴"][3] == [0.3], got)
    check("E 를 쓴 덱과 모든 칸이 같다", got["뺀 꼴"] == got["E 로"], got)


def stack(node, apart=False):
    """z 로 쌓은 육면체 둘(파트 1 · 2 — apart 면 0.2 떨어져 절점을 나눠 갖지 않는다) 옆에 고아 절점 하나."""
    pts = [(x, y, z) for z in ((0, 1, 1.2, 2.2) if apart else (0, 1, 2)) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
    L = ["*KEYWORD", "*NODE"] + [node(i, p) for i, p in enumerate(pts, 1)] + [node(50, (1, 0, 5))]
    for p in (1, 2):
        L += ["*PART", "p%d" % p, "%10d%10d%10d" % (p, p, p), "*SECTION_SOLID", "%10d%10d" % (p, 1), "*MAT_ELASTIC", "%10d%10s%10s%10s" % (p, "7.85E-9", "2.1E+5", "0.3")]
    L += ["*ELEMENT_SOLID"] + ["".join("%8d" % v for v in (e, e, *((8 if apart else 4) * (e - 1) + k for k in range(1, 9)))) for e in (1, 2)]
    return "\n".join(L + ["*END", ""])


# 같은 절점을 적는 꼴 — 첫째가 기준이고 나머지는 모두 LS-DYNA 가 같은 값으로 읽는다
NODE_FORMS = {
    "고정 칸": lambda n, p: FIX.node(n, ["%.1f" % c for c in p]),
    "쉼표": lambda n, p: ",".join([str(n)] + ["%.1f" % c for c in p]),
    "쉼표 · 빈 칸": lambda n, p: ",".join([str(n)] + ["%.1f" % c if c else "" for c in p]),
    "빈 칸 · TC/RC": lambda n, p: FIX.node(n, ["%.1f" % c if c else "" for c in p], (0, 0)),
    "지수 글자를 뺀 꼴": lambda n, p: FIX.node(n, ["%.1f-1" % (c * 10) for c in p]),
}


def coords(text):
    """산출 덱의 절점(번호 → 좌표) — 한 줄을 여섯 칸으로 읽는다(쉼표 · 고정 칸)."""
    out, on = {}, False
    for ln in (text or "").splitlines():
        if ln.startswith("*"):
            on = ln.split()[0].upper() == "*NODE"
        elif on and ln.strip() and not ln.startswith("$"):
            c = [x.strip() for x in (ln.split(",") if "," in ln else [ln[:8]] + [ln[8 + 16 * k:24 + 16 * k] for k in range(3)])] + ["", "", ""]
            num = lambda t: float(re.sub(r"(?<=[\d.])([+-]\d+)$", r"E\1", t)) if t else 0.0
            out[int(c[0])] = tuple(round(num(v), 6) for v in c[1:4])
    return out


def elements(text):
    out, on = [], False
    for ln in (text or "").splitlines():
        if ln.startswith("*"):
            on = ln.startswith("*ELEMENT_SOLID")
        elif on and ln.strip() and not ln.startswith("$"):
            out.append(tuple(int(ln[k:k + 8]) for k in range(0, len(ln.rstrip()), 8)))
    return sorted(out)


CNRB = """*CONSTRAINED_NODAL_RIGID_BODY
       900         0       700
*SET_NODE_LIST
       700
         5         6         7         8         9        10        11        12
"""


def r6():
    print("[R-6] 절점 줄을 읽는 다른 op — 꼴이 달라도 같은 산출")
    jobs = {
        "cleanup-nodes": ("model: in.k\noutput: out.k\nmode: safe\n", None),
        "extract-parts": ("model: in.k\noutput: out.k\nparts: [2]\n", None),
        "merge": ("model: in.k\noutput: out.k\ndirection: z\nmerge:\n  - pids: [1, 2]\n", None),
        "cnrb2solid": ("model: in.k\noutput: out.k\n", CNRB),
        "cnrb2spring": ("model: in.k\noutput: out.k\naxis: z\n", CNRB),
    }
    for op, (yaml, extra) in jobs.items():
        got = {}
        for name, node in NODE_FORMS.items():
            if op == "cnrb2spring" and name.startswith("쉼표"):     # 쉼표 카드가 든 덱은 rc 1 로 거절한다(고정 칸만 읽는 op)
                continue
            with Dir() as w:
                w.write("in.k", stack(node, apart=bool(extra)).replace("*END\n", (extra or "") + "*END\n"))
                w.write("c.yaml", yaml)
                rc, log = w.run(op, "c.yaml")
                o = w.read("out.k")
                got[name] = (rc, coords(o), elements(o), [ln for ln in log.splitlines() if "ERROR" in ln][:2])
        base = got["고정 칸"]
        check("%s — 기준 덱이 돈다" % op, base[0] == 0 and base[1], base)
        bad = [(k, v[0], v[3], sorted(set(base[1].items()) ^ set(v[1].items()))[:4]) for k, v in got.items() if v[:3] != base[:3]]
        check("★%s — 절점을 적은 꼴 %d 가지의 산출(절점 · 요소)이 같다" % (op, len(got)), not bad, bad)


def main():
    global BIN
    if len(sys.argv) < 2 or not os.path.exists(sys.argv[1]):
        print(__doc__)
        return 2
    BIN = os.path.abspath(sys.argv[1])
    for part in (r1, r2, r3, r4, r5, r6):
        part()
    print()
    if FAILS:
        print("FAIL %d" % len(FAILS))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
