#!/usr/bin/env python3
# restack · merge · fillet 회귀 — 번호 · SECID · MID · HGID 를 `&변수` 로 적은 *PART 를 수로 적은 파트처럼 보거나, 못 읽은 까닭을 바로 말한다
"""매개변수로 적은 *PART (2026-12-28).

왜 이 시험이 있나.

  restack 의 강체 · *PART_INERTIA 관문과 요소식 · 모래시계 · 열 재질 물려받기가 *PART 를 수로 적은 번호로만 찾았다. 번호나 MID 를 `&변수` 로 적은 강체 파트가 말없이 변형체 여러 층이
  됐고, 보통 파트는 새 층의 ELFORM 이 2 에서 1 로 바뀌고 HGID · TMID 를 잃었다(rc 0). fillet 의 강체 관문은 MID 를 `&변수` 로 적은 파트를 지나쳤다. merge 는 rc 1 이지만 까닭으로
  「이 덱에 없다 · flatten_includes」 를 댔다 — 카드는 덱에 있고 인클루드를 펴도 달라지지 않는다.

무엇을 보나.
  1. restack 의 강체 · *PART_INERTIA — 번호 · MID · *MAT_RIGID 의 MID 를 변수로 적어도 rc 1. 재질만 인클루드에 있어도(그 번호가 변수라도)
  2. restack 의 물려받기 — 산출이 수로 적은 덱과 *PART 원 줄 말고 같다
  3. 값을 하나로 정하지 못하면 [WARN] 으로 그 칸을 말한다
  4. merge(단독 · assemble)의 까닭 — 번호 · MID 칸의 변수를 말하고 flatten_includes 를 권하지 않는다. 인클루드에 있는 파트는 예전 글
  5. fillet 의 강체 관문

usage: test_part_card_parameter.py <KooRemapper 바이너리>
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_dead_ref_mass_cells as M  # noqa: E402
import test_fillet_pidrefs as FIL  # noqa: E402
from elem_decks import Case  # noqa: E402


def c10(*v):
    return "".join("%10s" % x for x in v)


PARAM = ["*PARAMETER", "I p          1", "I s          4", "I m          7", "I h          5", "I t          8"]
RIGID = lambda mid: ["*MAT_RIGID", c10(mid, "7.8e-9", "2.0e5", "0.3"), c10("0.0", 0, 0), c10("0.0")]  # noqa: E731
SOFT = lambda mid: ["*MAT_ELASTIC", c10(mid, "7.8e-9", "2.0e5", "0.3")]  # noqa: E731
CARDS = ["*SECTION_SOLID", c10(4, 2), "*HOURGLASS", c10(5, 4, "0.05"), "*MAT_THERMAL_ISOTROPIC", c10(8, "7.8e-9", 0), c10("460.0", "50.0")]


def model(part, extra, pids=(1, 1), kw="*PART", tail=()):
    """파트 1 의 카드(PID SECID MID EOSID HGID GRAV ADPOPT TMID)를 part 로 갈아 낀 덱"""
    text = M.model("표준", lambda iw, rw, cc, b: PARAM + list(extra), pids=pids)
    old = "\n".join(["*PART", "p1", c10(1, 1, 1)])
    assert old in text
    return text.replace(old, "\n".join([kw, "p1", c10(*part)] + list(tail)))


def main():
    c = Case(sys.argv[1], "partpar")

    def run(op, text, asm=False, files=None, policy=""):
        for n in ("o.k",):
            if os.path.exists(c.path(n)):
                os.remove(c.path(n))
        for n, t in (files or {}).items():
            c.put(n, t)
        c.put("m.k", text)
        if op == "restack":
            c.put("c.yaml", "model: m.k\noutput: o.k\ntarget_pid: 1\ndirection: z\n" + policy + "layers:\n" + "".join("  - title: L%d\n" % k + M.LAYER for k in range(3)))
        elif asm:
            c.put("c.yaml", 'base_model: m.k\noutput: o\noperations:\n  - type: merge\n    direction: z\n    method: vrh\n    pids: [1, 2]\n    name: "one"\n')
        else:
            c.put("c.yaml", 'model: m.k\noutput: o.k\ndirection: z\nmethod: vrh\nmerge:\n  - pids: [1, 2]\n    name: "one"\n')
        rc, log = c.run("assemble" if asm else op, "c.yaml")
        return rc, log, open(c.path("o.k"), encoding="utf-8").read().splitlines() if os.path.exists(c.path("o.k")) else []

    print("1. restack 의 강체 · *PART_INERTIA")
    for name, pid, mid, mat in (("모두 수", 1, 7, 7), ("번호 &p", "&p", 7, 7), ("번호 <p>", "<p>", 7, 7), ("MID &m", 1, "&m", 7), ("*MAT_RIGID 의 &m", 1, 7, "&m"), ("셋 다", "&p", "&m", "&m")):
        rc, log, t = run("restack", model((pid, 1, mid), RIGID(mat)))
        c.check("강체 · %s — rc 1 이고 강체를 말하고 파일이 없다" % name, rc == 1 and "강체 파트입니다" in log and "MID 7" in log and not t, "rc=%d %s" % (rc, log[-400:]))
    tail = [c10("0.5", "0.5", "1.0", "1.0", 0, 0), c10("1.0", 0, 0, "1.0", 0, "1.0"), c10(0, 0, 0)]
    for name, pid in (("번호 1", 1), ("번호 &p", "&p")):
        rc, log, t = run("restack", model((pid, 1, 7), SOFT(7), kw="*PART_INERTIA", tail=tail))
        c.check("*PART_INERTIA · %s — rc 1 이고 파일이 없다" % name, rc == 1 and "*PART_INERTIA 가 걸려" in log and not t, "rc=%d %s" % (rc, log[-400:]))
    inc = {"r.k": "\n".join(["*KEYWORD"] + RIGID(7) + ["*END", ""])}
    rc, log, t = run("restack", model((1, 1, 7), ["*INCLUDE", "r.k"]), files=inc, policy="pid_refs: warn\n")
    c.check("강체 재질이 인클루드 안 · pid_refs: warn — rc 1 이고 파일이 없다", rc == 1 and "강체 파트입니다" in log and not t, "rc=%d %s" % (rc, log[-400:]))
    # 인클루드의 *MAT_RIGID 가 번호를 변수로 적었다 — 값은 주 덱 · 그 인클루드 · 그 인클루드의 _LOCAL 에 있을 수 있다
    for name, mat, head in (("&m(주 덱의 값)", "&m", []), ("<m>", "<m>", []), ("&q(인클루드의 값)", "&q", ["*PARAMETER", "I q          7"]),
                            ("&q(인클루드의 _LOCAL)", "&q", ["*PARAMETER_LOCAL", "I q          7"])):
        for part, mid in (("7", 7), ("&m", "&m")):
            inc = {"r.k": "\n".join(["*KEYWORD"] + head + RIGID(mat) + ["*END", ""])}
            rc, log, t = run("restack", model((1, 1, mid), ["*INCLUDE", "r.k"]), files=inc, policy="pid_refs: warn\n")
            c.check("강체 재질이 인클루드 안 · 번호 %s · 파트의 MID %s — rc 1 이고 파일이 없다" % (name, part), rc == 1 and "강체 파트입니다" in log and not t, "rc=%d %s" % (rc, log[-400:]))
    inc = {"r.k": "\n".join(["*KEYWORD", "*PARAMETER", "I q          9"] + RIGID("&q") + SOFT(7) + ["*END", ""])}
    rc, log, t = run("restack", model((1, 1, 7), ["*INCLUDE", "r.k"]), files=inc, policy="pid_refs: warn\n")
    c.check("인클루드의 강체 &q 가 다른 번호(9) — 막지 않는다", rc == 0 and "강체 파트입니다" not in log and t, "rc=%d %s" % (rc, log[-400:]))
    inc = {"r.k": "\n".join(["*KEYWORD"] + RIGID("&q") + SOFT(7) + ["*END", ""])}
    rc, log, t = run("restack", model((1, 1, 7), ["*PARAMETER", "I q          7", "*PARAMETER", "I q          9", "*INCLUDE", "r.k"]), files=inc, policy="pid_refs: warn\n")
    c.check("인클루드의 강체 &q 를 두 값으로 정의했다 — 짐작으로 막지 않는다", rc == 0 and "강체 파트입니다" not in log and t, "rc=%d %s" % (rc, log[-400:]))

    print("2. restack 의 물려받기")
    lit = (1, 4, 7, 0, 5, 0, 0, 8)
    rc, log, want = run("restack", model(lit, SOFT(7) + CARDS))
    got = [l.split() for i, l in enumerate(want) if i and want[i - 1].startswith("$#     pid     secid")]
    c.check("수로 적은 덱 — 새 층 셋이 HGID 5 · TMID 8 · ELFORM 2", rc == 0 and len(got) == 3 and all(g[4] == "5" and g[7] == "8" for g in got) and
            all(any(l.split()[:2] == [g[1], "2"] for l in want) for g in got), "rc=%d %s" % (rc, got))
    for name, cells in (("번호 &p", ("&p",) + lit[1:]), ("SECID &s", (1, "&s") + lit[2:]), ("HGID &h", lit[:4] + ("&h",) + lit[5:]), ("TMID &t", lit[:7] + ("&t",)),
                        ("모두", ("&p", "&s", "&m", 0, "&h", 0, 0, "&t"))):
        rc, log, t = run("restack", model(cells, SOFT(7) + CARDS))
        c.check("%s — 원 *PART 줄 말고는 수로 적은 덱과 같다" % name, rc == 0 and c10(*cells) in t and [l for l in t if l != c10(*cells)] == [l for l in want if l != c10(*lit)],
                "rc=%d %s" % (rc, sorted(set(t) ^ set(want))))

    print("3. 값을 하나로 정하지 못하는 칸")
    twice = ["*PARAMETER", "I m          9"]
    for name, cells, cell, extra in (("정의 없는 번호 &x", ("&x", 1, 7), "&x", []), ("값이 둘인 MID &m", (1, 1, "&m"), "MID &m", twice), ("정의 없는 HGID &x", (1, 1, 7, 0, "&x"), "HGID &x", [])):
        rc, log, t = run("restack", model(cells, SOFT(7) + extra))
        c.check("restack · %s — [WARN] 으로 그 칸을 말한다" % name, rc == 0 and any("[WARN] restack" in l and cell in l and "강체인지" in l for l in log.splitlines()), "rc=%d %s" % (rc, log[-500:]))
    rc, log, t = run("restack", model(lit, SOFT(7) + CARDS + ["*PART", "딴 파트", c10("&x", 1, 1)]))
    c.check("restack · 다른 *PART 의 번호만 모른다 — 말하지 않는다", rc == 0 and "강체인지" not in log, log[-500:])

    print("4. merge 의 까닭")
    for asm in (False, True):
        who = "assemble 의 merge" if asm else "merge"
        for name, cells, say in (("번호 &p", ("&p", 1, 7), "번호 칸을 매개변수(&p)"), ("번호 <p>", ("<p>", 1, 7), "번호 칸을 매개변수(<p>)"), ("MID &m", (1, 1, "&m"), "MID 칸을 매개변수(&m)"),
                                 ("정의 없는 번호 &x", ("&x", 1, 7), "번호 칸이 매개변수(&x)")):
            rc, log, t = run("merge", model(cells, SOFT(7), pids=(1, 2)), asm)
            c.check("%s · %s — 그 칸을 말하고 flatten_includes 를 권하지 않는다" % (who, name), rc == 1 and not t and say in log and "PID 1" in log and "flatten_includes" not in log, "rc=%d %s" % (rc, log[-500:]))
        rc, log, t = run("merge", model((1, 1, 7), SOFT("&m"), pids=(1, 2)), asm)
        c.check("%s · *MAT 의 번호 &m — 그 꼴을 읽지 못한다고 말한다" % who, rc == 1 and not t and "매개변수로 적은 *MAT" in log, "rc=%d %s" % (rc, log[-500:]))
        text = model((1, 1, 1), [], pids=(1, 2))
        card = "\n".join(["*PART", "p1", c10(1, 1, 1)])
        rc, log, t = run("merge", text.replace(card, "*INCLUDE\np.k"), asm, files={"p.k": "*KEYWORD\n" + card + "\n*END\n"})
        c.check("%s · *PART 가 인클루드 안 — flatten_includes 를 권한다" % who, rc == 1 and not t and "flatten_includes" in log and "매개변수(" not in log, "rc=%d %s" % (rc, log[-500:]))

    print("5. fillet 의 강체 관문")
    card = "\n".join(["*PART", "conv", c10(1, 1, 1)])
    for i, (name, mid, mat) in enumerate((("모두 수", 7, 7), ("MID &m", "&m", 7), ("*MAT_RIGID 의 &m", 7, "&m"))):
        text = FIL.deck(PARAM + RIGID(mat))
        assert card in text
        rc, log, t = FIL.one(c.b, c.d, "f%d" % i, text.replace(card, "\n".join(["*PART", "conv", c10(1, 1, mid)])))
        c.check("fillet · %s — rc 1 이고 강체를 말한다" % name, rc == 1 and "강체 파트입니다" in log and not t, "rc=%d %s" % (rc, log[-400:]))
    inc = {"r.k": "\n".join(["*KEYWORD"] + RIGID("&m") + ["*END", ""])}
    for i, mid in enumerate((7, "&m")):
        rc, log, t = FIL.one(c.b, c.d, "g%d" % i, FIL.deck(PARAM + ["*INCLUDE", "r.k"]).replace(card, "\n".join(["*PART", "conv", c10(1, 1, mid)])), files=inc)
        c.check("fillet · 인클루드의 *MAT_RIGID &m · 파트의 MID %s — rc 1 이고 강체를 말한다" % mid, rc == 1 and "강체 파트입니다" in log and not t, "rc=%d %s" % (rc, log[-400:]))
    c.done()
    return 1 if c.fails else 0


if __name__ == "__main__":
    sys.exit(main())
