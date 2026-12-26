#!/usr/bin/env python3
# 한 assemble 에서 앞 단계가 더하거나 지운 요소를, 뒤에서 절점을 지우는 단계(restack · replace · merge)가 세는지 재는 회귀 시험(2026-12-23)
"""**절점을 지우는 단계 × 앞 단계의 요소** (2026-12-23).

왜 이 시험이 있나.

  restack · replace 는 바꾼 파트만 쓰던 절점을 덱에서 지운다. 그 「파트만」 을 읽은 덱의 요소로만 세어
    · 앞의 extract_surface · offset 이 더한 셸 · 층이 쓰는 절점까지 지웠다 — 산출의 요소가 없는 절점을 가리킨다(rc 0 · 두 걸음은 온전하다)
    · 앞 단계가 지운 요소의 절점은 아직 쓰이는 것으로 보아, 아무도 쓰지 않는 절점을 남겼다
신탁 — 같은 일을 두 걸음(앞 산출을 다음 base_model 로)으로 한 덱. 요소마다의 절점 자리 · 덱의 절점 수가 같아야 하고, 요소가 가리키는 절점은 모두 있다.
  A 요소를 더하는 앞 단계(extract_surface · offset 솔리드 · 셸 × 면 × 잇는 꼴) × 절점을 지우는 뒤 단계(restack · replace · merge)
  B 요소를 지우는 앞 단계(replace · restack) × 이웃 파트의 replace — 나눠 쓰던 절점도 지워진다
  C 앞 단계 없이 돌리면 그 파트만 쓰던 절점은 여전히 지워진다(대조)

usage: test_chain_shared_nodes.py <KooRemapper 바이너리>
"""
import itertools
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
        FAILS.append("%s   %s" % (name, str(detail).strip()[:600]))


I8 = lambda *v: "".join("%8d" % x for x in v)
I10 = lambda *v: "".join("%10s" % x for x in v)


def deck(parts):
    """parts — (PID, x 원점) 의 4 x 2 x 2 솔리드 상자(같은 자리는 절점을 나눠 쓴다)"""
    ids, nodes, L, eid = {}, [], [], 0

    def nid(p):
        if p not in ids:
            nodes.append(p)
            ids[p] = len(nodes)
        return ids[p]

    L.append("*ELEMENT_SOLID")
    for pid, o in parts:
        for i, j, k in itertools.product(range(4), range(2), range(2)):
            eid += 1
            L.append(I8(eid, pid, *[nid((o + i + a, float(j + b), 0.5 * (k + c))) for c in (0, 1) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]))
    for pid, _ in parts:
        L += ["*PART", "p%d" % pid, I10(pid, pid, pid), "*SECTION_SOLID", I10(pid, 1), "*MAT_ELASTIC", I10(pid, "7.85e-9", "1000.0", "0.3")]
    return "\n".join(["*KEYWORD", "*NODE"] + ["%8d%16.8f%16.8f%16.8f" % ((i + 1,) + p) for i, p in enumerate(nodes)] + L) + "\n*END\n"


def bent_shell():
    """replace 의 shell_bent — 4 x 2 판(조금 기울었다)"""
    n = [(float(i), float(j), 0.1 * i) for j in range(3) for i in range(5)]
    e = [I8(j * 4 + i + 1, 1, j * 5 + i + 1, j * 5 + i + 2, j * 5 + i + 7, j * 5 + i + 6) for j in range(2) for i in range(4)]
    return "\n".join(["*KEYWORD", "*NODE"] + ["%8d%16.8f%16.8f%16.8f" % ((i + 1,) + p) for i, p in enumerate(n)] + ["*ELEMENT_SHELL"] + e) + "\n*END\n"


MAT = "material_card: |\n%s*MAT_ELASTIC\n%s     @MID@  7.85E-09    210000       0.3\n"
CZM = ("    czm_material_card: |\n      *MAT_COHESIVE_MIXED_MODE\n           @MID@       1.0         0       0.0     1.0E6     1.0E6       1.0       2.0\n"
       "             1.0      50.0      30.0\n")   # 응집 파트의 재질 — 없으면 rc 1(2026-12-26)
