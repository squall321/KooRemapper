# 그다음 바이너리 판 목록(12-26)

`next-binary-1226` 판을 짓고 검토하며 찾았지만 넣지 않은 것이다. 대부분 앞서 게시한 판(`ace033f2`)에도 있던 것이고, 아닌 것은 그렇게 적었다. 이 판은 `dist-20261226-083900Z` 로 게시했다. 12-24 목록(`deferred-defects-1224.plan.md`)의 98 건은
이 판에서 닫혔거나 아래 3 절로 옮겼다. 항목마다 「무엇 — 어느 파일부터 — 어떻게 확인」 순서로 적는다. 착수할 때 다시 잰다. 「읽음」 은 코드로만 본 것이다.

처음 48 가지 가운데 열하나는 같은 날 저녁에 마저 고쳤다(`34a1935a` 와 그다음 커밋) — 섞인 단위계의 리포트(응력 · 변위 · 피크 시각), `- {…}` 꼴 목록, `IMFLAG`, 방향이 다른 속도, 섹션 번호 겹침, 사각형이 반듯하지 않은 기준 셸의 뒤집힌 요소, 폭이 다른 인클루드의 덱 요지와 덱의 표, 캠페인 여유 · 비교 표의 메모리.

이어받는 순서 — ① 1 절(말없이 틀리는 것)부터, ② 사용자 결정이 난 3 절, ③ 나머지. 규칙과 시험하는 법은 `next-binary-1226.context-notes.md` 를 먼저 읽는다.

## 1. 말없이 틀리는 것(종료 코드 0)

### 굽힘 · 면

- [x] 한쪽 끝이 45° 넘게 기운 호에서 `simple_bent` 와 `extract-surface --face top` → `shell_bent` 가 끝 벽을 윗면에 넣는다(60° 호의 각 68.2° · 부피 32.344, 손 계산 25.717). 호의 가운데가 z 축을 보게
  돌려 두면 90° 까지 맞는다 — `include/util/SurfaceSides.h` 의 `classify` — 40 ~ 180° 호를 손 계산(부피 4θ(R − 3/2))과 견준다. 회귀 `test_simple_bent_geometry.py` · `test_surface_sides.py`.
  (12-26 고침 — `08f3b4d2` · `cc08b987`. 통째로 45° 안이고 넓은 윗면 · 아랫면과 직각으로 만나는 끝 벽을 가른다. `simple_bent` 는 눕힌 호 90°(44 칸까지), 가운데를 맞춘 호 180° 까지 손 계산과 맞는다. 150° 넘는 호는 바깥 반지름이 두께의 두 배를 넘을 때다. `extract-surface` 로 뽑아 `shell_bent` 로 주는 길은 눕힌 호 75° 까지다)
- [x] 모서리를 둥글리거나 모따기한 상자를 기준으로 준 `simple_bent` 의 부피가 23 ~ 24 % 크다(256 · 369, 전에는 네 배 넘게 컸다. `[WARN]` 은 나온다) — `include/util/SurfaceSides.h` 의 `findWalls` 와 replace 의 펼치기 — 둥글린 상자의 산출 부피를 기준과 견준다.
  (12-26 고침 — `927c9212` · `18b4aff7`. 23 ~ 24 % 는 부피가 아니라 상세 메시의 늘어남이었다. 가장 안쪽 요소에서 다시 펴 +0.7 ~ +4.5 % 로 줄였다. 늘림 · 옮기지 못한 절점 · 뒤집힌 요소가 하나도 늘지 않을 때만 다시 편 것을 쓴다. 옮기지 못하는 절점은 네 모퉁이만 남고 `[WARN]` 이 말한다. 둥글림을 여덟 조각으로 나눈 상자는 아직 많이 남는다)
