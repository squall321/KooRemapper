# 이월 파생 연산(DF-RL1)과 계보 · 요약 · 거절 쪽(DF-RL7) — 예제 묶음으로 새 세션 · 적용 잡 · 입력 덱 · auto_changes · 같은 열쇠 · 상한 · 권한
"""계획 docs/01-plan/features/cad-revision-loop-1212.plan.md §3 K1 · K5 · 사용자 결정 12-12 DF-RL 1 · 6 · 8(고른 문장이 규격).

예제 묶음은 저장소 `examples/apply_carryover_plan`(StepForge 진리값 판 — 판 1 · keep 2 · morph 1 · transform 1 · remesh 3 · delete 1 · 새 파트 1).
적용 잡은 실제 바이너리(KOORM_KOOREMAPPER_BIN)로 `_execute` 를 직접 돌린다. 공유 시험 DB 라 이 시험이 만든 행만 보고 치운다.
"""
from __future__ import annotations

import copy
import hashlib
import json
import shutil
import sys
import uuid
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx
import pytest
from sqlalchemy import delete, select

from app.config import settings
from app.database import SessionLocal
from app.models import Job, Session, SessionFile, User
from app.modules.auto import services as auto
from app.modules.sessions import derive as D
from app.shared import security, storage

pytestmark = pytest.mark.asyncio(loop_scope="session")

EX = Path(__file__).resolve().parents[3] / "examples" / "apply_carryover_plan"
COMPANIONS = ("field_2.bin", "fragment_4.k", "fragment_5.k", "fragment_6.k")


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


async def _user(db, email=None) -> User:
    u = User(email=email or f"dv_{uuid.uuid4().hex}@kooremapper.test", password_hash=security.hash_password("x"), is_active=True)
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


async def _prior(db, u: User, files=None, **kw) -> Session:
    sid = uuid.uuid4().hex[:26]
    s = Session(id=sid, user_id=u.id, name=f"dv-{sid[:6]}", storage_path=storage.session_rel_dir(u.id, sid),
                visibility=kw.pop("visibility", "department"), task_key=kw.pop("task_key", "과제-dv"),
                dev_rev=kw.pop("dev_rev", "dv1"), linked_cad=kw.pop("linked_cad", {"project_id": "old-proj", "revision": "r1"}), **kw)
    db.add(s)
    await db.flush()
    for name, body in (files if files is not None else [("deck.k", (EX / "deck.k").read_bytes())]):
        rel = f"{s.storage_path}/{name}"
        p = storage.abs_path(rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(body)
        db.add(SessionFile(session_id=sid, filename=name, rel_path=rel, kind="input", size_bytes=len(body), sha256=_sha(body)))
    await db.commit()
    return s


async def _drop(users):
    async with SessionLocal() as db:
        for u in users:
            sids = (await db.execute(select(Session.id).where(Session.user_id == u.id))).scalars().all()
            await db.execute(delete(Job).where(Job.session_id.in_(sids)))
            await db.execute(delete(SessionFile).where(SessionFile.session_id.in_(sids)))
            await db.execute(delete(Session).where(Session.user_id == u.id))
            await db.execute(delete(User).where(User.id == u.id))
            for sid in sids:
                shutil.rmtree(storage.session_abs_dir(u.id, sid), ignore_errors=True)
        await db.commit()


def _bundle(plan: bytes | None = None, files=None):
    plan = plan if plan is not None else (EX / "plan.json").read_bytes()
    parts = [("plan", ("plan.json", plan, "application/json"))]
    for name in (files if files is not None else COMPANIONS):
        body = name[1] if isinstance(name, tuple) else (EX / name).read_bytes()
        parts.append(("files", (name[0] if isinstance(name, tuple) else name, body, "application/octet-stream")))
    return parts


async def _call(u, method, url, **kw):
    from app.main import create_app
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(), raise_app_exceptions=False),
                                 base_url="http://t") as c:
        headers = {"authorization": f"Bearer {security.create_access_token(u.id)}", **kw.pop("headers", {})}
        return await c.request(method, f"/api/v1{url}", headers=headers, **kw)


async def _derive(u, sid, data=None, **kw):
    return await _call(u, "POST", f"/sessions/{sid}/derive", files=kw.pop("files", None) or _bundle(), data=data or {})


async def _files(db, sid) -> dict[str, SessionFile]:
    return {f.filename: f for f in (await db.execute(select(SessionFile).where(SessionFile.session_id == sid))).scalars()}


async def _run_job(job_id: str):
    from app.worker.runner_loop import _execute
    await _execute(job_id)


# ── K1 — 예제 묶음으로 새 세션 ───────────────────────────────────────────────

async def test_k1_derive_builds_a_new_session_applies_the_plan_and_shows_in_auto_changes(db):
    u = await _user(db)
    try:
        prior = await _prior(db, u)
        before = {k: (f.sha256, f.kind) for k, f in (await _files(db, prior.id)).items()}
        plan_bytes = (EX / "plan.json").read_bytes()
        pk = _sha(plan_bytes)[:12]
        r = await _derive(u, prior.id)
        assert r.status_code == 201, r.text
        got = r.json()["data"]
        assert got["created"] is True and got["plan_key"] == pk and got["state"] == "final" and got["job_state"] == "queued", got
        new = await db.get(Session, got["session_id"])
        await db.refresh(new)
        plan = json.loads(plan_bytes)
        # 주인 · 보이기 · task_key 는 앞 세션 · dev_rev 는 앞 세션(준 값 없음) · linked_cad 는 계획의 새 판
        assert (new.user_id, new.visibility, new.task_key, new.dev_rev) == (u.id, "department", "과제-dv", "dv1")
        assert new.linked_cad == {"project_id": plan["cad"]["new"]["project_id"], "revision": None}
        d = new.derived_from
        assert d["session_id"] == prior.id and d["plan_key"] == pk and d["state"] == "final" and d["by"] == u.email
        # 지은 사람의 이메일은 DB 에만 — 계보 · 세션 상세 · 목록 응답에는 없다(사용자 결정 12-22)
        for path in (f"/sessions/{new.id}", "/sessions"):         # 세션 주인 칸의 이메일은 다른 칸이다 — 계보 칸만 본다
            rr = await _call(u, "GET", path)
            assert rr.status_code == 200 and '"derived_from":{' in rr.text and '"by"' not in rr.text, (path, rr.text[:300])
        rr = await _call(u, "GET", f"/sessions/{new.id}/lineage")
        assert rr.status_code == 200 and u.email not in rr.text, rr.text[:300]
        lin = (await _call(u, "GET", f"/sessions/{new.id}/lineage")).json()["data"]
        assert lin["derived_from"]["session_id"] == prior.id and "by" not in lin["derived_from"]
        assert d["step_forge_project"] == plan["cad"]["new"]["project_id"] and d["at"].endswith("Z")
        fs = await _files(db, new.id)
        want = {"deck.k", f"carryover/{pk}/plan.json", *(f"carryover/{pk}/{n}" for n in COMPANIONS)}
        assert set(fs) == want and {f.kind for f in fs.values()} == {"carryover"}, {k: f.kind for k, f in fs.items()}
        for n in COMPANIONS:
            assert fs[f"carryover/{pk}/{n}"].sha256 == plan["files"][n]["sha256"]
        assert fs["deck.k"].sha256 == plan["deck"]["sha256"]
        # 잡 전 — 입력 덱이 없다(옛 덱이 자동 규칙에 잡히지 않는다)
        items = [i for i in (await auto.changes(db, u, since=None, limit=500))["items"] if i["subject"]["refs"]["dynaforge"] == new.id]
        assert len(items) == 1 and items[0]["inputs"] == [] and items[0]["ready"] == {"deck_ready": False, "final": True}
        assert items[0]["lineage"] == {"derived_from": prior.id, "state": "final", "plan_key": pk, "kind": "carryover"}
        assert d["kind"] == lin["derived_from"]["kind"] == "carryover"
        kids = (await _call(u, "GET", f"/sessions/{prior.id}/lineage?view=children")).json()["data"]["children"]["items"]
        assert [(k["session_id"], k["kind"]) for k in kids] == [(new.id, "carryover")]
        # 적용 잡 — 실제 바이너리
        before_at = new.updated_at
        await _run_job(got["job_id"])
        async with SessionLocal() as db2:
            assert (await db2.get(Session, new.id)).updated_at > before_at, "입력 덱을 올리면 세션 고친 때가 바뀐다(auto_changes 가 다시 낸다)"
            job = await db2.get(Job, got["job_id"])
            assert job.status == "succeeded", job.error_summary
            assert job.args["model"] == "deck.k" and job.args["plan"] == f"carryover/{pk}/plan.json"
            fs = await _files(db2, new.id)
            out = fs[job.args["output"]]
            assert out.kind == "input" and out.sha256 == "6eb9221d5965dfb6949d688fbfd850568c32128cc646e2b7732b04c490c84282"
            assert fs[job.args["report"]].kind == "output" and fs["deck.k"].kind == "carryover"
            items = [i for i in (await auto.changes(db2, u, since=None, limit=500))["items"] if i["subject"]["refs"]["dynaforge"] == new.id]
            assert items[0]["ready"]["deck_ready"] is True and [x["name"] for x in items[0]["inputs"]] == [job.args["output"]]
            # 앞 세션은 그대로
            assert {k: (f.sha256, f.kind) for k, f in (await _files(db2, prior.id)).items()} == before
            assert (await db2.get(Session, prior.id)).derived_from is None
        # 같은 열쇠 — 그 세션
        r2 = await _derive(u, prior.id, data={"name": "다른 이름", "dev_rev": "dv2"})
        assert r2.status_code == 200, r2.text
        assert r2.json()["data"] == {**got, "created": False, "job_state": "done"}
        async with SessionLocal() as db3:
            n = (await db3.execute(select(Session).where(Session.derived_from["session_id"].astext == prior.id))).scalars().all()
            assert len(n) == 1
        # 계보 — 파생 세션 쪽(요약) · 앞 세션 쪽(파생 목록 · 머리)
        r = await _call(u, "GET", f"/sessions/{new.id}/lineage")
        lin = r.json()["data"]
        assert lin["derived_from"]["session_id"] == prior.id and lin["head_session_id"] == new.id
        assert lin["job"]["state"] == "done" and lin["ancestors"] == [{"session_id": prior.id, "plan_key": None, "state": None}]
        sm = lin["summary"]
        assert sm["ok"] is True and sm["output_written"] is True and sm["refusals"] == {} and sm["truncated"] is False
        assert sm["counts"] == {"keep": 2, "morph": 1, "transform": 1, "remesh": 3, "delete": 1, "add": 1}, sm["counts"]
        assert D.text_len(lin) <= D.SUMMARY_MAX, D.text_len(lin)
        r = await _call(u, "GET", f"/sessions/{prior.id}/lineage", params={"view": "children"})
        kids = r.json()["data"]["children"]
        assert kids["total"] == 1 and kids["items"][0]["session_id"] == new.id and kids["items"][0]["head"] is True
        assert kids["items"][0]["job_state"] == "done" and kids["next_cursor"] is None
    finally:
        await _drop([u])


