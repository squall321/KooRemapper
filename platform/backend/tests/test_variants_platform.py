# 일괄 덱 플랫폼 몫(사용자 결정 12-19 E1 · E2 · E3) — 잡 걸기(generated 입력) · 후보를 자식 세션으로(멱등) · 덱에서 변수 후보 읽기(20 줄 쪽)
"""계획 docs/01-plan/features/cad-revision-loop-1212.plan.md §2.5 플랫폼 · VA io_draft(이름 확정 12-19).

op(deck_variants)은 C++ 갈래가 짓는다 — 잡 인자 검증은 그 카탈로그 항목이 합쳐진 뒤에 산다. 여기서는 검증을 대역으로 두고 플랫폼이 쓰는 파일 ·
잡 인자 · 자식 세션 · 후보 줄을 잰다. 러너의 variant 등록은 test_variant_kind 가 잰다.
"""
from __future__ import annotations

import asyncio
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

from app.database import SessionLocal
from app.models import Job, Session, SessionFile, User
from app.modules.auto import services as auto
from app.modules.sessions import variants as V
from app.shared import security, storage

pytestmark = pytest.mark.asyncio(loop_scope="session")
DECK = b"*KEYWORD\n*END\n"
FP = "0123456789ab"
MM = {"parts": [{"pid": 1, "title": "CASE", "elem_class": "shell", "thickness": 0.8,
                 "material": {"mid": 1, "kfile": {"keyword": "*MAT_ELASTIC", "name": "AL6061"}}},
                {"pid": 2, "title": "BOSS", "elem_class": "solid", "thickness": None, "material": {"mid": 2, "kfile": {"keyword": "*MAT_RIGID"}}}],
      "connectivity": {"contact_edges": [{"a": 1, "b": 2, "type": "AUTOMATIC_SURFACE_TO_SURFACE", "title": "case-boss", "fs": 0.2, "cid": 7},
                                         {"a": 2, "b": 1, "type": "AUTOMATIC_SURFACE_TO_SURFACE", "title": "case-boss", "fs": 0.2, "cid": 7},
                                         {"a": 1, "b": 1, "type": "TIED", "title": "glue", "fs": 0.0, "cid": None}]}}


async def _user(db) -> User:
    u = User(email=f"vp_{uuid.uuid4().hex}@kooremapper.test", password_hash=security.hash_password("x"), is_active=True)
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


async def _session(db, u, files, **kw) -> Session:
    sid = uuid.uuid4().hex[:26]
    s = Session(id=sid, user_id=u.id, name=f"vp-{sid[:6]}", storage_path=storage.session_rel_dir(u.id, sid),
                visibility=kw.pop("visibility", "department"), task_key=kw.pop("task_key", "과제-vp"), dev_rev=kw.pop("dev_rev", "dv1"),
                linked_cad=kw.pop("linked_cad", {"project_id": "p-base", "revision": "r1"}))
    db.add(s)
    await db.flush()
    for name, body, kind, meta in files:
        rel = f"{s.storage_path}/{name}"
        p = storage.abs_path(rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(body)
        db.add(SessionFile(session_id=sid, filename=name, rel_path=rel, kind=kind, size_bytes=len(body),
                           sha256=hashlib.sha256(body).hexdigest(), meta=meta))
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


async def _call(u, method, url, **kw):
    from app.main import create_app
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(), raise_app_exceptions=False), base_url="http://t") as c:
        return await c.request(method, f"/api/v1{url}", headers={"authorization": f"Bearer {security.create_access_token(u.id)}"}, **kw)


async def _files(sid) -> dict[str, SessionFile]:
    async with SessionLocal() as db:
        return {f.filename: f for f in (await db.execute(select(SessionFile).where(SessionFile.session_id == sid))).scalars()}


BODY = {"model": "base.k", "variables": [{"name": "case_t", "kind": "deck_param", "target": "pid:1", "param": "shell_t", "bounds": [0.6, 1.2]}],
        "candidates": [{"values": {"case_t": 0.7}}, {"values": {"case_t": 0.9}}]}


# ── E2 — 잡 걸기 ─────────────────────────────────────────────────────────

