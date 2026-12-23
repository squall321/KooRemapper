#!/usr/bin/env python3
# apply_carryover_plan 의 옵트인 둘(rebind: geometric · shared_nodes: follow)이 바꿔 넣는 PID 를 가리키는 카드를 자리로 잇고 나눔 절점을 옮기는지 보는 회귀 시험
"""`apply_carryover_plan` — DF-RL2 옵트인(2026-12-19 · 포털 계약 §6 · 사용자 결정 12-12 묻는 것 2 · 7).

왜 이 시험이 있나.
  11-07 결정(바꿔 넣거나 지우는 PID 를 절점 · 세그먼트 · 요소로 가리키는 카드 · 나눠 쓰는 절점은 거절 + 목록)은 기본값으로 남는다.
  옵트인 `rebind: geometric` 은 바꿔 넣는(remesh) PID 를 가리키는 칸을 새 조각에 자리로 잇는다 — 절점 하나는 새 변 길이 p50 × 1.0 안의 가장
  가까운 새 절점, 세트(세그먼트 · 요소)는 영역 덮기(옛 멤버가 덮던 겉면 · 부피 안에 중심이 드는 새 멤버를 모두 — 겉면 투영 · 중심 거리 ≤
  max(0.05 mm, 새 변 p50 × 0.1) · 법선 45° 안). 넘은 줄만 거절하고 목록에 싣는다(계획 전체는 사전 검사 규칙대로 쓰지 않는다).
  옵트인 `shared_nodes: follow` 는 transform · morph 줄의 나눠 쓴 절점을 움직이는 쪽으로 옮기고 이웃 요소에 관문(뒤집힘 — 몫 ≤ 0)을 건다.
  remesh · delete 줄은 follow 여도 거절이다. 11-07 에 같은 op 에서 적대적 검토가 「초록 관문 뒤 조용히 틀린 덱」 열하나를 찾았다 — 그래서
  신탁은 이 시험이 따로 잰다(바이너리의 보고를 믿지 않는다).

신탁.
  · 절점 하나(SPC · 이력 절점) — 산출의 새 번호가 이 시험이 고른 가장 가까운 조각 절점(번호는 보고의 shift 만큼 옮긴 것)이고 거리가 p50 안
  · 세그먼트 세트 — 산출 멤버(그 PID 몫)가 이 시험이 고른 집합과 같다(새 조각 겉면 면 가운데 중심이 옛 세그먼트에 tolF 안 · |법선 내적| ≥ cos45 ·
    감김은 가장 가까운 옛 세그먼트의 법선 쪽 — 고리 차례로 견준다)
  · 요소 세트 — 사면체(PID 5)는 새 요소 중심이 옛 멤버 사면체 안(또는 tolF 안), 셸(PID 4)은 투영 tolF 안 · 법선 45° 안
  · 산출의 어느 참조 칸도 지운 절점 · 요소를 가리키지 않는다 · 이 PID 들을 안 가리킨 카드(접촉 Card 1)는 그대로다
  · 허용 거리를 넘긴 줄(형상이 바뀐 자리의 PID 4 절점 SPC)만 rebind_far 로 거절되고 산출이 없다
  · follow — 나눔 절점이 x + 2 로 옮겨지고 이웃 사면체의 몫이 0.6(= 3/5) · 뒤집히면 quality_neighbour · 두 줄이 한 절점을 다르게 옮기면
    follow_conflict · remesh 줄은 follow 여도 shared_nodes
  · 잡음 모서리(사용자 결정 12-19) — 겹친 꼭짓점의 필렛 꼴 이웃(앞 모서리 부피 −2.78e-17)이 0.1 평행 이동하면 몫 1(그 모서리를 건넌다) ·
    한 꼭짓점의 두 변이 한 줄인 셸 이웃은 그 꼭짓점만 건넌다 — 전제(잡음이 덱에 있다)는 이 시험이 덱에서 따로 잰다
  · 처음부터 납작한 이웃(두께 0 CZM · 기운 평면의 납작 육면체 · 세 점 한 줄 셸 — 사용자 결정 12-19 VA 물음 6)은 거절하지 않고 shared[].flat 에 센다 ·
    강체로 60° 돈 셸 이웃은 몫 1 · 120° 는 꼭짓점 셈(−0.5 — 뒤집힘)
  · 검토 결정(12-19) — 셈 밖 이웃은 거절(Q1) · 쐐기는 Vol_I 표준 꼴까지 잰다(D1) · 셸 나비넥타이는 뒤집힘(Q2) · 모르는 꼴이 절점 세트 멤버를
    덮으면 rebind_unsupported(D2) · 표준 꼴 쐐기의 절점 세트 덮개는 육면체 신탁과 같다

usage: test_carryover_rebind.py <KooRemapper 바이너리>
"""
import hashlib
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
EX = os.path.join(REPO, "examples", "apply_carryover_plan")
FAILS, OKS = [], []
OP = "apply_carryover_plan"
COS45 = math.cos(math.pi / 4)
HEXF = [(0, 4, 7, 3), (1, 2, 6, 5), (0, 1, 5, 4), (3, 7, 6, 2), (0, 3, 2, 1), (4, 5, 6, 7)]
TETF = [(0, 2, 1), (0, 1, 3), (1, 2, 3), (2, 0, 3)]


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[:400]))
    print("  %-70s %s" % (name[:70], "OK" if cond else "FAIL"))
    return cond


