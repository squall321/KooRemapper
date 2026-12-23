# 덱 내용을 표로 — OData 설계(2026-12-22)

사용자 결정(12-22) — 「절점 · 요소 · 파트 · 재질 · 접촉과 변환 보고를 표로 열어 Excel · Power BI 가 걸러 읽게 한다. 변환 파일은 REST 와 MCP 로 받는다.」
큰 줄기는 `docs/01-plan/features/solver-export-1222.plan.md` 의 7 단계다. 주소 · 표 · 칸의 이름은 12-22 에 확인받았고, 그 뒤에 생긴 이름은 §8 에 적는다.

## 1. 무엇을 여나
세션 파일 하나가 OData 서비스 하나다. Excel 의 「데이터 가져오기 → OData 피드」 에 이 주소를 넣으면 표 목록이 나온다.

`…/api/v1/sessions/{세션}/files/{파일}/odata/`

| 파일 | 표 | 지금 |
|---|---|---|
| LS-DYNA 덱(.k · .key · .dyn · .dynain · .inc) | `Parts` · `Materials` · `Sections` · `Contacts` · `ContactPairs` · `Sets` · `Notes` | 지음 |
| 덱 — 큰 표 | `Nodes` · `Elements` · `SetMembers` · `MeshNotes` | 지음 — 처음 청할 때 짓는다(§6) |
| 솔버 내보내기 보고(`export_solver` 가 쓴 .json · 판 1) | `ExportKeywords` · `ExportCards` | 지음 — 바이너리 쪽은 가지 solver-export-1222 |

덱 여럿을 한 주소로 여는 꼴(세션 · 파일 표 + 모든 덱의 파트)은 짓지 않는다(사용자 결정 12-22). 거르지 않은 질의 하나가 보이는 덱 전부를 읽게 된다.

## 2. 표와 칸
칸의 정본은 `platform/backend/app/modules/odata/edm.py` 하나다. `$metadata` · SQLite 표 · 질의가 받는 칸 이름이 모두 이것을 읽는다.

- 칸 이름은 매뉴얼 카드 칸 이름의 소문자다(`elform` · `ssid` · `fs`). 기하 칸은 `modelmeta` 의 이름을 쓴다(`volume` · `area_ext`).
- 못 읽은 칸은 null 이고, 까닭이 있으면 옆 칸에 적는다(`null_why` · `mass_reason` · `values_reason` · `members_reason`). 0 으로 메우지 않는다.
- `Parts` 의 열쇠는 PID 다. 나머지는 덱 차례 `row` 다 — 같은 번호를 두 번 정의한 덱에서 번호는 열쇠가 되지 못한다. `n_defs` 가 그 횟수다.
- 덱은 단위를 말하지 않으므로 표도 말하지 않는다.
- `Materials` 는 구조 · 열 · 덧붙임 재질을 `kind` 로 가르고 번호 칸도 따로 둔다(`mid` · `tmid` · `pid`). 번호가 같아도 다른 것이라서다.
- `Notes` 는 이 표들이 담지 못한 것이다(못 찾은 인클루드 · 번호가 매개변수인 파트 · 파트가 쓰는데 정의를 못 찾은 재질과 섹션).
- `ContactPairs` 는 접촉이 잇는 파트 쌍이다. 업로드 때 푼 것(`modelmeta.connectivity`)이고 `contact` 가 `Contacts` 의 `row` 다. `kind` 가 줄의 뜻을 가른다 — `pair` 두 파트 · `single` 한 면 접촉에 드는 파트 · `all` 모든 파트의 한 면 접촉 · `unresolved` 풀지 못한 면(`why`) · `none` 쌍이 없음(`why`). 접촉마다 적어도 한 줄이 있다. 재지 못했거나 상한(2,000 쌍)에서 멈췄으면 `Notes` 가 말한다.
- `Nodes` 의 열쇠는 절점 번호, `Elements` · `SetMembers` 의 열쇠는 `row` 다. 요소의 `n1` … 는 카드의 칸 그대로이고(겹쳐 쓴 절점도 그대로) `shape` 가 접은 꼴을 말한다. `type` 은 `Sets` 의 `type` 과 같은 낱말이라 세트의 멤버와 요소를 이을 수 있다.
- `Contacts` 의 빈 칸은 LS-DYNA 기본값으로 채운다. 적힌 0 은 0 이다(LS-DYNA 가 0 을 기본값으로 읽는 칸이 많다). `&` 매개변수는 null 이다.
- 번호를 못 읽은 재질 · 섹션 · 세트도 번호 null 의 줄로 남는다. 말없이 빠지는 카드가 없게 하려는 것이다. 못 막은 꼴이 하나 있다 — 카드 묶음의 길이를 모르는 재질을 한 키워드 아래 쌓으면 첫 재질만 나온다. 둘째를 쓰는 파트가 있으면 `Notes` 가 말하고, 아무도 안 쓰면 말하지 못한다.

