#!/usr/bin/env python3
# battery 덱의 셀이 받쳐지고(dent 바닥판 접촉 · side 고정) 적층의 파우치가 전극에 실제로 묶이는지 재는 회귀 시험
"""**배터리의 받침 · 묶기 · 강체 합치기** (2026-12-27 · 사용자 결정).

왜 이 시험이 있나.

  dent · side 덱에는 셀을 받치는 것이 없었다 — 바닥판과 셀의 접촉이 없고, 고정할 세트 1(Fix_Bottom_Edge)은 짓기만 했다. 그 세트도 이름과 달리 적층은
  전해질 · 집전체의 절점, 권취는 파우치에 첫 바퀴 집전체의 절점을 섞어 담았다. 적층의 파우치와 전극을 묶는 *CONTACT_TIED_SURFACE_TO_SURFACE 는 두 면의
  틈(0.2765 mm)이 묶는 거리보다 길어 tier 0 부터 묶이지 않았고, 묶이는 tier -1 에서는 파우치 절점을 전극 면까지 옮긴다. 강체 PCM 파트 둘은 절점을 나눠
  쓰면서 합치는 카드가 없었다(Vol_I 10-169). 모두 rc 0 이었다.

무엇을 보나 — 덱의 절점 자리와 카드를 이 시험의 제 판독기로 읽는다
  S-1 ★dent — 바닥판에서 셀 파트 세트로 가는 접촉이 하나. 다른 mode · no_impactor 에는 없다
  S-2 ★side — 파우치 아랫면 둘레(권취는 -Y 마구리 둘레)를 여섯 자유도로 묶는다. 묶이는 절점은 모두 파우치의 것이다. dent · bare · swell 에는 없다
  S-3 ★적층의 묶기 — 전극 위에 놓인 파우치 절점이 모두 묶는 거리 안이다(Vol_I 11-125 의 식) · 틈을 지키는 _OFFSET 이고 셸끼리 묶는 꼴이다(비고 5). tier · 껍질 · 공기주머니 ·
      돔 · merge_cc · 두꺼운 틈
  S-4 ★절점을 나눠 쓰는 강체 파트는 합쳐져 있다
  S-5 assemble 에 얹은 battery — 옮긴 번호가 모두 맞다(S-1 ~ S-4 가 그대로 선다)
  S-6 ★바닥판 틈이 압입보다 짧지 않으면 [WARN] — 셀이 바닥판에 닿지 않는다. 음수면 겹친다는 [WARN] · 적층의 PCM 이 바닥판에 걸리면 겹친다는 [WARN](2026-12-28)
  S-7 ★바닥판은 적은 틈만큼 파우치의 바깥 면에서 떨어져 있다 — 적층 · 권취가 같다(2026-12-28 · 사용자 결정 — 전엔 권취만 중심면에서 재어 두께의 절반만큼 좁았다). [WARN] 이 말하는
      틈도 그 값이다
  S-8 바닥판 접촉은 맨 뒤다 — 접촉을 순번(contact_index)으로 가리키는 op 의 앞 번호가 밀리지 않는다

usage: test_battery_supports.py <KooRemapper 바이너리>
"""
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_battery_phase2_swell import HOST  # noqa: E402
from test_battery_swell_ramp import cards  # noqa: E402

FAILS, N = [], [0]
STACKED, WOUND = "geometry:\n  n_unit_cells: 2\n", "model_type: wound\nwound:\n  n_winds: 3\n"
SPIRAL = WOUND + "  flat: false\n"


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-112s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-600:]))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def ints(l, w=10):
    return [int(l[i:i + w]) for i in range(0, len(l.rstrip()), w) if l[i:i + w].strip()]


def reals(l):
    return [float(l[i:i + 10] or 0) for i in range(0, 80, 10)]


