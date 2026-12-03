# 바뀐 것 목록의 울타리 — 열린 트랜잭션 뒤의 사건을 미뤘다 커밋되면 낸다 · 늦은 업로드 · 가려진 세션 · 사건 시각은 쓰는 트랜잭션 안의 DB 시각
"""계획 docs/01-plan/features/finish-all-1203.plan.md 갈래 α(B1) 검토 반영 — 늦게 커밋되는 사건이 빠지지 않게(사용자 결정 「열린 트랜잭션으로 막기」).

울타리(changes/services.py 머리글)는 「열린 트랜잭션이 아직 적지 않은 사건의 시각은 그 트랜잭션의 시작 시각 이상이다」 에 기댄다. 쓰는 쪽이
트랜잭션 밖에서 잰 시각(스캔 첫 시각 · 파이썬 시계)을 적으면 그 기댐이 깨진다 — 여기서 쓰는 자리도 못박는다.

공유 시험 DB 라 다른 세션의 열린 트랜잭션이 울타리를 더 앞으로 당길 수 있다 — 「미뤘다」 는 그래도 참이고, 「나왔다」 는 잠깐씩 다시 묻는다.
"""
from __future__ import annotations

import asyncio
import re
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest
import ulid
from sqlalchemy import func, text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

import app as app_pkg
import app.modules.sessions.services as ssvc
from app.config import settings
from app.database import SessionLocal, engine
from app.models import ImpactCase, ImpactReport, Job, Session
from app.modules.changes import services as svc
from app.shared import security, storage
from app.worker import postprocess_return as pr
from group_helpers import auth, client, drop, make_user

pytestmark = pytest.mark.asyncio(loop_scope="session")
API = "/api/v1/changes"
_SLACK = 30          # 다른 세션의 트랜잭션이 울타리를 쥐고 있을 때 기다리는 상한(초)


async def _feed(c, u, **params) -> dict:
    r = await c.get(API, params={"limit": 500, **params}, headers=auth(u))
    assert r.status_code == 200, r.text
    return r.json()["data"]


async def _until(c, u, want: list[str], **params) -> dict:
    """사건 id 가 want 와 같아질 때까지(또는 _SLACK 초) 다시 묻는다 — 마지막 응답을 돌려준다."""
    deadline = time.monotonic() + _SLACK
    while True:
        d = await _feed(c, u, **params)
        if [e["id"] for e in d["events"]] == want or time.monotonic() > deadline:
            return d
        await asyncio.sleep(0.4)


async def _user():
    """시험 사용자 — 제 세션에서 만들고 닫는다. `db` 고정물의 세션은 refresh 가 연 읽기 트랜잭션을 시험 내내 쥐고 있어 울타리를 그
    시각에 묶는다(그것도 울타리가 맞게 도는 것이다)."""
    async with SessionLocal() as s:
        return await make_user(s, f"FENCE-{uuid.uuid4().hex[:8]}")


async def _session(u, **cols) -> str:
    sid = ulid.new().str
    async with SessionLocal() as s:
        s.add(Session(id=sid, user_id=u.id, name=f"fence-{sid[-6:]}", storage_path=storage.session_rel_dir(u.id, sid), **cols))
        await s.commit()
    return sid


@pytest.fixture(autouse=True)
def _fresh_only(monkeypatch):
    """이 시험이 시작한 뒤 열린 트랜잭션만 센다 — 질의의 나머지는 그대로. 같은 프로세스의 앞 시험이 끊고 남긴 접속(idle in transaction)
    이나 공유 시험 DB 의 남의 긴 트랜잭션이 울타리를 그 시각에 묶으면(울타리는 맞게 도는 것이다) 「나왔다」 를 볼 수 없다."""
    t = datetime.now(timezone.utc)
    monkeypatch.setattr(svc, "_ACTIVITY", text(svc._ACTIVITY.text + f" AND (xact_start IS NULL OR xact_start >= '{t.isoformat()}')"))


def _ids(d: dict) -> list[str]:
    return [e["id"] for e in d["events"]]


