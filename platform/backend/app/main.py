"""FastAPI application factory for the KooRemapper Platform backend.

Deployment shapes:
  1. Independent  : only /api/* exposed; frontend hosted separately (Vite/web instance).
  2. Combined     : KOORM_SERVE_FRONTEND_DIST points at frontend/dist; this app
                    also serves the SPA with a fallback route.
"""
from __future__ import annotations

import asyncio
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.database import end_request_transaction
from app.modules import register_routers
from app.runner import confine
from app.shared.errors import register_exception_handlers
from app.shared.inflight import UploadCounter, uploads_in_flight
from app.shared.logctx import reset_correlator, sanitize, set_correlator, setup_logging
from app.shared.security_headers import SecurityHeaders

# ⚠ `basicConfig(level=INFO)` 이던 자리다. 그 포맷에는 **시각이 없어서** "14:30 에 실패했다" 를
# 로그와 맞출 수 없었다(진단 체계, context-notes 28). 상관자도 여기서 들어간다.
setup_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    logger.info(
        "Starting %s (%s) — bin=%s storage=%s",
        settings.app_name,
        settings.app_env,
        settings.kooremapper_bin,
        settings.storage_dir,
    )
    if not settings.kooremapper_bin.exists():
        logger.warning(
            "KooRemapper binary not found at %s — build with "
            "-DKOOREMAPPER_PLATFORM_BIN=platform/backend/bin",
            settings.kooremapper_bin,
        )
    if not confine.kernel_abi():
        logger.warning("이 커널에는 Landlock 이 없습니다 — 작업 프로그램을 세션 폴더에 가두는 것이 경로 검사뿐입니다(runner/confine.py)")
    if n := await asyncio.to_thread(confine.sweep_tmp):
        logger.info("끝나지 못한 작업의 임시 폴더 %d개를 치웠습니다", n)
    from app.worker.runner_loop import start_worker, stop_worker

    # git 으로 들어온 씨앗(platform/recipes/*)과 데이터 뿌리에 내보낸 등록 레시피를 DB 에 없으면 넣는다 — 배포 없이 다른 박스에서도 뜬다.
    # 실패해도 기동은 막지 않는다(표가 아직 없거나 DB 가 늦게 뜰 수 있다).
    try:
        from app.database import SessionLocal
        from app.modules.recipes import services as recipe_svc

        async with SessionLocal() as _db:
            n = await recipe_svc.load_exported(_db)
        if n:
            logger.info("loaded %d recipe version(s) from %s · %s", n, settings.recipe_seed_path,
                        settings.recipe_export_path)
    except Exception:  # noqa: BLE001
        logger.warning("recipe export load skipped", exc_info=True)

    start_worker()
    yield
    try:
        await asyncio.wait_for(stop_worker(), timeout=3.5)
    except asyncio.TimeoutError:
        logger.warning("worker did not stop within 3.5s — forcing shutdown")
    logger.info("Shutting down %s", settings.app_name)


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
        # 요청의 DB 세션을 응답 본문을 보내기 전에 닫는다 — 느린 받는 쪽이 트랜잭션을 쥐고 바뀐 것 목록을 묶지 않게(app/database.py)
        dependencies=[Depends(end_request_transaction, scope="function")],
    )

    _configure_cors(app)
    _install_correlator(app)
    app.add_middleware(UploadCounter)          # 진행 중 올리기 수 — /api/health 의 uploads_in_flight(재기동이 기다린다)
    # 보안 머리 — 마지막에 더해 사용자 미들웨어 가운데 가장 바깥이다(CORS · 상관자가 만든 응답에도 걸린다). 허브 게이트웨이는 nginx 를 거치지
    # 않으므로 여기 한 곳에 건다(보안 검토 R3 · 사용자 결정 12-12 — app/shared/security_headers.py)
    app.add_middleware(SecurityHeaders)
    register_exception_handlers(app)
    register_routers(app)

    @app.get("/api/health", tags=["health"])
    async def health(response: Response) -> dict:
        # 기존 네 칸은 그대로 둔다 — 소비자(supervisor.sh·start.sh·nginx)는 상태코드만 보지만
        # 칸 이름을 바꾸면 조용히 깨질 수 있는 자리다. **더하기만** 한다.
        #
        # 리비전·해시를 왜 여기 싣나 — 게시본이 21커밋 뒤에 멈춰 있었는데 **밖에서 볼 방법이
        # 없었다.** 바이너리는 넷이 다 `version 1.8.0` 만 찍는다. 출처는 배포가 내려놓은
        # bin/BUILD_INFO.txt 하나다(런타임에 git 을 부르지 않는다 — 폐쇄망에 git 실행 파일이 없다).
        from app.runner.gmsh_probe import probe as gmsh_probe
        from app.shared.buildinfo import build_info

        # 파일 · 하위 프로세스를 보는 확인은 이벤트 루프 밖에서 — 헬스가 비동기가 된 것은 아래 DB 핑 때문이다.
        info = await asyncio.to_thread(build_info, settings.kooremapper_bin)
        # gmsh 가용 여부 — `meshfix` 는 이것 없이는 못 돈다(P1-9).
        # ⚠ 경로와 거절 목록은 **싣지 않는다.** 이 엔드포인트는 인증 없이 열린다 —
        # 배치 구조를 밖에 알릴 이유가 없다. 그 둘은 잡 거절 메시지로 (인증된) 사용자에게 간다.
        _g = await asyncio.to_thread(gmsh_probe, settings.kooremapper_bin)
        # DB 핑 — 종전엔 DB 가 죽어도 200 이라 감독자 · 게이트웨이 · 포털 update-all 의 헬스게이트가 못 잡았다(10-17 ~ 10-18 18시간 —
        # HWAX 포털 수정 제안서 K1 ③). 죽었으면 503 이고 칸 이름은 그대로 둔다(더하기만). 감독자는 이 503 으로 API 를 다시 띄우지 않는다.
        db = await _db_ping()
        if not db["ok"]:
            response.status_code = 503
        return {
            "success": db["ok"],
            "data": {
                "status": "ok" if db["ok"] else "degraded",
                "database": db,
                "env": settings.app_env,
                "name": settings.app_name,
                "binary_present": settings.kooremapper_bin.exists(),
                **info,
                "gmsh": {"available": _g["available"], "version": _g["version"]},
                # 진행 중 올리기 — stop · 재기동 스크립트가 0 이 될 때까지 기다린다(운영 11-26 · `app.shared.inflight`)
                "uploads_in_flight": uploads_in_flight(),
            },
            "message": None if db["ok"] else "database 가 응답하지 않습니다",
            "errors": None,
        }

    _mount_frontend_if_configured(app)
    return app


