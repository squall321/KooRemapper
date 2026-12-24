#!/usr/bin/env python3
# 한 assemble 에서 앞 단계가 낸 초기 응력이 뒤 단계가 지운 요소에 남지 않는지 — 종료 코드 1 · 안내 · 차례를 바꾼 산출 회귀 시험
"""초기 응력을 낸 뒤 그 요소를 지우는 단계 (15차 검토 A3 · 2026-12-23).

왜 이 시험이 있나.

  squeeze → refine 을 한 assemble 로 돌리면 dynain 의 *INITIAL_STRESS_SOLID 가 refine 이 지운 요소 번호를 그대로 들고 나왔다(rc 0 · 경고 없음).
  두 걸음이면 둘째 걸음(refine)이 「지운 요소를 가리키는 카드가 있다」 로 rc 1 이다. split · fillet 의 야코비안 고침도 같았고, restack · merge ·
  replace · strip *ELEMENT 도 지운 요소의 응력을 그대로 냈다.

무엇을 보나.
  1. 응력을 내는 단계 × 그 요소를 지우는 단계 — rc 1 · 두 단계의 이름 · 「앞에 두」 라는 안내 · 덱도 dynain 도 없다(따로 쓰기 · 덱에 넣기 둘 다).
  2. 차례를 바꾸면(지우는 단계를 앞에) rc 0 이고 응력은 모두 덱에 있는 요소의 것이다.
  3. restack · merge 의 pid_refs: warn 은 두 걸음처럼 멈추지 않는다 — [WARN] 한 번 · 요소와 응력이 두 걸음과 같다.
  4. 지우지 않는 짝은 그대로다 — 다른 파트를 나눔 · 번호를 그대로 두는 disconnect · 차수 바꾸기 · 나눌 것이 없는 파트. 산출이 두 걸음과 같다.
  5. 글이 대는 단계 — 「Operation n/N」 의 그 번호와 이름이다. 이미 지운 셸에 formstrain 이 응력을 내면 지운 단계를 댄다(예전엔 「앞 단계()」 · 할 수 없는 안내).

usage: test_results_on_removed_elements.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:900]))


def g(*v):
    return "".join("%10s" % x for x in v)


def deck(boxes, plate=None, flip=None, to2=()):
    """boxes — {pid: (원점, 칸 수, 칸 크기)} · plate — 휜 셸 판의 PID · flip — 뒤집어 적을 요소(야코비안 고침이 쪼갠다) · to2 — PID 2 로 적을 요소"""
    nodes, el, n, e = [], [], 0, 0
    for pid, (o, m, h) in boxes.items():
        ids = {}
        for k in range(m[2] + 1):
            for j in range(m[1] + 1):
                for i in range(m[0] + 1):
                    n += 1
                    ids[i, j, k] = n
                    nodes.append("%8d%16.8f%16.8f%16.8f" % (n, o[0] + i * h, o[1] + j * h, o[2] + k * h))
        for k in range(m[2]):
            for j in range(m[1]):
                for i in range(m[0]):
                    e += 1
                    c = [ids[i + x, j + y, k + z] for z in (0, 1) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
                    if e == flip:
                        c = c[4:] + c[:4]
                    el += ["*ELEMENT_SOLID", "".join("%8d" % x for x in [e, 2 if e in to2 else pid] + c)]
    out = ["*KEYWORD", "*NODE"] + nodes
    if plate:
        ids = {}
        for j in range(3):
            for i in range(5):
                n += 1
                ids[i, j] = n
                out.append("%8d%16.8f%16.8f%16.8f" % (n, 2.0 * i, 2.0 * j, 40 + 0.05 * (i - 2) ** 2))
        for j in range(2):
            for i in range(4):
                e += 1
                el += ["*ELEMENT_SHELL", "".join("%8d" % x for x in [e, plate, ids[i, j], ids[i + 1, j], ids[i + 1, j + 1], ids[i, j + 1]])]
        out += ["*PART", "plate", g(plate, plate, plate), "*SECTION_SHELL", g(plate, 2), g(0.1, 0.1, 0.1, 0.1),
                "*MAT_PIECEWISE_LINEAR_PLASTICITY", g(plate, 7.85e-9, 2.1e5, 0.3, 200.0, 1000.0), g(0, 0, 0, 0), g(*[0.0] * 8), g(*[0.0] * 8)]
    for pid in boxes:
        out += ["*PART", "p%d" % pid, g(pid, pid, pid), "*SECTION_SOLID", g(pid, 1), "*MAT_ELASTIC", g(pid, 7.85e-9, 2.1e5, 0.3)]
    return "\n".join(out + el + ["*END"]) + "\n"


MAT = "        material_card: |\n          *MAT_ELASTIC\n               @MID@  7.85E-09    210000       0.3\n"
STRESS = {
    "squeeze": "  - type: squeeze\n    target_pid: 1\n    eps_x: 0.1\n    eps_z: -0.2\n",
    "bend": "  - type: bend\n    target_pid: 1\n    plane: xy\n    mode: stress\n    source: formula\n    expression: \"0.01*x1*x1\"\n",
    "indent": "  - type: indent\n    target_pid: 1\n    plane: xy\n    direction: -z\n    depth: 0.2\n    r1: 0.5\n    r2: 0.4\n    stress: true\n"
              "    shape:\n      type: polygon\n      points:\n        - [1, 1]\n        - [3, 1]\n        - [3, 3]\n        - [1, 3]\n",
    "warpage": "  - type: warpage\n    target_pid: 1\n    dat_file: w.dat\n    plane: xy\n    deflection_axis: +z\n    mode: prestress\n",
    "formstrain": "  - type: formstrain\n    target_pid: 3\n    min_curvature: 0.0001\n"}
REMOVE = {
    "refine": "  - type: refine\n    target_pid: %d\n    ratio: 2\n",
    "split": "  - type: split\n    target_pid: %d\n    divisions: 2\n    direction: z\n",
    "fillet": "  - type: fillet\n    target_pid: %d\n    radius: 0.001\n    smooth_iter: 0\n    fix_jacobian: true\n    pid_refs: warn\n",
    "restack": "  - type: restack\n    target_pid: %d\n    direction: z\n    element_type: solid\n    layers:\n" + ("      - thickness: 1.0\n" + MAT) * 2,
    "merge": "  - type: merge\n    pids: [%d]\n    direction: z\n",
    "replace": "  - type: replace\n    target_pid: %d\n    detail_flat: flat.k\n    shell_bent: bent.k\n    prestress: false\n",
    "strip": "  - type: strip\n    keywords: [\"*ELEMENT_SOLID\"]\n#%d\n"}


def ids_of(path):
    """(솔리드 번호, 셸 번호, 초기 응력이 가리키는 (족, 번호)) — 곁의 dynain 까지"""
    solid, shell, st, kw, left = set(), set(), [], "", 0
    for l in open(path, errors="replace"):
        l = l.rstrip("\n")
        if l[:1] == "*":
            kw, left = l.split()[0], 0
        elif l[:1] == "$" or not l.strip():
            continue
        elif kw == "*INCLUDE":
            a, b, c = ids_of(os.path.join(os.path.dirname(path), l.strip()))
            solid |= a
            shell |= b
            st += c
        elif kw.startswith("*ELEMENT_SOLID"):
            solid.add(int(l[:8]))
        elif kw.startswith("*ELEMENT_SHELL"):
            shell.add(int(l[:8]))
        elif kw.startswith("*INITIAL_STRESS"):
            if left:
                left -= 1
                continue
            t = [int(l[i:i + 10].strip() or 0) for i in range(0, 30, 10)]
            st.append(("셸" if "SHELL" in kw else "솔리드", t[0]))
            left = max(1, t[1]) * (max(1, t[2]) if "SHELL" in kw else 1)
    return solid, shell, st


def missing(path):
    solid, shell, st = ids_of(path)
    return len(st), [x for x in st if x[1] not in (shell if x[0] == "셸" else solid)]


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="resgone_")

    def write(name, text):
        with open(os.path.join(d, name), "w") as f:
            f.write(text)

    def run(ops, base="m.k", out="out", embed=False):
        for f in (out + ".k", out + ".dynain"):
            if os.path.exists(os.path.join(d, f)):
                os.remove(os.path.join(d, f))
        write(out + ".yaml", "base_model: %s\noutput: %s\n%smaterial:\n  E: 210000.0\n  nu: 0.3\noperations:\n%s" % (base, out, "dynain_embed: true\n" if embed else "", ops))
        r = subprocess.run([b, "assemble", out + ".yaml"], cwd=d, capture_output=True, text=True, errors="replace", timeout=120)
        return r.returncode, r.stdout + r.stderr, [f for f in (out + ".k", out + ".dynain") if os.path.exists(os.path.join(d, f))]

    write("m.k", deck({1: ((0, 0, 0), (4, 4, 2), 1.0), 2: ((20, 0, 0), (2, 2, 2), 1.0)}, plate=3))
    write("flip.k", deck({1: ((0, 0, 0), (4, 4, 2), 1.0), 2: ((20, 0, 0), (2, 2, 2), 1.0)}, plate=3, flip=22))
    write("two.k", deck({1: ((0, 0, 0), (4, 4, 2), 1.0), 2: ((20, 0, 0), (2, 2, 2), 1.0)}, plate=3, to2=range(1, 9)))   # 두 파트가 절점을 나눠 갖는다
    write("flat.k", deck({1: ((0, 0, 0), (8, 4, 2), 1.0)}))
    write("bent.k", deck({}, plate=1))
    write("w.dat", "\n".join(" ".join(str((i - 2) ** 2 * 100) for i in range(5)) for _ in range(5)) + "\n")
    out = os.path.join(d, "out.k")
    try:
        for rm, ry in REMOVE.items():
            bad = []
            for st, sy in STRESS.items():
                p = 3 if st == "formstrain" else 1
                if (p == 3 and rm != "refine") or (rm == "fillet" and st == "indent"):
                    continue                                    # 셸을 지우는 것은 refine 뿐이다(strip 은 아래 따로) · indent 는 뒤집힌 요소에 응력을 내지 않는다
                for embed in (False, True):
                    rc, log, wrote = run(sy + ry % p, "flip.k" if rm == "fillet" else "m.k", embed=embed)
                    err = " ".join(x for x in log.splitlines() if "[ERROR]" in x)
                    if rc != 1 or wrote or st not in err or (rm + ":") not in err or "초기 응력" not in err or "앞에 두" not in err:
                        bad.append((st, embed, rc, wrote, err[:200] or missing(out) if rc == 0 else err[:200]))
            check("%s — 앞 단계가 응력을 낸 요소를 지우면 rc 1 · 두 이름 · 「앞에 두」 · 산출 없음" % rm, not bad, bad[:3])
        rc, log, wrote = run(STRESS["formstrain"] + "  - type: strip\n    keywords: [\"*ELEMENT_SHELL\"]\n")
        check("strip *ELEMENT_SHELL — formstrain 뒤도 같다", rc == 1 and not wrote and "앞에 두" in log, (rc, wrote, log[-300:]))

        # 지운 단계 · 응력을 낸 단계의 번호와 이름 — 세 단계 이상 · 같은 op 두 번
        y3 = "  - type: restack\n    target_pid: 3\n    direction: auto\n    element_type: solid\n    pid_refs: warn\n    layers:\n" + ("      - thickness: 1.0\n" + MAT) * 2
        every, sq2, rf = STRESS["formstrain"].replace("    target_pid: 3\n", ""), STRESS["squeeze"].replace("target_pid: 1", "target_pid: 2"), REMOVE["refine"]
        for what, y, op, says in (
                ("restack → formstrain", y3 + every, "formstrain", "· PID 3)는 같은 실행의 앞 단계(1 단계 restack)가 지운"),
                ("squeeze → restack → refine → formstrain", STRESS["squeeze"] + y3 + rf % 2 + every, "formstrain", "앞 단계(2 단계 restack)가 지운"),
                ("restack → restack(셸) → formstrain", REMOVE["restack"] % 1 + y3 + every, "formstrain", "앞 단계(2 단계 restack)가 지운"),
                ("formstrain → restack(warn) → formstrain", every + y3 + every, "formstrain", "앞 단계(2 단계 restack)가 지운"),
                ("bend → squeeze(다른 파트) → refine", STRESS["bend"] + sq2 + rf % 1, "refine", "앞 단계(1 단계 bend)가 낸"),
                ("squeeze → squeeze → refine", STRESS["squeeze"] * 2 + rf % 1, "refine", "앞 단계(1 단계 squeeze · 2 단계 squeeze)가 낸"),
                ("refine(다른 파트) → squeeze → refine", rf % 2 + STRESS["squeeze"] + rf % 1, "refine", "앞 단계(2 단계 squeeze)가 낸")):
            rc, log, wrote = run(y)
            err = " ".join(x for x in log.splitlines() if "[ERROR]" in x)
            check("%s — 글이 그 단계의 번호와 이름을 댄다" % what, rc == 1 and not wrote and (op + ":") in err and says in err and "()" not in err, (rc, wrote, err[:300]))
        rc, log, _ = run(y3, out="s1")
        rc2, l2, _ = run(every, "s1.k", "s2")
        check("restack → formstrain — 글이 권하는 두 걸음은 rc 0", rc == rc2 == 0, (rc, rc2, (log + l2)[-300:]))

        # 차례를 바꾸면 된다 — 나눈 요소에 응력이 선다
        for rm in ("refine", "split", "fillet", "replace"):
            rc, log, wrote = run(REMOVE[rm] % 1 + STRESS["squeeze"], "flip.k" if rm == "fillet" else "m.k")
            n, gone = missing(out) if rc == 0 else (0, None)
            check("%s → squeeze — 차례를 바꾸면 rc 0 · 응력은 모두 덱에 있는 요소의 것" % rm, rc == 0 and n > 0 and not gone, (rc, n, gone, log[-300:]))

        # pid_refs: warn — 두 걸음처럼 말만 하고 쓴다
        for rm in ("restack", "merge"):
            y = REMOVE[rm] % 1 + "    pid_refs: warn\n" if rm == "merge" else (REMOVE[rm] % 1).replace("    layers:", "    pid_refs: warn\n    layers:")
            rc, log, _ = run(STRESS["squeeze"] + y + REMOVE["refine"] % 2)
            rc0, l0, _ = run(STRESS["squeeze"], out="s1")
            rc2, l2, _ = run(y + REMOVE["refine"] % 2, "s1.k", "s2")
            a, c = [ids_of(os.path.join(d, f)) if r == 0 else ((), (), []) for f, r in (("out.k", rc), ("s2.k", rc2))]
            warns = [x for x in log.splitlines() if "[WARN]" in x and "초기 응력" in x]
            check("%s(pid_refs: warn) — rc 0 · [WARN] 한 번(뒤 단계가 다시 말하지 않는다) · 두 걸음과 같은 요소 · 응력" % rm,
                  rc == rc2 == 0 and len(warns) == 1 and rm + ":" in warns[0] and a[:2] == c[:2] and sorted(a[2]) == sorted(c[2]) and a[2], (rc, rc2, warns, l2[-300:]))

        # 지우지 않는 짝은 그대로
        same = {
            "refine(다른 파트)": REMOVE["refine"] % 2, "split(다른 파트)": REMOVE["split"] % 2, "merge(다른 파트)": REMOVE["merge"] % 2 + "    pid_refs: warn\n",
            "disconnect full": "  - type: disconnect\n    target_pid: 1\n    mode: full\n", "disconnect mefem": "  - type: disconnect\n    mode: mefem\n    failure_strain: 0.1\n",
            "disconnect czm": "  - type: disconnect\n    mode: czm\n    cohesive_part_id: 99\n    failure_strain: 0.1\n",
            "hex20": "  - type: hex20\n    target_pid: 1\n", "strip *ELEMENT_SHELL": "  - type: strip\n    keywords: [\"*ELEMENT_SHELL\"]\n",
            "squeeze(한 번 더)": STRESS["squeeze"].replace("target_pid: 1", "target_pid: 2")}
        bad = []
        for name, y in same.items():
            base = "two.k" if name in ("disconnect mefem", "disconnect czm") else "m.k"
            rc, log, _ = run(STRESS["squeeze"] + y, base)
            rc0, l0, _ = run(STRESS["squeeze"], base, "s1")
            rc2, l2, _ = run(y, "s1.k", "s2")
            a, c = [ids_of(os.path.join(d, f)) if r == 0 else ((), (), []) for f, r in (("out.k", rc), ("s2.k", rc2))]
            if rc or rc0 or rc2 or len(a[2]) < 24 or missing(out)[1] or a[:2] != c[:2] or sorted(a[2]) != sorted(c[2]):
                bad.append((name, rc, rc0, rc2, len(a[2]), len(c[2]), (log + l2)[-300:] if rc or rc2 else ""))
        check("지우지 않는 짝(%d 가지) — rc 0 · 응력이 가리키는 요소와 덱의 요소가 두 걸음과 같다" % len(same), not bad, bad[:3])
    finally:
        shutil.rmtree(d, ignore_errors=True)
    if FAILS:
        print("\nFAIL %d / %d" % (len(FAILS), N[0]))
        for f in FAILS:
            print("  -", f)
        return 1
    print("\nALL PASS — %d 항" % N[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
