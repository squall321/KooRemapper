# 환경변수 레퍼런스

`platform/.env` (예시: `platform/.env.example`). Apptainer 스크립트와 FastAPI 백엔드가 함께 읽는다.

## PostgreSQL
| 변수 | 기본값 | 설명 |
|---|---|---|
| `POSTGRES_USER` | `koorm` | DB 사용자 |
| `POSTGRES_PASSWORD` | (필수) | DB 비밀번호. `CHANGE_ME_*` placeholder면 기동 거부 |
| `POSTGRES_DB` | `koorm` | DB 이름 |
| `POSTGRES_PORT` | `5433` (이 호스트는 5436) | 호스트 노출 포트 — 충돌 시 빈 포트로 |

## 백엔드 (FastAPI) — `KOORM_` 접두사
| 변수 | 기본값 | 설명 |
|---|---|---|
| `KOORM_APP_ENV` | `development` | `production`이면 기본 시크릿으로 기동 거부 |
| `KOORM_API_PORT` | `8700` | API 포트 |
| `KOORM_MCP_PORT` | `8701` | MCP 포트(토큰 스니펫 생성에도 사용) |
| `KOORM_DATABASE_URL` | `postgresql+asyncpg://…` | asyncpg DSN (POSTGRES_* 와 일치시킬 것) |
| `KOORM_JWT_SECRET` | (필수) | JWT 서명 키. dev 기본값은 production에서 거부 |
| `KOORM_JWT_ACCESS_TTL_MIN` | `720` | access 토큰 수명(분) |
| `KOORM_PAT_DEFAULT_EXPIRES_DAYS` | `90` | PAT 기본 만료(일) |
| `KOORM_STORAGE_DIR` | `platform/storage` | 세션 파일 실물 경로 |
| `KOORM_KOOREMAPPER_BIN` | `platform/backend/bin/KooRemapper` | runner가 실행할 바이너리 |
| `KOORM_JOB_TIMEOUT_SEC` | `1800` | Job 1건 최대 실행시간(벽시계). 걸리면 잡 요약에 값과 이 이름이 실린다 |
| `KOORM_WORKER_CONCURRENCY` | `4` | 동시 워커 수. 실행기가 없고 API 환경에 `OMP_NUM_THREADS` 가 없으면 잡마다 `OMP_NUM_THREADS = 코어(affinity) ÷ 이 값`(최소 1)을 준다 — API 환경에 값을 주면 그 값을 그대로 쓴다. 실제 값은 잡의 `env_snapshot.omp_num_threads` 에 남는다(10-23) |
| `KOORM_JOB_LAUNCHER` | (빈 값) | job 자식 앞에 붙이는 실행기 명령 한 줄(`shlex.split`). 비우면 지금처럼 API 의 자식으로 바로 띄운다. 값이 있으면 `<실행기…> --job-id <id> --kind <연산> -- <가두는 기동기> … -- <바이너리> <argv…>` 로 띄우며(12-23 — `--` 뒤 첫 낱말이 이 이미지의 파이썬이다 · 아래 `KOORM_CONFINE_READ_ROOTS`), 재기동 때 `<실행기> --reap <id>` 를 부른다. 잡마다 `env_snapshot.launcher` 에 남는다 — 비밀은 인자가 아니라 파일로 줄 것. 실행기가 cwd 에 남긴 `.job_<id>.node` 첫 줄(노드 이름)은 `env_snapshot.host.job_node` 로 옮긴다(`host.nodename` 은 API 노드 그대로). 출력 등록은 `.job_*` · `.nfs*` 를 뺀다. 계약은 `docs/requests/hwax-job-launcher-request-2026-10-23.md` |
| `KOORM_JOB_TERM_GRACE_SEC` | `5` | 실행기를 쓸 때 시간 초과에 SIGTERM 을 보낸 뒤 SIGKILL 까지 기다리는 초(종료 때는 2초 고정) |
| `KOORM_CONFINE_READ_ROOTS` | (빈 값) | 작업 프로그램(KooRemapper 바이너리)은 제 세션 폴더만 쓰고, 세션 폴더 · 바이너리 폴더(번들 gmsh · 재료 DB) · 시스템 라이브러리만 읽는다(12-23 · `app/runner/confine.py` — 커널 Landlock). 그 밖에 읽혀야 하는 폴더를 `:` 로 이어 적는다 — 예: `KOOREMAPPER_GMSH` 래퍼가 부르는 gmsh 의 설치 폴더. 자식 환경은 허용 목록(`PATH LANG LC_* OMP_* KOOREMAPPER_GMSH KOO_*_DEBUG LD_LIBRARY_PATH`)뿐이고 `HOME` · `TMPDIR` 은 실행마다 새 폴더다. 세션 밖을 가리키는 인자 · `*INCLUDE` 는 잡 접수가 422 로 거절한다. 커널에 Landlock 이 없으면 경로 검사만 선다 — 기동 로그의 경고와 `/api/v1/system/status` 의 `confine.landlock_abi`(관리자만 · 0 이면 없다)로 본다 |
| `KOORM_MAX_UPLOAD_MB` | `512` | 업로드 파일 1건 최대 크기 |
| `KOORM_ALLOW_SIGNUP` | `true` | 공개 회원가입(`/auth/signup`) 허용 |
| `KOORM_RATELIMIT_ENABLED` | `true` | rate limiting 사용 |
| `KOORM_RATELIMIT_LOGIN_PER_MIN` | `10` | 로그인 분당 한도(IP) |
| `KOORM_RATELIMIT_SIGNUP_PER_MIN` | `5` | 회원가입 분당 한도(IP) |
| `KOORM_RATELIMIT_TOKEN_PER_MIN` | `20` | 토큰 발급 분당 한도(사용자) |
| `KOORM_RATELIMIT_UPLOAD_PER_MIN` | `60` | 업로드 분당 한도(사용자) |
| `KOORM_RATELIMIT_ODATA_PER_MIN` | `600` | 덱 표(OData) 분당 한도(토큰) — Excel · Power BI 는 표 하나를 쪽마다 부른다 |
| `KOORM_ODATA_PAGE_SIZE` | `5000` | OData 한 쪽 줄 수 — 이보다 적어도 1,000,000 자에서 끊는다 |
| `KOORM_ODATA_QUERY_TIMEOUT_S` | `20` | OData 질의 하나의 상한(초) — 넘으면 504 |
| `KOORM_ENABLE_NGINX` | `0` | 1이면 nginx TLS 리버스프록시 인스턴스 기동(start.sh/supervisor) |
| `KOORM_HTTPS_PORT` | `8443` | nginx HTTPS 포트 |
| `KOORM_HTTP_PORT` | `8089` | nginx HTTP(→HTTPS 리다이렉트) 포트 |
| `KOORM_CORS_ORIGINS` | `http://localhost:5273,…` | 허용 오리진(쉼표 구분) |
| `KOORM_SERVE_FRONTEND_DIST` | (빈값) | 설정 시 API가 SPA도 서빙(단일 오리진). start.sh가 dist 존재 시 자동 설정 |

