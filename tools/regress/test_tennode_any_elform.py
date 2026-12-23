#!/usr/bin/env python3
# 절점이 열 개인 솔리드 카드를 섹션 ELFORM 이 무엇이든(없어도) 사면체로 읽는지 — ELFORM 16 덱과 같은 답을 내는지로 잰다
"""**10 절점 카드와 ELFORM** (2026-12-23).

왜 이 시험이 있나.

  Vol_I 163600-163860 — `*ELEMENT_SOLID` 의 두 줄 꼴은 절점 카드가 N1 ~ N10 한 장이고, 절점이 8 개 이하인 요소는 N9 · N10 을 비운다. 20 개 이상이면 절점
  줄이 더 온다. 열 칸이 다 찬 한 장은 10 절점 사면체뿐이다. 예전 리더는 섹션이 ELFORM 16 · 17 일 때만 그렇게 읽고, 10 · 13 · 1 이거나 섹션이 없는 덱은
  앞 여덟 칸을 육면체로 읽었다 — 음의 야코비안, 몸 안의 면이 겉면이 되고, split · refine · hex20 이 사면체를 육면체로 쪼갠 덱을 rc 0 으로 냈다.

  신탁은 섹션만 ELFORM 16 으로 적은 같은 덱이다.

usage: test_tennode_any_elform.py <KooRemapper 바이너리>
"""
import itertools
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]
TETS = ((0, 1, 2, 6), (0, 2, 3, 6), (0, 3, 7, 6), (0, 7, 4, 6), (0, 4, 5, 6), (0, 5, 1, 6))
MIDS = ((0, 1), (1, 2), (2, 0), (1, 3), (2, 3), (0, 3))       # N5 ~ N10
HEX_EDGES = ((0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7))


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:600]))


def deck(ef, kind="ten", w=8, comma=False, ortho=False, n=2):
    """n 칸 정육면체 — kind ten(칸마다 10 절점 사면체 여섯) · eight(두 줄 꼴 육면체 · N9 N10 은 0) · blank(그 두 칸이 빈다) · twenty(20 절점 육면체)"""
    ids, rows, els, e = {}, [], [], 0
    fmt = "%*d%*.9e%*.9e%*.9e"
    fw = 20 if w == 20 else 16

    def node(p):
        if p not in ids:
            ids[p] = len(ids) + 1
            rows.append(fmt % (w, ids[p], fw, p[0], fw, p[1], fw, p[2]))
        return ids[p]

    line = (lambda v: ",".join(str(x) for x in v)) if comma else (lambda v: "".join("%*d" % (w, x) for x in v))
    for z, y, x in itertools.product(range(n), repeat=3):
        q = [(float(x + a), float(y + b), float(z + c)) for c in (0, 1) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]
        mid = lambda a, b: node(tuple((s + t) / 2 for s, t in zip(a, b)))
        for t in TETS if kind == "ten" else (range(8),):
            e += 1
            p = [q[i] for i in t]
            c = [node(v) for v in p]
            if kind == "ten":
                cards = [c + [mid(p[a], p[b]) for a, b in MIDS]]
            elif kind == "twenty":
                c += [mid(p[a], p[b]) for a, b in HEX_EDGES]
                cards = [c[:10], c[10:]]
            else:
                cards = [c + ([0, 0] if kind == "eight" else [])]
            els += [line((e, 1))] + [line(v) for v in cards]
            if ortho:
                els += ["%16.1f%16.1f%16.1f" % (1, 0, 0), "%16.1f%16.1f%16.1f" % (0, 1, 0)]
    f = 20 if w == 20 else 10
    o = ["*KEYWORD LONG=Y" if w == 20 else "*KEYWORD", "*NODE"] + rows + ["*ELEMENT_SOLID" + ("_ORTHO" if ortho else "")] + els + ["*PART", "p", "%*d%*d%*d" % (f, 1, f, 1, f, 1)]
    if ef is not None:
        o += ["*SECTION_SOLID", "%*d%*d" % (f, 1, f, ef)]
    return "\n".join(o + ["*MAT_ELASTIC", "%*d%*s%*s%*s" % (f, 1, f, "7.85e-9", f, "2.1e5", f, "0.3"), "*END"]) + "\n"