async def test_two_derives_with_the_same_key_at_once_make_one_session(db):
    """같은 열쇠의 파생 둘이 한꺼번에 와도 세션은 하나 — 하나는 created true, 다른 하나는 그 세션을 돌려준다(묶음 자리는 남지 않는다)."""
    import asyncio
    u = await _user(db)
    try:
        prior = await _prior(db, u)
        r1, r2 = await asyncio.gather(_derive(u, prior.id), _derive(u, prior.id))
        got = sorted([r1.json()["data"], r2.json()["data"]], key=lambda d: not d["created"])
        assert [d["created"] for d in got] == [True, False], (r1.text, r2.text)
        assert got[0]["session_id"] == got[1]["session_id"]
        async with SessionLocal() as db2:
            rows = (await db2.execute(select(Session).where(Session.derived_from["session_id"].astext == prior.id))).scalars().all()
            assert len(rows) == 1
        left = [p.name for p in storage.session_abs_dir(u.id, "x").parent.iterdir()]
        assert sorted(left) == sorted([prior.id, got[0]["session_id"]]), left
    finally:
        await _drop([u])


async def test_derived_session_reads_in_get_session_and_dev_rev_linked_cad_name_given(db):
    u = await _user(db)
    try:
        prior = await _prior(db, u)
        r = await _derive(u, prior.id, data={"dev_rev": "dv2", "name": "새 판 모델",
                                             "linked_cad": json.dumps({"project_id": "p-new", "revision": "r2"})})
        assert r.status_code == 201, r.text
        sid = r.json()["data"]["session_id"]
        g = (await _call(u, "GET", f"/sessions/{sid}")).json()["data"]
        assert g["name"] == "새 판 모델" and g["dev_rev"] == "dv2" and g["linked_cad"] == {"project_id": "p-new", "revision": "r2"}
        assert g["derived_from"]["session_id"] == prior.id
        bad = await _derive(u, prior.id, data={"linked_cad": "{\"project\": 1}"})
        assert bad.status_code == 422 and bad.json()["data"]["error"] == "bad_linked_cad"
        bad = await _derive(u, prior.id, data={"dev_rev": "DV9"})
        assert bad.status_code == 400 and bad.json()["data"]["error"] == "bad_dev_rev"
    finally:
        await _drop([u])


# ── 묶음 대조 · 상한 ──────────────────────────────────────────────────────

async def test_bundle_must_match_the_plan_files_table_and_nothing_is_left_behind(db):
    u = await _user(db)
    try:
        prior = await _prior(db, u)
        d = storage.session_abs_dir(u.id, "x").parent
        before = {p.name for p in d.iterdir()} if d.exists() else set()
        tampered = bytearray((EX / "fragment_5.k").read_bytes())
        tampered[-2] = ord("9") if tampered[-2] != ord("9") else ord("8")
        cases = {
            "missing": _bundle(files=COMPANIONS[:-1]),
            "extra": _bundle(files=[*COMPANIONS, ("notes.txt", b"x")]),
            "sha256": _bundle(files=[*COMPANIONS[:2], ("fragment_5.k", bytes(tampered)), COMPANIONS[3]]),
            "bytes": _bundle(files=[*COMPANIONS[:2], ("fragment_5.k", bytes(tampered) + b"\n"), COMPANIONS[3]]),
            "duplicate": _bundle(files=[*COMPANIONS, COMPANIONS[0]]),
            "bad_name": _bundle(files=[*COMPANIONS, ("../evil.k", b"x")]),
        }
        for why, files in cases.items():
            r = await _derive(u, prior.id, files=files)
            assert r.status_code == 400, (why, r.text)
            body = r.json()["data"]
            assert body["error"] == "bundle_mismatch" and why in {x["why"] for x in body["files"]}, (why, body)
        r = await _derive(u, prior.id, files=_bundle(plan=b"[1, 2]"))
        assert r.status_code == 400 and r.json()["data"]["error"] == "plan_unreadable"
        r = await _derive(u, prior.id, files=_bundle(plan=b"{not json"))
        assert r.status_code == 400 and r.json()["data"]["error"] == "plan_unreadable"
        after = {p.name for p in d.iterdir()} if d.exists() else set()
        assert after == before, f"거절된 파생이 폴더를 남겼다: {sorted(after - before)}"
        assert (await db.execute(select(Session).where(Session.derived_from["session_id"].astext == prior.id))).first() is None
    finally:
        await _drop([u])


async def test_too_large_is_413_with_the_list_of_files(db, monkeypatch):
    u = await _user(db)
    try:
        prior = await _prior(db, u)
        monkeypatch.setattr(settings, "max_upload_mb", 0)       # 파일마다 0 MB — 모두 넘는다
        r = await _derive(u, prior.id)
        assert r.status_code == 413, r.text
        body = r.json()["data"]
        assert body["error"] == "too_large" and {x["name"] for x in body["files"]} == {"plan.json", *COMPANIONS}
        monkeypatch.setattr(settings, "max_upload_mb", 512)
        monkeypatch.setattr(D, "BUNDLE_MAX_BYTES", 100_000)     # 묶음 합(약 208 KB)만 넘는다
        r = await _derive(u, prior.id)
        assert r.status_code == 413 and r.json()["data"]["files"] == [] and r.json()["data"]["total_bytes"] > 100_000
    finally:
        await _drop([u])


# ── 앞 세션 · 권한 · 초안 · 인클루드 · 옵션 ─────────────────────────────────────

async def test_deck_must_be_in_the_prior_session_and_only_owner_or_service_may_derive(db, monkeypatch):
    u = await _user(db)
    other = await _user(db)
    svc_user = await _user(db)
    try:
        empty = await _prior(db, u, files=[("other.k", b"*KEYWORD\n*END\n")])
        r = await _derive(u, empty.id)
        assert r.status_code == 409 and r.json()["data"]["error"] == "deck_not_found", r.text
        prior = await _prior(db, u, visibility="company")
        r = await _derive(other, prior.id)                     # 보여도 남은 못 짓는다
        assert r.status_code == 404 and r.json()["data"]["error"] == "not_found"
        monkeypatch.setattr(settings, "auto_service_emails", svc_user.email)
        r = await _derive(svc_user, prior.id)
        assert r.status_code == 201, r.text
        new = await db.get(Session, r.json()["data"]["session_id"])
        await db.refresh(new)
        assert new.user_id == u.id and new.derived_from["by"] == svc_user.email
        job = await db.get(Job, r.json()["data"]["job_id"])
        assert job.user_id == u.id
    finally:
        await _drop([u, other, svc_user])


def _new_part(**over) -> dict:
    return {"path": "/v2/BOSS", "name": "BOSS", "action": "add", "fragment": None, "why": "닮은 옛 파트가 덱에 없다",
            "suggestion": {"like": "/v1/SCREW", "distance": 1.2, "deck_pid": None, "removed_in_deck": False}, **over}


async def test_a_new_part_left_out_of_the_deck_makes_a_draft_unless_the_old_deck_removed_its_like():
    """사용자 결정 12-23 — 덱에 넣지 않은 새 파트(fragment null)가 있으면 draft 다. 닮은 옛 파트를 앞 덱이 일부러 지운 줄(removed_in_deck 참)만 final.
    left_out 은 까닭과 상관없이 덱에 넣지 않은 새 파트 전부의 수다."""
    removed = _new_part(suggestion={"like": "/v1/SCREW", "distance": 1.2, "deck_pid": None, "removed_in_deck": True})
    put = _new_part(pid=41, fragment={"ok": True, "file": "fragment_41.k"})
    for added, state, left in (([], "final", None), ([put], "final", 0), ([removed], "final", 1), ([removed, put], "final", 1),
                               ([_new_part()], "draft", 1), ([removed, _new_part()], "draft", 2), ([put, _new_part(suggestion=None)], "draft", 1),
                               ([_new_part(suggestion={"like": None, "removed_in_deck": "true"})], "draft", 1), (None, "final", None),
                               ([_new_part(fragment={"ok": False, "why": "못 지었다"})], "draft", 1)):
        plan = {"parts": [{"pid": 1, "action": "keep"}], "added": added}
        assert D.plan_state(plan) == state, added
        for rep in (None, {**_report(0, 1), "ok": True, "output_written": True}):          # 적용 잡이 끝나기 전에도 말한다
            assert D.summarize(rep, plan, plan_key="x" * 12).get("left_out") == left, (added, rep is None)
    review = {"parts": [{"pid": 1, "action": "review"}], "added": [put]}
    assert D.plan_state(review) == "draft" and D.summarize(None, review, plan_key="x" * 12)["left_out"] == 0


