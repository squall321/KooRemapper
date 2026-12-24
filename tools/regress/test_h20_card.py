#!/usr/bin/env python3
# 20 절점 육면체를 *ELEMENT_SOLID_H20 으로 쓰는지 · 그 덱을 옛 꼴과 똑같이 읽는지 수치로 재는 회귀 시험(2026-12-23)
"""20 절점 육면체의 카드 — `*ELEMENT_SOLID_H20`(2026-12-23 · 사용자 결정).

왜 이 시험이 있나.

  결정 — 「이번 판부터 *ELEMENT_SOLID_H20으로 씁니다. 매뉴얼의 옵션 목록에 있는 이름이라 뜻이 분명합니다. 같은 카드를 쓰는 elform 23과 2차 offset도
  같이 바꿉니다. 옛 꼴의 덱은 전처럼 읽고, StepForge에는 새 꼴을 알립니다.」 예전엔 옵션 없는 *ELEMENT_SOLID 에 절점 줄 둘을 썼다 — 카드 줄은
  같고(Card 1 EID PID · Card 2 N1-N10 · Card 3 N11-N20) 몇 절점인지는 그 파트의 ELFORM 23 만 말했다.

무엇을 보나(한 블록에 PID 1 · 2 의 육면체가 번갈아 섞인 덱 · 폭 셋).
  A convert hex20 — 올린 요소만 `_H20` 블록 · 안 바꾼 요소는 원래 키워드 줄 아래 한 줄 꼴 · 요소 차례 그대로 · 빈 블록 없음 · 맨 블록에 20 절점 카드 0
  B 칸 폭 — I10 덱 · 8 칸 덱의 `%` 블록(접미사째) · 되읽은 요소 · 절점 수
  C elform 23 · 2차 offset(덱 폭으로) · 변환 옵션 `_H8TOH20` 을 올린 카드 — 모두 `_H20` · `_ORTHO` 는 그 키워드 그대로 · tet10 은 맨 키워드
  D 뒤 op 이 넣은 1차 요소는 맨 *ELEMENT_SOLID 아래에(연 `_H20` 블록에 이어 붙지 않는다)
  E ★우리가 낸 `_H20` 덱에 다시 — convert hex20 · elform 23 은 rc 0 에 덱 그대로 · convert tet10 은 rc 0 과 [WARN](옛 꼴과 같다) · 한 번에 = 두 번에
  F 옛 꼴 덱 — 건드리지 않은 카드는 바이트 그대로(맨 키워드) · 같은 블록에서 올린 요소만 `_H20`
  G 메시에서 다시 쓰는 길(map · squeeze 단독 · unfold) — 옛 꼴 · 새 꼴 입력 모두 `_H20` 으로, 8 절점 요소는 맨 블록에(20 절점 사면체도 맨 블록)
  H 내보내기 네 대상 — 옛 꼴 · 새 꼴 덱의 산출이 같다

usage: test_h20_card.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
EDGES = ((0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7))
MAT = "material:\n  E: 210000\n  nu: 0.3\n"


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-700:]))
    print("  %-118s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace",
                       stdin=subprocess.DEVNULL)
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


def read(path):
    return open(path, encoding="utf-8", errors="replace").read() if os.path.isfile(path) else ""


class Deck:
    """2 × 2 × 1 육면체 넷 — PID 1 은 x 0-1, PID 2 는 x 5-6(떨어져 있다) · 요소 차례 1(P1) 2(P2) 3(P1) 4(P2)"""

    def __init__(self, second=(), w=8):
        self.w, self.co, self.ix, self.el = w, [], {}, []
        for e, (p, x, z) in enumerate(((1, 0, 0), (2, 5, 0), (1, 0, 1), (2, 5, 1)), 1):
            c = [(x, 0, z), (x + 1, 0, z), (x + 1, 1, z), (x, 1, z), (x, 0, z + 1), (x + 1, 0, z + 1), (x + 1, 1, z + 1), (x, 1, z + 1)]
            n = [self.node(v) for v in c]
            if p in second:
                n += [self.node(tuple((a + b) / 2 for a, b in zip(c[i], c[j]))) for i, j in EDGES]
            self.el.append((e, p, n))
        self.second = second

    def node(self, p):
        p = tuple(round(float(v), 6) for v in p)
        if p not in self.ix:
            self.co.append(p)
            self.ix[p] = len(self.co)
        return self.ix[p]

    def card(self, e, p, n, w=None, legacy=True):
        f = "%%%dd" % (w or self.w)
        if len(n) == 8 and legacy:
            return [(f * 10) % (e, p, *n)]
        return [(f + f) % (e, p)] + ["".join(f % v for v in n[k:k + 10]) for k in range(0, len(n), 10)]

    def text(self, blocks=None, head="*KEYWORD", elform=None, nw=None):
        """blocks — [(키워드 줄, [요소 번호], 폭, 덧카드)] · 없으면 *ELEMENT_SOLID 한 블록"""
        f = "%%%dd" % (nw or self.w)
        L = [head, "*NODE"] + [(f + "%16.8f%16.8f%16.8f") % (i, *p) for i, p in enumerate(self.co, 1)]
        for kw, ids, w, extra in (blocks or [("*ELEMENT_SOLID", [1, 2, 3, 4], self.w, [])]):
            L += [kw, "$#   카드"]
            for e, p, n in self.el:
                if e in ids:
                    L += self.card(e, p, n, w, legacy=not extra) + extra
        for p in (1, 2):
            ef = (elform or {}).get(p, 23 if p in self.second else 1)
            L += ["*PART", "part %d" % p, "%10d%10d%10d" % (p, p, p), "*SECTION_SOLID", "%10d%10d" % (p, ef),
                  "*MAT_ELASTIC", "%10d%10s%10s%10s" % (p, "7.85e-9", "2.1e5", "0.3")]
        return "\n".join(L + ["*CONTROL_TERMINATION", "%10.4f" % 0.001, "*END"]) + "\n"


def parse(path):
    """솔리드 카드를 덱 차례로 — [(키워드(폭 접미사 뗌), 폭, EID, PID, 절점들, 절점 줄 수, 원문 줄들)] · 절점 표 · 섹션 · 솔리드 키워드 줄들.
    줄 수는 매뉴얼대로 — `_H20` 은 언제나 절점 줄 둘, 맨 키워드는 그 파트의 ELFORM(23 이면 둘), `_ORTHO` 는 덧카드 둘"""
    lines = read(path).split("\n")
    dw = 8
    sec, prt, kw, rows = {}, {}, "", []

    def fin():
        if kw.startswith("*SECTION_SOLID") and rows:
            sec[int(rows[0][:10])] = int(rows[0][10:20] or 0)
        if kw == "*PART":
            for k in range(1, len(rows), 2):
                prt[int(rows[k][:10])] = int(rows[k][10:20])
    for l in lines:
        if l[:1] == "*":
            fin()
            kw, rows = l.split()[0].upper(), []
            if kw == "*KEYWORD" and "I10" in l.upper():
                dw = 10
        elif l[:1] != "$" and l.strip():
            rows.append(l)
    cards, nodes, heads = [], {}, []
    i, kw, w = 0, "", dw
    while i < len(lines):
        l = lines[i]
        i += 1
        if l[:1] == "*":
            t = l.split()
            kw = t[0].upper()
            suf = t[1][:1] if len(t) > 1 else ""
            w = {"%": 10, "+": 20, "-": 8}.get(suf, dw)
            if kw.startswith("*ELEMENT_SOLID"):
                heads.append(l)
            continue
        if l[:1] == "$" or not l.strip():
            continue
        if kw == "*NODE":
            nodes[int(l[:w])] = tuple(float(l[w + 16 * q:w + 16 + 16 * q]) for q in range(3))
        elif kw.startswith("*ELEMENT_SOLID"):
            v = [int(l[k:k + w]) for k in range(0, len(l.rstrip()), w)]
            raw, ns, nl = [l], v[2:], 0
            if len(v) == 2:
                ef = sec.get(prt.get(v[1], 0), 0)
                nl = 2 if "_H20" in kw or ef in (23, 28) else 1
                for _ in range(nl):
                    raw.append(lines[i])
                    ns += [int(lines[i][k:k + w]) for k in range(0, len(lines[i].rstrip()), w)]
                    i += 1
                if "_ORTHO" in kw:
                    raw += lines[i:i + 2]
                    i += 2
            cards.append((kw, w, v[0], v[1], ns, nl, raw))
    return cards, nodes, {p: sec.get(s) for p, s in prt.items()}, heads


def mids_ok(card, nodes):
    """20 절점 카드의 9-20 번이 모두 제 여덟 코너의 모서리 가운데인가(차례는 묻지 않는다)"""
    n = card[4]
    if len(n) != 20 or len(set(n)) != 20 or any(v not in nodes for v in n):
        return False
    want = sorted(tuple(round((nodes[n[a]][q] + nodes[n[b]][q]) / 2, 5) for q in range(3)) for a, b in EDGES)
    return want == sorted(tuple(round(nodes[v][q], 5) for q in range(3)) for v in n[8:])


def table(path):
    """차례를 뺀 뜻 — 요소(EID → 키워드 · PID · 절점) · 절점 · 섹션"""
    c, n, s, _ = parse(path)
    return {v[2]: (v[0], v[3], tuple(v[4])) for v in c}, n, s


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="h20c_")
    num = [0]

    def asm(text, ops, name=None):
        num[0] += 1
        d = os.path.join(root, name or "c%02d" % num[0])
        os.makedirs(d)
        write(os.path.join(d, "m.k"), text)
        write(os.path.join(d, "c.yaml"), "base_model: m.k\noutput: o\n" + MAT + "operations:\n" + ops)
        rc, out = run(binary, d, "assemble", "c.yaml")
        return rc, out, os.path.join(d, "o.k")

    def strict(path):
        rc, out = run(binary, os.path.dirname(path), "info", os.path.basename(path), "--strict")
        m = re.search(r"Elements:\s*(\d+)", out)
        return rc, int(m.group(1)) if m else -1, out

    def forms(cards):
        return [(c[0], c[2], len(c[4])) for c in cards]

    HEX, EF = "  - type: hex20\n    target_pid: %d\n", "  - type: elform\n    target_elform: %d\n    target_pid: %d\n"
    S, H = "*ELEMENT_SOLID", "*ELEMENT_SOLID_H20"
    try:
        # ── A
        t = Deck().text()
        rc, out, o = asm(t, HEX % 1)
        c, n, s, h = parse(o)
        want = [(H, 1, 20), (S, 2, 8), (H, 3, 20), (S, 4, 8)]
        check("★A-1 PID 1 을 올린다 — 올린 요소는 `_H20` · 안 바꾼 요소는 맨 블록 한 줄 · 차례 그대로", rc == 0 and forms(c) == want, (rc, forms(c), out[-300:]))
        check("★A-2 솔리드 키워드 줄 넷 — 첫 카드가 올린 요소면 원래 키워드 줄을 남기지 않는다(빈 블록 없음)", h == [H, S, H, S], h)
        check("A-3 중간절점 열둘이 모서리 가운데 · PID 1 의 ELFORM 23 · PID 2 는 1",
              len(c) == 4 and all(mids_ok(v, n) for v in c if v[0] == H) and s == {1: 23, 2: 1}, s)
        r = strict(o)
        check("A-4 info --strict 가 받는다(요소 4)", r[0] == 0 and r[1] == 4, r[2][-400:])
        check("A-5 안 바꾼 카드는 줄 바이트 그대로", [v[6] for v in c if v[3] == 2] == [Deck().card(e, p, m) for e, p, m in Deck().el if p == 2])
        rc, out, o = asm(t, HEX % 2)
        c, n, s, h = parse(o)
        check("★A-6 PID 2 를 올린다 — 첫 카드가 그대로인 요소면 원래 키워드 줄부터", rc == 0 and h == [S, H, S, H] and
              forms(c) == [(S, 1, 8), (H, 2, 20), (S, 3, 8), (H, 4, 20)], (h, forms(c)))
        rc, out, o = asm(t, "  - type: hex20\n")
        c, n, s, h = parse(o)
        check("★A-7 모두 올린다 — `_H20` 블록 하나", rc == 0 and h == [H] and forms(c) == [(H, e, 20) for e in (1, 2, 3, 4)], (h, forms(c)))
        check("★A-8 주석 줄은 그 자리에 남는다(키워드 줄 바로 아래)", (H + "\n$#   카드\n") in read(o))
        two = Deck().text(blocks=[("*element_solid", [1, 2], 8, []), (S, [3, 4], 8, [])])
        rc, out, o = asm(two, HEX % 1)
        c, n, s, h = parse(o)
        check("A-9 블록이 둘 · 소문자 키워드 — 블록마다 다시 연 줄이 그 블록의 원래 키워드 줄", rc == 0 and h == [H, "*element_solid", H, S], h)
        rc, out, o = asm(two, HEX % 2 + "  - type: strip\n    keywords: [\"*CONTROL_TERMINATION\"]\n")
        c, n, s, h = parse(o)
        check("A-10 블록 둘 · PID 2 — 앞 블록이 `_H20` 으로 끝나도 뒤 블록은 제 키워드 줄로 시작한다", rc == 0 and h == ["*element_solid", H, S, H] and
              [v[2] for v in c] == [1, 2, 3, 4], (rc, h, out[-300:]))

        rc, out, o = asm(t, HEX % 2 + "  - type: refine\n    ratio: 2\n    target_pid: 1\n")
        c, n, s, h = parse(o)
        check("★A-11 첫 카드가 지워졌으면(refine) 남은 첫 카드로 정한다 — 빈 블록 없음 · 쪼갠 1차 자식은 맨 블록에", rc == 0 and h == [H, S] and
              sorted(set((v[0], v[3], len(v[4])) for v in c)) == [(S, 1, 8), (H, 2, 20)] and len(c) == 18, (rc, h, len(c), out[-300:]))

        # ── B
        t10 = Deck(w=10).text(head="*KEYWORD I10=Y")
        rc, out, o = asm(t10, HEX % 1)
        c, n, s, h = parse(o)
        r = strict(o) if rc == 0 else (9, 0, "")
        check("★B-1 I10 덱 — `_H20`(접미사 없이 · 열 칸) · 절점이 맞다", rc == 0 and h == [H, S, H, S] and all(mids_ok(v, n) for v in c if v[0] == H) and
              [len(v[4]) for v in c] == [20, 8, 20, 8] and r[:2] == (0, 4), (h, r[2][-300:]))
        tp = Deck().text(blocks=[(S + " %", [1, 2, 3, 4], 10, [])])
        rc, out, o = asm(tp, HEX % 1)
        c, n, s, h = parse(o)
        r = strict(o) if rc == 0 else (9, 0, "")
        check("★B-2 8 칸 덱의 `%%` 블록 — `_H20 %%` 과 원래 줄 「*ELEMENT_SOLID %%」 · 열 칸" % (), rc == 0 and h == [H + " %", S + " %", H + " %", S + " %"] and
              [(v[1], len(v[4])) for v in c] == [(10, 20), (10, 8), (10, 20), (10, 8)] and all(mids_ok(v, n) for v in c if v[0] == H) and r[:2] == (0, 4),
              (h, r[2][-300:]))
        tm = Deck(w=10).text(head="*KEYWORD I10=Y", blocks=[(S + " -", [1, 2, 3, 4], 8, [])])
        rc, out, o = asm(tm, HEX % 1)
        c, n, s, h = parse(o)
        check("★B-3 I10 덱의 「-」 블록 — `_H20 -` · 여덟 칸", rc == 0 and h == [H + " -", S + " -", H + " -", S + " -"] and
              all(v[1] == 8 for v in c) and all(mids_ok(v, n) for v in c if v[0] == H), h)

        # ── C
        rc, out, o = asm(t, EF % (23, 1))
        c, n, s, h = parse(o)
        check("★C-1 elform 23 — 같은 꼴(`_H20` · 차례 그대로)", rc == 0 and forms(c) == want and h == [H, S, H, S] and s == {1: 23, 2: 1}, (rc, h, out[-300:]))
        rc, out, o = asm(t, EF % (24, 1))
        check("C-2 다른 2차 ELFORM(24)의 거동은 그대로 — `_H20` 을 쓰지 않는다", H not in read(o), out[-300:])
        OFF = ("  - type: offset\n    source_pid: %d\n    offset_direction: +z\n    thickness: 1.0\n    num_layers: 1\n    connection_mode: tied\n"
               "    material_card: |\n      *MAT_ELASTIC\n              90  7.85E-09  2.10E+05       0.3\n")
        q = Deck(second=(1,))
        old = q.text()
        newt = q.text(blocks=[(H, [1, 3], 8, []), (S, [2, 4], 8, [])])
        for tag, src in (("옛 꼴", old), ("`_H20`", newt)):
            rc, out, o = asm(src, OFF % 1)
            c, n, s, h = parse(o)
            add = [v for v in c if v[3] not in (1, 2)]
            check("★C-3 2차 offset(원천 %s) — 새 층은 `_H20` 블록 · 20 절점 · 중간절점이 모서리 가운데" % tag, rc == 0 and len(add) == 1 and
                  add[0][0] == H and mids_ok(add[0], n), (rc, h, out[-300:]))
            check("C-3 원천 %s 의 카드는 바이트 그대로" % tag, [v[6] for v in c if v[3] == 1] == [q.card(e, p, m) for e, p, m in q.el if p == 1] and
                  all(v[0] == (S if tag == "옛 꼴" else H) for v in c if v[3] == 1), h)
        wide = q.text(blocks=[(S + " %", [1, 3], 10, []), (S, [2, 4], 8, [])])
        rc, out, o = asm(wide, OFF % 1)
        c, n, s, h = parse(o)
        add = [v for v in c if v[3] not in (1, 2)]
        r = strict(o) if rc == 0 else (9, 0, "")
        check("★C-4 첫 솔리드 블록이 `%%` 인 8 칸 덱 — 그 뒤에 여는 `_H20` 블록은 덱 폭(8 칸)으로(예전엔 접미사 없이 열 칸)" % (), rc == 0 and h == [S + " %", H, S] and
              len(add) == 1 and mids_ok(add[0], n) and r[:2] == (0, 5), (h, r[2][-300:]))
        rc, out, o = asm(Deck(second=(1,), w=10).text(head="*KEYWORD I10=Y"), OFF % 1)
        c, n, s, h = parse(o)
        add = [v for v in c if v[3] not in (1, 2)]
        check("C-4 I10 덱의 2차 offset — 새 층의 `_H20` 블록도 열 칸", rc == 0 and h == [S, H] and len(add) == 1 and mids_ok(add[0], n) and strict(o)[:2] == (0, 5),
              (rc, h, out[-300:]))
        conv = Deck().text(blocks=[("*ELEMENT_SOLID_H8TOH20", [1, 3], 8, []), (S, [2, 4], 8, [])], elform={1: 23})
        rc, out, o = asm(conv, HEX % 1)
        c, n, s, h = parse(o)
        check("★C-5 변환 옵션 `_H8TOH20` 을 올리면 `_H20` 블록으로", rc == 0 and {v[2]: (v[0], len(v[4])) for v in c} ==
              {1: (H, 20), 3: (H, 20), 2: (S, 8), 4: (S, 8)} and all(mids_ok(v, n) for v in c if v[0] == H), (rc, h, out[-300:]))
        ortho = Deck().text(blocks=[("*ELEMENT_SOLID_ORTHO", [1, 3], 8, ["%16.8f%16.8f%16.8f" % (1, 0, 0), "%16.8f%16.8f%16.8f" % (0, 1, 0)]),
                                    (S, [2, 4], 8, [])])
        rc, out, o = asm(ortho, "  - type: hex20\n")
        c, n, s, h = parse(o)
        check("C-6 `_ORTHO` 는 그 키워드 그대로(옵션 쌓기를 매뉴얼이 확정하지 않는다) — 절점 줄만 스무 절점 · 맨 블록의 요소는 `_H20`", rc == 0 and
              {v[2]: (v[0], len(v[4])) for v in c} == {1: ("*ELEMENT_SOLID_ORTHO", 20), 3: ("*ELEMENT_SOLID_ORTHO", 20), 2: (H, 20), 4: (H, 20)},
              (rc, h, out[-300:]))
        tet = t.replace("".join("%8d" % v for v in [1, 1] + Deck().el[0][2]), "".join("%8d" % v for v in [1, 1, 1, 2, 3, 5, 5, 5, 5, 5])) \
               .replace("".join("%8d" % v for v in [3, 1] + Deck().el[2][2]), "".join("%8d" % v for v in [3, 1] + [Deck().el[2][2][k] for k in (0, 1, 2, 4, 4, 4, 4, 4)]))
        rc, out, o = asm(tet, "  - type: tet10\n    target_pid: 1\n")
        c, n, s, h = parse(o)
        check("C-7 tet10 은 맨 키워드 그대로 — 10 절점 두 줄 꼴", rc == 0 and h == [S] and [(v[0], len(v[4])) for v in c if v[3] == 1] == [(S, 10)] * 2, (rc, h, out[-300:]))

        # ── D
        rc, out, o = asm(t, HEX % 2 + OFF % 1)   # 마지막 카드가 `_H20` — 뒤에 1차 층이 붙는다
        c, n, s, h = parse(o)
        add = [v for v in c if v[3] not in (1, 2)]
        r = strict(o) if rc == 0 else (9, 0, "")
        check("★D-1 hex20(PID 2) + offset(1차 PID 1) — 새 1차 요소는 맨 *ELEMENT_SOLID 아래 한 줄", rc == 0 and len(add) == 1 and add[0][0] == S and
              len(add[0][4]) == 8 and h == [S, H, S, H, S] and r[:2] == (0, 5), (rc, h, r[2][-300:]))
        rc, out, o = asm(Deck().text(blocks=[(S + " %", [1, 2, 3, 4], 10, [])]), HEX % 2 + OFF % 1)
        c, n, s, h = parse(o)
        add = [v for v in c if v[3] not in (1, 2)]
        r = strict(o) if rc == 0 else (9, 0, "")
        check("★D-2 같은 일 · `%%` 블록 — 새로 연 *ELEMENT_SOLID 는 덱 폭(8 칸)" % (), rc == 0 and len(add) == 1 and add[0][:2] == (S, 8) and
              all(v in n for v in add[0][4]) and r[:2] == (0, 5), (rc, h, r[2][-300:]))
        rc, out, o = asm(t, HEX % 1 + OFF % 1)
        c, n, s, h = parse(o)
        add = [v for v in c if v[3] not in (1, 2)]
        check("D-3 hex20(PID 1) 뒤 그 파트를 offset — 한 실행에서(1차 · 2차 섞임을 막는 기존 규칙 그대로거나 `_H20` 층)", rc in (0, 1) and
              (rc == 1 or (len(add) == 1 and len(add[0][4]) == (20 if s[add[0][3]] == 23 else 8) and (add[0][0] == H) == (len(add[0][4]) == 20))), (rc, h, out[-300:]))

        # ── E
        rc, out, o1 = asm(t, HEX % 1, "e1")
        base = read(o1)
        for tag, ops in (("convert hex20 한 번 더(PID 1)", HEX % 1), ("elform 23 한 번 더(PID 1)", EF % (23, 1))):
            rc, out, o = asm(base, ops)
            check("★E-1 `_H20` 덱에 %s — rc 0 · 덱 바이트 그대로 · 「already second-order」 류" % tag, rc == 0 and read(o) == base, (rc, out[-400:]))
        rc, out, o = asm(base, "  - type: hex20\n")
        c, n, s, h = parse(o)
        check("★E-2 `_H20` 덱에 convert hex20(전체) — 남은 1차 요소만 올린다 · 이미 2차 둘은 그대로라고 말한다", rc == 0 and forms(c) == [(H, e, 20) for e in (1, 2, 3, 4)] and
              "(2 already second-order" in out, (rc, out[-400:]))
        full = Deck(second=(1,)).text()
        a = asm(full, "  - type: tet10\n    target_pid: 1\n")
        b = asm(base, "  - type: tet10\n    target_pid: 1\n")
        w = [x for x in a[1].splitlines() if "[WARN]" in x]
        check("★E-3 `_H20` 덱에 convert tet10 — 옛 꼴 덱과 같은 rc · 같은 [WARN]", a[0] == b[0] == 0 and w and w == [x for x in b[1].splitlines() if "[WARN]" in x],
              (a[0], b[0], b[1][-400:]))
        for tag, first, second in (("hex20(1) → hex20(2)", HEX % 1, HEX % 2), ("hex20(1) → offset(2)", HEX % 1, OFF % 2), ("hex20(1) → elform 1(1)", HEX % 1, EF % (1, 1)),
                                   ("hex20(2) → refine(1)", HEX % 2, "  - type: refine\n    ratio: 2\n    target_pid: 1\n"),
                                   ("hex20(1) → disconnect full(1)", HEX % 1, "  - type: disconnect\n    mode: full\n    target_pid: 1\n"),
                                   ("offset(1) → hex20(1)", OFF % 1, HEX % 1), ("elform 23(1) → split(2)", EF % (23, 1), "  - type: split\n    target_pid: 2\n    divisions: 2\n    direction: x\n")):
            one = asm(t, first + second)
            r1 = asm(t, first)
            two_ = asm(read(r1[2]), second)
            if one[0] != 0 and two_[0] == 0:   # 한 실행 안에서 막는 기존 규칙 — 두 번에 나누라는 거절이다
                check("E-4 한 번에 = 두 번에 — %s(한 실행은 기존 거절 · 두 번째 실행은 rc 0)" % tag, "출력 파일을 쓰지 않았습니다" in one[1], one[1][-300:])
                continue
            x, y = table(one[2]), table(two_[2])
            check("★E-4 한 번에 = 두 번에 — %s(키워드 · 요소 · 절점 · 섹션)" % tag, one[0] == two_[0] and x[1] == y[1] and x[2] == y[2] and x[0] == y[0],
                  (one[0], two_[0], [(k, x[0].get(k), y[0].get(k)) for k in sorted(set(x[0]) | set(y[0])) if x[0].get(k) != y[0].get(k)][:3], two_[1][-300:]))

        for tag, head, extra in (("쌓은 `_ORTHO_H20`", "*ELEMENT_SOLID_ORTHO_H20", ["%16.8f%16.8f%16.8f" % (1, 0, 0), "%16.8f%16.8f%16.8f" % (0, 1, 0)]),):
            q = Deck(second=(1,))
            rc, out, o = asm(q.text(blocks=[(head, [1, 3], 8, extra), (S, [2, 4], 8, [])]), HEX % 1)
            check("E-5 %s 는 예전처럼 convert 가 거절한다(rc 1 · 산출 없음)" % tag, rc == 1 and "이미 2차 요소다" in out and not os.path.exists(o), (rc, out[-300:]))

        # ── F
        q = Deck(second=(1,))
        rc, out, o = asm(q.text(), HEX % 2)
        c, n, s, h = parse(o)
        check("★F-1 옛 꼴 덱의 PID 2 를 올린다 — PID 1 의 옛 카드는 맨 키워드 · 바이트 그대로 · PID 2 는 `_H20`", rc == 0 and h == [S, H, S, H] and
              [v[6] for v in c if v[3] == 1] == [q.card(e, p, m) for e, p, m in q.el if p == 1] and [v[0] for v in c if v[3] == 2] == [H, H], (rc, h, out[-300:]))
        r = strict(o) if rc == 0 else (9, 0, "")
        check("F-2 두 꼴이 섞인 덱을 되읽는다(요소 4 · --strict)", r[:2] == (0, 4), r[2][-300:])
        rc, out, o = asm(q.text(), HEX % 1)
        check("F-3 옛 꼴 덱에 convert hex20(이미 2차) — 덱 바이트 그대로", rc == 0 and read(o) == q.text(), (rc, out[-300:]))

        # ── G
        d = os.path.join(root, "g")
        os.makedirs(d)
        for tag, src in (("old", q.text()), ("new", q.text(blocks=[(H, [1, 3], 8, []), (S, [2, 4], 8, [])]))):
            write(os.path.join(d, tag + ".k"), src)
            write(os.path.join(d, tag + ".yaml"), "parts:\n  - pid: 1\n    eps_x: -0.02\n    eps_y: 0.0\n    eps_z: 0.0\n" + MAT)
            rc, out = run(binary, d, "squeeze", tag + ".k", tag + ".yaml", tag + "_sq")
            f = [x for x in sorted(os.listdir(d)) if x.startswith(tag + "_sq") and x.endswith(".k")]
            c, n, s, h = parse(os.path.join(d, f[0])) if f else ([], {}, {}, [])
            check("★G-1 squeeze 단독(%s) — 20 절점은 `_H20` · 8 절점은 맨 블록 한 줄" % ("옛 꼴" if tag == "old" else "`_H20`"), rc == 0 and
                  {v[2]: (v[0], len(v[4]), v[5]) for v in c} == {1: (H, 20, 2), 3: (H, 20, 2), 2: (S, 8, 0), 4: (S, 8, 0)}, (rc, f, h, out[-300:]))

        def grid(form, bent):
            """2 × 2 × 2 — form old · new 는 20 절점, lin 은 8 절점"""
            g = Deck()
            g.co, g.ix, g.el = [], {}, []
            for e in range(8):
                x, y, z = e % 2, e // 2 % 2, e // 4
                k = [(x, y, z), (x + 1, y, z), (x + 1, y + 1, z), (x, y + 1, z), (x, y, z + 1), (x + 1, y, z + 1), (x + 1, y + 1, z + 1), (x, y + 1, z + 1)]
                m = [g.node(v) for v in k]
                if form != "lin":
                    m += [g.node(tuple((a + b) / 2 for a, b in zip(k[i], k[j]))) for i, j in EDGES]
                g.el.append((e + 1, 1, m))
            if bent:
                g.co = [(x, y, z + 0.05 * x * x) for x, y, z in g.co]
            return g.text(blocks=[(H if form == "new" else S, list(range(1, 9)), 8, [])], elform={1: 1 if form == "lin" else 23})
        write(os.path.join(d, "bent.k"), grid("lin", True))
        got = {}
        for tag in ("old", "new"):
            write(os.path.join(d, "flat_%s.k" % tag), grid(tag, False))
            rc, out = run(binary, d, "map", "bent.k", "flat_%s.k" % tag, "map_%s.k" % tag)
            c, n, s, h = parse(os.path.join(d, "map_%s.k" % tag))
            got[tag] = table(os.path.join(d, "map_%s.k" % tag))
            check("★G-2 map(%s 평판) — 산출이 `_H20` 블록 하나 · 20 절점 여덟 요소" % ("옛 꼴" if tag == "old" else "`_H20`"), rc == 0 and h == [H] and len(c) == 8 and
                  all(len(v[4]) == 20 for v in c), (rc, h, out[-300:]))
        check("G-3 map 의 두 산출이 같다(절점 자리 · 연결)", got["old"] == got["new"] and len(got["old"][0]) == 8)

        for tag in ("old", "new"):
            write(os.path.join(d, "u_%s.k" % tag), grid(tag, False))
            rc, out = run(binary, d, "unfold", "u_%s.k" % tag, "uo_%s.k" % tag)
            c, n, s, h = parse(os.path.join(d, "uo_%s.k" % tag))
            r = run(binary, d, "info", "uo_%s.k" % tag)
            check("★G-5 unfold(%s) — 산출에 섹션이 없어도 되읽으면 20 절점 여덟 요소 · 음의 야코비안 없음(예전엔 16 요소 · 음수 8)" %
                  ("옛 꼴" if tag == "old" else "`_H20`"), rc == 0 and h == [H] and len(c) == 8 and all(mids_ok(v, n) for v in c) and
                  re.search(r"Elements:\s*8\b", r[1]) and "Negative Jacobian" not in r[1], (rc, h, r[1][-300:]))
        # 20 절점 사면체(ELFORM 27 — 절점 자리는 아무래도 좋다. 카드 꼴만 본다)와 8 절점 육면체
        g = Deck()
        g.co = [(i % 4 * 0.5, i // 4 * 0.5, 0.1 * i) for i in range(20)] + [(9 + x, y, z) for z in (0, 1) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
        g.el = [(1, 1, list(range(1, 21))), (2, 2, list(range(21, 29)))]
        write(os.path.join(d, "t20.k"), g.text(blocks=[(S, [1, 2], 8, [])], elform={1: 27, 2: 1}))
        write(os.path.join(d, "t20.yaml"), "parts:\n  - pid: 2\n    eps_x: -0.02\n    eps_y: 0.0\n    eps_z: 0.0\n" + MAT)
        for tag, args in (("squeeze", ("squeeze", "t20.k", "t20.yaml", "t20_sq")), ("map", ("map", "bent.k", "t20.k", "t20_map.k"))):
            rc, out = run(binary, d, *args)
            o = os.path.join(d, "t20_sq.k" if tag == "squeeze" else "t20_map.k")
            check("G-4 %s — ELFORM 27 의 20 절점 사면체는 `_H20` 이 아니다(맨 블록 그대로)" % tag, rc == 0 and H not in read(o) and
                  read(o).count(S + "\n") == 1 and "".join("%8d" % v for v in range(11, 21)) in read(o), (rc, out[-300:]))
        g.co = [(i % 4 * 0.5, i // 4 * 0.5, 0.1 * i) for i in range(27)] + g.co[20:]
        g.el = [(1, 1, list(range(1, 28))), (2, 2, list(range(28, 36)))]
        write(os.path.join(d, "h27.k"), g.text(blocks=[(S, [1, 2], 8, [])], elform={1: 24, 2: 1}))
        rc, out = run(binary, d, "squeeze", "h27.k", "t20.yaml", "h27_sq")
        check("G-6 27 절점 육면체(ELFORM 24)는 맨 블록 그대로 — `_H20` 이 아니다", rc == 0 and H not in read(os.path.join(d, "h27_sq.k")) and
              "".join("%8d" % v for v in range(21, 28)) in read(os.path.join(d, "h27_sq.k")), (rc, out[-300:]))

        # ── H
        oldt, newt = [q.text(blocks=[(k, [1], 8, []), (S, [2], 8, []), (k, [3], 8, []), (S, [4], 8, [])]) for k in (S, H)]
        for target in ("abaqus", "ansys", "gmsh", "openradioss"):
            res = {}
            for tag, src in (("old", oldt), ("new", newt)):
                d = os.path.join(root, "x_%s_%s" % (target, tag))
                os.makedirs(d)
                write(os.path.join(d, "m.k"), src)
                write(os.path.join(d, "c.yaml"), "model: m.k\noutput: o\ntarget: %s\n" % target)
                rc, out = run(binary, d, "export_solver", "c.yaml")
                body = {}
                for base_, _, fs in os.walk(d):
                    for f in fs:
                        if f in ("m.k", "c.yaml") or f.endswith(".json"):
                            continue
                        body[f] = [x for x in read(os.path.join(base_, f)).splitlines() if not re.search(r"\d{4}-\d\d-\d\d|[0-9a-f]{40}|sha256|ELEMENT_SOLID", x)]
                res[tag] = (rc, body)
            check("★H-1 내보내기 %s — 옛 꼴 · 새 꼴의 rc 와 산출 줄이 같다(요소가 비지 않았다)" % target, res["old"] == res["new"] and res["old"][1] and
                  sum(len(v) for v in res["old"][1].values()) > 40, (res["old"][0], res["new"][0], sorted(res["old"][1]), [
                      [p for p, z in zip(a, b) if p != z][:3] for a, b in zip(res["old"][1].values(), res["new"][1].values())]))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("-" * 60)
    if FAILS:
        print("FAIL %d · OK %d" % (len(FAILS), len(OKS)))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("전부 통과: %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
