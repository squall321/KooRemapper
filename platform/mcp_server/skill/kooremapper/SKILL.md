---
name: kooremapper
description: >
  LS-DYNA K파일에 메쉬 매핑/응력/재메쉬/해석셋업 등 전체 오퍼레이션을 적용하고 결과를
  내려받는다. "K파일 매핑/prestress/squeeze/assemble/메쉬 변환/접촉/하중/경계조건"
  같은 LS-DYNA 전처리 요청에 사용. KooRemapper MCP 서버(도구)가 연결돼 있어야 한다.
---

# KooRemapper

LS-DYNA `.k` 파일을 다루는 KooRemapper 플랫폼을 Claude에서 사용하는 스킬.
모든 작업은 **세션(프로젝트)** 단위로 파일을 모아두고, **오퍼레이션**을 적용해
산출물(.k/.dynain/.csv)을 만들어 내려받는 흐름이다.

## 표준 워크플로

1. **무엇을 할지 정한다** — `list_operations()` 로 전체 op 요약을 본다.
   원하는 op를 고르면 `describe_operation(op)` 로 **args_schema**(인자 JSON Schema),
   입출력, 예제 args를 확인한다. **args는 반드시 이 스키마를 따른다.**
2. **세션 준비** — 기존 세션은 `list_sessions(q="이름")`(행의 `main_deck` 으로 어느 덱인지 가린다), 없으면 `create_session(name)`.
3. **파일 업로드** — `upload_kfile(session_id, filename, content)`.
   업로드 즉시 백엔드가 `info`로 노드/요소/파트/bbox/`*INCLUDE`를 파싱한다.
   "이 파일 안에 뭐가 있나"는 `list_session_files(session_id)` 또는 `inspect_file(...)`.
   덱이 `*INCLUDE` 로 나뉘어 있으면 인클루드 파일도 올린다(하위 폴더면 `filename="sub/part.k"`). 순서는
   상관없다 — 인클루드가 나중에 들어오면 그것을 가리키는 덱의 meta 를 다시 잰다. 빠진 것은
   `session_includes(session_id)` 로 본다 — 빠진 채로는 `run_operation` 이 422 로 막는다.
   「이 덱이 뭐야」 · 「돌려도 되나」 · 「왜 오래 걸리나」 는 `deck_overview(session_id)` — 질량 · 단위계 · 시간 간격을 정하는 파트 · 돌릴 준비 ·
   눈에 띄는 것을 한 번에 준다(콘솔 세션 화면의 「개요」 와 같은 값).
   수십 KB 를 넘는 덱은 대화로 나르지 않는다 — `deck_upload_instructions(files=[...])` 가 주는 curl 명령을 파일이 있는 곳에서 돌린다.
   다른 도구(부품 앱 등)로 고친 덱을 돌려줄 때는 `create_session(name, derived_from={"session_id": 원본, "app": ...})` 로 출처를 적은 새
   세션을 **먼저** 만들고, 거기에 덱과 인클루드를 올린 뒤, `compare_decks(session_id)` 로 원본과 견준다(`verdict` 가 broken 이면 넘기지 말고 `checks` 의 줄부터 고친다).
4. **실행** — `run_operation(session_id, op, args)` → `job_id`.
   - 파일 인자(예: bent_mesh, flat_mesh, model)는 **세션 내 파일명**을 그대로 쓴다.
   - YAML 계열 op는 args가 곧 설정 키다. `config_style: "freeform"` op는
     `args = {"config": { ... }}` 형태로 전체 설정 객체를 넣는다.
5. **대기/확인** — `get_job(job_id)` 로 status가 `succeeded`/`failed`가 될 때까지 폴링.
   실패면 `get_job(job_id, include_logs=true)` 로 stderr를 보고 args를 고쳐 재시도.
   `warnings` 가 붙어 있으면 읽는다 — 입력 덱이 정의되지 않은 세트·파트·섹션·재질·절점·요소를 가리킨다는
   경고다(막지는 않는다. LS-DYNA 는 그런 덱을 키워드 단계에서 멈춘다). 로그의 `[WARN]` 줄도 앞 20줄까지 여기 실린다 —
   성공한 잡에도 붙으므로 끝난 뒤 꼭 본다(넘으면 남은 수가 끝줄에 있다).
6. **결과 회수** — `get_job_outputs(job_id)` 로 산출 file_id 확인 →
   `download_result(session_id, file_id)` 로 내용을 받는다.

## 인자 작성 팁

- **positional op**(map/shellmap/prestress/strain/info 등): args 키 = 파일/플래그 이름.
  예) map → `{"bent_mesh":"bent.k","flat_mesh":"flat.k","output":"mapped.k"}`
- **structured yaml op**(relax/implicit/modal/database 등): 평평한 키.
  예) relax → `{"model":"m.k","output":"r.k","level":2,"mode":"explicit"}`
- **freeform yaml op**(assemble/contact/ale/offset/merge/battery 등): 전체 설정을 config로.
  예) assemble → `{"config":{"base_model":"model.k","output":"result","operations":[...]}}`
