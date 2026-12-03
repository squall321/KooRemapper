# DynaForge 미완료 기능 전부 완성 — 맥락 노트

## 1. 전수 목록 요지(12-03 조사 에이전트 · 원문은 세션 기록)
- 바깥에 묶인 것(짓지 않는다 — 기다린다): KR-19(운영 첫 stcx 제출 · KooSlurm 1f6ff863 설치) · KR-12(DP-13 답) · 7-1 첫 실제 낙하 잡(icn401 ·
  비밀 셋) · 자동 파이프라인 운영 스위치 · SP 실제 허브 받기(주소 · core:read 토큰) · DF 캠페인 실물 표본 · LS-DYNA 라이선스(10-16 만료) ·
  Q13 마스크(StepForge TIM) · 계산노드 VM · S1 사슬(libhdf5 운영 이미지) · Post v51/v52 설치 · KR-21/22 · 콘솔 소속 머리(포털) · 사용자가 전할 답신.
- 낡은 것 — 리포트 도구 묶기(12-02 결정) · SmartTwinMCP 결과 내려받기 요청 · map-state · dev_revision 허브 내보내기 · recipes_publish ·
  id_bands · stcx I-3 · 일정 없는 로드맵 둘(k-enrichment v2 · cclip v2) · 9-26 덱 계약 28 항(남은 것은 B6 · B7 · D18).

## 2. 사용자 결정(12-03 — 고른 선택지의 설명 문장이 규격이다)
- B2 「total · truncated + offset」 — 백엔드가 total · truncated 를 돌려주고 MCP 에 offset 인자를 단다. 응답 꼴이 바뀌므로 포털에 알린다.
  α(server.py) 합친 뒤 짓는다.
- B7 「JWT 만 끊는다」 — 사용자별 token_version 을 두고 비밀번호를 바꾸면 올린다. 발급해 둔 PAT(kr_ 토큰)는 그대로.
- B14 「R-09 와 같게」 — 허브 거울이 있으면 이름을 과제로 풀고 못 풀면 거절한다. 허브 없는 박스는 지금처럼 그대로 받는다.
- D17 「리더 전체 확장」 — 공용 리더가 SOLID_ORTHO · *_DOF · SHELL_COMPOSITE · TSHELL_BETA · SOLID_H20 을 온전히 읽고 쓴다. 모든 op 에
  닿는 큰 일(L) — 회귀 범위가 넓다.
- D1 「INFO 이상으로 고침」 — 백엔드를 설명에 맞춰 INFO · WARNING · CRITICAL 을 모두 걸러낸다.
- D2 「돌되 경고를 싣는다」 — recipe_get · recipe_run 은 그대로 돌고 응답에 deprecated 표지와 대신 쓸 레시피(있으면)를 싣는다.
- D12 「경고 한 줄」 — rc 는 그대로 두고 「모르는 키 X (비슷한 키: Y)」 를 찍는다. section-yaml 가지가 합쳐진 뒤 짓는다.
- D3 「캠페인 기준으로 판정」 — 자동 요청에 campaign_id 를 선택 칸으로 받아 그 캠페인의 기준으로 pass/fail 을 내고 criteria_source 에
  캠페인을 적는다. 없으면 unknown(11-27 「기준 없이 수치만」 을 이 경우에만 넘어선다).
- D13 「방향에 맞는 면만 돌출」 — 바깥 법선이 offset_direction 과 같은 쪽인 면만 골라 돌출한다. 골라진 면이 없으면 rc 1.
- D15 「떼고 경고로 받는다」 — 다른 JSON 입력과 같은 꼴. StepForge 가 보는 rc 가 1 → 0(경고)으로 바뀌므로 그쪽에 알린다.
- D16 「둘 다 고침」 — ① tetremesh 는 *NODE_SCALAR 를 그대로 옮긴다 ② squeeze 대상에 솔리드가 없으면 rc 1 「squeeze 는 솔리드만」.
- D18 「플래그로만 켜기」 — 새 플래그를 주면 덱 · dynain · iga 를 하나도 쓰지 않고 매달린 목록은 콘솔로 낸다. 기본 동작은 오늘과 같다.
- D9 「64 MB」 — 꾸러미 길의 풀기 한도. 넘으면 413.
- D10 「권하는 묶음대로」 — ① 합친 과제는 합친 곳으로 따라가고 지운 · 받은 적 없는 과제는 후보로(자동으로 잇지 않음) ② key 만 바뀌면 사람
  다리 끝도 따라가고 지워지거나 합쳐지면 다리에 「끝이 바뀌었다」 표지 ③ 7-1 「실렸는지 모른다」 를 다섯째 상태로 ④ src_label 을 칸 둘로
  (src_label 은 그대로 · 새 칸 하나) ⑤ 짧은 오류 꼴은 코드 · 뜻만, 드라이버 값은 긴 꼴에. 새 칸 이름은 짓기 전에 따로 확인받는다.
