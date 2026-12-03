"""Async SQLAlchemy engine + session + declarative base."""
from __future__ import annotations

from collections.abc import AsyncGenerator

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
