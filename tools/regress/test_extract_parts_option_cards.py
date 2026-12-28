#!/usr/bin/env python3
# extract-parts 회귀 — 옵션이 붙은 카드(*PART_INERTIA · _CONTACT · _COMPOSITE …)로만 정의한 파트를 뽑는다
#
# 예전엔 맨 *PART 만 파트로 세어 그런 파트를 「덱에 없는 PID」 로 거절했다. 어느 줄이든 첫 칸이 고른 PID 와 같으면 블록째 실어, 숫자 제목이나 정수로 적은 XC · IXX 를
# 파트 번호로 보고 안 고른 파트를 실었다(rc 0 · 2026-12-28).
#   ① 옵션 꼴마다 · 폭마다 — 한 블록에 쌓은 파트 셋에서 고른 것의 줄만, 그 섹션 · 재질 · 모래시계와 함께
#   ② 숫자 제목 · 정수 XC · IXX 는 파트 번호가 아니다
#   ③ *PART_COMPOSITE — 층의 재질과 열 재질 · 모래시계까지
#   ④ 싣지 못하는 꼴은 까닭을 말하고 거절한다
#   ⑤ 제목으로 고르기 · 인클루드 · &변수 · 번호 다시 매기기
import json
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import FMTS, Case, Grid, deck, rows  # noqa: E402

INERTIA = [("c", "10.0", "20.0", "30.0", "0.001", 0, 0), ("c", "1.0", "0.0", "0.0", "1.0", "0.0", "1.0"), ("c", "0.0", "0.0", "0.0")]
LOCAL = [INERTIA[0][:5] + (1, 0)] + INERTIA[1:]
AXES = ("c", "1.0", "0.0", "0.0", "0.0", "1.0", "0.0")
CONTACT = ("c", "0.2", "0.1", "0.0", "0.0", "0.0", "1.0", "1.0")
FORMS = {"_CONTACT": [CONTACT], "_PRINT": [("c", 3)], "_REPOSITION": [("c", 2, 2, 0)], "_ATTACHMENT_NODES": [("c", 0)], "_AVERAGED": [], "_CONTACT_PRINT": [CONTACT, ("c", 3)],
         "_INERTIA": INERTIA, "_INERTIA · IRCS 1": LOCAL + [AXES], "_INERTIA · 좌표계 줄만 덧붙임": INERTIA + [AXES], "_INERTIA_CONTACT": INERTIA + [CONTACT],
         "_CONTACT_INERTIA · IRCS 1": LOCAL + [AXES, CONTACT]}


def cards_of(text, kw):
    """그 키워드로 시작하는 블록들의 줄(주석은 뺀다)"""
    out, on = [], False
    for l in text.splitlines():
        if l.startswith("*"):
            on = l.split()[0].startswith(kw)
        elif on and not l.startswith("$"):
            out.append(l)
    return out


