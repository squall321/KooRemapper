#!/usr/bin/env python3
# 2차 셸(8 절점 사각 · 6 절점 삼각)의 중간절점 N5-N8 을 쓰인 절점으로 세는지 — 고아 셈 · 파트 절점 · restack 의 절점 지우기 · strict 회귀 시험(δ8a N8)
"""2차 셸의 중간절점(δ8a N8 · 2026-12-05).

왜 이 시험이 있나.

  리더는 셸 카드의 코너 N1-N4 만 메시에 담았다 — 8 절점 사각(ELFORM 23) · 6 절점 삼각(ELFORM 24)의 중간절점 N5-N8 은 「아무 요소도 안 쓰는
  절점」 이었다. 그래서 info · modelmeta 가 그 절점을 고아로 셌고(quad8 덱 「Orphan nodes」), 「다른 파트가 쓰지 않는 절점」 을 지우는
  op(restack · replace)이 셸의 중간절점과 겹친 솔리드 절점을 지워 셸 카드가 없는 절점을 가리키는 덱을 rc 0 으로 냈으며(info --strict 도 코너만
  보아 「Mesh is valid」), 지도 · squeeze 같은 파트 절점 모음에서도 빠졌다. 이제 리더가 N5-N8 을 담고(`Mesh::shellMidNodes`) 참조 셈
  (`forEachElementNode`)이 그것까지 센다. 기하(넓이 · 야코비안)는 여전히 코너로 잰다.

무엇을 보나.
  S-1 ★quad8 둘 + tria6(Vol_I 꼴) + 육면체 덱 — info 에 고아 줄 없음(고아 0)
  S-2 ★modelmeta — orphan_nodes 0 · 파트 n_node 13 · 6 · 8
  S-3 ★육면체 파트 옆면에 quad8 셸(중간절점이 육면체 가운데 층 절점) — restack 이 그 절점(7 · 11)을 지우지 않는다 · 되읽기 strict rc 0
  S-4 ★quad8 의 중간절점이 없는 번호를 가리키는 덱 — info --strict rc 1 「references non-existent node」
  S-5 cleanup-nodes safe 는 하나도 지우지 않는다 · S-6 extract-parts 파트 1 은 절점 13
  시작 판(3c451cd4)에서 빨강 — S-1 · S-2 · S-3 · S-4.

usage: test_second_order_shell_nodes.py <KooRemapper 바이너리>
"""
import json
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


def write(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


MAT = ["*MAT_ELASTIC", "%10d%10.2e%10.1f%10.2f" % (1, 7.8e-9, 210000.0, 0.3)]


def deck_q(missing=False):
    nodes = {1: (0, 0, 0), 2: (1, 0, 0), 3: (2, 0, 0), 4: (0, 1, 0), 5: (1, 1, 0), 6: (2, 1, 0),
             11: (0.5, 0, 0), 12: (1, 0.5, 0), 13: (0.5, 1, 0), 14: (0, 0.5, 0), 15: (1.5, 0, 0), 16: (2, 0.5, 0), 17: (1.5, 1, 0),
             21: (5, 0, 0), 22: (6, 0, 0), 23: (5, 1, 0), 24: (5.5, 0, 0), 25: (5.5, 0.5, 0), 26: (5, 0.5, 0)}
    for k, p in enumerate([(10, 0, 0), (11, 0, 0), (11, 1, 0), (10, 1, 0), (10, 0, 1), (11, 0, 1), (11, 1, 1), (10, 1, 1)]):
        nodes[31 + k] = p
    if missing:
        del nodes[17]
    L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (i, *p) for i, p in sorted(nodes.items())]
    L += ["*ELEMENT_SHELL",
          "%8d%8d" % (1, 1) + "".join("%8d" % v for v in (1, 2, 5, 4, 11, 12, 13, 14)),
          "%8d%8d" % (2, 1) + "".join("%8d" % v for v in (2, 3, 6, 5, 15, 16, 17, 12)),
          "%8d%8d" % (3, 2) + "".join("%8d" % v for v in (21, 22, 23, 23, 24, 25, 26, 26)),
          "*ELEMENT_SOLID", "%8d%8d" % (4, 3) + "".join("%8d" % v for v in range(31, 39)),
          "*PART", "q8", "%10d%10d%10d" % (1, 1, 1), "*PART", "t6", "%10d%10d%10d" % (2, 2, 1), "*PART", "hx", "%10d%10d%10d" % (3, 3, 1),
          "*SECTION_SHELL", "%10d%10d" % (1, 23), "%10.3f%10.3f%10.3f%10.3f" % (1, 1, 1, 1),
          "*SECTION_SHELL", "%10d%10d" % (2, 24), "%10.3f%10.3f%10.3f%10.3f" % (1, 1, 1, 1),
          "*SECTION_SOLID", "%10d%10d" % (3, 1)] + MAT + ["*END", ""]
    return "\n".join(L)


