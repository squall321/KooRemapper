# 같은 그룹 공유(사용자 결정 12-01) — 포털이 서명한 소속을 그룹으로 받고, 새 세션은 같은 그룹 공개로 시작하고, 같은 그룹 사람은 보고 · 받고 · 내 세션으로 가져온다
"""계획 docs/01-plan/features/group-share-1201.plan.md.

그룹은 `users.department` 다. 게이트웨이가 서명해 보낸 소속(X-Heax-User-Affiliation + X-Heax-Aff-Proof — 이메일에 묶인 hmac)이 오면 그 값으로
맞추고(관리자 값보다 이긴다), 머리가 없거나 틀리면 그대로 둔다. 콘솔(브라우저) 길에는 머리가 오지 않아 관리자가 넣은 값이 그룹이다(포털 확인
12-01).
"""
from __future__ import annotations

import hashlib
import hmac
import shutil
import sys
import time
import uuid
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx
import pytest
from sqlalchemy import delete, select

from app.config import settings
from app.database import SessionLocal
from app.models import Session, SessionFile, User
from app.shared import security, storage

pytestmark = pytest.mark.asyncio(loop_scope="session")
SECRET = "test-gateway-secret"


def _sign(email: str, aff: str, exp: int | None = None) -> dict:
    exp = exp or int(time.time()) + 300
    msg = f"v1|{email.strip().lower()}|{aff}|{exp}"
    return {"x-heax-user-affiliation": aff,
            "x-heax-aff-proof": "v1.%d.%s" % (exp, hmac.new(SECRET.encode(), msg.encode(), hashlib.sha256).hexdigest())}


async def _user(db, department=None) -> User:
    u = User(email=f"gs_{uuid.uuid4().hex}@kooremapper.test", password_hash=security.hash_password("x"), is_active=True,
             department=department)
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


def _client():
    from app.main import create_app
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(), raise_app_exceptions=False), base_url="http://t")


def _auth(u: User, **extra) -> dict:
    return {"authorization": f"Bearer {security.create_access_token(u.id)}", **extra}


async def _drop(*users: User):
    async with SessionLocal() as db:
        for u in users:
            sids = (await db.execute(select(Session.id).where(Session.user_id == u.id))).scalars().all()
            await db.execute(delete(SessionFile).where(SessionFile.session_id.in_(sids)))
            await db.execute(delete(Session).where(Session.user_id == u.id))
            await db.execute(delete(User).where(User.id == u.id))
            for sid in sids:
                shutil.rmtree(storage.session_abs_dir(u.id, sid), ignore_errors=True)
        await db.commit()


async def _dept(uid: int) -> str | None:
    async with SessionLocal() as db:
        return (await db.get(User, uid)).department


@pytest.fixture()
def signed(monkeypatch):
    monkeypatch.setattr(settings, "heax_gateway_secret", SECRET)


# ── 그룹 받기 ──────────────────────────────────────────────────────────────

async def test_a_signed_affiliation_becomes_the_group_and_beats_the_admin_value(db, signed):
    u = await _user(db, department="ADMIN-SET")
    try:
        async with _client() as c:
            assert (await c.get("/api/v1/me", headers=_auth(u))).status_code == 200
            assert await _dept(u.id) == "ADMIN-SET", "머리 없는 호출(콘솔)이 관리자 값을 지웠다"
            forged = {**_sign(u.email, "CAEG"), "x-heax-user-affiliation": "OTHER"}
            await c.get("/api/v1/me", headers=_auth(u, **forged))
            assert await _dept(u.id) == "ADMIN-SET", "서명이 안 맞는 소속을 받았다(권한 상승)"
            await c.get("/api/v1/me", headers=_auth(u, **_sign(u.email, "CAEG")))
            assert await _dept(u.id) == "CAEG", "서명된 소속이 그룹이 되지 않았다"
            me = (await c.get("/api/v1/me", headers=_auth(u))).json()["data"]
            assert me.get("department") == "CAEG", me
    finally:
        await _drop(u)


