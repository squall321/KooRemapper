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
