#!/usr/bin/env python3
# 적은 설정이 말없이 버려지던 자리(종료 시간 · 짝이 있어야 쓰이는 제어 값 · 두 번 적은 압착 파트 · 새 층의 요소식 · 인클루드의 IGA 파트 · 배터리 키)를 재는 회귀 시험
"""적은 대로 쓰거나, 못 쓰면 말한다(2026-12-26).

왜 이 시험이 있나 — 아래 자리들은 적은 값을 쓰지 않으면서 rc 0 에 아무 말이 없었다.

무엇을 보나(★ 는 옛 바이너리에서 빨갛다).
  E ★implicit · relax 의 `endtime` — 덱에 *CONTROL_TERMINATION 이 없으면 넣는다(그 카드는 꼭 있어야 한다). LONG=Y 덱은 20 칸으로. 있으면 고치기만 하고, 인클루드에 있으면 두고 알린다
  C ★control 의 `qh`(ihq 없이) · `bulk_type`(q1 · q2 없이) — 다른 카드를 고친 걸음이면 [WARN](고친 카드가 하나도 없으면 읽는 키를 말하는 경고가 예전부터 난다). 짝이 있으면 말이 없다
  T ★restack 의 두께 셸 층 — 대상 *SECTION_TSHELL 의 ELFORM 을 잇는다(예전엔 늘 1). 앞 걸음이 바꾼 요소식도 본다. 대상이 솔리드면 1
  P ★restack 의 *PART_CONTACT 대상 — 마찰 줄을 새 층에 옮기지 않는다고 말한다
  Q ★squeeze `parts` 에 같은 PID 의 압착이나 팽윤을 두 번 적으면 rc 1 · 산출 없음(예전엔 뒤엣것만 썼다). 압착 하나와 팽윤 하나는 예전부터 rc 1 이다
  N ★cclip — 한 키워드 아래 쌓인 *CONSTRAINED_NODAL_RIGID_BODY 의 번호까지 세어 새 강체의 번호가 겹치지 않는다
  I ★iga 의 `target_name` 이 주 덱과 인클루드의 파트에 함께 맞으면 인클루드 쪽을 감싸지 않았다고 말한다
  B ★battery — 그 꼴의 덱이 쓰지 않는 키(권취 · 적층) · 해석이 끝날 때까지 다 누르지 못하는 압입 시간을 말한다

usage: test_unused_settings.py <KooRemapper 바이너리>
"""
import os
import shutil
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import STEEL, Case, Grid, deck, elform, rows, warned  # noqa: E402

EX = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "examples"))


def cards(text, name):
    """그 키워드의 데이터 줄 묶음들"""
    out = []
    for l in text.splitlines():
        if l.startswith("*"):
            on = l.split()[0].upper() == name
            if on:
                out.append([])
        elif out and on and l.strip() and l[0] != "$":
            out[-1].append(l.rstrip())
    return out


def block(section, part="*PART", more=(), n=2, solid=True, title="p"):
    g, els = Grid(), []
    for k in range(n):
        els += rows(k + 1, 1, g.hexa(k, 0, 0))
    return deck([part, title, ("c", 1, 1, 1)] + list(more) + list(section) + STEEL + ["*ELEMENT_SOLID" if solid else "*ELEMENT_TSHELL"] + els, g)


