# KooRemapper Platform

KooRemapper(C++ CLI)의 모든 기능을 **FastAPI 백엔드 + MCP + React 프론트엔드**로 제공하는 플랫폼.
DB는 **Apptainer + PostgreSQL**(로컬). 자세한 설계는 상위 [`KOOREMAPPER_PLATFORM_PLAN.md`](../KOOREMAPPER_PLATFORM_PLAN.md).

> **기존 C++ 빌드/사용에 무영향.** 모든 코드는 `platform/`에 격리되어 있고,
> 빌드 연동은 `CMakeLists.txt`의 옵션 플래그(`KOOREMAPPER_PLATFORM_BIN`) 1곳뿐이다(미지정 시 무동작).

## 구성

| 구성요소 | 위치 | 비고 |
|---|---|---|
| FastAPI 백엔드 | `backend/` | async SQLAlchemy + Alembic + asyncpg |
| MCP 서버 | `mcp_server/` | (Phase 7) FastMCP streamable-http |
| 프론트엔드 | `frontend/` | (Phase 8) React + TS + Vite |
| 인프라 | `infra/apptainer/`, `infra/scripts/` | postgres/api .def + 기동 스크립트 |
| 세션 파일 | `storage/` | 업로드/산출물 실물 (gitignore) |
| 바이너리 | `backend/bin/` | CMake POST_BUILD 복사 대상 (gitignore) |

## 어디에서 무엇을 할 수 있나

| 일 | 화면 | REST(`/api/v1`) | MCP |
|---|---|---|---|
| 지금 볼 것(실패한 작업 · 오류 있는 덱 · 돌려받은 덱 · 위험 소견) | 대시보드의 첫 칸 | `GET /attention` | `get_guide` 의 `attention` |
| 세션 찾기 · 주 덱 알아보기 | 세션 목록 | `GET /sessions?q=&scope=` · `GET /sessions/{id}` | `list_sessions` · `get_session` |
| 덱 한 벌 가져가기 | 파일 칸의 받기 | `GET /sessions/{id}/includes`(주 덱 · 상대 경로 · sha256) → `GET …/files/{id}/download` | `session_includes` · `download_result`(5 MB까지) |
| 덱 올리기 | 파일 칸에 끌어 놓기 | `POST /sessions` → `POST /sessions/{id}/files`(한 요청에 여러 파일) | `create_session` · `upload_kfile`(작은 덱) · `deck_upload_instructions`(큰 덱은 REST 명령) |
| 고친 덱을 돌려주기 | 원본 세션의 「돌려받은 덱 올리기」 | `POST /sessions` 의 `derived_from {session_id, app, item …}` | `create_session` 의 `derived_from` |
| 원본과 견주기 | 세션의 「덱 비교」 | `POST /deck-compare` | `compare_decks` |
| 부품 앱의 조각을 덱에 넣기 | 세션의 「오퍼레이션 실행」 → `place_fragment` | `POST /sessions/{id}/jobs`(operation `place_fragment`) | `run_operation`(`place_fragment`) |
| 억지끼움 — 부품 · 설치 정보 검사 · 누르기 설정 만들기 | 세션의 「억지끼움」 | `POST /sessions/{id}/pressfit/check` · `POST /sessions/{id}/pressfit/config` | `check_pressfit_files` · `create_pressmap_config` |
| 덱이 무엇인지 · 돌릴 준비 · 시간 간격 | 세션의 「개요」 | `GET /sessions/{id}/files/{file_id}/overview` | `deck_overview` |
| 오퍼레이션 돌리기 | 세션의 「오퍼레이션 실행」 | `POST /sessions/{id}/jobs` · `GET /jobs/{id}` | `run_operation` · `get_job` |
| 덱 모양 · 단면 | 3D 뷰어 · 단면 비교 | `GET …/files/{id}/surface-mesh` · `POST /section-compare` | `mesh_surface_figure` · `mesh_section_figure` |
| 다른 솔버로 내보내기 | 오퍼레이션 `export_solver` | `POST /sessions/{id}/export_solver` | `export_solver` |
| 리포트 들이기 · 찾기 | 리포트 화면 | `POST /reports/intake` · `GET /reports` | `report_upload_instructions` · `find_reports` |
| 리포트의 결론 · 어디까지 믿을 수 있나 | 리포트의 「개요」 | `GET /reports/{id}/headline` | `report_headline` |
| 표로 받기(Excel · Power BI) | 파일 칸의 「표 주소」 | OData `GET …/files/{id}/odata/…` | — |