async def test_submit_writes_generated_inputs_once_and_queues_a_deck_variants_job(db, monkeypatch):
    u, other = await _user(db), await _user(db)
    try:
        seen = []
        monkeypatch.setattr(V.catalog, "validate_args", lambda op, args: seen.append((op, dict(args))) or [])
        s = await _session(db, u, [("base.k", DECK, "input", {"includes": []}), ("basis/rib.json", b"{}", "input", None)])
        r = await _call(u, "POST", f"/sessions/{s.id}/variants", json={**BODY, "bases": ["basis/rib.json"]})
        assert r.status_code == 201, r.text
        job = r.json()["data"]
        assert job["operation"] == "deck_variants" and job["status"] == "queued"
        key = hashlib.sha256(V._canon({**BODY, "bases": ["basis/rib.json"]})).hexdigest()[:12]
        args = job["args"]
        assert args == {"model": "base.k", "variables": f"variants/_in/{key}/variables.json", "candidates": f"variants/_in/{key}/candidates.json",
                        "output": "variants", "bases": ["basis/rib.json"]}, args
        assert seen[-1][0] == "deck_variants"
        fs = await _files(s.id)
        for n, want in (("variables.json", BODY["variables"]), ("candidates.json", BODY["candidates"])):
            row = fs[f"variants/_in/{key}/{n}"]
            assert row.kind == "generated" and json.loads(storage.abs_path(row.rel_path).read_bytes()) == want
        # 같은 본문 — 같은 자리 · 행이 늘지 않는다 · 잡은 하나 더
        r2 = await _call(u, "POST", f"/sessions/{s.id}/variants", json={**BODY, "bases": ["basis/rib.json"]})
        assert r2.status_code == 201 and r2.json()["data"]["args"] == args and r2.json()["data"]["id"] != job["id"]
        assert len([k for k in await _files(s.id) if k.startswith("variants/_in/")]) == 2
        # 입력 지문은 그대로(generated 는 auto_changes 입력이 아니다)
        items = [i for i in (await auto.changes(db, u, since=None, limit=500))["items"] if i["subject"]["refs"]["dynaforge"] == s.id]
        assert sorted(x["name"] for x in items[0]["inputs"]) == ["base.k", "basis/rib.json"]
        # 거절 — 없는 덱 · 없는 기저 · 남의 세션 · 모르는 칸 · 검증 실패
        assert (await _call(u, "POST", f"/sessions/{s.id}/variants", json={**BODY, "model": "nope.k"})).status_code == 422
        assert (await _call(u, "POST", f"/sessions/{s.id}/variants", json={**BODY, "bases": ["nope.json"]})).status_code == 422
        assert (await _call(other, "POST", f"/sessions/{s.id}/variants", json=BODY)).status_code == 404
        assert (await _call(u, "POST", f"/sessions/{s.id}/variants", json={**BODY, "extra": 1})).status_code == 422
        monkeypatch.setattr(V.catalog, "validate_args", lambda op, args: ["candidates: 모르는 칸"])
        bad = await _call(u, "POST", f"/sessions/{s.id}/variants", json=BODY)
        assert bad.status_code == 422 and bad.json()["data"]["error"] == "bad_args"
    finally:
        await _drop([u, other])


async def test_an_include_deck_is_flattened_by_the_op(db, monkeypatch):
    u = await _user(db)
    try:
        monkeypatch.setattr(V.catalog, "validate_args", lambda op, args: [])
        s = await _session(db, u, [("base.k", DECK, "input", {"includes": ["inc/a.k"]}), ("inc/a.k", DECK, "input", None)])
        r = await _call(u, "POST", f"/sessions/{s.id}/variants", json=BODY)
        assert r.status_code == 201 and r.json()["data"]["args"]["flatten_includes"] is True, r.text
    finally:
        await _drop([u])


# ── E1 — 후보를 자식 세션으로 ─────────────────────────────────────────────────

