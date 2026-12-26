#!/usr/bin/env python3
# 설정 리더의 참 · 거짓 칸이 한 규칙(true · yes · on · 1 / false · no · off · 0, 대소문자 무관)으로 읽고 못 읽으면 rc 1 로 멈추는지 쓸어 보는 회귀 시험
"""참 · 거짓 칸 한 규칙(2026-12-26).

왜 이 시험이 있나.
  수 칸은 값 전체가 수일 때만 받는다(12-12 Q3 · 12-19 U4). 참 · 거짓 칸은 자리마다 달랐다 — 소문자 「true · yes · 1」 만 참으로 보고 나머지(`True` · `on` · 오타 `ture`)를
  모두 거짓으로 떨어뜨리는 자리가 40 곳 남짓이었다(rc 0 · 말 없음). `finite_strain: True` 는 끈 것과 같은 덱을 냈다. 이제 모두 `yamlBool` 한 자리를 지난다.

무엇을 보나.
  S 사례 전수 — 자리마다 `flase` → rc 1 · 「<키> 를 참 · 거짓으로 읽지 못했다」 · 산출 없음.
  T 같은 값의 다른 적기 — `True` · `on` · `YES` · `"true"` 는 `true` 와, `False` · `Off` · `no` 는 `false` 와 바이트까지 같은 산출(끄고 켠 산출이 다른 자리만 고른다).
  B 값을 적지 않은 칸(`key:` · `~` · `null`)은 안 준 것 — 그 키가 없는 설정과 같은 산출(글 칸과 같은 규칙. 예전엔 기본이 켬인 칸이 말없이 꺼지는 자리가 있었다).

usage: test_yaml_switch_values.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

FAILS, OKS = [], []
HERE = os.path.dirname(os.path.abspath(__file__))
DECK = os.path.normpath(os.path.join(HERE, "..", "..", "examples", "indent", "small", "block.k"))
M = "model: m.k\noutput: o.k\n"
A = "base_model: m.k\noutput: o\noperations:\n  - type: "
BAT = "output: o\nmodel_type: stacked\ntier: -1\n"
MAP = "bent: m.k\nflat: m.k\noutput: o.k\n"
# (명령, 설정 틀 — %s 자리에 「키: 값」 한 줄, 키들). squeeze · generate-var 는 산출 이름을 인자로도 받는다
SITES = [
    ("tetremesh", M + "target_pids: [1]\n%s\n", "report_only iterate"),
    ("tetremesh", M + "target_pids: [1]\niterate:\n  %s\n", "keep_best"),
    ("tetremesh", M + "target_pids: [1]\npatch:\n  %s\n", "preserve_multi_material"),
    ("tetremesh", M + "target_pids: [1]\nimprove:\n  %s\n", "allow_subdivide"),
    ("database", M + "ascii:\n  %s\n", "glstat matsum"),
    ("database", M + "binary:\n  %s\n", "d3plot d3thdt"),
    ("stackwrap", "bent_shell: m.k\nflat_stack: m.k\noutput: o.k\n%s\n", "shift"),
    ("indent", M + "target_pid: 1\nface: z_max\ndepth: 0.1\n%s\n", "stress"),
    ("warpage", M + "target_pid: 1\ndat_file: w.dat\n%s\n", "finite_strain debug"),
    ("offset", M + "target_pid: 1\nthickness: 0.1\n%s\n", "use_local_normals"),
    ("explicit", M + "%s\n", "keep_dr_curves"),
    ("implicit", M + "%s\n", "stab arc_length fix_shell_elform keep_dr_curves strip"),
    ("stabilize", M + "%s\n", "confirm_erosion"),
    ("matdb", M + "%s\n", "thermal damping_apply_to_all_parts"),
    ("matdb", M + "materials:\n  - %s\n", "thermal"),
    ("matdb", M + "materials:\n  - match: a\n    %s\n", "thermal"),
    ("meshfix", M + "pid: 1\n%s\n", "optimize_netgen quality_check polish preview"),
    ("meshfix", M + "pid: 1\ngmsh:\n  %s\n", "optimize_netgen"),
    ("meshfix", M + "pid: 1\nquality:\n  %s\n", "polish"),
    ("cclip", M + "%s\n", "report free_output"),
    ("cclip", M + "clips:\n  - pid: 1\n    %s\n", "auto match_mass"),
    ("generate-var", "type: flat\noptions:\n  %s\n", "center_at_origin"),
    ("generate-var", "type: curved\noptions:\n  %s\n", "center_at_origin"),
    ("map", MAP + "%s\n", "parallel force_positive flip_x flip_y flip_z flip_input_x flip_input_y flip_input_z"),
    ("map", MAP + "prestress:\n  %s\n", "enabled csv"),
    ("squeeze", "%s\nparts:\n  - pid: 1\n    eps_x: 0.01\n", "strain_mode"),
    ("squeeze", "parts:\n  - pid: 1\n    eps_x: 0.01\nrelax:\n  %s\n", "enabled d3drlf"),
    ("relax", M + "%s\n", "d3drlf fix_shell_elform strip"),
    ("modal", M + "%s\n", "fix_shell_elform keep_dr_curves strip"),
    ("modelmeta", M + "%s\n", "detect db_mid_fallback"),
    ("section", M + "%s\n", "isotropic svg"),
    ("stackdiagram", M + "%s\n", "force"),
    ("surfview", M + "%s\n", "wire"),
    ("battery", BAT + "%s\n", "hold airbag_fill no_pcm core_fill no_impactor all_shell solid_electrode em_randles merge_cc no_thermal no_fixture core_void use_dynain"),
    ("battery", BAT + "swelling:\n  %s\n", "enabled sei_enabled"),
    ("battery", BAT + "pouch:\n  %s\n", "dome_cap"),
    ("battery", BAT + "wound:\n  %s\n", "flat"),
    ("contact", M + "contacts:\n  - action: create\n    type: AUTOMATIC_SURFACE_TO_SURFACE\n    master: {pid: 1}\n    slave:\n      pid: 1\n      %s\n", "as_segment facing"),
    ("contact", M + "contacts:\n  - action: detect\n    %s\n", "auto_create subtract_existing"),
    ("contact", M + "contacts:\n  - action: convert\n    %s\n", "facing"),
    ("matswap", M + "swaps:\n  - %s\n", "swap_all"),
    ("matswap", M + "swaps:\n  - bundle: b.k\n    %s\n", "swap_all"),
    ("matswap", M + "bundle: b.k\n%s\n", "swap_all"),
    ("assemble", A + "matdb\n    %s\n", "thermal damping_apply_to_all_parts"),
    ("assemble", A + "matdb\n    materials:\n      - match: a\n        %s\n", "thermal"),
    ("assemble", A + "contact\n    contacts:\n      - action: create\n        slave:\n          pids: [1]\n          %s\n", "as_segment facing"),
    ("assemble", A + "contact\n    contacts:\n      - action: detect\n        %s\n", "auto_create subtract_existing"),
    ("assemble", A + "replace\n    target_pid: 1\n    %s\n", "prestress flip_input_x flip_input_y flip_input_z flip_x flip_y flip_z"),
    ("assemble", A + "indent\n    target_pid: 1\n    %s\n", "stress"),
    ("assemble", A + "extract_surface\n    target_pid: 1\n    %s\n", "mid_surface midsurface"),
    ("assemble", A + "warpage\n    target_pid: 1\n    %s\n", "finite_strain debug"),
    ("assemble", A + "offset\n    target_pid: 1\n    %s\n", "use_local_normals"),
    ("assemble", A + "matswap\n    %s\n", "swap_all"),
    ("assemble", A + "control\n    %s\n", "energy"),
    ("assemble", A + "database\n    %s\n", "extent"),
    ("assemble", A + "fillet\n    target_pid: 1\n    %s\n", "fix_jacobian"),
    ("assemble", A + "battery\n    %s\n", "use_include"),
]
# (이름, 명령, 설정 틀, 산출) — 켜고 끈 산출이 다른 자리
SAME = [
    ("relax d3drlf", "relax", M + "d3drlf: %s\n"),
    ("implicit stab", "implicit", M + "level: 1\nstab: %s\n"),
    ("stabilize confirm_erosion", "stabilize", M + "level: 0\nerode: 1\nconfirm_erosion: %s\n"),
    ("control energy", "assemble", A + "control\n    energy: %s\n    osu: 1\n"),
    ("matdb thermal", "matdb", M + "mat_type: MAT_ELASTIC\nthermal: %s\n"),
    ("database ascii", "database", M + "ascii:\n  matsum: %s\n  glstat: true\n"),
    ("indent stress", "indent", M + "target_pid: 1\nplane: xy\ndirection: -z\ndepth: 0.2\nr1: 0.5\nr2: 1.0\nstress: %s\nshape:\n  type: polygon\n  points:\n    - [3, 3]\n    - [7, 3]\n    - [7, 7]\n    - [3, 7]\n"),
    ("extract_surface mid_surface", "assemble", A + "extract_surface\n    target_pid: 1\n    face: top\n    thickness: 0.1\n    output_pid: 9\n    mid_surface: %s\n"),
    ("battery no_pcm", "battery", BAT + "no_pcm: %s\n"),
]


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    if not cond:
        print("  %-100s FAIL" % name)
    return cond


def run(binary, d, cmd, text):
    """→ (rc, 글, {산출 이름: 바이트})."""
    shutil.copy2(DECK, os.path.join(d, "m.k"))
    with open(os.path.join(d, "x.yaml"), "w") as f:
        f.write(text)
    args = {"squeeze": ["m.k", "x.yaml", "o"], "generate-var": ["x.yaml", "o.k"]}.get(cmd, ["x.yaml"])
    p = subprocess.run([binary, cmd] + args, cwd=d, capture_output=True, text=True, timeout=300, errors="replace")
    made = {}
    for root, _, files in os.walk(d):
        for n in files:
            if n not in ("m.k", "x.yaml"):
                made[os.path.relpath(os.path.join(root, n), d)] = open(os.path.join(root, n), "rb").read()
    return p.returncode, p.stdout + p.stderr, made


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    base = tempfile.mkdtemp(prefix="sw_")
    todo = [(c, t, k) for c, t, keys in SITES for k in keys.split()]

    def one(i):
        c, t, k = todo[i]
        d = os.path.join(base, "s%d" % i)
        os.mkdir(d)
        got = run(binary, d, c, t % (k + ": flase"))
        shutil.rmtree(d, ignore_errors=True)
        return got

    try:
        with ThreadPoolExecutor(8) as ex:
            for (c, t, k), (rc, out, made) in zip(todo, ex.map(one, range(len(todo)))):
                check("S %s · %s: flase" % (c, k), rc == 1 and not made and "%s 를 참 · 거짓으로 읽지 못했다" % k in out and "Unhandled" not in out, (rc, list(made), out[-300:]))

        def spelled(job):
            i, (name, c, t), v = job
            d = os.path.join(base, "t%d" % i)
            os.mkdir(d)
            return name, v, run(binary, d, c, t % v if v != "(없음)" else "".join(l for l in t.splitlines(True) if "%s" not in l))
        jobs = [(i, s, v) for i, (s, v) in enumerate((s, v) for s in SAME for v in ("true", "false", "True", "on", "YES", '"true"', "1", "False", "Off", "no", "0", "(없음)", "", "~", "null"))]
        with ThreadPoolExecutor(8) as ex:
            got = {(n, v): r for n, v, r in ex.map(spelled, jobs)}
        strip = lambda made: {n: b"\n".join(l for l in b.split(b"\n") if b"Generated" not in l and b"Date" not in l) for n, b in made.items()}
        for name, _, _ in SAME:
            on, off = got[(name, "true")], got[(name, "false")]
            if not check("T %s — 켠 산출과 끈 산출이 있고 다르다" % name, on[0] == off[0] == 0 and on[2] and strip(on[2]) != strip(off[2]), (on[0], off[0], on[1][-300:])):
                continue
            for v in ("True", "on", "YES", '"true"', "1"):
                check("T %s: %s 은 true 와 같은 산출" % (name, v), got[(name, v)][0] == 0 and strip(got[(name, v)][2]) == strip(on[2]), got[(name, v)][1][-200:])
            for v in ("False", "Off", "no", "0"):
                check("T %s: %s 은 false 와 같은 산출" % (name, v), got[(name, v)][0] == 0 and strip(got[(name, v)][2]) == strip(off[2]), got[(name, v)][1][-200:])
            for v in ("", "~", "null"):
                check("B %s: 「%s」 은 안 준 것과 같은 산출" % (name, v), got[(name, v)][0] == 0 and strip(got[(name, v)][2]) == strip(got[(name, "(없음)")][2]), got[(name, v)][1][-200:])
    finally:
        shutil.rmtree(base, ignore_errors=True)
    print("참 · 거짓 칸 — %d OK · %d FAIL" % (len(OKS), len(FAILS)))
    for f in FAILS[:40]:
        print("  FAIL", f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