## 3. 표를 어디서 짓나
| 재료 | 나오는 것 | 모자란 것 |
|---|---|---|
| 업로드 때의 `modelmeta`(DB) | 파트마다 기하 · 질량 | 파트가 쓰지 않는 재질 · 섹션 · 세트 · 접촉 카드 칸이 없다 |
| 바이너리 새 op `decktables`(임시 이름) | 카드마다 한 줄 — 파트 카드 · 재질 · 섹션 · 접촉 · 세트 | 기하가 없다 |
| 파이썬이 덱을 바로 읽기 | — | 고르지 않았다. 접촉 카드를 따로 센 자리 셋이 `_MPP` 를 틀린 적이 있다 |

그래서 둘을 PID 로 잇는다. `decktables` 는 카드를 스스로 가르지 않고 정본을 부른다(`recipe::build` · `matids::scan` · `sectionDefinitionLines` ·
`ct_parseContacts` · `ct_setMembers`). 새 파일 `src/commands/deck_tables.cpp` 하나이고 기존 op 은 고치지 않았다.

API 가 첫 요청에 이 op 을 돌려 SQLite 파일 하나로 짓고 캐시에 둔다. 자리는 `<storage>/.cache/odata/<열쇠>/tables.sqlite` 이고 3D 뷰어 표면과 같은
상한(KOORM_SURFACE_MESH_CACHE_MB)으로 오래된 것부터 지운다. DB(Postgres)에는 넣지 않는다 — 덱 하나가 수백만 줄이고, 원본이 파일로 이미 있다.
열쇠는 덱 지문 · 세션 입력 파일 지문 묶음 · 파트 기하 · 칸 정본 · 바이너리다. 인클루드가 올라오거나 바이너리가 바뀌면 다시 짓는다.

SQLite 는 파이썬에 들어 있다(운영 `api.sif` 의 3.46.1 확인). 운영 이미지를 다시 굽지 않는다.

## 4. OData 의 범위
파이썬 꾸러미를 들이지 않고 직접 지었다. 읽기 전용이고 표가 평평해 필요한 것이 적고(코드 약 900 줄 · 설명 글 포함), 운영은 구운 SIF 라 의존 하나가 굽기 · 배포 하나다.

규격은 OASIS OData 4.01 을 읽고 4.0 으로 답한다(머리 `OData-Version: 4.0`). 4.0 최소 적합(1 부 13.1.1)에 아래를 더했다.

| 됨 | 안 됨 — 틀린 답 대신 501 |
|---|---|
| 서비스 문서 · `$metadata`(CSDL XML) · 표 · 표(열쇠) · 표`/$count` | `$expand` · `$search` · `$apply` · `$compute` · `$batch` · 표(열쇠)`/칸` |
| `$select` · `$orderby`(칸 이름) · `$top` · `$skip` · `$count` · `$format` | `$orderby` 의 식 |
| `$filter` — `eq ne gt ge lt le and or not` 괄호 · `contains startswith endswith tolower toupper trim length` | 셈(`add` …) · `in` · 그 밖의 함수 · 별칭(`@p`) |
| 쪽 — `@odata.nextLink` · `Prefer: odata.maxpagesize` | 쓰기(405) |

- **null** — `eq` · `ne` 는 null 도 값처럼 견주고 `gt` · `lt` 는 한쪽이 null 이면 거짓이다(2 부 5.1.1.1). SQL 과 달라 `not` 안에서 갈린다. 무작위 식 3,000 개를 규격대로 따로 적은 풀이와 맞춘다.
- **못 하는 것 알리기** — `$metadata` 의 Capabilities 주석에 되는 함수와 못 하는 것을 적는다. Power Query 는 이 어휘를 보고 질의를 맞춘다(Microsoft OData 블로그 2571). 바깥 어휘 문서의 주소는 싣지 않는다. 사내망에서 그 주소를 열려다 멈출 수 있어서다.
- **`$` 없는 이름** — `?filter=…` 는 400 이다. 넘겨 버리면 거르지 않은 줄 전체가 간다.
- **쪽** — 한 쪽 5,000 줄, 또는 1,000,000 자에서 끊는다. Microsoft 의 리더는 따로 풀지 않으면 응답 하나를 1 MiB 까지만 읽는다(`MaxReceivedMessageSize` 기본 — 절점 칸이 많은 요소 표가 걸렸다). 차례를 주지 않으면 「열쇠 > 마지막」 으로 이어 깊은 쪽도 같은 값이다. 쪽 표에 캐시 열쇠의 앞 12 자가 들어 있어, 넘기는 사이 덱이 바뀌면 410 으로 끝난다(1 부 9.2.4). 두 덱의 줄을 섞지 않는다.