async def test_promote_builds_one_child_session_per_fingerprint(db):
    u, other = await _user(db), await _user(db)
    try:
        vname = f"variants/a1b2c3d4e5f6/{FP}.k"
        base = await _session(db, u, [("base.k", DECK, "input", None), (vname, DECK + b"$ v\n", "variant", {"includes": [], "nodes": 0}),
                                      ("variants/a1b2c3d4e5f6/inc.k", DECK, "variant", {"includes": ["x.k"]}),
                                      ("variants/a1b2c3d4e5f6/ba9876543210.k", DECK + b"$ w\n", "variant", {"includes": []}),
                                      ("out.k", DECK, "output", None)])
        fs = await _files(base.id)
        r = await _call(u, "POST", f"/sessions/{base.id}/variants/{fs[vname].id}/promote", json={})
        assert r.status_code == 201, r.text
        got = r.json()["data"]
        assert got["created"] is True and got["fingerprint"] == FP
        async with SessionLocal() as db2:
            child = await db2.get(Session, got["session_id"])
            assert (child.user_id, child.visibility, child.task_key, child.dev_rev) == (u.id, "department", "과제-vp", "dv1")
            d = child.derived_from
            assert (d["session_id"], d["plan_key"], d["step_forge_project"], d["state"], d["by"]) == (base.id, FP, "p-base", "final", u.email)
            assert d["kind"] == "variant"
            assert child.linked_cad == {"project_id": "p-base", "revision": "r1"}      # 기준 세션의 연결을 물려받는다(검토 D1)
        kids = (await _call(u, "GET", f"/sessions/{base.id}/lineage?view=children")).json()["data"]["children"]["items"]
        assert [(k["session_id"], k["kind"]) for k in kids] == [(got["session_id"], "variant")]
        cf = await _files(got["session_id"])
        assert list(cf) == [f"{FP}.k"] and cf[f"{FP}.k"].kind == "input" and cf[f"{FP}.k"].sha256 == fs[vname].sha256
        assert storage.abs_path(cf[f"{FP}.k"].rel_path).read_bytes() == DECK + b"$ v\n"
        # 같은 값 지문 — 처음 자식 세션(동시에 둘이 와도 하나)
        r1, r2 = await asyncio.gather(_call(u, "POST", f"/sessions/{base.id}/variants/{fs[vname].id}/promote", json={"name": "다른 이름"}),
                                      _call(u, "POST", f"/sessions/{base.id}/variants/{fs[vname].id}/promote"))
        assert [x.status_code for x in (r1, r2)] == [200, 200] and {x.json()["data"]["session_id"] for x in (r1, r2)} == {got["session_id"]}
        # 새 값 지문을 둘이 한꺼번에 — 하나만 짓는다
        other_v = fs["variants/a1b2c3d4e5f6/ba9876543210.k"].id
        c1, c2 = await asyncio.gather(_call(u, "POST", f"/sessions/{base.id}/variants/{other_v}/promote"),
                                      _call(u, "POST", f"/sessions/{base.id}/variants/{other_v}/promote"))
        assert sorted(x.status_code for x in (c1, c2)) == [200, 201] and c1.json()["data"]["session_id"] == c2.json()["data"]["session_id"]
        second = c1.json()["data"]["session_id"]
        # 계보 — 자식은 적용 잡 · 요약이 없고, 기준 세션의 파생 목록에 선다
        lin = (await _call(u, "GET", f"/sessions/{got['session_id']}/lineage")).json()["data"]
        assert lin["derived_from"]["plan_key"] == FP and lin["job"] is None and lin["summary"] is None and lin["head_session_id"] is None
        kids = (await _call(u, "GET", f"/sessions/{base.id}/lineage", params={"view": "children"})).json()["data"]["children"]
        assert sorted((k["session_id"], k["job_state"], k["head"]) for k in kids["items"]) == sorted(
            [(got["session_id"], None, False), (second, None, False)])
        # auto_changes 에 한 줄 — 입력 덱 하나 · 계보 칸
        items = [i for i in (await auto.changes(db, u, since=None, limit=500))["items"] if i["subject"]["refs"]["dynaforge"] == got["session_id"]]
        assert items[0]["ready"] == {"deck_ready": True, "final": True, "main_deck": items[0]["inputs"][0]["name"]} and items[0]["lineage"]["plan_key"] == FP
        # 거절 — variant 가 아닌 파일 · 기준 세션에 없는 인클루드를 가리키는 후보 · 남의 세션
        assert (await _call(u, "POST", f"/sessions/{base.id}/variants/{fs['out.k'].id}/promote")).status_code == 404
        inc = await _call(u, "POST", f"/sessions/{base.id}/variants/{fs['variants/a1b2c3d4e5f6/inc.k'].id}/promote")
        assert inc.status_code == 409 and inc.json()["data"]["includes"] == [{"relpath": "x.k", "why": "missing"}], inc.text
        assert (await _call(other, "POST", f"/sessions/{base.id}/variants/{fs[vname].id}/promote")).status_code == 404
    finally:
        await _drop([u, other])


