# 후처리 예약(7-1) — 가짜 KooSlurm(httpx MockTransport)으로 예약 · 확인 · 반입 · 실패 · 토큰 수명을 고정한다
"""무엇을 지키나 (계획 docs/01-plan/features/postprocess-reservation-1028.plan.md).

이 경로의 위험은 둘이다.
  ① **안 된 것이 됐다고 남는다** — 매니페스트가 말하지 않은 성공, 까닭 없는 실패, 끝없이 기다리는 잡.
  ② **신원이 엇갈리거나 샌다** — 잡 소유자가 아닌 사람의 kst_ 로 부르거나, 토큰이 인자 · 오류문 · 번들에 남는다.
     토큰은 인자로 받지 않고 KooSlurm 위임 창구에서 그때그때 받는다(사용자 결정 10-29).

⚠ 시험 DB 는 **떠 있는 dev 워커의 DB** 다. 그래서
  · 워커용 시험은 잡을 `running` 으로 넣고, 만든 시각 · 확인 시각을 **먼 미래(2100년)** 로 둔다 — 떠 있는 워커가
    시험 잡을 집거나 진짜 대시보드로 확인하러 가지 않는다. `poll_one` 을 그 시각으로 직접 부른다.
  · 라우트 시험은 queued 잡이 생기므로 같은 세션에 `running` 로컬 잡을 하나 먼저 둔다 — 세션 직렬화 규칙
    (`_claim_one`) 때문에 워커가 그 세션의 queued 잡을 집지 않는다.
"""
import copy
import functools
import hashlib
import json
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx
import pytest
import ulid
from sqlalchemy import delete, func, select, update

from app.database import SessionLocal
from app.models import ImpactReport, Job, OntoObject, Session, SessionFile, User
from app.runner.kooslurm_client import KooSlurmClient
from app.shared import diagnostics, security, storage
from app.worker import postprocess_return as pr

_aio = pytest.mark.asyncio(loop_scope="session")

_SPHERE = Path("/data/SmartTwinPostprocessor/lib/koo_sphere_report/examples/Test_001_report.html")
needs_sphere = pytest.mark.skipif(not _SPHERE.exists(), reason="sphere 샘플 없음")

SSO_URL = "http://kooslurm.test/api/auth/sso"
SECRET = "sso-shared-secret"
KEY = "stcx:4242"
SID = "4242"
REPORT = "output/sphere_report.html"
FAR = datetime(2100, 1, 1, tzinfo=timezone.utc)


def _manifest(raw: bytes, **over) -> dict:
    m = {"schema": "smarttwin.return_manifest", "version": 1, "written_at": "2026-10-29T01:00:00+09:00",
         "stage": "complete", "driver_rc": 0,
         "job": {"slurm_job_id": SID, "job_name": "phone_fib162", "web_user": "kim",
                 "sim_type": "fullangle_drop", "result_dir": "/data/single/kim/drop_4242", "output_dir": "output"},
         "postprocess": {"by": "report_job", "rc": 0, "report_job": {"id": "4243", "state": "COMPLETED",
                                                                    "exit_code": "0:0"},
                         "postprocess_job_id": None},
         "reports": [{"kind": "sphere", "path": REPORT, "present": True, "size": len(raw),
                      "sha256": hashlib.sha256(raw).hexdigest(), "reason": None, "log_tail": None}],
         "ok": True}
    m.update(over)
    return m


class FakeSlurm:
    """KooSlurm 대역 — 위임 창구(`/auth/sso`)와 대시보드 REST. 받은 요청을 들고 있다.

    위임 창구는 게이트웨이 규격대로 같은 사람의 직전 토큰을 회수하고 새 토큰을 낸다 — REST 는 살아 있는 토큰만 받는다.
    """

    def __init__(self):
        self.manifest = None          # dict 면 200, None 이면 404
        self.prev = False
        self.info = {"state": "RUNNING", "exitCode": "0:0"}   # None 이면 404
        self.files: dict[str, bytes] = {}
        self.status_of: dict[str, int] = {}   # 파일 경로 → 그 파일만 이 상태로 답한다
        self.fail_with = None         # 401 · 403 · 500 이면 REST 모든 요청에 그 상태
        self.sso_status = 200
        self.sso_body = None          # 200 이 아닐 때 돌려줄 본문
        self.minted: list[dict] = []  # 위임 요청 헤더
        self.live: dict[str, str] = {}   # email → 살아 있는 토큰
        self.calls: list[tuple] = []
        self.clients: list[httpx.AsyncClient] = []

    def revoke(self, email):
        self.live.pop(email, None)

    def _sso(self, request: httpx.Request) -> httpx.Response:
        h = request.headers
        self.minted.append({k: h.get(k) for k in ("x-heax-gateway-secret", "x-heax-user-email",
                                                  "x-hwax-delegate-email", "x-heax-client")})
        if self.sso_status != 200:
            return httpx.Response(self.sso_status, json=self.sso_body or {"success": False, "error": "nope"})
        assert h.get("x-heax-gateway-secret") == SECRET
        tok = f"kst_minted_{len(self.minted):04d}_" + "z" * 12
        email = h.get("x-hwax-delegate-email")
        self.live[email] = tok
        # KooSlurm 33bd0da1 의 응답 꼴 — 봉투 없이 맨 위에 토큰 · 수명 · 푼 사용자 이름
        return httpx.Response(200, json={"access_token": tok, "token_type": "bearer", "expires_in": 3600,
                                         "username": email.split("@")[0], "client": h.get("x-heax-client")})

    def handler(self, request: httpx.Request) -> httpx.Response:
        if str(request.url) == SSO_URL:
            return self._sso(request)
        path = request.url.params.get("path")
        auth = request.headers.get("authorization")
        self.calls.append((request.url.path, path, auth))
        if self.fail_with:
            return httpx.Response(self.fail_with, json={"success": False, "error": f"nope {self.fail_with}"})
        if auth not in {f"Bearer {t}" for t in self.live.values()}:
            return httpx.Response(401, json={"success": False, "error": "Invalid token"})
        m = re.fullmatch(r"/api/jobs/(\d+)/(info|files/download)", request.url.path)
        assert m and m.group(1) == SID, request.url.path
        if m.group(2) == "info":
            if self.info is None:
                return httpx.Response(404, json={"success": False, "error": f"Job {SID} not found"})
            return httpx.Response(200, json={"success": True, "job": {"jobId": SID, **self.info}})
        if path == "output/return_manifest.json":
            if self.manifest is None:
                return httpx.Response(404, json={"success": False, "error": f"File not found: {path}"})
            return httpx.Response(200, content=json.dumps(self.manifest).encode())
        if path == "output/return_manifest.prev.json":
            return (httpx.Response(200, content=b"{}") if self.prev
                    else httpx.Response(404, json={"success": False, "error": "File not found"}))
        if path in self.status_of:
            return httpx.Response(self.status_of[path], json={"success": False, "error": f"nope {self.status_of[path]}"})
        if path in self.files:
            return httpx.Response(200, content=self.files[path])
        return httpx.Response(404, json={"success": False, "error": f"File not found: {path}"})


@pytest.fixture()
async def slurm(monkeypatch):
    from app.config import settings
    from app.runner import kooslurm_client
    fake = FakeSlurm()
    monkeypatch.setattr(settings, "stcx_backend_url", "http://kooslurm.test/")
    monkeypatch.setattr(settings, "kooslurm_sso_secret", SECRET)

    def _client():
        c = httpx.AsyncClient(transport=httpx.MockTransport(fake.handler))
        fake.clients.append(c)
        return c

    def factory(base, token, *, timeout=30.0):
        return KooSlurmClient(base, token, client=_client())

    async def mint(url, secret, email, *, timeout=30.0):
        return await kooslurm_client.mint_user_token(url, secret, email, client=_client())

    monkeypatch.setattr(pr, "KooSlurmClient", factory)
    monkeypatch.setattr(pr, "mint_user_token", mint)
    pr._TOKENS.clear()
    yield fake
    pr._TOKENS.clear()
    for c in fake.clients:
        await c.aclose()


@pytest.fixture()
async def owner(db):
    u = User(email=f"pp_{ulid.new().str}@kooremapper.test",
             password_hash=security.hash_password("pw123456"), is_active=True)
    db.add(u)
    await db.commit()
    await db.refresh(u)
    home = storage.abs_path(str(u.id))
    made_home = not home.exists()       # 이미 있던 자리는 이 시험이 만든 것이 아니다 — 지우지 않는다
    sid = ulid.new().str
    s = Session(id=sid, user_id=u.id, name="pp", storage_path=storage.session_rel_dir(u.id, sid))
    db.add(s)
    await db.commit()
    await db.refresh(s)
    storage.ensure_session_dir(u.id, sid)
    yield u, s
    await db.execute(delete(ImpactReport).where(ImpactReport.user_id == u.id))
    await db.execute(delete(Job).where(Job.user_id == u.id))
    await db.execute(delete(SessionFile).where(SessionFile.session_id == s.id))
    await db.execute(delete(Session).where(Session.id == s.id))
    await db.execute(delete(User).where(User.id == u.id))
    await db.commit()
    shutil.rmtree(storage.session_abs_dir(u.id, sid), ignore_errors=True)
    # 사용자의 저장 자리(`storage/<사용자 id>`)도 — 세션 폴더만 지우면 빈 자리가 돌릴 때마다 쉰 개씩 쌓였다(재검토 11-15)
    if made_home:
        shutil.rmtree(home, ignore_errors=True)


def _args(**over):
    a = {"job_key": KEY, "sim_type": "fullangle_drop", "job_name": "phone_fib162",
         "project": "DEMO", "dev_rev": "dv1", "height": 2000, "floor": "concrete"}
    a.update(over)
    return a


async def _reserved(db, u, s, **over) -> Job:
    """라우트가 하는 일(소속 얼리기)을 거친 running 잡 + `start` — 먼 미래 시각으로."""
    job = Job(id=ulid.new().str, session_id=s.id, user_id=u.id, operation="postprocess", args=_args(**over),
              status="running", external_ref={"affiliation": "team-a"}, created_at=FAR)
    db.add(job)
    await db.commit()
    await pr.start(db, job, now=FAR)
    return job


async def _poll(db, job, minutes=1):
    now = FAR + timedelta(minutes=minutes)
    await pr.poll_one(db, job, now)
    await db.commit()
    return job


def _kst_anywhere(job: Job) -> bool:
    blob = json.dumps([job.args, job.external_ref, job.resolved_cmd, job.error_summary, job.warnings],
                      default=str, ensure_ascii=False)
    return "kst_" in blob


# ── 판정(순수) ───────────────────────────────────────────────────────────────
def test_judge_refuses_an_unknown_manifest_shape():
    v = pr.judge(_manifest(b"x", version=2), sim_type="fullangle_drop")
    assert not v["ok"] and "v1 만 읽습니다" in v["why"]


def test_judge_refuses_a_job_of_another_kind():
    v = pr.judge(_manifest(b"x"), sim_type="partial_impact")
    assert not v["ok"] and "partial_impact" in v["why"] and "fullangle_drop" in v["why"]