## 5. 로그인 · 권한 · 한도
**권한** — 세션 읽기 판정 그대로다(`get_viewable_file` — 주인 · 같은 그룹 · 전사 공개). 안 보이면 404. 서비스 계정의 묶인 세션 읽기는 넓히지 않았다.

**로그인** — 다른 API 와 같은 `Authorization: Bearer kr_…` 와, 이 주소에서만 받는 Basic 이다(사용자 결정 12-22 · `app/modules/odata/login.py`).
- Basic 은 비밀번호 칸에 kr_ 토큰을 적는다. 사용자 이름은 보지 않는다. 계정 비밀번호와 로그인 토큰(JWT)은 받지 않는다.
- ★이 토큰은 읽기만이 아니라 **쓰기까지 되는 토큰**이다. 콘솔의 「표 주소」 자리도 그렇게 말한다.
- https 로 온 요청만 받는다. http 면 403 이고 `WWW-Authenticate` 를 싣지 않는다 — 401 로 되물으면 받는 쪽이 토큰을 평문으로 보낸다.
- 되묻기(`WWW-Authenticate: Basic`)는 덱 표 주소에서만 한다. 다른 API 는 Basic 을 전처럼 401(Bearer)로 거절한다.
- 율 한도는 Bearer 와 같은 셈이다(같은 토큰이면 같은 통). 토큰이 아닌 비밀번호는 자격 없는 요청처럼 주소로 센다.
- 까닭 — Excel · Power BI 의 자격 창에는 익명 · Windows · Basic · Web API · 조직 계정뿐이다(Power Query 「OData Feed」 문서).

| 온 길 | https 판정 | Basic |
|---|---|---|
| 우리 nginx(8443) | nginx 가 `X-Forwarded-Proto` 를 `$scheme` 으로 덮는다 — 지어 보낸 값은 버려진다(실제 nginx 로 확인) | 받는다 |
| 허브(포털 → Caddy) | 포털이 TLS 를 끝내고 Caddy 에 http 로 넘긴다. Caddy 는 앞단을 믿는 설정이 없어 늘 `http` 로 적는다(Caddy 2.11.3 으로 확인) | 403 |
| API 에 바로 | 요청의 꼴 그대로 | http 면 403 |

- 이웃이 이 호스트(루프백)가 아니면 `X-Forwarded-Proto` 를 믿지 않는다. 허브가 터널로 닿는 노드가 그렇다.
- 허브 길을 여는 일은 물음으로 둔다(§8).
- nginx 접근 로그의 `$remote_user` 칸을 뺐다 — Basic 의 사용자 이름이 남던 자리다. 비밀번호는 어느 로그에도 남지 않는다(시험).

**바깥 주소** — 받는 쪽은 응답의 `@odata.context` · `nextLink` 로 비밀을 싣고 다시 온다. http 주소를 내면 비밀이 평문으로 간다. Power BI 가 TLS 뒤 서비스의 `$metadata` 를 http 로 불렀다는 글이 있다(Fabric 커뮤니티 2621555 — 제목과 요약만 읽음). 절대 주소여야 하는 것은 Microsoft 리더가 그렇게 읽어서다(odata.net `ODataJsonLightContextUriParser` — 바탕 주소가 없으면 상대 주소를 거절).
- 허브 문(`/apps/kooremapper_api` — forward_auth 가 없어 PAT 가 그대로 온다)으로 온 요청은 `KOORM_PUBLIC_BASE` + `X-Forwarded-Prefix` 로 짓는다. Caddy 는 앞단의 TLS 를 모른다.
- 그 설정이 비면 503 으로 멈추고 지어내지 않는다. 우리 nginx(8443)로 온 요청은 nginx 가 덮어쓴 세 머리로 짓는다.