class Deck:
    def __init__(self, path):
        self.C = cards(open(path, encoding="utf-8", errors="replace").read())
        self.at, self.name, self.mat, self.sec, self.elems, self.thick = {}, {}, {}, {}, {}, {}
        self.rigid, self.nsets, self.psets = set(), {}, {}
        for k, d in self.C:
            t = 1 if k.endswith("_TITLE") else 0
            if k == "*NODE":
                self.at.update((int(l[:8]), tuple(float(l[8 + 16 * i:24 + 16 * i]) for i in range(3))) for l in d)
            elif k == "*PART":
                for i in range(0, len(d) - 1, 2):
                    v = ints(d[i + 1])
                    self.name[v[0]], self.sec[v[0]], self.mat[v[0]] = d[i].strip(), v[1], v[2]
            elif k in ("*ELEMENT_SOLID", "*ELEMENT_SHELL", "*ELEMENT_TSHELL"):
                for l in d:
                    v = ints(l, 8)
                    self.elems.setdefault(v[1], []).append([n for n in v[2:] if n])
            elif k == "*SECTION_SHELL":
                for i in range(0, len(d) - 1, 2):
                    self.thick[int(d[i][:10])] = float(d[i + 1][:10])
            elif k.startswith("*MAT_RIGID"):
                self.rigid.add(int(d[t][:10]))
            elif k.startswith("*SET_NODE_LIST") or k.startswith("*SET_PART_LIST"):
                (self.nsets if "NODE" in k else self.psets)[int(d[t][:10])] = [n for l in d[t + 1:] for n in ints(l) if n]

    def nodes(self, pid):
        return {n for e in self.elems.get(pid, []) for n in e}

    def pids(self, *words):
        return [p for p, n in self.name.items() if any(w in n for w in words)]

    def contacts(self, word):
        """[(키워드, [ID 줄, Card 1, 2, 3 …])] — 이름에 word 가 든 접촉"""
        return [(k, d) for k, d in self.C if k.startswith("*CONTACT_") and word in k]

    def side(self, idv, typ):
        """접촉 한 쪽의 파트들 — 3 파트 · 2 파트 세트"""
        return {idv} if typ == 3 else set(self.psets.get(idv, [])) if typ == 2 else set()

    def spc(self):
        """[(절점들, 여섯 칸)] — *BOUNDARY_SPC_SET"""
        return [(set(self.nsets.get(ints(l)[0], [])), ints(l)[2:8], ints(l)[0]) for k, d in self.C if k == "*BOUNDARY_SPC_SET" for l in d]


def build(binary, d, text, name="b"):
    for f in os.listdir(d):
        if f.startswith(name):
            os.remove(os.path.join(d, f))
    with open(os.path.join(d, name + ".yaml"), "w", newline="\n") as f:
        f.write("output: %s\n%s%s" % (name, "" if text.startswith("tier:") else "tier: -1\n", text))
    rc, out = run(binary, d, "battery", name + ".yaml")
    deck = [os.path.join(d, f) for f in sorted(os.listdir(d)) if f.startswith(name) and f.endswith(".k")]
    return rc, out, deck


def plate_contacts(D):
    """바닥판을 한 쪽에, 셀 파트(전극)를 다른 쪽에 둔 접촉"""
    plate, cell = set(D.pids("Ground")), set(D.pids("Cathode", "Anode"))
    hit = []
    for k, d in D.contacts("SURFACE"):
        v = ints(d[1])
        a, b = D.side(v[0], v[2]), D.side(v[1], v[3])
        if (a & plate and b & cell) or (b & plate and a & cell):
            hit.append((k, d))
    return hit


def held_cell(D):
    """셀의 절점(압입자 · 바닥판 아닌 것)을 묶는 SPC 들"""
    fixture = set().union(set(), *[D.nodes(p) for p in D.pids("Impactor", "Ground")])
    return [(ns, dof, sid) for ns, dof, sid in D.spc() if ns - fixture or not ns]