- D11 「사본 + 관계 맞춤」 — 가져오기용 사본(밑줄 칸 빼기)을 같이 내고 revision_of · supersedes 정의를 StepForge 와 바이트 같게(그쪽과 합의).
- D14 「42 곳 모두 쓴다」 — 자리마다 변이를 죽이는 사례를 더한다.
- D20 「읽어서 싣는다」 — 반입 때 provenance.json 을 읽어 리포트에 두고 find_reports 줄에 이미지 이름 · sha 를 더한다. 없으면 빈 칸.
- D22 「있으면 건너뛴다」 — job_status 응답에 상태 · Slurm id 가 있으면 두 번째 부름을 건너뛰고 없으면 지금처럼 두 번.
- D7 「세션 파일 id 도 받기」 — attach_cad · attach_render 가 경로 대신 먼저 올린 세션 파일의 id 도 받는다. 경로 인자는 그대로.
- D8 「소유자만」 — 쓰기는 소유자만(12-01 공유 꼴과 같다). 포털은 소유자 대신 붙인다(위임 신원).
- D5 「사용자 위임 토큰」 — 7-1 과 같은 KooSlurm 위임 창구로 사용자별 토큰을 받아 올린다. 지어 두고 스위치는 꺼 둔다(SSO 를 켤 때 함께).
- D6 「지어 두고 스위치 끔」 — plat 서명 헤더로 온 stcx 제출을 막는 검사를 넣되 기본은 끈다. 게이트웨이가 헤더를 보내면 운영이 켠다.
- D19 「AIDH 에 칸 제안」 — 핫스팟 검색 칸 제안서를 써서 AIDataHub 에 보낸다(그쪽 개발 필요).
- D21 「영향 목록을 뽑아 보낸다」 — 잡 기록에서 b8eb309 전 판으로 주응력을 쓴 결과를 찾아 요청자(포털 71)에게 보낸다. 다시 돌릴지는 그쪽.
- D4 「카드 없이」(12-03 앞서) — 71 에 알림.

## 3. 사용자 결정 둘째 묶음(12-03 — 갈래 보고에서 나온 것)
- R1 늦은 커밋 「열린 트랜잭션으로 막기」 — 지금 열린 쓰기 트랜잭션 중 가장 오래된 시작 시각 이후의 사건은 아직 내지 않는다. 빠짐이 없고 새
  표도 필요 없다. 오래 열린 트랜잭션이 있으면 그동안 목록이 멈춘다.
- R1 신원 「서비스 계정은 전부, 머리만」 — 서비스 계정에는 모든 사건을 내되 종류 · 시각 · id · 세션 id 만 싣고 이름 같은 요약 칸은 뺀다.
  내용은 그 사용자 신원으로 다시 읽어야 보인다.
- 세션 주인 이메일 「그대로 이메일」 — 같은 그룹이라 누구인지 알아야 한다(12-01 공유 꼴 그대로). owner.email · imported_from.owner 는
  F-09 가림 밖이다.
- YAML 주석 「공통 규칙을 고친다」 — 따옴표 안의 '' · \" 를 이스케이프로 알아보고 그 안의 ' #' 은 주석으로 보지 않는다. 모든 op 에 닿는다 —
  D12(모르는 키 경고)와 같이 짓는다.

## 4. 사용자 결정 셋째 묶음 · 이름(12-03 — 검토에서 나온 것)
- B13 「고장 종류 칸까지 넣어 0.6」 — 소견(cae_finding)에 고장 종류 칸을 더해 설명(셸 층 극값)과 함께 한 판으로 낸다. 생산 쪽에 판 내용을
  알린다. 코어 다리 규칙 선도 이 칸을 읽는다. 칸 이름 `failure_mode`(확인).
- 다리 메모 「쓴 사람 · 관리자만」 — 개정 메모와 같은 규칙. 다른 사람에게는 note_hidden 표지만. 메모를 쓴 사람을 따로 적는다 — 칸 이름
  `note_by`(확인, 개정 메모도 같은 칸 — β 검토 결함: decided_by 로 가리면 남의 메모가 보였다).
