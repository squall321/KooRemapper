$ 3-layer stacked box: Steel / Polymer(VE) / Aluminum
$ 2x2 in-plane, 3 layers in Z
$ Layer 1 (z=0~1): PID=1, Steel MAT_ELASTIC
$ Layer 2 (z=1~2): PID=2, Polymer MAT_GENERAL_VISCOELASTIC
$ Layer 3 (z=2~3): PID=3, Aluminum MAT_024
*KEYWORD
$ KOOREMAPPER-PIDREF: 2 reference(s) — restack/merge 가 비운 PID·지운 요소·지운 노드를 가리키던 자리입니다 (옮김 2, 못 옮김 0, 확인 안 함 0)
$ KOOREMAPPER-PIDREF: 등급 moved=이 덱에서 옮겼습니다, left=옮기지 못했습니다(이유가 붙습니다), manual=직접 고치세요, unknown=칸 자리 미확정, maybe=화이트리스트 밖(칸 뜻 미확인 — rc 에는 넣지 않습니다)
$ KOOREMAPPER-PIDREF: 줄 번호는 이 op 가 읽은 입력 덱 기준입니다(이 블록과 이관으로 늘어난 줄만큼 아래로 밀려 있습니다)
$ KOOREMAPPER-PIDREF [PID] line 36 *MAT_ADD_THERMAL_EXPANSION (moved): 열팽창 계수를 합친 파트의 새 카드에 섞고 이 카드는 지웠습니다
$ KOOREMAPPER-PIDREF   |          1         0  1.20E-05
$ KOOREMAPPER-PIDREF [PID] line 39 *MAT_ADD_THERMAL_EXPANSION (moved): 열팽창 계수를 합친 파트의 새 카드에 섞고 이 카드는 지웠습니다
$ KOOREMAPPER-PIDREF   |          3         0  2.30E-05
$ KOOREMAPPER-PIDREF-END
$
$ ==================== MATERIALS ====================
$
*MAT_ELASTIC_TITLE
Steel_E210
$#     mid        ro         e        pr        da        db  not used
         1 7.850E-09    210000      0.30       0.0       0.0       0.0
*MAT_GENERAL_VISCOELASTIC_TITLE
Polymer_VE
$#     mid        ro      bulk       pcf        ef      tref         a         b
         2 1.200E-09 3.000E+03       0.0       0.0       0.0       0.0       0.0
$#    lcid        nt    bstart     tramp     lcidk       ntk   bstartk    trampk
         0         0       0.0       0.0         0         0       0.0       0.0
$#      gi     betai        ki    betaki
 2.000E+02       0.0       0.0       0.0
 5.000E+01 1.000E+00       0.0       0.0
 1.000E+02 1.000E+02       0.0       0.0
*MAT_PIECEWISE_LINEAR_PLASTICITY_TITLE
Aluminum_024
$#     mid        ro         e        pr      sigy      etan      fail      tdel
         3 2.700E-09     70000      0.33     280.0       0.0       0.0       0.0
$#      c         p      lcss      lcsr        vp     lcf    unused
       0.0       0.0         0         0       0.0         0       0.0
$
$ ==================== CTE ====================
$
$ PID LCID MULT — LCID 0 이면 MULT 가 열팽창 계수다(Vol_II 2-139). Steel 1.2E-05 · Aluminum 2.3E-05
$
$ ==================== SECTIONS ====================
$
*SECTION_SOLID
$#   secid    elform
         1         1
*SECTION_SOLID
$#   secid    elform
         2         1
*SECTION_SOLID
$#   secid    elform
         3         1
$
$ ==================== PARTS ====================
$
*PART
Steel_Layer
         1         1         1
*PART
Polymer_Layer
         2         2         2
*PART
Aluminum_Layer
         3         3         3
$
$ ==================== NODES ====================
$ 3x3 grid x 4 planes (z=0,1,2,3)
$
*NODE
         1       0.0       0.0       0.0
         2       5.0       0.0       0.0
         3      10.0       0.0       0.0
         4       0.0       5.0       0.0
         5       5.0       5.0       0.0
         6      10.0       5.0       0.0
         7       0.0      10.0       0.0
         8       5.0      10.0       0.0
         9      10.0      10.0       0.0
        28       0.0       0.0       3.0
        29       5.0       0.0       3.0
        30      10.0       0.0       3.0
        31       0.0       5.0       3.0
        32       5.0       5.0       3.0
        33      10.0       5.0       3.0
        34       0.0      10.0       3.0
        35       5.0      10.0       3.0
        36      10.0      10.0       3.0
$
$ ==================== ELEMENTS ====================
$ Layer 1 (z=0~1): PID=1
$
*ELEMENT_SOLID
$ Layer 2 (z=1~2): PID=2
$ Layer 3 (z=2~3): PID=3
$
$
$ === Merged: Homogenized_Stack ===
$
*MAT_ELASTIC_TITLE
Homogenized_Stack
$#     mid        ro         e        pr        da        db  not used
         4 3.917E-09   47635.2    0.3658       0.0       0.0       0.0
*MAT_ADD_THERMAL_EXPANSION
$#     pid      lcid      mult
         4         0 1.167E-05
*SECTION_SOLID
$#   secid    elform
         4         1
*PART
Homogenized_Stack
         4         4         4
$
$ === Merged Elements ===
$
*ELEMENT_SOLID
      13       4       1       2       5       4      28      29      32      31
      14       4       2       3       6       5      29      30      33      32
      15       4       4       5       8       7      31      32      35      34
      16       4       5       6       9       8      32      33      36      35
*END