async def test_an_open_transaction_holds_back_newer_events_until_it_commits(db):
    """B 가 트랜잭션을 연 뒤 E1 이 먼저 커밋되고 B 의 행(시각은 B 의 시작 — E1 보다 앞)이 나중에 커밋된다. B 가 열린 동안 E1 은 미뤄지고
    커서는 그대로다. B 가 커밋되면 같은 커서로 B 의 행 · E1 이 시각 차례로 온다(울타리가 없으면 E1 이 먼저 나가 커서가 B 의 행을 넘는다)."""
    u = await _user()
    try:
        t0 = datetime.now(timezone.utc) - timedelta(seconds=1)
        e0 = await _session(u)
        async with client() as c:
            d0 = await _until(c, u, [e0], since=t0.isoformat())
            assert _ids(d0) == [e0], d0
            cur = d0["next_cursor"]
            async with engine.connect() as b:
                tb = await b.begin()
                b_start = (await b.execute(text("SELECT now()"))).scalar_one()
                e1 = await _session(u)
                await asyncio.sleep(1.3)                 # 「방금 적힌 것」(1초) 밖으로
                d1 = await _feed(c, u, cursor=cur)
                assert _ids(d1) == [], ("B 가 열린 동안 E1 이 나왔다 — 커서가 B 의 행을 넘는다", d1)
                assert d1["next_cursor"] == cur, d1
                assert d1["held_back_since"] and datetime.fromisoformat(d1["held_back_since"]) <= b_start, (d1, b_start)
                assert d1["held_back"] and "열려 있어" in d1["held_back"], d1
                late = ulid.new().str
                await b.execute(Session.__table__.insert().values(id=late, user_id=u.id, name="fence-late", visibility="private",
                                                                  storage_path=storage.session_rel_dir(u.id, late)))
                await tb.commit()
            d2 = await _until(c, u, [late, e1], cursor=d1["next_cursor"])
            assert _ids(d2) == [late, e1], ("B 의 행이 빠졌거나 차례가 틀렸다", d2)
            assert datetime.fromisoformat(d2["events"][0]["at"]) == b_start, (d2, b_start)
            assert d2["held_back_since"] is None and d2["held_back"] is None, d2
    finally:
        await drop(u)


async def test_a_slow_upload_does_not_hold_the_fence_and_its_file_event_still_comes(db, monkeypatch):
    """덱 검사가 오래 걸리는 업로드 동안 잡 하나가 끝나 커밋된다. 업로드는 검사하는 동안 트랜잭션을 열어 두지 않으므로(검토 3차 — 예전에는 세션을
    읽은 트랜잭션이 검사 내내 열려 울타리가 잡을 미뤘다) 잡은 검사 중에 바로 나온다. 파일 행은 검사 뒤 짧은 트랜잭션에서 들어가고 그 시각은 그
    트랜잭션의 시작(잡보다 뒤)이라 같은 커서로 다음에 온다 — 빠지지 않는다."""
    monkeypatch.setattr(settings, "ratelimit_enabled", False)
    u = await _user()
    real = ssvc.inspect_kfile

    def slow(p):
        time.sleep(6)
        return real(p)
    try:
        async with client() as c:
            t0 = datetime.now(timezone.utc) - timedelta(seconds=1)
            r = await c.post("/api/v1/sessions", json={"name": "fence-upload"}, headers=auth(u))
            assert r.status_code in (200, 201), r.text
            sid = r.json()["data"]["id"]
            d0 = await _until(c, u, [sid], since=t0.isoformat())
            assert _ids(d0) == [sid], d0
            monkeypatch.setattr(ssvc, "inspect_kfile", slow)
            up = asyncio.create_task(c.post(f"/api/v1/sessions/{sid}/files", files={"files": ("a.k", b"*KEYWORD\n*END\n")},
                                            headers=auth(u)))
            await asyncio.sleep(0.8)                     # 업로드가 세션을 읽고 덱을 검사하는 중
            jid = ulid.new().str
            async with SessionLocal() as s:
                s.add(Job(id=jid, session_id=sid, user_id=u.id, operation="info", args={}, status="succeeded",
                          finished_at=func.clock_timestamp()))
                await s.commit()
            d1 = await _until(c, u, [jid], cursor=d0["next_cursor"])
            assert _ids(d1) == [jid] and not up.done(), ("업로드가 검사하는 동안 잡이 미뤄졌다 — 검사 내내 트랜잭션이 열려 있다", d1)
            r = await up
            assert r.status_code == 201, r.text
            fid = str(r.json()["data"][0]["id"])
            d2 = await _until(c, u, [fid], cursor=d1["next_cursor"])
            assert _ids(d2) == [fid], ("업로드의 파일 사건이 빠졌다", d2)
    finally:
        monkeypatch.setattr(ssvc, "inspect_kfile", real)
        await drop(u)


