# SPA fallback 은 dist 안 파일만 낸다 — %2F · // · 점 마디(..)로 dist 를 빠져나가던 길은 index 로(보안 검토 R1 · 12-12 긴급 판)
"""왜 이 시험이 있나 (2026-12-12, 보안 검토 R1 · 사용자 결정 「긴급 판」).

`_spa_fallback` 이 `dist_path / full_path` 가 파일이기만 하면 내줬다. full_path 는 uvicorn 이 %XX 만 푼 글이라 `%2F` 는 `/` 가 되고
점 마디(`..`)는 아무도 정리하지 않으며, `/` 로 시작하면 pathlib 이 앞(dist)을 버린다. dev 8700 에 `/%2Fetc%2Fhostname` 이 200 으로
파일을 냈고 바깥 스캐너가 컨테이너의 /etc/passwd 등을 받아 갔다(구멍은 06-17 1704d2ae 부터).

시험 클라이언트(httpx)는 `/../../x` 의 점 마디를 정리하고 `//etc/hostname` 을 호스트 `etc` 로 읽는다 — 그래서 uvicorn 이 만드는
것과 같은 ASGI scope(path = %XX 만 푼 글 · raw_path = 날 글)를 앱에 바로 준다.
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import asyncio
import json
import urllib.parse

import pytest

INDEX = '<!doctype html><div id="root"></div>'
SECRET = "SECRET-OUTSIDE-DIST"


def _get(app, raw: str) -> tuple[int, dict[str, str], bytes]:
    """uvicorn 처럼 — path 는 %XX 만 풀고(점 마디 · 겹친 / 는 그대로) raw_path 는 날 글."""
    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET", "scheme": "http",
        "path": urllib.parse.unquote(raw), "raw_path": raw.encode(), "root_path": "", "query_string": b"",
        "headers": [(b"host", b"testserver")], "client": ("127.0.0.1", 50000), "server": ("127.0.0.1", 8700),
    }
    sent: list[dict] = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    asyncio.run(app(scope, receive, send))
    start = next(m for m in sent if m["type"] == "http.response.start")
    headers = {k.decode().lower(): v.decode() for k, v in start["headers"]}
    body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return start["status"], headers, body


def _site(tmp_path: Path) -> Path:
    """dist(index · assets/x.js · 맨 위 파일 하나)와 dist 밖 비밀 둘 — dist/../../x 와 dist 안 링크가 가리키는 자리."""
    dist = tmp_path / "www" / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text(INDEX, encoding="utf-8")
    (dist / "assets" / "x.js").write_text("console.log('x')", encoding="utf-8")
    (dist / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    (tmp_path / "x").write_text(SECRET, encoding="utf-8")
    (tmp_path / "outside").mkdir()
    (tmp_path / "outside" / "secret.txt").write_text(SECRET, encoding="utf-8")
    (dist / "leak").symlink_to(tmp_path / "outside", target_is_directory=True)
    return dist


@pytest.fixture()
def spa(tmp_path, monkeypatch):
    from app.config import settings
    from app.main import create_app

    monkeypatch.setattr(settings, "serve_frontend_dist", _site(tmp_path))
    return create_app()


def _assert_index(status: int, headers: dict[str, str], body: bytes) -> None:
    assert status == 200, (status, body[:200])
    assert headers["content-type"].startswith("text/html"), headers
    assert body.decode() == INDEX, body[:200]


def test_files_inside_dist_are_served(spa):
    status, headers, body = _get(spa, "/assets/x.js")          # /assets 마운트(StaticFiles)
    assert (status, body) == (200, b"console.log('x')")
    status, headers, body = _get(spa, "/favicon.svg")          # dist 맨 위 파일 — fallback 이 낸다
    assert (status, body) == (200, b"<svg/>")
    assert headers["content-type"].startswith("image/svg"), headers


@pytest.mark.parametrize("raw", [
    "/%2Fetc%2Fhostname",          # %2F 가 / 로 풀려 full_path 가 / 로 시작 — pathlib 이 dist 를 버린다
    "//etc/hostname",              # 겹친 / — 같은 길
    "/..%2f..%2fx",                # 풀면 점 마디 — dist/../../x
    "/../../x",                    # 날 점 마디(curl --path-as-is 꼴) — 시험 클라이언트가 정리하지 않게 scope 로 준다
    "/leak/secret.txt",            # dist 안 링크가 밖을 가리킨다 — 풀어(resolve) 보면 dist 밖
    "/assets/..%2f..%2f..%2fx",    # /assets 마운트 — StaticFiles 가 제 자리에서 막는다(그대로인지)
])
def test_paths_escaping_dist_get_index_not_the_file(spa, raw):
    status, headers, body = _get(spa, raw)
    assert SECRET.encode() not in body
    if raw.startswith("/assets/"):
        assert status == 404, (status, body[:200])
    else:
        _assert_index(status, headers, body)


def test_absolute_path_of_a_file_outside_dist_gets_index(spa, tmp_path):
    raw = "/" + urllib.parse.quote(str(tmp_path / "x"), safe="")     # /%2Ftmp%2F…%2Fx — 이 박스의 /etc/hostname 에 기대지 않는 꼴
    _assert_index(*_get(spa, raw))


@pytest.mark.parametrize("raw", ["/sessions/abc", "/assets", "/%00", "/" + "a" * 300])
def test_unknown_or_odd_paths_get_index(spa, raw):
    """없는 길 · 디렉터리 · NUL(풀기가 ValueError) · 너무 긴 이름(stat 이 ENAMETOOLONG) — 500 이 아니라 index."""
    _assert_index(*_get(spa, raw))


def test_api_paths_get_json_404(spa):
    status, headers, body = _get(spa, "/api/x")
    assert status == 404
    assert headers["content-type"].startswith("application/json")
    assert json.loads(body)["message"] == "API endpoint not found: /api/x"


def test_symlinked_dist_still_serves_its_files(tmp_path, monkeypatch):
    """설정의 dist 가 링크여도(풀면 다른 자리) 그 안 파일은 낸다 — 뿌리도 풀어서 견준다."""
    from app.config import settings
    from app.main import create_app

    link = tmp_path / "dist-link"
    link.symlink_to(_site(tmp_path), target_is_directory=True)
    monkeypatch.setattr(settings, "serve_frontend_dist", link)
    app = create_app()
    assert _get(app, "/favicon.svg")[2] == b"<svg/>"
    _assert_index(*_get(app, "/../../x"))
