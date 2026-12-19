# CAD 개정 따라가기 · 설계 반복 — DynaForge 몫 DF-RL1 ~ 8(2026-12-12 · 설계 조사 초안)

> 리포로 옮김(12-19) — 체크리스트 `cad-revision-loop-1212.checklist.md` · 맥락 `cad-revision-loop-1212.context-notes.md` · 답 `…answers.md` · 변수 `…params.md` · 모자란 것 `…gap.md`.
> 보낸 쪽 hwaxportal-71(포털 main 40d6a68a). 정본 계약은 포털 리포 `docs/cad-revision-loop/contract.md` v0.1, 요청서는 같은 폴더 `requests/dynaforge.md` —
> 여기 옮기지 않는다. 갈림길 여덟의 답은 `cad-revision-loop-1212.answers.md`(12-12 사용자 확인 · 포털 회신), 변수 칸은 `…params.md`, 있는 것 · 모자란 것은 `…gap.md`.

## 0. 조건

- 사용자 결정(2026-12-12) — 지금 판(미완료 전부 + 콘솔 UX)을 먼저 올리고 그다음 DF-RL 을 짓는다. 설계 조사(읽기만)는 지금 나란히 하고, 답 초안은 여쭌 뒤 포털에 회신한다.
- 짓기 시작 조건 — `answers.md` 의 P1 갈림길(1 · 6 · 2 · 7 · 8 · 3)이 정해지고, C++ 는 다음 바이너리 판(cpp-int-1203 + cpp-mesh-1204 + d14-1205)을 합친 뒤다
  (메모리 pending-binary-branch — 같은 파일 `CarryoverApply.cpp` · `IdRefs` 를 그 갈래들이 고친다).
- 경계 합의 그대로 — 덱 바이트는 우리, 형상은 StepForge, 두 앱은 파일로만 주고받고 옮기는 것은 허브다(RL-D2).
- 11-07 결정(나눠 쓰는 절점 · 바꿔 넣거나 지우는 PID 를 절점 · 세그먼트 · 요소로 가리키는 참조는 거절 + 목록)은 **기본값**으로 남는다. 새 동작은 옵트인이다(RL-D4).
- 맞물림 — StepForge SF-RL1 · 2(덱 등록 · 자동 걸기) · 포털 HB-RL1 · 2(파일 옮기기 · 개정 이월 단계). DF-RL4 의 기저 꼴은 SF-RL9 와 함께 정한다.
- 가지 · main · Drive 는 우리 규칙대로, 운영(cae00) 반영은 다음 운영 회차에 맞춘다.

## 1. 지금 꼴(대 본 것 — 자세히는 gap.md)

- 이월 적용 `apply_carryover_plan`(판 1 · 2)은 단단하다 — 사전 검사 전부 아니면 전무 · 거절해도 보고 · 임시 파일 → 바꿔 넣기 · 되읽기 대조 · 품질 관문(뒤집힘).
  거절 낱말 53 가지 가운데 DF-RL2 가 풀 것은 ⑦ 의 참조 갈래(node_ref · elem_ref · contact_side · set_member)와 ⑥ 의 shared_nodes 다.
- 공차로 잇는 길은 `rebind_entities_after_remesh` 의 `tolerance`(절대값 · 같은 파트 제목 · 하나일 때만) 하나다. 세그먼트를 겉면에 투영하는 셈은 없다.
- 세션에는 `linked_cad` · `task_key` · `dev_rev` 가 있고 계보 칸은 없다. 잡 산출은 늘 그 잡의 세션에 쌓인다. 자동 원천은 입력 덱이 하나일 때만 돈다.
- 덱 변수 — 재질(matdb · matswap) · 강체 옮김(applyfold) · 접촉 마찰(contact modify — 순번 지목) · 변형 op 칸이 있다. 셸 섹션 두께 · 질량 더하기 op 은 없다. 일괄 길도 없다.
- 결과 봉투(`auto_result`) · 핫스폿(`report_hotspots`)은 있고, 계약 꼴(이름 규칙 · criterion · 덱 틀 · 요소 번호)과 몇 군데 어긋난다.

## 2. 설계(권고안을 고른다고 놓은 꼴 — 다른 선택지면 바뀌는 곳을 괄호로)

### P1 — 개정 따라가기(사람 · LLM 없이 끝까지)