- subtract_existing 빈 세트 「그 쌍은 건너뛴다」 — 한쪽이라도 비면 세트 · 접촉을 쓰지 않고 「다 묶여 있어 건너뛴다」 한 줄. 두 op 모두.
- battery 안 쓰는 카드 「둘 다 뺀다」 — SECID 50 · no_impactor dent/side 의 변위 곡선 9901.
- D10 이름 — ④ lines[] 의 새 칸 `confirmed_label`(확정 때 남긴 이름 · 규칙 선은 null) ③ 7-1 원장의 다섯째 상태 `unknown`.
- 이름 둘 — D18 플래그 `--strict-no-write`(YAML `strict_no_write: true`) · D10 ② 사람 다리 끝 표지 `dst_state`(merged · gone · moved — 과제
  task_state 와 같은 낱말).

## 5. 사용자 결정 넷째 · 다섯째 묶음(12-03 — 둘째 검토 · δ1 · β 보고에서)
- B17 「Kirchhoff 판 이론대로」 — 요소 중심의 z 를 그 자리 판 두께의 중면에서 잰다(위 + · 아래 −, 중면 0 · 두께 방향 선형). 셸은 위 ·
  아래 면에 ±t/2 를 주고 받는다. 산출 응력이 바뀌므로 옛 결과와 다르다.
- 유휴 트랜잭션 「30분 한도」 — 앱(API · 워커) 연결에만 idle_in_transaction_session_timeout 30분.
- 이름 `matched_from`(indicates 규칙 선이 소견의 어느 칸 — failure_mode · title — 으로 맞았나).
- D12 가 드러낸 무시된 키 「모두 읽게 고친다」 — bend · formstrain · refine · elform 단독 target_pids · battery swelling.enabled ·
  wound 아래 layer_gap_frac · formstrain · bend 단독 dynain_embed.
- 섞인 파트 squeeze 「솔리드만 쓰고 경고」 — 솔리드 요소에만 초기 응력, 「셸 n 개는 뛰었다」 한 줄. 예제 assemble_tshell_test.yaml 은
  솔리드 파트를 쓰도록 고친다.
- 옛 메모(쓴 사람 기록 없음) 「관리자만」.
- dst_state 낱말 · moved 별칭은 후보만 · 다리도 key 바뀐 별칭 끝을 따라감 — 「이대로」.
- D13 ±normal 닫힌 솔리드 「rc 1 로 거절」 — 축 방향을 주거나 use_local_normals 를 켜라.
- D18 곁 파일 「이번 실행이 쓴 것은 지운다」 — 실행 전에 있던 파일은 건드리지 않고 목록을 콘솔에.
- D11 — StepForge 가 두 블록을 문구 · 라벨까지 그대로 받음(12-03 그쪽 사용자 「맞춤 — 이번 착지에」). 지문(키 정렬 · 압축 ·
  ensure_ascii=False sha256) revision_of `96fae15f…e0e7ca` · supersedes `23007428…e0dfb` — 두 앱이 회귀에 같은 값으로 묶는다.

## 6. 사용자 결정 여섯째 묶음(12-03 — δ2 · 셋째 검토에서)
- 어휘 0.6 severity 도움말 「200자 안으로」(61643808 · 지문 2a7f61f3) · dev_revision.status 는 SP 예약 키 — 「keep_reserved 길로」. StepForge 는
  export=hub 의 hub_import 가 칸 이름을 바꿔(cad_revision_status) 보통 가져오기 — 허브 관리자에게 앱마다 다른 절차 한 줄씩.
- warpage 기본(von Kármán) 굽힘 부호 「Kirchhoff 부호로 맞춘다」 · 휨 격자 가장자리 곡률 「한쪽 차분으로 채운다」 · 한 층 솔리드 「적분점마다
  쓴다」(ELFORM 2 · 3 은 NINT 8, ELFORM 1 은 경고) · 다층 offset ±normal 「첫 층 방향을 물려받는다」.
- 남은 무시된 키 「모두 읽게」(convert target_pids · 다른 단독 op dynain_embed · 블록 목록 target_pids) · warpage 셸 두께 「요소 두께도 읽는다」
  (*ELEMENT_SHELL_THICKNESS 먼저, 없으면 섹션 T1, 둘 다 없으면 rc 1) · squeeze 섞인 파트 절점 「지금대로 파트 전부」 · swelling.enabled 「이대로」.
- 합친 과제의 별칭 「이미 이어진 것은 옮기지 않는다」 — 별칭이 합친 곳을 따라가는 것은 새로 풀 때만. 이미 판에 이어진 리포트는 자동 잇기가
  옮기지 않고 관리자가 「합친 과제 옮기기」 로 옮긴다(10-30 그대로).
- D6 관문 「자동 파이프라인은 빼고 문서로」 — auto_submit(서비스 신원)은 관문 밖, 스위치 · 도구 설명에 적는다.
