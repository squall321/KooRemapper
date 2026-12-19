# SP 키트 2026-12-19 시험장(가짜 SP 11단계)으로 받기(층 1)를 채점한다 — 지시서 완료 조건 3 · 7
"""SP `backend/app/modules/coreapi/kit/01-AI-GUIDE.md`@7898926 §8 — 「시험장 11단계를 도는 자동 시험을 이 저장소의
시험에 넣었다」 가 완료 조건이다. 시험장은 실제 SP 에서 일부러 만들 수 없는 상황(식별자 두 번 바뀜 · 합치기 · 안 보이게
됨 · 오래 안 받음 · 커서 오류 · 정의 판 바뀜 · 공개 거둠 · 범위 줄어듦 · 타입 합치기 · 정의 판이 바뀐 직후 끊김)을 겪게 하는
유일한 자리다.

가짜 SP(`testbed/fake_sp.py`)는 서브모듈에서 **하위 프로세스로** 띄운다 — 런타임은 서브모듈을 import 하지 않는다
(`test_external_boundary.py`). 단계마다 `POST /_step` → 받기 → 사본(층 1)을 채점기 꼴로 내보내기 → `compare.py`
끝값 0 · 결과 상태가 `expect_status` 와 같은지 본다. 한 트랜잭션 안에서 돌리고 끝에 되돌린다 — 떠 있는 dev DB 에
시험장 객체가 남지 않는다.

10 · 11단계(키트 2026-12-19 — 규칙 12 · §5.1-2)는 정의 판이 바뀐 직후 객체 쪽이 503 으로 끊긴 뒤 다시 실행하는 꼴이다. 비운
기준 시각을 **받기 전에 저장**했어야 11단계가 처음부터 받아 새로 공개된 칸(`part.material`)의 기존 값을 받는다. 한 트랜잭션
안이면 저장하지 않은 비우기도 11단계에 보여 그것을 못 가른다 — 그래서 10단계만 plm_sync `_CommitBeforeCall` 과 같은 자리(허브를
부르기 **전**)에서 저장점을 굳히고(`_SavepointBeforeCall`), 실패 뒤 마지막 굳힘 뒤의 것을 되감는다(받다 끊겨 부르는 쪽이
커밋하지 못한 꼴).

§8.1 선 확인표(키트 2026-11-03)는 이 플랫폼의 말로 옮긴다. DynaForge 는 받은 선을 우리 연결 표로 옮기지 않고 보기
(온톨로지 화면 · API · MCP)에서 읽기 전용으로 보인다 — 그래서 선의 상태는 채점기가 보는 사본 그대로이고, 층 2 가 지켜야
할 것은 둘이다. ① **사람이 이은 연결**(우리 선, 출처 `dynaforge`)은 SP 에 없어도 어느 단계에서도 끊기거나 바뀌지 않는다.
② 끝이 인터페이스인 선은 보기가 **도착 타입**으로 끝을 찾는다 — 같은 key(K-1)가 공급사 · 공장 두 표에 있다(§9).
객체도 같은 사본을 보기가 읽는다 — §8.1 객체 표의 11(키트 2026-12-19)은 보기의 부품 칸에 새로 공개된 재질의 기존 값이 보이는 것으로 본다.
"""
from __future__ import annotations

import json
import subprocess
import sys
import urllib.request
from pathlib import Path

import pytest
from sqlalchemy import select

from app.models import SOURCE_HUB, SOURCE_SELF, OntoObject, OntoRelation, OntoSyncState
from app.modules.ontology import routes as onto_routes
from app.runner import sp_core

_aio = pytest.mark.asyncio(loop_scope="session")
ROOT = Path(__file__).resolve().parents[3]
KIT = ROOT / "external" / "StandardPlatform" / "backend" / "app" / "modules" / "coreapi" / "kit"
pytestmark = [pytest.mark.skipif(not (KIT / "testbed" / "fake_sp.py").exists(),
                                 reason="SP 시험장 없음(서브모듈 778db2f 이후)")]
EXPECT = {"정상": "ok", "확인 필요": "needs_check", "실패": "failed"}


def _post(url: str) -> dict:
    req = urllib.request.Request(url, method="POST", data=b"")
    with urllib.request.urlopen(req, timeout=10) as res:
        return json.loads(res.read())


