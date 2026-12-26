#!/usr/bin/env python3
# formstrain 이 옵션이 붙은 *PART(_CONTACT · _INERTIA …)의 셸 파트도 맨 *PART 와 똑같이 읽는지 보는 회귀
"""formstrain 의 대상 파트(2026-12-26).

  예전엔 대상을 안 적으면 옵션 꼴 *PART 의 셸 파트를 말없이 건너뛰었고(rc 0), 적으면 「target PID 3 not found」 로 rc 1 이었다. 이제 맨 *PART 와 같은 카드를 낸다.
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

    def run(deck, target, op):
        write("p.k", deck)
        if os.path.exists(os.path.join(d, "o.k")):
            os.remove(os.path.join(d, "o.k"))
        write("o.yaml", "base_model: p.k\noutput: o\ndynain_embed: true\noperations:\n  - type: formstrain\n    min_curvature: 0.0001\n" + (("    " + target + "\n") if target else ""))
        r = subprocess.run([b, op, "o.yaml"], cwd=d, capture_output=True, text=True, errors="replace", timeout=120)
        out, on = [], False
        for l in open(os.path.join(d, "o.k"), errors="replace") if os.path.exists(os.path.join(d, "o.k")) else []:
            if l[:1] == "*":
                on = l.startswith("*INITIAL_STRESS_SHELL")
            elif on and l[:1] != "$":
                out.append(l.rstrip("\n"))
        return r.returncode, out, " ".join(l for l in (r.stdout + r.stderr).splitlines() if "[ERROR]" in l or "[WARN]" in l)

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
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%d 항 가운데 실패 %d" % (N[0], len(FAILS)))
    for f in FAILS:
        print("FAIL " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
