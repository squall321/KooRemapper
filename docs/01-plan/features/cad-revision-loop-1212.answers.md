# DF-RL 묻는 것 다섯 · 더 정할 것 셋 — 답 초안(2026-12-12 · 읽기만 한 조사)

> 받는 곳 — 포털 hwaxportal-71 요청서 `HWAXPortal docs/cad-revision-loop/requests/dynaforge.md`(포털 HEAD 40d6a68a) · 계약 v0.1.
> 읽은 판 — C++ `cpp-int-1203`(8d486ed5) · `cpp-mesh-1204`(513a6030) · 파이썬 `py-int-1203`(1eaa9b7e) · StepForge main(8e8f294d) — 모두 읽기만.
> 이 글은 **사용자 확인 전 초안**이다. 고른 선택지의 문장이 그대로 규격이 된다(메모리 feedback-option-sentence-is-spec). 확인 뒤 포털에 회신하고 계약 v1 로 간다.

## 정할 차례(우선순위)

P1 을 막는 것부터 — **1(묶음 자리) → 6(파생 세션의 꼴) → 2(허용 거리) → 7(나눠 쓰는 절점) → 8(요약 상한) → 3(연결 낱말)** → P2 의 **4(일괄 덱) → 5(평가 길)**.
1 ~ 5 는 포털이 물은 차례 그대로 번호를 두었다(회신에서 짝을 맞추기 쉽게). 6 ~ 8 은 조사하다 나온 갈림길이다.

---

## 1. 파생 세션의 계획 묶음 받는 자리 · 이름 규칙 · 크기 상한 (P1)

**잰 사실**
- 세션 파일 종류는 셋이다 — `input` · `output` · `generated`(`platform/backend/app/models.py` SessionFile.kind). 자동 파이프라인 원천 `auto_changes` 는
  `input` 가운데 덱(`.k` · `.key` · `.dyn`)이 **꼭 하나**여야 `deck_ready` 다(`modules/auto/services.py:145`). 자동 낙하 확인도 같고 덱에 `*INCLUDE` 가 있으면 막는다
  (`modules/auto/drop.py:135-171`). 그래서 묶음의 `fragment_<PID>.k` 를 `input` 으로 두면 그 세션은 자동 규칙에서 빠진다.
- 올리기 · 가져오기 상한은 파일마다 512 MB(`app/config.py:96` max_upload_mb)다. 가져오기는 파일을 메모리로 다 읽고(`modules/sessions/routes.py:315`) 올린 파일마다
  `info` 검사(최대 120 초)를 돈다(`modules/sessions/services.py` add_uploaded_file).
- 적용 op 은 동반 파일이 계획 폴더 **바로 아래**여야 하고(`src/assembly/CarryoverApply.cpp` ③ · 카탈로그 plan 설명), 덱 sha256 이 계획 `deck.sha256` 과 같아야 하며(①),
  판 2 는 `deck.includes` 의 relpath 가 우리 닫힘과 **글자 그대로** 같아야 받는다(②b). 허브가 덱 바이트 · 인클루드 상대 경로를 바꾸면 거절이다.
- 크기 실측(StepForge 진리값 판으로 지은 `examples/apply_carryover_plan`) — 변위장은 절점당 29 바이트(178 절점 → 5,162 B · 4 + 24 + 1), 조각은 요소당 101 ~ 114 B
  (268 요소 30,641 B · 707 → 73,277 · 898 → 91,048), plan.json 8,481 B. 어림 — 100만 요소를 다시 짓는 조각 ≈ 100 ~ 115 MB, 100만 절점 변위장 ≈ 29 MB.
- 「계획 열쇠(plan_key)」 낱말은 StepForge 코드에 없다(`core` · `app` 의 *.py grep 0 건). 계획이 싣는 열쇠는 `report_key`(`core/carryover_build.py:1240`)이고, 우리 적용 보고는
  계획 바이트의 sha256 을 싣는다(`include/parser/CarryoverPlan.h` Report.planSha256).

