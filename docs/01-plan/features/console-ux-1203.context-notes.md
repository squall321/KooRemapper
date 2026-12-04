# DynaForge 콘솔 UX — 맥락 노트

## 1. 사용자 결정(12-03 — 고른 선택지의 설명 문장이 규격이다)
- 범위 「전부(1 ~ 6)」 — 바탕 · 막힌 업무 · 캠페인 작업대 · op 폼 · 나머지 · 관문까지. 다섯 업무와 캠페인을 콘솔만으로 끝낼 수 있게.
- 올리기 「한 판으로 함께」 — 콘솔 UX 까지 끝내고 미완료 전부 묶음과 한 번에 올린다(cae00 이 받는 판이 늦어진다).
- op 폼 「키를 아는 편집기」 — 카탈로그의 키 표로 YAML 편집기에 자동 완성 · 모르는 키 경고 · 값 꼴 검사 · 파일/PID 고르기 · 예제 불러오기. 65 op
  모두에 저절로, 새 키도 따라온다.
- 관문 「자동 시험 + 대응표」 — Playwright 로 다섯 업무를 돌리는 자동 시험을 리포에(올리기 전 필수), MCP 도구 ↔ 화면 대응표 시험으로 새 도구가
  화면 없이 들어오지 못하게.
- 이름 「화면은 DynaForge, CLI 는 KooRemapper」 — 콘솔 머리 · 탭 제목 · 길잡이 · 연산 화면은 DynaForge. 바이너리 · op 설명에서는 KooRemapper
  엔진. PreFit 은 지운다.

## 2. U1 뒤 사용자 결정(12-03)
- 알림 기본 「내 세션 것만」 — 종 단추에서 「보이는 것 모두」 로 바꿀 수 있다.
- 전체 작업 목록 「내 잡 기본 + 공유 보기 거름」 — 기본은 내가 낸 잡, 「공유받은 세션 포함」 거름(세션 목록 scope 와 같은 꼴). U2 에서 짓는다.
- 화면 이름 「이대로」 — 사이드바 오퍼레이션 목록 · MCP / Claude 연결 · 작업 목록 · 길잡이, 호출 꼴 · 설정 꼴 라벨, op 17 한글 설명
  (`shared/lib/operations.ts`). 새 라우트 `/jobs` · `/system/guide` · `…/link` · `/dl/{token}` · `/sessions` 의 q · scope.
- 새 세션은 만든 뒤 「바로 들어간다」.

## 3. U2 막힌 업무(12-03 — 지은 것과 그 자리에서 정한 것)
- 새 REST 셋(MCP 도구 수 그대로) — `GET /jobs` 의 `scope`(mine 기본 · all · shared, 줄마다 `mine`) · `GET /jobs/{id}/logs/chunk`(출력마다
  앞 호출의 next 부터, -1 은 꼬리, 덜 쓴 UTF-8 글자는 다음 조각) · `GET /auto/runs`(낸 사람 · 서비스 계정은 모두, 끝나지 않은 실행은
  status 처럼 사슬을 민 뒤 state).
- 리포트 찾기는 서버가 전체 수를 세지 않아 limit + 1 로 다음 쪽을 안다. 거르기 · 쪽 · 고른 리포트(`sel`)는 주소에 두고, 비교는
  `/reports/compare?ids=`(여덟 개까지 · MCP compare_reports 와 같은 부름).
- 하중경로 케이스 목록은 REST 의 「상세가 없는 케이스를 물으면 상세가 있는 케이스를 offset 부터 싣는다」 를 쓴다 — 케이스 열쇠(런 폴더 ·
  위치 id)에 들 수 없는 「/」 를 묻는다. 백엔드는 그대로다.
- 자동 파이프라인의 subject 는 고른 세션 칸에서 짓고(비면 null) idem_key 는 브라우저가 64 자로 짓는다. 알림의 자동 파이프라인 끝남은
  실행 화면(`/auto?run=`)으로 간다 — 실행 세션이 제출 계정의 것이라 「공유받은 세션 · 리포트 열기」 가 틀렸다.