**한도**
| 무엇 | 막는 법 |
|---|---|
| 필터 주입 | 문장에 들어가는 글자는 정본의 칸 이름뿐이고 값은 모두 `?` 로 묶는다. 연결은 읽기 전용이다 |
| 깊은 괄호 · 긴 식 | 40 겹 · 4,000 자(Power Query 는 주소를 2,048 자에서 자른다 — `OData.Feed` MaxUriLength 기본) |
| 느린 질의 | 20 초에 멈추고 504(`KOORM_ODATA_QUERY_TIMEOUT_S`) · 함께 넷까지 |
| 짓기 | 표면 · 단면과 같은 자리 둘 · 300 초 · 같은 덱은 한 번 |
| 잦은 요청 | 토큰마다 1 분에 600 번(`KOORM_RATELIMIT_ODATA_PER_MIN`) — 표 하나를 쪽마다 차례로 부르는 것이 기본이라 크게 잡았다 |
| 올리기 크기 | 그대로다. 올린 파일을 읽기만 한다 |

## 6. 큰 표 — 절점 · 요소 · 세트 멤버
**재료** — 바이너리 새 op `meshtables`(새 파일 `src/commands/mesh_tables.cpp`)가 덱을 읽어 표마다 TSV 하나를 쓰고, API 가 한 줄씩 SQLite 에 넣는다. 덱을 읽는 것은 솔버 내보내기의 가운데 모델이다. 인클루드 · 겹친 요소 번호 · 세트 풀기를 두 번 짓지 않는다.
- 내보내기는 대상에 맞게 요소를 접고 고친다. 표는 덱에 적힌 그대로여야 하므로 읽는 길을 하나 더 두었다(`solver_export::readAsWritten`). 요소의 절점은 카드의 칸 차례이고, 접지 못한 꼴과 정의되지 않은 절점을 쓰는 요소도 남기며, 유리의 같은 자리 절점을 합치지 않는다. 내보내기의 답은 바뀌지 않는다.
- 못 찾은 인클루드 · `*INCLUDE_TRANSFORM` · 절점과 요소 줄의 `&` 가 있으면 422 와 까닭이다. 모자란 표를 내지 않는다. 카드 표는 그대로 열린다.
- 담지 못한 것(읽지 못한 카드 · 겹친 번호 · 이 표가 읽지 않는 요소 키워드 · 스물을 넘는 절점)은 `MeshNotes` 에 적는다.

**짓는 때** — 그 표를 처음 청할 때다. 뿌리 · `$metadata` · 카드 표는 짓게 하지 않는다. 파일이 둘이라(카드 표 · 큰 표) 카드 표만 보는 사람은 그 값을 치르지 않는다.
- 짓기는 요청의 것이 아니라 열쇠마다 하나인 뒷일이다. 여럿이 함께 처음 청해도 한 번만 짓고, 받는 쪽이 끊어도 이어진다.
- 요청은 45 초까지 기다리고, 넘으면 **503 과 `Retry-After: 30`** 이다. 앞단 nginx 가 `/api/` 를 60 초에 끊어서다. 규격이 202 를 허락하는 것은 받는 쪽이 `Prefer: respond-async` 를 보냈을 때뿐이다(1 부 11.6). Power Query 는 503 을 세 번까지 다시 부르고 `Retry-After` 를 지킨다(Microsoft 「Handling status codes」 — `Web.Contents` 의 글이고 `OData.Feed` 도 그런지는 확인 안 함).
- 큰 표는 한 번에 하나만 짓는다. 카드 표 · 3D 표면의 자리 둘과 따로 센다. 짓기가 실패하면 까닭이 다음 요청에 가고 캐시에 남지 않는다.

**질의** — 거르기는 모든 칸, 차례는 열쇠 칸만 받는다(다른 칸은 501). `$metadata` 의 `SortRestrictions` 로도 알린다. 색인을 따로 두지 않는다 — 전체를 훑어도 1 초가 안 된다.

**잰 것** — 배터리 덱(566 MB · 절점 2,884,114 · 요소 3,977,576 · 세트 멤버 3,739,560).

| 무엇 | 값(실물 HTTP · 12-22) |
|---|---|
| 처음 청한 요청의 답까지 | 28.9 초 — 바이너리 9.5 초 + SQLite 에 넣기 약 19 초. 503 까지 가지 않았다 |
| 메모리 | 바이너리 최대 2.6 GB · API 프로세스 114 → 115 MB(한 줄씩 흘려 넣는다) |
| 디스크 | 짓는 동안 최대 907 MB(TSV 와 SQLite 가 함께 있는 때) → 남는 캐시 507 MB |
| 짓는 동안 다른 요청(`/api/health` 319 번) | 중앙 10 ms · 99% 13 ms · 최대 75 ms — 쉴 때와 같다 |
| 다시 청할 때 | 한 쪽 40 ms · 열쇠로 한 줄 5 ms · 다른 칸 거르기 68 ~ 101 ms · 세기 36 ~ 75 ms · 맨 뒤쪽 52 ~ 95 ms |