async def test_without_a_gateway_secret_nothing_is_taken(db, monkeypatch):
    monkeypatch.setattr(settings, "heax_gateway_secret", "")
    u = await _user(db)
    try:
        async with _client() as c:
            await c.get("/api/v1/me", headers=_auth(u, **_sign(u.email, "CAEG")))
        assert await _dept(u.id) is None
    finally:
        await _drop(u)


# ── 기본 · 보기 ────────────────────────────────────────────────────────────

async def test_new_sessions_start_shared_with_the_group_and_others_see_them_read_only(db):
    a, b, c_other, nobody = await _user(db, "G1"), await _user(db, "G1"), await _user(db, "G2"), await _user(db)
    try:
        async with _client() as c:
            s = (await c.post("/api/v1/sessions", json={"name": "공유 덱"}, headers=_auth(a))).json()["data"]
            assert (s["visibility"], s["mine"]) == ("department", True), s
            priv = (await c.post("/api/v1/sessions", json={"name": "비공개", "visibility": "private"}, headers=_auth(a))).json()["data"]
            assert priv["visibility"] == "private"
            up = await c.post(f"/api/v1/sessions/{s['id']}/files", files={"files": ("main.k", b"*KEYWORD\n*END\n")}, headers=_auth(a))
            assert up.status_code == 201, up.text
            fid = up.json()["data"][0]["id"]
            seen = {x["id"]: x for x in (await c.get("/api/v1/sessions", headers=_auth(b))).json()["data"]}
            assert s["id"] in seen and priv["id"] not in seen, "같은 그룹의 공개 세션만 보여야 한다"
            assert seen[s["id"]]["mine"] is False and seen[s["id"]]["owner"]["email"] == a.email
            got = await c.get(f"/api/v1/sessions/{s['id']}/files/{fid}/download", headers=_auth(b))
            assert got.status_code == 200 and got.content == b"*KEYWORD\n*END\n"
            assert (await c.post(f"/api/v1/sessions/{s['id']}/files", files={"files": ("x.k", b"*END\n")},
                                 headers=_auth(b))).status_code == 404, "남의 세션에 올렸다(읽기 전용이어야 한다)"
            for outsider in (c_other, nobody):
                assert (await c.get(f"/api/v1/sessions/{s['id']}", headers=_auth(outsider))).status_code == 404, outsider.department
            mine_only = (await c.post("/api/v1/sessions", json={"name": "그룹 없는 사람"}, headers=_auth(nobody))).json()["data"]
            assert (await c.get(f"/api/v1/sessions/{mine_only['id']}", headers=_auth(a))).status_code == 404, \
                "그룹이 빈 사람의 세션이 남에게 보였다(빈 값끼리 맞추면 안 된다)"
    finally:
        await _drop(a, b, c_other, nobody)


# ── 내 세션으로 가져오기 ───────────────────────────────────────────────────

