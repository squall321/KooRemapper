# 부착 검토 — 사람이 쓸 덱을 정할 때까지 자동 해석이 기다리고, 옮긴 안을 짓고, 이어 지은 세션이 물려받고, 안마다 묶일 자리를 센다
"""계획 docs/01-plan/features/codex-carryover-1226.plan.md. 계획은 StepForge 가 낸 합성 개정이다 — BRACKET(PID 3)이 X 로 0.5 mm 가고 그 위의
질량 덩어리(PID 8 · 덱 전용)는 그대로 남는다. 이월 잡은 실제 바이너리로 돌리고 해석은 내지 않는다."""
from __future__ import annotations

import asyncio
import hashlib
import json
import sys
import uuid
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest
from sqlalchemy import false, select

import app.main  # noqa: F401 — 로그를 다시 세우므로(basicConfig force) 시험이 기록을 받기 전에 부른다
from app.config import settings
from app.database import SessionLocal
from app.models import Session, SessionFile
from app.modules.auto import drop, services
from app.modules.sessions import attachment as A
from app.modules.sessions import derive as D
from app.modules.sessions import variants as V
from app.shared import storage
from test_auto_drop import _cleanup, _counts, _subject, _user, ready  # noqa: F401 — ready 는 fixture
from test_derive_carryover import EX, _bundle, _call, _derive, _files, _flatten_supported, _include_case, _include_derive, _prior, _run_job

pytestmark = pytest.mark.asyncio(loop_scope="session")
DATA = EX.parents[1] / "tools/regress/data/apply_carryover_plan/stepforge_revision"
DECK = (EX / "deck.k").read_bytes()
PROFILE = "fullangle_162"
FOLLOW = {"moves": [{"pid": 8, "leader": 3}]}


def _tied(slave: int, master: int) -> bytes:
    """두 파트를 묶는 TIED 접촉 한 장을 더한 덱."""
    card = ("*CONTACT_TIED_SURFACE_TO_SURFACE_ID\n%10d%s\n%10d%10d%10d%10d         0         0         0         0\n"
            "       0.2       0.1       0.0       0.0       0.0         0       0.0  1.00E+20\n"
            "       1.0       1.0       0.0       0.0       1.0       1.0       1.0       1.0\n") % (801, "MASS", slave, master, 3, 3)
    return DECK.replace(b"*END", card.encode() + b"*END")


async def _derived(db, u, prior, case="minor", *, deck=DECK, edit=None) -> Session:
    """합성 개정 하나를 앞 세션에 이월하고 적용 잡까지 돌린다."""
    folder = DATA / case
    plan = json.loads((folder / "plan.json").read_bytes())
    plan["deck"]["sha256"] = hashlib.sha256(deck).hexdigest()
    if edit:
        edit({p["pid"]: p for p in plan["parts"]}, plan)
    field = folder / "field_2.bin"
    r = await _derive(u, prior.id, files=_bundle(json.dumps(plan, ensure_ascii=False).encode(),
                                                 [("field_2.bin", (field if field.is_file() else DATA / "minor/field_2.bin").read_bytes())]))
    assert r.status_code == 201, r.text
    return await _applied(db, r.json()["data"])


async def _applied(db, got: dict) -> Session:
    await _run_job(got["job_id"])
    s = await db.get(Session, got["session_id"], populate_existing=True)
    deck, = await services.session_inputs(db, s)
    return s


async def _open(db, u, deck=DECK, **kw) -> tuple[Session, Session]:
    prior = await _prior(db, u, files=[("deck.k", deck)], visibility=kw.pop("visibility", "department"))
    return prior, await _derived(db, u, prior, deck=deck, **kw)


async def _view(u, s, status=200):
    r = await _call(u, "GET", f"/sessions/{s.id}/attachment-review")
    assert r.status_code == status, r.text
    return r.json().get("data")


async def _choose(db, u, s, *, sha=None, note="위치와 접촉을 확인했습니다", status=200):
    if sha is None:
        deck, = await services.session_inputs(db, s)
        sha = deck.sha256
    r = await _call(u, "POST", f"/sessions/{s.id}/attachment-review", json={"deck_sha256": sha, "note": note})
    assert r.status_code == status, r.text
    return r.json().get("data")


async def _follow(u, s, body, status=201):
    r = await _call(u, "POST", f"/sessions/{s.id}/attachment-review/follow", json=body)
    assert r.status_code == status, r.text
    return r.json().get("data")


async def _held(u, s) -> list[str]:
    r = await _call(u, "POST", "/auto/check", json={"subject": _subject(s), "profile": PROFILE})
    got = r.json()["data"]
    assert got["ready"] == (not got["missing"])
    return [m["why"] for m in got["missing"] if (m["kind"], m["name"]) == ("human_input", "touches_changed")]


