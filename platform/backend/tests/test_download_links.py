# 한 번 쓰는 내려받기 주소(12-03 콘솔 UX U1) — 표는 60초 · 한 번 · 로그인 토큰과 다른 열쇠 · 받을 때 권한을 다시 본다 · 산출 zip
"""계획 docs/01-plan/features/console-ux-1203.plan.md U1(큰 전송). 머리글 app/shared/download_links.py."""
from __future__ import annotations

import io
import sys
import zipfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest
import ulid

from app.config import settings
from app.database import SessionLocal
from app.models import Job, User
from app.shared import security
from group_helpers import auth, client, drop, make_user

pytestmark = pytest.mark.asyncio(loop_scope="session")
DECK = b"*KEYWORD\n*NODE\n       1       0.0       0.0       0.0\n*END\n"


async def _session_with_files(c, u, *names):
    r = await c.post("/api/v1/sessions", json={"name": "내려받기 주소"}, headers=auth(u))
    sid = r.json()["data"]["id"]
    up = await c.post(f"/api/v1/sessions/{sid}/files", files=[("files", (n, DECK + n.encode())) for n in names], headers=auth(u))
    assert up.status_code in (200, 201), up.text
    return sid, {f["filename"]: f["id"] for f in up.json()["data"]}


def _api(path: str) -> str:
    return "/api/v1" + path


async def test_file_link_streams_once_without_bearer_and_rechecks_access(db):
    owner, mate, other = await make_user(db, "DL1"), await make_user(db, "DL1"), await make_user(db, "DL2")
    try:
        async with client() as c:
            sid, ids = await _session_with_files(c, owner, "deck_one.k")
            fid = ids["deck_one.k"]
            r = await c.post(f"/api/v1/sessions/{sid}/files/{fid}/link", headers=auth(owner))
            assert r.status_code == 200, r.text
            link = r.json()["data"]
            assert link["filename"] == "deck_one.k" and link["expires_in"] == 60 and link["path"].startswith("/dl/")
            got = await c.get(_api(link["path"]))                     # 머리 없이
            assert got.status_code == 200 and got.content == DECK + "deck_one.k".encode()
            assert "attachment" in got.headers["content-disposition"]
            again = await c.get(_api(link["path"]))
            assert again.status_code == 410 and "이미 쓴" in again.json()["message"]

            # 같은 그룹은 낼 수 있고 다른 그룹은 404 · 토큰 없이는 401
            assert (await c.post(f"/api/v1/sessions/{sid}/files/{fid}/link", headers=auth(mate))).status_code == 200
            assert (await c.post(f"/api/v1/sessions/{sid}/files/{fid}/link", headers=auth(other))).status_code == 404
            assert (await c.post(f"/api/v1/sessions/{sid}/files/{fid}/link")).status_code == 401

            # 표를 낸 뒤 공개 범위가 닫히면 받을 때 404
            link = (await c.post(f"/api/v1/sessions/{sid}/files/{fid}/link", headers=auth(mate))).json()["data"]
            assert (await c.patch(f"/api/v1/sessions/{sid}", json={"visibility": "private"}, headers=auth(owner))).status_code == 200
            assert (await c.get(_api(link["path"]))).status_code == 404
    finally:
        await drop(owner, mate, other)


