# 오류를 밖으로 내보내는 꼴 — 표준 봉투 예외 처리기 · 응답과 원장에 싣는 짧은 오류 글(short_error)
"""Centralized exception handlers — every error returns the standard envelope.

⚠ 상관자를 **contextvar 가 아니라 `request.state` 에서** 읽는다. 이유를 적어 둔다 —
`@app.exception_handler(Exception)` 은 Starlette 이 `ServerErrorMiddleware` 로 옮겨 달며, 그것은
사용자 미들웨어보다 **바깥**이다. 그래서 라우트가 터지면 (1) 상관자 미들웨어의 응답 후처리가
아예 실행되지 않아 `X-Request-Id` 헤더가 안 붙고, (2) 그 미들웨어의 `finally` 가 먼저 돌아
contextvar 가 이미 `-` 로 돌아간 뒤에 이 핸들러가 로그를 찍었다. 실측 — `/boom` 이 500 을 낼 때
헤더는 `None` 이고 로그는 `ERROR app.shared.errors [-] Unhandled error` 였다. **상관자가 필요한
바로 그 경우에 상관자가 없었다.** `request.state` 는 미들웨어가 요청 진입 때 채우므로 살아 있다.
"""
from __future__ import annotations

import logging
import math
import re

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import StatementError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.shared.logctx import NONE
from app.shared.responses import fail
from app.shared.security_headers import COMMON_HEADERS

logger = logging.getLogger(__name__)


def correlator_of(req: Request) -> str:
    """이 요청의 상관자. 미들웨어가 `request.state` 에 넣어 둔다."""
    try:
        return getattr(req.state, "correlator", NONE) or NONE
    except Exception:
        return NONE


def _with_corr(headers: dict | None, corr: str) -> dict:
    """응답에 `X-Request-Id` 를 싣는다 — 사용자가 넘길 수 있는 유일한 끈이다."""
    out = dict(headers or {})
    out.setdefault("X-Request-Id", corr)
    return out


