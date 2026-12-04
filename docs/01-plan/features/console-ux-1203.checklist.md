# DynaForge 콘솔 UX 체크리스트

계획 `console-ux-1203.plan.md` · 맥락 `console-ux-1203.context-notes.md`.

- [x] 0 조사(대응 · 업무 다섯 · op 폼 · 바탕) · 사용자 결정 다섯
- [x] 1 U1 바탕(라우트 · 사이드바 · 이름 먼저)
- [x] 2 U6 관문 틀(Playwright 하니스 · 대응표 데이터 + 시험) — 맥락 4절. 한 명령
  `KOORM_E2E_DATABASE_URL=<시험 DB> platform/infra/scripts/console-gate.sh` — ① tsc(앱 · 시험) ② vitest ③ 대응표
  (`platform/mcp_server/ui_coverage.json` · `platform/backend/tests/test_ui_coverage_map.py`) ④ e2e(`platform/frontend/e2e`).
  U3 ~ U5 는 저마다 대응표의 planned 를 ui 로 바꾸고 e2e 를 더한다(캠페인은 `e2e/test_campaigns.py` 자리).
- [x] 3 U2 막힌 업무(리포트 찾기 · 리포트 화면 · 자동 · 잡 흐름) — 맥락 3절 · 캡처 `.playwright-mcp/ux1203/u2-*`
- [x] 4 U3 캠페인 작업대(읽기 → 쓰기) — 맥락 6절 · 캡처 `.playwright-mcp/ux1203/u3-*`. 앞서 관문 뒤따름 둘(§5 — `--release` 일회 DB ·
  알림 엄격, 줄인 표본 `e2e/fixtures`). `/campaigns` · `/campaigns/:id`(탭 일곱) · 리포트 「캠페인 런」 칸 · 「K 한 번에」 의 캠페인 · 런 열쇠 ·
  REST `GET /campaigns/{id}/settings`. 대응표 planned 54 → 20(U5 20) · e2e 9(`test_campaigns.py`) · vitest 42.
- [x] 5 U4 op 폼(키를 아는 편집기) — 맥락 8절 · 캡처 `.playwright-mcp/ux1203/u4-*`. 앞서 무리 이름 all 거절(7절 끝 결정 · 0fdb0293).
  `modules/opeditor`(키 표 나무 · YAML 진단 · 고르기 · CodeMirror 6 편집기 지연 로드 · 실행 폼 한 벌) · REST `POST /operations/{op}/validate` ·
  오퍼레이션 목록 「이 세션에서 돌리기」(`/sessions/:id?op=…&example=1`). 예제 65 관문 오류 0(경고 24 — 모두 키 표 모자람) · vitest 55 ·
  e2e 10(`test_op_editor.py`) · 대응표 run_operation note.
- [x] 6 U5 나머지 — 맥락 10절 · 캡처 `.playwright-mcp/ux1203/u5-*`. 앞서 9절 결정 둘(ALL 대소문자 없이 · 말투 모두 합쇼체). 레시피
  `/recipes` · `/recipes/:name` · 코퍼스 `/corpus` · 해석 온톨로지 찾기 `/reports/cae` · 온톨로지 「과제 잇기」 탭 · 시스템 후처리 판 · 관측
  이미지 · 받기 상태 비관리자 · 리포트 쓰기 칸 · CAD/렌더 붙이기 · 파트 제목 바꾸기. REST `GET /recipes/{name}/runs` · 상세 mine. 대응표
  planned 20 → 0 · e2e 10 → 15 · vitest 55 → 58(말투 시험 `src/tone.test.ts`).
- [ ] 7 적대적 검토 · 대응표 빈칸 0(또는 까닭) · 다섯 업무 자동 시험 초록(`console-gate.sh --release` — planned 0 을 엄격히) ·
  미완료 전부 묶음과 한 판으로 올림
