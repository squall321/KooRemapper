#!/usr/bin/env python3
# use_dynain 인 battery 덱의 압입자가 앞 판에서 부푼 파우치와 겹친 채 시작할 때 덱을 짓는 자리에서 말하는지 재는 회귀 시험
"""**부푼 dynain 과 압입자의 처음 틈** (2026-12-26 · 포털 제안 12-24).

왜 이 시험이 있나 — LS-DYNA 는 `*INCLUDE_DYNAIN` 의 절점 자리에서 시작하는데 압입자는 부풀기 전 모양에서 처음 틈만큼 떨어져 놓인다. 부푼 양이 틈보다 크면 압입자가 셀에 박힌 채
시작한다. 예전엔 아무 말이 없었다(rc 0).

무엇을 보나 — 적층 · 권취 × dent · side · 못
  D-1 ★누르는 면이 틈보다 많이 부푼 dynain — [WARN] 한 줄이 겹친 깊이와 적을 틈을 말한다 · 덱은 dynain 이 없을 때와 바이트가 같다 · 적은 만큼 늘리면 말이 없다
  D-2 틈보다 적게 부푼 dynain · 압입자가 닿지 않는 곳만 부푼 dynain · dynain 이 없음 · 못 읽는 파일 — 말이 없고 rc 0
  D-3 앞 판도 누른 dynain(압입자의 절점이 든다) · 압입자를 짓지 않는 덱 — 말이 없다
  D-4 ★indenter.offset 을 적은 덱은 그 칸을 말한다 · 설정이 다른 폴더에 있어도 덱의 폴더에서 찾는다 · batch 의 자동 이름 · assemble(인클루드 · 펼침 — 주 덱의 폴더)
  D-5 dynain 이 덱 자리를 가리키는 링크면 덮지 않는다(rc 1)
  D-6 ★dent 의 바닥판도 잰다 — 아래로 부푼 셀이 바닥판과 겹치면 [WARN] 한 줄이 깊이와 적을 틈을 말한다(2026-12-28 — 바닥판의 기본 틈이 1.0 에서 0.1 로 줄었다)

usage: test_battery_dynain_overlap.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_battery_swell_ramp import BASE, cards  # noqa: E402

FAILS, N = [], [0]
FACE = {"dent": 2, "side": 0, "nail": 0}   # 누르는 축


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-118s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-500:]))


def swollen(deck, axis, grow, near=None, tool=False):
    """덱의 절점 자리에서 누르는 면을 grow 만큼 밀어낸 dynain — near(면 안의 자리)가 거짓인 절점은 그대로 · 압입자 · 바닥판의 절점은 싣지 않는다(tool 이면 싣는다)"""
    C = cards(deck)
    name = {int(d[1][:10]): d[0] for k, d in C if k == "*PART"}
    pos = {int(l[:8]): [float(l[a:a + 16]) for a in (8, 24, 40)] for k, d in C if k == "*NODE" for l in d}
    of = {"p": set(), "t": set()}
    for k, d in C:
        if k.startswith("*ELEMENT_"):
            for l in d:
                n = name.get(int(l[8:16]), "")
                kind = "p" if "Pouch" in n else "t" if "Impactor" in n or "Ground" in n else None
                if kind:
                    of[kind] |= {int(l[a:a + 8]) for a in range(16, len(l.rstrip()), 8) if l[a:a + 8].strip()}
    top = (max if grow > 0 else min)(pos[n][axis] for n in of["p"])   # grow 가 음수면 반대쪽 면을 밀어낸다
    out = ["*KEYWORD", "*NODE"]
    for n, p in sorted(pos.items()):
        if n in of["t"] and not tool:
            continue
        q = list(p)
        if n in of["p"] and abs(p[axis] - top) < 1e-6 and (near is None or near(p)):
            q[axis] += grow
        out.append("%8d%16.9E%16.9E%16.9E" % (n, *q))
    return "\n".join(out + ["*END", ""])


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b, d = os.path.abspath(sys.argv[1]), tempfile.mkdtemp(prefix="bdo_")
    try:
        def run(args, files, links=()):
            shutil.rmtree(d)
            os.mkdir(d)
            for n, t in files.items():
                os.makedirs(os.path.dirname(os.path.join(d, n)), exist_ok=True)
                with open(os.path.join(d, n), "w") as f:
                    f.write(t)
            for a, t in links:
                os.symlink(t, os.path.join(d, a))
            r = subprocess.run([b, *args], cwd=d, capture_output=True, text=True, timeout=300)
            decks = {}
            for root, _, names in os.walk(d):
                for n in names:
                    p = os.path.relpath(os.path.join(root, n), d)
                    if p.endswith(".k") and p not in files:
                        decks[p] = open(os.path.join(d, p), errors="replace").read()
            out = r.stdout + r.stderr
            return r.returncode, decks, [l for l in out.split("\n") if "[WARN]" in l and "겹친 채로" in l], out

        def cfg(kind, mode, keys="", out="o"):
            m = "mode: side\nindenter:\n  type: nail\n" if mode == "nail" else "mode: %s\n" % mode
            if mode == "nail" and "indenter:\n" in keys:
                keys = keys.replace("indenter:\n", "").replace("  offset", "  offset")
                m, keys = m + keys, ""
            return "output: %s\nmodel_type: %s\n%s%sphase: 2\nuse_dynain: true\n%s%s" % (out, kind, BASE[kind], m, "" if "dynain_file" in keys else "dynain_file: p.dynain\n", keys)

        def one(kind, mode, dyn, keys=""):
            return run(["battery", "c.yaml"], {"c.yaml": cfg(kind, mode, keys), **({"p.dynain": dyn} if dyn else {})})

        def says(w, deep, gap, key="plate_gap"):
            """[WARN] 이 겹친 깊이와 적을 틈을 말한다"""
            m = re.search(r"앞면을 ([\d.eE+-]+) mm .*처음 틈 ([\d.eE+-]+)\).* (\S+) 을 ([\d.eE+-]+) 보다 크게", w[0]) if len(w) == 1 else None
            return bool(m) and abs(float(m[1]) - deep) < 2e-3 and abs(float(m[2]) - gap) < 1e-9 and m[3] == key and abs(float(m[4]) - gap - deep) < 2e-3

        for kind in BASE:
            for mode in FACE:
                axis = FACE[mode]
                rc, k, w, out = one(kind, mode, None)
                deck = "".join(k.values())
                check("D-2 %s · %s · dynain 이 아직 없다 — 말이 없다" % (kind, mode), rc == 0 and len(k) == 1 and not w, (rc, w, out[-300:]))
                if rc or not deck:
                    continue
                far = lambda p: p[1] < 5   # 셀의 한쪽 끝 — dent 의 구와 못은 가운데를 누르고, side 의 원통은 Y 전체에 걸쳐 끝에서도 겹친다
                for name, dyn, keys, want in (("0.3 부풂", swollen(deck, axis, .3), "", .2), ("0.05 부풂", swollen(deck, axis, .05), "", None), ("0.3 부풂 · plate_gap 0.31", swollen(deck, axis, .3), "plate_gap: 0.31\n", None),
                                              ("0.3 부풂 · plate_gap 0.25", swollen(deck, axis, .3), "plate_gap: 0.25\n", .05), ("끝만 0.3 부풂", swollen(deck, axis, .3, far), "", .2 if mode == "side" else None),
                                              ("0.3 부풂 · 앞 판도 눌렀다", swollen(deck, axis, .3, tool=True), "", None), ("0.3 부풂 · no_impactor", swollen(deck, axis, .3), "no_impactor: true\n", None),
                                              ("절점이 없는 파일", "이 파일은 덱이 아니다\n", "", None), ("0.3 부풂 · indenter.offset 0.2", swollen(deck, axis, .3), "indenter:\n  offset: 0.2\n", .1)):
                    rc, k, w, out = one(kind, mode, dyn, keys)
                    gap = .2 if "offset" in keys else .25 if "0.25" in keys else .1
                    ok = rc == 0 and len(k) == 1 and (says(w, want, gap, "indenter.offset" if "offset" in keys else "plate_gap") if want else not w) and (bool(keys) or "".join(k.values()) == deck)
                    check("%s %s · %s · %s — %s" % ("D-1 ★" if want and not keys else "D-4 ★" if want else "D-3" if "앞 판" in name or "no_imp" in name else "D-2", kind, mode, name, "%g mm 겹친다고 말한다" % want if want else "말이 없다"), ok, (rc, w, out[-300:]))

        print("[D-6 바닥판]")   # dent 의 바닥판도 처음 틈(ground_plate.gap · 기본 0.1)만큼 떨어져 있다 — 아래로 부푼 셀은 바닥판과 겹친 채로 시작한다(2026-12-28)
        for kind in BASE:
            rc, k, w, out = one(kind, "dent", None)
            deck = "".join(k.values())
            for mode, grow, keys, want in (("dent", .3, "", .2), ("dent", .05, "", None), ("dent", .3, "ground_plate:\n  gap: 0.31\n", None), ("dent", .3, "ground_plate:\n  gap: 0.25\n", .05), ("side", .3, "", None), ("dent", .3, "no_impactor: true\n", None)):
                rc, k, w, out = one(kind, mode, swollen(deck, 2, -grow), keys)
                m = re.search(r"윗면을 ([\d.eE+-]+) mm .*바닥판 틈 ([\d.eE+-]+)\).*ground_plate.gap 을 ([\d.eE+-]+) 보다 크게", w[0]) if len(w) == 1 else None
                gap = .25 if "0.25" in keys else .1
                check("%s %s · %s · 아래로 %g 부풂%s — %s" % ("D-6 ★" if want else "D-6", kind, mode, grow, " · " + keys.replace("\n", " ").strip() if keys else "", "바닥판과 %g mm 겹친다고 말한다" % want if want else "말이 없다"),
                      rc == 0 and len(k) == 1 and (m and abs(float(m[1]) - want) < 2e-3 and abs(float(m[2]) - gap) < 1e-9 and abs(float(m[3]) - gap - want) < 2e-3 if want else not w), (rc, w, out[-300:]))
        print("[D-4 · D-5 찾는 자리]")
        rc, k, w, out = run(["battery", "cfg/c.yaml"], {"cfg/c.yaml": cfg("stacked", "dent", out="../run/o"), "run/x": ""})
        deck = "".join(k.values())
        dyn = swollen(deck, 2, .3)
        rc, k, w, out = run(["battery", "cfg/c.yaml"], {"cfg/c.yaml": cfg("stacked", "dent", out="../run/o"), "run/p.dynain": dyn})
        check("D-4 ★설정과 덱의 폴더가 다르다 — 덱의 폴더에 있는 dynain 을 본다", rc == 0 and says(w, .2, .1), (rc, w, out[-300:]))
        rc, k, w, out = run(["battery", "cfg/c.yaml"], {"cfg/c.yaml": cfg("stacked", "dent", out="../run/o"), "run/x": "", "cfg/p.dynain": dyn})
        check("D-4 설정의 폴더에만 있는 dynain — 솔버가 찾는 자리가 아니라 보지 않는다", rc == 0 and not w, (rc, w))
        chain = "output: o\nmodel_type: stacked\n%smode: dent\nuse_dynain: true\ndr_endtim: 0.0075\nbatch:\n  phases: [1, 2]\n  phase_modes: [swell, dent]\n" % BASE["stacked"]
        rc, k, w, out = run(["battery", "c.yaml"], {"c.yaml": chain})
        check("D-4 batch 사슬 · 앞 판을 풀기 전 — 말이 없다", rc == 0 and len(k) == 2 and not w, (rc, w))
        rc, k, w, out = run(["battery", "c.yaml"], {"c.yaml": chain, "o_tier-1_phase1.dynain": swollen(k.get("o_tier-1_phase1.k", ""), 2, .3)})
        check("D-4 ★batch 사슬 · 앞 판을 푼 뒤 다시 지음 — 자동 이름의 dynain 을 본다", rc == 0 and len(k) == 2 and says(w, .2, .1), (rc, w, out[-300:]))
        big = 90000000
        host = "*KEYWORD\n*NODE\n" + "".join("%8d%16.6f%16.6f%16.6f\n" % (big + i, 500 + x, y, z) for i, (x, y, z) in enumerate(((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)))) + \
            "*ELEMENT_SOLID\n" + "%8d%8d" % (big, 7000) + "".join("%8d" % (big + i) for i in range(8)) + "\n*PART\nbox\n%10d%10d%10d\n*SECTION_SOLID\n%10d%10d\n*MAT_ELASTIC\n%10d%10s%10s%10s\n*END\n" % (7000, 7000, 7000, 7000, 1, 7000, "1.0E-9", "1000.0", "0.3")
        for inc in ("true", "false"):
            rc, k, w, out = run(["assemble", "a.yaml"], {"h.k": host, "c.yaml": cfg("stacked", "dent"), "p.dynain": dyn,
                                                         "a.yaml": "base_model: h.k\noutput: m.k\noperations:\n  - type: battery\n    config: c.yaml\n    use_include: %s\n" % inc})
            check("D-4 ★assemble · use_include: %s — 주 덱의 폴더에 있는 dynain 을 본다" % inc, rc == 0 and says(w, .2, .1), (rc, w, out[-300:]))
        rc, k, w, out = run(["battery", "c.yaml"], {"c.yaml": cfg("stacked", "dent"), "q.dynain": dyn}, [("o_tier-1_phase2.k", "q.dynain"), ("p.dynain", "q.dynain")])
        check("D-5 덱 자리가 그 dynain 을 가리키는 링크 — rc 1 · dynain 그대로", rc == 1 and open(os.path.join(d, "q.dynain")).read() == dyn and "[ERROR]" in out, (rc, out[-300:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%s — %d 항" % ("ALL PASS" if not FAILS else "FAIL %d" % len(FAILS), N[0]))
    for f in FAILS:
        print("  - " + f.replace("\n", " ⏎ "))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
