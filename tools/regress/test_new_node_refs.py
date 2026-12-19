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
  시작 판(8ebc61a9)에서 빨강 — 시험 끝에 센다.

usage: test_new_node_refs.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []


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
        want = sum(iv_vz(p) for p in exp[n]) / len(exp[n])
        got = ivn.get(n)
        if not got or len(got) != 1 or abs(got[0][2] - want) > 1e-6 * max(1.0, abs(want)) or any(abs(got[0][k]) > 0 for k in (0, 1, 3, 4, 5)) or got[0][6] != 0:
            bad_iv.append((n, want, got))
    check("%s *INITIAL_VELOCITY_NODE — 새 절점마다 부모 vz 의 평균" % tag, not bad_iv, bad_iv[:4])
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
            want = 0 if later else sum(1 for n in new if parents_of(o[0][n], nodes, ents) <= orig)
            got = len(bset[0] & set(new)) if len(bset) == 1 else -1
            check("%s — boundary 세트(옛 절점 %d)의 새 중간절점 %d 개(%s)" % ("hex20 → boundary" if later else "boundary → hex20", len(orig), want,
                  "뒤 op 이 지은 세트 — 두 걸음과 같다" if later else "앞 op 이 덧붙인 세트 — 부모가 모두 든 것"),
                  rc == 0 and got == want and (later or want > 0), (rc, got, want, con[-500:]))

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
