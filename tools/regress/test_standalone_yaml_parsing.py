# 단독 명령 YAML 파싱 회귀 시험 — operations 항목 첫 줄('- key: 값')의 키와 목록 항목 인라인 주석을 실제 실행으로 확인
"""
사용: python3 tools/regress/test_standalone_yaml_parsing.py <KooRemapper 바이너리>

배경
  - 단독 convert·refine·elform·disconnect·offset·wrap·update·bend·formstrain·warpage·restack·indent 는
    operations 항목 첫 줄('- type: hex20')의 키를 '- type' 으로 읽어 그 키를 조용히 버렸다. help convert 예시는
    hex20 대신 tet10 기본값('TET10: no TET4 elements found')으로 원본을 그대로 썼고, '- ratio: 3' 은 무시,
    '- source_pid: 1' 은 'source_pid required', '- target_elform: 2' 는 'Unknown ELFORM alias',
    '- dat_file:' 은 'dat_file is required', bend·formstrain '- target_pid:' 는 무시(모든 파트)됐다.
  - 목록 항목 값의 인라인 주석을 떼지 않아 restack '- material_card: |  # 메모' 층은 카드 없음,
    '- thickness: "0.2"  # 메모' 는 잘못된 두께, indent '- [6, 3]  # 메모' 점은 조용히 빠졌고,
    offset material_cards '- |  # 메모' 는 목록이 끊겨 층 재질이 빠졌다.
  - 블록을 여는 키(offset material_card/czm_material_card, warpage data_bbox, restack layers, iga targets)가
    항목 첫 줄('- material_card: |')이면 키 열은 대시 다음인데 대시 줄 들여쓰기를 기준으로 삼아,
    같은 항목의 형제 키들을 블록 안으로 삼켰다(재질 카드에 YAML 줄이 그대로 섞이거나 source_pid/dat_file 이 사라짐).
  - 대시 항목을 따로 읽는 목록(restack layers·iga targets·indent points·offset material_cards)은 그대로여야 한다.
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS = []
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))

BOX = "output: box.k\nlx: 20.0\nly: 10.0\nlz: 2.0\nnx: 10\nny: 5\nnz: 2\npid: 1\nmid: 1\nsecid: 1\n"

RESTACK = """base_model: box.k
output: {out}
operations:
  - type: restack
    target_pid: 1
    direction: z
    element_type: solid
    layers:
      - thickness: 0.5
        material_card: |
          *MAT_ELASTIC
          $#     mid        ro         e        pr
              MID001  7.85E-09  2.10E+05       0.3
      - thickness: 0.2
        material_card: |
          *MAT_ELASTIC
          $#     mid        ro         e        pr
              MID002  1.20E-09  3.00E+03      0.45
"""

# 층의 첫 키가 material_card 인(대시 줄에 블록 리터럴이 오는) 같은 뜻의 YAML — 값 뒤에 인라인 주석
RESTACK_CARD_FIRST = """base_model: box.k
output: {out}
operations:
  - type: restack
    target_pid: 1
    direction: z
    element_type: solid
    layers:
      - material_card: |   # 층 1 재질
          *MAT_ELASTIC
          $#     mid        ro         e        pr
              MID001  7.85E-09  2.10E+05       0.3
        thickness: 0.5
      - material_card: |   # 층 2 재질
          *MAT_ELASTIC
          $#     mid        ro         e        pr
              MID002  1.20E-09  3.00E+03      0.45
        thickness: 0.2
"""

INDENT = """base_model: box.k
output: {out}
operations:
  - type: indent
    target_pid: 1
    plane: xy
    direction: -z
    depth: 0.5
    r1: 0.5
    r2: 1.0
    shape:
      type: polygon
      points:
        - [6, 3]
        - [12, 3]
        - [12, 7]
        - [6, 7]
        - [5, 5]
"""

OFFSET = """base_model: box.k
output: {out}
operations:
  - type: offset
    source_pid: 1
    element_type: solid
    thickness: 1.0
    num_layers: 2
    offset_direction: +z
    connection_mode: tied
    new_pid: 10
    new_secid: 20
    new_mid: 30
    material_cards:
      - |
        *MAT_ELASTIC
        $#     mid        ro         e        pr
             @MID@       2.0      1000      0.35
      - |
        *MAT_ELASTIC
        $#     mid        ro         e        pr
             @MID@       3.0      3000      0.30