async def test_a_new_part_a_person_decided_to_leave_out_is_final_but_not_one_a_model_or_a_rule_decided():
    """StepForge 확정 12-23 — suggestion.decided {action: leave_out, by, reason}. 사람이 정한 줄만 빠져도 final 이다(「사람이 보기 전에는 자동 해석에
    들어가지 않게」 — 사용자 결정). llm · rule 은 초안이다. left_out 은 어느 경우나 센다."""
    said = lambda **d: _new_part(suggestion={"decided": {"action": "leave_out", "by": "human", "reason": "같은 간소화", **d}})
    for added, state in (([said()], "final"), ([said(by="llm")], "draft"), ([said(by="rule")], "draft"), ([said(by=None)], "draft"),
                         ([said(action="insert")], "draft"), ([said(), said(by="llm")], "draft"), ([said(), _new_part()], "draft"),
                         ([_new_part(suggestion={"decided": "leave_out"})], "draft"), ([_new_part(suggestion={"decided": None})], "draft")):
        plan = {"parts": [{"pid": 1, "action": "keep"}], "added": added}
        assert D.plan_state(plan) == state, added
        assert D.summarize(None, plan, plan_key="x" * 12)["left_out"] == len(added)


async def test_a_derived_session_missing_a_new_part_is_not_ready_for_the_auto_pipeline(db):
    u = await _user(db)
    try:
        prior = await _prior(db, u)
        plan = json.loads((EX / "plan.json").read_bytes())
        plan["added"][0]["suggestion"]["removed_in_deck"] = False
        r = await _derive(u, prior.id, files=_bundle(plan=json.dumps(plan).encode()))
        assert r.status_code == 201 and r.json()["data"]["state"] == "draft", r.text
        sid = r.json()["data"]["session_id"]
        items = [i for i in (await auto.changes(db, u, since=None, limit=500))["items"] if i["subject"]["refs"]["dynaforge"] == sid]
        assert items[0]["ready"]["final"] is False and items[0]["lineage"]["state"] == "draft"
        lin = (await _call(u, "GET", f"/sessions/{sid}/lineage")).json()["data"]
        assert lin["summary"]["left_out"] == 1 and lin["summary"]["counts"]["add"] == 1, lin["summary"]
        # 사람이 넣지 않는다고 정한 계획 — 확정이고, 바이너리가 그 칸을 받아 덱을 쓴다(suggestion 안이라 모르는 칸 거절에 걸리지 않는다)
        plan["added"][0]["suggestion"] = {"decided": {"action": "leave_out", "by": "human", "reason": "같은 간소화"}}
        r = await _derive(u, prior.id, files=_bundle(plan=json.dumps(plan).encode()))
        got = r.json()["data"]
        assert r.status_code == 201 and got["state"] == "final" and got["created"] is True, r.text
        await _run_job(got["job_id"])
        lin = (await _call(u, "GET", f"/sessions/{got['session_id']}/lineage")).json()["data"]
        assert lin["summary"]["ok"] is True and lin["summary"]["output_written"] is True and lin["summary"]["left_out"] == 1, lin["summary"]
    finally:
        await _drop([u])


async def test_the_live_plan_with_a_human_decision_is_final_and_applies(db):
    """StepForge 라이브 서버가 낸 판 2 계획(코드 176fda665409 — 새 파트를 사람이 넣지 않는다고 정했다)으로 파생이 확정되고 적용된다. 정한 이가
    사람이 아니거나 정하지 않았으면 초안이다 — 닮은 옛 파트를 지운 표지(removed_in_deck)를 끄고 잰다. 후보 표시(like · distance)는 값으로 재지 않는다."""
    live = EX.parents[1] / "tools" / "regress" / "data" / "apply_carryover_plan" / "live_v2_decided"
    raw = (live / "plan.json").read_bytes()
    for change, state in ((lambda x: None, "final"), (lambda x: x["decided"].update(by="llm"), "draft"), (lambda x: x.pop("decided"), "draft")):
        plan = json.loads(raw)
        sug = plan["added"][0]["suggestion"]
        sug["removed_in_deck"] = False
        change(sug)
        assert D.plan_state(plan) == state, sug
    u = await _user(db)
    try:
        prior = await _prior(db, u)
        r = await _derive(u, prior.id, files=_bundle(raw, [(n, ((EX if n == "field_2.bin" else live) / n).read_bytes()) for n in COMPANIONS]))
        got = r.json()["data"]
        assert r.status_code == 201 and got["state"] == "final", r.text
        await _run_job(got["job_id"])
        s = (await _call(u, "GET", f"/sessions/{got['session_id']}/lineage")).json()["data"]["summary"]
        assert s["ok"] is True and s["output_written"] is True and s["left_out"] == 1, s
    finally:
        await _drop([u])


async def test_sessions_derived_before_the_kind_field_have_no_kind(db):
    """kind 칸이 생기기 전에 지은 파생에는 칸을 지어내지 않는다 — auto_changes · 계보 · 파생 목록 셋 다."""
    u = await _user(db)
    try:
        prior = await _prior(db, u)
        c = await _child(db, u, prior.id, plan_key="4" * 12)
        sid = c if isinstance(c, str) else c.id
        items = [i for i in (await auto.changes(db, u, since=None, limit=500))["items"] if i["subject"]["refs"]["dynaforge"] == sid]
        assert set(items[0]["lineage"]) == {"derived_from", "state", "plan_key"}
        assert "kind" not in (await _call(u, "GET", f"/sessions/{sid}/lineage")).json()["data"]["derived_from"]
        kids = (await _call(u, "GET", f"/sessions/{prior.id}/lineage?view=children")).json()["data"]["children"]["items"]
        assert [k["session_id"] for k in kids] == [sid] and "kind" not in kids[0]
    finally:
        await _drop([u])


async def test_a_plan_with_review_rows_makes_a_draft_and_auto_changes_says_not_final(db):
    u = await _user(db)
    try:
        prior = await _prior(db, u)
        plan = json.loads((EX / "plan.json").read_bytes())
        plan["parts"][0]["action"] = "review"
        r = await _derive(u, prior.id, files=_bundle(plan=json.dumps(plan).encode()))
        assert r.status_code == 201 and r.json()["data"]["state"] == "draft", r.text
        sid = r.json()["data"]["session_id"]
        items = [i for i in (await auto.changes(db, u, since=None, limit=500))["items"] if i["subject"]["refs"]["dynaforge"] == sid]
        assert items[0]["ready"]["final"] is False and items[0]["lineage"]["state"] == "draft"
        # 파생 아닌 세션은 늘 final(칸을 비우지 않는다)
        items = [i for i in (await auto.changes(db, u, since=None, limit=500))["items"] if i["subject"]["refs"]["dynaforge"] == prior.id]
        assert items[0]["ready"]["final"] is True and "lineage" not in items[0]
    finally:
        await _drop([u])


