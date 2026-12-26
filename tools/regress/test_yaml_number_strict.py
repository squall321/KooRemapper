#!/usr/bin/env python3
# assemble · 단독 설정 리더의 수 칸이 값 전체가 수일 때만 받고 못 읽으면 「<키> 를 수로 읽지 못했다」 rc 1 인지 쓸어 보는 회귀 시험(사용자 결정 Q3)
"""수 칸 한 규칙 — assemble · 단독 설정 리더(2026-12-12 · 사용자 결정 Q3 · 10차 재검토 R3 범위).

왜 이 시험이 있나.

  두 설정 리더(AssemblyConfigReader · standalone_ops)의 수 칸 약 250 자리가 std::stoi · std::stod 로 앞머리 수만 읽었다 — 「5,0」 은 5,
  「10abc」 는 10, 정수 칸의 「1.5」 는 1 로 받았고(rc 0), 그 둘레의 말없는 catch(...) 가 못 읽은 값을 기본값으로 떨어뜨렸다(접촉 FS ·
  두께 · 경계 상자를 조용히 바꾼다). 결정 Q3 — 「assemble · 단독 설정의 수 칸 전부(약 250 자리)를 한 규칙으로 — 저장소 · /data YAML 대조를
  먼저 하고 짓는다(일이 커진다).」 정수 칸은 정수 전체, 실수 칸은 유한한 실수 전체(따옴표 스칼라는 푼 값 · 뒤 주석은 뗀다), 못 읽으면
  「<키> 를 수로 읽지 못했다 — '<값>'」 rc 1 · 산출 없음(util/YamlComment.h yamlInt · yamlReal).

무엇을 보나.
  S 사례 전수 × 변형 하나 — assemble 이 수를 읽는 자리마다(op 하위 키 · targets · layers · materials · loads · curve · boundaries ·
    constraints · data_bbox · points · material) 실수 칸은 「1,5」, 정수 칸은 「1.5」, 목록은 「[1, 2x]」 · 「[1x, 2]」 → rc 1 ·
    「<키> 를 수로 읽지 못했다」 · 산출 없음. 앞 분기가 먼저 받아 닿지 않는 자리(wrap · fillet · split 의 target_pid — 공용 target_pid
    값 규칙이 받는다)는 뺐다. 단독 restack · indent · disconnect 의 target_pid 도 2026-12-22 부터 그 규칙이다(글이 「파트 번호로 읽지 못했다」). 단독 op(wrap · restack · indent · formstrain · convert · refine · disconnect · iga · warpage · offset 과 공통
    E · nu)도 같은 변형으로 — 글은 「[<op>] <키> 를 수로 읽지 못했다」(「Unhandled error」 가 아니다).
  T 받는 꼴 — 따옴표(작은 · 큰) · 뒤 주석(points 목록 항목 포함) · 지수 꼴 · 부호 · 앞뒤 빈칸은 그대로 받는다.
  U 파트 칸(loads · boundaries · constraints 의 part)은 값 전체가 정수면 PID, 아니면 이름 — 「1abc」 를 PID 1 로 읽지 않는다.
  V 정수 칸의 int 범위 밖(「99999999999」)도 rc 1.
  시작 판(69b52a1f)에서 S 는 모두 빨강(rc 0 산출 · 다른 까닭의 rc 1 — 글 없음).

usage: test_yaml_number_strict.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
HERE = os.path.dirname(os.path.abspath(__file__))
DECK = os.path.normpath(os.path.join(HERE, "..", "..", "examples", "indent", "small", "block.k"))


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    if not cond:
        print("  %-90s FAIL" % name)
    return cond

BAD = {"r": "1,5", "i": "1.5", "L": "[1, 2x]", "P": "[1x, 2]", "P3": "[0, 0, 1x]", "C": "[0.0, 1x]"}
OPKEYS = {
    "squeeze": "eps_x r eps_y r eps_z r",
    "restack": "element_size r czm_normal r czm_shear r pid_start i",
    "indent": "depth r r1 r r2 r bottom_ratio r shell_thickness r",
    "formstrain": "shell_thickness r min_curvature r",
    "tet10": "elform i",
    "refine": "ratio i",
    "disconnect": "cohesive_part_id i failure_strain r",
    "extract_surface": "output_pid i thickness r",
    "warpage": "mask_value r noise_threshold r morph_factor r",
    "offset": ("thickness r num_layers i bbox_xmin r bbox_xmax r bbox_ymin r bbox_ymax r bbox_zmin r bbox_zmax r node_id_min i "
               "node_id_max i element_id_min i element_id_max i czm_part_id i czm_mid i inner_offset r outer_offset r new_pid i "
               "new_secid i new_mid i shell_thickness r shell_offset r source_pid i"),
    "matswap": "pid i mid i pids L mids L",
    "wrap": "tension r center P",
    "generate": "lx r ly r lz r nx i ny i nz i rho r E r nu r mid i secid i pid i",
    "control": "endtime r tssfac r dt2ms r hgen i rwen i slnten i rylen i ihq i qh r q1 r q2 r bulk_type i",
    "database": "dt r dt_plot r dt_thdt r dt_dump r neiph i",
    "fillet": "radius r angle_min r angle_max r smooth_iter i",
    "matdb": "damping_alpha_scale r damping_alpha_floor r damping_target_freq_hz r damping_freq_hz r",
    "cnrb2solid": ("E r PR r pr r RHO r rho r radius_scale r num_circum_nodes i inner_radius_ratio r z_tolerance r r_tolerance r "
                   "head_offset_r r head_thickness r"),
    "hfdamp": "dt_target r cdamp r fhigh_ratio r tssfac r",
    "split": "divisions i",
    "merge": "new_pid i new_mid i layers i tolerance r tol r",
    "battery": "node_id_offset i elem_id_offset i",
}
IGA_SUB = ("target_pid i element_size r element_size_r r element_size_s r element_size_t r offset r bbox_scale r bbox_scale_r r "
           "bbox_scale_s r bbox_scale_t r ir i styp i tollg r pr i ps i pt i nisr i niss i nist i target_pids L")
HEAD = "base_model: m.k\noutput: o\noperations:\n"


def pairs(s):
    t = s.split()
    return list(zip(t[0::2], t[1::2]))


def assemble_cases():
    out = []
    for typ, ks in OPKEYS.items():
        for k, kind in pairs(ks):
            out.append(("A", "op %s" % typ, k, kind, HEAD + "  - type: %s\n    %s: %s\n" % (typ, k, BAD[kind])))
    out.append(("A", "iga targets 대시", "target_pid", "i", HEAD + "  - type: iga\n    targets:\n      - target_pid: 1.5\n"))
    out.append(("A", "iga targets 대시", "target_pids", "L", HEAD + "  - type: iga\n    targets:\n      - target_pids: [1, 2x]\n"))
    for k, kind in pairs(IGA_SUB):
        out.append(("A", "iga targets 항목", k, kind, HEAD + "  - type: iga\n    targets:\n      - target_name: a\n        %s: %s\n" % (k, BAD[kind])))
    for k, kind in pairs("thickness r num_elements i nz i pid i czm_normal r czm_shear r"):
        out.append(("A", "restack layers 대시", k, kind, HEAD + "  - type: restack\n    layers:\n      - %s: %s\n" % (k, BAD[kind])))
    out.append(("A", "restack layers 항목", "thickness", "r", HEAD + "  - type: restack\n    layers:\n      - title: a\n        thickness: 1,5\n"))
    out.append(("A", "matdb materials 대시", "mid", "i", HEAD + "  - type: matdb\n    materials:\n      - mid: 1.5\n"))
    out.append(("A", "matdb materials 항목", "mid", "i", HEAD + "  - type: matdb\n    materials:\n      - match: a\n        mid: 1.5\n"))
    out.append(("A", "load loads 대시", "value", "r", HEAD + "  - type: load\n    loads:\n      - value: 1,5\n"))
    for k, kind in pairs("value r angle r set_id i contact_id i direction P3 curve C"):
        body = ("        curve:\n          - %s\n" % BAD[kind]) if k == "curve" else ("        %s: %s\n" % (k, BAD[kind]))
        out.append(("A", "load loads 항목", k, kind, HEAD + "  - type: load\n    loads:\n      - part: 1\n" + body))
    for k, kind in pairs("angle r set_id i dofx i dofy i dofz i dofrx i dofry i dofrz i direction P3"):
        out.append(("A", "boundary boundaries 항목", k, kind, HEAD + "  - type: boundary\n    boundaries:\n      - part: 1\n        %s: %s\n" % (k, BAD[kind])))
    for k, kind in pairs("angle r direction P3"):
        out.append(("A", "rbe constraints 항목", k, kind, HEAD + "  - type: rbe\n    constraints:\n      - part: 1\n        %s: %s\n" % (k, BAD[kind])))
    for k in ("x_min", "x_max", "y_min", "y_max"):
        out.append(("A", "warpage data_bbox", k, "r", HEAD + "  - type: warpage\n    data_bbox:\n      %s: 1,5\n" % k))
    out.append(("A", "indent shape points", "points", "P", HEAD + "  - type: indent\n    shape:\n      type: spline\n      points:\n        - [1x, 2]\n"))
    for k in ("E", "nu"):
        out.append(("A", "material", k, "r", HEAD + "  - type: control\n    endtime: 1.0\nmaterial:\n  %s: 1,5\n" % k))
    return out


SA_KEYS = {
    "wrap": "E r nu r target_pid i tension r center P",
    "restack": "target_pid i element_size r czm_normal r czm_shear r pid_start i",
    "indent": "target_pid i depth r r1 r r2 r bottom_ratio r shell_thickness r",
    "formstrain": "shell_thickness r min_curvature r",
    "convert": "elform i",
    "refine": "ratio i",
    "disconnect": "target_pid i cohesive_part_id i failure_strain r",
    "warpage": "mask_value r noise_threshold r morph_factor r",
    "offset": ("source_pid i thickness r num_layers i czm_part_id i czm_mid i inner_offset r outer_offset r new_pid i new_secid i "
               "new_mid i shell_thickness r shell_offset r bbox_xmin r bbox_xmax r bbox_ymin r bbox_ymax r bbox_zmin r bbox_zmax r "
               "node_id_min i node_id_max i element_id_min i element_id_max i"),
}
SH = "model: m.k\noutput: o\n"


def standalone_cases():
    out = []
    for cmd, ks in SA_KEYS.items():
        for k, kind in pairs(ks):
            out.append((cmd, cmd, k, kind, SH + "%s: %s\n" % (k, BAD[kind])))
    out.append(("wrap", "wrap 목록", "target_pid", "L", SH + "target_pid: [1, 2x]\n"))
    for k, kind in pairs("thickness r num_elements i nz i pid i czm_normal r czm_shear r"):
        out.append(("restack", "restack layers", k, kind, SH + "layers:\n  - %s: %s\n" % (k, BAD[kind])))
    out.append(("indent", "indent points", "points", "P", SH + "points:\n  - [1x, 2]\n"))
    for k, kind in pairs(IGA_SUB):
        out.append(("iga", "iga targets 항목", k, kind, SH + "targets:\n  - target_name: a\n    %s: %s\n" % (k, BAD[kind])))
    for k in ("x_min", "x_max", "y_min", "y_max"):
        out.append(("warpage", "warpage data_bbox", k, "r", SH + "data_bbox:\n  %s: 1,5\n" % k))
    return out


def run(binary, root, cmd, yaml):
    d = tempfile.mkdtemp(dir=root)
    shutil.copy(DECK, os.path.join(d, "m.k"))
    open(os.path.join(d, "x.yaml"), "w", encoding="utf-8").write(yaml)
    p = subprocess.run([binary, cmd, "x.yaml"], cwd=d, capture_output=True, text=True, timeout=120, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr, d


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="yaml_num_")
    try:
        allc = assemble_cases()
        print("[S 사례 전수 × 변형 하나 — %d 자리]" % len(allc))
        for cmd, ctx, key, kind, y in allc:
            c = "assemble" if cmd == "A" else cmd
            rc, out, d = run(binary, root, c, y)
            check("S %s · %s · %s=%s" % (c, ctx, key, BAD[kind]), rc == 1 and ("%s 를 수로 읽지 못했다" % key) in out and
                  not os.path.exists(os.path.join(d, "o.k")), (rc, out[-300:]))
        print("  S %d 자리 확인" % len(allc))
        sac = standalone_cases()
        print("[S 단독 — %d 자리]" % len(sac))
        for cmd, ctx, key, kind, y in sac:
            rc, out, d = run(binary, root, cmd, y)
            want = "[%s] target_pid 값 '1.5' — '1.5' 을 파트 번호로 읽지 못했다" % cmd if key == "target_pid" and cmd in ("restack", "indent", "disconnect") \
                else "[%s] %s 를 수로 읽지 못했다" % (cmd, key)
            check("S %s · %s · %s=%s" % (cmd, ctx, key, BAD[kind]), rc == 1 and want in out and
                  "Unhandled error" not in out and not os.path.exists(os.path.join(d, "o.k")), (rc, out[-300:]))
        print("  S 단독 %d 자리 확인" % len(sac))
        print("[T 받는 꼴]")
        ctl = HEAD + "  - type: control\n    endtime: %s\n    hgen: %s\n    ihq: %s\n    tssfac: %s\n"
        for label, vals in (("작은따옴표 · 지수 · 뒤 주석", ("'1.5e-3'   # 끝 시간", "+2", "'4'", "0.9")),
                            ("큰따옴표 · 앞뒤 빈칸", ('" 2.0 "', '"2"', "6  # 주석", "  .67")),
                            ("음수 · 지수 대문자", ("1.0E+0", "2", "-0", "-1E-1"))):
            rc, out, d = run(binary, root, "assemble", ctl % vals)
            check("T %s — rc 0 · 산출" % label, rc == 0 and os.path.exists(os.path.join(d, "o.k")) and "수로 읽지 못했다" not in out, (rc, out[-300:]))
        rc, out, d = run(binary, root, "assemble", HEAD + "  - type: control\n    endtime: 1.0\nmaterial:\n  E: \"210000\"\n  nu: '0.3'\n")
        check("T material 의 따옴표 수(예전엔 말없이 버렸다) — rc 0", rc == 0 and "수로 읽지 못했다" not in out, (rc, out[-300:]))
        rc, out, d = run(binary, root, "assemble", HEAD + "  - type: indent\n    shape:\n      type: spline\n      points:\n        - [2, 9]   # 메모\n"
                                                    "        - [8, 9]\n")
        check("T points 목록 항목의 뒤 주석은 값이 아니다", "points 를 수로 읽지 못했다" not in out, (rc, out[-300:]))
        print("[V 정수 칸의 int 범위]")
        rc, out, d = run(binary, root, "assemble", HEAD + "  - type: control\n    hgen: 99999999999\n")
        check("V hgen: 99999999999 — rc 1 · 수로 읽지 못했다", rc == 1 and "hgen 를 수로 읽지 못했다" in out, (rc, out[-300:]))
        print("[U 파트 칸 — 정수 전체면 PID, 아니면 이름]")
        lp = HEAD + ("  - type: load\n    loads:\n      - part: %s\n        mode: pressure\n        value: 1.0\n        direction: [0, 0, 1]\n"
                     "        select: direction\n        angle: 45.0\n")
        rc, out, d = run(binary, root, "assemble", lp % "1")
        check("U part: 1 — PID 1 · rc 0", rc == 0 and "PID=1" in out, (rc, out[-300:]))
        rc, out, d = run(binary, root, "assemble", lp % "Block")
        check("U part: Block — 이름 · rc 0", rc == 0 and "PID=1" in out, (rc, out[-300:]))
        rc, out, d = run(binary, root, "assemble", lp % "1abc")
        check("U part: 1abc — 이름으로 읽어 못 찾는다(PID 1 로 읽지 않는다) · rc 1", rc == 1 and "제목에 「1abc」 가 든 *PART 가 주 덱에 없다" in out and "PID=1 " not in out,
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
