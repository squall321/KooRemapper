# KooRemapper MCP 도구 레퍼런스

MCP 서버는 streamable-http로 뜨고, 들어온 `Authorization: Bearer kr_...`(PAT)를
백엔드 REST에 그대로 전달해 **그 사용자 권한**으로 동작한다. 모든 도구는 백엔드
응답 봉투 `{success,data,message,errors}`를 벗겨 반환하며, 백엔드 오류 시 **예외를
던져** Claude가 툴 에러(isError)로 인식한다.

같은 그룹 공유(2026-12-01) — 그룹은 포털이 서명한 소속(게이트웨이 호출 때 맞춘다) 또는 관리자가 넣은 값이다. 새 세션은 같은 그룹 공개로 시작하고, 같은 그룹 사람은 보고 · 내려받고 · `import_session_files` 로 자기 세션에 가져간다. 2026-12-02 부터 공유받은 세션의 잡 결과(목록 · 상태 · 로그 · 진단 · 산출)와 리포트(목록 · 상세 · 분석 · 찾기 · facet)도 읽는다 — 잡 내기 · 취소 · 리포트 고치기 · 지우기 · 게시는 주인만.

서버는 세션을 쥐지 않는다(stateless — 2026-11-27). `Mcp-Session-Id` 를 내지 않고, initialize 없이 온 호출 · MCP 재기동 전의 세션 번호를
단 호출도 그대로 받는다. 서버가 먼저 묻거나 미는 일(elicit · sampling · 목록 바뀜 알림)은 없다 — 같은 호출의 진행 알림만 그 응답으로 간다.

연결: `claude mcp add --transport http kooremapper http://<host>:8701/mcp --header "Authorization: Bearer kr_..."`

## 카탈로그
| 도구 | 인자 | REST | 설명 |
|---|---|---|---|
| `list_operations` | — | GET /operations | 전체 오퍼레이션 요약 목록 |
| `describe_operation` | operation | GET /operations/{op} | 한 op의 인자 JSON Schema·예제 |

## 세션
| 도구 | 인자 | REST | 설명 |
|---|---|---|---|
| `list_sessions` | limit?, offset?, q?, scope? | GET /sessions | 내 세션 + 같은 그룹 · 전사에 공개된 남의 세션(`mine` false — 읽기 · 내려받기 · 가져오기만, 올리기 · 실행 · 고치기 · 지우기는 주인만) · `owner` — 최근 수정 순 한 쪽 `{items, total, truncated, limit, offset}`(limit 1~1000 · 기본 200 · truncated 면 offset 을 올려 이어 받는다) · `q` 는 이름 · 설명 · 과제로 거르고 `scope` 는 all · mine · shared · 행의 `main_deck` 은 주 덱 이름 · 파트 수 |
| `create_session` | name, description?, visibility?, derived_from? | POST /sessions | 새 세션 생성 — 비우면 같은 그룹 공개(department)로 시작 · 부품을 고친 덱을 돌려줄 때 `derived_from` {session_id, app, item …} 을 주면 계보(kind app)에 이어진다 |
| `get_session` | session_id, with_modelmeta? | GET /sessions/{id} | 세션 상세 + 파일 목록(`modelmeta` 는 빼고 말한다) · 주 덱(`main_deck`) · 후보(`top_decks`) |
| `derive_session_from_carryover` | session_id, bundle_session_id, bundle_file_ids, linked_cad?, dev_rev?, name?, rebind?, rebind_tol?, shared_nodes?, new_part_contacts?, new_part_velocity? | POST /sessions/{id}/derive(JSON) | 이월 묶음(세션 파일 id 로 — 서버 안 복사)으로 앞 세션에서 새 세션을 짓고 적용 잡을 건다 — 주인 · 보이기 · 과제는 앞 세션 · 같은 열쇠(앞 세션 · 계획 sha256 · 옵션)면 그 세션(created false) · 잡이 끝나면 산출 덱이 입력 덱(인클루드 덱은 적용 뒤 펼침 잡이 펼친 한 파일) · 서비스 계정은 StepForge 에 묶인 앞 세션만(linked_cad 를 준다 — 안 주고 계획에도 새 판 과제가 없으면 새 세션을 서비스가 못 읽는다) · job_id · job_state 는 늘 적용 잡 · 판 1 계획 + 인클루드 덱은 deck_include |
| `build_set_deck` | session_id, files_session_id, config_file_id, bundle_file_ids?, choices?, deck_file_id?, deck_units?, name? | POST /sessions/{id}/set-deck(JSON) | 세트 덱에서 구성(StepForge `setconfig/1`)이 켠 자리만 부품 앱의 상세 메시(`setdetail/1` 묶음)로 바꾼 새 세션을 짓는다 — 늘 원본 덱에서 · 원본 세션은 그대로 · 모두 끄면 원본(`state` off) · 덱에 넣지 못한 자리는 원래 메시로 두고 `cad_only` · `refit` 에 까닭(`state` draft) · 사람이 고를 것이 있으면 오류가 아니라 `state` choice_needed 와 `needs`(→ `choices` 로 다시) · 같은 고름이면 있는 세션(created false) |
| `get_set_deck` | session_id, file_id? | GET /sessions/{id}/set-deck | 덱에 켜져 있는 상세의 기록(`setdeck/1`) — 자리마다 항목 · 판 · 수준 · 비운 파트와 새 파트(몸체 이름) · 옮긴 접촉 · 세트 · 그 뒤에 거친 작업. 기록과 덱이 다르면 `state` mismatch. 짓는 잡이 끝난 뒤 처음 부르면 켠 덱과 기록을 입력으로 올린다(멱등) |
| `deck_variants` | session_id, model, variables, candidates, bases? | POST /sessions/{id}/variants | 설계 변수 후보 N 개 → 덱 N 개 잡(번호 그대로) — 변수 · 후보는 variants/_in/<본문 지문>/ 에 generated · 후보 덱은 variants/<일괄 열쇠>/<값 지문>.k(종류 variant · 같은 지문은 다시 안 지음) · 후보 하나라도 거절이면 잡 failed 지만 지은 덱은 남는다 · 덱 크기(인클루드 덱은 닫힘 합) × 후보 수 20 GB 상한 |
| `promote_variant` | session_id, file_id, name? | POST /sessions/{id}/variants/{file_id}/promote | 후보 덱 하나를 자식 세션으로 — 주인 · 보이기 · 과제 · 단계는 기준 세션 · 후보 덱이 입력 덱 · derived_from = 기준 세션 · 값 지문 · 같은 덱(같은 값 지문 · 같은 덱 sha256)이면 일괄이 달라도 처음 자식 세션(created false) · 연결 CAD 도 물려받는다 |
| `variant_candidates` | session_id, file_id, cursor? | GET /sessions/{id}/files/{file_id}/variant-candidates | 덱의 변수 후보(셸 두께 · 접촉 마찰(묶는 접촉 TIED · SPOTWELD 계열은 빼고) · 재질 · 파트 옮김 · 질량 더하기) 20 줄 쪽 — 계약 꼴 변수의 앞 칸 {name, kind, target, param, unit, baseline, title} · 업로드 메타에서 |
| `session_lineage` | session_id, view?, cursor? | GET /sessions/{id}/lineage | 이월 파생 세션의 계보(앞 세션 · 파생 수 · 계보의 머리(볼 수 없으면 null) · 지금 걸음 잡) — view summary(적용 요약 1,500 자 안 · 거절 낱말 접기 · 넘치면 앞 세션 줄은 id 글) · refusals(거절 줄 20 · 한 줄 120 자) · children(이 세션의 파생 20) · 읽기 표지지만 부작용 하나 — 놓친 펼침 잡을 주인 이름으로 한 번 건다(멱등) |
| `update_session` | session_id, name?, description?, task_key?, dev_rev?, visibility? | PATCH /sessions/{id} | 세션 이름/설명 수정 · 허브 과제(과제명 · 과제코드 · 별칭 → 판 확정과 같은 규칙으로 풀고 못 풀면 거절) · 개발 단계(dev_rev 꼴) — 자동 파이프라인이 읽는다(빈 글은 지움) · 공개 범위(visibility) |
| `delete_session` | session_id | DELETE /sessions/{id} | 세션 + 전체 파일 삭제 |