**2.1 파생 세션 · 계보(DF-RL1 — 파이썬 · MCP · 콘솔)**
- 데이터 — 이관 0035 `sessions.derived_from` JSONB `{session_id, plan_key, step_forge_project, at, by, state}`(state — done · draft · failed). 새 파일 종류 `carryover`
  (kind 에 CHECK 가 없어 이관 없이 값만).
- 연산 — REST `POST /sessions/{id}/derive`(multipart — plan.json + 동반 파일 · 칸 linked_cad · dev_rev · name · rebind · shared_nodes) → `{session_id, job_id, state}`.
  차례 — ① 같은 열쇠(앞 덱 sha256 · 계획 sha256 · 옵션)면 그 세션 ② 새 세션(주인 · 보이기 · task_key 는 앞 세션 · dev_rev 는 준 값 또는 앞 세션) ③ 덱 닫힘 서버 복사
  ④ 묶음을 `carryover/<plan_key>/` 에 스트림으로 · 지문 대조 ⑤ 새 세션에서 적용 잡 ⑥ 산출 덱을 `input`, 옛 덱 · 인클루드는 `carryover`(인클루드 덱은 펼친 한 파일)
  ⑦ 거절이면 state failed · 보고 · 요약 — 앞 세션은 손대지 않는다. (answers 1 (가)면 묶음은 앞 세션 자리에서 받는다 · 6 (나)면 펼치지 않는다 · 6 (다)면 주인이 부른 신원.)
- 읽기 — `GET /sessions/{id}/lineage`(앞뒤 세션 · 계획 열쇠 · 상태 · 20 줄). 원천 줄 `auto_changes` 에 `links.derived_from` · `ready.draft`(포털 계약 v1.2 확인 뒤).
- MCP — 파생(`_ADD_OUT` · 같은 열쇠면 같은 결과라 idempotentHint) · 계보(`_READ`). 이름은 지을 때 확인(answers 이름 후보).

**2.2 자리로 다시 잇기(DF-RL2 — C++)**
- `apply_carryover_plan` 옵션 — `rebind: refuse | geometric`(기본 refuse) · `rebind_tol`(선택 · 덮기) · `shared_nodes: refuse | follow`(기본 refuse — `tie` 는 answers 7 권고대로 뒤로).
- ⑦ 에서 거절 대신 짝 찾기 — 절점(새 조각 절점 격자 색인 · 새 변 p50 × 1.0 안의 가장 가까운 것) · 세그먼트(새 겉면 투영 · 거리 동률 안 법선 45°) · 요소(중심 · 영역 덮기)
  · 대표 절점(CNRB · SPC · 이력 · 하중 · 좌표 절점). 세트는 목록 꼴만 다시 쓰고 방언(`_GENERATE` · `_GENERAL`) · 칸 뜻 모르는 자리는 지금처럼 거절. (answers 2 다른 선택지면 허용 거리 셈만 바뀐다.)
- ⑥ `follow` — transform · morph 줄의 나눠 쓴 절점을 움직이는 쪽으로, 이웃 요소에 품질 관문(뒤집힘 + 최소 야코비안 비 — 새로). remesh · delete 줄은 거절 그대로.
- 보고 — `rebind[]{keyword, line, pid, kind, before, after, max_mm, refused[]}` · `shared[]` · 쓴 정책. 계약 §6 「엔티티마다 옮긴 거리 · 못 이은 것 · 쓴 정책」.

**2.3 모델링 레시피 덱 반쪽(DF-RL3 — C++ 산출 · 파이썬 보관)**
- 산출 — 계약 §3 `deck` 반쪽(PID 마다 secid · section · t_mm · mid · mat · contacts[id · type · side · via · set] · connections[type · count · rule]). `modelmeta` 를 넓히거나 새 op(이름 확인).
- 연결 알아보기 — answers 3 의 낱말(권고 (나) 열한 + other)을 키워드 족으로.
- 쓰는 자리 — (가) 새 파트 — 파트 세트로 건 접촉에 PID 를 더하고 재질 · 섹션은 근거 파트(`suggestion.deck_pid` — role 이 오면 role)의 것을 쓴다(꼴이 같을 때) · 근거 · 신뢰도를 보고에 ·
  못 정하면 review. (나) 다시 지은 파트의 연결은 2.2 가 같은 자리로 잇고, 옮긴 구멍은 review.
- 판정 기억(재결속 · 연결) — DB 표(판째 · 은퇴) — answers 3 (ㄱ). P1 끝에 짓거나 P2 로 미룬다(사용자 확인).