"""


# 블록 리터럴 재질 카드 — 같은 뜻의 두 벌(키가 항목 중간 / 항목 첫 줄)
OFFSET_CARD = """base_model: box.k
output: {out}
operations:
  - type: offset
    source_pid: 1
    element_type: solid
    thickness: 1.0
    num_layers: 1
    offset_direction: +z
    new_pid: 10
    new_secid: 20
    new_mid: 30
    material_card: |
      *MAT_ELASTIC
      $#     mid        ro         e        pr
           @MID@  7.85E-09  2.10E+05       0.3
"""

OFFSET_CARD_FIRST = """base_model: box.k
output: {out}
operations:
  - material_card: |
      *MAT_ELASTIC
      $#     mid        ro         e        pr
           @MID@  7.85E-09  2.10E+05       0.3
    source_pid: 1
    element_type: solid
    thickness: 1.0
    num_layers: 1
    offset_direction: +z
    new_pid: 10
    new_secid: 20
    new_mid: 30
"""

OFFSET_CZM = """base_model: box.k
output: {out}
operations:
  - type: offset
    source_pid: 1
    element_type: solid
    thickness: 1.0
    num_layers: 1
    offset_direction: +z
    new_pid: 10
    connection_mode: czm
    czm_part_id: 77
    material_card: |
      *MAT_ELASTIC
           @MID@  7.85E-09  2.10E+05       0.3
    czm_mid: 88
    czm_material_card: |
      *MAT_COHESIVE_MIXED_MODE
      $#     mid        ro     roflg   intfail        en        et       gic      giic
           @MID@       1.0         0       0.0     1.0E6     1.0E6       1.0       2.0
      $#     xmu         t         s       und       utd     gamma
             1.0      50.0      30.0
"""

OFFSET_CZM_FIRST = """base_model: box.k
output: {out}
operations:
  - czm_material_card: |
      *MAT_COHESIVE_MIXED_MODE
      $#     mid        ro     roflg   intfail        en        et       gic      giic
           @MID@       1.0         0       0.0     1.0E6     1.0E6       1.0       2.0
      $#     xmu         t         s       und       utd     gamma
             1.0      50.0      30.0
    source_pid: 1
    element_type: solid
    thickness: 1.0
    num_layers: 1
    offset_direction: +z
    new_pid: 10
    connection_mode: czm
    czm_part_id: 77
    material_card: |
      *MAT_ELASTIC
           @MID@  7.85E-09  2.10E+05       0.3
    czm_mid: 88
"""

WARPAGE_BBOX = """base_model: box.k
output: {out}
material:
  E: 210000
  nu: 0.3
operations:
  - type: warpage
    dat_file: warp.dat
    target_pid: 1
    plane: xy
    deflection_axis: +z
    unit: um
    mode: deform
    data_bbox:
      x_min: 0.0
      x_max: 10.0
      y_min: 0.0
      y_max: 5.0
"""

WARPAGE_BBOX_FIRST = """base_model: box.k
output: {out}
material:
  E: 210000
  nu: 0.3
operations:
  - data_bbox:
      x_min: 0.0
      x_max: 10.0
      y_min: 0.0
      y_max: 5.0
    dat_file: warp.dat
    target_pid: 1
    plane: xy
    deflection_axis: +z
    unit: um
    mode: deform
"""

# 필수 키가 최상위에 있어 항목이 블록 하나뿐인 형태 — 삼킨 형제 키가 그대로 덱에 찍히는지(조용한 오염) 확인용
OFFSET_CZM_TOP = """base_model: box.k
output: {out}
source_pid: 1
thickness: 1.0
num_layers: 1
offset_direction: +z
new_pid: 10
connection_mode: czm
czm_part_id: 77
material_card: |
  *MAT_ELASTIC
       @MID@  7.85E-09  2.10E+05       0.3
operations:
  - type: offset
    element_type: solid
    czm_mid: 88
    czm_material_card: |
      *MAT_COHESIVE_MIXED_MODE
      $#     mid        ro     roflg   intfail        en        et       gic      giic
           @MID@       1.0         0       0.0     1.0E6     1.0E6       1.0       2.0
      $#     xmu         t         s       und       utd     gamma
             1.0      50.0      30.0
