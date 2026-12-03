"""외부 잡 반입·제출·폴링 — 실패와 모름이 **성공으로 새지 않는지**를 고정한다.

이 경로의 위험은 전부 한 모양이다. 안 된 것이 됐다고 남으면 사용자는 네 시간을 기다린
뒤에야 안다. 그래서 여기서 고정하는 것은 "잘 되는 길" 이 아니라 **안 된 것이 안 됐다고
남는지**다.

2026-10-14 에 흐름이 바뀌었다 — SmartTwinMCP(:5013)로 옮기면서 **덱을 나른다.** 그래서
새로 지키는 것 넷.
  ① 반입이 제출보다 **먼저** 일어나고, 올린 경로가 제출 인자에 실린다
  ② `work_dir` 가 **잡마다 고유**하다 — 받는 쪽은 그 자리에 덱이 이미 있으면 새 덱을
     조용히 무시한다(`script.sh:46-52`)
  ③ 시간 초과에 **다시 제출하지 않는다** — ②가 있으므로 재제출은 묵은 덱으로 돈다
  ④ 끝났는지는 `job_status` **와** `get_job_details` 를 합쳐서 판정한다
"""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
import ulid
from sqlalchemy import delete

from app.models import Job, PersonalAccessToken, Session, User
from app.shared import security, storage
from app.shared.storage import session_rel_dir

pytestmark = pytest.mark.asyncio(loop_scope="session")

OP = "stcx_fullangle_drop"
UPLOADED = "/shared/uploads/users/admin/data/J_model.k"

RESULT = "/data/single/admin/drop_98765"
_BODY = {"ok": True, "registry_id": 12, "job_id": "98765",
         "work_dir": "/data/df/J", "output_dir": f"{RESULT}/output",
         "sphere_report_path": f"{RESULT}/output/sphere_report.html",
         "result_dir": RESULT, "model_source": "copied"}


def _env(body, *, ok=True, exit_code=0, stderr=""):
    return {"tool": "fullangle_drop_simulation@1.1.0", "ok": ok, "exit_code": exit_code,
            "stdout": "", "stderr": stderr, "result": body,
            "transport": "local", "command": ""}


def _status_env(squeue):
    # 상태 응답의 work_dir 은 registry 의 것 = 결과 폴더다(받는 쪽 b1274d04)
    return _env({"ok": True, "job_id": 12, "tool": "fullangle_drop_simulation",
                 "work_dir": RESULT, "output_dir": f"{RESULT}/output",
                 "squeue": squeue})


def _details_env(ids):
    return _env({"ok": True, "job": {"id": 12, "tool_name": "fullangle_drop_simulation",
                                     "work_dir": "/data/df/J", "slurm_job_ids": list(ids)}})


def _q(**by_id):
    return {k: {"state": v, "name": "drop", "reason": None} for k, v in by_id.items()}


class _FakeUploader:
    """StcxUploader 대역 — 올렸는지, 무엇을 올렸는지 들고 있다."""

    def __init__(self, reply=None, delete_reply=None):
        self.reply = reply if reply is not None else {
            "ok": True, "file_path": UPLOADED, "bytes": 14, "chunks": 1, "upload_id": "up-1"}
        self.delete_reply = delete_reply if delete_reply is not None else {"ok": True}
        self.calls: list[dict] = []
        self.deleted: list[str] = []

    async def upload(self, src, *, job_id):
        self.calls.append({"src": str(src), "job_id": job_id})
        return self.reply

    async def delete(self, upload_id):
        self.deleted.append(upload_id)
        return self.delete_reply

    async def close(self):
        pass


class _Fake:
    """StcxClient 대역 — 무엇을 어떤 인자로 불렀는지 들고 있다."""

    def __init__(self, *, submit=None, status=None, details=None, found=None):
        self.submit_reply = submit if submit is not None else {"ok": True, "result": _env(_BODY)}
        self.status_reply = (status if status is not None
                             else {"ok": True, "result": _status_env(_q(**{"101": "RUNNING"}))})
        self.details_reply = (details if details is not None
                              else {"ok": True, "result": _details_env(["101"])})
        self.found_reply = found          # work_dir 로 찾을 때의 답(시간초과 복구 경로)
        self.submits: list[dict] = []
        self.status_calls: list[tuple] = []
        self.detail_calls: list[tuple] = []
        self.uploader: _FakeUploader | None = None

    async def submit_fullangle_drop(self, args, *, dry_run=False):
        self.submits.append({"args": dict(args), "dry_run": dry_run})
        return self.submit_reply

    async def job_status(self, registry_id=None, *, work_dir=""):
        self.status_calls.append((registry_id, work_dir))
        if registry_id in (None, "") and work_dir:
            return self.found_reply if self.found_reply is not None else {"ok": False,
                                                                         "error": "not_found"}
        return self.status_reply

    async def job_details(self, registry_id=None, *, work_dir=""):
        self.detail_calls.append((registry_id, work_dir))
        return self.details_reply

    async def close(self):
        pass


