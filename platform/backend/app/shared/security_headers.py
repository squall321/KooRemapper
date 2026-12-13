# 모든 응답에 보안 머리를 거는 ASGI 미들웨어 — 콘솔 문서(SPA index)에는 CSP · Permissions-Policy 까지(보안 검토 R3 · 사용자 결정 12-12)
"""왜 여기(FastAPI)인가 (2026-12-12, 보안 검토 R3 · 사용자 결정 「큰 판에서 FastAPI 미들웨어 한 곳에 건다」).

보안 머리가 어느 층에도 없었다(콘솔 · nginx · FastAPI · 허브 게이트웨이). 허브 게이트웨이(Caddy)는 nginx 를 거치지 않고 127.0.0.1:8700 에
바로 붙으므로 nginx 에만 걸면 운영 길에는 빠진다 — 그래서 모든 길이 지나는 이 앱에서 건다.

- 모든 응답 — `X-Content-Type-Options: nosniff` · `X-Frame-Options: SAMEORIGIN` · `Referrer-Policy: same-origin`. DENY 가 아니라 SAMEORIGIN 인
  까닭은 콘솔의 받기 틀(followLink)이 같은 원천의 /api/v1/dl 오류 HTML 을 틀로 읽어서다.
- 문서(콘솔 SPA 의 index — 허브 서브패스 index.portal.html 도) — CSP 와 Permissions-Policy. 문서는 「text/html 이고 /api/ 밖」 으로 가른다
  (/api 아래의 HTML 은 Swagger 화면 · 받기 오류 쪽뿐이다).
  - ⚠ 원본 리포트(blob 주소 · sandbox 틀)는 이 문서의 CSP 를 물려받는다(CSP3 정책 그릇). 그래서 script-src · style-src 는 걸지 않는다 — 리포트의
    인라인 스크립트 · 그림이 깨진다. 거는 지시어는 리포트를 깨지 않는 것뿐이다(e2e test_report_sandbox 가 그림 · 내려받기 · 복사를 잰다).
  - frame-ancestors 'self' — 다른 원천이 콘솔을 틀에 싣지 못한다(허브는 새 탭으로 열고 포털의 틀은 같은 원천이다 — 12-12 잼).
  - frame-src 'self' blob: — 콘솔의 틀은 리포트(blob)와 받기(같은 원천) 둘뿐이다. 리포트가 제 틀을 바깥 주소로 옮기지 못한다.
  - connect-src · img-src 는 먼저 Report-Only 로 걸어 관문 e2e 와 실제 리포트 표본(구면 넷 · deep 하나)에서 위반을 쟀다(사용자 결정 「Report-Only 로
    재 본 뒤 건다」 · 12-12 — 콘솔 코드 · 리포트 본문이 낸 위반 0, 잰 표는 맥락 노트 16절).
    - img-src 'self' data: blob: — 위반 0 이라 CSP 로 옮겨 걸었다. 리포트가 받은 값을 그림 주소로 바깥에 보내는 길이 막힌다.
    - connect-src 'self' blob: — 측정이 덮지 못하던 콘솔 길이 있었다 — CAD 3D 뷰어(three.js GLTFLoader)는 크롬에서 GLB 안 그림을 fetch(blob:) 로
      읽는데 'self' 만이면 막힌다. 사용자 결정(12-12 Q1) 「connect-src 'self' blob: 로 건다 — blob: 은 브라우저 안 주소라 바깥으로 보내는 길은 'self'
      와 같이 막히고, 그림 든 GLB 의 텍스처도 산다.」 로 CSP 에 걸었다(e2e test_cad_viewer_texture 가 그림 든 glb 로 잰다). Report-Only 머리는 남는
      지시어가 없어 뺐다.
  - Permissions-Policy — clipboard-read · 카메라 · 마이크 따위를 끈다. clipboard-write 는 좁히지 않는다(리포트 「복사」 — 틀의
    allow="clipboard-write" 가 넘기는 쓰기를 머리가 끊지 않게).
- 처리하지 못한 예외의 500 은 Starlette 의 ServerErrorMiddleware(이 미들웨어보다 바깥)가 낸다 — 그 응답에는 오류 처리기(app/shared/errors.py)가
  COMMON_HEADERS 를 싣는다.
- 라우트가 같은 이름의 머리를 이미 실었으면 그 값을 둔다 — 두 줄이 되지 않고, 라우트가 고른 더 엄한 값을 덮지 않는다(12-12 에는 그런 라우트가 없다).
"""
from __future__ import annotations

from starlette.types import ASGIApp, Message, Receive, Scope, Send

COMMON_HEADERS: dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "SAMEORIGIN",
    "Referrer-Policy": "same-origin",
}
CSP = ("frame-ancestors 'self'; frame-src 'self' blob:; object-src 'none'; base-uri 'self'; form-action 'self'; img-src 'self' data: blob:; "
       "connect-src 'self' blob:")
PERMISSIONS_POLICY = ("clipboard-read=(), camera=(), microphone=(), geolocation=(), usb=(), serial=(), hid=(), payment=(), "
                      "display-capture=()")
DOCUMENT_HEADERS: dict[str, str] = {
    "Content-Security-Policy": CSP,
    "Permissions-Policy": PERMISSIONS_POLICY,
}

_COMMON = [(k.lower().encode(), v.encode()) for k, v in COMMON_HEADERS.items()]
_DOCUMENT = [(k.lower().encode(), v.encode()) for k, v in DOCUMENT_HEADERS.items()]


def is_document(path: str, content_type: bytes) -> bool:
    """콘솔 문서인가 — text/html 이고 /api/ 밖(SPA index · 허브 서브패스 index)."""
    return content_type.split(b";", 1)[0].strip().lower() == b"text/html" and not path.startswith("/api/")


class SecurityHeaders:
    """응답 시작 머리에 보안 머리를 건다 — 본문은 건드리지 않는다(흘려 보내는 받기 · zip 도 그대로)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path") or ""

        async def _send(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers") or [])
                have = {k.lower() for k, _ in headers}
                ctype = next((v for k, v in headers if k.lower() == b"content-type"), b"")
                ours = _COMMON + _DOCUMENT if is_document(path, ctype) else _COMMON
                headers += [(k, v) for k, v in ours if k not in have]
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, _send)
