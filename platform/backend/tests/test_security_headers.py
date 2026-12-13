# 보안 머리 — 모든 응답에 nosniff · X-Frame-Options SAMEORIGIN · Referrer-Policy same-origin, 콘솔 문서(SPA index · 허브 서브패스 index)에는 CSP · Permissions-Policy 까지(보안 검토 R3 · 사용자 결정 12-12)
"""왜 이 시험이 있나 (2026-12-12, 보안 검토 R3 · 사용자 결정 「큰 판에서 FastAPI 미들웨어 한 곳에 건다」).

보안 머리가 어느 층에도 없었다 — 리포트(같은 그룹 동료가 올린 HTML)가 받은 값을 아무 곳으로나 보내고 제 틀을 바깥 화면으로 옮길 수 있었고,
콘솔을 남이 틀에 실을 수도 있었다. 허브 게이트웨이는 nginx 를 거치지 않으므로 앱(app/shared/security_headers.py)에서 건다.

값은 결정 문장이 규격이다 — 그래서 시험은 값을 글자 그대로 적는다(모듈의 상수를 읽지 않는다).
문서 쪽은 uvicorn 이 만드는 ASGI scope 를 앱에 바로 준다(머리가 몇 줄인지 그대로 본다 — 사전으로 접으면 두 줄을 못 잡는다).
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import asyncio
import urllib.parse

import pytest

INDEX = '<!doctype html><div id="root"></div>'
PORTAL_INDEX = '<!doctype html><div id="root" data-base="/apps/kooremapper/"></div>'

COMMON = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "SAMEORIGIN",
    "referrer-policy": "same-origin",
}
DOCUMENT = {
    # img-src 는 재 본 뒤(위반 0) CSP 로 옮겼고, connect-src 는 사용자 결정(12-12 Q1)대로 'self' blob: 로 건다 — Report-Only 머리는 없다
    "content-security-policy": "frame-ancestors 'self'; frame-src 'self' blob:; object-src 'none'; base-uri 'self'; form-action 'self'; "
                               "img-src 'self' data: blob:; connect-src 'self' blob:",
    "permissions-policy": "clipboard-read=(), camera=(), microphone=(), geolocation=(), usb=(), serial=(), hid=(), payment=(), "
                          "display-capture=()",
}


def _get(app, raw: str, headers: list[tuple[bytes, bytes]] | None = None, method: str = "GET") -> tuple[int, list[tuple[str, str]], bytes]:
    """uvicorn 처럼 scope 를 지어 앱을 부른다 — 머리는 (이름, 값) 목록 그대로(두 줄을 센다). 앱이 예외를 다시 던져도(500) 보낸 것은 돌려준다."""
    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "scheme": "http",
        "path": urllib.parse.unquote(raw), "raw_path": raw.encode(), "root_path": "", "query_string": b"",
        "headers": [(b"host", b"testserver"), *(headers or [])], "client": ("127.0.0.1", 50000), "server": ("127.0.0.1", 8700),
    }
    sent: list[dict] = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    try:
        asyncio.run(app(scope, receive, send))
    except Exception:  # noqa: BLE001 — ServerErrorMiddleware 는 500 을 보낸 뒤 예외를 다시 던진다
        pass
    start = next(m for m in sent if m["type"] == "http.response.start")
    hdrs = [(k.decode().lower(), v.decode()) for k, v in start["headers"]]
    body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return start["status"], hdrs, body


def _values(hdrs: list[tuple[str, str]], name: str) -> list[str]:
    return [v for k, v in hdrs if k == name]


def _assert_common_only(hdrs: list[tuple[str, str]]) -> None:
    for name, want in COMMON.items():
        assert _values(hdrs, name) == [want], (name, hdrs)
    for name in (*DOCUMENT, "content-security-policy-report-only"):
        assert _values(hdrs, name) == [], (name, hdrs)


def _assert_document(hdrs: list[tuple[str, str]]) -> None:
    for name, want in {**COMMON, **DOCUMENT}.items():
        assert _values(hdrs, name) == [want], (name, hdrs)
    assert _values(hdrs, "content-security-policy-report-only") == [], hdrs      # 보고만 하는 지시어가 남지 않았다(12-12 Q1)


@pytest.fixture()
def spa(tmp_path, monkeypatch):
    """dist(index · 허브 서브패스 index · assets/x.js · 맨 위 파일 하나)를 내는 앱."""
    from app.config import settings
    from app.main import create_app

    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text(INDEX, encoding="utf-8")
    (dist / "index.portal.html").write_text(PORTAL_INDEX, encoding="utf-8")
    (dist / "assets" / "x.js").write_text("console.log('x')", encoding="utf-8")
    (dist / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    monkeypatch.setattr(settings, "serve_frontend_dist", dist)
    return create_app()


@pytest.fixture()
def bare(monkeypatch):
    """dist 없는 앱 — 시험이 경로를 더할 수 있다(dist 를 내는 앱은 SPA 의 /{full_path} 가 먼저 받아 뒤에 더한 경로가 가려진다)."""
    from app.config import settings
    from app.main import create_app

    monkeypatch.setattr(settings, "serve_frontend_dist", None)
    return create_app()


@pytest.mark.parametrize("raw", ["/", "/sessions/abc", "/reports/7"])
def test_console_document_gets_csp_and_permissions_policy_once(spa, raw):
    status, hdrs, body = _get(spa, raw)
    assert (status, body.decode()) == (200, INDEX)
    _assert_document(hdrs)


def test_hub_subpath_index_is_a_document_too(spa):
    """허브 게이트웨이 길 — 게이트웨이 머리가 있으면 서브패스로 구운 index.portal.html 을 낸다. 그 문서에도 같은 머리가 걸린다."""
    status, hdrs, body = _get(spa, "/", headers=[(b"x-heax-gateway-secret", b"anything")])
    assert (status, body.decode()) == (200, PORTAL_INDEX)
    _assert_document(hdrs)


@pytest.mark.parametrize("raw, status, ctype", [
    ("/assets/x.js", 200, "javascript"),        # /assets 마운트(StaticFiles)
    ("/favicon.svg", 200, "image/svg"),         # dist 맨 위 파일 — fallback 의 FileResponse
    ("/api/x", 404, "application/json"),        # API 404 봉투
])
def test_files_and_json_get_only_the_common_headers(spa, raw, status, ctype):
    got, hdrs, body = _get(spa, raw)
    assert got == status, (got, body[:200])
    assert ctype in _values(hdrs, "content-type")[0], hdrs
    _assert_common_only(hdrs)


@pytest.mark.parametrize("origin, status", [("http://localhost:5273", 200), ("https://evil.example", 400)])
def test_cors_preflight_answers_carry_the_common_headers(monkeypatch, origin, status):
    """CORS 사전 요청(OPTIONS)의 답은 CORSMiddleware 가 라우트 없이 바로 낸다(허용 200 · 거절 400). 보안 머리 미들웨어가 CORS 보다 바깥이라 그
    답에도 걸린다(main.py 의 「CORS · 상관자가 만든 응답에도 걸린다」 — 안쪽으로 옮기면 이 답에서 셋이 빠진다 · 콘솔 검토 10차 T2)."""
    from app.config import settings
    from app.main import create_app

    monkeypatch.setattr(settings, "serve_frontend_dist", None)
    monkeypatch.setattr(settings, "cors_origins", "http://localhost:5273")      # 허용 원천을 시험이 정한다(.env · 환경에 기대지 않게)
    app = create_app()
    got, hdrs, body = _get(app, "/api/v1/sessions", method="OPTIONS",
                           headers=[(b"origin", origin.encode()), (b"access-control-request-method", b"POST")])
    assert got == status, (got, body[:200])
    if status == 200:
        assert ("access-control-allow-origin", origin) in hdrs, hdrs
    _assert_common_only(hdrs)


def test_unhandled_500_carries_the_common_headers(bare):
    """처리하지 못한 예외의 500 은 ServerErrorMiddleware(보안 머리 미들웨어보다 바깥)가 낸다 — 오류 처리기가 같은 머리를 싣는다."""
    @bare.get("/api/v1/e2e-boom-security-headers")
    async def _boom():
        raise RuntimeError("boom")

    status, hdrs, body = _get(bare, "/api/v1/e2e-boom-security-headers")
    assert status == 500, (status, body[:200])
    assert b"\xec\xa7\x84\xeb\x8b\xa8" in body          # 「진단」 — 표준 봉투 글
    _assert_common_only(hdrs)


def test_a_header_the_route_already_set_is_kept_not_doubled(bare):
    """라우트가 같은 이름의 머리를 실었으면 그 값을 둔다 — 두 줄이 되지 않고 라우트가 고른 더 엄한 값을 덮지 않는다."""
    from fastapi import Response

    @bare.get("/api/v1/e2e-own-frame-options")
    async def _own():
        return Response("x", media_type="text/plain", headers={"X-Frame-Options": "DENY"})

    status, hdrs, _ = _get(bare, "/api/v1/e2e-own-frame-options")
    assert status == 200
    assert _values(hdrs, "x-frame-options") == ["DENY"], hdrs
    assert _values(hdrs, "x-content-type-options") == ["nosniff"] and _values(hdrs, "referrer-policy") == ["same-origin"], hdrs


@pytest.mark.parametrize("path, ctype, doc", [
    ("/", b"text/html; charset=utf-8", True),
    ("/sessions/x", b"TEXT/HTML", True),
    ("/api/v1/dl/x", b"text/html; charset=utf-8", False),     # 받기 오류 HTML — 문서가 아니다
    ("/api/docs", b"text/html", False),                         # Swagger
    ("/", b"application/json", False),
    ("/favicon.svg", b"image/svg+xml", False),
])
def test_what_counts_as_the_console_document(path, ctype, doc):
    from app.shared.security_headers import is_document

    assert is_document(path, ctype) is doc


# ── DB 가 드는 길 — JSON(헬스) · 한 번 쓰는 받기(FileResponse 첨부) · 받기 오류 HTML(/api 아래) ───────────────────────────────────────────

@pytest.mark.asyncio(loop_scope="session")
async def test_health_json_file_download_and_dl_error_page_get_only_the_common_headers(db):
    from group_helpers import auth, client, drop, make_user

    u = await make_user(db, "SECHDR")
    try:
        async with client() as c:
            h = await c.get("/api/health")
            assert h.headers["content-type"].startswith("application/json")
            for name, want in COMMON.items():
                assert h.headers.get_list(name) == [want], (name, h.headers)
            assert all(h.headers.get_list(n) == [] for n in DOCUMENT), h.headers

            r = await c.post("/api/v1/sessions", json={"name": "보안 머리"}, headers=auth(u))
            sid = r.json()["data"]["id"]
            up = await c.post(f"/api/v1/sessions/{sid}/files", files=[("files", ("report.html", b"<html><script>x()</script></html>"))],
                              headers=auth(u))
            assert up.status_code in (200, 201), up.text
            fid = up.json()["data"][0]["id"]
            link = (await c.post(f"/api/v1/sessions/{sid}/files/{fid}/link", headers=auth(u))).json()["data"]
            got = await c.get("/api/v1" + link["path"], headers={"accept": "text/html"})
            assert got.status_code == 200 and got.content == b"<html><script>x()</script></html>"
            # 남이 올린 HTML 도 첨부 octet-stream 그대로 — nosniff 로 브라우저가 HTML 로 짐작하지 않는다
            assert got.headers["content-type"] == "application/octet-stream" and "attachment" in got.headers["content-disposition"]
            for name, want in COMMON.items():
                assert got.headers.get_list(name) == [want], (name, got.headers)
            assert all(got.headers.get_list(n) == [] for n in DOCUMENT), got.headers

            bad = await c.get("/api/v1/dl/not-a-token", headers={"accept": "text/html"})
            assert bad.status_code == 404 and bad.headers["content-type"].startswith("text/html") and 'id="dl-error"' in bad.text
            for name, want in COMMON.items():          # 받기 틀(같은 원천)이 읽는 오류 화면 — SAMEORIGIN 이라 틀에 실린다
                assert bad.headers.get_list(name) == [want], (name, bad.headers)
            assert all(bad.headers.get_list(n) == [] for n in DOCUMENT), bad.headers
    finally:
        await drop(u)