@pytest.fixture()
def patched(monkeypatch):
    """_stcx()·StcxUploader·설정 넷을 대역으로 바꾼다. 망도 게이트웨이도 필요 없다."""
    from app.config import settings
    from app.worker import runner_loop

    monkeypatch.setattr(settings, "gateway_pat", "pat-test")
    monkeypatch.setattr(settings, "stcx_backend_url", "http://stcx.test")
    monkeypatch.setattr(settings, "stcx_work_root", "/data/df")
    monkeypatch.setattr(settings, "stcx_lstc_ip", "192.168.122.1")

    def _install(fake, uploader=None):
        up = uploader if uploader is not None else _FakeUploader()
        fake.uploader = up
        monkeypatch.setattr(runner_loop, "_stcx", lambda: fake)
        def _make(_url, **kw):
            up.made_with = kw
            return up
        monkeypatch.setattr(runner_loop, "StcxUploader", _make)
        return fake

    return _install


async def _mk(db, deck="*KEYWORD\n*END\n"):
    u = User(email=f"x_{ulid.new().str}@kooremapper.test",
             password_hash=security.hash_password("x"), is_active=True)
    db.add(u)
    await db.commit()
    await db.refresh(u)
    sid = ulid.new().str
    from app.database import SessionLocal
    async with SessionLocal() as s:
        s.add(Session(id=sid, user_id=u.id, name="s", storage_path=session_rel_dir(u.id, sid)))
        await s.commit()
    wd = storage.ensure_session_dir(u.id, sid)
    (wd / "model.k").write_text(deck, encoding="utf-8")
    return u, sid, wd


async def _cleanup(uid):
    from app.database import SessionLocal
    async with SessionLocal() as s:
        await s.execute(delete(Job).where(Job.user_id == uid))
        await s.execute(delete(Session).where(Session.user_id == uid))
        await s.execute(delete(PersonalAccessToken).where(PersonalAccessToken.user_id == uid))
        await s.execute(delete(User).where(User.id == uid))
        await s.commit()


async def _submit(db, uid, sid, wd, args):
    from app.database import SessionLocal
    from app.worker.runner_loop import _submit_external
    jid = ulid.new().str
    async with SessionLocal() as s:
        s.add(Job(id=jid, session_id=sid, user_id=uid, operation=OP, args=args, status="running"))
        await s.commit()
    async with SessionLocal() as s:
        job = await s.get(Job, jid)
        await _submit_external(s, job, wd)
    async with SessionLocal() as s:
        return await s.get(Job, jid)


# ── 제출 ────────────────────────────────────────────────────────────────────
async def test_submit_keeps_the_job_running_and_records_the_handle(db, patched):
    fake = patched(_Fake())
    u, sid, wd = await _mk(db)
    try:
        job = await _submit(db, u.id, sid, wd, {"model": "model.k", "num_directions": 162})
        assert job.status == "running", "제출 직후 끝난 것으로 접으면 안 된다"
        assert job.external_kind == "stcx_mcp"
        assert job.external_ref["registry_id"] == 12
        assert job.external_ref["slurm_job_id"] == "98765"
        assert job.external_ref["sphere_report_path"].endswith("sphere_report.html")
        assert job.external_ref["result_dir"] == RESULT, "결과를 가져올 때의 기준"
        assert job.external_ref["model_source"] == "copied"
        assert job.external_poll_at is not None
        assert fake.submits[-1]["dry_run"] is False
    finally:
        await _cleanup(u.id)


async def test_the_deck_is_uploaded_before_submitting_and_its_path_is_what_we_send(db, patched):
    """★stcx 는 이 서버의 경로를 못 연다 — 올린 **그쪽 경로**를 보내야 한다."""
    fake = patched(_Fake())
    u, sid, wd = await _mk(db)
    try:
        job = await _submit(db, u.id, sid, wd, {"model": "model.k"})
        assert fake.uploader.calls, "반입이 아예 일어나지 않았다"
        assert fake.uploader.calls[-1]["src"] == str(wd / "model.k")
        assert fake.uploader.calls[-1]["job_id"] == job.id, "잡 id 로 반입 이름을 갈라야 한다"
        assert fake.submits[-1]["args"]["model_file_path"] == UPLOADED
        assert job.external_ref["uploaded_path"] == UPLOADED
    finally:
        await _cleanup(u.id)


async def test_the_upload_is_deleted_once_the_registry_id_is_back(db, patched):
    """잡은 업로드 원본을 다시 보지 않는다 — 받는 쪽이 스테이징으로 복사한 **사본**을 backend 에
    보낸다. 안 지우면 `<잡 id>_<이름>.k` 가 잡마다 stcx 에 쌓인다(요청서 §7)."""
    fake = patched(_Fake())
    u, sid, wd = await _mk(db)
    try:
        job = await _submit(db, u.id, sid, wd, {"model": "model.k"})
        assert job.status == "running"
        assert fake.uploader.deleted == ["up-1"]
        assert job.external_ref["upload_id"] == "up-1", "지우기가 실패하면 사람이 쓸 손잡이"
    finally:
        await _cleanup(u.id)