def _flatten_supported() -> bool:
    """이 바이너리가 「펼치기만」 strip(keywords 없이 flatten_includes: true — RD 갈래)을 받나 — 작은 덱 하나로 재어 본다."""
    import subprocess
    import tempfile
    d = Path(tempfile.mkdtemp(prefix="flatprobe_"))
    try:
        (d / "m.k").write_text("*KEYWORD\n*INCLUDE\ni.k\n*END\n")
        (d / "i.k").write_text("*KEYWORD\n*NODE\n       1       0.0       0.0       0.0\n*END\n")
        (d / "c.yaml").write_text("model: m.k\noutput: o.k\nkeywords: []\nflatten_includes: true\n")
        r = subprocess.run([str(settings.kooremapper_bin), "strip", "c.yaml"], cwd=d, capture_output=True, timeout=60)
        return r.returncode == 0 and (d / "o.k").is_file() and b"*INCLUDE" not in (d / "o.k").read_bytes()
    except (OSError, subprocess.SubprocessError):
        return False
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _include_case(tmp: Path) -> Path:
    """이월 예제를 인클루드 덱으로(keep 파트 PID 8 을 inc/part8.k 로 빼고 판 2 계획 — 회귀 test_apply_carryover_plan_v2 의 꼴 그대로)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("acp_v2", EX.parents[1] / "tools" / "regress" / "test_apply_carryover_plan_v2.py")
    R = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(R)
    d = tmp / "inc_case"
    shutil.copytree(EX, d)
    R.split_include(str(d), "inc/part8.k", 8, move_defs=True)
    R.to_v2(str(d), include_files=["inc/part8.k"])
    return d


async def _include_derive(db, u, d: Path):
    prior = await _prior(db, u, files=[("deck.k", (d / "deck.k").read_bytes()), ("inc/part8.k", (d / "inc" / "part8.k").read_bytes())])
    files = _bundle(plan=(d / "plan.json").read_bytes(), files=[(n, (d / n).read_bytes()) for n in COMPANIONS])
    r = await _derive(u, prior.id, files=files)
    assert r.status_code == 201, r.text
    got = r.json()["data"]
    await _run_job(got["job_id"])                       # 적용 — 산출 덱은 *INCLUDE 줄 그대로 → 펼침 잡이 걸린다
    async with SessionLocal() as db2:
        s = await db2.get(Session, got["session_id"])
        fj = await D.flatten_job(db2, s)
        assert fj is not None and fj.status == "queued", "적용 뒤 펼침 잡이 걸려야 한다"
        assert fj.args == {"model": f"deck_{got['plan_key']}.k", "output": f"deck_{got['plan_key']}_flat.k", "keywords": [],
                           "flatten_includes": True}, fj.args
    lin = (await _call(u, "GET", f"/sessions/{got['session_id']}/lineage")).json()["data"]
    assert lin["job"]["id"] == fj.id and lin["job"]["state"] == "queued" and lin["head_session_id"] is None
    return prior, got, fj


async def test_an_include_deck_is_applied_then_flattened_into_one_input_deck(db, tmp_path):
    """묶음 B (나) — 인클루드 덱은 닫힘째 복사해 적용하고(산출은 *INCLUDE 줄 그대로) 펼침 잡이 한 파일로 펼치면 그 덱이 입력 덱이다. 원래 닫힘 ·
    *INCLUDE 가 남은 적용 산출은 carryover(결정 6). 펼치기만 strip 을 받는 바이너리(RD 갈래)에서만 끝까지 잰다."""
    if not _flatten_supported():
        pytest.skip("이 바이너리는 펼치기만 strip(keywords 없이 flatten_includes)을 받지 않는다 — RD 갈래 바이너리로 돌린다")
    u = await _user(db)
    try:
        d = _include_case(tmp_path)
        prior, got, fj = await _include_derive(db, u, d)
        await _run_job(fj.id)
        pk = got["plan_key"]
        async with SessionLocal() as db2:
            job = await db2.get(Job, fj.id)
            assert job.status == "succeeded", job.error_summary
            fs = await _files(db2, got["session_id"])
            assert {k: f.kind for k, f in fs.items() if f.kind == "input"} == {f"deck_{pk}_flat.k": "input"}
            assert (fs["deck.k"].kind, fs["inc/part8.k"].kind, fs[f"deck_{pk}.k"].kind) == ("carryover", "carryover", "carryover")
            flat = storage.abs_path(fs[f"deck_{pk}_flat.k"].rel_path).read_bytes()
            assert b"*INCLUDE" not in flat and b"*KEYWORD" in flat
            items = [i for i in (await auto.changes(db2, u, since=None, limit=500))["items"] if i["subject"]["refs"]["dynaforge"] == got["session_id"]]
            assert items[0]["ready"]["deck_ready"] is True and [x["name"] for x in items[0]["inputs"]] == [f"deck_{pk}_flat.k"]
        lin = (await _call(u, "GET", f"/sessions/{got['session_id']}/lineage")).json()["data"]
        assert lin["job"]["state"] == "done" and lin["head_session_id"] == got["session_id"] and lin["summary"]["ok"] is True
        # 같은 열쇠 — 그 세션(펼친 뒤에도)
        again = await _derive(u, prior.id, files=_bundle(plan=(d / "plan.json").read_bytes(), files=[(n, (d / n).read_bytes()) for n in COMPANIONS]))
        assert again.status_code == 200 and again.json()["data"]["session_id"] == got["session_id"] and again.json()["data"]["job_state"] == "done"
    finally:
        await _drop([u])


async def test_a_flatten_that_cannot_run_fails_the_derive_without_an_input_deck(db, tmp_path):
    """펼칠 수 없는 닫힘(여기서는 파생 세션의 인클루드 파일이 사라짐)이면 펼침 잡이 rc 1 · 산출 없음 → 파생은 failed 이고 입력 덱이 서지 않으며 머리가
    아니다. 바이너리와 상관없이 잰다(펼치기만을 모르는 옛 바이너리도 rc 1)."""
    u = await _user(db)
    try:
        d = _include_case(tmp_path)
        _prior_s, got, fj = await _include_derive(db, u, d)
        async with SessionLocal() as db2:
            fs = await _files(db2, got["session_id"])
            storage.abs_path(fs["inc/part8.k"].rel_path).unlink()
        await _run_job(fj.id)
        async with SessionLocal() as db2:
            job = await db2.get(Job, fj.id)
            assert job.status == "failed" and job.exit_code == 1, (job.status, job.exit_code)
            fs = await _files(db2, got["session_id"])
            assert "input" not in {f.kind for f in fs.values()} and f"deck_{got['plan_key']}_flat.k" not in fs
        lin = (await _call(u, "GET", f"/sessions/{got['session_id']}/lineage")).json()["data"]
        assert lin["job"]["id"] == fj.id and lin["job"]["state"] == "failed" and lin["job"]["detail"], lin["job"]
        assert lin["head_session_id"] is None
    finally:
        await _drop([u])


async def test_include_sha_mismatch_is_still_refused_before_anything_is_built(db):
    u = await _user(db)
    try:
        deck = (EX / "deck.k").read_bytes()
        prior = await _prior(db, u, files=[("deck.k", deck), ("inc/a.k", b"*KEYWORD\n*END\n")])
        plan = json.loads((EX / "plan.json").read_bytes())
        plan["deck"]["includes"] = [{"relpath": "inc/a.k", "sha256": "0" * 64}]
        r = await _derive(u, prior.id, files=_bundle(plan=json.dumps(plan).encode()))
        assert r.status_code == 409 and r.json()["data"]["includes"] == [{"relpath": "inc/a.k", "why": "sha256"}], r.text
        plan["deck"]["includes"] = [{"relpath": "inc/missing.k", "sha256": "0" * 64}]
        r = await _derive(u, prior.id, files=_bundle(plan=json.dumps(plan).encode()))
        assert r.status_code == 409 and r.json()["data"]["includes"] == [{"relpath": "inc/missing.k", "why": "missing"}], r.text
    finally:
        await _drop([u])


async def test_options_are_passed_through_and_are_part_of_the_key(db):
    u = await _user(db)
    try:
        prior = await _prior(db, u)
        # 카탈로그(apply_carryover_plan 의 rebind · rebind_tol · shared_nodes — RB 갈래 · 통합 12-19)가 옵션 칸을 안다 — 잡 인자 검증이 그대로 넘긴다
        r1 = await _derive(u, prior.id, data={"rebind": "geometric", "rebind_tol": "0.5", "shared_nodes": "follow"})
        assert r1.status_code == 201, r1.text
        job = await db.get(Job, r1.json()["data"]["job_id"])
        assert {k: job.args[k] for k in ("rebind", "rebind_tol", "shared_nodes")} == {"rebind": "geometric", "rebind_tol": 0.5,
                                                                                    "shared_nodes": "follow"}
        r2 = await _derive(u, prior.id)                         # 옵션이 다르면 다른 열쇠
        assert r2.status_code == 201 and r2.json()["data"]["session_id"] != r1.json()["data"]["session_id"]
        r3 = await _derive(u, prior.id, data={"rebind": "refuse"})    # 안 준 것 = 기본값 — 같은 열쇠
        assert r3.status_code == 200 and r3.json()["data"]["session_id"] == r2.json()["data"]["session_id"]
        bad = await _derive(u, prior.id, data={"rebind": "loose"})    # 라우트 Form 꼴(refuse|geometric) 밖 — 잡 인자 검증 앞에서 422
        assert bad.status_code == 422, bad.text
    finally:
        await _drop([u])


@pytest.mark.parametrize("key", ["new_part_contacts", "new_part_velocity"])
async def test_new_part_options_do_not_send_their_default_to_an_old_binary(db, key):
    """new_part_contacts(DF-RL3 (e)) · new_part_velocity(12-23) — inherit 은 잡 인자로 가고 다른 열쇠다. 기본값 report 는 준 것이든 안 준 것이든 잡 인자에 없고(옛 바이너리는
    모르는 키로 거절한다) 옵션 칸이 없던 때 지은 파생과 같은 열쇠다. multipart · JSON 두 꼴이 같다."""
    u = await _user(db)
    try:
        prior = await _prior(db, u)
        old = await _derive(u, prior.id)                              # 칸을 주지 않은 파생 = 옛 세션의 꼴
        assert old.status_code == 201, old.text
        job = await db.get(Job, old.json()["data"]["job_id"])
        assert key not in job.args
        same = await _derive(u, prior.id, data={key: "report"})
        assert same.status_code == 200 and same.json()["data"]["session_id"] == old.json()["data"]["session_id"], same.text
        inh = await _derive(u, prior.id, data={key: "inherit"})
        assert inh.status_code == 201 and inh.json()["data"]["session_id"] != old.json()["data"]["session_id"], inh.text
        job = await db.get(Job, inh.json()["data"]["job_id"])
        assert job.args[key] == "inherit"
        first = await _derive(u, prior.id, data={key: "report", "rebind": "geometric"})   # 새로 지을 때도 기본값은 넘기지 않는다
        job = await db.get(Job, first.json()["data"]["job_id"])
        assert first.status_code == 201 and key not in job.args, job.args
        assert (await _derive(u, prior.id, data={key: "all"})).status_code == 422
        await _run_job(inh.json()["data"]["job_id"])                  # 진짜 바이너리가 그 키를 받는다
        lin = (await _call(u, "GET", f"/sessions/{inh.json()['data']['session_id']}/lineage")).json()["data"]
        assert lin["summary"]["ok"] is True and lin["summary"]["policy"][key] == "inherit", lin
    finally:
        await _drop([u])


async def test_a_refused_apply_keeps_the_session_reports_folded_refusals_and_is_not_the_head(db):
    """적용이 거절(rc 1)된 파생은 남고(앞 세션 그대로) 잡 상태 failed · 요약의 거절 접기 · 쪽 보기가 실제 보고에서 나오며, 계보의 머리는
    적용이 끝난 앞 final 파생이다(결정 6 「가장 늦은 final」 — 적용이 끝나지 않은 세션은 다음 판의 원천이 될 수 없다)."""
    u = await _user(db)
    try:
        prior = await _prior(db, u)
        good = (await _derive(u, prior.id)).json()["data"]
        await _run_job(good["job_id"])
        plan = json.loads((EX / "plan.json").read_bytes())
        plan["unit"] = "m-kg-s"                                  # 바이너리가 거절하는 단위(plan_schema)
        bad = (await _derive(u, prior.id, files=_bundle(plan=json.dumps(plan).encode()))).json()["data"]
        assert bad["created"] is True and bad["session_id"] != good["session_id"]
        await _run_job(bad["job_id"])
        lin = (await _call(u, "GET", f"/sessions/{bad['session_id']}/lineage")).json()["data"]
        assert lin["job"]["state"] == "failed" and lin["job"]["detail"], lin["job"]
        assert lin["head_session_id"] == good["session_id"], lin
        sm = lin["summary"]
        assert sm["ok"] is False and sm["output_written"] is False and sm["refusals"], sm
        assert D.text_len(lin) <= D.SUMMARY_MAX, D.text_len(lin)
        page = (await _call(u, "GET", f"/sessions/{bad['session_id']}/lineage", params={"view": "refusals"})).json()["data"]["refusals"]
        assert page["total"] == sum(v["count"] for v in sm["refusals"].values()) and page["items"][0]["kind"] in sm["refusals"]
        kids = (await _call(u, "GET", f"/sessions/{prior.id}/lineage", params={"view": "children"})).json()["data"]["children"]
        assert {k["session_id"]: k["head"] for k in kids["items"]} == {good["session_id"]: True, bad["session_id"]: False}
        async with SessionLocal() as db2:
            fs = await _files(db2, bad["session_id"])
            assert "input" not in {f.kind for f in fs.values()}, {k: f.kind for k, f in fs.items()}
    finally:
        await _drop([u])


# ── JSON 꼴(사용자 결정 12-19 A3 (나)) — 묶음이 올라간 세션 파일을 가리킨다 ──────────────────────────

async def _bundle_session(db, u, *, linked=None, prefix="carryover/x/", visibility="private"):
    files = [(f"{prefix}plan.json", (EX / "plan.json").read_bytes())] + [(f"{prefix}{n}", (EX / n).read_bytes()) for n in COMPANIONS]
    s = await _prior(db, u, files=files, visibility=visibility, linked_cad=linked)
    rows = await _files(db, s.id)
    return s, {k.rsplit("/", 1)[-1]: v.id for k, v in rows.items()}


async def test_json_refs_derive_like_multipart_and_share_the_same_key(db):
    u = await _user(db)
    try:
        prior = await _prior(db, u)
        b, ids = await _bundle_session(db, u)
        r = await _call(u, "POST", f"/sessions/{prior.id}/derive", json={"bundle_session_id": b.id, "bundle_file_ids": list(ids.values()),
                                                                          "dev_rev": "dv2", "name": "참조로 지은 파생"})
        assert r.status_code == 201, r.text
        got = r.json()["data"]
        new = await db.get(Session, got["session_id"])
        await db.refresh(new)
        assert new.name == "참조로 지은 파생" and new.dev_rev == "dv2" and new.derived_from["session_id"] == prior.id
        fs = await _files(db, new.id)
        pk = got["plan_key"]
        assert set(fs) == {"deck.k", f"carryover/{pk}/plan.json", *(f"carryover/{pk}/{n}" for n in COMPANIONS)}
        # 같은 묶음을 multipart 로 — 같은 열쇠라 그 세션
        r2 = await _derive(u, prior.id)
        assert r2.status_code == 200 and r2.json()["data"]["session_id"] == got["session_id"]
        # 옵션도 JSON 꼴로 간다 — multipart 와 같은 열쇠
        opts = {"new_part_contacts": "inherit", "new_part_velocity": "inherit"}
        r3 = await _call(u, "POST", f"/sessions/{prior.id}/derive", json={"bundle_session_id": b.id, "bundle_file_ids": list(ids.values()), **opts})
        r4 = await _derive(u, prior.id, data=opts)
        assert r3.status_code == 201 and r4.status_code == 200 and r4.json()["data"]["session_id"] == r3.json()["data"]["session_id"], (r3.text, r4.text)
        job = await db.get(Job, r3.json()["data"]["job_id"])
        assert {k: job.args[k] for k in opts} == opts
        # 묶음 세션은 그대로
        assert set(await _files(db, b.id)) == {f"carryover/x/{n}" for n in ("plan.json", *COMPANIONS)}
    finally:
        await _drop([u])


async def test_json_refs_need_a_readable_bundle_a_plan_and_the_right_names(db, monkeypatch):
    u, other, svc_user = await _user(db), await _user(db), await _user(db)
    try:
        prior = await _prior(db, u, linked_cad={"project_id": "p-1", "revision": None})
        b, ids = await _bundle_session(db, u)
        theirs, tids = await _bundle_session(db, other)                     # 남의 비공개 세션 — 못 읽는다
        call = lambda who, body: _call(who, "POST", f"/sessions/{prior.id}/derive", json=body)
        r = await call(u, {"bundle_session_id": theirs.id, "bundle_file_ids": list(tids.values())})
        assert r.status_code == 404 and r.json()["data"]["error"] == "not_found", r.text
        r = await call(u, {"bundle_session_id": b.id, "bundle_file_ids": [ids[n] for n in COMPANIONS]})
        assert r.status_code == 400 and r.json()["data"]["error"] == "plan_unreadable"
        r = await call(u, {"bundle_session_id": b.id, "bundle_file_ids": [ids["plan.json"], *[ids[n] for n in COMPANIONS[:-1]]]})
        assert r.status_code == 400 and {"name": COMPANIONS[-1], "why": "missing"} in r.json()["data"]["files"]
        r = await call(other, {"bundle_session_id": theirs.id, "bundle_file_ids": list(tids.values())})
        assert r.status_code == 404, "앞 세션 주인이 아니면 묶음을 열기 전에 막는다"
        assert (await call(u, {"bundle_session_id": b.id, "bundle_file_ids": [ids["plan.json"]], "extra": 1})).status_code == 422
        assert (await call(u, {"bundle_session_id": b.id, "bundle_file_ids": list(ids.values()), "dev_rev": "DV9"})).status_code == 400
        assert (await _call(u, "POST", f"/sessions/{prior.id}/derive", content=b"x", headers={"content-type": "text/plain"})).status_code == 422
        # 서비스 계정 — 묶음이 남의 비공개라도 그 세션이 StepForge 에 묶였으면 읽는다(A2) · 주인은 앞 세션 주인
        monkeypatch.setattr(settings, "auto_service_emails", svc_user.email)
        lb, lids = await _bundle_session(db, other, linked={"project_id": "p-2", "revision": None}, prefix="carryover/y/")
        r = await call(svc_user, {"bundle_session_id": lb.id, "bundle_file_ids": list(lids.values())})
        assert r.status_code == 201, r.text
        new = await db.get(Session, r.json()["data"]["session_id"])
        await db.refresh(new)
        assert new.user_id == u.id and new.derived_from["by"] == svc_user.email
        r = await call(svc_user, {"bundle_session_id": theirs.id, "bundle_file_ids": list(tids.values())})
        assert r.status_code == 404, "묶이지 않은 남의 비공개 묶음은 서비스도 못 읽는다"
    finally:
        await _drop([u, other, svc_user])


# ── 검토 결정(12-19 · 적대 검토 120dc2f1) ────────────────────────────────────────

async def _child(db, u, parent_id, *, plan_key, state="final", project="p-x", visibility="department", job_status=None, report=None,
                 at=None, linked=True):
    """계보 시험용 파생 세션 행을 바로 — 적용 잡 행 · 보고 파일까지(바이너리 없이 머리 · 계보 · 요약 몫만 잰다)."""
    from datetime import datetime, timezone
    import ulid as _ulid
    sid = uuid.uuid4().hex[:26]
    s = Session(id=sid, user_id=u.id, name=f"c-{sid[:6]}", storage_path=storage.session_rel_dir(u.id, sid), visibility=visibility,
                linked_cad={"project_id": project, "revision": None} if linked else None,
                derived_from={"session_id": parent_id, "plan_key": plan_key, "step_forge_project": project, "at": "2026-12-19T00:00:00Z",
                              "by": u.email, "state": state}, created_at=at or datetime.now(timezone.utc))
    db.add(s)
    await db.flush()
    if job_status:
        rep = f"deck_{plan_key}_carryover.json"
        db.add(Job(id=_ulid.new().str, session_id=sid, user_id=u.id, operation=D.APPLY_OP, status=job_status,
                   args={"model": "deck.k", "plan": f"carryover/{plan_key}/plan.json", "output": f"deck_{plan_key}.k", "report": rep}))
        if report is not None:
            raw = json.dumps(report).encode()
            p = storage.abs_path(f"{s.storage_path}/{rep}")
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(raw)
            db.add(SessionFile(session_id=sid, filename=rep, rel_path=f"{s.storage_path}/{rep}", kind="output", size_bytes=len(raw)))
    await db.commit()
    return s


async def test_owner_read_is_only_for_the_service_and_linked_sessions(db, monkeypatch, caplog):
    """주인 읽기(사용자 결정 12-22 「좁게 연다」) — 서비스 계정 × 묶인 세션만 200 · 주인 자신도 · 다른 사람도 · 안 묶인 세션도 404 · 읽으면 기록이 남는다."""
    u, other, svc_user = await _user(db), await _user(db), await _user(db)
    try:
        monkeypatch.setattr(settings, "auto_service_emails", svc_user.email)
        linked = await _prior(db, u, visibility="private", linked_cad={"project_id": "p-1", "revision": None})
        plain = await _prior(db, u, visibility="department", linked_cad=None)
        with caplog.at_level("INFO"):
            r = await _call(svc_user, "GET", f"/sessions/{linked.id}/owner")
        assert r.status_code == 200 and r.json()["data"] == {"session_id": linked.id, "owner": {"email": u.email}, "visibility": "private"}, r.text
        note = [x.getMessage() for x in caplog.records if "session owner read" in x.getMessage()]
        assert len(note) == 1 and linked.id in note[0] and svc_user.email in note[0] and u.email not in note[0], note
        shown = await _prior(db, u, visibility="team", linked_cad={"project_id": "p-1", "revision": None})
        r = await _call(svc_user, "GET", f"/sessions/{shown.id}/owner")
        assert r.json()["data"]["visibility"] == "team", "그 세션의 지금 값"
        for who, sid in ((svc_user, plain.id), (svc_user, "no-such"), (u, linked.id), (other, linked.id), (other, plain.id)):
            r = await _call(who, "GET", f"/sessions/{sid}/owner")
            assert r.status_code == 404 and "@" not in r.text and "visibility" not in r.text, (sid, r.text)
    finally:
        await _drop([u, other, svc_user])


async def test_service_derive_needs_a_prior_linked_to_stepforge(db, monkeypatch):
    """검토 D2 — 서비스 계정의 파생은 앞 세션이 StepForge 에 묶였을 때만(아니면 404 — 묶이지 않은 남의 비공개 덱을 파생 사본으로 받던 길)."""
    u, svc_user = await _user(db), await _user(db)
    try:
        monkeypatch.setattr(settings, "auto_service_emails", svc_user.email)
        prior = await _prior(db, u, visibility="private", linked_cad=None)
        r = await _derive(svc_user, prior.id)
        assert r.status_code == 404 and r.json()["data"]["error"] == "not_found", r.text
        b, ids = await _bundle_session(db, svc_user, prefix="carryover/s/")
        r = await _call(svc_user, "POST", f"/sessions/{prior.id}/derive", json={"bundle_session_id": b.id, "bundle_file_ids": list(ids.values())})
        assert r.status_code == 404
        async with SessionLocal() as db2:
            row = await db2.get(Session, prior.id)
            row.linked_cad = {"project_id": "p-1", "revision": None}
            await db2.commit()
        assert (await _derive(svc_user, prior.id)).status_code == 201
        assert (await _derive(u, prior.id, data={"name": "주인은 묶임과 상관없이"})).status_code in (200, 201)
    finally:
        await _drop([u, svc_user])


async def test_lineage_is_read_in_the_same_scope_as_files(db, monkeypatch):
    """검토 G1 · G2 · D9 — 남의 비공개 세션 계보는 404 · 파생 목록은 보이는 것만 · 서비스 계정은 StepForge 에 묶인 세션(과 보이는 것)만."""
    owner, colleague, stranger, svc_user = await _user(db), await _user(db), await _user(db), await _user(db)
    try:
        async with SessionLocal() as db2:
            for x in (owner, colleague):
                row = await db2.get(User, x.id)
                row.department = "dv-d1"
            await db2.commit()
        monkeypatch.setattr(settings, "auto_service_emails", svc_user.email)
        private = await _prior(db, owner, visibility="private", linked_cad={"project_id": "p-1", "revision": None})
        unlinked = await _prior(db, owner, visibility="private", linked_cad=None)
        shared = await _prior(db, owner, visibility="department", linked_cad=None)
        assert (await _call(stranger, "GET", f"/sessions/{private.id}/lineage")).status_code == 404
        assert (await _call(svc_user, "GET", f"/sessions/{private.id}/lineage")).status_code == 200
        assert (await _call(svc_user, "GET", f"/sessions/{unlinked.id}/lineage")).status_code == 404
        await _child(db, owner, shared.id, plan_key="a" * 12, visibility="department", linked=False)
        await _child(db, owner, shared.id, plan_key="b" * 12, visibility="private", linked=False)
        await _child(db, owner, shared.id, plan_key="c" * 12, visibility="private", linked=True)
        kids = (await _call(colleague, "GET", f"/sessions/{shared.id}/lineage", params={"view": "children"})).json()["data"]
        assert [k["plan_key"] for k in kids["children"]["items"]] == ["a" * 12] and kids["children_total"] == 1
        mine = (await _call(owner, "GET", f"/sessions/{shared.id}/lineage", params={"view": "children"})).json()["data"]
        assert mine["children_total"] == 3
        assert (await _call(svc_user, "GET", f"/sessions/{shared.id}/lineage")).status_code == 404     # 묶이지 않았다
        async with SessionLocal() as db2:
            row = await db2.get(Session, shared.id)
            row.linked_cad = {"project_id": "p-2", "revision": None}
            await db2.commit()
        svck = (await _call(svc_user, "GET", f"/sessions/{shared.id}/lineage", params={"view": "children"})).json()["data"]
        assert [k["plan_key"] for k in svck["children"]["items"]] == ["c" * 12], svck
    finally:
        await _drop([owner, colleague, stranger, svc_user])


async def test_the_head_is_the_latest_final_with_a_finished_apply(db):
    """검토 G6 · G7 — 머리는 같은 새 판에서 적용이 끝난 가장 늦은 final(초안 · 실패는 머리가 아니다)."""
    from datetime import datetime, timedelta, timezone
    u = await _user(db)
    try:
        prior = await _prior(db, u)
        t0 = datetime.now(timezone.utc)
        f1 = await _child(db, u, prior.id, plan_key="1" * 12, job_status="succeeded", at=t0)
        f2 = await _child(db, u, prior.id, plan_key="2" * 12, job_status="succeeded", at=t0 + timedelta(seconds=1))
        await _child(db, u, prior.id, plan_key="3" * 12, state="draft", job_status="succeeded", at=t0 + timedelta(seconds=2))
        await _child(db, u, prior.id, plan_key="4" * 12, job_status="failed", at=t0 + timedelta(seconds=3))
        assert await D.head_of(db, prior.id, "p-x") == f2.id
        kids = (await _call(u, "GET", f"/sessions/{prior.id}/lineage", params={"view": "children"})).json()["data"]["children"]["items"]
        assert [k["plan_key"][0] for k in kids if k["head"]] == ["2"] and f1.id != f2.id
    finally:
        await _drop([u])


async def test_the_whole_lineage_response_keeps_1500_characters(db):
    """검토 D3 · G12 — 응답 전체(요약은 한 단 안 — 들여쓰기가 더 붙는다)로 1,500 자를 잰다 — 앞 세션 다섯 · 거절 낱말이 많아도 넘지 않고 덜었다고
    말한다 · 거절 없는 성공도(앞 세션 다섯이면 1,790 자였다)."""
    u = await _user(db)
    try:
        prior = await _prior(db, u)
        parent = prior.id
        for i in range(5):
            parent = (await _child(db, u, parent, plan_key=f"{i:012d}", project="001a1b41fb98a771916aaf4-long-project-id")).id
        bad = _report(400, 30)
        tgt = await _child(db, u, parent, plan_key="f" * 12, job_status="failed", report=bad, project="001a1b41fb98a771916aaf4-long-project-id")
        lin = (await _call(u, "GET", f"/sessions/{tgt.id}/lineage")).json()["data"]
        assert D.text_len(lin) <= D.SUMMARY_MAX, D.text_len(lin)
        assert lin["summary"]["truncated"] is True and lin["summary"]["refusals"], lin["summary"]
        good = await _child(db, u, parent, plan_key="e" * 12, job_status="succeeded", report={**_report(0, 1), "ok": True, "output_written": True},
                            project="001a1b41fb98a771916aaf4-long-project-id")
        lin2 = (await _call(u, "GET", f"/sessions/{good.id}/lineage")).json()["data"]
        assert D.text_len(lin2) <= D.SUMMARY_MAX, D.text_len(lin2)
        # 보고가 없는 요약도 몫 안(남이 지은 계획의 낱말이 많을 수 있다)
        many = {"parts": [{"pid": i, "action": f"act_{i:04d}"} for i in range(200)]}
        s0 = D.summarize(None, many, plan_key="x" * 12, budget=1500)
        assert D.text_len(s0) <= 1500 and s0["truncated"] is True
    finally:
        await _drop([u])


async def test_plan_inputs_and_cursors_are_bounded(db, monkeypatch):
    """검토 D4 · D7 · D13 · G3 — 계획의 새 판 과제 id 는 과제 id 꼴 · 쪽 커서 상한 · 판 1 계획 + 인클루드 덱은 짓기 전에 422 · 크기를 안 밝힌 파일도
    흘려 쓰는 동안 상한."""
    import io
    u = await _user(db)
    try:
        prior = await _prior(db, u)
        plan = json.loads((EX / "plan.json").read_bytes())
        plan["cad"]["new"]["project_id"] = "x" * 3000
        r = await _derive(u, prior.id, files=_bundle(plan=json.dumps(plan).encode()))
        assert r.status_code == 400 and r.json()["data"]["error"] == "plan_unreadable", r.text
        huge = D._encode_cursor(10 ** 19)
        for view in ("children", "refusals"):
            assert (await _call(u, "GET", f"/sessions/{prior.id}/lineage", params={"view": view, "cursor": huge})).status_code == 400
        inc_prior = await _prior(db, u)
        async with SessionLocal() as db2:
            f = (await db2.execute(select(SessionFile).where(SessionFile.session_id == inc_prior.id, SessionFile.filename == "deck.k"))).scalar_one()
            f.meta = {"includes": ["inc/a.k"]}
            await db2.commit()
        r = await _derive(u, inc_prior.id)
        assert r.status_code == 422 and r.json()["data"]["error"] == "deck_include", r.text
        assert (await db.execute(select(Session).where(Session.derived_from["session_id"].astext == inc_prior.id))).first() is None
        monkeypatch.setattr(settings, "max_upload_mb", 0)
        with pytest.raises(D.DeriveError) as ei:
            await D.derive(db, u, prior.id, D.Part("plan.json", None, io.BytesIO((EX / "plan.json").read_bytes())), [])
        assert ei.value.status == 413 and ei.value.error == "too_large"
    finally:
        await _drop([u])


async def test_json_refs_from_a_non_owner_are_refused_before_any_bundle_file_is_looked_up(db):
    """검토 G4 — 앞 세션 주인 · 묶인 세션의 서비스가 아니면 묶음 파일을 찾기 전에 404(어느 파일이 있나를 알려 주지 않는다)."""
    u, other = await _user(db), await _user(db)
    try:
        prior = await _prior(db, u)
        theirs = await _prior(db, other)
        r = await _call(other, "POST", f"/sessions/{prior.id}/derive", json={"bundle_session_id": theirs.id, "bundle_file_ids": [987654321]})
        assert r.status_code == 404 and r.json()["data"]["detail"] == "세션을 찾을 수 없습니다.", r.text
    finally:
        await _drop([u, other])


async def test_a_gateway_upload_under_carryover_is_not_an_input(db):
    """검토 결정 — 게이트웨이가 carryover/ 접두로 올린 묶음은 종류 carryover — 앞 세션의 deck_ready · 입력 지문이 그대로다."""
    u = await _user(db)
    try:
        prior = await _prior(db, u)
        items = lambda: auto.changes(db, u, since=None, limit=500)
        before = [i for i in (await items())["items"] if i["subject"]["refs"]["dynaforge"] == prior.id][0]
        files = [("files", ("carryover/abc123abc123/fragment_4.k", (EX / "fragment_4.k").read_bytes(), "application/octet-stream")),
                 ("files", ("carryover/abc123abc123/plan.json", (EX / "plan.json").read_bytes(), "application/json"))]
        r = await _call(u, "POST", f"/sessions/{prior.id}/files", files=files)
        assert r.status_code == 201 and {x["kind"] for x in r.json()["data"]} == {"carryover"}, r.text
        after = [i for i in (await items())["items"] if i["subject"]["refs"]["dynaforge"] == prior.id][0]
        assert after["inputs"] == before["inputs"] and after["ready"]["deck_ready"] is True
        r = await _call(u, "POST", f"/sessions/{prior.id}/files", files=[("files", ("sub/extra.k", b"*KEYWORD\n*END\n", "text/plain"))])
        assert r.json()["data"][0]["kind"] == "input"
    finally:
        await _drop([u])


# ── 검토 결정(12-20 · PY 둘째 검토) ────────────────────────────────────────────

async def _user_strip(sid: str, uid: int, model: str, out: str, status: str) -> str:
    """사람이 파생 세션에서 돌린 strip(펼치기 포함) 한 번 — 잡 행 · 산출 파일(성공이면)을 두고 러너가 strip 끝에 부르는 훅(after_job)을 그대로 부른다."""
    import ulid as _ulid
    jid = _ulid.new().str
    async with SessionLocal() as db2:
        s = await db2.get(Session, sid)
        db2.add(Job(id=jid, session_id=sid, user_id=uid, operation="strip", status=status,
                    args={"model": model, "output": out, "keywords": [], "flatten_includes": True}))
        await db2.flush()
        if status == "succeeded":
            body = b"*KEYWORD\n$ user strip\n*END\n"
            rel = f"{s.storage_path}/{out}"
            storage.abs_path(rel).parent.mkdir(parents=True, exist_ok=True)
            storage.abs_path(rel).write_bytes(body)
            db2.add(SessionFile(session_id=sid, filename=out, rel_path=rel, kind="output", size_bytes=len(body), sha256=_sha(body),
                                origin_job_id=jid))
        await db2.commit()
    async with SessionLocal() as db2:
        await D.after_job(db2, jid)
    return jid


async def test_a_user_strip_never_becomes_the_derive_step(db):
    """사용자 결정 12-20 D1 「잡 id 를 적어 그것만」 — 파생 세션에서 사람이 돌린 펼침 strip 은 성공이든 실패든 입력 덱 · 계보 job · 머리 ·
    auto_changes 에 닿지 않는다(세션의 첫 strip + flatten_includes 를 걸음으로 읽어 사람 산출이 입력 덱이 되고, 실패하면 머리를 잃었다)."""
    u = await _user(db)
    try:
        prior = await _prior(db, u)
        got = (await _derive(u, prior.id)).json()["data"]
        await _run_job(got["job_id"])
        sid = got["session_id"]
        async with SessionLocal() as db2:
            out = (await db2.get(Job, got["job_id"])).args["output"]

        async def seen():
            async with SessionLocal() as db2:
                s = await db2.get(Session, sid)
                kinds = {k: f.kind for k, f in (await _files(db2, sid)).items()}
                head = await D.head_of(db2, prior.id, s.derived_from["step_forge_project"])
                items = [i for i in (await auto.changes(db2, u, since=None, limit=500))["items"] if i["subject"]["refs"]["dynaforge"] == sid]
                df = dict(s.derived_from)
            lin = (await _call(u, "GET", f"/sessions/{sid}/lineage")).json()["data"]
            return kinds, head, "flatten_job_id" in df, [x["name"] for x in items[0]["inputs"]], lin["job"], lin["head_session_id"]

        before = await seen()
        assert before[0][out] == "input" and before[1] == sid and before[2] is False and before[3] == [out], before
        assert before[4]["id"] == got["job_id"] and before[5] == sid, before
        await _user_strip(sid, u.id, out, "mine.k", "succeeded")
        after = await seen()
        assert after[0] == {**before[0], "mine.k": "output"} and after[1:] == before[1:], (before, after)
        await _user_strip(sid, u.id, out, "x.k", "failed")
        assert await seen() == after
    finally:
        await _drop([u])


async def test_the_flatten_step_is_the_recorded_job_and_a_same_key_answer_names_the_apply(db, tmp_path):
    """D1 — 인클루드 덱 파생에서 사람이 적용 전에 펼침 strip 을 돌려도 시스템 펼침 잡이 따로 걸리고(derived_from.flatten_job_id) 그 잡만 걸음이다 ·
    러너 훅 · 계보 읽기가 한꺼번에 밀어도 펼침 잡은 하나 · D9 — 같은 열쇠 다시 부르기의 job_id · job_state 는 같은 적용 잡을 말한다(펼침이 실패해도)."""
    import asyncio
    u = await _user(db)
    try:
        d = _include_case(tmp_path)
        prior = await _prior(db, u, files=[("deck.k", (d / "deck.k").read_bytes()), ("inc/part8.k", (d / "inc" / "part8.k").read_bytes())])
        bundle = lambda: _bundle(plan=(d / "plan.json").read_bytes(), files=[(n, (d / n).read_bytes()) for n in COMPANIONS])
        got = (await _derive(u, prior.id, files=bundle())).json()["data"]
        sid, pk = got["session_id"], got["plan_key"]
        mine = await _user_strip(sid, u.id, "deck.k", "mine.k", "succeeded")
        await _run_job(got["job_id"])
        async with SessionLocal() as db2:
            s = await db2.get(Session, sid)
            fj = await D.flatten_job(db2, s)
            assert fj is not None and fj.id != mine and s.derived_from["flatten_job_id"] == fj.id
            assert fj.args == {"model": f"deck_{pk}.k", "output": f"deck_{pk}_flat.k", "keywords": [], "flatten_includes": True}, fj.args
            kinds = {k: f.kind for k, f in (await _files(db2, sid)).items()}
            assert kinds["mine.k"] == "output" and "input" not in kinds.values(), kinds
            # 기록을 지우고 셋이 한꺼번에 밀면 — 세션 행 잠금으로 펼침 잡은 하나
            await db2.execute(delete(Job).where(Job.id == fj.id))
            s.derived_from = {k: v for k, v in s.derived_from.items() if k != "flatten_job_id"}
            await db2.commit()

        async def push():
            async with SessionLocal() as db3:
                await D.after_job_session(db3, await db3.get(Session, sid))

        await asyncio.gather(push(), push(), push())
        async with SessionLocal() as db2:
            sys_jobs = [j for j in (await db2.execute(select(Job).where(Job.session_id == sid, Job.operation == "strip"))).scalars() if j.id != mine]
            fj = await D.flatten_job(db2, await db2.get(Session, sid))
            assert [j.id for j in sys_jobs] == [fj.id], [j.id for j in sys_jobs]
            (await db2.get(Job, fj.id)).status = "failed"
            await db2.commit()
        again = (await _derive(u, prior.id, files=bundle())).json()["data"]
        assert (again["created"], again["job_id"], again["job_state"]) == (False, got["job_id"], "done"), again
        lin = (await _call(u, "GET", f"/sessions/{sid}/lineage")).json()["data"]
        assert lin["job"]["id"] == fj.id and lin["job"]["state"] == "failed" and lin["head_session_id"] is None, lin["job"]
    finally:
        await _drop([u])


@pytest.mark.parametrize("shape", [{"version": "v2"}, {"version": [2]}, {"version": True}, {"version": 2.0}, {"cad": "x"},
                                   {"cad": {"new": "x"}}, {"cad": {"new": [1]}}])
async def test_plan_version_and_cad_of_the_wrong_shape_are_400(db, shape):
    """검토 D6 — 판(정수 · 불 아님) · cad(객체) · cad.new(객체) 꼴이 틀리면 400 plan_unreadable(int() · .get() 이 500 이었다)."""
    u = await _user(db)
    try:
        prior = await _prior(db, u)
        plan = {**json.loads((EX / "plan.json").read_bytes()), **shape}
        r = await _derive(u, prior.id, files=_bundle(plan=json.dumps(plan).encode()))
        assert r.status_code == 400 and r.json()["data"]["error"] == "plan_unreadable", r.text
        assert (await db.execute(select(Session).where(Session.derived_from["session_id"].astext == prior.id))).first() is None
    finally:
        await _drop([u])


async def test_a_head_the_caller_cannot_see_is_null(db, monkeypatch):
    """사용자 결정 12-20 Q-F — 계보의 머리가 부른 사람이 볼 수 없는 세션이면 head_session_id 는 null(범위 밖 형제 id 를 알려 주던 것)."""
    from datetime import datetime, timedelta, timezone
    owner, svc_user = await _user(db), await _user(db)
    try:
        monkeypatch.setattr(settings, "auto_service_emails", svc_user.email)
        prior = await _prior(db, owner, visibility="private", linked_cad={"project_id": "p-x", "revision": None})
        t0 = datetime.now(timezone.utc)
        c1 = await _child(db, owner, prior.id, plan_key="1" * 12, visibility="private", job_status="succeeded", at=t0)
        c2 = await _child(db, owner, prior.id, plan_key="2" * 12, visibility="private", job_status="succeeded", at=t0 + timedelta(seconds=1),
                          linked=False)
        assert await D.head_of(db, prior.id, "p-x") == c2.id
        assert (await _call(svc_user, "GET", f"/sessions/{c1.id}/lineage")).json()["data"]["head_session_id"] is None
        assert (await _call(owner, "GET", f"/sessions/{c1.id}/lineage")).json()["data"]["head_session_id"] == c2.id
    finally:
        await _drop([owner, svc_user])


async def test_the_deck_copy_holds_no_transaction(db, monkeypatch):
    """검토 V30 · D8 — 앞 세션 덱 닫힘을 새 세션에 복사하는 동안 트랜잭션(과 그 잠금)을 쥐지 않는다 — 복사 때마다 그 세션의 트랜잭션 상태를 잰다."""
    import io
    u = await _user(db)
    try:
        prior = await _prior(db, u)
        seen, real = [], shutil.copy2
        plan = (EX / "plan.json").read_bytes()
        async with SessionLocal() as s2:
            def spy(src, dst, *a, **kw):
                seen.append(s2.in_transaction())
                return real(src, dst, *a, **kw)
            monkeypatch.setattr(D.shutil, "copy2", spy)
            parts = [D.Part(n, (EX / n).stat().st_size, io.BytesIO((EX / n).read_bytes())) for n in COMPANIONS]
            got = await D.derive(s2, u, prior.id, D.Part(D.PLAN_NAME, len(plan), io.BytesIO(plan)), parts)
            monkeypatch.undo()
        assert got["created"] is True and seen == [False], seen
    finally:
        await _drop([u])


# ── K5 — 요약 글자 · 거절 쪽 보기 ────────────────────────────────────────────

def _report(n_problems: int, kinds: int, detail_len: int = 160) -> dict:
    probs = [{"pid": 100 + i % 37, "kind": f"kind_{i % kinds:02d}_node_ref", "detail": "가" * detail_len} for i in range(n_problems)]
    return {"format": "dynaforge-carryover-apply", "version": 1, "ok": False, "output_written": False,
            "plan": {"sha256": "a" * 64}, "deck": {"sha256_in": "b" * 64, "sha256_out": None, "includes": None},
            "problems": probs, "warnings": [{"pid": 3, "kind": "transform_axes", "detail": "x"}],
            "shift": None, "parts": [], "added": [], "touches_changed": []}


async def test_k5_summary_keeps_1500_characters_and_folds_refusals_by_word():
    plan = json.loads((EX / "plan.json").read_bytes())
    for n, kinds in ((0, 1), (5, 5), (200, 12), (2000, 53)):
        s = D.summarize(_report(n, kinds) if n else {**_report(0, 1), "ok": True, "output_written": True}, plan, plan_key="60cb4f248a45")
        assert D.text_len(s) <= D.SUMMARY_MAX, (n, kinds, D.text_len(s))
        total = sum(v["count"] for v in s["refusals"].values())
        if n and not s["truncated"]:
            assert total == n
        for v in s["refusals"].values():
            assert len(v["pids"]) <= 5 and v["pids"] == sorted(set(v["pids"]), key=v["pids"].index)
    big = D.summarize(_report(2000, 53), plan, plan_key="60cb4f248a45")
    assert big["truncated"] is True and big["refusals"], "53 낱말은 1,500 자에 다 안 든다 — 잘랐다고 말해야 한다"


async def test_summary_carries_the_rebind_policy_and_counts_only_when_used():
    """RB 보고 칸(policy · rebind[] · shared[] — 이름 확정 12-19) — 기본 정책이고 줄이 없으면 요약에 없고, 쓰면 정책 · 수 · 최대 거리 · 못 잰 수가
    실린다. 그래도 1,500 자를 넘으면 덜고 truncated."""
    plan = json.loads((EX / "plan.json").read_bytes())
    base = {**_report(0, 1), "ok": True, "output_written": True}
    s0 = D.summarize({**base, "policy": {"rebind": "refuse", "shared_nodes": "refuse", "rebind_tol": None}, "rebind": [], "shared": []},
                     plan, plan_key="x" * 12)
    assert not {"policy", "rebind", "shared"} & set(s0), s0
    rb = [{"keyword": "*SET_NODE_LIST", "line": 10, "file": None, "pid": 4, "kind": "node_set", "id": 7, "before": 12, "after": 30,
           "max_mm": 0.61, "tol_mm": 0.99, "refused": []},
          {"keyword": "*BOUNDARY_SPC_NODE", "line": 40, "file": None, "pid": 5, "kind": "node", "id": None, "before": 3, "after": 2,
           "max_mm": 1.4, "tol_mm": 1.0, "refused": [901]}]
    sh = [{"pid": 2, "nodes": 6, "with": ["PID 3"], "neighbours": 40, "inverted": 0, "unchecked": 2, "min_ratio": 0.41}]
    s1 = D.summarize({**base, "policy": {"rebind": "geometric", "shared_nodes": "follow", "rebind_tol": None}, "rebind": rb, "shared": sh},
                     plan, plan_key="x" * 12)
    assert s1["policy"]["rebind"] == "geometric" and s1["rebind"] == {"count": 2, "refused": 1, "max_mm": 1.4}
    assert s1["shared"] == {"count": 1, "unchecked": 2, "min_ratio": 0.41} and s1["truncated"] is False
    tight = D.summarize({**base, "policy": {"rebind": "geometric", "shared_nodes": "follow", "rebind_tol": 2.0}, "rebind": rb, "shared": sh},
                        plan, plan_key="x" * 12, budget=700)
    assert D.text_len(tight) <= 700 and tight["truncated"] is True and "shared" not in tight


async def test_summary_counts_the_inherited_contacts_and_reviews_of_new_parts():
    """added[].contacts(DF-RL3 (e)) — 요약에는 물려받은 수와 review 수만. 조각 없는 새 파트(칸 없음)뿐이면 싣지 않고, 자리가 모자라면 먼저 던다."""
    plan = json.loads((EX / "plan.json").read_bytes())
    pol = {"rebind": "refuse", "shared_nodes": "refuse", "rebind_tol": None, "new_part_contacts": "report"}
    base = {**_report(0, 1), "ok": True, "output_written": True, "policy": pol, "rebind": [], "shared": []}
    c = {"like_pid": 5, "distance": 0.1, "covered_by_all": False, "inherited": [{"from": 3, "to": 41}, {"from": 4, "to": 42}], "inheritable": [],
         "review": [{"what": "cnrb", "id": None, "why": "…"}]}
    rows = [{"name": "A", "pid": 9, "result": "applied", "contacts": c}, {"name": "B", "pid": 10, "result": "applied", "contacts": {**c, "inherited": []}},
            {"name": "C", "result": "skipped", "why": "…"}]
    s = D.summarize({**base, "added": rows}, plan, plan_key="x" * 12)
    assert s["contacts"] == {"inherited": 2, "review": 2} and "policy" not in s, s
    assert "contacts" not in D.summarize({**base, "added": rows[2:]}, plan, plan_key="x" * 12)
    on = D.summarize({**base, "policy": {**pol, "new_part_contacts": "inherit"}, "added": rows}, plan, plan_key="x" * 12)
    assert on["policy"]["new_part_contacts"] == "inherit"
    on = D.summarize({**base, "policy": {**pol, "new_part_velocity": "inherit"}, "added": rows}, plan, plan_key="x" * 12)
    assert on["policy"]["new_part_velocity"] == "inherit"
    tight = D.summarize({**base, "added": rows}, plan, plan_key="x" * 12, budget=400)
    assert "contacts" not in tight and tight["truncated"] is True


async def test_refusal_page_is_20_lines_of_120_characters_with_a_cursor():
    rep = _report(45, 3)
    seen, cur, pages = [], None, 0
    while True:
        p = D.refusal_page(rep, cur)
        assert len(p["items"]) <= 20 and all(len(i["text"]) <= 120 for i in p["items"]) and p["total"] == 45
        seen += p["items"]
        cur, pages = p["next_cursor"], pages + 1
        if cur is None:
            break
    assert pages == 3 and len(seen) == 45 and seen[0]["text"].endswith("…")
    with pytest.raises(D.DeriveError):
        D.refusal_page(rep, "not-a-cursor")
