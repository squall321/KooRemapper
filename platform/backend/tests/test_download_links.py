# 한 번 쓰는 내려받기 주소(12-03 콘솔 UX U1) — 표는 60초 · 한 번 · 로그인 토큰과 다른 열쇠 · 받을 때 권한을 다시 본다 · 산출 zip
"""계획 docs/01-plan/features/console-ux-1203.plan.md U1(큰 전송). 머리글 app/shared/download_links.py."""
from __future__ import annotations

import io
import sys
import time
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
            from app.modules.downloads import routes as dl_routes
            assert dl_routes._zip_slots == {}, "흘려 보낸 뒤 자리를 돌려준다"
            assert not (settings.storage_dir / ".dl_tmp").exists() or not list((settings.storage_dir / ".dl_tmp").glob("*.zip")), "임시 파일을 남기지 않는다"
            assert (await c.get(_api(link["path"]))).status_code == 410
            # 동시에 짓는 묶음이 가득이면 429(표는 쓴 뒤라도 다시 받으면 된다)
            again = (await c.post(f"/api/v1/jobs/{jid}/outputs/link", headers=auth(owner))).json()["data"]
            held = [dl_routes._take_zip_slot() for _ in range(dl_routes._ZIP_SLOTS)]
            try:
                busy = await c.get(_api(again["path"]))
                assert busy.status_code == 429 and "짓는 중" in busy.json()["message"]
            finally:
                for k in held:
                    dl_routes._zip_slots.pop(k, None)
    finally:
        await drop(owner, mate)


async def test_zip_names_are_relative_and_unique(tmp_path):
    from app.modules.downloads import routes as dl_routes
    from app.modules.downloads.routes import _arcname, _zip_stream
    seen: set[str] = set()
    assert _arcname("/etc/passwd", seen) == "etc/passwd"
    assert _arcname("../../x.k", seen) == "x.k"
    assert _arcname("x.k", seen) == "x (2).k"
    assert _arcname("noext", seen) == "noext" and _arcname("noext", seen) == "noext (2)"
    # 확장자는 마지막 마디에서만 — 점이 든 폴더 이름을 건드리지 않는다
    assert _arcname("dir.v2/part", seen) == "dir.v2/part" and _arcname("dir.v2/part", seen) == "dir.v2/part (2)"
    assert _arcname("dir.v2/p.k", seen) == "dir.v2/p.k" and _arcname("dir.v2/p.k", seen) == "dir.v2/p (2).k"
    # 흘려 지은 zip 이 온전하다(큰 파일은 여러 조각으로 나온다) · 없는 파일은 적는다 · 자리를 돌려준다
    a = tmp_path / "a.k"
    a.write_bytes(b"A")
    big = tmp_path / "big.k"
    big.write_bytes(bytes(range(256)) * 12_000)          # 약 3 MB(잘 안 줄어드는 바이트)
    chunks = list(_zip_stream([("a.k", a), ("a.k", a), ("big.k", big), ("gone.k", tmp_path / "없음.k")]))
    assert len(chunks) > 2 and dl_routes._zip_slots == {}
    zf = zipfile.ZipFile(io.BytesIO(b"".join(chunks)))
    assert zf.namelist() == ["a.k", "a (2).k", "big.k", "_빠진_파일.txt"]
    assert zf.read("big.k") == big.read_bytes() and zf.testzip() is None
    assert "gone.k" in zf.read("_빠진_파일.txt").decode()


async def test_used_link_stays_refused_past_its_expiry(monkeypatch):
    """끝난 뒤에도 쓴 표를 잠깐 더 기억한다 — jose 는 exp 를 초 단위로 보아 끝 무렵 1초 동안 다시 쓰일 틈이 있었다(검토 12-03)."""
    from app.shared import download_links as links
    tok = links.issue(1, 0, "file", session_id="s", file_id=1)
    claims = links.redeem(tok)
    now = links.time.time()
    monkeypatch.setattr(links.time, "time", lambda: claims["exp"] + 0.5)   # 끝난 직후 — jose 는 아직 받는다
    with pytest.raises(links.BadLink) as e:
        links.redeem(tok)
    assert e.value.gone and "이미 쓴" in str(e.value)
    assert now < claims["exp"]