**선택지**
- (가) 허브는 계획 묶음을 **앞 세션**에 `carryover/<계획 sha256 앞 12>/` 아래 새 파일 종류 `carryover` 로 올리고(입력 덱으로 세지 않는다 · info 검사 없음), 파생 연산은 그 묶음 자리를 받아 새 세션을 짓는다 — 파일마다 512 MB · 묶음 합 2 GB 상한이고 넘으면 413 과 넘은 파일 목록을 돌려준다.
- (나) 허브는 **파생 연산 한 번**(REST multipart — plan.json 과 동반 파일을 한 요청에)으로 묶음을 넘기고, 우리는 그 자리에서 새 세션을 지어 묶음을 **새 세션**의 `carryover/<계획 sha256 앞 12>/`(종류 `carryover`)에 두고 계획의 `files`(sha256 · bytes)로 대조한 뒤 적용 잡을 건다 — 상한은 (가)와 같다.
- (다) 허브는 묶음을 zip 하나로 (가) 또는 (나)의 자리에 넘기고, 우리는 풀 때 이름 · 지문을 대조한다 — zip 하나 2 GB 상한이다.

**권고 — (나)**. 까닭 — 계약 §11 「잡 하나 + 상태 한 번」 과 맞고, 허브가 우리 세션 자리를 몰라도 된다. (가)는 앞 세션에 파일을 더하므로 「앞 세션은 그대로」(DF-RL1)와
글자로 어긋난다. (다)는 파일마다 지문 대조를 한 번 더 풀어야 하고 zip 풀기 위험(경로 넘기)이 붙는다. 이름 규칙은 계획 열쇠 = plan.json sha256 앞 12 자로 정하자고 계약에 제안한다.
묶음은 스트림으로 디스크에 쓴다(지금 가져오기처럼 메모리로 다 읽지 않는다).

**짝과 부딪히는 자리** — 허브 HB-RL1 은 덱 바이트와 인클루드 상대 경로를 그대로 옮겨야 한다(위 ① · ②b). StepForge SF-RL1(덱 등록 바이트)과는 겹치지 않는다.
계약 §1 · §5 의 `plan_key` 는 정의가 없다 — 위 제안을 회신에 싣는다.

---

## 2. `geometric` 허용 거리의 기본 (P1)

**잰 사실**
- 있는 공차는 하나다 — `rebind_entities_after_remesh` 의 `tolerance`(모델 길이 단위 절대값 · 같은 파트 제목 안에서 거리 안의 새 절점이 **하나**일 때만 짝 · 기본 0 =
  정확 일치 — `src/commands/rebind.cpp:436-480`). 요소는 짝지은 절점 번호 집합으로 찾는다(`:554-570`). 세그먼트는 절점 넷을 따로 옮길 뿐 겉면에 투영하지 않는다.
- 요소 크기는 이미 잰다 — `modelmeta` 의 `parts[].edge_len{min, p50, max}`(2차 솔리드는 `geometry_basis` 를 보고 쓴다 — 메모리 stepforge-boundary).
- 계획 판은 mm 덱 전제다 — 변위장 `unit` 은 mm 만 받는다(`src/parser/CarryoverPlan.cpp:269-272`).
- 실측(이월 예제 remesh PID 4 · 5 · 6 — `S/dfrl/scripts/nearest.py` · `project.py` · 결과 `measure_q2.txt`)
  - 옛 절점에서 가장 가까운 새 절점 — p50 0.01 ~ 0.33 · p95 0.42 ~ 0.69 · 최대 0.89 ~ 1.20 mm. 새 변 길이 p50 은 0.71 ~ 0.99 mm(최대 ÷ 변 = 0.90 ~ 1.70).
  - 옛 겉면 면 중심을 새 겉면에 투영한 거리 — p50 0 · 0.05 mm 를 넘는 면 1 ~ 12 %(형상이 바뀐 피처 자리) · 최대 0.30 ~ 1.23 mm.
  - 읽기 — 절점 짝 거리는 대부분 **메시 간격**(변의 절반 안팎)이고, 겉면 투영 거리는 **형상이 바뀐 곳만** 0 이 아니다. 두 셈의 허용 거리는 뜻이 다르다.
  - 거리만으로 고른 가장 가까운 삼각형은 모서리에서 법선이 90 ~ 180° 어긋났다 — 「법선 확인」 은 거리 동률 안에서 법선이 맞는 면을 고르는 규칙이어야 한다.

