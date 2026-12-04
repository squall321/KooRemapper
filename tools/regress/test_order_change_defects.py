#!/usr/bin/env python3
# convert · elform 의 차수 바꿈 기존 결함(이미 2차인 맨 카드를 다시 바꿈 · 내림이 변환 옵션을 남김)을 보는 회귀 시험(2026-12-04)
"""차수 바꿈 기존 결함(사용자 결정 2026-12-04 「열셋 모두 고친다」 7 · 9).

왜 이 시험이 있나.

  O(7) convert hex20(과 elform 23 올림)은 육면체를 HEX8 꼴로만 골라, 이미 20 절점인 맨 카드(ELFORM 23 파트의 두 줄 카드 — 리더가 코너를
       HEX8 자리에 담는다)까지 코너로 중간절점 열둘을 새로 지어 고쳐 썼다. 옛 중간절점은 고아로 남았다(rc 0 · 절점 60 가운데 고아 12).

무엇을 보나.
  O-1 ★hex20 — ELFORM 23 맨 두 줄 카드 파트는 그대로(절점 수 · 카드 · 섹션 그대로 · 고아 0 · 「already second-order — unchanged」)
  O-2 ★elform 23 올림 — 같다
  O-3 ★섞인 덱(20 절점 파트 1 + HEX8 파트 2) — 파트 2 만 바뀌고 새 중간절점 12 · 파트 1 의 카드 · 중간절점 그대로 · info --strict rc 0

usage: test_order_change_defects.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
PTS = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
EDGES = ((0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7))


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


def read(path):
    return open(path, encoding="utf-8", errors="replace").read()


def node_line(nid, p):
    return "%8d%16.6f%16.6f%16.6f" % (nid, p[0], p[1], p[2])


def hex20_part(base, x0):
    """x0 의 1 칸 육면체 — 코너 base+1..8 · 중간절점 base+9..20(모서리 가운데 · LS-DYNA N9-N20 차례)."""
    pts = [(x0 + p[0], p[1], p[2]) for p in PTS]
    nodes = [node_line(base + k + 1, p) for k, p in enumerate(pts)]
    for k, (a, b) in enumerate(EDGES):
        m = tuple((pts[a][j] + pts[b][j]) / 2 for j in range(3))
        nodes.append(node_line(base + 9 + k, m))
    ids = [base + k + 1 for k in range(20)]
    card = ["%8d%8d" % (1, 1), "".join("%8d" % v for v in ids[:10]), "".join("%8d" % v for v in ids[10:])]
    return nodes, card


def deck_hex20_only():
    nodes, card = hex20_part(0, 0.0)
    return "\n".join(["*KEYWORD", "*NODE"] + nodes + [
        "*PART", "quad hex", "         1         1         1",
        "*SECTION_SOLID", "         1        23",
        "*MAT_ELASTIC", "         1    7.8e-9  210000.0       0.3",
        "*ELEMENT_SOLID"] + card + ["*END", ""])


def deck_mixed():
    nodes, card = hex20_part(0, 0.0)
    nodes += [node_line(100 + k + 1, (3.0 + p[0], p[1], p[2])) for k, p in enumerate(PTS)]
    return "\n".join(["*KEYWORD", "*NODE"] + nodes + [
        "*PART", "quad hex", "         1         1         1",
        "*PART", "lin hex", "         2         2         1",
        "*SECTION_SOLID", "         1        23",
        "*SECTION_SOLID", "         2         1",
        "*MAT_ELASTIC", "         1    7.8e-9  210000.0       0.3",
        "*ELEMENT_SOLID"] + card + [
        "*ELEMENT_SOLID", "%8d%8d" % (2, 2) + "".join("%8d" % (101 + k) for k in range(8)),
        "*END", ""])


def nodes_of(text):
    out, on = {}, False
    for l in text.split("\n"):
        if l.startswith("*"):
            on = l.split()[0].upper() == "*NODE"
            continue
        if on and l.strip() and not l.startswith("$"):
            out[int(l[:8])] = tuple(float(l[8 + 16 * k:24 + 16 * k]) for k in range(3))
    return out


def strict(binary, d, f):
    rc, out = run(binary, d, "info", f, "--strict")
    orph = re.search(r"Orphan nodes:\s+(\d+)", out)
    return rc, (int(orph.group(1)) if orph else 0), out


def body(text):
    return [l for l in text.split("\n") if not l.startswith("$")]


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="order_change_")
    try:
        write(os.path.join(d, "q.k"), deck_hex20_only())
        write(os.path.join(d, "x.k"), deck_mixed())

        print("[O-1] hex20 — 이미 20 절점인 맨 카드")
        write(os.path.join(d, "o1.yaml"), "base_model: q.k\noutput: o1\noperations:\n  - type: hex20\n")
        rc, out = run(binary, d, "assemble", "o1.yaml")
        t = read(os.path.join(d, "o1.k")) if rc == 0 else ""
        check("O-1 rc 0", rc == 0, out[-300:])
        check("O-1 ★절점 20 그대로(새 중간절점 없음)", len(nodes_of(t)) == 20, len(nodes_of(t)))
        check("O-1 ★카드 · 섹션 그대로(덱 본문이 입력과 같다)", body(t) == body(read(os.path.join(d, "q.k"))),
              [l for l in body(t) if l not in body(read(os.path.join(d, "q.k")))][:5])
        check("O-1 「already second-order — unchanged」", "already second-order" in out, out[-300:])
        rc2, orph, o2 = strict(binary, d, "o1.k")
        check("O-1 되읽기 info --strict rc 0 · 고아 0", rc2 == 0 and orph == 0, (rc2, orph, o2[-300:]))

        print("[O-2] elform 23 올림 — 같다")
        write(os.path.join(d, "o2.yaml"), "base_model: q.k\noutput: o2\noperations:\n  - type: elform\n    target_elform: 23\n")
        rc, out = run(binary, d, "assemble", "o2.yaml")
        t = read(os.path.join(d, "o2.k")) if rc == 0 else ""
        check("O-2 ★rc 0 · 절점 20 그대로 · 고아 0", rc == 0 and len(nodes_of(t)) == 20 and strict(binary, d, "o2.k")[1] == 0,
              (rc, len(nodes_of(t)), out[-300:]))

        print("[O-3] 섞인 덱 — HEX8 파트만 바뀐다")
        write(os.path.join(d, "o3.yaml"), "base_model: x.k\noutput: o3\noperations:\n  - type: hex20\n")
        rc, out = run(binary, d, "assemble", "o3.yaml")
        t = read(os.path.join(d, "o3.k")) if rc == 0 else ""
        nn = nodes_of(t)
        check("O-3 rc 0 · 「converted 1 elements, added 12 mid-edge nodes」", rc == 0 and "converted 1 elements, added 12 mid-edge nodes" in out,
              out[-300:])
        check("O-3 ★절점 28 + 12 = 40", len(nn) == 40, len(nn))
        check("O-3 ★파트 1 카드(중간절점 9-20) 그대로", all(("".join("%8d" % v for v in r)) in t for r in (range(1, 11), range(11, 21))),
              [l for l in t.split("\n") if l.startswith("       1")][:4])
        rc2, orph, o2 = strict(binary, d, "o3.k")
        check("O-3 ★되읽기 info --strict rc 0 · 고아 0", rc2 == 0 and orph == 0, (rc2, orph, o2[-300:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f[:400])
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
