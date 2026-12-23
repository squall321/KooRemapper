# CAD 개정 따라가기 · 설계 반복 맥락 — DynaForge 몫 DF-RL1 ~ 8

> 옮길 자리 — 리포 `docs/01-plan/features/cad-revision-loop-1212.context-notes.md`. 계획 `plan.md` · 체크리스트 `checklist.md`.

## 1. 사용자 결정 — 고른 선택지의 설명 문장이 규격이다
- 2026-12-12 — 「지금 판(미완료 전부 + 콘솔 UX)을 먼저 올리고 그다음 DF-RL 을 짓는다. 다만 DF-RL 설계 조사(읽기만 — 계약 · 우리 코드를 읽고 묻는 것 다섯의 답 초안 ·
  변수 칸 목록 · 계획 · 체크리스트 · 맥락 노트)는 지금 나란히 시작하고, 답 초안은 여쭌 뒤 포털에 회신한다.」
- answers.md 의 여덟은 아직 정하지 않았다 — 정하면 고른 문장을 여기에 옮긴다.

## 2. 대 본 것(12-12 · 판 — cpp-int-1203 8d486ed5 · cpp-mesh-1204 513a6030 · py-int-1203 1eaa9b7e · StepForge 8e8f294d)
- 이월 적용은 사전 검사 전부 아니면 전무 · 거절해도 보고 · 임시 → 바꿔 넣기 · 되읽기 대조 · 품질 관문(새로 뒤집힌 솔리드 · 뒤집힌 셸 법선)이다. 거절 낱말 53(`problem(…, "낱말"` grep).
  DF-RL2 가 풀 자리는 ⑦(`CarryoverApply.cpp:1241-1420`)과 ⑥(`:1183-1239`)이다.
- 공차로 잇는 길은 `rebind_entities_after_remesh` 의 `tolerance` 하나 — 절대값 · 같은 파트 제목 안 · 거리 안의 새 절점이 하나일 때만(`rebind.cpp:436-480`). 세그먼트 투영은 없다.
- 다시 잇기 실측(예제 remesh PID 4 · 5 · 6 — `scripts/nearest.py` · `project.py`) — 가장 가까운 새 절점 p95 0.42 ~ 0.69 mm · 최대 0.89 ~ 1.20 mm(새 변 p50 0.71 ~ 0.99 mm) ·
  겉면 투영 p50 0 · 0.05 mm 넘는 면 1 ~ 12 %. 절점 거리는 메시 간격, 투영 거리는 형상 바뀜을 잰다. 거리만으로 고른 삼각형은 모서리에서 법선이 90 ~ 180° 어긋났다.
- 묶음 크기 — 변위장 절점당 29 B(178 → 5,162 B) · 조각 요소당 101 ~ 114 B · plan.json 8,481 B. 올리기 상한 512 MB/파일(`config.py:96`).
- 세션 — `linked_cad` · `task_key` · `dev_rev` · 계보 칸 없음 · 마지막 이관 0034 · 파일 종류에 CHECK 없음(새 값은 이관 불필요). 잡 산출은 그 잡의 세션(`runner_loop.py:863`) · Job 에 구조 결과 칸 없음.
- 자동 원천 · 낙하 확인 — 입력 덱 하나 · task_key · dev_rev · `*INCLUDE` 없음이어야 돈다(`auto/services.py:145` · `auto/drop.py:135-171`). 실행 세션은 linked_cad 를 옮기지 않는다.
- 결과 봉투 — 판정 이름 `axis:partN`(쌍점 · `drop.py:503`) · 경계 값 ≥ 기준이면 fail(`:500`) · 프로필 전각도 둘(`:39`).
- 핫스폿 — deep 은 `peak_element_id` · `peak_time` 이 있고 sphere 압축본엔 없다(`reports/parser.py` compact_note) · 군집 중심은 결과 틀(캠페인은 + 이동값).
- 덱 변수 — 셸 섹션 두께 · 질량 더하기 op 없음 · applyfold 는 군 밖 나눔을 안 본다(`applyfold.cpp:258-274`) · 접촉 고치기는 순번 지목(`contact.cpp:991`) · bend 에 각도 칸 없음 ·
  카탈로그 인자에 최소 · 최대 · 단위 칸 없음.
