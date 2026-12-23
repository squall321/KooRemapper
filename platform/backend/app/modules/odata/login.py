# 덱 표 주소의 로그인 — 다른 API 와 같은 Bearer, 그리고 이 주소에서만 https 로 온 Basic(비밀번호 칸의 kr_ 토큰)
"""사용자 결정 12-22 「덱 표 주소에서만 Basic 로그인을 받는다. 비밀번호 칸에 지금 쓰는 kr_ 토큰을 적고 https 로 온 요청만 받는다. 다만 이 토큰은 쓰기까지 되는 토큰이다.」

- Excel · Power BI 의 자격 창에는 Bearer 를 적을 칸이 없다. 사용자 이름은 보지 않고, 비밀번호가 kr_ 토큰이 아니면(계정 비밀번호 · JWT) 받지 않는다.
- http 로 왔으면 401 로 자격을 되묻지 않는다 — 되물으면 받는 쪽이 토큰을 평문으로 보낸다. 403 으로 끝낸다.
- 율 한도는 Basic 이든 Bearer 든 같은 토큰이면 같은 셈이다. 토큰이 아닌 Basic 은 자격 없는 요청처럼 주소로 센다.
"""
from __future__ import annotations

import base64

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import User
from app.shared.auth import bearer_scheme, get_current_user
from app.shared.ratelimit import _TRUSTED_PROXY_PEERS
from app.shared.security import PAT_PREFIX

CHALLENGE = 'Basic realm="KooRemapper deck tables", charset="UTF-8"'


def _scheme(request: Request) -> str:
    return request.headers.get("authorization", "").partition(" ")[0].lower()


def came_over_https(request: Request) -> bool:
    """받는 쪽이 https 로 왔나. 같은 호스트의 프록시가 적은 X-Forwarded-Proto 만 믿는다 — 우리 nginx(8443)는 `$scheme` 으로, 허브의 Caddy 는 제가 받은
    꼴로 덮어쓰므로 받는 쪽이 지어 보낸 값은 여기까지 오지 않는다(12-22 확인 — nginx.conf 와 Caddy 2.11.3 을 돌려 봄). 허브 길은 포털 nginx 가
    TLS 를 끝내고 Caddy 에 http 로 넘겨 늘 http 로 적힌다 — 그래서 허브 길의 Basic 은 받지 않는다."""
    peer = request.client.host if request.client else None
    sent = request.headers.getlist("x-forwarded-proto") if peer in _TRUSTED_PROXY_PEERS else []
    return sent == ["https"] if sent else request.url.scheme == "https"


async def table_credentials(request: Request, bearer: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)) -> HTTPAuthorizationCredentials | None:
    """머리에서 토큰을 꺼낸다 — 율 한도와 사용자 풀기가 같은 것을 본다."""
    if _scheme(request) != "basic":
        return bearer
    try:
        pair = base64.b64decode(request.headers["authorization"].partition(" ")[2].strip(), validate=True).decode("utf-8")
    except ValueError:
        return None
    token = pair.partition(":")[2].strip()
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token) if token.startswith(PAT_PREFIX) else None


async def table_user(request: Request, db: AsyncSession = Depends(get_db),
                     credentials: HTTPAuthorizationCredentials | None = Depends(table_credentials)) -> User:
    if _scheme(request) == "bearer":
        return await get_current_user(request, db, credentials)
    if not came_over_https(request):
        raise HTTPException(status.HTTP_403_FORBIDDEN, (
            "허브 주소로는 https 로 왔는지 알 수 없어 사용자 이름 · 비밀번호 로그인을 받지 않습니다 — 허브를 거치지 않는 이 서버의 https 주소를 쓰십시오."
            if request.headers.get("x-forwarded-prefix") else
            "사용자 이름 · 비밀번호 로그인은 https 주소로만 받습니다 — 주소를 https 로 바꾸십시오."))
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "비밀번호 칸에 kr_ 로 시작하는 토큰을 적으십시오 — 사용자 이름은 아무 글이나 됩니다.",
                            headers={"WWW-Authenticate": CHALLENGE})
    try:
        return await get_current_user(request, db, credentials)
    except HTTPException as e:
        if e.status_code != status.HTTP_401_UNAUTHORIZED:
            raise
        raise HTTPException(e.status_code, e.detail, headers={"WWW-Authenticate": CHALLENGE}) from None