## MCP
| 변수 | 기본값 | 설명 |
|---|---|---|
| `KOOREMAPPER_API_BASE` | `http://127.0.0.1:8700` | MCP가 호출할 REST 베이스 |
| `MCP_HOST` | `127.0.0.1` | MCP 바인드 호스트 |
| `MCP_ALLOWED_HOSTS` | (빈값) | 비-localhost 바인드 시 허용 Host(쉼표). 빈값이면 DNS-rebind 보호가 외부 Host를 거부 |
| `KOORM_MCP_API_TIMEOUT_S` | `540` | MCP → REST 한도(초) = 도구 호출 하나의 벽시계 기한(REST 를 여러 번 부르는 도구도 합쳐서). 게이트웨이 도구 호출 600초보다 작아야 한다(아니면 540). 걸리면 문구에 값과 이 이름이 실린다 |
| `KOORM_MCP_READ_ROOTS` | (빈 값) | MCP 도구 `upload_local_path` · `attach_render` · `attach_cad` · `attach_cae_package` 가 읽을 수 있는 폴더(`:` 로 잇는 절대 경로 · 링크는 풀어서 본다 · 12-23). 밖이면 거절하고 **비우면 늘 거절한다**. 포털 챗의 덱 올리기는 포털 업로드 스테이징 폴더(포털 기동 환경의 `HWAX_UPLOAD_STAGING` · 기본 `~/.hwax/upload-staging`)를 여기 적어야 된다. 스모크 셋(`allops` · `deckops` · `figures`)과 `reports_smoke` 는 저장소의 `examples` 와 `build/scratch` 를 쓴다. 이 폴더 안의 파일은 경로를 아는 로그인한 사용자면 누구나 읽으므로 저장소 뿌리 · 홈 · 저장 루트는 적지 않는다(절대 경로만 · `/` 는 받지 않는다) |
| `KOORM_MCP_WRITE_ROOTS` | (빈 값) | MCP 도구 `save_result_to_path` 가 쓸 수 있는 폴더(같은 꼴). 비우면 거절한다 — 웹 콘솔에서 받는다(작으면 `download_result`) |
| `KOORM_MCP_MAX_DOWNLOAD_BYTES` | `5242880` | download_result가 인라인 반환할 최대 바이트 |

## Apptainer / 운영
| 변수 | 기본값 | 설명 |
|---|---|---|
| `KOORM_APPT_HOST_NET` | `0` | 1이면 인스턴스에 host 네트워크 강제(이 호스트는 rootless라 불가, 0 유지) |
| `KOORM_ADMIN_EMAIL` | `admin@kooremapper.local` | seed.sh 관리자 이메일 |
| `KOORM_ADMIN_PASSWORD` | `admin` | seed.sh 관리자 비밀번호(운영 시 변경) |
| `ALLOW_PLACEHOLDER_SECRETS` | `0` | 1이면 CHANGE_ME_ 가드 우회(throwaway 환경용) |

> **불일치 주의**: `POSTGRES_*` 와 `KOORM_DATABASE_URL` 의 사용자/비번/포트는 항상 일치해야 한다.
> 비번/포트를 바꾸면 `infra/data/postgres` 를 비우고(reset-db.sh) 재기동해야 새 initdb가 적용된다.