def main():
    c = Case(sys.argv[1], "xpopt")

    def run(text, parts="2", extra=""):
        for f in ("o.k", "r.json"):
            if os.path.exists(c.path(f)):
                os.remove(c.path(f))
        c.put("m.k", text)
        c.put("c.yaml", "model: m.k\noutput: o.k\nreport: r.json\n%s%s" % ("parts: [%s]\n" % parts if parts else "", extra))
        rc, log = c.run("extract-parts", "c.yaml")
        t = open(c.path("o.k"), encoding="utf-8").read() if os.path.exists(c.path("o.k")) else ""
        r = json.load(open(c.path("r.json"), encoding="utf-8")) if os.path.exists(c.path("r.json")) else {}
        return rc, log, t, r

    def clean(r):
        return all(v == 0 for v in r.get("verify", {"없다": 1}).values() if isinstance(v, int))

    def ids(t, kw):
        """그 키워드 블록마다 첫 줄의 첫 칸"""
        L, out = [l for l in t.splitlines() if not l.startswith("$")], []
        for i, l in enumerate(L):
            if l.startswith(kw):
                out.append(int(float(L[i + 1].replace(",", " ").split()[0])))
        return sorted(out)

    def model(form, fmt="표준", titles=("two", "three", "four"), extra=None, head=(), one="1"):
        """파트 1 은 맨 *PART, 2 ~ 4 는 옵션 카드 하나에 쌓는다"""
        g = Grid()
        el = [r for p in range(1, 5) for r in rows(p, p, g.hexa(3 * p, 0, 0))]
        kw = "*PART" + form.split(" ")[0]
        block = [kw] + [x for p, t in zip((2, 3, 4), titles) for x in ["$ 파트 %d" % p, t, ("c", p, p, p, 0, p)] + (FORMS[form] if extra is None else extra)]
        mats = [x for p in range(1, 5) for x in ("*SECTION_SOLID", ("c", p, 1), "*MAT_RIGID", ("c", p, "7.8e-9", "2.1e5", "0.3"), ("c", 0), ("c", 0), "*HOURGLASS", ("c", p, 4, "0.1"))]
        return deck(list(head) + ["*PART", one, ("c", 1, 1, 1, 0, 1)] + block + mats + ["*ELEMENT_SOLID"] + el, g, fmt)

    print("① 옵션 꼴마다 고른 파트의 줄만")
    for form, tail in FORMS.items():
        for fmt in FMTS:
            text = model(form, fmt)
            whole, per = cards_of(text, "*PART" + form.split(" ")[0]), 2 + len(tail)
            ok, why = True, ""
            for parts in ([2], [3], [4], [2, 4], [2, 3, 4]):
                rc, log, t, r = run(text, ", ".join(map(str, parts)))
                want = [l for p in parts for l in whole[(p - 2) * per:(p - 1) * per]]
                got = cards_of(t, "*PART")
                one = rc == 0 and got == want and ids(t, "*SECTION") == ids(t, "*MAT_RIGID") == ids(t, "*HOURGLASS") == parts and clean(r) and t.count("$ 파트") == len(parts)
                ok, why = ok and one, why or ("" if one else "%s rc %s %s %s" % (parts, rc, got, log[-500:]))
            c.check("★① *PART%s · %s — 파트 2 · 3 · 4 를 골라 가며" % (form, fmt), ok, why)
    rc, log, t, r = run(model("_INERTIA"), "1")
    c.check("① 맨 *PART 만 고르면 옵션 블록은 싣지 않는다", rc == 0 and "*PART_" not in t and ids(t, "*MAT_RIGID") == [1] and clean(r), log + t)

    print("② 숫자 제목 · 정수로 적은 값")
    for name, titles, extra in (("숫자 제목", ("1", "1", "1"), None), ("정수 XC", ("a", "b", "c"), [("c", 1, 1, 1, "0.001", 0, 0)] + INERTIA[1:]),
                                ("정수 IXX", ("a", "b", "c"), [INERTIA[0], ("c", 1, 0, 0, 1, 0, 1), INERTIA[2]]), ("셋 다", ("1", "1", "1"), [("c", 1, 1, 1, 1, 0, 0), ("c", 1, 1, 1, 1, 1, 1), ("c", 1, 1, 1)])):
        rc, log, t, r = run(model("_INERTIA", titles=titles, extra=extra), "1")
        c.check("★② %s 1 을 파트 1 로 보고 안 고른 블록을 싣지 않는다" % name, rc == 0 and "*PART_" not in t and clean(r), log[-600:] + t)
        rc, log, t, r = run(model("_INERTIA", titles=titles, extra=extra), "3")
        c.check("★② %s — 파트 3 을 고르면 그 다섯 줄만" % name, rc == 0 and len(cards_of(t, "*PART_INERTIA")) == 5 and ids(t, "*SECTION") == [3] and clean(r), log[-600:] + t)

    print("③ *PART_COMPOSITE")
    THERMAL = [x for m in (51, 52, 53) for x in ("*MAT_THERMAL_ISOTROPIC", ("c", m, "0.0"), ("c", "1.0", "1.0"))]
    PLY = {"": [("c", 11, "0.1", "0.0", 51, 12, "0.1", "90.0", 52), ("c", 13, "0.1", "0.0", 53)], "_LONG": [("c", m, "0.1", "0.0", 40 + m, 0, "1.0") for m in (11, 12, 13)]}
    for form, card, tail in (("", (5, 2, "0.83", "0.0", "0.0", 6), []), ("_LONG", (5, 2, "0.83", "0.0", "0.0", 6), []), ("_CONTACT", (5, 2, "0.83", "0.0", "0.0", 6), [CONTACT]),
                             ("_TSHELL", (5, 1, "0.83", "", "", 6), []), ("_TSHELL_LONG", (5, 1, "0.83", "", "", 6), []), (" OPTCARD", (5, 2, "0.83", "0.0", "0.0", 6), [])):
        for fmt in FMTS:
            g = Grid()
            thick = "TSHELL" in form
            ns = g.hexa(3, 0, 0) if thick else g.quad(3, 0, 0)
            cards = ["*PART", "one", ("c", 1, 1, 1), "*PART_COMPOSITE" + form.split(" ")[0], "layers"] + ([("c", "OPTCARD", 103)] if "OPTCARD" in form else []) + [("c",) + card] + tail + PLY["_LONG" if "LONG" in form else ""]
            cards += ["*SECTION_SOLID", ("c", 1, 1), "*HOURGLASS", ("c", 1, 4, "0.1"), "*HOURGLASS", ("c", 6, 4, "0.1")] + [x for m in (1, 11, 12, 13) for x in ("*MAT_ELASTIC", ("c", m, "7.8e-9", "2.1e5", "0.3"))] + THERMAL
            cards += ["*ELEMENT_SOLID"] + rows(1, 1, g.hexa(0, 0, 0)) + ["*ELEMENT_TSHELL" if thick else "*ELEMENT_SHELL"] + rows(2, 5, ns)
            rc, log, t, r = run(deck(cards, g, fmt), "5")
            c.check("★③ *PART_COMPOSITE%s · %s — 층의 재질 셋 · 열 재질 셋 · 모래시계 6" % (form, fmt),
                    rc == 0 and ids(t, "*MAT_ELASTIC") == [11, 12, 13] and ids(t, "*MAT_THERMAL") == [51, 52, 53] and ids(t, "*HOURGLASS") == [6] and "*SECTION" not in t and len(cards_of(t, "*PART")) == len(cards_of(deck(cards, g, fmt), "*PART_COMPOSITE")) and clean(r), log[-600:] + t[:900])

    print("④ 싣지 못하는 꼴")
    g = Grid()
    stacked = deck(["*PART", "one", ("c", 1, 1, 1), "*PART_STACKED_ELEMENTS", "1", ("c", 0, 2), ("c", 7, 1, 1, 0, 0, "1.0", 1), ("c", 8, 1, 1, 0, 0, "1.0", 1), "*SECTION_SOLID", ("c", 1, 1), "*MAT_ELASTIC", ("c", 1, "7.8e-9", "2.1e5", "0.3"),
                    "*ELEMENT_SOLID"] + rows(1, 1, g.hexa(3, 0, 0)) + rows(2, 7, g.hexa(0, 0, 0)) + rows(3, 8, g.hexa(0, 0, 1)), g)
    rc, log, t, r = run(stacked, "7")
    c.check("★④ *PART_STACKED_ELEMENTS 의 층 파트 — 거절하고 그 카드를 말한다", rc != 0 and not t and "PID 7" in log and "*PART_STACKED_ELEMENTS" in log and "덱에 없는 PID" not in log, log[-600:])
    rc, log, t, r = run(stacked, "1")
    c.check("★④ 그 카드의 숫자 제목 1 은 파트 1 이 아니다", rc == 0 and "*PART_STACKED" not in t, log[-600:] + t)
    rc, log, t, r = run(model("_INERTIA_CONTACT", extra=INERTIA + [CONTACT, ("c", 5)]).replace("*PART_INERTIA_CONTACT", "*PART_INERTIA_CONTACT_FIELD"), "3")
    c.check("★④ *PART_…_FIELD — 가리키는 *DEFINE_FIELD 를 싣지 않으므로 거절하고 그 칸을 말한다", rc != 0 and not t and "FIDBO" in log and "덱에 없는 PID" not in log, log[-600:])
    bad = model("_CONTACT").replace("*PART_CONTACT", "*PART_CONTACT_PRINT")
    rc, log, t, r = run(bad, "3")
    c.check("★④ 카드가 모자라 파트를 가르지 못한 블록 — 거절하고 그 자리를 말한다", rc != 0 and not t and "m.k:" in log and "*PART_CONTACT_PRINT" in log and "가르지 못" in log, log[-600:])
    rc, log, t, r = run(bad, "1")
    c.check("④ 그런 블록이 있어도 다른 파트는 뽑는다", rc == 0 and ids(t, "*MAT_RIGID") == [1], log[-600:])
    text = model("_INERTIA · 좌표계 줄만 덧붙임", titles=("two", "3 3", "four")).replace("\n3 3\n", "\n         3         3\n")
    rc, log, t, r = run(text, "2")
    c.check("★④ 좌표계 줄 다음의 제목이 번호 둘이라 가르는 길이 둘인 블록 — 맞게 싣거나 거절한다", (rc != 0 and not t and "둘 이상" in log) or len(cards_of(t, "*PART_INERTIA")) == 6, (rc, log[-600:], cards_of(t, "*PART")))
    rc, log, t, r = run(model("_CONTACT"), "9")
    c.check("④ 정의가 없는 번호는 예전대로 「덱에 없는 PID」 다", rc != 0 and not t and "덱에 없는 PID: 9" in log, log[-600:])

    print("⑤ 고르는 길 · 번호의 꼴")
    rc, log, t, r = run(model("_INERTIA"), "", "part_titles: [\"t*\"]\n")
    c.check("★⑤ 제목 t* — two · three", rc == 0 and ids(t, "*SECTION") == [2, 3] and len(cards_of(t, "*PART")) == 10, log[-600:])
    text = model("_INERTIA")
    a, b = text.index("*PART_INERTIA"), text.index("*SECTION_SOLID")
    c.put("i.k", "*KEYWORD\n" + text[a:b] + "*END\n")
    rc, log, t, r = run(text[:a] + "*INCLUDE\ni.k\n" + text[b:], "3")
    c.check("★⑤ 인클루드에 적은 옵션 카드", rc == 0 and len(cards_of(t, "*PART_INERTIA")) == 5 and ids(t, "*SECTION") == [3] and clean(r), log[-600:])
    for cell in ("&p", "3.0", "<p+0>"):
        g3 = model("_INERTIA", head=["*PARAMETER", "I p          3"]).replace("%10d%10d%10d%10d%10d" % (3, 3, 3, 0, 3), "%10s%10d%10d%10d%10d" % (cell, 3, 3, 0, 3))
        c.check("⑤ (시험 덱의 PID 칸이 %s 다)" % cell, "%10s%10d%10d" % (cell, 3, 3) in g3)
        rc, log, t, r = run(g3, "3")
        c.check("★⑤ PID 를 %s 로 적은 옵션 카드" % cell, rc == 0 and len(cards_of(t, "*PART_INERTIA")) == 5 and ids(t, "*SECTION") == [3], log[-600:])
    g = Grid()
    el = [r for p in (2, 3) for r in rows(p, p, g.hexa(3 * p, 0, 0))]
    centers = {2: g.node((100, 0, 0)), 3: g.node((200, 0, 0))}
    text = deck(["*PART_INERTIA"] + [x for p in (2, 3) for x in ["t%d" % p, ("c", p, p, p), ("c", 0, 0, 0, "0.001", 0, centers[p])] + INERTIA[1:]] +
                [x for p in (2, 3) for x in ("*SECTION_SOLID", ("c", p, 1), "*MAT_RIGID", ("c", p, "7.8e-9", "2.1e5", "0.3"), ("c", 0), ("c", 0))] + ["*ELEMENT_SOLID"] + el, g)
    rc, log, t, r = run(text, "3", "renumber: true\n")
    nodes = {int(l[:8]): float(l[8:24]) for l in cards_of(t, "*NODE")} if t else {}
    node = int(cards_of(t, "*PART_INERTIA")[2][50:60]) if rc == 0 and len(cards_of(t, "*PART_INERTIA")) == 5 else 0
    c.check("★⑤ 고른 파트의 NODEID 만 새 번호로 — 절점 아홉(안 고른 파트의 중심은 없다)", len(nodes) == 9 and nodes.get(node) == 200.0 and 100.0 not in nodes.values(), (rc, node, nodes, log[-600:]))
    return c.done()


if __name__ == "__main__":
    sys.exit(main())
