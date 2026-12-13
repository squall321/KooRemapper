# 한 번 쓰는 짧은 내려받기 주소 — 브라우저가 Bearer 머리 없이 <a href> 로 큰 파일을 흘려 받게 서명한 표를 낸다(12-03 콘솔 UX U1)
"""콘솔은 토큰을 localStorage 에 두고 Authorization 머리로 보낸다. 그래서 큰 파일을 받으려면 지금까지 axios 로 통째로 받아 메모리 blob 을
만들었다 — 수백 MB 덱이면 탭이 그만큼 메모리를 먹고, 다 받기 전에는 브라우저의 내려받기 표시도 없다. 쿠키 인증을 새로 여는 대신(CSRF 면이
생긴다) 인증된 요청이 이 표를 받아 그 주소로 이동한다.

표의 꼴 — 로그인 토큰과 **다른 열쇠**(jwt_secret 에서 이름표로 갈라 낸 HMAC 열쇠)로 서명한 JWT. 그래서 이 표는 로그인 토큰으로 못 쓰고
(`_resolve_jwt` 는 jwt_secret 로 검증한다), 로그인 토큰도 이 표로 못 쓴다. 칸 — p(dl) · u(사용자) · tv(로그인 판 — 비밀번호를 바꾸면 끝난다) ·
k(file | outputs) · s/f/j(세션 · 파일 · 잡) · jti · exp(TTL_S 초).

한 번만 — 받은 jti 를 이 프로세스에 적어 두고 두 번째는 거절한다. API 는 uvicorn 워커 하나다(ratelimit 과 같은 전제 — api.def). 워커가
늘면 프로세스마다 한 번씩이 되지만 TTL 이 그 창을 묶는다. 주소의 표는 접근 로그에 남을 수 있다 — 그래서 짧고(60초) 한 번이다.
받을 때 사용자 · 판 · 읽기 권한을 다시 본다(그사이 공개 범위가 닫혔으면 404)."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time

from jose import JWTError, jwt

from app.config import settings

TTL_S = 60
_KEEP_S = 60                # 쓴 표를 끝난 뒤에도 이만큼 더 기억한다
_ALG = "HS256"
_used: dict[str, float] = {}          # jti → exp(지난 것은 거둔다)
_lock = threading.Lock()


class BadLink(Exception):
    """표를 쓸 수 없다 — `gone` 이면 끝났거나 이미 쓴 것(410), 아니면 읽을 수 없는 표(404)."""

    def __init__(self, msg: str, gone: bool = False):
        super().__init__(msg)
        self.gone = gone


def _key() -> str:
    return hmac.new(settings.jwt_secret.encode("utf-8"), b"koorm-download-link-v1", hashlib.sha256).hexdigest()


def issue(user_id: int, token_version: int, kind: str, *, session_id: str | None = None, file_id: int | None = None,
          job_id: str | None = None) -> str:
    now = int(time.time())
    claims = {"p": "dl", "u": user_id, "tv": token_version or 0, "k": kind, "s": session_id, "f": file_id, "j": job_id,
              "jti": secrets.token_urlsafe(12), "iat": now, "exp": now + TTL_S}
    return jwt.encode(claims, _key(), algorithm=_ALG)


def redeem(token: str) -> dict:
    """표를 검증하고 쓴 것으로 적는다 — 두 번째 부름은 BadLink(gone)."""
    try:
        claims = jwt.decode(token, _key(), algorithms=[_ALG])
    except jwt.ExpiredSignatureError:
        raise BadLink("내려받기 주소가 끝났습니다(1분) — 화면에서 다시 누르십시오.", gone=True) from None
    except JWTError:
        raise BadLink("내려받기 주소를 읽을 수 없습니다.") from None
    if claims.get("p") != "dl" or claims.get("k") not in ("file", "outputs") or not claims.get("jti"):
        raise BadLink("내려받기 주소를 읽을 수 없습니다.")
    now = time.time()
    with _lock:
        # 끝난 뒤에도 잠깐 더 적어 둔다 — jose 는 exp 를 초 단위로 보아 끝 무렵 1초 동안 다시 쓰일 틈이 있었다
        for k in [k for k, exp in _used.items() if exp + _KEEP_S < now]:
            _used.pop(k, None)
        if claims["jti"] in _used:
            raise BadLink("이미 쓴 내려받기 주소입니다 — 화면에서 다시 누르십시오.", gone=True)
        _used[claims["jti"]] = float(claims.get("exp") or now + TTL_S)
    return claims