**선택지**
- (가) 허용 거리는 하나 — 그 PID 새 메시 변 길이 p50 의 0.5 배(절점 · 세그먼트 · 요소 공통)이고, 넘은 줄은 거절하고 목록에 싣는다.
- (나) 허용 거리는 하나 — 절대 0.5 mm(절점 · 세그먼트 · 요소 공통)이고, 부르는 쪽이 `rebind_tol_mm` 으로 바꿀 수 있다.
- (다) 셈마다 따로 — 절점은 새 변 길이 p50 의 1.0 배 안의 가장 가까운 새 절점, 세그먼트 · 요소는 겉면 투영 · 중심 거리가 0.05 mm 와 새 변 p50 의 0.1 배 가운데 큰 값 안(법선 45° 안)이며, 둘 다 `rebind_tol` 로 덮을 수 있고 넘은 줄만 거절하고 목록에 싣는다.
- (라) (다)와 같되 절점 허용 거리에 절대 상한 1.0 mm 를 둔다(변이 큰 파트에서 멀리 붙지 않게).

(가) · (나)를 실측에 대 보면 바뀌지 않은 자리의 절점(p95 0.42 ~ 0.69 mm = 변의 0.6 ~ 0.7 배)도 거절된다. (다)는 PID 6 의 최대(변의 0.90 배)까지 잇고, PID 4 의 변 1.70 배
절점(형상이 바뀐 자리)은 거절한다.

**덧붙여 정할 것 — 세트 멤버의 뜻**
- (ㄱ) 세트(세그먼트 · 요소)는 **영역 덮기**로 — 옛 멤버가 덮던 겉면 · 부피 안에 중심이 드는 새 멤버를 모두 넣는다(개수가 바뀐다). 절점 하나를 가리키는 카드(SPC · CNRB 대표 절점 · 이력 절점)만 가장 가까운 새 절점 하나로 잇는다.
- (ㄴ) 옛 멤버마다 하나 — 중심이 든(가장 가까운) 새 멤버 하나로 잇고 겹치면 한 번만 넣는다(계약 §6 의 「요소는 중심이 든 새 요소」 글자 그대로).

**권고 — (다) + (ㄱ)**. 까닭 — 실측이 두 거리의 뜻이 다르다고 말한다. 다시 지은 파트는 요소 수가 바뀌므로(예제 156 → 536 면) 1:1 짝은 구멍 · 겹침을 남긴다.
다시 지은 요소의 `*INITIAL_STRESS_*` 는 자리로 옮길 뜻이 없으니 `geometric` 에서도 거절하고 목록에 싣는다. (라)는 보수적인 대안이다(큰 메시 파트의 SPC 가 자주 거절된다).

**짝과 부딪히는 자리** — 계약 §6 문장(「요소는 중심이 든 새 요소」)과 (ㄱ)이 다르다 — 고르면 회신에 계약 문장을 고치자고 싣는다. StepForge · pyKooCAE 와는 겹치지 않는다.

---

## 3. 덱 레시피의 연결 낱말 — `connections[].type` 의 닫힌 집합 (P1)

**잰 사실**
- 덱에서 지금 뽑는 것 — `modelmeta` 가 파트마다 셸 두께(T1) · MID · 재질 · 접촉 짝 `contact_edges{a, b, type, title, fs, cid}` 를 낸다(`src/commands/modelmeta.cpp:1155-1165`).
  어느 쪽(SURFA · SURFB)인지는 못 푼 쪽 목록에만 있고(`:1205`), 무엇으로 걸었는지(파트 세트 · 세그먼트 세트 · 파트)는 없다. SECID · 섹션 꼴 칸도 없다.
- 「연결」 로 묶어 내는 코드는 없다. CNRB 볼트만 `cnrb2solid` · `cnrb2spring` 이 구멍 고리 · 두 파트로 알아본다. 점용접 · 강체 묶음 · 질량 · 접착 카드는 리더가 읽기만 한다
  (`src` grep — SPOTWELD 3 파일 · CONSTRAINED_RIGID_BODIES 4 · ELEMENT_MASS 9 — 카탈로그 65 op 가운데 연결 목록을 내는 op 은 없다). 플랫폼에도 연결 자료가 없다(`backend/app` grep connection · cnrb — 진단 · plm_sync 둘뿐).
- StepForge 새 파트 줄에는 `suggestion{like, distance, deck_pid, removed_in_deck}` 가 있다(꼴 · 크기가 가장 닮은 옛 파트 — `core/carryover.py` _suggest). 우리 리더는 객체인지만 본다
  (`src/parser/CarryoverPlan.cpp:567`). StepForge 역할 짝(`core/role_pairs.py`)은 자유 이름(이름 줄기 · 60자)이라 닫힌 `role` 집합은 아직 없다.

