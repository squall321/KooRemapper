# 해석 어휘(cae_*) 채택 · 캠페인 수준 적재 · 질의 (2026-10-31)

후처리(KooD3plotReader)가 리포트 곁에 내는 온톨로지 꾸러미(`dynaforge.onto_package`)를 DynaForge 가 받아 싣고 묻게 한다.
상대 문서 — KooD3plotReader `docs/ontology_2026-10/package-contract.md`(계약 초안 2) · 정본 어휘의 출처 그쪽 `e6cce7f`.
우리 검토 답신 `docs/requests/kood3plotreader-ontology-review-2026-10-31.md`(`7e8252d`).

## 사용자 결정 (10-31)
- KooD3plotReader 세션에서 「넷 다 권장안」 — DynaForge 가 채택 · 적재 · 질의를 맡는다. 어휘 정본은 DynaForge `platform/core/ontology/dynaforge-cae.json`.
  적재는 **(가) 캠페인 수준만 행으로**. KooD3plotReader 는 push · SIF 배포.
- 이 세션에서 다시 확인(10-31 「지금 짓는다」).

## 무엇을
### 어휘
- 정본 `platform/core/ontology/dynaforge-cae.json` — 그쪽 판 0.3 **바이트 그대로**(sha256 `72ff9b49…`). 다른 바이트로 시작하면 배포된 생산 쪽 꾸러미가 처음부터 거절된다.
- **받아들인 판의 목록** — 꾸러미 머리의 `vocabulary.sha256` 이 목록 안이면 받고, **그 판의 어휘로** 검증한다. 정본을 올릴 때는 옛 바이트를
  `platform/core/ontology/history/` 로 옮겨 목록에 남긴다(아직 옛 판을 싣는 배포판 · 늦게 바뀌는 노드 SIF 를 막지 않게 — 그쪽 10-31 권고).
### 적재 (가)
- 행으로 — `cae_campaign` · `cae_part` · `cae_contact` · `cae_load_path` · `cae_finding` · `cae_hotspot`. 선은 꾸러미의 다대다(`contact_side` ·
  `path_between` · `finding_about`)와 우리가 긋는 `campaign_report`(→ `impact_report`).
- 행으로 하지 않는 것 — `cae_run` · `cae_part_response`(정본은 `impact_cases` — `case_key` 가 같다) · `cae_load_transfer`(꾸러미 파일). 꾸러미 파일은
  리포트의 세션 파일로 둔다.
- 키는 `<리포트 id>/<꾸러미 키>`, 참조 값도 같다. 행 · 선에 `report_id`(FK → `impact_reports` ON DELETE CASCADE) — 리포트를 지우면 함께 사라진다.
  다시 실으면 그 리포트의 행을 통째로 바꾼다(정본은 리포트이고 꾸러미는 거기서 다시 만든다).
- 짝 — 머리 `source.html.sha256` 이 리포트 원본 HTML 의 지문과 같아야 한다. 종류(sphere · impact · deep)가 맞아야 한다. 꾸러미의 런 키가 리포트의
  `case_key` 와 맞는지 본다(하나도 안 맞으면 거절, 일부면 경고).
- 들어오는 길 — REST `POST /reports/{id}/cae`(꾸러미 JSON) · MCP `attach_cae_package(report_id, path)` · 번들 반입이 같은 이름 줄기의 꾸러미를 저절로.
  후처리 예약(7-1) 반입은 귀환 매니페스트의 `reports[].ontology`(KooSlurm `b6a3d75c`)를 받아 저절로 싣는다 — 실패는 경고, 잡은 성공.
### 질의
- 리포트 하나 — `GET /reports/{id}/cae`(캠페인 · 파트 판정 · 하중 경로 · 소견 · 경고). 리포트 가시성 그대로.
- 리포트를 건너 — `GET /cae/parts`(판정 · 안전율로) · `GET /cae/load-paths`(충격량 · 맞닿은 비율 순). **읽을 수 있는 리포트의 것만**(`_readable_scope`, 관리자는 전사).
- MCP — `attach_cae_package` · `report_cae` · `find_cae_parts` · `find_cae_load_paths`.
- ★리포트에서 나온 행은 리포트 가시성을 따른다 — 전사 공개인 일반 보기(`/ontology/types` · `/ontology/objects`)에는 `cae_*` 를 내지 않는다.
- 화면 — 리포트 상세에 「해석 온톨로지」(파트 판정 · 하중 경로 상위 · 경고).

## 하지 않는 것
- 런 단위 행(사용자 결정 (가)) · `cae_*` 를 허브로 내보내기.