async def test_sessions_whose_start_is_hidden_hold_back_the_recent_max_age(db, monkeypatch):
    """다른 DB 롤의 세션은 시작 시각이 가려진다(pg_stat_activity) — 그런 세션이 있으면 읽은 때 − changes_max_txn_age_s 이후를 미룬다.
    가려진 꼴을 진짜로 만든다 — 읽는 트랜잭션이 통계 권한 없는 롤(pg_read_all_data)로 바꿔 읽으면 다른 세션이 모두 가려진다."""
    monkeypatch.setattr(settings, "changes_max_txn_age_s", 600)
    u = await _user()
    now = datetime.now(timezone.utc)
    try:
        old = await _session(u, created_at=now - timedelta(minutes=20))
        recent = await _session(u, created_at=now - timedelta(minutes=2))
        async with engine.connect() as b:                 # 가려질 다른 세션이 적어도 하나
            tb = await b.begin()
            await b.execute(text("SELECT 1"))
            async with SessionLocal() as s:
                fence, why = await svc._horizon(s)            # 같은 롤로 보면 가려진 세션이 없다(이 배포의 꼴)
                assert "볼 수 없는" not in why, why
            async with SessionLocal() as s:
                await s.execute(text("SET LOCAL ROLE pg_read_all_data"))
                got = await svc.changes(s, u, affiliation="", cursor=None, since=now - timedelta(minutes=30), kinds=None, limit=100)
            await tb.rollback()
        assert [e["id"] for e in got["events"]] == [old], got
        assert got["held_back"] and "볼 수 없는" in got["held_back"] and "600" in got["held_back"], got
        assert abs((got["held_back_since"] - (now - timedelta(seconds=600))).total_seconds()) < 30, got["held_back_since"]
        assert recent not in {e["id"] for e in got["events"]}
    finally:
        await drop(u)


async def test_connecting_and_just_committed_sessions_are_not_of_unknown_start(db):
    """시작을 알 수 없는 세션은 가려진 줄 · 수집이 꺼진 줄뿐이다. 막 접속하는 세션(state NULL)과 커밋 직후 · 문장을 막 받은 세션(xact_start
    NULL)은 트랜잭션 밖이다 — 그것까지 세면 새 접속 · 커밋마다 울타리가 changes_max_txn_age_s 만큼 물러나 방금 사건이 한 시간 밀렸다
    (검토 2차 — 접속을 되풀이하는 동안 600번 읽어 34번)."""
    stop = asyncio.Event()

    async def churn(pooled: bool):
        eng = create_async_engine(settings.database_url, **({} if pooled else {"poolclass": NullPool}))
        try:
            while not stop.is_set():
                async with eng.connect() as c:
                    await c.execute(text("SELECT 1"))
                    await c.commit()
        finally:
            await eng.dispose()

    workers = [asyncio.create_task(churn(pooled)) for pooled in (False, False, False, True, True)]
    seen = reads = 0
    try:
        for _ in range(400):
            async with SessionLocal() as s:
                await s.execute(text("SELECT pg_stat_clear_snapshot()"))
                seen += (await s.execute(svc._ACTIVITY)).one().unknown
                await s.commit()
            reads += 1
            await asyncio.sleep(0.003)
    finally:
        stop.set()
        await asyncio.gather(*workers)
    assert seen == 0, f"트랜잭션 밖의 세션을 시작을 알 수 없는 세션으로 {reads}번 읽어 {seen}번 셌다"


async def test_app_connections_end_a_forgotten_transaction_after_the_idle_limit(db):
    """앱 접속은 트랜잭션을 연 채 잊혀도 db_idle_in_txn_timeout_s(기본 30분) 뒤 DB 가 끊는다 — 새는 접속이 울타리를 묶는 시간의 상한(사용자
    결정 「유휴 트랜잭션 30분 한도」). DB 전역 설정이 아니라 앱 접속이 붙을 때 건다(출처 client) — 설정 없이 붙은 접속에는 없다."""
    q = text("SELECT current_setting('idle_in_transaction_session_timeout'), source FROM pg_settings "
             "WHERE name = 'idle_in_transaction_session_timeout'")
    assert settings.db_idle_in_txn_timeout_s == 1800
    async with engine.connect() as c:
        assert (await c.execute(text("SHOW idle_in_transaction_session_timeout"))).scalar_one() == "30min"
        assert tuple((await c.execute(q)).one()) == ("30min", "client")
    bare = create_async_engine(settings.database_url, poolclass=NullPool)
    try:
        async with bare.connect() as c:
            assert (await c.execute(q)).one().source != "client", "앱 밖 접속에도 걸렸다 — 전역 설정이 아니어야 한다"
    finally:
        await bare.dispose()