async def test_a_group_member_imports_files_into_their_own_session_with_the_source_recorded(db):
    a, b, outsider = await _user(db, "G1"), await _user(db, "G1"), await _user(db, "G2")
    try:
        async with _client() as c:
            src = (await c.post("/api/v1/sessions", json={"name": "원본"}, headers=_auth(a))).json()["data"]
            files = [("files", ("main.k", b"*KEYWORD\n*INCLUDE\nsub/part.k\n*END\n")), ("files", ("sub/part.k", b"*NODE\n*END\n"))]
            ids = [f["id"] for f in (await c.post(f"/api/v1/sessions/{src['id']}/files", files=files, headers=_auth(a))).json()["data"]]
            mine = (await c.post("/api/v1/sessions", json={"name": "내 작업"}, headers=_auth(b))).json()["data"]
            r = await c.post(f"/api/v1/sessions/{mine['id']}/files/import", json={"from_session_id": src["id"], "file_ids": ids},
                             headers=_auth(b))
            assert r.status_code == 201, r.text
            got = r.json()["data"]
            assert sorted(f["filename"] for f in got) == ["main.k", "sub/part.k"], "상대 경로(인클루드 꼴)를 잃었다"
            src_by_name = {f["filename"]: f for f in (await c.get(f"/api/v1/sessions/{src['id']}", headers=_auth(a))).json()["data"]["files"]}
            for f in got:
                fr = f["meta"]["imported_from"]
                assert (fr["session_id"], fr["owner"], fr["sha256"]) == (src["id"], a.email, src_by_name[f["filename"]]["sha256"]), fr
                assert f["sha256"] == src_by_name[f["filename"]]["sha256"]
            assert "INCLUDE" not in r.json()["message"], r.json()["message"]       # 인클루드까지 함께 와서 빠진 것이 없다
            assert len(src_by_name) == 2, "원본 세션이 바뀌었다"
            # 출처는 잰 값이 아니다 — 인클루드가 뒤따라 들어와 가리키는 덱을 다시 재도(_reinspect_includers) 남는다.
            # 응답 행은 다시 재기 전에 찍혀서, 저장된 행을 읽어야 보인다(12-01 화면 확인 — main.k 출처가 사라졌다).
            async def stored():
                return {f["filename"]: f for f in (await c.get(f"/api/v1/sessions/{mine['id']}", headers=_auth(b))).json()["data"]["files"]}
            now = await stored()
            assert all("imported_from" in now[n]["meta"] for n in ("main.k", "sub/part.k")), {n: sorted(f["meta"]) for n, f in now.items()}
            up = await c.post(f"/api/v1/sessions/{mine['id']}/files", files=[("files", ("part.k", b"*NODE\n*END\n"))], headers=_auth(b))
            assert up.status_code in (200, 201), up.text
            assert "imported_from" in (await stored())["main.k"]["meta"], "주인이 인클루드를 올려 덱을 다시 재자 출처가 사라졌다"
            # 거절 — 남의 세션으로 · 안 보이는 원본에서 · 같은 세션 · 없는 파일(아무것도 안 가져온다)
            # 남의 세션(보이기만 하는 원본)을 대상으로 — 내 세션에 있는 파일이라도 넣지 못한다
            into_theirs = await c.post(f"/api/v1/sessions/{src['id']}/files/import",
                                       json={"from_session_id": mine["id"], "file_ids": [got[0]["id"]]}, headers=_auth(b))
            assert into_theirs.status_code == 404, into_theirs.text
            other = (await c.post("/api/v1/sessions", json={"name": "남"}, headers=_auth(outsider))).json()["data"]
            assert (await c.post(f"/api/v1/sessions/{other['id']}/files/import", json={"from_session_id": src["id"], "file_ids": ids[:1]},
                                 headers=_auth(outsider))).status_code == 404
            assert (await c.post(f"/api/v1/sessions/{mine['id']}/files/import", json={"from_session_id": mine["id"], "file_ids": [1]},
                                 headers=_auth(b))).status_code == 400
            before = len((await c.get(f"/api/v1/sessions/{mine['id']}", headers=_auth(b))).json()["data"]["files"])
            bad = await c.post(f"/api/v1/sessions/{mine['id']}/files/import", json={"from_session_id": src["id"], "file_ids": [ids[0], 10**12]},
                               headers=_auth(b))
            assert bad.status_code == 404
            assert len((await c.get(f"/api/v1/sessions/{mine['id']}", headers=_auth(b))).json()["data"]["files"]) == before, \
                "하나를 못 찾았는데 나머지를 가져왔다"
    finally:
        await _drop(a, b, outsider)


# ── 관리자가 넣는 그룹 ─────────────────────────────────────────────────────

async def test_an_admin_sets_and_clears_a_group(db):
    admin, u = await _user(db), await _user(db)
    try:
        async with SessionLocal() as s:
            row = await s.get(User, admin.id)
            row.is_system_admin = True
            await s.commit()
        async with _client() as c:
            r = await c.patch(f"/api/v1/admin/users/{u.id}", json={"department": " CAEG "}, headers=_auth(admin))
            assert r.status_code == 200 and r.json()["data"]["department"] == "CAEG", r.text
            r = await c.patch(f"/api/v1/admin/users/{u.id}", json={"department": ""}, headers=_auth(admin))
            assert r.json()["data"]["department"] is None
    finally:
        await _drop(admin, u)