async def test_a_failed_redeem_from_the_browser_is_a_small_html_page_the_console_can_read(db):
    """받기 실패를 화면에 — 브라우저가 화면으로 연 요청(Accept text/html · 콘솔은 숨은 iframe)이면 같은 원천의 오류 HTML(#dl-error ·
    data-status), 아니면 지금처럼 JSON 봉투(검토 12-04 — <a download> 로 열어 실패가 화면에 없었다). 글은 이스케이프한다."""
    import html as _html
    u = await make_user(db)
    try:
        async with client() as c:
            sid, ids = await _session_with_files(c, u, "a.k")
            link = (await c.post(f"/api/v1/sessions/{sid}/files/{ids['a.k']}/link", headers=auth(u))).json()["data"]
            browser = {"accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
            ok_ = await c.get(_api(link["path"]), headers=browser)
            assert ok_.status_code == 200 and ok_.content.startswith(b"*KEYWORD")      # 받기는 그대로(내려받기)
            again = await c.get(_api(link["path"]), headers=browser)
            assert again.status_code == 410 and again.headers["content-type"].startswith("text/html"), again.headers
            assert 'id="dl-error" data-status="410"' in again.text and "이미 쓴 내려받기 주소입니다" in again.text
            bad = await c.get(_api("/dl/<script>x"), headers=browser)
            assert bad.status_code == 404 and 'data-status="404"' in bad.text and "<script>" not in bad.text
            assert _html.escape("읽을 수 없습니다") in bad.text or "읽을 수 없습니다" in bad.text
            # 화면 요청이 아니면 JSON 봉투 그대로
            plain = await c.get(_api(link["path"]))
            assert plain.status_code == 410 and plain.json()["success"] is False
    finally:
        await drop(u)


async def test_zip_slots_are_taken_when_redeemed_so_simultaneous_redeems_cannot_overshoot(db, monkeypatch):
    """묶음 자리는 받기에서 잠금 안에 잡는다 — 예전엔 생성기가 시작할 때 세어, 응답이 아직 시작되지 않은 받기 넷이 모두 빈 자리로 보고
    상한(셋)을 넘었다(검토 12-04). 흘리기 시작하지 않은 자리는 _ZIP_LEASE_S 뒤 거둔다 · 흘려 끝내면 돌려준다."""
    from starlette.requests import Request
    from fastapi.responses import StreamingResponse
    from app.modules.downloads import routes as dl_routes
    owner = await make_user(db, "DL4")
    try:
        async with client() as c:
            sid, ids = await _session_with_files(c, owner, "o.k")
            jid = ulid.new().str
            async with SessionLocal() as d:
                d.add(Job(id=jid, session_id=sid, user_id=owner.id, operation="info", args={}, status="succeeded", output_file_ids=[ids["o.k"]]))
                await d.commit()
            toks = [(await c.post(f"/api/v1/jobs/{jid}/outputs/link", headers=auth(owner))).json()["data"]["path"].rsplit("/", 1)[1]
                    for _ in range(dl_routes._ZIP_SLOTS + 1)]
        req = Request({"type": "http", "method": "GET", "headers": [], "query_string": b""})
        got = []
        async with SessionLocal() as d:
            for t in toks:                                   # 응답 몸은 아직 흘리지 않았다(같은 순간 들어온 받기들)
                try:
                    got.append(await dl_routes.redeem(t, req, d))
                except dl_routes.HTTPException as exc:
                    got.append(exc.status_code)
        assert [type(x).__name__ if not isinstance(x, int) else x for x in got] == ["StreamingResponse"] * dl_routes._ZIP_SLOTS + [429], got
        assert len(dl_routes._zip_slots) == dl_routes._ZIP_SLOTS
        # 하나를 끝까지 흘리면 그 자리를 돌려준다
        first = got[0]
        assert isinstance(first, StreamingResponse)
        body = b"".join([chunk async for chunk in first.body_iterator])
        assert body.startswith(b"PK") and len(dl_routes._zip_slots) == dl_routes._ZIP_SLOTS - 1
        # 흘리기 시작하지 않은 자리는 시간이 지나면 거둔다
        now = time.monotonic()
        monkeypatch.setattr(dl_routes.time, "monotonic", lambda: now + dl_routes._ZIP_LEASE_S + 1)
        k = dl_routes._take_zip_slot()
        assert k is not None and list(dl_routes._zip_slots) == [k]
    finally:
        dl_routes._zip_slots.clear()
        await drop(owner)


async def test_the_submitter_of_an_auto_run_downloads_its_outputs_like_they_read_the_job(db):
    """산출 묶음 받기의 잡 술어가 잡 읽기와 하나다(jobs/access.viewable_job) — 자동 실행을 낸 사람은 비공개 실행 세션의 잡을 작업 화면에서
    읽듯 산출 zip 도 받는다. 예전엔 내려받기 쪽 사본에 그 길이 빠져 404 였다(검토 12-04). 남은 그대로 404."""
    from app.models import AutoRun
    runner, submitter, other = await make_user(db, "DL5"), await make_user(db, "DL6"), await make_user(db, "DL7")
    run_ref = ulid.new().str
    try:
        async with client() as c:
            sid, ids = await _session_with_files(c, runner, "r.k")
            assert (await c.patch(f"/api/v1/sessions/{sid}", json={"visibility": "private"}, headers=auth(runner))).status_code == 200
            jid = ulid.new().str
            async with SessionLocal() as d:
                d.add(Job(id=jid, session_id=sid, user_id=runner.id, operation="info", args={}, status="succeeded", output_file_ids=[ids["r.k"]]))
                d.add(AutoRun(run_ref=run_ref, idem_key=ulid.new().str.lower() * 2, profile="fullangle_26", subject={"refs": {}},
                              stage="stcx", created_by=submitter.id, run_session_id=sid))
                await d.commit()
            assert (await c.get(f"/api/v1/jobs/{jid}", headers=auth(submitter))).status_code == 200      # 잡 읽기는 원래 됐다
            r = await c.post(f"/api/v1/jobs/{jid}/outputs/link", headers=auth(submitter))
            assert r.status_code == 200, r.text
            got = await c.get(_api(r.json()["data"]["path"]))
            assert got.status_code == 200 and zipfile.ZipFile(io.BytesIO(got.content)).namelist() == ["r.k"]
            assert (await c.post(f"/api/v1/jobs/{jid}/outputs/link", headers=auth(other))).status_code == 404
    finally:
        async with SessionLocal() as d:
            from sqlalchemy import delete
            await d.execute(delete(AutoRun).where(AutoRun.run_ref == run_ref))
            await d.commit()
        await drop(runner, submitter, other)
