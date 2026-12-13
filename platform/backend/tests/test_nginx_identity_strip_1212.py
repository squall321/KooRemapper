# nginx 가 바깥에서 들어온 게이트웨이 비밀 · 신원 헤더를 모든 프록시 location 에서 비우는지 본다(사용자 결정 12-12 「nginx 가 지우게 지금 고침」)
"""왜 이 시험이 있나 (2026-12-12, 보안 긴급 판 후속).

허브(HEAXHub Caddy)는 portal_auth 인 모든 업스트림에 같은 게이트웨이 공유 비밀을 넣고, 그 값과 메일 주소만 있으면 /auth/sso 가 그 사람
(관리자 포함)의 kr_ PAT 를 낸다. 허브 · 게이트웨이는 :8700/:8701 에 직결하므로 nginx(8443 — 바깥에서 닿는다)로 들어온 그 헤더는 위조이거나
샌 비밀이다. 12-12 실측 — 8443 이 그 헤더를 그대로 넘겨 sso/verify 가 204 였다.

API · MCP 가 읽는 X-Heax-* 헤더가 늘면 nginx 도 같이 비워야 한다 — 그래서 코드가 읽는 이름이 nginx 가 비우는 이름 안에 있는지도 본다.
"""
import re
from pathlib import Path

import pytest

PLATFORM = Path(__file__).resolve().parents[2]
NGINX = PLATFORM / "infra" / "nginx" / "nginx.conf"
STRIPPED = {"x-heax-gateway-secret", "x-heax-user-email", "x-heax-user-name", "x-heax-client",
            "x-heax-user-affiliation", "x-heax-aff-proof",
            # 플랫폼 권한 두 장 — 소속 두 장과 같은 키 · 같은 꼴의 서명이다(stcx 제출 관문 · 사용자 결정 12-03 D6)
            "x-heax-user-plat", "x-heax-plat-proof"}


def _proxy_locations() -> list[tuple[str, str]]:
    """proxy_pass 가 있는 location 마다 (경로, 본문)."""
    text = NGINX.read_text(encoding="utf-8")
    out = []
    for m in re.finditer(r"location\s+([^\s{]+)\s*\{", text):
        depth, i = 1, m.end()
        while depth:
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            i += 1
        body = text[m.end():i - 1]
        if "proxy_pass" in body:
            out.append((m.group(1), body))
    return out


LOCATIONS = _proxy_locations()


def test_every_proxy_location_is_seen():
    assert sorted(loc for loc, _ in LOCATIONS) == ["/", "/api/", "/mcp"]


@pytest.mark.parametrize("loc,body", LOCATIONS, ids=[loc for loc, _ in LOCATIONS])
def test_location_blanks_identity_headers(loc, body):
    blanked = {h.lower() for h in re.findall(r'proxy_set_header\s+(X-Heax-[A-Za-z-]+)\s+"";', body)}
    assert STRIPPED <= blanked, (loc, sorted(STRIPPED - blanked))


def test_code_reads_no_identity_header_that_nginx_lets_through():
    read = set()
    for root in (PLATFORM / "backend" / "app", PLATFORM / "mcp_server"):
        for p in root.rglob("*.py"):
            if p.name == "kooslurm_client.py":   # KooSlurm 으로 보내는 쪽이다(읽지 않는다)
                continue
            read |= {h.lower() for h in re.findall(r"[xX]-[hH]eax-[A-Za-z-]+", p.read_text(encoding="utf-8"))}
    assert read, "읽는 이름을 하나도 못 찾았다 — 경로가 바뀌었나"
    assert read <= STRIPPED, sorted(read - STRIPPED)
