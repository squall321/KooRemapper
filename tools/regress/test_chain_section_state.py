#!/usr/bin/env python3
# 한 assemble 에서 matswap · elform 이 바꾼 섹션(ELFORM · 두께)과 재질을 뒤 단계가 두 걸음처럼 읽는지 재는 회귀 시험(2026-12-23)
"""**섹션 · 재질을 바꾸는 단계 뒤의 단계** (2026-12-23).

왜 이 시험이 있나.

  ELFORM 은 요소 카드의 줄 수도 정하므로 단계 끝마다 덱 줄에 적지 못하고, 단계들이 저마다 찾아 읽었다.
    · matswap 이 옮긴 새 섹션을 뒤의 elform · hex20 · tet10 · quad8 · restack · warpage prestress 가 몰랐다 — elform 은 아무것도 바꾸지 않고, 2차 요소가
      1차 ELFORM 으로 나가고, 새 층은 ELFORM 1, 셸 응력은 옛 두께로 셌다(모두 rc 0)
    · elform 이 바꾼 ELFORM 을 뒤의 restack(새 층의 ELFORM) · warpage prestress(적분점 수)가 몰랐다(rc 0)
    · 앞 단계가 지은 섹션 사본을 나눠 쓰는 파트 하나만 다시 바꾸면 남은 파트까지 바뀌었고, 셸 사본은 두께를 못 찾았다
신탁 — 같은 일을 걸음마다(앞 산출을 다음 base_model 로)로 한 덱. 파트마다 섹션(키워드 · ELFORM · 두께) · 재질 카드 · 요소의 족과 수, 요소마다의
*INITIAL_STRESS 카드가 같다. 고른 칸은 값으로도 본다(두 길이 함께 틀리는 것을 막는다).
  A matswap 뒤 — elform · hex20 · tet10 · quad8 · restack(ELFORM · 강체인지) · warpage prestress · squeeze(응력) · disconnect full · matswap 한 번 더
  B elform 뒤 — restack · warpage prestress · matswap
  C 섹션을 나눠 쓰는 세 파트 — elform(1 · 2) 뒤 elform(1) · 셸의 elform 뒤 warpage prestress · formstrain
  D 인클루드에만 있는 섹션의 ELFORM — restack · warpage prestress

usage: test_chain_section_state.py <KooRemapper 바이너리>
"""
import collections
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
        FAILS.append("%s   %s" % (name, str(detail).strip()[:700]))


I8 = lambda *v: "".join("%8d" % x for x in v)
I10 = lambda *v: "".join("%10s" % x for x in v)
HEX, HEX2, HEX3, TET, SH, SH2 = 1, 2, 3, 4, 5, 6


def deck(share=False):
    """떨어진 4 x 4 판 — 육면체 셋(두께 방향 한 층) · 사면체 하나 · 셸 둘. share 면 육면체 셋이 SECID 1, 셸 둘이 SECID 5 를 나눠 쓴다"""
    nodes, L, eid = [], [], 0

    def box(o, nz):
        ids = {}
        for k, j, i in itertools.product(range(nz + 1), range(5), range(5)):
            nodes.append((10.0 * o + i, float(j), 0.5 * k))
            ids[i, j, k] = len(nodes)
        return ids

    for pid in (HEX, HEX2, HEX3, TET):
        ids = box(pid, 2 if pid == HEX3 else 1)
        L.append("*ELEMENT_SOLID")
        for i, j, k in itertools.product(range(4), range(4), range(2 if pid == HEX3 else 1)):
            c = [ids[i + a, j + b, k + z] for z in (0, 1) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]
            for t in ([c] if pid != TET else [[c[a], c[b], c[d], c[6]] + [c[6]] * 4 for a, b, d in ((0, 1, 2), (0, 2, 3), (0, 3, 7), (0, 7, 4), (0, 4, 5), (0, 5, 1))]):
                eid += 1
                L.append(I8(eid, pid, *t))
    for pid in (SH, SH2):
        ids = box(pid, 0)
        L.append("*ELEMENT_SHELL")
        for i, j in itertools.product(range(4), range(4)):
            eid += 1
            L.append(I8(eid, pid, ids[i, j, 0], ids[i + 1, j, 0], ids[i + 1, j + 1, 0], ids[i, j + 1, 0]))
    sec = {p: (HEX if p in (HEX2, HEX3) else SH if p == SH2 else p) if share else p for p in range(1, 7)}
    for p in range(1, 7):
        L += ["*PART", "p%d" % p, I10(p, sec[p], p), "*MAT_ELASTIC", I10(p, "7.85e-9", "%d.0" % (1000 * p), "0.3")]
        if sec[p] == p:
            L += ["*SECTION_SHELL", I10(p, 2, "1.0", 3), I10(*["0.2"] * 4)] if p in (SH, SH2) else ["*SECTION_SOLID", I10(p, 1)]
    return "\n".join(["*KEYWORD", "*NODE"] + ["%8d%16.8f%16.8f%16.8f" % ((i + 1,) + p) for i, p in enumerate(nodes)] + L) + "\n*END\n"


