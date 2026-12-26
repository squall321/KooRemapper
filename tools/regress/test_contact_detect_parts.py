#!/usr/bin/env python3
# contact detect 가 옵션 꼴 *PART 를 보는지 · 짚은 쌍과 이름 고르기를 함께 적었을 때의 뜻을 산출의 면으로 재는 회귀 시험
"""**detect 가 고르는 파트** (2026-12-26 · 다시 검토 7 · 9번).

왜 이 시험이 있나.

  scope: all · include · exclude 는 리더가 파트로 담은 것(맨 `*PART`)에서만 골랐다. `*PART_CONTACT` · `*PART_INERTIA` 로 적은 파트가 끼면 그 파트가 닿은 쌍이 말없이 빠졌고
  (rc 0), include 로 그 이름을 적으면 「맞는 파트가 없다」 였다. PID 로 짚으면 되었다.
  slave · master 를 짚고 include 나 scope: all 을 함께 적으면 짚은 쌍을 말없이 버렸다 — 설명서는 「두 쪽을 짚으면 그 쌍만 본다」 고 적는다.

무엇을 보나(★ 는 옛 바이너리에서 빨갛다) — 네 파트를 z 로 쌓은 덱(BASE · MID · TOP · LID). 단독과 assemble 을 늘 같이 잰다.
  D-1 ★MID 가 `*PART_CONTACT` · `*PART_INERTIA` · `*PART_CONTACT_PRINT` 여도 scope: all · include · exclude 가 맨 `*PART` 덱과 같은 쌍 · 같은 면을 만든다
  D-2 ★같은 것 — LONG=Y 덱 · 파트 카드가 인클루드에 있는 덱 · 접촉의 제목에 파트 이름이 든다
  D-3 옵션 꼴 파트의 이름을 exclude 로 빼면 그 파트만 빠진다
  P-1 ★slave · master 를 둘 다 짚으면 include · scope: all · exclude 를 함께 적어도 그 쌍이고(exclude 는 전에도 그랬다), 쓰지 않은 키를 [WARN] 한 줄로 말한다(단독 · assemble 이 같은 글)
  P-2 ★한쪽만 짚고 scope: all 이면 모든 쌍이고 slave 를 쓰지 않았다고 말한다 · scope: all 과 include 를 함께 적으면 모든 쌍이고 include 를 쓰지 않았다고 말한다
  P-3 다 쓰는 키면 말이 없다

usage: test_contact_detect_parts.py <KooRemapper 바이너리>
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from contact_decks import Runs, deck, detect, ends, lines_of, long_deck, pairs  # noqa: E402

ALL = [((1,), (2,)), ((2,), (3,)), ((3,), (4,))]


def optional(form, body, w=10):
    """MID 의 *PART 를 옵션 꼴로 — 카드를 그 꼴의 줄 수만큼 더한다"""
    row = lambda *v: "".join("%*s" % (w, x) for x in v)
    more = {"*PART_CONTACT": [row(0.2, 0.1)], "*PART_INERTIA": [row(1.0, 1.0, 1.0, 2.0, 0, 0), row(1.0, 0, 0, 1.0, 0, 1.0), row(0, 0, 0, 0, 0, 0)],
            "*PART_CONTACT_PRINT": [row(0.2, 0.1), row(0)]}[form]
    card = row(2, 1, 1)
    old = "*PART\nMID\n" + card
    assert body.count(old) == 1, body[-900:]
    return body.replace(old, "\n".join([form, "MID", card] + more))


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    r = Runs(sys.argv[1], "cdp")
    KEYS = (("scope: all", ALL), ("include: [MID]", ALL[:2]), ("include: [TOP]", ALL[1:]), ("exclude: [BASE]", ALL[1:]), ("exclude: [LID]", ALL[:2]))
    for form in ("*PART_CONTACT", "*PART_INERTIA", "*PART_CONTACT_PRINT"):
        for key, want in KEYS:
            plain = r.run([detect(key)])
            s, a = r.both([detect(key)], body=optional(form, deck()))
            r.check("D-1 ★MID 가 %s · %s — 맨 *PART 와 같은 쌍 %s · 같은 면" % (form, key, want), s[0] == a[0] == 0 and ends(s[1]) == ends(a[1]) == want and
                    pairs(s[1]) == pairs(a[1]) == pairs(plain[1]), (s[0], a[0], ends(s[1]), ends(a[1]), s[2][-300:]))
    for key, want in KEYS[:3]:
        s, a = r.both([detect(key)], body=optional("*PART_CONTACT", long_deck(), 20))
        r.check("D-2 ★LONG=Y 덱의 *PART_CONTACT · %s — %s" % (key, want), s[0] == a[0] == 0 and ends(s[1], 20) == ends(a[1], 20) == want, (s[0], a[0], ends(s[1], 20), ends(a[1], 20), s[2][-300:]))
    whole = optional("*PART_CONTACT", deck())
    card = whole[whole.index("*PART_CONTACT"):whole.index("*PART\nTOP")]
    main_deck, inc = whole.replace(card, "*INCLUDE\ninc.k\n"), "*KEYWORD\n" + card + "*END\n"
    for key, want in KEYS[:3]:
        s, a = r.both([detect(key)], body=main_deck, files={"inc.k": inc})
        r.check("D-2 ★카드가 인클루드에 있는 *PART_CONTACT · %s — %s" % (key, want), s[0] == a[0] == 0 and ends(s[1]) == ends(a[1]) == want, (s[0], a[0], ends(s[1]), ends(a[1]), s[2][-300:]))
    s, a = r.both([detect("scope: all")], body=whole)
    r.check("D-2 ★단독의 접촉 제목에 옵션 꼴 파트의 이름이 든다", s[1].count("MID") >= 3 and "PID2" not in s[1], [l for l in s[1].splitlines() if "MID" in l or "PID2" in l][:6])
    s, a = r.both([detect("exclude: [MID]")], body=whole)
    r.check("D-3 exclude: [MID] — 옵션 꼴 파트만 빠져 TOP-LID 하나", s[0] == a[0] == 0 and ends(s[1]) == ends(a[1]) == ALL[2:], (ends(s[1]), ends(a[1])))

    pair = ["slave: { pid: 1 }", "master: { pid: 2 }"]
    alone = r.run([detect(*pair)])
    for keys in (["include: [LID]"], ["scope: all"], ["exclude: [LID]"], ["scope: all", "include: [LID]", "exclude: [TOP]"], ["include: [LID]", "skip_existing: tied"]):
        s, a = r.both([detect(*(pair + keys))])
        names = " · ".join(k.split(":")[0] for k in keys)
        ws, wa = lines_of(s[2], "쓰지 않았다"), lines_of(a[2], "쓰지 않았다")
        r.check("P-1 %sslave 1 · master 2 + %s — 짚은 쌍 하나 · 같은 면" % ("" if keys[0][:3] == "exc" else "★", " · ".join(keys)), s[0] == a[0] == 0 and ends(s[1]) == ends(a[1]) == ALL[:1] and pairs(s[1]) == pairs(a[1]) == pairs(alone[1]),
                (s[0], a[0], ends(s[1]), ends(a[1]), s[2][-300:]))
        r.check("P-1 ★쓰지 않은 키 %s 를 한 줄로 말한다 — 단독 · assemble 이 같은 글" % names, len(ws) == 1 and ws == wa and names in ws[0], (ws, wa))
    s, a = r.both([detect("scope: all", "slave: { pid: 1 }")])
    ws, wa = lines_of(s[2], "쓰지 않았다"), lines_of(a[2], "쓰지 않았다")
    r.check("P-2 ★slave 만 짚고 scope: all — 모든 쌍이고 slave 를 쓰지 않았다고 말한다", ends(s[1]) == ends(a[1]) == ALL and len(ws) == 1 and ws == wa and "slave" in ws[0], (ends(s[1]), ws, wa))
    s, a = r.both([detect("scope: all", "include: [LID]")])
    ws, wa = lines_of(s[2], "쓰지 않았다"), lines_of(a[2], "쓰지 않았다")
    r.check("P-2 ★scope: all + include — 모든 쌍이고 include 를 쓰지 않았다고 말한다", ends(s[1]) == ends(a[1]) == ALL and len(ws) == 1 and ws == wa and "include" in ws[0], (ends(s[1]), ws, wa))
    for keys in (["scope: all"], ["include: [MID]", "exclude: [TOP]"], ["exclude: [LID]", "skip_existing: tied"], pair, ["scope: all", "exclude: [LID]"]):
        s, a = r.both([detect(*keys)])
        r.check("P-3 %s — 다 쓰는 키라 말이 없다" % " · ".join(keys), s[0] == a[0] == 0 and not lines_of(s[2], "쓰지 않았다") and not lines_of(a[2], "쓰지 않았다"), s[2][-300:])
    return r.done()


if __name__ == "__main__":
    sys.exit(main())
