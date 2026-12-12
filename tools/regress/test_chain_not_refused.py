#!/usr/bin/env python3
# 두 걸음과 같은 산출을 내는 잇기(더한 요소 → czm · mefem · 차수를 바꾼 요소 → extract_surface)는 막지 않는지 보는 회귀 시험(사용자 결정 F3-1 (나))
"""막지 않는 잇기(2026-12-09 · 사용자 결정 F3-1 (나)).

왜 이 시험이 있나.

  F2-2 는 같은 assemble 의 앞 op 이 더하거나 차수를 바꾼 요소를 뒤 op 이 읽지 못하면 rc 1 로 멈춘다. 결정 F3-1 (나) — disconnect czm · mefem 은 앞
  op 이 차수를 바꾼 요소에서만, extract_surface 는 앞 op 이 더한 요소에서만 rc 1 이고, 지금 두 걸음과 같은 산출을 내는 잇기(더한 요소 → czm ·
  mefem · 차수를 바꾼 요소 → extract_surface)는 막지 않는다. 저장소 예제 `examples/disconnect/restack_czm.yaml`(restack 이 새 층을 더한 뒤 czm)이
  그 꼴이다 — 막으면 그 예제가 rc 1 이 된다.

무엇을 보나.
  C-1 restack_czm.yaml — rc 0 · 산출이 저장소 예제 산출(restack_czm_result.k)과 바이트 같다
  C-2 restack_czm 두 걸음(restack 만 → 그 산출에 czm) — rc 0 · 한 번에와 바이트 같다
  C-3 split(PID 1) → czm(모든 파트) — rc 0 · *NODE · *ELEMENT_SOLID · *PART · *SECTION_SOLID 가 두 걸음과 같다
  C-4 split(PID 1) → mefem — 같다
  C-5 hex20(PID 1) → extract_surface(PID 1) — rc 0 · 두 걸음과 같다(2차 솔리드 면도 4 절점 셸)
  C-6 tet10(PID 4) → extract_surface(PID 4) — 같다
  C-7 경계 — hex20 → czm · split → extract_surface 는 F2-2 rc 1 그대로(차수를 바꾼 요소 → czm · 더한 요소 → extract_surface)
  시작 판(3c451cd4)에서 — C-1 · C-2 초록(지금 동작을 못박는다) · C-3 ~ C-7 은 F2-2 · M2 앞이라 일부 빨강.

usage: test_chain_not_refused.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
HERE = os.path.dirname(os.path.abspath(__file__))
EXAMPLE = os.path.join(HERE, "..", "..", "examples", "disconnect")


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-600:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def nd(i, x, y, z):
    return "%8d%16.6f%16.6f%16.6f" % (i, x, y, z)


def deck():
    """PID 1 육면체 · PID 2 육면체(x = 1 면을 나눠 쓴다) · PID 4 사면체(떨어져 있다)."""
    L = ["*KEYWORD", "*NODE"]
    n = 0
    ids = {}
    for k in range(2):
        for j in range(2):
            for i in range(3):
                n += 1
                ids[(i, j, k)] = n
                L.append(nd(n, i, j, k))
    L += [nd(21, 5, 0, 0), nd(22, 6, 0, 0), nd(23, 5, 1, 0), nd(24, 5, 0, 1)]

    def hexn(i):
        return [ids[(i, 0, 0)], ids[(i + 1, 0, 0)], ids[(i + 1, 1, 0)], ids[(i, 1, 0)], ids[(i, 0, 1)], ids[(i + 1, 0, 1)], ids[(i + 1, 1, 1)], ids[(i, 1, 1)]]
    L += ["*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % x for x in hexn(0)), "%8d%8d" % (2, 2) + "".join("%8d" % x for x in hexn(1)),
          "%8d%8d" % (4, 4) + "".join("%8d" % x for x in (21, 22, 23, 24, 24, 24, 24, 24))]
    for t, pid in (("a", 1), ("b", 2), ("t", 4)):
        L += ["*PART", t, "%10d%10d%10d" % (pid, pid, 1)]
    L += ["*SECTION_SOLID", "%10d%10d" % (1, 1), "*SECTION_SOLID", "%10d%10d" % (2, 1), "*SECTION_SOLID", "%10d%10d" % (4, 10),
          "*MAT_ELASTIC", "         1 7.850e-09  210000.0      0.30", "*END", ""]
    return "\n".join(L)


def blocks(text, keys):
    out, cur = {}, None
    for l in text.split("\n"):
        if l.startswith("*"):
            k = l.split()[0].upper()
            cur = k if any(k.startswith(p) for p in keys) else None
            if cur:
                out.setdefault(cur, [])
            continue
        if cur and l.strip() and not l.startswith("$"):
            out[cur].append(l.rstrip())
    return out


KEYS = ("*NODE", "*ELEMENT_SOLID", "*ELEMENT_SHELL", "*PART", "*SECTION_", "*CONTACT", "*SET_", "*CONSTRAINED")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="chain_ok_")
    try:
        # C-1 · C-2 — 저장소 예제
        ex = os.path.join(d, "ex")
        shutil.copytree(EXAMPLE, ex)
        want = open(os.path.join(EXAMPLE, "restack_czm_result.k"), "rb").read()
        os.remove(os.path.join(ex, "restack_czm_result.k"))
        rc, out = run(binary, ex, "assemble", "restack_czm.yaml")
        got = open(os.path.join(ex, "restack_czm_result.k"), "rb").read() if rc == 0 else b""
        check("C-1 restack_czm.yaml — rc 0 · 저장소 예제 산출과 바이트 같다", rc == 0 and got == want, (rc, out[-500:], len(got), len(want)))
        y = open(os.path.join(ex, "restack_czm.yaml")).read()
        with open(os.path.join(ex, "s1.yaml"), "w", newline="\n") as f:
            f.write(y.split("  - type: disconnect")[0].replace("output: restack_czm_result", "output: s1"))
        with open(os.path.join(ex, "s2.yaml"), "w", newline="\n") as f:
            f.write("base_model: s1.k\noutput: s2\n\noperations:\n  - type: disconnect\n    mode: czm\n    target_pid: 0\n")
        r1, o1 = run(binary, ex, "assemble", "s1.yaml")
        r2, o2 = run(binary, ex, "assemble", "s2.yaml") if r1 == 0 else (None, "")
        two = open(os.path.join(ex, "s2.k"), "rb").read() if r2 == 0 else b""
        check("C-2 restack_czm 두 걸음 — rc 0 · 한 번에와 바이트 같다", r1 == 0 and r2 == 0 and two == got and got, (r1, r2, o2[-300:]))

        src = deck()
        with open(os.path.join(d, "m.k"), "w", newline="\n") as f:
            f.write(src)

        def chain(name, a, b):
            with open(os.path.join(d, name + "_x.yaml"), "w", newline="\n") as f:
                f.write("base_model: m.k\noutput: %s_x\noperations:\n%s%s" % (name, a, b))
            with open(os.path.join(d, name + "_a.yaml"), "w", newline="\n") as f:
                f.write("base_model: m.k\noutput: %s_a\noperations:\n%s" % (name, a))
            with open(os.path.join(d, name + "_y.yaml"), "w", newline="\n") as f:
                f.write("base_model: %s_a.k\noutput: %s_y\noperations:\n%s" % (name, name, b))
            rx, ox = run(binary, d, "assemble", name + "_x.yaml")
            ra, oa = run(binary, d, "assemble", name + "_a.yaml")
            ry, oy = run(binary, d, "assemble", name + "_y.yaml") if ra == 0 else (None, "")
            tx = open(os.path.join(d, name + "_x.k")).read() if rx == 0 else ""
            ty = open(os.path.join(d, name + "_y.k")).read() if ry == 0 else ""
            return rx, ox, tx, ry, oy, ty

        SPLIT = "  - type: split\n    target_pid: 1\n    divisions: 2\n"
        CZM = "  - type: disconnect\n    mode: czm\n    target_pid: 0\n    failure_strain: 0.085\n"
        MEFEM = "  - type: disconnect\n    mode: mefem\n    target_pid: 0\n    failure_strain: 0.085\n"
        for tag, name, a, b in (("C-3", "split1 → czm", SPLIT, CZM), ("C-4", "split1 → mefem", SPLIT, MEFEM),
                                ("C-5", "hex20(PID 1) → extract_surface", "  - type: hex20\n    target_pid: 1\n",
                                 "  - type: extract_surface\n    target_pid: 1\n    output_pid: 50\n    thickness: 1.0\n"),
                                ("C-6", "tet10(PID 4) → extract_surface", "  - type: tet10\n    target_pid: 4\n",
                                 "  - type: extract_surface\n    target_pid: 4\n    output_pid: 50\n    thickness: 1.0\n")):
            rx, ox, tx, ry, oy, ty = chain(tag.replace("-", ""), a, b)
            bx, by = blocks(tx, KEYS), blocks(ty, KEYS)
            check("%s %s — 한 번에 rc 0 · 두 걸음과 같다" % (tag, name), rx == 0 and ry == 0 and bx == by and bx.get("*ELEMENT_SOLID"),
                  (rx, ox[-400:], ry, [k for k in set(bx) | set(by) if bx.get(k) != by.get(k)]))
        rx, ox, _, _, _, _ = chain("C7a", "  - type: hex20\n    target_pid: 1\n", CZM)
        ry, oy, _, _, _, _ = chain("C7b", SPLIT, "  - type: extract_surface\n    target_pid: 1\n    output_pid: 50\n    thickness: 1.0\n")
        check("C-7 경계 — hex20 → czm · split → extract_surface 는 F2-2 rc 1",
              rx == 1 and "disconnect czm: 같은 실행의 앞 op(hex20)이 차수를 바꾼 요소" in ox and
              ry == 1 and "extract_surface: 같은 실행의 앞 op(split)이 더한 요소" in oy, (rx, ox[-300:], ry, oy[-300:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f[:600])
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
