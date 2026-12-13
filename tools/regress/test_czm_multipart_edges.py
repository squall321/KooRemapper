#!/usr/bin/env python3
# disconnect czm(1차)이 셋 이상 파트가 한 모서리 · 꼭짓점을 나눠 쓸 때 접착 요소의 위아래를 제 파트 절점으로 묶는지 보는 회귀 시험(δ7a N11)
"""disconnect czm 과 여러 파트가 나눠 쓰는 모서리(δ7a N11 · 2026-12-06).

왜 이 시험이 있나.

  czm 은 파트 경계 절점을 파트마다 나누고(가장 낮은 PID 가 원 번호 · 나머지는 사본) 붙은 면마다 접착 요소(ELFORM 19)를 지어 아랫면은 낮은 PID 쪽,
  윗면은 높은 PID 쪽 절점으로 묶는다. 짝은 원 번호를 열쇠로 찾는데 1차 길은 면의 절점을 이미 나눈 낮은 PID 쪽 요소에서 읽었다 — 셋 이상 파트가 나눠
  쓰는 모서리 · 꼭짓점에서는 낮은 쪽이 이미 사본이라 열쇠가 맞지 않아 윗면이 아랫면과 같은 절점을 받았다(접착 요소의 위아래가 같은 절점 · 높은 PID
  쪽 파트는 그 모서리에서 안 묶임 · rc 0). 2차 길(1380e13d)은 처음부터 원 번호로 잡았다.

무엇을 보나(단위 육면체 · 파트마다 · 접착 요소마다 아랫면 네 절점이 한 파트 것 · 윗면 네 절점이 다른 한 파트 것 · 위아래가 겹치지 않는다 · 넓이 합).
  C-1 두 파트(면 하나) — 접착 요소 1 · 넓이 1
  C-2 ★L 자 세 파트(모서리 하나를 셋이) — 2 · 넓이 2
  C-3 ★네 파트가 한 모서리 — 4 · 넓이 4
  C-4 ★다섯 파트가 한 꼭짓점(아래 넷 + 위 넷이 한 파트) — 8 · 넓이 8
  C-5 ★여덟 파트가 한 꼭짓점 — 12 · 넓이 12
  C-6 ★사면체 L 자 세 파트(사면체끼리 붙은 삼각 면) — 위아래가 제 파트
  C-7 ★겹친 셸 두 쌍(Q1 에 PID 1 · 3, 옆 Q2 에 PID 2 · 3 — 모서리를 세 파트가) — 접착 요소 둘 · 위아래가 제 파트 · 넓이 2
  C-8 되읽기 info --strict rc 0
  시작 판(3c451cd4)에서 빨강 — ★.

usage: test_czm_multipart_edges.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
TAIL = ["*MAT_ELASTIC", "         1 7.850e-09  210000.0      0.30", "*END", ""]


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-600:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def nd(i, x, y, z):
    return "%8d%16.6f%16.6f%16.6f" % (i, x, y, z)


def hex_deck(cells):
    pts, L, E = {}, ["*KEYWORD", "*NODE"], []

    def P(x, y, z):
        if (x, y, z) not in pts:
            pts[(x, y, z)] = len(pts) + 1
            L.append(nd(pts[(x, y, z)], x, y, z))
        return pts[(x, y, z)]
    for k, (x, y, z, pid) in enumerate(cells):
        n = [P(x, y, z), P(x + 1, y, z), P(x + 1, y + 1, z), P(x, y + 1, z), P(x, y, z + 1), P(x + 1, y, z + 1), P(x + 1, y + 1, z + 1), P(x, y + 1, z + 1)]
        E.append("%8d%8d" % (k + 1, pid) + "".join("%8d" % v for v in n))
    L += ["*ELEMENT_SOLID"] + E
    pids = sorted(set(c[3] for c in cells))
    for p in pids:
        L += ["*PART", "p%d" % p, "%10d%10d%10d" % (p, p, 1)]
    for p in pids:
        L += ["*SECTION_SOLID", "%10d%10d" % (p, 1)]
    return "\n".join(L + TAIL), set(pids)


def tet_deck():
    # 세 사면체가 모서리 (1, 2) 를 나눠 쓴다 — 1-2 · 2-3 사이에 삼각 면
    L = ["*KEYWORD", "*NODE", nd(1, 0, 0, 0), nd(2, 0, 0, 1), nd(3, 1, 0, 0), nd(4, 0, 1, 0), nd(5, -1, -1, 0)]
    L += ["*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % n for n in (1, 2, 3, 4, 4, 4, 4, 4)),
          "%8d%8d" % (2, 2) + "".join("%8d" % n for n in (1, 2, 4, 5, 5, 5, 5, 5)),
          "%8d%8d" % (3, 3) + "".join("%8d" % n for n in (1, 2, 5, 3, 3, 3, 3, 3))]
    for p in (1, 2, 3):
        L += ["*PART", "t%d" % p, "%10d%10d%10d" % (p, p, 1)]
    for p in (1, 2, 3):
        L += ["*SECTION_SOLID", "%10d%10d" % (p, 13)]
    return "\n".join(L + TAIL), {1, 2, 3}


def shell_deck():
    # 겹친 셸 두 쌍 — 사각 Q1(1 2 5 4)에 PID 1 · 3, 옆 사각 Q2(2 3 6 5)에 PID 2 · 3. 모서리 2-5 를 PID 1 · 2 · 3 이 나눠 쓴다
    L = ["*KEYWORD", "*NODE", nd(1, 0, 0, 0), nd(2, 1, 0, 0), nd(3, 2, 0, 0), nd(4, 0, 1, 0), nd(5, 1, 1, 0), nd(6, 2, 1, 0)]
    L += ["*ELEMENT_SHELL", "%8d%8d%8d%8d%8d%8d" % (11, 1, 1, 2, 5, 4), "%8d%8d%8d%8d%8d%8d" % (12, 3, 1, 2, 5, 4),
          "%8d%8d%8d%8d%8d%8d" % (13, 2, 2, 3, 6, 5), "%8d%8d%8d%8d%8d%8d" % (14, 3, 2, 3, 6, 5)]
    for p in (1, 2, 3):
        L += ["*PART", "s%d" % p, "%10d%10d%10d" % (p, p, 1)]
    for p in (1, 2, 3):
        L += ["*SECTION_SHELL", "%10d%10d" % (p, 2), "     1.000     1.000     1.000     1.000"]
    return "\n".join(L + TAIL), {1, 2, 3}


def parse(text):
    kw, el, sh, nodes = None, {}, {}, {}
    for l in text.split("\n"):
        if l.startswith("*"):
            kw = l.split()[0].upper()
            continue
        if l.startswith("$") or not l.strip():
            continue
        f = l.split()
        if kw == "*NODE":   # 고정폭(8 + 16 × 3) — 음수는 앞 칸에 붙는다
            nodes[int(l[0:8])] = tuple(float(l[8 + 16 * k:24 + 16 * k]) for k in range(3))
        elif kw == "*ELEMENT_SOLID":
            el[int(f[0])] = (int(f[1]), [int(v) for v in f[2:10]])
        elif kw == "*ELEMENT_SHELL":
            sh[int(f[0])] = (int(f[1]), [int(v) for v in f[2:6]])
    return el, sh, nodes


def judge(text, pids):
    el, sh, nodes = parse(text)
    owner = {}
    for eid, (pid, ns) in list(el.items()) + list(sh.items()):
        if pid in pids:
            for n in ns:
                owner.setdefault(n, set()).add(pid)
    coh = [ns for eid, (pid, ns) in el.items() if pid not in pids]
    bad, area = 0, 0.0
    for ns in coh:
        bot, top = ns[:4], ns[4:]
        ob = set.intersection(*[owner.get(n, set()) for n in bot])
        ot = set.intersection(*[owner.get(n, set()) for n in top])
        if set(bot) & set(top) or len(ob) != 1 or len(ot) != 1 or ob == ot:
            bad += 1
        a = [nodes[n] for n in bot]
        sub = lambda u, v: [u[i] - v[i] for i in range(3)]
        cr = lambda u, v: [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
        c1, c2 = cr(sub(a[1], a[0]), sub(a[2], a[0])), cr(sub(a[2], a[0]), sub(a[3], a[0]))
        area += 0.5 * (sum(x * x for x in c1) ** 0.5 + sum(x * x for x in c2) ** 0.5)
    return len(coh), bad, round(area, 6)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="czm_multi_")
    outs = []
    try:
        def go(tag, text):
            sub = os.path.join(d, tag)
            os.makedirs(sub)
            with open(os.path.join(sub, "m.k"), "w", newline="\n") as f:
                f.write(text)
            with open(os.path.join(sub, "c.yaml"), "w", newline="\n") as f:
                f.write("base_model: m.k\noutput: o\noperations:\n  - type: disconnect\n    mode: czm\n    target_pid: 0\n    failure_strain: 0.085\n")
            rc, out = run(binary, sub, "assemble", "c.yaml")
            t = open(os.path.join(sub, "o.k")).read() if rc == 0 else ""
            if t:
                outs.append(sub)
            return rc, out, t

        cases = [("C-1 두 파트(면 하나)", "two", [(0, 0, 0, 1), (1, 0, 0, 2)], 1),
                 ("C-2 ★L 자 세 파트", "L3", [(0, 0, 0, 1), (1, 0, 0, 2), (1, 1, 0, 3)], 2),
                 ("C-3 ★네 파트가 한 모서리", "edge4", [(0, 0, 0, 1), (1, 0, 0, 2), (0, 1, 0, 3), (1, 1, 0, 4)], 4),
                 ("C-4 ★다섯 파트가 한 꼭짓점", "vert5", [(0, 0, 0, 1), (1, 0, 0, 2), (0, 1, 0, 3), (1, 1, 0, 4), (0, 0, 1, 5), (1, 0, 1, 5), (0, 1, 1, 5), (1, 1, 1, 5)], 8),
                 ("C-5 ★여덟 파트가 한 꼭짓점", "vert8", [(0, 0, 0, 1), (1, 0, 0, 2), (0, 1, 0, 3), (1, 1, 0, 4), (0, 0, 1, 5), (1, 0, 1, 6), (0, 1, 1, 7), (1, 1, 1, 8)], 12)]
        for label, tag, cells, want in cases:
            text, pids = hex_deck(cells)
            rc, out, t = go(tag, text)
            n, bad, area = judge(t, pids) if t else (0, -1, 0)
            check("%s — 접착 요소 %d · 위아래가 제 파트 · 넓이 %d" % (label, want, want), rc == 0 and n == want and bad == 0 and area == want, (rc, n, bad, area, out[-300:]))
        text, pids = tet_deck()
        rc, out, t = go("tet", text)
        n, bad, area = judge(t, pids) if t else (0, -1, 0)
        check("C-6 ★사면체 L 자 세 파트 — 위아래가 제 파트(삼각 면)", rc == 0 and n >= 2 and bad == 0, (rc, n, bad, area, out[-300:]))
        text, pids = shell_deck()
        rc, out, t = go("shell", text)
        n, bad, area = judge(t, pids) if t else (0, -1, 0)
        check("C-7 ★겹친 셸 두 쌍(모서리를 세 파트가) — 접착 요소 둘 · 위아래가 제 파트 · 넓이 2", rc == 0 and n == 2 and bad == 0 and area == 2, (rc, n, bad, area, out[-300:]))
        bad = []
        for s in outs:
            rc, info = run(binary, s, "info", "o.k", "--strict")
            if rc != 0:
                bad.append((os.path.basename(s), info[-200:]))
        check("C-8 되읽기 info --strict rc 0(%d 덱)" % len(outs), outs and not bad, bad)
    finally:
        shutil.rmtree(d, ignore_errors=True)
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
