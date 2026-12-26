# 다음 바이너리 판 거리(12-22 정리)

**착수 12-23.** 나아간 것은 `next-binary-1223.checklist.md`, 정한 것과 까닭은 `next-binary-1223.context-notes.md` 에 있다. 솔버 내보내기(`solver-export-1222.plan.md`)와 한 판으로 올린다(사용자 결정 12-23).

12-22 판을 지으며 찾았지만 넣지 않은 것이다. 사용자 결정(12-22) 「고친 자리만 다시 재고 올린다 … 새로 나오는 예전 결함은 다음 판 목록에 넣는다.」
「읽음」 은 코드로만 본 것이다. 나머지는 갈래와 검토의 보고를 옮긴 것이라 착수할 때 다시 잰다. 착수할 때 범위를 다시 정하고 체크리스트와 맥락 노트를 세운다.

## 1. 말없이 틀린 덱이 나가는 것(먼저)

- [x] `*END` 가 없는 덱을 `assemble` 에 넣으면 새로 넣을 카드가 말없이 빠진다(rc 0). 93 변형 가운데 26 이 달랐다. 쓰기 한 곳을 고쳤고 단독 op 66 은 이미 같았다.
- [x] `merge` 가 사면체 파트에서 음수 부피 요소를 rc 0 으로 낸다(StepForge 덱에서 443 개). 사면체 · 피라미드 · 누운 쐐기 · 셸에는 마주 보는 두 면이 없어 합칠 수 없다 — rc 1 로 막는다. 반 칸 넘게 기운 기둥이 꼬이던 것도 고쳤다.
- [x] 단독 `merge` 의 `pids` 에 든 두께 셸 파트를 말없이 뺀다. assemble 처럼 합친다.
- [x] `refine` 뒤에 솔리드 겉면에 붙은 셸이 떨어진다. 가지 `refine-split-1222` 의 몫이다.
- [x] `ale` 에서 FSI 파트와 ALE 파트가 겹쳐도 rc 0 이다. 겹치면 rc 1 이고, `ale_parts` 에 두 번 적은 파트도 같다.
- [x] `strip` 으로 `ELEMENT` 를 지운 뒤 `refine` 을 걸면 지운 요소가 셈에 남는다. 뒤 op 전부가 같았다 — strip 이 남은 카드를 다시 읽는다. 3132 변형에서 두 걸음과 다른 것이 새 번호뿐이다.
- [x] `*CONSTRAINED_NODAL_RIGID_BODY_SPC` 의 CMO 를 실수(2.0)로 적으면 SPC 절점을 놓친다. 절점 표의 갈래 칸(CMO · DOF · IOP · IRCS …)을 한 함수로 읽는다. `restack` 이 DOF 9.0 · -9 의 Card 1 만 빼던 것도 함께 고쳤다.
- [x] `*SET_SEGMENT_GENERAL` 의 SEG 줄을 `info --strict` 와 `meshfix` 가 읽지 않는다. 정본 표에 넣어 절점을 지우는 op 과 이월 적용도 함께 본다(DSEG 줄도).
- [x] `*INCLUDE` 끝에 `+` 가 붙은 꼴. 띄어 쓴 `*INCLUDE -` 는 `cleanup-nodes` 가 쓰이는 절점을 지웠고(rc 0) `info --strict` 가 거꾸로 답했다. 붙여 쓴 꼴은 따라가지 않았다. 읽는 op 은 그 폭으로 읽고, 한 파일로 펼쳐 쓰는 길은 폭 까닭으로 거절한다. 이름 줄의 ` +` 이음은 이미 맞았다.

## 2. 동적 이완

- [x] `implicit` · `modal` · `explicit` 이 켜진 이완 카드(IDRFLG 1 · -1 · 3 · 5 · 6)를 지울 때 로그 한 줄뿐이다. 경고로 올리거나 남기는 선택지를 줄지 사용자에게 묻는다.
- [x] 이완 카드를 지운 뒤 SIDR 2 곡선이 남으면 이완 단계가 도는데 경고가 없다(읽음).
- [x] `implicit` · `modal` 은 인클루드 안의 이완 카드를 보지 않는다. `explicit` 은 본다(읽음).
- [x] `assemble` 의 `dynamic_relaxation: true` 가 IDRFLG 0 을 쓴다. 매뉴얼에서 0 은 「돌지 않음」 이다(읽음 — 솔버로 재지 않음).

## 3. 파트 지정과 설정 칸

- [x] 단독 op 의 `target_pid` 는 모르는 칸 경고에 그친다. `pid` · `pids` 별칭은 말없이 버려진다.
- [x] `map --target-pids x` 처럼 수가 아닌 값.
- [x] `load` 의 `select: tied` 가 상대 쪽 면에도 하중을 건다. 뜻을 사용자에게 묻는다.
- [x] 10 절점 사면체가 든 덱에서 `replace` 의 안내 글이 자세하지 않다.

## 4. 나머지

- [x] `refine` 의 쐐기 · 피라미드 쪼개기 — 가지 `refine-split-1222` 에 지어 두었다. 적대적 검토 뒤 넣는다.
- [x] `KFileReader` 의 임시 파일이 공용 임시 폴더에 0644 로 생기고 이름에 프로세스 번호가 없다(읽음 — 12-22 판에서 `cad_solid_merge` 의 같은 꼴은 고쳤다).
- [x] `restack` 의 ITYP 0 보간 구속 · `matdb` 의 겹친 제목 · `*END` 뒤 줄의 `--strict` · 초기 속도 물려받기(새 파트) · 굽은 셸의 `modelmeta`.
- [ ] 이월 판정 기억 표(`docs/02-design/features/carryover-judgment-memory-1221.design.md` — 정할 것 넷).
- [x] `KooRemapper_Guide.txt` 의 `map` 쓰는 법이 옛 꼴이다.

솔버 내보내기(Abaqus · ANSYS · Gmsh · OpenRadioss)는 제 가지에서 따로 간다 — `solver-export-1222.plan.md`.

> 2026-12-26 — 빈 칸 13개를 커밋 · 시험 · 다른 리포의 문서와 대조해 닫았다. 줄마다의 근거는 [대조표](../../03-analysis/open-items-1226.analysis.md).