async def test_the_nightly_backup_dump_does_not_hold_the_fence(db):
    """밤 백업의 pg_dump(application_name koorm-backup)는 덤프 내내 스냅숏 트랜잭션을 연다 — 읽기만 해 늦게 커밋되는 사건이 없으므로
    울타리에서 뺀다. 같은 꼴의 트랜잭션이라도 다른 이름이면 그대로 쥔다(이 시험이 쥐는 것을 볼 수 있다는 대조)."""
    dump = create_async_engine(settings.database_url, poolclass=NullPool,
                               connect_args={"server_settings": {"application_name": svc.BACKUP_APP}})
    other = create_async_engine(settings.database_url, poolclass=NullPool)
    try:
        async with dump.connect() as d, other.connect() as o:
            td = await d.begin()
            await d.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
            d_start = (await d.execute(text("SELECT now()"))).scalar_one()
            await asyncio.sleep(1.3)
            async with SessionLocal() as s:
                fence, why = await svc._horizon(s)
            assert fence > d_start, ("백업 덤프의 트랜잭션이 울타리를 쥐었다", fence, d_start, why)
            to = await o.begin()
            o_start = (await o.execute(text("SELECT now()"))).scalar_one()
            await asyncio.sleep(1.3)
            async with SessionLocal() as s:
                fence2, why2 = await svc._horizon(s)
            await to.rollback()
            await td.rollback()
        assert fence2 <= o_start, ("다른 이름의 열린 트랜잭션도 울타리를 쥐지 않았다 — 이 시험이 아무것도 재지 않는다", fence2, o_start, why2)
    finally:
        await dump.dispose()
        await other.dispose()


def _app_tracking_db(pids: list[int], sessions: list | None = None):
    """실제 앱 — 요청의 DB 세션이 붙은 백엔드 pid 를 적는 get_db 로 바꿔 둔다(그 pid 의 상태를 다른 접속에서 본다). sessions 를 주면 요청의
    세션도 적는다 — 커밋 뒤 다시 연 트랜잭션은 풀에서 다른 접속을 집을 수 있어 첫 pid 만으로는 못 본다."""
    from app.database import get_db
    from app.main import create_app
    app = create_app()

    async def tracked():
        async with SessionLocal() as s:
            if sessions is not None:
                sessions.append(s)
            pids.append((await s.execute(text("SELECT pg_backend_pid()"))).scalar_one())
            try:
                yield s
            except Exception:
                await s.rollback()
                raise
    app.dependency_overrides[get_db] = tracked
    return app


async def _slow_receiver(app, path: str, u, check) -> dict:
    """ASGI 로 바로 GET 하고 첫 본문 조각에서 멈춘 채(느린 받는 쪽) check() 를 부른다 — {status, chunks, checked}."""
    raw, _, qs = path.partition("?")
    tok = security.create_access_token(u.id).encode()
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET", "scheme": "http",
             "path": raw, "raw_path": raw.encode(), "query_string": qs.encode(), "root_path": "",
             "headers": [(b"host", b"t"), (b"authorization", b"Bearer " + tok)], "client": ("127.0.0.1", 1), "server": ("t", 80)}
    got: dict = {"status": None, "chunks": 0, "checked": None}

    async def receive():
        await asyncio.sleep(3600)
        return {"type": "http.disconnect"}

    async def send(msg):
        if msg["type"] == "http.response.start":
            got["status"] = msg["status"]
        elif msg["type"] == "http.response.body":
            got["chunks"] += 1
            if got["checked"] is None:
                await asyncio.sleep(0.3)
                got["checked"] = await check()
    await app(scope, receive, send)
    return got


