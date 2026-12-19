# DF-RL1 ~ DF-RL8 — 있는 것 · 모자란 것 · 크기 · 위험(초안 · 2026-12-12 · 읽기만 한 조사)

> 읽은 판 — C++ `cpp-int-1203`(8d486ed5 — 경로 앞 `src/` · `include/`) · `cpp-mesh-1204`(513a6030) · 파이썬 `py-int-1203`(1eaa9b7e — 경로 앞 `platform/backend/app/` 를 줄여 `app/`) ·
> MCP `platform/mcp_server/server.py`(도구 135). 줄 번호는 그 판의 것이다 — 두 작업 트리는 다른 일꾼이 고치는 중이라 지을 때 다시 본다.
> 크기 — 작음(하루 안 · 한 갈래) · 중간(며칠 · 두 갈래) · 큼(한 주 안팎 · 적대적 검토 필요). 어림이다.

## 한눈 표

| 항목 | 이미 있는 것(파일:줄) | 모자란 것 | 크기 | 위험 |
|---|---|---|---|---|
| **DF-RL1** 파생 세션 · 계보 | `linked_cad` 칸 `app/models.py:89` · `LinkedCad` `app/modules/sessions/schemas.py:54-59` · PATCH `sessions/routes.py:133-178` · 세션끼리 복사 `sessions/routes.py:282-331`(파일마다 `meta.imported_from`) · 서버 쪽 덱 복사 꼴 `modules/auto/drop.py:200-213` · 적용 op `src/assembly/CarryoverApply.cpp:440` · 원천 `modules/auto/services.py:128-153` · 사건 `session.created` `modules/changes/services.py` | 세션 계보 칸(이관 0035 — `derived_from` JSONB) · 파생 연산(REST + MCP — 새 세션 · 덱 닫힘 복사 · 묶음 보관 · 적용 잡 · 산출을 입력 덱으로 · 같은 열쇠면 같은 세션) · 새 파일 종류 `carryover`(kind 에 CHECK 없음 — 이관 불필요) · 계보 읽기 도구 · 원천 줄의 계보 · 초안 칸 · 잡 결과 요약 자리(Job 에 구조 결과 칸 없음) · 콘솔 화면 | 중간 ~ 큼 | 잡 산출은 늘 그 잡의 세션에 쌓인다(`app/worker/runner_loop.py:863`) — 새 세션에서 잡을 돌려야 「앞 세션 그대로」 · 주인 · 과제 칸 · 인클루드(answers 6) · 같은 개정에 세션 여럿 |
| **DF-RL2** 자리로 다시 잇기 | 거절 자리 ⑦ `CarryoverApply.cpp:1241-1420`(node_ref · elem_ref · part_ref · ref_unscanned · contact_side `:1358-1379` · set_member · set_unresolved) · 나눔 ⑥ `:1183-1239` · 정본 `include/parser/NodeRefs.h` · `IdRefs.h:12-40` · 공차 절점 짝 `src/commands/rebind.cpp:436-480` · 요소 짝 `:539-570` · 세트 풀기 `ct_setMembers` · 품질 관문 `CarryoverApply.cpp:2010-2054` · 변 길이 `modelmeta` edge_len · 정본 넓히기(요소 죽임 `998a9b89` · 족 가르기 `68e92c2d` — `cpp-mesh-1204`) | 옵션 둘 읽기(`rebind` · `shared_nodes`) · 새 조각 겉면 뽑기 · 절점 격자 색인 · 세그먼트 투영(거리 동률 안 법선) · 요소 중심 · 영역 덮기 · 세트 다시 쓰기(목록 꼴만 — 방언은 거절 유지) · 대표 절점(CNRB · SPC · 이력 · 하중 · 좌표 절점) · `follow` + 이웃 품질 관문(최소 야코비안 비 — 지금 없음) · 보고 칸(엔티티마다 거리 · 못 이은 것 · 정책) | 큼 | 기본값은 11-07 그대로(옵트인) · 조용히 틀린 덱(11-07 적대적 검토가 이 op 에서 열하나를 찾았다 — 검토 필수) · 인클루드 안 세트는 `include_edit` 거절 유지 · `CarryoverApply.cpp` 를 다른 갈래가 고치는 중(다음 바이너리 판 합침 뒤 — 메모리 pending-binary-branch) |
| **DF-RL3** 레시피 덱 반쪽 | 파트 두께 · MID · 재질 · 접촉 짝 `src/commands/modelmeta.cpp:1102` · `:1155-1165` · 접촉 · 세트 파서 `src/commands/contact_helpers.*`(ct_parseContacts · ct_parseSets — 쪽 · 걸린 꼴을 읽는다) · CNRB 볼트 알아보기 `cnrb2solid` · `cnrb2spring` · StepForge `added[].suggestion`(우리 리더는 객체인지만 — `src/parser/CarryoverPlan.cpp:567`) · 이월 새 파트는 조각만 넣고 물성은 사람 몫(매뉴얼 §52.3) | 레시피 산출(계약 §3 `deck` 반쪽 · 판째 자리) · 연결 알아보기(낱말 — answers 3) · 쓰는 자리 (가) 새 파트 — 파트 세트 접촉은 PID 더하기 · 세그먼트 접촉은 새 겉면 세그먼트 · 볼트 · 점용접은 구멍 · 플랜지 알아보기 (나) 다시 지은 파트의 연결 — 같은 자리는 DF-RL2 가 잇고 옮긴 구멍은 피처 옮김 값이 필요 · 판정 기억(연결) | 큼 | 근거 없이 붙이면 물리가 바뀐다 — 신뢰도 · review 필수 · StepForge `role` 낱말 미정 · 옮긴 구멍 다시 짓기는 `tie` 와 같은 무게 |
| **DF-RL4** 모프 기저 적용 | 변위장 이진 리더 `src/parser/CarryoverPlan.cpp:228-289` · 구조 `include/parser/CarryoverPlan.h:164-170` · 모프 적용(절점 전부 · 2차 중간절점) `CarryoverApply.cpp` ⑩ `:1654~` · 품질 관문 `:2010-2054` · 지문 `util/Sha256` · 임시 → 바꿔 넣기 `staged_write` | 기저 머리 리더(계약 §8) · 여러 기저의 선형 합 · `valid` 검사 · 일괄(후보 N → 덱 N · 이름 = 값 지문 · 같은 지문 건너뛰기) · `pids` 밖 절점 거절 · 나눔 정책(answers 7) · 후보마다 보고(최대 변위 · 뒤집힘 · 최소 비) | 중간 | 선형 가정 범위(StepForge `valid` · `nonlinearity`) · 기저 덱 sha 가 다르면 거절 · 변위장 unit 은 mm 만(`CarryoverPlan.cpp:271`) |
| **DF-RL5** 덱 변수 · 일괄 | `matdb` · `matswap` · `applyfold`(`src/commands/applyfold.cpp:124-182` · 변환 `:288`) · `contact` modify `src/commands/contact.cpp:991-1060` · 변형 op 칸 · 검사 `src/assembly/AssemblyConfigReader.cpp:1998-2228` · warpage `ModelAssembler.cpp:11564-11569` — 자세히는 params.md | 셸 섹션 두께 op · 질량 op(없음 — `src` grep) · 접촉을 ID · 제목으로 지목 · applyfold 군 밖 나눔 검사(`:258-274` 는 군끼리만) · 일괄 op(answers 4) · 인자 단위 · 범위(카탈로그에 칸 없음) · §7 `choices` · `target` 꼴 · 「무엇을 변수로 받나」 읽기 | 중간 ~ 큼 | pyKooCAE PK-RL4 와 같은 변수가 두 곳(answers 4 · 5) · 초기응력 op 은 덱 + 응력(`dynain_embed`) · 번호 바뀌는 op 섞임을 막아야 |
| **DF-RL6** 평가 · KPI | 자동 낙하 사슬 `modules/auto/drop.py`(프로필 `:39` · 확인 `:135-171` · 제출 `:181~` · 결과 `:431-452` · 수치 `:394-428` · 판정 `:455-509`) · 캠페인 기준값 · op `stcx_fullangle_drop`(방향 수 · 코어 · 메모리 · 시간) · `postprocess` 예약 · 단위 환산 `_STRESS` | 덱 묶음 제출(지금은 세션 덱 하나) · 단일 낙하 · 자세 프로필(stcx 가 받는지 확인) · §7 `kpis` 꼴(이름 `axis:partN` 의 쌍점 `:503` · 경계 `:500`) · 평가 비용(core_h) | 주인에 달림(answers 5 — (가)면 작음 · (나)면 큼) | pyKooCAE 와 겹침 · stcx 자원(방향 26 × 후보) · 운영 스위치 셋(KOORM_AUTO_*) |
| **DF-RL7** 요약 · 한 번 부르기 | 적용 보고 `include/parser/CarryoverPlan.h:277-293`(매뉴얼 §52.8) · 상태 다섯 낱말(`drop.py` TERMINAL) · MCP 표지 `server.py:142-149` · 구조 결과(C7) | 요약 꼴(1,500 자 — answers 8) · 거절 쪽 보기(20 줄 + next_cursor) · 파생 = 잡 하나 + 상태 한 번(상태가 요약을 싣는 칸) · K5 실측 | 작음 ~ 중간 | 계약 상한과 「거절 앞 20」 이 실측으로 부딪힌다(1,995 자) |
| **DF-RL8** 핫스폿을 덱 번호로 | `report_hotspots` `server.py:3667` · `app/modules/reports/services.py:1239` · deep 군집 칸 `app/reports/parser.py:1055-1068`(peak_element_id · peak_time · center · stress_max) · sphere `:1203~`(압축본엔 peak_element_id 없음 — compact_note) · 캠페인 자리 `app/modules/campaigns/hotspots.py`(결과 틀 + 이동값) | 계약 §9 꼴(덱 ref · pid · elem · 덱 틀 xyz · quantity · unit · time_ms · run) · sphere 의 요소 번호(생성기 — KooD3plotReader) · 요소 번호 → 덱 처음 자리 중심 · 리포트 → 덱 ref 잇기(자동 실행 inputs sha256 · 세션 파일) · quantity 낱말(PK-RL3 와 같이) | 중간 | sphere 각도 런의 좌표 틀(roll · pitch · yaw 회전 여부) 미확인 · stcx 가 덱 번호를 그대로 쓰는지 미확인 |