- 잘 모르면 `describe_operation(op)` 의 `example.args` 를 거의 그대로 쓰고 파일명만 바꾼다.
- **구조화 op 은 스키마에 없는 키를 422 로 거절한다**(`Additional properties are not allowed`). 키를 덧붙이지
  마라 — 예) `rebind_entities_after_remesh` 에는 `model` 이 없다(`old_deck`·`new_deck`·`entities` 를 쓴다).

### 모르는 열거값은 이제 rc=1 이다

예전에 조용히 기본값으로 떨어지던 값들이 지금은 오류로 끝나고 산출물도 안 나온다.
`describe_operation(op)` 의 `keys[].values` 를 그대로 따르라. 자주 틀리는 것들.

- `restack` 의 `element_type`(층별 포함): `solid` / `tshell` / `shell` 만. 대소문자까지 맞춰야 한다(`SOLID` 도 거절).
- `matdb` 의 `damping_preset`: `smartphone_drop` / `smartphone_drop_aggressive` / `quasi_static` / `off` 만(키 생략은 허용).
- `boundary` 의 `select`: `direction` / `all` / `set`. `rbe` 의 `select`: `direction` / `all` (여기엔 `set` 이 없다).
  `load` 의 `select`: `direction` / `set` / `tied` (여기엔 `all` 이 없다). 세 op 이 서로 다르다. `tied` 는 `part` 로 적은 파트 쪽 면에만 건다
  (상대 파트 면에는 걸지 않는다).
- `contact` create 의 `type`: 약칭(`auto`·`automatic`·`tied`·`tied_thermal`·`thermal`·`tiebreak`·`mortar`·`tied_mortar`·`single`·`eroding`·`forming`
  11종)이나 전체 `*CONTACT_` 키워드를 쓴다. 대소문자는 가리지 않고 `-` 는 `_` 로 읽는다.
  모르는 값은 rc=0 이지만 대문자로 그대로 나가 LS-DYNA 가 거절하므로, job 로그의
  `not a known contact keyword` 경고를 확인하라. **`assemble` 안에서도 같은 11종 약칭을 쓴다**(2026-09-18 확인) —
  예전에는 `assemble` 에만 `tied_thermal`·`thermal`·`tiebreak` 가 없어 LS-DYNA 에 없는 `*CONTACT_TIED_THERMAL` 이 나갔다.
  Card 3 뒤에 필수 카드가 있는 형 — `tied_thermal`·`thermal`(THRM 1)과 `tiebreak`·`eroding`(Card 4) — 은 `assemble` 도
  단독 `contact` 와 같은 키(`option`·`nfls`·`sfls`·…·`k`·`ftosa`·…)로 같은 필수 카드를 쓴다(2026-10-24 — 10-23 엔 rc=1 로 거절했고,
  그 전엔 Card 1-3 만 써서 LS-DYNA 가 다음 줄을 그 카드로 읽는 덱을 냈다). `assemble` 의 contact 항목은 키 순서 · 인라인
  `slave: { pid: 1 }` · 블록 `pids:` 목록과 상관없이 같게 읽고, 못 읽는 숫자 · 빠진 slave/master 는 rc=1 이다(단일면 형은
  slave 가 없으면 SURFA 0 = 모든 파트). 예전엔 인라인 · 블록 목록 · 첫 키가 다른 항목을 버려 **접촉이 안 생겼는데 rc=0** 이었다.
  `tiebreak` 은 `option` 을 줘야 하고(매뉴얼 Card 4 의 OPTION · NFLS · SFLS 는 required), option 이 1 이 아니면
  `nfls`·`sfls` 도 줘야 한다(안 주면 0 이라 곧바로 떨어진다). 빠지면 rc=1 이다.
  `tied_mortar` 는 `*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_MORTAR_TIED` 다(예전 `TIED_SURFACE_TO_SURFACE_MORTAR` 는 없는 키워드였다).
- 단독 op(`wrap`·`update`·`restack`·`bend`·`indent`·`formstrain`·`convert`·`refine`·`elform`·`disconnect`·`iga`·`warpage`·`offset`)는
  `output` 이 비면 rc=1 이다.
- 결과 덱에 `nan`/`inf` 가 있으면 파일을 쓰지 않고 rc=1 이다. 같은 이름의 지난 결과는 지워지지 않고 남으므로,
  실패한 job 의 산출물 목록에 옛 파일이 보이면 새 결과로 오해하지 마라.

### `restack`·`merge` 의 rc=1 은 '설정이 틀렸다' 가 아닐 수 있다

두 op 은 원 파트를 비우므로(층마다 새 PID / 합친 PID 하나) 그 파트·요소·노드를 가리키던
`*SET_PART_*`·`*CONTACT_*`·`*DAMPING_PART_*`·`*BOUNDARY_SPC_NODE` 같은 카드가 붕 뜬다.
옮길 수 있는 것은 옮기고, **옮기지 못한 자리가 남으면 덱은 쓴 채 rc=1** 로 끝난다(기본 `pid_refs: strict`).
job 은 `failed` 로 보이지만 산출 덱은 있다 — `get_job(job_id, include_logs=true)` 로 설정을 고치기 전에,
산출 덱 머리(`*KEYWORD` 바로 뒤)의 **`$ KOOREMAPPER-PIDREF` 블록에서 무엇을 못 옮겼는지 먼저 읽어라**
(등급 `moved`/`left`/`manual`/`unknown`/`maybe`, 줄 번호는 입력 덱 기준). 알고도 넘기려면
`pid_refs: warn` 을 주면 같은 보고를 하고 rc=0 이다(`strict`·`warn` 둘뿐, 그 밖의 값은 rc=1 + 산출물 없음).


