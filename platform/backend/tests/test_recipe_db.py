# 레시피 DB 통합 — 제안 → 실행(execute_run 직접) → 평가 → 등록 관문 → 내보내기. 실제 dev DB.
"""Full recipe lifecycle against the live dev DB.

★ The dev DB is the running worker's DB — we must NOT leave a queued recipe job,
or the worker claims it (memory: kooremapper-test-env-traps). So the run row is
inserted with status 'running' and execute_run is called in-process.
"""
import sys
from pathlib import Path

import pytest
import ulid
from sqlalchemy import delete

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import settings
from app.models import (ImpactReport, Job, Recipe, RecipeRun, RecipeVersion, Session,
                        SessionFile, User)
from app.modules.recipes import services as rsvc
from app.modules.reports import services as report_svc
from app.shared import security, storage

pytestmark = pytest.mark.asyncio(loop_scope="session")

_SPHERE = Path("/data/SmartTwinPostprocessor/lib/koo_sphere_report/examples/Test_001_report.html")

# cases 만 쓰는(데이터 재파싱 없는) 레시피 — 파트별 최악 응력 상위 N.
TOP_PARTS = '''
def run(reports, params):
    n = int(params.get("top", 3))
    out = []
    for rep in reports:
        worst = rep.part_worst()
        ranked = sorted(worst.values(), key=lambda a: -(a["worst_stress"]["value"] or 0))[:n]
        out.append({"report": rep.id, "top": [
            {"part_id": p["part_id"], "name": p["part_name"],
             "stress": p["worst_stress"]["value"], "case": p["worst_stress"]["case_key"]}
            for p in ranked]})
    return {"reports": out}

def test_top_parts():
    import recipe_kit
    rep = recipe_kit.make_report(kind="sphere",
        parts=[{"part_id": 1, "name": "A"}, {"part_id": 2, "name": "B"}],
        cases=[{"case_key": "k1", "parts_metrics": {"1": {"peak_stress": 9.0}, "2": {"peak_stress": 3.0}}}])
    out = run([rep], {"top": 1})
    assert out["reports"][0]["top"][0]["part_id"] == 1
    assert out["reports"][0]["top"][0]["stress"] == 9.0
'''


async def _mk(db):
    u = User(email=f"rcp_{ulid.new().str}@kooremapper.test",
             password_hash=security.hash_password("x"), is_active=True)
    db.add(u)
    await db.commit()
    await db.refresh(u)
    sid = ulid.new().str
    s = Session(id=sid, user_id=u.id, name="rcp", storage_path=storage.session_rel_dir(u.id, sid))
    db.add(s)
    await db.commit()
    await db.refresh(s)
    storage.ensure_session_dir(u.id, sid)
    return u, s


async def _cleanup(db, u, s, recipe_name):
    r = await rsvc.get_recipe(db, recipe_name)
    if r is not None:
        await db.execute(delete(RecipeRun).where(RecipeRun.recipe_id == r.id))
        await db.execute(delete(RecipeVersion).where(RecipeVersion.recipe_id == r.id))
        await db.execute(delete(Recipe).where(Recipe.id == r.id))
    await db.execute(delete(Job).where(Job.user_id == u.id))
    await db.execute(delete(ImpactReport).where(ImpactReport.user_id == u.id))
    await db.execute(delete(SessionFile).where(SessionFile.session_id == s.id))
    await db.execute(delete(Session).where(Session.id == s.id))
    await db.execute(delete(User).where(User.id == u.id))
    await db.commit()
    import shutil
    shutil.rmtree(storage.session_abs_dir(u.id, s.id), ignore_errors=True)


async def test_propose_validation_errors(db):
    u, s = await _mk(db)
    name = f"t_{ulid.new().str.lower()[:12]}"
    try:
        # 이름 규칙
        with pytest.raises(rsvc.RecipeServiceError):
            await rsvc.propose(db, u, name="Bad-Name", code=TOP_PARTS, meta=None)
        # 정적 검사 실패(금지 import)
        with pytest.raises(rsvc.RecipeServiceError):
            await rsvc.propose(db, u, name=name, code="import os\ndef run(r,p):\n return 1\ndef test_x():\n assert run([],{})", meta=None)
    finally:
        await _cleanup(db, u, s, name)