# ── E3 — 변수 후보 읽기 ─────────────────────────────────────────────────────

async def test_candidates_come_from_the_upload_meta_in_pages_of_twenty(db):
    u, other = await _user(db), await _user(db)
    try:
        many = {"parts": [{"pid": i, "title": f"P{i}", "elem_class": "shell", "thickness": 1.0, "material": {"mid": i}} for i in range(1, 9)],
                "connectivity": {"contact_edges": []}}
        s = await _session(db, u, [("a.k", DECK, "input", {"modelmeta": MM}), ("b.k", DECK, "input", {"modelmeta": many}),
                                   ("c.k", DECK, "input", {"nodes": 1})], visibility="private")
        fs = await _files(s.id)
        r = await _call(u, "GET", f"/sessions/{s.id}/files/{fs['a.k'].id}/variant-candidates")
        assert r.status_code == 200, r.text
        got = r.json()["data"]
        rows = got["items"]
        # 묶음(TIED) 접촉은 마찰 후보가 아니다(검토 D12)
        assert [(x["param"], x["target"]) for x in rows] == [
            ("shell_t", "pid:1"), ("friction", "contact:id:7"), ("mat", "pid:1"), ("mat", "pid:2"),
            ("move", "pid:1"), ("move", "pid:2"), ("add_mass", "pid:1"), ("add_mass", "pid:2")]
        assert rows[0] == {"name": "shell_t_pid_1", "kind": "deck_param", "target": "pid:1", "param": "shell_t", "unit": None, "baseline": 0.8,
                           "title": "CASE"}
        assert (rows[1]["baseline"], rows[1]["unit"], rows[2]["baseline"], rows[3]["baseline"]) == (0.2, "-", "AL6061", "*MAT_RIGID")
        assert all(len(x["name"]) <= 40 and x["name"] == x["name"].lower() for x in rows) and got["next_cursor"] is None
        # 쪽 — 8 파트 × (shell_t · mat · move · add_mass) = 32 줄 → 20 + 12
        p1 = (await _call(u, "GET", f"/sessions/{s.id}/files/{fs['b.k'].id}/variant-candidates")).json()["data"]
        p2 = (await _call(u, "GET", f"/sessions/{s.id}/files/{fs['b.k'].id}/variant-candidates",
                          params={"cursor": p1["next_cursor"]})).json()["data"]
        assert (len(p1["items"]), p1["total"], len(p2["items"]), p2["next_cursor"]) == (20, 32, 12, None)
        assert (await _call(u, "GET", f"/sessions/{s.id}/files/{fs['c.k'].id}/variant-candidates")).json()["data"]["error"] == "no_modelmeta"
        assert (await _call(other, "GET", f"/sessions/{s.id}/files/{fs['a.k'].id}/variant-candidates")).status_code == 404
        assert (await _call(u, "GET", f"/sessions/{s.id}/files/{fs['b.k'].id}/variant-candidates", params={"cursor": "x"})).status_code == 400
        huge = V._cursor(10 ** 19)                       # 커서 상한(검토 D7 — SQL OFFSET 에 닿으면 500 이던 꼴)
        assert (await _call(u, "GET", f"/sessions/{s.id}/files/{fs['b.k'].id}/variant-candidates", params={"cursor": huge})).status_code == 400
        # 이름 겹침 풀기 — 제목이 같은 꼴로 줄어드는 접촉 둘
        clash = {"parts": [], "connectivity": {"contact_edges": [{"type": "AUTOMATIC", "title": "case-boss", "fs": 0.1, "cid": None},
                                                                  {"type": "AUTOMATIC", "title": "case boss", "fs": 0.2, "cid": None}]}}
        names = [r["name"] for r in V.candidate_rows(clash)]
        assert names == ["friction_case_boss", "friction_case_boss_2"], names
    finally:
        await _drop([u, other])