## 자주 쓰는 op

- `map` / `shellmap` : flat → bent 매핑(코어)
- `prestress` / `strain` : 초기응력 / 변형률
- `squeeze` / `wrap` / `bend` / `indent` / `warpage` : 변형 + prestress
- `assemble` : 여러 op 순차 파이프라인
- `convert` / `refine` / `tetremesh` / `meshfix` : 메쉬 변환·재메쉬
- `implicit` / `modal` / `relax` / `ale` / `stabilize` : 해석 셋업
- `contact` / `load` / `boundary` / `rbe` : 접촉·하중·경계조건
- `info` / `modelmeta` : 메쉬 정보 조회 · 파트 인벤토리(부피·면적·재질) — 인클루드 닫힘까지 읽는다
- `id_floor` / `cad_solid_merge_to_deck` : StepForge 조각을 덱에 넣는다(아래)
- `place_fragment` : 부품 앱(방열 시트 · 무선충전 · 패키지 · 회로 기판)이 낸 조각 덱을 파트 자리에 넣는다 — 번호 · 자리 · 단위 · 참조를 함께 바꾼다
- `pressmap` / `prestressgate` : 겹쳐 그려진 폼 · 테이프를 자리마다 높이에 맞춰 누르고 초기응력을 적는다 / 그 초기응력이 이력과 맞는지 해석 앞에서 본다
- `relaxbundle` → (솔버) → `relaxjudge` → `statetransfer` : 눌린 부품의 초기응력을 이웃과 균형 맞추는 세 걸음 — 작은 묶음을 자르고, 정말 풀렸는지 판정하고, 풀린 상태를 낙하 덱에 옮긴다. `relaxjudge` 의 「판정 못 함」(끝 코드 3)은 합격이 아니다. `relax` 는 덱 전체에 이완 카드를 넣고 빼는 다른 op 이다
- `rebind_entities_after_remesh` : 재메시 뒤 덧붙인 블록을 새 번호에 다시 묶는다(아래)
- `section` / `surfview` / `stackdiagram` : **격자를 그림으로 본다**(아래)
- `neutralaxis` : 적층의 EI 가중 중립축·굽힘강성

> meshfix는 gmsh 바이너리가 필요할 수 있다(`requires_gmsh`). 실패 시 로그를 확인하라.
> `preview: true` 는 gmsh 를 부르지 않고 미리 짚기만 한다(아래).

> 2차 솔리드(TET10 ELFORM 16·17 · 20/27/64절점 육면체 23·24·29)는 **코너로 잰다**(2026-10-17 — 리더가 절점 칸을 다 읽는다).
> `modelmeta` 는 그 파트에 `second_order: true` · `geometry_basis: "corners"` 를 달고 값을 숫자로 낸다(휜 모서리는 곧게 본다).
> 그림 셋도 그린다. `null` 은 기하를 믿을 수 없는 파트뿐이다 — 코너 차례를 매뉴얼이 적지 않은 ELFORM 25~28 과
> 절점 칸이 모자란 카드(노드를 8+2 로 쪼갠 덱) — `geometry_basis: null` + `geometry_reason`/`mass_reason`. 그림 셋은 그 파트를
> 거절한다. `null` 을 0 으로 읽지 마라. 모자란 카드가 있을 때만 `model.orphan_nodes` 가 상한이라 `null` + `orphan_nodes_reason` 이다.

## 덱을 고치는 op 이 **쓰지 않고** 멈추는 자리

조용히 틀린 덱을 내느니 멈춘다. rc=1(이나 0 이 아닌 값)이면 로그에서 까닭과 줄 번호를 먼저 읽어라.

- `meshfix` — 지울 절점을 세트·SPC·하중·이력·CNRB 가 가리키면 같은 파트의 새 절점(옛 자리에서 `snap_tolerance`
  안)으로 바꿔 쓴다. 못 풀면(내부 절점 · 인클루드 안 · 자유형식 줄) 덱을 쓰지 않는다. `preview: true` 로 gmsh 없이
  그 카드를 미리 짚을 수 있다(덱을 쓰지 않는다). 표면 절점이면 `boundary_nodes: fixed` 가 원래 번호를 지킨다.
- `hfdamp` 선택형 — 인클루드를 다 못 읽었는데 대상 파트가 없으면 전체 감쇠로 바꾸지 않고 멈춘다(rc 1).
- **덱을 고쳐 쓰는 op 은 주 덱만 고친다** — 대상(파트의 요소 · 재질 · CNRB · 지울 카드 · 지울 키워드)이 인클루드 안에만 있으면
  rc 1 로 멈추고 `flatten_includes` 를 안내한다(ale·convert·restack·load·tetremesh … 27개 op). 사용자가 원하면 config 에
  `flatten_includes: true` 를 넣어 다시 돌려라 — 닫힘을 펼쳐 `*INCLUDE` 없는 한 덱으로 고친다(안 쪼갠 덱과 같은 산출).
  「모든 파트」 op 은 주 덱에 파트가 있으면 그것만 고치고 인클루드 파트는 고치지 않았다고 `[WARN]` 으로 말한다 — 그 줄을 사용자에게 전하라.
  주 덱만 읽는 op(map · strain · squeeze · database …)이 `*INCLUDE_TRANSFORM` · 못 찾은 인클루드를 지나칠 때 내는 `[WARN] 「덱」 — …` 도 같다.