@pytest.mark.skipif(not _SPHERE.exists(), reason="sphere 샘플 없음")
async def test_full_lifecycle(db, tmp_path):
    u, s = await _mk(db)
    name = f"t_{ulid.new().str.lower()[:12]}"
    old_export = settings.recipe_export_dir
    settings.recipe_export_dir = str(tmp_path / "recipes")
    try:
        rep = await report_svc.ingest_report(db, s, filename="t.html", raw=_SPHERE.read_bytes(),
                                              project="RCP", dev_rev="dv1")

        # ① 제안 → 후보(자기 시험 통과)
        pr = await rsvc.propose(db, u, name=name, code=TOP_PARTS,
                                meta={"title": "파트별 최악 응력", "kinds": ["sphere"], "tags": ["stress"]})
        assert pr["status"] == "candidate", pr
        assert pr["checks"]["selftest_ok"] is True

        r = await rsvc.get_recipe(db, name)
        v = await rsvc.get_version(db, r.id, 1)

        # ② 실행 — running 으로 넣고 execute_run 직접(워커 레이스 회피)
        run_id = ulid.new().str
        job = Job(id=ulid.new().str, session_id=s.id, user_id=u.id, operation="recipe",
                  status="running",
                  args={"recipe": name, "version": 1, "recipe_id": r.id, "version_id": v.id,
                        "run_id": run_id, "report_ids": [rep.id], "params": {"top": 2},
                        "with_data": False})
        db.add(job)
        run = RecipeRun(id=run_id, recipe_id=r.id, version_id=v.id, version=1, job_id=job.id,
                        session_id=s.id, user_id=u.id, report_ids=[rep.id], report_kinds=["sphere"],
                        params={"top": 2}, status="running")
        db.add(run)
        await db.commit()

        await rsvc.execute_run(db, job)
        await db.refresh(run)
        assert run.status == "succeeded", run.error
        assert run.result and run.result["reports"][0]["top"], run.result
        assert run.output_file_id is not None
        assert run.sandbox.get("limits") is True

        # ③ 등록 관문 — 평가 전에는 막힌다
        with pytest.raises(rsvc.RecipeServiceError) as exc:
            await rsvc.register(db, u, name=name, version=1)
        assert "평가" in str(exc.value)

        # ④ 평가 → ⑤ 등록
        await rsvc.evaluate(db, u, run_id=run_id, useful=True,
                            note="sphere 리포트에서 파트 최악 응력 상위를 한 번에 뽑아 비교가 빨라졌다")
        reg = await rsvc.register(db, u, name=name, version=1)
        assert reg["status"] == "registered"
        assert Path(reg["exported"]).exists()
        assert (tmp_path / "recipes" / name / "recipe.py").exists()

        await db.refresh(r)
        assert r.current_version == 1

        # ⑥ 검색 · 상세
        found = await rsvc.search(db, u, q="stress")
        assert any(d["name"] == name and d["registered"] for d in found)
        detail = await rsvc.get_detail(db, name, u)
        assert detail["current_version"] == 1
        assert detail["versions"][0]["status"] == "registered"
    finally:
        settings.recipe_export_dir = old_export
        await _cleanup(db, u, s, name)


