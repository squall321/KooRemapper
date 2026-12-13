# 잡 읽기 술어 하나 — 잡 읽기 라우트(GET /jobs/{id} · 로그 · 산출 · 진단)와 산출 묶음 받기(downloads)가 함께 쓴다
"""두 벌로 두면 갈린다 — 예전엔 내려받기 쪽 사본에 「낸 자동 실행의 실행 세션」 길이 빠져, 낸 사람이 작업 화면은 열어도 산출 zip 은 404 였다
(검토 12-04)."""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Job, User
from app.modules.auto import services as auto_svc
from app.modules.sessions.services import get_viewable_session


async def viewable_job(db: AsyncSession, user: User, job_id: str) -> Job | None:
    """잡 주인이거나 잡이 든 세션이 보이면(같은 그룹 보기 · 12-02 — 세션 공개 범위 판정 그대로), 또는 잡이 부른 사람이 낸 자동 실행의
    실행 세션에 들었으면(12-03 「낸 사람에게 그 리포트 읽기」 — 실행 세션은 비공개 그대로) 그 잡, 아니면 None."""
    job = await db.get(Job, job_id)
    if job is not None and (job.user_id == user.id
                            or (job.session_id and await get_viewable_session(db, user, job.session_id) is not None)
                            or await auto_svc.is_submitted_run_session(db, user, job.session_id)):
        return job
    return None