- 요약 글자(계약 §2 꼴 · 압축 JSON) — 거절 0: 643 · 낱말별 묶음: 893 · (pid · kind · 수) 20 줄: 1,435 · 첫 자리까지 20 줄: 1,995 · 한 줄 까닭 20 줄: 3,395.
- StepForge — 계획 열쇠(plan_key) 낱말이 코드에 없다(core · app *.py) · 새 파트 `suggestion{like, distance, deck_pid, removed_in_deck}` · 역할 짝은 자유 이름(`core/role_pairs.py`) ·
  `set_revision` 은 rev_label · task_code · dev_rev · 접힘 상태를 과제마다 싣는다.

- 두 C++ 작업 트리가 같은 자리를 고친다 — 8d486ed5(cpp-int-1203) → 513a6030(cpp-mesh-1204) 사이에 `IdRefs`(+47 · 요소 죽임) · `rebind.cpp`(+32 · 족 가르기) · `CarryoverApply.cpp`(+4)가 더 바뀌었다(공통 조상 3c451cd4). DF-RL2 · DF-RL3 의 C++ 는 다음 바이너리 판 합친 뒤 짓는다.

## 3. 찾은 어긋남(계약 v0.1 · 짝 요청서 — 회신 거리)
- 요약 1,500 자와 「거절 목록 앞 20」 은 함께 들어가지 않는다(실측) → answers 8.
- 계약 §6 「요소는 중심이 든 새 요소」(1:1)와 다시 지은 파트의 요소 수 바뀜 → answers 2 (ㄱ) 영역 덮기.
- 계약 §7 「mm-t-s → MPa · mm · ms」 — mm-t-s 의 시간은 s 다.
- 계약 §7 KPI 이름 규칙 · criterion 과 `auto_result` 이름 · 경계가 다르다 → answers 5 (ㄱ).
- 계약 §9 `elem` · 덱 틀 — sphere 압축본엔 요소가 없고 중심은 결과 틀이다.
- 계약 §1 · §5 `plan_key` 정의 없음 → plan.json sha256 앞 12 제안.
- 요청서 DF-RL5 「bend 각」 — bend 는 처짐 식이라 각도 칸이 없다.

## 4. 못 읽은 것 · 확인 거리
- pyKooCAE `KooRemapperStep` 자리 — `KooChainRun` · `occProject` 의 *.py 에서 KooRemapperStep · KooRemapper 낱말 0 건(다른 이름일 수 있다). KCR 평가 사슬 소스는 읽지 않았다.
- stcx 가 자세(roll · pitch · yaw) 목록을 받는지 · stcx 가 덱 번호를 그대로 쓰는지 — SmartTwinMCP · KooSlurm 소스를 읽지 않았다.
- sphere 각도 런의 군집 중심이 회전한 틀인지 — KooD3plotReader 생성기를 읽지 않았다.
- offset · restack 이 같은 설정이면 후보끼리 같은 새 번호를 주는지 — 돌려 보지 않았다(빌드 · 실행 안 함).
- LS-DYNA 칸 뜻(FS 음수 · `*ELEMENT_MASS_PART` 칸) — Vol_I 를 보지 않았다(지을 때 확인).
- 포털 자동 파이프라인 계약 v1.1 원문 · 경계 문서 `BOUNDARY-DYNAFORGE.md` 원문은 이번에 다시 읽지 않았다(메모리 요약만).

## 5. 판단(권고의 까닭 — 결정 전이라 사용자 확인 대상)
- 파생 연산(a)은 C++ 를 건드리지 않아 다음 바이너리 판을 기다리지 않는다 — P1 을 둘로 쪼개 파이썬 먼저 착지할 수 있다.
- 기저(DF-RL4)와 덱 변수(DF-RL5)를 한 op 으로 — E2E-3 이 한 후보에 둘을 섞고, 덱을 한 번만 읽으며, CLI(pyKooCAE)와 플랫폼이 같은 동작을 한다.
- `tie` 를 뒤로 — 11-07 적대적 검토가 이 op 에서 조용히 틀린 덱 경로 열하나를 찾았다. 수치로 검사하기 어려운 동작을 P1 에 넣지 않는다.
- 일괄 덱은 파일로 두고 고른 것만 세션으로 — 연구 한 번에 수십 개라 원천 줄 · 자동 규칙이 불지 않게.