도구 전체 목록은 [`mcp_server/TOOLS.md`](mcp_server/TOOLS.md).

### 부품 앱이 덱을 가져가고 돌려주는 차례

1. `GET /sessions?q=이름` 의 행마다 `main_deck {file_id, filename, parts, elements}` 이 있다. 주 덱을 하나로 못 정하면 null 이다.
2. `GET /sessions/{id}/includes` 가 덱 한 벌을 한 번에 말한다. `files[]` 의 `filename`(덱에서의 상대 경로) · `sha256` · `role`(main · include · other).
3. 고친 뒤 `POST /sessions` 에 출처를 함께 보낸다. 원본 세션은 그대로 둔다.
   ```json
   {"name": "phone — 배터리 교체", "visibility": "private",
    "derived_from": {"session_id": "<원본 세션>", "app": "BatteryForge", "app_version": "<커밋>", "item": "<작업 번호>",
                     "url": "/apps/batteryforge/…", "actor": "person | ai | script",
                     "files": [{"filename": "phone.k", "sha256": "<가져간 바이트의 sha256>"}], "notes": ["접촉 2 의 slave 를 새 파트로 옮김"]}}
   ```
   `session_id` 와 `app` 만 필수다. 보낸 사람이 볼 수 없는 원본이면 422. `visibility` 를 비우면 같은 그룹 공개이되 원본보다 넓지는 않다(원본이 비공개면
   비공개).
4. `POST /sessions/{id}/files` 에 주 덱과 인클루드를 **한 요청으로** 올린다(파일 이름은 상대 경로 그대로). 그러면 올리는 차례가 상관없다. 올릴 때 공백과
   한글은 `_` 로 바뀌므로 덱이 부르는 파일의 이름은 영문 · 숫자 · `.` `_` `-` 로 짓는다. 파일마다 512 MB, 한 요청은 합쳐 1 GB 까지다.
   주 덱의 이름은 원본과 같게 둔다. 참고용 덱(펼친 형상 등)까지 올려 주 덱 후보가 여럿이 되면, 견줄 때 원본과 이름이 같은 덱을 고른다.
5. `POST /deck-compare` 에 `{"b": {"session_id": "<새 세션>"}}` 만 보내면 원본과 견준다. `verdict` 가 broken 이면 덱이 온전하지 않다(못 찾은 파일 · 없는 절점 · 겹친 번호 …).
   check 면 `checks[]` 의 줄마다 의도한 변경인지 본다. 바꿔 넣은 자리의 질량은 `replaced.mass`, PID 를 그대로 쓴 파트의 변화는 `parts.changed` 에 있다.

덱 전체가 아니라 **부품 조각**만 내는 앱(방열 · 코일 · 패키지 · 회로 기판)은 번호와 자리를 직접 맞추지 않아도 된다. `*INCLUDE_TRANSFORM` 으로 부르라고 안내하지
않는다 — 그 카드를 펼치는 도구가 없고, 그 카드가 든 덱을 받지 않는 앱이 있다. 조각을 폰 덱과 같은 세션에 올리고 `place_fragment` 를 돌리면 산출 덱 하나에
모두 들어 있다.

```json
POST /sessions/{id}/jobs
{"operation": "place_fragment",
 "args": {"model": "phone.k", "output": "phone_vc", "fragment": "vc_part.k", "target_pids": [40], "align": "bottom"}}
```

