#!/usr/bin/env python3
# merge 가 기둥으로 합칠 수 없는 요소를 뒤집힌 육면체로 내지 않고 pids 에 든 두께 셸을 빼지 않는지 단독 · assemble 두 길로 잰다
"""**merge 의 요소 꼴** (2026-12-23).

왜 이 시험이 있나.

  merge 는 요소마다 쌓는 방향으로 마주 보는 두 면을 골라 기둥을 세우고 맨 아래 면과 맨 위 면을 이어 육면체 하나로 만든다. 사면체 · 피라미드 ·
  누운 쐐기에는 그런 두 면이 없는데도 그대로 이어 **뒤집힌 육면체**를 rc 0 으로 냈고(사용자 덱의 사면체 두 파트 — 1588 요소 가운데 484 개가
  음수, 부피는 4 분의 1), 기둥에 안 든 요소는 옛 파트에 말없이 남았다. 단독 merge 는 `*ELEMENT_SOLID` 만 읽어 `pids` 에 든 두께 셸 파트를
  말없이 뺐다 — assemble 의 merge 는 합친다.

  A 합칠 수 있는 꼴(육면체 · 두께 셸 · 선 쐐기) — 두 길이 같은 요소 수 · 부피가 그대로 · 음수 없음 · 옛 파트가 빈다 · 같은 재질
  B 못 합치는 꼴 — 두 길 다 rc 1 · 산출 없음 · 그 요소의 파트와 번호를 말한다
  C 두께 셸의 옛 카드가 남지 않는다 · 변형(_BETA) · 솔리드와 번호가 겹친 두께 셸은 rc 1
  D 부품이 섞인 목록 — 요소가 없는 파트는 경고 한 줄 · 나머지는 합친다
  E 기운 · 휜 기둥 — 위 면의 짝을 요소의 모서리를 따라 찾는다(예전엔 쌓는 방향에서 본 자리가 가까운 절점과 짝지어 꼬였다) · 그래도 뒤집히면 rc 1

usage: test_merge_shapes.py <KooRemapper 바이너리>
"""
import itertools
import math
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