async def test_link_is_not_a_login_token_and_dies_with_password_or_time(db, monkeypatch):
    from app.shared import download_links as links
    u = await make_user(db)
    try:
        async with client() as c:
            sid, ids = await _session_with_files(c, u, "a.k")
            fid = ids["a.k"]
            link = (await c.post(f"/api/v1/sessions/{sid}/files/{fid}/link", headers=auth(u))).json()["data"]
            tok = link["path"].split("/")[-1]
            # 내려받기 표는 로그인 토큰으로 못 쓴다 · 로그인 토큰은 내려받기 표로 못 쓴다 · 고친 표는 404
            assert (await c.get("/api/v1/me", headers={"authorization": f"Bearer {tok}"})).status_code == 401
            assert (await c.get(_api(f"/dl/{security.create_access_token(u.id)}"))).status_code == 404
            assert (await c.get(_api(f"/dl/{tok[:-3]}abc"))).status_code == 404
            # 비밀번호를 바꿔 로그인 판이 오르면 끝난다
            async with SessionLocal() as d:
                row = await d.get(User, u.id)
                row.token_version = (row.token_version or 0) + 1
                await d.commit()
            assert (await c.get(_api(link["path"]))).status_code == 404
            async with SessionLocal() as d:
                row = await d.get(User, u.id)
                tv = row.token_version
            # 시간이 지나면 410
            monkeypatch.setattr(links, "TTL_S", -5)
            hdr = {"authorization": f"Bearer {security.create_access_token(u.id, tv)}"}
            old = (await c.post(f"/api/v1/sessions/{sid}/files/{fid}/link", headers=hdr)).json()["data"]
            r = await c.get(_api(old["path"]))
            assert r.status_code == 410 and "끝났습니다" in r.json()["message"]
    finally:
        await drop(u)


async def test_outputs_zip_holds_every_output_and_names_the_missing(db):
    owner, mate = await make_user(db, "DL3"), await make_user(db, "DL3")
    try:
        async with client() as c:
            sid, ids = await _session_with_files(c, owner, "out.k", "sub/part.k", "gone.k")
            # 실물 하나를 지워 「없는 산출」 을 만든다
            from app.models import SessionFile
            from app.shared import storage
            async with SessionLocal() as d:
                gone = await d.get(SessionFile, ids["gone.k"])
                storage.abs_path(gone.rel_path).unlink()
                jid, empty = ulid.new().str, ulid.new().str
                d.add(Job(id=jid, session_id=sid, user_id=owner.id, operation="info", args={}, status="succeeded",
                          output_file_ids=[ids["out.k"], ids["sub/part.k"], ids["gone.k"], 987654321]))
                d.add(Job(id=empty, session_id=sid, user_id=owner.id, operation="info", args={}, status="succeeded"))
                await d.commit()
            assert (await c.post(f"/api/v1/jobs/{empty}/outputs/link", headers=auth(owner))).status_code == 409
            r = await c.post(f"/api/v1/jobs/{jid}/outputs/link", headers=auth(mate))      # 같은 그룹도 받는다
            assert r.status_code == 200, r.text
            link = r.json()["data"]
            assert link["filename"] == f"info-{jid}-outputs.zip"
            got = await c.get(_api(link["path"]))
            assert got.status_code == 200 and got.headers["content-type"] == "application/zip"
            zf = zipfile.ZipFile(io.BytesIO(got.content))
            names = zf.namelist()
            assert names[:2] == ["out.k", "sub/part.k"] and "_빠진_파일.txt" in names, names
            assert zf.read("sub/part.k") == DECK + b"sub/part.k"
            note = zf.read("_빠진_파일.txt").decode()
            assert "gone.k" in note and "987654321" in note
            assert not list((settings.storage_dir / ".dl_tmp").glob("*.zip")), "보낸 묶음은 응답 뒤 지운다"
            assert (await c.get(_api(link["path"]))).status_code == 410
    finally:
        await drop(owner, mate)


async def test_zip_names_are_relative_and_unique(tmp_path):
    from app.modules.downloads.routes import _arcname, _build_zip
    seen: set[str] = set()
    assert _arcname("/etc/passwd", seen) == "etc/passwd"
    assert _arcname("../../x.k", seen) == "x.k"
    assert _arcname("x.k", seen) == "x (2).k"
    assert _arcname("noext", seen) == "noext" and _arcname("noext", seen) == "noext (2)"
    p = tmp_path / "a.k"
    p.write_bytes(b"A")
    z = _build_zip([("a.k", p), ("a.k", p)], tmp_path / "t")
    assert zipfile.ZipFile(z).namelist() == ["a.k", "a (2).k"]
