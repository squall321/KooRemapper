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

## 6. U3 캠페인 작업대(12-04 — 지은 것과 그 자리에서 정한 것)
- 관문 뒤따름 둘(§5 결정).
  - `console-gate.sh --release` 의 ④ 는 `e2e/fresh_db.py` 를 거친다 — KOORM_E2E_DATABASE_URL 의 서버 · 계정으로 `koorm_e2e_<UTC 시각>_<난수
    4자>` 를 만들고 이 체크아웃의 alembic upgrade head(빈 DB 에서 0033 까지 그대로 오른다 · 약 45 초) → e2e → `DROP DATABASE … WITH
    (FORCE)`(성공 · 실패 · Ctrl-C · SIGTERM 모두, 지우는 이름은 꼴을 한 번 더 본다). 주소 · 비밀은 찍지 않고 오류 글에서도 가린다.
    `KOORM_E2E_STRICT_NOTIFY=1` 이면 알림 울타리도 실패다. 평소 실행은 그대로 공유 DB 에서 경고(이번 평소 실행에서도 남의 트랜잭션으로 경고 둘이
    났다).
  - 관문은 빨가면 멈추므로 planned 가 남은 지금 `--release` 는 ③ 만 빨갛다(U5 20 — 그것 하나). ④ 를 같은 명령으로 따로 돌려 일회 DB · 알림
    엄격에서 e2e 9 통과를 봤다.
  - 줄인 표본은 `e2e/fixtures/make_report_fixtures.py` — `REPORT_DATA` 만 고치고 보기 코드(HTML 틀)는 그대로, 각도는 Test_001 3/26(가장 큰 파트
    응력 · 첫 · 끝) · hotspot 1/1(원래 하나), 시계열은 3 칸마다 + 끝 칸. 피크 스칼라 · unit_system · 핫스팟 · device_mesh · energy_flows 는
    그대로라 파서 요약의 최악 응력이 원본과 같다(1046.24 · 315.38). 크기 473 KB · 733 KB — hotspot 은 보기 코드가 350 KB 라 반이다. 표본이
    없으면 /data 원본.
- 새 REST 하나 — `GET /campaigns/{id}/settings`(일곱 구역의 지금 값 · PATCH …/settings 가 받는 꼴 그대로). 쌍 규칙 · 이동값 · 자리
  원본(footprint · 자리 지표)을 읽을 곳이 없었다. MCP 도구는 더하지 않았다(대응표 수 그대로).
- 화면에서 정한 것.
  - 탭은 주소 `?tab=`, 탭마다 제 칸(분석 view · metric · groups · axis · inv · kej · gen · aoff, 비교 b · map · cmetric · match · old · new,
    묶음 bundle · v, 반입 state · offset, 건강 all · hoff). 탭을 바꾸면 그 탭 칸만 남긴다.
  - 구역 PUT 다섯(무리 · 기준값 · 자리 · 쌍 규칙 · 이동값)의 MCP 도구는 설정 탭의 한 폼(PATCH …/settings — 같은 검사 · 저장 꼴)으로 잇고 대응표
    note 에 적었다. 건강 문턱 · 필수 추출은 건강 탭에 구역 PUT 도 따로 둔다(그 자리에서 고친다).
  - 설정 폼은 바뀐 구역만 보낸다 · 구역마다 검사 · 서버 422 는 loc 머리나 글의 열쇠말로 구역에 단다. 쌍 규칙 · 이동값은 지우는 길이 없다(PATCH
    의 null 은 「그대로」 · 쌍 규칙은 지표 하나 이상) — 폼이 그렇게 말하고 막는다.
  - 기준값 · 쌍 규칙의 무리 「all」 은 무리를 정하지 않았을 때만 받는다 — 서버 PATCH 는 받지만 무리를 정한 캠페인에서는 여유가 「모르는 무리」,
    자동 판정이 그 기준을 「못 잼(unknown)」 으로 둔다(확인 중에 찾았다 · 백엔드는 그대로). → 7절 결정으로 고침(e7bfdb69 — all 은 늘
    모든 파트 · 푸는 자리 angles.resolve_group 하나 · 폼의 막기를 풂).
  - 그림은 svg 만 — `<img src>` 는 토큰을 못 실어 blob 주소로 받고, 실패 봉투(blob 안 JSON)는 풀어 실패 상자에. png · json 격자는 그리지 않는다.
  - 반입은 두 길 — 세션 「K 한 번에」 의 캠페인 · 런 열쇠(기다리는 런 제안), 캠페인 반입 탭의 런 하나 반입(세션을 안 고르면 「<캠페인> 반입」 새
    세션). 같은 런에 다른 내용은 서버 409 글 그대로 보이고 적재 상태에 거절 까닭이 남는다.
  - 리포트 화면 · 세션 리포트 펼침의 「캠페인 런」 칸은 캠페인 밖 리포트면 그리지 않는다.
  - 길잡이의 캠페인 차례는 guide.json 밖(콘솔 몫) — MCP get_guide 의 대표 업무 다섯은 그대로다.
  - 화면 확인은 Vite 대신 임시 API 가 지은 dist 를 냈다 — 이 박스의 inotify 감시 수가 다 차 vite dev 가 ENOSPC 로 죽었다.
- 시험 — 관문(평소) 초록(tsc · vitest 42 · 대응표 4 + planned 20 xfail · e2e 9), `--release` 는 ③ planned 20 만 빨강, 일회 DB e2e 9 통과.
  백엔드 전체 1362 통과 · 6 실패 — test_supervisor_log 넷(작업 트리 환경)과 test_postprocess_return 의 dev_rev 매개 둘(task_unresolved
  「DEMO」 — 공유 scratch DB 의 허브 과제 탓으로 보인다 · 돌릴 때마다 다른 매개가 빨갛고 U3 앞 커밋 9a1dddd7 에서도 같다).
- 사용자에게 물을 것.
  - 새 화면 이름 — 사이드바 그대로 「캠페인」, 화면 「캠페인」 · 탭 「개요 · 반입 · 건강 · 분석 · 비교 · 설정 · 묶음」, 분석 보기 「각도 표 ·
    통계 · 봉우리 · 여유 · 구면 지도 · 부분충격 자리 · 핫스팟 자리」, 설정 구역 「건강 문턱 · 필수 추출 · 부품 무리 · 기준값 · 부분충격 자리 ·
    설정 쌍 규칙 · 틀 이동값」, 런 상태 「기다림 · 받음 · 건너뜀 · 거절」, 판정 「유효 · 주의 · 무효」, 삭제 허가 「삭제 허가 · 보류 · 이미
    지움」, 크기 「상 · 중 · 하」, 설정 쌍 판정 「통과 · 재실행 필요 · 쌍 없음」, 단추 「설정 저장(한 번에)」 · 「런 목록 올리기」 · 「묶음
    짓기」, 리포트 칸 「캠페인 런」, 반입 칸 「캠페인」 · 「런 열쇠」, 대시보드 「최근 캠페인」, 길잡이 「캠페인 작업대 — 여러 런을 묶어 판정」.
  - hotspot 표본 733 KB — 보기 코드를 떼면 약 380 KB 지만 「원본 리포트 보기」 가 빈 화면이 된다. 이대로 둘지.
  - 무리를 정한 캠페인의 기준 「all」 — 지금처럼 막을지, 백엔드가 「모든 파트」 로 읽게 할지.

## 7. U3 뒤 사용자 결정(12-04)
- 새 이름 「이대로」 — 6절 「사용자에게 물을 것」 의 이름을 모두 그대로 쓴다(캠페인 · 탭 일곱 · 분석 보기 · 설정 구역 · 런 상태 · 판정 · 삭제 허가 ·
  크기 · 설정 쌍 판정 · 단추 · 리포트 칸 · 반입 칸 · 대시보드 · 길잡이).
- 표본 크기 「그대로 733 KB」 — 원본 보기까지 시험할 수 있다(리포에 두 파일 합 1.2 MB).
- 무리 「all」 「all 은 모든 파트」 — 백엔드에서 all 을 늘 「모든 파트」 로 푼다(무리를 정해도). 여유 표 · 자동 판정 · 설정 화면이 같은 뜻을
  따른다. 설정 폼의 막기를 푼다.
- 무리 이름 「all 은 무리 이름으로 못 쓴다」 — 부품 무리 만들기 · 고치기가 키 all(대소문자 무관)을 422 로 거절한다. all 은 늘 모든 파트
  하나의 뜻(dev DB 의 부품 무리는 0 — 12-04 읽기 전용으로 잼).

## 8. U4 op 편집기(12-04 — 지은 것과 그 자리에서 정한 것)
- 앞서 7절 끝 결정(무리 이름 all 거절)을 따로 지었다(0fdb0293) — PUT · 설정 한 번에 PATCH 가 함께 쓰는 `_groups_items` 에서 all(대소문자
  무관)을 422, `angles.resolve_group` 은 all 이면 먼저 모든 파트(정한 무리 all 이 이기던 갈래를 지웠다). 폼 · MCP 글 같이. 기준값 · 쌍 규칙의
  키 「ALL」(대문자)은 지금처럼 모르는 무리다(무리 이름으로 못 쓰니 겹치지 않는다 — 풀어 줄지는 정하지 않았다).
- 부품 — CodeMirror 6(state · view · commands · language · lang-yaml · autocomplete · lint, 모두 ^6). 까닭 — 키보드 고르기 · 접근성(목록
  aria · contenteditable 에 aria-labelledby) · 진단 · 지연 로드가 되고 가볍다. Monaco 는 몇 MB 에 워커까지라 뺐다. 크기 — 편집기 조각
  `KeyYamlEditor-*.js` 395 KB(gzip 131 KB)는 실행 폼에서 YAML 문서를 그릴 때만 받는다. 첫 화면 묶음은 1421.7 → 1436.8 KB(gzip 396.2 →
  401.6 KB — 폼 · 키 표 셈). 문법 색은 넣지 않았다(어두운 바탕 대비). pnpm-lock 같이 · 깨끗한 복사본에서 build-frontend.sh 차례(pnpm
  install → pnpm build → 포탈 vite build) 그대로 지어짐을 봤다(node 20).
- 검사 출처 — 브라우저의 힌트(고르기 · 경고)는 카탈로그(`params` · `keys`)에서만 짓는다(`opeditor/schema.ts` 한 자리). 막는 것은 둘 —
  YAML 로 읽히지 않는 문서(보낼 인자가 없다 · 설정 뿌리가 묶음이 아님 · 같은 키 둘)와 서버 검사 오류(`POST /operations/{op}/validate` —
  잡 생성의 `catalog.validate_args` 그대로, 400ms 쉰 뒤 미리 부른다 · MCP 도구 수 그대로). 모르는 키 · 꼴 의심 · 허용값 밖 · pattern ·
  세션에 없는 파일 · 제어 문자는 경고뿐이다(e2e 가 모르는 키 frction 을 낸 채 잡이 성공하는 것을 잰다).