- 자리는 `align`(비운 파트에 맞춤 — bottom · center · top)이나 `at`(조각 원점이 갈 좌표) 가운데 하나다. 방향이 다르면 `axis` · `angle`.
- 단위가 다르면 `fragment_units` · `deck_units` 를 함께 적는다. 적지 않았는데 밀도가 250배 넘게 다르면 멈춘다.
- 조각이 두 파일이면(보드의 휨 `pcb_warpage.k`) 둘째는 `fragment_extra` 다.
- 비운 파트를 가리키던 접촉 · 파트 세트 · 초기 속도는 새 파트로 옮긴다. 옮길 수 없는 자리가 있으면 덱을 쓰지 않고 그 목록을 말한다.
- 앱에서 설계를 고쳐 조각을 다시 냈으면 `target_pids` 대신 `target_fragment` 에 전에 넣은 조각의 이름을 적는다(`"target_fragment": "vc_part.k"`). 옛 조각을 세트 · 접촉까지
  통째로 비우고 새 판을 넣는다. 자리 · 각도 · 단위는 적지 않으면 지난번 값이다. 앱은 원점과 파트 · 세트 · 재질의 이름을 판마다 그대로 둔다 — 이름이 같은 것이
  옛 번호를 물려받아, 조각 밖에서 그 번호를 적은 접촉 · 구속 · 하중이 그대로 이어진다.

## 1) 바이너리 공급 (빌드 연동)

기존 빌드는 그대로. 백엔드용 바이너리를 받으려면 플래그만 추가:

```bash
# KooRemapper 루트에서
cmake -DCMAKE_BUILD_TYPE=Release \
      -DKOOREMAPPER_PLATFORM_BIN="$PWD/platform/backend/bin" \
      -S . -B build/linux
cmake --build build/linux -j$(nproc)
# → platform/backend/bin/KooRemapper (+ materials/) 자동 복사
```

플래그를 빼면 기존과 100% 동일하게 빌드된다.

## 2) 스택 기동 (Apptainer + Postgres + API)

```bash
cp platform/.env.example platform/.env
# .env 의 CHANGE_ME_* (POSTGRES_PASSWORD / KOORM_JWT_SECRET / DATABASE_URL 비번) 교체
#   예: openssl rand -hex 16

platform/infra/scripts/start.sh     # build → postgres → migrate → api
platform/infra/scripts/seed.sh      # 관리자 계정 1개 시드 (admin@local / admin)
```

- API 문서: http://127.0.0.1:8700/api/docs
- 헬스체크: `curl http://127.0.0.1:8700/api/health`
- 중지: `platform/infra/scripts/stop.sh`
- DB 초기화(파괴적): `platform/infra/scripts/reset-db.sh`

## 3) 로컬 개발 (컨테이너 없이 백엔드만)

```bash
cd platform/backend
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
# postgres 는 Apptainer instance(start.sh)로 띄워두고
alembic upgrade head
uvicorn app.main:app --reload --port 8700
```

## 포트 (기본, .env로 변경)

| 서비스 | 포트 |
|---|---|
| postgres | 5433 |
| api | 8700 |
| mcp | 8701 |
| web | 5273 |

환경변수 전체는 [ENVIRONMENT.md](ENVIRONMENT.md) 참조.

## 운영 스크립트 (infra/scripts)

| 스크립트 | 용도 |
|---|---|
| `start.sh` | build → postgres → migrate → api(+SPA) → mcp 일괄 기동 |
| `stop.sh` | api + postgres 중지 |
| `restart.sh` | api 재기동(이미지 확인 포함) |
| `restart-api-only.sh` | api만 빠르게 재기동(코드 변경 반영, SIF/마이그레이션 생략) |
| `status.sh` | 인스턴스 + 헬스 점검 |
| `migrate.sh` / `seed.sh` | 마이그레이션 / 관리자 시드 |
| `build-frontend.sh` | SPA 빌드(dist) |
| `backup-db.sh` | postgres 덤프(infra/data/backups, 최근 14개 보관) |
| `supervisor.sh` | 와치독 — 죽은 인스턴스 자동 재기동(`--once` 또는 루프). **상시 감시는 `install-autostart.sh` 로 건다**(매분 `--once`, 루프가 죽어도 1분 안에 되살아난다). 손으로 띄워도 되지만 감독자는 파일 잠금으로 **하나만** 돈다 |
| `install-autostart.sh` | 상시 감시 크론 설치(매분 `supervisor.sh --once`) + 그 자리에서 한 번 점검. `--remove` 로 해제 |
| `reset-db.sh` | (파괴적) postgres 데이터 초기화 — 인스턴스 상태를 못 읽으면 **지우지 않고 멈춘다** |

## 트러블슈팅

