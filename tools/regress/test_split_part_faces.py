#!/usr/bin/env python3
# 요소가 주 덱과 인클루드에 나뉜 파트에서 load · boundary · rbe 가 한 파일 덱과 같은 면 · 절점을 고르는지 잰다
"""**나뉜 파트의 면 고르기** (2026-12-23).

왜 이 시험이 있나.

  한 파트의 요소를 주 덱과 인클루드 파일에 나눠 적은 덱에서 load · boundary · rbe 는 주 덱의 요소만 보고 겉면을 셌다. 인클루드 쪽 겉면은 빠지고, 두 파일의
  경계에 있는 몸 안의 면이 겉면으로 뽑혔다. rc 0 이었다 — 총 힘 8 을 넓이 8 에 걸라는 덱이 넓이 4 에 두 배 압력을 걸었다. 카드만 더하는 단계라
  인클루드의 요소도 읽어 고른다(flatten_includes 없이도 한 파일 덱과 같다).

  신탁은 나누지 않은 한 파일 덱이다.

usage: test_split_part_faces.py <KooRemapper 바이너리>
"""
import itertools
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]
TETS = ((0, 1, 2, 6), (0, 2, 3, 6), (0, 3, 7, 6), (0, 7, 4, 6), (0, 4, 5, 6), (0, 5, 1, 6))
MIDS = ((0, 1), (1, 2), (2, 0), (1, 3), (2, 3), (0, 3))


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:600]))


class Deck:
    """4 x 1 x 2 칸 막대(파트 1) — 칸 x < 2 는 앞쪽, 나머지는 뒤쪽. 파트 2 는 떨어진 칸 하나. quad8 은 4 x 2 칸 판(8 절점 셸)"""

    def __init__(self, kind="hex"):
        self.id, self.xyz, self.el = {}, [], []          # el — (EID, PID, 절점, 뒤쪽인가)
        self.kind, self.kw = kind, "*ELEMENT_SHELL" if kind == "quad8" else "*ELEMENT_SOLID"
        e = 0
        if kind == "quad8":
            for y, x in list(itertools.product(range(2), range(4))) + [(0, 9)]:
                e += 1
                q = [(float(x + a), float(y + b), 0.0) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]
                c = [self.node(v) for v in q] + [self.node(tuple((s + u) / 2 for s, u in zip(q[i], q[(i + 1) % 4]))) for i in range(4)]
                self.el.append((e if x < 9 else 900, 1 if x < 9 else 2, c, 2 <= x < 9))
            return
        for z, y, x in itertools.product(range(2), range(1), range(4)):
            q = [(float(x + a), float(y + b), float(z + c)) for c in (0, 1) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]
            for t in TETS if kind == "tet10" else (range(8),):
                e += 1
                p = [q[i] for i in t]
                c = [self.node(v) for v in p]
                if kind == "tet10":
                    c += [self.node(tuple((s + u) / 2 for s, u in zip(p[a], p[b]))) for a, b in MIDS]
                self.el.append((e, 1, c, x >= 2))
        self.el.append((900, 2, [self.node((float(a) + 9, float(b), float(c))) for c in (0, 1) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))], False))

    def node(self, p):
        if p not in self.id:
            self.id[p] = len(self.id) + 1
            self.xyz.append(p)
        return self.id[p]

    def nodes(self, keep, w=8):
        f = 20 if w == 20 else 16
        return ["%*d" % (w, n) + "".join("%*.8f" % (f, v) for v in p) for p, n in sorted(self.id.items(), key=lambda t: t[1]) if keep(n)]

    def elems(self, rows, w=8):
        o = []
        for e, p, c, _ in rows:
            row = lambda v: "".join("%*d" % (w, x) for x in v)
            o += [row([e, p]), row(c)] if self.kind == "tet10" else [row([e, p] + c)]
        return o

    def text(self, main, tail=()):
        o = ["*KEYWORD", "*NODE"] + main
        for p in (1, 2):
            sec = ["*SECTION_SHELL", "%10d%10d" % (p, 23), "%10.3f" % 1.0] if self.kind == "quad8" else ["*SECTION_SOLID", "%10d%10d" % (p, 16 if self.kind == "tet10" else 1)]
            o += ["*PART", "part %d" % p, "%10d%10d%10d" % (p, p, p)] + sec + ["*MAT_ELASTIC", "%10d%10s%10s%10s" % (p, "7.85e-9", "2.1e5", "0.3")]
        return "\n".join(o + list(tail) + ["*END"]) + "\n"

    def one(self):
        return self.text(self.nodes(lambda n: True) + [self.kw] + self.elems(self.el))

    def split(self, own=False, w=8, name="i.k", swap=lambda r: r):
        """(주 덱, 인클루드) — own 이면 뒤쪽 요소만 쓰는 절점도 인클루드에 둔다"""
        back = [r for r in self.el if r[3]]
        front = [r for r in self.el if not r[3]]
        here = {n for r in front for n in r[2]}
        keep = (lambda n: n in here) if own else (lambda n: True)
        inc = ["*KEYWORD"] if w == 8 else []
        if own:
            inc += ["*NODE"] + self.nodes(lambda n: n not in here, w)
        inc += [self.kw] + self.elems([swap(r) for r in back], w) + ["*END"]
        return self.text(self.nodes(keep) + [self.kw] + self.elems(front), ["*INCLUDE" + (" +" if w == 20 else ""), name]), "\n".join(inc) + "\n"


