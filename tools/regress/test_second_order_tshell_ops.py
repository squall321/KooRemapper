#!/usr/bin/env python3
# 2차 솔리드 · 두께 셸을 disconnect · unfold 가 맞게 나누거나 거절하는지 수치로 재는 회귀 시험(2026-12-04 「2차 · 두께 셸 기존 결함」)
"""2차 솔리드 · 두께 셸 — disconnect · unfold 의 기존 결함(2026-12-04 · 사용자 결정 「2차 · 두께 셸 기존 결함」).

왜 이 시험이 있나.

  disconnect(mefem · czm)는 붙은 면의 **코너**만 PID 마다 나눴다 — 2차 솔리드(ELFORM 23 맨 두 카드 · `_H20` · ELFORM 16 사면체)의 중간절점은
  두 파트에 그대로 묶였고, 고친 카드를 코너 여덟의 한 줄로 써 20 절점 카드가 깨졌다(rc 0 · `_H20` 은 rc 1). 두께 셸(*ELEMENT_TSHELL)은
  쓰기가 지우기만 알아 옛 절점에 그대로 묶였고 새 절점은 아무 요소도 안 쓰는 채 묶음 · 접착 요소에만 들었다(rc 0). mode full 은 두께 셸을
  *ELEMENT_SOLID 로 옮겨 쓰고 같은 SECID 의 *SECTION_SOLID_PERI 를 더했다(SECID 가 둘). unfold 는 ELFORM 23 맨 카드를 코너 여덟으로 썼다.

무엇을 보나(신탁은 이 시험이 덱 절점 좌표로 따로 잰다).
  D-1 ★mefem · ELFORM 23 맨 두 카드 — 두 요소가 절점을 하나도 나눠 쓰지 않는다 · 둘째 요소 카드가 Card 1(EID PID) + 열 칸 두 줄 ·
      새 중간절점 넷이 새 코너로 잰 모서리 가운데(1e-9) · 묶음 여덟(코너 넷 + 중간절점 넷)이 같은 자리 절점 둘씩
  D-1b ★mefem · `_H20` 변형 — 같은 셈 · 키워드 그대로(예전엔 rc 1)
  D-1c ★mefem · ELFORM 16 10 절점 사면체 둘 — 붙은 면의 중간절점 셋도 나눈다
  D-1d ★mefem · 4 절점 사면체 둘 — 붙은 면을 찾는다(예전엔 면 열쇠가 셋째 절점 차례에 따라 갈려 「no inter-part faces found」 — 기존 결함)
  D-2 ★czm · 2차 붙은 면 — 중간절점까지 접착 요소로 묶는다(2026-12-04 사용자 결정 「권고 없던 셋 — 셋 다 짓는다」 · 같은 날 앞 판은
      rc 1 · 그 앞은 코너만 나눠 중간절점이 묶인 채). LS-DYNA 접착 요소는 1차(8 절점 ELFORM 19 · 쐐기 21)뿐이라 2차 면을 그 면의 절점만으로
      나눈다 — 육면체 면은 코너 삼각형 넷 + 가운데 사각형 하나, 사면체 면은 삼각형 넷. 조각마다 아래 넷 · 위 넷이 낮은 · 높은 PID 요소의
      절점이고 짝(1-5 … 4-8)이 같은 자리 · 감김이 낮은 쪽에서 높은 쪽으로(법선 · 두 요소 중심 차 > 0) · 넓이 합이 면 넓이(1e-9) · 안쪽
      모서리는 거꾸로 두 번 · 바깥 모서리는 한 번(면의 절점 여덟 · 여섯을 다 돈다) · 삼각형은 N3 = N4 · N7 = N8(Vol_I 쐐기 접착 차례) ·
      info --strict rc 0
  D-2b _H20 · D-2c 10 절점 사면체 · D-2d L 자 세 파트(한 모서리를 셋이 나눠 쓴다 — 조각이 맞는 두 요소에 붙는다)
  D-2e 1차 · 2차가 맞붙은 면 → rc 1 · D-2f 코너만 같이 쓰고 중간절점을 따로 가진 2차 둘 → rc 1(짝을 못 정한다)
  D-3 ★mefem · 두께 셸 — 두께 셸 카드가 새 절점을 쓴다(솔리드와 절점을 나눠 쓰지 않는다) · 새 절점이 다 쓰인다
  D-3b ★czm · 두께 셸 — 접착 요소의 위 넷이 두께 셸의 새 절점 · 아래 넷이 솔리드의 절점
  D-4 ★full · 두께 셸 → 그 파트만 건너뛰고 경고(rc 0 · 2026-12-04 사용자 결정 「건너뛰고 경고」 — 예전엔 rc 1)
  U-1 ★unfold · ELFORM 23 맨 카드 · U-2 `_H20` — 펼친 뒤 모서리 가운데에 중간절점을 다시 둔다(같은 번호 · 1e-7 · 2026-12-04 사용자 결정 —
      55fd560b 는 rc 1 · 그 앞은 코너 여덟의 한 줄 카드 rc 0) · U-3 코너 차례를 돌린 카드도 펼친 카드의 모서리에 맞게

usage: test_second_order_tshell_ops.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
EDGES_HEX = ((0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7))
EDGES_TET = ((0, 1), (1, 2), (2, 0), (1, 3), (2, 3), (0, 3))   # 매뉴얼 차례(Vol_I 그림 19-31) — N8 = 2-4 · N9 = 3-4 · N10 = 1-4


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-500:]))
    print("  %-96s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


def read(path):
    return open(path, encoding="utf-8", errors="replace").read()


def parse(path, nper=20):
    """(절점 번호 → 좌표, 요소 번호 → (키워드, PID, 절점 목록), *SET_NODE_LIST 묶음들) — 고정 8 칸 덱.
    요소 카드 — 칸이 둘(EID PID)인 줄은 두 줄 꼴의 머리다: 뒤 줄에서 절점 nper 개를 모은다. 그 밖은 한 줄 꼴(EID PID N1-N8)."""
    nodes, elems, sets = {}, {}, []
    kw = None
    lines = read(path).split("\n")
    i = 0
    while i < len(lines):
        l = lines[i]
        if l.startswith("*"):
            kw = l.split()[0].upper()
            if kw == "*SET_NODE_LIST":
                data = []
                i += 1
                while i < len(lines) and not lines[i].startswith("*"):
                    if lines[i].strip() and not lines[i].startswith("$"):
                        data.append(lines[i])
                    i += 1
                sets.append([int(x) for row in data[1:] for x in row.split()])
                kw = None
                continue
            i += 1
            continue
        if not l.strip() or l.startswith("$"):
            i += 1
            continue
        if kw == "*NODE":
            nodes[int(l[:8])] = tuple(float(l[8 + 16 * q:24 + 16 * q]) for q in range(3))
        elif kw and kw.startswith("*ELEMENT"):
            nums = [int(l[k:k + 8]) for k in range(0, len(l.rstrip()), 8)]
            if len(nums) == 2:
                ns = []
                while len(ns) < nper and i + 1 < len(lines) and not lines[i + 1].startswith("*"):
                    i += 1
                    if lines[i].strip() and not lines[i].startswith("$"):
                        ns += [int(lines[i][k:k + 8]) for k in range(0, len(lines[i].rstrip()), 8)]
                elems[nums[0]] = (kw, nums[1], ns)
            else:
                elems[nums[0]] = (kw, nums[1], nums[2:])
        i += 1
    return nodes, elems, sets


def deck_two(kind):
    """두 요소(PID 1 · 2)가 z=1 면을 나눠 쓰는 덱. kind: q(ELFORM 23 맨 두 카드) · h20(둘째를 `_H20`) · t(둘째를 *ELEMENT_TSHELL) · tet(10 절점 사면체 둘)."""
    co = {}
    L = ["*KEYWORD", "*NODE"]
    if kind in ("tet", "tet4"):
        base = {1: (0, 0, 0), 2: (1, 0, 0), 3: (0, 1, 0), 4: (0, 0, 1), 5: (1, 1, 1)}
        co.update(base)
        tets = [[1, 2, 3, 4], [2, 3, 4, 5]]   # 면 2-3-4 를 나눠 쓴다
        mids, nid = {}, [100]

        def mid(a, b):
            k = tuple(sorted((a, b)))
            if k not in mids:
                nid[0] += 1
                mids[k] = nid[0]
                co[nid[0]] = tuple((co[a][q] + co[b][q]) / 2 for q in range(3))
            return mids[k]
        alls = [t + [mid(t[a], t[b]) for a, b in EDGES_TET] for t in tets]
        L += ["%8d%16.6f%16.6f%16.6f" % (n, *co[n]) for n in sorted(co)]
        L += ["*ELEMENT_SOLID"]
        if kind == "tet":
            for e, a in enumerate(alls, 1):
                L += ["%8d%8d" % (e, e), "".join("%8d" % v for v in a)]
            secs = [("*SECTION_SOLID", 1, 16), ("*SECTION_SOLID", 2, 16)]
        else:   # 4 절점 사면체(옛 한 줄 꼴 — N4 를 넷째 칸부터 겹친다) · ELFORM 10
            for e, t4 in enumerate(tets, 1):
                L += ["%8d%8d" % (e, e) + "".join("%8d" % v for v in t4 + [t4[3]] * 4)]
            secs = [("*SECTION_SOLID", 1, 10), ("*SECTION_SOLID", 2, 10)]
    else:
        co.update({1: (0, 0, 0), 2: (1, 0, 0), 3: (1, 1, 0), 4: (0, 1, 0), 5: (0, 0, 1), 6: (1, 0, 1), 7: (1, 1, 1), 8: (0, 1, 1),
                   9: (0, 0, 2), 10: (1, 0, 2), 11: (1, 1, 2), 12: (0, 1, 2)})
        h1, h2 = [1, 2, 3, 4, 5, 6, 7, 8], [5, 6, 7, 8, 9, 10, 11, 12]
        mids, nid = {}, [100]

        def mid(a, b):
            k = tuple(sorted((a, b)))
            if k not in mids:
                nid[0] += 1
                mids[k] = nid[0]
                co[nid[0]] = tuple((co[a][q] + co[b][q]) / 2 for q in range(3))
            return mids[k]
        if kind in ("q", "h20", "mix", "mix2", "qsep"):
            a1 = h1 + [mid(h1[a], h1[b]) for a, b in EDGES_HEX]
            if kind == "qsep":   # 둘째 요소는 붙은 면의 중간절점도 제 것(같은 자리 · 다른 번호)
                mids.clear()
            a2 = h2 + [mid(h2[a], h2[b]) for a, b in EDGES_HEX]
        L += ["%8d%16.6f%16.6f%16.6f" % (n, *co[n]) for n in sorted(co)]
        if kind in ("q", "qsep"):
            L += ["*ELEMENT_SOLID", "%8d%8d" % (1, 1), "".join("%8d" % v for v in a1[:10]), "".join("%8d" % v for v in a1[10:]),
                  "%8d%8d" % (2, 2), "".join("%8d" % v for v in a2[:10]), "".join("%8d" % v for v in a2[10:])]
            secs = [("*SECTION_SOLID", 1, 23), ("*SECTION_SOLID", 2, 23)]
        elif kind == "mix":   # 둘째는 1차 육면체(코너만 같이 쓴다)
            L += ["*ELEMENT_SOLID", "%8d%8d" % (1, 1), "".join("%8d" % v for v in a1[:10]), "".join("%8d" % v for v in a1[10:]),
                  "%8d%8d" % (2, 2) + "".join("%8d" % v for v in h2)]
            secs = [("*SECTION_SOLID", 1, 23), ("*SECTION_SOLID", 2, 1)]
        elif kind == "mix2":   # 차례를 바꿔 — 첫째(낮은 EID)가 1차
            L += ["*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % v for v in h1),
                  "%8d%8d" % (2, 2), "".join("%8d" % v for v in a2[:10]), "".join("%8d" % v for v in a2[10:])]
            secs = [("*SECTION_SOLID", 1, 1), ("*SECTION_SOLID", 2, 23)]
        elif kind == "h20":
            L += ["*ELEMENT_SOLID", "%8d%8d" % (1, 1), "".join("%8d" % v for v in a1[:10]), "".join("%8d" % v for v in a1[10:]),
                  "*ELEMENT_SOLID_H20", "%8d%8d" % (2, 2), "".join("%8d" % v for v in a2[:10]), "".join("%8d" % v for v in a2[10:])]
            secs = [("*SECTION_SOLID", 1, 23), ("*SECTION_SOLID", 2, 23)]
        else:
            L += ["*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % v for v in h1),
                  "*ELEMENT_TSHELL", "%8d%8d" % (2, 2) + "".join("%8d" % v for v in h2)]
            secs = [("*SECTION_SOLID", 1, 1), ("*SECTION_TSHELL", 2, 1)]
    L += ["*PART", "p1", "%10d%10d%10d" % (1, 1, 1), "*PART", "p2", "%10d%10d%10d" % (2, 2, 1)]
    for kw, s, e in secs:
        L += [kw, "%10d%10d" % (s, e)]
    L += ["*MAT_ELASTIC", "%10d%10.3e%10.1f%10.2f" % (1, 7.85e-9, 210000.0, 0.3), "*END"]
    return "\n".join(L) + "\n"


def deck_l3():
    """L 자로 붙은 20 절점 육면체 셋 — E1(PID 1) x 0-1 · E2(PID 2) x 1-2 · E3(PID 3) x 1-2 를 z 1-2 에. 붙은 면은 1|2(x=1) · 2|3(z=1) 둘이고
    모서리 x=1 · z=1 은 셋이 나눠 쓴다(그 절점은 PID 1 이 원래 번호를 지키고 2 · 3 은 새 절점 — 낮은 쪽 요소의 번호가 이미 바뀐 채다)."""
    co, mids, nxt = {}, {}, [100]

    def nid(ix, iy, iz):
        n = 1 + ix + 3 * iy + 6 * iz
        co[n] = (float(ix), float(iy), float(iz))
        return n

    def mid(a, b):
        k = tuple(sorted((a, b)))
        if k not in mids:
            nxt[0] += 1
            mids[k] = nxt[0]
            co[nxt[0]] = tuple((co[a][q] + co[b][q]) / 2 for q in range(3))
        return mids[k]
    cards = []
    for e, (x0, z0) in enumerate(((0, 0), (1, 0), (1, 1)), 1):
        c = [nid(x0, 0, z0), nid(x0 + 1, 0, z0), nid(x0 + 1, 1, z0), nid(x0, 1, z0),
             nid(x0, 0, z0 + 1), nid(x0 + 1, 0, z0 + 1), nid(x0 + 1, 1, z0 + 1), nid(x0, 1, z0 + 1)]
        a = c + [mid(c[i], c[j]) for i, j in EDGES_HEX]
        cards += ["%8d%8d" % (e, e), "".join("%8d" % v for v in a[:10]), "".join("%8d" % v for v in a[10:])]
    L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (n, *co[n]) for n in sorted(co)] + ["*ELEMENT_SOLID"] + cards
    for p in (1, 2, 3):
        L += ["*PART", "p%d" % p, "%10d%10d%10d" % (p, p, 1), "*SECTION_SOLID", "%10d%10d" % (p, 23)]
    L += ["*MAT_ELASTIC", "%10d%10.3e%10.1f%10.2f" % (1, 7.85e-9, 210000.0, 0.3), "*END"]
    return "\n".join(L) + "\n"


def czm_checks(name, binary, d, rc, out, got, nsolid, want):
    """want — {(낮은 EID, 높은 EID): (조각 수, 면 절점 수, 면 넓이)}. 접착 요소마다 아래 넷 · 위 넷이 어느 솔리드의 절점인지 · 짝 자리 ·
    감김 · 넓이 · 덮음(안쪽 모서리 거꾸로 두 번 · 바깥 모서리 한 번)을 덱 좌표로 따로 잰다."""
    if not check("★%s — rc 0" % name, rc == 0 and got is not None, out[-300:]):
        return
    nodes, elems, _sets = got
    sol = {e: v for e, v in elems.items() if e <= nsolid}
    coh = {e: v for e, v in elems.items() if e > nsolid}
    check("%s 솔리드끼리 절점을 하나도 나눠 쓰지 않는다" % name,
          all(not (set(sol[a][2]) & set(sol[b][2])) for a in sol for b in sol if a < b), sol)

    def cen(e):
        ps = [nodes[n] for n in sol[e][2]]
        return [sum(p[q] for p in ps) / len(ps) for q in range(3)]
    groups, bad = {}, []
    for e, (_kw, _pid, ns) in sorted(coh.items()):
        lo = [s for s, v in sol.items() if set(ns[:4]) <= set(v[2])]
        hi = [s for s, v in sol.items() if set(ns[4:8]) <= set(v[2])]
        same = all(n in nodes and nodes[ns[i]] == nodes[ns[i + 4]] for i, n in enumerate(ns[:4]))
        tri = ns[2] == ns[3]
        shape = (ns[6] == ns[7]) if tri else len(set(ns[:4])) == 4 and len(set(ns[4:8])) == 4
        if len(lo) != 1 or len(hi) != 1 or sol[lo[0]][1] >= sol[hi[0]][1] or not same or not shape:
            bad.append((e, ns, lo, hi, same, shape))
            continue
        groups.setdefault((lo[0], hi[0]), []).append(ns)
    check("★%s 접착 요소마다 아래 넷 = 낮은 PID 요소 · 위 넷 = 높은 PID 요소의 절점 · 짝(1-5 … 4-8)이 같은 자리 · 삼각형은 N3 = N4 · N7 = N8"
          % name, not bad and set(groups) == set(want), (bad, sorted(groups)))
    for (lo, hi), (npiece, nface, area) in sorted(want.items()):
        ps = groups.get((lo, hi), [])
        dirv = [b - a for a, b in zip(cen(lo), cen(hi))]
        areas, dots, half = [], [], {}
        for ns in ps:
            poly = list(dict.fromkeys(ns[:4]))
            nv = [0.0, 0.0, 0.0]
            for k in range(len(poly)):   # 뉴얼 — 넓이 벡터의 두 배
                p, q = nodes[poly[k]], nodes[poly[(k + 1) % len(poly)]]
                nv = [nv[0] + (p[1] - q[1]) * (p[2] + q[2]), nv[1] + (p[2] - q[2]) * (p[0] + q[0]), nv[2] + (p[0] - q[0]) * (p[1] + q[1])]
            areas.append(sum(v * v for v in nv) ** 0.5 / 2)
            dots.append(sum(a * b for a, b in zip(nv, dirv)))
            for k in range(len(poly)):
                half[(poly[k], poly[(k + 1) % len(poly)])] = half.get((poly[k], poly[(k + 1) % len(poly)]), 0) + 1
        bnd = [h for h in half if (h[1], h[0]) not in half]
        inner_ok = all(c == 1 for c in half.values())
        ring = {a for a, _ in bnd} == {b for _, b in bnd} and len(bnd) == nface and len({a for a, _ in bnd}) == nface
        bottom = {n for ns in ps for n in ns[:4]}
        shared = {n for n in sol[lo][2] if nodes[n] in {nodes[m] for m in sol[hi][2]}}
        check("★%s 면 %d|%d — 조각 %d 개(%d) · 넓이 합 %.12g(면 %.12g · 1e-9) · 모두 양수" % (name, lo, hi, len(ps), npiece, sum(areas), area),
              len(ps) == npiece and abs(sum(areas) - area) <= 1e-9 and min(areas, default=0) > 1e-12, areas)
        check("★%s 면 %d|%d — 감김이 낮은 쪽에서 높은 쪽으로(법선 · 중심 차 최소 %.3g > 0)" % (name, lo, hi, min(dots, default=0)),
              dots and min(dots) > 0, dots)
        check("★%s 면 %d|%d — 덮음: 안쪽 모서리는 거꾸로 두 번 · 바깥 모서리 %d 개가 면 절점 %d 개를 한 바퀴(아래 절점 = 두 요소가 같은 자리에 둔 절점)"
              % (name, lo, hi, len(bnd), nface), inner_ok and ring and bottom == shared and len(shared) == nface,
              (half, bnd, sorted(bottom), sorted(shared)))
    o = os.path.join(d, "o.k")
    src, so = run(binary, d, "info", "--strict", o)
    check("%s info --strict rc 0" % name, src == 0, so[-300:])


def dc(binary, root, tag, kind, mode):
    nper = 10 if kind == "tet" else 20
    d = os.path.join(root, tag)
    os.makedirs(d)
    write(os.path.join(d, "m.k"), deck_l3() if kind == "l3" else deck_two(kind))
    write(os.path.join(d, "d.yaml"), "base_model: m.k\noutput: o\noperations:\n  - type: disconnect\n    mode: %s\n    target_pid: 0\n"
                                     "    failure_strain: 0.085\n" % mode)
    rc, out = run(binary, d, "disconnect", "d.yaml")
    o = os.path.join(d, "o.k")
    return d, rc, out, (parse(o, nper) if rc == 0 and os.path.exists(o) else None), os.path.exists(o)


def quad_checks(name, rc, out, got, edges, nc, want_groups, kw2):
    if not check("★%s — rc 0" % name, rc == 0 and got is not None, out[-300:]):
        return
    nodes, elems, sets = got
    e1, e2 = elems.get(1), elems.get(2)
    ok_shape = e1 and e2 and len(e1[2]) == nc + len(edges) and len(e2[2]) == nc + len(edges) and e2[0] == kw2
    check("%s 두 요소 모두 절점 %d 개 카드 · 둘째 키워드 %s" % (name, nc + len(edges), kw2), ok_shape, (e1, e2))
    if not ok_shape:
        return
    check("★%s 두 요소가 절점을 하나도 나눠 쓰지 않는다(붙은 면의 중간절점까지 나눴다)" % name, not (set(e1[2]) & set(e2[2])), set(e1[2]) & set(e2[2]))
    a2 = e2[2]
    dev = [max(abs(nodes[a2[nc + k]][q] - (nodes[a2[a]][q] + nodes[a2[b]][q]) / 2) for q in range(3)) for k, (a, b) in enumerate(edges)]
    check("★%s 둘째 요소의 중간절점 %d 개가 그 코너로 잰 모서리 가운데(최대 %.2g ≤ 1e-9) · 절점이 다 정의됐다" % (name, len(dev), max(dev)),
          max(dev) <= 1e-9 and all(n in nodes for n in e1[2] + e2[2]), dev)
    pairs = [s for s in sets if len(s) == 2 and nodes[s[0]] == nodes[s[1]]]
    check("%s 묶음 %d 개 — 같은 자리 절점 둘씩" % (name, want_groups), len(sets) == want_groups and len(pairs) == want_groups, sets)


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="so_ts_")
    try:
        print("[D disconnect — 2차 솔리드]")
        d, rc, out, got, _ = dc(binary, root, "q", "q", "mefem")
        quad_checks("D-1 mefem ELFORM 23 맨 두 카드", rc, out, got, EDGES_HEX, 8, 8, "*ELEMENT_SOLID")
        if got:
            t = read(os.path.join(d, "o.k"))
            m = re.search(r"\n       2       2\n((?:[ \d]{80}\n){2})", t)
            check("D-1 둘째 카드가 Card 1(EID PID) + 열 칸 두 줄 꼴(코너 여덟의 한 줄이 아니다)", bool(m), t[t.find("*ELEMENT_SOLID"):][:400])
        d, rc, out, got, _ = dc(binary, root, "h20", "h20", "mefem")
        quad_checks("D-1b mefem _H20 변형", rc, out, got, EDGES_HEX, 8, 8, "*ELEMENT_SOLID_H20")
        d, rc, out, got, _ = dc(binary, root, "tet", "tet", "mefem")
        quad_checks("D-1c mefem ELFORM 16 사면체", rc, out, got, EDGES_TET, 4, 6, "*ELEMENT_SOLID")
        d, rc, out, got, _ = dc(binary, root, "tet4", "tet4", "mefem")
        if check("★D-1d mefem 4 절점 사면체 둘 — 붙은 면을 찾는다(rc 0 · 예전엔 면 열쇠가 갈려 「no inter-part faces found」)",
                 rc == 0 and got is not None, out[-300:]):
            _n, el, sets = got
            check("D-1d 두 요소가 절점을 나눠 쓰지 않는다 · 묶음 셋", not (set(el[1][2]) & set(el[2][2])) and len(sets) == 3, (el, sets))
        # 2026-12-04 사용자 결정 「권고 없던 셋 — 셋 다 짓는다」 — czm 도 2차 붙은 면의 중간절점까지 묶는다(같은 날 앞 판은 rc 1)
        d, rc, out, got, _ = dc(binary, root, "qczm", "q", "czm")
        czm_checks("D-2 czm ELFORM 23 맨 두 카드", binary, d, rc, out, got, 2, {(1, 2): (5, 8, 1.0)})
        d, rc, out, got, _ = dc(binary, root, "h20czm", "h20", "czm")
        czm_checks("D-2b czm _H20", binary, d, rc, out, got, 2, {(1, 2): (5, 8, 1.0)})
        d, rc, out, got, _ = dc(binary, root, "tetczm", "tet", "czm")
        czm_checks("D-2c czm ELFORM 16 사면체", binary, d, rc, out, got, 2, {(1, 2): (4, 6, 3 ** 0.5 / 2)})
        d, rc, out, got, _ = dc(binary, root, "l3czm", "l3", "czm")
        czm_checks("D-2d czm L 자 세 파트", binary, d, rc, out, got, 3, {(1, 2): (5, 8, 1.0), (2, 3): (5, 8, 1.0)})
        for tag, kind in (("mixczm", "mix"), ("mix2czm", "mix2")):
            d, rc, out, got, exists = dc(binary, root, tag, kind, "czm")
            check("★D-2e czm · 1차 · 2차가 맞붙은 면(%s) → rc 1 · 산출 없음 · 「1차 솔리드가 맞붙은 면」"
                  % ("2차가 낮은 EID" if kind == "mix" else "1차가 낮은 EID"),
                  rc == 1 and not exists and "1차 솔리드가 맞붙은 면" in out, (rc, exists, out[-300:]))
        d, rc, out, got, exists = dc(binary, root, "sepczm", "qsep", "czm")
        check("★D-2f czm · 중간절점을 따로 가진 2차 둘 → rc 1 · 산출 없음 · 「중간절점은 따로 가졌다」",
              rc == 1 and not exists and "중간절점은 따로 가졌다" in out, (rc, exists, out[-300:]))

        print("[D disconnect — 두께 셸]")
        d, rc, out, got, _ = dc(binary, root, "t", "t", "mefem")
        if check("★D-3 mefem 두께 셸 — rc 0", rc == 0 and got is not None, out[-300:]):
            nodes, elems, sets = got
            e1, e2 = elems[1], elems[2]
            used = set(e1[2]) | set(e2[2])
            new = {n for s in sets for n in s} - set(range(1, 13))
            check("★D-3 두께 셸 카드가 새 절점을 쓴다 — 솔리드와 나눠 쓰는 절점 없음 · 키워드 *ELEMENT_TSHELL",
                  e2[0] == "*ELEMENT_TSHELL" and not (set(e1[2]) & set(e2[2])), (e1, e2))
            check("D-3 새 절점 %d 개가 모두 요소에 쓰인다(묶음에만 든 고아가 없다) · 묶음 넷" % len(new),
                  len(new) == 4 and new <= used and len(sets) == 4, (sorted(new), sorted(used)))
        d, rc, out, got, _ = dc(binary, root, "tczm", "t", "czm")
        if check("★D-3b czm 두께 셸 — rc 0", rc == 0 and got is not None, out[-300:]):
            nodes, elems, sets = got
            coh = [v for k, v in elems.items() if k not in (1, 2)]
            ok = len(coh) == 1 and set(coh[0][2][:4]) <= set(elems[1][2]) and set(coh[0][2][4:8]) <= set(elems[2][2]) \
                and not (set(elems[1][2]) & set(elems[2][2]))
            check("★D-3b 접착 요소의 아래 넷이 솔리드 · 위 넷이 두께 셸의 새 절점(두께 셸이 붙어 있다)", ok, (coh, elems.get(2)))
        d, rc, out, got, exists = dc(binary, root, "tfull", "t", "full")
        # 2026-12-04 사용자 결정 「건너뛰고 경고」 — 두께 셸 파트는 건너뛰고 경고 한 줄(그 파트만 · rc 0 — 예전엔 op 전체 rc 1)
        txt = read(os.path.join(d, "o.k")) if exists else ""
        src = read(os.path.join(d, "m.k"))
        tcard = [l for l in src.split("\n") if l.startswith("%8d%8d" % (2, 2))]
        peri = [l[:10].strip() for k, l in enumerate(txt.split("\n")) if k > 0 and txt.split("\n")[k - 1].startswith("$#  secid")]
        check("★D-4 full · 두께 셸 → rc 0 · [WARN] 「건너뛰었다」 · 두께 셸 카드 원문 그대로 · *SECTION_TSHELL 2 그대로 · PERI 는 솔리드 섹션 1 만",
              rc == 0 and "건너뛰었다" in out and tcard and tcard[0] in txt.split("\n") and "*SECTION_TSHELL" in txt and peri == ["1"],
              (rc, out[-300:], peri))

        print("[U unfold — 2차 솔리드]")
        d = os.path.join(root, "u")
        os.makedirs(d)
        run(binary, d, "generate", "--dim-i", "20", "--dim-j", "5", "arc", "demo")
        L = read(os.path.join(d, "demo_bent.k")).split("\n")
        xyz, kw = {}, None
        for l in L:
            if l.startswith("*"):
                kw = l.split()[0]
                continue
            if kw == "*NODE" and l.strip() and not l.startswith("$"):
                xyz[int(l[:8])] = [float(l[8 + 16 * q:24 + 16 * q]) for q in range(3)]
        i = next(k for k, l in enumerate(L) if l.startswith("*ELEMENT_SOLID"))
        data, j = [], i + 1
        while len(data) < 3:
            if not L[j].startswith("$") and L[j].strip():
                data.append(j)
            j += 1
        nid, extra, blk = max(xyz) + 1000, [], ["*ELEMENT_SOLID"]
        for jj in data:
            t = L[jj].split()
            c = [int(x) for x in t[2:10]]
            allv = list(c)
            for a, b in EDGES_HEX:
                nid += 1
                extra.append("%8d%16.6f%16.6f%16.6f" % ((nid,) + tuple((xyz[c[a]][q] + xyz[c[b]][q]) / 2 for q in range(3))))
                allv.append(nid)
            blk += ["%8d%8d" % (int(t[0]), 77), "".join("%8d" % v for v in allv[:10]), "".join("%8d" % v for v in allv[10:])]
        for jj in reversed(data):
            del L[jj]
        k = L.index("*NODE") + 1
        while not L[k].startswith("*"):
            k += 1
        L[k:k] = extra
        end = L.index("*END")
        L[end:end] = blk + ["*PART", "p77", "%10d%10d%10d" % (77, 77, 1), "*SECTION_SOLID", "%10d%10d" % (77, 23)]
        write(os.path.join(d, "bent23.k"), "\n".join(L))
        # 2026-12-04 사용자 결정 「권고 없던 셋 — 셋 다 짓는다」 — 펼친 뒤 모서리 가운데에 중간절점을 다시 둔다(같은 번호 · 펼친 코너의 가운데)
        mids = set()
        cards23 = [blk[q:q + 3] for q in range(1, len(blk), 3)]
        for c in cards23:
            allv = [int(c[1][k:k + 8]) for k in range(0, 80, 8)] + [int(c[2][k:k + 8]) for k in range(0, 80, 8)]
            mids.update(allv[8:])
        # U-3 — 같은 요소를 코너 차례를 돌려(N2 N3 N4 N1 / N6 N7 N8 N5 · 중간절점도 그 모서리 차례로) 적은 굽은 덱: 펼친 요소의 코너 차례(격자
        #   차례)가 굽은 카드와 달라도 중간절점이 펼친 카드의 모서리에 맞게 다시 매겨져야 한다
        perm = [1, 2, 3, 0, 5, 6, 7, 4]
        rot_blk = ["*ELEMENT_SOLID"]
        for c in [blk[q:q + 3] for q in range(1, len(blk), 3)]:
            allv = [int(c[1][k:k + 8]) for k in range(0, 80, 8)] + [int(c[2][k:k + 8]) for k in range(0, 80, 8)]
            mid = {frozenset((allv[a], allv[b])): allv[8 + e] for e, (a, b) in enumerate(EDGES_HEX)}
            cn = [allv[p] for p in perm]
            nv = cn + [mid[frozenset((cn[a], cn[b]))] for a, b in EDGES_HEX]
            rot_blk += [c[0], "".join("%8d" % v for v in nv[:10]), "".join("%8d" % v for v in nv[10:])]
        write(os.path.join(d, "bent_rot.k"), read(os.path.join(d, "bent23.k")).replace("\n".join(blk), "\n".join(rot_blk)))
        for kwd, tag in (("*ELEMENT_SOLID", "23"), ("*ELEMENT_SOLID_H20", "h20"), ("*ELEMENT_SOLID", "rot")):   # 산출은 모두 `_H20`(2026-12-23)
            src = os.path.join(d, {"23": "bent23.k", "h20": "bent_h20.k", "rot": "bent_rot.k"}[tag])
            if tag == "h20":
                write(src, read(os.path.join(d, "bent23.k")).replace("\n".join(blk), "\n".join(["*ELEMENT_SOLID_H20"] + blk[1:])))
            rc, out = run(binary, d, "unfold", os.path.basename(src), "flat%s.k" % tag)
            o = read(os.path.join(d, "flat%s.k" % tag)) if rc == 0 else ""
            fx, rows, cur = {}, [], None
            for l in o.split("\n"):
                if l.startswith("*"):
                    cur = l.split()[0]
                    continue
                if not l.strip() or l.startswith("$"):
                    continue
                if cur == "*NODE":
                    fx[int(l[:8])] = [float(l[8 + 16 * q:24 + 16 * q]) for q in range(3)]
                elif cur == "*ELEMENT_SOLID_H20":
                    rows.append(l.rstrip())
            p77, q = [], 0
            while q < len(rows):
                f1 = [int(rows[q][k:k + 8]) for k in range(0, len(rows[q]), 8)]
                if len(f1) == 2 and q + 2 < len(rows) and f1[1] == 77:
                    nn = [int(rows[q + 1][k:k + 8]) for k in range(0, 80, 8)] + [int(rows[q + 2][k:k + 8]) for k in range(0, 80, 8)]
                    p77.append(nn)
                    q += 3
                elif len(f1) == 2:
                    q += 2
                else:
                    q += 1
            err = max((max(abs(fx[n[8 + e]][k] - (fx[n[a]][k] + fx[n[b]][k]) / 2) for k in range(3))
                       for n in p77 for e, (a, b) in enumerate(EDGES_HEX)), default=1.0)
            got = {v for n in p77 for v in n[8:]}
            check("★U-%s unfold · %s%s 20 절점 카드 셋 → rc 0 · 카드마다 20 절점 · 중간절점은 같은 번호(36)가 펼친 모서리 가운데(최대 차 %.1e ≤ 1e-7 — 좌표 글자 반올림)"
                  % ({"23": "1", "h20": "2", "rot": "3"}[tag], kwd, " (코너 차례를 돌린 카드)" if tag == "rot" else "", err),
                  rc == 0 and len(p77) == 3 and got == mids and err <= 1e-7, (rc, len(p77), len(got), out[-300:]))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL — %d 항 실패 / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f)
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