## 12-12 회신 뒤 받은 것(주 세션)
- 포털 — 회신을 그대로 받아 계약을 v0.2 로(v1 은 StepForge 회신 뒤 — plan_key · role · 요약 크기). 게이트웨이 `artifact_to_dynaforge_session`(6250755)의 기본 폴더를 `carryover/<plan_key>/` 로 맞춤. 파생 연산의 REST 경로 · 이름이 정해지면 허브 사슬 HB-RL2 가 그것을 부른다 → 이름은 짓기 전 사용자 확인 뒤 알린다. auto_changes 계보 · 초안 칸은 자동 파이프라인 계약 v1.2 로 포털이 맡는다.
- pyKooCAE — 평가 길 합의 확정(KCR 연구 평가 · DynaForge 일괄 덱 op · KPI · 핫스폿 · DF-RL6 은 전각도만 · KPI 이름 · criterion 꼴은 auto_result kpis 와 맞춤). op 입출력 꼴(덱 ref · sha256 · 변수 값 · 값 지문) 초안을 보내기로 함. §9 핫스폿 elem — 요소 번호 없는 리포트는 elem null + reason · 같은 런 deep 산출이 있으면 채움(원칙 동의 · 키 이름은 PK-RL3 실측 뒤).
- 포털 자동 파이프라인 계약 v1.2(포털 `docs/auto-pipeline/contract.md` §1) — P1 지을 때 이 꼴로. ① 준비 키 `ready.final` — 사람 판정이 남지 않은 모델이면 참(파생 draft 면 거짓 · 파생 아닌 세션 · 파생 final 은 늘 참 — 칸을 비우지 않는다 · 비면 그 키를 고른 규칙에서 모든 세션이 멈춘다). ② 선택 칸 `lineage` = {derived_from: <앞 세션 id>, state: final|draft, plan_key: <plan.json sha256 앞 12>}(정보 칸 · 판정에 안 씀). ③ 계보 머리는 따로 안 가림 — 같은 개정에 다시 파생한 줄은 refs · 입력 지문이 달라 앞 실행을 대체 · updated_at 차례를 지킬 것(늦은 것이 이김). 사용자 결정 6(draft 표시를 auto_changes 줄에 · 자동 규칙은 포털이 정함)과 맞는다.
- StepForge(12-12) — D-717 착지(웹 콘솔만 · 받는 쪽 그대로 · 산출물 REST 에 Content-Disposition). plan_key 제안(plan.json 바이트 sha256 앞 12)을 받음.
- 계약 v1(12-12 · StepForge 회신 뒤 · 포털 `docs/cad-revision-loop/contract.md`) — DF-RL 과 맞물리는 둘.
  ① §3 role 낱말 — StepForge 기능 온톨로지 역할 열일곱 + unknown(glass · display_panel · frame · bracket · pcb · shield_can · tim · battery · fastener · cushion_adhesive · connector · ic_package · passive_chip · antenna · camera · speaker_mic · analysis_aid · unknown — 정본 StepForge core/data/part_ontology.yaml). DF-RL3 새 파트의 접촉 · 연결 고르기에 쓴다. 서기 전에는 suggestion.deck_pid(StepForge 가 그 칸을 둔다).
  ② §4 상황 서명 — mapping(1:1 · merged · split · new · gone) × change(identical · rigid · morph · faces_changed · feature_removed · approx · 짝 확정은 pair) × bucket(바뀐 크기 ÷ 파트 대각선 — <0.5% · 0.5–2% · 2–10% · ≥10%). 우리 판정 기억 열쇠(계보 열쇠 + 덱 PID + 상황 서명)에 같은 낱말을 쓴다.
  참고 — StepForge 는 자유 변형(FFD · RBF)을 하지 않기로 함(OCC 에 기능 없음 · 검사로 못 받침) → 모양 다듬기는 메시 쪽 모프(DF-RL4 기저 · DF-RL5 메시 변형 연산)가 맡는다 — 그 둘의 몫이 커진다.

## 12-15 StepForge SF-RL6 중간 정책(stepforge-d4 답)
- 계획 전체를 거절시키는 줄(field_missing · morph_instead · fragment_failed · transform_not_rigid 꼴)은 review 로 내린다. review 로 내린 파트가 손대는 이웃 줄과 절점을 나눠 쓰면 그 이웃도 함께 review 로 내린다(또는 나눠 쓰는 절점이 없을 때만 내린다) — 우리 shared_nodes(기본 refuse)로 계획 전체가 멈추지 않게. DF-RL2 의 follow 가 나오면 다시 맞춘다.
- 레시피 낱말(덱 반쪽 from · origin · inherited_from · null_why · always_null · PID 맨 위 pid · title · role)과 이름 다섯을 그쪽 기록에 적음.
- 기저 nonlinearity — 그쪽은 값만 낸다(머리 · 잡 결과에 적음). 우리 문턱(거절 · 경고)은 DF-RL4 리더 짓기 전 사용자 결정 → 정하면 알린다.

