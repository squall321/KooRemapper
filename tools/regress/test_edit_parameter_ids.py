#!/usr/bin/env python3
# 덱을 고쳐 쓰는 명령이 `&변수` · `<식>` 으로 적은 절점 · 요소도 고치는지 — 수로 적은 덱과 같은 산출을 낸다
"""리더는 칸의 수만 읽어, 자리나 파트를 `&v` 로 적은 줄을 0 으로 읽고 번호를 `&v` 로 적은 줄을 잃었다. 카탈로그 사례 73 가지에 그 꼴을 넣어 보니 열둘이 rc 0 으로 다른 덱을 냈다
(refine · split · disconnect · merge · bend · squeeze · stackwrap · cnrb2spring · cleanup-nodes · pressmap · cclip · extract-surface · 2026-12-28). 이제 리더와 줄을 값으로 읽고, 고치지
않은 줄은 쓸 때 덱의 글자(`&v`)로 되돌린다 — 게시 판이 맞게 내던 덱(재질만 바꾸는 op 등)은 그대로다.

usage: test_edit_parameter_ids.py <KooRemapper 바이너리>
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import FMTS, STEEL, Case, Deck, Grid, deck, rows  # noqa: E402

MAT = "{0}material_card: |\n{0}  *MAT_ELASTIC\n{0}       @MID@   1.0E-09    5000.0       0.3\n"
A = "assemble"
OPS = {   # 이름 → (명령, 설정, &v 가 남나 — 그 줄을 고치지 않는 op)
    "refine": (A, "  - type: refine\n    ratio: 2\n    target_pid: 2\n", False),
    "split": (A, "  - type: split\n    direction: z\n    divisions: 2\n    target_pid: 2\n", False),
    "disconnect": (A, "  - type: disconnect\n    mode: czm\n    target_pid: 0\n", False),
    "merge": (A, "  - type: merge\n    pids: [1, 2]\n    direction: z\n    method: voigt\n    pid_refs: warn\n", False),
    "restack": (A, "  - type: restack\n    target_pid: 2\n    direction: z\n    pid_refs: warn\n    layers:\n      - thickness: 0.5\n" + MAT.format(" " * 8) + "      - thickness: 0.5\n" + MAT.format(" " * 8), False),
    "extract_surface": (A, "  - type: extract_surface\n    target_pid: 2\n    thickness: 0.1\n", True),
    "offset": (A, "  - type: offset\n    source_pid: 2\n    offset_direction: +z\n    thickness: 0.5\n    num_layers: 1\n" + MAT.format(" " * 4), True),
    "strip": (A, "  - type: strip\n    keywords: [\"*SET_NODE_LIST\"]\n", True),
    "cleanup-nodes": ("cleanup-nodes", "model: d.k\noutput: out.k\nmode: safe\n", True),
}
SPOTS = {"자리": ("n", 3), "절점 번호": ("n", 0), "요소의 파트": ("e", 1), "요소 번호": ("e", 0), "요소의 절점": ("e", 4)}


def model(fmt, spot=None, text=None):
    """두 층 판(파트 1 · 2) + 쓰지 않는 절점 하나. spot 의 칸을 text 로 적는다 → (덱, 그 칸의 값)"""
    g = Grid()
    E = [[i + 3 * j + 9 * k + 1, k + 1] + g.hexa(i, j, k) for k in range(2) for j in range(3) for i in range(3)]
    N = [[n] + [float(c) for c in p] for n, p in g.pts] + [[len(g.pts) + 1, 9.0, 9.0, 9.0]]
    was = None
    if spot:
        t, c = SPOTS[spot]
        row = next(r for r in N if r[1:] == [1.0, 1.0, 2.0]) if t == "n" else E[13]
        was, row[c] = row[c], text
    ew, _, _ = FMTS[fmt]
    cards = sum((["*PART", "p%d" % p, ("c", p, p, 1)] for p in (1, 2)), []) + sum((["*SECTION_SOLID", ("c", p, 1)] for p in (1, 2)), []) + STEEL
    head = deck(cards + ["*SET_NODE_LIST", ("c", 5), ("c", 1, 2)], [], fmt).splitlines()
    head = [l for l in head if l not in ("*NODE", "*END")]
    fw = 20 if ew == 20 else 16
    out = head + ["*ELEMENT_SOLID"] + [",".join(map(str, r)) if not ew else "".join("%*s" % (ew, v) for v in r) for r in E]
    out += ["*NODE"] + [",".join(map(str, r)) if not ew else "%*s" % (ew, r[0]) + "".join("%*s" % (fw, v) for v in r[1:]) for r in N]
    return out, was


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    t = Case(sys.argv[1], "edit_par")

    def run(cmd, y):
        """(rc, 화면 글, 산출의 글이나 None) — 산출에 `&v` 가 남을 수 있어 Deck 으로 바로 읽지 않는다"""
        if os.path.exists(t.path("out.k")):
            os.remove(t.path("out.k"))
        t.put("a.yaml", y if cmd != A else "base_model: d.k\noutput: out\noperations:\n" + y)
        rc, log = t.run(cmd, "a.yaml")
        return rc, log, open(t.path("out.k"), encoding="utf-8").read() if os.path.exists(t.path("out.k")) else None

    def go(name, L, fmt, was, inc=False):
        w = 20 if fmt == "LONG" else 10
        par = ["*PARAMETER", "%-*s%*s" % (w, "R v" if isinstance(was, float) else "I v", w, was)]
        t.put("inc.k", "\n".join(["*KEYWORD", "*PARAMETER", "%-10s%10s" % (par[1][:3], was), "*END", ""]))
        t.put("d.k", "\n".join(L[:1] + (["*INCLUDE", "inc.k"] if inc else par) + L[1:] + ["*END", ""]))
        cmd, y, _ = OPS[name]
        return run(cmd, y)

    def solved(text, was, fmt):
        """산출의 `&v` 를 값으로 적어 다시 읽는다 — 번호 · 자리 · 파트까지 그대로 견준다"""
        ew = FMTS[fmt][0]
        for w in sorted({ew, 20 if ew == 20 else 16}, reverse=True) if ew else ():
            text = text.replace("%*s" % (w, "&v"), "%*s" % (w, was)).replace("%*s" % (w, "<v+0>"), "%*s" % (w, was))
        text = text.replace("&v", str(was)).replace("<v+0>", str(was))
        t.put("s.k", text)
        s = Deck(t.path("s.k"))
        return ({n: tuple(round(v, 6) + 0.0 for v in p) for n, p in s.nodes.items()}, s.elems, s.parts, s.secs)

    for name, (_, _, keeps) in OPS.items():
        for fmt in FMTS:
            for spot in SPOTS:
                _, was = model(fmt, spot, "&v")
                b = go(name, model(fmt)[0], fmt, was)
                if fmt == "LONG" and b[0] == 1 and "long 포맷 덱" in b[1]:
                    continue                                             # 요소를 더하거나 지우는 op 은 LONG 덱을 거절한다
                if not t.check("%s · %s — 수로 적은 덱(견줄 것 · %s)" % (name, fmt, spot), b[0] == 0 and b[2] is not None, b[1][-400:]):
                    continue
                want = solved(b[2], was, fmt)
                for how, text, inc in (("&변수", "&v", False), ("<식>", "<v+0>", False), ("인클루드에 정의한 &변수", "&v", True)):
                    if (how != "&변수" and fmt != "표준"):
                        continue
                    rc, log, d = go(name, model(fmt, spot, text)[0], fmt, was, inc)
                    ok = rc == 0 and d is not None and solved(d, was, fmt) == want
                    t.check("%s · %s — %s 를 %s 로 적어도 같은 산출" % (name, fmt, spot, how), ok, (rc, log[-300:]))
                    if keeps and ok:
                        t.check("%s · %s — %s: 고치지 않은 줄의 %s 글자는 그대로다" % (name, fmt, spot, how), text in d, [l for l in d.splitlines() if re.match(r"\s*%s\b" % was, l)][:2])
    # 정의를 지우는 strip 이면 값으로 남긴다 — 정의 없는 &v 를 내지 않는다
    L, was = model("표준", "자리", "&v")
    t.put("d.k", "\n".join(L[:1] + ["*PARAMETER", "%-10s%10s" % ("R v", was)] + L[1:] + ["*END", ""]))
    rc, log, d = run(A, "  - type: strip\n    keywords: [\"*PARAMETER\"]\n")
    t.check("strip — *PARAMETER 를 지우면 그 줄은 값으로 남는다", rc == 0 and d is not None and "&v" not in d and re.search(r"(?m)^ +\d+ +1\.0 +1\.0 +2(\.0)? *$", d), (rc, log[-300:], d and [x for x in d.splitlines() if "&v" in x]))
    # CRLF 덱도 글자가 그대로다
    for name in ("strip", "cleanup-nodes"):
        raw = ("\r\n".join(L[:1] + ["*PARAMETER", "%-10s%10s" % ("R v", was)] + L[1:] + ["*END", ""])).encode()
        open(t.path("d.k"), "wb").write(raw)
        rc, _, _ = run(*OPS[name][:2])
        out = open(t.path("out.k"), "rb").read()
        t.check("%s — CRLF 덱의 개행과 &v 가 그대로다" % name, rc == 0 and b"&v" in out and out.count(b"\n") == out.count(b"\r\n"), (rc, out.count(b"\n"), out.count(b"\r\n"), b"&v" in out))
    t.check("임시 덱을 남기지 않는다", not [f for f in os.listdir(t.d) if "kr_tmp" in f], os.listdir(t.d)[:8])
    return t.done()


if __name__ == "__main__":
    sys.exit(main())