## 체크리스트
- [x] 정본 어휘 0.3 바이트 그대로 · 받아들인 판 목록 · 꾸러미 검사(순수 함수) + 시험 (`0e9c9da`)
- [x] 마이그레이션 0020 — `onto_objects.report_id` · `onto_relations.report_id`(FK CASCADE · 색인) · `impact_reports.ontology` (`220df28`)
- [x] 적재 서비스 · REST 붙이기 · 번들 반입 연결 + 시험(실물 표본 v14 · impA · deep) (`220df28`)
- [x] 질의 REST · MCP 넷 · 일반 보기에서 `cae_*` 빼기 + 시험 · 문서 쓸기(TOOLS · 개수 · 패리티) (`220df28` · `4ada7ba`)
- [x] 화면 — 리포트 상세 「해석 온톨로지」 — 실물 v14 를 화면에서 붙여 확인(없음 · 남의 꾸러미 거절 · 실림 23/21 · 멱등 · 종류 다름 거절 뒤 그대로)
- [x] 백엔드 전체(813) · 스모크(MCP 89 · 리포트 54/54) · 화면 확인 · dev 반영 · 커밋 · Drive 게시(`dist-20261031-214338Z`) · KooSlurm 매니페스트 요청 · KooD3plotReader 알림 (`eea5098` · `4646a82`)
- [x] 7-1 길 받는 쪽(`postprocess_return` — 반입을 굳힌 뒤 꾸러미 받아 싣기, 실패는 경고 · 원장 `external_ref.ontology.state`) + 시험 여섯
- [x] Post v47(`f8f0e22`, 0.5 를 내는 배포판) 받기 확인 — 받는 쪽 무변경 · 실측 셋(아래 11-07) · cae00 점검 §5-1 (`bc3a9ab`)
- [x] 다음 어휘 판 0.6 — 셸 · 두꺼운 셸 응력 칸의 뜻(아래 11-07, 생산 쪽 동의 · `ddb4d125`) + 소견 고장 종류 `failure_mode`(아래 12-03 —
  가지 `fix-small-1203`, main 에 오르면 생산 쪽에 판을 알린다)

## 결정 기록
- (10-31) 위 사용자 결정.
- (10-31) 받아들인 판 목록을 둔다 — 정본 하나와만 견주면 정본을 올리는 순간 옛 판을 싣는 배포판의 꾸러미가 모두 막힌다(그쪽 권고). 판마다 그 판 어휘로 검증.
- (10-31) 리포트 행은 `report_id` FK CASCADE 로 묶는다 — 키 접두 LIKE 로 지우면 색인을 못 타고, 가시성도 리포트와 이어야 한다.
- (10-31) 다시 실으면 그 리포트 행을 통째로 바꾼다 — 그쪽 계약 초안은 「삭제 표시」 를 권했지만 행의 정본이 리포트라 남길 것이 없다.
- (10-31) 리포트 쪽 길 이름은 `/reports/{id}/cae` — `/ontology` 가 든 길은 과제 · 개정 스위치(허브 설정)에 묶이는데 해석 어휘는 허브와 무관하게 돈다.
- (10-31) 일반 보기에서 `cae_*` 를 뺀다 — 일반 보기는 로그인한 누구나 읽는데 리포트는 소유 · 소속으로 갈린다(리포트 수치가 새어 나간다).
- (10-31) **7-1 길에서는 꾸러미가 생기지 않는다**(소스로 봄) — pyKooCAE 셸이 `koo_sphere_report -o <출력>/sphere_report.html` 을 바로 부르고,
  생산 쪽 꾸러미 단계는 `post_analyze.sh` 의 Step O(`<TEST_DIR>/report*.json` · `impact_report.json`)뿐이다. 그래서 KooSlurm 매니페스트 칸만으로는
  모자라다 — KooSlurm 에 칸(`kooslurm-ontology-manifest-request-2026-10-31.md`), KooD3plotReader 에 (A) 도구가 스스로 / (B) 셸이 부른다
  (`kood3plotreader-ontology-adopted-2026-10-31.md`, 우리 의견 (A))를 물었다. 받는 쪽(`postprocess_return`)은 모양이 정해진 뒤 짓는다.