def test_judge_looks_at_present_before_ok():
    """후처리가 꺼진 잡은 `ok: true` 인데 리포트가 없다(KooSlurm `build`) — ok 만 보면 없는 것을 반입하러 간다."""
    m = _manifest(b"x", postprocess={"by": "disabled", "rc": None, "report_job": None, "postprocess_job_id": None})
    m["reports"][0].update(present=False, size=None, sha256=None,
                           reason="후처리 꺼짐(CHAIN_POSTPROCESS=false) — 리포트를 만들지 않았다")
    v = pr.judge(m, sim_type="fullangle_drop")
    assert not v["ok"] and "후처리 꺼짐" in v["why"]


def test_judge_refuses_a_report_outside_the_result_dir():
    m = _manifest(b"x")
    m["reports"][0]["path"] = "/data/elsewhere/sphere_report.html"
    v = pr.judge(m, sim_type="fullangle_drop")
    assert not v["ok"] and "결과 폴더 밖" in v["why"]


def test_judge_takes_the_present_report_and_names_the_missing_one():
    m = _manifest(b"x", ok=False)
    m["reports"].append({"kind": "impact", "path": "output/impact_report.html", "present": False,
                         "size": None, "sha256": None, "reason": "리포트 잡 9 가 FAILED", "log_tail": None})
    v = pr.judge(m, sim_type="fullangle_drop")
    assert v["ok"] and v["kind"] == "sphere"
    assert v["warnings"] and "impact" in v["warnings"][0] and "FAILED" in v["warnings"][0]


def test_judge_ingests_a_present_report_but_warns_about_a_failed_render():
    """unified_analyzer 의 rc 3 은 「분석 성공 · 렌더 실패」 다(KooD3plotReader K-4) — 실패로 접지 않는다."""
    m = _manifest(b"x", postprocess={"by": "report_job", "rc": 3,
                                     "report_job": {"id": "4243", "state": "FAILED", "exit_code": "3:0"},
                                     "postprocess_job_id": None})
    v = pr.judge(m, sim_type="fullangle_drop")
    assert v["ok"], v
    assert any("rc=3" in w for w in v["warnings"]) and any("FAILED(3:0)" in w for w in v["warnings"])


# ── 시작 ────────────────────────────────────────────────────────────────────
@_aio
async def test_without_the_dashboard_or_the_delegation_it_fails_plainly(db, owner, slurm, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "kooslurm_sso_secret", "")
    u, s = owner
    job = await _reserved(db, u, s)
    assert job.status == "failed" and "구성 안 됨" in job.error_summary
    assert "KOORM_KOOSLURM_SSO_SECRET" in job.error_summary and SECRET not in job.error_summary
    assert slurm.minted == [] and slurm.calls == []


@_aio
async def test_start_parks_the_job_without_the_token_in_its_args(db, owner, slurm):
    u, s = owner
    job = await _reserved(db, u, s)
    assert job.status == "running" and job.external_kind == pr.KIND
    assert job.external_ref["slurm_job_id"] == SID and job.resolved_cmd["job_key"] == KEY
    assert slurm.minted == [] and slurm.calls == [], "시작은 걸어 두기만 한다 — 첫 확인은 다음 스캔"


# ── 확인 · 반입 ─────────────────────────────────────────────────────────────
@_aio
async def test_404_keeps_waiting_with_the_owners_delegated_token(db, owner, slurm):
    u, s = owner
    job = await _reserved(db, u, s)
    await _poll(db, job)
    assert job.status == "running" and job.external_ref["cluster_state"] == "RUNNING"
    assert job.external_poll_at > FAR
    assert slurm.minted == [{"x-heax-gateway-secret": SECRET, "x-heax-user-email": u.email,
                             "x-hwax-delegate-email": u.email, "x-heax-client": "dynaforge"}], "게이트웨이와 같은 위임 규격"
    assert {a for _, _, a in slurm.calls} == {f"Bearer {slurm.live[u.email]}"}, "잡 소유자 본인의 kst_ 로 불러야 한다"
    assert not _kst_anywhere(job), "받은 토큰이 잡 행에 남았다"


@_aio
async def test_the_delegated_token_is_reused_across_polls(db, owner, slurm):
    """발급은 같은 이름의 직전 토큰을 회수한다 — 확인마다 받으면 KooSlurm 에 회수된 토큰이 쌓인다."""
    u, s = owner
    job = await _reserved(db, u, s)
    for m in (1, 2, 4):
        await _poll(db, job, minutes=m)
    assert job.status == "running" and len(slurm.minted) == 1


@_aio
async def test_a_revoked_token_is_minted_again_instead_of_failing(db, owner, slurm):
    """들고 있던 토큰이 다른 곳의 발급으로 회수되면 401 이다 — 한 번은 버리고 새로 받는다."""
    u, s = owner
    job = await _reserved(db, u, s)
    await _poll(db, job, minutes=1)
    slurm.revoke(u.email)
    await _poll(db, job, minutes=2)
    assert job.status == "running" and "다음 확인에 새로 받습니다" in job.external_ref["last_error"]
    await _poll(db, job, minutes=4)
    assert job.status == "running" and len(slurm.minted) == 2
    assert slurm.calls[-1][2] == f"Bearer {slurm.live[u.email]}"


@_aio
async def test_a_refused_delegation_fails_and_hides_any_token_it_echoes(db, owner, slurm):
    u, s = owner
    slurm.sso_status, slurm.sso_body = 403, {"success": False, "error": "client dynaforge 는 허용되지 않음 kst_leak_ABCDEFGH1234"}
    job = await _reserved(db, u, s)
    await _poll(db, job)
    assert job.status == "failed" and "내주지 않았습니다(sso_403)" in job.error_summary
    assert "허용되지 않음" in job.error_summary and "kst_leak" not in job.error_summary
    assert slurm.calls == [], "위임이 안 되면 대시보드를 부르지 않는다"


@_aio
async def test_a_delegation_server_error_is_retried(db, owner, slurm):
    u, s = owner
    slurm.sso_status = 502
    job = await _reserved(db, u, s)
    await _poll(db, job)
    assert job.status == "running" and job.external_ref["last_error"].startswith("sso sso_502")


@needs_sphere
@_aio
async def test_a_ready_manifest_is_ingested_under_the_reserver(db, owner, slurm):
    u, s = owner
    raw = _SPHERE.read_bytes()
    slurm.manifest, slurm.files[REPORT] = _manifest(raw), raw
    job = await _reserved(db, u, s)
    await _poll(db, job)
    assert job.status == "succeeded", job.error_summary
    rid = job.external_ref["report_ids"][0]
    assert job.resolved_cmd["report_ids"] == [rid], "포털은 JobRead 의 resolved_cmd 로 리포트를 찾는다"
    rep = await db.get(ImpactReport, rid)
    assert rep.user_id == u.id and rep.session_id == s.id, "예약자 명의"
    assert rep.kind == "sphere" and rep.external_job_key == KEY
    assert rep.shared_affiliation == "team-a", "소속은 예약 때 얼린 값"
    assert rep.eng_meta["project"] == "DEMO"
    assert rep.reservation["conditions"] == {"height": 2000, "floor": "concrete"}
    assert rep.reservation["manifest"]["sha256"] == hashlib.sha256(raw).hexdigest()
    assert rep.drop_height == 1500.0, "리포트 자신의 높이를 예약 값으로 덮지 않는다"
    assert job.output_file_ids == [rep.source_file_id]
    assert not _kst_anywhere(job)
    from app.config import settings
    assert not (settings.storage_dir / ".incoming" / f"{job.id}.part").exists(), "임시 파일이 남았다"


async def _forget_task_links(db, *keys):
    """과제 잇기 시험이 남긴 과제 · 개정을 치운다(리포트 선은 리포트를 지울 때 DB 트리거가 지운다 — 0019)."""
    from app.models import OntoRelation
    for k in keys:
        await db.execute(delete(OntoRelation).where(OntoRelation.src_key.like(f"{k}@%")))
        await db.execute(delete(OntoRelation).where(OntoRelation.dst_key.like(f"{k}@%")))
        await db.execute(delete(OntoObject).where(OntoObject.key.like(f"{k}@%")))
        await db.execute(delete(OntoObject).where(OntoObject.key == k))
    await db.commit()


@needs_sphere
@_aio
@pytest.mark.usefixtures("own_sync_lock")
async def test_the_return_links_the_task_and_keeps_it_on_the_job(db, owner, slurm, monkeypatch):
    """반입 뒤 과제 잇기(SRC-09) — 예약 인자의 과제(여기선 과제코드)가 정본 과제로 풀리면 이어지고 원장(`task_links`)에 남는다.
    11-12 부터 인제스트 때 잇기가 같은 판정으로 그 과제의 판에 먼저 잇는다 — 원장은 「이미 이어져 있다」(`already`)로 센다."""
    from app.config import settings
    from app.models import OntoRelation
    monkeypatch.setattr(settings, "ontology", "1")              # 반입 뒤 잇기는 과제·개정 기능이 켜져 있을 때만 돈다
    u, s = owner
    t = ulid.new().str
    task, code = f"PP-{t}", f"PPC-{t}"
    db.add(OntoObject(type_slug="plm_task", key=task, label=task, source="hub", properties={"task_code": code}))
    await db.commit()
    try:
        raw = _SPHERE.read_bytes()
        slurm.manifest, slurm.files[REPORT] = _manifest(raw), raw
        job = await _reserved(db, u, s, project=code)
        await _poll(db, job)
        assert job.status == "succeeded", job.error_summary
        links = job.external_ref["task_links"]
        # 인제스트 때 잇기가 먼저 이었다(11-12 결정 — 예전엔 글자 그대로의 「과제코드@판」 에 잇고 반입 뒤 잇기가 옮겨 `linked` 1 이었다)
        assert (links["scope"], links["reports"], links["linked"], links["already"]) == ("reports", 1, 0, 1), links
        assert not [w for w in job.warnings or [] if "과제 잇기" in w]
        from app.modules.jobs.schemas import external_summary   # get_job 의 external — 가린 사본(사용자 결정 12-03)
        assert external_summary(job.external_kind, job.external_ref)["task_links"] == links
        rid = job.external_ref["report_ids"][0]
        edges = (await db.execute(select(OntoRelation.dst_key).where(
            OntoRelation.relation == "measured_at", OntoRelation.src_key == rid))).scalars().all()
        assert edges == [f"{task}@dv1"], edges
        assert (await db.execute(select(OntoObject.key).where(OntoObject.key == f"{code}@dv1"))).first() is None, \
            "과제코드 글자 그대로의 헛 판을 만들었다"
    finally:
        await _forget_task_links(db, task, code)


