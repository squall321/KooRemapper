#!/usr/bin/env python3
# wrap · indent 가 셸 · 두께 셸 번호에 *INITIAL_STRESS_SOLID 를 쓰지 않고, 한 층 솔리드의 굽힘 응력이 0 이면 말하는지 보는 회귀
"""초기 응력을 받을 수 있는 요소인가(2026-12-26).

  W. wrap 은 솔리드에만 쓴다(squeeze D16 · bend 와 같은 규칙) — 대상이 셸 · 두께 셸뿐이면 rc 1 · 산출 없음, 섞였으면 솔리드에만 쓰고 [WARN] 한 줄. 예전엔 셸 번호에
     *INITIAL_STRESS_SOLID 를 썼다(rc 0 · LS-DYNA 는 없는 솔리드를 가리키는 카드로 읽는다). 솔리드의 값은 예전 그대로다.
  I. indent(stress: true)도 두께 셸 번호에 쓰지 않는다. stress: false 는 형상만 옮긴다.
  L. bend(두 mode) · indent 의 대상이 두께 방향 한 층이면 요소 중심이 중면이라 응력이 모두 0 이다 — 덱은 그대로 쓰고 [WARN] 한 줄. 두 층이면 · 곡률이 없으면 말이 없다.
  R. assemble 의 replace(prestress: true)는 새 요소가 하나도 응력을 셀 수 없으면(모두 뒤집혔다) 단독 prestress 처럼 rc 1 · 산출 없음이다. 예전엔 응력이 없는 덱을
     [WARN] 과 rc 0 으로 냈다. 일부만 뒤집혔으면 나머지에 쓰고 수를 말한다(예전 그대로).
사용: python3 -B tools/regress/test_stress_solids_only.py <KooRemapper 바이너리>
"""
import math
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_results_on_removed_elements as T   # noqa: E402 — 그 시험의 덱 · 단계 글 그대로

