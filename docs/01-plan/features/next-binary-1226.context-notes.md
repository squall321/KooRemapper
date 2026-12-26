# 다음 판 — 정한 것과 까닭 (2026-12-26)

## 합치며 정한 것

- **차례** — 플랫폼 → 재질 → 접촉 → codex → 리더 → 요소 → 내보내기. 리더를 요소보다 먼저 합쳐, 뒤의 묶음이 카드를 스스로 가르던 자리를 공용 읽기로 바꾸며 합쳤다.
- **카드 읽기는 한 곳에서** — 쉼표 줄 판정 `cards::commaCard`, 실수 `cards::realText`, 파트 카드 `part_cards::parts` · `layeredParts`, 재질의 E · nu `mergemat::elasticCard`, 섹션 묶음의 줄 수 `sectionSetRows`.
  합친 뒤 새 코드가 `find(',')` · `std::stod` 로 카드를 따로 읽는 자리가 늘지 않았는지 합칠 때마다 견준다.
- **`optionPartMids` 를 지웠다** — 요소 묶음이 지은 함수인데, 재질 묶음의 `part_cards::parts` 가 같은 일을 더 넓게 한다. 단독 `extract-surface` 의 두 자리를 그리로 옮겼다.
- **설명서의 「나눠 쓰는 섹션의 사본」 문단** — 두 묶음이 다르게 고쳤다. 쉼표 섹션도 사본을 짓게 되었으므로([94]) 요소 쪽 글을 남기고 거짓이 된 첫 문장을 뺐다.
- **`database` 의 경고** — 한 묶음은 인클루드의 `*DATABASE_*` 도 있는 카드로 세게 했고, 다른 묶음은 「주 덱의 카드만 본다」 고 말하게 했다. 앞의 것이 맞으므로 따라가지 못한 인클루드만 말하게
  했다. 전체 회귀가 이 어긋남을 잡았다.
- **시험의 기대값 둘을 바꿨다** — `test_deck_compare` 의 「info 는 3 개로 센다」([80] 으로 `info` 와 덱 비교가 같은 수를 센다)와 `test_element_part_references` 의 목록(codex 가 가져온 이월 조각은 혼자서는 참조가 비는 덱이다).
- **단위 시험의 임시 폴더** — 시험들이 `/tmp` 에 같은 이름의 파일을 써서, 나란히 돌리면 서로의 파일을 지워 거짓으로 빨갰다. 프로세스마다 제 폴더를 쓴다. 넷을 한꺼번에 돌려 확인했다.

## 산출이 바뀌는 덱

보통 덱의 산출은 바이트까지 같다. 바뀌는 것은 아래의 경우뿐이고, 카탈로그 오퍼레이션 68 가지의 예제를 게시 판과 견줘 확인한다.