"""

OFFSET_CZM_TOP_FIRST = """base_model: box.k
output: {out}
source_pid: 1
thickness: 1.0
num_layers: 1
offset_direction: +z
new_pid: 10
connection_mode: czm
czm_part_id: 77
material_card: |
  *MAT_ELASTIC
       @MID@  7.85E-09  2.10E+05       0.3
operations:
  - czm_material_card: |
      *MAT_COHESIVE_MIXED_MODE
      $#     mid        ro     roflg   intfail        en        et       gic      giic
           @MID@       1.0         0       0.0     1.0E6     1.0E6       1.0       2.0
      $#     xmu         t         s       und       utd     gamma
             1.0      50.0      30.0
    element_type: solid
    czm_mid: 88
"""

RESTACK_LAYERS_FIRST = """base_model: box.k
output: {out}
operations:
  - layers:
      - thickness: 0.5
        material_card: |
          *MAT_ELASTIC
          $#     mid        ro         e        pr
              MID001  7.85E-09  2.10E+05       0.3
      - thickness: 0.2
        material_card: |
          *MAT_ELASTIC
          $#     mid        ro         e        pr
              MID002  1.20E-09  3.00E+03      0.45
    target_pid: 1
    direction: z
    element_type: solid
"""


def check(name, cond, detail=""):
    print("  %-66s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append(f"{name} {detail}")


def run(binary, cwd, *args):
    p = subprocess.run([binary, *args], cwd=cwd, capture_output=True, text=True, timeout=300)
    return p.returncode, p.stdout + p.stderr


def run_yaml(binary, d, cmd, name, body):
    open(os.path.join(d, name + ".yaml"), "w").write(body)
    return run(binary, d, cmd, name + ".yaml")


def kbody(d, name):
    """'$' 주석 줄을 뺀 출력 k 내용 — 없으면 None"""
    p = os.path.join(d, name + ".k")
    if not os.path.exists(p):
        return None
    return [ln for ln in open(p).read().splitlines() if not ln.startswith("$")]


def same_as(binary, d, cmd, ref, name, body, what):
    """같은 뜻의 YAML 두 벌 — 바뀐 쪽도 실행되고 기준과 같은 k 를 써야 한다"""
    rc, out = run_yaml(binary, d, cmd, name, body)
    ref_k, new_k = kbody(d, ref), kbody(d, name)
    check(f"{cmd}: {what} (rc=0, 기준과 같은 출력)", rc == 0 and ref_k is not None and ref_k == new_k,
          f"rc={rc} {out[-250:]}")
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="standalone_yaml_")
    open(os.path.join(d, "box.yaml"), "w").write(BOX)
    run(binary, d, "generate", "box", "box.yaml")
    for f in ("examples/disconnect/two_hex_2part.k", "examples/wrap/cylinder_2layer.k",
              "examples/formstrain/bent_shell.k"):
        shutil.copy(os.path.join(REPO, f), d)

    print("[operations 항목 첫 줄 '- key: 값' 의 키]")
    rc, out = run_yaml(binary, d, "convert", "cv", "base_model: box.k\noutput: cv\noperations:\n"
                       "  - type: hex20\n    elform: 23\n")
    check("convert: '- type: hex20' → HEX20 변환 (tet10 기본값 아님)",
          rc == 0 and "Type: hex20" in out and "HEX20: converted" in out, f"rc={rc} {out[-250:]}")
    rc, out = run_yaml(binary, d, "refine", "rf", "base_model: box.k\noutput: rf\noperations:\n  - ratio: 3\n")
    check("refine: '- ratio: 3' → 1:3 세분화", rc == 0 and "Refine 1:3" in out, f"rc={rc} {out[-250:]}")
    rc, out = run_yaml(binary, d, "elform", "ef", "base_model: box.k\noutput: ef\noperations:\n"
                       "  - target_elform: 2\n")
    check("elform: '- target_elform: 2' → ELFORM 2", rc == 0 and "changed to 2" in out, f"rc={rc} {out[-250:]}")
    rc, out = run_yaml(binary, d, "disconnect", "dc", "base_model: two_hex_2part.k\noutput: dc\noperations:\n"
                       "  - mode: czm\n    target_pid: 0\n")
    check("disconnect: '- mode: czm' → czm 모드 (full 기본값 아님)", rc == 0 and "Disconnect (czm)" in out,
          f"rc={rc} {out[-250:]}")
    of_common = ("    thickness: 1.0\n    num_layers: 1\n    offset_direction: +z\n    new_pid: 10\n"
                 "    material_card: |\n      *MAT_ELASTIC\n               @MID@       2.0     12000      0.25\n")
    run_yaml(binary, d, "offset", "of_ref", "base_model: box.k\noutput: of_ref\noperations:\n  - type: offset\n"
             "    source_pid: 1\n" + of_common)
    same_as(binary, d, "offset", "of_ref", "of_dash",
            "base_model: box.k\noutput: of_dash\noperations:\n  - source_pid: 1\n" + of_common,
            "'- source_pid: 1' 첫 줄")
    rc, out = run_yaml(binary, d, "wrap", "wr", "model: cylinder_2layer.k\noutput: wr\nmaterial:\n  E: 210000.0\n"
                       "  nu: 0.3\noperations:\n  - target_pid: [1, 2]\n    axis: z\n    tension: 100.0\n")
    check("wrap: '- target_pid: [1, 2]' → 두 층 와인딩", rc == 0 and "2 layers" in out, f"rc={rc} {out[-250:]}")
    open(os.path.join(d, "sq.yaml"), "w").write(
        "parts:\n  - pid: 1\n    eps_x: -0.01\n    eps_y: -0.01\n    eps_z: 0.0\nmaterial:\n  E: 210000.0\n  nu: 0.3\n")
    run(binary, d, "squeeze", "box.k", "sq.yaml", "box_sq")
    rc, out = run_yaml(binary, d, "update", "up", "model: box.k\noutput: up\noperations:\n  - dynain: box_sq.k\n")
    check("update: '- dynain: box_sq.k' → 좌표 갱신", rc == 0 and "198/198 nodes updated" in out,
          f"rc={rc} {out[-250:]}")
    rc, out = run_yaml(binary, d, "bend", "bd", "base_model: box.k\noutput: bd\nmaterial:\n  E: 210000\n  nu: 0.3\n"
                       "operations:\n  - target_pid: 1\n    plane: xy\n    mode: deform\n    source: formula\n"
                       "    expression: \"0.5 * sin(pi*x1/L1) * sin(pi*x2/L2)\"\n")
    check("bend: '- target_pid: 1' → Part 1 만 (ALL 아님)", rc == 0 and "Bend Part 1 (" in out,
          f"rc={rc} {out[-250:]}")
    rc, out = run_yaml(binary, d, "formstrain", "fs", "base_model: bent_shell.k\noutput: fs\ndynain_embed: true\n"
                       "operations:\n  - target_pid: 99\n")
    check("formstrain: '- target_pid: 99' 를 읽음 (없는 파트로 거부)", rc == 1 and "formstrain: PID 99 not found in model" in out,
          f"rc={rc} {out[-250:]}")
    open(os.path.join(d, "warp.dat"), "w").write("0 0 0 0 0\n0 50 100 50 0\n0 0 0 0 0\n")
    rc, out = run_yaml(binary, d, "warpage", "wp", "base_model: box.k\noutput: wp\nmaterial:\n  E: 210000\n  nu: 0.3\n"
                       "operations:\n  - dat_file: warp.dat\n    target_pid: 1\n    plane: xy\n"
                       "    deflection_axis: +z\n    unit: um\n    mode: deform\n")
    check("warpage: '- dat_file: warp.dat' → 실행 (dat_file is required 아님)",
          rc == 0 and "dat_file is required" not in out and os.path.exists(os.path.join(d, "wp.k")),
          f"rc={rc} {out[-250:]}")
    run_yaml(binary, d, "restack", "rs_ref", RESTACK.format(out="rs_ref"))
    same_as(binary, d, "restack", "rs_ref", "rs_dash",
            RESTACK.format(out="rs_dash").replace("  - type: restack\n    target_pid: 1\n", "  - target_pid: 1\n"),
            "'- target_pid: 1' 첫 줄")
    run_yaml(binary, d, "indent", "in_ref", INDENT.format(out="in_ref"))
    same_as(binary, d, "indent", "in_ref", "in_dash",
            INDENT.format(out="in_dash").replace("  - type: indent\n    target_pid: 1\n", "  - target_pid: 1\n"),
            "'- target_pid: 1' 첫 줄")

    print("[목록 항목 값의 인라인 주석]")
    same_as(binary, d, "restack", "rs_ref", "rs_cmt_card",
            RESTACK_CARD_FIRST.format(out="rs_cmt_card"), "'- material_card: |  # 메모' 층 카드")
    same_as(binary, d, "restack", "rs_ref", "rs_cmt_thk",
            RESTACK.format(out="rs_cmt_thk").replace("      - thickness: 0.2\n", "      - thickness: \"0.2\"   # 얇은 층\n"),
            "'- thickness: \"0.2\"  # 메모' 두께")
    same_as(binary, d, "indent", "in_ref", "in_cmt",
            INDENT.format(out="in_cmt").replace("- [12, 3]\n", "- [12, 3]   # 우하\n").replace("- [5, 5]\n", "- [5, 5]   # 다섯째\n"),
            "'- [12, 3]  # 메모' 점을 버리지 않음")
    run_yaml(binary, d, "offset", "om_ref", OFFSET.format(out="om_ref"))
    out = same_as(binary, d, "offset", "om_ref", "om_cmt",
                  OFFSET.format(out="om_cmt").replace("      - |\n", "      - |   # 층 재질\n"),
                  "material_cards '- |  # 메모' 목록")
    check("offset: material_cards 주석 달린 두 항목 → 2 층", "Multi-material mode: 2 layers" in out, out[-250:])

    print("[블록을 여는 키가 항목 첫 줄일 때]")
    run_yaml(binary, d, "offset", "ofc_ref", OFFSET_CARD.format(out="ofc_ref"))
    same_as(binary, d, "offset", "ofc_ref", "ofc_first", OFFSET_CARD_FIRST.format(out="ofc_first"),
            "'- material_card: |' 첫 줄 + 형제 키")
    kk = kbody(d, "ofc_first") or []
    check("offset: material_card 블록이 형제 키 YAML 줄을 삼키지 않음",
          not any(ln.strip().startswith(("source_pid:", "element_type:", "new_mid:")) for ln in kk),
          str([ln for ln in kk if ":" in ln][:4]))
    run_yaml(binary, d, "offset", "ozf_ref", OFFSET_CZM.format(out="ozf_ref"))
    same_as(binary, d, "offset", "ozf_ref", "ozf_first", OFFSET_CZM_FIRST.format(out="ozf_first"),
            "'- czm_material_card: |' 첫 줄 + 형제 키")
    kk = kbody(d, "ozf_first") or []
    check("offset: czm_material_card 블록이 czm_mid 를 삼키지 않음 (MID 88)",
          any(ln.strip().startswith("88") for ln in kk)
          and not any(ln.strip().startswith(("czm_mid:", "element_type:")) for ln in kk),
          str([ln for ln in kk if ":" in ln][:4]))
    run_yaml(binary, d, "offset", "ozt_ref", OFFSET_CZM_TOP.format(out="ozt_ref"))
    same_as(binary, d, "offset", "ozt_ref", "ozt_first", OFFSET_CZM_TOP_FIRST.format(out="ozt_first"),
            "'- czm_material_card: |' 만 있는 항목 (필수 키는 최상위)")
    kk = kbody(d, "ozt_first") or []
    check("offset: 삼킨 형제 키 YAML 줄이 덱에 찍히지 않음 (조용한 오염)",
          kk and not any(ln.strip() in ("element_type: solid", "czm_mid: 88") for ln in kk),
          str([ln for ln in kk if ":" in ln][:4]))
    run_yaml(binary, d, "warpage", "wpb_ref", WARPAGE_BBOX.format(out="wpb_ref"))
    same_as(binary, d, "warpage", "wpb_ref", "wpb_first", WARPAGE_BBOX_FIRST.format(out="wpb_first"),
            "'- data_bbox:' 첫 줄 + 형제 키(dat_file)")
    same_as(binary, d, "restack", "rs_ref", "rs_layers_first", RESTACK_LAYERS_FIRST.format(out="rs_layers_first"),
            "'- layers:' 첫 줄 + 형제 키(target_pid)")
    rc, out = run_yaml(binary, d, "iga", "iga_tf", "base_model: box.k\noutput: iga_tf\noperations:\n"
                       "  - targets:\n      - target_pid: 1\n        element_size: 4.0\n    element_size: 9.9\n")
    check("iga: '- targets:' 첫 줄 → 대상 1개, 블록 뒤 형제 키가 대상에 새지 않음",
          rc == 0 and "[iga] Targets: 1" in out and "off=[4.000000" in out, f"rc={rc} {out[-250:]}")

    print("[대시 항목을 따로 읽는 목록은 그대로]")
    rc, out = run_yaml(binary, d, "iga", "iga", "base_model: box.k\noutput: iga\noperations:\n  - type: iga\n"
                       "    targets:\n      - target_pid: 1   # 상자\n        element_size: 4.0\n")
    check("iga: '- target_pid: 1  # 메모' 대상 1개 (rc=0)", rc == 0 and "[iga] Targets: 1" in out, f"rc={rc} {out[-250:]}")
    rc, out = run(binary, d, "restack", "rs_ref.yaml")
    check("restack: layers 의 '- thickness:' 항목 두 층", rc == 0 and "2 layers -> 2 layers" in out, f"rc={rc} {out[-250:]}")
    rc, out = run(binary, d, "offset", "om_ref.yaml")
    check("offset: material_cards '- |' 두 항목 → 2 층", rc == 0 and "Multi-material mode: 2 layers" in out,
          f"rc={rc} {out[-250:]}")
    rc, out = run_yaml(binary, d, "restack", "rs_tab", RESTACK.format(out="rs_tab").replace(
        "      - thickness: 0.2\n", "      -\tthickness: 0.2\n"))
    # 2026-12-04 — 대시 뒤 탭은 YAML 이 받지 않는 꼴이다(PyYAML 도 거절). 예전엔 그 층을 말없이 버리고 rc 0 이었다(앞 층을 덮지 않은 것만
    #   맞았다) — 논리 줄 앞단(YamlLogicalLines.h)이 줄 번호를 대고 rc 1 로 멈춘다(「이을 수 없는 꼴은 rc 1 · 조용히 버리지 않는다」)
    check("restack: '-<TAB>thickness' 는 rc 1 — 「대시 '-' 뒤에 탭」 (층을 말없이 버리지 않는다)",
          rc == 1 and "뒤에 탭" in out, f"rc={rc} {out[-250:]}")
    # 2026-12-04 사용자 결정 「이것도 rc 1」 — 대시 · 빈칸 · 탭('- <TAB>x' · '-  <TAB>x')도 PyYAML 처럼 rc 1(PyYAML 5.4.1 · 6 도 거절).
    #   예전엔 '-<TAB>' 만 막아 빈칸이 앞에 있으면 지나갔다
    for tag, sub in (("sp", "      - \tthickness: 0.2\n"), ("sp2", "      -  \tthickness: 0.2\n"), ("spsp", "      - \t thickness: 0.2\n")):
        rc, out = run_yaml(binary, d, "restack", "rs_tab_" + tag, RESTACK.format(out="rs_tab_" + tag).replace(
            "      - thickness: 0.2\n", sub))
        check("restack: %r 도 rc 1 — 「대시 '-' 뒤에 탭」 · 산출 없음" % sub.strip(" \n"),
              rc == 1 and "뒤에 탭" in out and not os.path.exists(os.path.join(d, "rs_tab_%s.k" % tag)), f"rc={rc} {out[-250:]}")
    rc, out = run_yaml(binary, d, "restack", "rs_sp_ok", RESTACK.format(out="rs_sp_ok").replace(
        "      - thickness: 0.2\n", "      -   thickness: 0.2\n"))
    check("restack: 대시 뒤 빈칸 여럿('-   thickness')은 그대로 두 층(탭만 막는다)",
          rc == 0 and "2 layers -> 2 layers" in out, f"rc={rc} {out[-250:]}")
    # 2026-12-04 사용자 결정 「말뭉치를 재고 rc 1」 — 쌍점 뒤 탭('c:<TAB>2') · 값 뒤 탭('- x<TAB>' · 'c: 2<TAB>' · 주석 앞 탭)도 PyYAML 처럼
    #   rc 1(PyYAML 5.4.1 · 6 도 ScannerError). 예전엔 빈칸처럼 읽어 rc 0 이었다. 저장소 · /data YAML 에 이 꼴은 0
    for tag, old, new, why in (
            ("colon", "    target_pid: 1\n", "    target_pid:\t1\n", "쌍점 ':' 뒤에 탭"),
            ("colon2", "    direction: z\n", "    direction: \tz\n", "쌍점 ':' 뒤에 탭"),
            ("val", "    target_pid: 1\n", "    target_pid: 1\t\n", "값 뒤에 탭"),
            ("valc", "    target_pid: 1\n", "    target_pid: 1\t# 메모\n", "값 뒤에 탭"),
            ("valsc", "    target_pid: 1\n", "    target_pid: 1 \t # 메모\n", "값 뒤에 탭"),
            ("dashval", "      - thickness: 0.2\n", "      - thickness: 0.2\t\n", "값 뒤에 탭"),
            ("dashkey", "  - type: restack\n", "  - type:\trestack\n", "쌍점 ':' 뒤에 탭")):
        name = "rs_vtab_" + tag
        rc, out = run_yaml(binary, d, "restack", name, RESTACK.format(out=name).replace(old, new, 1))
        check("restack: %r 는 rc 1 — 「%s」 · 산출 없음" % (new.strip(" \n"), why),
              rc == 1 and why in out and not os.path.exists(os.path.join(d, name + ".k")), f"rc={rc} {out[-250:]}")
    rc, out = run_yaml(binary, d, "elform", "ef_dashval", "base_model: box.k\noutput: ef_dashval\noperations:\n  - type: elform\n"
                       "    target_elform: 2\n    target_pids:\n      - 1\t\n")
    check("elform: 목록 항목 '- 1<TAB>' 은 rc 1 — 「값 뒤에 탭」 · 산출 없음",
          rc == 1 and "값 뒤에 탭" in out and not os.path.exists(os.path.join(d, "ef_dashval.k")), f"rc={rc} {out[-250:]}")
    # 대조 — 주석 안의 탭 · 값 뒤 빈칸 · 큰따옴표 안의 탭은 그대로(PyYAML 도 읽는다)
    for tag, old, new in (("cmt", "    target_pid: 1\n", "    target_pid: 1   # 메모\t끝\n"),
                          ("sp", "    target_pid: 1\n", "    target_pid: 1   \n"),
                          ("dq", "    direction: z\n", "    direction: \"z\"   # \t\n")):
        name = "rs_vok_" + tag
        rc, out = run_yaml(binary, d, "restack", name, RESTACK.format(out=name).replace(old, new, 1))
        check("restack: %r 는 그대로 두 층(탭은 주석 안 · 빈칸만)" % new.strip(" \n"),
              rc == 0 and "2 layers -> 2 layers" in out, f"rc={rc} {out[-250:]}")
    # 다음 줄로 이어지는 큰따옴표 값 속 줄 끝 탭은 값이다(PyYAML 도 읽는다) — 모르는 키(notes)라 경고만, 두 층 그대로
    rc, out = run_yaml(binary, d, "restack", "rs_vok_mlq", RESTACK.format(out="rs_vok_mlq").replace(
        "    direction: z\n", "    direction: z\n    notes: \"첫 줄\t\n      둘째 줄\"\n", 1))
    check("restack: 이어지는 큰따옴표 값 속 줄 끝 탭은 그대로 두 층", rc == 0 and "2 layers -> 2 layers" in out, f"rc={rc} {out[-250:]}")
    rc, out = run_yaml(binary, d, "wrap", "wr_top", "model: cylinder_2layer.k\noutput: wr_top\nmaterial:\n"
                       "  E: 210000.0\n  nu: 0.3\ntarget_pid: [1, 2]\naxis: z\ntension: 100.0\n")
    check("wrap: 최상위 target_pid: [1, 2] 그대로", rc == 0 and "2 layers" in out, f"rc={rc} {out[-250:]}")

    print()
    if FAILS:
        print(f"FAIL {len(FAILS)}")
        for f in FAILS:
            print("  -", f[:300])
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
