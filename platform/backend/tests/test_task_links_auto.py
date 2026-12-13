# SRC-09 — 과거 붙이기의 「붙는 것」 을 받기 뒤 · 반입 뒤에 스스로 잇는다: 정확 일치만 · 사람 판은 안 옮김 · 깨져도 반입 · 받기는 그대로
"""코어와 잇기 뼈대 규칙(포털 요청서 SRC-09) — 정확 일치(과제명 · 과제코드 · 옛 과제명 · 별칭)만 기계가 잇고 짐작(후보)은 세기만 한다.
지키는 것 넷.
  ① 붙는 것만 잇는다 — 후보 · 못 붙임 · 이름 없음 · 코드 없음은 **센다**(조용히 건너뛰면 "다 붙었다" 로 읽힌다).
  ② ★사람이 정한 판에 이어진 리포트는 옮기지 않는다 — `set_revision` 의 manual 보호는 판 칸만 지키고 리포트 선은 옮긴다.
  ③ 반입 · 받기를 **먼저 굳히고** 돈다 — 잇기가 깨져도 리포트 · 받은 행은 남고, 경고(반입 응답 · 잡) · 「확인 필요」(받기)로 알린다.
  ④ 받기 뒤 수는 리포트 전부를 센 것이라 관리자에게만 보인다(SRC-10 · 10-31 과 같은 까닭).
(11-12) 인제스트 때 잇기 · 수동 메타 고침(`link_from_eng_meta`)도 같은 판정을 따른다(사용자 결정 「허브에 있으면 판정을 따른다」) —
허브에서 풀리는 이름은 그 과제의 판에 `rule` 로, 엇갈리면 잇지 않고, 허브가 모르는 이름만 글자 그대로 `eng_meta` 로. 과제·개정 기능이
꺼진 박스는 판정 없이 어느 이름이든 글자 그대로다(재검토 11-14). 맨 아래 ⑦.

시험 DB 는 떠 있는 dev 워커의 DB 다 — 서비스 시험은 한 트랜잭션 안에서 돌리고 되돌린다. 커밋하는 시험(반입 · 받기)은 고유한
과제명 · 과제코드를 쓰고 치운다. 받기 시험은 전부를 보는 호출(report_ids=None)이 나가는지만 잡고 실제로는 이 시험의 리포트만 잇는다
(공유 DB 의 남의 리포트에 개정을 쓰지 않게).
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx
import pytest
import ulid
from sqlalchemy import delete, select, update

from app.database import SessionLocal
from app.models import (ImpactReport, OntoAlias, OntoObject, OntoPreviousKey, OntoRelation, OntoSyncRun, Session,
                        SessionFile, User)
from app.modules.ontology import services as onto
from app.runner import sp_core
from app.shared import security, storage
from app.worker import plm_sync

# 받기 잠금은 시험마다 제 이름으로(`conftest.own_sync_lock`). 받기(`sync_once`)를 돌리는 시험은 허브 쪽(`sync_all`)과 층 2 반영
# (`reflect_after_sync` — DB 의 우리 판 전부를 본다)을 가짜로 바꾸고(`quiet_reflect`) 받기 뒤 잇기만 진짜로 돈다 — 시험 이름의 잠금 아래에서
# 진짜 반영이 떠 있는 워커의 받기와 겹치지 않게(다음 판 목록 11-15)
pytestmark = [pytest.mark.asyncio(loop_scope="session"), pytest.mark.usefixtures("own_sync_lock")]

P = "/api/v1"
_SPHERE = Path("/data/SmartTwinPostprocessor/lib/koo_sphere_report/examples/Test_001_report.html")
needs_sphere = pytest.mark.skipif(not _SPHERE.exists(), reason="sphere 샘플 없음")


@pytest.fixture()
def quiet_reflect(monkeypatch):
    """받기 안의 층 2 반영을 옮긴 것 없는 수로 — 이 파일의 받기 시험은 받기 뒤 잇기를 잰다(반영은 test_plm_sync · test_sp_layer2 가 잰다)."""
    async def fake(_db):
        return {"renamed": 0, "revisions": 0, "collapsed": 0, "reports": 0, "aliases": 0, "models": 0,
                "dropped": [], "merged_waiting": 0, "deferred": 0}
    monkeypatch.setattr(onto, "reflect_after_sync", fake)


@pytest.fixture(autouse=True)
def ontology_on(monkeypatch):
    """반입 뒤 잇기는 과제·개정 기능이 켜져 있을 때만 돈다(라우트와 같은 판정). 이 박스는 허브 설정이 없어 꺼져 있다 — 켠다."""
    from app.config import settings
    monkeypatch.setattr(settings, "ontology", "1")


def _tag() -> str:
    return ulid.new().str.lower()          # 통째로 — 앞자리는 시각이라 잘라 쓰면 1초 안에 겹친다(시험 격리)


async def test_every_receive_in_this_file_runs_with_a_quiet_reflect():
    """받기(`sync_once`)를 부르는 시험은 모두 `quiet_reflect` 를 쓴다 — 빠지면 시험 이름의 잠금 아래에서 진짜 층 2 반영이 DB 의 우리 판
    전부를 고칠 수 있다(다음 판 목록 11-15 — 넷이 그랬다)."""
    import ast
    tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    def calls_receive(f) -> bool:
        return any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "sync_once"
                   for n in ast.walk(f))
    tests = [f for f in tree.body if isinstance(f, ast.AsyncFunctionDef) and f.name.startswith("test_")]
    receiving = [f for f in tests if calls_receive(f)]
    bad = [f.name for f in receiving if "quiet_reflect" not in [a.arg for a in f.args.args]]
    assert len(receiving) >= 4 and bad == [], (len(receiving), bad)


async def test_this_file_takes_its_own_receive_lock():
    """★받기 잠금은 DB 하나에 하나다 — 진짜 이름으로 잡으면 같은 dev DB 에서 도는 다른 시험 · 반입이 잠금을 쥔 순간 이 파일의 시험이
    「busy」 로 빨개진다(재검토 11-14 F-17). 그래서 시험마다 제 이름을 쓴다(`conftest.own_sync_lock`) — 표지가 빠지면 여기서 걸린다."""
    assert plm_sync.LOCK_NAME.startswith("dynaforge.sp_core_sync.test."), plm_sync.LOCK_NAME


async def _owner(db, *, admin: bool = False, commit: bool = False):
    u = User(email=f"al_{ulid.new().str}@kooremapper.test", password_hash=security.hash_password("x"),
             is_active=True, is_system_admin=admin)
    db.add(u)
    await db.flush()
    sid = ulid.new().str
    s = Session(id=sid, user_id=u.id, name="autolink", storage_path=storage.session_rel_dir(u.id, sid))
    db.add(s)
    await db.flush()
    if commit:
        await db.commit()
        storage.ensure_session_dir(u.id, sid)
    return u, s


async def _rep(db, s, *, project: str = "", code: str = "", commit: bool = False) -> ImpactReport:
    em: dict = {}
    if project:
        em["project"] = project
    if code:
        em["dev_revision"] = {"code": code}
    r = ImpactReport(id=ulid.new().str, session_id=s.id, user_id=s.user_id, kind="sphere", n_cases=0,
                     eng_meta=em or None)
    db.add(r)
    await db.flush()
    if commit:
        await db.commit()
    return r


async def _task(db, key: str, **props) -> None:
    """허브 한 쪽을 실제 수신부로 받는다(층 1 이 실제로 남기는 꼴 그대로)."""
    await sp_core.save_rows(db, onto.TYPE_TASK, [{"key": key, "label": f"과제 {key}", "status": "active",
                                                  "updated_at": "T1", "properties": props}])


async def _linked(db, rid: str) -> list[str]:
    return sorted((await db.execute(select(OntoRelation.dst_key).where(
        OntoRelation.relation == onto.REL_MEASURED, OntoRelation.src_type == onto.TYPE_REPORT,
        OntoRelation.src_key == rid, OntoRelation.deleted.is_(False)))).scalars().all())


async def _rev(db, key: str) -> OntoObject | None:
    return (await db.execute(select(OntoObject).where(
        OntoObject.type_slug == onto.TYPE_REVISION, OntoObject.key == key)
        .execution_options(populate_existing=True))).scalar_one_or_none()


async def _drop(db, u, s, keys=(), runs=()) -> None:
    """커밋한 시험의 뒷정리 — 이 시험의 리포트 · 과제 · 개정 · 실행 기록만 지운다."""
    uid, sid = u.id, s.id               # rollback 이 행을 만료시키기 전에 읽어 둔다
    await db.rollback()
    mine = (await db.execute(select(ImpactReport.id).where(ImpactReport.session_id == sid))).scalars().all()
    if mine:
        await db.execute(delete(OntoRelation).where(OntoRelation.src_type == onto.TYPE_REPORT,
                                                    OntoRelation.src_key.in_(mine)))
    for k in keys:
        await db.execute(delete(OntoRelation).where(OntoRelation.src_key.like(f"{k}@%")))
        await db.execute(delete(OntoRelation).where(OntoRelation.dst_key.like(f"{k}@%")))
        await db.execute(delete(OntoObject).where(OntoObject.key.like(f"{k}@%")))
        await db.execute(delete(OntoObject).where(OntoObject.key == k))
        await db.execute(delete(OntoAlias).where(OntoAlias.key == k))
        await db.execute(delete(OntoPreviousKey).where((OntoPreviousKey.old_key == k) | (OntoPreviousKey.key == k)))
    for rid in runs:
        await db.execute(delete(OntoSyncRun).where(OntoSyncRun.id == rid))
    await db.execute(delete(ImpactReport).where(ImpactReport.session_id == sid))
    await db.execute(delete(SessionFile).where(SessionFile.session_id == sid))
    await db.execute(delete(Session).where(Session.id == sid))
    await db.execute(delete(User).where(User.id == uid))
    await db.commit()
    shutil.rmtree(storage.session_abs_dir(uid, sid), ignore_errors=True)


# ── ① 붙는 것만 잇고 나머지는 센다 ─────────────────────────────────────────────

async def test_only_exact_matches_are_linked_and_the_rest_is_counted(db):
    t = _tag()
    task, code = f"AL-{t}", f"ALC-{t}"
    try:
        _, s = await _owner(db)
        await _task(db, task, task_code=code)
        assert (await onto.confirm_alias(db, alias=f"별칭-{t}", key=task, by="kim@x"))["ok"]
        r_exact = await _rep(db, s, project=task, code="dv1")          # 과제명 그대로
        r_code = await _rep(db, s, project=code, code="dv2")           # 과제코드 그대로
        r_alias = await _rep(db, s, project=f"별칭-{t}", code="pv1")   # 사람이 붙인 별칭
        r_nocode = await _rep(db, s, project=task)                     # 과제는 아는데 판을 모른다
        r_cand = await _rep(db, s, project=f"al {t}", code="dv1")      # 구분기호만 다르다 — 후보일 뿐
        r_none = await _rep(db, s, project=f"없는것-{t}", code="dv1")
        r_noname = await _rep(db, s)
        ids = [r.id for r in (r_exact, r_code, r_alias, r_nocode, r_cand, r_none, r_noname)]

        got = await onto.auto_link_tasks(db, report_ids=ids)
        assert got["scope"] == "reports" and got["reports"] == 7, got
        assert (got["linked"], got["already"], got["kept_manual"], got["skipped_no_code"]) == (3, 0, 0, 1), got
        assert (got["candidates"], got["unmatched"], got["reports_without_a_name"]) == (1, 1, 1), got
        assert got["refused"] == []
        line = {x["code"]: (x["reports"], x["rev_source"]) for x in await onto.history(db, task)}
        assert line == {"dv1": ([r_exact.id], "rule"), "dv2": ([r_code.id], "rule"),
                        "pv1": ([r_alias.id], "rule")}, line
        for r in (r_nocode, r_cand, r_none, r_noname):
            assert await _linked(db, r.id) == [], "짐작 · 판 없는 것을 이었다"

        again = await onto.auto_link_tasks(db, report_ids=ids)
        assert (again["linked"], again["already"]) == (0, 3), "두 번째 실행은 아무것도 쓰지 않아야 한다"
    finally:
        await db.rollback()


# ── ② 사람이 정한 판 ──────────────────────────────────────────────────────────

async def test_a_report_on_a_human_revision_is_never_moved(db):
    t = _tag()
    task = f"AL-{t}"
    try:
        _, s = await _owner(db)
        await _task(db, task)
        r = await _rep(db, s, project=task, code="dv1")
        # 사람이 이 리포트를 pv1 로 확정했다 — 수동 메타(dv1)와 다르다. 관계가 정본이다
        assert (await onto.set_revision(db, r, task_key=task, code="pv1", decided_by="kim@x",
                                        note="사람이 봤다", source="manual"))["ok"]
        got = await onto.auto_link_tasks(db, report_ids=[r.id])
        assert (got["kept_manual"], got["linked"]) == (1, 0), got
        assert await _linked(db, r.id) == [f"{task}@pv1"], "사람이 정한 판에서 옮겼다"
        assert await _rev(db, f"{task}@dv1") is None, "쓰지 않을 판을 만들었다"

        # 사람이 확정한 판을 **가리키는** 것은 막지 않는다 — 판 칸(누가 · 언제 · 메모)은 그대로다
        r2 = await _rep(db, s, project=task, code="pv1")
        got2 = await onto.auto_link_tasks(db, report_ids=[r2.id])
        assert got2["linked"] == 1, got2
        p = (await _rev(db, f"{task}@pv1")).properties
        assert (p["rev_source"], p["decided_by"], p["note"]) == ("manual", "kim@x", "사람이 봤다"), p
        assert await _linked(db, r2.id) == [f"{task}@pv1"]
    finally:
        await db.rollback()


async def test_a_machine_link_moves_to_the_task_it_now_resolves_to(db):
    """허브가 아직 모르는 이름은 인제스트 때 잇기가 수동 메타 글자 그대로 잇는다 — 과제코드로 적힌 리포트는 「없는 과제」 에 붙어
    있다가, 허브가 그 코드의 과제를 내면 받기 뒤 자동 잇기가 정본 과제로 옮긴다(SRC-09 의 까닭). 옛 판 객체는 지우지 않는다
    (set_revision 과 같다). 허브가 이미 아는 과제코드면 처음부터 그 과제의 판에 잇는다(11-12 — 맨 아래 ⑦)."""
    t = _tag()
    task, code = f"AL-{t}", f"ALC-{t}"
    try:
        _, s = await _owner(db)
        r = await _rep(db, s, project=code, code="dv1")
        first = await onto.link_from_eng_meta(db, r)
        assert first["key"] == f"{code}@dv1" and first["task_unverified"], first
        await _task(db, task, task_code=code)
        got = await onto.auto_link_tasks(db, report_ids=[r.id])
        assert got["linked"] == 1, got
        assert await _linked(db, r.id) == [f"{task}@dv1"]
        assert (await _rev(db, f"{task}@dv1")).properties["rev_source"] == onto.SOURCE_RULE
        assert await _rev(db, f"{code}@dv1") is not None, "옛 판 객체는 남는다"
    finally:
        await db.rollback()


async def test_someone_elses_confirm_does_not_freeze_my_machine_link(db):
    """검토 R5 — 판의 rev_source 는 판 하나에 하나라 여러 리포트가 나눠 쓴다. 남이 자기 리포트를 같은 판에 손으로 확정해도
    기계가 이은 내 리포트는 옮겨진다 — 사람 판인지는 **리포트마다**(선의 link_source) 가른다."""
    t = _tag()
    task, code = f"AL-{t}", f"ALC-{t}"
    try:
        _, s1 = await _owner(db)
        _, s2 = await _owner(db)
        mine = await _rep(db, s1, project=code, code="dv1")
        assert (await onto.link_from_eng_meta(db, mine))["ok"]                 # 기계 — 허브가 아직 모르는 이름이라 글자 그대로의 판
        theirs = await _rep(db, s2, project=code, code="dv1")
        assert (await onto.set_revision(db, theirs, task_key=code, code="dv1", decided_by="lee@x",
                                        source="manual"))["ok"]                  # 남이 같은 판에 손으로
        await _task(db, task, task_code=code)
        got = await onto.auto_link_tasks(db, report_ids=[mine.id, theirs.id])
        assert (got["linked"], got["kept_manual"]) == (1, 1), got
        assert await _linked(db, mine.id) == [f"{task}@dv1"], "남의 확정 때문에 내 기계 선이 옛 판에 굳었다"
        assert await _linked(db, theirs.id) == [f"{code}@dv1"], "사람이 확정한 리포트를 옮겼다"
    finally:
        await db.rollback()


async def test_a_machine_path_never_moves_or_restamps_a_link_a_person_made(db):
    """기계 경로(여기선 인제스트 때 잇기)는 사람이 이 리포트를 확정한 선을 옮기지 않고(`kept_manual`), 같은 판을 다시 지나가도
    선의 「사람이 이었다」 표시를 덮지 않는다."""
    t = _tag()
    task = f"AL-{t}"
    try:
        _, s = await _owner(db)
        await _task(db, task)
        r = await _rep(db, s, project=task, code="dv1")
        assert (await onto.set_revision(db, r, task_key=task, code="dv1", decided_by="kim@x", source="manual"))["ok"]
        assert (await onto.link_from_eng_meta(db, r))["ok"]                    # 같은 판 — 지나가기만
        edge = (await db.execute(select(OntoRelation).where(
            OntoRelation.relation == onto.REL_MEASURED, OntoRelation.src_key == r.id)
            .execution_options(populate_existing=True))).scalar_one()
        assert (edge.properties["link_source"], edge.properties["linked_by"]) == ("manual", "kim@x"), edge.properties
        r.eng_meta = {"project": task, "dev_revision": {"code": "dv2"}}        # 수동 메타가 다른 판을 말한다
        await db.flush()
        refused = await onto.link_from_eng_meta(db, r)
        assert refused["ok"] is False and refused["error"] == "kept_manual", refused
        assert await _linked(db, r.id) == [f"{task}@dv1"]
        assert (await onto.linked_revision(db, r))["source"] == "manual"
    finally:
        await db.rollback()


async def test_an_old_link_without_a_source_on_a_human_revision_is_kept(db):
    """누가 이었나를 적지 않던 때의 옛 선은 그 판이 사람 판이면 사람 선으로 본다(조심 쪽) — 기계가 옮기지 않는다."""
    t = _tag()
    task, code = f"AL-{t}", f"ALC-{t}"
    try:
        _, s = await _owner(db)
        r = await _rep(db, s, project=code, code="dv1")
        assert (await onto.set_revision(db, r, task_key=code, code="dv1", decided_by="kim@x", source="manual"))["ok"]
        edge = (await db.execute(select(OntoRelation).where(
            OntoRelation.relation == onto.REL_MEASURED, OntoRelation.src_key == r.id))).scalar_one()
        edge.properties = None                                                 # 옛 선 — 표시가 없다
        await db.flush()
        await _task(db, task, task_code=code)
        got = await onto.auto_link_tasks(db, report_ids=[r.id])
        assert (got["kept_manual"], got["linked"]) == (1, 0), got
        assert await _linked(db, r.id) == [f"{code}@dv1"]
    finally:
        await db.rollback()


# ── ③ 반입 뒤 — 굳힌 뒤에 돌고, 깨져도 반입은 그대로 ────────────────────────────

async def test_after_import_links_only_that_report_and_commits(db):
    t = _tag()
    task = f"AL-{t}"
    u, s = await _owner(db, commit=True)
    try:
        await _task(db, task)
        await db.commit()
        r = await _rep(db, s, project=task, code="dv1", commit=True)
        other = await _rep(db, s, project=task, code="dv2", commit=True)   # 같은 과제의 다른 리포트 — 이번 반입이 아니다
        got = await onto.link_report(db, r)
        assert (got["scope"], got["reports"], got["linked"]) == ("reports", 1, 1), got
        async with SessionLocal() as fresh:                               # 다른 세션에서 보인다 = 굳었다
            assert await _linked(fresh, r.id) == [f"{task}@dv1"]
            assert await _linked(fresh, other.id) == [], "반입한 리포트만 봐야 한다"
        assert r.kind == "sphere", "부르는 쪽의 리포트 행이 만료되면 안 된다"
    finally:
        await _drop(db, u, s, keys=[task])


async def test_a_broken_link_report_keeps_the_report_and_says_why(db, monkeypatch):
    async def boom(_db, **_kw):
        raise RuntimeError("잇기 결함")

    monkeypatch.setattr(onto, "auto_link_tasks", boom)
    u, s = await _owner(db, commit=True)
    try:
        r = await _rep(db, s, project=f"AL-{_tag()}", code="dv1", commit=True)
        got = await onto.link_report(db, r)
        assert "잇기 결함" in got["error"], got
        assert r.kind == "sphere" and r.id, "실패 뒤에도 부르는 쪽이 리포트를 읽는다"
        async with SessionLocal() as fresh:
            assert await fresh.get(ImpactReport, r.id) is not None
    finally:
        await _drop(db, u, s)


async def test_a_database_error_in_the_import_link_is_reported_in_the_short_form(db, monkeypatch):
    """반입 뒤 잇기가 DB 쪽에서 깨지면 `task_links.error` 는 짧은 꼴(「클래스: 한 줄」)이다 — SQL 문 · 매개변수 · 배경 링크는 응답 ·
    7-1 원장에 싣지 않는다(재검토 11-12 — 예전엔 SQLAlchemy 오류 전문 500 자가 실렸다). 전문은 서버 로그에."""
    from sqlalchemy import text as sql

    async def broken(sdb, **_kw):
        await sdb.execute(sql("select 1/0 as rr_short_error_probe"))

    monkeypatch.setattr(onto, "auto_link_tasks", broken)
    u, s = await _owner(db, commit=True)
    try:
        r = await _rep(db, s, project=f"AL-{_tag()}", code="dv1", commit=True)
        got = await onto.link_report(db, r)
        err = got["error"]
        assert "DivisionByZeroError" in err and "division by zero" not in err and len(err) <= 300, err
        assert "[SQL" not in err and "rr_short_error_probe" not in err and "sqlalche.me" not in err, err
    finally:
        await _drop(db, u, s)


async def test_with_the_feature_off_the_import_does_not_link(db, monkeypatch):
    """과제·개정 기능이 꺼져 있으면(KOORM_ONTOLOGY=0) 반입 뒤 잇기를 하지 않고 그렇게 말한다 — 라우트가 거절하는 것과 같은 판정."""
    from app.config import settings
    monkeypatch.setattr(settings, "ontology", "0")
    t = _tag()
    task = f"AL-{t}"
    u, s = await _owner(db, commit=True)
    try:
        await _task(db, task)
        await db.commit()
        r = await _rep(db, s, project=task, code="dv1", commit=True)
        got = await onto.link_report(db, r)
        assert got["skipped"] == "off" and "KOORM_ONTOLOGY=0" in got["detail"], got
        assert await _linked(db, r.id) == [], "기능이 꺼져 있는데 이었다"
    finally:
        await _drop(db, u, s, keys=[task])


async def test_a_busy_lock_skips_the_link_and_says_so(db):
    u, s = await _owner(db, commit=True)
    try:
        r = await _rep(db, s, project=f"AL-{_tag()}", code="dv1", commit=True)
        async with SessionLocal() as holder:
            assert await plm_sync.try_lock(holder)            # 받기가 도는 중이다
            got = await onto.link_report(db, r)
            await holder.rollback()
        assert got["skipped"] == "busy", got
        # 「받기 뒤 자동 잇기가 이 리포트까지 본다」 고 약속하지 않는다 — 허브 받기가 꺼진 박스에서는 거짓이다(재검토 11-12)
        assert "켜져 있으면" in got["detail"] and "관리자 일괄 적용" in got["detail"], got
        # 쥐는 길을 모두 댄다 — 반입이 겹치면 쥔 쪽은 대개 다른 리포트의 이 잇기인데 예전 글은 받기 · 옮기기 · 일괄 적용만 댔다
        # (재검토 11-14 F-14)
        assert "리포트 하나의 과제 잇기" in plm_sync.LOCK_HOLDERS and plm_sync.LOCK_HOLDERS in got["detail"], got
        assert r.kind == "sphere"
    finally:
        await _drop(db, u, s)


@needs_sphere
async def test_an_import_links_the_report_through_its_task_code(db):
    """종단 — `ingest_report` 가 굳힌 뒤 과제 잇기가 돈다(업로드 · 번들 · 7-1 반입이 모두 이 자리를 지난다). 과제코드로 적힌 반입은
    인제스트 때 잇기가 같은 판정으로 그 과제의 판에 바로 잇고(`rule`), 반입 뒤 잇기는 이미 이어진 것으로 센다(11-12)."""
    from app.modules.reports import services as rsvc
    t = _tag()
    task, code = f"AL-{t}", f"ALC-{t}"
    u, s = await _owner(db, commit=True)
    try:
        await _task(db, task, task_code=code)
        await db.commit()
        rep = await rsvc.ingest_report(db, s, filename="Test_001_report.html", raw=_SPHERE.read_bytes(),
                                       project=code, dev_rev="dv1")
        links = rep.auto_task_links
        # 인제스트 때 잇기가 같은 판정으로 먼저 이었다 — 반입 뒤 잇기는 `already` 로 센다(11-12 결정. 예전엔 글자 그대로의
        # 「과제코드@판」 에 먼저 잇고 반입 뒤 잇기가 옮겨 `linked` 1 이었다)
        assert (links["scope"], links["reports"], links["linked"], links["already"]) == ("reports", 1, 0, 1), links
        assert [(x["code"], x["reports"], x["rev_source"]) for x in await onto.history(db, task)] == \
            [("dv1", [rep.id], "rule")]
        assert (await onto.linked_revision(db, rep))["source"] == onto.SOURCE_RULE
        # 「과제코드@판」 헛 판을 만들지 않는다(예전엔 먼저 만들고 옮겨, 빈 판이 반입마다 남았다)
        assert await onto.history(db, code) == [] and await _rev(db, f"{code}@dv1") is None
        assert await onto.mismatch(db, rep) is None, "과제코드로 바르게 이은 선에 「다르다」 경고가 떴다"
    finally:
        await _drop(db, u, s, keys=[task, code])


@needs_sphere
async def test_a_broken_link_never_undoes_the_ingest(db, monkeypatch):
    from app.modules.reports import services as rsvc

    async def boom(_db, **_kw):
        raise RuntimeError("잇기 결함")

    monkeypatch.setattr(onto, "auto_link_tasks", boom)
    task = f"AL-{_tag()}"
    u, s = await _owner(db, commit=True)
    try:
        rep = await rsvc.ingest_report(db, s, filename="Test_001_report.html", raw=_SPHERE.read_bytes(),
                                       project=task, dev_rev="dv1")
        assert "잇기 결함" in rep.auto_task_links["error"]
        assert rep.n_cases > 0
        async with SessionLocal() as fresh:
            assert await fresh.get(ImpactReport, rep.id) is not None, "잇기 결함이 반입을 되감았다"
        # 인제스트 때 잇기(허브가 모르는 이름이라 수동 메타 글자 그대로)는 반입과 함께 굳었다
        line = await onto.history(db, task)
        assert [(x["code"], x["reports"]) for x in line] == [("dv1", [rep.id])], line
    finally:
        await _drop(db, u, s, keys=[task])


@needs_sphere
async def test_both_import_routes_return_the_task_links(db):
    """업로드(POST /sessions/{id}/reports)와 한 번에 반입(POST /reports/intake) — 응답에 `task_links` 가 실린다."""
    from app.main import create_app
    t = _tag()
    task = f"AL-{t}"
    u, s = await _owner(db, commit=True)
    created: list[str] = []
    try:
        await _task(db, task)
        await db.commit()
        app = create_app()
        hdr = {"authorization": f"Bearer {security.create_access_token(u.id)}"}
        raw = _SPHERE.read_bytes()
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                                     base_url="http://test", timeout=120) as c:
            up = await c.post(f"{P}/sessions/{s.id}/reports", headers=hdr,
                              files={"file": ("Test_001_report.html", raw, "text/html")},
                              data={"project": task, "dev_rev": "dv1"})
            one = await c.post(f"{P}/reports/intake", headers=hdr,
                               files={"file": ("Test_001_report.html", raw, "text/html")},
                               data={"session_id": s.id, "project": task, "dev_rev": "dv2"})
        assert up.status_code == 201, up.text[:300]
        assert one.status_code == 201, one.text[:300]
        a, b = up.json()["data"], one.json()["data"]
        created += [a["id"], b["report_id"]]
        assert a["task_links"]["already"] == 1, a["task_links"]   # 과제명 그대로 — 인제스트 때 잇기가 이미 같은 판에 이었다
        assert b["task_links"]["already"] == 1, b["task_links"]
        assert {x["code"] for x in await onto.history(db, task)} == {"dv1", "dv2"}
    finally:
        await _drop(db, u, s, keys=[task])


# ── ③ 받기 뒤 — 받은 것을 굳힌 뒤 전부를 보고, 수를 실행 기록에 남긴다 ─────────────

@pytest.fixture()
def hub_on(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "sp_core_url", "http://hub.test/api")
    monkeypatch.setattr(settings, "sp_core_token", "tok")
    monkeypatch.setattr(settings, "sp_core_sync_sec", 600)
    return settings


def _fake_receive(task: str, code: str):
    """허브에서 과제 하나를 받은 것처럼 — 층 1 의 실제 수신부(`save_rows`)로 쓰고 sync_all 의 결과 꼴을 돌려준다."""
    async def fake(sdb, client, *, types=None, full=False, allow_shrink=False):
        rows = await sp_core.save_rows(sdb, onto.TYPE_TASK, [{"key": task, "label": f"과제 {task}", "status": "active",
                                                               "updated_at": "T1", "properties": {"task_code": code}}])
        return {"ok": True, "result": "ok", "revision": "r-src09", "types": {onto.TYPE_TASK: rows},
                "relations": {}, "skipped": [], "problems": [], "notes": [], "error": None}
    return fake


async def test_a_receive_links_what_now_resolves_and_records_the_counts(db, hub_on, monkeypatch, quiet_reflect):
    t = _tag()
    task, code = f"AL-{t}", f"ALC-{t}"
    u, s = await _owner(db, commit=True)
    r = await _rep(db, s, project=code, code="dv1", commit=True)     # 과제코드로 적힌 리포트 — 아직 과제가 없다
    calls: list = []
    real = onto.auto_link_tasks

    async def mine_only(sdb, *, report_ids=None):
        calls.append(report_ids)
        return await real(sdb, report_ids=[r.id])        # 공유 DB 의 남의 리포트는 건드리지 않는다

    monkeypatch.setattr(plm_sync, "sync_all", _fake_receive(task, code))
    monkeypatch.setattr(onto, "auto_link_tasks", mine_only)
    runs: list[int] = []
    try:
        got = await plm_sync.sync_once(client=object())
        runs.append(got["run_id"])
        assert got["result"] == "ok", got
        assert calls == [None], "받기 뒤에는 리포트 전부를 봐야 한다(과제 · 별칭이 바뀌면 어느 리포트든 풀린다)"
        links = got["task_links"]
        assert links["linked"] == 1 and {"candidates", "unmatched", "reports_without_a_name"} <= set(links), links
        assert await _linked(db, r.id) == [f"{task}@dv1"]
        run = (await db.execute(select(OntoSyncRun).where(OntoSyncRun.id == got["run_id"])
                                .execution_options(populate_existing=True))).scalar_one()
        assert run.counts["task_links"] == links, "받기 결과 줄(실행 기록)에 수가 없다"

        again = await plm_sync.sync_once(client=object())
        runs.append(again["run_id"])
        assert (again["task_links"]["linked"], again["task_links"]["already"]) == (0, 1), again["task_links"]
    finally:
        await _drop(db, u, s, keys=[task, code], runs=runs)


async def test_a_receive_whose_reflect_deferred_a_rename_skips_the_link_round(db, hub_on, monkeypatch, quiet_reflect):
    """사용자 결정 12-03 — 층 2 반영이 이름 바뀜 옮기기를 미뤘으면(`deferred`) 그 받기 뒤 자동 잇기 회차를 건너뛰고 `task_links.skipped =
    "reflect_deferred"` 로 말한다(실행 기록의 counts 에도). 돌리면 옛 이름의 판에 남은 리포트를 새 과제의 판으로 옮겨, 다음 받기의 옮기기가
    그 판으로 접어야 했다. 미루지 않은 받기는 예전처럼 잇는다."""
    t = _tag()
    task, code = f"AL-{t}", f"ALC-{t}"
    u, s = await _owner(db, commit=True)
    called: list = []

    async def spy(_db, **kw):
        called.append(kw)
        return {"scope": "all", "linked": 0}

    async def deferred(_db):
        return {"renamed": 0, "revisions": 0, "collapsed": 0, "reports": 0, "aliases": 0, "models": 0,
                "dropped": [], "merged_waiting": 0, "deferred": 1}

    monkeypatch.setattr(plm_sync, "sync_all", _fake_receive(task, code))
    monkeypatch.setattr(onto, "auto_link_tasks", spy)
    monkeypatch.setattr(onto, "reflect_after_sync", deferred)
    runs: list[int] = []
    try:
        got = await plm_sync.sync_once(client=object())
        runs.append(got["run_id"])
        assert called == [], "미룬 받기 뒤에 자동 잇기를 돌렸다"
        links = got["task_links"]
        assert (links["scope"], links["skipped"]) == ("all", "reflect_deferred") and "1개" in links["detail"], links
        run = (await db.execute(select(OntoSyncRun).where(OntoSyncRun.id == got["run_id"])
                                .execution_options(populate_existing=True))).scalar_one()
        assert run.counts["task_links"] == links
        assert any("미뤘습니다" in n for n in got["notes"]), got["notes"]
    finally:
        await _drop(db, u, s, keys=[task, code], runs=runs)


async def test_a_receive_whose_reflect_broke_skips_the_link_round_as_deferred(db, hub_on, monkeypatch, quiet_reflect):
    """최종 검토 12-04 — 층 2 반영이 깨지면 저장점째 되감겨 이름 바뀜 옮기기도 안 됐다. 그것도 옮기기를 미룬 것으로 보고 그 받기 뒤 자동
    잇기 회차를 건너뛴다(같은 낱말 `reflect_deferred` — 사용자 결정 12-03). 예전엔 깨진 반영의 결과(`{"error": …}`)에 미룬 수가 없어 회차가
    돌았고, 옛 이름의 판에 남은 리포트를 새 과제의 판으로 옮겼다(9d6e6d85 가 막으려던 것). 받기는 「확인 필요」 로 끝까지 돈다."""
    t = _tag()
    task, code = f"AL-{t}", f"ALC-{t}"
    u, s = await _owner(db, commit=True)
    called: list = []

    async def spy(_db, **kw):
        called.append(kw)
        return {"scope": "all"}                                  # 셈 칸 없이 — 돌았으면 아래 단언이 말한다

    async def broken(_db):
        raise RuntimeError("반영 결함")

    monkeypatch.setattr(plm_sync, "sync_all", _fake_receive(task, code))
    monkeypatch.setattr(onto, "auto_link_tasks", spy)
    monkeypatch.setattr(onto, "reflect_after_sync", broken)
    runs: list[int] = []
    try:
        got = await plm_sync.sync_once(client=object())
        runs.append(got["run_id"])
        assert called == [], "깨진 반영 뒤에 자동 잇기를 돌렸다"
        links = got["task_links"]
        assert (links["scope"], links["skipped"]) == ("all", "reflect_deferred") and "깨졌습니다" in links["detail"], links
        # 까닭 글은 이름 바뀜이 있었다고 단정하지 않고 다음 받기를 약속하지 않는다 — 고쳐질 때까지 쉬고 확인 필요를 보라
        # (고침 커밋 적대 검토 12-04)
        assert "이름이 바뀐 과제" not in links["detail"] and "다음 받기" not in links["detail"], links["detail"]
        assert "확인 필요" in links["detail"], links["detail"]
        assert got["result"] == "needs_check" and got["reflected"] == {"error": "RuntimeError: 반영 결함"}, got
        assert not [n for n in got.get("notes") or [] if "미뤘습니다" in n], "깨진 반영을 「누가 고치는 중이라 미뤘다」 로 적었다"
    finally:
        await _drop(db, u, s, keys=[task, code], runs=runs)


async def test_a_busy_lock_after_a_receive_skips_the_link_and_logs_it(db, caplog):
    """받기를 커밋한 뒤 다시 잠금을 걸 때 다른 받기 · 일괄 적용이 쥐고 있으면 건너뛰고 — 로그에 한 줄 남긴다(예전엔 말없이 건너뛰었다)."""
    import logging
    async with SessionLocal() as holder:
        assert await plm_sync.try_lock(holder)
        with caplog.at_level(logging.WARNING, logger="koorm.worker"):
            got = await plm_sync._link_tasks(db)
        await holder.rollback()
    assert got["skipped"] == "busy" and plm_sync.LOCK_HOLDERS in got["detail"], got
    assert any("plm task links skipped" in r.getMessage() for r in caplog.records), caplog.text


async def test_with_the_feature_off_a_receive_does_not_link(db, monkeypatch):
    """받기는 허브 설정만 보고 돈다(`plm_sync.enabled`). 과제·개정 기능을 끄면(KOORM_ONTOLOGY=0) 받기 뒤 자동 잇기도 하지 않고 그렇게
    말한다 — 반입 뒤 잇기 · 라우트와 같은 판정(재검토 11-12 — 예전엔 꺼도 리포트 전부를 이었고, 라우트는 409 라 끊지도 못했다)."""
    from app.config import settings
    monkeypatch.setattr(settings, "ontology", "0")
    called = []

    async def spy(_db, **kw):
        called.append(kw)
        return {"scope": "all", "linked": 0}

    async def yes(_db):
        return True

    monkeypatch.setattr(onto, "auto_link_tasks", spy)
    monkeypatch.setattr(plm_sync, "try_lock", yes)
    got = await plm_sync._link_tasks(db)
    await db.rollback()
    assert called == [], "기능이 꺼져 있는데 받기 뒤 자동 잇기를 불렀다"
    assert got["skipped"] == "off" and "KOORM_ONTOLOGY=0" in got["detail"], got


async def test_a_broken_link_after_a_receive_keeps_what_was_received(db, hub_on, monkeypatch, quiet_reflect):
    async def boom(_db, **_kw):
        raise RuntimeError("잇기 결함")

    t = _tag()
    task, code = f"AL-{t}", f"ALC-{t}"
    u, s = await _owner(db, commit=True)
    monkeypatch.setattr(plm_sync, "sync_all", _fake_receive(task, code))
    monkeypatch.setattr(onto, "auto_link_tasks", boom)
    runs: list[int] = []
    try:
        got = await plm_sync.sync_once(client=object())
        runs.append(got["run_id"])
        assert got["result"] == "needs_check", got
        assert any("과제 잇기 실패" in p and "잇기 결함" in p for p in got["problems"]), got["problems"]
        async with SessionLocal() as fresh:
            row = (await fresh.execute(select(OntoObject).where(OntoObject.type_slug == onto.TYPE_TASK,
                                                                OntoObject.key == task))).scalar_one_or_none()
        assert row is not None, "잇기가 깨졌다고 받은 것까지 되돌렸다"
        run = (await db.execute(select(OntoSyncRun).where(OntoSyncRun.id == got["run_id"])
                                .execution_options(populate_existing=True))).scalar_one()
        assert run.result == "needs_check" and "잇기 결함" in run.counts["task_links"]["error"]
    finally:
        await _drop(db, u, s, keys=[task, code], runs=runs)


async def test_a_database_error_in_the_link_after_a_receive_is_recorded_in_the_short_form(db, monkeypatch):
    """받기 뒤 잇기(`plm_sync._link_tasks`)가 DB 쪽에서 깨지면 돌려주는 `error` 는 짧은 꼴(「클래스: 한 줄」)이다 — 그 글이 실행 기록
    `counts.task_links.error` 와 사유 줄 「과제 잇기 실패 — …」 에 그대로 실린다. SQL 문 · `[parameters` 줄 · 배경 링크는 싣지 않는다
    (드라이버 오류는 코드 · 뜻만 — 드라이버가 한 줄에 적은 글도 싣지 않는다, 사용자 결정 D10 ⑤. 전문은 서버 로그에 — 재검토 11-12.
    SRC-09~11 재검토 M8c — 전문으로 되돌려도 초록이었다)."""
    from sqlalchemy import text as sql

    async def broken(sdb, **_kw):
        await sdb.execute(sql("select 1/0 as rr_short_error_probe where (:v)::text <> ''"), {"v": "rr_short_error_value"})

    monkeypatch.setattr(onto, "auto_link_tasks", broken)
    got = await plm_sync._link_tasks(db)
    assert got == {"scope": "all", "error": "DBAPIError: DivisionByZeroError (SQLSTATE 22012)"}, got


async def test_one_report_that_breaks_does_not_roll_back_the_rest_of_the_round(db, monkeypatch):
    """자동 잇기 회차에서 리포트 하나의 쓰기가 DB 에서 깨져도(긴 key · 교착 …) 그 리포트만 되감고 거절 줄(`refused` — 짧은 꼴)에 적고
    나머지는 잇는다. 예전엔 저장점이 없어 회차 전체가 되감겼다 — 받기 뒤 회차면 다음 받기까지 아무 리포트도 안 이어졌다(재검토 11-14 F-07)."""
    from sqlalchemy import text as sql
    t = _tag()
    task = f"F07-{t}"
    try:
        _, s = await _owner(db)
        await _task(db, task)
        bad, good = await _rep(db, s, project=task, code="dv1"), await _rep(db, s, project=task, code="dv2")
        real = onto.set_revision

        async def breaks_for_one(sdb, rep, **kw):
            if rep.id == bad.id:
                await sdb.execute(sql("select 1/0"))
            return await real(sdb, rep, **kw)
        monkeypatch.setattr(onto, "set_revision", breaks_for_one)
        got = await onto.auto_link_tasks(db, report_ids=[bad.id, good.id])
        assert got["linked"] == 1 and got["refused"] == [
            {"report": bad.id, "why": "DBAPIError: DivisionByZeroError (SQLSTATE 22012)"}], got
        assert await _linked(db, good.id) == [f"{task}@dv2"] and await _linked(db, bad.id) == []
    finally:
        await db.rollback()


# ── ④ 받기 뒤 수는 관리자에게만 ──────────────────────────────────────────────

async def test_the_fleet_wide_counts_reach_only_a_system_admin(db):
    from app.main import create_app
    from app.modules.ontology.routes import require_ontology
    u, s = await _owner(db, commit=True)
    a, sa = await _owner(db, admin=True, commit=True)
    run = OntoSyncRun(mode="normal", trigger="test", result="needs_check", counts={
        "types": {}, "task_links": {"scope": "all", "linked": 2, "candidates": 3, "unmatched": 4,
                                    "reports_without_a_name": 5},
        "reflected": {"renamed": 1, "revisions": 1, "reports": 7, "dropped": ["A@dv1 → B@dv1"],
                      "error": "IntegrityError: … Key (src_key)=(01SOMEONEELSES) …"}},
        problems=["과제 잇기 실패 — RuntimeError: 원문에 남의 리포트 01ABC"], error="exception: 원문")
    db.add(run)
    await db.commit()
    try:
        app = create_app()
        app.dependency_overrides[require_ontology] = lambda: {"enabled": True, "reason": None}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                                     base_url="http://test") as c:
            plain = await c.get(f"{P}/ontology/sync",
                                headers={"authorization": f"Bearer {security.create_access_token(u.id)}"})
            boss = await c.get(f"{P}/ontology/sync",
                               headers={"authorization": f"Bearer {security.create_access_token(a.id)}"})
        assert plain.status_code == 200 and boss.status_code == 200
        p, b = plain.json()["data"]["last_run"], boss.json()["data"]["last_run"]
        assert p["id"] == b["id"] == run.id
        assert "task_links" not in p["counts"], "리포트 전부를 센 수가 일반 사용자에게 샜다"
        assert b["counts"]["task_links"]["linked"] == 2
        # 예외 원문(사유 줄 · 오류 글)과 층 2 가 옮긴 리포트 수도 관리자에게만 — 일반 사용자는 「문제가 있었다」(수)까지만
        assert (p["problems"], p["error"], p["problem_count"]) == ([], None, 1), p
        # 층 2 반영의 글(예외 원문 `error` · 끊은 줄 `dropped`)도 관리자에게만 — 일반 사용자는 반영 **수**만(재검토 11-12)
        assert p["counts"]["reflected"] == {"renamed": 1, "revisions": 1}, p["counts"]
        assert (b["problems"][0].startswith("과제 잇기 실패"), b["error"], b["problem_count"]) == (True, "exception: 원문", 1)
        assert b["counts"]["reflected"]["reports"] == 7 and "01SOMEONEELSES" in b["counts"]["reflected"]["error"]
    finally:
        await db.execute(delete(OntoSyncRun).where(OntoSyncRun.id == run.id))
        await db.commit()
        await _drop(db, a, sa)
        await _drop(db, u, s)


async def test_the_hub_error_text_on_type_rows_reaches_only_a_system_admin(db):
    """허브가 준 오류 원문(`{kind}: {detail}` — 주소 · 응답 글이 든다)은 실행의 `error` 만 가리고 타입 줄 `last_error`(받기 상태) ·
    과제 목록 `last_error` 로는 그대로 갔다(재검토 11-12). 이제 셋 다 관리자에게만 — 일반 사용자는 `last_status`(표시)까지."""
    from app.main import create_app
    from app.models import OntoSyncState
    from app.modules.ontology.routes import require_ontology
    raw = "transport: ConnectError: [Errno 111] connect to https://hub.internal:8443/api/core/objects?token=…"
    slug = f"t_{_tag()}"
    u, s = await _owner(db, commit=True)
    a, sa = await _owner(db, admin=True, commit=True)
    mine = [slug]
    db.add(OntoSyncState(type_slug=slug, last_status="error", last_error=raw))
    if (await db.get(OntoSyncState, onto.TYPE_TASK)) is None:      # 과제 목록이 읽는 과제 타입 줄 — 없을 때만 만들고 치운다
        db.add(OntoSyncState(type_slug=onto.TYPE_TASK, last_status="error", last_error=raw))
        mine.append(onto.TYPE_TASK)
    await db.commit()
    try:
        app = create_app()
        app.dependency_overrides[require_ontology] = lambda: {"enabled": True, "reason": None}
        got = {}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                                     base_url="http://test") as c:
            for who, uid in (("plain", u.id), ("boss", a.id)):
                h = {"authorization": f"Bearer {security.create_access_token(uid)}"}
                st, tasks = await c.get(f"{P}/ontology/sync", headers=h), await c.get(f"{P}/ontology/tasks", headers=h)
                assert st.status_code == 200 and tasks.status_code == 200, (st.text[:200], tasks.text[:200])
                row = next(r for r in st.json()["data"]["types"] if r["type_slug"] == slug)
                got[who] = (row["last_status"], row["last_error"], tasks.json()["data"]["last_error"])
        assert got["plain"][:2] == ("error", None), got["plain"]
        assert got["boss"][:2] == ("error", raw), got["boss"]
        if onto.TYPE_TASK in mine:
            assert (got["plain"][2], got["boss"][2]) == (None, raw), got
        else:
            assert got["plain"][2] is None, got
    finally:
        # 이 시험이 넣은 줄만, 제 글(`raw`)이 그대로일 때만 지운다 — 그새 진짜 받기가 고쳐 쓴 과제 타입 줄은 남긴다(재검토 11-14 P-07)
        await db.execute(delete(OntoSyncState).where(OntoSyncState.type_slug.in_(mine), OntoSyncState.last_error == raw))
        await db.commit()
        await _drop(db, a, sa)
        await _drop(db, u, s)


# ── ⑤ 사람이 끊은 것 — 기록이 이긴다(사용자 결정 11-11 「끊은 것을 기록해 자동이 건너뛴다」) ──────────────
# 끊기는 선을 지우지 않고 끊은 표시(deleted + 끊은 사람 · 때)로 남긴다. 기계 경로(받기 뒤 · 반입 뒤 자동 잇기 · 관리자 일괄 적용 ·
# 수동 메타 고침)는 그 리포트를 다시 잇지 않고 센다. 사람이 손으로 다시 잇거나 기록을 지우면 풀린다.

async def _tombstones(db, rid: str) -> list[OntoRelation]:
    return (await db.execute(select(OntoRelation).where(
        OntoRelation.relation == onto.REL_MEASURED, OntoRelation.src_type == onto.TYPE_REPORT,
        OntoRelation.src_key == rid, OntoRelation.deleted.is_(True))
        .execution_options(populate_existing=True))).scalars().all()


async def test_an_unlink_records_who_and_when_and_keeps_the_line_marked(db):
    t = _tag()
    task = f"AL-{t}"
    try:
        _, s = await _owner(db)
        await _task(db, task)
        r = await _rep(db, s, project=task, code="dv1")
        assert (await onto.auto_link_tasks(db, report_ids=[r.id]))["linked"] == 1
        got = await onto.unlink_revision(db, r, by="kim@x")
        assert got["ok"] and got["was"] == [f"{task}@dv1"] and got["unlinked_by"] == "kim@x", got
        marks = await _tombstones(db, r.id)
        assert [(m.dst_key, m.properties["unlinked_by"]) for m in marks] == [(f"{task}@dv1", "kim@x")], "끊은 선을 지웠다"
        assert marks[0].properties.get(onto.UNLINK_MARK), "끊은 때가 없다"
        assert await onto.linked_revision(db, r) is None and await _linked(db, r.id) == []
        assert [x["reports"] for x in await onto.history(db, task)] == [[]], "끊은 리포트가 개정 줄에 남았다"
        rec = (await onto.unlinked_reports(db, [r.id]))[r.id]
        assert (rec["by"], rec["was"]) == ("kim@x", [f"{task}@dv1"]) and rec["at"]
    finally:
        await db.rollback()


async def test_the_auto_link_and_the_admin_apply_skip_an_unlinked_report_and_the_preview_shows_it(db):
    t = _tag()
    task = f"AL-{t}"
    try:
        _, s = await _owner(db)
        await _task(db, task)
        r = await _rep(db, s, project=task, code="dv1")
        assert (await onto.auto_link_tasks(db, report_ids=[r.id]))["linked"] == 1
        assert (await onto.unlink_revision(db, r, by="kim@x"))["ok"]

        got = await onto.auto_link_tasks(db, report_ids=[r.id])
        assert (got["skipped_unlinked"], got["linked"], got["already"]) == (1, 0, 0), got
        plan = await onto.plan_task_links(db, scope=ImpactReport.id.in_([r.id]))
        entry = plan["plan"][0]
        assert entry["verdict"] == "links" and entry["unlinked"] == [r.id], entry
        assert plan["counts"]["unlinked"] == 1, plan["counts"]
        done = await onto.apply_task_links(db, only=[task])
        assert (done["skipped_unlinked"], done["linked"]) == (1, 0), done
        assert await _linked(db, r.id) == [] and len(await _tombstones(db, r.id)) == 1, "일괄 적용이 사람의 끊음을 덮었다"
    finally:
        await db.rollback()


async def test_relinking_by_hand_clears_the_record(db):
    t = _tag()
    task = f"AL-{t}"
    try:
        _, s = await _owner(db)
        await _task(db, task)
        r = await _rep(db, s, project=task, code="dv1")
        assert (await onto.auto_link_tasks(db, report_ids=[r.id]))["linked"] == 1
        assert (await onto.unlink_revision(db, r, by="kim@x"))["ok"]
        # 기계는 막힌다 — 인제스트 때 잇기 · 수동 메타 고침의 길(`link_from_eng_meta`)도
        refused = await onto.link_from_eng_meta(db, r)
        assert refused["ok"] is False and refused["error"] == "unlinked", refused
        # 사람이 손으로 같은 판에 다시 잇는다 — 기록이 지워지고, 되살린 선에 끊은 사람 · 때가 남지 않는다
        assert (await onto.set_revision(db, r, task_key=task, code="dv1", decided_by="kim@x", source="manual"))["ok"]
        assert await _tombstones(db, r.id) == [] and await onto.unlinked_reports(db, [r.id]) == {}
        live = (await db.execute(select(OntoRelation).where(
            OntoRelation.relation == onto.REL_MEASURED, OntoRelation.src_key == r.id)
            .execution_options(populate_existing=True))).scalars().all()
        assert [(e.dst_key, e.deleted, (e.properties or {}).get(onto.UNLINK_MARK)) for e in live] == \
            [(f"{task}@dv1", False, None)], [(e.dst_key, e.deleted, e.properties) for e in live]
        got = await onto.auto_link_tasks(db, report_ids=[r.id])
        assert (got["skipped_unlinked"], got["already"]) == (0, 1), got
    finally:
        await db.rollback()


async def test_clearing_the_record_makes_the_report_eligible_again(db):
    t = _tag()
    task = f"AL-{t}"
    try:
        _, s = await _owner(db)
        await _task(db, task)
        r = await _rep(db, s, project=task, code="dv1")
        assert (await onto.auto_link_tasks(db, report_ids=[r.id]))["linked"] == 1
        assert (await onto.unlink_revision(db, r, by="kim@x"))["ok"]
        cleared = await onto.clear_unlink(db, r)
        assert cleared["ok"] and cleared["was"] == [f"{task}@dv1"], cleared
        assert await _tombstones(db, r.id) == []
        got = await onto.auto_link_tasks(db, report_ids=[r.id])
        assert (got["linked"], got["skipped_unlinked"]) == (1, 0), got
        assert await _linked(db, r.id) == [f"{task}@dv1"]
        again = await onto.clear_unlink(db, r)
        assert again["ok"] is False and again["error"] == "not_unlinked", "없는 기록을 지운 척했다"
    finally:
        await db.rollback()


async def test_a_metadata_edit_does_not_relink_an_unlinked_report(db):
    """열린 점 2 — 수동 메타 고침(PATCH)은 인제스트 때 잇기를 다시 부른다. 끊은 리포트는 다시 잇지 않고 메타만 저장한다."""
    from app.modules.reports import services as rsvc
    t = _tag()
    task, other = f"AL-{t}", f"AL2-{t}"
    u, s = await _owner(db, commit=True)
    try:
        await _task(db, task)
        await _task(db, other)
        await db.commit()
        r = await _rep(db, s, project=task, code="dv1", commit=True)
        assert (await onto.link_from_eng_meta(db, r))["ok"]
        await db.commit()
        assert (await onto.unlink_revision(db, r, by="kim@x"))["ok"]
        await db.commit()
        r = await rsvc.update_report_meta(db, r, dev_rev="pv1")
        assert r.eng_meta["dev_revision"]["code"] == "pv1", "메타 고침 자체는 저장된다"
        r = await rsvc.update_report_meta(db, r, project=other)
        assert r.eng_meta["project"] == other
        assert await _linked(db, r.id) == [], "메타 고침이 끊은 리포트를 다시 이었다"
        assert [m.dst_key for m in await _tombstones(db, r.id)] == [f"{task}@dv1"], "기록이 지워졌다"
    finally:
        await _drop(db, u, s, keys=[task, other])


async def test_a_metadata_edit_moves_only_a_machine_link_and_only_on_project_or_stage(db, monkeypatch):
    """검토 R3 — 수동 메타 고침은 과제 · 개발단계가 바뀔 때만 선을 보고, 그때도 **기계가 이은** 선만 따라간다. 사람이 손으로
    확정한 선은 그대로다. 설계안 · DOE 만 고치면 선을 아예 보지 않는다."""
    from app.modules.reports import services as rsvc
    t = _tag()
    task, other = f"AL-{t}", f"AL2-{t}"
    u, s = await _owner(db, commit=True)
    try:
        await _task(db, task)
        await _task(db, other)
        await db.commit()
        human = await _rep(db, s, project=task, code="dv1", commit=True)
        assert (await onto.set_revision(db, human, task_key=task, code="pv1", decided_by="kim@x", source="manual"))["ok"]
        machine = await _rep(db, s, project=task, code="dv1", commit=True)
        assert (await onto.link_from_eng_meta(db, machine))["ok"]
        await db.commit()

        calls = []
        real = onto.link_from_eng_meta

        async def counted(sdb, rep):
            calls.append(rep.id)
            return await real(sdb, rep)

        monkeypatch.setattr(onto, "link_from_eng_meta", counted)
        human = await rsvc.update_report_meta(db, human, variation="A", doe="S1:c3")
        assert calls == [], "설계안 · DOE 만 고쳤는데 선을 다시 봤다"
        assert await _linked(db, human.id) == [f"{task}@pv1"]
        human = await rsvc.update_report_meta(db, human, project=other)
        assert await _linked(db, human.id) == [f"{task}@pv1"], "메타 고침이 사람이 확정한 판에서 리포트를 옮겼다"
        machine = await rsvc.update_report_meta(db, machine, project=other)
        assert await _linked(db, machine.id) == [f"{other}@dv1"], "기계가 이은 선이 바뀐 과제를 따라가지 않았다"
    finally:
        await _drop(db, u, s, keys=[task, other])


async def test_a_link_that_breaks_in_the_database_never_drops_the_metadata_save(db, monkeypatch):
    """인제스트 때 잇기(`_link_revision`)가 DB 쪽에서 깨져도(세션이 되감김 대기가 되는 오류) 메타 저장은 굳는다 — 잇기만 저장점에서
    되감긴다(재검토 11-12 rr1 — 예전엔 예외를 삼키고도 부르는 쪽의 커밋이 PendingRollbackError 로 깨져 인제스트는 리포트째 잃었다)."""
    from types import SimpleNamespace

    from sqlalchemy import text as sql

    from app.modules.reports import services as rsvc
    t = _tag()
    task, other = f"AL-{t}", f"AL2-{t}"
    u, s = await _owner(db, commit=True)
    # 고친 것이 무르면 세션이 되감김 대기라 객체 칸을 못 읽는다 — id 를 먼저 적어 두고 그것으로 치운다(남기지 않는다)
    mine = SimpleNamespace(id=u.id), SimpleNamespace(id=s.id)
    try:
        r = await _rep(db, s, project=task, code="dv1", commit=True)
        rid = r.id

        async def broken(sdb, rep):
            await sdb.execute(sql("select 1/0"))           # 바깥 트랜잭션에서 나면 세션째 되감김 대기가 되는 DB 오류
            return {"ok": True}

        monkeypatch.setattr(onto, "link_from_eng_meta", broken)
        await rsvc.update_report_meta(db, r, project=other)
        async with SessionLocal() as f:
            saved = await f.get(ImpactReport, rid)
            assert (saved.eng_meta or {}).get("project") == other, f"잇기가 깨져 메타 저장까지 잃었다: {saved.eng_meta}"
    finally:
        await _drop(db, *mine, keys=[task, other])


async def test_a_receive_leaves_an_unlinked_report_unlinked_and_counts_it(db, hub_on, monkeypatch, quiet_reflect):
    t = _tag()
    task, code = f"AL-{t}", f"ALC-{t}"
    u, s = await _owner(db, commit=True)
    r = await _rep(db, s, project=code, code="dv1", commit=True)
    real = onto.auto_link_tasks

    async def mine_only(sdb, *, report_ids=None):
        assert report_ids is None
        return await real(sdb, report_ids=[r.id])

    monkeypatch.setattr(plm_sync, "sync_all", _fake_receive(task, code))
    monkeypatch.setattr(onto, "auto_link_tasks", mine_only)
    runs: list[int] = []
    try:
        first = await plm_sync.sync_once(client=object())
        runs.append(first["run_id"])
        assert first["task_links"]["linked"] == 1, first["task_links"]
        assert (await onto.unlink_revision(db, r, by="kim@x"))["ok"]       # 사람이 끊는다
        await db.commit()
        second = await plm_sync.sync_once(client=object())
        runs.append(second["run_id"])
        links = second["task_links"]
        assert (links["skipped_unlinked"], links["linked"]) == (1, 0), links
        assert second["result"] == "ok", "끊은 리포트를 건너뛴 것은 문제가 아니다"
        assert await _linked(db, r.id) == [], "받기 뒤 자동 잇기가 사람이 끊은 리포트를 다시 이었다"
        run = (await db.execute(select(OntoSyncRun).where(OntoSyncRun.id == second["run_id"])
                                .execution_options(populate_existing=True))).scalar_one()
        assert run.counts["task_links"]["skipped_unlinked"] == 1
    finally:
        await _drop(db, u, s, keys=[task, code], runs=runs)


async def test_the_unlink_routes_record_show_and_clear(db):
    """REST — 끊기는 끊은 사람(로그인한 소유자)을 적고, 개정 보기가 기록을 보이고, 기록 지우기는 소유자만 · 지운 뒤 바로 한 번 잇는다."""
    from app.main import create_app
    from app.modules.ontology.routes import require_ontology
    t = _tag()
    task = f"AL-{t}"
    u, s = await _owner(db, commit=True)
    o, so = await _owner(db, commit=True)
    try:
        await _task(db, task)
        await db.commit()
        r = await _rep(db, s, project=task, code="dv1", commit=True)
        assert (await onto.link_from_eng_meta(db, r))["ok"]
        await db.commit()
        app = create_app()
        app.dependency_overrides[require_ontology] = lambda: {"enabled": True, "reason": None}
        mine = {"authorization": f"Bearer {security.create_access_token(u.id)}"}
        theirs = {"authorization": f"Bearer {security.create_access_token(o.id)}"}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                                     base_url="http://test") as c:
            cut = await c.delete(f"{P}/reports/{r.id}/revision", headers=mine)
            view = await c.get(f"{P}/reports/{r.id}/revision", headers=mine)
            nope = await c.delete(f"{P}/reports/{r.id}/revision/unlinked", headers=theirs)
            clear = await c.delete(f"{P}/reports/{r.id}/revision/unlinked", headers=mine)
            after = await c.get(f"{P}/reports/{r.id}/revision", headers=mine)
            twice = await c.delete(f"{P}/reports/{r.id}/revision/unlinked", headers=mine)
        assert cut.status_code == 200 and cut.json()["data"]["unlinked_by"] == u.email, cut.text[:300]
        v = view.json()["data"]
        assert v["linked"] is None and v["unlinked"]["by"] == u.email and v["unlinked"]["was"] == [f"{task}@dv1"], v
        assert nope.status_code == 404, "남의 리포트의 기록을 지웠다"
        assert clear.status_code == 200, clear.text[:300]
        cd = clear.json()["data"]
        assert cd["was"] == [f"{task}@dv1"] and cd["task_links"]["linked"] == 1, cd
        a = after.json()["data"]
        assert a["unlinked"] is None and a["linked"]["key"] == f"{task}@dv1", a
        assert twice.status_code == 409, "없는 기록을 지운 척했다"
    finally:
        await _drop(db, o, so)
        await _drop(db, u, s, keys=[task])


async def test_clearing_the_unlink_of_a_hub_unknown_name_brings_its_literal_line_back_at_once(db):
    """허브가 모르는 이름의 리포트 — 끊었다가 기록을 지우면 그 자리에서 끊기 전처럼 글자 그대로의 판에 다시 잇는다. 예전엔 지운 뒤 자동 잇기만
    돌아(허브가 아는 이름만 잇는다) 다음 메타 저장 때에야 선이 돌아왔다(기계 잇기 둘 P4). 응답의 `task_links` 는 예전 그대로 자동 잇기의 수다."""
    from app.main import create_app
    from app.modules.ontology.routes import require_ontology
    t = _tag()
    name = f"UNK-{t}"                                               # 허브가 모르는 이름
    u, s = await _owner(db, commit=True)
    try:
        r = await _rep(db, s, project=name, code="dv1", commit=True)
        assert (await onto.link_from_eng_meta(db, r))["key"] == f"{name}@dv1"
        await db.commit()
        app = create_app()
        app.dependency_overrides[require_ontology] = lambda: {"enabled": True, "reason": None}
        mine = {"authorization": f"Bearer {security.create_access_token(u.id)}"}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                                     base_url="http://test") as c:
            assert (await c.delete(f"{P}/reports/{r.id}/revision", headers=mine)).status_code == 200
            clear = await c.delete(f"{P}/reports/{r.id}/revision/unlinked", headers=mine)
            after = await c.get(f"{P}/reports/{r.id}/revision", headers=mine)
        assert clear.status_code == 200, clear.text[:300]
        assert clear.json()["data"]["task_links"]["linked"] == 0, clear.json()["data"]
        a = after.json()["data"]
        assert a["unlinked"] is None and (a["linked"] or {}).get("key") == f"{name}@dv1", a
    finally:
        await _drop(db, u, s, keys=[name])


# ── ⑥ 관리자 일괄 적용 — 자동 잇기와 같은 길 · 같은 기계 출처(검토 반영 11-11) ─────────────────────────
# 예전엔 manual 로 이어서 그새 끊은 기록을 지우고(R1) 주인이 확정한 판에서 옮기고(R4) 판에 관리자 이름을 찍었다.

async def test_the_admin_apply_respects_an_unlink_that_lands_after_it_read_its_plan(db, monkeypatch):
    """R1 — 적용이 계획을 읽은 직후 주인이 끊고 커밋해도, 적용은 그 끊음을 보고 건너뛴다(기록은 남는다)."""
    t = _tag()
    task = f"AL-{t}"
    u, s = await _owner(db, commit=True)
    try:
        await _task(db, task)
        await db.commit()
        r = await _rep(db, s, project=task, code="dv1", commit=True)
        assert (await onto.link_from_eng_meta(db, r))["ok"]
        await db.commit()
        real = onto.plan_task_links
        fired = []

        async def plan_then_owner_unlinks(sdb, **kw):
            got = await real(sdb, **kw)
            if not fired:
                fired.append(1)
                async with SessionLocal() as other:
                    rep = await other.get(ImpactReport, r.id)
                    assert (await onto.unlink_revision(other, rep, by="kim@x"))["ok"]
                    await other.commit()
            return got

        monkeypatch.setattr(onto, "plan_task_links", plan_then_owner_unlinks)
        done = await onto.apply_task_links(db, only=[task])
        await db.commit()
        monkeypatch.undo()
        assert fired and (done["skipped_unlinked"], done["linked"]) == (1, 0), done
        assert await _linked(db, r.id) == [] and [m.dst_key for m in await _tombstones(db, r.id)] == [f"{task}@dv1"], \
            "일괄 적용이 그새 끊은 기록을 지우고 다시 이었다"
    finally:
        await _drop(db, u, s, keys=[task])


async def test_the_admin_apply_keeps_an_owner_confirmed_report_and_stamps_no_admin(db):
    """R4 — 주인이 손으로 확정한 리포트는 일괄 적용이 옮기지 않고 `kept_manual` 로 센다. 이은 판에 관리자 이름이 없다."""
    t = _tag()
    task = f"AL-{t}"
    try:
        _, s = await _owner(db)
        await _task(db, task)
        mine = await _rep(db, s, project=task, code="dv1")
        assert (await onto.set_revision(db, mine, task_key=task, code="pv1", decided_by="kim@x", source="manual"))["ok"]
        other = await _rep(db, s, project=task, code="dv2")                     # 손대지 않은 리포트 — 이어져야 한다
        done = await onto.apply_task_links(db, only=[task])
        assert (done["kept_manual"], done["linked"], done["strings"]) == (1, 1, 1), done
        assert await _linked(db, mine.id) == [f"{task}@pv1"], "일괄 적용이 사람이 확정한 판에서 옮겼다"
        p = (await _rev(db, f"{task}@dv2")).properties
        assert p["rev_source"] == onto.SOURCE_RULE and "decided_by" not in p, p
        assert await _rev(db, f"{task}@dv1") is None, "옮기지도 않을 판을 만들었다"
    finally:
        await db.rollback()


async def test_the_admin_apply_is_refused_while_a_receive_holds_the_lock(db):
    """일괄 적용은 받기 뒤 자동 잇기와 같은 잠금을 건다 — 받는 중이면 409 busy(겹쳐 돌지 않는다)."""
    from app.main import create_app
    from app.modules.ontology.routes import require_ontology
    a, sa = await _owner(db, admin=True, commit=True)
    try:
        app = create_app()
        app.dependency_overrides[require_ontology] = lambda: {"enabled": True, "reason": None}
        async with SessionLocal() as holder:
            assert await plm_sync.try_lock(holder)                              # 받는 중이다
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                                         base_url="http://test") as c:
                r = await c.post(f"{P}/ontology/task-links/apply", json={"only": ["없는-문자열"]},
                                 headers={"authorization": f"Bearer {security.create_access_token(a.id)}"})
            await holder.rollback()
        msg = r.json()["message"]
        assert r.status_code == 409 and msg == plm_sync.BUSY_PRESS and plm_sync.LOCK_HOLDERS in msg, (r.status_code, r.text[:300])
    finally:
        await _drop(db, a, sa)



# ── ⑦ 기계 잇기의 판정은 하나다(사용자 결정 11-12 「허브에 있으면 판정을 따른다」) ───────────────────────
# 인제스트 때 잇기 · 수동 메타 고침(`link_from_eng_meta`)도 자동 잇기와 같은 판정을 따른다. 허브에서 풀리는 이름은 그 과제의 판에
# `rule` 로 잇고, 엇갈리면 잇지 않고(있던 선은 그대로 둔다), 허브가 아예 모르는 이름만 예전처럼 글자 그대로 `eng_meta` 로 잇는다.
# 「허브가 아는 이름」 은 거울에 있는 과제를 가리키는 원천이 하나라도 있는 이름이다 — 끝이 거울에 없는 우리 별칭만 맞는 이름은 허브가
# 모르는 이름이다(거울이 빈 박스에도 별칭은 생길 수 있다 — 그 박스의 반입 동작이 바뀌면 안 된다).
# 예전엔 두 길이 따로 봤다 — 반입마다 「과제코드@판」 헛 판이 남고, 값이 같은 메타 저장이 rule 선을 그리로 되돌리고, 엇갈린 이름을
# 글자 그대로 조용히 이었다(재검토 11-12 rr2 · rr2c). 과제·개정 기능이 꺼진 박스(옵션으로 껐다 · 옵션이 비었고 허브 설정이 없다)는
# 거울에 과제가 남아 있어도 판정 없이 어느 이름이든 글자 그대로 잇는다 — 판정한 결과를 보일 화면이 그 박스에는 없다(재검토 11-14
# 「항목 2」 1 · 이 파일의 시험은 `ontology_on` 으로 켜고 잰다).

async def _edge_of(db, rid: str) -> OntoRelation:
    """이 리포트의 살아 있는 선 하나(표시 — `link_source` · `linked_at` — 를 견줄 때 쓴다)."""
    return (await db.execute(select(OntoRelation).where(
        OntoRelation.relation == onto.REL_MEASURED, OntoRelation.src_type == onto.TYPE_REPORT,
        OntoRelation.src_key == rid, OntoRelation.deleted.is_(False))
        .execution_options(populate_existing=True))).scalar_one()


async def test_a_name_the_hub_does_not_know_is_linked_literally_as_before(db):
    """허브가 모르는 이름(거울에 과제명 · 과제코드 · 옛 과제명 · 별칭 · 이름 어느 것으로도 없다) — 예전처럼 수동 메타 글자 그대로 잇고
    `eng_meta` 로 적는다. 허브 없는 박스(dev)와 허브에 아직 없는 과제는 동작이 그대로다."""
    t = _tag()
    free = f"AL-{t}"
    try:
        _, s = await _owner(db)
        r = await _rep(db, s, project=free, code="dv1")
        got = await onto.link_from_eng_meta(db, r)
        assert got["ok"] and got["key"] == f"{free}@dv1" and got["task_unverified"], got
        assert await _linked(db, r.id) == [f"{free}@dv1"]
        assert (await _edge_of(db, r.id)).properties["link_source"] == "eng_meta"
        assert (await _rev(db, f"{free}@dv1")).properties["rev_source"] == "eng_meta"
        assert (await onto.linked_revision(db, r))["source"] == "eng_meta"
        assert await onto.mismatch(db, r) is None
        after = await onto.auto_link_tasks(db, report_ids=[r.id])       # 반입 뒤 잇기는 못 붙임으로 세기만 한다 — 선은 그대로다
        assert (after["linked"], after["already"], after["unmatched"]) == (0, 0, 1), after
        assert await _linked(db, r.id) == [f"{free}@dv1"]
    finally:
        await db.rollback()


@pytest.mark.parametrize("off", ["option", "no_hub"])
async def test_with_the_feature_off_the_two_linkers_stay_literal_whatever_the_mirror_holds(db, monkeypatch, off):
    """과제·개정 기능이 꺼진 박스는 거울로 판정하지 않는다 — 반입 때 잇기 · 수동 메타 고침이 예전 그대로(main 과 같은 길) 글자 그대로
    `eng_meta` 로 잇는다. 꺼지는 길은 둘이고 동작은 같다 — 옵션으로 껐다(`KOORM_ONTOLOGY=0` · 허브 설정은 있다), 허브 설정이 없다(옵션은
    비었다). 그런 박스에도 거울에는 과제가 남아 있을 수 있다(운영 덤프로 되살린 dev · 받다가 끈 박스). 그때 판정을 따르면 과제코드로
    적힌 리포트가 그 과제의 판에 `rule` 로 이어지고 엇갈린 이름은 선이 없는데, 그것을 보일 화면이 없다(개정 보기 · 미리 보기는 409 ·
    반입 뒤 잇기는 `skipped: off`) — 사용자 결정 11-12 의 「허브 없는 박스(dev)는 동작이 그대로다」 가 깨졌던 자리(재검토 11-14
    「항목 2」 1). 예전 그대로라 허브가 바꾼 옛 과제명만은 지금 과제명으로 풀어 잇는다(`current_key` — 안 풀면 같은 판이 둘이 된다)."""
    from types import SimpleNamespace

    from app.config import settings
    from app.modules.reports import services as rsvc
    from app.shared.features import ontology_enabled
    monkeypatch.setattr(settings, "ontology", "0" if off == "option" else "")
    monkeypatch.setattr(settings, "sp_core_url", "http://hub.test/api" if off == "option" else "")
    monkeypatch.setattr(settings, "sp_core_token", "tok" if off == "option" else "")
    assert not ontology_enabled(), "이 시험은 기능이 꺼진 박스를 잰다"
    t = _tag()
    a, code, b1, b2, both, old, new = (f"{p}-{t}" for p in ("AL", "ALC", "ALB", "ALD", "ALE", "ALO", "ALN"))
    u, s = await _owner(db, commit=True)
    mine = SimpleNamespace(id=u.id), SimpleNamespace(id=s.id)

    async def literal(r, key: str, why: str) -> None:
        assert await _linked(db, r.id) == [key], why
        assert (await _edge_of(db, r.id)).properties["link_source"] == "eng_meta", why
        assert (await _rev(db, key)).properties["rev_source"] == "eng_meta", why

    try:
        await _task(db, a, task_code=code)                         # 켜져 있으면 code 는 a 의 판에 rule 로 붙는 이름이다
        await _task(db, b1, task_code=both)                        # 켜져 있으면 both 는 엇갈려 잇지 않는 이름이다
        await _task(db, b2, task_code=both)
        await _task(db, old)
        await sp_core.save_rows(db, onto.TYPE_TASK, [{"key": new, "label": f"과제 {new}", "status": "active", "updated_at": "T2",
                                                      "renamed_from": old, "previous_keys": [old]}])
        await db.commit()

        r = await _rep(db, s, project=code, code="dv1", commit=True)
        await rsvc._link_revision(db, r)                           # ingest_report 의 차례 — 넣고 커밋 전에 잇기
        await db.commit()
        await literal(r, f"{code}@dv1", "꺼진 박스의 반입이 거울로 판정했다(과제코드로 풀었다)")
        assert await _rev(db, f"{a}@dv1") is None, "꺼진 박스가 과제코드의 과제에 판을 만들었다"
        assert (await onto.link_report(db, r))["skipped"] == "off"   # 반입 뒤 잇기는 꺼져 있다고만 말한다 — 선은 그대로다
        await literal(r, f"{code}@dv1", "꺼져 있다고 말한 반입 뒤 잇기가 선을 건드렸다")

        r2 = await _rep(db, s, project=both, code="dv1", commit=True)
        await rsvc._link_revision(db, r2)
        await db.commit()
        await literal(r2, f"{both}@dv1", "꺼진 박스의 반입이 엇갈린 이름을 잇지 않았다 — 그 사실을 보일 화면이 없다")

        r3 = await _rep(db, s, project=old, code="dv1", commit=True)
        await rsvc._link_revision(db, r3)
        await db.commit()
        await literal(r3, f"{new}@dv1", "허브가 바꾼 옛 과제명은 꺼져 있어도 지금 과제명으로 푼다(예전 그대로)")

        r = await rsvc.update_report_meta(db, r, dev_rev="dv2")     # 메타 고침 — 판만
        await literal(r, f"{code}@dv2", "꺼진 박스의 메타 고침이 거울로 판정했다")
        r = await rsvc.update_report_meta(db, r, project=both)      # 메타 고침 — 켜져 있으면 엇갈려 옛 선에 머무는 이름으로
        await literal(r, f"{both}@dv2", "꺼진 박스의 메타 고침이 선을 옛 과제에 남겼다")
        for k in (a, b1, b2):
            assert await _rev(db, f"{k}@dv1") is None and await _rev(db, f"{k}@dv2") is None, f"거울의 과제 {k} 에 판이 생겼다"

        # 나중에 켜면 — 꺼져 있던 때의 글자 그대로의 선은 굳지 않는다. 자동 잇기가 하나로 풀리는 이름의 기계 선을 판정대로 옮기고,
        # 하나로 정해지지 않는 이름은 후보로 세기만 한다(선은 그대로다).
        r4 = await _rep(db, s, project=code, code="dv3", commit=True)
        await rsvc._link_revision(db, r4)
        await db.commit()
        await literal(r4, f"{code}@dv3", "꺼진 박스의 반입이 거울로 판정했다")
        monkeypatch.setattr(settings, "ontology", "1")
        got = await onto.auto_link_tasks(db, report_ids=[r.id, r2.id, r3.id, r4.id])
        await db.commit()
        assert (got["linked"], got["already"], got["candidates"], got["unmatched"]) == (1, 1, 1, 0), got
        assert await _linked(db, r4.id) == [f"{a}@dv3"], "켠 뒤 자동 잇기가 과제코드로 적힌 리포트를 그 과제의 판으로 옮기지 않았다"
        assert (await _edge_of(db, r4.id)).properties["link_source"] == onto.SOURCE_RULE
        assert await _linked(db, r3.id) == [f"{new}@dv1"], "옛 과제명의 리포트는 이미 지금 과제의 판에 있다(already)"
        assert (await _linked(db, r.id), await _linked(db, r2.id)) == ([f"{both}@dv2"], [f"{both}@dv1"]), "엇갈린 이름의 선을 건드렸다"
    finally:
        await _drop(db, *mine, keys=[a, code, b1, b2, both, old, new])


async def test_a_task_code_name_links_straight_to_its_task_and_a_same_value_edit_changes_nothing(db):
    """과제코드로 적힌 리포트 — 인제스트 때 잇기가 자동 잇기와 같은 판정으로 그 과제의 판에 바로 잇는다(`rule`). 「과제코드@판」 헛 판을
    만들지 않고, 반입 뒤 잇기는 `already` 로 세고, 값이 같은 메타 저장(화면에서 「저장」 만 누름)은 선도 그 표시(`linked_at`)도 판도
    건드리지 않는다(재검토 11-12 rr2 — 예전엔 글자 그대로 `과제코드@판` 을 먼저 만들었고, 값이 같은 저장이 rule 선을 그리로 되돌렸다)."""
    from types import SimpleNamespace

    from app.modules.reports import services as rsvc
    t = _tag()
    task, code = f"AL-{t}", f"ALC-{t}"
    u, s = await _owner(db, commit=True)
    mine = SimpleNamespace(id=u.id), SimpleNamespace(id=s.id)      # 빨간 실행에서도 치울 수 있게 id 를 먼저 적어 둔다
    try:
        await _task(db, task, task_code=code)
        await db.commit()
        r = await _rep(db, s, project=code, code="dv1", commit=True)
        await rsvc._link_revision(db, r)                           # ingest_report 의 차례 — 넣고 커밋 전에 잇기
        await db.commit()
        assert await _linked(db, r.id) == [f"{task}@dv1"], "과제코드로 풀리는 이름을 글자 그대로 이었다"
        assert await _rev(db, f"{code}@dv1") is None, "「과제코드@판」 헛 판을 만들었다"
        before = dict((await _edge_of(db, r.id)).properties)
        rev_before = dict((await _rev(db, f"{task}@dv1")).properties)
        assert (before["link_source"], rev_before["rev_source"]) == (onto.SOURCE_RULE, onto.SOURCE_RULE), (before, rev_before)
        got = await onto.auto_link_tasks(db, report_ids=[r.id])    # 반입 뒤 잇기 — 이미 이어져 있다
        await db.commit()
        assert (got["linked"], got["already"]) == (0, 1), got

        r = await rsvc.update_report_meta(db, r, dev_rev="dv1")    # 값이 같은 고침
        assert await _linked(db, r.id) == [f"{task}@dv1"], "값이 같은 메타 고침이 선을 옮겼다"
        assert dict((await _edge_of(db, r.id)).properties) == before, "값이 같은 메타 고침이 선의 표시를 다시 찍었다"
        assert dict((await _rev(db, f"{task}@dv1")).properties) == rev_before, "값이 같은 메타 고침이 판을 다시 썼다"
        assert await _rev(db, f"{code}@dv1") is None
        assert await onto.mismatch(db, r) is None, "과제코드로 바르게 이어진 선을 어긋남으로 말했다"
    finally:
        await _drop(db, *mine, keys=[task, code])


async def test_an_alias_line_stays_when_a_hub_task_later_takes_the_alias_text(db):
    """사람이 별칭 X → A 를 적었고 리포트가 X 로 들어와 A 의 판에 이어졌다. 나중에 허브가 key 가 X 인 과제를 내면 그 이름은 엇갈림
    (후보)이 된다 — 자동 잇기도 값이 같은 메타 저장도 선을 X 의 판으로 옮기지 않는다(재검토 11-12 rr2c — 예전엔 「저장」 한 번이
    글자 그대로 X@판으로 옮겼다). 엇갈린 동안 화면은 「다르다」 로 말한다 — 사람이 고른다."""
    from types import SimpleNamespace

    from app.modules.reports import services as rsvc
    t = _tag()
    a, x = f"AL-{t}", f"ALX-{t}"
    u, s = await _owner(db, commit=True)
    mine = SimpleNamespace(id=u.id), SimpleNamespace(id=s.id)
    try:
        await _task(db, a)
        assert (await onto.confirm_alias(db, alias=x, key=a, by="kim@x"))["ok"]
        await db.commit()
        r = await _rep(db, s, project=x, code="dv1", commit=True)
        await rsvc._link_revision(db, r)
        await db.commit()
        assert await _linked(db, r.id) == [f"{a}@dv1"], "별칭으로 풀리는 이름을 글자 그대로 이었다"
        assert await _rev(db, f"{x}@dv1") is None
        assert await onto.mismatch(db, r) is None, "별칭으로 바르게 이어진 선을 어긋남으로 말했다"

        await _task(db, x)                                         # 나중에 허브가 같은 글자의 과제를 낸다(R8)
        await db.commit()
        got = await onto.auto_link_tasks(db, report_ids=[r.id])
        await db.commit()
        assert (got["linked"], got["already"], got["candidates"]) == (0, 0, 1), got
        r = await rsvc.update_report_meta(db, r, dev_rev="dv1")    # 값이 같은 저장
        assert await _linked(db, r.id) == [f"{a}@dv1"], "메타 저장 한 번이 별칭으로 이은 리포트를 같은 글자의 허브 과제로 옮겼다"
        assert await _rev(db, f"{x}@dv1") is None, "엇갈린 이름의 판을 만들었다"
        assert (await onto.mismatch(db, r))["kind"] == "differs"
    finally:
        await _drop(db, *mine, keys=[a, x])


async def test_a_name_that_disagrees_is_not_linked_and_shows_as_a_candidate(db):
    """엇갈린 이름(사람이 붙인 별칭 X → A 와 key 가 X 인 허브 과제) — 인제스트 때 잇기도 잇지 않는다(`undecided`). 아무것도 쓰지
    않는다 — 판도 선도 만들지 않고, 미리 보기에 후보(엇갈림)로 보여 사람이 고른다(재검토 11-12 rr2 — 예전엔 글자 그대로 X 의 판에
    조용히 이었다)."""
    t = _tag()
    a, x = f"AL-{t}", f"ALX-{t}"
    try:
        _, s = await _owner(db)
        await _task(db, a)
        await _task(db, x)
        assert (await onto.confirm_alias(db, alias=x, key=a, by="kim@x"))["ok"]
        r = await _rep(db, s, project=x, code="dv1")
        got = await onto.link_from_eng_meta(db, r)
        assert got["ok"] is False and got["error"] == "undecided", got
        assert await _linked(db, r.id) == [], "엇갈린 이름을 조용히 이었다"
        assert await _rev(db, f"{x}@dv1") is None and await _rev(db, f"{a}@dv1") is None, "잇지도 않을 판을 만들었다"
        after = await onto.auto_link_tasks(db, report_ids=[r.id])
        assert (after["linked"], after["already"], after["candidates"]) == (0, 0, 1), after
        entry = (await onto.plan_task_links(db, scope=ImpactReport.id.in_([r.id])))["plan"][0]
        assert entry["verdict"] == "proposal" and entry["ambiguous"], entry
        assert {a, x} <= {c["key"] for c in entry["candidates"]}, entry
    finally:
        await db.rollback()


@needs_sphere
async def test_an_import_with_an_undecided_name_makes_no_line_and_counts_a_candidate(db):
    """종단 — 과제코드가 두 과제에 걸린 이름으로 반입한다. 리포트는 들어오고 수동 메타도 그대로 저장되지만 선은 없다. 반입 응답의
    `task_links` 는 후보 하나로 세고, 미리 보기는 그 이름을 후보(엇갈림)로 보인다."""
    from types import SimpleNamespace

    from app.modules.reports import services as rsvc
    t = _tag()
    b, c, code = f"ALB-{t}", f"ALD-{t}", f"ALC-{t}"
    u, s = await _owner(db, commit=True)
    mine = SimpleNamespace(id=u.id), SimpleNamespace(id=s.id)
    try:
        await _task(db, b, task_code=code)
        await _task(db, c, task_code=code)
        await db.commit()
        rep = await rsvc.ingest_report(db, s, filename="Test_001_report.html", raw=_SPHERE.read_bytes(),
                                       project=code, dev_rev="dv1")
        assert rep.n_cases > 0 and rep.eng_meta["project"] == code, "잇지 못한다고 반입 · 수동 메타를 잃었다"
        links = rep.auto_task_links
        assert (links["reports"], links["linked"], links["already"], links["candidates"]) == (1, 0, 0, 1), links
        assert await _linked(db, rep.id) == [], "엇갈린 이름을 반입 때 조용히 이었다"
        for k in (b, c, code):
            assert await _rev(db, f"{k}@dv1") is None, f"잇지도 않을 판 {k}@dv1 을 만들었다"
        entry = (await onto.plan_task_links(db, scope=ImpactReport.id.in_([rep.id])))["plan"][0]
        assert entry["verdict"] == "proposal" and entry["ambiguous"], entry
        assert await onto.mismatch(db, rep) is None                # 선이 없으면 어긋남도 없다
    finally:
        await _drop(db, *mine, keys=[b, c, code])


async def test_a_metadata_edit_to_an_undecided_name_leaves_the_machine_line_where_it_is(db):
    """기계가 이은 리포트의 과제를 엇갈린 이름으로 고친다 — 메타는 저장되고, 옛 기계 선은 옮기지도 떼지도 않는다(그 이름의 판도
    만들지 않는다). 화면은 「수동 메타와 이어진 개정이 다르다」 로 말하고 미리 보기는 그 이름을 후보로 보인다 — 사람이 고른다."""
    from types import SimpleNamespace

    from app.modules.reports import services as rsvc
    t = _tag()
    a, b, c, code = f"AL-{t}", f"ALB-{t}", f"ALD-{t}", f"ALC-{t}"
    u, s = await _owner(db, commit=True)
    mine = SimpleNamespace(id=u.id), SimpleNamespace(id=s.id)
    try:
        await _task(db, a)
        await _task(db, b, task_code=code)
        await _task(db, c, task_code=code)
        await db.commit()
        r = await _rep(db, s, project=a, code="dv1", commit=True)
        await rsvc._link_revision(db, r)
        await db.commit()
        assert await _linked(db, r.id) == [f"{a}@dv1"]
        before = dict((await _edge_of(db, r.id)).properties)

        r = await rsvc.update_report_meta(db, r, project=code)
        assert r.eng_meta["project"] == code, "메타 고침 자체는 저장된다"
        assert await _linked(db, r.id) == [f"{a}@dv1"], "엇갈린 이름으로 고쳤는데 옛 기계 선을 옮기거나 뗐다"
        assert dict((await _edge_of(db, r.id)).properties) == before
        assert await _rev(db, f"{code}@dv1") is None, "엇갈린 이름의 판을 만들었다"
        mm = await onto.mismatch(db, r)
        assert mm["kind"] == "differs" and mm["linked"] == f"{a}@dv1", mm
        entry = (await onto.plan_task_links(db, scope=ImpactReport.id.in_([r.id])))["plan"][0]
        assert entry["verdict"] == "proposal" and entry["ambiguous"], entry
    finally:
        await _drop(db, *mine, keys=[a, b, c, code])


async def test_a_name_whose_only_match_is_an_alias_to_a_task_not_in_the_mirror_is_linked_literally(db):
    """끝이 거울에 없는 우리 별칭**만** 맞는 이름(허브에서 지워짐 · 받은 적 없음)은 허브가 모르는 이름이다 — 인제스트 때 잇기는 예전처럼
    글자 그대로 `eng_meta` 로 잇는다. 거울이 빈 박스(dev)에도 별칭은 생길 수 있다(`confirm_alias` 는 끝이 거울에 있는지 보지 않는다) —
    그 박스의 반입 동작이 바뀌면 안 된다(사용자 결정 11-12 「허브 없는 박스는 동작이 그대로다」). 미리 보기는 여전히 `alias_missing`
    으로 까닭을 보이고, 뒤이은 자동 잇기(반입 뒤 · 받기 뒤 — 같은 함수)는 그 선을 옮기지도 떼지도 다시 찍지도 않는다."""
    t = _tag()
    word, gone = f"별칭-{t}", f"AL-{t}"
    try:
        _, s = await _owner(db)
        assert (await onto.confirm_alias(db, alias=word, key=gone, by="kim@x"))["ok"]
        r = await _rep(db, s, project=word, code="dv1")
        got = await onto.link_from_eng_meta(db, r)
        assert got["ok"] and got["key"] == f"{word}@dv1" and got["task_unverified"], got
        assert await _linked(db, r.id) == [f"{word}@dv1"], "끝이 거울에 없는 별칭뿐인 이름을 예전처럼 글자 그대로 잇지 않았다"
        edge = dict((await _edge_of(db, r.id)).properties)
        assert edge["link_source"] == "eng_meta", edge
        assert (await _rev(db, f"{word}@dv1")).properties["rev_source"] == "eng_meta"
        assert await _rev(db, f"{gone}@dv1") is None, "거울에 없는 별칭의 끝으로 판을 만들었다"
        assert await onto.mismatch(db, r) is None                   # 글자 그대로 이은 선은 어긋남이 아니다
        entry = (await onto.plan_task_links(db, scope=ImpactReport.id.in_([r.id])))["plan"][0]
        assert entry["verdict"] != "links" and entry["alias_missing"] == gone, entry
        after = await onto.auto_link_tasks(db, report_ids=[r.id])
        assert (after["linked"], after["already"], after["candidates"] + after["unmatched"]) == (0, 0, 1), after
        assert await _linked(db, r.id) == [f"{word}@dv1"], "자동 잇기가 글자 그대로 이은 선을 옮기거나 뗐다"
        assert dict((await _edge_of(db, r.id)).properties) == edge, "자동 잇기가 선의 표시를 다시 찍었다"
        # 별칭의 끝이 거울에 오면(받기) 여느 늦게 풀리는 이름처럼 자동 잇기가 그 과제의 판으로 옮긴다 — 글자 그대로의 선은 막다른 길이 아니다
        await _task(db, gone)
        moved = await onto.auto_link_tasks(db, report_ids=[r.id])
        assert moved["linked"] == 1 and await _linked(db, r.id) == [f"{gone}@dv1"], moved
        assert (await _edge_of(db, r.id)).properties["link_source"] == onto.SOURCE_RULE
        assert await onto.mismatch(db, r) is None
    finally:
        await db.rollback()


async def test_a_dangling_alias_beside_a_hub_match_is_undecided_and_nothing_is_written(db):
    """끝이 거울에 없는 우리 별칭과 거울의 과제를 가리키는 다른 원천(과제코드)이 **함께** 맞는다 — 허브가 아는 이름이고 둘이 엇갈린다.
    인제스트 때 잇기도 자동 잇기와 같은 판정으로 잇지 않는다(`undecided` — 판도 선도 쓰지 않는다. 별칭만 맞을 때와 달리 글자 그대로
    잇지도 않는다). 미리 보기는 그 과제와 별칭의 끝(까닭과 함께 — D10 ①)을 후보로, 별칭의 끝을 `alias_missing` 으로 보인다 — 사람이
    별칭을 떼거나 고른다."""
    t = _tag()
    task, word, gone = f"AL-{t}", f"ALC-{t}", f"ALG-{t}"
    try:
        _, s = await _owner(db)
        await _task(db, task, task_code=word)
        assert (await onto.confirm_alias(db, alias=word, key=gone, by="kim@x"))["ok"]
        r = await _rep(db, s, project=word, code="dv1")
        got = await onto.link_from_eng_meta(db, r)
        assert got["ok"] is False and got["error"] == "undecided", got
        assert await _linked(db, r.id) == [], "끝 없는 별칭과 엇갈린 이름을 이었다"
        for k in (word, task, gone):
            assert await _rev(db, f"{k}@dv1") is None, f"잇지도 않을 판 {k}@dv1 을 만들었다"
        after = await onto.auto_link_tasks(db, report_ids=[r.id])
        assert (after["linked"], after["already"], after["candidates"]) == (0, 0, 1), after
        entry = (await onto.plan_task_links(db, scope=ImpactReport.id.in_([r.id])))["plan"][0]
        assert entry["verdict"] == "proposal" and entry["ambiguous"] and entry["alias_missing"] == gone, entry
        assert [c["key"] for c in entry["candidates"] if c["rank"] == -1] == [task, gone], entry     # 별칭의 끝도 까닭과 함께(D10 ①)
    finally:
        await db.rollback()


async def test_the_revision_view_names_an_alias_whose_task_is_not_in_the_mirror(db):
    """리포트의 개정 보기(`GET /reports/{id}/revision`)의 `alias_missing` — 그런 별칭이 없으면 칸은 있고 null 이다. 사람이 붙인 별칭이
    거울에 없는 과제를 가리키면 그 과제의 key 다(화면이 「이 별칭 때문에 허브 과제에 잇지 않았다」 를 보인다 — SRC-09~11 재검토 M7g:
    이 칸을 응답에서 빼도 초록이었다)."""
    from types import SimpleNamespace

    from app.main import create_app
    from app.modules.ontology.routes import require_ontology
    t = _tag()
    word, gone = f"별칭-{t}", f"AL-{t}"
    u, s = await _owner(db, commit=True)
    mine = SimpleNamespace(id=u.id), SimpleNamespace(id=s.id)      # 빨간 실행에서도 치울 수 있게 id 를 먼저 적어 둔다
    try:
        r = await _rep(db, s, project=word, code="dv1", commit=True)
        app = create_app()
        app.dependency_overrides[require_ontology] = lambda: {"enabled": True, "reason": None}
        h = {"authorization": f"Bearer {security.create_access_token(u.id)}"}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                                     base_url="http://test") as c:
            before = await c.get(f"{P}/reports/{r.id}/revision", headers=h)
            assert before.status_code == 200, before.text[:200]
            b = before.json()["data"]
            assert "alias_missing" in b and b["alias_missing"] is None, b
            assert (await onto.confirm_alias(db, alias=word, key=gone, by="kim@x"))["ok"]
            await db.commit()
            after = await c.get(f"{P}/reports/{r.id}/revision", headers=h)
        assert after.status_code == 200 and after.json()["data"]["alias_missing"] == gone, after.text[:300]
    finally:
        await _drop(db, *mine, keys=[gone])


async def test_an_alias_follows_a_renamed_task_and_a_merged_one_but_not_a_deleted_one(db):
    """사람이 붙인 별칭의 끝이 허브가 이름을 바꾼 **옛 과제명**이면 지금 이름의 과제로 본다(재검토 11-14 F-05) — 리포트에 적힌 이름을 풀
    때와 같다. 예전엔 「끝이 거울에 없는 별칭」 으로 읽혀 그 이름의 리포트를 잇지 못했다. 이런 별칭은 이름이 바뀐 뒤 옛 이름으로 붙였거나
    이름 바뀜 옮기기가 미뤄진 동안 생기고, 다음 받기가 별칭 표를 새 key 로 고쳐 쓴다(10-30 결정 — 별칭 표의 대상도 저절로 옮긴다).
    합쳐 없어진 과제를 가리키는 별칭은 합친 곳으로 따라간다(사용자 결정 D10 ① — 예전엔 `alias_missing` 이었다. 이름을 푸는 일이고, 우리
    개정을 옮기는 것은 그대로 알리고 사람이 옮긴다). 지운 과제를 가리키는 별칭은 따라갈 곳이 없어 `alias_missing` 이고 그 끝이 까닭과 함께
    후보다(저절로 잇지 않는다)."""
    t = _tag()
    a, n, m, into = f"AL-{t}", f"ALN-{t}", f"ALM-{t}", f"ALT-{t}"
    word, word2 = f"별칭-{t}", f"별칭2-{t}"
    try:
        _, s = await _owner(db)
        await _task(db, a)
        await sp_core.save_rows(db, onto.TYPE_TASK, [{"key": n, "label": f"과제 {n}", "status": "active", "updated_at": "T2",
                                                      "renamed_from": a, "previous_keys": [a]}])
        assert (await onto.confirm_alias(db, alias=word, key=a, by="kim@x"))["ok"]      # 이름이 바뀐 뒤 옛 이름으로 붙였다
        assert await onto.resolve_task(db, word) == (n, "alias"), "옛 과제명을 가리키는 별칭을 지금 이름으로 풀지 않았다"
        r = await _rep(db, s, project=word, code="dv1")
        entry = (await onto.plan_task_links(db, scope=ImpactReport.id.in_([r.id])))["plan"][0]
        assert (entry["verdict"], entry["task_key"], entry["how"]) == ("links", n, "alias"), entry
        assert "alias_missing" not in entry, entry
        got = await onto.link_from_eng_meta(db, r)
        assert got["ok"] and got["key"] == f"{n}@dv1", got
        assert await _linked(db, r.id) == [f"{n}@dv1"]
        assert (await _edge_of(db, r.id)).properties["link_source"] == onto.SOURCE_RULE
        for k in (a, word):
            assert await _rev(db, f"{k}@dv1") is None, f"옛 이름 · 별칭 글자로 판 {k}@dv1 을 만들었다"
        assert await onto.mismatch(db, r) is None
        # 다음 받기가 별칭 표를 새 key 로 고쳐 쓴다 — 그 뒤에도 같은 과제로 풀린다
        assert (await onto.reflect_after_sync(db))["aliases"] >= 1
        assert (await db.execute(select(OntoAlias.key).where(OntoAlias.alias == word))).scalar_one() == n
        assert await onto.resolve_task(db, word) == (n, "alias")

        await _task(db, m)
        await _task(db, into)
        await sp_core.save_rows(db, onto.TYPE_TASK, [{"key": m, "deleted": True, "merged_into": into, "status": "active",
                                                      "updated_at": "T2"}])
        assert (await onto.confirm_alias(db, alias=word2, key=m, by="kim@x"))["ok"]
        assert await onto.resolve_task(db, word2) == (into, "alias"), "합쳐 없어진 과제를 가리키는 별칭이 합친 곳으로 따라가지 않았다"
        r2 = await _rep(db, s, project=word2, code="dv1")
        entry2 = (await onto.plan_task_links(db, scope=ImpactReport.id.in_([r2.id])))["plan"][0]
        assert (entry2["verdict"], entry2["task_key"], entry2["how"]) == ("links", into, "alias"), entry2
        assert "alias_missing" not in entry2, entry2

        d, word3 = f"ALD-{t}", f"별칭3-{t}"
        await _task(db, d)
        await sp_core.save_rows(db, onto.TYPE_TASK, [{"key": d, "deleted": True, "status": "active", "updated_at": "T2"}])
        assert (await onto.confirm_alias(db, alias=word3, key=d, by="kim@x"))["ok"]
        assert await onto.resolve_task(db, word3) == ("", ""), "지운 과제를 가리키는 별칭을 이었다"
        r3 = await _rep(db, s, project=word3, code="dv1")
        entry3 = (await onto.plan_task_links(db, scope=ImpactReport.id.in_([r3.id])))["plan"][0]
        assert (entry3["verdict"], entry3["alias_missing"]) == ("proposal", d), entry3
        assert [c["key"] for c in entry3["candidates"]] == [d] and "허브에서 지워졌습니다" in entry3["candidates"][0]["why"], entry3
        assert (await onto.auto_link_tasks(db, report_ids=[r3.id]))["linked"] == 0
    finally:
        await db.rollback()


async def test_a_report_already_on_a_merged_tasks_revision_stays_there_until_the_admin_moves_it(db):
    """사용자 결정 12-03 「이미 이어진 것은 옮기지 않는다」 — 별칭의 끝이 합쳐진 과제면 그 이름은 합친 곳으로 풀리지만(D10 ①), 그것은 아직 안
    이은 리포트를 이을 때뿐이다. 이미 합쳐진 과제의 판에 이어진 리포트는 받기 뒤 자동 잇기 · 일괄 적용 · 메타 다시 저장이 옮기지 않고
    `kept_merged` 로 센다 — 합쳐진 과제명 그대로 적힌 리포트도 같다(그 이름도 합친 곳으로 풀린다 — 12-03 F-12, 예전엔 아무 데로도 안 풀려
    못 붙임이었다). 관리 화면의 합친 과제 목록이 둘 다 세며, 관리자가 「합친 과제 옮기기」 로 옮긴다(10-30 「알리고 사람이 옮긴다」).
    예전(042edcfc 뒤)엔 별칭으로 적힌 리포트만 조용히 합친 곳의 새 판으로 옮겨져 같은 판의 리포트가 둘로 갈렸다(검토 rv_beta2 탐침 4)."""
    t = _tag()
    a, c, word = f"ALA-{t}", f"ALC-{t}", f"별칭M-{t}"
    try:
        _, s = await _owner(db)
        await _task(db, a)
        await _task(db, c)
        assert (await onto.confirm_alias(db, alias=word, key=a, by="kim@x"))["ok"]
        r1 = await _rep(db, s, project=word, code="dv1")        # 별칭 이름으로 적힌 리포트
        r2 = await _rep(db, s, project=a, code="dv1")           # 과제명 그대로 적힌 리포트
        for r in (r1, r2):
            assert (await onto.link_from_eng_meta(db, r))["key"] == f"{a}@dv1"
        await sp_core.save_rows(db, onto.TYPE_TASK, [{"key": a, "deleted": True, "merged_into": c, "status": "active",
                                                      "updated_at": "T2"}])
        assert await onto.resolve_task(db, word) == (c, "alias"), "이름 풀기는 그대로 합친 곳을 따른다(D10 ①)"
        assert await onto.resolve_task(db, a) == (c, "exact"), "합쳐진 과제의 제 이름도 합친 곳을 따른다(12-03 F-12)"
        seen = await onto.plan_task_links(db, scope=ImpactReport.id.in_([r1.id, r2.id]), count_kept=True)
        assert seen["counts"]["kept_merged"] == 2, seen["counts"]       # 미리 보기도 적용 · 자동 잇기와 같은 수를 낸다

        got = await onto.auto_link_tasks(db, report_ids=[r1.id, r2.id])
        assert (got["linked"], got["kept_merged"], got["already"], got["unmatched"]) == (0, 2, 0, 0), got
        for r in (r1, r2):                      # 메타를 다시 저장해도(인제스트 · 메타 고침의 잇기) 옮기지 않는다
            assert (await onto.link_from_eng_meta(db, r))["error"] == "kept_merged"
        assert await _linked(db, r1.id) == [f"{a}@dv1"] and await _linked(db, r2.id) == [f"{a}@dv1"], "합친 곳으로 옮겼다"
        assert await _rev(db, f"{c}@dv1") is None, "합친 곳에 새 판을 만들었다"
        applied = await onto.apply_task_links(db, only=[word])          # 관리자 일괄 적용도 같은 길 — 옮기지 않는다
        assert (applied["linked"], applied["kept_merged"]) == (0, 1), applied
        waiting = [m for m in await onto.merged_tasks(db) if m["key"] == a]
        assert waiting and (waiting[0]["revisions"], waiting[0]["reports"], waiting[0]["into"]) == ([f"{a}@dv1"], 2, c), waiting

        # 아직 안 이은 리포트는 그 이름으로 합친 곳에 잇는다 — 자동 잇기도 반입 때 잇기도
        r3 = await _rep(db, s, project=word, code="dv2")
        assert (await onto.auto_link_tasks(db, report_ids=[r3.id]))["linked"] == 1
        assert await _linked(db, r3.id) == [f"{c}@dv2"]
        r4 = await _rep(db, s, project=word, code="dv1")
        assert (await onto.link_from_eng_meta(db, r4))["key"] == f"{c}@dv1"
        r5 = await _rep(db, s, project=a, code="dv3")           # 합쳐진 과제명으로 새로 들어온 리포트도 합친 곳에(12-03 F-12)
        assert (await onto.link_from_eng_meta(db, r5))["key"] == f"{c}@dv3"
        assert await _rev(db, f"{a}@dv3") is None, "합쳐진 과제명 글자 그대로의 판을 만들었다"

        # 관리자가 옮기면 둘 다 합친 곳의 판에 모이고, 다음 자동 잇기는 쓰지 않는다
        moved = await onto.move_merged_task(db, a, by="admin@x")
        assert moved["ok"], moved
        for r in (r1, r2, r4):
            assert await _linked(db, r.id) == [f"{c}@dv1"], r.id
        again = await onto.auto_link_tasks(db, report_ids=[r1.id, r2.id, r3.id, r4.id, r5.id])
        assert (again["linked"], again["kept_merged"], again["already"]) == (0, 0, 5), again
    finally:
        await db.rollback()


@pytest.mark.parametrize("switch", ["on", "off"])
async def test_an_ingest_naming_a_merged_task_does_not_revive_its_folded_revision_as_merged(db, monkeypatch, switch):
    """합친 과제를 옮겨 그 판(A@dv1)이 합친 곳의 판(B@dv1)으로 접힌 뒤에, 리포트가 아직 합쳐진 과제명 A 로 들어오면 — 과제·개정 기능이
    켜져 있으면 그 이름은 합친 곳으로 풀려 B@dv1 에 잇는다(사용자 결정 12-03 F-12 — 새로 잇는 리포트만. 접힌 판은 접힌 채다). 꺼진 박스는
    거울로 판정하지 않아 글자 그대로 A@dv1 에 잇는다 — 그때 접힌 판을 되살리며 `merged_into` 를 남겨, 살아 있는 판이 「B@dv1 로
    합쳐졌다」 고 말했다(재검토 11-14 F-12). 되살린 판은 합쳐진 표지를 걷는다 — 관리 화면의 합친 과제 목록이 A 를 다시 보이고 관리자가 다시
    옮긴다(10-30 「알리고 사람이 옮긴다」)."""
    from app.config import settings
    t = _tag()
    a, b = f"F12A-{t}", f"F12B-{t}"
    try:
        _, s = await _owner(db)
        await _task(db, a)
        await _task(db, b)
        r1 = await _rep(db, s, project=a, code="dv1")
        rb = await _rep(db, s, project=b, code="dv1")
        for r in (r1, rb):
            assert (await onto.link_from_eng_meta(db, r))["ok"]
        await sp_core.save_rows(db, onto.TYPE_TASK, [{"key": a, "deleted": True, "merged_into": b, "status": "active",
                                                      "updated_at": "T2"}])
        assert (await onto.move_merged_task(db, a, by="admin@x"))["ok"]
        folded = await _rev(db, f"{a}@dv1")
        assert folded.deleted and folded.merged_into == f"{b}@dv1", "이 시험은 A@dv1 을 B@dv1 로 접는다"

        r2 = await _rep(db, s, project=a, code="dv1")              # 아직 합쳐진 과제명으로 들어온 리포트
        if switch == "on":
            assert (await onto.link_from_eng_meta(db, r2))["key"] == f"{b}@dv1", "합쳐진 과제명이 합친 곳을 따르지 않았다"
            assert (folded.deleted, folded.merged_into) == (True, f"{b}@dv1"), "접힌 판을 되살렸다"
            return
        monkeypatch.setattr(settings, "ontology", "0")             # 꺼진 박스 — 거울로 판정하지 않고 글자 그대로
        assert (await onto.link_from_eng_meta(db, r2))["key"] == f"{a}@dv1"
        back = await _rev(db, f"{a}@dv1")
        assert (back.deleted, back.merged_into) == (False, None), (back.deleted, back.merged_into)
        assert [m["key"] for m in await onto.merged_tasks(db) if m["key"] == a], "되살린 판이 관리 화면에 다시 보이지 않는다"
    finally:
        await db.rollback()


@pytest.mark.parametrize("via", ["ingest", "round"])
async def test_a_line_on_a_deleted_revision_object_is_not_already_and_brings_the_object_back(db, via):
    """선은 그 판에 살아 있는데 판 객체가 지워져 있으면(손으로 만든 꼴 — 앱의 길로는 안 생긴다고 읽었다) 「이미 이어져 있다」 가 아니다 —
    예전엔 `already` 로 쓰지 않고 지나가 판 객체가 지워진 채 남았다(보기는 선을 보이는데 과제 이력에는 리포트가 없다 — 기계 잇기 둘 P1).
    이제 쓰는 길로 가 판 객체를 되살린다. 인제스트 때 잇기 · 자동 잇기 둘 다."""
    from sqlalchemy import update as upd
    t = _tag()
    a = f"P1A-{t}"
    try:
        _, s = await _owner(db)
        await _task(db, a)
        r = await _rep(db, s, project=a, code="dv1")
        assert (await onto.link_from_eng_meta(db, r))["key"] == f"{a}@dv1"
        await db.execute(upd(OntoObject).where(OntoObject.type_slug == onto.TYPE_REVISION, OntoObject.key == f"{a}@dv1")
                         .values(deleted=True))
        if via == "ingest":
            got = await onto.link_from_eng_meta(db, r)
            assert got["ok"] and not got.get("already"), got
        else:
            got = await onto.auto_link_tasks(db, report_ids=[r.id])
            assert (got["linked"], got["already"]) == (1, 0), got
        assert not (await _rev(db, f"{a}@dv1")).deleted, "지워진 판 객체가 그대로다"
        assert await _linked(db, r.id) == [f"{a}@dv1"]
    finally:
        await db.rollback()


async def test_an_alias_bound_to_a_renamed_task_answers_with_its_current_name(db):
    """별칭 X → A 인데 허브가 A 를 B 로 바꿨고 아직 반영 전이면(별칭 표는 다음 반영이 새 key 로 고쳐 쓴다) — X 를 B 에 붙이는 것은 같은
    과제라 거절하지 않고 지금 고쳐 쓴다. 다른 과제 C 에 붙이면 `already_bound` 의 `existing` 은 옛 key A 가 아니라 지금 이름 B 다. 예전엔
    다음 반영까지 B 로 붙이기도 거절하고 「A 에 붙어 있다」 고 했다(다음 판 목록 11-15)."""
    t = _tag()
    a, b, c, word = f"CAA-{t}", f"CAB-{t}", f"CAC-{t}", f"별칭R-{t}"
    try:
        await _task(db, a)
        await _task(db, c)
        assert (await onto.confirm_alias(db, alias=word, key=a, by="kim@x"))["ok"]
        await sp_core.save_rows(db, onto.TYPE_TASK, [{"key": b, "label": f"과제 {b}", "status": "active", "renamed_from": a,
                                                      "previous_keys": [a], "updated_at": "T2"}])
        assert await onto.current_key(db, onto.TYPE_TASK, a) == b, "이 시험은 허브가 A 를 B 로 바꾼 꼴을 만든다"
        same = await onto.confirm_alias(db, alias=word, key=b, by="lee@x")
        assert same["ok"] and same["key"] == b, same
        assert (await db.execute(select(OntoAlias.key).where(OntoAlias.alias == word))).scalar_one() == b
        other = await onto.confirm_alias(db, alias=word, key=c, by="lee@x")
        assert not other["ok"] and other["error"] == "already_bound" and other["existing"] == b, other
        await db.execute(update(OntoAlias).where(OntoAlias.alias == word).values(key=a))      # 반영 전 꼴로 되돌려 남이 붙인 경우도
        other = await onto.confirm_alias(db, alias=word, key=c, by="lee@x")
        assert not other["ok"] and other["existing"] == b and b in other["detail"], other
    finally:
        await db.rollback()


async def test_a_report_already_on_a_moved_tasks_revision_stays_there_too(db):
    """허브가 과제를 다른 타입으로 옮겼을 때(`moved_to` — 키트 11-28 · 규칙 17)도 합침과 같다(사용자 결정 11-30 층 2 「알리고 사람이
    옮긴다」 · 12-03 「이미 이어진 것은 옮기지 않는다」). 같은 과제코드의 새 과제가 와서 이름이 그쪽으로 풀려도, 옮긴 과제의 판에 이미 이어진
    리포트는 자동 잇기 · 일괄 적용이 옮기지 않고 `kept_merged` 로 센다 — 관리 화면의 합친 과제 목록(옮긴 과제도 든다)이 세고 관리자가 그쪽
    과제로 다시 확정한다. 예전엔 `kept_merged` 가 합친 과제만 봐서 조용히 새 과제의 판으로 옮겼다. 아직 안 이은 리포트는 새 과제로 잇는다."""
    t = _tag()
    a, b, code, there = f"MVA-{t}", f"MVB-{t}", f"MVC-{t}", f"plm_moved_{t[-8:]}"
    try:
        _, s = await _owner(db)
        await _task(db, a, task_code=code)
        r1 = await _rep(db, s, project=code, code="dv1")
        assert (await onto.link_from_eng_meta(db, r1))["key"] == f"{a}@dv1"
        r0 = await _rep(db, s, project=code, code="dv1")                # 같은 판에 사람이 확정한 리포트 — kept_manual 이 먼저다
        assert (await onto.set_revision(db, r0, task_key=a, code="dv1", decided_by="kim@x"))["ok"]
        await db.execute(update(OntoObject).where(OntoObject.type_slug == onto.TYPE_TASK, OntoObject.key == a)
                         .values(deleted=True, moved_to=there))         # 층 1 이 옮겨 놓은 꼴(_settle_moved)
        await _task(db, b, task_code=code)                               # 같은 과제코드의 새 과제 — 이름은 이제 B 로 풀린다
        assert await onto.resolve_task(db, code) == (b, "task_code")
        seen = await onto.plan_task_links(db, scope=ImpactReport.id.in_([r0.id, r1.id]), count_kept=True)
        assert seen["counts"]["kept_merged"] == 1, seen["counts"]       # 미리 보기도 같은 판정 — 사람 판의 r0 은 kept_manual 이다

        got = await onto.auto_link_tasks(db, report_ids=[r0.id, r1.id])
        assert (got["linked"], got["kept_merged"], got["kept_manual"], got["already"]) == (0, 1, 1, 0), got
        assert await _linked(db, r1.id) == [f"{a}@dv1"], "옮긴 과제의 판에서 새 과제의 판으로 옮겼다"
        assert await _rev(db, f"{b}@dv1") is None, "새 과제에 판을 만들었다"
        applied = await onto.apply_task_links(db, only=[code])          # 관리자 일괄 적용도 같은 길
        assert (applied["linked"], applied["kept_merged"], applied["kept_manual"]) == (0, 1, 1), applied
        waiting = [m for m in await onto.merged_tasks(db) if m["key"] == a]
        assert waiting and (waiting[0]["moved_to"], waiting[0]["revisions"], waiting[0]["reports"]) \
            == (there, [f"{a}@dv1"], 2), waiting

        r2 = await _rep(db, s, project=code, code="dv1")                # 아직 안 이은 리포트는 새 과제로
        assert (await onto.auto_link_tasks(db, report_ids=[r2.id]))["linked"] == 1
        assert await _linked(db, r2.id) == [f"{b}@dv1"]
    finally:
        await db.rollback()


@pytest.mark.parametrize("case", ["label_only", "deprecated_many", "deprecated_one", "deleted_only"])
async def test_label_only_deprecated_and_deleted_names_follow_the_same_judgement_at_ingest(db, case):
    """판정 함수를 같이 쓰니 「그렇게 된다」 고 읽지 않고 인제스트 때 잇기로 돌려 본다 — 자동 잇기가 가르는 나머지 갈래 넷.
    ① 이름(label)만 같은 과제 — 허브가 아는 이름이지만 이름만으로는 잇지 않는다(`undecided`). ② 그만 쓴(deprecated) 과제 여럿이 같은
    과제코드 — 못 정한다(`undecided`). ③ 그만 쓴 과제 하나뿐(살아 있는 과제는 안 맞는다) — 그 과제의 판에 `rule` 로 잇는다(예전엔
    「과제코드@판」 헛 판). ④ 거울에서 지워진 과제만 맞는 이름 — 허브가 모르는 이름이라 예전처럼 글자 그대로(`eng_meta`).
    갈래마다 따로 돈다 — 앞 갈래가 빨개도 뒤 갈래를 잰다. 뒤이은 자동 잇기의 수도 갈래마다 오늘 값 그대로 잰다(후보와 못 붙임을 더한
    수로 재면 그만 쓴 과제만 맞는 이름이 어느 칸에 세어지는지 가려진다 — 검토 「항목 2」 결과 4)."""
    t = _tag()
    lab, d1, d2, dcode = f"AL-{t}", f"ALD1-{t}", f"ALD2-{t}", f"ALDC-{t}"
    one, ocode, dead, xcode = f"ALO-{t}", f"ALOC-{t}", f"ALX-{t}", f"ALXC-{t}"

    async def quiet(key: str, code: str) -> None:
        await sp_core.save_rows(db, onto.TYPE_TASK, [{"key": key, "label": f"과제 {key}", "status": "deprecated",
                                                      "updated_at": "T1", "properties": {"task_code": code}}])
    try:
        _, s = await _owner(db)
        await _task(db, lab)                                        # 이름(label)은 「과제 <key>」 다
        await quiet(d1, dcode)
        await quiet(d2, dcode)
        await quiet(one, ocode)
        await _task(db, dead, task_code=xcode)
        await sp_core.save_rows(db, onto.TYPE_TASK, [{"key": dead, "deleted": True, "status": "active", "updated_at": "T2"}])

        # 갈래마다 리포트에 적힌 이름과 뒤이은 자동 잇기가 세는 수(linked · already · candidates · unmatched)
        name, why, counts = {
            "label_only": (f"과제 {lab}", "이름(label)만 같다", (0, 0, 1, 0)),
            # 그만 쓴 과제만 맞는 아래 두 갈래의 수는 오늘 동작이다 — 결정 대기(검토 「항목 2」 결과 4)
            "deprecated_many": (dcode, "그만 쓴 과제 여럿", (0, 0, 0, 1)),
            "deprecated_one": (ocode, "그만 쓴 과제 하나뿐", (0, 1, 0, 0)),
            "deleted_only": (xcode, "지워진 과제만 맞는다", (0, 0, 0, 1)),
        }[case]
        r = await _rep(db, s, project=name, code="dv1")
        got = await onto.link_from_eng_meta(db, r)
        if case in ("label_only", "deprecated_many"):
            assert got["ok"] is False and got["error"] == "undecided", (why, got)
            assert await _linked(db, r.id) == [], f"{why} — 이었다"
            for k in (name, lab, d1, d2):
                assert await _rev(db, f"{k}@dv1") is None, f"{why} — 잇지도 않을 판 {k}@dv1 을 만들었다"
        elif case == "deprecated_one":
            assert got["ok"] and got["key"] == f"{one}@dv1", got
            assert (await _edge_of(db, r.id)).properties["link_source"] == onto.SOURCE_RULE
            assert await _rev(db, f"{ocode}@dv1") is None, "과제코드 글자 그대로의 헛 판을 만들었다"
        else:
            assert got["ok"] and got["key"] == f"{xcode}@dv1", got
            assert (await _edge_of(db, r.id)).properties["link_source"] == "eng_meta", "지워진 과제만 맞는 이름을 판정으로 이었다"
            assert await _rev(db, f"{dead}@dv1") is None
        after = await onto.auto_link_tasks(db, report_ids=[r.id])
        assert (after["linked"], after["already"], after["candidates"], after["unmatched"]) == counts, (why, after)
    finally:
        await db.rollback()


async def test_a_receive_leaves_a_line_linked_literally_through_a_dangling_alias_where_it_is(db, hub_on, monkeypatch, quiet_reflect):
    """받기 한 번을 끝까지 돌려도(층 1 받기 → 층 2 반영 → 커밋 → 받기 뒤 자동 잇기) 끝이 거울에 없는 별칭만 맞아 글자 그대로 이은 선은
    그대로다 — 옮기지도 떼지도 다시 찍지도 않고 수로만 센다(자동 잇기는 그 이름을 잇지 않는다 — 판정 그대로). 받기가 그 별칭의 끝을
    가져오면 그때 그 과제의 판으로 옮긴다(`rule`) — 같은 받기 길이 이 리포트를 정말 본다는 대조이기도 하다."""
    from types import SimpleNamespace

    from app.modules.reports import services as rsvc
    t = _tag()
    word, gone, other = f"별칭-{t}", f"AL-{t}", f"ALO-{t}"
    u, s = await _owner(db, commit=True)
    mine = SimpleNamespace(id=u.id), SimpleNamespace(id=s.id)      # 빨간 실행에서도 치울 수 있게 id 를 먼저 적어 둔다
    runs: list[int] = []
    try:
        assert (await onto.confirm_alias(db, alias=word, key=gone, by="kim@x"))["ok"]
        await db.commit()
        r = await _rep(db, s, project=word, code="dv1", commit=True)
        rid = r.id
        await rsvc._link_revision(db, r)                           # 반입 때 — 허브가 모르는 이름이라 글자 그대로
        await db.commit()
        assert await _linked(db, rid) == [f"{word}@dv1"]
        before = dict((await _edge_of(db, rid)).properties)
        assert before["link_source"] == "eng_meta", before
        real = onto.auto_link_tasks

        async def mine_only(sdb, *, report_ids=None):
            assert report_ids is None
            return await real(sdb, report_ids=[rid])               # 공유 DB 의 남의 리포트는 건드리지 않는다

        monkeypatch.setattr(onto, "auto_link_tasks", mine_only)
        monkeypatch.setattr(plm_sync, "sync_all", _fake_receive(other, f"ALOC-{t}"))    # 이 이름과 상관없는 과제를 받는다
        first = await plm_sync.sync_once(client=object())
        runs.append(first["run_id"])
        assert first["result"] == "ok", first
        links = first["task_links"]
        assert (links["linked"], links["already"], links["candidates"] + links["unmatched"]) == (0, 0, 1), links
        assert await _linked(db, rid) == [f"{word}@dv1"], "받기가 글자 그대로 이은 선을 옮기거나 뗐다"
        assert dict((await _edge_of(db, rid)).properties) == before, "받기가 선의 표시를 다시 찍었다"

        monkeypatch.setattr(plm_sync, "sync_all", _fake_receive(gone, f"ALGC-{t}"))     # 별칭의 끝이 거울에 온다
        second = await plm_sync.sync_once(client=object())
        runs.append(second["run_id"])
        assert second["task_links"]["linked"] == 1, second["task_links"]
        assert await _linked(db, rid) == [f"{gone}@dv1"]
        assert (await _edge_of(db, rid)).properties["link_source"] == onto.SOURCE_RULE
    finally:
        await _drop(db, *mine, keys=[word, gone, other], runs=runs)


async def test_a_line_resolved_by_task_code_or_alias_is_not_a_mismatch(db):
    """수동 메타가 과제코드 · 별칭으로 적혀 있고 그 이름이 풀리는 과제의 판에 이어져 있으면 어긋남이 아니다 — 예전엔 글자만 견줘
    「수동 메타와 이어진 개정이 다르다」 는 경고가 떴다. 판이 정말 다르면 여전히 `differs` 다."""
    t = _tag()
    task, code, word = f"AL-{t}", f"ALC-{t}", f"별칭-{t}"
    try:
        _, s = await _owner(db)
        await _task(db, task, task_code=code)
        assert (await onto.confirm_alias(db, alias=word, key=task, by="kim@x"))["ok"]
        by_code = await _rep(db, s, project=code, code="dv1")
        by_alias = await _rep(db, s, project=word, code="dv2")
        got = await onto.auto_link_tasks(db, report_ids=[by_code.id, by_alias.id])
        assert got["linked"] == 2, got
        assert await _linked(db, by_code.id) == [f"{task}@dv1"] and await _linked(db, by_alias.id) == [f"{task}@dv2"]
        assert await onto.mismatch(db, by_code) is None, "과제코드로 바르게 이어진 선을 어긋남으로 말했다"
        assert await onto.mismatch(db, by_alias) is None, "별칭으로 바르게 이어진 선을 어긋남으로 말했다"
        by_code.eng_meta = {"project": code, "dev_revision": {"code": "pv2"}}     # 수동 메타가 다른 판을 말한다
        await db.flush()
        mm = await onto.mismatch(db, by_code)
        assert mm["kind"] == "differs" and mm["linked"] == f"{task}@dv1", mm
    finally:
        await db.rollback()


async def test_renamed_and_merged_names_are_still_reported_on_a_machine_line(db):
    """허브가 과제명을 바꿨거나 합친 사실은 여전히 그대로 말한다(`renamed` · `merged`) — 「풀리는 과제의 판이면 어긋남이 아니다」 가 그
    알림을 삼키지 않는다. 옛 과제명은 허브에서 풀리는 이름이라 `rule` 로 잇고, 합쳐 없어진 과제명도 새로 잇는 리포트는 합친 곳으로 풀어
    `rule` 로 잇는다(사용자 결정 12-03 F-12 — 예전엔 글자 그대로 옛 판에 이었다. 이미 이어진 판은 알리고 사람이 옮긴다 — 10-30)."""
    t = _tag()
    a, b, m, n = f"AL-{t}", f"ALN-{t}", f"ALM-{t}", f"ALT-{t}"
    try:
        _, s = await _owner(db)
        await _task(db, a)
        await sp_core.save_rows(db, onto.TYPE_TASK, [{"key": b, "label": f"과제 {b}", "status": "active", "updated_at": "T2",
                                                      "renamed_from": a, "previous_keys": [a]}])
        r = await _rep(db, s, project=a, code="dv1")
        got = await onto.link_from_eng_meta(db, r)
        assert got["ok"] and got["key"] == f"{b}@dv1", got
        assert (await onto.linked_revision(db, r))["source"] == onto.SOURCE_RULE, "옛 과제명은 허브에서 풀리는 이름이다"
        assert await _rev(db, f"{a}@dv1") is None
        mm = await onto.mismatch(db, r)
        assert mm and mm["kind"] == "renamed", mm

        await _task(db, m)
        await _task(db, n)
        await sp_core.save_rows(db, onto.TYPE_TASK, [{"key": m, "deleted": True, "merged_into": n, "status": "active",
                                                      "updated_at": "T2"}])
        r2 = await _rep(db, s, project=m, code="dv1")
        got2 = await onto.link_from_eng_meta(db, r2)
        assert got2["ok"] and got2["key"] == f"{n}@dv1", got2       # 합쳐 없어진 이름 — 새로 잇는 리포트는 합친 곳으로(12-03 F-12)
        assert (await onto.linked_revision(db, r2))["source"] == onto.SOURCE_RULE
        assert await _rev(db, f"{m}@dv1") is None, "합쳐 없어진 이름 글자 그대로의 판을 만들었다"
        assert await _linked(db, r2.id) == [f"{n}@dv1"]
        mm2 = await onto.mismatch(db, r2)
        assert mm2 and mm2["kind"] == "merged", mm2
    finally:
        await db.rollback()


async def test_a_literal_revision_left_empty_after_switching_the_feature_back_on_is_retired(db, monkeypatch):
    """사용자 결정 12-03 — 기능이 꺼진 동안 글자 그대로 이은 판(「과제코드@판」)은 켠 뒤 자동 잇기가 선을 과제의 판으로 옮기면 빈 채 개정
    줄 · 비교에 남았다. 이제 마지막 선이 떠난 기계 판은 걷는다(`deleted` · 그 판의 `revision_of` 선도). 걷지 않는 것 — 다른 리포트 선 ·
    끊은 기록이 남은 판, 앞 판 선이 걸린 판, 사람이 정한 판. 다시 이어지면 판이 되살아난다."""
    from app.config import settings
    t = _tag()
    task, code = f"EMP-{t}", f"EMC-{t}"
    try:
        _, s = await _owner(db)
        await _task(db, task, task_code=code)
        monkeypatch.setattr(settings, "ontology", "0")               # 꺼진 동안 — 글자 그대로의 판
        reps = {c: await _rep(db, s, project=code, code=c) for c in ("dv1", "dv2", "dv3", "pv1")}
        for c, r in reps.items():
            assert (await onto.link_from_eng_meta(db, r))["key"] == f"{code}@{c}"
        stay = await _rep(db, s, project=f"모르는이름-{t}", code="dv3")
        db.add(OntoRelation(relation=onto.REL_SUPERSEDES, src_type=onto.TYPE_REVISION, src_key=f"{code}@dv2",
                            dst_type=onto.TYPE_REVISION, dst_key=f"{code}@pre", source="dynaforge", deleted=False))
        db.add(OntoRelation(relation=onto.REL_MEASURED, src_type=onto.TYPE_REPORT, src_key=stay.id, dst_type=onto.TYPE_REVISION,
                            dst_key=f"{code}@dv3", source="dynaforge", deleted=True,
                            properties={onto.UNLINK_MARK: "2026-12-03T00:00:00+00:00", "unlinked_by": "kim@x"}))
        await db.flush()
        human = reps.pop("pv1")
        assert (await onto.set_revision(db, human, task_key=code, code="pv1", decided_by="kim@x"))["ok"]   # 사람 판으로

        monkeypatch.setattr(settings, "ontology", "1")               # 켠 뒤 — 자동 잇기가 과제의 판으로 옮긴다
        got = await onto.auto_link_tasks(db, report_ids=[r.id for r in reps.values()])
        assert got["linked"] == 3, got
        assert (await onto.set_revision(db, human, task_key=task, code="pv1", decided_by="kim@x"))["ok"]
        assert (await _rev(db, f"{code}@dv1")).deleted, "빈 글자 그대로의 판이 남았다"
        assert not await _edges_of(db, onto.REL_OF, f"{code}@dv1"), "걷은 판의 revision_of 선이 남았다"
        for c in ("dv2", "dv3", "pv1"):                              # 앞 판 선 · 끊은 기록 · 사람 판 — 걷지 않는다
            assert not (await _rev(db, f"{code}@{c}")).deleted, c
        assert [x["code"] for x in await onto.history(db, code)] == ["dv2", "dv3", "pv1"]

        monkeypatch.setattr(settings, "ontology", "0")               # 다시 이으면 판이 되살아난다
        back = await _rep(db, s, project=code, code="dv1")
        assert (await onto.link_from_eng_meta(db, back))["key"] == f"{code}@dv1"
        assert not (await _rev(db, f"{code}@dv1")).deleted and await _edges_of(db, onto.REL_OF, f"{code}@dv1")
    finally:
        await db.rollback()


async def _edges_of(db, relation: str, src_key: str) -> list:
    return (await db.execute(select(OntoRelation).where(OntoRelation.relation == relation, OntoRelation.src_key == src_key,
                                                        OntoRelation.deleted.is_(False)))).scalars().all()


async def test_an_unlink_record_wins_over_a_live_line_in_both_machine_linkers(db):
    """사용자 결정 12-03 — 끊은 기록과 살아 있는 선이 함께 있는 꼴(손으로 만든 꼴)에서는 기록이 이긴다. 자동 잇기는 원래 기록을 먼저 봐
    `skipped_unlinked` 였는데, 반입 · 메타 고침의 잇기는 「이미 그 판에 이어져 있다」 를 먼저 봐 `already` 로 지나갔다 — 두 기계 길이 같은
    리포트를 달리 말했다. 이제 둘 다 기록을 먼저 본다. 아무것도 쓰지 않는다."""
    t = _tag()
    a = f"ULW-{t}"
    try:
        _, s = await _owner(db)
        await _task(db, a)
        r = await _rep(db, s, project=a, code="dv1")
        assert (await onto.link_from_eng_meta(db, r))["key"] == f"{a}@dv1"
        db.add(OntoRelation(relation=onto.REL_MEASURED, src_type=onto.TYPE_REPORT, src_key=r.id, dst_type=onto.TYPE_REVISION,
                            dst_key=f"{a}@pv1", source="dynaforge", deleted=True,
                            properties={onto.UNLINK_MARK: "2026-12-03T00:00:00+00:00", "unlinked_by": "kim@x"}))
        await db.flush()
        got = await onto.link_from_eng_meta(db, r)
        assert (got["ok"], got["error"]) == (False, "unlinked"), got
        assert (await onto.auto_link_tasks(db, report_ids=[r.id]))["skipped_unlinked"] == 1
        assert await _linked(db, r.id) == [f"{a}@dv1"] and [m.dst_key for m in await onto.unlink_rows(db, r.id)] == [f"{a}@pv1"]
    finally:
        await db.rollback()


async def test_the_resolved_branch_still_refuses_a_confirmed_and_an_unlinked_report(db):
    """풀리는 이름의 길도 `set_revision` 의 거절을 그대로 지난다 — 사람이 이 리포트를 다른 판에 확정했으면 `kept_manual`, 사람이
    끊었으면 `unlinked`. 거절된 길은 판을 만들지 않는다."""
    t = _tag()
    task, code = f"AL-{t}", f"ALC-{t}"
    try:
        _, s = await _owner(db)
        await _task(db, task, task_code=code)
        held = await _rep(db, s, project=code, code="dv1")
        assert (await onto.set_revision(db, held, task_key=task, code="pv1", decided_by="kim@x", source="manual"))["ok"]
        refused = await onto.link_from_eng_meta(db, held)
        assert refused["ok"] is False and refused["error"] == "kept_manual", refused
        assert await _linked(db, held.id) == [f"{task}@pv1"], "사람이 확정한 판에서 옮겼다"
        assert await _rev(db, f"{task}@dv1") is None and await _rev(db, f"{code}@dv1") is None, "쓰지 않을 판을 만들었다"

        cut = await _rep(db, s, project=code, code="dv2")
        first = await onto.link_from_eng_meta(db, cut)
        assert first["ok"] and first["key"] == f"{task}@dv2", first
        assert (await onto.unlink_revision(db, cut, by="kim@x"))["ok"]
        again = await onto.link_from_eng_meta(db, cut)
        assert again["ok"] is False and again["error"] == "unlinked", again
        assert await _linked(db, cut.id) == [], "사람이 끊은 리포트를 다시 이었다"
    finally:
        await db.rollback()


async def test_a_line_already_on_the_resolved_revision_is_left_untouched(db):
    """「이미 바르게 이은 선은 그대로 둔다」 — 풀린 과제의 판에 이미 이어져 있으면 아무것도 쓰지 않는다(`already`). 선의 표시
    (`link_source` · `linked_at`)도 판도 다시 찍지 않는다 — 허브가 모르던 때 글자 그대로 이은 선(`eng_meta`)이 나중에 같은 과제로
    풀려도 그 표시 그대로다(자동 잇기의 `already` 와 같다)."""
    t = _tag()
    task, code, late = f"AL-{t}", f"ALC-{t}", f"ALL-{t}"
    try:
        _, s = await _owner(db)
        await _task(db, task, task_code=code)
        r = await _rep(db, s, project=code, code="dv1")
        first = await onto.link_from_eng_meta(db, r)
        assert first["ok"] and first["key"] == f"{task}@dv1" and not first.get("already"), first
        edge, rev = dict((await _edge_of(db, r.id)).properties), dict((await _rev(db, f"{task}@dv1")).properties)
        assert (edge["link_source"], rev["rev_source"]) == (onto.SOURCE_RULE, onto.SOURCE_RULE), (edge, rev)
        again = await onto.link_from_eng_meta(db, r)
        assert again["ok"] and again["key"] == f"{task}@dv1" and again.get("already") is True, again
        assert dict((await _edge_of(db, r.id)).properties) == edge, "이미 바르게 이은 선을 다시 찍었다"
        assert dict((await _rev(db, f"{task}@dv1")).properties) == rev, "이미 바르게 이은 판을 다시 썼다"

        old = await _rep(db, s, project=late, code="dv1")              # 허브가 아직 모르는 이름 — 글자 그대로(eng_meta)
        lit = await onto.link_from_eng_meta(db, old)
        assert lit["ok"] and lit["task_unverified"], lit
        edge2 = dict((await _edge_of(db, old.id)).properties)
        assert edge2["link_source"] == "eng_meta", edge2
        await _task(db, late)                                          # 나중에 허브가 그 이름의 과제를 낸다 — 같은 판이다
        seen = await onto.link_from_eng_meta(db, old)
        assert seen["ok"] and seen["key"] == f"{late}@dv1" and seen.get("already") is True, seen
        assert dict((await _edge_of(db, old.id)).properties) == edge2, "같은 판인데 선의 표시를 바꿨다"
        assert (await _rev(db, f"{late}@dv1")).properties["rev_source"] == "eng_meta"
    finally:
        await db.rollback()


@pytest.mark.parametrize("other", ["eng_meta", "manual"])
async def test_a_report_with_a_second_live_line_is_not_answered_as_already(db, other):
    """`already` 는 그 판**에만** 이어져 있을 때다(`live == {target}`) — 살아 있는 선이 둘(풀린 판 + 다른 판)인 리포트는 `already` 로
    답하지 않고 여느 잇기(`set_revision`)를 지난다(재검토 11-14 「항목 2」 M10 — 「그 판이 살아 있는 선에 들어 있다」 로 바꿔도
    초록이었다). 다른 선이 기계 선이면 떼고 풀린 판 하나만 남긴다(답은 처음 이을 때와 같다). 사람이 확정한 선이면 `kept_manual` 로
    거절하고 둘 다 그대로 둔다."""
    t = _tag()
    task, code, stray = f"AL-{t}", f"ALC-{t}", f"ALS-{t}"
    try:
        _, s = await _owner(db)
        await _task(db, task, task_code=code)
        r = await _rep(db, s, project=code, code="dv1")
        first = await onto.link_from_eng_meta(db, r)
        assert first["ok"] and first["key"] == f"{task}@dv1" and not first.get("already"), first
        db.add(OntoRelation(relation=onto.REL_MEASURED, src_type=onto.TYPE_REPORT, src_key=r.id,
                            dst_type=onto.TYPE_REVISION, dst_key=f"{stray}@dv1", properties={"link_source": other}))
        await db.flush()
        assert await _linked(db, r.id) == [f"{task}@dv1", f"{stray}@dv1"]        # 전제 — 살아 있는 선이 둘이다
        again = await onto.link_from_eng_meta(db, r)
        if other == "manual":
            assert again["ok"] is False and again["error"] == "kept_manual", again
            assert await _linked(db, r.id) == [f"{task}@dv1", f"{stray}@dv1"], "사람이 확정한 선을 뗐다"
        else:
            assert again == first, again
            assert await _linked(db, r.id) == [f"{task}@dv1"], "다른 판의 기계 선이 남았다"
            assert (await _edge_of(db, r.id)).properties["link_source"] == onto.SOURCE_RULE
    finally:
        await db.rollback()


@pytest.mark.parametrize("case", ["resolved", "undecided", "unknown"])
async def test_a_metadata_save_over_rest_links_by_the_same_judgement(db, case):
    """REST 로 끝까지 — 수동 메타 저장(`PATCH /reports/{id}`) 뒤 개정 보기(`GET /reports/{id}/revision`)의 `linked` 로 잰다(서비스
    함수만 재면 라우트가 그 판정을 지나는지는 안 잡힌다 — 재검토 11-14 「항목 2」). 리포트 둘에 같은 이름을 적는다 — 선이 없는 것과
    기계(`rule`)가 다른 과제의 판에 이어 둔 것.
      resolved  — 허브가 과제 하나로 푸는 이름(과제코드) → 둘 다 그 과제의 판에, `rule`.
      undecided — 허브가 알지만 못 정하는 이름(두 과제의 과제코드) → 새 선은 없고, 있던 `rule` 선은 그대로다(다른 이름으로
                  이은 선이 남는다 — 지금 동작을 적은 것이고, 그 선을 둘지는 사용자 결정 대기다. 재검토 11-14 「항목 2」 결함 2).
      unknown   — 허브가 모르는 이름 → 둘 다 글자 그대로의 판에, `eng_meta`."""
    from types import SimpleNamespace

    from app.main import create_app
    from app.modules.ontology.routes import require_ontology
    t = _tag()
    a, b, code, c1, c2, both, free = (f"AL-{t}", f"ALB-{t}", f"ALC-{t}", f"ALD-{t}", f"ALE-{t}", f"ALF-{t}", f"ALG-{t}")
    u, s = await _owner(db, commit=True)
    mine = SimpleNamespace(id=u.id), SimpleNamespace(id=s.id)      # 빨간 실행에서도 치울 수 있게 id 를 먼저 적어 둔다
    try:
        await _task(db, a)
        await _task(db, b, task_code=code)
        await _task(db, c1, task_code=both)
        await _task(db, c2, task_code=both)
        fresh = await _rep(db, s, commit=True)
        held = await _rep(db, s, project=a, code="dv1", commit=True)
        # 있던 기계 선은 자동 잇기로 만든다 — 인제스트 때 잇기(`link_from_eng_meta`)를 거치지 않게
        assert (await onto.auto_link_tasks(db, report_ids=[held.id]))["linked"] == 1
        await db.commit()
        name, want = {"resolved": (code, (f"{b}@dv1", "rule")), "undecided": (both, None),
                      "unknown": (free, (f"{free}@dv1", "eng_meta"))}[case]
        app = create_app()
        app.dependency_overrides[require_ontology] = lambda: {"enabled": True, "reason": None}
        h = {"authorization": f"Bearer {security.create_access_token(u.id)}"}
        seen = {}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                                     base_url="http://test") as c:
            for rep in (fresh, held):
                saved = await c.patch(f"{P}/reports/{rep.id}", json={"project": name, "dev_rev": "dv1"}, headers=h)
                view = await c.get(f"{P}/reports/{rep.id}/revision", headers=h)
                assert saved.status_code == 200 and view.status_code == 200, (saved.text[:200], view.text[:200])
                line = view.json()["data"]["linked"]
                seen[rep.id] = (line["key"], line["source"]) if line else None
        assert seen == {fresh.id: want, held.id: want or (f"{a}@dv1", "rule")}, (case, seen)
    finally:
        await _drop(db, *mine, keys=[a, b, code, c1, c2, both, free])


@pytest.mark.parametrize("reuse", ["live", "merged"])
async def test_auto_linking_does_not_take_back_a_machine_link_the_rename_carried(db, reuse):
    """원래 A 의 리포트(글자 「A」 · 기계 선)가 A@dv1 에 있다 → A → B 를 받고 반영이 B@dv1 로 옮긴다 → 허브가 A 를 다시 쓴다(`merged` 는 다시
    쓴 A 가 M 으로 합쳐진다) → 다음 자동 잇기. 그 기계 선은 이름 바뀜을 처음 받기 전에 이어졌으니 옛 이름 「A」 를 이름 바뀜 쪽(B)으로 풀어
    그대로 둔다(사용자 결정 12-05 D4 — 이은 때(linked_at)와 처음 받은 때(seen_at)를 견준다). 예전엔 재사용(또는 합친 곳)으로 되가져갔다
    (적대 검토 a1). 그 뒤에 들어온 「A」 리포트는 다시 쓴 A(또는 합친 곳)로 간다."""
    t = ulid.new().str.lower()
    a, b, m = f"AA-{t}", f"AB-{t}", f"AM-{t}"

    async def hub(*rows):
        await sp_core.save_rows(db, onto.TYPE_TASK, [{"status": "active", "updated_at": "T1", **r} for r in rows])

    try:
        _, s = await _owner(db)
        await hub({"key": a, "label": f"과제 {a}"}, {"key": m, "label": f"과제 {m}"})
        r = await _rep(db, s, project=a, code="dv1")
        assert (await onto.link_from_eng_meta(db, r)).get("key") == f"{a}@dv1"
        await hub({"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        await onto.reflect_after_sync(db)
        assert await _linked(db, r.id) == [f"{b}@dv1"]
        await hub({"key": a, "label": f"다시 쓴 {a}", "updated_at": "T3"})
        if reuse == "merged":
            await hub({"key": a, "deleted": True, "merged_into": m, "updated_at": "T4"})
        got = await onto.auto_link_tasks(db, report_ids=[r.id])
        assert await _linked(db, r.id) == [f"{b}@dv1"] and got["already"] == 1, ("되가져갔다", got)
        later = await _rep(db, s, project=a, code="dv2")
        await onto.auto_link_tasks(db, report_ids=[later.id])
        assert await _linked(db, later.id) == [f"{a if reuse == 'live' else m}@dv2"]
    finally:
        await db.rollback()


@pytest.mark.parametrize("line", ["human", "after_rename", "blink", "after_reuse"])
async def test_auto_linking_keeps_the_rename_side_only_for_machine_links_made_while_the_old_name_meant_the_rename(db, line):
    """D4 테두리(사용자 결정 12-09) — 바뀐 이름 쪽으로 푸는 것은 기계 선이고, 이름 바뀜을 처음 받기 전이나 옛 이름 A 가 아직 B 로 풀리던
    동안(다시 쓴 A 가 그 이름을 가리기 전) 이은 것이다. 다시 쓴 A 가 그 이름을 가리기 시작한 때(거울 허브 행의 keyed_at — 층 1 이 찍는다)와
    이은 때를 견준다(판 · 별칭의 읽기 ⓑ 와 한 규칙). `after_rename` — 이름 바뀜을 받은 뒤 「A」 가 B 로 풀리던 때 이은 선은 다시 쓴 A 가
    나타나도 B 에 남는다. `blink` — 다시 쓴 A 가 잠깐 안 보이던 동안 이은 선도 그것이 돌아온 뒤 B 에 남는다. `human` — 사람 선은 원래대로
    자동 잇기가 옮기지 않는다(셈은 kept_manual). `after_reuse` — 테두리 밖. 다시 쓴 A 가 그 이름을 가리기 시작한 **뒤에** 이은 것으로 적힌
    B 의 기계 선은 이름 풀기대로 A 로 다시 잇는다 — 다시 쓴 A 를 그 뒤에 또 받아도(고침 — 받은 때 `synced_at` 만 늦어진다) 견주는 때는
    그것이 그 이름을 가리기 시작한 때다(이은 때는 손으로 그 뒤로 적는다 — 이름 풀기로는 그 동안 B 에 잇지 않는다)."""
    t = ulid.new().str.lower()
    a, b = f"AA-{t}", f"AB-{t}"

    async def hub(*rows):
        await sp_core.save_rows(db, onto.TYPE_TASK, [{"status": "active", "updated_at": "T1", **r} for r in rows])

    try:
        _, s = await _owner(db)
        await hub({"key": a, "label": f"과제 {a}"})
        r = await _rep(db, s, project=a, code="dv1")
        if line == "human":
            got = await onto.set_revision(db, r, task_key=a, code="dv1", source="manual", decided_by="t@x")
            assert got["ok"], got
        await hub({"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        await onto.reflect_after_sync(db)
        if line == "blink":
            await hub({"key": a, "label": f"다시 쓴 {a}", "updated_at": "T3"})                       # 다시 쓴 A 가 나타났다
            await sp_core.save_rows(db, onto.TYPE_TASK, [{"key": a, "hidden": True, "updated_at": "T4"}])   # 잠깐 안 보인다
        if line != "human":
            assert (await onto.auto_link_tasks(db, report_ids=[r.id]))["linked"] == 1     # 「A」 가 B 로 풀리던 때 잇는다
        assert await _linked(db, r.id) == [f"{b}@dv1"]
        await hub({"key": a, "label": f"다시 쓴 {a}", "updated_at": "T5"})                           # 다시 쓴 A 가 (다시) 보인다
        if line == "after_reuse":
            edge = await _edge_of(db, r.id)
            edge.properties = {**(edge.properties or {}), "linked_at": onto._now()}                 # 그 뒤에 이은 것으로
            await db.flush()
            await hub({"key": a, "label": f"다시 쓴 {a} 고침", "updated_at": "T6"})                # 다시 쓴 A 를 또 받는다
        got = await onto.auto_link_tasks(db, report_ids=[r.id])
        if line == "after_reuse":
            assert await _linked(db, r.id) == [f"{a}@dv1"] and got["linked"] == 1, (line, got)
            return
        assert await _linked(db, r.id) == [f"{b}@dv1"], (line, got)
        assert got["kept_manual" if line == "human" else "already"] == 1, (line, got)
        later = await _rep(db, s, project=a, code="dv2")
        await onto.auto_link_tasks(db, report_ids=[later.id])
        assert await _linked(db, later.id) == [f"{a}@dv2"], "다시 쓴 A 가 그 이름을 가린 뒤 이은 리포트는 A 다"
    finally:
        await db.rollback()


async def test_a_relink_after_a_code_change_stays_on_the_rename_side(db):
    """원래 A 의 리포트가 반영으로 B@dv1 에 있고 다시 쓴 A 가 나타난 뒤 그 리포트의 개정 코드가 pv1 로 바뀌면 자동 잇기가 다시 잇는다(판정
    write) — 그때도 바뀐 이름 쪽(B@pv1)에 잇는다. 판정만 바뀐 이름으로 하고 잇기는 이름 풀기(다시 쓴 A)로 하면 A@pv1 로 간다(D4 · 12-09 D4
    테두리 — 검토 rvpy9 의 구멍 l5)."""
    t = ulid.new().str.lower()
    a, b = f"LA-{t}", f"LB-{t}"

    async def hub(*rows):
        await sp_core.save_rows(db, onto.TYPE_TASK, [{"status": "active", "updated_at": "T1", **r} for r in rows])

    try:
        _, s = await _owner(db)
        await hub({"key": a, "label": f"과제 {a}"})
        r = await _rep(db, s, project=a, code="dv1")
        assert (await onto.link_from_eng_meta(db, r)).get("key") == f"{a}@dv1"
        await hub({"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        await onto.reflect_after_sync(db)
        assert await _linked(db, r.id) == [f"{b}@dv1"]
        await hub({"key": a, "label": f"다시 쓴 {a}", "updated_at": "T3"})                           # 다시 쓴 A 가 나타났다
        await db.execute(update(ImpactReport).where(ImpactReport.id == r.id).values(
            eng_meta={"project": a, "dev_revision": {"code": "pv1"}}))
        got = await onto.auto_link_tasks(db, report_ids=[r.id])
        assert await _linked(db, r.id) == [f"{b}@pv1"] and got["linked"] == 1, ("다시 잇기가 다시 쓴 A 로 갔다", got)
    finally:
        await db.rollback()


@pytest.mark.parametrize("line", ["new_a", "x_to_a", "linked_after_rename"])
async def test_auto_linking_keeps_a_report_on_the_rename_when_the_reuse_renames_again(db, line):
    """원래 A 의 리포트(글자 「A」 · 기계 선)가 A@dv1 → A → B 를 받고 반영으로 B@dv1 → 허브가 A 를 다시 쓴다(`new_a` 새 객체 · `x_to_a` X → A)
    → 다시 쓴 A 가 또 D 로 바뀐다 — 짝 장부는 옛 key 하나에 한 줄이라 A → D 가 A → B 를 덮는다. 자동 잇기가 기계 선이 있는 판의 과제 행(B)도
    보아, B 가 리포트의 이름 A 를 옛 식별자로 지니고 그 선을 이은 때가 B 가 지금 key 를 얻은 때보다 앞이면 B 쪽으로 푼다 — 리포트는 B@dv1 에
    남는다(사용자 결정 12-12 Q2 Z2 · 예전엔 D 로 되가져갔다 — 적대 검토 Z2). `linked_after_rename` 은 결정 문장의 테두리 — 이름 바뀜을 받은 뒤
    「A」 가 B 로 풀리던 동안 이은 선은 B 가 key 를 얻은 뒤에 이은 것이라 못 가르고, 짝(A → D)을 따라 D 로 다시 잇는다(「못 가른다」)."""
    t = ulid.new().str.lower()
    a, b, d, x = f"ZA-{t}", f"ZB-{t}", f"ZD-{t}", f"ZX-{t}"

    async def hub(*rows):
        await sp_core.save_rows(db, onto.TYPE_TASK, [{"status": "active", "updated_at": "T1", **r} for r in rows])

    try:
        _, s = await _owner(db)
        await hub({"key": a, "label": f"과제 {a}"}, {"key": x, "label": f"과제 {x}"})
        r = await _rep(db, s, project=a, code="dv1")
        if line != "linked_after_rename":
            assert (await onto.link_from_eng_meta(db, r)).get("key") == f"{a}@dv1"
        await hub({"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        await onto.reflect_after_sync(db)
        if line == "linked_after_rename":
            assert (await onto.link_from_eng_meta(db, r)).get("key") == f"{b}@dv1", "「A」 가 B 로 풀리던 때 잇는다"
        assert await _linked(db, r.id) == [f"{b}@dv1"]
        if line == "x_to_a":
            await hub({"key": a, "label": f"X 였던 {a}", "renamed_from": x, "previous_keys": [x], "updated_at": "T3"})
        else:
            await hub({"key": a, "label": f"다시 쓴 {a}", "updated_at": "T3"})
        await onto.auto_link_tasks(db, report_ids=[r.id])
        assert await _linked(db, r.id) == [f"{b}@dv1"], "다시 쓴 A 가 나타난 뒤에도 B 에 남는다(D4 테두리)"
        await hub({"key": d, "label": "다시 쓴 A 가 D 로", "renamed_from": a,
                   "previous_keys": [*([x] if line == "x_to_a" else []), a], "updated_at": "T4"})
        await onto.reflect_after_sync(db)
        got = await onto.auto_link_tasks(db, report_ids=[r.id])
        want = f"{d}@dv1" if line == "linked_after_rename" else f"{b}@dv1"
        assert await _linked(db, r.id) == [want], (line, got)
    finally:
        await db.rollback()


async def test_auto_linking_follows_a_new_report_name_that_the_rename_never_had(db):
    """원래 A 의 리포트가 반영으로 B@dv1 에 간 뒤 리포트의 과제명이 Q(다른 허브 과제)로 고쳐지면 자동 잇기는 Q@dv1 로 다시 잇는다 — B 쪽으로 푸는
    것은 B 가 리포트의 이름을 옛 식별자로 지닐 때뿐이다(사용자 결정 12-12 Q2 Z2 의 「그 과제(B)가 리포트의 이름(A)을 옛 식별자로 지니고」)."""
    t = ulid.new().str.lower()
    a, b, q = f"ZA-{t}", f"ZB-{t}", f"ZQ-{t}"

    async def hub(*rows):
        await sp_core.save_rows(db, onto.TYPE_TASK, [{"status": "active", "updated_at": "T1", **r} for r in rows])

    try:
        _, s = await _owner(db)
        await hub({"key": a, "label": f"과제 {a}"}, {"key": q, "label": f"과제 {q}"})
        r = await _rep(db, s, project=a, code="dv1")
        assert (await onto.link_from_eng_meta(db, r)).get("key") == f"{a}@dv1"
        await hub({"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        await onto.reflect_after_sync(db)
        assert await _linked(db, r.id) == [f"{b}@dv1"]
        await db.execute(update(ImpactReport).where(ImpactReport.id == r.id).values(
            eng_meta={"project": q, "dev_revision": {"code": "dv1"}}))
        got = await onto.auto_link_tasks(db, report_ids=[r.id])
        assert await _linked(db, r.id) == [f"{q}@dv1"], got
    finally:
        await db.rollback()


@pytest.mark.parametrize("form, want", [("real_keyed", "D"), ("real_keyed_resent", "D"), ("renamed_report_real", "D"),
                                        ("null_keyed", "B"), ("blink_deprecated", "B"), ("blink_hidden", "B"),
                                        ("renamed_report_null", "B")])
async def test_auto_linking_reads_when_b_took_its_key_from_keyed_at_or_else_when_received(db, form, want):
    """Z2 의 「B 가 지금 key 를 얻은 때」 는 B 허브 행의 `keyed_at`(그 key 를 가리기 시작한 때)이고 비었으면 받은 때(`synced_at`)다. 이름 바뀜을
    받은 뒤 「A」 가 B 로 풀리던 동안 이은 선(결정 12-12 Q2 의 「못 가른다」 테두리)은 짝(A → D)을 따라 D 로 간다 — B 를 다시 받아도(`real_keyed_resent`
    — 이름표 고침 · keyed_at 그대로 · synced_at 만 늦어짐 · 적대 검토 rvpy10 의 살아남은 변이 z2d) · 사람이 리포트 이름을 A 로 고쳐도
    (`renamed_report_real`) 그렇다. 넷 꼴은 B 에 남는다(사용자 결정 12-13 D-3 「지금 꼴을 두고 넷 꼴(빈 칸 · 깜박임 둘 · 사람이 리포트 이름을 고친
    꼴)을 노트 · 키트 글에 적는다」) — keyed_at 이 빈 행(0034 앞에 받은 행 · 그 뒤 B 를 다시 받으면 받은 때가 늦어진다 — `null_keyed`) · B 가
    그만 씀 · 안 보임에서 돌아와 keyed_at 이 다시 찍힌 꼴(`blink_deprecated` · `blink_hidden`) · 빈 칸에 사람이 리포트 이름을 고친 꼴
    (`renamed_report_null`)."""
    t = ulid.new().str.lower()
    a, b, d = f"ZA-{t}", f"ZB-{t}", f"ZD-{t}"

    async def hub(*rows):
        await sp_core.save_rows(db, onto.TYPE_TASK, [{"status": "active", "updated_at": "T1", **r} for r in rows])

    try:
        _, s = await _owner(db)
        await hub({"key": a, "label": f"과제 {a}"})
        r = await _rep(db, s, project=b if form.startswith("renamed_report") else a, code="dv1")
        await hub({"key": b, "label": "원래 A", "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        await onto.reflect_after_sync(db)
        assert (await onto.link_from_eng_meta(db, r)).get("key") == f"{b}@dv1", "이름 바뀜을 받은 뒤 잇는다(B 가 key 를 얻은 뒤)"
        if form.endswith("_null") or form == "null_keyed":
            await db.execute(update(OntoObject).where(OntoObject.type_slug == onto.TYPE_TASK, OntoObject.key == b)
                             .values(keyed_at=None))                           # 0034 앞에 받은 행
        if form in ("null_keyed", "renamed_report_null", "real_keyed_resent"):
            await hub({"key": b, "label": "원래 A 이름표 고침", "renamed_from": a, "previous_keys": [a], "updated_at": "T2b"})
        if form.startswith("blink"):
            gone = {"status": "deprecated"} if form == "blink_deprecated" else {"hidden": True, "deleted": True}
            await hub({"key": b, "label": "원래 A", "renamed_from": a, "previous_keys": [a], "updated_at": "T2b", **gone})
            await hub({"key": b, "label": "원래 A", "renamed_from": a, "previous_keys": [a], "updated_at": "T2c"})
        if form.startswith("renamed_report"):
            await db.execute(update(ImpactReport).where(ImpactReport.id == r.id).values(
                eng_meta={"project": a, "dev_revision": {"code": "dv1"}}))           # 사람이 리포트 과제명을 A 로 고침
        await hub({"key": a, "label": f"다시 쓴 {a}", "updated_at": "T3"})
        await hub({"key": d, "label": "다시 쓴 A 가 D 로", "renamed_from": a, "previous_keys": [a], "updated_at": "T4"})
        await onto.reflect_after_sync(db)
        got = await onto.auto_link_tasks(db, report_ids=[r.id])
        assert await _linked(db, r.id) == [f"{d if want == 'D' else b}@dv1"], (form, got)
    finally:
        await db.rollback()