_DB_PING_TIMEOUT_S = 3.0


async def _db_ping() -> dict:
    """DB 에 SELECT 1 — {"ok": True} 또는 {"ok": False, "error": 예외 이름}. /api/health 는 인증 없이 열리므로 주소 · 메시지는 싣지
    않는다(예외 이름만 — 'ConnectionRefusedError' 면 postgres 가 내려간 것이다). 한도를 넘기면 TimeoutError 다."""
    from sqlalchemy import text

    from app.database import engine

    async def _q() -> None:
        async with engine.connect() as c:
            await c.execute(text("SELECT 1"))

    try:
        await asyncio.wait_for(_q(), _DB_PING_TIMEOUT_S)
        return {"ok": True}
    except Exception as exc:  # noqa: BLE001 — 핑 실패는 헬스의 답이지 오류가 아니다
        return {"ok": False, "error": type(exc).__name__}


def _configure_cors(app: FastAPI) -> None:
    # Auth is via the Authorization: Bearer header (not cookies), so credentials
    # are not needed — which lets us safely keep a wildcard fallback in dev
    # (wildcard + allow_credentials is rejected by browsers and unsafe).
    origins = settings.cors_origin_list
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins if origins else ["*"],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
        # 브라우저는 목록에 없는 응답 헤더를 스크립트에 **안 보여 준다.** 상관자를 화면에서
        # 읽어 사용자가 넘기게 하려면 이것이 있어야 한다(같은 오리진이면 없어도 되지만,
        # 개발에서는 프런트가 다른 포트다).
        expose_headers=["X-Request-Id"],
    )


