#!/usr/bin/env python3
# battery 설정에 준 파우치 E · 집전체 두께가 초기 응력과 섞은 집전체에 닿는지, 파우치 초기 응력이 그 면 안에 있는지 재는 회귀 시험
"""**battery 가 준 값을 쓰는가** (2026-12-26).

왜 이 시험이 있나 — `pouch_expand_ratio` 의 초기 응력은 준 `materials.pouch.E` 를 보지 않고 70000 을 썼고, 모든 면에 전역 XX = YY 로 적어(Vol_I 28-98 — 이 카드의 응력은
전역 좌표다) 옆면에서는 면 밖 응력이 되었다. `merge_cc` 의 섞은 집전체는 준 집전체 두께와 상관없이 구리 0.4 · 알루미늄 0.6 이었다.

무엇을 보나
  G-1 ★파우치 셸마다(윗면 · 아랫면 · 옆면 · 둥근 모서리) 초기 응력이 σ(I - n n) — 법선 방향이 0 이고 면 안의 두 축이 σ 다 · 두께 점 다섯이 같다
  G-2 ★σ = 파우치 재질의 E × 비율 — 덱의 파우치 재질 카드에 적힌 E 와 같다(주지 않으면 69000)
  G-3 ★merge_cc — 구리의 몫이 cu_cc / (cu_cc + al_cc) 다 · 섞은 층의 넓이당 무게가 두 포일의 합과 같다 · 기본 두께를 그대로 적은 덱은 적지 않은 덱과 바이트가 같다
  G-4 ★쓰는 덱이 없는 값 — 권취의 pouch_expand_ratio · merge_cc 와 어느 꼴이든 pouch_gap 은 [WARN] 한 줄로 말한다(단독 · assemble) · 쓰는 덱이 있으면 말이 없다

usage: test_battery_given_values.py <KooRemapper 바이너리>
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
CELL = "output: o\nmodel_type: stacked\ntier: -1\n"


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-118s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-500:]))


def cells(line, w=10):
    return [line[i:i + w].strip() for i in range(0, len(line.rstrip()), w)]


def material(text, title):
    """그 제목의 재질 카드 첫 장 — (RO, 나머지 칸들)"""
    r = [cells(d[1]) for k, d in cards(text) if k.startswith("*MAT_") and k.endswith("_TITLE") and d[0].strip() == title]
    return [float(x) for x in r[0][1:]] if len(r) == 1 else None


def pouch(text):
    """파우치 셸마다 (법선, 두께 점마다의 (T, 응력 3x3, EPS))"""
    C = cards(text)
    pos = {int(l[:8]): tuple(float(l[a:a + 16]) for a in (8, 24, 40)) for k, d in C if k == "*NODE" for l in d}
    names = {int(d[1][:10]) for k, d in C if k == "*PART" and "Pouch" in d[0]}
    shell = {int(l[:8]): [int(l[a:a + 8]) for a in (16, 24, 32, 40)] for k, d in C if k == "*ELEMENT_SHELL" for l in d if int(l[8:16]) in names}
    out = {}
    for k, d in C:
        if k != "*INITIAL_STRESS_SHELL":
            continue
        a, b, c, e = (pos[n] for n in shell[int(d[0][:10])])
        u, v = [c[i] - a[i] for i in range(3)], [e[i] - b[i] for i in range(3)]
        n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
        s = sum(x * x for x in n) ** .5
        pts = []
        for l in d[1:]:
            t, xx, yy, zz, xy, yz, zx, eps = (float(x) for x in cells(l))
            pts.append((t, [[xx, xy, zx], [xy, yy, yz], [zx, yz, zz]], eps))
        out[int(d[0][:10])] = ([x / s for x in n], pts)
    return shell, out


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b, d = os.path.abspath(sys.argv[1]), tempfile.mkdtemp(prefix="bgv_")
    try:
        def go(keys):
            for f in os.listdir(d):
                os.remove(os.path.join(d, f))
            with open(os.path.join(d, "c.yaml"), "w") as f:
                f.write(CELL + keys)
            r = subprocess.run([b, "battery", "c.yaml"], cwd=d, capture_output=True, text=True, timeout=300)
            k = [open(os.path.join(d, f), errors="replace").read() for f in sorted(os.listdir(d)) if f.endswith(".k")]
            return r.returncode, k[0] if len(k) == 1 else "", r.stdout + r.stderr

        print("[G-1 · G-2 파우치 초기 응력]")
        ONE = "geometry:\n  n_unit_cells: 1\n"
        for name, keys, E in (("E 를 주지 않음", "", 69000.0), ("E 50000", "materials:\n  pouch:\n    E: 50000\n", 50000.0), ("E 3500", "materials:\n  pouch:\n    E: 3500\n", 3500.0),
                              ("둥근 뚜껑(dome_cap)", "pouch:\n  dome_cap: true\n", 69000.0)):
            rc, t, out = go(ONE + "pouch_expand_ratio: 0.002\n" + keys)
            shell, got = pouch(t)
            sig = E * .002
            m = material(t, "Al_Pouch_Laminate")
            check("G-2 ★%s — 파우치 재질의 E 가 %g" % (name, E), rc == 0 and m and abs(m[1] - E) < 1e-6 * E, (rc, m, out[-200:]))
            bad, kinds = [], {"위 · 아래": 0, "옆": 0, "모서리": 0}
            for eid, (n, pts) in got.items():
                kinds["위 · 아래" if abs(n[2]) > .9999 else "옆" if max(abs(n[0]), abs(n[1])) > .9999 else "모서리"] += 1
                want = [[sig * ((i == j) - n[i] * n[j]) for j in range(3)] for i in range(3)]
                if [p[0] for p in pts] != [-1, -.5, 0, .5, 1] or any(p[2] for p in pts) or any(abs(p[1][i][j] - want[i][j]) > 2e-3 * sig for p in pts for i in range(3) for j in range(3)):
                    bad.append((eid, n, pts[0]))
            check("G-1 ★%s — 파우치 셸 %d 개 모두 면 안의 두 축 인장 %g%s" % (name, len(got), sig, " · ".join([""] + ["%s %d" % x for x in kinds.items()])),
                  rc == 0 and set(got) == set(shell) and all(kinds.values()) and not bad, (rc, len(got), len(shell), kinds, len(bad), bad[:1], out[-200:]))

        print("[G-3 섞은 집전체]")
        TWO = "geometry:\n  n_unit_cells: 2\nmerge_cc: true\n"
        rc, t0, out = go(TWO)
        rc2, t, out2 = go(TWO + "layer_thickness:\n  cu_cc: 0.008\n  al_cc: 0.012\n")
        check("G-3 기본 두께를 그대로 적은 덱 — 바이트가 같다", rc == rc2 == 0 and t0 and t == t0 and "모르는 키" not in out2, (rc, rc2, out2[-300:]))
        for cu, al in ((.010, .010), (.006, .014), (.004, .016), (.012, .008), (.0, .02)):
            rc, t, out = go(TWO + "layer_thickness:\n  cu_cc: %g\n  al_cc: %g\n" % (cu, al))
            f = cu / (cu + al)
            c, a, mix = material(t, "Cu_Foil"), material(t, "Al1050"), material(t, "CuAl_CC_Composite")
            ok = rc == 0 and c and a and mix
            check("G-3 ★cu_cc %g · al_cc %g — 구리의 몫 %.2g 로 섞고(E %g) 넓이당 무게가 두 포일의 합이다" % (cu, al, f, f * 110000 + (1 - f) * 69000),
                  ok and abs(mix[2] / (f * c[2] + (1 - f) * a[2]) - 1) < 1e-3 and abs(mix[0] * (cu + al) / (c[0] * cu + a[0] * al) - 1) < 1e-3 and abs(mix[1] / (mix[2] / 2 / (1 + mix[3])) - 1) < 1e-3, (rc, c, a, mix, out[-200:]))

        print("[G-4 쓰는 덱이 없는 값]")
        def given(kind, keys, cmd="battery", n=1):
            """(rc, 덱 글, 그 값들에 대한 [WARN] 줄)"""
            for f in os.listdir(d):
                os.remove(os.path.join(d, f))
            small = "wound:\n  n_winds: 2\n" if kind == "wound" else "geometry:\n  n_unit_cells: %d\n" % n
            for f, t in (("c.yaml", "output: o\ntier: -1\nmodel_type: %s\n" % kind + small + keys), ("h.k", HOST + "*END\n"), ("a.yaml", "base_model: h.k\noutput: m.k\noperations:\n  - type: battery\n    config: c.yaml\n")):
                open(os.path.join(d, f), "w").write(t)
            r = subprocess.run([b, cmd, "c.yaml" if cmd == "battery" else "a.yaml"], cwd=d, capture_output=True, text=True, timeout=300)
            text = "".join(open(os.path.join(d, f), errors="replace").read() for f in sorted(os.listdir(d)) if f.endswith(".k") and f != "h.k")
            return r.returncode, text, [l.strip() for l in (r.stdout + r.stderr).splitlines() if "[WARN]" in l and ("쓰이지 않는다" in l or "덱에서만 쓰인다" in l)]

        plain = {k: given(k, "") for k in ("wound", "stacked")}
        for kind, key, word in (("wound", "pouch_expand_ratio: 0.002\n", "pouch_expand_ratio"), ("wound", "merge_cc: true\n", "merge_cc"), ("wound", "pouch_gap: 0.5\n", "pouch_gap"), ("stacked", "pouch_gap: 0.5\n", "pouch_gap")):
            for cmd in ("battery", "assemble"):
                rc, t, w = given(kind, key, cmd)
                whole = cmd == "battery"
                check("G-4 ★%s · %s · %s — [WARN] 한 줄%s" % (cmd, kind, key.strip(), " · 덱은 바이트까지 그대로" if whole else ""), rc == 0 and (not whole or t == plain[kind][1]) and len(w) == 1 and "[battery] %s " % word in w[0], (rc, w))
        check("G-4 안 준 값에는 말이 없다(두 꼴)", all(plain[k][0] == 0 and not plain[k][2] for k in plain), [plain[k][2] for k in plain])
        rc, t, w = given("stacked", "pouch_expand_ratio: 0.002\nmerge_cc: true\n", n=2)
        check("G-4 적층의 두 값에는 말이 없다 — 덱에 쓰인다", rc == 0 and not w and "*INITIAL_STRESS_SHELL" in t and "CuAl" in t, (rc, w))
        rc, t, w = given("stacked", "merge_cc: true\n")
        check("G-4 ★단위셀 하나의 merge_cc — 합칠 집전체가 없다고 말한다 · 섞은 재질 카드도 없다(2026-12-28)", rc == 0 and len(w) == 1 and "merge_cc 는 " in w[0] and "CuAl" not in t and t == plain["stacked"][1], (rc, w))
        rc, t, w = given("wound", "merge_cc: false\npouch_expand_ratio: 0\n")
        check("G-4 끈 값에는 말이 없다", rc == 0 and not w and t == plain["wound"][1], (rc, w))
        for types, want in (("[wound, stacked]", 0), ("[wound]", 1)):
            rc, t, w = given("stacked", "merge_cc: true\nbatch:\n  model_types: %s\n" % types, n=2)
            check("G-4 %sbatch.model_types: %s — %s" % ("★" if want else "", types, "권취뿐이라 말한다" if want else "적층 덱에 쓰이므로 말이 없다"), rc == 0 and len(w) == want, (rc, w))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%s — %d 항" % ("ALL PASS" if not FAILS else "FAIL %d" % len(FAILS), N[0]))
    for f in FAILS:
        print("  - " + f.replace("\n", " ⏎ "))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