## 12-15 포털 이월 계약 v1.7(포털 5f9e2e07 · 기록 RL-D28)
- 이름 넷은 「이름 확정 · 짓기 전」, report_hotspots 는 있는 도구에 view 칸으로 구분해 적음(§1 · §5 단계 4 · §8 · §9).
- §7 자리 변수 — 지금은 강체 옮김(applyfold)만 · 간격 목표 · 맞대기는 deck_variants 첫 판 · 그 전에는 그 변수를 내지 않음. 칸 꼴이 서면 포털에 알릴 것(우리 몫).
- HB-RL2 W2 는 derive_session_from_carryover 로 부르게 설계를 고침 — 요청 꼴 · 서비스 허락 · 멱등은 착지 때 맞춤(우리 몫 — 서비스 신원 허락 물음과 함께).

## 12-18 StepForge D-723 물결 A + B 착지(main d4d3d8ad · 코드 09a5692a · Drive dist-20261218-112602Z)
- 라이브 — 모프 기저 잡 morph_basis(기저 파일 꼴 = A2 표본) · 치수 고치기(shape_op dimension · design_variables) · 설계 공간 · 설계안 일괄 variant_batch(설계안마다 자동 이월).
- 다음 착지(C + D)에 SF-RL6 중간 정책. 그쪽 적대 검토가 우리 바이너리(16cf0538)로 잡은 것 — 그쪽 summary.failed 가 내린 review 줄까지 세어 우리 crossCheckSummary 재셈과 갈려 plan_inconsistent 로 계획 전체 거절 → 그쪽이 summary.failed 를 줄의 재료(못 지은 변위장 · 조각 · 새 섹션)로만 세게 고침(우리 셈과 같음). 기억으로 정한 손대는 처리도 나눠 쓰는 절점 문을 지남(review 줄엔 shared_nodes 칸 없음) · 근사 줄의 근사 꼴은 조각의 mesh · check 객체 안에만(조각 칸 목록 그대로). 그쪽 픽스처 계획은 16cf0538 에서 모두 rc 0.
- SP — 그쪽도 083d498 그대로(SP main 0.4.122 · 0.4.123 은 키트 · coreapi 차 0) · C + D 에도 안 올림. ★우리 CLAUDE.md 「SP 는 늘 최신판」 — 다음 물결 시작 때 SP main 을 확인하고 올리면 StepForge 와 같은 커밋을 맞춰 알린다(지금 혼자 올리면 두 앱이 갈린다).

## 12-23 새 파트가 빠진 파생 · 파생 종류 칸(사용자 결정)
- 포털이 세 앱을 이은 시험에서 찾았다. StepForge 가 새 파트의 조각을 짓지 못하면(`fragment: null`) 덱에 그 파트가 없는데 파생은 `final` 이었다.
- `draft` 로 둔다. 닮은 옛 파트를 앞 덱이 일부러 지운 줄(`suggestion.removed_in_deck` 이 참)만 같은 간소화로 보고 `final` 이다. 이미 지은 파생의 상태는 바꾸지 않는다.
- 요약에 `left_out` — 까닭과 상관없이 덱에 넣지 않은 새 파트 전부의 수. 새 파트가 없는 계획에는 싣지 않는다. 적용 잡이 끝나기 전에도 싣는다(계획에서 센다).
- `kind`(carryover · variant) — `derived_from` · `auto_changes` 의 `lineage` · 파생 목록 줄. 이 칸이 생기기 전에 지은 파생에는 지어내지 않고 뺀다.
- 사람이 정하는 길 — StepForge 가 `added[].suggestion.decided{action: leave_out, by: human | llm | rule, reason}` 를 낸다(이름 확정 12-23 · 계획 판은 그대로 2 · 그쪽은 짓는 중).
  `by: human` 만 확정으로 센다. 자리가 `suggestion` 안인 까닭 — 우리 계획 리더는 `added[]` 바로 아래의 모르는 칸을 거절해, 그쪽이 먼저 내면 이월이 통째로 멈춘다.
- 남은 것 — review 줄이 남은 초안을 사람이 확정하는 길과, LLM 이 정한 것을 바로 쓸지는 이월 판정 기억에서 정한다.