@needs_sphere
@_aio
@pytest.mark.usefixtures("own_sync_lock")
async def test_a_broken_task_link_warns_and_the_job_still_succeeds(db, owner, slurm, monkeypatch):
    from app.config import settings
    from app.modules.ontology import services as onto
    monkeypatch.setattr(settings, "ontology", "1")

    async def boom(_db, **_kw):
        raise RuntimeError("잇기 결함")

    monkeypatch.setattr(onto, "auto_link_tasks", boom)
    u, s = owner
    project = f"PPX-{ulid.new().str}"
    try:
        raw = _SPHERE.read_bytes()
        slurm.manifest, slurm.files[REPORT] = _manifest(raw), raw
        job = await _reserved(db, u, s, project=project)
        await _poll(db, job)
        assert job.status == "succeeded", job.error_summary
        assert "잇기 결함" in job.external_ref["task_links"]["error"]
        assert any("과제 잇기를 못 했습니다" in w and "리포트는 반입됐습니다" in w for w in job.warnings), job.warnings
        assert await db.get(ImpactReport, job.external_ref["report_ids"][0]) is not None
    finally:
        await _forget_task_links(db, project)


@needs_sphere
@_aio
async def test_a_report_without_a_height_takes_the_reserved_one(db, owner, slurm):
    u, s = owner
    raw = _SPHERE.read_bytes().replace(b'"drop_height": 1500', b'"drop_heigh_": 1500')
    slurm.manifest, slurm.files[REPORT] = _manifest(raw), raw
    job = await _reserved(db, u, s)
    await _poll(db, job)
    rep = await db.get(ImpactReport, job.external_ref["report_ids"][0])
    assert rep.drop_height == 2000, "리포트에 높이가 없으면 예약 조건으로 채운다(7-5)"


@needs_sphere
@_aio
async def test_the_same_job_key_is_not_ingested_twice(db, owner, slurm):
    u, s = owner
    raw = _SPHERE.read_bytes()
    slurm.manifest, slurm.files[REPORT] = _manifest(raw), raw
    first = await _reserved(db, u, s)
    await _poll(db, first)
    calls = len(slurm.calls)
    second = await _reserved(db, u, s)
    assert second.status == "succeeded" and second.external_ref["already_ingested"] is True
    assert second.external_ref["report_ids"] == first.external_ref["report_ids"]
    assert len(slurm.calls) == calls, "이미 있는 키는 다시 받지 않는다"


@needs_sphere
@_aio
@pytest.mark.parametrize("with_package", [True, False])
async def test_a_job_closed_on_an_existing_report_records_that_reports_package_state(db, owner, slurm, with_package):
    """사용자 결정 12-03 2f — 같은 잡 키의 리포트가 이미 있어 반입하지 않고 닫는 잡은 꾸러미 단계를 타지 않는다. 예전엔 원장에
    `ontology` 칸이 없어 get_job 의 `external.ontology` 가 null 이었다. 이제 그 리포트에 실린 꾸러미의 상태를 적는다 — 실렸으면 `loaded`
    와 그 sha256, 아니면 `unknown`(이 잡은 매니페스트를 받지 않아 꾸러미가 있었는지 모른다 — 새 상태 없이 D10 ③ 의 낱말)과 그 경고."""
    from app.modules.jobs.schemas import external_summary
    u, s = owner
    raw = _SPHERE.read_bytes()
    m = _manifest(raw)
    slurm.files[REPORT] = raw
    if with_package:
        pkg = _package_for(raw)
        m["reports"][0]["ontology"] = _onto_field(pkg)
        slurm.files[ONTO] = pkg
    slurm.manifest = m
    first = await _reserved(db, u, s)
    await _poll(db, first)
    assert first.external_ref["ontology"]["state"] == ("loaded" if with_package else "no_field"), first.external_ref
    second = await _reserved(db, u, s)
    assert second.status == "succeeded" and second.external_ref["already_ingested"] is True
    onto = second.external_ref["ontology"]
    if with_package:
        assert onto == {"state": "loaded", "sha256": hashlib.sha256(pkg).hexdigest()}, onto
        assert not [w for w in second.warnings or [] if "온톨로지" in w], second.warnings
    else:
        assert onto == {"state": "unknown", "why": pr.PACKAGE_NOT_ON_EXISTING}, onto
        assert [w for w in second.warnings or [] if "실렸는지 모릅니다" in w], second.warnings
    out = external_summary(second.external_kind, second.external_ref)["ontology"]     # get_job 의 가린 꼴
    assert out["state"] == onto["state"], out


@_aio
async def test_a_missing_report_fails_with_the_manifests_own_words(db, owner, slurm):
    u, s = owner
    m = _manifest(b"x", ok=False)
    m["reports"][0].update(present=False, size=None, sha256=None,
                           reason="리포트 잡 4243 가 FAILED(1:0) 로 끝남 — HTML 없음",
                           log_tail={"output/sphere_report.slurm.err": ["Traceback", "MemoryError"]})
    slurm.manifest = m
    job = await _reserved(db, u, s)
    await _poll(db, job)
    assert job.status == "failed"
    assert "FAILED(1:0) 로 끝남" in job.error_summary and "MemoryError" in job.error_summary


@_aio
async def test_an_early_exit_fails(db, owner, slurm):
    u, s = owner
    m = _manifest(b"x", stage="early_exit", driver_rc=2, ok=False)
    m["reports"][0].update(present=False, reason="드라이버가 리포트 단계 전에 끝남(driver rc=2)")
    slurm.manifest = m
    job = await _reserved(db, u, s)
    await _poll(db, job)
    assert job.status == "failed" and "early_exit" in job.error_summary and "driver_rc=2" in job.error_summary


@_aio
@pytest.mark.parametrize("code,word", [(401, "거절"), (403, "잡 소유자의 것이 아닙니다")])
async def test_a_refused_fresh_token_or_another_owner_fails_at_once(db, owner, slurm, code, word):
    u, s = owner
    slurm.fail_with = code
    job = await _reserved(db, u, s)
    await _poll(db, job)
    assert job.status == "failed" and word in job.error_summary and not _kst_anywhere(job)
    assert job.external_ref["cluster_user"] == u.email.split("@")[0], "누구 명의로 불렀는지 남긴다"


@_aio
async def test_a_server_error_is_retried_not_failed(db, owner, slurm):
    u, s = owner
    slurm.fail_with = 500
    job = await _reserved(db, u, s)
    await _poll(db, job)
    assert job.status == "running" and job.external_ref["last_error"].startswith("http_500")


@needs_sphere
@_aio
async def test_a_download_that_does_not_match_the_manifest_fails(db, owner, slurm):
    u, s = owner
    raw = _SPHERE.read_bytes()
    slurm.manifest, slurm.files[REPORT] = _manifest(raw), raw[:-10]
    job = await _reserved(db, u, s)
    await _poll(db, job)
    assert job.status == "failed" and "매니페스트와 다릅니다" in job.error_summary
    assert (await db.get(Job, job.id)).external_ref.get("report_ids") is None


# ── 리포트 곁의 해석 온톨로지 꾸러미(매니페스트 reports[].ontology — KooSlurm b6a3d75c, 사용자 결정 10-31 (가)) ──────
ONTO = "output/sphere_report.ontology.json"
_CAE_FIX = Path(__file__).with_name("fixtures") / "cae_package_v14_min.json"


def _package_for(raw_html: bytes, *, html_sha: str | None = None) -> bytes:
    """픽스처 꾸러미(v14 런 둘)를 이 리포트 HTML 의 짝으로 — 머리 지문을 이 HTML 로, 런 키를 이 리포트의 각도로 바꾼다."""
    from app.reports import parser
    keys = [c["case_key"] for c in parser.parse_html(raw_html.decode("utf-8", "replace"), kind_hint="sphere")["cases"]]
    pkg = json.loads(_CAE_FIX.read_text(encoding="utf-8"))
    pkg["source"]["html"] = {"file": "sphere_report.html", "sha256": html_sha or hashlib.sha256(raw_html).hexdigest()}
    runs = iter(keys)
    for o in pkg["objects"]:
        if o["type"] == "cae_run":
            o["properties"]["case_key"] = next(runs)
    return json.dumps(pkg).encode()


def _onto_field(pkg: bytes, **over) -> dict:
    return {"path": ONTO, "present": True, "size": len(pkg), "sha256": hashlib.sha256(pkg).hexdigest(), **over}


@needs_sphere
@_aio
async def test_a_package_beside_the_report_is_loaded_onto_it(db, owner, slurm):
    u, s = owner
    raw = _SPHERE.read_bytes()
    pkg = _package_for(raw)
    m = _manifest(raw)
    m["reports"][0]["ontology"] = _onto_field(pkg)
    slurm.manifest, slurm.files[REPORT], slurm.files[ONTO] = m, raw, pkg
    job = await _reserved(db, u, s)
    await _poll(db, job)
    assert job.status == "succeeded", job.error_summary
    onto = job.external_ref["ontology"]
    assert onto["state"] == "loaded" and onto["rows"]["cae_part"] == 23, onto
    assert not [w for w in job.warnings or [] if "온톨로지" in w]
    rep = await db.get(ImpactReport, job.external_ref["report_ids"][0])
    assert rep.ontology["sha256"] == hashlib.sha256(pkg).hexdigest()
    n = (await db.execute(select(func.count()).select_from(OntoObject).where(OntoObject.report_id == rep.id))).scalar_one()
    assert n == 94, "캠페인 수준 행"
    assert not _kst_anywhere(job)
    from app.config import settings
    assert not (settings.storage_dir / ".incoming" / f"{rep.id}.ontology.part").exists(), "임시 파일이 남았다"


@needs_sphere
@_aio
@pytest.mark.parametrize("field,state", [(None, "no_field"),
                                         ({"path": ONTO, "present": False, "size": None, "sha256": None}, "absent")])
async def test_no_package_is_recorded_without_a_warning(db, owner, slurm, field, state):
    """칸이 없는 옛 작성기 · 이번 잡에 꾸러미가 없음 — 둘 다 정상이다(꾸러미는 덧붙이는 산출물). 원장에만 갈라 적는다."""
    u, s = owner
    raw = _SPHERE.read_bytes()
    m = _manifest(raw)
    if field is not None:
        m["reports"][0]["ontology"] = field
    slurm.manifest, slurm.files[REPORT] = m, raw
    job = await _reserved(db, u, s)
    await _poll(db, job)
    assert job.status == "succeeded" and job.external_ref["ontology"] == {"state": state}
    assert not [w for w in job.warnings or [] if "온톨로지" in w]
    assert not [c for c in slurm.calls if c[1] == ONTO], "없는 꾸러미를 받으러 갔다"


@needs_sphere
@_aio
@pytest.mark.parametrize("case,word", [("download", "매니페스트와 다릅니다"), ("pairing", "이 리포트의 꾸러미가 아닙니다"),
                                       ("outside", "결과 폴더 밖")])