**2.4 요약 · 한 번 부르기(DF-RL7 — 파이썬)**
- 파생 요약은 보고 JSON 에서 파이썬이 짓는다(C++ 변경 없음) — 계약 §2 꼴 + 재결속 수 · 거절은 낱말별 묶음(answers 8 (가)) · 1,500 자 안.
- 거절 줄은 `view="refusals"` 쪽 보기(20 줄 + next_cursor · 한 줄 120 자). 파생은 잡 하나 + 상태 한 번 — 상태 응답에 요약을 싣는다.

### P2 — 빠른 반복(메시 번호 그대로)

**2.5 기저 · 덱 변수 한 op(DF-RL4 + DF-RL5 — C++ · answers 4 (ㄱ))**
- 입력 — 기준 덱 · 변수 정의(계약 §7 꼴 + 기저 머리 파일 §8) · 후보 값 묶음 N · 산출 폴더 · 보고.
- 꼴마다 — morph_basis(선형 합 · `valid` 밖 거절 · `pids` 밖 절점 거절) · shell_t(섹션 사본 · 요소 두께 카드 PID 거절) · mat(matdb 엔진) · rigid(강체 변환 + 군 밖 나눔 검사) ·
  contact(ID · 제목 지목 · FS 0 이상) · add_mass(`*ELEMENT_MASS_PART`) · op_param(변형 op 칸 — 번호 바뀌는 op 은 거절).
- 지키는 것 — 후보마다 품질 관문 · 절점 · 요소 번호 집합이 기준과 같음 · 이름 = 값 지문 · 같은 지문은 건너뜀 · 덱을 한 번만 읽음. CLI SIF 에서도 같은 op.
- 플랫폼 — 산출은 `variants/<일괄 열쇠>/<값 지문>.k`(종류 `variant`) · 후보를 세션으로 올리기 · 변수 후보 읽기(덱에서 셸 PID · 접촉 · 재질 · 파트 묶음을 20 줄 쪽으로). (answers 4 (나)면 자식 세션.)

**2.6 평가 · KPI(DF-RL6 — answers 5)**
- 권고 (가) + (ㄱ) — 연구의 평가는 pyKooCAE KCR. 우리는 `auto_result` 에 계약 §7 `kpis` 객체를 더한다(이름 `axis_partN` · `criterion {op: "<"}` — 판정 그대로).
- (나)를 고르면 — 덱 묶음 제출 · 단일 자세 프로필(stcx 가 자세 목록을 받는지 먼저 확인)이 우리 몫이 되고 크기가 큼으로 바뀐다.

### P3 — 결과 → 수정안의 재료

**2.7 핫스폿을 덱 번호로(DF-RL8 — 파이썬)**
- `report_hotspots` 에 계약 꼴 보기를 더한다(새 도구를 줄인다) — 덱 ref · pid · elem · xyz_mm(덱의 그 요소 처음 자리 중심) · quantity · value · unit · time_ms · run.
- sphere 압축본은 요소 번호가 없다 — 생성기(KooD3plotReader)에 청하고(PK-RL3 와 같은 자리) 그 전에는 「요소 없음 · 결과 틀 중심」 으로 정직하게 낸다.

### 콘솔 — MCP 없이도 되는 화면(사용자 앞 지시 「DynaForge UX 가 MCP 가 없어도 가능한 수준」)
- 세션 상세 「개정 따라가기」 패널 — 계보(앞뒤 세션 · 계획 열쇠 · 상태 · 초안 표시) · 묶음 끌어 놓아 파생(plan.json + 동반 파일) · 다시 잇기 정책 고르기(기본 refuse — geometric 은 까닭 한 줄과 함께) ·
  요약 · 거절 목록(쪽) · 다시 이은 엔티티 표(거리).
- 「설계 반복」 화면 — 덱에서 뽑은 변수 후보 표 → 변수 고르기 · 범위 · 값 표(목록 · 격자 · 붙여넣기) → 일괄 짓기 → 후보 표(값 · 상태 · 최대 변위 · 품질) → 후보를 세션으로 올리기.
  평가 주인이 정해지면 제출 · KPI 표.
- 핫스폿 표 → 계약 꼴 JSON 내려받기(StepForge 로 넘기는 것은 허브 몫).
- 둘 다 있는 화면 꼴(RevisionPanel · SessionSubjectPanel · opeditor OpForm)을 다시 쓴다. Playwright 확인은 메모리 kooremapper-ui-verify 조리법.

