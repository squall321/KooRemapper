# 게이트웨이 서비스 계정의 묶인 세션 파일 읽기(사용자 결정 12-19 PY A2) — 넓어진 넷(목록 · 하나 · inspect · 내려받기)과 넓히지 않은 나머지
"""사용자 결정 12-19 A2 원문 「KOORM_AUTO_SERVICE_EMAILS 계정은 모든 세션에서 파생을 부를 수 있고(주인 · 보이기는 앞 세션 그대로 · by 에 그 계정),
StepForge 에 묶인 세션(linked_cad.project_id 가 있는 세션)의 파일 목록 · 읽기 · 내려받기도 공개 범위와 상관없이 된다(쓰기는 파생 하나뿐).」

권한이 넓어지는 자리라 촘촘히 잰다 — 묶이지 않은 세션 · 과제 id 가 빈 연결 · 서비스가 아닌 남 · 세션 보기 · 쓰기 여섯 · 다른 읽기(표면 · 가져오기)는
그대로 막힌다. 파생은 test_derive_carryover 가 잰다.
"""
from __future__ import annotations

import hashlib
import shutil
import sys
import uuid
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx
import pytest
from sqlalchemy import delete, select

from app.config import settings
from app.database import SessionLocal
from app.models import Job, Session, SessionFile, User
from app.shared import security, storage

pytestmark = pytest.mark.asyncio(loop_scope="session")
DECK = b"*KEYWORD\n*NODE\n       1       0.0       0.0       0.0\n*END\n"


async def _user(db) -> User:
    u = User(email=f"sl_{uuid.uuid4().hex}@kooremapper.test", password_hash=security.hash_password("x"), is_active=True)
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


async def _session(db, u: User, linked) -> tuple[Session, SessionFile]:
    sid = uuid.uuid4().hex[:26]
    s = Session(id=sid, user_id=u.id, name=f"sl-{sid[:6]}", storage_path=storage.session_rel_dir(u.id, sid), visibility="private",
                linked_cad=linked)
    db.add(s)
    await db.flush()
    p = storage.abs_path(f"{s.storage_path}/deck.k")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(DECK)
    f = SessionFile(session_id=sid, filename="deck.k", rel_path=f"{s.storage_path}/deck.k", kind="input", size_bytes=len(DECK),
                    sha256=hashlib.sha256(DECK).hexdigest(), meta={"nodes": 1})
    db.add(f)
    await db.commit()
    await db.refresh(f)
    return s, f


async def _drop(users):
    async with SessionLocal() as db:
        for u in users:
            sids = (await db.execute(select(Session.id).where(Session.user_id == u.id))).scalars().all()
            await db.execute(delete(Job).where(Job.session_id.in_(sids)))
            await db.execute(delete(SessionFile).where(SessionFile.session_id.in_(sids)))
            await db.execute(delete(Session).where(Session.user_id == u.id))
            await db.execute(delete(User).where(User.id == u.id))
            for sid in sids:
                shutil.rmtree(storage.session_abs_dir(u.id, sid), ignore_errors=True)
        await db.commit()


async def _call(u, method, url, **kw):
    from app.main import create_app
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(), raise_app_exceptions=False), base_url="http://t") as c:
        return await c.request(method, f"/api/v1{url}", headers={"authorization": f"Bearer {security.create_access_token(u.id)}"}, **kw)


async def _reads(u, s, f) -> list[int]:
    return [(await _call(u, "GET", f"/sessions/{s.id}/files")).status_code,
            (await _call(u, "GET", f"/sessions/{s.id}/files/{f.id}")).status_code,
            (await _call(u, "GET", f"/sessions/{s.id}/files/{f.id}/inspect")).status_code,
            (await _call(u, "GET", f"/sessions/{s.id}/files/{f.id}/download")).status_code]


