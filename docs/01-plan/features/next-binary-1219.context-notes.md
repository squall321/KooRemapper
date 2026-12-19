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