SOLID = ["*SECTION_SOLID", ("c", 1, 1)]
TSHELL = lambda ef: ["*SECTION_TSHELL", ("c", 1, ef, 1.0, 3)]
LAYER = "      - thickness: 0.5\n        num_elements: 1\n        material_card: |\n          *MAT_ELASTIC\n                   1  7.85E-09  200000.0       0.3\n"
RESTACK = "  - type: restack\n    target_pid: 1\n    direction: z\n    element_type: %s\n    layers:\n" + LAYER * 2


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    c = Case(sys.argv[1], "unused")

    print("[E 종료 시간]")
    term = "*CONTROL_TERMINATION\n%s\n"
    long_ = lambda t: t.replace("*KEYWORD", "*KEYWORD LONG=Y", 1)
    plain = block(SOLID)
    c.put("plain.k", plain)
    c.put("has.k", plain.replace("*END", term % "       9.0" + "*END"))
    c.put("wide.k", "*KEYWORD LONG=Y\n*NODE\n" + "%20d%20.6f%20.6f%20.6f\n" % (1, 0, 0, 0) + "*END\n")
    c.put("inc.k", plain.replace("*END", "*INCLUDE\nterm.k\n*END"))
    c.put("term.k", "*KEYWORD\n" + term % "       9.0" + "*END\n")
    for cmd in ("implicit", "relax"):
        got = {}
        for name in ("plain", "has", "wide", "inc"):
            for f in ("o.k",):
                if os.path.exists(c.path(f)):
                    os.remove(c.path(f))
            c.put("e.yaml", "model: %s.k\noutput: o.k\nendtime: 2.5\n" % name)
            rc, log = c.run(cmd, "e.yaml")
            got[name] = rc, log, cards(open(c.path("o.k")).read(), "*CONTROL_TERMINATION") if os.path.exists(c.path("o.k")) else None
        rc, log, t = got["plain"]
        c.check("E %s ★카드가 없던 덱에 한 장 — ENDTIM 2.5 · 넣었다고 말한다" % cmd, rc == 0 and t and len(t) == 1 and float(t[0][0][:10]) == 2.5 and "CONTROL_TERMINATION (새로 넣음" in log, (rc, t, log[-400:]))
        rc, log, t = got["has"]
        c.check("E %s 있던 카드는 고치기만 한다" % cmd, rc == 0 and t and len(t) == 1 and float(t[0][0][:10]) == 2.5 and "9 -> 2.5" in log, (rc, t, log[-400:]))
        rc, log, t = got["wide"]
        c.check("E %s ★LONG=Y 덱은 20 칸" % cmd, rc == 0 and t and len(t) == 1 and float(t[0][0][:20]) == 2.5 and len(t[0][0]) <= 20 and t[0][0][:10].strip() == "", (rc, t, log[-400:]))
        rc, log, t = got["inc"]
        c.check("E %s 인클루드에 있으면 넣지 않고 알린다" % cmd, rc == 0 and t == [] and warned(log, "CONTROL_TERMINATION", "term.k"), (rc, t, log[-600:]))
        c.put("e.yaml", "model: plain.k\noutput: o.k\n")
        rc, log = c.run(cmd, "e.yaml")
        c.check("E %s endtime 을 주지 않으면 넣지 않는다" % cmd, rc == 0 and cards(open(c.path("o.k")).read(), "*CONTROL_TERMINATION") == [], (rc, log[-300:]))

    print("[C 짝이 있어야 쓰이는 제어 값]")
    ctl = lambda keys: c.op("plain.k", "  - type: control\n" + "".join("    %s\n" % k for k in keys))
    for keys, word in ((["qh: 0.05", "energy: true"], "qh"), (["bulk_type: 1", "energy: true"], "bulk_type")):
        rc, log, o = ctl(keys)
        c.check("C ★%s — 짝이 없어 쓰이지 않았다고 말한다" % " · ".join(keys), rc == 0 and o and warned(log, word, "함께 적어야"), (rc, log[-300:]))
    rc, log, o = ctl(["ihq: 4", "qh: 0.05", "q1: 1.5", "bulk_type: 1"])
    c.check("C 짝이 있으면 쓰고 말이 없다", rc == 0 and "함께 적어야" not in log and cards(o.text, "*CONTROL_HOURGLASS") and cards(o.text, "*CONTROL_BULK_VISCOSITY"), log[-300:])

    print("[T restack 의 두께 셸 층]")
    forms = lambda o: sorted(int(b[0][10:20]) for b in cards(o.text, "*SECTION_TSHELL") if int(b[0][:10]) != 1)
    for ef in (1, 3, 5):
        c.put("t.k", block(TSHELL(ef), solid=False))
        rc, log, o = c.op("t.k", RESTACK % "tshell")
        c.check("T %s대상의 ELFORM %d 을 잇는다" % ("" if ef == 1 else "★", ef), rc == 0 and o and forms(o) == [ef, ef], (rc, o and forms(o), log[-300:]))
    c.put("t.k", block(TSHELL(1), solid=False))
    rc, log, o = c.op("t.k", elform(5) + RESTACK % "tshell")
    c.check("T ★앞 걸음의 elform 5 를 본다", rc == 0 and o and forms(o) == [5, 5], (rc, o and forms(o), log[-300:]))
    c.put("s.k", block(SOLID))
    rc, log, o = c.op("s.k", RESTACK % "tshell")
    c.check("T 솔리드 대상을 두께 셸 층으로 — 1", rc == 0 and o and forms(o) == [1, 1], (rc, o and forms(o), log[-300:]))

    print("[P *PART_CONTACT]")
    c.put("pc.k", block(SOLID, part="*PART_CONTACT", more=[("c", 0.3, 0.2, 10.0, 0.0, 0.0)]))
    rc, log, o = c.op("pc.k", RESTACK % "solid")
    c.check("P ★마찰 줄을 옮기지 않는다고 말한다", rc == 0 and o and warned(log, "PART_CONTACT", "마찰"), (rc, log[-500:]))
    rc, log, o = c.op("s.k", RESTACK % "solid")
    c.check("P 보통 *PART 는 말이 없다", rc == 0 and o and "PART_CONTACT" not in log, (rc, log[-300:]))

    print("[Q 두 번 적은 압착 파트]")
    for name, one, two in (("압착 · 압착", "eps_x: -0.01", "eps_z: -0.02"), ("팽윤 · 팽윤", "swelling: 0.01", "swelling: 0.02")):
        for f in ("q.k", "q.dynain"):
            if os.path.exists(c.path(f)):
                os.remove(c.path(f))
        c.put("q.yaml", "material:\n  E: 1000.0\n  nu: 0.3\nparts:\n  - pid: 1\n    %s\n  - pid: 1\n    %s\n" % (one, two))
        rc, log = c.run("squeeze", "s.k", "q.yaml", "q")
        c.check("Q ★%s — rc 1 · 산출 없음 · PID" % name, rc == 1 and not os.path.exists(c.path("q.k")) and "PID 1 을 parts 에 두 번" in log, (rc, log[-300:]))
        c.put("q.yaml", "material:\n  E: 1000.0\n  nu: 0.3\nparts:\n  - pid: 1\n    %s\n" % one)
        rc, log = c.run("squeeze", "s.k", "q.yaml", "q")
        c.check("Q %s 하나는 그대로" % name.split(" ")[0], rc == 0 and os.path.exists(c.path("q.k")), (rc, log[-300:]))

    print("[N cclip 의 강체 번호]")
    shutil.copy2(os.path.join(EX, "cclip", "gen_board.yaml"), c.d)
    c.run("generate", "box", "gen_board.yaml")
    board = open(c.path("clip_board.k"), encoding="utf-8").read()
    head, tail = board.rsplit("*END", 1)
    c.put("clip_board.k", head + "*SET_NODE_LIST\n        77\n         1         2         3\n*CONSTRAINED_NODAL_RIGID_BODY\n        55         0        77\n       900         0        77\n*END" + tail)
    y = open(os.path.join(EX, "cclip", "cclip.yaml"), encoding="utf-8").read()
    c.put("clip.yaml", y.replace("attach: none", "attach: cnrb").replace("output: clip_board_cclip", "output: clip"))
    rc, log = c.run("cclip", "clip.yaml")
    ids = [int(l[:10]) for b in cards(open(c.path("clip.k")).read(), "*CONSTRAINED_NODAL_RIGID_BODY") for l in b] if rc == 0 else []
    c.check("N ★새 강체의 번호가 쌓인 카드(900)와 겹치지 않는다", rc == 0 and len(ids) > 2 and len(set(ids)) == len(ids) and {55, 900} <= set(ids) and min(set(ids) - {55, 900}) > 900, (rc, ids, log[-400:]))

    print("[I iga 의 인클루드 파트]")
    shutil.copy2(os.path.join(EX, "iga", "block_2x2x1.k"), c.path("iga.k"))
    text = open(c.path("iga.k"), encoding="utf-8").read()
    at = [(1001 + i, (x + 50, y, z)) for i, (x, y, z) in enumerate(((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)))]
    c.put("away.k", deck(["*PART", "Lower other", ("c", 70, 70, 70), "*SECTION_SOLID", ("c", 70, 1), "*MAT_ELASTIC", ("c", 70, "7.8e-9", 1000.0, 0.3), "*ELEMENT_SOLID"] + rows(1001, 70, [n for n, _ in at]), at))
    c.put("both.k", text.rsplit("*END", 1)[0] + "*INCLUDE\naway.k\n*END\n")
    op = "  - type: iga\n    targets:\n      - target_name: \"%s\"\n        element_size: 4.0\n"
    rc, log, o = c.op("both.k", op % "Lower*")
    c.check("I ★인클루드의 PID 70 은 감싸지 않았다고 말한다", rc == 0 and o and warned(log, "PID 70", "인클루드"), (rc, log[-500:]))
    rc, log, o = c.op("both.k", op % "Upper*")
    c.check("I 인클루드에 맞는 것이 없으면 말이 없다", rc == 0 and o and "감싸지 않았다" not in log, (rc, log[-300:]))

    print("[B 배터리]")

    def battery(kind, keys, name="b"):
        for f in os.listdir(c.d):
            if f.startswith(name + "_"):
                os.remove(c.path(f))
        c.put("b.yaml", "output: %s\nmodel_type: %s\ntier: -1\n%s" % (name, kind, keys))
        rc, log = c.run("battery", "b.yaml")
        made = {f[len(name):]: "\n".join(l for l in open(c.path(f), encoding="utf-8", errors="replace").read().splitlines() if l[:1] != "$") for f in sorted(os.listdir(c.d)) if f.startswith(name + "_")}
        return rc, log, made
    base = {k: battery(k, "") for k in ("stacked", "wound")}
    for kind, keys in (("stacked", (("core_fill", "core_fill: true"), ("core_void", "core_void: true"), ("layer_gap_frac", "layer_gap_frac: 0.2"), ("wound.flat", "wound:\n  flat: true"), ("wound.flat_ratio", "wound:\n  flat_ratio: 1.3"),
                                    ("wound.n_winds", "wound:\n  n_winds: 3"), ("wound.mandrel", "wound:\n  mandrel: 0.7"), ("wound.mesh_size_path", "wound:\n  mesh_size_path: 0.9"), ("wound.layer_gap_frac", "wound:\n  layer_gap_frac: 0.2"))),
                       ("wound", (("pouch.buf_x", "pouch:\n  buf_x: 0.7"), ("pouch.buf_y", "pouch:\n  buf_y: 0.7"), ("pouch.dome_cap", "pouch:\n  dome_cap: true"), ("pouch.n_fillet_segs", "pouch:\n  n_fillet_segs: 7")))):
        for key, yaml in keys:
            rc, log, made = battery(kind, yaml + "\n")
            c.check("B ★%s — %s: 덱이 그대로이고 쓰이지 않는다고 말한다" % (kind, key), rc == 0 and made == base[kind][2] and warned(log, key + " 은", "쓰이지 않는다"), (rc, made == base[kind][2], log[-400:]))
    c.check("B 안 적은 덱은 말이 없다", all(v[0] == 0 and v[2] and "쓰이지 않는다" not in v[1] for v in base.values()), base["wound"][1][-300:])
    rc, log, made = battery("stacked", "mode: dent\nramp_time: 0.004\ntermination_time: 0.003\n")
    c.check("B ★압입 시간이 해석 시간보다 길면 — 75% 만 누른다고 말한다", rc == 0 and warned(log, "ramp_time 0.004", "75%"), (rc, log[-400:]))
    rc, log, made = battery("stacked", "mode: dent\nramp_time: 0.002\ntermination_time: 0.003\n")
    c.check("B 짧으면 말이 없다", rc == 0 and "만 누른다" not in log, (rc, log[-300:]))
    return c.done()


if __name__ == "__main__":
    sys.exit(main())
