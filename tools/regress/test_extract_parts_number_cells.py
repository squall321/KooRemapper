#!/usr/bin/env python3
# extract-parts 회귀 — 번호 칸을 실수 꼴(40.0 · 4e1)이나 매개변수(&p · <p+0>)로 적은 파트 · 요소 · 세트 · 카드도 숫자로 적은 것처럼 뽑는다
#
# 예전엔 숫자 글자만 번호로 읽어 그렇게 적은 요소 · 세트 멤버 · 재질이 말없이 빠졌다(rc 0 · 2026-12-28).
#   ① 같은 덱을 번호의 꼴만 바꿔 뽑으면 산출이 뜻이 같다(폭 넷 · 번호 다시 매기기)
#   ② 값을 하나로 정하지 못한 칸은 자리와 까닭을 말한다(정의가 없다 · 값이 갈린다 · *PARAMETER_LOCAL)
#   ③ 번호가 아닌 칸(두께 1.0 · 질량 40.0 · 베어링 지름)을 번호로 읽지 않는다
#   ⑤ 빈 제목 줄을 세지 않아 제목 다음 카드가 하나씩 밀렸다 — *PART_INERTIA 의 XC 1.0 을 파트 1 로, 세트의 구성원 줄을 SID 로 읽었다
import json
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import FMTS, Case, Deck, Grid, deck  # noqa: E402