**선택지(낱말)**
- (가) 계약 초안 일곱(spotweld_beam · bolt_beam_cnrb · tie · cnrb · rigid · mass · adhesive)에 `other` 를 더한 닫힌 여덟 낱말로 하고, 모르는 꼴은 `other` 와 그 키워드 이름을 rule 에 싣는다.
- (나) 덱 키워드 족으로 가른 열한 낱말에 `other` 를 더한다 — spotweld_beam(보 ELFORM 9 · `*MAT_SPOTWELD`) · spotweld_solid(솔리드 점용접 덩어리) · spotweld_constraint(`*CONSTRAINED_SPOTWELD` · `_GENERALIZED`) · bolt_beam_cnrb · cnrb · rigid_merge(`*CONSTRAINED_RIGID_BODIES`) · extra_nodes(`*CONSTRAINED_EXTRA_NODES`) · tie(`*CONTACT_TIED_*` · `*CONSTRAINED_TIED_NODES_*`) · mass(`*ELEMENT_MASS` · `_PART`) · adhesive(cohesive ELFORM 19 · 20 솔리드) · discrete(`*ELEMENT_DISCRETE` · 스프링 보).
- (다) (가)의 여덟으로 시작하고 판(version)을 올려 넓힌다 — 모르는 꼴은 review 로 낸다.

**덧붙여 정할 것 — DynaForge 판정 기억(재결속 · 연결)의 자리**
- (ㄱ) DB 표 하나(판째 · 지우지 않고 은퇴)에 계약 §4 꼴로 두고, 열쇠는 (StepForge 계보 열쇠, 덱 PID, 상황 서명)이다 — 다음 판의 파생이 읽는다.
- (ㄴ) 세션 파일(JSON)로 두고 파생할 때 새 세션으로 물려준다.

**권고 — (나) + (ㄱ)**. 까닭 — `deck.connections` 는 우리만 내고 우리만 다시 짓는다(StepForge 는 읽지 않는다). 다시 짓는 길이 키워드 족마다 다르므로(점용접 보 · 제약 · 덩어리)
낱말이 그것을 갈라야 한다 — 낱말이 많아도 남이 치르는 값이 없다. 기억은 세션을 건너 다시 쓰이고 사람이 고친 판이 정본이라 DB 표가 맞다. `role` 은 우리가 정하지 않는다 —
StepForge 가 닫힌 집합을 정하면(그쪽 묻는 것 6) 레시피 CAD 반쪽의 값을 그대로 받는다.

**짝과 부딪히는 자리** — StepForge 의 `role` 은 지금 자유 이름이다(위). 새 파트(add)에 연결을 붙이는 근거로 `suggestion.deck_pid`(닮은 옛 파트)를 쓸지 `role` 을 기다릴지 —
권고는 「`role` 이 오기 전에는 `suggestion.deck_pid` 를 근거로 쓰고 신뢰도와 함께 싣는다 · 둘 다 없으면 review」.

---

## 4. 일괄 덱을 세션 안 파일로 둘지 자식 세션으로 둘지 (P2)

**잰 사실**
- 일괄 길이 지금 없다 — `assemble` 은 한 덱에 여러 처리를 차례로 거는 것이지 값 묶음 N 개가 아니다(`tools/help/ops_help.py` assemble). 플랫폼 잡 하나 = op 한 번 = 산출은 같은 세션의
  `output`(`app/worker/runner_loop.py:863`)이고, 잡에 구조 결과 칸이 없다(Job 모델 — error_summary · warnings 뿐).
- 세션마다 `auto_changes` 한 줄이 나오고 입력 덱이 하나일 때만 자동 규칙이 돈다(`modules/auto/services.py:128-153`). 자식 세션 N 개는 원천 목록에 N 줄이다.
- 계획 E2E-3 은 한 후보에 기저(리브 두께)와 덱 변수(셸 두께)를 섞는다(포털 PLAN §5) — 한 덱에 두 꼴의 변경이 함께 든다.
- 덱 크기만큼 저장이 는다(보기 — 300 MB 덱 × 40 = 12 GB · 어림).

**선택지(자리)**
- (가) 일괄 덱은 그 세션 안 `variants/<일괄 열쇠 12>/<값 지문 12>.k`(새 종류 `variant` — 입력 덱으로 세지 않는다)로 두고, 같은 값 지문이 이미 있으면 다시 짓지 않는다.
- (나) 일괄 덱마다 자식 세션(derived_from = 기준 세션 · plan_key = 값 지문)을 짓는다 — `auto_changes` 에 저마다 한 줄이 나온다.
- (다) (가)로 두고, 사람 · LLM · 연구가 고른 후보만 「후보를 세션으로 올리기」 연산으로 자식 세션이 된다(그때 `auto_changes` 에 한 줄).

