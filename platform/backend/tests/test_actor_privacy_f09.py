# F-09 — 로그인한 누구나 남이 확정한 개정의 이메일 · 메모를 읽던 것을 막았는지 본다(본인 · 시스템 관리자만 그대로, 남은 이름 · 가린 이메일)
"""corelink-src08-11 계획의 「다음 판 목록」(F-09 — SRC-09 전부터). 개정은 로그인한 누구나 읽는 공용 축이라, 판을 확정한 사람의
이메일(`decided_by`)과 판의 메모(`note`)가 개정 줄 · 비교 · 객체 보기로 그대로 새었다. 이제 본인 · 시스템 관리자는 그대로, 그 밖에는
이름(display_name) · 없으면 가린 이메일(`k***@도메인`)이고, 메모는 쓴 사람 · 시스템 관리자만 본다. 공유 DB 라 이 시험의 행만 만들고 치운다.
코어 다리의 사람 선(리포트 주인 · 같은 소속 읽기)은 `test_cae_bridges.py` 의 같은 이름 절에서 잰다.
"""
from __future__ import annotations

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
from app.models import ImpactReport, OntoObject, OntoRelation, Session, User
from app.modules.ontology import routes as onto_routes
from app.modules.ontology import services as onto
from app.runner import sp_core
from app.shared import security, storage
from app.shared.identity import mask_email, sees_full, shown_names

pytestmark = pytest.mark.asyncio(loop_scope="session")
NAME = "김해석"
MEMO = "고객 일정 때문에 dv1 로 — 내부 메모"


async def test_mask_email_keeps_only_the_first_letter_and_the_domain():
    assert mask_email("koopark@example.com") == "k***@example.com"
    assert mask_email(" A@x.org ") == "A***@x.org"
    assert mask_email("legacy-name") == "l***" and mask_email("") == "" and mask_email(None) == ""


async def _user(db, *, name: str | None = None, admin: bool = False) -> User:
    u = User(email=f"f09_{uuid.uuid4().hex[:10]}@kooremapper.test", password_hash=security.hash_password("x"),
             display_name=name, is_active=True, is_system_admin=admin)
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


@pytest.fixture
async def world(db):
    """판을 확정한 사람(이름 있음) · 남(같은 회사 다른 사람) · 시스템 관리자 · 과제 하나와 그 판 dv1(메모 달림)."""
    tag = uuid.uuid4().hex[:10]
    task = f"F09-{tag}"
    owner = await _user(db, name=NAME)
    other = await _user(db)
    admin = await _user(db, admin=True)
    sid = uuid.uuid4().hex[:26]
    db.add(Session(id=sid, user_id=owner.id, name="f09", storage_path=storage.session_rel_dir(owner.id, sid)))
    await db.flush()
    rid = uuid.uuid4().hex[:26].upper()
    db.add(ImpactReport(id=rid, session_id=sid, user_id=owner.id, kind="sphere", n_cases=0, eng_meta={}))
    await db.commit()
    await sp_core.save_rows(db, onto.TYPE_TASK, [{"key": task, "label": f"과제 {task}", "status": "active",
                                                   "updated_at": "T1", "properties": {}}])
    await db.commit()
    try:
        yield {"task": task, "rev": f"{task}@dv1", "rid": rid, "owner": owner, "other": other, "admin": admin}
    finally:
        async with SessionLocal() as x:
            await x.execute(delete(OntoRelation).where(OntoRelation.src_type == onto.TYPE_REPORT, OntoRelation.src_key == rid))
            await x.execute(delete(OntoRelation).where(OntoRelation.src_key.like(f"{task}@%")))
            await x.execute(delete(OntoRelation).where(OntoRelation.dst_key.like(f"{task}@%")))
            await x.execute(delete(OntoObject).where(OntoObject.key.like(f"{task}@%")))
            await x.execute(delete(OntoObject).where(OntoObject.key == task))
            await x.execute(delete(ImpactReport).where(ImpactReport.id == rid))
            await x.execute(delete(Session).where(Session.id == sid))
            await x.execute(delete(User).where(User.id.in_([owner.id, other.id, admin.id])))
            await x.commit()
        shutil.rmtree(storage.session_abs_dir(owner.id, sid), ignore_errors=True)


def _app():
    from app.main import create_app
    app = create_app()
    app.dependency_overrides[onto_routes.require_ontology] = lambda: {"enabled": True, "reason": None}
    return app