async def test_an_include_candidate_is_flattened_into_the_child_input_deck(db):
    """인클루드가 남은 후보(묶음 B 와 같은 펼치기) — 후보 덱과 기준 세션의 인클루드는 carryover, 펼침 잡이 끝나면 펼친 덱이 자식의 입력 덱이다.
    펼치기만 strip 을 받는 바이너리(RD 갈래)에서만 끝까지 잰다 — 옛 바이너리면 펼침 잡이 실패하고 입력 덱이 서지 않는다."""
    from test_derive_carryover import _flatten_supported
    from app.modules.sessions import derive as D
    from app.worker.runner_loop import _execute
    u = await _user(db)
    try:
        cand = b"*KEYWORD\n*NODE\n       1       0.0       0.0       0.0\n*INCLUDE\ninc/a.k\n*END\n"
        inc = b"*KEYWORD\n*NODE\n       2       1.0       0.0       0.0\n*END\n"
        base = await _session(db, u, [("base.k", DECK, "input", None), ("inc/a.k", inc, "input", None),
                                      (f"variants/a1b2c3d4e5f6/{FP}.k", cand, "variant", {"includes": ["inc/a.k"]})])
        fid = (await _files(base.id))[f"variants/a1b2c3d4e5f6/{FP}.k"].id
        r = await _call(u, "POST", f"/sessions/{base.id}/variants/{fid}/promote")
        assert r.status_code == 201, r.text
        sid = r.json()["data"]["session_id"]
        cf = await _files(sid)
        assert {k: f.kind for k, f in cf.items()} == {f"{FP}.k": "carryover", "inc/a.k": "carryover"}
        async with SessionLocal() as db2:
            fj = await D.flatten_job(db2, await db2.get(Session, sid))
            assert fj.args == {"model": f"{FP}.k", "output": f"{FP}_flat.k", "keywords": [], "flatten_includes": True}
        lin = (await _call(u, "GET", f"/sessions/{sid}/lineage")).json()["data"]
        assert lin["job"]["state"] == "queued" and lin["summary"] is None and lin["head_session_id"] is None
        await _execute(fj.id)
        cf = await _files(sid)
        if not _flatten_supported():
            assert "input" not in {f.kind for f in cf.values()}
            pytest.skip("펼치기만 strip 이 없는 바이너리 — 실패 갈래까지만 쟀다")
        assert cf[f"{FP}_flat.k"].kind == "input" and cf[f"{FP}.k"].kind == "carryover"
        flat = storage.abs_path(cf[f"{FP}_flat.k"].rel_path).read_bytes()
        assert b"*INCLUDE" not in flat and b"       2       1.0" in flat
        # 펼침이 끝나도 후보를 올린 자식은 계보의 머리가 아니다(머리는 이월 파생만 — 검토 V17')
        lin = (await _call(u, "GET", f"/sessions/{sid}/lineage")).json()["data"]
        assert lin["job"]["state"] == "done" and lin["head_session_id"] is None, lin
    finally:
        await _drop([u])


async def test_promote_returns_the_first_child_for_the_same_deck_and_inherits_the_cad_link(db):
    """같은 덱(같은 값 지문 · 같은 덱 sha256)이면 일괄이 달라도 처음 자식 세션(사용자 결정 12-20 Q-A (나)) · 바이트가 다르면 새 자식 · 자식은 기준
    세션의 linked_cad 를 물려받는다(검토 D1) · 다른 세션의 파일 id 로는 못 올린다(V2)."""
    u = await _user(db)
    try:
        a, b, c = f"variants/aaaaaaaaaaaa/{FP}.k", f"variants/bbbbbbbbbbbb/{FP}.k", f"variants/dddddddddddd/{FP}.k"
        base = await _session(db, u, [("base.k", DECK, "input", None), (a, DECK + b"$ a\n", "variant", {"includes": []}),
                                      (b, DECK + b"$ b\n", "variant", {"includes": []}), (c, DECK + b"$ a\n", "variant", {"includes": []})])
        other = await _session(db, u, [(f"variants/cccccccccccc/{FP}.k", DECK, "variant", {"includes": []})])
        fs = await _files(base.id)
        ra = (await _call(u, "POST", f"/sessions/{base.id}/variants/{fs[a].id}/promote")).json()["data"]
        rb = (await _call(u, "POST", f"/sessions/{base.id}/variants/{fs[b].id}/promote")).json()["data"]
        assert ra["created"] is True and rb["created"] is True and ra["session_id"] != rb["session_id"], (ra, rb)
        again = await _call(u, "POST", f"/sessions/{base.id}/variants/{fs[a].id}/promote")
        assert again.status_code == 200 and again.json()["data"]["session_id"] == ra["session_id"]
        same = await _call(u, "POST", f"/sessions/{base.id}/variants/{fs[c].id}/promote")          # 다른 일괄 · 같은 바이트
        assert same.status_code == 200 and same.json()["data"] == {"session_id": ra["session_id"], "created": False, "fingerprint": FP}
        async with SessionLocal() as db2:
            child = await db2.get(Session, ra["session_id"])
            assert child.linked_cad == {"project_id": "p-base", "revision": "r1"}
        items = [i for i in (await auto.changes(db, u, since=None, limit=500))["items"] if i["subject"]["refs"]["dynaforge"] == ra["session_id"]]
        assert items[0]["links"] == {"step_forge": "p-base"}
        ofs = await _files(other.id)
        r = await _call(u, "POST", f"/sessions/{base.id}/variants/{ofs[f'variants/cccccccccccc/{FP}.k'].id}/promote")
        assert r.status_code == 404, r.text
    finally:
        await _drop([u])