OPS = {
    "xsurf": lambda p, how="": "  - type: extract_surface\n    target_pid: %d\n    output_pid: 33\n    thickness: 0.1\n" % p + ("    face: %s\n" % how if how else ""),
    "offset": lambda p, how: "  - type: offset\n    source_pid: %d\n    element_type: %s\n    offset_direction: %s\n    thickness: 0.2\n    num_layers: 1\n"
                             "    connection_mode: %s\n    " % ((p,) + tuple(how.split())) + MAT % (" " * 6, " " * 6) + (CZM if how.endswith("czm") else ""),
    "restack": lambda p, how: "  - type: restack\n    target_pid: %d\n    direction: z\n    element_type: %s\n    pid_refs: warn\n    layers:\n" % (p, how)
                              + ("      - thickness: 0.5\n        " + MAT % (" " * 10, " " * 10)) * 2,
    "replace": lambda p, how="": "  - type: replace\n    target_pid: %d\n    detail_flat: flat.k\n    shell_bent: shell.k\n    pid_refs: warn\n" % p,
    "merge": lambda p, how="": "  - type: merge\n    pids: [%d]\n    direction: z\n    pid_refs: warn\n" % p,
}


def read(path):
    """(EID → (키워드, PID, 절점들), 절점 → 자리)"""
    E, nodes, kw = {}, {}, ""
    for l in open(path, encoding="utf-8", errors="replace"):
        l = l.rstrip("\n")
        if l[:1] == "$" or not l.strip():
            continue
        if l[:1] == "*":
            kw = l.split()[0]
        elif kw == "*NODE":
            nodes[int(l[:8])] = tuple(round(float(l[a:a + 16]), 5) + 0.0 for a in (8, 24, 40))
        elif kw.startswith("*ELEMENT_"):
            v = [int(l[i:i + 8]) for i in range(0, len(l), 8)]
            E[v[0]] = (kw, v[1], tuple(x for x in v[2:10] if x))
    return E, nodes