async def _todo(u) -> list[tuple[str, str]]:
    """대시보드의 「지금 볼 것」 가운데 부착 검토 — (세션, 까닭)."""
    r = await _call(u, "GET", "/attention")
    assert r.status_code == 200, r.text
    return [(i["session_id"], i["detail"]) for i in r.json()["data"]["items"] if i["kind"] == "attachment_review"]


async def _listed(db, u, since) -> list[str]:
    """바뀐 것 목록을 한 줄씩 끝까지 — 접어 읽는 쪽이 쓰는 마지막 줄까지."""
    out = []
    while True:
        page = await services.changes(db, u, since=since, limit=1)
        out += [i["subject"]["refs"]["dynaforge"] for i in page["items"]]
        since = page["next_since"]
        if page["complete"]:
            return out


async def _now(db, u) -> str:
    return (await services.changes(db, u, since=None, limit=500))["next_since"]


# ── 멈추기 · 정하기 ─────────────────────────────────────────────────────────

async def test_a_deck_with_an_open_attachment_waits_until_its_owner_decides(db, ready, monkeypatch, caplog):
    u, other = await _user(db), await _user(db)
    try:
        ready(u)
        prior, s = await _open(db, u, visibility="company")
        await db.refresh(s)
        why, = await _held(u, s)
        assert "PID 8 ↔ PID 3" in why and s.id not in why and prior.id not in why
        view = await _view(u, s)
        row, = view["rows"]
        assert (view["status"], row["pid"], row["with"][0]["pid"], row["with"][0]["action"], row["with"][0]["translation"]) == (
            "pending", 8, 3, "transform", [.5, 0, 0])
        only, = view["candidates"]
        assert (only["session_id"], only["label"], only["stay"], only["job"]["state"], only["chosen"]) == (s.id, "그대로 둔 안", [8], "done", False)
        before = await _counts(db)
        r = await _call(u, "POST", "/auto/submit", json={"subject": _subject(s), "profile": PROFILE, "idem_key": uuid.uuid4().hex * 2})
        assert r.status_code == 400 and r.json()["data"]["error"] == "not_ready" and await _counts(db) == before
        # 정하는 것은 주인뿐이다 — 남은 보기만 하고, 게이트웨이 계정은 제 세션이어도 못 정한다
        assert (await _view(other, s))["can_choose"] is False and view["can_choose"] is True
        await _choose(db, other, s, status=404)
        with monkeypatch.context() as m:
            m.setattr(settings, "auto_service_emails", u.email)
            assert (await _view(u, s))["can_choose"] is False
            await _choose(db, u, s, status=403)
        await _choose(db, u, s, sha="0" * 64, status=409)
        await _choose(db, u, s, note="   ", status=422)
        await _choose(db, u, prior, status=409)                 # 정할 것이 없는 세션
        assert await _held(u, s) == [why]
        since = await _now(db, u)
        with caplog.at_level("INFO"):
            got = await _choose(db, u, s, note=" 묶인 절점을 확인했습니다 ")
        assert got["status"] == "chosen" and got["why"] is None and got["candidates"][0]["review"]["note"] == "묶인 절점을 확인했습니다"
        assert u.email not in json.dumps(got) and any(s.id in x.getMessage() and u.email in x.getMessage() for x in caplog.records)
        assert await _held(u, s) == [] and await _listed(db, u, since) == [s.id]
        # 결정은 그 덱에만 — 덱이 바뀌면 다시 본다
        deck, = await services.session_inputs(db, s)
        r = await _call(u, "PATCH", f"/sessions/{s.id}/parts/8", json={"file_id": deck.id, "title": "MASS 2"})
        assert r.status_code == 200, r.text
        view = await _view(u, s)
        assert view["status"] == "pending" and view["candidates"][0]["review"]["stale"] is True and await _held(u, s) == [why]
    finally:
        await _cleanup([u, other])


async def test_nothing_else_is_judged_differently(db, ready, monkeypatch):
    """부착 검토가 없는 세션은 예전과 글자까지 같다 — 목록 · 확인. 달라지는 것은 검토가 남은 이월 덱 하나다."""
    u = await _user(db)
    try:
        ready(u)
        prior, s = await _open(db, u)
        done = await _derived(db, u, prior, edit=lambda parts, plan: parts[8].pop("touches_changed"))
        start = services._encode_cursor((await db.get(Session, prior.id)).created_at, "")

        async def seen():
            page = await services.changes(db, u, since=start, limit=50)
            return page["items"], [await drop.check(db, u, _subject(x), PROFILE) for x in (prior, done)], await drop.check(db, u, _subject(s), PROFILE)

        async def nothing(*args):
            return None
        now = await seen()
        with monkeypatch.context() as m:
            m.setattr(A, "hold", nothing)
            m.setattr(services, "unchosen", false)
            was = await seen()
        assert now[:2] == was[:2] and len(now[0]) == 3 and all(c["ready"] for c in now[1])
        assert was[2]["ready"] and not now[2]["ready"] and now[2]["inputs"] == was[2]["inputs"]
        item, = [i for i in now[0] if i["subject"]["refs"]["dynaforge"] == s.id]
        assert item["ready"]["deck_ready"] is item["ready"]["final"] is True and set(item["lineage"]) == {"derived_from", "state", "plan_key", "kind"}
        assert (await _view(u, done))["status"] == (await _view(u, prior))["status"] == "none"
    finally:
        await _cleanup([u])