## 항목마다 덧붙임

### DF-RL1
- 파생 연산의 차례(권고 꼴 — answers 1 (나) · 6 (가)를 고르면) — ① 같은 열쇠(앞 세션 덱 sha256 · 계획 sha256 · 옵션)의 파생이 있으면 그 세션을 돌려준다
  ② 새 세션(주인 · 보이기 · task_key = 앞 세션 · dev_rev = 준 값 또는 앞 세션 · linked_cad = 준 값 · `derived_from{session_id, plan_key, step_forge_project, at, by, state}`)
  ③ 앞 세션의 덱 닫힘을 서버에서 복사(상대 경로 그대로 · 지문 대조 — `drop.py:208-213` 꼴) ④ 묶음을 `carryover/<plan_key>/` 에 스트림으로(지문 대조)
  ⑤ 새 세션에서 `apply_carryover_plan` 잡(옵션 `rebind` · `shared_nodes`) ⑥ 성공이면 산출 덱을 `input`, 복사한 옛 덱 · 인클루드는 `carryover`(인클루드 덱은 펼친 한 파일 — answers 6)
  ⑦ 거절이면 세션 state = failed · 보고 · 요약 — 앞 세션은 손대지 않는다.
- 상태 낱말은 계약 §5 그대로 — queued · running · done · failed · blocked(사람 입력 — review 남은 초안은 done + draft 표시로 할지 blocked 로 할지는 포털과 맞춘다).
- 원천 줄 — `auto_changes` item 에 `links.derived_from`(세션 id) · `ready.draft` 를 더하면 포털 자동 파이프라인 계약 v1.2 거리다(포털 HB-RL2).

