#!/usr/bin/env python3
# 새 절점을 낳는 op(convert 넷 · elform 올림 · refine · split)이 새 절점을 부모 절점 규칙으로 세트 · 초기 속도 · SPC 절점 줄에 넣는지 보는 회귀 시험(사용자 결정 K23)
"""새 절점의 부모 절점 규칙(사용자 결정 K23 · 2026-12-14 — pyKooCAE 운영 시험 목록 K23 「TET4→TET10 변환으로 생긴 절점의 초기 속도」).

왜 이 시험이 있나.

  새 절점을 낳는 op 일곱(convert tet10 · hex20 · quad8 · tria6, elform 올림, refine 솔리드 · 셸, split)이 새 절점을 목록 절점 세트 ·
  `*INITIAL_VELOCITY_NODE` · `*BOUNDARY_SPC_NODE` 어디에도 넣지 않았다(rc 0 — 448b2dbc · hex20 은 바닥 고정 면의 새 중간절점 12 · 새 절점 33 모두 빠짐).
  고정 면의 중간절점이 풀리고 덱에 적은 낙하 속도가 새 절점에 없었다. 결정 — 「새 절점을 낳은 부모(모서리 두 끝 · refine · split 은 그 면 · 요소의
  꼭짓점)가 모두 든 목록 절점 세트에 새 절점을 넣고, *INITIAL_VELOCITY_NODE 는 부모 값의 평균으로 · *BOUNDARY_SPC_NODE 는 부모가 함께 막은 자유도로 줄을
  더한다. 그 세트를 *LOAD_NODE_SET 이 쓰면(총 힘이 커진다) 그 세트는 두고 경고, 그 밖의 절점 줄 카드(하중 점 · 이력 · 구속)와 범위 꼴 세트(GENERATE)는
  그대로 두고 경고 한 줄.」

기댓값은 바이너리와 따로 짓는다 — 새 절점의 부모를 입력 메시의 기하로 되짚는다(그 절점이 선 가장 작은 꼴 — 모서리 위면 두 끝 · 면 안이면 그 면 ·
요소 안이면 그 요소의 꼭짓점). 세트 2(바닥 · 셸은 y=0 가장자리)의 멤버 · 초기 속도(절점마다 다른 vz — 평균을 잰다) · SPC 자유도(바닥 절점마다 다른
자유도 — 교집합을 잰다)를 그 부모로 셈한다.

무엇을 보나.
  K-1 ★op 열여덟(convert 넷 · elform 17 · 23 솔리드 · 23 · 24 셸 · refine 1:2 육면체 · 사면체 · 사각 · 삼각 · 1:3 육면체 · 사각 · 삼각 · split z 2 · x 3)
       × 세트 둘 · IV · SPC — 세트 1(전체)에 새 절점 모두 · 세트 2 · IV 값 · SPC 자유도가 기댓값과 같다 · rc 0 · 되읽기 info --strict rc 0 ·
       요약 글 「<op>: 부모 절점 규칙 — 새 절점 N 개 · 목록 절점 세트 …」
  K-2 ★변형 — 같은 op 을 I10 덱(*KEYWORD I10=Y)으로 · 세트 꼴을 맨 *SET_NODE · _LIST_SMOOTH 로 바꿔(세트 2) 같은 기댓값
  K-3 ★*LOAD_NODE_SET 이 세트 2 를 쓰면 세트 2 는 그대로 · 경고(「*LOAD_NODE_SET 이 쓴다」) · 세트 1 은 넓힌다 / _ADD 로 품은 세트도 같다
  K-4 ★범위 꼴(*SET_NODE_LIST_GENERATE) · *LOAD_NODE_POINT · *DATABASE_HISTORY_NODE — 그대로 · 경고 한 줄씩
  K-5 ★인클루드의 세트 — 그대로 · 경고(flatten_includes 안내) / flatten_includes: true 면 넓힌다
  K-6 ★한 실행의 잇기 — split 뒤 split(부모가 앞 op 의 새 절점) · boundary 뒤 hex20(앞 op 이 덧붙인 SPC 세트를 넓힌다) · hex20 뒤
       boundary(뒤 op 이 지을 세트는 보지 않는다 — 두 걸음과 같다 · 사용자 결정 F3-2)
  K-7 ★IV 줄이 부모 일부에만 · ICID 가 다르면 줄 없이 경고 · SPC 는 부모 일부에만 있으면 함께 막은 자유도가 없어 줄 없음(말 없음)
  K-8 새 절점이 없는 op(elform 2)은 덱의 세트 · IV · SPC 줄이 입력과 같다
  K-9 ★인클루드(결정 B2) — 인클루드의 세트는 경고, 부모의 IV · SPC 절점 줄이 인클루드에만 있으면 주 덱에 새 블록으로 더한다 · 인클루드 파일은
       그대로 / 절점이 인클루드에만 있는 덱(RD 갈래의 인클루드 *NODE 읽기가 들어오면 지나간다 — 그 전에는 「정의되지 않은 절점」 rc 1)
  K-10 ★disconnect full · czm · mefem 의 사본(결정 A1) — 원 절점의 세트 · IV 값 · SPC 자유도를 그대로 받는다
  K-11 ★restack 의 새 층 경계면 절점(결정 A2) — 기둥 두 끝을 부모로 · IV 는 기둥 위 선형 보간 · 셸 층의 가운데 면 절점도
  K-12 ★boundary · rbe 의 2차 면(결정 D1) — 20 절점 육면체 · 8 절점 셸 덱에서 SPC 세트 · rbe2 세트(spider · face)에 고른 면의 중간절점 · rbe3 은 경고
  K-13 ★새 형상 op(결정 A4) — offset · cnrb2solid · cclip · tetremesh(tetgen) · replace · meshfix 의 경고 한 줄 · 원천 참조가 없으면 경고 없음 · cnrb2solid 는 바꾼
       CNRB 자신의 세트를 세지 않는다
  K-14 ★fillet 의 `_H8TOH20` → `_TET4TOTET10`(결정 A5) — 부모 절점이 목록 세트에 있으면 경고 · 없으면 경고 없음
  K-15 ★tetremesh localimprove 의 나눔 절점(결정 A3-2) — 원본 카드에 더할 것(세트 SID · 새 절점 수 · IV · SPC 줄 수)을 [WARN] 목록으로 · 산출은 메시만
  시작 판(8ebc61a9)에서 빨강 — 시험 끝에 센다.

usage: test_new_node_refs.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-700:]))
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


# ── 덱 짓기 ─────────────────────────────────────────────────────────────────
def f10(*v):
    return "".join("%10s" % x for x in v)


def iv_vz(n):
    return -1000.0 - 10.0 * n            # 절점마다 다른 속도 — 평균을 잰다


def spc_dofs(n):
    return (1, 1, 1, 0, 0, 0) if n % 2 else (1, 0, 1, 0, 0, 0)   # 바닥 절점마다 다른 자유도 — 교집합을 잰다


def mesh(kind):
    """(절점 {id: (x,y,z)}, 요소 [(eid, pid, [절점])], 바닥 판정 축) — 육면체 2×2×1 · 사면체 20 · 사각 판 2×2 · 삼각 판 8"""
    nid = lambda i, j, k: 1 + i + 3 * j + 9 * k
    if kind in ("hex", "tet"):
        nodes = {nid(i, j, k): (10.0 * i, 10.0 * j, 10.0 * k) for k in range(2) for j in range(3) for i in range(3)}
        els, e = [], 1
        for j in range(2):
            for i in range(2):
                c = [nid(i, j, 0), nid(i + 1, j, 0), nid(i + 1, j + 1, 0), nid(i, j + 1, 0),
                     nid(i, j, 1), nid(i + 1, j, 1), nid(i + 1, j + 1, 1), nid(i, j + 1, 1)]
                if kind == "hex":
                    els.append((e, 1, c)); e += 1
                    continue
                tets = [(0, 1, 3, 4), (1, 2, 3, 6), (1, 4, 5, 6), (3, 4, 6, 7), (1, 3, 4, 6)] if (i + j) % 2 == 0 else \
                       [(0, 1, 2, 5), (0, 2, 3, 7), (0, 4, 5, 7), (2, 5, 6, 7), (0, 2, 5, 7)]
                for t in tets:
                    q = [c[x] for x in t]
                    P = [nodes[x] for x in q]
                    a, b, w = ([P[m][r] - P[0][r] for r in range(3)] for m in (1, 2, 3))
                    vol = a[0] * (b[1] * w[2] - b[2] * w[1]) - a[1] * (b[0] * w[2] - b[2] * w[0]) + a[2] * (b[0] * w[1] - b[1] * w[0])
                    if vol < 0:
                        q[1], q[2] = q[2], q[1]
                    els.append((e, 1, q)); e += 1
        return nodes, els, 2
    sn = lambda i, j: 1 + i + 3 * j
    nodes = {sn(i, j): (10.0 * i, 10.0 * j, 0.0) for j in range(3) for i in range(3)}
    els, e = [], 1
    for j in range(2):
        for i in range(2):
            a, b, c, d = sn(i, j), sn(i + 1, j), sn(i + 1, j + 1), sn(i, j + 1)
            if kind == "quad":
                els.append((e, 1, [a, b, c, d])); e += 1
            else:
                els.append((e, 1, [a, b, c])); e += 1
                els.append((e, 1, [a, c, d])); e += 1
    return nodes, els, 1


def deck(kind, i10=False, set2kw="*SET_NODE_LIST", extra="", incl=None, cards=True):
    nodes, els, ax = mesh(kind)
    bottom = sorted(n for n, p in nodes.items() if abs(p[ax]) < 1e-9)
    w = 10 if i10 else 8
    L = ["*KEYWORD I10=Y" if i10 else "*KEYWORD", "*NODE"]
    L += ["%*d%16.6f%16.6f%16.6f" % (w, n, *p) for n, p in sorted(nodes.items())]
    solid = kind in ("hex", "tet")
    L.append("*ELEMENT_SOLID" if solid else "*ELEMENT_SHELL")
    for eid, pid, q in els:
        if solid:
            q8 = q if len(q) == 8 else q + [q[3]] * 4
        else:
            q8 = q if len(q) == 4 else q + [q[2]]
        L.append("".join("%*d" % (w, v) for v in [eid, pid] + q8))
    L += ["*PART", "part", f10(1, 1, 1)]
    if solid:
        L += ["*SECTION_SOLID", f10(1, 1 if kind == "hex" else 10)]
    else:
        L += ["*SECTION_SHELL", f10(1, 16 if kind == "quad" else 2), f10("1.0", "1.0", "1.0", "1.0")]
    L += ["*MAT_ELASTIC", f10(1, "7.85E-09", "210000", "0.3")]
    if cards:
        allids = sorted(nodes)
        L += ["*SET_NODE_LIST_TITLE", "all nodes", f10(1, "0.0", "0.0", "0.0", "0.0")]
        L += [f10(*allids[k:k + 8]) for k in range(0, len(allids), 8)]
        if incl is None:
            L += [set2kw, f10(2, "0.0", "0.0", "0.0", "0.0")] + [f10(*bottom[k:k + 8]) for k in range(0, len(bottom), 8)]
        L += ["*INITIAL_VELOCITY_NODE"] + [f10(n, "0.0", "0.0", "%.1f" % iv_vz(n)) for n in allids]
        L += ["*BOUNDARY_SPC_NODE"] + [f10(n, 0, *spc_dofs(n)) for n in bottom]
    if incl:
        L += ["*INCLUDE", incl]
    L += [extra] if extra else []
    L.append("*END")
    return "\n".join(L) + "\n", nodes, els, bottom


# ── 읽기 · 기댓값 ────────────────────────────────────────────────────────────
def kwof(l):
    return l.split()[0].upper().rstrip("+-%")


def parse(path):
    lines = open(path, encoding="utf-8", errors="replace").read().split("\n")
    w = 10 if any(l.upper().replace(" ", "").startswith("*KEYWORDI10=Y") for l in lines[:3]) else 8
    nodes, sets, ivn, spcn, kw, head = {}, {}, {}, {}, None, 0
    sid = None
    for l in lines:
        if l.startswith("*"):
            kw, head, sid = kwof(l), 0, None
            continue
        if not l.strip() or l.startswith("$") or kw is None:
            continue
        f = [l[k:k + 10].strip() for k in range(0, len(l), 10)]
        if kw == "*NODE":
            nodes[int(l[:w])] = tuple(float(l[w + 16 * k:w + 16 * (k + 1)]) for k in range(3))
        elif kw.startswith("*SET_NODE") and "GENERATE" not in kw and "ADD" not in kw:
            if kw.endswith("_TITLE") and head == 0:
                head = 1
                continue
            if sid is None:
                sid = int(f[0]); sets.setdefault(sid, [])
                continue
            sets[sid] += [int(x) for x in f[:8] if x and int(x) > 0]
        elif kw == "*INITIAL_VELOCITY_NODE":
            ivn.setdefault(int(f[0]), []).append([float(x) if x else 0.0 for x in (f + [""] * 8)[1:7]] + [int((f + [""] * 8)[7] or 0)])
        elif kw == "*BOUNDARY_SPC_NODE":
            g = (f + ["0"] * 8)[:8]
            spcn.setdefault(int(g[0]), []).append([int(x or 0) for x in g[1:8]])
    return nodes, sets, ivn, spcn


def entities(els, nodes):
    """(모서리, 면, 요소) — 절점 차례"""
    E, F, C = set(), set(), []
    for _, _, q in els:
        if len(q) == 8:
            ed = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)]
            fa = [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
        elif len(q) == 4 and all(abs(nodes[n][2]) < 1e-9 for n in q):   # 셸 사각(판이 z=0)
            ed, fa = [(0, 1), (1, 2), (2, 3), (3, 0)], [(0, 1, 2, 3)]
        elif len(q) == 4:
            ed, fa = [(0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3)], [(0, 1, 2), (0, 1, 3), (0, 2, 3), (1, 2, 3)]
        else:
            ed, fa = [(0, 1), (1, 2), (2, 0)], [(0, 1, 2)]
        for a, b in ed:
            E.add(tuple(sorted((q[a], q[b]))))
        for f in fa:
            F.add(tuple(q[k] for k in f))
        C.append(tuple(q))
    return E, F, C


def sub(a, b):
    return [a[k] - b[k] for k in range(3)]


def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def dot(a, b):
    return sum(a[k] * b[k] for k in range(3))


def in_tri(p, A, B, C):
    n = cross(sub(B, A), sub(C, A))
    if abs(dot(sub(p, A), n)) > 1e-6 * (dot(n, n) ** 0.5):
        return False
    for X, Y in ((A, B), (B, C), (C, A)):
        if dot(cross(sub(Y, X), sub(p, X)), n) < -1e-9:
            return False
    return True


def parents_of(p, nodes, ents):
    E, F, C = ents
    for a, b in sorted(E):
        A, B = nodes[a], nodes[b]
        ab, ap = sub(B, A), sub(p, A)
        L2 = dot(ab, ab)
        t = dot(ap, ab) / L2
        if 1e-9 < t < 1 - 1e-9 and dot(sub(ap, [t * x for x in ab]), sub(ap, [t * x for x in ab])) < 1e-12:
            return {a, b}
    for f in sorted(F):
        P = [nodes[n] for n in f]
        if in_tri(p, P[0], P[1], P[2]) or (len(P) == 4 and in_tri(p, P[0], P[2], P[3])):
            return set(f)
    for c in C:
        P = [nodes[n] for n in set(c)]
        lo = [min(q[k] for q in P) for k in range(3)]
        hi = [max(q[k] for q in P) for k in range(3)]
        if all(lo[k] - 1e-9 <= p[k] <= hi[k] + 1e-9 for k in range(3)):
            if len(set(c)) == 4:   # 사면체 — 무게중심 좌표
                A, B, Cc, D = P
                V = dot(sub(B, A), cross(sub(Cc, A), sub(D, A)))
                bs = [dot(sub(B, p), cross(sub(Cc, p), sub(D, p))) / V, dot(sub(p, A), cross(sub(Cc, A), sub(D, A))) / V,
                      dot(sub(B, A), cross(sub(p, A), sub(D, A))) / V, dot(sub(B, A), cross(sub(Cc, A), sub(p, A))) / V]
                if min(bs) < -1e-9:
                    continue
            return set(c)
    return None


def weights_of(p, nodes, ents):
    """부모 안 보간 가중(사용자 결정 B4 — 모서리 선형 · 면 쌍선형 · 요소 삼선형 · 삼각 · 사면체는 무게중심) — {절점: 가중}"""
    E, F, C = ents

    def proj(a, b):
        ab = sub(nodes[b], nodes[a])
        return dot(sub(p, nodes[a]), ab) / dot(ab, ab)
    for a, b in sorted(E):
        A, B = nodes[a], nodes[b]
        ab, ap = sub(B, A), sub(p, A)
        t = dot(ap, ab) / dot(ab, ab)
        if 1e-9 < t < 1 - 1e-9 and dot(sub(ap, [t * x for x in ab]), sub(ap, [t * x for x in ab])) < 1e-12:
            return {a: 1 - t, b: t}
    for f in sorted(F):
        P = [nodes[n] for n in f]
        if in_tri(p, P[0], P[1], P[2]) or (len(P) == 4 and in_tri(p, P[0], P[2], P[3])):
            if len(f) == 4:
                s_, t_ = proj(f[0], f[1]), proj(f[0], f[3])
                return {f[0]: (1 - s_) * (1 - t_), f[1]: s_ * (1 - t_), f[2]: s_ * t_, f[3]: (1 - s_) * t_}
            A, B, Cc = P
            n = cross(sub(B, A), sub(Cc, A))
            nn = dot(n, n)
            return {f[0]: dot(cross(sub(B, p), sub(Cc, p)), n) / nn, f[1]: dot(cross(sub(Cc, p), sub(A, p)), n) / nn,
                    f[2]: dot(cross(sub(A, p), sub(B, p)), n) / nn}
    for c in C:
        if len(set(c)) == 8:
            P = [nodes[n] for n in c]
            lo = [min(q[k] for q in P) for k in range(3)]
            hi = [max(q[k] for q in P) for k in range(3)]
            if not all(lo[k] - 1e-9 <= p[k] <= hi[k] + 1e-9 for k in range(3)):
                continue
            r, s_, u = proj(c[0], c[1]), proj(c[0], c[3]), proj(c[0], c[4])
            w = [(1 - r) * (1 - s_) * (1 - u), r * (1 - s_) * (1 - u), r * s_ * (1 - u), (1 - r) * s_ * (1 - u),
                 (1 - r) * (1 - s_) * u, r * (1 - s_) * u, r * s_ * u, (1 - r) * s_ * u]
            return {c[k]: w[k] for k in range(8)}
        q = list(dict.fromkeys(c))
        if len(q) == 4:
            A, B, Cc, D = [nodes[n] for n in q]
            V = dot(sub(B, A), cross(sub(Cc, A), sub(D, A)))
            bs = [dot(sub(B, p), cross(sub(Cc, p), sub(D, p))) / V, dot(sub(p, A), cross(sub(Cc, A), sub(D, A))) / V,
                  dot(sub(B, A), cross(sub(p, A), sub(D, A))) / V, dot(sub(B, A), cross(sub(Cc, A), sub(p, A))) / V]
            if min(bs) >= -1e-9:
                return {q[k]: bs[k] for k in range(4)}
    return None


def expect(nodes_in, els, bottom, out):
    """새 절점마다 (부모, 세트 2 에 드나, IV vz, SPC 자유도 또는 None)"""
    o_nodes = out[0]
    ents = entities(els, nodes_in)
    exp = {}
    for n in sorted(set(o_nodes) - set(nodes_in)):
        P = parents_of(o_nodes[n], nodes_in, ents)
        exp[n] = P
    return exp


def chain_parents(exp, nodes_in):
    """부모가 새 절점이면(잇기) 그 부모의 값을 차례로 — 여기서는 입력 절점만 부모다"""
    return exp


def verify(tag, kind, out_path, nodes_in, els, bottom, con, set2=True):
    out = parse(out_path)
    o_nodes, sets, ivn, spcn = out
    exp = expect(nodes_in, els, bottom, out)
    new = sorted(exp)
    okp = all(exp[n] for n in new)
    check("%s 부모를 기하로 되짚음(새 절점 %d)" % (tag, len(new)), okp and len(new) > 0, [n for n in new if not exp[n]][:5])
    if not okp:
        return
    bset = set(bottom)
    s1 = set(sets.get(1, []))
    check("%s 세트 1(전체)에 새 절점 모두" % tag, all(n in s1 for n in new), [n for n in new if n not in s1][:8])
    if set2:
        want2 = sorted(n for n in new if exp[n] <= bset)
        got2 = sorted(n for n in sets.get(2, []) if n in exp)
        check("%s 세트 2(바닥) — 부모가 모두 바닥인 새 절점 %d 개" % (tag, len(want2)), got2 == want2, (want2[:8], got2[:8]))
    bad_iv = []
    for n in new:
        w = weights_of(o_nodes[n], nodes_in, entities(els, nodes_in))   # 부모 안 보간(결정 B4)
        want = sum(x * iv_vz(q) for q, x in w.items())
        got = ivn.get(n)
        if not got or len(got) != 1 or abs(got[0][2] - want) > 2e-6 * max(1.0, abs(want)) or any(abs(got[0][k]) > 0 for k in (0, 1, 3, 4, 5)) or got[0][6] != 0:
            bad_iv.append((n, want, got))
    check("%s *INITIAL_VELOCITY_NODE — 새 절점마다 부모 vz 의 부모 안 보간(결정 B4)" % tag, not bad_iv, bad_iv[:4])
    bad_spc = []
    for n in new:
        P = exp[n]
        if P <= bset:
            m = [min(spc_dofs(p)[k] for p in P) for k in range(6)]
            want = [0] + m if any(m) else None
        else:
            want = None
        got = spcn.get(n)
        if (want is None) != (got is None) or (want is not None and got != [want]):
            bad_spc.append((n, want, got))
    check("%s *BOUNDARY_SPC_NODE — 부모가 함께 막은 자유도(바닥 모두일 때만)" % tag, not bad_spc, bad_spc[:4])
    check("%s 요약 글" % tag, ": 부모 절점 규칙 — 새 절점 %d 개 · 목록 절점 세트 " % len(new) in con, con[-600:])


OPS = [
    ("convert_tet10", "tet", "convert", "  - type: tet10\n"),
    ("convert_hex20", "hex", "convert", "  - type: hex20\n"),
    ("convert_quad8", "quad", "convert", "  - type: quad8\n"),
    ("convert_tria6", "tria", "convert", "  - type: tria6\n"),
    ("elform17_tet", "tet", "elform", "  - type: elform\n    target_elform: 17\n"),
    ("elform23_hex", "hex", "elform", "  - type: elform\n    target_elform: 23\n"),
    ("elform23_quad", "quad", "elform", "  - type: elform\n    target_elform: 23\n"),
    ("elform24_tria", "tria", "elform", "  - type: elform\n    target_elform: 24\n"),
    ("refine2_hex", "hex", "refine", "  - type: refine\n    ratio: 2\n"),
    ("refine2_tet", "tet", "refine", "  - type: refine\n    ratio: 2\n"),
    ("refine2_quad", "quad", "refine", "  - type: refine\n    ratio: 2\n"),
    ("refine2_tria", "tria", "refine", "  - type: refine\n    ratio: 2\n"),
    ("refine3_hex", "hex", "refine", "  - type: refine\n    ratio: 3\n"),
    ("refine3_quad", "quad", "refine", "  - type: refine\n    ratio: 3\n"),
    ("refine3_tria", "tria", "refine", "  - type: refine\n    ratio: 3\n"),
    ("split_z2", "hex", "assemble", "  - type: split\n    direction: z\n    divisions: 2\n"),
    ("split_x3", "hex", "assemble", "  - type: split\n    direction: x\n    divisions: 3\n"),
]


def one(binary, root, tag, kind, cmd, body, **kw):
    d = os.path.join(root, tag)
    os.makedirs(d)
    text, nodes, els, bottom = deck(kind, **kw)
    open(os.path.join(d, "m.k"), "w").write(text)
    open(os.path.join(d, "c.yaml"), "w").write("base_model: m.k\noutput: o\noperations:\n" + body)
    rc, con = run(binary, d, cmd, "c.yaml")
    return d, rc, con, nodes, els, bottom


def main():
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="k23_")
    try:
        print("K-1  op 열여덟 × 세트 둘 · IV · SPC")
        for tag, kind, cmd, body in OPS:
            d, rc, con, nodes, els, bottom = one(binary, root, "k1_" + tag, kind, cmd, body)
            if not check("%s rc 0 · 산출" % tag, rc == 0 and os.path.exists(os.path.join(d, "o.k")), con[-500:]):
                continue
            verify(tag, kind, os.path.join(d, "o.k"), nodes, els, bottom, con)
            rr, oo = run(binary, d, "info", "o.k", "--strict")
            check("%s 되읽기 info --strict rc 0" % tag, rr == 0, oo[-400:])

        print("K-2  변형 — I10 덱 · 세트 꼴(맨 *SET_NODE · _LIST_SMOOTH)")
        for tag, kind, cmd, body in OPS:
            if tag not in ("convert_hex20", "refine2_quad", "split_x3", "convert_tria6", "refine3_hex", "elform17_tet"):
                continue
            for vt, kw in (("i10", {"i10": True}), ("bare", {"set2kw": "*SET_NODE"}), ("smooth", {"set2kw": "*SET_NODE_LIST_SMOOTH"})):
                d, rc, con, nodes, els, bottom = one(binary, root, "k2_%s_%s" % (vt, tag), kind, cmd, body, **kw)
                if check("%s/%s rc 0" % (tag, vt), rc == 0 and os.path.exists(os.path.join(d, "o.k")), con[-400:]):
                    verify("%s/%s" % (tag, vt), kind, os.path.join(d, "o.k"), nodes, els, bottom, con)

        print("K-3  *LOAD_NODE_SET 이 쓰는 세트 — 그대로 · 경고")
        for extra, label in (("*LOAD_NODE_SET\n" + f10(2, 3, 1, "1.0"), "직접"),
                             ("*SET_NODE_ADD\n" + f10(7) + "\n" + f10(2) + "\n*LOAD_NODE_SET\n" + f10(7, 3, 1, "1.0"), "_ADD 로 품음")):
            d, rc, con, nodes, els, bottom = one(binary, root, "k3_" + str(len(label)), "hex", "convert", "  - type: hex20\n", extra=extra)
            o = parse(os.path.join(d, "o.k")) if rc == 0 else ({}, {}, {}, {})
            new = set(o[0]) - set(nodes)
            check("hex20 · 세트 2 를 *LOAD_NODE_SET 이 씀(%s) — 세트 2 그대로 · 세트 1 은 넓힘 · 경고" % label,
                  rc == 0 and sorted(o[1].get(2, [])) == bottom and new <= set(o[1].get(1, [])) and
                  "절점 세트 SID 2 는 *LOAD_NODE_SET 이 쓴다 — 부모가 모두 든 새 절점 12 개를 넣지 않았다" in con, con[-600:])

        print("K-4  범위 꼴 · 하중 점 · 이력 — 그대로 · 경고 한 줄씩")
        extra = ("*SET_NODE_LIST_GENERATE\n" + f10(5) + "\n" + f10(1, 9) + "\n*LOAD_NODE_POINT\n" + f10(1, 3, 1, "1.0") + "\n" + f10(2, 3, 1, "1.0") +
                 "\n*DATABASE_HISTORY_NODE\n" + f10(1, 2))
        d, rc, con, nodes, els, bottom = one(binary, root, "k4", "hex", "convert", "  - type: hex20\n", extra=extra)
        check("hex20 · GENERATE SID 5(1–9 바닥) — 경고 「(범위 꼴) — 부모가 모두 든 새 절점 12 개」",
              rc == 0 and "*SET_NODE_LIST_GENERATE SID 5(범위 꼴) — 부모가 모두 든 새 절점 12 개를 넣지 않았다(세트는 그대로)" in con, con[-700:])
        check("hex20 · *LOAD_NODE_POINT(1 · 2) · *DATABASE_HISTORY_NODE(1 · 2) — 모서리 1-2 의 새 절점 하나씩 경고",
              "*LOAD_NODE_POINT 줄이 부모 모두에 있는 새 절점 1 개에는 줄을 더하지 않았다(그대로)" in con and
              "*DATABASE_HISTORY_NODE 줄이 부모 모두에 있는 새 절점 1 개에는 줄을 더하지 않았다(그대로)" in con, con[-700:])
        o = parse(os.path.join(d, "o.k"))
        txt = open(os.path.join(d, "o.k")).read()
        check("hex20 · 하중 점 · 이력 · 범위 세트 줄은 입력 그대로", txt.count("\n" + f10(1, 9) + "\n") == 1 and txt.count(f10(1, 3, 1, "1.0")) == 1, txt[-400:])

        print("K-5  인클루드의 세트")
        d = os.path.join(root, "k5")
        os.makedirs(d)
        text, nodes, els, bottom = deck("hex", incl="bc.k")
        open(os.path.join(d, "m.k"), "w").write(text)
        open(os.path.join(d, "bc.k"), "w").write("*KEYWORD\n*SET_NODE_LIST\n" + f10(2) + "\n" + "\n".join(f10(*bottom[k:k + 8]) for k in range(0, len(bottom), 8)) + "\n*END\n")
        open(os.path.join(d, "c.yaml"), "w").write("base_model: m.k\noutput: o\noperations:\n  - type: hex20\n")
        rc, con = run(binary, d, "convert", "c.yaml")
        check("hex20 · 인클루드 bc.k 의 세트 2 — 그대로 · 경고(flatten_includes 안내)",
              rc == 0 and "인클루드 bc.k 의 절점 세트 SID 2 — 부모가 모두 든 새 절점 12 개를 넣지 못했다" in con and "flatten_includes: true" in con
              and parse(os.path.join(d, "o.k"))[1].get(2) is None, con[-600:])
        open(os.path.join(d, "f.yaml"), "w").write("base_model: m.k\noutput: of\nflatten_includes: true\noperations:\n  - type: hex20\n")
        rc, con = run(binary, d, "assemble", "f.yaml")
        if check("hex20 · flatten_includes: true — rc 0", rc == 0, con[-500:]):
            verify("hex20 펼침", "hex", os.path.join(d, "of.k"), nodes, els, bottom, con)

        print("K-6  한 실행의 잇기")
        # refine · convert 는 같은 실행의 앞 op 이 더한 요소를 거절한다(F2-2) — 앞 op 의 새 절점이 뒤 op 의 부모가 되는 잇기는 split → split
        d, rc, con, nodes, els, bottom = one(binary, root, "k6a", "hex", "assemble",
                                             "  - type: split\n    direction: z\n    divisions: 2\n  - type: split\n    direction: x\n    divisions: 2\n")
        if rc == 0:
            o = parse(os.path.join(d, "o.k"))
            new = sorted(set(o[0]) - set(nodes))
            bot = sorted(n for n in new if abs(o[0][n][2]) < 1e-9)
            mid = sorted(n for n in new if abs(o[0][n][2] - 5.0) < 1e-9 and abs(o[0][n][0] % 10.0 - 5.0) < 1e-9)
            vz = {n: o[2][n][0][2] for n in new if n in o[2]}
            want = {n: iv_vz(1) for n in mid}   # 기둥 가운데 절점의 가운데 — 네 꼭짓점 평균(아래 셈)
            for n in mid:
                x, y = o[0][n][0], o[0][n][1]
                c = [k for k, p in nodes.items() if abs(p[1] - y) < 1e-9 and abs(p[0] - x) < 5.0 + 1e-9]
                want[n] = sum(iv_vz(k) for k in c) / len(c)
            check("split z → split x — 새 절점 모두 세트 1 · 바닥(z=0)의 새 절점 %d 개 세트 2 · SPC 줄 · 앞 op 의 새 절점이 부모인 %d 개의 속도" % (len(bot), len(mid)),
                  set(new) <= set(o[1].get(1, [])) and set(bot) == set(n for n in o[1].get(2, []) if n in new)
                  and set(bot) == set(n for n in o[3] if n in new) and all(n in o[2] for n in new) and len(mid) > 0
                  and all(abs(vz[n] - want[n]) < 1e-6 for n in mid), (len(new), len(bot), [(n, vz.get(n), want[n]) for n in mid][:4]))
            check("split → split — 요약 글 둘", con.count("split: 부모 절점 규칙 — 새 절점") == 2, con[-600:])
        else:
            check("split → split rc 0", False, con[-500:])
        bc = ("  - type: boundary\n    boundaries:\n      - part: 1\n        dof: xyz\n"
              "        direction: [0, 0, -1]\n        select: direction\n        angle: 30.0\n")
        # 넓히는 때는 처리가 끝날 때 — 뒤 op 이 지을 세트는 보지 않는다(두 걸음과 같다 · 사용자 결정 F3-2). 앞 op 이 덧붙인 세트는 넓힌다
        for tag, body, later in (("k6b", "  - type: hex20\n" + bc, True), ("k6c", bc + "  - type: hex20\n", False)):
            d, rc, con, nodes, els, bottom = one(binary, root, tag, "hex", "assemble", body, cards=False)
            o = parse(os.path.join(d, "o.k")) if rc == 0 else ({}, {}, {}, {})
            new = sorted(set(o[0]) - set(nodes))
            bset = [set(m) for s, m in o[1].items() if set(bottom) <= set(m)]
            ents = entities(els, nodes)
            orig = bset[0] - set(new) if len(bset) == 1 else set()
            if later:   # 뒤 op 이 지을 세트는 K23 이 넓히지 않고, boundary 가 고른 면(z = 0 · 10)의 2차 중간절점을 넣는다(결정 D1)
                want = sum(1 for n in new if parents_of(o[0][n], nodes, ents) <= orig and abs(o[0][n][2] - 5.0) > 1e-9)
            else:       # 앞 op 이 덧붙인 세트 — 부모가 모두 든 새 절점(K23)
                want = sum(1 for n in new if parents_of(o[0][n], nodes, ents) <= orig)
            got = len(bset[0] & set(new)) if len(bset) == 1 else -1
            check("%s — boundary 세트(옛 절점 %d)의 새 중간절점 %d 개(%s)" % ("hex20 → boundary" if later else "boundary → hex20", len(orig), want,
                  "고른 면의 2차 중간절점 — 결정 D1 · 두 걸음과 같다" if later else "앞 op 이 덧붙인 세트 — 부모가 모두 든 것"),
                  rc == 0 and got == want and want > 0, (rc, got, want, con[-500:]))

        print("K-7  절점 줄이 부모 일부에만 · 좌표계가 다름")
        d = os.path.join(root, "k7")
        os.makedirs(d)
        text, nodes, els, bottom = deck("quad", cards=False)
        text = text.replace("*END\n", "*INITIAL_VELOCITY_NODE\n" + f10(1, "1.0", "0.0", "0.0", "0.0", "0.0", "0.0", 5) + "\n" + f10(2, "1.0") + "\n" +
                            f10(4, "1.0") + "\n*BOUNDARY_SPC_NODE\n" + f10(1, 0, 1, 1, 1) + "\n" + f10(3, 7, 1, 1, 1) + "\n" + f10(2, 0, 1, 1, 1) + "\n*END\n")
        open(os.path.join(d, "m.k"), "w").write(text)
        open(os.path.join(d, "c.yaml"), "w").write("base_model: m.k\noutput: o\noperations:\n  - type: quad8\n")
        rc, con = run(binary, d, "convert", "c.yaml")
        o = parse(os.path.join(d, "o.k")) if rc == 0 else ({}, {}, {}, {})
        mid12 = [n for n in set(o[0]) - set(nodes) if abs(o[0][n][0] - 5.0) < 1e-9 and abs(o[0][n][1]) < 1e-9]
        mid23 = [n for n in set(o[0]) - set(nodes) if abs(o[0][n][0] - 15.0) < 1e-9 and abs(o[0][n][1]) < 1e-9]
        check("quad8 · 모서리 1-2(ICID 5 · 0) — IV 줄 없음 · 경고 「좌표계(ICID)가 다르다」 · SPC 1 1 1(CID 0)",
              rc == 0 and len(mid12) == 1 and mid12[0] not in o[2] and "부모의 좌표계(ICID)가 다르다" in con and o[3].get(mid12[0]) == [[0, 1, 1, 1, 0, 0, 0]], con[-700:])
        check("quad8 · 모서리 2-3(SPC CID 0 · 7) — SPC 줄 없음 · 경고 「좌표계(CID)가 다르다」 · IV 는 2 만 있어 「부모 일부에만」",
              len(mid23) == 1 and mid23[0] not in o[3] and "부모의 좌표계(CID)가 다르다" in con and "부모 일부에만 줄이 있다" in con, con[-700:])
        check("quad8 · SPC 가 부모 일부에만(모서리 1-4 · 4 는 줄 없음) — 줄 없음 · 그 경고는 없다",
              "*BOUNDARY_SPC_NODE 줄을 더하지 않은 새 절점 1 개 — 1 개는 부모의 좌표계(CID)가 다르다" in con, con[-700:])

        print("K-8  새 절점이 없는 op 은 그대로")
        d, rc, con, nodes, els, bottom = one(binary, root, "k8", "hex", "elform", "  - type: elform\n    target_elform: 2\n")
        a = open(os.path.join(d, "m.k")).read().split("*SET_NODE_LIST_TITLE")[1]
        b = open(os.path.join(d, "o.k")).read().split("*SET_NODE_LIST_TITLE")[1] if rc == 0 else ""
        check("elform 2 — 세트 · IV · SPC 줄이 입력과 같다 · 요약 글 없음", rc == 0 and a == b and "부모 절점 규칙" not in con, con[-400:])

        print("K-9  인클루드(결정 B2)")
        d = os.path.join(root, "k9")
        os.makedirs(d)
        text, nodes, els, bottom = deck("hex", cards=False, incl="bc.k")
        allids = sorted(nodes)
        bc = ["*KEYWORD", "*SET_NODE_LIST", f10(2)] + [f10(*bottom[k:k + 8]) for k in range(0, len(bottom), 8)]
        bc += ["*INITIAL_VELOCITY_NODE"] + [f10(n, "0.0", "0.0", "%.1f" % iv_vz(n)) for n in allids]
        bc += ["*BOUNDARY_SPC_NODE"] + [f10(n, 0, *spc_dofs(n)) for n in bottom] + ["*END", ""]
        open(os.path.join(d, "m.k"), "w").write(text)
        open(os.path.join(d, "bc.k"), "w").write("\n".join(bc))
        open(os.path.join(d, "c.yaml"), "w").write("base_model: m.k\noutput: o\noperations:\n  - type: hex20\n")
        rc, con = run(binary, d, "convert", "c.yaml")
        o = parse(os.path.join(d, "o.k")) if rc == 0 else ({}, {}, {}, {})
        new = sorted(set(o[0]) - set(nodes))
        ents = entities(els, nodes)
        bad = [n for n in new if abs(o[2].get(n, [[0, 0, 1e9]])[0][2] - sum(x * iv_vz(q) for q, x in weights_of(o[0][n], nodes, ents).items())) > 1e-3]
        botnew = [n for n in new if parents_of(o[0][n], nodes, ents) <= set(bottom)]
        check("K-9a hex20 · IV · SPC 절점 줄이 인클루드에만 — 주 덱에 새 블록(IV %d 줄 · SPC 줄은 함께 막은 자유도) · 인클루드 세트는 경고 · bc.k 그대로" % len(new),
              rc == 0 and not bad and len(new) == 33 and all(n in o[3] for n in botnew) and o[1].get(2) is None
              and "인클루드 bc.k 의 절점 세트 SID 2 — 부모가 모두 든 새 절점 12 개를 넣지 못했다" in con
              and open(os.path.join(d, "bc.k")).read() == "\n".join(bc) and "*INITIAL_VELOCITY_NODE 줄 +33" in con, (rc, bad[:3], con[-600:]))
        # 절점이 인클루드에만 있는 덱 — RD 갈래(인클루드 *NODE 읽기)가 합쳐지면 지나간다. 그 전에는 「정의되지 않은 절점」 rc 1
        d = os.path.join(root, "k9b")
        os.makedirs(d)
        text, nodes, els, bottom = deck("hex")
        lines = text.split("\n")
        i0 = lines.index("*NODE")
        i1 = next(k for k in range(i0 + 1, len(lines)) if lines[k].startswith("*"))
        mesh = ["*KEYWORD"] + lines[i0:i1] + ["*END", ""]
        main = lines[:i0] + lines[i1:]
        main.insert(main.index("*END"), "*INCLUDE")
        main.insert(main.index("*END"), "nodes.k")
        open(os.path.join(d, "m.k"), "w").write("\n".join(main))
        open(os.path.join(d, "nodes.k"), "w").write("\n".join(mesh))
        open(os.path.join(d, "c.yaml"), "w").write("base_model: m.k\noutput: o\noperations:\n  - type: hex20\n")
        rc, con = run(binary, d, "convert", "c.yaml")
        if rc == 0:
            o = parse(os.path.join(d, "o.k"))
            newn = [n for n in o[2] if n not in nodes]
            check("K-9b 절점이 인클루드에만 있는 덱 — 세트 1 에 새 절점 · IV 줄 33(RD 합침 뒤)", len(newn) == 33 and set(newn) <= set(o[1].get(1, [])), con[-500:])
        else:
            check("K-9b 절점이 인클루드에만 있는 덱 — RD 합침 전에는 「정의되지 않은 절점」 rc 1", "정의되지 않은 절점" in con, con[-500:])

        print("K-10  disconnect 사본(결정 A1)")
        for mode in ("full", "czm", "mefem"):
            d = os.path.join(root, "k10_" + mode)
            os.makedirs(d)
            nid = lambda i, j, k: 1 + i + 3 * j + 9 * k
            nd = {nid(i, j, k): (10.0 * i, 10.0 * j, 10.0 * k) for k in range(3) for j in range(3) for i in range(3)}
            L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (n, *p) for n, p in sorted(nd.items())] + ["*ELEMENT_SOLID"]
            e = 1
            for k in range(2):
                for j in range(2):
                    for i in range(2):
                        L.append("".join("%8d" % v for v in (e, k + 1, nid(i, j, k), nid(i + 1, j, k), nid(i + 1, j + 1, k), nid(i, j + 1, k),
                                                              nid(i, j, k + 1), nid(i + 1, j, k + 1), nid(i + 1, j + 1, k + 1), nid(i, j + 1, k + 1))))
                        e += 1
            mid = sorted(n for n, p in nd.items() if abs(p[2] - 10.0) < 1e-9)
            L += ["*PART", "p1", f10(1, 1, 1), "*PART", "p2", f10(2, 1, 1), "*SECTION_SOLID", f10(1, 1), "*MAT_ELASTIC", f10(1, "7.85E-09", "210000", "0.3")]
            L += ["*SET_NODE_LIST", f10(2)] + [f10(*mid[k:k + 8]) for k in range(0, len(mid), 8)]
            L += ["*INITIAL_VELOCITY_NODE"] + [f10(n, "0.0", "0.0", "%.1f" % iv_vz(n)) for n in sorted(nd)]
            L += ["*BOUNDARY_SPC_NODE"] + [f10(n, 0, *spc_dofs(n)) for n in mid] + ["*END", ""]
            open(os.path.join(d, "m.k"), "w").write("\n".join(L))
            body = "  - type: disconnect\n    mode: %s\n    target_pid: 0\n" % mode + ("    failure_strain: 0.085\n" if mode == "mefem" else "")
            open(os.path.join(d, "c.yaml"), "w").write("base_model: m.k\noutput: o\noperations:\n" + body)
            rc, con = run(binary, d, "assemble", "c.yaml")
            o = parse(os.path.join(d, "o.k")) if rc == 0 else ({}, {}, {}, {})
            new = sorted(set(o[0]) - set(nd))
            orig = {}
            for n in new:
                same = [m for m, p in nd.items() if all(abs(p[k] - o[0][n][k]) < 1e-9 for k in range(3))]
                orig[n] = same[0] if len(same) == 1 else None
            s2 = set(o[1].get(2, []))
            bad = [n for n in new if orig[n] is None or ((n in s2) != (orig[n] in s2)) or n not in o[2] or abs(o[2][n][0][2] - iv_vz(orig[n])) > 1e-6
                   or (o[3].get(n) != ([[0, *spc_dofs(orig[n])]] if orig[n] in mid else None))] if rc == 0 else ["rc"]
            check("K-10 disconnect %s — 사본 %d 개가 원 절점의 세트 · IV 값 · SPC 자유도를 받는다 · 요약 글" % (mode, len(new)),
                  rc == 0 and len(new) > 0 and not bad and ("disconnect %s: 부모 절점 규칙 — 새 절점 %d 개" % (mode, len(new))) in con, (rc, bad[:3], con[-500:]))

        print("K-11  restack 새 층 경계면(결정 A2)")
        d, rc, con, nodes, els, bottom = one(binary, root, "k11", "hex", "assemble",
                                             "  - type: restack\n    target_pid: 1\n    direction: z\n    element_type: solid\n    layers:\n"
                                             "      - thickness: 4.0\n        material_card: |\n          *MAT_ELASTIC\n              MID001  7.85E-09  2.10E+05       0.3\n"
                                             "      - thickness: 6.0\n        material_card: |\n          *MAT_ELASTIC\n              MID002  1.20E-09  3.00E+03      0.45\n")
        o = parse(os.path.join(d, "o.k")) if rc == 0 else ({}, {}, {}, {})
        new = sorted(set(o[0]) - set(nodes))
        bad = []
        for n in new:
            x, y, z = o[0][n]
            b = [m for m, p in nodes.items() if abs(p[0] - x) < 1e-9 and abs(p[1] - y) < 1e-9 and abs(p[2]) < 1e-9]
            t = [m for m, p in nodes.items() if abs(p[0] - x) < 1e-9 and abs(p[1] - y) < 1e-9 and abs(p[2] - 10.0) < 1e-9]
            fr = z / 10.0
            want = (1 - fr) * iv_vz(b[0]) + fr * iv_vz(t[0])
            if n not in set(o[1].get(1, [])) or n in set(o[1].get(2, [])) or n not in o[2] or abs(o[2][n][0][2] - want) > 1e-3 or n in o[3]:
                bad.append((n, want, o[2].get(n)))
        check("K-11 restack — 새 층 경계면 절점 %d 개가 세트 1 · 기둥 위 보간 IV · 바닥 세트 · SPC 에는 없다(윗면이 안 막혔다)" % len(new),
              rc == 0 and len(new) == 9 and not bad and "restack: 부모 절점 규칙 — 새 절점 9 개" in con, (rc, bad[:3], con[-500:]))
        # 셸 층 — 층마다 가운데 면 절점(z 2 · 7)과 층 경계면 절점(z 4)도 같은 기둥 두 끝을 부모로
        d, rc, con, nodes, els, bottom = one(binary, root, "k11b", "hex", "assemble",
                                             "  - type: restack\n    target_pid: 1\n    direction: z\n    element_type: shell\n    layers:\n"
                                             "      - thickness: 4.0\n        material_card: |\n          *MAT_ELASTIC\n              MID001  7.85E-09  2.10E+05       0.3\n"
                                             "      - thickness: 6.0\n        material_card: |\n          *MAT_ELASTIC\n              MID002  1.20E-09  3.00E+03      0.45\n")
        o = parse(os.path.join(d, "o.k")) if rc == 0 else ({}, {}, {}, {})
        new = sorted(set(o[0]) - set(nodes))
        bad = []
        for n in new:
            x, y, z = o[0][n]
            b = [m for m, p in nodes.items() if abs(p[0] - x) < 1e-9 and abs(p[1] - y) < 1e-9 and abs(p[2]) < 1e-9]
            t = [m for m, p in nodes.items() if abs(p[0] - x) < 1e-9 and abs(p[1] - y) < 1e-9 and abs(p[2] - 10.0) < 1e-9]
            fr = z / 10.0
            want = (1 - fr) * iv_vz(b[0]) + fr * iv_vz(t[0])
            if n not in set(o[1].get(1, [])) or n in set(o[1].get(2, [])) or n not in o[2] or abs(o[2][n][0][2] - want) > 1e-3 or n in o[3]:
                bad.append((n, want, o[2].get(n)))
        zs = sorted({round(o[0][n][2], 6) for n in new})
        check("K-11b restack 셸 층 — 가운데 면(z 2 · 7) · 경계면(z 4) 새 절점 %d 개가 세트 1 · 기둥 위 보간 IV · 바닥 세트 · SPC 에는 없다" % len(new),
              rc == 0 and len(new) == 27 and zs == [2.0, 4.0, 7.0] and not bad and "restack: 부모 절점 규칙 — 새 절점 27 개" in con, (rc, zs, bad[:3], con[-500:]))

        print("K-12  boundary · rbe 의 2차 면(결정 D1)")
        d = os.path.join(root, "k12")
        os.makedirs(d)
        text, nodes, els, bottom = deck("hex", cards=False)
        open(os.path.join(d, "h.k"), "w").write(text)
        open(os.path.join(d, "a.yaml"), "w").write("base_model: h.k\noutput: h20\noperations:\n  - type: hex20\n")
        run(binary, d, "assemble", "a.yaml")
        h20 = parse(os.path.join(d, "h20.k"))
        mids = {n for n in h20[0] if n not in nodes and h20[0][n][2] < 1e-9}   # 바닥 면 모서리의 중간절점(-z 를 향하는 면만 고른다 — 2026-12-23)
        open(os.path.join(d, "b.yaml"), "w").write("model: h20.k\noutput: bc.k\nboundaries:\n  - part: 1\n    dof: xyz\n    direction: [0, 0, -1]\n"
                                                    "    select: direction\n    angle: 30.0\n")
        rc, con = run(binary, d, "boundary", "b.yaml")
        o = parse(os.path.join(d, "bc.k")) if rc == 0 else ({}, {}, {}, {})
        sm = list(o[1].values())
        check("K-12a 20 절점 덱 boundary — SPC 세트에 고른 면의 중간절점 %d 개(코너 9 + 중간 · 글 「2차 중간절점 12 포함」)" % len(mids),
              rc == 0 and len(sm) == 1 and mids <= set(sm[0]) and len(mids) == 12 and len(sm[0]) == 9 + 12 and "(2차 중간절점 12 포함)" in con, (rc, con[-400:]))
        for ty in ("rbe2", "rbe3"):
            open(os.path.join(d, ty + ".yaml"), "w").write("model: h20.k\noutput: %s.k\nrbe:\n  - part: 1\n    select: direction\n    direction: [0, 0, -1]\n"
                                                         "    angle: 30.0\n    type: %s\n    mode: spider\n" % (ty, ty))
            rc, con = run(binary, d, "rbe", ty + ".yaml")
            o = parse(os.path.join(d, ty + ".k")) if rc == 0 else ({}, {}, {}, {})
            if ty == "rbe2":
                sm = list(o[1].values())
                check("K-12b rbe2 — CNRB 세트에 고른 면의 중간절점 %d 개" % len(mids), rc == 0 and len(sm) == 1 and mids <= set(sm[0]), (rc, con[-400:]))
                # face 꼴 — 면마다 CNRB 하나 · 그 면의 중간절점이 그 세트에
                open(os.path.join(d, "rbe2f.yaml"), "w").write("model: h20.k\noutput: rbe2f.k\nrbe:\n  - part: 1\n    select: direction\n"
                                                               "    direction: [0, 0, -1]\n    angle: 30.0\n    type: rbe2\n    mode: face\n")
                rcf, conf = run(binary, d, "rbe", "rbe2f.yaml")
                of = parse(os.path.join(d, "rbe2f.k")) if rcf == 0 else ({}, {}, {}, {})
                sf = list(of[1].values())
                got = set().union(*[set(v) for v in sf]) if sf else set()
                check("K-12e rbe2 face — 면마다 CNRB 세트 %d 개 · 모두 합치면 고른 면의 중간절점 %d 개가 든다 · 세트마다 중간절점 4" % (len(sf), len(mids)),
                      rcf == 0 and len(sf) == 4 and mids <= got and all(len(set(v) & mids) == 4 for v in sf), (rcf, conf[-400:]))
            else:
                check("K-12c rbe3 — 경고 「rbe3(PID 1)의 독립 절점에 고른 면의 2차 중간절점 12 개를 넣지 않았다」",
                      rc == 0 and "rbe3(PID 1)의 독립 절점에 고른 면의 2차 중간절점 12 개를 넣지 않았다" in con, (rc, con[-400:]))
        text, nodes, els, bottom = deck("quad", cards=False)
        open(os.path.join(d, "q.k"), "w").write(text)
        open(os.path.join(d, "q8.yaml"), "w").write("base_model: q.k\noutput: q8\noperations:\n  - type: quad8\n")
        run(binary, d, "assemble", "q8.yaml")
        q8 = parse(os.path.join(d, "q8.k"))
        qm = {n for n in q8[0] if n not in nodes}
        open(os.path.join(d, "qb.yaml"), "w").write("model: q8.k\noutput: qb.k\nboundaries:\n  - part: 1\n    dof: xyz\n    direction: [0, 0, 1]\n"
                                                     "    select: direction\n    angle: 30.0\n")
        rc, con = run(binary, d, "boundary", "qb.yaml")
        o = parse(os.path.join(d, "qb.k")) if rc == 0 else ({}, {}, {}, {})
        sm = list(o[1].values())
        check("K-12d 8 절점 셸 덱 boundary — 세트에 중간절점 %d 개" % len(qm), rc == 0 and len(sm) == 1 and qm <= set(sm[0]) and len(qm) == 12, (rc, con[-400:]))

        print("K-13  새 형상 op 의 경고(결정 A4)")
        mat = "    material_card: |\n      *MAT_ELASTIC\n           @MID@  7.85E-09  2.10E+05       0.3\n"
        off = ("  - type: offset\n    source_pid: 1\n    element_type: solid\n    thickness: 1.0\n    num_layers: 2\n"
               "    offset_direction: +z\n    connection_mode: tied\n    new_pid: 10\n" + mat)
        d, rc, con, nodes, els, bottom = one(binary, root, "k13a", "quad", "assemble", off)
        check("K-13a offset — 「offset: 새 형상의 새 절점 18 개는 … 원천 절점이 목록 세트(SID 1, 2) · … 줄(절점 9) · … 줄(절점 3)에 있었다」",
              rc == 0 and "[WARN] offset: 새 형상의 새 절점 18 개는 절점 세트 · *INITIAL_VELOCITY_NODE · *BOUNDARY_SPC_NODE 에 넣지 않았다 — 원천 절점이 "
              "목록 세트(SID 1, 2) · *INITIAL_VELOCITY_NODE 줄(절점 9) · *BOUNDARY_SPC_NODE 줄(절점 3)에 있었다" in con, con[-700:])
        d, rc, con, nodes, els, bottom = one(binary, root, "k13b", "quad", "assemble", off, cards=False)
        check("K-13b offset — 원천 참조가 없으면 경고 없음", rc == 0 and "새 형상의 새 절점" not in con, con[-400:])
        d = os.path.join(root, "k13c")
        os.makedirs(d)
        bolt = open(os.path.join(REPO, "examples", "cnrb2solid", "bolt_simple.k")).read()
        cyaml = ("model: b.k\noutput: o.k\nE: 200000.0\nPR: 0.3\nRHO: 7.85e-9\nradius_scale: 0.999\nnum_circum_nodes: 8\ninner_radius_ratio: 0.3\n"
                 "axis_direction: auto\nz_tolerance: 0.1\nr_tolerance: 0.5\n")
        open(os.path.join(d, "b.k"), "w").write(bolt)
        open(os.path.join(d, "c.yaml"), "w").write(cyaml)
        rc0, con0 = run(binary, d, "cnrb2solid", "c.yaml")
        extra = "*SET_NODE_LIST\n" + f10(9100) + "\n" + f10(2, 3, 4) + "\n*BOUNDARY_SPC_SET\n" + f10(9100, 0, 1, 1, 1) + "\n"
        open(os.path.join(d, "b.k"), "w").write(bolt.replace("*END", extra + "*END", 1))
        rc1, con1 = run(binary, d, "cnrb2solid", "c.yaml")
        check("K-13c cnrb2solid — 바꾼 CNRB 의 세트만이면 경고 없음 · 구멍 절점을 SPC 세트 9100 이 쓰면 「목록 세트(SID 9100)」 경고",
              rc0 == 0 and "새 형상의 새 절점" not in con0 and rc1 == 0 and "cnrb2solid: 새 형상의 새 절점" in con1 and "목록 세트(SID 9100)" in con1,
              (rc0, rc1, con1[-500:]))
        d = os.path.join(root, "k13d")
        os.makedirs(d)
        open(os.path.join(d, "board.yaml"), "w").write("output: clip_board.k\nlx: 3.0\nly: 1.5\nlz: 0.5\nnx: 6\nny: 3\nnz: 1\nrho: 8.36e-9\nE: 131000.0\n"
                                                        "nu: 0.3\nmid: 2\nsecid: 2\npid: 2\npart_title: CCLIP_ANT_01\n")
        run(binary, d, "generate", "box", "board.yaml")
        cb = open(os.path.join(d, "clip_board.k")).read()
        open(os.path.join(d, "clip_board.k"), "w").write(cb.replace("*END", "*SET_NODE_LIST\n" + f10(77) + "\n" + f10(1, 2, 3) + "\n*END", 1))
        open(os.path.join(d, "cclip.yaml"), "w").write("model: clip_board.k\noutput: o\nmode: analytic\nattach: none\nstress_output: embed\n"
                                                        "calibration:\n  point: {deflection: 0.15, force: 1.2}\n  tolerance: 0.05\nclips:\n  - pid: 2\n"
                                                        "    overtravel: 0.15\n")
        rc, con = run(binary, d, "cclip", "cclip.yaml")
        check("K-13d cclip — 바꾼 파트의 절점을 세트 77 이 쓰면 「cclip: 새 형상의 새 절점 … 목록 세트(SID 77)」", rc == 0 and "cclip: 새 형상의 새 절점" in con and
              "목록 세트(SID 77)" in con, (rc, con[-500:]))
        # tetremesh tetgen — 흔든 Kuhn 6³(TetGen 이 새 절점을 짓는 덱). TetGen 없는 빌드는 localimprove 로 돌아 말이 없다(나눔 절점은 갈림길 A3-2)
        d = os.path.join(root, "k13e")
        os.makedirs(d)
        sys.dont_write_bytecode = True
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import test_tetremesh_localimprove as LI  # noqa: E402 — 흔든 Kuhn 덱
        LI.kuhn_box(os.path.join(d, "k6.k"), 6, 0.45, 5)
        k6 = open(os.path.join(d, "k6.k")).read()
        open(os.path.join(d, "k6s.k"), "w").write(k6.replace("*END", "*SET_NODE_LIST\n" + f10(88) + "\n" + f10(1, 2, 3) + "\n*END", 1))
        for m in ("k6", "k6s"):
            open(os.path.join(d, m + ".yaml"), "w").write("model: %s.k\noutput: %s_o.k\nbackend: tetgen\nring_mode: face\n" % (m, m))
        rc0, con0 = run(binary, d, "tetremesh", "k6.yaml")
        rc1, con1 = run(binary, d, "tetremesh", "k6s.yaml")
        m_add = re.search(r"Nodes added:\s*(\d+)", con1)
        added = int(m_add.group(1)) if m_add else -1
        if "Backend: TetGen" in con1:
            check("K-13e tetremesh tetgen — 새 절점 %d 개 · 대상 파트 절점을 세트 88 이 쓰면 「tetremesh tetgen: 새 형상의 새 절점 %d 개 … 목록 세트(SID 88)」 · 없으면 경고 없음"
                  % (added, added), rc0 == 0 and rc1 == 0 and added > 0 and
                  ("[WARN] tetremesh tetgen: 새 형상의 새 절점 %d 개는" % added) in con1 and "목록 세트(SID 88)에 있었다" in con1 and "새 형상의 새 절점" not in con0,
                  (rc0, rc1, con1[-500:]))
        else:
            check("K-13e tetremesh — TetGen 없는 빌드(localimprove 로 돈다)는 새 형상 경고가 없다(나눔 절점은 갈림길 A3-2)",
                  rc0 == 0 and rc1 == 0 and "Backend: LocalImprove" in con1 and "새 형상의 새 절점" not in con1, (rc0, rc1, con1[-500:]))
        # tetgen + fallback localimprove — 엉킨 덱(겉면까지 흔든 tetramesh)에서 TetGen 이 못 한 패치를 localimprove 가 나눈다. A4 의 N 은 TetGen 의
        # 새 절점(Nodes added − 나눔 절점)이다. TetGen 없는 빌드는 localimprove 로만 돌아 A4 가 없다
        d = os.path.join(root, "k13h")
        os.makedirs(d)
        LI.jiggle_deck(os.path.join(REPO, "examples", "mesh", "tetramesh.k"), os.path.join(d, "tm.k"), 0.5, 0.8, 1)
        tm = open(os.path.join(d, "tm.k")).read()
        open(os.path.join(d, "tm.k"), "w").write(tm.replace("*END", "*SET_NODE_LIST\n" + f10(77) + "\n" + f10(1, 2, 3) + "\n*END", 1))
        open(os.path.join(d, "t.yaml"), "w").write("model: tm.k\noutput: o.k\nbackend: tetgen\nring_mode: node\nfallback: localimprove\n")
        rc, con = run(binary, d, "tetremesh", "t.yaml")
        added = int(re.search(r"Nodes added:\s+(\d+)", con).group(1)) if re.search(r"Nodes added:\s+(\d+)", con) else -1
        li = sum(int(x) for x in re.findall(r"LocalImprove: smoothMoves=\d+ flips=\d+ splits=\d+ newNodes=(\d+)", con))
        m = re.search(r"tetremesh tetgen: 새 형상의 새 절점 (\d+) 개", con)
        if "Backend: TetGen" in con:
            check("K-13h tetgen + localimprove 받기 — A4 의 새 절점 %s = Nodes added %d − 나눔 절점 %d" % (m.group(1) if m else "?", added, li),
                  rc == 0 and li > 0 and m and int(m.group(1)) == added - li, (rc, con[-500:]))
        else:
            check("K-13h TetGen 없는 빌드 — localimprove 로만 돌아 A4 경고가 없다", rc == 0 and not m, (rc, con[-400:]))
        d = os.path.join(root, "k13f")
        os.makedirs(d)
        rb = open(os.path.join(REPO, "examples", "replace_test", "base_model.k")).read()
        ryaml = ("base_model: base_model.k\noutput: out\noperations:\n  - type: replace\n    target_pid: 1\n    detail_flat: %s\n    shell_bent: %s\n"
                 "    prestress: true\nmaterial:\n  E: 210000.0\n  nu: 0.3\n" % (os.path.join(REPO, "tests", "test_shell_flat.k"),
                                                                        os.path.join(REPO, "tests", "test_shell_bent.k")))
        open(os.path.join(d, "r.yaml"), "w").write(ryaml)
        open(os.path.join(d, "base_model.k"), "w").write(rb)
        rc0, con0 = run(binary, d, "assemble", "r.yaml")
        open(os.path.join(d, "base_model.k"), "w").write(rb.replace("*END", "*SET_NODE_LIST\n" + f10(66) + "\n" + f10(9, 10) + "\n*END", 1))
        rc1, con1 = run(binary, d, "assemble", "r.yaml")
        check("K-13f0 replace — 지운 절점 9 · 10 이 세트 66 에 있으면 A4 경고가 아니라 rc 1 과 목록(사용자 결정 12-22) · 없으면 경고 없음",
              rc0 == 0 and "새 형상의 새 절점" not in con0 and rc1 == 1 and "*SET_NODE_LIST: 지운 절점 9, 10" in con1 and "새 형상의 새 절점" not in con1,
              (rc0, rc1, con1[-500:]))
        # 남는 절점(이웃 파트 2 와 나눠 쓰는 9 · 12)만 세트에 있으면 A4 경고 · rc 0
        e1 = next(l for l in rb.splitlines() if l.split()[:2] == ["1", "2"])
        shared = rb.replace(e1, "".join("%8d" % v for v in (1, 2, 1, 9, 12, 4, 5, 13, 16, 8)))
        open(os.path.join(d, "base_model.k"), "w").write(shared.replace("*END", "*SET_NODE_LIST\n" + f10(66) + "\n" + f10(9, 12) + "\n*END", 1))
        rc1, con1 = run(binary, d, "assemble", "r.yaml")
        check("K-13f replace — 바뀐 파트의 남는 절점을 세트 66 이 쓰면 「replace: 새 형상의 새 절점 … 목록 세트(SID 66)」",
              rc1 == 0 and re.search(r"\[WARN\] replace: 새 형상의 새 절점 \d+ 개는 .* 목록 세트\(SID 66\)에 있었다", con1),
              (rc0, rc1, con1[-500:]))
        # meshfix — gmsh 가 없으면 건너뛰지 않고 FAIL(meshfix 시험과 같은 규율)
        g = os.environ.get("KOOREMAPPER_GMSH")
        g = g if g and os.path.exists(g) else (os.path.join(REPO, "dist", "gmsh", "gmsh") if os.path.exists(os.path.join(REPO, "dist", "gmsh", "gmsh")) else None)
        if check("K-13g0 gmsh 를 찾았다(KOOREMAPPER_GMSH 또는 dist/gmsh/gmsh)", bool(g)):
            d = os.path.join(root, "k13g")
            os.makedirs(d)
            genv = dict(os.environ, KOOREMAPPER_GMSH=g)
            subprocess.run([binary, "generate", "--dim-i", "20", "--dim-j", "5", "arc", "demo"], cwd=d, capture_output=True, text=True, env=genv)
            src = open(os.path.join(d, "demo_flat_tet.k")).read().splitlines()
            xyz, mode = {}, None
            for l in src:
                if l.startswith("*"):
                    mode = l.strip().upper()
                    continue
                if mode == "*NODE" and l.strip() and not l.startswith("$"):
                    xyz[int(l[:8])] = tuple(float(l[8 + 16 * k:24 + 16 * k]) for k in range(3))
            lo = [min(q[k] for q in xyz.values()) for k in range(3)]
            hi = [max(q[k] for q in xyz.values()) for k in range(3)]
            corners = sorted(n for n, q in xyz.items() if all(abs(q[k] - lo[k]) < 1e-9 or abs(q[k] - hi[k]) < 1e-9 for k in range(3)))
            endi = max(k for k, l in enumerate(src) if l.strip().upper() == "*END")
            L = list(src)
            L[endi:endi] = ["*SET_NODE_LIST", f10(77), f10(*corners[:8]), "*BOUNDARY_SPC_NODE", f10(corners[0], 0, 1, 1, 1)]
            open(os.path.join(d, "mf.k"), "w").write("\n".join(L) + "\n")
            open(os.path.join(d, "mf.yaml"), "w").write("model: mf.k\noutput: mf_out.k\npid: 1\nlc_target: 5.0\n")
            open(os.path.join(d, "mf0.yaml"), "w").write("model: demo_flat_tet.k\noutput: mf0_out.k\npid: 1\nlc_target: 5.0\n")
            p1 = subprocess.run([binary, "meshfix", "mf.yaml"], cwd=d, capture_output=True, text=True, env=genv)
            p0 = subprocess.run([binary, "meshfix", "mf0.yaml"], cwd=d, capture_output=True, text=True, env=genv)
            con1, con0 = p1.stdout + p1.stderr, p0.stdout + p0.stderr
            m_add = re.search(r"Nodes added to model:\s*(\d+)", con1)
            m_w = re.search(r"\[WARN\] meshfix: 새 형상의 새 절점 (\d+) 개는 .* 목록 세트\(SID 77\) · \*BOUNDARY_SPC_NODE 줄\(절점 1\)에 있었다", con1)
            # 꼭짓점 8 개는 같은 자리 새 절점으로 옮겨 써(재결속) 세트 · SPC 를 받았다 — 경고의 수는 그것을 뺀다
            check("K-13g meshfix — 다시 짠 파트의 절점이 세트 77 · SPC 에 있으면 경고(수 = 더한 절점 − 재결속한 8) · 참조가 없으면 경고 없음",
                  p1.returncode == 0 and m_add and m_w and int(m_w.group(1)) == int(m_add.group(1)) - 8 and
                  p0.returncode == 0 and "새 형상의 새 절점" not in con0, (p1.returncode, p0.returncode, con1[-600:]))

        print("K-14  fillet 의 변환 옵션 자식(결정 A5)")
        PTS = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
        INV = (5, 6, 7, 8, 1, 2, 3, 4)
        for tag, extra in (("세트 있음", ["*SET_NODE_LIST", f10(5), f10(1, 2, 3, 4)]), ("세트 없음", [])):
            d = os.path.join(root, "k14_" + ("a" if extra else "b"))
            os.makedirs(d)
            F = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (k + 1, *q) for k, q in enumerate(PTS)]
            F += ["*PART", "conv", f10(1, 1, 1), "*SECTION_SOLID", f10(1, 23), "*MAT_ELASTIC", "%10d%10.2e%10.1f%10.2f" % (1, 7.8e-9, 210000.0, 0.3)]
            F += ["*ELEMENT_SOLID_H8TOH20", "%8d%8d" % (1, 1), "".join("%8d" % v for v in INV)] + extra + ["*END", ""]
            open(os.path.join(d, "h.k"), "w").write("\n".join(F))
            open(os.path.join(d, "f.yaml"), "w").write("base_model: h.k\noutput: f\noperations:\n  - type: fillet\n    target_pid: 1\n    radius: 0.001\n"
                                                        "    smooth_iter: 0\n    fix_jacobian: true\n")
            rc, con = run(binary, d, "assemble", "f.yaml")
            warned = "fillet: 변환 옵션 부모(_H8TOH*) 1 개를 _TET4TOTET10 사면체로 나눴다 — 그 부모의 절점이 목록 세트(SID 5)에 있다" in con
            check("K-14 fillet(%s) — 경고 %s" % (tag, "있음" if extra else "없음"), rc == 0 and warned == bool(extra) and ("_TET4TOTET10 사면체로 나눴다" in con) == bool(extra),
                  (rc, con[-500:]))

        print("K-15  tetremesh localimprove 의 나눔 절점(결정 A3-2)")
        # 늘인 팔면체 — 긴 대각선(5-6)을 가운데서 나눈다(새 절점 1 · 부모 5 · 6). 세트 8(모두) · 세트 9(5 · 6 — *LOAD_NODE_SET) · 세트 10(6 · 7) · 11(1 · 5) · IV · SPC
        P8 = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1.5), (0, 0, -1.5), (1.2, 1.2, 1.0)]
        O = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (i, *q) for i, q in enumerate(P8, 1)] + ["*ELEMENT_SOLID"]
        for e, t in enumerate(((6, 5, 1, 3), (6, 5, 3, 2), (6, 5, 2, 4), (6, 5, 4, 1)), 1):
            O.append("%8d%8d" % (e, 1) + "".join("%8d" % v for v in t + (t[3],) * 4))
        O += ["%8d%8d" % (5, 1) + "".join("%8d" % v for v in (1, 3, 5, 7, 7, 7, 7, 7)), "*PART", "octa", f10(1, 1, 1), "*SECTION_SOLID", f10(1, 13),
              "*MAT_ELASTIC", f10(1, "7.8E-9", "210000", "0.3")]
        refs = ["*SET_NODE_LIST", f10(8), f10(1, 2, 3, 4, 5, 6, 7), "*SET_NODE_LIST", f10(9), f10(5, 6), "*LOAD_NODE_SET", f10(9, 3, 1, "1.0"),
                "*SET_NODE_LIST", f10(10), f10(6, 7), "*SET_NODE_LIST", f10(11), f10(1, 5),   # 부모 하나만 든 세트 — 더할 것에 들지 않는다
                "*INITIAL_VELOCITY_NODE", f10(5, "0.0", "0.0", "-1000.0"), f10(6, "0.0", "0.0", "-3000.0"),
                "*BOUNDARY_SPC_NODE", f10(5, 0, 1, 1, 0), f10(6, 0, 1, 0, 1)]
        for tag, extra in (("참조 있음", refs), ("참조 없음", [])):
            d = os.path.join(root, "k15_" + ("a" if extra else "b"))
            os.makedirs(d)
            open(os.path.join(d, "o.k"), "w").write("\n".join(O + extra + ["*END", ""]))
            open(os.path.join(d, "t.yaml"), "w").write("model: o.k\noutput: r.k\nbackend: localimprove\nring_mode: face\nquality:\n  min_jacobian: 0.3\n")
            rc, con = run(binary, d, "tetremesh", "t.yaml")
            out = open(os.path.join(d, "r.k")).read() if rc == 0 else ""
            if extra:
                want = ["[WARN] tetremesh localimprove: 나눔 절점 1 개는 산출이 메시만이라 원본 덱의 세트 · 절점 줄에 넣지 않았다 — 원본 카드를 옮겨 붙일 때 "
                        "부모 절점 규칙(모서리 두 끝)으로 더할 것(사용자 결정 A3-2)",
                        "[WARN]   · 목록 절점 세트 SID 8 — 새 절점 1 개", "[WARN]   · *INITIAL_VELOCITY_NODE — 줄 1 개(두 끝 값의 가운데)",
                        "[WARN]   · *BOUNDARY_SPC_NODE — 줄 1 개(두 끝이 함께 막은 자유도)",
                        "[WARN]   · 절점 세트 SID 9 는 *LOAD_NODE_SET 이 쓴다 — 부모가 모두 든 새 절점 1 개를 넣지 않았다"]
                check("K-15a localimprove 나눔 절점 1 — 원본 카드에 더할 것 목록(세트 8 · IV 1 · SPC 1(함께 막은 x) · 하중 세트 9 경고) · 산출은 메시만 · A4 경고 없음",
                      rc == 0 and all(w in con for w in want) and "SID 10" not in con and "SID 11" not in con and "*SET_NODE" not in out and "새 형상의 새 절점" not in con,
                      (rc, con[-700:]))
            else:
                check("K-15b 참조 없는 덱 — 나눔 절점이 있어도 말이 없다", rc == 0 and "나눔 절점" not in con and "Nodes added:             1" in con, (rc, con[-400:]))
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print()
    if FAILS:
        print("FAIL %d  (OK %d)" % (len(FAILS), len(OKS)))
        for f in FAILS:
            print("  - " + f)
        sys.exit(1)
    print("OK %d" % len(OKS))


if __name__ == "__main__":
    main()