- 메시를 다시 쓰는 op(`map` · `shellmap` · `squeeze` · `unfold` · `tetremesh`) — 덱이 선언한 칸 폭 하나(맨 `*KEYWORD` 8 · `I10=Y` 10 ·
  `LONG=Y` 20)로 쓴다. 번호가 그 칸에 안 들어가면(맨 `*KEYWORD` 덱의 `*NODE %` 블록에 9자리 번호) 쓰지 않는다(rc 1) — 번호를 낮추거나
  `*KEYWORD I10=Y` 로 선언한 덱으로 다시 돌리게 하라. `tetremesh` 가 새로 낼 번호가 정수 상한 2147483647 을 넘는 덱도 rc 1 이다
  (번호를 낮추게 하라). `tetremesh` 는 리더가 읽은 셸 · 두께 셸 블록을 줄째 옮기지만, 안 읽는
  변형(`*ELEMENT_SHELL_COMPOSITE` …)과 메시 밖 카드는 산출에 없다 — 원본 덱에서 옮겨 붙여야 한다고 알려라. 안 읽는 솔리드 · 셸 · 두께 셸
  변형은 `[WARN]` 이 키워드마다 블록 수 · 데이터 줄 수를 찍는다 — 그 줄을 사용자에게 전하라(솔리드 변형의 요소는 다시 나뉘지도 않았다).
  그 밖의 것(빔 · 메시 밖 카드)은 **경고 없이** 없다.

## StepForge 조각 넣기 · 재메시 뒤 다시 묶기

두 앱은 서로를 부르지 않고 파일로만 주고받는다. 이미 있는 덱의 바이트를 바꾸는 일은 이쪽이, STEP 형상과
거기서 짓는 조각은 StepForge 가 맡는다.

1. **번호 바닥** — `id_floor`(`model`·`output`). 산출의 `node_start`·`elem_start`·`pid_start`·`sid_start` 를
   StepForge `export_part_fragment` 에 **이름 그대로** 넘긴다(대역표는 없다 — 요청할 때 발행한다). 받은 대응표를
   `fragment_map` 으로 다시 주면 범위마다 `above`/`below`/`unused` 를 말한다(`below` 면 rc 1). 네 번호 가운데 하나라도 LS-DYNA
   정수 상한(2147483647)을 넘으면 번호를 내지 않는다(rc 1 · JSON 없음) — 덱의 번호를 낮춘 뒤 다시 돌려야 한다.
2. **넣기** — `cad_solid_merge_to_deck`(`model`·`output`·`fragment`·`fragment_map`). 대응표 칸 집합·`unit`·
   `frame: world`·`coord_sha` 가 하나라도 계약과 다르면 아무것도 쓰지 않는다(rc 1). 바닥 위 조각은 번호를 옮기지
   않아 대응표 번호가 곧 덱 번호다. 세트가 든 조각(`ranges.sid` 가 null 이 아님)은 아직 받지 않는다.
3. **재메시 뒤** — StepForge 는 메시 잡마다 덱 전체를 다시 번호 매긴다. 그 위에 덧붙인 블록(세트·SPC·하중·이력·
   접촉·CNRB·파트 감쇠·초기응력 …)은 `rebind_entities_after_remesh`(`old_deck`·`new_deck`·`entities`·`output`, 선택
   `range_diff`·`tolerance`)로 새 번호에 다시 묶는다. 절점은 (파트 제목, 좌표) · 파트는 `*PART` 제목 · 요소는 (파트 제목,
   절점 좌표 집합)으로 **정확히** 짝짓는다 — `tolerance` 는 **사용자가 줄 때만** 넣어라(같은 파트 안 그 거리의 새 절점이
   하나일 때만 짝짓는다 · 물리가 그만큼 바뀐다). 하나라도 못 풀면 쓰지 않는다. 두 덱은 인클루드로 쪼개져 있어도 된다
   (닫힘을 다 읽어야 받는다).