- [ ] 옆벽이 둥글림 반지름의 반보다 낮으면 옆벽을 윗면에 두고 말하지 않는다(설명서에 적었다) — 같은 `findWalls` — 높이 1 · 반지름 3 인 상자의 윗면 장수.
  (12-26 고쳤다가 거뒀다 — `5b8eaa70`. 꺾이는 차례로 가르는 규칙이 비탈 45 ~ 49° 의 사다리꼴 · 짧고 두꺼운 꺾은 판 · 바닥이 평평한 거친 돔에서 게시 판이 맞게 내던 면을 말없이 뺐다. 수직에서 6° 안으로 좁혀도 다섯 꼴이 남았다)
- [ ] 위아래를 다 둥글린 기둥을 30 ~ 40° 기울이면 옆벽의 4 ~ 10 % 가 윗면에 남고, 메시가 거친 공 · 낮은 돔은 옆 띠의 일부를 잃는다(2 % 넘게 잃는 15 개 가운데 넷은 말이 없다) — 같은 함수.
  (12-26 다시 쟀고 고치지 않았다 — 말없이 2 % 넘게 잃는 꼴이 열로 앞 판과 같다. 기울기로 `[WARN]` 을 더하면 맞는 꼴에도 난다)
- [x] `extract-surface` · `boundary` 가 ELFORM 27(21 절점 쐐기)의 앞 여덟 절점을 육면체 꼭짓점으로 읽어 윗면이 72 장으로 나온다(맞는 수는 20) — `include/util/SurfaceSides.h` 와 요소 위상표 — 쐐기 20 개 덱의 윗면 장수.
  (12-26 고침 — `c721305e`. ELFORM 25 ~ 28 은 매뉴얼에 코너 차례가 없어 겉면을 세지 않고 rc 1 로 말한다. 27 은 21 절점 쐐기가 아니라 20 절점 사면체다)
- [ ] `indent` 를 + 방향으로 누르면 초기 응력의 부호가 자기 굽힘과 반대다. 3 절 1 의 결정과 함께 본다 — `ModelAssembler.cpp` 의 indent 응력 — 양쪽 방향으로 눌러 윗면 응력의 부호를 견준다.

### 재질 · 섹션

- [x] `squeeze` · `bend` · `indent` 가 음수 PR 을 받는다. `prestress` · `replace` 는 거절한다 — 재질 읽기를 `mergemat::elasticCard` 한 곳으로 — PR −0.3 인 덱을 다섯 op 에 넣어 종료 코드를 견준다.
  (12-26 고침 — `6f696d53` · `36bef311`. 다섯 op 이 같은 범위 -1 < nu < 0.5 를 쓰고 같은 글로 거절한다. 음수를 받는 쪽으로 맞췄다)
- [x] `*MAT_027` 에 곡선을 주면 A · B 로 셈한 E 를 그대로 쓴다. 카드에서는 곡선이 이긴다(Vol_II) — `include/parser/MaterialElastic*` — 곡선이 있는 027 덱의 E 를 `modelmeta` 로 본다.
  (12-26 고침 — `b5486594`. 곡선이 있으면 E 를 모르는 것으로 두고 말한다. 곡선에서 E 를 뽑지는 않는다)
- [x] PR 이 `&변수` 면 0 으로 읽는다 — 같은 자리 — `*PARAMETER` 로 PR 을 준 덱. (12-26 고침 — `b5486594`. `*PARAMETER` 의 값으로 풀고, 풀지 못하면 이름을 말하며 멈춘다)
- [x] restack 의 쌓인 옵션 섹션 검사가 첫 묶음만 본다 — `ModelAssembler.cpp` 의 restack 앞 검사 — 한 `*SECTION_SOLID` 아래 둘을 쌓고 둘째를 쓰는 파트. (12-26 고침 — `fc7394ee`. 쌓인 벌을 끝까지 본다)
- [x] `contact` 의 `detect` 가 맞닿은 면의 둘레에 있는 옆면까지 접촉 면으로 센다. 위아래로 쌓은 두 파트에서 맞닿은 면은 둘인데 여덟이 든다(접촉은 맞게 생긴다) — `src/commands/contact_helpers.cpp` 의 `ct_narrowPhaseCheck` — 정육면체 둘을 쌓아 세그먼트를 센다.
  (12-26 고침 — `a2032c1f`. 둘레에서 이어지는 옆면을 뺀다. 큰 판 위 작은 블록에서 맞은쪽 면이 한 줄 더 드는 것은 그대로다)
