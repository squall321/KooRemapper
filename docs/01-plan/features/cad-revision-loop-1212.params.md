# DF-RL5 — 변수로 받을 수 있는 칸 목록(초안 · 2026-12-12 · 읽기만 한 조사)

> 읽은 판 — C++ `cpp-int-1203`(8d486ed5). 칸 이름 · 검사는 카탈로그(`platform/core/kooremapper_core/catalog_data.json` — 인자 칸에 최소 · 최대 · 단위 칸이 **없다**,
> 열쇠는 aliases · choices · default · description · enum · flag · group · name · order · pattern · required · role · type · yaml_path 뿐)와 코드의 실제 검사에서 읽었다.
> 「번호 그대로」 는 메시 절점 · 요소 번호가 기준 덱과 같은가다 — 바뀌는 op 은 반복(결과 비교 · 최적화)에 못 쓴다.
> 「지금 일괄 길」 — DynaForge 안에는 값 묶음 N 개를 한 잡으로 짓는 길이 **없다**(assemble 은 한 덱에 처리를 차례로 거는 것 · 플랫폼 잡 하나 = op 한 번).
> 지금 할 수 있는 것은 후보마다 `run_operation` 을 한 번씩(N 잡 · MCP 호출 N 번)이다. 아래 표에서 따로 적지 않으면 일괄 길은 「없음」 이다.
> 단위는 덱 단위계 그대로다(이월 계획 판은 mm 덱 전제 — mm-t-s 면 응력 MPa · 질량 t · 시간 s).

## A. 요청서가 든 덱 변수

| 변수(§7 `param` 예) | op · 길 | YAML 키 | 단위 | 범위 — 코드가 실제로 거는 검사 | 번호 그대로 | 모자란 것 · 비고 |
|---|---|---|---|---|---|---|
| 셸 섹션 두께 `shell_t`(PID) | **없음** — 기존 PID 의 `*SECTION_SHELL` T1 ~ T4 를 값으로 바꾸는 op 이 없다. 가까운 것 — `extract-surface --thickness`(새 PID 만) · `offset` 셸 층(새 층) · `matswap` 묶음의 섹션(새 SECID · 두께는 묶음 파일에 박힘) | — | mm | — | 메시 그대로(새 op) | 새로 지을 것. 나눠 쓰는 섹션은 바뀌는 PID 만 새 SECID 사본으로(elform G2 규칙과 같게 — `ops_help.py` elform 주) · 요소 두께 카드(`*ELEMENT_SHELL_THICKNESS` · `_BETA` · `_MCID` — 섹션 T1 을 덮는다)가 있는 PID 는 거절하거나 배율로(결정 거리) · 덮개 셸(COMPOSITE)은 층 합이라 거절 |
| 재질 바꾸기 `mat`(PID · 고르기 변수) | `matdb` | `materials[].mid` · `match` · `match_part` · `mat_type` · `thermal` | — | `damping_preset` 만 닫힌 값(모르면 rc 1). `match` 는 제목 부분 일치 · `*` 는 나머지 전부(`ops_help.py` matdb) | 메시 그대로(MID 번호의 재질 정의만 바꿔 넣는다 — 같은 주) | 고르기 변수(번들 DB 525 종의 이름)라 §7 꼴에 `choices` 칸이 필요하다(지금 꼴은 `bounds` · `integer` 뿐) |
| 재질 묶음 바꾸기 `mat_bundle`(PID) | `matswap` | `swaps[].bundle` · `pid` · `pids` · `swap_all` | — | 묶음은 `*PARAMETER` 자리표시(&PID1 &MID1 &SECID1 &HGID1 &LCID1) 꼴이어야 | 메시 그대로 · 카드 번호(MID · SECID · HGID · LCID)는 새로 매긴다 | 고르기 변수(묶음 파일). 같은 묶음이면 같은 새 번호인지 실측 안 함 |
| 파트 돌리기 `rot_deg`(PID 묶음 · 축 · 피벗 고정) | `applyfold` | `groups[].parts` · `angle` · `axis` · `pivot` · `slide` | 도 · (축 무단위) · mm · mm | 파트가 덱에 다 있나 · 두 군이 절점을 나눠 갖나(rc 1) · 되읽어 요구한 변환과 대조(`src/commands/applyfold.cpp:243-274` · `ops_help.py` applyfold) — 각도 범위 검사 없음 | 그대로(좌표만) | **군 밖 파트와 나눈 절점은 보지 않는다**(`:258-274` 는 군끼리만 센다) — 이웃 요소가 말없이 늘어난다. 덱 변수로 쓰려면 이 검사를 더한다(answers 7). 인클루드 안 파트는 `flatten_includes` |
| 파트 옮기기 `move_mm`(PID 묶음 · 방향 고정) | `applyfold` | `angle: 0` · `axis`(방향) · `slide`(거리) | mm | 위와 같다. `translation` 키는 보고용이라 읽지 않는다(`applyfold.cpp:146`) | 그대로 | 평행 이동은 `angle 0` + `slide` 로만 적힌다 — 변수 하나 = 방향 하나 |
| 접촉 마찰 `fs` · `fd`(접촉 하나) | `contact` `action: modify` | `contact_index` · `friction`(FS) · `fd` · `dc` · `vc` · `vdc` · `bt` · `dt` · `sfsa` · `sfsb` … | — | 범위 검사 없음 — 「준 것만 쓰고 음수도 그대로」(`ops_help.py` contact) · 숫자로 못 읽으면 rc 1 · 가장 짧은 꼴로 쓴다(`contact.cpp:1259` kw_realKeep) | 그대로 | 대상은 **파싱 차례 순번**(`contact_index` — `contact.cpp:991-996`)뿐이다 — 판이 바뀌면 밀린다 → 변수의 target 은 접촉 ID · 제목으로 받는 길이 필요. FS 음수는 LS-DYNA 에서 다른 뜻이 있을 수 있다 — 변수 범위는 0 이상으로 걸고 지을 때 Vol_I 로 확인(메모리 feedback-lsdyna-zero-is-default) |
| 질량 더하기 `add_mass`(PID 또는 절점 세트) | **없음** — `*ELEMENT_MASS` · `_PART` 를 더하는 op 이 없다(`src` grep — 쓰는 곳은 옮기기 · 지우기 · 세기뿐) | — | 덱 질량 단위(mm-t-s 면 t — 1 g = 1e-6 t) | — | 그대로(카드만 더한다) | 새로 지을 것. 파트에 얹는 `*ELEMENT_MASS_PART`(PID 칸 하나 — 정본 `IdRefs` 는 이 PID 를 칸 뜻을 단정하지 않은 자리로 「세어만 둔다」 `src/parser/IdRefs.cpp:156-161` · 다음 판 이월에서 그 PID 를 지우면 거절 · 바꿔 넣기는 PID 참조라 산다)가 메시를 안 건드려 쉽다. 칸 뜻(더할 질량 · 목표 질량)은 지을 때 Vol_I 로 확인 · LLM 에게 t 단위 1e-6 수는 헷갈린다 — 이름에 단위를 싣는다 |