4. **이월 적용** — CAD 개정이 오면 StepForge 가 덱 PID 마다 처리(그대로 · 강체 옮김 · 모프 · 바꿔 넣기 · 지우기 · 사람 확인 ·
   새 파트)를 정해 `plan.json` 과 변위장 `field_<PID>.bin` · 조각 `fragment_<PID>.k` 를 낸다. `apply_carryover_plan`(`model`·`plan`·
   `output`, 선택 `report`)이 그것을 덱에 적용한다. 동반 파일은 plan.json 과 **같은 폴더**에 함께 올린다. 계획이 그 덱의 sha256 을
   고정하므로 덱은 받은 바이트 그대로 준다. 사전 검사(덱 · 파일 지문, 나눠 쓰는 절점, 바꿔 넣거나 지우는 파트를 절점 · 세그먼트 ·
   요소로 가리키는 세트 · 접촉, 번호 바닥 …)에 하나라도 걸리면 덱을 쓰지 않고(rc 1) 보고 JSON 에 걸린 것을 **모두** 적는다 —
   그 보고를 사용자에게 그대로 전하라. 계획은 판 1 · 2 를 받는다 — 판 2 는 셸 두께가 바뀐 모프의 새 섹션 `section_<PID>.k` 도
   동반 파일이다(옛 섹션 카드를 그대로 옮겨 SECID · 두께만 바꾼 카드여야 한다). 판 2 는 줄마다 그 파트의 덱 자리를 싣는다 — 우리
   셈과 다르면 바꾸는 줄은 `deck_range` 로 거절, 그대로 · 사람 확인 줄은 경고다. **인클루드가 있는 덱은 판 2 계획만** 받는다 —
   `deck.includes` 가 덱의 닫힘과 같아야 하고, 끌어온 파일은 덱 옆 같은 상대 경로에 둔다. 닫힘 전체를 읽기만 하고 **주 덱만
   고친다** — 바꿀 파트의 요소 · 절점 · `*PART` · 옛 섹션 카드가 인클루드 파일에 있으면 `include_edit` 로 거절한다(파일 · PID ·
   무엇 목록을 사용자에게 전하라). 산출은 덱과 같은 폴더에 쓴다(`*INCLUDE` 줄을 그대로 둔다). **새 파트의 접촉** — 기본(`new_part_contacts: report`)은
   덱을 그대로 두고 물려받을 수 있는 접촉과 경고 `new_part_no_contact`(드는 접촉이 하나도 없다 — 뚫고 지나간다)만 낸다. 그 경고가 있으면 보고
   `added[].contacts` 를 사용자에게 보이고, 닮은 옛 파트가 맞다고 확인받은 뒤 `inherit` 로 다시 돌린다. 옵션이 어느 쪽이든 사람이 지을 것은
   `review` 에 있다 — 점용접 같은 연결, 닿았는데 접촉이 없는 옛 파트(경고 `new_part_touch_no_contact`), 새 파트가 빠진 카드(초기 속도가 빠지면 경고
   `new_part_no_initial_velocity` — 새 파트만 멈춘 채 풀린다. `new_part_velocity: inherit` 면 맞닿은 이웃 파트의 초기 속도를 새 카드로 걸고,
   이웃들의 속도가 다르거나 모르면 걸지 않고 그 경고에 까닭을 적는다 — 그 까닭을 사용자에게 전하라). `gap_mm` 이 있는 묶음은 새 파트가 상대에서 그만큼 떨어져 있으니 확인받는다. 우리가 참조를 읽지 못하는 키워드
   (`ref_unscanned`)나 리더가 담지 않는 요소 블록(`opaque_elements`)이 있는 덱은 바꿔 넣기 · 지우기(뒤의 것은 모든 형상 줄)를
   거절한다 — 못 본 채 넘기지 않는다. 회전이 있으면 재료 축 · 좌표계는 돌리지 않는다는 경고가 붙는다.

## 격자를 **보는** 법 (그림 도구 셋)

덱은 숫자로만 보이지 않는다 — 서버가 SVG 를 구워 준다. 의존성 0 이고 3D 렌더러가 없다.

| 도구 | 무엇을 보나 | 언제 |
|---|---|---|
| `mesh_section_figure` | 평면으로 **잘라** 층 경계·두께·재질 | 적층의 층을 재고 싶을 때. `compare_file_id` 로 두 덱을 한 그림에(`panels`=칸마다 따로, `overlay`=같은 평면에 겹침) |
| `mesh_surface_figure` | **자유면**만 직교투영(겉모습) | "이 덱이 어떻게 생겼나" |
| `mesh_stack_diagram` | 층 **모식도** + 중립축·기하 중심면 | 층 수와 중립축을 한 그림에. 평면을 고를 필요가 없다 |

그림은 **이미지 블록**(PNG, 크면 JPEG)으로 함께 온다 — 게이트웨이가 그것을 저장해 리포트로
옮긴다(`figure_to_report`). 꼴·크기는 `figure_png`, 못 만들었으면 까닭이 `figure_png_error` 다.
그래도 그림의 요지를 **숫자로** 함께 준다 — 단면은 매니페스트 + `figure_numbers`(확대 배율·최소피처
px), 나머지 둘은 `report`(콘솔 숫자). **그 숫자를 먼저 읽어라** — 비등방 확대 그림은 눈으로만 보면
두께를 오해한다. 벡터 원본은 `download_result(session_id, svg_file_id)` 로 받는다.

거절하는 자리가 있고, 거절이 기능이다.
- `mesh_stack_diagram` 은 **감긴/접힌 적층을 거절한다** — 파트 축 범위가 포개지면 층 순서가
  없는데 그려 놓으면 완전히 그럴듯해 보인다. 그때는 `mesh_section_figure` 로 잘라서 보라.