- 키 표 읽기에서 정한 것.
  - 모르는 키 글은 바이너리 D12 와 같다 — 「모르는 키 X (비슷한 키: Y)」 · 대소문자 무시 다메라우-레벤슈타인 · 길이별 한도(4 이하 1 · 8 이하 2 ·
    그 위 3) · 같은 거리면 표의 앞 차례(YamlUnknownKey.h 를 옮겼다). cpp-int-1203 바이너리로 같은 설정을 돌려 `[WARN] [boundary] 모르는 키
    frction` 과 글이 같음을 봤다. 정한 자식이 없는 묶음(cclip clips[].material — 「same shape as …」)은 열린 자리라 말하지 않는다.
  - 'X[]' 의 정의는 X 에 따로 정의가 없으면 목록 자체(contacts[] · restack layers[]), 있으면 항목(load loads[].curve[]). 섞인 꼴
    (string|integer 등)은 모두 받고, int 는 integer 로 읽되 고쳐 읽었다고 남긴다(assemble · restack 넷 — 시험이 센다), 모르는 꼴 이름은 꼴을
    재지 않는다. 아래 키를 적은 자리는 묶음 꼴도 받는다(tetremesh iterate — 표는 boolean 인데 iterate.* 를 적었다).
  - 빠진 필수 키는 문서 안에서 말하지 않는다 — 표의 required 는 낱 꼴을 적은 것이라 operations[] 꼴 · 항목 꼴마다 다르다(예제 열일곱 줄이
    거짓 경고였다). 고르기 목록이 필수를 앞에 보이고 이름표에 * · 빠지면 서버 검사가 말한다.
  - 파일 고르기 — 꼴 file(출력 이름 아님)이면 세션 파일, 키 표가 string 으로 적은 입력 파일 이름(model 아홉 op 등)도 고르기 목록에는 낸다.
    「세션에 없는 파일」 경고는 꼴 file 만. 파트 고르기 — pid · pids · target_pid · source_pid · fsi_pids · 정수 꼴 part(새 번호를 짓는
    output_pid · new_pid · pid_start 는 뺀다), 덱은 고른 model · base_model 파일, 없으면 세션의 모든 덱(파일의 modelmeta 파트 — 새 REST 없음).
  - 값 고르기는 Ctrl+Space(또는 키를 고른 뒤 이어서)로만 연다 — 저절로 열면 값을 치고 Enter 를 누를 때 목록이 Enter 를 먹는다. 키 자리는
    글자를 치면 열린다. Tab 은 목록이 열렸을 때만 고르고 아니면 다음 칸으로(키보드로 빠져나간다). CodeMirror 의 interactionDelay(75ms) 그대로.
  - 편집기 글은 플랫폼 설정 꼴(argbuild _KDumper) — 묶음 블록 · 스칼라 목록 한 줄 `[0, 0, -1]` · 묶음 목록 들여 쓴 `- ` · 여러 줄 글 `|`.
    읽기는 YAML 1.2 core(날짜 글이 Date 가 되지 않게). 예제 65 가 편집기를 거쳐 그대로 돌아온다(시험).
  - 자리 인자 op(map · shellmap · unfold · strain · prestress · info · extract-surface)의 keys 는 플랫폼이 쓰지 않는 YAML 꼴이라 config 인자가
    없으면 쓰지 않는다. generate · generate-var · squeeze 의 config 인자와 구조 op 의 config 인자(convert · elform · disconnect)는 키 표 전체를,
    목록 · 묶음 인자(matdb materials · cclip clips …)는 그 yaml_path 자리를 뿌리로 쓴다. 스칼라 인자는 칸 — 참거짓 · enum/choices 고르기 ·
    세션 파일 · 파트(datalist) · 수 · 글(출력 이름은 카탈로그 default 를 「비우면 …」 자리표시로).
- 화면에서 정한 것 — 실행 폼은 한 벌(`modules/opeditor/OpForm.tsx` — SchemaForm · StcxPresetField 를 지웠다. angle_preset 은 카탈로그에 이미
  없었다 · `getStcxOptions` 는 원래 「부르는 곳 없음」 이라 두었다). 고른 op 은 주소 `?op=`, 카탈로그에서 오면 `&example=1` 로 예제를 한 번
  채우고 지운다. 다시 돌리기는 그대로(주소의 state). 서버 검사 줄 · 실행 단추를 편집기 바로 아래, 키 레퍼런스 · 노트는 그 밑으로.
- 시험 — vitest 55(opeditor 12: 키 표 나무 · 꼴 · D12 셈 · 진단 자리 · 고르기 자리 · 글 꼴 · 예제 관문), 변이(수 칸이 정수를 받지 않게)로 둘이
  빨갛다. 예제 관문 — platform/core 판 65 개 오류 0 · 경고 24, cpp-int-1203 판(`KOORM_CATALOG_JSON=…/cpp-int-1203/…/catalog_data.json`)도
  오류 0 · 경고 24(bend 의 dynain_embed 가 빠지고 warpage 의 material 이 든다). 경고 24 는 모두 키 표 모자람 — 낱 op(bend · indent · warpage ·
  offset · elform · disconnect · restack · iga)의 예제가 assemble 꼴(base_model · output · material · operations[])로 적혔는데 그 op 의
  표는 낱 꼴만 적었다(바이너리는 standaloneKeys 공통 머리로 받는다) · refine 의 ratio 는 표에 맨 위로만 있다. 백엔드
  `test_operation_validate.py`(예제 65 통과 · 거절 꼴이 잡 생성 글과 같다). e2e `test_op_editor.py` — 카탈로그 → 이 세션에서 돌리기 → 파일 ·
  파트 · 키 고르기(키보드) → 모르는 키 경고 → 서버 검사 통과 → 잡 성공(인자에 모르는 키 그대로) → 다시 돌리기 → info 의 필수 빠짐은 서버
  오류로 막힘. 관문(평소) 초록 — tsc · vitest 55 · 대응표 4 + planned 20 xfail · e2e 10. 백엔드 전체 1369 통과 · 4 실패(test_supervisor_log
  넷 — `.env` 없는 작업 트리 환경, U3 때와 같다).
- 키 표 모자람(D12 표 ↔ 카탈로그 — cpp-int-1203 소스 정적 추출 · 고치지 않음). 카탈로그는 손으로 적는 JSON 이다(생성기 없음 — C++ 쪽
  도움말 HelpCatalogData.inc 만 ops_help.py 에서 생성). 구역 머리(battery batch · tetremesh improve …)는 편집기가 경로로 알아 거짓 경고가
  아니다. 순수 부재(platform/core 판 162 · cpp-int 판 150)의 큰 묶음:
  - 낱 op 공통 머리(standalone_ops.cpp standaloneKeys) — bend · indent · formstrain · warpage · offset · wrap · convert · refine · elform ·
    disconnect · iga · update · restack 의 model · base_model · output · operations · type · material · E · nu · dynamic_relaxation ·
    dynain_embed(cpp-int 판은 일부 채움) · strict_no_write(restack · merge · assemble · cnrb2spring — cpp-int 판 채움). offset material_cards.
  - assemble operations[] 항목(opGuard) 서른일곱 — PR · RHO · angle_min/max · axis_direction · bbox_x/y/zmin/max · cdamp · constraints ·
    contacts · damping_freq_hz · dt_target · element_id_min/max · faces · fhigh_ratio · fix_jacobian · head_* · inner_radius_ratio · mids ·
    midsurface · node_id_min/max · num_circum_nodes · r_tolerance · radius · radius_scale · shell_offset · smooth_iter · tol · z_tolerance,
    접촉 bc_flg · chlm · contact_type.
  - 그 밖 — generate(box) output · cnrb2solid pr · rho · cnrb2spring eps · merge input · contact 2dbinr · bc_flg · restack layers[] name · nz ·
    meshfix boundary · gmsh · material · quality(구역 머리) · nodes · attractor_ratio · attractor_min_jac(gmsh_timeout_s · gmsh_log_max_mb 는
    cpp-int 판 채움).
  - 자리가 다른 것 — matswap 의 bundle · pid · pids · mid · mids · swap_all 은 맨 위에서도 받는데 표는 swaps[] 아래만 · meshfix 의 구역 키
    열여덟은 구역(material · adaptive · gmsh · boundary · quality) 아래에서 받는데 표는 맨 위만 · assemble boundaries[].direction ·
    layers[].name/nz · targets[].target_pids.
  - 표에만 있는 것 — generate 의 type · shape(box 설정이면 바이너리가 경고) · cclip calibration.point.*(표 밖 분기로 읽음 — 경고 없음).
  - D12 표가 없는 op 열넷(linkage-fit · foldsurface · stackwrap · applyfold · refshell · section · surfview · stackdiagram · cleanup-nodes ·
    extract-parts · id_floor · rebind · cad_solid_merge · apply_carryover — if-else 로 읽어 「모르는 키는 무시」 경고 꼴 · 거절 꼴).
- 편집기 밖에서 찾은 것 — 구조 op 의 config 인자(convert · elform · disconnect)는 argbuild 가 yaml_path 없이 `config:` 아래로 싸서 쓴다.
  지금 바이너리는 들여쓰기를 보지 않아 돌지만 cpp-int-1203 바이너리는 플랫폼 잡마다 `[WARN] [convert] 모르는 키 config` 를 낸다(예제로 잼).
  손대지 않았다.
- 사용자에게 물을 것.
  - 새 화면 이름 — 오퍼레이션 목록 「이 세션에서 돌리기」(묶음 제목 · 단추) · 「돌릴 내 세션…」, 실행 폼 「예제 노트」(예제 — …) · 「서버 검사 —
    통과 / 오류 N건(이대로는 서버가 거절합니다) / 검사 중…」 · 「편집기 경고 N건(내는 것은 막지 않습니다)」 · 「편집기 오류 — YAML 문서 N개를
    고쳐야 낼 수 있습니다」 · 진단 목록 「<인자> 편집기 진단」 「경고 N번째 줄 — …」 · 편집기 안내 「키 표 N개 — Ctrl+Space …」 · 자리표시
    「키: 값 — 예제 채우기로 시작하거나 Ctrl+Space」 · 칸 「(세션에 없음)」 「(허용값 밖)」 「출력 이름」 「비우면 …」 · 고르기 설명 「세션 파일 ·
    허용값 · 참거짓 · 기본값」 · 경고 글 「꼴이 다르다 — …」 「허용값 밖 「…」」 「꼴이 맞지 않는다」 「세션에 없는 파일」 「값이 비었다」 「값에 제어
    문자 …」(모르는 키 글은 D12 와 같다).
  - 키 표 모자람 — 표를 채울지 · 누가(카탈로그는 cpp-int-1203 도 고친다). 지금은 낱 op 예제를 불러오면 거짓 경고가 난다(예제 24줄).
  - 구조 op 의 config 인자(`config:` 로 싸는 것) — argbuild 가 맨 위로 펴게 고칠지(권함 — 바이너리 D12 경고가 사라진다) · 카탈로그를
    freeform 으로 바꿀지 · 그대로 둘지.
  - 출력 이름 기본값 — 카탈로그 default 는 네 곳(merge · strip · battery 키 · cclip)뿐이고 대부분 설명 글이다. 지금은 있으면 「비우면 …」
    자리표시만. 입력 파일 이름에서 지어 채울지(예 `<입력>_<op>.k` — 권하지 않음, 카탈로그 밖 규칙이 된다) · 지금대로.
  - 필수 키 경고를 문서 안에서 빼 둔 것(위) — 그대로 둘지.

## 9. U4 뒤 사용자 결정(12-04)
- 말투 「모두 합쇼체」 · 범위 「콘솔 전체」 — 화면 글 · 경고 · 진단 · 그림 설명을 모두 「~습니다」 로(그때 합쇼체 256 · 해라체 89 · 해요체 15).
  바이너리 · 서버가 낸 글은 인용이라 그대로. 섞인 말투를 잡는 시험을 관문에 둔다. U4 이름 물음은 내 선택지 제목(「해요체를 한 꼴로」)과
  설명(「화면 합쇼체 · 경고 해라체」)이 어긋나 다시 물었다.
- 키 표 「채우고 바이너리와 대조 시험」 — C++ 갈래(cpp-tet-1204)가 카탈로그에 빠진 키를 채우고 D12 아는 키 표와 대조하는 시험을 둔다.
  예제 65 경고 0 을 관문으로.
- config 감싸기 「바이너리가 감싸기를 안다」 — D12 가 맨 위 `config:` 를 아는 키로(argbuild 그대로). 바이너리는 이미 감싼 설정을 풀어
  읽는다(12-04 잼 — 값이 무시되는 결함은 아니다).
- 출력 이름 「지금대로 자리표시」 · 필수 키 「이대로」(문서 안의 필수 키는 서버 검사가 말한다).
- ALL 「대소문자 없이 모든 파트」 — 기준값 · 쌍 규칙 · 무리 고르기의 all · ALL · All 은 모두 모든 파트(무리 이름 거절과 같은 규칙).