class _SavepointBeforeCall:
    """plm_sync `_CommitBeforeCall` 과 같은 자리(허브를 부르기 **전**)에서 굳히되, 시험 트랜잭션 안의 저장점으로 — `crash()` 는 마지막
    굳힘 뒤의 것을 모두 잃는 꼴(받다 끊겨 · 프로세스가 죽어 부르는 쪽이 커밋하지 못함)이다. 밖의 트랜잭션은 시험 끝에 되돌린다."""

    def __init__(self, client: sp_core.SpCoreClient, db) -> None:
        self._client, self._db, self._point = client, db, None

    @property
    def page_size(self) -> int:
        return self._client.page_size

    async def _settle(self) -> None:
        if self._point is not None and self._point.is_active:
            await self._point.commit()
        self._point = await self._db.begin_nested()

    async def catalog(self) -> dict:
        await self._settle()
        return await self._client.catalog()

    async def get(self, path: str, params=None) -> dict:
        await self._settle()
        return await self._client.get(path, params)

    async def crash(self) -> None:
        if self._point is not None and self._point.is_active:
            await self._point.rollback()


async def _dump(db, types: set[str]) -> dict:
    """사본(층 1)을 채점기 꼴로 — 객체는 비활성까지 전부, 선은 지금 이어진 허브 선만."""
    fresh = {"populate_existing": True}     # 수신부는 Core 문으로 고친다 — 앞서 읽은 ORM 객체를 새로 채운다
    objs = (await db.execute(select(OntoObject).where(
        OntoObject.type_slug.in_(types), OntoObject.source == SOURCE_HUB).execution_options(**fresh))).scalars().all()
    rels = (await db.execute(select(OntoRelation).where(
        OntoRelation.src_type.in_(types), OntoRelation.source == SOURCE_HUB, OntoRelation.deleted.is_(False))
        .execution_options(**fresh))).scalars().all()
    return {"objects": [{"type": o.type_slug, "key": o.key, "label": o.label, "status": o.status,
                         "active": not o.deleted, "properties": o.properties or {}} for o in objs],
            "relations": [{"src_type": r.src_type, "src": r.src_key, "relation": r.relation,
                           "dst": r.dst_key, "dst_type": r.dst_type} for r in rels]}


async def _browse(db, type_slug: str, key: str) -> dict:
    """보기 API(객체 하나)가 내는 것 — 화면 · MCP 가 같은 길을 읽는다."""
    db.expire_all()                         # 수신부는 Core 문으로 고친다 — 보기가 읽을 객체를 새로 채운다
    res = await onto_routes.ontology_object(type_slug=type_slug, key=key, _user=None, db=db)
    return json.loads(res.body)["data"]


async def _interface_ends(db, step: int) -> list[str]:
    """§8.1 6단계 — 검사처 P-1X→K-1 이 공급사 쪽 · 공장 쪽 레코드에 하나씩. 들어온 선도 그 타입의 것만."""
    bad: list[str] = []
    out = sorted((e["type"], e["key"], e["label"]) for e in (await _browse(db, "part", "P-1X"))["out"]
                 if e["relation"] == "inspected_by")
    want = [("plant", "K-1", "구미 검사동"), ("vendor", "K-1", "공용검사소")]
    if out != want:
        bad.append(f"{step}단계 — P-1X 의 검사처가 {out}(기대 {want})")
    for t in ("vendor", "plant"):
        inc = [(e["type"], e["key"]) for e in (await _browse(db, t, "K-1"))["in"] if e["relation"] == "inspected_by"]
        if inc != [("part", "P-1X")]:
            bad.append(f"{step}단계 — {t} K-1 에 들어온 검사처가 {inc}(기대 P-1X 하나 — 다른 타입의 K-1 선이 섞이면 안 된다)")
    return bad


