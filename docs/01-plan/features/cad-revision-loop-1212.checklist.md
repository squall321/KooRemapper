# CAD 개정 따라가기 · 설계 반복 체크리스트 — DynaForge 몫 DF-RL1 ~ 8

> 옮길 자리 — 리포 `docs/01-plan/features/cad-revision-loop-1212.checklist.md`. 계획 `plan.md` · 맥락 `context-notes.md` · 답 초안 `answers.md`.

## 0 조사(2026-12-12 · 읽기만)
- [x] 요청서 · 계약 v0.1 · PLAN · 포털 맥락 · 짝 요청서 둘(stepforge · pykoocae) 읽기 — 포털 main 40d6a68a
- [x] 우리 코드 대 보기 — C++(이월 적용 · 계획 리더 · 정본 NodeRefs · IdRefs · rebind · 변형 op 검사 · applyfold · contact modify · 카탈로그 65 op) · 파이썬(세션 · 가져오기 · 잡 · auto_* · 리포트 핫스폿 · 캠페인 핫스폿) · MCP(도구 135 · 표지 · guide.json)
- [x] 실측 — 다시 잇기 거리(예제 remesh PID 4 · 5 · 6) · 묶음 크기(절점 29 B · 요소 101 ~ 114 B) · 요약 글자(643 · 893 · 1,435 · 1,995 · 3,395)
- [x] 초안 여섯 — answers · params · gap · plan · checklist · context-notes(scratch `dfrl/`)

## 1 사용자 결정(answers.md — 정한 차례) — 12-12 여덟 · 12-14 이름 넷 · 12-15 둘 · 12-19 갈림길(결정 기록)
- [x] 1 계획 묶음 받는 자리 · 이름 · 크기 상한
- [x] 6 파생 세션의 꼴(주인 · 과제 칸 · 인클루드 · 초안)
- [x] 2 허용 거리 · 세트 멤버의 뜻
- [x] 7 나눠 쓰는 절점 — follow · tie · 새 길
- [x] 8 요약 상한과 거절 목록
- [x] 3 연결 낱말 · 판정 기억 자리
- [x] 4 일괄 덱 자리 · 짓는 자리(한 C++ op 인가)
- [x] 5 평가 길 · KPI 봉투(pykoocae-53 과 맞춘 뒤)
- [x] 이름 후보 — 지을 때 확인(파생 · 계보 · 일괄 op · 후보 올리기 · 핫스폿 꼴)

## 2 회신 · 계약 v1
- [x] 답 초안을 포털 hwaxportal-71 에 회신(사용자 확인 뒤) — 계약 작은 바로잡음 다섯 함께(§7 mm-t-s 시간 · plan_key 정의 · §9 elem · §9 틀 · 접촉 지목)
- [x] pykoocae-53 — 평가 주인 · 덱 변수 정본(PK-RL2 · PK-RL4) 맞추기
- [x] stepforge-d4 — `role` 낱말 · 기저 꼴(SF-RL9) · plan_key · 계획에 새 칸이 오면 판 3 으로(우리 리더는 모르는 칸을 거절한다)
- [ ] sphere 압축 리포트 `peak_element_id` — KooD3plotReader 쪽(PK-RL3 와 같은 자리)에 청할지 사용자 확인
- [x] 포털이 계약 v1 로 올린 뒤 꼴 다시 대 보기

## 3 P1 짓기(지금 판을 올린 뒤) — 12차 물결(PY · RB 갈래)에서 지음 · 검토 · 착지는 6 절
- [x] (a) 이관 0035 `derived_from` · 파생 REST · MCP 둘 · 계보 읽기 · 묶음 스트림 보관 · 같은 열쇠 같은 세션 — K1(C++ 변경 없음 — 바로 시작 가능)
- [x] (a') 원천 줄 `links.derived_from` · `ready.draft` — 포털 자동 파이프라인 계약 v1.2 확인 뒤
- [x] (b) C++ `rebind` · `shared_nodes` 옵션 · 보고 칸 · 최소 야코비안 비 — K2 · 변이 · 적대적 검토(다음 바이너리 판 합친 뒤)
- [x] (c) 파생 요약 · 거절 쪽 보기 — K5 실측 글자 수
- [x] (d) 레시피 덱 반쪽 산출 · 연결 알아보기
- [ ] (e) 쓰는 자리 — 새 파트(접촉 · 재질 · 섹션 · 연결) · 다시 지은 파트의 연결 — K3 — 접촉은 지음(12-22 가지 `new-part-contacts-1222` — 옵션 `new_part_contacts` · 설계 `docs/02-design/features/new-part-contacts-1221.design.md`) · 재질과 섹션은 StepForge 가 조각에 물려준다 · **남은 것** 연결(점용접 · CNRB · 볼트 · 강체 묶음 — 지금은 목록만)과 접촉 밖의 카드(초기 속도 · 강체 벽 · 감쇠 — 지금은 말만). 다시 지은 파트의 세트 · 구속은 rebind: geometric 이 잇는다
- [ ] (f) 판정 기억 표(재결속 · 연결 — P1 끝 또는 P2, 사용자 확인) — 12차 물결에 짓지 않음(남은 것) · 설계 `docs/02-design/features/carryover-judgment-memory-1221.design.md`(12-21 — 이름 확인 대기)
- [x] 콘솔 「개정 따라가기」 패널 · Playwright 확인
- [x] guide.json 대표 업무 「개정 따라가기」 · 도구 수 글자 셋(system_capabilities · smoke.py · tools/regress)
- [x] 매뉴얼 §52 · 도움말 · 카탈로그 · MCP 설명을 같은 커밋에서 쓸기(메모리 feedback-flip-premise-sweep — 「거절」 이 기본에서 옵트인으로 갈리는 문장)

## 4 P2 짓기 — 12차 물결(VA · PY 갈래)에서 지음
- [x] 일괄 op(기저 · 덱 변수) — 셸 두께 · 질량 · 접촉 ID · 제목 지목 · applyfold 군 밖 나눔 검사 — K4
- [x] 플랫폼 `variants/` · 후보를 세션으로 올리기 · 변수 후보 읽기
- [x] `auto_result` 에 `kpis` 객체(또는 answers 5 결과대로)
- [x] 콘솔 「설계 반복」 화면 · guide.json 「설계 반복」

## 5 P3 짓기 — 12차 물결(PY — report_hotspots view="contract")에서 지음
- [x] 핫스폿 계약 꼴 보기 — 덱 틀 자리 · 요소 없음 표시 · quantity 낱말(PK-RL3 와 같이)

## 6 올리기 · 착지 — 12-20 main aa96ca8f · Drive dist-20261220-084309Z · 바이너리 a1da83c5 · 0035 · MCP 140 · 포털 · StepForge 알림
- [x] C++ 전체 회귀 · 백엔드 pytest · MCP 계약 시험 · 플랫폼 스모크(allops · deckops) · 콘솔 tsc
- [x] main · Drive · cae00 장부 · 운영 회차
- [x] 착지 값 회신(커밋 · Drive · 이관 · 바이너리 sha · 도구 수 · K5 글자 수 · K2 거리 분포)
- [x] StepForge · 포털에 착지 알림

> 2026-12-26 — 빈 칸 4개를 커밋 · 시험 · 다른 리포의 문서와 대조해 닫았다. 줄마다의 근거는 [대조표](../../03-analysis/open-items-1226.analysis.md).
