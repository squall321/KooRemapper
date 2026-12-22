# 다음 바이너리 판(12-19) — 맥락 노트

## 1. 왜 이 판인가
- 12-14 큰 판 올리기 뒤 pyKooCAE 가 운영 시험 목록 K23 「TET4→TET10 변환으로 생긴 절점의 초기 속도」 를 전했다. 재 보니 새 절점을 낳는 op 일곱 모두
  새 절점을 세트 · 초기 속도 · SPC 에서 빠뜨렸다(계획 §1 표) — 고정 면의 중간절점이 풀리고, 덱에 적은 낙하 속도가 새 절점에 없다.
- 그 전까지 pyKooCAE 는 변환을 KMM DROP 앞에 두면 DROP 이 AllNodes 를 새로 지어 덮는다(그쪽 v144 는 448b2dbc 그대로).
- U4 · 펼치지 않은 인클루드 *NODE 는 12-14 마지막 검토(U4 · D2)에서 다음 물결로 미룬 것이다.

## 2. 정한 것(결정 밖 — 주 세션)
- 통합 가지 `integrate-1219` 는 main `f966868e` 에서 · SP 를 d8c1004 로(키트 · coreapi diff 0 — 받는 쪽 그대로). StepForge 는 083d498(D-723 — C + D 에도 안 올림)이라
  이 물결 착지 때 알린다(두 앱 같은 커밋 규칙 — 먼저 올리고 알리는 앞선 꼴과 같다).
- K23 의 「잰 일곱」 밖 op(disconnect · tetremesh · meshfix · offset · restack · mefem …)은 갈래가 재어 보고하고, 범위에 넣을지는 사용자에게 묻는다.

## 3. 12-19 결정 요약(원문은 scratch 결정 기록 — 고른 문장 전체가 규격)
- K23 — 부모 절점 규칙(모서리 두 끝 · 면 · 요소 꼭짓점이 모두 든 목록 세트 · IV 는 부모 안 자리 가중 보간 · SPC 는 함께 막은 자유도 · *LOAD_NODE_SET 세트 · GENERATE ·
  그 밖 절점 줄 카드 · 인클루드 안 세트는 그대로 + [WARN]). disconnect 사본은 원 절점 하나를 부모로(A1) · restack 층 절점은 기둥 두 끝(A2) · 새 형상(offset · replace ·
  cnrb2solid · cclip · tetremesh)은 넣지 않고 경고(A4) · fillet _TET4TOTET10 경고(A5) · boundary · rbe2 는 2차 면 중간절점도(D1).
- 기존 결함도 이번 판에 — 겉면 열쇠(맞닿은 사면체 삼각 면) · disconnect 면 열쇠 정본(F1 (나) — 접힌 모서리만 나눈 두 파트는 이제 rc 1) · RD C1 ~ C4(disconnect · offset ·
  wrap 관문 · tetremesh 인클루드 절점 rc 1 · stackwrap 글 · hfdamp 정직한 읽기).
- min_ratio(follow 이웃 · deck_variants 후보 둘 다) — 0.2 문턱 · 잡음 모서리(1e-9) 건넘 · 처음부터 납작한 요소(L³ · L² × 1e-9)는 셈 밖에서 빼고 수만(보고 칸 `flat`) ·
  꼴 모름만 거절 · 셸은 꼭짓점 외적 · 강체 셸은 넓이 법선이 같은 쪽일 때만 1. 정본은 `rebind::elementMinRatio` 하나(통합 때 VA 사본을 걷음).
- 알릴 것(착지 때) — StepForge 와 셈이 갈리는 자리(잡음 모서리 · 처음부터 납작 · 쐐기 열두 꼴 · 셸 꼭짓점 넷 · 강체 셸 1) · 포털(§6 `flat` 칸 · rebind_tol 배수) ·
  pyKooCAE(K23 · io_draft · 다시 굽기).

## 4. 12-20 검토 뒤 결정 · 착지
- 검토 셋(K23 전체 · C++ 끝 고침 · PY 끝 고침) 뒤 결정 — 경고 카드 표 넓힘(보간 구속 ITYP 1 세트는 두고 경고 · 온도 카드는 경고만) · 얇은 파트 겉면 밖 새 절점은 넣되
  경고(덩어리 세트 — 안쪽 꼭짓점이 있는 파트의 모든 꼭짓점을 품은 세트 — 는 뺌) · czm 삼각 접착 요소 표준 꼴 · 납작 · 강체 잣대에 덱 반올림(max(1e-9·L, 1e-7·(|X|+L)))
  · 강체 셸은 넓이도 같아야 · 처음부터 납작한 요소의 큰 뒤집힘은 거절 · follow 이웃 2차 중간절점 1/4 ~ 3/4 · hfdamp 층 재질 블록만이면 rc 1(말뭉치 일곱 — 사용자 확인) ·
  파생 걸음은 시스템이 건 펼침 잡(flatten_job_id)만 · 계보 읽기 표지는 _READ + 부작용 설명.