- (10-31) 답 둘 — KooSlurm 이 제안 모양 그대로 넣었다(`b6a3d75c` — 리포트 항목 안 `ontology`, ok · version 그대로, 소스로 확인).
  KooD3plotReader 는 (A) — 리포트 도구가 JSON · HTML 뒤에 공용 함수로 `-o` HTML 곁에 꾸러미를 쓴다(실패해도 예외 없음). pyKooCAE 는 손댈 것이 없다.
  그래서 받는 쪽을 지었다 — 반입 · 잡 성공을 **먼저 커밋한 뒤** 싣는다(`attach_ontology` 는 실패하면 세션을 되감는다). 칸 없음(`no_field`) ·
  꾸러미 없음(`absent`)은 정상이라 경고하지 않고 원장에만 갈라 적는다 — 생산 쪽 이미지가 깔리기 전에는 모든 잡이 그렇다.
- (10-31) **정본 0.4** — 생산 쪽이 보낸 정의대로 `cae_run.properties` 끝에 `flow_scalars_only`(bool) 하나. 0.3 바이트는
  `history/dynaforge-cae-0.3.json` 으로 옮겨 받아들인 판에 남겼다(생산 쪽 배포판은 0.3 을 싣는다). 0.4 sha256 `59b4e70b3d30…`.
  꼴은 생산 쪽 규칙 그대로(`json.dumps(indent=2, ensure_ascii=False)` + 줄바꿈) — 그쪽이 바이트를 옮긴다. `cae_run` 은 행으로 싣지 않으므로
  적재 · 질의는 바뀌지 않는다(검사만 판마다).
- (11-07) **정본 0.5** — KooD3plotReader `f218f49` 요청(핫스팟 소성 기준). 사용자 결정 「기준별 값 칸을 따로 둔다」 — `cae_hotspot.criterion` 에
  `plastic_strain` · `plastic_work`, 값 칸 `plastic_strain_mean/max`(무차원) · `plastic_work_mean/max`(mJ/mm³). `stress_*` 는 응력 기준에만.
  0.4 바이트는 `history/dynaforge-cae-0.4.json`(생산 쪽 `eccde7f` 배포판) — 0.3 · 0.4 · 0.5 를 모두 받는다(12-03 부터 0.6 까지 넷 —
  아래 12-03). sha256 `c42d02b3…`.
- (11-07) **Post v47 `f8f0e22`** — 0.5 를 내는 첫 배포판. 받는 쪽은 바꿀 것이 없었다(어휘가 응력 칸을 솔리드로 묶지 않는다). 실측(검사는 구운 api.sif
  안) — v14 sphere 꾸러미 행 94 · 선 115 · 런 20/20 · 경고 0, 캠페인 폴더를 안 묶으면 행 89 · 선 64 와 머리 경고(`07d3e96`)가 검사 결과로 넘어와
  `report.ontology.warnings` → 리포트 화면에 노란 줄(7-1 자동 반입도 같은 자리), 셸 파우치 deep 꾸러미 행 144 · 선 1 · 런 1/1 · 경고 0 · 핫스팟 79
  (von_mises 56 · plastic_strain 23 — 소성 핫스팟은 소성 칸만).
- (11-07) **다음 어휘 판에 넣을 것** — 셸 · 두꺼운 셸 파트의 응력 값은 적분점 층 극값이다(σvm · σ1 · εp 는 층 최대, σ3 는 층 최소). 그 뜻을
  `cae_part_response` 의 `peak_von_mises` · `peak_max_principal` · `min_principal` · `peak_plastic_strain` 설명과 `cae_part` 의 `worst_*` 포락 설명에 넣는다.
  설명만 바꿔도 지문이 바뀌어 판이 오르므로 따로 올리지 않고 다음 판에 같이 넣는다(생산 쪽 동의 — 그쪽 문서에도 그 판 항목으로 적힌다).
