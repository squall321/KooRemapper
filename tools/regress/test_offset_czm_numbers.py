#!/usr/bin/env python3
# offset 의 응집 층(connection_mode: czm)이 있는 재질을 가리키고 번호가 겹치지 않는지 재는 회귀 시험
"""offset 의 응집 층 — 재질과 번호 (2026-12-26 · 미룬 결함 58번).

왜 이 시험이 있나.

  czm 층의 재질 카드를 주지 않으면 응집 파트가 정의되지 않은 MID 를 가리키는 덱을 rc 0 으로 냈다. 응집 파트의 섹션 번호는 「최대 + 2」 로 어림해, matswap 이 더한
  섹션이나 이름표 번호와 겹쳤다. 적어 준 번호가 이미 쓰이는 번호여도 말이 없었고, dual_offset 은 czm_mid 를 버렸다.

무엇을 보나(★ 는 옛 바이너리에서 빨갛다).
  Z-1 ★응집 재질이 없다 — rc 1 · 산출 없음 · 두 길(czm_material_card · czm_mid)을 말한다. 솔리드 · 두께 셸 · 단독
  Z-2 카드를 주면 rc 0 이고 strict 를 지난다 · czm_mid 로 덱에 있는 재질을 가리켜도 같다. ★덱에 없는 czm_mid 는 rc 1
  Z-3 ★matswap 뒤의 두께 셸 czm · 덱이 이미 쓰는 SECID 2 · 두 층 · dual_offset — 파트 · 섹션 · 재질 번호가 겹치지 않고 모두 정의되어 있다
  Z-4 ★이미 쓰는 번호를 적으면 rc 1 · 산출 없음 · 그 칸의 이름을 말한다(new_secid · new_mid · czm_part_id · czm_mid + 카드)
  Z-5 ★dual_offset 도 czm_mid 를 쓴다
  Z-6 ★한 키워드 아래 쌓인 둘째 응집 재질(한 벌이 몇 줄인지 모르는 꼴)을 czm_mid 로 — rc 0 · 응집 파트가 그 번호 · [WARN] 이 번호를 말한다. 첫 재질은 말이 없다
  Z-7 ★그 둘째 번호를 new_mid 나 czm_mid + 카드로 — rc 0 · [WARN] 이 재질이 둘이 될 수 있음을 말한다(카드를 읽은 번호는 Z-4 대로 rc 1)
  Z-8 ★대상 둘에 czm_mid + 카드 — rc 1 의 글이 말하는 두 길(czm_mid 를 뺀다 · offset 을 나누고 둘째부터 카드를 뺀다)이 둘 다 rc 0 이다
  Z-9 ★한 벌이 몇 줄인지 모르는 섹션 카드의 뒤쪽 줄에 있는 번호를 new_secid 로 — rc 0 · [WARN] 이 번호를 말한다. 없는 번호는 말이 없다

usage: test_offset_czm_numbers.py <KooRemapper 바이너리>
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import STEEL, Case, Grid, deck, rows  # noqa: E402

MAT = "    material_card: |\n      *MAT_ELASTIC\n           @MID@    1.0e-9    1000.0       0.3\n"
MATS = "    material_cards:\n" + "      - |\n        *MAT_ELASTIC\n             @MID@    1.0e-9    1000.0       0.3\n" * 2
CZM = "    czm_material_card: |\n      *MAT_COHESIVE_MIXED_MODE\n           @MID@       1.0         0       0.0     1.0E6     1.0E6       1.0       2.0\n             1.0      50.0      30.0\n"
DUAL = "    prestress_mode: dual_offset\n    inner_offset: -0.1\n    outer_offset: 0.5\n"
BUNDLE = "*PARAMETER\nI MID1             1I SECID1           1\nI PID1             1\n*MAT_ELASTIC\n     &MID1 7.850E-09    7000.0       0.3\n%s\n   &SECID1         1       1.0         3\n*PART\nnew\n     &PID1   &SECID1     &MID1\n*END\n"


def make(tshell=False, secid=1):
    g = Grid()
    sec = ["*SECTION_TSHELL", ("c", secid, 1, "1.0", 3), ""] if tshell else ["*SECTION_SOLID", ("c", secid, 1)]
    return deck(["*PART", "a", ("c", 1, secid, 1)] + sec + STEEL + ["*ELEMENT_TSHELL" if tshell else "*ELEMENT_SOLID"] + [r for i in range(3) for r in rows(i + 1, 1, g.hexa(i, 0, 0))], g)


def offset(extra="", mat=MAT, kind="solid", thick=0.5):
    return ("  - type: offset\n    source_pid: 1\n    thickness: %s\n    offset_direction: +z\n    num_layers: 1\n    element_type: %s\n    connection_mode: czm\n" % (thick, kind)) + mat + extra


def heads(text, key):
    """그 키워드 묶음마다 첫 번호 — 겹침을 보려고 목록 그대로"""
    out, L = [], [l for l in text.split("\n") if l[:1] != "$"]
    for i, l in enumerate(L):
        if l.startswith(key) and not l.startswith("*PART_"):
            j = i + 1 + (l.split()[0].endswith("_TITLE") or l.startswith("*PART"))
            out.append(L[j][:10].strip())
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    c = Case(sys.argv[1], "offset_czm")
    top = "material:\n  E: 1000.0\n  nu: 0.3\n"

    def sound(d, new):
        """섹션 · 재질 · 파트 번호가 겹치지 않고 파트가 가리키는 것이 다 있다"""
        if d is None:
            return "산출이 없다"
        ids = {k: heads(d.text, k) for k in ("*SECTION", "*MAT", "*PART")}
        dup = {k: v for k, v in ids.items() if len(v) != len(set(v))}
        lost = [p for p, (_, s, m) in d.parts.items() if str(s) not in ids["*SECTION"] or str(m) not in ids["*MAT"]]
        return "" if not dup and not lost and len(d.parts) == 1 + new and c.strict() == 0 else (dup, lost, d.parts, d.secs, c.run("info", "out.k", "--strict")[1][-300:])
    for ts in (False, True):
        c.put("m.k", make(ts))
        for kind in ("solid", "tshell"):
            bad = []
            for cmd in ("assemble", "offset"):
                rc, log, d = c.op("m.k", offset(kind=kind), cmd=cmd)
                if rc != 1 or d is not None or "czm_material_card" not in log or "czm_mid" not in log:
                    bad.append((cmd, rc, log[-250:]))
            c.check("Z-1 ★%s 원천 · %s 층 · 응집 재질 없음 — rc 1 · 두 길 · 단독도" % ("두께 셸" if ts else "솔리드", kind), not bad, bad)
            why = [sound(c.op("m.k", offset(x, kind=kind))[2], 2) for x in (CZM, "    czm_mid: 1\n")]
            c.check("Z-2 %s 원천 · %s 층 — 카드를 주거나 덱의 재질을 czm_mid 로 가리키면 온전하다" % ("두께 셸" if ts else "솔리드", kind), why == ["", ""], why)
    c.put("m.k", make())
    rc, log, d = c.op("m.k", offset("    czm_mid: 77\n"))
    c.check("Z-2 ★덱에 없는 czm_mid 77 — rc 1 · 그 번호를 말한다", rc == 1 and d is None and "czm_mid 77" in log, (rc, log[-300:]))
    for name, text, ops, new in (("matswap → 두께 셸 czm", make(True), "  - type: matswap\n    pid: 1\n    bundle: bun.k\n" + offset(CZM, kind="tshell"), 2), ("덱의 SECID 2", make(False, 2), offset(CZM), 2),
                                 ("두 층(material_cards)", make(), offset(CZM, MATS, thick=1.0), 4), ("dual_offset · 덱의 SECID 2", make(False, 2), offset(CZM + DUAL), 2)):
        c.put("m.k", text)
        c.put("bun.k", BUNDLE % "*SECTION_TSHELL")
        rc, log, d = c.op("m.k", ops, extra=top)
        c.check("Z-3 ★%s — 번호가 겹치지 않고 모두 정의되어 있다 · strict" % name, rc == 0 and sound(d, new) == "", (rc, sound(d, new), log[-300:]))
    c.put("m.k", make())
    for key, extra in (("new_secid", "    new_secid: 1\n"), ("new_mid", "    new_mid: 1\n"), ("czm_part_id", "    czm_part_id: 1\n"), ("czm_mid", "    czm_mid: 1\n")):
        rc, log, d = c.op("m.k", offset(CZM + extra))
        c.check("Z-4 ★이미 쓰는 %s 1 — rc 1 · 산출 없음 · 칸 이름" % key, rc == 1 and d is None and "offset: " + key + " 1" in log, (rc, log[-300:]))
    rc, log, d = c.op("m.k", offset("    czm_mid: 1\n" + DUAL), extra=top)
    c.check("Z-5 ★dual_offset + czm_mid 1 — 응집 파트가 재질 1 을 가리킨다", rc == 0 and sound(d, 2) == "" and sum(m == 1 for _, _, m in d.parts.values()) == 2, (rc, d and d.parts, log[-300:]))
    two = "*MAT_COHESIVE_MIXED_MODE\n%10d       1.0         0       0.0     1.0E6     1.0E6       1.0       2.0\n       1.0      50.0      30.0\n"
    stacked = two % 21 + (two % 22).split("\n", 1)[1]
    c.put("m.k", make().replace("*END", stacked + "*END"))
    for cmd in ("assemble", "offset"):
        for mid, said in ((21, False), (22, True)):
            rc, log, d = c.op("m.k", offset("    czm_mid: %d\n" % mid), cmd=cmd)
            warn = [l for l in log.splitlines() if "[WARN]" in l and "czm_mid %d" % mid in l]
            c.check("Z-6 %s%s · czm_mid %d — rc 0 · 응집 파트의 재질 %d · 경고 %d 줄" % ("★" if said else "", cmd, mid, mid, said),
                    rc == 0 and d is not None and sorted(m for _, _, m in d.parts.values())[1] == mid and len(warn) == said, (rc, d and d.parts, warn, log[-300:]))
        for key, extra in (("new_mid", CZM + "    new_mid: 22\n"), ("czm_mid", CZM + "    czm_mid: 22\n")):
            rc, log, d = c.op("m.k", offset(extra), cmd=cmd)
            warn = [l for l in log.splitlines() if "[WARN]" in l and key + " 22" in l]
            c.check("Z-7 ★%s · 쌓인 둘째 재질과 같은 %s 22 — rc 0 · [WARN] 한 줄 「둘이 된다」" % (cmd, key), rc == 0 and len(warn) == 1 and "둘이 된다" in warn[0], (rc, warn, log[-300:]))
    # Z-9 한 벌이 몇 줄인지 모르는 섹션의 뒤쪽 줄에 있는 번호를 새 층의 섹션 번호로
    odd = "*SECTION_POINT_SOURCE_MIXTURE\n        51         1\n        52         1\n"
    c.put("m.k", make().replace("*END", odd + "*END"))
    for cmd in ("assemble", "offset"):
        for sec, said in ((53, 0), (52, 1)):
            rc, log, d = c.op("m.k", offset(CZM + "    new_secid: %d\n" % sec), cmd=cmd)
            warn = [l for l in log.splitlines() if "[WARN]" in l and "new_secid %d" % sec in l]
            c.check("Z-9 %s%s · new_secid %d — rc 0 · 적은 번호 · 경고 %d 줄" % ("★" if said else "", cmd, sec, said),
                    rc == 0 and d is not None and any(s == sec for _, s, _ in d.parts.values()) and len(warn) == said, (rc, d and d.parts, warn, log[-300:]))
    c.put("m.k", make().replace("*PART\n", "*PART\nb\n         2         1         1\n*PART\n", 1).replace("       3       1", "       3       2"))
    pair = offset(CZM + "    czm_mid: 22\n").replace("source_pid: 1", "target_pids: [1, 2]")
    for cmd in ("assemble", "offset"):
        rc, log, d = c.op("m.k", pair, cmd=cmd)
        c.check("Z-8 %s · 대상 둘 + czm_mid + 카드 — rc 1 · ★두 길을 말한다" % cmd, rc == 1 and d is None and "czm_mid 를 빼면" in log and "둘째부터 czm_material_card 를" in log, (rc, log[-400:]))
        rc, log, d = c.op("m.k", pair.replace("    czm_mid: 22\n", ""), cmd=cmd)
        c.check("Z-8 %s · 첫 길 — czm_mid 를 빼면 rc 0 · 대상마다 제 재질" % cmd, rc == 0 and sound(d, 5) == "", (rc, d and d.parts, log[-300:]))
    one = offset(CZM + "    czm_mid: 22\n")
    rc, log, d = c.op("m.k", one + one.replace("source_pid: 1", "source_pid: 2").replace(CZM, ""))
    c.check("Z-8 둘째 길 — offset 을 나누고 둘째에서 카드를 빼면 rc 0 · 두 응집 파트가 재질 22", rc == 0 and sound(d, 5) == "" and sum(m == 22 for _, _, m in d.parts.values()) == 2, (rc, d and d.parts, log[-300:]))
    return c.done()


if __name__ == "__main__":
    sys.exit(main())
