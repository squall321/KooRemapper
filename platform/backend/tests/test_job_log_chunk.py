# 잡 로그 이어 받기(GET /jobs/{id}/logs/chunk — 12-03 콘솔 UX U2) — 꼬리 · 이어 붙은 만큼만 · 덜 쓴 UTF-8 글자 넘기기 · 파일이 줄면 처음부터 · 읽기 판정
"""계획 docs/01-plan/features/console-ux-1203.plan.md U2 「잡 흐름 — 실시간 로그」. 콘솔 작업 화면이 도는 잡의 로그를 3 초마다 통째로 받던
것을 앞 호출의 next 부터 붙은 만큼만 받는다. 읽기 판정은 /logs 와 같다(잡 주인 · 세션이 보이는 사람)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest
import ulid

from app.database import SessionLocal
from app.models import Job
from app.shared import storage
from group_helpers import auth, client, drop, make_user

pytestmark = pytest.mark.asyncio(loop_scope="session")


async def _job(c, owner, *, out: bytes, err: bytes | None = None, status="running"):
    r = await c.post("/api/v1/sessions", json={"name": "로그 이어 받기"}, headers=auth(owner))
    assert r.status_code == 201, r.text
    sid = r.json()["data"]["id"]
    d = storage.ensure_session_dir(owner.id, sid)
    (d / "job.stdout").write_bytes(out)
    err_path = None
    if err is not None:
        (d / "job.stderr").write_bytes(err)
        err_path = str(d / "job.stderr")
    jid = ulid.new().str
    async with SessionLocal() as db2:
        db2.add(Job(id=jid, session_id=sid, user_id=owner.id, operation="info", args={}, status=status,
                    stdout_path=str(d / "job.stdout"), stderr_path=err_path))
        await db2.commit()
    return jid, d


async def test_chunks_follow_the_growing_log_from_next_and_tail_starts_at_a_line(db):
    a = await make_user(db, "LC1")
    try:
        async with client() as c:
            jid, d = await _job(c, a, out=b"first line\nsecond\n", err=None)
            url = f"/api/v1/jobs/{jid}/logs/chunk"
            r = await c.get(url, params={"stdout_offset": 0, "stderr_offset": 0}, headers=auth(a))
            assert r.status_code == 200, r.text
            got = r.json()["data"]
            assert got["status"] == "running"
            assert got["stdout"] == {"from": 0, "next": 18, "size": 18, "text": "first line\nsecond\n", "eof": True, "reset": False}
            assert got["stderr"] == {"from": 0, "next": 0, "size": 0, "text": "", "eof": True, "reset": False}, "오류 출력 파일 없음"

            # 붙은 만큼만 — 앞 호출의 next 부터
            with open(d / "job.stdout", "ab") as fh:
                fh.write("셋째 줄 100%\n".encode())
            got = (await c.get(url, params={"stdout_offset": 18}, headers=auth(a))).json()["data"]["stdout"]
            assert got["text"] == "셋째 줄 100%\n" and got["from"] == 18 and got["eof"] is True
            assert got["next"] == got["size"] == 18 + len("셋째 줄 100%\n".encode())
            nothing = (await c.get(url, params={"stdout_offset": got["next"]}, headers=auth(a))).json()["data"]["stdout"]
            assert nothing["text"] == "" and nothing["next"] == got["next"]

            # 꼬리(-1) — 끝에서 max_bytes, 잘린 첫 줄은 버린다
            body = b"".join(f"line {i:04d}\n".encode() for i in range(400))           # 10 바이트 × 400
            (d / "job.stdout").write_bytes(body)
            tail = (await c.get(url, params={"max_bytes": 1024 + 5}, headers=auth(a))).json()["data"]["stdout"]
            assert tail["size"] == 4000 and tail["next"] == 4000 and tail["eof"] is True
            assert tail["from"] > 4000 - 1029 and tail["from"] % 10 == 0, tail["from"]
            assert tail["text"].startswith("line ") and tail["text"].endswith("line 0399\n")

            # 한 번에 max_bytes 까지 — eof 가 거짓이면 next 부터 이어서 끝까지 같은 바이트
            parts, off = [], 0
            while True:
                ch = (await c.get(url, params={"stdout_offset": off, "max_bytes": 1024}, headers=auth(a))).json()["data"]["stdout"]
                parts.append(ch["text"])
                off = ch["next"]
                if ch["eof"]:
                    break
            assert "".join(parts).encode() == body and len(parts) == 4

            # 파일이 줄었다(새로 쓰였다) — offset 이 크기를 넘으면 처음부터 · reset
            (d / "job.stdout").write_bytes(b"new\n")
            got = (await c.get(url, params={"stdout_offset": 4000}, headers=auth(a))).json()["data"]["stdout"]
            assert got == {"from": 0, "next": 4, "size": 4, "text": "new\n", "eof": True, "reset": True}

            assert (await c.get(url, params={"stdout_offset": -2}, headers=auth(a))).status_code == 422
            assert (await c.get(url, params={"max_bytes": 10}, headers=auth(a))).status_code == 422
    finally:
        await drop(a)


async def test_a_half_written_utf8_character_waits_for_the_next_chunk(db):
    a = await make_user(db, "LC2")
    try:
        async with client() as c:
            word = "가나".encode()                                                 # 3 바이트 × 2
            jid, d = await _job(c, a, out=b"x" * 1023 + word[:2], err="오류".encode())
            url = f"/api/v1/jobs/{jid}/logs/chunk"
            got = (await c.get(url, params={"stdout_offset": 0, "stderr_offset": 0, "max_bytes": 1024}, headers=auth(a))).json()["data"]
            assert got["stdout"]["text"] == "x" * 1023 and got["stdout"]["next"] == 1023 and got["stdout"]["eof"] is False
            assert got["stderr"]["text"] == "오류"
            with open(d / "job.stdout", "ab") as fh:
                fh.write(word[2:])
            got = (await c.get(url, params={"stdout_offset": 1023}, headers=auth(a))).json()["data"]["stdout"]
            assert got["text"] == "가나" and got["next"] == 1029 and got["eof"] is True
    finally:
        await drop(a)


async def test_chunks_are_read_like_logs_by_the_group_and_not_by_others(db):
    a, b, other = await make_user(db, "LC3"), await make_user(db, "LC3"), await make_user(db, "LC3-다른")
    try:
        async with client() as c:
            jid, _ = await _job(c, b, out=b"group log\n", status="succeeded")
            url = f"/api/v1/jobs/{jid}/logs/chunk"
            r = await c.get(url, headers=auth(a))                                  # 같은 그룹 — 세션이 보인다
            assert r.status_code == 200 and r.json()["data"]["stdout"]["text"] == "group log\n", r.text
            assert r.json()["data"]["status"] == "succeeded"
            assert (await c.get(url, headers=auth(other))).status_code == 404
            assert (await c.get(url)).status_code == 401
            assert (await c.get(f"/api/v1/jobs/{ulid.new().str}/logs/chunk", headers=auth(b))).status_code == 404
            # 저장소 밖 경로는 읽지 않는다(/logs 와 같다)
            async with SessionLocal() as db2:
                j = await db2.get(Job, jid)
                j.stdout_path = "/etc/hostname"
                await db2.commit()
            got = (await c.get(url, params={"stdout_offset": 0}, headers=auth(b))).json()["data"]["stdout"]
            assert got["text"] == "" and got["size"] == 0
    finally:
        await drop(a, b, other)
