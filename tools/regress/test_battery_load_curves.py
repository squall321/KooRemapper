#!/usr/bin/env python3
# battery 의 압입 · 외압 곡선이 해석이 끝날 때까지(그 뒤로도) 값을 붙드는지, 시간이 늘지 않는 곡선을 내지 않는지 재는 회귀 시험
"""**battery 의 하중 곡선** (2026-12-26).

왜 이 시험이 있나 — 하중 곡선은 끝점 뒤에서 0 이다(Vol_I 17-100 비고 5). `phase: 1` 의 압입은 누른 뒤 남는 시간이 10 % 이하면 유지 점을 적지 않아 `hold: true` 인데도
압입자가 처음 자리로 돌아갔고, `mode: bare` 의 외압은 `dr_endtim` 에서 끝나 해석을 늘리면 사라졌다. `ramp_time` · `dr_endtim` 이 0 이하면 시간이 늘지 않는 곡선을
종료 코드 0 으로 냈다.

무엇을 보나 — 적층 · 권취
  C-1 ★dent · side × termination_time 다섯(압입이 끝나는 바로 그때 · 그 뒤 4 % · 10 % · 20 % · 네 배) — 누른 자리를 끝까지, 열 배 뒤까지 붙든다 · use_dynain 인 phase 2 도
  C-2 hold: false — 곡선이 압입이 끝나는 때에 끝난다(그 뒤로 0 — 압입자가 돌아간다)
  C-3 ★bare — 외압이 앞 절반에 오르고 열 배 뒤까지 그대로다
  C-4 ★압입자를 짓는 덱의 ramp_time 0 · 음수는 rc 1 · 덱 없음 · 까닭 — 압입자가 없는 덱은 받는다
  C-5 ★bare 의 dr_endtim 0 · 음수는 rc 1 · 덱 없음 · 까닭
  C-6 ★assemble — 기존 덱의 ENDTIM 이 압입 곡선보다 길어도 누른 자리에 남고 말이 없다(인클루드 · 펼침)

usage: test_battery_load_curves.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_battery_phase2_swell import HOST, press  # noqa: E402
from test_battery_swell_ramp import BASE, cards, value  # noqa: E402

FAILS, N = [], [0]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-118s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-500:]))


def rises(p):
    """시간이 늘 늘어난다"""
    return bool(p) and all(b[0] > a[0] for a, b in zip(p, p[1:]))


def pressure(text):
    """외압 곡선의 점"""
    r = [[(float(p[:20]), float(p[20:40])) for p in d[2:]] for k, d in cards(text) if k == "*DEFINE_CURVE_TITLE" and d[0].startswith("External_Pressure")]
    return r[0] if len(r) == 1 else None


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b, d = os.path.abspath(sys.argv[1]), tempfile.mkdtemp(prefix="blc_")
    try:
        def run(body, op="battery", extra=()):
            for f in os.listdir(d):
                os.remove(os.path.join(d, f))
            for n, t in [("c.yaml", body), *extra]:
                with open(os.path.join(d, n), "w") as f:
                    f.write(t)
            r = subprocess.run([b, op, "a.yaml" if op == "assemble" else "c.yaml"], cwd=d, capture_output=True, text=True, timeout=300)
            return r.returncode, {f: open(os.path.join(d, f), errors="replace").read() for f in sorted(os.listdir(d)) if f.endswith(".k") and f != "h.k"}, r.stdout + r.stderr

        def cfg(kind, keys):
            return "output: o\nmodel_type: %s\n%s%s" % (kind, BASE[kind], keys)

        def one(kind, keys):
            rc, k, out = run(cfg(kind, keys))
            return rc, next(iter(k.values())) if len(k) == 1 else "", out

        def refused(kind, keys, word):
            rc, k, out = run(cfg(kind, keys))
            return rc == 1 and not k and any("[ERROR]" in l and word in l and "0 보다 커야" in l for l in out.split("\n")), (rc, list(k), out[-300:])

        for kind in BASE:
            print("[C-1 유지 · %s]" % kind)
            for mode in ("dent", "side"):
                for end in (.005, .0052, .0055, .006, .02):
                    rc, t, out = one(kind, "mode: %s\nramp_time: 0.005\ntermination_time: %g\n" % (mode, end))
                    p = press(t) if t else None
                    check("C-1 ★%s · %s · termination_time %g — 누른 자리를 끝까지 붙든다" % (kind, mode, end),
                          rc == 0 and rises(p) and p[:2] == [(0, 0), (.005, -1.1)] and value(p, end) == value(p, 10 * end) == -1.1, (rc, p, out[-200:]))
            rc, t, out = one(kind, "phase: 2\nuse_dynain: true\ndynain_file: p.dynain\nramp_time: 0.005\ntermination_time: 0.0052\n")
            check("C-1 ★%s · use_dynain 인 phase 2 도 같다" % kind, rc == 0 and rises(press(t)) and value(press(t), .0052) == value(press(t), .052) == -1.1, (rc, press(t)))

            print("[C-2 hold: false · C-3 외압 · %s]" % kind)
            for end in (.005, .02):
                rc, t, out = one(kind, "ramp_time: 0.005\ntermination_time: %g\nhold: false\n" % end)
                check("C-2 %s · termination_time %g — 압입이 끝나는 때에 곡선이 끝난다" % (kind, end), rc == 0 and press(t) == [(0, 0), (.005, -1.1)], (rc, press(t)))
            for keys, end in (("", 100.0), ("dr_endtim: 0.0075\n", .0075)):
                rc, t, out = one(kind, "mode: bare\n" + keys)
                p = pressure(t)
                check("C-3 ★%s · dr_endtim %g — 앞 절반에 오르고 끝난 뒤에도 그대로다" % (kind, end),
                      rc == 0 and rises(p) and p[0] == (0, 0) and abs(value(p, end / 4) - .5) < 1e-6 and all(value(p, x * end) == 1 for x in (.5, .75, 1, 1.5, 10)), (rc, p, out[-200:]))

            print("[C-4 · C-5 시간이 늘지 않는 설정 · %s]" % kind)
            for keys in ("mode: dent\n", "mode: side\n", "phase: 2\nuse_dynain: true\ndynain_file: p.dynain\n", "phase: 2\nswelling:\n  enabled: false\n"):
                for v in ("0", "-0.001"):
                    good, why = refused(kind, "ramp_time: %s\n%s" % (v, keys), "ramp_time")
                    check("C-4 ★%s · %s · ramp_time %s — rc 1 · 덱 없음 · 까닭" % (kind, " ".join(keys.split()), v), good, why)
            for keys in ("mode: bare\n", "mode: swell\n", "no_impactor: true\n"):
                check("C-4 %s · %s · ramp_time 0 — 압입이 없어 받는다" % (kind, keys.strip()), one(kind, "ramp_time: 0\n" + keys)[0] == 0)
            for v in ("0", "-1"):
                good, why = refused(kind, "mode: bare\ndr_endtim: %s\n" % v, "dr_endtim")
                check("C-5 ★%s · bare · dr_endtim %s — rc 1 · 덱 없음 · 까닭" % (kind, v), good, why)

            print("[C-6 assemble · %s]" % kind)
            for keys in ("phase: 1\n", "phase: 2\ntermination_time: 0.01\n"):
                for inc in ("true", "false"):
                    rc, k, out = run(cfg(kind, keys), "assemble", [("h.k", HOST + "*CONTROL_TERMINATION\n%10s\n*END\n" % .02),
                                                                   ("a.yaml", "base_model: h.k\noutput: m.k\noperations:\n  - type: battery\n    config: c.yaml\n    use_include: %s\n" % inc)])
                    p = press("".join(t for f, t in k.items() if "*BOUNDARY_PRESCRIBED_MOTION_SET" in t) or "")
                    check("C-6 ★%s · %s · use_include: %s — ENDTIM 0.02 까지 누른 자리에 남고 말이 없다" % (kind, " ".join(keys.split()), inc),
                          rc == 0 and rises(p) and value(p, .02) == -1.1 and not [l for l in out.split("\n") if "[WARN] [battery]" in l and "ENDTIM" in l], (rc, p, out[-300:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%s — %d 항" % ("ALL PASS" if not FAILS else "FAIL %d" % len(FAILS), N[0]))
    for f in FAILS:
        print("  - " + f.replace("\n", " ⏎ "))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