async def test_a_plan_that_cannot_be_read_waits_too(db, ready):
    u = await _user(db)
    try:
        ready(u)
        _, s = await _open(db, u)
        plan, = [f for n, f in (await _files(db, s.id)).items() if n.endswith("/plan.json")]
        path = storage.abs_path(plan.rel_path)
        for raw in (b'{"parts": [{"pid": 8, "touches_changed": [3]}], "deck": 1}', b"[", None):
            path.write_bytes(raw) if raw else path.unlink()
            why, = await _held(u, s)
            assert "이월 계획을 읽지 못해" in why
        assert (await _view(u, s))["unread"] is True
        await _follow(u, s, FOLLOW, 409)
        assert (await _choose(db, u, s))["status"] == "chosen" and await _held(u, s) == []
    finally:
        await _cleanup([u])


# ── 옮긴 안 ──────────────────────────────────────────────────────────────

async def test_a_moved_candidate_is_built_beside_and_only_the_chosen_deck_goes_on(db, ready):
    u, other = await _user(db), await _user(db)
    try:
        ready(u)
        prior, keep = await _open(db, u, visibility="company")
        since = await _now(db, u)
        await _follow(other, keep, FOLLOW, 404)                  # 보이는 세션이어도 주인만 짓는다
        got = await _follow(u, keep, FOLLOW)
        assert (await _follow(u, keep, FOLLOW, 200))["session_id"] == got["session_id"]
        follow = await _applied(db, got)
        assert follow.derived_from["moves"] == [{"pid": 8, "leader": 3, "offset_mm": [0, 0, 0], "with": [3]}] and follow.name.endswith("PID 8 — PID 3 따라")
        assert (follow.linked_cad, follow.dev_rev, follow.task_key) == (keep.linked_cad, keep.dev_rev, keep.task_key)
        # 유지안과 다른 것은 PID 8 의 절점 38개뿐이고 X 로 0.5 다
        decks = [storage.abs_path((await services.session_inputs(db, x))[0].rel_path).read_bytes().splitlines() for x in (keep, follow)]
        moved = [(a, b) for a, b in zip(*decks, strict=True) if a != b]
        assert len(moved) == 38 and all(float(b[8:24]) - float(a[8:24]) == .5 and a[24:] == b[24:] for a, b in moved)
        # 고르기 전 — 둘 다 멈춰 있고, 옮긴 안은 목록에도 머리에도 없다
        for x in (keep, follow):
            assert "PID 8 ↔ PID 3" in (await _held(u, x))[0]
        (sid, why), = await _todo(u)                             # 할 일은 하나다 — 견주려고 지은 안은 따로 묻지 않는다
        assert sid == keep.id and "PID 8 ↔ PID 3" in why and await _todo(other) == []
        assert follow.id not in await _listed(db, u, since) and await D.head_of(db, prior.id, keep.derived_from["step_forge_project"]) == keep.id
        view = await _view(u, follow)
        assert view["rows"] == [] and [(c["session_id"], c["stay"], bool(c["moves"])) for c in view["candidates"]] == [(keep.id, [8], False), (follow.id, [], True)]
        # 하나를 정하면 그것만 나가고 목록의 마지막 줄이 된다
        for chosen, held in ((follow, keep), (keep, follow), (follow, keep)):
            since = await _now(db, u)
            view = await _choose(db, u, chosen)
            assert {c["session_id"]: c["chosen"] for c in view["candidates"]} == {chosen.id: True, held.id: False}
            assert await _held(u, chosen) == [] and len(await _held(u, held)) == 1 and await _todo(u) == []
            assert (await _listed(db, u, since))[-1] == chosen.id
            assert await D.head_of(db, prior.id, keep.derived_from["step_forge_project"]) == chosen.id
        # 이동과 결정은 세션 하나를 볼 때만 보인다 — 계보 요약의 글자 수를 쓰지 않는다
        full = (await _call(u, "GET", f"/sessions/{follow.id}")).json()["data"]["derived_from"]
        assert full["moves"][0]["pid"] == 8 and set(full["review"]) == {"deck_sha256", "note", "at"}
        short = (await _call(u, "GET", f"/sessions/{follow.id}/lineage")).json()["data"]["derived_from"]
        assert not {"moves", "review"} & set(short)
        follow.visibility = "private"                            # 비공개인 안은 다른 사람의 목록에 없다
        await db.commit()
        assert [[c["session_id"] for c in (await _view(x, keep))["candidates"]] for x in (u, other)] == [[keep.id, follow.id], [keep.id]]
    finally:
        await _cleanup([u, other])