- 캐시 상한(KOORM_SURFACE_MESH_CACHE_MB · 기본 5,000 MB)은 3D 표면 · 카드 표와 함께 쓴다. 이 덱이라면 열 개쯤에서 오래된 것부터 지운다. 짓다 죽어 남은 폴더는 하루 뒤에 지운다. 디스크가 차면 507 과 까닭이다.
- 요소 398만 줄을 모두 받으면 1,350 쪽쯤이다(한 쪽 1,000,000 자). 토큰마다 1 분 600 번에 걸리면 429 와 `Retry-After` 다. 큰 덱은 `pid` 나 번호로 걸러 받는 것이 맞다.

## 7. 확인
- **바이너리** — `tools/regress/test_deck_tables.py`. 손으로 적은 답과 줄 전체를 견준다(변이 36/36).
- **큰 표** — `tools/regress/test_mesh_tables.py`(손으로 적은 답) · `test_odata_tables.py`(값 · 처음 청할 때만 · 함께 청해도 한 번 · 503 · 접촉 쌍). 바이너리 변이 35 가운데 32 는 시험이 잡고, 하나(덮어쓰기 막기)는 `test_output_guard_ops.py` 가 잡으며, 둘은 답이 같은 변이다. 파이썬 변이 52 가운데 51 을 잡고 하나는 답이 같은 변이다.
- **큰 표의 말뭉치** — 894 덱 가운데 891 이 rc 0, 셋은 못 찾은 인클루드라 거절이다. 따로 적은 리더로 절점 · 요소를 글자부터 견준 618 덱에서 616 이 같았다. 다른 둘(`hex20_result.k` · `elform_hex_upgraded.k`)은 견주는 쪽이 세 줄짜리 20 절점 카드를 모른 탓이고 표가 맞다. 세트 2,937 개의 멤버 수는 카드 표와 같고, 접촉이 있는 234 덱에서 접촉마다 줄이 있다. 나머지 273 덱은 칸에 맞지 않는 줄 등으로 견주는 쪽이 읽지 못해 견주지 않았다.
- **말뭉치** — 서로 다른 526 덱 모두 rc 0. 키워드 블록 수를 따로 세어 견줬고 재질 · 접촉 · 세트는 어긋남이 없었다. 섹션은 번호가 매개변수인 23 덱에서 빠져 있어 고쳤다.
- **질의 · API** — `test_odata_query.py`(무작위 식 3,000 개를 따로 적은 풀이와) · `test_odata.py`(권한 · 쪽 · 바깥 주소 · 덱이 바뀐 쪽 표 · 오류 꼴). 변이 53 가운데 52 는 시험이 빨개졌고, 하나(질의 시간 한도 뺌)는 시험이 끝나지 않아 잡혔다.
- **Microsoft 의 리더** — `Microsoft.OData.Core` 7.21.6 과 8.4.4 로 실물 HTTP 를 읽었다. 모델 검증 오류 0 · 표마다 쪽을 끝까지 이어 줄 수가 `/$count` 와 같다. 큰 표는 52 MB 덱(절점 256,527 · 요소 506,174 · 세트 멤버 200,456)을 TLS nginx 뒤에서 앞 · 뒤 차례로 끝까지 읽었다. Power Query 가 쓰는 판은 확인 안 함.
- **`$metadata`** — OASIS 의 `edmx.xsd` · `edm.xsd` 를 통과한다.
- **확인 안 함** — Excel 과 Power BI 로 붙여 보지 않았다(이 박스에 없다). 401 뒤 자격 창이 뜨는지, 자체 서명 인증서(8443)를 받는지, 거르기를 어디까지 서버로 넘기는지는 실제 PC 에서 봐야 한다.

## 8. 정할 것
허브 길의 Basic, 그리고 12-22 확인 뒤에 생긴 이름들이다 — 표 `MeshNotes` · `ContactPairs` 의 `kind` 낱말 다섯과 칸(`contact` · `a` · `b` · `side` · `why`) · `Elements` 의 `type` · `shape` · `SetMembers` 의 `member` · op `meshtables`.

**허브 길의 Basic** — 지금은 받지 않는다. 받으려면 허브가 https 로 왔음을 전해야 한다.
- HEAXHub 의 Caddy 가 루프백의 포털 nginx 를 믿게(`trusted_proxies`) 하면 `https` 가 그대로 온다. 이 코드는 고칠 것이 없다.
- 허브가 터널로 닿는 노드는 이웃이 루프백이 아니라 그것만으로는 안 된다. 믿을 이웃을 설정으로 더 적어야 한다.