async def test_deprecate_keeps_running_with_warning(db):
    """내린 레시피 — 찾기에서만 빠지고 이름으로는 돈다. get · run 응답에 표지 · 대신 쓸 레시피 · 경고(사용자 결정 12-03 D2)."""
    u, s = await _mk(db)
    old, alt, gone = (f"t_{ulid.new().str.lower()[:12]}" for _ in range(3))
    try:
        for n in (old, alt, gone):
            db.add(Recipe(name=n, created_by=u.id, origin="platform"))
        await db.commit()
        await rsvc.deprecate(db, u, name=gone, reason="틀린 결과")
        # 대신 쓸 레시피 검사 — 없는 이름 · 자기 자신 · 내린 것은 거절.
        for bad, word in ((f"{old}_none", "찾을 수 없습니다"), (old, "자기 자신"), (gone, "내린 것")):
            with pytest.raises(rsvc.RecipeServiceError) as exc:
                await rsvc.deprecate(db, u, name=old, reason="x", replaced_by=bad)
            assert word in str(exc.value)
        r = await rsvc.get_recipe(db, old)
        assert r.deprecated_at is None, "거절된 내림은 아무것도 바꾸지 않는다"
        assert rsvc.deprecation_note(r) == {"deprecated": False}

        out = await rsvc.deprecate(db, u, name=old, reason="더 나은 것으로 바뀜", replaced_by=alt)
        assert out == {"name": old, "deprecated": True, "reason": "더 나은 것으로 바뀜", "replaced_by": alt}
        await db.refresh(r)
        note = rsvc.deprecation_note(r)
        assert note["deprecated"] is True and note["replaced_by"] == alt and alt in note["warning"]
        detail = await rsvc.get_detail(db, old, u)
        assert detail["deprecated"] is True and detail["replaced_by"] == alt and detail["warning"] == note["warning"]
        # 대신 쓸 것을 안 적은 내림은 「재현용으로만」.
        g = rsvc.deprecation_note(await rsvc.get_recipe(db, gone))
        assert g["replaced_by"] is None and "재현용" in g["warning"]
        # 찾기에서는 빠진다(옛 동작 그대로).
        assert old not in {d["name"] for d in await rsvc.search(db, u, q=old)}
    finally:
        for n in (alt, gone):
            await db.execute(delete(Recipe).where(Recipe.name == n))
        await _cleanup(db, u, s, old)


async def test_a_self_test_that_breaks_leaves_nothing_and_holds_no_transaction(db, monkeypatch):
    """제안의 자기 시험(샌드박스)이 도는 동안 트랜잭션이 열려 있지 않고, 시험이 깨지면(예외) 처음 이름의 레시피 행도 남지 않는다 — 레시피
    행은 시험 뒤 판과 한 트랜잭션에서 넣는다(예전에는 넣은 채 시험 내내 열어 두었다 · 검토 3차)."""
    from sqlalchemy import select

    from app.database import SessionLocal
    u, s = await _mk(db)
    name = f"t_{ulid.new().str.lower()[:12]}"
    seen = []

    async def broken(**_k):
        seen.append(db.in_transaction())
        raise RuntimeError("샌드박스가 깨졌다")
    monkeypatch.setattr(rsvc, "run_in_sandbox", broken)
    try:
        with pytest.raises(RuntimeError):
            await rsvc.propose(db, u, name=name, code=TOP_PARTS, meta={"kinds": ["sphere"]})
        assert seen == [False], f"자기 시험 동안 트랜잭션이 열려 있었다: {seen}"
        async with SessionLocal() as other:
            assert (await other.execute(select(Recipe).where(Recipe.name == name))).scalar_one_or_none() is None, "레시피 행이 남았다"
    finally:
        await db.rollback()
        await _cleanup(db, u, s, name)


