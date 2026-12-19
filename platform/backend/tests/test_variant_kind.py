# 일괄 덱 op(deck_variants)이 산출 뿌리 아래 쓴 덱은 파일 종류 variant — 입력 덱으로 세지 않는다(DF-RL4 · 5 플랫폼 몫)
"""사용자 결정 12-12 DF-RL 4 「일괄 덱은 세션 안 variants/<일괄 열쇠 12>/<값 지문 12>.k(새 종류 variant · 같은 값 지문이면 다시 안 지음)」.

op 은 C++ 갈래(cpp-variants-1219)가 짓는다 — 이 시험은 가짜 바이너리로 그 꼴(VA io_draft §4 — <output>/<일괄 열쇠>/<값 지문>.k · 보고 JSON)을
흉내 내어 러너의 등록만 본다. 같은 값 지문의 덱이 이미 있으면 바이너리가 건드리지 않으므로 다시 등록되지 않는다.
"""
from __future__ import annotations

import shutil
import sys
import uuid
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
import ulid
from sqlalchemy import delete, select

from app.config import settings
from app.models import Job, Session, SessionFile, User
from app.modules.auto import services as auto
from app.shared import security, storage
from app.worker import runner_loop as rl

pytestmark = pytest.mark.asyncio(loop_scope="session")
BATCH, FP1, FP2 = "a1b2c3d4e5f6", "111111111111", "222222222222"


@pytest.fixture
async def sess(db):
    u = User(email=f"vk_{uuid.uuid4().hex}@kooremapper.test", password_hash=security.hash_password("x"), is_active=True)
    db.add(u)
    await db.commit()
    await db.refresh(u)
    sid = ulid.new().str
    s = Session(id=sid, user_id=u.id, name="vk", storage_path=storage.session_rel_dir(u.id, sid))
    db.add(s)
    await db.commit()
    d = storage.ensure_session_dir(u.id, sid)
    (d / "base.k").write_text("*KEYWORD\n*END\n")
    db.add(SessionFile(session_id=sid, filename="base.k", rel_path=f"{s.storage_path}/base.k", kind="input", size_bytes=15,
                       sha256="d" * 64))
    await db.commit()
    try:
        yield u, s
    finally:
        await db.execute(delete(Job).where(Job.session_id == s.id))
        await db.execute(delete(SessionFile).where(SessionFile.session_id == s.id))
        await db.execute(delete(Session).where(Session.id == s.id))
        await db.execute(delete(User).where(User.id == u.id))
        await db.commit()
        shutil.rmtree(d, ignore_errors=True)


def _fake(tmp_path, monkeypatch, body: str):
    fake = tmp_path / "KooRemapper"
    fake.write_text("#!/bin/sh\n[ \"$1\" = deck_variants ] || exit 0\n" + body)
    fake.chmod(0o755)
    monkeypatch.setattr(settings, "kooremapper_bin", fake)
    monkeypatch.setattr(settings, "job_launcher", "")
    monkeypatch.setattr(rl, "build_command", lambda op, args, wd: _Built(["deck_variants", "cfg.yaml"]))


class _Built:
    def __init__(self, argv):
        self.argv, self.written_files, self.error = argv, {}, None


async def _run(db, u, s, op="deck_variants", args=None):
    job = Job(id=ulid.new().str, session_id=s.id, user_id=u.id, operation=op, args=args or {"model": "base.k", "output": "variants"},
              status="queued")
    db.add(job)
    await db.commit()
    await rl._execute(job.id)
    await db.refresh(job)
    return job


async def _kinds(db, sid) -> dict[str, str]:
    q = select(SessionFile).where(SessionFile.session_id == sid).execution_options(populate_existing=True)   # 러너가 다른 세션으로 고쳤다
    return {f.filename: f.kind for f in (await db.execute(q)).scalars()}