async def _state_of(pid: int) -> str | None:
    """그 백엔드의 상태 — 요청의 연결을 다시 집지 않게 풀 밖의 새 접속으로 본다."""
    eng = create_async_engine(settings.database_url, poolclass=NullPool)
    try:
        async with eng.connect() as c:
            return (await c.execute(text("SELECT state FROM pg_stat_activity WHERE pid = :p"), {"p": pid})).scalar()
    finally:
        await eng.dispose()


@pytest.mark.parametrize("what", ["download", "ndjson", "surface_bin"])
async def test_a_slow_receiver_does_not_keep_the_requests_transaction_open(db, monkeypatch, what):
    """응답 본문을 받는 쪽이 느려도 그 요청의 DB 트랜잭션은 이미 끝났다 — get_db 는 본문을 다 보낸 뒤에야 닫혀(FastAPI 0.136) 여러 조각으로
    보내는 파일 · NDJSON 을 받는 내내 idle in transaction 이 울타리를 묶었다(검토 2차). 표면(surface.krsm)은 바이너리가 도는 동안에도 열어 두지
    않는다. (한 조각 본문(JSON)은 상관자 미들웨어(BaseHTTPMiddleware)가 넘겨받는 즉시 라우트 쪽이 끝나 원래 묶지 않았다.)"""
    from app.modules.sessions import routes as sroutes
    from app.runner import surfmesh
    monkeypatch.setattr(settings, "ratelimit_enabled", False)
    u = await _user()
    try:
        sid = await _session(u)
        async with client() as c:
            r = await c.post(f"/api/v1/sessions/{sid}/files", files={"files": ("big.txt", b"x" * (3 * 1024 * 1024))},
                             headers=auth(u))
            assert r.status_code == 201, r.text
            fid = r.json()["data"][0]["id"]
        pids: list[int] = []
        app = _app_tracking_db(pids)
        path = {"download": f"/api/v1/sessions/{sid}/files/{fid}/download",
                "surface_bin": f"/api/v1/sessions/{sid}/files/{fid}/surface-mesh.bin"}.get(what)
        during_binary: list[str | None] = []
        if what == "ndjson":
            rid = ulid.new().str
            async with SessionLocal() as s:
                s.add(ImpactReport(id=rid, session_id=sid, user_id=u.id, kind="sphere", label="fence-ndjson"))
                await s.flush()
                s.add_all([ImpactCase(report_id=rid, case_key=f"Run_{i:03d}") for i in range(30)])
                await s.commit()
            path = f"/api/v1/analysis/runs/{rid}/export.ndjson"
        if what == "surface_bin":
            krsm = storage.session_abs_dir(u.id, sid) / "fake.krsm"
            krsm.write_bytes(b"k" * (1024 * 1024))

            async def fake_surface(deck, **kw):
                during_binary.append(await _state_of(pids[-1]))
                return surfmesh.SurfMesh(summary={}, bin_path=krsm, mode_used="parts", fallback=None, cache="miss")
            monkeypatch.setattr(sroutes.surfmesh, "get_surface", fake_surface)

        async def check():
            return await _state_of(pids[-1])
        got = await _slow_receiver(app, path, u, check)
        assert got["status"] == 200, got
        assert got["checked"] is not None and got["checked"] != "idle in transaction", (
            "받는 쪽이 느린 동안 그 요청의 트랜잭션이 열려 있다 — 울타리가 그 시작에 묶인다", what, got)
        if what == "surface_bin":
            assert during_binary and during_binary[0] != "idle in transaction", ("표면 바이너리가 도는 동안 트랜잭션이 열려 있다",
                                                                                 during_binary)
    finally:
        await drop(u)


_OPEN = "idle in transaction"


def _slow_async(pids: list[int], sessions: list, seen: list):
    """느린 부름(코루틴)의 대역을 짓는 것 — 불릴 때 그 요청의 첫 DB 접속 상태(다른 접속에서 본다)와 요청 세션이 트랜잭션 안인지를 seen 에
    적고 result 를 돌려준다."""
    def make(result):
        async def slow(*_a, **_k):
            seen.append(await _state_of(pids[-1]))
            if sessions[-1].in_transaction():
                seen.append(f"{_OPEN} (요청 세션)")
            return result
        return slow
    return make


