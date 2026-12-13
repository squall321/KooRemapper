#!/usr/bin/env python3
# tetremesh localimprove 의 산출이 망가지지 않는지(부호 부피 · 겉면 · 셋 넘게 쓰인 면 · 뒤집힘 · 최소 척도 야코비안 · 사면체 수) 보는 회귀 시험(δ7b)
"""tetremesh localimprove 산출 검사 (2026-12-04 · δ7b · 사용자 결정 「localimprove 고친다」).

왜 이 시험이 있나.

  δ6b 가 잰 기존 결함 — 안쪽만 흔든 Kuhn 6³ 상자(사면체 1296 · 부피 216)를 localimprove · face 고리로 돌리면 사면체 32597 · 부피 275.16 ·
  셋 넘는 사면체가 나눠 쓴 면 3033 · 패치 겉면 삼각형 27 이 덮임 · 최소 척도 야코비안 ≈0 으로 rc 0 이었다(node 고리 · 다른 덱도 같은 꼴).
  잰 까닭 셋(2026-12-04).
    ① 2-3 뒤집기의 「맞나」 검사가 비어 있었다 — 새 사면체 셋을 하나씩 「음이면 두 절점을 바꿔」 양으로 만든 뒤 양인지 봤다. 볼록하지 않은
       쌍뿔에서 서로 겹치는 셋을 받아 부피가 늘고 한 면을 셋 넘는 사면체가 나눠 썼다(나눔을 끄고도 216 → 222.27 · 그런 면 16).
    ② 나눔(중심점 넣기)은 쓸수록 나빠진다 — 자식 넷 가운데 둘이 부모의 가장 긴 모서리를 부피 1/4 로 가져 척도 야코비안이 부모의 1/4 이다.
       목표 밑 사면체를 바깥 반복마다 나눠 수가 네 배씩 늘고 최소값이 네 배씩 줄었다.
    ③ 매끄럽게 하기는 이웃이 하나라도 뒤집혀 있으면 그 절점을 움직이지 않았다(엉킨 자리를 못 풀었다) · 뒤집히지만 않으면 나빠지는 이동도 받았다.
  고치며 함께 본 것 — 엉킨 덱(겉면까지 흔든 tetramesh)에서 뒤집기가 패치 밖 사면체가 이미 쓰는 모서리를 다시 지어 같은 네 절점의 사면체가
  둘(방향만 반대) 생겼다(셋 넘게 쓰인 면 2). 이제 패치 밖 요소의 모서리를 알려 주고 그 모서리는 짓지 않는다.

무엇을 보나(백엔드 localimprove).
  L-1  안쪽만 흔든 Kuhn 6³(사면체 1296 · 뒤집힌 것 있음) × 고리 node · face × allow_subdivide true · false —
       rc 0 · 부호 부피 그대로 · 셋 넘게 쓰인 면 0 · 패치 겉면(한 번 쓰인 면) 그대로 · 뒤집힌 수 · 최소 J 가 나빠지지 않는다 ·
       사면체 수가 입력의 1.25 배를 넘지 않는다 · 최소 J 가 오른다 · 0.2 밑 수가 줄어든다.
  L-2  늘인 팔면체(긴 대각선을 사면체 넷이 두른다 · 모든 절점이 겉면) — 나눔이 대각선을 가른다: 절점 1 · 사면체 8 · 최소 J 0.157 → 0.362 ·
       부피 그대로(예전 나눔은 절점 108 · 최소 J 0.0075). 목표를 0.9 로 높이면 자식(0.362)도 목표 밑이라 나누지 않는다(목표 밑 수가 는다).
  L-3  겉면까지 흔든 tetramesh(examples/mesh/tetramesh.k · 엉킨 덱) × 고리 node · face — L-1 과 같은 불변식(셋 넘게 쓰인 면 0 이 패치 밖
       모서리 막기를 잰다).
  L-4  안쪽 절점 넷을 크게 민 Kuhn 4³(사면체 384 · 뒤집힌 것 있음) · node 고리 · 나눔 끔 — 매끄럽게 하기만으로 다 푼다(뒤집힌 0 ·
       최소 J > 0). 옮긴 뒤 이웃이 하나라도 뒤집혀 있으면 받지 않던 옛 규칙은 한 번에 다 풀리지 않는 엉킴을 못 풀었다.
  L-5  흔든 Kuhn 6³ 에서 사면체 셋의 절점 차례를 뒤집은 덱(이웃과 방향이 맞물리지 않는다) × 고리 × 나눔 — L-1 의 불변식(부호 부피 그대로
       포함) · 뒤집은 셋은 그대로 남는다(뒤집힌 수 ≥ 3). 방향이 어긋난 둘레에서 절점을 옮기거나 뒤집기를 하면 부호 부피 합이 바뀐다.

usage: test_tetremesh_localimprove.py <KooRemapper 바이너리>
"""
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))