async def _as(app, user: User, method: str, path: str, **kw):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                                 base_url="http://test") as c:
        return await c.request(method, f"/api/v1{path}", **kw,
                               headers={"authorization": f"Bearer {security.create_access_token(user.id)}"})


async def _confirm(app, w):
    r = await _as(app, w["owner"], "PUT", f"/reports/{w['rid']}/revision",
                  json={"task_key": w["task"], "code": "dv1", "note": MEMO})
    assert r.status_code == 200, r.text


async def test_revision_lines_show_the_decider_only_to_themselves_and_an_admin(world):
    w, app = world, _app()
    await _confirm(app, w)
    email = w["owner"].email
    for path in (f"/ontology/tasks/{w['task']}/revisions", f"/ontology/tasks/{w['task']}/compare"):
        seen = {}
        for who in ("owner", "other", "admin"):
            r = await _as(app, w[who], "GET", path)
            assert r.status_code == 200, r.text
            rev = next(x for x in r.json()["data"]["revisions"] if x["key"] == w["rev"])
            seen[who] = rev["decided_by"]
        assert seen == {"owner": email, "other": NAME, "admin": email}, (path, seen)
        r = await _as(app, w["other"], "GET", path)
        assert email not in r.text, f"{path} — 남의 응답 어디에도 이메일이 없어야 한다"


async def test_without_a_display_name_the_other_sees_a_masked_email(world, db):
    w, app = world, _app()
    await _confirm(app, w)
    for name in (None, "  ", "someone@elsewhere.test"):          # 이름 없음 · 빈칸 · 이메일 꼴 이름 — 모두 가린 이메일
        async with SessionLocal() as x:
            u = await x.get(User, w["owner"].id)
            u.display_name = name
            await x.commit()
        r = await _as(app, w["other"], "GET", f"/ontology/tasks/{w['task']}/revisions")
        rev = next(x for x in r.json()["data"]["revisions"] if x["key"] == w["rev"])
        assert rev["decided_by"] == mask_email(w["owner"].email) and "***@kooremapper.test" in rev["decided_by"], (name, rev)
        assert w["owner"].email not in r.text and (name is None or name.strip() == "" or name not in r.text)


async def test_the_revision_object_hides_the_memo_from_others(world):
    w, app = world, _app()
    await _confirm(app, w)
    path = f"/ontology/objects/{onto.TYPE_REVISION}/{w['rev']}"
    got = {}
    for who in ("owner", "other", "admin"):
        r = await _as(app, w[who], "GET", path)
        assert r.status_code == 200, r.text
        got[who] = r.json()["data"]["object"]["properties"]
    for who in ("owner", "admin"):
        assert got[who]["decided_by"] == w["owner"].email and got[who]["note"] == MEMO and "note_hidden" not in got[who]
    assert got["other"]["decided_by"] == NAME and "note" not in got["other"] and got["other"]["note_hidden"] is True
    r = await _as(app, w["other"], "GET", path)
    assert MEMO not in r.text and w["owner"].email not in r.text


async def test_a_second_confirmer_without_a_memo_does_not_see_the_first_memo(world, db):
    """검토 재현 — A(판을 처음 확정한 사람)가 메모를 달고, B 가 제 리포트를 같은 판에 메모 없이 확정한다. 판의 `decided_by` 는 B 가
    되지만 메모는 A 의 것이 남는다 — 메모는 쓴 사람(`note_by` = A) · 시스템 관리자만 본다. 예전엔 `decided_by` 로 가려 B 에게 A 의
    메모가 보였다(F-09 검토)."""
    w, app = world, _app()
    b = w["other"]
    sid = uuid.uuid4().hex[:26]
    db.add(Session(id=sid, user_id=b.id, name="f09b", storage_path=storage.session_rel_dir(b.id, sid)))
    await db.flush()
    rid_b = uuid.uuid4().hex[:26].upper()
    db.add(ImpactReport(id=rid_b, session_id=sid, user_id=b.id, kind="sphere", n_cases=0, eng_meta={}))
    await db.commit()
    try:
        await _confirm(app, w)
        r = await _as(app, b, "PUT", f"/reports/{rid_b}/revision", json={"task_key": w["task"], "code": "dv1"})
        assert r.status_code == 200, r.text
        path = f"/ontology/objects/{onto.TYPE_REVISION}/{w['rev']}"
        got = {}
        for who in ("owner", "other", "admin"):
            r = await _as(app, w[who], "GET", path)
            assert r.status_code == 200, r.text
            got[who] = r.json()["data"]["object"]["properties"]
        assert got["admin"]["decided_by"] == b.email, "둘째 확정이 decided_by 를 B 로 바꾼다(이 시험의 전제)"
        assert got["other"]["decided_by"] == b.email, "B 는 자기 이메일을 그대로 본다"
        assert "note" not in got["other"] and got["other"]["note_hidden"] is True, got["other"]
        assert got["other"]["note_by"] == NAME, "메모를 쓴 사람은 B 에게 이름 · 가린 이메일이다"
        for who in ("owner", "admin"):
            assert got[who]["note"] == MEMO and "note_hidden" not in got[who], (who, got[who])
            assert got[who]["note_by"] == w["owner"].email, (who, got[who])
        r = await _as(app, b, "GET", path)
        assert MEMO not in r.text and w["owner"].email not in r.text
    finally:
        async with SessionLocal() as x:
            await x.execute(delete(OntoRelation).where(OntoRelation.src_key == rid_b))
            await x.execute(delete(ImpactReport).where(ImpactReport.id == rid_b))
            await x.execute(delete(Session).where(Session.id == sid))
            await x.commit()
        shutil.rmtree(storage.session_abs_dir(b.id, sid), ignore_errors=True)