def _slow_sync(loop, pids: list[int], sessions: list, seen: list):
    """스레드로 도는 느린 부름(asyncio.to_thread)의 대역 — 상태는 이벤트 루프에 맡겨 본다(루프는 스레드를 기다리는 동안 비어 있다)."""
    def make(result):
        def slow(*_a, **_k):
            seen.append(asyncio.run_coroutine_threadsafe(_state_of(pids[-1]), loop).result(timeout=30))
            if sessions[-1].in_transaction():
                seen.append(f"{_OPEN} (요청 세션)")
            return result
        return slow
    return make


async def _slow_section(monkeypatch, u, sid, fid, slow, slow_sync):
    from app.modules.sessions import routes as sroutes
    monkeypatch.setattr(sroutes.section_view, "compare", slow(({}, "<svg/>", "miss")))
    return "POST", "/api/v1/section-compare", {"json": {"a": {"session_id": sid, "file_id": fid}}}, None


async def _slow_part_search(monkeypatch, u, sid, fid, slow, slow_sync):
    from app.models import SessionFile
    from app.shared import part_search
    async with SessionLocal() as s:
        f = await s.get(SessionFile, fid)
        f.meta = {"modelmeta": {"parts": [{"pid": 1, "title": "SHELL_A"}, {"pid": 2, "title": "SOLID_B"}]}}
        await s.commit()
    monkeypatch.setattr(settings, "llm_base_url", "http://127.0.0.1:9")
    monkeypatch.setattr(settings, "llm_model", "m")
    monkeypatch.setattr(part_search, "ask_llm", slow({"state": "error", "why": "대역"}))
    return "GET", f"/api/v1/sessions/{sid}/files/{fid}/parts/search", {"params": {"q": "zzzqqq"}}, None


async def _slow_connectivity(monkeypatch, u, sid, fid, slow, slow_sync):
    from app.models import SessionFile
    mm = {"parts": [{"pid": 7}], "contacts": []}
    monkeypatch.setattr(ssvc, "run_modelmeta", slow_sync(mm))

    async def written(_r):                        # 결과는 새 트랜잭션에서 그대로 적힌다
        async with SessionLocal() as s:
            assert (await s.get(SessionFile, fid)).meta["modelmeta"] == mm
    return "POST", f"/api/v1/sessions/{sid}/files/{fid}/connectivity", {}, written


async def _slow_datahub(monkeypatch, u, sid, fid, slow, slow_sync):
    from app.reports import datahub
    rid = ulid.new().str
    async with SessionLocal() as s:
        s.add(ImpactReport(id=rid, session_id=sid, user_id=u.id, kind="impact", label="fence-hub", source_file_id=fid,
                           eng_meta={"project": "P", "dev_revision": {"code": "DV1"}}))
        await s.commit()
    monkeypatch.setattr(settings, "datahub_url", "http://127.0.0.1:9")
    monkeypatch.setattr(datahub, "publish", slow({"record_id": "SIM-FENCE-1"}))

    async def published(r):
        assert r.json()["data"]["record_id"] == "SIM-FENCE-1", r.text
    return "POST", f"/api/v1/reports/{rid}/publish-datahub", {"json": {}}, published


_AFTER: list = []          # 갈래가 남긴 것을 치우는 일(시험 끝에 한 번)


async def _slow_recipe_propose(monkeypatch, u, sid, fid, slow, slow_sync):
    from sqlalchemy import delete, select

    from app.models import Recipe, RecipeVersion
    from app.modules.recipes import services as recsvc
    from app.recipes.sandbox import SandboxResult
    name = f"fence_{uuid.uuid4().hex[:10]}"
    monkeypatch.setattr(recsvc, "run_in_sandbox", slow(SandboxResult(ok=True, tests_passed=["test_x"])))

    async def gone():
        async with SessionLocal() as s:
            rid = (await s.execute(select(Recipe.id).where(Recipe.name == name))).scalar()
            if rid is not None:
                await s.execute(delete(RecipeVersion).where(RecipeVersion.recipe_id == rid))
                await s.execute(delete(Recipe).where(Recipe.id == rid))
            await s.commit()
    _AFTER.append(gone)

    async def stored(r):                          # 레시피 행 · 판은 시험 뒤 한 트랜잭션에서 들어간다
        assert r.json()["data"]["status"] == "candidate", r.text
        async with SessionLocal() as s:
            rec = (await s.execute(select(Recipe).where(Recipe.name == name))).scalar_one()
            v = (await s.execute(select(RecipeVersion).where(RecipeVersion.recipe_id == rec.id))).scalar_one()
            assert (v.version, v.status, rec.created_by) == (1, "candidate", u.id)
    code = "def run(reports, params):\n    return {'n': len(reports)}\n\n\ndef test_x():\n    assert run([], {}) == {'n': 0}\n"
    return "POST", "/api/v1/recipes/propose", {"json": {"name": name, "code": code, "meta": {}}}, stored