## 10. U5 나머지(12-04 — 지은 것과 그 자리에서 정한 것)
- 앞서 9절 결정 둘.
  - ALL 「대소문자 없이 모든 파트」(beaec5ec) — 바른 꼴은 `angles.group_key` 한 줄(비었거나 lower() 가 all 이면 「all」)이고
    `resolve_group` 이 그것으로 푼다. 무리 키로 값을 찾는 두 자리도 같은 꼴을 거친다 — 설정 쌍의 피크 찾기(규칙 ALL 이 피크 「all」 을
    못 찾아 값이 비던 것) · 여유의 「기준 없는 무리」 셈(무리를 안 정한 캠페인에서 기준 ALL 옆에 criterion_unset all 줄이 따로 생기던 것).
    무리 고르기는 all · ALL 을 한 무리로 센다. 설정 폼 대조 · MCP 설명 다섯 곳 같이. 변이(대소문자를 보는 group_key)로 백엔드 셋이 빨갛다.
  - 말투 「모두 합쇼체 · 콘솔 전체」(c201fb31) — 아래 「말투」.
- 새 REST 하나(b5a19ba6) — `GET /recipes/{name}/runs`(내가 돌린 실행만 · 새 것부터 · 판 · 상태 · 평가)와 `GET /recipes/{name}` 의
  `mine`(올린 사람). 남의 실행은 싣지 않는다(실행 하나 읽기 · 평가가 「돌린 사람」 것). MCP 도구 수 그대로(recipe_get 결과 꼴에 칸 설명 한 줄).
- 백엔드 결함 하나(080d3072) — 파트 제목 바꾸기가 메타의 modelmeta.parts 제목을 저장하지 않았다(안쪽 묶음을 제자리에서 고쳐 JSON 칸이
  「안 바뀜」 으로 보였다 — MCP 설명은 「메타의 파트 제목도 고친다」). 콘솔 e2e 가 잡았다. 파일 자세히의 「파트:」 한 줄(part_titles —
  올릴 때 글 훑기)은 그대로 옛 제목이다(물을 것).
- 화면(대응표 planned 20 → 0).
  - 레시피 `/recipes`(찾기 · 쪽 total · 「새 레시피 올리기」) · `/recipes/:name`(판 · 검사 · 등록 근거 · 코드 · 내린 경고 · 돌리기 — 판 ·
    내 세션 · 받는 종류 · 개수의 리포트 · 인자 JSON, 결과는 2초마다 묻는다 `?run=` · 평가 · 내 실행 · 등록(관문) · 내리기). recipe_* 일곱.
  - 코퍼스 `/corpus`(사이드바 「참고」) — 다섯 카드, 목록 상한은 주소. corpus 다섯.
  - 해석 온톨로지 찾기 `/reports/cae`(리포트 찾기 머리 단추) — 탭 「파트 판정 · 하중 경로」 · 거르기 · 쪽은 주소. find_cae_* 둘. 코어 다리
    보기 · 확정은 CaePanel 에 이미 있다(확인 — can_edit_bridges 그대로).
  - 온톨로지 「과제 잇기」 탭(`/ontology?tab=links`) — 잇기 계획(누구나) · 별칭 붙이기 · 목록 · 떼기(시스템 관리자). plan_task_links ·
    confirm_task_alias · remove_task_alias. 과제 고르기가 GET /ontology/tasks 를 처음으로 쓴다(list_tasks note).
  - 시스템 화면 「후처리 판 · 관측 이미지」 카드 · 「허브 받기 상태」 를 비관리자에게도(단추 · 사유 줄 · 최근 실행 · 합친 과제는 관리자).
  - 리포트 쓰기 칸 — 「K 한 번에」 반입 칸(이름표 · 종류 · 개발 단계 · 설계안 · DOE · 초점 · 시뮬 조건), 메타 편집기의 이름표 · DOE,
    DataHub 등재의 설계안 · DOE · 단위계 표지 · 제목, 리포트 본문 「CAD 묶음 붙이기 · 렌더 결과 붙이기」(브라우저 zip 또는 세션 zip ·
    진행 막대). attach_cad · attach_render.
  - 파트 제목 바꾸기 — 파일 자세히 · 연결도 표의 연필(ASCII 70자 · `*` `$` 시작 금지를 미리 막는다 · 인클루드면 그 파일). rename_session_part.
- 권한에서 정한 것(화면이 MCP 보다 넓히지 않는다 — 서버가 같은 검사를 다시 한다) — 레시피 등록 단추는 내가 올린 후보 판에만, 내리기는
  올린 사람 · 시스템 관리자에게만(mine), 별칭 칸은 관리자에게만 그리고 비관리자는 그 REST 를 부르지도 않는다, 받기 카드의 관리자 REST(실행
  기록 · 합친 과제)도 같다, 붙이기 · 메타 · 등재 · 제목 바꾸기는 주인에게만(공유 보기는 칸째 없다).
- e2e 하니스에서 정한 것 — 작은 워커가 레시피 잡도 돌린다(격리 샌드박스 — 백엔드 venv python), 레시피 내보내기는 임시 폴더
  (KOORM_RECIPE_EXPORT_DIR), 꼬리표 사용자 넷째 admin(시스템 관리자 — 시험 DB 에만 · 꼬리표로 지운다), `extra_api`(같은 DB · 저장소 ·
  dist 로 설정만 바꾼 둘째 임시 API — 과제 · 개정 KOORM_ONTOLOGY=1) · `open_as(role, base_url)`, `seed-cae`(꾸러미 원본 HTML sha256 ·
  각도에 맞춘 행으로 해석 온톨로지 리포트 심기), 뒷정리가 올린 레시피 · 남의 레시피를 돌린 실행 · 붙인 별칭도 센다 · 지운다. 코퍼스
  시험은 관리자 사용자로 심는다 — 「나」 의 info 끝남 알림이 test_deck_ops 의 토스트와 겹쳤다(--release 에서 잡힘 · 7c8243b8).
- 말투(c201fb31) — 잰 방법은 `src/tone.test.ts` 와 같다(.ts · .tsx 를 TypeScript 파서로 읽어 따옴표 · 템플릿 조각 · JSX 글 안 한글의
  끝맺음, 주석 · 코드 · 시험 빼고). U5 화면을 지은 뒤 고치기 전 해라체 206 · 해요체 26(낱말 기준), 고친 뒤 0, 합쇼체 끝맺음 691 → 915.
  커밋 글의 「해라체 231」 은 둘을 더한 수를 잘못 적었다. 45 파일. 거를 목록(이유와 함께) — 합쇼체 -니다 · -니까?, 조사 마다, 명사 끝 요
  (필요 · 개요 · 중요 · 주요 · 소요). 인용(바이너리 · 서버 글)은 소스에 글자로 옮겨 적은 것이 없어 목록이 비었다. 변이(화면 글 한 줄 「값을
  다시 센다」)로 빨갛다. 낱말은 그대로 두고 끝맺음만 맞췄다(U1 ~ U4 「이대로」 이름 포함).
  - 끝맺음을 바꾸며 뜻이 달라질 수 있는 자리 — 명령(-세요 · -라)을 서술(-ㅂ니다)로 약 30곳(예 「입력합니다」 · 「넓혀 봅니다」 · 「올립니다」 ·
    「잽니다」 · 「읽습니다」), 확인 창 「삭제할까요?」 → 「삭제하시겠습니까?」 · 「계속할까요?」 → 「계속하시겠습니까?」 · 「확인했나요?」 →
    「확인했습니까?」, 로그인 「계정이 없으신가요?」 → 「계정이 없습니까?」, 금지 「결론의 근거로 쓰지 마세요」 → 「쓰면 안 됩니다」, 범례
    「없다(0 이 아니다)」 → 「없음(0 이 아님)」, 코퍼스 빈 상태 · 레시피 쓸모 칸 설명은 다시 썼다, 「형상 묶음이 없다」 안내는 새 「CAD 묶음
    붙이기」 칸을 가리킨다.
- 시험 — 관문(평소) 초록(tsc · vitest 58 · 대응표 5 · e2e 15), `--release`(일회 DB · 알림 엄격 · planned 0 엄격) 초록(e2e 15). 새 e2e
  다섯 — test_recipes · test_corpus · test_cae_find · test_ontology_admin · test_report_write. 백엔드 전체 1593 통과 · 5 실패 —
  test_supervisor_log 넷(작업 트리 환경, 앞과 같다) · test_include_integrity 의 같은 이름 올리기 경합 하나(이 묶음 앞 b2fb2c4f 에서도
  네 번에 한 번 빨갛다 — 흔들리는 시험). 대응표 note 에 남은 약한 화면(report_case CAD 색칠뿐 · report_compare · task_revisions ·
  compare_task_revisions · find_reports 일부 거르기 · report_query · report_findings · system_capabilities intake 칸 · mesh_*)은 U5
  계획 줄 밖이라 그대로다.
- 사용자에게 물을 것.
  - 새 화면 이름 — 레시피(화면 「레시피 <이름>」 · 단추 「새 레시피 올리기 · 올리기(검사 · 자기 시험) · 돌리기 · 평가 남기기 · 등록(관문) ·
    레시피 내리기」 · 칸 「내 세션의 리포트로 돌리기 · 내 실행 · 등록 · 내리기 · 평가」 · 판 상태 「초안 · 후보 · 등록 · 물러남」 · 출처
    「씨앗 · 플랫폼」 · 표지 「등록 vN · 등록 전 · 내 초안 · 후보 · 내가 올림 · 쓸모 N · 쓸모 있음 · 쓸모없음」 · 평가 「쓸모 있었습니다 ·
    쓸모없었습니다」), 코퍼스(사이드바 · 화면 「코퍼스 통계」 · 카드 「모델 규모 · 리포트 분포 · 물성 카드 · 요소 정식 · 접촉 카드 ·
    오퍼레이션 실행」), 해석 온톨로지 찾기(화면 · 단추 「해석 온톨로지 찾기」 · 탭 「파트 판정 · 하중 경로」 · 판정 「위험 · 경고 · 모름 ·
    정상」 · 차례 「충격량 · 맞닿은 비율 · 최대 힘 · 일」), 온톨로지(탭 「기준정보 · 과제 잇기」 · 판정 「붙음 · 후보 있음 · 못 붙임」 · 표지
    「엇갈림」 · 단추 「별칭 붙이기 · 새 별칭 · 떼기」 · 카드 「과거 리포트의 과제 잇기 계획 · 별칭(시스템 관리자)」), 시스템(카드 「후처리 판 ·
    관측 이미지」 · 「허브 받기 상태」 / 「허브 받기(관리자)」), 리포트 쓰기(반입 칸 「이름표 · 종류(자동 판별) · 개발 단계 · 설계안 · DOE ·
    초점 · 시뮬 조건」 · 등재 칸 「설계안 · DOE · 단위계 표지 · 제목」 · 단추 「CAD 묶음 붙이기 · 렌더 결과 붙이기 · zip 고르기 · 붙이기」),
    파트(「제목 바꾸기」 · 「새 제목」 · 「*PART 가 있는 파일 · 이 파일」 · 「바꾸기」). 메타 편집기 단추는 이름표 · DOE 가 더해졌지만
    「과제/조건 설정」 그대로 두었다. 새 라우트 `/recipes/:name` · `/corpus` · `/reports/cae` · `/ontology?tab=links`.
  - 명령을 서술로 바꾼 약 30곳 — (가) 지금대로 「-ㅂ니다」(기존 합쇼체 화면 꼴 · 권함) (나) 하십시오체 「-십시오」.
  - 파일 자세히의 「파트:」 한 줄(part_titles)이 제목 바꾸기 뒤 옛 제목 — (가) 서버 rename 이 같은 제목이 하나뿐일 때 part_titles 도
    고친다(권함) (나) 화면이 그 줄을 modelmeta.parts 로 그린다 (다) 그대로.
  - 레시피 새 판의 권한 — 서버는 누구나 새 판을 올리게 하지만 등록 전 판을 보고 · 돌리고 · 등록하는 것은 판을 올린 사람이 아니라 레시피를
    처음 만든 사람(Recipe.created_by)이다(남의 레시피에 올린 내 후보를 나는 못 돌리고 주인은 돌린다). (가) 판마다 올린 사람
    (RecipeVersion.created_by)으로 가르게 고친다(권함 · 백엔드 · MCP 같이) (나) 그대로. 화면은 서버를 따른다(mine).
  - 과제 잇기 「붙는 것 적용」(관리자 REST POST /ontology/task-links/apply · MCP 도구 없음) 단추 — (가) 두지 않는다(지금 · 권함 — 화면이
    MCP 보다 넓히지 않는다) (나) 관리자에게 둔다.
  - 레시피 내 실행 목록 — 지금은 관리자도 제 실행만. (가) 그대로(권함) (나) 관리자는 모두(실행 하나 읽기 · 평가와 같은 범위).