FAILS, N = [], [0]
WRAP = "  - type: wrap\n    target_pid: %s\n    axis: z\n    center: [-10.0, 0.0]\n    tension: 100.0\n"
BEND = {m: T.STRESS["bend"].replace("mode: stress", "mode: " + m) for m in ("stress", "deform")}
INDENT = T.STRESS["indent"]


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
    d = tempfile.mkdtemp(prefix="ssolid_")

    def write(name, text):
        with open(os.path.join(d, name), "w") as f:
            f.write(text)

    def run(op, ops, base, head=""):
        """(rc, [ERROR], [WARN] 줄, 산출, {요소: 응력 여섯}) — op 이 assemble 이면 통합, 아니면 단독 명령"""
        for f in ("o.k", "o.dynain"):
            if os.path.exists(os.path.join(d, f)):
                os.remove(os.path.join(d, f))
        write("o.yaml", "base_model: %s\noutput: o\n%soperations:\n%s" % (base, head, ops))
        r = subprocess.run([b, op, "o.yaml"], cwd=d, capture_output=True, text=True, errors="replace", timeout=120)
        log, got, on, eid = r.stdout + r.stderr, {}, False, None
        for f in ("o.k", "o.dynain"):
            p = os.path.join(d, f)
            for l in open(p, errors="replace") if os.path.exists(p) else []:
                if l[:1] == "*":
                    on, eid = l.startswith("*INITIAL_STRESS_SOLID"), None
                elif on and l[:1] != "$":
                    if eid is None:
                        eid = int(l[:10])
                    else:
                        got[eid], eid = [float(l[k:k + 10]) for k in range(0, 60, 10)], None
        return (r.returncode, " ".join(l for l in log.splitlines() if "[ERROR]" in l), [l.strip() for l in log.splitlines() if "[WARN]" in l],
                [f for f in ("o.k", "o.dynain") if os.path.exists(os.path.join(d, f))], got)

    two = T.deck({1: ((0, 0, 0), (4, 4, 2), 1.0)})
    one = T.deck({1: ((0, 0, 0), (4, 4, 1), 1.0)})
    sec = "*SECTION_SOLID\n" + T.g(1, 1) + "\n"
    assert two.count(sec) == 1
    shell_sec = "*SECTION_SHELL\n" + T.g(1, 2) + "\n" + T.g(0.1, 0.1, 0.1, 0.1) + "\n"
    n = lambda i, j: 1 + i + 5 * j
    skin = "".join("*ELEMENT_SHELL\n" + "".join("%8d" % v for v in (100 + 4 * j + i, 1, n(i, j), n(i + 1, j), n(i + 1, j + 1), n(i, j + 1))) + "\n" for j in range(4) for i in range(4))
    cut = two.index("*ELEMENT_SOLID")
    write("two.k", two)
    write("one.k", one)
    write("shell.k", two[:cut].replace(sec, shell_sec) + skin + "*END\n")
    write("tshell.k", two.replace("*ELEMENT_SOLID", "*ELEMENT_TSHELL").replace(sec, "*SECTION_TSHELL\n" + T.g(1, 1) + "\n\n"))
    write("mix.k", two.replace("*END", skin + "*END"))                                             # 솔리드 32 + 셸 16
    half = two[cut:].replace("*ELEMENT_SOLID", "*ELEMENT_TSHELL", 16)                                   # 아래층 16 은 두께 셸 · 위층 16 은 솔리드
    write("tmix.k", two[:cut] + half)
    try:
        print("[W wrap]")
        rc, e, w, _, want = run("wrap", WRAP % "[1]", "two.k")
        check("솔리드 파트는 예전 그대로 — 요소 32 개 · 경고 없음", rc == 0 and len(want) == 32 and not w, (rc, len(want), w, e))
        for op in ("wrap", "assemble"):
            bad = []
            for deck, kind in (("shell.k", "셸 16 개 · 두께 셸 0 개"), ("tshell.k", "셸 0 개 · 두께 셸 32 개")):
                rc, e, w, made, got = run(op, WRAP % "[1]", deck)
                if rc != 1 or made or "wrap 은 솔리드만" not in e or kind not in e:
                    bad.append((deck, rc, made, len(got), e[:200]))
            check("★%s — 대상이 셸 · 두께 셸뿐이면 rc 1 · 수를 말한다 · 산출 없음" % op, not bad, bad)
            bad = []
            for deck, solids, kind in (("mix.k", range(1, 33), "솔리드 32 개에만 초기 응력을 쓰고 셸 16 개 · 두께 셸 0 개"), ("tmix.k", range(17, 33), "솔리드 16 개에만 초기 응력을 쓰고 셸 0 개 · 두께 셸 16 개")):
                rc, e, w, _, got = run(op, WRAP % "[1]", deck)
                if rc != 0 or set(got) != set(solids) or len(w) != 1 or kind not in w[0]:
                    bad.append((deck, rc, sorted(got)[:3], len(got), w, e[:200]))
            check("★%s — 섞였으면 솔리드에만 쓰고 [WARN] 한 줄이 수를 말한다" % op, not bad, bad)
        rc, e, w, _, got = run("assemble", WRAP % "[1]", "tmix.k")
        check("섞인 파트의 솔리드 값은 솔리드만 있을 때와 같다(반지름 · 중심은 모든 요소로 잰다)", rc == 0 and got and all(got[k] == want[k] for k in got), (rc, [(k, got[k], want[k]) for k in list(got)[:1]]))
        # 앞 op 이 더한 요소도 같다 — restack 이 지은 두께 셸 층
        layer = "      - thickness: 1.0\n" + T.MAT
        for typ, okrc in (("solid", 0), ("tshell", 1)):
            y = "  - type: restack\n    target_pid: 1\n    direction: z\n    element_type: %s\n    layers:\n" % typ + layer * 2
            rc, e, w, made, got = run("assemble", y + WRAP % "[2, 3]", "two.k")
            check("%s앞 단계(restack %s)가 지은 층 — rc %d" % ("★" if okrc else "", typ, okrc), rc == okrc and (bool(got) if okrc == 0 else not made and "두께 셸 32 개" in e), (rc, made, len(got), e[:300]))

        print("[I indent 와 두께 셸]")
        for op in ("indent", "assemble"):
            rc, e, w, made, got = run(op, INDENT, "tshell.k")
            check("★%s stress: true — 두께 셸뿐이면 rc 1 · stress: false 를 안내한다 · 산출 없음" % op, rc == 1 and not made and "두께 셸 32 개뿐" in e and "stress: false" in e, (rc, made, len(got), e[:300]))
            rc, e, w, made, got = run(op, INDENT.replace("stress: true", "stress: false"), "tshell.k")
            check("%s stress: false — 두께 셸도 형상은 옮긴다(rc 0 · 응력 없음)" % op, rc == 0 and made and not got, (rc, made, len(got), e[:300]))
            rc, e, w, _, got = run(op, INDENT, "tmix.k")
            _, _, _, _, all_ = run(op, INDENT, "two.k")
            check("★%s — 두께 셸이 섞였으면 솔리드에만 쓰고(값 그대로) [WARN] 한 줄" % op, rc == 0 and got and got == {k: v for k, v in all_.items() if k > 16} and len(w) == 1 and "두께 셸 16 개" in w[0], (rc, len(got), len(all_), w, e[:200]))

        print("[L 두께 방향 한 층]")
        says = lambda w: [x for x in w if "초기 응력이 모두 0" in x]
        zero = lambda got: bool(got) and all(abs(v) == 0 for r in got.values() for v in r)
        flat = T.STRESS["bend"].replace("0.01*x1*x1", "0.01*x1")
        for name, y, cnt in (("bend(stress)", BEND["stress"], 16), ("bend(deform)", BEND["deform"], 16), ("indent", INDENT, 12)):
            for op in (name.split("(")[0], "assemble"):
                rc, e, w, _, got = run(op, y, "one.k")
                check("★%s(%s) — 한 층이면 응력이 0 이라고 말한다(rc 0 · 카드는 그대로)" % (name, op), rc == 0 and len(got) == cnt and zero(got) and len(says(w)) == 1 and "솔리드 %d 개" % cnt in w[0] and "direction: z" in w[0], (rc, len(got), w, e[:200]))
                rc, e, w, _, got = run(op, y, "two.k")
                check("%s(%s) — 두 층이면 응력이 있고 말이 없다" % (name, op), rc == 0 and got and not zero(got) and not w, (rc, len(got), w, e[:200]))
        rc, e, w, _, got = run("assemble", flat, "one.k")
        check("곡률이 없으면(기울이기만) 0 이 맞다 — 말이 없다", rc == 0 and zero(got) and not says(w), (rc, len(got), w, e[:200]))
        rc, e, w, _, got = run("assemble", "  - type: split\n    target_pid: 1\n    direction: z\n    divisions: 2\n" + BEND["stress"], "one.k")
        check("안내대로 split 으로 두 층을 만들면 응력이 있다", rc == 0 and got and not zero(got) and not says(w), (rc, len(got), w, e[:300]))
        stack = T.deck({1: ((0, 0, 0), (4, 4, 1), 1.0), 2: ((0, 0, 1), (4, 4, 1), 1.0)})
        write("stack.k", stack)
        rc, e, w, _, got = run("assemble", BEND["stress"].replace("target_pid: 1", "target_pids: [1, 2]"), "stack.k")
        check("한 층짜리 파트 둘을 함께 굽히면 중면이 그 사이라 응력이 있다 — 말이 없다", rc == 0 and len(got) == 32 and not zero(got) and not says(w), (rc, len(got), w, e[:200]))

        print("[R replace 의 뒤집힌 요소]")

        def arc(r, half=1.0, cells=8):   # 반지름 r 의 원호로 굽은 셸 — 상세 메시의 두께 절반이 r 보다 크면 안쪽 요소가 뒤집힌다
            L, k, ids = ["*KEYWORD", "*NODE"], 0, {}
            for j in range(3):
                for i in range(cells + 1):
                    k, a = k + 1, half * (2.0 * i / cells - 1)
                    ids[i, j] = k
                    L.append("%8d%16.8f%16.8f%16.8f" % (k, r * math.sin(a), 2.0 * j, r - r * math.cos(a)))
            for j in range(2):
                for i in range(cells):
                    L += ["*ELEMENT_SHELL", "".join("%8d" % v for v in (1 + i + cells * j, 1, ids[i, j], ids[i + 1, j], ids[i + 1, j + 1], ids[i, j + 1]))]
            return "\n".join(L + ["*END"]) + "\n"

        write("tight.k", arc(0.5))
        write("wide.k", arc(8.0, 0.5))
        write("thick.k", T.deck({1: ((0, 0, 0), (4, 2, 1), 4.0)}))
        write("three.k", T.deck({1: ((0, 0, 0), (4, 2, 3), 1.0)}))
        rep = "  - type: replace\n    target_pid: 1\n    detail_flat: %s\n    shell_bent: %s\n    prestress: %s\n"
        rc, e, w, made, got = run("assemble", rep % ("thick.k", "tight.k", "true"), "two.k")
        check("★새 요소 8 개가 모두 뒤집혔으면 rc 1 · 첫 요소와 까닭 · prestress: false 를 안내한다 · 산출 없음",
              rc == 1 and not made and "replace:" in e and "8 개 모두" in e and "EID 1" in e and "뒤집힌 요소" in e and "prestress: false" in e, (rc, made, w, e))
        rc, e, w, made, got = run("assemble", rep % ("thick.k", "tight.k", "false"), "two.k")
        check("prestress: false 면 뒤집혔어도 예전 그대로 바꾼다(rc 0)", rc == 0 and made and not got, (rc, made, e))
        rc, e, w, made, got = run("assemble", rep % ("three.k", "wide.k", "true"), "two.k")
        check("뒤집히지 않은 상세 메시는 예전 그대로 — 요소 24 개에 쓴다", rc == 0 and len(got) == 24 and not [x for x in w if "초기 응력" in x], (rc, len(got), w, e))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%d 항 가운데 실패 %d" % (N[0], len(FAILS)))
    for f in FAILS:
        print("FAIL " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
