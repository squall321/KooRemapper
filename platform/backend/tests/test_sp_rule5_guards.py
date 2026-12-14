# 규칙 5 의 조건 ①(새 key 행이 이미 있다)이 새 key 의 아무 행에 서는 받는 쪽의 보호 · 알려진 한계를 허브 흉내로 박는다(StepForge D-721 과 같은 꼴)
"""왜 — 받는 쪽은 옛 key 의 행을 세 조건(① 새 key 행이 이미 있다 ② 그 행을 이번 받기에서 받았다 ③ 그 행의 허브 시각이 더 뒤다)으로 다른 객체로
보고 남긴다. ① 은 새 key 에 남이 쓰다 떠난 낡은 행(그냥 지운 무덤 · 숨긴 행 · 부재로 비활성인 행)만 있어도 선다 — 개명된 객체의 옛 행이 옛
key 에 산 유령으로 남는다(아래 알려진 한계 — 처음부터 받기가 고친다).

2026-12-12 에 ① 을 새 key 를 가리는 행에만 세웠다가(Z3 · 1f12786d) StepForge 가 그 판이 옛 key 를 다시 쓴 산 객체를 잃는 꼴을 보내 와(D-721)
우리 코드로 재고 되돌렸다(사용자 결정 12-13 Z3-2 (가) 「① 은 다시 새 key 의 아무 행(무덤 · 숨김 · 그만 씀 · 부재 행도)에 서고, 그 꼴에서 남는 산
유령은 처음부터 받기까지 남는 알려진 한계로 … StepForge 의 보호 꼴을 우리 리포 시험으로도 박아 두 받는 쪽이 같은 차례가 된다」). 그 꼴에서 ① 이
주는 보호는 우연이지만 실재한다 — 새 key 의 낡은 행이 옛 key 의 행(남의 것일 수 있다)을 남기고, 낡은 행 위에 앉는 것이 되살림이라 선 흐름을
처음부터 받는다. 유령은 데이터를 잃지 않지만 Z3 는 산 객체를 잃고도 결과 ok 를 냈다 — 봉투에 객체마다 바뀌지 않는 표지가 없어 「이 객체의 옛
행」 과 「옛 key 를 다시 쓴 남」 을 못 가른다(키트 알림 글 §5-2 (자) · §5-3). 꼴은 StepForge feat-z3-rekey 의 `tests/test_z3_rekey_masking.py` 를
우리 흉내로 옮긴 것이다(그쪽 main `core/sp_core.py` 의 `_rekey` 와 ① · 옛 식별자 차례가 같다).

허브 흉내는 SP coreapi `page` · `relations` 를 따른다 — 객체 쪽은 since 가 있으면 `updated_at > since`(지운 것 · 안 보이게 된 것도 무덤으로),
없으면 살아 보이는 것만 · 차례 (updated_at, id). 선 쪽은 그 타입에서 나가는 선으로 양 끝이 살아 보이는 것만, since 가 있으면 선의 시각이 뒤인
것과 끊긴 선의 무덤. 객체의 key 를 바꿔도 선의 시각은 그대로다(key 만 바뀐 객체의 선은 증분으로 다시 오지 않는다). 이력은 `objects/keys.py`
`remember` 그대로(오래된 것부터 · 10 개). 타입은 파트(이 시험의 slug) · 사용처(slug_o — 파트로 들어오는 선) · 공급사(slug_b — 바깥 끝 key)다.
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx
import pytest
import ulid
from sqlalchemy import delete, func, select

from app.models import SOURCE_HUB, OntoCatalog, OntoObject, OntoPreviousKey, OntoRelation, OntoSyncState, OntoType
from app.runner.sp_core import SpCoreClient, sync_all

pytestmark = pytest.mark.asyncio(loop_scope="session")
BASE = datetime(2026, 12, 1, tzinfo=timezone.utc)


def _stamp(t: int) -> str:
    return (BASE + timedelta(seconds=t)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _unstamp(s: str) -> int:
    return int((datetime.fromisoformat(s.replace("Z", "+00:00")) - BASE).total_seconds() // 1)


class _Sim:
    """허브 흉내 — 사건으로 상태를 바꾸고 코어 API 꼴로 낸다. `hook` 은 파트 객체 흐름의 마지막 쪽을 낸 뒤 한 번 부른다(받기 도중의 변화)."""

    def __init__(self, slug: str):
        self.slug, self.oth, self.ext = slug, f"{slug}_o", f"{slug}_b"
        self.t = self.rid = 0
        self.objs: dict[int, dict] = {}
        self.edges: dict[int, dict] = {}
        self.graves: dict[int, dict] = {}
        self.hook = None
        self.side = self.new("S-1")             # 곁의 행 셋 — 처음부터 받기의 부재 대조가 「전부 안 옴」 에 걸리지 않게
        self.new("F-1")
        self.new("F-2")
        for key in ("Q-1", "Q-2", "Q-3"):          # 사용처(딴 타입)
            self.new(key, typ=self.oth)

    def tick(self) -> int:
        self.t += 1
        return self.t

    # ── 사건 ──
    def new(self, key: str, label: str | None = None, *, typ: str | None = None) -> int:
        oid = len(self.objs) + 1
        self.objs[oid] = {"key": key, "label": label or f"이름-{key}", "t": self.tick(), "deleted": False, "visible": True,
                          "away": False, "gone": False, "hist": [], "merged": None, "status": "active", "type": typ or self.slug}
        return oid

    def part(self, key: str, label: str, supplier: str, user: str) -> int:
        """그 key 에 파트 하나 — 공급사에 공급하고(나가는 선) 사용처가 쓴다(들어오는 선)."""
        oid = self.new(key, label)
        self.link(oid, supplier)
        self.link(next(i for i, o in self.objs.items() if o["key"] == user and o["type"] == self.oth), oid)
        return oid

    def rename(self, oid: int, key: str) -> None:
        o = self.objs[oid]
        hist = [k for k in o["hist"] if k != o["key"]] + [o["key"]]
        o["hist"] = [k for k in hist if k != key][-10:]
        o["key"], o["t"] = key, self.tick()

    def relabel(self, oid: int, label: str) -> None:
        self.objs[oid].update(label=label, t=self.tick())

    def delete(self, oid: int) -> None:
        self.objs[oid].update(deleted=True, t=self.tick())

    def restore(self, oid: int) -> None:
        self.objs[oid].update(deleted=False, t=self.tick())

    def merge(self, oid: int, into: int) -> None:
        self.objs[oid].update(deleted=True, merged=into, t=self.tick())

    def hide(self, oid: int) -> None:
        self.objs[oid].update(visible=False, away=True, t=self.tick())

    def show(self, oid: int) -> None:
        self.objs[oid].update(visible=True, away=False, t=self.tick())

    def silent(self, oid: int) -> None:
        """안 보이는 채 그 뒤 바뀜을 보내지 않는다(SP 는 숨긴 뒤의 개명을 안 보낸다 — 숨김 무덤은 이미 받았다)."""
        self.objs[oid].update(away=False)

    def appear(self, oid: int) -> None:
        self.objs[oid].update(visible=True, away=False, t=self.tick())

    def vanish(self, oid: int) -> None:
        """허브에서 사라진다(무덤 없이) — 처음부터 받기의 부재 대조가 비활성으로 둔다."""
        self.objs[oid].update(gone=True, visible=False, away=False)

    def deprecate(self, oid: int) -> None:
        self.objs[oid].update(status="deprecated", t=self.tick())

    def link(self, src: int, dst) -> int:
        self.rid += 1
        self.edges[self.rid] = {"src": src, "dst": dst, "t": self.tick()}
        return self.rid

    def unlink(self, rid: int) -> None:
        e = self.edges.pop(rid)
        self.rid += 1
        self.graves[self.rid] = {**e, "t": self.tick()}

    def user(self, key: str) -> int:
        return next(i for i, o in self.objs.items() if o["key"] == key and o["type"] == self.oth)

    # ── 읽기 ──
    def alive(self, oid: int) -> bool:
        o = self.objs[oid]
        return o["visible"] and not o["deleted"] and not o["gone"]

    def key_of(self, dst) -> str:
        return self.objs[dst]["key"] if isinstance(dst, int) else str(dst)

    def row(self, oid: int) -> dict:
        o = self.objs[oid]
        base = {"key": o["key"], "status": o["status"], "updated_at": _stamp(o["t"]),
                "merged_into": self.objs[o["merged"]]["key"] if o["merged"] else None,
                "renamed_from": o["hist"][-1] if o["hist"] else None,
                "previous_keys": [k for k in o["hist"] if k != o["key"]], "properties": {}}
        if not o["visible"]:
            return {**base, "label": o["key"], "deleted": True, "hidden": True}
        return {**base, "label": o["label"], "deleted": o["deleted"], "hidden": False}

    def truth(self, typ: str) -> tuple[dict, list]:
        objs = {o["key"]: o["label"] for oid, o in self.objs.items() if o["type"] == typ and self.alive(oid)}
        edges = sorted(f"{self.objs[e['src']]['key']}→{self.key_of(e['dst'])}" for e in self.edges.values()
                       if self.objs[e["src"]]["type"] == typ and self.alive(e["src"])
                       and (not isinstance(e["dst"], int) or self.alive(e["dst"])))
        return objs, edges

    # ── 코어 API ──
    def handler(self, request: httpx.Request) -> httpx.Response:
        path, params = request.url.path, dict(request.url.params)
        if path.endswith("/core"):
            return httpx.Response(200, json={"system": "흉내허브", "revision": "r1", "as_of": _stamp(self.t), "types": [
                {"slug": t, "label": t, "count": 0, "properties": [], "relations": ["belongs_to"]} for t in (self.slug, self.oth)]})
        if path.endswith("/relations"):
            return self._relations(path.split("/")[-2], params)
        return self._objects(path.split("/")[-1], params)

    def _objects(self, typ: str, params: dict) -> httpx.Response:
        since, cursor, limit = params.get("since"), params.get("cursor"), int(params.get("limit") or 500)
        started = int(cursor.split("|")[2]) if cursor else self.t
        lo = _unstamp(since) if since else None
        picked = []
        for oid, o in self.objs.items():
            if o["type"] != typ:
                continue
            if lo is None:
                if not self.alive(oid):
                    continue
            elif o["t"] <= lo or (not o["visible"] and not o["away"]):
                continue
            picked.append((o["t"], oid))
        picked.sort()
        if cursor:
            mt, mo = (int(x) for x in cursor.split("|")[:2])
            picked = [p for p in picked if p > (mt, mo)]
        more = len(picked) > limit
        picked = picked[:limit]
        body = {"type_slug": typ, "as_of": None if more else _stamp(started), "since": since,
                "next": f"{picked[-1][0]}|{picked[-1][1]}|{started}" if more else None,
                "items": [self.row(oid) for _, oid in picked]}
        if typ == self.slug and not more and self.hook is not None:
            hook, self.hook = self.hook, None
            hook()
        return httpx.Response(200, json=body)

    def _relations(self, typ: str, params: dict) -> httpx.Response:
        since, cursor, limit = params.get("since"), params.get("cursor"), int(params.get("limit") or 500)
        started = int(cursor.split("|")[2]) if cursor else self.t
        lo = _unstamp(since) if since else None
        ev = []
        for rid, e in self.edges.items():
            if self.objs[e["src"]]["type"] != typ:
                continue
            if not self.alive(e["src"]) or (isinstance(e["dst"], int) and not self.alive(e["dst"])):
                continue
            if lo is not None and e["t"] <= lo:
                continue
            ev.append((e["t"], rid, False))
        if lo is not None:
            for rid, g in self.graves.items():
                if self.objs[g["src"]]["type"] == typ and g["t"] > lo and self.objs[g["src"]]["visible"]:
                    ev.append((g["t"], rid, True))
        ev.sort()
        if cursor:
            mt, mr = (int(x) for x in cursor.split("|")[:2])
            ev = [x for x in ev if (x[0], x[1]) > (mt, mr)]
        more = len(ev) > limit
        ev = ev[:limit]
        items = []
        for at, rid, gone in ev:
            e = self.graves[rid] if gone else self.edges[rid]
            dst = e["dst"]
            items.append({"src": self.objs[e["src"]]["key"], "relation": "belongs_to", "dst": self.key_of(dst),
                          "dst_type": self.objs[dst]["type"] if isinstance(dst, int) else self.ext, "properties": {},
                          "evidence_note": "", "updated_at": _stamp(at), "deleted": gone})
        return httpx.Response(200, json={"type_slug": typ, "as_of": None if more else _stamp(started), "since": since,
                                         "reset": False, "next": f"{ev[-1][0]}|{ev[-1][1]}|{started}" if more else None,
                                         "items": items})


async def _nosleep(_sec) -> None:
    return None


async def _pull(db, sim: _Sim, size: int = 500, *, full: bool = False) -> dict:
    """받기 한 번(실제 `sync_all` — 두 타입) 뒤 굳힌다."""
    client = SpCoreClient("http://hub.test/api", "tok", page_size=size, retry_waits=(0, 0), sleep=_nosleep,
                          client=httpx.AsyncClient(transport=httpx.MockTransport(sim.handler)))
    try:
        got = await sync_all(db, client, types=[sim.slug, sim.oth], full=full)
    finally:
        await client.close()
    await db.commit()
    db.expire_all()
    return got


async def _mirror(db, typ: str) -> tuple[dict, list]:
    rows = (await db.execute(select(OntoObject).where(OntoObject.type_slug == typ)
                             .execution_options(populate_existing=True))).scalars().all()
    edges = (await db.execute(select(OntoRelation).where(
        OntoRelation.src_type == typ, OntoRelation.source == SOURCE_HUB, OntoRelation.deleted.is_(False))
        .execution_options(populate_existing=True))).scalars().all()
    return {r.key: r.label for r in rows if not r.deleted}, sorted(f"{e.src_key}→{e.dst_key}" for e in edges)


async def _check(db, sim: _Sim, *, ghosts=None, missing=(), edges=None, users=None) -> None:
    """거울을 허브의 참과 견준다 — 알려진 한계는 그 어긋남(유령 · 잃은 행 · 선)을 그대로 적어 견준다. 그 뒤 처음부터 받기 한 번이 모두 고친다."""
    want_rows, want_edges = sim.truth(sim.slug)
    want_rows = {k: v for k, v in want_rows.items() if k not in missing} | dict(ghosts or {})
    rows, got_edges = await _mirror(db, sim.slug)
    _, got_users = await _mirror(db, sim.oth)
    assert rows == want_rows, ("행", rows, want_rows)
    assert got_edges == sorted(edges if edges is not None else want_edges), ("선", got_edges)
    assert got_users == sorted(users if users is not None else sim.truth(sim.oth)[1]), ("사용처 선", got_users)
    healed = await _pull(db, sim, full=True)
    assert healed["result"] == "ok", healed.get("problems")
    assert await _mirror(db, sim.slug) == sim.truth(sim.slug) and (await _mirror(db, sim.oth))[1] == sim.truth(sim.oth)[1], \
        "처음부터 받기가 고치지 못했다"


@pytest.fixture()
async def slug(db):
    """시험마다 고유한 타입 slug(파트 · 사용처 · 공급사) — 끝나면 남긴 것을 모두 걷는다."""
    s = f"t_{ulid.new().str[:12].lower()}"
    floor = (await db.execute(select(func.coalesce(func.max(OntoCatalog.id), 0)))).scalar_one()
    yield s
    names = [s, f"{s}_o", f"{s}_b"]
    await db.rollback()
    await db.execute(delete(OntoObject).where(OntoObject.type_slug.in_(names)))
    await db.execute(delete(OntoRelation).where(OntoRelation.src_type.in_(names) | OntoRelation.dst_type.in_(names)))
    await db.execute(delete(OntoSyncState).where(OntoSyncState.type_slug.in_(names)))
    await db.execute(delete(OntoPreviousKey).where(OntoPreviousKey.type_slug.in_(names)))
    await db.execute(delete(OntoType).where(OntoType.slug.in_(names), OntoType.source == SOURCE_HUB))
    await db.execute(delete(OntoCatalog).where(OntoCatalog.id > floor))
    await db.commit()


async def _leave_b(db, sim: _Sim, z: int, how: str) -> None:
    """B 를 쓰던 Z 가 떠난다 — 거울의 B 행이 그 꼴로 남는다(그냥 지운 무덤 · 숨긴 행 · 무덤 없이 사라져 부재 대조가 비활성으로 둔 행 ·
    합쳐진 무덤)."""
    if how == "tomb":
        sim.delete(z)
        await _pull(db, sim)
    elif how == "hidden":
        sim.hide(z)
        await _pull(db, sim)
        sim.silent(z)
        sim.vanish(z)
    elif how == "inactive":
        sim.vanish(z)
        await _pull(db, sim, full=True)
    else:
        sim.merge(z, sim.new("P-W", "W"))
        await _pull(db, sim)


# ── 보호 — Z3 판(1f12786d)에서 깨졌던 꼴(되돌린 판에서 맞다) ─────────────────────────────────────────────────────

@pytest.mark.parametrize("how", ["tomb", "hidden", "inactive"])
async def test_rule5_a_chain_rename_keeps_the_object_that_reused_the_oldest_key(db, slug, how):
    """O: A1 → A2 를 받은 뒤 Y 가 A1 을 다시 쓰고(받음) · B 를 쓰던 Z 가 떠난 뒤(how) · O: A2 → B(허브는 옛 식별자 [A1, A2] 를 오래된 것부터
    싣는다). B 의 낡은 행에 ① 이 서 Y(A1)도 O 의 옛 행(A2)도 남긴다 — Y 는 제 선과 함께 A1 에 살고, O 는 B 의 낡은 행 위에 앉는 되살림이라 선
    흐름을 처음부터 받아 제 선이 B 에 선다. A2 에 남는 O 의 선 없는 산 유령은 알려진 한계다(처음부터 받기가 고친다). Z3 판은 A1 의 Y 를 B 로 끌어가
    Y 가 거울에서 사라지고 Y 의 선이 O 에 붙었다(StepForge D-721 의 가장 무거운 반례 · 결과 ok)."""
    sim = _Sim(slug)
    z = sim.part("P-B", "Z", "V-2", "Q-2")
    o = sim.part("P-A1", "O", "V-1", "Q-1")
    await _pull(db, sim)
    sim.rename(o, "P-A2")
    await _pull(db, sim)
    sim.part("P-A1", "Y", "V-3", "Q-3")
    await _pull(db, sim)
    await _leave_b(db, sim, z, how)
    sim.rename(o, "P-B")
    await _pull(db, sim)
    await _pull(db, sim)                                        # 다음 증분
    await _check(db, sim, ghosts={"P-A2": "O"})


async def test_rule5_an_object_renamed_while_hidden_reappearing_onto_a_strangers_grave_keeps_the_reuser(db, slug):
    """O 가 안 보이게 된 뒤 안 보이는 채 A → B · Y 가 A 를 다시 씀(받음) · O 가 B 로 다시 보인다(옛 식별자 [A]) — B 에는 Z 의 무덤이 있다. ① 이
    무덤에 서 Y 를 A 에 남기고 O 는 무덤 위에 앉는 되살림이라 선이 다 맞다. Z3 판은 무덤을 걷고 A 의 Y 를 B 로 옮겨 Y 를 잃었다."""
    sim = _Sim(slug)
    z = sim.part("P-B", "Z", "V-2", "Q-2")
    o = sim.part("P-A", "O", "V-1", "Q-1")
    await _pull(db, sim)
    sim.delete(z)
    await _pull(db, sim)
    sim.hide(o)
    await _pull(db, sim)
    sim.silent(o)
    sim.rename(o, "P-B")
    sim.part("P-A", "Y", "V-3", "Q-3")
    await _pull(db, sim)
    sim.appear(o)
    await _pull(db, sim)
    await _pull(db, sim)
    await _check(db, sim)


@pytest.mark.parametrize("how", ["undelete", "unhide", "deprecate"])
async def test_rule5_the_renamed_objects_own_stale_row_at_the_new_key_keeps_the_reuser(db, slug, how):
    """O: A → B 를 옮긴 뒤 Y 가 A 를 다시 쓰고, O 가 지워졌다 되살아나거나(undelete) · 숨었다 보이거나(unhide) · 그만 쓴 채 고쳐진다(deprecate) —
    허브는 그때마다 옛 식별자 A 를 또 싣는다. B 의 행은 O 자신의 무덤 · 숨김 · 그만 쓴 행이라 ① 이 서 A 의 Y 를 남긴다. Z3 판은 그 행이 B 를
    가리지 않는다고 걷고 Y 를 B 로 옮겨 Y 를 잃었다(StepForge D-721 5번 「그만 쓴 채 고쳐진 꼴도 같은 길」)."""
    sim = _Sim(slug)
    o = sim.part("P-A", "O", "V-1", "Q-1")
    await _pull(db, sim)
    sim.rename(o, "P-B")
    await _pull(db, sim)
    sim.part("P-A", "Y", "V-3", "Q-3")
    await _pull(db, sim)
    if how == "undelete":
        sim.delete(o)
        await _pull(db, sim)
        sim.restore(o)
    elif how == "unhide":
        sim.hide(o)
        await _pull(db, sim)
        sim.show(o)
    else:
        sim.deprecate(o)
        await _pull(db, sim)
        sim.relabel(o, "O(그만 쓴 채 고침)")
    await _pull(db, sim)
    await _pull(db, sim)
    await _check(db, sim)


async def test_rule5_an_edge_skipped_while_the_new_key_held_a_strangers_grave_comes_back_with_the_revival(db, slug):
    """규칙 10 · 8 과의 맞물림 — B 가 Z 의 무덤인 동안 받기 도중(파트 객체 흐름 뒤)에 허브가 O: A → B 와 새 선 Q-3 → O(B)를 만들면 사용처의 선
    흐름이 그 선을 받을 때 도착 B 가 비활성이라 건너뛴다. 다음 받기에 O 가 B 의 무덤 위에 앉는 것이 되살림이라 선 흐름을 처음부터 받아 그 선이
    온다(A 에 남는 O 의 유령은 한계). Z3 판은 산 A 행을 B 로 옮겨 되살림이 없어 그 선을 못 되찾았다."""
    sim = _Sim(slug)
    z = sim.part("P-B", "Z", "V-2", "Q-2")
    o = sim.part("P-A", "O", "V-1", "Q-1")
    await _pull(db, sim)
    sim.delete(z)
    await _pull(db, sim)

    def change():
        sim.rename(o, "P-B")
        sim.link(sim.user("Q-3"), o)

    sim.hook = change
    first = await _pull(db, sim)
    assert first["relations"][sim.oth]["skipped_gone"] == 1, ("전제 — 첫 받기에서 규칙 10 이 Q-3 → B 를 건너뛰어야 한다", first["relations"])
    for _ in range(2):
        await _pull(db, sim)
    await _check(db, sim, ghosts={"P-A": "O"})


async def test_rule5_a_live_edge_at_the_new_key_is_not_overwritten_by_the_old_keys_dead_edge(db, slug):
    """허브가 O 의 선 A → V-1 을 끊고(거울엔 끊긴 선) Z 를 지운 뒤, 받기 도중 O: A → B 와 O → V-1 을 다시 잇는다(선 흐름이 B 에서 나가는 산 선을
    넣는다). 다음 받기에 O 가 B 에 앉아도 B 의 산 선은 남는다 — 선 끝 옮기기는 새 끝에 같은 선이 있으면 산 쪽을 남긴다(StepForge 의 `UPDATE OR
    REPLACE` 꼴은 우리에게 서지 않는다 · A 에 남는 O 의 유령은 한계)."""
    sim = _Sim(slug)
    z = sim.part("P-B", "Z", "V-2", "Q-2")
    o = sim.new("P-A", "O")
    rid = sim.link(o, "V-1")
    sim.link(sim.user("Q-1"), o)
    await _pull(db, sim)
    sim.unlink(rid)
    sim.delete(z)
    await _pull(db, sim)

    def change():
        sim.rename(o, "P-B")
        sim.link(o, "V-1")

    sim.hook = change
    for _ in range(3):
        await _pull(db, sim)
    await _check(db, sim, ghosts={"P-A": "O"})


@pytest.mark.parametrize("split", [False, True])
async def test_rule5_old_keys_are_walked_oldest_first(db, slug, split):
    """옛 식별자는 허브가 준 차례(오래된 것부터)로 돈다 — 다른 객체 Z 가 B 를 비우고(B → D) 원래 것 X 가 A → B → C 로 갔으며 잠들었던 받는
    쪽은 A(X) · B(Z)를 다 가졌다. 오래된 것(A — X 의 행)을 먼저 C 로 옮기고 B(Z 의 행)는 ① 로 남겼다가 D 가 오면 옮긴다(StepForge 와 같은 차례
    · 키트 알림 글 §5-2 (가) — 새것부터면 Z 의 선을 C 로 끌어간다)."""
    sim = _Sim(slug)
    x = sim.new("P-A", "원래 A")
    sim.link(x, "V-1")
    z = sim.new("P-B", "원래 B")
    sim.link(z, "V-3")
    await _pull(db, sim)
    sim.rename(z, "P-D")
    sim.rename(x, "P-B")
    sim.rename(x, "P-C")
    sim.relabel(z, "고친 D")
    await _pull(db, sim, 1 if split else 500)
    await _check(db, sim)


# ── 알려진 한계 — 처음부터 받기까지 남는다(두 받는 쪽 다 · 처음부터 받기가 고친다) ───────────────────────────────────

@pytest.mark.parametrize("how", ["tomb", "hidden", "inactive", "merged"])
async def test_rule5_known_limit_a_stale_row_at_the_new_key_leaves_a_live_ghost_at_the_old_key(db, slug, how):
    """B 에 Z 가 떠난 낡은 행이 있을 때 O: A → B(다시 쓴 것 없음) — ① 이 낡은 행에 서 O 의 옛 행 A 가 산 유령(선 없음)으로 남는다. O 는 B 의
    낡은 행 위에 앉는 되살림이라 선은 다 맞다(합쳐진 무덤도 같다 — 그 key 가 합친 곳을 가리키는 가리는 행이다). Z3 판은 그냥 지운 무덤 · 숨김 ·
    비활성 행에서 이 유령을 치웠으나 위 보호 꼴에서 산 객체를 잃어 되돌렸다(사용자 결정 12-13 Z3-2)."""
    sim = _Sim(slug)
    z = sim.part("P-B", "Z", "V-2", "Q-2")
    o = sim.part("P-A", "O", "V-1", "Q-1")
    await _pull(db, sim)
    await _leave_b(db, sim, z, how)
    sim.rename(o, "P-B")
    await _pull(db, sim)
    await _pull(db, sim)
    await _check(db, sim, ghosts={"P-A": "O"})


@pytest.mark.parametrize("page_cap", [1, 500])
async def test_rule5_known_limit_a_grave_and_a_rename_onto_its_key_in_one_receive(db, slug, page_cap):
    """한 받기에 Z 의 무덤(B)과 O 의 A → B 가 함께 온다 — 무덤이 먼저 B 행을 만들어 ① 이 서고 O 의 옛 행 A 가 유령으로 남는다. 쪽이 갈리면
    (page_cap 1) O 는 무덤 위에 앉는 되살림이라 선이 맞고, 한 쪽이면 선도 처음부터 받기까지 A 에 남는다(Z3 판도 한 쪽 꼴은 같았다)."""
    sim = _Sim(slug)
    z = sim.part("P-B", "Z", "V-2", "Q-2")
    o = sim.part("P-A", "O", "V-1", "Q-1")
    await _pull(db, sim)
    sim.delete(z)
    sim.rename(o, "P-B")
    await _pull(db, sim, page_cap)
    await _pull(db, sim)
    if page_cap == 1:
        await _check(db, sim, ghosts={"P-A": "O"})
    else:
        await _check(db, sim, ghosts={"P-A": "O"}, edges=["P-A→V-1", "P-B→V-2"], users=["Q-1→P-A", "Q-2→P-B"])


@pytest.mark.parametrize("flow", ["chain_rename", "hidden_rename"])
async def test_rule5_known_limit_with_no_row_at_the_new_key_the_object_that_reused_the_old_key_is_moved(db, slug, flow):
    """위 보호 둘(이름 사슬 · 숨은 채 개명)의 꼴에서 B 에 **아무 행도 없으면** ① 이 안 서고 ② · ③ 도 안 서 옛 key 를 다시 쓴 Y 의 행이 B 로
    끌려간다 — Y 가 거울에서 사라지고 Y 의 선이 O 에 붙는다(결과 ok · 두 받는 쪽 다 · StepForge 한계 넷째). 보호 쪽에서 B 의 낡은 행이 주는
    보호가 우연인 까닭이다."""
    sim = _Sim(slug)
    if flow == "chain_rename":
        o = sim.part("P-A1", "O", "V-1", "Q-1")
        await _pull(db, sim)
        sim.rename(o, "P-A2")
        await _pull(db, sim)
        sim.part("P-A1", "Y", "V-3", "Q-3")
        await _pull(db, sim)
        sim.rename(o, "P-B")
        await _pull(db, sim)
        await _pull(db, sim)
        await _check(db, sim, missing={"P-A1"}, ghosts={"P-A2": "O"}, edges=["P-A2→V-1", "P-B→V-3"],
                     users=["Q-1→P-A2", "Q-3→P-B"])
        return
    o = sim.part("P-A", "O", "V-1", "Q-1")
    await _pull(db, sim)
    sim.hide(o)
    await _pull(db, sim)
    sim.silent(o)
    sim.rename(o, "P-B")
    sim.part("P-A", "Y", "V-3", "Q-3")
    await _pull(db, sim)
    sim.appear(o)
    await _pull(db, sim)
    await _pull(db, sim)
    await _check(db, sim, missing={"P-A"}, edges=["P-B→V-3"], users=["Q-3→P-B"])


async def test_rule5_known_limit_two_old_keys_and_a_reused_oldest_one_on_an_awake_receiver(db, slug):
    """키트 알림 글 §5-2 (가) — 깨어 있는 받는 쪽이 A → B 를 받고 · 다시 쓴 A(Y)를 받고 · 원래 것이 B → C 로 또 바뀐다(옛 식별자 [A, B]). C 가
    아직 없어 ① 이 안 서고 오래된 것(A — Y 의 행)을 C 로 옮긴 뒤 B 는 ① 로 남는다 — Y 가 사라지고 원래 것이 B 에 유령으로 남으며 선이 뒤바뀐다
    (두 받는 쪽 · 키트 글 다 같다 — 새것부터 돌면 이 꼴은 맞지만 위 「오래된 것부터」 꼴이 깨진다)."""
    sim = _Sim(slug)
    x = sim.new("P-A", "원래 A")
    sim.link(x, "V-1")
    sim.link(sim.side, x)
    await _pull(db, sim)
    sim.rename(x, "P-B")
    await _pull(db, sim)
    y = sim.new("P-A", "다시 쓴 A")
    sim.link(y, "V-2")
    await _pull(db, sim)
    sim.rename(x, "P-C")
    await _pull(db, sim)
    await _check(db, sim, missing={"P-A"}, ghosts={"P-B": "원래 A"}, edges=["P-B→V-1", "P-C→V-2", "S-1→P-B"])
