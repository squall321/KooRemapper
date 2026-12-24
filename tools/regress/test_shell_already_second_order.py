#!/usr/bin/env python3
# convert quad8 · tria6 이 이미 2차인 셸(N5-N8 이 있는 카드)을 다시 바꾸지 않는지 보는 회귀 시험(δ8a N5 · hex20 823f0a85 와 같은 규칙)
"""이미 2차인 셸(δ8a N5 · 2026-12-05).

왜 이 시험이 있나.

  convert quad8 · tria6 이 이미 8 · 6 절점인 셸을 다시 바꿨다 — 코너로 중간절점을 새로 지어 카드를 고쳐 쓰고 옛 중간절점은 고아로 남았다(rc 0).
  옛 6 절점 삼각형 꼴(N1 N2 N3 m12 m23 m31 0 0)은 quad8 이 사각형으로 읽어 쓰레기 8 절점 카드를 냈다. hex20 은 2026-12-04(823f0a85)에 같은 규칙
  (이미 2차면 그대로 · 세지 않는다)을 받았다 — 셸도 같게 한다.

무엇을 보나.
  A-1 ★quad8 둘 · 4 절점 사각 하나 덱에 quad8 — 4 절점만 바뀐다(새 절점 3 — 이웃과 나누는 모서리는 이웃의 중간절점 16 · 2026-12-24) · 「1 … already second-order — unchanged」 같은 글 · 2차 카드 원문 그대로
  A-2 ★Vol_I 꼴 6 절점 삼각형 덱에 tria6 — 「no TRIA3 … (1 already second-order — unchanged)」 · 덱 요소 카드 그대로 · 새 절점 0
  A-3 ★옛 꼴 6 절점 삼각형(N7 = N8 = 0) 덱에 quad8 — 바꾸지 않는다(새 절점 0 · 카드 원문 그대로)
  각 칸 되읽기 info --strict rc 0 · 고아 0.
  시작 판(3c451cd4)에서 빨강 — A-1 · A-2 · A-3.

usage: test_shell_already_second_order.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
MAT = ["*MAT_ELASTIC", "%10d%10.2e%10.1f%10.2f" % (1, 7.8e-9, 210000.0, 0.3)]


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-500:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


def deck(shells, nodes, elform):
    L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (i, *p) for i, p in sorted(nodes.items())]
    L += ["*ELEMENT_SHELL"] + shells
    L += ["*PART", "s", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SHELL", "%10d%10d" % (1, elform), "%10.3f%10.3f%10.3f%10.3f" % (1, 1, 1, 1)] + MAT + ["*END", ""]
    return "\n".join(L)


def shell_rows(text):
    out, on = [], False
    for l in text.split("\n"):
        if l.startswith("*"):
            on = l.split()[0].upper() == "*ELEMENT_SHELL"
            continue
        if on and l.strip() and not l.startswith("$"):
            out.append(l.rstrip())
    return out


def nnodes(text):
    on, n = False, 0
    for l in text.split("\n"):
        if l.startswith("*"):
            on = l.split()[0].upper() == "*NODE"
            continue
        if on and l.strip() and not l.startswith("$"):
            n += 1
    return n


def one(binary, root, name, text, typ):
    d = os.path.join(root, name)
    os.makedirs(d)
    write(os.path.join(d, "m.k"), text)
    write(os.path.join(d, "c.yaml"), "base_model: m.k\noutput: o\noperations:\n  - type: %s\n" % typ)
    rc, out = run(binary, d, "assemble", "c.yaml")
    t = open(os.path.join(d, "o.k")).read() if rc == 0 else ""
    s = run(binary, d, "info", "o.k", "--strict") if t else (1, "")
    return rc, out, t, s


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="shell_already_")
    try:
        nodes = {1: (0, 0, 0), 2: (1, 0, 0), 3: (2, 0, 0), 4: (0, 1, 0), 5: (1, 1, 0), 6: (2, 1, 0), 7: (3, 0, 0), 8: (3, 1, 0),
                 11: (0.5, 0, 0), 12: (1, 0.5, 0), 13: (0.5, 1, 0), 14: (0, 0.5, 0), 15: (1.5, 0, 0), 16: (2, 0.5, 0), 17: (1.5, 1, 0)}
        q8a = "%8d%8d" % (1, 1) + "".join("%8d" % v for v in (1, 2, 5, 4, 11, 12, 13, 14))
        q8b = "%8d%8d" % (2, 1) + "".join("%8d" % v for v in (2, 3, 6, 5, 15, 16, 17, 12))
        q4 = "%8d%8d" % (3, 1) + "".join("%8d" % v for v in (3, 7, 8, 6))
        rc, out, t, s = one(binary, root, "a1", deck([q8a, q8b, q4], nodes, 23), "quad8")
        rows = shell_rows(t)
        check("A-1 ★quad8 — 4 절점 사각만 바뀐다(새 절점 3 · 이웃의 16 을 다시 쓴다 · 2 already second-order — unchanged)", rc == 0 and "2 already second-order — unchanged" in out and
              nnodes(t) == len(nodes) + 3 and q8a in rows and q8b in rows and any(r.startswith(q4) and r.endswith("%8d" % 16) for r in rows), (rc, out[-300:], nnodes(t), rows))
        check("A-1 되읽기 info --strict rc 0 · 고아 없음", s[0] == 0 and "Orphan nodes" not in s[1], s[1][-300:])
        tn = {21: (5, 0, 0), 22: (6, 0, 0), 23: (5, 1, 0), 24: (5.5, 0, 0), 25: (5.5, 0.5, 0), 26: (5, 0.5, 0)}
        t6 = "%8d%8d" % (1, 1) + "".join("%8d" % v for v in (21, 22, 23, 23, 24, 25, 26, 26))
        rc, out, t, s = one(binary, root, "a2", deck([t6], tn, 24), "tria6")
        check("A-2 ★Vol_I 꼴 6 절점 삼각형에 tria6 — 그대로(1 already second-order — unchanged · 새 절점 0)", rc == 0 and
              "1 already second-order — unchanged" in out and shell_rows(t) == [t6] and nnodes(t) == len(tn), (rc, out[-300:], shell_rows(t)))
        check("A-2 되읽기 info --strict rc 0", s[0] == 0, s[1][-300:])
        t6o = "%8d%8d" % (1, 1) + "".join("%8d" % v for v in (21, 22, 23, 24, 25, 26, 0, 0))
        rc, out, t, s = one(binary, root, "a3", deck([t6o], tn, 24), "quad8")
        check("A-3 ★옛 꼴 6 절점 삼각형에 quad8 — 바꾸지 않는다(카드 원문 · 새 절점 0)", rc == 0 and shell_rows(t) == [t6o] and nnodes(t) == len(tn), (rc, out[-300:], shell_rows(t)))
    finally:
        shutil.rmtree(root, ignore_errors=True)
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
