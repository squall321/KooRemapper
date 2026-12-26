#!/usr/bin/env python3
# 응력을 셀 수 없는 E · nu(덱의 PR 0.5 이상 · 맨 위 material: 의 E 만 적음 …)를 말없이 쓰거나 버리지 않고 종료 코드 1 로 말하는지 보는 회귀
"""초기 응력의 재질 값이 후크 식이 서는 범위 안인가(2026-12-26).

  P. 덱의 PR 이 0.5 이상이거나 -1 이하면 squeeze · bend · indent(assemble · 단독) · replace · 단독 prestress 는 rc 1 · PID · MID · PR 을 말하고 파일을 쓰지 않는다. 예전엔 PR 0.6
     으로 부호가 뒤집힌 응력을 rc 0 으로 썼고, 단독 squeeze 는 PR 0.5 에서 inf 를 썼다. 범위 안(0.499 · 0)은
     예전 값 그대로다. -1 과 0 사이도 후크 식이 서므로 열 입구가 다 센다 — 예전엔 replace · prestress 만 거절했다(2026-12-26 에 맞췄다). 값은 해석해와 견준다.
  G. 맨 위 `material:` 의 E · nu 를 쓸 수 없으면(nu 0.6 · -1 · 하나만 적음) 그렇다고 말하고 rc 1. 예전엔 함께 준 E 까지 버리고 덱의 재질로 셌다. nu 0 과 -0.2 는
     적은 값 그대로 센다. 둘 다 0 이면
     안 적은 것이다. 응력을 세지 않는 처리는 보지 않는다. replace 는 파트의 재질이 앞서므로 그것이 온전하면 보지 않는다.
  C. 단독 prestress 의 --E · --nu 와 map 고리의 prestress: E · nu 도 같다(map 은 제 산출을 쓰기 전에 멈춘다).
사용: python3 -B tools/regress/test_stress_material_range.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_results_on_removed_elements as T   # noqa: E402 — 그 시험의 덱 · 단계 글 그대로

FAILS, N = [], [0]
OPS = {k: T.STRESS[k] for k in ("squeeze", "bend", "indent")}
OPS["bend(deform)"] = OPS["bend"].replace("mode: stress", "mode: deform")
SQ = "parts:\n  - pid: 1\n    eps_x: 0.1\n    eps_z: -0.2\n"
SINGLE = {"bend": OPS["bend"], "bend(deform)": OPS["bend(deform)"], "indent": OPS["indent"]}


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:900]))


def mat(pid, e, pr):
    return "material:\n" + ("  E: %s\n" % e if e is not None else "") + ("  nu: %s\n" % pr if pr is not None else "")


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="srange_")

    def write(name, text):
        with open(os.path.join(d, name), "w") as f:
            f.write(text)

    def run(cmd, outs):
        for f in outs:
            if os.path.exists(os.path.join(d, f)):
                os.remove(os.path.join(d, f))
        r = subprocess.run([b] + cmd, cwd=d, capture_output=True, text=True, errors="replace", timeout=120)
        rows, on = [], False
        for f in outs:
            p = os.path.join(d, f)
            for l in open(p, errors="replace") if r.returncode == 0 and os.path.exists(p) else []:
                if l[:1] == "*":
                    on = l.startswith("*INITIAL_STRESS")
                elif on and l[:1] != "$":
                    rows.append(l.rstrip())
        log = r.stdout + r.stderr
        return r.returncode, " ".join(l for l in log.splitlines() if "[ERROR]" in l), [f for f in outs if os.path.exists(os.path.join(d, f))], rows

    def asm(ops, base="m.k", head=""):
        write("o.yaml", "base_model: %s\noutput: o\n%soperations:\n%s" % (base, head, ops))
        return run(["assemble", "o.yaml"], ["o.k", "o.dynain"])

    def one(op, ops, base="m.k", head=""):   # 단독 명령 — 같은 YAML 을 op 이름으로
        write("s.yaml", "base_model: %s\noutput: s\n%soperations:\n%s" % (base, head, ops))
        return run([op, "s.yaml"], ["s.k", "s.dynain"])

    def sq(base="m.k", extra=""):
        write("q.yaml", SQ + extra)
        return run(["squeeze", base, "q.yaml", "q"], ["q.k", "q.dynain"])

    deck = T.deck({1: ((0, 0, 0), (4, 4, 2), 1.0), 2: ((20, 0, 0), (2, 2, 2), 1.0)})
    m1 = "*MAT_ELASTIC\n" + T.g(1, 7.85e-9, 2.1e5, 0.3) + "\n"
    assert deck.count(m1) == 1
    pr = lambda v, how=lambda r: T.g(*r): deck.replace(m1, "*MAT_ELASTIC\n" + how((1, 7.85e-9, 2.1e5, v)) + "\n")
    write("m.k", deck)
    try:
        print("[P 덱의 PR]")
        calls = [("assemble " + k, lambda f, y=y, h="": asm(y, f, h)) for k, y in OPS.items()]
        calls += [("단독 " + k, lambda f, k=k, y=y, h="": one(k.split("(")[0], y, f, h)) for k, y in SINGLE.items()]
        calls += [("단독 squeeze", lambda f, h="": sq(f, h))]
        # replace · 단독 prestress 도 같은 범위 · 같은 글이다(맨 위 material: 은 이 둘의 규칙이 달라 [G] 가 따로 본다)
        rep = (T.REMOVE["replace"] % 1).replace("prestress: false", "prestress: true")
        write("flat.k", T.deck({1: ((0, 0, 0), (8, 4, 2), 1.0)}).replace(m1, ""))
        write("bent.k", T.deck({}, plate=1))
        both = calls + [("assemble replace", lambda f: asm(rep, f)), ("단독 prestress", lambda f: run(["prestress", f, "m.k", "pp.dynain"], ["pp.dynain", "pp.k", "pp.csv"]))]
        for name, go in both:
            bad = []
            for v in (0.5, 0.6, 2.0, -1.0, -3.0):
                write("p.k", pr(v))
                rc, e, made, _ = go("p.k")
                if rc != 1 or made or "PID 1: MID 1 의 PR %g" % v not in e:
                    bad.append((v, rc, made, e[:200]))
            check("★%s — PR 0.5 · 0.6 · 2 · -1 · -3 이면 rc 1 · PID · MID · PR 을 말한다 · 산출 없음" % name, not bad, bad[:2])
        # 범위 안은 셈한 값 그대로 — squeeze 의 σxx = λ·tr ε + 2µ·εxx(2026-12-27 — 예전엔 반대 부호)
        hooke = lambda e_, v: e_ * v / ((1 + v) * (1 - 2 * v)) * (0.1 - 0.2) + e_ / (1 + v) * 0.1
        bad = []
        for v in (0.499, 0.0, 0.2, -0.001, -0.3, -0.9):
            want = hooke(2.1e5, v)
            write("p.k", pr(v))
            for name, go in (("assemble", lambda: asm(OPS["squeeze"], "p.k")), ("단독", lambda: sq("p.k"))):
                rc, e, _, rows = go()
                if rc != 0 or not rows or abs(float(rows[1][:10]) - want) > 1e-3 * abs(want):
                    bad.append((name, v, rc, rows[1:2], want, e[:200]))
        check("★범위 안(0.499 · 0 · 0.2 · -0.001 · -0.3 · -0.9)은 후크 식 값 그대로다(squeeze · assemble · 단독)", not bad, bad[:3])
        # 음수 PR 을 열 입구가 다 세고 단독과 assemble 의 줄이 같은가
        write("p.k", pr(-0.3))
        neg = {name: go("p.k") for name, go in both}
        bad = [(n, r_[0], r_[1][:200]) for n, r_ in neg.items() if r_[0] != 0 or not r_[3]]
        bad += [(k, "단독과 assemble 의 줄이 다르다") for k in ["squeeze"] + list(SINGLE) if neg["assemble " + k][3] != neg["단독 " + k][3]]
        check("★PR -0.3 이면 %d 입구가 다 응력을 쓰고 단독과 assemble 의 줄이 같다" % len(both), not bad, bad[:3])
        bad = []
        for tag, text in (("음수 · 쉼표", pr(-1.5, lambda r: ",".join(map(str, r)))), ("쉼표", pr(0.6, lambda r: ",".join(map(str, r)))), ("긴 꼴(+)", deck.replace(m1, "*MAT_ELASTIC +\n" + "".join("%20s" % x for x in (1, 7.85e-9, 2.1e5, 0.6)) + "\n"))):
            write("p.k", text)
            for name, go in both:
                rc, e, made, _ = go("p.k")
                if rc != 1 or made or "PR %s" % ("-1.5" if "음수" in tag else "0.6") not in e:
                    bad.append((tag, name, rc, made, e[:200]))
        write("inc.k", "*KEYWORD\n*MAT_ELASTIC\n" + T.g(1, 7.85e-9, 2.1e5, 0.6) + "\n*END\n")
        write("p.k", deck.replace(m1, "*INCLUDE\ninc.k\n"))
        for name, go in both:
            rc, e, made, _ = go("p.k")
            if rc != 1 or made or "PR 0.6" not in e:
                bad.append(("인클루드", name, rc, made, e[:200]))
        check("쉼표 · 긴 꼴(+)로 적은 카드와 인클루드의 카드도 같다(%d 입구)" % len(both), not bad, bad[:3])
        write("p.k", pr(0.6))
        rc, e, _, rows = asm(OPS["indent"].replace("stress: true", "stress: false"), "p.k")
        rc2, e2, _, _ = sq("p.k", "strain_mode: true\n")
        rc3, e3, _, _ = asm(T.STRESS["squeeze"].replace("target_pid: 1", "target_pid: 2"), "p.k")
        check("응력을 세지 않으면(indent stress: false · strain_mode) · 다른 파트면 보지 않는다(rc 0)", (rc, rc2, rc3) == (0, 0, 0) and not rows, (rc, rc2, rc3, e, e2, e3))
        rc, e, _, rows = asm(OPS["squeeze"], "p.k", mat(1, 1e5, 0.3))
        check("PR 0.6 인 덱도 맨 위 material: 을 온전히 주면 그것으로 센다", rc == 0 and rows, (rc, e))

        print("[G 맨 위 material:]")
        same = {name: go("m.k")[3] for name, go in calls}
        for name, go in calls:
            bad = []
            for e_, nu in ((1000, 0.5), (1000, 0.6), (1000, -1), (1000, None), (None, 0.3), (0, 0.3), (-5, 0.3)):
                rc, e, made, rows = go("m.k", h=mat(1, e_, nu))
                if rc != 1 or made or "E %g · nu %s " % (e_ or 0, "(안 적음)" if nu is None else "%g" % nu) not in e:
                    bad.append((e_, nu, rc, made, rows == same[name], e[:200]))
            check("★%s — nu 0.5 · 0.6 · -1, 하나만 적음, E 0 · -5 는 rc 1 · 그 값을 말한다 · 산출 없음" % name, not bad, bad[:3])
        bad = []
        for name, go in calls:   # 덱에 같은 값을 적은 것과 같은 줄이어야 한다
            for nu in (0, -0.2):
                write("p.k", deck.replace(m1, "*MAT_ELASTIC\n" + T.g(1, 7.85e-9, 1000.0, float(nu)) + "\n"))
                rc, e, _, rows = go("m.k", h=mat(1, 1000, nu))
                if rc != 0 or not rows or rows != go("p.k")[3] or rows == same[name]:
                    bad.append((name, nu, rc, rows[1:2], e[:200]))
        check("★material: 의 nu 0 · -0.2 는 적은 값이다 — 덱의 카드에 그 값을 적은 것과 같은 줄(%d 입구)" % len(calls), not bad, bad[:3])
        bad = [n for n, go in calls if (lambda r: r[0] != 0 or r[3] != same[n])(go("m.k", h=mat(1, 0, 0)))]
        check("E 0 · nu 0 은 안 적은 것과 같다 — 덱의 재질로 센다", not bad and all(same.values()), bad)
        rc, e, _, _ = asm("  - type: refine\n    target_pid: 1\n    ratio: 2\n", "m.k", mat(1, 1000, 0.6))
        rc2, e2, _, _ = asm(OPS["indent"].replace("stress: true", "stress: false"), "m.k", mat(1, 1000, 0.6))
        rc3, e3, _, _ = sq("m.k", "strain_mode: true\n" + mat(1, 1000, 0.6))
        write("q.yaml", "parts:\n  - pid: 1\n    swelling: 0.01\n" + mat(1, 1000, 0.6))
        rc4, e4, _, _ = run(["squeeze", "m.k", "q.yaml", "q"], ["q.k", "q.dynain"])
        check("응력을 세지 않는 처리(refine · indent stress: false · strain_mode · swelling)는 그 값을 묻지 않는다(rc 0)", (rc, rc2, rc3, rc4) == (0, 0, 0, 0), (rc, rc2, rc3, rc4, e, e2, e3, e4))

        # replace 의 prestress — 상세 평판에도 재질이 없다(있으면 그것이 앞선다)
        write("rn.k", deck.replace(m1, ""))
        rc0, e0, _, r0 = asm(rep, "m.k")
        rc1, e1, _, r1 = asm(rep, "m.k", mat(1, 1000, 0.6))
        check("replace — 파트의 재질이 앞서므로 온전하면 맨 위 material: 을 보지 않는다(예전 그대로)", rc0 == rc1 == 0 and r0 == r1 and r0, (rc0, rc1, len(r0), e0, e1))
        bad = []
        for e_, nu in ((1000, 0.6), (1000, 0.5), (1000, -1), (1000, None)):
            rc, e, made, _ = asm(rep, "rn.k", mat(1, e_, nu))
            if rc != 1 or made or "replace:" not in e or "E %g · nu %s " % (e_, "(안 적음)" if nu is None else "%g" % nu) not in e:
                bad.append((e_, nu, rc, made, e[:200]))
        check("★replace — 파트에 재질이 없으면 맨 위 material: 의 nu 0.6 으로 세지 않는다(rc 1)", not bad, bad[:3])
        bad = []
        for nu in (0, -0.2):
            write("rm.k", deck.replace(m1, "*MAT_ELASTIC\n" + T.g(1, 7.85e-9, 1000.0, float(nu)) + "\n"))
            rc, e, _, rows = asm(rep, "rn.k", mat(1, 1000, nu))
            if rc != 0 or not rows or rows != asm(rep, "rm.k")[3]:
                bad.append((nu, rc, len(rows), e[:200]))
        check("★replace — material: 의 nu 0 · -0.2 로 센 줄이 덱의 카드에 적은 것과 같다", not bad, bad[:3])

        print("[C prestress · map 고리 · warpage]")
        moved, on = [], False
        for l in deck.split("\n"):
            if l[:1] == "*":
                on = l == "*NODE"
            elif on and l.strip():
                l = l[:8] + "%16.8f" % (float(l[8:24]) * 1.01) + l[24:]
            moved.append(l)
        write("def.k", "\n".join(moved))
        outs = ["p.dynain", "p.k", "p.csv"]
        bad = []
        for args in (["--E", "1000", "--nu", "-1"], ["--E", "1000", "--nu", "0.6"], ["--E", "1000"], ["--nu", "0.3"]):
            rc, e, made, _ = run(["prestress"] + args + ["m.k", "def.k", "p.dynain"], outs)
            if rc != 1 or made or "prestress: --E · --nu" not in e:
                bad.append((args, rc, made, e[:200]))
        check("★단독 prestress — --E · --nu 하나만 · 범위 밖이면 rc 1 · 산출 없음", not bad, bad[:3])
        rc, e, _, r0 = run(["prestress", "m.k", "def.k", "p.dynain"], outs)
        rc1, e1, _, r1 = run(["prestress", "--E", "1000", "--nu", "0.3", "m.k", "def.k", "p.dynain"], outs)
        check("단독 prestress — 안 주면 덱의 재질 · 온전히 주면 그 값", rc == rc1 == 0 and r0 and r1 and r0 != r1, (rc, rc1, e, e1))
        bad = []
        for nu in ("0", "-0.2"):
            for src, dst in (("m.k", "mn.k"), ("def.k", "dn.k")):
                write(dst, open(os.path.join(d, src)).read().replace(T.g(2.1e5, 0.3), T.g(1000.0, float(nu))))
            rc, e, _, rows = run(["prestress", "--E", "1000", "--nu", nu, "m.k", "def.k", "p.dynain"], outs)
            if rc != 0 or not rows or rows != run(["prestress", "mn.k", "dn.k", "p.dynain"], outs)[3]:
                bad.append((nu, rc, len(rows), e[:200]))
        check("★단독 prestress — --nu 0 · -0.2 로 센 줄이 덱의 카드에 적은 것과 같다", not bad, bad[:3])
        subprocess.run([b, "generate", "--dim-i", "6", "--dim-j", "3", "arc", "demo"], cwd=d, capture_output=True, timeout=120)
        flat = open(os.path.join(d, "demo_flat_fine.k")).read()
        write("fm.k", flat.replace("*END", m1 + "*END"))
        bad = []
        for e_, nu, ok in ((1000, -1, False), (1000, 0.6, False), (1000, None, False), (1000, 0.3, True), (1000, 0, True)):
            write("map.yaml", "bent: demo_bent.k\nflat: fm.k\noutput: mm.k\nprestress:\n  enabled: true\n  output: mp.dynain\n" + mat(1, e_, nu).split("\n", 1)[1])
            rc, e, made, rows = run(["map", "map.yaml"], ["mm.k", "mp.dynain", "mp.k"])
            if (rc != 0 or not rows) if ok else (rc != 1 or made or "`prestress:` 아래" not in e):
                bad.append((e_, nu, rc, made, e[:200]))
        check("★map 의 고리 — prestress: 의 E · nu 도 같고 map 산출을 쓰기 전에 멈춘다", not bad, bad[:3])
        write("w.dat", "\n".join(" ".join(str((i - 2) ** 2 * 100) for i in range(5)) for _ in range(5)) + "\n")
        rc, e, made, _ = asm(T.STRESS["warpage"], "m.k", mat(1, 1000, 0.6))
        rc0, e0, _, r0 = asm(T.STRESS["warpage"], "m.k", mat(1, 1000, 0))
        rc1, e1, _, r1 = asm(T.STRESS["warpage"], "m.k", mat(1, 1000, 0.3))
        check("★warpage 의 초기 응력 — nu 0.6 은 rc 1 · 산출 없음. nu 0 · 0.3 은 예전 그대로 센다", rc == 1 and not made and "nu 0.6" in e and rc0 == rc1 == 0 and r0 and r1 and r0 != r1, (rc, made, e, rc0, e0, rc1, e1))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%d 항 가운데 실패 %d" % (N[0], len(FAILS)))
    for f in FAILS:
        print("FAIL " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