- 사용자에게 물을 것 셋.
  - 새 화면 이름 — 사이드바 「리포트」 · 화면 「리포트 찾기」 · 「리포트 비교」, 작업 범위 「내 작업 · 공유받은 세션 포함 · 공유받은
    세션만」, 자동 실행 상태 「대기 · 실행 중 · 끝남 · 실패 · 취소됨」 · 판정 「통과 · 불합격 · 판정 없음」, 분석 탭 「원본 블록」.
  - 자동 실행의 리포트는 제출 계정의 비공개 실행 세션에 들어와 낸 사람이 리포트 화면을 열 수 없다(결과 봉투는 보인다 · 화면은 못 연다고
    말한다). 실행 세션 공개 범위나 낸 사람의 읽기를 열지.
  - 결과 봉투 notes — 캠페인을 줬는데 잴 수 있는 기준이 없으면(단위계 없는 리포트) 「판정 기준이 정해지지 않았다(campaign_id 를 주면
    …)」 가 함께 실려 모순으로 읽힌다(`drop.result` 의 judged 판정). 손대지 않았다.


## 4. U6 관문(12-04 — 지은 것과 그 자리에서 정한 것)
- 한 명령 — `KOORM_E2E_DATABASE_URL=<시험 DB> platform/infra/scripts/console-gate.sh`. ① tsc(앱 `tsc -b` · 시험 `tsconfig.test.json`)
  → ② vitest → ③ MCP 도구 ↔ 화면 대응표 → ④ 콘솔 e2e 차례로, 빨가면 거기서 멈춘다. 올리기 전에는 `--release`(대응표 planned 0 을 엄격히).
  시험 DB 가 없으면 실패한다(e2e 는 관문의 한 단계). platform/.env 를 읽지 않는다(`_common.sh` 를 들이지 않는다).
- 자리 — e2e 는 `platform/frontend/e2e/`. 콘솔을 재는 시험이 그 소스 · vitest 설정 옆에 있고, 브라우저 · 임시 API 가 필요해 백엔드 시험
  모음(dev DB 에 바로 붙는 보통 suite)에 섞이면 안 된다. 러너는 시스템 python3(playwright · pytest)이고 백엔드 쪽 일은 백엔드 venv 의
  `e2e/backend_helper.py` 가 한다. 대응표는 `platform/mcp_server/ui_coverage.json` — 도구를 더하는 사람이 server.py · TOOLS.md 옆에서
  본다(TOOLS.md 도 도구마다 한 줄이고 표 시험이 잰다). 대응표 시험은 `platform/backend/tests/test_ui_coverage_map.py` 라 보통 suite 에서 돈다.
- 대응표 — 135 = 화면 77 · 까닭 4 · planned 54(U3 34 · U4 0 · U5 20). 조사 §0 의 「화면 없음 약 52」 와 맞는다. 코드로 다시 본 판정은
  whoami(/account) · get_guide(/guide) · import_session_files(FilePanel 「내 세션으로 가져오기」 — 서버 경로가 아니다) · list_changes(알림)는
  화면, auto_changes 는 까닭(포털이 도는 기계용 커서 피드)이다. U4 몫은 도구 단위로 0 — run_operation 의 note(설정 YAML 날 글)로 남겼다.
  약한 화면은 note 에 적었다(report_case 는 CAD 색칠뿐 · report_compare · list_tasks · task_revisions · ontology_sync_state 는 관리자만) —
  U5 에서 다시 본다. 「준비 중」(ComingSoon) 라우트는 화면으로 세지 않는다(시험이 막는다). 변이 일곱으로 시험이 무는 것을 봤다.
- vitest — 개발 의존만 더했다. vitest 4.1.12 · jsdom 28.1.0 은 node 20 에서 도는 마지막 판이다(vitest 5 · jsdom 29+ 는 node 22).
  @testing-library/react 16.3.3 은 짝 @testing-library/dom 10.4.2 가 있어야 돈다. 시험 파일은 앱 `tsc -b` 에서 빼고 `tsconfig.test.json` 이
  따로 검사한다 — 시험 의존이 없어도 앱 빌드는 그대로다. 작업 트리는 제 node_modules 를 pnpm 으로 받았다(주 체크아웃 node_modules 는
  손대지 않았다 — 합친 뒤 build-frontend.sh 의 pnpm install 이 채운다). 예전 `*.check.ts` 넷은 `src/checks.test.ts` 가 불러 들여 돌린다
  (node 조리법도 그대로). 알림의 커서 셈은 `shared/notify/cursor.ts` 로 뗐다(동작 그대로 — 시험이 잰다).