async def test_a_failed_delete_does_not_touch_the_submitted_job(db, patched):
    fake = patched(_Fake(), uploader=_FakeUploader(delete_reply={"ok": False,
                                                                 "error": "http_403"}))
    u, sid, wd = await _mk(db)
    try:
        job = await _submit(db, u.id, sid, wd, {"model": "model.k"})
        assert fake.uploader.deleted == ["up-1"]
        assert job.status == "running" and job.external_ref["registry_id"] == 12
    finally:
        await _cleanup(u.id)


async def test_a_stale_deck_is_warned_about_but_the_job_still_runs(db, patched, caplog):
    """★B — `work_dir` 이 잡마다 고유하니 늘 "copied" 여야 한다. "existing" 이면 받는 쪽이
    올린 덱 대신 작업 폴더에 있던 덱을 썼다. 잡은 이미 돌고 있으니 **경고로 남긴다.**"""
    import logging
    patched(_Fake(submit={"ok": True, "result": _env({**_BODY, "model_source": "existing"})}))
    u, sid, wd = await _mk(db)
    try:
        with caplog.at_level(logging.WARNING, logger="koorm.worker"):
            job = await _submit(db, u.id, sid, wd, {"model": "model.k"})
        assert job.status == "running"
        assert job.external_ref["model_source"] == "existing"
        assert any("model_source=existing" in r.getMessage() for r in caplog.records)
    finally:
        await _cleanup(u.id)


async def test_the_work_dir_is_unique_per_job(db, patched):
    """★받는 쪽은 `work_dir/<model_file>` 이 이미 있으면 새 덱을 조용히 무시한다."""
    fake = patched(_Fake())
    u, sid, wd = await _mk(db)
    try:
        job = await _submit(db, u.id, sid, wd, {"model": "model.k"})
        assert fake.submits[-1]["args"]["work_dir"] == f"/data/df/{job.id}"
    finally:
        await _cleanup(u.id)


async def test_the_form_values_are_mapped_to_the_receiving_names(db, patched):
    """이름이 다르다 — 우리 이름으로 보내면 `additionalProperties: False` 가 통째로 거절한다."""
    fake = patched(_Fake())
    u, sid, wd = await _mk(db)
    try:
        await _submit(db, u.id, sid, wd, {
            "model": "model.k", "num_directions": 162, "height": 900, "t_final": 0.004,
            "drop_surface": "RigidWall", "ncpu": 8, "memory": "16G", "time_limit": "06:00:00",
            "postprocess_enabled": True, "auto_deep": False, "auto_sphere": True,
            "yield_stress_mpa": 280, "scenario_name": "낙하-A"})
        a = fake.submits[-1]["args"]
        assert a["num_angles"] == 162
        assert a["drop_height_mm"] == 900
        assert a["simulation_time_s"] == 0.004
        assert a["drop_surface_type"] == "RigidWall"
        assert a["enable_postprocess"] is True and a["auto_deep"] is False
        assert a["yield_stress_mpa"] == 280
        assert a["project_name"] == "낙하-A"
        assert a["lstc_license_ip"] == "192.168.122.1"
        # 우리 이름이 섞여 나가면 안 된다
        for ours in ("num_directions", "height", "t_final", "drop_surface",
                     "postprocess_enabled", "scenario_name"):
            assert ours not in a, f"{ours} 는 받는 쪽 이름이 아니다"
    finally:
        await _cleanup(u.id)


async def test_no_scenario_overrides_are_ever_sent(db, patched):
    """★`extra_scenario_overrides` 는 **리스트를 통째로 바꾼다** — 기본 시나리오(피보나치
    각도·후처리)가 지워진다. 이번 판에서는 한 번도 보내지 않는다."""
    fake = patched(_Fake())
    u, sid, wd = await _mk(db)
    try:
        await _submit(db, u.id, sid, wd, {"model": "model.k", "num_directions": 50})
        assert "extra_scenario_overrides" not in fake.submits[-1]["args"]
        assert "scenario_overrides" not in fake.submits[-1]["args"]
    finally:
        await _cleanup(u.id)


async def test_a_path_escape_in_the_model_name_is_refused(db, patched):
    fake = patched(_Fake())
    u, sid, wd = await _mk(db)
    try:
        job = await _submit(db, u.id, sid, wd, {"model": "../../etc/passwd"})
        assert job.status == "failed"
        assert not fake.submits and not fake.uploader.calls
    finally:
        await _cleanup(u.id)


async def test_a_missing_model_is_refused_before_calling_out(db, patched):
    fake = patched(_Fake())
    u, sid, wd = await _mk(db)
    try:
        job = await _submit(db, u.id, sid, wd, {"model": "nope.k"})
        assert job.status == "failed"
        assert not fake.submits and not fake.uploader.calls
    finally:
        await _cleanup(u.id)


