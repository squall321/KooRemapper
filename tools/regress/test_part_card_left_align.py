#!/usr/bin/env python3
# 왼쪽으로 붙여 적은 *PART 카드를 고쳐 적는 op 이 카드 전체를 칸에 맞춰 쓰는지 산출의 카드를 칸 · 낱말 두 가지로 읽어 재는 회귀 시험
"""**왼쪽으로 붙여 적은 파트 카드** (2026-12-26 · 다시 검토 14번).

왜 이 시험이 있나.

  `1         1         1         0         0` 처럼 칸 안에는 들었지만 왼쪽으로 붙여 적은 카드에서 matswap 은 바꾼 칸만 오른쪽으로 붙여 썼다. 새 MID 「2」 바로 뒤에 옛 「0」 이 맞붙어
  `…         20         …` 이 되고, 낱말로 읽는 리더는 MID 를 20 으로 읽었다 — `info --strict` 가 제 산출을 「정의되지 않은 재질」 이라 했다(rc 0 으로 쓴 덱이다).

무엇을 보나(★ 는 옛 바이너리에서 빨갛다) — 표준 · LONG=Y 두 폭에서
  L-1 ★matswap(단독 YAML · assemble · 자리 인자) — 산출의 카드를 칸으로 읽은 값과 낱말로 읽은 값이 같고, 새 번호의 재질 · 섹션이 산출에 있다
  L-2 ★matdb 의 열재질(TMID) · ★match_part 의 새 MID · ale 의 EOS · HG — 같은 자
  L-3 ★산출이 `info --strict` 를 지난다
  L-4 카드 뒤의 `$` 글은 남는다 · 쉼표 카드도 같은 번호를 받는다
  L-5 ★쉼표 카드는 쉼표 카드로 다시 적는다 — 바꾸지 않은 칸 · `$` 글은 바이트 그대로이고, 카드가 HGID 칸 앞에서 끝났고 번들에 *HOURGLASS 가 없으면 칸을 더하지 않는다(2026-12-26 —
      고정 칸으로 다시 적었다)
  L-6 ★matdb(match_part 의 새 MID · 열재질의 TMID) · ale(*PART 와 새 섹션의 카드) · cclip 도 같다(2026-12-28 — cclip · ale · 열재질은 고정 칸으로 다시 적었고, matdb 의
      새 MID 는 `$` 뒤의 글을 잃었다)
  R-1 ★리더 — 왼쪽 · 오른쪽이 섞인 카드(전에 나간 산출의 꼴)와 가운데 칸이 빈 카드를 칸으로 읽는다(`info --strict` rc 0)

usage: test_part_card_left_align.py <KooRemapper 바이너리>
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import STEEL, Case, Grid, deck, rows  # noqa: E402

BUNDLE = """*PARAMETER
I HGID1            1I MID1             1
I SECID1           1I PID1             1
*HOURGLASS
    &HGID1         6    0.0777
*MAT_ELASTIC_TITLE
new_mat
     &MID1   2.7E-09   77777.0      0.33
*SECTION_SOLID
   &SECID1         2
*PART
new_part
     &PID1   &SECID1     &MID1         0    &HGID1