def deck_skin():
    nid, n, L = {}, 0, ["*KEYWORD", "*NODE"]
    for k in range(3):
        for j in range(3):
            for i in range(2):
                n += 1
                nid[(i, j, k)] = n
                L.append("%8d%16.6f%16.6f%16.6f" % (n, i, j, k))
    L.append("*ELEMENT_SOLID")
    e = 0
    for k in range(2):
        for j in range(2):
            e += 1
            c = [nid[(0, j, k)], nid[(1, j, k)], nid[(1, j + 1, k)], nid[(0, j + 1, k)],
                 nid[(0, j, k + 1)], nid[(1, j, k + 1)], nid[(1, j + 1, k + 1)], nid[(0, j + 1, k + 1)]]
            L.append("%8d%8d" % (e, 3) + "".join("%8d" % x for x in c))
    q = [nid[(0, 0, 0)], nid[(0, 2, 0)], nid[(0, 2, 2)], nid[(0, 0, 2)], nid[(0, 1, 0)], nid[(0, 2, 1)], nid[(0, 1, 2)], nid[(0, 0, 1)]]
    L += ["*ELEMENT_SHELL", "%8d%8d" % (10, 1) + "".join("%8d" % x for x in q)]
    L += ["*PART", "skin", "%10d%10d%10d" % (1, 1, 1), "*PART", "hx", "%10d%10d%10d" % (3, 3, 1),
          "*SECTION_SHELL", "%10d%10d" % (1, 23), "%10.3f%10.3f%10.3f%10.3f" % (1, 1, 1, 1), "*SECTION_SOLID", "%10d%10d" % (3, 1)] + MAT + ["*END", ""]
    return "\n".join(L)


def node_ids(text):
    out, on = set(), False
    for l in text.split("\n"):
        if l.startswith("*"):
            on = l.split()[0].upper() == "*NODE"
            continue
        if on and l.strip() and not l.startswith("$"):
            out.add(int(l[:8]))
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="so_shell_nodes_")
    try:
        write(os.path.join(d, "q.k"), deck_q())
        rc, out = run(binary, d, "info", "q.k")
        check("S-1 ★info — 고아 줄 없음(중간절점 10 이 쓰인 절점)", rc == 0 and "Orphan nodes" not in out, out[-400:])
        write(os.path.join(d, "mm.yaml"), "model: q.k\noutput: mm\n")
        rc, out = run(binary, d, "modelmeta", "mm.yaml")
        mj = [f for f in os.listdir(d) if f.endswith("_modelmeta.json")]
        m = json.load(open(os.path.join(d, mj[0]))) if mj else {}
        nn = sorted((p.get("pid"), p.get("n_node")) for p in m.get("parts", []))
        check("S-2 ★modelmeta — orphan_nodes 0 · n_node 13 · 6 · 8", m.get("model", {}).get("orphan_nodes") == 0 and nn == [(1, 13), (2, 6), (3, 8)], (m.get("model"), nn))
        write(os.path.join(d, "s.k"), deck_skin())
        mat = "        material_card: |\n          *MAT_ELASTIC\n               @MID@  7.85E-09    210000       0.3\n"
        write(os.path.join(d, "rs.yaml"), "base_model: s.k\noutput: rs\noperations:\n  - type: restack\n    target_pid: 3\n    direction: z\n    pid_refs: warn\n"
              "    layers:\n      - thickness: 1.0\n" + mat + "      - thickness: 1.0\n" + mat)
        rc, out = run(binary, d, "assemble", "rs.yaml")
        t = open(os.path.join(d, "rs.k")).read() if rc == 0 else ""
        check("S-3 ★restack — quad8 셸 중간절점과 겹친 가운데 층 절점 7 · 11 을 지우지 않는다", rc == 0 and {7, 11} <= node_ids(t), (rc, sorted(node_ids(t))[:20], out[-300:]))
        rc2, o2 = run(binary, d, "info", "rs.k", "--strict")
        check("S-3 되읽기 info --strict rc 0", rc2 == 0, o2[-300:])
        write(os.path.join(d, "bad.k"), deck_q(missing=True))
        rc, out = run(binary, d, "info", "bad.k", "--strict")
        check("S-4 ★quad8 중간절점 17 이 없는 덱 — strict rc 1 · references non-existent node 17", rc == 1 and "references non-existent node 17" in out, out[-400:])
        write(os.path.join(d, "cn.yaml"), "model: q.k\noutput: cn.k\nmode: safe\nreport: cn.json\n")
        rc, out = run(binary, d, "cleanup-nodes", "cn.yaml")
        rep = json.load(open(os.path.join(d, "cn.json"))) if rc == 0 else {}
        check("S-5 cleanup-nodes safe — 지운 절점 0", rc == 0 and rep.get("nodes", {}).get("deleted") == 0, (rc, rep.get("nodes"), out[-300:]))
        write(os.path.join(d, "xp.yaml"), "model: q.k\noutput: xp.k\nparts: [1]\n")
        rc, out = run(binary, d, "extract-parts", "xp.yaml")
        t = open(os.path.join(d, "xp.k")).read() if rc == 0 else ""
        check("S-6 extract-parts 파트 1 — 절점 13(코너 6 · 중간 7)", rc == 0 and len(node_ids(t)) == 13, (rc, sorted(node_ids(t)), out[-300:]))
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