- e2e 하니스에서 정한 것.
  - 임시 API 는 이 체크아웃 백엔드를 `--lifespan off` · 빈 포트 · 임시 저장소로 띄우고 지은 dist 를 내게 한다(dist 는 매번 vite build — 3초).
    바깥 KOORM_* 는 버리고 런처 · LLM · 허브 · SP 받기 · SSO 비밀은 빈 값으로 덮는다. 자동 파이프라인은 제출 계정 · stcx 설정이 「있는」
    박스로(닿지 않는 주소 `stcx.e2e.invalid` · TEST-NET IP).
  - 잡은 꼬리표 사용자의 queued 로컬 잡만 집는 작은 워커(`backend_helper.py worker`)가 `runner_loop._execute` 로 한 번씩 돌린다. 외부 ·
    후처리 예약은 손대지 않고 시험이 `auto stcx · pp · done` 으로 상태를 바꾼다. queued 로 남는 틈은 제출 직후 한 걸음뿐이다.
  - 사용자는 꼬리표 `e2e_<역할>_<tag>@kooremapper.test` 셋(나 · 같은 그룹 동료 · 다른 그룹 제출 계정). 토큰은 0600 파일로 받아 읽고 지운다.
    끝나면 꼬리표로 지우고 남은 수가 0 인지 잰다(남으면 실패). 멈춘 실행의 찌꺼기는 `backend_helper.py cleanup '*'`.
  - 자료 심기(세션 · 덱 · 캠페인 · 과제/단계)만 REST · DB 로, 화면 동작은 브라우저로만 잰다. 고정 sleep 없이 역할 · 글로 기다린다.
- 울타리 — 시험 DB 를 다른 세션과 나눠 쓰면 남의 열린 트랜잭션이 바뀐 것 목록(/changes)을 막는다(12-04 실측 — 같은 scratch DB 에서
  다른 세션의 pytest 가 idle in transaction 으로 몇 분). 그래서 알림 토스트 단언은 못 보면 서버의 held_back 을 물어 걸렸으면 경고로 남긴다
  (사건은 빠지지 않고 늦게 온다 — 제품 동작이 맞다). 작업 · 자동 실행의 끝남 자체는 작업 이력 · 상태 부르기로 잰다. 알림까지 엄격히
  재려면 조용한 DB 에서 돌린다.
- e2e 가 잡은 결함 — 리포트 찾기의 거르기 칸(FacetSelect)이 FormField 의 id 를 버려 이름표가 칸에 닿지 않았고, 3D 뷰어 「부품 찾기」 칸에
  이름이 없었다(1a7eb58a 고침).
- 사용자에게 물을 것.
  - 올리기 관문에서 알림 울타리 경고를 실패로 볼지(지금은 경고 — 공유 시험 DB 에서는 남의 트랜잭션에 달렸다).
  - report_review · auto_pipeline 은 /data 의 낙하 리포트 표본 둘(백엔드 시험과 같은 자리)에 기댄다 — 없는 박스에서는 건너뛴다. 작은 표본을
    리포에 둘지(생산 쪽 산출이라 허락이 필요하다).

## 5. U6 뒤 사용자 결정(12-04)
- 알림 시험 「관문은 전용 DB 에서 · 실패로」 — 올리기 관문(--release)은 그때마다 새 빈 DB 를 만들어 돌리고(끝나면 지운다), 알림이 안 오면
  실패로 본다. 평소 개발 실행은 지금처럼 공유 DB 에서 경고.
- 리포트 표본 「작게 줄인 표본을 리포에」 — 생성기 리포트를 각도 몇 개만 남겨 줄인 표본(수백 KB)을 e2e/fixtures 에 둔다. 단위계가 실린 것
  (auto_pipeline 판정용) 하나 포함. 관문이 어느 박스에서나 돈다.
