#!/usr/bin/env python3
# 새 *PART 번호가 덱이 수로 적은 번호(파트 · 절점 강체)와 겹치지 않는지 재는 회귀 시험
"""새 파트 번호와 덱의 번호 (2026-12-28).

왜 이 시험이 있나.

  disconnect 의 `cohesive_part_id` 와 merge 의 `new_pid` 는 적어 준 번호를 확인하지 않아, 이미 있는 번호를 적으면 같은 번호의 *PART 가 둘인 덱을 rc 0 으로 냈다(offset ·
  extract_surface · restack 은 진작 멈췄다). 저절로 낸 번호는 어느 op 이든 *PART 만 보아 절점 강체(*CONSTRAINED_NODAL_RIGID_BODY)의 PID 를 다시 냈다 — 절점 강체의 PID 도
  파트 번호다(Vol_I 61176).

무엇을 보나(★ 는 옛 바이너리에서 빨갛다).
  N-1 ★적어 준 번호가 쓰는 번호다 — rc 1 · 산출 없음 · 칸 이름을 말한다. 카드와 요소가 있는 파트 · 카드만 있는 파트 · 요소만 쓰는 번호 · 인클루드의 파트 · 절점 강체
  N-2 빈 번호를 적으면 그 번호 그대로
  N-3 ★절점 강체의 번호가 「최대값 다음」 이면 새 파트는 그 다음 번호 — op 마다 · 폭마다 · 옵션 꼴마다(쌓은 둘째 정의) · 인클루드 · 매개변수
  N-4 절점 강체의 번호가 멀리 있으면 새 파트의 번호는 그대로(최대값 다음)다
  N-5 ★merge 의 new_mid 가 쓰는 재질 번호다 — rc 1 · 산출 없음
  N-6 ★refine · split 이 지울 요소의 번호를 `&변수` 로 적었다 — 값으로 읽어 그 요소를 지운다. 값을 정할 수 없으면 rc 1 · 산출 없음

usage: test_new_part_number_clash.py <KooRemapper 바이너리>
"""
import os
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import STEEL, Case, Grid, deck, rows  # noqa: E402

MAT = "{0}material_card: |\n{0}  *MAT_ELASTIC\n{0}       @MID@   1.0E-09    5000.0       0.3\n"
CZM = "  - type: disconnect\n    mode: czm\n    target_pid: 0\n"
MERGE = "  - type: merge\n    pids: [1, 2]\n    direction: z\n    method: voigt\n    pid_refs: warn\n"
OFFSET = "  - type: offset\n    source_pid: 3\n    offset_direction: +z\n    thickness: 0.5\n    num_layers: 1\n" + MAT.format(" " * 4)
SURFACE = "  - type: extract_surface\n    target_pid: 3\n    thickness: 0.1\n"
RESTACK = "  - type: restack\n    target_pid: 3\n    direction: z\n    pid_refs: warn\n    layers:\n      - thickness: 1.0\n" + MAT.format(" " * 8)
BATTERY = "  - type: battery\n    config: bat.yaml\n    use_include: false\n"
STACK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "examples", "battery", "swell", "stacked", "stacked_swell.yaml")


def model(extra=(), fmt="표준", pids=(1, 2, 3), cards=(1, 2, 3)):
    """쌓은 육면체 셋 — 파트 하나씩"""
    g = Grid()
    el = [r for k, p in enumerate(pids) for r in rows(k + 1, p, g.hexa(0, 0, k))]
    parts = [c for p in cards for c in ("*PART", "part%d" % p, ("c", p, 1, 1))]
    return deck(["*ELEMENT_SOLID"] + el + parts + ["*SECTION_SOLID", ("c", 1, 1)] + STEEL + list(extra), g, fmt)