- [x] `refine` 의 이웃 검사가 주 덱의 폭을 물려받는 인클루드를 건너뛸 수 있다(읽음) — LONG 덱의 이웃 파트를 머리 줄 없는 인클루드에 두고 `refine`. (12-26 고침 — `0d16b72c`. 주 덱의 폭을 물려받아 읽는다)
- [x] `damping_apply_to_all_parts` 가 `*PART +` 처럼 부호를 띄어 적은 덱에서 제목을 번호로 읽을 수 있다(읽음) — `ModelAssembler.cpp` 의 `md_enumerateAllPids`. (12-26 고침 — `bee71df2`. 파트를 공용 읽기로 센다)

### 지운 것을 가리키는 카드

- [ ] 지운 파트를 `40.0` 으로 적은 칸이 카드 여덟에서 남는다(`*SET_PART_LIST` · `_GENERATE` · `*SET_NODE_GENERAL` 의 PART 줄 · `*CONTACT` · `*INITIAL_VELOCITY_GENERATION` · `*BOUNDARY_PRESCRIBED_MOTION_RIGID` ·
  `*DATABASE_HISTORY_PART` · `*CONSTRAINED_RIGID_BODIES`) — `ModelAssembler.cpp` 의 `rsIntField`(여러 op 이 쓴다) — 그 카드마다 `40.0` 을 적고 파트 40 을 바꾸는 `place_fragment`. 옮길지 멈출지는 3 절.
- [x] 밖의 `*MAT_ADD_EROSION` 하나에 재질 둘을 쌓은 덱은 블록째 지워 둘째 재질의 줄도 사라지고 첫 재질만 말한다. 매뉴얼(Vol_II 2-80)은 MID 하나까지다 — `processPlacedReferences`.
  (12-26 고침 — `652885d3`. 함께 지워지는 재질을 말하고 멈춘다. 다섯 줄 아래로 쌓은 꼴은 Card 3 과 가를 수 없어 그대로다)
- [x] `fillet` 이 원 파트를 번호로 적은 `*CONTACT_ENTITY` · `_SPG` 에 새 파트가 들지 않는 것을 말하지 않는다 — `filletPidRefs`. (12-26 고침 — `b95c6256`. 두 카드와 쌓인 카드의 둘째 줄도 말한다)

### 내보내기(OpenRadioss · Abaqus · ANSYS)

- [x] 묶는 접촉의 종속 절점도 starter 가 강체 벽에서 뺀다(읽음) — 같은 파일의 `wallNodes` — 묶은 판 둘과 벽 하나. (12-26 고침 — `6d16afb5`. starter 와 엔진으로 재어 맞음을 확인했고, 벽을 `approx` 로 말한다. 카드는 그대로 낸다)
- [x] 세트 번호 칸에 글자가 있으면 그 칸을 말없이 버리고, 절점 일부만 없는 세트를 말하지 않는다 — `src/export/ExportSets*`. (12-26 고침 — `265e3e0d`. 글이 든 세트와 거기 건 카드를 빼고 말한다. 없는 절점의 수도 말한다)
- [x] `*ELEMENT_SHELL_COMPOSITE_SHL4_TO_SHL8` 을 읽지 않는다 — `src/parser` 의 요소 옵션 표. (12-26 고침 — `b44da200`. 읽게 넓히지는 않았다. `elform` 이 그 파트를 건너뛰고 까닭을 말한다 — 매뉴얼이 이 짝을 허락한다고 말하지 않는다)
- [ ] 허니컴 재질의 E 는 다 눌린 뒤의 값이다(말은 한다). 누르기 전 값을 쓸지는 3 절.

### 설정과 읽기

