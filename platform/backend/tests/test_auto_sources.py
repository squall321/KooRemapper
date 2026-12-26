# 자동 해석의 원천 — 실행 사본은 원천이 아니고 나머지 판정은 그대로이며, 확인한 그 덱만 나간다
"""계획 docs/01-plan/features/codex-carryover-1226.plan.md. 잡은 돌리지 않는다 — 시험이 상태를 바꿔 워커를 흉내 낸다(test_auto_drop 과 같다)."""
from __future__ import annotations

import sys
import uuid
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest
from sqlalchemy import false, select
from sqlalchemy.exc import DBAPIError

from app.config import settings
from app.database import SessionLocal
from app.models import AutoRun, Job, Session, SessionFile
from app.modules.auto import drop, services
from app.modules.auto.services import AutoError
from app.shared import storage
from test_auto_drop import DECK, _cleanup, _counts, _source, _subject, _submit, _user, ready  # noqa: F401 — ready 는 fixture

pytestmark = pytest.mark.asyncio(loop_scope="session")
PROFILE = "fullangle_162"


def _refs(page: dict) -> list[str]:
    return [i["subject"]["refs"]["dynaforge"] for i in page["items"]]


async def test_a_run_copy_is_never_a_source_and_the_same_key_still_finds_the_first_run(db, ready, monkeypatch):
    u = await _user(db)
    try:
        ready(u)
        s = await _source(db, u)
        key = uuid.uuid4().hex * 2
        first, run = await _submit(db, u, s, key)
        copy = await db.get(Session, run.run_session_id)
        peer = await _source(db, u)                         # 덱 지문이 같은 딴 원천
        start = services._encode_cursor(s.updated_at, "")
        for service in (False, True):
            monkeypatch.setattr(settings, "auto_service_emails", u.email if service else "")
            # 한 건씩 읽는다 — 사본을 쪽을 나눈 뒤에 빼면 빈 쪽이나 틀린 complete 가 나온다
            page = await services.changes(db, u, since=start, limit=1)
            last = await services.changes(db, u, since=page["next_since"], limit=1)
            assert (_refs(page), page["complete"], _refs(last), last["complete"]) == ([s.id], False, [peer.id], True)
            assert (await drop.check(db, u, _subject(peer), PROFILE))["ready"], "사본과 지문이 같은 원천까지 막았다"
            held = await drop.check(db, u, _subject(copy), PROFILE)
            assert [(m["kind"], m["name"]) for m in held["missing"]] == [("input", "run_session")] and held["inputs"] == []
        before = await _counts(db)
        with pytest.raises(AutoError) as e:
            await drop.submit(db, u, _subject(copy), PROFILE, uuid.uuid4().hex * 2)
        assert e.value.error == "not_ready" and await _counts(db) == before
        again = await drop.submit(db, u, _subject(copy), PROFILE, key)
        assert again == {"run_ref": first["run_ref"], "state": "running", "created": False}
        await db.delete(copy)                               # 사본을 지워도 원천은 그대로다
        await db.commit()
        assert _refs(await services.changes(db, u, since=start, limit=9)) == [s.id, peer.id]
    finally:
        await _cleanup([u])


async def test_leaving_the_copies_out_changes_nothing_but_the_copies(db, ready, monkeypatch):
    """예전 규칙과 나란히 — 목록은 사본만 빠지고, 원천의 줄 · 확인 · 상태는 글자까지 같다. (과제, 개발 단계)로 접어 마지막 줄을 쓰는 쪽(포털)이
    예전엔 사본을 새 입력으로 읽었다."""
    u = await _user(db)
    try:
        ready(u)
        old = await _source(db, u, rev="dv1", files=(("old.k", DECK),))
        s = await _source(db, u, rev="pv")
        draft = await _source(db, u, task=None, rev=None, files=(("a.k", DECK), ("b.k", DECK)))
        start = services._encode_cursor(old.updated_at, "")
        got, run = await _submit(db, u, s, uuid.uuid4().hex * 2)

        async def seen():
            page = await services.changes(db, u, since=start, limit=50)
            checks = [await drop.check(db, u, _subject(x), PROFILE) for x in (old, s, draft)]
            return page["items"], checks, await drop.status(db, u, got["run_ref"])

        now = await seen()
        with monkeypatch.context() as m:
            m.setattr(services, "run_copy", lambda session_id: false())      # 사본도 싣던 예전 규칙
            was = await seen()
        assert [i for i in was[0] if i["subject"]["refs"]["dynaforge"] != run.run_session_id] == now[0]
        assert len(was[0]) == len(now[0]) + 1 and was[1:] == now[1:]
        assert [c["ready"] for c in now[1]] == [True, True, False]

        def folded(items):
            return {(i["subject"]["project"], i["subject"]["revision"]): i["subject"]["refs"]["dynaforge"] for i in items}
        assert folded(was[0])[("과제-A", "pv")] == run.run_session_id and folded(now[0])[("과제-A", "pv")] == s.id
        assert folded(now[0])[("과제-A", "dv1")] == old.id
    finally:
        await _cleanup([u])


