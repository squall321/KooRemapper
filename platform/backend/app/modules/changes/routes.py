# 바뀐 것 목록 REST(GET /changes · 포털 공통 계약 R1) — MCP list_changes 가 부른다
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models import User
from app.modules.changes import services as svc
from app.shared.affiliation import verified_affiliation
from app.shared.auth import get_current_user
from app.shared.responses import ok

router = APIRouter(tags=["changes"])


def _kinds(raw: str | None) -> list[str] | None:
    """쉼표 목록 → 사건 이름(겹침 없이 · 준 순서). 비면 None(일곱 모두). 모르는 이름은 400."""
    picked = list(dict.fromkeys(x.strip() for x in (raw or "").split(",") if x.strip()))
    bad = [k for k in picked if k not in svc.EVENTS]
    if bad:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            f"모르는 사건 이름 — {', '.join(bad[:10])}(받는 것: {', '.join(svc.EVENTS)})")
    return picked or None


@router.get("/changes")
async def list_changes(
    request: Request,
    cursor: str | None = Query(default=None, max_length=512,
                               description="앞 호출의 next_cursor — 비우면 since 부터(since 도 없으면 맨 처음부터)"),
    since: datetime | None = Query(default=None, description="이 시각 이후(같은 시각 포함)의 사건만 — ISO 8601, 시간대가 없으면 UTC"),
    kinds: str | None = Query(default=None, max_length=1000, description="사건 이름을 쉼표로 — 비우면 모두"),
    limit: int = Query(default=svc.LIMIT_DEFAULT, ge=1, le=svc.LIMIT_MAX),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """바뀐 것 목록 — 부른 사람이 읽을 수 있는 사건을 (시각 · 이름 · id) 오름차순으로 한 쪽씩 낸다(포털 공통 계약 R1).

    사건 이름은 `dynaforge.session.created` · `file.uploaded` · `job.finished` · `report.ingested` · `campaign_run.ingested` ·
    `auto_run.finished` · `recipe_run.finished`(모두 `dynaforge.` 머리). 줄마다 event · at · id · session_id(없으면 null)와 싸게 얻는 요약
    칸. 다음 쪽은 `next_cursor` 를 그대로 `cursor` 로 준다 — 같은 시각이 여럿이어도 겹치거나 빠지지 않는다. `truncated` 가 참이면 더 있다.
    사건이 없으면 `next_cursor` 는 받은 커서 그대로다. 커서를 못 읽으면 400. 다시 받은 캠페인 런은 같은 (event, id) 가 새 시각으로 다시
    오므로 받는 쪽은 (event, id, at) 으로 겹침을 거른다.

    늦게 커밋되는 사건도 빠지지 않는다 — 아직 열린 DB 트랜잭션 가운데 가장 먼저 시작한 때(그리고 읽은 때 − 1초) 이후의 사건은 미루고,
    그 트랜잭션이 끝나면 다음 호출에 낸다. 미룬 사건이 있으면 `held_back_since`(울타리 시각 · 커서는 이 시각을 넘지 않는다)와
    `held_back`(까닭 글)이 실리고, 없으면 둘 다 null 이다. 긴 쓰기(큰 덱 검사 · 리포트 반입)가 열린 동안 목록은 기다린다.

    시야는 각 대상의 읽기와 같다 — 세션 · 파일 · 잡은 세션이 보이면(잡은 주인 · 낸 자동 실행도), 리포트는 리포트 읽기 술어, 캠페인 런은 캠페인 주인, 자동
    실행은 만든 사람, 레시피 실행은 돌린 사람(시스템 관리자는 모두). 게이트웨이 서비스 계정(KOORM_AUTO_SERVICE_EMAILS)은 모든 사건을 보되
    머리 칸(event · at · id · session_id)만 받는다 — 요약 칸이 없고, 내용은 사용자 신원으로 다시 읽는다. 울타리의 근거는
    changes/services.py 머리글.
    """
    picked = _kinds(kinds)
    aff = verified_affiliation(request.headers, user.email, settings.heax_gateway_secret)
    try:
        got = await svc.changes(db, user, affiliation=aff, cursor=cursor, since=since, kinds=picked, limit=limit)
    except svc.BadCursor as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))
    n = len(got["events"])
    return ok({**got, "environment": settings.environment},
              message=f"사건 {n}건" + (" — 더 있습니다(next_cursor 로 이어 받으십시오)" if got["truncated"] else "")
              + (f" — {got['held_back']}" if got["held_back"] else ""))