## B. 지금 메시 변형 op 의 칸

| 변수 예 | op | YAML 키 | 단위 | 범위 — 코드가 실제로 거는 검사 | 번호 그대로 | 비고 |
|---|---|---|---|---|---|---|
| 돌출 두께 `offset_t` | `offset`(단독 · assemble `type: offset`) | `thickness` · `thickness_formula` · `num_layers` · `source_pid` · `element_type` · `offset_direction` · `connection_mode` · `new_pid` · `material_card(s)` | mm · (층 수) | `thickness` > 0 또는 `thickness_formula`(`AssemblyConfigReader.cpp:2140-2141`) · `num_layers` ≥ 1(`:2144-2145`) · `material_card(s)` 필수(rc 1) | 기준 번호는 그대로 · 새 절점 · 요소 · PID · SECID · MID 를 **더한다**(덱 최대 위) — 같은 설정(층 수 · 꼴)이면 후보끼리 같은 새 번호일 것(실측 안 함) | 두께만 바꾸는 반복엔 쓸 수 있다(더한 층의 번호가 후보끼리 같으면). 실측으로 확인할 것 |
| 워피지 배수 `warp_k` | `warpage`(`mode: deform`) | `morph_factor` · `dat_file` · `unit` · `plane` · `deflection_axis` · `mode` · `outside_behavior` · `finite_strain` | 배수(-) · dat 값은 `unit`(기본 um) | `morph_factor` > 0 · 10 을 넘으면 경고(`ModelAssembler.cpp:11564-11569`) | 그대로(deform 은 절점만 옮김 · prestress 는 응력만) | 「진폭」 은 `morph_factor` 로 받는다(측정 dat 의 배수) |
| 굽힘 진폭 `bend_a` | `bend` | `expression` · `source`(formula · dat · dat_pair) · `mode`(deform · stress) · `plane` · `dat_file` | 식 안의 수(mm) | plane · mode · source 닫힌 값 · formula 면 식이 비지 않아야(`AssemblyConfigReader.cpp:2051-2069`) — 값 범위 검사 없음 | 그대로(deform) | **각도 칸이 없다**(요청서의 「bend 각」) — 처짐 식 w(x1, x2) 다. 변수는 식 틀의 수 하나를 바꿔 넣는 꼴(예 `A * sin(pi*x1/L1)` 의 A). 각으로 받으려면 새 칸이 필요 |
| 압축 변형률 `sq_eps_z` | `squeeze`(단독 · assemble) | `eps_x` · `eps_y` · `eps_z` · `swelling`(단독만 — `src/squeeze/SqueezeConfigReader.cpp:58`) | 변형률(-) | assemble 길은 `target_pid` 만 본다(`AssemblyConfigReader.cpp:1998-2000`) — 값 범위 검사 없음 | 그대로(같은 번호로 다시 씀 — `ops_help.py` squeeze) | 솔리드만 · 초기응력(.dynain 또는 덱 안) 을 함께 낸다 — 해석 결과가 초기응력에 닿는다 |
| 압입 깊이 `indent_d` | `indent` | `depth` · `r1` · `r2` · `bottom_ratio` · `shape.points` · `plane` · `direction` · `stress` | mm | `depth` 유한 · 0 아님(+ 압입 · − 엠보싱) · `r1` · `r2` 유한 · > 0 · 점 3 개 이상 · plane · direction 닫힌 값(`AssemblyConfigReader.cpp:2208-2228`) · `bottom_ratio` 는 검사 못 찾음 | 그대로 | `stress: true` 면 초기응력 |
| 감기 장력 `wrap_t` | `wrap` | `tension` · `axis` · `target_pid`(층 목록) | 힘/길이(mm-t-s 면 N/mm) | 검사 자리를 읽지 않았다 | 그대로(초기응력만) | 원통 솔리드만 |
| 층 두께 `layer_t` | `restack` | `layers[].thickness` · `num_elements` · `nz` | mm | `thickness` 유한 · > 0(`AssemblyConfigReader.cpp:2036`) | **바뀐다**(파트를 다시 나눈다 — 절점을 지우고 새로) — 같은 층 수 사이에 같은 번호인지 실측 안 함 | 반복엔 못 쓴다고 본다(실측 전) |
| 요소 공식 `elform`(고르기) | `elform` | `target_elform` · `target_pid(s)` | — | 섹션 종류마다 Vol_I 목록 밖 수는 경고 · 꼴이 섞인 솔리드 파트는 rc 1(`ops_help.py` elform) | 같은 차수면 그대로 · 차수가 바뀌면(16 · 17 · 23 …) 중간절점을 **더한다** | 같은 차수끼리만 반복에 쓴다 |
| — | `map` · `meshfix` · `tetremesh` · `refine` · `convert` · `cnrb2solid` · `cnrb2spring` · `disconnect` | — | — | — | **바뀐다** | 반복에 못 쓴다 |