@pytest.mark.parametrize("key", ["gateway_pat", "stcx_backend_url", "stcx_work_root",
                                 "stcx_lstc_ip"])
async def test_a_missing_setting_turns_the_job_off_loudly(db, patched, monkeypatch, key):
    """넷 중 **하나라도** 비면 꺼진 것이다 — 조용히 성공하면 제출된 줄 알고 기다린다."""
    from app.config import settings
    fake = patched(_Fake())
    monkeypatch.setattr(settings, key, "")
    u, sid, wd = await _mk(db)
    try:
        job = await _submit(db, u.id, sid, wd, {"model": "model.k"})
        assert job.status == "failed"
        assert key.upper().replace("STCX_", "STCX_") in (job.error_summary or "").upper() \
            or key.upper() in (job.error_summary or "").upper().replace("KOORM_", "")
        assert not fake.submits and not fake.uploader.calls
    finally:
        await _cleanup(u.id)


async def test_an_unsupported_option_is_refused_by_the_catalog(db, patched):
    """각도 프리셋은 이번 판에 칸이 없다 — 보내면 **거절**된다(조용히 안 버려진다)."""
    fake = patched(_Fake())
    u, sid, wd = await _mk(db)
    try:
        job = await _submit(db, u.id, sid, wd, {"model": "model.k", "angle_preset": "fib-100"})
        assert job.status == "failed"
        assert "angle_preset" in (job.error_summary or "")
        assert not fake.submits and not fake.uploader.calls
    finally:
        await _cleanup(u.id)


async def test_an_unsupported_option_is_refused_by_the_drift_guard(db, patched, monkeypatch):
    """카탈로그가 먼저 막는다. 그러나 **칸이 다시 생기고 매핑을 잊으면** 이 관문이 잡는다 —
    그때 조용히 버려지면 고른 값이 해석에 아무 영향을 안 주는데 잡은 성공한다."""
    from app.runner import catalog as cat
    fake = patched(_Fake())
    monkeypatch.setattr(cat, "validate_args", lambda op, args: [])
    u, sid, wd = await _mk(db)
    try:
        job = await _submit(db, u.id, sid, wd, {"model": "model.k", "include_faces": True})
        assert job.status == "failed"
        assert "include_faces" in (job.error_summary or "")
        assert not fake.submits and not fake.uploader.calls
    finally:
        await _cleanup(u.id)


async def test_an_include_deck_is_refused_before_uploading(db, patched):
    """받는 쪽은 모델 파일 **하나**만 받는다 — 인클루드를 두고 올리면 반쪽 모델이 돈다."""
    fake = patched(_Fake())
    u, sid, wd = await _mk(db, deck="*KEYWORD\n*INCLUDE\nparts/frame.k\n*END\n")
    try:
        job = await _submit(db, u.id, sid, wd, {"model": "model.k"})
        assert job.status == "failed"
        assert "INCLUDE" in (job.error_summary or "")
        assert not fake.uploader.calls, "한 바이트도 올리지 않아야 한다"
    finally:
        await _cleanup(u.id)


async def test_a_commented_out_include_is_not_mistaken_for_one(db, patched):
    """`$` 로 주석 처리된 줄은 인클루드가 아니다 — 멀쩡한 덱을 막으면 그것도 결함이다."""
    fake = patched(_Fake())
    u, sid, wd = await _mk(db, deck="*KEYWORD\n$*INCLUDE\n$ parts/frame.k\n*END\n")
    try:
        job = await _submit(db, u.id, sid, wd, {"model": "model.k"})
        assert job.status == "running" and fake.submits
    finally:
        await _cleanup(u.id)


async def test_an_upload_failure_fails_the_job_without_submitting(db, patched):
    fake = patched(_Fake(), uploader=_FakeUploader({"ok": False, "error": "http_413",
                                                    "detail": "too big"}))
    u, sid, wd = await _mk(db)
    try:
        job = await _submit(db, u.id, sid, wd, {"model": "model.k"})
        assert job.status == "failed" and "반입" in (job.error_summary or "")
        assert not fake.submits
        assert job.external_kind is None, "제출 안 된 잡에 핸들을 달면 영영 폴링한다"
    finally:
        await _cleanup(u.id)


async def test_a_tool_refusal_fails_the_job(db, patched):
    fake = patched(_Fake(submit={"ok": True, "result": _env({"ok": False, "reason": "backend 제출 실패"},
                                                     ok=False, exit_code=1)}))
    u, sid, wd = await _mk(db)
    try:
        job = await _submit(db, u.id, sid, wd, {"model": "model.k"})
        assert job.status == "failed" and job.external_kind is None
        assert fake.uploader.deleted == []
    finally:
        await _cleanup(u.id)