async def test_only_plans_for_the_same_revision_share_a_decision(db):
    """무리는 같은 앞 세션 · 같은 새 판의 이월 안이다 — 새 판이 적히지 않은 계획이어도 일괄 후보나 돌려받은 덱과 섞이지 않는다."""
    u, other = await _user(db), await _user(db)
    try:
        prior = await _prior(db, u)

        async def child(owner=u, up=prior.id, **origin):
            sid = uuid.uuid4().hex[:26]
            db.add(Session(id=sid, user_id=owner.id, name=sid, storage_path=storage.session_rel_dir(owner.id, sid), derived_from={"session_id": up, **origin}))
            await db.commit()
            return await db.get(Session, sid)
        one, old = await child(kind="carryover", step_forge_project=None), await child()          # old — kind 칸이 생기기 전의 이월
        named, variant, app = await child(kind="carryover", step_forge_project="P"), await child(kind="variant"), await child(kind="app", app="BatteryForge")
        await child(other, kind="carryover", step_forge_project=None), await child(up="x" * 26, kind="carryover", step_forge_project=None)
        for s, group in ((one, {one, old}), (old, {one, old}), (named, {named}), (variant, {variant}), (app, {app}), (prior, {prior})):
            assert set((await db.execute(select(Session.id).where(A._group(s)))).scalars()) == {x.id for x in group}
    finally:
        await _cleanup([u, other])


@pytest.mark.parametrize("moves, why", [
    ([{"pid": 8, "leader": 2}], "상대가 아닙니다"), ([{"pid": 4, "leader": 3}], "덱 전용 부품이 아닙니다"), ([{"pid": 8}], "옮길 거리가 없습니다"),
    ([{"pid": 8, "leader": 3}, {"pid": 8, "offset_mm": [1, 0, 0]}], "덱 전용 부품이 아닙니다"),
    ([{"pid": 8, "offset_mm": [1, 0]}], None), ([{"pid": 8, "offset_mm": [float("nan"), 0, 0]}], None), ([{"pid": 8, "offset_mm": [1e9, 0, 0]}], None),
    ([{"pid": 8, "leader": 3, "turn_deg": 5}], None), ([], None)])
async def test_a_move_that_cannot_be_made_is_refused(db, moves, why):
    u = await _user(db)
    try:
        _, s = await _open(db, u)
        before = await _counts(db)
        r = await _call(u, "POST", f"/sessions/{s.id}/attachment-review/follow", content=json.dumps({"moves": moves}).encode(),
                        headers={"content-type": "application/json"})
        assert r.status_code == 422 and (why is None or why in r.json()["message"]), r.text
        assert await _counts(db) == before
    finally:
        await _cleanup([u])


async def test_two_decisions_at_once_leave_one(db, ready, monkeypatch):
    """둘이 함께 무리를 읽고 저마다 정하면 결정이 둘 남는다 — 먼저 온 쪽이 끝날 때까지 뒤에 온 쪽은 무리를 읽지 못한다."""
    u = await _user(db)
    try:
        ready(u)
        _, keep = await _open(db, u)
        follow = await _applied(db, await _follow(u, keep, FOLLOW))
        shas = [(await services.session_inputs(db, x))[0].sha256 for x in (keep, follow)]
        look, met, calls = A.look, asyncio.Event(), []

        async def slow(db_, s):                                  # 무리를 읽은 다음 자리 — 둘이 만나거나 0.5 초를 기다린다
            calls.append(s.id)
            met.set() if len(calls) == 2 else None
            try:
                await asyncio.wait_for(met.wait(), .5)
            except asyncio.TimeoutError:
                pass
            return await look(db_, s)
        with monkeypatch.context() as m:
            m.setattr(A, "look", slow)
            await asyncio.gather(_choose(db, u, keep, sha=shas[0]), _choose(db, u, follow, sha=shas[1]))
        async with SessionLocal() as fresh:
            rows = [await fresh.get(Session, x.id) for x in (keep, follow)]
            assert ["review" in x.derived_from for x in rows].count(True) == 1
        assert sorted([len(await _held(u, x)) for x in (keep, follow)]) == [0, 1]
    finally:
        await _cleanup([u])