@_aio
async def test_the_receiver_passes_all_eleven_testbed_steps(db, tmp_path):
    srv = subprocess.Popen([sys.executable, "-I", "-B", str(KIT / "testbed" / "fake_sp.py"), "--port", "0", "--quiet"],
                           stdout=subprocess.PIPE, text=True, cwd=str(tmp_path))
    client = None
    try:
        port = int(srv.stdout.readline().strip().split("=")[1])
        base = f"http://127.0.0.1:{port}"
        client = sp_core.SpCoreClient(base + "/api", "test-token", retry_waits=(0.0, 0.0))
        types: set[str] = set()
        failures: list[str] = []
        # §8.1 — 사람이 이은 연결 하나(SP 에 없는 P-2–V-4). 받기는 허브 선만 끊고 정리한다.
        human = OntoRelation(relation="supplied_by", src_type="part", src_key="P-2", dst_type="vendor", dst_key="V-4",
                             source=SOURCE_SELF, properties={"note": "사람이 이음"}, deleted=False)
        db.add(human)
        # 규칙 17 · 사용자 결정 11-30 「합침과 같게 — 알리고 사람이 옮긴다」 — 9단계에서 plant 가 site 로 옮겨져도 사람이 이은 연결은
        #   그대로 plant 를 가리킨다(받기는 허브 선만 옮긴다).
        # 허브에 없는 선이어야 한다 — 허브도 같은 다섯 칸(made_at P-2→PL-1)을 보내면 그 행은 허브 선이 된다(받기가 덮는다)
        made = OntoRelation(relation="inspected_by", src_type="part", src_key="P-2", dst_type="plant", dst_key="PL-1",
                            source=SOURCE_SELF, properties={"note": "사람이 이음"}, deleted=False)
        db.add(made)
        await db.flush()
        human_id, made_id = human.id, made.id
        for _ in range(11):
            info = _post(base + "/_step")
            if info["step"] == 10:
                # 정의 판이 바뀐 직후 끊김 — 받다 끊겨 마지막 굳힘(허브를 부르기 전) 뒤의 것을 잃어도 비운 기준 시각은 남아야 한다
                #   (규칙 12 · §5.1-2 「비운 것은 받기 전에 저장한다」). 끝에 저장하는 구현은 여기서 비우기를 잃고 11단계가 증분만 받는다
                cut = _SavepointBeforeCall(client, db)
                got = await sp_core.sync_all(db, cut, full=info.get("run") == "처음부터")
                await cut.crash()
                held = [(s.type_slug, s.objects_as_of, s.relations_as_of) for s in (await db.execute(
                    select(OntoSyncState).where(OntoSyncState.type_slug.in_(types))
                    .execution_options(populate_existing=True))).scalars()
                        if s.objects_as_of or s.relations_as_of]
                if held:
                    failures.append(f"10단계 — 판이 바뀐 뒤 끊긴 받기가 비운 기준 시각을 받기 전에 저장하지 않았다(남은 것 {held})")
            else:
                got = await sp_core.sync_all(db, client, full=info.get("run") == "처음부터")
            types.update(got.get("opened") or [])
            dump = tmp_path / f"state_{info['step']}.json"
            dump.write_text(json.dumps(await _dump(db, types), ensure_ascii=False))
            graded = subprocess.run([sys.executable, "-I", "-B", str(KIT / "testbed" / "compare.py"),
                                     "--dump", str(dump), "--server", base], capture_output=True, text=True)
            want = EXPECT.get(info.get("expect_status"), info.get("expect_status"))
            if graded.returncode != 0 or got.get("result") != want:
                failures.append(f"{info['step']}단계 {info.get('title')} — 결과 {got.get('result')}(기대 {want}) · "
                                f"사유 {got.get('problems')} · 채점 끝값 {graded.returncode}\n"
                                + (graded.stdout + graded.stderr)[-1500:])
            mine = (await db.execute(select(OntoRelation).where(OntoRelation.id == human_id)
                                     .execution_options(populate_existing=True))).scalar_one_or_none()
            if mine is None or mine.deleted or mine.source != SOURCE_SELF or mine.properties != {"note": "사람이 이음"}:
                failures.append(f"{info['step']}단계 — 사람이 이은 연결 P-2–V-4 를 받기가 끊거나 바꿨다"
                                f"({None if mine is None else (mine.deleted, mine.source, mine.properties)})")
            if [n for n in got.get("notes") or [] if "연동 키트" in n]:
                failures.append(f"{info['step']}단계 — 시험장이 이 키트의 판({sp_core.KIT_VERSION})을 내는데 새 키트 알림을 적었다")
            if info["step"] in (6, 8):         # 8단계는 정리를 멈췄으니 6단계 뒤와 같아야 한다
                failures += await _interface_ends(db, info["step"])
            if info["step"] == 11:             # §8.1 11 — 보기(화면 · API · MCP 가 읽는 길)에 새로 공개된 칸의 기존 값이 보인다
                shown = {k: (((await _browse(db, "part", k))["object"] or {}).get("properties") or {}).get("material")
                         for k in ("P-2", "P-1X")}
                if shown != {"P-2": "황동", "P-1X": "강"}:
                    failures.append(f"11단계 — 보기의 부품 재질이 {shown}(기대 P-2 황동 · P-1X 강 — 새로 공개된 칸의 기존 값)")
        mine = (await db.execute(select(OntoRelation).where(OntoRelation.id == made_id)
                                 .execution_options(populate_existing=True))).scalar_one_or_none()
        if mine is None or mine.deleted or (mine.dst_type, mine.dst_key) != ("plant", "PL-1"):
            failures.append(f"9단계 — 사람이 이은 연결 P-2 검사처→plant PL-1 을 받기가 옮기거나 끊었다"
                            f"({None if mine is None else (mine.deleted, mine.dst_type, mine.dst_key)})")
        rows = {(o.type_slug, o.key): o for o in (await db.execute(select(OntoObject).where(
            OntoObject.type_slug.in_(["plant", "site"]), OntoObject.key.in_(["PL-1", "K-1"]))
            .execution_options(populate_existing=True))).scalars()}
        for key in ("PL-1", "K-1"):
            old, new = rows.get(("plant", key)), rows.get(("site", key))
            if old is None or not old.deleted or old.moved_to != "site" or new is None or new.deleted:
                failures.append(f"9단계 — plant {key} 가 비활성 · moved_to site 이고 site 에 같은 key 가 살아 있어야 한다"
                                f"(plant {None if old is None else (old.deleted, old.moved_to)} · "
                                f"site {None if new is None else new.deleted})")
        shown = [(e["type"], e["key"], e["source"]) for e in (await _browse(db, "part", "P-2"))["out"]
                 if e["relation"] == "supplied_by"]
        if ("vendor", "V-4", SOURCE_SELF) not in shown:
            failures.append(f"보기에 사람이 이은 연결이 안 보인다 — P-2 의 공급처 {shown}")
        assert not failures, "\n\n".join(failures)
    finally:
        await db.rollback()
        srv.terminate()
        srv.wait(timeout=10)
        if client is not None:
            await client.close()