**덧붙여 정할 것 — 짓는 자리**
- (ㄱ) 기저 적용(DF-RL4)과 덱 변수(DF-RL5)를 **한 C++ op**(가칭 deck_variants — 기준 덱을 한 번 읽고 후보 N 개를 차례로 써 낸다 · 번호 그대로 검사 · 같은 품질 관문)으로 짓는다 — CLI SIF(pyKooCAE KooRemapperStep)에서도 같은 op 이 돈다.
- (ㄴ) 플랫폼 잡이 있는 op(applyfold · contact · matdb …)을 후보마다 바이너리로 다시 부른다(C++ 새 op 은 섹션 두께 · 질량 둘만).

**권고 — (다) + (ㄱ)**. 까닭 — 연구 한 번에 수십 개가 생기므로 세션 · 자동 규칙이 불지 않게 하고 고른 것만 모델로 올린다. (ㄱ)은 덱을 한 번 읽고(큰 덱에서 N 배 차이),
E2E-3 처럼 섞인 후보를 한 번에 짓고, CLI 와 플랫폼이 같은 동작을 한다.

**짝과 부딪히는 자리** — pyKooCAE PK-RL4(KMM 레시피 매개변수로 셸 두께 배율 · 재질 · 파트 옮기기 · 질량)와 같은 덱 변수가 두 곳에 생긴다. 5 와 함께 「덱 변수의 정본」 을
정해야 겹치지 않는다(권고 — 덱 바이트를 바꾸는 일은 경계 합의대로 DynaForge op 이 정본, KMM 레시피는 그 op 을 부르는 틀).

---

## 5. 평가 길 — DF-RL6 과 pyKooCAE PK-RL2 가운데 해석 제출의 주인 (P2)

**잰 사실**
- 지금 전각도는 DynaForge 사슬이다 — `auto_submit` → `stcx_fullangle_drop` 잡 → `postprocess` 예약 → sphere 리포트 → `auto_result`(`modules/auto/drop.py` 머리 주석).
  프로필은 `fullangle_26` · `fullangle_162` 둘뿐이다(`:39` — 코어 = 방향 × 2). 단일 낙하 · 자세 프로필은 없고, stcx 가 자세 목록을 받는지는 읽지 못했다(SmartTwinMCP 소스).
- `auto_result` 봉투는 `metrics[{name, label, unit, value, limit, limit_source, verdict}]` 다. 판정 이름이 `axis:partN`(쌍점 — `:503`)이라 계약 §7 이름 규칙 `[a-z0-9_]{1,40}` 밖이고,
  경계는 값 ≥ 기준이면 fail(`:500`)인데 계약 `criterion {op: "<=", value}` 는 같으면 pass 다.
- 연구 한 번은 평가 수십이다(E2E-3 다섯 바퀴 · PK-RL1 예산 40). 전각도 26 이면 평가 하나에 Slurm 잡 26 · 코어 52 다.
- pyKooCAE 는 KCR 시나리오 · Slurm · 결과 모으기 · DOE 를 가졌다고 요청서가 적었다 — 소스는 읽지 않았고 KooRemapperStep 자리는 찾지 못했다(아래 「못 읽은 것」).

**선택지**
- (가) 연구의 평가(후보 덱 → 해석 → KPI)는 pyKooCAE KCR 이 맡고, DynaForge 는 덱을 짓고(4 의 op · CLI) KPI 꼴과 핫스폿을 같은 낱말로 낸다 — 전각도 자동 사슬은 개정 따라가기 모델에만 쓴다.
- (나) 모든 해석 제출은 DynaForge(`auto_submit` — 전각도 · 새 단일 자세 프로필)가 맡고, pyKooCAE 연구는 그 도구를 불러 결과 봉투를 받는다.
- (다) 변수 꼴로 나눈다 — morph_basis · deck_param 후보는 pyKooCAE KCR, cad_op 후보와 개정 모델은 DynaForge 자동 사슬(허브 HB-RL4 뒤)이 맡는다.