### DF-RL2
- 실측(answers 2) — 절점 짝은 메시 간격, 겉면 투영은 형상 바뀜을 잰다. 셈을 갈라 허용 거리를 따로 두는 것이 권고다.
- 바꿔 넣는 PID 의 `*INITIAL_STRESS_*` · 요소 죽임 카드는 자리로 옮길 뜻이 없어 `geometric` 에서도 거절한다(목록).
- `_GENERATE` · `_GENERAL` 세트 · 정본이 칸 뜻을 단정 못 한 자리(`ref_unscanned` · `not_checked`)는 지금처럼 거절한다 — 옵트인이 거절 범위를 넓히지 않게.
- 지을 자리 — 정본 표(`NodeRefs` · `IdRefs`)가 이미 칸 자리를 아니까 「읽기」 는 다시 쓰고, 새로 짓는 것은 「짝 찾기 + 카드 다시 쓰기」 다. `rebind.cpp` 의 공차 짝(같은 파트 제목 안 · 하나일 때만)은 새 조각에는 「같은 PID 의 새 절점」 으로 바꿔 쓴다.

### DF-RL3
- 덱 반쪽은 `modelmeta` 를 넓히는 길(옵션 하나 — `recipe: true`)과 새 op 길이 있다 — 이름 · 자리는 지을 때 확인한다. `modelmeta` 는 이미 인클루드 닫힘 · 재질 DB 짝을 읽는다.
- 새 파트(add)의 근거 — StepForge `suggestion.deck_pid`(꼴 · 크기 닮음 — `carryover.py` _suggest)가 지금 있는 유일한 근거다. 예제 판의 새 파트(BOSS_NEW)는 `deck_pid` 가 null
  (닮은 옛 파트가 덱에서 지워짐 — `removed_in_deck: true`)이라 붙일 근거가 없다 → review 가 맞는 사례다.