async def test_the_service_account_reads_files_of_a_linked_private_session_only(db, monkeypatch):
    owner, svc, other = await _user(db), await _user(db), await _user(db)
    try:
        monkeypatch.setattr(settings, "auto_service_emails", svc.email)
        linked, lf = await _session(db, owner, {"project_id": "p-123", "revision": None})
        unlinked, uf = await _session(db, owner, None)
        blank, bf = await _session(db, owner, {"project_id": "", "revision": "r1"})
        assert await _reads(svc, linked, lf) == [200, 200, 200, 200]
        r = await _call(svc, "GET", f"/sessions/{linked.id}/files/{lf.id}/download")
        assert r.content == DECK
        listed = (await _call(svc, "GET", f"/sessions/{linked.id}/files")).json()["data"]
        assert [x["filename"] for x in listed] == ["deck.k"]
        assert (await _call(svc, "GET", f"/sessions/{linked.id}/files/{lf.id}/inspect")).json()["data"]["sha256"] == lf.sha256
        # 묶이지 않은 세션 · 과제 id 가 빈 연결 — 넓히지 않는다
        assert await _reads(svc, unlinked, uf) == [404, 404, 404, 404]
        assert await _reads(svc, blank, bf) == [404, 404, 404, 404]
        # 서비스가 아닌 남은 묶인 비공개 세션도 못 읽는다
        assert await _reads(other, linked, lf) == [404, 404, 404, 404]
        # 다른 세션의 파일 id 를 묶인 세션 경로로 — 못 읽는다
        assert (await _call(svc, "GET", f"/sessions/{linked.id}/files/{uf.id}")).status_code == 404
        # 서비스 목록에서 빠지면 그대로 막힌다
        monkeypatch.setattr(settings, "auto_service_emails", "")
        assert await _reads(svc, linked, lf) == [404, 404, 404, 404]
    finally:
        await _drop([owner, svc, other])


async def test_the_service_account_cannot_write_or_see_more_than_files_in_a_linked_session(db, monkeypatch):
    owner, svc = await _user(db), await _user(db)
    try:
        monkeypatch.setattr(settings, "auto_service_emails", svc.email)
        s, f = await _session(db, owner, {"project_id": "p-123", "revision": None})
        mine, _ = await _session(db, svc, None)
        writes = [
            await _call(svc, "POST", f"/sessions/{s.id}/files", files=[("files", ("x.k", DECK, "application/octet-stream"))]),
            await _call(svc, "DELETE", f"/sessions/{s.id}/files/{f.id}"),
            await _call(svc, "PATCH", f"/sessions/{s.id}", json={"name": "바꿈"}),
            await _call(svc, "DELETE", f"/sessions/{s.id}"),
            await _call(svc, "POST", f"/sessions/{s.id}/jobs", json={"operation": "info", "args": {"mesh_file": "deck.k"}}),
            await _call(svc, "PATCH", f"/sessions/{s.id}/parts/1", json={"file_id": f.id, "title": "T"}),
        ]
        assert [r.status_code for r in writes] == [404] * 6, [r.text[:120] for r in writes]
        # 세션 보기 · 표면 · 가져오기(다른 읽기)는 넓히지 않았다
        assert (await _call(svc, "GET", f"/sessions/{s.id}")).status_code == 404
        assert (await _call(svc, "GET", f"/sessions/{s.id}/files/{f.id}/surface-mesh")).status_code == 404
        imp = await _call(svc, "POST", f"/sessions/{mine.id}/files/import", json={"from_session_id": s.id, "file_ids": [f.id]})
        assert imp.status_code == 404
        async with SessionLocal() as db2:
            row = await db2.get(Session, s.id)
            files = (await db2.execute(select(SessionFile).where(SessionFile.session_id == s.id))).scalars().all()
            assert row.name.startswith("sl-") and [x.filename for x in files] == ["deck.k"]
            assert (await db2.execute(select(Job).where(Job.session_id == s.id))).first() is None
    finally:
        await _drop([owner, svc])