**덧붙여 정할 것 — KPI 봉투 맞추기**
- (ㄱ) `auto_result` 에 계약 §7 꼴 `kpis` 객체를 **더한다**(이름 `axis_partN` · `criterion {op: "<", value}` — 지금 판정 경계 그대로) · `metrics` 목록은 그대로 둔다.
- (ㄴ) `metrics` 의 이름과 경계를 계약 꼴로 **바꾼다**(이름 `axis_partN` · 같으면 pass) — 판을 올리고 포털 자동 파이프라인 계약 v1.2 에 싣는다.

**권고 — (가) + (ㄱ)**. 까닭 — 제출하는 자리가 둘이면 같은 stcx 를 두 길로 부른다. KCR 은 이미 DOE · 의존 사슬 · 결과 모으기를 가졌고 CLI SIF 로 우리 op 을 부를 수 있다.
우리 사슬은 세션 · 리포트에 묶인 한 모델 무거운 해석(방향 26 ~ 162)에 맞다. (ㄱ)은 자동 파이프라인 계약 v1.1 을 그대로 두고, 우리 캠페인 여유 표의
「같거나 넘으면 넘은 각도」 를 `op: "<"` 로 정확히 옮긴다(판정이 바뀌지 않는다).

**짝과 부딪히는 자리** — PK-RL2 가 둘이 정하라고 했다. pyKooCAE 쪽은 그 세션 사용자가 시작 시점 · 범위를 아직 정하지 않았다(포털 checklist 12-12). 이 답은 pykoocae-53 과
맞춘 뒤 회신한다.

---

## 6. 파생 세션의 꼴 — 주인 · 과제 칸 · 인클루드 · 초안 (P1 · 새로 나온 갈림길)

**잰 사실**
- 세션 칸 — `linked_cad{project_id, revision}`(`models.py:89` · `sessions/schemas.py:54-59`) · `task_key` · `dev_rev`(0027) · visibility 기본 private · status active | archived.
  세션 계보 칸은 없다(파일마다의 `meta.imported_from` 만 있다 — `sessions/routes.py:282-331`). 마지막 이관은 0034 다.
- 자동 낙하 확인이 막는 것 — task_key · dev_rev 빈 칸 · 입력 덱 ≠ 1 · 덱의 `*INCLUDE`(`auto/drop.py:135-171`). 자동 실행은 제출 계정 소유 세션에 덱을 복사해 돈다(`:200-213` —
  linked_cad 는 옮기지 않는다).
- 판 2 이월은 인클루드 덱이면 주 덱만 고치고 `*INCLUDE` 줄을 그대로 둔다(`CarryoverApply.cpp` 머리 주석). 그대로 두면 파생 세션은 자동 낙하에서 `deck_include` 로 막힌다.
- StepForge `set_revision` 은 과제마다 rev_label · task_code · dev_rev · 접힘 상태를 싣는다(`app/mcp_server.py:40839`) — 같은 개정의 접힘 상태는 과제가 따로다.
- 계약 §5 단계 1 은 「linked_cad.project_id 가 앞 판인 세션」 을 찾는다 — 지금은 한 과제에 세션이 여럿 묶일 수 있고 막는 것이 없다. 초안 세션(review 남음)과 다시 적용한 세션이 같은 개정에 둘 선다.

**선택지**
- (가) 파생 세션의 주인 · 보이기는 앞 세션 그대로이고(서비스 계정이 지어도 주인은 앞 세션 주인 · 지은 신원은 `derived_from.by` 감사 칸), task_key 는 앞 세션 것을, dev_rev 는 부른 쪽이 준 값(허브가 StepForge 새 개정의 dev_rev 를 넘긴다)이 있으면 그것을 없으면 앞 세션 것을 물려받으며, 인클루드 덱은 적용 뒤 펼친 한 파일을 입력 덱으로 두고 원래 닫힘은 `carryover` 종류로 남긴다.
- (나) (가)와 같되 인클루드는 그대로 둔다 — 자동 낙하는 `deck_include` 로 막히고 사람이 `extract-parts` 로 펼친다.
- (다) 파생 세션은 부른 신원의 것이다(서비스 계정이면 서비스 계정 소유 · 앞 세션 주인에게 보이기를 넓힌다) — 과제 칸 · 인클루드는 (가)와 같다.

어느 것을 골라도 같이 두자고 권하는 문장 — 「review 가 남은 파생은 `derived_from.state = draft` 로 표시하고 `auto_changes` 줄에 그 표시를 싣는다(자동 규칙을 돌릴지는 포털이 정한다) ·
같은 개정에 파생 세션이 여럿이면 계보의 머리(가장 늦은 final)를 다음 판의 원천으로 알려 준다.」

