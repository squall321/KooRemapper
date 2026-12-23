"""Application settings — loaded from environment / .env via pydantic-settings.

All KooRemapper-platform vars are prefixed `KOORM_` to avoid clashes with the
host environment. Defaults are dev-friendly; production overrides come from
infra/.env (rendered into the api instance by start.sh).
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# platform/backend/app/config.py -> platform/
_PLATFORM_ROOT = Path(__file__).resolve().parents[2]


# 안내 문구에 쓰는 **실제** 환경변수 이름. 문자열을 따로 적으면 접두사가 빠진 채 굳는다
# (실제로 그랬다 — 안내는 `MCP_PUBLIC_URL` 이라 했는데 읽히는 키는 KOORM_ 접두사가 붙은 쪽이다).
MCP_PUBLIC_URL_ENV = "KOORM_MCP_PUBLIC_URL"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="KOORM_",
        env_file=(_PLATFORM_ROOT / ".env", _PLATFORM_ROOT / "backend" / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- app ---
    app_name: str = "KooRemapper Platform"
    app_env: str = "development"  # development | production
    api_port: int = 8700
    mcp_port: int = 8701
    # 외부 클라이언트 안내용 MCP 공개 주소. **비우면 안내를 내지 않는다**(지어내지 않는다 — 요청서
    # REQUEST-deploy-fixes-20260919 ④). raw host:port 는 사외 PC 에서 안 닿고, X-Forwarded-Host 로
    # 만든 값은 실측 세 경로 중 둘이 틀렸다(포트 유실·내부 주소). 포털 경유면
    # https://<포털오리진:포트>/apps/kooremapper_mcp/mcp 가 정본이다.
    mcp_public_url: str = ""
    # 포털 오리진(끝 `/` 없이) — `/system/capabilities` 의 `intake.public_url` 을 짓는다(2026-11-17 · 결정 문서 D4). MCP 의
    # `upload_instructions` 도 같은 변수(KOORM_PUBLIC_BASE)를 읽는다. 비우면 null — 주소를 지어내지 않는다
    public_base: str = ""

    # --- database ---
    # asyncpg DSN, e.g. postgresql+asyncpg://koorm:pw@127.0.0.1:5436/koorm
    # 포트 5436 — 5433 은 Debian/Ubuntu 의 두 번째 시스템 PostgreSQL 클러스터가 쓴다.
    # 배정표: HWAXPortal/docs/PORT-MAP.md. 바꿀 때 platform/.env 의 POSTGRES_PORT 와 함께.
    database_url: str = "postgresql+asyncpg://koorm:koorm@127.0.0.1:5436/koorm"
    # 앱 접속(API · 워커)의 idle_in_transaction_session_timeout(초) — 트랜잭션을 연 채 잊은 접속을 DB 가 이만큼 뒤에 끊는다. 바뀐 것 목록의
    # 울타리가 그런 접속의 시작 시각에 멈춰 있는 시간의 상한이다(사용자 결정 「유휴 트랜잭션 30분 한도」 · changes/services.py 머리글).
    # 앱 접속에만 건다 — DB 전역 설정이 아니다(백업 pg_dump · psql 은 그대로). 0 이면 끈다(KOORM_DB_IDLE_IN_TXN_TIMEOUT_S).
    db_idle_in_txn_timeout_s: int = 1800

    # --- auth ---
    jwt_secret: str = "dev-insecure-change-me"
    jwt_algorithm: str = "HS256"
    jwt_access_ttl_min: int = 720  # 12h
    pat_default_expires_days: int = 90
    allow_signup: bool = True  # public /auth/signup enabled
    # HEAX Portal 게이트웨이 SSO 공유 시크릿 — HEAXHub gateway_shared_secret 와
    # 동일 값. 비우면 /auth/sso 비활성(404).
    heax_gateway_secret: str = ""

    # --- rate limiting (in-memory sliding window) ---
    ratelimit_enabled: bool = True
    ratelimit_login_per_min: int = 10
    ratelimit_signup_per_min: int = 5
    ratelimit_token_per_min: int = 20
    ratelimit_upload_per_min: int = 60
    # 덱 표(OData) — Excel · Power BI 는 표 하나를 쪽마다 차례로 부른다(카드 표는 이 수에 닿지 않는다 · 요소 398만 줄이면 1,350 쪽쯤이라 429 + Retry-After 로 쉬어 간다)
    ratelimit_odata_per_min: int = 600

    # --- storage / binary ---
    # Where uploaded/generated session files live (host path, bind-mounted).
    storage_dir: Path = _PLATFORM_ROOT / "storage"
    # The KooRemapper binary the runner executes (copied by CMake POST_BUILD).
    kooremapper_bin: Path = _PLATFORM_ROOT / "backend" / "bin" / "KooRemapper"
    # 진단 번들이 서버 줄을 골라낼 API 인스턴스 로그 폴더. 비우면
    # `~/.apptainer/instances/logs/<host>/<user>` 를 훑는다 — 컨테이너에서 홈이 안 보이는 배치는
    # 이 값을 준다(KOORM_INSTANCE_LOG_DIR).
    instance_log_dir: str = ""
    # Per-job wall-clock timeout (seconds).
    job_timeout_sec: int = 1800
    # Concurrent runner workers.
    worker_concurrency: int = 4
    # job 자식 앞에 붙이는 실행기(launcher) 명령 한 줄. `shlex.split` 으로 나눈다. 비우면 지금처럼 바이너리를
    # 이 프로세스의 자식으로 바로 띄운다. 값이 있으면 `<실행기…> --job-id <id> --kind <연산> -- <바이너리> <argv…>`
    # 로 띄우고, 노드 선택 · 원격 실행 · 남은 프로세스 정리는 실행기가 한다(KOORM_JOB_LAUNCHER).
    # ⚠ 이 값은 잡마다 env_snapshot 에 그대로 남는다 — 실행기의 비밀은 인자가 아니라 파일로 준다.
    job_launcher: str = ""
    # 실행기를 쓸 때, 시간 초과에 SIGTERM 을 보낸 뒤 SIGKILL 까지 기다리는 초. 실행기가 원격 job 을 끝내고
    # 나올 틈이다 — 바로 죽이면 원격이 아직 쓰는 파일을 출력으로 등록한다(KOORM_JOB_TERM_GRACE_SEC).
    job_term_grace_sec: int = 5
    # 작업 프로그램은 제 세션 폴더만 쓰고, 세션 폴더 · 프로그램 폴더 · 시스템 라이브러리만 읽는다(`runner/confine.py`). 그 밖에 읽혀야 하는
    # 폴더가 있으면 `:` 로 이어 적는다 — 예: KOOREMAPPER_GMSH 래퍼가 부르는 gmsh 의 설치 폴더(KOORM_CONFINE_READ_ROOTS).
    confine_read_roots: str = ""
    # Max single-file upload size (MB) — 전송(멀티파트) 상한. .gz 는 이 압축 크기에 걸린다.
    max_upload_mb: int = 512
    # 리포트 HTML 압축 해제 후 상한 (MB) — .gz 를 서버가 풀 때의 크기 가드(zip-bomb·메모리 보호).
    # 대용량(GB) 리포트는 .gz 로 올리면 전송은 작고 여기서만 크기를 본다. 필요 시 KOORM_MAX_REPORT_MB.
    max_report_mb: int = 2048
    # 온톨로지 꾸러미(`*.ontology.json`) 크기 상한(MB) — 푼 뒤 크기. 정의 꾸러미는 수십 KB ~ 수 MB 라 넘는 것은 거의 압축 폭탄이다
    # (리포트 한도 2,048 MB 를 쓰던 때 29 KB 올림이 메모리 742 MB 를 썼다 — 사용자 결정 12-03 D9). KOORM_MAX_ONTO_PACKAGE_MB.
    max_onto_package_mb: int = 64

    # --- 레시피 샌드박스(docs/01-plan/features/recipes-1026.plan.md) ---
    # LLM 이 올린 분석 함수를 격리해서 돌릴 때의 상한. 이 박스는 earlyoom 이 가용 6% 아래면 남의
    # 프로세스를 죽이므로(box-earlyoom-collateral) 메모리 상한은 선택이 아니다.
    recipe_sandbox_mem_mb: int = 2048          # RLIMIT_AS — 가상 메모리 상한
    recipe_sandbox_fsize_mb: int = 32          # RLIMIT_FSIZE — 결과·로그 파일 하나당 상한
    recipe_selftest_timeout_sec: int = 60      # 제안 때 자기 시험(API 안에서 바로)
    recipe_run_timeout_sec: int = 180          # 실데이터 실행(플랫폼 잡)
    recipe_selftest_concurrency: int = 2       # API 안에서 동시에 도는 자기 시험 수
    recipe_result_cap_kb: int = 256            # DB 에 담는 결과 상한(넘으면 앞부분 + 산출 파일)
    recipe_stdout_cap_kb: int = 32             # 실행 기록에 담는 stdout 꼬리 상한
    # 등록된 레시피를 파일로 내보내는 자리(기동 때 리포 씨앗 platform/recipes 와 함께 읽어 들인다). 비우면 데이터 뿌리 아래 —
    # `recipe_export_path`. 상대값이면 platform/ 기준. ★리포의 추적 폴더(platform/recipes)에 쓰지 않는다 — 추적 밖 새 폴더를
    # 포털 update 의 `git stash -u` 가 쓸어 갔다(포털 요청 R-09 · 사용자 「데이터 뿌리 아래로」, 2026-11-25).
    recipe_export_dir: str = ""

    # --- 자동 파이프라인(포털 계약 v1.1 · 계획 docs/01-plan/features/auto-pipeline-1127.plan.md) ---
    # 게이트웨이 서비스 계정(쉼표로 여럿) — 이 사용자가 부르면 auto_* 에서만 모든 세션 · 리포트를 본다(사용자 결정 11-27
    # 「auto_* 만 모두 읽기」). 비우면 아무도 아니다 — 서비스 계정도 자기 것 · 공개 세션만 본다.
    auto_service_emails: str = ""
    # 전각도 낙하 제출 계정 — 실행 세션 · 잡 · 리포트의 주인이고 KooSlurm 위임은 이 사람 명의다. 비우면 제출 신원이 없다
    # (auto_profiles 의 service_identity false · auto_submit 은 permission — 운영이 계정을 정한다, 사용자 결정 11-27).
    auto_submit_email: str = ""
    # 공유 폴더(KooSlurm SH-01 · 02)가 풀려 업로드 덱을 계산 노드가 읽을 수 있으면 참으로 — 거짓이면 auto_check 가 infra 로 막는다.
    auto_drop_infra_ready: bool = False
    # 바뀐 것 목록(GET /changes)의 울타리 — 시작 시각을 볼 수 없는 DB 세션(다른 롤 · 활동 수집 꺼짐)이 있으면 최근 이 초의 사건을 미룬다.
    # 앱의 가장 긴 쓰기 트랜잭션보다 길어야 빠지는 것이 없다(changes/services.py 머리글). 이 배포는 롤이 하나라 보통 쓰이지 않는다.
    changes_max_txn_age_s: int = 3600

    # --- stcx(356대 클러스터) 전각도 낙하 — 게이트웨이 MCP 경유 ---
    # **파일을 나른다.** cae00 `/data` 와 stcx `/data` 는 다른 저장소다 — 같은 경로를 보지
    # 않으므로 제출 전에 stcx 대시보드(:5010)의 청크 업로드로 덱을 올려야 한다.
    # 아래 넷 중 **하나라도 비면 이 작업은 꺼진 것**이고, 제출은 조용히 성공하지 않고
    # 명시적으로 실패한다. 경로·주소·IP 는 박스마다 다르므로 코드에 기본값을 박지 않는다.
    gateway_mcp: str = "http://127.0.0.1:9110/mcp"
    gateway_pat: str = ""
    # 반입 API 주소(터널). 예 `http://127.0.0.1:15010` — 끝의 `/` 는 있어도 없어도 된다.
    stcx_backend_url: str = ""
    # 헤드노드의 작업 루트. 잡마다 `<root>/<DynaForge job id>` 로 갈라 쓴다.
    stcx_work_root: str = ""
    # LS-DYNA 라이선스 서버 IPv4. 받는 쪽 스키마가 IPv4 꼴만 받는다.
    stcx_lstc_ip: str = ""
    # 외부 잡 상태를 다시 보기까지의 간격(초). 시간 단위 잡이라 짧게 두드리지 않는다.
    # 처음엔 자주, 그다음 늘린다 — _next_poll_delay 가 이 둘 사이를 지수로 오간다.
    stcx_poll_min_sec: int = 30
    stcx_poll_max_sec: int = 600

    # --- 후처리 예약(7-1) — KooSlurm 귀환 매니페스트를 기다려 리포트를 예약자 명의로 반입 ---
    # 주소는 위 `stcx_backend_url` 을 **같이 쓴다.** 덱 업로드(`/api/v2/files/upload/*`)와 잡 REST
    # (`/api/jobs/<id>/files/download`)는 같은 대시보드(backend_5010)에 있다 — 둘로 두면 어긋난다.
    # 신원 — 잡 소유자의 kst_ 를 KooSlurm **위임 창구**(`<stcx_backend_url>/api/auth/sso`, 같은 대시보드)에서 그때그때
    # 받는다(사용자 결정 10-29 — 토큰을 도구 인자로 나르면 포털 절차 원장 · 챗 문맥에 남는다). 게이트웨이 per_user_sso 와
    # 같은 규격이고, 값은 KooSlurm 쪽 `HEAX_GATEWAY_SECRET` 과 같아야 한다. 비면 후처리 예약은 「구성 안 됨」 으로 실패한다.
    kooslurm_sso_secret: str = ""
    # stcx 덱 올리기(`/api/v2/files/upload/*`)를 잡 소유자의 위임 토큰(kst_ — 위 위임 창구)으로 한다. KooSlurm 대시보드 SSO 를 켜면
    # 이름 없는 올리기가 401 이 된다 — 그때 함께 켠다(사용자 결정 12-03 D5 「사용자 위임 토큰」 · 지어 두고 꺼 둔다).
    # KOORM_STCX_UPLOAD_DELEGATED.
    stcx_upload_delegated: bool = False
    # stcx 로 나가는 잡(invocation external · 후처리 예약은 빼고)을 만들 때 요청자의 플랫폼 권한 `plat:smarttwin` 을 본다 — 게이트웨이가
    # 서명해 싣는 두 장(X-Heax-User-Plat · X-Heax-Plat-Proof)이 없거나 틀리면 막고 막은 기록을 잡으로 남긴다(사용자 결정 12-03 D6
    # 「지어 두고 스위치 끔」). 게이트웨이 KOORM_SEND_PLAT 를 먼저 켜 두 장이 오는 것을 본 뒤 켠다 — 먼저 켜면 MCP · 웹 콘솔 제출이 모두
    # 막힌다(웹 콘솔은 이 권한을 받지 않는다). 자동 파이프라인(auto_submit)은 이 관문 밖이다 — 잡 만들기 라우트를 거치지 않고 제출 계정
    # (auto_submit_email — 서비스 신원) 명의로 잡을 내며, 막지 않는 것을 문서로 둔다(사용자 결정 12-03 「자동 파이프라인은 빼고 문서로」).
    # KOORM_STCX_REQUIRE_PLAT.
    stcx_require_plat: bool = False
    # 매니페스트를 기다리는 기한(일). 지나면 잡을 실패로 닫는다.
    postprocess_wait_days: int = 7
    # KooSlurm 호출 한 번의 상한(초). 리포트 내려받기에는 읽기 사이 간격으로 걸린다.
    kooslurm_timeout_sec: float = 30

    # --- SP 허브 코어 API (과제·개발모델 기준정보 수신) ---
    # **받기만 한다.** 과제의 정본은 허브다 — 우리 화면에서 고치면 다음 받기가 덮어쓰고
    # 그 사실은 고친 사람에게 안 보인다(SP `ontology/managed.py`).
    # 주소가 비면 수신은 **꺼진 것**이고, 조용히 성공하지 않고 명시적으로 실패한다.
    sp_core_url: str = ""          # 예 `https://<허브>/api` — 끝의 `/` 는 있어도 없어도 된다
    sp_core_token: str = ""        # `core:read` 범위 PAT. `.env` 에 둔다(§7 ④)
    # 받을 타입(쉼표). 기본은 **쓰는 것 셋**이다 — 공개 35종을 다 받지 않는다(KR-06). 공개 안 된
    # 타입이 끼어도 **거절하지 않고 건너뛰며 알린다**(응답 `skipped`). 비우면 공개된 것 전부.
    sp_core_types: str = "plm_project,plm_task,plm_model"
    # 한 쪽에 몇 건을 받나. 허브가 더 작게 줄 수 있다 — 그때는 허브가 준 `next` 를 따른다.
    sp_core_page_size: int = 500
    # 주기 수신 간격(초). **0 이면 주기 수신만 끈다**(기능 자체는 `ontology` 가 정한다).
    # 기본을 시간 단위로 두는 이유 — 주소·토큰을 넣은 사람이 **간격까지 또 설정해야 하면**
    # 그 둘째를 잊는다. 주소·토큰이 없으면 어차피 안 돈다(`plm_sync.enabled()`).
    sp_core_sync_sec: int = 3600
    # 주 1회 처음부터 다시 받기(일) — 지시서 기본안(10-30 사용자 「권장」). 증분은 지운 것을 `deleted` 로 알려 주지만,
    # 토큰 범위가 바뀌었거나 오래 안 받은 것은 부재 대조로만 안다(규칙 7). 0 이면 끈다.
    sp_core_full_every_days: int = 7
    # 과제·개정(온톨로지) 기능 스위치. **비우면 있는 것으로 정한다** — 주소·토큰이 둘 다
    # 있으면 켜고 없으면 끈다. 포탈이 옵션으로 `1`/`0` 을 내려 주면 그 값이 이긴다.
    # 판정은 `app/shared/features.py` 한 곳에서 한다(두 곳에서 하면 화면과 API 가 갈린다).
    ontology: str = ""

    # --- AI Data Hub (시뮬레이션 리포트 등재 대상) ---
    # 비우면 publish-datahub 비활성(400). 기본은 호스트 네트워크 공유 인스턴스.
    datahub_url: str = "http://127.0.0.1:8001"

    # --- ReportArchive pull 연동 ---
    # 목록 응답의 file_url 에 쓸 외부 베이스 URL. 비우면 요청의 base_url 을 쓴다.
    # 포탈 서브패스(/apps/kooremapper) 뒤라 내부 base 와 다르면 여기에 외부 URL 을 넣는다.
    analysis_public_base_url: str = ""
    # 이 DynaForge 인스턴스 식별자(예: "dynaforge-cae00"). 여러 DynaForge → 하나의
    # ReportArchive 로 모을 때 각 결과가 어느 인스턴스에서 왔는지 표시한다(provenance).
    # run_key 자체는 ULID 라 전역 유일하므로 여기 값은 표시·그룹핑용이고 dedup 엔 안 쓴다.
    # 한 번 정하면 안정적으로 유지한다(바꾸면 site 표시만 바뀌고 run_key 는 그대로).
    analysis_site_id: str = ""

    # --- CORS ---
    cors_origins: str = "http://localhost:5273,http://127.0.0.1:5273"

    # --- frontend (combined deploy, optional) ---
    serve_frontend_dist: Path | None = None

    # --- 부품 찾기 LLM 보조(같은 그룹 보기 D · 사용자 결정 12-02 「사전 + LLM 보조」) ---
    # OpenAI 꼴 `/v1` 주소(끝에 /chat/completions 를 붙인다). 비면 꺼진 것이다 — 부품 찾기는 사전 · 흐린 일치만으로 돈다.
    # 운영 주소는 포털 LLM 풀(update-all 1i)이 관리하는 사본이다 — 풀을 켜면 라우터 주소로 바뀐다. 키는 비어도 된다(vLLM 이 키를 안 받으면).
    llm_base_url: str = ""
    llm_model: str = ""
    llm_api_key: str = ""
    llm_timeout_s: float = 20.0

    # --- 3D 뷰어 표면(같은 그룹 보기 B — 바이너리 `surfmesh` 를 API 에서) ---
    # 파트별 경계면 상한(삼각형) — 넘으면 auto 가 겉면(전체 자유면)으로 넘어간다. 400만 삼각형 ≈ .bin 80 ~ 100 MB(브라우저가 받는 크기).
    # 실측(12-02): 권취 배터리 418만 요소 덱은 파트별 1,081만 · 겉면 574만, 295만 요소 덱은 층이 절점을 나누지 않아 둘 다 785만 —
    # 둘 다 겉면 상한도 넘는다(413). 그런 덱은 뷰어가 파트 표(파일 메타)로 부품부터 고르게 하고 고른 파트만 받는다(pids).
    surface_mesh_max_triangles: int = 4_000_000
    surface_mesh_outer_max_triangles: int = 4_000_000
    surface_mesh_timeout_s: int = 300
    # 표면 · 단면 캐시(<storage>/.cache) 상한 MB — 새로 쓴 뒤 넘으면 오래 안 쓴 것부터 지운다(지워도 다음에 다시 만든다)
    surface_mesh_cache_mb: int = 5000

    # --- 덱 내용 OData(app/modules/odata) ---
    odata_page_size: int = 5000                # 한 쪽 줄 수(받는 쪽이 Prefer: odata.maxpagesize 로 더 작게 할 수 있다)
    odata_query_timeout_s: float = 20.0        # 질의 하나의 상한 — 넘으면 멈추고 504

    @property
    def is_development(self) -> bool:
        return self.app_env.lower() == "development"

    @property
    def environment(self) -> str:
        """게이트웨이 낱말(GW-05) — development → dev · production → prod · 그 밖 unknown(2026-11-17 · 결정 문서 D5 ·
        DF-15 의 environment 칸을 앞당겼다). 리스크 앱도 같은 낱말로 싣는다."""
        return {"development": "dev", "production": "prod"}.get(self.app_env.strip().lower(), "unknown")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def frontend_dist_path(self) -> Path | None:
        # Treat empty/"." (pydantic coerces "" → Path(".")) as "not configured".
        p = self.serve_frontend_dist
        if p is None or str(p) in ("", "."):
            return None
        return p

    @property
    def recipe_export_path(self) -> Path:
        """등록된 레시피를 파일로 내보내는 절대 경로. 적었으면 그것(상대값이면 platform/ 기준), 비우면 데이터 뿌리
        `<HWAX_DATA_ROOT|/data>/svc/kooremapper/recipes`(storage 와 같은 부모 — 기동 스크립트가 그 폴더를 컨테이너에 바인드한다) —
        **쓸 수 있을 때만**. 그 자리가 없거나 못 쓰면 storage 아래 `.recipes` 다.
        (11-26 운영 노드 — 컨테이너에 데이터 뿌리가 없고 리포 묶음은 읽기 전용이라 예전 마지막 자리 `platform/infra/data/recipes` 를
        못 만들어 내보내기가 실패했다. 쓸 수 있는 묶음은 storage 하나였고, 운영은 같은 자리를 KOORM_RECIPE_EXPORT_DIR 로 주었다.)"""
        if self.recipe_export_dir:
            p = Path(self.recipe_export_dir)
            return p if p.is_absolute() else (_PLATFORM_ROOT / p)
        root = Path(os.environ.get("HWAX_DATA_ROOT") or "/data")
        if not root.is_absolute():
            root = Path("/data")          # 기동 스크립트와 같은 규칙(start.sh — 상대값이면 /data)
        svc = root / "svc" / "kooremapper"
        recipes = svc / "recipes"
        here = recipes if recipes.exists() else svc      # 있으면 그 폴더에, 없으면 만들 부모에 쓸 수 있어야 한다
        if here.is_dir() and os.access(here, os.W_OK):
            return recipes
        return Path(self.storage_dir) / ".recipes"

    @property
    def auto_service_email_set(self) -> frozenset[str]:
        return frozenset(e.strip().lower() for e in (self.auto_service_emails or "").split(",") if e.strip())

    @property
    def recipe_seed_path(self) -> Path:
        """리포에 추적되는 씨앗 레시피(platform/recipes) — 기동 때 내보낸 것과 함께 읽는다. 여기에는 쓰지 않는다."""
        return _PLATFORM_ROOT / "recipes"

    def model_post_init(self, _ctx) -> None:
        # In production, refuse to run with the dev placeholder secrets.
        if not self.is_development:
            insecure = []
            if self.jwt_secret == "dev-insecure-change-me":
                insecure.append("KOORM_JWT_SECRET")
            if "koorm:koorm@" in self.database_url:
                insecure.append("KOORM_DATABASE_URL (default password)")
            if insecure:
                raise RuntimeError(
                    "Refusing to start in production with default secrets: "
                    + ", ".join(insecure)
                )

    def __repr__(self) -> str:  # never leak secrets in logs/tracebacks
        return (
            f"Settings(app_env={self.app_env!r}, api_port={self.api_port}, "
            f"jwt_secret=***, database_url=***, storage_dir={self.storage_dir})"
        )

    __str__ = __repr__


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