- [x] 음수를 말없이 버리는 수 칸이 더 있다(후보 253 자리를 뽑아 두었다 — 대부분 뜻이 없는 칸이다). 이 판은 implicit · relax · stabilize 만 막았다 — op 마다 `x > 0` 으로 거르는 자리 — 음수를 적고 산출이 그대로인지 본다. (12-26 고침 — `c18f4e85`. 253 칸을 재어 뜻이 있는 칸만 열두 op 에서 말한다. `z_tolerance` 는 부호와 상관없이 크기만 쓰므로 뺐다)
- [x] 단독 `squeeze` 는 덱에 `*LOAD_THERMAL_…` 이 하나라도 있으면 제 온도 하중을 거절한다. 상관없는 절점 세트의 하중이어도 그렇다 — `src/commands/core_ops.cpp` 의 squeeze. (12-26 고침 — `f58f2b64`. 팽창하는 절점에 걸리거나, 꼴이 다르거나, 절점을 정할 수 없을 때만 거절한다)
- [x] 폭이 주 덱과 다른 인클루드(제 `*KEYWORD` 를 단 것)를 주 덱의 폭으로 읽는 op 이 더 있는지 재지 못했다(읽음) — `include_closure::read` 로 담아 훑는 `tetremesh` · `meshfix` · `rebind` · `strip` · `dr_curves` ·
  `squeeze_assemble` · `src/mapper/SegmentFlip.cpp` · `src/parser/GridCardWalk.cpp` — 표준 덱 + LONG 인클루드와 LONG 덱 + 표준 인클루드의 산출을 한 폭으로 적은 덱과 견준다(`test_modelmeta_includes.py` 의 G 절이 틀이다).
  `modelmeta` · `decktables` · `surfmesh` · `surfview` · `stackdiagram` 은 이 판에서 고쳤고, `implicit` · `relax` · `stabilize` 는 맞으며, `export_solver` · `meshtables` 는 까닭을 말하고 거절한다. (12-26 고침 — `5696628f`. `dr_curves`(explicit · implicit · modal) · `tetremesh` · `meshfix` · `rebind` · `GridCardWalk` 를 고쳤다. `strip` · `SegmentFlip` · `CarryoverApply` 는 맞았다)
- [x] 섹션이 없는 20 절점 육면체의 `second_order` 가 거짓이다 — `modelmeta.cpp`. (12-26 고침 — `e0130956`)
- [x] `*DEFINE_TABLE_COMPACT` 의 곡선 번호를 번호 셈에 넣지 않는다 — `src/parser/MaterialIds.cpp` 의 곡선 훑기. (12-26 고침 — `23b32696`. 매뉴얼에 번호 규칙이 없어 겹칠 수 있다고 말한다)
- [x] `_ID` 카드에 ID 줄 하나와 카드 여럿을 적은 덱에서 번호가 값 없는 `&변수` 인 카드를 제목으로 보고 뺀다 — `src/export/DeckParameters.cpp` 의 `idLinesOf` — LS-DYNA 도 멈출 덱이라 급하지 않다.
  (12-26 고침 — `ec08dd26`. ID 줄이 하나뿐인 블록으로 다시 읽는다. 카드가 셋이면 가를 수 없어 매뉴얼 꼴로 읽는다)
- [x] 단독 `cnrb2spring` 이 새 세트 번호를 첫 카드만 보고 정하는지 확인한다(읽음) — `src/commands/cnrb2spring.cpp`.
  (12-26 고침 — `40f3e2f3`. 번호는 첫 카드만 보고 정하지 않았다. 대신 빈 제목 · `+` · LONG=Y 인클루드의 번호를 놓치던 것과, 지운 세트를 가리키는 카드 열두 꼴이 rc 0 이던 것을 고쳤다)
- [x] 인클루드 안의 접촉은 `skip_existing` · `subtract_existing` 이 보지 않는다(설명서에 적었다) — `src/commands/contact_helpers.cpp`. (12-26 고침 — `8893e988`. 단독과 `assemble` 모두 인클루드까지 본다)

### 짜임