async def test_an_arg_validation_failure_fails_the_job(db, patched):
    """검증 실패는 봉투가 **아니다** — `{"ok": false, "error": …}` 로만 온다."""
    patched(_Fake(submit={"ok": True, "result": {
        "ok": False, "error": "lstc_license_ip: does not match", "tool": "x@1.1.0"}}))
    u, sid, wd = await _mk(db)
    try:
        job = await _submit(db, u.id, sid, wd, {"model": "model.k"})
        assert job.status == "failed" and job.external_kind is None
        assert "does not match" in (job.error_summary or "")
    finally:
        await _cleanup(u.id)


async def test_gateway_unavailable_fails_the_job(db, patched):
    patched(_Fake(submit={"ok": False, "error": "unavailable", "detail": "PAT 없음"}))
    u, sid, wd = await _mk(db)
    try:
        job = await _submit(db, u.id, sid, wd, {"model": "model.k"})
        assert job.status == "failed" and "unavailable" in (job.error_summary or "")
    finally:
        await _cleanup(u.id)


# ── 시간 초과 — 재제출 금지 ─────────────────────────────────────────────────
async def test_a_timeout_does_not_resubmit_and_recovers_the_registry_id(db, patched):
    """★끊긴 것은 응답뿐이고 제출은 됐을 수 있다. 그리고 두 번째 제출은 첫 번째가 둔
    **묵은 덱**으로 돈다(`script.sh:46-52`). 그래서 재제출 대신 찾는다."""
    fake = patched(_Fake(
        submit={"ok": False, "error": "transport_error", "detail": "ReadTimeout"},
        found={"ok": True, "result": _status_env({})}))
    u, sid, wd = await _mk(db)
    try:
        job = await _submit(db, u.id, sid, wd, {"model": "model.k"})
        assert len(fake.submits) == 1, f"재제출이 일어났다({len(fake.submits)}번)"
        assert job.status == "running"
        assert job.external_ref["registry_id"] == 12
        assert fake.status_calls[-1][1] == f"/data/df/{job.id}", "work_dir 로 찾아야 한다"
        assert fake.uploader.deleted == ["up-1"], "찾았으면 registry 가 있다 — 복사는 끝났다"
        assert job.external_ref["result_dir"] == RESULT, "복구해도 결과 폴더는 상태 응답에 있다"
    finally:
        await _cleanup(u.id)


async def test_a_timeout_with_nothing_found_fails_the_job(db, patched):
    fake = patched(_Fake(submit={"ok": False, "error": "transport_error", "detail": "ReadTimeout"},
                         found={"ok": False, "error": "not_found"}))
    u, sid, wd = await _mk(db)
    try:
        job = await _submit(db, u.id, sid, wd, {"model": "model.k"})
        assert len(fake.submits) == 1
        assert job.status == "failed" and job.external_kind is None
        assert fake.uploader.deleted == [], "registry 가 없으면 받는 쪽이 아직 복사 전일 수 있다"
    finally:
        await _cleanup(u.id)


# ── 폴링 ────────────────────────────────────────────────────────────────────
async def _poll_with(db, uid, sid, wd, fake, patched):
    from app.database import SessionLocal
    from app.worker.runner_loop import _poll_external_once
    patched(fake)
    job = await _submit(db, uid, sid, wd, {"model": "model.k"})
    async with SessionLocal() as s:          # 기한을 과거로 당겨 이번 스캔에 걸리게 한다
        j = await s.get(Job, job.id)
        j.external_poll_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        await s.commit()
    await _poll_external_once()
    async with SessionLocal() as s:
        return await s.get(Job, job.id)


@pytest.mark.parametrize("squeue,ids,expect", [
    ({}, ["101"], "succeeded"),                        # 큐에서 다 사라졌다
    (_q(**{"101": "RUNNING"}), ["101"], "running"),
    (_q(**{"101": "FAILED"}), ["101"], "failed"),
    (_q(**{"101": "TIMEOUT"}), ["101"], "failed"),
    ({}, [], "running"),                               # ★제출 직후 — 끝난 것이 아니다
])
async def test_poll_maps_cluster_state_to_job_status(db, patched, squeue, ids, expect):
    u, sid, wd = await _mk(db)
    try:
        fake = _Fake(status={"ok": True, "result": _status_env(squeue)},
                     details={"ok": True, "result": _details_env(ids)})
        job = await _poll_with(db, u.id, sid, wd, fake, patched)
        assert job.status == expect
        if expect == "running":
            assert job.external_poll_at is not None, "계속 볼 기한이 있어야 한다"
        else:
            assert job.external_poll_at is None, "끝난 잡을 계속 두드리지 않는다"
    finally:
        await _cleanup(u.id)