async def test_a_memo_without_its_writer_is_shown_only_to_an_admin(world, db):
    """옛 행 — 메모는 있는데 쓴 사람(`note_by`)이 안 적혔다(이 칸을 두기 전에 쓴 것). 누가 썼는지 몰라 확정한 사람에게도 가리고 시스템
    관리자만 본다."""
    w, app = world, _app()
    await _confirm(app, w)
    async with SessionLocal() as x:
        rev = (await x.execute(select(OntoObject).where(OntoObject.type_slug == onto.TYPE_REVISION,
                                                        OntoObject.key == w["rev"]))).scalar_one()
        props = dict(rev.properties)
        assert props.pop("note_by") == w["owner"].email, "메모를 쓰면 쓴 사람이 적힌다"
        rev.properties = props
        await x.commit()
    path = f"/ontology/objects/{onto.TYPE_REVISION}/{w['rev']}"
    got = {}
    for who in ("owner", "other", "admin"):
        r = await _as(app, w[who], "GET", path)
        assert r.status_code == 200, r.text
        got[who] = r.json()["data"]["object"]["properties"]
    assert got["admin"]["note"] == MEMO and "note_hidden" not in got["admin"]
    for who in ("owner", "other"):
        assert "note" not in got[who] and got[who]["note_hidden"] is True, (who, got[who])


async def test_move_records_hide_the_admins_email_and_memo_but_keep_the_machine_reason(world, db):
    """합친 과제 옮기기 기록(`moves[]`)은 누른 관리자의 이메일과 그가 더한 메모를 싣는다 — 기계 글(hub_merge)만 남는다."""
    w = world
    props = {"decided_by": w["owner"].email, "note": MEMO,
             "moves": [{"from": "A@dv1", "to": "B@dv1", "why": f"{onto.MOVE_MERGE} — 허브 담당자 요청", "by": w["admin"].email,
                        "at": "T"},
                       {"from": "B@dv1", "to": "C@dv1", "why": onto.MOVE_RENAME, "by": "", "at": "T"}]}
    other = await onto_routes._shown_revision_props(db, w["other"], props)
    assert other["moves"][0]["by"] == mask_email(w["admin"].email)
    assert other["moves"][0]["why"] == onto.MOVE_MERGE and other["moves"][0]["why_hidden"] is True
    assert other["moves"][1] == props["moves"][1], "기계 글만 있는 기록은 그대로"
    mine = await onto_routes._shown_revision_props(db, w["admin"], props)
    assert mine == props, "시스템 관리자는 그대로"
    assert props["moves"][0]["by"] == w["admin"].email, "받은 칸을 제자리에서 고치지 않는다"


async def test_the_rule_in_one_place(world, db):
    w = world
    o, a, other = w["owner"], w["admin"], w["other"]
    assert sees_full(o, o.email.upper()) and sees_full(a, o.email) and not sees_full(other, o.email) and sees_full(None, o.email)
    assert await shown_names(db, other, [o.email, None, ""]) == {o.email: NAME}
    assert await shown_names(db, other, [o.email], full=True) == {o.email: o.email}
    unknown = "nobody@nowhere.test"
    assert await shown_names(db, other, [unknown]) == {unknown: "n***@nowhere.test"}, "사용자 표에 없는 값도 가린다"