def sets(path):
    """산출의 세트 — 세그먼트는 절점 묶음, 절점 세트는 절점의 집합 · 하중 카드의 배율 · 새 절점의 자리"""
    if not os.path.exists(path):
        return None
    out, kw, k = {"seg": set(), "node": set(), "sf": None, "xyz": {}}, "", 0
    for l in open(path):
        l = l.rstrip("\n")
        if l[:1] == "*":
            kw, k = l.split()[0], 0
        elif l[:1] != "$" and l.strip():
            k += 1
            if kw.startswith("*SET_SEGMENT") and k > 2:
                out["seg"].add(frozenset(int(l[i:i + 10]) for i in range(0, 40, 10)) - {0})
            elif kw.startswith("*SET_NODE") and k > 2:
                out["node"] |= {int(x) for x in l.split()} - {0}
            elif kw == "*LOAD_SEGMENT_SET" and k == 1:
                out["sf"] = float(l[20:30])
            elif kw == "*NODE":
                out["xyz"][int(l[:8])] = tuple(round(float(l[8 + 16 * i:24 + 16 * i]), 6) for i in range(3))
    return out


OPS = {"load": "loads:\n  - part: %s\n    mode: force\n    value: 8.0\n    direction: [%s]\n",
       "boundary": "boundaries:\n  - part: %s\n    dof: fixed\n    direction: [%s]\n",
       "rbe": "rbe:\n  - part: %s\n    type: rbe2\n    mode: spider\n    select: direction\n    direction: [%s]\n"}