async def test_poll_reads_the_state_word_and_failed_angles(db, patched):
    """KR-10 — 받는 쪽 state(끝난 잡은 sacct) · runs_summary 로 가른다. 큐가 비어도 실패는 실패이고, 드라이버가 끝나도 각도가 죽었으면
    실패다(글에 실패 각도 수)."""
    u, sid, wd = await _mk(db)
    try:
        for extra, expect, says in (
            ({"state": "failed", "slurm_states": {"101": "FAILED"}}, "failed", "FAILED"),
            ({"state": "completed", "slurm_states": {"101": "COMPLETED"}, "runs_summary": {"completed": 160, "failed": 2}},
             "failed", "각도 2 개 실패"),
            ({"state": "completed", "slurm_states": {"101": "COMPLETED"}, "runs_summary": {"completed": 162}}, "succeeded", None),
        ):
            env = _status_env({})
            env["result"].update(extra)
            job = await _poll_with(db, u.id, sid, wd, _Fake(status={"ok": True, "result": env}), patched)
            assert job.status == expect, (extra, job.status)
            if says:
                assert says in (job.error_summary or ""), job.error_summary
    finally:
        await _cleanup(u.id)


async def test_poll_asks_both_tools_with_the_registry_id(db, patched):
    """★종료 근거(`slurm_job_ids`)가 상태 응답에 없어서 둘을 합친다."""
    u, sid, wd = await _mk(db)
    try:
        fake = _Fake()
        await _poll_with(db, u.id, sid, wd, fake, patched)
        assert fake.status_calls[-1][0] == 12
        assert fake.detail_calls[-1][0] == 12, "get_job_details 를 안 불렀다"
    finally:
        await _cleanup(u.id)


async def test_poll_skips_details_when_the_status_carries_word_and_ids(db, patched):
    """KR-10 판 상태 응답은 낱말과 id 목록을 함께 싣는다 — 그러면 get_job_details 를 부르지 않는다(사용자 결정 12-03 D22). 판정은
    두 번 부를 때와 같다(id 목록이 비면 아직 도는 것 · 낱말 completed 면 성공)."""
    u, sid, wd = await _mk(db)
    try:
        for extra, expect in (({"state": "completed", "slurm_job_ids": ["101"]}, "succeeded"),
                              ({"state": "unknown", "slurm_job_ids": []}, "running"),
                              ({"state": "failed", "slurm_job_ids": [], "sphere_job_id": "202",
                                "slurm_states": {"202": "FAILED"}}, "failed")):
            env = _status_env({})
            env["result"].update(extra)
            fake = _Fake(status={"ok": True, "result": env}, details={"ok": False, "error": "should_not_be_called"})
            job = await _poll_with(db, u.id, sid, wd, fake, patched)
            assert fake.detail_calls == [], "id 목록이 상태에 있는데 get_job_details 를 불렀다"
            assert job.status == expect, (extra, job.status)
        # 낱말만 있고 id 목록이 없는 판 — 지금처럼 두 번 부른다.
        env = _status_env({})
        env["result"]["state"] = "completed"
        fake = _Fake(status={"ok": True, "result": env})
        await _poll_with(db, u.id, sid, wd, fake, patched)
        assert fake.detail_calls, "id 목록이 없는 옛 판인데 get_job_details 를 건너뛰었다"
    finally:
        await _cleanup(u.id)


async def test_an_unreadable_status_never_becomes_done(db, patched):
    """**이 시험이 이 파일의 이유다.** 모름이 완료로 새면 결과 없이 succeeded 가 뜬다."""
    u, sid, wd = await _mk(db)
    try:
        cases = [
            # 상태는 멀쩡한데 모르는 slurm 상태
            _Fake(status={"ok": True, "result": _status_env(_q(**{"101": "WEIRD"}))}),
            # 상태 도구가 거절
            _Fake(status={"ok": True, "result": {"ok": False, "error": "no such job"}}),
            # 전송 실패
            _Fake(status={"ok": False, "error": "transport_error", "detail": "down"}),
            # ★id 목록을 못 읽었다 — 빈 목록으로 읽어 성공으로 접지 않는다
            _Fake(details={"ok": False, "error": "transport_error", "detail": "down"},
                  status={"ok": True, "result": _status_env({})}),
        ]
        for fake in cases:
            job = await _poll_with(db, u.id, sid, wd, fake, patched)
            assert job.status == "running", f"상태가 {job.status} 가 됐다"
            assert job.external_ref.get("last_state") == "unknown"
            assert job.external_ref.get("last_unknown")
    finally:
        await _cleanup(u.id)


async def test_poll_backs_off(db, patched):
    """시간 단위 잡을 30초마다 두드리지 않는다."""
    from app.config import settings
    u, sid, wd = await _mk(db)
    try:
        job = await _poll_with(db, u.id, sid, wd, _Fake(), patched)
        assert job.external_ref["poll_interval"] > settings.stcx_poll_min_sec
        assert job.external_ref["poll_interval"] <= settings.stcx_poll_max_sec
    finally:
        await _cleanup(u.id)


async def test_the_raw_reply_is_recorded_every_time(db, patched):
    """요청서 §4 — 종료 판정을 고치려면 **실제 응답**이 필요하다."""
    u, sid, wd = await _mk(db)
    try:
        job = await _poll_with(db, u.id, sid, wd, _Fake(), patched)
        assert "101" in job.external_ref["last_raw"]
    finally:
        await _cleanup(u.id)