def _finite(obj):
    """JSON 으로 쓸 수 없는 수(inf · nan)를 글로 — 오류 글에 되돌려 싣는 받은 값용."""
    if isinstance(obj, float) and not math.isfinite(obj):
        return str(obj)
    if isinstance(obj, dict):
        return {k: _finite(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_finite(v) for v in obj]
    return obj


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(StarletteHTTPException)
    async def _http_exc(req: Request, exc: StarletteHTTPException):
        # preserve headers (e.g. Retry-After / X-RateLimit-* from 429, WWW-Authenticate from 401)
        corr = correlator_of(req)
        return fail(str(exc.detail), status_code=exc.status_code,
                    headers=_with_corr(getattr(exc, "headers", None), corr))

    @app.exception_handler(RequestValidationError)
    async def _validation_exc(req: Request, exc: RequestValidationError):
        corr = correlator_of(req)
        # 오류 항목은 받은 값(`input`)을 되돌려 싣는다 — 본문의 Infinity · NaN 이 그대로 실리면 JSON 으로 못 써 422 대신 500 이
        # 났다(2026-11-22 · 캠페인 건강 수치 시험). 유한하지 않은 수는 글로 바꿔 싣는다
        return fail("요청 형식이 올바르지 않습니다.", status_code=422, errors=_finite(exc.errors()),
                    headers=_with_corr(None, corr))

    @app.exception_handler(Exception)
    async def _unhandled(req: Request, exc: Exception):
        corr = correlator_of(req)
        # ⚠ 상관자와 **경로·메서드**를 함께 적는다. 이 핸들러가 도는 경우에는 상관자 미들웨어의
        # 요청 줄이 찍히지 않으므로(위 주석), 이 한 줄이 그 실패의 유일한 기록이다.
        logger.exception("Unhandled error [%s] %s %s", corr, req.method, req.url.path)
        # 보안 머리도 여기서 — 이 응답은 보안 머리 미들웨어보다 바깥에서 나간다(위 머리글 · app/shared/security_headers.py)
        return fail(
            "서버 내부 오류가 발생했습니다. 진단 번호 %s 를 알려 주십시오." % corr,
            status_code=500,
            headers=_with_corr(COMMON_HEADERS, corr),
        )


# ── 응답 · 원장에 싣는 짧은 오류 글 ───────────────────────────────────────────────
# 코어 다리(reports/bridges.py)에서 처음 썼고, 과제 잇기(ontology) · 7-1 스캔이 두 번째 · 세 번째 소비자라 여기로 옮겼다(재검토 11-12).
# `bridges.short_error` 는 이것을 다시 내보낸다(부르는 쪽이 그대로 쓴다).

# 응답 · 원장에 싣지 않는 줄(드라이버 오류가 아닌 것의 한 줄을 고를 때) — SQL 문 · 매개변수 · DETAIL(값이 든다) · 배경 링크 · autoflush 안내
_NOISE = ("[SQL", "[parameters", "DETAIL:", "(Background on this error", "(raised as a result of Query-invoked autoflush")


def _driver_error(exc: BaseException) -> tuple[str | None, str] | None:
    """드라이버(DB)가 준 오류면 (SQLSTATE 코드, 뜻 — 드라이버 예외 이름), 아니면 None.

    SQLAlchemy 가 감싼 것(`StatementError.orig` — asyncpg 어댑터는 `sqlstate` 와 원래 asyncpg 예외(`__cause__`)를 단다, 글은
    「<class 'asyncpg…Error'>: 한 줄」)과 asyncpg 예외를 바로 받은 것 둘 다 본다."""
    inner = exc.orig if isinstance(exc, StatementError) and exc.orig is not None else None
    if inner is None:
        if type(exc).__module__.startswith("asyncpg"):
            return getattr(exc, "sqlstate", None), type(exc).__name__
        return None
    cause = inner.__cause__
    if cause is not None and type(cause).__module__.startswith("asyncpg"):
        meaning = type(cause).__name__
    else:
        m = re.match(r"<class '(?:[\w.]+\.)?(\w+)'>", str(inner).strip())
        meaning = m.group(1) if m else type(inner).__name__
    return getattr(inner, "sqlstate", None) or getattr(cause, "sqlstate", None), meaning


def short_error(exc: BaseException, limit: int = 300) -> str:
    """응답 · 원장에 싣는 오류의 짧은 꼴(`limit` 자 안) — **코드와 그 뜻만**(사용자 결정 D10 ⑤ · SRC-08 6a · F-13).

    - 드라이버(DB) 오류 — 「클래스: 드라이버 예외 이름 (SQLSTATE 코드)」. 예 `IntegrityError: UniqueViolationError (SQLSTATE 23505)`.
      드라이버가 한 줄에 적어 오는 글(`invalid input syntax for type integer: "…"` · asyncpg 의 `invalid input for query argument $1:
      …` · 트리거가 `RAISE` 한 글 · 제약 이름)은 싣지 않는다.
    - 파일 오류(`OSError`) — 「클래스: [Errno 번호] 그 뜻」. 경로는 싣지 않는다.
    - 그 밖(우리가 낸 예외 · SQLAlchemy 자신의 안내) — 예전처럼 「클래스: 한 줄」. 그 글은 우리가 짓는다 — 값을 싣지 않는 것은 짓는 쪽의
      몫이다(`OntoAttachError` 는 안의 오류를 이미 이 꼴로 줄여 싣는다).
    SQL 문 · 매개변수 · DETAIL · 배경 링크 · 드라이버 글 · 경로는 **긴 꼴**에만 있다 — 부르는 자리마다 먼저 `logger.exception` 으로 서버
    로그에 전문을 남긴다. 예전에는 SQLAlchemy 오류 전문(약 1.6 KB — 문장과 값까지)이 API 응답 · 7-1 원장 · 받기 기록에 실렸고(검토 2차
    11-11 항목 7 · 재검토 11-12), 그 뒤에도 드라이버가 한 줄에 적은 값은 남았다(재검토 11-14 F-13 · 6a)."""
    name = type(exc).__name__
    drv = _driver_error(exc)
    if drv is not None:
        code, meaning = drv
        return ((f"{name}: {meaning}" if meaning != name else name) + (f" (SQLSTATE {code})" if code else ""))[:limit]
    if isinstance(exc, OSError) and exc.errno is not None:
        return f"{name}: [Errno {exc.errno}] {exc.strerror or ''}".rstrip()[:limit]
    text = str(exc)
    line = next((ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith(_NOISE)), "")
    line = re.sub(r"\s*\(Background on this error at: [^)]*\)\s*$", "", line)
    return (f"{name}: {line}" if line else name)[:limit]