FAILS, OKS = [], []
FACES = ((1, 2, 3), (0, 3, 2), (0, 1, 3), (0, 2, 1))
EQ = 0.11785113019775793


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, cwd, *args):
    p = subprocess.run([binary, *args], cwd=cwd, capture_output=True, text=True, timeout=900,
                       encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


# ── 덱 ─────────────────────────────────────────────────────────────────────────────────────────────────
def kuhn_box(path, n, jiggle, seed):
    """n×n×n 칸을 칸마다 사면체 여섯(Kuhn — 이웃 칸과 면이 맞는다)으로. 안쪽 절점만 가까운 칸 크기의 jiggle 몫까지 흔든다."""
    def nid(i, j, k):
        return 1 + i + (n + 1) * (j + (n + 1) * k)
    rnd = random.Random(seed)
    P = {}
    for k in range(n + 1):
        for j in range(n + 1):
            for i in range(n + 1):
                p = [float(i), float(j), float(k)]
                if 0 < i < n and 0 < j < n and 0 < k < n and rnd.random() < 0.6:
                    p = [c + rnd.uniform(-jiggle, jiggle) for c in p]
                P[nid(i, j, k)] = p
    L = ["*KEYWORD", "*NODE"] + ["%8d%16.9e%16.9e%16.9e" % (q, *P[q]) for q in sorted(P)] + ["*ELEMENT_SOLID"]
    e = 0
    for k in range(n):
        for j in range(n):
            for i in range(n):
                for a, b in ((1, 2), (2, 1), (1, 3), (3, 1), (2, 3), (3, 2)):
                    p, seq = [0, 0, 0], [nid(i, j, k)]
                    for ax in (a, b, 6 - a - b):
                        p[ax - 1] += 1
                        seq.append(nid(i + p[0], j + p[1], k + p[2]))
                    n0, n1, n2, n3 = seq
                    if (a, b) in ((2, 1), (1, 3), (3, 2)):
                        n1, n2 = n2, n1
                    e += 1
                    L.append("%8d%8d%8d%8d%8d%8d%8d%8d%8d%8d" % (e, 1, n0, n1, n2, n3, n3, n3, n3, n3))
    L += ["*PART", "box", "%10d%10d%10d" % (1, 1, 1),
          "*SECTION_SOLID", "%10d%10d" % (1, 10), "*MAT_ELASTIC", "%10d%10s%10s%10s" % (1, "7.8E-09", "2.1E+05", "0.3"), "*END"]
    open(path, "w").write("\n".join(L) + "\n")


def octa(path):
    """늘인 팔면체 — 꼭짓점 ±x · ±y(거리 1) · ±z(거리 1.5), 긴 대각선 -z → +z 를 사면체 넷이 두른다(척도 야코비안 0.157)."""
    P = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1.5), (0, 0, -1.5)]
    T = [(6, 5, 1, 3), (6, 5, 3, 2), (6, 5, 2, 4), (6, 5, 4, 1)]
    L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (i, *p) for i, p in enumerate(P, 1)] + ["*ELEMENT_SOLID"]
    L += ["%8d%8d" % (e, 1) + "".join("%8d" % v for v in t + (t[3],) * 4) for e, t in enumerate(T, 1)]
    L += ["*PART", "octa", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SOLID", "%10d%10d" % (1, 13), "*END"]
    open(path, "w").write("\n".join(L) + "\n")


def jiggle_deck(src, dst, frac, share, seed):
    """덱의 모든 절점(겉면 포함)을 가장 짧은 이웃 모서리의 frac 몫까지 share 확률로 흔든다(엉킨 덱 — δ6b 의 all_tetramesh 와 같은 꼴)."""
    lines = open(src, encoding="utf-8", errors="replace").read().split("\n")
    nodes, tets = read_deck_lines(lines)
    shortest = {}
    for t in tets:
        for a in range(4):
            for b in range(a + 1, 4):
                p, q = nodes[t[a]][1:], nodes[t[b]][1:]
                d = sum((p[i] - q[i]) ** 2 for i in range(3)) ** 0.5
                for v in (t[a], t[b]):
                    shortest[v] = min(shortest.get(v, 1e30), d)
    rnd = random.Random(seed)
    for v in sorted(shortest):
        if rnd.random() > share:
            continue
        i, x, y, z = nodes[v]
        h = shortest[v] * frac
        lines[i] = "%8d%16.9e%16.9e%16.9e" % (v, x + rnd.uniform(-h, h), y + rnd.uniform(-h, h), z + rnd.uniform(-h, h)) + lines[i][56:]
    open(dst, "w", encoding="utf-8").write("\n".join(lines))


def read_deck_lines(lines):
    """절점(번호 → (줄 자리, x, y, z)) · 사면체(절점 넷) — 솔리드 한 줄 꼴 · 두 줄 꼴(EID PID / 절점) 모두."""
    nodes, tets, kw, pending = {}, [], None, None
    for i, s in enumerate(lines):
        s = s.rstrip("\r")
        if s.startswith("*"):
            kw, pending = s.strip().upper(), None
            continue
        if not s.strip() or s.lstrip().startswith("$"):
            continue
        if kw == "*NODE":
            nodes[int(s[0:8])] = (i, float(s[8:24]), float(s[24:40]), float(s[40:56]))
        elif kw and kw.startswith("*ELEMENT_SOLID"):
            t = [int(v) for v in s.split()]
            if pending is not None:
                ids, pending = t, None
            elif len(t) == 2:
                pending = t
                continue
            else:
                ids = t[2:]
            u = []
            for v in ids:
                if v and v not in u:
                    u.append(v)
            if len(u) == 4:
                tets.append(tuple(u))
    return nodes, tets


def stats(path):
    """사면체 수 · 부호 부피 합 · 뒤집힌 수 · 최소 척도 야코비안 · 0.2 밑 수 · 셋 넘게 쓰인 면 수 · 한 번 쓰인 면(겉면)의 모임."""
    nodes, tets = read_deck_lines(open(path, encoding="utf-8", errors="replace").read().split("\n"))
    vol, inv, jmin, bad, face = 0.0, 0, 1e9, 0, {}
    for t in tets:
        p = [nodes[q][1:] for q in t]
        e1, e2, e3 = ([p[m][i] - p[0][i] for i in range(3)] for m in (1, 2, 3))
        V = (e1[0] * (e2[1] * e3[2] - e2[2] * e3[1]) + e1[1] * (e2[2] * e3[0] - e2[0] * e3[2])
             + e1[2] * (e2[0] * e3[1] - e2[1] * e3[0])) / 6.0
        L = max(sum((p[a][i] - p[b][i]) ** 2 for i in range(3)) ** 0.5 for a in range(4) for b in range(a + 1, 4))
        j = V / L ** 3 / EQ if L > 0 else 0.0
        vol += V
        inv += V <= 0
        jmin = min(jmin, j)
        bad += j < 0.2
        for f in FACES:
            k = tuple(sorted(t[x] for x in f))
            face[k] = face.get(k, 0) + 1
    return {"n": len(tets), "vol": vol, "inv": inv, "jmin": jmin, "bad": bad,
            "over": sum(1 for c in face.values() if c > 2), "skin": {k for k, c in face.items() if c == 1}}


def cfg(d, name, model, extra=""):
    open(os.path.join(d, name), "w").write(
        "model: %s\noutput: %s.k\nbackend: localimprove\n%s" % (model, name[:-5], extra))
    return name


def invariants(tag, a, b, rc, out, growth=1.25):
    """L-1 · L-3 의 불변식 — a 입력 · b 산출의 stats."""
    ok = check("%s — rc 0 · 산출" % tag, rc == 0 and b is not None, out[-400:])
    if not ok:
        return False
    check("%s — 부호 부피 그대로(%.9g → %.9g)" % (tag, a["vol"], b["vol"]), abs(b["vol"] - a["vol"]) <= 1e-7 * abs(a["vol"]))
    check("%s — 셋 넘는 사면체가 나눠 쓴 면 %d" % (tag, b["over"]), b["over"] == 0)
    check("%s — 패치 겉면(한 번 쓰인 면) 그대로(+%d · −%d)" % (tag, len(b["skin"] - a["skin"]), len(a["skin"] - b["skin"])),
          b["skin"] == a["skin"])
    check("%s — 뒤집힌 사면체 %d → %d · 최소 J %.4f → %.4f(나빠지지 않는다)" % (tag, a["inv"], b["inv"], a["jmin"], b["jmin"]),
          b["inv"] <= a["inv"] and b["jmin"] >= a["jmin"] - 1e-9)
    check("%s — 사면체 %d → %d(입력의 %g 배를 넘지 않는다)" % (tag, a["n"], b["n"], growth), b["n"] <= growth * a["n"])
    return True


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="tetremesh_li_")
    try:
        print("L-1  안쪽만 흔든 Kuhn 6³ — localimprove")
        kuhn_box(os.path.join(d, "kuhn.k"), 6, 0.45, 5)
        a = stats(os.path.join(d, "kuhn.k"))
        print("     입력: 사면체 %d · 부피 %.6g · 뒤집힌 %d · 최소 J %.4f · 0.2 밑 %d" % (a["n"], a["vol"], a["inv"], a["jmin"], a["bad"]))
        for mode in ("node", "face"):
            for sub in ("true", "false"):
                tag = "%s 고리 · allow_subdivide %s" % (mode, sub)
                name = cfg(d, "k_%s_%s.yaml" % (mode, sub), "kuhn.k", "ring_mode: %s\nimprove:\n  allow_subdivide: %s\n" % (mode, sub))
                rc, out = run(binary, d, "tetremesh", name)
                outk = os.path.join(d, name[:-5] + ".k")
                b = stats(outk) if rc == 0 and os.path.exists(outk) else None
                if invariants(tag, a, b, rc, out):
                    check("%s — 최소 J 가 오르고(%.4f → %.4f) 0.2 밑이 준다(%d → %d)" % (tag, a["jmin"], b["jmin"], a["bad"], b["bad"]),
                          b["jmin"] > a["jmin"] and b["bad"] < a["bad"])

        print("L-2  늘인 팔면체 — 나눔이 긴 대각선을 가른다")
        octa(os.path.join(d, "octa.k"))
        a = stats(os.path.join(d, "octa.k"))
        rc, out = run(binary, d, "tetremesh", cfg(d, "o3.yaml", "octa.k", "quality:\n  min_jacobian: 0.3\n"))
        b = stats(os.path.join(d, "o3.k")) if rc == 0 and os.path.exists(os.path.join(d, "o3.k")) else None
        m = re.search(r"Nodes added:\s+(\d+)", out)
        added = int(m.group(1)) if m else -1
        check("목표 0.3 — rc 0 · 새 절점 %d · 사면체 %s · 최소 J %.4f → %s · 부피 %s(입력 %.6g)"
              % (added, b and b["n"], a["jmin"], b and "%.4f" % b["jmin"], b and "%.6g" % b["vol"], a["vol"]),
              rc == 0 and b is not None and added == 1 and b["n"] == 8 and abs(b["jmin"] - 0.362061) < 1e-4
              and abs(b["vol"] - a["vol"]) < 1e-9 and b["over"] == 0 and b["skin"] == a["skin"], out[-400:])
        rc, out = run(binary, d, "tetremesh", cfg(d, "o9.yaml", "octa.k", "quality:\n  min_jacobian: 0.9\n"))
        b = stats(os.path.join(d, "o9.k")) if rc == 0 and os.path.exists(os.path.join(d, "o9.k")) else None
        m = re.search(r"Nodes added:\s+(\d+)", out)
        check("목표 0.9 — 자식(0.362)도 목표 밑이라 나누지 않는다 — 새 절점 0 · 사면체 4 · 최소 J 그대로",
              rc == 0 and b is not None and m and int(m.group(1)) == 0 and b["n"] == 4 and abs(b["jmin"] - a["jmin"]) < 1e-9,
              out[-400:])

        print("L-3  겉면까지 흔든 tetramesh(엉킨 덱) — localimprove")
        jiggle_deck(os.path.join(REPO, "examples", "mesh", "tetramesh.k"), os.path.join(d, "tm.k"), 0.5, 0.8, 1)
        a = stats(os.path.join(d, "tm.k"))
        print("     입력: 사면체 %d · 부피 %.6g · 뒤집힌 %d · 최소 J %.4f · 0.2 밑 %d" % (a["n"], a["vol"], a["inv"], a["jmin"], a["bad"]))
        for mode in ("node", "face"):
            name = cfg(d, "t_%s.yaml" % mode, "tm.k", "ring_mode: %s\n" % mode)
            rc, out = run(binary, d, "tetremesh", name)
            outk = os.path.join(d, name[:-5] + ".k")
            b = stats(outk) if rc == 0 and os.path.exists(outk) else None
            invariants("%s 고리" % mode, a, b, rc, out)

        print("L-4  안쪽 절점 넷을 크게 민 Kuhn 4³ — 매끄럽게 하기가 엉킴을 여러 걸음에 푼다(node 고리 · 나눔 끔)")
        kuhn_box(os.path.join(d, "k4.k"), 4, 0.0, 1)
        L = open(os.path.join(d, "k4.k")).read().split("\n")
        at = L.index("*NODE")
        for (i, j, k), xyz in (((3, 1, 2), (3.3132, 1.6288, 1.2827)), ((2, 3, 1), (1.1486, 2.8321, 0.235)),
                               ((1, 2, 2), (1.8101, 1.9089, 1.4756)), ((2, 3, 3), (1.704, 2.8693, 3.2298))):
            q = 1 + i + 5 * (j + 5 * k)
            L[at + q] = "%8d%16.9e%16.9e%16.9e" % (q, *xyz)
        open(os.path.join(d, "k4.k"), "w").write("\n".join(L))
        a = stats(os.path.join(d, "k4.k"))
        rc, out = run(binary, d, "tetremesh", cfg(d, "k4n.yaml", "k4.k", "ring_mode: node\nimprove:\n  allow_subdivide: false\n"))
        b = stats(os.path.join(d, "k4n.k")) if rc == 0 and os.path.exists(os.path.join(d, "k4n.k")) else None
        if invariants("node 고리 · 나눔 끔", a, b, rc, out):
            check("뒤집힌 사면체 %d → %d · 최소 J %.4f → %.4f(다 풀렸다 — 0 · 양)" % (a["inv"], b["inv"], a["jmin"], b["jmin"]),
                  a["inv"] > 0 and b["inv"] == 0 and b["jmin"] > 0)

        print("L-5  절점 차례를 뒤집은 사면체 셋 — 방향이 어긋난 둘레는 건드리지 않는다")
        kuhn_box(os.path.join(d, "rev.k"), 6, 0.45, 5)
        L = open(os.path.join(d, "rev.k")).read().split("\n")
        e0 = L.index("*ELEMENT_SOLID")
        for e in (100, 500, 900):
            f = L[e0 + e].split()
            f[3], f[4] = f[4], f[3]
            L[e0 + e] = "".join("%8s" % x for x in f)
        open(os.path.join(d, "rev.k"), "w").write("\n".join(L))
        a = stats(os.path.join(d, "rev.k"))
        for mode in ("node", "face"):
            for sub in ("true", "false"):
                tag = "%s 고리 · allow_subdivide %s" % (mode, sub)
                name = cfg(d, "r_%s_%s.yaml" % (mode, sub), "rev.k", "ring_mode: %s\nimprove:\n  allow_subdivide: %s\n" % (mode, sub))
                rc, out = run(binary, d, "tetremesh", name)
                outk = os.path.join(d, name[:-5] + ".k")
                b = stats(outk) if rc == 0 and os.path.exists(outk) else None
                if invariants(tag, a, b, rc, out):
                    check("%s — 뒤집은 셋은 남는다(뒤집힌 %d → %d)" % (tag, a["inv"], b["inv"]), b["inv"] >= 3)
    finally:
        shutil.rmtree(d, ignore_errors=True)

    print()
    if FAILS:
        print("FAIL %d  (OK %d)" % (len(FAILS), len(OKS)))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
