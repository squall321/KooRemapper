#!/usr/bin/env python3
# 쉼표(자유 형식)로 적은 요소 카드를 고쳐 쓰거나 읽을 때 PID · 번호가 고정폭 덱과 같은지 재는 회귀 시험(2026-12-23)
"""**쉼표 요소 카드** (2026-12-23).

왜 이 시험이 있나.

  Vol_I 19183 — 카드는 고정폭 대신 쉼표로 가른 자유 형식으로 적어도 된다(한 카드 안에서는 섞지 못한다). 그런데
    · 요소 카드를 새로 쓰는 op(hex20 · tet10 · quad8 · elform · disconnect)이 PID 를 늘 고정폭 둘째 칸으로 잘라, `1,1,1,2,7,…` 의 PID 를 5 로
      적었다(덱에 없는 파트 · rc 0)
    · 리더의 고정폭 갈래가 줄 길이만 보아, 번호가 길거나 80 칸까지 빈칸을 채운 쉼표 줄을 칸으로 잘라 다른 번호의 요소로 읽었다(rc 0)
    · matswap 의 차수 관문(F5-1)이 번들 *SECTION 의 쉼표 줄에서 ELFORM 을 못 읽어, 1차 파트에 2차 섹션을 옮겼다(rc 0)

신탁 — 같은 메시를 고정폭으로 적은 덱. 산출의 (EID → 족 · PID · 절점들)과 절점 자리가 같아야 한다(산출은 이 시험이 따로 읽는다).
  A 고쳐 쓰는 op × 한 줄 · 두 줄 꼴 × 육면체 · 사면체 · _ORTHO · 사각 셸
  B 리더 — 여덟 자리 번호 · 다섯 자리 사각 8 절점 셸 · 80 칸까지 빈칸을 채운 줄
  C matswap 번들의 *SECTION 이 쉼표여도 차수가 어긋나면 rc 1
  D *NODE · *PART 의 쉼표 줄은 같은 op 에서 고정폭과 같다(대조)

usage: test_comma_element_cards.py <KooRemapper 바이너리>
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


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:600]))


I8 = lambda *v: "".join("%8d" % x for x in v)
I10 = lambda *v: "".join("%10s" % x for x in v)
R16 = lambda *v: "".join("%16.8f" % x for x in v)
HEX, HEX2, TET, ORTHO, SHELL = 1, 2, 3, 4, 5
WIDTH = {"*NODE": [8, 16, 16, 16, 8, 8], "*PART": [10] * 8, "*SECTION": [10] * 8}


def deck(comma=(), base=0, eid0=0, pad=False, quad8=False):
    """상자(4 x 1 x 1 을 두 파트가 나눠 쓴다 · 2 x 1 x 1 둘) + 셸 판(2 x 1). comma 의 키워드 족은 쉼표 줄로 적는다. base · eid0 는 번호에 더하는 수"""
    L, nodes, eid = [], [], eid0

    def box(o, nz, nx=2):
        ids = {}
        for k, j, i in itertools.product(range(nz + 1), range(2), range(nx + 1)):
            nodes.append((10.0 * o + i, j, k))
            ids[i, j, k] = base + len(nodes)
        return ids

    def hexes(o, nx=2):
        ids = box(o, 1, nx)
        return [[ids[i + a, b, c] for c in (0, 1) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))] for i in range(nx)]

    def row(text, fam):
        """고정폭 줄을 그 족이 쉼표면 쉼표 줄로"""
        if fam not in comma:
            return text
        w = [16] * 8 if fam == "*ELEMENT" and "." in text else [8] * 12 if fam == "*ELEMENT" else WIDTH[fam]
        out, a = [], 0
        for x in w:
            if a >= len(text):
                break
            out.append(text[a:a + x].strip())
            a += x
        return ",".join(out).ljust(80 if pad else 0)

    def solid(kw, pid, conns, two, extra=()):
        nonlocal eid
        L.append(kw)
        for c in conns:
            eid += 1
            L.extend(row(x, "*ELEMENT") for x in (([I8(eid, pid), I8(*c)] if two else [I8(eid, pid, *c)]) + list(extra)))

    joined = hexes(0, 4)   # 두 파트가 면 하나를 나눠 쓴다(disconnect 의 계면)
    solid("*ELEMENT_SOLID", HEX, joined[:2], False)
    solid("*ELEMENT_SOLID", HEX2, joined[2:], True)
    solid("*ELEMENT_SOLID", TET, [[c[a], c[b], c[d], c[6]] + [c[6]] * 4 for c in hexes(2)
                                  for a, b, d in ((0, 1, 2), (0, 2, 3), (0, 3, 7), (0, 7, 4), (0, 4, 5), (0, 5, 1))], False)
    solid("*ELEMENT_SOLID_ORTHO", ORTHO, hexes(3), False, (R16(0.8, 0.6, 0.0), R16(-0.6, 0.8, 0.0)))
    ids = box(4, 0)
    L.append("*ELEMENT_SHELL")
    for i in range(2):
        eid += 1
        c = [ids[i, 0, 0], ids[i + 1, 0, 0], ids[i + 1, 1, 0], ids[i, 1, 0]]
        if quad8:
            p = [nodes[n - base - 1] for n in c]
            for a, b in ((0, 1), (1, 2), (2, 3), (3, 0)):
                nodes.append(tuple((p[a][q] + p[b][q]) / 2 for q in range(3)))
                c.append(base + len(nodes))
        L.append(row(I8(eid, SHELL, *c), "*ELEMENT"))
    for p in (HEX, HEX2, TET, ORTHO, SHELL):
        L += ["*PART", "p%d" % p, row(I10(p, p, p), "*PART")]
        L += ["*SECTION_SHELL", row(I10(p, 2), "*SECTION"), I10(*["0.1"] * 4)] if p == SHELL else ["*SECTION_SOLID", row(I10(p, 1), "*SECTION")]
        L += ["*MAT_ELASTIC", I10(p, "7.85e-9", "1000.0", "0.3")]
    return "\n".join(["*KEYWORD", "*NODE"] + [row("%8d%s" % (base + i + 1, R16(*p)), "*NODE") for i, p in enumerate(nodes)] + L) + "\n*END\n"


def ints(line):
    line = line.split("$")[0]
    if "," in line:
        return [int(x or 0) for x in line.split(",")]
    return [int(line[i:i + 8]) for i in range(0, len(line.rstrip()), 8)]


def read(path):
    """(EID → (족, PID, 절점들), 절점 → 자리)"""
    E, nodes, kw, L = {}, {}, "", [l.rstrip("\n") for l in open(path, encoding="utf-8", errors="replace") if l[:1] != "$"]
    i = 0
    while i < len(L):
        l = L[i]
        i += 1
        if l[:1] == "*":
            kw = l.split()[0]
        elif kw == "*NODE":
            v = l.split(",") if "," in l else [l[:8], l[8:24], l[24:40], l[40:56]]
            nodes[int(v[0])] = tuple(round(float(x), 5) + 0.0 for x in v[1:4])
        elif kw.startswith("*ELEMENT_SHELL"):
            v = ints(l)
            E[v[0]] = ("shell", v[1], tuple(x for x in v[2:] if x))
        elif kw.startswith("*ELEMENT_SOLID"):
            v = ints(l)
            n = v[2:]
            if not any(n):
                n, want = [], 20 if "H20" in kw else 8
                while len(n) < want or ("ORTHO" in kw and "." not in L[i]):   # _ORTHO 는 A 줄(소수점)이 나올 때까지 절점 줄이다
                    n += ints(L[i])
                    i += 1
            E[v[0]] = (kw, v[1], tuple(x for x in n if x))
            i += 2 if "ORTHO" in kw else 0
    return E, nodes


OPS = {
    "hex20": lambda p: "  - type: hex20\n    target_pid: %d\n" % p,
    "tet10": lambda p: "  - type: tet10\n    target_pid: %d\n" % p,
    "quad8": lambda p: "  - type: quad8\n    target_pid: %d\n" % p,
    "elform 23": lambda p: "  - type: elform\n    target_pid: %d\n    target_elform: 23\n" % p,
    "elform 16": lambda p: "  - type: elform\n    target_pid: %d\n    target_elform: 16\n" % p,
    "disconnect full": lambda p: "  - type: disconnect\n    target_pid: %d\n    mode: full\n" % p,
    "disconnect mefem": lambda p: "  - type: disconnect\n    target_pid: %d\n    mode: mefem\n    failure_strain: 0.1\n" % p,
    "disconnect czm": lambda p: "  - type: disconnect\n    target_pid: %d\n    mode: czm\n    failure_strain: 0.1\n" % p,
    "warpage": lambda p: "  - type: warpage\n    target_pid: %d\n    dat_file: w.dat\n    plane: xy\n    unit: mm\n    deflection_axis: +z\n    mode: deform\n" % p,
    "refine": lambda p: "  - type: refine\n    target_pid: %d\n    ratio: 2\n" % p,
}


def run(binary, d, name, text, op):
    p = os.path.join(d, name)
    os.makedirs(p)
    open(p + "/m.k", "w").write(text)
    open(p + "/w.dat", "w").write("0.0 0.1 0.3\n0.0 0.2 0.5\n0.0 0.3 0.8\n")
    open(p + "/c.yaml", "w").write("base_model: m.k\noutput: o.k\noperations:\n" + op)
    r = subprocess.run([binary, "assemble", "c.yaml"], cwd=p, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr, (read(p + "/o.k") if r.returncode == 0 and os.path.exists(p + "/o.k") else None)


def pair(binary, d, tag, fixed, comma, op):
    a, b = run(binary, d, tag + "_f", fixed, op), run(binary, d, tag + "_c", comma, op)
    if a[0] != 0:
        return False, "고정폭 덱이 rc %d — %s" % (a[0], a[1][-300:])
    if b[0] != 0:
        return False, "쉼표 덱이 rc %d — %s" % (b[0], b[1][-400:])
    if a[2] == b[2]:
        return True, ""
    x, y = a[2][0], b[2][0]
    if x == y:
        bad = [n for n in sorted(set(a[2][1]) | set(b[2][1])) if a[2][1].get(n) != b[2][1].get(n)]
        return False, "절점 %d 개의 자리가 다르다 %s" % (len(bad), [(n, a[2][1].get(n), b[2][1].get(n)) for n in bad[:2]])
    bad = [e for e in sorted(set(x) | set(y)) if x.get(e) != y.get(e)]
    return False, "%d 요소가 다르다 %s" % (len(bad), [(e, x.get(e), y.get(e)) for e in bad[:2]])


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary, d = os.path.abspath(sys.argv[1]), tempfile.mkdtemp(prefix="comma_elem_")
    try:
        print("[A] 고쳐 쓰는 op")
        fixed, comma = deck(), deck(("*ELEMENT",))
        cases = [("hex20", HEX), ("hex20", HEX2), ("elform 23", HEX), ("elform 23", ORTHO), ("elform 16", TET), ("tet10", TET), ("quad8", SHELL),
                 ("elform 23", SHELL), ("disconnect full", HEX), ("disconnect full", HEX2), ("disconnect full", ORTHO), ("disconnect full", TET),
                 ("disconnect mefem", 0), ("disconnect czm", 0), ("refine", HEX), ("refine", TET)]
        names = {0: "모든 파트", HEX: "한 줄 육면체", HEX2: "두 줄 육면체", TET: "사면체", ORTHO: "_ORTHO", SHELL: "셸"}
        for k, (op, p) in enumerate(cases):
            ok, why = pair(binary, d, "a%d" % k, fixed, comma, OPS[op](p))
            check("A %s · %s — 쉼표 덱의 (PID · 절점)이 고정폭 덱과 같다" % (op, names[p]), ok, why)

        print("[B] 리더의 고정폭 갈래")
        big = dict(base=10000000, eid0=10000000)
        for tag, kw in (("여덟 자리 번호", big), ("다섯 자리 번호의 8 절점 셸", dict(base=10000, eid0=10000, quad8=True)), ("80 칸까지 빈칸을 채운 줄", dict(pad=True))):
            f, c = deck(**{k: v for k, v in kw.items() if k != "pad"}), deck(("*ELEMENT",), **kw)
            for p, op in ((HEX, "refine"), (HEX2, "refine"), (TET, "refine"), (ORTHO, "disconnect full"), (SHELL, "warpage") if kw.get("quad8") else (SHELL, "refine")):
                ok, why = pair(binary, d, "b%d" % N[0], f, c, OPS[op](p))
                check("B %s · %s %s — 고정폭 덱과 같다" % (tag, names[p], op), ok, why)
        # `$` 뒤 글의 쉼표는 자유 형식의 표지가 아니다 — 고정폭 줄로 읽는다(붙은 여덟 자리 번호)
        f = deck(**big)
        c = re.sub(r"(?m)^( *\d{8}[ \d]{72})$", r"\1 $ a, b", f)
        ok, why = pair(binary, d, "b%d" % N[0], f, c, OPS["refine"](HEX))
        check("B 고정폭 줄 뒤 `$ a, b` 의 쉼표는 줄을 자유 형식으로 만들지 않는다", c != f and ok, why)

        print("[C] matswap 번들의 *SECTION")
        for tag, sec in (("고정폭", I10(101, 23)), ("쉼표", "101,23"), ("쉼표 · 매개변수", "&sid,23")):
            p = os.path.join(d, "c%d" % N[0])
            os.makedirs(p)
            open(p + "/m.k", "w").write(fixed)
            open(p + "/b.k", "w").write("*KEYWORD\n*PARAMETER\nI sid     101\n*PART\nb\n%s\n*SECTION_SOLID\n%s\n*MAT_ELASTIC\n%s\n*END\n"
                                        % (I10(101, 101, 101), sec, I10(101, "1.0e-9", "1000.0", "0.3")))
            open(p + "/c.yaml", "w").write("base_model: m.k\noutput: o.k\noperations:\n  - type: matswap\n    pid: %d\n    bundle: b.k\n" % HEX)
            r = subprocess.run([binary, "assemble", "c.yaml"], cwd=p, capture_output=True, text=True)
            check("C %s — 1차 파트에 ELFORM 23 번들은 rc 1 · 2차 공식이라고 말한다" % tag, r.returncode == 1 and "ELFORM(23)은 2차 공식" in r.stdout + r.stderr,
                  "rc %d %s" % (r.returncode, (r.stdout + r.stderr)[-300:]))

        print("[D] *NODE · *PART 의 쉼표 줄(대조)")
        for fam in ("*NODE", "*PART"):
            for op, p in (("hex20", HEX), ("disconnect full", ORTHO), ("refine", TET)):
                ok, why = pair(binary, d, "d%d" % N[0], fixed, deck((fam,)), OPS[op](p))
                check("D %s 쉼표 · %s — 고정폭 덱과 같다" % (fam, op), ok, why)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%d 항 · 실패 %d" % (N[0], len(FAILS)))
    for f in FAILS:
        print("  FAIL", f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