async def test_a_package_that_does_not_load_warns_and_keeps_the_report(db, owner, slurm, case, word):
    """꾸러미가 깨져도 리포트 반입 · 잡 성공은 그대로다 — 경고로만 남긴다."""
    u, s = owner
    raw = _SPHERE.read_bytes()
    pkg = _package_for(raw, html_sha="f" * 64 if case == "pairing" else None)
    m = _manifest(raw)
    m["reports"][0]["ontology"] = _onto_field(pkg, **({"path": "/data/x.ontology.json"} if case == "outside" else {}))
    slurm.manifest, slurm.files[REPORT], slurm.files[ONTO] = m, raw, pkg[:-5] if case == "download" else pkg
    job = await _reserved(db, u, s)
    await _poll(db, job)
    assert job.status == "succeeded", job.error_summary
    onto = job.external_ref["ontology"]
    assert onto["state"] == "failed" and word in onto["why"], onto
    assert any("해석 온톨로지 꾸러미를 싣지 못했습니다" in w and word in w for w in job.warnings)
    rep = await db.get(ImpactReport, job.external_ref["report_ids"][0])
    assert rep is not None and rep.ontology is None, "리포트는 남고 꾸러미만 빠진다"
    n = (await db.execute(select(func.count()).select_from(OntoObject).where(OntoObject.report_id == rep.id))).scalar_one()
    assert n == 0


@_aio
async def test_past_the_deadline_it_fails(db, owner, slurm):
    u, s = owner
    job = await _reserved(db, u, s)
    await _poll(db, job, minutes=60 * 24 * 8)
    assert job.status == "failed" and "기한(7일)" in job.error_summary


@_aio
async def test_a_job_that_ended_without_a_manifest_is_closed_after_a_grace(db, owner, slurm):
    """드라이버가 EXIT trap 전에 죽으면 매니페스트가 영영 안 온다(KooSlurm 10-28) — 7일을 기다리지 않는다.
    NFS 가 늦게 보여 줄 수 있으므로 처음 보고 2분은 기다린다."""
    u, s = owner
    slurm.info = {"state": "TIMEOUT", "exitCode": "0:15"}
    job = await _reserved(db, u, s)
    await _poll(db, job, minutes=1)
    await _poll(db, job, minutes=2)
    assert job.status == "running", "처음 본 지 2분 전에는 닫지 않는다"
    await _poll(db, job, minutes=4)
    assert job.status == "failed" and "TIMEOUT" in job.error_summary and "후처리 잡(C" in job.error_summary


@_aio
async def test_a_running_postprocess_job_keeps_the_wait(db, owner, slurm):
    """C 가 돌면 매니페스트는 .prev 로 옮겨져 있다 — 원 잡이 끝나 있어도 기다린다."""
    u, s = owner
    slurm.info, slurm.prev = {"state": "COMPLETED", "exitCode": "0:0"}, True
    job = await _reserved(db, u, s)
    for m in (1, 5, 30):
        await _poll(db, job, minutes=m)
    assert job.status == "running" and job.external_ref["postprocess_running"] is True


@_aio
async def test_a_job_the_cluster_does_not_know_fails_after_three_looks(db, owner, slurm):
    u, s = owner
    slurm.info = None
    job = await _reserved(db, u, s)
    await _poll(db, job, minutes=1)
    await _poll(db, job, minutes=2)
    assert job.status == "running", "sacct 가 5초 상한에 걸려도 404 다 — 한두 번으로 단정하지 않는다"
    await _poll(db, job, minutes=3)
    assert job.status == "failed" and "이 잡을 모릅니다" in job.error_summary


@_aio
async def test_the_diagnostics_bundle_hides_a_kst_token(db, owner, slurm):
    u, s = owner
    job = await _reserved(db, u, s)
    job.error_summary = "누군가 붙여 넣은 kst_pasted_ABCDEFGH12345678"
    await db.commit()
    blob = json.dumps(diagnostics.build(job, inputs=[], outputs=[], deck_lines=False), ensure_ascii=False)
    assert "kst_pasted" not in blob


# ── 라우트 ──────────────────────────────────────────────────────────────────
@pytest.fixture
async def api(db):
    from httpx import ASGITransport

    from app.config import settings
    from app.main import create_app
    settings.ratelimit_enabled = False
    async with httpx.AsyncClient(transport=ASGITransport(app=create_app()), base_url="http://test") as c:
        yield c


async def _login(api, u) -> dict:
    tok = (await api.post("/api/v1/auth/login", json={"email": u.email, "password": "pw123456"})
           ).json()["data"]["access_token"]
    return {"Authorization": f"Bearer {tok}"}


async def _hold_session(db, u, s) -> None:
    """같은 세션에 running 로컬 잡을 둔다 — 떠 있는 워커가 이 세션의 queued 잡을 집지 않는다(`_claim_one`)."""
    db.add(Job(id=ulid.new().str, session_id=s.id, user_id=u.id, operation="info",
               args={"input": "x.k"}, status="running"))
    await db.commit()


@_aio
async def test_the_route_freezes_the_affiliation_and_takes_no_token(db, owner, api):
    u, s = owner
    await _hold_session(db, u, s)
    h = await _login(api, u)
    r = await api.post(f"/api/v1/sessions/{s.id}/jobs", headers=h,
                       json={"operation": "postprocess", "args": _args(job_key="stcx:0")})
    assert r.status_code == 201, r.text
    job = await db.get(Job, r.json()["data"]["id"])
    await db.refresh(job)
    assert job.external_ref == {"affiliation": ""}, "게이트웨이 증명이 없으면 소속은 빈 값(소유자만 읽는다)"


@_aio
async def test_a_token_argument_is_refused_without_echoing_it(db, owner, api):
    """토큰을 인자로 나르면 포털 절차 원장 · 챗 문맥에 남는다 — 받지 않는다. 거절 문구도 값을 되풀이하지 않는다."""
    u, s = owner
    h = await _login(api, u)
    r = await api.post(f"/api/v1/sessions/{s.id}/jobs", headers=h,
                       json={"operation": "postprocess", "args": _args(kst_token="kst_should_not_be_echoed_1234")})
    assert r.status_code == 422 and "kst_token" in r.text
    assert "kst_should_not_be_echoed" not in r.text, "거절 문구가 토큰을 되풀이했다"


@_aio
async def test_a_null_optional_field_is_taken_as_absent(db, owner, api):
    """비운 선택 칸을 null 로 보내는 손님(MCP 를 바로 부르는 Claude 등) — 없는 칸과 같게 받고, 잡 인자에 남기지 않는다.
    포털 절차 엔진은 칸째 뺀다(W-102)."""
    u, s = owner
    await _hold_session(db, u, s)
    h = await _login(api, u)
    nulls = {"project": None, "dev_rev": None, "variation": None, "doe": None, "height": None}
    r = await api.post(f"/api/v1/sessions/{s.id}/jobs", headers=h,
                       json={"operation": "postprocess", "args": _args(job_key="stcx:0", **nulls)})
    assert r.status_code == 201, r.text
    job = await db.get(Job, r.json()["data"]["id"])
    await db.refresh(job)
    assert not set(nulls) & set(job.args), job.args
    assert job.args["job_key"] == "stcx:0" and job.args["floor"] == "concrete"


@_aio
async def test_a_null_required_field_is_still_refused(db, owner, api):
    u, s = owner
    h = await _login(api, u)
    r = await api.post(f"/api/v1/sessions/{s.id}/jobs", headers=h,
                       json={"operation": "postprocess", "args": _args(job_key=None)})
    assert r.status_code == 422 and "job_key" in r.text, r.text


@_aio
@pytest.mark.parametrize("dev_rev", ["pv", "DV1", "dv1 ", "dv1\n", "dv4", "pre1"])
async def test_a_dev_rev_the_ingest_would_refuse_is_refused_at_reservation(db, owner, api, dev_rev):
    """반입(build_eng_meta → parse_stage)이 거절할 값을 예약이 받으면 클러스터 잡이 끝난 며칠 뒤에야 「stage 형식 오류」로
    실패한다(포탈 반대 검토 10-29). 예약 때 같은 규칙으로 막는다."""
    u, s = owner
    await _hold_session(db, u, s)   # 막는 자리가 사라져 받아 버려도 떠 있는 워커가 집지 않게
    h = await _login(api, u)
    r = await api.post(f"/api/v1/sessions/{s.id}/jobs", headers=h,
                       json={"operation": "postprocess", "args": _args(dev_rev=dev_rev)})
    assert r.status_code == 422 and "stage 형식 오류" in r.text, r.text


@_aio
@pytest.mark.parametrize("dev_rev", ["pvr", "pre", ""])
async def test_a_dev_rev_the_ingest_takes_is_taken(db, owner, api, dev_rev):
    """빈 값은 반입처럼 없는 칸으로 지나간다."""
    u, s = owner
    await _hold_session(db, u, s)
    h = await _login(api, u)
    r = await api.post(f"/api/v1/sessions/{s.id}/jobs", headers=h,
                       json={"operation": "postprocess", "args": _args(job_key="stcx:0", dev_rev=dev_rev)})
    assert r.status_code == 201, r.text


@_aio
async def test_a_reservation_can_be_canceled_and_drops_its_token(db, owner, api, slurm):
    u, s = owner
    job = await _reserved(db, u, s)
    h = await _login(api, u)
    r = await api.post(f"/api/v1/jobs/{job.id}/cancel", headers=h)
    assert r.status_code == 200, r.text
    await db.refresh(job)
    assert job.status == "canceled"


@_aio
async def test_a_cancel_that_loses_to_the_import_leaves_the_result(db, owner, api, slurm):
    """취소가 잡을 읽은 뒤 반입이 끝났다 — 끝난 잡을 canceled 로 덮지 않고 409 로 말한다."""
    u, s = owner
    job = await _reserved(db, u, s)
    h = await _login(api, u)
    real = pr.cancel

    async def late(dbx, job_id):
        async with SessionLocal() as other:                       # 스캔이 같은 순간에 끝냈다
            await other.execute(update(Job).where(Job.id == job_id).values(status="succeeded", progress=100))
            await other.commit()
        return await real(dbx, job_id)
    with pytest.MonkeyPatch.context() as m:
        m.setattr(pr, "cancel", late)
        r = await api.post(f"/api/v1/jobs/{job.id}/cancel", headers=h)
    assert r.status_code == 409 and "succeeded" in r.text, r.text
    await db.refresh(job)
    assert job.status == "succeeded"


@_aio
async def test_a_reservation_canceled_while_the_report_comes_down_is_not_imported(db, owner, slurm, monkeypatch):
    """내려받는 사이(큰 리포트면 몇 분) 취소했다 — 예전에는 그대로 반입해 「취소됨」 이라 답한 잡이 다른 결과로 끝났다."""
    u, s = owner
    raw = b"<html>not a report</html>"                            # 반입까지 가면 failed 가 된다
    slurm.manifest, slurm.files[REPORT] = _manifest(raw), raw
    job = await _reserved(db, u, s)
    real = KooSlurmClient.download

    async def canceled_meanwhile(self, *a, **kw):
        async with SessionLocal() as other:
            assert await pr.cancel(other, job.id) is True
        return await real(self, *a, **kw)
    monkeypatch.setattr(KooSlurmClient, "download", canceled_meanwhile)
    await _poll(db, job)
    await db.refresh(job)
    assert (job.status, job.error_summary) == ("canceled", None)

    asked = len(slurm.calls)                                      # 앞 잡을 보는 사이 취소된 잡은 묻지도 않는다
    async with SessionLocal() as scan:
        await pr._poll_jobs(scan, [job.id], FAR)
    assert len(slurm.calls) == asked


