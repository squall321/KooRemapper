"""Request authentication — resolves the current user from a JWT or a PAT.

Authorization: Bearer <token>
  - token starting with `kr_`  -> Personal Access Token (MCP / external clients)
  - otherwise                  -> JWT issued by /api/v1/auth/login (frontend)

Both resolve to a `User`. PATs are matched by sha256 hash and checked for
revocation / expiry; last_used_at is touched at most every 10 minutes.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import PersonalAccessToken, User
from app.shared.security import PAT_PREFIX, decode_access_token, hash_pat

bearer_scheme = HTTPBearer(auto_error=False)

_TOUCH_INTERVAL = timedelta(minutes=10)


async def _resolve_pat(db: AsyncSession, plaintext: str) -> Optional[User]:
    row = (
        await db.execute(
            select(PersonalAccessToken).where(
                PersonalAccessToken.token_hash == hash_pat(plaintext)
            )
        )
    ).scalar_one_or_none()
    if row is None or row.revoked_at is not None:
        return None
    now = datetime.now(timezone.utc)
    if row.expires_at is not None and row.expires_at <= now:
        return None
    user = await db.get(User, row.user_id)
    if user is None or not user.is_active:
        return None
    # Touch last_used_at at most every 10 min, via a targeted UPDATE (no
    # read-modify-write race when the same token is used concurrently).
    if row.last_used_at is None or (now - row.last_used_at) > _TOUCH_INTERVAL:
        await db.execute(
            update(PersonalAccessToken)
            .where(PersonalAccessToken.id == row.id)
            .values(last_used_at=now)
        )
        await db.commit()
    return user


async def _resolve_jwt(db: AsyncSession, token: str) -> User:
    try:
        payload = decode_access_token(token)
    except JWTError:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "토큰이 유효하지 않거나 만료되었습니다.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    sub = payload.get("sub")
    try:
        user_id = int(sub)
    except (TypeError, ValueError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "토큰의 사용자 식별자가 잘못되었습니다.")
    user = await db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "사용자를 찾을 수 없거나 비활성입니다.")
    # 판이 다르면 비밀번호가 바뀐 뒤의 옛 토큰이다(판을 싣지 않은 옛 JWT 는 0 — 판이 오르기 전까지 통한다).
    if payload.get("tv", 0) != (user.token_version or 0):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "비밀번호가 바뀌어 이 로그인은 끝났습니다 — 다시 로그인하십시오.",
                            headers={"WWW-Authenticate": "Bearer"})
    return user


async def _sync_group(db: AsyncSession, user: User, request: Request) -> None:
    """같은 그룹 공유(사용자 결정 12-01) — 게이트웨이가 서명해 보낸 소속이 오면 사용자 그룹(`department`)을 그 값으로 둔다.

    소속 머리 두 장을 이메일에 묶인 hmac 으로 검증한다(`shared/affiliation.py` — 헤더 하나만 믿으면 권한 상승). 머리가 없거나 검증이
    틀리면 그대로 둔다(지우지 않는다) — 콘솔(브라우저) 길에는 이 머리가 오지 않아(포털 확인 12-01) 관리자가 넣은 값이 그 사람의 그룹이다.
    서명된 값이 오면 관리자 값보다 이긴다. 바뀔 때만 쓴다."""
    from app.config import settings
    from app.shared.affiliation import verified_affiliation
    aff = verified_affiliation(request.headers, user.email, settings.heax_gateway_secret)
    if aff and aff != (user.department or ""):
        user.department = aff
        await db.commit()


async def get_current_user(
    request: Request,
    db: AsyncSession = Depends(get_db),
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> User:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "인증 토큰이 필요합니다.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = credentials.credentials
    if token.startswith(PAT_PREFIX):
        user = await _resolve_pat(db, token)
        if user is None:
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED,
                "토큰이 유효하지 않거나 취소·만료되었습니다.",
                headers={"WWW-Authenticate": "Bearer"},
            )
    else:
        user = await _resolve_jwt(db, token)
    await _sync_group(db, user, request)
    return user


async def require_system_admin(
    user: User = Depends(get_current_user),
) -> User:
    if not user.is_system_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "시스템 관리자 권한이 필요합니다.")
    return user
