#!/usr/bin/env python3
# 설정의 맨 위 구역(material · relax · gmsh · geometry …)을 흐름 꼴 `{…}` 로 적어도 줄 꼴과 같은 산출을 내는지 보는 회귀
"""맨 위 구역의 흐름 꼴(2026-12-26).

  `material: {E: 1000.0, nu: 0.2}` 를 squeeze · assemble · 단독 op 이 말없이 버리고 덱의 재질로 응력을 셌고(다섯 자리 차이), squeeze 의 `relax: {…}` 는
  이완 카드를 내지 않았으며, map 의 `prestress: {…}` 는 초기 응력을 셈하지 않았다. 셋 다 종료 코드 0 이고 말이 없었다.
  흐름 꼴(한 줄 · 여러 줄 · 끝 쉼표 · 줄 뒤 주석)마다 줄 꼴의 산출과 바이트가 같은지, 재질을 뺀 산출과는 다른지 본다. 모르는 키의 경고와 못 읽는 수의
  rc 1 도 줄 꼴과 같다. cclip 은 전부터 읽었다(대조).
  meshfix 의 gmsh · adaptive · boundary · quality 도 그랬다(`adaptive: {…}` 는 꺼짐으로 읽었다) — 같은 까닭으로 tetremesh · battery · database · ale · warpage(data_bbox) · generate-var 의
  구역도 버려졌다. 구역마다 줄 꼴과 산출이 같은지, 안 적은 것과는 다른지, 못 읽는 수가 rc 1 인지 본다. meshfix 는 판번호에만 답하는 gmsh 대역으로 돌려 남는 .geo 를 견준다.
사용: python3 -B tools/regress/test_yaml_flow_sections.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_results_on_removed_elements as T   # noqa: E402 — 그 시험의 덱 · 단계 글 그대로

EX = os.path.normpath(os.path.join(HERE, "..", "..", "examples"))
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
        """(rc, 산출 {이름: 주석 뺀 글}, 경고 · 오류 줄과 tetremesh 가 찾은 묶음 수)"""
        put("c.yaml", cfg)
        before = {f for f in os.listdir(d)}
        r = subprocess.run([b, *args], cwd=d, capture_output=True, text=True, errors="replace", timeout=300, env=dict(os.environ, KOOREMAPPER_GMSH=os.path.join(d, "gmsh.sh")))
        made = {}
        for top in sorted(set(os.listdir(d)) - before):
            at = os.path.join(d, top)
            for f in [at] if os.path.isfile(at) else [os.path.join(w, x) for w, _, fs in os.walk(at) for x in fs]:   # battery batch 는 폴더에 쓴다
                text = open(f, errors="replace").read()
                made[os.path.relpath(f, d)] = "\n".join(re.sub(r'^Merge ".*', "Merge", l) for l in text.splitlines() if l[:1] != "$")   # .geo 의 임시 이름은 실행마다 다르다
            os.remove(at) if os.path.isfile(at) else shutil.rmtree(at)
        return r.returncode, made, [l.strip() for l in (r.stdout + r.stderr).splitlines() if "[WARN]" in l or "[ERROR]" in l or "Patches found" in l]

    MAT = "material:\n  E: 1000.0\n  nu: 0.2\n"
    FLOWS = (("한 줄", "material: {E: 1000.0, nu: 0.2}\n"), ("한 줄 · 뒤에 주석", "material: {E: 1000.0, nu: 0.2}   # 손으로 준 값\n"), 
             ("여러 줄", "material: {\n  E: 1000.0,\n  nu: 0.2\n}\n"), ("끝 쉼표", "material: {E: 1000.0, nu: 0.2,}\n"))
    put("m.k", T.deck({1: ((0, 0, 0), (4, 4, 2), 1.0), 2: ((9, 0, 0), (2, 2, 1), 1.0)}))
    bend = T.STRESS["bend"].replace("  - type: bend\n", "").replace("    ", "")
    parts = "parts:\n  - pid: 1\n    eps_z: -0.2\n"
    subprocess.run([b, "generate", "--dim-i", "10", "--dim-j", "4", "arc", "demo"], cwd=d, capture_output=True, timeout=120)
    shutil.copy2(os.path.join(EX, "cclip", "gen_board.yaml"), d)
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

        print("[그 밖의 구역 — 줄 꼴의 값이 산출을 바꾸고, 흐름 꼴은 줄 꼴과 같다]")
        put("p.k", T.deck({1: ((0, 0, 0), (4, 4, 2), 1.0)}, plate=3))
        put("w.dat", "0 0.1 0.2\n0.1 0.2 0.3\n0.2 0.3 0.5\n")
        put("gmsh.sh", '#!/bin/sh\n[ "$1" = --version ] && { echo 4.14.1; exit 0; }\nexit 3\n')
        os.chmod(os.path.join(d, "gmsh.sh"), 0o755)
        shutil.copy2(os.path.join(EX, "ale", "explicit.k"), d)
        cell = "output: o\nphase: %d\nmodel_type: %s\n"
        warp = "target_pid: 1\nmode: deform\ndat_file: w.dat\nmaterial:\n  E: 1000.0\n  nu: 0.3\n"
        curved = "type: curved\nelements_j: 2\nelements_k: 2\nelements_along_curve: 6\ncenterline_points:\n  - [0, 0]\n  - [10, 2]\n  - [20, 0]\n"
        BAT, MF, TET, DB = cell % (1, "stacked"), "model: demo_flat_tet.k\noutput: o.k\npid: 1\nlc_target: 5.0\n", "model: demo_flat_tet.k\noutput: o.k\nreport_only: true\n", "model: p.k\noutput: o\npreset: drop\n"
        ALE = "model: explicit.k\noutput: o.k\nale_parts:\n  - pid: 5\n    material: tnt\n"
        for op, args, top, sec, items in (
                ("meshfix", ("meshfix", "c.yaml"), MF, "gmsh", ("algorithm: frontal3d", "optimize_passes: 5")), ("meshfix", ("meshfix", "c.yaml"), MF, "adaptive", ("decay_factor: 0.9",)),
                ("tetremesh", ("tetremesh", "c.yaml"), TET, "quality", ("min_jacobian: 0.9",)), ("battery", ("battery", "c.yaml"), BAT, "geometry", ("cell_width: 60",)),
                ("battery", ("battery", "c.yaml"), BAT, "layer_thickness", ("al_cc: 0.02",)), ("battery", ("battery", "c.yaml"), BAT, "pouch", ("buf_x: 3.0",)),
                ("battery", ("battery", "c.yaml"), BAT, "tabs", ("width: 5.0",)), ("battery", ("battery", "c.yaml"), BAT, "indenter", ("radius: 3.0",)),
                ("battery", ("battery", "c.yaml"), BAT, "ground_plate", ("gap: 0.5",)), ("battery", ("battery", "c.yaml"), BAT, "contact", ("sst_self: 0.77",)),
                ("battery", ("battery", "c.yaml"), BAT, "batch", ("tiers: [-1]", "phases: [1, 2]")), ("battery wound", ("battery", "c.yaml"), cell % (1, "wound"), "wound", ("n_winds: 3",)),
                ("battery phase 2", ("battery", "c.yaml"), cell % (2, "stacked"), "swelling", ("enabled: true", "soc: 0.5")), ("database", ("database", "c.yaml"), DB, "ascii", ("glstat: 1.0e-7",)),
                ("database", ("database", "c.yaml"), DB, "binary", ("d3plot: 1.0e-5",)), ("database", ("database", "c.yaml"), DB, "extent", ("neiph: 3",)),
                ("ale", ("ale", "c.yaml"), ALE, "detonation", ("pid: 5", "x: 100.0", "y: 50.0", "z: 0.0", "lt: 0.0")),
                ("warpage", ("warpage", "c.yaml"), "model: p.k\noutput: o\n" + warp, "data_bbox", ("x_min: -2.0", "x_max: 8.0", "y_min: -2.0", "y_max: 8.0")),
                ("generate-var", ("generate-var", "c.yaml", "o.k"), curved, "cross_section", ("width: 3", "thickness: 1.5"))):
            got, want, none = go(args, top + "%s: {%s}\n" % (sec, ", ".join(items))), go(args, top + sec + ":\n" + "".join("  %s\n" % i for i in items)), go(args, top)
            check("★%s %s" % (op, sec), got == want and want[1:] != none[1:] and want[0] == (1 if op == "meshfix" else 0), (got[0], got[2], want[0], want[2], want[1:] == none[1:]))
        wasm = "base_model: p.k\noutput: o\noperations:\n  - type: warpage\n    " + warp.replace("\n", "\n    ").rstrip() + "\n"
        got, want, none = go(("assemble", "c.yaml"), wasm + "    data_bbox: {x_min: -2.0, x_max: 8.0, y_min: -2.0, y_max: 8.0}\n"), go(("assemble", "c.yaml"), wasm + "    data_bbox:\n      x_min: -2.0\n      x_max: 8.0\n      y_min: -2.0\n      y_max: 8.0\n"), go(("assemble", "c.yaml"), wasm)
        check("★assemble warpage data_bbox — 항목 안의 구역도 같다", got == want and want[0] == 0 and want[1] != none[1], (got[0], got[2], want[0], want[2], want[1] == none[1]))
        off, on = go(("meshfix", "c.yaml"), MF + "adaptive: false\n"), go(("meshfix", "c.yaml"), MF + "adaptive: {decay_factor: 0.9}\n")
        check("★meshfix adaptive: {…} 는 켠 것이다(끈 .geo 와 다르다) · adaptive: false 는 그대로 끈다", "Field[1]" in on[1].get("o__mf.geo", "") and "Field[1]" not in off[1].get("o__mf.geo", "?Field[1]"), (sorted(on[1]), on[2], off[2]))

        print("[두 겹 구역 — 겉 · 속 어느 쪽을 흐름 꼴로 적어도 같다]")
        zones = (("zone1_dense_start", 5, 7), ("zone2_increasing", 5, 4), ("zone3_sparse", 10, 4), ("zone4_decreasing", 5, 4), ("zone5_dense_end", 5, 5))
        gv, dims = "elements_j: 2\nelements_k: 2\n", "reference:\n  dimensions:\n    length_i: 30\n    length_j: 4\n    length_k: 2\n"
        zoned = "variable_density:\n" + "".join("  %s:\n    length: %d\n    num_elements: %d\n" % z for z in zones)
        for name, args, block, flows in (
                ("battery materials", ("battery", "c.yaml"), BAT + "materials:\n  al_cc:\n    E: 50000\n    nu: 0.31\n",
                 (BAT + "materials: {al_cc: {E: 50000, nu: 0.31}}\n", BAT + "materials:\n  al_cc: {E: 50000, nu: 0.31}\n")),
                ("generate-var reference · variable_density", ("generate-var", "c.yaml", "o.k"), gv + dims + zoned,
                 (gv + "reference: {dimensions: {length_i: 30, length_j: 4, length_k: 2}}\n" + zoned, gv + "reference:\n  dimensions: {length_i: 30, length_j: 4, length_k: 2}\n" + zoned,
                  gv + dims + "variable_density:\n" + "".join("  %s: {length: %d, num_elements: %d}\n" % z for z in zones)))):
            want = go(args, block)
            got = [go(args, f) for f in flows]
            check("★%s" % name, want[0] == 0 and want[1] and all(g == want for g in got), (want[0], want[2], [(g[0], g[2], g[1] == want[1]) for g in got]))

        print("[그 밖의 구역 — 수로 못 읽는 값은 줄 꼴처럼 rc 1 · 산출 없음]")
        for op, args, top, secs in (
                ("meshfix", ("meshfix", "c.yaml"), MF, "gmsh optimize_passes · adaptive decay_factor · boundary snap_tolerance · quality warn_min_jac · material density"),
                ("tetremesh", ("tetremesh", "c.yaml"), TET, "selection ring_expand · quality min_jacobian · iterate max_iterations · patch ring_expand · improve laplacian_iters · tetgen quality_ratio"),
                ("battery", ("battery", "c.yaml"), BAT, "geometry cell_width · layer_thickness al_cc · contact soft · ground_plate gap · indenter radius · pouch buf_x · swelling soc · tabs width · wound n_winds · batch tiers · pcm width"),
                ("database", ("database", "c.yaml"), DB, "extent neiph"), ("ale", ("ale", "c.yaml"), ALE, "detonation x"), ("warpage", ("warpage", "c.yaml"), "model: p.k\noutput: o\n" + warp, "data_bbox x_min"),
                ("generate-var", ("generate-var", "c.yaml", "o.k"), curved, "cross_section width")):
            off = []
            for pair in secs.split(" · "):
                sec, key = pair.split()
                got, want = go(args, top + "%s: {%s: abc}\n" % (sec, key)), go(args, top + "%s:\n  %s: abc\n" % (sec, key))
                if got != want or got[0] != 1 or got[1] or not any(key in l and "수로 읽지 못했다" in l for l in got[2]):
                    off.append((pair, got[0], got[2], want[0], want[2]))
            check("★%s — %s" % (op, secs), not off, off)
        got = go(("meshfix", "c.yaml"), MF + "gmsh: {algorithm: bogus}\n")
        check("★meshfix gmsh: {algorithm: bogus} — rc 1 · 그 이름을 말한다", got[0] == 1 and not got[1] and any("bogus" in l for l in got[2]), got)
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
