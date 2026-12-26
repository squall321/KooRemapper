#!/usr/bin/env python3
# 설정의 맨 위 구역(material · relax · prestress)을 흐름 꼴 `{…}` 로 적어도 줄 꼴과 같은 산출을 내는지 보는 회귀
"""맨 위 구역의 흐름 꼴(2026-12-26).

  `material: {E: 1000.0, nu: 0.2}` 를 squeeze · assemble · 단독 op 이 말없이 버리고 덱의 재질로 응력을 셌고(다섯 자리 차이), squeeze 의 `relax: {…}` 는
  이완 카드를 내지 않았으며, map 의 `prestress: {…}` 는 초기 응력을 셈하지 않았다. 셋 다 종료 코드 0 이고 말이 없었다.
  흐름 꼴(한 줄 · 여러 줄 · 끝 쉼표 · 줄 뒤 주석)마다 줄 꼴의 산출과 바이트가 같은지, 재질을 뺀 산출과는 다른지 본다. 모르는 키의 경고와 못 읽는 수의
  rc 1 도 줄 꼴과 같다. cclip 은 전부터 읽었다(대조).
사용: python3 -B tools/regress/test_yaml_flow_sections.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_results_on_removed_elements as T   # noqa: E402 — 그 시험의 덱 · 단계 글 그대로

EX = os.path.normpath(os.path.join(HERE, "..", "..", "examples", "cclip"))
FAILS, N = [], [0]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:900]))


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="flowsec_")

    def put(name, text):
        with open(os.path.join(d, name), "w") as f:
            f.write(text)

    def go(args, cfg):
        """(rc, 산출 {이름: 주석 뺀 글}, 경고 · 오류 줄)"""
        put("c.yaml", cfg)
        before = {f for f in os.listdir(d)}
        r = subprocess.run([b, *args], cwd=d, capture_output=True, text=True, errors="replace", timeout=300)
        made = {}
        for f in sorted(set(os.listdir(d)) - before):
            made[f] = "\n".join(l for l in open(os.path.join(d, f), errors="replace").read().splitlines() if l[:1] != "$")
            os.remove(os.path.join(d, f))
        return r.returncode, made, [l.strip() for l in (r.stdout + r.stderr).splitlines() if "[WARN]" in l or "[ERROR]" in l]

    MAT = "material:\n  E: 1000.0\n  nu: 0.2\n"
    FLOWS = (("한 줄", "material: {E: 1000.0, nu: 0.2}\n"), ("한 줄 · 뒤에 주석", "material: {E: 1000.0, nu: 0.2}   # 손으로 준 값\n"), 
             ("여러 줄", "material: {\n  E: 1000.0,\n  nu: 0.2\n}\n"), ("끝 쉼표", "material: {E: 1000.0, nu: 0.2,}\n"))
    put("m.k", T.deck({1: ((0, 0, 0), (4, 4, 2), 1.0), 2: ((9, 0, 0), (2, 2, 1), 1.0)}))
    bend = T.STRESS["bend"].replace("  - type: bend\n", "").replace("    ", "")
    parts = "parts:\n  - pid: 1\n    eps_z: -0.2\n"
    subprocess.run([b, "generate", "--dim-i", "10", "--dim-j", "4", "arc", "demo"], cwd=d, capture_output=True, timeout=120)
    shutil.copy2(os.path.join(EX, "gen_board.yaml"), d)
    subprocess.run([b, "generate", "box", "gen_board.yaml"], cwd=d, capture_output=True, timeout=120)
    OPS = (("squeeze", ("squeeze", "m.k", "c.yaml", "o"), lambda top: top + parts),
           ("assemble", ("assemble", "c.yaml"), lambda top: "base_model: m.k\noutput: o\n" + top + "operations:\n" + T.STRESS["squeeze"]),
           ("단독 bend", ("bend", "c.yaml"), lambda top: "model: m.k\noutput: o\n" + top + bend))
    try:
        print("[material]")
        for op, args, cfg in OPS:
            want, none = go(args, cfg(MAT)), go(args, cfg(""))
            check("%s — 줄 꼴은 준 재질로 셈한다(재질을 뺀 산출과 다르다)" % op, want[0] == 0 and want[1] and want[1] != none[1], (want[0], want[2], none[0]))
            for name, top in FLOWS:
                got = go(args, cfg(top))
                check("★%s — %s — 줄 꼴과 산출이 같다" % (op, name), got == want, (got[0], got[2], sorted(got[1])))
            bad, badBlock = go(args, cfg("material: {E: 1000.0, nu: 0.2, ro: 1}\n")), go(args, cfg(MAT + "  ro: 1\n"))
            check("★%s — 모르는 키의 말이 줄 꼴과 같다" % op, bad == badBlock and any("모르는 키" in l and "ro" in l for l in bad[2]), (bad[0], bad[2], badBlock[2]))
            quoted, quotedBlock = go(args, cfg("material: {\"E\": 1000.0, nu: 0.2}\n")), go(args, cfg(MAT.replace("  E:", "  \"E\":")))
            check("★%s — 따옴표로 감싼 키도 줄 꼴처럼 읽는다(말이 없고 산출이 같다)" % op, quoted == quotedBlock == want, (quoted[0], quoted[2], quotedBlock[2]))
            bad, badBlock = go(args, cfg("material: {E: abc, nu: 0.2}\n")), go(args, cfg(MAT.replace("1000.0", "abc")))
            check("★%s — 수로 못 읽는 값은 줄 꼴처럼 rc 1 · 산출 없음" % op, bad == badBlock and bad[0] == 1 and not bad[1], (bad, badBlock[0], badBlock[2]))

        print("[relax]")
        op, args, cfg = OPS[0]
        for name, flow, block in (("level: 2", "relax: {level: 2}\n", "relax:\n  level: 2\n"), ("비었다", "relax: {}\n", "relax:\n"),
                                  ("끈다", "relax: {enabled: false}\n", "relax:\n  enabled: false\n"), ("implicit", "relax: {mode: implicit, level: 1}\n", "relax:\n  mode: implicit\n  level: 1\n")):
            got, want = go(args, cfg(flow)), go(args, cfg(block))
            dr = any("*CONTROL_DYNAMIC_RELAXATION" in t for t in got[1].values())
            check("%ssqueeze relax(%s) — 줄 꼴과 산출이 같다 · 이완 카드 %s" % ("" if name == "끈다" else "★", name, "없음" if name == "끈다" else "있음"), got == want and got[0] == 0 and dr == (name != "끈다"), (got[0], dr, got[2], want[2]))

        print("[map prestress]")
        top = "bent: demo_bent.k\nflat: demo_flat.k\noutput: o.k\n"
        want, none = go(("map", "c.yaml"), top + "prestress:\n  output: pre.dynain\n  E: 1000.0\n  nu: 0.2\n"), go(("map", "c.yaml"), top)
        check("줄 꼴 — 초기 응력 파일을 쓴다", want[0] == 0 and "pre.dynain" in want[1] and "pre.dynain" not in none[1], (want[0], sorted(want[1]), sorted(none[1])))
        for name, flow in (("한 줄", "prestress: {output: pre.dynain, E: 1000.0, nu: 0.2}\n"), ("여러 줄", "prestress: {output: pre.dynain,\n  E: 1000.0,\n  nu: 0.2}\n")):
            got = go(("map", "c.yaml"), top + flow)
            check("★%s — 줄 꼴과 산출이 같다" % name, got == want, (got[0], sorted(got[1]), got[2]))

        print("[cclip — 전부터 읽었다]")
        cclip = lambda mat: go(("cclip", "c.yaml"), "model: clip_board.k\noutput: o\n" + mat + "calibration:\n  point: {deflection: 0.15, force: 1.2}\n  tolerance: 0.05\nclips:\n  - pid: 2\n    overtravel: 0.15\n")
        got, want, none = cclip("material: {E: 90000.0, nu: 0.31}\n"), cclip("material:\n  E: 90000.0\n  nu: 0.31\n"), cclip("")
        check("맨 위 material — 흐름 꼴과 줄 꼴의 산출이 같고, 재질을 뺀 것과는 다르다", got == want and got[0] == 0 and got[1] and got[1] != none[1], (got[0], got[2], want[0], want[2]))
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