def rigid(pid, option="", first=None):
    """절점 강체 — first 가 있으면 그 번호의 정의를 앞에 쌓는다"""
    out = ["*CONSTRAINED_NODAL_RIGID_BODY" + option]
    for p in ([first] if first else []) + [pid]:
        out += ["rigid 7"] if "TITLE" in option else []
        out += [("c", p, 0, 7)]
        out += [("c", 1, 7, 7)] if "SPC" in option else []
        out += [("c", 0, 0, 0, 1, 0), ("c", 1, 0, 0, 1, 0, 1), ("c", 0, 0, 0)] if "INERTIA" in option else []
        out += [("c", 13)] if "THERMAL" in option else []
    return out + ["*SET_NODE_LIST", ("c", 7), ("c", 13, 14, 15)]


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    c = Case(sys.argv[1], "new_part_clash")
    named = {"disconnect czm": (CZM, "cohesive_part_id"), "merge": (MERGE, "new_pid")}

    def pids(name="out.k"):
        """산출의 파트 카드와 절점 강체의 번호 — 겹침을 보려고 목록 그대로"""
        L, out = [l for l in open(c.path(name), encoding="utf-8", errors="replace").read().split("\n") if l[:1] != "$"], []
        for i, l in enumerate(L):
            if l.startswith("*PART") or l.startswith("*CONSTRAINED_NODAL_RIGID_BODY"):
                r = L[i + 1 + (l.startswith("*PART") or "_TITLE" in l)]
                out.append(r.split(",")[0].strip() if "," in r else r[:20 if len(r) > 40 and r[:20].strip().isdigit() and not r[:10].strip() else 10].strip())
        return out

    print("N-1 · N-2 적어 준 번호")
    c.put("inc.k", "*KEYWORD\n*PART\nother\n%10d%10d%10d\n*END\n" % (9, 1, 1))
    other = ["*PART", "other", ("c", 9, 1, 1)]
    for op, (ops, key) in named.items():
        for name, text, n in (("카드와 요소가 있는 파트", model(), 3), ("합치거나 나눌 파트", model(), 1), ("카드만 있는 파트", model(other), 9), ("요소만 쓰는 번호", model(pids=(1, 2, 9), cards=(1, 2)), 9),
                              ("인클루드의 파트", model(["*INCLUDE", "inc.k"]), 9), ("절점 강체", model(rigid(9)), 9)):
            c.put("d.k", text)
            rc, log, out = c.op("d.k", ops + "    %s: %d\n" % (key, n))
            c.check("★N-1 %s · %s %d — %s 의 번호다. rc 1 · 산출 없음" % (op, key, n, name), rc == 1 and out is None and "%s %d" % (key, n) in log and "이미 쓰는 파트 번호" in log, (rc, log[-400:]))
        c.put("d.k", model(other))
        rc, log, out = c.op("d.k", ops + "    %s: 8\n" % key)
        c.check("N-2 %s · 빈 번호 8 은 그대로 쓴다" % op, rc == 0 and sorted(pids()) == ["1", "2", "3", "8", "9"], (rc, log[-400:]))
    c.put("one.yaml", "model: d.k\noutput: one\nmode: czm\ncohesive_part_id: 9\n")
    rc, log = c.run("disconnect", "one.yaml")
    c.check("★N-1 단독 disconnect · cohesive_part_id 9 — rc 1 · 산출 없음", rc == 1 and not os.path.exists(c.path("one.k")) and "cohesive_part_id 9" in log, (rc, log[-400:]))

    print("N-3 절점 강체의 번호")
    auto = {"disconnect czm": CZM, "merge": MERGE, "offset": OFFSET, "extract_surface": SURFACE, "restack": RESTACK}
    for op, ops in auto.items():
        for fmt in ("표준", "I10", "쉼표"):   # LONG 덱에는 요소를 더하지 않는다(rc 1)
            c.put("d.k", model(rigid(4), fmt))
            rc, log, out = c.op("d.k", ops)
            c.check("★N-3 %s · %s — 절점 강체 4 를 건너뛰어 5" % (op, fmt), rc == 0 and out is not None and set(out.parts) == {1, 2, 3, 5}, (rc, out and sorted(out.parts), log[-400:]))
    for option in ("_TITLE", "_SPC", "_INERTIA", "_THERMAL", "_SPC_INERTIA", "_INERTIA_TITLE"):
        c.put("d.k", model(rigid(4, option, 40)))
        rc, log, out = c.op("d.k", OFFSET)
        c.check("★N-3 offset · 절점 강체%s 의 둘째 정의 4 를 건너뛴다" % option, rc == 0 and out is not None and set(out.parts) == {1, 2, 3, 5}, (rc, out and sorted(out.parts), log[-400:]))
    c.put("d.k", model(["*CONSTRAINED_NODAL_RIGID_BODY+", "%20d%20d%20d" % (4, 0, 7)] + rigid(4)[2:]))
    rc, log, out = c.op("d.k", OFFSET)
    c.check("★N-3 offset · 키워드 끝 + 로 넓힌 절점 강체 4", rc == 0 and out is not None and set(out.parts) == {1, 2, 3, 5}, (rc, out and sorted(out.parts), log[-400:]))
    c.put("rigid.k", "*KEYWORD\n*CONSTRAINED_NODAL_RIGID_BODY\n%10d%10d%10d\n*END\n" % (4, 0, 7))
    c.put("d.k", model(["*SET_NODE_LIST", ("c", 7), ("c", 13, 14, 15), "*INCLUDE", "rigid.k"]))
    rc, log, out = c.op("d.k", OFFSET)
    c.check("★N-3 offset · 인클루드의 절점 강체 4", rc == 0 and out is not None and set(out.parts) == {1, 2, 3, 5}, (rc, out and sorted(out.parts), log[-400:]))
    c.put("d.k", model(["*PARAMETER", "I RB               4"] + rigid("&RB")))
    rc, log, out = c.op("d.k", OFFSET)
    c.check("★N-3 offset · 매개변수로 적은 절점 강체 &RB = 4", rc == 0 and out is not None and set(out.parts) == {1, 2, 3, 5}, (rc, out and sorted(out.parts), log[-400:]))
    c.put("d.k", model(rigid(4) + rigid(5)[:2]))
    rc, log, out = c.op("d.k", OFFSET + OFFSET)
    c.check("★N-3 offset 두 번 · 절점 강체 4 · 5 — 6 · 7", rc == 0 and out is not None and set(out.parts) == {1, 2, 3, 6, 7}, (rc, out and sorted(out.parts), log[-400:]))
    c.put("m.yaml", "model: d.k\noutput: m.k\ndirection: z\nmethod: voigt\npid_refs: warn\nmerge:\n  - pids: [1, 2]\n    name: both\n")
    rc, log = c.run("merge", "m.yaml")
    got = sorted(pids("m.k")) if rc == 0 else []
    c.check("★N-3 단독 merge · 절점 강체 4 · 5 — 6", rc == 0 and "6" in got and len(got) == len(set(got)), (rc, got, log[-400:]))
    bat = "\n".join("output: bt" if l.startswith("output:") else l for l in open(STACK, encoding="utf-8").read().splitlines()) + "\n"
    c.put("bat.yaml", bat)
    for n in (1001, 1105):
        c.put("d.k", model(rigid(n)))
        rc, log, out = c.op("d.k", BATTERY)
        got = pids() if rc == 0 else []
        c.check("★N-3 battery · 절점 강체 %d 와 겹치지 않는다" % n, rc == 0 and got.count(str(n)) == 1 and len(got) == len(set(got)) and len(got) > 50, (rc, got[:20], log[-400:]))

    for mode in ("spider", "face"):
        c.put("d.k", model(rigid(4)))
        c.put("rbe.yaml", "model: d.k\noutput: out.k\nrbe:\n  - part: 3\n    select: direction\n    direction: [0, 0, 1]\n    angle: 45.0\n    type: rbe2\n    mode: %s\n" % mode)
        rc, log = c.run("rbe", "rbe.yaml")
        got = pids() if rc == 0 else []
        c.check("N-3 rbe rbe2 %s · 절점 강체 4 — 새 절점 강체는 5" % mode, rc == 0 and "5" in got and len(got) == len(set(got)), (rc, got, log[-400:]))
    c.put("d.k", model(rigid(4)))
    rc, log, out = c.op("d.k", "  - type: iga\n    targets:\n      - target_pid: 3\n        element_size: 0.5\n")
    made = [f for f in os.listdir(c.path(".")) if "_iga_p3" in f]
    text = open(c.path(made[0]), encoding="utf-8").read() if made else ""
    c.check("★N-3 iga · 절점 강체 4 를 건너뛰어 5", rc == 0 and re.search(r"Iid +5\b", text) is not None, (rc, made, text[:300], log[-400:]))

    print("N-5 적어 준 재질 번호")
    c.put("mat.k", "*KEYWORD\n*MAT_ELASTIC\n%10d   1.0E-09    5000.0       0.3\n*END\n" % 9)
    for name, text, n in (("합칠 재질", model(), 1), ("인클루드의 재질", model(["*INCLUDE", "mat.k"]), 9), ("매개변수로 적은 재질", model(["*PARAMETER", "I MM               9", "*MAT_ELASTIC", ("c", "&MM", "1.0E-09", "5000.0", "0.3")]), 9)):
        c.put("d.k", text)
        rc, log, out = c.op("d.k", MERGE + "    new_mid: %d\n" % n)
        c.check("★N-5 merge · new_mid %d — %s의 번호다. rc 1 · 산출 없음" % (n, name), rc == 1 and out is None and "new_mid %d" % n in log and "이미 쓰는 재질 번호" in log, (rc, log[-400:]))
    c.put("d.k", model())
    rc, log, out = c.op("d.k", MERGE + "    new_mid: 8\n")
    c.check("N-5 merge · 빈 번호 8 은 그대로 쓴다", rc == 0 and out is not None and "         8" in open(c.path("out.k"), encoding="utf-8").read(), (rc, log[-400:]))

    print("N-6 지울 요소의 번호가 매개변수")
    text = model(["*PARAMETER", "I NE               3"])
    for op, ops in (("refine", "  - type: refine\n    ratio: 2\n    target_pid: %d\n"), ("split", "  - type: split\n    direction: z\n    divisions: 2\n    target_pid: %d\n")):
        c.put("d.k", re.sub(r"(?m)^ {7}3 {7}3 ", "     &NE       3 ", text, count=1))
        rc, log, out = c.op("d.k", ops % 3)
        c.check("★N-6 %s · 지울 요소 3 을 &NE 로 적었다 — 그 요소가 지워진다(예전엔 옛 요소가 자식과 겹쳐 남았다)" % op,
                rc == 0 and out is not None and "&NE" not in open(c.path("out.k"), encoding="utf-8").read() and 3 not in out.elems, (rc, log[-400:]))
        c.put("d.k", re.sub(r"(?m)^ {7}3 {7}3 ", "     &NX       3 ", text, count=1))
        rc, log, out = c.op("d.k", ops % 3)
        c.check("★N-6 %s · 정의가 없는 &NX — rc 1 · 산출 없음" % op, rc == 1 and out is None and "값을 정할 수 없다" in log, (rc, log[-400:]))
        c.put("d.k", re.sub(r"(?m)^ {7}3 {7}3 ", "     &NE       3 ", text, count=1))
        rc, log, out = c.op("d.k", ops % 1)
        c.check("N-6 %s · 다른 파트의 요소를 지울 때는 그대로 된다" % op, rc == 0 and out is not None and "&NE" in open(c.path("out.k"), encoding="utf-8").read(), (rc, log[-400:]))

    print("N-4 먼 번호")
    for op, ops in auto.items():
        c.put("d.k", model(rigid(900)))
        rc, log, out = c.op("d.k", ops)
        c.check("N-4 %s · 절점 강체 900 — 새 파트는 4 그대로" % op, rc == 0 and out is not None and set(out.parts) == {1, 2, 3, 4}, (rc, out and sorted(out.parts), log[-400:]))
    return c.done()


if __name__ == "__main__":
    sys.exit(main())
