#!/usr/bin/env python3
# convert hex20 이 맨 두께 셸(*ELEMENT_TSHELL)을 20 절점으로 올리지 않고 건너뛰며 경고하는지 보는 회귀 시험(δ7a N9 · a10eafcb · 445d47f4 의 선례)
"""hex20 과 맨 두께 셸(δ7a N9 · 2026-12-05).

왜 이 시험이 있나.

  리더는 `*ELEMENT_TSHELL` 카드를 육면체(N1-N8)로 담는다. convert hex20 은 그 요소를 「converted」 로 세고 중간절점 열둘을 지었는데, 쓰기는 두께 셸
  카드를 바꾸지 않아 새 절점이 모두 고아였다(rc 0). 선례(disconnect full · refine/split 의 두께 셸)대로 두께 셸은 건너뛰고 경고 한 줄 · 세지 않는다 ·
  절점을 더하지 않는다.

무엇을 보나(덱 — PID 1 맨 두께 셸 둘 · PID 2 육면체 하나).
  H-1 ★hex20 모든 파트 — 「HEX20: converted 1」 · [WARN] 두께 셸 2 개(PID 1) 건너뜀 · 새 절점 12(육면체 몫) · 두께 셸 카드 그대로 · 고아 0 · strict rc 0
  H-2 ★hex20 PID 1 만 — 「no HEX8 elements found」 · [WARN] · 덱의 요소 · 절점 그대로
  시작 판(3c451cd4)에서 빨강 — H-1 · H-2.

usage: test_hex20_tshell_skip.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-500:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def deck():
    pts = [(x, y, z) for z in (0.0, 1.0) for y in (0.0, 1.0) for x in (0.0, 1.0, 2.0)]
    pts += [(x + 5.0, y, z) for z in (0.0, 1.0) for y in (0.0, 1.0) for x in (0.0, 1.0)]
    L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (k + 1, *p) for k, p in enumerate(pts)]
    L += ["*ELEMENT_TSHELL", "%8d%8d" % (1, 1) + "".join("%8d" % v for v in (1, 2, 5, 4, 7, 8, 11, 10)),
          "%8d%8d" % (2, 1) + "".join("%8d" % v for v in (2, 3, 6, 5, 8, 9, 12, 11)),
          "*ELEMENT_SOLID", "%8d%8d" % (3, 2) + "".join("%8d" % v for v in (13, 14, 16, 15, 17, 18, 20, 19)),
          "*PART", "ts", "%10d%10d%10d" % (1, 1, 1), "*PART", "hx", "%10d%10d%10d" % (2, 2, 1),
          "*SECTION_TSHELL", "%10d%10d" % (1, 1), "*SECTION_SOLID", "%10d%10d" % (2, 1),
          "*MAT_ELASTIC", "%10d%10.2e%10.1f%10.2f" % (1, 7.8e-9, 210000.0, 0.3), "*END", ""]
    return "\n".join(L)


def block(text, kw):
    out, on = [], False
    for l in text.split("\n"):
        if l.startswith("*"):
            on = l.split()[0].upper() == kw
            continue
        if on and l.strip() and not l.startswith("$"):
            out.append(l.rstrip())
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="hex20_tshell_")
    try:
        src = deck()
        with open(os.path.join(d, "m.k"), "w", newline="\n") as f:
            f.write(src)
        for name, ops in (("all", "  - type: hex20\n"), ("ts", "  - type: hex20\n    target_pid: 1\n")):
            with open(os.path.join(d, name + ".yaml"), "w", newline="\n") as f:
                f.write("base_model: m.k\noutput: %s_o\noperations:\n%s" % (name, ops))
        rc, out = run(binary, d, "assemble", "all.yaml")
        t = open(os.path.join(d, "all_o.k")).read() if rc == 0 else ""
        warn = "[WARN] hex20: 두께 셸(*ELEMENT_TSHELL) 2 개(PID 1 · 첫 EID 1)는 건너뛰었다" in out
        check("H-1 ★모든 파트 — converted 1 · [WARN] 두께 셸 2 개 건너뜀", rc == 0 and "HEX20: converted 1 elements" in out and warn, out[-500:])
        check("H-1 ★새 절점 12(육면체 몫) · 두께 셸 카드 그대로", rc == 0 and len(block(t, "*NODE")) == 20 + 12 and block(t, "*ELEMENT_TSHELL") == block(src, "*ELEMENT_TSHELL"),
              (len(block(t, "*NODE")), block(t, "*ELEMENT_TSHELL")))
        rc2, o2 = run(binary, d, "info", "all_o.k", "--strict")
        check("H-1 되읽기 strict rc 0 · 고아 없음", rc2 == 0 and "Orphan nodes" not in o2, o2[-300:])
        rc, out = run(binary, d, "assemble", "ts.yaml")
        t = open(os.path.join(d, "ts_o.k")).read() if rc == 0 else ""
        check("H-2 ★PID 1 만 — no HEX8 · [WARN] · 요소 · 절점 그대로", rc == 0 and "HEX20: no HEX8 elements found" in out and "두께 셸(*ELEMENT_TSHELL) 2 개" in out and
              len(block(t, "*NODE")) == 20 and block(t, "*ELEMENT_TSHELL") == block(src, "*ELEMENT_TSHELL"), (rc, out[-400:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f[:500])
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