- [x] `restack` 대상의 `*PART` 가 인클루드에만 있으면 산출을 쓴 뒤 까닭이 흐린 rc 1 로 끝난다 — restack 의 파트 찾기 — 까닭을 앞에서 말하고 쓰지 않는다. (12-26 고침 — `ecd27deb`. 쓰기 전에 파일 이름을 말하고 멈춘다)
- [x] 권취 배터리의 `merge_cc` 가 쓰이지 않는 재질 카드를 적는다(말은 한다). (12-26 고침 — `b83f3eb4`. 그 카드를 적지 않는다)
- [x] MCP `compare_decks` 는 `file_id` 없이 부르면 두 세션에 입력 덱이 여럿일 때 후보만 주고 멈춘다. 주 덱을 고르는 규칙을 콘솔과 맞춘다 — `platform/backend/app/modules/sessions/deck_compare.py`. (12-26 고침 — `4454f75f`. 고르는 규칙은 그대로 「하나일 때만」 이고, 후보를 요소가 많은 차례로 수와 함께 준다 — 다음 부름에서 `file_id` 를 바로 고를 수 있다)
- [x] 판 두께 방향을 모르는 리포트의 방향 낱말은 Z 로 짐작하고 말하지 않는다(읽음) — `app/reports/headline.py`. (12-26 고침 — `7be432e7`. 짐작은 캠페인 요약에만 있었고 이제 그렇게 말한다. 단건 리포트는 짐작하지 않고 덱의 축을 늘 옆에 적는다)
- [x] `matswap` 이 쉼표로 적은 `*PART` 카드를 고정 칸으로 다시 적는다(값은 같다) — `src/commands/matswap.cpp` 의 `msw_updatePartLine`.
  (12-26 고침 — `d00145a1`. 바꾸는 토막만 갈아 쓴다. `cclip` · `ale` · `matdb` 의 같은 자리 셋은 값이 같아 남겼다)
- [ ] 저장소의 옛 시험 산출 덱 13 개는 카드가 어긋나 있고, 기록해 둔 옛 산출 28 개에는 부피가 음수인 요소가 있다. 다시 낼지 지울지 정한다.

### 12-26 저녁의 검토가 찾은 것(앞 판에도 있던 것)

- [ ] `cnrb2spring` 이 `&변수` 로 적은 지운 세트를 놓친다(rc 0 · 말 없음) — `src/commands/cnrb2spring.cpp` — `*PARAMETER I sid 9001` 과 `*BOUNDARY_SPC_SET &sid`.
- [ ] 벌마다 ID 줄을 적은 `*LOAD_SEGMENT_SET_ID` 를 내보내기가 잘못 읽어 하중을 뺀다(까닭도 틀리게 말한다) — `src/export` — ID 줄에 번호만 있는 꼴과 제목이 숫자 하나인 꼴.
- [ ] `contact` 의 `detect` 가 단독과 `assemble` 에서 고르는 면의 수가 다를 때가 있다(요소 크기가 크게 다른 330 덱 가운데 19). 다른 것은 모두 겹치지 않는 덤 면이다 — 단독은 전체 평균 칸, `assemble` 은 쌍마다의 평균 칸으로 후보를 찾는다.
- [ ] 법선이 안쪽을 보는 닫힌 셸은 접촉의 옆면이 그대로 남는다(닿은 면은 잃지 않는다) — `ct_sideBySide` — 3 × 3 × 2 상자 둘 가운데 하나를 뒤집은 덱(21 면, 맞는 수는 9).
- [ ] `*MAT_027` 의 PR 칸이 글이면 nu 0 · E 2.4 를 지어낸다. `*MAT_VISCOELASTIC` 의 `&k` 를 풀지 못하면 E 와 nu 가 말없이 빠진다 — `src/parser/MaterialElastic*`.
- [ ] `squeeze` 가 `<p*1.0>` 꼴의 PR 을 읽지 못해 rc 1 로 끝난다 — 같은 자리.
- [ ] `restack` 에서 인클루드의 `*PART` 번호가 `&변수` 면 산출을 쓴 뒤 까닭이 흐린 rc 1 로 끝난다.
- [ ] `refine` 의 이웃 검사가 제 `*KEYWORD` 로 폭이 다른 인클루드를 건너뛴다. 번호를 단정하지 못했다고만 말하고 매달린 절점은 말하지 않는다.
- [ ] `matdb` 의 「모든 파트」 감쇠가 `*END` 뒤의 `*PART` 도 센다.
- [ ] 배터리에 쓰지 않는 집전체 재질 카드가 두 꼴에서 남는다 — 적층 `geometry.n_unit_cells: 1` + `merge_cc: true` 의 MID 9, 납작한 권취의 MID 15. 없는 재질을 가리키는 파트는 없다.
- [ ] `info` 가 변환 옵션을 쌓은 셸(`*ELEMENT_SHELL_COMPOSITE_SHL4_TO_SHL8`)을 읽지 않았다고 말하지 않는다. `elform` 은 말한다.
- [ ] `cclip` · `ale` · `matdb` 가 쉼표로 적은 `*PART` 카드를 고정 칸으로 다시 적는다(값은 같다).
- [ ] OpenRadioss 내보내기가 `*SET_…_GENERAL` 의 없는 BOX 번호를 `exact` 로 말한다(starter 는 경고 690) — `ExportModelBuild.cpp` 의 `readSets`.
- [ ] N4 = 0 으로 적은 삼각형 셸에 `info` 가 「references non-existent node 0」 이라고 말하고, `refine` 은 그 셸을 나누지 않는다. LS-DYNA 는 N4 = N3 과 같게 읽는다.
- [ ] `ct_mergeFaces` 가 솔리드와 절점을 나눠 쓰는 셸의 면을 둘 다 지울 수 있다(읽음) — 솔리드 겉에 셸을 입힌 파트로 `detect`.
- [ ] `bat::curveCells` 가 ID 줄이 하나인 곡선 블록을 잘못 읽을 수 있다(읽음).