- 셋 다 2차 솔리드를 **코너로 그린다**(TET10 16·17 · 20/27/64절점 육면체 23·24·29 — 휜 모서리는 곧게 · 콘솔이 그렇다고
  말한다). **거절하는 것**은 코너 차례를 매뉴얼이 적지 않은 ELFORM 25~28 과 절점 칸이 모자란 카드뿐이다 — 1차 요소 덱이나
  표준 꼴(Card 2 열 칸 한 줄)로 다시 내라. (2026-10-16 까지는 리더가 중간절점을 코너로 읽어 TET10 을 모두 거절했다.)
- 셋 다 **인클루드 닫힘까지** 읽는다 — 마스터 덱도 그린다. 인클루드를 못 찾아 요소가 없으면 그리지 않고
  어느 파일을 못 읽었는지 말한다.

축은 `axis="auto"` 가 기본이고 **"적층 방향에 수직" 이 규칙이 아니다** — 응답의
`axis_chosen_because` 에 고른 까닭이 들어온다. 축척은 기본이 **비등방**이고 배율을 그림에
적는다(등축으로 그리면 실제 적층의 최박층이 1200px 에서 0.081px 라 안 보인다).

## 낙하/충격 리포트 분석

SmartTwin 파이프라인이 만든 낙하/충격 리포트 HTML(deep 단건 심층 · sphere 전각도 낙하 ·
impact 전위치 부분충격)을 인제스트해 구조화 분석한다.