async def test_the_same_deck_from_another_plan_needs_its_own_decision(db, ready):
    u = await _user(db)
    try:
        ready(u)
        prior, first = await _open(db, u)
        await _choose(db, u, first)
        second = await _derived(db, u, prior, edit=lambda parts, plan: parts[1].update(why="판단을 다시 적었다"))
        decks = [(await services.session_inputs(db, x))[0].sha256 for x in (first, second)]
        assert decks[0] == decks[1] and len(await _held(u, second)) == 1
        later = await _derived(db, u, prior, edit=lambda parts, plan: plan["cad"]["new"].update(project_id="another-revision"))
        await _choose(db, u, later)                              # 새 판이 다르면 다른 무리다
        assert await _held(u, first) == []
        await _choose(db, u, second)
        assert [len(await _held(u, x)) for x in (first, second, later)] == [1, 0, 0]
        since = await _now(db, u)
        await _choose(db, u, first)                              # 둘 다 목록에 있는 안이다 — 푼 안보다 정한 안이 뒤에 온다
        assert await _listed(db, u, since) == [second.id, first.id]
    finally:
        await _cleanup([u])


async def test_every_touched_part_is_decided_or_moved(db, ready):
    """부착 줄이 둘이면 하나만 옮긴 안에도 다른 줄이 남는다."""
    u = await _user(db)
    try:
        ready(u)
        _, keep = await _open(db, u, edit=lambda parts, plan: parts[7].update(mapping="deck_only", members=[], touches_changed=[2, 3]))
        why, = await _held(u, keep)
        assert "PID 7 ↔ PID 2 · PID 7 ↔ PID 3 · PID 8 ↔ PID 3" in why and "외" not in why
        one = await _applied(db, await _follow(u, keep, FOLLOW))
        both = await _applied(db, await _follow(u, keep, {"moves": [{"pid": 7, "offset_mm": [0, 0, .25]}, {"pid": 8, "leader": 3, "offset_mm": [.625, 0, 0]}]}))
        view = await _view(u, one)
        assert [(r["pid"], [w["pid"] for w in r["with"]]) for r in view["rows"]] == [(7, [2, 3])]
        assert [(c["label"], c["stay"]) for c in view["candidates"]] == [
            ("그대로 둔 안", [7, 8]), ("PID 8 — PID 3 따라", [7]), ("PID 7 — Z +0.25 mm / PID 8 — PID 3 따라 · X +0.625 mm", [])]
        assert len(await _held(u, one)) == len(await _held(u, both)) == 1
        again = await _applied(db, await _follow(u, one, {"moves": [{"pid": 7, "leader": 3}]}))    # 옮긴 안에서 남은 줄을 마저 옮긴다
        assert [m["pid"] for m in again.derived_from["moves"]] == [8, 7]
        await _choose(db, u, both)
        assert [len(await _held(u, x)) for x in (keep, one, both, again)] == [1, 1, 0, 1]
    finally:
        await _cleanup([u])


# ── 물려받기 ─────────────────────────────────────────────────────────────

async def test_the_next_revision_carries_what_nobody_decided(db, ready):
    """A → B 에서 벌어진 자리는 B → C 의 계획에 다시 나오지 않는다 — 앞 판을 거슬러 본다."""
    u, other = await _user(db), await _user(db)
    try:
        ready(u)
        a = await _prior(db, u, files=[("deck.k", DECK)], visibility="company")
        b = await _derived(db, u, a, "minor-chain/ab")
        deck, = await services.session_inputs(db, b)
        raw = storage.abs_path(deck.rel_path).read_bytes()
        c = await _derived(db, u, b, "minor-chain/bc", deck=raw)
        (b_row := await db.get(Session, b.id)).visibility = "private"
        await db.commit()
        why, = await _held(u, c)
        assert "PID 8 ↔ PID 3" in why and b_row.id not in why
        view = await _view(u, c)
        assert view["rows"] == [] and view["inherited"] == [{"session_id": b.id, "pid": 8, "with": [3]}] and view["status"] == "pending"
        assert [x["session_id"] for x in (await _view(other, c))["inherited"]] == [None]
        await _choose(db, u, c)                                  # 여기서 정하면 이 덱은 풀리고 앞 판은 그대로다
        assert await _held(u, c) == [] and len(await _held(u, b)) == 1
        d = await _derived(db, u, b, "minor-chain/bc", deck=raw, edit=lambda parts, plan: plan["cad"]["new"].update(project_id="rev-d"))
        assert len(await _held(u, d)) == 1
        await _choose(db, u, b)                                  # 앞 판에서 그 덱을 정하면 거기서 지은 것이 함께 풀린다
        assert await _held(u, d) == [] and (await _view(u, d))["status"] == "none"
        async with SessionLocal() as fresh:                       # 정한 덱이 아닌 다른 덱에서 지은 것은 아니다
            row = await fresh.get(Session, b.id)
            row.derived_from = {**row.derived_from, "review": {**row.derived_from["review"], "deck_sha256": "0" * 64}}
            await fresh.commit()
        assert len(await _held(u, d)) == 1
    finally:
        await _cleanup([u, other])