def run(binary, d, yaml_text):
    with open(os.path.join(d, "c.yaml"), "w", encoding="utf-8") as f:
        f.write(yaml_text)
    p = subprocess.run([binary, OP, "c.yaml"], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


# ── 덱 읽기(이 시험의 리더 — 바이너리와 따로) ─────────────────────────────────────────
def load_rep(d):
    """보고(없으면 빈 꼴 — 옛 바이너리 · 쓰지 못한 실행도 항목마다 FAIL 로 센다)."""
    try:
        r = json.load(open(os.path.join(d, "out_carryover.json"), encoding="utf-8"))
    except (OSError, ValueError):
        r = {}
    for k, v in (("problems", []), ("warnings", []), ("rebind", []), ("shared", []), ("policy", {}), ("shift", None)):
        r.setdefault(k, v)
    return r


def read_k(path):
    """절점 · 요소(번호 → (PID, 절점, 셸인가)) · 블록(키워드 → [(키워드 줄, [데이터 줄])]) — 없는 파일은 빈 덱."""
    nodes, elems, blocks = {}, {}, []
    kw, data, start = None, [], 0
    raw = open(path, encoding="utf-8").read().split("\n") if os.path.exists(path) else []

    def flush():
        if kw is not None:
            blocks.append((kw, start, data))

    for i, ln in enumerate(raw):
        if ln.startswith("*"):
            flush()
            kw, data, start = ln.strip().split()[0].upper(), [], i
            continue
        if ln.startswith("$"):
            continue
        data.append(ln)
        if kw == "*NODE" and ln.strip():
            nodes[int(ln[0:8])] = (float(ln[8:24]), float(ln[24:40]), float(ln[40:56]))
        elif kw in ("*ELEMENT_SOLID", "*ELEMENT_SHELL") and ln.strip():
            f = [int(ln[i2:i2 + 8]) for i2 in range(0, 80, 8) if ln[i2:i2 + 8].strip()]
            elems[f[0]] = (f[1], f[2:], kw == "*ELEMENT_SHELL")
    flush()
    return nodes, elems, blocks, raw


def ints(line, w=10):
    out = []
    for k in range(0, len(line), w):
        t = line[k:k + w].strip()
        if t:
            out.append(int(t))
    return out


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def unit(v):
    m = math.sqrt(dot(v, v))
    return (v[0] / m, v[1] / m, v[2] / m) if m > 0 else (0.0, 0.0, 0.0)


def face_normal(ps):
    if len(ps) == 3:
        return unit(cross(sub(ps[1], ps[0]), sub(ps[2], ps[0])))
    return unit(cross(sub(ps[2], ps[0]), sub(ps[3], ps[1])))


def centroid(ps):
    return tuple(sum(p[k] for p in ps) / len(ps) for k in range(3))


def pt_tri(p, a, b, c):
    """점에서 삼각형까지 — 평면 투영이 안이면 그 거리, 아니면 세 모서리까지의 최소(바이너리와 다른 꼴의 셈)."""
    n = cross(sub(b, a), sub(c, a))
    nn = dot(n, n)
    if nn > 0:
        t = dot(sub(p, a), n) / nn
        q = (p[0] - n[0] * t, p[1] - n[1] * t, p[2] - n[2] * t)
        inside = all(dot(cross(sub(v1, v0), sub(q, v0)), n) >= -1e-12 * nn for v0, v1 in ((a, b), (b, c), (c, a)))
        if inside:
            return abs(t) * math.sqrt(nn)

    def seg(u, v):
        uv = sub(v, u)
        L = dot(uv, uv)
        s = max(0.0, min(1.0, dot(sub(p, u), uv) / L)) if L > 0 else 0.0
        return math.dist(p, (u[0] + uv[0] * s, u[1] + uv[1] * s, u[2] + uv[2] * s))

    return min(seg(a, b), seg(b, c), seg(c, a))


def pt_poly(p, ps):
    d = pt_tri(p, ps[0], ps[1], ps[2])
    if len(ps) == 4:
        d = min(d, pt_tri(p, ps[0], ps[2], ps[3]))
    return d


def in_tet(p, a, b, c, d):
    def v(x, y, z, w):
        return dot(sub(y, x), cross(sub(z, x), sub(w, x)))

    V = v(a, b, c, d)
    s = 1 if V > 0 else -1
    e = 1e-12 * abs(V)
    return s * v(p, b, c, d) >= -e and s * v(a, p, c, d) >= -e and s * v(a, b, p, d) >= -e and s * v(a, b, c, p) >= -e


def pt_tet(p, ps):
    if in_tet(p, *ps):
        return 0.0
    return min(pt_tri(p, ps[f[0]], ps[f[1]], ps[f[2]]) for f in TETF)


def uniq(seq):
    out = []
    for x in seq:
        if x > 0 and x not in out:
            out.append(x)
    return out


def ring(t):
    """고리 차례(방향 지킴) — 가장 작은 번호부터 돈다 · 삼각(n4 = n3)은 셋."""
    u = uniq(list(t))
    k = u.index(min(u))
    return tuple(u[k:] + u[:k])


def frag(d, pid):
    nodes, elems, _b, _r = read_k(os.path.join(d, "fragment_%d.k" % pid))
    return nodes, elems


def p50(nodes, elems):
    E = {}
    for _e, (_p, ns, sh) in elems.items():
        u = uniq(ns)
        if sh or len(u) == 4 and len(ns) >= 4 and ns[3:].count(ns[3]) == len(ns[3:]):
            pairs = [(u[k], u[(k + 1) % len(u)]) for k in range(len(u))] if sh else [(u[0], u[1]), (u[1], u[2]), (u[2], u[0]), (u[0], u[3]), (u[1], u[3]), (u[2], u[3])]
        else:
            pairs = [(ns[a], ns[b]) for a, b in ((0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7))]
        for a, b in pairs:
            E[(min(a, b), max(a, b))] = math.dist(nodes[a], nodes[b])
    L = sorted(E.values())
    return L[len(L) // 2]


def boundary_faces(nodes, elems):
    """새 조각 겉면 — 셸은 요소 면, 사면체는 한 번 쓰인 면(바깥 감김)."""
    out, cnt, keep = [], {}, {}
    for _e, (_p, ns, sh) in elems.items():
        if sh:
            out.append(tuple(uniq(ns[:4])))
            continue
        u = uniq(ns)
        for f in TETF:
            q = tuple(u[i] for i in f)
            k = tuple(sorted(q))
            cnt[k] = cnt.get(k, 0) + 1
            keep[k] = q
    out += [keep[k] for k, c in cnt.items() if c == 1]
    return out


# ── K2 덱 — 예제에 remesh PID 를 가리키는 카드를 덧붙인다 ─────────────────────────────
def i10(v):
    return "%10d" % v


def stage(name):
    d = os.path.join(TMP, name)
    shutil.copytree(EX, d)
    return d


def reseal(d, files=()):
    p = json.load(open(os.path.join(d, "plan.json"), encoding="utf-8"))
    p["deck"]["sha256"] = sha(os.path.join(d, "deck.k"))
    for f in files:
        p["files"][f] = {"sha256": sha(os.path.join(d, f)), "bytes": os.path.getsize(os.path.join(d, f))}
    json.dump(p, open(os.path.join(d, "plan.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def append_cards(d, add):
    path = os.path.join(d, "deck.k")
    lines = open(path, encoding="utf-8").read().split("\n")
    end = max(i for i, l in enumerate(lines) if l.strip().upper().startswith("*END"))
    lines[end:end] = add
    open(path, "w", encoding="utf-8").write("\n".join(lines))
    reseal(d)


def k2_cards(nodes, elems, far_node=None):
    def free_faces(pid):
        cnt, keep = {}, {}
        for _e, (p, ns, sh) in elems.items():
            if p != pid or sh:
                continue
            for f in HEXF:
                q = tuple(ns[i] for i in f)
                k = tuple(sorted(set(q)))
                cnt[k] = cnt.get(k, 0) + 1
                keep[k] = q
        return [keep[k] for k, c in cnt.items() if c == 1 and len(k) >= 3]

    cz = lambda ns: sum(nodes[n][2] for n in set(ns)) / len(set(ns))
    cx = lambda ns: sum(nodes[n][0] for n in set(ns)) / len(set(ns))
    f6 = free_faces(6)
    zmin6 = min(cz(f) for f in f6)
    seg101 = sorted(f for f in f6 if abs(cz(f) - zmin6) < 1e-6)
    s4 = sorted((e, ns) for e, (p, ns, sh) in elems.items() if p == 4 and sh)
    xmin4 = min(cx(ns) for _e, ns in s4)
    seg102 = [ns[:4] for _e, ns in s4 if cx(ns) < xmin4 + 1.5]
    sh103 = [e for e, ns in s4 if cx(ns) < xmin4 + 1.5]
    t5 = sorted((e, ns) for e, (p, ns, sh) in elems.items() if p == 5 and not sh)
    zs = sorted(cz(ns) for _e, ns in t5)
    zmid = zs[len(zs) // 2]
    so104 = [e for e, ns in t5 if cz(ns) < zmid]
    add = ["*SET_SEGMENT_TITLE", "K2 PID6 bottom", i10(101)] + ["".join(i10(n) for n in f) for f in seg101]
    add += ["*SET_SEGMENT", i10(102)] + ["".join(i10(n) for n in ns) for ns in seg102]
    add += ["*SET_SHELL_LIST", i10(103)] + ["".join(i10(v) for v in sh103[k:k + 8]) for k in range(0, len(sh103), 8)]
    add += ["*SET_SOLID", i10(104)] + ["".join(i10(v) for v in so104[k:k + 8]) for k in range(0, len(so104), 8)]
    add += ["*SET_NODE_LIST", i10(105)] + [i10(1) + i10(2) + i10(3)]   # PID 1 절점만 — 그대로 남아야 한다
    seg108 = [(f[0], f[3], f[2], f[1]) for f in seg101]                    # 101 을 거꾸로 감은 것(안쪽 법선) — 새 세그먼트도 거꾸로 감겨야 한다
    add += ["*SET_SEGMENT", i10(108)] + ["".join(i10(n) for n in f) for f in seg108]
    add += ["*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID", i10(77) + "K2 contact", i10(101) + i10(1) + i10(0) + i10(3), "", ""]
    n6 = sorted({n for f in seg101 for n in f})[:3]
    add += ["*BOUNDARY_SPC_NODE"] + [i10(n) + i10(0) + i10(1) + i10(1) + i10(1) + i10(0) + i10(0) + i10(0) for n in n6]
    n5 = sorted({n for _e, ns in t5 for n in ns})[:2]
    add += ["*DATABASE_HISTORY_NODE", "".join(i10(n) for n in n5)]
    if far_node:
        add += ["*BOUNDARY_SPC_NODE", i10(far_node) + i10(0) + i10(1) + i10(1) + i10(1) + i10(0) + i10(0) + i10(0)]
    return add, {"seg101": seg101, "seg102": seg102, "sh103": sh103, "so104": so104, "spc": n6, "hist": n5, "seg108": seg108}


def set_block(blocks, kw_prefix, sid):
    for kw, start, data in blocks:
        if not kw.startswith(kw_prefix):
            continue
        rows = [l for l in data if l.strip()]
        t = 1 if kw.endswith("_TITLE") else 0
        if len(rows) > t and rows[t][:10].strip() == str(sid):   # Card 1 의 SID 칸(뒤 DA1 ~ DA4 는 실수)
            return kw, rows[t + 1:]
    return None, []


def main(binary):
    global TMP
    TMP = tempfile.mkdtemp(prefix="krb_")
    try:
        dn, de, _db, _dr = read_k(os.path.join(EX, "deck.k"))
        fr = {pid: frag(EX, pid) for pid in (4, 5, 6)}
        p50s = {pid: p50(*fr[pid]) for pid in (4, 5, 6)}

        print("A 기본(refuse) — 11-07 그대로 거절")
        d = stage("k2_refuse")
        add, ref = k2_cards(dn, de)
        append_cards(d, add)
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\n")
        rep = load_rep(d)
        kinds = sorted({p["kind"] for p in rep["problems"]})
        check("A-1 rc 1 · 산출 없음", rc == 1 and not os.path.exists(os.path.join(d, "out.k")), out[-300:])
        check("A-2 node_ref · elem_ref · contact_side 로 거절", kinds == ["contact_side", "elem_ref", "node_ref"], kinds)
        check("A-3 보고 policy refuse · rebind 빈 목록", rep["policy"] == {"rebind": "refuse", "shared_nodes": "refuse", "rebind_tol": None, "new_part_contacts": "report", "new_part_velocity": "report"} and rep["rebind"] == [],
              rep.get("policy"))

        print("B geometric — 자리로 잇는다(신탁은 이 시험의 셈)")
        d = stage("k2_geo")
        append_cards(d, add)
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nrebind: geometric\n")
        check("B-1 rc 0 · 산출 있음", rc == 0 and os.path.exists(os.path.join(d, "out.k")), out[-400:])
        rep = load_rep(d)
        shift = rep["shift"]["node"] if rep["shift"] else 0
        eshift = rep["shift"]["elem"] if rep["shift"] else 0
        on, oe, ob, oraw = read_k(os.path.join(d, "out.k"))
        check("B-2 policy geometric · 블록 일곱", rep["policy"].get("rebind") == "geometric" and len(rep["rebind"]) == 7, rep["rebind"])
        # 절점 하나 — 가장 가까운 조각 절점(옮긴 번호)
        def nearest(pid, x):
            fn, _fe = fr[pid]
            best = min(fn, key=lambda n: (math.dist(fn[n], x), n))
            return best + shift, math.dist(fn[best], x)

        def node_oracle(pid, members, sh):
            """덮개 — 멤버로만 된 옛 요소(부피 · 셸 면) · 솔리드 겉면 면 · 두 끝이 멤버인 요소 모서리 · 그 밖은 외딴 멤버(가장 가까운 새 절점)."""
            fn, fe = fr[pid]
            tolF = max(0.05, 0.1 * p50s[pid])
            M = set(members)
            els = [(ns, sh) for _e, (p_, ns, sh) in sorted(de.items()) if p_ == pid]
            vols, faces, segs, cov = [], [], set(), set()
            fuse = {}
            for ns, sh in els:
                u = uniq(ns)
                if sh:
                    if set(u) <= M:
                        faces.append([dn[n] for n in u]); cov |= set(u)
                    for k in range(len(u)):
                        a, b = u[k], u[(k + 1) % len(u)]
                        if a in M and b in M: segs.add((min(a, b), max(a, b)))
                    continue
                if len(u) == 4:
                    if set(u) <= M:
                        vols.append([dn[n] for n in u]); cov |= set(u)
                    fl, el = [(u[0], u[2], u[1]), (u[0], u[1], u[3]), (u[1], u[2], u[3]), (u[2], u[0], u[3])], \
                        [(u[0], u[1]), (u[1], u[2]), (u[2], u[0]), (u[0], u[3]), (u[1], u[3]), (u[2], u[3])]
                else:
                    if set(ns) <= M:   # 육면체 부피 — 대각선 0-6 둘레 사면체 여섯(면이 평평한 예제 상자 메시에서 육면체 거리와 같다)
                        for t in ((0, 1, 2, 6), (0, 2, 3, 6), (0, 3, 7, 6), (0, 7, 4, 6), (0, 4, 5, 6), (0, 5, 1, 6)):
                            vols.append([dn[ns[i]] for i in t])
                        cov |= set(ns)
                    fl = [tuple(ns[i] for i in f) for f in HEXF]
                    el = [(ns[a], ns[b]) for a, b in ((0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7))]
                for f in fl:
                    fuse.setdefault(tuple(sorted(f)), []).append(f)
                for a, b in el:
                    if a in M and b in M: segs.add((min(a, b), max(a, b)))
            for k, fs in fuse.items():
                if len(fs) == 1 and set(k) <= M:
                    faces.append([dn[n] for n in fs[0]]); cov |= set(k)
            for a, b in segs: cov |= {a, b}

            def seg_d(q, a, b):
                ab = sub(b, a); L = dot(ab, ab)
                t = max(0.0, min(1.0, dot(sub(q, a), ab) / L)) if L > 0 else 0.0
                return math.dist(q, (a[0] + ab[0] * t, a[1] + ab[1] * t, a[2] + ab[2] * t))
            want = set()
            for n, q in fn.items():
                if any(pt_tet(q, v) <= tolF for v in vols) or any(pt_poly(q, f) <= tolF for f in faces) or \
                   any(seg_d(q, dn[a], dn[b]) <= tolF for a, b in segs):
                    want.add(n + sh)
            for m in M - cov:
                want.add(min(fn, key=lambda x: (math.dist(fn[x], dn[m]), x)) + sh)
            return want

        _k, spc_rows = None, []
        for kw, start, data in ob:
            if kw == "*BOUNDARY_SPC_NODE":
                spc_rows = [ints(l)[0] for l in data if l.strip()]
        want = node_oracle(6, ref["spc"], shift)
        spc_vals = [l[10:] for kw, start, data in ob if kw == "*BOUNDARY_SPC_NODE" for l in data if l.strip()]
        check("B-3 SPC 줄 셋(PID 6 절점)을 절점 세트처럼 덮어 새 절점마다 한 줄 · 값 칸은 옛 줄 그대로(검토 Q3 — %d 줄)" % len(want),
              spc_rows == sorted(want) and len(want) >= 3 and set(spc_vals) == {i10(0) + i10(1) + i10(1) + i10(1) + i10(0) + i10(0) + i10(0)},
              (spc_rows, sorted(want), set(spc_vals)))
        hist = []
        for kw, start, data in ob:
            if kw == "*DATABASE_HISTORY_NODE":
                hist = ints([l for l in data if l.strip()][0])
        want = [nearest(5, dn[n])[0] for n in ref["hist"]]
        check("B-4 이력 절점 둘이 가장 가까운 새 절점으로", hist == want, (hist, want))
        # 세그먼트 세트 — 그 PID 몫이 신탁과 같다(고리 차례로 감김까지)
        def seg_oracle(pid, old_segs):
            fn, fe = fr[pid]
            tolF = max(0.05, 0.1 * p50s[pid])
            olds = []
            for s in old_segs:
                ps = [dn[n] for n in uniq(s)]
                olds.append((ps, face_normal(ps), centroid(ps)))
            want = set()
            for f in boundary_faces(fn, fe):
                ps = [fn[n] for n in f]
                c, nf = centroid(ps), face_normal(ps)
                best, bd = None, float("inf")
                for o in olds:
                    if abs(dot(nf, o[1])) < COS45:
                        continue
                    dd = pt_poly(c, o[0])
                    if dd < bd:
                        bd, best = dd, o
                if best is None or bd > tolF:
                    continue
                ids = [n + shift for n in f]
                if dot(nf, best[1]) < 0:
                    ids = [ids[0]] + ids[1:][::-1]
                want.add(ring(ids))
            return want

        for sid, pid, old in ((101, 6, ref["seg101"]), (102, 4, ref["seg102"]), (108, 6, ref["seg108"])):
            kw, rows = set_block(ob, "*SET_SEGMENT", sid)
            got = {ring(ints(r)[:4]) for r in rows}
            want = seg_oracle(pid, old)
            check("B-5 세그먼트 세트 %d(PID %d) 멤버 · 감김이 신탁과 같다(%d)" % (sid, pid, len(want)), got == want and len(want) > 0,
                  (len(got), len(want), sorted(got ^ want)[:4]))
        # 요소 세트 — 셸(PID 4) · 사면체(PID 5)
        g101 = {ring(ints(r)[:4]) for r in set_block(ob, "*SET_SEGMENT", 101)[1]}
        g108 = {ring(ints(r)[:4]) for r in set_block(ob, "*SET_SEGMENT", 108)[1]}
        check("B-13 거꾸로 감은 세트 108 은 101 과 같은 면을 거꾸로 감는다", g108 and g108 == {ring([t[0]] + list(t[1:])[::-1]) for t in g101}, (len(g101), len(g108)))
        kw, rows = set_block(ob, "*SET_SHELL", 103)
        got = {v for r in rows for v in ints(r)}
        fn, fe = fr[4]
        tolF = max(0.05, 0.1 * p50s[4])
        olds = [([dn[n] for n in uniq(de[e][1][:4])]) for e in ref["sh103"]]
        want = set()
        for e, (p, ns, sh) in fe.items():
            ps = [fn[n] for n in uniq(ns[:4])]
            c, nf = centroid(ps), face_normal(ps)
            if any(abs(dot(nf, face_normal(o))) >= COS45 and pt_poly(c, o) <= tolF for o in olds):
                want.add(e + eshift)
        check("B-6 셸 세트 103 멤버가 신탁과 같다(%d)" % len(want), got == want and want, (len(got), len(want)))
        kw, rows = set_block(ob, "*SET_SOLID", 104)
        got = {v for r in rows for v in ints(r)}
        fn, fe = fr[5]
        tolF = max(0.05, 0.1 * p50s[5])
        olds = [[dn[n] for n in uniq(de[e][1])] for e in ref["so104"]]
        want = set()
        for e, (p, ns, sh) in fe.items():
            c = centroid([fn[n] for n in uniq(ns)])
            if any(pt_tet(c, o) <= tolF for o in olds):
                want.add(e + eshift)
        check("B-7 솔리드 세트 104 멤버가 신탁과 같다(%d)" % len(want), got == want and want, (len(got), len(want), sorted(got ^ want)[:6]))
        # 지운 번호를 가리키는 칸이 없다 · 손대지 않을 카드는 그대로
        removed_n = {n for _e, (p, ns, sh) in de.items() if p in (4, 5, 6) for n in ns}
        removed_e = {e for e, (p, ns, sh) in de.items() if p in (4, 5, 6)}
        refs = set(spc_rows) | set(hist)
        for sid in (101, 102):
            refs |= {v for r in set_block(ob, "*SET_SEGMENT", sid)[1] for v in ints(r)[:4]}
        els = {v for r in set_block(ob, "*SET_SHELL", 103)[1] + set_block(ob, "*SET_SOLID", 104)[1] for v in ints(r)}
        check("B-8 참조 칸이 지운 절점 · 요소를 가리키지 않는다", bool(on) and not (refs & removed_n) and not (els & removed_e), (sorted(refs & removed_n)[:5], sorted(els & removed_e)[:5]))
        check("B-9 새 번호가 산출에 정의돼 있다(절점 · 요소)", bool(on) and refs <= set(on) and els <= set(oe), (sorted(refs - set(on))[:5], sorted(els - set(oe))[:5]))
        kw, rows = set_block(ob, "*SET_NODE", 105)
        check("B-10 PID 를 안 가리킨 절점 세트 · 접촉 Card 1 은 그대로", [ints(r) for r in rows] == [[1, 2, 3]] and
              any(l.startswith(i10(101) + i10(1) + i10(0) + i10(3)) for l in oraw), rows)
        e = {(x["kind"], x["pid"]): x for x in rep["rebind"]}
        e.setdefault(("segment_set", 6), {"before": -1, "after": -2, "tol_mm": -1})
        e.setdefault(("node", 5), {"tol_mm": -1})
        e.setdefault(("node_lines", 6), {"tol_mm": -1, "isolated_tol_mm": -1, "before": -1, "after": -2})
        check("B-11 보고 — 세그먼트 101 의 before 는 옛 수 · after 는 산출 수 · tol_mm 은 max(0.05, 0.1 p50)",
              e[("segment_set", 6)]["before"] == len(ref["seg101"]) and e[("segment_set", 6)]["after"] == len(set_block(ob, "*SET_SEGMENT", 101)[1]) and
              abs(e[("segment_set", 6)]["tol_mm"] - max(0.05, 0.1 * p50s[6])) < 1e-9, e.get(("segment_set", 6)))
        check("B-12 보고 — 절점 하나 칸(이력 절점)의 tol_mm 은 새 변 p50", abs(e[("node", 5)]["tol_mm"] - p50s[5]) < 1e-9, e.get(("node", 5)))
        check("B-14 보고 — SPC 줄 묶음은 kind node_lines · before 3 · after 새 줄 수 · tol_mm 덮개 · isolated_tol_mm p50",
              e[("node_lines", 6)]["before"] == 3 and e[("node_lines", 6)]["after"] == len(spc_rows) and
              abs(e[("node_lines", 6)]["tol_mm"] - max(0.05, 0.1 * p50s[6])) < 1e-9 and abs(e[("node_lines", 6)]["isolated_tol_mm"] - p50s[6]) < 1e-9,
              e.get(("node_lines", 6)))

        print("C 허용 거리를 넘긴 줄만 거절")
        fn4 = fr[4][0]
        old4 = sorted({n for _e, (p, ns, sh) in de.items() if p == 4 for n in ns})
        far = max(old4, key=lambda n: min(math.dist(dn[n], q) for q in fn4.values()))
        far_d = min(math.dist(dn[far], q) for q in fn4.values())
        d = stage("k2_far")
        add_far, _r = k2_cards(dn, de, far_node=far)
        append_cards(d, add_far)
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nrebind: geometric\n")
        rep = load_rep(d)
        probs = [(p["kind"], p["pid"]) for p in rep["problems"]]
        check("C-1 rc 1 · 산출 없음 · 형상이 바뀐 자리(%.3f mm > p50 %.3f)" % (far_d, p50s[4]), rc == 1 and not os.path.exists(os.path.join(d, "out.k")) and far_d > p50s[4], out[-300:])
        check("C-2 거절은 그 SPC 줄 하나(rebind_far · PID 4)", probs == [("rebind_far", 4)] and str(far) in rep["problems"][0]["detail"], probs)
        refused = [x for x in rep["rebind"] if x["refused"]]
        check("C-3 보고 rebind 의 refused 에 그 절점", [x["refused"] for x in refused] == [[far]], refused)
        d = stage("k2_tol")
        append_cards(d, add_far)
        mult = round(far_d / p50s[4] * 1.05, 4)   # rebind_tol 은 배수다(사용자 결정 12-19 물음 5) — 두 기본 거리에 같이 곱한다
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nrebind: geometric\nrebind_tol: %s\n" % mult)
        rep = load_rep(d)
        e = {(x["kind"], x["pid"], x["id"]): x for x in rep["rebind"]}
        check("C-4 rebind_tol %s(배수)이면 그 줄도 이어지고 rc 0 · policy 에 %s" % (mult, mult), rc == 0 and rep["policy"].get("rebind_tol") == mult, out[-300:])
        check("C-4b 두 거리에 같은 배수 — 외딴 절점 isolated_tol_mm = p50 × %s · 세트 tol_mm = max(0.05, 0.1 p50) × %s(두 거리의 비가 지켜진다)" % (mult, mult),
              abs(e.get(("node_lines", 4, None), {}).get("isolated_tol_mm", -1) - p50s[4] * mult) < 1e-9 and
              abs(e.get(("segment_set", 6, 101), {}).get("tol_mm", -1) - max(0.05, 0.1 * p50s[6]) * mult) < 1e-9, list(e)[:8])

        # 형상이 바뀐 자리의 PID 4 셸 — 중심이 새 조각 셸 면에서 tolF 밖인 옛 셸을 세그먼트 세트 · 셸 세트로(그 두 블록만 거절)
        fn4, fe4 = fr[4]
        tol4 = max(0.05, 0.1 * p50s[4])
        newf = [[fn4[n] for n in uniq(ns[:4])] for _e, (p_, ns, sh) in fe4.items()]
        moved = [e for e, (p_, ns, sh) in sorted(de.items()) if p_ == 4 and sh and
                 min(pt_poly(centroid([dn[n] for n in uniq(ns[:4])]), f) for f in newf) > tol4]
        d = stage("k2_farset")
        extra = ["*SET_SEGMENT", i10(106)] + ["".join(i10(n) for n in de[e][1][:4]) for e in moved]
        extra += ["*SET_SHELL_LIST", i10(107)] + ["".join(i10(v) for v in moved[k:k + 8]) for k in range(0, len(moved), 8)]
        append_cards(d, add + extra)
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nrebind: geometric\n")
        rep = load_rep(d)
        far_blocks = sorted((x["kind"], x["id"], len(x["refused"])) for x in rep["rebind"] if x["refused"])
        check("C-5 형상이 바뀐 자리의 옛 셸 %d 개 — 세그먼트 세트 106 · 셸 세트 107 만 rebind_far" % len(moved),
              rc == 1 and len(moved) > 0 and [(p_["kind"], p_["pid"]) for p_ in rep["problems"]] == [("rebind_far", 4), ("rebind_far", 4)] and
              far_blocks == [("element_set", 107, min(20, len(moved))), ("segment_set", 106, min(20, len(moved)))], (rep["problems"], far_blocks))

        near_d = {n: min(math.dist(dn[n], q) for q in fn4.values()) for n in old4}
        mid = min((n for n in old4 if 0.2 < near_d[n] < 0.5), key=lambda n: (abs(near_d[n] - 0.35), n))
        d = stage("k2_justfar")
        append_cards(d, ["*BOUNDARY_SPC_NODE", i10(mid) + i10(0) + i10(1) + i10(1) + i10(1) + i10(0) + i10(0) + i10(0)])
        tol = round(near_d[mid] / p50s[4] * 0.95, 6)   # 배수 — p50 × tol 이 그 거리의 0.95
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nrebind: geometric\nrebind_tol: %s\n" % tol)
        rep = load_rep(d)
        check("C-6 가장 가까운 새 절점(%.4f)이 p50 × rebind_tol(%.4f 배) 바로 밖 — 그 줄만 rebind_far" % (near_d[mid], tol),
              rc == 1 and [(p_["kind"], p_["pid"]) for p_ in rep["problems"]] == [("rebind_far", 4)], (rep["problems"], out[-200:]))
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nrebind: geometric\nrebind_tol: %s\n" % round(near_d[mid] / p50s[4] * 1.05, 6))
        check("C-7 같은 줄 — 배수를 바로 넘기면 rc 0", rc == 0, out[-200:])

        print("G 칸 꼴 — 쉼표 줄 · 세그먼트 A1 ~ A4 · 평범한 세트의 _ADD · 족이 다른 칸")
        d = stage("k2_forms")
        spc2 = ref["spc"][1]
        seg0 = "".join(i10(n) for n in ref["seg101"][0])
        extra = ["*BOUNDARY_SPC_NODE", "%d,0,1,1,1,0,0,0" % spc2,
                 "*SET_SEGMENT", i10(201) + "       0.0       0.0       0.0       0.0", seg0 + "       1.5       2.5       3.5       4.5",
                 "*SET_SEGMENT_ADD", i10(202), i10(101) + i10(201),
                 "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE", i10(202) + i10(1) + i10(0) + i10(3), "", ""]
        append_cards(d, add + extra)
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nrebind: geometric\n")
        _on, _oe, ob2, oraw2 = read_k(os.path.join(d, "out.k"))
        want_spc = nearest(6, dn[spc2])[0]
        check("G-1 평범한 세트의 _ADD 를 쓰는 접촉은 거절하지 않는다(rc 0)", rc == 0, out[-300:])
        check("G-2 쉼표 줄의 SPC 도 가장 가까운 새 절점으로 · 쉼표 꼴 그대로", ("%d,0,1,1,1,0,0,0" % want_spc) in oraw2, want_spc)
        _k, rows201 = set_block(ob2, "*SET_SEGMENT", 201)
        check("G-3 세그먼트의 A1 ~ A4 는 그 옛 줄의 글자 그대로(%d 줄)" % len(rows201),
              rows201 and all(r.endswith("       1.5       2.5       3.5       4.5") for r in rows201), rows201[:3])
        d = stage("k2_family")
        append_cards(d, add + ["*SET_SHELL_LIST", i10(203), i10(ref["so104"][0])])
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nrebind: geometric\n")
        rep = load_rep(d)
        check("G-4 셸 세트가 PID 5 솔리드 번호를 가리키면 rebind_unsupported(PID 5) 하나", rc == 1 and
              [(p_["kind"], p_["pid"]) for p_ in rep["problems"]] == [("rebind_unsupported", 5)], rep["problems"])

        print("H 절점 세트 영역 덮기 · 이력 요소 · 요소 죽임(사용자 결정 12-19 물음 1 — a (가) · b (나))")
        # PID 6(육면체) 바닥 면 절점 세트 — 겉면 면 · 모서리 덮개 · PID 6 바닥 한 모서리 줄 — 모서리 덮개 · 서로 이웃 아닌 두 절점 — 외딴 멤버 ·
        # PID 5(사면체) 절점 전부 — 부피 덮개 · CNRB(NSID 205 · PNODE) · 절점 세트 접촉(STYP 4) · 이력 솔리드 · 셸
        bottom6 = sorted({n for f in ref["seg101"] for n in f})
        ymin = min(dn[n][1] for n in bottom6)
        edge6 = sorted(n for n in bottom6 if abs(dn[n][1] - ymin) < 1e-9)
        hex6 = [ns for _e, (p_, ns, sh) in sorted(de.items()) if p_ == 6 and not sh]
        nbr = {n: set() for n in bottom6}
        for ns in hex6:
            for a, b in ((0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)):
                if ns[a] in nbr: nbr[ns[a]].add(ns[b])
                if ns[b] in nbr: nbr[ns[b]].add(ns[a])
        lone = [bottom6[0]]
        lone.append(next(n for n in bottom6[::-1] if n not in nbr[bottom6[0]] and not any(n in nbr[m] for m in lone)))
        # 부피 세트 — PID 5 아래 절반 사면체 가운데 네 꼭짓점이 모두 새 조각 안에 드는 것들의 절점(형상이 바뀐 자리는 빼야 이어진다)
        fn5, fe5 = fr[5]
        tets5 = [[fn5[n] for n in uniq(ns)] for _e, (p_, ns, sh) in fe5.items()]
        grid5 = {}
        for ti, t in enumerate(tets5):
            lo = [min(p[k] for p in t) for k in range(3)]; hi = [max(p[k] for p in t) for k in range(3)]
            for gx in range(int(math.floor(lo[0])), int(math.floor(hi[0])) + 1):
                for gy in range(int(math.floor(lo[1])), int(math.floor(hi[1])) + 1):
                    for gz in range(int(math.floor(lo[2])), int(math.floor(hi[2])) + 1):
                        grid5.setdefault((gx, gy, gz), []).append(ti)
        inside5 = lambda q: any(in_tet(q, *tets5[ti]) for ti in grid5.get(tuple(int(math.floor(v)) for v in q), []))
        all5 = sorted({n for e in ref["so104"] if all(inside5(dn[m]) for m in uniq(de[e][1])) for n in uniq(de[e][1])})
        sh4 = sorted(e for e, (p_, ns, sh) in de.items() if p_ == 4 and sh)[0]
        nsets = {205: bottom6, 207: edge6, 208: lone, 209: all5}
        cards = []
        for sid, ns in nsets.items():
            cards += ["*SET_NODE_LIST", i10(sid)] + ["".join(i10(v) for v in ns[k:k + 8]) for k in range(0, len(ns), 8)]
        cards += ["*CONSTRAINED_NODAL_RIGID_BODY", i10(0) + i10(0) + i10(205) + i10(bottom6[3]), i10(0) + i10(0) + i10(205) + i10(-bottom6[5])]
        cards += ["*CONTACT_NODES_TO_SURFACE", i10(207) + i10(1) + i10(4) + i10(3), "", ""]
        cards += ["*DATABASE_HISTORY_SOLID", i10(ref["so104"][0]), "*DATABASE_HISTORY_SHELL", i10(sh4)]
        d = stage("k2_nodeset")
        append_cards(d, add + cards)
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nrebind: geometric\n")
        rep = load_rep(d)
        on, oe, ob, oraw = read_k(os.path.join(d, "out.k"))
        check("H-1 절점 세트 넷 · CNRB · 절점 세트 접촉 · 이력 요소 — geometric rc 0", rc == 0, (rep["problems"], out[-300:]))

        shift_n = rep["shift"]["node"] if rep["shift"] else 0
        shift_e = rep["shift"]["elem"] if rep["shift"] else 0
        for sid, pid, label in ((205, 6, "겉면 면"), (207, 6, "모서리"), (208, 6, "외딴 멤버"), (209, 5, "부피 · 아래 절반 사면체")):
            kw, rows = set_block(ob, "*SET_NODE", sid)
            got = {v for r in rows for v in ints(r)}
            want = node_oracle(pid, nsets[sid], shift_n)
            check("H-2 절점 세트 %d(%s · PID %d) — 멤버가 신탁과 같다(%d → %d)" % (sid, label, pid, len(nsets[sid]), len(want)),
                  got == want and len(want) > 0, (len(got), len(want), sorted(got ^ want)[:6]))
        got209 = {v for r in set_block(ob, "*SET_NODE", 209)[1] for v in ints(r)}
        check("H-3 부피 덮개 — 새 멤버는 모두 새 조각의 절점이다(옛 번호 없음)", len(got209) > 0 and got209 <= {n + shift_n for n in fn5},
              (len(nsets[209]), len(got209)))
        cn = [l for l in oraw if l.startswith(i10(0) + i10(0) + i10(205))]
        check("H-4 CNRB 의 PNODE 는 가장 가까운 새 절점 · NSID 205 는 그대로", cn and int(cn[0][30:40]) == nearest(6, dn[bottom6[3]])[0], cn)
        check("H-4 음수로 적은 PNODE 도 옮기고 부호를 지킨다", len(cn) == 2 and int(cn[1][30:40]) == -nearest(6, dn[bottom6[5]])[0], cn)
        # 이력 요소 — 옛 요소 중심이 든(같은 족) 새 요소 하나
        def hist_oracle(pid, eid, shell):
            fn, fe = fr[pid]
            c = centroid([dn[n] for n in uniq(de[eid][1][:4] if shell else de[eid][1])])
            best = None
            for e2, (p_, ns, sh) in sorted(fe.items()):
                if sh != shell: continue
                d = pt_poly(c, [fn[n] for n in uniq(ns[:4])]) if shell else pt_tet(c, [fn[n] for n in uniq(ns)])
                if best is None or d < best[0] - 1e-15: best = (d, e2)
            return best[1] + shift_e, best[0]
        hs = [ints([l for l in data if l.strip()][0])[0] for kw, st, data in ob if kw == "*DATABASE_HISTORY_SOLID"]
        hh = [ints([l for l in data if l.strip()][0])[0] for kw, st, data in ob if kw == "*DATABASE_HISTORY_SHELL"]
        ws, wh = hist_oracle(5, ref["so104"][0], False), hist_oracle(4, sh4, True)
        check("H-5 이력 솔리드 · 셸 — 옛 요소 중심이 든 같은 족 새 요소 하나(%d · %d)" % (ws[0], wh[0]),
              hs == [ws[0]] and hh == [wh[0]] and ws[1] <= max(0.05, 0.1 * p50s[5]), (hs, ws, hh, wh))
        e = {(x["kind"], x["pid"]): x for x in rep["rebind"]}
        check("H-6 보고 kind — node_set · element", ("node_set", 6) in e and ("node_set", 5) in e and ("element", 5) in e and ("element", 4) in e, sorted(e))
        # 보고 — 절점 세트의 외딴 멤버 거리는 따로(검토 Q8 · D14 — max_mm 은 덮개 거리라 tol_mm 안 · isolated_tol_mm 은 새 변 p50)
        byid = {x["id"]: x for x in rep["rebind"] if x["kind"] == "node_set"}
        e208, e205 = byid.get(208, {}), byid.get(205, {})
        check("H-13 보고 — 외딴 멤버 세트 208 은 isolated_max_mm(0 < d ≤ isolated_tol_mm = p50) · 덮개 세트 205 는 null · 둘 다 max_mm ≤ tol_mm",
              e208.get("isolated_max_mm") is not None and 0 < e208["isolated_max_mm"] <= e208["isolated_tol_mm"] and
              abs(e208["isolated_tol_mm"] - p50s[6]) < 1e-9 and e208["max_mm"] <= e208["tol_mm"] and
              e205.get("isolated_max_mm", 0) is None and e205.get("max_mm", 1) <= e205.get("tol_mm", 0), (e208, e205))
        d = stage("k2_farnodes")
        far_ns = sorted({n for e in moved for n in uniq(de[e][1][:4])})
        append_cards(d, add + ["*SET_NODE_LIST", i10(210)] + ["".join(i10(v) for v in far_ns[k:k + 8]) for k in range(0, len(far_ns), 8)])
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nrebind: geometric\n")
        rep = load_rep(d)
        check("H-8 형상이 바뀐 자리의 PID 4 셸 절점 세트 — 그 세트만 rebind_far(PID 4)", rc == 1 and
              [(p_["kind"], p_["pid"]) for p_ in rep["problems"]] == [("rebind_far", 4)] and any(x["kind"] == "node_set" and x["refused"] for x in rep["rebind"]),
              rep["problems"])
        # 옛 자리가 새 조각 밖인 절점 세트 — PID 5 절점 전부(형상이 안으로 줄어든 자리의 부피 멤버) · 겉면이 밖으로 자란 자리의 겉면 면 하나(새 부피 안이지만
        # 새 겉면에서 tolF 밖 — 겉면 자리 멤버는 새 겉면에서 잰다)
        all5n = sorted({n for _e, (p_, ns, sh) in de.items() if p_ == 5 and not sh for n in ns})
        tol5 = max(0.05, 0.1 * p50s[5])
        bf5 = [[fn5[n] for n in f] for f in boundary_faces(fn5, fe5)]
        cnt5 = {}
        for _e, (p_, ns, sh) in de.items():
            if p_ != 5 or sh: continue
            u = uniq(ns)
            for f in TETF:
                q = tuple(u[i] for i in f)
                cnt5.setdefault(tuple(sorted(q)), []).append(q)
        grown = next(v[0] for k, v in sorted(cnt5.items()) if len(v) == 1 and
                     all(inside5(dn[n]) and min(pt_poly(dn[n], b) for b in bf5) > tol5 for n in v[0]))
        good = next(v[0] for k, v in sorted(cnt5.items()) if len(v) == 1 and not set(v[0]) & set(grown) and
                    all(min(pt_poly(dn[n], b) for b in bf5) <= 1e-9 for n in v[0]))   # 그대로인 겉면 면 — 새 멤버가 생기게
        for sid, ns, label in ((211, all5n, "PID 5 절점 전부 — 안으로 줄어든 자리"), (212, sorted(set(grown) | set(good)), "밖으로 자란 겉면 면 + 그대로인 면")):
            d = stage("k2_far%d" % sid)
            append_cards(d, add + ["*SET_NODE_LIST", i10(sid)] + ["".join(i10(v) for v in ns[k:k + 8]) for k in range(0, len(ns), 8)])
            rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nrebind: geometric\n")
            rep = load_rep(d)
            check("H-9 절점 세트 %d(%s) — 그 세트만 rebind_far(PID 5 · 옛 멤버 자리가 허용 거리 밖)" % (sid, label), rc == 1 and
                  [(p_["kind"], p_["pid"]) for p_ in rep["problems"]] == [("rebind_far", 5)] and "허용 거리" in rep["problems"][0]["detail"], rep["problems"])
        # 옛 요소가 Vol_I 표준 꼴 쐐기(N1 N2 N3 N4 N5 N5 N6 N6)여도 덮개가 선다(검토 D1 · D2 — 예전엔 꼴을 몰라 모든 멤버가 외딴 멤버로 떨어졌다).
        #   PID 6 의 육면체마다 같은 절점 · 같은 자리의 쐐기 둘 — 바닥 면 절점 세트의 새 멤버가 육면체 덱의 신탁과 같다
        def pid6_rewrite(d, conv):
            path = os.path.join(d, "deck.k")
            lines = open(path, encoding="utf-8").read().split("\n")
            out_, kw_ = [], ""
            for ln in lines:
                if ln.startswith("*"):
                    kw_ = ln.strip().upper()
                if kw_ == "*ELEMENT_SOLID" and ln[:8].strip().isdigit() and ln[8:16].strip() == "6" and de.get(int(ln[:8]), (0,))[0] == 6:
                    out_ += conv(int(ln[:8]), de[int(ln[:8])][1])
                    continue
                out_.append(ln)
            open(path, "w", encoding="utf-8").write("\n".join(out_))

        def two_wedges(e, h):
            res = []
            for k, (a, b, c, A, B, C) in enumerate(((h[0], h[1], h[2], h[4], h[5], h[6]), (h[0], h[2], h[3], h[4], h[6], h[7]))):
                n = [a, b, B, A, c, c, C, C]   # 끝 삼각 (N1 N2 N5) · (N4 N3 N6)
                ps = [dn[v] for v in n]
                if dot(sub(ps[1], ps[0]), cross(sub(ps[3], ps[0]), sub(ps[4], ps[0]))) < 0:
                    n = [b, a, A, B, c, c, C, C]
                res.append("%8d%8d" % (30001 + 2 * e + k, 6) + "".join("%8d" % v for v in n))
            return res

        spc301 = ["*SET_NODE_LIST", i10(301)] + ["".join(i10(v) for v in bottom6[k:k + 8]) for k in range(0, len(bottom6), 8)] + \
                 ["*BOUNDARY_SPC_SET", i10(301) + i10(0) + i10(1) + i10(1) + i10(1) + i10(0) + i10(0) + i10(0)]
        d = stage("k2_wedge6")
        pid6_rewrite(d, two_wedges)
        append_cards(d, spc301)
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nrebind: geometric\n")
        rep = load_rep(d)
        _on, _oe, obw, _orw = read_k(os.path.join(d, "out.k"))
        got = {v for r in set_block(obw, "*SET_NODE", 301)[1] for v in ints(r)}
        want = node_oracle(6, bottom6, shift_n)
        nsr = [x for x in rep["rebind"] if x["kind"] == "node_set"]
        check("H-11 옛 PID 6 이 표준 꼴 쐐기여도 바닥 면 세트가 육면체 신탁과 같다(%d → %d) · max_mm ≤ tol_mm" % (len(bottom6), len(want)),
              rc == 0 and (rep["shift"] or {}).get("node", 0) == shift_n and got == want and nsr and nsr[0]["max_mm"] <= nsr[0]["tol_mm"],
              (rc, rep["problems"], len(got), len(want), nsr))
        # 끝내 모르는 꼴(맞선 모서리가 아닌 두 모서리가 접힘)이 멤버를 덮으면 외딴 멤버로 떨어뜨리지 않고 rebind_unsupported(검토 D2)
        first_bottom = min(e for e, (p_, ns, sh) in de.items() if p_ == 6 and not sh and set(ns) & set(bottom6))

        def one_odd(e, h):
            if e != first_bottom:
                return ["%8d%8d" % (e, 6) + "".join("%8d" % v for v in h)]
            return ["%8d%8d" % (e, 6) + "".join("%8d" % v for v in (h[0], h[0], h[2], h[3], h[4], h[5], h[6], h[6]))]

        d = stage("k2_odd6")
        pid6_rewrite(d, one_odd)
        append_cards(d, spc301)
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nrebind: geometric\n")
        rep = load_rep(d)
        check("H-12 모르는 꼴의 옛 요소 %d 가 멤버를 덮으면 rebind_unsupported(PID 6) · 산출 없음" % first_bottom,
              rc == 1 and ("rebind_unsupported", 6) in [(p_["kind"], p_["pid"]) for p_ in rep["problems"]] and "꼴을 몰라" in out and
              not os.path.exists(os.path.join(d, "out.k")), (rep["problems"], out[-300:]))
        d = stage("k2_death")
        append_cards(d, add + ["*DEFINE_ELEMENT_DEATH_SOLID", i10(ref["so104"][0]) + "       1.0"])
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nrebind: geometric\n")
        rep = load_rep(d)
        check("H-7 요소 죽임은 초기 응력처럼 거절 — elem_ref(PID 5) 하나", rc == 1 and [(p_["kind"], p_["pid"]) for p_ in rep["problems"]] == [("elem_ref", 5)] and
              "초기 응력과 같다" in out, rep["problems"])

        # 다시 지은 요소의 초기 응력 · 지우는(delete) PID 의 절점 — geometric 에서도 거절(결정 2 · 이을 새 자리가 없다)
        e5 = ref["so104"][0]
        n7 = sorted({n for _e, (p_, ns, sh) in de.items() if p_ == 7 for n in ns})[0]
        d = stage("k2_stress")
        append_cards(d, add + ["*INITIAL_STRESS_SOLID", i10(e5) + i10(1) + i10(0) + i10(0),
                               "%10.3f%10.3f%10.3f%10.3f%10.3f%10.3f%10.3f" % (1, 2, 3, 0, 0, 0, 0),
                               "*BOUNDARY_SPC_NODE", i10(n7) + i10(0) + i10(1) + i10(1) + i10(1) + i10(0) + i10(0) + i10(0)])
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nrebind: geometric\n")
        rep = load_rep(d)
        kinds = sorted((p_["kind"], p_["pid"]) for p_ in rep["problems"])
        check("G-6 다시 지은 요소의 *INITIAL_STRESS_SOLID 는 elem_ref(PID 5) · 지우는 PID 7 절점의 SPC 는 node_ref(PID 7)",
              rc == 1 and kinds == [("elem_ref", 5), ("node_ref", 7)] and "geometric 에서도" in out, kinds)

        print("I 절점마다 값을 주는 줄 · 좌표계 절점(사용자 결정 12-19 검토 Q3 — 물음 1 a 와 한 규칙)")
        fn6, fe6 = fr[6]
        tol6 = max(0.05, 0.1 * p50s[6])
        tets6 = [[fn6[n] for n in uniq(ns)] for _e, (p_, ns, sh) in fe6.items()]
        grid6 = {}
        for ti, t in enumerate(tets6):
            lo = [min(p[k] for p in t) for k in range(3)]; hi = [max(p[k] for p in t) for k in range(3)]
            for gx in range(int(math.floor(lo[0])), int(math.floor(hi[0])) + 1):
                for gy in range(int(math.floor(lo[1])), int(math.floor(hi[1])) + 1):
                    for gz in range(int(math.floor(lo[2])), int(math.floor(hi[2])) + 1):
                        grid6.setdefault((gx, gy, gz), []).append(ti)

        def near6(q):
            c = [int(math.floor(v)) for v in q]
            cand = {ti for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 0, 1) for ti in grid6.get((c[0] + dx, c[1] + dy, c[2] + dz), [])}
            return any(pt_tet(q, tets6[ti]) <= tol6 for ti in cand)
        # 초기 속도 — 새 조각 안에 다 드는 옛 PID 6 육면체의 절점마다 값이 다른 줄(VZ = −1000 − 옛 절점 번호) → 덮개가 고른 새 절점마다 한 줄 ·
        #   값은 가장 가까운 옛 절점의 줄(형상이 바뀐 자리의 옛 절점은 빼야 이어진다 — 넣으면 rebind_far 가 맞다)
        old6 = sorted({n for _e, (p_, ns, sh) in de.items() if p_ == 6 and not sh and all(near6(dn[m]) for m in ns) for n in ns})
        d = stage("q3_iv")
        append_cards(d, ["*INITIAL_VELOCITY_NODE"] + [i10(n) + "%10.1f%10.1f%10.1f" % (0.0, 0.0, -1000.0 - n) for n in old6])
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nrebind: geometric\n")
        rep = load_rep(d)
        sh_ = rep["shift"]["node"] if rep["shift"] else 0
        _on, _oe, obq, _orq = read_k(os.path.join(d, "out.k"))
        rows = [l for kw, st, data in obq if kw == "*INITIAL_VELOCITY_NODE" for l in data if l.strip()]
        got = {int(l[:10]): float(l[30:40]) for l in rows}
        want = {}
        for n in node_oracle(6, old6, sh_):
            o = min(old6, key=lambda m: (math.dist(dn[m], fn6[n - sh_]), m))
            want[n] = -1000.0 - o
        check("I-1 초기 속도 줄 %d → 덮개가 고른 새 절점 %d 에 한 줄씩 · VZ 는 가장 가까운 옛 절점 줄의 값" % (len(old6), len(want)),
              rc == 0 and len(old6) > 50 and len(rows) == len(want) and got == want,
              (rc, rep["problems"], len(rows), len(want), sorted(set(got.items()) ^ set(want.items()))[:4]))
        # SPC — 바닥 면 절점마다 한 줄 → 절점 세트로 막은 것과 같은 새 절점(면이 풀리지 않는다 · 검토 D7)
        for kw_, tag in (("*BOUNDARY_SPC_NODE", "SPC"), ("*BOUNDARY_PRESCRIBED_MOTION_NODE", "규정 운동")):
            d = stage("q3_" + tag)
            body = [i10(n) + i10(0) + i10(1) + i10(1) + i10(1) + i10(0) + i10(0) + i10(0) for n in bottom6] if tag == "SPC" else \
                   [i10(n) + i10(3) + i10(2) + i10(1) + "%10.1f" % 1.0 for n in bottom6]
            append_cards(d, [kw_] + body)
            rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nrebind: geometric\n")
            rep = load_rep(d)
            _on, _oe, obq, _orq = read_k(os.path.join(d, "out.k"))
            nid = sorted(ints(l[:10])[0] for kw, st, data in obq if kw == kw_ for l in data if l.strip())
            want = node_oracle(6, bottom6, rep["shift"]["node"] if rep["shift"] else 0)
            check("I-2 %s 줄 %d(바닥 면) → 절점 세트 덮개와 같은 새 절점 %d · rc 0" % (tag, len(bottom6), len(want)),
                  rc == 0 and nid == sorted(want), (rc, rep["problems"], len(nid), len(want)))
        # 규정 운동의 Card 3(|DOF| 9 ~ 11 · VAD 4)이 따르는 블록 — 줄 하나가 항목 하나가 아니다
        d = stage("q3_card3")
        append_cards(d, ["*BOUNDARY_PRESCRIBED_MOTION_NODE", i10(bottom6[0]) + i10(3) + i10(2) + i10(1) + "%10.1f" % 1.0,
                         i10(bottom6[1]) + i10(9) + i10(2) + i10(1) + "%10.1f" % 1.0, "%10.1f%10.1f%10d%10d%10d" % (0.0, 0.0, 0, 0, 0)])
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nrebind: geometric\n")
        rep = load_rep(d)
        check("I-3 Card 3 이 따르는 규정 운동 블록은 그대로 거절(rc 1 · 산출 없음)", rc == 1 and not os.path.exists(os.path.join(d, "out.k")),
              (rep["problems"], out[-200:]))
        # 좌표계 절점 — 세 절점이 한 틀 · geometric 에서도 rebind_unsupported(검토 Q3 · D4)
        d = stage("q3_coord")
        append_cards(d, ["*DEFINE_COORDINATE_NODES", i10(77) + i10(bottom6[0]) + i10(bottom6[1]) + i10(bottom6[2])])
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nrebind: geometric\n")
        rep = load_rep(d)
        check("I-4 *DEFINE_COORDINATE_NODES(PID 6 절점) — rebind_unsupported(PID 6) · 산출 없음",
              rc == 1 and [(p_["kind"], p_["pid"]) for p_ in rep["problems"]] == [("rebind_unsupported", 6)] and "좌표계" in out and
              not os.path.exists(os.path.join(d, "out.k")), (rep["problems"], out[-200:]))

        print("J 세트 방언(사용자 결정 12-19 검토 Q4) · 시험 구멍(검토 2 절 — M2 · M3 · M6)")
        face6 = sorted(bottom6, key=lambda n: (dn[n][0], dn[n][1], n))
        half = len(face6) // 2

        def nblk(kw_, sid, ns):
            return [kw_, i10(sid)] + ["".join(i10(v) for v in ns[k:k + 8]) for k in range(0, len(ns), 8)]

        def set_union(blocks_, sid):   # 산출에서 그 SID 의 *SET_NODE 블록 전부의 멤버(_COLLECT 는 합친다)
            got_, nblocks = set(), 0
            for kw_, st, data in blocks_:
                rows_ = [l for l in data if l.strip()]
                if kw_.startswith("*SET_NODE") and rows_ and rows_[0][:10].strip() == str(sid):
                    nblocks += 1
                    got_ |= {v for r in rows_[1:] for v in ints(r)}
            return got_, nblocks

        spc_set = lambda sid: ["*BOUNDARY_SPC_SET", i10(sid) + i10(0) + i10(1) + i10(1) + i10(1) + i10(0) + i10(0) + i10(0)]
        for tag, parts_ in (("halves", (face6[:half], face6[half:])), ("alternate", (face6[0::2], face6[1::2]))):
            d = stage("j_collect_" + tag)
            append_cards(d, nblk("*SET_NODE_LIST_COLLECT", 301, parts_[0]) + nblk("*SET_NODE_LIST_COLLECT", 301, parts_[1]) + spc_set(301))
            rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nrebind: geometric\n")
            rep = load_rep(d)
            _on, _oe, obj, _orj = read_k(os.path.join(d, "out.k"))
            got, nb = set_union(obj, 301)
            want = node_oracle(6, bottom6, rep["shift"]["node"] if rep["shift"] else 0)
            check("J-1%s _COLLECT 두 블록(%s)으로 나눈 바닥 면 세트 — 합친 멤버로 덮어 한 블록과 같다(%d) · 블록 둘 그대로" % (tag, tag, len(want)),
                  rc == 0 and got == want and nb == 2, (rc, rep["problems"], len(got), len(want), nb))
        d = stage("j_add")
        append_cards(d, nblk("*SET_NODE_LIST", 311, face6[:half]) + nblk("*SET_NODE_LIST", 312, face6[half:]) +
                     ["*SET_NODE_ADD", i10(303), i10(311) + i10(312)] + spc_set(303))
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nrebind: geometric\n")
        rep = load_rep(d)
        check("J-2 _ADD 절점 세트 — geometric 에서도 rebind_unsupported(PID 6) · 산출 없음",
              rc == 1 and ("rebind_unsupported", 6) in [(p_["kind"], p_["pid"]) for p_ in rep["problems"]] and "_ADD 절점 세트" in out and
              not os.path.exists(os.path.join(d, "out.k")), (rep["problems"], out[-200:]))
        # 방언 세트(_GENERATE · _INTERSECT)가 바꿔 넣는 PID 의 절점을 담으면 geometric 에서도 set_member(검토 M2 — 정본이 그 꼴을 읽지 않아 되읽기도 못 본다)
        n6s = sorted({n for _e, (p_, ns, sh) in de.items() if p_ == 6 for n in ns})
        for tag, cards_ in (("generate", ["*SET_NODE_GENERATE", i10(401), i10(n6s[0]) + i10(n6s[3])] + spc_set(401)),
                            ("intersect", nblk("*SET_NODE_LIST", 411, face6) + nblk("*SET_NODE_LIST", 412, face6[:half]) +
                             ["*SET_NODE_INTERSECT", i10(402), i10(411) + i10(412)] + spc_set(402))):
            d = stage("j_dialect_" + tag)
            append_cards(d, cards_)
            rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nrebind: geometric\n")
            rep = load_rep(d)
            check("J-3%s _%s 절점 세트 — geometric 에서도 set_member(PID 6) · 산출 없음" % (tag, tag.upper()),
                  rc == 1 and ("set_member", 6) in [(p_["kind"], p_["pid"]) for p_ in rep["problems"]] and not os.path.exists(os.path.join(d, "out.k")),
                  rep["problems"])
        # 접촉 면이 방언 세트를 쓰면 접촉 쪽도 거절을 말한다(검토 M6 — 세트 쪽 set_member 와 함께)
        d = stage("j_contact_generate")
        append_cards(d, ["*SET_NODE_GENERATE", i10(401), i10(n6s[0]) + i10(n6s[3]),
                         "*CONTACT_NODES_TO_SURFACE", i10(401) + i10(1) + i10(4) + i10(3), "", ""])
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nrebind: geometric\n")
        rep = load_rep(d)
        kinds_ = {(p_["kind"], p_["pid"]) for p_ in rep["problems"]}
        check("J-4 접촉 STYP 4 가 _GENERATE 절점 세트 — contact_side · set_member(PID 6) 둘 다", rc == 1 and ("contact_side", 6) in kinds_ and ("set_member", 6) in kinds_,
              rep["problems"])
        # 외딴 멤버의 거리 상한(검토 M3) — 형상이 바뀐 자리의 PID 4 절점 하나로 된 세트는 가장 가까운 새 절점이 p50 밖이라 rebind_far
        d = stage("j_lone_far")
        append_cards(d, ["*SET_NODE_LIST", i10(421), i10(far)] + spc_set(421))
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nrebind: geometric\n")
        rep = load_rep(d)
        check("J-5 외딴 멤버 하나(%.3f mm > p50 %.3f)의 절점 세트 — rebind_far(PID 4) · refused 에 그 절점" % (far_d, p50s[4]),
              rc == 1 and [(p_["kind"], p_["pid"]) for p_ in rep["problems"]] == [("rebind_far", 4)] and
              any(x["kind"] == "node_set" and x["refused"] == [far] for x in rep["rebind"]), (rep["problems"], rep["rebind"]))

        # 인클루드 안의 카드(검토 2 절 — 시험이 없던 꼴) — 판 2 인클루드 덱에서 인클루드 안 SPC 는 geometric 에서도 rebind_unsupported · 주 덱 SPC 는 잇는다
        sys.path.insert(0, HERE)
        import test_apply_carryover_plan_v2 as V2
        V2.TMP = TMP
        for tag in ("inc", "main"):
            d = V2.stage("k_include_" + tag)
            spc_ = ["*BOUNDARY_SPC_NODE", i10(n6s[0]) + i10(0) + i10(1) + i10(1) + i10(1)]
            path = os.path.join(d, "deck.k")
            lines = open(path, encoding="utf-8").read().split("\n")
            end = max(i for i, l in enumerate(lines) if l.strip().upper().startswith("*END"))
            with open(os.path.join(d, "inc.k"), "w", encoding="utf-8") as f:
                f.write("\n".join(["*KEYWORD"] + (spc_ if tag == "inc" else ["$ empty"]) + ["*END"]) + "\n")
            lines[end:end] = (["*INCLUDE", "inc.k"] if tag == "inc" else spc_ + ["*INCLUDE", "inc.k"])
            open(path, "w", encoding="utf-8").write("\n".join(lines))
            V2.to_v2(d, include_files=["inc.k"])
            rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nrebind: geometric\n")
            rep = load_rep(d)
            if tag == "inc":
                check("K-1 판 2 인클루드 안의 SPC(PID 6 절점) — geometric 에서도 rebind_unsupported(PID 6) · 인클루드 파일은 쓰지 않는다",
                      rc == 1 and ("rebind_unsupported", 6) in [(p_["kind"], p_["pid"]) for p_ in rep["problems"]] and "인클루드 안" in out,
                      (rep["problems"], out[-200:]))
            else:
                ent = [x for x in rep["rebind"] if x["keyword"] == "*BOUNDARY_SPC_NODE"]
                check("K-2 같은 덱의 주 덱 SPC — rc 0 · rebind 줄의 file null(주 덱)", rc == 0 and ent and ent[0]["file"] is None and ent[0]["after"] >= 1,
                      (rep["problems"], ent))

        # 인클루드 안의 10 절점 사면체 차례(2026-12-22) — 옛 차례(N8 = 1-4 · N9 = 2-4 · N10 = 3-4)면 닫힘을 읽을 때 한 줄로 알린다(주 덱에는 없다 ·
        #   이 덱은 인클루드의 SECID 99 가 계획의 새 SECID 9 위라 사전 검사에서 rc 1 — 경고만 본다)
        for tag, order in (("old", (0, 1, 2, 3, 4, 5, 6, 7, 8, 9)), ("manual", (0, 1, 2, 3, 4, 5, 6, 8, 9, 7))):
            d = V2.stage("k_tet10_" + tag)
            path = os.path.join(d, "deck.k")
            lines = open(path, encoding="utf-8").read().split("\n")
            end = max(i for i, l in enumerate(lines) if l.strip().upper().startswith("*END"))
            c_ = [(900.0, 0.0, 0.0), (901.0, 0.0, 0.0), (900.0, 1.0, 0.0), (900.0, 0.0, 1.0)]
            pts_ = c_ + [tuple((c_[p_][q] + c_[r_][q]) / 2 for q in range(3)) for p_, r_ in ((0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3))]
            with open(os.path.join(d, "inc.k"), "w", encoding="utf-8") as f:
                f.write("\n".join(["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (990001 + q, *pt) for q, pt in enumerate(pts_)] +
                                  ["*ELEMENT_SOLID", "%8d%8d" % (990101, 99), "".join("%8d" % (990001 + q) for q in order), "*PART", "T10#99", i10(99) + i10(99) + i10(5),
                                   "*SECTION_SOLID", i10(99) + i10(16), "*END"]) + "\n")
            lines[end:end] = ["*INCLUDE", "inc.k"]
            open(path, "w", encoding="utf-8").write("\n".join(lines))
            V2.to_v2(d, include_files=["inc.k"])
            rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\n")
            n_ = out.count("10 절점 사면체 1 개(첫 EID 990101)의 중간절점이 매뉴얼 차례")
            check("K-3 인클루드 안 10 절점 사면체 · %s — 경고 %s" % ("옛 차례" if tag == "old" else "매뉴얼 차례", "한 줄" if tag == "old" else "없음"),
                  "unplanned_parts" in out and n_ == (1 if tag == "old" else 0), (rc, n_, out[-400:]))

        print("D 설정 — 값 둘 밖 · 빈 값 · 수 아님 · refuse 와 rebind_tol")
        d = stage("yaml")
        for name, extra, frag_ in (("D-1 rebind: maybe", "rebind: maybe\n", "rebind 은 refuse"),
                                   ("D-2 shared_nodes: yes", "shared_nodes: yes\n", "shared_nodes 은 refuse"),
                                   ("D-3 rebind: (빈 값)", "rebind:\n", "rebind 은 refuse"),
                                   ("D-4 rebind_tol: -1", "rebind: geometric\nrebind_tol: -1\n", "0 보다 큰 배수"),
                                   ("D-5 rebind_tol: abc", "rebind: geometric\nrebind_tol: abc\n", "수로 읽지 못했다"),
                                   ("D-6 rebind_tol 만(refuse)", "rebind_tol: 0.5\n", "geometric 과 함께만"),
                                   ("D-7 모르는 키는 그대로 거절", "rebinds: geometric\n", "모르는 키")):
            rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\n" + extra)
            check(name + " → rc 1", rc == 1 and frag_ in out and not os.path.exists(os.path.join(d, "out.k")), out[-200:])
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nrebind: 'refuse'\nshared_nodes: \"refuse\"\n")
        check("D-8 따옴표 값 refuse 는 기본과 같다(rc 0)", rc == 0, out[-200:])

        print("E follow — 나눔 절점을 움직이는 쪽으로 · 이웃 관문")
        n3 = sorted({n for _e, (p, ns, sh) in de.items() if p == 3 for n in ns})
        s3 = max(n3, key=lambda n: (dn[n][0], -n))
        n2 = sorted({n for _e, (p, ns, sh) in de.items() if p == 2 for n in ns})
        n5 = sorted({n for _e, (p, ns, sh) in de.items() if p == 5 for n in ns})

        def follow_deck(name, shared, base_dx, pid, new_part):
            d = stage(name)
            path = os.path.join(d, "deck.k")
            lines = open(path, encoding="utf-8").read().split("\n")
            x = dn[shared]
            a = (x[0] + base_dx, x[1] - 1.0, x[2] - 1.0)
            b = (x[0] + base_dx, x[1] + 1.0, x[2] - 1.0)
            c = (x[0] + base_dx, x[1], x[2] + 1.0)
            v = dot(sub(a, x), cross(sub(b, x), sub(c, x)))
            order = [shared, 9001, 9002, 9003] if v > 0 else [shared, 9001, 9003, 9002]
            nl = ["%8d%16.9e%16.9e%16.9e" % (9001 + k, *pt) for k, pt in enumerate((a, b, c))]
            el = "%8d%8d" % (9001, pid) + "".join("%8d" % n for n in order + [order[3]] * 4)
            out = []
            for ln in lines:
                u = ln.strip().upper()
                if u.startswith("*SECTION_SOLID_TITLE") and new_part:
                    out += ["*PART", "NEIGHBOUR#9", "%10d%10d%10d" % (9, 5, 5)]
                    new_part = False
                out.append(ln)
                if u == "*NODE":
                    out += nl
                if u == "*ELEMENT_SOLID":
                    out.append(el)
            open(path, "w", encoding="utf-8").write("\n".join(out))
            reseal(d)
            return d

        d = follow_deck("f_pass", s3, 5.0, 9, True)
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\n")
        rep = load_rep(d)
        check("E-1 기본(refuse)은 shared_nodes(PID 3) · follow 길을 말한다", rc == 1 and ("shared_nodes", 3) in [(p["kind"], p["pid"]) for p in rep["problems"]] and
              "shared_nodes: follow" in out, out[-300:])
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nshared_nodes: follow\n")
        rep = load_rep(d)
        on, oe, _ob, _or = read_k(os.path.join(d, "out.k"))
        sh = rep["shared"]
        check("E-2 follow rc 0 · 나눔 절점 x + 2", rc == 0 and s3 in on and 9001 in on and abs(on[s3][0] - (dn[s3][0] + 2.0)) < 1e-6 and on[9001] == read_k(os.path.join(d, "deck.k"))[0][9001], out[-300:])
        check("E-3 보고 shared — PID 3 · 절점 1 · 이웃 1 · 몫 0.6(= 3/5)", len(sh) == 1 and sh[0]["pid"] == 3 and sh[0]["nodes"] == 1 and sh[0]["neighbours"] == 1 and
              sh[0]["inverted"] == 0 and abs(sh[0]["min_ratio"] - 0.6) < 1e-9 and sh[0]["with"] == ["PID 9"], sh)
        check("E-4 이웃 요소의 절점은 그대로(번호)", 9001 in oe and oe[9001][1][:4] == read_k(os.path.join(d, "deck.k"))[1][9001][1][:4], oe.get(9001))
        d = follow_deck("f_inv", s3, 1.0, 9, True)
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nshared_nodes: follow\n")
        rep = load_rep(d)
        check("E-5 이웃이 뒤집히면 quality_neighbour · rc 1 · 산출 없음",
              rc == 1 and ("quality_neighbour", 3) in [(p["kind"], p["pid"]) for p in rep["problems"]] and not os.path.exists(os.path.join(d, "out.k")) and
              bool(rep["shared"]) and rep["shared"][0]["inverted"] == 1, out[-300:])
        # 문턱(사용자 결정 12-19 물음 2) — 꼭짓점이 밑면 쪽으로 2 옮겨져 모서리 몫이 (dx − 2) ÷ dx · 0.2 아래면 거절 · 위면 통과
        d = follow_deck("f_low", s3, 2.4, 9, True)
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nshared_nodes: follow\n")
        rep = load_rep(d)
        check("E-9 이웃 몫 0.1667(< 0.2) — quality_neighbour · 뒤집힘 0 · min_ratio 를 싣는다",
              rc == 1 and ("quality_neighbour", 3) in [(p_["kind"], p_["pid"]) for p_ in rep["problems"]] and rep["shared"] and
              rep["shared"][0]["inverted"] == 0 and abs(rep["shared"][0]["min_ratio"] - 0.4 / 2.4) < 1e-9, (rep["problems"], rep["shared"]))
        d = follow_deck("f_ok", s3, 2.6, 9, True)
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nshared_nodes: follow\n")
        rep = load_rep(d)
        check("E-10 이웃 몫 0.2308(≥ 0.2) — 통과(rc 0)", rc == 0 and rep["shared"] and abs(rep["shared"][0]["min_ratio"] - 0.6 / 2.6) < 1e-9, (out[-200:], rep["shared"]))
        d = follow_deck("f_conflict", n2[0], 5.0, 3, False)
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nshared_nodes: follow\n")
        rep = load_rep(d)
        check("E-6 두 줄(transform 3 · morph 2)이 한 절점을 다르게 옮기면 follow_conflict", rc == 1 and "follow_conflict" in [p["kind"] for p in rep["problems"]], out[-300:])
        d = follow_deck("f_remesh", n5[0], 5.0, 9, True)
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nshared_nodes: follow\n")
        rep = load_rep(d)
        check("E-7 remesh 줄은 follow 여도 shared_nodes(PID 5)", rc == 1 and ("shared_nodes", 5) in [(p["kind"], p["pid"]) for p in rep["problems"]] and
              "follow 도 remesh" in out, out[-300:])
        d = follow_deck("f_morph", n2[0], 5.0, 9, True)
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nshared_nodes: follow\n")
        rep = load_rep(d)
        check("E-8 morph 줄의 나눔도 follow 로 옮긴다(rc 0 · 이웃 1)", rc == 0 and rep["shared"] and rep["shared"][0]["pid"] == 2 and rep["shared"][0]["neighbours"] == 1, out[-300:])

        # 잡음 모서리(사용자 결정 12-19 — 앞 부피가 그 요소의 가장 큰 |앞 모서리 부피| 의 1e-9 배 안이면 몫 셈에서 건넌다). 이웃이 움직이는 PID 3 과
        #   절점을 모두 나누면 이웃은 평행 이동만 한다 — 몫은 1 이어야 한다(옛 셈은 잡음 모서리의 부호로 뒤집힘 · 0.2 아래라 했다)
        def noise_deck(name, dvec, extra_nodes, solid3, solid9, shell10):
            d = stage(name)
            path = os.path.join(d, "deck.k")
            lines = open(path, encoding="utf-8").read().split("\n")
            out, part = [], True
            for ln in lines:
                u = ln.strip().upper()
                if u.startswith("*SECTION_SOLID_TITLE") and part:
                    out += ["*PART", "NEIGHBOUR#9", "%10d%10d%10d" % (9, 5, 5), "*PART", "SKIN#10", "%10d%10d%10d" % (10, 4, 4)]
                    part = False
                out.append(ln)
                if u == "*NODE":
                    out += extra_nodes
                if u == "*ELEMENT_SOLID":
                    out += solid3 + solid9
                if u == "*ELEMENT_SHELL":
                    out += shell10
            open(path, "w", encoding="utf-8").write("\n".join(out))
            plan = json.load(open(os.path.join(d, "plan.json"), encoding="utf-8"))
            row = [r for r in plan["parts"] if r["pid"] == 3][0]
            row["transform"] = [1.0, 0.0, 0.0, dvec[0], 0.0, 1.0, 0.0, dvec[1], 0.0, 0.0, 1.0, dvec[2], 0.0, 0.0, 0.0, 1.0]
            row["translation"] = list(dvec)
            json.dump(plan, open(os.path.join(d, "plan.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            reseal(d)
            return d

        HEXC = [(0, 1, 3, 4), (1, 2, 0, 5), (2, 3, 1, 6), (3, 0, 2, 7), (4, 7, 5, 0), (5, 4, 6, 1), (6, 5, 7, 2), (7, 6, 4, 3)]

        def corner_vols(ps):
            return [dot(sub(ps[b], ps[a]), cross(sub(ps[c], ps[a]), sub(ps[e], ps[a]))) for a, b, c, e in HEXC]

        fn_, fe_, _fb, _fr = read_k(os.path.join(REPO, "tests", "fillet", "fillet_result.k"))
        fraw = {int(l[:8]): l[8:56] for l in _fr if l[:8].strip().isdigit() and len(l) >= 56 and "." in l[8:56]}
        f_nodes, f3, f9, nid = [], [], [], 9101
        for k, eid in enumerate((202, 220, 231)):
            ids = []
            for n in fe_[eid][1]:
                f_nodes.append("%8d%s" % (nid, fraw[n]))
                ids.append(nid)
                nid += 1
            f3.append("%8d%8d" % (9101 + k, 3) + "".join("%8d" % i for i in ids))
            f9.append("%8d%8d" % (9111 + k, 9) + "".join("%8d" % i for i in ids))
        for tag, dvec in (("x", (0.1, 0.0, 0.0)), ("y", (0.0, 0.1, 0.0)), ("z", (0.0, 0.0, 0.1)), ("xyz", (0.1, 0.1, 0.1))):
            d = noise_deck("f_noise_" + tag, dvec, f_nodes, f3, f9, [])
            dn_, de_, _b, _r = read_k(os.path.join(d, "deck.k"))
            vols = [corner_vols([dn_[n] for n in de_[e][1]]) for e in (9111, 9112, 9113)]
            noisy = all(any(v != 0 and abs(v) <= 1e-9 * max(abs(x) for x in vs) for v in vs) for vs in vols)
            rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nshared_nodes: follow\n")
            rep = load_rep(d)
            on, _oe, _ob, _or = read_k(os.path.join(d, "out.k"))
            moved = all(n in on and max(abs(on[n][i] - (dn_[n][i] + dvec[i])) for i in range(3)) < 1e-6 for n in range(9101, 9125))
            sh = rep["shared"][0] if rep["shared"] else {}
            check("E-11%s 필렛 꼴 이웃(요소 202 · 220 · 231 — 잡음 모서리) %s 0.1 평행 이동 — 몫 1 · 뒤집힘 0 · rc 0" % (tag, tag),
                  noisy and rc == 0 and moved and sh.get("neighbours") == 3 and sh.get("inverted") == 0 and sh.get("unchecked") == 0 and
                  sh.get("min_ratio") is not None and abs(sh["min_ratio"] - 1.0) < 1e-6, (noisy, moved, rep["problems"], rep["shared"]))
        # 셸 — 꼭짓점 하나의 두 이웃 변이 한 줄(십진으로 정확한 가운데 점)인 사각 셸 이웃(PID 10) · 넷 다 PID 3 사면체 둘과 나눈다 — 그 꼭짓점만 잡음이라
        #   건너고 나머지 셋으로 잰다(검토 Q2 — 셸 몫은 꼭짓점마다 외적 · 평행 이동은 몫 1)
        sp = [(1.047732982, 0.143198950, 3.952267016), (1.523866491, 0.291269389, 4.256463594), (2.0, 0.439339828, 4.560660172),
              (1.155876399, 0.467629198, 4.532370802), (1.5, 0.3, 3.0), (1.6, 0.5, 3.1)]

        def tet8(a, b, c, e):
            v = dot(sub(sp[b], sp[a]), cross(sub(sp[c], sp[a]), sub(sp[e], sp[a])))
            o = [a, b, c, e] if v > 0 else [a, c, b, e]
            return "".join("%8d" % (9201 + i) for i in o + [o[3]] * 4)

        s_nodes = ["%8d%16.9f%16.9f%16.9f" % (9201 + i, *pt) for i, pt in enumerate(sp)]
        st3 = ["%8d%8d" % (9201, 3) + tet8(0, 1, 3, 4), "%8d%8d" % (9202, 3) + tet8(1, 2, 3, 5)]
        s10 = ["%8d%8d%8d%8d%8d%8d" % (9211, 10, 9201, 9202, 9203, 9204)]
        for tag, dvec in (("x", (0.1, 0.0, 0.0)), ("z", (0.0, 0.0, 0.1)), ("xyz", (0.1, 0.1, 0.1))):
            d = noise_deck("s_noise_" + tag, dvec, s_nodes, st3, [], s10)
            dn_, _de, _b, _r = read_k(os.path.join(d, "deck.k"))
            q = [dn_[9201 + i] for i in range(4)]
            nb = cross(sub(q[1], q[0]), sub(q[2], q[0]))
            big = max(math.sqrt(dot(c_, c_)) for c_ in (cross(sub(q[(k + 1) % 4], q[k]), sub(q[(k + 3) % 4], q[k])) for k in range(4)))
            noisy = math.sqrt(dot(nb, nb)) <= 1e-9 * big
            rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nshared_nodes: follow\n")
            rep = load_rep(d)
            sh = rep["shared"][0] if rep["shared"] else {}
            check("E-12%s 한 꼭짓점이 한 줄인 셸 이웃 %s 0.1 평행 이동 — 그 꼭짓점만 건너 몫 1 · rc 0" % (tag, tag),
                  noisy and rc == 0 and sh.get("neighbours") == 1 and sh.get("unchecked") == 0 and sh.get("inverted") == 0 and
                  sh.get("min_ratio") is not None and abs(sh["min_ratio"] - 1.0) < 1e-6, (noisy, rep["problems"], rep["shared"]))

        # 셈 밖 이웃은 거절(검토 Q1) · 쐐기 열두 꼴을 다 잰다(D1) · 셸 나비넥타이(Q2 · D3) — PID 3 은 +2 x(계획 그대로)
        x0, y0, z0 = dn[s3]

        def gate(name, nodes, solids, shells):
            d = noise_deck(name, (2.0, 0.0, 0.0), nodes, [], solids, shells)
            rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nshared_nodes: follow\n")
            rep = load_rep(d)
            return rc, rep, rep["shared"][0] if rep["shared"] else {}

        a_, b_, c_ = (x0, y0 - 1.0, z0), (x0 + 1.0, y0 - 1.0, z0), (x0 + 1.0, y0, z0)
        bn = ["%8d%16.9e%16.9e%16.9e" % (9301 + k, *pt) for k, pt in enumerate((a_, b_, c_))]
        for tag, conn in (("N4", (9301, 9302, 9303, s3)), ("N1", (s3, 9301, 9302, 9303))):
            rc, rep, sh = gate("bowtie_" + tag, bn, [], ["%8d%8d" % (9311, 10) + "".join("%8d" % n for n in conn)])
            check("E-13%s 사각 셸 이웃의 %s 를 면 안에서 +2 x — 나비넥타이(두 꼭짓점 뒤집힘) · quality_neighbour" % (tag, tag),
                  rc == 1 and ("quality_neighbour", 3) in [(p_["kind"], p_["pid"]) for p_ in rep["problems"]] and sh.get("inverted") == 1 and
                  sh.get("min_ratio") is not None and sh["min_ratio"] < 0, (rep["problems"], rep["shared"]))

        def wedge_nodes(hgt):   # 밑면(x0 + hgt) · 마루(x0 — 나눔 절점 s3 · 위 = −x) — 국소 (p · q · r) → (x0 + hgt − r, y0 − 0.5 + p, z0 − q)
            W_ = lambda p_, q_, r_: (x0 + hgt - r_, y0 - 0.5 + p_, z0 - q_)
            P_ = {1: W_(0, 0, 0), 2: W_(1, 0, 0), 3: W_(1, 1, 0), 4: W_(0, 1, 0), 6: W_(0.5, 1, hgt)}
            return ["%8d%16.9e%16.9e%16.9e" % (9400 + k, *P_[k]) for k in (1, 2, 3, 4, 6)]

        manual = "%8d%8d" % (9411, 9) + "".join("%8d" % n for n in (9401, 9402, 9403, 9404, s3, s3, 9406, 9406))   # Vol_I 표준 N1 N2 N3 N4 N5 N5 N6 N6
        normal = "%8d%8d" % (9411, 9) + "".join("%8d" % n for n in (9401, s3, 9402, 9402, 9404, 9406, 9403, 9403))  # 리더 정규 꼴(n3 = n4 · n7 = n8)
        for tag, el in (("manual", manual), ("normal", normal)):
            rc, rep, sh = gate("wedge_flip_" + tag, wedge_nodes(1.0), [el], [])
            check("E-14%s 쐐기 이웃(%s 꼴)의 마루가 +2 x 로 밑면을 뚫는다 — 뒤집힘 1 · quality_neighbour" % (tag, tag),
                  rc == 1 and ("quality_neighbour", 3) in [(p_["kind"], p_["pid"]) for p_ in rep["problems"]] and sh.get("inverted") == 1 and
                  sh.get("unchecked") == 0, (rep["problems"], rep["shared"]))
            rc, rep, sh = gate("wedge_ok_" + tag, wedge_nodes(5.0), [el], [])
            check("E-15%s 쐐기 이웃(%s 꼴) 높이 5 — 잰다(몫 0.6 = 3/5 · unchecked 0) · rc 0" % (tag, tag),
                  rc == 0 and sh.get("unchecked") == 0 and sh.get("min_ratio") is not None and abs(sh["min_ratio"] - 0.6) < 1e-6, (rep["problems"], rep["shared"]))
        # 끝내 모르는 꼴(고유 여섯이지만 맞선 모서리가 아닌 두 모서리가 접힘 — 리더도 PENTA6 로 모른다)은 셈 밖 → 거절
        odd = "%8d%8d" % (9411, 9) + "".join("%8d" % n for n in (9401, 9401, 9403, 9404, s3, 9402, 9406, 9406))
        rc, rep, sh = gate("odd_form", wedge_nodes(5.0), [odd], [])
        check("E-16 모르는 꼴의 이웃은 셈 밖 — unchecked 1 · quality_neighbour(셈 밖은 못 본 것이다)",
              rc == 1 and ("quality_neighbour", 3) in [(p_["kind"], p_["pid"]) for p_ in rep["problems"]] and sh.get("unchecked") == 1 and
              "잴 수 없는 것 1" in json.dumps(rep["problems"], ensure_ascii=False), (rep["problems"], rep["shared"]))

        # 격자 밖 이웃(검토 Q5 · D9) — 보 · 이산 · 안전띠는 두 끝 거리가 바뀌면 거절 · 질량은 따른다 · 두 끝이 함께 움직이면 통과
        def follow_more(name, nodes, shells, before_sec, plan_rows=()):
            d = stage(name)
            path = os.path.join(d, "deck.k")
            lines = open(path, encoding="utf-8").read().split("\n")
            out_, first = [], True
            for ln in lines:
                u = ln.strip().upper()
                if u.startswith("*SECTION_SOLID_TITLE") and first:
                    out_ += before_sec
                    first = False
                out_.append(ln)
                if u == "*NODE":
                    out_ += nodes
                if u == "*ELEMENT_SHELL":
                    out_ += shells
            open(path, "w", encoding="utf-8").write("\n".join(out_))
            plan = json.load(open(os.path.join(d, "plan.json"), encoding="utf-8"))
            for pid_, act in plan_rows:
                plan["parts"].append({"pid": pid_, "name": "NEIGHBOUR#%d" % pid_, "action": act, "why": "시험 — SF-RL6 중간 정책", "mapping": "one_to_one",
                                      "members": ["/x/NEIGHBOUR"]})
                plan["summary"]["actions"][act] = plan["summary"]["actions"].get(act, 0) + 1
            json.dump(plan, open(os.path.join(d, "plan.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            reseal(d)
            rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nshared_nodes: follow\n")
            return d, rc, out, load_rep(d)

        skin = ["%8d%16.9e%16.9e%16.9e" % (9501 + k, *pt) for k, pt in enumerate(((x0, y0, z0), (x0 + 1, y0, z0), (x0 + 1, y0 + 1, z0), (x0, y0 + 1, z0)))]
        skin_el = ["%8d%8d%8d%8d%8d%8d" % (9511, 10, 9501, 9502, 9503, 9504)]
        weld_parts = ["*PART", "SKIN#10", "%10d%10d%10d" % (10, 4, 4), "*PART", "WELD#11", "%10d%10d%10d" % (11, 11, 1),
                      "*SECTION_BEAM", "%10d%10d" % (11, 9), "%10.3f%10.3f" % (1.0, 1.0)]
        d, rc, out, rep = follow_more("follow_weld", skin, skin_el, weld_parts + ["*ELEMENT_BEAM", "%8d%8d%8d%8d" % (9521, 11, s3, 9501)])
        check("E-17 길이 0 점용접 보(PID 3 ↔ 멈춘 셸)가 2 mm 로 늘어난다 — quality_neighbour(PID 3) · 산출 없음",
              rc == 1 and ("quality_neighbour", 3) in [(p_["kind"], p_["pid"]) for p_ in rep["problems"]] and "두 끝 거리" in out and
              not os.path.exists(os.path.join(d, "out.k")), (rep["problems"], out[-200:]))
        other3 = min(n for n in n3 if n != s3)
        d, rc, out, rep = follow_more("follow_beam_both", [], [], ["*PART", "WELD#11", "%10d%10d%10d" % (11, 11, 1),
                                      "*SECTION_BEAM", "%10d%10d" % (11, 9), "%10.3f%10.3f" % (1.0, 1.0), "*ELEMENT_BEAM", "%8d%8d%8d%8d" % (9521, 11, s3, other3)])
        check("E-18 두 끝이 다 PID 3 절점인 보 — 함께 옮겨 길이 그대로 · rc 0", rc == 0, (rep["problems"], out[-200:]))
        d, rc, out, rep = follow_more("follow_mass", [], [], ["*ELEMENT_MASS", "%8d%8d%16.6e" % (9531, s3, 0.001)])
        check("E-19 질량 요소는 절점을 따른다 — rc 0", rc == 0, (rep["problems"], out[-200:]))
        # review · keep 이웃(검토 Q6 · D10) — review 줄 파트의 절점은 follow 도 옮기지 않는다 · keep 은 옮기되 parts[] 에 옮긴 수
        xs = dn[s3]
        a_, b_, c_ = (xs[0] + 5, xs[1] - 1, xs[2] - 1), (xs[0] + 5, xs[1] + 1, xs[2] - 1), (xs[0] + 5, xs[1], xs[2] + 1)
        vv = dot(sub(a_, xs), cross(sub(b_, xs), sub(c_, xs)))
        order = [s3, 9001, 9002, 9003] if vv > 0 else [s3, 9001, 9003, 9002]
        nb_nodes = ["%8d%16.9e%16.9e%16.9e" % (9001 + k, *pt) for k, pt in enumerate((a_, b_, c_))]
        for act in ("review", "keep"):
            d = stage("follow_" + act)
            path = os.path.join(d, "deck.k")
            lines = open(path, encoding="utf-8").read().split("\n")
            out_, first = [], True
            for ln in lines:
                u = ln.strip().upper()
                if u.startswith("*SECTION_SOLID_TITLE") and first:
                    out_ += ["*PART", "NEIGHBOUR#9", "%10d%10d%10d" % (9, 5, 5)]
                    first = False
                out_.append(ln)
                if u == "*NODE":
                    out_ += nb_nodes
                if u == "*ELEMENT_SOLID":
                    out_.append("%8d%8d" % (9001, 9) + "".join("%8d" % n for n in order + [order[3]] * 4))
            open(path, "w", encoding="utf-8").write("\n".join(out_))
            plan = json.load(open(os.path.join(d, "plan.json"), encoding="utf-8"))
            plan["parts"].append({"pid": 9, "name": "NEIGHBOUR#9", "action": act, "why": "시험 — SF-RL6 중간 정책", "mapping": "one_to_one", "members": ["/x/NEIGHBOUR"]})
            plan["summary"]["actions"][act] = plan["summary"]["actions"].get(act, 0) + 1
            json.dump(plan, open(os.path.join(d, "plan.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            reseal(d)
            rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nshared_nodes: follow\n")
            rep = load_rep(d)
            row9 = [r_ for r_ in rep.get("parts", []) if r_.get("pid") == 9]
            if act == "review":
                check("E-20 review 줄 파트(PID 9)와 나눈 절점 — follow 도 shared_nodes(PID 3) · 산출 없음",
                      rc == 1 and ("shared_nodes", 3) in [(p_["kind"], p_["pid"]) for p_ in rep["problems"]] and "review" in out and
                      not os.path.exists(os.path.join(d, "out.k")), (rep["problems"], out[-200:]))
            else:
                check("E-21 keep 줄 파트(PID 9)와 나눈 절점 — rc 0 · parts[] PID 9 에 옮긴 절점 1 · 최대 변위 2",
                      rc == 0 and row9 and row9[0].get("nodes_moved") == 1 and abs(row9[0].get("max_disp", 0) - 2.0) < 1e-9, (rep["problems"], row9))

        # 처음부터 납작한 이웃(사용자 결정 12-19 VA 물음 6) — 거절하지 않고 shared[].flat 에 센다 · 꼴 모름만 거절(E-16)
        def corner_max(ps):   # 육면체 모서리 부피의 가장 큰 절댓값 · 꼭짓점 사이 가장 긴 거리
            vs = corner_vols(ps)
            return max(abs(v) for v in vs), max(math.dist(a, b) for a in ps for b in ps)

        def flat_case(name, nodes, solids, shells):
            d = noise_deck(name, (2.0, 0.0, 0.0), nodes, [], solids, shells)
            dn_, _de, _b, _r = read_k(os.path.join(d, "deck.k"))
            rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nshared_nodes: follow\n")
            rep = load_rep(d)
            return dn_, rc, out, rep, rep["shared"][0] if rep["shared"] else {}

        # 처음부터 납작한 솔리드가 뒤에 크게 뒤집히면 거절(사용자 결정 12-20 RB-Q2 — 어느 뒤 모서리 부피가 음수이고 그 크기가 납작 잣대 L² × max(1e-9 L,
        #   1e-7 (|X|max + L)) 를 넘는다) — 같은 납작 요소를 두 차례(아랫면 먼저 · 윗면 먼저)로 적으면 s3 의 +2 x 가 한쪽은 열고 한쪽은 뚫는다
        def flat_tol(ps):
            L = max(math.dist(a, b) for a in ps for b in ps)
            X = max(abs(c) for q in ps for c in q)
            return L * L * max(1e-9 * L, 1e-7 * (X + L))

        def opens(dn_, order):   # s3 +2 x 뒤 모서리 부피가 납작 잣대 밖으로 음수인 것이 없나
            ps = [dn_[n] for n in order]
            after = [(q[0] + 2.0, q[1], q[2]) if n == s3 else q for n, q in zip(order, ps)]
            return min(corner_vols(after)) >= -flat_tol(ps)

        def flat_pair(tag, label, nodes, order, big_ok):
            got = []
            for k, o in enumerate((order, order[4:] + order[:4])):
                el = "%8d%8d" % (9611, 9) + "".join("%8d" % n for n in o)
                dn_, rc, out, rep, sh = flat_case("flat_%s_%d" % (tag, k), nodes, [el], [])
                big, L = corner_max([dn_[n] for n in o])
                got.append((opens(dn_, o), rc, rep, sh, big, L, dn_))
            op_ = [g for g in got if g[0]]
            iv = [g for g in got if not g[0]]
            check("%s-a %s — 윗 · 아랫면 차례 둘 가운데 s3 의 +2 x 가 여는 쪽은 처음부터 납작(rc 0 · flat 1 · 뒤집힘 0)" % (tag, label),
                  len(op_) == 1 and big_ok(op_[0][4], op_[0][5]) and op_[0][1] == 0 and op_[0][3].get("flat") == 1 and op_[0][3].get("inverted") == 0,
                  [(g[0], g[1], g[4], g[3]) for g in got])
            check("%s-b %s — 뚫는 쪽은 처음부터 납작한 요소의 큰 뒤집힘(RB-Q2) — quality_neighbour · 뒤집힘 1 · flat 0" % (tag, label),
                  len(iv) == 1 and iv[0][1] == 1 and ("quality_neighbour", 3) in [(p_["kind"], p_["pid"]) for p_ in iv[0][2]["problems"]] and
                  iv[0][3].get("inverted") == 1 and iv[0][3].get("flat") == 0, [(g[0], g[1], g[3]) for g in got])

        sq_pts = [(x0, y0 + 1.0, z0), (x0, y0 + 1.0, z0 + 1.0), (x0, y0, z0 + 1.0)]   # s3 와 한 평면(x = x0)의 정사각
        czm_nodes = ["%8d%16.9e%16.9e%16.9e" % (9601 + k, *pt) for k, pt in enumerate(sq_pts + [dn[s3]] + sq_pts)]
        flat_pair("E-22", "두께 0 육면체(CZM) 이웃", czm_nodes, [s3, 9601, 9602, 9603, 9604, 9605, 9606, 9607], lambda big, L: big == 0)
        # 기운 평면에 누운 납작 육면체(윗면 = 아랫면을 평면 안에서 민 것 — 부피는 반올림 잡음) — s3 의 +2 x 가 평면 안이면(평면이 x 축을 품는다) 처음부터
        #   납작(flat 1 · rc 0), 평면 밖이면 모서리마다 부호가 갈려 어느 차례로 적어도 뒤집힌다(RB-Q2 · 거절)
        def tilt_case(tag, u_, v_):
            P_ = lambda a, b: tuple(dn[s3][k] + a * u_[k] + b * v_[k] for k in range(3))
            pts = [P_(1, 0), P_(1, 1), P_(0, 1), P_(0.3, 0.4), P_(1.3, 0.4), P_(1.3, 1.4), P_(0.3, 1.4)]
            nodes = ["%8d%16.9e%16.9e%16.9e" % (9621 + k, *pt) for k, pt in enumerate(pts)]
            el = "%8d%8d" % (9631, 9) + "".join("%8d" % n for n in [s3] + list(range(9621, 9628)))
            dn_, rc, out, rep, sh = flat_case(tag, nodes, [el], [])
            big, L = corner_max([dn_[n] for n in [s3] + list(range(9621, 9628))])
            return rc, rep, sh, big, flat_tol([dn_[n] for n in [s3] + list(range(9621, 9628))])

        rc, rep, sh, big, tolf = tilt_case("flat_tilt_in", (1.0, 0.0, 0.0), (0.0, math.sin(0.6457718232379019), math.cos(0.6457718232379019)))
        check("E-23-a 기운 평면(x 축을 품음)에 누운 납작 육면체 — 반올림 잡음 %.1e ≤ 납작 잣대 %.1e · s3 의 +2 x 는 평면 안 → rc 0 · flat 1" % (big, tolf),
              0 < big <= tolf and rc == 0 and sh.get("flat") == 1 and sh.get("inverted") == 0, (big, tolf, rep["problems"], rep["shared"]))
        rc, rep, sh, big, tolf = tilt_case("flat_tilt_out", (1 / 3, 2 / 3, 2 / 3), (2 / 3, 1 / 3, -2 / 3))
        check("E-23-b 평면 밖으로 끌린 납작 육면체 — 처음부터 납작한 요소의 큰 뒤집힘(RB-Q2) · quality_neighbour · 뒤집힘 1",
              0 < big <= tolf and rc == 1 and ("quality_neighbour", 3) in [(p_["kind"], p_["pid"]) for p_ in rep["problems"]] and sh.get("inverted") == 1,
              (big, tolf, rep["problems"], rep["shared"]))
        col_pts = [tuple(dn[s3][k] + t_ * (0.3, 0.5, 0.7)[k] for k in range(3)) for t_ in (1.7, 3.4)]   # s3 와 한 줄(기운 방향 — 외적은 반올림 잡음)
        col_nodes = ["%8d%16.9e%16.9e%16.9e" % (9641 + k, *pt) for k, pt in enumerate(col_pts)]
        col = "%8d%8d%8d%8d%8d%8d" % (9651, 10, s3, 9641, 9642, 9642)
        dn_, rc, out, rep, sh = flat_case("flat_col", col_nodes, [], [col])
        q_ = [dn_[n] for n in (s3, 9641, 9642)]
        cr_ = cross(sub(q_[1], q_[0]), sub(q_[2], q_[0]))
        noise_ = math.sqrt(dot(cr_, cr_))
        check("E-24 세 점이 한 줄인 삼각 셸 이웃(외적은 반올림 잡음 %.1e ≤ 1e-9 L²) — 처음부터 납작 · rc 0 · flat 1" % noise_,
              0 < noise_ <= 1e-9 * math.dist(q_[0], q_[2]) ** 2 and rc == 0 and sh.get("flat") == 1 and sh.get("unchecked") == 0,
              (noise_, rep["problems"], rep["shared"]))
        # 강체 셸 몫 1(VA 검토 결정 Q-b) — PID 3 을 x 축 둘레로 60° · 120° 돌리면 PID 3 과 절점 넷을 다 나눈 사각 셸 이웃도 강체로 돈다 ·
        #   60° 는 법선이 같은 쪽이라 몫 1 · 120° 는 꼭짓점 셈(cos 120° = −0.5 — 뒤집힘 · 거절)
        rq = [(1.0, 1.0, 1.0), (3.0, 1.0, 1.0), (3.0, 3.0, 1.0), (1.0, 3.0, 1.0), (2.0, 2.0, -1.0)]
        rq_nodes = ["%8d%16.9e%16.9e%16.9e" % (9661 + k, *pt) for k, pt in enumerate(rq)]
        def tet_r(a, b, c, e):
            v = dot(sub(rq[b], rq[a]), cross(sub(rq[c], rq[a]), sub(rq[e], rq[a])))
            o = [a, b, c, e] if v > 0 else [a, c, b, e]
            return "".join("%8d" % (9661 + i) for i in o + [o[3]] * 4)
        rq3 = ["%8d%8d" % (9671, 3) + tet_r(0, 1, 2, 4), "%8d%8d" % (9672, 3) + tet_r(0, 2, 3, 4)]
        rq10 = ["%8d%8d%8d%8d%8d%8d" % (9681, 10, 9661, 9662, 9663, 9664)]
        for deg in (60, 120):
            d = noise_deck("rigid_%d" % deg, (0.0, 0.0, 0.0), rq_nodes, rq3, [], rq10)
            t_ = math.radians(deg)
            c_, s_ = round(math.cos(t_), 9), round(math.sin(t_), 9)
            plan = json.load(open(os.path.join(d, "plan.json"), encoding="utf-8"))
            row = [r_ for r_ in plan["parts"] if r_["pid"] == 3][0]
            row["transform"] = [1.0, 0.0, 0.0, 0.0, 0.0, c_, -s_, 0.0, 0.0, s_, c_, 0.0, 0.0, 0.0, 0.0, 1.0]
            row["translation"] = [0.0, 0.0, 0.0]
            row["rotation_deg"] = float(deg)
            json.dump(plan, open(os.path.join(d, "plan.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            reseal(d)
            rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nshared_nodes: follow\n")
            rep = load_rep(d)
            sh = next((x for x in rep["shared"] if "PID 10" in x["with"]), {})
            if deg == 60:
                check("E-25 강체로 60° 돈 셸 이웃 — 법선이 같은 쪽 · 몫 1 · rc 0", rc == 0 and sh.get("min_ratio") == 1, (rep["problems"], rep["shared"]))
            else:
                check("E-26 강체로 120° 돈 셸 이웃 — 법선이 뒤집혀 꼭짓점 셈(−0.5) · 뒤집힘 · quality_neighbour",
                      rc == 1 and ("quality_neighbour", 3) in [(p_["kind"], p_["pid"]) for p_ in rep["problems"]] and sh.get("inverted") == 1 and
                      sh.get("min_ratio") is not None and abs(sh["min_ratio"] + 0.5) < 1e-6, (rep["problems"], rep["shared"]))

        # 덱 반올림 잣대(사용자 결정 12-20 RB-Q1 · RB-2) — 덱 전체(조각 포함)를 원점에서 먼 자리로 옮겨도 판정이 같다. 16 칸 글(유효 숫자 열)의 반올림이
        #   1e-9 L³ · 1e-9 L 잣대를 넘던 것 — 이제 잣대는 L² × max(1e-9 L, 1e-7 (|X|max + L)) · 강체 거리 차 max(1e-9 L, 1e-7 (|X|max + L))
        def shifted_stage(name, off):
            d = stage(name)
            for f in ("deck.k", "fragment_4.k", "fragment_5.k", "fragment_6.k"):
                path = os.path.join(d, f)
                L_ = open(path, encoding="utf-8").read().split("\n")
                kw_ = None
                for i_, l in enumerate(L_):
                    if l.startswith("*"):
                        kw_ = l.strip().split()[0].upper()
                        continue
                    if kw_ == "*NODE" and l.strip() and not l.startswith("$"):
                        q = (float(l[8:24]) + off[0], float(l[24:40]) + off[1], float(l[40:56]) + off[2])
                        L_[i_] = "%8d%16.9e%16.9e%16.9e" % (int(l[:8]), *q) + l[56:]
                open(path, "w", encoding="utf-8").write("\n".join(L_))
            reseal(d, ("fragment_4.k", "fragment_5.k", "fragment_6.k"))
            return d

        def add_cards(d, nodes, solids, shells, parts_, plan_fn=None):
            path = os.path.join(d, "deck.k")
            L_ = open(path, encoding="utf-8").read().split("\n")
            out_, first = [], True
            for l in L_:
                u = l.strip().upper()
                if u.startswith("*SECTION_SOLID_TITLE") and first:
                    out_ += parts_
                    first = False
                out_.append(l)
                if u == "*NODE":
                    out_ += nodes
                if u == "*ELEMENT_SOLID":
                    out_ += solids
                if u == "*ELEMENT_SHELL":
                    out_ += shells
            open(path, "w", encoding="utf-8").write("\n".join(out_))
            if plan_fn:
                plan = json.load(open(os.path.join(d, "plan.json"), encoding="utf-8"))
                plan_fn([r_ for r_ in plan["parts"] if r_["pid"] == 3][0])
                json.dump(plan, open(os.path.join(d, "plan.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            reseal(d, ("fragment_4.k", "fragment_5.k", "fragment_6.k"))

        far_res = {}
        for off in (0.0, 300.0):
            for k_ in range(6):
                phi = 0.3 + 0.47 * k_
                d = shifted_stage("far_flat_%d_%d" % (off, k_), (off, off, off))
                dno, deo, _b, _r = read_k(os.path.join(d, "deck.k"))
                s3o = max(sorted({n for _e, (p_, ns, sh) in deo.items() if p_ == 3 for n in ns}), key=lambda n: (dno[n][0], -n))
                u_, v_ = (1.0, 0.0, 0.0), (0.0, math.cos(phi), math.sin(phi))   # x 축을 품은 평면 — s3 의 +2 x 는 평면 안
                P_ = lambda a, b: tuple(dno[s3o][q] + a * u_[q] + b * v_[q] for q in range(3))
                pts = [P_(1, 0), P_(1, 1), P_(0, 1), P_(0.3, 0.4), P_(1.3, 0.4), P_(1.3, 1.4), P_(0.3, 1.4)]
                add_cards(d, ["%8d%16.9e%16.9e%16.9e" % (9621 + q, *pt) for q, pt in enumerate(pts)],
                          ["%8d%8d" % (9631, 9) + "".join("%8d" % n for n in [s3o] + list(range(9621, 9628)))], [],
                          ["*PART", "NEIGHBOUR#9", "%10d%10d%10d" % (9, 5, 5)])
                rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nshared_nodes: follow\n")
                rep = load_rep(d)
                sh = next((x for x in rep["shared"] if "PID 9" in x["with"]), {})
                far_res[(off, k_)] = (rc, sh.get("flat"), sh.get("inverted"))
        check("E-27 자리 300 에 옮긴 덱 — 기운 평면의 납작 육면체 이웃 여섯 방향이 원점과 같이 처음부터 납작(rc 0 · flat 1)",
              all(far_res[(o, q)] == (0, 1, 0) for o in (0.0, 300.0) for q in range(6)), far_res)
        rq = [(1.0, 1.0, 1.0), (3.0, 1.0, 1.0), (3.0, 3.0, 1.0), (1.0, 3.0, 1.0), (2.0, 2.0, -1.0)]
        rig = {}
        for off in (300.0, 3000.0):
            for deg in (79, 85, 89):
                d = stage("far_rigid_%d_%d" % (off, deg))
                pts = [(x, y + off, z + off) for x, y, z in rq]

                def tet_o(a, b, c, e):
                    v = dot(sub(pts[b], pts[a]), cross(sub(pts[c], pts[a]), sub(pts[e], pts[a])))
                    o = [a, b, c, e] if v > 0 else [a, c, b, e]
                    return "".join("%8d" % (9661 + i) for i in o + [o[3]] * 4)
                t_ = math.radians(deg)
                c_, s_ = round(math.cos(t_), 9), round(math.sin(t_), 9)

                def rot_fn(row, c_=c_, s_=s_, deg=deg):
                    row["transform"] = [1.0, 0.0, 0.0, 0.0, 0.0, c_, -s_, 0.0, 0.0, s_, c_, 0.0, 0.0, 0.0, 0.0, 1.0]
                    row["translation"] = [0.0, 0.0, 0.0]
                    row["rotation_deg"] = float(deg)
                add_cards(d, ["%8d%16.9e%16.9e%16.9e" % (9661 + q, *pt) for q, pt in enumerate(pts)],
                          ["%8d%8d" % (9671, 3) + tet_o(0, 1, 2, 4), "%8d%8d" % (9672, 3) + tet_o(0, 2, 3, 4)],
                          ["%8d%8d%8d%8d%8d%8d" % (9681, 10, 9661, 9662, 9663, 9664)], ["*PART", "SKIN#10", "%10d%10d%10d" % (10, 4, 4)], rot_fn)
                rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nshared_nodes: follow\n")
                rep = load_rep(d)
                sh = next((x for x in rep["shared"] if "PID 10" in x["with"]), {})
                rig[(off, deg)] = (rc, sh.get("min_ratio"))
        check("E-28 자리 300 · 3000 에서 강체로 79° · 85° · 89° 돈 셸 이웃 — 되읽은 덱 반올림에도 몫 1 · rc 0", all(v == (0, 1) for v in rig.values()), rig)
        # 2차 이웃의 중간절점(사용자 결정 12-20 RB-Q3 — VA D10 문장 그대로) — 10 절점 사면체 이웃의 꼭짓점 s3 만 −2 x 로 끌면 중간절점이 모서리의 0.82 자리
        d = stage("follow_tet10")
        A = dn[s3]
        B = [tuple(A[q] + dd[q] for q in range(3)) for dd in ((1.0, -0.5, -0.5), (1.0, 0.5, -0.5), (1.0, 0.0, 0.5))]
        if dot(sub(B[1], B[0]), cross(sub(B[2], B[0]), sub(A, B[0]))) < 0:
            B[1], B[2] = B[2], B[1]
        mid_ = lambda p_, q_: tuple((p_[q] + q_[q]) / 2 for q in range(3))
        P10 = {9701: B[0], 9702: B[1], 9703: B[2], 9711: mid_(B[0], B[1]), 9712: mid_(B[1], B[2]), 9713: mid_(B[2], B[0]),
               9714: mid_(B[0], A), 9715: mid_(B[1], A), 9716: mid_(B[2], A)}
        path = os.path.join(d, "deck.k")
        L_ = open(path, encoding="utf-8").read().split("\n")
        out_, first = [], True
        for l in L_:
            u = l.strip().upper()
            if u.startswith("*SECTION_SOLID_TITLE") and first:
                out_ += ["*PART", "TET10#9", "%10d%10d%10d" % (9, 99, 5), "*SECTION_SOLID", "%10d%10d" % (99, 16)]
                first = False
            if u.startswith("*END"):
                out_ += ["*ELEMENT_SOLID", "%8d%8d" % (9801, 9), "".join("%8d" % n for n in [9701, 9702, 9703, s3, 9711, 9712, 9713, 9715, 9716, 9714])]
            out_.append(l)
            if u == "*NODE":
                out_ += ["%8d%16.9e%16.9e%16.9e" % (n, *pt) for n, pt in P10.items()]
        open(path, "w", encoding="utf-8").write("\n".join(out_))
        plan = json.load(open(os.path.join(d, "plan.json"), encoding="utf-8"))
        row = [r_ for r_ in plan["parts"] if r_["pid"] == 3][0]
        row["transform"] = [1.0, 0.0, 0.0, -2.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0]
        row["translation"] = [-2.0, 0.0, 0.0]
        json.dump(plan, open(os.path.join(d, "plan.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        reseal(d)
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nshared_nodes: follow\n")
        rep = load_rep(d)
        check("E-29 10 절점 사면체 이웃의 꼭짓점만 끌려 중간절점이 모서리의 1/4 ~ 3/4 밖(0.82) — quality_neighbour · 까닭(중간절점 · 첫 요소 9801)",
              rc == 1 and any(p_["kind"] == "quality_neighbour" and "중간절점" in p_["detail"] and "9801" in p_["detail"] for p_ in rep["problems"]),
              (rep["problems"], out[-200:]))
        # 옛 차례(N8 = 1-4 · N9 = 2-4 · N10 = 3-4)로 적은 같은 이웃 — 자리 셈이 엉뚱한 모서리를 보므로 차례를 까닭으로 거절하고 고칠 길을 말한다. 조금만
        #   끈 것(−0.1)도 같다(사용자 결정 12-22 (라))
        text_ = open(path, encoding="utf-8").read()
        man_, old_ = ("".join("%8d" % n for n in t_) for t_ in ((9715, 9716, 9714), (9714, 9715, 9716)))
        assert text_.count(man_) == 1
        for dx in (-2.0, -0.1):
            res_ = {}
            for tag, line_ in (("old", old_), ("manual", man_)):
                open(path, "w", encoding="utf-8").write(text_.replace(man_, line_))
                row["transform"][3], row["translation"][0] = dx, dx
                json.dump(plan, open(os.path.join(d, "plan.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
                reseal(d)
                rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nshared_nodes: follow\n")
                res_[tag] = (rc, " / ".join(p_["detail"] for p_ in load_rep(d)["problems"] if p_["kind"] == "quality_neighbour"), os.path.isfile(os.path.join(d, "out.k")))
            check("E-29b 옛 차례 10 절점 사면체 이웃을 %g 끎 — rc 1 · 덱 없음 · 까닭은 차례(첫 요소 9801 · convert tet10) · 매뉴얼 차례면 그 까닭이 없다" % dx,
                  res_["old"][0] == 1 and not res_["old"][2] and "매뉴얼 차례가 아닌 10 절점 사면체 1 개(첫 요소 9801" in res_["old"][1] and "convert tet10" in res_["old"][1] and
                  "1/4 ~ 3/4" not in res_["old"][1] and "매뉴얼 차례가 아닌" not in res_["manual"][1] and (res_["manual"][0] == 0) == (dx == -0.1), res_)
        # 얇지만 납작하지 않은 이웃(두께 2e-5 — 자리 18 의 납작 잣대 3.9e-6 L² 밖)은 잰다 — s3 를 두께의 0.9 만큼 밀면 몫 0.1 로 거절(잣대를 넓히면 납작으로 지나간다)
        h_ = 2e-5
        bot = [dn[s3], (x0, y0 + 1.0, z0), (x0, y0 + 1.0, z0 + 1.0), (x0, y0, z0 + 1.0)]
        top = [(q[0] + h_, q[1], q[2]) for q in bot]
        ids_b, ids_t = [s3, 9741, 9742, 9743], [9744, 9745, 9746, 9747]
        if min(corner_vols(bot + top)) < 0:
            ids_b, ids_t = [ids_b[0], ids_b[3], ids_b[2], ids_b[1]], [ids_t[0], ids_t[3], ids_t[2], ids_t[1]]
        thin_nodes = ["%8d%16.9e%16.9e%16.9e" % (9741 + q, *pt) for q, pt in enumerate(bot[1:] + top)]
        d = noise_deck("thin_squash", (0.9 * h_, 0.0, 0.0), thin_nodes, [], ["%8d%8d" % (9751, 9) + "".join("%8d" % n for n in ids_b + ids_t)], [])
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nshared_nodes: follow\n")
        rep = load_rep(d)
        sh = rep["shared"][0] if rep["shared"] else {}
        check("E-30 두께 2e-5 의 얇은 육면체 이웃을 두께의 0.9 만큼 누름 — 납작이 아니라 잰다 · 몫 0.1 · quality_neighbour",
              rc == 1 and sh.get("flat") == 0 and sh.get("min_ratio") is not None and abs(sh["min_ratio"] - 0.1) < 2e-3, (rep["problems"], rep["shared"]))
        # 가는 삼각 셸(밑변 2 · 높이 0.01 — 자리 18 의 셸 납작 잣대 4e-6 L 밖 · 누를 때 꼭짓점 거리가 5e-5 바뀌어 강체 잣대 2e-6 밖)
        hs = 0.01
        sl_nodes = ["%8d%16.9e%16.9e%16.9e" % (9761 + q, *pt) for q, pt in enumerate(((x0 + hs, y0 - 1.0, z0), (x0 + hs, y0 + 1.0, z0)))]
        d = noise_deck("thin_sliver", (0.9 * hs, 0.0, 0.0), sl_nodes, [], [], ["%8d%8d%8d%8d%8d%8d" % (9771, 10, s3, 9761, 9762, 9762)])
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nshared_nodes: follow\n")
        rep = load_rep(d)
        sh = rep["shared"][0] if rep["shared"] else {}
        check("E-31 높이 0.01 의 가는 삼각 셸 이웃을 높이의 0.9 만큼 누름 — 납작이 아니라 잰다 · 몫 0.1 · quality_neighbour",
              rc == 1 and sh.get("flat") == 0 and sh.get("min_ratio") is not None and abs(sh["min_ratio"] - 0.1) < 2e-3, (rep["problems"], rep["shared"]))

        # 넓이도 같아야 강체(사용자 결정 12-20 RB-F1) — 높이 2e-5 의 가는 삼각을 높이의 0.9 만큼 누르면 꼭짓점 거리는 h²/2(2e-10)만 바뀌어 거리 잣대 안이지만
        #   넓이가 1/10 — 강체가 아니라 꼭짓점 셈(몫 0.1)으로 거절(예전엔 몫 1 · rc 0)
        sl2 = ["%8d%16.9e%16.9e%16.9e" % (9781 + q, *pt) for q, pt in enumerate(((x0 + h_, y0 - 1.0, z0), (x0 + h_, y0 + 1.0, z0)))]
        d = noise_deck("thin_sliver_rigid", (0.9 * h_, 0.0, 0.0), sl2, [], [], ["%8d%8d%8d%8d%8d%8d" % (9791, 10, s3, 9781, 9782, 9782)])
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nshared_nodes: follow\n")
        rep = load_rep(d)
        sh = rep["shared"][0] if rep["shared"] else {}
        check("E-32 높이 2e-5 의 가는 삼각 셸을 0.9 h 누름(꼭짓점 거리는 잣대 안) — 넓이가 1/10 이라 강체 아님 · 몫 0.1 · quality_neighbour",
              rc == 1 and sh.get("min_ratio") is not None and abs(sh["min_ratio"] - 0.1) < 2e-3, (rep["problems"], rep["shared"]))

        print("F 변위장 꼴 바이트의 나눔 비트(판 2 SHARED_BIT = 8) — refuse 는 거절 · follow 는 받는다")
        d = stage("bit")
        plan = json.load(open(os.path.join(d, "plan.json"), encoding="utf-8"))
        row = [r for r in plan["parts"] if r["pid"] == 2][0]
        kind = [l for l in row["field"]["layout"] if l["name"] == "kind"][0]
        b = bytearray(open(os.path.join(d, "field_2.bin"), "rb").read())
        b[kind["offset"]] |= 8
        open(os.path.join(d, "field_2.bin"), "wb").write(bytes(b))
        reseal(d, ["field_2.bin"])
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\n")
        rep = load_rep(d)
        check("F-1 refuse — shared_bit(PID 2)", rc == 1 and ("shared_bit", 2) in [(p["kind"], p["pid"]) for p in rep["problems"]], out[-300:])
        rc, out = run(binary, d, "model: deck.k\nplan: plan.json\noutput: out\nshared_nodes: follow\n")
        check("F-2 follow — 비트를 거절 까닭으로 보지 않는다(rc 0)", rc == 0, out[-300:])
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print("")
    if FAILS:
        print("FAILED %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  ✗ " + f)
        sys.exit(1)
    print("ALL PASS — %d 항" % len(OKS))


if __name__ == "__main__":
    main(os.path.abspath(sys.argv[1]))
