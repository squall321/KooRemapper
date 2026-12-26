# 「지금 볼 것」 REST(GET /attention) — 대시보드의 첫 칸과 MCP get_guide 가 부른다
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import User
from app.modules.attention import services as svc
from app.shared.auth import get_current_user
from app.shared.responses import ok

router = APIRouter(tags=["attention"])


@router.get("/attention")
async def list_attention(
    limit: int = Query(default=12, ge=1, le=50),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """내 세션에서 지금 볼 것 — 급한 차례(error · warn · info, 같은 급이면 새것 먼저)로 {level, kind, title, detail, href(콘솔 주소), session_id, session_name, at, ref}.

    kind — job_failed(그 세션에서 그 오퍼레이션의 마지막 시도가 실패 · 7일) · deck_error(덱 요지에 오류가 있다) · deck_returned(부품 앱이 돌려준 뒤 작업도, 갈라진 세션도 없는 덱 ·
    7일) · report_critical(위험 소견이 있는 새 리포트 셋 · 14일). `running` 은 도는 내 작업이다. 덱은 최근에 고친 세션 40개까지만 본다(더 있으면 `capped`)."""
    return ok(await svc.attention(db, user, limit))