def body(path):
    """산출의 카드(섹션 줄만 뺀다)"""
    if not os.path.exists(path):
        return None
    out, kw = [], ""
    for l in open(path):
        if l[:1] == "*":
            kw = l.split()[0]
        if l[:1] != "$" and not kw.startswith("*SECTION_SOLID"):
            out.append(l)
    return "".join(out)


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="tne_")
    o = os.path.join(d, "o.k")

    def run(text, cmd, yml=None):
        if os.path.exists(o):
            os.remove(o)
        open(os.path.join(d, "m.k"), "w").write(text)
        if yml is not None:
            open(os.path.join(d, "c.yaml"), "w").write(yml)
        p = subprocess.run([b, cmd, "m.k" if yml is None else "c.yaml"], capture_output=True, text=True, timeout=300, cwd=d, encoding="utf-8", errors="replace")
        return p.returncode, p.stdout + p.stderr, body(o)

    def quality(out):
        return re.findall(r"(?:Elements|Min Jacobian|Max Jacobian|Mesh is valid|Negative)[^\n]*", out)

    try:
        print("[A 읽기 — ELFORM 16 덱의 info 와 같다]")
        for ef in (0, 1, 2, 4, 10, 13, 60, None):
            want, got = quality(run(deck(16), "info")[1]), quality(run(deck(ef), "info")[1])
            check("A ELFORM %s — 요소 수 · 야코비안이 같고 가장 작은 것이 1" % ("없음" if ef is None else ef), want and got == want and any("Min" in l and "1.000000" in l for l in got), (want, got))
        for name, kw in (("LONG(20 칸)", dict(w=20)), ("콤마로 적은 줄", dict(comma=True)), ("`_ORTHO`", dict(ortho=True))):
            want, got = quality(run(deck(16, **kw), "info")[1]), quality(run(deck(10, **kw), "info")[1])
            check("A %s 덱도 같다" % name, want and got == want and any("Min" in l and "1.000000" in l for l in got), (want, got))

        print("[B 고친 덱 — 섹션 줄만 다르다]")
        A = "base_model: m.k\noutput: o.k\noperations:\n"
        cases = (("boundary", "boundary", "model: m.k\noutput: o.k\nboundaries:\n  - part: 1\n    dof: fixed\n    direction: [0, 0, -1]\n", 0),
                 ("load", "load", "model: m.k\noutput: o.k\nloads:\n  - part: 1\n    mode: force\n    value: 8.0\n    direction: [0, 0, 1]\n", 0),
                 ("split", "assemble", A + "  - type: split\n    target_pid: 1\n", 0),
                 ("hex20", "assemble", A + "  - type: hex20\n    target_pid: 1\n", 0),
                 ("fillet", "assemble", A + "  - type: fillet\n    target_pid: 1\n    radius: 0.2\n", 0),
                 ("disconnect", "assemble", A + "  - type: disconnect\n    mode: full\n    target_pid: 1\n", 0),
                 ("elform 13", "assemble", A + "  - type: elform\n    target_pid: 1\n    target_elform: 13\n", 0),
                 ("refine", "assemble", A + "  - type: refine\n    target_pid: 1\n    divisions: 2\n", 1))
        for name, cmd, yml, rc in cases:
            want = run(deck(16), cmd, yml)
            for ef in (10, 1) if name in ("disconnect", "elform 13") else (10, 1, None):   # 이 둘은 섹션이 있어야 옮기거나 바꾼다
                got = run(deck(ef), cmd, yml)
                check("B %s · ELFORM %s — rc %d · 산출이 같다" % (name, "없음" if ef is None else ef, rc), want[0] == got[0] == rc and want[2] == got[2] and (rc or got[2]),
                      (want[0], got[0], want[2] and len(want[2]), got[2] and len(got[2]), got[1][-300:]))

        print("[C 10 절점이 아닌 카드는 그대로다]")
        for kind in ("eight", "blank"):
            one = quality(run(deck(1, kind), "info")[1])
            check("C 두 줄 꼴 육면체(%s) — 요소 8 · 야코비안 0.125" % ("N9 · N10 이 0" if kind == "eight" else "두 칸이 비었다"), any("8" in l for l in one if "Elements" in l) and any("Min" in l for l in one) and not any("Negative" in l for l in one), one)
        rc, out, _ = run(deck(23, "twenty"), "info")
        check("C 20 절점 육면체(ELFORM 23) — 음의 야코비안이 없다", rc == 0 and "Negative Jacobian" not in out, out[-400:])
        out = run(deck(None, "twenty", n=1), "info")[1]
        check("C 섹션이 없는 20 절점 카드의 첫 줄을 10 절점 사면체로 단정하지 않는다 — 예전처럼 육면체(detJ 1)로 읽는다", re.search(r"Max Jacobian:\s+1\.000000", out), out[-600:])
    finally:
        shutil.rmtree(d, ignore_errors=True)

    print()
    if FAILS:
        print("FAIL %d (OK %d)" % (len(FAILS), N[0] - len(FAILS)))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % N[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