def cuts_bottom(D, ring, wound):
    """ring 이 파우치의 아랫면(적층 z 최소 · 권취 y 최소)을 나머지에서 떼어 내는 닫힌 고리인가 — (고리 밖 파우치 절점, 이웃이 둘이 아닌 절점, 아랫면 쪽, 나머지 쪽)"""
    ax, near = 1 if wound else 2, {}
    for p in D.pids("Pouch"):
        for e in D.elems[p]:
            for a, b in zip(e, e[1:] + e[:1]):
                if a != b:
                    near.setdefault(a, set()).add(b)
                    near.setdefault(b, set()).add(a)
    order = sorted(near, key=lambda n: D.at[n][ax])

    def spread(n):
        seen, todo = {n}, [n]
        while todo:
            for m in near[todo.pop()]:
                if m not in seen and m not in ring:
                    seen.add(m)
                    todo.append(m)
        return seen
    low, high = [next((n for n in o if n not in ring), None) for o in (order, order[::-1])]
    return len(ring - near.keys()), sum(len(near.get(n, set()) & ring) != 2 for n in ring), len(spread(low)), len(spread(high)), high in spread(low)


def tie_report(D):
    """묶는 접촉마다 (이름, 전극 위에 놓인 파우치 절점 수, 거리 안의 수, 가장 먼 틈, 묶는 거리, OFFSET 인가)"""
    out = []
    for k, d in D.contacts("_TIED_"):
        v, c3 = ints(d[1]), reals(d[3])
        slave, master = v[0], v[1]
        ts, tm = c3[2] or D.thick[D.sec[slave]], c3[3] or D.thick[D.sec[master]]
        faces = D.elems[master]
        d2 = 0.05 * min(min(math.dist(D.at[f[0]], D.at[f[2]]), math.dist(D.at[f[1]], D.at[f[3]])) for f in faces)
        d1 = 0.60 * (abs(ts) + abs(tm))
        reach = d1 if ts < 0 and tm < 0 else max(d1, d2)
        X = [D.at[n] for f in faces for n in f]
        z = X[0][2]
        flat = all(abs(p[2] - z) < 1e-6 for p in X)
        x0, x1, y0, y1 = min(p[0] for p in X), max(p[0] for p in X), min(p[1] for p in X), max(p[1] for p in X)
        over = [abs(D.at[n][2] - z) for n in D.nodes(slave) if x0 <= D.at[n][0] <= x1 and y0 <= D.at[n][1] <= y1]
        out.append((D.name[slave], len(over) if flat else -1, sum(g < reach for g in over), max(over or [0]), reach, "SHELL_EDGE_TO_SURFACE" in k and "_OFFSET" in k))
    return out


def rigid_groups(D):
    """절점을 나눠 쓰는데 합쳐지지 않은 강체 파트 짝"""
    R = [p for p in D.elems if D.mat.get(p) in D.rigid]
    lead = {p: p for p in R}

    def top(p):
        while lead.get(p, p) != p:
            p = lead[p]
        return p
    for k, d in D.C:
        if k == "*CONSTRAINED_RIGID_BODIES":
            for l in d:
                a, b = ints(l)[:2]
                lead[top(b)] = top(a)
    N_ = {p: D.nodes(p) for p in R}
    share = [(a, b) for i, a in enumerate(R) for b in R[i + 1:] if N_[a] & N_[b]]
    return share, [(a, b) for a, b in share if top(a) != top(b)]


