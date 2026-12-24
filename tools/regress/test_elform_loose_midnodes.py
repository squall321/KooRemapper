#!/usr/bin/env python3
# elform 이 1차로 내린 뒤 남는 중간절점의 수를 바르게 말하는지 — 산출 덱에서 직접 센 수와 견준다
"""**내린 뒤 남는 중간절점** (2026-12-23).

왜 이 시험이 있나 — elform 1 은 2차 요소의 카드를 1차로 고쳐 쓰고 중간절점은 *NODE 에 둔다(세트나 하중이 쓸 수 있다). 전엔 그 말을 하지 않아 쓰이지 않는
절점이 남은 줄 몰랐다. 이제 솔리드 · 셸이 더는 쓰지 않는 수를 한 줄로 말하고 cleanup-nodes 로 지울 수 있다고 적는다. 지우지는 않는다.

무엇을 보나 — 세 파트가 이어진 덱을 convert 로 2차로 올린 뒤 내린다(육면체 · 사면체 · 사각 셸 · 삼각 셸).
  M-1 ★모든 파트 · 한 파트 · 두 파트 — 말한 수 = 산출 덱에서 요소가 쓰지 않는 절점의 수(이웃이 아직 쓰는 맞닿은 면의 중간절점은 뺀다) · *NODE 는 그대로
  M-2 ★cleanup-nodes 가 그 수만큼 지운다
  M-3 한 실행에서 파트마다 나눠 내리면 두 줄의 합이 남은 수다 · 앞 단계가 올린 이웃 · 더한 요소가 쓰는 절점은 세지 않고, 떼어 놓은 이웃은 지금 절점으로 본다
  M-4 1차 덱 · 차수를 안 바꾸는 elform 에는 그 줄이 없다

usage: test_elform_loose_midnodes.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS, N = [], [0]
I8 = lambda v: "".join("%8d" % x for x in v)
I10 = lambda v: "".join("%10s" % x for x in v)


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-500:]))


def deck(kind):
    """세 파트가 한 줄로 이어진 1차 덱 — 파트마다 요소 둘"""
    solid = kind in ("hex", "tet")
    pts = [(x, y, z) for x in range(4) for z in ((0, 1) if solid else (0,)) for y in range(3)]
    ids = {p: i + 1 for i, p in enumerate(pts)}
    o = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % ((ids[p],) + p) for p in pts] + ["*ELEMENT_SOLID" if solid else "*ELEMENT_SHELL"]
    e = 0
    for p in range(3):
        for y in (0, 1):
            q = [ids[(p + a, y + b, c)] for c in ((0, 1) if solid else (0,)) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]
            for c in {"hex": [q], "quad": [q], "tri": [[q[0], q[1], q[2], q[2]], [q[0], q[2], q[3], q[3]]],
                      "tet": [[q[i] for i in t] + [q[t[3]]] * 4 for t in ((0, 1, 2, 5), (0, 2, 3, 7), (0, 5, 7, 4), (2, 7, 5, 6), (0, 2, 7, 5))] if solid else []}[kind]:
                e += 1
                o.append(I8([e, p + 1] + c))
    for p in (1, 2, 3):
        o += ["*PART", "P%d" % p, I10([p, p, 1])] + (["*SECTION_SOLID", I10([p, 1])] if solid else ["*SECTION_SHELL", I10([p, 2]), I10(["0.1"] * 4)])
    return "\n".join(o + ["*MAT_ELASTIC", I10([1, "1.0E-9", 1000.0, 0.3]), "*END"]) + "\n"


def nodes(t):
    out, on = set(), False
    for l in t.split("\n"):
        if l.startswith("*"):
            on = l.strip() == "*NODE"
        elif on and l.strip() and l[0] != "$":
            out.add(int(l[:8]))
    return out


def used(t):
    """솔리드 · 셸 요소가 쓰는 절점 — EID · PID 만 있는 줄 다음의 줄들(_H20 은 둘 · 그 밖은 하나)은 모두 절점이다"""
    out, on, body = set(), False, 0
    for l in t.split("\n"):
        if l.startswith("*"):
            on, h20, body = l.startswith("*ELEMENT_S"), "_H20" in l, 0
        elif on and l.strip() and l[0] != "$":
            v = [int(x) for x in l.split()]
            if body:
                out.update(v)
                body -= 1
            elif len(v) == 2:
                body = 2 if h20 else 1
            else:
                out.update(v[2:])
    return out - {0}


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b, d = os.path.abspath(sys.argv[1]), tempfile.mkdtemp(prefix="elm_")
    p = lambda n: os.path.join(d, n)
    try:
        def go(src, ops, cmd="assemble"):
            with open(p("m.k"), "w") as f:
                f.write(src)
            if os.path.exists(p("o.k")):
                os.remove(p("o.k"))
            with open(p("c.yaml"), "w") as f:
                f.write("base_model: m.k\noutput: o.k\noperations:\n" + "".join("  - type: %s\n%s" % (x[0], "".join("    %s: %s\n" % kv for kv in x[1:])) for x in ops))
            r = subprocess.run([b, cmd, "c.yaml"], cwd=d, capture_output=True, text=True, timeout=120)
            t = open(p("o.k")).read() if os.path.exists(p("o.k")) else ""
            said = [int(m) for m in re.findall(r"쓰지 않는 중간절점 (\d+) 개는 지우지 않고 남긴다 — cleanup-nodes", r.stdout)]
            return r.returncode, t, said, r.stdout + r.stderr

        for kind, up, down in (("hex", "hex20", 1), ("tet", "tet10", 13), ("quad", "quad8", 2), ("tri", "tria6", 4)):
            rc, two, said, out = go(deck(kind), [(up,)])
            check("%s — 바탕 2차 덱(모든 절점을 쓴다)" % kind, rc == 0 and not said and two and used(two) == nodes(two) and len(nodes(two)) > len(nodes(deck(kind))), out[-300:])
            for name, which in (("모든 파트", None), ("파트 1", [1]), ("파트 2", [2]), ("파트 1 · 2", [1, 2])):
                rc, t, said, out = go(two, [("elform", ("target_elform", down)) + ((("target_pids", which),) if which else ())])
                left = nodes(t) - used(t)
                check("M-1 ★%s %s — 말한 수 = 요소가 쓰지 않는 절점 %d · *NODE 그대로" % (kind, name, len(left)),
                      rc == 0 and said == [len(left)] and left and nodes(t) == nodes(two), (rc, said, len(left), out[-300:]))
                if not which:
                    with open(p("d.k"), "w") as f:
                        f.write(t)
                    with open(p("n.yaml"), "w") as f:
                        f.write("model: d.k\noutput: n.k\nmode: safe\n")
                    r = subprocess.run([b, "cleanup-nodes", "n.yaml"], cwd=d, capture_output=True, text=True, timeout=120)
                    c = open(p("n.k")).read() if os.path.exists(p("n.k")) else ""
                    check("M-2 ★%s — cleanup-nodes 가 그 %d 개를 지운다" % (kind, len(left)), r.returncode == 0 and nodes(t) - nodes(c) == left, r.stdout[-400:])
            rc, t, said, out = go(two, [("elform", ("target_elform", down), ("target_pid", k)) for k in (1, 2)])
            check("M-3 %s 파트 1 · 2 를 나눠 — 두 줄의 합이 남은 수" % kind, rc == 0 and len(said) == 2 and sum(said) == len(nodes(t) - used(t)), (rc, said, out[-300:]))
            rc, mix, said, out = go(deck(kind), [(up, ("target_pid", 2))])
            rc, t, said, out = go(mix, [(up, ("target_pid", 1)), ("elform", ("target_elform", down), ("target_pid", 2))])
            left = nodes(t) - used(t)
            check("M-3 ★%s 앞 단계가 파트 1 을 올리고 2 를 내린다 — 파트 1 이 쓰는 것은 세지 않는다" % kind, rc == 0 and said == ([len(left)] if left else []), (rc, said, len(left), out[-300:]))
            rc, t, said, out = go(deck(kind), [("elform", ("target_elform", down))])
            check("M-4 %s 1차 덱 — 그 줄이 없다" % kind, rc == 0 and not said, (rc, said))
        # 같은 실행의 앞 단계가 더한 요소 — 돋은 20 절점 층 · 2차 면을 덮은 접착 요소
        two = go(deck("hex"), [("hex20",)])[1]
        card = "|\n      *MAT_ELASTIC\n              90    1.0E-9    2000.0       0.3"
        for name, first, pid in (("offset 이 파트 3 위에 돋운 층", ("offset", ("source_pid", 3), ("offset_direction", "+z"), ("thickness", 1.0), ("num_layers", 1), ("connection_mode", "tied"), ("material_card", card)), 3),
                                 ("disconnect czm 의 접착 요소", ("disconnect", ("mode", "czm"), ("target_pid", 0), ("failure_strain", 0.085)), 1),
                                 ("disconnect mefem 이 떼어 놓은 이웃", ("disconnect", ("mode", "mefem"), ("target_pid", 0), ("failure_strain", 0.085)), 1)):
            rc, t, said, out = go(two, [first, ("elform", ("target_elform", 1), ("target_pid", pid))])
            left = nodes(t) - used(t)
            check("M-3 ★같은 실행의 %s — 말한 수 = 산출에서 쓰지 않는 절점 %d" % (name, len(left)), rc == 0 and said == [len(left)] and left, (rc, said, len(left), out[-400:]))
        two = go(deck("tri"), [("tria6",)])[1]
        rc, t, said, out = go(two, [("elform", ("target_elform", 24))])
        check("M-4 2차 셸에 2차 요소식 — 그 줄이 없다", rc == 0 and not said, (rc, said, out[-300:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%s — %d 항" % ("ALL PASS" if not FAILS else "FAIL %d" % len(FAILS), N[0]))
    for f in FAILS:
        print("  - " + f.replace("\n", " ⏎ "))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
