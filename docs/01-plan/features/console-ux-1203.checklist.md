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
- [x] 7 적대적 검토 · 대응표 빈칸 0(또는 까닭) · 다섯 업무 자동 시험 초록(`console-gate.sh --release` — planned 0 을 엄격히) ·
  미완료 전부 묶음과 한 판으로 올림
  - [x] 7a 콘솔 적대 검토(5ead2b01 · 재료 스크래치 rv_console/) — 높음 1(원본 리포트 iframe 토큰) · 중간 4 · 중하 2 · 낮음 묶음. 사용자 결정
    맥락 11 · 12절.
  - [x] 7b 검토 뒤 고침 — 맥락 13절. 사용자 결정 열하나(새 이름 이대로 · sandbox · 지시 -십시오 · 파트 줄 · 주 덱 메타 · 레시피 후보 판 ·
    잇기 적용 · 관리자 실행 · guide.json 합쇼체 · CAD 확인 · 참거짓 세 값)와 결함(B-1 ~ B-10, B-6 코퍼스는 그대로 두고 노트).
    커밋 25(afcef336 … 0e018bd6) · 결함마다 재현 시험(고치기 전 빨강 → 뒤 초록). 관문 평소 · `--release` 초록, 백엔드 전체 · MCP 계약 —
    13절 「시험」.
  - [x] 7c-1 12-05 결정 넷 지음(맥락 15절) — 복사 · 알림 허용(abfeeac2 — 알림은 12-12 에 뺐다 · 7d) · 코퍼스 칸만 읽기(9fb8a719) · 말투 둘(화면 010dff2f 외 · 서버 열한
    묶음 57269784 … 357da5a5 — 백엔드 · MCP 실행 글) · 씨앗 레시피 확인(2e1db147). 그 뒤 결정 Q1(MCP 실행 글)·Q2(시스템 대응표 — 324777c2,
    열째 줄은 Q3 으로 둘로 나눔 — 0e091ede) 같이.
  - [x] 7d 10차(12-12 — 맥락 16절) — main 긴급 판 합침(59d4eb26) · 합침 뒤따름 nginx plat 두 이름(6126de75) · 시험 구멍 T2 · T3(39e5cfb7) ·
    allow-modals 빼기(33d39807) · 클립보드 글(6209331c) · 보안 머리 R3 1단계(267e376e) · 2단계 img-src(4d09f795) · R6 ~ R8(a8ae86cb). 관문 --release 초록 ·
    변이 표 · Report-Only 측정 표(관문 e2e · 실제 리포트 표본 다섯).
    - [x] connect-src 'self' blob: — 10차 forks Q1 결정(12-12)대로 CSP 로 옮김 · Report-Only 머리 뺌 · e2e test_cad_viewer_texture(그림 든 glb).
    - [x] 검토 10차 뒤 고침(T1 · T2 · T3 · D2 · 주석 · T4 노트 — 70580885 … e63d29f9) · 결정 셋 — Q-a 그림 blob 을 그린 뒤 바로 거둠(BlobImg ·
      f7b00c25) · Q-c 틀이 떨어지면 리포트 주소 비움(ba9ddf0d) · Q-b 코드 없음(맥락 16절 운영 확인 거리에 한 줄).
    - [x] 결정 Q2 — 캠페인 지도 둘에 octet-stream 「SVG 내려받기」(사람이 알아볼 파일 이름 · e2e 구면 · 자리 지도).
    - [x] 결정 Q3 — 세 자리(지도 둘 · 단면 비교) 내려받기를 누를 때만 짓고 바로 거두는 단추로(shared/lib/download 정본 · e2e 셋 자리).
    - [x] 콘솔 검토 11차 고침 — D1 BlobImg onError 거둠(11246c8c) · D2 Q-c 경합(c8b8c2e4) · D4 리포트 화면 key(결정 12-14) — e2e 셋.
  - [x] 7c-2 미완료 전부 묶음과 한 판으로 올림(주 세션)

> 2026-12-26 — 빈 칸 2개를 커밋 · 시험 · 다른 리포의 문서와 대조해 닫았다. 줄마다의 근거는 [대조표](../../03-analysis/open-items-1226.analysis.md).
