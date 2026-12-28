#!/usr/bin/env python3
# restack · merge · cnrb2spring · fillet 회귀 — `&변수` 로 적은 파트 번호가 비운 파트를 가리키면 풀어 보고 말한다
"""매개변수로 적은 끊긴 참조 (2026-12-28).

왜 이 시험이 있나.

  비운 파트를 가리키는 카드를 찾는 걸음이 번호 칸을 정수로만 읽어, *DATABASE_HISTORY_PART · *SET_PART · *CONTACT · *DAMPING_PART · *CONSTRAINED_RIGID_BODIES 의
  `&pid` 를 못 보고 지나갔다. 같은 카드를 숫자로 적으면 옮기거나 종료 코드 1 로 말하는데, 매개변수로 적으면 말 한 줄 없이 종료 코드 0 이었다.

무엇을 보나.
  1. restack · merge(단독 · assemble) · cnrb2spring · fillet — `&p` 가 비운 파트면 그 줄을 원래 글과 푼 값으로 말한다. 덱의 줄은 그대로 둔다
  2. `<식>` · 인클루드 안의 *PARAMETER 도 푼다. pid_refs: warn 은 rc 0
  3. 다른 파트를 가리키는 `&q` 와 마찰 칸의 매개변수는 말하지 않는다
  4. 한 줄에 숫자와 `&p` 가 섞이면 숫자 칸을 옮긴 뒤에도 `&p` 를 말한다
  5. 값을 하나로 정하지 못하면 그 줄을 [WARN] 으로 적는다(rc 그대로)

usage: test_dead_ref_parameter.py <KooRemapper 바이너리>
"""
import os
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_cnrb2spring as CNRB  # noqa: E402
import test_dead_ref_mass_cells as M  # noqa: E402
import test_fillet_pidrefs as FIL  # noqa: E402
from elem_decks import Case  # noqa: E402

CARDS = {
    "*DATABASE_HISTORY_PART": lambda c, p: ["*DATABASE_HISTORY_PART", c(9, p)],
    "*SET_PART_LIST": lambda c, p: ["*SET_PART_LIST", c(50), c(9, p)],
    "*CONTACT": lambda c, p: ["*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE", c(p, 9, 3, 3), c("0.1"), c("1.0")],
    "*DAMPING_PART_STIFFNESS": lambda c, p: ["*DAMPING_PART_STIFFNESS", c(p, "0.1")],
    "*CONSTRAINED_RIGID_BODIES": lambda c, p: ["*CONSTRAINED_RIGID_BODIES", c(9, p)],
    "*ELEMENT_MASS": lambda c, p: ["*ELEMENT_MASS", "9001,101,2.5e-3,%s" % p],
}
PARAM = lambda v: ["*PARAMETER", "I p   %8d" % v, "I q          9", "R fs       0.3"]  # noqa: E731