async def test_execute_run_holds_no_transaction_while_the_sandbox_runs_and_writes_the_result_after(db, monkeypatch):
    """워커의 레시피 실행 — 리포트 묶음을 읽고 커밋한 뒤 샌드박스를 부르고(그동안 트랜잭션 없음 · 바뀐 것 목록의 울타리), 결과(산출 파일 ·
    실행 · 잡)는 새 트랜잭션에서 예전처럼 적는다(검토 3차)."""
    from app.recipes.sandbox import SandboxResult
    u, s = await _mk(db)
    name = f"t_{ulid.new().str.lower()[:12]}"
    seen = []

    async def sandbox(**_k):
        seen.append(db.in_transaction())
        return SandboxResult(ok=True, result={"answer": 42}, layers={"limits": True}, elapsed_ms=5)
    monkeypatch.setattr(rsvc, "run_in_sandbox", sandbox)
    try:
        rep = ImpactReport(id=ulid.new().str, session_id=s.id, user_id=u.id, kind="sphere", label="rcp")
        r = Recipe(name=name, created_by=u.id, origin="platform")
        db.add_all([rep, r])
        await db.flush()
        v = RecipeVersion(recipe_id=r.id, version=1, code=TOP_PARTS, code_sha256="0" * 64, meta={}, status="candidate",
                          checks={}, created_by=u.id)
        db.add(v)
        await db.flush()
        run_id = ulid.new().str
        job = Job(id=ulid.new().str, session_id=s.id, user_id=u.id, operation="recipe", status="running",
                  args={"recipe": name, "version": 1, "recipe_id": r.id, "version_id": v.id, "run_id": run_id,
                        "report_ids": [rep.id], "params": {}, "with_data": False})
        db.add(job)
        run = RecipeRun(id=run_id, recipe_id=r.id, version_id=v.id, version=1, job_id=job.id, session_id=s.id, user_id=u.id,
                        report_ids=[rep.id], report_kinds=["sphere"], params={}, status="running")
        db.add(run)
        await db.commit()

        await rsvc.execute_run(db, job)
        assert seen == [False], f"샌드박스가 도는 동안 트랜잭션이 열려 있었다: {seen}"
        await db.refresh(run)
        await db.refresh(job)
        assert (run.status, run.result, job.status) == ("succeeded", {"answer": 42}, "succeeded"), (run.status, run.error)
        f = await db.get(SessionFile, run.output_file_id)
        assert f is not None and job.output_file_ids == [f.id] and f.origin_job_id == job.id
    finally:
        await _cleanup(db, u, s, name)