def bundle(elform, e, shell=False):
    sec = "*SECTION_SHELL\n   &SECID1%10d       1.0         3\n       0.4       0.4       0.4       0.4\n" % elform if shell else "*SECTION_SOLID\n   &SECID1%10d\n" % elform
    return ("*PARAMETER\nI MID1             1I SECID1           1\nI PID1             1\n*MAT_ELASTIC\n     &MID1 7.850E-09%10.1f       0.3\n" % e + sec
            + "*PART\nnew\n     &PID1   &SECID1     &MID1\n*END\n")


MAT = "        material_card: |\n          *MAT_ELASTIC\n               @MID@  7.85E-09    210000       0.3\n"
swap = lambda p, b: "  - type: matswap\n    pid: %d\n    bundle: %s.k\n" % (p, b)
elform = lambda p, e: "  - type: elform\n    target_pids: %s\n    target_elform: %d\n" % (list(p) if isinstance(p, tuple) else [p], e)
up = lambda op, p: "  - type: %s\n    target_pid: %d\n" % (op, p)
full = lambda p: "  - type: disconnect\n    target_pid: %d\n    mode: full\n" % p
restack = lambda p, t="solid": "  - type: restack\n    target_pid: %d\n    direction: z\n    element_type: %s\n    pid_refs: warn\n    layers:\n" % (p, t) + ("      - thickness: 0.25\n" + MAT) * 2
warp = lambda p, m="prestress": "  - type: warpage\n    target_pid: %d\n    dat_file: w.dat\n    plane: xy\n    unit: mm\n    deflection_axis: +z\n    mode: %s\n" % (p, m)
squeeze = lambda p: "  - type: squeeze\n    target_pid: %d\n    eps_x: 0.05\n    eps_y: -0.02\n    eps_z: 0.1\n" % p
FORM = "  - type: formstrain\n    min_curvature: 0.0001\n"


def cards(path):
    kw, out = "", []
    for l in open(path, encoding="utf-8", errors="replace"):
        l = l.rstrip("\n")
        if l[:1] == "*":
            kw = l.split()[0].upper()
            out.append((kw, []))
        elif l[:1] != "$" and out and l.strip():
            out[-1][1].append(l)
    return out