def run(binary, cwd, *args):
    p = subprocess.run([binary, *args], capture_output=True, text=True, timeout=300, cwd=cwd, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def volume(p):
    """8 절점(퇴화 포함)의 2x2x2 가우스 부피와 가장 작은 detJ — 사면체 꼴은 그대로 0 이 섞이므로 부피만 본다"""
    sg = [(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1), (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]
    g, v, least = 1 / 3 ** 0.5, 0.0, 1e30
    for q in itertools.product((-g, g), repeat=3):
        J = [[0.0] * 3 for _ in range(3)]
        for (a, b, c), x in zip(sg, p):
            dn = (a * (1 + b * q[1]) * (1 + c * q[2]) / 8, b * (1 + a * q[0]) * (1 + c * q[2]) / 8, c * (1 + a * q[0]) * (1 + b * q[1]) / 8)
            for i in range(3):
                for j in range(3):
                    J[i][j] += dn[i] * x[j]
        d = sum(x * y for x, y in zip(J[0], cross(J[1], J[2])))
        v, least = v + d, min(least, d)
    return v, least


I8 = lambda *v: "".join("%8d" % x for x in v)
I10 = lambda *v: "".join("%10s" % x for x in v)
TETS = ((0, 1, 2, 6), (0, 2, 3, 6), (0, 3, 7, 6), (0, 7, 4, 6), (0, 4, 5, 6), (0, 5, 1, 6))


def cells(kind, q):
    """단위 상자의 여덟 꼭짓점 q(LS-DYNA 육면체 차례)를 그 꼴의 요소들로"""
    a, b, c, d, e, f, g, h = q
    if kind == "W":     # 쌓는 방향으로 선 쐐기 — 삼각형이 아래 · 위
        return [(b, a, e, f, d, d, h, h), (d, c, g, h, b, b, f, f)]
    if kind == "X":     # 누운 쐐기 — 아래는 사각형, 위는 모서리
        return [(a, b, c, d, e, e, h, h), (b, f, g, c, e, e, h, h)]
    if kind == "P":     # 피라미드 셋
        return [(a, b, c, d, g, g, g, g), (a, e, f, b, g, g, g, g), (a, d, h, e, g, g, g, g)]
    if kind == "V":     # 사면체 여섯
        return [tuple(q[i] for i in t) + (q[t[3]],) * 4 for t in TETS]
    if kind == "Q":
        return [(a, b, c, d)]
    return [tuple(q)]


def deck(kinds, n=2, warp=None, beta=False, same_eid=False, ten=False, turn=None, twice=False):
    """z 로 쌓은 파트 — 층마다 한 꼴(S 육면체 · T 두께 셸 · W 선 쐐기 · X 누운 쐐기 · P 피라미드 · V 사면체 · Q 셸 · E 요소 없는 파트)

    turn — 층마다 요소 안의 절점 차례(같은 육면체의 다른 이름 붙이기) · twice — 맨 위 층의 첫 요소를 다른 번호로 한 번 더"""
    L, nid, xyz = ["*KEYWORD", "*NODE"], {}, {}
    for z in range(len(kinds) + 1):
        for y in range(n + 1):
            for x in range(n + 1):
                k = nid[x, y, z] = len(nid) + 1
                xyz[k] = warp(x, y, z) if warp else (float(x), float(y), float(z))
    mids, body, eid = {}, [], 0
    for k, kind in enumerate(kinds):
        if kind == "E":
            continue
        body.append(("*ELEMENT_TSHELL" + ("_BETA" if beta else "")) if kind == "T" else "*ELEMENT_SHELL" if kind == "Q" else "*ELEMENT_SOLID")
        if same_eid and kind == "T":
            eid = 0
        for y, x in itertools.product(range(n), repeat=2):
            for r in cells(kind, [nid[x + a, y + b, k + t] for t in (0, 1) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]):
                eid += 1
                if turn:
                    r = [r[i] for i in turn[k]]
                if twice and k == len(kinds) - 1 and x == y == 0:
                    body.append(I8(900, k + 1, *r))
                if ten and kind == "V":
                    c = list(r[:4])
                    for i, j in ((0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3)):
                        e = tuple(sorted((c[i], c[j])))
                        if e not in mids:
                            mids[e] = 100000 + len(mids)
                            xyz[mids[e]] = tuple((p + q) / 2 for p, q in zip(xyz[e[0]], xyz[e[1]]))
                        c.append(mids[e])
                    body += [I8(eid, k + 1), I8(*c)]
                else:
                    body.append(I8(eid, k + 1, *r))
                    if beta and kind == "T":
                        body.append("%16s" % "30.0")
    L += ["%8d%16.8f%16.8f%16.8f" % ((k,) + tuple(p)) for k, p in sorted(xyz.items())] + body
    for k, kind in enumerate(kinds):
        p = k + 1
        L += ["*PART", "p%d" % p, I10(p, p, p)]
        L += ["*SECTION_TSHELL", I10(p, 1, "1.0", 2)] if kind == "T" else \
            ["*SECTION_SHELL", I10(p, 2, "1.0", 3), I10(*["0.1"] * 4)] if kind == "Q" else ["*SECTION_SOLID", I10(p, (16 if ten else 10) if kind == "V" else 1)]
        L += ["*MAT_ELASTIC", I10(p, "7.85e-9", "%.1f" % (1000.0 * p), "0.3")]
    return "\n".join(L + ["*END"]) + "\n"


def read(path):
    xyz, el, kw = {}, {}, ""
    for l in open(path, encoding="utf-8", errors="replace"):
        l = l.rstrip("\n")
        if l[:1] == "*":
            kw = l.split()[0]
        elif l[:1] != "$" and l.strip():
            if kw == "*NODE":
                xyz[int(l[:8])] = tuple(float(l[8 + 16 * i:24 + 16 * i]) for i in range(3))
            elif kw in ("*ELEMENT_SOLID", "*ELEMENT_TSHELL", "*ELEMENT_SHELL"):
                f = [int(l[i:i + 8]) for i in range(0, len(l.rstrip()), 8)]
                if len(f) == 10:
                    el.setdefault((kw[9:], f[1]), []).append(volume([xyz[n] for n in f[2:]]))
                elif len(f) == 6:
                    el.setdefault((kw[9:], f[1]), []).append((0.0, 1.0))
    return el


def merged_e(path):
    m = re.search(r"\*MAT_ELASTIC_TITLE\n.*\n(?:\$.*\n)*(.*)\n", open(path, encoding="utf-8").read())
    return m and m.group(1)[20:30].strip()


def both(b, d, text, pids, direction="z"):
    """단독 · assemble 로 합친다 — [(rc, 화면, 산출 길 또는 None)]"""
    open(os.path.join(d, "m.k"), "w").write(text)
    open(os.path.join(d, "a.yaml"), "w").write("model: m.k\noutput: o.k\ndirection: %s\npid_refs: warn\nmerge:\n  - pids: %s\n    name: G\n" % (direction, pids))
    open(os.path.join(d, "b.yaml"), "w").write("base_model: m.k\noutput: p.k\noperations:\n  - type: merge\n    target_pids: %s\n    direction: %s\n    pid_refs: warn\n    name: G\n" % (pids, direction))
    r = []
    for cmd, y, o in (("merge", "a.yaml", "o.k"), ("assemble", "b.yaml", "p.k")):
        o = os.path.join(d, o)
        if os.path.exists(o):
            os.remove(o)
        rc, out = run(b, d, cmd, y)
        r.append((rc, out, o if os.path.exists(o) else None))
    return r


def bent(x, y, z):
    """y 축 둘레로 40 도 휜 벽(안쪽 반지름 1 · 칸 0.5)"""
    t, r = math.radians(40.0) * z / 4, 1.0 + 0.5 * x
    return (r * math.cos(t), float(y), r * math.sin(t))


def leaning(x, y, z):
    return (x + 0.6 * z, float(y), float(z))


def hook(x, y, z):
    """옆으로 다섯 칸 밀려 올라간 뒤 맨 위 면이 45 도 들린 기둥 — 층 하나하나는 성하지만 아래 · 위 면을 바로 이으면 뒤집힌다"""
    cx, cz, t = ((0.0, 0.0, 0.0), (2.5, 0.25, 0.0), (5.0, 0.5, 0.0), (5.0, 1.2, math.radians(44.0)))[z]
    return (cx + (x - 0.5) * math.cos(t), float(y), cz + (x - 0.5) * math.sin(t))


def sheared(x, y, z):
    """아래 면이 쌓는 방향에서 선으로 보이는 기운 기둥(칸 부피 0.4)"""
    return (float(x), -float(z), 0.4 * y + 0.5 * z)


def dented(x, y, z):
    """맨 위 층의 한 꼭짓점이 안으로 들어와 그 요소가 처음부터 꼬였다"""
    return (-0.2, -0.2, 2.0) if (x, y, z) == (1, 1, 2) else (float(x), float(y), float(z))


SAME, QUARTER, ROLL = (0, 1, 2, 3, 4, 5, 6, 7), (1, 2, 3, 0, 5, 6, 7, 4), (3, 2, 6, 7, 0, 1, 5, 4)   # 육면체 하나의 절점 차례 셋


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="mgs_")
    try:
        print("[A 합칠 수 있는 꼴 — 두 길이 같은 답 · 부피가 그대로]")
        for kinds in ("SS", "WW", "WWW", "ST", "TS", "TT", "STS"):
            pids = list(range(1, len(kinds) + 1))
            src = deck(kinds)
            open(os.path.join(d, "m.k"), "w").write(src)
            want = sum(v for r in read(os.path.join(d, "m.k")).values() for v, _ in r)
            n = 8 if "W" in kinds else 4
            got = both(b, d, src, pids)
            ok, seen = True, []
            for rc, out, o in got:
                el = read(o) if o else {}
                new = el.get(("SOLID", len(kinds) + 1), [])
                seen.append((rc, {k: len(v) for k, v in el.items()}, round(sum(v for v, _ in new), 6), min([m for _, m in new] or [0]), o and merged_e(o), out[-200:] if rc else ""))
                ok = ok and rc == 0 and len(el) == 1 and len(new) == n and abs(sum(v for v, _ in new) - want) < 1e-6 and min(m for _, m in new) > 0
            check("A %-3s — 옛 파트가 비고 요소 %d 개 · 부피 %g · 음수 없음 · 두 길의 E 가 같다" % (kinds, n, want), ok and seen[0][4] == seen[1][4], seen)

        print("[B 못 합치는 꼴 — rc 1 · 산출 없음 · 파트와 번호를 말한다]")
        for name, src, pids, bad in (("사면체", deck("VV"), [1, 2], "PID 1 · 2"), ("10 절점 사면체", deck("VV", ten=True), [1, 2], "PID 1 · 2"),
                                     ("육면체 위 사면체", deck("SV"), [1, 2], "PID 2"), ("피라미드", deck("PP"), [1, 2], "PID 1 · 2"),
                                     ("누운 쐐기", deck("XX"), [1, 2], "PID 1 · 2"), ("육면체 위 셸", deck("SQ"), [1, 2], "PID 2"), ("셸뿐", deck("QQ"), [1, 2], "PID 1 · 2")):
            r = both(b, d, src, pids)
            check("B %s — 두 길 다 rc 1 · 산출 없음 · %s 의 요소" % (name, bad),
                  all(rc == 1 and o is None and "마주 보는 두 면이 없는 요소" in out and bad + " ·" in out for rc, out, o in r), [(x[0], x[2], x[1][-260:]) for x in r])
        r = both(b, d, deck("WW"), [1, 2], "x")
        check("B 선 쐐기를 옆(x)으로 — 두 면이 없다 · rc 1", all(rc == 1 and o is None for rc, out, o in r), [(x[0], x[1][-260:]) for x in r])
        r = both(b, d, deck("SSV"), [1, 2])
        check("B 합치지 않는 파트의 사면체는 막지 않는다 — rc 0", all(rc == 0 and o for rc, out, o in r), [(x[0], x[1][-260:]) for x in r])

        print("[C 두께 셸]")
        r = both(b, d, deck("ST"), [1, 2])
        t = open(r[0][2]).read() if r[0][2] else ""
        rows = re.search(r"\*ELEMENT_TSHELL\n((?:[ \d]+\n)*)", t)
        check("C-1 합친 두께 셸의 카드가 단독 산출에 남지 않는다", bool(t) and (rows is None or not rows.group(1).strip()), rows and rows.group(0))
        r = both(b, d, deck("STT"), [1, 2])
        el = [read(o) if o else {} for _, _, o in r]
        check("C-2 고르지 않은 두께 셸 파트 3 은 그대로 남는다(요소 4)", all(len(e.get(("TSHELL", 3), [])) == 4 and ("TSHELL", 2) not in e for e in el), [{k: len(v) for k, v in e.items()} for e in el])
        r = both(b, d, deck("ST", beta=True), [1, 2])
        check("C-3 `*ELEMENT_TSHELL_BETA` 가 섞이면 물려줄 수 없다 — rc 1 · 산출 없음", all(rc == 1 and o is None and "물려줄 수 없다" in out for rc, out, o in r), [(x[0], x[1][-260:]) for x in r])
        rc, out, o = both(b, d, deck("ST", same_eid=True), [1, 2])[0]
        check("C-4 합칠 두께 셸의 번호가 솔리드에도 있으면 단독은 rc 1 · 산출 없음", rc == 1 and o is None and "번호가 솔리드에도 있다" in out, (rc, out[-300:]))
        rc, out, o = both(b, d, deck("SST", same_eid=True), [1, 2])[0]
        check("C-5 고르지 않은 두께 셸과 번호가 겹쳐도 단독은 합친다 — 그 파트 3 은 요소 4 그대로", rc == 0 and o and len(read(o).get(("TSHELL", 3), [])) == 4, (rc, out[-300:]))

        print("[D 요소가 없는 파트]")
        r = both(b, d, deck("SSE"), [1, 2, 3])
        check("D PID 3 에 요소가 없다 — 경고 한 줄 · 나머지는 합친다", all(rc == 0 and o and "PID 3 에는 이 단계가 바꿀 요소" in out for rc, out, o in r), [(x[0], x[1][-260:]) for x in r])

        print("[E 기운 · 휜 · 접히는 기둥]")
        for name, kinds, warp in (("층마다 0.6 칸 기운 기둥", "SSS", leaning), ("40 도 휜 벽", "SSSS", bent)):
            src = deck(kinds, warp=warp)
            open(os.path.join(d, "m.k"), "w").write(src)
            want = sum(v for r in read(os.path.join(d, "m.k")).values() for v, _ in r)
            r = both(b, d, src, list(range(1, len(kinds) + 1)))
            el = [[x for v in read(o).values() for x in v] if o else [] for _, _, o in r]
            check("E %s — 두 길 다 음수 없음 · 부피가 5 %% 안" % name,
                  all(rc == 0 for rc, _, _ in r) and all(e and min(m for _, m in e) > 0 and abs(sum(v for v, _ in e) / want - 1) < 0.05 for e in el),
                  [(rc, e, round(want, 4), out[-200:] if rc else "") for (rc, out, _), e in zip(r, el)])
        for name, warp, turn, want in (("층마다 요소 안의 절점 차례가 다른 기둥", None, (SAME, QUARTER, ROLL), 12.0),
                                       ("아래 면이 선으로 보이는 기둥", sheared, (SAME,) * 3, 4.8), ("그 기둥 · 다른 절점 차례", sheared, (ROLL,) * 3, 4.8)):
            r = both(b, d, deck("SSS", warp=warp, turn=turn), [1, 2, 3])
            el = [[x for v in read(o).values() for x in v] if o else [] for _, _, o in r]
            check("E %s — 두 길 다 요소 4 개 · 부피 %g · 음수 없음" % (name, want),
                  all(len(e) == 4 and min(m for _, m in e) > 0 and abs(sum(v for v, _ in e) - want) < 1e-6 for e in el),
                  [(rc, e, out[-200:] if rc else "") for (rc, out, _), e in zip(r, el)])
        r = both(b, d, deck("SS", n=1, warp=dented), [1, 2])
        check("E 부모 요소가 이미 꼬인 기둥은 막지 않는다 — rc 0", all(rc == 0 and o for rc, out, o in r), [(x[0], x[1][-260:]) for x in r])
        r = both(b, d, deck("SS", twice=True), [1, 2])
        check("E 같은 자리에 요소가 겹쳐 하나가 남는다 — 두 길 다 rc 1 · 산출 없음", all(rc == 1 and o is None and "어느 기둥에도 들지 않은 요소" in out for rc, out, o in r),
              [(rc, o, out[-260:]) for rc, out, o in r])
        r = both(b, d, deck("SSS", n=1, warp=hook), [1, 2, 3])
        check("E 접히는 기둥을 하나로 — 뒤집힌다 · rc 1 · 산출 없음", all(rc == 1 and o is None and "뒤집히거나 꼬이는 기둥" in out for rc, out, o in r),
              [(rc, o and [m for v in read(o).values() for _, m in v], out[-260:]) for rc, out, o in r])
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
