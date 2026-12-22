# 덱 표 주소의 Basic 로그인 — kr_ 토큰을 비밀번호 칸으로 · https 만 · 이 주소에서만 · 율 한도는 Bearer 와 같은 셈
"""사용자 결정 12-22 「덱 표 주소에서만 Basic 로그인을 받는다. 비밀번호 칸에 지금 쓰는 kr_ 토큰을 적고 https 로 온 요청만 받는다」. 표는 내보내기 보고(.json)로 —
바이너리 없이 돈다."""
from __future__ import annotations

import base64
import json
import logging
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest
from fastapi.security import HTTPAuthorizationCredentials

from app.config import settings
from app.models import PersonalAccessToken
from app.shared import ratelimit, security
from group_helpers import auth, client, drop, make_user

pytestmark = pytest.mark.asyncio(loop_scope="session")

NGINX = {"X-Forwarded-Proto": "https", "X-Forwarded-Host": "box.example", "X-Forwarded-Port": "8443"}
HUB = {"X-Forwarded-Proto": "http", "X-Forwarded-Host": "10.0.0.9:4180", "X-Forwarded-Prefix": "/apps/kooremapper_api"}
REPORT = {"format": "kooremapper.export_solver", "version": 1, "target": "gmsh", "keywords": [{"keyword": "*NODE", "blocks": 1}], "cards": []}


