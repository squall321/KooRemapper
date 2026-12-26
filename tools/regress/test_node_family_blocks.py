#!/usr/bin/env python3
# 이름이 `*NODE` 로 시작하는 블록(변환 · 스칼라 · 두께 · 기준 좌표 …)의 줄을 절점 정의로 다루지 않는지 재는 회귀 시험
"""**`*NODE…` 블록의 줄** (2026-12-26 · 미룬 결함 [38]).

왜 이 시험이 있나 — 절점을 정의하는 것은 `*NODE` 와 `*NODE_MERGE` 뿐이다(Vol_I 35-1 ~ 35-13). assemble 은 이름이 `*NODE` 로 시작하면 다 절점 블록으로 보았다(rc 0 · 말 없음).
  · 새 절점을 그 첫 블록 끝에 적었다 — `*NODE_TRANSFORM` · `*NODE_THICKNESS` … 가 `*NODE` 앞에 있는 덱은 새 절점이 변환 · 두께 카드가 되고 새 요소가 없는 절점을 가리켰다
  · 옮긴 절점의 `*NODE_THICKNESS` · `*NODE_REFERENCE` 줄을 새 좌표로 덮어썼다 — 두께가 좌표가 되고, 기준 좌표가 변형 뒤 좌표가 됐다
  · cnrb2solid · meshfix 는 지운 절점과 번호가 같은 `*NODE_TRANSFORM` 의 줄(첫 칸이 변환 번호다)을 지웠다

무엇을 보나
  N-1 ★블록 열 가지가 `*NODE` 앞에 있는 덱 × refine · disconnect — 그 블록은 바이트 그대로 · 새 절점은 `*NODE` 안에 · 되읽기 --strict rc 0
  N-2 ★덱 폭(I10=Y · 키워드 접미사 %) · 주 덱에 `*NODE` 가 없는 덱
  N-3 ★옮긴 절점(squeeze) — `*NODE` 의 좌표만 바뀌고 두께 · 기준 좌표 · 세트 두께의 줄은 그대로
  N-4 ★cnrb2solid 가 지운 PNODE 와 번호가 같은 `*NODE_TRANSFORM` 줄이 남는다 · PNODE 의 `*NODE` 줄과 두께 줄은 지운다
  N-5 ★meshfix 가 지운 절점과 번호가 같은 `*NODE_TRANSFORM` 줄이 남는다(gmsh 가 있어야 한다)

usage: test_node_family_blocks.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]
REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
CORNERS = ((0, 0), (1, 0), (1, 1), (0, 1))


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-110s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:700]))


def ints(*v, w=10):
    return "".join("%*s" % (w, x) for x in v)


def node(n, x, y, z, w=8):
    return "%*d%16.6f%16.6f%16.6f" % (w, n, x, y, z)


def deck(before="", w=8, head="*KEYWORD", nodes=True, after=""):
    """z 로 쌓은 육면체 둘(파트 1 · 2) — before 는 `*NODE` 바로 앞, after 는 `*END` 앞"""
    pts = "\n".join(node(4 * z + i + 1, x, y, z, w) for z in range(3) for i, (x, y) in enumerate(CORNERS))
    els = "\n".join(ints(z + 1, z + 1, *[4 * z + j for j in range(1, 9)], w=w) for z in range(2))
    parts = "".join("*PART\npart %d\n%s\n*SECTION_SOLID\n%s\n*MAT_ELASTIC\n%s\n" % (p, ints(p, p, p), ints(p, 1), ints(p, "7.85E-9", "210000.", "0.3")) for p in (1, 2))
    body = ("*NODE\n%s\n" % pts if nodes else "") + "*ELEMENT_SOLID\n%s\n" % els
    return "%s\n%s%s%s*SET_NODE_LIST\n%s\n%s\n*DEFINE_TRANSFORMATION\n%s\nSCALE     %s\n%s*END\n" % (
        head, before, body, parts, ints(1), ints(1, 2), ints(1), ints("1.0", "1.0", "1.0"), after), "*KEYWORD\n*NODE\n%s\n*END\n" % pts


def blocks(text):
    """[(키워드 줄, 자료 줄들)]"""
    out = []
    for l in (text or "").splitlines():
        if l.startswith("*"):
            out.append((l, []))
        elif out and l[:1] != "$":
            out[-1][1].append(l)
    return out


OPS = {"refine": "  - type: refine\n    target_pids: [1]\n    direction: z\n    layers: 2\n", "disconnect": "  - type: disconnect\n    mode: full\n",
       "squeeze": "  - type: squeeze\n    target_pid: 1\n    direction: z\n    compression: 0.1\n"}
# `*NODE` 가 아닌 블록 — 첫 칸이 변환 · 세트 번호이거나(4 · 1 은 절점 번호이기도 하다) 이미 있는 절점의 번호다
FAMILY = {"*NODE_TRANSFORM": ints(1, 1), "*NODE_SCALAR": ints(900, 1, w=8), "*NODE_SCALAR_VALUE": ints(900, w=8) + ints("1.0", "2.0", "3.0") + ints(1, 1),
          "*NODE_RIGID_SURFACE": node(900, 9, 9, 9), "*NODE_THICKNESS": ints(1, "0.5"), "*NODE_THICKNESS_SET": ints(1, "0.5"), "*NODE_THICKNESS_GENERATE": ints(1, "0.5", 4, "0.5", 1),
          "*NODE_REFERENCE": node(1, 0, 0, 0), "*NODE_MERGE_SET": ints(1), "*NODE_MERGE_TOLERANCE": ints("1.0E-6")}


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="nfam_")

    def run(cmd, *args, **files):
        for n, t in files.items():
            with open(os.path.join(d, n.replace("_", ".")), "w") as f:
                f.write(t)
        p = subprocess.run([b, cmd, *args], capture_output=True, text=True, timeout=600, cwd=d, encoding="utf-8", errors="replace", env=ENV)
        return p.returncode, p.stdout + p.stderr

    def asm(text, op, **files):
        o = os.path.join(d, "o.k")
        if os.path.exists(o):
            os.remove(o)
        rc, out = run("assemble", "c.yaml", in_k=text, c_yaml="base_model: in.k\noutput: o.k\nmaterial:\n  E: 1000\n  nu: 0.3\noperations:\n" + OPS[op], **files)
        return rc, out, open(o, errors="replace").read() if os.path.exists(o) else ""

    ENV = dict(os.environ)
    gmsh = ENV.get("KOOREMAPPER_GMSH") or os.path.join(REPO, "dist", "gmsh", "gmsh")
    ENV["KOOREMAPPER_GMSH"] = gmsh
    try:
        print("[N-1 · N-2 새 절점의 자리]")
        for op in ("refine", "disconnect"):
            plain = asm(deck()[0], op)
            want = [b_ for b_ in blocks(plain[2]) if b_[0] == "*NODE"]
            assert plain[0] == 0 and len(want) == 1 and len(want[0][1]) > 12, plain[1][-400:]
            bad = []
            for kw, row in FAMILY.items():
                rc, out, t = asm(deck("%s\n%s\n" % (kw, row))[0], op)
                got = [b_ for b_ in blocks(t) if b_[0].startswith("*NODE")]
                r2, o2 = run("info", "o.k", "--strict")
                # 스칼라 · 강체 면 절점 900 이 있는 덱은 새 절점이 901 부터다 — 좌표의 차례로 견준다
                same = len(got) == 2 and [l[8:] for l in got[1][1]] == [l[8:] for l in want[0][1]]
                if rc or r2 or not got or got[0] != (kw, [row]) or not same:
                    bad.append((kw, rc, r2, got[0] if got else None, len(got[1][1]) if len(got) > 1 else None))
            check("N-1 ★%s — 블록 %d 가지가 `*NODE` 앞에 있어도 새 절점은 `*NODE` 안에 · 그 블록은 그대로 · 되읽기 --strict rc 0" % (op, len(FAMILY)), not bad, bad[:4])
        for tag, w, head, kw in (("I10=Y 덱", 10, "*KEYWORD I10=Y", "*NODE_TRANSFORM"), ("접미사 % 를 단 블록 뒤", 8, "*KEYWORD", "*NODE_TRANSFORM %")):
            rc, out, t = asm(deck("%s\n%s\n" % (kw, ints(1, 1)), w=w, head=head)[0], "refine")
            got = [b_ for b_ in blocks(t) if b_[0].startswith("*NODE")]
            r2, o2 = run("info", "o.k", "--strict")
            check("N-2 ★%s — refine 의 새 절점이 `*NODE` 안에 그 폭으로" % tag, rc == 0 and r2 == 0 and got[0] == (kw, [ints(1, 1)]) and len(got[1][1]) > 12 and len({len(l) for l in got[1][1]}) == 1,
                  (rc, r2, got[:1], out[-300:], o2[-300:]))
        text, inc = deck("*NODE_TRANSFORM\n%s\n*INCLUDE\nn.k\n" % ints(1, 1), nodes=False)
        rc, out, t = asm(text, "refine", n_k=inc)
        got = [b_ for b_ in blocks(t) if b_[0].startswith("*NODE")]
        r2, o2 = run("info", "o.k", "--strict")
        check("N-2 ★주 덱에 `*NODE` 가 없으면(절점은 인클루드에) 새 `*NODE` 블록을 연다", rc == 0 and r2 == 0 and [g[0] for g in got] == ["*NODE_TRANSFORM", "*NODE"] and got[0][1] == [ints(1, 1)] and got[1][1],
              (rc, r2, got, out[-300:], o2[-300:]))

        print("[N-3 옮긴 절점]")
        keep = {"*NODE_THICKNESS": [ints(n, "0.%d" % n) for n in range(1, 9)], "*NODE_REFERENCE": [node(n, 7, 7, n) for n in range(1, 9)], "*NODE_THICKNESS_SET": [ints(1, "0.5")]}
        for where in ("앞", "뒤"):
            extra = "".join("%s\n%s\n" % (k, "\n".join(v)) for k, v in keep.items())
            rc, out, t = asm(deck(**({"before": extra} if where == "앞" else {"after": extra}))[0], "squeeze")
            got = dict(blocks(t))
            moved = [l for l, o in zip(got.get("*NODE", []), blocks(deck()[0])[1][1]) if l[8:56] != o[8:56]]
            check("N-3 ★squeeze — `*NODE` 의 좌표만 바뀐다(두께 · 기준 좌표 · 세트 두께 블록이 %s에)" % where, rc == 0 and moved and all(got.get(k) == v for k, v in keep.items()),
                  (rc, len(moved), {k: got.get(k) for k in keep}, out[-300:]))

        print("[N-4 cnrb2solid]")
        ex = os.path.join(REPO, "examples", "cnrb2solid")
        base = open(os.path.join(ex, "bolt_simple.k"), encoding="latin-1", newline="").read().replace("\r\n", "\n")
        cfg = open(os.path.join(ex, "basic.yaml"), encoding="utf-8").read().replace("model: bolt_simple.k", "model: in.k").replace("output: bolt_simple_solid.k", "output: o.k")
        cnrb = ints(200, 0, 1, 1, 0, 0, 0)
        assert cnrb in base                                   # 넷째 칸이 PNODE — 요소가 안 쓰는 절점이어야 지운다
        pn = 777001
        extra = {"*NODE_TRANSFORM": [ints(pn, 1)], "*NODE_THICKNESS": [ints(1, "0.5")]}
        text = base.replace(cnrb, ints(200, 0, 1, pn, 0, 0, 0)).replace("*END", "*NODE\n%s\n" % node(pn, 0, 0, 50) + "".join("%s\n%s\n" % (k, "\n".join(v)) for k, v in extra.items())
                                                                        + "*NODE_THICKNESS_SET\n%s\n*DEFINE_TRANSFORMATION\n%s\nSCALE     %s\n*END" % (ints(pn, "0.5"), ints(pn), ints("1.0", "1.0", "1.0")), 1)
        text = text.replace("*NODE_THICKNESS\n" + ints(1, "0.5"), "*NODE_THICKNESS\n%s\n%s" % (ints(1, "0.5"), ints(pn, "0.7")))
        rc, out = run("cnrb2solid", "c.yaml", in_k=text, c_yaml=cfg)
        t = open(os.path.join(d, "o.k"), errors="replace").read()
        got = blocks(t)
        rows = {k: [r for kw, L in got if kw == k for r in L] for k in ("*NODE", "*NODE_TRANSFORM", "*NODE_THICKNESS", "*NODE_THICKNESS_SET")}
        check("N-4 ★PNODE %d 의 `*NODE` 줄과 두께 줄은 지우고, 번호가 같은 변환 · 세트의 줄은 남긴다" % pn,
              rc == 0 and not any(l[:8].strip() == str(pn) for l in rows["*NODE"]) and rows["*NODE_TRANSFORM"] == [ints(pn, 1)] and rows["*NODE_THICKNESS"] == [ints(1, "0.5")]
              and rows["*NODE_THICKNESS_SET"] == [ints(pn, "0.5")], (rc, {k: v for k, v in rows.items() if k != "*NODE"}, out[-400:]))

        print("[N-5 meshfix]")
        if not os.path.exists(gmsh):
            check("N-5 gmsh 를 찾았다(dist/gmsh/gmsh 또는 KOOREMAPPER_GMSH)", False, "gmsh 가 없어 meshfix 를 검사할 수 없다 — 건너뛰지 않는다")
        else:
            # 칸 3 x 3 x 3 을 사면체 여섯씩으로 — meshfix 는 겉면을 두고 안을 다시 짠다
            n = 3
            g = lambda i, j, k: k * (n + 1) ** 2 + j * (n + 1) + i + 1
            pts = "\n".join(node(g(i, j, k), i, j, k) for k in range(n + 1) for j in range(n + 1) for i in range(n + 1))
            tets = []
            for k in range(n):
                for j in range(n):
                    for i in range(n):
                        c = [g(i + a, j + b_, k + c_) for c_ in (0, 1) for a, b_ in CORNERS]
                        tets += [[c[q] for q in t4] for t4 in ((0, 1, 2, 6), (0, 2, 3, 6), (0, 3, 7, 6), (0, 7, 4, 6), (0, 4, 5, 6), (0, 5, 1, 6))]
            els = "\n".join(ints(e + 1, 1, *(q + [q[3]] * 4), w=8) for e, q in enumerate(tets))
            text = "*KEYWORD\n*NODE_TRANSFORM\n%s\n%s\n*NODE\n%s\n*ELEMENT_SOLID\n%s\n*PART\np\n%s\n*SECTION_SOLID\n%s\n*MAT_ELASTIC\n%s\n*SET_NODE_LIST\n%s\n%s\n%s*END\n" % (
                ints(1, 1), ints(22, 1), pts, els, ints(1, 1, 1), ints(1, 10), ints(1, "7.85E-9", "210000.", "0.3"), ints(1), ints(1, 2),
                "".join("*DEFINE_TRANSFORMATION\n%s\nSCALE     %s\n" % (ints(q), ints("1.0", "1.0", "1.0")) for q in (1, 22)))
            if os.path.exists(os.path.join(d, "o.k")):
                os.remove(os.path.join(d, "o.k"))
            rc, out = run("meshfix", "c.yaml", in_k=text, c_yaml="model: in.k\noutput: o.k\npid: 1\n")
            t = open(os.path.join(d, "o.k"), errors="replace").read() if os.path.exists(os.path.join(d, "o.k")) else ""
            got = [L for kw, L in blocks(t) if kw == "*NODE_TRANSFORM"]
            check("N-5 ★meshfix — 지운 절점(1 · 22)과 번호가 같은 `*NODE_TRANSFORM` 줄이 남는다", rc == 0 and got == [[ints(1, 1), ints(22, 1)]], (rc, got, out[-500:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)

    print("\n%s — %d 항" % ("ALL PASS" if not FAILS else "FAIL %d" % len(FAILS), N[0]))
    for f in FAILS:
        print("  - " + f.replace("\n", " ⏎ "))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
