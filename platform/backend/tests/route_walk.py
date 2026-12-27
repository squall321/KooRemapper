# 앱의 라우트를 하나씩 — FastAPI 판에 상관없이 붙인 라우터 안까지 편다
"""FastAPI 0.137 무렵부터 `app.include_router` 가 라우트를 펴 넣지 않고 묶음(`_IncludedRouter`) 하나로 단다 — `app.routes` 를
바로 훑던 시험 넷이 배포 이미지의 판(0.139)에서 라우트를 하나도 못 찾았다(2026-12-28 · 개발 환경은 0.136 이라 초록이었다)."""


def flat_routes(app):
    def walk(routes):
        for r in routes:
            inner = getattr(r, "effective_candidates", None)
            if callable(inner):
                yield from walk(inner())
            else:
                yield r
    return list(walk(app.routes))