**권고 — (가)**. 까닭 — 사람이 보던 모델 자리에 새 모델이 서야 하고(서비스 소유면 그 사람 세션 목록에 안 보인다), 자동 규칙이 바로 돌려면 과제 칸 · 한 파일이 필요하다.
펼치기는 인클루드를 고치지 않으므로 11-07 「주 덱만 고침」 과 부딪히지 않는다(공용 인클루드는 사본이 된다 — 보고에 싣는다).

**짝과 부딪히는 자리** — `auto_changes` 줄에 계보 · 초안 칸을 더하면 포털 자동 파이프라인 계약 v1.2 거리다(HB-RL2 가 이미 v1.2 를 말한다). 다음 판의 덱 등록(SF-RL1)은 펼친 덱의
sha256 을 쥔다 — 판마다 제 덱을 등록하므로 문제없다.

---

## 7. 나눠 쓰는 절점 — 새 길(follow · tie · 모프 기저 · 덱 변수)의 정책 (P1 · 새로 나온 갈림길)

**잰 사실**
- 11-07 결정 — 이월 적용은 나눠 쓰는 절점(격자 요소 · 보 · 이산 · 질량 · 안전띠 · 플롯)이 있는 PID 를 옮기지도 바꾸지도 지우지도 않는다(`CarryoverApply.cpp` ⑥ `:1183-1239`).
- `applyfold` 는 군끼리 나눈 절점만 거절하고 **군 밖 파트와 나눈 절점은 보지 않는다**(`src/commands/applyfold.cpp:258-274`) — 옮기면 이웃 요소가 말없이 늘어난다.
- 품질 관문은 새로 뒤집힌 솔리드(야코비안 ≤ 0) · 뒤집힌 셸 법선만 본다(`CarryoverApply.cpp:2010-2054`). 계약 §2 의 `quality.min_ratio` 는 지금 재지 않는다.
- 모프 기저(계약 §8)는 StepForge 가 PID 몇 개(`pids`)의 절점 변위장을 내는 꼴이다 — 이웃과 나눈 경계 절점은 옮기는 것이 자연스럽다(이웃 요소가 함께 늘어난다).

**선택지**
- (가) 새 길(모프 기저 · 덱 변수 · 파생) 모두 11-07 처럼 나눠 쓰는 절점이 있으면 거절하고 목록을 낸다 — `follow` · `tie` 는 짓지 않는다.
- (나) 이월 적용의 `shared_nodes` 는 `refuse`(기본) | `follow` 둘만 짓는다 — `follow` 는 transform · morph 줄에서 나눠 쓴 절점을 움직이는 쪽으로 옮기고 이웃 요소에 품질 관문(뒤집힘 · 최소 야코비안 비)을 건다, remesh · delete 줄은 여전히 거절이다, 모프 기저 · 덱 변수의 옮김은 `follow` 로 돌고 기저가 `pids` 밖 절점을 옮기면 거절한다.
- (다) (나)에 `tie` 를 더한다 — remesh · delete 줄의 나눠 쓴 절점을 이웃 쪽에 남기고 새 조각 겉면과 `*CONTACT_TIED_*` 로 잇는다.

**권고 — (나)**. 까닭 — `tie` 는 접촉 정의 · 면 짓기 · 물리 바뀜(공유 절점 → 묶음)이 커서 P1 에 넣으면 품질을 받치기 어렵다(11-07 적대적 검토가 조용히 틀린 덱 경로 열하나를
찾은 op 이다). `follow` 는 강체 · 모프에서 수치로 검사된다. 덱 변수의 파트 옮기기는 applyfold 의 빈 검사(군 밖 나눔)를 같이 막는다.

**짝과 부딪히는 자리** — 계약 §6 표가 `tie` 를 싣는다 — (나)를 고르면 「tie 는 조사 뒤(P3 이후)」 로 회신한다. 품질 관문에 최소 비를 더하면 계약 §2 `min_ratio` 를 채울 수 있다.

---

## 8. 요약 상한과 거절 목록 — 계약 §2 · §11 과 실측 충돌 (P1 · DF-RL7 · 새로 나온 갈림길)