## 파일
| 도구 | 인자 | REST | 설명 |
|---|---|---|---|
| `upload_kfile` | session_id, filename, content, base64_encoded? | POST /sessions/{id}/files | 내용(텍스트/base64)으로 업로드 · 이름이 carryover/ 로 시작하면 종류 carryover(이월 묶음 — 입력 덱이 아니다) |
| `upload_local_path` | session_id, path, filename? | POST /sessions/{id}/files | 로컬 디스크 파일 업로드(대형 메쉬 · 운영자가 정한 읽기 폴더 안 — `KOORM_MCP_READ_ROOTS`) |
| `list_session_files` | session_id, with_modelmeta? | GET /sessions/{id}/files | 파일 목록 + meta(파트 · 접촉 표 `modelmeta` 는 빼고 `modelmeta_omitted` — 덱 하나에 수백 KB 라서다. 켜려면 with_modelmeta, 덱 하나는 inspect_file · 노드/요소/bbox/*INCLUDE — `includes` 는 덱이 읽는 인클루드 이름, `includes_source` 는 그 출처: modelmeta = 바이너리의 인클루드 닫힘 · scan = 옛 바이너리 · 실패 때 앞 8 MB 훑기) |
| `import_session_files` | session_id, from_session_id, file_ids[] | POST /sessions/{id}/files/import | 보이는 남의 세션의 파일을 내 세션으로 복사(상대 경로 그대로 · `meta.imported_from` 출처 · 하나라도 없으면 아무것도 안 가져옴) |
| `session_includes` | session_id | GET /sessions/{id}/includes | 덱 묶음 — 주 덱 · 파일마다 상대 경로 · sha256 · 역할(덱을 가져갈 때 이 한 번) · 참조된 *INCLUDE 가 세션에 다 있나 — **op 전에 확인**(빠지면 산출물이 LS-DYNA 에서 깨진다). 세션 폴더 밖을 가리키는 이름은 `run_operation` 이 늘 422 로 거절한다 — 파일을 올리고 덱의 이름을 고친다 |
| `deck_overview` | session_id, file_id? | GET /sessions/{id}/files/{file_id}/overview | 덱 하나의 요지 — 한 줄(`headline`) · 단위계 · 질량이 큰 파트 · 재질 종류 · 시간 간격을 정하는 파트와 그것을 풀면 몇 배 빨라지는지(`time_step`) · 해석 설정 · 돌릴 준비 · 눈에 띄는 것(고치는 오퍼레이션 이름과 함께). file_id 를 비우면 주 덱. 세션 화면의 「개요」 와 같은 값 |
| `compare_decks` | session_id, file_id?, base_session_id?, base_file_id?, limit? | POST /deck-compare | 두 덱의 차이 — 없어진 · 새 · 바뀐 파트와 접촉, 질량, 자리, 점검 줄(빠지거나 두 번 부른 파일 · 끊긴 접촉 · 묶는 접촉이 맞붙는 넓이 · 층의 차례 · 셸의 접촉면(CNTCO · 접촉마다의 SHLOFF) · 단위 · 자리 · 모델 밖으로 나온 파트). 목록은 앞 10줄(limit). 돌려받은 세션이면 session_id 하나로 — 원본은 계보에서 찾는다. 세트에서 상세를 켠 덱끼리는 켠 부품을 번호가 아니라 자리와 몸체 이름으로 짝짓고 `set` 에 자리마다의 고름을 싣는다. 올릴 때 잰 메타를 읽는다(CNTCO 만 파일에서) |
| `check_pressfit_files` | session_id, files[], extra? | POST /sessions/{id}/pressfit/check | 억지끼움에 쓸 부품 정보(부품 앱 다섯의 JSON · 묶음 zip, 손으로 쓴 `flatpart/1`)나 StepForge 의 설치 정보(`setinstall/1` zip)를 검사해 읽은 대로 보여 준다 — 단위 · 층의 차례를 맞추고 칸마다 확인된 값인지 말한다. 두께 기준(누르기 전 · 조립한 뒤)이 없으면 거절. 아무것도 쓰지 않는다 |
| `create_pressmap_config` | session_id, setinstall, model, parts[], drawn?, regions?, limits?, name?, output? | POST /sessions/{id}/pressfit/config | 설치 정보와 부품 정보, 부품 ↔ 덱 파트 번호로 누르기(`pressmap`) 설정 YAML 을 세션에 남긴다(층이 여럿인 한 파트는 합친 압축 곡선 CSV 도). 빠지거나 어긋난 것이 있으면 파일 없이 `ready: false` 와 `needs`(누가 무엇을 정하는지). 덱은 바꾸지 않는다 |
| `deck_upload_instructions` | files?, session_id?, source_session_id? | (안내 전용) | 큰 덱과 인클루드를 REST 로 올리는 curl 명령을 차례대로 — 한글 이름이면 이름 바꾸기부터 · 상대 경로 · 한 요청에 여러 파일 |
| `inspect_file` | session_id, file_id | GET …/files/{id}/inspect | 단일 파일 상세 메타 — 닫힘 자체는 `meta.modelmeta.include_closure`(modelmeta JSON 의 `model.include_closure`): 이름별 항목은 `names[]` 배열(항목마다 name · file(적은 파일 · 주 덱 폴더 기준) · line · found · what(followed · unresolved · cycle · depth_cut) · why), 따라가지 않은 카드는 `not_followed[]` 배열, `complete` · `depth_cut` |
| `delete_file` | session_id, file_id | DELETE …/files/{id} | 파일 1건 삭제 |
| `download_result` | session_id, file_id, as_base64? | GET …/files/{id}/download | 파일 내용 회수(5MB 상한, base64/미리보기) |
| `save_result_to_path` | session_id, file_id, dest_path | GET …/files/{id}/download | 산출물을 로컬 경로로 저장(대형 · 운영자가 정한 쓰기 폴더 안 — `KOORM_MCP_WRITE_ROOTS`) |

## 실행 / Job
| 도구 | 인자 | REST | 설명 |
|---|---|---|---|
| `run_operation` | session_id, operation, args | POST /sessions/{id}/jobs | 오퍼레이션 실행(비동기 Job) → job_id. 객체 칸(config 등) 안의 null 칸은 주지 않은 것(YAML 에 안 씀 · 맨 위 칸 null 은 422 — 칸째 뺀다 · 후처리 예약 postprocess 만 맨 위 null 칸을 걷어 없는 칸으로 받는다). stcx 로 나가는 op(stcx_fullangle_drop)은 권한 관문 스위치(`KOORM_STCX_REQUIRE_PLAT` — 기본 꺼짐)가 켜지면 게이트웨이가 서명한 `plat:smarttwin` 이 없을 때 403 `{error: plat_required, job_id}`(막은 기록은 실패한 잡) · 후처리 예약(postprocess)과 자동 파이프라인(`auto_submit`)은 관문 밖(12-03 결정 「자동 파이프라인은 빼고 문서로」) |
| `export_solver` | session_id, model, target, strict? | POST /sessions/{id}/export_solver | 덱을 다른 솔버의 파일로 — target `abaqus`(.inp) · `ansys`(.cdb) · `gmsh`(.msh) · `openradioss`(다듬은 .k). 산출은 `<덱>_<대상>.<확장자>` 와 카드마다 옮김 보고 `<덱>_<대상>_export.json`(응답의 `export` 가 이름과 받는 길). ansys 는 시간 하중 · 초기 속도 · 해석 설정이 있는 덱이면 하중 파일 `<덱>_ansys_loads.inp` 가 하나 더 선다(`export.loads_file` — MAPDL 은 .cdb 다음에 읽고, Mechanical 은 명령 개체에 넣는다). 근사 · 못 옮김이 있으면 종료 코드 3 이지만 잡은 succeeded 이고 `warnings` 에 「근사 N · 못 옮김 N」 · strict 면 파일을 쓰지 않고 failed · 바이너리가 이 op 을 모르면 501 |
| `get_job` | job_id, include_logs? | GET /jobs/{id} (+/logs) | Job 상태/exit_code/산출/경고(`warnings` — 로그의 `[WARN]` 줄도 앞 20줄까지), 옵션으로 로그. 외부 잡(stcx · 후처리 예약)이면 `external` 요약 — `{kind, cluster_state, ontology: {state, why?}}`(가린 꼴 · 원본 external_ref 는 안 나간다 · `ontology.state` 는 다섯 — `loaded` · `absent` · `no_field` · `failed`(안 실렸다) · `unknown`(굳히다 깨지고 다시 읽지 못했거나 꾸러미 단계가 끝나기 전 · 그사이 끊겨 실렸는지 모른다 — `report_cae` 로 확인) — 반입한 잡은 반입과 같은 커밋에 이 칸을 싣는다 · 같은 잡 키의 리포트가 이미 있어 반입하지 않고 닫은 잡은 그 리포트의 꾸러미 상태 — 실렸으면 `loaded`(+ sha256), 아니면 `unknown`(이 잡은 매니페스트를 받지 않아 꾸러미가 있었는지 모른다 · 12-03)) · 반입한 후처리 예약이면 `task_links`(반입 뒤 과제 잇기의 결과 — 업로드 · 반입 응답의 `task_links` 와 같은 꼴을 같은 가림으로 · 12-03, 예전엔 DB 에서만) · 매니페스트가 이미지 출처를 실어 왔으면 `images`(리포트를 만든 노드의 post SIF · 매니페스트 노드에 깔려 있던 pre SIF — 배포 상태) |
| `list_session_jobs` | session_id, limit?, offset? | GET /sessions/{id}/jobs | 세션의 Job 이력 — 최신순 한 쪽 `{items, total, truncated, limit, offset}`(limit 1~500 · 기본 100) |
| `cancel_job` | job_id | POST /jobs/{id}/cancel | 대기/실행 중 Job 취소 — 대기 중이면 바로 `canceled`(워커가 멈춰 있어도) · 실행 중이면 멈춤 신호 |
| `get_job_outputs` | job_id | GET /jobs/{id}/outputs | Job이 만든 산출 파일 목록 |
| `mesh_section_figure` | session_id, file_id, axis?, at?, compare_file_id?, mode?, isotropic?, width?, height? | POST /sessions/{id}/jobs (section) + 폴링 + 매니페스트 | 격자를 평면으로 잘라 **단면 SVG** 와 그 매니페스트를 한 번에. 그림은 **이미지 블록**(PNG, 크면 JPEG — 폭 1500px 안팎·256KB 이하 목표)으로도 온다(`figure_png`, 못 만들면 `figure_png_error`). 그림의 요지는 **숫자로** 함께 준다(축과 고른 까닭·맞은 파트 수·ε 비킴·확대 배율·최소피처와 px·파트별 두께와 출처). 다각형은 **돌려주지 않는다**(286k 요소 덱의 단면 JSON 이 455KB 다) |
| `mesh_surface_figure` | session_id, file_id, azimuth?, elevation?, wire?, width?, height? | POST /sessions/{id}/jobs (surfview) + 폴링 + 로그 | 자유면만 뽑아 직교투영·깊이정렬로 그린 **겉모습 SVG**(+ 이미지 블록 · `figure_png`). 매니페스트가 없으므로 요지 숫자는 `report`(콘솔)로 온다 — 자유면 비율·**등진 삼각형 수**·ink_ratio. ⚠ **등축**이다(3D 를 늘이면 모양이 거짓이다) — 층 두께는 `mesh_section_figure`. ⚠ 큰 덱은 SVG 가 5MB 상한을 넘어 `download_result` 가 거절한다(실측 12.2MB) → `svg_bytes`·`download_warning` 을 보고 `save_result_to_path` |
| `mesh_stack_diagram` | session_id, file_id, axis?, force?, width?, height? | POST /sessions/{id}/jobs (stackdiagram) + 폴링 + 로그 | 적층을 **층 모식도 SVG**(+ 이미지 블록 · `figure_png`) 로 그리고 **중립축·기하 중심면·굽힘강성을 같은 그림에** 긋는다. 평면을 고를 필요가 없다. ⚠ **감긴 적층은 거절한다** — 솔리드 축 범위가 포개지면 층 순서가 없고, 포갠 것을 층처럼 쌓은 그림은 완전히 그럴듯해 보인다(그때는 `mesh_section_figure`). `*MAT` 이 없으면 층은 그리고 중립축만 생략한다 |

## 전사 코퍼스 (조직 전체 통계)
개별 모델이 아니라 조직이 쌓아온 K파일·잡·리포트 전체를 집계한다(개인 식별 없음).
| 도구 | 인자 | REST | 설명 |
|---|---|---|---|
| `corpus_summary` | — | GET /corpus/summary | 전사 모델 규모 — 세션·파일·잡 수와 메시 규모 분포 |
| `material_usage` | limit? | GET /corpus/materials | 물성 카드별 사용 모델 수 — 어떤 `*MAT_` 가 몇 개 K파일에 실제로 쓰였나 |
| `operation_usage` | — | GET /corpus/operations | 오퍼레이션 실행 이력 집계 — 실제 전처리 관행과 성공률 |
| `section_contact_usage` | limit? | GET /corpus/sections-contacts | `*SECTION_`(요소 정식)·`*CONTACT_` 카드 사용 분포 |
| `report_corpus` | — | GET /corpus/reports | 해석 결과 분포 — 리포트 종류·케이스 수·반복되는 findings |

## 낙하/충격 리포트
SmartTwin 파이프라인이 만든 deep(단건 심층)·sphere(전각도 낙하)·impact(전위치 부분충격) 리포트 HTML 인제스트·분석.
| 도구 | 인자 | REST | 설명 |
|---|---|---|---|
| `ingest_report` | session_id, filename, html_content, kind?, label?, scenario_content?, kfile_id?, project?, dev_rev?, variation?, doe?, focus?, base64_encoded? | POST /sessions/{id}/reports | 리포트 HTML 인제스트(문자열 — 소용량). 대용량은 REST intake. project(없으면 리포트에 박힌 과제 이름) · dev_rev 가 있으면 반입 때 개정에 이어진다 — 자동 잇기와 **같은 판정**이다(11-12). 이름이 허브 과제 하나로 풀리면 그 과제의 판에(`rule`), 허브 과제와 맞는데 하나로 정해지지 않으면 잇지 않고, 허브가 모르는 이름만 글자 그대로의 판에(`eng_meta`). 응답 `task_links` — 반입 뒤 과제 잇기가 센 수(SRC-09 — 이름이 허브 과제 하나로 풀려 반입 때 이어졌으면 `already` 1 이고 `linked` 는 그 뒤에 새로 잇거나 옮긴 수다. `candidates`(고를 후보가 있다) · `unmatched`(없다)는 하나로 풀리지 않은 이름의 수고 선이 있는지와 따로다 — 허브가 모르는 이름은 글자 그대로 이어진 채, 하나로 정해지지 않은 이름은 잇지 않은 채 센다(선은 `report_revision` 의 `linked`). 기능이 꺼져 있으면 `skipped: off` — 그때도 반입 때 잇기는 돌지만 위 판정을 따르지 않는다(거울에 허브 과제가 남아 있어도 어느 이름이든 예전처럼 글자 그대로의 판에 `eng_meta` 로 — 허브가 바꾼 옛 과제명만 지금 과제명으로 푼다). 나중에 켜면 받기 뒤 자동 잇기 · 일괄 적용이 하나로 풀리는 이름의 그 선을 판정대로 옮긴다) |
| `report_upload_instructions` | project?, filename? | (안내 전용) | 로컬 리포트+K파일 업로드용 REST intake 명령(kr_ PAT curl)을 준다 — MCP 로 GB 못 나름 |
| — (REST 전용) | file, kfile?, scenario?, session_id?/session_name?, kind?, project?, … (multipart, .gz 가능) | POST /reports/intake | **원샷 반입** — (세션 생성/지정)+K파일+리포트+scenario 를 한 호출로. 대용량은 여기로. 반입 때 개정 잇기 · 응답 `task_links` 는 `ingest_report` 줄과 같다(SRC-09 — 자동 잇기와 같은 판정 · 이름이 허브 과제 하나로 풀려 반입 때 이어졌으면 `already` · `candidates` · `unmatched` 는 선이 있는지와 따로다 · 기능이 꺼져 있으면 `skipped: off` — 그때 반입 때 잇기는 판정 없이 글자 그대로 잇는다) |
| `list_reports` | session_id, kfile_id? | GET /sessions/{id}/reports | 세션의 리포트 목록(kfile_id=그 K에 매달린 것만) · 행마다 `images_used`(find_reports 와 같은 칸) |
| `report_facets` | — | GET /reports/facets | 검색 facet — 어떤 kind·과제·rev·방향컨셉·초점·심각도·높이가 있나 + 건수(먼저 '뭐가 있나') |
| `find_reports` | kind?·project?·dev_rev?·variation?·doe?·focus?·doe_strategy?·scenario_type?·drop_height?·severity?·min_worst_stress?·min_worst_g?·has_part?·q?·since/until?·session_id?·kfile_id?·external_job_key?·sort·order·limit | GET /reports | 조건으로 리포트 검색(전 세션, 서버 다축 필터). 목표→리포트 특정 · 행마다 `images_used`(런마다 실제로 쓴 SIF — 역할 kmm · lsdyna · post 마다 version · sha256 · n_runs 와 runs{listed, read}. 7-1 반입이 런 폴더의 provenance.json 을 읽었을 때만, 아니면 null) |
| `report_query` | report_id, part_id?·category?·angle_name?·near_roll/pitch+angle_tol_deg?(yaw 무시)·metric?·min/max_value?·sort·limit | GET /reports/{id}/query | 리포트 내부 fact 드릴다운(부품×각도×물리량×값, 서버 필터) |
| `report_blocks` | report_id | GET /reports/{id}/blocks | 임베드 블록 **전수** 목록 — 이름·형태·크기·`read_by_parser`(정규화가 아직 해석 안 하는 것도 다 보인다) |
| `report_block` | report_id, name, path?·limit?·max_bytes? | GET /reports/{id}/blocks/{name} | 블록 하나(또는 `a.b.0.c` 하위) — 무엇이든 끝까지 되짚는다. 크면 잘라서 **잘랐다고 말한다** |
| `report_hotspots` | report_id, criterion?·part_id?·top·order·case_key?·view? | GET /reports/{id}/hotspots | ★핫스팟 군집(deep · sphere) — **어디가 뜨거운가**. 중심·반경·요소수·피크시각(deep 은 부피·피크요소까지). sphere 는 각도마다 + `envelope`(파트 × 기준마다 전 각도 최강) · `case_key` 로 한 각도. 정렬은 **절대값**. `view="contract"` 는 같은 군집을 양 하나(von_mises 먼저 · criterion 이면 그 양 · quantity · quantities)로 이월 계약 꼴(deck · pid · elem · xyz_mm · frame · quantity · value · unit · time_ms · run · reason)로 |
| `report_contact_profile` | report_id, metric?(pf·ti·tw)·top·case_key?·axis_top | GET /reports/{id}/contact_profile | ★파트쌍 × 각도(위치) 접촉 스칼라(sphere · impact) — 쌍마다 최대와 그 각도 · 가장 센 각도 상위 · `case_key` 면 그 각도의 엣지(접촉 그래프). **전 각도**가 실린다. None = 접촉 없음(0 이 아니다) |
| `report_behavior_clusters` | report_id | GET /reports/{id}/clusters | 거동 아키타입 군집(impact). `degenerate`(선언≠사용)·`is_mock` 를 숨기지 않는다 |
| `report_analytics` | report_id, block? | GET /reports/{id}/analytics | 큰 분석 블록 요약(doe_analysis·deep_analytics·insights·physics…). 생성기 `summary` **그대로** |
| `report_media` | report_id, case_key?·kind?·role?·images_only? | GET /reports/{id}/media | 결과 이미지·영상 **목록**. `can_llm_view` 가 모델이 볼 수 있는지를 가른다(mp4 는 못 본다) |
| `report_image` | report_id, case_key?·path?·role | (media + 파일 다운로드) | ★결과 이미지를 **그림으로** 돌려준다 — 모델이 실제로 보고 판단한다. 그림 앞에 출처 한 줄(report·case·file_id·sha256·path) |
| `report_compare` | report_id, case_keys[], metrics?·max_images? | (cases + media) | ★케이스 여러 개를 **지표 표 + 이미지**로 한 번에 비교 — 리포트 쓸 때 쓴다. 장수 상한, 넘으면 **뺀 수를 말한다**. 이미지마다 출처 한 줄(report·case·file_id·sha256·path) |
| `report_angle_stats` | report_id, metric?·part_id?·category?/angle_name?/near_lon+near_lat+tol_deg?·top_parts? | GET /reports/{id}/angle-stats | 특정 각도군 표준 통계(분포 n/mean/std/CoV/백분위/IQR/최악 + 부품별 위험·민감도). available_metrics 자동 감지 |
| `update_report_meta` | report_id, label?·project?·dev_rev?·variation?·doe?·focus?·kfile_id? | PATCH /reports/{id} | 과제명·rev·초점·K파일 링크 수동 설정(""=삭제). project 나 dev_rev 를 주면 **기계가 이은** 개정 연결이 따라간다 — 자동 잇기와 **같은 판정**이다(11-12). 이름이 허브 과제 하나로 풀리면 그 과제의 판으로(이미 거기면 그대로), 허브 과제와 맞는데 하나로 정해지지 않으면 어디로도 가지 않고(있던 연결은 그대로다 — 그 연결이 메타 글자와 다른 판이면 `report_revision` 의 `mismatch` 가 말하고, 메타 글자 그대로의 판이면 `mismatch` 는 비어 있다 — 그때는 `ambiguous` · `task_candidates` · `plan_task_links` 의 그 이름 줄로 본다), 허브가 모르는 이름이면 글자 그대로의 판으로 간다. 과제·개정 기능이 꺼져 있으면 판정을 따르지 않고 어느 이름이든 글자 그대로의 판으로 간다(거울에 허브 과제가 남아 있어도). 사람이 손으로 확정한 연결 · 사람이 끊은 리포트 · 허브가 합쳤거나 옮긴 과제의 판에 이어진 연결은 그대로(메타만 저장 — 합쳐진 과제명도 새로 잇는 리포트만 합친 곳으로, 12-03), 설계안 · DOE 만 고치면 연결을 보지 않는다. 응답은 연결이 어떻게 됐는지 싣지 않는다 — `report_revision` 으로 확인한다 |
| `attach_report_scenario` | report_id, scenario_content | POST /reports/{id}/scenario | 시뮬 조건 scenario.json 첨부 — 요약 캐시 + K파일 자동매칭 |
| `attach_render` | report_id, path?(결과 폴더 또는 zip) · file_id?(먼저 올린 세션 zip — 둘 중 하나) | POST /reports/{id}/renders | SceneForge 렌더 결과(C-11)를 리포트 미디어에 **더한다** — render_id 멱등 · sha256 · 크기 전부 맞아야(전부 아니면 전무) · 실패한 렌더는 기록만 · 소유자만 |
| `attach_cad` | report_id, path?(fe_cad 묶음 폴더 또는 zip) · file_id?(먼저 올린 세션 zip — 둘 중 하나) | POST /reports/{id}/cad | StepForge fe_cad 묶음(C-6 가중치 · C-7 glb)을 리포트의 형상으로 붙인다 — 리포트 하나에 하나 · 같은 묶음 멱등 · 다른 열쇠면 갈아 끼움 · sha256 · 크기 · 열쇠 · 가중치 배열 · glb 정점 · 파트 겹침 전부 맞아야(전부 아니면 전무) · 소유자만. 붙이면 맵에서 「형상 보기」 |
| `report_headline` | report_id | GET /reports/{id}/headline | 리포트의 결론 — 한 문장(`headline`)과 이어 볼 문장(`points`), 어디까지 믿을 수 있는지(`caveats`), 나쁜 파트, 떨어진 쪽마다의 최악, 묶은 소견, 견준 앞 리포트. 방향은 이름이 아니라 실제로 떨어진 쪽으로 센다. 리포트 화면의 「개요」 와 같은 값 |
| `report_summary` | report_id | GET /reports/{id} | kind·과제메타·scenario·sim_params·parts·findings·전역 최악·검색축 · 7-1 반입이면 `reservation`(예약 원장 · 매니페스트 요약 · 이미지 출처) · `images_used`(런마다 실제로 쓴 SIF — find_reports 행과 같은 꼴) |
| `report_worst_cases` | report_id, metric?, top_n? | GET /reports/{id}/cases | 최악 케이스 랭킹(sphere=방향, impact=위치, deep=단건) |
| `report_part_risk` | report_id, part_id? | GET /reports/{id}/parts | 파트별 최악값·발생 케이스·최소 안전율 |
| `report_case` | report_id, case_key | GET /reports/{id}/cases/{key} | 한 케이스 상세(파트별 메트릭) |
| `report_directional` | report_id, part_id? | GET /reports/{id}/directional | 방향 범주(sphere 면/엣지/코너, impact F1~F6)별 최악 응력·G |
| `report_scatter` | report_id, metric?, part_id? | GET /reports/{id}/scatter | 방향 섭동 산포(sphere) — 26방향별 mean/std/CoV/최악 + 민감도 |
| `report_energy_flow` | report_id, case_key?, offset? | GET /reports/{id}/energy | deep=에너지밸런스·접촉력·Newton-3, sphere/impact=하중경로 그래프(엣지 peak_force·total_work·total_impulse). 상세는 **상위 각도에만** — 없는 케이스는 null + 까닭(다른 각도로 안 떨어진다) · `available_case_keys`(offset 부터 200 개) · `available_case_keys_total` · `available_case_keys_truncated` · `flow_case_key` |
| `report_part_energy` | report_id, part_id? | GET /reports/{id}/part-energy | 파트별 에너지(내부 IE·운동 KE) 시계열(deep matsum, 있을 때) |
| `report_part_series` | report_id, case_key, part_id | GET /reports/{id}/cases/{key}/series | 케이스·파트 시계열(응력/변형률/G/변위, 다운샘플) |
| `report_geometry` | report_id | GET /reports/{id}/geometry | impact 디바이스 외곽선+파트 footprint(XY)+z범위 — 부품 위치 시각화 |
| `report_findings` | report_id, severity? | GET /reports/{id}/findings | 위험 소견(CRITICAL/WARNING/INFO) |
| `compare_reports` | report_ids[], part_id? | (다중 GET) · GET /reports/compare | 리비전/조건 간 파트별 최악값 비교 + 첫 리포트에 견준 결론(`verdicts` — 최댓값과 방향의 가운뎃값이 엇갈리는지 · 견줄 때 조심할 것) |
| `publish_report_to_datahub` | report_id, project, stage, variation?, doe?, unit?, title? | POST /reports/{id}/publish-datahub | AI Data Hub 에 범용 sim_report 레코드로 등재(eng_meta 연계) |
| `delete_report` | report_id | DELETE /reports/{id} | 리포트 삭제(원본 HTML 포함) |

## 캠페인 묶음 적재
한 과제 · 한 판의 런 수백 ~ 천 개를 캠페인 하나로 묶어 받는다. 파일 본문은 MCP 로 오지 않는다 — 런마다 REST intake 에 `campaign_id` ·
`run_key` 를 붙여 보낸다(한 호출에 리포트 하나). 상태 단어는 pending(목록에만 있다) · received(받았다) · skipped(같은 내용이라 건너뛰었다) ·
rejected(거절 — 까닭은 `reject_reason`)이고, `ingest_state` 는 그 런의 마지막 시도 결과 · `report_id` 는 그 런이 가진 리포트다.
| 도구 | 인자 | REST | 설명 |
|---|---|---|---|
| `create_campaign` | name, project?, dev_rev?, analysis_method?, analysis_target?, doe_strategy?, drop_height_mm?, duration_ms?, thickness_axis?, impactor?, health_thresholds?, required_extractions? | POST /campaigns | 캠페인을 만든다. 같은 이름을 이미 썼으면 오류(409) — 글에 있던 캠페인의 id 가 있다. 만든 사람만 본다(목록 · 하나 · 고침 · 지우기는 아래 네 도구) |
| `list_campaigns` | project?, q?, limit?, offset? | GET /campaigns | 내 캠페인 목록(최근에 만든 것부터) — total · 쪽(limit 1~200 · 기본 50) · 줄마다 만들기 칸 + runs_listed · runs_reported(리포트를 가진 런). 과제(같은 글) · 이름 일부(대소문자 무시)로 거른다 |
| `get_campaign` | campaign_id | GET /campaigns/{id} | 캠페인 하나 — 만들기 칸 + 상태별 런 수(`counts` — 적재 상태와 같은 셈) |
| `update_campaign` | campaign_id, name?, project?, dev_rev?, analysis_method?, analysis_target?, doe_strategy?, drop_height_mm?, duration_ms?, thickness_axis?, impactor?, clear? | PATCH /campaigns/{id} | 설명 칸을 고친다 — 준 칸만 · `clear` 의 칸은 비운다(REST 는 null) · 검사는 만들기와 같다 · 같은 이름은 409(그 id · 아무것도 안 바뀐다) · `changed`. 설정 구역은 `set_campaign_settings` |
| `delete_campaign` | campaign_id | DELETE /campaigns/{id} | 캠페인 · 런 목록 · 무리 · 기준값 · 자리(지표)를 지운다 — **런에 묶였던 리포트 · 세션 · 파일과 묶음 판은 남긴다**(캠페인 밖 리포트가 된다 · 런의 출처 · 건강 · 추출은 함께 사라진다). `removed` · `kept` 수. 주인만 · 다시 지우면 404 |
| `ingest_campaign_manifest` | campaign_id, runs[]({run_key, doe?, pitch?, roll?, provenance?, config_generation?, superseded_by?, health?, extraction?}) | POST /campaigns/{id}/runs | 런 목록을 올린다 — 새 run_key 는 pending 으로 더하고, 있는 것은 상태 · 리포트를 둔 채 보낸 칸만 맞춘다(객체 칸은 통째로 · null 은 비운다). 한 요청 5,000 런까지 · 한 요청 안 겹친 run_key 는 거절 · 런을 빼는 길은 없다 · superseded_by 는 같은 캠페인의 다른 run_key(자기 자신 · 고리는 거절) · provenance · health · extraction 안의 모르는 열쇠는 거절 |
| `set_campaign_health_thresholds` | campaign_id, energy_ratio_max?, hg_over_ie_max?, added_mass_pct_max?, ke0_rel_tol?, contact_energy_min_mJ? | PUT /campaigns/{id}/health-thresholds | 건강 판정 문턱을 바꾼다 — 안 준 열쇠는 기본값(1.05 · 0.10 · 0.5 % · 0.10 · −100 mJ). 판정은 읽을 때 세므로 곧바로 든다 |
| `campaign_provenance` | campaign_id, config_generation?, limit?, offset? | GET /campaigns/{id}/provenance | 설정 세대별 런 수 · `mixed_config` · 출처가 빈 런 수 · 대체된 런 수 · 런마다 출처 |
| `campaign_health_table` | campaign_id, include_invalid?, limit?, offset? | GET /campaigns/{id}/health | 머리 줄(유효 n / 전체 N · 제외 까닭별 건수) · 문턱 묶음(`ref`) · 런마다 건강 수치 · 판정(valid · warn · invalid) · 제외 까닭. 기본은 통계에 넣는 런만 |
| `report_health` | report_id | GET /reports/{id}/health | 리포트 하나(런 하나)의 건강 · 판정 — 캠페인 문턱으로. 캠페인 주인이 아니면 campaign 을 비운다 · 캠페인 밖 리포트는 health_missing |
| `set_campaign_required_extractions` | campaign_id, required_extractions[]({field, parts?, states?}) | PUT /campaigns/{id}/required-extractions | 필수 추출 목록을 통째로 바꾼다(빈 목록이면 지운다). 목록이 없는 캠페인은 모든 런의 d3plot 삭제가 보류다 |
| `campaign_deletion_clearance` | campaign_id, status?, limit?, offset? | GET /campaigns/{id}/deletion-clearance | d3plot 삭제 허가(**조회만** — 지우기는 KooChainRun) — 머리 줄(허가 · 보류 · 이미 지움) · 런마다 allow · hold · deleted 와 빠진 항목(field_missing · parts_missing · states_sampled · states_unknown) · 피크 표지 |
| `report_extraction` | report_id | GET /reports/{id}/extraction | 리포트 하나(런 하나)의 추출 목록 · 피크 표지(`peak_provenance` — peak_source · states_read/total · peak_may_be_missed) · 그 런의 삭제 허가. 캠페인 주인이 아니면 campaign · clearance 를 비운다 |
| `build_report_bundle` | campaign_ids[], spec({tables[]({kind, metrics?, parts?}), figures?({roles?, exts?}), include_invalid?}), as_of?, bundle_id?, label? | POST /bundles | 보고서용 묶음을 짓는다(DF-13) — 표 종류 runs · case_metrics · part_peaks · 그림 인용(파일 id · sha256 · 영상 빼고). 주소(`bundle_id`)에 판을 쌓고, 숫자가 같으면 판을 올리지 않는다(`unchanged`) · 다르면 `changes_counts`. 숫자마다 `source_path` · 수치 기준 줄(`basis.line`) · 인용 꼴(`citation`). 한 판 200,000 개까지 |
| `report_bundle` | bundle_id? · campaign_id?(하나만), version?, items?, limit?, offset? | GET /bundles/{id} · GET /campaigns/{id}/bundles/latest | 묶음의 판 하나(기본 마지막) — 머리 · 명세 · 표 · 그림 · 출처 · 바뀐 숫자 · 판 목록. `items=true` 면 숫자 항목 쪽(`source` 는 출처 경로를 푼 것) |
| `report_bundle_diff` | bundle_id, from_version?, to_version? | GET /bundles/{id}/diff | 두 판 사이 바뀐 숫자 — 더해짐 · 빠짐 · 값 바뀜(옛 값 → 새 값). 기본은 마지막 판과 그 앞 판 |
| `campaign_overview` | campaign_id | GET /campaigns/{id}/overview | 캠페인의 결론 — 기준을 넘었는지 · 가장 나쁜 파트와 방향 · 어디까지 믿을 수 있나 · 뺀 런과 할 일(`next`). 셈은 여유 표와 같다. 콘솔 캠페인 「개요」 와 같은 글 |
| `set_campaign_part_groups` | campaign_id, groups[]({group_key, label?, part_ids[], part_key?}) | PUT /campaigns/{id}/part-groups | 부품 무리를 통째로 바꾼다(빈 목록이면 지우고 all = 모든 파트로 센다) |
| `campaign_angle_table` | campaign_id, metrics?, groups?, thickness_axis?, include_invalid?, include_ke_jump?, config_generation?, limit?, offset? | GET /campaigns/{id}/angle-table | 각도마다 방향(요청서 식 · 덱 틀) · 범주(face · edge · corner) · 라벨(26 방향) · 충격 수 · 두 번째 충격 · 첫 KE · 무리별 피크(시각 ms · 충격 차수 · KE 비) |
| `campaign_angle_stats` | campaign_id, metric?, groups?, thickness_axis?, include_invalid?, include_ke_jump?, config_generation?, top? | GET /campaigns/{id}/angle-stats | n · 제외(excluded_ke_jump) · 다회 충격 비율 · 무리별 분포 · 상위 · 하위 · 범주별 · 라벨별 · 덮임 |
| `campaign_peak_table` | campaign_id, metric?, groups?, include_invalid?, include_ke_jump?, config_generation?, limit?, offset? | GET /campaigns/{id}/peaks | 각도 × 무리 피크(시각 ms · 충격 차수 · KE 비 · peak_source) · 충격별 표 |
| `set_campaign_criteria` | campaign_id, criteria[]({part_id \| group_key, failure_mode?, metric_axis, criterion_value, unit, source_platform?, source_record_id?, version?}) | PUT /campaigns/{id}/criteria | 기준값 묶음을 통째로 바꾼다(여유는 이것만 쓴다) |
| `campaign_part_margin` | campaign_id, metric_axis?, include_invalid?, include_ke_jump?, config_generation? | GET /campaigns/{id}/part-margin | 부품 · 무리 · 지표 축마다 값 · 가운데값 · 기준값 · 출처 · 비 · 넘은 각도 비율 · 상위 10 % 각도(기준 없으면 criterion_unset) |
| `campaign_sphere_map` | campaign_id, metric?, group?, center?, thickness_axis?, include_invalid?, include_ke_jump?, config_generation?, include_grid?, figure? | GET /campaigns/{id}/sphere-map | 경위도 격자(361 × 181 · 8 방향 역거리 제곱) · 센 띠 가운데 · Mollweide 그림(이미지 블록) · REST format=json · svg · png |
| `set_campaign_sites` | campaign_id, sites[]({site_id, face?, col?, row?, x_mm?, y_mm?, under_category?, impactor?, run_key?, footprint?, metrics?[]}) | PUT /campaigns/{id}/sites | 부분충격 자리 표를 통째로 바꾼다 |
| `campaign_site_table` | campaign_id | GET /campaigns/{id}/sites | 자리마다 지표 · 기준 대비 비 · 덮임(빠진 자리 · footprints_are_measured) |
| `campaign_site_map` | campaign_id, metric?, part?, figure? | GET /campaigns/{id}/site-map | 면마다 자리 지도(이미지 블록) · 빠진 자리 빈 빨간 원 · footprint 합성 경고 |
| `import_part_map` | from_model, to_model, rows[]({a_pid?, b_pid?, basis, center_dist_mm?, size_rel_diff?, title_token_jaccard?, role?}), label? | POST /part-maps · GET /part-maps/{id} | 파트 짝 표 — 짝 근거(basis) 필수, name 뿐인 짝은 비교에 안 쓴다 |
| `compare_campaigns` | a, b, part_map, metric?, match?, tol_deg? | GET /campaigns/compare | 공통 각도만 — 짝별 가운데 비 · 상위 5 합 비 · 크기 high · mid · low · 사라진 · 새로 생긴 파트 |
| `set_campaign_pair_rule` | campaign_id, metrics[]({metric, group_key?, max_diff_pct}), rank_corr_min?, max_failed_pairs? | PUT /campaigns/{id}/pair-rule | 설정 쌍 합격 규칙 |
| `compare_config_pairs` | campaign_id, old, new | GET /campaigns/{id}/config-pairs | 같은 DOE 의 옛 · 새 세대 쌍 — 차 % · 순위 상관 · 넘은 쌍 · 판정(pass · rerun_required · no_pairs) |
| `set_campaign_frame_offset` | campaign_id, dx, dy, dz, source? | PUT /campaigns/{id}/frame-offset | 결과(d3plot) 틀 → 덱 틀 이동값 |
| `set_campaign_settings` | campaign_id, health_thresholds?, required_extractions?, part_groups?, criteria?, sites?, pair_rule?, frame_offset? | PATCH /campaigns/{id}/settings | 위 일곱 구역을 **한 번에** — 모두 검사한 뒤 한 커밋, 하나라도 틀리거나 쓰다 실패하면 아무것도 안 바뀐다(null = 그대로 · 빈 목록 = 지움). 둘 이상을 바꿀 때는 이것 |
| `campaign_hotspot_sites` | campaign_id, part_id, criterion?, radius_mm?, dx?, dy?, dz?, include_invalid?, include_ke_jump?, config_generation? | GET /campaigns/{id}/hotspot-sites | 핫스팟 군집을 덱 틀로 묶은 자리 — 덱 중심 · 되풀이 각도 · 응력 분포 · 대표 각도 · bbox 포함률 |
| `rename_session_part` | session_id, part_id, file_id, title | PATCH /sessions/{id}/parts/{pid} | *PART 제목을 제자리에서 바꾼다(70 자 · ASCII) — 파트 줄(같은 제목 하나일 때) · 인클루드하는 덱 메타도 |
| `campaign_ingest_status` | campaign_id, state?, limit?, offset? | GET /campaigns/{id}/ingest-status | 목록 수 · 상태별 수(`listed = pending + received + skipped + rejected` · `with_report`) · 런마다 상태 · report_id · sha256 · 거절 까닭 |
| — (REST 전용) | intake 폼 + campaign_id, run_key(둘 다) | POST /reports/intake | 리포트 하나를 그 런의 것으로 받는다 — 같은 내용이 다시 오면 건너뛰고(200 · skipped) 다른 내용이면 거절(409 · 가진 리포트는 그대로). 목록에 없는 run_key 는 400. 런을 찾은 뒤의 4xx 는 까닭이 런에 적힌다(401 · 429 · 요청 꼴 422 · 5xx 는 적히지 않는다). 올리기 길은 토큰 하나에 분당 한도가 있다(429 `Retry-After`) |

## 과제 · 개발 개정 (온톨로지)

과제의 정본은 **SP 허브**다 — 여기에 과제를 만들거나 고치는 도구는 **없다**(있으면 다음
받기가 덮어쓰고 그 사실이 고친 사람에게 안 보인다). 쓰는 것은 **우리 것**(개정 · 별칭)뿐이다.
기능이 꺼져 있으면 모든 도구가 **꺼졌다고 사유와 함께** 거절한다(409).

| 도구 | 인자 | REST | 메모 |
| --- | --- | --- | --- |
| `list_tasks` | q?·limit?·project? | GET /ontology/tasks | 허브 과제 목록. `q` 는 key(과제명)·task_code(과제코드)·**별칭**(허브 `properties.aliases` · 우리 별칭)·label 을 본다 · **순위를 매긴 뒤 자른다**(`truncated` · `total`) · 항목마다 `matched_by` · `match_kind`(prefix · word · substring). `deprecated` 는 새로 고르지 않는다. ★비면 `reason`(「꺼졌다」≠「없다」) · `last_error`(허브 오류 원문)는 관리자에게만 |
| `task_revisions` | task_key | GET /ontology/tasks/{k}/revisions | 개정 줄 — `rev_seq` 순, 각 판의 리포트와 앞 판. 판마다 리포트는 **읽을 수 있는 것만**(`scope` — 관리자는 전부) |
| `compare_task_revisions` | task_key | GET /ontology/tasks/{k}/compare | ★판끼리 **견준다** — 최악응력·최악G·심각도·케이스와 **앞 판 대비 변화**. 안 잰 것은 `null` 이고 0 이 아니다. 리포트 줄 · 수치는 **읽을 수 있는 리포트만**으로 센다(`scope` — 관리자는 전부, 사용자 결정 11-11) |
| `report_revision` | report_id, task_key? | GET /reports/{id}/revision | 이어진 개정(`linked`) + **어긋남** + 후보와 근거 + 과제의 허브 처지(`task_state` — `merged` 면 관리자가 화면에서 옮긴다 · `moved` 면 허브가 다른 타입(`moved_to`)으로 옮겼다 — 그쪽 과제로 판을 다시 확정한다 · `gone` · `deprecated`). `mismatch.kind` 가 `renamed` · `merged` 면 잘못이 아니다(수동 메타가 옛 이름). `unlinked`(by · at · was) 가 있으면 사람이 끊었다 — 자동 잇기가 다시 잇지 않는다. `mismatch` 는 글자가 아니라 판정으로 가른다 — 과제코드 · 별칭으로 적힌 이름이 풀리는 과제의 판에 이어져 있으면 비어 있다(11-12). `linked.source` — 이 리포트의 선을 누가 이었나(`manual` 사람 · `rule` 기계 — 이름이 허브 과제 하나로 풀렸다(반입 · 메타 고침 · 받기 뒤 · 일괄 적용 · 끊은 기록을 지운 뒤) · `eng_meta` 기계 — 허브가 모르는 이름을(기능이 꺼져 있던 때에는 어느 이름이든) 글자 그대로 · 누가 이었는지 적지 않던 때의 옛 선은 그 판이 사람 판이면 `manual`, 아니면 null — 기계가 지은 판에 사람이 확정하면 그 판의 다른 옛 선은 그때 `eng_meta` 가 된다). 선을 이을 때 찍은 표시다 — 이름이 풀리는 그 판에 이미 이어져 있던 선은 옛 표시(`eng_meta` · `manual` · null)가 그대로다(지금은 허브 과제로 풀리는 이름인데 `eng_meta` 일 수 있다). `alias_missing` — 사람이 붙인 별칭의 끝이 거울에 없어(지워짐 · 받은 적 없음 · 옮김 — 합쳐진 과제는 합친 곳으로 따라간다) 그 별칭으로는 허브 과제에 잇지 않았다(그 끝은 `task_candidates` 에 까닭과 함께 · 그 별칭만 맞는 이름이면 리포트는 글자 그대로의 판에 있을 수 있다) |
| `set_report_revision` | report_id, task_key, code, model_key?·supersedes?·note? | PUT /reports/{id}/revision | ★사람의 확정으로 기록된다(재인제스트에 안 지워진다) — **짐작으로 부르지 마라**. `task_key` 는 과제명 · 과제코드 · 옛 과제명 · 별칭 — 과제 하나로 풀리면 그 과제명으로 잇고(`task_resolved`) 없음 · 둘 이상이면 400 `task_unresolved` + 후보(허브 거울이 빈 박스는 글자 그대로). 사람이 끊은 기록이 있으면 지운다. 기계가 지은 판에 확정하면 그 판의 다른 리포트의 옛 선(누가 이었는지 안 적힌 선)에 기계가 이었다고 먼저 적는다 — 그 리포트를 누가 고치는 중이면 409 `busy`(아무것도 안 바꾼다 — 잠시 뒤 다시 부른다) |
| `unlink_report_revision` | report_id | DELETE /reports/{id}/revision | 연결을 끊는다. **개정 객체는 남는다**(다른 리포트가 달려 있거나 줄의 가운데일 수 있다). ★끊은 사람 · 때를 **기록**한다 — 자동 잇기(받기 뒤 · 반입 뒤 · 관리자 일괄 적용) · 수동 메타 고침이 다시 잇지 않는다(11-11) |
| `clear_report_unlink` | report_id | DELETE /reports/{id}/revision/unlinked | 사람이 끊은 기록을 지운다(소유자만) — 지운 뒤 그 리포트의 자동 잇기를 바로 한 번 돈다(`task_links`). 그래도 선이 없으면 반입 · 메타 고침과 같은 잇기를 한 번 돈다 — 허브가 모르는 이름은 끊기 전처럼 글자 그대로의 판에 지금 이어진다(`task_links` 는 자동 잇기의 수 그대로라 그 이름은 못 붙임으로 센다). 기록이 없으면 거절 |
| `confirm_task_alias` | alias, task_key, note? | POST /ontology/aliases | 자유 문자열을 정본 과제에 붙인다(관리자). 한 문자열은 **한 과제만** 가리킨다. 다른 정확 일치(과제명 · 과제코드 · 옛 과제명 · 허브 별칭 · 같은 이름)가 다른 과제를 가리키면 엇갈림이라 잇지 않고 후보로 남는다. 붙인 과제가 거울에 없으면 그 별칭으로는 잇지 않는다(`alias_missing` — 그 끝은 까닭과 함께 후보로 · 그 별칭만 맞는 이름의 리포트는 반입 때 예전처럼 글자 그대로의 판에 이어진다). 허브가 이름을 바꾼 **옛 과제명**에 붙였으면 지금 이름의 과제로, **합쳐 없어진** 과제면 합친 곳으로 본다 |
| `remove_task_alias` | alias | DELETE /ontology/aliases | 별칭을 뗀다(관리자). **이미 이어 둔 개정은 안 건드린다** |
| `plan_task_links` | limit? | GET /ontology/task-links | 과거 붙이기 **계획**(로그인한 누구나 — SRC-10) — 아무것도 쓰지 않는다. 붙는 것·후보·못 붙인 것을 가른다. 붙는 것은 글자 그대로 맞는 원천이 과제 하나로 모일 때만 — 엇갈리면 `ambiguous: true` 후보(그만 쓴 과제는 살아 있는 과제가 안 맞을 때만 센다 — 하나면 잇고 여럿이면 못 붙임). 항목 `alias_missing` — 사람이 붙인 별칭의 끝이 거울에 없어(지워짐 · 받은 적 없음 · 옮김) 그 별칭으로는 잇지 않았다 — 그 끝은 까닭과 함께 후보로 온다(그 별칭만 맞는 이름은 허브가 모르는 이름이라 반입 때 글자 그대로의 판에 이어져 있을 수 있다). 합쳐진 과제를 가리키는 별칭 · 합쳐진 과제의 제 이름(과제명 — 12-03 F-12, 예전엔 글자 그대로의 옛 판)은 합친 곳으로 따라간다 — 아직 안 이은 리포트만이다(이미 합쳐진 과제의 판에 이어진 리포트는 자동 잇기 · 일괄 적용 · 반입 · 메타 고침이 옮기지 않고 `kept_merged` 로 센다 — 관리자가 합친 과제 옮기기로, 사용자 결정 12-03). ★일반 사용자는 **읽을 수 있는 리포트(소유 · 같은 소속)만** 들고 수도 그것으로 센다(`scope: readable`), 시스템 관리자는 전부(`scope: all`). 적용(`POST /ontology/task-links/apply`)은 관리자만(403) — 자동 잇기와 같은 기계 출처(`rule`)라 사람이 끊은 · 손으로 확정한 리포트는 건너뛰고 세며(`skipped_unlinked` · `kept_manual` — 이어진 판의 과제를 허브가 합쳤거나 다른 타입으로 옮긴 리포트도 옮기지 않고 `kept_merged`), 받기 잠금이 잡혀 있으면 409 `busy`(그 잠금을 쥐는 길은 문구가 댄다). ★`links` 는 허브 받기 뒤 · 리포트 반입 뒤 **스스로 이어진다**(SRC-09 — 과제·개정 기능이 켜져 있을 때 · 사람이 손으로 확정한 리포트 · 이어진 판의 과제를 허브가 합쳤거나 다른 타입으로 옮긴 리포트는 안 옮긴다). 반입 때 잇기 · 수동 메타 고침(`update_report_meta`)도 **이 판정을 따른다**(11-12) — `links` 의 이름은 반입 때 바로 그 과제의 판에 이어지고, 하나로 정해지지 않은 이름은 반입 때도 잇지 않으며, 허브가 모르는 이름만 글자 그대로의 판에 이어진다. 항목 `unlinked` · `counts.unlinked` 는 사람이 끊은 리포트 — 자동 잇기 · 일괄 적용이 건너뛴다. `counts.kept_merged` 는 붙는 것인데 이어진 판의 과제를 허브가 합쳤거나 옮겨 자동 잇기 · 일괄 적용이 그대로 둘 리포트 수(적용이 내는 `kept_merged` 와 같은 판정) |
| `ontology_sync_state` | — | GET /ontology/sync | 허브 수신 상태(읽기는 로그인한 사용자 누구나 — KR-17). 마지막 실행 결과는 셋(`ok` · `needs_check` · `failed`)과 사유 수 `problem_count` — 오류 원문(사유 줄 · 오류 글 · 층 2 반영의 `error` · 끊은 줄과 접을 때 못 옮긴 앞 판 줄 `dropped` · 옮긴 리포트 수 · 타입 줄 `last_error`)은 **시스템 관리자에게만**, 일반 사용자는 수(`problem_count` · 반영 수 — 미룬 이름 바뀜 `deferred` 포함 — 미뤘으면 `notes` 에도 한 줄)와 `last_status` 까지 · 정의 판 · 타입별 건수 · 옮길 합쳐진 과제 수. 타입의 `skipped` 는 **공개 안 된 타입**이라 건너뛴 것. ★타입 줄의 `stopped`(+`stopped_why`) 는 **멈춘 타입** — 받을 타입(`receive_types`) 밖이거나 카탈로그에 없어 더 받지 않는다(그 줄의 `last_status` · 건수는 마지막으로 받았을 때 그대로 — SRC-11). 맨 위 `problems` 는 지금 상태에서 본 문제(멈춘 타입 등). `last_run.counts.task_links` 는 받기 뒤 과제 잇기 결과(이음 · 후보 · 못 붙임 · 이름 없음 · 사람이 끊어 건너뜀 `skipped_unlinked` — 리포트 전부를 센 것이라 **시스템 관리자에게만**, 과제·개정 기능이 꺼져 있으면 `skipped: off`, 층 2 반영이 이름 바뀜 옮기기를 미뤘거나(`deferred`) 반영이 깨졌으면(`error` — 12-04 「늘 건너뜀」) 그 회차를 건너뛰고 `skipped: reflect_deferred` — 12-03, 미룬 것은 다음 받기가 옮긴 뒤 · 깨진 것은 반영이 고쳐진 뒤 잇는다(까닭은 `detail` · 받기 결과의 「확인 필요」)). 받기 실행은 관리자 화면에만 |
| `ontology_types` | — | GET /ontology/types | 받은 타입 정의(칸 · 관계)와 타입별 건수(활성 · 그만 씀 · 사용 안 함) — 읽기 전용 |
| `ontology_find` | type_slug, q?·state?·limit?·offset? | GET /ontology/objects | 받은 한 타입의 객체 — 사라진 것도 `active:false` 로 함께(지우지 않는다) |
| `ontology_object` | type_slug, key | GET /ontology/objects/{t}/{k} | 객체 하나 — 칸 · 상태 · 합쳐진 곳 · 옛 식별자 · 선. 옛 식별자로 물으면 `renamed_to`. 끝이 리포트인 선은 읽을 수 있는 리포트만(`scope`). 개정의 메모(`note`)는 그 메모를 쓴 사람(`note_by`) · 시스템 관리자만(그 밖에는 `note_hidden` — 쓴 사람이 안 적힌 옛 메모는 관리자만) |

## 해석 온톨로지 (cae — 후처리 꾸러미)

후처리(KooD3plotReader)가 리포트 옆에 내는 `<리포트 이름>.ontology.json`(어휘 정본 `platform/core/ontology/dynaforge-cae.json`)을 싣고 묻는다.
**캠페인 수준만 행으로** 싣는다(사용자 결정 10-31) — 런 · 파트 응답은 리포트 케이스가 정본이다. 리포트 행은 **리포트 가시성**을 따른다.

**코어 다리**(core-link SRC-08 — 정의는 `platform/core/ontology/dynaforge-core.json`) — 해석 파트 → 코어 부품 `maps_to`(다대일 · StepForge 와
**같은 정의** — 두 앱이 같은 블록을 바이트 그대로 싣는다. 개정 관계 `revision_of` · `supersedes` 도 같은 블록이다(출발 · 도착에 StepForge
`cad_revision` 과 우리 `dev_revision` — 두 앱의 회귀가 지문을 묶는다). StepForge 가 그 블록을 실으면 한 허브에 두 앱 정의를 어느 차례로 넣어도
서로 거절하거나 덮어 바꾸지 않는다 — 그쪽이 싣기 전에는 먼저 든 정의에 주인이 있으면(출처를 적은 묶음) 뒤 파일이 통째로 거절되고 주인이
없으면(손으로 넣음) 뒤 파일이 앞 정의를 덮는다) · 소견 → 고장모드 `indicates`(다대다) · 캠페인 → 해석 방법
`follows_method`(다대일). 공유 블록의 설명은 앱 중립이라 아래가 DynaForge 쪽 규칙이다. 부르는 칸은 파트 `name` · 소견 `failure_mode`(없으면 `title` — 소견의
규칙 선은 어느 칸의 글인지 `matched_from` 에 적는다) · 캠페인 `scenario_kind`. 그 글이 코어 거울 객체의 key · 이름 · 허브 별칭 · 옛 key · 우리 별칭과 **글자 그대로**(앞뒤 공백만 걷고 — 과제 잇기와
같은 견줌이지만 칸은 다르다 — 여기는 이름도 온전한 칸이라 이름만 맞아도 되고, 과제 잇기는 이름만으로 잇지 않는다) 맞고 그 칸들이 모두 객체
**하나**를 가리킬 때만 규칙 선(`basis: rule`)을 긋는다. 여럿(칸끼리 엇갈림 — 우리 별칭은 X 인데
다른 객체의 이름이 같은 글 — 포함. 끝이 거울에 없는 우리 별칭(허브에서 지워짐 · 허브가 key 를 바꿈)도 엇갈림이다) · 구분기호만 다름 · 품음은 후보로만 낸다(그만 쓴 객체는 후보에 안 낸다). 끝이 거울에 없는 우리 별칭은 살아 있는 객체가 글자 그대로 맞을 때만 그 후보의 까닭에 보인다 — 그 별칭 혼자이거나 그만 쓴 객체만 맞으면 까닭 없이 못 붙임(`unmatched`)이다(그만 쓴 객체 하나가 글자 그대로 맞아도 선을 긋지 않는다).
**살아 있는 객체가 정한다**(사용자 결정 11-12) — 그만 쓴(deprecated) 객체는 살아 있는 맞음을 막지 못하고, 살아 있는 객체가 하나도 안 맞을 때만 센다(글자 그대로 하나면 규칙 선 · 그 선의 `dst_deprecated: true`, 여럿이면 못 붙임). 우리 별칭이 그만 쓴 객체를 가리키는데 살아 있는 객체가 글자로 맞으면 후보(살아 있는 것 · 까닭에 별칭의 끝이 그만 썼다). 과제 잇기와 판정이 갈리는 자리가 있다 — 이때 과제 잇기는 살아 있는 과제로 잇고, 허브가 key 를 바꾼 객체를 가리키는 우리 별칭도 과제 잇기는 지금 key 로 따라간다(다리는 끝이 거울에 없는 별칭으로 본다). 어느 쪽으로 맞출지는 정하지 않았다.
사람 선(`basis: human`)은 다시 붙여도 남고, 가리키던 해석 객체가 사라지면 `stale`, 그 객체를 부르는 칸의 글이 바뀌면(캠페인 이름만 바뀐 것은 아니다 · 비어 있던 칸에 글이 생긴 것은 바뀐 것이다 — 그때 `src_label_then` · `renamed_from` 은 빈 글) `drift.renamed`(셈 `renamed`)로 보인다 — 같은 짝을 다시 확정하면 지금 글로 맞춘다(응답 `relabeled`).
선은 리포트 가시성을 따른다.
사람 선 확정 · 지우기는 MCP 도구가 아니라 REST 다 — `POST /reports/{id}/cae/bridges`(본문 `src_key` · `dst_key` · `dst_type?` · `relation?` ·
`note?`) · `DELETE /reports/{id}/cae/bridges?src_key=&dst_key=`. 리포트 주인과 시스템 관리자만(같은 소속 읽기 사용자는 403, 못 읽는 사람은 404).
타입이 다르면(cae_part 는 part 에만) 422, 다대일 다리에 다른 사람 선이 있으면 409, 규칙 선은 지우지 않는다(409).

| 도구 | 인자 | REST | 메모 |
| --- | --- | --- | --- |
| `attach_cae_package` | report_id, path | POST /reports/{id}/cae | 꾸러미를 싣는다(소유자). 어휘 판 · 짝 HTML 지문 · 종류 · 런 키가 맞아야 — 아니면 아무것도 안 바뀐다(같은 관계가 두 번 나오는 꾸러미도 거절 — 오류 글에 `duplicate_relation`). 같은 꾸러미는 행을 그대로 둔다. 붙일 때마다 **코어 다리**(maps_to · indicates · follows_method)를 지금 거울로 다시 짓는다 — 결과 `bridges`(규칙 · 사람 · 끊긴 사람 · 이름 바뀐 사람 선 수 · 후보 · 못 붙인 수 — 다리 짓기만 깨지면 꾸러미는 실리고 `bridges.error`). 싣다 깨지면 오류고 아무것도 안 바뀐다 — 오류 글이 「실렸는지 모릅니다」 면 실렸을 수 있다(`report_cae` 로 확인). 번들 반입은 같은 이름 줄기를, 후처리 예약(postprocess) 반입은 귀환 매니페스트의 꾸러미를 저절로 |
| `report_cae` | report_id | GET /reports/{id}/cae | 리포트 하나 — 파트 판정(위험한 것부터 · 최악 런 각도) · 하중 경로(충격량 큰 것부터) · 접촉 · 소견 · 응력 집중 · **코어 다리** `bridges`(선 rule · human · 끊긴 사람 선 stale · 이름 바뀐 사람 선 drift.renamed · 후보 · 못 붙인 것 · 셈). 사람 선의 메모(`note`)는 그 메모를 쓴 사람(`note_by`) · 시스템 관리자만 — 리포트 주인도 남의 메모는 `note_hidden`. 선의 해석 쪽 이름은 둘 — `src_label`(지금 보이는 이름) · `confirmed_label`(사람 선을 확정할 때 남긴 부르는 글, 규칙 선은 null). 소견의 규칙 선(`indicates`)은 `matched_from` — 맞은 글(`matched_text`)을 소견의 어느 칸에서 가져왔나(`failure_mode` · 없으면 `title`). 선의 `dst_state` — 코어 끝이 살아 있지 않을 때의 처지(`merged` · `moved` · `gone` · `hidden` · `renamed` · `unknown` — 과제 `task_state` 와 같은 낱말, 살아 있으면 null). 그런 사람 선은 남고, key 만 바뀐 끝은 허브 받기가 새 key 로 옮긴다(그 이름 바뀜을 처음 받기 전에 확정한 선만 — 허브가 옛 key 를 다시 쓴 뒤 그 key 로 확정한 선은 그대로). 안 실었으면 `loaded:false` |
| `find_cae_parts` | min_severity?·max_safety_factor?·project?·kind?·limit?·offset? | GET /cae/parts | 리포트를 건너 파트 판정 — 위험한 순으로 매긴 뒤 자른다. 읽을 수 있는 리포트의 것만 — `{items, total(걸린 전체 수), truncated(이 쪽 뒤에 더 있다), limit, offset}` |
| `find_cae_load_paths` | sort?·min_engage_ratio?·project?·kind?·limit?·offset? | GET /cae/load-paths | 리포트를 건너 하중 경로(파트 쌍) — 충격량 · 맞닿은 비율 … 큰 것부터 — `{items, total, truncated, limit, offset}` |

## 레시피 — 빌드 없이 쌓이는 분석 함수

C++·백엔드에 박아 **빌드·배포**하는 대신, 분석 함수 하나를 격리 샌드박스에서 돌리고 효과가
있으면 등록해 쌓는다. ★규칙 둘 — 새 분석 코드를 쓰기 전에 `recipe_search` 로 먼저 보고,
즉석 분석이 효과를 봤으면 `recipe_propose` 로 올린다.

| 도구 | 인자 | REST | 메모 |
| --- | --- | --- | --- |
| `recipe_search` | q?·kind?·tag?·limit?·offset? | GET /recipes | ★**먼저** 여기. 등록된(볼 수 있는 초안·후보 포함 — 그 판을 올린 사람·레시피 주인·관리자) 레시피를 '쓸모' 순으로 — 한 쪽 `{items, total, truncated, limit, offset}` |
| `recipe_get` | name | GET /recipes/{name} | 판 목록·상태·메타·관문·코드 · 내린 레시피면 `deprecated` · `replaced_by` · `warning` |
| `recipe_run` | name, session_id, report_ids, params?·version?·wait_sec? | POST /recipes/{name}/run | 실데이터로 돌려 **결과까지** 기다린다(샌드박스·플랫폼 잡). 큰 결과는 산출 파일로 · 내린 레시피도 재현용으로 돌고 `deprecated` · `replaced_by` · `warning` 을 싣는다 |
| `recipe_propose` | name, code, meta? | POST /recipes/propose | `run(reports,params)`+`test_*`. 정적 검사→자기 시험→후보. 허용 import 는 stdlib 일부·numpy·scipy·recipe_kit 뿐 |
| `recipe_evaluate` | run_id, useful, note | POST /recipes/runs/{id}/evaluate | useful=true+글(20자↑)이 등록 근거 |
| `recipe_register` | name, version? | POST /recipes/{name}/register | 레시피 주인·관리자만(사용자 결정 12-04 — 남의 레시피에 올린 후보는 주인이) · **사람 승인 없이** 자동 관문(정적 검사 · 자기 시험 · 호환 시험 + 실데이터 성공 ≥1 + 쓸모 평가 ≥1)만 넘으면 모두에게 열린다(사용자 결정 10-26) · 파일 내보내기(커밋·푸시는 사람이) · 잘못 올라간 것은 `recipe_deprecate` |
| `recipe_deprecate` | name, reason, replaced_by? | POST /recipes/{name}/deprecate | 내린다(올린 사람·관리자) — 찾기(`recipe_search`)에서 빠진다. 이름으로 `recipe_get` · `recipe_run` 은 그대로 되고 경고(`warning` · 대신 쓸 `replaced_by`)를 싣는다. 판 기록은 남는다 |

## 바뀐 것 목록 (포털 공통 계약 R1)

게이트웨이가 커서로 묻고 `io.modelcontextprotocol/events` 로 다시 낸다. 사건 이름은 `dynaforge.<대상>.<일>` — session.created(세션) ·
file.uploaded(입력 파일) · job.finished(잡) · report.ingested(리포트) · campaign_run.ingested(캠페인 런이 리포트를 받음) · auto_run.finished
(자동 실행) · recipe_run.finished(레시피 실행). 시각은 있는 칸(만든 때 · 끝난 때 · 받은 때)에서 짓고 새 표는 없다 — 지워진 대상의 사건은
사라지고, 오래 걸린 쓰기가 늦게 커밋되면 이미 지난 커서 뒤로 오지 않을 수 있다(백엔드 `changes/services.py` 머리글).

| 도구 | 인자 | REST | 설명 |
|---|---|---|---|
| `list_changes` | cursor?, since?, kinds?, limit? | GET /changes | 읽을 수 있는 사건을 (시각 · 이름 · id) 오름으로 한 쪽씩(limit 1~500 · 기본 100) — events[{event, at, id, session_id, 요약 칸}] · next_cursor(사건이 없으면 받은 커서) · truncated · held_back_since · held_back. 같은 시각이 여럿이어도 쪽 사이에 겹치거나 빠지지 않는다. 다시 받은 캠페인 런은 같은 (event, id) 가 새 at 으로 다시 온다 — 겹침은 (event, id, at) 으로 거른다. 아직 열린 쓰기가 시작한 때 이후의 사건은 미뤘다가 그 쓰기가 끝나면 낸다(늦은 커밋도 빠지지 않는다 — 미뤘으면 held_back_since · held_back, 커서는 그 시각을 넘지 않는다). 시야는 대상의 읽기와 같다(세션 · 파일 · 잡 · 리포트는 공개 범위 · 리포트 읽기 술어, 캠페인 런은 주인, 자동 실행은 만든 사람, 레시피 실행은 돌린 사람 · 시스템 관리자). 게이트웨이 서비스 계정은 모든 사건을 머리 칸(event · at · id · session_id)만으로 본다 — 요약 칸이 없고 내용은 사용자 신원으로 다시 읽는다. 틀린 커서는 400. 결과는 부를 때마다 바뀐다 — 같은 인자로 불러도 캐시한 응답을 돌려주면 안 된다(must not be cached) |

## 자동 파이프라인 (포털 계약 v1.1 — 서비스 신원이 부른다)

실패는 isError true 와 본문 `{error, detail(, missing)}` JSON, 성공에는 error 칸이 없다. 게이트웨이 서비스 계정(`KOORM_AUTO_SERVICE_EMAILS`)은
auto_* 에서 모든 세션 · 실행을 보고, 그 밖에는 StepForge 에 묶인 세션(linked_cad.project_id 가 있는)의 파일 목록 · 파일 하나 · inspect · 내려받기와
StepForge 에 묶인 앞 세션의 이월 파생(POST /sessions/{id}/derive — 주인 · 보이기는 앞 세션 그대로)과 그 범위의 계보 읽기만 넓어진다(사용자 결정 12-19 · 검토 D2 · D9 — 쓰기는 파생 하나뿐).

| 도구 | 인자 | REST | 설명 |
|---|---|---|---|
| `auto_changes` | since?, limit? | GET /auto/changes | 바뀐 세션(덱)을 쪽 커서로 끝까지 — subject{project · revision(세션 칸 · 비면 null) · refs{dynaforge: 세션 id}} · links.step_forge · inputs(sha256) · ready.deck_ready · ready.final(이월 파생 초안이면 false) · ready.main_deck(다른 입력 덱이 부르지 않는 덱이 딱 하나일 때 그 이름 · 아니면 칸이 없다) · lineage(파생 세션만) · 자동 실행이 만든 실행 세션과 부착 검토에서 옮겨 지은 안(사람이 고르기 전)은 싣지 않는다 |
| `auto_profiles` | — | GET /auto/profiles | 전각도 낙하 profile 둘(Fibonacci 162 · 26) · cost · criteria_source(요청의 campaign_id — 캠페인 기준값) · service_identity(제출 계정 있나) |
| `auto_check` | subject, profile, upstream?, campaign_id? | POST /auto/check | 읽기만 — missing: project_key · revision · input(덱 하나 · *INCLUDE · 실행 세션) · infra(stcx 꺼짐 · 공유 폴더 SH-01 · 02 전) · permission(제출 계정 없음) · campaign(판정 캠페인이 없거나 못 본다) · human_input(이웃이 바뀌었는데 그대로 둔 덱 전용 부품 — 세션 주인이 콘솔에서 쓸 덱을 정한다) |
| `auto_submit` | subject, profile, idem_key, upstream?, campaign_id? | POST /auto/submit | 같은 idem_key 면 같은 run_ref(created false — subject · profile · campaign_id 가 달라도 처음 낸 실행 그대로, 판정 캠페인을 바꾸려면 새 idem_key) · 덱을 제출 계정 소유 실행 세션에 복사 → stcx → 후처리 예약 → sphere 리포트 · stcx 권한 관문(`plat:smarttwin` · `KOORM_STCX_REQUIRE_PLAT`) 밖이다 — 제출 계정(서비스 신원) 명의로 내며 켜져 있어도 막지 않는다(12-03 결정 「자동 파이프라인은 빼고 문서로」) |
| `auto_status` | run_ref | GET /auto/runs/{run_ref}/status | 다섯 낱말(queued · running · done · failed · cancelled) · 부를 때 사슬을 민다 |
| `auto_result` | run_ref | GET /auto/runs/{run_ref}/result | 결과 봉투 — verdict(campaign_id 를 주고 냈으면 그 캠페인 기준값으로 pass · fail · 못 잰 기준이 남으면 unknown, 안 줬으면 unknown) · criteria_source · metrics(기준마다 값 · limit · limit_source · verdict + 최대 응력 · 최대 가속도는 단위계를 알 때만 · 각도 수) · kpis(같은 기준의 계약 꼴 — <축>_part<N> · criterion {op: "<", value} · where · 못 잰 기준은 null + reason) · artifacts 결과 폴더 · report_id |
| `auto_cancel` | run_ref | POST /auto/runs/{run_ref}/cancel | stcx 에 내기 전만 취소 |

## 시스템 / 신원
| 도구 | 인자 | REST | 설명 |
|---|---|---|---|
| `get_guide` | — | GET /me · /sessions · /system/capabilities · /attention + `guide.json` | **앱 입구**(포털 계약 R3) — 지금 사람 · 그룹 · 세션 수(첫 쪽의 mine · shared · 전체 total · capped) · 켜진 기능 · 지금 볼 것 다섯(`attention` — 줄마다 이어서 부를 도구와 인자) + 대표 업무 다섯(목적 · 도구 차례 · 입구 도구 · 확인할 쓰기 — R2). 표의 정본은 `guide.json`(백엔드 `test_mcp_guide.py` 가 도구 이름 · 쓰기 표지를 대조) |
| `whoami` | — | GET /me | 현재 토큰의 사용자 정보(그룹 `department` 포함) |
| `system_status` | — | GET /system/status | 플랫폼 헬스(api/db/worker/gmsh/op수 — `worker` 에 살아 있는지 `alive` · 심장 박동 `last_beat_at` · `beat_age_s` · 까닭 `note`) + `postprocess_versions`(최근 90일 7-1 반입 리포트가 실어 온 후처리 판 — name(tool) · adapter · version · 수 · 마지막 시각) + `observed_images`(같은 기간 매니페스트가 관측한 SIF — post · manifest_node_pre(배포 상태) 칸마다 sha256 · version · 수 · 노드 수 · 마지막 시각). 둘 다 최근 것부터 10줄 — 전체 수 `*_total` · 잘림 `*_truncated` 를 함께 싣는다 |
| `system_capabilities` | — | GET /system/capabilities | 기능 카탈로그 + 웹/MCP 패리티 + 연결 힌트 |

> 표준 워크플로: `create_session` → `upload_*` → `describe_operation` → `run_operation`
> → `get_job` 폴링 → `get_job_outputs`/`download_result`(또는 `save_result_to_path`).

## MCP에서 제외 — 보안상 웹 전용
아래는 **의도적으로 MCP에 없다**(발급된 PAT로만 동작하는 설계):
- 로그인 / 회원가입 / `/auth/config`
- 비밀번호 변경 (`/me/password`)
- **PAT 발급·조회·폐기** (`/me/tokens`) — 토큰은 웹 대시보드에서 발급
- **관리자 사용자 관리** (`/admin/*`)

## 검증
- `mcp_server/smoke.py` — 도구 노출 수 + 전체 op 파이프라인 + 에러 전파를 러닝 스택에 대고
  확인(스택 없으면 자동 skip). 기대 도구 수는 하드코딩하지 않고 `server.py` 의 `@mcp.tool(`
  수에서 뽑는다 — 위 표의 도구 수(현재 150개)와 같아야 한다.
- `mcp_server/figures_smoke.py` · `mcp_server/deckops_smoke.py` — 그림 도구와 **덱을 쓰는 op**(새 op 은 `CASES` 에
  한 줄 더한다)을 살아 있는 스택에서 끝까지 부른다. 게시 바이너리·API·MCP 가 하나라도 낡으면 빨개진다.
- `backend/tests/test_parity.py` — 광고 카운트(`mcp_tools`)와 실제 `@mcp.tool` 수 일치 강제.

## 도구 설명에서 옮긴 이력(2026-11-27 — 포털 공통 계약 C1)

도구 설명(모델이 읽는 글)에는 무엇 · 언제 · 형제 도구 · 돌려주는 꼴 · 한도만 둔다. 결정 번호 · 날짜 · 실측 일화 · 요청 번호를 아래로 옮겼다(원문 그대로).
같은 뜻의 영어 문장(도구 쉰 남짓)은 옮기지 않고 뺐다. 계약 시험 `tests/test_mcp_tools_contract.py` 의 「공통 계약 C1 ~ C8 전수」 절이 다시 들어오지 않게 잰다.

- `get_session`
  - (DF-15 — 라벨 · 연결은 REST PATCH /sessions/{id} 로 둔다)
- `upload_kfile`
  - (2026-10-17 — 예전에는 마스터를 먼저 올리면 meta 가 절점 0 으로 남았다)
- `session_includes`
  - (닫힘을 펼쳐 `*INCLUDE` 없는 한 덱으로 고친다 · 2026-10-17) 의 날짜
- `system_status`
  - 「7-1 반입」(세 곳) — 이제 「외부 잡으로 반입된(external_job_key 가 있는)」
- `mesh_section_figure`
  - 실측으로 61파트 배터리 적층은 z 가 2파트뿐이고 x·y 가 59파트이며, 감긴 덱은 그 반대다.
  - 실제 적층은 가로:최박층이 1:9,375 라 등축으로 그리면 층이 보이지 않는다(1200px 에서 0.081px — 실측).
  - 이 리포는 절점 번호 일치를 요구하므로 겹침 짝맞춤 비용이 0 이다.
- `mesh_surface_figure`
  - 자유면만 그리는 것이 성능 꾀가 아니라 그림의 요지다. 실측 286k 요소 덱에서 전체 면 855,575 중 자유면이 57,098(6.7%) 뿐이고 나머지는 묻혀서 보이지 않는다.
  - 실측 286k 요소 덱이 12.2MB 이고 다운로드 상한은 5MB 다.
- `mesh_stack_diagram`
  - (단면은 축을 잘못 고르면 61파트 중 1개만 만난다)
  - 실측 감긴 덱의 세 파트가 z 범위가 전부 `0~1.0` 으로 세 쌍 모두 겹쳐 그릴 층 순서가 아예 없다.
  - (실제 덱은 `*INCLUDE` 안에 있다)
- `ingest_report`
  - 허브가 모르는 이름이면(거울의 과제와 맞는 데가 없다) 예전처럼 글자 그대로의 판(`<project>@<dev_rev>`)에 잇는다(`eng_meta`).
  - 어느 이름이든 예전처럼 글자 그대로의 판(`<project>@<dev_rev>`)에 `eng_meta` 로 잇는다
- `update_report_meta`
  - 허브가 모르는 이름이면(거울의 과제와 맞는 데가 없다) 예전처럼 글자 그대로의 판(`<project>@<dev_rev>`)으로 간다.
  - 어느 이름이든 예전처럼 글자 그대로의 판으로 간다
- `attach_render`
  - SceneForge 렌더 결과(C-11)를 리포트에 붙인다 — 의 「(C-11)」
- `set_campaign_required_extractions`
  - 들어와 있어야 할 추출(DF-04) — 의 「(DF-04)」
- build_report_bundle · report_bundle · report_bundle_diff
  - 첫 줄의 「(DF-13)」
- 캠페인 분석 · 자리 · 비교 17 도구
  - 첫 줄의 요청 번호 — 「(DF-05)」 part_groups · angle_table · angle_stats, 「(DF-06)」 peak_table, 「(DF-07)」 frame_offset · hotspot_sites, 「(DF-08)」 criteria · part_margin, 「(DF-09)」 sphere_map, 「(DF-10)」 sites · site_table · site_map, 「(DF-11)」 import_part_map · compare_campaigns, 「(DF-12)」 pair_rule · compare_config_pairs, 「(DF-15)」 rename_session_part
  - campaign_angle_table — 방향 벡터(덱 틀 · 요청서 식 d = …) 의 「요청서 식」(식은 남았다)
- `attach_cad`
  - (C-6 가중치 · C-7 glb) — 계약 번호(「가중치 · glb」 는 남았다)
- `list_reports`
  - 심의 좌석이 빈 배열을 부재 증거로 오독한 실사례 있음.
- `report_blocks`
  - (deep 21 · sphere 12 · impact 27 가 실측값이다)
- `report_behavior_clusters`
  - (실측으로 4 선언/1 사용인 리포트가 있다)
- `report_summary`
  - 후처리 예약(7-1)으로 들어온 리포트면 — 의 「(7-1)」
- `find_reports`
  - config_generation(내 캠페인에서 그 설정 세대의 런에 묶인 리포트 — DF-02) 의 「DF-02」
  - ★0 건이어도 빈 봉투를 준다(KR-08) 의 「(KR-08)」
- `report_geometry`
  - — 실측으로 유일한 impact 샘플은 25/25 가 합성이고 `zmin`/`zmax` 도 전부 null 이다.
- `report_angle_stats`
  - 현재 낙하/충격 리포트는 peak_stress/peak_strain/peak_g/peak_disp. 소성 스트레인 등은 상류 리포트가 넣어야 잡힌다
- `report_revision`
  - (저절로 옮기지 않는다 — 사용자 결정) 의 「사용자 결정」
- `recipe_register`
  - (사용자 결정 10-26 「LLM 자동 + 자동 관문」)