async def _returned(db, u, src, name="돌려받은 덱") -> Session:
    """부품 앱이 src 의 덱을 고쳐 돌려준 세션."""
    deck, = await services.session_inputs(db, src)
    r = await _call(u, "POST", "/sessions", json={"name": name, "derived_from": {"session_id": src.id, "app": "BatteryForge", "files": [{"filename": "deck.k", "sha256": deck.sha256}]}})
    s = await db.get(Session, r.json()["data"]["id"])
    s.task_key, s.dev_rev = src.task_key, src.dev_rev
    rel = f"{s.storage_path}/back.k"
    storage.abs_path(rel).parent.mkdir(parents=True, exist_ok=True)
    storage.abs_path(rel).write_bytes(storage.abs_path(deck.rel_path).read_bytes() + b"$ edited\n")
    db.add(SessionFile(session_id=s.id, filename="back.k", rel_path=rel, kind="input", size_bytes=1, sha256=storage.sha256_of(storage.abs_path(rel))))
    await db.commit()
    return s


async def test_deleting_the_deck_above_does_not_release_what_is_open(db, ready):
    """앞 세션을 지우면 거슬러 볼 것이 없어져 막던 것이 풀렸다(12-26) — 지울 때 남은 줄을 이어 지은 세션에 옮긴다."""
    u = await _user(db)
    try:
        ready(u)
        _, b = await _open(db, u)
        kid = await _returned(db, u, b)
        grand = await _returned(db, u, kid, "한 번 더 고친 덱")
        for s in (kid, grand):
            assert "PID 8 ↔ PID 3" in (await _held(u, s))[0]
        assert (await _call(u, "DELETE", f"/sessions/{b.id}")).status_code == 200
        for s in (kid, grand):
            await db.refresh(s)
            assert "PID 8 ↔ PID 3" in (await _held(u, s))[0]
        view = await _view(u, kid)
        assert view["status"] == "pending" and view["inherited"] == [{"session_id": None, "pid": 8, "with": [3]}] and view["unread"] is False
        assert "left" not in (await _call(u, "GET", f"/sessions/{kid.id}")).json()["data"]["derived_from"]      # 지운 세션의 번호를 내보이지 않는다
        assert [sid for sid, _ in await _todo(u)] == [grand.id]
        await _choose(db, u, kid)                                # 여기서 정하면 그 덱에서 이어 지은 것까지 풀린다
        assert await _held(u, kid) == await _held(u, grand) == [] and await _todo(u) == []
        # 정한 덱을 지우면 풀린 채로 남는다
        assert (await _call(u, "DELETE", f"/sessions/{kid.id}")).status_code == 200
        await db.refresh(grand)
        assert await _held(u, grand) == []
        # 옮겨 적은 것이 없으면(이 판 전에 지운 세션) 모른다고 하고 멈춘다
        async with SessionLocal() as fresh:
            row = await fresh.get(Session, grand.id)
            row.derived_from = {k: v for k, v in row.derived_from.items() if k != "left"}
            await fresh.commit()
        why, = await _held(u, grand)
        assert "앞 세션이 지워져" in why and (await _view(u, grand))["unread"] is True
    finally:
        await _cleanup([u])


async def test_one_open_decision_is_asked_once_and_never_pushed_out(db, ready):
    """같은 결정을 여럿이 기다리면 한 줄이다. 정할 것이 없는 세션이 앞에 많아도 빠지지 않는다 — 앞의 여섯만 보던 때(12-26)에는 사라졌다."""
    u = await _user(db)
    try:
        ready(u)
        prior, b = await _open(db, u)
        kids = [await _returned(db, u, b, f"돌려받은 {i}") for i in range(3)]
        (sid, why), = await _todo(u)
        assert sid == b.id and "PID 8 ↔ PID 3" in why and "3개가 기다립니다" in why
        for i in range(8):                                       # 원본에서 돌아온, 정할 것이 없는 새 덱 여덟
            await _returned(db, u, prior, f"다른 덱 {i}")
        assert [s for s, _ in await _todo(u)] == [b.id]
        # 앞 덱에서 고를 수 없으면(입력 덱이 둘) 저마다 묻는다
        rel = f"{b.storage_path}/other.k"
        storage.abs_path(rel).write_bytes(b"*KEYWORD\n*END\n")
        db.add(SessionFile(session_id=b.id, filename="other.k", rel_path=rel, kind="input", size_bytes=1, sha256=storage.sha256_of(storage.abs_path(rel))))
        await db.commit()
        assert sorted(s for s, _ in await _todo(u)) == sorted(k.id for k in kids)
        mine, = (await _view(u, b))["candidates"]
        assert mine["deck"] is None and mine["decks"] == 2
    finally:
        await _cleanup([u])