def _install_correlator(app: FastAPI) -> None:
    """요청마다 상관자를 세우고, 요청 한 줄을 **우리가** 찍는다.

    ⚠ uvicorn 의 접근 로그에는 시각이 없고 포맷을 바꾸려면 `--log-config` 가 필요한데, 그 명령줄은
    `api.def` 의 `%runscript` 에 있고 **SIF 에 구워진다.** 그래서 한 줄을 우리가 찍는다 — 어차피
    상관자를 들고 있는 쪽이 우리다.

    ⚠ `/api/health` 는 찍지 않는다. 감독자가 분당 폴링해서 그 줄만 1,461개였다(실측).
    """

    @app.middleware("http")
    async def _correlate(request: Request, call_next):
        corr = sanitize(request.headers.get("x-request-id") or "")
        # ⚠ contextvar **와** `request.state` 둘 다에 둔다. 라우트가 터지면 이 미들웨어의 응답
        # 후처리가 아예 안 돌고 `finally` 가 먼저 돌아 contextvar 는 이미 `-` 다 — 그때
        # `ServerErrorMiddleware`(우리보다 바깥) 아래의 에러 핸들러가 읽을 자리가 필요하다.
        request.state.correlator = corr
        token = set_correlator(corr)
        t0 = time.perf_counter()
        try:
            response = await call_next(request)
            path = request.url.path
            if path != "/api/health":
                logger.info(
                    "%s %s -> %s in %.0fms",
                    request.method, path, response.status_code,
                    (time.perf_counter() - t0) * 1000,
                )
            # 실패 응답에도 붙는다 — 사용자가 이 값을 넘기면 서버 줄을 바로 찾을 수 있다.
            response.headers["X-Request-Id"] = corr
            return response
        except Exception:
            # 여기로 오면 위 요청 줄이 안 찍힌다. 최소한 **실패했다는 한 줄**은 남긴다 —
            # 헤더는 이 자리에서 붙일 수 없으므로(응답이 아직 없다) 에러 핸들러가 붙인다.
            logger.warning(
                "%s %s -> 예외 in %.0fms",
                request.method, request.url.path, (time.perf_counter() - t0) * 1000,
            )
            raise
        finally:
            reset_correlator(token)


def _mount_frontend_if_configured(app: FastAPI) -> None:
    dist_path: Path | None = settings.frontend_dist_path
    if dist_path is None or not dist_path.exists():
        return

    assets_dir = dist_path / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    index_file = dist_path / "index.html"
    # HEAX 포탈 프록시(/apps/kooremapper/) 경유 요청용 index — base 가 서브패스로
    # 구워진 빌드. 게이트웨이 헤더 존재로 판별한다 (build-frontend.sh 가 생성).
    portal_index = dist_path / "index.portal.html"

    def _index_for(request: Request) -> FileResponse:
        if portal_index.is_file() and request.headers.get("x-heax-gateway-secret"):
            return FileResponse(portal_index)
        return FileResponse(index_file)

    @app.get("/", include_in_schema=False)
    def _serve_index(request: Request) -> FileResponse:
        return _index_for(request)

    @app.get("/{full_path:path}", include_in_schema=False)
    def _spa_fallback(full_path: str, request: Request):
        if full_path.startswith("api/"):
            return JSONResponse(
                {"success": False, "data": None,
                 "message": f"API endpoint not found: /{full_path}", "errors": None},
                status_code=404,
            )
        # ★dist 밖은 내주지 않는다(12-12 긴급 고침 · 보안 검토 R1). full_path 는 uvicorn 이 %XX 만 푼 글이라 `%2F` 는 `/` 가 되고
        #   점 마디(..)는 아무도 정리하지 않으며, `/` 로 시작하면 pathlib 이 앞(dist)을 버린다 — `/%2Fetc%2Fhostname` · `//etc/hostname` ·
        #   `/../../x` 가 dist 밖 파일을 냈다(06-17 부터). 뿌리와 후보를 둘 다 풀어(resolve — 링크까지) dist 안 파일일 때만 내고 아니면
        #   index 다(저장소의 `storage.resolve_within` · `abs_path` 와 같은 검사). NUL 이 든 길은 풀기가 ValueError, 너무 긴 이름은 stat 이
        #   OSError 다 — 파일이 아니므로 index.
        try:
            root = dist_path.resolve()
            candidate = (root / full_path).resolve()
            if candidate.is_relative_to(root) and candidate.is_file():
                return FileResponse(candidate)
        except (OSError, ValueError, RuntimeError):
            pass
        return _index_for(request)

    logger.info("Serving frontend dist from %s", dist_path)


app = create_app()