| 무엇 | 언제 |
|---|---|
| 배터리 하중 곡선의 끝점 | dent · side · bare. 끝 시각 뒤에 하중이 0 이 되지 않는다 |
| 부푸는 배터리의 온도 하중 | 하중을 거는 절점 세트가 생긴다. 부풀지 않는 강체 절점을 뺀다 |
| `pouch_expand_ratio` · `merge_cc` | 그 값을 준 덱 |
| 접촉 찾기(`assemble` 의 `detect`) | `include` 를 쓰거나, slave · master 와 `exclude` 를 함께 적거나, 이미 있는 접촉이 세트로 걸린 덱 |
| 새 곡선 번호 | 곡선 번호를 매개변수로 적었거나 `*DEFINE_TABLE_MATRIX` 가 있는 덱 |
| `*DATABASE_*` | 앞 단계나 인클루드에 이미 있던 덱. 한 벌만 남는다 |
| `matswap` · `matdb` | 옵션이 붙은 파트 · 층 파트 · 인클루드의 파트가 같은 섹션이나 재질을 쓰는 덱. `matdb` 는 남던 주석 줄이 없어진다 |
| `formstrain` | 옵션이 붙은 `*PART` 의 셸. 응력 카드가 새로 생긴다 |
| `wrap` · `indent` | 대상에 셸 · 두께 셸이 있을 때 |
| 요소식 바꾸기(`elform` · `quad8` · `hex20` · `tria6`) | 요소의 꼴과 맞지 않는 요소식을 준 파트가 그대로 남는다. 변환 옵션이 붙은 파트의 사슬은 나눠 돌린 것과 같아진다 |
| `refine` 1:2 | 2차 요소인 이웃과 모서리를 나눠 쓰는 파트. 절점이 줄고 번호가 당겨진다 |
| 윗면 · 아랫면 고르기 | 기울었거나, 사면체거나, 능선 · 빗면이 있는 판 |
| 카드의 드문 표기 | `2.1+5` 처럼 지수 글자를 뺀 실수, 빈칸이 든 `*NODE` 줄, 카드 뒤에 쉼표가 든 글이 있는 덱 |
| `modelmeta` · `info` | 셸의 면적당 질량(MAREA), 밀도를 면적당으로 읽는 재질, 쌓인 재질 · 섹션, 파트 수(요소가 쓰는 파트를 센다) |
| `flatten_includes` | `*INCLUDE` 이름 뒤에 `$` 줄이 있을 때. 그 줄이 남는다 |
| 죽은 PID 의심 줄 | 파트 번호 칸이 없는 하중 · 경계 카드(곡선 번호를 파트로 보던 것)의 줄이 없어진다 |
| `place_fragment` | 전에 거절하던 카드 셋(파손 기준 · 한 줄에 한 층인 두께 셸 · 요소마다의 각도)이 든 조각을 받는다 |
| `export_solver` | 읽지 못한 세트를 더하는 세트와 그 하중, 암호문, 재질이나 곡선이 없는 파손 카드를 빼고 말한다. OpenRadioss 로는 점용접 · X · Y 축 회전 하중 · 입자만 있는 덱을 옮긴다 |
| 흐름 꼴 구역(`meshfix: {…}`) | `meshfix` · `tetremesh` · `battery` · `database` · `ale` · `warpage` · `generate-var` 의 구역을 한 줄 `{…}` 로 적은 설정. 전에는 통째로 버리고 기본값으로 돌았다 |
| 셸 변환 옵션 파트(`*ELEMENT_SHELL_SHL4_TO_SHL8`) | `elform` · `quad8` · `tria6` · `refine`. 덱에 적힌 요소식이 아니라 변환 뒤의 요소로 셈한다 |
| `restack` | AET · COHOFF · GASKETT 이나 음수 셸 요소식이 있는 파트는 새 층이 그 값을 물려받는다. `*PART_CONTACT` 파트는 HGID · TMID 도 물려받는다 |
| `extract-surface` | 솔리드에 셸이 붙었고 파트를 적지 않은 덱 |
| `*CASE` 와 `*INCLUDE` 의 `CID = n` | `flatten_includes` · `modelmeta`. 케이스마다의 파일을 그 케이스의 것으로 본다 |
| `matswap` 의 번들 | 머리 · `*TITLE` · `*END` 뒤의 카드가 있는 온전한 덱을 번들로 준 설정. 그 줄들이 산출에 들어가지 않는다 |
| `iga` 의 이름 꼴 | 옵션이 붙은 파트와 인클루드의 파트도 고른다 |
| `load` · `boundary` · `rbe` 의 제목 | 한 키워드 아래 쌓인 둘째 파트부터도 찾는다 |
| `cclip` · `cleanup-nodes` | 옵션 꼴 파트가 있는 덱. 새 번호가 커지고, 쓰이는 절점을 지우지 않는다 |
| `implicit` 의 `endtime: 0` | 그 키를 적지 않은 것과 같다 |
| `database` | `dt_dump` 의 정수가 정수로 적힌다. 기본 프리셋은 `[WARN]` 한 줄이 늘고 값은 그대로다 |
| **`replace` 의 `simple_bent`** | **모든 산출. 게시 판이 낸 것도 다시 만들어야 한다** — 휜 판이 납작하게 접혀 부피가 32 에서 0.489 로 줄었다. 양 끝이 45° 안인 호까지 맞는다 |
| **`shellmap` · `replace`**(`shell_bent` · `simple_bent`)에 사각형이 반듯하지 않은 기준 셸을 준 것 | **다시 만들어야 한다** — 테두리 절점이 평판 자리에 남거나 엉뚱한 요소로 옮겨져 예마다 요소 24 ~ 80 개가 뒤집혔다(rc 0 · 앞 판은 「옮기지 못했다」 는 `[WARN]` 만 냈다). 해석으로 굽힌 덱의 윗면이 이렇다. 반듯한 기준의 산출은 그대로다 |
| `modelmeta` · `decktables` · `surfmesh` · `surfview` · `stackdiagram` | 제 `*KEYWORD` 로 폭이 주 덱과 다른 인클루드를 가진 덱(LONG · I10 · 표준이 섞인 것) — 파트 제목 · 재질 · 섹션 · 접촉 칸이 채워지고 바로잡힌다. 전에는 LONG 인클루드의 접촉 마찰 0.7 을 0 으로 냈다 |
| `extract-surface` · `assemble` 의 표면 뽑기 | 모서리를 둥글리거나 모따기한 파트. 벌어진 옆벽이 윗면에서 빠진다 |
| `shellmap` · `replace` 의 `shell_bent` | N4 를 0 으로 적은 삼각형 셸이 있는 덱. 전에는 그 셸을 버렸다 |
| `offset` | 한 키워드 아래 쌓인 둘째 응집 재질을 `czm_mid` 로 준 설정. 이제 받는다 |
| `mid:` 로 고른 `matswap` · `matdb` | MID 를 `&변수` 로 적은 파트도 바꾼다. 바꾸지 않는 `&변수` 칸은 0 이 아니라 그대로 남는다 |
| `match_part` 만 적은 `matdb` 규칙 | 나눠 쓰는 재질이면 맞은 파트만 새 MID 로 옮긴다 |
| `contact` 의 `detect` · `skip_existing` | 옵션 꼴 파트의 쌍이 늘고, `skip_existing` 이 이미 있는 접촉을 정말 건너뛴다. `slave` · `master` 로 짚은 쌍은 다른 키를 함께 적어도 그 쌍만 본다 |
| 왼쪽으로 붙여 적은 `*PART` 카드 | 고친 줄이 오른쪽 맞춤으로 나온다. 읽는 쪽은 칸 자리로 읽는다 |
| 재질 DB 의 빈 카드 · `match: ALL` · `"E":210000` | 빈 카드가 남고, `ALL` 이 모든 재질을 고르고, 붙여 적은 키를 읽는다 |
| 머리 줄 없는 인클루드가 있는 LONG · I10 덱 | 인클루드를 주 덱의 폭으로 읽는다. 새 번호가 전보다 커질 수 있다(전에는 겹쳤다) |
| `restack` 의 두께 셸 층 | 대상의 요소식을 잇는다(전에는 늘 1) |
| `implicit` · `relax` 의 `endtime` | `*CONTROL_TERMINATION` 이 없는 덱에 그 카드를 넣는다 |
| 참 · 거짓 칸(`strip: True` · `energy: on` …) | 40 곳 남짓이 `True` · `on` 을 꺼진 것으로 읽었다. 이제 켜진다 |
| `export_solver`(OpenRadioss) | 점용접 절점이 고정 세트 · 강제 운동 · 중력 파트에 든 덱. 전에는 붙든 판이 풀려났다(42.46 mm → 0) |
| `export_solver`(OpenRadioss)의 초기 속도 | 모두나 세트에 준 속도와 절점마다 적은 속도가 겹치는 덱, 뒤 세트에 0 을 준 덱. 전에는 앞의 속도로 움직였다 |
| `export_solver`(Abaqus · ANSYS · Gmsh) | 번호를 읽지 못한 세트가 있는 덱. 그 세트가 들 수 있는 것만 빠진다 |
| `place_fragment` · `restack` · `merge` · `fillet` | 셋째 · 넷째 칸이 면 종류가 아닌 접촉(`*CONTACT_INTERIOR` · `_RIGID_SURFACE`)이 있는 덱. 카드를 그대로 둔다 |
| `modelmeta` 의 `dt_len` | 10 절점 사면체. 이 판에서 새로 생긴 칸이라 게시 판에는 없다. 가장 짧은 높이의 절반이다(Vol_I 41-101 Remark 11) |