async def test_a_part_deleted_later_is_not_asked_about(db, ready):
    u = await _user(db)
    try:
        ready(u)
        a = await _prior(db, u, files=[("deck.k", DECK)])
        b = await _derived(db, u, a, "minor-chain/ab")
        c = Session(id=uuid.uuid4().hex[:26], user_id=u.id, name="c", storage_path=storage.session_rel_dir(u.id, "c"),
                    derived_from={**b.derived_from, "session_id": b.id})
        db.add(c)
        await db.commit()
        plan = json.loads((DATA / "minor-chain/bc/plan.json").read_bytes())
        for action, left in (("delete", []), ("transform", [8])):
            next(p for p in plan["parts"] if p["pid"] == 8)["action"] = action
            rel = f"{c.storage_path}/{action}.json"
            storage.abs_path(rel).parent.mkdir(parents=True, exist_ok=True)
            storage.abs_path(rel).write_text(json.dumps(plan))
            name = f"{D.KIND}/{c.derived_from['plan_key']}/{D.PLAN_NAME}"
            old = (await _files(db, c.id)).get(name)
            if old is not None:
                await db.delete(old)
                await db.flush()
            db.add(SessionFile(session_id=c.id, filename=name, rel_path=rel, kind=D.KIND, size_bytes=1))
            await db.commit()
            below = Session(id=uuid.uuid4().hex[:26], user_id=u.id, name="d", storage_path=c.storage_path, derived_from={"session_id": c.id, "kind": "variant"})
            assert [[r["pid"] for r in (await A.look(db, x)).inherited] for x in (c, below)] == [left, left], action
    finally:
        await _cleanup([u])


async def test_variants_and_returned_decks_inherit_the_open_review(db, ready):
    u = await _user(db)
    try:
        ready(u)
        _, b = await _open(db, u)
        deck, = await services.session_inputs(db, b)
        raw = storage.abs_path(deck.rel_path).read_bytes()

        async def put(s, name, kind="input"):
            rel = f"{s.storage_path}/{name}"
            storage.abs_path(rel).parent.mkdir(parents=True, exist_ok=True)
            storage.abs_path(rel).write_bytes(raw + b"$ edited\n")
            f = SessionFile(session_id=s.id, filename=name, rel_path=rel, kind=kind, size_bytes=1, sha256=storage.sha256_of(storage.abs_path(rel)))
            db.add(f)
            await db.commit()
            return f

        f = await put(b, "variants/x/0123456789ab.k", "variant")
        variant = await db.get(Session, (await V.promote(db, u, b.id, f.id))["session_id"])

        async def returned(sha):
            r = await _call(u, "POST", "/sessions", json={"name": "돌려받은 덱", "derived_from": {
                "session_id": b.id, "app": "BatteryForge", **({"files": [{"filename": deck.filename, "sha256": sha}]} if sha else {})}})
            assert r.status_code == 201, r.text
            s = await db.get(Session, r.json()["data"]["id"])
            s.task_key, s.dev_rev = b.task_key, b.dev_rev
            await put(s, "back.k")
            return s
        same, older, silent = await returned(deck.sha256), await returned("1" * 64), await returned(None)
        for s in (variant, same, older, silent):
            assert "PID 8 ↔ PID 3" in (await _held(u, s))[0], s.name
            assert [c["session_id"] for c in (await _view(u, s))["candidates"]] == [s.id]
        await _choose(db, u, older)                              # 그 덱만 정한다 — 앞 세션도 형제도 그대로다
        assert [len(await _held(u, s)) for s in (b, variant, same, older, silent)] == [1, 1, 1, 0, 1]
        await _choose(db, u, b)                                  # 정한 덱을 가져간 것만 풀린다
        assert [len(await _held(u, s)) for s in (b, variant, same, older, silent)] == [0, 0, 0, 0, 0]
        async with SessionLocal() as fresh:
            row = await fresh.get(Session, older.id)
            row.derived_from = {k: v for k, v in row.derived_from.items() if k != "review"}
            await fresh.commit()
        assert len(await _held(u, older)) == 1
    finally:
        await _cleanup([u])


async def test_a_flattened_include_deck_is_decided_on_the_flat_deck(db, ready, tmp_path):
    if not _flatten_supported():
        pytest.skip("펼치기만 하는 strip 을 받는 바이너리가 필요하다")
    u = await _user(db)
    try:
        ready(u)
        _, got, job = await _include_derive(db, u, _include_case(tmp_path))
        s = await db.get(Session, got["session_id"], populate_existing=True)
        view = await _view(u, s)
        assert view["status"] == "pending" and view["candidates"][0]["deck"] is None and view["candidates"][0]["job"]["state"] == "queued"
        await _choose(db, u, s, sha="0" * 64, status=409)        # 덱이 아직 없다
        await _run_job(job.id)
        deck, = await services.session_inputs(db, s)
        assert deck.filename.endswith("_flat.k") and len(await _held(u, s)) == 1
        r = await _call(u, "GET", f"/sessions/{s.id}/attachment-review/faces", params={"pid": 8, "leader": 3})
        assert r.status_code == 200 and r.json()["data"]["source"] is None and r.json()["data"]["reason"], r.text
        await _choose(db, u, s)
        assert await _held(u, s) == []
        # 인클루드 파일에 든 부품은 실행기가 고치지 않는다(사용자 결정 11-07) — 옮긴 안은 서지 않고, 까닭이 안의 줄에 보인다
        follow = await _follow(u, s, FOLLOW)
        await _run_job(follow["job_id"])
        view = await _view(u, s)
        assert [(c["session_id"], c["job"]["state"], c["deck"] is None, c["chosen"]) for c in view["candidates"]] == [
            (s.id, "done", False, True), (follow["session_id"], "failed", True, False)]
        assert "include_edit" in view["candidates"][1]["job"]["detail"] and await _held(u, s) == []
    finally:
        await _cleanup([u])