## 11. U5 뒤 사용자 결정(12-04)
- 새 이름 「이대로」 — 10절 「사용자에게 물을 것」 의 이름을 모두 그대로.
- 지시 말투 「지시는 -십시오, 설명은 -ㅂ니다」 — 사용자가 할 일은 「입력하십시오」 · 「쓰지 마십시오」, 화면이 하는 일은 「…합니다」. 말투 정리가
  서술로 바꾼 약 30곳 중 지시 · 금지를 되돌린다. 말투 시험은 둘 다 받는다. 일꾼 권고(모두 -ㅂ니다)는 지시가 설명처럼 읽혀 고르지 않았다.
- 파트 줄 「서버가 그 줄도 고친다」 — 제목 바꾸기가 같은 제목이 하나뿐일 때 part_titles 도 고친다(여럿이면 그대로 두고 말한다).
- 레시피 후보 판 「보기 · 돌리기는 둘, 등록은 주인」 — 등록 전 판을 보고 돌리는 것은 올린 사람과 레시피 주인(· 관리자), 등록은 레시피 주인
  (· 관리자)만. 남이 내 레시피의 등록 판을 바꾸지 못한다. 백엔드 · MCP 같이.
- 잇기 적용 「관리자에게 둔다」 — 과제 잇기 탭에 「붙는 것 적용」(POST /ontology/task-links/apply)을 시스템 관리자에게 둔다. MCP 도구가 없는
  화면 단추다 — 계획 2절 「화면이 MCP 보다 넓히지 않는다」 의 예외로 사용자가 골랐다(대응표 note 에 적는다).
- 관리자 실행 「관리자는 모두」 — 레시피 실행 목록에서 관리자는 모든 실행을 본다(실행 하나 읽기 · 평가와 같은 범위).

## 12. 콘솔 적대 검토 뒤 사용자 결정(12-04)
- 검토(5ead2b01) — 높음 하나(「원본 리포트 보기」 iframe 에 sandbox 가 없어 리포트 안 스크립트가 콘솔 원천에서 돌아 localStorage 토큰을 빼 감 —
  재현 · 08-15 ae709f83 부터, 이 묶음이 세션을 건너는 찾기 · /reports/:id 링크 · 같은 그룹 공개로 넓힘) · 중간 넷 · 낮음 여럿. MCP 없이 막힌
  단계는 못 찾았다. 재료는 스크래치 rv_console/.
- iframe 「sandbox 로 가둔다」 — sandbox="allow-scripts"(allow-same-origin 없이). 리포트 안 내려받기 · 새 창은 재서 필요하면 allow-downloads ·
  allow-popups 만. 자동 시험 하나.
- 인클루드 제목 「주 덱 메타도 고친다」 — 그 파일을 인클루드하는 주 덱들의 modelmeta 를 다시 잰다(인클루드가 나중에 오면 다시 재는 길) · 그
  파일의 part_titles 도.
- guide.json 「합쇼체로」 — 우리가 쓴 화면 글이다. MCP get_guide 에도 같은 글(뜻 그대로) · 말투 시험이 이 파일도 잰다.
- 사용성 둘 「둘 다 고친다」 — CAD 묶음 갈아 끼우기 확인 창 · 기본값 true 참거짓은 세 값(기본 · 켬 · 끔 — 기본이면 칸을 보내지 않는다).
- dev 코퍼스 부하 — session_files 79 행 · meta 합 47 kB(12-04 읽기 전용 잼). 운영 크기는 모른다.

## 13. 검토 뒤 고침(12-04 ~ 05 — 지은 것과 그 자리에서 정한 것)
- 11 · 12절 사용자 결정 열하나와 적대 검토(5ead2b01 · 재료 스크래치 rv_console/) 결함을 고쳤다 — 커밋 25(afcef336 … 0e018bd6). 결함마다 재현을
  시험으로 두고 고치기 전 코드에서 빨강 → 뒤 초록을 봤다(파일을 HEAD 판으로 잠깐 되돌려 돌림 · 바로 되돌려 놓음).
- 사용자 결정.
  - iframe 「sandbox 로 가둔다」(afcef336) — ReportBody 의 원본 보기를 ReportHtmlFrame 하나로, sandbox="allow-scripts allow-downloads"
    (allow-same-origin 없이). 리포트 HTML 을 그리는 자리는 이것 하나다(세션 리포트 펼침 · /reports/:id 가 함께 쓴다 · 비교 · 캠페인 · 찾기는 원본을
    그리지 않고 다른 blob 주소는 <img> 와 a.download 뿐). 재 본 것(표본 hotspot) — allow-scripts 만이면 리포트의 「렌더 설정 내려받기」 가 막히고
    allow-downloads 를 더하면 된다, window.open · target=_blank 는 없어 allow-popups 는 주지 않았다, 「복사」(클립보드)는 NotAllowedError ·
    webm 저장 뒤 alert 는 막힌다(화면 한 줄은 「복사」 가 막힌다고 말한다). e2e test_report_sandbox — 동료가 탐침을 심은 리포트를 내가 연다
    (탐침 「ls:SecurityError parent:SecurityError」 · 부모 표지 없음 · 토큰 그대로 · 리포트 안 내려받기 성공 · 세션 지움). 고치기 전 탐침은
    「ls:token parent:ok」.
  - 지시 말투(21370212) — c201fb31 이 명령(-세요 · -라 · -지 마세요)을 서술로 바꾼 자리 가운데 사용자가 할 일 26곳을 「-십시오」 · 「-지
    마십시오」 로. 화면이 하는 일은 그대로. 원래 해라체 서술(-ㄴ다)이던 지시꼴 문장은 범위 밖이라 그대로 두었다(아래 물을 것).
  - guide.json 합쇼체(cfaa3732) — purpose · note 열 줄, 할 일 둘은 「-십시오」. 말투 시험이 guide.json 을 JSON 모듈로 들여 `_` 칸을 뺀 글을
    잰다(vite 의 ?raw 는 루트 밖 파일을 막아 JSON 들이기로). get_guide 의 next(server.py 글)는 그대로. MCP 계약 시험 초록.
  - 파트 줄 · 주 덱 메타(e14fc13a) — 제목 바꾸기가 그 파일의 part_titles 를 옛 제목이 한 곳일 때만 고치고(여럿이면
    `part_titles: "ambiguous"` 로 말한다) 그 파일을 인클루드하는 덱을 `_reinspect_includers` 로 다시 잰다(`reinspected`). 시험은 rv_main.k
    꼴을 줄인 덱.
  - 레시피 후보 판(dac1adb6) — can_use_version(판을 올린 사람 · 레시피 주인 · 시스템 관리자)이 코드 · 찾기 has_draft · 실행 판 고르기를,
    can_register(주인 · 관리자)가 등록을 가른다. 상세에 can_register · 판마다 mine. git 씨앗 레시피(주인 없음)는 관리자만 등록한다.
  - 관리자 실행 · total(7b68f970) — GET /recipes/{name}/runs 가 관리자에게 모든 실행 · {items, total, truncated, limit, offset, scope} ·
    줄마다 mine · user_email.
  - 잇기 적용(c825987f) — 과제 잇기 탭의 「붙는 것 적용」(관리자 · 확인 창 · 결과 수). MCP 도구 없는 REST 라 계획 2절의 예외 — 대응표
    plan_task_links note 에 적었다.
  - 사용성 둘 — CAD 갈아 끼우기 확인 창(abb73330 · report.cad 가 있으면), 기본값 true 참거짓 세 값(7d8cba0b · 카탈로그 여덟 칸).