## 새로 종료 코드 1 이 되는 설정

모두 전에는 틀린 덱을 말없이 내던 것이다.

- `boundary` 의 자유도 칸에 0 · 1 이 아닌 수, `assemble` 안의 빈 `load` · `boundary` · `rbe` · `contact` 목록, 파트를 고르는 말이 없는 단독 `contact detect`.
- 압입자를 짓는 배터리의 `ramp_time` 이 0 이하, bare 배터리의 `dr_endtim: 0`.
- `squeeze` · `bend` · `indent` 가 읽는 E · 푸아송비가 셀 수 없는 값(푸아송비 0.5 이상 등), 맨 위 `material:` 의 `nu: 0`.
- `replace` 의 새 요소가 모두 뒤집혔을 때, 지운 요소를 가리키는 초기 응력 · 요소 세트가 덱에 남을 때, 상세 메시가 15 · 21 · 40 절점 요소일 때.
- `squeeze` 뒤에 `strip` 으로 초기 응력을 지우는 사슬.
- 사면체 · 오면체 전용 요소식을 육면체가 섞인 파트에 주거나, 뒤 절점이 모서리 가운데가 아닌 셸을 짚어 2차 요소식을 줄 때.
- `offset` 의 `connection_mode: czm` 에 응집 재질이 없거나, 적어 준 번호가 이미 쓰이거나 서로 겹칠 때.
- 셸뿐인 대상에 윗면 · 아랫면을 물을 때.
- 강체의 움직임을 준 카드의 기준 강체(LRB)가 지운 파트일 때의 `place_fragment` · `restack` · `merge`.
- `restack` 의 솔리드 층 — 대상이 ELFORM 48 · 101 ~ 105 나 옵션 섹션이거나, 응집 요소식인데 층의 재질이 응집 재질이 아닐 때. 쌓인 `*PART_INERTIA` 의 둘째 파트, 옵션 꼴 강체 파트.
- `squeeze` 에서 한 파트에 `swelling` 과 `eps` 를 함께 줄 때.
- `matswap` 의 번들이 `*KEYWORD LONG=Y` 덱일 때.
- 흐름 꼴 구역에 읽을 수 없는 값을 적었을 때(줄 꼴과 같아졌다).
- 목록 항목을 `- {키: 값, …}` 한 줄로 적었을 때 — 전에는 첫 키를 `{type` 으로 읽어 경고만 하고 다른 덱을 냈다(`formstrain` · `disconnect` · `matdb`). 플랫폼은 늘 줄 꼴로 쓴다.
- 단독 `merge` 의 옵션 꼴 · 층 파트, 그 번호와 겹치는 `--output-pid`.
- `iga` 에서 제목으로 고른 파트의 요소가 주 덱과 인클루드에 갈렸을 때.
- `flatten_includes: true` 에서 `CID = n` 으로 끌어온 파일 안에 다른 `CID = m` 이 있을 때.
- 그림을 그리는 op 이 섹션 없는 20 절점 사면체를 만났을 때, `neutralaxis` 가 읽을 수 있는 E 를 하나도 못 찾았을 때.
- 참 · 거짓 칸에 읽을 수 없는 낱말을 적었을 때. `true` · `yes` · `on` · `1` 과 `false` · `no` · `off` · `0` 은 대소문자를 가리지 않고 받고, 빈 값 · `~` · `null` 은 적지 않은 것과 같다.
- `skip_existing` · `subtract_existing` 에 모르는 낱말을 적었을 때(`all` · `tied` · `false` 와 그 비슷한 말만 받는다).
- `squeeze` 의 `parts` 에 한 파트의 압착이나 팽윤을 두 번 적었을 때.
- 카드 수를 가르지 못하는 재질 블록에서 옛 재질을 지우면 다른 파트의 재질까지 사라질 때(`matswap` · `matdb` · `cclip`), `matdb` 의 규칙이 그 안의 재질을 가리킬 때.
- 기준 셸이 이어진 한 장이 아닐 때의 `shellmap` · `shell_bent` · `simple_bent`. 사면체와 여러 층 쐐기를 기준으로 한 `simple_bent` 도 여기에 든다.
- 두께로 쌓인 재질을 가를 수 없는 `simple_bent`.
- LONG 덱에서 `matdb` 가 고칠 재질이 머리 줄 없는 인클루드 안에 있을 때.
- `place_fragment` — 새 재질 · 파트를 `3.0` 이나 `&mid` 로 가리키는 파손 · 열팽창 카드가 인클루드에 있을 때와 지운 파트를 가리키는 `*CONTACT_ENTITY` 계열이 있을 때(둘 다 strict),
  단위를 바꾼 값이 EXCL 과 같아질 때(늘).