@pytest.mark.parametrize("change", ["content", "row", "file", "session"])
async def test_a_deck_that_changes_after_the_check_is_not_submitted(db, ready, monkeypatch, change):
    u = await _user(db)
    uid = u.id
    try:
        ready(u)
        s = await _source(db, u)
        subject, sid = _subject(s), s.id
        path = storage.abs_path(s.storage_path) / "main.k"
        before, check = await _counts(db), drop.check

        async def then_changed(*args):
            got = await check(*args)
            assert got["ready"]
            f, = await services.session_inputs(db, s)
            if change == "content":
                path.write_bytes(DECK.replace(b"part", b"PART"))
            elif change == "file":
                path.unlink()
            else:
                await db.delete(f)
                await db.flush()
                if change == "row":                          # 이름도 지문도 같지만 다시 올린 파일이다
                    db.add(SessionFile(session_id=sid, filename=f.filename, rel_path=f.rel_path, kind="input",
                                       sha256=f.sha256, size_bytes=f.size_bytes))
                else:
                    await db.delete(s)
                await db.commit()
            return got

        monkeypatch.setattr(drop, "check", then_changed)
        with pytest.raises(AutoError) as e:
            await drop.submit(db, u, subject, PROFILE, uuid.uuid4().hex * 2)
        assert (e.value.error, e.value.extra["missing"][0]["name"]) == ("not_ready", "deck")
        await db.rollback()
        gone = (0, 0, 1) if change == "session" else (0, 0, 0)
        assert await _counts(db) == tuple(b - g for b, g in zip(before, gone))
        left = [p for p in storage.abs_path(str(uid)).rglob("*.k")]
        assert left == ([] if change == "file" else [path]), "내지 않은 덱의 사본이 남았다"
    finally:
        await _cleanup([uid])


@pytest.mark.parametrize("answer", ["aborted", "committed", "unknown", "in_progress"])
async def test_a_lost_commit_answer_removes_the_copy_only_when_the_rollback_is_confirmed(db, ready, monkeypatch, answer):
    """커밋을 보내고 답을 잃으면 실행이 섰는지 모른다 — 섰는데 덱을 지우면 그 실행은 덱이 없다. 되감긴 것이 확인될 때만 지운다."""
    u = await _user(db)
    try:
        ready(u)
        s = await _source(db, u)
        key, before, saved = uuid.uuid4().hex * 2, await _counts(db), {}

        async def nothing():
            pass

        async with SessionLocal() as receiver:
            commit = receiver.commit

            async def lost():
                run, = [r for r in receiver.new if isinstance(r, AutoRun)]
                job, = [r for r in receiver.new if isinstance(r, Job)]
                job.status = "running"                       # 떠 있는 워커가 집지 않게
                await receiver.flush()
                f = (await receiver.execute(select(SessionFile).where(SessionFile.session_id == run.run_session_id))).scalar_one()
                saved.update(ref=run.run_ref, path=storage.abs_path(f.rel_path))
                if answer == "committed":
                    await commit()
                elif answer != "in_progress":
                    await receiver.rollback()
                raise DBAPIError("COMMIT", None, ConnectionError("연결 유실"), connection_invalidated=True)

            with monkeypatch.context() as m:
                m.setattr(receiver, "commit", lost)
                if answer == "unknown":
                    m.setattr(drop, "SessionLocal", lambda: (_ for _ in ()).throw(ConnectionError("물을 수 없다")))
                if answer == "in_progress":
                    m.setattr(receiver, "rollback", nothing)
                with pytest.raises(DBAPIError, match="연결 유실"):
                    await drop.submit(receiver, u, _subject(s), PROFILE, key)
            assert saved["path"].exists() is (answer != "aborted")
        if answer == "committed":                            # 같은 열쇠로 다시 내면 선 실행을 찾고, 그 덱도 그대로다
            again = await drop.submit(db, u, _subject(s), PROFILE, key)
            assert again == {"run_ref": saved["ref"], "state": "running", "created": False}
            assert saved["path"].read_bytes() == DECK and await _counts(db) == tuple(n + 1 for n in before)
        else:
            assert await _counts(db) == before
    finally:
        await _cleanup([u])