- 착지 — main aa96ca8f(코드 dd25f978) · Drive dist-20261220-084309Z · 바이너리 a1da83c5 · 0035 · MCP 140 · SP f018493(키트 2026-12-19) · cae00 §1-26 · 알림 넷(포털 · StepForge ·
  pyKooCAE · SmartTwinMCP). dev DB 비밀번호 갈음(값은 찍지 않음). 플랫폼 op 전수 스모크가 기저 머리의 짝 파일을 안 올려 deck_variants 가 basis_read 로 거절되던 것은
  스모크 쪽 고침(dd25f978 — 바이너리 거절은 정직).
- 남은 것 — K23 G1(넓힌 경고 표를 noderefs::find 에도 — 따로 말뭉치 대조) · RB-F2(6 자리 고정 소수 덱 잣대 — 알림만) · DF-RL 판정 기억 표 · StepForge SP 맞춤 · 포털 linked_cad 권한 대조 답.

## 5. 13차 끝 고침 둘(12-22)
- **B1 disconnect 뒤에 이어 도는 단계** — 사용자가 고른 문장 「파일을 쓰지 않고 「assemble 을 둘로 나눠 돌리라」 고 안내한다. offset · restack 뒤에 이어 돌릴 때
  이미 쓰는 규칙과 같다.」. 까닭은 disconnect mefem · czm(과 full 의 `_ORTHO` · `_DOF`)이 나눈 요소의 새 연결이 `modifiedElementNodes_` 쪽에만 있고 뒤 op 은
  `baseMesh_` 를 읽는 것이다. 판정은 `ModelAssembler::splitChainRefused` 하나(assemble 의 실행 고리가 op 마다 한 번 부른다) — 나눈 요소는 `splitBy_` 에 적는다.
  - 셈 — 덱 아홉 꼴 × 나누기 둘 × 뒤 op 여든 꼴 5372 칸을 두 걸음과 대조했다. 옛 판은 1388 칸이 종료 코드 0 으로 달랐고(또는 두 걸음은 종료 코드 1), 새 판은 0 이다.
  - 대상에 나눈 요소가 있으면 그 op 이 실제로 닿지 않는 자리라도 멈춘다(F2-2 와 같은 규칙). 결과가 같은 op(split · formstrain · iga · update · matswap …)은
    그대로 둔다. replace · restack · merge · disconnect 는 이웃의 연결로 지울 절점을 정하므로 mefem 뒤에는 맞닿은 파트까지 본다.
  - 같은 자리에서 `_ORTHO` full 을 파트마다 이어 돌 때 남던 고아 절점(두 파트 덱 16 개)도 고쳤다 — 둘째 파트부터 앞 파트가 나눈 연결로 센다.
- **B3 implicit · modal · explicit 이 지우는 이완 곡선(SIDR 1)** — 사용자가 고른 문장 「가리키는 카드가 있으면 곡선을 남기고 카드와 곡선 번호를 경고 한 줄로 말한다.
  쓰이지 않는 곡선은 지금처럼 지운다.」. 지우기는 `src/commands/dr_curves.cpp` 하나로 모았다(예전 `kw_removeDrCurves`).
  - 표 — 곡선 번호 칸을 아는 정본 표(절점의 `noderefs` 같은 것)는 리포에 없었다. 곡선 칸을 아는 것은 battery 번호 옮기기의 걸음(`BatteryIdShift`)과 접촉 정본
    (`ct_parseContacts`)뿐이라, 새 표를 세우지 않고 그 걸음에 읽기 전용 입구 `bat::curveCells` 를 내고 곡선을 가리키는 하중 · 경계 · 출력 카드를 더했다.
    번호 옮기기는 더한 줄을 보지 않는다(모르는 카드는 예전처럼 거절).
  - 한 다리 건넌 참조 — `*DEFINE_TABLE` 이 차례로 무는 곡선(하나를 지우면 표가 그다음 곡선을 문다) · `_2D` · `_3D` 점 카드 · `_CURVE_DUPLICATE` · 남는 곡선 함수의 LCn.
  - 표가 모르는 카드 — 곡선은 지우고, 같은 수가 그 카드에 있으면 경고 한 줄(남기는 쪽을 고르지 않은 까닭 — SIDR 1 곡선이 있으면 이완 단계가 돌고(Vol_I
    `*CONTROL_DYNAMIC_RELAXATION` Remark 3), 작은 곡선 번호는 아무 카드의 깃발과도 같다). 못 읽은 인클루드도 한 줄.
  - 말뭉치 894 덱 가운데 SIDR 1 곡선이 있는 것은 하나(battery 덱의 이완 압력 9001)이고, `*LOAD_SEGMENT_SET` 이 가리켜 이제 남는다(옛 판은 지웠다).