# ── 스캔이 잡 하나의 되감기 · 다리 실패에 멈추지 않는다(검토 11-11 P8) ──────────────────────────────────────

@_aio
async def test_one_job_rolling_back_does_not_stop_the_scan(db, owner, slurm, monkeypatch):
    """앞 잡이 세션을 되감고 깨져도(스캔이 읽은 객체가 모두 만료돼도) 같은 스캔이 다음 잡을 본다 — 잡은 id 로 그때그때 다시 읽는다.
    가짜 poll_one 은 이 시험의 잡만 건드린다 — 전체 스캔이라도 떠 있는 dev 의 진짜 예약은 바뀌지 않는다(slurm 은 구성 칸만 채운다)."""
    u, s = owner
    j1, j2 = await _reserved(db, u, s), await _reserved(db, u, s)
    mine, seen = {j1.id, j2.id}, []

    async def fake(dbx, job, now):
        if job.id not in mine:
            return
        seen.append(job.id)
        if len(seen) == 1:
            await dbx.rollback()              # 앞 잡이 세션을 되감는다 — 스캔이 쥔 잡 객체가 모두 만료된다
            raise RuntimeError("잡 하나가 깨졌다(시험)")
        job.progress = 77
    monkeypatch.setattr(pr, "poll_one", fake)
    await pr.poll_due(now=FAR + timedelta(minutes=1))
    assert sorted(seen) == sorted(mine), "앞 잡이 깨진 뒤 다음 잡을 못 봤다"
    first, second = (await db.get(Job, seen[0])), (await db.get(Job, seen[1]))
    await db.refresh(first)
    await db.refresh(second)
    assert first.status == "failed" and "잡 하나가 깨졌다" in (first.error_summary or ""), first.error_summary
    assert (second.status, second.progress) == ("running", 77)


@_aio
async def test_a_crashed_poll_closes_the_job_with_the_short_error(db, owner, slurm, own_key, monkeypatch):
    """스캔이 잡 하나를 보다 DB 쪽에서 깨지면 그 잡을 실패로 닫되 `error_summary` 는 짧은 꼴(「클래스: 한 줄」)이다 — SQL 문 ·
    `[parameters` 줄 · 배경 링크는 잡에 싣지 않는다(드라이버 오류는 코드 · 뜻만 — 드라이버가 한 줄에 적은 글도 싣지 않는다, 사용자 결정 D10 ⑤.
    재검토 11-12 — 예전엔 SQLAlchemy 오류 전문). 전문은 서버 로그에."""
    from sqlalchemy import text as sql
    u, s = owner
    job = await _reserved(db, u, s)

    async def crash(dbx, j, now):
        await dbx.execute(sql("select 1/0 as rr_scan_probe"))
    monkeypatch.setattr(pr, "poll_one", crash)
    j = await _scan_one(db, job)
    assert j.status == "failed", j.status
    assert j.error_summary == "worker exception: DBAPIError: DivisionByZeroError (SQLSTATE 22012)", j.error_summary
    assert "[SQL" not in j.error_summary and "rr_scan_probe" not in j.error_summary, j.error_summary


@_aio
@needs_sphere
async def test_a_bridge_failure_while_attaching_does_not_stop_the_scan(db, owner, slurm, own_key, monkeypatch):
    """7-1 반입이 꾸러미를 붙이다 코어 다리가 깨져도 반입 · 잡 성공은 그대로이고 같은 스캔의 다음 잡이 돈다. 스캔 고리(`_poll_jobs`)를
    이 시험의 잡 id 로만 부른다 — 전체 스캔(`poll_due`)은 떠 있는 dev 의 진짜 예약까지 가짜 KooSlurm 으로 볼 수 있다."""
    from app.database import SessionLocal
    from app.modules.reports import bridges as br
    u, s = owner
    raw = _SPHERE.read_bytes()
    pkg = _package_for(raw)
    m = _manifest(raw)
    m["reports"][0]["ontology"] = _onto_field(pkg)
    slurm.manifest, slurm.files[REPORT], slurm.files[ONTO] = m, raw, pkg
    j1, j2 = await _reserved(db, u, s), await _reserved(db, u, s)

    async def boom(*a, **kw):
        raise RuntimeError("다리 계획이 깨졌다(시험)")
    monkeypatch.setattr(br, "plan", boom)
    async with SessionLocal() as scan:
        await pr._poll_jobs(scan, [j1.id, j2.id], FAR + timedelta(minutes=1))
    states = []
    for jid in (j1.id, j2.id):
        j = await db.get(Job, jid)
        await db.refresh(j)
        states.append((j.status, (j.external_ref or {}).get("ontology")))
    assert [st for st, _ in states] == ["succeeded", "succeeded"], states
    loaded = [o for _, o in states if o and o.get("state") == "loaded" and "rows" in o]
    assert len(loaded) == 1, states          # 둘째 잡은 같은 키 — 먼저 반입한 리포트를 알린다(7-2)
    assert loaded[0]["bridges"] == {"error": "RuntimeError: 다리 계획이 깨졌다(시험)"} and loaded[0]["rows"]["cae_part"] == 23
    # 둘째 잡은 꾸러미 단계를 타지 않고 그 리포트에 실린 꾸러미의 상태를 적는다(사용자 결정 12-03 2f)
    assert [o for _, o in states if o is not loaded[0]] == [{"state": "loaded", "sha256": hashlib.sha256(pkg).hexdigest()}], states
    j = await db.get(Job, next(jid for jid, (_, o) in zip((j1.id, j2.id), states) if o is loaded[0]))
    assert any("코어 다리를 못 지었습니다" in w and "다리 계획이 깨졌다" in w for w in j.warnings or []), j.warnings


# ── 꾸러미 쓰기가 깨져도 원장에 남는다(검토 2차 11-11 항목 2) ─────────────────────────────────────────────

@pytest.fixture()
def own_key(monkeypatch):
    """이 시험만의 잡 키(stcx:<무작위>) — 같은 DB 에서 다른 시험이 고정 키(stcx:4242)로 돌아도 겹치지 않는다(하네스는 SID · KEY 를
    부를 때마다 모듈에서 읽는다)."""
    import random
    sid = str(random.randint(10**8, 10**9 - 1))
    monkeypatch.setitem(globals(), "SID", sid)
    monkeypatch.setitem(globals(), "KEY", f"stcx:{sid}")
    return sid


async def _scan_one(db, job) -> Job:
    """스캔 고리(`_poll_jobs`)를 따로 연 세션으로 이 잡 하나만 — 실패 갈래가 세션을 되감아도 시험 세션의 객체(사용자 · 세션)는 그대로다
    (전체 스캔 `poll_due` 는 떠 있는 dev 의 진짜 예약까지 볼 수 있다)."""
    from app.database import SessionLocal
    async with SessionLocal() as scan:
        await pr._poll_jobs(scan, [job.id], FAR + timedelta(minutes=1))
    j = await db.get(Job, job.id)
    await db.refresh(j)
    return j


@_aio
@needs_sphere
async def test_a_package_write_failure_is_recorded_and_leaves_no_file(db, owner, slurm, own_key, monkeypatch):
    """꾸러미가 검사를 지났는데 본 쓰기가 DB 에서 깨지면(선 둘 → 유일 제약) — 잡은 성공 그대로, 원장에 짧은 까닭 · 경고, 꾸러미 파일은 없다."""
    from app.reports import onto_package as op
    u, s = owner
    raw = _SPHERE.read_bytes()
    pkg = _package_for(raw)
    m = _manifest(raw)
    m["reports"][0]["ontology"] = _onto_field(pkg)
    slurm.manifest, slurm.files[REPORT], slurm.files[ONTO] = m, raw, pkg
    orig = op.check

    def dup(*a, **k):
        got = orig(*a, **k)
        got["edges"] = got["edges"] + got["edges"][:1]
        return got
    monkeypatch.setattr(op, "check", dup)
    job = await _scan_one(db, await _reserved(db, u, s))
    assert job.status == "succeeded", job.error_summary
    onto = job.external_ref["ontology"]
    assert onto["state"] == "failed" and "UniqueViolationError" in onto["why"], onto
    assert "[SQL" not in onto["why"] and len(onto["why"]) <= 400, onto["why"]
    assert any("해석 온톨로지 꾸러미를 싣지 못했습니다" in w for w in job.warnings)
    rid = job.external_ref["report_ids"][0]
    assert (await db.execute(select(ImpactReport.ontology).where(ImpactReport.id == rid))).scalar_one() is None
    left = (await db.execute(select(SessionFile.filename).where(SessionFile.session_id == s.id,
                                                                 SessionFile.filename.like("ontology/%")))).scalars().all()
    assert left == [], left


# ── 꾸러미 단계가 어디서 깨져도 원장 · 경고에 남는다(검토 2차 11-11 항목 6) ───────────────────────────────────

async def _kill_connection(dbx) -> None:
    """이 세션이 쥔 DB 연결을 서버 쪽에서 끊는다(pg_terminate_backend — 자기 연결만)."""
    import asyncio

    import asyncpg
    from sqlalchemy import text

    from app.config import settings
    pid = (await dbx.execute(text("select pg_backend_pid()"))).scalar_one()
    c = await asyncpg.connect(settings.database_url.replace("postgresql+asyncpg://", "postgresql://"))
    try:
        await c.fetchval("select pg_terminate_backend($1)", pid)
    finally:
        await c.close()
    await asyncio.sleep(0.2)


@_aio
@needs_sphere
async def test_a_lost_connection_at_the_package_commit_is_recorded_and_warned(db, owner, slurm, own_key, monkeypatch):
    """꾸러미의 본 커밋에서 연결이 끊겨도 잡 원장(`external_ref.ontology`)에 실패와 짧은 까닭이 남고 경고가 오른다 — 예전에는 다리 커밋이
    깨진 트랜잭션을 둔 채 돌아와 원장을 적는 문장이 깨졌고, 스캔이 되감아 원장도 경고도 없이 빠졌다."""
    from app.modules.reports import bridges as br
    u, s = owner
    raw = _SPHERE.read_bytes()
    pkg = _package_for(raw)
    m = _manifest(raw)
    m["reports"][0]["ontology"] = _onto_field(pkg)
    slurm.manifest, slurm.files[REPORT], slurm.files[ONTO] = m, raw, pkg
    real = br.rebuild_quietly

    async def then_lose(dbx, report):
        got = await real(dbx, report)
        await _kill_connection(dbx)
        return got
    monkeypatch.setattr(br, "rebuild_quietly", then_lose)
    j = await _scan_one(db, await _reserved(db, u, s))
    assert j.status == "succeeded", j.error_summary
    onto = (j.external_ref or {}).get("ontology")
    assert onto and onto["state"] == "failed" and "[SQL" not in onto["why"], onto
    assert any("해석 온톨로지 꾸러미를 싣지 못했습니다" in w for w in j.warnings or []), j.warnings
    rid = j.external_ref["report_ids"][0]
    assert (await db.execute(select(ImpactReport.ontology).where(ImpactReport.id == rid))).scalar_one() is None


