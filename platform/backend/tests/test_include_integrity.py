# 인클루드·설정 파일이 저장·추적되나 — 조용히 깨지는 셋을 막는다
"""*INCLUDE 하위 경로 보존 · 인클루드 정합성 관문 · 설정 파일 등록.

왜 이 셋이 한 파일에 있나 — 실측으로 확인한 하나의 사고 사슬이다(context-notes 2026-09-23):

  1. KooRemapper 는 `*INCLUDE` 를 **읽지 않는다**(있으나 없으나 노드 수가 같다).
  2. 그런데 출력 덱에는 그 `*INCLUDE` 줄을 **보존한다**(indent 산출물 4-5행에서 확인).
  3. 업로드가 경로를 눕히면 `sub/part.k` 가 `part.k` 가 된다.

  → 셋이 겹치면: op 은 성공하고, 산출물은 존재하지 않는 `sub/part.k` 를 가리키며,
    LS-DYNA 는 인클루드를 따라가므로 거기서 깨진다. **도구는 끝까지 아무 말도 하지 않는다.**

실 DB(dev postgres)에 붙는다(conftest 참조). 각 시험은 자기 뒷정리를 한다.
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
import pytest_asyncio
import ulid
from sqlalchemy import delete

from app.models import Session, SessionFile, User
from app.modules.sessions import services as svc
from app.shared import security, storage

# ⚠ 전역 asyncio 마크를 쓰지 않는다 — 이 파일은 동기(경로 정제)와 비동기(DB) 시험이 섞여 있어
# 전역으로 걸면 동기 시험마다 경고가 난다. DB 시험에만 개별로 붙인다.
_aio = pytest.mark.asyncio(loop_scope="session")


# ── 경로 보존·트래버설 (DB 없이) ────────────────────────────────────────────
def test_subdirectories_survive_upload_naming():
    """`sub/part.k` 가 눕혀지면 산출물의 `*INCLUDE sub/part.k` 가 가리킬 곳이 없어진다."""
    assert storage.safe_relpath("sub/part.k") == "sub/part.k"
    assert storage.safe_relpath("sub\\part.k") == "sub/part.k"   # 윈도 클라이언트
    assert storage.safe_relpath("deep/a/b/part.k") == "deep/a/b/part.k"


@pytest.mark.parametrize("hostile,expect_no", [
    ("../../etc/passwd", ".."),
    ("/etc/passwd", "/etc"),
    ("a/../../b.k", ".."),
    ("C:\\Windows\\system32\\x.k", ":"),
])
def test_traversal_never_escapes(hostile, expect_no):
    """`..`·절대경로·드라이브 문자는 남으면 안 된다 — 남으면 세션 밖에 쓴다."""
    out = storage.safe_relpath(hostile)
    assert expect_no not in out, f"{hostile!r} → {out!r}"
    assert not out.startswith("/")


def test_write_guard_rejects_escape(tmp_path):
    """이름 정제를 뚫더라도 쓰기 직전에 한 번 더 막는다(방어 두 겹)."""
    assert storage.resolve_within(tmp_path, "sub/ok.k").is_relative_to(tmp_path)
    with pytest.raises(ValueError):
        storage.resolve_within(tmp_path, "../escape.k")


def test_long_names_keep_their_extension():
    """꼬리를 그냥 자르면 `.k` 가 날아가 파일 형식 판정이 달라진다."""
    out = storage.safe_relpath("x" * 300 + ".k")
    assert out.endswith(".k") and len(out) <= 255


# ── DB 를 쓰는 시험 ────────────────────────────────────────────────────────
async def _mk_session(db):
    u = User(email=f"inc_{ulid.new().str}@kooremapper.test",
             password_hash=security.hash_password("x"), is_active=True)
    db.add(u)
    await db.commit()
    await db.refresh(u)
    sid = ulid.new().str
    s = Session(id=sid, user_id=u.id, name="inc-test",
                storage_path=storage.session_rel_dir(u.id, sid))
    db.add(s)
    await db.commit()
    await db.refresh(s)
    storage.ensure_session_dir(u.id, sid)
    return u, s


async def _cleanup(db, u, s):
    await db.execute(delete(SessionFile).where(SessionFile.session_id == s.id))
    await db.execute(delete(Session).where(Session.id == s.id))
    await db.execute(delete(User).where(User.id == u.id))
    await db.commit()
    d = storage.session_abs_dir(u.id, s.id)
    if d.exists():
        import shutil
        shutil.rmtree(d, ignore_errors=True)


@pytest.fixture
async def sess(db):
    u, s = await _mk_session(db)
    try:
        yield u, s
    finally:
        await _cleanup(db, u, s)


_MASTER = (b"*KEYWORD\n*INCLUDE\nsub/part.k\n"
           b"*NODE\n       1     0.0     0.0     0.0\n*END\n")
_PART = b"*KEYWORD\n*NODE\n       2    10.0     0.0     0.0\n*END\n"


@_aio
async def test_uploaded_subpath_lands_on_disk_and_in_db(db, sess):
    """올린 그대로의 경로에 저장돼야 산출물의 `*INCLUDE` 가 가리킬 곳이 생긴다."""
    _u, s = sess
    row = await svc.add_uploaded_file(db, s, filename="sub/part.k", raw=_PART)
    assert row.filename == "sub/part.k"
    assert storage.abs_path(row.rel_path).is_file()
    assert storage.abs_path(row.rel_path).parent.name == "sub"


@_aio
@pytest.mark.parametrize("where", ["inspect", "sha", "insert"])
async def test_a_crashed_upload_leaves_no_file_without_a_row(db, sess, monkeypatch, where):
    """올린 파일은 디스크에 먼저 쓰고 덱 검사 뒤에 행을 넣는다(9d3a1979 — 검사 동안 트랜잭션을 열어 두지 않는다). 검사 · 지문 · 행 넣기가
    깨지면 행이 없으니 쓴 파일도 지운다 — 예전엔 행 없는 파일이 세션 폴더에 남아 같은 이름의 다음 올리기가 `_1` 로 비켜 갔다. 덱 검사는
    깨지지 않게 지었지만(best-effort) 그 밖의 것(끊김 · 메모리 · 세션이 그사이 지워져 FK)으로 깨질 수 있다."""
    u, s = sess
    uid, sid = u.id, s.id

    def boom(*_a, **_k):
        raise RuntimeError("검사가 깨졌다")
    if where == "inspect":
        monkeypatch.setattr(svc, "inspect_kfile", boom)
    elif where == "sha":
        monkeypatch.setattr(svc.storage, "sha256_of", boom)
    else:
        real_flush = db.flush

        async def flush_then_fail(*a, **k):
            await real_flush(*a, **k)
            raise RuntimeError("행 넣기가 깨졌다")
        monkeypatch.setattr(db, "flush", flush_then_fail)
    with pytest.raises(RuntimeError):
        await svc.add_uploaded_file(db, s, filename="sub/crash.k", raw=_PART)
    monkeypatch.undo()
    await db.rollback()
    await db.get(User, uid)                     # 되감기가 만료시킨 픽스처 객체를 다시 읽어 둔다(뒷정리가 쓴다)
    s = await db.get(Session, sid)
    d = storage.session_abs_dir(uid, sid)
    assert not (d / "sub" / "crash.k").exists(), "행 없는 파일이 남았다"
    assert await svc.list_files(db, sid) == []
    again = await svc.add_uploaded_file(db, s, filename="sub/crash.k", raw=_PART)
    assert again.filename == "sub/crash.k", "남은 파일 탓에 다음 올리기가 옆 이름으로 비켜 갔다"


@_aio
async def test_dedup_counts_inside_the_subdirectory(db, sess):
    """같은 이름을 또 올리면 그 하위 폴더 안에서 비켜 간다(다른 폴더와 안 섞인다)."""
    _u, s = sess
    a = await svc.add_uploaded_file(db, s, filename="sub/part.k", raw=_PART)
    b = await svc.add_uploaded_file(db, s, filename="sub/part.k", raw=_PART)
    assert a.filename == "sub/part.k"
    assert b.filename == "sub/part_1.k", b.filename


@_aio
async def test_two_same_name_uploads_never_share_a_file_and_a_cancelled_one_removes_only_its_own(db, sess, monkeypatch):
    """최종 검토 12-04 — 이름을 `Path.exists()` 로 고르고 나중에(쓰레드에서) 써서, 같은 이름의 두 올리기가 같은 순간 같은 이름을 고를 수
    있었다. 그러면 둘이 한 파일을 덮어쓰고, 검사 중에 끊긴 쪽의 정리(2ce79a16 — 방금 쓴 파일을 지운다)가 다른 쪽이 굳힐 파일을 지웠다.
    이제 자리를 원자적으로 잡는다(O_EXCL 로 만들기) — 둘째는 옆 이름으로 비켜 가고, 정리는 제가 만든 파일만 지운다. `Path.exists` 를
    가로채 두 올리기가 다 「비었다」 를 보게 해(예전 고르기가 쓰기 앞에서 둘 다 지나간 순간) 교차를 강제한다."""
    import asyncio
    import time

    from app.database import SessionLocal
    u, s = sess
    uid, sid = u.id, s.id

    def slow_inspect(_p):
        time.sleep(1.5)
        return {}
    monkeypatch.setattr(svc, "inspect_kfile", slow_inspect)
    real_exists, seen = Path.exists, {"n": 0}

    def exists(self):
        if self.name == "deck.k" and seen["n"] < 2:
            seen["n"] += 1
            return False
        return real_exists(self)
    monkeypatch.setattr(Path, "exists", exists)

    async def up(raw):
        async with SessionLocal() as x:
            return await svc.add_uploaded_file(x, await x.get(Session, sid), filename="deck.k", raw=raw)

    a_raw, b_raw = b"*KEYWORD\n$ A\n*END\n", b"*KEYWORD\n$ B\n*END\n"
    ta, tb = asyncio.create_task(up(a_raw)), asyncio.create_task(up(b_raw))
    await asyncio.sleep(0.6)                    # 둘 다 검사 중
    tb.cancel()
    got = await asyncio.wait_for(asyncio.gather(ta, tb, return_exceptions=True), 30)
    monkeypatch.undo()
    assert isinstance(got[1], asyncio.CancelledError), got[1]
    assert not isinstance(got[0], BaseException), f"남은 올리기가 끊긴 쪽의 정리에 깨졌다: {got[0]!r}"
    # 어느 쪽이 먼저 자리를 잡는지는 두 올리기의 세션 읽기가 끝나는 차례에 달렸다 — 남은 쪽의 이름은 둘 가운데 하나다(예전엔 deck.k 로
    # 못박아 열 번에 서넛 빨갰다 — 고침 커밋 적대 검토 12-04)
    mine = got[0].filename
    assert mine in ("deck.k", "deck_1.k") and storage.abs_path(got[0].rel_path).read_bytes() == a_raw, \
        "끊긴 올리기가 남의 파일을 덮었거나 지웠다"
    assert [r.filename for r in await svc.list_files(db, sid)] == [mine]
    assert sorted(x.name for x in storage.session_abs_dir(uid, sid).iterdir()) == [mine], "끊긴 올리기가 제 파일을 남겼다"


@_aio
async def test_an_upload_cancelled_before_its_write_starts_closes_the_reserved_file(db, sess, monkeypatch):
    """고침 커밋 적대 검토 12-04 RVX4 — 올리기는 이름 자리를 O_EXCL 로 만들고 그 fd 를 쓰기 쓰레드에 넘긴다. 쓰기가 시작하기 전에 끊기면
    (실행기 줄에서 취소 — 바쁜 API 에서 손님이 끊었다) 쓰기 일이 돌지 않아 fd 가 닫히지 않았고, 정리는 파일만 지워 프로세스에 지워진 파일의
    fd 가 남았다. 이제 fd 는 한 번만 꺼내는 상자로 넘기고, 정리가 아직 상자에 있는 fd 를 닫는다."""
    import asyncio
    import os
    u, s = sess
    uid, sid = u.id, s.id
    real, queued, never = svc.asyncio.to_thread, asyncio.Event(), asyncio.Event()

    async def held(fn, *a, **k):                # 쓰기 일이 실행기 줄에 서 있다(아직 안 돌았다) — 그동안 끊긴다
        if getattr(fn, "__name__", "") == "write_reserved":
            queued.set()
            await never.wait()
        return await real(fn, *a, **k)
    monkeypatch.setattr(svc.asyncio, "to_thread", held)

    def open_fds() -> dict[str, str]:
        out = {}
        for fd in os.listdir("/proc/self/fd"):
            try:
                out[fd] = os.readlink(f"/proc/self/fd/{fd}")
            except OSError:
                pass
        return out

    before = open_fds()
    task = asyncio.create_task(svc.add_uploaded_file(db, s, filename="leak.k", raw=_PART))
    await asyncio.wait_for(queued.wait(), 10)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    monkeypatch.undo()
    await db.rollback()
    await db.get(User, uid)                     # 되감기가 만료시킨 픽스처 객체를 다시 읽어 둔다(뒷정리가 쓴다)
    await db.get(Session, sid)
    left = {k: v for k, v in open_fds().items() if k not in before and "leak.k" in v}
    for k in left:
        os.close(int(k))                        # 남았으면 닫아 둔다(뒤 시험에 새지 않게)
    assert left == {}, f"끊긴 올리기가 이름 자리의 fd 를 닫지 않았다: {left}"
    assert not (storage.session_abs_dir(uid, sid) / "leak.k").exists(), "끊긴 올리기가 제 파일을 남겼다"


@_aio
@pytest.mark.parametrize("writer", ["html", "scenario"])
async def test_a_report_file_and_an_upload_of_the_same_name_never_share_a_place(db, sess, monkeypatch, writer):
    """고침 커밋 적대 검토 12-04 RVX5 — 리포트 HTML · 시나리오 저장은 이름을 `exists()` 로 고르고 나중에(쓰레드에서) 써서, 그 사이 같은
    이름을 O_EXCL 로 잡은 올리기의 파일을 덮었고 그 올리기가 끊기면 제 자리를 지우며 리포트 쪽 파일까지 지웠다(행은 그 파일을 가리킨다).
    이제 올리기와 같게 O_EXCL 로 자리를 잡는다(`storage.reserve_name`). 리포트 쪽이 「비었다」 를 본 뒤 쓰기가 늦게 도는 틈(그 사이 올리기가
    같은 이름을 잡는다)을 만들어 본다 — 꾸러미 자리(`_package_dest`)도 같은 함수로 잡는다."""
    import asyncio
    import time

    from app.database import SessionLocal
    from app.modules.reports import services as rsvc
    u, s = sess
    uid, sid = u.id, s.id
    name = "same.html" if writer == "html" else "same.json"
    mine = b"<html>REPORT</html>" if writer == "html" else b'{"report": 1}'

    def slow_inspect(_p):
        time.sleep(1.0)
        return {}
    monkeypatch.setattr(svc, "inspect_kfile", slow_inspect)
    real_exists, seen = Path.exists, {"n": 0}

    def exists(self):                           # 리포트 쪽이 고르는 순간 「비었다」 — 올리기가 아직 잡기 전이다
        if self.name == name and seen["n"] < 1:
            seen["n"] += 1
            return False
        return real_exists(self)
    monkeypatch.setattr(Path, "exists", exists)
    real_to_thread = asyncio.to_thread

    async def late_write(fn, *a, **k):          # 리포트 쪽 쓰기만 늦춘다 — 그 사이 올리기가 같은 이름을 잡는다
        if a and a[-1] == mine:
            await asyncio.sleep(0.4)
        return await real_to_thread(fn, *a, **k)
    monkeypatch.setattr(asyncio, "to_thread", late_write)
    async with SessionLocal() as s1, SessionLocal() as s2:
        sess1, sess2 = await s1.get(Session, sid), await s2.get(Session, sid)
        store = asyncio.create_task(rsvc._store_report_html(sess1, name, mine) if writer == "html"
                                    else rsvc._store_scenario(s1, sess1, mine, name, summary={}))
        await asyncio.sleep(0.1)
        up = asyncio.create_task(svc.add_uploaded_file(s2, sess2, filename=name, raw=b"UPLOAD-BYTES"))
        await asyncio.sleep(0.8)                # 올리기는 검사 중 · 리포트 쪽 쓰기는 지났다
        row = await store
        row = row if writer == "html" else row[0]
        up.cancel()                             # 올리기가 끊긴다 — 제 자리를 지운다
        with pytest.raises(asyncio.CancelledError):
            await up
        monkeypatch.undo()
        await s1.rollback()
    p = storage.session_abs_dir(uid, sid) / row.filename
    assert p.is_file() and p.read_bytes() == mine, f"끊긴 올리기의 정리가 리포트 쪽 파일({row.filename})을 지웠거나 덮었다"
    assert sorted(x.name for x in storage.session_abs_dir(uid, sid).iterdir()) == [row.filename], "끊긴 올리기가 제 파일을 남겼다"


@_aio
async def test_missing_include_is_reported(db, sess):
    """마스터만 올리면 — op 은 성공할 것이므로 — 여기서 말해 주지 않으면 아무도 모른다."""
    _u, s = sess
    await svc.add_uploaded_file(db, s, filename="master.k", raw=_MASTER)
    st = await svc.include_status(db, s.id)
    assert "master.k" in st, st
    assert st["master.k"]["missing"] == ["sub/part.k"]


@_aio
async def test_satisfied_include_is_not_reported(db, sess):
    """인클루드를 경로째로 올리면 조용해야 한다 — 거짓 경보는 경고를 무시하게 만든다."""
    _u, s = sess
    await svc.add_uploaded_file(db, s, filename="master.k", raw=_MASTER)
    await svc.add_uploaded_file(db, s, filename="sub/part.k", raw=_PART)
    assert await svc.include_status(db, s.id) == {}


@_aio
async def test_flattened_legacy_upload_still_counts_as_satisfied(db, sess):
    """옛 세션은 평탄화돼 있다 — 이름만 맞아도 만족으로 본다(거짓 경보를 내지 않는다)."""
    _u, s = sess
    await svc.add_uploaded_file(db, s, filename="master.k", raw=_MASTER)
    await svc.add_uploaded_file(db, s, filename="part.k", raw=_PART)
    assert await svc.include_status(db, s.id) == {}


@_aio
async def test_master_meta_is_remeasured_when_its_include_arrives(db, sess):
    """마스터를 인클루드보다 먼저 올려도 meta 가 주 덱만 본 값으로 굳지 않는다 — 인클루드가 들어오면 그것을 가리키는
    덱을 다시 잰다(2026-10-17). 예전에는 업로드 순간 한 번만 재서 마스터 meta 가 절점 1(주 덱만)로 남았다."""
    _u, s = sess
    m = await svc.add_uploaded_file(db, s, filename="master.k", raw=_MASTER)
    before = (m.meta or {}).get("nodes")
    await svc.add_uploaded_file(db, s, filename="sub/part.k", raw=_PART)
    await db.refresh(m)
    after = (m.meta or {}).get("nodes")
    assert before == 1 and after == 2, (before, after)


_NEST_PART = b"*KEYWORD\n*INCLUDE\ndeep.k\n*NODE\n       2    10.0     0.0     0.0\n*END\n"
_DEEP = b"*KEYWORD\n*NODE\n       3    20.0     0.0     0.0\n*END\n"


@_aio
async def test_nested_include_is_reported_and_remeasures_the_master(db, sess):
    """meta.includes 는 바이너리 인클루드 닫힘의 이름이다(2026-12-12 · 사용자 결정 Q4) — 인클루드 안의 인클루드(중첩)도 주 덱의
    이름에 든다. 그래서 중첩 파일이 빠졌으면 주 덱에도 빠졌다고 말하고, 그것이 들어오면 주 덱을 다시 잰다. 예전 훑기는 주 덱의
    카드만 보아 중첩 파일이 들어와도 주 덱 meta 가 그 절점 없이 굳었다(절점 2 — 셋째는 중첩 파일에 있다)."""
    _u, s = sess
    m = await svc.add_uploaded_file(db, s, filename="master.k", raw=_MASTER)
    if (m.meta or {}).get("includes_source") != "modelmeta":
        pytest.skip("옛 바이너리 — modelmeta 닫힘 칸이 없어 훑기로 되돌아간다")
    await svc.add_uploaded_file(db, s, filename="sub/part.k", raw=_NEST_PART)
    await db.refresh(m)
    assert m.meta["includes"] == ["sub/part.k", "deep.k"], m.meta["includes"]
    st = await svc.include_status(db, s.id)
    assert st["master.k"]["missing"] == ["deep.k"], st
    await svc.add_uploaded_file(db, s, filename="deep.k", raw=_DEEP)
    await db.refresh(m)
    assert (m.meta or {}).get("nodes") == 3, m.meta
    assert await svc.include_status(db, s.id) == {}


# ── 실행 직전 관문 (API 수준) ──────────────────────────────────────────────
# 여기서 막지 않으면 아무도 못 막는다 — op 은 인클루드를 읽지 않아 성공하고,
# 깨진 산출물은 LS-DYNA 에 넣고 나서야 드러난다.
@pytest_asyncio.fixture(loop_scope="session")
async def api(db):
    import httpx
    from httpx import ASGITransport

    from app.main import create_app
    transport = ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def _login(api, db):
    """세션 하나를 가진 사용자를 만들고 (토큰, session_id) 를 준다."""
    from app.config import settings
    settings.ratelimit_enabled = False
    email = f"incapi_{ulid.new().str}@kooremapper.test"
    u = User(email=email, password_hash=security.hash_password("pw123456"), is_active=True)
    db.add(u)
    await db.commit()
    await db.refresh(u)
    r = await api.post("/api/v1/auth/login", json={"email": email, "password": "pw123456"})
    tok = r.json()["data"]["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    sid = (await api.post("/api/v1/sessions", json={"name": "inc-api"}, headers=h)).json()["data"]["id"]
    return h, sid, u


@_aio
async def test_run_is_blocked_when_an_include_is_missing(api, db):
    h, sid, u = await _login(api, db)
    try:
        await api.post(f"/api/v1/sessions/{sid}/files",
                       files={"files": ("master.k", _MASTER, "text/plain")}, headers=h)

        st = (await api.get(f"/api/v1/sessions/{sid}/includes", headers=h)).json()["data"]
        assert st["ok"] is False and "master.k" in st["missing_by_file"]

        # unfold 는 bent_mesh 가 file 타입 파라미터라 관문의 '쓰이는 파일' 경로를 그대로 탄다
        payload = {"operation": "unfold", "args": {"bent_mesh": "master.k", "output_flat": "flat"}}
        r = await api.post(f"/api/v1/sessions/{sid}/jobs", json=payload, headers=h)
        assert r.status_code == 422, r.text
        assert "*INCLUDE" in r.text and "sub/part.k" in r.text

        # 탈출구 — 인클루드를 클러스터에 따로 두는 운용을 막아서는 안 된다.
        r2 = await api.post(f"/api/v1/sessions/{sid}/jobs",
                            json={**payload, "allow_missing_includes": True}, headers=h)
        assert r2.status_code == 201, r2.text
    finally:
        await _cleanup_user(db, u, sid)


@_aio
async def test_run_passes_once_the_include_is_uploaded(api, db):
    h, sid, u = await _login(api, db)
    try:
        await api.post(f"/api/v1/sessions/{sid}/files",
                       files={"files": ("master.k", _MASTER, "text/plain")}, headers=h)
        await api.post(f"/api/v1/sessions/{sid}/files",
                       files={"files": ("sub/part.k", _PART, "text/plain")}, headers=h)

        st = (await api.get(f"/api/v1/sessions/{sid}/includes", headers=h)).json()["data"]
        assert st["ok"] is True, st

        r = await api.post(f"/api/v1/sessions/{sid}/jobs",
                           json={"operation": "unfold",
                                 "args": {"bent_mesh": "master.k", "output_flat": "flat"}}, headers=h)
        assert r.status_code == 201, r.text
    finally:
        await _cleanup_user(db, u, sid)


async def _cleanup_user(db, u, sid):
    from app.models import Job
    await db.execute(delete(Job).where(Job.session_id == sid))
    await db.execute(delete(SessionFile).where(SessionFile.session_id == sid))
    await db.execute(delete(Session).where(Session.id == sid))
    await db.execute(delete(User).where(User.id == u.id))
    await db.commit()
    d = storage.session_abs_dir(u.id, sid)
    if d.exists():
        import shutil
        shutil.rmtree(d, ignore_errors=True)


# ── ① 플랫폼이 만든 설정 파일이 파일 목록에 뜨나 ───────────────────────────
@_aio
async def test_generated_config_is_registered_and_not_double_counted(db, sess):
    """`config.yaml` 은 디스크에만 있고 목록·다운로드에는 **영영 안 보였다.**

    원인은 순서였다 — `build_command` 가 먼저 쓰고 산출물 스냅샷은 그 뒤라, '새로 생긴 파일'
    판정에서 빠졌다. 그래서 워커가 **명시적으로** 등록한다. kind 는 output 이 아니라 generated 다
    (바이너리의 산출물이 아니라 플랫폼이 만든 입력이다).
    """
    from sqlalchemy import select

    from app.models import SessionFile as SF
    from app.worker.runner_loop import _register_file

    _u, s = sess
    work = storage.session_abs_dir(_u.id, s.id)
    cfg = work / "config.yaml"
    cfg.write_text("base_model: master.k\noutput: out\n", encoding="utf-8")

    fid = await _register_file(db, s, "config.yaml", cfg, kind="generated",
                               job_id="01JOBFAKE0000000000000000", inspect=False)
    await db.commit()

    row = (await db.execute(select(SF).where(SF.id == fid))).scalar_one()
    assert row.kind == "generated", row.kind
    assert row.filename == "config.yaml"
    assert row.origin_job_id == "01JOBFAKE0000000000000000"
    assert row.sha256 and row.size_bytes == cfg.stat().st_size
    assert storage.abs_path(row.rel_path).is_file()          # 내려받을 수 있다
    # K파일이 아니므로 `info` 를 돌리지 않는다(돌리면 오류 메타만 남는다)
    assert row.meta is None

    # 같은 이름을 산출물로 다시 등록해도 행이 하나여야 한다(중복 등록 금지)
    again = await _register_file(db, s, "config.yaml", cfg, kind="output",
                                 job_id="01JOBFAKE0000000000000000")
    await db.commit()
    assert again == fid
    n = len((await db.execute(select(SF).where(SF.session_id == s.id))).scalars().all())
    assert n == 1, f"중복 등록됐다({n}행)"
