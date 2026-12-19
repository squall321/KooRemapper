#!/usr/bin/env python3
# assemble · 앞 단독 열셋 밖의 설정 리더(load · boundary · rbe · matdb · database · contact … 서른다섯)의 수 칸도 값 전체가 수일 때만 받는지 쓸어 보는 회귀 시험(U4)
"""수 칸 한 규칙 — 남은 설정 리더(2026-12-19 · 사용자 결정 U4 · Q3 · Q5 · 12-13 빈 인자 null).

왜 이 시험이 있나.

  12-12 Q3 은 두 리더(AssemblyConfigReader · standalone_ops 열셋)의 수 칸을 「값 전체가 수」 로 묶었고, 12-14 U4 는 「다음 물결에서 같은 규칙으로
  넓힌다(말뭉치 대조 먼저)」 였다. 그 밖 리더는 칸마다 try { std::stoi · std::stod } catch(...) {} · atof · (int)stod 로 앞머리 수만 읽거나(「1,5」
  → 1 · 「10abc」 → 10 · 정수 칸의 「1.5」 → 1) 못 읽은 값을 기본값으로 떨어뜨렸고(rc 0), 목록 칸은 못 읽는 칸을 말없이 버렸다(「[1, 2x]」 → [1]).
  빈 값(`key:`)은 리더마다 기본값 · 「Unhandled error: stoi」 로 갈렸다. 이제 수 칸은 리더마다 「<키> 를 수로 읽지 못했다 — '<값>'」(목록 꼴이
  틀리면 「<키> 를 수 목록으로 읽지 못했다」) 와 rc 1 · 산출 없음이다(cnrb2spring · applyfold 묶음 파일은 제 글 그대로 — 받는 값만 같은 규칙).

무엇을 보나.
  S 사례 전수 × 변형 하나 — 리더가 수를 읽는 자리마다 실수 칸은 「1,5」, 정수 칸은 「1.5」, 정수 목록은 「[1, 2x]」 · 「[2x, 1]」, 블록 목록 항목은 「- 2x」,
    수 둘 · 셋 목록은 괄호 꼴의 수 아닌 원소 → rc 1 · 글 · 산출 없음 · 「Unhandled error」 아님.
  N 빈 값(null) — 리더마다 수 칸 하나 이상의 `key:` · `key: ~` → rc 1 · 같은 글(2026-12-13 결정 「사람이 손으로 쓴 YAML 의 key:(값 빠뜨림)는 rc 1」).
    글 칸의 빈 값(`output:` 뒤 다른 키)은 예전처럼 「안 준 것」 이다.
  E extract-parts parts — `[1, null]` · `[1, x]` · 값도 항목도 없는 `parts:` · 괄호 없는 `parts: 3` · 블록 「- x」 · 값 없는 대시 줄 → rc 1 ·
    「[extract-parts] parts 를 수(목록으)로 읽지 못했다」(예전엔 말없이 버렸다 — part_titles 와 함께면 rc 0).
  T 받는 꼴 — 따옴표 · 뒤 주석 · 지수 꼴 · 부호는 그대로 받는다(리더 몇 · rc 는 예전과 같다).
  V 정수 칸의 int 범위 밖 · inf · nan(cnrb2spring 은 예전에 inf · nan · 범위 밖을 받았다) → rc 1.
  시작 판(8ebc61a9)에서 S · N · E · V 는 모두 빨강(rc 0 산출 · 다른 까닭의 rc 1 — 글 없음).

usage: test_yaml_number_strict_ops.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
HERE = os.path.dirname(os.path.abspath(__file__))
DECK = os.path.normpath(os.path.join(HERE, "..", "..", "examples", "indent", "small", "block.k"))
BAD = {"r": "1,5", "i": "1.5", "L": "[1, 2x]", "L1": "[2x, 1]", "B": "2x", "P2": "[0.5, 1x]", "P3": "[0, 0, 1x]"}
INPUTS = {"m.k", "x.yaml", "g.yaml", "c.csv"}


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    if not cond:
        print("  %-100s FAIL" % name)
    return cond


def pairs(s):
    t = s.split()
    return list(zip(t[0::2], t[1::2]))


M = "model: m.k\noutput: o.k\n"
# (명령, 설정 틀(@ 자리에 「키: 값」 한 줄 — 들여쓰기 그대로), 키 · 형 목록, 글 꼴)
#   글 꼴 — std: 「<키> 를 수로 읽지 못했다」(목록 꼴이면 「수 목록으로」) · cg: cnrb2spring 제 글 · af: applyfold 묶음 파일 제 글
SITES = [
    ("load", M + "loads:\n  - part: 1\n    @\n", "value r angle r set_id i contact_id i"),
    ("boundary", M + "boundaries:\n  - part: 1\n    @\n", "angle r set_id i dofx i dofy i dofz i dofrx i dofry i dofrz i"),
    ("rbe", M + "rbe:\n  - part: 1\n    @\n", "angle r"),
    ("matdb", M + "@\n", "damping_alpha_scale r damping_alpha_floor r damping_target_freq_hz r damping_freq_hz r"),
    ("matdb", M + "materials:\n  - match: a\n    @\n", "mid i"),
    ("matdb", M + "materials:\n  - @\n", "mid i"),
    ("database", M + "@\n", "dt r dt_plot r dt_thdt r dt_dump r"),
    ("database", M + "extent:\n  @\n", "neiph i neips i maxint i strflg i sigflg i epsflg i rltflg i engflg i cmpflg i"),
    ("contact", M + "contacts:\n  - action: create\n    slave:\n      @\n", "pids L"),
    ("optimize", M + "@\n", "tssfac r pid i pids L"),
    ("stabilize", M + "@\n", "level i tssfac r erode i ihq i qh r osu i inn i esort_solid i esort_shell i bwc i miter i irnxx i wrpang r "
                             "orien i shlthk i enmass i islchk i xpene r nsbcs i soft i sbopt i depth i maxpar r ignore i bulk_q1 r "
                             "bulk_q2 r hgen i rwen i slnten i rylen i"),
    ("ale", M + "@\n", "fsi_pids L elform i dct i nadv i meth i ctype i direc i nquad i pfac r"),
    ("ale", M + "ale_parts:\n  - material: air\n    @\n", "pid i"),
    ("ale", M + "detonation:\n  @\n", "pid i x r y r z r lt r"),
    ("relax", M + "@\n", "level i drterm r endtime r nrcyck i drtol r drfctr r tssfdr r irelal i edttl r"),
    ("implicit", M + "@\n", "level i endtime r dctol r ectol r dt0 r dtmax r nsolvr i kfail i lsolvr i rctol r stab_scale r"),
    ("modal", M + "@\n", "nmode i fmin r fmax r center r eigmth i solver i"),
    ("hfdamp", M + "@\n", "dt_target r cdamp r fhigh_ratio r tssfac r"),
    ("cnrb2solid", M + "@\n", "E r PR r pr r RHO r rho r radius_scale r num_circum_nodes i inner_radius_ratio r z_tolerance r "
                              "r_tolerance r head_offset_r r head_thickness r"),
    ("meshfix", M + "pid: 1\n@\n", "lc_target r lc_min r lc_max r min_dt r density r E r nu r min_layers_thin i decay_factor r "
                                   "snap_tolerance r optimize_passes i warn_min_jac r refine_surface i smooth_surface i polish_jac r "
                                   "polish_max_iter i"),
    ("meshfix", M + "@\n", "pid i"),
    ("meshfix", M + "pid: 1\nmaterial:\n  @\n", "min_dt r density r E r nu r"),
    ("tetremesh", M + "@\n", "target_pids L element_ids L"),
    ("tetremesh", M + "selection:\n  @\n", "ring_expand i element_ids L"),
    ("tetremesh", M + "iterate:\n  @\n", "max_iterations i quality_target r convergence_tol r"),
    ("tetremesh", M + "quality:\n  @\n", "min_jacobian r max_aspect_ratio r"),
    ("tetremesh", M + "patch:\n  @\n", "ring_expand i surface_flatness_deg r surface_move_tolerance r"),
    ("tetremesh", M + "improve:\n  @\n", "laplacian_iters i max_outer_iters i"),
    ("tetremesh", M + "tetgen:\n  @\n", "quality_ratio r min_dihedral_deg r"),
    ("squeeze", "parts:\n  - pid: 1\n    @\n", "pid i eps_x r eps_y r eps_z r swelling r"),
    ("squeeze", "parts:\n  - @\n", "pid i"),
    ("squeeze", "parts:\n  - pid: 1\nmaterial:\n  @\n", "E r nu r"),
    ("squeeze", "parts:\n  - pid: 1\nrelax:\n  @\n", "level i drterm r endtime r nrcyck i drtol r drfctr r tssfdr r irelal i edttl r"),
    ("generate box", "output: o.k\n@\n", "lx r ly r lz r nx i ny i nz i rho r E r nu r mid i secid i pid i"),
    ("generate-var", "type: flat\nelements_j: 2\n@\n", "elements_k i"),
    ("generate-var", "type: flat\nreference:\n  dimensions:\n    @\n", "length_i r length_j r length_k r"),
    ("generate-var", "type: flat\nvariable_density:\n  zone1_dense_start:\n    @\n", "length r num_elements i"),
    ("generate-var", "type: curved\n@\n", "elements_along_curve i elements_j i elements_k i"),
    ("generate-var", "type: curved\ncross_section:\n  @\n", "width r thickness r"),
    ("generate-var", "type: curved\ncenterline_points:\n  - [0, 0]\n  - @@\n", "centerline_points P2"),
    ("map", "bent: m.k\nflat: m.k\noutput: o.k\n@\n", "bbox_align_max_drift r"),
    ("map", "bent: m.k\nflat: m.k\noutput: o.k\nprestress:\n  @\n", "E r nu r"),
    ("merge", M + "direction: z\nmerge:\n  - pids: [1, 2]\n    @\n", "layers i"),
    ("merge", M + "direction: z\nmerge:\n  - @\n", "pids L"),
    ("matswap", M + "bundle: b.k\n@\n", "pid i pids L mid i mids L tssfac r"),
    ("matswap", M + "swaps:\n  - bundle: b.k\n    @\n", "pid i pids L mid i mids L"),
    ("cclip", M + "@\n", "attach_tol r"),
    ("cclip", M + "material:\n  @\n", "E r nu r rho r sigy r"),
    ("cclip", M + "calibration:\n  @\n", "operating_deflection r tolerance r t_min r t_max r curve P2L"),
    ("cclip", M + "clips:\n  - match_part: a\n    @\n", "pid i free_height r overtravel r width r thickness r n_arc i n_flat i "
                                                     "n_width i n_thick i elform i"),
    ("cclip", M + "clips:\n  - match_part: a\n    profile:\n      @\n", "flat_bottom r flat_top r radius r tip_rise r"),
    ("refshell", "curve: c.csv\noutput: o.k\n@\n", "width r divisions i width_divisions i thickness r rho r E r nu r pid i secid i mid i"),
    ("foldsurface", "output: o.csv\n@\n", "arc_length r fold_angle r min_radius r points i"),
    ("section", M + "@\n", "max_parts i width i height i at r"),
    ("surfview", M + "@\n", "azimuth r elevation r width i height i max_parts i"),
    ("stackdiagram", M + "@\n", "width i height i max_parts i min_bar_px r enclosure_min_inside i"),
    ("stackwrap", "bent_shell: m.k\nflat_stack: m.k\noutput: o.k\n@\n", "thickness r"),
    ("linkage-fit", "reference: m.k\nfolded: m.k\noutput: o.yaml\n@\n", "angle_tol r pivot_tol r"),
    ("modelmeta", M + "@\n", "gap_tol r normal_angle r max_edges i"),
]
BAT = [   # battery — (구역 머리, 키 · 형)
    ("", "tier r phase i displacement r ramp_time r plate_gap r solid_elform i pouch_expand_ratio r termination_time r timestep_safety r "
         "dt2ms r output_interval r external_pressure r dr_tolerance r dr_endtim r dr_factor r dr_nrcyck i pouch_gap r target_thickness r "
         "layer_gap_frac r"),
    ("geometry", "cell_width r cell_height r n_unit_cells i capacity r"),
    ("layer_thickness", "al_cc r cathode r separator r anode r cu_cc r sep_overhang r pouch r electrolyte_buffer r"),
    ("indenter", "radius r height r offset r cx r cy r n_circ i n_radial i length r nail_tip_length r nail_tip_radius r nail_shaft_radius r"),
    ("ground_plate", "thickness r gap r margin r n_elem i n_x i n_y i"),
    ("swelling", "soc r graphite_cte r nmc_cte r"),
    ("contact", "soft i sofscl_base r sofscl_power r sst_external r sst_self r depth i"),
    ("pouch", "r_fillet r n_fillet_segs i buf_x r buf_y r"),
    ("tabs", "width r height r pos_x_center r neg_x_center r"),
    ("pcm", "width r height r thickness r"),
    ("wound", "flat_ratio r n_winds i mandrel r mesh_size_path r layer_gap_frac r"),
    ("batch", "tiers RL phases L"),
]
BAT_MAT = [("al_cc", "E nu rho"), ("cu_cc", "E nu rho"), ("nmc_cathode", "rho G0 G_inf beta bulk E_elastic nu_elastic cte_intercalation"),
           ("graphite_anode", "rho G0 G_inf beta bulk E_elastic nu_elastic cte_intercalation"), ("separator", "rho E nu"),
           ("pouch", "rho E nu")]
BLOCK_LISTS = {"contact", "optimize", "ale", "merge", "matswap"}
GROUPS = "groups:\n  - parts: [1]\n    angle: 10\n    axis: [0, 0, 1]\n    pivot: [0, 0, 0]\n"


def bad_value(kind):
    return {"RL": "[0, 1x]", "P2L": "[[0.1, 5], [0.2, 1x]]"}.get(kind, BAD.get(kind, "1,5"))


def all_cases():
    out = []   # (꼬리, 명령, yaml, 키, 형, 글 꼴, 덧 파일)
    for cmd, tmpl, ks in SITES:
        for k, kind in pairs(ks):
            v = bad_value(kind)
            y = tmpl.replace("@@", v) if "@@" in tmpl else tmpl.replace("@", "%s: %s" % (k, v))
            out.append((cmd + " · " + k, cmd, y, k, kind, "std", {}))
            if kind == "L":   # 못 읽는 칸이 앞에 와도(쉼표 앞 칸 — 끝 칸과 다른 길)
                out.append((cmd + " · " + k + " 앞 칸", cmd, tmpl.replace("@", "%s: %s" % (k, BAD["L1"])), k, "L1", "std", {}))
            if kind == "L" and cmd in BLOCK_LISTS and "@@" not in tmpl:   # 블록 목록 항목(블록 꼴을 읽는 리더만)
                ind = " " * len(tmpl.split("@")[0].split("\n")[-1])   # 키의 열(앞의 「- 」 도 빈칸으로)
                yb = tmpl.replace("@", "%s:\n%s  - %s" % (k, ind, BAD["B"]))
                out.append((cmd + " · " + k + " 블록 항목", cmd, yb, k, "B", "std", {}))
    for sec, ks in BAT:
        for k, kind in pairs(ks):
            v = bad_value(kind)
            y = "output: o\nmodel_type: stacked\n" + ("%s: %s\n" % (k, v) if not sec else "%s:\n  %s: %s\n" % (sec, k, v))
            # contact.depth 는 이미 엄격한 칸 — 제 글 「contact.depth 는 정수 0 이상이다」(2026-11-22 · 3차 6판)
            out.append(("battery · " + (sec + "." if sec else "") + k, "battery", y, k, kind, "bd" if k == "depth" else "std", {}))
    for mat, ks in BAT_MAT:
        for k in ks.split():
            y = "output: o\nmodel_type: stacked\nmaterials:\n  %s:\n    %s: 1,5\n" % (mat, k)
            out.append(("battery · materials.%s.%s" % (mat, k), "battery", y, k, "r", "std", {}))
    cg = "model: m.k\noutput: o.k\n"
    for k, kind in pairs("gap r k_engage r k_axial r k_rot r curve_range r node_id_start i elem_id_start i card_id_start i target_pids L"):
        out.append(("cnrb2spring · " + k, "cnrb2spring", cg + "%s: %s\n" % (k, bad_value(kind)), k, kind, "cg", {}))
    for k, kind in pairs("parts L angle r slide r axis P3 pivot P3"):
        g = GROUPS
        if k == "parts": g = g.replace("parts: [1]", "parts: [1, 2x]")
        elif k == "angle": g = g.replace("angle: 10", "angle: 10deg")
        elif k == "slide": g = g + "    slide: 1,5\n"
        elif k == "axis": g = g.replace("axis: [0, 0, 1]", "axis: [0, 0, 1x]")
        else: g = g.replace("pivot: [0, 0, 0]", "pivot: [0, 0, 0x]")
        out.append(("applyfold 묶음 · " + k, "applyfold", "model: m.k\ngroups: g.yaml\noutput: o.k\n", k, kind, "af", {"g.yaml": g}))
    return out


NULLS = [   # (명령, yaml, 키) — 수 칸의 빈 값 · ~
    ("load", M + "loads:\n  - part: 1\n    value:\n    mode: force\n", "value"),
    ("boundary", M + "boundaries:\n  - part: 1\n    dofx: ~\n", "dofx"),
    ("matdb", M + "damping_alpha_scale:\n", "damping_alpha_scale"),
    ("database", M + "dt:\n", "dt"), ("database", M + "extent:\n  neiph: null\n", "neiph"),
    ("optimize", M + "tssfac:\n", "tssfac"), ("optimize", M + "pid:\n", "pid"),
    ("stabilize", M + "level:\n", "level"), ("stabilize", M + "tssfac: ~\n", "tssfac"),
    ("ale", M + "pfac:\n", "pfac"), ("relax", M + "level:\n", "level"), ("relax", M + "nrcyck: null\n", "nrcyck"),
    ("implicit", M + "level:\n", "level"), ("modal", M + "nmode:\n", "nmode"), ("hfdamp", M + "cdamp:\n", "cdamp"),
    ("cnrb2solid", M + "E:\n", "E"), ("meshfix", M + "pid: 1\nlc_target:\n", "lc_target"), ("tetremesh", M + "iterate:\n  quality_target:\n", "quality_target"),
    ("squeeze", "parts:\n  - pid: 1\n    eps_x:\n", "eps_x"), ("generate box", "output: o.k\nlx:\n", "lx"),
    ("generate-var", "type: curved\ncross_section:\n  width:\n", "width"), ("map", "bent: m.k\nflat: m.k\noutput: o.k\nprestress:\n  E:\n", "E"),
    ("merge", M + "direction: z\nmerge:\n  - pids: [1, 2]\n    layers:\n", "layers"), ("matswap", M + "bundle: b.k\ntssfac:\n", "tssfac"),
    ("cclip", M + "attach_tol:\n", "attach_tol"), ("refshell", "curve: c.csv\noutput: o.k\nwidth:\n", "width"),
    ("foldsurface", "output: o.csv\narc_length:\n", "arc_length"), ("section", M + "at:\n", "at"), ("surfview", M + "width:\n", "width"),
    ("stackdiagram", M + "width:\n", "width"), ("stackwrap", "bent_shell: m.k\nflat_stack: m.k\noutput: o.k\nthickness:\n", "thickness"),
    ("linkage-fit", "reference: m.k\nfolded: m.k\noutput: o.yaml\nangle_tol:\n", "angle_tol"), ("modelmeta", M + "gap_tol:\n", "gap_tol"),
    ("battery", "output: o\nmodel_type: stacked\ntier:\n", "tier"), ("battery", "output: o\nmodel_type: stacked\nindenter:\n  n_circ:\n", "n_circ"),
    ("battery", "output: o\nmodel_type: stacked\nlayer_thickness:\n  pouch:\n", "pouch"),
    ("cnrb2spring", "model: m.k\noutput: o.k\ngap:\n", "gap"),
]


def argv_of(binary, cmd):
    if cmd == "squeeze":
        return [binary, "squeeze", "m.k", "x.yaml", "o.k"]
    if cmd == "generate box":
        return [binary, "generate", "box", "x.yaml"]
    if cmd == "generate-var":
        return [binary, "generate-var", "x.yaml", "o.k"]
    return [binary, cmd, "x.yaml"]


def run(binary, root, cmd, yaml, extra=None):
    d = tempfile.mkdtemp(dir=root)
    shutil.copy(DECK, os.path.join(d, "m.k"))
    open(os.path.join(d, "x.yaml"), "w", encoding="utf-8").write(yaml)
    open(os.path.join(d, "c.csv"), "w").write("x,y\n0,0\n1,0\n2,1\n")
    for name, body in (extra or {}).items():
        open(os.path.join(d, name), "w", encoding="utf-8").write(body)
    try:
        p = subprocess.run(argv_of(binary, cmd), cwd=d, capture_output=True, text=True, timeout=180, encoding="utf-8", errors="replace")
        rc, out = p.returncode, p.stdout + p.stderr
    except subprocess.TimeoutExpired:   # 못 읽은 값을 기본값으로 삼아 오래 돈 옛 판 — 빨강으로 센다
        rc, out = -9, "timeout"
    written = sorted(f for f in os.listdir(d) if f not in INPUTS and f not in (extra or {}))
    return rc, out, written


def msg_ok(form, key, kind, out):
    if form == "cg":
        return ("'%s' 값을 수로 읽을 수 없습니다" % key) in out or ("'target_pids' 원소가 정수가 아닙니다" in out and key == "target_pids")
    if form == "bd":
        return "contact.depth" in out and "0 이상" in out
    if form == "af":
        return ("%s 를 읽을 수 없다" % key) in out or ("%s 을 읽을 수 없다" % key) in out or ("%s 을 수로 읽지 못했다" % key) in out or \
               ("%s 를 수로 읽지 못했다" % key) in out
    return ("%s 를 수로 읽지 못했다" % key) in out or ("%s 를 수 목록으로 읽지 못했다" % key) in out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="yaml_num_ops_")
    try:
        cases = all_cases()
        print("[S 사례 전수 × 변형 하나 — %d 자리]" % len(cases))
        for tail, cmd, y, key, kind, form, extra in cases:
            rc, out, written = run(binary, root, cmd, y, extra)
            check("S %s = %s" % (tail, bad_value(kind) if kind != "B" else BAD["B"]),
                  rc == 1 and msg_ok(form, key, kind, out) and "Unhandled error" not in out and not written, (rc, written, out[-300:]))
        print("[N 빈 값(null) — %d 자리]" % len(NULLS))
        for cmd, y, key in NULLS:
            rc, out, written = run(binary, root, cmd, y)
            form = "cg" if cmd == "cnrb2spring" else "std"
            check("N %s · %s: (빈 값 · ~ · null)" % (cmd, key), rc == 1 and msg_ok(form, key, "r", out) and not written, (rc, written, out[-300:]))
        print("[E extract-parts parts]")
        ep = "model: m.k\noutput: o.k\n%s"
        for label, body in (("[1, null]", "parts: [1, null]\n"), ("[1, x]", "parts: [1, x]\n"), ("값도 항목도 없음", "parts:\n"),
                            ("값도 항목도 없음 + part_titles", "parts:\npart_titles: [\"Block\"]\n"), ("괄호 없는 3", "parts: 3\n"),
                            ("괄호 없는 3 + part_titles", "parts: 3\npart_titles: [\"Block\"]\n"), ("블록 - x", "parts:\n  - 1\n  - x\n"),
                            ("값 없는 대시 줄", "parts:\n  - 1\n  -\n"), ("parts: null", "parts: null\n")):
            rc, out, written = run(binary, root, "extract-parts", ep % body)
            check("E extract-parts parts %s → rc 1 · 글" % label,
                  rc == 1 and ("[extract-parts] parts 를 수로 읽지 못했다" in out or "[extract-parts] parts 를 수 목록으로 읽지 못했다" in out)
                  and not written, (rc, written, out[-300:]))
        for label, body in (("[1]", "parts: [1]\n"), ("블록 - 1", "parts:\n  - 1\n"), ("따옴표 '1' · 끝 쉼표", "parts: ['1',]\n")):
            rc, out, written = run(binary, root, "extract-parts", ep % body)
            check("E extract-parts parts %s → rc 0 · 산출" % label, rc == 0 and "o.k" in written and "수로 읽지 못했다" not in out,
                  (rc, written, out[-300:]))
        print("[T 받는 꼴 — 따옴표 · 뒤 주석 · 지수 · 부호]")
        for cmd, y in (("database", M + "preset: all\ndt: '1.0e-3'   # 끝\ndt_plot: \"0.01\"\nextent:\n  neiph: +2\n"),
                       ("stabilize", M + "level: '3'\ntssfac: 9.0E-1   # 메모\n"),
                       ("modelmeta", M + "gap_tol: \"5.0e-2\"\nmax_edges: '200'   # 상한\n"),
                       ("load", M + "loads:\n  - part: '1'\n    mode: force\n    value: -1.5e+1\n    direction: [0, 0, 1]\n    select: direction\n    angle: 45\n")):
            rc, out, written = run(binary, root, cmd, y)
            check("T %s — 수로 읽지 못했다 없음 · rc 0" % cmd, rc == 0 and "수로 읽지 못했다" not in out, (rc, out[-300:]))
        # 겹친 흐름 목록(안쪽 [d, f] 의 쉼표)과 블록 꼴 곡선 · 흐름 꼴 점 — 수 글이 나지 않는다(예제 cclip_deck.yaml 꼴 · 덱엔 클립이 없어 rc 는 보지 않는다)
        for label, cal in (("흐름 꼴 [[d, f], …]", "  curve: [[0.05, 0.45], [0.10, 0.85], [0.15, 1.20]]\n  operating_deflection: 0.15\n"),
                           ("블록 꼴 - [d, f]", "  curve:\n    - [0.05, 0.45]\n    - [0.10, 0.85]   # 메모\n  operating_deflection: 0.1\n"),
                           ("점 {deflection, force}", "  point: {deflection: 0.1, force: '2.5'}\n")):
            rc, out, written = run(binary, root, "cclip", M + "mode: analytic\ncalibration:\n" + cal + "clips:\n  - pid: 1\n")
            check("T cclip calibration %s — 수 글 없음" % label, "수로 읽지 못했다" not in out and "수 목록으로 읽지 못했다" not in out, (rc, out[-300:]))
        print("[V int 범위 · inf · nan]")
        for cmd, y, key in (("database", M + "extent:\n  neiph: 99999999999\n", "neiph"), ("modal", M + "nmode: 99999999999\n", "nmode"),
                            ("cnrb2spring", "model: m.k\noutput: o.k\nnode_id_start: 99999999999\n", "node_id_start"),
                            ("cnrb2spring", "model: m.k\noutput: o.k\ngap: inf\n", "gap"), ("cnrb2spring", "model: m.k\noutput: o.k\nk_rot: nan\n", "k_rot"),
                            ("hfdamp", M + "cdamp: inf\n", "cdamp")):
            rc, out, written = run(binary, root, cmd, y)
            check("V %s · %s" % (cmd, y.strip().split("\n")[-1]), rc == 1 and msg_ok("cg" if cmd == "cnrb2spring" else "std", key, "i", out),
                  (rc, out[-300:]))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f[:400])
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
