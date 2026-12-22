# 같은 그룹 공유 · 보기 시험이 함께 쓰는 도우미 — 시험 사용자 · 앱 클라이언트 · 토큰 머리 · 뒷정리(세션째 — 작업 · 리포트는 DB 가 함께 지운다)
from __future__ import annotations

import shutil
import uuid

import httpx
from sqlalchemy import delete, select

from app.database import SessionLocal
from app.models import Session, SessionFile, User
from app.shared import security, storage


async def make_user(db, department=None) -> User:
    u = User(email=f"gs_{uuid.uuid4().hex}@kooremapper.test", password_hash=security.hash_password("x"), is_active=True,
             department=department)
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


def client(base_url="http://t", peer="127.0.0.1"):
    from app.main import create_app
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(), raise_app_exceptions=False, client=(peer, 123)), base_url=base_url)


def auth(u: User, **extra) -> dict:
    return {"authorization": f"Bearer {security.create_access_token(u.id)}", **extra}


async def drop(*users: User):
    async with SessionLocal() as db:
        for u in users:
            sids = (await db.execute(select(Session.id).where(Session.user_id == u.id))).scalars().all()
            await db.execute(delete(SessionFile).where(SessionFile.session_id.in_(sids)))
            await db.execute(delete(Session).where(Session.user_id == u.id))
            await db.execute(delete(User).where(User.id == u.id))
            for sid in sids:
                shutil.rmtree(storage.session_abs_dir(u.id, sid), ignore_errors=True)
        await db.commit()