**잰 사실**(계약 §2 꼴에 파생 요약 칸을 채운 압축 JSON · 한국어 그대로 — 셈 스크립트는 이 조사 기록에)
- 거절 0 줄 — 643 자. 거절 앞 20 줄(pid · kind · 수 · 첫 자리) — 1,995 자. 한 줄 까닭까지 20 줄 — 3,395 자. 한 줄 까닭 10 줄 — 2,025 자. (pid · kind · 수) 셋만 20 줄 — 1,435 자.
  낱말별 묶음(낱말 다섯 · 수 · 앞 PID 넷) — 893 자.
- 우리 거절 글(`problem` detail)은 한 줄이 보통 100 자를 넘는다(`CarryoverApply.cpp` ⑦ node_ref 등). 거절 낱말은 53 가지다(같은 파일의 `problem(…, "낱말"` 호출 grep — 다른 길로 쓰는 낱말은 세지 않았다).
- 요청서 DF-RL7 은 「1,500자 안 — … 거절 목록 앞 20」 을 함께 적었다 — 실측으로는 셋 칸만 남겨야 겨우 들어간다(1,435 자 · 다른 칸이 늘면 넘는다).

**선택지**
- (가) 요약은 1,500 자를 지키고 거절은 낱말별로 접는다(`{낱말: {수, 앞 PID 다섯}}`) — 줄 목록은 `view="refusals"` 쪽 보기(20 줄 + next_cursor · 한 줄 120 자)로 따로 준다.
- (나) 요약에 거절 앞 20 줄을 싣되 줄을 (pid · kind · 수) 셋으로 줄이고 까닭 글은 뺀다 — 1,500 자를 넘으면 `truncated` 와 함께 자른다.
- (다) 거절이 있을 때만 요약 상한을 3,000 자로 올리자고 계약에 청한다.

**권고 — (가)**. 까닭 — 상한을 지키면서 LLM 이 거절을 다룰 때만 쪽 보기를 부른다(계약 §0-2). (나)는 칸이 하나만 늘어도 넘고, (다)는 상한을 숫자로 둔 까닭(RL-D10)과 어긋난다.

**짝과 부딪히는 자리** — StepForge SF-RL3 의 요약(review 셋까지 · 바뀐 것 20 줄)도 같은 셈이면 넘을 수 있다 — 회신에 이 실측을 함께 싣는다.

---

## 이름 후보 — 지을 때 사용자 확인(번호 밖 · 메모리 feedback-confirm-naming)

| 자리 | 후보 | 비고 |
|---|---|---|
| 파생 연산(REST · MCP) | `derive_session_from_carryover` · REST `POST /sessions/{id}/derive` | 쓰기(`_ADD_OUT` · 같은 계획 · 같은 덱이면 같은 세션 — idempotent) |
| 계보 읽기 | `session_lineage` | 읽기 · 앞뒤 세션 20 줄 |
| 기저 · 덱 변수 일괄 C++ op | `deck_variants` | 4 의 (ㄱ)을 고르면 |
| 후보를 세션으로 | `promote_variant` | 4 의 (다)를 고르면 |
| 핫스폿 계약 꼴 | `report_hotspots` 에 `view="contract"` 를 더함 · 또는 `export_hotspots` | 새 도구를 줄이려면 앞의 것 |

## 회신에 함께 실을 작은 바로잡음(계약 v0.1)

- §7 「mm-t-s → MPa · mm · ms」 — mm-t-s 의 시간은 s 다(ms 는 g-mm-ms). 단위를 덱 단위계 그대로 적는다는 원칙은 맞다.
- §1 · §5 `plan_key` — StepForge 코드에 정의가 없다 → 1 의 제안(plan.json sha256 앞 12).
- §9 핫스폿 `elem` — sphere 압축 리포트에는 `peak_element_id` 가 없다(`app/reports/parser.py` _sphere_hotspots 의 compact_note). deep 은 있다. KooD3plotReader 후처리(PK-RL3)와 같이 정한다.
- §9 `xyz_mm` — 리포트 군집 중심은 결과(d3plot) 틀이다(`modules/campaigns/hotspots.py` 머리 — 덱 틀 = 결과 틀 + 이동값). 우리는 덱 번호(요소)로 덱의 처음 자리를 다시 재서 낸다.
- §7 덱 변수의 대상 — 접촉 마찰을 고치는 길은 지금 접촉 **순번**(`contact_index` — `src/commands/contact.cpp:991`)뿐이다. 판이 바뀌면 순번이 밀리므로 변수의 target 은 접촉 ID · 제목으로 받자고 적는다.
