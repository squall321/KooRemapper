#!/usr/bin/env python3
# contact detect 의 skip_existing · subtract_existing 이 이미 있는 접촉을 꼴마다 알아보는지 산출의 접촉 쌍 · 면으로 재는 회귀 시험
"""**이미 있는 접촉을 알아보기** (2026-12-26 · 다시 검토 6 · 11 · 12번).

왜 이 시험이 있나.

  skip_existing 은 적은 글자를 `tied` · `all` 과만 견주어, `true` · `All` 을 적으면 아무것도 건너뛰지 않고 이미 있는 쌍에 접촉을 하나 더 만들었다(rc 0).
  그리고 두 면을 파트 · 파트 세트 · 세그먼트 세트로 건 접촉만 알아봤다 — 단일 면 접촉(SURFA 가 비면 모든 파트) · SURFATYP 5(모든 파트) · 6(뺀 파트 세트) · 절점 세트 · 셸 세트로 건
  접촉은 없는 것으로 봤다. 같은 목록의 앞 동작이 막 만든 접촉도 보지 못했다(두 번에 나눠 돌리면 봤다).

무엇을 보나(★ 는 옛 바이너리에서 빨갛다) — 네 파트를 z 로 쌓은 덱. 단독과 assemble 을 늘 같이 잰다.
  W-1 ★true · yes · on · 1 · All · ALL 은 all, Tied 는 tied, false · no · none · off · 0 은 적지 않은 것과 같다
  W-2 ★모르는 낱말은 두 길 모두 rc 1 이고 산출이 없다 — 까닭에 그 낱말과 고를 낱말이 있다
  E-1 ★꼴마다 — 덮인 쌍만 건너뛴다(all) · 묶는 접촉일 때만 건너뛴다(tied)
  E-2 ★힘만 재는 접촉(FORCE_TRANSDUCER)은 막은 것이 아니다 · 가리키는 세트가 없는 접촉은 견주지 못했다고 [WARN] 으로 말한다
  E-3 ★subtract_existing — 절점 세트 · 반쪽 세그먼트로 묶은 면만 빼고, 묶지 않은 나머지 면은 남긴다
  C-1 ★한 목록 안의 create → detect 가 방금 만든 접촉을 본다(단독 · assemble 한 op · 두 op) — 두 번에 나눠 돌린 것과 같은 쌍
  C-2 ★한 목록 안의 remove → detect 는 지운 접촉을 치지 않는다 · C-3 ★LONG=Y 덱에서도
  I-1 ★인클루드 안의 접촉 · 세트도 본다(폭이 다른 파일 · 중첩까지) · I-2 ★subtract_existing 도 · I-3 ★remove 와 함께여도 · I-4 ★읽지 못한 인클루드는 [WARN] 으로 말한다

usage: test_contact_skip_existing.py <KooRemapper 바이너리>
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from contact_decks import Runs, contacts, deck, detect, lines_of, long_deck, made  # noqa: E402

ALL = [((1,), (2,)), ((2,), (3,)), ((3,), (4,))]


def card(kind, a, ta, b, tb, w=10, cid=5):
    row = lambda *v: "".join("%*s" % (w, x) for x in v)
    return "*CONTACT_%s_ID\n%s\n%s\n\n\n" % (kind, row(cid) + "old", row(a, b, ta, tb))


def group(kw, sid, ids, w=10):
    row = lambda *v: "".join("%*s" % (w, x) for x in v)
    return "%s\n%s\n%s\n" % (kw, row(sid), "\n".join(row(*ids[i:i + 8]) for i in range(0, len(ids), 8)))


def faces(pid, top):
    """파트의 윗면(또는 아랫면) 네 장 — deck() 은 파트마다 절점 18 개(아래 9 · 위 9)"""
    o = 18 * (pid - 1) + (9 if top else 0)
    return [(o + 1 + i + 3 * j, o + 2 + i + 3 * j, o + 5 + i + 3 * j, o + 4 + i + 3 * j) for j in (0, 1) for i in (0, 1)]


def segs(sid, quads):
    return "*SET_SEGMENT\n%10d\n" % sid + "".join("".join("%10d" % n for n in q) + "\n" for q in quads)


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    r = Runs(sys.argv[1], "cse")
    put = lambda text, body=None: (body or deck()).replace("*END", text + "*END")
    tied = put(card("TIED_SURFACE_TO_SURFACE", 1, 3, 2, 3))
    plain = put(card("AUTOMATIC_SURFACE_TO_SURFACE", 1, 3, 2, 3))

    was = ("all", "tied", "false", "no", "none", "off", "0")   # 옛 바이너리도 맞던 낱말
    for word, body, want in [(w, plain, ALL[1:]) for w in ("all", "true", "yes", "on", "1", "All", "ALL", "True", '"true"')] + [(w, plain, ALL) for w in ("tied", "false", "no", "none", "off", "0")] + \
                            [(w, tied, ALL[1:]) for w in ("Tied", "TIED", "true")]:
        s, a = r.both([detect("scope: all", "skip_existing: " + word)], body=body)
        r.check("W-1 %sskip_existing: %s — %s 접촉이 있는 덱에 %d 쌍" % ("" if word in was else "★", word, "묶는" if body is tied else "보통", len(want)), s[0] == a[0] == 0 and made(s[1]) == made(a[1]) == want,
                (s[0], a[0], made(s[1]), made(a[1]), s[2][-200:]))
    for word in ("tide", "everything", "2"):
        s, a = r.both([detect("scope: all", "skip_existing: " + word)], body=tied)
        why = [[l for l in x[2].splitlines() if "[ERROR]" in l and "skip_existing" in l] for x in (s, a)]
        r.check("W-2 ★skip_existing: %s — 두 길 모두 rc 1 · 산출 없음 · 고를 낱말을 말한다" % word, (s[0], a[0], s[1], a[1]) == (1, 1, None, None) and
                all(len(w) == 1 and word in w[0] and "tied" in w[0] and "all" in w[0] for w in why), (s[0], a[0], why))

    P12 = group("*SET_PART_LIST", 7, [1, 2])
    FORMS = [  # (이름, 카드, 덮는 쌍, 묶는 접촉인가)
        ("단일 면 · SURFA 0(모든 파트)", card("AUTOMATIC_SINGLE_SURFACE", 0, 0, 0, 0), ALL, False),
        ("단일 면 · SURFATYP 5", card("AUTOMATIC_SINGLE_SURFACE", 0, 5, 0, 0), ALL, False),
        ("단일 면 · AUTOMATIC_GENERAL", card("AUTOMATIC_GENERAL", 0, 0, 0, 0), ALL, False),
        ("단일 면 · 파트 세트 {1, 2}", P12 + card("AUTOMATIC_SINGLE_SURFACE", 7, 2, 0, 0), ALL[:1], False),
        ("단일 면 · 뺀 파트 세트 {1, 2}(SURFATYP 6)", P12 + card("AUTOMATIC_SINGLE_SURFACE", 7, 6, 0, 0), ALL[2:], False),
        ("단일 면 · 묶는 꼴(_TIED) · 파트 세트 {1, 2}", P12 + card("AUTOMATIC_SINGLE_SURFACE_TIED", 7, 2, 0, 0), ALL[:1], True),
        ("두 면 · 파트 2 와 모든 파트(SURFBTYP 5)", card("AUTOMATIC_SURFACE_TO_SURFACE", 2, 3, 0, 5), ALL[:2], False),
        ("절점 세트(SURFATYP 4) · 파트 1 의 윗면", group("*SET_NODE_LIST", 7, list(range(10, 19))) + card("TIED_NODES_TO_SURFACE", 7, 4, 2, 3), ALL[:1], True),
        ("뺀 파트 세트 {3, 4}(SURFATYP 6) 와 파트 2", group("*SET_PART_LIST", 7, [3, 4]) + card("TIED_SURFACE_TO_SURFACE", 7, 6, 2, 3), ALL[:1], True),
        ("세그먼트 세트", segs(7, faces(1, True)) + segs(8, faces(2, False)) + card("TIED_SURFACE_TO_SURFACE", 7, 0, 8, 0), ALL[:1], True),
    ]
    for name, text, cover, isTied in FORMS:
        body = put(text)
        for word in ("all", "tied"):
            want = [p for p in ALL if p not in cover] if word == "all" or isTied else ALL
            s, a = r.both([detect("scope: all", "skip_existing: " + word)], body=body)
            old = name in ("세그먼트 세트",) or want == ALL
            r.check("E-1 %s%s · %s — 새 접촉 %s" % ("" if old else "★", name, word, want), s[0] == a[0] == 0 and made(s[1]) == made(a[1]) == want, (s[0], a[0], made(s[1]), made(a[1]), s[2][-300:]))
    body = put(card("FORCE_TRANSDUCER_PENALTY", 1, 3, 2, 3))
    s, a = r.both([detect("scope: all", "skip_existing: all")], body=body)
    r.check("E-2 ★힘만 재는 접촉은 막은 것이 아니다 — 세 쌍", s[0] == a[0] == 0 and made(s[1]) == made(a[1]) == ALL, (made(s[1]), made(a[1])))
    body = put(card("TIED_SURFACE_TO_SURFACE", 77, 2, 2, 3))
    s, a = r.both([detect("scope: all", "skip_existing: tied")], body=body)
    ws, wa = lines_of(s[2], "풀지 못했다"), lines_of(a[2], "풀지 못했다")
    r.check("E-2 ★없는 세트 77 을 가리키는 접촉 — 세 쌍이고 견주지 못했다고 말한다", made(s[1]) == made(a[1]) == ALL and len(ws) == 1 and ws == wa and "CONTACT_TIED" in ws[0], (made(s[1]), ws, wa))

    top1, bot2 = faces(1, True), faces(2, False)
    near = next(c for t, c in contacts(r.run([detect("scope: all")])[1]) if all(max(n for q in f for n in q) <= 36 for f in c))   # 1 · 2 의 닿은 면(옆면의 이웃까지)
    for name, text in (("절점 세트로 묶은 반쪽", group("*SET_NODE_LIST", 7, sorted({n for q in top1[:2] for n in q})) + card("TIED_NODES_TO_SURFACE", 7, 4, 2, 3)),
                       ("세그먼트 세트로 묶은 반쪽", segs(7, top1[:2]) + segs(8, bot2[:2]) + card("TIED_SURFACE_TO_SURFACE", 7, 0, 8, 0)),
                       ("한쪽만 세그먼트 세트인 반쪽", segs(7, top1[:2]) + card("TIED_SURFACE_TO_SURFACE", 7, 0, 2, 3))):
        body = put(text)
        s, a = r.both([detect("scope: all", "subtract_existing: true")], body=body)
        left = {side - set(map(frozenset, top1[:2] + bot2[:2])) for side in near}
        new = [[set(c) for t, c in contacts(x[1] or "") if t != "old" and all(isinstance(f, frozenset) and max(n for q in f for n in q) <= 36 for f in c)] for x in (s, a)]
        r.check("E-3 %s%s — 1 · 2 의 새 접촉은 두 쪽에서 묶은 두 장씩만 뺀 것" % ("" if name.startswith("세그먼트") else "★", name), s[0] == a[0] == 0 and new == [[left], [left]] and
                made(s[1]) == made(a[1]) == ALL, (new, made(s[1]), made(a[1]), s[2][-300:]))

    create = ["action: create", "type: tied", "slave: { pid: 1 }", "master: { pid: 2 }"]
    for w, body in ((10, deck()), (20, long_deck())):
        for keys, want in ((["skip_existing: tied"], ALL[1:]), (["skip_existing: all"], ALL[1:]), (["subtract_existing: true"], ALL[1:])):
            first = r.run([create], body=body)[1]
            two = r.run([detect("scope: all", *keys)], body=first)
            got = {"단독 한 목록": r.run([create, detect("scope: all", *keys)], body=body), "assemble 한 op": r.run([create, detect("scope: all", *keys)], asm=True, body=body),
                   "assemble 두 op": r.run([create, detect("scope: all", *keys)], asm=True, body=body, ops=True)}
            for name, g in got.items():
                r.check("%s %screate → detect(%s) · %s%s — 묶은 쌍은 다시 만들지 않는다" % ("C-3" if w == 20 else "C-1", "" if "두 op" in name else "★", keys[0], name, " · LONG=Y" if w == 20 else ""),
                        g[0] == two[0] == 0 and made(g[1], w) == made(two[1], w) == want and len(contacts(g[1], w)) == 3, (g[0], made(g[1], w), made(two[1], w), len(contacts(g[1], w)), g[2][-300:]))
    remove = ["action: remove", "contact_index: 0"]
    s = r.run([remove, detect("scope: all", "skip_existing: tied")], body=tied)   # assemble 의 contact 에는 remove 가 없다
    r.check("C-2 ★remove → detect — 지운 접촉은 치지 않아 세 쌍을 만든다", s[0] == 0 and made(s[1]) == ALL and len(contacts(s[1])) == 3, (s[0], made(s[1]), s[2][-300:]))

    # 인클루드 안의 접촉 — 접촉과 그 세트가 어느 파일에 있든 같은 덱이다. 기대값은 같은 카드를 주 덱에 적었을 때와 같다
    PAIR = card("TIED_SURFACE_TO_SURFACE", 7, 2, 2, 3)                          # 파트 세트 7 = {1} 과 파트 2
    SET1, HALF = group("*SET_PART_LIST", 7, [1]), segs(7, top1[:2]) + segs(8, bot2[:2]) + card("TIED_SURFACE_TO_SURFACE", 7, 0, 8, 0)
    inc = lambda text, long="": "*KEYWORD%s\n%s*END\n" % (long, text)
    main_ = lambda text="": put(text + "*INCLUDE\ni.k\n")
    PLACES = [("인클루드 안의 접촉", main_(), {"i.k": inc(card("TIED_SURFACE_TO_SURFACE", 1, 3, 2, 3))}), ("인클루드 안의 접촉과 세트", main_(), {"i.k": inc(SET1 + PAIR)}),
              ("인클루드의 접촉 · 주 덱의 세트", main_(SET1), {"i.k": inc(PAIR)}), ("주 덱의 접촉 · 인클루드의 세트", main_(PAIR), {"i.k": inc(SET1)}),
              ("LONG=Y 인클루드", main_(), {"i.k": inc(group("*SET_PART_LIST", 7, [1], 20) + card("TIED_SURFACE_TO_SURFACE", 7, 2, 2, 3, 20), " LONG=Y")}),
              ("중첩한 인클루드", main_(), {"i.k": inc("*INCLUDE\nj.k\n"), "j.k": inc(SET1 + PAIR)})]
    for name, body, files in PLACES:
        for word, want in (("tied", ALL[1:]), ("all", ALL[1:]), ("false", ALL)):
            s, a = r.both([detect("scope: all", "skip_existing: " + word)], body=body, files=files)
            r.check("I-1 %s%s · %s — 새 접촉 %d 쌍" % ("★" if want != ALL else "", name, word, len(want)), s[0] == a[0] == 0 and made(s[1]) == made(a[1]) == want, (s[0], a[0], made(s[1]), made(a[1]), s[2][-300:], a[2][-300:]))
    s, a = r.both([detect("scope: all", "subtract_existing: true")], body=main_(), files={"i.k": inc(HALF)})
    ref = r.run([detect("scope: all", "subtract_existing: true")], body=put(HALF))[1]
    new = lambda text: sorted(str(sorted(sorted(sorted(q) for q in f) for f in c)) for t, c in contacts(text or "") if t != "old")
    r.check("I-2 ★subtract_existing — 인클루드에서 묶은 반쪽을 뺀 면이 주 덱에 적었을 때와 같다", s[0] == a[0] == 0 and new(s[1]) == new(a[1]) == new(ref) != new(r.run([detect("scope: all")], body=main_(), files={"i.k": inc(HALF)})[1]), (new(s[1]), new(ref)))
    s = r.run([["action: remove", "contact_index: 0"], detect("scope: all", "skip_existing: tied")], body=main_(card("TIED_SURFACE_TO_SURFACE", 3, 3, 4, 3)), files={"i.k": inc(card("TIED_SURFACE_TO_SURFACE", 1, 3, 2, 3))})
    r.check("I-3 ★지우기로 한 주 덱의 접촉만 치지 않고 인클루드의 접촉은 친다", s[0] == 0 and made(s[1]) == ALL[1:], (s[0], made(s[1]), s[2][-300:]))
    s, a = r.both([detect("scope: all", "skip_existing: tied")], body=main_())
    says = [[l for l in lines_of(x[2], "읽지 못한 *INCLUDE", "견주지 않았다")] for x in (s, a)]
    r.check("I-4 ★인클루드 파일이 없으면 그 안의 접촉은 견주지 않았다고 말한다 — 새 접촉은 세 쌍", made(s[1]) == made(a[1]) == ALL and [len(x) for x in says] == [1, 1], (s[0], a[0], made(s[1]), made(a[1]), says))
    return r.done()


if __name__ == "__main__":
    sys.exit(main())