- 검토 결함과 고른 길.
  - B-1 설정 폼(de033651 · 뒤따름 0e018bd6) — 고른 길 「묻기」. refetchOnReconnect 를 끄기만으로는 다른 탭 · 건강 탭의 구역 저장이 부르는
    새로 고침을 못 막아, 폼 키는 저장 성공 뒤에만 올리고 폼은 시작한 값과 견줘 바뀐 구역만 보낸다. 새 값이 오면 고친 것이 없으면 새 값으로,
    있으면 버리지 않고 「새 값 불러오기(고친 것 버림)」 를 띄운다(내 저장 중 · 뒤에는 묻지 않는다). 다시 받기가 실패해도 폼은 그대로.
  - B-2 /dl 실패(91623de5) — 고른 길 「같은 원천 숨은 iframe + 서버 오류 HTML」. 받기는 숨은 iframe 으로 열고, 실패면 서버가 Accept text/html
    요청에 작은 HTML(#dl-error · data-status)을 내 load 가 온다 → 그 글을 그 칸의 실패 줄에. 받기면 load 가 오지 않는다. chromium 에서 잼 —
    받는 중 틀을 지워도 받기는 이어진다(655360/655360). 틀은 2분 뒤 걷는다. JSON 봉투는 화면 요청이 아닐 때 그대로. 쿠키로 시작을 알리는 길은
    쿠키를 새로 들여 고르지 않았다. e2e 는 받기 셋의 failure() · zip 안 목록 = 산출 목록 · 망가뜨린 주소의 실패 줄.
  - B-3 고아(dc30af35) — fresh_db 가 명령을 제 세션에서 돌리고 멈추면 SIGINT 를 넘겨 기다린다(120초 · 두 번째는 끊기), 하니스가 띄운 API ·
    워커에 부모 죽음 신호(PR_SET_PDEATHSIG). 재 보니 pytest 에 SIGINT 가 가면 playwright 동기 부르기 뒤의 문맥 닫기가 영영 기다려 뒷정리에
    가지 못했다(fresh_db 넘기기만 넣었을 때 120초 뒤 끊김) — 멈췄으면 playwright 닫기를 건너뛰고 하니스 뒷정리만 돈다(1.5초 · 고아 0 · DB 지움).
  - B-4 원본 보기 실패(fb53561f) · B-5 알림 실패와 빠진 사건(a2121813 — 처음 시도한 때를 단조 시계로 적어 첫 「지금」 을 그만큼 앞으로) ·
    B-8 잡 술어 하나(5314b91a — jobs/access.viewable_job) · B-9 번들 accept(e38eeba4).
  - B-6 코퍼스 — 그대로 두었다. 한 번에 읽으려면 묶은 REST 를 새로 두거나(화면만 쓰는 길 하나 더) 짧은 캐시(잠깐 낡은 수)를 들여야 해
    「간단」 이 아니다. dev 는 79 행 · 47 kB(12-04). 값싼 대안 — 세 셈이 쓰는 칸만 SQL 로 읽기(keyword_counts · nodes · elements · parts —
    「통째로」 만 덜고 세 번은 그대로). 운영 크기를 보고 고르면 된다.
  - B-7(7b68f970 — 위 결정과 함께) · B-10 묶음 — 묶음 자리 경합(f3c8a46e — 받기에서 잠금 안에 잡고 흘리지 않은 자리는 30초 뒤 거둔다),
    캠페인 고르기 넷(dc374082 — useCampaignOptions 찾기 · 50 개씩 쪽 · 고른 값 남김, 자동 파이프라인의 따로 읽기와 그 새로 고침 셋을 지움),
    알림 1000 넘음(ca6e0e32 — 잘렸으면 목록 밖 세션을 하나씩 물어 가림 · 못 물으면 버리지 않음), 설정 실패(e1a53a7d), /auto/runs 실행마다
    가둠(18f85025 — 되돌린 뒤 만료된 행을 다시 읽는다 · 처음엔 그 만료로 MissingGreenlet 이 났다), idem 열쇠(da47091f — useIdemKey 가 입력이
    바뀌면 새 열쇠), 편집기 YAML(a46f7295 — 고른 길 「막는다」 · js-yaml 읽기 사건으로 낱말의 꼴과 자리를 재 .inf · .nan · 2^53 넘는 정수 ·
    병합 키를 진단 오류와 보내기 막음 둘에), CSV __proto__(4545dd5b).
- 시험 — 관문(평소 · 이 물결의 scratch DB koorm_scratch_cux1204) 초록 — tsc · vitest 79(15 파일 · U5 58 에서 21 더함) · 대응표 5 ·
  e2e 18(새 test_report_sandbox · test_harness_signals 둘). `--release`(일회 DB koorm_e2e_20261205t000922_bea4 · 알림 엄격 · planned 0)
  초록(같은 수 · DB 지움). 백엔드 전체 1577 통과 · 42 건너뜀 · 4 실패(test_supervisor_log 넷 — `.env` 없는 작업 트리, 앞과 같다). MCP 계약(주
  체크아웃 MCP venv · run_contract.py) 49 통과 · 5 건너뜀(mcp.sif). MCP 도구 135 그대로.
- 새 화면 이름(임시 — 바꾸려면 말해 주십시오).
  - 원본 보기 「원본 리포트는 격리된 틀에서 엽니다 — …」 · 「원본 리포트를 열지 못했습니다」, 내려받기 「내려받기가 실패했습니다 — …」(서버 오류
    화면 제목 「내려받기 실패」), 알림 「알림을 받아 오지 못하고 있습니다(…부터) — …」 · 단추 이름 「받아 오지 못하고 있음」 · 「받은 알림이
    없습니다.」.
  - 레시피 표지 「내가 올린 판」 · 찾기 표지 「초안 · 후보 있음」(예전 「내 초안 · 후보」 — 뜻이 넓어졌다) · 「모든 실행(시스템 관리자) N개」 ·
    「돌린 사람 …」 · 「내가 올린 후보 vN 은 레시피 주인 · 시스템 관리자가 등록합니다 — …」.
  - 과제 잇기 단추 · 창 「붙는 것 적용」 · 「적용」 · 결과 「적용했습니다 — 자유 문자열 N개 · 이음 · 이미 이어짐 · 사람이 확정해 그대로 · 합친
    과제라 그대로 · 끊은 리포트 건너뜀 · 개정 코드 없음 · 거절」.
  - CAD 창 「CAD 묶음 갈아 끼우기」 · 단추 「갈아 끼우기」 · 「이미 붙은 묶음 — 열쇠 · 붙인 때 · 파일 N개」, 참거짓 「기본(켬) · 켬 · 끔」.
  - 설정 폼 「고치는 동안 서버의 설정이 바뀌었습니다 … 」 · 단추 「새 값 불러오기(고친 것 버림)」 · 「설정을 다시 받지 못했습니다(고치던 폼은
    그대로입니다)」, 분석 「부품 무리(설정)를 불러오지 못했습니다」 · 「쌍 규칙(설정)을 불러오지 못했습니다 — 견줄 수 없습니다」.
  - 캠페인 고르기 「캠페인 이름으로 찾기」 · 「「…」 이 든 캠페인이 없습니다」, 자동 「상태를 새로 잴 수 없었습니다 — …(마지막으로 적힌
    상태입니다)」 · 「세션 · 프로파일 · 캠페인을 바꾸면 새 열쇠를 짓습니다」, 편집기 오류 셋(2^53 · null · 병합 키), CSV 「머리 줄의 칸 이름으로 쓸
    수 없습니다 — …」, 파트 제목 알림 두 꼬리.
- 사용자에게 물을 것.
  - 리포트의 「복사」(클립보드)가 sandbox 에서 막힌다 — iframe 에 allow="clipboard-write"(권한 정책 · sandbox 토큰이 아니다)를 더할지, 내려받기로
    대신할지(지금). webm 저장 뒤 안내 alert 도 막힌다(allow-modals 를 주지 않았다).
  - 지시 말투의 범위 — c201fb31 이전부터 해라체 서술이던 지시꼴 문장(예 길잡이 「실행 전에 파일 칸 위의 경고를 봅니다」 · 편집기 「먼저 올리거나
    목록에서 고릅니다」 · 묶음 빈 상태 「「묶음 짓기」 를 누릅니다」 · 단면 「막대를 옮기거나 방향을 바꿉니다」 · 공유 「새 세션을 먼저 만듭니다」 ·
    해석 온톨로지 「ontology_find 로 찾아 확정합니다」)도 「-십시오」 로 맞출지.
  - 서버 글의 말투 — 받기 글 넷은 「-십시오」 로 맞췄다. 콘솔에 그대로 보이는 다른 서버 글(받기 잠금 BUSY_PRESS 「끝난 뒤 다시 누르세요」 · get_guide
    의 next 해라체)도 맞출지(MCP 글과 같은 자리를 나눈다).
  - B-6 코퍼스 — 그대로(지금) · 칸만 읽기 · 묶은 REST · 짧은 캐시.
  - 레시피 — git 씨앗 레시피(주인 없음)의 새 판은 관리자만 등록한다(규칙 그대로의 결과). 그대로 둘지.
  - 받기의 숨은 iframe — 포털 게이트웨이가 앱 응답에 X-Frame-Options 를 붙이면 오류 화면 글을 못 읽어 「내려받기가 실패했습니다」 만 말한다(받기
    자체는 된다고 본다 · 리포에는 그런 머리가 없다). 운영 게이트웨이 머리 확인.
    → 12-12 바뀜 — 리포(FastAPI)가 모든 응답에 X-Frame-Options SAMEORIGIN 을 건다. 받기 틀은 같은 원천이라 오류 글은 그대로 읽힌다(DENY 가 아니다 — 16절).

## 14. 콘솔 고침 뒤 사용자 결정(12-05)
- 복사 · 알림 「둘 다 허용」 — 리포트 iframe 에 allow="clipboard-write" 와 sandbox 의 allow-modals 를 더한다(원천은 그대로 null — 토큰 · 콘솔에
  못 닿는다). e2e 로 복사가 되는지 · 토큰이 여전히 막히는지 잰다.
- 말투 더 「둘 다 맞춘다」 — c201fb31 이전부터 서술 꼴이던 지시 문장(길잡이 「경고를 봅니다」 · 편집기 「목록에서 고릅니다」 등)도 -십시오로,
  콘솔에 그대로 보이는 우리 서버 글(BUSY_PRESS 「다시 누르세요」 · get_guide 의 next 등 — MCP 로도 간다)도 합쇼체로. 말투 시험 범위를 그 글까지.
- 코퍼스 「필요한 칸만 읽기」 — 세 REST 가 meta 전체 대신 재는 데 쓰는 칸(JSON 경로)만 읽는다. 응답은 그대로.
- 씨앗 레시피 「그대로」 — 주인 없는 씨앗의 새 판은 관리자가 등록한다.

## 15. 12-05 결정 지음(12-05 ~ 06 — 지은 것 · 그 자리에서 정한 것 · 잰 것 · 못 잰 것)
- 합침 — py-int-1203(4810e575 · 64ceaf9a — 글자 충돌 없음) · main(8daa2e9e · 74cd8f07 — ReportsPanel.tsx · endpoints.ts 는 이 가지 쪽). 12-04
  긴급 판(2c8f7302)에만 있고 이 가지에 안 실은 것은 sandbox 의 `allow-popups` 토큰(이 가지는 재서 뺐다 — 13절)과 같은 뜻의 주석 둘.
- 복사 · 알림 「둘 다 허용」(abfeeac2) — ReportHtmlFrame 하나에 `sandbox="allow-scripts allow-downloads allow-modals"` + `allow="clipboard-write"`
  (allow-same-origin · allow-popups* · allow-top-navigation* 은 없다). 콘솔의 다른 틀은 받기용 숨은 틀(`followLink` — 우리 서버 오류 HTML 을 같은
  원천으로 읽어야 해 sandbox 없음) 하나뿐. 잰 것(크로미움 145 · Playwright 1.58) — 새 값에서 리포트의 `reCopyYAML()`(navigator.clipboard.writeText)
  가 쓰고 바깥에서 읽은 값이 같다 · webm 저장 뒤 alert 가 뜬다 · 틀 안 localStorage · parent 문서는 SecurityError · 원천 `null` · 틀 안 클립보드
  읽기(readText)는 권한 정책으로 막힌다. 옛 값은 writeText 가 「permissions policy」 로 막히고 alert 는 버려졌다. 보안 문맥이 아닌 주소(http ·
  localhost 밖)에서는 sandbox 와 무관하게 `navigator.clipboard` 가 없어 리포트의 복사는 말없이 아무 일도 안 한다(리포트에 catch 없음) — 화면
  글은 「…「복사」 는 브라우저 규칙에 따라 https · localhost 주소에서만 됩니다」 로 두 문맥 모두에서 참인 한 문장. e2e test_report_sandbox ① 복사 ②
  알림 ③ 토큰 막힘 ④ 읽기 막힘(변이 6/6 — allow 빼기 · allow-modals 빼기 · clipboard-read 더하기 · allow-same-origin 셋).
  - ⚠ 12-12 바뀜 — allow-modals 는 알림(alert)만이 아니라 손짓 없는 확인(confirm) · 입력(prompt) 창도 열어, 동료가 심은 리포트가 콘솔 위에
    「다시 로그인하십시오」 꼴로 값을 받아 낼 수 있었다(콘솔 검토 D1). 사용자 결정 12-12 「뺀다」 로 뺐다 — 셋 다 조용히 버려지고 webm 저장은
    된다(16절).
  - 못 잰 것 — Firefox · Safari, 실제 깊은 리포트 표본(함수 복제로 잼), 포털 게이트웨이의 Permissions-Policy 머리.
  - 범위 밖 관찰(고치지 않음) — 토큰 화면 「복사」 가 보안 문맥 밖에서 TypeError(화면 말 없음), 깊은 리포트 생성기 `svCopyOutput` 의
    `event.target` 결함(KooD3plotReader), 구면 리포트 `reCopyYAML` 에 catch 없음, 깊은 리포트의 `target="_blank"` 상대 링크는 blob 틀에서 죽은 링크.
- 코퍼스 「필요한 칸만 읽기」(9fb8a719) — corpus_summary 는 meta['nodes' · 'elements' · 'parts'], material_usage · section_contact_usage 는
  meta['keyword_counts'] 만 고른다(WHERE meta IS NOT NULL 그대로 — JSON null 행도 센다 · 응답 바이트 그대로). 같음 시험 test_corpus_paths
  (변형 26 행 · 옛 꼴과 바이트까지 · 나간 SQL 에 meta 통째 없음 · 변이 13/13). 3000 행 표본에서 받아 오는 바이트 16.1 MB → 17 kB(규모) ·
  0.46 MB(카드), 시간 3.8 ~ 8.3 배. 범위 밖 — material_usage 의 동률 차례는 옛 꼴부터 글 해시(프로세스마다 다름)에 달렸다.
- 말투 ① 화면 글(09f2c964 · 010dff2f · c58f4db5) — 규칙을 `src/tone.rules.json` 한 벌로(콘솔 · 서버 시험이 함께 읽는다). c201fb31 이전부터
  서술 꼴이던 지시 76 마디(글 75 · 파일 34)를 「-십시오」 로, 설명으로 남긴 애매한 글 26 줄. 되돌림 막기 — 서술 꼴 지시 동사 15(verbs) · 옛 마디
  표(was) · 표본 22. 「아니다」(해라체)를 합쇼체로 봐주던 눈먼 자리를 막았다. 눈먼 자리(남음) — verbs 밖 동사로 쓴 새 서술 꼴 지시 ·
  「-해야 합니다」 꼴 · 「-지 않습니다」 꼴 금지.
- 말투 ② 서버 글(f23523eb … d34eddf9 · 357da5a5 — 열한 묶음) — 시험 `platform/backend/tests/test_tone_server.py` 가 백엔드 app/** 의 한글
  글자열(f-string 은 조각마다)과 MCP 서버(server.py · figure_png.py)의 함수 몸 안 글을 같은 규칙으로 잰다(구조로 거르는 갈래 — docstring ·
  로그 · Query/Field/argparse 설명 인자 · MCP 모듈 수준 글). 규칙 넓힘 — 굵게 닫는 `**` · 「-아라/-어라」 명령 꼬리 · 값 뒤 혼자 선 「다」.
  - 바꾼 것 — 백엔드 해라체 · 해요체 낱말 884(설명 791 · 지시 93 — 해라체 평서로 쓴 지시 44 · -세요 27 · 명령 -라 22)와 손 고침 21(값 뒤 한 글자
    7 · 「-ㅂ니다」 꼴로 쓰던 지시 14), MCP 65(get_guide next 3 글 · 실행 글 41 — 설명 37 · 지시 28). 그대로(KEPT) 셋 — 「다대다」(명사) ·
    「'그 위치는 그림이 없다' 가 아니라」(인용절) · 「— 둘 다)」(둘 모두). 서버 마디의 옛 꼴 9 를 was 에 더해 수 80 을 두 엔진이 잰다.
  - 그 자리에서 정한 것 — 「'쓸모 있었다' 평가」 의 따옴표 이름도 화면 단추처럼 「쓸모 있었습니다」 로. 바이너리 글을 이어 붙이는 자리는 우리
    마디만. 잡 stderr 의 `[timeout exceeded]` 표지는 그대로(그 앞 우리 줄만). 시스템 대응표(_PARITY)는 끝맺음만 바꾼 뒤 Q2 로 고쳤다(아래).
    MCP 문서 둘(attach_cae_package 설명 · TOOLS.md)이 글자로 옮긴 오류 글 「실렸는지 모른다」 는 새 글로(문서 말투는 그대로).
  - 다른 프로그램이 읽는 글 — 이웃 리포(HWAXPortal · HWAXAgentServer · HWAXMcpGateway · StepForge · SmartTwinMCP · KooSlurm · SceneForge ·
    HEAXHub · AIDataHub) 코드에 바뀐 끝맺음을 글자로 견주는 곳은 없다(포털 judge 는 mock_note · footprint_warning 을 칸 이름으로 읽고, autopipe 는
    오류 코드를 읽으며, 「잠시 뒤 다시」 · 「찾을 수 없」 같은 부분 견줌은 남는다). 옛 글을 옮겨 적은 문서 · 표본 — HWAXPortal
    docs/cae00-deploy-guide.md(오류 글 넷) · backend/tests/test_procedures_judge.py(parser 경고 표본) · test_autopipe_engine.py(커서 오류 표본) ·
    docs/procedures/examples.md(코퍼스 note). 콘솔 소스가 서버 글을 견주는 곳 0. 리포 안 소비자는 같은 커밋에서 맞췄다 — 백엔드 시험 ·
    e2e 넷 · MCP 스모크 둘(allops_smoke 의 후처리 실패 정규식 · reports_smoke 의 「끊은 기록이 없」 — 옛 판 API 의 글도 받게).
- 결정 Q1(12-05 밤 (가)) — MCP 실행 글 41 도 맞추고 시험이 MCP 함수 몸까지 잰다(357da5a5 · 위). MCP 도구 설명 · 출력 칸 설명은 그대로라 LLM 이
  읽는 문서와 결과 글의 말투는 다르다.
- 결정 Q2(12-05 밤 (가) · 324777c2) — 시스템 화면 「웹 · MCP 대응」 표(_PARITY)의 아홉 줄을 web true · 화면 이름으로. 새 시험
  test_ui_coverage_map::test_system_parity_web_column_matches_the_map 이 줄마다 그 기능의 MCP 도구(PARITY_TOOLS)로 web 칸을 대응표와 값으로
  견준다(앞 판 아홉 줄 빨강). 열째 줄 「덱 세션 판 · CAD 연결 · 파트 이름」 은 대응표가 도구를 화면에 잇지만 콘솔은 파트 이름만 보이고 판 라벨 ·
  CAD 연결 · revision_warning 칸이 콘솔 소스에 없어(grep 0) 결정 문장과 어긋났다 — forks2 Q3 으로 물었다. 결정 Q3(12-09 (가) · 0e091ede) —
  둘로 나눠 「파트 이름(*PART 제목 바꾸기)」 은 web true(파일 자세히 · 연결도 표의 연필 — 시험은 rename_session_part 로), 「덱 세션 판 · CAD
  연결」 은 web false · note 에 「판 라벨 · 연결은 REST PATCH /sessions/{id} 와 get_session 응답뿐」(시험은 그 세 칸 이름이 콘솔 소스에 하나도
  없음을 PARITY_FIELDS 로 잰다 · 변이 5/5). 대응표 recipe_register note 에 씨앗 레시피 한 마디(2-5 로 참이 바뀐 문장).
- 씨앗 레시피 「그대로」(2e1db147) — 지을 것 없음. 남이 올린 후보에 붙는 글이 씨앗(주인 없음)에서는 「시스템 관리자가 등록합니다(씨앗 레시피라
  주인이 없습니다)」 로 읽히게. e2e 한 항(임시 API 는 --lifespan off 라 하니스 `seed-recipes` 가 씨앗을 넣는다 · 뒷정리가 꼬리표 사용자가 남의
  레시피에 올린 판도 지운다). 남는 것 — 주인이 지워져 created_by 가 빈 플랫폼 레시피는 여전히 「레시피 주인」 이라 말한다(앱에 사용자 지우기
  길이 없다 — grep).
- 시험(끝 판 324777c2 + 이 문서) — 관문 평소 초록(tsc · vitest 81 · 대응표 6 · e2e 19) · `--release`(일회 DB · alembic 0034 · 알림 엄격 ·
  planned 0) 초록(e2e 19 · DB 지움). 백엔드 전체(2e1db147) 1610 통과 · 42 건너뜀 · 4 실패(test_supervisor_log 넷 — `.env` 없는 작업 트리,
  시작 판과 같다) · Q2 뒤 대응표 · 말투 · phase10 25 통과. MCP 계약(주 체크아웃 MCP venv 실행기 · 357da5a5) 42 통과 · 5 건너뜀(mcp.sif 없음 —
  같은 실행기로 그 앞 판도 47 항). MCP 도구 135 그대로. 묶음마다 변이(합 묶음 65/65 · 규칙 7/7 · Q2 5/5 · 씨앗 1/1 · 코퍼스 13/13 ·
  iframe 6/6 · 화면 말투 76/76).
- 운영 확인 거리(§1-24 에 옮길 것)
  - 리포트 원본 보기(구면 리포트의 렌더 설정 칸)에서 「클립보드 복사」 를 눌러 클립보드에 쓰이는지, webm 저장 뒤 안내 창이 뜨는지 본다 — **https(또는 localhost)
    주소로 연 콘솔에서**. http 주소면 브라우저가 클립보드 API 를 주지 않아 복사 단추가 아무 일도 안 한다(sandbox 와 무관 — 화면 글이 그렇게 말한다).
  - 운영의 긴급 판(2c8f7302)은 sandbox 에 `allow-popups` 를 실었고 새 판은 뺐다 — 리포트 안 새 창 링크(깊은 리포트의 상대 링크)는 어차피 blob 틀에서
    죽은 링크다(잼). 원천은 둘 다 null.
  - 포털 게이트웨이가 Permissions-Policy 머리로 clipboard-write 를 막으면 iframe allow 가 있어도 복사가 막힌다 — 머리 확인.
  - 서버 글 말투가 바뀌었다 — 포털 cae00 배포 안내(docs/cae00-deploy-guide.md)가 옮겨 적은 오류 글 넷의 끝맺음이 달라진다(뜻 그대로).

## 16. 12-12 결정 지음(10차 — 긴급 판 합치기 · allow-modals 빼기 · 보안 머리 R3 · R6 ~ R8 · 시험 구멍 · 클립보드 글)
- 사용자 결정(12-12 — 문장 전체가 규격).
  - allow-modals 「(권고) 뺀다 — 리포트가 띄우는 alert · prompt · confirm 은 모두 조용히 버려지고(webm 저장은 됨), 화면 글 · 주석 · e2e 를 그에
    맞춘다. 긴급 판을 내면 큰 판 콘솔 가지에서 뺀다(운영에는 없던 값).」
  - R3 보안 머리 「큰 판에서 FastAPI 미들웨어 한 곳에 건다 — 모든 응답에 X-Content-Type-Options nosniff · X-Frame-Options SAMEORIGIN ·
    Referrer-Policy same-origin, 문서(index)에 CSP(frame-ancestors 'self'; frame-src 'self' blob:; object-src 'none'; base-uri 'self';
    form-action 'self') · Permissions-Policy(clipboard-read · 카메라 · 마이크 따위 끔 — clipboard-write 는 안 좁힘)를 걸고, connect-src · img-src
    는 Report-Only 로 재 본 뒤 건다. 리포트 그림 · 내려받기 · 복사가 되는지 e2e 로 함께 재다.」
  - R6 · R7 · R8 · 시험 구멍 「큰 판에 함께 고친다 — 숨은 틀에 sandbox="allow-same-origin allow-downloads", 리포트 틀에 referrerpolicy="no-referrer",
    SVG 내려받기는 octet-stream blob 으로, 시험 구멍 셋(e2e prompt · confirm · 새 탭 · 백엔드 문구 · 대응표 mcp 칸 · note)을 더해 각각 되돌림
    변이로 잡히는지 본다.」
  - 클립보드(D3) 「12-05 결정 그대로 둔다 — 클립보드 쓰기는 허용하고, 토큰 사슬은 blob 거두기로 닫는다(화면 글 · 주석에 「리포트가 클립보드를
    바꿀 수 있다」 를 적는다).」
- 합침(59d4eb26) — main 98028ae5(12-12 보안 긴급 판 — SPA 경로 탈출 · blob 1 초 거두기 · API 바인드 · nginx 신원 머리 비움 · postgres 127.0.0.1 ·
  cae00 §1-24). 충돌 둘(ReportsPanel.tsx · endpoints.ts)은 풀이 diff(hotfix1212 merge_guide) 그대로 — 결과 blob 이 풀이의 index 와 같다(a6c05ba6 ·
  206dea30). 관문 --release 초록(e2e 20 — 긴급 판의 test_report_blob_revoke 가 더해졌다).
  - 합침 뒤따름(6126de75) — main 의 test_nginx_identity_strip_1212(「코드가 읽는 X-Heax-* 는 nginx 도 비운다」)가 합친 판에서 빨갰다. 이 가지의 plat
    관문(12-03 D6)이 읽는 X-Heax-User-Plat · X-Heax-Plat-Proof 를 main 이 몰랐다(관문은 백엔드 시험으로 대응표 시험 하나만 돌려 못 잡았다). 소속 헤더와
    같은 꼴 · 같은 까닭(정상 증명은 게이트웨이가 :8700/:8701 에 직결)으로 세 location 에서 비우게 더했다(변이 3/3). 운영 반영은 nginx.sif 다시 굽기.
- 시험 구멍 T2 · T3(39e5cfb7) — test_cae_bridges 의 「싣지 못했다」 부정 단정을 줄기 「싣지 못했」 로(말투를 바꾼 뒤 늘 참이었다), 시스템 대응표
  시험이 도구 있는 줄의 mcp 칸과 web true 줄 note 의 다른 꼴(「웹 화면에는 없습니다」 · 「웹 화면이 아직 없어」)을 본다. 변이 4/4(옛 시험은 넷 다
  초록 — mut/f_table.md).
- allow-modals 빼기(33d39807) — ReportHtmlFrame 의 sandbox 는 `allow-scripts allow-downloads`(allow="clipboard-write" 그대로). 잰 것(크로미움 145 ·
  새 값) — 불러올 때 부른 prompt · confirm 은 창 없이 null · false, 손짓 alert 도 창 없이 돌아온다(콘솔 「Ignored call to 'alert()'. The document is
  sandboxed, and the 'allow-modals' keyword is not set.」). 구면 360 영상 — 이 크로미움은 mp4 를 녹화해(MediaRecorder video/mp4;codecs=avc1) 안내 창을
  아예 부르지 않고, mp4 를 못 하는 브라우저 흉내(isTypeSupported 가 mp4 에 false)에서는 webm 이 저장되고 안내 창만 버려진다(13 초 · 손짓 없는
  a.click 내려받기 — allow-downloads 가 받는다). e2e test_report_sandbox 가 셋 다 잰다(대화상자 듣개는 틀이 뜨기 전에 — 듣개가 없으면 playwright 가
  저절로 닫아 prompt 가 null 로 돌아와 막힌 것처럼 읽힌다).
- 클립보드 글(6209331c) — 화면 글에 「리포트가 클립보드를 바꿀 수 있습니다(틀 안을 누르면 「복사」 단추가 아니어도)」, 주석에 그 까닭과 토큰 사슬은
  1 초 거두기가 닫는다는 것. e2e 가 그 글과 「복사 단추가 아닌 글을 눌러도 쓴다」 를 잰다. allow="clipboard-write" 는 그대로(12-05 결정).
- R3 보안 머리(267e376e — 1단계) — app/shared/security_headers.py(순수 ASGI · 사용자 미들웨어 가운데 가장 바깥). 모든 응답 셋 · 문서(text/html 이고 /api/
  밖 — SPA index · 허브 서브패스 index.portal.html)에 CSP · Permissions-Policy, connect-src · img-src 는 Report-Only. 처리하지 못한 예외의 500 은
  ServerErrorMiddleware(더 바깥)가 내 오류 처리기가 같은 셋을 싣는다. 라우트가 같은 이름을 실었으면 그 값을 둔다(두 줄 · 덮어쓰기 없음).
  - 앞 측정(r3/framing.md) — 허브는 DynaForge 매니페스트 셋(proxy)을 새 탭(target=_blank)으로 연다(소스 · 떠 있는 _appId 묶음). 포털의 틀 —
    뷰어 카드(같은 원천 /apps/<앱>/… · sandbox allow-scripts — embed_url 이나 에이전트 CHAT_EMBED_PATHS(기본 StepForge)만, 우리 리포 embed_url 0) ·
    SSO 미리 태우기(허브 콜백만) · 패널(srcdoc) · 그림(같은 원천 SVG). 포털 문서 D10 「포털 · HEAX · 앱이 전부 같은 오리진」. 허브 길 GET — 8088 →
    Caddy → 8700 은 허브 쿠키 없이 forward_auth 401 에서 멈추고, 정문 nginx 가 nosniff · Referrer-Policy(strict-origin-when-cross-origin)를 덧붙인다
    (proxy_hide_header 없음 — 위쪽 CSP · XFO 는 지난다). 다른 원천의 틀에 넣는 길이 없어 지었다. StepForge 가 12-12 에 같은 머리를 걸었고 포털
    세션이 「같은 출처 뷰어 카드는 그대로 열린다」 를 확인했다(포털 받은 편지함 12-12 7절).
  - Report-Only 로 잰 것 — 관문 e2e 20(위반 모으기 플러그인 cspwatch — Browser.new_context 를 감싸 모든 문맥 · 틀에 securitypolicyviolation 듣개 ·
    콘솔 글)에서 위반 12 는 모두 시험 장치(test_report_blob_revoke 가 콘솔 문서에서 blob 을 fetch 해 거둠을 확인 → connect-src 보고 10 · 다른 원천
    HANG 그림 → img-src 보고 1 · test_report_sandbox 의 물려받기 확인 object → object-src 막음 1). 실제 리포트 표본 다섯(구면 hotspot 1.0 MB ·
    Test_001 6.1 · Test_005 6.8 · Test_006 48.3 · deep 6.7)을 콘솔 원본 틀에서 열어 탭 59 개를 모두 눌러 위반 0. 물려받기 탐침 — 리포트 틀의 다른
    원천 그림 · fetch 는 보고(걸면 막힘) · 콘솔 원천 그림은 통과(물려받은 'self' 는 콘솔 원천) · 리포트가 제 틀을 다른 원천으로 옮기면 frame-src 가
    막는다(chrome-error — R5) · 콘솔 문서의 클립보드 읽기는 Permissions-Policy 로 막힌다.
  - 2단계 — img-src 는 위반 0 이라 CSP 로 옮겨 걸었다. connect-src 는 Report-Only 그대로 — 측정이 덮지 못하는 콘솔 길(CAD 3D 뷰어 · three.js 0.170
    GLTFLoader 가 크롬에서 GLB 안 그림을 ImageBitmapLoader 의 fetch(blob:) 로 읽는다 · 'self' 는 blob: 을 받지 않는다 · 콘솔 문서 fetch(blob:) 는
    탐침에서 connect-src 위반)이 있어 값을 묻는다(forks Q1 — (가) 'self' blob: 권고). 실물 GLB 278 개는 그림 0, 실패 꼴은 텍스처만 null.
  - 3단계(Q1 결정 12-12 · 주 세션 전달) — 사용자 결정 「connect-src 'self' blob: 로 건다 — blob: 은 브라우저 안 주소라 바깥으로 보내는 길은 'self' 와
    같이 막히고, 그림 든 GLB 의 텍스처도 산다.」 로 connect-src 를 CSP 로 옮겼고, Report-Only 머리는 남는 지시어가 없어 뺐다. 새 e2e
    test_cad_viewer_texture — 그림(PNG) 넣은 삼각형 glb 와 합성 fe_cad 묶음(cad_bundle.check 통과)을 시험이 지어 구면 리포트에 붙이고 뷰어를 연다.
    glb 안 그림의 fetch(blob:) 가 200 · 로더의 「Couldn't load texture」 없음 · connect-src 위반 없음을 잰다(뷰어는 재질을 회색으로 갈아 끼워 그림이
    화면에 보이지는 않는다). ⑦ 은 다른 원천 fetch 도 enforce(TypeError 거절 · 망 사건 없음 — 막힌 그림만 requestfailed 'csp'). 콘솔 문서의 같은 원천
    fetch 는 200. blob 거둠 확인은 콘솔 문서에서 다시(connect-src 가 blob: 을 받는다).
  - e2e 에서 바꾼 것 — 클립보드 확인은 같은 원천 JSON 헬스 문서에서(콘솔 문서는 clipboard-read 를 머리로 끈다 — 권한을 줘도 막힘), HANG 그림은
    콘솔과 같은 원천 길로(다른 원천이면 img-src 가 요청 전에 막아 load 가 바로 온다), blob 거둠 확인 fetch 도 JSON 헬스 문서에서. 셋 다 시험 장치의
    길이고 제품 동작은 그대로다.
- R6 · R7 · R8(a8ae86cb) — 받기 숨은 틀(followLink)에 sandbox="allow-same-origin allow-downloads"(주소를 열기 전에 건다 · 스크립트 못 돎 · 같은 원천이라
  실패 글은 읽음), 원본 리포트 틀에 referrerpolicy="no-referrer"(리포트의 document.referrer 가 빈 값 — 콘솔 문서의 Referrer-Policy same-origin 으로는
  같은 원천 blob 이동이라 안 막힌다), 단면 SVG 내려받기 링크는 octet-stream blob 따로(그림은 svg 형 그대로). vitest followLink(sandbox 값 — 변이 3/3) ·
  e2e(틀 속성 · ref:empty · 링크 octet-stream · 그림 svg — 변이 5/5 — 받기 막힘 · 실패 글 못 읽음 · svg 형 링크 · referrer · 결정 4 글).
  같은 꼴 확인(고치지 않음) — ReportVisuals 의 SVG 내보내기(downloadBlob)는 누르자마자
  거둬 링크가 남지 않고, jobs/parts 의 svgBlobUrl 은 <img> 로만 쓴다.
- 정한 것(결정 문장 밖)
  - 보안 머리의 문서 판별은 「응답이 text/html 이고 경로가 /api/ 밖」 — /api 아래의 HTML(Swagger · 받기 오류 화면)은 문서가 아니다.
  - 라우트가 같은 이름의 머리를 이미 실었으면 미들웨어는 그 값을 둔다(두 줄 · 더 엄한 값을 덮기 없음 — 12-12 에는 그런 라우트가 없다).
  - 처리하지 못한 예외의 500 은 미들웨어보다 바깥에서 나가 오류 처리기가 같은 공통 셋을 싣는다.
  - Permissions-Policy 의 「따위」 는 보안 검토 R3 의 목록(clipboard-read · camera · microphone · geolocation · usb · serial · hid · payment ·
    display-capture)을 그대로 — clipboard-write 는 넣지 않았다.
  - Report-Only 측정에서 시험 장치가 낸 위반(시험의 blob fetch · 다른 원천 HANG 그림 · 물려받기 확인 object)은 제품 위반으로 세지 않았다. 장치는
    같은 원천 길 · JSON 헬스 문서로 옮겼다(제품 동작은 그대로).
  - img-src 와 connect-src 를 지시어마다 따로 — img-src 는 위반 0 이라 걸고, connect-src 는 측정이 덮지 못하는 콘솔 길이 있어 Report-Only 로 두고
    물었다(forks Q1 → 12-12 결정 (가) 'self' blob: — 3단계).
  - 합침 뒤따름 nginx plat 두 이름 — main 규칙(「코드가 읽는 X-Heax-* 는 nginx 도 비운다」)과 소속 헤더 선례를 그대로 적용했다(새 결정 아님).
- 못 잰 것
  - 허브 로그인 뒤의 실제 DynaForge 응답 머리(허브 길은 forward_auth 401 앞에서 멈춘다 — 허브 로그인은 남의 세션을 만드는 쓰기라 하지 않았다).
    Caddy · 정문 nginx 의 통과는 설정 소스와 401 응답의 통과로 갈음.
  - 실물 StepForge 의 그림 든 GLB(없다 — 합성 glb 로 실제 CAD 뷰어를 쟀다 · 3단계) · Firefox · Safari(GLTFLoader 는 거기서 <img> 길이라 img-src
    blob: 로 된다고 본다) · 운영이 https 인지(클립보드 문장).
  - 에이전트 서버의 실제 CHAT_EMBED_PATHS(남의 .env) — 넣더라도 같은 원천이라 frame-ancestors 'self' 를 지난다.
  - deep 리포트 표본은 plotly 를 cdn.plot.ly 에서 싣는다(script-src 는 걸지 않아 CSP 와 무관) — 폐쇄망에서는 원래 그려지지 않는다(이 판과 무관).
- 콘솔 검토 10차 뒤 고침(12-13 — 결정이 필요 없는 것)
  - T1 — 받기 틀 sandbox 를 문서에 붙인 뒤로 옮겨도 시험이 못 잡았다(브라우저는 붙어 이동할 때의 sandbox 를 쓴다 — 뒤에 걸면 첫 이동에 안 걸려 틀 안
    스크립트가 돈다 · 크로미움 · 파이어폭스 잼). vitest followLink 가 붙는 순간의 sandbox 값을 엿보고, e2e test_deck_ops 가 받기 길을 inline
    HTML(스크립트 · 실패 글)로 바꿔 스크립트는 안 돌고 실패 글은 읽히는지 잰다.
  - T2 — 보안 머리 미들웨어를 CORS 안쪽으로 옮겨도 시험이 못 잡았다. test_security_headers 가 CORS 사전 요청(허용 200 · 거절 400)의 답에 공통 셋을 잰다.
  - T3 — 관문 ③ 이 백엔드 시험을 대응표 하나만 돌았다(합친 판의 nginx 빨강을 못 잡은 자리). ③ 에 test_security_headers ·
    test_nginx_identity_strip_1212 · test_spa_fallback_1212 를 더했다 — DB 없이(KOORM_DATABASE_URL 을 닿지 않는 주소로 덮어 DB 시험은 건너뛰고
    platform/.env 의 dev DB 에는 닿지 않게).
  - T4(그대로) — e2e 에 크로미움 전용 낱말이 있다(test_report_blob_revoke 의 ERR_FILE_NOT_FOUND · test_report_sandbox 의 clipboard-read 권한 ·
    ⑦ 의 requestfailed 까닭 'csp'). 관문은 크로미움이라 그대로 둔다 — 파이어폭스로 돌리면 이 자리에서 빨강이다(검토 10차 잼).
  - test_section_compare 의 「JSON 헬스 문서에서 blob 을 읽는다」 까닭이 Q1 뒤 낡아 사실대로 고쳤다(시험 동작은 그대로).
- 콘솔 검토 10차 결정 셋 지음(12-13 — 문장 전체가 규격)
  - Q-a 「그림 blob 을 onLoad 뒤 바로 거둔다 — 그림은 그대로 그려지고 새 탭은 열리지 않는다(원본 리포트 1 초 거두기와 같은 꼴).」 — 새 공용 부품
    shared/components/BlobImg(붙을 때 주소를 짓고 onLoad 뒤 바로 거둠 · 다시 붙으면 같은 Blob 에서 새 주소)로 자리 셋을 옮겼다 — 단면 비교
    (MeshViewerPage — 내려받기 링크의 octet-stream 주소는 그대로) · jobs 그림 보기(svgBlobUrl → svgBlob · 닫았다 열면 새로 받음) · 캠페인 지도
    (imageUrl → imageBlob · sphereMapBlob · siteMapBlob · BlobImage). 리포트 결과 그림(mediaBlobUrl)은 래스터만이라(mediaMime 에 svg 없음) 그대로 —
    새 탭에서도 스크립트가 없다. 시험 — vitest BlobImg 3(onLoad 거둠 · 다시 붙으면 새 주소 · Blob 바뀜) · e2e 자리 셋(그림이 그려지고 그 주소의 새 탭은
    ERR_FILE_NOT_FOUND — conftest blob_img_revoked · 단면 비교는 창 크기를 바꿔도 같은 그림 · jobs 는 닫았다 열면 다른 주소).
  - Q-c 「틀이 떨어지는 갈래에서 리포트 주소를 비워, 다시 누르면 새로 열리게 한다.」 — ReportBody 가 리포트 질의 실패(오류 상자)로 틀이 빠지면 주소를
    비운다. e2e test_report_frame_after_error(검토 탐침 test_probe_remount 를 옮김 — 「다시 시도」 뒤 틀 없음 · 다시 누르면 새 주소로 그려짐).
  - Q-b 「우리 값은 그대로 두고, 허브 길에서는 포털 값이 이긴다는 사실을 포털에 알린다.」 — 코드 없음(운영 확인 거리의 첫 줄에 사실).
- 결정 Q2 지음(12-13 — 문장 전체가 규격) 「단면 비교와 같은 octet-stream 「SVG 내려받기」 단추를 캠페인 지도 둘(구면 위험도 · 부분충격 자리)에 단다.」
  - ⚠ 아래 링크 꼴 · mapFileName · svg_download_link 은 같은 날 Q3 로 바뀌었다 — 지금 꼴은 다음 줄의 Q3.
  - BlobImage(campaigns/parts)가 download(파일 이름)를 받으면 그림 아래에 같은 Blob 을 octet-stream 주소로 따로 건 「SVG 내려받기」 링크를 둔다(단면
    비교와 같은 꼴 · 글 — 그 주소는 그림이 바뀌거나 떨어질 때 거둔다). 파일 이름은 mapFileName(labels) — 캠페인 이름 · 지도 종류(구면위험도 ·
    부분충격자리) · 지표(· 무리 · 부품)를 _ 로 잇고 .svg, 파일 이름에 못 쓰는 글자 · 빈칸은 _ , 빈 조각은 뺀다.
  - 잰 것(scratch 탐침 · 크로미움) — 링크를 누르면 download 속성의 이름으로 받는다. 새 탭으로 열면 문서로 그려지지 않고 내려받지만
    이름은 blob 주소의 UUID 다 — File 로 지어도 같다. 그 길의 이름은 링크로는 못 고친다(갈림길 Q3 — 주 세션에 올림).
  - 시험 — vitest mapFileName · e2e test_campaigns(구면 · 자리 지도 둘 — download 이름 · 새 탭은 내려받기 · blob 형 octet-stream · 받은 파일
    이름 · svg 내용, 자리 지도 그림도 그린 뒤 거둠 — conftest svg_download_link). 대응표(ui_coverage.json) 두 줄 note 에 「SVG 내려받기」. _PARITY 는
    그대로(캠페인 분석 줄의 web · 도구가 같다).
- 결정 Q3 지음(12-13 — 문장 전체가 규격) 「누를 때만 주소를 짓고 받은 뒤 바로 거두는 단추로 바꾼다(리포트 그림 내려받기와 같은 꼴) — 새 탭 길이
  없어 UUID 이름이 생기지 않고 살아 있는 주소도 남지 않는다. 「단면 비교와 같은」 을 지키려고 단면 비교의 내려받기도 같이 바꾼다.」
  - 정본 shared/lib/download — downloadBlob(ReportVisuals 에 있던 것을 옮김 · 리포트 그림 PNG · SVG 내보내기도 이것을 쓴다 — 동작 같음) ·
    svgFileName(campaigns 의 mapFileName 을 옮김 — 두 번째 소비자 단면 비교). 세 자리(구면 위험도 · 부분충격 자리 · 단면 비교)의 「SVG 내려받기」
    는 단추 — 누르면 octet-stream Blob 으로 downloadBlob, 모양 · 글은 그대로. 단면 비교 이름은 단면 · 덱 A · 덱 B · 축 · 위치(유효 숫자 넷 — 엔진
    summary.at)로 바뀌었다(예전 section_z.svg).
  - 시험 — vitest download(누를 때 짓고 · 붙이지 않은 링크로 받고 · 그 자리에서 거둠 · 이름 셋) · e2e test_campaigns 지도 둘 · test_section_compare
    (conftest svg_download_button — blob 링크 없음 · 눌러 받은 이름 · svg 내용 · 누를 때 지은 주소 하나가 octet-stream 이고 거둬졌으며 콘솔 fetch 도
    실패). 대응표 ui_coverage.json note 셋(구면 지도 · 자리 지도 · mesh_section_figure)에 「SVG 내려받기」 단추.
  - 같은 꼴 사본(고치지 않음) — endpoints.downloadJobDiagnostics(바로 거둠) · SphereGlobe3D 의 3D PNG(2 초 뒤 거둠)도 링크 누르기로 받는다.
- 콘솔 검토 11차 고침(12-14 — 통합 integrate-1213 위 검토의 콘솔 몫 · 다시 검토하지 않고 관문으로만 잰다)
  - D1(Q-a 결과에 못 미침) — BlobImg 가 onError 에서도 바로 거둔다. 그리지 못한 Blob(XHTML 뿌리)의 주소가 살아 새 탭에서 콘솔 원천 문서로 열려
    스크립트가 토큰을 읽었다(두 브라우저). e2e test_section_figure_failed(검토 탐침 test_rv11_failed_img 를 옮김 — XHTML 뿌리 · 스크립트 든
    SVG · 깨진 XML 셋 다 거둠 · 새 탭 ERR_FILE_NOT_FOUND · 토큰 표지 없음) · vitest onError 항 · conftest blob_img_revoked(drawn=False).
  - D2(Q-c 경합 갈래) — 받기(openHtml)가 오류 상자 뒤에서 끝나 주소가 다시 서면 1 초 뒤 거둬져 「다시 시도」 에 빈 틀이 붙었다. 비우는 효과의
    의존을 [frameDropped, htmlUrl] 로 두고 frameDropped && htmlUrl 이면 비운다. e2e test_report_frame_after_error 둘째 항(검토 탐침
    test_rv11_qc_race 를 옮김 — 받기를 붙잡아 두고 질의 실패 → 받기 끝 → 다시 시도 뒤 틀 0 · 다시 누르면 그려짐).
  - D4(결정 12-14 「ReportPage 에서 리포트마다 본문 부품을 새로 붙이게(`key={r.id}`) 하고, 재현 탐침을 e2e 로 옮긴다.」) — 리포트 화면이 같은
    세션의 캐시된 다른 리포트로 옮겨도 본문을 그대로 두어 앞 리포트의 원본 틀이 남았다(크로미움). e2e test_report_page_switch(검토 탐침
    test_rv11_report_switch 를 옮김 — A 원본을 연 뒤 B 로 돌아가면 틀 0 · 다시 누르면 B 원본).
  - 통합 일꾼 몫(이 가지에서 안 함) — core argbuild 해요체 글 넷 · test_plm_sync 빈 부정 단정.
- 운영 확인 거리(§1-25 에 옮길 것)
  - 모든 응답에 nosniff · X-Frame-Options SAMEORIGIN · Referrer-Policy same-origin, 콘솔 문서에 CSP `frame-ancestors 'self'; frame-src 'self' blob:;
    object-src 'none'; base-uri 'self'; form-action 'self'; img-src 'self' data: blob:; connect-src 'self' blob:` ·
    Permissions-Policy(clipboard-read · camera · microphone · geolocation · usb · serial · hid · payment · display-capture 끔).
    Content-Security-Policy-Report-Only 머리는 없다. 운영 노드에서 `curl -s -o /dev/null -D - http://127.0.0.1:8700/` 로 본다(`curl -sI` 는 HEAD 라 405 JSON 이
    와 문서 머리 — CSP · Permissions-Policy — 가 안 보인다 · 콘솔 검토 10차 D2)(허브 길은 정문 nginx 가 Referrer-Policy strict-origin-when-cross-origin 을 한 줄 더 붙여 그
    길에서는 그 값이 이긴다 — 깨지지는 않는다). 우리 값은 그대로 둔다 — 허브 길에서는 포털 값이 이긴다는 사실을 포털에 알린다(사용자 결정 12-13 Q-b · 알림은 주 세션).
  - 원본 리포트 틀 — sandbox `allow-scripts allow-downloads`(12-04 긴급 판의 allow-popups · 12-05 의 allow-modals 둘 다 없음) · allow
    `clipboard-write` · referrerpolicy `no-referrer`. §1-23 확인 표의 `allow-scripts allow-downloads allow-popups` 는 이 판에서 바뀐다. 리포트가 띄우던
    알림 · 확인 · 입력 창은 열리지 않는다(구면 360 영상 저장은 된다).
  - nginx.conf 가 plat 증명 두 이름(X-Heax-User-Plat · X-Heax-Plat-Proof)도 비운다 — 운영 노드에 이 nginx 가 있으면 nginx.sif 다시 굽기(§1-24 ④ 와
    같이).
  - connect-src 는 'self' blob:(10차 forks Q1 결정 12-12) — CAD 뷰어의 그림 든 glb 텍스처 읽기(fetch(blob:))가 된다. 리포트 틀(물려받음)에서 다른
    원천으로 보내는 그림 · fetch 는 막힌다.