# 시험장 서버를 카탈로그의 `kit_version` 만 바꿔 띄운다 — fake_sp.py 는 그 값을 인자로 받지 않는다(키트 2026-12-06 이 `World(kit_version=…)`
# 로 두라고 한다). 서브모듈은 하위 프로세스 안에서만 import 한다(`test_external_boundary.py`)
_LAUNCH = ("import sys, threading\n"
           "sys.path.insert(0, sys.argv[1])\n"
           "import fake_sp\n"
           "world = fake_sp.World(kit_version=sys.argv[2])\n"
           "handler = type('H', (fake_sp.Handler,), {'world': world, 'lock': threading.Lock(), 'quiet': True})\n"
           "server = fake_sp.ThreadingHTTPServer(('127.0.0.1', 0), handler)\n"
           "print(f'PORT={server.server_address[1]}', flush=True)\n"
           "server.serve_forever()\n")


@_aio
@pytest.mark.parametrize("offered", ["2099-01-01", "same", "unknown"])
async def test_the_receiver_notes_a_newer_kit_the_testbed_hands_out(db, tmp_path, offered):
    """키트 2026-12-06 — 시험장의 카탈로그도 `kit_version` 을 낸다. `World(kit_version="2099-01-01")` 처럼 새 판으로 두면 받기가 실행
    알림에 한 줄 적고 그대로 받는다(1단계 결과 · 채점 끝값 그대로 — 받기는 막지 않는다). 이 키트의 판이면 적지 않는다. 공개 측이 키트 판을
    못 읽어 "unknown" 을 내면 날짜 꼴이 아니라 적지 않는다(사용자 결정 12-12 Q4)."""
    version = offered if offered != "same" else sp_core.KIT_VERSION
    srv = subprocess.Popen([sys.executable, "-I", "-B", "-c", _LAUNCH, str(KIT / "testbed"), version],
                           stdout=subprocess.PIPE, text=True, cwd=str(tmp_path))
    client = None
    try:
        port = int(srv.stdout.readline().strip().split("=")[1])
        base = f"http://127.0.0.1:{port}"
        client = sp_core.SpCoreClient(base + "/api", "test-token", retry_waits=(0.0, 0.0))
        info = _post(base + "/_step")
        got = await sp_core.sync_all(db, client, full=info.get("run") == "처음부터")
        dump = tmp_path / "state_1.json"
        dump.write_text(json.dumps(await _dump(db, set(got.get("opened") or [])), ensure_ascii=False))
        graded = subprocess.run([sys.executable, "-I", "-B", str(KIT / "testbed" / "compare.py"),
                                 "--dump", str(dump), "--server", base], capture_output=True, text=True)
        want = EXPECT.get(info.get("expect_status"), info.get("expect_status"))
        assert graded.returncode == 0 and got.get("result") == want, (got.get("result"), want, graded.stdout[-800:])
        said = [n for n in got.get("notes") or [] if "연동 키트" in n]
        if offered in ("same", "unknown"):
            assert said == [], got.get("notes")
        else:
            assert len(said) == 1 and "2099-01-01 판" in said[0] and f"「{sp_core.KIT_VERSION} 판에서 올릴 때」" in said[0], said
    finally:
        await db.rollback()
        srv.terminate()
        srv.wait(timeout=10)
        if client is not None:
            await client.close()