0. **목표로 리포트 찾기(결과 많을 때)** — `report_facets()` 로 "어떤 과제·방향컨셉·초점·
   심각도·높이가 있나" 를 훑고 → `find_reports(project=…, doe_strategy=…, focus=…, severity=…,
   drop_height=…, has_part=…, q=…)` 로 목표에 맞는 리포트를 서버 필터로 특정한다.
1. **인제스트** — `ingest_report(session_id, filename, html_content, [scenario_content=…,
   project=…, dev_rev=…, focus=…])` 로 리포트 HTML(+선택 scenario.json·과제메타)을 올린다.
   kind 자동판별, scenario 의 template 로 원본 K파일 자동매칭(1 K:N). 반환 report_id.
   ⚠ **대용량(전각도 낙하 등, 압축해도 수백 MB~GB)은 문자열 인제스트 말고 REST intake** —
   `report_upload_instructions()` 가 로컬 리포트+K파일을 한 호출로 올리는 명령을 준다
   (`POST /reports/intake`: file·kfile·scenario·project… multipart, .gz 가능 → 세션 생성/K링크까지).
   런이 수백 ~ 천 개인 묶음은 **캠페인**으로 받는다 — `create_campaign` → `ingest_campaign_manifest(campaign_id, runs=[{run_key, doe,
   pitch, roll} …])` → 런마다 intake 에 `campaign_id` · `run_key` 를 붙여 보낸다(같은 내용이 다시 오면 건너뛰고 다른 내용이면 거절) →
   `campaign_ingest_status` 로 `listed = pending + received + skipped + rejected` 를 맞춘다(id 를 잊었으면 `list_campaigns` · 칸 고치기는
   `update_campaign` · 정리는 `delete_campaign` — 리포트는 남는다). 다시 올릴 때는 pending · rejected 런만
   걸러 보낸다(건너뛰는 런도 파일을 통째로 보내야 건너뛴다 · 올리기 길에는 분당 한도가 있다 — 429 `Retry-After`).
   런 목록에 출처(`provenance`) · 설정 세대(`config_generation`) · 대체(`superseded_by`) · 건강 수치(`health`)를 실으면
   `campaign_provenance`(세대 분포 · `mixed_config`) · `campaign_health_table`(머리 줄 「유효 n / 전체 N」 · 판정) ·
   `report_health` 로 본다. 기본 통계는 invalid(비정상 종료 · NaN · 잘린 JSON · 첫 KE 0 · 건강 수치 없음) · 대체된 런 · 출처가
   빈 런을 뺀다 — 문턱은 `set_campaign_health_thresholds` 로 캠페인마다 바꾼다. 리포트 검색은 `find_reports(config_generation=…)`.
   런 목록에 추출 목록(`extraction` — d3plot 상태 수 · `peak_source` · 뽑은 장 · 지움)을 싣고 캠페인에 필수 추출 목록
   (`set_campaign_required_extractions`)을 두면 `campaign_deletion_clearance` 가 d3plot 을 지워도 되는 런(allow)과 보류 · 빠진 항목을
   준다 — **조회만** 한다(목록이 없으면 다 보류). 피크를 돌려주는 리포트 도구의 응답에는 `peak_provenance` 가 실린다 —
   `peak_may_be_missed: true`(d3plot 표본 상태의 피크)면 그 값을 최댓값으로 단정하지 않는다. 한 리포트는 `report_extraction`.
   보고서 · 영상에 쓸 숫자는 손으로 옮기지 말고 `build_report_bundle`(캠페인 · 명세 — 표 runs · case_metrics · part_peaks · 그림)로
   묶음을 지어 그 주소(`bundle_id`)와 판을 인용한다 — 숫자마다 `source_path` 가 리포트 · 케이스 · 지표까지 거슬러 가고, 다시 지으면
   바뀐 숫자만 새 판이 된다(`report_bundle_diff`). 렌더(HTML · 영상)는 하지 않는다 — 값과 그림 재료만.
   캠페인은 **결론부터** — `campaign_overview(campaign_id)` 가 기준을 넘었는지 · 가장 나쁜 파트와 방향 · 뺀 런과 할 일을 문장으로 준다.
   「지금까지 센 런 …」 은 통과가 아니라 중간 셈이다. 표가 필요하면 리포트마다 모으지 말고 캠페인 도구로 — `campaign_angle_table` · `campaign_angle_stats`(방향 · 26 방향 라벨 · 다회 충격 ·
   무리별 분포 — 무리는 `set_campaign_part_groups`) · `campaign_peak_table`(충격 구간은 런 목록의 `impacts`) · `campaign_part_margin`(기준값은
   `set_campaign_criteria` 의 것만 — 리포트 항복값을 기준으로 쓰지 않는다) · `campaign_sphere_map`(컨투어 그림) · 부분충격은
   `set_campaign_sites` → `campaign_site_table` · `campaign_site_map` · 리비전은 `import_part_map` → `compare_campaigns`(공통 각도만) ·
   옛 · 새 설정은 `set_campaign_pair_rule` → `compare_config_pairs`. 두께축이 X 인 덱은 thickness_axis 를 X 로 — 라벨이 덱 축을 따른다.
   핫스팟을 덱 좌표로 묶을 때는 이동값부터(`set_campaign_frame_offset` — 리포트 좌표는 결과 틀) → `campaign_hotspot_sites`(bbox 포함률이
   99 % 아래면 이동값을 의심). 세션을 근거로 쓰기 전에 `get_session` 의 `environment` · `revision_warning` 을 본다. 파트 제목은 `rename_session_part`.
   SceneForge 가 그린 렌더 결과(mp4 · 정지 화면, C-11)는 `attach_render(report_id, path)` 로 **더한다** —
   결과 폴더나 zip 경로. 기존 그림을 지우지 않고, 같은 render_id 는 멱등, sha256 이 하나라도 다르면 통째로 거절.
   StepForge fe_cad 묶음(glb · 가중치)은 `attach_cad(report_id, path)` 로 리포트의 **형상**으로 붙인다 — 리포트 하나에
   하나, 같은 묶음 멱등 · 다른 열쇠면 갈아 끼움, 검사에 하나라도 걸리면 통째로 거절. 붙이면 화면 맵에서 「형상 보기」.
2. **결론부터** — `report_headline(report_id)` 로 가장 나쁜 파트 · 방향 · 앞 리포트와의 차이를 문장으로 받고, `caveats`(어디까지 믿을 수 있나)를 함께 말한다.
   과제 · 조건 · 시뮬레이션 설정은 `report_summary(report_id)`.
3. **최악 케이스** — `report_worst_cases(report_id, metric)` (sphere=최악 방향, impact=최악 위치).
   metric ∈ max_stress/max_g/max_disp/min_safety_factor.
4. **파트 리스크** — `report_part_risk(report_id, part_id?)` 로 "어느 파트가 어느 방향/위치에서
   가장 위험한가" 와 최소 안전율을 확인한다.
5. **소견/케이스** — `report_findings(report_id, severity?)`, `report_case(report_id, case_key)`.
6. **심화 분석** —
   - `report_directional(report_id, part_id?)` : 방향 범주(면/엣지/코너, F1~F6)별 최악.
   - `report_scatter(report_id, metric?)` : sphere 방향 섭동 산포/민감도(26방향별 mean/std/CoV/최악).
   - `report_angle_stats(report_id, metric?, part_id?, category?/angle_name?/near_lon+near_lat+tol_deg?, top_parts?)` :
     특정 각도군(범주·기준방향 퍼터베이션·임의 콘·전체) 표준 통계(분포 n/mean/std/CoV/백분위/IQR/최악 +
     부품별 위험·민감도). metric 은 리포트에 실재하는 것만(응답 available_metrics).
   - `report_energy_flow(report_id, case_key?)` : deep 에너지밸런스·접촉, sphere/impact 하중경로(엣지마다
     peak_force·total_work·total_impulse). ⚠ 상세는 생성기가 **상위 각도(위치)에만** 싣는다 — 없는 케이스는 null +
     까닭(`detail_note`)이고 다른 각도로 떨어지지 않는다. 실제 케이스는 `flow_case_key`.
   - `report_contact_profile(report_id, metric?, case_key?)` : **파트쌍 × 각도(위치)** 접촉력·충격량·일(sphere · impact).
     「어느 파트가 어느 파트를 어느 각도에서 세게 미는가」 를 **전 각도**로 답한다. `case_key` 를 주면 그 각도의
     파트쌍 엣지(접촉 그래프). None 은 '접촉 없음' 이다(0 이 아니다).
   - `report_part_energy(report_id, part_id?)` : 파트별 에너지(내부 IE·운동 KE) 시계열(deep matsum, 있을 때).
   - `report_part_series(report_id, case_key, part_id)` : 케이스·파트 시계열(응력/변형률/G/변위).
   - `report_geometry(report_id)` : impact 디바이스 외곽선+파트 footprint(XY)+z범위 — "부품이 어디 있나" 시각화.
   - `report_query(report_id, part_id?, category?, angle_name?, near_roll/pitch+angle_tol_deg?, metric?, min/max_value?)` :
     리포트 안 fact 드릴다운 — "특정 부품이 특정 각도에서 응력 상위 N" 을 한 콜(서버 필터, yaw 는 무시).
7. **리비전 비교** — `compare_reports([id1, id2, ...])` 로 조건/리비전 간 파트별 최악값을 나란히 본다. `verdicts` 의 headline · caveats 를 먼저 말한다 — 떨어뜨린 방향이 다르면 최댓값만으로 나아졌다고 말하지 않는다.
8. **DataHub 등재** — `publish_report_to_datahub(report_id, project, stage)` 로 구조화 요약을
   AI Data Hub 데이터 자산(sim_report)으로 올린다(과제/개발단계/BOM 연계, 검색·리비전 비교용).
   deep·sphere 는 핫스팟 요약(포락 · 군집 상위 10 — `report_hotspots` 와 같은 계산)도 `content.outputs.hotspots` 에 실린다.

### 결과 이미지로 비교하기 (`report_image` · `report_compare`)

리포트의 **결과 그림을 직접 보고** 비교·서술할 수 있다. 중요한 전제 셋.

- 결과 이미지는 리포트 HTML 안에 **없다** — 옆에 딸린 파일이라, 리포트를 **번들**
  (`.zip`/`.tar.gz`)로 올려야 함께 들어온다. 무엇이 붙어 있는지는 `report_media` 로 본다.
- `report_image` 는 그림을 **이미지로** 돌려준다(그래서 실제로 보인다). `download_result` 로
  받으면 base64 **글자**로 와서 보는 것이 아니다.
- **mp4 는 볼 수 없다.** `can_llm_view` 가 false 인 것을 고르면 거절하고 `role=peak` png 를
  권한다. 비교에는 `images_only=true` 를 쓴다.

여러 케이스를 쓸 때는 `report_compare(report_id, case_keys=[…])` 가 **지표 표 + 각 케이스
이미지**를 한 번에 준다. 장수 상한이 있으므로 `report_worst_cases` 로 먼저 좁히고 몇 개만 보라.

### 핫스팟·군집·블록

- `report_hotspots` — deep · sphere 리포트의 **공간 핫스팟 군집**(어디가 뜨거운가). 중심·반경·요소수
  (deep 은 피크요소·부피까지). sphere(전각도 낙하)는 각도마다 실리고 `envelope` 가 파트 × 기준마다 **전 각도에서
  가장 센** 군집과 그 각도를 준다 — 먼저 `envelope` 를 보고 `case_key` 로 그 각도만 좁힌다. ⚠ `stress_*` 정렬은
  **절대값**이고(min 기준은 음수), `uniform=true` 의 군집은 '가장 뜨거운 곳' 이 아니다 — sphere 압축본에는 그 표시가
  없다(`compact_note`). 군집은 각도 런의 분석에서 `hotspot_clusters` 를 켰을 때만 실린다.
- `report_behavior_clusters` — impact 의 거동 아키타입. ⚠ `degenerate=true` 면 선언한 군집
  수와 **실제로 쓰인** 수가 다르다("N 가지 거동" 으로 읽으면 안 된다). `is_mock=true` 면 합성이다.
- `report_analytics` / `report_blocks` / `report_block` — 리포트에 들어 있는 **모든** 분석 블록.
  요약으로 보고, 원본은 `report_block(name, path=…)` 으로 끝까지 되짚는다.


## 레시피 — 분석을 빌드 없이 쌓는다

비교·분석을 C++·백엔드에 박아 **빌드·배포**하지 말고, 함수 하나를 격리 샌드박스에서 돌리고
효과가 있으면 등록해 쌓는다. 규칙 둘만 지키면 된다.

1. **새 분석·비교 코드를 쓰기 전에 `recipe_search` 부터.** 이미 쌓인 레시피가 있으면
   `recipe_run` 으로 돌린다("파트별 최악 응력 비교", "각도별 문턱 넘는 파트" 같은 것).
2. **즉석으로 짠 분석이 효과를 봤으면 `recipe_propose` 로 올린다.** 다음 세션·다른 사람도 쓴다.

흐름은 `recipe_propose`(정적 검사 → 자기 시험 → 후보) → `recipe_run`(실데이터) →
`recipe_evaluate`(쓸모 있었나·왜 — 등록 근거) → `recipe_register`(자동 관문 통과 시 등록 — **사람 승인 없이** 바로
모두에게 열린다, 사용자 결정 10-26. 잘못 올라간 것은 `recipe_deprecate` 로 내린다).
레시피 코드는 `run(reports, params)` 와 `test_*()` 를 정의하고, 리포트는 `recipe_kit.Report`
(`meta`·`parts`·`cases`·`part_worst()`·`cases_sorted()`·`hotspots()`·`contact_profile()`·
`case_energy()` …)로 받는다. 큰 임베드 데이터를 쓰려면 메타에 `needs:["data"]` 를 선언하고
`report.data` 로 받는다. 허용 import 는 stdlib 일부·numpy·scipy·recipe_kit 뿐이고, 파일
열기·os·네트워크·던더 속성은 막힌다 — 쓰면 정적 검사나 샌드박스가 거절한다.