# ── 맞닿은 자리 ───────────────────────────────────────────────────────────

async def _faces(u, s, pid=8, leader=3, status=200):
    r = await _call(u, "GET", f"/sessions/{s.id}/attachment-review/faces", params={"pid": pid, "leader": leader})
    assert r.status_code == status, r.text
    return r.json().get("data")


async def test_faces_count_the_same_on_the_deck_and_before_it_is_built(db):
    u, other = await _user(db), await _user(db)
    try:
        _, keep = await _open(db, u, _tied(8, 3), visibility="company")
        got = await _faces(other, keep)                           # 보이는 세션이면 읽는다
        assert got["tie"] == {"contact": 801, "type": "TIED_SURFACE_TO_SURFACE", "slave": 8, "masters": [3]} and got["reason"] is None
        assert got["solver_verified"] is False and got["tie_ratio"] == .05
        assert [(got["source"]["counts"][k]) for k in ("nodes", "tied", "outside_nids", "lost")] == [19, 17, [3385, 3394], 0]
        stay, = got["decks"]
        assert (stay["session_id"], stay["counts"]["tied"], stay["counts"]["lost_nids"], stay["counts"]["overlap_mm2"]) == (
            keep.id, 14, [3383, 3384, 3391], pytest.approx(4.7165, abs=1e-4))
        drawing = stay["drawing"]
        assert len(drawing["nodes"]) == 19 and sum(1 for *_, gap in drawing["nodes"] if gap == 0) == 14 and len(drawing["own"]) == 1 and drawing["faces"]
        # 짓기 전에 센 수가 지은 덱에서 센 수와 같다 — 따라 옮긴 자리도, 제안한 자리도
        plan = got["preview"]
        assert plan["leader"] == 3 and plan["counts"]["tied"] == 17 and plan["suggestion"]["offset_mm"] == [.625, 0, 0] and plan["reason"] is None
        follow = await _applied(db, await _follow(u, keep, FOLLOW))
        best = await _applied(db, await _follow(u, keep, {"moves": [{"pid": 8, "leader": 3, "offset_mm": plan["suggestion"]["offset_mm"]}]}))
        rows = {r["session_id"]: r["counts"] for r in (await _faces(u, keep))["decks"]}
        assert list(rows) == [keep.id, follow.id, best.id] and rows[follow.id] == plan["counts"]
        assert (rows[best.id]["outside"], rows[best.id]["max_gap_mm"]) == (plan["suggestion"]["outside"], pytest.approx(plan["suggestion"]["max_gap_mm"]))
        side = await _faces(u, follow)
        assert side["preview"] is None and {r["session_id"]: r["counts"] for r in side["decks"]} == rows
        await _faces(u, keep, 8, 2, 404)
        await _faces(u, keep, 4, 3, 404)
    finally:
        await _cleanup([u, other])


@pytest.mark.parametrize("deck, reason", [(DECK, "찾지 못했습니다"), (_tied(3, 8), None)], ids=["no_tie", "reversed"])
async def test_faces_say_why_when_they_do_not_measure(db, deck, reason, monkeypatch):
    u = await _user(db)
    try:
        _, s = await _open(db, u, deck)
        got = await _faces(u, s)
        if reason:
            assert reason in got["reason"] and got["source"] is got["preview"] is None and got["decks"] == []
            return
        # 덱 전용 부품이 기준 쪽이면 자리는 세고 찾지는 않는다
        assert got["tie"]["slave"] == 3 and got["source"]["counts"]["tied"] and got["preview"]["counts"]["lost"] == 0
        assert got["preview"]["suggestion"] is None and "기준(마스터)" in got["preview"]["reason"]
        with monkeypatch.context() as m:
            m.setattr(A, "DECK_MAX", 1000)
            assert "넘어" in (await _faces(u, s))["reason"]
        with monkeypatch.context() as m:
            m.setattr(A, "DRAWN_MAX", 3)
            assert (await _faces(u, s))["source"]["drawing"] is None
        async with SessionLocal() as fresh:
            for f in (await fresh.execute(select(SessionFile).where(SessionFile.session_id == s.id))).scalars():
                f.meta = None
            await fresh.commit()
        assert "읽은 기록이 없습니다" in (await _faces(u, s))["reason"]
    finally:
        await _cleanup([u])
