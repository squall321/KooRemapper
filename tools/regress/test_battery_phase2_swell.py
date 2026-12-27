#!/usr/bin/env python3
# battery phase 2 가 해석의 앞 절반에 온도로 부풀고 뒤 절반에 압입하는지 재는 회귀 시험
"""**battery `phase: 2` 의 부풂과 압입** (2026-12-24 · 사용자 결정 「권하는 대로」).

왜 이 시험이 있나 — dynain 을 받지 않는 phase 2 덱의 부풂은 *INITIAL_STRAIN_* 뿐이었고, LS-DYNA 는 그 카드를 후처리에만 쓴다(Vol_I 28-73).
이제 해석의 앞 절반에 온도로 부풀리고 뒤 절반에 압입한다. 하중 곡선은 끝점 뒤에서 0 이다(Vol_I 17-100 비고 5).

무엇을 보나 — 적층 · 권취
  P-1 ★dent · side — 온도가 앞 절반에 0 → 1 · 압입자는 앞 절반 내내 제자리 · 뒤 절반에 displacement 까지 · ENDTIM 그대로 · 열 해석 없음 · 초기 변형률 카드 없음
      ramp_time 이 뒤 절반에 들어가면 그대로 지키고 말이 없다 · 길면 뒤 절반에 맞춰 줄이고 [WARN] 이 몇 배 빨라지는지 말한다 · 남는 시간이 조금이라도 있으면 유지한다
  P-2 ★전극 꼴(두께 셸 · 솔리드 · 셸 · 나선 권취)마다 팽창 카드가 요소 있는 양극 · 음극 파트를 빠짐없이 가리키고 계수가 팽창률 × SOC 다
  P-3 bare — 온도와 외압이 함께 앞 절반에 오른다 · swell — phase 1 의 swell 과 같다 · 압입자를 짓지 않는 dent — 부풀기만 하고 말이 없다
  P-4 ★그대로인 것 — phase 1 dent · use_dynain 인 phase 2 · swelling.enabled: false 인 phase 2 는 0 초부터 누르고 온도 하중이 없다
  P-5 ★termination_time 0 · 음수는 rc 1 · 덱 없음 · 까닭 — 온도로 부풀리지 않는 덱은 전처럼 받는다
  P-6 ★batch phases [1, 2] · 사슬 아님 — 뒤 판이 스스로 부풀고 누른다 · 지은 덱은 info --strict rc 0
  P-7 ★assemble — 번호가 겹쳐도 얹힌다(예전엔 두께 셸 변형률 카드를 몰라 rc 1) · 기존 덱의 ENDTIM 이 짧으면 부풂이나 압입이 어디서 멈추는지 [WARN]
  P-8 ★assemble — 기존 덱이 열 해석을 켰으면 [WARN] · 종류가 다른 온도 하중은 함께 쓸 수 없다고 말한다 · ENDTIM 이 더 길면 말이 없다(압입자가 누른 자리에 남는다)
  P-9 ★유지 점은 덱에 적힌 ENDTIM 을 넘는다(ENDTIM 칸은 다섯 자리라 적은 시간보다 클 수 있다) · ramp_time 이 0 이하거나 너무 짧으면 rc 1

usage: test_battery_phase2_swell.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_battery_swell_ramp import cards, ramped, solution, thermal, value  # noqa: E402

FAILS, N = [], [0]
GEO = {"stacked": "geometry:\n  n_unit_cells: 2\n", "wound": "wound:\n  n_winds: 2\n", "spiral": "wound:\n  n_winds: 2\n  flat: false\n"}
HOST = "*KEYWORD\n*NODE\n" + "".join("%8d%16.6f%16.6f%16.6f\n" % (i + 1, 500 + x, y, z) for i, (x, y, z) in enumerate(((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)))) + \
    "*ELEMENT_SOLID\n" + "%8d%8d" % (1, 1) + "".join("%8d" % i for i in range(1, 9)) + "\n*PART\nbox\n%10d%10d%10d\n*SECTION_SOLID\n%10d%10d\n*MAT_ELASTIC\n%10d%10s%10s%10s\n" % (1, 1, 1, 1, 1, 1, "1.0E-9", "1000.0", "0.3") + \
    "*DEFINE_CURVE\n%10d\n%20s%20s\n%20s%20s\n*DEFINE_CURVE\n%10d\n%20s%20s\n%20s%20s\n" % (9901, "0.0", "7.0", "1.0", "7.0", 9904, "0.0", "7.0", "1.0", "7.0")


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-118s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-600:]))


def press(text):
    """압입자 처방 운동의 곡선 점 — 처방 운동이 없으면 None"""
    C = cards(text)
    m = [d for k, d in C if k == "*BOUNDARY_PRESCRIBED_MOTION_SET"]
    if not m:
        return None
    lcid = int(m[0][0][30:40])
    return [[(float(p[:20]), float(p[20:40])) for p in d[2:]] for k, d in C if k == "*DEFINE_CURVE_TITLE" and int(d[1][:10]) == lcid][0]


def applied(text, mode):
    """온도 하중은 battery 의 모든 절점(세트 · 2026-12-26) · 1 배, 압입은 압입자 절점 세트를 누르는 방향으로 처음부터(BIRTH 0) 변위로(VAD 2), 전극 재질은 *MAT_ELASTIC"""
    C = cards(text)
    load = [d for k, d in C if k == "*LOAD_THERMAL_VARIABLE"]
    mot = [[f for f in (d[0][i:i + 10] for i in range(0, 80, 10))] for k, d in C if k == "*BOUNDARY_PRESCRIBED_MOTION_SET"]
    sets = {int(d[1][:10]): d for k, d in C if k == "*SET_NODE_LIST_TITLE"}
    warm = {int(l[i:i + 10]) for l in sets.get(int(load[0][0][:10]) if len(load) == 1 else 0, ["", ""])[2:] for i in range(0, len(l.rstrip()), 10)}
    part = {d[0].strip(): (int(d[1][:10]), int(d[1][20:30])) for k, d in C if k == "*PART"}
    held = {int(x) for l in sets.get(int(mot[0][0]), ["", ""])[2:] for x in (l[i:i + 10] for i in range(0, len(l.rstrip()), 10)) if x.strip() and int(x)} if mot else set()
    body = {int(x) for k, d in C if k == "*ELEMENT_SOLID" for l in d if int(l[8:16]) == part["Impactor"][0] for x in (l[i:i + 8] for i in range(16, 80, 8)) if x.strip()}
    mats = {int(d[k.endswith("_TITLE")][:10]): k for k, d in C if k.startswith("*MAT_") and not k.startswith("*MAT_ADD")}
    elec = {mats.get(m) for n, (_, m) in part.items() if "Cathode" in n or "Anode" in n}
    return (len(load) == 1 and [int(load[0][0][i:i + 10]) for i in (10, 20)] == [0, 0] and warm == {int(l[:8]) for k, d in C if k == "*NODE" for l in d} and [float(load[0][1][i:i + 10]) for i in (0, 10)] == [1, 0]
            and len(mot) == 1 and int(mot[0][1]) == {"dent": 3, "side": 1}[mode] and int(mot[0][2]) == 2 and float(mot[0][4]) == 1 and float(mot[0][7]) == 0
            and body and held == body and elec and all((k or "").startswith("*MAT_ELASTIC") for k in elec)), (load, mot, len(held), len(body), elec)


def endtim(text):
    return [float(d[0][:10]) for k, d in cards(text) if k == "*CONTROL_TERMINATION"]


def near(a, b):
    return abs(a - b) <= 1e-6 * max(1.0, abs(b))


def presses(p, t0, ramp, disp, end, keeps=True):
    """t0 까지 0 · ramp 동안 disp 로 · 그 뒤 end 까지 유지(keeps) — 시간은 늘 늘어난다"""
    return (bool(p) and all(b[0] > a[0] for a, b in zip(p, p[1:])) and p[0] == (0.0, 0.0)
            and all(near(value(p, t), v) for t, v in ((t0 / 2, 0), (t0, 0), (t0 + ramp / 2, disp / 2), (t0 + ramp, disp)))
            and (near(value(p, end), disp) if keeps else near(p[-1][0], t0 + ramp)))


def expansion(text):
    """팽창 카드의 {PID: MULT} 와 요소가 있는 양극 · 음극 파트의 {PID: "c" | "a"}"""
    C = cards(text)
    want = {}
    for k, d in C:
        if k == "*PART" and len(d) > 1 and ("Cathode" in d[0] or "Anode" in d[0]):
            want[int(d[1][:10])] = "c" if "Cathode" in d[0] else "a"
    used = {int(l[8:16]) for k, d in C if k in ("*ELEMENT_SHELL", "*ELEMENT_TSHELL", "*ELEMENT_SOLID") for l in d}
    return {int(d[0][:10]): float(d[0][20:30]) for k, d in C if k == "*MAT_ADD_THERMAL_EXPANSION"}, {p: v for p, v in want.items() if p in used}


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b, d = os.path.abspath(sys.argv[1]), tempfile.mkdtemp(prefix="bp2_")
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
            return "output: o\nmodel_type: %s\ntier: -1\n%s%s" % ("wound" if kind == "spiral" else kind, GEO[kind], keys)

        def one(kind, keys):
            rc, k, out = run(cfg(kind, keys))
            return rc, next(iter(k.values())) if len(k) == 1 else "", out

        def warned(out):
            return [l for l in out.split("\n") if "[WARN]" in l and "ramp_time" in l]

        print("[P-1 부풂 다음 압입]")
        for kind in ("stacked", "wound"):
            for mode in ("dent", "side"):
                for keys, T, ramp, keeps, times in (("", .005, .0025, True, "2 배"),
                                                    ("termination_time: 0.01\nramp_time: 0.002\n", .01, .002, True, None),
                                                    ("termination_time: 0.01\nramp_time: 0.005\n", .01, .005, True, None),
                                                    ("termination_time: 0.01\nramp_time: 0.0049\n", .01, .0049, True, None),
                                                    ("termination_time: 0.01\nramp_time: 0.004999999999\n", .01, .005, True, None),
                                                    ("termination_time: 0.01\nramp_time: 0.002\nhold: false\n", .01, .002, False, None),
                                                    ("termination_time: 0.01\nramp_time: 0.02\ndisplacement: -0.6\n", .01, .005, True, "4 배")):
                    rc, t, out = one(kind, "phase: 2\nmode: %s\n%s" % (mode, keys))
                    p, w = press(t), warned(out)
                    ok = (rc == 0 and ramped(thermal(t), T) and presses(p, T / 2, ramp, -.6 if "displacement" in keys else -1.1, T, keeps) and endtim(t) == [T]
                          and solution(t) == ([0], 0) and "*INITIAL_STRAIN_" not in t and len(w) == (times is not None) and (not w or times in w[0] and "termination_time" in w[0]))
                    if ok and not keys:
                        good, why = applied(t, mode)
                        check("P-1 ★%s · %s — 온도는 모든 절점에 · 압입은 압입자 절점에 · 전극은 탄성" % (kind, mode), good, why)
                    check("P-1 ★%s · %s · %s" % (kind, mode, " ".join(keys.split()) or "기본(압입 0.005 초 · 해석 0.005 초)"), ok, (rc, thermal(t), p, endtim(t), solution(t), w, out[-200:]))

        print("[P-2 팽창 카드]")
        for kind, keys in (("stacked", ""), ("stacked", "solid_electrode: true\n"), ("stacked", "all_shell: true\n"), ("stacked", "merge_cc: true\n"),
                           ("wound", ""), ("wound", "solid_electrode: true\n"), ("wound", "all_shell: true\n"), ("spiral", "")):
            rc, t, out = one(kind, "phase: 2\n%sswelling:\n  soc: 0.5\n  nmc_cte: 0.03\n  graphite_cte: 0.08\n" % keys)
            got, want = expansion(t)
            check("P-2 ★%s · %s— 요소 있는 전극 파트 %d 개 모두 · 계수 0.015 · 0.040" % (kind, keys.replace("\n", " "), len(want)),
                  rc == 0 and want and set(want.values()) == {"a", "c"} and got == {p: {"c": .015, "a": .04}[v] for p, v in want.items()}, (rc, got, want))

        print("[P-3 압입이 없는 mode]")
        for kind in ("stacked", "wound"):
            rc, t, out = one(kind, "phase: 2\nmode: bare\ndr_endtim: 0.0075\n")
            C = cards(t)
            pr = [[(float(p[:20]), float(p[20:40])) for p in d_[2:]] for k, d_ in C if k == "*DEFINE_CURVE_TITLE" and d_[0].startswith("External_Pressure")]
            check("P-3 ★%s · bare — 온도와 외압이 함께 앞 절반에 오른다" % kind, rc == 0 and ramped(thermal(t), .0075) and len(pr) == 1 and pr[0][:2] == [(0, 0), (.00375, 1)] and value(pr[0], .0075) == value(pr[0], .075) == 1 and solution(t) == ([0], 0) and not warned(out), (rc, thermal(t), pr, solution(t)))
            two = [one(kind, "phase: %d\nmode: swell\ndr_endtim: 0.0075\n" % q) for q in (1, 2)]
            check("P-3 ★%s · swell — phase 1 과 같은 온도 하중 · 팽창 카드" % kind, all(r[0] == 0 for r in two) and ramped(thermal(two[1][1]), .0075) and thermal(two[0][1]) == thermal(two[1][1])
                  and expansion(two[0][1])[0] == expansion(two[1][1])[0], [r[0] for r in two])
            for keys in ("no_impactor: true\n", "no_fixture: true\n"):
                rc, t, out = one(kind, "phase: 2\n" + keys)
                check("P-3 %s · dent · %s — 부풀기만 한다" % (kind, keys.strip()), rc == 0 and ramped(thermal(t), .005) and press(t) is None and not warned(out), (rc, thermal(t), press(t), warned(out)))

        print("[P-4 그대로인 것]")
        for kind in ("stacked", "wound"):
            for name, keys, sol in (("phase 1", "phase: 1\n", ([0], 0)), ("phase 2 · use_dynain", "phase: 2\nuse_dynain: true\ndynain_file: p.dynain\n", ([0], 0)),
                                    ("phase 2 · swelling.enabled: false", "phase: 2\nswelling:\n  enabled: false\n", ([0], 0))):
                rc, t, out = one(kind, keys)
                check("P-4 %s · %s — 0 초부터 0.005 초에 걸쳐 누른다 · 온도 하중 없음" % (kind, name), rc == 0 and thermal(t) is None and presses(press(t), 0, .005, -1.1, .05) and solution(t) == sol and not warned(out)
                      and "*MAT_ADD_THERMAL_EXPANSION" not in t and "*INITIAL_STRAIN_" not in t, (rc, press(t), solution(t), warned(out)))

        print("[P-5 termination_time]")
        for v in ("0", "-1"):
            rc, k, out = run(cfg("stacked", "phase: 2\ntermination_time: %s\n" % v))
            check("P-5 ★termination_time %s — rc 1 · 덱 없음 · 까닭" % v, rc == 1 and not k and any("[ERROR]" in l and "termination_time" in l for l in out.split("\n")), (rc, list(k), out[-300:]))
        for keys in ("phase: 1\n", "phase: 2\nuse_dynain: true\ndynain_file: p.dynain\n"):
            check("P-5 %s — 전처럼 받는다" % " ".join(keys.split()), one("stacked", keys + "termination_time: 0\n")[0] == 0)

        print("[P-6 batch]")
        for kind in ("stacked", "wound"):
            rc, k, out = run(cfg(kind, "mode: dent\ntermination_time: 0.01\nbatch:\n  phases: [1, 2]\n  phase_modes: [swell, dent]\n"))
            t = [k[f] for f in sorted(k)]
            check("P-6 ★%s · [swell, dent] · 사슬 아님 — 뒤 판이 스스로 부풀고 뒤 절반에 누른다" % kind, rc == 0 and len(t) == 2 and ramped(thermal(t[0]), 100) and ramped(thermal(t[1]), .01) and presses(press(t[1]), .005, .005, -1.1, .01), (rc, len(t), out[-300:]))
            bad = [f for f in sorted(k) if subprocess.run([b, "info", "--strict", f], cwd=d, capture_output=True, timeout=300).returncode]
            check("P-6 %s · 두 덱의 info --strict 가 rc 0" % kind, rc == 0 and not bad, bad)

        print("[P-7 assemble]")
        for kind in ("stacked", "wound"):
            for inc in ("false", "true"):
                def asm(end=None, keys="phase: 2\ntermination_time: 0.01\nramp_time: 0.004\n"):
                    h = HOST + ("" if end is None else "*CONTROL_TERMINATION\n%10s\n" % end) + "*END\n"
                    rc, k, out = run(cfg(kind, keys), "assemble", [("h.k", h), ("a.yaml", "base_model: h.k\noutput: m.k\noperations:\n  - type: battery\n    config: c.yaml\n    use_include: %s\n" % inc)])
                    return rc, k.get("m.k" if inc == "false" else "o_tier-1_phase2.k", ""), [l for l in out.split("\n") if "[WARN] [battery]" in l and "ENDTIM" in l], out
                rc, t, w, out = asm()
                check("P-7 ★%s · use_include: %s — 겹치는 번호를 옮겨 얹고 두 하중이 제 곡선을 가리킨다" % (kind, inc), rc == 0 and ramped(thermal(t), .01) and presses(press(t), .005, .004, -1.1, .01) and not w, (rc, thermal(t), press(t), w, out[-300:]))
            for end, want in ((.01, []), (.009, []), (.007, ["압입", "0.5 배"]), (.005, ["압입", "0 배"]), (.0025, ["부풂", "0.5 배"])):
                rc, t, w, out = asm(end)
                check("P-7 ★%s · 기존 덱의 ENDTIM %g — %s" % (kind, end, " ".join(want) or "말이 없다"), rc == 0 and len(w) == bool(want) and all(x in w[0] for x in want + ["termination_time"] if want), (rc, w))
            check("P-7 %s · phase 1 — 압입(0.005 초)이 들어가면 말이 없다" % kind, asm(.005, "phase: 1\n")[2] == [])
            w = asm(.0025, "phase: 1\n")[2]
            check("P-7 ★%s · phase 1 — 압입이 0.5 배에서 멈춘다고 말한다" % kind, len(w) == 1 and all(x in w[0] for x in ("압입", "0.5 배", "ramp_time")), w)

        print("[P-8 assemble — 긴 ENDTIM · 열 해석]")
        TH = "*CONTROL_SOLUTION\n%10d\n"

        def asm8(host, batts):
            files = [("h.k", HOST + host + "*END\n")] + [("b%d.yaml" % i, cfg("stacked", k).replace("output: o\n", "output: o%d\n" % i)) for i, k in enumerate(batts)]
            ops = "".join("  - type: battery\n    config: b%d.yaml\n    use_include: false\n" % i for i in range(len(batts)))
            rc, k, out = run("", "assemble", files + [("a.yaml", "base_model: h.k\noutput: m.k\noperations:\n" + ops)])
            return rc, [l for l in out.split("\n") if "[WARN] [battery]" in l and "ground_plate.gap" not in l]   # 바닥판의 틈은 test_battery_supports 가 본다
        P2, OFF, P1 = "phase: 2\ntermination_time: 0.01\n", "phase: 2\ntermination_time: 0.01\nswelling:\n  enabled: false\n", "phase: 1\n"
        END = "*CONTROL_TERMINATION\n%10s\n"
        for name, host, batts, want in (
                ("ENDTIM 0.02 · phase 2", END % .02, [P2], []), ("ENDTIM 0.02 · phase 1", END % .02, [P1], []),   # 압입 곡선이 끝값을 붙든다(2026-12-26)
                ("ENDTIM 0.01 · phase 2", END % .01, [P2], []), ("ENDTIM 0.02 · phase 2 · hold: false", END % .02, [P2 + "hold: false\n"], []),
                ("ENDTIM 0.02 · phase 2 · no_impactor", END % .02, [P2 + "no_impactor: true\n"], []),
                ("SOLN 2 인 기존 덱", TH % 2, [P2], [("*CONTROL_SOLUTION", "열 해석", "33-151")]), ("SOLN 0 인 기존 덱", TH % 0, [P2], []), ("SOLN 2 인 기존 덱 · phase 1", TH % 2, [P1], []),
                ("부풂을 끈 battery 가 앞", "", [OFF, P2], []), ("부풂을 끈 battery 가 뒤", "", [P2, OFF], []),   # 2026-12-24 부터 그 판도 열 해석을 켜지 않는다
                ("*LOAD_THERMAL_CONSTANT 가 있는 기존 덱", "*LOAD_THERMAL_CONSTANT\n%10d\n%10s\n" % (0, "25.0"), [P2], [("*LOAD_THERMAL_CONSTANT", "종류", "33-151")]),
                ("*LOAD_THERMAL_VARIABLE 이 있는 기존 덱", "*LOAD_THERMAL_VARIABLE\n%10d\n%10s%10s%10d\n" % (0, "1.0", "0.0", 9904), [P2], [("*LOAD_THERMAL_VARIABLE", "겹친")])):
            rc, w = asm8(host, batts)
            check("P-8 ★%s — %s" % (name, "[WARN] 한 줄" if want else "말이 없다"), rc == 0 and len(w) == len(want) and all(x in l for l, ws in zip(w, want) for x in ws), (rc, w))

        print("[P-9 유지 점 · ramp_time]")
        for T, ramp in ((.01, .00499995), (.00333336, .005), (.0123456, .006), (.0123454, .006), (.0123456, .0061728), (.005, .0025), (7.77777e-5, 1e-5)):
            rc, t, out = one("stacked", "phase: 2\ntermination_time: %.10g\nramp_time: %.10g\n" % (T, ramp))
            p = press(t) or [(0, 0)]
            check("P-9 ★termination_time %.10g · ramp_time %.10g — 곡선이 ENDTIM 까지 displacement 를 붙든다" % (T, ramp),
                  rc == 0 and all(b_[0] > a_[0] for a_, b_ in zip(p, p[1:])) and p[-1][0] >= endtim(t)[0] and p[-1][1] == -1.1, (rc, p, endtim(t)))
        for v in ("0", "-0.001", "1e-10"):
            rc, k, out = run(cfg("stacked", "phase: 2\ntermination_time: 0.01\nramp_time: %s\n" % v))
            check("P-9 ★ramp_time %s — rc 1 · 덱 없음 · 까닭" % v, rc == 1 and not k and any("[ERROR]" in l and "ramp_time" in l for l in out.split("\n")), (rc, list(k), out[-300:]))
        for keys in ("mode: bare\n", "no_impactor: true\n"):
            check("P-9 %s · ramp_time 0 — 압입이 없어 받는다" % keys.strip(), one("stacked", "phase: 2\nramp_time: 0\n" + keys)[0] == 0)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%s — %d 항" % ("ALL PASS" if not FAILS else "FAIL %d" % len(FAILS), N[0]))
    for f in FAILS:
        print("  - " + f.replace("\n", " ⏎ "))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