### MCP
- 대표 업무(`platform/mcp_server/guide.json` — 지금 다섯)에 「개정 따라가기」 · 「설계 반복」 둘을 더한다. 공통 계약 C1 ~ C8 · 계약 §11 상한(요약 1,500 · 목록 20 · 상태 300 · 파일은 ref).
- 도구 수 관문(줄 머리 데코레이터만 센다)과 `system_capabilities` · `smoke.py` 의 도구 수 글자를 같이 고친다(메모리 mcp-modernize-1127 함정).

## 3. 시험

| 시험 | 무엇 | 바탕 |
|---|---|---|
| K1 파생 | 예제 묶음(`examples/apply_carryover_plan` — StepForge 진리값 판)으로 새 세션 — linked_cad · derived_from · 앞 세션 파일 sha256 그대로 · `auto_changes` 에 새 세션 한 줄 · 같은 열쇠 다시 부르면 같은 세션 | 백엔드 pytest(따로 만든 DB — 메모리 test-env-traps) |
| K2 다시 잇기 | 예제 덱에 remesh PID(4 · 5 · 6)를 가리키는 세그먼트 세트 · 절점 세트 · CNRB 를 덧붙인 덱 — refuse 는 지금처럼 거절 · geometric 은 이어지고 보고에 거리 · 못 이은 것 0 · 허용 거리를 일부러 넘긴 줄만 거절 | C++ 회귀(`tools/regress` 새 파일) + 변이(옵션을 refuse 로 되돌리면 빨강) |
| K3 레시피 | 볼트 넷(보 + CNRB) · 접촉 둘 덱의 덱 반쪽 · 새 볼트 파트(add)에 같은 연결 | C++ 회귀 |
| K4 기저 · 일괄 | 기저 하나 × 다섯 값 → 덱 다섯 · 절점 번호 같음 · 뒤집힘 0 · `valid` 밖 거절 · 같은 값 다시 부르면 새로 0 | C++ 회귀 + 플랫폼 스모크 |
| K5 토큰 | 파생 요약 글자 수 실측(1,500 안) — 조사 어림은 거절 0 이면 643 자 · 낱말별 묶음 893 자 | 백엔드 pytest |
| 더 | 적대적 검토(서브에이전트가 지은 op 은 검토 뒤 push — 메모리) · `allops_smoke` · `deckops_smoke` 에 새 op · 콘솔 tsc · Playwright | — |

## 4. 갈래 · 차례

- 갈래 — C++(2.2 · 2.3 산출 · 2.5) · 파이썬(2.1 · 2.4 · 2.6 · 2.7 · 이관 0035) · MCP(도구 · guide.json) · 콘솔(두 화면). 통합 가지로 모은다(메모리 kooremapper-integration-branch).
- 차례 — P1 (a) 이관 0035 + 파생 연산(refuse 만으로도 돈다 — K1) → (b) C++ 옵션 둘(K2) → (c) 요약(K5) → (d) 레시피 산출 → (e) 쓰는 자리(K3) → 회신 · 계약 v1 →
  P2 일괄 op(K4) · KPI → P3 핫스폿.
- (a)는 C++ 변경이 없어 다음 바이너리 판을 기다리지 않는다 — 지금 판을 올린 바로 뒤 시작할 수 있다.

## 5. 하지 않는 것 · 위험

- 하지 않는 것 — `tie`(answers 7 권고) · 옮긴 구멍의 연결 다시 짓기(review) · 형상 판단(StepForge 몫) · 앱끼리 직접 부르기(허브가 옮긴다).
- 위험 — 다시 잇기가 조용히 틀린 덱을 낼 수 있다(11-07 적대적 검토가 이 op 에서 열하나를 찾았다) → 변이 시험 · 적대적 검토 필수.
- 위험 — 계약 상한과 실측이 부딪힌다(요약 1,500 자 · 거절 20 줄) → answers 8.
- 위험 — 덱 변수가 pyKooCAE KMM 과 두 곳에 생긴다 → answers 4 · 5 를 pykoocae-53 과 맞춘다.
- 위험 — sphere 런 좌표 틀 · stcx 의 덱 번호 보존 미확인 → DF-RL8 은 요소 번호로 덱 자리를 다시 잰다.
- 위험 — 같은 CAD 개정에 세션이 여럿(초안 · 다시 적용 · 사람이 만든 것) → 계보 머리를 다음 판의 원천으로 알려 준다(answers 6).