async def test_my_runs_and_mine_over_rest(db):
    """GET /recipes/{name}/runs — 내가 돌린 실행만 새 것부터(남의 실행 · 다른 레시피는 빠진다), 시스템 관리자는 모든 실행(사용자 결정
    12-04 「관리자는 모두」), 한 쪽 {items, total, truncated, limit, offset, scope}. 상세의 mine 은 올린 사람만 true.
    콘솔 레시피 화면이 평가 · 등록 관문의 근거를 보이는 자리다(MCP 도구 수 그대로)."""
    import httpx
    from httpx import ASGITransport

    from app.main import create_app
    u, s = await _mk(db)
    other, s2 = await _mk(db)
    admin, s3 = await _mk(db)
    admin.is_system_admin = True
    await db.commit()
    name, alt = (f"t_{ulid.new().str.lower()[:12]}" for _ in range(2))
    try:
        for n in (name, alt):
            r = Recipe(name=n, created_by=u.id, origin="platform")
            db.add(r)
            await db.flush()
            db.add(RecipeVersion(recipe_id=r.id, version=1, code="x", code_sha256="0" * 64, meta={}, status="candidate",
                                 created_by=u.id))
        await db.commit()
        rid = (await rsvc.get_recipe(db, name)).id
        vid = (await rsvc.get_version(db, rid, 1)).id
        aid = (await rsvc.get_recipe(db, alt)).id
        avid = (await rsvc.get_version(db, aid, 1)).id
        ids = [ulid.new().str for _ in range(4)]
        db.add_all([RecipeRun(id=ids[0], recipe_id=rid, version_id=vid, version=1, user_id=u.id, session_id=s.id, status="failed"),
                    RecipeRun(id=ids[1], recipe_id=rid, version_id=vid, version=1, user_id=u.id, session_id=s.id, status="succeeded",
                              useful=True, note="이 실행은 쓸모가 있었다 — 충분히 긴 글"),
                    RecipeRun(id=ids[2], recipe_id=rid, version_id=vid, version=1, user_id=other.id, session_id=s2.id, status="succeeded"),
                    RecipeRun(id=ids[3], recipe_id=aid, version_id=avid, version=1, user_id=u.id, session_id=s.id, status="succeeded")])
        await db.commit()
        settings.ratelimit_enabled = False
        async with httpx.AsyncClient(transport=ASGITransport(app=create_app()), base_url="http://test") as c:
            h = {"Authorization": f"Bearer {security.create_access_token(u.id, u.token_version or 0)}"}
            ho = {"Authorization": f"Bearer {security.create_access_token(other.id, other.token_version or 0)}"}
            got = (await c.get(f"/api/v1/recipes/{name}/runs", headers=h)).json()["data"]
            assert {x["run_id"] for x in got["items"]} == {ids[0], ids[1]}, got     # 남의 실행 · 다른 레시피는 빠진다
            assert (got["total"], got["truncated"], got["scope"]) == (2, False, "mine") and all(x["mine"] for x in got["items"])
            ok_run = next(x for x in got["items"] if x["run_id"] == ids[1])
            assert ok_run["useful"] is True and ok_run["status"] == "succeeded" and ok_run["version"] == 1
            theirs = (await c.get(f"/api/v1/recipes/{name}/runs", headers=ho)).json()["data"]["items"]
            assert [x["run_id"] for x in theirs] == [ids[2]]
            # 쪽 — total 은 자르기 전 수, truncated 면 offset 을 올려 잇는다
            one = (await c.get(f"/api/v1/recipes/{name}/runs", params={"limit": 1}, headers=h)).json()["data"]
            assert (len(one["items"]), one["total"], one["truncated"]) == (1, 2, True), one
            two = (await c.get(f"/api/v1/recipes/{name}/runs", params={"limit": 1, "offset": 1}, headers=h)).json()["data"]
            assert two["truncated"] is False and {one["items"][0]["run_id"], two["items"][0]["run_id"]} == {ids[0], ids[1]}
            # 시스템 관리자는 모든 실행(실행 하나 읽기 · 평가와 같은 범위) — 누가 돌렸는지와 함께
            ha = {"Authorization": f"Bearer {security.create_access_token(admin.id, admin.token_version or 0)}"}
            every = (await c.get(f"/api/v1/recipes/{name}/runs", headers=ha)).json()["data"]
            assert (every["scope"], every["total"]) == ("all", 3) and {x["run_id"] for x in every["items"]} == {ids[0], ids[1], ids[2]}
            assert {x["user_email"] for x in every["items"]} == {u.email, other.email} and not any(x["mine"] for x in every["items"])
            assert (await c.get(f"/api/v1/recipes/{name}_none/runs", headers=h)).status_code == 404
            assert (await c.get(f"/api/v1/recipes/{name}", headers=h)).json()["data"]["mine"] is True
            assert (await c.get(f"/api/v1/recipes/{name}", headers=ho)).json()["data"]["mine"] is False
    finally:
        await db.rollback()
        await db.execute(delete(Recipe).where(Recipe.name == alt))     # 판 · 실행은 레시피를 따라 지워진다(아래 _cleanup 이 이름 하나씩)
        await db.commit()
        await _cleanup(db, other, s2, name)
        await _cleanup(db, u, s, name)
        await _cleanup(db, admin, s3, name)