@_aio
@needs_sphere
async def test_a_crash_in_the_package_step_is_recorded_and_warned(db, owner, slurm, own_key, monkeypatch):
    """꾸러미 단계 자체가 예외를 내도(받기 · 읽기 등) 잡은 성공 그대로이고 원장에 실패 · 경고가 남는다."""
    u, s = owner
    raw = _SPHERE.read_bytes()
    pkg = _package_for(raw)
    m = _manifest(raw)
    m["reports"][0]["ontology"] = _onto_field(pkg)
    slurm.manifest, slurm.files[REPORT], slurm.files[ONTO] = m, raw, pkg

    async def crash(*a, **kw):
        raise RuntimeError("꾸러미 단계가 깨졌습니다(시험)")
    monkeypatch.setattr(pr, "_attach_package", crash)
    j = await _scan_one(db, await _reserved(db, u, s))
    assert j.status == "succeeded", j.error_summary
    assert j.external_ref["ontology"] == {"state": "failed", "why": "꾸러미 단계가 깨졌습니다 — RuntimeError: 꾸러미 단계가 깨졌습니다(시험)"}
    assert any("해석 온톨로지 꾸러미를 싣지 못했습니다" in w for w in j.warnings or []), j.warnings


@_aio
@needs_sphere
@pytest.mark.parametrize("unknown", [True, False])
async def test_a_package_that_may_have_landed_is_recorded_as_unknown_not_failed(db, owner, slurm, own_key, monkeypatch, unknown):
    """싣는 커밋이 깨졌고 다시 읽지도 못해 실렸는지 모르면(`OntoAttachError.unknown`) 원장 상태는 다섯째 `unknown` 이다 — 까닭 글은
    그대로(「꾸러미를 싣다 깨졌다 — … 실렸는지 모른다 …」)이고 경고도 「실렸는지 모른다」 로 오른다(사용자 결정 D10 ③ — 예전엔 failed 라
    「안 실렸다」 로 읽혔다). 되감겨 안 실린 것이 분명하면 그대로 failed 다. 잡은 어느 쪽이든 성공이다."""
    u, s = owner
    raw = _SPHERE.read_bytes()
    pkg = _package_for(raw)
    m = _manifest(raw)
    m["reports"][0]["ontology"] = _onto_field(pkg)
    slurm.manifest, slurm.files[REPORT], slurm.files[ONTO] = m, raw, pkg

    async def lost(*a, **kw):
        raise pr.report_svc.OntoAttachError("ConnectionDoesNotExistError: connection was closed", unknown=unknown)
    monkeypatch.setattr(pr.report_svc, "attach_ontology", lost)
    j = await _scan_one(db, await _reserved(db, u, s))
    assert j.status == "succeeded", j.error_summary
    onto = j.external_ref["ontology"]
    assert onto["state"] == ("unknown" if unknown else "failed"), onto
    head = "꾸러미를 싣다 깨졌습니다 — OntoAttachError: " + ("실렸는지 모릅니다(굳히다 깨졌고 다시 읽지 못했습니다) — " if unknown else "")
    assert onto["why"].startswith(head + "ConnectionDoesNotExistError"), onto["why"]
    if unknown:
        assert any(w.startswith("해석 온톨로지 꾸러미가 실렸는지 모릅니다 — ") for w in j.warnings or []), j.warnings
        assert not any("싣지 못했습니다" in w for w in j.warnings or []), j.warnings
    else:
        assert any(w.startswith("해석 온톨로지 꾸러미를 싣지 못했습니다 — ") for w in j.warnings or []), j.warnings
    from app.modules.jobs.schemas import external_summary
    assert external_summary(j.external_kind, j.external_ref)["ontology"]["state"] == onto["state"], "잡 응답의 external.ontology.state"


@_aio
async def test_the_kooslurm_client_says_a_failure_in_one_line_without_a_local_path(tmp_path):
    """KooSlurm 이 돌려준 오류 본문(HTML 오류 쪽 같은 여러 줄)과 로컬 쓰기 실패가 원장 · 잡 경고에 실리는 detail 은 한 줄이고, 쓰기
    실패에는 저장 자리의 절대 경로가 없다(짧은 꼴 — 7-1 원장 · 잡 경고는 리포트 주인이 읽는다. 재검토 11-15 A · 검토 3차 P2)."""
    def handler(req):
        if "boom" in str(req.url):
            return httpx.Response(502, text="<html>\n<h1>Bad Gateway</h1>\n</html>")
        return httpx.Response(200, content=b"x" * 10)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as hc:
        c = KooSlurmClient("http://kooslurm.test/", "kst_x", client=hc)
        gone = tmp_path / "없는 폴더" / "x.part"
        got = await c.download("1", "out/a.html", gone, max_bytes=100)
        assert got["error"] == "write_failed" and str(tmp_path) not in got["detail"], got
        assert got["detail"] == "FileNotFoundError: [Errno 2] No such file or directory", got
        bad = await c.download("boom", "out/a.html", tmp_path / "y.part", max_bytes=100)
        assert bad["error"] == "http_502" and bad["detail"].isprintable() and "Bad Gateway" in bad["detail"], bad


@_aio
async def test_a_package_path_outside_the_result_folder_is_said_in_one_line():
    entry = {"ontology": {"present": True, "path": "/abs\n" + "p" * 3000, "size": 1, "sha256": "a"}}
    got = await pr._attach_package(None, None, "1", "r", entry, 10)
    assert got["state"] == "failed" and got["why"].isprintable() and len(got["why"]) <= 1000, got


async def _scan_until_cut(db, job) -> Job:
    """스캔이 도중에 취소돼도(재기동 — `CancelledError` 는 스캔의 except 를 지난다) 굳은 것만 남는다 — 남은 잡 행을 새로 읽는다."""
    import asyncio

    from app.database import SessionLocal
    with pytest.raises(asyncio.CancelledError):
        async with SessionLocal() as scan:
            await pr._poll_jobs(scan, [job.id], FAR + timedelta(minutes=1))
    j = await db.get(Job, job.id)
    await db.refresh(j)
    return j


def _unsure(j: Job) -> None:
    onto = (j.external_ref or {}).get("ontology")
    assert onto and onto["state"] == "unknown" and "꾸러미 단계가 끝나지 않았습니다" in onto["why"], onto
    assert any(w.startswith("해석 온톨로지 꾸러미가 실렸는지 모릅니다 — 꾸러미 단계가 끝나지 않았습니다") for w in j.warnings or []), j.warnings


@_aio
@needs_sphere
@pytest.mark.parametrize("cut", ["in_package_stage", "after_report_commit", "marker_commit_lost"])
async def test_a_job_cut_after_the_report_still_says_the_package_may_not_have_loaded(db, owner, slurm, own_key, monkeypatch, cut):
    """7-1 잡이 리포트를 반입한 뒤 끊겨도 원장에 `external_ref.ontology` 와 경고가 남는다(검토 3차 11-14 SRC-08 결함 2a · 2b · 2c ·
    2d). 반입 · 잡 성공 · 꾸러미 칸의 첫 상태(꾸러미가 있으면 「실렸는지 모른다」 — `unknown`, 사용자 결정 D10 ③)를 한 커밋으로 굳히고, 꾸러미
    단계가 끝나면 그 칸과 경고를 바꾼다. 예전엔 반입 커밋 뒤 · 잡 성공 커밋 앞에서 끊기면 잡이 running 으로 남아 다음 스캔이 꾸러미 없이
    `already_ingested` 로 닫았고(2b), 꾸러미 단계에서 취소되거나(2a) 원장을 적는 커밋을 잃으면(2c · 2d) 잡은 성공인데 칸도 경고도 없었다."""
    import asyncio
    u, s = owner
    raw = _SPHERE.read_bytes()
    pkg = _package_for(raw)
    m = _manifest(raw)
    m["reports"][0]["ontology"] = _onto_field(pkg)
    slurm.manifest, slurm.files[REPORT], slurm.files[ONTO] = m, raw, pkg
    job = await _reserved(db, u, s)
    if cut == "in_package_stage":
        async def cancelled(*a, **kw):
            raise asyncio.CancelledError
        monkeypatch.setattr(pr, "_attach_package", cancelled)
        j = await _scan_until_cut(db, job)
    elif cut == "after_report_commit":
        real_ingest = pr.report_svc.ingest_report

        async def ingest_then_cut(*a, **kw):
            await real_ingest(*a, **kw)
            raise asyncio.CancelledError
        monkeypatch.setattr(pr.report_svc, "ingest_report", ingest_then_cut)
        j = await _scan_until_cut(db, job)
    else:
        real_attach = pr._attach_package

        async def attach_then_lose(dbx, *a, **kw):
            got = await real_attach(dbx, *a, **kw)
            await _kill_connection(dbx)
            return got
        monkeypatch.setattr(pr, "_attach_package", attach_then_lose)
        j = await _scan_one(db, job)
    assert j.status == "succeeded", (j.status, j.error_summary)
    assert j.external_ref.get("report_ids") and not j.external_ref.get("already_ingested"), j.external_ref
    _unsure(j)


@_aio
@needs_sphere
async def test_a_refusal_that_names_an_unprintable_key_is_still_recorded(db, owner, slurm, own_key):
    """거절 까닭에 꾸러미의 key 가 실려도 원장에 남는다 — 겹친 관계의 key 에 NUL 이 있으면 예전에는 까닭이 그 글자를 날것으로 실어 원장(JSONB)
    쓰기가 깨졌고, 잡은 표지도 경고도 없이 성공으로 끝났다(검토 3차 11-14 결함 2e). 2만 자 key 도 까닭을 부풀리지 않는다(6b)."""
    from app.reports import onto_package as op
    u, s = owner
    raw = _SPHERE.read_bytes()
    doc = json.loads(_package_for(raw))
    part = next(o for o in doc["objects"] if o["type"] == "cae_part")
    side = next(r for r in doc["relations"] if r["relation"] == "contact_side")
    odd = "part/\x00줄\n바꿈/" + "k" * 20000
    doc["objects"].append({**part, "key": odd})
    doc["relations"] += [{**side, "dst": ["cae_part", odd]}, {**side, "dst": ["cae_part", odd]}]
    pkg = json.dumps(doc).encode()
    m = _manifest(raw)
    m["reports"][0]["ontology"] = _onto_field(pkg)
    slurm.manifest, slurm.files[REPORT], slurm.files[ONTO] = m, raw, pkg
    j = await _scan_one(db, await _reserved(db, u, s))
    assert j.status == "succeeded", j.error_summary
    onto = (j.external_ref or {}).get("ontology")
    assert onto and onto["state"] == "failed" and "duplicate_relation" in onto["why"], onto
    assert onto["why"].isprintable() and len(onto["why"]) <= op.WHY_LIMIT + 40, (len(onto["why"]), onto["why"][:300])
    assert any("해석 온톨로지 꾸러미를 싣지 못했습니다" in w and "duplicate_relation" in w for w in j.warnings or []), j.warnings
    rid = j.external_ref["report_ids"][0]
    assert (await db.execute(select(ImpactReport.ontology).where(ImpactReport.id == rid))).scalar_one() is None