def main():
    c = Case(sys.argv[1], "refparam")
    ten = lambda *v: "".join("%10s" % x for x in v)  # noqa: E731

    def run(op, rows, warn=False, files=None, asm=False):
        """rows(c) → (rc, 로그, 산출의 줄)"""
        for f in ("o.k",):
            if os.path.exists(c.path(f)):
                os.remove(c.path(f))
        for n, t in (files or {}).items():
            c.put(n, t)
        c.put("m.k", M.model("표준", lambda iw, rw, cc, b: rows(cc), pids=(1, 1) if op == "restack" else (1, 2)))
        policy = "pid_refs: warn\n" if warn else ""
        if op == "restack":
            c.put("c.yaml", "model: m.k\noutput: o.k\ntarget_pid: 1\ndirection: z\n" + policy + "layers:\n" + "".join("  - title: L%d\n" % k + M.LAYER for k in range(3)))
        elif asm:
            c.put("c.yaml", 'base_model: m.k\noutput: o\noperations:\n  - type: merge\n    direction: z\n    method: vrh\n    pids: [1, 2]\n    name: "one"\n')
        else:
            c.put("c.yaml", 'model: m.k\noutput: o.k\ndirection: z\nmethod: vrh\n' + policy + 'merge:\n  - pids: [1, 2]\n    name: "one"\n')
        rc, log = c.run("assemble" if asm else op, "c.yaml")
        t = open(c.path("o.k"), encoding="utf-8").read() if os.path.exists(c.path("o.k")) else ""
        return rc, log + t, [l for l in t.splitlines() if not l.startswith("$")]

    def said(log, kw):
        return re.search(r"\[PID\] line \d+ " + re.escape(kw) + r".*값으로 풀면", log) is not None

    print("1. 비운 파트를 가리키는 &p")
    for label, op, asm in (("restack", "restack", False), ("merge", "merge", False), ("assemble 의 merge", "merge", True)):
        for kw, card in CARDS.items():
            rows = lambda cc: PARAM(1) + card(cc, "&p")  # noqa: E731,B023
            rc, log, t = run(op, rows, asm=asm)
            keep = [l for l in card(ten, "&p") if "&p" in l]
            c.check("%s · %s — rc 1 이고 원래 글과 푼 값을 말하고 줄은 그대로" % (label, kw),
                    rc == 1 and said(log, kw) and ("  | " + keep[0]) in log and keep[0] in t, "rc=%d %s" % (rc, log[-500:]))
    for i, (kw, card) in enumerate(CARDS.items()):
        if kw == "*ELEMENT_MASS":
            continue                                    # cnrb2spring 은 그 카드를 고정폭으로만 읽는다
        for policy in ("strict", "warn"):
            d = c.path("cs%d%s" % (i, policy))
            os.makedirs(d)
            keep = [l for l in card(ten, "&p") if "&p" in l]
            CNRB.w(d + "/a.k", CNRB.shell_deck(extra_cards="\n".join(PARAM(1201) + card(ten, "&p")) + "\n"))
            CNRB.w(d + "/a.yaml", "model: a.k\noutput: o.k\naxis: z\npid_refs: %s\n" % policy)
            rc, log = CNRB.run(c.b, d, "cnrb2spring", "a.yaml")
            t = open(d + "/o.k", encoding="utf-8").read().splitlines() if os.path.exists(d + "/o.k") else []
            if policy == "strict":
                c.check("cnrb2spring · %s — 말하고 rc 1 로 파일을 쓰지 않는다" % kw, rc == 1 and said(log, kw) and not t, "rc=%d %s" % (rc, log[-500:]))
            else:
                c.check("cnrb2spring · %s · pid_refs: warn — 말하고 줄은 그대로" % kw, rc == 0 and said(log, kw) and keep[0] in t, "rc=%d %s" % (rc, log[-500:]))
    fillet = lambda name, rows: FIL.one(c.b, c.d, name, FIL.deck(rows))  # noqa: E731
    for i, kw in enumerate(("*DATABASE_HISTORY_PART", "*DAMPING_PART_STIFFNESS", "*ELEMENT_MASS")):
        rc, log, t = fillet("f%d" % i, PARAM(1) + CARDS[kw](ten, "&p"))
        c.check("fillet · %s — rc 1 이고 말한다" % kw, rc == 1 and any(kw in l and "값으로 풀면" in l for l in FIL.pidref(t)), "rc=%d %s" % (rc, FIL.pidref(t)))
    rc, log, t = fillet("fs", PARAM(1) + CARDS["*SET_PART_LIST"](ten, "&p"))
    L = t.splitlines()
    at = L.index(ten(9, "&p")) if ten(9, "&p") in L else -1
    c.check("fillet · *SET_PART_LIST — 원래 줄 뒤에 새 파트를 더한다", rc == 0 and at > 0 and L[at + 1].split() == ["3"], "rc=%d %s" % (rc, L[max(at - 2, 0):at + 3]))
    rc, log, t = fillet("fc", PARAM(1) + ["*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE", ten("&p", "&q", 3, 3), ten("&fs"), ten("1.0")])
    b = [d for k, d in FIL.blocks(t) if k.startswith("*CONTACT")]
    card = [b[0][0][k:k + 10].strip() for k in range(0, 40, 10)] if b else []
    c.check("fillet · *CONTACT — 원 파트 칸만 새 세트로 · 다른 칸의 &q 는 그대로", rc == 0 and card[1:] == ["&q", "2", "3"] and card[0].isdigit() and "&fs" in b[0][1], "rc=%d %s" % (rc, b))

    print("2. 식 · 인클루드 · pid_refs: warn")
    for op in ("restack", "merge"):
        rc, log, t = run(op, lambda cc: PARAM(1) + ["*DATABASE_HISTORY_PART", cc(9, "<p>")])
        c.check("%s · <p> — rc 1 이고 말한다" % op, rc == 1 and said(log, "*DATABASE_HISTORY_PART"), log[-500:])
        rc, log, t = run(op, lambda cc: ["*INCLUDE", "par.k"] + CARDS["*DATABASE_HISTORY_PART"](cc, "&p"), files={"par.k": "\n".join(["*KEYWORD"] + PARAM(1) + ["*END", ""])})
        c.check("%s · *PARAMETER 가 인클루드 안 — rc 1 이고 말한다" % op, rc == 1 and said(log, "*DATABASE_HISTORY_PART"), log[-500:])
        rc, log, t = run(op, lambda cc: PARAM(1) + CARDS["*DATABASE_HISTORY_PART"](cc, "&p"), warn=True)
        c.check("%s · pid_refs: warn — rc 0 이고 말한다" % op, rc == 0 and said(log, "*DATABASE_HISTORY_PART"), log[-500:])

    print("3. 비운 파트가 아닌 자리")
    quiet = lambda cc: PARAM(1) + CARDS["*DATABASE_HISTORY_PART"](cc, "&q") + CARDS["*DAMPING_PART_STIFFNESS"](cc, "&q") + [  # noqa: E731
        "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE", cc("&q", 9, 3, 3), cc("&nofs"), cc("&fs")]
    for op in ("restack", "merge"):
        rc, log, t = run(op, quiet)
        c.check("%s — rc 0 이고 말하지 않는다" % op, rc == 0 and "[PID]" not in log and "매개변수로 적은 칸" not in log and quiet(ten)[-3] in t, "rc=%d %s" % (rc, log[-500:]))

    print("4. 한 줄에 숫자와 &p")
    rows = lambda cc: PARAM(2) + ["*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE", cc(1, "&p", 3, 3), cc("0.1"), cc("1.0")]  # noqa: E731
    rc, log, t = run("merge", rows)
    c.check("merge · 접촉의 두 파트 1 · &p(2) — 숫자 칸을 옮겨도 rc 1 이고 말한다", rc == 1 and said(log, "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE") and any("&p" in l for l in t), "rc=%d %s" % (rc, log[-500:]))

    print("5. 값을 하나로 정하지 못하는 칸")
    for op in ("restack", "merge"):
        rc, log, t = run(op, lambda cc: CARDS["*DATABASE_HISTORY_PART"](cc, "&nowhere"))
        c.check("%s · 정의 없는 &nowhere — [WARN] 으로 그 줄을 적고 rc 0" % op, rc == 0 and re.search(r"\[WARN\].*매개변수로 적은 칸.*line \d+", log) is not None, "rc=%d %s" % (rc, log[-500:]))
    c.done()
    return 1 if c.fails else 0


if __name__ == "__main__":
    sys.exit(main())
