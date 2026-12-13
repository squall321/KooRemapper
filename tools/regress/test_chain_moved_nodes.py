#!/usr/bin/env python3
# 한 assemble 에서 앞 op 이 옮긴 절점 자리를 뒤 op 이 읽는지 — 한 번에 · 두 걸음 견주기 회귀 시험(δ8a M7)
"""앞 op 이 옮긴 절점 자리를 뒤 op 이 읽는가(δ8a M7 · 2026-12-05).

왜 이 시험이 있나.

  주 덱 절점의 옮김은 modifiedNodePositions_ 에, 더한 절점의 옮김은 addedNodes_ 제자리에 적는다. 그런데 여러 op 이 자리를 주 덱 원 자리에서만
  읽었다 — squeeze 둘을 이으면 첫 squeeze 의 옮김이 사라졌고(절점 4 의 x 3.0 · 두 걸음 3.15 — rc 0), fillet(둥글리기) 뒤 split · refine ·
  hex20 · disconnect(셋) · restack 이 새 절점을 옛 자리에 지었다. 이제 자리는 늘 지금 자리(curNodePos — 더한 절점 · 옮긴 주 덱 절점 · 원 자리 차례)로 읽는다.

무엇을 보나 — 한 번에(x) · 두 걸음(y)의 요소를 (키워드 · PID · 코너 좌표 집합 · 덧카드)로 견주고, 절점 자리도 견준다.
  P-1 ★squeeze(eps_x) → squeeze(eps_y)         P-2 ★fillet → split          P-3 ★fillet → refine
  P-4 ★fillet → hex20(중간절점 자리)            P-5 ★fillet → disconnect full  P-6 ★fillet → disconnect czm
  P-7 ★fillet → disconnect mefem               P-8 ★squeeze → restack       P-9 ★squeeze → offset(솔리드 원천)
  P-10 ★fillet(`_ORTHO` 뒤집힌 육면체 — 사면체로 나뉜다) → disconnect full
  각 칸 — 두 길 모두 rc 0 · 요소 같음 · 절점 자리 같음(쓰인 절점 — 번호 없이 자리 모음).
  시작 판(3c451cd4)에서 빨강 — 시험 끝에 센다.

usage: test_chain_moved_nodes.py <KooRemapper 바이너리>
"""
import collections
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("chain_added", os.path.join(HERE, "test_chain_added_elements.py"))
CA = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(CA)
MAT = "        material_card: |\n          *MAT_ELASTIC\n               @MID@  7.85E-09    210000       0.3\n"


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-600:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


def deck():
    """PID 1 · 2 — 3 x 3 x 1 육면체 판 둘(z 0 ~ 1 · 1 ~ 2 — z = 1 면을 나눠 쓴다) · PID 3 — 사각 셸 판 3 x 3(z = 5)."""
    L, nid, n = ["*KEYWORD", "*NODE"], {}, 0
    for k in range(3):
        for j in range(4):
            for i in range(4):
                n += 1
                nid[(i, j, k)] = n
                L.append("%8d%16.6f%16.6f%16.6f" % (n, i, j, k))
    s = {}
    for j in range(4):
        for i in range(4):
            n += 1
            s[(i, j)] = n
            L.append("%8d%16.6f%16.6f%16.6f" % (n, i, j, 5.0))
    L.append("*ELEMENT_SOLID")
    e = 0
    for k in range(2):
        for j in range(3):
            for i in range(3):
                e += 1
                c = [nid[(i, j, k)], nid[(i + 1, j, k)], nid[(i + 1, j + 1, k)], nid[(i, j + 1, k)],
                     nid[(i, j, k + 1)], nid[(i + 1, j, k + 1)], nid[(i + 1, j + 1, k + 1)], nid[(i, j + 1, k + 1)]]
                L.append("%8d%8d" % (e, 1 + k) + "".join("%8d" % x for x in c))
    L.append("*ELEMENT_SHELL")
    for j in range(3):
        for i in range(3):
            e += 1
            L.append("%8d%8d%8d%8d%8d%8d" % (e, 3, s[(i, j)], s[(i + 1, j)], s[(i + 1, j + 1)], s[(i, j + 1)]))
    for pid in (1, 2):
        L += ["*PART", "p%d" % pid, "%10d%10d%10d" % (pid, pid, 1), "*SECTION_SOLID", "%10d%10d" % (pid, 1)]
    L += ["*PART", "p3", "%10d%10d%10d" % (3, 3, 1), "*SECTION_SHELL", "%10d%10d" % (3, 2), "%10.3f%10.3f%10.3f%10.3f" % (1, 1, 1, 1)]
    L += ["*MAT_ELASTIC", "%10d%10.2e%10.1f%10.2f" % (1, 7.8e-9, 210000.0, 0.3), "*END", ""]
    return "\n".join(L)