## C. 모프 기저(DF-RL4 — 새로)

| 변수 | op | 키 | 단위 | 범위 | 번호 그대로 | 비고 |
|---|---|---|---|---|---|---|
| 기저 변수(예 `rib_t`) | 새 op(answers 4 — 한 op 으로 짓자고 권함) | 기저 머리(계약 §8 — `variable` · `baseline` · `delta` · `field` · `valid` · `pids`) + 값 | 머리 `unit` | 머리 `valid` 밖이면 거절 · 품질 관문은 이월과 같다(뒤집힌 솔리드 · 셸 법선 — `CarryoverApply.cpp:2010-2054`) | 그대로(절점만 옮김) | 이진은 이월 변위장 꼴 그대로(절점 `<u4` · 변위 `<f8`×3 · 꼴 `<u1` · 칸 자리 8 의 배수 · `unit` mm 만 — `src/parser/CarryoverPlan.cpp:228-289`) — 읽기는 다시 쓴다. 기저 덱 sha256 이 다르면 거절 |

## D. §7 꼴로 내기 — 모자란 칸

- 고르기 변수(재질 이름 · 묶음 · ELFORM)를 받으려면 §7 에 `choices`(닫힌 값 목록)가 있어야 한다. 지금 꼴은 `bounds` · `integer` 뿐이다.
- 대상 지목(`target`) 꼴이 필요하다 — `pid:12` · `pids:[3, 4]` · `contact:id=7` · `contact:title=…` · `section:id=5`. 접촉은 순번이 아니라 ID · 제목으로 받는다.
- 인자 스키마의 단위 · 범위(공통 계약 C2 · C4)는 카탈로그에 칸이 없다 — 새 op 의 인자에 `minimum` · `maximum` · `unit` 을 더하려면 카탈로그 생성(`gen_help_cpp` · HelpCatalogData.inc)까지 넓혀야 한다.
- 초기응력을 내는 op(squeeze · warpage prestress · bend stress · indent stress · wrap)은 덱 하나가 아니라 덱 + 응력 카드다 — 후보 덱에 `dynain_embed: true` 로 한 파일에 넣어야 평가 사슬이 한 파일을 받는다(자동 낙하는 덱 한 파일만 — `modules/auto/drop.py:150-161`).

## E. 요청 밖이지만 싸게 받을 수 있는 칸(후보 — 정하지 않음)

- `matdb` 감쇠 — `damping_target_freq_hz` · `damping_alpha_scale`(Hz · 배수).
- `contact` 강성 배수 — `sfsa` · `sfsb` · `sfsat` · `sfsbt`(0 은 Default 뜻일 수 있다 — Vol_I 확인).
- `stabilize` 단계 — `level` 0 ~ 12(그 밖은 rc 1 — `ops_help.py` stabilize) — 고르기 변수.