## 플랫폼과 콘솔에서 바뀐 것(게시할 때 알릴 것)

- **이관 0036** — 리포트 케이스의 방향을 고쳐 적는다. 되돌리는 이관도 있다. MCP 도구는 143 → 146(`deck_overview` · `report_headline` · `campaign_overview`)이다.
- **방향** — 리포트의 방향 지도와 캠페인의 방향 이름이 실제 낙하와 달랐다. 실제 덱 11 개의 속도 방향과 맞췄다. 낱말(윗면 · 오른쪽 …)은 두고 옆에 덱의 축을 적는다(`sides[].deck`).
- **응력의 단위** — 캠페인의 표와 묶음이 GPa · Pa 리포트를 MPa 기준값과 그대로 견줬다. 이제 MPa 로 바꾼다. 묶음은 다음 판부터 값이 달라진다. 단위를 짐작한 리포트는 그렇게 적는다.
  과제의 판 비교 · 리포트 검색의 응력 하한과 차례 · MCP `compare_reports` 의 파트 표도 MPa 로 맞췄고, SI 리포트의 변위는 mm 로, ms 단위계 리포트의 피크 시각은 초로 옮긴다(캠페인이 몇 번째 충격의 피크인지를 틀리게 셌다). 리포트 하나의 답은 제 단위 그대로이고 `stress_unit` 을 함께 준다.