async def test_submit_takes_a_lock_and_refuses_more_than_20_gb_of_candidate_decks(db, monkeypatch):
    """같은 본문 둘이 한꺼번에 — generated 행이 겹치지 않고 다음 제출도 산다(검토 D5) · 덱 크기 × 후보 수가 20 GB 를 넘으면 413(후보 1,000 상한은 그대로)."""
    u = await _user(db)
    try:
        monkeypatch.setattr(V.catalog, "validate_args", lambda op, args: [])
        s = await _session(db, u, [("base.k", DECK, "input", {"includes": []})])
        r1, r2 = await asyncio.gather(_call(u, "POST", f"/sessions/{s.id}/variants", json=BODY),
                                      _call(u, "POST", f"/sessions/{s.id}/variants", json=BODY))
        assert (r1.status_code, r2.status_code) == (201, 201), (r1.text, r2.text)
        assert len([k for k in await _files(s.id) if k.startswith("variants/_in/")]) == 2
        assert (await _call(u, "POST", f"/sessions/{s.id}/variants", json=BODY)).status_code == 201
        async with SessionLocal() as db2:
            row = (await db2.execute(select(SessionFile).where(SessionFile.session_id == s.id, SessionFile.filename == "base.k"))).scalar_one()
            row.size_bytes = 30 * 1024 ** 3 // 2
            await db2.commit()
        big = await _call(u, "POST", f"/sessions/{s.id}/variants", json=BODY)          # 15 GB × 후보 둘 = 30 GB
        assert big.status_code == 413 and big.json()["data"]["error"] == "too_large" and big.json()["data"]["total_limit"] == 20 * 1024 ** 3
    finally:
        await _drop([u])


async def test_bonding_contacts_are_never_friction_candidates():
    """사용자 결정 12-20 Q-B — TIED 계열 · SPOTWELD · SPOTWELD_WITH_TORSION 은 마찰 후보가 아니다(deck_variants 의 friction_tied 와 같은 잣대 —
    하나라도 후보로 들면 일괄 전체가 거절됐다) · TIEBREAK 는 끊긴 뒤 마찰을 쓰므로 받는다."""
    edges = [{"type": t, "title": f"c{i}", "fs": 0.1, "cid": i} for i, t in enumerate(
        ["TIED_SURFACE_TO_SURFACE", "SPOTWELD", "SPOTWELD_WITH_TORSION", "TIED_SHELL_EDGE_TO_SURFACE_OFFSET", "spotweld",
         "TIEBREAK_SURFACE_TO_SURFACE", "AUTOMATIC_SURFACE_TO_SURFACE_TIEBREAK", "AUTOMATIC_SINGLE_SURFACE"], start=1)]
    rows = V.candidate_rows({"parts": [], "connectivity": {"contact_edges": edges}})
    assert [r["target"] for r in rows] == ["contact:id:6", "contact:id:7", "contact:id:8"], rows


