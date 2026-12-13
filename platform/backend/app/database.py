"""Async SQLAlchemy engine + session + declarative base."""
from __future__ import annotations

from collections.abc import AsyncGenerator

from fastapi import Depends
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.config import settings

# 앱 접속(API · 워커)마다 거는 세션 설정 — 트랜잭션을 연 채 잊은 접속은 DB 가 db_idle_in_txn_timeout_s 뒤에 끊는다(사용자 결정 「유휴
# 트랜잭션 30분 한도」). 바뀐 것 목록의 울타리가 그런 접속에 멈춰 있는 시간의 상한이다. DB 전역 설정이 아니라 이 접속들에만 건다.
CONNECT_ARGS = {"server_settings": {"idle_in_transaction_session_timeout": f"{max(0, settings.db_idle_in_txn_timeout_s)}s"}}

engine = create_async_engine(
    settings.database_url,
    echo=False,
    pool_pre_ping=True,
    connect_args=CONNECT_ARGS,
)

SessionLocal = async_sessionmaker(
    bind=engine,
    expire_on_commit=False,
    class_=AsyncSession,
)


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency — yields a session, commits on success, rolls back on error."""
    async with SessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def end_request_transaction(db: AsyncSession = Depends(get_db)) -> AsyncGenerator[None, None]:
    """라우트가 돌아온 뒤 · 응답 본문을 보내기 **전에** 그 요청의 DB 세션을 닫는다(트랜잭션 끝 · 연결 반납). 앱 전체에 함수 범위로 건다
    (main.create_app — `Depends(…, scope="function")`).

    get_db 는 요청 범위라 FastAPI(0.136 · 운영 0.139)가 본문을 다 보낸 **뒤에야** 닫는다 — 느린 받는 쪽(파일 · surface.krsm · NDJSON · 큰
    JSON)이 받는 내내 그 요청의 트랜잭션이 idle in transaction 으로 남아 바뀐 것 목록의 울타리를 그 시작에 묶었다(검토 2차). 라우트의
    get_db 만 함수 범위로 바꾸면 안 된다 — 의존성 캐시 열쇠에 범위가 들어 있어 인증(get_current_user → get_db, 요청 범위)과 세션이 갈리고
    인증이 연 트랜잭션은 그대로 남는다. 그래서 같은 get_db(같은 세션)에 기대는 함수 범위 의존성 하나가 닫는다.
    닫기는 커밋하지 않은 것을 되돌린다 — 예전에 get_db 가 닫을 때와 같다. 불러온 객체는 떼어 낼 뿐 만료하지 않아 이미 읽은 칸은 응답 쪽
    (스트리밍 생성기)이 그대로 쓴다. 응답 직렬화는 이 닫기 **앞**이다(FastAPI 가 라우트 처리 안에서 응답을 만든다)."""
    try:
        yield
    finally:
        await db.close()