async def test_decks_under_the_output_root_are_variants_and_the_report_is_an_output(db, sess, tmp_path, monkeypatch):
    u, s = sess
    _fake(tmp_path, monkeypatch, f"mkdir -p variants/{BATCH}\nprintf '*KEYWORD\\n*END\\n' > variants/{BATCH}/{FP1}.k\n"
                                 f"printf '*KEYWORD\\n*END\\n' > variants/{BATCH}/{FP2}.k\nprintf '{{}}' > variants/{BATCH}/deck_variants.json\n"
                                 "printf 'x' > note.k\n")
    job = await _run(db, u, s)
    assert job.status == "succeeded", job.error_summary
    k = await _kinds(db, s.id)
    assert k[f"variants/{BATCH}/{FP1}.k"] == "variant" and k[f"variants/{BATCH}/{FP2}.k"] == "variant"
    assert k[f"variants/{BATCH}/deck_variants.json"] == "output" and k["note.k"] == "output" and k["base.k"] == "input"
    # 입력 덱으로 세지 않는다 — auto_changes 의 입력은 그대로 base.k 하나
    items = [i for i in (await auto.changes(db, u, since=None, limit=500))["items"] if i["subject"]["refs"]["dynaforge"] == s.id]
    assert [x["name"] for x in items[0]["inputs"]] == ["base.k"] and items[0]["ready"]["deck_ready"] is True


async def test_an_existing_fingerprint_is_not_registered_again_and_other_roots_or_ops_stay_outputs(db, sess, tmp_path, monkeypatch):
    u, s = sess
    _fake(tmp_path, monkeypatch, f"mkdir -p variants/{BATCH} other\n[ -f variants/{BATCH}/{FP1}.k ] || printf 'a' > variants/{BATCH}/{FP1}.k\n"
                                 f"printf 'b' > other/x.k\nprintf 'c' > variants/{BATCH}/fresh.k\n")
    first = await _run(db, u, s)
    again = await _run(db, u, s)
    assert first.status == again.status == "succeeded"
    rows = {f.filename: f for f in (await db.execute(select(SessionFile).where(SessionFile.session_id == s.id))).scalars()}
    assert rows[f"variants/{BATCH}/{FP1}.k"].origin_job_id == first.id, "같은 지문은 다시 짓지 않는다 — 두 번째 잡이 덮지 않았다"
    assert rows[f"variants/{BATCH}/fresh.k"].kind == "variant" and rows["other/x.k"].kind == "output", "산출 뿌리 밖은 output"
    # 다른 op 이 같은 자리에 쓴 덱은 variant 가 아니다(덮어쓴 행은 그 잡의 종류로)
    other = await _run(db, u, s, op="strip", args={"model": "base.k", "output": "variants"})
    assert other.status == "succeeded"
    assert (await _kinds(db, s.id))[f"variants/{BATCH}/fresh.k"] == "output"
    # 산출 뿌리를 다른 이름으로 주면 그 아래가 variant
    root = await _run(db, u, s, args={"model": "base.k", "output": "other"})
    assert root.status == "succeeded" and (await _kinds(db, s.id))["other/x.k"] == "variant"


async def test_a_refused_candidate_fails_the_job_but_built_decks_still_become_variants(db, sess, tmp_path, monkeypatch):
    """후보 하나라도 거절이면 op 은 rc 1 이지만 지은 덱은 남는다 — 러너는 rc 1 이어도 그 덱을 variant 로 올린다(VA 결정 12-19)."""
    u, s = sess
    _fake(tmp_path, monkeypatch, f"mkdir -p variants/{BATCH}\nprintf 'a' > variants/{BATCH}/{FP1}.k\nprintf '{{}}' > variants/{BATCH}/deck_variants.json\n"
                                 "echo '[ERROR] 후보 하나를 거절했다' \nexit 1\n")
    job = await _run(db, u, s)
    assert job.status == "failed" and job.exit_code == 1, (job.status, job.exit_code)
    k = await _kinds(db, s.id)
    assert k[f"variants/{BATCH}/{FP1}.k"] == "variant" and k[f"variants/{BATCH}/deck_variants.json"] == "output"
