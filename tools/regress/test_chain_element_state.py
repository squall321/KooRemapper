#!/usr/bin/env python3
# 요소식 · 차수 · 변환 옵션을 바꾸는 단계의 사슬이 나눠 돌린 것과 같은지 재는 회귀 시험
"""한 번에 돌린 사슬 = 나눠 돌린 두 걸음 (2026-12-26 · 미룬 결함 34 · 50 · 55 · 56 · 76번).

왜 이 시험이 있나 — 앞 단계가 바꾼 섹션이나 요소를 뒤 단계가 덱의 원문대로 읽어, 한 번에 돌리면 rc 0 으로 다른 덱이 나갔다.

무엇을 보나(★ 는 옛 바이너리에서 빨갛다). 번호를 뺀 꼴(요소의 키워드 · 파트 · 절점 자리, 파트의 섹션 키워드와 ELFORM)로 견준다.
  K-1 ★disconnect full 뒤의 elform(34번) — 페리다이나믹 섹션은 두 걸음처럼 그대로고 [WARN] 이 *SECTION_SOLID_PERI 를 말한다. 섹션을 나눠 쓰는 꼴 · 파트 하나만 고른 꼴
  K-2 ★quad8 · hex20 뒤의 replace(50번) — 아무도 쓰지 않는 절점이 없고 두 걸음과 같다
  K-3 ★변환 옵션 파트(_H8TOH20 · _H8TOH27 · _TET4TOTET10)의 elform 1 · 10 과 refine · split · merge(55번) — 앞뒤 어느 차례든 두 걸음과 같고, 1차 ELFORM 아래 옵션이 남지
      않는다. elform → refine 과 merge → elform(합친 파트는 새 번호다)은 rc 1 로 멈추고 까닭을 말한다(사용자 결정 F2-2)
  K-4 ★_H8TOH20 · 맨 육면체 파트의 hex20 다음 split(56번) — 한 번에도 rc 1 · 산출 없음
  K-5 ★변환 옵션 파트를 merge 한 섹션(55번) — 옵션이 요구하는 ELFORM(23 · 24). assemble 과 단독
  K-6 ★섹션을 나눠 쓰는 맨 20 절점 파트의 elform 23 다음 restack(76번) — rc 1 의 까닭이 「20 절점 고차 요소 파트」 다

usage: test_chain_element_state.py <KooRemapper 바이너리>
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import HEXM, SIX, STEEL, Case, Deck, Grid, deck, elform, rows, step, warned  # noqa: E402

LOW = {1, 2, 10, 13}


def parts(n, secs, ef, body, g, kw="*ELEMENT_SOLID"):
    cards = []
    for p in range(1, n + 1):
        cards += ["*PART", "p%d" % p, ("c", p, secs[p - 1], 1)]
    for s in sorted(set(secs)):
        cards += ["*SECTION_SOLID", ("c", s, ef)] if kw.startswith("*ELEMENT_SOLID") else ["*SECTION_SHELL", ("c", s, ef, "1.0", 3), ("c",) + ("0.4",) * 4]
    return deck(cards + STEEL + [kw] + body, g)


def option(opt, ef):
    """변환 옵션 파트 하나 — 2 x 1 x 2 육면체(사면체 옵션이면 여섯씩 나눈 사면체)"""
    g, body = Grid(), []
    for x in range(2):
        for z in range(2):
            h = g.hexa(x, 0, z)
            for ns in ([[h[a] for a in t] + [h[t[3]]] * 4 for t in SIX] if "TET" in opt else [h]):
                body += rows(len(body) // 2 + 1, 1, ns, True)
    return parts(1, [1], ef, body, g, "*ELEMENT_SOLID" + opt)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    c = Case(sys.argv[1], "chain_state")

    def same(first, second, rc=0):
        """한 번 = 두 걸음 — 어긋난 까닭(빈 글이면 같다) · 한 번의 결과"""
        one, two = c.both("m.k", first, second)
        if (one[0], two[0]) != (rc, rc):
            return "rc %d · 두 걸음 %d(바라는 %d) %s" % (one[0], two[0], rc, one[1][-300:]), one, two
        if rc:
            return "" if one[2] is None else "산출이 있다", one, two
        a, b = one[2].shape(), two[2].shape()
        return ("" if a == b else "꼴이 다르다 — %s / %s" % ([x[:2] for x in a[0]][:3] + a[1], [x[:2] for x in b[0]][:3] + b[1])), one, two
    bad = []
    for secs in ([1, 1, 1], [1, 2, 3], [1, 1, 2]):
        g = Grid()
        c.put("m.k", parts(3, secs, 2, [r for p in (1, 2, 3) for i in range(2) for r in rows(10 * p + i, p, g.hexa(i, 0, 2 * p))], g))
        for cut in ("1, 2, 3", "1, 2", "2"):
            for pid in (0, 1, 2):
                why, one, _ = same("  - type: disconnect\n    target_pids: [%s]\n    mode: full\n" % cut, elform(1, pid))
                hit = pid == 0 or str(pid) in cut.split(", ")
                if why or (hit and not warned(one[1], "SECTION_SOLID_PERI")):
                    bad.append((secs, cut, pid, why or "[WARN] 이 없다"))
    c.check("K-1 ★disconnect full → elform 1 — 섹션 꼴 셋 × 뗀 파트 셋 × 고른 파트 셋 모두 두 걸음과 같다 · [WARN]", not bad, bad[:3])
    for solid, name in ((False, "quad8"), (True, "hex20")):
        g, d, b = Grid(), Grid(), Grid()
        body = [r for i in range(5) for r in rows(i + 1, 1 if i < 3 else 2, g.hexa(i, 0, 0) if solid else g.quad(i, 0, 0))]
        c.put("m.k", parts(2, [1, 2], 1 if solid else 2, body, g, "*ELEMENT_SOLID" if solid else "*ELEMENT_SHELL"))
        c.put("det.k", deck(["*ELEMENT_SOLID"] + [r for i in range(6) for r in rows(i + 1, 1, d.hexa(i * 0.5, 0, 0, 0.5, 1, 0.5))], d))
        c.put("bent.k", deck(["*ELEMENT_SHELL"] + [r for i in range(3) for r in rows(i + 1, 1, b.quad(i, 0, 0))], b))
        for pid in (1, 0):
            low = elform(1) if solid else ""   # hex20 은 섹션도 23 으로 — replace 가 넣는 1차 요소의 섹션으로 되돌린다
            one = c.op("m.k", step(name, pid) + step("replace", 1, detail_flat="det.k", shell_bent="bent.k") + low, "one")
            c.check("K-2 ★%s(%s) → replace — 아무도 쓰지 않는 절점이 없다" % (name, "PID 1" if pid else "전부"), one[0] == 0 and not one[2].loose(), (one[0], one[2] and one[2].loose(), one[1][-300:]))
    after = {"refine": step("refine", 1, ratio=2), "split": step("split", 1), "merge": step("merge", 1, direction="z")}
    for opt, ef, low in (("_H8TOH20", 23, 1), ("_H8TOH27", 24, 1), ("_TET4TOTET10", 16, 10)):
        c.put("m.k", option(opt, ef))
        bad = []
        for name in ("refine",) if "TET" in opt else after:
            for order in ((elform(low), after[name]), (after[name], elform(low))):
                why, one, _ = same(*order)
                if (name, order[0] == elform(low)) in (("refine", True), ("merge", False)):
                    why = "" if one[0] == 1 and one[2] is None and ("둘로 나눠" in one[1] or "앞 단계가 모두 지웠다" in one[1]) else why or "멈추지 않았다"
                left = [kw for kw, pid, _ in one[2].elems.values() if ("TOH" in kw or "TOTET" in kw) and one[2].elform(pid) in LOW] if one[2] else []
                if why or left:
                    bad.append((name, "elform 먼저" if order[0] == elform(low) else "elform 나중", why, left[:1]))
        c.check("K-3 ★%s 파트 · elform %d 과 %s — 두 걸음과 같거나 까닭을 말하며 멈추고, 옵션이 남지 않는다" % (opt, low, "refine" if "TET" in opt else "refine · split · merge"), not bad, bad[:3])
    for opt, ef in (("_H8TOH20", 23), ("", 1)):
        c.put("m.k", option(opt, ef))
        why, one, two = same(step("hex20", 1), after["split"], 1)
        c.check("K-4 %s%s 파트 · hex20 → split — 한 번에도 두 걸음에도 rc 1 · 산출 없음" % ("★" if opt else "", opt or "맨 육면체"), not why, why)
    for opt, ef in (("_H8TOH20", 23), ("_H8TOH27", 24)):
        c.put("m.k", option(opt, ef))
        rc, log, d = c.op("m.k", after["merge"])
        c.put("g.yaml", "model: m.k\noutput: g.k\ndirection: z\nmethod: voigt\nmerge:\n  - pids: [1]\n    name: G0\n")
        rc2, log2 = c.run("merge", "g.yaml")
        got = [sorted({(v[0], x.elform(v[1])) for v in x.elems.values()}) if x else None for x in (d, Deck(c.path("g.k")) if rc2 == 0 else None)]
        c.check("K-5 ★%s 파트의 merge — 섹션 ELFORM %d · assemble · 단독" % (opt, ef), rc == rc2 == 0 and got == [[("*ELEMENT_SOLID" + opt, ef)]] * 2, (rc, rc2, got, log[-200:], log2[-200:]))
    g = Grid()
    body = [r for p in (1, 2) for i in range(2) for r in rows(10 * p + i, p, (lambda h: h + g.mids(h, HEXM))(g.hexa(i, 0, 5 * p)), True)]
    c.put("m.k", parts(2, [1, 1], 23, body, g))
    layer = step("restack", 1) + "    layers:\n      - thickness: 1.0\n        num_elements: 3\n        material_card: |\n          *MAT_ELASTIC\n                   7    1.0e-9    1000.0       0.3\n"
    why, one, two = same(elform(23), layer, 1)
    c.check("K-6 ★나눠 쓰는 섹션의 20 절점 파트 · elform 23 → restack — rc 1 의 까닭이 고차 요소다", not why and "20 절점 고차 요소 파트" in one[1] and "왕복 검증" not in one[1], why or one[1][-400:])
    return c.done()


if __name__ == "__main__":
    sys.exit(main())
