"""SP 코어 수신(층 1) — 받는 쪽 규칙 열여섯을 **하나씩** 고정한다(가짜 허브, 망 없음).

규칙의 정본은 StandardPlatform `backend/app/modules/coreapi/kit/01-AI-GUIDE.md` §5.6@e2676ad(키트 2026-11-06 판 — 규칙은 2026-10-21 판과 같다)다.
번호를 시험 이름에 그대로 달아 둔다 — 한 줄을 고칠 때 무엇을 깨는지 보이게. 여덟 단계를 통째로 겪게 하는 채점은
`test_sp_testbed.py`(SP 시험장)가 하고, 여기는 규칙 하나하나와 **DynaForge 사정**(허브 선과 우리 선이 한 표에 산다)을 본다.

이 파일이 지키는 것의 성질은 하나다 — **빈 것 · 안 온 것 · 모르는 것을 「없다」 로 읽지 않는다.** 그 셋을 잘못 접으면
허브에서 지워진 과제가 우리 쪽에 영원히 살거나, 멀쩡한 과제가 조용히 사라진다. 둘 다 몇 달 뒤에 발견된다.

10-14 판(규칙 열하나)에서 뜻이 바뀐 셋은 시험에 까닭을 적었다 — 0건 전량 · 합쳐진 쪽의 선 · 공개 안 된 타입.
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx
import pytest
import ulid
from sqlalchemy import delete, func, select, update

from app.models import (SOURCE_HUB, SOURCE_SELF, OntoCatalog, OntoObject, OntoPreviousKey, OntoRelation,
                        OntoSyncState, OntoType)
from app.runner.sp_core import NOT_PUBLISHED, SpCoreClient, sync_all
from app.runner.sp_core import save_relations as sp_core_save_relations

pytestmark = pytest.mark.asyncio(loop_scope="session")


class _Hub:
    """가짜 허브. `/core` 카탈로그(시험의 타입을 공개)와 `/core/{type}` 쪽들을 **적힌 순서대로** 낸다."""

    def __init__(self, slug, *, pages=None, relations=None, catalog=None, fail=None, fail_times=None,
                 relations_on=False, extra_types=()):
        self.slug = slug
        self.pages = list(pages or [])
        self.relations = list(relations or [])
        self.catalog_body = catalog
        self.fail = fail                 # (status, code) — 쪽 요청을 거절한다
        self.fail_times = fail_times     # None 이면 늘, 숫자면 그만큼만 거절한다
        self.relations_on = relations_on or bool(relations)
        self.extra_types = list(extra_types)
        self.asked: list[dict] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.asked.append({"path": path, "params": dict(request.url.params)})
        if path.endswith("/core"):
            return httpx.Response(200, json=self.catalog_body or {
                "system": "테스트허브", "revision": "r1", "as_of": "T0",
                "types": [{"slug": s, "label": s, "count": 0, "properties": [],
                           "relations": ["belongs_to"] if (self.relations_on and s == self.slug) else []}
                          for s in [self.slug, *self.extra_types]]})
        if path.endswith("/relations"):
            return httpx.Response(200, json=self.relations.pop(0) if self.relations
                                  else {"items": [], "as_of": "T1", "next": None})
        if self.fail and (self.fail_times is None or self.fail_times > 0):
            if self.fail_times is not None:
                self.fail_times -= 1
            status, code = self.fail
            return httpx.Response(status, json={"error": {"code": code, "message": "거절"}})
        if not self.pages:
            return httpx.Response(200, json={"items": [], "as_of": "T1", "next": None})
        return httpx.Response(200, json=self.pages.pop(0))


def _client(hub: _Hub, *, token="tok", sleeps=None) -> SpCoreClient:
    async def _sleep(sec):
        if sleeps is not None:
            sleeps.append(sec)
    return SpCoreClient("http://hub.test/api", token, sleep=_sleep,
                        client=httpx.AsyncClient(transport=httpx.MockTransport(hub.handler)))


async def _sync(db, hub, slug, **kw):
    return await sync_all(db, _client(hub, sleeps=kw.pop("sleeps", None)), types=[slug], **kw)


def _row(key, **kw):
    out = {"key": key, "label": kw.pop("label", f"이름-{key}"), "status": "active",
           "updated_at": "2026-10-14T00:00:00Z", "deleted": False, "hidden": False}
    out.update(kw)
    return out


def _page(items, *, as_of="T1", next_=None, **kw):
    return {"type_slug": "x", "items": items, "as_of": as_of, "next": next_, **kw}


@pytest.fixture()
async def slug(db):
    """시험마다 고유한 타입 slug — 개발 DB 를 공유하므로 서로를 밟지 않는다. 끝나면 남긴 것을 모두 걷는다."""
    s = f"t_{ulid.new().str[:12].lower()}"
    floor = (await db.execute(select(func.coalesce(func.max(OntoCatalog.id), 0)))).scalar_one()
    yield s
    await db.rollback()
    await db.execute(delete(OntoObject).where(OntoObject.type_slug.in_([s, f"{s}_b"])))
    await db.execute(delete(OntoRelation).where(OntoRelation.src_type.in_([s, f"{s}_b"])
                                                | OntoRelation.dst_type.in_([s, f"{s}_b"])))
    await db.execute(delete(OntoSyncState).where(OntoSyncState.type_slug.in_([s, f"{s}_b"])))
    await db.execute(delete(OntoPreviousKey).where(OntoPreviousKey.type_slug == s))
    await db.execute(delete(OntoType).where(OntoType.slug.in_([s, f"{s}_b"]), OntoType.source == SOURCE_HUB))
    await db.execute(delete(OntoCatalog).where(OntoCatalog.id > floor))
    await db.commit()


async def _objects(db, slug):
    return {o.key: o for o in (await db.execute(
        select(OntoObject).where(OntoObject.type_slug == slug)
        .execution_options(populate_existing=True))).scalars()}


async def _edges(db, slug):
    return (await db.execute(select(OntoRelation).where(OntoRelation.src_type == slug)
                             .execution_options(populate_existing=True))).scalars().all()


# ── 규칙 1 · 2 — 시계 ───────────────────────────────────────────────────────

async def test_rule1_the_server_clock_is_stored_verbatim(db, slug):
    """우리 시계로 만들면 몇 초 차이로 **그 사이 행이 샌다.**"""
    got = await _sync(db, _Hub(slug, pages=[_page([_row("A")], as_of="2026-10-14T01:02:03.456789Z")]), slug)
    await db.commit()
    assert got["result"] == "ok" and got["types"][slug]["rows"] == 1
    assert (await db.get(OntoSyncState, slug)).objects_as_of == "2026-10-14T01:02:03.456789Z"
    # 다음 받기는 그 값을 `since` 로 **그대로** 보낸다
    hub2 = _Hub(slug, pages=[_page([], as_of="T2")])
    await _sync(db, hub2, slug)
    asks = [a for a in hub2.asked if a["path"].endswith(slug)]
    assert asks[0]["params"]["since"] == "2026-10-14T01:02:03.456789Z"


async def test_rule2_the_clock_does_not_move_while_pages_remain(db, slug):
    """★쪽이 남았는데 시계를 옮기면 **남은 쪽을 영영 안 받는다.**"""
    got = await _sync(db, _Hub(slug, pages=[_page([_row("A")], as_of=None, next_="c1"),
                                            _page([_row("B")], as_of="TEND")]), slug)
    await db.commit()
    assert got["types"][slug]["pages"] == 2 and got["types"][slug]["rows"] == 2
    assert (await db.get(OntoSyncState, slug)).objects_as_of == "TEND"
    assert set(await _objects(db, slug)) == {"A", "B"}


async def test_rule2_a_half_received_run_keeps_the_old_clock(db, slug):
    """중간 쪽에서 끊기면 시계가 **안 움직인다** — 다음 받기가 거기서 다시 받는다."""
    await _sync(db, _Hub(slug, pages=[_page([_row("A")], as_of="T1")]), slug)
    await db.commit()
    broken = _Hub(slug, fail=(500, ""))
    got = await _sync(db, broken, slug, sleeps=[])
    await db.commit()
    assert got["result"] == "failed" and got["error"].startswith("server")
    assert (await db.get(OntoSyncState, slug)).objects_as_of == "T1", "시계가 움직였다"


# ── 규칙 3 — key 가 정체성 ──────────────────────────────────────────────────

async def test_rule3_the_second_run_updates_instead_of_creating(db, slug):
    await _sync(db, _Hub(slug, pages=[_page([_row("A", label="처음")])]), slug)
    await _sync(db, _Hub(slug, pages=[_page([_row("A", label="나중")], as_of="T2")]), slug)
    await db.commit()
    objs = await _objects(db, slug)
    assert len(objs) == 1, "같은 key 가 둘이 됐다"
    assert objs["A"].label == "나중" and objs["A"].source == SOURCE_HUB


# ── 규칙 4 — deleted · merged_into · hidden ─────────────────────────────────

async def test_rule4_deleted_is_marked_not_removed_and_keeps_its_fields(db, slug):
    """지우면 우리 기록이 가리키는 것이 사라진다. 그리고 지운 행은 **칸이 빈 채로** 온다 — 그것으로 덮으면 이미 쓴
    기록이 보일 값이 사라진다(§5.4-3)."""
    await _sync(db, _Hub(slug, pages=[_page([_row("A", properties={"grade": "A"})])]), slug)
    await _sync(db, _Hub(slug, pages=[_page([_row("A", deleted=True, properties={})], as_of="T2")]), slug)
    await db.commit()
    a = (await _objects(db, slug))["A"]
    assert a.deleted is True
    assert a.properties == {"grade": "A"}, "지운 행의 빈 칸으로 가진 칸을 덮었다"


async def test_rule4_merged_into_is_recorded(db, slug):
    await _sync(db, _Hub(slug, pages=[_page([_row("LOSER", deleted=True, merged_into="WINNER"),
                                             _row("WINNER")])]), slug)
    await db.commit()
    assert (await _objects(db, slug))["LOSER"].merged_into == "WINNER"


async def test_rule4_hidden_deactivates_but_never_creates_a_ghost(db, slug):
    """`hidden` 은 이름 · 칸이 **안 온다** — 없던 것을 만들면 빈 라벨의 유령 행이 화면에 뜬다."""
    await _sync(db, _Hub(slug, pages=[_page([_row("A")])]), slug)
    await _sync(db, _Hub(slug, pages=[_page(
        [{"key": "A", "label": "A", "hidden": True, "deleted": True, "updated_at": "T2"},
         {"key": "NEVER_SEEN", "label": "NEVER_SEEN", "hidden": True, "deleted": True, "updated_at": "T2"}],
        as_of="T2")]), slug)
    await db.commit()
    objs = await _objects(db, slug)
    assert set(objs) == {"A"}, "안 보이게 된 것을 새로 만들었다"
    assert objs["A"].deleted is True and objs["A"].hidden is True
    assert objs["A"].label == "이름-A", "이름이 식별자로 바뀌었다"


# ── 규칙 5 — 바뀐 식별자 ───────────────────────────────────────────────────

async def test_rule5_previous_keys_move_the_row_even_after_two_renames(db, slug):
    """오래 안 받았으면 가진 것이 마지막 옛 식별자가 아니다(A→B→C 에서 A) — 옛 식별자를 **전부** 본다.
    옮기지 않으면 새 식별자가 처음 보는 것이라 같은 것이 둘이 된다."""
    await _sync(db, _Hub(slug, pages=[_page([_row("V-2", label="옛 이름")])]), slug)
    await db.commit()
    got = await _sync(db, _Hub(slug, pages=[_page([_row("V-2b", label="새 이름", renamed_from="V-2a",
                                                         previous_keys=["V-2", "V-2a"])], as_of="T2")]), slug)
    await db.commit()
    objs = await _objects(db, slug)
    assert set(objs) == {"V-2b"}, f"개명 뒤 행이 {sorted(objs)} — 둘이 됐다"
    assert got["types"][slug]["renamed"] == 1 and objs["V-2b"].label == "새 이름"
    assert {"V-2", "V-2a"} <= set(objs["V-2b"].previous_keys or [])
    pairs = dict((await db.execute(select(OntoPreviousKey.old_key, OntoPreviousKey.key).where(
        OntoPreviousKey.type_slug == slug))).all())
    assert pairs == {"V-2": "V-2b", "V-2a": "V-2b"}, "옛 → 새 짝을 남기지 않으면 다른 곳의 옛 값을 못 푼다"


async def test_rule5_a_name_that_goes_and_comes_back_leaves_no_row_pointing_at_itself(db, slug):
    """이름이 갔다가 돌아오면(A → B → A) 옛 → 새 짝에 제 자신을 가리키는 줄(A → A)이 남았고, 행의 옛 식별자 목록에도 지금 이름이 들었다 —
    객체 보기의 `previous` 가 지금 key 를 옛 이름으로 말했다(다음 판 목록 11-15). 이제 그 줄을 걷는다 — 짝은 B → A 하나다."""
    await _sync(db, _Hub(slug, pages=[_page([_row("R-A")])]), slug)
    await _sync(db, _Hub(slug, pages=[_page([_row("R-B", renamed_from="R-A")], as_of="T2")]), slug)
    await _sync(db, _Hub(slug, pages=[_page([_row("R-A", renamed_from="R-B", previous_keys=["R-A", "R-B"])], as_of="T3")]),
                slug)
    await db.commit()
    objs = await _objects(db, slug)
    assert set(objs) == {"R-A"}, sorted(objs)
    pairs = sorted((await db.execute(select(OntoPreviousKey.old_key, OntoPreviousKey.key).where(
        OntoPreviousKey.type_slug == slug))).all())
    assert pairs == [("R-B", "R-A")], pairs
    assert "R-A" not in (objs["R-A"].previous_keys or []), objs["R-A"].previous_keys


async def test_rule5_another_object_taking_the_old_name_keeps_the_pair(db, slug):
    """다른 것이 옛 이름으로 바뀌면(A → B 뒤에 X → A) A → B 짝은 그대로다 — 원래 A 의 이름 바뀜이고 처음 받은 때도 그대로다. 예전엔 돌아옴
    (A → B → A)을 위한 지우기가 옛 key 가 A 인 짝을 모두 지워, 층 2 가 원래 A 의 판 · 별칭 · 다리 선을 B 로 옮길 근거를 잃었다(사용자 결정
    12-04 「좁힌다」 — 같은 것이 A 로 돌아올 때 생기는 제 자신을 가리키는 짝만 걷는다. 그 시험은 바로 위)."""
    async def pairs():
        return {o: (k, at) for o, k, at in (await db.execute(select(
            OntoPreviousKey.old_key, OntoPreviousKey.key, OntoPreviousKey.seen_at).where(
            OntoPreviousKey.type_slug == slug))).all()}

    await _sync(db, _Hub(slug, pages=[_page([_row("N-A"), _row("N-X")])]), slug)
    await _sync(db, _Hub(slug, pages=[_page([_row("N-B", renamed_from="N-A", previous_keys=["N-A"])], as_of="T2")]), slug)
    await db.commit()
    first = await pairs()
    await _sync(db, _Hub(slug, pages=[_page([_row("N-A", label="X 였던 것", renamed_from="N-X", previous_keys=["N-X"])],
                                            as_of="T3")]), slug)
    await db.commit()
    got = await pairs()
    assert got.get("N-A") == first["N-A"] == ("N-B", first["N-A"][1]), ("원래 A 의 이름 바뀜 짝을 지웠다", got)
    assert got["N-X"][0] == "N-A" and got["N-X"][1] > first["N-A"][1], got
    objs = await _objects(db, slug)
    assert set(objs) == {"N-A", "N-B"} and objs["N-A"].label == "X 였던 것", sorted(objs)


async def test_rule5_a_pair_keeps_the_time_it_was_first_received(db, slug):
    """사용자 결정 12-04 「판이 만들어진 때로 가른다」 — 옛 → 새 짝의 `seen_at` 은 우리 박스가 그 이름 바뀜을 **처음 받은 때**다(층 2 가 우리
    개정 · 별칭 가운데 그 앞에 지금 key 를 얻은 것만 옮긴다). 허브는 옛 식별자를 행마다 늘 함께 보낸다 — 예전엔 다시 받을 때마다 now() 로
    고쳐 써 처음 받은 때가 아니었다. 이어 바뀌면(A→B→C) A 는 처음 그대로 · B 는 B→C 를 받은 때, 이름이 갔다가 돌아오면(…→A) A 의 짝은
    걷히고 다시 바뀌면 그때부터 센다. 다시 쓴 A 가 다른 것(D)으로 바뀌면 A 의 짝은 그 이름 바뀜을 받은 때로 다시 센다."""
    async def pairs():
        return {o: (k, at) for o, k, at in (await db.execute(select(
            OntoPreviousKey.old_key, OntoPreviousKey.key, OntoPreviousKey.seen_at).where(
            OntoPreviousKey.type_slug == slug))).all()}

    async def receive(row, at):
        got = await _sync(db, _Hub(slug, pages=[_page([row], as_of=at)]), slug)
        await db.commit()
        assert got["result"] == "ok", got

    await receive(_row("K-A"), "T1")
    await receive(_row("K-B", renamed_from="K-A", previous_keys=["K-A"]), "T2")
    first = await pairs()
    await receive(_row("K-B", label="고친 이름", renamed_from="K-A", previous_keys=["K-A"]), "T3")     # 같은 것을 다시
    assert await pairs() == first, "같은 이름 바뀜을 다시 받았는데 처음 받은 때를 고쳐 썼다"
    await receive(_row("K-C", renamed_from="K-B", previous_keys=["K-A", "K-B"]), "T4")               # 이어 바뀜
    chain = await pairs()
    assert chain["K-A"] == ("K-C", first["K-A"][1]) and chain["K-B"][1] > first["K-A"][1], chain
    await receive(_row("K-A", renamed_from="K-C", previous_keys=["K-B", "K-C"]), "T5")               # 돌아옴
    back = await pairs()
    assert "K-A" not in back and back["K-B"] == ("K-A", chain["K-B"][1]) and back["K-C"][1] > chain["K-B"][1], back
    await receive(_row("K-B2", renamed_from="K-A", previous_keys=["K-B", "K-C", "K-A"]), "T6")       # 다시 바뀜
    again = await pairs()
    assert again["K-A"][0] == "K-B2" and again["K-A"][1] > back["K-C"][1], again
    assert again["K-C"] == ("K-B2", back["K-C"][1]), again
    await receive(_row("K-A", label="다시 쓴 A"), "T7")                                              # 허브가 A 를 다시 쓴다
    await receive(_row("K-D", renamed_from="K-A", previous_keys=["K-A"]), "T8")                       # 다시 쓴 A 가 D 로
    redo = await pairs()
    assert redo["K-A"][0] == "K-D" and redo["K-A"][1] > again["K-A"][1], redo



# 짝 장부 — 같은 사실을 다시 받으면 안 건드린다 · 사슬 고쳐 쓰기는 그 객체의 이력 안에서만 · 한 받기 안의 차례(사용자 결정 12-05 D1)

async def _ledger(db, slug):
    return {o: (k, at) for o, k, at in (await db.execute(select(
        OntoPreviousKey.old_key, OntoPreviousKey.key, OntoPreviousKey.seen_at).where(
        OntoPreviousKey.type_slug == slug))).all()}


def _to_keys(ledger):
    return {o: k for o, (k, _) in ledger.items()}


async def _rows(db, slug, *rows):
    from app.runner.sp_core import save_rows
    got = await save_rows(db, slug, [{"status": "active", "updated_at": "T1", **r} for r in rows])
    await db.commit()
    return got


async def test_rule5_rereceiving_the_original_leaves_the_takers_pair_alone(db, slug):
    """A → B 뒤 다른 것이 옛 이름을 차지한다(X → A). 허브는 원래 것(B)이 고쳐질 때마다 옛 식별자 A 를 다시 싣는다 — 그것은 이미 받은 사실이라
    짝 장부를 안 건드린다. 예전엔 사슬 고쳐 쓰기(옛 key 가 이번 행의 옛 식별자를 가리키는 짝을 모두 새 key 로)가 X → A 를 X → B 로 바꿔
    X 라는 이름이 B 로 풀렸다(적대 검토 RVQ1 p01)."""
    await _rows(db, slug, {"key": "A"}, {"key": "X"})
    await _rows(db, slug, {"key": "B", "renamed_from": "A", "previous_keys": ["A"], "updated_at": "T2"})
    await _rows(db, slug, {"key": "A", "label": "X 였던 것", "renamed_from": "X", "previous_keys": ["X"], "updated_at": "T3"})
    before = await _ledger(db, slug)
    await _rows(db, slug, {"key": "B", "label": "이름표만 고침", "renamed_from": "A", "previous_keys": ["A"], "updated_at": "T4"})
    after = await _ledger(db, slug)
    assert _to_keys(after) == {"A": "B", "X": "A"}, ("B 를 다시 받자 X → A 짝이 바뀌었다", _to_keys(after))
    assert after == before, "이미 받은 사실을 다시 받았는데 짝을 고쳐 썼다"


async def test_rule5_a_full_pull_leaves_the_pairs_it_already_holds_alone(db, slug):
    """A → B · X → A 를 받은 뒤 허브가 X 를 다시 쓴다. 처음부터 받기가 [B(옛 A) · A(옛 X) · X] 를 한 쪽으로 다시 보내도 달라진 것이 없다 —
    짝도 처음 받은 때도 그대로다. 예전엔 X → A 의 처음 받은 때를 다시 세어 재사용 X 기간의 판이 A 로 끌려갔다(RVQ1 p02 · b3)."""
    await _rows(db, slug, {"key": "A"}, {"key": "X"})
    await _rows(db, slug, {"key": "B", "renamed_from": "A", "previous_keys": ["A"], "updated_at": "T2"})
    await _rows(db, slug, {"key": "A", "label": "X 였던 것", "renamed_from": "X", "previous_keys": ["X"], "updated_at": "T3"})
    await _rows(db, slug, {"key": "X", "label": "다시 쓴 X", "updated_at": "T4"})
    first = await _ledger(db, slug)
    got = await _rows(db, slug, {"key": "B", "renamed_from": "A", "previous_keys": ["A"], "updated_at": "T2"},
                      {"key": "A", "label": "X 였던 것", "renamed_from": "X", "previous_keys": ["X"], "updated_at": "T3"},
                      {"key": "X", "label": "다시 쓴 X", "updated_at": "T4"})
    assert await _ledger(db, slug) == first, "다시 받은 전량에서 짝을 고쳐 쓰거나 다시 셌다"
    assert (got["renamed"], got["rekey_kept"]) == (0, 2) and sorted(await _objects(db, slug)) == ["A", "B", "X"], got


@pytest.mark.parametrize("last", ["B", "D"])
async def test_rule5_two_objects_that_both_carry_the_old_key_do_not_flip_the_pair(db, slug, last):
    """A → B 뒤 다시 쓴 A 가 D 로 바뀐다 — A 의 짝은 D 를 가리키고 그때로 다시 센다(13절). 이제 B 행도 D 행도 옛 식별자에 A 가 있다. 둘이
    번갈아 다시 와도 짝은 그대로다(각 행이 이미 지닌 사실이다). 예전엔 받을 때마다 A → B · A → D 로 뒤집히며 처음 받은 때를 다시 셌다
    (RVQ1 p04)."""
    await _rows(db, slug, {"key": "A"})
    await _rows(db, slug, {"key": "B", "renamed_from": "A", "previous_keys": ["A"], "updated_at": "T2"})
    await _rows(db, slug, {"key": "A", "label": "다시 쓴 A", "updated_at": "T3"})
    await _rows(db, slug, {"key": "D", "label": "다시 쓴 A", "renamed_from": "A", "previous_keys": ["A"], "updated_at": "T4"})
    settled = await _ledger(db, slug)
    assert _to_keys(settled) == {"A": "D"}, _to_keys(settled)
    await _rows(db, slug, {"key": "A", "label": "세 번째 A", "updated_at": "T5"})
    for step, which in enumerate(["B", "D", "B", "D"] if last == "D" else ["D", "B", "D", "B"]):
        await _rows(db, slug, {"key": which, "label": f"고침 {step}", "renamed_from": "A", "previous_keys": ["A"],
                               "updated_at": f"T{6 + step}"})
        assert await _ledger(db, slug) == settled, (step, which, _to_keys(await _ledger(db, slug)))


async def test_rule5_a_row_put_in_new_keeps_its_old_keys_so_a_resend_is_not_a_new_fact(db, slug):
    """옛 key 의 행을 남겨(조건 ②) 새 key 행이 **새로** 들어간 꼴도 그 행이 허브가 준 옛 식별자를 지닌다 — 다시 받아도 새 사실이 아니다.
    잠들었던 받는 쪽이 [다시 쓴 A][B(옛 A)] 를 받고, 그 뒤 다시 쓴 A 가 D 로 바뀌어(짝 A → D) 원래 것 B 가 다시 오면 짝은 A → D 그대로다.
    예전엔 새로 들어간 행이 옛 식별자를 안 지녀 B 를 받을 때마다 짝이 A → B 로 뒤집혔다."""
    await _sync(db, _Hub(slug, pages=[_page([_row("A", label="원래 A")])]), slug)
    await db.commit()
    await _sync(db, _Hub(slug, pages=[
        _page([_row("A", label="다시 쓴 A", updated_at="2026-12-01T00:00:00Z")], as_of=None, next_="c2"),
        _page([_row("B", label="원래 A 였던 것", renamed_from="A", previous_keys=["A"], updated_at="2026-12-02T00:00:00Z")],
              as_of="T2")]), slug)
    await db.commit()
    objs = await _objects(db, slug)
    assert sorted(objs) == ["A", "B"] and objs["B"].previous_keys == ["A"], (sorted(objs), objs["B"].previous_keys)
    await _sync(db, _Hub(slug, pages=[_page([_row("D", label="다시 쓴 A", renamed_from="A", previous_keys=["A"],
                                                  updated_at="2026-12-03T00:00:00Z")], as_of="T3")]), slug)
    await db.commit()
    settled = await _ledger(db, slug)
    assert _to_keys(settled) == {"A": "D"}, _to_keys(settled)
    await _sync(db, _Hub(slug, pages=[_page([_row("B", label="고친 B", renamed_from="A", previous_keys=["A"],
                                                  updated_at="2026-12-04T00:00:00Z")], as_of="T4")]), slug)
    await db.commit()
    assert await _ledger(db, slug) == settled, ("새로 들어간 B 를 다시 받자 짝이 뒤집혔다", _to_keys(await _ledger(db, slug)))



async def test_rule5_a_row_without_its_old_keys_learns_them_on_the_next_receipt(db, slug):
    """옛 식별자를 안 지닌 새 key 행(이 고침 앞에 새로 들어간 행)은 다음에 받을 때 그 옛 식별자를 지니게 된다 — 그 뒤로는 다시 받아도 새 사실이
    아니다. 다시 쓴 A 가 D 로 바뀐 뒤(짝 A → D) B 가 다시 와도 짝은 그대로다(사용자 결정 12-05 D1)."""
    await _rows(db, slug, {"key": "A"})
    await _rows(db, slug, {"key": "B", "renamed_from": "A", "previous_keys": ["A"], "updated_at": "T2"})
    await db.execute(update(OntoObject).where(OntoObject.type_slug == slug, OntoObject.key == "B").values(previous_keys=None))
    await db.commit()
    await _rows(db, slug, {"key": "B", "label": "고침", "renamed_from": "A", "previous_keys": ["A"], "updated_at": "T3"})
    assert (await _objects(db, slug))["B"].previous_keys == ["A"]
    await _rows(db, slug, {"key": "A", "label": "다시 쓴 A", "updated_at": "T4"})
    await _rows(db, slug, {"key": "D", "label": "다시 쓴 A", "renamed_from": "A", "previous_keys": ["A"], "updated_at": "T5"})
    settled = await _ledger(db, slug)
    await _rows(db, slug, {"key": "B", "label": "또 고침", "renamed_from": "A", "previous_keys": ["A"], "updated_at": "T6"})
    assert _to_keys(settled) == {"A": "D"} and await _ledger(db, slug) == settled, _to_keys(await _ledger(db, slug))


async def test_rule5_in_one_page_the_rename_that_freed_a_key_goes_before_the_taker(db, slug):
    """A → B 뒤 X → A 가 **한 쪽**에 [A(옛 X), B(옛 A)] 차례로 와도 허브에서 먼저 일어난 A → B 를 먼저 맞춘다(사용자 결정 12-05 D1). 원래 A
    의 행이 B 로 옮겨진 뒤 X 의 행이 A 로 오고, 짝 A → B 가 X → A 보다 먼저 적혀 반영이 받은 차례로 옮긴다. 예전엔 온 차례대로 돌아 X 의
    행이 유령으로 남고(A 가 아직 있어 조건 ①) 짝 차례가 거꾸로였다 — 반영이 X 의 판을 원래 A 의 판에 접어 함께 B 로 보냈다(RVQ1 q11 · b1)."""
    await _rows(db, slug, {"key": "A", "label": "원래 A"}, {"key": "X", "label": "원래 X"})
    ids = {k: o.id for k, o in (await _objects(db, slug)).items()}
    got = await _rows(db, slug, {"key": "A", "label": "X 였던 것", "renamed_from": "X", "previous_keys": ["X"], "updated_at": "T3"},
                      {"key": "B", "label": "원래 A", "renamed_from": "A", "previous_keys": ["A"], "updated_at": "T4"})
    objs = await _objects(db, slug)
    assert sorted(objs) == ["A", "B"] and (objs["B"].id, objs["A"].id) == (ids["A"], ids["X"]), \
        ("한 쪽 안의 차례가 거꾸로다", sorted(objs), {k: o.id for k, o in objs.items()}, ids)
    ledger = await _ledger(db, slug)
    assert _to_keys(ledger) == {"A": "B", "X": "A"} and ledger["A"][1] < ledger["X"][1], ledger
    assert (got["renamed"], got["rekey_kept"]) == (2, 0), got


async def test_rule5_in_one_pull_the_rename_that_freed_a_key_counts_before_the_taker_across_pages(db, slug):
    """같은 꼴이 쪽을 넘겨 오면(1쪽 A(옛 X) · 2쪽 B(옛 A)) 차례를 바꿀 수 없다 — 짝 A → B 를 앞 쪽에서 받은 X → A 의 처음 받은 때 **바로 앞**
    으로 찍어 반영이 A → B 를 먼저 돌게 한다(사용자 결정 12-05 D1). 객체 행은 남는 꼴이다 — 1쪽에서 A 가 아직 있어 X 의 행이 남고(조건 ①),
    2쪽의 B 는 A 를 이번 받기에서 받아 새로 들어간다(조건 ② — 그 받기는 선을 처음부터 받는다). 처음부터 받기의 정리까지 X 가 남는다.
    쪽마다 굳히는 받기(plm_sync — 굳기 앞에 그 쪽의 짝을 다시 찍는다)로 돌린다 — 바로 앞으로 찍은 짝은 다시 찍지 않아야 차례가 산다."""
    from app.worker.plm_sync import _CommitBeforeCall
    await _sync(db, _Hub(slug, pages=[_page([_row("A", label="원래 A"), _row("X", label="원래 X")])]), slug)
    await db.commit()
    hub = _Hub(slug, pages=[
        _page([_row("A", label="X 였던 것", renamed_from="X", previous_keys=["X"], updated_at="2026-12-01T00:00:00Z")],
              as_of=None, next_="c2"),
        _page([_row("B", label="원래 A", renamed_from="A", previous_keys=["A"], updated_at="2026-12-02T00:00:00Z")],
              as_of="T2")])
    got = await sync_all(db, _CommitBeforeCall(_client(hub), db), types=[slug])
    await db.commit()
    ledger = await _ledger(db, slug)
    assert _to_keys(ledger) == {"A": "B", "X": "A"}, _to_keys(ledger)
    assert ledger["A"][1] < ledger["X"][1], ("쪽을 넘긴 한 받기에서 짝 차례가 거꾸로다", ledger)
    assert sorted(await _objects(db, slug)) == ["A", "B", "X"], "남는 꼴이 바뀌었다 — 키트 알림 글 §5-2 를 고친다"
    assert got["types"][slug]["rekey_kept"] == 2, got["types"][slug]



async def test_rule5_a_truncated_history_still_carries_the_older_pairs_of_the_same_object(db, slug):
    """허브는 옛 식별자를 열 개까지만 싣는다(`objects/keys.py` MAX_HISTORY) — 오래 안 받은 받는 쪽에 C 가 `previous_keys: [B]` 만 달고 오면
    A 는 목록에서 빠져 있다. 옮긴 행(B)이 지닌 이름 이력에 A 가 있으니 그 짝 A → B 도 C 로 고쳐 쓴다(처음 받은 때 그대로) — 사슬 고쳐 쓰기는
    그 객체의 이력 안에서만 한다(사용자 결정 12-05 D1)."""
    await _rows(db, slug, {"key": "A"})
    await _rows(db, slug, {"key": "B", "renamed_from": "A", "previous_keys": ["A"], "updated_at": "T2"})
    first = await _ledger(db, slug)
    await _rows(db, slug, {"key": "C", "renamed_from": "B", "previous_keys": ["B"], "updated_at": "T3"})
    got = await _ledger(db, slug)
    assert _to_keys(got) == {"A": "C", "B": "C"} and got["A"][1] == first["A"][1], got
    assert set((await _objects(db, slug))["C"].previous_keys) == {"A", "B"}



async def test_rule5_a_new_pair_is_stamped_again_when_the_receive_commits_not_at_a_savepoint(db, slug):
    """받기가 찍은 짝은 그 트랜잭션이 굳기 바로 앞에 한 번 더 찍는다 — 그 사이(남에게 아직 안 보이는 창) 옛 key 로 확정한 것도 다음 반영이
    따라가게(적대 검토 RVQ3 · 권고 (가)). 반영 안의 저장점(begin_nested)이 풀릴 때는 찍지 않는다."""
    from app.runner.sp_core import save_rows
    await _rows(db, slug, {"key": "A"})
    await save_rows(db, slug, [{"key": "B", "status": "active", "updated_at": "T2", "renamed_from": "A", "previous_keys": ["A"]}])
    first = (await _ledger(db, slug))["A"][1]
    async with db.begin_nested():
        await db.execute(select(1))
    assert (await _ledger(db, slug))["A"][1] == first, "저장점이 풀릴 때 다시 찍었다"
    await db.commit()
    again = (await _ledger(db, slug))["A"][1]
    assert again > first, ("굳기 앞에 다시 찍지 않았다", first, again)
    await _rows(db, slug, {"key": "B", "label": "고침", "renamed_from": "A", "previous_keys": ["A"], "updated_at": "T3"})
    assert (await _ledger(db, slug))["A"][1] == again, "다시 받은 것(새 사실 아님)을 굳을 때 또 찍었다"


async def test_rule5_a_stamp_rolled_back_does_not_touch_the_pair_at_a_later_commit(db, slug):
    """되감은 트랜잭션이 찍었던 짝은 뒤의 굳힘에서 다시 찍지 않는다(그 찍음은 없던 일이다)."""
    from app.runner.sp_core import save_rows
    await _rows(db, slug, {"key": "A"})
    await _rows(db, slug, {"key": "B", "renamed_from": "A", "previous_keys": ["A"], "updated_at": "T2"})
    await _rows(db, slug, {"key": "A", "label": "다시 쓴 A", "updated_at": "T3"})
    settled = await _ledger(db, slug)
    await save_rows(db, slug, [{"key": "D", "status": "active", "updated_at": "T4", "renamed_from": "A", "previous_keys": ["A"]}])
    assert _to_keys(await _ledger(db, slug)) == {"A": "D"}
    await db.rollback()
    await _rows(db, slug, {"key": "X"})
    assert await _ledger(db, slug) == settled, "되감은 찍음을 뒤의 굳힘이 다시 찍었다"



@pytest.mark.parametrize("pages", ["one_page", "two_calls"])
async def test_rule5_every_pair_a_transaction_stamped_is_stamped_again_at_the_commit(db, slug, pages):
    """한 트랜잭션이 짝 둘(A → B · C → D)을 찍으면 굳기 바로 앞에 **둘 다** 굳는 때로 다시 찍는다 — 한 쪽에 함께 오든 두 번에 오든.
    마지막 것만 다시 찍으면 앞 짝의 창(찍은 뒤 굳기 전에 옛 key 로 확정한 것)이 다시 열린다(적대 검토 RVQ3 · 검토 rvpy9 의 구멍 r3)."""
    import asyncio

    from app.runner.sp_core import save_rows
    await _rows(db, slug, {"key": "A"}, {"key": "C"})
    b = {"key": "B", "status": "active", "updated_at": "T2", "renamed_from": "A", "previous_keys": ["A"]}
    d = {"key": "D", "status": "active", "updated_at": "T2", "renamed_from": "C", "previous_keys": ["C"]}
    if pages == "one_page":
        await save_rows(db, slug, [b, d])
    else:
        await save_rows(db, slug, [b])
        await save_rows(db, slug, [d])
    await asyncio.sleep(0.02)
    mid = (await db.execute(select(func.clock_timestamp()))).scalar_one()
    await db.commit()
    got = await _ledger(db, slug)
    assert _to_keys(got) == {"A": "B", "C": "D"}, got
    assert all(at > mid for _, at in got.values()), ("굳을 때 다시 찍지 않은 짝이 있다", mid, got)


async def test_rule5_a_pair_repointed_by_another_objects_rename_is_stamped_again_at_the_commit(db, slug):
    """A → B 가 굳은 뒤 A 를 다시 쓴 것이 D 로 바뀌면 짝을 A → D 로 고쳐 쓰고 지금으로 찍는다(다른 것의 이름 바뀜) — 그 찍음도 굳기 바로
    앞에 다시 찍는다. 안 하면 그 짝의 창이 열린 채다(검토 rvpy9 의 구멍 r6 — 새 짝만 다시 찍는 변이를 시험이 못 잡았다)."""
    import asyncio

    from app.runner.sp_core import save_rows
    await _rows(db, slug, {"key": "A"})
    await _rows(db, slug, {"key": "B", "renamed_from": "A", "previous_keys": ["A"], "updated_at": "T2"})
    await _rows(db, slug, {"key": "A", "label": "다시 쓴 A", "updated_at": "T3"})
    await save_rows(db, slug, [{"key": "D", "status": "active", "updated_at": "T4", "renamed_from": "A", "previous_keys": ["A"]}])
    await asyncio.sleep(0.02)
    mid = (await db.execute(select(func.clock_timestamp()))).scalar_one()
    await db.commit()
    key, at = (await _ledger(db, slug))["A"]
    assert key == "D" and at > mid, ("고쳐 쓴 짝을 굳을 때 다시 찍지 않았다", key, at, mid)


@pytest.mark.parametrize("how", ["rolled_back", "released", "inner_released_outer_rolled_back", "stamped_before_the_savepoint"])
async def test_rule5_a_stamp_inside_a_rolled_back_savepoint_is_not_stamped_again_at_the_commit(db, slug, how):
    """저장점(begin_nested) 안에서 찍은 짝은 그 저장점이 되감기면 굳힐 때 다시 찍지 않는다 — 그 찍음은 저장점과 함께 없던 일이라, 다시 찍으면
    이미 굳어 있던 짝(A → B)의 처음 받은 때를 굳는 때로 고쳐 쓴다(적대 검토 r4 — 예전엔 목록에 남아 +93 ms). 안쪽 저장점이 풀린 뒤 바깥
    저장점이 되감겨도 같다. 풀린 저장점의 찍음(`released`) · 저장점 앞에서 찍은 짝을 저장점 안에서 또 찍고 되감은 것(`stamped_before_the_savepoint`)
    은 그 트랜잭션의 찍음이라 굳힐 때 다시 찍는다."""
    from app.runner.sp_core import save_rows

    async def rename(key: str, at: str) -> None:
        await save_rows(db, slug, [{"key": key, "status": "active", "updated_at": at, "renamed_from": "A", "previous_keys": ["A"]}])

    if how == "stamped_before_the_savepoint":
        await _rows(db, slug, {"key": "A"})
        await rename("B", "T2")                       # 이 트랜잭션이 짝 A → B 를 찍는다(아직 안 굳음)
        first = (await _ledger(db, slug))["A"][1]
        try:
            async with db.begin_nested():
                await rename("X", "T3")               # 같은 짝을 저장점 안에서 또 찍는다(A → X) — 되감는다
                raise RuntimeError("되감기")
        except RuntimeError:
            pass
        await db.commit()
        got = await _ledger(db, slug)
        assert _to_keys(got) == {"A": "B"} and got["A"][1] > first, ("저장점 앞의 찍음을 굳힐 때 다시 찍지 않았다", first, got)
        return
    await _rows(db, slug, {"key": "A"})
    await _rows(db, slug, {"key": "B", "renamed_from": "A", "previous_keys": ["A"], "updated_at": "T2"})
    await _rows(db, slug, {"key": "A", "label": "다시 쓴 A", "updated_at": "T3"})
    settled = await _ledger(db, slug)
    inside = None
    try:
        async with db.begin_nested():
            if how == "inner_released_outer_rolled_back":
                async with db.begin_nested():
                    await rename("D", "T4")
            else:
                await rename("D", "T4")               # 다시 쓴 A 가 D 로 바뀐다 — 짝 A → D 를 지금으로 찍는다
            inside = (await _ledger(db, slug))["A"]
            if how != "released":
                raise RuntimeError("되감기")
    except RuntimeError:
        pass
    await db.commit()
    got = await _ledger(db, slug)
    if how == "released":
        assert got["A"][0] == "D" and got["A"][1] > inside[1], ("풀린 저장점의 찍음을 굳힐 때 다시 찍지 않았다", inside, got)
    else:
        assert got == settled, ("되감긴 저장점의 찍음이 굳은 짝을 다시 찍었다", settled, got)


async def test_rule5_a_key_matched_inside_a_rolled_back_savepoint_is_not_an_earlier_cover(db, slug):
    """받기가 굳은 트랜잭션마다 그 트랜잭션이 맞춘 key 를 적어 두고, 뒤 트랜잭션이 그 key 의 옛 행을 ② 로만 남기면 그 굳은 때를 짝의 처음
    받은 때로 찍는다(사용자 결정 12-13 D-1). 저장점(begin_nested) 안에서 맞춘 key 는 그 저장점이 되감기면 그 트랜잭션이 맞춘 것이 아니다 —
    적어 두면 덮지 않은 행을 앞선 트랜잭션이 덮은 것으로 읽어 짝의 처음 받은 때를 그 굳은 때로 앞당긴다(찍은 짝의 r4 와 같은 꼴)."""
    from app.runner import sp_core
    await _rows(db, slug, {"key": "A"})
    sp_core._new_receive(db)                          # 받기 한 번을 연다(앞의 넣기는 그 받기 밖이다)
    try:
        async with db.begin_nested():
            await sp_core.save_rows(db, slug, [{"key": "A", "label": "다시 쓴 A", "status": "active", "updated_at": "T2"}])
            raise RuntimeError("되감기")
    except RuntimeError:
        pass
    await db.commit()                                 # 이 트랜잭션은 A 를 맞추지 않았다(되감음)
    mid = (await db.execute(select(func.clock_timestamp()))).scalar_one()
    await sp_core.save_rows(db, slug, [{"key": "B", "status": "active", "updated_at": "T3", "renamed_from": "A",
                                        "previous_keys": ["A"]}], got={"A": []})
    await db.commit()
    at = (await _ledger(db, slug))["A"][1]
    assert at > mid, ("되감긴 저장점에서 맞춘 key 를 앞선 트랜잭션의 덮음으로 읽었다", mid, at)


async def test_rule5_a_key_matched_by_another_type_is_not_an_earlier_cover(db, slug):
    """받기의 굳은 기록은 (타입, key) 로 가른다 — 다른 타입이 같은 글자의 key 를 맞춘 기록은 이 타입의 ② 로만 남긴 옛 행의 판정에 들지 않아 짝은
    지금(이 트랜잭션)으로 찍힌다(사용자 결정 12-13 D-1 · 적대 검토 rvpy11 의 변이 d1_any_type 을 잡는다)."""
    from app.runner import sp_core
    await _rows(db, slug, {"key": "A"})
    sp_core._new_receive(db)
    await sp_core.save_rows(db, f"{slug}_b", [{"key": "A", "label": "남의 타입", "status": "active", "updated_at": "T2"}])
    await db.commit()
    assert sp_core._settled_at(db, f"{slug}_b", "A") is not None
    mid = (await db.execute(select(func.clock_timestamp()))).scalar_one()
    await sp_core.save_rows(db, slug, [{"key": "B", "status": "active", "updated_at": "T3", "renamed_from": "A",
                                        "previous_keys": ["A"]}], got={"A": []})
    await db.commit()
    at = (await _ledger(db, slug))["A"][1]
    assert at > mid, ("다른 타입이 맞춘 같은 글자 key 를 이 타입의 앞선 덮음으로 읽었다", at, mid)


async def test_a_hub_row_records_when_it_started_to_hold_its_key(db, slug):
    """거울 허브 행의 `keyed_at` 은 그 행이 그 key 를 가리기 시작한 때다(산 것 · 그만 쓰지 않은 것 · 합쳐진 것 — 층 2 `_reused_live` 와 같은
    뜻) — 새로 들어올 때 · 가리지 않던 처지(안 보임 · 지움 · 그만 씀)에서 돌아올 때 · 이름 바뀜으로 옮겨 올 때 찍고, 그대로 가리는 동안은 둔다.
    층 2 자동 잇기가 「다시 쓴 옛 이름이 나타나기 전에 이은 기계 선」 을 가른다(사용자 결정 12-09 D4 테두리)."""
    async def at(key):
        return (await _objects(db, slug))[key].keyed_at

    await _rows(db, slug, {"key": "A"})
    first = await at("A")
    assert first is not None
    await _rows(db, slug, {"key": "A", "label": "고침", "updated_at": "T2"})
    assert await at("A") == first, "그대로 가리는 동안 다시 찍었다"
    await _rows(db, slug, {"key": "A", "hidden": True, "deleted": True, "updated_at": "T3"})
    assert await at("A") == first
    await _rows(db, slug, {"key": "A", "label": "돌아옴", "updated_at": "T4"})
    back = await at("A")
    assert back > first, "안 보이다 돌아왔는데 찍지 않았다"
    await _rows(db, slug, {"key": "A", "status": "deprecated", "updated_at": "T5"})
    assert await at("A") == back
    await _rows(db, slug, {"key": "A", "status": "active", "updated_at": "T6"})
    active = await at("A")
    assert active > back, "그만 쓰다 다시 쓰는데 찍지 않았다"
    await _rows(db, slug, {"key": "A", "deleted": True, "merged_into": "Z", "updated_at": "T7"})
    assert await at("A") == active, "산 것이 합쳐졌다 — 그대로 가린다"
    await _rows(db, slug, {"key": "B", "renamed_from": "A", "previous_keys": ["A"], "updated_at": "T8"})
    assert await at("B") > active, "이름 바뀜으로 옮겨 온 행이 새 key 를 얻은 때를 안 찍었다"
    await _rows(db, slug, {"key": "C", "deleted": True, "merged_into": "Z", "updated_at": "T9"},
                {"key": "D", "deleted": True, "updated_at": "T9"}, {"key": "E", "status": "deprecated", "updated_at": "T9"})
    assert await at("C") is not None, "합쳐진 채로 처음 온 행도 그 key 를 가린다"
    assert await at("D") is None and await at("E") is None, "그냥 지워졌거나 그만 쓴 채로 온 행은 가리지 않는다"


@pytest.mark.parametrize("order", ["a_first", "b_first"])
async def test_rule5_a_swap_of_two_names_in_one_pull_is_a_shape_the_envelope_cannot_tell(db, slug, order):
    """남는 꼴(사용자 결정 12-05 D1 — 키트에 바뀌지 않는 객체 식별자를 청한다) — 두 과제가 이름을 맞바꾼다(1: A → T → B · 2: B → A)를 한 번에
    받으면 서로가 서로의 옛 식별자를 단다. 봉투로는 어느 행이 어느 객체인지 못 가른다 — 온 차례대로 맞추고, 짝 하나를 잃는다(옛 key 하나에
    한 줄이라 A → B 와 B → A 가운데 나중에 맞춘 쪽이 남는다 — 어느 것을 잃는지는 온 차례에 달린다). 이 시험은 지금 동작을 못박는다 — 바뀌면
    키트 알림 글 §5-2 를 함께 고친다."""
    await _rows(db, slug, {"key": "A", "label": "원래 A"}, {"key": "B", "label": "원래 B"})
    row_b = {"key": "B", "label": "원래 A", "renamed_from": "T", "previous_keys": ["A", "T"], "updated_at": "T3"}
    row_a = {"key": "A", "label": "원래 B", "renamed_from": "B", "previous_keys": ["B"], "updated_at": "T2"}
    await _rows(db, slug, *([row_a, row_b] if order == "a_first" else [row_b, row_a]))
    want = {"A": "B", "T": "B"} if order == "a_first" else {"B": "A", "T": "B"}
    assert _to_keys(await _ledger(db, slug)) == want, _to_keys(await _ledger(db, slug))
    assert sorted(await _objects(db, slug)) == ["A", "B"]


async def test_rule5_a_reuse_renamed_onto_the_first_new_name_is_not_recounted(db, slug):
    """남는 꼴(D1) — A → B 뒤 원래 것(B)이 지워지고, A 를 다시 쓴 객체가 B 로 바뀐다. 짝은 A → B 그대로 · 처음 받은 때도 그대로다 — 같은 짝을
    다시 받은 것과 봉투로 못 가른다(재사용 기간의 판은 B 로 안 간다). 지금 동작을 못박는다."""
    await _rows(db, slug, {"key": "A"})
    await _rows(db, slug, {"key": "B", "renamed_from": "A", "previous_keys": ["A"], "updated_at": "T2"})
    await _rows(db, slug, {"key": "B", "deleted": True, "updated_at": "T3"})
    await _rows(db, slug, {"key": "A", "label": "다시 쓴 A", "updated_at": "T4"})
    before = await _ledger(db, slug)
    await _rows(db, slug, {"key": "B", "label": "재사용이 B 로", "renamed_from": "A", "previous_keys": ["A"], "updated_at": "T5"})
    assert await _ledger(db, slug) == before


async def test_rule5_a_rename_moves_hub_edge_ends_but_not_ours(db, slug):
    """허브 선의 끝은 받는 쪽이 옮긴다. **우리 선**(개정 · 리포트)은 층 1 이 건드리지 않는다 — 층 2 가 옮긴다."""
    hub = _Hub(slug, pages=[_page([_row("P-1")])],
               relations=[{"items": [{"src": "P-1", "relation": "belongs_to", "dst": "PRJ-1",
                                      "dst_type": f"{slug}_b"}], "as_of": "T1", "next": None}])
    await _sync(db, hub, slug)
    db.add(OntoRelation(relation="ours", src_type="dev_revision", src_key=f"{slug}-rev", dst_type=slug,
                        dst_key="P-1", source=SOURCE_SELF))
    await db.commit()
    await _sync(db, _Hub(slug, pages=[_page([_row("P-1X", renamed_from="P-1")], as_of="T2")], relations_on=True),
                slug)
    await db.commit()
    hub_edges = [e for e in await _edges(db, slug) if not e.deleted]
    assert [(e.src_key, e.dst_key) for e in hub_edges] == [("P-1X", "PRJ-1")], "허브 선의 출발 끝을 옮기지 않았다"
    ours = (await db.execute(select(OntoRelation).where(OntoRelation.source == SOURCE_SELF,
                                                        OntoRelation.dst_type == slug)
                             .execution_options(populate_existing=True))).scalars().all()
    assert [e.dst_key for e in ours] == ["P-1"], "층 1 이 우리 선을 건드렸다"
    await db.execute(delete(OntoRelation).where(OntoRelation.src_type == "dev_revision",
                                                OntoRelation.dst_type == slug))
    await db.commit()


# ── 규칙 5 — 옛 key 를 다른 것이 다시 쓴다: 남기는 세 조건(사용자 결정 12-05) ──────────
#
# 허브에서 A 가 B 로 바뀐 뒤 **다른 객체가 A 를 다시 쓸 수 있다.** B 는 옛 식별자(A)를 행마다 늘 달고 오므로 「옛 key 행 = 이 객체의 옛 모습」
# 으로만 읽으면 다시 쓴 A 의 행을 B 가 가져가거나 지운다. 셋 가운데 하나면 옛 key 행을 **다른 객체로 보고 그대로 둔다** — ① 새 key 행을
# 이미 가졌다 ② 그 옛 key 행을 이번 받기에서 받았다 ③ 그 행의 허브 시각이 들어온 행보다 뒤다. 셋 다 아니면 예전대로 새 key 로 옮긴다.
# ② 로만 남긴 행(① 이 아닌 때)은 대개 원래 객체의 행을 앞 쪽의 다시 쓴 객체가 덮은 것이라 원래 객체의 허브 선이 거기 매달려 있다 — 그
# 받기는 선을 처음부터 받는다(사용자 결정 12-05 「② 로만 남기면 선을 처음부터」 — 허브는 key 만 바뀐 객체의 선을 증분으로 다시 보내지 않는다).
# 봉투에 바뀌지 않는 표지가 없어 이 셋으로도 못 가르는 꼴이 남는다 — `docs/requests/sp-kit-rule5-key-reuse-1204.md`.


def _to(slug, dst):
    return {"src": "S-1", "relation": "belongs_to", "dst": dst, "dst_type": slug}


def _rel_asks(hub):
    return [a for a in hub.asked if a["path"].endswith("/relations")]


def _again(got):
    return any("선을 처음부터 다시 받습니다" in n for n in got["notes"])


def _in(slug, src, dst):
    """같은 타입 안의 선(src → dst — 도착 타입이 이 타입)."""
    return {"src": src, "relation": "belongs_to", "dst": dst, "dst_type": slug}


class _EdgesBySince(_Hub):
    """선 흐름을 since 로 가르는 가짜 허브 — since 가 없으면(처음부터 받기) `full` 전부를, 있으면 `inc`(그 뒤 바뀐 선)만 낸다. 허브는 key 만 바뀐
    객체의 선을 증분으로 다시 보내지 않는다(키트 알림 글 §3) — 선을 처음부터 받았는지가 결과를 가르는 시험에 쓴다."""

    def __init__(self, slug, *, full=(), inc=(), **kw):
        super().__init__(slug, relations_on=True, **kw)
        self.full, self.inc = list(full), list(inc)

    def handler(self, request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/relations"):
            self.asked.append({"path": request.url.path, "params": dict(request.url.params)})
            items = self.inc if request.url.params.get("since") else self.full
            return httpx.Response(200, json={"items": items, "as_of": "T9", "next": None})
        return super().handler(request)

def _edge(slug, src, dst):
    return {"src": src, "relation": "belongs_to", "dst": dst, "dst_type": f"{slug}_b"}


def _rels(*items, as_of="T1"):
    return [{"items": list(items), "as_of": as_of, "next": None}]


async def _live(db, slug):
    return sorted((e.src_key, e.dst_key) for e in await _edges(db, slug) if not e.deleted)


async def _pairs(db, slug):
    return dict((await db.execute(select(OntoPreviousKey.old_key, OntoPreviousKey.key).where(
        OntoPreviousKey.type_slug == slug))).all())


class _LosesCursor(_Hub):
    """쪽 목록에서 "lost" 차례가 오면 그 쪽 요청을 한 번 「커서를 못 읽는다」(404 · CORE-0002)로 거절한다 — 받는 쪽은 처음 쪽부터 다시 받는다."""

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if not path.endswith(("/core", "/relations")) and self.pages[:1] == ["lost"]:
            self.pages.pop(0)
            self.asked.append({"path": path, "params": dict(request.url.params)})
            return httpx.Response(404, json={"error": {"code": "APP-CORE-0002", "message": "커서를 못 읽는다"}})
        return super().handler(request)


async def test_rule5_a_reused_old_key_is_left_alone_when_the_new_key_is_already_held(db, slug):
    """남기는 조건 ① — 새 key 행을 이미 가졌으면 옛 key 행은 **다른 객체**다. A → B 를 받아 옮긴 뒤 허브에서 다른 것이 A 를 다시 쓰고, B 가
    고쳐져 옛 식별자(A)를 단 채 다시 온다. 예전엔 「같은 것의 두 번째 줄」 이라며 다시 쓴 A 의 행을 지우고 그 선의 끝(출발 · 도착)을 B 로
    옮겼다. 옛 → 새 짝은 남긴 때에도 그대로 적는다(층 2 가 그 짝과 받은 때로 가른다)."""
    await _sync(db, _Hub(slug, pages=[_page([_row("A", label="원래 A")])], relations=_rels(_edge(slug, "A", "PRJ-1"))), slug)
    await _sync(db, _Hub(slug, pages=[_page([_row("B", label="원래 A", renamed_from="A", previous_keys=["A"])], as_of="T2")],
                         relations_on=True), slug)
    to_a = {"src": "S-1", "relation": "belongs_to", "dst": "A", "dst_type": slug}
    await _sync(db, _Hub(slug, pages=[_page([_row("A", label="다시 쓴 A")], as_of="T3")],
                         relations=_rels(_edge(slug, "A", "PRJ-2"), to_a, as_of="T3")), slug)
    await db.commit()
    assert sorted(await _objects(db, slug)) == ["A", "B"]
    assert await _live(db, slug) == [("A", "PRJ-2"), ("B", "PRJ-1"), ("S-1", "A")]
    hub = _Hub(slug, pages=[_page([_row("B", label="고친 B", renamed_from="A", previous_keys=["A"])], as_of="T4")],
               relations_on=True)
    got = await _sync(db, hub, slug)
    await db.commit()
    objs = await _objects(db, slug)
    assert sorted(objs) == ["A", "B"], f"다시 쓴 A 의 행이 사라졌다 — {sorted(objs)}"
    assert _rel_asks(hub)[0]["params"].get("since") and not _again(got), "① 로 남겼는데 선을 처음부터 받았다(그 선은 이미 맞다)"
    assert (objs["A"].label, objs["A"].deleted, objs["B"].label) == ("다시 쓴 A", False, "고친 B")
    assert await _live(db, slug) == [("A", "PRJ-2"), ("B", "PRJ-1"), ("S-1", "A")], "다시 쓴 A 의 선 끝을 B 로 옮겼다"
    assert await _pairs(db, slug) == {"A": "B"}
    counts = got["types"][slug]
    assert (counts["renamed"], counts["rekey_kept"]) == (0, 1), counts


async def test_rule5_a_reused_old_key_received_in_an_earlier_page_of_this_pull_is_left_alone(db, slug):
    """남기는 조건 ② — 옛 key 행을 **이번 받기에서 받았으면** 그것이 지금 그 key 의 주인이다. 오래 안 받은 받는 쪽(가진 것은 원래 A)에 다시 쓴
    A 가 앞 쪽, 원래 A 였던 B 가 뒤 쪽에 온다. 앞 쪽이 가진 A 행을 다시 쓴 A 로 덮었으니, 뒤 쪽의 B 가 그 행을 가져가면 다시 쓴 A 가
    사라진다. B 의 허브 시각이 더 뒤라 조건 ③ 은 서지 않는 꼴이다.
    ★남긴 A 행에는 원래 A 의 허브 선(A→PRJ-1 · S-1→A)이 매달려 있고, 허브는 key 만 바뀐 원래 객체의 선을 증분으로 다시 보내지 않는다 — 그
    받기는 선을 처음부터 받아(사용자 결정 12-05 「② 로만 남기면 선을 처음부터」) 허브가 지금 말하는 선으로 맞추고 알림 한 줄을 적는다. 예전
    (선을 증분으로)엔 원래 A 의 선이 다시 쓴 A 에 남고 B 에는 선이 없었다 — 처음부터 받기까지."""
    await _sync(db, _Hub(slug, pages=[_page([_row("A", label="원래 A"), _row("S-1")])],
                         relations=_rels(_edge(slug, "A", "PRJ-1"), _to(slug, "A"))), slug)
    await db.commit()
    hub = _Hub(slug, pages=[
        _page([_row("A", label="다시 쓴 A", updated_at="2026-12-01T00:00:00.000000Z")], as_of=None, next_="c2"),
        _page([_row("B", label="원래 A 였던 것", renamed_from="A", previous_keys=["A"],
                    updated_at="2026-12-02T00:00:00.000000Z")], as_of="T2")],
        relations=_rels(_edge(slug, "B", "PRJ-1"), _edge(slug, "A", "PRJ-2"), _to(slug, "B"), as_of="T2"))
    got = await _sync(db, hub, slug)
    await db.commit()
    objs = await _objects(db, slug)
    assert sorted(objs) == ["A", "B", "S-1"], f"앞 쪽에서 받은 다시 쓴 A 를 뒤 쪽의 B 가 가져갔다 — {sorted(objs)}"
    assert (objs["A"].label, objs["B"].label) == ("다시 쓴 A", "원래 A 였던 것")
    counts = got["types"][slug]
    assert (counts["renamed"], counts["rekey_kept"], counts["revived"]) == (0, 1, 0), counts
    assert "since" not in _rel_asks(hub)[0]["params"] and _again(got), ("② 로 남겼는데 선을 증분으로 물었다", got["notes"])
    assert await _live(db, slug) == [("A", "PRJ-2"), ("B", "PRJ-1"), ("S-1", "B")], "원래 A 의 선이 다시 쓴 A 에 남았다"
    from app.runner.sp_core import _new_counts
    assert set(counts) == set(_new_counts()), ("선을 다시 받는 까닭은 알림 줄로만 — 새 셈 칸이 생겼다", sorted(set(counts) - set(_new_counts())))


async def test_rule5_a_rename_in_a_later_page_still_moves_the_held_row_when_its_old_key_was_not_received(db, slug):
    """조건 ② 는 **그 옛 key** 를 이번 받기에서 받았을 때만 선다 — 앞 쪽에서 다른 것(X)만 받았으면 뒤 쪽의 B(옛 식별자 A)는 가진 A 행을
    예전대로 옮긴다(보통 이름 바뀜이 여러 쪽에 걸친 받기의 뒤 쪽에 온 꼴)."""
    await _sync(db, _Hub(slug, pages=[_page([_row("A", label="원래 A"), _row("X")])],
                         relations=_rels(_edge(slug, "A", "PRJ-1"))), slug)
    await db.commit()
    first = (await _objects(db, slug))["A"].id
    hub = _Hub(slug, pages=[
        _page([_row("X", label="고친 X", updated_at="2026-12-01T00:00:00.000000Z")], as_of=None, next_="c2"),
        _page([_row("B", label="바뀐 이름", renamed_from="A", previous_keys=["A"],
                    updated_at="2026-12-02T00:00:00.000000Z")], as_of="T2")], relations_on=True)
    got = await _sync(db, hub, slug)
    await db.commit()
    objs = await _objects(db, slug)
    assert sorted(objs) == ["B", "X"] and objs["B"].id == first, f"앞 쪽에서 받지 않은 옛 key 의 행을 남겼다 — {sorted(objs)}"
    assert await _live(db, slug) == [("B", "PRJ-1")]
    counts = got["types"][slug]
    assert counts["renamed"] == 1 and not counts.get("rekey_kept"), counts


async def test_rule5_a_reused_old_key_earlier_in_the_same_page_keeps_the_held_row_and_refetches_the_edges(db, slug):
    """같은 쪽에 [다시 쓴 A, B(옛 식별자 A)] 가 함께 오면 — 행마다 옮기기 → 적용이라 다시 쓴 A 가 먼저 가진 A 행에 맞춰지고 「이번 받기에서
    받았다」(조건 ②)에 든다. 뒤 행 B 는 그 A 행을 다른 객체로 남기고 새 행으로 들어가며, 그 받기는 선을 처음부터 받아 원래 A 의 선(A→PRJ-1)을
    허브가 지금 말하는 B→PRJ-1 로 맞춘다(㉢).
    ★이 기대는 사용자 결정 12-12 Q5 「같은 쪽의 앞 행도 「이번 받기에서 받았다」(②)에 넣고, 쪽 안의 차례는 _rename_order(D1) 그대로 둔다(StepForge
    와 같은 차례 · 같은 쪽 둘째 꼴의 선은 ㉢ 가 맞춘다)」 를 따른다. 예전(쪽 하나의 옮기기를 적용보다 먼저)엔 가진 A 행을 B 로 옮기고 다시 쓴
    A 를 새로 넣었다(행 id 가 B 를 따라감 · 옮김 1 · 선은 증분) — 이제 가진 A 행(행 id · keyed_at)은 다시 쓴 A 가 이어받고 B 가 새 행이다."""
    await _sync(db, _Hub(slug, pages=[_page([_row("A", label="원래 A")])], relations=_rels(_edge(slug, "A", "PRJ-1"))), slug)
    await db.commit()
    first = (await _objects(db, slug))["A"].id
    hub = _EdgesBySince(slug, full=[_edge(slug, "B", "PRJ-1")], pages=[_page([
        _row("A", label="다시 쓴 A", updated_at="2026-12-01T00:00:00.000000Z"),
        _row("B", label="원래 A 였던 것", renamed_from="A", previous_keys=["A"], updated_at="2026-12-02T00:00:00.000000Z"),
    ], as_of="T2")])
    got = await _sync(db, hub, slug)
    await db.commit()
    objs = await _objects(db, slug)
    assert sorted(objs) == ["A", "B"] and objs["A"].id == first and objs["B"].id != first, sorted(objs)
    assert (objs["A"].label, objs["B"].label) == ("다시 쓴 A", "원래 A 였던 것")
    counts = got["types"][slug]
    assert (counts["renamed"], counts["rekey_kept"]) == (0, 1) and _again(got), (counts, got["notes"])
    assert "since" not in _rel_asks(hub)[0]["params"], "② 로 남겼는데 선을 증분으로 물었다"
    assert await _live(db, slug) == [("B", "PRJ-1")], "원래 A 의 선은 B 를 따라간다"


def _alive(objs):
    return {k: o.label for k, o in objs.items() if not o.deleted}


async def test_rule5_a_swap_through_a_temporary_key_in_one_page_follows_each_object(db, slug):
    """StepForge 반례 SF-1a(12-12) — X = P-A(→ V-1 · Q-1 → X) · Y = P-B(→ V-2 · Q-2 → Y). X: A → T 를 받은 뒤 한 창에 Y: B → A · X: T → B
    가 일어나 한 쪽에 [Y, X] 로 온다(서로를 가리키는 고리라 `_rename_order` 는 온 차례 그대로). 행마다 옮기기 → 적용이라 Y 가 B 행을 A 로 옮겨
    먼저 맞춰지고 「이번 받기에서 받았다」 에 들어, X 의 옛 식별자 A 는 Y 의 것으로 남고(조건 ②) X 는 T 행을 B 로 옮긴다 — 행 P-A = Y · P-B = X ·
    유령 없음, 선도 각자를 따른다(② 로 남겼으니 선을 처음부터). 예전(쪽 하나의 옮기기를 적용보다 먼저 — 같은 쪽의 행은 ② 가 아님)엔 X 가 방금
    옮긴 Y 의 행을 B 로 끌어가 T 가 유령으로 남고 선 넷이 뒤바뀌었다(결과 ok · 다음 증분도 그대로 · 처음부터 받기만 고침 — 사용자 결정 12-12 Q5)."""
    first = [_edge(slug, "P-A", "V-1"), _in(slug, "Q-1", "P-A"), _edge(slug, "P-B", "V-2"), _in(slug, "Q-2", "P-B")]
    await _sync(db, _EdgesBySince(slug, full=first, pages=[_page([_row("P-A", label="X"), _row("P-B", label="Y"),
                                                                 _row("Q-1"), _row("Q-2")])]), slug)
    await db.commit()
    await _sync(db, _EdgesBySince(slug, pages=[_page([_row("P-T", label="X", renamed_from="P-A", previous_keys=["P-A"],
                                                          updated_at="2026-12-01T00:00:00.000000Z")], as_of="T2")]), slug)
    await db.commit()
    truth = [_edge(slug, "P-B", "V-1"), _in(slug, "Q-1", "P-B"), _edge(slug, "P-A", "V-2"), _in(slug, "Q-2", "P-A")]
    got = await _sync(db, _EdgesBySince(slug, full=truth, pages=[_page([
        _row("P-A", label="Y", renamed_from="P-B", previous_keys=["P-B"], updated_at="2026-12-02T00:00:00.000000Z"),
        _row("P-B", label="X", renamed_from="P-T", previous_keys=["P-A", "P-T"], updated_at="2026-12-03T00:00:00.000000Z"),
    ], as_of="T3")]), slug)
    await db.commit()
    assert _alive(await _objects(db, slug)) == {"P-A": "Y", "P-B": "X", "Q-1": "이름-Q-1", "Q-2": "이름-Q-2"}, got["types"][slug]
    assert await _live(db, slug) == sorted([("P-A", "V-2"), ("P-B", "V-1"), ("Q-1", "P-B"), ("Q-2", "P-A")]), "선이 객체를 안 따라갔다"


NEW_KEY_ROW = {"tomb": {"deleted": True}, "hidden": {"deleted": True, "hidden": True}, "deprecated": {"status": "deprecated"},
               "merged": {"deleted": True, "merged_into": "W"}, "alive_other": {}}


@pytest.mark.parametrize("b_state", [*sorted(NEW_KEY_ROW), "merged_hidden", "moved"])
async def test_rule5_the_first_condition_stands_on_any_row_at_the_new_key(db, slug, b_state):
    """조건 ①(새 key 행이 이미 있다)은 새 key 의 **아무 행**에 선다 — B 를 쓰던 객체 Z 가 그냥 지워졌거나(tomb) · 안 보이게 됐거나(hidden) ·
    그만 썼거나(deprecated) · 합쳐졌거나(merged · 숨긴 합쳐진 무덤 merged_hidden) · 다른 타입으로 옮겨진(moved) 낡은 행이어도, 산 B 가 따로
    있어도(alive_other) A 를 가진 객체 O 가 A → B 로 오면 O 의 옛 행 A 를 다른 객체로 남긴다(옮기지도 지우지도 않는다 · 그 선은 A 에 · 짝 A → B 는
    적는다 · B 의 행이 옛 식별자 A 를 지닌다). 낡은 행이면 남은 A 는 허브에 없는 산 유령이다 — 알려진 한계로 처음부터 받기가 고치고, O 가 무덤
    위에 앉는 것은 되살림이라 그 받기가 선을 처음부터 받는다(`test_sp_rule5_guards`). 사용자 결정 12-13 Z3-2 (가) 「① 은 다시 새 key 의 아무
    행(무덤 · 숨김 · 그만 씀 · 부재 행도)에 서고 …」 — 12-12 의 Z3(가리는 행에만)는 옛 key 를 다시 쓴 산 객체를 잃는 꼴(StepForge D-721)로
    되돌렸다."""
    from app.runner.sp_core import save_rows
    await save_rows(db, slug, [{"key": "B", "label": "Z", "status": "active", "updated_at": "2026-12-04T01:00:00Z"},
                               {"key": "A", "label": "O", "status": "active", "updated_at": "2026-12-04T01:00:00Z"},
                               {"key": "Q", "label": "끝", "status": "active", "updated_at": "2026-12-04T01:00:00Z"}])
    await sp_core_save_relations(db, slug, [{"src": "A", "relation": "r", "dst": "Q", "dst_type": slug,
                                             "updated_at": "2026-12-04T01:00:00Z"}])
    if b_state in ("merged_hidden", "moved"):
        await db.execute(update(OntoObject).where(OntoObject.type_slug == slug, OntoObject.key == "B").values(
            **({"deleted": True, "moved_to": f"{slug}_b"} if b_state == "moved"         # 규칙 17 이 옮겨 놓은 무덤 흉내
               else {"deleted": True, "hidden": True, "merged_into": "W"})))
    elif b_state != "alive_other":
        await save_rows(db, slug, [{"key": "B", "label": "Z", "status": "active", "updated_at": "2026-12-04T01:30:00Z",
                                    **NEW_KEY_ROW[b_state]}])
    done = await save_rows(db, slug, [{"key": "B", "label": "O", "status": "active", "updated_at": "2026-12-04T02:00:00Z",
                                       "renamed_from": "A", "previous_keys": ["A"]}], got={})
    await db.commit()
    objs = await _objects(db, slug)
    assert (done["renamed"], done["rekey_kept"]) == (0, 1), (b_state, done)
    assert objs["A"].label == "O" and not objs["A"].deleted, ("O 의 옛 행 A 를 옮겼다", sorted(objs))
    assert objs["B"].label == "O" and "A" in (objs["B"].previous_keys or []), objs["B"].previous_keys
    assert done["revived"] == (0 if b_state in ("deprecated", "alive_other") else 1), ("무덤 위에 앉는 것은 되살림이다", done)
    assert await _live(db, slug) == [("A", "Q")], "남긴 행의 선은 그 객체의 것이다"
    assert _to_keys(await _ledger(db, slug)) == {"A": "B"}


async def test_rule5_the_first_condition_also_stands_on_our_own_row_at_the_new_key(db, slug):
    """① 의 「새 key 행」 은 허브 행만이 아니다 — 우리 행(source self)이 B 에 있어도 서서 O 의 옛 행 A 를 남긴다(Z3 앞부터 그렇고 Z3 판도 우리
    행은 센 · 되돌린 판 그대로 — 사용자 결정 12-13 Z3-2 「새 key 의 아무 행」)."""
    from app.runner.sp_core import save_rows
    await _rows(db, slug, {"key": "A", "label": "O"})
    db.add(OntoObject(type_slug=slug, key="B", label="우리 B", source=SOURCE_SELF, properties={}))
    await db.commit()
    done = await save_rows(db, slug, [{"key": "B", "label": "O", "status": "active", "updated_at": "T2",
                                       "renamed_from": "A", "previous_keys": ["A"]}], got={})
    await db.commit()
    assert (done["renamed"], done["rekey_kept"]) == (0, 1) and "A" in await _objects(db, slug), done


STALE_B = {"tomb": {"deleted": True}, "hidden": {"deleted": True, "hidden": True}, "deprecated": {"status": "deprecated"}}


@pytest.mark.parametrize("why", ["no_old_row", "later_old_row", "same_page_taker"])
@pytest.mark.parametrize("b_state", sorted(STALE_B))
async def test_rule5_a_kept_rename_onto_a_stale_row_carries_the_old_key_so_the_takers_pair_stays(db, slug, b_state, why):
    """B 를 쓰던 Z 가 떠난(무덤 · 숨김 · 그만 씀) 뒤 O 가 A → B 로 오는데 O 의 옛 행을 옮기지 않는 꼴 셋 — 우리에 A 행이 없거나(no_old_row) · A 행의
    허브 시각이 더 뒤거나(③ later_old_row) · 같은 쪽 앞 줄이 A 를 다시 썼다(② same_page_taker). ① 이 B 의 낡은 행에 서 그 행이 O 의 옛 식별자
    A 를 지닌다 — 그 뒤 다른 것 W 가 A 를 가졌다가 A → E 로 바꾸고(짝 A → E) O 를 다시 받아도 짝은 A → E 그대로다(사용자 결정 12-05 D1 「거울
    행이 이미 지닌 옛 식별자는 장부를 안 건드림」). Z3 판은 그 행을 held 로 안 잡아 옛 식별자를 못 지녀 짝이 A → B 로 뒤집혔다(적대 검토 rvpy10
    F1 — Z3 되돌림으로 닫혔다 · 사용자 결정 12-13 Z3-2)."""
    from app.runner import sp_core
    await _rows(db, slug, {"key": "B", "label": "Z"})
    await _rows(db, slug, {"key": "B", "label": "Z", "updated_at": "T2", **STALE_B[b_state]})
    if why == "no_old_row":
        await _rows(db, slug, {"key": "B", "label": "O", "renamed_from": "A", "previous_keys": ["A"], "updated_at": "T3"})
    elif why == "later_old_row":
        await _rows(db, slug, {"key": "A", "label": "O"})
        await _rows(db, slug, {"key": "A", "label": "W", "updated_at": "T9"})          # W 가 A 를 다시 씀(허브 시각이 뒤)
        await _rows(db, slug, {"key": "B", "label": "O", "renamed_from": "A", "previous_keys": ["A"], "updated_at": "T3"})
    else:
        await _rows(db, slug, {"key": "A", "label": "O"})
        await sp_core._save_in_order(db, slug, [
            {"key": "A", "label": "W", "status": "active", "updated_at": "T3"},
            {"key": "B", "label": "O", "status": "active", "updated_at": "T4", "renamed_from": "A", "previous_keys": ["A"]}], {})
        await db.commit()
    assert "A" in ((await _objects(db, slug))["B"].previous_keys or []), "새 key 행이 O 의 옛 식별자를 못 지녔다"
    if why == "no_old_row":
        await _rows(db, slug, {"key": "A", "label": "W", "updated_at": "T4"})
    await _rows(db, slug, {"key": "E", "label": "W", "renamed_from": "A", "previous_keys": ["A"], "updated_at": "T10"})
    before = await _ledger(db, slug)
    await _rows(db, slug, {"key": "B", "label": "O 고침", "renamed_from": "A", "previous_keys": ["A"], "updated_at": "T11"})
    after = await _ledger(db, slug)
    assert _to_keys(after).get("A") == "E" and after == before, ("O 를 다시 받자 W 의 짝 A → E 가 뒤집혔다", _to_keys(after))


@pytest.mark.parametrize("b_state", sorted(STALE_B))
async def test_rule5_known_limit_a_rename_onto_a_stale_row_mixes_in_the_left_objects_history(db, slug, b_state):
    """알려진 한계 — Z 가 Y → B 로 바뀐 뒤 떠나고(무덤 · 숨김 · 그만 씀) 우리에 행이 없던 O 가 A → B 로 온다. ① 이 Z 의 낡은 행에 서 O 가 그 행
    위에 앉으므로 그 행의 옛 식별자에 Z 의 이력(Y)이 O 의 것(A)과 섞이고, 짝 Y → B(지운 Z 의 옛 이름이 O 로 풀림)도 남는다(Z3 앞부터 있던 꼴 —
    봉투로 못 가름). Z3 판은 그 행을 걷지 않는 이 꼴에서 Z 의 이력만 지녔다(적대 검토 rvpy10)."""
    await _rows(db, slug, {"key": "Y", "label": "Z"})
    await _rows(db, slug, {"key": "B", "label": "Z", "renamed_from": "Y", "previous_keys": ["Y"], "updated_at": "T2"})
    await _rows(db, slug, {"key": "B", "label": "Z", "renamed_from": "Y", "previous_keys": ["Y"], "updated_at": "T3", **STALE_B[b_state]})
    await _rows(db, slug, {"key": "B", "label": "O", "renamed_from": "A", "previous_keys": ["A"], "updated_at": "T4"})
    assert sorted((await _objects(db, slug))["B"].previous_keys or []) == ["A", "Y"]
    assert _to_keys(await _ledger(db, slug)) == {"Y": "B", "A": "B"}


@pytest.mark.parametrize("b_state", ["moved", "merged_hidden"])
async def test_a_moved_tomb_keeps_holding_its_key_and_a_hidden_merged_one_does_not(db, slug, b_state):
    """허브 행의 `keyed_at`(그 key 를 가리기 시작한 때) — 다른 타입으로 옮겨진 무덤(moved_to)은 그 key 가 간 곳을 가리키는 가리는 행이라 그 위에
    산 행이 다시 와도 「가리기 시작」 이 아니어서 다시 찍지 않고, 숨긴 합쳐진 무덤(hidden + merged_into)은 가리지 않는 행이라 그 위에 산 행이 오면
    다시 찍는다(`_holds` — 층 2 `_reused_live` 와 같은 뜻 · save_rows 의 `_masking`). 적대 검토 rvpy10 의 살아남은 변이 z3b(옮겨진 무덤 안 가림) ·
    z3c(숨긴 합쳐진 무덤 가림)를 잡는다 — 12-13 Z3 되돌림 뒤 `_holds` 는 `_masking` 만 쓴다."""
    await _rows(db, slug, {"key": "K"})
    first = (await _objects(db, slug))["K"].keyed_at
    await db.execute(update(OntoObject).where(OntoObject.type_slug == slug, OntoObject.key == "K").values(
        **({"deleted": True, "moved_to": f"{slug}_b"} if b_state == "moved" else {"deleted": True, "hidden": True, "merged_into": "Q"})))
    await db.commit()
    await _rows(db, slug, {"key": "K", "label": "다시 옴", "updated_at": "T2"})
    again = (await _objects(db, slug))["K"].keyed_at
    if b_state == "moved":
        assert again == first, ("옮겨진 무덤은 가리는 행인데 다시 찍었다", first, again)
    else:
        assert again > first, ("숨긴 합쳐진 무덤은 가리지 않는데 다시 찍지 않았다", first, again)


async def test_rule5_renames_onto_an_old_name_in_one_page_take_the_d1_order_whatever_order_they_arrive(db, slug):
    """한 쪽에 X → A(앞 줄)와 A → B(뒤 줄 — 그 뒤에 B 가 또 고쳐져 허브 시각이 더 뒤다)가 함께 오면 행마다 옮기기 → 적용이어도 쪽 안의 차례는
    `_rename_order`(사용자 결정 12-05 D1)다 — 허브에서 먼저 일어난 A → B 를 먼저 맞춰 원래 A 의 행이 B 로 가고, 그 뒤 X 의 행이 A 로 온다.
    온 차례대로 맞추면 X → A 가 원래 A 의 행을 「새 key 행이 이미 있다」(①)로 막아 X 가 유령으로 남고 원래 A 의 행이 X 의 것으로 덮였다(사용자
    결정 12-12 Q5 — 「쪽 안의 차례는 _rename_order(D1) 그대로 둔다」)."""
    await _sync(db, _EdgesBySince(slug, full=[_edge(slug, "A", "V-1"), _edge(slug, "X", "V-9")],
                                  pages=[_page([_row("A", label="원래 A"), _row("X", label="X")])]), slug)
    await db.commit()
    truth = [_edge(slug, "B", "V-1"), _edge(slug, "A", "V-9")]
    got = await _sync(db, _EdgesBySince(slug, full=truth, pages=[_page([
        _row("A", label="X 였던 것", renamed_from="X", previous_keys=["X"], updated_at="2026-12-02T00:00:00.000000Z"),
        _row("B", label="원래 A", renamed_from="A", previous_keys=["A"], updated_at="2026-12-03T00:00:00.000000Z"),
    ], as_of="T2")]), slug)
    await db.commit()
    assert _alive(await _objects(db, slug)) == {"A": "X 였던 것", "B": "원래 A"}, got["types"][slug]
    assert await _live(db, slug) == sorted([("A", "V-9"), ("B", "V-1")])
    ledger = await _ledger(db, slug)
    assert _to_keys(ledger) == {"A": "B", "X": "A"} and ledger["A"][1] < ledger["X"][1], ledger


async def _ga_base(db, slug):
    """(가) 꼴의 앞 받기 셋 — 원래 A(→ V-1 · S-1 → A) · A → B · 다시 쓴 A(Y · → V-2)."""
    await _sync(db, _EdgesBySince(slug, full=[_edge(slug, "A", "V-1"), _to(slug, "A")],
                                  pages=[_page([_row("A", label="원래 A"), _row("S-1")])]), slug)
    await db.commit()
    await _sync(db, _EdgesBySince(slug, pages=[_page([_row("B", label="원래 A", renamed_from="A", previous_keys=["A"],
                                                          updated_at="2026-12-01T00:00:00.000000Z")], as_of="T2")]), slug)
    await db.commit()
    await _sync(db, _EdgesBySince(slug, inc=[_edge(slug, "A", "V-2")], pages=[_page([
        _row("A", label="다시 쓴 A", updated_at="2026-12-02T00:00:00.000000Z")], as_of="T3")]), slug)
    await db.commit()


async def test_rule5_a_reused_key_edited_earlier_in_the_page_stays_when_the_original_moves_on(db, slug):
    """StepForge 반례 SF-1b(12-12) — (가) 꼴(키트 알림 글 §5-2)에 다시 쓴 객체가 같은 쪽 앞 줄로 다시 온다. A → B 와 다시 쓴 A(Y)를 받은 뒤 한
    창에 Y 고침 · 원래 것 B → C(옛 식별자 [A, B])가 일어나 한 쪽에 [Y, C] 로 온다. 행마다 옮기기 → 적용이라 Y 가 먼저 맞춰져 C 의 옛 식별자
    A 는 Y 의 것으로 남고(조건 ②) C 는 B 행을 옮겨 간다 — 행 A = Y · C = 원래 것, 유령 B 없음, 선도 각자를 따른다. 예전엔 C 가 Y 의 A 행을
    끌어가(같은 쪽의 행은 ② 가 아니었다) Y 의 행 · 선이 원래 것의 새 key 로 가고 B 가 유령으로 남았다(사용자 결정 12-12 Q5)."""
    await _ga_base(db, slug)
    truth = [_edge(slug, "A", "V-2"), _edge(slug, "C", "V-1"), _to(slug, "C")]
    await _sync(db, _EdgesBySince(slug, full=truth, pages=[_page([
        _row("A", label="고친 A", updated_at="2026-12-03T00:00:00.000000Z"),
        _row("C", label="원래 A", renamed_from="B", previous_keys=["A", "B"], updated_at="2026-12-04T00:00:00.000000Z"),
    ], as_of="T4")]), slug)
    await db.commit()
    assert _alive(await _objects(db, slug)) == {"A": "고친 A", "C": "원래 A", "S-1": "이름-S-1"}
    assert await _live(db, slug) == sorted([("A", "V-2"), ("C", "V-1"), ("S-1", "C")]), "선이 객체를 안 따라갔다"


@pytest.mark.parametrize("how", ["restore", "show"])
async def test_rule5_a_reused_key_back_earlier_in_the_page_stays_when_the_original_moves_on(db, slug, how):
    """StepForge 반례 SF-1c(12-12) — 다시 쓴 A(Y)가 지워졌거나(restore) 이 자격에 안 보이게 된(show) 것을 받은 뒤, 한 창에 Y 가 돌아오고 원래
    것이 B → C(옛 식별자 [A, B])로 가 한 쪽에 [Y, C] 로 온다. 행마다 옮기기 → 적용이라 Y 가 먼저 맞춰져(되살림) C 의 옛 식별자 A 는 Y 의 것으로
    남고 C 는 B 행을 옮겨 간다 — 유령 B 없음. 예전엔 C 가 Y 의 무덤 · 숨김 행을 끌어가 B 가 유령으로 남았다(선은 되살림으로 처음부터 받아
    맞았다 — 사용자 결정 12-12 Q5)."""
    await _ga_base(db, slug)
    gone = {"deleted": True} if how == "restore" else {"deleted": True, "hidden": True}
    await _sync(db, _EdgesBySince(slug, pages=[_page([_row("A", label="다시 쓴 A", updated_at="2026-12-03T00:00:00.000000Z",
                                                          **gone)], as_of="T4")]), slug)
    await db.commit()
    truth = [_edge(slug, "A", "V-2"), _edge(slug, "C", "V-1"), _to(slug, "C")]
    await _sync(db, _EdgesBySince(slug, full=truth, pages=[_page([
        _row("A", label="다시 쓴 A", updated_at="2026-12-04T00:00:00.000000Z"),
        _row("C", label="원래 A", renamed_from="B", previous_keys=["A", "B"], updated_at="2026-12-05T00:00:00.000000Z"),
    ], as_of="T5")]), slug)
    await db.commit()
    assert _alive(await _objects(db, slug)) == {"A": "다시 쓴 A", "C": "원래 A", "S-1": "이름-S-1"}
    assert await _live(db, slug) == sorted([("A", "V-2"), ("C", "V-1"), ("S-1", "C")])


@pytest.mark.parametrize("shape", ["split", "together"])
async def test_rule5_a_pull_that_stopped_and_runs_again_still_leaves_the_reused_key_alone(db, slug, shape):
    """받다가 멈춘 받기는 기준 시각을 옮기지 않아 다음 실행이 같은 `since` 로 처음 쪽부터 다시 받는다 — 다시 쓴 A 를 그 실행에서 **또 받으므로**
    조건 ② 가 다시 선다(split — 멈춘 실행과 같은 쪽 나눔). 다시 도는 실행에서 두 행이 한 쪽에 와도(together) 다시 쓴 A 가 같은 쪽의 앞 행이라
    ② 가 선다(행마다 옮기기 → 적용 — 사용자 결정 12-12 Q5 · 예전엔 together 에서 가진 A 행이 B 로 옮겨졌다) — 어느 쪽이든 두 객체가 다 남는다.
    선 — ② 로 남겼으니 그 받기는 선을 처음부터 받아 원래 A 의 선(A→PRJ-1)을 허브가 지금 말하는 B→PRJ-1 로 맞춘다."""
    from app.worker.plm_sync import _CommitBeforeCall
    again_a = _row("A", label="다시 쓴 A", updated_at="2026-12-01T00:00:00.000000Z")
    was_a = _row("B", label="원래 A 였던 것", renamed_from="A", previous_keys=["A"], updated_at="2026-12-02T00:00:00.000000Z")
    await _sync(db, _Hub(slug, pages=[_page([_row("A", label="원래 A")])], relations=_rels(_edge(slug, "A", "PRJ-1"))), slug)
    await db.commit()
    hub = _BreaksAt(slug, pages=[_page([again_a], as_of=None, next_="c2"), "boom"], relations_on=True)
    stopped = await sync_all(db, _CommitBeforeCall(_client(hub), db), types=[slug])
    await db.commit()
    db.expire_all()
    assert stopped["result"] == "failed" and (await _objects(db, slug))["A"].label == "다시 쓴 A", stopped
    pages = ([_page([again_a], as_of=None, next_="c2"), _page([was_a], as_of="T2")] if shape == "split"
             else [_page([again_a, was_a], as_of="T2")])
    hub2 = _Hub(slug, pages=pages, relations=_rels(_edge(slug, "B", "PRJ-1"), _edge(slug, "A", "PRJ-2"), as_of="T2"))
    got = await _sync(db, hub2, slug)
    await db.commit()
    asks = [a for a in hub2.asked if a["path"].endswith(slug)]
    assert asks[0]["params"].get("since") == "T1", "멈춘 받기가 기준 시각을 옮겼다"
    objs = await _objects(db, slug)
    assert sorted(objs) == ["A", "B"], f"다시 도는 받기에서 다시 쓴 A 가 사라졌다 — {sorted(objs)}"
    assert (objs["A"].label, objs["B"].label) == ("다시 쓴 A", "원래 A 였던 것")
    counts = got["types"][slug]
    assert (counts["renamed"], counts.get("rekey_kept", 0)) == (0, 1), counts
    since = _rel_asks(hub2)[0]["params"].get("since")
    assert since is None and _again(got), (since, got["notes"])
    assert await _live(db, slug) == [("A", "PRJ-2"), ("B", "PRJ-1")], "원래 A 의 선이 B 에 없다"


@pytest.mark.parametrize("how", ["lost", "reset"])
async def test_rule5_a_pull_that_restarts_forgets_what_it_received_before_the_restart(db, slug, how):
    """조건 ② 의 「이번 받기」 는 받기가 처음 쪽부터 다시 시작하면(커서를 못 읽는다 · reset) **다시 시작한 뒤부터**다. 다시 시작 앞에 받은 B 가
    그 사이 이름이 바뀌어 다시 시작한 흐름에 C(옛 식별자 B)로 오면, 가진 B 행은 이 객체의 옛 모습이다 — 옮긴다(남기면 같은 것이 둘이 된다)."""
    first_page = _page([_row("B", label="첫 이름")], as_of=None, next_="c2")
    again = _page([_row("C", label="바뀐 이름", renamed_from="B", previous_keys=["B"],
                        updated_at="2026-12-02T00:00:00.000000Z")], as_of="T2")
    hub = (_LosesCursor(slug, pages=[first_page, "lost", again]) if how == "lost"
           else _Hub(slug, pages=[first_page, {"reset": True, "reset_reason": "공개 범위가 바뀌었다"}, again]))
    got = await _sync(db, hub, slug)
    await db.commit()
    counts = got["types"][slug]
    assert got["result"] == "ok" and counts["restarted" if how == "lost" else "reset"] == 1, got
    objs = await _objects(db, slug)
    assert sorted(objs) == ["C"] and objs["C"].label == "바뀐 이름", f"다시 시작 앞에 받은 행을 남겼다 — {sorted(objs)}"
    assert counts["renamed"] == 1 and not counts.get("rekey_kept"), counts


@pytest.mark.parametrize("how", ["lost", "reset"])
async def test_rule5_a_pull_that_restarts_still_knows_what_it_received_after_the_restart(db, slug, how):
    """다시 시작한 **뒤에** 받은 것은 이번 받기에서 받은 것이다 — 다시 시작한 흐름의 앞 쪽에서 받은 다시 쓴 A 를 그 뒤 쪽의 B(옛 식별자 A)가
    가져가지 않는다(조건 ②). 다시 시작은 한 번만 잊는다 — 그 뒤로는 쪽마다 잊지 않는다."""
    await _sync(db, _Hub(slug, pages=[_page([_row("A", label="원래 A"), _row("X")])]), slug)
    await db.commit()
    first_page = _page([_row("X", label="고친 X")], as_of=None, next_="c2")
    again = [_page([_row("X", label="고친 X"), _row("A", label="다시 쓴 A", updated_at="2026-12-01T00:00:00.000000Z")],
                   as_of=None, next_="c3"),
             _page([_row("B", label="원래 A 였던 것", renamed_from="A", previous_keys=["A"],
                         updated_at="2026-12-02T00:00:00.000000Z")], as_of="T2")]
    hub = (_LosesCursor(slug, pages=[first_page, "lost", *again]) if how == "lost"
           else _Hub(slug, pages=[first_page, {"reset": True, "reset_reason": "공개 범위가 바뀌었다"}, *again]))
    got = await _sync(db, hub, slug)
    await db.commit()
    counts = got["types"][slug]
    assert got["result"] == "ok" and counts["restarted" if how == "lost" else "reset"] == 1, got
    objs = await _objects(db, slug)
    assert sorted(objs) == ["A", "B", "X"], f"다시 시작한 뒤 앞 쪽에서 받은 다시 쓴 A 를 뒤 쪽의 B 가 가져갔다 — {sorted(objs)}"
    assert (objs["A"].label, objs["B"].label) == ("다시 쓴 A", "원래 A 였던 것")
    assert (counts["renamed"], counts["rekey_kept"]) == (0, 1), counts


@pytest.mark.parametrize("held_at, came_at, kept", [
    ("2026-12-02T00:00:00.000000Z", "2026-12-01T00:00:00.000000Z", True),     # 가진 행이 더 뒤 — 다른 객체다
    ("2026-12-01T00:00:00.000000Z", "2026-12-02T00:00:00.000000Z", False),    # 보통 이름 바뀜 — 들어온 행이 더 뒤
    ("2026-12-01T00:00:00.000000Z", "2026-12-01T00:00:00.000000Z", False),    # 같은 때 — 뒤가 아니다
    ("2026-12-01T00:00:00Z", "2026-12-01T00:00:00+00:00", False),             # 같은 때의 다른 꼴(글자로는 Z 가 + 보다 뒤다)
    ("2026-12-01T00:00:00.500000Z", "2026-12-01T00:00:00Z", True),            # 소수 자리(글자로는 . 이 Z 보다 앞이다)
    ("2026-12-01T09:00:00+09:00", "2026-12-01T00:00:01Z", False),             # 시간대가 다른 꼴 — 시각으로는 들어온 행이 1 초 뒤
    (None, "2026-12-01T00:00:00Z", False),                                    # 가진 행에 시각이 없다 — 견주지 않는다
    ("2026-12-02T00:00:00Z", None, False),                                    # 들어온 행에 시각이 없다 — 견주지 않는다
    ("T2", "T1", True), ("T1", "T2", False), ("T1", "T1", False),             # 시각으로 안 읽히면 글자로 견준다(같으면 뒤가 아니다)
    ("2026-12-02T00:00:00", "2026-12-01T00:00:00Z", True),                    # 한쪽에만 시간대가 있어 시각으로 못 견준다 — 글자로
])
async def test_rule5_a_held_row_newer_than_the_renamed_row_is_another_object(db, slug, held_at, came_at, kept):
    """남기는 조건 ③ — 가진 옛 key 행의 허브 시각이 들어온 이름 바뀜 행보다 **뒤**면 그 행은 이 객체의 옛 모습일 수 없다(다른 객체가 그 key 를
    다시 썼다). 둘 다 시각으로 읽히면 시각으로(`Z` · `+00:00` · 소수 자리 차이를 견딘다), 아니면 글자로 견주고, 어느 쪽이 비었으면 견주지
    않는다(옮긴다)."""
    await _sync(db, _Hub(slug, pages=[_page([_row("A", label="가진 A", updated_at=held_at)])]), slug)
    await db.commit()
    got = await _sync(db, _Hub(slug, pages=[_page([_row("B", label="들어온 B", renamed_from="A", previous_keys=["A"],
                                                         updated_at=came_at)], as_of="T2")]), slug)
    await db.commit()
    objs = await _objects(db, slug)
    assert sorted(objs) == (["A", "B"] if kept else ["B"]), (held_at, came_at, sorted(objs))
    counts = got["types"][slug]
    assert (counts["renamed"], counts.get("rekey_kept", 0)) == ((0, 1) if kept else (1, 0)), counts


@pytest.mark.parametrize("gone", ["deleted", "hidden"])
async def test_rule5_a_gone_row_under_the_old_key_is_not_deleted_when_the_new_key_is_held(db, slug, gone):
    """다시 쓴 A 가 그 뒤 지워졌거나(deleted) 안 보이게 됐어도(hidden) 그 행은 다시 쓴 A 의 자취다 — B 가 옛 식별자(A)를 단 채 다시 와도
    지우지 않는다(조건 ①). 되살아난 것도 없다 — 선을 처음부터 다시 받지 않는다."""
    on = {"relations_on": True}
    await _sync(db, _Hub(slug, pages=[_page([_row("A", label="원래 A")])], **on), slug)
    await _sync(db, _Hub(slug, pages=[_page([_row("B", renamed_from="A", previous_keys=["A"])], as_of="T2")], **on), slug)
    await _sync(db, _Hub(slug, pages=[_page([_row("A", label="다시 쓴 A")], as_of="T3")], **on), slug)
    await _sync(db, _Hub(slug, pages=[_page([_row("A", label="다시 쓴 A", deleted=True, hidden=gone == "hidden")],
                                            as_of="T4")], **on), slug)
    await db.commit()
    hub = _Hub(slug, pages=[_page([_row("B", label="고친 B", renamed_from="A", previous_keys=["A"])], as_of="T5")], **on)
    got = await _sync(db, hub, slug)
    await db.commit()
    objs = await _objects(db, slug)
    assert sorted(objs) == ["A", "B"], f"다시 쓴 A 의 자취(비활성 행)를 지웠다 — {sorted(objs)}"
    assert (objs["A"].deleted, objs["A"].hidden, objs["B"].deleted) == (True, gone == "hidden", False)
    counts = got["types"][slug]
    assert (counts["renamed"], counts["rekey_kept"], counts["revived"]) == (0, 1, 0), counts
    rel_asks = [a for a in hub.asked if a["path"].endswith("/relations")]
    assert rel_asks and rel_asks[0]["params"].get("since"), "되살아난 것이 없는데 선을 처음부터 물었다"


@pytest.mark.parametrize("gone", ["deleted", "hidden"])
async def test_rule5_the_same_object_gone_then_back_under_a_new_key_is_moved_and_revived(db, slug, gone):
    """지워졌거나 안 보이던 것이 **이름이 바뀐 채** 다시 보이면(가진 것은 옛 key 의 비활성 행 · 새 key 행은 없다) 그 행을 새 key 로 옮긴다 —
    세 조건 어느 것도 서지 않는다. 되살아난 것이라 선을 처음부터 다시 받는다(규칙 8)."""
    await _sync(db, _Hub(slug, pages=[_page([_row("A")])], relations=_rels(_edge(slug, "A", "PRJ-1"))), slug)
    await _sync(db, _Hub(slug, pages=[_page([_row("A", deleted=True, hidden=gone == "hidden")], as_of="T2")],
                         relations_on=True), slug)
    await db.commit()
    first = (await _objects(db, slug))["A"].id
    hub = _Hub(slug, pages=[_page([_row("B", renamed_from="A", previous_keys=["A"],
                                        updated_at="2026-12-02T00:00:00.000000Z")], as_of="T3")],
               relations=_rels(_edge(slug, "B", "PRJ-1"), as_of="T3"))
    got = await _sync(db, hub, slug)
    await db.commit()
    objs = await _objects(db, slug)
    assert sorted(objs) == ["B"] and objs["B"].id == first and objs["B"].deleted is False, sorted(objs)
    counts = got["types"][slug]
    assert (counts["renamed"], counts["revived"]) == (1, 1) and not counts.get("rekey_kept"), counts
    rel_asks = [a for a in hub.asked if a["path"].endswith("/relations")]
    assert rel_asks and "since" not in rel_asks[0]["params"], "되살렸는데 선을 증분으로 물었다"
    assert await _live(db, slug) == [("B", "PRJ-1")]


@pytest.mark.parametrize("gone", ["deleted", "hidden"])
async def test_rule5_a_row_received_gone_earlier_in_this_pull_is_not_moved_or_revived(db, slug, gone):
    """이번 받기의 앞 쪽에서 **사라진 것으로 받은** 옛 key 행도 이번 받기에서 받은 것이다(조건 ②) — 뒤 쪽의 B(옛 식별자 A)가 그 비활성 행을
    가져가 되살리지 않는다(예전엔 옮겨져 `revived` 가 서고 선 전체를 다시 받았다). B 는 새 행으로 들어간다 — 사용자 결정 12-05 「② 에 이번
    받기에서 받은 key 를 산 행 · 지워진 표시 · hidden 모두 넣어, 다시 쓴 객체의 자취를 그 key 에 남긴다」.
    잠들었던 받는 쪽이면 그 A 행은 원래 객체의 행이었다(다시 쓴 A 의 무덤 · 안 보임이 그 행에 먼저 적용되고 그 선을 끊었다) — ② 로만 남겼으니
    그 받기는 되살림이 없어도 선을 처음부터 받아 B 의 선을 맞춘다(「② 로만 남기면 선을 처음부터」)."""
    await _sync(db, _Hub(slug, pages=[_page([_row("A", label="가진 A")])], relations=_rels(_edge(slug, "A", "PRJ-1"))), slug)
    await db.commit()
    hub = _Hub(slug, pages=[
        _page([_row("A", label="가진 A", deleted=True, hidden=gone == "hidden",
                    updated_at="2026-12-01T00:00:00.000000Z")], as_of=None, next_="c2"),
        _page([_row("B", label="들어온 B", renamed_from="A", previous_keys=["A"],
                    updated_at="2026-12-02T00:00:00.000000Z")], as_of="T2")],
        relations=_rels(_edge(slug, "B", "PRJ-1"), as_of="T2"))
    got = await _sync(db, hub, slug)
    await db.commit()
    objs = await _objects(db, slug)
    assert sorted(objs) == ["A", "B"], f"앞 쪽에서 사라진 것으로 받은 행을 뒤 쪽의 B 가 가져갔다 — {sorted(objs)}"
    assert (objs["A"].deleted, objs["B"].deleted, objs["B"].label) == (True, False, "들어온 B")
    counts = got["types"][slug]
    assert (counts["renamed"], counts["rekey_kept"], counts["revived"]) == (0, 1, 0), counts
    assert "since" not in _rel_asks(hub)[0]["params"] and _again(got), ("② 로 남겼는데 선을 증분으로 물었다", got["notes"])
    assert await _live(db, slug) == [("B", "PRJ-1")], "B 의 선을 처음부터 받아 맞추지 않았다"


async def test_rule5_with_two_old_keys_held_the_oldest_moves_and_the_other_is_left_not_deleted(db, slug):
    """옛 식별자 둘([A, B])의 행을 다 가졌으면 오래된 쪽(A)의 행이 C 로 옮겨지고, 그 뒤로는 새 key 행이 있으므로(조건 ①) B 행은 남는다 —
    예전엔 지웠다. 받는 쪽은 어느 행이 이 객체의 옛 모습인지 봉투만으로 가르지 못한다(다른 객체가 그 key 를 다시 썼을 수 있다). 지우지 않으면
    틀려도 되돌릴 수 있다 — 정말 같은 것의 두 번째 줄이면 처음부터 받기의 부재 대조가 치운다."""
    await _sync(db, _Hub(slug, pages=[_page([_row("A"), _row("B")])],
                         relations=_rels(_edge(slug, "A", "PRJ-1"), _edge(slug, "B", "PRJ-2"))), slug)
    await db.commit()
    first = (await _objects(db, slug))["A"].id
    got = await _sync(db, _Hub(slug, pages=[_page([_row("C", renamed_from="B", previous_keys=["A", "B"])], as_of="T2")],
                               relations_on=True), slug)
    await db.commit()
    objs = await _objects(db, slug)
    assert sorted(objs) == ["B", "C"] and objs["C"].id == first, f"옛 식별자 둘의 행을 다 가졌을 때 — {sorted(objs)}"
    assert await _live(db, slug) == [("B", "PRJ-2"), ("C", "PRJ-1")], "남긴 B 의 선 끝까지 C 로 옮겼다"
    counts = got["types"][slug]
    assert (counts["renamed"], counts["rekey_kept"]) == (1, 1), counts


async def test_rule5_with_two_old_keys_a_newer_row_under_the_oldest_is_left_and_the_next_one_moves(db, slug):
    """A → B 를 받은 뒤 다른 객체가 A 를 다시 썼고, 원래 것이 B → C 로 또 바뀌어 옛 식별자 둘([A, B])을 달고 온다. 가진 A 행이 그 이름
    바뀜보다 **뒤에** 고쳐진 것이면(조건 ③) 남기고, 그다음 옛 식별자 B 의 행을 C 로 옮긴다 — 옛 식별자마다 따로 본다."""
    await _sync(db, _Hub(slug, pages=[_page([_row("B", label="원래 것", updated_at="2026-12-01T00:00:00.000000Z"),
                                             _row("A", label="다시 쓴 A", updated_at="2026-12-03T00:00:00.000000Z")])],
                         relations=_rels(_edge(slug, "A", "PRJ-2"), _edge(slug, "B", "PRJ-1"))), slug)
    await db.commit()
    first = (await _objects(db, slug))["B"].id
    got = await _sync(db, _Hub(slug, pages=[_page([_row("C", label="원래 것", renamed_from="B", previous_keys=["A", "B"],
                                                         updated_at="2026-12-02T00:00:00.000000Z")], as_of="T2")],
                               relations_on=True), slug)
    await db.commit()
    objs = await _objects(db, slug)
    assert sorted(objs) == ["A", "C"] and objs["C"].id == first, f"다시 쓴 A 의 행이 C 로 옮겨졌다 — {sorted(objs)}"
    assert (objs["A"].label, objs["C"].label) == ("다시 쓴 A", "원래 것")
    assert await _live(db, slug) == [("A", "PRJ-2"), ("C", "PRJ-1")]
    counts = got["types"][slug]
    assert (counts["renamed"], counts["rekey_kept"]) == (1, 1), counts


async def test_rule5_edges_under_an_old_key_with_no_held_row_still_follow_the_rename(db, slug):
    """옛 key 의 객체 행은 없고 선만 그 key 를 끝으로 가진 꼴 — 남긴 행이 없으니 그 선은 이 객체의 것으로 본다. 예전대로 새 key 로 옮긴다."""
    to_a = {"src": "S-1", "relation": "belongs_to", "dst": "A", "dst_type": slug}
    await _sync(db, _Hub(slug, pages=[_page([_row("S-1")])], relations=_rels(_edge(slug, "A", "PRJ-1"), to_a)), slug)
    await db.commit()
    assert await _live(db, slug) == [("A", "PRJ-1"), ("S-1", "A")]
    got = await _sync(db, _Hub(slug, pages=[_page([_row("B", renamed_from="A", previous_keys=["A"])], as_of="T2")],
                               relations_on=True), slug)
    await db.commit()
    assert await _live(db, slug) == [("B", "PRJ-1"), ("S-1", "B")], "행 없는 옛 key 의 선 끝을 옮기지 않았다"
    counts = got["types"][slug]
    assert counts["renamed"] == 0 and not counts.get("rekey_kept"), counts


async def test_rule5_the_counts_say_how_many_rows_moved_and_how_many_were_left(db, slug):
    """받기 셈 — `renamed` 는 새 key 로 **옮긴** 행 수, `rekey_kept` 는 다른 객체로 보고 **남긴** 행 수다. 쪽 하나를 맞추는 `save_rows` 의
    답에도 같은 두 칸이 있다(이번 받기에서 받은 key 를 안 넘기고 부르면 조건 ① · ③ 만 본다)."""
    from app.runner.sp_core import save_rows
    await _sync(db, _Hub(slug, pages=[_page([_row("A"), _row("X")])]), slug)
    got = await _sync(db, _Hub(slug, pages=[_page([_row("B", renamed_from="A", previous_keys=["A"])], as_of="T2")]), slug)
    await db.commit()
    assert (got["types"][slug]["renamed"], got["types"][slug]["rekey_kept"]) == (1, 0)
    done = await save_rows(db, slug, [_row("B", renamed_from="X", previous_keys=["X"])])
    await db.commit()
    assert (done["renamed"], done["rekey_kept"]) == (0, 1) and sorted(await _objects(db, slug)) == ["B", "X"]
    assert done["edges_again"] is False, "이번 받기에서 받은 key 를 안 넘겼는데(② 를 안 본다) 선을 다시 받으라고 했다"



async def test_rule5_a_row_left_by_the_second_condition_still_refetches_the_edges_after_a_run_that_stopped(db, slug):
    """② 로만 남긴 뒤 받기가 멈춰도(쪽마다 커밋하는 받기 — plm_sync) 선 다시 받기가 빠지면 안 된다 — 되살림처럼 그 쪽을 맞출 때 모든 선
    흐름의 기준 시각을 비워 다음 실행이 선을 처음부터 받는다(사용자 결정 12-05 「② 로만 남기면 선을 처음부터」)."""
    from app.worker.plm_sync import _CommitBeforeCall
    await _sync(db, _Hub(slug, pages=[_page([_row("A", label="원래 A"), _row("X")])], relations=_rels(_edge(slug, "A", "PRJ-1"))),
                slug)
    await db.commit()
    assert (await db.get(OntoSyncState, slug)).relations_as_of == "T1"
    hub = _BreaksAt(slug, pages=[
        _page([_row("A", label="다시 쓴 A", updated_at="2026-12-01T00:00:00.000000Z")], as_of=None, next_="c2"),
        _page([_row("B", label="원래 A 였던 것", renamed_from="A", previous_keys=["A"],
                    updated_at="2026-12-02T00:00:00.000000Z")], as_of=None, next_="c3"),
        "boom"], relations_on=True)
    stopped = await sync_all(db, _CommitBeforeCall(_client(hub), db), types=[slug])
    await db.commit()
    assert stopped["result"] == "failed" and sorted(await _objects(db, slug)) == ["A", "B", "X"], stopped
    db.expire_all()
    assert (await db.get(OntoSyncState, slug)).relations_as_of is None, "② 로 남긴 행만 굳고 선의 기준 시각은 그대로다"
    again = _Hub(slug, pages=[_page([], as_of="T3")], relations=_rels(_edge(slug, "B", "PRJ-1"), as_of="T3"))
    await _sync(db, again, slug)
    await db.commit()
    assert "since" not in _rel_asks(again)[0]["params"], "멈춘 실행이 ② 로 남긴 행의 선을 다음 실행이 증분으로 물었다"
    assert await _live(db, slug) == [("B", "PRJ-1")]


@pytest.mark.parametrize("shape", ["held", "held_and_received", "newer"])
async def test_rule5_a_row_left_by_the_first_or_third_condition_does_not_refetch_the_edges(db, slug, shape):
    """선을 처음부터 받는 것은 ② 로만 남긴 때다(「① 이 서지 않은 때」) — ① 로 남긴 행(새 key 행을 이미 가졌다)은 그 선이 이미 그 객체의 것이고,
    같은 받기의 앞 쪽에서 그 옛 key 를 받았어도(held_and_received — ① 과 ② 가 함께 선다) 같다. ③ 으로만 남긴 행(앞선 받기에서 받은 더 뒤 시각의
    다른 객체)도 제 선을 가졌다. 그 받기는 선을 증분으로 받는다."""
    if shape.startswith("held"):
        await _sync(db, _Hub(slug, pages=[_page([_row("A")])], relations_on=True), slug)
        await _sync(db, _Hub(slug, pages=[_page([_row("B", renamed_from="A", previous_keys=["A"])], as_of="T2")], relations_on=True), slug)
        await _sync(db, _Hub(slug, pages=[_page([_row("A", label="다시 쓴 A")], as_of="T3")], relations_on=True), slug)
    else:
        await _sync(db, _Hub(slug, pages=[_page([_row("A", label="다시 쓴 A", updated_at="2026-12-03T00:00:00Z")])], relations_on=True),
                    slug)
    await db.commit()
    b_page = _page([_row("B", label="원래 것", renamed_from="A", previous_keys=["A"], updated_at="2026-12-02T00:00:00Z")],
                   as_of="T4")
    pages = ([_page([_row("A", label="고친 A", updated_at="2026-12-01T00:00:00Z")], as_of=None, next_="c2"), b_page]
             if shape == "held_and_received" else [b_page])
    hub = _Hub(slug, pages=pages, relations_on=True)
    got = await _sync(db, hub, slug)
    await db.commit()
    counts = got["types"][slug]
    assert counts["rekey_kept"] == 1 and sorted(await _objects(db, slug)) == ["A", "B"], counts
    assert _rel_asks(hub)[0]["params"].get("since") and not _again(got), ("② 가 아닌데 선을 처음부터 받았다", got["notes"])


# ── 규칙 6 — 칸은 통째로 · 모르는 칸도 담는다 · 같은 행 두 번 ──────────────

async def test_rule6_properties_are_stored_as_given_and_replaced_whole(db, slug):
    """모르는 칸을 버리면 허브가 칸을 늘린 날 깨진다. 합치면 허브에서 비운 칸이 남는다."""
    props = {"task_status": "진행", "project": "PRJ-1", "미래칸": [1, 2], "sra_on": True}
    await _sync(db, _Hub(slug, pages=[_page([_row("A", properties=props)])]), slug)
    await db.commit()
    assert (await _objects(db, slug))["A"].properties == props
    await _sync(db, _Hub(slug, pages=[_page([_row("A", properties={"project": "PRJ-1"})], as_of="T2")]), slug)
    await db.commit()
    assert (await _objects(db, slug))["A"].properties == {"project": "PRJ-1"}, "비운 칸이 남았다"


async def test_rule6_the_same_row_twice_in_one_page_is_harmless(db, slug):
    """Postgres 는 한 문장에서 같은 행을 두 번 못 고친다 — 접지 않으면 그 쪽의 멀쩡한 행까지 안 들어간다."""
    got = await _sync(db, _Hub(slug, pages=[_page([_row("A", label="먼저"), _row("A", label="나중")])]), slug)
    await db.commit()
    assert got["result"] == "ok"
    objs = await _objects(db, slug)
    assert len(objs) == 1 and objs["A"].label == "나중"


async def test_rule6_applies_to_edges_too(db, slug):
    edge = {"src": "A", "relation": "belongs_to", "dst": "PRJ-1", "dst_type": f"{slug}_b"}
    hub = _Hub(slug, pages=[_page([_row("A")])],
               relations=[{"items": [dict(edge, properties={"n": 1}), dict(edge, properties={"n": 2}),
                                     {"src": "A", "relation": "belongs_to", "dst": "PRJ-2", "dst_type": f"{slug}_b"}],
                           "as_of": "T1", "next": None}])
    got = await _sync(db, hub, slug)
    await db.commit()
    assert got["result"] == "ok", got
    edges = await _edges(db, slug)
    assert len(edges) == 2, f"선이 {len(edges)} 개 — 접기나 저장이 깨졌다"
    assert [e for e in edges if e.dst_key == "PRJ-1"][0].properties == {"n": 2}, "나중 것이 이겨야 한다"


# ── 규칙 7 — 부재 대조 · 안전장치 ──────────────────────────────────────────

async def test_rule7_a_full_pull_deactivates_what_did_not_come(db, slug):
    """`since` 없이 받으면 지워진 것은 **안 온다** — 정리하지 않으면 허브에서 지워진 것이 영원히 산다."""
    await _sync(db, _Hub(slug, pages=[_page([_row("A"), _row("B")])]), slug)
    await db.commit()
    got = await _sync(db, _Hub(slug, pages=[_page([_row("A")], as_of="T2")]), slug, full=True)
    await db.commit()
    objs = await _objects(db, slug)
    assert objs["A"].deleted is False and objs["B"].deleted is True
    assert got["types"][slug]["gone"] == 1 and got["result"] == "ok"


async def test_rule7_a_small_set_that_all_went_missing_is_held_back(db, slug):
    """★키트 11-27 — 가진 것이 **전부** 안 왔으면 건수와 상관없이 정리하지 않고 「확인 필요」 다(공개 측이 자기 원천에 쓰는 규칙과 같다).
    예전(10-21 판)에는 10건 이하면 정리해, 빈 응답 한 번에 작은 표가 전부 비활성이 됐다(선도 끊김). 사람이 확인한 뒤 강제 정리로만."""
    await _sync(db, _Hub(slug, pages=[_page([_row("A"), _row("B")])]), slug)
    await db.commit()
    got = await _sync(db, _Hub(slug, pages=[_page([], as_of="T2")]), slug, full=True)
    await db.commit()
    assert got["result"] == "needs_check" and got["types"][slug]["held_back"] == 2, got
    assert not any(o.deleted for o in (await _objects(db, slug)).values()), "전부 안 왔는데 정리했다"
    forced = await _sync(db, _Hub(slug, pages=[_page([], as_of="T3")]), slug, full=True, allow_shrink=True)
    await db.commit()
    assert forced["types"][slug]["gone"] == 2 and all(o.deleted for o in (await _objects(db, slug)).values())


async def test_rule7_a_small_set_with_some_missing_is_still_cleaned(db, slug):
    """전부가 아니면 10건 · 절반 안전장치 그대로 — 10건 이하에서 하나 빠진 것은 정리한다."""
    await _sync(db, _Hub(slug, pages=[_page([_row("A"), _row("B")])]), slug)
    await db.commit()
    got = await _sync(db, _Hub(slug, pages=[_page([_row("A")], as_of="T2")]), slug, full=True)
    await db.commit()
    objs = await _objects(db, slug)
    assert got["types"][slug]["gone"] == 1 and got["result"] == "ok" and objs["B"].deleted and not objs["A"].deleted


async def test_rule7_more_than_half_missing_is_held_back_and_needs_a_check(db, slug):
    """토큰의 부서 · 공개 범위가 바뀐 날 전부를 비활성으로 만들지 않는다 — 정리를 멈추고 「확인 필요」(규칙 7 · 16).
    사람이 확인한 뒤 「강제 정리」(allow_shrink)로만 적용한다."""
    rows = [_row(f"K{i:02d}") for i in range(12)]
    await _sync(db, _Hub(slug, pages=[_page(rows)]), slug)
    await db.commit()
    got = await _sync(db, _Hub(slug, pages=[_page(rows[:1], as_of="T2")]), slug, full=True)
    await db.commit()
    assert got["result"] == "needs_check" and got["types"][slug]["held_back"] == 11
    assert any("정리하지 않았습니다" in p for p in got["problems"]), got["problems"]
    assert sum(1 for o in (await _objects(db, slug)).values() if o.deleted) == 0, "멈췄어야 하는데 정리했다"
    forced = await _sync(db, _Hub(slug, pages=[_page(rows[:1], as_of="T3")]), slug, full=True, allow_shrink=True)
    await db.commit()
    assert forced["result"] == "ok" and forced["types"][slug]["gone"] == 11


async def test_rule7_an_incremental_pull_never_cleans(db, slug):
    """증분에서는 「안 온 것」 이 「안 바뀐 것」 이다 — 정리하면 멀쩡한 것이 사라진다."""
    await _sync(db, _Hub(slug, pages=[_page([_row("A"), _row("B")])]), slug)
    await db.commit()
    got = await _sync(db, _Hub(slug, pages=[_page([_row("A")], as_of="T2")]), slug)
    await db.commit()
    assert got["types"][slug]["gone"] == 0
    assert (await _objects(db, slug))["B"].deleted is False


# ── 규칙 8 — 되살림 ────────────────────────────────────────────────────────

async def test_rule8_a_deleted_row_comes_back_and_its_edges_are_pulled_again(db, slug):
    """되살아난 것의 선은 바뀐 것이 아니라 증분으로 다시 오지 않는다 — 선을 **처음부터** 다시 받는다."""
    await _sync(db, _Hub(slug, pages=[_page([_row("A", deleted=True)])], relations_on=True), slug)
    await db.commit()
    hub = _Hub(slug, pages=[_page([_row("A")], as_of="T2")], relations_on=True)
    got = await _sync(db, hub, slug)
    await db.commit()
    assert (await _objects(db, slug))["A"].deleted is False and got["types"][slug]["revived"] == 1
    rel_asks = [a for a in hub.asked if a["path"].endswith("/relations")]
    assert rel_asks and "since" not in rel_asks[0]["params"], "되살렸는데 선을 증분으로 물었다"
    assert any("되살아난" in n for n in got["notes"])


class _BreaksAt(_Hub):
    """쪽 목록에서 "boom" 차례가 오면 그 쪽 요청을 늘 500 으로 거절한다(앞 쪽은 받는다 — 받다가 멈추는 꼴)."""

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if not path.endswith(("/core", "/relations")) and self.pages[:1] == ["boom"]:
            self.asked.append({"path": path, "params": dict(request.url.params)})
            return httpx.Response(500, json={"error": {"code": "X-CORE-9", "message": "깨짐"}})
        return super().handler(request)


@pytest.mark.parametrize("ending", ["caller_commits", "caller_dies"])
async def test_rule8_a_revival_still_restarts_the_edges_after_a_run_that_stopped_midway(db, slug, ending):
    """되살아난 객체의 선은 처음부터 받는다 — 되살린 쪽을 받은 뒤 받기가 멈춰도(쪽마다 커밋하는 받기 — plm_sync) 되살린 행만 굳고 선 다시
    받기가 빠지면 안 된다. 선 흐름의 기준 시각을 되살린 때 비워 다음 실행이 처음부터 받는다(키트 §5.4-5). 키트 2026-12-19(규칙 8 「곧바로
    저장」) — 부르는 쪽이 멈춘 실행을 커밋하지 못해도(`caller_dies` — 받다 프로세스가 죽어 마지막 허브 요청 앞 굳힘 뒤를 잃음) 비운 것은 되살린
    쪽과 함께 이미 굳었다. 끝에 한 번에 비우는 구현은 그 꼴에서 비우기를 잃는다."""
    from app.worker.plm_sync import _CommitBeforeCall
    await _sync(db, _Hub(slug, pages=[_page([_row("A", deleted=True)])], relations_on=True), slug)
    await db.commit()
    assert (await db.get(OntoSyncState, slug)).relations_as_of == "T1"
    hub = _BreaksAt(slug, pages=[_page([_row("A")], as_of=None, next_="c2"), "boom"], relations_on=True)
    stopped = await sync_all(db, _CommitBeforeCall(_client(hub), db), types=[slug])
    await (db.commit() if ending == "caller_commits" else db.rollback())
    assert stopped["result"] == "failed" and (await _objects(db, slug))["A"].deleted is False, stopped
    db.expire_all()
    assert (await db.get(OntoSyncState, slug)).relations_as_of is None, "되살린 행만 굳고 선의 기준 시각은 그대로다"
    again = _Hub(slug, pages=[_page([_row("A")], as_of="T3")], relations_on=True)
    await _sync(db, again, slug)
    await db.commit()
    rel_asks = [a for a in again.asked if a["path"].endswith("/relations")]
    assert rel_asks and "since" not in rel_asks[0]["params"], "멈춘 실행이 되살린 객체의 선을 다음 실행이 증분으로 물었다"


# ── 규칙 10 — 사라진 것의 선 ───────────────────────────────────────────────

async def test_rule10_the_losers_old_edges_are_cut_and_ours_are_kept(db, slug):
    """★10-14 판은 「합치기는 진 쪽의 선을 이긴 쪽으로 옮겨 새로 온다 — 끊김을 추론하지 않는다」 였다. 반만 맞았다 —
    새 선은 오지만 **옛 선의 끊김은 안 온다.** 받는 쪽이 끊지 않으면 없는 객체에 매달린 선이 남는다(규칙 10).
    끊는 것은 **허브 선만**이다 — 같은 표의 우리 선(사람이 확정한 개정)은 그대로 둔다(사용자 결정 10-30)."""
    dst_b = f"{slug}_b"
    first = _Hub(slug, pages=[_page([_row("LOSER"), _row("WINNER")])],
                 relations=[{"items": [{"src": "LOSER", "relation": "belongs_to", "dst": "PRJ-1", "dst_type": dst_b}],
                             "as_of": "T1", "next": None}])
    await _sync(db, first, slug)
    db.add(OntoRelation(relation="ours", src_type="dev_revision", src_key=f"{slug}-rev", dst_type=slug,
                        dst_key="LOSER", source=SOURCE_SELF))
    await db.commit()
    second = _Hub(slug, pages=[_page([_row("LOSER", deleted=True, merged_into="WINNER")], as_of="T2")],
                  relations=[{"items": [{"src": "WINNER", "relation": "belongs_to", "dst": "PRJ-1", "dst_type": dst_b}],
                              "as_of": "T2", "next": None}])
    await _sync(db, second, slug)
    await db.commit()
    live = {(e.src_key, e.dst_key) for e in await _edges(db, slug) if not e.deleted}
    assert live == {("WINNER", "PRJ-1")}, f"진 쪽의 옛 선이 남았다: {live}"
    ours = (await db.execute(select(OntoRelation).where(OntoRelation.source == SOURCE_SELF,
                                                        OntoRelation.dst_type == slug)
                             .execution_options(populate_existing=True))).scalars().all()
    assert [(e.dst_key, e.deleted) for e in ours] == [("LOSER", False)], "우리 선을 기계가 끊었다"
    await db.execute(delete(OntoRelation).where(OntoRelation.src_type == "dev_revision",
                                                OntoRelation.dst_type == slug))
    await db.commit()


async def test_rule10_an_edge_to_a_gone_object_is_not_inserted(db, slug):
    """허브는 출발이 지워진 선만 거르고 도착이 지워진 선은 보낸다 — 도착이 이쪽에서 비활성이면 넣지 않는다."""
    hub = _Hub(slug, pages=[_page([_row("A"), _row("GONE", deleted=True)])],
               relations=[{"items": [{"src": "A", "relation": "belongs_to", "dst": "GONE", "dst_type": slug}],
                           "as_of": "T1", "next": None}])
    got = await _sync(db, hub, slug)
    await db.commit()
    assert not [e for e in await _edges(db, slug) if not e.deleted]
    assert got["relations"][slug]["skipped_gone"] == 1


# ── 규칙 11 — 404 · 재시도 · 인증 ──────────────────────────────────────────

async def test_rule11_a_not_published_type_is_skipped_and_needs_a_check(db, slug):
    """★10-14 판은 「멈추고 알린다」 였다. 키트 10-21 판은 **그 타입만 건너뛰고** 나머지를 받은 뒤 「확인 필요」 다 —
    공개를 거둔 타입 하나에 전체가 멈추지 않게(규칙 11 · 16). 코드를 사유에 남긴다(고칠 곳이 허브 관리자다)."""
    got = await _sync(db, _Hub(slug, fail=(404, f"APP-{NOT_PUBLISHED}")), slug)
    await db.commit()
    assert got["ok"] is True and got["result"] == "needs_check"
    assert any(slug in p and NOT_PUBLISHED in p for p in got["problems"]), got["problems"]
    state = await db.get(OntoSyncState, slug)
    assert state.last_status == "skipped" and NOT_PUBLISHED in (state.last_error or "")


async def test_rule11_any_other_404_is_an_address_error_and_stops(db, slug):
    got = await _sync(db, _Hub(slug, fail=(404, "SOMETHING-ELSE")), slug)
    await db.commit()
    assert got["result"] == "failed" and got["error"].startswith("not_found")
    assert (await db.get(OntoSyncState, slug)).last_status == "error"


async def test_rule11_server_errors_are_retried_after_two_and_four_seconds(db, slug):
    sleeps: list[float] = []
    hub = _Hub(slug, pages=[_page([_row("A")])], fail=(503, ""), fail_times=2)
    got = await _sync(db, hub, slug, sleeps=sleeps)
    await db.commit()
    assert got["result"] == "ok" and sleeps == [2.0, 4.0]
    assert "A" in await _objects(db, slug)


async def test_rule11_an_auth_error_stops_at_once_without_retrying(db, slug):
    sleeps: list[float] = []
    got = await _sync(db, _Hub(slug, fail=(401, "")), slug, sleeps=sleeps)
    await db.commit()
    assert got["result"] == "failed" and got["error"].startswith("auth") and sleeps == []


# ── 규칙 9 — reset ─────────────────────────────────────────────────────────

async def test_rule9_a_reset_restarts_from_scratch_once(db, slug):
    await _sync(db, _Hub(slug, pages=[_page([_row("A"), _row("B")])]), slug)
    await db.commit()
    hub = _Hub(slug, pages=[{"reset": True, "reset_reason": "공개 범위가 바뀌었다"}, _page([_row("A")], as_of="T9")])
    got = await _sync(db, hub, slug)
    await db.commit()
    assert got["result"] == "ok" and got["types"][slug]["reset"] == 1
    assert (await _objects(db, slug))["B"].deleted is True, "reset 뒤 부재 대조가 안 돌았다"


async def test_rule9_a_reset_that_repeats_is_refused_instead_of_looping(db, slug):
    hub = _Hub(slug, pages=[{"reset": True, "reset_reason": "a"}, {"reset": True, "reset_reason": "b"}])
    got = await _sync(db, hub, slug)
    await db.commit()
    assert got["result"] == "failed" and got["error"].startswith("reset_loop")



@pytest.mark.parametrize("how", ["lost", "reset"])
async def test_rule9_11_a_pull_that_restarts_forgets_what_it_saw_alive_before_the_restart(db, slug, how):
    """받기가 처음 쪽부터 다시 시작하면(커서를 못 읽음 · reset) 그 앞에서 산 채로 받은 key 는 「이번 받기에서 산 채로 받았다」 가 아니다 — 그
    사이 K 가 지워졌으면 다시 시작한 흐름의 K 무덤(lost)을 버리지 말아야 하고, 처음부터 받기(reset)의 부재 대조가 K 를 받은 것으로 보면 안
    된다. 예전엔 비우지 않아 지워진 K 가 산 채로 남았고 그 다음 증분 받기도 못 고쳤다(무덤의 시각이 다음 받기의 since 앞이다). 키트 글 §5.3
    「seen 은 비워도, 그대로 둬도 결과가 같다」 · 참조 구현이 틀렸다 — StepForge 는 그때 비운다(사용자 결정 12-05 O1)."""
    await _sync(db, _Hub(slug, pages=[_page([_row("K"), _row("F-1"), _row("F-2"), _row("F-3")])],
                         relations=_rels(_edge(slug, "K", "PRJ-1"))), slug)
    await db.commit()
    first_page = _page([_row("K", label="고친 K", updated_at="2026-12-01T00:00:00Z")], as_of=None, next_="c2")
    if how == "lost":
        hub = _LosesCursor(slug, pages=[first_page, "lost",
                                        _page([_row("K", deleted=True, updated_at="2026-12-01T00:00:01Z")], as_of="T2")],
                           relations_on=True)
    else:
        hub = _Hub(slug, pages=[first_page, {"reset": True, "reset_reason": "공개 범위가 바뀌었다"},
                                _page([_row("F-1"), _row("F-2"), _row("F-3")], as_of="T2")], relations_on=True)
    got = await _sync(db, hub, slug)
    await db.commit()
    assert got["result"] == "ok" and got["types"][slug]["restarted" if how == "lost" else "reset"] == 1, got
    k = (await _objects(db, slug))["K"]
    assert k.deleted is True, f"다시 시작 앞에 산 채로 받은 K 가 지워졌는데 산 채로 남았다({how})"
    assert ("K", "PRJ-1") not in await _live(db, slug), "지워진 K 의 허브 선이 남았다"


# ── 규칙 12 · 16 — 정의 판 · 공개 목록 · 꺼짐 ─────────────────────────────

async def test_rule12_definitions_are_mirrored_and_a_revision_change_restarts_everything(db, slug):
    """받은 정의로 화면이 생긴다 — 타입 정의를 `onto_types`(source=hub)에 둔다. 판이 바뀌면 달라진 점을 남기고
    모든 흐름을 처음부터 받는다(새로 열린 칸 · 관계의 기존 값은 증분으로 오지 않는다)."""
    def cat(rev, props):
        return {"system": "h", "revision": rev, "as_of": "T0",
                "types": [{"slug": slug, "label": "시험", "count": 1, "properties": props, "relations": []}]}
    await _sync(db, _Hub(slug, catalog=cat("r-1", [{"key": "a", "data_type": "text"}]),
                         pages=[_page([_row("A")])]), slug)
    await db.commit()
    t = (await db.execute(select(OntoType).where(OntoType.slug == slug))).scalar_one()
    assert t.source == SOURCE_HUB and t.label == "시험" and t.catalog_revision == "r-1"
    hub = _Hub(slug, catalog=cat("r-2", [{"key": "a", "data_type": "text"}, {"key": "b", "data_type": "number"}]),
               pages=[_page([_row("A")], as_of="T2")])
    got = await _sync(db, hub, slug)
    await db.commit()
    assert any("r-1 → r-2" in n for n in got["notes"]) and any(f"+ {slug}.b" in n for n in got["notes"]), got["notes"]
    asks = [a for a in hub.asked if a["path"].endswith(slug)]
    assert "since" not in asks[0]["params"], "정의가 바뀌었는데 증분으로 받았다"
    assert (await db.get(OntoSyncState, slug)).catalog_revision == "r-2"


@pytest.mark.parametrize("ending", ["caller_commits", "caller_dies"])
async def test_rule12_a_revision_change_still_restarts_after_a_run_that_stopped_midway(db, slug, ending):
    """정의 판이 바뀐 실행이 받다 멈춰도(쪽마다 커밋하는 받기 — plm_sync · 멈춘 실행도 부르는 쪽이 커밋한다) 바뀐 판의 기억만 굳고 다시
    받기가 빠지면 안 된다 — 모든 흐름의 기준 시각을 비운 채 남아 다음 실행이 처음부터 받는다. 키트 2026-12-19(규칙 12 · §5.1-2 「비운 것은
    받기 전에 저장한다 — 새 카탈로그와 같은 트랜잭션으로」) — 부르는 쪽이 멈춘 실행을 커밋하지 못해도(`caller_dies`) 비우기는 새 카탈로그와
    함께 첫 객체 요청 앞에서 이미 굳었다."""
    from app.worker.plm_sync import _CommitBeforeCall

    def cat(rev):
        return {"system": "h", "revision": rev, "as_of": "T0",
                "types": [{"slug": slug, "label": "시험", "count": 1, "properties": [], "relations": []}]}
    await _sync(db, _Hub(slug, catalog=cat("r-1"), pages=[_page([_row("A")])]), slug)
    await db.commit()
    assert (await db.get(OntoSyncState, slug)).objects_as_of == "T1"
    stopped = await sync_all(db, _CommitBeforeCall(_client(_BreaksAt(slug, catalog=cat("r-2"), pages=["boom"])), db),
                             types=[slug])
    await (db.commit() if ending == "caller_commits" else db.rollback())
    assert stopped["result"] == "failed" and any("r-1 → r-2" in n for n in stopped["notes"]), stopped
    db.expire_all()
    assert (await db.get(OntoSyncState, slug)).objects_as_of is None, "바뀐 판의 기억만 굳고 기준 시각은 그대로다"
    hub = _Hub(slug, catalog=cat("r-2"), pages=[_page([_row("A")], as_of="T3")])
    await _sync(db, hub, slug)
    await db.commit()
    asks = [a for a in hub.asked if a["path"].endswith(slug)]
    assert asks and "since" not in asks[0]["params"], "판이 바뀐 뒤 멈춘 실행 다음에 증분으로 받았다(규칙 12)"


async def test_rule16_a_requested_type_the_hub_does_not_publish_is_skipped_with_notice(db, slug):
    """받기로 한 타입이 카탈로그에 없으면 거절하지 않고 건너뛰며 「확인 필요」 로 알린다(KR-06 · 규칙 16)."""
    got = await sync_all(db, _client(_Hub(slug)), types=[slug, "없는타입"])
    await db.commit()
    assert got["ok"] is True and got["result"] == "needs_check"
    assert "없는타입" in got["skipped"] and slug in got["types"]


@pytest.mark.parametrize("offered", [None, "2026-11-28", "same", "2099-01-01", " 2099-01-01 ", "unknown", "2026-12-6",
                                     "2099-01-01T00:00:00Z"])
async def test_a_newer_kit_the_hub_hands_out_is_noted_and_the_pull_goes_on(db, slug, offered):
    """키트 2026-12-06 — 카탈로그의 `kit_version`(허브가 나눠 주는 연동 키트의 판)이 우리가 받은 판보다 새것이면 실행 알림에 한 줄 적고
    받기는 그대로 한다(지시서 §5.2 · UPGRADE.md 「2026-11-28 판에서 올릴 때」 B). 같은 판 · 옛 판 · 그 칸이 없는 옛 허브(SP 0.4.113
    까지)면 아무것도 적지 않는다. ★앞뒤 공백을 떼고 YYYY-MM-DD 꼴일 때만 견준다 — 허브는 키트 판을 못 읽으면 "unknown" 을 내는데 글자로
    견주면 어느 날짜보다 커서 거짓 「새 판」 알림이 섰다. 날짜 꼴이 아닌 값(unknown · 자리를 안 채운 날짜 · 시각 붙은 값)은 알리지 않는다
    (사용자 결정 12-12 Q4 — StepForge 와 같다)."""
    from app.runner.sp_core import KIT_VERSION
    cat = {"system": "h", "revision": "r1", "as_of": "T0",
           "types": [{"slug": slug, "label": slug, "count": 1, "properties": [], "relations": []}]}
    if offered is not None:
        cat["kit_version"] = KIT_VERSION if offered == "same" else offered
    got = await _sync(db, _Hub(slug, catalog=cat, pages=[_page([_row("A")])]), slug)
    await db.commit()
    assert got["result"] == "ok" and got["problems"] == [] and set(await _objects(db, slug)) == {"A"}, got
    said = [n for n in got["notes"] if "연동 키트" in n]
    if offered in ("2099-01-01", " 2099-01-01 "):
        assert said == [f"허브가 나눠 주는 연동 키트는 2099-01-01 판입니다(DynaForge 받는 쪽은 {KIT_VERSION}) — 담당자에게 알려 새 연동 "
                        f"키트를 받아 UPGRADE.md 의 「{KIT_VERSION} 판에서 올릴 때」 절대로 받는 쪽을 맞추게 하십시오. 이번 받기는 그대로 "
                        "합니다."], got["notes"]
    else:
        assert said == [], got["notes"]


async def test_without_a_token_nothing_is_called(db, slug):
    """꺼져 있는 것을 조용한 성공으로 바꾸지 않는다 — 받은 줄 알고 빈 화면을 본다."""
    hub = _Hub(slug, pages=[_page([_row("A")])])
    got = await sync_all(db, _client(hub, token=""), types=[slug])
    assert got["result"] == "failed" and got["error"].startswith("unavailable")
    assert hub.asked == []


async def test_an_unreplaced_placeholder_address_stops_plainly_without_calling(db, slug):
    """예시 .env 의 자리표시를 바꾸지 않은 주소(HP-71, 11-25) — httpx 는 보내기 전에 InvalidURL 을 던지는데 그것은 HTTPError 가
    아니라 받기 밖으로 예외가 샜다. 결과 사전으로 멈추고, 다시 하지 않고, 아무것도 부르지 않는다."""
    hub = _Hub(slug, pages=[_page([_row("A")])])
    sleeps: list[float] = []

    async def _sleep(sec):
        sleeps.append(sec)
    client = SpCoreClient("https://<포털 도메인>/rootdesign/rootdesign/api", "tok", sleep=_sleep,
                          client=httpx.AsyncClient(transport=httpx.MockTransport(hub.handler)))
    got = await sync_all(db, client, types=[slug])
    await db.commit()
    assert got["result"] == "failed" and got["error"].startswith("bad_url"), got
    assert "자리표시" in str(got) and hub.asked == [] and sleeps == []


# ── 키트 11-28 — 한 번 받기 안에서 산 행이 이긴다 · 다른 타입으로 옮긴 타입(규칙 17) ────────────────────────

async def test_alive_wins_over_a_tombstone_of_the_same_key_in_one_fetch(db, slug):
    """병합된 진 쪽의 무덤(merged_into 가 제 key)이나 같은 받기에서 산 채로 온 key 의 무덤은 버린다 — 뒤에 적용하면 산 행을 죽인다."""
    got = await _sync(db, _Hub(slug, pages=[
        _page([_row("A"), _row("A", deleted=True, merged_into="A"), _row("B")], as_of=None, next_="c2"),
        _page([_row("B", deleted=True)], as_of="T1")]), slug)
    await db.commit()
    objs = await _objects(db, slug)
    assert got["result"] == "ok" and not objs["A"].deleted and not objs["B"].deleted, \
        {k: (o.deleted, o.merged_into) for k, o in objs.items()}


class _MoveHub:
    """두 타입(옛 · 간 곳) 가짜 허브 — 카탈로그의 옛 타입에 moved_at · moved_to 를 싣는다."""

    def __init__(self, old, new, *, pages, moved_to, moved_at="2026-11-28T00:00:00Z", relations=None, revision="r2"):
        self.old, self.new, self.pages, self.relations = old, new, dict(pages), dict(relations or {})
        self.moved_to, self.moved_at, self.revision = moved_to, moved_at, revision

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/core"):
            types = [{"slug": self.old, "label": self.old, "count": 0, "properties": [],
                      "relations": ["belongs_to"] if self.relations else [],
                      "moved_at": self.moved_at, "moved_to": self.moved_to or None}]
            if self.moved_to:
                types.append({"slug": self.new, "label": self.new, "count": 0, "properties": [], "relations": []})
            return httpx.Response(200, json={"system": "테스트허브", "revision": self.revision, "as_of": "T0", "types": types})
        if path.endswith("/relations"):
            slug = path.split("/")[-2]
            return httpx.Response(200, json={"items": self.relations.pop(slug, []), "as_of": "T1", "next": None})
        slug = path.rsplit("/", 1)[-1]
        return httpx.Response(200, json={"items": self.pages.pop(slug, []), "as_of": "T1", "next": None})


async def _move_sync(db, hub, types, **kw):
    client = SpCoreClient("http://hub.test/api", "tok", retry_waits=(0.0, 0.0),
                          client=httpx.AsyncClient(transport=httpx.MockTransport(hub.handler)))
    try:
        return await sync_all(db, client, types=types, **kw)
    finally:
        await client.close()


async def test_rule17_moved_rows_go_inactive_and_their_hub_edges_follow(db, slug):
    """간 곳을 먼저 받고, 옮긴 때 앞의 행 가운데 간 곳에 같은 key 가 온 것만 비활성(moved_to) · 허브 선의 출발 타입을 간 곳으로. 옮긴 뒤
    새로 생긴 행 · 간 곳에 아직 없는 행은 그대로(없는 것은 「확인 필요」). 처음부터 받아 옛 타입이 비어 와도 정리를 멈추지 않는다."""
    new = f"{slug}_b"
    old_rows = [_row("A", updated_at="2026-11-01T00:00:00Z"), _row("B", updated_at="2026-11-01T00:00:00Z"),
                _row("C", updated_at="2026-11-01T00:00:00Z")]
    await _sync(db, _Hub(slug, pages=[_page(old_rows)], relations=[{"items": [
        {"src": "A", "relation": "belongs_to", "dst": "A", "dst_type": slug}], "as_of": "T1", "next": None}]), slug)
    db.add(OntoRelation(relation="belongs_to", src_type=slug, src_key="B", dst_type=slug, dst_key="C", source=SOURCE_SELF,
                        properties={}, deleted=False))          # 사람이 이은 선 — 옮기지 않는다
    await db.commit()
    hub = _MoveHub(slug, new, moved_to=new, pages={
        new: [_row("A", updated_at="2026-11-28T00:00:00Z"), _row("B", updated_at="2026-11-28T00:00:00Z")],
        slug: [_row("D", updated_at="2026-11-29T00:00:00Z")]})
    got = await _move_sync(db, hub, [slug, new], full=True)
    await db.commit()
    old, moved = await _objects(db, slug), await _objects(db, new)
    assert (old["A"].deleted, old["A"].moved_to, old["B"].moved_to) == (True, new, new), \
        {k: (o.deleted, o.moved_to) for k, o in old.items()}
    assert not old["C"].deleted and old["C"].moved_to is None, "간 곳에 없는 행을 비활성으로 만들었다"
    assert not old["D"].deleted, "옮긴 뒤 새로 생긴 행을 건드렸다"
    assert not moved["A"].deleted and not moved["B"].deleted
    assert got["types"][slug]["moved"] == 2 and got["types"][slug]["moved_waiting"] == 1
    assert got["types"][slug]["held_back"] == 0, "옮겨 간 행을 「안 온 것」 으로 세어 정리를 멈췄다"
    assert got["result"] == "needs_check" and any("옮겨 놓지 못해" in p for p in got["problems"]), got["problems"]
    edges = (await db.execute(select(OntoRelation).where(OntoRelation.src_key.in_(["A", "B"]))
                              .execution_options(populate_existing=True))).scalars().all()
    hub_edge = [e for e in edges if e.source == SOURCE_HUB and not e.deleted]
    assert [(e.src_type, e.src_key) for e in hub_edge] == [(new, "A")], [(e.src_type, e.src_key, e.source) for e in edges]
    mine = [e for e in edges if e.source == SOURCE_SELF]
    assert [(e.src_type, e.src_key, e.deleted) for e in mine] == [(slug, "B", False)], "사람이 이은 선을 옮겼다"
    again = await _move_sync(db, _MoveHub(slug, new, moved_to=new, pages={}), [slug, new])
    await db.commit()
    assert again["types"][slug]["moved"] == 0, "두 번째에 다시 옮겼다(멱등이 아니다)"


async def test_rule17_moved_to_an_unpublished_type_hides_the_rows(db, slug):
    """moved_to 가 비면 공개하지 않은 타입으로 옮긴 것 — 그때 앞의 행을 hidden 처럼(비활성 · 이름 · 칸 그대로) 두고 허브 선을 끊는다."""
    await _sync(db, _Hub(slug, pages=[_page([_row("A", updated_at="2026-11-01T00:00:00Z")])]), slug)
    await db.commit()
    got = await _move_sync(db, _MoveHub(slug, "", moved_to="", pages={}), [slug], full=True)
    await db.commit()
    a = (await _objects(db, slug))["A"]
    assert (a.deleted, a.hidden, a.moved_to, a.label) == (True, True, None, "이름-A"), (a.deleted, a.hidden, a.moved_to, a.label)
    assert got["result"] == "ok" and got["types"][slug]["moved"] == 1


async def test_rule17_an_unsubscribed_destination_leaves_rows_and_says_to_add_it(db, slug):
    """간 곳을 받지 않으면 아무것도 비활성으로 만들지 않고 「확인 필요」 — 받을 타입에 간 곳을 더하라고 말한다."""
    new = f"{slug}_b"
    await _sync(db, _Hub(slug, pages=[_page([_row("A", updated_at="2026-11-01T00:00:00Z")])]), slug)
    await db.commit()
    got = await _move_sync(db, _MoveHub(slug, new, moved_to=new, pages={}), [slug])
    await db.commit()
    assert not (await _objects(db, slug))["A"].deleted
    assert got["result"] == "needs_check" and any("KOORM_SP_CORE_TYPES" in p for p in got["problems"]), got["problems"]


def test_catalog_diff_says_which_type_moved():
    from app.runner.sp_core import _diff_catalog
    before = {"types": [{"slug": "plant"}, {"slug": "site"}]}
    after = {"types": [{"slug": "plant", "moved_at": "2026-11-28T00:00:00Z", "moved_to": "site"}, {"slug": "site"}]}
    assert any("plant" in line and "site" in line and "옮김" in line for line in _diff_catalog(before, after))