SAID = "나뉘어 있어 둘을 모아 겉면을 정했다"


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="spf_")
    o = os.path.join(d, "o.k")

    def run(op, deck, inc, part="1", way="0, 0, 1", chain=False, head=""):
        for f in ("i.k", "o.k"):
            if os.path.exists(os.path.join(d, f)):
                os.remove(os.path.join(d, f))
        open(os.path.join(d, "m.k"), "w").write(deck)
        if inc is not None:
            open(os.path.join(d, "i.k"), "w").write(inc)
        body = OPS[op] % (part, way)
        if chain:
            y = "base_model: m.k\noutput: o.k\n%soperations:\n  - type: %s\n" % (head, op) + "".join("    " + l + "\n" for l in body.splitlines())
        else:
            y = "model: m.k\noutput: o.k\n" + head + body
        open(os.path.join(d, "c.yaml"), "w").write(y)
        p = subprocess.run([b, "assemble" if chain else op, "c.yaml"], capture_output=True, text=True, timeout=300, cwd=d, encoding="utf-8", errors="replace")
        return p.returncode, p.stdout + p.stderr, sets(o)

    try:
        for kind in ("hex", "tet10", "quad8"):
            D = Deck(kind)
            for op, way in itertools.product(OPS, ("0, 0, 1",) if kind == "quad8" else ("0, 0, 1", "1, 0, 0")):
                want = run(op, D.one(), None, way=way)
                for name, own, chain in (("절점은 주 덱", False, False), ("뒤쪽 절점도 인클루드", True, False), ("assemble", False, True)):
                    main_k, inc = D.split(own)
                    rc, out, got = run(op, main_k, inc, way=way, chain=chain)
                    same = got and want[2] and all(got[k] == want[2][k] for k in ("seg", "node", "sf"))
                    if op == "rbe" and same:                      # 새 중심 절점의 자리도
                        new = max(want[2]["xyz"])
                        same = got["xyz"].get(new) == want[2]["xyz"][new]
                    check("A %s · %s · 방향 (%s) · %s — 한 파일 덱과 같은 면 · 절점 · 배율 · 나뉜 것을 말한다" % (kind, op, way, name), want[0] == rc == 0 and bool(same) and SAID in out,
                          (rc, want[2] and (len(want[2]["seg"]), len(want[2]["node"]), want[2]["sf"]), got and (len(got["seg"]), len(got["node"]), got["sf"]), out[-300:]))

        D = Deck()
        print("[B 읽지 못하는 자리는 멈춘다]")
        main_k, inc = D.split(swap=lambda r: (r[0] - 2, r[1], r[2], r[3]))          # 뒤쪽 번호 3 4 7 8 → 1 2 5 6
        for op in OPS:
            rc, out, got = run(op, main_k, inc)
            check("B %s — 두 파일의 요소 번호가 겹치면 rc 1 · 산출 없음 · 번호를 말한다" % op, rc == 1 and got is None and "요소 번호 1 이 둘 다에 있다" in out, (rc, out[-300:]))
        main_k, inc = D.split(swap=lambda r: (r[0], r[1], [777] + r[2][1:], r[3]))
        rc, out, got = run("load", main_k, inc)
        check("B 인클루드 요소의 절점이 어디에도 없으면 rc 1 · 산출 없음 · 절점을 말한다", rc == 1 and got is None and "절점 777 을 찾지 못했다" in out, (rc, out[-300:]))
        main_k, inc = D.split()
        rc, out, got = run("load", main_k, inc.replace("*KEYWORD", "*KEYWORD LONG=Y"))
        check("B 폭이 다른 파일이면 rc 1 · 산출 없음", rc == 1 and got is None, (rc, out[-300:]))
        main_k, inc = D.split(own=True)
        dup = D.nodes(lambda n: n == D.id[2.0, 0.0, 0.0])[0]                         # 경계 면의 절점 — 앞 · 뒤 요소가 다 쓴다
        rc, out, got = run("load", main_k, inc.replace("*ELEMENT_SOLID", dup + "\n*ELEMENT_SOLID"))
        check("B 인클루드 요소의 절점이 두 파일에 다 정의돼 있으면 rc 1", rc == 1 and got is None and "둘 다 정의돼 있다" in out, (rc, out[-300:]))
        far = D.nodes(lambda n: n == D.id[4.0, 0.0, 0.0])[0]                         # 뒤쪽 요소만 쓰는 절점 — 주 덱에는 낱 절점으로 있다
        rc, out, got = run("load", main_k.replace("*ELEMENT_SOLID", far + "\n*ELEMENT_SOLID"), inc)
        check("B 그 절점을 주 덱의 요소가 쓰지 않아도 rc 1", rc == 1 and got is None and "둘 다 정의돼 있다" in out, (rc, out[-300:]))
        T = Deck("tet10")
        main_k, inc = T.split(swap=lambda r: (r[0], r[1], r[2][:7] + [r[2][9], r[2][7], r[2][8]], r[3]))   # 뒤쪽만 옛 차례(N8 = 1-4 …)
        for op in ("boundary", "rbe"):
            rc, out, got = run(op, main_k, inc)
            check("B %s — 인클루드 쪽 10 절점 사면체가 옛 차례면 rc 1 · 산출 없음" % op, rc == 1 and got is None and "중간절점" in out, (rc, out[-300:]))

        print("[C 예전 그대로인 것]")
        want = run("load", D.one(), None, part="2")
        main_k, inc = D.split()
        rc, out, got = run("load", main_k, inc, part="2")
        check("C 나뉘지 않은 파트는 주 덱만 본다 — 말하지 않는다 · 같은 면", rc == 0 and got["seg"] == want[2]["seg"] and SAID not in out, (rc, out[-300:]))
        whole = [r for r in D.el if r[1] == 1]
        main_k = D.text(D.nodes(lambda n: True) + ["*ELEMENT_SOLID"] + D.elems([r for r in D.el if r[1] == 2]), ["*INCLUDE", "i.k"])
        rc, out, got = run("load", main_k, "*KEYWORD\n*ELEMENT_SOLID\n" + "\n".join(D.elems(whole)) + "\n*END\n")
        check("C 요소가 인클루드에만 있는 파트는 rc 1 그대로 — flatten_includes 를 말한다", rc == 1 and got is None and "flatten_includes" in out, (rc, out[-300:]))
        want = run("load", D.one(), None)
        main_k, inc = D.split()
        rc, out, got = run("load", main_k, inc, head="flatten_includes: true\n")
        check("C flatten_includes: true 로 펼쳐도 같은 답이다", rc == 0 and got["seg"] == want[2]["seg"] and got["sf"] == want[2]["sf"], (rc, out[-300:]))
        rc, out, got = run("load", main_k, inc, part="part 1")
        check("C 이름으로 고른 파트도 같다", rc == 0 and got["seg"] == want[2]["seg"], (rc, out[-300:]))
        main_k, inc = D.split(own=True, w=20)
        rc, out, got = run("load", main_k, inc)
        check("C `*INCLUDE +` 로 끌어온 20 칸 파일도 같다", rc == 0 and got["seg"] == want[2]["seg"], (rc, out[-300:]))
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
