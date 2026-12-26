#!/usr/bin/env python3
# bend 가 셸 · 두께 셸 번호에 솔리드 초기 응력을 쓰지 않고 멈추거나 거르는지 잰다
"""**bend 는 솔리드에만 초기 응력을 쓴다** (2026-12-23 · squeeze 의 D16 과 같은 규칙).

왜 이 시험이 있나 — bend 는 *INITIAL_STRESS_SOLID 만 짓는데, 셸 · 두께 셸 파트를 받으면 그 셸 번호로 솔리드 카드를 썼다(rc 0). 솔리드가 없는
대상이면 rc 1 · 출력 없음, 섞였으면 솔리드에만 쓰고 [WARN] 한 줄, 솔리드뿐이면 예전과 같아야 한다. 단독과 assemble 이 같은 말을 한다.

usage: test_bend_solids_only.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]
I8 = lambda *v: "".join("%8d" % x for x in v)
I10 = lambda *v: "".join("%10s" % x for x in v)


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:700]))


def deck(kinds):
    """파트마다 2 × 2 판 — kinds {PID: solid | shell | tshell}. 셸은 z = 0.5 의 면, 파트는 x 로 10 씩 떨어진다"""
    nodes, elems, parts = [], [], []
    nid, eid = 1, 1
    for pid, kind in sorted(kinds.items()):
        at = {}
        for k in ((0,) if kind == "shell" else (0, 1)):
            for j in range(3):
                for i in range(3):
                    z = 0.5 if kind == "shell" else k
                    at[i, j, k] = nid
                    nodes.append("%8d%16.4f%16.4f%16.4f" % (nid, i + 10 * (pid - 1), j, z))
                    nid += 1
        kw = {"solid": "*ELEMENT_SOLID", "shell": "*ELEMENT_SHELL", "tshell": "*ELEMENT_TSHELL"}[kind]
        elems.append(kw)
        for j in range(2):
            for i in range(2):
                q = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
                elems.append(I8(eid, pid, *[at[a, b, k] for k in ((0,) if kind == "shell" else (0, 1)) for a, b in q]))
                eid += 1
        parts += ["*PART", "P%d" % pid, I10(pid, pid, 1)]
        parts += {"solid": ["*SECTION_SOLID", I10(pid, 1)], "shell": ["*SECTION_SHELL", I10(pid, 2), "%10.1f" % 0.2],
                  "tshell": ["*SECTION_TSHELL", I10(pid, 1), "%10.1f" % 0]}[kind]
    return "\n".join(["*KEYWORD", "*NODE"] + nodes + elems + parts + ["*MAT_ELASTIC", I10(1, "7.8e-9", 1000.0, 0.3), "*END"]) + "\n"


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="bso_")

    def run(way, kinds, target, mode="stress", before=(), material=True):
        for f in os.listdir(d):
            os.remove(os.path.join(d, f))
        open(os.path.join(d, "m.k"), "w").write(deck(kinds))
        op = ["%s", "plane: xy", "mode: " + mode, "source: formula", 'expression: "0.02*x1*x1"'] + (["target_pid: " + target] if target else [])
        mat = "material:\n  E: 1000\n  nu: 0.3\n" if material else ""
        if way == "assemble":
            y = "base_model: m.k\noutput: o\ndynain_embed: true\n" + mat + "operations:\n" + "".join("  - %s\n" % x if x.startswith("type") else "    %s\n" % x for x in before)
            y += "  - type: bend\n" + "".join("    %s\n" % x for x in op[1:])
        else:
            y = "model: m.k\noutput: o\ndynain_embed: true\n" + mat + "".join("%s\n" % x for x in op[1:])
        open(os.path.join(d, "c.yaml"), "w").write(y)
        p = subprocess.run([b, way, "c.yaml"], capture_output=True, text=True, timeout=120, cwd=d, encoding="utf-8", errors="replace")
        out = p.stdout + p.stderr
        made = sorted(f for f in os.listdir(d) if f not in ("m.k", "c.yaml"))
        L = open(os.path.join(d, "o.k")).read().splitlines() if "o.k" in made else []
        return p.returncode, out, made, L

    def stressed(L):
        """초기 응력 카드의 요소 번호 — (키워드, EID)"""
        out, kw, at = [], "", 0
        for l in L:
            if l.startswith("*"):
                kw, at = l.strip(), 0
                continue
            if l.startswith("$") or not kw.startswith("*INITIAL_STRESS"):
                continue
            if at % 2 == 0:
                out.append((kw, int(l[:10])))
            at += 1
        return out

    def nodes(L):
        out, on = {}, False
        for l in L:
            if l.startswith("*"):
                on = l.strip() == "*NODE"
            elif on and l[:1] != "$":
                out[int(l[:8])] = tuple(float(l[8 + 16 * k:24 + 16 * k]) for k in range(3))
        return out

    warns = lambda out: [l for l in out.splitlines() if "[WARN]" in l and "bend" in l and "한 층이라" not in l]   # 이 덱의 솔리드는 두께 방향 한 층이다 — 그 말은 test_stress_solids_only L 이 본다
    try:
        for way in ("bend", "assemble"):
            for name, kinds, target, counts in (("셸 파트를 짚었다", {1: "solid", 2: "shell"}, "2", ("셸 4", "두께 셸 0")), ("두께 셸 파트를 짚었다", {1: "solid", 2: "tshell"}, "2", ("셸 0", "두께 셸 4")),
                                                ("모든 파트인데 셸뿐인 덱", {1: "shell"}, "", ("셸 4", "두께 셸 0")), ("셸 · 두께 셸만 고른 목록", {1: "solid", 2: "shell", 3: "tshell"}, "[2, 3]", ("셸 4", "두께 셸 4"))):
                for mode in ("stress", "deform"):
                    rc, out, made, L = run(way, kinds, target, mode)
                    err = " ".join(l for l in out.splitlines() if "[ERROR]" in l)
                    check("%s(%s) — %s: rc 1 · 출력 없음 · 까닭과 수" % (way, mode, name), rc == 1 and not made and "bend 는 솔리드만" in err and "warpage" in err and all(c in err for c in counts), (rc, made, out[-500:]))
            for name, kinds, target, solid, moved in (("모든 파트", {1: "solid", 2: "shell", 3: "tshell"}, "", [1, 2, 3, 4], 45), ("목록 [1, 2]", {1: "solid", 2: "shell", 3: "tshell"}, "[1, 2]", [1, 2, 3, 4], 27),
                                                      ("목록 [1, 3]", {1: "solid", 2: "shell", 3: "tshell"}, "[1, 3]", [1, 2, 3, 4], 36)):
                rc, out, made, L = run(way, kinds, target)
                w = warns(out)
                check("%s — %s: 솔리드에만 초기 응력 · [WARN] 한 줄" % (way, name), rc == 0 and stressed(L) == [("*INITIAL_STRESS_SOLID", e) for e in solid] and len(w) == 1 and "솔리드 4 개에만" in w[0],
                      (rc, stressed(L), w, out[-400:]))
                rc, out, made, L = run(way, kinds, target, "deform")
                was, now = nodes(deck(kinds).splitlines()), nodes(L)
                n = sum(1 for k in now if now[k] != was[k])
                check("%s — %s(deform): 셸의 절점도 그대로 옮긴다" % (way, name), rc == 0 and [e for _, e in stressed(L)] == solid and n >= moved * 2 // 3 and len(warns(out)) == 1, (rc, n, moved, stressed(L), warns(out)))
            rc, out, made, L = run(way, {1: "solid", 2: "solid"}, "")
            check("%s — 솔리드뿐이면 말하지 않고 모두 쓴다" % way, rc == 0 and [e for _, e in stressed(L)] == list(range(1, 9)) and not warns(out), (rc, stressed(L), warns(out)))
        # 앞 단계가 더한 두께 셸 — offset 이 PID 9 를 지었다
        off = ["type: offset", "source_pid: 1", "new_pid: 9", "offset_direction: +z", "thickness: 0.5", "element_type: tshell", "material_card: |", "  *MAT_ELASTIC", "  @MID@     7.8e-9    1000.0       0.3"]
        rc, out, made, L = run("assemble", {1: "solid", 2: "shell"}, "", before=off)
        has = [l for l in L if l.startswith("*ELEMENT_TSHELL")]
        check("assemble — 앞 단계가 더한 두께 셸에도 쓰지 않는다", rc == 0 and has and [e for _, e in stressed(L)] == [1, 2, 3, 4] and any("두께 셸 4 개" in x for x in warns(out)), (rc, bool(has), stressed(L), warns(out), out[-600:]))
        # 응력을 셈하지 않는 셸의 재질은 묻지 않는다 — 더한 두께 셸의 재질에서 E 를 읽을 수 없다
        rc, out, made, L = run("assemble", {1: "solid", 2: "shell"}, "", before=[x.replace("*MAT_ELASTIC", "*MAT_NULL") if "MAT_" in x else "  @MID@     7.8e-9" if "@MID@" in x else x for x in off], material=False)
        check("assemble — 뛰는 두께 셸의 재질을 못 읽어도 솔리드의 응력은 쓴다", rc == 0 and [e for _, e in stressed(L)] == [1, 2, 3, 4], (rc, stressed(L), out[-500:]))
        # 앞 단계가 더한 솔리드 — 원래 덱에는 없는 파트다
        off = [x for x in off if not x.startswith("element_type")]
        rc, out, made, L = run("assemble", {1: "solid", 2: "shell"}, "9", before=off)
        check("assemble — 앞 단계가 더한 솔리드 파트를 짚으면 그 요소에 쓴다", rc == 0 and len(stressed(L)) == 4 and not {e for _, e in stressed(L)} & set(range(1, 9)) and not warns(out), (rc, stressed(L), out[-400:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)

    print()
    if FAILS:
        print("FAIL %d (OK %d)" % (len(FAILS), N[0] - len(FAILS)))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % N[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
