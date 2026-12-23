#!/usr/bin/env python3
# ale 가 솔리드 섹션이 없는 파트에서 멈추고 · 덱에 있던 커플링 카드를 지우면 말하는지 잰다
"""**ale 의 섹션과 커플링** (2026-12-23).

왜 이 시험이 있나.

  A ale 는 파트의 *SECTION_SOLID 의 ELFORM 을 11 로 바꾼다. 그 섹션이 없으면(카드 없음 · 셸 · 두께 셸 · 인클루드 안) `[WARNING]` 한 줄 뒤 rc 0 으로
    유체 재질과 ALE 그룹만 받고 정식은 그대로인 파트를 냈다 — rc 1 로 멈춘다
  B fsi_pids 를 주면 덱에 있던 *CONSTRAINED_LAGRANGE_IN_SOLID 를 모두 갈아 넣는데 그 사실을 말하지 않았다 — 동작은 그대로 두고 경고한다

usage: test_ale_section_required.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]
I10 = lambda *v: "".join("%10s" % x for x in v)
I8 = lambda *v: "".join("%8d" % x for x in v)
SOLID = lambda s: ["*SECTION_SOLID", I10(s, 1)]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:600]))


def deck(sec1, extra=()):
    """위아래로 쌓인 상자 둘(PID 1 · 2)"""
    o = ["*KEYWORD", "*NODE"] + ["%8d%16.1f%16.1f%16.1f" % (1 + i + 4 * k, (0, 1, 1, 0)[i], (0, 0, 1, 1)[i], k) for k in range(3) for i in range(4)]
    o += ["*ELEMENT_SOLID", I8(1, 1, *range(1, 9)), I8(2, 2, *range(5, 13)), "*PART", "F", I10(1, 1, 1), "*PART", "S", I10(2, 2, 1)]
    return "\n".join(o + sec1 + SOLID(2) + ["*MAT_ELASTIC", I10(1, "1e-9", 1000.0, 0.3)] + list(extra) + ["*END"]) + "\n"


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="asr_")
    o = os.path.join(d, "o.k")

    def run(text, more="", inc=""):
        if os.path.exists(o):
            os.remove(o)
        for n, t in (("m.k", text), ("i.k", inc), ("c.yaml", "model: m.k\noutput: o.k\nale_parts:\n  - pid: 1\n    material: water\nelform: 11\n" + more)):
            open(os.path.join(d, n), "w").write(t)
        p = subprocess.run([b, "ale", "c.yaml"], capture_output=True, text=True, timeout=120, cwd=d, encoding="utf-8", errors="replace")
        return p.returncode, p.stdout + p.stderr, open(o).read().splitlines() if os.path.exists(o) else None

    def clis(L):
        """남은 커플링의 (구조, 유체) 번호"""
        out = []
        for i, l in enumerate(L or []):
            if l.startswith("*CONSTRAINED_LAGRANGE_IN_SOLID"):
                c = [x for x in L[i + 1:i + 6] if x[:1] != "$"][1 if "_TITLE" in l else 0]
                out.append((int(c[:10]), int(c[10:20])))
        return out

    try:
        inc = "\n".join(["*KEYWORD"] + SOLID(1) + ["*END"]) + "\n"
        for name, sec, extra, say in (("카드가 없다", [], [], "SECID 1 — 주 덱에 없다"), ("셸 섹션", ["*SECTION_SHELL", I10(1, 2), "%10.1f" % 1], [], "SECID 1 — 주 덱에 없다"),
                                      ("두께 셸 섹션", ["*SECTION_TSHELL", I10(1, 1), "%10.1f" % 1], [], "SECID 1 — 주 덱에 없다"), ("인클루드 안의 섹션", [], ["*INCLUDE", "i.k"], "i.k")):
            rc, out, L = run(deck(sec, extra), inc=inc)
            err = [l for l in out.splitlines() if "[ERROR]" in l]
            check("A %s — rc 1 · 산출 없음 · PID 와 까닭을 말한다" % name, rc == 1 and L is None and err and "PID 1" in err[0] and say in err[0], (rc, out[-400:]))
        rc, out, L = run(deck([], ["*INCLUDE", "i.k"]), more="flatten_includes: true\n", inc=inc)
        k = L.index("*SECTION_SOLID") if L and "*SECTION_SOLID" in L else -1
        rows = [l for i, l in enumerate(L or []) if i and L[i - 1] == "*SECTION_SOLID"]
        check("A 인클루드를 펼치면 그 섹션의 ELFORM 이 11 이 된다", rc == 0 and k >= 0 and I10(1, 11) in [r[:20] for r in rows], (rc, rows, out[-400:]))

        old = ["*CONSTRAINED_LAGRANGE_IN_SOLID", I10(7, 8, 1, 1, 3, 4, 2), "", ""]
        titled = ["*CONSTRAINED_LAGRANGE_IN_SOLID_TITLE", I10(5, "coupling"), I10(6, 9, 1, 1, 3, 4, 2), "", ""]
        rc, out, L = run(deck(SOLID(1), old))
        check("B fsi_pids 가 없으면 덱의 커플링을 두고 말하지 않는다", rc == 0 and clis(L) == [(7, 8)] and "지웠다" not in out, (rc, clis(L), out[-400:]))
        rc, out, L = run(deck(SOLID(1), old + titled), more="fsi_pids: [2]\n")
        warn = [l for l in out.splitlines() if "[WARN]" in l and "LAGRANGE" in l]
        check("B fsi_pids 를 주면 새 커플링만 남고(예전과 같다) 지운 수와 번호를 경고한다", rc == 0 and clis(L) == [(2, 1)] and len(warn) == 1 and " 2 개" in warn[0]
              and "7 ↔ 8" in warn[0] and "6 ↔ 9" in warn[0], (rc, clis(L), warn, out[-400:]))
        rc, out, L = run(deck(SOLID(1)), more="fsi_pids: [2]\n")
        check("B 덱에 커플링이 없으면 경고하지 않는다", rc == 0 and clis(L) == [(2, 1)] and "지웠다" not in out, (rc, clis(L), out[-400:]))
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