## 6. 착지 값(지은 뒤 회신)

커밋 · Drive 판 · 이관 번호 · 바이너리 sha · MCP 도구 수 · 요약 실측 글자 수(K5) · 다시 잇기 실측(K2 의 거리 분포).

## 7. 12-19 갱신 — 짓기 시작(사용자 「하려고 했던 거 다 진행해」 · 지금 판 12-14 올림 끝)

- 이름(사용자 확인 12-14 · 고른 문장 그대로) — 파생 `derive_session_from_carryover`(MCP) · REST `POST /sessions/{id}/derive` · 계보 MCP `session_lineage` ·
  REST `GET /sessions/{id}/lineage` · 이관 0035 의 칸 `sessions.derived_from`(JSONB — session_id · plan_key · step_forge_project · at · by · state) · 일괄 덱 C++ op · MCP
  `deck_variants` · 후보 올리기 `promote_variant` · 산출 파일 종류 `variant`(세션 안 `variants/<일괄 열쇠>/<값 지문>.k`) · 핫스폿 계약 꼴은 `report_hotspots` 의 `view="contract"`(새 도구 없음).
- 레시피 낱말(사용자 결정 12-15 「같은 뜻은 같은 낱말」) — 「덱 반쪽도 제 묶음(deck) 안에 같은 낱말 from · origin · inherited_from · null_why · always_null 을 같은 뜻으로
  쓴다(cad · deck 두 묶음이라 부딪히지 않음). PID 맨 위 칸은 pid · title(덱 *PART 제목 — 우리가 씀) · role(StepForge 가 씀) 셋만.」
- 간격 변수(사용자 결정 12-15 「이번 판에 넣음」) — 「deck_variants 첫 판에 간격 목표 · 맞대기를 넣는다 — 두 파트 사이 거리를 재어 옮길 거리를 구하는 셈이 더해져 C++ 일이
  커진다.」 칸 꼴(대상 · 상대 파트 · 방향 · 목표 간격)은 지을 때 계약 §7 표에 맞춰 포털에 회신한다.
- 계약 — 포털 v1.7(5f9e2e07) — §7 변수 종류는 `cad_op` · `morph_basis` · `deck_param` 셋이고 덱 쪽 `param` 낱말은 우리가 정한다(새 이름 — 지을 때 사용자 확인). 대상 지목
  `pid:<n>` · `pids:<n,…>` · `contact:id:<n>` · `contact:title:<글>` · `section:id:<n>` · 이름 `[a-z0-9_]{1,40}` · 후보 id = 정규화한 값의 sha256 앞 12(pyKooCAE
  `normalize_values` 가 정본 · 시험 벡터 셋). §8 기저 — 여러 PID 는 한 변수에 한 파일 · valid 는 범위 전체 다섯 점 · 셸 두께는 deck_param.
- StepForge — D-723 물결 A + B 착지(main d4d3d8ad · Drive dist-20261218-112602Z — morph_basis 잡 · dimension · 설계 공간 · variant_batch). 기저 첫 표본
  `/home/koopark/claude/StepForge/var/work/b17/basis_sample/`(읽기만 · basis.json bbe98e93 · basis_rib_t.bin 64c2272e — 이월 변위장 이진 그대로 · §8 밖 칸
  key · deck · bounds · nodes · layout · nonlinearity_parts · points · op · files). SF-RL6 중간 정책(C + D 착지) — 계획 전체를 거절시키는 줄을 review 로 내리고
  review 파트와 절점을 나눠 쓰는 손대는 이웃도 함께 내린다(우리 shared_nodes 기본 refuse 때문 — DF-RL2 follow 뒤 다시 맞춤).
- 열린 물음 — 기저 nonlinearity 로 거절 · 경고할지(StepForge 는 값만 낸다) · DF-RL3 산출 자리(modelmeta 를 넓히나 새 op 인가) · deck_param 의 `param` 낱말 — 갈래 보고 뒤 사용자에게.
- 갈래(12-19) — C++ `cpp-rebind-1219`(DF-RL2 · DF-RL3) · `cpp-variants-1219`(DF-RL4 + 5) · 파이썬 `py-dfrl-1219`(DF-RL1 · 6 · 7 · 8 · 일괄 덱 플랫폼 몫 · 콘솔) —
  통합 가지 `integrate-1219`. C++ 몫은 K23 · U4 · 인클루드 *NODE 와 한 바이너리 판(`next-binary-1219.plan.md`).
