# 바이너리 로그의 [WARN] 줄이 잡의 경고로 오르는지 — 앞 20줄 · 남은 수 · 한 줄 상한 · 세션 기준 이름 · 실패한 잡 · 겹침
"""왜 (2026-12-23 · 사용자 결정 「작업 경고로 올린다」) — 바이너리의 [WARN] 은 로그에만 있어 웹 화면과 MCP 의 작업 경고에 보이지 않았다."""
import sys
import tracemalloc
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
import ulid
from sqlalchemy import delete

from app.config import settings
from app.models import Job, Session, User
from app.runner.log_warnings import MAX_CHARS, MAX_LINES, log_warnings
from app.shared import security, storage
from app.worker import runner_loop

_aio = pytest.mark.asyncio(loop_scope="session")


def _log(d: Path, text: str, name: str = "a.out") -> Path:
    p = d / name
    p.write_bytes(text.encode("utf-8"))
    return p


def test_only_lines_headed_by_the_mark_count(tmp_path):
    out = _log(tmp_path, "[INFO] 시작\n"
                         "[WARN] 켜진 이완을 지웠다\n"
                         "    [WARN] 들여 쓴 줄\n"
                         "\x1b[93m[WARN] \x1b[0m\x1b[0m색이 든 줄\x1b[0m\n"
                         "\r[====>   ]  50%\r[========] 100%[WARN] 진행 막대 뒤\n"
                         "[INFO]   [WARN] 안내 목록의 줄\n"
                         "[2026-12-23 09:00:00.123] [WARN] 기록기의 줄\n"
                         "[ERROR] 멈췄다 — 앞의 [WARN] 줄을 보라\n"
                         "[ERROR] [WARN] 을 인용했다\n"
                         "  - 모르는 키는 [WARN] 한 줄\n"
                         "[WARN]   \n"
                         "[WARN] 끝 줄(개행 없음)")
    assert log_warnings([out], tmp_path) == ["켜진 이완을 지웠다", "들여 쓴 줄", "색이 든 줄", "진행 막대 뒤", "안내 목록의 줄", "기록기의 줄",
                                            "끝 줄(개행 없음)"]


def test_the_first_twenty_then_the_count(tmp_path):
    a = _log(tmp_path, "".join(f"[WARN] 줄 {i}\n" for i in range(18)))
    b = _log(tmp_path, "".join(f"[WARN] 오류 쪽 {i}\n" for i in range(9)), "a.err")
    got = log_warnings([a, b], tmp_path)
    assert len(got) == MAX_LINES + 1 == 21
    assert got[:20] == [f"줄 {i}" for i in range(18)] + ["오류 쪽 0", "오류 쪽 1"]
    assert "7개 더" in got[20]
    exact = _log(tmp_path, "".join(f"[WARN] 줄 {i}\n" for i in range(20)))
    assert log_warnings([exact], tmp_path) == [f"줄 {i}" for i in range(20)], "꼭 20줄이면 덧붙는 줄이 없다"


def test_the_same_words_are_carried_once(tmp_path):
    out = _log(tmp_path, "[WARN] 이미 실린 말\n" + "[WARN] 같은 말\n" * 50 + "[WARN] 다른 말\n")
    assert log_warnings([out], tmp_path, ["이미 실린 말"]) == ["같은 말", "다른 말"]


def test_server_paths_become_session_names(tmp_path):
    work = Path(settings.storage_dir) / "users" / "u1" / "s1"
    out = _log(tmp_path, f"[WARN] {work}/sub/deck.k 를 읽지 못했다 — {settings.storage_dir}/other/x.k\n")
    got = log_warnings([out], work)
    assert got == ["sub/deck.k 를 읽지 못했다 — <storage>/other/x.k"]


def test_a_long_line_is_cut_and_a_huge_log_stays_out_of_memory(tmp_path):
    out = tmp_path / "big.out"
    with out.open("wb") as f:
        f.write(b"[WARN] " + "가".encode() * 5000 + b"\n")
        f.write(b"x" * (40 << 20))                       # 개행 없는 40 MB 한 줄
        f.write(b"\n[WARN] tail\x00\x07 end\n")
    tracemalloc.start()
    got = log_warnings([out, tmp_path / "none.err"], tmp_path)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert got == ["가" * MAX_CHARS + "…", "tail end"]
    assert peak < 2 << 20, peak


async def _job(db, warnings=None):
    u = User(email=f"lw_{ulid.new().str}@kooremapper.test", password_hash=security.hash_password("x"), is_active=True)
    db.add(u)
    await db.commit()
    await db.refresh(u)
    sid = ulid.new().str
    db.add(Session(id=sid, user_id=u.id, name="log-warn", storage_path=storage.session_rel_dir(u.id, sid)))
    await db.commit()
    (storage.ensure_session_dir(u.id, sid) / "m.k").write_text("*KEYWORD\n*END\n")
    job = Job(id=ulid.new().str, session_id=sid, user_id=u.id, operation="info", args={"mesh_file": "m.k"}, status="queued", warnings=warnings)
    db.add(job)
    await db.commit()
    return u, sid, job


@_aio
@pytest.mark.parametrize("rc,status", [(0, "succeeded"), (1, "failed")])
async def test_the_job_record_carries_them_and_keeps_its_result(db, monkeypatch, rc, status):
    """잡의 상태 · 종료 코드는 그대로고, 제출 때 붙은 경고 뒤에 이어 붙는다 — 실패한 잡에도."""
    def fake(job_id, argv, cwd, out_path, err_path):
        out_path.write_text(f"[INFO] x\n[WARN] {cwd}/m.k 의 켜진 이완을 지웠다\n[WARN] 제출 때 붙은 말\n")
        err_path.write_text("[WARN] 오류 쪽\n")
        return rc
    monkeypatch.setattr(runner_loop, "_run_blocking", fake)
    u, sid, job = await _job(db, ["제출 때 붙은 말"])
    try:
        await runner_loop._execute(job.id)
        await db.refresh(job)
        assert (job.status, job.exit_code) == (status, rc)
        assert job.warnings == ["제출 때 붙은 말", "m.k 의 켜진 이완을 지웠다", "오류 쪽"]
    finally:
        await db.execute(delete(Job).where(Job.id == job.id))
        await db.execute(delete(Session).where(Session.id == sid))
        await db.execute(delete(User).where(User.id == u.id))
        await db.commit()
        import shutil
        shutil.rmtree(storage.session_abs_dir(u.id, sid), ignore_errors=True)
