#!/usr/bin/env python3
# battery 의 온도 하중이 battery 의 절점 세트에만 걸리는지, 기존 덱의 온도 하중과 겹칠 때만 말하는지 재는 회귀 시험
"""**battery 의 온도 하중은 제 절점에만** (2026-12-26).

왜 이 시험이 있나 — 온도로 부풀리는 battery 의 온도(0 ~ 1)는 충전량이지 진짜 온도가 아니다. 예전엔 `*LOAD_THERMAL_VARIABLE` 의 NSID 가 0 이라(덱의 모든 절점 · Vol_I 33-168)
다른 덱에 얹으면 그 덱의 절점에도 걸렸고, 부푸는 battery 가 둘이거나 기존 덱에 온도 하중이 있으면 겹쳐 하나만 남기라고 했다.

무엇을 보나
  N-1 ★적층 · 권취 — 하중의 NSID 가 덱의 절점을 하나도 빠짐없이 든 세트다(battery 만 있는 덱의 온도장은 전과 같다) · 부풀리지 않는 덱엔 그 세트가 없다
  N-2 ★assemble(인클루드 · 펼침) — 세트 번호가 겹쳐 옮겨져도 하중이 제 세트를 가리키고 기존 덱의 절점은 들지 않는다 · 부푸는 battery 둘 — 세트가 서로 겹치지 않고 말이 없다
  N-3 ★기존 덱의 온도 하중 — 모든 절점(NSID 0 · 빈 칸)에 걸 때와 종류가 다를 때만 [WARN] · 제 절점 세트 · 절점 · 요소에 거는 같은 종류는 말이 없다(고정폭 · 쉼표 · LONG · 인클루드)
  N-4 지은 덱을 뒤 op 이 고쳐 새 절점이 생기면 그 절점도 세트에 든다(refine)

usage: test_battery_swell_nodes.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_battery_phase2_swell import HOST  # noqa: E402
from test_battery_swell_ramp import BASE, T, cards, ramped, thermal  # noqa: E402

FAILS, N = [], [0]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-118s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-500:]))


def cells(line, w=10):
    return [line[i:i + w].strip() for i in range(0, len(line.rstrip()), w)]


def nodes(text):
    return {int(l[:8]) for k, d in cards(text) if k == "*NODE" for l in d}


def loads(text):
    """온도 하중마다 (NSID, NSIDEX, BOXID)"""
    return [tuple(int(d[0][i:i + 10]) for i in (0, 10, 20)) for k, d in cards(text) if k == "*LOAD_THERMAL_VARIABLE"]


def members(text, sid):
    """그 번호의 절점 세트 — 하나가 아니면 None"""
    r = [{int(x) for l in d[2:] for x in cells(l) if x and int(x)} for k, d in cards(text) if k == "*SET_NODE_LIST_TITLE" and int(d[1][:10]) == sid]
    return r[0] if len(r) == 1 else None


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b, d = os.path.abspath(sys.argv[1]), tempfile.mkdtemp(prefix="bsn_")
    try:
        def run(args, files):
            for f in os.listdir(d):
                os.remove(os.path.join(d, f))
            for n, t in files.items():
                with open(os.path.join(d, n), "w") as f:
                    f.write(t)
            r = subprocess.run([b, *args], cwd=d, capture_output=True, text=True, timeout=300)
            return r.returncode, {f: open(os.path.join(d, f), errors="replace").read() for f in sorted(os.listdir(d)) if f.endswith(".k") and f not in files}, r.stdout + r.stderr

        def cfg(kind, keys, out="o"):
            return "output: %s\nmodel_type: %s\n%s%s" % (out, kind, BASE[kind], keys)

        SWELL = "mode: swell\ndr_endtim: %g\n" % T
        print("[N-1 battery 만 있는 덱]")
        for kind in BASE:
            for name, keys in (("swell", SWELL), ("phase 2 dent", "phase: 2\n"), ("phase 2 bare", "phase: 2\nmode: bare\n"), ("부푼 사슬의 뒤 판", SWELL + "use_dynain: true\nbatch:\n  phases: [1, 2]\n")):
                rc, k, out = run(["battery", "c.yaml"], {"c.yaml": cfg(kind, keys)})
                bad = []
                for f, t in k.items():
                    ld = loads(t)
                    if len(ld) != 1 or ld[0][0] <= 0 or ld[0][1:] != (0, 0) or members(t, ld[0][0]) != nodes(t):
                        bad.append((f, ld))
                check("N-1 ★%s · %s — 하중의 세트가 덱의 모든 절점이다" % (kind, name), rc == 0 and k and not bad, (rc, bad, out[-200:]))
            rc, k, out = run(["battery", "c.yaml"], {"c.yaml": cfg(kind, "mode: dent\n")})
            t = "".join(k.values())
            check("N-1 %s · phase 1 dent — 온도 하중도 그 세트도 없다" % kind, rc == 0 and not loads(t) and "Battery_All_Nodes" not in t, (rc, loads(t)))

        print("[N-2 assemble]")
        SET4 = "*SET_NODE_LIST\n%10d\n%10d%10d\n" % (4, 1, 2)
        for kind in BASE:
            for inc in ("false", "true"):
                rc, k, out = run(["assemble", "a.yaml"], {"h.k": HOST + SET4 + "*END\n", "c.yaml": cfg(kind, SWELL),
                                                          "a.yaml": "base_model: h.k\noutput: m.k\noperations:\n  - type: battery\n    config: c.yaml\n    use_include: %s\n" % inc})
                t = k.get("m.k" if inc == "false" else "o_tier-1_phase1.k", "")
                ld = loads(t)
                mine = nodes(t) - (set(range(1, 9)) if inc == "false" else set())
                check("N-2 ★%s · use_include: %s — 옮긴 세트를 가리키고 기존 덱의 절점 8 개는 들지 않는다" % (kind, inc),
                      rc == 0 and len(ld) == 1 and ld[0][0] != 4 and members(t, ld[0][0]) == mine and len(mine) > 100 and not mine & set(range(1, 9)) and ramped(thermal(t), T), (rc, ld, out[-300:]))
        rc, k, out = run(["assemble", "a.yaml"], {"h.k": HOST + "*END\n", "c.yaml": cfg("stacked", SWELL), "e.yaml": cfg("wound", SWELL, "p"),
                                                  "a.yaml": "base_model: h.k\noutput: m.k\noperations:\n  - type: battery\n    config: c.yaml\n    use_include: false\n  - type: battery\n    config: e.yaml\n    use_include: false\n"})
        t = k.get("m.k", "")
        s = [members(t, x[0]) or set() for x in loads(t)]
        check("N-2 ★부푸는 battery 둘 — 세트가 서로 겹치지 않고 합이 battery 의 모든 절점이다", rc == 0 and len(s) == 2 and all(s) and not s[0] & s[1] and s[0] | s[1] == nodes(t) - set(range(1, 9)), (rc, loads(t), [len(x) for x in s], out[-300:]))
        check("N-2 ★부푸는 battery 둘 — 겹친다는 말이 없다", rc == 0 and not [l for l in out.split("\n") if "[WARN]" in l and "온도 하중" in l], [l for l in out.split("\n") if "[WARN]" in l])

        print("[N-3 기존 덱의 온도 하중]")
        SET7 = "*SET_NODE_LIST\n%10d\n%10d%10d%10d%10d\n" % (7, 1, 2, 3, 4)
        one, two = (lambda n: "%10d%10d%10d\n" % (n, 0, 0)), "%10s%10s%10d\n" % ("1.0", "0.0", 9904)
        TV = "*LOAD_THERMAL_VARIABLE\n"
        hit, kinds = ("겹친", "NSID 0"), ("종류", "33-151")
        for name, card, want in (
                ("NSID 0", TV + one(0) + two, hit), ("NSID 칸이 빈 카드", TV + "%10s%10d\n" % ("", 0) + two, hit), ("첫 장이 빈 줄", TV + "\n" + two, hit),
                ("세트 7", TV + one(7) + two, None), ("세트 7 · 뒤에 빈 줄", TV + one(7) + two + "\n", None), ("한 블록에 세트 7 과 0", TV + one(7) + two + one(0) + two, hit), ("한 블록에 세트 7 둘", TV + one(7) + two + "$ 주석\n" + one(7) + two, None),
                ("쉼표 · 세트 7", TV + "7,0,0\n1.0,0.0,9904\n", None), ("쉼표 · 0", TV + "0,0,0\n1.0,0.0,9904\n", hit),
                ("LONG(+) · 세트 7", "*LOAD_THERMAL_VARIABLE+\n%20d\n%20s%20s%20d\n" % (7, "1.0", "0.0", 9904), None), ("LONG(+) · 0", "*LOAD_THERMAL_VARIABLE+\n%20d%20d\n%20s%20s%20d\n" % (0, 7, "1.0", "0.0", 9904), hit),
                ("절점마다(_NODE)", "*LOAD_THERMAL_VARIABLE_NODE\n%10d%10s%10s%10d\n" % (1, "1.0", "0.0", 9904), None),
                ("요소마다(_ELEMENT_SOLID)", "*LOAD_THERMAL_VARIABLE_ELEMENT_SOLID\n%10d%10s%10s%10d\n" % (1, "1.0", "0.0", 9904), None),
                ("*LOAD_THERMAL_CONSTANT", "*LOAD_THERMAL_CONSTANT\n%10d\n%10s\n" % (7, "25.0"), kinds), ("*LOAD_THERMAL_CONSTANT_NODE", "*LOAD_THERMAL_CONSTANT_NODE\n%10d%10s\n" % (1, "25.0"), kinds),
                ("*LOAD_THERMAL_LOAD_CURVE", "*LOAD_THERMAL_LOAD_CURVE\n%10d\n" % 9904, kinds), ("세트 7 뒤에 *LOAD_THERMAL_CONSTANT", TV + one(7) + two + "*LOAD_THERMAL_CONSTANT\n%10d\n%10s\n" % (7, "25.0"), kinds)):
            for where in ("주 덱", "인클루드"):
                files = {"c.yaml": cfg("stacked", SWELL), "a.yaml": "base_model: h.k\noutput: m.k\noperations:\n  - type: battery\n    config: c.yaml\n    use_include: false\n",
                         "h.k": HOST + SET7 + (card if where == "주 덱" else "*INCLUDE\nl.k\n") + "*END\n"}
                if where == "인클루드":
                    files["l.k"] = "*KEYWORD\n" + card + "*END\n"
                rc, k, out = run(["assemble", "a.yaml"], files)
                w = [l for l in out.split("\n") if "[WARN] [battery]" in l and "온도 하중" in l]
                check("N-3 ★%s · %s — %s" % (where, name, "[WARN] 한 줄" if want else "말이 없다"), rc == 0 and len(w) == bool(want) and all(x in w[0] for x in want or ()), (rc, w, out[-200:] if rc else ""))

        print("[N-4 뒤 op 의 새 절점]")
        rc, k, out = run(["battery", "c.yaml"], {"c.yaml": cfg("stacked", SWELL + "solid_electrode: true\n")})
        t0 = "".join(k.values())
        rc2, k2, out2 = run(["assemble", "a.yaml"], {"b.k": t0, "a.yaml": "base_model: b.k\noutput: m.k\noperations:\n  - type: refine\n    target_pid: 1002\n    level: 1\n"})
        t1 = k2.get("m.k", "")
        grown = nodes(t1) - nodes(t0)
        check("N-4 양극을 refine 한 덱 — 새 절점 %d 개가 모두 온도 세트에 든다" % len(grown), rc == 0 and rc2 == 0 and grown and len(loads(t1)) == 1 and members(t1, loads(t1)[0][0]) == nodes(t1), (rc, rc2, loads(t1), out2[-400:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%s — %d 항" % ("ALL PASS" if not FAILS else "FAIL %d" % len(FAILS), N[0]))
    for f in FAILS:
        print("  - " + f.replace("\n", " ⏎ "))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
