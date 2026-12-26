#!/usr/bin/env python3
# database 가 *DATABASE_BINARY_D3DUMP · _RUNRSF · _D3DRLF 의 첫 칸(횟수)을 정수로 적고, 횟수가 아닌 값이면 말하는지 보는 회귀
"""횟수 칸에 든 시간(2026-12-26).

  D3DUMP · RUNRSF 의 첫 칸은 계산 사이클 수, D3DRLF 의 첫 칸은 동적 이완의 수렴 검사 횟수다(Vol_I *DATABASE_BINARY). 이 전 판은 거기에 시간(dt_plot×10 · dt)을 말없이 적었고,
  `dt_dump: 100000` 은 1e+05 로 적었으며, assemble 에는 그 수를 줄 키가 없었다. 기본을 몇으로 할지는 정하지 않았다 — 값은 그대로 두고 말만 한다.
  단독 database 와 assemble 두 길, 표준 · LONG 덱에서 본다.
사용: python3 -B tools/regress/test_database_binary_cycles.py <KooRemapper 바이너리>
"""
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from elem_decks import STEEL, Case, Grid, deck, rows  # noqa: E402

CARDS = ("D3PLOT", "D3DUMP", "RUNRSF", "D3DRLF")


def first(text, card):
    """그 카드의 첫 칸 글(없으면 None)과 이름 줄(주석)"""
    L = text.splitlines()
    i = next((i for i, l in enumerate(L) if l.strip() == "*DATABASE_BINARY_" + card), None)
    if i is None:
        return None, ""
    return next(l for l in L[i + 1:] if l[:1] != "$").split()[0], next((l for l in L[i + 1:i + 3] if l[:2] == "$#"), "")


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    c = Case(sys.argv[1], "dbcyc")
    said = lambda log: [l for l in log.splitlines() if "[WARN]" in l and "횟수" in l]

    def alone(keys, binary=("d3plot", "d3dump", "runrsf", "d3drlf")):
        c.put("s.yaml", "model: m.k\noutput: s.k\ndt: 1.0e-5\n" + keys + "ascii:\n  glstat: true\nbinary:\n" + "".join("  %s: true\n" % b for b in binary))
        if os.path.exists(c.path("s.k")):
            os.remove(c.path("s.k"))
        rc, log = c.run("database", "s.yaml")
        text = open(c.path("s.k")).read() if os.path.exists(c.path("s.k")) else ""
        return rc, {k: first(text, k)[0] for k in CARDS}, said(log), text

    def asm(keys):
        rc, log, d = c.op("m.k", "  - type: database\n    preset: all\n" + "".join("    %s\n" % k for k in keys))
        return rc, {k: first(d.text, k)[0] for k in CARDS} if d else {}, said(log), d.text if d else "", log

    for fmt in ("표준", "LONG"):
        g = Grid()
        base = ["*PART", "a", ("c", 1, 1, 1), "*SECTION_SOLID", ("c", 1, 1)] + STEEL + ["*ELEMENT_SOLID"] + rows(1, 1, g.hexa(0, 0, 0))
        c.put("m.k", deck(base, g, fmt))
        print("[단독 — %s]" % fmt)
        rc, v, w, text = alone("dt_dump: 100000\n", ("d3plot", "d3dump", "runrsf"))
        c.check("★dt_dump: 100000 — 두 카드에 정수로 적고 말이 없다", rc == 0 and v["D3DUMP"] == v["RUNRSF"] == "100000" and not w, (rc, v, w))
        c.check("d3plot 은 그대로 시간이다(dt×10)", v["D3PLOT"] == "0.0001", v)
        c.check("★세 카드의 이름 줄은 cycl 이고 d3plot 은 dt 다", "cycl" in first(alone("")[3], "D3DRLF")[1] and "cycl" in first(text, "D3DUMP")[1] and "cycl" in first(text, "RUNRSF")[1] and "dt" in first(text, "D3PLOT")[1].split(),
                [first(text, k) for k in CARDS])
        for key, want in (("dt_dump: 5000\n", "5000"), ("dt_dump: 1\n", "1")):
            rc, v, w, _ = alone(key, ("d3dump", "runrsf"))
            c.check("%s — 정수 그대로 · 말이 없다" % key.strip(), rc == 0 and v["D3DUMP"] == v["RUNRSF"] == want and not w, (rc, v, w))
        for name, key, want in (("dt_dump 를 안 주면", "", "0.001"), ("dt_dump: 0.5", "dt_dump: 0.5\n", "0.5"), ("dt_dump: 2.5", "dt_dump: 2.5\n", "2.5")):
            rc, v, w, _ = alone(key, ("d3plot", "d3dump", "runrsf"))
            c.check("★%s — 값은 그대로 두고 두 카드와 값을 한 줄로 말한다" % name,
                    rc == 0 and v["D3DUMP"] == v["RUNRSF"] == want and len(w) == 1 and "D3DUMP = %s · RUNRSF = %s" % (want, want) in w[0] and "`dt_dump`" in w[0] and "D3DRLF" not in w[0], (rc, v, w))
        rc, v, w, _ = alone("dt_dump: 5000\n")
        c.check("★D3DRLF 에는 dt_plot 이 들어간다 — 그 카드만 말한다", rc == 0 and v["D3DRLF"] == "0.0001" and len(w) == 1 and "D3DRLF = 0.0001" in w[0] and "D3DUMP" not in w[0], (rc, v, w))
        rc, v, w, _ = alone("dt_plot: 10\n")
        c.check("값이 저절로 정수인 때(dt_plot: 10)는 말이 없다", rc == 0 and v["D3DRLF"] == "10" and v["D3DUMP"] == "100" and not w, (rc, v, w))
        rc, v, w, _ = alone("", ("d3plot", "d3thdt"))
        c.check("그 카드를 넣지 않으면 말이 없다", rc == 0 and v["D3DUMP"] is None and not w, (rc, v, w))

        print("[assemble — %s]" % fmt)
        rc, v, w, text, log = asm(["dt: 1.0e-5", "dt_dump: 5000"])
        c.check("★dt_dump: 5000 — 두 카드에 정수로 적고 말이 없다(모르는 키가 아니다)", rc == 0 and v.get("D3DUMP") == v.get("RUNRSF") == "5000" and not w and "모르는 키" not in log, (rc, v, w, log[-300:]))
        glstat = next((l.split()[0] for l in text.split("*DATABASE_GLSTAT", 1)[-1].splitlines()[1:] if l[:1] != "$"), "")
        c.check("dt_dump 는 다른 카드의 간격을 바꾸지 않는다", glstat == "1e-05" and v.get("D3PLOT") == "0.0001", (glstat, v))
        for keys, want in ((["dt: 1.0e-5"], "1e-05"), (["dt: 1.0e-5", "dt_dump: 2.5"], "2.5")):
            rc, v, w, _, _ = asm(keys)
            c.check("★%s — 값은 그대로 두고 두 카드와 값을 한 줄로 말한다" % " · ".join(keys), rc == 0 and v.get("D3DUMP") == v.get("RUNRSF") == want and len(w) == 1 and "D3DUMP = %s · RUNRSF = %s" % (want, want) in w[0], (rc, v, w))
        rc, v, w, _, _ = asm(["dt: 100000"])
        c.check("★dt: 100000 — 예전처럼 dt 가 들어가되 정수로 적는다", rc == 0 and v.get("D3DUMP") == v.get("RUNRSF") == "100000" and not w, (rc, v, w))

        c.put("m.k", deck(["*DATABASE_BINARY_D3DUMP", ("c", "0.02"), "*DATABASE_BINARY_RUNRSF", ("c", "0.02")] + base, g, fmt))
        r1, r2 = alone("", ("d3plot", "d3dump", "runrsf")), asm(["dt: 1.0e-5"])
        c.check("덱에 이미 있는 카드는 고치지 않고 그 카드에 대해 말하지 않는다(두 길)", r1[0] == r2[0] == 0 and r1[1]["D3DUMP"] == r2[1].get("D3DUMP") == "0.02" and not r1[2] and not r2[2], (r1[:3], r2[:3]))
    return c.done()


if __name__ == "__main__":
    sys.exit(main())