def meaning(d, base):
    """파트마다 (섹션 키워드 · ELFORM · 두께, 재질 카드, 요소의 족별 수) · 요소(족 · PID · 절점 자리)마다의 *INITIAL_STRESS 카드. 번호는 견주지 않는다"""
    blocks = cards(os.path.join(d, base + ".k"))
    if os.path.exists(os.path.join(d, base + ".dynain")):
        blocks += [b for b in cards(os.path.join(d, base + ".dynain")) if b[0].startswith("*INITIAL_STRESS")]
    nodes, parts, secs, mats, el = {}, {}, {}, {}, {}
    n = lambda l, k, w=10: l[k * w:(k + 1) * w].strip()
    for kw, L in blocks:
        t = 1 if kw.endswith("_TITLE") else 0
        if kw == "*NODE":
            for l in L:
                nodes[int(l[:8])] = tuple(round(float(l[a:a + 16]), 4) + 0.0 for a in (8, 24, 40))
        elif kw == "*PART":
            for i in range(0, len(L) - 1, 2):
                parts[int(n(L[i + 1], 0))] = (n(L[i + 1], 1), n(L[i + 1], 2))
        elif kw.startswith("*SECTION_"):
            secs.setdefault(n(L[t], 0), []).append((kw[:-6] if t else kw, n(L[t], 1), " ".join(L[t + 1].split()) if "SHELL" in kw else ""))
        elif kw.startswith("*MAT_"):
            mats[n(L[t], 0)] = (kw[:-6] if t else kw, " ".join(L[t][10:].split()))
        elif kw.startswith("*ELEMENT_"):
            two = "SOLID" in kw and all(len(l.rstrip()) <= 16 for l in L[::2]) or "TET4TOTET10" in kw or "H20" in kw
            i = 0
            while i < len(L):
                v = [int(L[i][a:a + 8]) for a in range(0, len(L[i].rstrip()), 8)]
                i += 1
                c = v[2:]
                while two and i < len(L) and len(c) < (20 if "H20" in kw or len(c) == 10 and L[i].strip() and len(L[i].split()) == 10 else 10):
                    c += [int(L[i][a:a + 8]) for a in range(0, len(L[i].rstrip()), 8)]
                    i += 1
                el[v[0]] = (kw, v[1], tuple(x for x in c if x))
    out = {}
    count = collections.Counter((pid, kw, len(set(c))) for kw, pid, c in el.values())
    for pid, (s, m) in parts.items():
        out["PID %d" % pid] = (secs.get(s, "섹션 없음"), mats.get(m, "재질 없음"), sorted((k[1], k[2], v) for k, v in count.items() if k[0] == pid))
    miss = sum(1 for _, _, c in el.values() for x in c if x not in nodes)
    out["없는 절점"] = miss
    out["안 쓰는 섹션"] = sorted(s for s in secs if s not in {p[0] for p in parts.values()})
    stress = collections.Counter()
    for kw, L in blocks:
        if not kw.startswith("*INITIAL_STRESS"):
            continue
        i = 0
        while i < len(L):
            head = L[i].split()
            m = int(head[1]) * (int(head[2]) if "SHELL" in kw else 1)
            i += 1
            pts = []
            for _ in range(m):
                pts.append(tuple(round(float(L[i][a:a + 10]), 3) + 0.0 for a in range(0, len(L[i].rstrip()), 10)))
                i += 1
            e = el[int(head[0])]
            stress[(e[1], len(pts), max(abs(x) for q in pts for x in q[-7:]))] += 1
    out["응력(PID · 적분점 수 · 가장 큰 값)"] = sorted(stress.items())
    return out


