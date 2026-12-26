#!/usr/bin/env python3
# formstrain 이 옵션이 붙은 *PART(_CONTACT · _INERTIA …)의 셸 파트도 맨 *PART 와 똑같이 읽는지 보는 회귀
"""formstrain 의 대상 파트(2026-12-26).

  예전엔 대상을 안 적으면 옵션 꼴 *PART 의 셸 파트를 말없이 건너뛰었고(rc 0), 적으면 「target PID 3 not found」 로 rc 1 이었다. 이제 맨 *PART 와 같은 카드를 낸다.
  셈하지 못하는 파트(*PART_COMPOSITE · *PART 나 *SECTION_SHELL 이 인클루드에만 있는 것)는 번호와 까닭을 말한다 — 예전엔 말이 없거나 없는 카드를 탓했다. 표준 · LONG · 쉼표 덱.
사용: python3 -B tools/regress/test_formstrain_part_variants.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_results_on_removed_elements as T   # noqa: E402 — 그 시험의 덱 그대로
from elem_decks import Grid, deck as cards, rows  # noqa: E402

FAILS, N = [], [0]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:900]))


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="fspart_")

    def write(name, text):
        with open(os.path.join(d, name), "w") as f:
            f.write(text)

    def run(deck, target, op, top=""):
        write("p.k", deck)
        if os.path.exists(os.path.join(d, "o.k")):
            os.remove(os.path.join(d, "o.k"))
        write("o.yaml", "base_model: p.k\noutput: o\ndynain_embed: true\n" + top + "operations:\n  - type: formstrain\n    min_curvature: 0.0001\n" + (("    " + target + "\n") if target else ""))
        r = subprocess.run([b, op, "o.yaml"], cwd=d, capture_output=True, text=True, errors="replace", timeout=120)
        out, on = [], False
        for l in open(os.path.join(d, "o.k"), errors="replace") if os.path.exists(os.path.join(d, "o.k")) else []:
            if l[:1] == "*":
                on = l.startswith("*INITIAL_STRESS_SHELL")
            elif on and l[:1] != "$":
                out.append(l.rstrip("\n"))
        return r.returncode, out, " ".join(l for l in (r.stdout + r.stderr).splitlines() if "[ERROR]" in l or "[WARN]" in l or "no eligible" in l)

    plain = T.deck({}, plate=3)
    card = "*PART\nplate\n" + T.g(3, 3, 3)
    assert plain.count(card) == 1
    variants = {
        "_CONTACT": plain.replace(card, card.replace("*PART", "*PART_CONTACT") + "\n" + T.g(0.2, 0.1)),
        "_INERTIA": plain.replace(card, card.replace("*PART", "*PART_INERTIA") + "\n" + T.g(0, 0, 0, 1.0) + "\n" + T.g(1, 0, 0, 1, 0, 1) + "\n" + T.g(0, 0, 0)),
        "_CONTACT 쉼표": plain.replace(card, "*PART_CONTACT\nplate\n3,3,3\n0.2,0.1"),
        "_CONTACT+(20 칸)": plain.replace(card, "*PART_CONTACT+\nplate\n" + "".join("%20d" % v for v in (3, 3, 3)) + "\n" + "".join("%20s" % v for v in (0.2, 0.1))),
        "_CONTACT 재질이 인클루드에": None}
    cut = plain.index("*MAT_PIECEWISE_LINEAR_PLASTICITY")
    end = plain.index("*ELEMENT_SHELL", cut)
    write("mat.k", "*KEYWORD\n" + plain[cut:end] + "*END\n")
    variants["_CONTACT 재질이 인클루드에"] = (plain[:cut] + plain[end:]).replace(card, card.replace("*PART", "*PART_CONTACT") + "\n" + T.g(0.2, 0.1)).replace("*END", "*INCLUDE\nmat.k\n*END")
    try:
        for op in ("formstrain", "assemble"):
            for target in ("", "target_pid: 3", "target_pids: [3]"):
                rc, want, _ = run(plain, target, op)
                check("%s(%s) — 맨 *PART: 셸 8 개" % (op, target or "대상 없음"), rc == 0 and len(want) == 24, (rc, len(want)))
                for name, deck in variants.items():
                    rc, got, msg = run(deck, target, op)
                    check("★%s(%s) — *PART%s 도 같은 카드" % (op, target or "대상 없음", name), rc == 0 and got == want, (rc, len(got), msg))
        two = plain.replace("*END", "*PART_CONTACT\nother\n" + T.g(4, 3, 3) + "\n" + T.g(0.2, 0.1) + "\n*ELEMENT_SHELL\n" + "\n".join("".join("%8d" % v for v in e) for e in ((99, 4, 1, 2, 7, 6), (100, 4, 2, 3, 8, 7))) + "\n*END")
        rc, got, msg = run(two, "", "assemble")
        check("★맨 *PART 와 옵션 꼴이 섞이면 둘 다 센다", rc == 0 and len(got) > 24 and any(l[:10].strip() == "99" for l in got[24:]), (rc, len(got), msg))
        rc, got, msg = run(plain, "target_pid: 5", "assemble")
        check("덱에 없는 파트는 예전 그대로 rc 1", rc == 1 and not got, (rc, msg))

        MAT = ["*MAT_PIECEWISE_LINEAR_PLASTICITY", ("c", 3, "7.85e-9", "210000.0", "0.3", "200.0", "1000.0"), ("c", 0, 0), ("c", 0), ("c", 0)]
        PART, SEC, PLY = ["*PART", "s", ("c", 3, 3, 3)], ["*SECTION_SHELL", ("c", 3, 2), ("c", 0.1, 0.1, 0.1, 0.1)], ["*PART_COMPOSITE", "s", ("c", 3, 2), ("c", 3, 0.05, 0.0, 0, 3, 0.05, 0.0, 0)]
        for fmt in ("표준", "LONG", "쉼표"):
            g = Grid()
            strip = [[g.node((x + a, y, z)) for a, y, z in ((0, 0, h), (1, 0, k), (1, 1, k), (0, 1, h))] for x, h, k in ((0, 0, 0), (1, 0, .2), (2, .2, .7))]   # 꺾인 띠 — 곡률이 있다
            shells = ["*ELEMENT_SHELL"] + [r for i, q in enumerate(strip) for r in rows(i + 1, 3, q)]
            sub = lambda c: "\n".join(cards(c, [], fmt).splitlines()[1:-2]) + "\n"   # 머리(*KEYWORD) 없는 인클루드 — 주 덱의 폭을 물려받는다
            whole = run(cards(PART + SEC + MAT + shells, g, fmt), "", "assemble")
            check("%s — 맨 덱은 셸 셋을 센다" % fmt, whole[0] == 0 and len(whole[1]) == 9 and not whole[2], (whole[0], len(whole[1]), whole[2]))
            for name, body, inc, word in (("*PART_COMPOSITE", PLY + SEC + MAT, None, "층마다 재질을 적는 파트(*PART_COMPOSITE)"), ("인클루드의 *PART_COMPOSITE", SEC + MAT, PLY, "층마다 재질을 적는 파트(*PART_COMPOSITE)"),
                                          ("인클루드에만 있는 *PART", SEC + MAT, PART, "*PART 카드가 인클루드 「i.k」 안에 있다"), ("인클루드에만 있는 *SECTION_SHELL", PART + MAT, SEC, "*SECTION_SHELL(SECID 3)이 인클루드 「i.k」 안에 있다")):
                write("i.k", sub(inc) if inc else "")
                deck = cards(body + shells + (["*INCLUDE", "i.k"] if inc else []), g, fmt)
                for op in ("formstrain", "assemble"):
                    rc, got, msg = run(deck, "", op)
                    check("★%s · %s · %s(대상 없음) — 번호와 까닭을 말하고 건너뛴다" % (fmt, name, op), rc == 0 and not got and msg.count("[WARN]") == 1 and "PID 3 " in msg and word in msg and "no eligible" not in msg, (rc, len(got), msg))
                    rc, got, msg = run(deck, "target_pid: 3", op)
                    check("★%s · %s · %s(target_pid: 3) — 같은 까닭" % (fmt, name, op), rc == (0 if "SECTION" in name else 1) and not got and "PID 3 " in msg and word in msg and "not found" not in msg, (rc, len(got), msg))
                if inc in (PART, SEC):
                    rc, got, msg = run(deck, "", "assemble", "flatten_includes: true\n")
                    check("%s · %s — flatten_includes: true 면 맨 덱과 같은 카드" % (fmt, name), rc == 0 and got == whole[1] and "FormStrain" not in msg, (rc, len(got), msg))
        for name, deck, words in (("*PART", cards(SEC + MAT + shells, g, fmt), ("no eligible", "target PID 3 not found")), ("*SECTION_SHELL", cards(PART + MAT + shells, g, fmt), ("no eligible", ""))):
            a, t = run(deck, "", "assemble"), run(deck, "target_pid: 3", "assemble")
            check("%s 가 어디에도 없으면 예전 그대로" % name, a[0] == 0 and words[0] in a[2] and "[WARN]" not in a[2] and words[1] in t[2] and not a[1] and not t[1], (a, t))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%d 항 가운데 실패 %d" % (N[0], len(FAILS)))
    for f in FAILS:
        print("FAIL " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