@_aio
async def test_the_project_is_resolved_to_a_hub_task_or_refused(db, owner, api):
    """과제 이름(project)은 판 확정과 같은 규칙(R-09)으로 푼다 — 과제코드를 적으면 과제명으로 싣고, 못 풀면 422 와 후보
    (사용자 결정 12-03 B14 「R-09 와 같게」). 허브 거울이 빈 박스는 글자 그대로다 — 위의 시험들이 `DEMO` 로 잰다."""
    import uuid

    from app.database import SessionLocal
    from app.models import OntoObject, OntoRelation
    from app.modules.ontology import services as onto
    from app.runner import sp_core

    u, s = owner
    await _hold_session(db, u, s)
    h = await _login(api, u)
    t = uuid.uuid4().hex[:12]
    name, code = f"과제-{t}", f"TC{t}"
    await sp_core.save_rows(db, onto.TYPE_TASK, [{"key": name, "label": f"과제 {name}", "status": "active",
                                                  "updated_at": "T1", "properties": {"task_code": code}}])
    await db.commit()
    try:
        r = await api.post(f"/api/v1/sessions/{s.id}/jobs", headers=h,
                           json={"operation": "postprocess", "args": _args(job_key="stcx:0", project=f" {code} ")})
        assert r.status_code == 201, r.text
        job = await db.get(Job, r.json()["data"]["id"])
        await db.refresh(job)
        assert job.args["project"] == name, job.args
        r = await api.post(f"/api/v1/sessions/{s.id}/jobs", headers=h,
                           json={"operation": "postprocess", "args": _args(job_key="stcx:0", project=name.upper() + "x")})
        assert r.status_code == 422 and "task_unresolved" in r.text, r.text
    finally:
        async with SessionLocal() as d2:
            await d2.execute(delete(OntoRelation).where(OntoRelation.src_key.like(f"{name}@%")))
            await d2.execute(delete(OntoRelation).where(OntoRelation.dst_key.like(f"{name}@%")))
            await d2.execute(delete(OntoObject).where(OntoObject.key == name))
            await d2.commit()


# ── 런마다 쓴 SIF(D20 — 런별 provenance.json) ─────────────────────────────────────────────────
# 픽스처는 pyKooCAE RunProvenance(`build_provenance` · `finish_provenance` · `write_provenance`)를 scratch 에서 가짜 SIF · 덱으로
# 돌려 얻은 실물이다 — 경로 · 노드 이름만 바꿨다. SIF 경로는 일부러 `/home/kim/…`(사용자 홈)이다 — 싣지 않는지 본다.
_PROV = json.loads((Path(__file__).parent / "fixtures" / "kcr_provenance_run.json").read_text(encoding="utf-8"))
KMM_SHA, LSD_SHA, POST_SHA = (_PROV["sif"][r]["sha256"] for r in ("kmm", "lsdyna", "post"))
KMM2_SHA = "e" * 64


@functools.lru_cache(maxsize=1)
def _sample_folders() -> list[str]:
    """sphere 샘플 리포트의 런 폴더(케이스 키 — 리포트의 `results[].folder`)."""
    from app.reports import parser
    return sorted({c["case_key"] for c in parser.parse_html(_SPHERE.read_text(encoding="utf-8"))["cases"]})


def _prov(**sif) -> bytes:
    d = copy.deepcopy(_PROV)
    for role, over in sif.items():
        d["sif"][role] = None if over is None else {**d["sif"][role], **over}
    return json.dumps(d).encode()


def _prov_at(folder: str) -> str:
    return f"output/{folder}/provenance.json"


async def _ingest_with(db, u, s, slurm, files: dict[str, bytes]) -> Job:
    raw = _SPHERE.read_bytes()
    slurm.manifest, slurm.files[REPORT] = _manifest(raw), raw
    slurm.files.update(files)
    job = await _reserved(db, u, s)
    await _poll(db, job)
    assert job.status == "succeeded", job.error_summary
    return job


async def _report_of(db, job) -> ImpactReport:
    rep = await db.get(ImpactReport, job.external_ref["report_ids"][0])
    await db.refresh(rep)
    return rep


def _no_home(*objs) -> bool:
    blob = json.dumps(objs, ensure_ascii=False, default=str)
    return "/home/kim" not in blob and "apptainers" not in blob and "campaigns/phone" not in blob


@needs_sphere
@_aio
async def test_the_sifs_each_run_used_are_counted_onto_the_report(db, owner, slurm, own_key):
    """두 런이 같은 SIF, 한 런이 다른 KMM — 역할마다 서로 다른 {version, sha256} 과 런 수. 나머지 런은 파일이 없다(404)."""
    u, s = owner
    f = _sample_folders()
    other = _prov(kmm={"sha256": KMM2_SHA, "version": "pre-143"})
    job = await _ingest_with(db, u, s, slurm, {_prov_at(f[0]): _prov(), _prov_at(f[5]): _prov(), _prov_at(f[9]): other})
    n = len(f)
    assert job.external_ref["provenance"] == {
        "state": "loaded",
        "runs": {"listed": n, "asked": n, "read": 3, "absent": n - 3, "refused": 0, "errors": 0}}
    rep = await _report_of(db, job)
    assert rep.reservation["images_used"] == {
        "sif": {"kmm": [{"version": "pre-142", "sha256": KMM_SHA, "n_runs": 2},
                        {"version": "pre-143", "sha256": KMM2_SHA, "n_runs": 1}],
                "lsdyna": [{"version": None, "sha256": LSD_SHA, "n_runs": 3}],
                "post": [{"version": "post-226eca7", "sha256": POST_SHA, "n_runs": 3}]},
        "runs": {"listed": n, "read": 3}}
    assert rep.reservation["job_key"] == KEY and rep.reservation["manifest"]["sha256"], "예약 원장의 다른 칸은 그대로"
    assert not [w for w in job.warnings or [] if "런 출처" in w]
    asked = sorted(p for _, p, _ in slurm.calls if p and p.endswith("/provenance.json"))
    assert asked == sorted(_prov_at(x) for x in f), "리포트 곁의 런 폴더마다 한 번"
    assert _no_home(rep.reservation, job.external_ref), "SIF · 런의 절대 경로가 실렸다"


@needs_sphere
@_aio
async def test_kooslurm_is_never_called_while_a_db_transaction_is_open(db, owner, slurm, own_key):
    """KooSlurm 을 부르는 동안(위임 창구 · 매니페스트 · 리포트 · 꾸러미 · 런 출처) 이 잡의 DB 트랜잭션은 닫혀 있다 — 열어 두면 바뀐 것
    목록의 울타리가 그 시작에 멈춘다(검토 2차 — 런 출처 단계가 KooSlurm 을 60초까지 읽는 내내 쥐었다)."""
    u, s = owner
    f = _sample_folders()
    raw = _SPHERE.read_bytes()
    pkg = _package_for(raw)
    m = _manifest(raw)
    m["reports"][0]["ontology"] = _onto_field(pkg)
    slurm.manifest, slurm.files[REPORT], slurm.files[ONTO] = m, raw, pkg
    slurm.files.update({_prov_at(f[0]): _prov(), _prov_at(f[1]): _prov()})
    job = await _reserved(db, u, s)
    seen: list[tuple] = []
    real = slurm.handler
    from app.database import SessionLocal
    async with SessionLocal() as scan:          # 스캔(poll_due)처럼 새 세션으로 — 세션 · 잡을 처음 읽는 꼴

        def watched(request):
            seen.append((request.url.path, request.url.params.get("path"), scan.in_transaction()))
            return real(request)
        slurm.handler = watched
        await pr._poll_jobs(scan, [job.id], FAR + timedelta(minutes=1))
    await db.refresh(job)
    assert job.status == "succeeded", job.error_summary
    assert job.external_ref["ontology"]["state"] == "loaded" and job.external_ref["provenance"]["state"] == "loaded", job.external_ref
    asked = {p for _, p, _ in seen}
    assert {"output/return_manifest.json", REPORT, ONTO, _prov_at(f[0])} <= asked and any(p is None for p in asked), asked
    held = [(path, p) for path, p, open_ in seen if open_]
    assert not held, f"DB 트랜잭션을 연 채 KooSlurm 을 불렀다: {held}"


@needs_sphere
@_aio
async def test_without_run_provenance_the_report_field_stays_empty(db, owner, slurm, own_key):
    u, s = owner
    n = len(_sample_folders())
    job = await _ingest_with(db, u, s, slurm, {})
    assert job.external_ref["provenance"] == {
        "state": "absent", "why": f"런 폴더에 provenance.json 이 없습니다(0/{n})",
        "runs": {"listed": n, "asked": n, "read": 0, "absent": n, "refused": 0, "errors": 0}}
    rep = await _report_of(db, job)
    assert "images_used" not in rep.reservation, "모르는 것을 빈 집계로 싣지 않는다"
    assert not [w for w in job.warnings or [] if "런 출처" in w], "없는 것은 경고가 아니다"


def test_only_run_folder_keys_are_looked_up():
    """런 폴더 이름만 — impact 의 위치 id · 각도 이름 · 경로를 품은 글은 받으러 가지 않는다."""
    keys = ["Run_20260207_211809_06e06e", "F1_Run_001_pos_x010_y020", "F1_Back", "P0001", "Run_", "Run_a/b",
            "Run_a\n", "../Run_x", "Run_" + "x" * 121, None, 3, "Run_20260207_211809_06e06e"]
    assert pr._run_folders(keys) == ["Run_20260207_211809_06e06e"]


class _Files:
    """KooSlurm 클라이언트의 `read_small` 대역 — 경로마다 답과 늦춤."""

    def __init__(self, answers: dict | None = None, delays: dict | None = None):
        self.answers, self.delays, self.asked = answers or {}, delays or {}, []

    async def read_small(self, sid, path, *, max_bytes):
        import asyncio
        self.asked.append((path, max_bytes))
        if self.delays.get(path):
            await asyncio.sleep(self.delays[path])
        return self.answers.get(path) or {"ok": True, "found": False}


class _Db:
    """`_attach_provenance` 가 쓰는 셋(케이스 키 읽기 · 읽기 뒤 커밋 · 리포트 읽기)만."""

    def __init__(self, keys, report=None):
        self.keys, self.report = keys, report

    async def commit(self):
        pass

    async def execute(self, stmt):
        from types import SimpleNamespace
        return SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: list(self.keys)))

    async def get(self, model, key):
        return self.report


@_aio
async def test_a_report_without_run_folders_asks_for_nothing():
    c = _Files()
    got = await pr._attach_provenance(_Db(["F1_Run_001_pos_x010_y020", "F2_Run_002_pos_x020_y010"]), c, "1", "r",
                                      {"path": "output/impact_report.html"})
    assert got == {"state": "absent", "why": "리포트 케이스 키에 런 폴더(Run_*) 이름이 없습니다 — 런 출처를 찾을 자리를 모릅니다"}
    assert c.asked == []