def run(binary, d, base, out, ops):
    open(os.path.join(d, out + ".yaml"), "w").write("base_model: %s\noutput: %s.k\nmaterial:\n  E: 210000.0\n  nu: 0.3\noperations:\n%s" % (base, out, "".join(ops)))
    r = subprocess.run([binary, "assemble", out + ".yaml"], cwd=d, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def shape(E, nodes):
    return sorted((kw, pid, tuple(nodes.get(n, (1e30, n, 0.0)) for n in c)) for kw, pid, c in E.values())


def chain(binary, root, tag, text, ops):
    """한 번에 · 두 걸음을 돌려 (까닭 목록, 한 번에의 절점 수, 두 걸음의 절점 수)"""
    d = os.path.join(root, tag)
    os.makedirs(d)
    for f, t in (("m.k", text), ("flat.k", deck([(1, 0)])), ("shell.k", bent_shell())):
        open(os.path.join(d, f), "w").write(t)
    rc, log = run(binary, d, "m.k", "one", ops)
    if rc != 0:
        return ["한 번에 rc %d — %s" % (rc, log[-300:])], 0, 0
    base = "m.k"
    for i, op in enumerate(ops):
        rs, log = run(binary, d, base, "s%d" % i, [op])
        if rs != 0:
            return ["걸음 %d 이 rc %d — %s" % (i + 1, rs, log[-300:])], 0, 0
        base = "s%d.k" % i
    (E1, n1), (E2, n2) = read(d + "/one.k"), read(os.path.join(d, base))
    why = []
    miss = [(e, n) for e, x in E1.items() for n in x[2] if n not in n1]
    if miss:
        why.append("요소 %d 개가 없는 절점을 가리킨다 %s" % (len({e for e, _ in miss}), miss[:3]))
    if shape(E1, n1) != shape(E2, n2):
        why.append("요소의 절점 자리가 두 걸음과 다르다")
    if len(n1) != len(n2):
        why.append("절점이 %d 개 · 두 걸음은 %d 개" % (len(n1), len(n2)))
    return why, len(n1), len(n2)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary, d = os.path.abspath(sys.argv[1]), tempfile.mkdtemp(prefix="chain_nodes_")
    text = deck([(1, 0.0), (2, 4.0)])   # x = 4 의 면을 두 파트가 나눠 쓴다
    try:
        print("[A] 앞 단계가 더한 요소의 절점")
        adds = [("xsurf", 1, "", "extract_surface 바깥 면"), ("xsurf", 1, "top", "extract_surface 윗면"), ("offset", 1, "solid +z none", "offset 윗면 솔리드 층"),
                ("offset", 1, "solid -y none", "offset 옆면 솔리드 층"), ("offset", 1, "shell -y none", "offset 옆면 셸 층"), ("offset", 1, "solid -y tied", "offset 옆면 솔리드 층(tied)"),
                ("offset", 1, "solid -y czm", "offset 옆면 솔리드 층(czm)")]
        k = 0
        for op, p, how, name in adds:
            for post, ph in (("restack", "solid"), ("restack", "shell"), ("replace", ""), ("merge", "")):
                k += 1
                why, _, _ = chain(binary, d, "a%d" % k, text, [OPS[op](p, how), OPS[post](p, ph)])
                check("A %s → %s — 두 걸음과 같고 없는 절점이 없다" % (name, (post + " " + ph).strip()), not why, " · ".join(why))
        # 2차 원천의 층(20 절점)은 원천의 중간절점까지 나눠 쓴다
        root = os.path.join(d, "q")
        os.makedirs(root)
        for f, t in (("m.k", text), ("flat.k", deck([(1, 0)])), ("shell.k", bent_shell())):
            open(os.path.join(root, f), "w").write(t)
        run(binary, root, "m.k", "q", ["  - type: hex20\n    target_pid: 1\n"])
        for how in ("solid +z tied", "solid -y tied"):
            rc, log = run(binary, root, "q.k", "one", [OPS["offset"](1, how), OPS["replace"](1), "  - type: elform\n    target_pid: 1\n    target_elform: 1\n"])
            r = subprocess.run([binary, "info", "one.k", "--strict"], cwd=root, capture_output=True, text=True)
            check("A 2차 솔리드의 offset 층(%s) → replace — 없는 절점이 없다" % how, rc == 0 and r.returncode == 0, "rc %d · 점검 %d %s" % (rc, r.returncode, (log + r.stdout)[-300:]))
        print("[B] 앞 단계가 지운 요소의 절점")
        for k, (a, ah, b, bh) in enumerate([("replace", "", "replace", ""), ("restack", "solid", "replace", ""), ("replace", "", "restack", "solid")]):
            why, _, _ = chain(binary, d, "b%d" % k, text, [OPS[a](1, ah), OPS[b](2, bh)])
            check("B PID 1 %s → PID 2 %s — 나눠 쓰던 절점까지 두 걸음과 같다" % (a, b), not why, " · ".join(why))
        print("[C] 대조 — 앞 단계 없이")
        for op, how, gone in (("restack", "solid", 5 * 3 - 3), ("replace", "", 5 * 3 * 3 - 3 * 3)):   # restack z 는 윗면 · 아랫면 절점을 다시 쓴다
            root = os.path.join(d, "c_" + op)
            why, _, _ = chain(binary, d, "c_" + op, text, [OPS[op](1, how)])
            before, after = read(root + "/m.k")[1], read(root + "/one.k") if not why else ({}, {})
            left = [n for n in before if n in after[1]] if not why else []
            check("C %s — PID 1 만 쓰던 절점 %d 개만 지워진다" % (op, gone), not why and len(before) - len(left) == gone,
                  " · ".join(why) or "남은 절점 %d / %d" % (len(left), len(before)))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%d 항 · 실패 %d" % (N[0], len(FAILS)))
    for f in FAILS:
        print("  FAIL", f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
