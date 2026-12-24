#!/usr/bin/env python3
# battery mode: swell 의 온도가 해석 시간의 앞 절반에 0 에서 1 로 오르고 그 뒤로 1 을 지키는지, 이미 부푼 사슬은 다시 올리지 않는지 재는 회귀 시험
"""**battery mode: swell 의 온도 곡선** (2026-12-24 · 사용자 결정 「권하는 대로」).

왜 이 시험이 있나 — `*LOAD_THERMAL_VARIABLE` 의 기준 온도는 TB + TS · f(0) 이고 열 변형률은 온도가 바뀐 만큼만 생긴다(Vol_I 33-169 · Vol_II 2-140).
예전 곡선은 처음부터 1 이라 바뀌는 온도가 없었다. 하중 곡선은 범위 밖에서 0 이다(Vol_I 17-100) — 끝점이 해석 끝보다 멀어야 부푼 채로 남는다.

무엇을 보나
  R-1 ★적층 · 권취 × dr_endtim 셋(기본 100 · 0.0075 · 5e-4) — f(0) = 0 · f(T/4) = 0.5 · f(T/2) = f(T) = f(10 T) = 1 · 하중 카드가 그 곡선 · TS 1 · TB 0
  R-2 ★사슬(use_dynain · phases [1, 2]) — [swell, dent] 의 dent 판엔 온도 하중이 없다 · [swell, swell] · 맨 위 mode: swell 의 뒤 판은 1 로 붙든다(다시 올리면
      두 번 부푼다) · [dent, swell] 의 뒤 판은 올린다 · 판마다 tier · 종류가 바뀌면 처음부터 다시 센다
  R-3 사슬이 아닌 phase 2 는 전처럼 초기 변형률뿐 · swelling.enabled: false 면 온도 하중이 없다 · 앞 판을 끄면 붙들 것도 없다(두 판 다 없음)
  R-4 ★dr_endtim 0 · 음수는 rc 1 · 덱 없음 · 까닭을 말한다 — bare 는 이 검사를 받지 않는다(전과 같다)
  R-5 assemble 의 battery — 번호가 옮겨져도 하중 카드가 그 곡선을 가리키고 모양이 같다

usage: test_battery_swell_ramp.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, N = [], [0]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-112s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-500:]))


def cards(text):
    """(키워드, 자료 줄들) — 주석은 뺀다"""
    out = []
    for l in text.split("\n"):
        if l.startswith("*"):
            out.append((l.split()[0], []))
        elif out and l.strip() and l[0] != "$":
            out[-1][1].append(l)
    return out


def value(pts, t):
    """하중 곡선의 값 — 범위 밖은 0(Vol_I 17-100)"""
    if t < pts[0][0] or t > pts[-1][0]:
        return 0.0
    for (a, u), (b, v) in zip(pts, pts[1:]):
        if a <= t <= b and b > a:
            return u + (v - u) * (t - a) / (b - a)
    return pts[-1][1]


def thermal(text):
    """온도 하중의 (곡선 점, TS, TB) — 하중이 없으면 None · 곡선이 없으면 점이 빈 목록"""
    C = cards(text)
    ld = [d for k, d in C if k == "*LOAD_THERMAL_VARIABLE"]
    if not ld:
        return None
    r = ld[0][1]
    lcid = int(r[20:30])
    pts = [[(float(p[:20]), float(p[20:40])) for p in d[2:]] for k, d in C if k == "*DEFINE_CURVE_TITLE" and int(d[1][:10]) == lcid]
    return (pts[0] if len(pts) == 1 else []), float(r[:10]), float(r[10:20])


def ramped(th, T):
    return (th is not None and th[1:] == (1.0, 0.0) and bool(th[0]) and all(b[0] > a[0] for a, b in zip(th[0], th[0][1:]))
            and all(abs(value(th[0], t) - v) < 1e-6 for t, v in ((0, 0), (T / 4, .5), (T / 2, 1), (T * .75, 1), (T, 1), (10 * T, 1))))


def held(th, T):
    return th is not None and th[1:] == (1.0, 0.0) and bool(th[0]) and all(value(th[0], t) == 1 for t in (0, T / 4, T / 2, T, 10 * T))


BASE = {"stacked": "tier: -1\ngeometry:\n  n_unit_cells: 1\n", "wound": "tier: -1\nwound:\n  n_winds: 2\n"}
T = 0.0075


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b, d = os.path.abspath(sys.argv[1]), tempfile.mkdtemp(prefix="bsr_")
    try:
        def run(body, op="battery", extra=()):
            for f in os.listdir(d):
                os.remove(os.path.join(d, f))
            for n, t in [("c.yaml", body), *extra]:
                with open(os.path.join(d, n), "w") as f:
                    f.write(t)
            r = subprocess.run([b, op, "a.yaml" if op == "assemble" else "c.yaml"], cwd=d, capture_output=True, text=True, timeout=300)
            return r.returncode, {f: open(os.path.join(d, f), errors="replace").read() for f in sorted(os.listdir(d)) if f.endswith(".k")}, r.stdout + r.stderr

        def one(kind, keys, t=T):
            return run("output: o\nmodel_type: %s\n%s%s%s" % (kind, BASE[kind], keys, "" if t is None else "dr_endtim: %s\n" % t))

        print("[R-1 온도 곡선]")
        for kind in BASE:
            for t, end in ((None, 100.0), (T, T), ("5.0e-4", 5e-4)):
                rc, k, out = one(kind, "mode: swell\n", t)
                th = thermal(next(iter(k.values()))) if len(k) == 1 else None
                check("R-1 ★%s · dr_endtim %s — 0 에서 1 까지 앞 절반에 오르고 끝까지 1 이다" % (kind, t or "기본(100)"), rc == 0 and ramped(th, end), (rc, th, out[-200:]))

        print("[R-2 사슬]")
        for kind in BASE:
            for keys, want in (("mode: dent\nuse_dynain: true\nbatch:\n  phases: [1, 2]\n  phase_modes: [swell, dent]\n", ("up", None)),
                               ("mode: dent\nuse_dynain: true\nbatch:\n  phases: [1, 2]\n  phase_modes: [swell, swell]\n", ("up", "hold")),
                               ("mode: swell\nuse_dynain: true\nbatch:\n  phases: [1, 2]\n", ("up", "hold")),
                               ("mode: dent\nuse_dynain: true\nbatch:\n  phases: [1, 2]\n  phase_modes: [dent, swell]\n", (None, "up"))):
                rc, k, out = one(kind, keys)
                th = [thermal(k[f]) for f in sorted(k)]
                ok = [(x is None) if w is None else (ramped(x, T) if w == "up" else held(x, T)) for x, w in zip(th, want)]
                check("R-2 ★%s · %s — %s" % (kind, keys.split("phase_modes: ")[-1].strip() if "phase_modes" in keys else "맨 위 mode: swell", want), rc == 0 and len(th) == 2 and all(ok), (rc, th, out[-200:]))
        rc, k, out = run("output: o\nmodel_type: stacked\n%smode: swell\nuse_dynain: true\ndr_endtim: %s\nbatch:\n  phases: [1, 2]\n  tiers: [-1, 0]\n  model_types: [stacked, wound]\n" % ("geometry:\n  n_unit_cells: 1\nwound:\n  n_winds: 2\n", T))
        bad = [f for f in k if not (held if "_phase2" in f else ramped)(thermal(k[f]), T)]
        check("R-2 ★종류 둘 · tier 둘 — 사슬마다 앞 판은 올리고 뒤 판은 붙든다(여덟 덱)", rc == 0 and len(k) == 8 and not bad, (rc, len(k), bad, out[-200:]))

        print("[R-3 온도 하중이 없는 덱]")
        for kind in BASE:
            rc, k, out = one(kind, "mode: swell\nphase: 2\n")
            t = "".join(k.values())
            check("R-3 %s · 사슬이 아닌 phase 2 — 초기 변형률뿐이다" % kind, rc == 0 and thermal(t) is None and "*INITIAL_STRAIN_" in t, (rc, out[-200:]))
            rc, k, out = one(kind, "mode: swell\nswelling:\n  enabled: false\n")
            check("R-3 %s · swelling.enabled: false — 온도 하중이 없다" % kind, rc == 0 and thermal("".join(k.values())) is None, (rc, out[-200:]))
        rc, k, out = one("stacked", "mode: swell\nuse_dynain: true\nswelling:\n  enabled: false\nbatch:\n  phases: [1, 2]\n")
        check("R-3 사슬에서 swelling.enabled: false — 두 판 다 없다", rc == 0 and [thermal(v) for v in k.values()] == [None, None], (rc, out[-200:]))

        print("[R-4 dr_endtim]")
        for v in ("0", "-1"):
            rc, k, out = one("stacked", "mode: swell\n", v)
            check("R-4 ★dr_endtim %s — rc 1 · 덱 없음 · 까닭" % v, rc == 1 and not k and "dr_endtim" in out and "[ERROR]" in out, (rc, list(k), out[-300:]))
        check("R-4 bare 는 이 검사를 받지 않는다", one("stacked", "mode: bare\n", "0")[0] == 0)

        print("[R-5 assemble]")
        host = "*KEYWORD\n*NODE\n" + "".join("%8d%16.6f%16.6f%16.6f\n" % (i + 1, 500 + x, y, z) for i, (x, y, z) in enumerate(((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)))) + \
            "*ELEMENT_SOLID\n" + "%8d%8d" % (1, 1) + "".join("%8d" % i for i in range(1, 9)) + "\n*PART\nbox\n%10d%10d%10d\n*SECTION_SOLID\n%10d%10d\n*MAT_ELASTIC\n%10d%10s%10s%10s\n" % (1, 1, 1, 1, 1, 1, "1.0E-9", "1000.0", "0.3") + \
            "*DEFINE_CURVE\n%10d\n%20s%20s\n%20s%20s\n*END\n" % (9904, "0.0", "7.0", "1.0", "7.0")
        rc, k, out = run("output: o\nmodel_type: stacked\n%smode: swell\ndr_endtim: %s\n" % (BASE["stacked"], T), "assemble",
                         [("h.k", host), ("a.yaml", "base_model: h.k\noutput: m.k\noperations:\n  - type: battery\n    config: c.yaml\n    use_include: false\n")])
        th = thermal(k.get("m.k", ""))
        check("R-5 ★기존 덱의 곡선 9904 와 겹쳐 번호가 옮겨져도 하중 카드가 제 곡선을 가리킨다", rc == 0 and ramped(th, T), (rc, th, out[-300:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%s — %d 항" % ("ALL PASS" if not FAILS else "FAIL %d" % len(FAILS), N[0]))
    for f in FAILS:
        print("  - " + f.replace("\n", " ⏎ "))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
