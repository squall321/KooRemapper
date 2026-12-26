#!/usr/bin/env python3
# 음수를 「안 적음」 으로 읽는 수 칸(stabilize · database · offset …)이 쓰지 않는다고 말하는지 보는 회귀 시험
"""**음수를 버리는 수 칸** (2026-12-26 · 미룬 결함 1226 의 48 줄).

왜 이 시험이 있나 — 0 보다 큰 수만 쓰는 칸이 op 마다 있는데, 음수를 적으면 아무 말 없이 안 적은 것이 됐다(rc 0). `tssfac: -0.8` 처럼 부호를 잘못 적은 사람은
level 의 값으로 돈 덱을 제 값으로 여긴다. 단독 database 의 `dt: -1` 은 카드에 그대로 적었다(assemble 은 0.001 이었다).
implicit · relax 는 `test_negative_overrides.py` 가 본다.

무엇을 보나.
  G-1 ★칸마다(단독 · assemble) — 음수면 [WARN] 한 줄에 그 칸과 값 · 산출은 그 칸을 적지 않은 것과 같다
  G-2 ★여러 칸 — 한 줄에 모두
  G-3 양수에는 이 말이 없다
  G-4 음수에 뜻이 있는 칸(stabilize 의 irnxx · control 의 dt2ms)에는 말이 없고 산출에 들어간다
  G-6 ★말이 사실이다 — irnxx 는 -2 아래를 쓰지 않는다 · 같은 키를 두 번 적으면 쓰인 값만 말한다 · 솔리드 offset 은 셸 두께를 쓴다고 하지 않는다
  G-5 ★assemble 의 database dt: 0 — 0.001 을 쓴다고 말한다(단독은 0 을 그대로 적는다)

usage: test_negative_ignored.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
FAILS, N = [], [0]
BOX = "output: box.k\nlx: 20.0\nly: 10.0\nlz: 2.0\nnx: 10\nny: 5\nnz: 2\nrho: 7.85e-9\nE: 210000.0\nnu: 0.3\nmid: 1\nsecid: 1\npid: 1\npart_title: PLATE\n"
MAT = "|\n%s*MAT_ELASTIC\n%s$#     mid        ro         e        pr\n%s    @MID@  7.85E-09  2.10E+05       0.3\n"
CARD = "    material_card: " + MAT % ((" " * 6,) * 3)
LAYERS = "    layers:\n" + "".join("      - thickness: %s\n@L@        material_card: %s" % (t, (MAT % ((" " * 10,) * 3)).replace("@MID@", m)) for t, m in (("0.5", "MID001"), ("1.5", "MID002")))
SHAPE = "    shape:\n      type: polygon\n      points:\n        - [6, 3]\n        - [12, 3]\n        - [12, 7]\n        - [6, 7]\n"
STAB = ("tssfac erode ihq qh osu inn esort_solid esort_shell bwc miter wrpang orien shlthk enmass islchk xpene nsbcs soft sbopt depth maxpar ignore bulk_q1 bulk_q2 "
        "hgen rwen slnten rylen").split()
OFFSET = "source_pid: 1\n    element_type: %s\n    thickness: 1.0\n    offset_direction: +z\n    connection_mode: tied\n" + CARD
INDENT = "target_pid: 1\n    plane: xy\n    direction: -z\n    depth: 0.5\n    r1: 0.5\n    r2: 1.0\n    bottom_ratio: 0.0\n    stress: true\n" + SHAPE
SHELLS, BOLT, STACK = "examples/formstrain/bent_shell.k", "examples/cnrb2solid/bolt_simple.k", "examples/merge/three_layer.k"
# (이름, 단독 명령 · 없으면 "", assemble 의 type, 덱, 단독 YAML 의 op 몫, assemble 의 op 몫 · 없으면 단독과 같다, {칸: 양수 보기})
CASES = [
    ("stabilize", "stabilize", "", "box.k", "stabilize: explicit\nlevel: 3\n", None, {k: "1" for k in STAB}),
    ("stabilize level 0", "stabilize", "", "box.k", "stabilize: explicit\nlevel: 0\n", None, {"tssfac": "0.8", "hgen": "2"}),
    ("database", "database", "database", "box.k", "preset: drop\n", None, {"dt": "0.002", "dt_plot": "0.05", "dt_thdt": "0.003", "dt_dump": "500"}),
    ("cnrb2solid", "cnrb2solid", "cnrb2solid", BOLT, "E: 200000.0\nPR: 0.3\nRHO: 7.85e-9\n", None, {"num_circum_nodes": "12", "head_offset_r": "1.5"}),
    ("matdb", "matdb", "matdb", "box.k", "mat_type: MAT_ELASTIC\nmaterials:\n  - mid: 1\n    match: \"SUS304\"\n", "mat_type: MAT_ELASTIC\n    materials:\n      - mid: 1\n        match: \"SUS304\"\n",
     {"damping_target_freq_hz": "100", "damping_freq_hz": "100"}),
    ("restack", "restack", "restack", "box.k", "target_pid: 1\n    direction: z\n    element_type: solid\n" + LAYERS, "", {"element_size": "0.25"}),
    ("offset 솔리드", "offset", "offset", "box.k", OFFSET % "solid", "", {"new_pid": "10", "new_secid": "10", "new_mid": "10", "node_id_max": "500", "element_id_max": "80"}),
    ("offset 셸", "offset", "offset", "box.k", OFFSET % "shell", "", {"shell_thickness": "0.8"}),
    ("convert", "convert", "hex20", "box.k", "target_pid: 1\n", "", {"elform": "23"}),
    ("indent", "indent", "indent", SHELLS, INDENT, "", {"shell_thickness": "0.8"}),
    ("formstrain", "formstrain", "formstrain", SHELLS, "target_pid: 1\n", "", {"shell_thickness": "0.8"}),
    ("merge", "", "merge", STACK, "", "pids: [1, 2, 3]\n    direction: z\n", {"new_pid": "10", "new_mid": "10", "layers": "2", "tolerance": "0.001"}),
    ("control 점성", "", "control", "box.k", "", "hgen: 2\n", {"q1": "1.4", "q2": "0.05"}),
    ("control", "", "control", "box.k", "", "q1: 1.4\n", {"endtime": "0.5", "tssfac": "0.8", "ihq": "4"}),
]
SAID = {"damping_freq_hz": "damping_target_freq_hz"}   # 글에 나오는 이름이 적은 이름과 다른 칸


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-110s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-700:]))


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b, d = os.path.abspath(sys.argv[1]), tempfile.mkdtemp(prefix="negi_")

    def call(cmd, text, name="c.yaml"):
        open(os.path.join(d, name), "w", encoding="utf-8").write(text)
        p = subprocess.run([b, cmd, name], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
        return p.returncode, p.stdout + p.stderr

    def clean():
        for f in os.listdir(d):
            if f.startswith("out"):
                p = os.path.join(d, f)
                shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)

    def made():
        got = {}
        for r, _, fs in os.walk(d):
            for f in fs:
                p = os.path.relpath(os.path.join(r, f), d)
                if p.startswith("out"):
                    got[p] = re.sub(rb"\$ Date: [^\r\n]*", b"", open(os.path.join(d, p), "rb").read())
        return got

    def run(case, whole, keys, layer=()):
        """그 사례에 keys 를 적어 돌린다 — (rc, 산출, 음수 말, 로그)"""
        _, alone, kind, deck, body, inner, _ = case
        clean()
        body = body if not whole or not inner else inner
        body = body.replace("@L@", "".join("        %s: %s\n" % kv for kv in layer))
        nested = whole or (alone in ("restack", "offset", "convert", "indent", "formstrain"))   # 단독도 operations 꼴로 읽는 op
        extra = "".join("%s%s: %s\n" % ("    " if nested else "", k, v) for k, v in keys)
        if not nested:
            text = "model: %s\noutput: out.k\n%s%s" % (deck, body, extra)
        else:
            if whole and not inner and alone in ("database", "cnrb2solid"):
                body = "".join("    " + l + "\n" for l in body.splitlines()).lstrip()
            text = "base_model: %s\noutput: out\ndynain_embed: true\noperations:\n  - type: %s\n    %s%s" % (deck, kind, body, extra)
        rc, log = call("assemble" if whole else alone, text)
        return rc, made(), [l.strip() for l in log.splitlines() if "음수는 쓰지 않는다" in l], log

    try:
        for f in (SHELLS, BOLT, STACK):
            os.makedirs(os.path.join(d, os.path.dirname(f)), exist_ok=True)
            shutil.copy(os.path.join(REPO, f), os.path.join(d, f))
        call("generate", BOX, "box.yaml")
        p = subprocess.run([b, "generate", "box", "box.yaml"], cwd=d, capture_output=True, text=True)
        assert os.path.exists(os.path.join(d, "box.k")), p.stdout + p.stderr
        for case in CASES:
            name, alone, kind, keys = case[0], case[1], case[2], case[6]
            for whole in [w for w in (False, True) if (kind if w else alone)]:
                at = "%s(%s)" % (name, "assemble" if whole else "단독")
                base = run(case, whole, [])
                check("%s — 칸을 적지 않은 산출이 있다 · 음수 말이 없다" % at, base[0] == 0 and base[1] and not base[2], base[3])
                for k, good in keys.items():
                    r, p = run(case, whole, [(k, "-5")]), run(case, whole, [(k, good)])
                    said = " %s: -5 — " % SAID.get(k, k)
                    check("G-1 ★%s %s: -5 — [WARN] 한 줄 · 산출은 적지 않은 것과 같다" % (at, k),
                          r[0] == 0 and r[1] == base[1] and len(r[2]) == 1 and "[WARN]" in r[2][0] and said in r[2][0], (r[0], r[1] == base[1], r[2], r[3][-400:]))
                    check("G-3 %s %s: %s — 음수 말이 없다" % (at, k, good), not p[2], (p[0], p[2], p[3][-300:]))
                together = [k for k in keys if k not in SAID and k not in ("node_id_max", "element_id_max")]
                if len(together) > 1:
                    r = run(case, whole, [(k, "-1.0" if k in ("tssfac", "qh") else "-1") for k in together])
                    check("G-2 ★%s 의 칸 %d 이 모두 음수 — 한 줄에 모두 · 산출은 적지 않은 것과 같다" % (at, len(together)),
                          r[0] == 0 and r[1] == base[1] and len(r[2]) == 1 and all(" %s: -1" % k in r[2][0] for k in together), (r[0], r[1] == base[1], r[2], r[3][-400:]))

        stab, ctrl, db, stack = CASES[0], CASES[-1], CASES[2], CASES[5]
        for v in ("-1", "-2"):
            base, r = run(stab, False, [("level", "0"), ("wrpang", "15")]), run(stab, False, [("level", "0"), ("wrpang", "15"), ("irnxx", v)])
            check("G-4 stabilize irnxx: %s — 뜻이 있는 음수다 · 말이 없다" % v, r[0] == 0 and not r[2], (r[0], r[2], r[3][-300:]))
        level0 = [("level", "0"), ("wrpang", "15")]
        base, r = run(stab, False, level0), run(stab, False, level0 + [("irnxx", "-3")])
        check("G-6 ★stabilize irnxx: -3 — 뜻이 없는 음수라 쓰지 않는다고 말한다 · 산출은 적지 않은 것과 같다", r[0] == 0 and r[1] == base[1] and len(r[2]) == 1 and " irnxx: -3 — " in r[2][0], (r[0], r[1] == base[1], r[2]))
        once, r = run(stab, False, level0 + [("ihq", "4")]), run(stab, False, level0 + [("ihq", "-1"), ("ihq", "4")])
        check("G-6 ★stabilize ihq: -1 뒤에 ihq: 4 — 쓰인 값이 양수라 음수 말이 없다", r[0] == 0 and r[1] == once[1] and not r[2], (r[0], r[1] == once[1], r[2]))
        r = run(stab, False, level0 + [("qh", "-3"), ("ihq", "-1"), ("ihq", "-2"), ("hgen", "-4")])
        check("G-6 stabilize — 두 번 적은 음수는 뒤의 값으로 한 번만", len(r[2]) == 1 and " qh: -3 · ihq: -2 · hgen: -4 — " in r[2][0], r[2])
        solid = next(c for c in CASES if c[0] == "offset 솔리드")
        for whole in (False, True):
            base, r = run(solid, whole, []), run(solid, whole, [("shell_thickness", "-1")])
            check("G-6 ★offset(%s) solid 에 shell_thickness: -1 — 쓰지 않는 칸이라고 말한다" % ("assemble" if whole else "단독"),
                  r[0] == 0 and r[1] == base[1] and len(r[2]) == 1 and "새 셸의 두께로" not in r[2][0] and "셸을 짓지 않아" in r[2][0], (r[0], r[2]))
        base, r = run(ctrl, True, []), run(ctrl, True, [("dt2ms", "-1.0e-7")])
        check("G-4 control dt2ms: -1.0e-7 — 뜻이 있는 음수다 · 말이 없고 산출에 들어간다", r[0] == 0 and not r[2] and r[1] != base[1], (r[0], r[2], r[3][-300:]))

        base, r = run(db, True, []), run(db, True, [("dt", "0")])
        said = [l for l in r[3].splitlines() if "[WARN] [database] dt: 0 은 쓰지 않는다" in l]
        check("G-5 ★database(assemble) dt: 0 — [WARN] 한 줄 · 산출은 적지 않은 것과 같다", r[0] == 0 and len(said) == 1 and r[1] == base[1], (r[0], said, r[3][-300:]))
        r = run(db, False, [("dt", "0")])
        check("G-5 database(단독) dt: 0 — 적은 0 을 그대로 쓴다(Vol_I — 0 은 내지 않음) · 말이 없다", r[0] == 0 and not r[2] and b"*DATABASE_GLSTAT" in r[1].get("out.k", b"") and
              r[1] != run(db, False, [])[1], (r[0], r[2], r[3][-300:]))

        for whole in (False, True):   # 층 안의 요소 수
            base, r = run(stack, whole, []), run(stack, whole, [], [("num_elements", "-5")])
            check("G-1 ★restack(%s) layers[].num_elements: -5 — [WARN] 한 줄 · 산출은 적지 않은 것과 같다" % ("assemble" if whole else "단독"),
                  r[0] == 0 and r[1] == base[1] and len(r[2]) == 1 and "layers[1].num_elements: -5 · layers[2].num_elements: -5" in r[2][0], (r[0], r[1] == base[1], r[2], r[3][-300:]))

        # 단독 merge — 묶음의 layers · battery — 세 칸
        text = "model: %s\noutput: out.k\ndirection: z\nmerge:\n  - pids: [1, 2, 3]\n%%s" % STACK
        clean(), call("merge", text % "")
        base = made()
        clean()
        rc, log = call("merge", text % "    layers: -5\n")
        said = [l for l in log.splitlines() if "[merge] layers: -5 — 음수는 쓰지 않는다" in l]
        check("G-1 ★merge(단독) layers: -5 — [WARN] 한 줄 · 산출은 적지 않은 것과 같다", rc == 0 and base and made() == base and len(said) == 1, (rc, said, log[-300:]))
        cell = "output: out\nmodel_type: stacked\ntier: 0\nphase: 1\nmode: swell\nsolid_electrode: true\n%sgeometry:\n  n_unit_cells: 1\n%s"
        for keys, inner, said in (("", "", None), ("pouch_expand_ratio: -0.01\n", "", "pouch_expand_ratio: -0.01"), ("target_thickness: -5\n", "", "target_thickness: -5"),
                                  ("", "  capacity: -5\n", "geometry.capacity: -5")):
            clean()
            rc, log = call("battery", cell % (keys, inner))
            lines = [l for l in log.splitlines() if "음수는 쓰지 않는다" in l]
            if said is None:
                base = made()
                check("battery(단독) — 칸을 적지 않은 산출이 있다 · 음수 말이 없다", rc == 0 and base and not lines, (rc, log[-400:]))
            else:
                check("G-1 ★battery(단독) %s — [WARN] 한 줄 · 산출은 적지 않은 것과 같다" % said, rc == 0 and made() == base and len(lines) == 1 and " %s — " % said in lines[0], (rc, lines, log[-300:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d — %d 항" % (len(FAILS), N[0]))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % N[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