def run(binary, d, base, out, ops):
    head = "material:\n  E: 210000.0\n  nu: 0.3\n" if any("mode: prestress" in o for o in ops) else ""   # warpage 는 맨 위 material 로만 센다
    open(os.path.join(d, out + ".yaml"), "w").write("base_model: %s\noutput: %s.k\n%soperations:\n%s" % (base, out, head, "".join(ops)))
    r = subprocess.run([binary, "assemble", out + ".yaml"], cwd=d, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def chain(binary, root, tag, text, ops):
    """(한 번에의 뜻, 다른 점 글)"""
    d = os.path.join(root, tag)
    os.makedirs(d)
    open(d + "/m.k", "w").write(text)
    open(d + "/w.dat", "w").write("\n".join(" ".join("%.3f" % (0.05 * (i - 2) ** 2 + 0.02 * j) for i in range(5)) for j in range(5)) + "\n")
    for name, b in (("b13", bundle(13, 5000.0)), ("b2", bundle(2, 7000.0)), ("bT", bundle(13, 9000.0)), ("bS", bundle(16, 6000.0, True)), ("bM", bundle(-1, 8000.0))):
        open(os.path.join(d, name + ".k"), "w").write(b)
    rc, log = run(binary, d, "m.k", "one", ops)
    base, rs = "m.k", 0
    for i, op in enumerate(ops):
        rs, slog = run(binary, d, base, "s%d" % i, [op])
        if rs != 0:
            return {}, "걸음 %d 이 rc %d — %s" % (i + 1, rs, slog[-300:])
        base = "s%d.k" % i
    if rc != 0:
        return {}, "한 번에 rc %d — %s" % (rc, log[-300:])
    a, b = meaning(d, "one"), meaning(d, base[:-2])
    return a, " · ".join("%s: 한 번에 %s / 두 걸음 %s" % (k, a.get(k), b.get(k)) for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k))


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary, d = os.path.abspath(sys.argv[1]), tempfile.mkdtemp(prefix="chain_section_")
    apart, share = deck(), deck(True)
    ef = lambda m, p: m.get("PID %d" % p, ([("", "", "")],))[0][0][1]
    newparts = lambda m: [v[0][0][1] for k, v in sorted(m.items()) if k.startswith("PID ") and int(k[4:]) > 6]
    points = lambda m: sorted({k[1] for k, _ in m.get("응력(PID · 적분점 수 · 가장 큰 값)", [])})
    top = lambda m: max([k[2] for k, _ in m.get("응력(PID · 적분점 수 · 가장 큰 값)", [])] or [0.0])
    try:
        CASES = [
            ("A matswap(ELFORM 2) → elform 1", apart, [swap(HEX, "b2"), elform(HEX, 1)], lambda m: ef(m, HEX) == "1"),
            ("A matswap(ELFORM 2) → elform 2", apart, [swap(HEX, "b2"), elform(HEX, 2)], lambda m: ef(m, HEX) == "2"),
            ("A matswap → elform 23", apart, [swap(HEX, "b13"), elform(HEX, 23)], lambda m: ef(m, HEX) == "23"),
            ("A matswap → hex20", apart, [swap(HEX, "b13"), up("hex20", HEX)], lambda m: ef(m, HEX) == "23"),
            ("A matswap(ELFORM 13) → tet10", apart, [swap(TET, "bT"), up("tet10", TET)], lambda m: ef(m, TET) in ("16", "17")),
            ("A matswap(ELFORM 13) → restack", apart, [swap(HEX, "b13"), restack(HEX)], lambda m: newparts(m) and set(newparts(m)) == {"13"}),
            ("A matswap(ELFORM -1) → restack", apart, [swap(HEX, "bM"), restack(HEX)], None),
            ("A matswap(ELFORM 2) → warpage prestress", apart, [swap(HEX, "b2"), warp(HEX)], lambda m: points(m) == [8]),
            ("A matswap(ELFORM 13) → disconnect full", apart, [swap(HEX, "b13"), full(HEX)], None),
            ("A matswap → matswap", apart, [swap(HEX, "b13"), swap(HEX, "b2")], lambda m: ef(m, HEX) == "2"),
            ("A matswap → matswap → restack", apart, [swap(HEX, "b13"), swap(HEX, "b2"), restack(HEX)], lambda m: set(newparts(m)) == {"2"}),
            ("A 셸 matswap(ELFORM 16 · 두께 0.4) → warpage prestress", apart, [swap(SH, "bS"), warp(SH)], None),
            ("A 셸 matswap(ELFORM 16 · 두께 0.4) → quad8", apart, [swap(SH, "bS"), up("quad8", SH)], lambda m: ef(m, SH) == "23"),
            ("A 셸 matswap(두께 0.4) → warpage deform → formstrain", apart, [swap(SH, "bS"), warp(SH, "deform"), FORM], None),
            ("B elform 2 → restack", apart, [elform(HEX, 2), restack(HEX)], lambda m: newparts(m) and set(newparts(m)) == {"2"}),
            ("B 나눠 쓰는 섹션의 elform 2 → restack", share, [elform(HEX, 2), restack(HEX)], lambda m: newparts(m) and set(newparts(m)) == {"2"} and ef(m, HEX2) == "1"),
            ("B 셸 층 restack — 솔리드의 ELFORM 은 물려주지 않는다", apart, [elform(HEX, 2), restack(HEX, "shell")], None),
            ("B elform 2 → warpage prestress", apart, [elform(HEX, 2), warp(HEX)], lambda m: points(m) == [8]),
            ("B 두 층 파트 elform 2 → warpage prestress", apart, [elform(HEX3, 2), warp(HEX3)], None),
            ("B elform -1 → warpage prestress", apart, [elform(HEX, -1), warp(HEX)], lambda m: points(m) == [8]),
            ("B elform 2 → matswap(ELFORM 13)", apart, [elform(HEX, 2), swap(HEX, "b13")], lambda m: ef(m, HEX) == "13"),
            ("B 나눠 쓰는 섹션의 elform 2 → matswap(ELFORM 13)", share, [elform(HEX, 2), swap(HEX, "b13")], lambda m: ef(m, HEX) == "13" and ef(m, HEX2) == "1"),
            ("C elform(1 · 2) 2 → elform(1) 1", share, [elform((1, 2), 2), elform(1, 1)], lambda m: [ef(m, p) for p in (1, 2, 3)] == ["1", "2", "1"]),
            ("C elform(1 · 2) 2 → elform(1) -1 → elform(2) 1", share, [elform((1, 2), 2), elform(1, -1), elform(2, 1)], lambda m: [ef(m, p) for p in (1, 2, 3)] == ["-1", "1", "1"]),
            ("C elform(1 · 2) 2 → matswap(1)", share, [elform((1, 2), 2), swap(1, "b13")], lambda m: [ef(m, p) for p in (1, 2, 3)] == ["13", "2", "1"]),
            ("C 셸 elform 16 → warpage prestress", share, [elform(SH, 16), warp(SH)], lambda m: ef(m, SH) == "16" and top(m) > 0),
            ("C 셸 elform 16 → warpage deform → formstrain", share, [elform(SH, 16), warp(SH, "deform"), FORM], lambda m: ef(m, SH) == "16"),
        ]
        for k, (name, text, ops, want) in enumerate(CASES):
            m, why = chain(binary, d, "c%d" % k, text, ops)
            check("%s — 두 걸음과 같다" % name, not why, why)
            if want:
                check("%s — 값" % name, bool(m) and want(m), "" if not m else "%s" % {q: v for q, v in m.items() if q.startswith("응력") or q.startswith("PID")})
        # 강체인지는 지금 재질로 본다 — PID 1 · 2 가 재질을 나눠 써 matswap 이 PID 1 에 새 MID 를 준다
        both = apart.replace(I10(HEX2, HEX2, HEX2), I10(HEX2, HEX2, HEX))
        root = os.path.join(d, "r")
        os.makedirs(root)
        open(root + "/m.k", "w").write(both)
        open(root + "/bR.k", "w").write(bundle(1, 7000.0).replace("*MAT_ELASTIC", "*MAT_RIGID").replace("*SECTION", "%s\n%s\n*SECTION" % (I10("0.0", 0, 0), I10("0.0")), 1))
        rc, log = run(binary, root, "m.k", "one", [swap(HEX, "bR"), restack(HEX)])
        check("A matswap(강체 재질) → restack — 강체라고 멈춘다", rc == 1 and "강체 파트" in log, "rc %d %s" % (rc, log[-300:]))
        rigid = both.replace("*MAT_ELASTIC\n" + I10(HEX, "7.85e-9", "1000.0", "0.3"), "*MAT_RIGID\n" + I10(HEX, "7.85e-9", "1000.0", "0.3") + "\n%s\n%s" % (I10("0.0", 0, 0), I10("0.0")))
        m, why = chain(binary, d, "r2", rigid, [swap(HEX, "b2"), restack(HEX)])
        check("A 강체 파트 → matswap(탄성) → restack — 두 걸음과 같다", rigid != both and not why and newparts(m), why)
        # 재질 — 바꾼 재질(E 7000)로 응력을 센다: 옛 재질(E 1000)의 일곱 배
        a, _ = chain(binary, d, "m0", apart, [squeeze(HEX)])
        b, why = chain(binary, d, "m1", apart, [swap(HEX, "b2"), squeeze(HEX)])
        check("A matswap → squeeze — 두 걸음과 같다", not why, why)
        check("A matswap → squeeze 의 응력은 새 재질의 E 로 센다(일곱 배)", top(a) > 0 and abs(top(b) / top(a) - 7.0) < 0.01, "%s / %s" % (top(b), top(a)))
        # 인클루드에만 있는 섹션 — 주 덱에 적은 것과 같다
        one = "*SECTION_SOLID\n%s\n" % I10(HEX, 1)
        two = one.replace(I10(HEX, 1), I10(HEX, 2))
        for name, op in (("restack 의 새 층", restack(HEX)), ("warpage prestress 의 적분점", warp(HEX))):
            root = os.path.join(d, "i" + name[:2])
            os.makedirs(root)
            open(root + "/s.k", "w").write("*KEYWORD\n" + two + "*END\n")
            open(root + "/w.dat", "w").write("0.0 0.1 0.3\n0.0 0.2 0.5\n0.0 0.3 0.8\n")
            open(root + "/a.k", "w").write(apart.replace(one, two))
            open(root + "/b.k", "w").write(apart.replace(one, "*INCLUDE\ns.k\n"))
            ra, rb = run(binary, root, "a.k", "oa", [op]), run(binary, root, "b.k", "ob", [op])
            ma, mb = (meaning(root, "oa"), meaning(root, "ob")) if ra[0] == rb[0] == 0 else ({}, {1: 1})
            same = [k for k in ma if k not in ("PID %d" % HEX, "안 쓰는 섹션") and ma[k] != mb.get(k)] if ma else ["rc %d · %d" % (ra[0], rb[0])]
            check("D 인클루드에만 있는 섹션의 ELFORM 2 · %s — 주 덱에 적은 것과 같다" % name, not same, "%s %s" % (same, [(ma.get(k), mb.get(k)) for k in same]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%d 항 · 실패 %d" % (N[0], len(FAILS)))
    for f in FAILS:
        print("  FAIL", f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