### DF-RL4 · DF-RL5
- 권고(answers 4 (ㄱ)) — 두 항목을 한 C++ op 으로 짓는다. E2E-3 이 기저와 덱 변수를 한 후보에 섞는다.
- 일괄 덱 이름 = 값 지문(§7 — 후보 id 와 같은 셈). 같은 지문의 덱이 이미 있으면 다시 짓지 않는다(계약 §0-5).
- 「무엇을 변수로 받나」 를 LLM 이 한 번에 읽게 — 덱을 읽어 변수 후보(셸 PID · 접촉 · 재질 · 파트 묶음)를 20 줄 쪽으로 내는 읽기 도구가 있으면 토큰이 준다(설계 공간 짓기의 첫 걸음).

### DF-RL6
- 지금 `auto_result` 수치 이름 — `peak_stress` · `peak_acceleration` · `successful_runs` · `failed_runs` · 판정 `axis:partN`(쌍점) · 값 단위는 리포트 단위계에서(`drop.py:394-428`).
- 계약 §7 의 `cost.core_h` — 지금 프로필은 코어 수만 낸다(`profiles` — 분은 null). 실측 코어 시간은 Slurm 회계(KooSlurm)에서 와야 한다.

### DF-RL8
- 권고 — xyz 는 리포트 중심이 아니라 덱의 그 요소 처음 자리 중심으로 다시 잰다(덱 틀이 정해지고 각도 회전 문제가 사라진다). 요소 번호가 없는 sphere 압축본은 생성기(KooD3plotReader)가
  `peak_element_id` 를 싣게 청하거나(PK-RL3 와 같은 자리) 그 전에는 「요소 없음 · 중심만(결과 틀)」 으로 정직하게 낸다.