def basic(password: str, user: str = "excel") -> dict:
    return {"authorization": "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()}


async def _pat(db, user, **kw) -> str:
    plain = security.new_pat_plaintext()
    db.add(PersonalAccessToken(user_id=user.id, name="excel", token_prefix=plain[:12], token_hash=security.hash_pat(plain), **kw))
    await db.commit()
    return plain


async def _feed(c, owner, visibility="private") -> str:
    s = (await c.post("/api/v1/sessions", json={"name": "표", "visibility": visibility}, headers=auth(owner))).json()["data"]
    up = await c.post(f"/api/v1/sessions/{s['id']}/files", files=[("files", ("d_export.json", json.dumps(REPORT).encode()))], headers=auth(owner))
    return f"/api/v1/sessions/{s['id']}/files/{up.json()['data'][0]['id']}/odata"


async def test_a_token_in_the_password_field_opens_the_tables(db):
    u, other = await make_user(db), await make_user(db)
    try:
        token, theirs = await _pat(db, u), await _pat(db, other)
        async with client() as c:
            url = await _feed(c, u)
            for path in ("", "/", "/$metadata", "/ExportKeywords", "/ExportKeywords/$count", "/ExportKeywords(1)"):
                for user in ("", "excel", "누구든"):
                    r = await c.get(url + path, headers={**NGINX, **basic(token, user)})
                    assert r.status_code == 200, (path, r.text)
                # 자격이 없거나 틀리면 401 로 Basic 을 되묻는다 — Excel 의 자격 창이 이것을 보고 뜬다
                for h in ({}, basic("wrong"), basic(token[:-1] + "!"), basic("", token), {"authorization": "Basic %%%"}, {"authorization": "Basic"},
                          {"authorization": "Basic " + base64.b64encode(b"\xff\xfe:x").decode()}, {"authorization": "Negotiate abc"},
                          basic(security.create_access_token(u.id))):
                    r = await c.get(url + path, headers={**NGINX, **h})
                    assert r.status_code == 401 and r.headers["www-authenticate"] == 'Basic realm="KooRemapper deck tables", charset="UTF-8"', (path, h, r.text)
                    assert r.json()["error"]["code"] == "Unauthorized"
            assert (await c.get(url, headers={**NGINX, **basic(f" {token}\n")})).status_code == 200                    # 붙여 넣을 때 딸려 온 빈칸 · 줄바꿈
            assert (await c.get(url, headers={**NGINX, "authorization": basic(token)["authorization"].replace("Basic", "bAsIc")})).status_code == 200
            assert (await c.get(url, headers={**NGINX, **basic(theirs)})).status_code == 404                           # 남의 비공개 세션
        # 앞에 프록시가 없는 https — 요청 자신의 꼴을 본다
        async with client(base_url="https://t") as c:
            assert (await c.get(url, headers=basic(token))).status_code == 200
    finally:
        await drop(u, other)


async def test_revoked_expired_and_inactive_tokens_are_refused(db):
    u, off = await make_user(db), await make_user(db)
    try:
        now = datetime.now(timezone.utc)
        dead = [await _pat(db, u, revoked_at=now), await _pat(db, u, expires_at=now - timedelta(minutes=1)), await _pat(db, off)]
        off.is_active = False
        await db.commit()
        async with client() as c:
            url = await _feed(c, u)
            for t in dead:
                r = await c.get(url, headers={**NGINX, **basic(t)})
                assert r.status_code == 401 and r.headers["www-authenticate"].startswith("Basic "), r.text
    finally:
        await drop(u, off)


async def test_plain_http_is_refused_without_asking_for_the_password(db, monkeypatch):
    """http 로 온 요청에 401 을 주면 받는 쪽이 토큰을 평문으로 다시 보낸다 — 403 이고 WWW-Authenticate 가 없다."""
    monkeypatch.setattr(settings, "public_base", "https://portal.example")
    u = await make_user(db)
    try:
        token = await _pat(db, u)
        async with client() as c, client(base_url="http://t", peer="10.1.2.3") as far:
            url = await _feed(c, u)
            cases = [(c, {}), (c, {"X-Forwarded-Proto": "http"}), (c, HUB),
                     (far, NGINX), (far, {**HUB, "X-Forwarded-Proto": "https"}),                         # 프록시가 아닌 이웃이 지어 보낸 머리
                     (c, {"X-Forwarded-Proto": "https, http"}), (c, {"X-Forwarded-Proto": "HTTPS"})]     # 덧붙은 값은 우리 프록시의 것이 아니다
            for who, h in cases:
                for a in (basic(token), {}, basic("wrong"), {"authorization": "Negotiate abc"}):
                    r = await who.get(url, headers={**h, **a})
                    assert r.status_code == 403 and "www-authenticate" not in r.headers and r.json()["error"]["code"] == "Forbidden", (h, r.text)
                    assert ("허브 주소" in r.json()["error"]["message"]) == ("X-Forwarded-Prefix" in h), r.text
            twice = [("X-Forwarded-Proto", "https"), ("X-Forwarded-Proto", "http"), *basic(token).items()]
            assert (await c.get(url, headers=twice)).status_code == 403
            # Bearer 는 지금처럼 — 다른 API 와 같다. 틀린 Bearer 에 Basic 을 되묻지 않는다
            for who, h in cases[:5]:
                assert (await who.get(url, headers={**h, "authorization": f"Bearer {token}"})).status_code == 200, h
            r = await c.get(url, headers={**NGINX, "authorization": "Bearer kr_nope"})
            assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer"
            # 허브가 받는 쪽의 https 를 넘겨 주게 되면(trusted_proxies) 허브 길도 열린다
            assert (await c.get(url, headers={**HUB, "X-Forwarded-Proto": "https", **basic(token)})).status_code == 200
    finally:
        await drop(u)


async def test_other_addresses_still_refuse_basic(db):
    u = await make_user(db)
    try:
        token = await _pat(db, u)
        async with client() as c:
            url = await _feed(c, u)
            session = url.split("/files/")[0]
            for method, path in (("GET", "/api/v1/me"), ("GET", "/api/v1/sessions"), ("GET", session), ("GET", url.removesuffix("/odata") + "/download"),
                                 ("GET", session + "/files"), ("POST", session + "/jobs"), ("DELETE", session)):
                r = await c.request(method, path, headers={**NGINX, **basic(token)}, **({"json": {"operation": "info", "args": {}}} if method == "POST" else {}))
                assert r.status_code == 401 and "basic" not in r.headers.get("www-authenticate", "").lower(), (path, r.text)
    finally:
        await drop(u)


async def test_basic_shares_the_bearer_count_and_failures_are_counted(db, monkeypatch):
    monkeypatch.setattr(settings, "ratelimit_enabled", True)
    u, keys = await make_user(db), []
    try:
        token = await _pat(db, u)

        def key(cred, h=None):
            from starlette.requests import Request
            req = Request({"type": "http", "headers": [(k.lower().encode(), v.encode()) for k, v in (h or {}).items()], "client": ("127.0.0.1", 1)})
            keys.append(ratelimit._client_key(req, cred and HTTPAuthorizationCredentials(scheme="Bearer", credentials=cred), "odata"))
            return keys[-1]
        async with client() as c:
            url = await _feed(c, u)
            mine = key(token)
            await c.get(url, headers={**NGINX, **basic(token)})
            await c.get(url, headers={"authorization": f"Bearer {token}"})
            await c.get(url, headers=basic(token))                                            # http 로 온 거절도 센다
            assert len(ratelimit._hits[mine]) == 3
            ratelimit._hits[mine].extend([time.monotonic()] * settings.ratelimit_odata_per_min)
            for h in ({**NGINX, **basic(token)}, {"authorization": f"Bearer {token}"}):
                r = await c.get(url, headers=h)
                assert r.status_code == 429 and r.json()["error"]["code"] == "TooManyRequests" and "retry-after" in r.headers, r.text
            # 토큰이 아닌 비밀번호 — 바꿔 가며 두드려도 주소 하나의 셈이다
            seen = {**NGINX, "X-Forwarded-For": "1.1.1.1, 203.0.113.77"}
            addr = key(None, seen)
            for i in range(3):
                assert (await c.get(url, headers={**seen, **basic(f"guess{i}")})).status_code == 401
            assert len(ratelimit._hits[addr]) == 3
            ratelimit._hits[addr].extend([time.monotonic()] * settings.ratelimit_odata_per_min)
            assert (await c.get(url, headers={**seen, **basic("guess")})).status_code == 429
    finally:
        for k in keys:
            ratelimit._hits.pop(k, None)
        await drop(u)


async def test_the_password_reaches_no_log(db, caplog):
    u = await make_user(db)
    try:
        token = await _pat(db, u)
        with caplog.at_level(logging.DEBUG):
            async with client() as c:
                url = await _feed(c, u)
                for h in ({**NGINX, **basic(token)}, basic(token), {**NGINX, **basic(token + "x")}, {**NGINX, **basic("", token)}):
                    r = await c.get(url + "/Nope", headers=h)
                    assert token not in r.text and token[3:] not in str(r.headers)
        said = caplog.text
        assert url in said and token[3:] not in said and basic(token)["authorization"][6:] not in said
        nginx = (Path(__file__).resolve().parents[2] / "infra" / "nginx" / "nginx.conf").read_text(encoding="utf-8")
        assert "log_format" in nginx                       # 사용자 이름 칸에 잘못 적은 토큰도 우리 nginx 로그에 남지 않는다
        assert not [ln for ln in nginx.splitlines() if not ln.strip().startswith("#") and ("$remote_user" in ln or "$http_authorization" in ln)]
    finally:
        await drop(u)