async def test_a_candidate_on_someone_elses_recipe_is_seen_and_run_by_both_but_registered_only_by_the_owner(db, tmp_path):
    """사용자 결정 12-04 「보기 · 돌리기는 둘, 등록은 주인」 — 등록 전 판(초안 · 후보)을 보고 돌리는 것은 그 판을 올린 사람과 레시피 주인 ·
    시스템 관리자, 등록은 레시피 주인 · 관리자만. 예전엔 레시피 주인만 보고 돌려서 남의 레시피에 올린 내 후보를 나는 못 돌렸고, 주인은
    등록했다(등록 판을 남이 바꾸지 못하는 것은 그대로)."""
    import httpx
    from httpx import ASGITransport

    from app.main import create_app
    owner, s1 = await _mk(db)
    me, s2 = await _mk(db)
    other, s3 = await _mk(db)
    admin, s4 = await _mk(db)
    admin.is_system_admin = True
    await db.commit()
    name = f"t_{ulid.new().str.lower()[:12]}"
    old_export = settings.recipe_export_dir
    settings.recipe_export_dir = tmp_path / "recipes"
    try:
        r = Recipe(name=name, created_by=owner.id, origin="platform", current_version=1)
        db.add(r)
        await db.flush()
        v1 = RecipeVersion(recipe_id=r.id, version=1, code="def run(r, p):\n    return 1\n", code_sha256="1" * 64, meta={},
                           status="registered", created_by=owner.id, checks={"static_ok": True, "selftest_ok": True})
        v2 = RecipeVersion(recipe_id=r.id, version=2, code="def run(r, p):\n    return 2\n", code_sha256="2" * 64, meta={},
                           status="candidate", created_by=me.id, checks={"static_ok": True, "selftest_ok": True})
        db.add_all([v1, v2])
        await db.commit()
        # 내가 올린 후보를 내가 돌려 근거를 남겼다(성공 · 쓸모 있었다 · 글 20자↑)
        db.add(RecipeRun(id=ulid.new().str, recipe_id=r.id, version_id=v2.id, version=2, user_id=me.id, session_id=s2.id,
                         status="succeeded", useful=True, note="남의 레시피에 올린 내 후보가 쓸모 있었다 — 충분히 긴 근거 글"))
        await db.commit()

        def hdr(u):
            return {"Authorization": f"Bearer {security.create_access_token(u.id, u.token_version or 0)}"}
        settings.ratelimit_enabled = False
        async with httpx.AsyncClient(transport=ASGITransport(app=create_app()), base_url="http://test") as c:
            async def detail(u):
                return (await c.get(f"/api/v1/recipes/{name}", headers=hdr(u))).json()["data"]
            d = await detail(me)                                  # 올린 사람 — 보고(코드) 돌리지만 등록 단추는 없다
            v = {x["version"]: x for x in d["versions"]}
            assert v[2]["code"] and v[2]["mine"] is True and v[1]["mine"] is False and d["can_register"] is False and d["mine"] is False
            d = await detail(owner)                               # 주인 — 보고 등록한다
            assert {x["version"]: x for x in d["versions"]}[2]["code"] and d["can_register"] is True
            d = await detail(other)                               # 남 — 등록 전 판의 코드는 없다
            assert {x["version"]: x for x in d["versions"]}[2]["code"] is None and d["can_register"] is False
            d = await detail(admin)
            assert {x["version"]: x for x in d["versions"]}[2]["code"] and d["can_register"] is True
            # 찾기 — 볼 수 있는 등록 전 판이 있으면 has_draft(올린 사람 · 주인 · 관리자), 남은 아니다
            for u, want in ((me, True), (owner, True), (admin, True), (other, False)):
                rows = (await c.get("/api/v1/recipes", params={"q": name, "limit": 200}, headers=hdr(u))).json()["data"]["items"]
                assert [x["has_draft"] for x in rows if x["name"] == name] == [want], (u.email, rows)
            # 내가 등록하려면 거절 — 주인이 등록한다
            r1 = await c.post(f"/api/v1/recipes/{name}/register", json={"version": 2}, headers=hdr(me))
            assert r1.status_code == 400 and "레시피 주인" in r1.json()["message"], r1.text
            r2 = await c.post(f"/api/v1/recipes/{name}/register", json={"version": 2}, headers=hdr(other))
            assert r2.status_code == 400, r2.text                 # 남은 그 판을 보지도 못한다
        # 돌리기가 쓰는 판 고르기 — 올린 사람 · 주인 · 관리자는 되고 남은 거절
        for u in (me, owner, admin):
            assert (await rsvc.get_version_code(db, name, 2, u))[1].version == 2
        with pytest.raises(rsvc.RecipeServiceError, match="그 판을 올린 사람"):
            await rsvc.get_version_code(db, name, 2, other)
        reg = await rsvc.register(db, owner, name=name, version=2)
        assert reg["status"] == "registered" and reg["superseded"] == 1
    finally:
        settings.recipe_export_dir = old_export
        await db.rollback()
        await _cleanup(db, me, s2, name)
        for u, s in ((owner, s1), (other, s3), (admin, s4)):
            await _cleanup(db, u, s, name)
