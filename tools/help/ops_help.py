# KooRemapper help 카탈로그 정본 — op 요약·용법·자체완결 사례 (C++ HelpCatalog.cpp 는 여기서 생성)
"""
사례 규약 (help 출력 그대로 LLM 이 따라 할 수 있게)
  files: {파일이름: 내용}  — 작업 폴더에 그대로 쓴다
  cmds : ["KooRemapper ..."] — 순서대로 실행 (앞 명령 산출물을 뒤 명령이 쓴다)
  outputs: 실행 후 반드시 생겨야 하는 파일 (검증 전용, 출력하지 않음)
  invariants: {산출물: {"bbox": [dx, dy, dz], "elements": n, "keywords": ["*MAT_ELASTIC"]}} — 산출물이
              만족해야 할 값 (검증 전용, 출력하지 않음). rc=0 만으로는 못 잡는 '돌지만 틀린' 사례를 막는다
  needs  : 사례 폴더에 미리 있어야 하는 저장소 파일 (검증 전용). 있으면 help 에 입력 조건으로 안내

tools/help/run_help_examples.py 가 빌드된 바이너리의 `help <op>` 출력을 파싱해 실제로 돌려 본다.
"""

BOX = """output: box.k
lx: 20.0
ly: 10.0
lz: 2.0
nx: 10
ny: 5
nz: 2
rho: 7.85e-9
E: 210000.0
nu: 0.3
mid: 1
secid: 1
pid: 1
part_title: PLATE
"""

BOX_CMD = "KooRemapper generate box box.yaml"
# 초기 응력을 쓰는 op 이 함께 쓰는 글(2026-12-23 · 사용자 결정 「경고한다」)
MAT_CELLS = ("  옵션 *PART(_CONTACT · _INERTIA …)의 파트 · 쉼표로 적은 재질 카드도 읽는다. PR 칸이 비면 0(Vol II). E 가 비었거나 0 · 음수, E · PR 칸이 수가 아니면 못 찾은 것이다. &이름과 <식>은 덱과 인클루드의 *PARAMETER 값으로 풀고, 그 이름의 정의가 없거나 값이 갈리거나 _LOCAL 이면 rc 1. "
             "*MAT_027 의 Card 2 에 곡선(LCID)이 있으면 A · B 가 쓰이지 않아(Vol II 2-279) E 를 모른다 — rc 1(2026-12-26)")
MAT_RANGE = ("  준 E · nu 는 E > 0 · -1 < nu < 0.5 — 하나만 주거나 범위 밖이면 그 값을 말하고 rc 1(2026-12-26 — 전엔 함께 준 E 까지 버리고 덱의 재질로 셌다). 덱의 PR 이 0.5 이상이거나 -1 이하여도 "
             "rc 1(전엔 0.6 으로 부호가 뒤집힌 응력을 썼다 · rc 0). -1 과 0 사이의 PR 은 그 값으로 센다(전엔 replace · prestress 가 거절했다)")
STRESS_TWICE = ("★초기 응력 카드가 이미 있는 덱에 또 돌리면 같은 요소에 카드가 두 벌이 된다. 덱은 그대로 쓰고(rc 0) 「초기 응력 카드가 두 벌인 요소 N 개 …」 [WARN] 한 줄로 "
                "수와 한 벌로 쓰는 법을 알린다(인클루드 안의 카드도 센다 · 세트로 적은 카드는 읽지 못한 블록으로 말한다 · 2026-12-23 — 전엔 말이 없었다). ")
STRESS_ONE_RUN = STRESS_TWICE + "한 벌로 쓰려면 앞 단계와 이번 단계를 한 assemble 의 operations 에 차례로 적어 초기 응력이 없던 처음 덱에서 한 번에 돌린다"

OPS = []


def op(name, category, summary, aliases, usage, files=None, cmds=None, outputs=None, needs=None, notes=None,
       invariants=None):
    OPS.append(dict(name=name, category=category, summary=summary, aliases=aliases, usage=usage,
                    files=files or {}, cmds=cmds or [], outputs=outputs or [], needs=needs or [],
                    notes=notes or [], invariants=invariants or {}))


def boxed(files):
    d = {"box.yaml": BOX}
    d.update(files)
    return d


# ── 메시 매핑 ──
op("map", "메시 매핑", "평면 상세 메시를 굽힌 구조화 HEX8 참조 메시에 매핑", "매핑 bent flat 굽힘 곡면",
   "KooRemapper map [--single] <bent_mesh> <flat_mesh> <output>",
   cmds=["KooRemapper generate --dim-i 20 --dim-j 5 arc demo",
         "KooRemapper map demo_bent.k demo_flat_fine.k mapped.k"],
   outputs=["mapped.k"],
   notes=["--target-pid(s) 에 평면 덱에 없는 파트 번호가 하나라도 있으면 rc 1 「map: PID N not found in model」 · 출력 없음(2026-12-22 — 전엔 없는 번호를 말없이 건너뛰었다)",
          "  값은 칸마다 정수 전체다 — 수가 아닌 값(x · 1-3 · 빈 값) · `--target-pids=1` 꼴 · 설정 파일의 target_pids 는 rc 1(2026-12-23 — 전엔 모든 파트를 매핑했다)",
          "모르는 옵션(--flipx 같은 오타)과 넷째 위치 인자는 rc 1(2026-12-23 — 전엔 말없이 건너뛰어 뒤집지 않은 산출을 냈다)",
          "bent 참조는 구조화 HEX8 이어야 한다. generate 가 bent/flat/flat_fine/flat_tet 세트를 만든다.",
          "output(과 YAML 의 prestress.output 이 낼 dynain · 메시 사본 · CSV)이 bent · flat(그 인클루드까지) · 설정과 같은 파일이면",
          "  아무것도 쓰지 않고 rc 1 — 메시 사본이 map 산출 자리인 것(output: foo.k + prestress.output: foo.dynain)만은 받는다.",
          "  재료가 없으면(E · nu 없음 · 기준과 그 인클루드에 *MAT 가 하나도 없음) 고리는 prestress.output 자리에 CSV 만 쓴다 — 그것이 map 산출과",
          "  겹치는 것도 map 이 쓰기 전에 거절한다(2026-11-07)",
          "bbox_align: source 가 평판의 크기를 바꾸면 그 평판(<output>.kr_tmp_preproc_flat.k · 평판의 카드를 그대로 · 성공이든 실패든 끝나면 지운다)이 고리",
          "  prestress 의 기준이다 — 2026-11-07 전엔 이 파일을 쓰지 않아 크기를 맞추기 전 평판을 기준으로 썼다. 그 파일을 못 쓰면(디스크 참 ·",
          "  크기 상한) [WARN] 을 내고 고리는 원래 평판을 쓴다 — 산출은 멀쩡해 종료 코드는 그대로다(2026-11-08)",
          "고리의 기준은 뒤집어도(flip_input_* · flip_x/y/z) 평판의 *PART · *SECTION · *MAT 카드를 싣는다 — E · nu 없이도 K-파일",
          "  재료로 응력(예전엔 뒤집은 기준이 메시만 실어 변형률만 냈다 · 2026-11-07)",
          "  준 E · nu 는 E > 0 · -1 < nu < 0.5 — 하나만 주거나 범위 밖이면 map 산출을 쓰기 전에 rc 1(2026-12-26 — 전엔 말없이 평판의 재질로 셌다)",
          "★뒤집기(--flip-x/y/z · --flip-input-x/y/z · YAML flip_x … · replace 의 flip_*)는 홀수 축이면 모든 솔리드의 절점 차례를 바꿔 부피를 양수로",
          "  둔다 — 20 절점의 중간절점 차례 · _ORTHO 의 A · D 도 거울(2026-12-22 — 예전엔 8 절점 육면체만 바꿔 20 절점 육면체 · 사면체 · 쐐기 · 두께",
          "  셸 · 옵션 변형이 rc 0 으로 음수 부피였다). 바르게 바꿀 수 없는 꼴(27 · 64 절점 · _DOF 스칼라 절점 · 0 아닌 두께 셸 BETA · _COMPOSITE ·",
          "  사면체 · 쐐기 _ORTHO 의 A1 = BETA)이 있으면 까닭과 함께 rc 1 — 산출을 쓰지 않는다",
          "★뒤집힌 솔리드의 면도 절점 차례를 함께 뒤집어 압력 방향을 지킨다(2026-12-22 — 예전엔 압력이 반대로 작용했다) — *SET_SEGMENT(_GENERAL 의",
          "  SEG) · *LOAD_SEGMENT(_ID · _NONUNIFORM) · *LOAD_BLAST_SEGMENT · *BOUNDARY_CONVECTION/RADIATION/FLUX_SEGMENT. 바꾼 묶음 번호와 면 수를 한 줄로",
          "  말한다. *LOAD_SEGMENT_SET 은 세트를 따른다. 짝수 축 · 비치지 않은 면은 그대로",
          "  함께 뒤집을 수 없으면 rc 1 · 산출 없음 — 인클루드 안의 면(strip 의 flatten_includes: true 로 펼친다) · 면을 번호로 적은 것(PSLDFi · SET_SLDFi ·",
          "  BRSLDFi · EF2 · EF4) · 5 · 7 절점 면 · & 칸. 붙은 솔리드로 정할 수 없는 면은 그대로 두고 [WARN]",
          "뒤집기가 바꾸지 않는 것 — 단면과 파트의 두께 셸 층 각(각이 있으면 부호를 직접 바꾼다)",
          "평판에 육면체가 없어도(사면체 · 쐐기뿐) 축이 바뀌는 매핑의 부호를 맞춘다(2026-12-22 — 예전엔 표본이 없어 통째로 음수 부피였다 · rc 0)",
          "고리 dynain 의 머리줄 $ Reference mesh: 는 임시 사본 대신 원래 평판 이름과 무엇을 한 사본인지 댄다(2026-11-08 — 지운 임시 이름을 댔다)",
          "칸 폭은 평판(flat) 덱의 `*KEYWORD` 선언 하나를 따른다(맨 8 · I10=Y 10 · LONG=Y 20 — 실수 칸은 16 · 16 · 20). 다시 쓰는 *NODE ·",
          "  *ELEMENT_SOLID 블록은 맨 키워드 아래 그 폭으로 쓰고 셸 · 두께 셸 블록은 원본 줄 그대로다. 번호가 그 칸에 안 들어가면",
          "  (8칸 덱의 `*NODE %` 블록에 9자리 번호) 쓰지 않고 rc 1 — 예전엔 칸이 붙은 덱을 rc 0 으로 썼다(2026-11-21)",
          "★옵션 변형 솔리드(*ELEMENT_SOLID_ORTHO · _DOF · _H20 · 변환 옵션 — D17)도 옮긴다 — 키워드 · 덧카드는 원본 그대로. 예전엔 그 요소만 쓰는 절점을 옮기지 않았다. COMPOSITE 셸은 맨 셸처럼 거절",
          "★_ORTHO 의 A · D(전역 재질 벡터)는 형상과 함께 돌린다 — 변형 전 · 후 요소 틀(절점 1 · 2 · 4 — AOPT 0 의 틀)로 R = T_후 · T_전ᵀ(2026-12-04 —",
          "  전엔 원문 그대로라 굽은 판의 재질 축이 평판의 전역 방향에 남았다). D 가 0(A1 = BETA 각)이면 그대로 · 고친 줄은 A · D 둘뿐",
          "★2차 솔리드(_H20 변형 · ELFORM 23 맨 두 카드)의 중간절점도 옮기고 카드는 절점 전부로 쓴다(맨 카드의 20 절점 육면체도 산출에선 *ELEMENT_SOLID_H20 — 2026-12-23)(2026-12-04 — 예전엔 중간절점을 고아로 두었고 맨 카드는 코너 여덟 한 줄로 써 중간절점이 빠졌다)"])
op("shellmap", "메시 매핑", "굽힌 QUAD4 셸을 참조로 평면 상세 메시를 매핑", "셸매핑 shell 곡면 전개",
   "KooRemapper shellmap [--thickness <t>] <bent_shell> <flat_detail> <output>",
   cmds=["KooRemapper generate --dim-i 20 --dim-j 5 arc demo",
         "KooRemapper extract-surface demo_bent.k bent_top.k --face top --output-pid 99 --thickness 0.5",
         "KooRemapper shellmap bent_top.k demo_flat_fine.k shellmapped.k"],
   outputs=["shellmapped.k"],
   notes=["단일 곡률(원통형) 면에 적합. 이중 곡률이면 왜곡 경고가 난다.",
          "  두 방향으로 굽어 펴지지 않는 기준(모서리를 둥글린 상자 · 접시 · 공)은 테두리와 가장 안쪽에서 각각 펴 옮겨 보고, 늘린 양 · 옮기지 못한 절점 · 뒤집힌 요소가",
          "  하나도 늘지 않을 때만 안쪽에서 편 것을 쓴다(2026-12-26 — 그 산출이 전과 다르다 · stackwrap · replace 도)",
          "기준 셸은 모서리로 이어진 한 장이어야 한다 — 조각이 나뉘었거나 맞닿은 자리의 절점을 합치지 않았으면 rc 1 · 출력 없음(2026-12-26 — 전엔 이어진 한 조각에 맞췄다 · rc 0)",
          "펼친 셸 밖의 절점은 평판 자리에 그대로 둔다 — [WARN] 한 줄이 못 옮긴 절점 수와 음의 야코비안이 된 요소 수를 말한다(2026-12-23 · replace 도)",
          "칸 폭은 flat_detail 덱의 `*KEYWORD` 선언 하나를 따른다(맨 8 · I10=Y 10 · LONG=Y 20 — 실수 칸은 16 · 16 · 20). 다시 쓰는 *NODE ·",
          "  *ELEMENT_SOLID 블록은 맨 키워드 아래 그 폭으로 쓰고 셸 · 두께 셸 블록은 원본 줄 그대로다. 번호가 그 칸에 안 들어가면",
          "  (8칸 덱의 `*NODE %` 블록에 9자리 번호) 쓰지 않고 rc 1 — 예전엔 칸이 붙은 덱을 rc 0 으로 썼다(2026-11-21)",
          "★_ORTHO 의 재질 방향(A · D)을 형상과 함께 돌린다(2026-12-04 — map 과 같은 셈: 요소 틀의 국소 회전 · d = 0 이면 그대로 · 전엔 원문 그대로)",
          "★인클루드 절점(2026-12-19 · 검토 결정 Q3) — 평면 덱 요소의 절점이 인클루드에 있으면 rc 1 「shellmap: 옮길 절점 N 개가 인클루드",
          "  「f」 안에 정의돼 있다 … 닫힘을 펼친 한 파일을 주십시오(strip 의 flatten_includes: true 로 펼친다)」 · 겹친 번호도 rc 1 · 출력 없음",
          "  (전엔 「0 nodes mapped」 rc 0)"])
op("unfold", "메시 매핑", "굽힌 구조화 HEX8 메시를 평면으로 전개 (map 의 역)", "전개 펼치기 flat",
   "KooRemapper unfold <bent_mesh> <output_flat>",
   cmds=["KooRemapper generate --dim-i 20 --dim-j 5 arc demo",
         "KooRemapper unfold demo_bent.k unfolded.k"],
   outputs=["unfolded.k"],
   notes=["산출 첫 줄이 굽은 덱의 칸 폭을 선언한다(*KEYWORD · *KEYWORD I10=Y · *KEYWORD LONG=Y) — 2026-11-21 전엔 I10=Y · LONG=Y 덱도",
          "  맨 *KEYWORD 아래 8칸으로 써서 9자리 번호의 칸이 붙었다(rc 0). 번호가 그 칸에 안 들어가면 쓰지 않고 rc 1",
          "두께 셸(*ELEMENT_TSHELL)은 펼쳐도 제 절점 차례(아랫면 n1-4 · 윗면 n5-8)를 지킨다 — 2026-11-22 전엔 격자 차례로 새로 매겨 두께",
          "  방향이 x · y 인 두께 셸이 다른 축으로 두께를 가졌다(rc 0). 솔리드는 격자 차례 그대로",
          "★옵션 변형 육면체(*ELEMENT_SOLID_ORTHO · _DOF · 변환 옵션 — D17)는 펴서 그 키워드 · 덧카드째 쓴다(예전엔 그 요소를 몰라 「격자가 아니다」)",
          "★_ORTHO 의 A · D 는 펴는 형상과 함께 돌린다(굽은 · 펼친 요소 틀 — 굽은 요소의 절점 1 · 2 · 4 · 2026-12-04 — 전엔 원문 그대로). D 가 0 이면 그대로",
          "★20 절점 2차 솔리드(_H20 · ELFORM 23 맨 카드)는 펼친 뒤 모서리 가운데에 중간절점을 다시 둔다(2026-12-04 — 같은 번호 · 펼친 두 코너의",
          "  가운데). 산출은 *ELEMENT_SOLID_H20 이라 섹션이 없어도 20 절점으로 읽힌다(2026-12-23). 면 · 몸 가운데 절점이 있는 2차(27 · 64 절점 …)는 rc 1 「중간절점 목록이 없다」(같은 날 앞 판은 20 절점도 rc 1)"])

# ── 메시 생성 ──
op("generate", "메시 생성", "시험용 곡면 메시 세트(teardrop·arc·torus…) 또는 YAML 박스 메시 생성", "생성 box 박스 teardrop arc",
   "KooRemapper generate [--dim-i n --dim-j n --dim-k n] <type> <output_prefix>\n"
   "KooRemapper generate box <config.yaml>",
   files={"box.yaml": BOX},
   cmds=["KooRemapper generate --dim-i 20 --dim-j 10 teardrop demo",
         BOX_CMD],
   outputs=["demo_bent.k", "demo_flat.k", "box.k"],
   notes=["type: teardrop arc scurve helix torus twist bendtwist wave bulge taper waterdrop",
          "형 모드는 <접두>_bent.k · _flat.k · _flat_fine.k · _flat_tet.k 넷을 쓴다. _flat_tet.k 는 평판 칸마다 사면체 다섯 —",
          "  (i+j+k) 홀수 칸은 거울에 비춘 나눔이라 이웃 칸과 맞닿은 사각 면을 같은 대각선으로 나눈다(맞물린다 · 2026-12-04 — 예전엔 칸마다",
          "  같은 나눔이라 안쪽 면이 한 번만 쓰인 틈 난 덱이었다)",
          "box YAML 의 mid/secid/pid/part_title 로 파트 번호·이름을 정한다. 다른 op 사례의 시작 모델로 쓴다."])
op("generate-var", "메시 생성", "구간별 요소 밀도가 다른 평면/곡선 메시를 YAML 로 생성", "가변밀도 variable density",
   "KooRemapper generate-var [--ref <flat.k>] [--no-scale] <config.yaml> <output.k>",
   files={"var.yaml": """type: flat
reference:
  dimensions:
    length_i: 100.0
    length_j: 10.0
    length_k: 2.0
elements_j: 5
elements_k: 2
variable_density:
  zone1_dense_start:
    length: 10.0
    num_elements: 10
  zone2_increasing:
    length: 20.0
    num_elements: 8
  zone3_sparse:
    length: 40.0
    num_elements: 8
  zone4_decreasing:
    length: 20.0
    num_elements: 8
  zone5_dense_end:
    length: 10.0
    num_elements: 10
"""},
   cmds=["KooRemapper generate-var var.yaml var.k"],
   outputs=["var.k"],
   invariants={"var.k": {"bbox": [100.0, 10.0, 2.0]}},
   notes=["구간 이름은 고정 5개: zone1_dense_start zone2_increasing zone3_sparse zone4_decreasing zone5_dense_end",
          "--ref flat.k 를 주면 기준 메시 크기에 맞춰 스케일한다. 곡선형은 type: curved + centerline_points",
          "reference.flat_mesh 의 상대 경로는 그 YAML 의 폴더 기준이다(2026-12-23 · 사용자 결정 — 전엔 작업 폴더에서 찾았다). --ref 는 작업 폴더 기준",
          "★centerline_points 는 목록만(2026-12-19 · 검토 D7) — 이름 붙은 칸(start: [0, 0])은 rc 1 「centerline_points 는 목록만 받는다 —",
          "  이름 붙은 칸 '<이름>'」(전엔 이름의 사전 차례로 점을 이어 p10 이 p2 앞이었다)",
          "reference · variable_density · cross_section · options 는 두 겹까지 흐름 꼴(cross_section: {width: 3, thickness: 1.5})로 적어도 줄 꼴과 같다(2026-12-26 — 전엔 말없이 버렸다 · rc 0)"])
op("battery", "메시 생성", "배터리 셀(적층·권취) 모델 + 스웰링 덱(준정적 과도해석) 생성", "배터리 셀 pouch swelling 스웰링",
   "KooRemapper battery <config.yaml>",
   needs=["examples/battery/swell/stacked/stacked_swell.yaml"],
   cmds=["KooRemapper battery examples/battery/swell/stacked/stacked_swell.yaml"],
   outputs=["examples/battery/swell/stacked/battery_stacked_swell_tier0_phase1.k"],
   notes=["설정 키가 많아 저장소 예제(examples/battery/swell/stacked|wound/*.yaml)를 복사해 고쳐 쓰는 편이 안전하다.",
          "output 경로의 폴더가 있어야 한다.",
          "mode: swell · bare 는 준정적 과도해석이다 — *CONTROL_DYNAMIC_RELAXATION 카드의 IDRFLG 가 0 이라 이완 단계가 없고 dr_endtim(ENDTIM)까지 푼다.",
          "  평형은 끝난 뒤 운동에너지로 본다. dr_tolerance · dr_factor · dr_nrcyck 는 그 카드의 칸에 적힐 뿐 해석에 쓰이지 않는다",
          "★mode: swell 의 온도는 dr_endtim 의 앞 절반에 0 에서 1 로 오르고 그 뒤로 1 이다(2026-12-24 · 사용자 결정 — bare 의 외압과 같은 시간). 전엔 처음부터 1 이었다 —",
          "  LS-DYNA 는 시작 온도를 기준으로 삼고 바뀐 만큼만 팽창시키므로(Vol_I 33-169) 매뉴얼대로면 전의 덱은 부풀지 않는다. 다시 지어 다시 푼다. 솔버로는 재지 못했다",
          "  앞 판이 이미 부푼 use_dynain 사슬(phase_modes: [swell, swell] · 맨 위 swell + phases: [1, 2])의 뒤 판은 1 로 붙든다 — 다시 올리면 두 번 부푼다.",
          "  dynain_file 을 손으로 적은 덱은 늘 올린다. 온도를 올리는 덱에서 해석 끝 시간(dr_endtim · dent 와 side 는 termination_time)이 0 이하면 rc 1 · 덱 없음",
          "★phase: 2(use_dynain 이 아닐 때)도 온도로 부풀린다 — dent · side 는 termination_time 의 앞 절반에 부풀고 뒤 절반에 누른다(2026-12-24 · 사용자 결정). 전엔",
          "  0 초부터 누르고 부풂은 *INITIAL_STRAIN_* 뿐이었다. LS-DYNA 는 그 카드를 후처리에만 쓴다(Vol_I 28-73) — 전의 덱은 부풀지 않으니 다시 지어 다시 푼다",
          "  ramp_time 이 뒤 절반보다 길면 뒤 절반에 맞춰 줄이고 [WARN] 이 몇 배 빨라지는지 말한다(기본값이 그렇다 — 0.005 · 0.005). 적은 속도로 누르려면",
          "  termination_time 을 ramp_time 의 두 배 이상으로 적는다. bare 는 외압과 온도가 dr_endtim 의 앞 절반에 함께 오른다",
          "  압입자는 앞 절반 내내 제자리에 붙들려 있다 — 셀과의 처음 틈(plate_gap)보다 많이 부풀면 압입 전에 닿는다. ramp_time 이 0 이하면 rc 1",
          "  battery 덱은 열 해석 카드(*CONTROL_SOLUTION 2 · *CONTROL_THERMAL_*)를 쓰지 않는다 — 켜면 온도 하중이 무시된다(Vol_I 33-151 · 2026-12-24)",
          "  온도 하중은 battery 가 지은 절점(절점 세트 4 Battery_All_Nodes)에만 건다(2026-12-26 — 전엔 모든 절점이라 assemble 의 기존 덱까지 걸렸고 부푸는 battery 둘이면 겹쳤다)",
          "  assemble 의 battery 는 기존 덱의 ENDTIM 이 부풂이나 압입이 끝나는 시간보다 짧을 때(부풀지 않는 dent · side 의 압입 · bare 의 외압도 — 2026-12-26),",
          "  기존 덱의 온도 하중(*LOAD_THERMAL_*)이 모든 절점에 걸렸거나 종류가 다를 때,",
          "  열 해석이 켜져 있을 때(온도 하중이 무시된다) [WARN]",
          "★하중 곡선은 끝값을 붙든다(2026-12-26) — 하중 · 운동 곡선은 마지막 점 뒤에서 0 이라(Vol_I 17-100) 압입(hold: true) · bare 외압 곡선의 마지막 점을 멀리 둔다.",
          "  전엔 누른 뒤 남는 시간이 ramp_time 의 10 % 이하면 압입자가 처음 자리로 돌아갔고(그런 덱은 다시 지어라), 해석을 dr_endtim 보다 늘리면 외압이 사라졌다. assemble 의 기존",
          "  덱이 더 길어도 누른 자리에 남는다. 압입자를 짓는 덱의 ramp_time · bare 의 dr_endtim 이 0 이하면 rc 1 · 덱 없음(전엔 시간이 늘지 않는 곡선을 rc 0 으로 냈다)",
          "★압입자의 처음 틈은 plate_gap(기본 0.1 mm · 셀 바깥 면에서)이고 indenter.offset 을 적으면 그 값이 이긴다(2026-12-24 · 사용자 결정). 전엔 plate_gap 을 읽기만 하고",
          "  늘 offset(기본 1.0)을 썼다 — 두 키를 적지 않은 덱은 틈이 준 만큼 더 누른다(적층 dent 는 0.9 mm — 전과 같게 두려면 plate_gap: 1.0)",
          "  use_dynain 덱의 틈도 부풀기 전 면에서 잰다 — 그 dynain 이 덱의 폴더에 이미 있으면 부푼 파우치가 압입자의 앞면이나 dent 의 바닥판(ground_plate.gap · 2026-12-28)을 넘어온 깊이와 적을 틈을 [WARN] 이 말한다(2026-12-26)",
          "★mode: side 의 압입자는 셀의 +X 바깥 면 옆에 놓이고 X 만 움직인다(2026-12-24). 전엔 권취 원통이 셀 아래 바닥판 속에 있었고, SPC 가 누르는 X 를 묶고 Z 를 풀었다 —",
          "  전의 side 덱으로 낸 결과는 쓰지 않는다. indenter.cx 는 side 에서 쓰지 않는다",
          "★셀의 받침(2026-12-27) — dent 는 바닥판과 셀의 접촉(CID 3 Ground_Plate_to_Cell), side 는 절점 세트 1(Fix_Bottom_Edge)의 *BOUNDARY_SPC_SET. 전엔 둘 다 없어 압입자가",
          "  놓여 있는 셀을 밀었다 — 전의 dent · side 덱으로 낸 결과는 쓰지 않는다. 받침을 손으로 더하던 덱은 그 카드를 뺀다",
          "  셀은 ground_plate.gap(기본 0.1 mm)만큼 밀린 뒤에야 바닥판에 닿는다. 압입이 그 전에 끝나면 [WARN]. 기본값은 2026-12-28 에 1.0 에서 줄였다(기본 압입이 바닥판에",
          "  닿기 전에 끝났다). 적지 않은 dent 덱은 다시 지으면 결과가 달라진다 — 전과 같은 자리는 적층 1.0 · 권취 0.9235. 얇은 셀보다 두꺼운 적층의 PCM 이 바닥판에 걸리면 [WARN]",
          "  틈은 적층 · 권취 모두 파우치의 바깥 면에서 잰다(2026-12-28 — 전엔 권취만 중심면에서 재어 두께의 절반만큼 좁았다). 겹친 채로 시작하면 [WARN]",
          "★(stacked) 파우치와 맨 바깥 집전체를 떨어진 채로 묶는다(2026-12-27 · *CONTACT_TIED_SHELL_EDGE_TO_SURFACE_BEAM_OFFSET · 묶는 거리 = 틈의 1.1 배). 전엔 기본 치수면 tier 0 부터",
          "  묶이지 않았다 — 적층 덱은 모두 다시 짓는다. 절점을 나눠 쓰는 PCM 강체 둘(PID 30 · 31)은 *CONSTRAINED_RIGID_BODIES 로 합친다. LS-DYNA 로는 재지 못했다",
          "(wound) pouch.r_fillet 이 셀 두께의 절반보다 크면 절반으로 줄여 짓고 [WARN](2026-12-24 — 전엔 얇은 셀의 파우치 윗면이 솟거나 아랫면에 겹쳤다)",
          "  그런 덱(기본값이면 9 바퀴 이하)은 절점 번호도 바뀌었다 — 전에 푼 phase 1 의 dynain 을 새 phase 2 에 물리지 말고 phase 1 부터 다시 짓는다",
          "(wound) side 는 기본값이면 빈 파우치 모서리만 누른다 — 감은 층까지 2.45 mm · displacement 1.1. pouch.r_fillet 을 줄이거나 displacement 를 늘린다",
          "★mode: bare 의 external_pressure 는 파우치를 안으로 누른다(2026-12-24 — 전엔 바깥으로 당겼고 적층은 아랫면이 반대였다). airbag_fill 의 세그먼트도 모두 바깥을 본다 —",
          "  전에 만든 bare · airbag_fill 덱은 다시 지어 다시 푼다",
          "쓸 덱(batch 면 전부)이 설정 YAML 과 같은 파일이면(링크 · 철자가 달라도) 아무 덱도 쓰지 않고 rc 1(2026-11-08 전엔 덮고 rc 0)",
          "(stacked) 탭(tabs.pos_x_center · neg_x_center — 기본 17.5 · 52.5 는 폭 70 셀 기준)이 셀과 겹치지 않으면 rc 1",
          "  (2026-11-08 전엔 탭 줄이 격자 밖을 읽어 덱에 없는 절점을 가리키고 rc 0). no_pcm 이면 탭을 짓지 않는다",
          "(stacked) 탭이 셀 끝을 넘으면 셀 안 격자 열로 좁혀 짓고 [WARN] 이 지은 범위를 댄다(2026-11-22 — 전엔 말없이 좁혔다)",
          "(stacked) 탭을 짓지 않으면(no_pcm · 단독 swell · bare) 탭 PART 카드 · 셀 파트 세트 칸도 쓰지 않는다(2026-11-23 — 전엔 요소 없이 썼다)",
          "(stacked) 압입자를 짓지 않으면(no_impactor · no_fixture · 단독 swell · bare) Impactor · Ground_Plate PART 카드도 압입자 접촉",
          "  Indenter_to_Cell 도 쓰지 않는다(2026-12-03 — 전엔 no_impactor 의 dent · side 덱이 요소 없는 PART 100 · 101 을 쓰고 그 접촉이",
          "  PID 100 을 가리켰다). 강체(압입자 · 바닥판 · PCM)를 하나도 짓지 않으면 강체 섹션 SECID 11 · 재질 MID 7(*MAT_RIGID)도 쓰지",
          "  않는다(적층 · 권취 — 전엔 늘 썼다)",
          "(wound) 바닥판 · PCM 솔리드는 바로 선 차례(2026-11-23 — 전엔 모두 뒤집혀 info 가 Negative Jacobian 25) · tied 접촉 Card 3 은 실수꼴",
          "mode 는 dent(기본) · side · bare · swell 가운데 하나 — 다른 값(batch.phase_modes 도)이면 덱을 쓰지 않고 rc 1(2026-11-22 ·",
          "  못 압입자는 mode: side 에 indenter.type: nail). 전엔 적층은 압입자 없이 없는 세트를 묶고 권취는 움직이지 않는 압입자를 지었다",
          "단독 mode: swell · bare 는 고정구 넷(압입자 · 바닥판 · PCM · 탭)을 다 뺀다. batch.phase_modes 의 swell · bare 판은 압입자 · 바닥판만",
          "  빼고 탭 · PCM 은 둔다 — phase 1 의 셀 · 탭 · PCM 번호가 phase 2 와 같다(dynain 사슬). dent · side 판은 맨 위 mode 가 swell 이어도",
          "  고정구를 짓는다(2026-11-22 · 사용자 결정 — 전엔 맨 위 mode 의 고정구를 물려받아 권취 swell 판이 경계 없는 압입자를 싣고 맨 위",
          "  swell 의 dent 판은 압입자 없이 나왔다). 권취는 탭 · PCM 을 압입자보다 먼저 지어 고정구 덱(dent · side)의 그 번호가 바뀌었다",
          "덱의 PART · 경계 카드는 덱에 있는 재질 · 섹션 · 세트만 가리킨다(2026-11-22 · info --strict 144 덱 — 권취 나선 판 flat: false 까지)",
          "  — 적층 side 는 바닥판도 짓고",
          "  no_impactor: true 면 압입자 · 바닥판 세트를 묶지 않는다(셀을 묶는 경계는 쓰는 쪽 몫). 전엔 적층 전해질 → 없는 MID 8 ·",
          "  side SPC → 없는 세트 3 · no_impactor → 없는 세트 2 · 3 · 권취 core_fill · 나선 판 전해질 → 없는 섹션 33 으로 LS-DYNA 가",
          "  멈췄다(rc 0 · 나선 판은 3차 6판에 고쳤다)",
          "all_shell: true 는 전극 · 섞은 집전체 · 위아래 전해질(적층 PID 14)을 셸로 짓고 층 두께를 *SECTION_SHELL 에 적는다 — solid_electrode 보다 앞선다",
          "  (2026-12-28 — 전엔 두께 셸 · 솔리드 섹션을 가리켜 셸에 두께가 없었다. OpenRadioss 는 그 덱을 받지 않는다 — 전에 만든 all_shell 덱은 다시 짓는다)",
          "개수는 지을 수 있는 값만 받는다 — n_unit_cells · n_winds · n_radial · n_x · n_y · n_fillet_segs 는 1 이상, n_circ 는 3 이상. 그 칸을 쓰는 덱에서 모자라면",
          "  덱을 쓰지 않고 rc 1 로 칸과 적은 값을 말한다(2026-12-28 — 전엔 요소 없는 파트나 없는 파트를 가리키는 묶기를 rc 0 으로 냈다)",
          "assemble 의 - type: battery 도 같은 규칙 — 이 설정의 output 은 이 설정 폴더, 항목에 준 output 은 assemble YAML 폴더 기준이고",
          "  주 덱의 *INCLUDE 는 주 덱 폴더 기준 이름으로 적는다(2026-11-07 전엔 둘 다 작업 폴더 기준) — 솔버처럼 주 덱이 실제로 놓인",
          "  폴더에서 센다(주 덱 폴더가 링크면 실제 경로로 · 2026-11-08 전엔 글자로만 세어 ../ 가 다른 곳에 닿았다)",
          "assemble 안에서는 기존 모델과 실제로 겹치는 족의 번호만 기존 최대값 위로(그게 8칸 상한을 넘으면 빈자리로) 옮겨 얹는다",
          "  (절점 · 요소 · 파트 · 섹션 · 재질 · 열 재질 · 모래시계 · 세트 · 접촉 · 곡선 — 2026-11-08 전엔 그대로 끌어와 겹쳤고, 그 뒤엔",
          "  겹치지 않아도 늘 옮겨 큰 번호 덱이 8칸 상한으로 rc 1). help assemble 의 node_id_offset · elem_id_offset · use_include",
          "assemble 은 이 덱의 카드를 전부 싣는다 — *CONTROL_* · *DATABASE_* · 고정구(압입자 · 바닥판 · PCM · 탭) · 경계조건 · 하중 · 접촉 ·",
          "  곡선이 주 덱의 것 옆에 실려 같은 제어 카드가 두 번일 수 있다(고르지도 알리지도 않는다 — 어느 것을 남길지는 뒤에 정할 일 ·",
          "  2026-11-08 사용자 결정). 지금 덜 수 있는 것은 고정구뿐(no_fixture: true)",
          "dynain_file 은 경로가 아니라 *INCLUDE_DYNAIN 에 그대로 찍히는 문자열이다 — 산출 덱 옆에서 솔버가 찾을 이름으로 적을 것",
          "덱 이름은 <output><tier>_phase{1|2}.k — batch.model_types 에 종류가 둘 이상이면 <output>_<model_type><tier>_phase{1|2}.k",
          "  (자동 dynain_file 도 같은 규칙 — 폴더 없는 덱 옆 이름, batch.phases 에 1 · 2 가 다 있을 때만. 2026-11-07 전엔 다른 폴더의",
          "  YAML 이면 그 폴더가 붙었다). 그래도 두 조합이 같은 이름이면(tiers: [0, 0.2] · phases: [1, 3]) 아무 덱도 쓰지 않고 rc 1 로",
          "  겹친 조합을 짚는다(2026-11-07 전엔 종류도 이름에 없어 뒤 조합이 덮고 rc 0)",
          "swelling.enabled 는 적으면 그 값이 이긴다 — false 면 mode: swell · phase 2 덱의 열팽창 카드와 온도 하중을",
          "  쓰지 않는다. 생략하면 phase 2 · mode: swell 에서 켠다(2026-12-03 — 전엔 읽지 않아 false 여도 늘 켰다). 스웰링 덱이 하나도",
          "  없는 설정(phase 1 · dent …)에 true 면 경고 한 줄",
          "materials.al_cc · cu_cc 의 E 나 nu 를 주면 *MAT_JOHNSON_COOK 의 G 를 E / 2(1 + nu) 로 셈하고, merge_cc: true 의 섞은 집전체도 준",
          "  E · nu · rho 로 섞는다(2026-12-23 — 전엔 G 와 섞은 집전체가 프리셋 그대로였다). 주지 않으면 전과 같은 덱",
          "merge_cc: true 의 섞는 몫은 두 포일의 두께 비다 — 구리 = cu_cc / (cu_cc + al_cc) · 기본 두께면 0.4(2026-12-26 — 전엔 두께를 바꿔도 구리 0.4 · 알루미늄 0.6)",
          "(stacked) pouch_expand_ratio 의 *INITIAL_STRESS_SHELL 은 두께 점마다 T(-1 ~ 1) · SIGXX · SIGYY 차례다(2026-12-23 — 전엔 T 칸을 빼고 적어 한",
          "  칸씩 밀려 한 방향 응력으로 읽혔다). 응력은 파우치 재질의 E × 비율이고 셸마다 그 면 안의 두 축에 건다(2026-12-26 — 전엔 materials.pouch.E 를 보지",
          "  않고 70000 을 곱했고 옆면에도 XX = YY 라 면 밖 응력이었다)",
          "(wound) layer_gap_frac 은 맨 위와 wound: 아래 둘 다 받는다 — 둘 다면 wound: 쪽이 이기고 값이 다르면 경고 한 줄(2026-12-03 —",
          "  전엔 맨 위만 읽어 wound: 아래에 적은 권취 스웰 예제 아홉의 0.1 이 0 이었다 · 그 예제 덱은 감은 층 사이가 벌어진다)",
          "contact.depth 는 모든 자동 접촉 Card A 의 DEPTH 칸에 쓴다(기본 5 · 2026-11-22 · 사용자 결정 — 전엔 읽기만 하고 늘 5). 정수 0",
          "  이상만 받는다 — 음수(하중 곡선 번호)나 정수가 아닌 값은 덱을 쓰지 않고 rc 1. contact.soft 는 읽기만 한다(SOFT 는 접촉마다",
          "  면 대 면 1 · 셀 자기 접촉 2) — 적으면 [WARN]",
          "자동 접촉은 Card A 뒤에 Card B(기본값 — PENMAX 0.0)와 Card C(IGNORE 1)를 매뉴얼 차례로 쓴다(2026-11-08 — 예전엔 MPP Card 1",
          "  꼴의 줄을 Card B 자리에 써서 LS-DYNA 가 PENMAX = 1 로 읽고 IGNORE 는 먹지 않았다 · 물성이 바뀐다)",
          "use_dynain: true 인데 dynain_file 이 비었고 자동 이름도 없으면(홑 실행 · assemble · phases 에 1 · 2 가 다 있지 않은 batch)",
          "  *INCLUDE_DYNAIN 을 쓰지 않고 그 덱 이름을 [WARN] 으로 알린다(2026-11-08 전엔 말없이 빠졌다)",
          "batch 의 조합 하나라도 못 만들면(쓸 수 없는 경로 · 모르는 model_type) 나머지는 끝까지 만들고 rc 1 · 못 만든 조합과 덱 이름을",
          "  끝에 모아 적는다(2026-11-07 전엔 실패를 버리고 rc 0)",
          "★batch 목록(2026-12-19 · 검토 결정 Q6) — tiers · phases · model_types · phase_modes 의 블록 꼴(값 없는 키 아래 「- a」 줄)을 흐름 꼴",
          "  [a, b] 과 똑같이 읽는다(같은 덱). 빈 칸([0, , 1] · 값 없는 대시 줄) · 값도 항목도 없는 키는 rc 1 · 끝 쉼표 [0, 1, ] 는 칸이 아니다",
          "  (전엔 tiers · phases 블록 rc 1 · model_types · phase_modes 블록은 말없이 버려 한 판 rc 0 · 빈 칸은 건너뛰었다)",
          "구역(geometry · materials · contact …)은 두 겹까지 흐름 꼴(materials: {al_cc: {E: 50000}})로 적어도 줄 꼴과 같다(2026-12-26 — 전엔 말없이 버렸다 · rc 0)",
          "덱에 쓰이지 않는 값은 [WARN] 한 줄로 말한다 — 권취(model_type: wound)의 pouch_expand_ratio · merge_cc: true, 어느 꼴이든 pouch_gap",
          "  (2026-12-26 — 전엔 말없이 버렸고 섞은 집전체의 쓰이지 않는 재질 카드를 적었다 · rc 0 그대로). batch.model_types 에 적층이 있으면 앞의 둘은 그 덱에 쓰이므로 말하지 않는다",
          "  단위셀이 하나인 적층의 merge_cc: true 도 같다 — 합칠 집전체가 없다(2026-12-28 — 전엔 말없이 쓰이지 않는 재질 카드를 적었다)",
          "pouch_expand_ratio · target_thickness · geometry.capacity 의 음수는 쓰지 않는다 — 안 적은 것으로 보고 [WARN] 한 줄(2026-12-26 — 전엔 말없이 버렸다 · 산출은 그대로)"])
op("cclip", "메시 생성", "육면체 파트를 힘-변위로 보정한 C형 스프링 클립(눌린 상태 초기응력)으로 치환", "클립 spring 스프링 접점",
   "KooRemapper cclip <config.yaml>",
   files={"board.yaml": """output: clip_board.k
lx: 3.0
ly: 1.5
lz: 0.5
nx: 6
ny: 3
nz: 1
rho: 8.36e-9
E: 131000.0
nu: 0.3
mid: 2
secid: 2
pid: 2
part_title: CCLIP_ANT_01
""", "cclip.yaml": """model: clip_board.k
output: clip_board_cclip
mode: analytic
attach: none
stress_output: embed
free_output: true
calibration:
  point: {deflection: 0.15, force: 1.2}
  tolerance: 0.05
clips:
  - pid: 2
    overtravel: 0.15
"""},
   cmds=["KooRemapper generate box board.yaml", "KooRemapper cclip cclip.yaml"],
   outputs=["clip_board_cclip.k"],
   notes=["옛 MID 를 다른 파트가 안 쓰면 그 MID 의 구조 재질 정의만 지운다(2026-11-08) — 같은 번호 TMID 의 열 재질 · PID 꼴 덧붙임 · 쌓인 다른",
          "  재질은 둔다. 재질이 사라지므로 MID 꼴 덧붙임(*MAT_ADD_EROSION 등)은 지운다. 새 MID 는 공용 재질 훑기 위로(쌓인 재질 묶음까지)",
          "  다른 파트가 쓰는지는 옵션 꼴 *PART · 빈 제목 · 층의 재질 · 인클루드까지 센다(2026-12-26 — 전엔 그 파트가 쓰는 섹션 · 재질을 지웠다 · rc 0)",
          "★대상 솔리드를 지울 때 카드 경계는 정본 걸음(공용 리더의 카드 자리)이 정한다(2026-12-04 — 전엔 토큰 수로 갈라 _ORTHO 의 방향 줄 ·",
          "  20 절점 카드의 둘째 절점 줄을 블록에 남겼다 · rc 0). 대상에 셸 · 두께 셸(COMPOSITE 포함)이 있으면 「솔리드 파트가 아니다」 rc 1",
          "★주 덱에 없는 클립 절점(2026-12-19 · 검토 D8) — rc 1 「[cclip] pid p 의 요소가 가리키는 절점 N 개가 주 덱에 없다 …」(전엔 글 없이 rc 1)",
          "  · 겹친 번호도 rc 1 · 납작한 파트는 「상자 크기가 0 인 방향이 있다」",
          "★모르는 낱말은 rc 1 · 산출 없음(2026-12-23 · 사용자 결정) — attach(none | cnrb) · open(+ | -) · calibration.calibrate(thickness | modulus), 묶음 칸 profile · material · calibration 에 적은 낱말. clips[] 안도 같다(전엔 발을 안 붙인 클립 · + 쪽으로 벌어진 클립을 rc 0 으로 냈다)",
          "★새 형상 경고(2026-12-19 · 사용자 결정 A4) — 클립 절점은 세트 · 절점 줄에 넣지 않고, 바꾼 파트의 절점이 목록 세트 · IV · SPC 줄에",
          "  있었으면 [WARN] 「cclip: 새 형상의 새 절점 N 개는 …」",
          "attach: cnrb 의 CNRB 번호는 덱 · 인클루드의 모든 파트 번호보다 크다(2026-12-26 — 전엔 옵션 카드 뒤 · 빈 제목 · *PART + 의 파트를 못 세어 있는 번호를 다시 썼다 · rc 0)"])

# ── 메시 편집 ──
op("convert", "메시 편집", "1차 요소를 2차 요소로 (TET10·HEX20·QUAD8·TRIA6)", "2차요소 quadratic hex20 tet10",
   "KooRemapper convert <config.yaml>",
   files=boxed({"convert.yaml": """base_model: box.k
output: box_hex20
operations:
  - type: hex20
    elform: 23
"""}),
   cmds=[BOX_CMD, "KooRemapper convert convert.yaml"], outputs=["box_hex20.k"],
   notes=["덱에 없는 파트 번호가 하나라도 있으면 rc 1 「PID N not found in model」 · 출력 없음(2026-12-22 — 전엔 아무것도 안 바꾸고 rc 0)",
          "operations[].type: tet10 | hex20 | quad8 | tria6",
          "target_pid · target_pids 는 assemble 항목과 같은 규칙으로 읽는다 — all · N · N-M · [1, 3] · 「- N」 블록 목록(생략 · 0 = 모든",
          "  파트). 목록은 그 파트들을 한 처리로 바꾼다(2026-12-06 · 나눠 쓰는 섹션 — 12-03 ~ 12-05 판은 PID 마다 한 번씩 · 12-03 전엔 단독",
          "  명령이 target_pids 를 D12 경고와 함께 버리고 target_pid 의 목록도 못 읽어 모든 파트를 바꿨다)",
          "★나눠 쓰는 섹션(2026-12-06 · 사용자 결정 G2) — 바뀌는 파트가 대상 밖 파트와 한 섹션을 쓰면 바뀌는 파트만 새 SECID(인클루드까지 본 가장 큰",
          "  번호 다음 · 원 SECID 차례)의 섹션 사본(키워드 · 제목 · 나머지 칸 그대로)으로 옮겨 그 사본만 고친다. 그 섹션을 쓰는 파트가 모두 바뀌면",
          "  그대로. 전엔 대상 밖 파트의 1차 요소가 2차 ELFORM 아래 남았다(rc 0 · 되읽기 「기하를 믿을 수 없는 2차 솔리드」)",
          "★섹션을 못 바꾸면 rc 1(2026-12-23) — 대상 파트의 *PART 나 섹션이 인클루드에만 있거나 옵션 섹션 · *PART_COMPOSITE 라 ELFORM 을 고쳐 쓸 수 없으면",
          "  파일 이름과 두 길(flatten_includes: true · 카드를 주 덱으로)을 말하고 멈춘다. 인클루드의 섹션이 이미 그 ELFORM 이면 된다. *PART 카드가 덱",
          "  어디에도 없는 조각 덱은 경고하고 요소만 바꾼다. 전엔 요소만 바꾸고 「ELFORM -> 23」 이라 말했다(rc 0)",
          "★값 규칙 · 거절(2026-12-04): 칸마다 따옴표를 푼다(['2'] · ['2-3'] · 「- '2'」). 파트 번호로 못 읽는 값(2, 3 · [2, x] · 2abc) · 빈 목록 [] ·",
          "  target_pid 와 target_pids 를 함께 주면 rc 1(전엔 모든 파트로 떨어지거나 뒤 키가 앞 키를 지웠다). 빈 「target_pids:」 는 경고 한 줄 뒤 생략과 같다",
          "★변형 요소(2026-12-04 · 물려주기 규칙) — _ORTHO · _DOF 는 키워드 · Card 1 · 덧카드(A · D · NS)를 두고 절점 줄만 10 · 20 절점으로.",
          "  그 차수의 변환 옵션(_TET4TOTET10 + tet10 · _H8TOH20 + hex20)은 떼고 맨 *ELEMENT_SOLID(hex20 은 _H20)의 카드로. 절점 수 옵션(_H27 …) · 두께 셸",
          "  변형 · 다른 차수의 변환 옵션 · 쌓은 옵션은 rc 1(결정 거리 — target_pid(s) 로 뺀다). 셸 *ELEMENT_SHELL_DOF 의 quad8 · tria6 는",
          "  Card 1 만 8 · 6 절점으로 · Card 5(NS1-NS4)는 그대로(전엔 Card 5 를 버려 그 키워드에 Card 5 가 없는 덱을 rc 0 으로 냈다)",
          "★셸 COMPOSITE 의 quad8 · tria6(2026-12-04) — 층 카드(MID · THICK · B) 그대로 Card 1 의 절점만(전엔 rc 1)",
          "★셸 변환 옵션(2026-12-26) — *ELEMENT_SHELL_SHL4_TO_SHL8 의 quad8 · tria6 는 그 옵션을 떼고 8 · 6 절점 카드를 쓴다(두께 · OFFSET 옵션은 그대로).",
          "  전엔 8 절점 카드를 그 옵션 아래 적었다(rc 0)",
          "★섹션 ELFORM(2026-12-04) — *SECTION_SOLID_TITLE · *SECTION_SHELL_TITLE 은 제목 줄을 건너 Card 1 을, 한 블록에 쌓인 묶음도 저마다",
          "  고친다(콤마 Card 1 은 둘째 칸만). 전엔 _TITLE 섹션을 그대로 두고 「ELFORM -> 23」 이라 말했다(hex20 이 깨진 덱 · rc 0)",
          "★10 절점 사면체의 차례(2026-12-22) — N5 = 1-2 · N6 = 2-3 · N7 = 3-1 · N8 = 2-4 · N9 = 3-4 · N10 = 1-4 모서리의 가운데(Vol_I 그림 19-31).",
          "  전엔 N8 = 1-4 · N9 = 2-4 · N10 = 3-4 로 썼다(rc 0 · OpenRadioss 로 잰 질량이 0.70 배) — 그 덱에 tet10 을 한 번 더 돌리면 뒤 세 절점만",
          "  바로잡고 수를 말한다(번호 · 좌표 · 다른 줄은 그대로 · 두 번째는 바뀌지 않는다 · 사용자 결정 12-22). 절점 자리로 못 가리는 요소와",
          "  N5 ~ N7 도 어긋난 요소는 그대로 두고 [WARN] 으로 수를 말한다. 그런 덱을 받은 다른 명령도 덱을 읽을 때 [WARN] 한 줄로 알린다",
          "★20 절점 육면체의 카드(2026-12-23 · 사용자 결정) — hex20 이 올린 요소는 *ELEMENT_SOLID_H20 에 쓴다(EID PID / N1-N10 / N11-N20 — Vol_I 의 옵션",
          "  이름). 요소 차례는 그대로고 안 바꾼 요소는 원래 키워드 줄 아래 남는다. 전엔 옵션 없는 *ELEMENT_SOLID 에 같은 세 줄이었다 — 그 꼴의 덱도",
          "  전처럼 읽고 손대지 않은 카드는 그대로 둔다. _ORTHO · _DOF 는 그 키워드 그대로(옵션을 쌓아도 되는지 Vol_I 이 정해 두지 않았다)",
          "★이미 2차인 카드(*ELEMENT_SOLID_H20 · ELFORM 23 의 맨 두 줄 카드 · 27 · 64 절점 맨 카드)는 hex20 이 그대로 둔다(「N already second-order — unchanged」 ·",
          "  2026-12-04 · _H20 은 2026-12-23 부터 — 그 전엔 rc 1). 전엔 코너로 중간절점을 새로 지어 고쳐 쓰고 옛 중간절점을 고아로 남겼다(rc 0)",
          "  셸도 같다(2026-12-05) — quad8 · tria6 은 N5-N8 에 절점이 있는 셸(8 · 6 절점 · 옛 꼴 삼각 포함)을 그대로 둔다",
          "★이미 2차인 이웃과 맞닿은 면(2026-12-24) — 올리는 요소의 모서리를 2차 이웃(인클루드에 든 것도)이 쓰고 있으면 그 중간절점 번호를 다시 쓴다.",
          "  파트를 나눠 올려도 한 번에 올린 것과 연결이 같다. 모서리는 절점 번호로만 맞춘다(뗀 면은 잇지 않는다 · 굽은 모서리의 절점은 그 자리 그대로).",
          "  이웃끼리 중간절점이 다르면 작은 번호를 쓰고 [WARN] · 27 절점 이웃과 읽지 못한 인클루드는 새로 짓고 [WARN]. 전엔 같은 자리에 두 벌이 생겨",
          "  꼭짓점만 이어졌다(rc 0). 모서리의 1/4 ~ 3/4 밖에 있는 절점과 섹션이 1차 ELFORM 인 8 절점 셸의 뒤 네 칸은 쓰지 않고 새로 짓고 [WARN]",
          "맨 두께 셸(*ELEMENT_TSHELL)은 hex20 이 건너뛰고 경고 한 줄(2026-12-05 — 전엔 converted 로 세고 중간절점 열둘이 고아 · rc 0)",
          "★정의되지 않은 절점(2026-12-14 · 11차 검토 D2) — 대상 요소가 정의되지 않은 절점을 가리키면 rc 1 「<tet10 · hex20 · quad8 · tria6>: 대상 요소가",
          "  정의되지 않은 절점 N 개를 가리킨다(첫째 절점 … · 요소 …) — …」 · 출력 없음. 펼치지 않은 인클루드의 *NODE 는 2026-12-19 부터 읽는다(펼친",
          "  덱과 같은 산출 · 겹친 번호 · 못 읽은 인클루드는 rc 1). 전엔 원점 좌표의 중간절점을 지어 rc 0(조각 덱 examples/extract-parts/part2_include.k)",
          "★*NODE 의 TC · RC(2026-12-23) — 부모가 모두 막은 자유도를 새 절점 줄에도 적는다(convert · elform 올림 · refine · split · restack · disconnect 의 사본.",
          "  전엔 고정 면의 새 절점이 풀렸다 · rc 0). TC 와 *BOUNDARY_SPC 로 갈라 막은 부모는 합치지 않는다",
          "★새 중간절점은 부모 절점 규칙으로(2026-12-19 · 사용자 결정 K23) — 모서리 두 끝이 모두 든 목록 절점 세트(*SET_NODE · _LIST · _SMOOTH · _TITLE)에",
          "  넣고 *INITIAL_VELOCITY_NODE 는 두 끝 값의 평균(가운데라 보간과 같다) · *BOUNDARY_SPC_NODE 는 두 끝이 함께 막은 자유도로 줄을 더한다(처리가 끝날 때 ·",
          "  앞 op 이 덧붙인 세트도 · 부모 줄이 인클루드에만 있으면 주 덱 블록 · 없으면 새 블록 — 결정 B2).",
          "  *LOAD_NODE_SET 이 쓰는 세트 · 범위 꼴(GENERATE) · 그 밖의 절점 줄 카드(하중 점 · 이력 · 구속 · 질량 · 온도 — 아래 12-20) · 펼치지 않은 인클루드의",
          "  세트는 그대로 + [WARN] 한 줄.",
          "  글 「<op>: 부모 절점 규칙 — 새 절점 N 개 · 목록 절점 세트 M 개에 +K(SID … ) · …」. 전엔 새 절점이 그 어디에도 들지 않았다(rc 0 —",
          "  바닥 고정 면의 중간절점이 풀리고 낙하 속도가 없었다 · pyKooCAE K23)",
          "★꼴이 섞인 파트(2026-12-09 · 사용자 결정 F4-1) — 솔리드는 그 꼴이 아닌 요소(hex20 이면 사면체 · 오면체 · tet10 이면 육면체 · 오면체)가",
          "  남는 파트면 rc 1 「파트에 꼴이 섞였다(PID … — 오면체 N 개 · 첫 EID …) — … target_pid(s) 로 빼거나 꼴마다 파트를 나눠 돌리십시오」.",
          "  셸 quad8 · tria6 은 그 꼴이 있는 파트의 사각 · 삼각을 둘 다 올린다(elform 23 · 24 와 같다). 전엔 그 꼴만 올려 나머지가 2차 섹션 아래(rc 0)",
          "★2차 꼴이 없는 요소식(2026-12-23) — 응집(솔리드 19 ~ 22 · 셸 29 · 46 · 47) · ALE · 오일러(5 ~ 7 · 11 · 12) · 음향(8 · 14) · 2차원 셸(12 ~ 15 …) ·",
          "  사용자 정의(101 ~ 105) 섹션의 파트는 올리지 않는다. 파트를 적지 않으면 그 파트를 그대로 두고 [WARN] 으로 PID 와 까닭을 말하고(맞닿은 면의",
          "  이어지지 않는 새 중간절점 수도), 그 파트를 짚어 적었으면 rc 1 · 출력 없음. 전엔 접착층까지 20 절점 · ELFORM 23 으로 올렸다(rc 0)",
          "★6 절점 삼각형 카드는 Vol_I 꼴 N1 N2 N3 N3 m12 m23 m31 m31(2026-12-05 · G3 — 전엔 N1 N2 N3 m12 m23 m31 0 0). 리더는 옛 꼴",
          "  (N4 ≠ N3 · N5 · N6 양수 · N7 = N8 = 0)도 삼각형으로 읽는다 — 옛 꼴 카드는 그 요소를 다시 쓸 때만 새 꼴로",
          "★맨 셸 덧카드(2026-12-04) — *ELEMENT_SHELL_THICKNESS · _BETA · _MCID · _OFFSET · _DOF 는 차수를 바꿔도 Card 2 · 4 · 5 그대로 ·",
          "  새 중간절점의 THIC5-8 은 모서리 두 끝의 평균(Card 3 을 더한다 · 내림은 뺀다). 전엔 Card 2 · 3 · 4 를 버려 깨진 덱(rc 0)",
          "★맨 위 `config:` 감싸기(플랫폼이 이 op 의 설정을 그 아래로 감싸 쓴다)는 아는 줄이다 — 감싼 안의 키를 그대로 읽고 키 표로 잰다",
          "  (2026-12-04 · 예전엔 플랫폼 잡마다 「모르는 키 config」 거짓 경고). 값을 준 `config: x` · 들여 쓴 `config:` 는 모르는 키",
          "★12-20 고침(사용자 결정 Q1 · Q2 · Q3) — 「그 밖의 절점 줄 카드」 경고가 *CONSTRAINED_INTERPOLATION(ITYP 0 의 독립 · 종속 절점) ·",
          "  *INITIAL_TEMPERATURE_NODE · *BOUNDARY_TEMPERATURE_NODE · *LOAD_THERMAL_CONSTANT_NODE · _VARIABLE_NODE · *CONSTRAINED_LINEAR_GLOBAL · _LOCAL ·",
          "  *CONSTRAINED_SPOTWELD · *DATABASE_HISTORY_NODE_ID · _LOCAL 까지 본다(온도 카드는 경고만). *CONSTRAINED_INTERPOLATION ITYP 1 의 독립 절점 세트는",
          "  *LOAD_NODE_SET 처럼 그대로 + [WARN](넓히면 가중이 바뀐다). 넣은 새 절점이 그 세트 절점만으로 이룬 겉면 위가 아니면 그 수를 [WARN] 한 줄",
          "  (얇은 파트의 윗면 · 바닥 세트 — 그 파트의 꼭짓점을 모두 품은 덩어리 세트는 빼고 · 결정 G2). 매개변수(&) 세트 경고는 부모가 그 세트의 읽힌",
          "  멤버에 걸릴 때만 · 실행에 한 번. 전엔 이 카드들이 말 없이 지나갔다",
          "  (rc 0 — 보간 구속의 독립 절점 사이 새 절점 · 세트를 말 없이 넓혀 RBE3 가중이 바뀜)",
          "elform 의 음수는 쓰지 않는다 — 안 적은 것으로 보고 [WARN] 한 줄(2026-12-26 — 전엔 말없이 버렸다 · 산출은 그대로)"])
op("refine", "메시 편집", "요소를 변마다 1:2 또는 1:3 으로 균일 세분화", "세분화 refine 조밀",
   "KooRemapper refine <config.yaml>",
   files=boxed({"refine.yaml": """base_model: box.k
output: box_refined
operations:
  - type: refine
    ratio: 2
"""}),
   cmds=[BOX_CMD, "KooRemapper refine refine.yaml"], outputs=["box_refined.k"],
   notes=["덱에 없는 파트 번호가 하나라도 있으면 rc 1 「PID N not found in model」 · 출력 없음(2026-12-22 — 전엔 아무것도 안 바꾸고 rc 0)",
          "★자식의 방향(2026-12-22) — 자식은 모두 부모와 같은 방향 · 크기의 합은 부모와 같다. 전엔 사각 셸 1:3 의 아홉 가운데 하나가 꼬인 나비꼴(넓이 0 ·",
          "  이웃 둘은 1.5 배)이고 사면체 1:2 의 여덟 가운데 둘이 음의 부피였다(rc 0 — 그 판으로 쪼갠 덱은 다시 지어라)",
          "★쐐기 · 피라미드 · 사면체(2026-12-22) — 쐐기 → 쐐기 8(1:2) · 27(1:3), 피라미드 → 피라미드 6 + 사면체 4 · 피라미드 19 + 사면체 16,",
          "  사면체 → 8 · 27. 육면체 · 셸과 섞여도 면이 맞물린다(나눠 쓰는 면의 절점은 하나). 전엔 쐐기와 사면체 1:3 을 말 없이 건너뛰고(매달린 절점)",
          "  피라미드는 육면체로 쪼개 겹친 절점을 만들었다 · target_pids 의 1:3 과 솔리드 면에 붙은 셸도 면 안에 겹친 절점(rc 0 — 다시 지어라)",
          "  사면체가 섞인 파트는 *CONTROL_SOLID ESORT 를 켜야 type 10 · 15 로 풀린다(기본 0 은 축퇴 육면체 — refine 은 그 카드를 고치지 않는다)",
          "  고유 절점 7 이거나 납작하게 접힌 요소 · 두께 셸의 사면체 · 피라미드 · 변환 옵션을 단 피라미드는 rc 1(첫 요소 · PID 를 말한다)",
          "  절점 칸이 빈 요소(「절점 칸이 비었다(N8)」) · 고유 절점이 셋보다 적은 셸도 rc 1(2026-12-23 — 전엔 0 을 절점으로 세고 납작한 셸은 겹친 절점)",
          "★응집 솔리드(*SECTION_SOLID ELFORM ±19 ~ ±22 · 2026-12-23 · 사용자 결정)는 면 방향으로만 — 육면체 · 쐐기 하나가 4(1:2) · 9(1:3) 개, 두께 방향",
          "  (N1 ~ N4 → N5 ~ N8)은 한 겹. 아래 · 위 면의 새 절점은 맞붙은 솔리드의 것과 같은 번호다. 섹션을 못 읽으면 *MAT_COHESIVE_… 재질로 알고 [WARN]. 옆면을",
          "  나눠 쓰는 솔리드도 쪼개면 [WARN](매달린 절점). 전엔 두께 방향이 두 · 세 겹이 되었다(rc 0 — 다시 지어라)",
          "★면을 적은 세그먼트도 자식 면으로(2026-12-23 · 사용자 결정) — 쪼갠 요소의 면이면 *SET_SEGMENT(_GENERAL 의 SEG · DSEG)는 번호 그대로 줄만 4 · 9 로,",
          "  *LOAD_SEGMENT(_ID · _NONUNIFORM) · *LOAD_BLAST_SEGMENT · 열 경계의 _SEGMENT 는 같은 값으로 줄을 늘린다(꼭짓점마다 다른 값은 보간 — 총 힘 · 모멘트 그대로).",
          "  감김 · A1 ~ A4 등 나머지 칸은 부모의 것. 인클루드 안의 줄 · 면을 번호로 적은 줄(PSLDFi · EFi)은 그대로 + [WARN]. 전엔 부모의 꼭짓점 그대로(rc 0)",
          "★일부 파트만 쪼개면(2026-12-23) 쪼갠 면 · 모서리를 나눠 쓰는 이웃 요소에 새 절점이 이어지지 않는다(매달린 절점) — [WARN] 한 줄이 PID 와 수를 말한다.",
          "  이웃을 1:2 와 1:3 으로 다르게 쪼갠 때도 모서리 수를 말한다. 같은 ratio 로 함께 쪼개거나 타이드 접촉으로 묶는다(전엔 말이 없었다)",
          "  쪼갠 모서리에 놓인 보(*ELEMENT_BEAM)도 센다(2026-12-28 — 전엔 말이 없었다). refine 은 보를 쪼개지 않으니 새 절점에 맞춰 직접 나눈다",
          "★이미 2차인 이웃과 맞닿은 모서리(2026-12-26) — 1:2 는 새 절점을 짓지 않고 이웃의 중간절점을 다시 쓰고 그 수를 말한다(convert 와 같은 규칙).",
          "  전엔 같은 자리에 절점을 하나 더 지어 두 파트가 꼭짓점만 이어졌다(rc 0)",
          "★재질축(2026-12-23) — 육면체 · 쐐기 · 피라미드 · 셸의 자식은 N1→N2(솔리드는 N4 까지)가 부모의 변을 따라간다(AOPT 0 · 셸 _BETA). 전엔 삼각 셸의 안쪽",
          "  자식과 돌려 접은 쐐기(N1 N2 N2 N3 …)의 자식이 돌아가 있었다(rc 0 — 다시 지어라). 사면체 자식은 그 축을 낼 수 없어 AOPT 0 인 이방성 재질이면 [WARN]",
          "★한 파트의 요소가 주 덱과 인클루드에 나뉘어 있으면 rc 1 — 파일을 대고 flatten_includes: true 를 권한다(2026-12-23 — 전엔 주 덱의 것만 쪼갰다)",
          "★파트를 적지 않았는데 요소가 인클루드에만 있는 파트가 있으면 rc 1(2026-12-23 · 사용자 결정) — 그 파일과 두 길(flatten_includes: true · target_pid)을",
          "  말한다. 전엔 주 덱의 파트만 쪼개고 [WARN]",
          "★요소 번호가 겹치거나 절점 칸이 모자라 리더가 잃은 요소가 있는 덱은 rc 1(2026-12-23 — 전엔 그 요소가 산출에서 빠졌다 · rc 0). 두 줄로 적은",
          "  *ELEMENT_TSHELL 도 — 두께 셸은 한 줄 꼴뿐이다(info 는 [WARN] 만)",
          "★2차 요소는 쪼개지 않는다(2026-12-05 · G4) — 대상에 8 절점 사각 · 6 절점 삼각 셸(N5-N8 에 절점)이나 맨 2차 솔리드 카드가 있으면 rc 1",
          "  「target_pid(s) 로 그 파트를 빼거나 먼저 1차로 내린다」 — 전엔 2차 셸을 코너로 쪼개 4 절점 자식이 ELFORM 23 · 24 아래(rc 0)",
          "target_pid · target_pids 는 assemble 항목과 같은 규칙으로 읽는다 — all · N · N-M · [1, 3] (생략 · 0 = 모든 파트). 목록이면 PID 마다",
          "  한 번씩 적용한다(2026-12-03 — 전엔 단독 명령이 target_pids 를 말없이 버리고 target_pid 의 목록도 못 읽어 모든 파트를 고쳤다).",
          "  값을 비우고 아래에 「- N」 줄로 적는 블록 목록도 읽는다(2026-12-03 — assemble 도 · 전엔 둘 다 읽지 않아 모든 파트였다)",
          "★값 규칙 · 거절(2026-12-04): 칸마다 따옴표를 푼다(['2'] · ['2-3'] · 「- '2'」). 파트 번호로 못 읽는 값(2, 3 · [2, x] · 2abc) · 빈 목록 [] ·",
          "  target_pid 와 target_pids 를 함께 주면 rc 1(전엔 모든 파트로 떨어지거나 뒤 키가 앞 키를 지웠다). 빈 「target_pids:」 는 경고 한 줄 뒤 생략과 같다",
          "★변형 요소(2026-12-04 · 물려주기 규칙) — 자식은 부모 안에 놓이므로 부모의 키워드 · 덧카드를 그대로 받는다 — _ORTHO 의 A · D ·",
          "  변환 옵션(_H8TOH20 … · _TET4TOTET10) · 셸 COMPOSITE 층. _DOF(스칼라 절점을 나눌 뜻 — 셸 *ELEMENT_SHELL_DOF 도 NS 를 쓰면 · 전엔",
          "  자식을 맨 셸로 써 NS 가 글 없이 사라졌다) · 2차(_H20 …) · 두께 셸 변형은 rc 1(결정 거리)",
          "★맨 두께 셸(*ELEMENT_TSHELL)의 자식은 두께 셸이다(2026-12-04) — 부모의 절점 차례를 받아 두께 방향 그대로 · 두께 1/2 · 1/3.",
          "  assemble 의 split 도. 전엔 자식을 *ELEMENT_SOLID 로 써 두께 셸 파트에 솔리드가 섞였다(rc 0)",
          "★맨 셸 덧카드(2026-12-04) — *ELEMENT_SHELL_THICKNESS · _BETA · _MCID · _OFFSET · _DOF 의 자식은 부모 키워드에 · THIC 는 자식 코너에서",
          "  부모 절점 두께를 보간(사각형 쌍선형 · 삼각형 무게중심) · BETA · MCID · OFFSET 그대로. 전엔 맨 셸로 써 덧카드를 버렸다(rc 0)",
          "★셸 변환 옵션(2026-12-26) — *ELEMENT_SHELL_SHL4_TO_SHL8 의 자식은 부모의 키워드를 그 옵션째 받는다. 전엔 옵션 없는 셸로 써 ELFORM 23 · 24 파트에",
          "  4 · 3 절점 요소가 남았다(rc 0)",
          "★쪼개 지운 부모를 가리키는 카드(*SET_SOLID · *SET_SHELL · 이력 · 초기 응력 …)가 있으면 rc 1 · 출력 없음 · 블록마다 「<키워드>(줄 L) N 곳 · 요소 …」",
          "  (2026-12-05 · 사용자 결정 K3 — 전엔 원문 그대로 실어 없는 요소를 가리키는 덱을 rc 0). 족은 지운 요소마다 · 칸 뜻을 단정하지 못한 그 족의",
          "  블록(_GENERATE · 이력 _ID · 초기 변형률 …)도 거절 · assemble 의 type: refine 도 같다",
          "  요소 죽임 *DEFINE_ELEMENT_DEATH_*(맨 · _TITLE 의 칸 1 = EID)도 센다(2026-12-11 · 사용자 결정 K5 — _SET 은 세트 번호)",
          "  split · fillet 의 야코비안 고침은 다른 규칙이다(2026-12-12 · 사용자 결정 Q1 — 목록 멤버는 자식 번호로 · 요소 하나를 가리키는 칸만 rc 1)",
          "★정의되지 않은 절점(2026-12-14 · 11차 검토 D2) — 대상 요소가 정의되지 않은 절점을 가리키면 rc 1 「refine: 대상 요소가 정의되지 않은 절점 N 개를",
          "  가리킨다(첫째 절점 … · 요소 …) — …」 · 출력 없음. 펼치지 않은 인클루드의 *NODE 는 2026-12-19 부터 읽는다(펼친 덱과 같은 산출 ·",
          "  겹친 번호 · 못 읽은 인클루드는 rc 1). 전엔 원점 좌표의 자식 절점을 지어 rc 0(조각 덱 examples/extract-parts/part2_include.k)",
          "★새 절점은 부모 절점 규칙으로(2026-12-19 · 사용자 결정 K23) — 부모는 그 절점이 선 가장 작은 꼴의 꼭짓점(모서리 위 가운데 · 1/3 · 2/3 은 두 끝 ·",
          "  면 가운데 · 면 안 · 셸 가운데는 그 면 · 몸 가운데 · 몸 안은 그 요소). 부모가 모두 든 목록 절점 세트에 넣고 *INITIAL_VELOCITY_NODE(부모 안",
          "  보간 — 모서리 선형 · 면 쌍선형 · 요소 삼선형 가중 · 결정 B4) · *BOUNDARY_SPC_NODE(부모가 함께 막은 자유도) 줄을 더한다. *LOAD_NODE_SET 이",
          "  쓰는 세트 · GENERATE · 그 밖의 절점 줄 카드 · 펼치지 않은 인클루드의 세트는 그대로 + [WARN]. assemble 의 split 도(모서리 두 끝). 전엔 새 절점이",
          "  세트 · 절점 줄 어디에도 없었다(rc 0)",
          "★12-20 고침(사용자 결정 Q1 · Q2 · Q3) — 「그 밖의 절점 줄 카드」 경고가 *CONSTRAINED_INTERPOLATION(ITYP 0 의 독립 · 종속 절점) ·",
          "  *INITIAL_TEMPERATURE_NODE · *BOUNDARY_TEMPERATURE_NODE · *LOAD_THERMAL_CONSTANT_NODE · _VARIABLE_NODE · *CONSTRAINED_LINEAR_GLOBAL · _LOCAL ·",
          "  *CONSTRAINED_SPOTWELD · *DATABASE_HISTORY_NODE_ID · _LOCAL 까지 본다(온도 카드는 경고만). *CONSTRAINED_INTERPOLATION ITYP 1 의 독립 절점 세트는",
          "  *LOAD_NODE_SET 처럼 그대로 + [WARN](넓히면 가중이 바뀐다). 넣은 새 절점이 그 세트 절점만으로 이룬 겉면 위가 아니면 그 수를 [WARN] 한 줄",
          "  (얇은 파트의 윗면 · 바닥 세트 — 그 파트의 꼭짓점을 모두 품은 덩어리 세트는 빼고 · 결정 G2). 매개변수(&) 세트 경고는 부모가 그 세트의 읽힌",
          "  멤버에 걸릴 때만 · 실행에 한 번. 전엔 이 카드들이 말 없이 지나갔다",
          "  (rc 0 — 보간 구속의 독립 절점 사이 새 절점 · 세트를 말 없이 넓혀 RBE3 가중이 바뀜)"])
op("elform", "메시 편집", "*SECTION 의 ELFORM 변경 (필요하면 요소 차수도 변환)", "요소공식 section",
   "KooRemapper elform <config.yaml>",
   files=boxed({"elform.yaml": """base_model: box.k
output: box_elform2
operations:
  - type: elform
    target_elform: 2
"""}),
   cmds=[BOX_CMD, "KooRemapper elform elform.yaml"], outputs=["box_elform2.k"],
   notes=["target_pid · target_pids 는 assemble 항목과 같은 규칙으로 읽는다 — all · N · N-M · [1, 3] (생략 · 0 = 모든 파트). 목록은 그",
          "  파트들을 한 처리로(2026-12-06 · 나눠 쓰는 섹션 — 12-03 ~ 12-05 판은 PID 마다 한 번씩 · 12-03 전엔 단독 명령이 target_pids 를 말없이",
          "  버리고 target_pid 의 목록도 못 읽어 모든 파트를 고쳤다).",
          "★나눠 쓰는 섹션(2026-12-06 · 사용자 결정 G2) — 바뀌는 파트가 대상 밖 파트(건너뛴 파트 포함)와 한 섹션을 쓰면 바뀌는 파트만 새 SECID 의",
          "  섹션 사본으로 옮겨 그 사본만 고친다(convert 와 같다). 그 섹션을 쓰는 파트가 모두 바뀌면 그대로. 전엔 대상 밖 파트의 공식도 바뀌었다(rc 0)",
          "*PART 카드가 인클루드에만 있는 파트 — target_pid 로 고르면 rc 1(그 파일을 말한다), 모든 파트면 까닭과 함께 건너뛴다(2026-12-23 — 전엔 말이 없었다)",
          "  값을 비우고 아래에 「- N」 줄로 적는 블록 목록도 읽는다(2026-12-03 — assemble 도 · 전엔 둘 다 읽지 않아 모든 파트였다)",
          "★값 규칙 · 거절(2026-12-04): 칸마다 따옴표를 푼다(['2'] · ['2-3'] · 「- '2'」). 파트 번호로 못 읽는 값(2, 3 · [2, x] · 2abc) · 빈 목록 [] ·",
          "  target_pid 와 target_pids 를 함께 주면 rc 1(전엔 모든 파트로 떨어지거나 뒤 키가 앞 키를 지웠다). 빈 「target_pids:」 는 경고 한 줄 뒤 생략과 같다",
          "★23 올림의 20 절점 육면체는 convert 와 같이 *ELEMENT_SOLID_H20 에 쓴다(2026-12-23 · 전엔 옵션 없는 *ELEMENT_SOLID — 그 꼴의 덱도 전처럼 읽는다)",
          "★카드가 모두 떠난 옵션 블록(*ELEMENT_SOLID_H20 …)은 키워드 줄도 쓰지 않는다(2026-12-23 — 전엔 카드 없는 줄이 남았고, 그 덱을 받은 다음",
          "  refine · split · merge · restack 이 그 아래 8 절점 카드를 적어 rc 1 이었다 — 이제 그런 줄이 든 덱도 받는다)",
          "★변형 요소(2026-12-04 · 물려주기 규칙) — 올림은 convert 와 같다. 내림은 _ORTHO · _DOF(2차 파트)의 절점 줄만 8 절점으로(키워드 ·",
          "  덧카드 그대로) · 절점 수 옵션(_H20 …)은 떼고 맨 *ELEMENT_SOLID 의 8 절점 카드로. 두께 셸 변형 · 쌓은 옵션은 rc 1. 「내림」 은 메시에 2차",
          "  요소가 있을 때만이다(두 줄 꼴 1차 카드 · ORTHO 의 A · D 줄을 2차로 짐작해 한 줄로 고쳐 쓰던 것을 걷었다). 셸 *ELEMENT_SHELL_DOF 는",
          "  올림 · 내림 모두 Card 5(NS1-NS4)를 그대로 둔다(전엔 버렸다)",
          "★섹션 ELFORM(2026-12-04) — *SECTION_SOLID_TITLE · *SECTION_SHELL_TITLE 은 제목 줄을 건너 Card 1 을, 한 블록에 쌓인 묶음도 저마다",
          "  고친다(콤마 Card 1 은 둘째 칸만). 전엔 _TITLE 섹션을 그대로 두고 「changed to 2」 라고 말했다(rc 0)",
          "★숫자는 파트마다 그 섹션 종류의 ELFORM(2026-12-06 · 사용자 결정 G1) — *SECTION_SOLID · *SECTION_SHELL · *SECTION_TSHELL(1 · 2 · 3 · 5 · 6 · 7",
          "  만)마다 따로. 별칭은 제 종류 파트에만. 올림은 그 꼴이 있는 파트에만(솔리드 16 · 17 사면체 · 23 육면체 / 셸 23 사각 · 24 삼각 — 섞인 셸",
          "  파트는 둘 다) · 2차 요소가 있는 파트에 1차 수면 그 요소만 내림. Vol_I 목록 밖 수 · 꼴 없는 파트 · 솔리드 24 ~ 29 · 옵션 섹션은 섹션 그대로",
          "  + [WARN] 한 줄(까닭마다) · 끝 글은 종류마다 센다(rc 0). 전엔 한 종류로만 읽어 솔리드 섹션을 그대로 두고 「changed to 2 for 5 part(s)」",
          "★꼴이 섞인 솔리드 파트(2026-12-09 · 사용자 결정 F4-1) — 16 · 17 · 23 을 받는 파트에 그 꼴이 아닌 솔리드(사면체 · 육면체 · 오면체)가",
          "  있으면 rc 1(convert 와 같은 글 · 이미 그 차수라 섹션만 바꾸는 파트도). 전엔 그 꼴만 올리고 나머지를 2차 섹션 아래 두었다(rc 0)",
          "★정의되지 않은 절점(2026-12-14 · 11차 검토 D2) — 올림(16 · 17 · 23 · 셸 23 · 24)의 대상 요소가 정의되지 않은 절점을 가리키면 rc 1 「elform:",
          "  대상 요소가 정의되지 않은 절점 N 개를 가리킨다 …」 · 출력 없음 · 펼치지 않은 인클루드의 *NODE 는 2026-12-19 부터 읽는다. 전엔 원점 좌표의",
          "  중간절점(rc 0)",
          "★16 · 17 올림의 중간절점 차례는 convert tet10 과 같다(2026-12-22 — N8 = 2-4 · N9 = 3-4 · N10 = 1-4). 이미 10 절점인 옛 차례 요소도 convert 와 같이",
          "  뒤 세 절점만 바로잡는다(섹션만 바꾸는 파트도)",
          "★올림의 새 중간절점은 convert 와 같이 부모 절점 규칙으로 세트 · *INITIAL_VELOCITY_NODE · *BOUNDARY_SPC_NODE 에 든다(2026-12-19 · 사용자 결정 K23)",
          "★2차 꼴이 없는 요소식(응집 · ALE · 음향 · 2차원 셸)의 파트에 16 · 17 · 23 · 셸 23 · 24 — convert 와 같이 모든 파트면 그대로 두고 [WARN],",
          "  짚어 적었으면 rc 1(2026-12-23 — 전엔 접착층까지 올렸다 · rc 0). 2차원 셸의 55 는 그대로 받는다",
          "★파트를 적지 않은 1차 요소식(2 · 1 …)도 그 파트들의 섹션은 바꾸지 않고 [WARN](2026-12-23 — 전엔 접착층의 19 가 말없이 2 가 됐다 · rc 0).",
          "  같은 갈래끼리(응집 19 → 20)와 target_pid(s) 로 짚은 파트는 바꾼다",
          "★거꾸로 파트를 적지 않은 응집 요소식(19 · 20 …)은 응집 파트에만 준다(2026-12-26) — 보통 파트는 그대로 + [WARN]. 바꿀 뜻이면 PID 를 적는다(전엔 덱의",
          "  모든 파트가 응집 요소가 됐다 · rc 0)",
          "★사면체만 받는 4 · 10 · 13 · 42 · 60, 오면체만 받는 15 · ±21 · 22 · 115(2026-12-26) — 그 꼴이 없는 파트는 섹션 · 요소 그대로 + [WARN], 육면체와 섞인",
          "  파트는 rc 1, 사면체 · 오면체가 섞인 파트는 바꾸고 ESORT 를 [WARN]. 전엔 20 절점 육면체에 13 을 주면 부피 0 사면체를 썼다(rc 0)",
          "★1차 요소식(16 …) 아래 8 절점으로 적은 셸(두께 셸을 셸로 바꿔 적은 덱 — 뒤 넷이 윗면의 코너)에 23 · 24(2026-12-26) — 짚어 적었으면 rc 1, 아니면 그대로",
          "  두고 [WARN]. 먼저 1차 요소식을 주어 그 절점을 뗀 산출을 만들고 그것을 올린다. 전엔 섹션 번호만 바꿔 요소가 망가졌다(rc 0). quad8 · tria6 도 같다",
          "★같은 assemble 의 앞 disconnect full 이 만든 *SECTION_SOLID_PERI 는 옵션 섹션처럼 두고 [WARN](2026-12-26 — 전엔 「changed to 1」 이라 말했다 · rc 0)",
          "★*PART_CONTACT · *PART_INERTIA … 로 적은 파트를 짚어 적으면 rc 1 이고 그 키워드를 말한다(2026-12-26 — 전엔 「not found」 · 「*PART_COMPOSITE」).",
          "  파트를 적지 않으면 그 파트를 두고 [WARN]. 쉼표로 적은 나눠 쓰는 섹션도 사본을 짓는다(2026-12-26 — 전엔 rc 1)",
          "★내린 뒤 솔리드 · 셸이 더는 쓰지 않는 중간절점은 지우지 않고 수를 한 줄로 말한다(2026-12-23) — cleanup-nodes(mode: safe)로 지울 수 있다",
          "★올림은 이미 2차인 이웃의 중간절점을 다시 쓴다(2026-12-24 — convert 와 같다). 전엔 파트를 나눠 올리면 맞닿은 면에 두 벌이 생겼다(rc 0)",
          "★덧카드가 따라야 하는 ELFORM(2026-12-09 · 사용자 결정 F4-2) — 101 ~ 105(사용자 정의 · NIPP … 카드) · 셸 201(IGA)을 받는 파트와 섹션이",
          "  101 ~ 105 인 파트는 섹션 그대로 + [WARN](rc 0) — elform 은 그 카드를 짓지도 지우지도 않는다. 전엔 ELFORM 칸만 고쳐 덧카드 없는 101",
          "  섹션 · 덧카드가 남은 1차 섹션(strict 「망가진 카드」)을 냈다(rc 0)",
          "★같은 assemble 의 앞 op 이 지은 새 파트(주 덱 *PART 에 없는 PID — offset · restack 의 층 …)도 「전부」 · target_pid 의 대상(2026-12-12 · R4).",
          "  그 파트를 고쳐야 하면(섹션 ELFORM 이 바뀌거나 요소를 올리고 내린다) F2-2 글로 rc 1 「elform: 같은 실행의 앞 op(offset)이 더한 요소 … assemble",
          "  을 둘로 나눠 …」 · 건너뛰는 꼴 · 이미 그 ELFORM 이면 두 걸음과 같다. 전엔 새 파트 섹션을 그대로 둔 덱 rc 0 · 새 PID 지정은 「part 10 not found」",
          "★변환 옵션 내림(2026-12-04) — 1차 ELFORM 으로 내리면 _TET4TOTET10 · _H8TOH20 … 요소는 옵션을 떼고 맨 *ELEMENT_SOLID 의 같은",
          "  절점 카드로(옵션은 2차 섹션이어야 한다 — Vol_I). 전엔 섹션만 1차로 고치고 옵션을 남겼다(rc 0). 쌓은 꼴은 rc 1",
          "  셸의 *ELEMENT_SHELL_SHL4_TO_SHL8 도 같다(2026-12-26) — 1차로 내리면 그 옵션만 떼고(두께 · OFFSET 옵션은 남긴다), 23 · 24 로 올리면 옵션을 떼고",
          "  8 · 6 절점 카드를 쓴다",
          "★내림의 삼각형 판정(2026-12-12 · R6) — 옛 꼴 6 절점 삼각(N4 ≠ N3 · N5 · N6 양수 · N7 = N8 = 0 — 리더 G3 와 같다)만 N1 N2 N3 N3 으로.",
          "  리더가 사각형으로 읽는 카드(「1 2 3 4 7 0 0 0」 — N6 = 0)는 N4 를 지키고 N4 = 0 카드는 읽은 그대로. 전엔 N5 > 0 · N7 = N8 = 0 만 보아 N4 를",
          "  잃었다(「1 2 3 3」 · rc 0)",
          "  셸 카드는 그 블록의 고정폭으로 가른다(8 자리 꽉 찬 번호 · 콤마 꼴 — 2026-12-12 · 전엔 빈칸으로 갈라 못 읽고 8 절점 카드를 ELFORM 2 아래 · rc 0)",
          "★맨 셸 덧카드(2026-12-04) — *ELEMENT_SHELL_THICKNESS · _BETA · _MCID · _OFFSET · _DOF 는 차수를 바꿔도 Card 2 · 4 · 5 그대로 ·",
          "  새 중간절점의 THIC5-8 은 모서리 두 끝의 평균(Card 3 을 더한다 · 내림은 뺀다). 전엔 Card 2 · 3 · 4 를 버려 깨진 덱(rc 0)",
          "★맨 위 `config:` 감싸기(플랫폼이 이 op 의 설정을 그 아래로 감싸 쓴다)는 아는 줄이다 — 감싼 안의 키를 그대로 읽고 키 표로 잰다",
          "  (2026-12-04 · 예전엔 플랫폼 잡마다 「모르는 키 config」 거짓 경고). 값을 준 `config: x` · 들여 쓴 `config:` 는 모르는 키",
          "★12-20 고침(사용자 결정 Q1 · Q2 · Q3) — 「그 밖의 절점 줄 카드」 경고가 *CONSTRAINED_INTERPOLATION(ITYP 0 의 독립 · 종속 절점) ·",
          "  *INITIAL_TEMPERATURE_NODE · *BOUNDARY_TEMPERATURE_NODE · *LOAD_THERMAL_CONSTANT_NODE · _VARIABLE_NODE · *CONSTRAINED_LINEAR_GLOBAL · _LOCAL ·",
          "  *CONSTRAINED_SPOTWELD · *DATABASE_HISTORY_NODE_ID · _LOCAL 까지 본다(온도 카드는 경고만). *CONSTRAINED_INTERPOLATION ITYP 1 의 독립 절점 세트는",
          "  *LOAD_NODE_SET 처럼 그대로 + [WARN](넓히면 가중이 바뀐다). 넣은 새 절점이 그 세트 절점만으로 이룬 겉면 위가 아니면 그 수를 [WARN] 한 줄",
          "  (얇은 파트의 윗면 · 바닥 세트 — 그 파트의 꼭짓점을 모두 품은 덩어리 세트는 빼고 · 결정 G2). 매개변수(&) 세트 경고는 부모가 그 세트의 읽힌",
          "  멤버에 걸릴 때만 · 실행에 한 번. 전엔 이 카드들이 말 없이 지나갔다",
          "  (rc 0 — 보간 구속의 독립 절점 사이 새 절점 · 세트를 말 없이 넓혀 RBE3 가중이 바뀜)"])
op("disconnect", "메시 편집", "파트 경계 공유 절점을 분리 (CZM·파손 인터페이스)", "분리 czm 파손 interface",
   "KooRemapper disconnect <config.yaml>",
   needs=["examples/disconnect/two_hex_2part.k"],
   files={"disc.yaml": """base_model: examples/disconnect/two_hex_2part.k
output: two_hex_disc
operations:
  - type: disconnect
    mode: mefem
    target_pid: 0
    failure_strain: 0.085
"""},
   cmds=["KooRemapper disconnect disc.yaml"], outputs=["two_hex_disc.k"],
   notes=["★target_pid · target_pids(all · N · N-M · [1, 3] · 「- N」 블록)에 여럿을 적으면 적은 차례로 파트마다 돈다 — 뒤 파트는 앞 파트가 바꾼 메시를 읽고,",
          "  한 파트라도 멈추면 rc 1 · 출력 없음(2026-12-22 — 전엔 assemble 은 마지막 하나만 뗐고 단독은 목록을 못 읽었다)",
          "  target_pid 와 target_pids 를 함께 주거나 값을 비우면 rc 1. 생략 · 0 · all = 모든 파트 경계를 한 번에. 덱에 없는 PID 도 rc 1",
          "입력은 절점을 공유하는 두 파트 이상 (경계면이 없으면 실패). mode: czm | mefem | full, target_pid 0 = 모든 파트 경계",
          "★czm 의 cohesive_part_id 가 이미 쓰는 파트 번호(요소만 쓰는 PID · 인클루드의 파트 · 절점 강체 *CONSTRAINED_NODAL_RIGID_BODY 의 PID 까지)면 rc 1 ·",
          "  출력 없음. 빼면 새 번호를 준다(2026-12-28 — 전엔 같은 번호의 *PART 가 둘인 덱을 rc 0 으로 냈다)",
          "★옵션 변형(*ELEMENT_SOLID_ORTHO · _DOF … — D17)은 절점 줄(옛 한 줄 꼴이면 Card 1)만 새 절점으로 고치고 Card 1 · 덧카드는 둔다",
          "★2차 솔리드(20 절점 육면체 — ELFORM 23 맨 두 카드 · _H20 / 10 절점 사면체 — ELFORM 16)는 붙은 면의 중간절점까지 PID 마다 나눠",
          "  mefem 이 같은 자리 절점끼리 묶고 카드는 Card 1 을 둔 채 절점 줄만 고친다(2026-12-04 — 전엔 코너만 나눠 중간절점이 묶인 채 남았고",
          "  카드를 코너 여덟의 한 줄로 썼다 · _H20 은 rc 1). 27 · 64 절점 같은 그 밖의 2차 솔리드는 czm · mefem 에서 rc 1",
          "★czm 은 2차 붙은 면도 중간절점까지 접착 요소로 묶는다(2026-12-04 — 같은 날 앞 판은 rc 1 · 그 앞은 코너만 나눠 중간절점이 묶인 채).",
          "  LS-DYNA 접착 요소는 1차(8 절점 ELFORM 19 · 쐐기 21)뿐이라 2차 면을 그 면의 절점만으로 나눈다 — 20 절점 육면체 면은 코너 삼각형 넷 +",
          "  가운데 사각형 하나(접착 요소 다섯), 10 절점 사면체 면은 삼각형 넷. 삼각형은 N3 = N4 · N7 = N8(*CONTROL_SOLID ESORT > 0 이면 LS-DYNA 가",
          "  ELFORM 21 로 가른다) · 경계면은 조각마다 1차다. 1차 · 2차가 맞붙은 면 · 중간절점을 따로 가진 2차 둘은 짝이 없어 rc 1",
          "★두께 셸(*ELEMENT_TSHELL)도 나눈다 — 카드의 N1-N8 만 새 절점으로(전엔 쓰기가 두께 셸을 고치지 않아 옛 절점에 묶인 채 새 절점만",
          "  묶음 · 접착 요소에 들었다). mode full 은 두께 셸 파트를 건너뛰고 [WARN] 한 줄(그 파트만 · rc 0 — 2026-12-04 · 페리다이나믹 솔리드로",
          "  바꾸지 않는다 · 같은 날 앞 판은 rc 1 · 그 앞은 SECID 가 둘인 덱)",
          "★10 절점 사면체의 중간절점은 매뉴얼 차례(N8 = 2-4 · N9 = 3-4 · N10 = 1-4)로 고른다(2026-12-22 — 전엔 1-4 · 2-4 · 3-4 로 읽어 매뉴얼",
          "  차례 덱에서 붙은 면 밖의 중간절점을 나눴다 · rc 0). 대상 파트에 옛 차례로 적힌 요소가 있으면 czm · mefem 은 rc 1 · 산출 없음(convert",
          "  tet10 을 먼저 돌려 바로잡는다 · 사용자 결정 12-22) · 대상이 아닌 파트와 full(코너만 남긴다)은 [WARN] 한 줄",
          "4 절점 · 10 절점 사면체끼리 붙은 면도 찾는다(2026-12-04 — 면 열쇠가 셋째 절점 차례에 따라 갈려 「no inter-part faces found」 였다)",
          "★full 은 _ORTHO · _DOF 변형을 제 카드에서 절점 줄만 새 절점으로(2026-12-04 — A · D · NS 그대로). 전엔 맨 *ELEMENT_SOLID 로 다시 써",
          "  재질 방향(A · D)을 글 없이 버렸다(rc 0). 2차로 적힌 카드(덱의 10 · 20 절점 · 같은 실행의 convert · elform 이 올린 것)는 코너 여덟의 같은",
          "  키워드로 나누고 덧카드를 둔다(2026-12-23 — 전엔 한 번에는 20 절점 카드 그대로 안 나뉘고, 두 걸음은 A · D · NS 를 버렸다 · 둘 다 rc 0)",
          "★full 의 페리다이나믹 섹션(2026-12-06 · 사용자 결정 G2) — 대상 파트가 대상 밖 파트와 *SECTION_SOLID 를 나눠 쓰면 대상 파트만 새 SECID 로",
          "  옮겨 그 번호를 *SECTION_SOLID_PERI 로 짓는다(원 섹션은 대상 밖 파트 몫으로 그대로). 전엔 원 섹션을 PERI 로 바꿔 대상 밖 파트도 갔다(rc 0)",
          "★full 의 PERI 바꿔치기(2026-12-06 · N3) — 그 SECID 의 묶음만 지운다(쌓인 다른 묶음 그대로 · _TITLE 이면 *SECTION_SOLID_PERI_TITLE 로 제목 그대로).",
          "  인클루드 섹션 · *SECTION_SOLID_EFG · SPG · MISC 는 대상 파트를 새 SECID 로 옮겨 PERI(원 섹션은 남는다). 전엔 같은 SECID 가 둘이거나",
          "  첫 묶음이면 블록의 다른 묶음까지 지웠다(rc 0)",
          "  대상 파트의 *PART 카드가 인클루드에만 있으면 rc 1(2026-12-23 — 전엔 요소만 떼고 PERI 섹션 없이 rc 0)",
          "★full 과 앞 op 이 지은 새 파트(2026-12-12 · R7) — offset · restack 의 층 · fillet 의 사면체 파트(그 *PART · 섹션은 덧붙인 블록)의 섹션도",
          "  *SECTION_SOLID_PERI 로 바꾼다(두 걸음과 같다). full 두 번이면 둘째는 그 파트를 새 SECID 로 옮겨 PERI(「원 섹션은 그대로 남는다」).",
          "  전엔 새 파트 섹션이 ELFORM 1 그대로(rc 0) · 두 번이면 같은 SECID 의 PERI 둘(되읽기 strict rc 1)",
          "★assemble 에서 이어 도는 op(2026-12-22 · 사용자 결정) — 나눈 요소의 연결을 읽어야 하는 뒤 op(squeeze · refine · load …)은 rc 1 · 파일 없음",
          "  「assemble 을 둘로 나눠(앞 산출을 다음 base_model 로) 돌리십시오」. 어느 op 이 멈추는지는 help assemble",
          "★_ORTHO · _DOF 의 full 을 target_pids 여럿으로 — 둘째 파트부터 앞 파트가 나눈 연결로 센다(2026-12-22 — 전엔 쓰지 않는 절점이 남았다 · rc 0)",
          "★czm 의 여러 파트 모서리(2026-12-06 · N11) — 접착 요소의 위아래 짝을 면의 원 절점 번호로 찾는다(2차 길과 같다). 전엔 셋 이상 파트가 만나는",
          "  모서리 · 꼭짓점에서 윗면이 아랫면과 같은 절점을 받아 높은 PID 쪽이 안 묶였다(rc 0)",
          "★czm · mefem 과 2차 셸(2026-12-06 · M10) — 나눠 고쳐 써야 하는 셸이 8 · 6 절점(N5-N8 에 절점)이면 rc 1(그 파트를 빼거나 먼저 1차로).",
          "  전엔 코너만 고쳐 N5-N8 을 버렸다(ELFORM 23 아래 4 절점 · 고아 · rc 0). 같은 assemble 의 앞 op 이 올린 셸도 나눠야 하면 같은 rc 1",
          "★full 의 원 절점(2026-12-06 · 사용자 결정 F2-3) — 대상 요소만 쓰는 원 절점은 EID 가 가장 작은 대상 요소가 원 번호 그대로, 나머지 대상 요소만",
          "  같은 자리 사본. 대상 밖 요소도 쓰는 절점은 대상 밖에 남는다. 한계 — 절점을 가리키는 다른 카드(SPC · SET_NODE · 보 …)는 원 번호를 쓴 그",
          "  요소 하나에만 걸린다. 전엔 모든 절점을 새로 지어 원 절점이 고아(예제 12 · rc 0) · 오면체 N7 · N8 이 앞 요소 절점을 물었다",
          "★맨 위 `config:` 감싸기(플랫폼이 이 op 의 설정을 그 아래로 감싸 쓴다)는 아는 줄이다 — 감싼 안의 키를 그대로 읽고 키 표로 잰다",
          "  (2026-12-04 · 예전엔 플랫폼 잡마다 「모르는 키 config」 거짓 경고). 값을 준 `config: x` · 들여 쓴 `config:` 는 모르는 키",
          "★못 읽은 닫힘(2026-12-19 · C1) — 대상 요소의 절점을 못 찾으면(못 찾은 · *INCLUDE_TRANSFORM · 폭이 다른 인클루드) rc 1",
          "  「disconnect: 대상 요소가 정의되지 않은 절점 N 개를 가리킨다(…) — <까닭> — 새 절점의 자리를 짐작하지 않는다」 · 출력 없음(전엔 원점으로 읽어 rc 0)",
          "★사본은 원 절점의 세트 · IV · SPC 를 받는다(2026-12-19 · 사용자 결정 A1) — full · czm · mefem 의 절점 사본은 원 절점 하나를 부모로 K23 규칙 —",
          "  원 절점이 든 목록 절점 세트에 넣고 *INITIAL_VELOCITY_NODE 는 원 절점 값 그대로 · *BOUNDARY_SPC_NODE 는 원 절점의 자유도로 줄을 더한다",
          "  (*LOAD_NODE_SET 이 쓰는 세트 · 그 밖의 절점 줄 카드 · GENERATE 는 그대로 + [WARN]). 전엔 사본이 세트 · 절점 줄에 없었다(rc 0)",
          "★사이 면 찾기(2026-12-19 · 사용자 결정 F1 (나)) — czm · mefem 의 면 열쇠는 정본 topo::faceKey 다. 쐐기 + 사면체의 맞닿은 삼각 면을 쐐기 번호 차례와",
          "  상관없이 찾는다(전엔 쐐기 `2 3 1 1 7 8 6 6` 이면 「no inter-part faces found」 rc 1). 쐐기의 접힌 면(선)은 사이 면이 아니다 — 접힌 모서리만",
          "  나눈 두 파트는 이제 「no inter-part faces found」(전엔 넓이 0 의 접착 요소 · rc 0)",
          "★삼각 사이 면의 접착 요소(2026-12-20 · 사용자 결정 Q4) — 겹친 꼭짓점을 표준 자리 N3 = N4 · N7 = N8 에 둔다(낮은 PID 쪽이 쐐기면 전엔",
          "  [2,1,1,3] · [1,1,3,2] · [1,3,2,1] 꼴). 절점 칸이 0 인 요소가 있으면 rc 1 「disconnect: 요소 E 의 절점 칸이 0 이다(Nk) — …」(셸 N4 = 0 은 뺀다",
          "  · 전엔 망가진 덱에서 full 이 절점 0 의 사본을 지어 rc 0)"])
op("offset", "메시 편집", "셸/표면에서 두께·방향을 지정해 솔리드 층을 돌출 (tied/CZM/contact 연결)", "돌출 두께 extrude layer",
   "KooRemapper offset <config.yaml>",
   files=boxed({"offset.yaml": """base_model: box.k
output: box_offset
operations:
  - type: offset
    source_pid: 1
    element_type: solid
    thickness: 1.0
    num_layers: 2
    offset_direction: +z
    connection_mode: tied
    new_pid: 10
    material_card: |
      *MAT_ELASTIC
      $#     mid        ro         e        pr
           @MID@  7.85E-09  2.10E+05       0.3
"""}),
   cmds=[BOX_CMD, "KooRemapper offset offset.yaml"], outputs=["box_offset.k"],
   invariants={"box_offset.k": {"bbox": [20.0, 10.0, 3.0]}},
   notes=["★원 파트는 source_pid 하나 또는 target_pid · target_pids(all · N · N-M · [1, 3] · 「- N」 블록)에 여럿을 적으면 적은 차례로 파트마다 돈다 — 뒤 파트는 앞 파트가 바꾼 메시를 읽고,",
          "  한 파트라도 멈추면 rc 1 · 출력 없음(2026-12-22 — 전엔 target_pid(s) 를 말없이 버렸다)",
          "  source_pid 와 함께 주거나 값을 비우면 rc 1. new_pid 를 못 박은 채 여럿을 적으면 둘째 파트에서 rc 1",
          "★new_pid 가 이미 쓰는 번호(요소만 있고 *PART 가 없는 PID · 보 · 인클루드의 파트까지)면 rc 1 · 출력 없음. 빼면 그 모두를 본 가장 큰",
          "  번호 다음이다(2026-12-23 — 전엔 새 층의 요소가 남의 파트에 섞인 덱을 rc 0 으로 냈다)",
          "  절점 강체(*CONSTRAINED_NODAL_RIGID_BODY)의 PID 도 쓰는 번호다(2026-12-28 — 전엔 새 파트가 그 번호를 다시 냈다 · restack · merge · extract_surface 도)",
          "★offset_direction: +normal(기본) | -normal | both | +x | -x | +y | -y | +z | -z — 부호를 뺀 x · y · z 와 모르는 낱말은 rc 1 · 출력 없음(2026-12-24 — 전엔",
          "  말없이 +z 로 돋웠다)",
          "connection_mode: tied(기본) | czm | contact | none (assemble 경로도 none 허용)",
          "★contact 는 원본 면의 절점만 복제해 뗀다(2026-12-04) — 층 사이(num_layers > 1)는 이어진다. 전엔 층마다 아랫면을 복제해 둘째 층부터",
          "  앞 층에서 떨어졌다(rc 0)",
          "★czm 에는 응집 재질이 있어야 한다(2026-12-26) — czm_material_card 로 카드를 주거나, 덱에 있는 재질의 번호를 czm_mid 로 적는다. 없으면 rc 1 · 출력 없음",
          "  (전엔 정의되지 않은 재질을 가리키는 응집 파트 · rc 0). 적어 준 new_secid · new_mid · czm_part_id 와 카드를 함께 준 czm_mid 가 이미 쓰는 번호여도 rc 1.",
          "  대상이 여럿이면 카드와 czm_mid 를 함께 못 준다(czm_mid 를 빼면 대상마다 새 번호). 한 벌이 몇 줄인지 모르는 재질(*MAT_COHESIVE_… 등)의 둘째 묶음부터는",
          "  번호인지 값인지 가릴 수 없어, 적어 준 번호가 그 줄에만 있으면 그대로 쓰고 [WARN]. ",
          "★솔리드 원천(부피 요소)을 한 방향(±x · ±y · ±z · 국소 법선 없는 ±normal)으로 돌출하면 바깥 법선이 그 방향과 45° 안인 면만",
          "  돌출한다(2026-12-03) — 골라진 면이 없으면 rc 1. 예전엔 바깥면 전부를 밀어 아랫면 · 옆면이 뒤집혔다(2×2×2 상자 +z → 음의",
          "  야코비안 16). 셸 원천 · `+normal` + `use_local_normals: true`(면마다 제 법선) 길은 그대로",
          "★±normal(국소 법선 없이)인데 솔리드 원천의 바깥면이 닫혀 있으면(면적 가중 바깥 법선 합 / 면적 합 < 1e-3) 평균 법선이 정해지지",
          "  않아 rc 1 — 축 방향(±x · ±y · ±z)을 주거나 use_local_normals: true(2026-12-03 — 전엔 (0, 0, 1)로 떨어져 윗면을 돌출했다).",
          "  region 으로 연 면은 그대로 평균을 쓴다. material_cards 다층의 둘째 층부터는 첫 층이 정한 방향을 물려받는다(전엔 둘째 층의",
          "  원천인 첫 층 솔리드가 닫혀 (0, 0, 1)로 떨어졌다 — yz 면 판 +normal 이면 둘째 층이 +z 옆면으로)",
          "★material_cards 둘째 층부터는 앞 층이 만든 윗면 전부에서 돋는다 — 영역 · 45° 고르기는 첫 층만, 국소 법선이면 첫 층 절점의 법선을",
          "  물려받아 num_layers 와 같은 절점(2026-12-04 — 전엔 앞 층 바깥면을 다시 45° 로 걸러 휜 셸 위 둘째 층이 일부만 덮었다)",
          "사면체 · 쐐기(퇴화 육면체)의 삼각형 면은 겹친 절점을 하나로 쳐서 견준다 — 두 요소가 나눠 가진 안쪽 면은 바깥면이 아니다",
          "  (2026-12-04 · D13 — 전엔 사면체 둘 +z 가 안쪽 면까지 밀고 rc 0)",
          "셸 층(`element_type: shell`)은 원본 면과 떨어진 별도 면이다 — tied(기본)는 *CONTACT_TIED_SURFACE_TO_SURFACE_OFFSET 으로 원본 면에 묶는다(2026-10-17) · czm 은 거절(rc 1) · contact·none 은 묶지 않는다",
          "material_card·czm_material_card 의 MID 칸(@MID@·@CZM_MID@·숫자·라벨)은 새 MID 로 바뀐다. 값은 10열 칸 안에 둘 것",
          "material_cards: 목록으로 층마다 다른 재질 (단독 offset·assemble 모두)",
          "★material_card(또는 material_cards)는 필수다(2026-11-08) — 없으면 rc 1. 예전엔 새 *PART 에 새 MID 를 쓰고 재질 카드는 쓰지 않아",
          "  정의되지 않은 재질을 가리킨 덱이 rc 0 으로 나갔다. 원 파트와 같은 재질이면 그 카드를 MID 칸만 @MID@ 로 바꿔 적는다",
          "★prestress_mode: dual_offset 은 rc 1 · 출력 없음(2026-12-27) — 초기 응력의 식이 정해지지 않아 맞는 값을 적을 수 없다(전엔 0 이나 맞는지 모르는 값을 적었다 · rc 0).",
          "  층만 필요하면 이 칸과 inner_offset · outer_offset 을 빼고 thickness 로 짓는다. 층이 원천을 조이게 하려면 원천을 먼저 squeeze 로 줄이고(eps 음수) 그 위에 층을 짓는다",
          "★옵션 변형 솔리드(*ELEMENT_SOLID_ORTHO … — D17)로 된 파트도 원천으로 받는다(예전엔 「Source PID not found」)",
          "★원천이 20 절점 육면체(ELFORM 23 · _H20)면 돋는 층도 20 절점(ELFORM 23 · *ELEMENT_SOLID_H20)으로 짓고 붙는 면의 중간절점을 나눠 쓴다(tied ·",
          "  2026-12-04 — 전엔 코너만 써 8 절점 층이 중간절점과 떨어졌다 · rc 0). 새 중간절점은 이웃 · 위아래 층이 나눠 쓰고 휜 원천 면을 따른다.",
          "  2차 원천에 tshell · shell · czm · contact · both · dual_offset 은 rc 1(결정 거리) · 10 절점 사면체 · 1차와 섞인 원천도 rc 1",
          "★못 읽은 닫힘(2026-12-19 · C1) — 대상 요소의 절점을 못 찾으면(못 찾은 · *INCLUDE_TRANSFORM · 폭이 다른 인클루드) rc 1",
          "  「offset: 대상 요소가 정의되지 않은 절점 N 개를 가리킨다(…) — <까닭> — 새 절점의 자리를 짐작하지 않는다」 · 출력 없음(전엔 원점으로 읽어 rc 0)",
          "★새 형상 경고(2026-12-19 · 사용자 결정 A4) — 돋은 층의 절점은 세트 · 절점 줄에 넣지 않고, 원천 파트의 절점이 목록 세트 · IV · SPC 줄에",
          "  있었으면 [WARN] 「offset: 새 형상의 새 절점 N 개는 … 넣지 않았다 — 원천 절점이 목록 세트(SID …) · …에 있었다(…따로 주십시오)」",
          "new_pid · new_secid · new_mid · czm_part_id · czm_mid · shell_thickness · node_id_max · element_id_max 의 음수는 쓰지 않는다 — 안 적은 것으로 보고 [WARN] 한 줄(2026-12-26 — 전엔 말없이 버렸다 · 산출은 그대로)"])
op("wrap", "메시 편집", "원통 파트에 와인딩 인장 초기응력(후프+반경) 부여", "와인딩 인장 hoop 압입",
   "KooRemapper wrap <config.yaml>",
   needs=["examples/wrap/cylinder_2layer.k"],
   files={"wrap.yaml": """model: examples/wrap/cylinder_2layer.k
output: cylinder_wrapped
material:
  E: 210000.0
  nu: 0.3
target_pid: [1, 2]
axis: z
tension: 100.0
"""},
   cmds=["KooRemapper wrap wrap.yaml"], outputs=["cylinder_wrapped.k"],
   notes=["덱에 없는 파트 번호가 하나라도 있으면 rc 1 「PID N not found in model」 · 출력 없음(2026-12-22 — 전엔 아무것도 안 바꾸고 rc 0)",
          "입력은 축 방향 원통 솔리드 파트. tension 은 축 방향 길이당 힘 [힘/길이] — 후프 응력 = tension ÷ 요소의 반지름 방향 폭",
          "★wrap 은 솔리드만(2026-12-26 · squeeze · bend 와 같다) — 대상에 솔리드가 없으면(셸 · 두께 셸뿐) rc 1 · 출력 없음, 섞였으면 솔리드에만 쓰고 [WARN] 한 줄",
          "  (전엔 셸 번호에 *INITIAL_STRESS_SOLID 를 rc 0 으로 썼다)",
          "감는 축이 요소 안을 지나가면(속이 찬 파트의 가운데 요소) 그 요소에는 초기 응력을 적지 않고 [WARN] 한 줄이 수와 첫 EID 를 말한다(2026-12-28 — 전엔 뜻 없는 값을 적었다).",
          "  대상이 모두 그런 요소면 rc 1 · 출력 없음. 속이 빈 원통을 대상으로 주거나 center 로 축을 옮긴다",
          "axis: x | y | z(대문자도 같다 · 기본 z) — 그 밖의 낱말은 rc 1 · 출력 없음이고 받는 낱말을 말한다(2026-12-23 — 전엔 모르는 낱말을 z 로 셈했다 · rc 0)",
          "dynain_embed: true 면 초기응력 카드(*INITIAL_STRESS_SOLID)를 <output>.k 안에 넣고 .dynain 을 따로 쓰지 않는다 — assemble 과 같다",
          "  (2026-12-03 — 전엔 단독 명령이 이 키를 버려 늘 <output>.dynain 을 따로 썼다)",
          "★assemble 의 「- type: wrap」 도 target_pid(하나 · [층 목록 안 → 밖]) · target_pids · 블록 목록을 읽는다(2026-12-12 · δ8a M13 — 전엔",
          "  설정 읽기의 공통 갈래가 키를 먹고 wrap 에 넘기지 않아 늘 「wrap: no target PIDs specified」 rc 1). all 은 층 목록이 아니라 rc 1",
          "center 는 괄호 목록 꼴로 수 둘([c1, c2] · 주지 않으면 자동 중심) — 괄호가 아니거나 빈 목록 · 원소 수가 틀리면 「center 를 수 목록으로 읽지 못했다」 rc 1(2026-12-13 · 사용자 결정 Q5 · YAML null(key: · ~)도 rc 1 — 전엔 말없이 버렸다 — center: 5 는 자동 중심으로 돌았다)",
          "★못 읽은 닫힘(2026-12-19 · C1) — 대상 요소의 절점을 못 찾으면(못 찾은 · *INCLUDE_TRANSFORM · 폭이 다른 인클루드) rc 1",
          "  「wrap: 대상 요소가 정의되지 않은 절점 N 개를 가리킨다(…) — <까닭> — 초기 응력을 셈할 자리를 짐작하지 않는다」 · 출력 없음(전엔 원점으로 읽어 rc 0)",
          STRESS_ONE_RUN])
op("restack", "메시 편집", "extrude 된 솔리드를 두께·재질이 다른 층으로 다시 나눔", "적층 layer stack 두께분할",
   "KooRemapper restack <config.yaml> [--strict-no-write]",
   files=boxed({"restack.yaml": """base_model: box.k
output: box_stack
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
"""}),
   cmds=[BOX_CMD, "KooRemapper restack restack.yaml"], outputs=["box_stack.k"],
   invariants={"box_stack.k": {"bbox": [20.0, 10.0, 2.0], "elements": 100}},
   notes=["★target_pid · target_pids(all · N · N-M · [1, 3] · 「- N」 블록)에 여럿을 적으면 적은 차례로 파트마다 돈다 — 뒤 파트는 앞 파트가 바꾼 메시를 읽고,",
          "  한 파트라도 멈추면 rc 1 · 출력 없음(2026-12-22 — 전엔 assemble 은 마지막 하나만 나눴고 단독은 목록을 못 읽었다)",
          "  target_pid 와 target_pids 를 함께 주거나 값을 비우면 rc 1. 덱에 없는 PID 도 rc 1",
          "  layers[].pid 를 못 박은 채 여럿을 적으면 둘째 파트에서 그 번호가 이미 쓰여 rc 1 — 번호를 빼면 저절로 준다",
          "element_type: solid(기본) | tshell | shell, direction: auto(기본, 자동 탐지) | x | y | z (+/- 부호도 같은 축). 모르는 값은 rc=1",
          "material_card 의 mid 칸은 라벨로도 쓸 수 있다 (MID001, MAT01). 층마다 새 MID 로 바뀐다. 라벨과 카드 내용이 같으면 재질을 공유하고, 라벨이 같아도 물성이 다르면 MID 를 따로 준다",
          "그 칸에 숫자를 적으면 그 번호를 그대로 쓴다. 이미 쓰이는 번호면 'material MID 90 is already in use -> assigned MID 91' 을 찍고 새 번호를 준다",
          "*MAT_…_TITLE 의 제목 줄은 그대로 두고, 같은 MID 를 가리키는 *MAT_ADD_… 카드도 함께 새 MID 로 바뀐다. 제목 줄이 없으면 [WARN] 을 내고 'Restack Layer N'(layers[].title 이 있으면 그 제목)을 채워 내보낸다. 데이터가 두 줄 이상인 카드(*MAT_RIGID·*MAT_PIECEWISE_LINEAR_PLASTICITY 등)도 마찬가지다 — 제목 자리의 줄이 '빈 칸을 뺀 모든 칸이 수이고 두 칸 이상' 이면 데이터 줄로 보고 제목이 빠진 것으로 판정한다('7075-T6 aluminum' 처럼 글자가 섞인 진짜 제목은 제목으로 남는다). 데이터 줄 자체가 없는 카드는 rc=1",
          "층 카드도 재질 카드 검사를 거친다 — 구조가 깨지면 rc=1, 물성 값 경고(예: PR 0.6)는 [WARN] 이고 그대로 진행한다",
          "interface_contact: tied(기본) | czm | czm_auto — czm · czm_auto 는 셸 층마다(층 값이 없으면 op 값) czm_normal · czm_shear 가 0 보다 커야 하고,",
          "  czm_auto 는 drop_height 가 0 보다 큰 수여야 한다 — 아니면 rc 1 · 산출 없음 · 층 번호와 키 이름(2026-12-05 — 예전엔 FS · FD · VC 0 을 rc 0 으로 썼다)",
          "  drop_height 는 값 전체가 수여야 한다 — 「1,000」 · 「1000mm」 · 「1.0e3x」 도 rc 1(2026-12-12 · R3 — 전엔 앞머리만 읽어 「1,000」 을 1 로 · rc 0)",
          "  czm_auto 의 셸 층 카드가 *MAT_GENERAL_VISCOELASTIC · *MAT_VISCOELASTIC · *MAT_VISCOELASTIC_THERMAL(GENERAL 꼴로 읽는다 · 번호 이름 *MAT_076 · *MAT_006 · *MAT_175 도)인데 Prony 항(G_i > 0 · β_i > 0)을 하나도 못 읽으면 rc 1 ·",
          "  점탄성이 아닌 재질의 셸 층은 VC 0 으로 쓰고 층마다 안내 한 줄 「층 N(셸) — 점탄성 카드가 아니어서 VC 0」(rc 0 · 2026-12-09)",
          "카드는 10칸 고정폭 (블록 들여쓰기를 뺀 뒤 기준). 자유 형식(쉼표)도 된다. 새 SECID 는 자동",
          "새 층 PID 는 layers[].pid 로 층마다 못박거나 op 수준 pid_start 로 자동 발급 시작 번호를 옮길 수 있다(둘 다 없으면 예전처럼 모델 최대 PID + 1). 이미 쓰는 번호를 지정하면 조용히 바꾸지 않고 rc=1 — 'restack: layer 1 pid 2 is already used by this model - choose a free part ID'",
          "입력이 두 줄 포맷(*ELEMENT_SOLID (ten nodes format), 한 요소가 'eid pid' 줄 + 노드 줄)이면 지우는 요소의 노드 줄까지 함께 지우고, 새 층 요소는 표준 한 줄 포맷 *ELEMENT_SOLID 섹션을 따로 열어 쓴다 — 한 섹션에 두 포맷을 섞으면 두 줄로 읽는 쪽이 새 요소의 절반을 노드 줄로 읽는다. *ELEMENT_TSHELL 섹션의 요소도 지운다",
          "새 *SECTION 은 원 *SECTION 의 ELFORM 을, 새 *PART 는 원 *PART 의 HGID·TMID 를 물려받는다 (요소 종류가 같을 때만 — solid↔tshell 은 뜻이 달라 넘기지 않는다. EOSID 도 넘기지 않는다). 음수 ELFORM(-1 · -2 · -16 …)도 그대로다(2026-12-26 — 전엔 솔리드 1 · 셸 2)",
          "대상 파트가 강체(*MAT_RIGID/*MAT_020 또는 *PART_INERTIA)면 층을 나누지 않고 rc=1 로 거절한다",
          "입력은 extrude 된 헥사 솔리드. 두께 방향 노드 수가 곳곳에서 같아야 하고, 아니면 not a valid extrusion 으로 멈춘다",
          "thickness 는 비율로 쓰인다 — 합이 실제 두께와 달라도 실제 두께에 맞춰 나눈다. 층마다 num_elements 로 두께 방향 요소 수를 준다 (첫 층이 아래쪽)",
          "  합이 다르면 *INITIAL_STRAIN_SOLID 도 쓰는데 LS-DYNA 는 그 카드를 후처리에만 쓴다(Vol_I 28-73) — 두께 차이가 응력으로 들어가지 않는다",
          "평면 메시는 그대로 두고 두께 방향만 다시 만든다. 층마다 새 PID·SECID·MID 를 주므로 원래 *PART 는 요소 0 개인 빈 파트로 남는다",
          "★새 층 PID 는 *PART 없이 요소만 쓰는 PID · 보 · 인클루드의 파트까지 본 가장 큰 번호 다음이고, layers[].pid 가 그 가운데 하나면 rc 1",
          "  (2026-12-23 — 전엔 *PART 카드만 보아 *PART 가 없는 덱에서 새 층이 남의 파트에 섞였다 · rc 0)",
          "그 죽은 PID·지워진 요소(EID)·지워진 노드(NODE)를 가리키던 자리를 훑어 옮긴다 — 체적 의미로 쓰이는 *SET_PART_LIST·*SET_PART_TITLE 은 층 PID 전부로(한 줄 8개 규칙을 지켜 줄을 늘린다), *SET_PART_COLUMN 은 딸린 칸이 있어 죽은 PID 줄을 층마다 한 줄씩으로 늘린다(딸린 칸은 그대로 복사), tied 계열 접촉(*CONTACT_*TIED*/*TIEBREAK*/*SPOTWELD*/*CONTACT_CONSTRAINT_)은 상대측 기하를 적층 축에 투영해 층이 하나로 정해질 때만 그 층으로, 그 밖의 접촉(AUTOMATIC·ERODING·SINGLE_SURFACE)은 shell 층이 섞이지 않았을 때 층 전부를 담은 새 세트로(STYP 3→2)",
          "한 세트를 tied 와 체적 소비자가 함께 쓰면 세트를 복제해 가른다(새 SID 를 발급). 접촉은 tied 든 아니든 층이 애매하거나 shell 층이 섞이면 옮기지 않고 이유만 보고한다(left — rc 에 들어간다)",
          "PID 칸이 하나뿐인 카드(*DAMPING_PART_MASS/_STIFFNESS, *DATABASE_HISTORY_PART, *MAT_ADD_THERMAL_EXPANSION, *PART_MOVE, *BOUNDARY_PRESCRIBED_MOTION_RIGID, *DEFORMABLE_TO_RIGID, *INITIAL_VELOCITY_GENERATION)는 한 칸에 층 N 개를 담을 수 없어 manual(직접 고치세요)로 남는다 — 새 PID 가 하나뿐인 merge 는 이 칸들을 옮긴다(열팽창 카드는 섞고 지운다). 같은 카드라도 첫 칸이 세트 번호인 꼴(STYP 1 · 3 · IFSET 1 · PSET · _AUTOMATIC)은 고치지도 말하지도 않는다(2026-12-28). *ELEMENT_MASS(_PART 포함)는 집중질량을 층에 나눌 수 없어 restack 에서 manual 이다",
          "지운 중간면 노드(NODE 축)는 먼저 옮긴다 — 좌표가 똑같은 새 층 노드가 딱 하나일 때(층 두께 합·분할이 원안과 겹칠 때) *SET_NODE_LIST 구성원을 그 노드로 바꾼다",
          "옮길 곳이 없는 참조는 실제로 치운다 — *SET_NODE/_LIST/_LIST_SMOOTH 는 죽은 구성원을 빼고 남은 것만 다시 채우고, *SET_NODE_COLUMN·*SET_SEGMENT·*BOUNDARY_SPC_NODE·*LOAD_NODE_POINT·*INITIAL_VELOCITY_NODE·*CONSTRAINED_EXTRA_NODES_NODE·*ELEMENT_MASS 는 그 줄을 지우고, *DATABASE_HISTORY_NODE 는 목록에서 뺀다. 무엇을 몇 개 치웠는지 [정리] 로 찍는다",
          "*SET_NODE_*_GENERATE 범위는 고치지 않는다 — 매뉴얼이 '정의된 ID 만 들어가고 번호 구멍은 문제가 아니다' 를 명시한다(Vol_I 234577-234581). 범위가 통째로 지워져 빈 세트가 되면 [WARN] 으로 알린다. *SET_NODE_ADD 는 구성원이 노드 세트 ID 라 건드리지 않는다",
          "*CONSTRAINED_NODAL_RIGID_BODY 의 PNODE, *DEFINE_COORDINATE_NODES, *ELEMENT_BEAM/_DISCRETE/_SEATBELT 는 빼면 모델이 달라져 manual 로 보고만 한다(strict 면 rc=1)",
          "이름이 갈린 변종(*BOUNDARY_SPC_NODE_ID …)도 manual. 조인트 · 점용접 · 세그먼트 하중 · 열 경계 · 리벳 · 센서 … 은 같은 자리의 새 층 노드가 있으면",
          "  번호만 옮기고 없으면 manual(2026-12-22 —",
          "  replace · cnrb2solid · merge 와 같은 읽기). 절점 칸을 읽지 못한 줄은 [WARN] 한 줄로 센다",
          "★온도 · 열 하중 · 이력 _ID · _LOCAL · 선형 구속 · 점용접의 절점 줄은 같은 자리의 새 층 노드로 번호만 바꾸고, 옮길 자리가 없으면",
          "  줄을 빼지 않고 카드 · 줄 · 노드를 manual 로 적는다(strict 면 rc=1 · 인클루드 안까지 · 2026-12-21 · 사용자 결정 — 전엔 말없이 rc 0)",
          "★보간 구속(ITYP 1)의 독립 절점 세트가 옮길 수 없는 지운 노드를 담으면 노드를 빼지 않고 rc=1 · 출력 없음(pid_refs: warn 이어도) — 카드 · 세트 · 노드",
          "  목록을 낸다. _ADD 로 품은 세트 · 범위 꼴 · 인클루드 안도 본다(2026-12-22 · 사용자 결정 — 전엔 노드를 뺀 덱을 rc=0 으로)",
          "  노드를 칸으로 적은 보간 구속(ITYP 0 의 INID · DNID)도 같다(2026-12-23 — 전엔 지운 노드를 가리키는 덱을 썼다)",
          "요소 카드 줄 수는 어림짐작이 아니라 매뉴얼 표로 정한다 — 키워드 옵션(H20·T15·P21·H27·P40·H64·ORTHO·DOF·THICKNESS·BETA·MCID·OFFSET), 그다음 *SECTION_SOLID ELFORM 23-29, 마지막으로 줄 구조 순이다. *ELEMENT_SHELL_THICKNESS 계열은 두께 카드(중간절점이 있으면 셋째 카드까지)를 한 카드로 묶어 함께 지운다",
          "고차 정식 파트(ELFORM 23-29)는 rc=1 로 거절한다 — 이 도구는 요소마다 8 절점 모서리만 담아 중간 절점을 다시 만들 수 없다. 덱의 요소 카드 수와 리더가 읽은 수가 다를 때도 rc=1 이다(같은 번호가 다른 족 블록에도 있을 때)",
          "★새 솔리드 층이 물려받을 수 없는 요소식은 까닭을 말하고 rc 1(2026-12-26) — 덧카드가 따르는 사용자 정의 101 ~ 105 와 옵션 섹션(*SECTION_SOLID_EFG · _SPG …),",
          "  페리다이나믹 48(restack 을 먼저 하고 disconnect full), 응집 19 ~ 22 인데 솔리드 층의 재질이 응집 재질(*MAT_COHESIVE_… · *MAT_ADD_COHESIVE 를 단 재질)이 아닐 때.",
          "  ALE · 오일러 · 음향은 물려주고 [WARN] 한 줄. 섹션의 AET · COHOFF · GASKETT 도 값이 있으면 물려준다. 전엔 ELFORM 칸만 옮겼다(rc 0)",
          "★대상 파트가 옵션 변형이면(D17 부터 리더가 읽는다) 부모가 모두 같은 솔리드 변형(키워드 · 덧카드)일 때만 새 솔리드 층이 물려받는다(2026-12-04) —",
          "  섞였다 · 덧카드가 갈린다 · 2차(_H20 …) · 셸 · 두께 셸 층이면 rc=1 · 아무것도 쓰지 않는다. ORTHO 의 D = 0(BETA 각)도 물려준다",
          "  (2026-12-05 · 사용자 결정 「둘 다 물려준다」 — tetremesh 와 같다 · 그 전엔 rc 1)",
          "COMPOSITE 계열(쌓지 않은 꼴)은 층 카드 규칙(넷째 칸 0 · 빈칸인 줄이 층)으로 카드를 가른다 — 다른 파트의 그 카드는 층 줄까지 그대로. COMPOSITE 를 다른 옵션과 쌓은 꼴처럼 줄 수를 정말 모르는 섹션의 요소를 지워야 하면 덱을 쓰지 않고 rc=1",
          "끝나면 파트별 요소 수를 'PID x: a → b (삭제/신규)' 와 합계로 찍고, 출력 덱을 다시 읽어 기대 수와 맞는지 스스로 확인한다 — 이번 op 가 건드리지 않은 파트와 합계까지 본다. 어긋나면 파일을 쓰지 않고 rc=1 이다(무증상 결함을 잡는 마지막 관문)",
          "*INCLUDE 가 있는 덱은 세트의 소비자를 다 볼 수 없어 세트를 펴지 않고 보고만 한다",
          "못 옮긴 자리가 하나라도 남으면 rc=1 이고 덱은 쓴다. 전체 목록은 덱 머리(*KEYWORD 바로 뒤)의 '$ KOOREMAPPER-PIDREF' 블록에 moved/left/manual/unknown/maybe 등급과 입력 덱 기준 줄 번호로 들어간다. maybe(화이트리스트 밖)는 rc 에 넣지 않는다",
          "pid_refs: strict(기본) | warn — warn 은 같은 보고를 하고 rc=0 으로 끝낸다(기존 파이프라인의 탈출구). 그 밖의 값은 rc=1 + invalid pid_refs. assemble 은 operations[] 항목 안에, 단독 restack 은 YAML 에 그대로 적는다",
          "  PID · EID · 노드 칸을 &변수 · <식> 으로 적었으면 *PARAMETER 값으로 풀어 본다 — 비운 파트면 manual 로 말한다(고쳐 쓰지 않는다 · 2026-12-28 — 전엔 말없이 rc 0)",
          "--strict-no-write(또는 YAML strict_no_write: true · 2026-12-03) — strict 에서 못 옮긴 자리가 남으면 덱 · dynain · IGA 를 하나도 쓰지 않고 rc 1 · 덱 머리에 실리던 $ KOOREMAPPER-PIDREF 목록을 콘솔로 낸다(마지막 줄 [ERROR]). 없으면 오늘과 같다(덱을 쓰고 rc 1) · warn 은 그대로",
          "strict 가 기본인 이유 — pyKooCAE 체인과 플랫폼 워커는 종료 코드로만 성공을 판정한다. rc=0 이면 콘솔 경고가 자동화에 안 보인 채 그대로 솔버까지 간다",
          "★새 층 경계면 · 셸 층 절점은 기둥 두 끝(아랫면 · 윗면 절점)을 부모로 K23 규칙(2026-12-19 · 사용자 결정 A2) — 두 끝이 모두 든 목록 세트에",
          "  넣고 IV 는 기둥 위 선형 보간 · SPC 는 함께 막은 자유도. 같은 자리 옮기기(지운 중간면 절점 → 같은 자리 새 절점)는 그대로. 전엔 새 층 절점이",
          "  세트 · 초기 속도에 없었다(rc 0)",
          "옵션이 붙은 카드(*PART_CONTACT …)의 파트도 HGID · TMID 를 물려주고, 그 강체와 한 *PART_INERTIA 아래 쌓인 둘째 파트도 rc 1 이다(2026-12-26 — 전엔 값을 잃었고 강체를 나눴다 · rc 0)",
          "  *PART 의 번호 · SECID · MID · HGID 를 &변수 로 적었거나 강체 재질이 인클루드에(그 번호를 &변수 로) 있어도 같다(2026-12-28 — 전엔 강체를 나누고 새 층이 ELFORM 1 · HGID 없이 태어났다 · rc 0)",
          "element_size · layers[].num_elements 의 음수는 쓰지 않는다 — 안 적은 것으로 보고 [WARN] 한 줄(2026-12-26 — 전엔 말없이 버렸다 · 산출은 그대로)"])
op("update", "메시 편집", "dynain·k 파일의 *NODE 좌표로 모델 절점 좌표 덮어쓰기", "좌표갱신 dynain node",
   "KooRemapper update <config.yaml>",
   files=boxed({"sq.yaml": """parts:
  - pid: 1
    eps_x: -0.01
    eps_y: -0.01
    eps_z: 0.0
material:
  E: 210000.0
  nu: 0.3
""", "update.yaml": """model: box.k
output: box_updated.k
dynain: box_sq.k
"""}),
   cmds=[BOX_CMD, "KooRemapper squeeze box.k sq.yaml box_sq", "KooRemapper update update.yaml"],
   outputs=["box_updated.k"],
   notes=["★요소가 돌면 *ELEMENT_SOLID_ORTHO 의 A · D 도 같이 돌린다(2026-12-26 — squeeze · bend 와 같다 · 전엔 좌표만 옮겨 재질 축이 틀어졌다 · rc 0)",
          "output 이 model · 그 인클루드 · dynain · 설정과 같은 파일이면 쓰기 전에 rc 1 — 예전엔 output 이 모델의 인클루드면 rc 0 으로",
          "  그 인클루드가 주 덱으로 바뀌어 자기 자신을 끌어오고 *NODE 가 사라졌다(2026-11-07). 고친 덱은 다른 이름으로 받는다",
          "★인클루드 절점(2026-12-19 · B3 · 검토 결정 Q1 · Q4) — 주 덱만 고쳐 쓴다. 옮길 절점이 인클루드에만 있으면 rc 1 「update: 옮길 절점 N 개가",
          "  인클루드 「f」 안에 정의돼 있다 …」, 어디에서도 못 찾으면(못 찾은 · *INCLUDE_TRANSFORM · 폭이 다른 인클루드) rc 1 「update: 대상 요소가 정의되지",
          "  않은 절점 N 개를 가리킨다(…) — <까닭> — 옮길 자리를 짐작하지 않는다」, 주 덱과 인클루드에 겹치면 rc 1 「… 둘 다 정의돼 있다(겹친 M 개)」 ·",
          "  출력 없음(전엔 원점으로 읽거나 건너뛰어 rc 0 무변경 · 찢긴 파트) · flatten_includes: true 로 펼치면 지나간다"])
op("iga", "메시 편집", "솔리드 파트를 NURBS trivariate IGA 패치로 감싸 IGA 해석용으로 변환", "nurbs isogeometric",
   "KooRemapper iga <config.yaml>",
   files=boxed({"iga.yaml": """base_model: box.k
output: box_iga
operations:
  - type: iga
    targets:
      - target_pid: 1
        element_size: 4.0
"""}),
   cmds=[BOX_CMD, "KooRemapper iga iga.yaml"], outputs=["box_iga.k"],
   notes=["★격자 후보(2026-12-28) — scan_element_size: [1.0, 1.5] · scan_offset: [0.95, 1.1] 를 항목 바로 아래에 적으면 짝마다 덱 <output>_cNN.k 와",
          "  표 <output>_candidates.csv 를 낸다. LS-DYNA 로 짧게(endtime=3e-6) 돌려 살아나는 짝을 고른다. 이때 <output>.k 에는 IGA 파트가 없다",
          "★감싸기 전에 부피와 형상을 말한다(2026-12-28) — 떨어진 덩어리 · 변이나 절점으로만 매달린 조각 · 면이 둘이 아닌 변은 [WARN]",
          "★재질을 못 찾으면 rc 1 · 출력 없음(2026-12-28 — 전엔 물성이 0 인 *MAT_ELASTIC 과 rc 0). iga 뒤의 op 이 그 파트를 옮겨도 rc 1 — iga 를 맨 뒤에 적는다",
          "pr · ps · pt 는 정제한 뒤의 차수(2 가 가장 낮다)다. 상자는 늘 1 차다(2026-12-28 — 전엔 pr 2 이상이면 LS-DYNA 가 시작하지 못하는 꼴이었다)",
          "IGA 재질은 원 파트 MID 의 구조 재질을 새 MID 로 베낀다(2026-11-08) — 같은 번호 TMID 의 열 재질 · *MAT_ADD_* 는 고르지 않고 _TITLE",
          "  재질도 찾으며(주 덱에 없으면 인클루드) MID 칸만 칸 폭 그대로 바꾼다. 예전엔 첫 칸이 그 MID 인 첫 *MAT 블록을 베꼈다",
          "★대상 파트 요소의 절점을 덱과 인클루드 어디에서도 못 찾으면 rc 1 · 출력 없음 — 절점 번호와 못 읽은 인클루드 이름을 적는다(2026-12-23 — 전엔",
          "  그 절점을 건너뛰어 상자가 1.8e+308 · 매개변수가 -nan 인 덱을 rc 0 으로 냈다). 따라간 인클루드에 있는 절점은 읽는다",
          "target_name 은 옵션이 붙은 카드(*PART_CONTACT · _INERTIA …)의 제목도 보고, 주 덱에 없으면 인클루드의 파트를 본다(2026-12-26 — 전엔 맨 *PART 만 보아 이름이면 rc 1 · \"*\" 는 말없이 뺐다)",
          "  \"*\" 로 적은 설정은 감싸는 파트가 늘 수 있다(빼려면 exclude_name). 층마다 재질을 적는 파트(*PART_COMPOSITE)는 감쌀 수 없다(제목이면 [WARN] · 번호면 rc 1)"])

# ── 표면·재메시 ──
op("extract-surface", "표면·재메시", "솔리드 파트의 윗면/아랫면/전체 표면을 셸로 추출", "표면추출 surface shell 면",
   "KooRemapper extract-surface <solid.k> <output_shell.k> [--pid N] [--face top|bottom|all] [--output-pid N] [--thickness T]",
   files={"box.yaml": BOX},
   cmds=[BOX_CMD, "KooRemapper extract-surface box.k box_top.k --face top --output-pid 10 --thickness 0.5"],
   outputs=["box_top.k"],
   notes=["★top · bottom 은 바깥 법선이 +z · -z 에서 45° 안인 면이다(2026-12-26). 이어진 가파른 비탈은 넣고 옆면은 뺀다 · 고른 수를 말한다. 45° 넘게 기운",
          "  파트는 옆면을 가르지 못해 그쪽을 보는 면을 모두 넣고 [WARN](모서리를 둥글린 판은 전과 같은 면을 두고 [WARN] — 2026-12-28 전엔 말이 없는 쪽이 있었다). 전엔 0.001° 만 기울어도 옆면이 들었다(8 장이 12 ~ 13 장 · rc 0).",
          "  벌어진(구배) 옆벽은 위 모서리를 둥글리거나 모따기했어도 옆면이다 · 80° 로 휜 판의 비탈은 윗면이다. 가리지 못하면",
          "  그쪽 면에 두고 [WARN]. 휜 판의 끝 벽은 45° 넘게 기울어도 옆면이다(z 축에서 15° 안이면 그쪽 면에 두고 그 수를 말한다)",
          "  둥글림 반지름의 반보다 낮은 옆벽은 그쪽 면에 두고 [WARN](수직에서 7° 안 · 2026-12-28 — 전엔 말이 없었다)",
          "  기울인 판 · 기둥(45° 안)은 제 축을 세워 놓고 가른다(2026-12-28 — 전엔 위아래를 둥글린 기둥을 기울이면 옆벽이 섞였다 · rc 0)",
          "  옆벽이 12 ~ 22° 벌어진 몸은 넓은 쪽 모서리가 각졌을 때만 세운다. 꺾은 판 · 턱이나 주머니가 있는 몸 · 세워 놓은 답에 옆벽이 남는 몸은 z 축으로 가른다",
          "  좁은 평판의 끝을 60 ~ 88° 로 꺾어도 다리는 윗면이다(2026-12-28 — 전엔 말없이 빠졌다 · rc 0). 끝을 직각에서 15° 넘게 비스듬히 자른 다리는 빠질 수 있다",
          "  판에 달린 발의 바깥 벽은 옆면이다(2026-12-28 — 전엔 안쪽 벽이 18° 넘게 벌어진 사면체 발에서 말없이 윗면에 들었다 · rc 0)",
          "  assemble · mid_surface · replace 의 simple_bent 도 같다. 솔리드가 없는 대상(셸뿐)의 top · bottom 은 rc 1(전엔 반올림 오차로 몇 장을 골랐다 · rc 0) — all 은 그대로",
          "코너 차례를 모르는 2차 솔리드(ELFORM 25 ~ 28 · 15 · 21 · 40 절점과 20 절점 사면체)는 rc 1(2026-12-26 — 전엔 20 장인 겉면을 72 장으로 냈다 · rc 0).",
          "  boundary · load · rbe · contact(세그먼트) · offset 도 같다. 다른 파트만 뽑으려면 --pid",
          "★솔리드에 붙은 셸(코팅 · 보강판)은 그 솔리드의 자유면을 가리지 않는다(2026-12-26) — --pid 를 빼도 솔리드끼리 맞닿은 면만 뺀다. 전엔 그 자리의 면을 잃어",
          "  --face top 이 rc 1 이거나 all 이 그 자리가 빈 셸을 냈다(rc 0)",
          "--output-pid 는 솔리드 덱(인클루드까지)이 아직 쓰지 않는 파트 번호여야 한다 — 있는 번호면 아무 파일도 쓰지 않고 rc 1(기본값 1 도",
          "  덱에 PID 1 이 있으면 거절된다 · 옵션이 붙은 카드와 층 파트의 번호도 센다 — 2026-12-26). 새 번호에 *PART 와 *SECTION_SHELL(ELFORM 2 · SHRF 1.0 · NIP 2 · 새 SECID = 덱의 최대 SECID + 1)을",
          "  쓰고, *PART 의 MID 는 셸을 뽑은 솔리드 파트의 MID 다(*PART 가 없는 메시면 0 · 경고) — 그 파트들의 MID 가 서로 다르면 rc 1(--pid",
          "  로 한 파트만). 예전엔 *PART 의",
          "  SECID 칸에 PID 를, MID 칸에 1 을 박았다(2026-11-22 사용자 결정)",
          "--thickness T 는 그 섹션의 T1~T4 — 새 번호면 필수다(없거나 0 이하 · 수가 아니면 rc 1)",
          "assemble 의 `type: extract_surface` 도 같다 — `output_pid`(빼면 최대값 위 새 번호) · `thickness`(필수). 이미 있는 번호면 rc 1",
          "  (예전엔 그 파트에 셸을 rc 0 으로 넣었고, 새 번호면 *PART 없이 셸만 썼다)",
          "산출 덱은 솔리드 덱의 칸 폭(맨 · I10=Y · LONG=Y)을 머리에 밝히고 그 폭으로 쓴다(2026-11-22)",
          "★겉면 열쇠(2026-12-19 · 사용자 결정 「계속 모두 고친다」) — 맞닿은 두 사면체(· 사면체와 쐐기)의 같은 삼각 면을 한 면으로 본다(설명서 §46.7). "
          "  전엔 그 안쪽 면을 겉면으로 두 번 세어 셸이 안쪽 면에도 나왔다(rc 0 · 사면체 메시일수록 크다 — tetramesh.k 겉면 15122 에 안쪽 면 23889)"])
op("tetremesh", "표면·재메시", "TET4 파트의 불량 요소 패치를 국소 재메시 (localimprove | tetgen)", "사면체 품질 tet remesh",
   "KooRemapper tetremesh <config.yaml>",
   files={"tet.yaml": """model: demo_flat_tet.k
output: demo_flat_tet_fixed.k
backend: localimprove
target_pids: [1]
quality:
  min_jacobian: 0.2
  max_aspect_ratio: 8.0
"""},
   cmds=["KooRemapper generate --dim-i 20 --dim-j 5 arc demo", "KooRemapper tetremesh tet.yaml"],
   outputs=["demo_flat_tet_fixed.k"],
   notes=["덱에 없는 파트 번호가 하나라도 있으면 rc 1 「PID N not found in model」 · 출력 없음(2026-12-22 — 전엔 목록에 섞인 없는 번호를 말없이 건너뛰었다)",
          "산출은 메시(*NODE · 요소)만이다 — *PART · *SECTION · *MAT 같은 메시 밖 카드는 원본 덱에서 옮겨 붙인다",
          "셸 · 두께 셸은 리더가 읽은 블록(*ELEMENT_SHELL 과 _THICKNESS · _BETA · _MCID · _OFFSET · _DOF · *ELEMENT_TSHELL)을 읽은 덱에서",
          "  줄째 옮긴다 — 두께 카드 · 8절점 셸의 N5-N8 이 그대로다(2026-11-21 전엔 4절점 · 두께 카드 없이 rc 0 으로 썼다).",
          "  ★옵션 변형(*ELEMENT_SOLID_ORTHO · _DOF · _H20 · *ELEMENT_TSHELL_BETA · COMPOSITE)은 2026-12-04(D17)부터 리더가 읽어 그 키워드 ·",
          "  덧카드째 싣는다 — 리메시가 그런 사면체를 새 사면체로 바꾸게 되면 패치의 부모가 모두 같은 키워드 · 덧카드일 때 새 사면체가",
          "  그대로 물려받고(2026-12-04 — 그 전엔 늘 rc 1), 섞였으면(맨 요소와 변형 · 다른 덧카드) rc 1(산출 없음 · 「섞여」). 아직 안 읽는",
          "  격자 변형(모르는 옵션 · 쌓은 COMPOSITE)은 싣지 않고 [WARN] 으로 블록 수 · 데이터 줄 수를 찍는다. 그 밖의 안 읽는 것(빔 · 질량 …)은",
          "  경고 없이 없다(원래부터)",
          "스칼라 절점(*NODE_SCALAR · _VALUE)은 읽은 덱에서 줄째 옮긴다(2026-12-03 — 그 전엔 산출에서 말없이 빠졌다)",
          "번호나 자리를 &변수 · <식> 으로 적은 절점 · 요소는 *PARAMETER 의 값으로 읽고 적는다. 값을 정할 수 없으면 rc 1(2026-12-28 — 전엔 그 절점 · 요소를 잃었다 · rc 0)",
          "산출 첫 줄이 읽은 덱의 칸 폭을 선언한다(*KEYWORD · I10=Y · LONG=Y) — 예전엔 I10=Y 덱도 8칸으로 썼다. 번호가 그 칸에",
          "  안 들어가면 쓰지 않고 rc 1",
          "새로 내는 절점 · 요소 번호가 정수 상한 2147483647 을 넘게 되면 쓰지 않고 rc 1 — 덱의 번호를 낮춘 뒤 다시 돌린다",
          "  (2026-11-21 전엔 번호가 넘쳐 음수 번호가 rc 0 으로 나갔다)",
          "안 바뀐 사면체는 번호 그대로(2026-12-05) — 산출 사면체가 원래 요소와 절점 넷 · 방향 · 부피 부호가 같으면 그 요소를 지우지 않는다(번호 ·",
          "  절점 차례 · 파트 · 변형 표지 그대로). Elements removed · added 는 정말 바뀐 것만 세고 「Elements unchanged」 가 남긴 수를 센다. 예전엔",
          "  아무것도 안 바꾼 패치도 모두 새 번호로 끼워 그 번호를 가리키는 세트 · 이력 카드가 어긋났다",
          "지운 사면체를 가리키는 카드(*SET_SOLID · *DATABASE_HISTORY_SOLID · *INITIAL_STRESS_SOLID …)는 [WARN] 으로 블록마다 「<키워드>(줄 L) N 곳 ·",
          "  요소 …」 를 말하고 산출은 쓴다(rc 0 · 2026-12-05 · 사용자 결정 H3 — 산출은 메시만이라 원본 카드를 옮겨 붙이면 어긋난다). 칸 뜻을 단정하지",
          "  못한 솔리드 블록은 수만 · 셸 카드의 같은 번호는 다른 요소 · 요소 죽임 *DEFINE_ELEMENT_DEATH_SOLID(맨 · _TITLE 의 칸 1)도",
          "  센다(2026-12-11 · 사용자 결정 K5 — _SET 은 세트 번호)",
          "쓰기 전 관문(2026-12-05) — ① 사면체 부호 부피 합이 입력과 같다(상대 1e-7 × 입력 Σ|V|) ② 셋 넘게 쓰인 면 0 ③ 패치마다 끼운 뒤 겉면이",
          "  패치 겉면 그대로 — 어긋나면 rc 1 「쓰기 전 관문 — 리메시 산출이 입력과 어긋나 쓰지 않는다(backend …): …」(산출 없음), 통과하면",
          "  「쓰기 전 관문 통과 — …」 한 줄. 입력부터 한 면을 셋 이상이 쓰는 덱도 rc 1. report_only 는 재지 않는다 · iterate 는 고른 판을 잰다",
          "localimprove(2026-12-04 · δ7b) — 매끄럽게 하기 · 뒤집기(2-3 · 3-2) · 나눔(allow_subdivide — 패치 안쪽 모서리를 가운데에서)을",
          "  그 연산이 건드리는 사면체의 최소 척도 야코비안이 오를 때만 받는다. 새 사면체는 덱의 방향을 이어받고 모두 양의 부피여야 한다(부호 부피 ·",
          "  패치 겉면 그대로 · 겹침 없음). 나눔은 둘레에 뒤집힌 것이 없으면 목표(quality.min_jacobian) 밑 수도 늘지 않을 때만. 방향이 어긋난",
          "  (절점 차례가 뒤집힌) 사면체 · 패치 밖 요소가 쓰는 모서리는 건드리지 않는다. 예전엔 겹치는 뒤집기 · 중심점 나눔(자식의 척도 야코비안이",
          "  부모의 1/4)으로 흔든 1296 사면체 상자가 32597 · 부피 216 → 275 · 셋 넘게 쓰인 면 3033 · 최소 J ≈0 으로 rc 0 이었다",
          "패치는 서로 요소를 나눠 갖지 않는다 — 뒤 패치는 앞 패치가 가진 요소로 넓히지 않는다(2026-12-04 · B18). 예전엔 두 패치가",
          "  같은 요소를 갖고 둘 다 그 자리를 다시 채워 부피가 늘고 한 면을 셋 넘는 사면체가 나눠 썼다(rc 0 · 두 백엔드 · 두 고리)",
          "ring_mode: node 패치는 경계가 닫힌 다양체가 되게 고친다 — 모서리 · 꼭짓점에서 꼬집힌 자리를 같은 파트의 아직 안 쓴 TET4 로",
          "  채우고, 채울 것이 없으면 그 자리의 씨앗 아닌 사면체를 덜어낸다. 「non-manifold patch boundaries (node ring): repaired N,",
          "  left M」 줄이 센다(못 고친 M 개는 그대로 돌리고 tetgen 이 실패하면 fallback 이 받는다)",
          "backend: tetgen — 배포 리눅스 바이너리(호환 빌드)에 TetGen 1.6.0(AGPL v3)이 든다(2026-12-04). 넣지 않은 빌드는 경고 한 줄",
          "  「이 빌드에는 TetGen 이 없다 — localimprove 로 돈다」 뒤 localimprove 로 돈다(산출은 backend: localimprove 와 같다 · 2026-12-04 —",
          "  예전엔 패치마다 「TetGenRemesher not built」 로 실패하고 rc 0 · 산출은 입력 그대로였다)",
          "  TetGen 이 패치 경계의 자기 교차(엉킨 덱 · 이웃 칸이 같은 사각 면을 다른 대각선으로 나눈 틈 난 덱 — 2026-12-04 전 generate 의",
          "  flat_tet 덱이 그랬다)로 실패하면 그 패치만 실패로 적고 계속한다 — 예전엔 그 실패 길이 힙을 망가뜨려 SIGABRT · SIGSEGV 로 죽고",
          "  작업 폴더에 tetgen-tmpfile_skipped.node · .face 를 남겼다. TetGen 이 안 쓴 입력 점도 번호를 지킨다(예전엔 버리며 번호를",
          "  다시 매겨 남의 좌표를 절점에 쓰고 새 사면체를 엉뚱한 절점에 이었다 — 뒤집힌 사면체 · rc 0)",
          "  tetgen 은 patch.surface_move_tolerance 를 쓰지 않는다 — 경계 절점은 늘 그 자리다(-Y · 0 과 0.1 의 산출이 같다, 2026-12-04 잼).",
          "  localimprove 의 patch.surface_move_tolerance — 굽은 겉면에서 겉면 절점의 접평면 이동이 부피를 바꾼 패치는 겉면 절점을 묶고 한 번",
          "  다시 돌린다(2026-12-05 · 「Patches re-run pinned: N」 — 그 전엔 부피가 달라진 채 나갔다). 그 옵션은 평평한 겉면에서만 듣는다",
          "  tetgen.min_dihedral_deg 를 TetGen 에 넘긴다(-q<quality_ratio>/<min_dihedral_deg> · 0 = 제한 없음 · 2026-12-04 — 예전엔 읽기만 하고",
          "  넘기지 않아 TetGen 기본 3.5° 로 돌았다)",
          "  TetGen 산출은 패치 쪽만 끼운다(2026-12-05) — TetGen 은 패치 겉면이 두른 곳을 모두 채워 패치가 감싼 다른 파트 · 엉킨 틈까지",
          "  채웠다(가운데가 다른 파트인 Kuhn 6³ — 사면체 1296 → 1339 · 부피 216 → 224 · 셋 넘게 쓰인 면 84 · rc 0). 이제 겉면의 원래 감김으로",
          "  패치 쪽 영역만 남긴다(「dropped N tets across the patch boundary」)",
          "끼우기 전에 패치마다 잰다(두 백엔드 · fallback 도 · 2026-12-05) — ① 부호 부피 합 ② 셋 넘게 쓰인 면 0 ③ 패치 겉면 그대로 ④ 새 안쪽",
          "  면이 패치 밖 솔리드의 면과 같지 않다. 어긋나면 그 패치는 끼우지 않고 실패한 패치로 센다(「the result does not fill the patch as it",
          "  was (signed volume … -> …, …)」 · fallback 이 있으면 그쪽이 받는다). TetGen 이 원리로 못 채우는 패치(뒤집힌 사면체뿐 — 「nothing",
          "  lies on the patch side」 · 겉면이 안팎을 못 가름 · 엉킨 덱에서 밖의 면과 같은 새 면)도 같은 길이다(사용자 결정 H1 (가))",
          "  TetGen 이 죽는 패치도 그 패치만의 실패다(2026-12-05) — 리눅스 · 유닉스 빌드는 TetGen 을 패치마다 자식 프로세스에서 돌린다. 예전엔",
          "  스스로 엇갈린 공 메시 덱에서 SIGSEGV 로 실행째 죽었다(rc 139 · 산출 없음). 이제 「crashed in its own process (signal 11 …)」 로",
          "  세고 이어 간다(fallback 이 받는다 · 코어 덤프 없음 · 패치마다 약 0.6 ms 더 든다 · 윈도 빌드는 격리 없음)",
          "★빈 칸(2026-12-19 · 검토 결정 Q6) — target_pids · element_ids 의 빈 칸([2, , 3])은 rc 1 「<키> 를 수로 읽지 못했다」 · 끝 쉼표는",
          "  칸이 아니다(전엔 빈 칸을 건너뛰었다)",
          "★인클루드 절점(2026-12-19 · C2 · 12-20 결정) — 펼치지 않은 덱의 요소가 인클루드 절점을 가리키면 rc 1 「tetremesh: 절점 N 개가 인클루드",
          "  「f」 안에 정의돼 있다 … 그 절점을 싣지 못한다 · 이 op 의 flatten_includes: true 로 펼치거나 strip 의 flatten_includes: true 로 펼친 한",
          "  파일을 주십시오」(shellmap 과 같은 틀) · 겹친 번호도 rc 1(전엔 산출에 그 절점이 없는 덱을 rc 0)",
          "★새 형상 경고(2026-12-19 · 사용자 결정 A4) — 산출은 메시만이다. backend: tetgen 이 새 절점을 지었고 대상 파트의 절점이 원본 덱의 목록",
          "  세트 · IV · SPC 줄에 있으면 [WARN] 「tetremesh tetgen: 새 형상의 새 절점 N 개는 …」(N 은 나눔 절점을 뺀 수)",
          "★나눔 절점과 원본 카드(2026-12-19 · 사용자 결정 A3-2) — localimprove 의 나눔 절점(긴 안쪽 모서리의 가운데)은 K23 부모 절점 규칙(모서리 두 끝)으로",
          "  셈만 해, 원본 카드를 옮겨 붙일 때 더할 것을 [WARN] 목록으로 말한다 — 「tetremesh localimprove: 나눔 절점 N 개는 산출이 메시만이라 원본 덱의 세트 ·",
          "  절점 줄에 넣지 않았다 — 원본 카드를 옮겨 붙일 때 부모 절점 규칙(모서리 두 끝)으로 더할 것(사용자 결정 A3-2)」 + 「  · 목록 절점 세트 SID S — 새 절점 K 개」",
          "  · 「  · *INITIAL_VELOCITY_NODE — 줄 A 개(두 끝 값의 가운데)」 · 「  · *BOUNDARY_SPC_NODE — 줄 B 개(두 끝이 함께 막은 자유도)」 · 하중 세트 경고.",
          "  산출은 그대로 메시만. 전엔 나눔 절점에 말이 없었다(rc 0)",
          "구역(selection · quality · iterate · patch · improve · tetgen)은 흐름 꼴(quality: {min_jacobian: 0.3})로 적어도 줄 꼴과 같다(2026-12-26 — 전엔 말없이 버렸다 · rc 0)"])
op("meshfix", "표면·재메시", "TET4 파트를 Gmsh 로 전체 재메시 (gmsh 실행 파일 필요)", "gmsh 재메시",
   "KooRemapper meshfix <config.yaml>",
   files={"meshfix.yaml": """model: demo_flat_tet.k
output: remeshed.k
pid: 1
lc_target: 5.0
adaptive: true
warn_min_jac: 0.15
"""},
   cmds=["KooRemapper generate --dim-i 20 --dim-j 5 arc demo", "KooRemapper meshfix meshfix.yaml"],
   outputs=["remeshed.k"],
   notes=["gmsh 탐색: KOOREMAPPER_GMSH 환경변수 → 실행 파일 옆 gmsh/·gmsh-<ver>/[bin/] → PATH → /opt/gmsh-*/bin/gmsh (SIF 는 그대로 동작)",
          "번호나 자리를 &변수 · <식> 으로 적은 절점 · 요소는 *PARAMETER 의 값으로 읽고 적는다. 값을 정할 수 없으면 rc 1(2026-12-28 — 전엔 옛 사면체가 남거나 자리를 0 으로 읽었다 · rc 0). "
          "지우는 절점 · 요소를 그렇게 가리키는 카드도 수로 적은 것과 같게 옮기거나 거절한다",
          "★지울 절점을 세트·SPC·이력 등이 가리키면 **같은 자리(snap_tolerance)의 새 절점으로 바꿔 쓴다**(재결속) —",
          "  못 풀면(내부 절점 · 인클루드 안 · 자유형식 줄) 덱을 쓰지 않고 rc 1 · 그 줄을 짚는다(`info --strict` 와 같은 칸 표 —",
          "  2026-12-21 부터 온도 · 열 하중 · 이력 _ID · _LOCAL · 선형 구속 · 점용접 · 보간 구속의 절점 줄까지)",
          "`preview: true` — gmsh 없이 그 카드를 미리 짚는다(표면 = gmsh 에 달림 · 내부 = 멈춘다). 덱을 쓰지 않는다",
          "  표면 절점이면 `boundary_nodes: fixed` 가 짝을 찾은 원래 번호를 지킨다",
          "gmsh(또는 그 산출 읽기)가 실패하면 살펴보라고 <줄기>__mf.stl/.geo/.msh/.log(있는 것만 · 보이는 이름 — 플랫폼이 올린다)를 남기고",
          "  See log · 남긴 .geo 의 Merge · Save 도 그 이름이다(쓰는 동안의 임시 이름은 <줄기>.kr_tmp_mf.* — 끝나면 지운다)",
          "output · 임시 파일(<줄기>.kr_tmp_mf.stl/.geo/.msh/.log) · 남길 이름(<줄기>__mf.*)이 model · 그 인클루드 · 설정과 같은 파일이면",
          "  gmsh 를 돌리기 전에 rc 1 —",
          "  예전엔 output == model 이면 쓰기 뒤 재검사가 실패할 때 산출을 지우며 모델을 지웠다(2026-11-07)",
          "  polish: true 면 polish 임시 파일(<줄기>.kr_tmp_pol<회차>_<덩어리>.stl/.geo/.msh/.log) 꼴의 입력이 산출 폴더에 있어도 rc 1",
          "gmsh 상한 — gmsh_timeout_s(기본 900 초) · gmsh_log_max_mb(기본 64 MB · gmsh 의 stdout+stderr)를 부를 때마다(polish 덩어리마다도)",
          "  잰다. 넘으면 gmsh 프로세스 그룹을 SIGKILL 로 죽이고 rc 1 — 어느 상한인지 말하고 덱 · 반쯤 쓴 .msh 를 남기지 않는다(잘린 로그는",
          "  <줄기>__mf.log · 화면에는 로그 끝 100 줄 · 16 KiB). 0 보다 큰 수(소수 가능) · 최상위나 gmsh: 절 안 · Windows 판은 상한 없음",
          "  (2026-12-03 — 전엔 상한이 없어 퇴화한 면에서 gmsh 가 7 분 · 로그 2.7 GB 를 썼다)",
          "★gmsh 가 신호로 죽었거나 128 이상으로 끝났으면 .msh 를 믿지 않고 rc 1 · 읽는 .msh 는 $EndNodes · $EndElements 와 머리 개수만큼",
          "  줄이 있어야 한다(2026-12-04 — 전엔 쓰다 죽은 .msh 로 사면체가 빠진 덱을 rc 0). meshfix 가 죽으면 지킴이 자식이 gmsh 그룹째",
          "  (래퍼가 띄운 gmsh 까지) 죽인다 · 부모가 SIGCHLD 를 무시해도 gmsh 동안은 기본 처분(전엔 gmsh_timeout_s 까지 기다렸다)",
          "★그 파트의 옵션 변형 요소(*ELEMENT_SOLID_ORTHO … — D17)는 부모가 모두 같은 변형(키워드 · 덧카드)일 때만 다시 짠 사면체가 물려받는다",
          "  (2026-12-04) — 섞였다 · 덧카드가 갈린다 · 2차 · 육면체 변환 옵션이면 rc 1. ORTHO 의 D = 0(BETA 각)도 물려준다(2026-12-05 — 그 전엔 rc 1)",
          "★지울 사면체를 가리키는 카드(*SET_SOLID · *DATABASE_HISTORY_SOLID · *INITIAL_STRESS_SOLID …)가 있으면 gmsh 전에 rc 1 · 출력 없음 · 블록마다",
          "  「<키워드>(줄 L) N 곳 · 요소 …」(2026-12-05 · 사용자 결정 K2 — 전엔 원문 그대로 실어 rc 0). 칸 뜻을 단정하지 못한 솔리드 블록도 거절 ·",
          "  셸 카드의 같은 번호는 다른 요소 · preview: true 도 같다 · 요소 죽임 *DEFINE_ELEMENT_DEATH_SOLID(맨 · _TITLE 의 칸 1)도 센다",
          "  (2026-12-11 · 사용자 결정 K5 — _SET 은 세트 번호)",
          "★새 형상 경고(2026-12-19 · 사용자 결정 A4) — 다시 짠 파트의 새 절점은 세트 · 절점 줄에 넣지 않고, 그 파트의 절점이 목록 세트 · IV ·",
          "  SPC 줄에 있었으면 [WARN] 「meshfix: 새 형상의 새 절점 N 개는 …」(N 은 재결속으로 옛 절점의 세트 · 줄을 받은 같은 자리 새 절점을 뺀 수)",
          "구역(gmsh · adaptive · boundary · quality)은 흐름 꼴(gmsh: {algorithm: frontal3d})로 적어도 줄 꼴과 같다. adaptive: {…} 는 켠 것이다",
          "  (2026-12-26 — 전엔 말없이 버렸고 adaptive: {…} 를 꺼짐으로 읽었다 · rc 0)"])
op("cnrb2solid", "표면·재메시", "CNRB(절점 강체) 볼트를 HEX8 솔리드 원통 + tied 접촉으로 변환", "볼트 bolt cnrb 원통",
   "KooRemapper cnrb2solid <config.yaml>",
   needs=["examples/cnrb2solid/bolt_simple.k"],
   files={"cnrb.yaml": """model: examples/cnrb2solid/bolt_simple.k
output: bolt_simple_solid.k
E: 200000.0
PR: 0.3
RHO: 7.85e-9
radius_scale: 0.999
num_circum_nodes: 8
inner_radius_ratio: 0.3
axis_direction: auto
z_tolerance: 0.1
r_tolerance: 0.5
"""},
   cmds=["KooRemapper cnrb2solid cnrb.yaml"], outputs=["bolt_simple_solid.k"],
   notes=["입력 모델에 원형으로 배치된 *CONSTRAINED_NODAL_RIGID_BODY 가 있어야 한다. 헤드는 head_offset_r·head_thickness·head_position",
          "axis_direction: auto(기본 — 구멍 절점의 PCA) | x | y | z. 모르는 낱말은 rc 1 · 출력 없음(2026-12-24 — 전엔 말없이 auto 로 돌았다)",
          "주 덱의 첫 *END 앞만 읽는다(CNRB · 절점 · 세트) — 그 뒤의(읽히지 않는) CNRB 는 바꾸지 않고 그 자리에 둔다",
          "키워드는 1열의 * 만(리더와 같다) — 들여 쓴 * 줄(제목 「  *Bolt」 등)은 데이터다(2026-11-22 — 전엔 그 제목에서 세트를",
          "  닫아 「NSID not found or empty」 로 CNRB 를 건너뛰고 rc 0)",
          "★주 덱에 없는 볼트 절점(2026-12-19 · 검토 결정 Q5 · Q4) — 대상 CNRB 의 절점 세트 · PNODE 가 주 덱에 없으면 rc 1 「[cnrb2solid]",
          "  CNRB PID p 의 절점 N 개가 주 덱에 없다 …」, 주 덱과 인클루드에 겹치면 rc 1 「cnrb2solid: 절점 N 이 … 둘 다 정의돼 있다」(assemble 도)",
          "  · 출력 없음(전엔 틀린 자리 볼트 · 0 개 변환 rc 0)",
          "★새 형상 경고(2026-12-19 · 사용자 결정 A4) — 볼트 원통의 절점은 세트 · 절점 줄에 넣지 않고, 구멍 절점이 그 CNRB 밖의 목록 세트 ·",
          "  IV · SPC 줄에 있었으면 [WARN] 「cnrb2solid: 새 형상의 새 절점 N 개는 …」(바꾼 CNRB 자신의 세트는 세지 않는다)",
          "★지우는 PNODE 를 `info --strict` 가 읽는 카드(세트 · 세그먼트 · SPC · 하중 · 초기 속도 · 이력 · 남는 CNRB 의 PNODE · 좌표계 · 온도 · 구속 …)가",
          "  가리키면 rc 1 「cnrb2solid: 지운 절점을 가리키는 카드 N줄이 남는다 …」 와 카드 · 줄 · 절점 목록 · 출력 없음(assemble 도 · 인클루드 안까지 ·",
          "  2026-12-21 · 12-22 · 사용자 결정 — 전엔 없는 절점을 가리킨 채 rc 0). 바꾼 CNRB 의 절점 세트가 PNODE 를 품어도 rc 1",
          "  이름이 갈린 변종(_ID …) · 조인트 · 보 · 이산 · 안전띠 · 셸 · 솔리드 요소가 물어도 rc 1. 절점 칸을 읽지 못한 줄(& 칸 · *AIRBAG_ …)은 [WARN]",
          "  세그먼트 하중 · 열 경계 · 리벳 · 일반 용접 · 센서 · CNRB 와 파트의 INERTIA NODEID … 도 제 절점 칸만 읽어 rc 1(2026-12-22 — 전엔 [WARN] 이거나 말이 없었다)",
          "★한 키워드 아래 CNRB 가 여럿이면 정의마다 읽어 다 바꾸고, target_pid 로 고른 것만 바꾸면 그 정의의 줄만 지운다(2026-12-22 고침 — 전엔 첫",
          "  정의만 바꾸고 나머지가 rc 0 으로 사라졌다). _OVERRIDE 블록에 정의가 둘 이상이면 rc 1 — 정의마다 키워드를 따로 둔다",
          "assemble 의 type: cnrb2solid 는 target_pid · target_pids 로 바꿀 CNRB 를 고른다(생략 · 0 · all = 모두 · 덱에 없는 PID 는 rc 1 · 출력 없음 ·",
          "  2026-12-22 고침 — 전엔 말없이 버리고 모든 CNRB 를 바꿨다). 단독 cnrb2solid 에는 이 키가 없다(모르는 키 경고 · 모든 CNRB)",
          "num_circum_nodes · head_offset_r 의 음수는 쓰지 않는다 — 안 적은 것으로 보고 [WARN] 한 줄(2026-12-26 — 전엔 말없이 버렸다 · 산출은 그대로)"])
op("merge", "표면·재메시", "적층 파트들을 하나의 균질화 재질 층으로 병합 (voigt/reuss/vrh)", "병합 균질화 homogenize",
   "KooRemapper merge <config.yaml> [--strict-no-write]",
   needs=["examples/merge/three_layer.k"],
   files={"merge.yaml": """model: examples/merge/three_layer.k
output: three_layer_merged.k
direction: z
method: vrh
merge:
  - pids: [1, 2, 3]
    name: "Homogenized_Stack"
"""},
   cmds=["KooRemapper merge merge.yaml"], outputs=["three_layer_merged.k"],
   notes=["덱에 없는 파트 번호가 하나라도 있으면 rc 1 「PID N not found in model」 · 출력 없음(2026-12-22 — 전엔 목록에 섞인 없는 번호를 말없이 건너뛰었다)",
          "입력은 direction 으로 쌓인 솔리드 · 두께 셸 층 파트들 (섞을 수 있는 재질은 아래)",
          "★쌓는 방향으로 마주 보는 두 면이 있는 요소(육면체 · 두께 셸 · 선 쐐기)만 합친다. 사면체 · 피라미드 · 누운 쐐기 · 셸이 목록에 들면 합치지",
          "  않고 rc 1 — 그 파트와 요소 번호를 적는다(2026-12-23 고침 — 전엔 뒤집힌 육면체를 rc 0 으로 냈고 단독 merge 는 두께 셸을 말없이 뺐다)",
          "  합치면 뒤집히는 기둥(심하게 접힌 기둥)도 rc 1. 요소가 없는 파트는 경고 한 줄 · 나머지는 합친다",
          "★한 PID 를 두 묶음에 적으면 rc 1 · 출력 없음(2026-12-23 — 전엔 두 묶음이 저마다 합쳐 같은 자리에 겹친 두 파트를 rc 0 으로 냈다)",
          "★merge 목록의 대시 하나가 묶음 하나다 — 키의 차례는 상관없고 대시만 있는 줄도 된다. pids 가 없는 묶음은 rc 1 · 몇째 묶음인지 적는다",
          "  (2026-12-23 — 전엔 `- pids:` 만 묶음을 열어, name 을 먼저 적은 묶음 둘이 하나로 합쳐졌고 pids 없는 묶음은 말없이 버렸다 · rc 0)",
          "★합칠 파트에 2차 솔리드(20 절점 … — *ELEMENT_SOLID_H20 이든 옵션 없는 옛 꼴이든 · assemble 의 앞 단계가 올린 것도)가 있으면 rc 1 — 먼저",
          "  elform 으로 1차로 내린다(2026-12-23 — 전엔 _H20 만 거절하고 옛 꼴은 중간절점을 버린 1차 하나로 합쳤다 · rc 0)",
          "★합치지 않는 파트가 20 절점 육면체(옵션 없는 *ELEMENT_SOLID 의 세 줄 카드 · ELFORM 23)여도 그 카드를 바르게 읽고 그대로 둔다(2026-12-23 —",
          "  전의 단독 merge 는 셋째 줄을 요소로 세어 「Elements」 수가 불었고, 그 줄의 첫 절점과 번호가 같은 진짜 요소를 놓쳐 덜 합친 덱을 rc 0 으로 냈다)",
          "★새 요소 · 파트 · 섹션 · 재질 번호는 덱의 모든 요소(셸 · 보 …) · *PART 없이 쓰인 PID · 모든 재질 · 인클루드까지 본 가장 큰 번호 다음이다",
          "  (2026-12-23 — 전의 단독 merge 는 솔리드와 주 덱의 카드만 보아 셸 · 보 · 인클루드의 번호를 다시 냈다 · rc 0)",
          "★재질은 요소의 부피로 섞는다(2026-12-23 — 전엔 요소 수로 섞어 두께가 다른 층을 똑같이 쳤다). 합친 부피가 원본의 몇 % 인지 적고,",
          "  2 % 넘게 다르면 [WARN] — 휜 기둥을 곧은 육면체로 펴면 부피와 질량이 그만큼 달라진다",
          "★강체 재질(*MAT_RIGID · _DISCRETE)의 파트를 섞으면 [WARN](2026-12-26) — 합친 파트는 탄성이라 강체가 사라진다. 산출은 예전 그대로",
          "번호나 MID 를 &변수 로 적은 *PART 는 합치지 않는다 — 그 칸을 말하고 rc 1(2026-12-28 — 전엔 까닭으로 flatten_includes 를 댔다)",
          "★변환 옵션(_H8TOH20 …) 파트끼리 합치면 새 섹션의 ELFORM 은 그 옵션이 요구하는 23 · 24 · 29 다(2026-12-26 — 전엔 1 · rc 0)",
          "★섞은 E 는 단위계와 상관없이 칸 안에 적는다(2026-12-23 — 전엔 소수 한 자리라 GPa 의 0.02 가 0.0, kg-m-s 의 2.1e11 은 열네 자로 옆 칸을 밀었다)",
          "합친 파트들은 요소 0 개인 빈 파트로 남고 새 PID 하나가 생긴다 (위 사례는 PID 1,2,3 → 4)",
          "그 죽은 PID·지워진 요소(EID)·지워진 노드(NODE)를 가리키던 자리를 훑어 옮긴다 — 세트·접촉은 물론, PID 칸이 하나뿐인 카드(*DAMPING_PART_MASS/_STIFFNESS, *DATABASE_HISTORY_PART, *PART_MOVE, *BOUNDARY_PRESCRIBED_MOTION_RIGID, *DEFORMABLE_TO_RIGID, *INITIAL_VELOCITY_GENERATION)도 새 PID 로 바꾼다. 첫 칸이 세트 번호인 꼴(STYP 1 · 3 · IFSET 1 · PSET · _AUTOMATIC)은 그대로 둔다(2026-12-28 — 전엔 같은 수면 새 PID 로 바꿨다 · rc 0). 새 PID 가 여럿인 restack 은 이 칸들을 manual 로 남긴다",
          "두 칸이 모두 이번 merge 로 사라지는 *CONSTRAINED_RIGID_BODIES 는 합치면 자기 자신을 가리키게 되므로 옮기지 않고 보고만 한다",
          "*ELEMENT_MASS(_PART 포함)는 merge 에서도 옮기지 않고 manual 로 남긴다 — 변형마다 PID 칸 자리가 달라(EID·노드 ID·MASS·PID / _PART 는 PID·MASS) 잘못 짚으면 노드 ID 를 덮어쓴다. 집중질량은 직접 배분해라",
          "  질량이 붙은 노드를 쓰던 요소가 모두 합쳐졌으면 노드와 질량은 남기고 「새 메시와 이어지지 않습니다」 로 말한다(rc 1, 2026-12-28)",
          "  파트 칸 · 노드 칸만 본다(2026-12-28 — 전엔 요소 번호 · 질량값 · 곡선 번호가 빈 파트와 같은 수여도 rc 1)",
          "합치며 지운 노드를 `info --strict` 가 읽는 카드(세트 · SPC · 하중 · 초기 속도 · 이력 · PNODE · 좌표계 · 온도 · 구속 …)가 가리키면 줄을 그대로 두고",
          "  manual(rc=1 · pid_refs: warn 이면 rc=0 · 2026-12-21 · 12-22 사용자 결정 — 전엔 하중 점 · 초기 속도 · 이력 …이 말없이 rc 0)",
          "  이름이 갈린 변종(_ID …) · 조인트 · 보 · 이산 · 안전띠 요소도 같다. 절점 칸을 읽지 못한 줄은 [WARN] 한 줄로 센다",
          "★지우는 절점은 합치며 지운 요소가 쓰던 것뿐이다 — 합치는 파트와 무관한 낱 절점(하중 점 · 센서 …)은 남는다(2026-12-22 고침 — 전의 단독",
          "  merge 는 요소가 쓰지 않는 절점을 모두 지웠다)",
          "못 옮긴 자리가 하나라도 남으면 rc=1 이고 덱은 쓴다. 전체 목록은 덱 머리(*KEYWORD 바로 뒤)의 '$ KOOREMAPPER-PIDREF' 블록에 moved/left/manual/unknown/maybe 등급과 입력 덱 기준 줄 번호로 들어간다. maybe(화이트리스트 밖)는 rc 에 넣지 않는다",
          "pid_refs: strict(기본) | warn — warn 은 같은 보고를 하고 rc=0 으로 끝낸다. 그 밖의 값은 rc=1 + invalid pid_refs. assemble 은 operations[] 항목 안에, 단독 merge 는 YAML 에 그대로 적는다",
          "  PID · EID · 노드 칸을 &변수 · <식> 으로 적었으면 *PARAMETER 값으로 풀어 본다 — 비운 파트면 manual 로 말한다(고쳐 쓰지 않는다 · 2026-12-28 — 전엔 말없이 rc 0)",
          "--strict-no-write(또는 YAML strict_no_write: true · 2026-12-03) — strict 에서 못 옮긴 자리가 남으면 덱 · dynain · IGA 를 하나도 쓰지 않고 rc 1 · 덱 머리에 실리던 $ KOOREMAPPER-PIDREF 목록을 콘솔로 낸다(마지막 줄 [ERROR]). 없으면 오늘과 같다(덱을 쓰고 rc 1) · warn 은 그대로",
          "위 사례의 three_layer.k 는 *MAT_ADD_THERMAL_EXPANSION 2 건이 죽은 PID 를 가리켜 '옮김'(섞고 지움) 으로 보고된다 — 못 옮긴 자리가 없어 rc=0 이다",
          "★섞을 수 있는 재질(단독 · assemble 이 같다 · 2026-12-23) — 첫 카드에 밀도 · E · 푸아송비가 있는 등방 재질(ELASTIC · 003 · 024 · RIGID …)과",
          "  GENERAL_VISCOELASTIC(076 — BETAI 가 0 인 GI 의 합) · VISCOELASTIC(006 — GI)는 다 풀린 뒤의 값으로. 그 밖(발포 · 허니컴 · 고무 …) ·",
          "  E 가 0 이하 · 푸아송비가 -1 ~ 0.5 밖 · 수가 아닌 칸이면 합치지 않고 rc 1 과 까닭(전의 assemble 은 모르는 재질의 넷째 칸을 무조건 푸아송비로",
          "  읽어 *MAT_LOW_DENSITY_FOAM 의 곡선 번호가 푸아송비가 됐다 · rc 0). 열 재질(*MAT_THERMAL_* · *MAT_T01~T18)은 읽지 않는다",
          "★열팽창(*MAT_ADD_THERMAL_EXPANSION) — 파트마다의 계수를 부피 몫으로 섞어(α = Σ Vi·αi / Σ Vi · 카드가 없는 파트는 0) 합친 파트의 카드 한 장에",
          "  PID · LCID 0 · MULT = α 로 쓰고 합친 파트들의 카드는 지운다(2026-12-23 — 전엔 첫 칸에 MID, MULT 에 1.0, α 를 매뉴얼에 없는 둘째 줄에",
          "  적어 LS-DYNA 가 계수를 1.0 으로 읽었고, 덱의 카드도 그 꼴로만 읽었다 · rc 0). 쌓는 방향의 평균이다 — 층 안의 방향은 단단한 층 쪽으로 끌린다",
          "  곡선(LCID)이 다 같으면 배율만 섞고, 갈리면 rc 1. LCID 와 MULT 가 둘 다 0 이거나 비면 · 한 파트에 값이 다른 카드가 둘이면 rc 1.",
          "  카드가 인클루드 안이면 rc 1(flatten_includes: true)",
          "  전의 merge 가 쓴 꼴(MULT 1.0 + 둘째 줄)은 알아보고 [WARN] · 둘째 줄의 값으로 섞는다. 합치지 않는 파트의 것은 그대로 두니 직접 고친다",
          "★옵션 변형 요소(D17)가 든 묶음은 부모가 모두 같은 솔리드 변형(키워드 · 덧카드)일 때만 합친 요소가 물려받는다(2026-12-04 · assemble 의",
          "  merge 도 같다) — 섞였다 · 덧카드가 갈린다 · 2차 · 사면체 변환 옵션이면 합치지 않고 rc 1. ORTHO 의 D = 0(BETA 각)도 물려준다",
          "  (2026-12-05 · 사용자 결정 「둘 다 물려준다」 — 그 전엔 rc 1)",
          "★합친 뒤 지우는 「고아」 절점에서 셸 · 두께 셸 · COMPOSITE · 보 … 와 2차 솔리드 중간절점이 쓰는 절점은 뺀다(2026-12-04 — 정본 걸음 ·",
          "  격자 밖 걸음. 전엔 솔리드 코너만 세어 그 절점을 지워 없는 절점을 가리키는 덱을 rc 0 으로 냈다)",
          "★새 SECID 는 덱의 모든 섹션(_TITLE · 쌓인 묶음 · 셸 · 보 섹션까지)의 가장 큰 번호 다음(2026-12-04). 전엔 맨 *SECTION_SOLID 의 첫 줄만",
          "  세어 *SECTION_SOLID_TITLE · 셸 섹션과 같은 SECID 를 새 섹션에 주었다(SECID 겹침 · rc 0)",
          "★콤마로 적은 카드 · 키워드 끝 + - % · 쌓은 *PART 도 그 꼴대로 읽고 PID 칸만 바꾼다(2026-12-22 고침 — 전엔 콤마 덱에서 E 0 · 새 PID 1,",
          "  - 블록의 옆 칸을 덮음이 rc 0). 합칠 파트의 *PART 나 재질을 못 읽으면 합치지 않고 rc 1(assemble 도)",
          "★옵션이 붙은 카드의 파트(*PART_CONTACT · _INERTIA …)와 층 파트는 단독도 assemble 처럼 rc 1 이다(2026-12-26 — 전엔 *PART_INERTIA 에 박아 둔 질량을 말없이 잃었다 · rc 0)",
          "assemble 의 merge 의 new_pid 가 이미 쓰는 파트 번호면(합칠 파트의 번호도 — 그 *PART 카드는 덱에 남는다) rc 1 · 출력 없음(2026-12-28 — 전엔 같은 번호의 *PART 가 둘인 덱을 rc 0 으로 냈다).",
          "  new_mid 가 이미 쓰는 재질 번호여도 같다",
          "layers(assemble 의 merge 는 new_pid · new_mid · tolerance 도) 의 음수는 쓰지 않는다 — 안 적은 것으로 보고 [WARN] 한 줄(2026-12-26 — 전엔 말없이 버렸다 · 산출은 그대로)"])
op("strip", "표면·재메시", "지정 키워드를 k 파일에서 제거 (메시 빼고 카드만 남기기 등)", "제거 키워드 remove",
   "KooRemapper strip <config.yaml>",
   files=boxed({"strip.yaml": """model: box.k
output: box_cards_only.k
keywords:
  - "*NODE"
  - "*ELEMENT_SOLID"
"""}),
   cmds=[BOX_CMD, "KooRemapper strip strip.yaml"], outputs=["box_cards_only.k"],
   notes=["output 이 읽는 파일(설정 YAML · 주 덱 · 인클루드 · 따라가지 않는 변형 인클루드의 파일)과 같은 파일이면 **거절**한다 —",
          "  주 덱을 흘려 읽으니 입력이 비워진다(extract-parts · cleanup-nodes 와 같은 목록 · 공용 관문)",
          "★지울 키워드가 인클루드 안에도 있으면 rc 1 — 주 덱만 거르면 그 카드가 그대로 남는다(flatten_includes: true 로 펼쳐 지운다). 따라가지",
          "  않는 *INCLUDE_TRANSFORM · 못 찾은 인클루드는 [WARN] 으로 말한다(2026-12-26)",
          "assemble 의 strip 뒤 op 은 남은 카드를 다시 읽는다 — 지운 요소 · 절점 · 파트 · 재질을 보지 않는다(2026-12-23)",
          "★지운 요소를 가리키는 카드(초기 응력 · 세트 · 이력 …)가 남으면 [WARN] 한 줄이 키워드 · 수 · 첫 요소를 말한다(2026-12-26 · 덱은 적은 대로 지운다 — 전엔 말이 없었다).",
          "  요소를 다시 넣을 덱이 아니면 그 키워드도 keywords 에 적는다. assemble 의 strip 은 모든 단계가 끝난 덱을 본다",
          "assemble 이 strip 으로 시작하면 「리더가 요소를 잃은 덱」(셸 1 과 솔리드 1 처럼 같은 요소 번호)의 거절은 맨 앞에 이어진 strip 들이 끝난 뒤에 판정한다 — 그때도 잃으면 rc 1 · 출력 없음(2026-12-23)",
          "keywords 는 한 줄 [a, b] 와 여러 줄 「- 값」 을 같게 읽는다 — assemble 의 strip 도(2026-12-23 — 전의 assemble 은 여러 줄 꼴이면 rc 1)",
          "★펼치기만(2026-12-19) — keywords 가 없거나 비고 flatten_includes: true 면 인클루드 닫힘을 펼친 한 덱을 거르지 않고 쓴다(rc 0 ·",
          "  펼칠 수 없는 닫힘은 rc 1). keywords 도 flatten_includes 도 없으면 예전처럼 rc 1"])

# ── 변형·초기응력 ──
op("strain", "변형·초기응력", "기준·변형 메시 쌍의 요소별 변형률(6성분) CSV", "변형률 strain csv",
   "KooRemapper strain [--type green|...] <ref_mesh> <def_mesh> <output.csv>",
   cmds=["KooRemapper generate --dim-i 20 --dim-j 5 arc demo",
         "KooRemapper strain demo_flat.k demo_bent.k strain.csv"],
   outputs=["strain.csv"], notes=["두 메시는 절점·요소 번호가 같아야 한다."])
op("prestress", "변형·초기응력", "기준·변형 메시 쌍에서 Hooke 로 응력(지금 자리의 전역 성분) → *INITIAL_STRESS_SOLID", "초기응력 prestress dynain",
   "KooRemapper prestress [--E v --nu v --strain green|...] <ref_mesh> <def_mesh> <output>",
   cmds=["KooRemapper generate --dim-i 20 --dim-j 5 arc demo",
         "KooRemapper prestress --E 210000 --nu 0.3 demo_flat.k demo_bent.k demo_pre"],
   outputs=["demo_pre.k"],
   notes=["★응력은 지금 자리의 전역 성분(코시)이다(2026-12-24 · 사용자 결정). 전엔 편 메시 좌표의 응력을 그대로 적어 굽히거나 감아 돌아간 요소의 방향이 틀렸다 —",
          "  전에 만든 dynain 은 다시 만들어 다시 푼다. map 의 prestress · assemble 의 replace 도 같다. 기준과 변형 사이에 뒤집힌 요소는 카드를 쓰지 않고 Invalid 로 센다",
          "  --strain engineering 은 작은 변형률 식 그대로라 회전도 변형으로 센다 — 돌아간 요소가 있는 메시에는 쓰지 않는다",
          "10 절점 사면체는 셈하지 않는다(8 절점 육면체 · 6 절점 쐐기 · 4 절점 사면체만) — 그뿐이면 rc 1 과 까닭 · 두 메시를 elform(target_elform: 10)으로 내린 뒤 돌린다",
          "  (2026-12-26 글을 바로잡음 — 전엔 셸 덱처럼 「솔리드 전용」 이라 했다)",
          "쓰는 파일 — <output>(dynain · `.k` 로 끝나면 <줄기>.dynain) · <줄기>.k(변형 메시 사본) · --csv 면 <줄기>.csv",
          "  <줄기> 는 output 에서 **파일 이름의 확장자**만 뗀 것이다 — ./pre → ./pre.k · a.d/pre → a.d/pre.k(예전엔 .k · a.k)",
          "  (덱에도 인클루드에도 *MAT 가 하나도 없으면 <output> 에 변형률 CSV 만). 이 가운데 하나가 기준 · 변형 메시(그 인클루드까지)와 같거나 서로 같으면 rc 1",
          "  — 예전엔 `prestress ref def.key def.key` 가 변형 메시를 다시 읽기 전에 dynain 으로 덮었다(2026-11-07)",
          "★재질 — --E · --nu(메시 전체) > 솔리드가 있는 파트마다 기준 메시의 제 재질(*MAT_ELASTIC · 003 · 006 · 017 · 020 · 024 · 027 — 인클루드에 있어도 읽는다).",
          "  *MAT 가 있는 덱에서 한 파트라도 재질이 없거나 값이 깨졌으면 rc 1 · 출력 없음 · 글이 PID · MID · 까닭을 말한다(2026-12-23 — 전엔 인클루드의 재질을 못 읽어",
          "  CSV 만 쓰거나 그 파트의 응력을 0 으로 냈다 · rc 0). map 의 prestress: 고리도 같다",
          "  재질은 있는데 E · nu 를 셀 수 없는 종류(고무 · 폼 · *MAT_NULL · 접착 · *PART_COMPOSITE …)의 파트는 초기 응력이 0 이고 [WARN] 한 줄이 PID · MID · 재질을 댄다",
          "  (rc 0 · 2026-12-24). 솔리드 파트가 모두 그런 종류면 rc 1",
          MAT_CELLS,
          "  --E · --nu 는 둘 다 주며 E > 0 · -1 < nu < 0.5 — 하나만 주거나 범위 밖이면 rc 1(2026-12-26 — 전엔 말없이 기준 메시의 재질로 셌다)",
          STRESS_TWICE + "한 벌로 쓰려면 변형 메시의 옛 카드를 strip 으로 지우고 다시 돌린다"])
op("squeeze", "변형·초기응력", "파트를 지정 변형률로 압축하고 눌린 만큼의 초기응력 출력 (억지 끼움)", "압축 억지끼움 interference swelling",
   "KooRemapper squeeze <mesh.k> <config.yaml> <output_prefix>",
   files=boxed({"sq.yaml": """parts:
  - pid: 1
    eps_x: -0.01
    eps_y: -0.01
    eps_z: 0.0
material:
  E: 210000.0
  nu: 0.3
"""}),
   cmds=[BOX_CMD, "KooRemapper squeeze box.k sq.yaml box_sq"], outputs=["box_sq.k", "box_sq.dynain"],
   invariants={"box_sq.k": {"bbox": [19.8, 9.9, 2.0]},
               "box_sq.dynain": {"keywords": ["*INITIAL_STRESS_SOLID"]}},
   notes=["★초기 응력은 적은 변형률이 만드는 응력이다 — 줄인 파트는 압축(음수). 2026-12-27 에 부호를 바로잡았다(전엔 반대로 인장을 적어 끼운 부품이 더 줄어들었다).",
          "  전에 만든 덱은 다시 만든다. strain_mode 의 변형률도 적은 부호 그대로다. OpenRadioss 로 확인했고 LS-DYNA 로는 재지 못했다",
          "parts 항목의 키는 어떤 차례로 적어도 같다(2026-12-23 — 전엔 대시 줄에 온 eps_x … 를 버렸다 · rc 0)",
          "material · relax 는 줄 꼴과 흐름 꼴({E: 1000.0, nu: 0.2})이 같다(2026-12-26 — 전엔 흐름 꼴을 말없이 버려 덱의 재질로 셌고 이완 카드도 없었다 · rc 0). assemble 의 material 도 같다",
          "material 이 없으면 파트마다 제 재질(*MAT_ELASTIC · 003 · 006 · 017 · 020 · 024 · 027)의 E · nu 를 쓴다 — 인클루드에 있는 재질도 읽는다. 한 파트라도 못 찾으면",
          "  rc 1 · 출력 없음 · 글이 PID · MID · 까닭을 말한다(2026-12-23 — 전엔 그 파트의 초기 응력만 말없이 빠졌다 · rc 0). strain_mode · swelling 은 묻지 않는다",
          "  (swelling 만 적으면 덱에 *MAT 이 하나도 없어도 된다 — 2026-12-26 전엔 rc 1 「No material specified」)",
          "★한 파트에는 swelling 이나 eps_x · eps_y · eps_z 하나만 — 함께 적으면 rc 1 · 출력 없음(2026-12-26 — 전엔 eps 를 말없이 버렸다 · rc 0)",
          MAT_CELLS,
          MAT_RANGE,
          "등방 팽윤은 parts[].swelling — 축마다 늘어나는 비율이다(0.03 이면 길이 3 % · 부피로는 약 9.3 %)",
          "★swelling 은 온도 하중까지 쓴다(2026-12-23 · 사용자 결정) — *DEFINE_CURVE 하나와 *LOAD_THERMAL_VARIABLE_NODE 로 그 파트의 온도를 0 에서 1 로 올린다.",
          "  올리는 시간은 맨 위 키 swelling_time, 없으면 해석 끝 시간(relax.endtime · *CONTROL_TERMINATION 의 ENDTIM — 인클루드까지)이다. 그 뒤로는 1 을 지킨다",
          "  전엔 *INITIAL_TEMPERATURE_NODE 만 써 구조 해석에서 부풀지 않았다(열 해석만 읽는다 Vol_I 28-115 · 팽창은 온도가 바뀐 만큼이다 Vol_II 2-140)",
          "★온도 하중을 쓰지 않는 때는 예전 카드 그대로 두고 [WARN] 이 까닭을 말한다 — 시간을 모른다 · 덱의 온도 하중과 부딪힌다 · *CONTROL_SOLUTION 이 열 해석(SOLN 1 · 2)이다",
          "  덱의 온도 하중(*LOAD_THERMAL_*)은 부풀 절점에 걸리거나 종류가 다를 때만 부딪힌다(Vol_I 33-151 · 2026-12-26 — 전엔 다른 파트에 건 것만 있어도 거절해 부풀지 않았다). 걸리는 절점을 모르면(요소로 거는 꼴 · 풀 수 없는 세트) 부딪힌다고 본다",
          "  squeeze 뒤에 온도 하중을 손으로 더하던 덱은 그 카드를 빼거나 squeeze 앞에 둔다(두 벌이면 온도가 겹친다)",
          "swelling 의 *MAT_ADD_THERMAL_EXPANSION 첫 칸은 그 파트의 PID 다(2026-12-23 — 전엔 MID 를 적어 PID ≠ MID 인 덱에서 다른 파트에 걸렸다 · rc 0)",
          "★strain_mode: true 의 *INITIAL_STRAIN_SOLID 는 LS-DYNA 가 후처리에만 쓴다(Vol_I 28-73 — 응력은 생기지 않는다). 눌린 응력이 필요하면",
          "  strain_mode 를 빼고 E · nu 를 준다(*INITIAL_STRESS_SOLID)",
          "squeeze 는 솔리드만 — parts 의 파트에 솔리드 요소가 없으면(셸 · 두께 셸뿐 · swelling 도) 아무것도 쓰지 않고 rc 1(2026-12-03 —",
          "  예전엔 셸 번호에 *INITIAL_STRESS_SOLID 를 rc 0 으로 썼다). assemble 의 type: squeeze 도 같다",
          "덱에 없는 파트 번호가 하나라도 있으면 rc 1 · 출력 없음(2026-12-22 — 전엔 경고하고 건너뛰어 rc 0)",
          "솔리드와 셸 · 두께 셸이 섞인 파트는 솔리드 요소에만 초기 응력(strain_mode 면 초기 변형률)을 쓰고 「셸 n 개 · 두께 셸 m 개는",
          "  뛰었다」 경고 한 줄(2026-12-03 — 전엔 셸 번호에도 *INITIAL_STRESS_SOLID). 절점 이동(압축)은 그 파트의 절점 전부 그대로다",
          "칸 폭은 입력 덱의 `*KEYWORD` 선언 하나를 따른다(맨 8 · I10=Y 10 · LONG=Y 20 — 실수 칸은 16 · 16 · 20). 다시 쓰는 *NODE ·",
          "  *ELEMENT_SOLID 블록은 맨 키워드 아래 그 폭으로 쓰고 셸 · 두께 셸 블록은 원본 줄 그대로다. 번호가 그 칸에 안 들어가면",
          "  (8칸 덱의 `*NODE %` 블록에 9자리 번호) 쓰지 않고 rc 1 — 예전엔 칸이 붙은 덱을 rc 0 으로 썼다(2026-11-21)",
          "재질은 material: 아래 E · nu 만 읽는다 — 맨 위(들여쓰지 않은) 키는 앞 구역을 닫는다(2026-12-04 — 전엔 material: 뒤 맨 위 E 를",
          "  「모르는 키 E」 로 알리고도 E 로 썼다)",
          "★2차 솔리드(_H20 변형 · ELFORM 23 맨 카드)의 중간절점도 같은 변형으로 옮긴다(2026-12-04 — 예전엔 코너만 모아 중간절점이 제자리에 남았다) · swelling 의 온도 카드도 중간절점에",
          "★_ORTHO 의 재질 방향(A · D)을 형상과 함께 돌린다(2026-12-04 — 축마다 다른 eps 면 기운 모서리가 돈다 · d = 0 이면 그대로 · 전엔 원문 그대로)",
          "★인클루드 절점(2026-12-19 · B3 · 검토 결정 Q1 · Q4) — 주 덱만 고쳐 쓴다. 옮길 절점이 인클루드에만 있으면 rc 1 「squeeze: 옮길 절점 N 개가",
          "  인클루드 「f」 안에 정의돼 있다 …」, 어디에서도 못 찾으면(못 찾은 · *INCLUDE_TRANSFORM · 폭이 다른 인클루드) rc 1 「squeeze: 대상 요소가 정의되지",
          "  않은 절점 N 개를 가리킨다(…) — <까닭> — 옮길 자리를 짐작하지 않는다」, 주 덱과 인클루드에 겹치면 rc 1 「… 둘 다 정의돼 있다(겹친 M 개)」 ·",
          "  출력 없음(전엔 원점으로 읽거나 건너뛰어 rc 0 무변경 · 찢긴 파트) · 이 op 엔 flatten_includes 가 없다 — 펼친 한 파일을 준다",
          STRESS_ONE_RUN])
op("formstrain", "변형·초기응력", "셸 이면각으로 성형 소성변형률 추정 → *INITIAL_STRESS_SHELL 의 EPS 칸", "성형 forming 곡률",
   "KooRemapper formstrain <config.yaml>",
   needs=["examples/formstrain/bent_shell.k"],
   files={"fs.yaml": """base_model: examples/formstrain/bent_shell.k
output: bent_formstrain
dynain_embed: true
operations:
  - type: formstrain
"""},
   cmds=["KooRemapper formstrain fs.yaml"],
   outputs=["bent_formstrain.k"],
   notes=["대상은 SECTION_SHELL + MAT_024(SIGY > 0) 셸 파트. 없으면 'no eligible shell parts' 로 아무것도 안 쓴다",
          "  재질은 인클루드에 있어도 읽는다. 재질 카드를 못 찾은 파트는 [WARN] 한 줄로 까닭을 말하고 건너뛴다(rc 0 · 2026-12-23 — 전엔 인클루드의",
          "  *MAT_024 를 못 보아 항복 응력이 없다고 했고, 모든 파트를 고르면 말이 없었다)",
          "옵션이 붙은 *PART(_CONTACT · _INERTIA …)의 셸 파트도 센다(2026-12-26 — 전엔 말없이 건너뛰었고 대상으로 짚으면 없는 파트라 했다)",
          "셈하지 못하는 셸 파트는 번호와 까닭을 말한다 — *PART_COMPOSITE(층마다 재질이라 항복 응력이 하나가 아니다) · *PART 나 *SECTION_SHELL 이 인클루드에만",
          "  있는 파트(flatten_includes: true 면 셈한다). 대상을 안 적으면 [WARN] 뒤 건너뛰고, 짚으면 그 까닭으로 rc 1(2026-12-26 — 전엔 말이 없거나 틀린 까닭이었다)",
          "★셸 두께는 shell_thickness > 요소 두께(*ELEMENT_SHELL_THICKNESS · _BETA · _MCID 의 THIC 칸 · _COMPOSITE 의 층 합) > *SECTION_SHELL T1 의 차례 ·",
          "  요소마다 제 두께로 · 못 읽는 THIC 칸은 rc 1(2026-12-22 — 전엔 섹션 T1 하나만 읽어 요소 두께가 다른 셸의 변형률이 틀렸다 · rc 0)",
          "산출 카드는 *INITIAL_STRESS_SHELL 이다(NPLANE 1 · NTHICK 2) — 응력 칸은 0 이고 소성 변형률은 두께 점 T = ±1 의 EPS 칸에 든다.",
          "  *INITIAL_STRAIN_SHELL 이 아니다(2026-12-03 문서 바로잡음 — 전 도움말 · 설명서가 *INITIAL_STRAIN_SHELL 로 적었다)",
          "dynain_embed: true 면 셸 초기 카드를 <output>.k 안에 넣고 .dynain 을 따로 쓰지 않는다 — assemble 과 같다(2026-12-03 — 전엔",
          "  단독 명령이 이 키를 버려 늘 <output>.dynain 을 따로 썼다). 빼면(false) <output>.dynain + 덱의 *INCLUDE",
          "target_pid 를 생략하면 조건에 맞는 모든 셸 파트",
          "target_pid · target_pids 는 assemble 항목과 같은 규칙으로 읽는다 — all · N · N-M · [1, 3] (생략 · 0 = 모든 파트). 목록이면 PID 마다",
          "  한 번씩 적용한다(2026-12-03 — 전엔 단독 명령이 target_pids 를 말없이 버리고 target_pid 의 목록도 못 읽어 모든 파트를 고쳤다).",
          "  값을 비우고 아래에 「- N」 줄로 적는 블록 목록도 읽는다(2026-12-03 — assemble 도 · 전엔 둘 다 읽지 않아 모든 파트였다)",
          "★값 규칙 · 거절(2026-12-04): 칸마다 따옴표를 푼다(['2'] · ['2-3'] · 「- '2'」). 파트 번호로 못 읽는 값(2, 3 · [2, x] · 2abc) · 빈 목록 [] ·",
          "  target_pid 와 target_pids 를 함께 주면 rc 1(전엔 모든 파트로 떨어지거나 뒤 키가 앞 키를 지웠다). 빈 「target_pids:」 는 경고 한 줄 뒤 생략과 같다",
          "★주 덱에 없는 셸 절점(2026-12-19 · 검토 D8) — rc 1 「formstrain: PID p 의 요소가 가리키는 절점 N 개가 주 덱에 없다 … 곡률을",
          "  셈하므로 …」(전엔 「Unhandled error: map::at」) · 겹친 번호도 rc 1 · flatten_includes: true 로 펼치면 지나간다",
          "shell_thickness 의 음수는 쓰지 않는다 — 안 적은 것으로 보고 [WARN] 한 줄(2026-12-26 — 전엔 말없이 버렸다 · 산출은 그대로)",
          STRESS_ONE_RUN])
op("warpage", "변형·초기응력", "측정 워피지 데이터(dat)로 셸·솔리드 파트 면외 변형", "워피지 휨 warp",
   "KooRemapper warpage <config.yaml>",
   files=boxed({"warpage.yaml": """base_model: box.k
output: box_warp
material:
  E: 210000
  nu: 0.3
operations:
  - type: warpage
    target_pid: 1
    dat_file: warp.dat
    plane: xy
    deflection_axis: +z
    unit: um
    mode: deform
""", "warp.dat": """0 0 0 0 0
0 50 100 50 0
0 0 0 0 0
"""}),
   cmds=[BOX_CMD, "KooRemapper warpage warpage.yaml"], outputs=["box_warp.k"],
   notes=["덱에 없는 파트 번호가 하나라도 있으면 rc 1 「PID N not found in model」 · 출력 없음(2026-12-22 — 전엔 목록에 섞인 없는 번호를 말없이 건너뛰었다)",
          "dat 파일은 처짐값 행렬(행×열, 공백 구분). 파트 평면 bbox(또는 data_bbox)에 펼치며 열 0 = 평면 1축 최소, "
          "행 0 = 2축 최소 (bend 의 dat 는 행 0 = 최대). 값 단위는 unit(기본 um)",
          "mode: prestress(기본, 초기응력만) | deform(노드 이동). outside_behavior: zero(기본) | clamp | extrapolate",
          "★prestress 는 Kirchhoff 판 이론대로 두께 방향 선형이다(2026-12-03 — 산출 응력이 이 전 판과 다르다): z 를 그 자리 판의 중면에서",
          "  잰다(deflection 전역 축의 + 쪽이 + · Kirchhoff 는 위 면 값이 옛 식 그대로 · 아래는 반대). 솔리드는 요소 중심의 z — 두께 방향 한 층뿐인",
          "  솔리드는 0 이라 경고 한 줄(카드를 쓴 요소만 센다 · 2 층 이상으로 나눌 것 — ELFORM 2 · −1 · −2 면 아래). 셸은 *INITIAL_STRESS_SHELL 의 T = ±1 에 z = ±t/2(T = +1 은 셸 법선 쪽 · t 는",
          "  *SECTION_SHELL T1 · 요소 두께가 있으면 그것 — 아래). finite_strain(기본 true)의 막 항은 두께 방향으로 같다. 전엔 모든 층이 같은 값(굽힘 모멘트 0)이었고 셸 번호를",
          "  *INITIAL_STRESS_SOLID 로 썼고, assemble 의 warpage 둘이면 앞 파트 응력이 두 배였다",
          "★finite_strain: true(기본 · von Kármán)의 굽힘 부호가 이 판에서 바뀌었다(2026-12-03 — 산출 응력이 이 전 판과 다르다): 굽힘 항이",
          "  Kirchhoff 와 같은 +z·κ·s 다(풀면 잰 휨을 되살리는 쪽). 전엔 −z·κ·s 로 Kirchhoff 와 거꾸로였다. 막 항 ½(∂w/∂x)² 은 그대로",
          "★두께 방향 한 층뿐인 솔리드가 ELFORM 2 · −1 · −2(완전 적분 — −1 · −2 는 2026-12-04 · 전엔 리더가 음수 ELFORM 을 못 읽었다)면 적분점 8 개마다 쓴다(2026-12-03): *INITIAL_STRESS_SOLID 의 NINT 8 — 점 차례는",
          "  Vol_I 대로 ζ = −1/√3 넷 다음 +1/√3 넷((ξ, η) 는 절점 1-4 차례) · 점마다 형상함수로 잡은 위치의 z(중면에서) · 곡률은 요소 중심 값.",
          "  「… 적분점 8 개마다 썼다」 [INFO] 한 줄. ELFORM 1 은 경고 그대로(NINT 1 · 0). ELFORM 3 은 적분점이 14 개라 8 점으로 쓰지 않고 경고",
          "★셸 두께는 요소 두께(*ELEMENT_SHELL_THICKNESS · _BETA · _MCID 의 THIC1-4 — 콤마 꼴도 · 2026-12-04)가 있으면 그 요소는 코너 평균(0 인 칸은 섹션 T1 · 삼각형은",
          "  THIC1-3), 없으면 *SECTION_SHELL T1, 둘 다 없으면 rc 1 · 못 읽는 THIC 칸도 rc 1(2026-12-03 — 전엔 섹션 T1 만 읽었다)",
          "★솔리드 중면은 면으로 이은 기둥에서 잡는다(2026-12-04 — 산출 응력이 이 전 판과 다를 수 있다): 위 · 아래 면을 나눠 가진 요소를",
          "  deflection 축으로 이은 기둥의 맨 아래 · 맨 위 면 가운데(절점에서 정확 · 사이는 쌍선형) — 점(요소 중심 · 적분점) 하나의 z 는 그 점 면내",
          "  자리의 중면에서 잰다(기울고 휜 판 · NINT 8). 이웃 기둥은 서로 끌지 않는다(전엔 면내 칸으로 모아 리브 · 계단 옆 판의 위층 부호가 뒤집혔다)",
          "★두께가 전형 두께(기둥 두께의 위 중앙값 T)의 1.5 배 넘음 · 0.67 배 밑인 기둥(리브 · 보스 · 계단)은 경고 한 줄로 세고 중면을 판 몫(이웃 판",
          "  중면 ±T/2 안에 중심이 드는 요소들)으로 잡는다 — 리브 위 요소는 판 중면에서 잰 z 의 응력. 기둥을 못 이루는 솔리드(사면체 …)는 바깥 면 꿰기",
          "★target_pids: [a, b, …] 는 그 파트들을 한 판으로 — 한 중면 · 한 data_bbox(적층 판 · 2026-12-04). 파트마다 따로 하려면 warpage 처리를 따로 적는다",
          "  (target_pid · target_pids 값 규칙은 bend 와 같다 — 함께 주면 rc 1)",
          "★prestress 대상이 두께 셸(*ELEMENT_TSHELL)뿐이면 rc 1 · 섞였으면 솔리드 · 셸만 쓰고 경고(squeeze 와 같은 규칙 · 2026-12-04) ·",
          "  material: 의 E 가 없으면 rc 1 · 아무것도 쓰지 않는다(전엔 [ERROR] 한 줄에 rc 0)",
          "★plane: yz · zx 면 면내 응력을 그 평면의 전역 칸에 쓴다 — yz: σyy · σzz · σyz · zx: σzz · σxx · σzx(2026-12-04 — 전엔 늘 xx · yy · xy)",
          "★von Kármán 막 전단은 텐서 변형률 ½(∂w/∂u)(∂w/∂v) — σ12 = E/(1+ν)·ε12(2026-12-04 — 전엔 공학 전단을 넣어 두 배였다)",
          "격자 가장자리 행 · 열의 곡률 · 기울기는 2차 정확도 한쪽 차분이다(2026-12-03 — 가장자리 점을 고르는 요소의 응력이 이 전 판과 다르다):",
          "  가장자리 방향 2차 미분은 한쪽 4점 (2f0 − 5f1 + 4f2 − f3)/h² · 1차 미분은 한쪽 3점 · κxy 는 그 합성. 전엔 κxx 를 가장자리 행에서,",
          "  κyy 를 가장자리 열에서, κxy 를 모서리 밖 가장자리에서 0 으로 두었고 채운 자리도 1차 정확도였다. ★한 방향 점이 정확히 3 개면",
          "  그 방향 2차 미분은 세 자리 모두 3점 식 (f0 − 2f1 + f2)/h² 이고 경고가 없다(2026-12-04 — 전엔 가장자리를 0 으로 두고 경고했다)",
          "debug: true 면 <debug_prefix>_raw.dat · _curvature.dat · _warpage.vtk 를 쓴다 — debug_prefix(기본 debug/warp)는 YAML 폴더",
          "  기준(2026-11-07 전엔 작업 폴더)이고 그 폴더가 없으면 만든다. 폴더를 못 만들거나 하나라도 못 쓰면 덱을 쓰기 전에 rc 1",
          "  (2026-11-08 전엔 없는 폴더면 아무것도 쓰지 않고 「Exported」 를 찍었다). 진단 셋을 쓰기 전에 덱 산출도 입력과 견준다",
          "  (2026-11-08 전엔 output == model 이면 진단 셋 · 그 폴더를 써 둔 뒤 멈췄다)",
          "dynain_embed: true 면 초기응력 카드(prestress 의 *INITIAL_STRESS_SOLID · _SHELL)를 <output>.k 안에 넣고 .dynain 을 따로 쓰지 않는다 — assemble 과 같다",
          "  (2026-12-03 — 전엔 단독 명령이 이 키를 버려 늘 <output>.dynain 을 따로 썼다)",
          "★2차 솔리드(_H20 변형 · ELFORM 23 맨 카드)의 중간절점도 같은 변형으로 옮긴다(mode: deform)(2026-12-04 — 예전엔 코너만 모아 중간절점이 제자리에 남았다)",
          "★COMPOSITE 셸(*ELEMENT_SHELL_COMPOSITE · _LONG)의 두께는 층 두께의 합(섹션 T1 을 덮는다 — 설명서 · 2026-12-04 — 전엔 섹션 T1)",
          "★_ORTHO 의 A · D 는 형상과 함께 돌린다(mode: deform — 변형 전 · 후 요소 틀(절점 1 · 2 · 4)로 R = T_후 · T_전ᵀ · 2026-12-04 — 전엔 원문 그대로). prestress · D 가 0 이면 그대로",
          "★인클루드 절점(2026-12-19 · B3 · 검토 결정 Q1 · Q4) — 주 덱만 고쳐 쓴다. 옮길 절점이 인클루드에만 있으면 rc 1 「warpage: 옮길 절점 N 개가",
          "  인클루드 「f」 안에 정의돼 있다 …」, 어디에서도 못 찾으면(못 찾은 · *INCLUDE_TRANSFORM · 폭이 다른 인클루드) rc 1 「warpage: 대상 요소가 정의되지",
          "  않은 절점 N 개를 가리킨다(…) — <까닭> — 옮길 자리를 짐작하지 않는다」, 주 덱과 인클루드에 겹치면 rc 1 「… 둘 다 정의돼 있다(겹친 M 개)」 ·",
          "  출력 없음(전엔 원점으로 읽거나 건너뛰어 rc 0 무변경 · 찢긴 파트) · flatten_includes: true 로 펼치면 지나간다",
          "data_bbox 는 흐름 꼴({x_min: -2.0, x_max: 8.0, y_min: -2.0, y_max: 8.0})로 적어도 줄 꼴과 같다(2026-12-26 — 전엔 말없이 버렸다 · rc 0)",
          STRESS_ONE_RUN])
op("bend", "변형·초기응력", "처짐 함수 w(x1,x2) 로 파트를 굽히고 초기응력 계산", "굽힘 bending 곡률 formula",
   "KooRemapper bend <config.yaml>",
   files=boxed({"bend.yaml": """base_model: box.k
output: box_bent
material:
  E: 210000
  nu: 0.3
dynain_embed: true
operations:
  - type: bend
    target_pid: 1
    plane: xy
    mode: deform
    source: formula
    expression: "0.5 * sin(pi*x1/L1) * sin(pi*x2/L2)"
"""}),
   cmds=[BOX_CMD, "KooRemapper bend bend.yaml"], outputs=["box_bent.k"],
   invariants={"box_bent.k": {"keywords": ["*INITIAL_STRESS_SOLID"]}},
   notes=["덱에 없는 파트 번호가 하나라도 있으면 rc 1 「PID N not found in model」 · 출력 없음(2026-12-22 — 전엔 목록에 섞인 없는 번호를 말없이 건너뛰었다)",
          "★bend 는 솔리드만(2026-12-23 · squeeze 와 같다) — 대상에 솔리드 요소가 없으면(셸 · 두께 셸뿐) rc 1 · 출력 없음(전엔 셸 번호에",
          "  *INITIAL_STRESS_SOLID 를 rc 0 으로 썼다 · 셸 판을 휘는 것은 warpage). 솔리드와 섞였으면 솔리드에만 초기 응력을 쓰고 [WARN] 한 줄 — 절점은 모두 옮긴다",
          "★두께 방향 한 층인 솔리드는 요소 중심이 중면이라 굽힘 응력이 모두 0 이다 — [WARN] 한 줄이 요소 수와 split 으로 나누라는 말을 낸다(2026-12-26 · 카드는 그대로 ·",
          "  전엔 말이 없었다)",
          "plane: xy | yz | zx (x1,x2 = X,Y | Y,Z | Z,X). L1·L2 는 파트 평면 길이",
          "mode: deform(노드 이동 + 그 굽힘의 응력 — 오목한 쪽이 눌린다 · 잡는 것이 없으면 풀릴 때 평평한 쪽으로 되돌아간다) | stress(노드 그대로 · 부호가 반대인 응력 —",
          "  평판이 풀리면서 w 쪽으로 굽는다). source: formula | dat | dat_pair — 모두 필수 값 검사",
          "★재질 — 맨 위 material:(E · nu) > 파트마다 제 재질(*MAT_ELASTIC · 003 · 006 · 017 · 020 · 024 · 027 · 인클루드까지). 한 파트라도 못 찾으면 두 mode 모두 rc 1 ·",
          "  출력 없음 · 글이 PID · MID · 까닭을 말한다(2026-12-23 — 전엔 응력 없는 덱을 rc 0 으로 냈고, 여러 파트면 첫 파트의 재질로 셈했다)",
          MAT_CELLS,
          MAT_RANGE,
          "dynain_embed: true 면 초기응력(*INITIAL_STRESS_SOLID)을 <output>.k 안에 넣고 .dynain 을 따로 쓰지 않는다 — assemble 과 같다",
          "  (2026-12-03 — 전엔 단독 명령이 이 키를 버려 늘 <output>.dynain 을 따로 썼다)",
          "target_pid · target_pids 는 assemble 항목과 같은 규칙으로 읽는다 — all · N · N-M · [1, 3] (생략 · 0 = 모든 파트). 목록이면 PID 마다",
          "  한 번씩 적용한다(2026-12-03 — 전엔 단독 명령이 target_pids 를 말없이 버리고 target_pid 의 목록도 못 읽어 모든 파트를 고쳤다).",
          "  값을 비우고 아래에 「- N」 줄로 적는 블록 목록도 읽는다(2026-12-03 — assemble 도 · 전엔 둘 다 읽지 않아 모든 파트였다)",
          "★값 규칙 · 거절(2026-12-04): 칸마다 따옴표를 푼다(['2'] · ['2-3'] · 「- '2'」). 파트 번호로 못 읽는 값(2, 3 · [2, x] · 2abc) · 빈 목록 [] ·",
          "  target_pid 와 target_pids 를 함께 주면 rc 1(전엔 모든 파트로 떨어지거나 뒤 키가 앞 키를 지웠다). 빈 「target_pids:」 는 경고 한 줄 뒤 생략과 같다",
          "★2차 솔리드(_H20 변형 · ELFORM 23 맨 카드)의 중간절점도 같은 변형으로 옮긴다(2026-12-04 — 예전엔 코너만 모아 중간절점이 제자리에 남았다)",
          "★_ORTHO 의 A · D 는 형상과 함께 돌린다(mode: deform — 변형 전 · 후 요소 틀(절점 1 · 2 · 4)로 R = T_후 · T_전ᵀ · 2026-12-04 — 전엔 원문 그대로). D 가 0(A1 = BETA)이면 그대로",
          "★인클루드 절점(2026-12-19 · B3 · 검토 결정 Q1 · Q4) — 주 덱만 고쳐 쓴다. 옮길 절점이 인클루드에만 있으면 rc 1 「bend: 옮길 절점 N 개가",
          "  인클루드 「f」 안에 정의돼 있다 …」, 어디에서도 못 찾으면(못 찾은 · *INCLUDE_TRANSFORM · 폭이 다른 인클루드) rc 1 「bend: 대상 요소가 정의되지",
          "  않은 절점 N 개를 가리킨다(…) — <까닭> — 옮길 자리를 짐작하지 않는다」, 주 덱과 인클루드에 겹치면 rc 1 「… 둘 다 정의돼 있다(겹친 M 개)」 ·",
          "  출력 없음(전엔 원점으로 읽거나 건너뛰어 rc 0 무변경 · 찢긴 파트) · flatten_includes: true 로 펼치면 지나간다",
          STRESS_ONE_RUN])
op("indent", "변형·초기응력", "다각형·스플라인 펀치 윤곽에 필렛 압입(depth>0)/엠보싱(depth<0)", "압입 엠보싱 찍힘 dent emboss",
   "KooRemapper indent <config.yaml>",
   files=boxed({"indent.yaml": """base_model: box.k
output: box_indent
operations:
  - type: indent
    target_pid: 1
    plane: xy
    direction: -z
    depth: 0.5
    r1: 0.5
    r2: 1.0
    bottom_ratio: 0.0
    stress: false
    shape:
      type: polygon
      points:
        - [6, 3]
        - [12, 3]
        - [12, 7]
        - [6, 7]
"""}),
   cmds=[BOX_CMD, "KooRemapper indent indent.yaml"], outputs=["box_indent.k"],
   notes=["★target_pid · target_pids(all · N · N-M · [1, 3] · 「- N」 블록)에 여럿을 적으면 적은 차례로 파트마다 돈다 — 뒤 파트는 앞 파트가 바꾼 메시를 읽고,",
          "  한 파트라도 멈추면 rc 1 · 출력 없음(2026-12-22 — 전엔 assemble 은 마지막 하나만 눌렀고 단독은 목록을 못 읽었다)",
          "  target_pid 와 target_pids 를 함께 주거나 값을 비우면 rc 1. 덱에 없는 PID 도 rc 1",
          "dynain_embed: true 면 초기응력 카드(stress: true 의 *INITIAL_STRESS_SOLID)를 <output>.k 안에 넣고 .dynain 을 따로 쓰지 않는다 — assemble 과 같다",
          "  (2026-12-03 — 전엔 단독 명령이 이 키를 버려 늘 <output>.dynain 을 따로 썼다)",
          "★stress: true 의 재질 — 맨 위 material:(E · nu) > 그 파트의 재질(*MAT_ELASTIC · 003 · 006 · 017 · 020 · 024 · 027 · 인클루드까지). 못 찾으면 rc 1 · 출력 없음 ·",
          "  글이 PID · MID · 까닭을 말한다(2026-12-23 — 전엔 응력 없는 덱을 rc 0 으로 냈다). stress: false 면 재질을 묻지 않는다",
          "stress: true 의 응력은 눌린 꼴의 굽힘이 만드는 응력이다(bend 의 deform 과 같다). direction 이 + 축이면 모양과 함께 응력의 부호도 뒤집힌다",
          "  (2026-12-27 — 전엔 + 축에서도 - 축의 부호를 적었다). + 축에 stress: true 로 만든 덱은 다시 만든다. 셸은 법선 쪽을 T = +1 로 적는다 —",
          "  전엔 늘 전역 + 쪽으로 보아 법선이 - 쪽인 셸은 - 축에서 거꾸로였다. 그런 셸 덱도 다시 만든다",
          "★stress: true 는 두께 셸에 쓰지 않는다(2026-12-26) — 대상이 두께 셸뿐이면 rc 1 · 출력 없음(모양만 바꾸려면 stress: false), 섞였으면 뛰고 [WARN] 한 줄",
          "  (전엔 두께 셸 번호에 *INITIAL_STRESS_SOLID 를 rc 0 으로 썼다)",
          "★두께 방향 한 층인 솔리드는 요소 중심이 중면이라 굽힘 응력이 모두 0 이다 — [WARN] 한 줄이 요소 수와 split 으로 나누라는 말을 낸다(2026-12-26 · 카드는 그대로 ·",
          "  전엔 말이 없었다)",
          MAT_CELLS,
          MAT_RANGE,
          "★셸 응력의 두께는 shell_thickness > 요소 두께(*ELEMENT_SHELL_THICKNESS · _BETA · _MCID · _COMPOSITE) > *SECTION_SHELL T1 의 차례 · 요소마다 제 두께로 ·",
          "  못 읽는 THIC 칸은 rc 1(2026-12-22 — 전엔 섹션 T1 하나만 읽었다)",
          "★2차 솔리드(_H20 변형 · ELFORM 23 맨 카드)의 중간절점도 같은 변형으로 옮긴다(2026-12-04 — 예전엔 코너만 모아 중간절점이 제자리에 남았다)",
          "★_ORTHO 의 재질 방향(A · D)을 형상과 함께 돌린다(2026-12-04 — 요소 틀의 국소 회전 · d = 0 이면 그대로 · 전엔 원문 그대로)",
          "points 항목은 괄호 목록 꼴로 수 둘([x, y]) — 괄호 없는 「- 8, 6」 · 「[8]」 · 빈 목록은 「points 를 수 목록으로 읽지 못했다」 rc 1(2026-12-13 · 사용자 결정 Q5 · 값 없는 항목도 rc 1 — 전엔 그 점을 말없이 버렸다)",
          "★인클루드 절점(2026-12-19 · B3 · 검토 결정 Q1 · Q4) — 주 덱만 고쳐 쓴다. 옮길 절점이 인클루드에만 있으면 rc 1 「indent: 옮길 절점 N 개가",
          "  인클루드 「f」 안에 정의돼 있다 …」, 어디에서도 못 찾으면(못 찾은 · *INCLUDE_TRANSFORM · 폭이 다른 인클루드) rc 1 「indent: 대상 요소가 정의되지",
          "  않은 절점 N 개를 가리킨다(…) — <까닭> — 옮길 자리를 짐작하지 않는다」, 주 덱과 인클루드에 겹치면 rc 1 「… 둘 다 정의돼 있다(겹친 M 개)」 ·",
          "  출력 없음(전엔 원점으로 읽거나 건너뛰어 rc 0 무변경 · 찢긴 파트) · flatten_includes: true 로 펼치면 지나간다",
          "shell_thickness 의 음수는 쓰지 않는다 — 안 적은 것으로 보고 [WARN] 한 줄(2026-12-26 — 전엔 말없이 버렸다 · 산출은 그대로)",
          STRESS_ONE_RUN])
op("pressmap", "변형·초기응력", "겹쳐 그려진 폼 · 테이프를 **자리마다** 단단한 면 사이의 높이에 맞춰 누르고 초기응력(−p n⊗n)이나 기준 형상을 적는다",
   "억지끼움 눌림 압축 폼 테이프 가스켓 자리 높이 초기응력 기준 형상 press fit compression foam tape seat setinstall 겹침",
   "KooRemapper pressmap <config.yaml>",
   needs=["examples/pressmap/deck.k", "examples/pressmap/foam.csv"],
   files={"p.yaml": """model: examples/pressmap/deck.k
output: pressed.k
drawn: free
seats:
  - name: seat1
    hard: [10, 50]
    order: [20, 30, 40]
    normal: auto
layers:
  - {pid: 20, law: {modulus_MPa: 1.0}, method: stress}
  - {pid: 30, law: {curve: examples/pressmap/foam.csv}, method: refgeom}
  - {pid: 40, law: {modulus_MPa: 1.0}, method: stress}
"""},
   cmds=["KooRemapper pressmap p.yaml"],
   outputs=["pressed.k", "pressed_prestress.k", "pressed_pressmap.csv", "pressed_pressmap.json", "pressed.prestress.json"],
   invariants={"pressed.k": {"bbox": [6.0, 4.0, 0.7], "elements": 168}},
   notes=["model · output · drawn · seats · layers 가 필요하다. drawn: free(그려진 두께가 눌리지 않은 자유 두께) | installed(이미 끼운 두께) — 없으면 rc 1. 겹침을 보고 짐작하지 않는다",
          "seats[] — name · hard: [아래, 위](한쪽에 여럿이면 [[10, 11], [50]]) · order: 층 PID 를 아래 → 위로(비우면 덱에서 정한다 · 못 정하면 거절) ·",
          "  normal: auto | [nx, ny, nz](아래 → 위). 아래와 위가 같은 파트면(감싼 테이프) normal 이 필요하다",
          "layers[] — {pid, law, method}. law 는 {modulus_MPa: E}(직선) 또는 {curve: 파일.csv} 하나. 곡선 머리글은 compressive_strain,pressure_MPa · 첫 줄 0,0 · 늘기만",
          "  method: stress(기본 — `*INITIAL_STRESS_SOLID`) | refgeom(`*INITIAL_FOAM_REFERENCE_GEOMETRY` + 재질의 REF 를 켠다). 두께가 그대로인 층은 {pid, role: thin}(셸이어도 된다)",
          "  part_uid(선택)는 부품 앱의 번호로 이력에 그대로 남는다 — 없으면 설치 정보의 것, 다르면 경고하고 둘 다 적는다",
          "  drawn: installed 이면 무른 층마다 free_thickness_mm 가 필요하다 — 덱의 메시는 그대로 두고 부풀린 자유 메시 `<output>_free.k` 를 함께 낸다",
          "식 — 눌림량 C = Σ자유 두께 − 자리 높이, 층마다 같은 압력 p 는 Σ t·ε(p) = C 의 근. 절점은 두께 방향으로만 옮기고 번호는 그대로다. C ≤ 0 인 자리(틈)는 누르지 않는다",
          "source: deck(기본 — 덱의 단단한 면에서 자리 높이를 잰다) | setinstall(setinstall: 묶음의 columns.csv 를 쓴다 — zip 이나 풀린 폴더). deck 이면서 setinstall 을 주면 두 높이를 견준다",
          "  묶음의 parts[].deck_pids 가 비었으면 part_map: 에 {part: <묶음의 path 나 key>, pid: N} 을 적는다",
          "extra_gap_mm(그만큼 더 눌러 위 단단한 면과의 사이에 여유 틈을 남긴다) · blend_mm(덮이지 않은 쪽으로 이 거리까지 눌림을 줄여 간다 · 기본 0 = 그대로) — free 에서만",
          "limits: max_pressure_MPa(5) · min_thickness_ratio(0.3) · min_jacobian(0.3). 넘으면 덱을 쓰지 않고 보고만 낸다",
          "끝 코드 — 0 됨 · 1 입력이 틀림 · 2 내부 오류 · 3 대상이 없음(두 단단한 파트 사이에 층이 없다 · 눌린 자리가 없다) · 4 거절 · 5 만든 덱이 스스로 한 검사에 걸림.",
          "  거절 — 단단한 것끼리 겹침 · 압력 상한 · 두께 비 · 곡선의 끝을 넘음 · 차례를 못 정함 · 뒤집힌 솔리드 요소 · 셸 · 두꺼운 셸 · 2차 요소인 무른 층 · 이미 초기응력이나 기준 형상이 있는 요소 ·",
          "  REF 칸을 모르는 재질 · 층이 아닌 요소와 절점을 나눠 씀 · 야코비안. 까닭은 [ERROR] 줄과 보고의 refusals 에 코드로 있다",
          "산출 — `<output>.k`(누른 덱 · `*INCLUDE <output>_prestress.k` 포함) · `<output>_prestress.k`(초기 상태) · `<output>_pressmap.csv`(절점 줄마다의 자리 · 두께 · 압력) ·",
          "  `<output>_pressmap.json`(보고) · `<output>.prestress.json`(이력 prestress.manifest/1 — prestressgate 가 읽는다)",
          "이력의 재료는 모두 verified: false 다 — 설정의 압축 법칙이 재질 카드와 같은 힘을 내는지, 솔버가 적은 응력을 그대로 받는지는 이 명령이 확인하지 않는다(relax 로 본다)",
          "덱에 `*INCLUDE` 가 있으면 산출을 덱과 같은 폴더에 쓴다. 옮길 절점 · 켤 재질이 인클루드 안에 있으면 거절 — flatten_includes: true"])
op("prestressgate", "변형·초기응력", "실행 덱의 초기응력이 이력(`<이름>.prestress.json`)과 맞는지 해석 앞에서 본다 — 빠졌거나 낡았으면 멈춘다",
   "초기응력 관문 검사 이력 manifest 지문 낡음 빠짐 gate prestress check stale",
   "KooRemapper prestressgate <config.yaml>",
   needs=["examples/pressmap/deck.k", "examples/pressmap/foam.csv"],
   files={"p.yaml": """model: examples/pressmap/deck.k
output: pressed.k
drawn: free
seats:
  - {name: seat1, hard: [10, 50], order: [20, 30, 40]}
layers:
  - {pid: 20, law: {modulus_MPa: 1.0}}
  - {pid: 30, law: {curve: examples/pressmap/foam.csv}}
  - {pid: 40, law: {modulus_MPa: 1.0}}
""", "g.yaml": """model: pressed.k
manifest: pressed.prestress.json
"""},
   cmds=["KooRemapper pressmap p.yaml", "KooRemapper prestressgate g.yaml"],
   outputs=["pressed.k", "pressed_prestressgate.json"],
   notes=["model — 실제로 풀 덱(인클루드까지 읽는다) · manifest — pressmap 이 낸 이력. setinstall 을 주면 이력이 본 설치 정보와 지금 것의 지문을 견준다. report 는 보고의 자리",
          "끝 코드 — 0 맞는다 · 1 입력이 틀림 · 2 내부 오류 · 5 걸렸다. 덱은 고치지 않는다",
          "걸리는 것(보고의 blocks[].code) — count_mismatch(초기응력 파일이 빠졌거나 요소 수가 다르다) · stress_twice(한 요소에 두 번) · stress_and_refgeom(응력과 기준 형상이 함께) ·",
          "  points_mismatch(적분점 수가 요소 정식과 다르다) · material_changed(재질 카드나 파트의 재질이 바뀌었다) · mesh_changed(그 요소의 연결 · 좌표가 1e-6 mm 넘게 다르다) ·",
          "  stale(설치 정보가 바뀌었다) · assumption_missing(확인하지 못한 재질인데 가정에 없다)",
          "막지 않고 알리는 것 — 요소까지 읽지 못한 초기응력 카드(세트로 적은 것) · 읽지 못한 인클루드 · 초기응력 파일의 글이 만들 때와 다름"])

# ── 재료·어셈블리 ──
op("matdb", "재료·어셈블리", "JSON 재료 DB(번들 525종)로 *MAT 카드 일괄 교체", "재질 material database 재료교체",
   "KooRemapper matdb <config.yaml>",
   files=boxed({"matdb.yaml": """model: box.k
output: box_matdb.k
mat_type: MAT_ELASTIC
materials:
  - mid: 1
    match: "SUS304"
"""}),
   cmds=[BOX_CMD, "KooRemapper matdb matdb.yaml"], outputs=["box_matdb.k"],
   # 번들 DB 는 작업 폴더나 **바이너리 이웃**에 있어야 한다 — 임시 폴더에는 둘 다 없어서
   # 이 사례가 로컬·CI 양쪽에서 조용히 빨갰다. 작업 폴더에 깔아 주어 관문을 되살린다.
   needs=["materials/material_db.json"],
   notes=["★target_pid · target_pids(all · N · N-M · [1, 3] · 「- N」 블록)는 그 파트들의 재질만 바꾼다(2026-12-22 — 전엔 말없이 버리고 덱 전체를 바꿨다).",
          "  고르지 않은 파트와 나눠 쓰는 재질은 두고 고른 파트에 새 MID 를 준다. 열 재질 · 열팽창 · 감쇠도 고른 파트에만. 덱에 없는 PID · 빈 값은 rc 1",
          "사례처럼 database 를 생략하는 편이 이식성 있다 — 작업 폴더 materials/material_db.json → 실행 파일 기준 materials/·../materials/ 순으로 번들 DB 를 찾는다 (SIF 도 /opt/kooremapper/bin + /opt/kooremapper/materials 로 이 규칙에 걸린다)",
          "database 를 적으면 폴더가 붙었든 홑이름이든 YAML 폴더 기준이다. 홑이름이 그 폴더에 없으면 번들에서 찾고, 폴더가 붙은 값은 번들로 넘어가지 않는다",
          "★mid 와 match 를 함께 적으면 mid 는 덱의 재질 번호, match 는 넣을 DB 재질의 이름이다(위 사례 · 2026-12-23 · 사용자 결정) — 이름 · 태그가 글자 그대로 같은",
          "  재질, 없으면 그 글을 품은 첫 재질(DB 번호 차례)이고 고른 것을 [matdb] 줄로 말한다. DB 에 없는 이름이면 rc 1 · 출력 없음. match_part 도 적으면 그 제목이고",
          "  덱의 번호가 mid 인 파트만. 전엔 match 를 버리고 DB 의 그 번호를 넣었다(위 사례의 강판이 DB 1 번 테이프가 됐다 · rc 0)",
          "mid 만 적으면 덱의 그 번호 재질에 DB 의 같은 번호 재질을 넣는다(DB 에 없는 번호면 그대로 둔다). mid 가 덱에 없는 번호면 다른 규칙이 맞았어도",
          "  [WARN] 한 줄로 그 규칙이 아무것도 바꾸지 않았다고 말한다(2026-12-23 — 전엔 다른 규칙이 맞으면 말이 없었다). 맞는 제목 · 파트가 없는 match · match_part 규칙과",
          "  target_pid(s) 가 고르지 않은 재질의 mid 규칙도 까닭과 함께 한 줄로 말한다(2026-12-26)",
          "match 만 적으면 재질(*MAT) 제목의 일부일치 — 파트 제목은 보지 않고(그것은 match_part) 글롭도 아니다. 한 재질에 여럿 맞으면 뒤에 적은 규칙이 이긴다",
          "match: \"*\"(all) 는 다른 규칙이 고르지 않은 재질에만 — 적은 차례와 상관없다(2026-12-23 · 사용자 결정 — 전엔 끝에 적은 * 가 앞에서 고른 재질의 "
          "카드 · mat_type · thermal 을 덮었다). match_part · mid 와 함께 적은 * 는 그 파트 · 그 번호의 규칙이다. all 은 어디서나 * 와 같고 대소문자를 가리지 않는다(2026-12-26 — 전엔 "
          "match_part 와 함께 적은 all 을 이름으로 읽어 이름에 all 이 든 DB 재질을 넣었다 · rc 0)",
          "★주 덱의 카드만 고친다 — 규칙에 맞는 재질 · 파트가 인클루드 파일에 있으면 두고 [WARN] 한 줄로 번호를 댄다(2026-12-23 — 전엔 match: \"*\" 도 말이",
          "  없었다). 함께 바꾸려면 flatten_includes: true. mid · target_pid 로 고른 것이 인클루드에만 있으면 예전처럼 rc 1",
          "match_part: *PART 제목 글롭 — 맞는 파트를 모두 새 MID 로 옮긴다(제목이 같은 파트들도 · 2026-12-23 — 전엔 그중 마지막 하나만). \"*A\" 는 A 로 끝나는 제목이다(전엔 「tape A」 와 안 맞았다)."
          " 제목이 빈 파트는 고르지 않고 [WARN] 한 줄로 PID 를 말한다",
          "  함께 적은 match 는 넣을 DB 재질의 이름이다 — DB 에 없는 이름이면 rc 1 · 출력 없음(2026-12-24 — 전엔 이름을 버리고 제목으로 자동 맞춤했다 · rc 0)",
          "  빈칸으로 나눈 토막마다 견준다(\"*E100* *CAM*\" 는 둘 다 품은 제목). 제목을 그대로 적은 것(\"Alu Frame\" · 대소문자 무시)도 맞는다",
          "  (2026-12-23 — 전엔 빈칸이 든 제목을 그대로 적으면 맞지 않았다). 짧은 카드 줄(왼쪽 맞춤 · 쉼표)과 옵션 꼴 *PART_CONTACT · _INERTIA … 의 파트도 고른다(2026-12-26)",
          "  match_part 만 적으면 그 파트가 쓰던 재질의 제목 · 번호로 자동 맞춤한다. 그 MID 를 다른 파트 · 층 · 인클루드도 쓰면 맞는 파트만 새 MID 로 옮기고, 아니면 번호를 그대로 둔다",
          "  (2026-12-26 — 전엔 나눠 쓰는 재질을 그 자리에서 바꿔 고르지 않은 파트의 재질까지 바뀌었다 · rc 0). 옛 MID 의 *MAT_ADD_* 는 베끼지 않고 [WARN] 으로 말한다",
          "MID 를 &변수 로 적은 파트도 *PARAMETER 의 값으로 그 재질의 파트로 센다(2026-12-26 — 전엔 TMID · 열팽창 · 감쇠 카드에서 말없이 빠졌다 · rc 0). 값이 하나로 정해지지 않으면 [WARN]",
          "match 가 DB 이름 · 태그와 글자 그대로 같으면(대소문자 무시) 제목 있는 재질 전부를 그 재질로 바꾼다 — 태그 유무와 상관없이 ·",
          "  제목 없는 재질은 MID 가 그 DB 열쇠일 때만(2026-12-05 · 사용자 결정 — 예전엔 태그가 빈 항목만 전부였다)",
          "damping_preset: smartphone_drop | smartphone_drop_aggressive | quasi_static | off (모르는 값은 rc=1)",
          "덱의 열 재질(*MAT_THERMAL_* · 번호 이름 *MAT_T01~T18)은 재질 블록이 아니다(첫 칸이 TMID · 2026-11-08) — 맞춘 MID 와 같은 번호의",
          "  열 카드는 둘 다 지운다. 예전엔 번호 이름을 그 MID 의 재질로 바꿔 써 같은 MID 가 둘이 되고 thermal: true 면 열 카드가 두 벌이었다",
          "thermal 이 꺼진 재질은 같은 번호 열 카드를 *PART TMID 가 가리키면 남긴다(2026-11-08 — 예전엔 지워 TMID 가 없는 열 재질을 가리켰다) ·",
          "  [matdb] kept thermal card TMID=n 으로 알린다(바꾸기 전 재질의 열 물성 — DB 것으로 바꾸려면 thermal: true)",
          "*PART TMID 가 가리키는 열 카드는 지우지 않는다 — thermal: true 라도 같은 번호 열 카드를 다른 MID 의 파트(인클루드 파트도)가 가리키거나",
          "  그 카드가 인클루드에 있으면 옛 카드를 두고 새 열 카드에 빈 TMID(가장 큰 것 + 1)를 주어 그 MID 의 파트 TMID 를 잇는다(11-08 S5 —",
          "  예전엔 그 카드를 바꿔 넣어 다른 파트의 열 물성이 조용히 바뀌었다)",
          "맞춘 재질은 그 MID 의 구조 재질 정의만 지우고 새 카드를 넣는다(2026-11-08) — 한 키워드 아래 쌓인 다른 재질은 둔다(예전엔 블록째 지워",
          "  쌓인 둘째 재질이 사라졌다). 쌓인 둘째 재질도 match · mid 로 고른다(2026-11-22)",
          "  한 벌의 카드 수를 모르는 재질이 쌓여 있어 가르지 못하거나 다른 파트의 재질까지 지우게 되면 rc 1 — 그 재질을 제 키워드로 뗀다(2026-12-26 — 전엔 건너뛰거나 함께 지웠다 · rc 0)",
          "★COMPOSITE 층 카드가 가리키는 MID 는 고아 재질로 지우지 않는다(D17 · 2026-12-04)",
          "★어느 *PART 묶음(옵션 *PART_CONTACT · *PART_INERTIA … · 인클루드 포함)이든 쓰는 MID 는 고아 재질로 지우지 않는다(2026-12-19 — 예전엔 그 파트만 쓰는 재질을",
          "  규칙이 있는 실행에서 지워 없는 MID 를 가리켰다 · rc 0). 아무 파트도 쓰지 않는 재질은 지우고 그 번호를 [matdb] 줄로 말한다(2026-12-26 — 전엔 글 없이 지웠다)",
          "★assemble — 같은 실행의 앞 op(offset · restack 층 …)이 덧붙인 *MAT · 새 파트의 *PART 도 읽고 바꾼다(2026-12-12 · 사용자 결정 Q2) — 덧붙인",
          "  블록을 첫 *END 앞에 넣은 한 덱으로 제목 · MID 규칙 · match_part · 감쇠(새 파트 포함) · 열 카드를 돌리고 제 자리로 되돌린다 · 넣는 카드",
          "  (열팽창 PID · 감쇠 세트)는 주 덱 첫 *END 앞 — 뒤 merge · restack 이 그 PID 를 옮기고 훑는다(11차 검토 D1 · 처음 판은 새 블록이라 못 봤다).",
          "  두 걸음과 블록마다 같고 블록 차례만 다를 수 있다. 전엔 주 덱 줄만 보아 층 재질 · 새 파트를 빼고 rc 0",
          "damping_target_freq_hz(damping_freq_hz) 의 음수는 쓰지 않는다 — 안 적은 것으로 보고 [WARN] 한 줄(2026-12-26 — 전엔 말없이 버렸다 · 산출은 그대로)"])
op("matswap", "재료·어셈블리", "MAT+HOURGLASS+CURVE+SECTION 번들을 파트에 통째로 교체", "재질교체 bundle rubber",
   "KooRemapper matswap <config.yaml>\nKooRemapper matswap <model.k> <bundle.k> <pid> <output.k>",
   needs=["examples/matswap/two_cubes.k", "examples/matswap/rubber.k"],
   files={"swap.yaml": """model: examples/matswap/two_cubes.k
output: two_cubes_rubber.k
swaps:
  - bundle: examples/matswap/rubber.k
    pid: 1
"""},
   cmds=["KooRemapper matswap swap.yaml"], outputs=["two_cubes_rubber.k"],
   notes=["★번들의 곡선이 받는 번호는 덱(인클루드까지)의 곡선 · 표 · 함수 가운데 가장 큰 번호 다음이다(2026-12-23 — 셋은 번호를 나눠 쓴다 Vol_I 17-98. 전엔 곡선만 세어 표 8 번이 있는 덱에 곡선 8 번을 냈다 · rc 0)",
          "  매개변수나 식으로 적은 번호(&LC1 · <LC1+1>)는 그 값으로, *DEFINE_TABLE_MATRIX 는 뒤에 짓는 곡선 번호(표 1000 의 4 행이면 1001 ~ 1004)까지 센다(2026-12-26 — 전엔 세지 않아",
          "  같은 번호를 또 냈다 · rc 0). 값을 읽지 못한 매개변수가 있으면 [WARN] 한 줄이 그 이름과 새 곡선 번호를 말한다",
          "  *DEFINE_TABLE_COMPACT 가 스스로 짓는 곡선은 매뉴얼에 번호 규칙이 없어(Vol_I 17-440) 세지 못한다 — 같은 [WARN] 으로 말한다",
          "번들은 *PARAMETER 로 &PID1 &MID1 &SECID1 &HGID1 &LCID1 자리표시를 쓰는 k 파일 (examples/matswap/rubber.k 형식). ID 는 충돌 없게 자동 부여",
          "  번호를 글자로 적은 곡선 · 표 · 함수는 그 번호 그대로 들어간다 — 덱에 같은 번호가 있으면 둘 다 남고 [WARN] 이 그 번호를 말한다(2026-12-26)",
          "  온전한 덱도 된다 — 머리(*KEYWORD · *TITLE)와 첫 *END 뒤는 넣지 않고 *END 뒤에 카드가 있으면 [WARN], *KEYWORD LONG=Y 번들은 rc 1(2026-12-26 — 전엔 산출 가운데에 섞였다)",
          "  새 MID 는 공용 재질 훑기 위로(2026-11-08) — 열 재질 TMID · *MAT_ADD_* 는 세지 않고 쌓인 재질 묶음은 센다. assemble 안이면 앞 op 이 낸 MID · SECID 도 피한다",
          "옛 MID 를 다른 파트가 안 쓰면 그 MID 의 구조 재질 정의만 지운다(2026-11-08) — 같은 번호 TMID 의 열 재질 · PID 꼴 덧붙임(*MAT_ADD_THERMAL_EXPANSION 등) ·",
          "  쌓인 다른 재질은 둔다(예전엔 첫 칸이 그 MID 인 *MAT_ 블록을 다 지웠다). 번들이 그 번호를 다시 받고 MID 꼴 덧붙임(*MAT_ADD_EROSION 등)은 새 재질에 붙는다",
          "  한 벌의 카드 수를 모르는 재질이 쌓인 블록에서 다른 파트의 재질까지 지우게 되면 rc 1 로 그 번호를 말한다(2026-12-26 — 전엔 함께 지웠다 · rc 0 · cclip 도 같다)",
          "mid 로 고르면 MID 를 &변수 로 적은 파트도 *PARAMETER 의 값으로 센다(2026-12-26 — 전엔 그 파트만 옛 재질로 남았다 · rc 0). 값이 하나로 정해지지 않으면 [WARN] 으로 말하고 둔다",
          "pids: [..] / swap_all: true 도 가능. PART 카드가 PID SECID MID 3필드뿐인 모델(generate box 출력 등)도 된다. 왼쪽으로 붙여 적은 카드는 고칠 때 카드 전체를 오른쪽으로 붙인다(2026-12-26)",
          "*PART · *DEFINE_CURVE 는 그 키워드의 칸 폭(LONG=Y · 끝의 `+` · `-` · 콤마)으로 읽고 빈 제목 줄도 제목으로 센다(2026-12-22 — 전엔 제목이 빈",
          "  *DEFINE_CURVE_TITLE 의 LCID 를 다시 냈고, *PART+ 가 같이 쓰는 재질 · 섹션을 지웠다 · rc 0)",
          "★COMPOSITE 층 카드(*ELEMENT_SHELL_COMPOSITE · *ELEMENT_TSHELL_COMPOSITE)가 가리키는 MID 도 쓰임으로 본다 — 지우지 않고 번들 재질에 새 MID 를 준다(D17)",
          "★바꾸지 않는 파트가 같이 쓰는 재질 · 섹션 · 모래시계는 두고 번들에 새 번호를 준다 — 옵션 꼴(*PART_CONTACT · _INERTIA …) · 층마다 재질을 적는 파트 · 인클루드의",
          "  파트 · assemble 의 앞 op 이 덧붙인 파트(extract_surface 의 셸 …)까지 센다(2026-12-26 — 전엔 주 덱의 맨 *PART 만 세어 그 파트의 *SECTION · *MAT 을 지웠고,",
          "  지운 MID 를 번들이 다시 받아 그 파트의 재질까지 바뀌었다 · rc 0). 옵션 꼴 파트도 바꿀 수 있다. 층마다 재질을 적는 파트는 rc 1 로 까닭을 말한다",
          "★번들 섹션의 차수가 파트 요소의 차수와 다르면 rc 1(2026-12-12 · 사용자 결정 F5-1) — 2차 요소(20 절점 육면체 · 10 절점 사면체 · 8 절점 사각 셸 …)가",
          "  든 파트에 1차 ELFORM(13 · 1 · 2 …) · 1차 요소만 든 파트에 2차 ELFORM(16 · 17 · 23 …) — 「파트(PID 1)는 20 절점 육면체 1 개 — 번들 섹션의",
          "  ELFORM(13)은 1차 공식이다 — 먼저 elform 으로 차수를 맞추거나 그 차수의 섹션이 든 번들을 쓰십시오」 · 산출 없음. 차수가 같으면 그대로 통째로 바꾼다 ·",
          "  mid 로 고르면(섹션을 둔다) 보지 않는다. YAML · 옛 자리 인자 꼴 · assemble 모두. 전엔 rc 0 으로 요소 카드와 어긋난 섹션을 썼다"])
op("assemble", "재료·어셈블리", "replace·squeeze·restack·update 등 여러 파트 연산을 순차 적용하고 초기응력 누적", "조립 복합 pipeline",
   "KooRemapper assemble <config.yaml> [--strict-no-write]",
   files=boxed({"asm.yaml": """base_model: box.k
output: box_assembled
operations:
  - type: squeeze
    target_pid: 1
    eps_x: 0.0
    eps_y: -0.01
    eps_z: 0.0
material:
  E: 210000.0
  nu: 0.3
"""}),
   cmds=[BOX_CMD, "KooRemapper assemble asm.yaml"], outputs=["box_assembled.k"],
   notes=["operations[].type 는 각 op 이름(replace squeeze restack offset disconnect update generate ...)",
          "★항목의 키는 어떤 차례로 적어도 같다 — type 이 첫 키가 아니어도 되고 대시만 있는 줄 다음에 키를 적어도 된다(2026-12-23 — 전엔 type 이 먼저가",
          "  아니면 rc 1, iga 의 targets · matdb 의 materials 는 대시 줄에 온 element_size · ir · mat_type …를 버렸다 · rc 0)",
          "★target_pid · target_pids 에 여럿을 적으면(2026-12-22 · 사용자 결정) — replace · squeeze · restack · indent · disconnect · offset · extract_surface · refine ·",
          "  split · formstrain · iga 는 적은 차례로 파트마다 돈다(같은 항목을 파트마다 하나씩 적은 것과 같은 산출 · 한 파트라도 멈추면 rc 1 · 출력 없음).",
          "  bend · warpage · wrap · merge · tet10 · hex20 · quad8 · tria6 · elform · fillet · cnrb2solid 는 고른 파트를 한 번에, matdb · matswap · hfdamp 는 고른",
          "  파트만. 전엔 replace · squeeze · restack · indent · disconnect · extract_surface 가 마지막 하나만 고쳤고, matdb · hfdamp 는 키를 말없이 버려 덱 전체를 바꿨다",
          "★덱에 없는 파트 번호가 하나라도 있으면 모든 단계가 rc 1 「<op>: PID N not found in model」 · 출력 없음(2026-12-22 · 사용자 결정) — 그 단계 시점의 덱으로",
          "  본다(앞 단계가 지은 파트는 있는 번호 · 요소를 모두 지운 파트는 *PART 카드가 남아도 없는 번호). 전엔 tet10 · hex20 · refine · split · fillet · wrap 이",
          "  아무것도 안 바꾸고 rc 0, bend · warpage · merge 가 섞인 번호를 말없이 건너뛰었다. load · boundary · rbe 의 part, contact 의 slave · master 도 같다",
          "★번호는 있는데 그 단계가 바꿀 꼴의 요소가 없는 파트(*PART 카드만 · 보 · 셸 파트에 건 tet10 …)는 [WARN] 한 줄이고 rc 는 그대로다(2026-12-22) — tet10 · hex20 ·",
          "  quad8 · tria6 · refine · split · wrap · fillet · formstrain · bend · warpage · merge · disconnect full",
          "★파트를 고르지 않는 단계에 적은 target_pid · target_pids 는 rc 1 「이 단계는 target_pid 를 쓰지 않는다」(2026-12-22 — 전엔 말없이 버렸다) — control ·",
          "  database · update · identity · strip · generate · battery · load · boundary · rbe · contact. 뒤 넷은 제 칸 이름(part · slave · master)을 알려 준다.",
          "  다른 이름 pid · pids 도 같다(2026-12-23 — 전엔 말없이 버렸다 · generate 의 pid 는 만들 파트의 번호)",
          "load · boundary · rbe · contact 단계는 제 목록(loads · boundaries · rbe · actions)이 없거나 비면 rc 1 · 출력 없음 — 단독 명령과 같다(2026-12-26 — 전엔 그 단계를",
          "  말없이 지나가 하중 · 구속 · 접촉이 없는 덱을 rc 0 으로 냈다)",
          "control 단계가 고칠 카드가 없으면(읽는 키가 없거나 모두 0 · 꺼짐) [WARN] 이 읽는 키를 말한다(2026-12-26 — 전엔 「0 control card(s) applied」 뿐 · rc 0 그대로)",
          "restack·merge 항목은 operations[] 안에 pid_refs: strict(기본) | warn 을 받는다 — 비운 PID 를 가리키던 자리를 못 옮기면 strict 는 rc=1(덱은 쓴다), warn 은 같은 보고에 rc=0. 자세한 것은 help restack·help merge",
          "replace 가 지운 절점을 `info --strict` 가 읽는 카드(세트 · SPC · 하중 · 초기 속도 · 이력 · PNODE · 좌표계 · 온도 · 구속 …)가 가리키면 rc 1",
          "  「replace: 지운 절점을 가리키는 카드 N줄이 남는다 …」 와 목록 · 출력 없음(인클루드 안까지 · 2026-12-21 · 12-22 사용자 결정 — 전엔 rc 0)",
          "  이름이 갈린 변종(_ID …) · 조인트 · 보 · 이산 · 안전띠 요소도 같다. 절점 칸을 읽지 못한 줄(& 칸 · *AIRBAG_ …)은 [WARN] 한 줄로 센다",
          "  세그먼트 하중 · 열 경계 · 리벳 · 일반 용접 · 센서 · CNRB 와 파트의 INERTIA NODEID … 도 제 절점 칸만 읽어 rc 1(2026-12-22 — 전엔 [WARN] 이거나 말이 없었다)",
          "★응력을 셀 재질을 못 찾으면 rc 1 · 출력 없음(squeeze · bend · indent stress: true · replace prestress: true · warpage prestress · 2026-12-23) — 맨 위",
          "  material:(E · nu), 파트의 재질(주 덱 · 인클루드 · 앞 단계가 더하거나 바꾼 것)에서 찾고, 글이 PID · MID · 까닭을 말한다. 전엔 응력이 없거나 0 인 덱을 rc 0 으로 냈다",
          "★replace 가 지운 요소를 가리키는 카드(초기 응력 · 초기 변형률 · 요소 세트 · 이력 …)가 덱 · 인클루드에 있으면 rc 1 「replace: 지운 요소(N 개 …)를 가리키는 카드가 있다」 와 목록 ·",
          "  출력 없음(2026-12-26 · refine 과 같은 읽기 — 전엔 없는 요소를 가리킨 덱을 rc 0 으로 냈다). 칸 뜻을 단정하지 못한 블록만 있으면 [WARN] 한 줄",
          MAT_RANGE + ". 응력을 세지 않는 단계는 묻지 않고 replace 는 파트의 재질이 온전하면 묻지 않는다. warpage 는 nu 가 0.5 를 넘거나 -1 이하면 rc 1",
          "replace 는 상세 메시를 1차 요소(코너)로 넣는다 — 대상 섹션이 2차 ELFORM 이면 rc 1 과 더할 elform 단계(target_elform 1 · 사면체면 10)를 말하고,",
          "  상세 메시가 2차 솔리드면 남는 중간절점 수를 [WARN] 한 줄로 센다(cleanup-nodes mode: safe 로 지운다 · 2026-12-23)",
          "  상세 메시에 그 파트의 *SECTION_SOLID 가 없어도 10 · 20 · 27 · 64 절점 카드는 섹션이 있을 때와 같게 코너만 넣는다(2026-12-26). 15 · 21 · 40 절점",
          "  솔리드는 코너의 차례를 몰라 섹션이 있든 없든 rc 1 이다(전엔 앞 여덟 칸을 코너로 넣어 비틀린 요소를 냈다 · rc 0)",
          "  prestress: true 인데 초기 응력을 셀 새 요소가 하나도 없으면(모두 뒤집혔거나 10 절점 사면체) rc 1 · 출력 없음(2026-12-26 — 전엔 [WARN] 뒤 응력 없는 덱 · rc 0)",
          "★replace 의 simple_bent(굽은 육면체 솔리드)는 그 윗면을 셸로 뽑아 쓴다 — 상세의 z = 0 이 그 면에 놓인다. 윗면이 한 장이 아니면 rc 1 · 사면체 · 쐐기 기준은",
          "  extract-surface 로 뽑아 shell_bent 로 준다. 2026-12-26 전엔 상세 메시 전체를 셸 하나에 뭉갠 덱을 rc 0 으로 냈다 — 그 산출은 다시 만든다",
          "  휜 판의 끝 벽은 셸에 넣지 않는다 — 한쪽 끝을 눕힌 호는 90°(휜 쪽 44 칸까지), 가운데가 z 축을 보는 호는 180° 까지(잰 범위).",
          "  아직 틀린다 — 48 칸으로 나눈 눕힌 90° 호(rc 1 또는 2.1% 줄어듦) · 오목한 쪽이 위인 150° 넘는 두꺼운 호(바깥 반지름이 두께의 두 배 밑 — 부피 1.4 ~ 2.1 배, [WARN]).",
          "  모서리를 둥글린 상자는 펴지지 않는다([WARN])",
          "--strict-no-write(또는 맨 위 strict_no_write: true · 2026-12-03) — strict 에서 못 옮긴 자리가 남으면 덱 · dynain · IGA 를 하나도 쓰지 않고 rc 1 ·",
          "  목록($ KOOREMAPPER-PIDREF)은 콘솔로. 그 자리를 낸 처리 바로 뒤에 멈춘다(뒤 처리가 battery 덱 같은 곁 파일을 쓰기 전 — 뒤에",
          "  pid_refs: warn 인 restack · merge · fillet 이 있으면 끝까지 간다). 앞 처리가 이미 쓴 곁 파일(battery 덱 · warpage 진단 셋)은 이 실행이",
          "  쓴 것만 지우고 「지움: <경로>」 로 적는다 — 진단 셋이 만든 폴더도 비면 지운다. 실행 전부터 있던 파일은 지우지 않고(덮어쓴 채)",
          "  「남김: <경로>」(2026-12-03 · 사용자 결정 — 전엔 남았다). 플래그로 돈 실행이 뒤 처리 실패 · 덱 쓰기 실패로 멈출 때도 같게 지운다",
          "  (2026-12-04 — 전엔 merge 실패 앞에 쓴 battery 덱이 남았다)",
          "output == base_model(in-place)은 assemble 만 받는다 — 다 읽은 뒤 덱만 그 자리에 쓴다. 인클루드 · 설정 · 처리의 입력",
          "  (detail_flat · dat_file · bundle · dynain …) · .dynain/IGA 곁 파일이 읽는 파일과 같으면 아무것도 쓰지 않고 rc 1(2026-11-07)",
          "루프 안에서 덱보다 먼저 쓰는 곁 파일(warpage debug 진단 · battery 덱)은 처리 전에 **모든** 처리의 입력과 견준다 —",
          "  예전엔 그때까지 읽은 입력과만 견줘 뒤 처리의 입력(update 의 dynain 등)을 덮을 수 있었다. 진단 셋끼리는 같아도 된다 —",
          "  같은 debug_prefix 의 warpage 둘은 뒤가 앞을 덮는다(2026-11-08 전엔 「같은 파일」 rc 1)",
          "  루프 안 쓰기가 있으면 덱 산출(<output>.k · .dynain)도 그 자리에서 입력과 견준다 — 2026-11-08 전엔 덱 쓰기에서야 보아",
          "  battery 덱 · 진단 셋을 써 둔 뒤 멈췄다. .dynain 은 이 실행이 쓸 때만(처리가 응력을 냈을 때) 견준다 — 루프 안 쓰기 직전마다",
          "  그때까지 응력이 났으면, 아니면 덱 쓰기에서. 문서의 map+prestress 고리 위 in-place(battery · warpage deform)는 막지 않는다",
          "그 곁 파일의 자리도 YAML 폴더 기준이다 — warpage 의 debug_prefix 는 이 YAML 폴더, battery 덱은 battery 설정의 output(그 설정",
          "  폴더 · 항목에 준 output 은 이 YAML 폴더). 주 덱의 *INCLUDE 는 주 덱 폴더 기준 이름(2026-11-07 전엔 작업 폴더 기준) —",
          "  주 덱 폴더가 링크면 실제 폴더 기준(2026-11-08 전엔 글자로만 세어 ../ 가 다른 곳에 닿았다)",
          "battery 항목은 덱 번호가 기존 모델(같은 실행의 앞 처리가 낸 번호까지 — boundary · rbe · load · contact 가 제 훑기로 낸 세트도",
          "  공용 커서에 오른다)과 실제로 겹치는 족만 기존 최대값 위로 옮긴다 — 그게 8칸 상한을 넘으면 통째로 들어가는 빈자리로,",
          "  겹치지 않는 족은 그대로(2026-11-08 — 예전엔 그대로 끌어와 겹쳤고, 그 뒤엔 늘 옮겨 큰 번호 덱이 rc 1). node_id_offset ·",
          "  elem_id_offset 을 주면 그 값(옮긴 번호가 기존 번호와 같거나 8칸 상한을 넘으면 rc 1) · use_include: false 면 주 덱에 펼친다",
          "  (battery 덱 파일 없음) · *INCLUDE_DYNAIN 을 끌어오는 battery(phase 2 · use_dynain)는 절점 · 요소를 옮겨야 할 때 거절",
          "  (그 dynain 은 다른 실행의 번호)",
          "battery 덱의 *CONTROL_* · *DATABASE_* · 고정구 · 경계조건 · 하중도 함께 실린다 — 주 덱에도 있으면 같은 제어 카드가 두 번일 수 있다",
          "  (고르지 않는다 · 어느 것을 남길지는 뒤에 정할 일 · help battery)",
          "맨 위에서만 읽는 키(strict_no_write · base_model · dynamic_relaxation · dynain_embed · flatten_includes)를 operations[] 항목 안에",
          "  두면 읽지 않고 「맨 위 키 X 는 operations[] 항목 안에서 읽지 않는다 — 맨 위로 옮겨라」 경고(rc 그대로 · 2026-12-04 — 전엔 경고",
          "  없이 버렸다). 경고는 설정 오류(rc 1)보다 먼저 찍는다",
          "모르는 명령줄 플래그(--strict-no-wirte 같은 오타)는 「Unknown option: X」 rc 1 — 전엔 YAML 이름으로 읽혀 엉뚱한 오류였다(2026-12-04 ·",
          "  restack · cnrb2spring · merge 도)",
          "같은 실행의 앞 op 이 더한 요소(쪼갠 자식 · 사면체 자식 · 맨 두께 셸의 자식 · disconnect full 이 같은 EID 로 다시 넣은 요소)는",
          "  split · fillet 의 야코비안 고침 · disconnect(full · czm · mefem)가 주 덱 요소처럼 다시 고친다 — 앞 산출 덱에 돌린 것(두 걸음)과 같다.",
          "  앞 세대는 덱에 남지 않고 손자도 부모의 변형 · 두께 셸을 받는다(2026-12-05 · δ8a — 전엔 split→split 이 두 세대를 다 써 요소가",
          "  겹쳤다 · rc 0). 앞 op 이 더한 요소를 refine · tet10 · extract_surface · convert · elform 이, 앞 op 이 차수를 바꾼 요소를",
          "  refine · elform · disconnect czm · mefem 이 고쳐야 하면 rc 1 「같은 실행의 앞 op(…)이 … assemble 을 둘로 나눠 돌리라」(2026-12-05 · F2-2) —",
          "  앞 op 이 이미 2차로 올린 요소는 convert 가 건너뛴다. 전엔 일부만 고친 덱이 rc 0(split → refine 「no eligible」 · quad8 → elform 2)",
          "  elform 의 「새 층」 은 앞 op 이 지은 새 파트(주 덱에 없는 PID)도 — 「전부」 · target_pid 둘 다(2026-12-12 · R4). 고칠 것이 없으면(건너뛰는",
          "  꼴 · 이미 그 ELFORM) 두 걸음과 같다. 전엔 새 파트 섹션을 그대로 둔 덱 rc 0 · 새 PID 지정은 「part 10 not found」",
          "  막지 않는 잇기(2026-12-09 · F3-1) — 두 걸음과 같은 산출을 내는 「앞 op 이 더한 요소 → disconnect czm · mefem」(예제 restack_czm.yaml) ·",
          "  「앞 op 이 차수를 바꾼 요소 → extract_surface」 는 rc 0 그대로",
          "  표에 없던 op 도 같다(2026-12-12 · F3-2) — 못 읽어 rc 1: restack · offset(더한 솔리드 · 차수) · boundary · load · rbe · merge · replace ·",
          "  warpage(deform 이면 차수도) · strip(요소 · 절점 키워드) · contact(detect · 세그먼트 · facing) · generate · hfdamp selective ·",
          "  squeeze(차수) · indent · bend · wrap · formstrain(더한 셸 — indent · bend deform 은 차수도). 읽는 것(더한 솔리드의 squeeze · indent ·",
          "  bend · wrap · 더한 셸의 offset · iga · update · battery)은 두 걸음과 같다",
          "  앞 op 이 지은 새 파트(주 덱에 없는 PID)를 찾지 못하는 formstrain · matswap · iga · offset 원천도 F2-2 rc 1 · strip 은 앞 op 이 덧붙인",
          "  카드(*MAT · *SECTION · *SET 블록 — 블록 안 키워드 줄 모두 · 2026-12-12 R5 — 전엔 첫 키워드만 보아 둘째(*PART · *MAT_ADD_EROSION)가 rc 0 으로",
          "  남았다)가 지울 키워드에 걸리면 rc 1. 앞 단계가 낸 초기 응력(*INITIAL_STRESS_SOLID · _SHELL — 따로 나가는 dynain 도)도 그렇다(2026-12-26 — 전엔 남은 채 rc 0 · 덱의 옛 응력만",
          "  지우려면 strip 을 응력 단계 앞에 둔다). strip 뒤의 op 은 남은 카드를 다시 읽어 지운 요소 · 절점 · 파트를 보지 않는다(2026-12-23 고침 —",
          "  전엔 *ELEMENT 를 지운 뒤 refine 이 그 요소를 되살렸다). 덧붙인 카드의 세트 · 곡선 · 접촉 번호는 load · contact · boundary · rbe 가",
          "  다시 내지 않는다(2026-12-12 · δ8a M16 — 전엔 offset(tied) 뒤 contact · load 가 SET_SEGMENT 1 · 2 를 또 냈다 · rc 0)",
          "disconnect 뒤도 같다(2026-12-22 · 사용자 결정) — mefem · czm(과 full 의 _ORTHO · _DOF)이 나눈 요소를 읽어야 하는 op 은 rc 1 · 파일 없음",
          "  「<op>: 같은 실행의 앞 op(disconnect mefem)이 절점을 나눈 요소 … assemble 을 둘로 나눠 … 돌리십시오」. 대상 파트에 있으면 squeeze · indent ·",
          "  refine · fillet · offset · extract_surface · bend/warpage deform · convert/elform(차수가 바뀔 때) · load · boundary · rbe · contact(면을 읽을 때),",
          "  맞닿았던 파트에 있어도 replace · restack · merge · disconnect(mefem 뒤 모든 모드 · czm 뒤 czm · mefem), 어디든 있으면 generate · strip *NODE.",
          "  그 밖(split · iga · update · battery · matswap · matdb · control …)은 두 걸음과 같다. 전엔 나누기 앞 연결을 읽어 rc 0 으로 다른 덱이었다",
          "_ORTHO 의 재질 방향(A · D)도 쌓인다 — 옮기는 op 은 앞 op 이 돌린 값에서 이어 돌리고, 앞 op 이 쪼개거나 다시 짠 자식(refine · split · fillet ·",
          "  restack · merge)도 부모의 지금 값을 받아 저마다 돈다. 뒤에 strip 이 와도 남는다(2026-12-23 — 전엔 strip 이 메시 카드를 지우면 돌린 값이 원문으로",
          "  돌아갔고, 쪼갠 뒤에 옮기면 자식의 A · D 가 안 돌았다 · 둘 다 rc 0)",
          "절점 자리도 쌓인다 — 뒤 op 은 앞 op(squeeze · bend · indent · fillet · warpage deform · update)이 옮긴 자리를 읽는다(2026-12-05 · δ8a —",
          "  전엔 여러 op 이 주 덱 원 자리를 읽어 squeeze 둘을 이으면 첫 옮김이 사라졌고 fillet 뒤 split · refine · convert · disconnect · restack 이",
          "  새 절점을 옛 자리에 지었다 · rc 0). cnrb2solid 도 지금 자리로 볼트를 짓는다(2026-12-12 · δ8a M15 — 전엔 bend 뒤 옛 구멍 자리 · rc 0)",
          "  면 · 법선 · 넓이 · 상자 · 곡률을 보는 자리도 같다(2026-12-23) — load 의 면과 넓이 · boundary · rbe 의 면과 주 절점 · contact 의 facing 과",
          "  맞닿음 찾기 · formstrain 의 곡률 · restack 의 direction auto. 전엔 이 자리들만 옮기기 전 면을 골라 두 걸음과 다른 덱이었다(rc 0)",
          "★fillet 의 매끄럽게(smooth_iter)는 육면체 · 쐐기와, 그 둘이 든 파트의 사면체까지 본다(2026-12-23) — 전엔 육면체만 세어 쐐기뿐인 파트는 하나도",
          "  옮기지 않았고, 섞인 파트는 쐐기 · 사면체 쪽 안쪽 절점과 맞닿은 면을 두었다. 옮기면 요소가 뒤집히는 절점은 그 자리에 둔다.",
          "  사면체뿐인 파트는 예전처럼 옮기지 않는다",
          "fillet 의 야코비안 고침이 변환 옵션 육면체(_H8TOH20 · _H8TOH27 · _H8TOH64)를 나눈 사면체 자식(_TET4TOTET10)은 새 파트 · 섹션으로 간다",
          "  (2026-12-05 · 사용자 결정) — 원 PID 마다 새 PID · SECID(덱에서 가장 큰 번호 다음 · 인클루드까지) · 섹션은 원 Card 1 사본에 ELFORM 17 ·",
          "  *PART 는 원 블록 사본(제목 뒤 _TET10 · MID 등 · 옵션 덧카드 그대로). 원 파트가 강체 · *PART_INERTIA 면 rc 1(fix_jacobian: false 나 그 파트 빼기)",
          "  원 PID 를 가리키던 카드에는 새 PID 를 더한다(G5) — 파트 세트(LIST 는 더하기 · COLUMN 은 줄 복제) · 접촉의 파트 직접 지정은 {원, 새} 새 세트로",
          "  STYP 3 → 2. 그 밖의 직접 참조 · *INCLUDE 는 $ KOOREMAPPER-PIDREF 에 적고 덱을 쓴 뒤 rc 1 — fillet 항목의 pid_refs: warn 이면 rc 0",
          "  &변수 로 적은 칸도 값으로 풀어 같게 다룬다(2026-12-28)",
          "★split · fillet(야코비안 고침)이 쪼개 지운 부모를 가리키는 카드(2026-12-12 · 사용자 결정 Q1) — 목록 멤버(*SET_SOLID · *SET_TSHELL)는 부모",
          "  자리에 자식 번호들(남은 자식은 그 블록 끝에 새 줄) · 요소 하나를 가리키는 칸(*DATABASE_HISTORY_SOLID · *DEFINE_ELEMENT_DEATH_SOLID ·",
          "  *INITIAL_STRESS_SOLID)은 rc 1 · 목록 · 칸 뜻을 단정하지 못한 블록(_GENERATE · *INITIAL_STRAIN_SOLID …) · 인클루드 안의 카드 · 자식 없이",
          "  지운 부모도 rc 1. refine · meshfix · 이월 적용은 K3(가리키면 rc 1) 그대로. 전엔 원문 그대로 실어 없는 요소를 가리키는 덱 rc 0",
          "★초기 응력을 낸 요소를 뒤 단계가 지우면 rc 1(2026-12-23) — squeeze · bend · indent · warpage · formstrain · wrap · replace 가 낸 응력의 요소를",
          "  refine · split · fillet(야코비안 고침) · restack · merge · replace · strip *ELEMENT 가 지우면 멈춘다 「<op>: 이 단계가 지운 요소 N 개 … 에 같은",
          "  실행의 앞 단계(1 단계 squeeze)가 낸 초기 응력이 있다 …」. 응력을 새 요소에 나눠 주지 않으니 나누는(지우는) 단계를 응력을 내는 단계보다 앞에 둔다.",
          "  전엔 dynain 이 없는 요소를 가리켰다(rc 0). restack · merge 의 pid_refs: warn 이면 [WARN] 만 낸다(응력은 그대로 — 두 걸음과 같다).",
          "  앞 단계가 지운 요소에 뒤 단계가 응력을 내도(restack → 대상 없는 formstrain) rc 1 · 지운 단계의 번호와 이름을 댄다",
          "  번호를 그대로 두는 disconnect · convert · elform 은 막지 않는다",
          "★정의되지 않은 절점(2026-12-14 · 11차 검토 D2) — split · refine · hex20 · tet10 · quad8 · tria6 · elform 올림의 대상 요소가 정의되지 않은",
          "  절점을 가리키면 rc 1 「<op>: 대상 요소가 정의되지 않은 절점 N 개를 가리킨다(첫째 절점 … · 요소 …) — 새 절점의 자리를 짐작하지 않는다 …」 ·",
          "  출력 없음. 펼치지 않은 인클루드의 *NODE 는 2026-12-19 부터 읽는다(펼친 덱과 같은 산출 · 겹친 번호 · 못 읽은 인클루드는 rc 1 · 인클루드에만",
          "  있는 절점을 옮기는 op 은 rc 1 「<op>: 옮길 절점 N 개가 인클루드 「f」 안에 정의돼 있다」). 전엔 split 이 미초기화 좌표(실행",
          "  마다 다름 · 자동 방향만 「cannot read node」 rc 1)를, 나머지가 원점 좌표의 새 절점을 지어 rc 0(조각 덱 examples/extract-parts/part2_include.k)",
          "★검토 결정(2026-12-19) — 옮기는 op 도 대상 절점을 못 찾으면 B2 까닭 글로 rc 1(Q1) · *KEYWORD 없는 인클루드는 주 덱 폭(Q2) ·",
          "  자리를 읽는 모든 op 이 겹친 번호(같은 파일 두 번 인클루드 포함)를 읽으면 쓰기 앞에 rc 1(Q4) · cnrb2solid · load · boundary · rbe ·",
          "  formstrain 은 대상 절점이 주 덱에 없으면 rc 1(Q5 · D8)",
          "★리더가 잃은 요소가 있는 base_model(셸 1 과 솔리드 1 처럼 같은 요소 번호 · 절점 칸이 모자란 카드 · 두 줄로 적은 *ELEMENT_TSHELL)은 rc 1 · 출력 없음(2026-12-23 — 전엔 그 요소를",
          "  지운 덱을 rc 0 으로 냈다 · DF-14 의 쓰기 거절을 이 길에도). 맨 앞의 항목이 strip 이면 이어진 strip 들이 끝난 뒤에 판정한다 — 셸을 지워 겹침이 없어지면 돈다",
          "★고칠 파트의 요소가 주 덱과 인클루드에 나뉘어 있으면 요소 · 절점을 고치는 항목은 rc 1 — 파일을 대고 flatten_includes: true 를 권한다(2026-12-23 —",
          "  전엔 주 덱의 것만 고쳤다). 파트를 적지 않은 때도 같다 · load · boundary · rbe · 카드만 다루는 항목은 예전 그대로",
          "★파트를 적지 않은 항목이 요소 · 절점을 파트째 고치는데(refine · convert · split · fillet · disconnect · bend · warpage · formstrain · 차수를 바꾸는 elform …) 요소가",
          "  인클루드에만 있는 파트가 있으면 rc 1(2026-12-23 · 사용자 결정) — 그 파일과 두 길(flatten_includes: true · target_pid)을 말한다. 전엔 [WARN] 만 냈다",
          "fillet 은 그 파트의 모든 솔리드로 겉면을 센다(2026-12-23 — 전엔 사면체를 빼고 세어 섞인 파트의 몸 안 절점을 겉 모서리로 보고 옮겼다)",
          "★새 절점의 부모 절점 규칙(2026-12-19 · 사용자 결정 K23) — convert 넷 · elform 올림 · refine · split 이 지은 새 절점은 그 처리가 끝날 때 부모(모서리 두 끝 ·",
          "  면 · 요소의 꼭짓점)가 모두 든 목록 절점 세트에 들고 *INITIAL_VELOCITY_NODE(부모 안 보간 · B4) · *BOUNDARY_SPC_NODE(함께 막은 자유도) 줄을 받는다 —",
          "  같은 실행의 앞 op 이 지은 새 절점이 부모면 차례대로 · 앞 op(boundary · rbe)이 덧붙인 세트도(뒤 op 이 지을 세트는 보지 않는다 — 두 걸음과 같다 ·",
          "  F3-2). *LOAD_NODE_SET 이 쓰는 세트 · GENERATE · 그 밖의",
          "  절점 줄 카드 · 펼치지 않은 인클루드의 세트는 그대로 + [WARN]. disconnect 의 사본(원 절점 하나 · A1) · restack 의 층 절점(기둥 두 끝 · A2)도 같은",
          "  규칙. 새 형상(offset · replace · cnrb2solid)은 넣지 않고 원천 참조가 있으면 경고 한 줄(A4 — 지운 절점을 가리키면 rc 1) · fillet 의 _H8TOH* → _TET4TOTET10 은 부모 절점이",
          "  세트 · SPC 에 있으면 경고 한 줄(A5 — LS-DYNA 가 지을 사면체 중간절점은 세트에 안 든다) · boundary · rbe2 는 2차 면의 중간절점도(D1)",
          "★겉면 열쇠(2026-12-19 · 사용자 결정 「계속 모두 고친다」) — 맞닿은 두 사면체(· 사면체와 쐐기)의 같은 삼각 면을 한 면으로 본다(설명서 §46.7). "
          "  전엔 그 안쪽 면을 겉면으로 두 번 세어 load · boundary · rbe · contact(as_segment) · extract_surface 가 안쪽 면을 골랐다(rc 0 · 사면체 메시일수록 크다 — tetramesh.k 겉면 15122 에 안쪽 면 23889)",
          "★12-20 고침(사용자 결정 Q1 · Q2 · Q3) — 「그 밖의 절점 줄 카드」 경고가 *CONSTRAINED_INTERPOLATION(ITYP 0 의 독립 · 종속 절점) ·",
          "  *INITIAL_TEMPERATURE_NODE · *BOUNDARY_TEMPERATURE_NODE · *LOAD_THERMAL_CONSTANT_NODE · _VARIABLE_NODE · *CONSTRAINED_LINEAR_GLOBAL · _LOCAL ·",
          "  *CONSTRAINED_SPOTWELD · *DATABASE_HISTORY_NODE_ID · _LOCAL 까지 본다(온도 카드는 경고만). *CONSTRAINED_INTERPOLATION ITYP 1 의 독립 절점 세트는",
          "  *LOAD_NODE_SET 처럼 그대로 + [WARN](넓히면 가중이 바뀐다). 넣은 새 절점이 그 세트 절점만으로 이룬 겉면 위가 아니면 그 수를 [WARN] 한 줄",
          "  (얇은 파트의 윗면 · 바닥 세트 — 그 파트의 꼭짓점을 모두 품은 덩어리 세트는 빼고 · 결정 G2). 매개변수(&) 세트 경고는 부모가 그 세트의 읽힌",
          "  멤버에 걸릴 때만 · 실행에 한 번. 전엔 이 카드들이 말 없이 지나갔다",
          "  (rc 0 — 보간 구속의 독립 절점 사이 새 절점 · 세트를 말 없이 넓혀 RBE3 가중이 바뀜)",
          STRESS_ONE_RUN])

# ── 하중·경계·접촉 ──
op("load", "하중·경계·접촉", "파트 면(방향/tied/세그먼트셋 선택)에 압력·힘 하중 + 곡선", "하중 pressure 압력 force",
   "KooRemapper load <config.yaml>",
   files=boxed({"load.yaml": """model: box.k
output: box_loaded.k
loads:
  - part: 1
    mode: pressure
    value: 1.0
    direction: [0, 0, 1]
    select: direction
    angle: 45.0
    curve:
      - [0.0, 0.0]
      - [0.001, 1.0]
      - [0.01, 1.0]
"""}),
   cmds=[BOX_CMD, "KooRemapper load load.yaml"], outputs=["box_loaded.k"],
   invariants={"box_loaded.k": {"keywords": ["*LOAD_SEGMENT_SET", "*DEFINE_CURVE"]}},
   notes=["★새 곡선 번호는 덱(인클루드까지)의 곡선 · 표 · 함수 가운데 가장 큰 번호 다음이다(2026-12-23 — 셋은 번호를 나눠 쓴다 Vol_I 17-98. 전엔 곡선만 세어 표 8 번이 있는 덱에 곡선 8 번을 냈다 · rc 0)",
          "  매개변수나 식으로 적은 번호(&LC1 · <LC1+1>)는 그 값으로, *DEFINE_TABLE_MATRIX 는 뒤에 짓는 곡선 번호(표 1000 의 4 행이면 1001 ~ 1004)까지 센다(2026-12-26 — 전엔 세지 않아",
          "  같은 번호를 또 냈다 · rc 0). 값을 읽지 못한 매개변수가 있으면 [WARN] 한 줄이 그 이름과 새 곡선 번호를 말한다",
          "  *DEFINE_TABLE_COMPACT 가 스스로 짓는 곡선은 매뉴얼에 번호 규칙이 없어(Vol_I 17-440) 세지 못한다 — 같은 [WARN] 으로 말한다",
          "part 에 덱에 없는 파트 번호를 적으면 rc 1 · 출력 없음(2026-12-22 — 전엔 면이 없다는 경고 뒤 하중 없는 덱을 rc 0 으로 냈다)",
          "mode: pressure | normal_pressure(direction 없이 노출면 전체) | force(총 힘 N 을 투영면적으로 나눠 압력화)",
          "★작은 압력도 그대로 적는다(2026-12-23 — 전엔 소수 네 자리라 0.5 N ÷ 10500 mm2 가 0.0000 이 됐고, SF 의 0 은 기본값 1.0 이라 압력 1.0 이 걸렸다)",
          "★적은 방향의 면만(2026-12-23 · 사용자 결정) — 솔리드 · 두께 셸은 바깥 법선이 direction 과 angle 안인 면만 고른다([0, 0, 1] 은 윗면 · [0, 0, -1] 은 아랫면). 셸은 감김에 따라 법선이 뒤집힐 수 있어 양쪽을 본다. 맞는 면이 없으면 rc 1 · 출력 없음 — 반대 방향의 면 수도 말한다(전엔 마주 보는 두 면을 다 골라 압력의 합이 0 이었고 총 힘은 절반만 걸렸다 · 맞는 면이 없으면 하중 없는 덱을 rc 0). 솔리드 · 두께 셸에서 양의 압력은 고른 면을 안쪽 — direction 의 반대쪽 — 으로 누른다",
          "★셸은 direction 이 아니라 요소의 감김을 따라 눌린다 — 양의 압력은 셸 법선(N1→N2→N3 의 오른손 방향)의 반대쪽이다. 감김이 뒤집힌 셸은 direction 쪽으로 눌리고, "
          "한 파트에 감김이 섞이면 압력이 서로 지워진다(걸기 전에 법선을 맞춘다)",
          "select: direction(바깥 법선이 direction 과 angle 안인 면) | tied(이 파트가 든 tied 접촉의 면 — 이 파트 쪽만) | set(기존 *SET_SEGMENT, set_id 필요)",
          "★select: tied 는 접촉 · 세트를 contact op 과 같은 정본으로 읽는다(_MPP · 파트 세트 · LONG · + - % · 콤마) · contact_id 는 ID 카드의 CID",
          "  (그 CID 가 없으면 덱에서 몇째 *CONTACT) · 없는 번호 · tied 가 아닌 접촉 · 면 0 개는 rc 1(2026-12-22 — 전엔 면 0 개인 세트를 rc 0 으로 냈다)",
          "★제 파트 쪽만(2026-12-23 · 사용자 결정) — 세그먼트 세트로 걸린 tied 접촉은 두 세트 가운데 part 로 적은 파트의 면에만 건다(압력 10 이면 합이 -10). "
          "같은 면은 한 번이다. 두 세트에 그 파트의 면이 없거나 direction 에 맞는 면이 다른 파트 쪽에만 있으면 rc 1 · 출력 없음"
          "(전엔 맞붙은 두 파트의 면에 모두 걸어 합이 0 이었다)",
          "★select: tied 의 압력 부호(2026-12-23) — 접촉의 세그먼트를 어느 쪽으로 감았든 솔리드 · 두께 셸의 면은 바깥 법선으로 맞춰 낸다(양의 압력은 그 면을 안쪽으로 누른다). "
          "전엔 감김을 그대로 옮겨 안쪽으로 감은 면이 당겨졌다. 셸은 적힌 감김 그대로다",
          "항목의 키는 어느 줄에 두어도 같게 읽는다(2026-12-13) — 대시 줄(- direction: …)도. 예전엔 대시 줄에서 몇 키만 읽어 첫 줄의 direction · curve · angle 을 말없이 버렸다",
          "direction 는 괄호 목록 꼴로 수 셋([x, y, z]) — 괄호가 아니거나 빈 목록 · 원소 수가 틀리면 「direction 를 수 목록으로 읽지 못했다」 rc 1(2026-12-13 · 사용자 결정 Q5 · YAML null(key: · ~)도 rc 1 — 전엔 말없이 버렸다)",
          "curve 항목 는 괄호 목록 꼴로 수 둘([t, v]) — 괄호가 아니거나 빈 목록 · 원소 수가 틀리면 「curve 항목 를 수 목록으로 읽지 못했다」 rc 1(2026-12-13 · 사용자 결정 Q5 · YAML null(key: · ~)도 rc 1 — 전엔 말없이 버렸다)",
          "★주 덱에 없는 대상 절점(2026-12-19 · 검토 결정 Q5 · Q4) — 대상 파트(이름으로 고르면 모든 파트) 요소의 절점이 주 덱에 없으면 rc 1",
          "  「load: PID p 의 요소가 가리키는 절점 N 개가 주 덱에 없다 …」 · 겹친 번호도 rc 1 · 출력 없음(전엔 면을 빠뜨리거나 0 개 적용 rc 0) ·",
          "  flatten_includes: true 로 펼치면 지나간다",
          "★주 덱과 인클루드에 요소가 나뉜 파트(2026-12-23) — 두 쪽 요소를 모아 겉면을 정한다. 전엔 주 덱 쪽 요소만 보아 파트 안쪽 이음매에 하중을 걸거나 힘을 좁은 넓이로 나눴다(rc 0)",
          "★겉면 열쇠(2026-12-19 · 사용자 결정 「계속 모두 고친다」) — 맞닿은 두 사면체(· 사면체와 쐐기)의 같은 삼각 면을 한 면으로 본다(설명서 §46.7). "
          "  전엔 그 안쪽 면을 겉면으로 두 번 세어 압력 세그먼트가 안쪽 면에도 걸렸다(rc 0 · 사면체 메시일수록 크다 — tetramesh.k 겉면 15122 에 안쪽 면 23889)",
          "part 에 이름을 적으면 제목에 그 글이 든 첫 파트다(대소문자 무시 · 주 덱). 한 *PART 아래 쌓인 파트 · 옵션이 붙은 카드 · *PART + 도 본다(2026-12-26 — 전엔 키워드의 첫 파트만 보았다)"])
op("boundary", "하중·경계·접촉", "파트 면을 골라 SPC 구속", "구속 spc 경계조건 fixed",
   "KooRemapper boundary <config.yaml>",
   files=boxed({"bc.yaml": """model: box.k
output: box_bc.k
boundaries:
  - part: 1
    dof: xyz
    direction: [0, 0, -1]
    select: direction
    angle: 45.0
"""}),
   cmds=[BOX_CMD, "KooRemapper boundary bc.yaml"], outputs=["box_bc.k"],
   invariants={"box_bc.k": {"keywords": ["*BOUNDARY_SPC_SET", "*SET_NODE"]}},
   notes=["part 에 덱에 없는 파트 번호를 적으면 rc 1 · 출력 없음(2026-12-22 — 전엔 면이 없다는 경고 뒤 구속 없는 덱을 rc 0 으로 냈다)",
          "dof: all(여섯 자유도) · x y z 의 글자 모음(xyz · xz · z … — 차례는 상관없다, zx = xz) · rx · ry · rz · custom(dofx ~ dofrz 를 1 · 0 으로). "
          "그 밖의 낱말은 rc 1 · 출력 없음 — 받는 낱말을 말한다(2026-12-23 — 전엔 모르는 낱말이 여섯 자유도를 모두 고정했다 · rc 0)",
          "★dof 없이 dofx ~ dofrz 만 적으면 적은 대로만 고정한다(dof: custom 과 같다 · 2026-12-23 — 전엔 칸을 버리고 여섯을 모두 고정했다 · rc 0). dof 도 칸도 없으면 all.",
          "  dof: xyz 처럼 다른 낱말과 어긋나는 칸은 쓰지 않고 [WARN] 한 줄 · 고정하는 자유도가 하나도 없어도 [WARN]",
          "  dofx ~ dofrz 는 1 · 0 뿐이다 — 그 밖의 수는 rc 1 · 출력 없음(2026-12-26 — 전엔 5 · -1 도 SPC 카드에 그대로 적었다 · rc 0)",
          "boundaries 가 없거나 비면 rc 1(2026-12-23 · assemble 안에서도 2026-12-26 — 전엔 덱을 그대로 쓰고 rc 0)",
          "★적은 방향의 면만(2026-12-23 · 사용자 결정) — 솔리드 · 두께 셸은 바깥 법선이 direction 과 angle 안인 면만 고른다([0, 0, 1] 은 윗면 · [0, 0, -1] 은 아랫면). 셸은 감김에 따라 법선이 뒤집힐 수 있어 양쪽을 본다. 맞는 면이 없으면 rc 1 · 출력 없음 — 반대 방향의 면 수도 말한다(전엔 마주 보는 두 면을 다 골라 반대쪽 면까지 구속했다 · 맞는 면이 없으면 구속 없는 덱을 rc 0)",
          "select: direction(바깥 법선이 direction 과 angle 안인 면) | all(파트 노출면 전체) | set(기존 *SET_NODE, set_id 필요) "
          "— load 의 select(direction|set|tied)와 값이 다르다",
          "output 은 필수 — 빼면 예전엔 model 자리에 그대로 덮어썼다(rc 0). 2026-11-07 부터 rc 1",
          "항목의 키는 어느 줄에 두어도 같게 읽는다(2026-12-13) — 대시 줄(- direction: …)도. 예전엔 대시 줄에서 몇 키만 읽어 첫 줄의 direction · curve · angle 을 말없이 버렸다(boundary 는 방향 영벡터로 면을 골랐다)",
          "direction 는 괄호 목록 꼴로 수 셋([x, y, z]) — 괄호가 아니거나 빈 목록 · 원소 수가 틀리면 「direction 를 수 목록으로 읽지 못했다」 rc 1(2026-12-13 · 사용자 결정 Q5 · YAML null(key: · ~)도 rc 1 — 전엔 말없이 버렸다 — direction: z 는 방향 영벡터로 면을 골랐다)",
          "★주 덱에 없는 대상 절점(2026-12-19 · 검토 결정 Q5 · Q4) — 대상 파트(이름으로 고르면 모든 파트) 요소의 절점이 주 덱에 없으면 rc 1",
          "  「boundary: PID p 의 요소가 가리키는 절점 N 개가 주 덱에 없다 …」 · 겹친 번호도 rc 1 · 출력 없음(전엔 면을 빠뜨리거나 0 개 적용 rc 0) ·",
          "  flatten_includes: true 로 펼치면 지나간다",
          "★주 덱과 인클루드에 요소가 나뉜 파트(2026-12-23) — 두 쪽 요소를 모아 겉면을 정한다. 전엔 주 덱 쪽 요소만 보아 파트 안쪽 이음매의 절점을 구속했다(rc 0)",
          "★2차 요소 면의 중간절점(2026-12-19 · 사용자 결정 D1) — 고른 면이 20 절점 육면체 · 10 절점 사면체 · 8 · 6 절점 셸(덱의 2차 카드 · 같은",
          "  실행의 앞 op 이 올린 요소)의 면이면 그 면 모서리의 중간절점도 SPC 세트에(글 「nodes=N (2차 중간절점 M 포함)」 · 두 걸음과 같다).",
          "  27 · 64 절점은 넣지 않는다. 전엔 코너만 넣어 2차 덱의 고정 면 중간절점이 풀렸다(rc 0). 덱의 10 절점 사면체는 매뉴얼 차례로 고른다",
          "  (2026-12-22 — N8 = 2-4 · N9 = 3-4 · N10 = 1-4 · 전엔 면 밖의 중간절점이 들 수 있었다). 고른 파트에 옛 차례(convert 앞 판)로 적힌",
          "  요소가 있으면 rc 1 · 산출 없음 — convert tet10 을 먼저 돌려 바로잡는다(select: set 은 그대로 · 사용자 결정 12-22)",
          "★겉면 열쇠(2026-12-19 · 사용자 결정 「계속 모두 고친다」) — 맞닿은 두 사면체(· 사면체와 쐐기)의 같은 삼각 면을 한 면으로 본다(설명서 §46.7). "
          "  전엔 그 안쪽 면을 겉면으로 두 번 세어 방향 고르기가 안쪽 면을 골랐다(두 사면체 -z 45° 에 안쪽 면 1-2-3)(rc 0 · 사면체 메시일수록 크다 — tetramesh.k 겉면 15122 에 안쪽 면 23889)",
          "part 에 이름을 적으면 제목에 그 글이 든 첫 파트다(대소문자 무시 · 주 덱). 한 *PART 아래 쌓인 파트 · 옵션이 붙은 카드 · *PART + 도 본다(2026-12-26 — 전엔 키워드의 첫 파트만 보았다)"])
op("rbe", "하중·경계·접촉", "파트 면에 RBE2(CNRB)/RBE3(INTERPOLATION) 강체 요소", "rbe2 rbe3 spider 강체요소",
   "KooRemapper rbe <config.yaml>",
   files=boxed({"rbe.yaml": """model: box.k
output: box_rbe.k
rbe:
  - part: 1
    select: direction
    direction: [0, 0, 1]
    angle: 45.0
    type: rbe3
    mode: spider
"""}),
   cmds=[BOX_CMD, "KooRemapper rbe rbe.yaml"], outputs=["box_rbe.k"],
   notes=["part 에 덱에 없는 파트 번호를 적으면 rc 1 · 출력 없음(2026-12-22 — 전엔 면이 없다는 경고 뒤 강체 요소 없는 덱을 rc 0 으로 냈다)",
          "rbe: 목록이 없거나 비면 rc 1(2026-12-23 · assemble 안에서도 2026-12-26 — 전엔 덱을 그대로 쓰고 rc 0)",
          "mode: spider(면 전체 중심 1개) | face(면마다)",
          "type: rbe2(강체) | rbe3(보간 · 기본) — 그 밖의 낱말은 rc 1 · 출력 없음(2026-12-23 — 전엔 rbe3 이 아니면 RBE3 같은 낱말도 모두 rbe2 로 묶었다 · rc 0)",
          "select: direction | all(파트 노출면 전체) — boundary 와 달리 set 은 없다",
          "★적은 방향의 면만(2026-12-23 · 사용자 결정) — 솔리드 · 두께 셸은 바깥 법선이 direction 과 angle 안인 면만 고른다([0, 0, 1] 은 윗면 · [0, 0, -1] 은 아랫면). 셸은 감김에 따라 법선이 뒤집힐 수 있어 양쪽을 본다. 맞는 면이 없으면 rc 1 · 출력 없음 — 반대 방향의 면 수도 말한다(전엔 마주 보는 두 면을 다 골라 반대쪽 면까지 묶었다 · 맞는 면이 없으면 강체 요소 없는 덱을 rc 0)",
          "output 은 필수 — 빼면 예전엔 model 자리에 그대로 덮어썼다(rc 0). 2026-11-07 부터 rc 1",
          "항목의 키는 어느 줄에 두어도 같게 읽는다(2026-12-13) — 대시 줄(- direction: …)도. 예전엔 대시 줄에서 몇 키만 읽어 첫 줄의 direction · curve · angle 을 말없이 버렸다",
          "direction 는 괄호 목록 꼴로 수 셋([x, y, z]) — 괄호가 아니거나 빈 목록 · 원소 수가 틀리면 「direction 를 수 목록으로 읽지 못했다」 rc 1(2026-12-13 · 사용자 결정 Q5 · YAML null(key: · ~)도 rc 1 — 전엔 말없이 버렸다)",
          "★주 덱에 없는 대상 절점(2026-12-19 · 검토 결정 Q5 · Q4) — 대상 파트(이름으로 고르면 모든 파트) 요소의 절점이 주 덱에 없으면 rc 1",
          "  「rbe: PID p 의 요소가 가리키는 절점 N 개가 주 덱에 없다 …」 · 겹친 번호도 rc 1 · 출력 없음(전엔 면을 빠뜨리거나 0 개 적용 rc 0) ·",
          "  flatten_includes: true 로 펼치면 지나간다",
          "★주 덱과 인클루드에 요소가 나뉜 파트(2026-12-23) — 두 쪽 요소를 모아 겉면을 정한다. 전엔 주 덱 쪽 요소만 보아 파트 안쪽 이음매의 절점을 묶었다(rc 0)",
          "★2차 요소 면의 중간절점(2026-12-19 · 사용자 결정 D1) — rbe2(CNRB)는 고른 면의 중간절점도 세트에(주 절점 자리는 코너로) · rbe3 은 독립",
          "  절점을 그대로 두고 [WARN] 「rbe3(PID P)의 독립 절점에 고른 면의 2차 중간절점 N 개를 넣지 않았다(넣으면 독립 절점의 가중이 바뀐다)」",
          "  고른 파트에 옛 차례(N8 ~ N10 — 2026-12-22 앞 판의 convert)로 적힌 10 절점 사면체가 있으면 rbe2 는 rc 1 · 산출 없음 — convert tet10 을 먼저",
          "  돌려 바로잡는다(rbe3 은 중간절점을 안 써 그대로 · 사용자 결정 12-22)",
          "★겉면 열쇠(2026-12-19 · 사용자 결정 「계속 모두 고친다」) — 맞닿은 두 사면체(· 사면체와 쐐기)의 같은 삼각 면을 한 면으로 본다(설명서 §46.7). "
          "  전엔 그 안쪽 면을 겉면으로 두 번 세어 face 꼴이 안쪽 면마다 구속을 지었다(rc 0 · 사면체 메시일수록 크다 — tetramesh.k 겉면 15122 에 안쪽 면 23889)",
          "part 에 이름을 적으면 제목에 그 글이 든 첫 파트다(대소문자 무시 · 주 덱). 한 *PART 아래 쌓인 파트 · 옵션이 붙은 카드 · *PART + 도 본다(2026-12-26 — 전엔 키워드의 첫 파트만 보았다)"])
op("cnrb2spring", "하중·경계·접촉", "CNRB 체결점을 두 강체 + 유격 discrete beam 조인트로 분할",
   "볼트 유격 gap clearance 나사 체결 스프링 discrete beam 측면낙하",
   "KooRemapper cnrb2spring <config.yaml> [--strict-no-write]",
   needs=["examples/cnrb2spring/two_plate_bolt.k"],
   files={"spring.yaml": """model: examples/cnrb2spring/two_plate_bolt.k
output: two_plate_bolt_spring.k
axis: z
gap: 0.1
k_engage: 1.0e5
k_axial: 1.0e7
k_rot: 1.0e7
curve_range: 1.0
target_pids: [1201]
node_id_start: 90000001
elem_id_start: 9900001
card_id_start: 990001
pid_refs: strict
"""},
   cmds=["KooRemapper cnrb2spring spring.yaml"], outputs=["two_plate_bolt_spring.k"],
   invariants={"two_plate_bolt_spring.k": {"keywords": ["*ELEMENT_BEAM", "*SECTION_BEAM",
                                                        "*MAT_NONLINEAR_ELASTIC_DISCRETE_BEAM",
                                                        "*DEFINE_COORDINATE_SYSTEM", "*DEFINE_CURVE"]}},
   notes=["★곡선이 쓸 번호대(card_id_start)가 덱의 표(*DEFINE_TABLE*) · 함수(*DEFINE_FUNCTION*) 번호와 겹쳐도 rc 1 · 출력 없음(2026-12-23 — 셋은 번호를 나눠 쓴다 Vol_I 17-98. 전엔 곡선끼리만 견줬다)",
          "  매개변수로 적은 번호의 값 · *DEFINE_TABLE_MATRIX 가 짓는 곡선 번호와도 견준다(2026-12-26). 값을 읽지 못한 매개변수 · *DEFINE_TABLE_COMPACT 가 짓는 곡선(번호 규칙이 매뉴얼에 없다)은 [WARN] 한 줄",
          "CNRB 하나를 Side A/B 두 강체로 쪼개고 같은 자리에 둔 팬텀 노드 2개를 제로길이 discrete beam"
          "(*SECTION_BEAM ELFORM=6 + *MAT_NONLINEAR_ELASTIC_DISCRETE_BEAM) 하나로 잇는다."
          " 원 CNRB 와 그 *SET_NODE_LIST 는 통째로 지운다.",
          "축 분리는 *DEFINE_COORDINATE_SYSTEM 이 세운다 — 로컬 r=axis(k_axial), s·t=전단(±gap 유격)."
          " 제로길이라 상대변위가 아무리 커져도 r/s/t 가 섞이지 않는다.",
          "axis 는 필수다(auto 없음). 두 파트 간격의 최대 성분과 다르면 [WARN] 만 내고 계속한다.",
          "k_rot 은 회전 3자유도 강성이다(기본 1.0e7 N*mm/rad). 0 으로 두면 회전을 풀지만 원 CNRB 와 달라진다.",
          "gap·k_engage·k_axial·k_rot 는 실측이 아닌 가정값이다 — 기본값을 쓰면 콘솔에 그 사실을 알린다.",
          "새 ID 는 고정 번호대(노드 9000만·요소 990만·카드 99만)다. 원본과 겹치면 조용히 밀지 않고 rc=1 이다.",
          "  재질 번호대는 공용 재질 훑기로 견준다(2026-11-08) — 열 재질의 TMID 는 MID 가 아니고(예전 거짓 겹침) 쌓인 재질 묶음의 MID 는 센다",
          "CNRB 가 잇는 두 파트는 요소 연결성으로 판정한다. 세트 안의 '*NODE 에 없는 ID' 는 제외하고 몇 개인지 알린다.",
          "pid_refs: strict(기본)에서 지운 CNRB 의 PID · SID 를 가리키는 자리가 남으면 원래부터 아무것도 쓰지 않고 rc 1 이다. 둘 다 &변수 로 적어도 찾는다(PID 는 2026-12-28 부터).",
          "  --strict-no-write(또는 strict_no_write: true · 2026-12-03)를 주면 그 목록($ KOOREMAPPER-PIDREF · SETREF)을 콘솔로 다 낸다",
          "★절점의 파트 · 쓰인 EID 는 격자 족(솔리드 · 셸 · 두께 셸 — _ORTHO · _DOF · 2차 · COMPOSITE 까지)을 정본 걸음으로 읽는다(2026-12-04 —",
          "  전엔 토큰 수로 갈라 그 블록이 있으면 「다룰 수 없는 요소 카드 배치」 로 덱 전체를 거절했다). 줄 수를 모르는 꼴(_COMPOSITE_OFFSET …)은 거절"])
op("contact", "하중·경계·접촉", "접촉 정의 분석·생성·자동감지·변환·수정·삭제를 한 YAML 로 순차 실행", "접촉 contact tied detect",
   "KooRemapper contact <config.yaml>",
   files=boxed({"contact.yaml": """model: box.k
output: box_contact.k
contacts:
  - action: analyze
  - action: create
    type: automatic_single_surface
    slave: { pid: 1 }
    friction: 0.2
    title: Self_Contact
"""}),
   cmds=[BOX_CMD, "KooRemapper contact contact.yaml"], outputs=["box_contact.k"],
   notes=["slave · master 의 pid · pids 에 덱에 없는 파트 번호가 하나라도 있으면 rc 1 · 출력 없음(2026-12-22 — 전엔 없는 파트를 가리키는 접촉을 rc 0 으로 썼다)",
          "  못 읽은 인클루드(없는 파일 · *INCLUDE_TRANSFORM)가 있는 덱은 그 안의 파트일 수 있어 멈추지 않고 [WARN] 을 남긴다",
          "action: analyze | create | detect | convert | modify | remove",
          "create 의 type: 짧은 이름(auto automatic tied tied_thermal thermal tiebreak mortar tied_mortar single eroding forming) "
          "또는 *CONTACT_ 뒤 전체 키워드. 아는 키워드 밖이면 막지 않고 경고 후 그대로 쓴다 — 단 필수 카드(Card 4 · THRM)를 "
          "KooRemapper 가 못 쓰는 형(TIEBREAK_USER · THERMAL_FRICTION · DRAWBEAD · CONSTRAINT_ …)은 rc=1 로 거절한다",
          "카드 순서는 매뉴얼대로(2026-10-23) — ID → MPP → Card 1·2·3 → Card 4(TIEBREAK · ERODING) · THRM 1 → 선택 카드 A~G. "
          "빈 줄도 카드 · 쉼표 줄은 자유 형식 · tiebreak 는 option(1 = 영구 고착, 2+ = 파손 — nfls · sfls 도) 필수",
          "카드 칸 값은 준 것만 쓰고(음수도 그대로) 반올림하지 않는다. 숫자로 못 읽는 값은 rc=1",
          "  friction: -1 은 *PART_CONTACT 의 마찰 · -2 는 *DEFINE_FRICTION 표(표가 여럿이면 번호를 fd 에)다. assemble 의 contact 도 그대로 적는다",
          "  (2026-12-23 — 전엔 assemble 이 음수를 모두 FS 0 으로 적었다 · rc 0)",
          "전체 자동: action: detect, scope: all, tolerance: 0.1, auto_create: true",
          "  exclude 만 적고 scope · include · slave · master 를 빼면 나머지 모든 파트끼리다 — assemble 과 같다(2026-12-23 — 전엔 접촉을 만들지 않고 rc 0)",
          "  include 는 고른 파트와 나머지 모든 파트의 쌍이다 — assemble 도 같다(2026-12-26 — 전엔 고른 파트끼리만 견주었다 · rc 0). 옵션 꼴 파트(*PART_CONTACT …)도 고른다",
          "  slave 와 master 를 짚으면 그 쌍만 본다 — 함께 적은 scope · include · exclude · skip_existing · subtract_existing 은 쓰지 않고 [WARN] 으로 말한다(2026-12-26 —",
          "  전엔 짚은 쌍을 말없이 버리고 다른 쌍에 접촉을 만들었다 · rc 0)",
          "  pids 로 묶은 파트는 한 몸으로 보고 겉면을 뽑는다 — 솔리드에 입힌 셸(절점을 나눈다) · 같은 자리에 겹친 셸은 한 장으로 남는다(2026-12-28 — 전엔 그 자리의 면이 다 없어졌다 · rc 0)",
          "  닫힌 셸은 법선이 안쪽을 보아도 옆면을 빼고 고른다(2026-12-28 — 전엔 뒤집힌 상자의 옆면이 접촉에 남았다)",
          "  tolerance 보다 멀리 떨어진 면은 들지 않고 단독과 assemble 이 같은 면을 고른다(2026-12-28 — 전엔 요소 크기가 크게 다른 덱에서 달랐다). 엇갈려 지나가는 두 면은 닿은 것이다",
          "  틈이 tolerance 와 꼭 같은 면도 닿은 것이다(2026-12-28 — 전엔 좌표의 반올림에 따라 말없이 빠졌다. 층의 틈이 모두 0.1 인 덱에서 일부 층에만 접촉이 생겼다 · rc 0)",
          "  닿은 두 파트의 휜 자리(감긴 층)는 틈이 tolerance 를 조금 넘은 조각도 담는다 — 상대의 어느 면을 넓힌 평면에서 tolerance 안이고 겹칠 때",
          "  코너 차례를 모르는 2차 솔리드(ELFORM 25 ~ 28)를 slave · master · include 로 짚으면 rc 1, 훑기만 했으면 그 파트를 빼고 [WARN](2026-12-26)",
          "  파트를 고르는 말이 없거나 slave · master 가운데 한쪽뿐이면 rc 1(2026-12-26 — 전엔 접촉이 없는 덱을 rc 0 으로 썼다)",
          "slave · master 의 pids 에 파트를 둘 이상 적으면 그 파트를 다 든 *SET_PART_LIST 로 만든다 — assemble 도 같다(2026-12-24 — 전엔 assemble 이 첫 파트만 썼다 · rc 0)",
          "세트를 가리키는 면(SET_PART·SET_SEGMENT)은 정본 해석기로 푼다(2026-10-23) — convert · detect 의 skip_existing ·",
          "  analyze 목록이 `_ADD`·`_INTERSECT`·`_COLLECT` 를 따라간다. 못 풀면(`_GENERAL` 등) 바꾸지 않고 까닭을 말한다",
          "★skip_existing: all(true · yes · on · 1) · tied · 빈 값(false · no · none · off · 0) — 대소문자 무시 · 다른 값은 rc 1(2026-12-26 — 전엔 true · All 이 아무것도 건너뛰지 않았다 · rc 0)",
          "  단일 면 · 모든 파트 · 파트 / 세그먼트 / 셸 / 절점 세트로 건 접촉과 같은 목록의 앞 동작이 만든 접촉까지 본다. 지우기로 한 접촉 · FORCE_TRANSDUCER 는 치지 않는다",
          "  (2026-12-26 — 전엔 그런 접촉을 못 보아 이미 막힌 쌍에 접촉을 하나 더 만들었다 · rc 0). subtract_existing 도 같은 읽기다 — 인클루드 안의 접촉까지 본다(전엔 주 덱만)",
          "analyze 의 Coverage 는 파트마다의 접촉이다 — 세그먼트 · 절점 세트 · 뺀 파트 세트의 면과 인클루드의 파트 · 접촉까지 센다. 파트로 못 푼 면",
          "  (덱에 없는 파트 …)은 표 아래 [WARN] 으로 말한다(2026-12-25 — 전엔 세그먼트 세트로 묶인 파트를 no contact 로 적었다)",
          "접촉 · 세트 카드의 칸 폭은 덱의 `*KEYWORD` 선언과 키워드 끝 접미사를 따른다(맨 · I10 · `%` · `-` 는 10 · LONG=Y · `+` 는 20 — 제",
          "  `*KEYWORD` 가 없는 인클루드는 주 덱 폭). 고친 카드 · 선택 카드도 그 폭으로 쓴다. 전엔 늘 10 칸이라 LONG 덱의 세트 번호 · SSID 가 0 으로",
          "  읽히고 modify · convert 가 값을 다른 칸에 rc 0 으로 썼다(2026-12-22). `_TITLE` 의 빈 제목 줄도 제목 한 줄로 센다",
          "★겹친 번호(2026-12-19 · 검토 결정 Q4) — 자리를 읽는 동작(detect · 세그먼트 create · facing)이 읽는 절점이 주 덱과 인클루드에 겹치면",
          "  rc 1 「contact: 절점 N 이 주 덱과 인클루드 「f」 에 둘 다 정의돼 있다」 · 출력 없음(전엔 주 덱 자리로 rc 0)",
          "★겉면 열쇠(2026-12-19 · 사용자 결정 「계속 모두 고친다」) — 맞닿은 두 사면체(· 사면체와 쐐기)의 같은 삼각 면을 한 면으로 본다(설명서 §46.7). "
          "  전엔 그 안쪽 면을 겉면으로 두 번 세어 as_segment 의 세그먼트 세트에 안쪽 면이 들었다(rc 0 · 사면체 메시일수록 크다 — tetramesh.k 겉면 15122 에 안쪽 면 23889)"])
op("relax", "하중·경계·접촉", "초기응력 평형용 동적 이완(DR) 설정 (5단계 프리셋)", "dr dynamic relaxation 이완",
   "KooRemapper relax <config.yaml>",
   files=boxed({"relax.yaml": """model: box.k
output: box_relaxed.k
level: 2
mode: explicit
drterm: 100.0
endtime: 1.0
"""}),
   cmds=[BOX_CMD, "KooRemapper relax relax.yaml"], outputs=["box_relaxed.k"],
   notes=["mode: implicit 은 예하중만 음해법(IDRFLG 5)으로 풀고 본 해석은 양해법이다 — *CONTROL_IMPLICIT_GENERAL 의 IMFLAG 0(2026-12-23 — 전엔 1 이라 "
          "본 해석까지 음해법으로 돌았다)",
          "  함께 넣는 *CONTROL_IMPLICIT_SOLUTION 은 10 칸 여덟이다(2026-12-23 — 전엔 DCTOL 부터 9 칸이라 읽으면 어긋났다)",
          "★drtol · edttl 의 작은 값(1e-7)도 그대로 적는다(2026-12-23 — 전엔 0.000000 = 기본값이 됐다)",
          "endtime · nrcyck · drtol · drfctr · tssfdr · irelal · edttl 의 음수는 쓰지 않는다 — 안 적은 것으로 보고 [WARN] 한 줄(2026-12-26 — 전엔 말없이 버렸다 · 산출은 그대로)"])
op("stabilize", "하중·경계·접촉", "explicit 발산 대응 안정화 조치 12 단계 누적 적용", "안정화 발산 hourglass 호글래스",
   "KooRemapper stabilize <config.yaml>",
   files=boxed({"stab.yaml": """model: box.k
output: box_lv03.k
stabilize: explicit
level: 3
"""}),
   cmds=[BOX_CMD, "KooRemapper stabilize stab.yaml"], outputs=["box_lv03.k"],
   notes=["level 은 0~12 (0 = manual, 그 밖의 값은 rc=1)",
          "level 1 에너지 진단 → 3 TSSFAC → 4+ 호글래스 → 6+ 접촉 soft ... (상위가 하위 포함)",
          "level 11 · 12 와 0 보다 큰 erode: 는 요소를 지우는 ERODE 를 넣기 전에 「Apply ERODE? [y/N]」 를 묻는다. confirm_erosion: true 면 묻지 않고 넣는다 ·",
          "  표준 입력이 터미널이 아니면(파이프 · 플랫폼 잡) 묻지 않고 기본값 N — ERODE 만 빼고 rc 0 · [WARN](2026-12-23 — 전엔 열어 둔 파이프에서",
          "  답을 끝없이 기다렸다 · 파이프로 넣던 y 는 이제 읽지 않는다)",
          "erode: 0(끄기)은 묻지 않고 쓴다(2026-12-23 — 전엔 터미널이 아니면 그 0 을 빼 덱의 ERODE 가 켜진 채 남았다 · rc 0)",
          "수 칸의 음수는 쓰지 않는다 — 안 적은 것으로 보고 level 의 값(그 level 이 정하지 않으면 덱의 값)을 쓰며 [WARN] 한 줄(2026-12-26 — 전엔 말없이 버렸다 · 산출은",
          "  그대로). irnxx 만 음수(-1 · -2)를 적은 대로 쓴다"])
op("database", "하중·경계·접촉", "*DATABASE 출력 카드 삽입 (프리셋·개별 토글)", "출력 d3plot database glstat",
   "KooRemapper database <config.yaml>",
   files=boxed({"db.yaml": """model: box.k
output: box_drop_db.k
preset: drop
dt: 0.0001
dt_plot: 0.005
dt_dump: 5000
"""}),
   cmds=[BOX_CMD, "KooRemapper database db.yaml"], outputs=["box_drop_db.k"],
   notes=["덱에 이미 있는 *DATABASE_* 카드는 다시 넣지 않는다([SKIP]) — 그 카드의 간격 · 칸도 고치지 않는다. 인클루드에 든 카드와 assemble 의 앞 단계가 넣은 카드도 있는 카드다",
          "  (2026-12-26 — 전엔 주 덱만 보아 같은 카드를 한 벌 더 넣었다 · rc 0)",
          "ascii · binary · extent 는 흐름 꼴(binary: {d3plot: true})로 적어도 줄 꼴과 같다(2026-12-26 — 전엔 말없이 버렸다 · rc 0)",
          "★D3DUMP · RUNRSF · D3DRLF 의 첫 칸은 시간이 아니라 횟수다(D3DUMP · RUNRSF 는 계산 사이클, D3DRLF 는 이완의 수렴 검사). dt_dump: 5000 처럼 정수를",
          "  주면 D3DUMP · RUNRSF 에 정수로 적는다(assemble 의 type: database 도 dt_dump 를 받는다). 안 주면 전처럼 시간 값(dt_plot×10)이 들어가고, 1 보다 작거나",
          "  정수가 아닌 값은 [WARN] 으로 말한다(2026-12-26 — 전엔 말이 없었다 · rc 0). D3DRLF 에는 dt_plot 이 들어간다 — 산출 덱에서 고친다",
          "dt · dt_plot · dt_thdt · dt_dump 의 음수는 쓰지 않는다 — 안 적은 것으로 보고 [WARN] 한 줄(2026-12-26 — 전엔 말없이 버렸고, 단독의 dt: -1 은 카드에 그대로",
          "  적었다). dt: 0 은 단독이면 적은 대로 0(LS-DYNA 는 그 파일을 쓰지 않는다), assemble 이면 0.001 이고 그렇게 말한다"])
op("hfdamp", "하중·경계·접촉", "작은 요소 고주파 진동 억제 *DAMPING_FREQUENCY_RANGE_DEFORM", "감쇠 damping 고주파",
   "KooRemapper hfdamp <config.yaml>",
   files=boxed({"hf.yaml": """model: box.k
output: box_hfdamp.k
dt_target: 3.0e-7
cdamp: 0.99
fhigh_ratio: 100.0
mode: global
"""}),
   cmds=[BOX_CMD, "KooRemapper hfdamp hf.yaml"], outputs=["box_hfdamp.k"],
   notes=["★target_pid · target_pids(all · N · N-M · [1, 3] · 「- N」 블록)는 그 파트들의 *SET_PART_LIST 에만 건다(2026-12-22 — 전엔 말없이 버리고 덱 전체).",
          "  selective 면 그 가운데 dt 조건에 드는 파트 — 드는 것이 없으면 고른 파트 모두(덱 전체로 넓히지 않는다). 덱에 없는 PID · 빈 값은 rc 1",
          "mode: global | selective (dt ≤ dt_target 파트만)",
          "selective 의 재료는 *MAT_* Card 1 의 MID RO E PR — 열 재질(*MAT_THERMAL_* · *MAT_T01~T18)은 읽지 않는다(2026-11-08 — 예전엔",
          "  *MAT_T01 의 TRO · TGRLC 로 같은 번호 재질의 RO · E 를 덮어 dt 를 못 재고 전체 감쇠로 바꿨다)",
          "  구조 재질의 Card 1 만 읽는다(공용 재질 훑기 — *MAT_ADD_* 는 재질이 아니고 _TITLE 은 제목 다음 줄 · 쌓인 묶음도 · 2026-11-08 —",
          "  예전엔 재질 뒤의 *MAT_ADD_EROSION 이 RO · E 를 덮었고 _TITLE 재질은 제목 줄을 읽어 그 파트가 감쇠에서 빠졌다)",
          "★selective 의 요소는 정본 걸음으로 읽는다(2026-12-04 — 전엔 토큰 수로 갈라 두 줄 꼴 솔리드(_ORTHO · _DOF · 2차 · 맨 두 줄 카드)의",
          "  시간 간격을 재지 않았고 COMPOSITE 층 줄을 셸로 읽었다). COMPOSITE 셸은 층 MID 로 — 가장 빠른 층의 파동 속도. 두께 셸은 예전처럼 재지 않는다",
          "★selective 덱 칸(2026-12-19 · C4 · 12-20 RD-1 · RD-Q2) — 맨 *PART 와 옵션 꼴(_INERTIA · _REPOSITION · _CONTACT · _PRINT · _ATTACHMENT_NODES ·",
          "  _AVERAGED · _FIELD)은 한 블록의 「제목 + 카드 2 + 옵션 카드」 되풀이로 읽는다 · 재질을 정하지 않는 꼴(_MODES · _MOVE · _SENSOR …)은 지나간다",
          "  · *NODE 줄은 수 전체로. 못 읽은 카드(매개변수 참조 &id 등) · 못 읽은 *NODE 줄 · 읽지 않은 층 MID 꼴(_COMPOSITE · _STACKED_ELEMENTS)이",
          "  있으면 고른 파트가 있을 때 경고, 없을 때 전체 감쇠로 바꾸지 않고 rc 1(전엔 「Unhandled error: stoi」 · 층 MID 꼴은 말없이 전체 감쇠 rc 0)",
          "★selective 의 칸 폭(2026-12-22) — *NODE · *PART · *MAT_* 를 그 키워드의 폭(LONG=Y · 끝의 `+` · `-` · 콤마)으로 읽는다. 전엔 재질을 늘 10 칸으로 잘라",
          "  LONG 덱에서 고른 파트가 없다며 전체 감쇠로 바꿨다(rc 0)"])

# ── 솔버 설정 ──
DR_CURVES = [
          "★가리키는 카드가 있는 DR 곡선(SIDR 1)은 남긴다(2026-12-22 · 사용자 결정 · implicit · modal · explicit) — [WARN] 한 줄 「이완 곡선(SIDR 1)을",
          "  가리키는 카드가 있어 남겼다 — 곡선 5(*LOAD_BODY_Z)」. 쓰이지 않는 곡선은 지금처럼 지운다. 전엔 모두 지워 LCIDDR 이 없는 곡선을 가리켰다(rc 0)",
          "  보는 카드 — 하중 · *BOUNDARY_PRESCRIBED_MOTION_* · 접촉 LCIDAB · 감쇠 · *DATABASE 의 LCUR · LCDT …(설명서 §29) · 인클루드 안도 · 한 다리 건너",
          "  (*DEFINE_TABLE 뒤의 곡선 · _2D · _3D 점 카드 · 남는 곡선 함수의 LCn). 목록에 없는 카드는 곡선 칸을 모른다 — 곡선은 지우고 같은 수가 있으면",
          "  [WARN] 한 줄(그 칸이 곡선 번호면 keep_dr_curves: true). SIDR 1 곡선이 남으면 LS-DYNA 는 해석 앞에 동적 이완 단계를 돈다",
          "★이완을 꺼 둔 덱(*CONTROL_DYNAMIC_RELAXATION 의 IDRFLG -999)은 그 카드 · D3DRLF · SIDR 1 곡선을 그대로 둔다(2026-12-22 · relax strip 도) — 해석 뒤 재시작에서",
          "  이완을 거는 덱이 이 꼴이다. 전엔 끄는 카드를 지워 남은 SIDR 곡선이 이완을 켰다(rc 0)",
          "★켜진 이완(IDRFLG 가 0 · 빈 칸 · -999 가 아닌 카드)을 지우면 [WARN] 한 줄 — 지웠다는 사실과 다시 넣는 법(2026-12-23 · 사용자 결정 · 지우는 동작은 그대로).",
          "  원본의 그 카드를 산출의 *END 앞에 옮겨 적는다. explicit 의 산출에는 IDRFLG 1 이면 relax 도 되지만 implicit · modal 의 산출에는 맞지 않는다",
          "  (relax 는 *CONTROL_IMPLICIT_* 를 지운다)",
          "★지운 뒤에도 이완 단계를 켜는 곡선(주 덱의 SIDR 2 · 인클루드의 SIDR 1 · 2)이 남으면 [WARN] 한 줄(곡선 번호 · 끄는 설정 IDRFLG -999). 인클루드 안의",
          "  이완 카드 · D3DRLF 는 「주 덱만 고친다」 고 말한다 — implicit · modal · relax strip 은 경고, explicit 은 rc 1(flatten_includes: true 면 펼쳐 지운다)",
          "인클루드 안의 *CONTROL_IMPLICIT_* 도 implicit · modal 이 지우지 못하면 같은 경고(2026-12-23)"]
op("implicit", "솔버 설정", "explicit 덱을 implicit(정적·동적) 설정으로 변환", "암시적 static 정적",
   "KooRemapper implicit <config.yaml>",
   files=boxed({"imp.yaml": """model: box.k
output: box_implicit.k
mode: static
level: 2
endtime: 1.0
"""}),
   cmds=[BOX_CMD, "KooRemapper implicit imp.yaml"], outputs=["box_implicit.k"],
   notes=["mode: static | dynamic, level 1(공격적)~6(보수적)",
          "★이미 있는 *CONTROL_* · *SECTION_SHELL 카드는 그 블록의 칸 폭(LONG=Y · 키워드 끝 `+` 는 20)으로 고친다(2026-12-22 — relax · modal ·",
          "  optimize · stabilize 도 같다). 전엔 늘 10 칸이라 LONG 덱의 ENDTIM · TSSFAC 가 다른 칸에 들어갔다(rc 0)",
          "★빈 *CONTROL_* 카드(빈 줄 · 카드 없는 키워드)도 카드로 보고 채운다(2026-12-22 — relax · modal · optimize · stabilize · assemble 의 control 도).",
          "  전엔 빈 줄을 건너뛰어 값을 못 쓰고 (OK) 라 말하거나, control 은 다음 키워드의 카드에 썼다(rc 0)",
          "DR 곡선 지우기는 SIDR 칸이 있는 *DEFINE_CURVE · _FUNCTION · _SMOOTH 만 본다(전엔 *DEFINE_CURVE_TRIM 의 TCTYPE 1 도 지웠다)",
          "★작은 dt0 · dctol · ectol · stab_scale 도 그대로 적는다(2026-12-23 — 전엔 소수 여섯 자리라 1e-7 이 0 = 기본값이 됐다. endtime 0.0002 의 DT0 4e-7 도 0 이었다)",
          "endtime · dctol · ectol · rctol · dt0 · dtmax · kfail · lsolvr · stab_scale 의 음수는 쓰지 않는다 — 안 적은 것으로 보고 레벨의 값(endtime 은 덱의 종료 시간)을 쓰며 [WARN] 한 줄",
          "  (2026-12-26 — 전엔 말없이 버렸다 · 산출은 그대로). LS-DYNA 의 DCTOL · ECTOL · RCTOL 음수(곡선 번호)는 이 명령으로 적을 수 없다. nsolvr 의 음수는 적은 대로 쓴다",
          "endtime: 0 도 쓰지 않는다 — 시간 간격(DT0 · DTMAX)이 그 몫이라 0 이 된다. 안 적은 것으로 보고 [WARN] 한 줄(2026-12-26 — 전엔 0 인 카드를 말없이 적었다 · 그런 설정의 산출은 달라진다)"] + DR_CURVES)
op("explicit", "솔버 설정", "implicit/DR/modal 카드를 걷어내 순수 explicit 로 되돌림", "명시적 되돌리기 revert",
   "KooRemapper explicit <config.yaml>",
   files=boxed({"imp.yaml": """model: box.k
output: box_implicit.k
mode: static
level: 2
endtime: 1.0
""", "exp.yaml": """model: box_implicit.k
output: box_explicit.k
keep_dr_curves: false
"""}),
   cmds=[BOX_CMD, "KooRemapper implicit imp.yaml", "KooRemapper explicit exp.yaml"], outputs=["box_explicit.k"], notes=DR_CURVES)
op("modal", "솔버 설정", "고유진동수·모드 해석 설정으로 변환", "고유진동 modal eigen 주파수",
   "KooRemapper modal <config.yaml>",
   files=boxed({"modal.yaml": """model: box.k
output: box_modal.k
nmode: 10
fmax: 2000.0
"""}),
   cmds=[BOX_CMD, "KooRemapper modal modal.yaml"], outputs=["box_modal.k"], notes=DR_CURVES)
op("ale", "솔버 설정", "솔리드 파트를 ALE(공기·물·폭약 등 14 프리셋)로 변환 + FSI", "유체 ale fsi 공기",
   "KooRemapper ale <config.yaml>",
   files=boxed({"ale.yaml": """model: box.k
output: box_ale.k
ale_parts:
  - pid: 1
    material: air
"""}),
   cmds=[BOX_CMD, "KooRemapper ale ale.yaml"], outputs=["box_ale.k"],
   notes=["ale_parts · fsi_pids · detonation.pid 에 덱에 없는 파트 번호가 하나라도 있으면 rc 1 · 출력 없음(2026-12-22 — 전엔 「Skipping」 뒤 나머지만 바꾸고 rc 0)",
          "  못 읽은 인클루드가 있는 덱의 fsi_pids · detonation.pid 는 그 안의 파트일 수 있어 멈추지 않고 [WARN] 을 남긴다",
          "같은 PID 가 ale_parts 와 fsi_pids 에 함께 있거나 ale_parts 에 두 번 있으면 rc 1 · 출력 없음(2026-12-23 — 전엔 커플링이 빠지거나 그룹이 겹친 채 rc 0)",
          "★ale_parts 파트의 *SECTION_SOLID 가 주 덱에 없으면(카드 없음 · 셸 · 두께 셸 섹션 · 인클루드 안) rc 1 · 출력 없음(2026-12-23 — 전엔 경고 한 줄 뒤",
          "  재질과 그룹만 ALE 이고 ELFORM 은 그대로인 덱을 rc 0 으로 냈다). 인클루드 안이면 flatten_includes: true",
          "★ale_parts 파트의 요소가 2차(20 · 10 … 절점 카드 · 변환 옵션 _H8TOH20 · _TET4TOTET10)면 rc 1 · 출력 없음(2026-12-23 — 전엔 ELFORM 만 바꿔 8 절점",
          "  요소식 아래 2차 카드가 남았다 · rc 0). 먼저 elform 으로 1차로 내린다(육면체 1 · 사면체 10)",
          "fsi_pids 를 주면 덱에 있던 *CONSTRAINED_LAGRANGE_IN_SOLID 를 갈아 넣는다 — 지운 수와 번호를 [WARN] 으로 말한다(2026-12-23 — 전엔 말없이 지웠다)",
          "fsi_pids: [..] 로 구조 파트와 커플링. 폭발은 detonation: {pid, x, y, z, lt}",
          "★pfac 는 *CONSTRAINED_LAGRANGE_IN_SOLID 카드 2 의 셋째 칸(PFAC)에 적는다(2026-12-23 — 전엔 여덟째 칸 DAMP 에 적어, pfac 를 안 줘도 DAMP 0.1 이었다 · rc 0)",
          "사용자 재질 파일의 *EOS_…_TITLE 은 제목 줄을 그대로 두고 Card 1 의 EOSID 칸을 새 번호로 쓴다(2026-11-23 — 전엔 제목 줄에 썼다)",
          "*PART · *SECTION_SOLID 는 한 블록에 쌓인 것까지 · 그 키워드의 칸 폭으로 읽는다(2026-12-22). 섹션을 다른 파트가 같이 쓰면 사본을 만든다 —",
          "  전엔 블록의 첫 파트만 보아 쌓인 이웃 파트의 섹션까지 ALE 로 바꿨다(rc 0). 같이 쓰는 파트는 옵션 꼴(*PART_CONTACT …) · 인클루드까지 센다(2026-12-26)",
          "detonation 은 흐름 꼴({pid: 5, x: 100.0, y: 50.0, z: 0.0})로 적어도 줄 꼴과 같다(2026-12-26 — 전엔 말없이 버렸다 · rc 0)"])
op("optimize", "솔버 설정", "재질별(현재 rubber) 전역 컨트롤 카드 최적화", "고무 rubber 최적화",
   "KooRemapper optimize <config.yaml>",
   files=boxed({"opt.yaml": """model: box.k
output: box_opt.k
optimize: rubber
pids: [1]
tssfac: 0.67
"""}),
   cmds=[BOX_CMD, "KooRemapper optimize opt.yaml"], outputs=["box_opt.k"],
   notes=["덱에 없는 파트 번호가 하나라도 있으면 rc 1 「PID N not found in model」 · 출력 없음(2026-12-22 — 전엔 목록에 섞인 없는 번호를 말없이 건너뛰었다)",
          "pids 가 드는 접촉을 고를 때 세트를 가리키는 면은 `_ADD`·`_INTERSECT`·`_COLLECT` 를 따라간다(2026-10-23) —",
          "  풀지 못하면 건드리지 않고 `세트를 풀지 못해 대상 파트가 드는지 모른다` 를 남긴다",
          "★`*CONTACT_…_ID` 접촉도 Card A 를 제자리에서 고친다(2026-10-23) — 예전엔 (CID+제목) 줄을 세지 않아 Card 3 을",
          "  Card A 로 알고 SOFT=0 을 SFSA 칸(슬레이브 강성 배율)에 썼다. 보고는 「SOFT=1->0」 이라 거짓이었다",
          "★빈 칸(2026-12-19 · 검토 결정 Q6) — pids 의 빈 칸([1, , 2] · 값 없는 대시 줄)은 rc 1 「pids 를 수로 읽지 못했다」 · 끝 쉼표는 칸이",
          "  아니다(전엔 빈 칸을 건너뛰었다)"])

# ── 정보 ──
op("info", "정보·메타", "메시 정보(절점·요소·파트 수, bbox 두 기준, 품질) 출력",
   "정보 조회 bbox 품질 고아절점 orphan",
   "KooRemapper info <mesh_file> [--strict]",
   files={"box.yaml": BOX}, cmds=[BOX_CMD, "KooRemapper info box.k"], outputs=[],
   notes=["★`Min bound`·`Max bound`·`Size` 는 **요소가 쓰는 절점** 기준이다(고아 제외) —",
          "  낙하판·접촉면을 bbox 로 놓는 도구는 **이 값**을 써야 한다. `bbox basis` 가 그것을 적는다",
          "고아 절점(요소가 안 쓰는 절점)이 있으면 `*NODE` **전체** bbox 와 고아 수를 함께 내고,",
          "  두 bbox 가 최대 요소 범위의 1% 넘게 다르면 **축을 지목해 경고한다**",
          "실측 사고 — 현장 덱에서 요소 기준 14.55mm vs 전체 절점 67.50mm 로 갈려 낙하판이 기기",
          "  밖 53mm 에 생겨 **충돌이 아예 없었다**. 그 67.50 은 이 도구가 아니라 하류가 `*NODE`",
          "  에서 직접 뽑은 값이다 — 이 도구는 함정을 피하는데 **말하지 않아서** 하류가 빠졌다",
          "고아가 없으면 그 블록을 내지 않는다 — 정상 출력에 네 줄을 더하면 비정상 신호가 묻힌다",
          "★2차 솔리드 — 리더가 절점 칸을 **다** 읽는다(2026-10-17). 고아 수는 중간절점까지 세어 정확하고 야코비안은",
          "  코너로 잰다(TET10 · 20/27/64절점 육면체 — 「코너로 그린다」 알림). 코너 차례를 모르는 ELFORM 25~28 과 칸이",
          "  모자란 카드(노드를 8+2 로 쪼갠 덱)만 경고하고 그 파트의 야코비안은 재지 않는다 — 모자란 카드가 있으면",
          "  `Orphan nodes` 는 **상한**이다. (예전엔 앞 8칸만 담아 TET10 덱에서 거짓 고아 · 거짓 「음수 2」를 냈다)",
          "★10 절점 사면체의 중간절점이 매뉴얼 차례(N8 = 2-4 · N9 = 3-4 · N10 = 1-4)가 아니면 [WARN] 한 줄(요소 수 · 첫 EID · 2026-12-22 — 앞 판의",
          "  convert · elform 이 쓴 덱이 그렇다 — convert tet10 을 다시 돌리면 바로잡는다. 절점 자리로 가리고 애매하면 말하지 않는다 ·",
          "  rc 와 --strict 는 그대로 · 덱을 읽는 다른 명령도 같은 한 줄을 말한다)",
          "★절점 줄의 N9 · N10 이 찬 솔리드는 섹션의 ELFORM 이 무엇이든(10 · 13 … · 섹션 없음) 10 절점 사면체로 읽는다(2026-12-23 — 전엔 ELFORM 16 · 17",
          "  이 아니면 앞 8 칸을 육면체로 읽어 음수 야코비안 · 틀린 부피와 면을 냈다). 모든 op 이 같은 리더를 쓴다",
          "★섹션이 다른 파일에 있는 2차 솔리드는 카드의 꼴로 절점 수(15 · 20 · 21 · 27 · 40 · 64)를 센다(2026-12-26 — 전엔 둘째 절점 줄을 다음 요소로",
          "  읽어 없는 파트가 생기거나 그 줄이 고아로 남았다). 섹션 없는 20 절점은 절점의 자리로 육면체와 3차 사면체(ELFORM 27)를 가른다 · 모든 op 이 같다",
          "`Parts` 는 솔리드 · 셸 요소가 쓰는 파트의 수다(2026-12-26 — modelmeta 와 같다. 전엔 맨 *PART 카드를 세어 *PART_COMPOSITE 를 빼고 요소 없는",
          "  파트를 넣었다). 요소 없는 *PART 카드는 [INFO] 한 줄로 번호를 말한다",
          "N4 가 0 인(고정 칸에서 비어도) 삼각형 셸은 N4 = N3 인 삼각형으로 본다(2026-12-28 — 전엔 「references non-existent node 0」 · --strict 가 rc 1) · 모든 op 이 같다",
          "솔리드 · 셸 · 두께 셸인데 읽지 않는 블록(*ELEMENT_SHELL_COMPOSITE_SHL4_TO_SHL8 처럼 쌓은 꼴 · 모르는 옵션)은 요소 수에 들지 않고, 그 말을",
          "  [WARN] 한 줄로 한다(키워드 · 첫 카드 줄 · 데이터 줄 수 · 2026-12-28 — 전엔 말없이 적게 셌다 · rc 와 --strict 는 그대로)",
          "서로 다른 케이스(*CASE_BEGIN_n · 키워드 줄의 CID = n)에서만 읽히는 두 정의는 겹친 번호로 보지 않는다(2026-12-26 — 전엔 --strict 가 rc 1)",
          "옛 merge(2026-12-23 전)가 쓴 *MAT_ADD_THERMAL_EXPANSION(첫 칸에 MID · LCID 0 · MULT 1.0 · 계수는 다음 줄)을 「의심」 한 줄로 말한다",
          "  (2026-12-26 — rc 와 --strict 는 그대로)",
          "★2차 셸(8 절점 사각 · 6 절점 삼각 — 셸 카드의 N5-N8)도 리더가 중간절점을 담아 고아로 세지 않는다(2026-12-05 · δ8a N8 —",
          "  전엔 quad8 덱에서 중간절점이 고아였다). `--strict` 의 「없는 노드를 가리키는 요소」 는 2차 요소의 중간절점까지 본다",
          "`--strict` 는 옵션 꼴 *PART(_CONTACT · _INERTIA …)의 SECID · MID 와 *PART_COMPOSITE 의 층 MID 도 본다(2026-12-26 — 전엔 세기만 해,",
          "  앞 판 matswap 이 그 섹션 · 재질을 지운 덱도 참조 무결성 OK 였다)",
          "  번호를 &변수 · <식> 으로 적은 재질 · 섹션 · 열 재질도 *PARAMETER 의 값으로 정의로 센다(2026-12-28 — 전엔 정의되지 않았다며 rc 1)",
          "번호나 자리를 &변수 · <식> 으로 적은 절점 · 요소도 *PARAMETER 의 값으로 읽는다(2026-12-28 — 전엔 없는 노드라며 rc 1). 다른 명령도 같다",
          "  (전엔 자리 · 파트를 0 으로 읽어 refine · split · merge · cleanup-nodes 등이 다른 덱을 냈다 · rc 0). 고치지 않은 줄은 산출에서 &변수 그대로다",
          "`--strict` 는 첫 `*END` 뒤의 카드를 보지 않는다(LS-DYNA 가 거기서 멈춘다 · 2026-12-23 — 전엔 그 뒤 카드 때문에 rc 1 이거나",
          "  그 뒤에서만 정의한 번호를 정의로 쳤다)",
          "`--strict` 는 세트·SPC·하중·이력·CNRB PNODE 등이 가리키는 **절점**도 본다 — 없으면 미정의 참조(줄마다 한 건).",
          "  음수로 적은 CNRB 의 PNODE 도 그 절점이다(2026-12-23 — 전엔 없는 칸으로 보아 rebind · 이월 · cnrb2solid · cnrb2spring · cleanup-nodes · restack 도 놓쳤다)",
          "  `*NODE` 가 하나도 없는 조각 덱은 단정하지 않는다. 실사용 6,053장에서 거짓 경보 0",
          "  2026-12-21 부터 온도 · 열 하중 *_NODE · 이력 *DATABASE_HISTORY_NODE_ID · _LOCAL · 선형 구속 *CONSTRAINED_LINEAR_* · 점용접",
          "  *CONSTRAINED_SPOTWELD · 보간 구속 *CONSTRAINED_INTERPOLATION(ITYP 1 의 INID 는 세트 번호)의 절점 줄도 본다(사용자 결정 — 전엔 rc 0)",
          "접촉의 면이 덱에 없는 파트를 가리키면 「의심 line N … 파트 P 의 *PART 를 덱에서 못 찾았습니다」 한 줄을 낸다(2026-12-25 — 전엔 말하지",
          "  않았다). 솔버가 멈추는지는 재지 못해 rc 와 --strict 는 그대로다",
          "파트의 요소와 섹션 카드의 갈래(셸 · 솔리드 · 두께 셸 · 보)가 다르면 「의심 line N *PART: 파트 P 의 요소는 *ELEMENT_SHELL 인데 섹션 S 의 카드는 *SECTION_SOLID 입니다」",
          "  한 줄을 낸다(2026-12-28 — 전엔 섹션이 있기만 하면 참조 무결성 OK 였다). rc 와 --strict 는 그대로다",
          "경계 · 하중 · 재질 · 섹션 · 요소 카드가 가리키는 좌표계 · 벡터 · 스프링 방향(*DEFINE_COORDINATE_* · _VECTOR · _SD_ORIENTATION)이나",
          "  *PART_INERTIA 의 NODEID 절점이 덱에 없으면 「의심 line N …」 한 줄을 낸다(2026-12-28 — 전엔 이 번호들을 보지 않았다). rc 와 --strict 는 그대로다",
          "`--strict` 는 세트 멤버 · 이력 · 초기응력 · 요소 죽임이 가리키는 **요소**도 족마다 본다(2026-12-12 · 사용자 결정 K5-i — 정본 IdRefs) —",
          "  그 족에 없으면 미정의 참조(「요소 N」 · 줄마다 한 건). 솔리드 1 만 있으면 *SET_SHELL 의 1 은 없다. 정본이 못 푼 꼴(_GENERATE …)은",
          "  세지 않고 · 정의를 다 못 읽은 족은 「검사하지 않은 자리」 · 요소 정의가 없는 조각은 보지 않는다. 예전엔 요소 번호를 아무도 안 봤다",
          "`--strict` 의 열 재질(`*MAT_THERMAL_*` · 번호 이름 `*MAT_T01`~`T18`) 첫 칸은 **TMID** 다(2026-11-08) — 구조 MID 와 같은 수여도",
          "  겹침이 아니고 `*PART` 의 MID 를 정의하지 않는다(Vol I *PART 비고 7). 예전엔 `*MAT_ELASTIC 2` + `*MAT_T01 2` 를 망가진 카드로,",
          "  구조 재질 없는 `*PART` MID 2 를 열 재질(이름 꼴도) 덕에 「정의됨」으로 보았다",
          "`--strict` 는 절점 · 요소 번호를 주 덱 + 인클루드에서 **같은 종류** 안에 두 번 정의한 것도 망가진 카드로 본다(2026-11-08 —",
          "  절점 · 솔리드 · 셸 · 티쉘 · 보 족). 겹친 블록 짝마다 한 건 · 개수 · 범위. 리더는 뒤 정의 하나로 읽어 Nodes · Elements 가 그만큼",
          "  적다고 적는다. 족을 건넌 같은 요소 번호(셸 1 · 솔리드 1)는 단정하지 않는 알림(`알림 line N`). 예전엔 리더가 말없이 덮었다",
          "  족을 건넌 겹침도 리더는 앞 정의를 잃으므로 덱을 쓰는 op 은 그 덱을 거절한다(2026-11-17 · DF-14 — modelmeta 가 잃은 수를 싣는다 · assemble 은 12-23)",
          "  절점 칸이 모자란 요소 카드(솔리드 여덟 · 셸 넷이 안 되는 줄)는 리더가 담지 못해 [WARN] 한 줄로 수와 첫 요소를 말한다(rc 그대로 · 2026-12-23)",
          "★메시를 **인클루드 닫힘까지** 읽는다(2026-10-16) — 마스터 덱의 절점·요소·파트·bbox 가 실제 값이다(예전엔 0).",
          "  닫힘을 다 읽었으면 「없는 노드를 가리키는 요소」도 단정한다. `*INCLUDE ±` 는 그 폭으로 읽는다(2026-12-23)",
          "★옵션 변형 요소(*ELEMENT_SOLID_ORTHO · _DOF · _H20 · 변환 옵션 · *ELEMENT_TSHELL_BETA · COMPOSITE)도 요소로 센다(2026-12-04 · D17 — 예전엔 건너뛰어 그 절점이 고아로 나왔다)",
          "★*ELEMENT_TSHELL 카드는 한 줄(EID PID N1-N8 · Vol_I)로만 읽는다(2026-12-04) — 「EID PID」 만 든 줄은 절점이 빈 카드라 요소로 세지 않고",
          "  다음 줄을 끌어오지 않는다(LS-DYNA · --strict 와 같다). 예전엔 솔리드처럼 두 줄로 읽어 --strict 가 깨진 카드로 낸 요소를 리더 · op 이 보았다",
          "★--strict 는 Card 5(NS1-NS4)가 빠진 *ELEMENT_SHELL_DOF 도 망가진 카드로 센다(2026-12-04) — Card 5 자리 줄의 칸 1 · 2 에 값(다음 요소의",
          "  Card 1)이 있거나 블록이 Card 5 앞에서 끝나면. 예전엔 지나보냈다(LS-DYNA 는 다음 요소의 Card 1 을 Card 5 로 읽는다)",
          "★--strict 는 두께 · OFFSET 덧카드(Card 2 · 3 · 4)가 빠진 *ELEMENT_SHELL_THICKNESS · _BETA · _MCID · _OFFSET 도 망가진 카드로 센다(2026-12-06 ·",
          "  N10) — 그 자리 줄의 실수 칸이 수로 읽히지 않거나(다음 요소의 Card 1) 블록이 그 카드 앞에서 끝나면. LONG 덱은 단정하지 않는다. 말뭉치 새 발견 0"])
op("modelmeta", "정보·메타", "파트별 기하 메트릭·재질·연결성(접촉 탐지 포함) JSON 추출", "메타 json connectivity 연결성",
   "KooRemapper modelmeta <config.yaml>",
   files=boxed({"meta.yaml": """model: box.k
detect: true
gap_tol: 0.2
"""}),
   cmds=[BOX_CMD, "KooRemapper modelmeta meta.yaml"], outputs=["box_modelmeta.json"],
   notes=["★bbox 가 **두 기준**이다. `model.bbox_*` 는 `*NODE` **전체**(고아 포함),",
          "  `model.bbox_used_*` 와 `parts[].bbox_*` 는 **요소가 쓰는 절점**이다.",
          "  `bbox_basis`·`bbox_used_basis` 가 어느 쪽인지 적고 `orphan_nodes` 가 수를 센다",
          "  (전에 `conventions` 가 '고립 절점은 들어오지 않는다' 고 적었는데 **사실이 아니었다**)",
          "낙하판·접촉면은 **used 기준**으로 놓아라 — 현장 덱에서 14.55mm vs 67.50mm 로 갈렸다",
          "★요소 번호가 겹쳐 리더가 잃은 요소 수가 `model.element_id_collisions`, 요소가 다 빠져 `parts` 에 없는 파트 수가",
          "  `model.parts_missing` 이다(2026-11-17 · DF-14). 솔리드 1 · 셸 1 처럼 족을 건넌 번호도 LS-DYNA 는 받지만 이 도구는",
          "  한 표로 읽어 뒤 정의만 남긴다 — 0 이 아니면 콘솔 경고가 나고, 덱을 쓰는 op(map · shellmap · unfold · squeeze ·",
          "  tetremesh …)은 그 덱을 거절한다. 예전엔 파트가 목록에서 말없이 빠졌다",
          "★2차 솔리드(ELFORM 16·17·23~29) 파트는 `second_order: true` · 기하 값은 **코너로 잰 값**이다",
          "  (`geometry_basis: corners` — 휜 모서리는 곧게 본다 · 2026-10-17). n_node·bbox·orphan_nodes 는 중간절점까지(2차 셸의 N5-N8 도 · 2026-12-05)",
          "  세어 정확하다. 코너 차례를 모르는 ELFORM 25~28 · 칸이 모자란 카드가 든 파트만 volume·area_ext·proj·",
          "  edge_len·mass 가 **null**(`geometry_basis: null`) — 까닭은 `geometry_reason`·`mass_reason`.",
          "  (예전엔 리더가 앞 8칸만 담아 2차 파트 전부가 null 이었다 — 실측 부피 −48.4%)",
          "메시도 인클루드 닫힘까지 읽는다(2026-10-16) — 마스터 덱의 파트가 비지 않는다(재질·접촉 원문은 원래 닫힘까지 모았다)",
          "★JSON 의 인클루드 닫힘 칸 `model.include_closure`(2026-12-12 · 사용자 결정 Q4) — 정본이 따라간 맨 `*INCLUDE` 이름마다(읽은 차례 · 중첩 포함)",
          "  `name`(적힌 그대로 · `␣+` 이음은 붙인 이름) · `file`(적힌 파일 — 주 덱 폴더 기준 · 주 덱은 \"\") · `line` · `found` · `what`(followed ·",
          "  unresolved · cycle · depth_cut) · `why`(없다 · 열 수 없다 · 그 밖 null), 따라가지 않은 카드 `not_followed`(`*INCLUDE_TRANSFORM` … —",
          "  keyword · name · file · line) · `complete` · `depth_cut`. DynaForge 업로드 메타 `meta.includes` 가 이 names[].name 이다(예전엔 업로드의",
          "  키워드 훑기가 카드마다 첫 이름만 · 중첩 없이 · `*END` 뒤와 들여 쓴 줄까지 셌다)",
          "★JSON 은 늘 유효한 UTF-8(2026-12-14) — UTF-8 이 아닌 덱 글자열(cp949 파트 제목 · *INCLUDE 이름)은 바이트 값 그대로의 \\u00XX(latin-1 꼴 —",
          "  latin-1 로 되돌리면 원래 바이트). 예전엔 바이트를 그대로 실어 플랫폼이 modelmeta 를 통째로 잃었다",
          "★접촉 면이 가리키는 세트는 **정본 해석기**로 푼다(2026-10-23) — `_ADD`(PART 는 음수 = 앞 칸부터의 범위 ·",
          "  없는 세트는 빼고 적는다)·`_INTERSECT`·`_COLLECT` 를 따라간다. 못 푸는 면(`_GENERAL`·`_ADVANCED`·순환·",
          "  없는 세트·STYP 1/6/7)은 `unresolved_sides` 로 세고 까닭을 `unresolved_detail` 에 적는다",
          "  (예전엔 `*SET_PART_ADD` 면이 **0쌍 · 미해석 0** 으로 사라졌고 `*SET_SEGMENT_ADD` 는 세트 ID 를 절점으로 읽었다)",
          "`*CONTACT_…_ID` 의 제목은 CID(1~10칸)와 갈라 낸다 · 엣지·자기접촉·미해석 면에 `cid`(없으면 null) — 결과 쪽",
          "  rcforc·contact_profile 의 접촉 id 와 잇는 열쇠다(예전엔 제목이 `1ADD_to_3` 처럼 CID 와 붙어 나왔다 · 2026-10-23)",
          "★겉면 열쇠(2026-12-19 · 사용자 결정 「계속 모두 고친다」) — 맞닿은 두 사면체(· 사면체와 쐐기)의 같은 삼각 면을 한 면으로 본다(설명서 §46.7). "
          "  전엔 그 안쪽 면을 겉면으로 두 번 세어 area_ext · proj 가 안쪽 면만큼 컸다(tetramesh.k 8222.9 → 1775.7)(rc 0 · 사면체 메시일수록 크다 — tetramesh.k 겉면 15122 에 안쪽 면 23889)",
          "★셸 질량은 요소 두께로(2026-12-22) — *ELEMENT_SHELL_THICKNESS · _BETA · _MCID 가 든 파트는 요소마다 넓이 × 코너 두께 평균(0 · 빈 칸은 섹션 T1) ×",
          "  밀도의 합 · COMPOSITE 는 층마다 두께 × 층 MID 의 밀도 · mass_basis `area*t_elem*rho`. `thickness` 칸은 섹션 T1 그대로. 전엔 섹션 T1 하나로 세어",
          "  말뭉치 덱에서 2.5 배까지 틀렸다(rc 0)",
          "★시간 간격에 쓰는 요소 길이 `parts[].dt_len`(2026-12-26) — {min, eid}. 솔리드는 부피/가장 넓은 면 · 사면체는 가장 짧은 높이(10 절점은 그 절반) ·",
          "  셸은 넓이/min(가장 긴 변, 가장 긴 대각선). 0.9 × dt_len/음속 이 그 파트의 시간 간격 어림이다. 응집 요소와 두께 셸은 null 과 까닭(dt_len_reason)",
          "`parts[].shares_nodes_with` — 절점을 함께 쓰는 파트(50 개까지). `model.run` — 덱에 적힌 종료 시간 · 종료 단계 · TSSFAC · DT2MS · d3plot 의 DT · LCDT · NPLTC · 가장 큰",
          "  초기 속도(*PART_INERTIA 의 것도 본다 · 2026-12-26). 카드가 없으면 null · 수로 읽지 못한 칸(`&변수`)은 null 이고 `unread` 에 있다",
          "★비구조 질량(2026-12-26) — 셸의 mass 에 넓이 × MAREA(*SECTION_SHELL · *PART_COMPOSITE)를 더하고 mass_basis 뒤에 `+area*marea` 를 붙인다.",
          "  *MAT_ADD_COHESIVE 의 ROFLG 가 1 인 파트는 밀도가 넓이당이라 null 과 까닭이다. 전엔 MAREA 를 빼고, ROFLG 1 의 밀도에 부피를 곱했다",
          "★한 키워드 아래 쌓인 재질도 `model.materials` 에 저마다 적는다(2026-12-26 — 전엔 첫 재질만 적고 뒤 재질의 줄을 그 cards 에 이어 붙였다)",
          "  006 · 027 은 둘째 재질부터도 E · nu 를 센다. *INCLUDE 줄의 CID = n 은 그 파일의 모든 카드에 건다(케이스마다 다른 파일의 같은 PID 는 겹침이 아니다)",
          "★접촉의 셸 접촉면(2026-12-26) — 선택 카드 G 의 SHLOFF 가 0 이 아니면 contact_edges · single_surface 의 줄에 `shloff`(수로 읽지 못하면 null) ·",
          "  `connectivity.shloff_read` 는 이 칸을 읽은 판이라는 표시다",
          "detect: true 의 geometric_edges 는 코너 차례를 모르는 2차 솔리드(ELFORM 25 ~ 28)를 빼고 잰다 — [WARN] 이 그 파트를 말한다(2026-12-26 — 전엔 없는 면으로 잰 쌍을 냈다)",
          "★섹션이 덱에 없는 20 절점 솔리드는 절점의 자리로 육면체와 3차 사면체를 가른다(2026-12-26) — 사면체면 기하가 null 과 까닭이고 elform 은 0 이다.",
          "  전엔 모두 육면체로 재어 사면체 파트의 부피가 절반 아래였다(rc 0)",
          "★한 *SECTION_SHELL 아래 쌓인 섹션의 두께도 읽는다(2026-12-26 — 전엔 첫 섹션만 읽어 그 파트의 thickness · mass 가 null 이었다)",
          "★굽은 사각 셸(2026-12-23) — mass 의 넓이는 LS-DYNA 가 질량에 쓰는 값(면적벡터를 네 코너의 법선에 정사영한 값의 평균 · d3hsp 로 확인 · ELFORM 16) ·",
          "  area_ext 는 면 중심 4 분할이라 mass 의 넓이보다 크다. 평평하면 같다. 전엔 첫 절점의 대각선으로 나눠 성형 덱의 질량이 20 % 까지 컸다",
          "★재질 표와 층(2026-12-25) — `model.materials` {MID: 읽은 값 · cards[카드마다 칸의 값]} · 층 파트의 `parts[].layers` [[MID, 두께, 각], …].",
          "  플랫폼의 덱 비교가 이 둘로 층 재질과 재질 카드의 모든 칸을 견준다. 곡선은 번호만 있다",
          "★JSON 맨 위 `modeling_recipe` — 모델링 레시피 덱 반쪽(포털 계약 §3 hwax-modeling-recipe v1 · 2026-12-19 사용자 결정 「modelmeta 에 늘 더한다」) —",
          "  deck_sha256(덱 닫힘 지문 — StepForge 덱 등록과 같은 셈 · 닫힘을 다 못 읽으면 null) · deck{from own_deck · always_null · unresolved[]} ·",
          "  parts[{pid · title · deck{secid · section · t_mm · mid · mat · contacts[id(CID · 없으면 가장 큰 CID 뒤 덱 차례) · type · side · via · set] ·",
          "  connections[type · count · rule] ·",
          "  origin machine · null_why}}] · source{deck_by — dynaforge@<판>+<빌드 커밋 12자>}. 연결 type 은 열한 + other(spotweld_beam · spotweld_solid · spotweld_constraint · bolt_beam_cnrb ·",
          "  cnrb · rigid_merge · extra_nodes · tie · mass · adhesive · discrete · other)"])
op("foldsurface", "변형·초기응력", "접힘 곡면(평면 elastica) 중심선 — 최소 곡률반경 고정", "접힘 fold elastica 곡률 중심선 폴더블",
   "KooRemapper foldsurface <config.yaml>",
   files={"fold.yaml": """output: fold
arc_length: 10.0
fold_angle: 90.0
min_radius: 3.0
points: 201
"""},
   cmds=["KooRemapper foldsurface fold.yaml"], outputs=["fold_curve.csv"],
   notes=["fold_angle 은 **굽힘 영역의 접선 총회전**(도)이다 — 두 평판 사이각 φ 면 180-φ 다",
          "최소 곡률반경은 정점에서 **정확히** 걸린다. 미지수는 힘 매개변수 B 하나다",
          "elastica 는 다중해다 — [0, Bmax] 를 연속법으로 훑어 **첫 교차**를 집는다(뒤집힘이 가장 적은 해)",
          "fold_angle 이 L/min_radius 라디안을 넘으면 불가능하다(원호가 상한) — 필요한 R·L 을 찍고 rc=1",
          "arc_length 가 R*α 보다 많이 길면 해가 물결이 된다 — 뒤집힘 수를 찍고 경고한다",
          "덱을 읽지도 쓰지도 않는다. 산출물은 CSV 하나다",
          "<output>_curve.csv 가 설정 YAML 과 같은 파일이면(링크 · 철자가 달라도) 풀기 전에 rc 1(2026-11-08 전엔 덮고 rc 0)"])
op("stackwrap", "변형·초기응력", "적층을 EI 중립축 기준으로 기준 셸에 감기", "적층 감기 stackwrap 중립면 폴더블 wrap",
   "KooRemapper stackwrap <config.yaml>",
   needs=["examples/stackwrap/ref_shell.k"],
   files={"sw.yaml": """bent_shell: examples/stackwrap/ref_shell.k
flat_stack: examples/stackwrap/flat_stack.k
output: wrapped
"""},
   cmds=["KooRemapper stackwrap sw.yaml"],
   outputs=["wrapped.k", "wrapped_neutral.k"],
   invariants={"wrapped.k": {"elements": 360, "keywords": ["*ELEMENT_SOLID", "*MAT_ELASTIC"]}},
   notes=["shellmap 은 평면 덱의 축=0 을 중립면으로 본다 — 적층의 EI 중립축이 거기 없으면 전부 어긋난다(§1-6)",
          "<output>_neutral.k 는 **매핑에 실제로 넣은** 덱이다 — 무엇이 들어갔는지 볼 수 있게 남긴다",
          "매핑은 shellmap 과 **같은 경로**다. 두 번째 구현을 두지 않는다 — 두 방향으로 굽은 기준 셸의 산출은 2026-12-26 부터 다르다(shellmap 의 도움말)",
          "평행이동은 덱의 칸폭·개행을 보존한다 — 좌표만 바뀐다",
          "부호: (a,d,c,b) 감김의 법선이 오목한 쪽이라 **양수 z 가 곡률 중심 쪽**이다(반경 = R - z)",
          "shift: false 면 옮기지 않고 감고, 그 사실을 경고한다 — 정렬 전후를 대조할 때 쓴다",
          "★인클루드 절점(2026-12-19 · B3 · 검토 결정 Q1 · Q4) — 주 덱만 고쳐 쓴다. 옮길 절점이 인클루드에만 있으면 rc 1 「stackwrap: 옮길 절점 N 개가",
          "  인클루드 「f」 안에 정의돼 있다 …」, 어디에서도 못 찾으면(못 찾은 · *INCLUDE_TRANSFORM · 폭이 다른 인클루드) rc 1 「stackwrap: 대상 요소가 정의되지",
          "  않은 절점 N 개를 가리킨다(…) — <까닭> — 옮길 자리를 짐작하지 않는다」, 주 덱과 인클루드에 겹치면 rc 1 「… 둘 다 정의돼 있다(겹친 M 개)」 ·",
          "  출력 없음(전엔 원점으로 읽거나 건너뛰어 rc 0 무변경 · 찢긴 파트) · 이 op 엔 flatten_includes 가 없어 글 꼬리는 「닫힘을 펼친 한 파일을 주십시오(strip 의",
          "  flatten_includes: true 로 펼친다)」(C3)"])
op("applyfold", "변형·초기응력", "linkage-fit 의 군별 변환을 덱에 찍기", "접힘 적용 applyfold 강체 변환 찍기",
   "KooRemapper applyfold <config.yaml>",
   needs=["examples/linkage_fit/arm_flat.k"],
   files={"af.yaml": """model: examples/linkage_fit/arm_flat.k
groups: examples/linkage_fit/fold_groups.yaml
output: arm_refolded
"""},
   cmds=["KooRemapper applyfold af.yaml"], outputs=["arm_refolded.k"],
   invariants={"arm_refolded.k": {"elements": 24, "bbox": [60.0, 60.0, 2.0]}},
   notes=["좌표만 바꾼다 — 덱의 칸폭·개행을 보존하므로 보통 **바이트 크기가 같다**",
          "★버리지 않는다: 없는 파트를 가리키면 rc=1 · 두 군이 절점을 나눠 가지면 rc=1",
          "  (절점으로 붙은 파트는 접힘이 정의되지 않는다 — `disconnect` 로 떼라)",
          "★군의 절점을 **전부** 옮겼는지 세고, 되읽어 **요구한 변환과 대조**한다",
          "'미이동 0' 만 보면 틀린다 — 회전축 위 절점은 제대로 변환해도 제자리다",
          "bbox 와 바이트 크기를 전후로 찍는다 — 기대 범위를 눈으로 확인하라",
          "★2차 솔리드(_H20 변형 · ELFORM 23 맨 카드)의 중간절점도 같은 강체 변환으로 옮긴다(2026-12-04 — 예전엔 코너만 모아 중간절점이 제자리에 남았다)",
          "★_ORTHO 의 재질 방향(A · D)을 군별 강체 회전과 함께 돌린다(2026-12-04 — d = 0 이면 그대로 · 전엔 원문 그대로)",
          "★인클루드 절점(2026-12-19 · B3 · 검토 결정 Q1 · Q4) — 주 덱만 고쳐 쓴다. 옮길 절점이 인클루드에만 있으면 rc 1 「applyfold: 옮길 절점 N 개가",
          "  인클루드 「f」 안에 정의돼 있다 …」, 어디에서도 못 찾으면(못 찾은 · *INCLUDE_TRANSFORM · 폭이 다른 인클루드) rc 1 「applyfold: 대상 요소가 정의되지",
          "  않은 절점 N 개를 가리킨다(…) — <까닭> — 옮길 자리를 짐작하지 않는다」, 주 덱과 인클루드에 겹치면 rc 1 「… 둘 다 정의돼 있다(겹친 M 개)」 ·",
          "  출력 없음(전엔 원점으로 읽거나 건너뛰어 rc 0 무변경 · 찢긴 파트) · flatten_includes: true 로 펼치면 지나간다"])
op("linkage-fit", "정보·메타", "접힌 덱에서 군별 강체변환 역산 (축·각·피벗·축이동)", "링키지 역산 힌지 피벗 강체 fit 접힘",
   "KooRemapper linkage-fit <config.yaml>",
   needs=["examples/linkage_fit/arm_flat.k"],
   files={"lf.yaml": """reference: examples/linkage_fit/arm_flat.k
folded: examples/linkage_fit/arm_folded.k
output: fold_groups
"""},
   cmds=["KooRemapper linkage-fit lf.yaml"], outputs=["fold_groups.yaml"],
   notes=["두 덱의 **절점 번호가 같아야** 한다 — 짝이 없으면 몇 개인지 말하고 rc=1",
          "회전은 Horn 사원수법(자체 Jacobi)으로 최소제곱 적합한다. 외부 선형대수를 쓰지 않는다",
          "축이동(slide)이 0 이 아니면 **나사 운동**이다 — 단순 힌지가 아니라는 뜻이다",
          "잔차가 모델 치수에 견주어 크면 **강체가 아니다** — 변형이 섞인 파트는 힌지로 안 환원된다",
          "★군 묶기는 각·축·피벗·축이동이 **모두** 맞아야 한다. 각도만으로 묶으면 조용히 틀린다 —",
          "  같은 각 파트의 피벗이 pivot_tol 보다 흩어지면 그 산포를 **숫자로** 경고한다",
          "피벗은 축 위 어느 점이든 같다 — 파트 중심의 축 좌표를 가진 점으로 보고한다"])
op("refshell", "메시 생성", "2D 곡선을 폭으로 쓸어 QUAD4 기준 셸 생성", "기준셸 refshell 셸생성 shellmap 기준면 쓸기",
   "KooRemapper refshell <config.yaml>",
   files={"fold.yaml": """output: fold
arc_length: 10.0
fold_angle: 90.0
min_radius: 3.0
points: 201
""", "ref.yaml": """curve: fold_curve.csv
output: refshell.k
width: 2.0
thickness: 0.05
divisions: 20
"""},
   cmds=["KooRemapper foldsurface fold.yaml", "KooRemapper refshell ref.yaml"],
   outputs=["fold_curve.csv", "refshell.k"],
   invariants={"refshell.k": {"elements": 80, "keywords": ["*ELEMENT_SHELL", "*SECTION_SHELL"]}},
   notes=["곡선 CSV 는 `x`·`y` 칸을 **이름으로** 찾는다 — foldsurface 산출물이 그대로 맞는다",
          "곡선은 x-y 평면, 폭은 +z 로 쓴다",
          "divisions 를 주면 **등현 길이**로 다시 뽑는다. width_divisions 를 0 으로 두면 종횡비 1:1",
          "감김은 (a, d, c, b) — 법선이 ŵ x û 쪽이다(직선 곡선이면 정확히 +y)",
          "현은 호보다 짧다 — 입력 길이와의 편차를 찍고 0.01% 넘으면 경고한다",
          "*PART·*SECTION_SHELL·*MAT_ELASTIC 까지 써서 덱이 혼자 선다(미정의 참조 0건)"])
op("section", "정보·메타", "메시를 평면으로 잘라 요소 다각형 + 매니페스트", "단면 절단 section 적층 층 다각형 그림",
   "KooRemapper section <config.yaml>",
   needs=["examples/stackwrap/flat_stack.k"],
   files={"sec.yaml": """model: examples/stackwrap/flat_stack.k
output: stack
axis: auto
"""},
   cmds=["KooRemapper section sec.yaml"], outputs=["stack_section.json"],
   notes=["★2차 솔리드는 **코너로 그린다**(TET10 ELFORM 16·17 · 20/27/64절점 육면체 23·24·29 — 휜 모서리는 곧게).",
          "  실측: `convert type: tet10` 덱의 단면 총면적이 1차 원본과 같은 0.665(예전 리더는 앞 8칸만 담아 0.19).",
          "  **거절하는 것** — 코너 차례를 매뉴얼이 적지 않은 ELFORM 25~28 · 절점 칸이 모자란 카드(노드 8+2 쪼갬)",
          "**모서리 기반**이다 — 면 테이블로 짜면 TET4 가 틀린다(면 0·3 이 가짜 면으로 통과한다)",
          "육면체 12 모서리 표를 TET 에 쓰면 모서리 (n0,n2) 가 빠진다 → 종류별 표를 쓴다",
          "★`axis: auto` 는 ① 선에 가까운 축을 빼고 ② 파트를 가장 많이 만나는 축 ③ 동점이면 단면 bbox 넓이",
          "  '적층 방향에 수직' 이 규칙이 **아니다** — 실측 배터리 덱은 z 가 61 중 2파트, x·y 는 59파트",
          "★평면이 절점층에 정확히 걸리면(= 가장 보고 싶은 자리) **ε 비켜 다시 자르고 그 사실을 적는다**",
          "셸은 선분이 나온다 — 두께는 메시에 없고 요소 두께(*ELEMENT_SHELL_THICKNESS · _COMPOSITE …) · 없으면 *SECTION_SHELL 에서 읽으며 **출처를 적는다**.",
          "  자른 요소마다 제 두께로 띠를 그리고 파트 두께는 잘린 길이로 잰 평균이다(2026-12-22 — 전엔 섹션 T1 만 읽었다)",
          "매니페스트가 그림이 거짓말하지 않게 하는 장치다 — 축 선택 근거·맞은 파트 수/전체·절점 적중·",
          "  ε 비킴·퇴화 절단 수·단면 범위·종횡비·**최소 피처**·파트별 두께와 출처",
          "재질에서 E 를 읽지 못한 파트는 JSON 의 E 가 null 이고 그 파트를 [WARN] 한 줄로 댄다(2026-12-26 — 전엔 0 이었고 말이 없었다)",
          "단위를 주장하지 않는다 — LS-DYNA 덱은 단위를 담지 않는다",
          "산출은 JSON + **SVG** 다(덱은 쓰지 않는다). SVG 는 op 이 쓴다 — 프런트와 MCP 가 각각",
          "  그리면 구현이 둘이 되어 갈린다. 의존성은 0 이다",
          "`compare:` 로 두 덱을 한 그림에 — `mode: panels`(칸마다 축·축척 따로) 또는",
          "  `mode: overlay`(**같은 평면**으로 자르고 B 를 점선으로). 절점 번호가 짝이라 공짜다",
          "★비등방이 기본 — 등축으로 그리면 실제 적층(1:9,375)은 층이 안 보인다(0.081 px).",
          "  **확대 축과 배율을 그림 안에 적는다** — 적는 것이 기능의 일부다",
          "최소피처가 1.5 px 미만이면 '보이지 않는다' 고 말한다(획을 줄여도 안 보인다)",
          "파트 제목은 자유 텍스트다 — XML 이스케이프하고 제어문자는 ? 로 바꾸고 그 사실을 적는다",
          "메시를 **인클루드 닫힘까지** 읽는다(2026-10-16) — 마스터 덱도 자른다. 인클루드를 못 찾아 요소가 없으면 거절하고 그 파일을 짚는다"])
op("surfview", "정보·메타", "자유면만 직교투영·깊이정렬로 그린다", "자유면 표면 surfview 음영 투영 와이어",
   "KooRemapper surfview <config.yaml>",
   needs=["examples/stackwrap/flat_stack.k"],
   files={"sv.yaml": """model: examples/stackwrap/flat_stack.k
output: stack
azimuth: 35
elevation: 25
"""},
   cmds=["KooRemapper surfview sv.yaml"], outputs=["stack_surface.svg"],
   notes=["★2차 솔리드는 **코너로 그린다**(TET10 ELFORM 16·17 · 20/27/64절점 육면체 23·24·29 — 휜 모서리는 곧게).",
          "  실측: `convert type: tet10` 덱의 단면 총면적이 1차 원본과 같은 0.665(예전 리더는 앞 8칸만 담아 0.19).",
          "  **거절하는 것** — 코너 차례를 매뉴얼이 적지 않은 ELFORM 25~28 · 절점 칸이 모자란 카드(노드 8+2 쪼갬)",
          "자유면만 그린다 — 실측 286k 요소 덱에서 전체 면 855,575 중 자유면 57,098(6.7%)뿐이다",
          "★면도 **종류별 표**다 — 육면체 표로 세면 TET4 자유면이 4면이 아니라 5면(3개가 가짜)이 된다",
          "사각면은 삼각형 둘로 쪼갠다 — 그래야 TET 의 자유면 집합이 완전해진다",
          "음영은 법선과 보는 방향의 **절대** 각이다 — 부호를 쓰면 뒤집힌 요소에서 명암이 거꾸로 된다.",
          "  대신 **등진 삼각형 수**를 보고한다(닫힌 볼록체면 정확히 절반이어야 한다)",
          "★이 그림은 **등축**이다 — 3D 형상을 비등방으로 늘이면 모양 자체가 거짓이다.",
          "  적층이 얇게 보이는 것이 사실이고, 층 두께를 보려면 `section` 을 쓴다",
          "`wire: true` 면 모서리만. `ink_ratio` 가 1.0 을 넘으면 포화라고 경고한다(실측 1.94)",
          "삼각형을 **솎지 않는다** — 구멍이 뚫리면 그림이 거짓이다. 대신 SVG 크기를 말하고",
          "  5MB 를 넘으면 MCP 다운로드가 거절한다고 알린다(실측 12.2MB)",
          "메시를 **인클루드 닫힘까지** 읽는다(2026-10-16) — 마스터 덱도 그린다. 인클루드를 못 찾아 요소가 없으면 거절하고 그 까닭을 말한다"])
op("surfmesh", "정보·메타", "파트별 경계면을 삼각형 메시(바이너리 + JSON)로 — 3D 뷰어용", "표면 메시 surfmesh 3D 뷰어 경계면 삼각형 웹",
   "KooRemapper surfmesh <config.yaml>",
   needs=["examples/stackwrap/flat_stack.k"],
   files={"sm.yaml": """model: examples/stackwrap/flat_stack.k
output: stack
max_triangles: 8000000
outer_only: false        # true = 덱 전체의 바깥 면만(파트 사이 면 없음 — 실사용 덱에서 삼각형이 준다)
pids: [1, 2]             # 이 파트의 삼각형만(빼면 덱 전체)
"""},
   cmds=["KooRemapper surfmesh sm.yaml"], outputs=["stack_surfmesh.bin", "stack_surfmesh.json"],
   notes=["★**파트별** 경계면이다(전체 자유면이 아니다) — 한 파트 안에서 한 번만 나오는 면을 낸다. 두 파트 사이 면은 파트마다",
          "  하나씩(감김은 각자 바깥) 남아 평면으로 자른 단면에서 층 경계가 보인다. 그 수를 faces.interfaces 로 말한다",
          "  (실측 flat_stack.k 3층 360 HEX8 — 경계면 894 · 파트 사이 480 · 삼각형 1,788)",
          "면은 위상 정본(`topo::facesOf`)이다 — HEX8 6면 · TET4 4면 · PENTA6 5면. 사각면은 (0,1,2)·(0,2,3) 으로 쪼갠다",
          "셸은 제 면을 낸다(같은 파트 안에서 절점이 같은 셸은 하나만). 두께 셸(*ELEMENT_TSHELL)은 솔리드처럼 센다",
          "산출 — <output>_surfmesh.bin(리틀 엔디언: \"KRSM\" · u32 version 1 · n_vertices · n_triangles · n_parts ·",
          "  f32 위치 xyz · u32 절점 번호 · u32 꼭짓점 차례 셋씩 · u32 요소 번호) + <output>_surfmesh.json(파트 구간 ·",
          "  면 셈 · 뺀 것 · 알림). 삼각형은 pid 오름차순으로 파트마다 한 구간이다",
          "★2차 솔리드 — 기하를 믿을 수 없는 파트(ELFORM 25~28 · 칸이 모자란 카드)는 **거절하지 않고 그 파트만 뺀다**(rc 0 ·",
          "  skipped.second_order_pids · second_order_reason). 코너를 아는 2차(16·17·23·24·29)는 코너로 내고 notes 에 적는다",
          "보 · 이산 · 안전띠 · 플롯 · 질량 요소는 면이 없다 — 닫힘의 카드를 세어 skipped.line_elements 에 적기만 한다",
          "★옵션 변형(*ELEMENT_SOLID_ORTHO · _DOF · _H20 · 변환 옵션 · *ELEMENT_TSHELL_BETA · COMPOSITE)은 2026-12-04(D17)부터 리더가 읽어 그린다",
          "  (예전엔 「있다」 고만 적고 그리지 못했다). 리더가 아직 안 읽는 카드(모르는 옵션 · 쌓은 COMPOSITE)는 skipped.unread_elements",
          "  ({키워드: 수} · 줄 수를 모르는 변형은 데이터 줄 수 — 상한)와 notes 에 적는다. 그것만 있는 덱은 rc 1",
          "셸의 넷째 칸이 비었거나 0 이면 삼각 셸 · 겹친 절점은 한 번만 남기고 쪼갠다(셋이면 삼각형 하나) · 없는 절점 · 유한하지 않은 좌표의",
          "  삼각형은 빼고 notes 에 수를 적는다",
          "★outer_only: true — 덱 **전체의** 바깥 면만(surfview 자유면과 같은 셈). 솔리드 · 두께 셸 면은 모든 파트를 통틀어 한 번만",
          "  나오면 낸다. 셸은 늘 내되 같은 절점 집합은 하나(파트 번호가 작은 쪽). 셸이 덮은 솔리드 면은 바깥이 아니다 — surfview 는",
          "  그 셸까지 지워 구멍이 나지만 여기서는 셸을 낸다. 삼각형은 제 요소의 파트 구간에 놓인다 · faces.interfaces 0 · mode outer",
          "  (실측 611 MB 덱 — 파트별 10,810,548 → 바깥 5,741,748 · .bin 209 → 131 MB. 파트끼리 절점을 나누지 않는 덱은 줄지 않는다)",
          "★pids: [..] — 그 파트의 삼각형만(흐름 꼴 · `- n` 목록 · 한 값). 파트별 갈래는 고른 파트의 면만 세고, 바깥 갈래는 덱 전체로",
          "  가린 뒤 고른 파트 것만 남긴다(고르지 않은 파트의 셸은 덮지 않는다). 요소가 없는 번호는 pids_missing · notes, 하나도 없으면 rc 1.",
          "  `[]` 은 거절 · null 은 덱 전체 · 키가 둘이면 뒤의 것",
          "JSON 머리에 mode(part_boundary · outer) · pids_filter(목록 또는 null) · pids_missing. .bin 형식은 같다",
          "삼각형이 max_triangles(기본 8,000,000 — 고른 뒤의 수)를 넘으면 수를 말하고 rc 1 — 아무것도 쓰지 않는다. 요소가 없어도 rc 1.",
          "  거절이면 앞선 실행의 같은 이름 산출은 그대로 남는다. 쓰다 멈추면 이 실행의 두 이름(.bin · .json)을 다 지운다",
          "메시를 **인클루드 닫힘까지** 읽는다 — 마스터 덱도 낸다. 산출이 설정 · 모델 · 그 인클루드와 같은 파일이면 거절한다"])
op("decktables", "정보·메타", "파트·재질·섹션·접촉·세트 카드를 줄마다 표(JSON)로 — 덱 표(OData)용", "표 테이블 decktables OData 엑셀 재질 목록 섹션 목록 접촉 목록 세트 목록",
   "KooRemapper decktables <config.yaml>",
   needs=["examples/stackwrap/flat_stack.k"],
   files={"dt.yaml": """model: examples/stackwrap/flat_stack.k
output: stack
"""},
   cmds=["KooRemapper decktables dt.yaml"], outputs=["stack_decktables.json"],
   notes=["산출 — <output>_decktables.json: format · version · complete(인클루드 닫힘을 다 읽었나) · parts · materials · sections ·",
          "  contacts · sets · notes(못 담은 것 — 못 본 인클루드 · PID 가 매개변수인 파트 · 정의를 못 찾은 재질과 섹션)의 줄 목록. 카드 하나가 한 줄이고 row 가 덱 차례다 — 파트가 쓰지 않는 재질 · 두 번 정의한 번호(n_defs)도 그대로 낸다",
          "칸 이름은 매뉴얼 카드 칸 이름의 소문자다. 빈 칸 · 못 읽은 칸은 null — 까닭은 null_why · values_reason · members_reason",
          "접촉의 빈 칸은 LS-DYNA 기본값으로 채운다(적힌 0 은 0). 수가 아닌 칸(& 매개변수)은 null. 카드 자리가 다른 형(_2D_ · _ENTITY …)은 값이 null",
          "재질은 kind 로 가른다 — structural(MID) · thermal(TMID) · add_on(*MAT_ADD_* — MID 또는 PID). 값(ro · e · pr · sigy)은 리더가 칸 자리를 아는 꼴만",
          "세트는 멤버 수만 — ADD · GENERATE · COLLECT 를 푼 뒤의 수, 못 풀면 null 과 까닭",
          "첫 *END 앞까지 · 인클루드 닫힘까지 읽는다. 기하 · 질량은 `modelmeta`, 접촉 파트 쌍도 그쪽이다"])
op("meshtables", "정보·메타", "절점·요소·세트 멤버를 줄마다 표(TSV)로 — 덱 표(OData)용", "표 테이블 meshtables OData 엑셀 절점 목록 요소 목록 세트 멤버 좌표",
   "KooRemapper meshtables <config.yaml>",
   needs=["examples/stackwrap/flat_stack.k"],
   files={"mt.yaml": """model: examples/stackwrap/flat_stack.k
output: stack
"""},
   cmds=["KooRemapper meshtables mt.yaml"], outputs=["stack_nodes.tsv", "stack_elements.tsv", "stack_set_members.tsv", "stack_meshtables.json"],
   notes=["산출 — <output>_nodes.tsv(nid · x · y · z · tc · rc) · _elements.tsv(row · type · eid · pid · shape · n1 … n20 · thic1 … thic4 · mass) ·",
          "  _set_members.tsv(row · type · sid · member · n1 … n4). 첫 줄이 칸 이름이고 빈 칸은 값이 없다는 뜻이다",
          "덱에 적힌 그대로다 — 요소의 절점은 카드의 칸 차례(축퇴 요소도 접지 않는다)이고 shape 가 접은 꼴을 말한다. 접지 못한 꼴은 other",
          "세트 멤버는 ADD · GENERATE · COLLECT 를 푼 뒤다. 세그먼트는 member 대신 n1 … n4, 못 푼 세트는 줄이 없다",
          "<output>_meshtables.json 에 줄 수와 notes(표가 담지 못한 것 — 읽지 못한 카드 · 겹친 번호 · 이 표가 읽지 않는 요소 키워드)",
          "못 찾은 인클루드 · *INCLUDE_TRANSFORM · 절점과 요소 줄의 & 가 있으면 rc 1 — 모자란 표를 내지 않는다"])
op("stackdiagram", "정보·메타", "파트 축범위로 층 모식도 + 중립축", "적층 모식도 층 다이어그램 stackdiagram 중립축 두께",
   "KooRemapper stackdiagram <config.yaml>",
   needs=["examples/stackwrap/flat_stack.k"],
   files={"sd.yaml": """model: examples/stackwrap/flat_stack.k
output: stack
axis: z
"""},
   cmds=["KooRemapper stackdiagram sd.yaml"], outputs=["stack_stackdiagram.svg"],
   notes=["★2차 솔리드는 **코너로 그린다**(TET10 ELFORM 16·17 · 20/27/64절점 육면체 23·24·29 — 휜 모서리는 곧게).",
          "  실측: `convert type: tet10` 덱의 단면 총면적이 1차 원본과 같은 0.665(예전 리더는 앞 8칸만 담아 0.19).",
          "  **거절하는 것** — 코너 차례를 매뉴얼이 적지 않은 ELFORM 25~28 · 절점 칸이 모자란 카드(노드 8+2 쪼갬)",
          "격자를 자르지 않는다 — 파트별 **축 범위**(사실상 AABB)만 쓰는 **모식도**다.",
          "  그래서 평평한 적층에서는 빠르고 또렷하지만, 쓸 수 있는 덱이 제한된다",
          "★범위가 포개지는 적층(감긴 셀)은 **거절한다** — 포갠 것을 층처럼 쌓으면 층 순서가",
          "  거짓이 되고 그림은 그럴듯해 보인다. 그 덱은 `section` 으로 잘라서 봐야 한다",
          "  (`force: true` 로 넘길 수 있지만 그림에 '믿지 말라' 고 적는다)",
          "적층 전체를 **품는** 파트(케이스·탭)는 갈라내서 점선 외곽으로만 그린다 —",
          "  실측에서 '전체의 90% 이상' 같은 분수 문턱은 88.4% 에서 빗나갔다(셸 띠가 분모를 늘린다)",
          "`*MAT` 을 못 읽으면(포함 파일을 못 찾은 경우 등 — 닫힘 안의 `*MAT` 은 읽는다) 층은 그리고 **중립축만** 생략한다",
          "메시와 `*MAT` 을 **인클루드 닫힘까지** 읽는다(2026-10-16) — 마스터 덱도 그린다. 인클루드를 못 찾아 요소가 없으면 거절하고 그 까닭을 말한다",
          "중립축·굽힘강성은 `neutralaxis` 와 **같은 계산**이다 — 숫자가 서로 다르면 결함이다(셸 두께도 — 요소 두께가 먼저 · 2026-12-22)",
          "얇은 층은 min_bar_px 로 바닥 처리하므로 두께가 과장된다 — 그 층은 **옆 숫자가 참**이고",
          "  그림이 아니다. 몇 층을 바닥 처리했는지 말한다"])
op("id_floor", "메시 편집", "덱(인클루드 닫힘)의 번호 **바닥** — StepForge 조각을 요청할 때 줄 시작 번호 · 대응표 대조",
   "번호 바닥 시작 번호 발행 id floor stepforge 조각 node_start elem_start pid_start sid_start 대역",
   "KooRemapper id_floor <config.yaml>",
   needs=["examples/cad_solid_merge_to_deck/deck.k", "examples/cad_solid_merge_to_deck/stepforge_fragment.json"],
   files={"f.yaml": """model: examples/cad_solid_merge_to_deck/deck.k
output: floor.json
fragment_map: examples/cad_solid_merge_to_deck/stepforge_fragment.json
"""},
   cmds=["KooRemapper id_floor f.yaml"],
   outputs=["floor.json"],
   notes=["★**요청 때 발행**(2026-10-16) — 대역표를 두지 않는다. 조각을 요청할 때 이 op 이 낸 네 번호를",
          "  StepForge `export_part_fragment` 의 인자(`node_start`·`elem_start`·`pid_start`·`sid_start` — 이름 그대로)로 주면",
          "  조각이 그 번호로 쓰이고 `cad_solid_merge_to_deck` 가 **옮기지 않고** 넣는다(대응표 번호 = 덱 번호)",
          "바닥 = assemble 과 같은 커서(**인클루드 닫힘까지**)의 최대값 + 1. pid_start 는 PID·SECID·MID 셋의 최대값 위다",
          "  (SECID 는 *SECTION_* 블록을 카드 묶음으로 갈라 센다 — SOLID · SHELL · TSHELL 은 쌓인 묶음까지 정확히, 줄 수를 모르는 꼴은",
          "  행마다 첫 칸 숫자를 넉넉히 · 제목 · 두께 · 각도의 숫자는 SECID 가 아니다 · StepForge 591d5b5 와 같은 규칙 · 11-08 ·",
          "  번호 칸은 부호 +6 · 앞의 0 · 10 자리 · 묶음의 SECID 칸이면 실수 꼴 정수 6.0 도 그 번호다 — 11-08 S8 ·",
          "  줄 수를 모르는 꼴의 _TITLE 블록도 첫 줄은 제목이다 — 11-08 S10)",
          "  (열 재질 *MAT_THERMAL_* · *MAT_T01~T18 의 TMID 는 MID 와 독립된 번호라 세지 않는다 — Vol II 3-1 · 한 키워드 아래 쌓인 재질",
          "  묶음은 센다 — 줄 수를 아는 꼴은 묶음마다, 모르는 꼴은 행마다 첫 칸 숫자 · 2026-11-08)",
          "★요소 바닥은 **모든 요소 족**이다(2026-11-07) — 솔리드 · 셸 · 티쉘에 더해 보 · 이산 · 질량 · 안전띠 · 플롯 요소와",
          "  줄 수를 모르는 변형의 EID 까지 센다(리더는 그 요소를 메시에 담지 않는다). `cad_solid_merge_to_deck` 도 이 바닥으로 옮긴다",
          "  (조각은 셋을 같은 번호로 쓴다 — 삽입도 한 이동량으로 옮긴다)",
          "  칸으로 읽지 못한 보 족 줄(공백으로 가른 줄)은 EID 를 모르니 그 줄의 정수 최대까지 센다(2026-11-08)",
          "절점 바닥은 스칼라 절점(`*NODE_SCALAR` · `_VALUE` — 보 `_WARPAGE` 의 SN)까지 센다 — 그 번호는 `*NODE` 와 겹치면 안 된다",
          "`fragment_map` 을 주면 그 `ranges` 가 바닥 위인지 대조한다 — 아래에 걸치면 rc 1(그 조각은 넣을 때 옮겨진다)",
          "경계 문서의 `id_floor`(Q7 — 대응표의 `ranges` 를 읽어 대조한다)가 이 op 이다",
          "★네 번호 가운데 하나라도 LS-DYNA 정수 상한 2147483647 을 넘으면 내지 않는다 — rc 1 · JSON 없음(2026-11-21). 예전엔 요소 번호가",
          "  상한인 덱에 elem_start 2147483648 을 rc 0 으로 냈다(받는 쪽이 그 번호로 지으면 솔버가 못 읽는다) — 덱의 번호를 낮춘 뒤 다시 돌린다"])
op("rebind_entities_after_remesh", "메시 편집", "재메시 뒤 덧붙인 블록의 절점·파트·요소 번호를 새 덱 번호에 **다시 묶는다** — 절점은 (파트 이름, 좌표) · 파트는 제목 · 요소는 (파트, 절점 좌표)",
   "재결속 rebind remesh 재메시 번호 밀림 stepforge range_diff coord_sha 세트 SPC 이력 위치",
   "KooRemapper rebind_entities_after_remesh <config.yaml>",
   needs=["examples/rebind_entities_after_remesh/v1.k", "examples/rebind_entities_after_remesh/v2.k",
          "examples/rebind_entities_after_remesh/ours.k", "examples/rebind_entities_after_remesh/range_diff.json"],
   files={"rb.yaml": """old_deck: examples/rebind_entities_after_remesh/v1.k
new_deck: examples/rebind_entities_after_remesh/v2.k
entities: examples/rebind_entities_after_remesh/ours.k
output: ours_rebound.k
range_diff: examples/rebind_entities_after_remesh/range_diff.json
"""},
   cmds=["KooRemapper rebind_entities_after_remesh rb.yaml"],
   outputs=["ours_rebound.k"],
   notes=["경계 합의(StepForge §3-6 · Q12) — StepForge 덱은 메시 잡마다 파트 순서대로 **전역 재번호**한다. 그 위에",
          "  덧붙인 세트·SPC·이력·CNRB 를 새 덱 번호로 옮기는 것이 이 op 이다(구간 표 + 좌표 기준)",
          "★짝은 옛 절점의 (그 절점을 쓰는 파트 **이름**, 좌표 `%16.9e`×3)와 **정확히** 같은 새 절점이다 — 기본은 공차·가장",
          "  가까운 절점을 쓰지 않는다(물리가 조용히 바뀐다). 맞닿은 두 파트의 같은 자리 절점은 파트 이름으로 가른다",
          "`tolerance: <거리>` 를 **줄 때만**(2026-10-17) — 정확한 짝이 없는 절점을 같은 파트 안 그 거리의 새 절점이 **하나**일",
          "  때 짝짓는다(없거나 여럿이면 못 풂 · 옛 절점 둘이 새 절점 하나로 몰리면 거절). 몇 곳 · 가장 큰 거리를 말한다.",
          "  요소는 그때 (파트 제목, 짝지은 새 절점 번호 집합)으로 찾는다",
          "다시 구운 파트의 사라진 자리 · 짝이 여럿 · 정본이 칸 뜻을 단정 못 한 카드(초기변형률 · 세트 길이가 안 맞는 초기응력 ·",
          "  `_GENERATE` 세트 …) · 자유형식 줄 · 블록이 정의한 번호가 새 덱과 겹침 — 하나라도 있으면 **쓰지 않는다**(rc 1)",
          "  두 덱 어느 쪽이든 요소 번호가 겹쳐 리더가 앞 정의를 잃었으면(솔리드 1 · 셸 1 처럼 족을 건넌 겹침도) rc 1(2026-12-12 — 전엔 잃은",
          "  표로 짝을 지어 *SET_SOLID 의 1 을 셸의 새 번호로 옮기고 rc 0) · 요소 칸이 카드와 다른 족의 같은 번호를 가리켜도(옛 덱에 그 족 요소가",
          "  없다 — *SET_SHELL 의 1 에 솔리드 1 만 있을 때) 못 푼 참조로 rc 1(전엔 그 솔리드의 새 번호로 옮겼다)",
          "`range_diff` 를 주면 파트마다 `coords.before`/`after` 를 두 덱에서 **다시 재어** 대조한다 — 다르면 거절",
          "번호 칸만 같은 폭으로 바꾸고 나머지 바이트는 그대로다. 산출을 새 덱과 함께 `*INCLUDE` 해 쓴다",
          "두 덱은 `*INCLUDE` 로 쪼개져 있어도 된다(2026-10-17) — 닫힘을 **다** 읽어야 받는다(못 읽으면 거절). 절점 칸 자리는",
          "  `info --strict` 와 같은 정본(`parser/NodeRefs`) · 2차 솔리드는 중간절점의 소속까지 본다",
          "★v2 — 파트는 `*PART` 제목으로, 요소는 (파트 제목, 요소 절점 좌표 집합)으로 옮긴다(`*SET_PART` · 접촉 SSTYP 3 ·",
          "  강체 묶음 · 요소 세트 · 요소 이력 · 파트 감쇠 `*DAMPING_PART_MASS/STIFFNESS` · 초기응력 `*INITIAL_STRESS_SOLID/SHELL`",
          "  — 정본 `parser/IdRefs` · 초기응력은 카드 세트 길이를 NINT·NHISV·LARGE… 로 센다) · 요소 죽임 `*DEFINE_ELEMENT_DEATH_*`",
          "  (맨 · `_TITLE` 의 칸 1 = EID · `_SET` 은 세트 번호라 그대로 — 2026-12-11 · 사용자 결정 K5 · 전엔 그 카드가 든 블록을 거절했다)",
          "온도 · 열 하중 · 이력 _ID · _LOCAL · 선형 구속 · 점용접 · 보간 구속의 절점 줄도 번호만 제자리에서 바꾼다(2026-12-21 · 사용자 결정 — 전엔 그 카드가",
          "  든 블록을 거절했다 · 보간 ICID · 선형 구속 LCID 가 새 덱과 겹치면 거절)",
          "output 이 읽는 파일(설정 · old_deck · new_deck 과 그 인클루드 · entities · range_diff)과 같은 파일이면 rc 1 — 철자 · 링크가",
          "  달라도 같다(2026-11-07 전엔 entities 와 **문자열로만** 견줘 `./ours.k` 를 놓쳤다)"])
op("cad_solid_merge_to_deck", "메시 편집", "StepForge 조각(.k + 대응표)을 기존 덱에 **넣는다** — 계약 대조 · 번호 이동 · coord_sha 검산",
   "조각 삽입 fragment merge insert stepforge 대응표 coord_sha cad solid 넣기 경계",
   "KooRemapper cad_solid_merge_to_deck <config.yaml>",
   needs=["examples/cad_solid_merge_to_deck/deck.k", "examples/cad_solid_merge_to_deck/stepforge_fragment.k",
          "examples/cad_solid_merge_to_deck/stepforge_fragment.json"],
   files={"m.yaml": """model: examples/cad_solid_merge_to_deck/deck.k
output: merged.k
fragment: examples/cad_solid_merge_to_deck/stepforge_fragment.k
fragment_map: examples/cad_solid_merge_to_deck/stepforge_fragment.json
"""},
   cmds=["KooRemapper cad_solid_merge_to_deck m.yaml"],
   outputs=["merged.k", "merged_fragment_map.json"],
   notes=["경계 합의(StepForge `docs/BOUNDARY-DYNAFORGE.md` §3-3) — 조각을 **쓰는** 것은 StepForge, 기존 덱에",
          "  **넣는** 것은 이 op 이다(이미 있는 덱의 바이트를 바꾸는 일이라서)",
          "★대응표는 **계약의 칸 그대로** 읽는다 — 맨 위 넷(unit·frame·ranges·parts) · ranges 넷 · parts 여덟.",
          "  모르는 칸·빠진 칸은 **거절**한다. `ranges` 의 `null`(그 번호를 안 썼다)은 받는다",
          "★넣기 전에 조각을 대응표와 **대조**한다 — 번호가 ranges 안이고 lo·hi 가 실제 최소·최대인가 · 파트",
          "  집합 · 파트마다 요소 수·구간 · 그 요소가 쓰는 절점 = 절점 구간 · **coord_sha**(저쪽과 같은 식 —",
          "  `%16.9e` 셋씩 이은 줄을 정렬해 sha256 앞 16자). 하나라도 어긋나면 넣지 않는다(rc=1)",
          "★조각 번호가 이 덱(**인클루드 닫힘까지** 센 최대값 · 요소는 보 · 이산 · 질량 요소까지) **위에 있으면 옮기지 않는다** — 대응표 번호 = 덱 번호",
          "  (요청 때 발행 — `id_floor` 가 낸 시작 번호로 받은 조각). 최대값 이하에 걸치면 그 위로 옮긴다(과도기 길 —",
          "  저쪽 기본값 1 로 받은 조각). PID·SECID·MID 는 **한 이동량**이다(저쪽이 셋을 같은 번호로 쓴다)",
          "좌표 글자는 **바이트 그대로** 두고 번호 칸만 이 덱의 폭(8 · i10 이면 10)으로 쓴다. 넣을 블록을",
          "  **다시 읽어** coord_sha 를 한 번 더 잰다. long 덱은 받지 않는다",
          "unit 은 `deck_unit`(기본 mm-t-s)과 같아야 하고 frame 은 world 여야 한다 — 환산·변환은 하지 않는다",
          "계약 밖 키워드(`*SET_*`·`*MAT_ADD_*`·열 재질 `*MAT_THERMAL_*` · 번호 이름 `*MAT_T01`~`T18` …)가 든 조각·`ranges.sid` 가 null 이 아닌 조각은 거절",
          "  (번호 이름은 2026-11-08 전엔 받았다)",
          "저쪽 자리표시 물성(RO = E = 1.0)은 그대로 넣되 MID 마다 **경고**한다 — 해석 전에 바꿀 것",
          "산출 둘 — `<output>.k` · `<output>_fragment_map.json`(같은 칸 집합의 대응표를 **덱 번호**로 옮긴 것)",
          "  둘 중 하나가 model · 그 인클루드 · fragment · fragment_map · 설정과 같은 파일이면 덱을 쓰기 전에 rc 1(2026-11-07)"])
op("place_fragment", "메시 편집", "부품 앱(방열 시트 · 무선충전 · 패키지 · 회로 기판)이 낸 조각 덱을 덱의 **파트 자리에 넣는다** — 번호 · 자리 · 단위를 바꾸고 참조를 새 파트로 옮긴다",
   "조각 fragment 부품 파트 바꿔 넣기 교체 자리표시 placeholder ThermalForge MagneticsForge PackageForge PCBForge INCLUDE_TRANSFORM 단위 변환 회전 휨 warpage",
   "KooRemapper place_fragment <config.yaml>",
   needs=["examples/place_fragment/deck.k", "examples/place_fragment/vc_part.k", "examples/place_fragment/pcb.k", "examples/place_fragment/pcb_warpage.k"],
   files={"p.yaml": """model: examples/place_fragment/deck.k
output: deck_vc
fragment: examples/place_fragment/vc_part.k
target_pid: 40
align: bottom
""", "b.yaml": """model: examples/place_fragment/deck.k
output: deck_board
fragment: examples/place_fragment/pcb.k
fragment_extra: examples/place_fragment/pcb_warpage.k
target_pid: 40
at: [7, 2, 1]
angle: 90
fragment_units: kg-mm-ms
deck_units: t-mm-s
""", "s.yaml": """model: examples/place_fragment/deck.k
output: deck_on
slots:
  - slot: vapor chamber
    fragment: examples/place_fragment/vc_part.k
    target_pid: 40
    align: bottom
"""},
   cmds=["KooRemapper place_fragment p.yaml", "KooRemapper place_fragment b.yaml", "KooRemapper place_fragment s.yaml"],
   outputs=["deck_vc.k", "deck_vc_place_fragment.json", "deck_board.k", "deck_board_place_fragment.json", "deck_on.k", "deck_on_place_fragment.json"],
   invariants={"deck_vc.k": {"elements": 5}, "deck_board.k": {"elements": 5}, "deck_on.k": {"elements": 5}},
   notes=["model · output · fragment 가 필요하다. fragment_extra 는 조각의 나머지 파일 하나(PCBForge 의 pcb_warpage.k) — 두 파일을 한 조각으로 읽은 뒤 바꾼다",
          "target_pid(s) — 비울 파트. 그 요소 · `*PART` · 남이 안 쓰는 절점을 지운다. 빼면 더하기만 한다. 비운 PID 는 다시 쓰지 않는다(조각의 새 판은 예외 — 아래)",
          "slots — 자리 여럿을 한 번에 바꾼다. 항목마다 slot(이름) · fragment · fragment_extra · target_pid(s) · at 또는 align · axis · angle · fragment_units 를 적고, model · output ·",
          "  deck_units · pid_refs · flatten_includes · report 는 맨 위에 적는다. 적은 차례대로 넣으며 한 자리라도 넣지 못하면 아무것도 쓰지 않는다(rc 1). 두 자리가 파트를 나눠 쓰거나, 놓은 조각이 비운 파트와 만나지 않으면 rc 1.",
          "  끈 자리(적지 않은 부품)의 부품 · 요소 · 절점 · 재질은 그대로다. 되돌리는 op 은 없다 — 원래 덱에서 켤 자리만 적어 다시 짓는다. 보고서는 자리마다 하나씩 slots[] 에 모은다",
          "자리는 하나만 — at: [x, y, z](조각의 원점이 갈 자리) 또는 align: bottom | center | top(비운 파트의 가장 얇은 축에서 바닥 · 가운데 · 윗면을",
          "  맞추고 나머지 두 축은 가운데를 맞춘다. 셸은 두께와 NLOC 를 센다). 둘 다 없거나 둘 다 있으면 rc 1",
          "target_fragment: <이름> — 전에 이 op 으로 넣은 조각을 새 판으로 간다(target_pids 대신). 그 조각이 가져온 재질 · 세트 · 접촉까지 통째로 비우고, 적지 않은",
          "  at · angle · 단위는 지난번 값을 쓴다. 그 뒤로 옮겨진 조각이면 지금 자리의 at 값을 말하고, 돌려진 조각이면 at(또는 align)과 angle 을 함께 적으라며 rc 1",
          "  제목이 같은 파트 · 섹션 · 재질 · 세트 · 곡선은 옛 번호를 물려받는다(대소문자 · 빈칸 수는 안 가린다. 세트는 종류마다 따로, 재질은 강체끼리 · 변형체끼리) —",
          "  조각 밖에서 그 번호를 적은 접촉 · 구속 · 하중이 그대로 이어진다. 앱은 이름을 판마다 같게 낸다. 조각 밖의 카드가 쓰는 것이 새 판에 없으면 새 판에 있는",
          "  번호와 이름을 대고 rc 1. 새로 생긴 파트가 들어가지 않은 자리, 넣은 뒤에 손으로 고친 조각의 카드, 이제 새 조각에 걸리는 번호는 경고한다",
          "  표시 줄 사이에 사람이 넣은 카드가 있으면 rc 1 — 「(끝)」 줄 아래로 옮긴다. 같은 이름이 둘이거나 표시 줄이 지워졌으면 rc 1 — target_pids 로 적는다",
          "axis(기본 [0, 0, 1]) · angle(도) — 조각 원점을 지나는 축으로 돌린 뒤 옮긴다. 재질 방향(AOPT) · 요소 방향 · 초기 응력(전역 성분) · 기준 형상도 함께 돈다.",
          "  방향 칸을 모르는 재질 · 이력 변수가 있는 초기 응력은 이름을 대고 거절한다",
          "번호 — 절점 · 요소 · 파트 · 섹션 · 재질 · 열 재질 · 모래시계 · 세트 · 곡선 · 접촉마다, 덱(인클루드까지)과 하나도 안 겹치면 그대로, 겹치면 그 종류를 통째로",
          "  덱의 가장 큰 번호 위로 민다. 칸에 안 들어가면(I8 은 99,999,999) rc 1. 비운 번호가 없는 번호 범위 세트(고정 지그의 9000 ~ 9999)도 피한다",
          "인클루드 — 다 읽지 못하면(없는 파일 · `*INCLUDE_TRANSFORM`) rc 1, pid_refs: warn 이면 알리고 쓴다. 인클루드가 남는 산출은 덱과 같은 폴더에 쓴다",
          "단위 — fragment_units · deck_units 에 t-mm-s | kg-mm-ms | g-mm-ms | kg-m-s 를 **둘 다** 적으면 바꾼다. 둘 다 빼면 바꾸지 않되, 구조 재질의 밀도가 250 배",
          "  넘게 다르면 멈추고 무엇을 적을지 말한다. 단위를 다 아는 카드만 바꾼다 — 곡선 · 이력 변수가 든 초기 응력 · 모르는 재질이 있으면 거절",
          "받는 카드 — 절점 · 솔리드 · 셸 · 두께 셸 요소(`_BETA` 까지), `*PART` · `*PART_COMPOSITE`(_TSHELL · _LONG · _CONTACT 와 그 조합), 솔리드 · 셸 섹션, 모래시계,",
          "  구조 재질, 열 재질, `*MAT_ADD_THERMAL_EXPANSION` · `*MAT_ADD_EROSION`(손상 모형 없이 — IDAM 0), 곡선 · 함수, 파트 · 절점 · 세그먼트 · 셸 · 솔리드 세트, TIED · AUTOMATIC 접촉, 초기 응력(솔리드 · 셸 · 두께 셸), `*INITIAL_FOAM_REFERENCE_GEOMETRY`.",
          "  그 밖(해석 설정 · 하중 · 구속 · 인클루드 · 변수 …)은 이름을 대고 거절한다 — 부품 앱에서 「부품만(part only)」 으로 내보낸 조각을 준다",
          "참조 — 파트 세트(목록 · 열 · 옵션 · 범위) · 다른 세트의 PART 줄 · 접촉의 파트 면(새 파트가 여럿이면 새 파트 세트로) · 파트 초기 속도 · 파트 중력 · 감쇠 · 이력을",
          "  새 파트로 옮긴다. 비운 파트의 절점 · 요소 · 면을 가리키던 자리, 이웃 파트와 나눠 쓰던 절점, 강제 운동 · 강체 묶기, 번호를 매개변수로 적은 줄은 옮길 수 없다 —",
          "  pid_refs: strict(기본)는 목록을 내고 **아무것도 쓰지 않고** rc 1, warn 은 세트에서 치우고 쓰되 치우면 뜻이 바뀌는 카드의 번호는 남기고 경고한다.",
          "  이웃과 붙어 있던 자리는 tied 접촉으로 묶는다(contact)",
          "쓰기 전에 info 와 같은 참조 검사를 앞뒤로 견줘, 입력 덱에 없던 항목이 생기면 rc 1(쓰지 않는다)",
          "비울 파트가 인클루드 안에 있으면 rc 1 — flatten_includes: true 로 한 덱으로 펼쳐 돌린다",
          "산출 둘 — `<output>.k` · `<output>_place_fragment.json`(report 로 바꾼다 — 상자 · 가운데 이동 · 비운 파트와 새 파트의 질량 · 번호 구간 · 옛 파트가 간 곳 · 옮긴 자리(접촉 · 세트는 번호와 제목) · 경고)",
          "층 파트가 있는데 덱의 `*CONTROL_SHELL` LAMSHT 가 꺼져 있으면(셸 3 · 두께 셸 4 · 둘 다 5) 경고한다",
          "새 파트에 닿는 묶는 접촉(TIED · TIEBREAK)에서 새 파트의 면이 상대 면과 묶임 거리(Vol_I 11-124 · AUTOMATIC 의 TIEBREAK 는 11-41)보다 벌어져 묶일 절점이 하나도 없으면 접촉의 줄과 두 거리를 경고한다.",
          "  묶는 규칙이 다른 꼴(MORTAR · TIED_WELD · SPOTWELD · 한 면 안의 묶음)은 재지 못했다고 말한다. 접촉 카드는 그대로 둔다"])
op("relaxbundle", "솔버 설정", "이완을 **돌리기 전에** — 눌린 부품과 닿는 이웃만 잘라 균형을 푸는 작은 덱(bundle.k)과 기록(bundle.json)을 낸다. 풀지는 않는다(relax 는 덱 전체에 이완 카드를 넣고 빼는 명령이다)",
   "이완 묶음 자르기 눌린 폼 테이프 가스켓 초기응력 평형 dynain 이웃 접촉 implicit relaxation bundle springback",
   "KooRemapper relaxbundle <config.yaml>",
   needs=["examples/relaxbundle/full.k"],
   files={"b.yaml": """model: examples/relaxbundle/full.k
core: [20, 30, 40]
neighbors: {rings: 1, touching: true}
fix_far_boundary: true
solver: implicit
contact: {tied_install: as_sliding}
output: bundle
"""},
   cmds=["KooRemapper relaxbundle b.yaml"],
   outputs=["bundle/bundle.k", "bundle/bundle.json"],
   invariants={"bundle/bundle.k": {"elements": 20}},
   notes=["차례 — relaxbundle(자르기) → 솔버 → relaxjudge(정말 풀렸나) → statetransfer(풀린 상태를 낙하 덱에)",
          "model · core · output(폴더)이 필요하다. 절점 · 요소 · 파트 · 접촉 번호는 원래 덱 그대로다",
          "이웃 — 절점을 나누거나 구속 · 묶는 접촉으로 이어졌거나 neighbors.gap(기본 auto — 0.05 와 둘레의 가장 얇은 층의 0.3 배 가운데 작은 쪽) 안에 닿은 부품을 neighbors.rings(기본 1) 겹까지. touching: false 는 닿기만 한 것을 뺀다. exclude 로 뺀 이웃은 경고한다",
          "접촉 — 두 쪽이 다 안에 있는 것은 빠짐없이 가져온다. 원래 덱 · 두 쪽이 안쪽 · 묶음의 수를 형마다 bundle.json 의 contact_counts 에 적고, 낸 덱을 되읽어 센다. 면이 어느 파트인지 풀지 못하면 멈춘다(4)",
          "  눌린 부품(core)과 이웃을 묶는 접촉(TIED · TIEBREAK)은 풀 때만 일반 접촉으로 바꾼다 — 묶인 채로는 미끄러져 균형을 찾지 못한다. core 끼리 묶인 것은 그대로. contact.tied_install: keep 이면 모두 그대로",
          "  한 접촉이 두 뜻으로 묶으면 4 — contact.install_cids 에 풀어 둘 번호를 적는다. 묶는 접촉에 마찰이 없으면 contact.friction(기본 0.2)을 어림으로 쓰고 assumptions 에 적는다",
          "떼어 낸 자리(fix_far_boundary) — 뺀 부품과 절점을 나누던 곳 · 잘린 구속의 절점 · 가장 바깥 겹의 바깥면을 고정한다. 강체는 *MAT_RIGID 에서. 고정한 자리가 이웃 두께의 5 배보다 가까우면 경고한다",
          "떠 있는 부품 — 묶이지도 닿지도 고정되지도 않은 부품이 있으면 이름을 대고 4",
          "초기응력(*INITIAL_STRESS_SOLID · _SHELL · _TSHELL)과 기준 형상은 묶음의 요소 · 절점에 걸린 것만 — 덱 · 인클루드 · initial 에 적은 파일에서",
          "풀이 — solver: implicit(기본)은 정적으로 푼다. 안정화 스프링은 절반에서 걷고 뒤의 절반을 스프링 없이 푼다. explicit 은 동적 이완(감쇠 damping 0.995 이하 · 이완하면서도 이력을 낸다)",
          "  relax_time: auto 는 가장 느린 부품의 시간 상수 다섯 배로 어림한다 — 식과 값은 bundle.json 의 solve.estimate. 백만 걸음이 넘으면 4 — 암시적으로 푼다",
          "  *INTERFACE_SPRINGBACK_LSDYNA 가 묶음의 전 파트를 dynain 으로 낸다. glstat · matsum · rcforc · nodout 은 글로도 낸다(BINARY 3) — relaxjudge 가 읽는다",
          "뺀 것 — 중력 · 하중 · 속도 · 바닥 · 감쇠 · 원래의 풀이 설정. 무엇을 왜 뺐는지 dropped 에 적는다",
          "끝 코드 — 0 됨 · 1 설정이나 입력이 틀림 · 2 내부 오류 · 3 적은 부품 · 접촉이 덱에 없음 · 4 거절 · 5 낸 덱을 되읽으니 다름. 0 이 아니면 덱을 쓰지 않는다(앞서 낸 bundle.k 는 그대로 두고 bundle.json 의 status 가 refused · failed)",
          "★LS-DYNA 로 돌려 확인하지 못했다(2026-12-27) — 풀이 카드는 설명서(R16)의 표를 따랐다. 솔리드가 적은 응력에서 시작하는지는 첫 상태의 응력으로 확인한다"])
op("relaxjudge", "정보·메타", "이완을 **돌린 뒤에** — 솔버의 글 출력(glstat · matsum · rcforc · nodout · relax · 끝남 글)을 읽어 정말 풀렸는지 합격 · 불합격 · 판정 못 함을 정한다",
   "이완 판정 수렴 풀림 확인 glstat matsum rcforc nodout 운동에너지 반력 converged judge",
   "KooRemapper relaxjudge <config.yaml>",
   needs=["examples/relaxjudge/bundle.json"] + ["examples/relaxjudge/run/" + n for n in ("glstat", "matsum", "rcforc", "nodout", "mes0000")],
   files={"j.yaml": """results: examples/relaxjudge/run
bundle: examples/relaxjudge/bundle.json
output: judge.json
"""},
   cmds=["KooRemapper relaxjudge j.yaml"],
   outputs=["judge.json"],
   notes=["results(출력 폴더)가 필요하다. bundle(relaxbundle 의 bundle.json)을 주면 풀이 · 허용값 · 끝 시각 · 접촉의 부품을 안다. output 을 빼면 relaxjudge.json",
          "보는 것 — ended(왜 끝났나 — 수렴인지 끝 시각인지) · energy_ratio(운동 ÷ 내부에너지, limits.energy_ratio 0.01) · energy_rise(왜곡 운동에너지가 다시 오르나, 3 배) ·",
          "  drift(마지막 20 % 의 절점 이동, 0.001) · force_change(그동안의 접촉 반력 변화, 0.03). manifest 를 주면 pressure(기둥 모델 압력과의 차, 0.05) · thickness(두께의 차, 0.01)도",
          "하나라도 넘으면 불합격(5). 볼 출력이 없거나 짧으면 합격이 아니라 「판정 못 함」(3) — 무엇이 없는지 말한다. 끝 시각에서 끝난 풀이는 나머지를 모두 지나야 합격이다",
          "이진(d3plot · binout)은 읽지 않는다 — *DATABASE_ 카드의 BINARY 를 3 으로 두어 글로도 낸다(relaxbundle 이 그렇게 적는다)",
          "명시적 이완 동안의 이력이 없으면(IDRFLG 가 -1 이 아니면 그렇다) 이완 뒤 감쇠 없이 흘린 구간으로 보되, 가장 느린 움직임의 반 주기를 덮을 때만 — 아니면 판정 못 함",
          "manifest(*.prestress.json)를 주면 판정을 judge 칸에 넣은 새 이력을 산출 옆에 낸다. 합격이면 state 가 relaxed",
          "출력의 꼴은 실제 파일(R13 · R16.1)과 맞췄다. 옛 rcforc 의 slave / master 글자와 오류로 끝난 글은 짐작이다"])
op("statetransfer", "변형·초기응력", "판정이 **끝난 뒤에** — 풀린 상태(dynain 의 좌표 · 응력 · 기준 형상)를 낙하 덱의 고른 부품에만 번호로 옮긴다. 절점 · 요소를 두 번 정의하지 않는다",
   "dynain 상태 옮기기 이완 결과 낙하 덱 초기응력 좌표 회전 자세 응력 텐서 INITIAL_STRESS_SOLID springback transfer",
   "KooRemapper statetransfer <config.yaml>",
   needs=["examples/statetransfer/drop.k", "examples/statetransfer/dynain"],
   files={"t.yaml": """model: examples/statetransfer/drop.k
dynain: examples/statetransfer/dynain
parts: [20, 30, 40]
output: drop_relaxed.k
"""},
   cmds=["KooRemapper statetransfer t.yaml"],
   outputs=["drop_relaxed.k", "drop_relaxed.statetransfer.json"],
   invariants={"drop_relaxed.k": {"elements": 21, "keywords": ["*INITIAL_STRESS_SOLID"]}},
   notes=["model(낙하 덱) · dynain · parts · output 이 필요하다. parts 에 없는 부품 · 강체의 절점 · 다른 카드는 글자까지 그대로다",
          "그 부품의 *NODE 줄에 풀린 좌표를, *INITIAL_STRESS_SOLID 에 응력과 이력 변수를 적는다. 덱에 이미 있던 그 요소의 응력은 바꾸고 수를 적는다(두 번 넣지 않는다)",
          "기준 형상을 가진 부품은 응력 대신 *INITIAL_FOAM_REFERENCE_GEOMETRY 줄을 옮긴다. dynain 에도 덱에도 줄이 없으면 reference 에 그 파일을 준다",
          "rotate — axis: [x, y, z] 와 angle(도), 또는 matrix(아홉 수). center · translate 도 받는다. 좌표 · 기준 형상 · 응력 텐서(R S R^T)가 함께 돈다. 이력 변수가 있으면 거절하고 history: keep 이면 돌리지 않은 채 옮긴다",
          "짝은 번호로 찾고 파트와 절점이 같아야 한다. 짝 없는 요소 · 바뀐 연결 · max_shift(기본 — 옮길 부품 크기의 1/10)보다 큰 이동은 4. unmatched: allow 면 덱에 있던 그대로 두고 센다",
          "수는 고정 폭으로 읽는다 — 붙은 수(음수 · 큰 지수)도 바르게 읽는다. 셸 · 두께 셸 · 보의 응력은 옮기지 않는다",
          "산출 — 덱과 <output>.statetransfer.json(옮긴 수 · 바꾼 수 · 버린 수 · 짝 없는 수 · 덱의 요소 수). manifest 를 주면 state 가 applied 인 새 이력. 그 이력의 이완 판정이 불합격이면 옮기지 않는다(4)",
          "끝 코드 — 0 됨 · 1 설정이나 입력이 틀림 · 3 적은 부품이 덱에 없음 · 4 거절 · 5 낸 덱을 되읽으니 다름. 0 이 아니면 덱을 쓰지 않는다",
          "★솔버가 카드를 몇 개 받아들였는지는 이 명령이 알 수 없다(read_by_solver 는 비운다) — LS-DYNA 로 확인하지 못했다(2026-12-27)"])
op("apply_carryover_plan", "메시 편집", "StepForge 이월 계획(plan.json 판 1 · 2 · 변위장 · 조각 · 새 셸 섹션)을 덱 PID 마다 **적용한다** — keep · transform · morph · remesh · delete · 새 파트",
   "이월 carryover 계획 plan CAD 개정 변위장 field morph transform remesh delete 바꿔 넣기 stepforge 적용",
   "KooRemapper apply_carryover_plan <config.yaml>",
   needs=["examples/apply_carryover_plan/deck.k", "examples/apply_carryover_plan/plan.json",
          "examples/apply_carryover_plan/field_2.bin", "examples/apply_carryover_plan/fragment_4.k",
          "examples/apply_carryover_plan/fragment_5.k", "examples/apply_carryover_plan/fragment_6.k"],
   files={"c.yaml": """model: examples/apply_carryover_plan/deck.k
plan: examples/apply_carryover_plan/plan.json
output: deck_applied.k
"""},
   cmds=["KooRemapper apply_carryover_plan c.yaml"],
   outputs=["deck_applied.k", "deck_applied_carryover.json"],
   invariants={"deck_applied.k": {"elements": 3429}},
   notes=["StepForge 가 CAD 개정을 해석 덱으로 이월하는 재료(계획 · 변위장 · 조각)를 내고, 덱을 고치는 것은 이 op 이다(경계 합의 §1).",
          "  꼴은 우리 답신 `docs/requests/stepforge-carryover-reply-2026-11-07.md`(Q1~Q8) 그대로",
          "★계획 판 1 · 2 를 **칸 그대로** 읽는다(칸 표는 판마다 하나 — 판 2 는 StepForge 요청서 §10 의 칸을 더했다) — 모르는 칸 · 빠진 칸 ·",
          "  format · version(1 · 2) · unit(mm-t-s) · frame(world)이 다르면 거절. 판 2 의 summary 는 actions · sections · failed 를 줄과 대조한다",
          "  동반 파일(field_<PID>.bin · fragment_<PID>.k · 판 2 의 section_<PID>.k)은 **plan.json 폴더**에서 이름으로 찾고 sha256 · 바이트로",
          "  대조한다. 조각만은 바이트가 달라도(개행 · 공백) **값 대조**(번호 구간 · 수 · PID · SECID · MID · 요소 꼴 · 섹션 카드)가 지나면 받고 경고",
          "  조각 맨 앞의 UTF-8 BOM 은 떼고 받는다 — 조각 이름을 대는 경고 fragment_bom 한 줄 · 지문은 뗀 바이트로도 견준다(2026-12-03 —",
          "  예전엔 거절 rc 1) · 계획(plan.json)의 BOM 은 거절 그대로(plan_json)",
          "★계획은 **그 덱의 것**이어야 한다(deck.sha256 = 덱 파일 바이트). long 폭 덱은 받지 않는다. 지문은 담은 줄을 낸 바이트의",
          "  것이어야 한다 — 담은 뒤 주 덱 · 인클루드 파일이 바뀌면(잰 바이트가 담은 줄을 내지 않으면) deck_changed 로 거절",
          "★`*INCLUDE` 가 있는 덱은 판 2 만 받는다 — deck.includes(주 덱 폴더 기준 상대 경로 · 바이트 sha256 · LS-DYNA 가 읽는 차례 · 파일마다",
          "  한 번)가 우리 닫힘과 같아야 한다(닫힘을 다 못 읽으면 거절). 사전 검사는 닫힘 **전체**를 읽기만 하고(참조 · 나눠 쓴 절점 · 세트 ·",
          "  접촉 · 번호 바닥 · SECID) **주 덱만 고친다** — 고칠 자리(바꿀 PID 의 요소 · 그 절점 · `*PART` · 새 섹션이 옮길 옛 섹션 카드)가",
          "  인클루드 파일에 있으면 거절하고 (파일 · PID · 무엇) 목록을 낸다(include_edit · 사용자 결정 11-07). 인클루드 파일은 쓰지 않는다 —",
          "  산출은 `*INCLUDE` 줄을 그대로 두고 덱과 **같은 폴더**에만 쓴다(다르면 다른 파일을 끌어온다 — include_output) · 닫힘째 다시 읽어 대조한다.",
          "  다시 읽을 때 인클루드 이름은 output 을 준 그대로의 폴더에서 푼다(임시 파일이 링크 너머 · 시스템 임시 폴더에 있어도 — 11-08 S6)",
          "  「덱의 폴더」 는 model 경로를 준 그대로의 폴더다 — 덱이 심볼릭 링크면 링크가 놓인 자리(LS-DYNA 가 상대 이름을 푸는 자리)",
          "  판 1 계획은 `*INCLUDE` 가 있으면 거절(deck.includes 가 없다)",
          "★판 2 — 줄마다 덱 자리(parts[].deck — 절점 · 요소 번호 범위와 수 · 이어짐 · SECID · MID)를 닫힘째 다시 세어(StepForge part_ranges 와 같은 셈)",
          "  견준다. 다르면 손대는 줄(transform · morph · remesh · delete)은 거절(deck_range — 칸 · 계획 값 · 우리 값), keep · review 는 경고(사용자",
          "  결정 11-07). 지우기 · 바꿔 넣기 번호는 늘 그 PID 의 요소에서 구한다(범위로 고르지 않는다 — 이어짐이 깨진 손 덱)",
          "★판 2 셸 두께가 바뀐 모프 — field.new_section 이 지은 카드(section_<PID>.k: *KEYWORD · 셸 섹션 카드 하나 · *END)는 덱의 옛 카드(그 PID",
          "  *PART 의 SECID — 주 덱)를 **그대로 옮겨** SECID(Card 1 앞 10칸) · T1~T4(Card 2 앞 40칸)만 바꾼 것이어야 한다(줄마다 견준다 · 다르면",
          "  new_section). SECID 는 계획 값 · 닫힘에 없음 · deck.max.secid 위 · 조각의 새 섹션 뒤 줄 차례(secid_collision · secid_order).",
          "  Card 1 의 ELFORM · NIP · ICOMP 는 실수 꼴로 쓴 정수(5.000e+00)도 그 정수로 읽는다(StepForge 권고 D-681 — 정수가 아닌 값 ·",
          "  10진이 아닌 꼴(0x2 · inf)은 거절 · 덱 칸은 10진만)",
          "  조각의 MID 는 구조 재질이어야 한다 — 열 재질(*MAT_THERMAL_* · *MAT_T01~T18)의 TMID 는 MID 가 아니다(StepForge 권고 D-681)",
          "  「닫힘에 없음」 · 「가장 큰 SECID 위」 는 공용 번호 커서와 같은 셈이다 — 섹션 블록을 카드 묶음으로 갈라 쌓인 묶음까지 정확히",
          "  (줄 수를 모르는 꼴만 행마다 넉넉히 · 제목 · 두께 · 각도의 숫자는 SECID 가 아니다 · 조각의 새 섹션도 같다 · 11-08 ·",
          "  쌓인 묶음의 SECID 칸은 +9 · 0000000009 · 9.0 도 9 다 — 예전엔 그 옆에 새 섹션 9 를 썼다 · 11-08 S8 ·",
          "  줄 수를 모르는 꼴의 _TITLE 블록도 첫 줄은 제목이다 — 예전엔 *SECTION_SEATBELT_TITLE 의 제목 2024 로 거짓 secid_order · S10)",
          "  넣고 그 PID *PART 의 SECID 만 잇는다(같은 섹션을 쓰는 다른 파트는 그대로). new_section null 이면 섹션 그대로(두께 칸이 있어도) ·",
          "  못 지었으면(secid null · instead) 거절 · 요소마다 두께(*ELEMENT_SHELL_THICKNESS 류 THIC)를 싣는 PID 는 거절(element_thickness)",
          "★판 2 — 강체가 아닌 옮김은 계획이 review 로 돌린다(refused_transform — 옮기지 않고 보고에 그대로 되돌려 준다) · deck_from(raw · mesh)은",
          "  보고에 되돌려 줄 뿐이다(덱은 model 로 받고 relpath 로 찾지 않는다)",
          "★사전 검사는 **전부 아니면 전무** — 걸린 것을 **모두** 보고에 담고 덱을 쓰지 않는다(rc 1, 덱이 반쯤 고쳐진 채 남지 않게)",
          "처리 — keep · review: 그대로(touches_changed · absorbed 는 보고에) · transform: 강체 4×4(RᵀR = I · det 1 을 1e-6 안 — StepForge 는",
          "  칸을 9 자리로 반올림한다 · 마지막 행 0 0 0 1)를 그 PID 요소의 절점 **전부**(2차 중간절점 · 셸 N5-N8 까지)에 — 돌리면 절점만 돌고",
          "  재질 축 · 좌표계 · MCID · 초기 응력은 그대로라 경고(orientation_not_rotated) · morph: 변위장을 더한다(절점 = 그 PID 요소의 절점 전부)",
          "  · remesh: 그 PID 의 요소 · 절점을 걷고 조각을 **같은 PID** 로(new_section 이면 그 카드를 넣고 `*PART` 의 SECID 만 잇는다)",
          "  · delete: 요소 · 절점 · `*PART` 를 지운다(`*SECTION` · `*MAT` 은 남긴다) · 새 파트: 조각을 넣는다(물성은 사람이 맞춘다 — 경고)",
          "★거절하는 것(사용자 결정 11-07) — 다른 PID · 보 · 이산 · 질량 · 안전띠 · 플롯 요소와 **나눠 쓰는 절점**(계획의 shared_nodes ·",
          "  변위장의 나눠 쓴 비트도) · 바꿔 넣거나 지우는 PID 를 **절점 · 세그먼트 · 요소로** 가리키는 세트 · 접촉 · 이력 …(PID 로 건",
          "  참조는 바꿔 넣기에서 살고 지우기는 막는다) · 정본(NodeRefs · IdRefs)이 칸 뜻을 단정하지 못한 카드 · 정본이 보지도 세지도 않고",
          "  참조 없는 키워드 표(제어 · 출력 · 곡선 · 섹션 · 재질 …)에도 없는 키워드 · 풀 수 없는 방언 세트(_GENERAL …)",
          "  (요소 죽임 *DEFINE_ELEMENT_DEATH_* 는 2026-12-11 부터 정본이 칸 1 EID 를 읽고 _SET 은 참조 없는 키워드 — 전엔 늘 ref_unscanned)",
          "  (온도 · 열 하중 · 이력 _ID · _LOCAL · 선형 구속 · 점용접 · 보간 구속은 2026-12-21 부터 정본이 절점 줄을 읽는다 — 고치는 PID 의 절점을 가리킬 때만",
          "  node_ref · 전엔 그 카드가 있기만 해도 거절 · rebind: geometric 도 잇지 않고 rebind_unsupported — 보간 구속의 독립 절점 세트(ITYP 1)도",
          "  다시 쓰지 않고 거절한다 · 2026-12-22 고침 — 전엔 말없이 다시 썼다)",
          "  · `*PART_INERTIA` 같은 `*PART` 변형 · 판 1 의 셸 두께가 바뀐 모프(field.thickness) · morph 줄의 instead · 못 지은 조각(까닭은 보고에)",
          "  · 요소 `_TITLE` 블록(`*ELEMENT_SOLID_TITLE` · `_SHELL_TITLE` · `_TSHELL_TITLE`)에 요소가 있을 수 있는 PID 를 고치는 줄",
          "  (opaque_elements — TITLE 은 설명서 옵션이 아니라 제목 카드를 읽는지 근거가 없다 · keep 은 둔다 · StepForge 권고 D-681)",
          "  · 손대는 PID 의 SECID · MID 를 닫힘에서 두 번 이상 정의한 줄(part_duplicate — LS-DYNA 는 둘째 정의에서 멈춘다 · 권고 D-681 ·",
          "  SECID 는 쌓인 섹션 묶음끼리도 센다 · _TITLE 의 빈 제목 줄도 제목이다)",
          "★옵트인 둘(2026-12-19 · 계약 §6 · 사용자 결정 12-12 묻는 것 2 · 7 — 기본은 둘 다 refuse, 위 거절 그대로)",
          "  rebind: geometric — 바꿔 넣는(remesh) PID 를 가리키는 칸을 새 조각에 자리로 잇는다. 절점 하나(하중 점 · 이력 절점 · CNRB PNODE …)는",
          "  새 변 길이 p50 × 1.0 안의 가장 가까운 새 절점, SPC · 초기 속도 · 규정 운동 절점 줄은 블록의 줄 묶음을 절점 세트처럼 덮어 새 절점마다",
          "  가장 가까운 옛 줄의 값(검토 Q3), 평범한 *SET_SEGMENT · *SET_SOLID · *SET_SHELL · *SET_NODE 는 영역 덮기(옛",
          "  멤버가 덮던 겉면 · 부피 · 절점 세트는 멤버로 된 요소 · 겉면 면 · 모서리 안에 드는 새 멤버를 모두 — max(0.05 mm, p50 × 0.1) · 법선 45° 안 ·",
          "  개수가 바뀐다 · 외딴 멤버는 가장 가까운 새 절점), 이력 요소는 옛 중심이 든 같은 족 새 요소 하나. 넘은 줄만 rebind_far(계획은 쓰지 않는다) ·",
          "  _COLLECT 절점 세트는 같은 SID 블록을 묶어 덮는다(검토 Q4). 다시 쓰지 못하는 꼴(_COLUMN · _GENERAL · 방언 세트 · 절점 세트의 _ADD ·",
          "  인클루드 안 · 족이 다른 칸 · *DEFINE_COORDINATE_NODES · 모르는 꼴이 덮는 멤버)은",
          "  rebind_unsupported · 지우는 PID · 다시 지은 요소의",
          "  *INITIAL_STRESS_* · *DEFINE_ELEMENT_DEATH_* 는 그대로 거절(node_ref · elem_ref — 사용자 결정 12-12 묻는 것 2 · 12-19 물음 1)",
          "  rebind_tol(geometric 과 함께만)은 mm 가 아니라 배수 — 두 기본 거리(p50 × 1.0 · max(0.05, p50 × 0.1))에 같이 곱한다(12-19 물음 5)",
          "  shared_nodes: follow — transform · morph 줄의 나눠 쓴 절점을 함께 옮긴다(판 2 계획의 shared_nodes 칸 · 변위장 나눔 비트 8 은 꼴 그대로 받는다) ·",
          "  remesh · delete 는 여전히 거절 · review 줄 파트의 절점은 옮기지 않는다(shared_nodes · keep 은 옮기고 parts[] 에 옮긴 수 — 검토 Q6) ·",
          "  보 · 이산 · 안전띠 이웃의 두 끝 거리가 바뀌면 quality_neighbour(질량은 따른다 — 검토 Q5) ·",
          "  두 줄이 한 절점을 다르게 옮기면 follow_conflict · 쓴 뒤 움직이지 않는 이웃 요소의 모서리 사면체 몫(뒤 ÷ 앞 ·",
          "  계약 §2 min_ratio — 쐐기는 리더가 아는 열두 꼴 · 셸은 꼭짓점마다 외적 · 강체 셸은 몫 1)을 재어 뒤집히거나(≤ 0) 0.2 아래거나 잴 수 없으면",
          "  (모르는 꼴) quality_neighbour(12-19 물음 2 · 검토 Q1 · Q2) · 처음부터 납작한 이웃(덱 반올림 잣대 — 12-20)은 빼고 shared[].flat 에 센다(뒤에 크게",
          "  뒤집혔으면 뒤집힘 — RB-Q2) · 2차 이웃의 중간절점이 모서리 1/4 ~ 3/4 밖이거나 10 절점 사면체가 옛 차례면(convert tet10 을 먼저) 거절. 보고에 policy · rebind[] · shared[]",
          "★새 파트의 접촉(2026-12-22 · 사용자 결정 12-22 · 설명서 §52.11) — 조각이 든 새 파트마다 닮은 옛 파트(계획 suggestion.deck_pid — 후보)의 접촉을 본다",
          "  new_part_contacts: report(기본) — 덱 바이트는 그대로 · 물려받을 수 있는 접촉(added[].contacts.inheritable)과 사람이 볼 것(review)을 싣고,",
          "  드는 접촉이 하나도 없으면 경고 new_part_no_contact(힘 재는 카드는 접촉으로 세지 않는다 · 읽지 못했거나 상자 붙은 접촉이 있으면 그 수를 적는다)",
          "  두 옵션 모두 — 닿았는데 둘을 함께 받는 접촉이 없는 옛 파트마다 경고 new_part_touch_no_contact(셸 두께를 몰라 못 재면",
          "  review touch_unmeasured) · 옛 파트를 담은 다른 카드(초기 속도 · 강체 벽 · 중력 · 감쇠 · 구속 …) 가운데 새 파트가 빠진 것은",
          "  review(missing_in_card) · 초기 속도가 빠지면 경고 new_part_no_initial_velocity(덱은 바꾸지 않는다 — 거는 것은 new_part_velocity)",
          "  new_part_contacts: inherit — 전체 접촉이 이미 품으면 일반 접촉은 안 물려줌(covered_by_all · 묶음은 물려줌) · 파트로 걸린 접촉은 카드 묶음을 통째로 베껴 그 자리에",
          "  새 파트(새 CID · 상대가 멀어도) · 파트 세트는 접촉만 쓰면 더하고 다른 카드도 쓰면 세트를 베껴 접촉이 가리키게 · 묶음(TIED · SPOTWELD · TIEBREAK)은 닿을 때만",
          "  (겉면 사이가 B 와 상대의 거리 이하이거나 새 파트 평균 모서리의 5 % 이하 · 셸은 두께 절반을 뺀다 · 이 계획이 옮기고 지운 뒤의 상대로 · 5 % 밖이면 gap_mm)",
          "  세그먼트 · 절점 · 셸 세트 접촉 · 점용접 · CNRB · 볼트 · 강체 묶음 · 접착층 · 서로 닿는 새 파트 · 근거 없음은 짓지 않고 review 목록 · 고치는 것은 주",
          "  덱뿐(인클루드의 접촉 · 파트 세트는 베낀 것을 주 덱에 · 인클루드의 접촉을 고쳐야 하면 review) · 되읽어 PID · CID · SID 만 다른지 견준다. 솔버로는 확인하지 못했다",
          "  new_part_velocity: report(기본 · 경고만) | inherit — 맞닿은 옛 파트(닿음은 위와 같은 셈 · 접촉을 나누는지와 상관없다)의 초기 속도를 새 파트에도 건다(2026-12-23 ·",
          "  설명서 §52.12). 원래 카드 · 세트는 두고 주 덱에 새 절점 세트와 *INITIAL_VELOCITY(_GENERATION 을 쓰는 덱이면 새 PID 의 _GENERATION)를 더한다. 이웃들의 속도가",
          "  다르거나 하나라도 정하지 못하면(상자 · 못 푸는 세트 · 절점마다 다름 · 강체의 회전 …) 걸지 않고 경고 new_part_no_initial_velocity 에 까닭을 적는다",
          "★덱을 고치는 줄은 하나도 적용하지 않는다 — 절점 칸을 다 읽지 못하는 요소 블록(리더가 담지 않는",
          "  변형 · 칸 자리를 모르는 블록 — `_ORTHO` · `_H20` · `_TET4TOTET10` · `*ELEMENT_TSHELL_BETA` 는 2026-12-04 · D17 부터 리더가 읽어 여느",
          "  요소처럼 나눠 쓴 절점을 센다)이나 요소 블록 사이 EID 겹침이 있을 때. 보 `_WARPAGE` 의",
          "  SN1 · SN2 · `_ELBOW` 의 MN 은 공용 걸음이 읽는다(나눠 쓴 절점에 든다 — 11-07 밤부터 그 블록을 거절하지 않는다).",
          "  셸 · 솔리드 `_DOF` 의 스칼라 절점(NS — 칸 3 부터)도 리더가 읽어 나눠 쓴 절점에 든다(2026-12-04 — 전엔 그 블록이 있으면 다 거절) ·",
          "  NS 를 쓰는 `_DOF` 요소가 있는 PID 의 remesh 만 opaque_elements(그 PID) · *NODE_SCALAR 는 참조 없는 키워드(전엔 remesh · delete 를 막았다)",
          "★transform · morph 는 _ORTHO 의 재질 방향(A · D)을 형상과 함께 돌린다(2026-12-04 — bend 와 같은 셈 · d = 0 이면 그대로 · 전엔 원문 그대로)",
          "★remesh 와 _ORTHO(2026-12-04) — 그 PID 의 솔리드가 모두 같은 *ELEMENT_SOLID_ORTHO 방향(A · D)이면 조각 솔리드를 *ELEMENT_SOLID_ORTHO",
          "  로 쓰고 카드마다 A · D 를 붙인다. 섞였거나 방향이 갈리면 opaque_elements(그 PID). 전엔 A · D 를 글 없이 버렸다(rc 0)",
          "  조각을 넣으려면 덱이 *END 로 끝나야 한다 — 넣는 카드(조각 · 새 셸 섹션)는 주 덱의 **첫** *END 앞에 한 벌만 둔다",
          "  (LS-DYNA 는 거기서 읽기를 멈춘다 — 예전엔 *END 가 둘인 덱에 두 벌 넣었다 · 11-07)",
          "조각의 절점 · 요소 번호는 덱 바닥(`id_floor` 의 node_start · elem_start 와 같은 값 — 보 · 이산 · 질량 요소까지) 위여야 한다 — 아래에",
          "  걸치면 조각 **전부**를 한 이동량으로 옮기고(조각끼리는 그대로 잇는다) 보고의 shift 에 적는다. 조각끼리 번호가 겹치면 거절.",
          "  PID · SECID · MID 는 옮기지 않는다(새 섹션 SECID 는 차례 · 겹침을 따로 본다 · 조각 MID 는 덱에 있어야 한다)",
          "쓴 덱을 **다시 읽어** 대조한다 — 옮긴 자리 · 지운 번호 · 넣은 번호와 좌표 · 손대지 않은 절점 · 파트별 요소 수 · `*PART`.",
          "  그리고 품질 관문 — **새로** 뒤집힌 솔리드(야코비안 ≤ 0) · 모프가 법선을 뒤집은 셸이 하나라도 있으면 산출을 **바꿔 넣지 않는다**",
          "보고 JSON(`report`, 기본 `<output 줄기>_carryover.json`)은 **거절해도 · 내부 오류에도** 쓴다 — format dynaforge-carryover-apply · ok ·",
          "  output_written(이번 실행이 output 자리에 덱을 바꿔 넣었나) ·",
          "  plan{sha256 · version · report_key · deck_from} · deck{sha256_in · sha256_out · includes(대조한 닫힘 · 판 1 은 null)} ·",
          "  problems[{pid · kind · detail}] · warnings · shift · parts[처리마다 result · 옮긴 수 · 최대 변위 · 지운 수 · 넣은 구간 · 새 섹션",
          "  (바꿔 넣기 {secid · elform} · 모프 {secid · thickness}) · 뒤집힘 앞뒤 · refused_transform] · added · touches_changed.",
          "  보고의 글자는 늘 바른 UTF-8 이다 — 계획 · 덱에서 온 깨진 바이트는 U+FFFD 로 바꿔 싣고 줄을 보일 때는 글자 경계에서 자른다.",
          "  수는 다시 읽으면 같은 double 이 되는 가장 짧은 꼴(15~17 자리) — refused_transform 은 계획 값과 비트까지 같다",
          "경로는 YAML 폴더 기준 · 모르는 YAML 키는 거절 · output · report 가 읽는 파일(설정 YAML · 주 덱 · 계획 · 인클루드 · 계획의 동반 파일 —",
          "  files 와 줄이 가리킨 변위장 · 조각 · section_<PID>.k)이나 폴더면 거절한다 — output 이 걸리면 보고에 output_clobber 로 적고(아무것도",
          "  쓰지 않는다), report 가 걸리면 보고 자리가 없어 콘솔로만. 계획을 읽지 못하면(깨진 JSON · BOM · files 가 없다) 동반 파일을 몰라",
          "  계획 폴더의 파일을 다 읽는 파일로 본다 — 앞 실행의 이월 보고(형식 표지)만 뺀다(2026-11-08 — 예전엔 report: field_2.bin 이 덮었다).",
          "  그때 output 자리는 보지 않고 계획의 문제(plan_json 등)만 보고에 적는다 — 덱을 쓰지 않는다(11-08 S7 — 예전엔 앞 실행의 산출이",
          "  계획 폴더에 있으면 output_clobber 만 말했다)",
          "★쓰기는 임시 파일 + 바꿔 넣기(사용자 결정 11-07 밤 — extract-parts 와 같은 공용 도우미) — 같은 폴더의 짧은 임시 이름",
          "  `.kr_tmp_<호스트>_<pid>_<시작>_<n>_<이름 해시>`(산출 이름 길이와 무관 — NAME_MAX 가까운 이름도 된다)에 쓰고 대조 · 품질 관문까지",
          "  (SIGTERM · SIGINT · SIGHUP 이면 이번 임시 파일을 지우고 그 신호로 끝난다 · SIGKILL 이 남긴 것은 다음 실행이 주인 프로세스가 없을 때만 지운다 ·",
          "  플랫폼은 *.kr_tmp_* 를 산출로 올리지 않는다). 산출 자리 꼴은 extract-parts 와 같다(링크는 따라간 파일로 · 권한 비트를 잇는다 ·",
          "  하드 링크는 새 파일로 바뀐다 · 읽기 전용 파일은 거절 · 장치 · FIFO 는 바로 · 읽기 전용 폴더면 [WARN] 와 함께 바꿔 넣을 때 제자리로 —",
          "  인클루드 덱은 그때 되읽기 대조가 다른 닫힘을 읽어 거절한다). 바꿔 넣는 동안 잠금 .kr_tmp_lock_<이름 해시>(flock)을 쥔다 — 같은 output 의",
          "  동시 실행끼리 덱 · 보고가 섞이지 않는다 · 보고는 늘 마지막. 콘솔 · 보고의 말은 임시 이름 대신 제 이름을 댄다(쓰기 관문 · 되읽기 예외의 말까지)",
          "  덱을 쓰다 실패하면(디스크 참 · 파일 크기 상한 · EIO) 바꿔 넣지 않고 rc 1 — 보고 problems 의 write 가 그 오류를 말한다",
          "  지나면 덱 · 보고 차례로 바꿔 넣는다. 거절 · 실패면 이번 실행의 임시 파일만 지운다 — output 자리의 앞 파일 · 폴더 · 남의 파일은 그대로다",
          "  (바꿔 넣을 때 제자리로 옮겨 쓰다 멈췄으면 그 파일은 잘렸다 — 그렇다고 말하고 problems 의 output_damaged ·",
          "  예전엔 거절하면 앞 덱을 「옛 산출」로 지웠다 — stale_output_removed 는 없앴다)"])


op("deck_variants", "메시 편집", "설계 변수 후보 N 개를 덱 N 개로 — 기준 덱을 한 번 읽어 모프 기저의 선형 합 · 덱 변수(셸 두께 · 옮김 · 회전 · 간격 · 접촉 FS · 질량)를 **번호 그대로** 건다",
   "설계 반복 일괄 덱 variant 후보 candidate 연구 study 모프 기저 morph basis 덱 변수 deck_param 셸 두께 간격 맞대기 마찰 질량 값 지문",
   "KooRemapper deck_variants <config.yaml>",
   needs=["examples/deck_variants/deck.k", "examples/deck_variants/basis.json", "examples/deck_variants/basis_rib_t.bin",
          "examples/deck_variants/variables.json", "examples/deck_variants/candidates.json"],
   files={"dv.yaml": """model: examples/deck_variants/deck.k
variables: examples/deck_variants/variables.json
candidates: examples/deck_variants/candidates.json
bases: [examples/deck_variants/basis.json]
output: variants
"""},
   cmds=["KooRemapper deck_variants dv.yaml"],
   outputs=["variants/eba5060a5feb/deck_variants.json", "variants/eba5060a5feb/335403367e40.k"],
   notes=["포털 계약 v1.7 §7(설계 변수 · 후보) · §8(모프 기저) — 사용자 결정 12-12 「기저 적용과 덱 변수는 한 C++ op(기준 덱 한 번 읽고 후보 N 개 · 번호 그대로 검사 ·",
          "  같은 품질 관문 · CLI SIF 에서도 같은 op)」. 예제는 StepForge 기저 표본 그대로(rib_t — push_face · valid [0.8, 2.0]) + 셸 두께 하나",
          "variables — 계약 §7 변수 정의 JSON 배열. kind morph_basis | deck_param(cad_op 는 거절 — 그 설계안의 덱을 model 로 주라) · 이름 [a-z0-9_]{1,40} ·",
          "  bounds(수) 또는 choices(고르기) 하나 · integer · baseline. 칸은 pyKooCAE 가 받는 칸 + part · address · delta(받기만) + 꼴별 칸 — 모르는 칸(title · label …)은",
          "  지나보내고 일괄 열쇠에 넣는다 · unit null 도 받는다(사용자 결정 12-19 D7 — pyKooCAE 와 같음)",
          "  지목 꼴이 달라도 덱에서 같은 대상(section:id 와 그 섹션의 pid · contact:id 와 같은 접촉의 contact:title)을 고치는 두 변수는 사전 검사 거절(target_clash — D5)",
          "  deck_param 의 param(12-19 확정) — shell_t(target pid:<n> · pids:<n,…> · section:id:<n> · 두께 > 0) · move(pid · pids · direction [x, y, z] · 거리) ·",
          "  rotate(axis · pivot · 각 도) · gap(target · other 상대 파트 · direction · 목표 간격 ≥ 0 — 0 은 맞대기) · friction(contact:id:<n> · contact:title:<글> ·",
          "  0 ≤ FS < 2) · add_mass(pid:<n> · ADDMASS ≥ 0) · mat(pid · pids · choices = 번들 재질 DB 이름) · op(op = assemble 처리 하나 · field = 그 처리의 수 칸 · material{E, nu} 선택 · target 없음)",
          "candidates — 계약 §7 후보 JSON 배열 [{id?, values, source?}]. 값은 pyKooCAE normalize_values 와 같이 정규화하고(정수 floor(x + 0.5) · 실수 %.6g ·",
          "  경계 오차 1e-9 × max(1, |hi − lo|) 안이면 경계로) 값 지문 = [[이름, 값], …] 빈칸 없는 JSON 의 sha256 앞 12 — 덱 이름이다(pyKooCAE 후보 id 와 같은 셈 ·",
          "  준 id 는 보고에 되돌려 줄 뿐 견주지 않는다 — cad_op 이 섞인 연구는 id 가 다르다)",
          "bases — 기저 머리(hwax-morph-basis v1) 목록. 머리의 variable 이 morph_basis 변수와 잇고 변위장 이진은 머리 옆(field · files 의 sha256 · 바이트로 대조).",
          "  base_deck_sha256 = 기준 덱 바이트 · deck.includes = 덱 인클루드 닫힘(글자 그대로) · 정의의 baseline · unit 은 기저와 같아야 · 기저가 pids 밖 절점을",
          "  옮기면 거절(사용자 결정 12-12 「묻는 것 여덟」 7). 절점 변위 = Σ (값 − baseline) / delta × 변위장 · 값이 valid 밖이면 그 후보만 거절",
          "  기저 nonlinearity 는 후보마다 보고에 싣기만 한다 — 거절 · 경고 없음(사용자 결정 12-19)",
          "output — 뿌리 폴더. 덱은 <output>/<일괄 열쇠 12>/<값 지문 12>.k — 일괄 열쇠는 덱 sha256 · 인클루드 · 변수 정의(적힌 차례 그대로 — 옮김 · op 는 정의 차례로",
          "  겹쳐 걸린다 · 모르는 칸 포함 · 칸 차례 · 수 글자 2 · 2.0 과 무관) · 기저 지문 · 덱을 바꾸는 바깥 파일(op 칸이 가리키는 dat_file … · mat 의 번들 재질 DB)의 내용",
          "  지문 · 출력 꼴 판(이 op 이 쓰는 덱 꼴이 바뀔 때만 올린다 — 바이너리 판은 넣지 않는다)의 sha256 앞 12. 같은 지문의 덱이 폴더에 있고 기준과 번호 ·",
          "  연결이 같은 덱이면 다시 짓지 않는다(existing · sha256 을 다시 잰다 · 비었거나 깨졌거나 다른 덱이면 다시 짓고 existing_rebuilt 경고).",
          "  보고는 report(선택 — 기본 <output>/<일괄 열쇠>/deck_variants.json) · 늘 쓴다 · JSON 입력 맨 앞의 BOM 은 떼고 경고",
          "op — assemble 처리 하나를 같은 리더로 읽어 건다 · 번호가 그대로인 형상 · 초기응력 처리만(warpage · bend · squeeze · indent · wrap). 계약 §7 의 번호가 바뀌는",
          "  처리(restack · elform · convert · refine · disconnect · cnrb2solid)와 그 밖의 처리 · 리더가 본 모르는 칸 · 객체 · 목록 안 목록 칸 · warpage debug(곁 파일)는 거절.",
          "  초기응력은 덱 한 파일에(dynain_embed) · 상대 경로(dat_file …)는 설정 YAML 폴더 기준 · 사전 검사가 경계 안 두 값(1/4 · 3/4)으로 걸어 보고 두 덱이 같으면",
          "  거절(op_field_unused — 그 처리가 쓰지 않는 칸 · 리더의 아는 키 표는 처리 꼴마다가 아니다)",
          "순서 — 모프 기저 합 → move · rotate · gap(정의 차례) → 셸 두께 → 재질 → op → FS · 질량. 옮김은 follow — 대상 파트와 절점을 나눠 쓰는 이웃은 함께 늘어나고(changes 줄이 말한다)",
          "  이웃 요소에도 품질 관문을 건다(사용자 결정 12-12 7) · gap 이 맞춘 간격은 모든 단계를 건 끝 자리에서 다시 재어 목표와 다르면 그 후보 거절(D4 — 정의 차례로",
          "  뒤의 옮김 · op 가 바꾼 경우)",
          "★번호 그대로 — 쓴 덱을 되읽어 절점 번호 집합 · 요소(번호 · PID · 절점) · 자리(옮긴 절점은 기대 자리 · 나머지 그대로 · 공차 — 덱 대각의 1e-6 과 자리 크기의 1e-8",
          "  가운데 큰 것) · 카드 값을 대조하고, 옮긴 절점에 닿는 요소에 품질 관문 — 새로 뒤집힌 솔리드(가우스점 야코비안 — 칸 글의 반올림 흔들림 안이면 처음부터 납작한",
          "  요소로 본다) · 법선이 뒤집힌 셸(두 대각선의 외적 — 90° 넘게 돌린 셸도) · min_ratio 0.2 아래(사용자 결정 12-19 — 솔리드는 모서리 사면체 부피의 뒤 ÷ 앞 가장",
          "  작은 몫 · 앞 부피가 그 요소 가장 큰 모서리 부피의 1e-9 배 안인 모서리는 잡음으로 건넘 · 쐐기는 리더가 PENTA6 로 아는 꼴 전부(매뉴얼 꼴 N1 N2 N3 N4 N5 N5 N6 N6",
          "  포함) · 셸은 고유 꼭짓점마다 이웃 두 변의 외적 c_k 로 (뒤 c_k · 앞 c_k) ÷ (앞 c_k · 앞 c_k) 가장 작은 몫(나비넥타이도) · 강체로 옮긴 셸은 넓이 법선이 같은",
          "  쪽일 때만 1 · 이월 적용 follow 이웃 관문과 같은 정본 함수 rebind::elementMinRatio — StepForge check_elements 와 다른 점은 설명서 §52.9) · 셈 밖(옮긴",
          "  코너에 닿는데 꼴을 몰라 잴 수 없는 축퇴 꼴 — 「셈 밖은 못 본",
          "  것이다」) · 2차 요소의 코너가 움직였는데 중간절점이 모서리의 1/4 ~ 3/4 밖 · 10 절점 사면체가 옛 차례(convert tet10 을 먼저) — 하나라도 있으면 그 후보를 거절한다. 처음부터 납작한(부피 0 — 덱 반올림 잣대",
          "  max(1e-9 L, 1e-7 (|X|max + L)) × L² · 셸은 × L — 사용자 결정 12-20 · 접착 요소 · offset 납작 층) 요소는 셈 밖에서 빼고 수만 quality.flat 에(사용자 결정",
          "  12-19 물음 6) — 그 요소가 뒤에 크게 뒤집혔으면 새로 뒤집힌 솔리드로 거절(12-20 RB-Q2). min_ratio 는 보고(quality.min_ratio)에",
          "  싣는다 — 메모리의 자리(칸 글의 반올림 앞)로 잰다 · StepForge 가 통과시킨 기저도 우리가 거절할 수 있다 · 중간절점만 옮긴 2차 요소는 코너로만 잰 수",
          "  (quality.corner_only)로 말한다",
          "카드에 쓰는 값(셸 두께 · FS · ADDMASS)은 값 그대로(되읽으면 같은 수 — 0.55 · 1.23456e-4 …) — 칸에 안 들면 반올림하지 않고 그 후보 거절",
          "옮기는 변수(모프 · move · rotate · gap)의 대상이 *PART_INERTIA(무게중심 · 관성) · *CONSTRAINED_EXTRA_NODES 가 붙은 파트(move · rotate · gap)면 거절 ·",
          "  rotate 는 재질 축(AOPT 전역 벡터) · *DEFINE_COORDINATE_* 가 그대로라는 경고 한 줄(이월 적용 transform 과 같다)",
          "shell_t — 다른 파트와 나눠 쓰는 섹션이면 대상만 새 SECID 사본(G2) · T1 과 0 이 아닌 글이 있던 T2 ~ T4 를 값으로(빈 칸 · 0 은 Default T1) · 고르지 않은 T1 ~ T4 · 요소 두께 카드",
          "  (*ELEMENT_SHELL_THICKNESS · _BETA · _MCID) · 두께 셸 · 솔리드 PID 는 거절 · 사본을 지을 수 없는 섹션(사용자 정의 요소 ELFORM 101 ~ 105 …)은 사전 검사가 지어 보고 거절(D14)",
          "gap — 두 겉면(솔리드 경계 면 · 셸 요소 면 — 셸은 가운데 면)을 direction 에 수직인 평면으로 투영해 앞에 있는 상대까지의 첫 닿음 거리를 재고 (지금 − 목표)만큼 옮긴다.",
          "  맞닿음은 닿음(D3) — 파고듦은 모서리 토막이 상대 솔리드의 안쪽 부피에 들 때(겉면 위는 안이 아니다 · 발자국이 다른 맞닿은 파트도 맞대기 0 이 선다) · 셸 면을",
          "  가로지를 때 · 한쪽이 상대 솔리드 안에 통째로 들어 있을 때(셸도 — D6). 이미 파고든다 · 마주 보지 않는다 · 뒤로 물리자 감싼 상대의 뒤 벽이 앞에 든다 →",
          "  그 후보 거절 · 이 간격 앞에 절점을 옮기는 것(모프 · 앞선 옮김)이 없으면 그 셋(gap_pierced · gap_not_facing · gap_surface)과 절점 나눔은 사전 검사 거절(D14)",
          "friction — 접촉 Card 2 FS 만(FD · DC 그대로). 덱의 FS 가 −1 · −2 · 2(다른 마찰 뜻) · 묶는 접촉(TIED · SPOTWELD · SPOTWELD_WITH_TORSION — D9 · TIEBREAK 는",
          "  받는다) · 쉼표 꼴 · 20 칸 꼴 카드는 거절",
          "add_mass — *ELEMENT_MASS_PART 한 장 — 칸은 설명서 꼴 ID(I8) ADDMASS(F16)(i10 덱은 I10 F16 · LONG=Y 는 20 · 20 — Vol_I · 사용자 결정 12-19 D1) · 값 0 이면",
          "  카드를 넣지 않는다 · 같은 PID 의 질량 카드가 이미 있으면 거절(Vol_I — 같은 PID 는 마지막만 쓴다)",
          "mat — 고르기 이름은 번들 재질 DB 의 name(대소문자 무시 · 글자 그대로 · 없는 이름은 정의째 거절 — matdb list). 대상 파트만 새 MID(덱 MID 가장 큰 것 다음)로",
          "  옮기고 그 MID 에 그 재질의 기본 카드 꼴(DB mat_type)을 넣는다 — matdb 엔진의 match_part 길 그대로(같은 MID 를 쓰던 다른 파트는 그대로 · 지우는 고아는",
          "  대상의 옛 MID 뿐이고 어느 *PART 묶음도 안 쓸 때만 · DB 에 감쇠 값이 있으면 엔진이 감쇠 카드도 넣는다). 맨 *PART 묶음 · 10 칸 고정폭만(20 칸 · 쉼표 꼴 · 옵션 *PART_*",
          "  은 거절) · 대소문자만 다른 두 고르기는 거절(같은 재질)",
          "인클루드가 있는 덱은 flatten_includes: true 일 때만 — 후보 덱은 다른 폴더에 쓰여 *INCLUDE 이름이 어긋난다(펼친 한 파일로 짓는다)",
          "rc — 정의 · 후보 · 기저 · 덱 대조(사전 검사)가 걸리면 1 · 덱 없음. 후보가 하나라도 거절되면 1(지은 덱은 남김 · 보고 candidates[].state built · existing · refused ·",
          "  why). 덱 쓰기는 임시 파일 → 대조 · 관문 → 바꿔 넣기(공용 staged_write)"])
op("extract-parts", "메시 편집", "고른 파트만 뽑아 **돌아가는** 덱으로 (ID·칸폭·CRLF 보존)",
   "파트 추출 extract parts 분리 떼어내기 renumber 인클루드 펼치기",
   "KooRemapper extract-parts <config.yaml>",
   needs=["examples/extract-parts/assembly.k", "examples/extract-parts/part2_include.k"],
   files={"ep.yaml": """model: examples/extract-parts/assembly.k
output: extracted.k
parts: [1, 2]
report: extract_report.json
"""},
   cmds=["KooRemapper extract-parts ep.yaml"],
   outputs=["extracted.k", "extract_report.json"],
   notes=["★어려운 부분은 '뽑기' 가 아니라 **남은 것이 멀쩡한가** 다. 뽑은 덱이 없는 절점·파트·",
          "  섹션·재질을 가리키면 LS-DYNA 는 **엉뚱한 자리**에서 죽고 원인이 추출이라는 걸 한참",
          "  뒤에 안다. 그래서 산출 덱을 **되읽어** 미정의 참조를 세고, 0 이 아니면 rc≠0 이다.",
          "  산출 · 번호 지도 · 보고는 같은 폴더의 임시 파일(짧은 이름 `.kr_tmp_<호스트>_<pid>_<시작>_<n>_<이름 해시>` — 산출 이름 길이와",
          "  무관)에 쓰고 다 되면 바꿔 넣는다 — SIGTERM · SIGINT · SIGHUP 이면 이번 임시 파일을 지우고 그 신호로 끝나고, SIGKILL 이 남긴 것은",
          "  다음 실행이 주인 프로세스(이름의 호스트 · pid · 시작 시각)가 없을 때만 지운다(플랫폼은 *.kr_tmp_* 를 산출로 올리지 않는다).",
          "  산출 자리 꼴은 배포 판처럼 — 심볼릭 링크는 따라간 파일 옆에서 그 파일로 바꿔 넣고(링크 그대로 · 매달린 링크도 커널처럼 물리로 따라가고",
          "  쓸 파일 관문이 그 자리도 견준다) · 있던 파일의 권한 비트를 잇고",
          "  (하드 링크는 새 파일로 바뀐다) · 읽기 전용 파일은 거절 · /dev/null · FIFO 는 바로 쓰고 · 읽기 전용 폴더의 쓸 수 있는 파일이면",
          "  [WARN](원자적이 아님)와 함께 바꿔 넣을 때 제자리로 쓴다(옮겨 쓰다 멈추면 그 파일은 잘렸다고 말하고 보고 output_damaged true ·",
          "  그 뒤 못 지운 임시 파일은 0 바이트로 비우고 [WARN] — 다음 실행이 지운다).",
          "  바꿔 넣기는(거절 보고를 쓸 때도 — 산출 폴더가 없거나 쓸 수 없으면 거절 보고는 말없이 잠그지 않는다)",
          "  잠금 .kr_tmp_lock_<이름 해시>(flock)을 쥐고 산출 → 번호 지도 →",
          "  보고 차례 — 보고는 늘 마지막이고 바꿔 넣은 것을 말한다(산출 뒤 번호 지도가 실패하면 ok false · output_written true · map null 로",
          "  다시 쓴다 · 같은 산출의 동시 실행끼리 섞이지 않는다 · 세 파일을 한꺼번에 바꾸는 묶음은 아니다). 말 · 보고에는 임시 이름 대신 제 이름.",
          "  쓰기 오류(디스크 참 · 파일 크기 상한 · EIO)면 바꿔 넣지 않고 rc 1 — 보고의 refusals(write)가 그 오류를 말한다.",
          "  rc≠0 이면 산출 · 번호 지도를 쓰지 않고,",
          "  이번 실행이 만들지 않은 파일(앞 실행의 산출 · 설정 · 남의 파일)과 폴더는 지우지 않는다. 되읽기 실패면 verify: false 로 본다",
          "★보고는 성공 · 실패 모두 쓴다 — ok · output_written · output_damaged(바꿔 넣다 멈춰 산출 자리의 파일이 잘렸다) ·",
          "  refusals(거절마다 kind · message · lines 전부) · 쓰지 않은 파일은 null.",
          "  보고의 글자는 늘 바른 UTF-8 — 덱 · 경로의 깨진 바이트(CP949 인클루드 이름 등)는 U+FFFD 로 싣는다(apply_carryover_plan 과 같은 함수).",
          "  거절 목록은 줄마다 찍고 [ERROR] 요약 줄(목록 수 · 첫 세 줄)을 하나 더 낸다(플랫폼 잡 요약이 [ERROR] 줄만 모은다)",
          "옵션이 붙은 카드(*PART_INERTIA · _CONTACT · _PRINT · _REPOSITION · _ATTACHMENT_NODES · _AVERAGED · *PART_COMPOSITE …)로만 정의한 파트도 고른다 — 한 블록에",
          "  여럿이면 고른 파트의 줄만 싣고, 층의 재질도 싣는다. FIDBO 를 적은 _FIELD · *PART_STACKED_ELEMENTS 의 층 · 가르지 못한 블록은 까닭을 말하고 거절한다",
          "  (2026-12-28 — 전엔 「덱에 없는 PID」 로 거절했고, 숫자 제목 · 정수 XC · IXX 가 고른 PID 와 같으면 안 고른 파트를 실었다)",
          "강체를 합치는 *CONSTRAINED_RIGID_BODIES · _SET 은 두 강체 파트를 다 뽑은 줄만 싣는다(2026-12-28 — 전엔 버려 한 몸이던 두 강체가 따로 움직였다).",
          "  접촉 · 다른 구속 · 하중 · 경계 카드는 여전히 싣지 않고 리포트의 dropped_keywords 에 센다",
          "실은 재질 · 섹션 · 요소가 가리키는 *DEFINE_COORDINATE_* · _VECTOR · _SD_ORIENTATION 과 그 정의의 절점 · 좌표계도 싣는다(2026-12-28 — 전엔 버리고",
          "  「미정의 참조 0」 이라 했다). 그 절점이 고른 파트에 붙어 있지 않으면 [WARN] — 전체 모델에서 돌던 축이 뽑은 덱에서는 돌지 않는다. 리포트의 axes 에 적는다",
          "실은 카드가 가리키는 상자(*DEFINE_BOX · _LOCAL — *CONTROL_REFINE_* · *CONTROL_SPH · *DATABASE_ALE_MAT · *SECTION_SOLID_SPG …)와 점용접 재질(*MAT_100_DA)의",
          "  CON_ID 가 가리키는 *DEFINE_CONNECTION_PROPERTIES · _ADD 도 싣는다(2026-12-28 — 전엔 버려 산출이 없는 번호를 가리켰다)",
          "번호 칸은 실수 꼴로 적은 정수(40.0 · 4e1)와 *PARAMETER 의 값(&p · <p+1>)도 그 번호로 읽는다(2026-12-28 — 전엔 그렇게 적은 요소 · 세트 멤버 · 재질이",
          "  말없이 빠졌다). 값을 정하지 못한 칸은 [WARN] 으로 파일:줄 · 키워드 · 까닭을 말하고 리포트의 unresolved_cells 에 적는다",
          "★`*INCLUDE` 를 **펼쳐 넣는다** — 2.32GB 급 덱은 거의 늘 인클루드로 쪼개져 있고,",
          "  고른 파트의 요소가 그 안에 있으면 안 읽는 순간 **요소가 하나도 없는 덱**이 조용히",
          "  나온다. 산출은 **홀로 서는 한 파일**이고, 못 읽는 인클루드는 **거절**한다. 찾는 규칙은 정본과 같다",
          "  (주 덱 폴더 먼저 · `*INCLUDE_PATH` 폴더 · 중첩 16단 — 넘으면 거절 · 따라가지 않는 변형 인클루드가 있으면 거절).",
          "  ★칸 폭이 주 덱과 섞이는 닫힘도 **거절**한다(산출은 한 폭으로만 쓴다) — `*INCLUDE +` · `*INCLUDE -` 가 있거나",
          "  인클루드가 제 `*KEYWORD` 를 주 덱과 다른 폭으로 지녔을 때(`flatten_includes` 와 같은 판정 · 2026-11-21 —",
          "  예전엔 long 주 덱 아래 10칸 카드를 rc 0 으로 실었다). 인클루드의 `*KEYWORD` 줄 · `+` / `-` 를 주 덱에 맞추면 된다",
          "  output · report · 번호 지도가 읽는 파일(설정 YAML · 주 덱 · 인클루드 · 변형 인클루드의 파일)과 같은 파일이거나",
          "  폴더면 **거절**한다",
          "격자 3족 말고 **보 족 5종**(BEAM·DISCRETE·MASS·SEATBELT·PLOTEL)도 읽는다 —",
          "  칸 자리를 매뉴얼로 확정해 두었다. 절점 칸 **개수**까지 아므로 보의 RT1·LOCAL 이나",
          "  안전벨트의 SBRID·SLEN 을 절점으로 세지 않는다(번호를 다시 매길 때 그 칸을 덮어쓰면",
          "  카드가 깨진다). PID 칸은 족마다 다르고(`*ELEMENT_MASS` 는 칸 3), `PLOTEL` 은 PID 가",
          "  없어 **두 절점이 다 남았을 때만** 싣는다. 칸 번호는 차례다 — MASS 의 MASS · 안전벨트의 SLEN 은",
          "  16칸 실수라 질량 PID 는 33-40열, 안전벨트 N3 · N4 는 57-72열이다(i10 · long 도 그 꼴대로 자른다).",
          "  보 `_ELBOW` 의 가운데 절점 MN(마지막 옵션 카드 · 8칸 표)도 싣고 번호를 바꾼다 · `_WARPAGE` 의 SN1 · SN2(Card 9 —",
          "  스칼라 절점)도 — 그 `*NODE_SCALAR` 줄을 싣고 번호를 매기면 NID 도 같은 새 번호로(되읽기도 SN 을 잰다)",
          "  옵션 카드는 칸 읽기를 싣고 다른 읽기(공백 토큰 · 못 읽은 줄의 정수)만 말하는 절점은 덱(*NODE · 스칼라 절점)에 있으면 싣는다",
          "  (2026-11-22 — 전엔 공백 토큰 차례로만 읽어 칸 0 에 「1 2」 가 끼면 칸 1 의 SN2 를 놓쳤다)",
          "  고정폭 줄은 늘 설명서 칸으로 읽는다 — 카드 폭 뒤 꼬리 글 · SLEN · MASS 칸 안 빈칸이 있어도 공백 토큰으로 갈음하지 않는다.",
          "  줄을 정수 폭으로 써(SLEN · MASS 를 8칸에) 두 가지로 읽히면 두 읽기의 절점을 **다** 싣는다(덱에 있는 것만).",
          "  정수 폭 읽기는 쓰는 칸(EID · PID · 절점)이 깨끗한 정수이고 · 줄이 정수 폭 카드 폭 안에서 끝나고(설명서 카드 폭 뒤 꼬리 글은 보지 않는다) · 안전벨트면 N3 ⟺ N4 ·",
          "  질량이면 MASS 가 있을 때만 다른 읽기다 — 설명서 꼴 줄(정수꼴 SLEN · i10 왼쪽 맞춤)에 유령 절점이 없다. 칸마다 맞춤이 다른",
          "  설명서 꼴 i10 줄은 넘치게 남기고 번호 매기기를 거절한다(지키는 쪽은 잃지 않는다 · 2026-11-08).",
          "  질량 PID 가 읽기마다 갈리고 그 하나를 고르면 **거절**한다(파일:줄을 댄다)",
          "  쓰는 칸(EID · PID · 절점)에 빈칸이 낀 보 족 줄(공백으로 가른 줄 — 정수 폭 읽기도 들지 않는다)은 칸으로 읽지 못한다 —",
          "  고른 파트에 **있을 수 있으면 거절**한다(그 줄의 정수 가운데 고른 PID 가 있나 — PID 칸만 믿지 않는다 · 「파일:줄」 을 댄다).",
          "  아니면 [WARN] 하고 싣지 않는다(2026-11-08 — 예전엔 고른 파트의 그 줄과 절점을 rc 0 으로 버렸다)",
          "★그래도 모르는 변형(`*ELEMENT_MASS_NODE_SET`·`*ELEMENT_INERTIA` 등)이 **고른 파트의**",
          "  요소를 담고 있으면 **거절한다**. 조용히 빠뜨린 덱은 그럴듯하게 돌면서 틀린다.",
          "  안 고른 파트의 것이면 버리고 **수로 적는다**",
          "★안전벨트 **장치** 키워드(`_PRETENSIONER`·`_RETRACTOR`·`_SENSOR`·`_SLIPRING`·모르는 `_*`)는 PID 칸이 없어",
          "  고른 띠에 붙었는지 증명할 수 없다 — 고른 파트에 `*ELEMENT_SEATBELT` 가 있으면 **거절**한다(장치 키워드와",
          "  파일:줄을 댄다). 안전벨트를 고르지 않았으면 버리고 `dropped_keywords` 에 센다. 가속도계(`_ACCELEROMETER`)는",
          "  띠와 무관할 수 있어 거절하지 않고 버린다(`dropped_keywords`) · 데이터 줄 없는 장치 블록은 세지 않는다.",
          "  맨 `*INCLUDE` 가 아닌 파일 인클루드(`*INCLUDE_TRANSFORM` 등)는 안을 못 보니 늘 **거절**한다",
          "  (`*INCLUDE_PATH` · `_PATH_RELATIVE` 는 탐색 경로라 세지 않는다)",
          "★보 장치 `*ELEMENT_BEAM_PULLEY` · `_SOURCE`(PID 칸이 없는 별개 키워드)는 고른 보 요소를 가리키면 — 번호가 0 이면 고른",
          "  파트에 보가 있으면 — **거절**한다. 그 밖은 버리고 `dropped_keywords` 에 센다",
          "`*ELEMENT_MASS_PART` 는 칸 0 이 PID 다 — 고른 파트에 얹는 질량을 싣는다. `_SET` 은 세트를 풀어 다 고른 파트면 싣고,",
          "  일부만 고르거나 세트를 못 풀면 **거절**한다(나눠 얹는 질량이 남은 파트에 다르게 간다)",
          "버린 것은 전부 `dropped_keywords` 에 키워드별로 적는다 — 안 보이는 손실을 만들지 않는다",
          "`part_titles` 는 `*` `?` 와일드카드다(대소문자 무시) — 61파트 덱에서 PID 를 외우지",
          "  않아도 된다. 덱에 없는 PID 는 **거절**한다(오타면 조용히 빈 덱이 나온다)",
          "`renumber: false` 가 기본. `true` 면 절점·요소를 1 부터 매기고 **매핑 표를 함께**",
          "  낸다(`<output>_renumber_map.json` · 첫 키 kind) — 없으면 되돌릴 수 없다. 그 자리에 남의 파일이 있으면 덮지 않고 거절,",
          "  번호를 안 매기면 이 op 의 지도로 알아볼 때만 지운다(남의 파일은 두고 경고)",
          "  칸만 **제자리에서** 갈아 끼우므로 좌표 글자는 바이트 그대로다(실수 왕복 오차 0).",
          "  보 족 카드의 절점은 설명서 칸의 **열 자리**에 쓴다 — 콤마 자유형식 · 쓰는 칸(EID · PID · 절점)에 빈칸이 낀 줄 ·",
          "  두 가지로 읽혀 다른 읽기의 절점이 덱에 있는 줄은 줄마다 파일:줄을 대고 거절한다(rc 1 · 산출 없음 —",
          "  renumber: false 면 그대로 싣는다). 설명서대로 쓴 줄(빈 SLEN · 소수점 · 지수 · 왼쪽 맞춤 · 카드 폭 뒤 꼬리 글 ·",
          "  SLEN 칸 안 빈칸)은 그대로 된다.",
          "  *NODE · 격자 요소 · *SET_SEGMENT · _COLUMN 의 콤마 줄도 제자리가 없어 줄을 대고 거절한다(되읽기도 깨진 콤마 줄을 센다)",
          "`include.sets: referenced` 는 세트를 **자른다**(빼지 않는다) — 세트를 가리키는 접촉·",
          "  경계 카드가 미정의 참조가 되면 덱이 안 돈다. `*SET_SEGMENT` 는 **네 절점이 다 남은**",
          "  면만 싣는다(일부만 남은 면은 면이 아니다). 열 꼴(`_COLUMN`)은 세트 대상(절점 · 파트 · 셸 …)으로 거르고",
          "  그 대상의 번호로 바꾼다",
          "`*DATABASE_HISTORY_*` 는 버린다(절점·요소 ID 를 담는다). 그 밖 `*DATABASE_` 와",
          "  `*CONTROL_*` 은 그대로 싣는다 — 안 싣으면 뽑은 덱이 애초에 안 돈다",
          "★COMPOSITE 블록(*ELEMENT_SHELL_COMPOSITE(_LONG) · *ELEMENT_TSHELL_COMPOSITE)도 고른 파트의 요소를 층 카드째 싣고 층이 가리키는 MID 의 재질도 싣는다(D17 · 예전엔 「고른 파트에 요소가 없다」)"])
op("cleanup-nodes", "메시 편집", "아무도 참조하지 않는 절점을 보고(기본)·삭제 + 세트 정리",
   "고아 절점 미사용 절점 정리 cleanup nodes orphan 삭제 bbox",
   "KooRemapper cleanup-nodes <config.yaml>",
   needs=["examples/cleanup-nodes/cleanup_demo.k"],
   files={"cn.yaml": """model: examples/cleanup-nodes/cleanup_demo.k
output: cleaned.k
mode: safe
report: cleanup_report.json
"""},
   cmds=["KooRemapper cleanup-nodes cn.yaml"],
   outputs=["cleaned.k", "cleanup_report.json"],
   notes=["**기본 `mode` 는 `report` 다 — 덱을 쓰지 않는다.** 지우려면 `mode: safe` 를 적어야 한다",
          "★`*SET_NODE_*` **멤버십은 참조로 세지 않는다.** 운영 덱에는 '전체 절점' 세트가 있고",
          "  그 블록은 모든 절점 ID 를 글자 그대로 담는다 — 그걸 참조로 세면 고아가 **전부** 가려진다",
          "  (실측: 13.4M 절점 덱에서 고아 118,568개가 '전부 참조됨' 으로 나온 원인이 이것이다)",
          "  대신 지운 절점을 **세트에서 뺀다**(`prune_sets`, 안 빼면 LS-DYNA `Error 10233`)",
          "★반대 실수도 똑같이 나쁘다 — CNRB 는 절점을 **NSID 로** 가리킨다. 그래서 세트를",
          "  **이름하는 카드**가 있으면 그 멤버를 전이로 남긴다(그 덱의 CNRB 71건이 이 경로다)",
          "★`safe` 의 뜻은 '**내가 이해한 것만 지운다**' 다 — 모르는 키워드도 전수 훑어서,",
          "  삭제 후보와 같은 정수를 가지면 남기고 `unknown_keyword_kept` 에 적는다.",
          "  그래서 안전을 만드는 것은 `keep_referenced_by` **목록이 아니라 전수 훑기**다",
          "  (목록은 귀속을 적고 `mode: force` 에서만 갈라진다)",
          "`*INCLUDE` 를 **읽는다** — 안 읽으면 인클루드가 쓰는 절점을 고아로 보고 지운다.",
          "  `safe` 는 못 읽은 인클루드가 하나라도 있으면 **쓰지 않는다**(rc=1).",
          "  인클루드 안에 정의된 절점은 **지우지 않는다**(주 덱만 다시 쓴다)",
          "★`bbox_before`/`bbox_after` 를 반드시 낸다 — 이 op 이 생긴 까닭이다. 기기 두께가",
          "  14.55mm 인데 `*NODE` bbox 가 67.50mm 라 낙하판이 기기에서 **53mm 밖**에 생겼다.",
          "  두 bbox 를 나란히 보면 그 중 얼마가 애초에 형상이 아니었는지가 보인다",
          "산출 덱을 **되읽어** 증명한다 — 요소가 쓰는 절점·세트 멤버가 전부 있는지 보고,",
          "  없으면 rc≠0 이다(`prune_sets: false` 로 일부러 깨면 그 자리에서 잡힌다)",
          "  keep · 모르는 키워드 · 못 읽는 세트 변종 · 못 읽은 보 족 줄로 지킨 절점도 입력에 있던 것은 산출에 있는지 잰다",
          "  (verify.undefined_kept · 2026-11-22 — 전엔 되읽지 않았다 · force 는 모르는 키워드 몫을 세지 않는다)",
          "  보 옵션 카드(SN · MN)도 Card 1 처럼 칸 읽기와 다른 읽기(공백 토큰 · 못 읽은 줄의 정수)를 둘 다 지킨다 — 못 읽은 줄은 [WARN]",
          "칸 폭은 덱을 따른다 — 고정폭을 **먼저** 읽고, 칸 하나에 두 수가 든 경우에만 공백으로",
          "  되돌린다(보 족 줄은 되돌리지 않는다 — 아래). 절점 ID 8자리는 8칸을 꽉 채우므로 공백 분해를 먼저 하면 한 토큰으로 읽혀",
          "  **요소가 쓰는 절점을 전부 지운다**(실측으로 재현했다)",
          "output · report 가 읽는 덱(주 덱 · 인클루드)과 같은 파일이면 **거절**한다 — 고쳐 쓰기가 입력을 비우고 다시 읽는다.",
          "  설정 YAML · 따라가지 않는 변형 인클루드(`*INCLUDE_TRANSFORM` …)의 파일도 덮지 않는다(산출이 그 파일을 가리킨다)",
          "보 족 카드(보 · 이산 · 질량 · 안전벨트 · 플롯)는 칸 자리를 안다(보 `_ELBOW` 의 가운데 절점 MN · `_WARPAGE` 의 SN1 · SN2 도 —"
          " SN 이 스칼라 절점이면 되읽기가 `*NODE_SCALAR` 를 본다) — 고정폭 줄은 늘 설명서 칸으로 읽고(카드 폭 뒤 꼬리 글 ·",
          "  SLEN · MASS 칸 안 빈칸에도) 안전벨트 SLEN 을 8칸에 써 줄이 두 가지로 읽히면 두 읽기의 절점을 **다** 남긴다",
          "  (한 읽기만 말하는 절점 수 `nodes.used_only_by_other_reading` — 덱에 없는 번호는 되읽기가 미정의로 세지 않는다)",
          "쓰는 칸(EID · PID · 절점)에 빈칸이 낀 보 족 줄(공백으로 가른 줄)은 칸으로 읽지 못한다 — 줄마다 「파일:줄 키워드」 를 [WARN] 으로",
          "  대고(리포트 warnings) 그 줄의 정수 가운데 덱의 절점 번호는 지우지 않는다(kept_by `(unreadable beam-family lines)` · 지키기만)",
          "★COMPOSITE 블록의 층 카드(MID · 두께 · 각)는 절점으로 세지 않는다 — Card 1 의 N1-N4(두께 셸 N1-N8)만(D17 · 예전엔 되읽기에서 rc 1)",
          "파트 제목이 「2         1」 처럼 번호로 읽혀도 제목이다(2026-12-26 — 전엔 파트 카드로 읽어 20 절점 파트가 쓰는 절점을 safe 가 지웠다 · rc 0)"])
op("export_solver", "정보·메타", "덱을 다른 솔버가 읽는 파일로 — Abaqus · ANSYS · Gmsh · OpenRadioss + 카드마다 옮김 보고",
   "솔버 내보내기 변환 export abaqus inp ansys mechanical cdb gmsh msh openradioss 대장",
   "KooRemapper export_solver <config.yaml>",
   files={"ex.yaml": """model: demo_flat.k
target: abaqus           # abaqus(.inp) | ansys(.cdb) | gmsh(.msh 4.1) | openradioss(다듬은 .k)
output: demo_flat.inp    # 기본 <model>_<target>.<확장자>
report: demo_flat.json   # 기본 <output>_<target>_export.json
strict: false            # true = 근사 · 못 옮김이 하나라도 있으면 파일을 쓰지 않는다(rc 1)
"""},
   cmds=["KooRemapper generate --dim-i 20 --dim-j 5 arc demo", "KooRemapper export_solver ex.yaml"],
   outputs=["demo_flat.inp", "demo_flat.json"],
   notes=["★Abaqus · ANSYS 는 **메시 · 재질 · 섹션 · 구속 · 하중 · 접촉 · 해석 설정까지**, Gmsh 는 메시까지다 — 벽 · 감쇠 · 동적 이완 · 이산 요소 · 관절은 못 옮김(dropped)으로 센다.",
          "  메시만 담는 형식인 Gmsh 에서는 재질까지 모두 뜻 없음(ignored)이다. 단위는 바꾸지 않는다",
          "재질 — 탄성 · 강체 · 024 · 003 · 027 · 077 둘 · 181(Abaqus) · 006 · 076 · 017(Abaqus 명시) · 폼 057(Abaqus). 그 밖의 재질은 그 카드의 밀도 · E · 푸아송비로",
          "  탄성을 대신 넣고 dropped 로 말한다(유리는 푸아송비 0.25 · 흐르는 파트는 재질 없이). 세 값도 못 읽으면 rc 1 이다. 대응표는 설명서 §54.7",
          "  ANSYS 의 시험 곡선 고무(곡선 꼴의 027 · 077 · 181) · 폼(057)은 곡선의 처음 기울기나 카드의 값으로 셈한 탄성이다(사용자 결정 2026-12-23) — 큰 변형 거동은 달라지므로 재질은 ANSYS 에서 직접 넣어야 한다",
          "★대장 — 덱의 카드 블록마다 exact(그대로) · approx(근사 — 무엇이 다른지) · dropped(못 옮김) · ignored(대상에 뜻이 없음) 가운데 하나를",
          "  정확히 한 번 정하고 까닭을 적는다. 모르는 키워드는 저절로 dropped 다. 보고 JSON 의 keywords(키워드마다) · cards(블록마다 파일 · 줄)와",
          "  산출 파일의 머리 주석에 나온다",
          "  덱 자체의 탈(옛 차례 10 절점 사면체 · 부피가 음수이거나 0 인 요소 — 파트마다 수)은 보고의 warnings 와 화면이 네 대상에서 같은 말로 알린다. 요소는 그대로 낸다",
          "★종료 코드 — 0 모두 옮겼거나 뜻이 없는 카드뿐 · 3 파일을 썼지만 approx 나 dropped 가 있다 · 1 쓰지 않았다(strict 면 3 자리가 1)",
          "Abaqus — 재질이나 두께를 모르는 파트에는 섹션을 걸지 않고 파일의 주석과 *PART 의 dropped 로 말한다(빈 껍데기를 만들지 않는다).",
          "  CalculiX 가 아는 카드는 한 요소를 풀어 확인했고 나머지는 문서로만 맞췄다. Abaqus 본체로는 확인하지 않았다",
          "  명시(Explicit) 덱의 10 절점 사면체는 C3D10M 이다. Explicit 이 받지 않는 요소(C3D20 · S8R · STRI65 · C3D5)는 적되 dropped — 2차 요소는 먼저 elform 으로 1차로 내린다",
          "ANSYS — 모델 .cdb(메시 · 재질 · 섹션 · 고정 구속 · 구속식 · 접촉 · 컴포넌트)와 하중 파일 <산출>_loads.inp(시간 표 · 강제 운동 · 힘 · 압력 · 중력 · 초기 속도 · 해석 설정) 둘이다",
          "  (사용자 결정 2026-12-22). 하중이 없는 덱은 하중 파일이 없고, 앞 실행이 남긴 것은 지운다. 이 명령이 쓰지 않은 같은 이름의 파일이 있으면 rc 1(덮지 않는다). 이름은 보고의 loads_file. MAPDL 은 .cdb 다음에 하중 파일을 읽는다",
          "  ANSYS Mechanical — .cdb 를 External Model 로 열고 하중 파일을 해석 환경의 명령(Commands) 개체에 넣는다(Mechanical 은 표로 적은 하중을 가져오지 않는다).",
          "  Mechanical 로 오지 않는 것은 보고의 target_detail.mechanical.not_imported. 여는 순서는 설명서 §54.9(Abaqus/CAE · OpenRadioss · Gmsh 도)",
          "  **ANSYS 본체로 확인하지 않았다** — 파일 머리에도 그렇게 적는다. 세그먼트 세트는 절점 컴포넌트다. 재질 번호는 99999 까지라 넘는 MID 가 있으면 1 부터 다시 매긴다(머리에 지도)",
          "구속 · 하중(Abaqus · ANSYS) — SPC(국소 좌표계는 구속식) · 강제 운동 · 초기 속도 · 힘 · 압력 · 중력 · 강체 파트와 CNRB(새 기준 절점) · *CONSTRAINED_NODE_SET · 보간.",
          "  시간 곡선이 끝난 뒤는 LS-DYNA 처럼 0 이 되게 점을 붙인다. 강체에 든 절점에 건 것은 기준 절점으로 옮긴다. 대응표는 설명서 §54.8",
          "★묶음 — 거리를 대상의 기본값에 맡기지 않고 LS-DYNA 의 규칙으로 묶일 절점을 골라 그 절점만 묶는다. 깨지는 접착(TIEBREAK)은 **깨지지 않는** 묶음으로(approx · 사용자 결정 2026-12-22)",
          "★접촉 — Abaqus 는 명시 덱이면 일반 접촉(*CONTACT), 정적 · 암시 덱이면 접촉 쌍이다. ANSYS 의 전체 접촉(단일 면 · 번호 0)은 못 옮김이다(사용자 결정 2026-12-22).",
          "  마찰만 옮기고 벌점 강성 · 선택 카드는 옮기지 않아 늘 approx 다. 늦게 켜지거나(BT) 먼저 꺼지는(DT) 접촉은 dropped",
          "★매뉴얼에 없는 꼴로 적힌 카드는 짐작해 옮기지 않는다(2026-12-22 · 사용자 결정) — dropped 이고 까닭이 「덱 결함」 으로 시작한다(없는 이름",
          "  *CONSTRAINED_RIGID_BODY · 자유도 자리의 값이 1 ~ 8 밖 · 한 칸 밀린 *BOUNDARY_SPC · 덱에 없는 세트에 건 하중과 구속)",
          "Gmsh — 파트 · 세트는 물리 그룹. 절점 세트는 점 요소, 세그먼트 세트는 면 요소를 더해 싣는다(그 요소는 덱의 것이 아니다). 재질 · 섹션 · 접촉 ·",
          "  하중 카드가 있어도 메시가 온전하면 rc 0 이고, 싣지 않은 카드가 몇 장인지 화면과 보고(keywords 의 ignored · why)가 말한다",
          "OpenRadioss — starter 가 LS-DYNA 덱을 직접 읽으므로 재질 · 접촉 · 구속 · 하중까지 **다듬은 .k** 로 낸다. 거절당하거나 읽고 말없이 버려지는",
          "  카드는 빼고(주석 한 줄) 다르게 읽히는 자리는 같은 뜻으로 고쳐 적는다 — 어긋난 절점 · 요소 줄 · 10 절점 사면체의 중간절점 차례 · 절점 카드의",
          "  TC/RC · 해석보다 먼저 끝나거나 늦게 시작하는 시간 곡선 · 강제 운동의 BIRTH · 강체가 섞인 구속 세트 · 거절당하는 접촉 이름 · 셸 세트 압력 ·",
          "  못 읽는 꼴의 세트(푼 목록으로) · 세트 옵션 이름의 자리와 대소문자 · 없는 세트 · 파트 · 절점 · 곡선 · 좌표계를 가리키는 카드(빼고 dropped — 그대로면 속도와 벽이 모델 전체에 걸린다) ·",
          "  변수(*PARAMETER 의 값을 풀어 쓰인 자리에 적는다. 정의가 덱과 끌어온 파일에 없는 변수를 쓰는 카드는 빼고 dropped 의 까닭에 그 이름을 적는다 —",
          "  그대로면 말없이 0 으로 읽힌다. & 와 이름 사이를 띄운 칸도 같다. 요소가 쓰는 파트 · 섹션 카드면 rc 1. 정의는 있으나 풀지 못한 이름은 글자를 두고 approx 로 「확인하지 못했다」) ·",
          "  적층 셸의 빈 층 칸과 탄성 층(층이 사라지거나 거절당한다) · 점탄성 재질(*MAT_GENERAL_VISCOELASTIC) ·",
          "  깨지는 접착(TIEBREAK 접촉 · *CONSTRAINED_TIED_NODES_FAILURE)은 **깨지지 않는** 묶음으로(approx) · *CONTACT_TIED_…_FAILURE 도 묶음으로(잃은 FS · FD 는 dropped) ·",
          "  음수 두께로 묶은 두 면(그대로면 닿은 뒤에 묶는 접촉이 되어 발산한다)의 배율과 묶는 거리 ·",
          "  터무니없이 단단한 바닥이 있는 벌점 접촉의 SOFT(그대로면 닿자마자 발산한다). 고친 것은 보고의",
          "  target_detail.rewrites 에 있다",
          "OpenRadioss 가 rc 0 으로 다르게 읽는 칸은 고쳐 적는다 — 보 단면의 t 방향 두께(그대로면 1 × 3 보가 1 × 1 이 된다) · 원형 관(단면값의 ELFORM 2) · 좌표계 위의 좌표계(CIDL · CID → 전역).",
          "  표와 곡선의 배율 · 옮김(SFA · SFO · OFFA · OFFO — 셈해 넣는다) · POINT 로 축을 준 ROTATE(앞의 변환까지 셈한 축을 바로 적는다) · 20 칸 강제 운동의 VID(그 카드만 표준 폭으로) · 쉼표로 적은 마찰표 · 절점 변환 · 적층 파트(고정 칸으로).",
          "  옵션이 붙은 *PART 는 starter 가 받는 이름으로 남긴다(_INERTIA 의 무게중심이 원점이거나 절점이면 좌표로 적는다 — 그대로면 질량이 더해진다). 두께 셸의 적층(*PART_COMPOSITE_TSHELL)을 쓰면 rc 1.",
          "  걸 파트 세트(*LOAD_BODY_PARTS)를 잃은 중력은 빼고 말한다(그대로면 모델 전체에 걸린다). 낸 파일에 없는 곡선 · 표를 쓰는 재질은 탄성으로 대신하고 dropped 로 말한다(그대로면 starter 가 멈춘다).",
          "  출력 요청은 starter 가 읽는 것만 남기고 나머지는 뺐다고 말한다(모두 ignored).",
          "  고쳐 적을 수 없는 것(보의 끝 풀림 · 닿으면 용접하는 벽 FRIC 2 · 3)은 카드를 두고 dropped 로, 뜻이 덜 큰 칸은 이름과 값을 approx 의 why 로 말한다.",
          "  회전 하중 *LOAD_BODY_RX · _RY 는 축을 돌린 새 좌표계의 _RZ 로 적는다(엔진은 이름과 상관없이 Z 축으로 돌린다). 좌표계(CID)와 회전 중심을 함께 적은 카드와 움직이는 좌표계는 빼고 말한다. 회전 하중이 둘 넘으면 엔진이 하나씩 따로 더하므로 approx 로 말한다.",
          "  점용접(*CONSTRAINED_SPOTWELD)은 용접마다 *CONSTRAINED_GENERALIZED_WELD_SPOT 하나로 적는다 — 읽히지 않는 파손 시각(TF) · 파손 소성변형(EP)과 2 가 아닌 지수는 approx 로 말하고, 강체나 앞 용접이 이미 잡은 절점의 용접은 뺀다.",
          "  용접이 쥔 절점의 구속 · 강제 운동은 절점 줄로 갈라 적는다(세트로 두면 starter 가 말없이 버린다). 전단으로 끊어지는 용접의 구속은 그 용접의 절점 모두에 건다(approx).",
          "  강체 벽은 강체와 점용접의 절점을 붙들지 않는다(starter 가 벽에서 뺀다) — LS-DYNA 와 달라지는 벽(점용접 · RWPNAL 을 준 평면 벽의 강체)은 카드를 두고 dropped 로 말한다.",
          "  스프링 방향은 두 절점(IOP 2) · 전역 X 에 수직이거나 +X 인 벡터만.",
          "  보마다 적은 방향(_ORIENTATION)은 읽히고, 단면 치수 · 옮김(_THICKNESS · _SECTION · _PID · _OFFSET)은 읽히지 않아 approx 로 말한다.",
          "  마찰표(*DEFINE_FRICTION)는 접촉 하나에만 걸린다 — 표를 쓰는 다른 접촉에는 표의 기본값을 적는다. 파트마다의 마찰(FS -1)과 압력의 표(FS 2)는 마찰 없이 적고 말한다.",
          "  입자(*ELEMENT_SPH · *SECTION_SPH)는 남긴다(입자만 있는 덱도 낸다) — 부피로 적은 질량은 밀도를 곱해 적는다(밀도를 읽지 못하면 뺀다). 입자에 쓸 수 없는 재질(*MAT_024 · 003 들)은 탄성으로 대신한다. *CONTROL_SPH 는 옮겨지지 않는다.",
          "  입자는 *CONTACT_AUTOMATIC_NODES_TO_SURFACE 의 절점 쪽과 묶음에서만 닿는다 — 한 쪽이 입자뿐인 다른 접촉은 빼고, 섞인 것은 두고 말한다.",
          "  *MAT_ADD_EROSION 의 제외 번호(EXCL)를 적은 칸은 비운다(그대로면 그 번호가 파손값이 된다). 곡선으로 준 SIGP1 · LCFLD · ENGCRT 는 옮겨지지 않아 dropped 로 말한다.",
          "  카드 줄 끝의 주석($)은 떼고 적는다 — 80 칸 안에 있으면 starter 가 수로 읽으려다 멈춘다.",
          "  손상 모형(IDAM)을 함께 쓰고 NCS 가 1 이하면 카드 1 · 2 의 파손값도 읽히지 않아 dropped 로 말한다.",
          "★풀지 못하는 해석(2026-12-22 · 사용자 결정) — 암시(정적 · 동적) · 고유치 · 열 덱을 OpenRadioss 로, 명시 덱을 ANSYS 로 내면 메시 · 재질 · 구속 · 접촉은",
          "  옮기고 해석 설정과 끝 시각은 뺀다. 파일 머리와 보고 맨 앞(analysis.note)에 「이 대상은 이 해석 종류를 풀지 못한다. 모델만 옮겼다」 · rc 3",
          "  종류는 *CONTROL_TERMINATION · *CONTROL_IMPLICIT_GENERAL(IMFLAG) · _DYNAMICS · _EIGENVALUE · *CONTROL_SOLUTION 으로 읽는다(analysis.type).",
          "  명시와 암시를 오가는 덱은 Abaqus 에도 그렇게 말한다. IMFLAG · NEIG 가 &변수면 그 칸을 읽지 못했다고 말한다. 끝 시각이 없는 조각 덱(none)에는 말하지 않는다",
          "★받지 못하는 재질(2026-12-22 · 사용자 결정) — OpenRadioss 는 그 카드의 밀도 · E · 푸아송비로 같은 번호의 *MAT_ELASTIC 을 넣고 그 카드를 dropped 로",
          "  말한다(값은 target_detail.elastic_substitutes). 값을 읽을 수 없으면 쓰지 않는다(rc 1). 섹션(PERI · EFG · SPG)은 여느 솔리드(ELFORM 1)로",
          "  starter 가 받는 재질(081 · 034 · 스프링 · 안전띠 · 점용접 …)은 카드를 그대로 두고 어느 /MAT/LAW 로 읽히는지 approx 로 말한다. starter 가 멈추는 쓰임(적층 아닌 셸의 054 ·",
          "  곡선 없는 037 …)만 받지 못하는 재질처럼 다룬다. 점용접 보(ELFORM 9)는 원 단면으로 적고 *CONTROL_UNITS 를 더한다(값은 그대로). 재질 표는 설명서 §54.4",
          "  그 재질의 빈 칸은 0 으로 적고(starter 는 정해지지 않은 값으로 읽기도 한다), 0 을 LS-DYNA 처럼 읽지 않는 칸(098 의 EPSO · 105 의 EPSD · S · DC …)에는 LS-DYNA 가 쓰는 값을 적는다.",
          "  시험 곡선으로 준 고무(027 · 077)는 starter 가 상수를 맞춘다 — 027 은 시편 치수로 나눈 새 곡선을 물리고, 077 의 읽히지 않는 것(PR 이 음수일 때의 둘째 줄 · 077_O 의 점성 항 · 이완 곡선)은 dropped 로 말한다.",
          "  비면 starter 가 멈추는 칸은 채우지 않고 어느 칸인지 dropped 로 말한다. 점용접 보의 섹션을 함께 쓰는 다른 재질의 파트에는 ELFORM 1 의 사본을 건다.",
          "★유리(페리다이나믹스 — *SECTION_SOLID_PERI · ELFORM 48 · *MAT_ELASTIC_PERI)는 네 대상 모두 같은 자리 절점을 파트 안에서 합쳐 이어진 메시로 낸다",
          "  (푸아송비 0.25 · 문턱 = 그 파트의 가장 짧은 변 × 0.001). 합친 수와 문턱은 보고의 parts[].joined_nodes · join_tolerance",
          "★흐르는 파트(ALE · 오일러 섹션에 폭약 · 공기 · 물 재질)는 메시만 남기고, 재질 없는 파트에서 멈추는 OpenRadioss 에서는 요소 · 파트 · 그 파트만",
          "  가리키는 접촉째 뺀다(target_detail.parts_left_out). 흐르는 파트뿐이면 쓰지 않는다(rc 1). 보고의 parts[].kind 가 plain · glass · flow",
          "요소 번호는 족과 상관없이 하나다(OpenRadioss 는 덱 번호 그대로) — 솔리드 1 과 셸 1 처럼 겹치면 뒤 족에 새 번호를 주고 지도를 보고(target_detail.renumbered)에 싣는다.",
          "  절점 번호가 대상의 자릿수(Abaqus · ANSYS 9 자리)를 넘으면 1 부터 다시 매긴다",
          "이름은 번호 + 제목의 영문자 · 숫자다(P12_battery_top · NSET5 · SEG7) — 한글 · 빈 · 겹친 제목도 유일하다. 원래 제목은 보고의 parts 에 있다",
          "축퇴 육면체(절점을 겹쳐 쓴 쐐기 · 피라미드 · 사면체)는 제 꼴로 접는다. 접지 못한 꼴 · 정의되지 않은 절점을 쓰는 요소는 빼고 말한다",
          "*INCLUDE 는 펼쳐 넣는다 — 못 찾은 파일 · *INCLUDE_TRANSFORM · 폭이 섞인 닫힘은 거절. 절점 · 요소 줄의 &변수도 거절한다(OpenRadioss 는 값을 풀지 못했을 때만)",
          "Abaqus · ANSYS 로 낼 때는 &변수를 값으로 풀지 않는다(정의가 있어도) — 그 칸이 있는 구속 · 하중은 쓰지 않고 dropped 로 말한다",
          "거절이어도 보고는 쓴다(error · output_written false). 산출 · 보고가 읽는 파일과 같은 파일이면 거절한다"])
op("neutralaxis", "정보·메타", "적층의 EI 가중 중립축·굽힘강성 계산", "중립축 적층 EI 굽힘강성 stack 중립면",
   "KooRemapper neutralaxis <mesh_file> [--axis x|y|z]",
   files={"box.yaml": BOX}, cmds=[BOX_CMD, "KooRemapper neutralaxis box.k"], outputs=[],
   notes=["층 = 파트. 솔리드는 두께를 메시에서, 셸은 요소 두께(*ELEMENT_SHELL_THICKNESS · _BETA · _MCID · _COMPOSITE) · 없으면 *SECTION_SHELL 에서 읽는다.",
          "  파트 안에서 요소마다 다르면 넓이로 잰 평균 하나로 셈하고 범위를 말한다(2026-12-22 — 전엔 섹션 T1 만 읽었다)",
          "E 나 두께를 못 읽은 파트는 **제외하고 그렇게 말한다** — 0 으로 쓰지 않는다",
          "shellmap 은 평면 덱의 축=0 을 중립면으로 본다 — 이 op 의 오프셋이 그 전제를 재는 자다"])
op("version", "정보·메타", "버전 출력", "버전", "KooRemapper version", cmds=["KooRemapper version"])