## 2. 실제 솔버로 재야 하는 것

이 박스의 LS-DYNA 라이선스가 만료됐고 Abaqus · ANSYS 는 없다. 라이선스가 서면 아래를 먼저 잰다.
- [ ] `squeeze` 초기 응력의 부호(3 절 1) — 요소 하나를 x 로 1 % 줄인 덱.
- [ ] 접촉 — AUTOMATIC TIEBREAK 의 묶는 거리, `SECOFFSET` 의 부호, 응집 쐐기의 `INTER205` 꼴.
- [ ] 배터리 — 셀 받침과 묶기, 집전체의 기준 온도, 부풂.
- [ ] Abaqus · ANSYS 내보내기 — `build/export_check_kit` 의 덱을 열어 본다.

## 3. 사용자가 정할 것

답이 나면 그 줄을 1 절로 옮겨 짓는다. 권하는 쪽을 앞에 적었다.

### 산출이 바뀌는 것

1. **`squeeze` 초기 응력의 부호** — x 로 1 % 줄이면 +2,827 MPa(인장)를 적는다. OpenRadioss 에서는 양수가 줄어들고 음수가 늘어났다. LS-DYNA 로 확인한 뒤 뒤집는 쪽을 권한다. 아니면 지금 값을 두고 설명서의 글을 바로잡는다. `indent` 의 + 방향도 같은 물음이다.
2. **배터리의 셀 받침과 묶기** — 쌓은 배터리에서 파우치와 전극을 묶는 접촉이 가장 거친 메시부터 묶이지 않는다(틈 0.2765 mm, 묶는 거리 0.175 mm 이하). 강체 PCM 파트 둘은 절점을 나눠 쓰는데 합치는 카드가 없다. `dent` · `side` 의 받침은 되살리는 쪽을 권한다.
3. **집전체의 기준 온도 · 파우치의 초기 인장 식**(138 과 206 MPa) — 어느 쪽이 의도한 값인지.
4. **`dual_offset` 의 응력 식** — 두 층의 두께 비를 어떻게 넣을지.
5. **`wrap`** — 권취 축이 지나가는 요소의 응력은 적지 않는 쪽을 권한다.
6. **허니컴의 E** — 다 눌린 뒤의 값(지금)과 누르기 전 값.
7. **회전 하중 여럿** — 축 하나의 `*LOAD_BODY_RZ` 로 합칠지(식과 0.13 % 안에서 맞는다), 지금처럼 따로 내고 approx 로 말할지.
8. **파트 번호를 `40.0` 으로 적은 칸** — 옮기는 쪽을 권한다. 아니면 멈춘다.
9. **`simple_bent` 를 사면체 · 여러 층 쐐기 기준에도 쓸지** — 한 줄이면 열리고 재 보았다.
10. **출력 카드의 기본값** — `database` 의 NEIPH(단독 0 · assemble 6), D3DUMP · RUNRSF · D3DRLF 의 주기.