A = {"fillet": "  - type: fillet\n    target_pid: 1\n    radius: 0.4\n    smooth_iter: 2\n    fix_jacobian: true\n",
     "squeeze": "  - type: squeeze\n    target_pid: 1\n    eps_x: 0.1\n",
     "filletI": "  - type: fillet\n    target_pid: 1\n    radius: 0.001\n    smooth_iter: 0\n    fix_jacobian: true\n"}
B = {"squeeze": "  - type: squeeze\n    target_pid: 1\n    eps_y: 0.1\n",
     "split": "  - type: split\n    target_pid: 1\n    divisions: 2\n    direction: z\n",
     "refine": "  - type: refine\n    target_pid: 1\n    ratio: 2\n",
     "hex20": "  - type: hex20\n    target_pid: 1\n",
     "dfull": "  - type: disconnect\n    mode: full\n    target_pid: 1\n",
     "czm": "  - type: disconnect\n    mode: czm\n    target_pid: 0\n    failure_strain: 0.085\n",
     "mefem": "  - type: disconnect\n    mode: mefem\n    target_pid: 0\n    failure_strain: 0.085\n",
     "restack": "  - type: restack\n    target_pid: 1\n    direction: z\n    element_type: solid\n    pid_refs: warn\n    layers:\n      - thickness: 0.5\n" + MAT + "      - thickness: 0.5\n" + MAT,
     "offset": "  - type: offset\n    source_pid: 1\n    element_type: solid\n    offset_direction: +z\n    thickness: 0.2\n    num_layers: 1\n    connection_mode: none\n    material_card: |\n      *MAT_ELASTIC\n           @MID@  7.85E-09    210000       0.3\n"}
MAT_YAML = "material:\n  E: 210000.0\n  nu: 0.3\n"


def nodes_used(text):
    xyz, elems = CA.parse(text)
    used = {n for e in elems for n in e[3] if n > 0}
    return collections.Counter(xyz[n] for n in used if n in xyz)


def chain(binary, root, tag, deck_text, a, b):
    d = os.path.join(root, tag)
    os.makedirs(d)
    write(os.path.join(d, "m.k"), deck_text)
    write(os.path.join(d, "x.yaml"), "base_model: m.k\noutput: x\n" + MAT_YAML + "operations:\n" + A[a] + B[b])
    write(os.path.join(d, "a.yaml"), "base_model: m.k\noutput: a\n" + MAT_YAML + "operations:\n" + A[a])
    write(os.path.join(d, "y.yaml"), "base_model: a.k\noutput: y\n" + MAT_YAML + "operations:\n" + B[b])
    rx, ox = run(binary, d, "assemble", "x.yaml")
    ra, oa = run(binary, d, "assemble", "a.yaml")
    ry, oy = run(binary, d, "assemble", "y.yaml") if ra == 0 else (ra, oa)
    tx = open(os.path.join(d, "x.k"), encoding="utf-8").read() if rx == 0 else ""
    ty = open(os.path.join(d, "y.k"), encoding="utf-8").read() if ry == 0 else ""
    return rx, ox, ry, oy, tx, ty


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="chain_moved_")
    try:
        cases = [("P-1", "squeeze", "squeeze"), ("P-2", "fillet", "split"), ("P-3", "fillet", "refine"), ("P-4", "fillet", "hex20"),
                 ("P-5", "fillet", "dfull"), ("P-6", "fillet", "czm"), ("P-7", "fillet", "mefem"), ("P-8", "squeeze", "restack"),
                 ("P-9", "squeeze", "offset"), ("P-10", "filletI", "dfull")]
        for tag, a, b in cases:
            dk = CA.deck("inv_ortho") if tag == "P-10" else deck()
            rx, ox, ry, oy, tx, ty = chain(binary, root, tag, dk, a, b)
            label = "%s %s → %s" % (tag, a, b)
            check(label + " 한 번에 · 두 걸음 rc 0", rx == 0 and ry == 0, (ox[-300:], oy[-300:]))
            if rx == 0 and ry == 0:
                sx, sy = CA.signature(tx)[0], CA.signature(ty)[0]
                check(label + " ★요소 같음(키워드 · PID · 코너 자리 · 덧카드)", sx == sy and sum(sx.values()) > 0,
                      (sorted((sx - sy).items())[:2], sorted((sy - sx).items())[:2]))
                nx, ny = nodes_used(tx), nodes_used(ty)
                check(label + " ★쓰인 절점 자리 같음", nx == ny and sum(nx.values()) > 0, (sorted((nx - ny).items())[:3], sorted((ny - nx).items())[:3]))
            else:
                check(label + " ★요소 같음(키워드 · PID · 코너 자리 · 덧카드)", False, "rc")
                check(label + " ★쓰인 절점 자리 같음", False, "rc")
    finally:
        shutil.rmtree(root, ignore_errors=True)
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