async def _slow_upload(monkeypatch, u, sid, fid, slow, slow_sync):
    from app.models import SessionFile
    meta = {"filename": "b.k", "nodes": 8}
    monkeypatch.setattr(ssvc, "inspect_kfile", slow_sync(meta))

    async def registered(r):                      # 파일 행은 검사 뒤에 잰 값과 함께 들어간다
        got = r.json()["data"][0]
        async with SessionLocal() as s:
            assert (await s.get(SessionFile, got["id"])).meta == meta and got["filename"] == "b.k", got
    return "POST", f"/api/v1/sessions/{sid}/files", {"files": {"files": ("b.k", b"*KEYWORD\n*END\n")}}, registered


async def _slow_reinspect(monkeypatch, u, sid, fid, slow, slow_sync):
    """앞서 올린 파일이 inc.k 를 인클루드하는 덱이다 — inc.k 를 올리면 그 덱을 다시 잰다(검사 둘 다 트랜잭션 밖)."""
    from app.models import SessionFile
    async with SessionLocal() as s:
        (await s.get(SessionFile, fid)).meta = {"includes": ["inc.k"]}
        await s.commit()
    meta = {"filename": "re", "includes": ["inc.k"], "nodes": 3}
    monkeypatch.setattr(ssvc, "inspect_kfile", slow_sync(meta))

    async def remeasured(_r):
        async with SessionLocal() as s:
            assert (await s.get(SessionFile, fid)).meta == meta, "가리키는 덱을 다시 재지 않았다"
    return "POST", f"/api/v1/sessions/{sid}/files", {"files": {"files": ("inc.k", b"*KEYWORD\n*END\n")}}, remeasured


_SLOW = {"section_compare": _slow_section, "part_search_llm": _slow_part_search, "connectivity_modelmeta": _slow_connectivity,
         "datahub_publish": _slow_datahub, "recipe_propose_selftest": _slow_recipe_propose, "upload_inspect": _slow_upload,
         "upload_reinspect_includer": _slow_reinspect}


@pytest.mark.parametrize("what", sorted(_SLOW))
async def test_a_slow_call_inside_a_request_does_not_hold_its_transaction(db, monkeypatch, what):
    """요청 안의 느린 부름(바이너리 · LLM · DataHub · 샌드박스 · 덱 검사)이 도는 동안 그 요청의 DB 트랜잭션은 끝나 있다 — 열어 두면 바뀐 것
    목록의 울타리가 그 시작에 멈춘다(검토 3차 probe_slow_paths). 표면(_surface)과 같은 꼴 — 읽고 · 커밋하고 · 부르고 · 쓸 것은 새
    트랜잭션에서. 실제 앱을 부르고 대역이 불린 그 순간 요청의 백엔드 상태를 다른 접속에서 본다."""
    import httpx
    monkeypatch.setattr(settings, "ratelimit_enabled", False)
    u = await _user()
    try:
        sid = await _session(u)
        async with client() as c:
            r = await c.post(f"/api/v1/sessions/{sid}/files", files={"files": ("a.txt", b"hello")}, headers=auth(u))
            assert r.status_code == 201, r.text
            fid = r.json()["data"][0]["id"]
        pids: list[int] = []
        sessions: list = []
        seen: list[str | None] = []
        app = _app_tracking_db(pids, sessions)
        method, path, kw, verify = await _SLOW[what](monkeypatch, u, sid, fid, _slow_async(pids, sessions, seen),
                                                     _slow_sync(asyncio.get_running_loop(), pids, sessions, seen))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False), base_url="http://t") as c:
            r = await c.request(method, path, headers=auth(u), **kw)
        assert r.status_code in (200, 201), (what, r.status_code, r.text[:300])
        assert seen and not [x for x in seen if str(x).startswith(_OPEN)], ("느린 부름이 도는 동안 그 요청의 트랜잭션이 열려 있다", what, seen)
        if verify is not None:
            await verify(r)
    finally:
        while _AFTER:
            await _AFTER.pop()()
        await drop(u)