### 멈출지 알리기만 할지

11. 옛 꼴의 열팽창 카드를 `--strict` 에서 rc 1 로.
12. 강체 재질끼리 합치는 `merge`.
13. 옵션 꼴 파트를 남기는 `disconnect full`.
14. `restack` 이 응집 파트에 여느 재질을 넣을 때 — 지금처럼 멈추는 쪽을 권한다.
15. 맨 위 `material:` 의 `nu: 0` — 게시 판은 rc 1 이다. 다음 판의 가지에서는 적은 값으로 센다(`36bef311`, 덱의 카드에 0 을 적은 것과 같은 줄). 이대로 두는 쪽을 권한다.
16. `matdb` 의 `damping_apply_to_all_parts` 에 옵션 꼴 파트를 넣을지.

### 면 고르기

17. 윗면 · 아랫면의 문턱 45°.
18. 낮게 자른 공(솔더 볼)의 옆 — 지금은 옆면으로 본다(패드에 닿는 면을 뽑기에 맞다).
19. 벌어진 옆벽을 가르는 규칙이 200 줄이다. 부담되면 `findWalls` 를 부르는 한 줄을 빼면 예전 규칙으로 돌아간다.

### 내보내기

20. 보 요소식 5 를 1 로, 13 을 2 로 적을지.
21. 얇은 셸의 ICOMP 각을 `*PART_COMPOSITE` 로 적을지.
22. op 이 `*INCLUDE_TRANSFORM` 을 정말 따라갈지.

### 플랫폼

23. codex 가 지은 것 — 핫스팟 좌표를 채울지(12-22 결정은 비워 둔다), 새 이름(`attachment-review` · `derived_from.moves` · `human_input` …), 토큰 규칙은 포털 쪽이 먼저다.
24. 이월 판정의 기억 넷 — `docs/02-design/features/carryover-judgment-memory-1221.design.md` 8 절.
25. 밝은 테마를 기본으로 둔 것.
26. 낙하 덱 생성기의 F3 ~ F6 이름은 덱의 x · y 와 반대다. 콘솔이 덱의 축을 함께 적으므로 이름은 두는 쪽을 권한다. 아니면 pyKooCAE 에서 바꾼다.
27. bkit 플러그인을 1.6.1 에서 2.1.41 로 올릴지 — 여러 세션이 함께 쓴다.

### 12-26 저녁에 더한 것

28. **펴지지 않는 기준 메시**(모서리를 둥글린 상자 등) — `simple_bent` 와 `shellmap` 이 지금은 `[WARN]` 과 rc 0 으로 내보내고, 네 모퉁이에 뒤집힌 요소가 남을 수 있다. rc 1 로 거절할지.
29. **지운 절점 세트를 가리키는 카드가 남는 `cnrb2spring`** — 12-26 저녁부터 rc 1 로 멈추고 `pid_refs: warn` 이면 쓴다. 이대로 두는 쪽을 권한다. 아니면 전처럼 알리기만 한다.
30. **변환 옵션을 쌓은 셸**(`*ELEMENT_SHELL_COMPOSITE_SHL4_TO_SHL8`)을 읽을지 — 매뉴얼은 이 짝을 이름으로 허락하지 않는다. LS-DYNA 로 읽히는지 본 뒤 정하는 쪽을 권한다.