def supports(D, mode, wound, label):
    pc, held = plate_contacts(D), held_cell(D)
    want = 1 if mode == "dent" else 0
    check("★S-1 %s — 바닥판과 셀의 접촉 %d 개" % (label, want), len(pc) == want and all("AUTOMATIC_SURFACE_TO_SURFACE" in k for k, _ in pc), [k for k, _ in pc])
    if mode == "side":
        R = cuts_bottom(D, held[0][0], wound) if held else None
        check("★S-2 %s — 파우치 %s의 둘레를 여섯 자유도로 묶는다(파우치 절점만 · 닫힌 고리)" % (label, "마구리" if wound else "아랫면"),
              len(held) == 1 and held[0][1] == [1] * 6 and len(held[0][0]) > 8 and R[:2] == (0, 0) and R[2] < R[3] and not R[4], [(sid, len(ns), dof, R) for ns, dof, sid in held])
    else:
        check("S-2 %s — 셀을 묶는 SPC 세트가 없다" % label, not held, [(sid, len(ns), dof) for ns, dof, sid in held])


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="bsup_")
    try:
        print("[S-1 · S-2] 받침")
        for kind, geo in (("적층", STACKED), ("권취", WOUND), ("나선", SPIRAL), ("적층 공기주머니", "airbag_fill: true\n" + STACKED)):
            for mode, extra in (("dent", ""), ("side", ""), ("side", "indenter:\n  type: nail\n"), ("bare", ""), ("swell", "swelling:\n  enabled: true\n")):
                label = "%s · %s%s" % (kind, mode, " 못" if "nail" in extra else "")
                rc, out, k = build(binary, d, "mode: %s\n%s%s" % (mode, geo, extra))
                if check("%s — rc 0 · 덱 하나" % label, rc == 0 and len(k) == 1, out):
                    supports(Deck(k[0]), mode, "적층" not in kind, label)
        for mode in ("dent", "side"):
            rc, out, k = build(binary, d, "mode: %s\nno_impactor: true\n%s" % (mode, STACKED))
            D = Deck(k[0]) if k else None
            check("S-1 · S-2 적층 · %s · no_impactor — 접촉도 고정도 없다" % mode, rc == 0 and D and not plate_contacts(D) and not D.spc(), out)

        print("[S-3 · S-4] 묶기 · 강체")
        for label, text in (("tier -1", "tier: -1\n" + STACKED), ("tier 0", "tier: 0\n" + STACKED), ("tier 0.5", "tier: 0.5\n" + STACKED),
                            ("phase 2", "phase: 2\nswelling:\n  enabled: true\n" + STACKED), ("all_shell", "all_shell: true\n" + STACKED),
                            ("solid_electrode", "solid_electrode: true\n" + STACKED), ("airbag_fill", "airbag_fill: true\n" + STACKED),
                            ("dome_cap", STACKED + "pouch:\n  dome_cap: true\n"), ("merge_cc", "merge_cc: true\ngeometry:\n  n_unit_cells: 3\n"),
                            ("한 겹", "geometry:\n  n_unit_cells: 1\n"),
                            ("두꺼운 파우치 · 넓은 틈", STACKED + "layer_thickness:\n  pouch: 0.3\n  electrolyte_buffer: 0.6\n"),
                            ("전해질 틈 0", STACKED + "layer_thickness:\n  electrolyte_buffer: 0\n"), ("전해질 틈 음수", STACKED + "layer_thickness:\n  electrolyte_buffer: -0.1\n"),
                            ("no_pcm", "no_pcm: true\n" + STACKED)):
            rc, out, k = build(binary, d, "tier: 0\nmode: dent\n" + text if not text.startswith("tier:") else text + "mode: dent\n")
            if not check("적층 · %s — rc 0 · 덱 하나" % label, rc == 0 and len(k) == 1, out):
                continue
            D = Deck(k[0])
            T = tie_report(D)
            check("★S-3 적층 · %s — 파우치 위 · 아래가 전극에 묶인다(틈 %.4g < 거리 %.4g) · 틈을 지킨다" % (label, max([t[3] for t in T] or [0]), min([t[4] for t in T] or [0])),
                  len(T) == 2 and {t[0] for t in T} == {"Pouch_Bottom", "Pouch_Top"} and all(t[1] > 8 and t[2] == t[1] and t[5] for t in T), T)
            check("S-3 적층 · %s — 묶는 거리가 틈의 1.2 배를 넘지 않는다" % label, T and all(t[4] < 1.2 * t[3] for t in T), T)
            share, loose = rigid_groups(D)
            check("★S-4 적층 · %s — 절점을 나눠 쓰는 강체 짝 %d 은 합쳐져 있다" % (label, len(share)), not loose and len(share) == (0 if label == "no_pcm" else 1), (share, loose))
        for kind, geo in (("권취", WOUND), ("나선", SPIRAL)):
            rc, out, k = build(binary, d, "mode: dent\n" + geo)
            share, loose = rigid_groups(Deck(k[0])) if k else ([], [("?", "?")])
            check("S-4 %s — 합치지 않은 강체 짝이 없다" % kind, rc == 0 and not loose, (share, loose))

        print("[S-5] assemble")
        with open(os.path.join(d, "host.k"), "w", newline="\n") as f:
            f.write(HOST + "*END\n")
        for mode, geo, wound in (("dent", STACKED, False), ("side", STACKED, False), ("side", WOUND, True), ("dent", WOUND, True)):
            build(binary, d, "mode: %s\n%s" % (mode, geo), "cfg")
            with open(os.path.join(d, "a.yaml"), "w", newline="\n") as f:
                f.write("base_model: host.k\noutput: asm\noperations:\n  - type: battery\n    config: cfg.yaml\n    use_include: false\n")
            rc, out = run(binary, d, "assemble", "a.yaml")
            label = "assemble · %s · %s" % ("권취" if wound else "적층", mode)
            if not check("S-5 %s — rc 0" % label, rc == 0 and os.path.exists(os.path.join(d, "asm.k")), out):
                continue
            D = Deck(os.path.join(d, "asm.k"))
            supports(D, mode, wound, label)
            if not wound:
                T = tie_report(D)
                check("★S-5 %s — 묶기와 강체 합치기가 옮긴 번호로 선다" % label, len(T) == 2 and all(t[1] > 8 and t[2] == t[1] for t in T) and rigid_groups(D)[0] and not rigid_groups(D)[1],
                      (T, rigid_groups(D)))
            rc, out = run(binary, d, "info", "--strict", "asm.k")
            check("S-5 %s — info --strict 의 참조가 온전하다" % label, "참조 무결성 OK" in out, out)

        print("[S-6] 바닥판 틈")
        for label, keys, warn in (("기본값(틈 0.1 · 미는 거리 1.0)", "", False), ("틈 1.0 · 미는 거리 1.0", "ground_plate:\n  gap: 1.0\n", True), ("틈 1.08", "ground_plate:\n  gap: 1.08\n", True), ("틈 0.1", "ground_plate:\n  gap: 0.1\n", False),
                                  ("틈 1.0 · 압입 1.5", "displacement: -1.5\nground_plate:\n  gap: 1.0\n", False), ("틈 0.5 · 압입 0.4", "displacement: -0.4\nground_plate:\n  gap: 0.5\n", True)):
            for kind, geo in (("적층", STACKED), ("권취", WOUND)):
                rc, out, k = build(binary, d, "mode: dent\n" + geo + keys)
                said = [l for l in out.splitlines() if "[WARN]" in l and "ground_plate.gap" in l]
                check("★S-6 %s · %s — %s" % (kind, label, "[WARN] 한 줄" if warn else "말이 없다"), rc == 0 and len(k) == 1 and len(said) == (1 if warn else 0), said or out)
        for kind, geo, gap, warn in (("적층", STACKED, -0.02, True), ("적층", STACKED, 0.05, False), ("권취", WOUND, -0.02, True), ("권취", WOUND, 0.05, False)):
            rc, out, k = build(binary, d, "mode: dent\n" + geo + "ground_plate:\n  gap: %g\n" % gap)
            said = [l for l in out.splitlines() if "[WARN]" in l and "ground_plate.gap" in l]
            check("★S-6 %s · 틈 %g — %s" % (kind, gap, "겹친 채로 시작한다는 [WARN] 한 줄" if warn else "말이 없다"), rc == 0 and len(said) == warn and all("겹친 채로" in l for l in said), said or out)

        thin = "geometry:\n  n_unit_cells: 1\nlayer_thickness:\n  electrolyte_buffer: 0\n"   # 셀 0.441 mm · PCM 1.0 mm — PCM 의 아랫면이 셀보다 0.2795 낮다
        for label, text, warn in (("얇은 셀의 PCM", "mode: dent\n" + thin, True), ("얇은 셀의 PCM · 틈 0.3", "mode: dent\n" + thin + "ground_plate:\n  gap: 0.3\n", False), ("얇은 셀 · no_pcm", "mode: dent\nno_pcm: true\n" + thin, False),
                                  ("얇은 셀 · side", "mode: side\n" + thin, False), ("한 겹 · 기본 두께", "mode: dent\ngeometry:\n  n_unit_cells: 1\n", False)):
            rc, out, k = build(binary, d, text)
            said = [l for l in out.splitlines() if "[WARN]" in l and "PCM" in l]
            check("%sS-6 적층 · %s — %s" % ("★" if warn else "", label, "바닥판과 겹친다는 [WARN] 한 줄 · 깊이와 적을 틈" if warn else "말이 없다"), rc == 0 and len(k) == 1 and len(said) == warn and all("0.179 mm" in l and "0.2795" in l for l in said), said or out)

        print("[S-7 · S-8] 바닥판의 자리 · 접촉의 차례")
        for kind, geo in (("적층", STACKED), ("권취", WOUND), ("나선", SPIRAL)):
            for gap, pouch in ((None, None), (1.2, None), (0.01, None), (1.4, 0.4)):   # 적지 않은 틈은 0.1 이다(2026-12-28 · 사용자 결정 — 전엔 1.0)
                given, gap = gap is not None, .1 if gap is None else gap
                rc, out, k = build(binary, d, "mode: dent\n" + geo + ("ground_plate:\n  gap: %g\n" % gap if given else "") + ("layer_thickness:\n  pouch: %g\n" % pouch if pouch else ""))
                D = Deck(k[0]) if k else None
                if not check("%s · 틈 %s — rc 0" % (kind, "%g" % gap if given else "을 적지 않음(0.1)"), rc == 0 and D, out):
                    continue
                P = D.pids("Pouch")
                half = max(D.thick[D.sec[p]] for p in P) / 2
                low = min(D.at[n][2] for p in P for n in D.nodes(p)) - half
                top = max(D.at[n][2] for p in D.pids("Ground") for n in D.nodes(p))
                said = re.findall(r"바닥판의 틈[^-\d]*(-?[\d.]+(?:e-?\d+)?)", out)
                check("★S-7 %s · 틈 %g%s — 파우치 바깥 면에서 바닥판까지 %.4f · [WARN] 의 값과 같다" % (kind, gap, " · 파우치 %g" % pouch if pouch else "" if given else "(적지 않음)", low - top),
                      abs(low - top - gap) < 1e-3 and [round(float(x) - (low - top), 3) for x in said] == [0.0] * (low < top or low - top >= 1.0), (low, top, half, said))
                cids = [int(x[0][:10]) for _, x in D.contacts("_ID")]
                check("S-8 %s — 바닥판 접촉(CID 3)이 맨 뒤다" % kind, cids[:2] == [1, 2] and cids[-1] == 3, cids)
        for mode in ("side", "bare"):
            rc, out, k = build(binary, d, "mode: %s\n%s" % (mode, STACKED))
            check("S-6 적층 · %s — 말이 없다" % mode, rc == 0 and "ground_plate.gap" not in out, out)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%d 항 · 실패 %d" % (N[0], len(FAILS)))
    for f in FAILS:
        print("FAIL", f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