@pytest.mark.parametrize("delegated", [False, True])
async def test_stcx_is_never_called_while_a_db_transaction_is_open(db, patched, monkeypatch, delegated):
    """덱을 훑고 올리고 제출하는 동안(_submit_external) · 상태를 묻는 동안(_poll_external_once) 워커의 DB 트랜잭션은 닫혀 있다 — 열어 두면
    바뀐 것 목록의 울타리가 그 시작에 멈추고(검토 2차), 유휴 한도(30분)를 넘는 올리기는 DB 가 접속을 끊어 제출 기록을 못 적는다."""
    from app.database import SessionLocal
    from app.worker import runner_loop
    made: list = []
    seen: list[tuple[str, bool]] = []

    def tracking():
        s = SessionLocal()
        made.append(s)
        return s

    def note(what):
        seen.append((what, any(x.in_transaction() for x in made)))

    class Up(_FakeUploader):
        async def upload(self, src, *, job_id):
            note("upload")
            return await super().upload(src, job_id=job_id)

        async def delete(self, upload_id):
            note("delete")
            return await super().delete(upload_id)

    class Stcx(_Fake):
        async def submit_fullangle_drop(self, args, *, dry_run=False):
            note("submit")
            return await super().submit_fullangle_drop(args, dry_run=dry_run)

        async def job_status(self, registry_id=None, *, work_dir=""):
            note("status")
            return await super().job_status(registry_id, work_dir=work_dir)

        async def job_details(self, registry_id=None, *, work_dir=""):
            note("details")
            return await super().job_details(registry_id, work_dir=work_dir)

    patched(Stcx(status={"ok": True, "result": _status_env({})}), Up())
    monkeypatch.setattr(runner_loop, "SessionLocal", tracking)
    if delegated:                                    # 위임 토큰으로 올리는 박스(12-03 D5) — 주인을 읽은 뒤 창구를 부르기 전에 닫는다
        from app.config import settings
        from app.worker import postprocess_return as pr

        async def _mint(email):
            note("mint")
            return {"ok": True, "token": "kst_probe_owner_1234"}
        monkeypatch.setattr(settings, "stcx_upload_delegated", True)
        monkeypatch.setattr(settings, "kooslurm_sso_secret", "s3cret")
        monkeypatch.setattr(pr, "_owner_token", _mint)
    u, sid, wd = await _mk(db)
    try:
        jid = ulid.new().str
        async with SessionLocal() as s:
            s.add(Job(id=jid, session_id=sid, user_id=u.id, operation=OP, args={"model": "model.k"}, status="running"))
            await s.commit()
        async with tracking() as s:                  # _execute 처럼 잡 · 세션을 읽은 채로 넘긴다
            job = await s.get(Job, jid)
            await s.get(Session, sid)
            await runner_loop._submit_external(s, job, wd)
        async with SessionLocal() as s:
            j = await s.get(Job, jid)
            assert j.status == "running" and j.external_ref["registry_id"] == 12, (j.status, j.error_summary)
            j.external_poll_at = datetime.now(timezone.utc) - timedelta(seconds=1)
            await s.commit()
        await runner_loop._poll_external_once()
        async with SessionLocal() as s:
            assert (await s.get(Job, jid)).status == "succeeded"
        assert {w for w, _ in seen} >= {"upload", "submit", "delete", "status", "details"} | ({"mint"} if delegated else set()), seen
        assert not [w for w, open_ in seen if open_], f"DB 트랜잭션을 연 채 stcx 를 불렀다: {seen}"
    finally:
        await _cleanup(u.id)

async def test_the_deck_upload_carries_the_owners_delegated_token_only_when_switched_on(db, patched, monkeypatch):
    """대시보드 SSO 를 켠 박스 — 스위치를 켜면 잡 소유자의 위임 토큰으로 올리고 지운다. 꺼져 있으면 이름 없이(예전 그대로). 토큰을
    못 받으면 올리지 않고 까닭과 함께 실패(사용자 결정 12-03 D5)."""
    from app.config import settings
    from app.worker import postprocess_return as pr
    u, sid, wd = await _mk(db)
    uid, email = u.id, u.email
    try:
        fake = _Fake()
        await _poll_with(db, uid, sid, wd, fake, patched)
        assert fake.uploader.made_with == {"token": None}, "스위치가 꺼져 있는데 신원을 실었다"

        asked = []

        async def _mint(email):
            asked.append(email)
            return {"ok": True, "token": "kst_owner_token_1234"}
        monkeypatch.setattr(settings, "stcx_upload_delegated", True)
        monkeypatch.setattr(settings, "kooslurm_sso_secret", "s3cret")
        monkeypatch.setattr(pr, "_owner_token", _mint)
        fake = _Fake()
        await _poll_with(db, uid, sid, wd, fake, patched)
        assert fake.uploader.made_with == {"token": "kst_owner_token_1234"} and asked == [email]

        async def _deny(email):
            return {"ok": False, "error": "sso_403", "detail": "위임 거절"}
        monkeypatch.setattr(pr, "_owner_token", _deny)
        fake = _Fake()
        job = await _poll_with(db, uid, sid, wd, fake, patched)
        assert job.status == "failed" and "덱 반입 신원" in job.error_summary and fake.uploader.calls == [], job.error_summary
    finally:
        await _cleanup(uid)