@_aio
async def test_at_most_400_runs_are_asked_spread_over_the_campaign():
    folders = [f"Run_{i:04d}" for i in range(1000)]
    c = _Files()
    got = await pr._read_provenance(c, "1", "output", folders)
    assert got["runs"]["listed"] == 1000 and got["runs"]["asked"] == len(c.asked) == 400 == pr.PROV_FILES_MAX
    asked = [p for p, _ in c.asked]
    assert len(set(asked)) == 400 and asked[0] == "output/Run_0000/provenance.json"
    assert "output/Run_0997/provenance.json" in asked, "앞 400 개만 보면 캠페인 뒤쪽에서 바뀐 판을 놓친다"
    assert {m for _, m in c.asked} == {64 * 1024}, "파일 하나 상한"


@_aio
async def test_the_time_budget_keeps_what_was_read_and_never_waits_longer(monkeypatch):
    import time as _t
    monkeypatch.setattr(pr, "PROV_BUDGET_S", 0.3)
    good = {"ok": True, "found": True, "body": _prov()}
    fast, slow = "output/Run_a/provenance.json", "output/Run_b/provenance.json"
    report = type("R", (), {"reservation": {"job_key": "stcx:1"}})()
    t0 = _t.monotonic()
    got = await pr._attach_provenance(_Db(["Run_a", "Run_b"], report), _Files({fast: good, slow: good}, {slow: 30}),
                                      "1", "r", {"path": "output/sphere_report.html"})
    assert _t.monotonic() - t0 < 5, "시간 상한을 넘겨 기다렸다"
    assert got["state"] == "loaded" and got["timed_out"] is True and got["runs"]["read"] == 1, got
    assert report.reservation["images_used"]["runs"] == {"listed": 2, "read": 1}
    assert report.reservation["job_key"] == "stcx:1"
    nothing = await pr._attach_provenance(_Db(["Run_b"]), _Files({slow: good}, {slow: 30}), "1", "r",
                                          {"path": "output/sphere_report.html"})
    assert nothing["state"] == "failed" and "하나도 받지 못했습니다" in nothing["why"], nothing


@needs_sphere
@_aio
async def test_malformed_provenance_fields_are_filtered_not_stored(db, owner, slurm, own_key):
    """꼴이 틀린 칸은 버리고(대문자 · 끝 줄바꿈 sha, 글자 `"true"` 의 exists, 없던 SIF), 판 글자는 한 줄 · 80자로 접는다. 모르는 꼴 ·
    JSON 아님 · 깊이 쌓은 괄호는 그 파일만 거절한다 — 잡 · 다른 런은 그대로."""
    u, s = owner
    f = _sample_folders()
    hostile = _prov(kmm={"sha256": KMM_SHA.upper(), "version": "pre-142\n\x1b[31m" + "x" * 500,
                         "path": "/home/kim/" + "p" * 5000},
                    lsdyna={"exists": "true"},
                    post={"sha256": POST_SHA + "\n", "version": None})
    files = {_prov_at(f[0]): _prov(), _prov_at(f[1]): hostile,
             _prov_at(f[2]): json.dumps({**_PROV, "schema": "kcr.provenance/2"}).encode(),
             _prov_at(f[3]): b"\xff\xfe not json",
             _prov_at(f[4]): b"[" * 60000,
             _prov_at(f[5]): json.dumps({"schema": "kcr.provenance/1", "sif": "not a dict"}).encode(),
             _prov_at(f[6]): _prov(kmm={"exists": False})}
    job = await _ingest_with(db, u, s, slurm, files)
    prov = job.external_ref["provenance"]
    assert prov["state"] == "loaded" and prov["runs"]["read"] == 4 and prov["runs"]["refused"] == 3, prov
    assert prov["refused_why"].startswith((f[2], f[3], f[4])), prov["refused_why"]
    used = (await _report_of(db, job)).reservation["images_used"]
    folded = "pre-142 [31m" + "x" * 68
    assert used["sif"] == {
        "kmm": [{"version": "pre-142", "sha256": KMM_SHA, "n_runs": 1}, {"version": folded, "sha256": None, "n_runs": 1}],
        "lsdyna": [{"version": None, "sha256": LSD_SHA, "n_runs": 2}],
        "post": [{"version": "post-226eca7", "sha256": POST_SHA, "n_runs": 2}]}, used
    assert not [w for w in job.warnings or [] if "런 출처" in w]
    assert _no_home(used, job.external_ref)


@needs_sphere
@_aio
async def test_an_oversize_provenance_file_is_refused(db, owner, slurm, own_key):
    """한 파일 64 KB — 딱 그만큼은 받고 한 바이트 넘으면 그 파일을 거절한다(흘려 받다 끊는다)."""
    u, s = owner
    f = _sample_folders()

    def sized(n: int) -> bytes:
        d = {**_PROV, "pad": ""}
        d["pad"] = "x" * (n - len(json.dumps(d).encode()))
        raw = json.dumps(d).encode()
        assert len(raw) == n
        return raw
    job = await _ingest_with(db, u, s, slurm, {_prov_at(f[0]): sized(64 * 1024 + 1), _prov_at(f[1]): sized(64 * 1024)})
    prov = job.external_ref["provenance"]
    assert prov["state"] == "loaded" and prov["runs"]["read"] == 1 and prov["runs"]["refused"] == 1, prov
    assert prov["refused_why"] == f"{f[0]} — 64 KB 를 넘습니다", prov
    assert (await _report_of(db, job)).reservation["images_used"]["runs"]["read"] == 1


@needs_sphere
@_aio
async def test_when_nothing_could_be_read_it_warns_and_keeps_the_report(db, owner, slurm, own_key):
    """받기가 모두 깨졌다(5xx) — 원장에 failed · 첫 까닭, 경고 하나. 잡 · 리포트 · 꾸러미 원장은 그대로다."""
    u, s = owner
    f = _sample_folders()
    slurm.status_of[_prov_at(f[0])] = 500
    job = await _ingest_with(db, u, s, slurm, {})
    prov = job.external_ref["provenance"]
    assert prov["state"] == "failed" and prov["why"] == f"provenance.json 을 받지 못했습니다 — {f[0]} — http_500: nope 500", prov
    assert prov["runs"]["errors"] == 1 and prov["runs"]["absent"] == len(f) - 1
    assert any(w.startswith("런 출처(provenance.json)를 싣지 못했습니다 — ") and "http_500" in w for w in job.warnings), job.warnings
    assert job.external_ref["ontology"] == {"state": "no_field"}
    assert "images_used" not in (await _report_of(db, job)).reservation


@_aio
@needs_sphere
async def test_a_crash_in_the_provenance_step_is_recorded_and_keeps_the_package_ledger(db, owner, slurm, own_key,
                                                                                      monkeypatch):
    """출처 단계가 예외를 내도 잡은 성공 그대로이고 원장에 실패 · 경고가 남는다. 그 단계의 되감기가 앞서 적은 꾸러미 원장을 지우지 않는다."""
    u, s = owner
    raw = _SPHERE.read_bytes()
    slurm.manifest, slurm.files[REPORT] = _manifest(raw), raw

    async def crash(*a, **kw):
        raise RuntimeError("출처 단계가 깨졌습니다(시험)")
    monkeypatch.setattr(pr, "_attach_provenance", crash)
    j = await _scan_one(db, await _reserved(db, u, s))
    assert j.status == "succeeded", j.error_summary
    assert j.external_ref["provenance"] == {"state": "failed",
                                            "why": "런 출처 단계가 깨졌습니다 — RuntimeError: 출처 단계가 깨졌습니다(시험)"}
    assert j.external_ref["ontology"] == {"state": "no_field"}, "꾸러미 원장이 되감겼다"
    assert any("런 출처(provenance.json)를 싣지 못했습니다" in w for w in j.warnings or []), j.warnings


@_aio
async def test_when_every_file_is_refused_the_step_fails():
    big = {"ok": False, "error": "too_large", "detail": "넘었다"}
    junk = {"ok": True, "found": True, "body": b"{}"}
    got = await pr._attach_provenance(_Db(["Run_a", "Run_b"]),
                                      _Files({"output/Run_a/provenance.json": big, "output/Run_b/provenance.json": junk}),
                                      "1", "r", {"path": "output/sphere_report.html"})
    assert got["state"] == "failed" and got["why"].startswith("provenance.json 을 받지 않았습니다 — Run_"), got
    assert got["runs"]["refused"] == 2 and got["runs"]["read"] == 0


@needs_sphere
@_aio
async def test_find_reports_rows_and_get_report_carry_the_images_used(db, owner, slurm, own_key, api):
    """찾기 행(find_reports · 세션 목록)과 리포트 하나(get_report)가 같은 칸 · 같은 값을 낸다 — 목록 행에 예약 원장 전체는 싣지 않는다."""
    u, s = owner
    f = _sample_folders()
    job = await _ingest_with(db, u, s, slurm, {_prov_at(f[0]): _prov()})
    rid = job.external_ref["report_ids"][0]
    want = {"sif": {"kmm": [{"version": "pre-142", "sha256": KMM_SHA, "n_runs": 1}],
                    "lsdyna": [{"version": None, "sha256": LSD_SHA, "n_runs": 1}],
                    "post": [{"version": "post-226eca7", "sha256": POST_SHA, "n_runs": 1}]},
            "runs": {"listed": len(f), "read": 1}}
    h = await _login(api, u)
    found = (await api.get("/api/v1/reports", headers=h, params={"external_job_key": KEY})).json()["data"]
    one = (await api.get(f"/api/v1/reports/{rid}", headers=h)).json()["data"]
    listed = (await api.get(f"/api/v1/sessions/{s.id}/reports", headers=h)).json()["data"]
    assert [r["id"] for r in found] == [rid] and found[0]["images_used"] == want, found
    assert one["images_used"] == want == one["reservation"]["images_used"]
    assert next(r for r in listed if r["id"] == rid)["images_used"] == want
    assert "reservation" not in found[0] and "reservation" not in listed[0], "목록 행에 예약 원장 전체가 실렸다"


@pytest.mark.parametrize("reservation", [None, {}, {"job_key": "stcx:1"}, {"images_used": "x"}, {"images_used": [1]}])
def test_without_a_stored_images_used_the_row_field_is_null(reservation):
    """예약 리포트가 아니거나 런 출처를 못 읽었다 — 칸은 있고 값은 null(목록 행 · 리포트 하나 모두)."""
    from types import SimpleNamespace

    from app.modules.reports.schemas import ReportListItem, ReportRead
    row = SimpleNamespace(id="r1", session_id="s1", kind="sphere", label=None, source_file_id=None, generator=None,
                          generator_version=None, project_name=None, test_dir=None, sim_params=None, parts=None,
                          findings=None, summary=None, n_cases=1, created_at=datetime.now(timezone.utc),
                          reservation=reservation)
    for schema in (ReportListItem, ReportRead):
        dumped = schema.model_validate(row).model_dump()
        assert "images_used" in dumped and dumped["images_used"] is None, (schema.__name__, dumped.get("images_used"))