async def test_the_20_gb_cap_weighs_the_include_closure(db, monkeypatch):
    """사용자 결정 12-20 Q-C — 인클루드 덱이면 후보 덱은 닫힘을 펼친 한 파일이라 상한은 닫힘 합 × 후보 수로 잰다(주 덱만 재어 인클루드 2 GB ×
    후보 100 이 지났다). 인클루드는 경로 다음 이름으로 맞춘다(include_status 와 같다)."""
    u = await _user(db)
    try:
        monkeypatch.setattr(V.catalog, "validate_args", lambda op, args: [])
        s = await _session(db, u, [("base.k", DECK, "input", {"includes": ["inc/big.k", "../lib/small.k"]}), ("inc/big.k", DECK, "input", None),
                                   ("small.k", DECK, "input", None)])
        assert (await _call(u, "POST", f"/sessions/{s.id}/variants", json=BODY)).status_code == 201
        async with SessionLocal() as db2:
            rows = {f.filename: f for f in (await db2.execute(select(SessionFile).where(SessionFile.session_id == s.id))).scalars()}
            rows["inc/big.k"].size_bytes = 8 * 1024 ** 3
            rows["small.k"].size_bytes = 2 * 1024 ** 3 + 1
            await db2.commit()
        big = await _call(u, "POST", f"/sessions/{s.id}/variants", json=BODY)              # (주 덱 + 8 GB + 2 GB) × 후보 둘 > 20 GB
        assert big.status_code == 413, big.text
        assert big.json()["data"]["total_bytes"] == (len(DECK) + 8 * 1024 ** 3 + 2 * 1024 ** 3 + 1) * 2, big.json()["data"]
    finally:
        await _drop([u])


async def test_a_user_strip_in_a_child_session_is_not_a_derive_step(db):
    """사용자 결정 12-20 D1 — 후보를 올린 자식 세션에서 사람이 돌린 펼침 strip 은 입력 덱 · 계보 job · auto_changes 에 닿지 않는다 · 인클루드 후보의
    시스템 펼침 잡은 derived_from.flatten_job_id 로 적힌다."""
    from test_derive_carryover import _user_strip
    from app.modules.sessions import derive as D
    u = await _user(db)
    try:
        cand = b"*KEYWORD\n*INCLUDE\ninc/a.k\n*END\n"
        base = await _session(db, u, [("base.k", DECK, "input", None), ("inc/a.k", DECK, "input", None),
                                      (f"variants/a1b2c3d4e5f6/{FP}.k", DECK + b"$ v\n", "variant", {"includes": []}),
                                      ("variants/a1b2c3d4e5f6/ba9876543210.k", cand, "variant", {"includes": ["inc/a.k"]})])
        fs = await _files(base.id)
        sid = (await _call(u, "POST", f"/sessions/{base.id}/variants/{fs[f'variants/a1b2c3d4e5f6/{FP}.k'].id}/promote")).json()["data"]["session_id"]
        await _user_strip(sid, u.id, f"{FP}.k", "mine.k", "succeeded")
        assert {k: f.kind for k, f in (await _files(sid)).items()} == {f"{FP}.k": "input", "mine.k": "output"}
        lin = (await _call(u, "GET", f"/sessions/{sid}/lineage")).json()["data"]
        assert lin["job"] is None and "flatten_job_id" not in lin["derived_from"], lin
        items = [i for i in (await auto.changes(db, u, since=None, limit=500))["items"] if i["subject"]["refs"]["dynaforge"] == sid]
        assert [x["name"] for x in items[0]["inputs"]] == [f"{FP}.k"]
        inc_sid = (await _call(u, "POST", f"/sessions/{base.id}/variants/{fs['variants/a1b2c3d4e5f6/ba9876543210.k'].id}/promote")).json()["data"]["session_id"]
        mine = await _user_strip(inc_sid, u.id, "ba9876543210.k", "mine.k", "succeeded")
        async with SessionLocal() as db2:
            child = await db2.get(Session, inc_sid)
            fj = await D.flatten_job(db2, child)
            assert fj is not None and fj.id != mine and child.derived_from["flatten_job_id"] == fj.id
        kinds = {k: f.kind for k, f in (await _files(inc_sid)).items()}
        assert kinds["mine.k"] == "output" and "input" not in kinds.values(), kinds
    finally:
        await _drop([u])
