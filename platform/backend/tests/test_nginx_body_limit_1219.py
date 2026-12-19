# nginx 업로드 상한 — 큰 올리기 두 자리(이월 파생 · 리포트 올리기)만 2200m, 나머지는 1g(사용자 결정 12-19 · 앞 결정 「2200m 으로 올림」 을 좁힘)
"""사용자 결정 12-19 원문 「파생(POST /sessions/{id}/derive)과 리포트 올리기 location 에만 2200m 을 주고 나머지는 1g 로 둔다.」 — 파생 묶음(파일마다
512 MB · 합 2 GB)이 nginx HTML 413 이 아니라 앱의 413 목록으로 거절되게. 그 location 도 /api/ 와 같은 신원 헤더 비우기를 지닌다(정규식 location 은
test_nginx_identity_strip_1212 의 경로 읽기에 잡히지 않아 여기서 본다). nginx.conf 는 SIF 에 구워진다(굽기는 주 세션).
"""
import re
from pathlib import Path

PLATFORM = Path(__file__).resolve().parents[2]
NGINX = PLATFORM / "infra" / "nginx" / "nginx.conf"
_UNIT = {"": 1, "k": 1024, "m": 1024 ** 2, "g": 1024 ** 3}
TEXT = re.sub(r"#[^\n]*", "", NGINX.read_text(encoding="utf-8"))


def _size(v: str) -> int:
    n, u = re.fullmatch(r"(\d+)([kKmMgG]?)", v).groups()
    return int(n) * _UNIT[u.lower()]


def _location(head: str) -> str:
    i = TEXT.index(head)
    depth, j = 0, TEXT.index("{", i)
    for k in range(j, len(TEXT)):
        depth += {"{": 1, "}": -1}.get(TEXT[k], 0)
        if depth == 0:
            return TEXT[j:k + 1]
    raise AssertionError(head)


def _big() -> tuple[str, str]:
    m = re.search(r"location\s+~\s+(\S+)\s*\{", TEXT)
    assert m, "큰 올리기 정규식 location 이 없다"
    return m.group(1), _location(m.group(0))


def test_only_the_two_big_upload_routes_get_2200m():
    sizes = re.findall(r"client_max_body_size\s+(\S+)\s*;", TEXT)
    assert sorted(_size(v) for v in sizes) == [1024 ** 3, 2200 * 1024 ** 2], sizes
    pattern, body = _big()
    assert re.search(r"client_max_body_size\s+2200m\s*;", body)
    rx = re.compile(pattern)
    for path in ("/api/v1/sessions/01ABC/derive", "/api/v1/sessions/01ABC/reports", "/api/v1/reports/intake"):
        assert rx.search(path), path
    for path in ("/api/v1/sessions/01ABC/files", "/api/v1/sessions/01ABC/derive/x", "/api/v1/sessions/01ABC/variants",
                 "/api/v1/reports/01ABC/renders", "/api/v1/sessions/a/b/derive", "/mcp"):
        assert not rx.search(path), path


def test_the_big_location_proxies_like_api_and_strips_the_same_identity_headers():
    _pattern, big = _big()
    api = _location("location /api/ {")
    sets = lambda b: sorted(re.findall(r"proxy_set_header\s+(\S+)\s+(\"\"|\S+)\s*;", b))
    assert sets(big) == sets(api) and "proxy_pass http://koorm_api;" in big


def test_the_limit_lets_the_largest_derive_bundle_reach_the_api_but_not_much_more():
    from app.config import settings
    from app.modules.sessions import derive as D
    limit = 2200 * 1024 ** 2
    assert limit >= D.BUNDLE_MAX_BYTES + 64 * 1024 ** 2 and limit > settings.max_upload_mb * 1024 ** 2
    assert limit <= D.BUNDLE_MAX_BYTES + 256 * 1024 ** 2