async def test_the_horizon_reads_a_fresh_activity_snapshot_each_time(db):
    """pg_stat_activity 는 트랜잭션 안에서 처음 읽을 때 굳는다 — 같은 트랜잭션에서 두 번 물어도 그사이 열린 트랜잭션을 본다."""
    async with SessionLocal() as s:
        await svc._horizon(s)
        async with engine.connect() as b:
            tb = await b.begin()
            b_start = (await b.execute(text("SELECT now()"))).scalar_one()
            await asyncio.sleep(1.3)
            fence, why = await svc._horizon(s)
            await tb.rollback()
    assert fence <= b_start, ("굳은 스냅숏으로 읽었다 — 그사이 열린 트랜잭션을 못 봤다", fence, b_start, why)

# 사건 시각 칸 — 세션 · 파일 · 리포트의 created_at 은 서버 기본값(now())뿐이고, 끝난 시각 · 받은 시각은 DB 시각 식으로만 적는다
_WRITE = re.compile(r"\.(finished_at|ingested_at)\s*=[^=]|\b(finished_at|ingested_at)=|\.created_at\s*=[^=]|\bcreated_at=")
_DB_TIME = ("func.clock_timestamp()", "func.now()", "=now()")
_NOT_EVENTS = {"worker/plm_sync.py"}     # 기준정보 받기 기록(onto_sync_runs) — 사건 표가 아니다


async def test_event_time_columns_are_only_written_with_db_time():
    """앱 코드가 사건 시각 칸을 파이썬 시각으로 적는 자리가 없다 — 쓰는 트랜잭션보다 앞선 시각이 울타리를 빠져나간다."""
    root = Path(app_pkg.__file__).resolve().parent
    bad = []
    for p in sorted(root.rglob("*.py")):
        rel = p.relative_to(root).as_posix()
        if rel in _NOT_EVENTS:
            continue
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if "mapped_column" in line or not _WRITE.search(line):
                continue
            if not any(t in line for t in _DB_TIME):
                bad.append(f"{rel}:{i}: {line.strip()}")
    assert not bad, "사건 시각을 DB 시각이 아닌 값으로 적는다:\n" + "\n".join(bad)


async def test_a_postprocess_scan_stamps_each_job_inside_its_own_transaction(db, monkeypatch):
    """후처리 스캔은 잡마다 따로 커밋한다 — 스캔 첫 시각(now)을 끝난 시각으로 적으면 잡의 트랜잭션보다 앞선다. 끝난 시각은 그 잡을
    적는 트랜잭션이 시작한 뒤의 시각이어야 한다(두 잡 모두)."""
    u = await _user()
    sid = ulid.new().str
    keys = [f"stcx:{uuid.uuid4().int % 10**12}" for _ in range(2)]
    jids = [ulid.new().str for _ in keys]
    try:
        async with SessionLocal() as s:
            s.add(Session(id=sid, user_id=u.id, name="fence", storage_path=storage.session_rel_dir(u.id, sid)))
            await s.flush()
            for key, jid in zip(keys, jids):
                s.add(ImpactReport(id=ulid.new().str, session_id=sid, user_id=u.id, kind="sphere", label="fence",
                                   external_job_key=key))
                s.add(Job(id=jid, session_id=sid, user_id=u.id, operation="postprocess", args={}, status="running",
                          external_kind=pr.KIND, external_ref={"job_key": key}))
            await s.commit()
        starts: dict[str, datetime] = {}
        real = pr.poll_one

        async def watched(dbx, job, now):
            starts[job.id] = (await dbx.execute(text("SELECT now()"))).scalar_one()   # 이 잡을 적는 트랜잭션의 시작
            await asyncio.sleep(0.2)
            await real(dbx, job, now)
        monkeypatch.setattr(pr, "poll_one", watched)
        scan_now = datetime.now(timezone.utc)
        await asyncio.sleep(0.2)
        async with SessionLocal() as s:
            await pr._poll_jobs(s, jids, scan_now)
        async with SessionLocal() as s:
            got = {j.id: j for j in (await s.execute(Job.__table__.select().where(Job.id.in_(jids)))).all()}
        for jid in jids:
            assert got[jid].status == "succeeded", got[jid]
            assert got[jid].finished_at >= starts[jid] > scan_now, (jid, got[jid].finished_at, starts[jid], scan_now)
    finally:
        await drop(u)
