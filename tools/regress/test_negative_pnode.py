#!/usr/bin/env python3
# CNRB 의 PNODE 를 음수로 적은 덱을 op 마다 양수로 적은 덱과 같은 절점으로 읽고, 옮겨 쓸 때 부호를 지키는지 잰다
"""**음수 PNODE** (2026-12-23).

왜 이 시험이 있나.

  Vol_I 61187-61194 — `*CONSTRAINED_NODAL_RIGID_BODY` 의 PNODE 는 음수로 적어도 같은 절점이고, 지역 좌표계로 출력하지 말라는 표지다. 예전엔 음수를 「없다」 로
  읽어 `info --strict` 는 없는 PNODE 를 가리키는 덱에 rc 0 을 주었고, cleanup-nodes 는 PNODE 만 쓰는 절점을 지웠고, merge · restack 은 지운 절점을 가리키는
  카드를 말없이 남겼고(같은 자리의 새 절점이 있어도 옮기지 않았다), rebind · cnrb2spring 은 옮기지 않거나 버렸다.

  신탁은 부호만 다른 양수 덱이다 — 같은 rc · 같은 절점 · 카드의 번호는 부호만 다르다.

usage: test_negative_pnode.py <KooRemapper 바이너리>
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:600]))


def nid(i, j, k):
    return 1 + i + 3 * (j + 3 * k)


def deck(pids, cards="", z0=0.0, first=0):
    """2 x 2 칸 판을 파트 pids 의 차례로 쌓는다(칸 1). first — 절점 · 요소 번호에 더할 값"""
    L = ["*KEYWORD", "*NODE"]
    L += ["%8d%16.6f%16.6f%16.6f" % (first + nid(i, j, k), i, j, k + z0) for k in range(len(pids) + 1) for j in range(3) for i in range(3)]
    L.append("*ELEMENT_SOLID")
    e = first
    for k, p in enumerate(pids):
        for j in range(2):
            for i in range(2):
                e += 1
                q = [nid(i + a, j + b, k + c) for c in (0, 1) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]
                L.append("%8d%8d" % (e, p) + "".join("%8d" % (first + n) for n in q))
    for p in sorted(set(pids)):
        L += ["*PART", "part %d" % p, "%10d%10d%10d" % (p, p, p), "*SECTION_SOLID", "%10d%10d" % (p, 1), "*MAT_ELASTIC", "%10d%10s%10.1f%10.3f" % (p, "7.85e-9", 1000.0 * p, 0.3)]
    return "\n".join(L) + "\n" + cards + "*END\n"


def cnrb(pnode, members=(1, 2, 4)):
    return "*CONSTRAINED_NODAL_RIGID_BODY\n%10d%10d%10d%10d\n*SET_NODE_LIST\n%10d\n" % (90, 0, 50, pnode, 50) + "".join("%10d" % n for n in members) + "\n"


def lone(z=5.0):
    return "*NODE\n%8d%16.6f%16.6f%16.6f\n" % (900, 0.5, 0.5, z)


def pnodes(path):
    if not os.path.exists(path):
        return None
    m = re.findall(r"\*CONSTRAINED_NODAL_RIGID_BODY\n(?:\$.*\n)*(.*)\n", open(path).read())
    return [int(x[30:40]) for x in m]


def nodes(path):
    kw, r = "", {}
    for l in open(path):
        if l[:1] == "*":
            kw = l.split()[0]
        elif kw == "*NODE" and l[:1] != "$" and l.strip():
            r[int(l[:8])] = tuple(float(l[8 + 16 * i:24 + 16 * i]) for i in range(3))
    return r


LAYER = "      - title: L%d\n        thickness: %.6f\n        material_card: |\n          *MAT_ELASTIC\n               @MID@   1.0E-09    5000.0       0.3\n"
RESTACK = "base_model: m.k\noutput: o.k\noperations:\n  - type: restack\n    target_pid: 1\n    direction: z\n    pid_refs: warn\n    layers:\n"
MERGE = "base_model: m.k\noutput: o.k\noperations:\n  - type: merge\n    target_pids: [1, 2]\n    direction: z\n    pid_refs: warn\n    name: G\n"


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="npn_")
    w = lambda n, t: open(os.path.join(d, n), "w").write(t)
    o = os.path.join(d, "o.k")

    def run(*a):
        if os.path.exists(o):
            os.remove(o)
        p = subprocess.run([b, *a], capture_output=True, text=True, timeout=120, cwd=d, encoding="utf-8", errors="replace")
        return p.returncode, p.stdout + p.stderr

    try:
        for s in (1, -1):
            tag = "PNODE %s" % ("양수" if s > 0 else "음수")
            w("m.k", deck([1, 1], cnrb(901 * s)))
            rc, out = run("info", "m.k", "--strict")
            check("A %s — 정의되지 않은 절점 901 을 가리키면 info --strict 가 rc 1 · 901 을 말한다" % tag, rc == 1 and "901" in out, (rc, out[-400:]))
            w("m.k", deck([1, 1], lone() + cnrb(900 * s)))
            rc, out = run("info", "m.k", "--strict")
            check("A %s — 정의된 절점이면 rc 0" % tag, rc == 0, (rc, out[-400:]))

            w("m.k", deck([1, 1], lone() + "*NODE\n%8d%16.6f%16.6f%16.6f\n" % (950, 9, 9, 9) + cnrb(900 * s)))
            w("c.yaml", "model: m.k\noutput: o.k\nmode: safe\n")
            rc, out = run("cleanup-nodes", "c.yaml")
            left = nodes(o) if os.path.exists(o) else {}
            check("B %s — cleanup-nodes 가 PNODE 만 쓰는 절점 900 을 남기고 아무도 안 쓰는 950 은 지운다" % tag, rc == 0 and 900 in left and 950 not in left, (rc, sorted(left)[-3:], out[-500:]))

            w("m.k", deck([1, 2], cnrb(14 * s)))   # 14 — 합치면 사라지는 가운데 절점
            w("c.yaml", MERGE)
            rc, out = run("assemble", "c.yaml")
            check("C %s — merge 가 지운 절점을 가리키는 PNODE 를 말한다(옮길 자리가 없다)" % tag, rc == 0 and pnodes(o) == [14 * s] and "지운 노드 14 " in out, (rc, pnodes(o), out[-500:]))
            w("c.yaml", MERGE.replace("pid_refs: warn", "pid_refs: strict"))
            rc, out = run("assemble", "c.yaml")
            check("C %s — pid_refs: strict 면 rc 1" % tag, rc == 1 and "지운 노드 14 " in out, (rc, out[-500:]))
            w("m.k", deck([1, 2], "*CONSTRAINED_NODAL_RIGID_BODY_SPC\n" + "".join("%10d%10d%10d%10d\n%10.1f%10d%10d\n" % (90 + i, 0, 50, p, 1, 7, 7) for i, p in enumerate((1, 14 * s))) +
                         "*SET_NODE_LIST\n%10d\n%10d%10d%10d\n" % (50, 1, 2, 4)))
            rc, out = run("assemble", "c.yaml")
            check("C %s — 옵션이 붙은 CNRB 의 둘째 정의도 본다" % tag, rc == 1 and "지운 노드 14 " in out, (rc, out[-500:]))

            w("m.k", deck([1, 1], cnrb(14 * s)))
            w("c.yaml", RESTACK + LAYER % (1, 1.0) + LAYER % (2, 1.0))   # 가운데 면이 제자리에 다시 생긴다
            rc, out = run("assemble", "c.yaml")
            p, xyz = pnodes(o), nodes(o) if os.path.exists(o) else {}
            check("D %s — restack 이 같은 자리(1, 1, 1)의 새 절점으로 옮기고 부호를 지킨다" % tag,
                  rc == 0 and p and p[0] * s > 0 and p[0] != 14 * s and xyz.get(abs(p[0])) == (1.0, 1.0, 1.0), (rc, p, out[-500:]))
            w("c.yaml", RESTACK + "".join(LAYER % (k, 2.0 / 3) for k in (1, 2, 3)))   # 가운데 면이 사라진다
            rc, out = run("assemble", "c.yaml")
            check("D %s — 옮길 자리가 없으면 말한다" % tag, rc == 0 and pnodes(o) == [14 * s] and "PNODE 가 사라졌습니다" in out, (rc, pnodes(o), out[-500:]))
            w("m.k", deck([1, 1], cnrb(900 * s, (10, 11, 13)) + lone()))
            rc, out = run("assemble", "c.yaml")
            check("D %s — 절점 1 이 죽지 않는 덱에서 엉뚱한 PNODE 를 말하지 않는다" % tag, rc == 0 and "PNODE 가 사라졌습니다" not in out and pnodes(o) == [900 * s], (rc, pnodes(o), out[-500:]))

            # rebind — 같은 메시를 다른 번호로 다시 구운 덱
            w("v1.k", deck([1, 1]))
            w("v2.k", deck([1, 1], first=100))
            w("ours.k", "*KEYWORD\n" + cnrb(14 * s) + "*END\n")
            w("c.yaml", "old_deck: v1.k\nnew_deck: v2.k\nentities: ours.k\noutput: o.k\n")
            rc, out = run("rebind_entities_after_remesh", "c.yaml")
            check("E %s — rebind 가 14 를 114 로 옮기고 부호를 지킨다" % tag, rc == 0 and pnodes(o) == [114 * s], (rc, pnodes(o), out[-500:]))

        # cnrb2solid — 바꾼 CNRB 의 PNODE 는 지운다(양수 덱과 같은 절점이 남는다)
        got = {}
        for s in (1, -1):
            w("m.k", deck([1, 1, 2, 2], lone(2.0) + cnrb(900 * s, (nid(0, 0, 1), nid(1, 0, 1), nid(1, 1, 1), nid(0, 1, 1), nid(0, 0, 3), nid(1, 0, 3), nid(1, 1, 3), nid(0, 1, 3)))))
            w("c.yaml", "model: m.k\noutput: o.k\n")
            rc, out = run("cnrb2solid", "c.yaml")
            got[s] = (rc, sorted(nodes(o)) if os.path.exists(o) else None, out[-500:])
        check("F cnrb2solid — 음수 PNODE 도 같은 절점으로 읽는다(남는 절점이 양수 덱과 같고 900 은 지운다)", got[1][0] == 0 and got[1][:2] == got[-1][:2] and 900 not in (got[1][1] or [900]), got)

        # modelmeta 의 모델링 레시피 — PNODE 가 파트 2 의 절점이면 그 CNRB 는 파트 2 에도 닿는다
        far = {}
        for s in (1, -1):
            w("m.k", deck([1, 1, 2, 2], cnrb(nid(1, 1, 4) * s)))
            w("c.yaml", "model: m.k\noutput: mm\n")
            rc, out = run("modelmeta", "c.yaml")
            j = json.load(open(os.path.join(d, "mm_modelmeta.json"))) if rc == 0 else {}
            far[s] = {p["pid"]: [c["type"] for c in p["deck"]["connections"] or []] for p in j.get("modeling_recipe", {}).get("parts", [])}
        check("G modelmeta 레시피 — 음수 PNODE 도 파트 2 의 연결로 센다", far[1].get(2) and far[1] == far[-1], far)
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