*END
"""


def body(fmt, card, more=()):
    """두 상자 — 파트 1 의 카드 글을 그대로 받고 파트 2 는 보통 꼴"""
    g, els = Grid(), []
    for i in range(2):
        els += rows(i + 1, i + 1, g.hexa(0, 0, 3 * i), fmt == "LONG")
    return deck(["*PART", "p1", card, "*PART", "p2", ("c", 2, 1, 1, 0, 0), "*SECTION_SOLID", ("c", 1, 1)] + STEEL + ["*HOURGLASS", ("c", 7, 4, "0.05")] + list(more) +
                ["*ELEMENT_SOLID"] + els, g, fmt)


def part(text, title):
    L = text.split("\n")
    i = next(k for k, l in enumerate(L) if l.strip() == title) + 1
    while L[i].startswith("$"):
        i += 1
    return L[i]


def num(v):
    return int(float(v or 0))


def ids(text, kw, w):
    """그 키워드로 시작하는 블록의 첫 카드 번호들(_TITLE 은 제목 뒤) — 산출의 블록은 묶음이 하나다"""
    out, L = set(), [l for l in text.split("\n") if not l.startswith("$")]
    for i, l in enumerate(L):
        if l.startswith(kw):
            c = L[i + 1 + ("_TITLE" in l.split()[0])]
            out.add(num(c.split(",")[0] if "," in c else c[:w]))
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    c = Case(sys.argv[1], "left_part")
    c.put("b.k", BUNDLE)
    OPS = {
        "matswap · 단독": ("c.yaml", "model: m.k\noutput: o.k\nswaps:\n  - bundle: b.k\n    pid: 1\n", ("matswap", "c.yaml")),
        "matswap · assemble": ("c.yaml", "base_model: m.k\noutput: o\noperations:\n  - type: matswap\n    bundle: b.k\n    pid: 1\n", ("assemble", "c.yaml")),
        "matswap · 자리 인자": ("c.yaml", "", ("matswap", "m.k", "b.k", "1", "o.k")),
        "matdb · 열재질": ("c.yaml", "model: m.k\noutput: o.k\nmat_type: MAT_ELASTIC\nthermal: true\nmaterials:\n  - match_part: p1\n    match: Glass\n", ("matdb", "c.yaml")),
        "matdb · match_part 의 새 MID": ("c.yaml", "model: m.k\noutput: o.k\nmat_type: MAT_ELASTIC\nmaterials:\n  - match_part: p1\n    match: Glass\n", ("matdb", "c.yaml")),
        "ale": ("c.yaml", "model: m.k\noutput: o.k\nale_parts:\n  - pid: 1\n    material: air\n", ("ale", "c.yaml")),
    }

    def go(op, text):
        for f in ("o.k",):
            if os.path.exists(c.path(f)):
                os.remove(c.path(f))
        name, y, cmd = OPS[op]
        c.put("m.k", text)
        c.put(name, y)
        rc, log = c.run(*cmd)
        return rc, log, open(c.path("o.k"), encoding="utf-8").read() if os.path.exists(c.path("o.k")) else ""

    for fmt, w in (("표준", 10), ("LONG", 20)):
        left = "".join(str(v).ljust(w) for v in (1, 1, 1, 0, 0)).rstrip()
        right = "".join("%*d" % (w, v) for v in (1, 1, 1, 0, 0))
        for op in OPS:
            rc, log, o = go(op, body(fmt, left))
            ok = c.check("L-1 %s · %s — 산출이 난다" % (op, fmt), rc == 0 and o, log[-500:])
            if not ok:
                continue
            p = part(o, "p1")
            cells = [p[i:i + w].strip() for i in range(0, len(p.rstrip()), w)]
            rc2, log2, o2 = go(op, body(fmt, right))
            want = [num(v) for v in (lambda q: [q[i:i + w].strip() for i in range(0, len(q.rstrip()), w)])(part(o2, "p1"))]
            tag = "L-1" if op.startswith("matswap") else "L-2"
            star = "" if op == "ale" else "★"   # ale 은 옛 바이너리도 맞았다(값이 바뀌는 칸이 서로 떨어져 있다)
            c.check("%s %s%s · %s — 칸으로 읽은 값과 낱말로 읽은 값이 같다" % (tag, star, op, fmt), [x for x in cells if x] == p.split() and " " not in "".join(cells), repr(p))
            c.check("%s %s%s · %s — 오른쪽으로 붙인 덱의 산출과 같은 번호 %s" % (tag, star, op, fmt, want), [num(v) for v in p.split()] == [v for v, t in zip(want, cells) if t] and want[0] == 1, (p, want))
            secs, mats = ids(o, "*SECTION_SOLID", w), {m for k in ("*MAT_ELASTIC", "*MAT_NULL") for m in ids(o, k, w)}
            c.check("%s %s · %s — 카드가 가리키는 섹션 · 재질이 산출에 있다" % (tag, op, fmt), num(cells[1]) in secs and num(cells[2]) in mats, (cells, secs, mats))
            go(op, body(fmt, left))
            rc, log = c.run("info", "o.k", "--strict")
            c.check("L-3 %s%s · %s — 산출이 info --strict 를 지난다" % (star, op, fmt), rc == 0 and "정의되지" not in log, [l for l in log.splitlines() if "정의되지" in l or "ERROR" in l][:4])
        for name, line in (("왼쪽으로 붙인 카드", left + " $ my, part 7"), ("오른쪽으로 붙인 카드", right + " $ my, part 7")):
            rc, log, o = go("matswap · 단독", body(fmt, line))
            p = part(o, "p1")
            c.check("L-4 %s 뒤의 `$` 글이 남는다 · %s" % (name, fmt), rc == 0 and p.endswith("$ my, part 7") and len(p[:p.index("$")].split()) == 5, repr(p))
        rc, log, o = go("matswap · 단독", body(fmt, "1,1,1,0,0"))
        c.check("L-4 쉼표 카드도 오른쪽으로 붙인 덱과 같은 번호다 · %s" % fmt, rc == 0 and part(o, "p1").replace(",", " ").split() == part(go("matswap · 단독", body(fmt, right))[2], "p1").split(), repr(part(o, "p1")))

        want = part(go("matswap · 단독", body(fmt, right))[2], "p1").split()
        for op in [k for k in OPS if k.startswith("matswap")]:
            got = [part(go(op, body(fmt, line))[2], "p1") for line in ("1,1, 1,0,7,,0  $ my, part 7", "1,1,1")]
            c.put("b.k", BUNDLE.replace("I HGID1            1I", "I").replace("*HOURGLASS\n    &HGID1         6    0.0777\n", "").replace("         0    &HGID1", ""))
            got.append(part(go(op, body(fmt, "1,1,1"))[2], "p1"))
            c.put("b.k", BUNDLE)
            say = ["1,%s,%s,0,%s,,0  $ my, part 7" % (want[1], want[2], want[4]), "1,%s,%s,,%s" % (want[1], want[2], want[4]), "1,%s,%s" % (want[1], want[2])]
            c.check("L-5 ★%s · %s — 쉼표 카드는 쉼표 카드로" % (op, fmt), got == say, (got, say))

        # L-6 — 남길 칸은 그대로, 바뀐 칸은 오른쪽으로 붙인 고정 칸 덱의 산출과 같은 값
        at = {"matdb · 열재질": (2, 7), "matdb · match_part 의 새 MID": (2,), "ale": (1, 2, 3, 4)}
        for op, ks in at.items():
            fixed = part(go(op, body(fmt, right))[2], "p1")
            want = [fixed[i:i + w].strip() for i in range(0, len(fixed.rstrip()), w)]
            got, say = [], []
            for line, note in (("1,1, 1,0,7,,0", "  $ my, part 7"), ("1,1,1", "")):
                cells = line.split(",")
                cells += [""] * (max(ks) + 1 - len(cells))
                for k in ks:
                    cells[k] = want[k]
                say.append(",".join(cells) + note)
                got.append(part(go(op, body(fmt, line + note))[2], "p1"))
            c.check("L-6 ★%s · %s — 쉼표 카드는 쉼표 카드로" % (op, fmt), got == say, (got, say))
        o = go("ale", body(fmt, right).replace("*SECTION_SOLID\n" + "%*d%*d" % (w, 1, w, 1), "*SECTION_SOLID\n1,1, 0  $ my, section"))[2]
        c.check("L-6 ★ale 이 베낀 섹션 카드 · %s — 쉼표 카드로" % fmt, "\n2,11, 0  $ my, section" in o, [l for l in o.splitlines() if "my, section" in l])

        mix = "1".ljust(w) + "%*d" % (w, 2) + "%*d" % (w, 2) + "0".ljust(w) + "%*d" % (w, 7)            # 섹션 2 · 재질 2 — 낱말로 읽으면 재질 20
        blank = "%*d" % (w, 1) + "%*d" % (w, 1) + "%*d" % (w, 2) + " " * w + "%*d" % (w, 7)              # EOSID 칸이 비었다
        two = ["*SECTION_SOLID", ("c", 2, 1), "*MAT_ELASTIC", ("c", 2, "7.85e-9", "210000.0", "0.3")]
        for name, line in (("왼쪽 · 오른쪽이 섞인 카드", mix), ("가운데 칸이 빈 카드", blank)):
            c.put("m.k", body(fmt, line, two))
            rc, log = c.run("info", "m.k", "--strict")
            c.check("R-1 %s%s · %s — info --strict 가 칸으로 읽는다" % ("★" if line is mix else "", name, fmt), rc == 0 and "정의되지" not in log, [l for l in log.splitlines() if "정의되지" in l or "ERROR" in l][:4])
    # L-6 cclip — 파트 카드의 섹션 · 재질만 바꾼다
    c.put("b.yaml", "output: board.k\nlx: 3.0\nly: 1.5\nlz: 0.5\nnx: 6\nny: 3\nnz: 1\nrho: 8.36e-9\nE: 131000.0\nnu: 0.3\nmid: 2\nsecid: 2\npid: 2\npart_title: CLIP\n")
    c.run("generate", "box", "b.yaml")
    L = open(c.path("board.k"), encoding="utf-8").read().split("\n")
    i = next(k for k in range(L.index("CLIP") + 1, len(L)) if L[k][:1] != "$")
    got = []
    c.put("c.yaml", "model: m.k\noutput: o\nmode: analytic\nattach: none\nstress_output: embed\ncalibration:\n  point: {deflection: 0.15, force: 1.2}\n  tolerance: 0.05\nclips:\n  - pid: 2\n    overtravel: 0.15\n")
    for line in ("2,2, 2,0,0,,0  $ my, part 7", "2,2,2"):
        c.put("m.k", "\n".join(L[:i] + [line] + L[i + 1:]))
        rc, log = c.run("cclip", "c.yaml")
        got.append(part(open(c.path("o.k"), encoding="utf-8").read(), "CLIP") if rc == 0 else log[-300:])
    c.check("L-6 ★cclip — 쉼표 카드는 쉼표 카드로", got == ["2,3,3,0,0,,0  $ my, part 7", "2,3,3"], got)
    return c.done()


if __name__ == "__main__":
    sys.exit(main())