| 증상 | 원인 / 해결 |
|---|---|
| `/api/health` 에 `binary_present:false` | 바이너리 미복사 → 루트에서 `cmake -DKOOREMAPPER_PLATFORM_BIN=$PWD/platform/backend/bin … && cmake --build …` |
| 로그인/API `connection refused` | api 인스턴스 미기동 → `status.sh` 확인 후 `restart-api-only.sh` |
| `password authentication failed` | `POSTGRES_PORT` 가 다른 postgres와 충돌(이 호스트는 5436 사용). `.env` 포트/비번 일치 + `reset-db.sh` 후 재기동 |
| `/` 는 404, `/api/docs` 는 정상 | SPA dist 없음 → `build-frontend.sh` 후 `restart-api-only.sh` |
| Job이 `running`에 멈춤 | api 재기동 시 워커가 startup에서 자동으로 `failed` 처리(reconcile). 재기동만 하면 됨 |
| 업로드 413 | 파일이 `KOORM_MAX_UPLOAD_MB`(기본 512MB) 초과 |
| op 실행 422 "세션에 없는 입력 파일" | 파일 인자가 세션에 업로드되지 않음 → 먼저 업로드 |
| `meshfix` 실패 | gmsh 바이너리 필요(`requires_gmsh`) — `dist/gmsh/` 배치 필요. `preview: true`(미리 짚기)는 gmsh 없이 돈다 |
| api가 `--reload`로 계속 죽음 | 의도적으로 비활성(번들 마운트 .pyc churn). 코드 변경은 `restart-api-only.sh` |

## 진행 상태

- ✅ Phase 0 — 스캐폴딩 + 빌드 무영향 확인 + POST_BUILD 복사
- ✅ Phase 1 — Apptainer Postgres + FastAPI 뼈대 + 마이그레이션 + /health
- ✅ Phase 2 — 인증(JWT) & PAT(`kr_`) 발급/조회/취소 (`/api/v1/auth/login`, `/me`, `/me/tokens`)
- ✅ Phase 3 — 세션 CRUD + 파일 업로드/목록/다운로드/삭제 + `info` 파싱(nodes/elems/parts/bbox/`*INCLUDE`/keyword) (`/api/v1/sessions/...`)
- ✅ Phase 4 — op 카탈로그 **47개**(그때 수 · 2026-10-16 지금 **63개** — `GET /operations` 가 정본) (JSON Schema 인자, 예제, 매뉴얼) (`/api/v1/operations`, `/operations/{op}`)
- ✅ Phase 5 — 비동기 Job 큐 & runner (`/sessions/{id}/jobs`, `/jobs/{id}`/logs/outputs/cancel) — 업로드→op 실행→산출물 자동등록·다운로드 e2e 9/9
- ✅ Phase 6 — 전 op 통합 테스트. **라이브 API/워커로 45/45 op end-to-end 검증**(업로드→실행→산출물). 과정에서 실버그 수정: JSONB가 key 순서 미보존→argbuild가 type/action 키 우선 출력, config 절대경로(warpage 등 동반파일), 예제 12건 실제 실행가능화, meshfix gmsh 라이브러리/링크
- ✅ Phase 7 — MCP 서버 (`mcp_server/server.py`, FastMCP streamable-http, 150개 도구, PAT 전달) — Claude 전체 사이클 e2e 통과
- ✅ Phase 8 — 프론트엔드 (React+TS+Vite+Tailwind+TanStack Query) — 로그인/대시보드/세션/세션상세(파일·op 자동폼·job 실시간)/카탈로그/토큰. `pnpm build` 0 에러, Playwright로 실제 동작 확인
- ✅ Phase 9 — 배포: postgres+api(+SPA serving)+mcp 3 인스턴스, `start.sh` 일괄 기동, `build-frontend.sh`
- ✅ Phase 10 — 하드닝·사용자관리·웹/MCP 패리티 UX: 회원가입/비번변경/관리자 사용자관리, rate limiting(429),
  입력↔산출 비교 뷰, 시스템 상태+패리티 가시화 페이지, nginx+TLS 리버스프록시(/api+/mcp), gmsh 이미지 번들(meshfix 이식성),
  MCP 도구 150개(whoami/system_status/system_capabilities/list_session_jobs 포함, auth·토큰·admin은 보안상 웹 전용). 계획: `../KOOREMAPPER_PHASE10_PLAN.md`
