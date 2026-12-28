#!/usr/bin/env python3
# contact create 의 as_segment · facing 이 파트를 여럿 적은 쪽에서도 적은 대로 되는지 보는 회귀 — 단독 · assemble
"""세그먼트로 거는 쪽(2026-12-26).

  단독 contact 는 `pids` 로 적은 쪽의 `as_segment: true` 를 쓰지 않고 파트 세트를 냈다(rc 0 · 말 없음). assemble 은 그 파트들의 겉면을 담았다.
  `facing` 은 양쪽이 파트 하나씩일 때만 쓰는데, 못 쓰는 자리에 적어도 두 길 모두 말이 없었다.
  S  pids 하나 · 여럿 — 세그먼트 세트가 파트마다 pid 로 만든 것의 합이다 · 단독과 assemble 이 같다
  F  facing — pids 하나면 pid 와 같다 · 파트가 여럿이거나 한쪽만 적으면 겉면 전부이고 [WARN] 한 줄 · 제대로 적으면 말이 없다
  O  단일 면 형 — slave 의 세그먼트 세트를 SURFA 로 쓴다. 단독은 세트를 지어 놓고 파트 세트를 가리켜, 그 세트를 아무도 쓰지 않았다(2026-12-28)
사용: python3 -B tools/regress/test_contact_segment_sides.py <KooRemapper 바이너리>
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from contact_decks import Runs, blocks, contacts, deck, lines_of  # noqa: E402

SEG, FACE = "as_segment: true", "facing: true"


def create(slave, master):
    side = lambda w: "{ %s }" % ", ".join(w)
    return [["action: create", "type: automatic_surface_to_surface", "slave: " + side(slave), "master: " + side(master)]]


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    r = Runs(sys.argv[1], "ctseg")

    def new(slave, master, asm):
        """(rc, 만든 접촉의 두 쪽, facing 을 쓰지 않았다는 줄 수)"""
        rc, text, log = r.run(create(slave, master), asm)
        sides = [s for title, s in contacts(text or "") if title != "old"]
        return rc, sides[-1] if sides else None, len(lines_of(log, "facing", "만 쓴다")), log

    base = sum(k.startswith(("*SET_PART", "*SET_SEGMENT")) for k, _ in blocks(deck()))
    try:
        for asm in (False, True):
            way = "assemble" if asm else "단독"
            one = {p: new(("pid: %d" % p, SEG), ("pid: 4", SEG), asm)[1] for p in (1, 2)}
            r.check("%s — 전제: pid 로 적은 쪽은 그 파트의 겉면이다" % way, all(v and isinstance(v[0], frozenset) and len(v[0]) == 16 for v in one.values()), one)
            for text, want in (("pids: [1]", one[1][0]), ("pids: [1, 2]", one[1][0] | one[2][0])):
                rc, s, w, log = new((text, SEG), ("pid: 4", SEG), asm)
                r.check("★S %s — slave %s · as_segment: 파트들의 겉면을 담은 세그먼트 세트" % (way, text), rc == 0 and s and s[0] == want and s[1] == one[1][1] and w == 0, (rc, s, log[-300:]))
                rc, s, w, log = new(("pid: 4", SEG), (text, SEG), asm)
                r.check("★S %s — master %s · as_segment" % (way, text), rc == 0 and s and s[1] == want and s[0] == one[1][1] and w == 0, (rc, s, log[-300:]))
            for text, keys, want in (("pids: [1, 2] · as_segment", (SEG,), one[1][0] | one[2][0]), ("pids: [1, 2]", (), None)):
                rc, out, log = r.run([["action: create", "type: automatic_single_surface", "slave: { %s }" % ", ".join(("pids: [1, 2]",) + keys)]], asm)
                s = [v for title, v in contacts(out or "") if title != "old"]
                sets = [int(d[0][:10]) for k, d in blocks(out or "") if k.startswith(("*SET_PART", "*SET_SEGMENT"))]
                r.check("%sO %s — 단일 면 %s: %s" % ("★" if want and not asm else "", way, text, "세그먼트 세트를 가리키고 안 쓰는 세트가 없다" if want else "전제: 파트 세트"),
                        rc == 0 and s and (s[-1][0] == want if want else s[-1][0][0] == 2) and s[-1][1] == (0, 0) and len(sets) == len(set(sets)) == base + 1, (rc, s[-1:], sets, log[-300:]))
            near = new(("pid: 1", SEG, FACE), ("pid: 2", SEG, FACE), asm)
            r.check("F %s — 전제: 마주 보는 면만 담고 말이 없다" % way, near[0] == 0 and near[1] and len(near[1][0]) < 16 and near[2] == 0, near[:3])
            got = new(("pids: [1]", SEG, FACE), ("pids: [2]", SEG, FACE), asm)
            r.check("★F %s — pids 하나씩은 pid 와 같다" % way, got[:3] == near[:3], got[:3])
            for name, s, m in (("파트가 둘", ("pids: [1, 2]", SEG, FACE), ("pid: 4", SEG, FACE)), ("한쪽만", ("pid: 1", SEG, FACE), ("pid: 2", SEG)), ("as_segment 없이", ("pid: 1", FACE), ("pid: 2", FACE))):
                got = new(s, m, asm)
                r.check("★F %s — %s: 겉면 전부로 만들고 [WARN] 한 줄" % (way, name), got[0] == 0 and got[1] and got[2] == 1, got[:3])
    finally:
        rc = r.done()
    return rc


if __name__ == "__main__":
    sys.exit(main())
