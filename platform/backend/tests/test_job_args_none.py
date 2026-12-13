# 잡 인자의 None 이 REST(잡 만들기) → 워커의 argbuild 까지 가는 길 — 중첩 None 은 YAML 에 쓰이지 않고, 맨 위 None 은 REST 검증이 막는다
"""사용자 결정 2026-12-13 「플랫폼(argbuild)이 값이 None 인 인자를 YAML 에 쓰지 않는다(주지 않은 것과 같게). C++ 의 엄격 읽기는 그대로 두어,
사람이 손으로 쓴 YAML 의 key:(값 빠뜨림)는 rc 1 로 알린다」 의 실제 길을 잰다(11차 통합).

- 중첩 None — 자유 형식 config · object · array 칸 안의 None 은 스키마가 보지 않아 잡 인자(JSONB)에 그대로 실린다(콘솔 YAML 편집기의 `key:` ·
  MCP run_operation 의 null). 워커의 argbuild 가 그 칸을 쓰지 않는다 — 예전엔 `center: null` 을 써서 바이너리가 rc 1 로 막았다.
- 맨 위 None — 잡 만들기 REST 가 argbuild 앞에서 스키마로 422 를 낸다(postprocess_return 만 걷는다). 결정은 argbuild 의 YAML 쓰기라 이 경계는
  그대로다 — 바꾸려면 따로 정한다.
공유 시험 DB 라 이 시험이 만든 행만 치우고, 만든 잡은 곧바로 canceled 로 접어 떠 있는 워커가 집지 않게 한다.
"""
from __future__ import annotations

import sys
import tempfile
import uuid
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
import yaml
from sqlalchemy import select, update

from app.models import Job, Session
from app.runner.argbuild import build_command
from app.shared import storage
from tests.group_helpers import auth, client, drop, make_user

pytestmark = pytest.mark.asyncio(loop_scope="session")


async def _session(db, u) -> str:
    sid = uuid.uuid4().hex[:26]
    db.add(Session(id=sid, user_id=u.id, name="none-args", storage_path=storage.session_rel_dir(u.id, sid)))
    await db.commit()
    return sid


async def _post(c, u, sid, op, args):
    r = await c.post(f"/api/v1/sessions/{sid}/jobs", headers=auth(u), json={"operation": op, "args": args})
    if r.status_code in (200, 201):     # 워커가 집지 않게 곧바로 접는다
        from app.database import SessionLocal
        async with SessionLocal() as d:
            await d.execute(update(Job).where(Job.id == r.json()["data"]["id"]).values(status="canceled"))
            await d.commit()
    return r


async def test_nested_none_rides_the_job_and_argbuild_does_not_write_it(db):
    u = await make_user(db)
    try:
        sid = await _session(db, u)
        config = {"base_model": "x.k", "output": "r", "verbose": None,
                  "operations": [{"type": "wrap", "target_pid": 1, "center": None}]}
        async with client() as c:
            r = await _post(c, u, sid, "assemble", {"config": config})
        assert r.status_code == 201, r.text
        job = (await db.execute(select(Job).where(Job.id == r.json()["data"]["id"]))).scalar_one()
        assert job.args["config"]["operations"][0]["center"] is None, "중첩 None 이 잡 인자에 실리지 않았다(길이 없다)"
        wd = Path(tempfile.mkdtemp())
        b = build_command(job.operation, job.args, wd)
        assert b.error is None, b.error
        text = (wd / "config.yaml").read_text()
        assert "null" not in text, text
        assert yaml.safe_load(text) == {"base_model": "x.k", "output": "r", "operations": [{"type": "wrap", "target_pid": 1}]}
    finally:
        await drop(u)


async def test_top_level_none_is_still_refused_by_the_rest_schema(db):
    u = await make_user(db)
    try:
        sid = await _session(db, u)
        async with client() as c:
            r = await _post(c, u, sid, "relax", {"model": "model.k", "output": "r.k", "level": None})
        assert r.status_code == 422 and "level" in r.text and "None is not of type" in r.text, r.text
    finally:
        await drop(u)