PARAM = ["*PARAMETER", "I p,40", "I s,41", "I m,42", "I e,101", "I n,1"]
FORMS = {"실수 꼴": lambda v, name: "%d.0" % v, "지수 꼴": lambda v, name: "%de1" % (v // 10) if v % 10 == 0 else "%d." % v,
         "&변수": lambda v, name: "&" + name, "<식>": lambda v, name: "<%s+0>" % name}


def model(form, fmt, head=PARAM):
    """파트 둘(40 솔리드 · 보 · 질량, 2 솔리드) — 40 의 번호를 form 꼴로. form 이 None 이면 숫자"""
    v = (lambda x, name: form(x, name)) if form else (lambda x, name: x)
    g = Grid()
    h, h2 = g.hexa(0, 0, 0), g.hexa(3, 0, 0)
    assert h[0] == 1
    p, s, m, e, n = v(40, "p"), v(41, "s"), v(42, "m"), v(101, "e"), v(1, "n")
    cards = head + ["*PART", "picked", ("c", p, s, m), "*PART", "other", ("c", 2, 1, 1),
                    "*SECTION_SOLID", ("c", s, 1), "*SECTION_SOLID", ("c", 1, 1),
                    "*MAT_RIGID", ("c", m, "7.8e-9", "2.1e5", "0.3"), ("c", 0), ("c", 0),
                    "*MAT_RIGID", ("c", 1, "7.8e-9", "2.1e5", "0.3"), ("c", 0), ("c", 0),
                    "*SET_PART_LIST", ("c", 9), ("c", p, 2, 77), "*SET_NODE_LIST", ("c", 8), ("c", n, h[1], 9999),
                    "*SET_SOLID", ("c", 7), ("c", e, 555),
                    "*CONSTRAINED_RIGID_BODIES", ("c", p, 2),
                    "*ELEMENT_SOLID", ("e", e, p, n) + tuple(h[1:]), ("e", 2, 2) + tuple(h2),
                    "*ELEMENT_BEAM", ("e", 301, p, n, h[1], h[2])]
    return deck(cards, g, fmt)


def cards_of(text, kw):
    out, on = [], False
    for l in text.splitlines():
        if l.startswith("*"):
            on = l.split()[0] == kw
        elif on and not l.startswith("$"):
            out.append(l)
    return out


def main():
    c = Case(sys.argv[1], "xpnum")
    base = "model: m.k\noutput: o.k\nreport: r.json\nparts: [%s]\n%s"

    def run(text, parts="40, 2", extra=""):
        for f in ("o.k", "r.json"):
            if os.path.exists(c.path(f)):
                os.remove(c.path(f))
        c.put("m.k", text)
        c.put("c.yaml", base % (parts, extra))
        rc, log = c.run("extract-parts", "c.yaml")
        t = open(c.path("o.k"), encoding="utf-8").read() if os.path.exists(c.path("o.k")) else ""
        r = json.load(open(c.path("r.json"), encoding="utf-8")) if os.path.exists(c.path("r.json")) else {}
        return rc, log, t, r

    def summary(t, r):
        """번호의 꼴과 무관한 것 — 요소 카드 수 · 실은 절점 · 필요한 섹션과 재질 · 버린 키워드"""
        return ({k: r["picked"][k] for k in ("element_cards", "aux_element_cards", "nodes", "node_lines_written", "parts_emitted")}, r["needed"],
                r["dropped_keywords"], [len(cards_of(t, k)) for k in ("*PART", "*SECTION_SOLID", "*MAT_RIGID", "*CONSTRAINED_RIGID_BODIES", "*ELEMENT_SOLID", "*ELEMENT_BEAM")],
                [" ".join(l.replace(",", " ").split()) for k in ("*SET_PART_LIST", "*SET_NODE_LIST", "*SET_SOLID") for l in cards_of(t, k)[1:]])

    print("① 번호의 꼴")
    for fmt in FMTS:
        want = {}
        for parts in ("40, 2", "40"):
            rc, log, t, r = run(model(None, fmt), parts)
            want[parts] = summary(t, r) if rc == 0 else None
            c.check("%s · 숫자로 적은 덱 [%s] rc 0" % (fmt, parts), rc == 0, log)
        for name, form in FORMS.items():
            for parts in ("40, 2", "40"):
                rc, log, t, r = run(model(form, fmt), parts)
                got = summary(t, r) if rc == 0 else None
                c.check("%s · %s [%s] 같은 것을 싣는다" % (fmt, name, parts), rc == 0 and got == want[parts], "rc %d\n%s\n%s" % (rc, got, want[parts]) if rc == 0 else log)
    rc, log, t, r = run(model(None, "표준"), "40", "renumber: true\n")
    want = Deck(c.path("o.k")).elems if rc == 0 else None
    for name, form in FORMS.items():
        rc, log, t, r = run(model(form, "표준"), "40", "renumber: true\n")
        got = Deck(c.path("o.k")).elems if rc == 0 else None
        ok = rc == 0 and [(k, v[2]) for k, v in sorted(got.items())] == [(k, v[2]) for k, v in sorted(want.items())]
        c.check("%s · 번호 다시 매기기 — 요소 번호와 절점이 같다" % name, ok, "%s\n%s\n%s" % (got, want, log[-600:]))

    print("② 값을 하나로 정하지 못한 칸")
    amb = {"정의가 없다": PARAM[:1] + PARAM[2:], "정수 하나로 정하지 못했다": PARAM + ["I p,50"], "*PARAMETER_LOCAL": PARAM[:1] + PARAM[2:] + ["*PARAMETER_LOCAL", "I p,40"]}
    for why, head in amb.items():
        rc, log, t, r = run(model(FORMS["&변수"], "표준", head), "2")
        c.check("%s — 다른 파트만 뽑으면 rc 0 이고 칸과 까닭을 말한다" % why, rc == 0 and "「&p」" in log and why in log and any("*ELEMENT_SOLID" in x and why in x for x in r.get("unresolved_cells", [])), log)
        rc, log, t, r = run(model(FORMS["&변수"], "표준", head), "40")
        c.check("%s — 그 파트를 뽑으면 rc 1 이고 칸과 까닭을 말한다" % why, rc != 0 and "「&p」" in log and why in log and not t, log)
    rc, log, t, r = run(model(FORMS["&변수"], "표준"), "40")
    c.check("값을 정한 덱에는 말이 없다", rc == 0 and "정하지 못한" not in log and r.get("unresolved_cells") == [], log)

    print("③ 번호가 아닌 칸")
    g = Grid()
    q, h = g.quad(0, 0, 0), g.hexa(3, 0, 0)
    plain = ["*PART", "plate", ("c", 5, 5, 5), "*PART", "block", ("c", 40, 40, 40), "*SECTION_SHELL", ("c", 5, 2), ("c", "1.0", "1.0", "1.0", "1.0"),
             "*SECTION_SHELL", ("c", 77, 2), ("c", "5.0", "5.0", "5.0", "5.0"), "*SECTION_SOLID", ("c", 40, 1),
             "*MAT_PIECEWISE_LINEAR_PLASTICITY", ("c", 78, "7.8e-9", "2.1e5", "0.3"), ("c", "5.0"), ("c", "5.0"), ("c", "5.0"),
             "*MAT_ELASTIC", ("c", 5, "7.8e-9", "2.1e5", "0.3"), "*MAT_ELASTIC", ("c", 40, "7.8e-9", "2.1e5", "0.3"),
             "*ELEMENT_SHELL", ("e", 1, 5) + tuple(q), "*ELEMENT_SOLID", ("e", 2, 40) + tuple(h)]
    mass = ["*ELEMENT_MASS", "%8d%8d%16s%8d" % (9, h[0], "5.0", 40), "*ELEMENT_BEARING", ("c", 1, 1, q[0], 0, q[1], 0, 0), ("c", 0, 0, 9, "2.1e5", "0.3", "2.1e5", "0.3"), ("c", "9.0", "5.0", "7.0")]
    rc, log, t, r = run(deck(plain + mass, g), "5")
    c.check("두께 · 물성 · 질량 · 지름의 5.0 은 파트 5 · 섹션 5 · 재질 5 가 아니다",
            rc == 0 and len(cards_of(t, "*SECTION_SHELL")) == 2 and not cards_of(t, "*MAT_PIECEWISE_LINEAR_PLASTICITY") and not cards_of(t, "*ELEMENT_MASS")
            and r["dropped_keywords"].get("*ELEMENT_BEARING", 0) > 0, log + t)

    print("④ 층 카드 · 질량 · 모르는 족")
    lay = plain + ["*ELEMENT_SHELL_COMPOSITE", ("e", 11, "%s") + tuple(q), ("c", 5, "0.5", "0.0", 0, 5, "0.5", "45.0"), ("e", 12, "%s") + tuple(q), ("c", 5, "0.5", "0.0")]
    # 자리를 채운 뒤의 폭을 지키려고 PID 칸을 8 칸 글로 바꿔 넣는다
    txt = deck([x if isinstance(x, str) or "%s" not in x else ("e",) + tuple("@@" if y == "%s" else y for y in x[1:]) for x in lay], g)
    for name, cell in (("숫자", "5"), ("실수 꼴", "5.0"), ("&변수", "&v")):
        rc, log, t, r = run(txt.replace("      @@", "%8s" % cell).replace("*PART\nplate", "*PARAMETER\nI v          5\n*PART\nplate"), "5, 40")
        c.check("층 요소의 PID 를 %s(으)로 적어도 두 장을 싣는다" % name, rc == 0 and len(cards_of(t, "*ELEMENT_SHELL_COMPOSITE")) == 4, "%s" % (cards_of(t, "*ELEMENT_SHELL_COMPOSITE"),) + log)
    for cell in ("40.0", "&v"):
        rc, log, t, r = run(deck(["*PARAMETER", "I v         40"] + plain + ["*ELEMENT_MASS", "%8d%8d%16s%8s" % (9, h[0], "2.5e-3", cell)], g), "40")
        c.check("질량의 PID 를 %s 로 적어도 싣는다" % cell, rc == 0 and len(cards_of(t, "*ELEMENT_MASS")) == 1, log)
        rc, log, t, r = run(deck(["*PARAMETER", "I v         40"] + plain + ["*ELEMENT_SPH", "%8d%8s%16s" % (h[0], cell, "1.0")], g), "40")
        c.check("모르는 족(*ELEMENT_SPH)이 고른 파트를 %s 로 담으면 거절한다" % cell, rc != 0 and "*ELEMENT_SPH" in log, log)

    print("⑤ 빈 제목 줄도 한 줄이다")
    g = Grid()
    h, h2 = g.hexa(0, 0, 0), g.hexa(3, 0, 0)

    def titled(t, mid="1.0"):
        return deck(["*PARAMETER", "I m          1", "*PART", "one", ("c", 1, 1, "&m", 0, 1), "*PART", "two", ("c", 2, 3, 3), "*PART_INERTIA", t, ("c", 3, 3, 3), ("c", "1.0", "2.0", "3.0", "0.001", 0, 0),
                     ("c", "1.0", "0.0", "0.0", "1.0", "0.0", "1.0"), ("c", "0.0", "0.0", "0.0"),
                     "*SECTION_SOLID_TITLE", t, ("c", "1.0", 1), "*SECTION_SOLID_TITLE", t, ("c", 3, 1), "*MAT_ELASTIC_TITLE", t, ("c", mid, "7.8e-9", "2.1e5", "0.3"),
                     "*MAT_RIGID_TITLE", t, ("c", 3, "7.8e-9", "2.1e5", "0.3"), ("c", "1.0", "0.0"), ("c", "1.0"), "*HOURGLASS_TITLE", t, ("c", "1.0", 4, "0.1"),
                     "*SET_NODE_LIST_TITLE", t, ("c", 11), ("c", h[1], h2[1], 9999), "*SET_SOLID_TITLE", t, ("c", 12), ("c", 7, 8), "*SET_PART_LIST_TITLE", t, ("c", 13), ("c", 1, 2),
                     "*SET_SEGMENT_TITLE", t, ("c", 14), ("c", *h2[:4]), ("c", *h[:4]), "*SET_NODE_COLUMN_TITLE", t, ("c", 15), ("c", h2[2]), ("c", h[2]),
                     "*ELEMENT_SOLID", ("e", 7, 1) + tuple(h), ("e", 8, 2) + tuple(h2)], g)
    for extra in ("", "renumber: true\n"):
        for parts in ("1", "2", "1, 2"):
            rc, log, t, r = run(titled("ttl"), parts, extra)
            want = [l for l in t.splitlines() if l != "ttl"]
            rc2, log2, t2, r2 = run(titled(""), parts, extra)
            c.check("빈 제목의 덱이 제목 있는 덱과 같은 것을 싣는다 — 파트 [%s] %s" % (parts, extra.strip()), rc == 0 and rc2 == 0 and [l for l in t2.splitlines() if l.strip()] == want, log + log2 + t2)
    rc, log, t, r = run(titled(""), "1")
    c.check("제목이 빈 *PART_INERTIA 의 무게중심 XC 1.0 은 파트 1 이 아니다 — 안 고른 파트 3 을 싣지 않는다", rc == 0 and "*PART_INERTIA" not in t, log + t)
    c.check("제목이 빈 *MAT_ELASTIC_TITLE 의 MID 1.0 을 &m 으로 가리켜도 재질을 싣는다", rc == 0 and len(cards_of(t, "*MAT_ELASTIC_TITLE")) == 2 and "*MAT_RIGID_TITLE" not in t, log + t)
    c.done()
    return 1 if c.fails else 0


if __name__ == "__main__":
    sys.exit(main())
