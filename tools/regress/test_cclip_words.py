#!/usr/bin/env python3
# cclip 의 낱말 칸(attach · open · calibrate)과 묶음 칸(profile · material · calibration)이 모르는 값을 종료 코드 1 로 멈추는지 재는 회귀 시험
"""cclip — 모르는 낱말은 멈춘다(사용자 결정 2026-12-23).

왜 이 시험이 있나.

  `mode` · `stress_output` · `element` · `axis` 는 모르는 값이면 멈췄는데 `attach` 와 `open` 은 넘어갔다. `attach: rigid` 는 발을 붙이지 않은 클립을, `open: left` 는
  `+` 쪽으로 벌어진 클립을 rc 0 으로 냈다. `calibration.calibrate` 의 모르는 값도 말없이 thickness 였고, `profile: wide` 처럼 묶음 칸에 낱말을 적으면 그 칸을 통째로
  버렸다. 모두 값 · 자리 · 받는 값을 말하고 rc 1 · 산출 없음이다. clips[] 안의 같은 칸도 같다.

usage: test_cclip_words.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
EX = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "examples", "cclip"))
FAILS, N = [], [0]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-500:]))


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="ccword_")
    shutil.copy2(os.path.join(EX, "gen_board.yaml"), d)
    subprocess.run([b, "generate", "box", "gen_board.yaml"], cwd=d, capture_output=True, timeout=120)
    keep = set(os.listdir(d)) | {"c.yaml"}

    def go(top="", clip="", calib="  point: {deflection: 0.15, force: 1.2}\n  tolerance: 0.05\n"):
        """(rc, 글, 산출 파일들, 산출 글)"""
        for f in set(os.listdir(d)) - keep:
            os.remove(os.path.join(d, f))
        with open(os.path.join(d, "c.yaml"), "w") as f:
            f.write("model: clip_board.k\noutput: o\n" + top + ("calibration:\n" + calib if calib else "") + "clips:\n  - pid: 2\n    overtravel: 0.15\n" + clip)
        p = subprocess.run([b, "cclip", "c.yaml"], capture_output=True, text=True, timeout=300, cwd=d, encoding="utf-8", errors="replace")
        o = os.path.join(d, "o.k")
        return p.returncode, p.stdout + p.stderr, sorted(set(os.listdir(d)) - keep), open(o, encoding="utf-8").read() if os.path.exists(o) else ""

    def stops(name, r, at, got, ok):
        err = " ".join(l for l in r[1].splitlines() if "[ERROR]" in l)
        check(name, r[0] == 1 and not r[2] and at in err and "'%s'" % got in err and ok in err, r[:3])

    try:
        print("[A 모르는 값 — rc 1 · 산출 없음 · 자리와 값과 받는 값을 말한다]")
        stops("A attach: rigid", go("attach: rigid\n"), "attach", "rigid", "none|cnrb")
        stops("A attach: CNRB(대문자)", go("attach: CNRB\n"), "attach", "CNRB", "none|cnrb")
        stops("A open: left", go("open: left\n"), "open", "left", "+|-")
        stops("A open: -x(축을 함께 적은 것)", go("open: -x\n"), "open", "-x", "+|-")
        stops("A clips[].open: left", go(clip="    open: left\n"), "clips[0].open", "left", "+|-")
        stops("A calibration.calibrate: thick(블록)", go(calib="  point: {deflection: 0.15, force: 1.2}\n  calibrate: thick\n"), "calibration.calibrate", "thick", "thickness|modulus")
        stops("A calibration 한 줄 꼴의 calibrate", go("calibration: {point: {deflection: 0.15, force: 1.2}, calibrate: E}\n", calib=""), "calibration.calibrate", "E", "thickness|modulus")
        stops("A clips[].calibration.calibrate", go(clip="    calibration:\n      point: {deflection: 0.15, force: 1.2}\n      calibrate: width\n"), "clips[0].calibration.calibrate", "width", "thickness|modulus")
        for k in ("profile", "material", "calibration"):
            stops("A clips[].%s: wide — 묶음 칸에 낱말" % k, go(clip="    %s: wide\n" % k), "clips[0].%s" % k, "wide", "{")
        stops("A material: BeCu — 묶음 칸에 낱말", go("material: BeCu\n"), "material", "BeCu", "{")
        stops("A calibration: auto — 묶음 칸에 낱말", go("calibration: auto\n", calib=""), "calibration", "auto", "{")
        r = go(clip="  - pid: 2\n    open: up\n")
        stops("A 둘째 클립의 값은 clips[1] 로 말한다", r, "clips[1].open", "up", "+|-")
        for w, r in (("axis: q", go("axis: q\n")), ("clips[].axis: q", go(clip="    axis: q\n")), ("mode: x", go("mode: x\n")), ("element: x", go("element: x\n")),
                     ("stress_output: x", go("stress_output: x\n"))):
            check("A %s 는 전부터 rc 1(그대로)" % w, r[0] == 1 and not [f for f in r[2] if f.endswith(".k")], r[:3])

        print("[B 받는 값은 그대로 돈다]")
        plus, minus = go("open: \"+\"\n"), go("open: \"-\"\n")
        base = go()
        check("B open 을 안 적으면 + 와 같은 덱 · - 는 다른 덱", base[0] == plus[0] == minus[0] == 0 and base[3] == plus[3] != minus[3] and minus[3], (base[:2], plus[:2], minus[:2]))
        check("B clips[].open 은 그 클립에서 전역을 이긴다", go("open: \"+\"\n", clip="    open: \"-\"\n")[3] == minus[3] != "")
        check("B 빈 clips[].open 은 전역을 따른다", go("open: \"-\"\n", clip="    open: \"\"\n")[3] == minus[3])
        check("B attach: none 은 안 적은 것과 같다", go("attach: none\n")[3] == base[3])
        check("B calibrate: thickness 는 안 적은 것과 같다", go(calib="  point: {deflection: 0.15, force: 1.2}\n  tolerance: 0.05\n  calibrate: thickness\n")[3] == base[3])
        m = go(clip="    thickness: 0.1\n", calib="  point: {deflection: 0.15, force: 1.2}\n  calibrate: modulus\n")
        check("B calibrate: modulus 는 돈다", m[0] == 0 and m[3], m[:2])
        blk, inl = go(clip="    profile:\n      flat_top: 1.0\n"), go(clip="    profile: {flat_top: 1.0}\n")
        check("B profile 블록 꼴과 한 줄 꼴은 같은 덱 · 안 적은 것과 다르다", blk[0] == inl[0] == 0 and blk[3] == inl[3] != base[3], (blk[:2], inl[:2]))
        e = go(clip="    profile:\n    material: {}\n")
        check("B 값 없는 profile: 과 빈 {} 는 안 적은 것과 같다", e[0] == 0 and e[3], e[:2])
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d (OK %d)" % (len(FAILS), N[0] - len(FAILS)))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % N[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