- (12-03) **정본 0.6** — 사용자 결정 「고장 종류 칸까지 넣어 0.6」(위 11-07 의 설명만 바뀐 판을 따로 올리지 않고 진짜 판에 묶는다는
  생산 쪽 합의를 따른다). 0.5 에서 바뀐 것은 셋이다 — ① 셸 · 두꺼운 셸 응력 칸 여덟의 설명 끝(11-07) ② `cae_part.severity` 의 설명을 SP
  가져오기 상한(도움말 200자) 안으로 줄였다(211 → 184자 · 규칙 그대로 — `61643808`, 사용자 결정 12-03) ③ `cae_finding` 끝에 선택 칸
  `failure_mode`(고장 종류 — `text`, 모양 규칙 `pattern` `^\S(?:[^\r\n]{0,118}\S)?$` = 한 줄 · 앞뒤 공백 없이 1 ~ 120자, 설명은 「코어
  고장모드의 이름이나 별칭 · 닫힌 목록이 아니다 — 받는 쪽이 코어 다리(indicates)로 풀고 안 풀리면 후보」). 0.6 sha256 `2a7f61f3…4335`. 0.5
  바이트는 `history/dynaforge-cae-0.5.json` 그대로(생산 쪽 v47 ~ 배포판) — 0.3 · 0.4 · 0.5 · 0.6 을 받는다.
  받는 쪽 — 꾸러미 검사(`onto_package._check_value`)가 어휘 칸의 `pattern` 을 글 전체로 본다(`fullmatch` — 끝 줄바꿈도 거절. 0.3 ~ 0.5 에는
  `pattern` 칸이 없어 그대로다). (12-03 검토 rv_beta2) 규칙 글의 `[^\r\n]` 은 \r · \n 만 막아 VT · FF · FS · GS · RS · NEL · U+2028 · U+2029 와
  NUL · 짝 없는 대리 문자가 지나갔다(뒤의 둘은 쓰기에서 500). 규칙 글은 고치지 않고(0.6 지문 `2a7f61f3…4335` 그대로 — 그 글은 SP 가져오기 ·
  생산 쪽 검사기가 저마다의 정규식으로 읽고, 짝 없는 대리 문자는 정규식으로 옮겨 적을 꼴이 없다) 검사가 막는다 — 모양 규칙이 있는 칸은
  `str.splitlines` 의 줄 경계 전부를 한 줄 밖으로 보고(지금 받아들인 판의 규칙은 모두 한 줄 규칙 — 시험이 본다), 꾸러미 어디든(칸 값 · 이름 ·
  key · 선 속성 · 만든 쪽 · 짝 HTML · 단위 · 경고) NUL · 짝 없는 대리 문자가 있으면 다른 검사를 다 지난 뒤 통째로 422 다(`_unstorable`).
  코어 다리 `indicates` 는 소견의 고장 종류를 제목보다 먼저 부르는 글로 쓴다 — 없으면 제목, 있는데 안
  맞으면 제목으로 다시 견주지 않고 그 글로 후보 · 못 붙임이다. 사람 선의 `src_label` 도 그 글이라 제목으로 확정한 소견에 고장 종류가 새로
  실리면 renamed 로 센다. `dynaforge-core.json` 의 `indicates` 설명 · `src_label` 이름 · 도움말을 고쳤다(StepForge 정의에는 `indicates` 가
  없다 — 공유 블록 `maps_to` 는 그대로).
  **생산 쪽(KooD3plotReader) 계약** — ① 정본 바이트를 `python/koo_deep_report/koo_deep_report/ontology/dynaforge-cae.json` 으로 그대로 옮기고
  꾸러미 머리 `vocabulary` 를 `{version: "0.6", sha256: "2a7f61f3…4335"}`(전문은 `onto_package.ACCEPTED`)로 낸다(설명만 바뀐 `severity` 도
  바이트째 따라온다). ② 소견마다 고장 종류를
  알면 `objects[].properties.failure_mode` 에 코어 고장모드(failure_mode)의 이름이나 별칭(예 `crack` · `delamination`)을 한 줄로 싣는다 —
  모르면 **칸을 뺀다**(빈 글 · null · 앞뒤 공백 · 줄바꿈(\r · \n 말고도 `str.splitlines` 가 나누는 글자 전부) · 121자 이상은 꾸러미째 거절된다
  — 어느 칸이든 NUL · 짝 없는 대리 문자도). ③ 다른 칸 · 관계는 0.5 그대로다. 0.5 지문을 단
  꾸러미가 `failure_mode` 를 실으면 「어휘에 없는 칸」 으로 거절된다 — 판과 칸을 함께 올린다. 어휘에 처음 든 `pattern` 칸을 그쪽 검사기가
  모르면 받아들이게 한다(SP 속성 칸의 이름이다).
  규칙 선이 부르는 글을 어느 칸(`failure_mode` · `title`)에서 가져왔는지는 선의 `matched_from` 에 적는다(이름은 사용자 확인 12-03) —
  부르는 칸이 여럿인 소견 선(`indicates`)에만 있고, 우리만 쓰는 정의라 `indicates` 의 칸 목록에 `matched_by` 처럼 적었다(공유 블록
  `maps_to` · 칸이 하나인 `follows_method` 에는 없다). 사람 선으로 올리면 맞은 칸 · 글과 함께 걷는다. 보기 `GET /reports/{id}/cae` 의 선 ·
  MCP `report_cae` 설명 · TOOLS.md.
