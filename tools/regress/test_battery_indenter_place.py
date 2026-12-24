#!/usr/bin/env python3
# battery 의 압입자가 셀 바깥 면에서 처음 틈만큼 떨어져 놓이고 누르는 방향으로만 움직이는지 재는 회귀 시험
"""**battery 압입자의 자리 · 구속 · 처음 틈 · 열 해석** (2026-12-24 · 사용자 결정).

왜 이 시험이 있나 — mode: side 의 압입자는 누르는 X 방향이 SPC 로도 묶여 있었고, 권취에서는 셀 옆이 아니라 셀 아래 바닥판 속에 놓였다. plate_gap 은 읽기만
했다. 부풀리지 않는 phase 2 덱은 열 하중도 열 재질도 없이 열-구조 연성 해석을 켰다. 권취 파우치는 모서리 반지름이 셀 두께의 절반보다 크면 윗면이 뒤집혔다.
모두 rc 0 이었고, 전의 시험들은 카드의 번호가 맞는지만 봤다.

무엇을 보나 — 덱의 절점 자리와 카드를 이 시험의 제 판독기로 읽는다
  I-1 ★자리 — dent 는 윗면 바깥에서, side(원통 · 못)는 +X 면 바깥에서 처음 틈만큼. 적층 · 권취 · 나선 권취. 압입자는 셀의 가운데를 겨눈다
  I-2 ★구속 — 압입자 세트의 SPC 는 처방 운동의 방향 하나만 풀고 나머지 다섯을 묶는다 · 곡선은 셀 쪽(-)으로 민다
  I-3 ★처음 틈 — 안 적으면 0.1 · plate_gap 만 · indenter.offset 만 · 둘 다(offset 이 이긴다 · 다르면 [WARN]) · 0 · 음수 [WARN] · 압입자가 없는 덱은 말하지 않는다 ·
      둘레 요소가 홀수여도 · tier 0 에서도
  I-4 ★열 해석 — phase 2 는 어떤 꼴도 *CONTROL_SOLUTION 이 0 하나이고 *CONTROL_THERMAL_* 이 없다(dynain 을 받는 판 · 부풂을 끈 판)
  I-5 ★권취 파우치 — 얇은 셀에서도 셀을 감싼다 · 반지름을 줄였으면 [WARN] · 두꺼운 셀은 적은 반지름 그대로
  I-6 assemble 에 얹은 side battery 도 같은 자리 · 같은 구속

usage: test_battery_indenter_place.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_battery_phase2_swell import HOST  # noqa: E402
from test_battery_swell_ramp import cards  # noqa: E402

FAILS, N = [], [0]
STACKED, WOUND = "geometry:\n  n_unit_cells: 2\n", "model_type: wound\nwound:\n  n_winds: 3\n"
KINDS = {"적층": STACKED, "권취": WOUND, "나선": WOUND + "  flat: false\n", "두꺼운 권취": "model_type: wound\nwound:\n  n_winds: 10\n",
         "여유 있는 적층": STACKED + "pouch:\n  buf_x: 1.25\nlayer_thickness:\n  pouch: 0.3\n"}
HALF = {"여유 있는 적층": 0.15}   # 파우치 두께의 절반(기본 0.153 / 2)


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-118s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-600:]))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def ints(l, w=10): return [int(l[i:i + w]) for i in range(0, len(l.rstrip()), w) if l[i:i + w].strip()]


class Deck:
    """덱의 파트 상자 · 압입자 카드"""

    def __init__(self, path):
        self.C = cards(open(path, encoding="utf-8", errors="replace").read())
        at, self.of, name = {}, {}, {}
        for k, d in self.C:
            if k == "*NODE":
                at.update((int(l[:8]), tuple(float(l[8 + 16 * i:24 + 16 * i]) for i in range(3))) for l in d)
            elif k == "*PART":
                name.update((int(d[i + 1][:10]), d[i].strip()) for i in range(0, len(d) - 1, 2))
        for k, d in self.C:
            if k in ("*ELEMENT_SOLID", "*ELEMENT_SHELL", "*ELEMENT_TSHELL"):
                for l in d:
                    v = ints(l, 8)
                    self.of.setdefault(name.get(v[1], str(v[1])), set()).update(n for n in v[2:] if n)
        self.at = at

    def nodes(self, *words): return set().union(*[s for n, s in self.of.items() if any(w in n for w in words)] or [set()])

    def box(self, *words):
        P = [self.at[n] for n in self.nodes(*words)]
        return [(min(p[a] for p in P), max(p[a] for p in P)) for a in range(3)] if P else None

    def held(self):
        """압입자 세트의 (SPC 여섯 칸들, 처방 운동의 방향들, 곡선의 끝값) — 세트는 압입자 절점을 하나라도 가진 것 전부"""
        body, sets = self.nodes("Impactor"), {}
        for k, d in self.C:
            if k.startswith("*SET_NODE_LIST"):
                h = d[1] if k.endswith("_TITLE") else d[0]
                sets[int(h[:10])] = {n for l in d[2 if k.endswith("_TITLE") else 1:] for n in ints(l) if n}
        spc = [ints(l)[2:8] for k, d in self.C if k == "*BOUNDARY_SPC_SET" for l in d if sets.get(ints(l)[0], set()) & body]
        mot = [d[0] for k, d in self.C if k == "*BOUNDARY_PRESCRIBED_MOTION_SET" and sets.get(int(d[0][:10]), set()) & body]
        curve = {int(d[1 if k.endswith("_TITLE") else 0][:10]): d for k, d in self.C if k.startswith("*DEFINE_CURVE")}
        push = [min(float(l[20:40]) for l in curve[int(m[30:40])][2:]) for m in mot]
        full = all(sets.get(int(m[:10])) == body for m in mot)
        return spc, [int(m[10:20]) for m in mot], push, full

    def gap(self, mode, half=0.0765):
        """셀 바깥 면(파우치 중심면 + 두께 절반)과 압입자의 거리"""
        a = {"dent": 2, "side": 0}[mode]
        return self.box("Impactor")[a][0] - self.box("Pouch")[a][1] - half


def build(binary, d, text, name="b"):
    for f in os.listdir(d):
        if f.startswith(name):
            os.remove(os.path.join(d, f))
    with open(os.path.join(d, name + ".yaml"), "w", newline="\n") as f:
        f.write("output: %s\n%s%s" % (name, "" if text.startswith("tier:") else "tier: -1\n", text))
    rc, out = run(binary, d, "battery", name + ".yaml")
    deck = [os.path.join(d, f) for f in sorted(os.listdir(d)) if f.startswith(name) and f.endswith(".k")]
    return rc, out, deck


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="bip_")
    try:
        print("[I-1 · I-2] 자리와 구속")
        for kind, geo in KINDS.items():
            for mode, extra in (("dent", ""), ("side", ""), ("side", "indenter:\n  type: nail\n")):
                label = "%s · %s%s" % (kind, mode, " 못" if extra else "")
                rc, out, k = build(binary, d, "mode: %s\n%s%s" % (mode, geo, extra))
                if not check("%s — rc 0 · 덱 하나" % label, rc == 0 and len(k) == 1, out):
                    continue
                D = Deck(k[0])
                cell, imp, floor = D.box("Cathode", "Anode"), D.box("Impactor"), D.box("Ground")
                g = D.gap(mode, HALF.get(kind, 0.0765))
                check("★%s — 압입자가 파우치 바깥 면에서 0.1 mm 떨어져 있다" % label, abs(g - 0.1) < 2e-3, (g, imp, D.box("Pouch")))
                mid = lambda b, a: (b[a][0] + b[a][1]) / 2
                across = [a for a in range(3) if a != {"dent": 2, "side": 0}[mode]]
                check("★%s — 셀의 가운데를 겨눈다" % label, all(abs(mid(imp, a) - mid(cell, a)) < 0.6 for a in across), (imp, cell))
                spc, dof, push, full = D.held()
                free = {"dent": 3, "side": 1}[mode]
                check("★%s — 누르는 방향(%d) 하나만 풀고 다섯을 묶는다 · 셀 쪽으로 민다" % (label, free),
                      dof == [free] and spc == [[0 if i == free - 1 else 1 for i in range(6)]] and push == [-1.1] and full, (spc, dof, push, full))
                if mode == "side":
                    check("%s — 압입자가 셀 옆에 있다(셀 두께를 가로지르고 바닥판만큼 내려가 있지 않다)" % label, imp[2][0] < cell[2][0] + 0.5 and imp[2][1] > cell[2][1] - 0.5 and
                          mid(imp, 2) > floor[2][1], (imp, cell, floor))

        print("[I-3] 처음 틈")
        for kind in ("적층", "권취"):
            for mode in ("dent", "side"):
                for label, keys, want, word in (
                        ("plate_gap 0.4", "plate_gap: 0.4\n", 0.4, None), ("indenter.offset 0.7", "indenter:\n  offset: 0.7\n", 0.7, None),
                        ("둘 다 다르다", "plate_gap: 0.4\nindenter:\n  offset: 0.7\n", 0.7, "indenter.offset 의 0.7"),
                        ("둘 다 같다", "plate_gap: 0.4\nindenter:\n  offset: 0.4\n", 0.4, None),
                        ("plate_gap 0", "plate_gap: 0\n", 0.0, None), ("음수", "plate_gap: -0.2\n", -0.2, "겹친 채로")):
                    rc, out, k = build(binary, d, "mode: %s\n%s%s" % (mode, KINDS[kind], keys))
                    g = Deck(k[0]).gap(mode) if k else None
                    said = [l for l in out.splitlines() if "[WARN]" in l and "처음 틈" in l]
                    check("★%s · %s · %s — 틈 %g%s" % (kind, mode, label, want, " · [WARN]" if word else " · 말이 없다"),
                          rc == 0 and g is not None and abs(g - want) < 2e-3 and (len(said) == 1 and word in said[0] if word else not said), (rc, g, said))

        for kind in ("적층", "권취"):
            for label, text in (("bare", "mode: bare\n"), ("swell", "mode: swell\n"), ("dent · 압입자 없이", "mode: dent\nno_impactor: true\n"), ("side · 압입자 없이", "mode: side\nno_impactor: true\n")):
                rc, out, k = build(binary, d, text + KINDS[kind] + "plate_gap: -0.2\nindenter:\n  offset: 0.7\n")
                check("%s · %s — 압입자가 없는 덱은 처음 틈을 말하지 않는다" % (kind, label), rc == 0 and k and not Deck(k[0]).nodes("Impactor") and "처음 틈" not in out, (rc, out[-400:]))
            for n in (7, 15):
                rc, out, k = build(binary, d, "mode: side\n%sindenter:\n  n_circ: %d\n" % (KINDS[kind], n))
                g = Deck(k[0]).gap("side") if k else None
                check("%s · side · n_circ %d(홀수) — 틈 0.1" % (kind, n), rc == 0 and g is not None and abs(g - 0.1) < 2e-3, (rc, g))
        for kind, geo in (("적층", "geometry:\n  n_unit_cells: 1\n"), ("권취", WOUND)):
            for mode in ("dent", "side"):
                rc, out, k = build(binary, d, "tier: 0\nmode: %s\n%s" % (mode, geo))
                g = Deck(k[0]).gap(mode) if k else None
                check("%s · %s · tier 0 — 틈 0.1" % (kind, mode), rc == 0 and g is not None and abs(g - 0.1) < 2e-3, (rc, g, out[-300:]))

        print("[I-4] 열 해석")
        ph2 = {"부풂": "", "dynain 을 받는다": "use_dynain: true\ndynain_file: p1.dynain\n", "부풂을 끈다": "swelling:\n  enabled: false\n"}
        for kind in ("적층", "권취"):
            for mode in ("dent", "side", "bare", "swell"):
                for label, keys in ph2.items():
                    rc, out, k = build(binary, d, "phase: 2\nmode: %s\n%s%stermination_time: 0.02\n" % (mode, KINDS[kind], keys))
                    C = Deck(k[0]).C if k else []
                    soln = [int(x[0][:10]) for c, x in C if c == "*CONTROL_SOLUTION"]
                    check("%s%s · %s · %s — 구조 해석만 켠다" % ("" if label == "부풂" else "★", kind, mode, label),
                          rc == 0 and soln == [0] and not [c for c, _ in C if c.startswith("*CONTROL_THERMAL")], (rc, soln))

        print("[I-5] 권취 파우치")
        for winds, extra, said in ((2, "", True), (5, "", True), (8, "", True), (9, "", True), (10, "", False), (2, "pouch:\n  r_fillet: 0.5\n", False), (2, "wound_flat", True)):
            geo = "model_type: wound\nwound:\n  n_winds: %d\n%s" % (winds, "  flat: false\n" if extra == "wound_flat" else extra)
            rc, out, k = build(binary, d, "mode: bare\n" + geo)
            D = Deck(k[0]) if k else None
            ok = False
            if D:
                cell, pouch = D.box("Cathode", "Anode", "_CC", "Separator"), D.box("Pouch")
                inside = all(pouch[a][0] <= cell[a][0] and pouch[a][1] >= cell[a][1] for a in (0, 2))
                P = [D.at[n] for n in D.nodes("Pouch")]
                flat = [p[2] for p in P if all(pouch[a][0] + 6 < p[a] < pouch[a][1] - 6 for a in (0, 1))]
                ok = inside and abs(pouch[2][0] + pouch[2][1]) < 1e-3 and {round(z, 3) for z in flat} == {round(pouch[2][0], 3), round(pouch[2][1], 3)}
            words = [l for l in out.splitlines() if "[WARN]" in l and "r_fillet" in l]
            check("★%d 바퀴%s — 파우치가 셀을 위아래 같은 거리로 감싼다 · %s" % (winds, "(나선)" if extra == "wound_flat" else "(r_fillet 0.5)" if extra else "", "[WARN] 한 줄" if said else "말이 없다"),
                  rc == 0 and ok and len(words) == (1 if said else 0), (rc, D and (D.box("Pouch"), D.box("Cathode", "Anode")), words))

        print("[I-6] assemble")
        with open(os.path.join(d, "host.k"), "w", newline="\n") as f:
            f.write(HOST + "*END\n")
        for kind in ("적층", "권취"):
            build(binary, d, "mode: side\n" + KINDS[kind], "cfg")
            with open(os.path.join(d, "a.yaml"), "w", newline="\n") as f:
                f.write("base_model: host.k\noutput: asm\noperations:\n  - type: battery\n    config: cfg.yaml\n    use_include: false\n")
            rc, out = run(binary, d, "assemble", "a.yaml")
            D = Deck(os.path.join(d, "asm.k")) if rc == 0 and os.path.exists(os.path.join(d, "asm.k")) else None
            spc, dof, push, full = D.held() if D else ([], [], [], False)
            check("★%s — 얹은 덱의 압입자도 +X 면에서 0.1 mm · X 만 풀린다" % kind, D and abs(D.gap("side") - 0.1) < 2e-3 and spc == [[0, 1, 1, 1, 1, 1]] and dof == [1] and full,
                  (rc, D and D.gap("side"), spc, dof, out[-300:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)

    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), N[0]))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % N[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
