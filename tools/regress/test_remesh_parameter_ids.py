#!/usr/bin/env python3
# tetremesh · meshfix 가 `&변수` · `<식>` 으로 적은 절점 · 요소도 읽는지 — 수로 적은 덱과 같은 메시를 낸다
"""두 op 은 덱을 `KFileReader` 로 읽어 메시를 다시 쓴다. 그 리더는 칸의 수만 읽어 번호를 `&n` 으로 적은 *NODE 줄을 담지 않고, 요소의 번호 · 파트 · 절점과 자리를 0 으로 읽었다 —
tetremesh 는 절점이 빠지거나 번호가 0 인 덱을, meshfix 는 옛 사면체가 남은 덱을 rc 0 으로 냈다. 이제 값으로 적은 사본을 읽는다. 값을 정할 수 없으면 rc 1 이다.
지우는 절점 · 요소를 `&n` · `<식>` 으로 가리키는 세트 · 이력도 수로 적은 덱과 같은 판정을 받는다 — meshfix 는 절점 세트가 지운 절점을 가리킨 채 rc 0 이었다.

usage: test_remesh_parameter_ids.py <KooRemapper 바이너리>   (meshfix 는 gmsh 가 있을 때만)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import FMTS, Case, Deck, deck  # noqa: E402

REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
NODES = [(1, (1, 0, 0)), (2, (-1, 0, 0)), (3, (0, 1, 0)), (4, (0, -1, 0)), (5, (0, 0, 1.5)), (6, (0, 0, -1.5)), (7, (4, 0, 0)), (8, (5, 0, 0)), (9, (4, 1, 0)), (10, (4, 0, 1))]
TETS = [(1, 1, 6, 5, 1, 3), (2, 1, 6, 5, 3, 2), (3, 1, 6, 5, 2, 4), (4, 1, 6, 5, 4, 1), (5, 2, 7, 8, 9, 10)]
YAML = {"tetremesh": "backend: localimprove\nquality:\n  min_jacobian: 0.3\n", "meshfix": "pid: 1\nlc_target: 0.8\n"}
# 이름 → (어느 표, 몇째 줄, 몇째 칸) — 요소 줄의 칸은 EID · PID · N1 …
SPOTS = {"절점 번호": ("n", 4, 0), "절점의 자리": ("n", 4, 3), "요소 번호": ("e", 1, 0), "요소의 파트": ("e", 1, 1), "요소의 절점": ("e", 1, 3),
         "다른 파트의 요소 번호": ("e", 4, 0), "다른 파트의 절점 번호": ("n", 9, 0)}
FORMS = {"&변수": "&v", "<식>": "<v+0>"}


def param(value, fmt, kw="*PARAMETER"):
    w = 20 if fmt == "LONG" else 10
    return [kw, ("%-" + str(w) + "s%" + str(w) + "s") % (("R v" if isinstance(value, float) else "I v"), value)]


def lines(fmt, spot=None, text=None):
    """덱의 줄 — spot 의 칸을 text 로 적는다. 바꾼 칸의 값도 준다"""
    ew, _, _ = FMTS[fmt]
    n = [[a, *map(float, p)] for a, p in NODES]
    e = [[a, p, *ns] + [ns[3]] * 4 for a, p, *ns in TETS]
    was = None
    if spot:
        t, i, c = spot
        row = (n if t == "n" else e)[i]
        was, row[c] = row[c], text
    fw = 20 if ew == 20 else 16
    out = [FMTS[fmt][2], "*NODE"]
    out += [",".join(map(str, r)) if not ew else "%*s" % (ew, r[0]) + "".join("%*s" % (fw, v) for v in r[1:]) for r in n]
    out.append("*ELEMENT_SOLID")
    out += [",".join(map(str, r)) if not ew else "".join("%*s" % (ew, v) for v in r) for r in e]
    tail = deck(["*PART", "a", ("c", 1, 1, 1), "*PART", "b", ("c", 2, 1, 1), "*SECTION_SOLID", ("c", 1, 13), "*MAT_ELASTIC", ("c", 1, "7.85e-9", "210000.0", "0.3")], [], fmt)
    return out + [l for l in tail.splitlines()[1:] if l not in ("*NODE", "*END")], was


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    t = Case(sys.argv[1], "remesh_par")
    gmsh = os.environ.get("KOOREMAPPER_GMSH") or os.path.join(REPO, "dist", "gmsh", "gmsh")
    ops = ["tetremesh", "meshfix"]
    if os.path.exists(gmsh):
        os.environ["KOOREMAPPER_GMSH"] = gmsh
    else:
        ops.pop()
        print("[meshfix] SKIP — gmsh 실행 파일이 없다(KOOREMAPPER_GMSH · dist/gmsh/gmsh)")

    def go(op, name, L, inc=None):
        t.put(name + ".k", "\n".join(L + ["*END", ""]))
        if inc:
            t.put("inc.k", "\n".join(["*KEYWORD"] + inc + ["*END", ""]))
        t.put(name + ".yaml", "model: %s.k\noutput: o_%s.k\n%s" % (name, name, YAML[op]))
        rc, log = t.run(op, name + ".yaml")
        out = t.path("o_" + name + ".k")
        d = Deck(out) if rc == 0 and os.path.exists(out) else None
        return rc, log, d and (d.nodes, d.elems), os.path.exists(out)

    q = 0
    for op in ops:
        for fmt in FMTS:
            if op == "meshfix" and fmt == "LONG":
                continue                                             # 이 op 은 long 덱을 거절한다(다른 까닭)
            base = go(op, "base%s%d" % (op, q), lines(fmt)[0])
            q += 1
            t.check("%s · %s — 수로 적은 덱(견줄 것)" % (op, fmt), base[0] == 0 and base[2] and len(base[2][1]) > 4, base[1][-300:])
            if not base[2]:
                continue
            for spot, at in SPOTS.items():
                for form, text in FORMS.items():
                    L, was = lines(fmt, at, text)
                    q += 1
                    rc, log, got, _ = go(op, "d%d" % q, L[:1] + param(was, fmt) + L[1:])
                    t.check("%s · %s — %s %s 도 같은 메시" % (op, fmt, spot, form), rc == 0 and got == base[2],
                            (log[-200:], got and sorted(set(base[2][1]) ^ set(got[1]))[:8], got and sorted(set(base[2][0]) ^ set(got[0]))[:8]))
        base = go(op, "ref" + op, lines("표준")[0])
        at = SPOTS["절점 번호"]
        for label, build in (("정의가 뒤에", lambda L, v: (L + param(v, "표준"), None)), ("정의가 인클루드에", lambda L, v: (L[:1] + ["*INCLUDE", "inc.k"] + L[1:], param(v, "표준")))):
            L, was = lines("표준", at, "&v")
            q += 1
            rc, log, got, _ = go(op, "d%d" % q, *build(L, was))
            t.check("%s — %s 있어도 같은 메시" % (op, label), rc == 0 and got == base[2], log[-300:])
        if op == "tetremesh":                                        # 메시가 인클루드에 있으면 펼친 덱에서 푼다
            L, was = lines("표준", at, "&v")
            t.put("mesh.k", "\n".join(L + ["*END", ""]))
            t.put("fl.k", "\n".join(["*KEYWORD", *param(was, "표준"), "*INCLUDE", "mesh.k", "*END", ""]))
            t.put("fl.yaml", "model: fl.k\noutput: o_fl.k\nflatten_includes: true\n" + YAML[op])
            rc, log = t.run(op, "fl.yaml")
            d = Deck(t.path("o_fl.k")) if rc == 0 else None
            t.check("%s — flatten_includes 로 펼친 덱도 같은 메시" % op, d and (d.nodes, d.elems) == base[2], log[-300:])
        for label, defs in (("정의가 없으면", []), ("정의마다 값이 다르면", param(5, "표준") + param(6, "표준"))):
            L, _ = lines("표준", at, "&v")
            q += 1
            rc, log, _, made = go(op, "d%d" % q, L[:1] + defs + L[1:])
            t.check("%s — %s 거절하고 까닭을 말한다" % (op, label), rc == 1 and not made and "값을 정할 수 없다" in log, (rc, log[-300:]))
        # 지우는 절점 · 요소를 가리키는 카드도 값으로 본다 — 수로 적은 덱과 같은 종료 코드 · 같은 말 · 같은 산출(2026-12-28)
        for card, v, kw in ((["*SET_NODE_LIST", "%10d" % 9], 1, "절점 세트(표면 절점)"), (["*SET_NODE_LIST", "%10d" % 9], 6, "절점 세트(안쪽 절점)"),
                            (["*SET_SOLID", "%10d" % 9], 2, "요소 세트"), (["*DATABASE_HISTORY_SOLID"], 2, "요소 이력")):
            for fmt in ("표준", "LONG"):
                if op == "meshfix" and fmt == "LONG":
                    continue
                w = 20 if fmt == "LONG" else 10
                card_ = [card[0]] + ["%*d" % (w, 9)] * (len(card) - 1)
                seen = []
                for cell, where in ((str(v), None), ("&v", "main"), ("<v+0>", "main"), ("&v", "inc")):
                    L, _ = lines(fmt)
                    q += 1
                    L = L[:1] + (["*INCLUDE", "inc.k"] if where == "inc" else param(v, fmt) if where else []) + L[1:] + card_ + ["%*s%*d" % (w, cell, w, 7 if kw.startswith("절점") else 5)]
                    rc, log, _, made = go(op, "s%d" % q, L, param(v, "표준") if where == "inc" else None)   # 인클루드는 제 *KEYWORD 의 폭
                    text = open(t.path("o_s%d.k" % q)).read() if made else ""   # tetremesh 의 산출은 메시만이라 카드가 없다
                    tail = text.split(card_[0], 1)[1].split("*", 1)[0].split() if card_[0] in text else []
                    said = sorted(set(x.split("(")[0].strip() for x in log.splitlines() if card_[0] in x))
                    seen.append((rc, made, said, [x if x not in ("&v", "<v+0>") else str(v) for x in tail]))
                for k, how in ((1, "&변수"), (2, "<식>"), (3, "인클루드에 정의한 &변수")):
                    t.check("%s · %s — %s 가 지우는 번호를 %s 로 적어도 같은 판정" % (op, fmt, kw, how), seen[k] == seen[0], (seen[0], seen[k]))
        t.check("%s — 임시 덱을 남기지 않는다" % op, not [f for f in os.listdir(t.d) if "kr_tmp" in f], os.listdir(t.d)[:5])
    return t.done()


if __name__ == "__main__":
    sys.exit(main())