async def test_a_rejected_delegated_token_is_dropped_and_minted_once_again(db, patched, monkeypatch):
    """덱 올리기 · 지우기가 들고 있던 위임 토큰으로 401 · 403 을 받으면(같은 이름으로 다른 곳이 다시 받아 회수됐다) 그 토큰을 버리고 한 번
    새로 받아 한 번만 다시 한다 — 버리지 않으면 들고 있는 동안(최대 10분) 그 사람의 잡이 모두 같은 토큰으로 실패했다(검토 3차). 다시 받은
    것도 거절되면 잡은 지금처럼 실패하고 그 토큰도 버린다 — 다음 잡이 새로 받는다. 위임 창구(mint)만 대역이고 들고 있기는 진짜다."""
    import time

    from app.config import settings
    from app.worker import postprocess_return as pr
    from app.worker import runner_loop

    class Up(_FakeUploader):
        def __init__(self):
            super().__init__()
            self.token, self.rejects, self.delete_rejects, self.used = None, set(), set(), []

        async def upload(self, src, *, job_id):
            self.used.append(("up", self.token))
            if self.token in self.rejects:
                return {"ok": False, "error": "http_401", "detail": "token revoked"}
            return await super().upload(src, job_id=job_id)

        async def delete(self, upload_id):
            self.used.append(("del", self.token))
            if self.token in self.delete_rejects:
                return {"ok": False, "error": "http_403", "detail": "not yours"}
            return await super().delete(upload_id)

    mints: list[str] = []

    async def mint(url, secret, email, timeout=30.0):
        mints.append(email)
        return {"ok": True, "token": f"kst_fresh_{len(mints)}", "expires_in": 3600, "username": "u"}

    monkeypatch.setattr(settings, "stcx_upload_delegated", True)
    monkeypatch.setattr(settings, "kooslurm_sso_secret", "s3cret")
    monkeypatch.setattr(pr, "mint_user_token", mint)
    up = Up()
    patched(_Fake(), up)

    def _make(_url, **kw):
        up.token = kw.get("token")
        return up
    monkeypatch.setattr(runner_loop, "StcxUploader", _make)
    u, sid, wd = await _mk(db)
    email = u.email

    async def job():
        up.used.clear()
        return await _submit(db, u.id, sid, wd, {"model": "model.k"})
    try:
        # ① 들고 있던 토큰이 회수됐다 — 버리고 새로 받아 한 번 더 올린다. 다음 잡은 새로 받은 것을 들고 쓴다(창구는 한 번)
        pr._TOKENS[email] = ("kst_revoked", time.monotonic() + 600, "u")
        up.rejects = {"kst_revoked"}
        j1 = await job()
        assert j1.status == "running" and j1.external_ref["registry_id"] == 12, (j1.status, j1.error_summary)
        assert up.used == [("up", "kst_revoked"), ("up", "kst_fresh_1"), ("del", "kst_fresh_1")], up.used
        j2 = await job()
        assert j2.status == "running" and up.used == [("up", "kst_fresh_1"), ("del", "kst_fresh_1")], up.used
        assert mints == [email] and pr._TOKENS[email][0] == "kst_fresh_1"

        # ② 새로 받은 것도 거절된다 — 한 번만 다시 하고 지금처럼 실패, 그 토큰도 버린다. 다음 잡은 들고 있던 것 없이 새로 받는다
        pr._TOKENS[email] = ("kst_revoked", time.monotonic() + 600, "u")
        up.rejects = {"kst_revoked", "kst_fresh_2"}
        j3 = await job()
        assert j3.status == "failed" and "덱 반입 실패(http_401)" in j3.error_summary, (j3.status, j3.error_summary)
        assert up.used == [("up", "kst_revoked"), ("up", "kst_fresh_2")] and email not in pr._TOKENS, (up.used, pr._TOKENS.get(email))
        j4 = await job()
        assert j4.status == "running" and up.used[0] == ("up", "kst_fresh_3") and len(mints) == 3, (up.used, mints)

        # ③ 제출하는 사이 회수됐다 — 지우기가 거절되면 새로 받아 한 번 더 지운다
        up.delete_rejects = {"kst_fresh_3"}
        j5 = await job()
        assert j5.status == "running" and up.used == [("up", "kst_fresh_3"), ("del", "kst_fresh_3"), ("del", "kst_fresh_4")], up.used
        assert up.deleted[-2:] == ["up-1", "up-1"] and pr._TOKENS[email][0] == "kst_fresh_4"
    finally:
        pr._TOKENS.pop(email, None)
        await _cleanup(u.id)