- **ReportArchive 로 이미 간 값** — `/analysis/runs/{id}/export.ndjson` 이 GPa · Pa 리포트의 응력을 바꾸지 않은 채 MPa 라 적었다. 이 판부터 맞다. 그 전에 가져간 그런 리포트는 다시 가져가야 한다(ReportArchive 쪽에 알릴 것).
- **새 주소** — `GET /reports/{id}/headline` · `GET /reports/compare` · `GET /campaigns/{id}/overview`. MCP `compare_reports` 에 `verdicts`(두 쪽에 다 있는 파트로만 · 기준이 0 이면 `ratio` 는 null),
  `get_guide` 에 `attention`, 캠페인 답의 머리에 `runs_reported` · `excluded_with_report` · `superseded_without_report`.
- **꼴이 바뀐 답** — `frequent_findings`(갈래로 모으고 리포트 수로 센다 · 파트 이름을 싣지 않는다), 덱 비교의 `size_mm` · `mass_g`, 덱 요지의 `facts.bulk` · `core_mass_g` · `run.implicit`(음해석이면 `time_step` 은 null · `IMFLAG` 가 0 · 2 · 6 이면 카드가 있어도 양해다) · `run.velocity.mixed`,
  `brief.mass_g` · `brief.bulk`, `modelmeta` 의 `run.endcyc` · `d3plot_lcdt` · `d3plot_npltc` · `imflag` · `velocity.mixed` · 접촉의 `shloff`.
- **자동 파이프라인이 더 멈춘다** — 부착이 바뀐 이월 덱(`touches_changed`)은 세션 주인이 콘솔에서 덱을 고를 때까지 기다린다. 부모 세션을 이 판 전에 지운 파생 세션도 그렇다.
- **DB 가 끊긴 작업** — 워커가 다시 붙고, 그 사이 끝난 작업의 상태를 맞춘다. 끊겨 남은 작업은 닫는다.
- **콘솔** — 밝은 테마가 기본이다. 세션 · 리포트 · 캠페인의 첫 화면이 결론과 할 일부터 말한다. 작은 그림은 덱이 바뀌면 바로 바뀐다.
- **InterconnectForge · MagneticsForge 에 알릴 것** — `*LOAD_SEGMENT_SET` 의 헛알림이 없어졌다. `place_fragment` 가 `*MAT_ADD_EROSION` · `*PART_COMPOSITE_TSHELL_LONG` · `*ELEMENT_TSHELL_BETA` 를 받는다.

## 올렸다(12-26 08:23 ~ 08:41 UTC)

- 사용자 승인 뒤 292 커밋을 main 에 올렸다. 올리기 전에 커밋마다의 추가분 · 메시지 · 작성자에서 비밀 · 주소 · 회사 자료를 찾았고, main 에 없던 것은 하나도 없었다.
- 이관 0036 앞에 방향 칸을 따로 떠 두었다. 새 값은 앱의 식과 364 줄 모두 같고, 되돌리는 식은 옛 값을 그대로 낸다.
- **스모크를 나눠 돌리면 업로드 한도에 걸린다.** 여섯을 한 계정으로 동시에 돌리니 `rebind_entities_after_remesh` 의 입력이 하나도 올라가지 않아 빨갰다. 혼자 돌리니 48/48 이다.
  시험이 올리기의 실패를 보지 않고 다음으로 가서 까닭이 「입력 파일이 없다」 로 보인다. 나눠 돌릴 때는 `deckops_smoke` 를 따로 둔다.
- `postprocess` 는 KooSlurm 이 내려가 있으면 10 분을 기다린 뒤 빨갛다. 다른 것과 떼어 돌린다.
