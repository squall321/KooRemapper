#!/usr/bin/env python3
# 셸 변환 옵션(_SHL4_TO_SHL8) 파트의 차수를 바꾸거나 쪼갤 때 키워드와 요소식이 어긋나지 않는지 재는 회귀 시험
"""**셸의 변환 옵션을 솔리드의 변환 옵션과 같은 규칙으로** (2026-12-26 · 판을 합치며 찾은 결함 A1).

왜 이 시험이 있나 — `*ELEMENT_SHELL_SHL4_TO_SHL8` 의 파트는 ELFORM 23 · 24 여야 하고(Vol_I *ELEMENT_SHELL Remark 9) 카드에는 3 · 4 절점이 적혀 있다. 그 파트에
`elform 2` 를 주면 옵션이 1차 요소식 아래 남았고, `elform 23` · `quad8` 은 8 절점 카드를 그 옵션 아래 적었고, `refine` 은 새 요소를 옵션 없는 `*ELEMENT_SHELL` 에 적어
ELFORM 23 파트가 4 절점 요소를 가졌다. 모두 rc 0 이었다.

무엇을 보나(★ 는 옛 바이너리에서 빨갛다). 덱은 옵션 파트(PID 1 — 사각형 둘)와 맨 파트(PID 2 — 사각형 넷). 칸 폭 넷(표준 · I10 · LONG · 쉼표) × 옵션 넷(그것만 · THICKNESS · OFFSET · 둘 다와 겹침)
  S-1 ★elform 2 — PID 1 은 옵션 없는 키워드 · 4 절점 · ELFORM 2. 덧카드(두께 · OFFSET)는 그대로고, PID 2 는 한 자도 바뀌지 않는다
  S-2 ★elform 23 · quad8 — PID 1 은 옵션 없는 키워드 · 8 절점 · ELFORM 23
  S-3 ★refine — 새 요소는 원 요소의 키워드(옵션째) · 4 절점 · 파트는 ELFORM 23 그대로 · 빈 요소 블록이 없다
  S-4 ★한 블록에 두 파트 — 고른 파트의 카드만 옵션을 뗀다(다른 파트의 카드는 옵션 아래 그대로)
  S-5 ★삼각형 — elform 4 는 옵션을 떼고 3 절점, tria6 · elform 24 는 6 절점, refine 은 옵션째
  S-6 ★사슬 — refine 다음 elform 2 · elform 2 다음 refine 이 나눠 돌린 두 걸음과 같거나, 까닭을 말하며 rc 1(사용자 결정 F2-2). 옵션이 1차 요소식 아래 남지 않는다
  S-7 고른 파트가 아닌 변환 옵션 파트는 그대로다 · 옵션 없는 덱의 산출은 그대로다
  S-8 ★COMPOSITE 와 쌓은 꼴은 읽지 않는다 — elform 2 는 그 파트의 섹션을 23 그대로 두고 까닭을 말한다. 맨 COMPOSITE 파트는 전처럼 바꾼다
  S-9 ★info 도 그 블록을 읽지 않았다고 말한다(주 덱 · 인클루드 · rc 는 그대로). 읽는 꼴의 덱에는 그 말이 없다(2026-12-28)

usage: test_shell_conversion_option.py <KooRemapper 바이너리>
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import FMTS, STEEL, Case, Grid, elform, step  # noqa: E402

CONV = "_SHL4_TO_SHL8"
EXTRA = {"": [], "_THICKNESS": [("t", 0.6, 0.7, 0.8, 0.9)], "_OFFSET": [("t", 0.25)], "_THICKNESS_OFFSET": [("t", 0.6, 0.7, 0.8, 0.9), ("t", 0.25)]}


def line(card, fmt):
    ew, cw, _ = FMTS[fmt]
    if isinstance(card, str):
        return card
    if not ew:
        return ",".join(str(v) for v in card[1:])
    w = {"e": ew, "c": cw, "t": 20 if ew == 20 else 16}[card[0]]
    return "".join("%*s" % (w, v) for v in card[1:])


def model(opt="", fmt="표준", tri=False, mixed=False, conv=CONV, ef=None):
    """옵션 파트(PID 1)와 맨 파트(PID 2). mixed 면 PID 2 의 요소도 옵션 블록에 있다"""
    g, one, two = Grid(), [], []
    for k, (x, y) in enumerate(((0, 0), (1, 0), (2, 0), (0, 1), (1, 1), (2, 1))):
        q = g.quad(x, y, 0)
        for ns in ([q[:3] + q[2:3], [q[0], q[2], q[3], q[3]]] if tri else [q]):
            to = one if k < 2 else two
            to.append((len(one) + len(two) + 1, 1 if k < 2 else 2, ns))
    high = 24 if tri else 23
    cards = ["*PART", "conv", ("c", 1, 1, 1), "*PART", "plain", ("c", 2, 2, 1), "*SECTION_SHELL", ("c", 1, ef or high, "1.0", 3), ("c",) + ("0.5",) * 4,
             "*SECTION_SHELL", ("c", 2, high if mixed else 2, "1.0", 3), ("c",) + ("0.5",) * 4] + STEEL
    cards.append("*ELEMENT_SHELL" + opt + conv)
    for eid, pid, ns in one + (two if mixed else []):
        cards += [("e", eid, pid) + tuple(ns)] + EXTRA[opt]
    if not mixed:
        cards.append("*ELEMENT_SHELL")
        cards += [("e", eid, pid) + tuple(ns) for eid, pid, ns in two]
    out = [FMTS[fmt][2]] + [line(k, fmt) for k in cards] + ["*NODE"]
    ew = FMTS[fmt][0]
    for n, p in g.pts:
        out.append("%d,%g,%g,%g" % ((n,) + p) if not ew else "%*d" % (ew, n) + "".join("%*.6f" % (20 if ew == 20 else 16, v) for v in p))
    return "\n".join(out + ["*END", ""])


class Shells:
    """산출 덱의 셸 — elems {EID: (키워드, PID, 절점, 덧카드의 값들)} · form {PID: ELFORM} · empty 빈 요소 블록 수 · raw {EID: 줄들}"""

    def __init__(self, path):
        self.text = open(path, encoding="utf-8", errors="replace").read()
        L = self.text.splitlines()
        self.elems, self.form, self.empty, self.raw, self.nodes, sec, part = {}, {}, 0, {}, {}, {}, {}
        head = L[0]
        ew = 20 if "LONG=Y" in head else 10 if "I10=Y" in head else 8
        cw, tw = (20, 20) if ew == 20 else (10, 16)
        cut = lambda l, w: [v.strip() for v in l.split(",")] if "," in l else [l[i:i + w].strip() for i in range(0, len(l.rstrip()), w)]
        i = 0
        while i < len(L):
            if L[i][:1] != "*":
                i += 1
                continue
            kw, i, D = L[i].split()[0], i + 1, []
            while i < len(L) and L[i][:1] != "*":
                if L[i].strip() and L[i][0] != "$":
                    D.append(L[i])
                i += 1
            if kw == "*NODE":
                for l in D:
                    f = cut(l, 0) if "," in l else [l[:ew]] + [l[ew + k * (20 if ew == 20 else 16):][:20 if ew == 20 else 16] for k in range(3)]
                    self.nodes[int(f[0])] = tuple(round(float(v), 6) for v in f[1:4])
            elif kw == "*PART":
                for k in range(1, len(D), 2):
                    f = cut(D[k], cw)
                    part[int(f[0])] = int(f[1])
            elif kw == "*SECTION_SHELL":
                for k in range(0, len(D), 2):
                    f = cut(D[k], cw)
                    sec[int(f[0])] = int(f[1])
            elif kw.startswith("*ELEMENT_SHELL"):
                self.empty += not D
                k = 0
                while k < len(D):
                    f = [int(v or 0) for v in cut(D[k], ew)]
                    ns = tuple(n for n in f[2:10] if n)
                    more = (2 if len(ns) > 4 else 1) * ("_THICKNESS" in kw) + ("_OFFSET" in kw)
                    vals = tuple(round(float(v), 6) for l in D[k + 1:k + 1 + more] for v in cut(l, tw) if v)
                    self.elems[f[0]] = (kw, f[1], ns, vals)
                    self.raw[f[0]] = tuple(D[k:k + 1 + more])
                    k += 1 + more
        self.form = {p: sec.get(s, 0) for p, s in part.items()}

    def of(self, pid):
        return {e: v for e, v in self.elems.items() if v[1] == pid}

    def kws(self, pid):
        return {v[0] for v in self.of(pid).values()}

    def counts(self, pid):
        return {len(v[2]) for v in self.of(pid).values()}

    def shape(self):
        """번호를 뺀 꼴"""
        return sorted((kw, pid, tuple(self.nodes.get(n, ("없는 절점", n)) for n in ns), x) for kw, pid, ns, x in self.elems.values()), self.form


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    c = Case(sys.argv[1], "shell_conv")

    def go(ops, name="m.k", out="out"):
        if os.path.exists(c.path(out + ".k")):
            os.remove(c.path(out + ".k"))
        c.put("a.yaml", "base_model: %s\noutput: %s\noperations:\n%s" % (name, out, ops))
        rc, log = c.run("assemble", "a.yaml")
        return rc, log, Shells(c.path(out + ".k")) if os.path.exists(c.path(out + ".k")) else None

    # S-1 ~ S-3 — 폭 넷 × 옵션 넷
    bad = {k: [] for k in ("elform 2", "elform 23", "quad8", "refine")}
    for opt in EXTRA:
        for fmt in FMTS:
            c.put("m.k", model(opt, fmt))
            src = Shells(c.path("m.k"))
            plain, kept = "*ELEMENT_SHELL" + opt, "*ELEMENT_SHELL" + opt + CONV
            for name, ops, kw, n, ef in (("elform 2", elform(2), plain, 4, 2), ("elform 23", elform(23), plain, 8, 23), ("quad8", step("quad8"), plain, 8, 23),
                                         ("refine", step("refine", None, target_pids="[1]"), kept, 4, 23)):
                rc, log, d = go(ops)
                why = ""
                if fmt == "LONG" and name != "elform 2":   # 절점 · 요소를 더하는 op 은 LONG 덱을 받지 않는다
                    why = "" if rc == 1 and d is None and "long 포맷" in log else "rc %d — LONG 덱은 거절해야 한다" % rc
                elif rc or not d:
                    why = "rc %d %s" % (rc, log[-300:])
                elif (d.kws(1), d.counts(1), d.form.get(1)) != ({kw}, {n}, ef):
                    why = "PID 1 %s · 절점 %s · ELFORM %s" % (d.kws(1), d.counts(1), d.form.get(1))
                elif {e: d.raw[e] for e in d.of(2)} != {e: src.raw[e] for e in src.of(2)} or d.kws(2) != {"*ELEMENT_SHELL"} or d.form[2] != 2:
                    why = "PID 2 가 바뀌었다"
                elif d.empty:
                    why = "빈 요소 블록 %d 개" % d.empty
                elif name == "elform 2" and {e: v[2:] for e, v in d.of(1).items()} != {e: v[2:] for e, v in src.of(1).items()}:
                    why = "카드의 값이 바뀌었다 %s" % d.of(1)
                elif name == "refine" and len(d.of(1)) != 8:
                    why = "새 요소 %d 개(바라는 8)" % len(d.of(1))
                if why:
                    bad[name].append((opt or "옵션 하나", fmt, why))
    for tag, name in (("S-1 ★", "elform 2"), ("S-2 ★", "elform 23"), ("S-2 ★", "quad8"), ("S-3 ★", "refine")):
        c.check("%s%s — 옵션 넷 × 칸 폭 넷%s" % (tag, name, "" if name == "elform 2" else "(LONG 은 거절)"), not bad[name], bad[name][:3])

    # S-4 한 블록에 두 파트
    for opt in EXTRA:
        for fmt in ("표준", "쉼표"):
            c.put("m.k", model(opt, fmt, mixed=True))
            src = Shells(c.path("m.k"))
            bad = []
            for name, ops, n in (("elform 2", elform(2), 4), ("elform 23", elform(23), 8), ("quad8", step("quad8"), 8)):
                rc, log, d = go(ops)
                if rc or not d or d.kws(1) != {"*ELEMENT_SHELL" + opt} or d.counts(1) != {n} or d.empty or d.kws(2) != {"*ELEMENT_SHELL" + opt + CONV} or \
                        {e: d.raw[e] for e in d.of(2)} != {e: src.raw[e] for e in src.of(2)}:
                    bad.append((name, rc, d and (d.kws(1), d.counts(1), d.kws(2), d.empty)))
            c.check("S-4 ★한 블록의 두 파트 가운데 하나만%s — %s" % (opt and " · " + opt[1:], fmt), not bad, bad)

    # S-5 삼각형
    for opt in ("", "_THICKNESS"):
        c.put("m.k", model(opt, tri=True))
        plain = "*ELEMENT_SHELL" + opt
        bad = []
        for name, ops, kw, n, ef in (("elform 4", elform(4), plain, 3, 4), ("elform 24", elform(24), plain, 6, 24), ("tria6", step("tria6"), plain, 6, 24),
                                     ("refine", step("refine", None, target_pids="[1]"), plain + CONV, 3, 24)):
            rc, log, d = go(ops)
            got = d and (d.kws(1), {len(set(v[2])) for v in d.of(1).values()}, d.form.get(1), d.empty)
            if rc or got != ({kw}, {n}, ef, 0):
                bad.append((name, rc, got, log[-300:] if rc else ""))
        c.check("S-5 ★삼각형%s — elform 4 · elform 24 · tria6 · refine" % (opt and " · " + opt[1:]), not bad, bad)

    # S-6 사슬
    ref = step("refine", None, target_pids="[1]")
    for opt in ("", "_THICKNESS"):
        c.put("m.k", model(opt))
        for name, a, b in (("refine → elform 2", ref, elform(2)), ("elform 2 → refine", elform(2), ref), ("refine → refine", ref, ref), ("quad8 → refine", step("quad8"), ref),
                           ("elform 23 → elform 2", elform(23), elform(2)), ("elform 2 → elform 23", elform(2), elform(23)), ("refine → elform 23", ref, elform(23))):
            one = go(a + b, "m.k", "one")
            mid = go(a, "m.k", "mid")
            two = go(b, "mid.k", "two") if mid[0] == 0 else mid
            left = [d for d in (one[2], two[2]) if d and d.form.get(1, 0) not in (23, 24) and any(CONV in k for k in d.kws(1))]
            eight = [d for d in (one[2], two[2]) if d and any(CONV in v[0] and len(v[2]) > 4 for v in d.of(1).values())]
            if one[0]:
                ok, why = one[2] is None and "[ERROR]" in one[1], one[1][-300:]
            else:
                ok, why = two[0] == 0 and one[2].shape() == two[2].shape(), (two[0], one[2].form, two[2] and two[2].form, one[2].kws(1), two[2] and two[2].kws(1))
            c.check("S-6 ★%s%s — %s" % (name, opt and " · " + opt[1:], "rc 1 로 멈춘다" if one[0] else "두 걸음과 같다"), ok and not left and not eight, why)

    # S-7 고르지 않은 파트 · 옵션 없는 덱
    c.put("m.k", model("_THICKNESS"))
    src = Shells(c.path("m.k"))
    rc, log, d = go(elform(16, 2))
    c.check("S-7 다른 파트의 elform 은 변환 옵션 파트를 두고 간다", rc == 0 and d and {e: d.raw[e] for e in d.of(1)} == {e: src.raw[e] for e in src.of(1)} and
            d.kws(1) == {"*ELEMENT_SHELL_THICKNESS" + CONV} and d.form == {1: 23, 2: 16}, log[-300:])
    c.put("m.k", model("_THICKNESS", conv="", ef=2))
    rc, log, d = go(elform(23))
    c.check("S-7 옵션 없는 파트의 elform 23 — 키워드 그대로 · 8 절점", rc == 0 and d and d.kws(1) == {"*ELEMENT_SHELL_THICKNESS"} and d.counts(1) == {8} and "conversion option" not in log, log[-300:])

    # S-8 COMPOSITE 와 쌓은 꼴 — 요소마다 층 카드 한 줄(재질 1 · 0.5 두께 두 층)
    EXTRA["_COMPOSITE"] = [("c", 1, 0.5, 0, "", 1, 0.5, 90)]
    bad = []
    for fmt in FMTS:
        for conv, was, want in ((CONV, 23, 23), ("", 16, 2)):
            text = model("_COMPOSITE", fmt, conv=conv, ef=was)
            c.put("m.k", text)
            c.put("a.yaml", "base_model: m.k\noutput: out\noperations:\n" + elform(2))
            rc, log = c.run("assemble", "a.yaml")
            o = open(c.path("out.k"), encoding="utf-8").read().splitlines() if os.path.exists(c.path("out.k")) else []
            got = [int(float(o[i + 1].replace(",", " ").split()[1])) for i, l in enumerate(o) if l.startswith("*SECTION_SHELL")]
            told = "변환 옵션을 떼지 못한다" in log and "Remark 9" in log
            if rc or got != [want, 2] or told != bool(conv) or "*ELEMENT_SHELL_COMPOSITE" + conv not in o:
                bad.append((fmt, conv, rc, got, log[-300:]))
    c.check("S-8 ★COMPOSITE 와 쌓은 옵션 — elform 2 는 섹션을 그대로 두고 까닭을 말한다(칸 폭 넷)", not bad, bad[:2])
    # 삼각형 — N4 는 N3 과 같거나 0 이다. 0 이면 그 Card 1 을 층 카드로 읽어 말없이 섹션만 바꿨다(2026-12-26)
    text = model("_COMPOSITE", tri=True)
    head = "*ELEMENT_SHELL_COMPOSITE" + CONV
    L = text.splitlines()
    zero = lambda l: l[:40] + "%8d" % 0 if len(l) == 48 and l[8:16].split() == ["1"] and l[32:40] == l[40:48] else l
    cut = L.index(head)
    c.put("m.k", "\n".join(L[:cut] + [zero(l) for l in L[cut:]]) + "\n")
    c.put("a.yaml", "base_model: m.k\noutput: out\noperations:\n" + elform(2))
    rc, log = c.run("assemble", "a.yaml")
    o = open(c.path("out.k"), encoding="utf-8").read().splitlines() if os.path.exists(c.path("out.k")) else []
    got = [int(float(o[i + 1].split()[1])) for i, l in enumerate(o) if l.startswith("*SECTION_SHELL")]
    c.check("S-8 ★그 삼각형의 N4 가 0 이어도 같다", rc == 0 and got == [24, 2] and "변환 옵션을 떼지 못한다" in log and any(zero(l) != l for l in L[cut:]), (rc, got, log[-300:]))

    # S-9 info — 읽지 않은 블록을 요소 수에서 말없이 뺐다(2026-12-28)
    head, bad = "*ELEMENT_SHELL_COMPOSITE" + CONV, []
    for fmt in FMTS:
        L = model("_COMPOSITE", fmt).splitlines()
        at = L.index(head)
        c.put("m.k", "\n".join(L) + "\n")
        c.put("inc.k", "\n".join(L[at:at + 5]) + "\n*END\n")
        c.put("main.k", "\n".join(L[:at] + ["*INCLUDE", "inc.k"] + L[at + 5:]) + "\n")
        for name, want in (("m.k", "(첫 카드 줄 %d · 데이터 줄 4개)" % (at + 2)), ("main.k", "(첫 카드 줄 2 — 인클루드 inc.k · 데이터 줄 4개)")):
            for more in ((), ("--strict",)):
                rc, log = c.run("info", name, *more)
                if rc or "[WARN] " + head + " 블록은 읽지 않는 꼴이다" + want not in log:
                    bad.append((fmt, name, more, rc, [l for l in log.splitlines() if "읽지 않는 꼴" in l]))
    c.check("S-9 ★info 가 읽지 않은 블록을 말한다 — 칸 폭 넷 × 주 덱 · 인클루드", not bad, bad[:2])
    bad = []
    for opt, conv in (("", CONV), ("_THICKNESS", CONV), ("_COMPOSITE", ""), ("", "")):
        c.put("m.k", model(opt, conv=conv))
        rc, log = c.run("info", "m.k")
        if rc or "읽지 않는 꼴" in log:
            bad.append((opt, conv, rc))
    c.check("S-9 읽는 꼴의 덱에는 그 말이 없다", not bad, bad)
    return c.done()


if __name__ == "__main__":
    sys.exit(main())
