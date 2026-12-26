# 단위계가 다른 리포트(GPa · Pa · ms)를 함께 내보내고 · 거르고 · 견줄 때 응력이 MPa, 변위가 mm, 피크 시각이 초로 맞는지 잰다
"""리포트 하나의 값은 그 리포트의 단위계 그대로 두고(`stress_unit` 이 말한다), 여러 리포트를 한 잣대로 보는 자리에서만 옮긴다."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx  # noqa: E402
import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
import ulid  # noqa: E402
from httpx import ASGITransport  # noqa: E402
from sqlalchemy import delete  # noqa: E402

from app.config import settings  # noqa: E402
from app.database import SessionLocal, engine  # noqa: E402
from app.models import ImpactCase, ImpactReport, Session, User  # noqa: E402
from app.modules.analysis.ndjson import iter_ndjson_lines  # noqa: E402
from app.modules.campaigns.analysis import in_common_units  # noqa: E402
from app.reports.headline import to_common, worst_mpa  # noqa: E402

API = "/api/v1"
_aio = pytest.mark.asyncio(loop_scope="session")
#            단위계        응력       변위    시각   → 넷 다 300 MPa · 2 mm · 0.5 ms
SAME = {"ton-mm-s": (300.0, 2.0, 5e-4), "g-mm-ms": (300.0, 2.0, 0.5), "kg-mm-ms": (0.3, 2.0, 0.5), "SI": (3.0e8, 0.002, 5e-4)}


def _facts(uid, stress, disp, at):
    rep = SimpleNamespace(id="R", kind="sphere", label="r", parts=[{"part_id": 1, "name": "PCB"}], findings=[], project_name=None, test_dir=None,
                          created_at=datetime(2026, 12, 26, tzinfo=timezone.utc), summary={"unit_system": {"id": uid, "detected": True}}, sim_params=None)
    case = SimpleNamespace(case_key="c", identity={}, parts_metrics={"1": {"peak_stress": stress, "time_of_peak_stress": at, "min_principal": -stress, "peak_disp": disp, "peak_g": 5000, "peak_strain": 0.01}})
    run, *facts = map(json.loads, iter_ndjson_lines(rep, [case]))
    assert (run["units"]["stress"], run["units"]["disp"]) == ("MPa", "mm")
    return {f["quantity"]: f["value"] for f in facts} | {"at": facts[0]["at_time"]}


@pytest.mark.parametrize("uid", SAME)
def test_the_export_writes_the_units_its_table_states(uid):
    got = _facts(uid, *SAME[uid])
    assert (got["stress"], got["min_principal_stress"], got["disp"]) == (pytest.approx(300), pytest.approx(-300), pytest.approx(2)), uid
    assert got["at"] == pytest.approx(5e-4) and (got["g"], got["strain"]) == (5000, 0.01), "가속도와 변형률은 단위계를 타지 않는다"


def test_a_megapascal_report_is_exported_as_it_was():
    got = _facts("ton-mm-s", 300, 2, 0)
    assert (repr(got["stress"]), repr(got["at"])) == ("300", "0"), "바꿀 것이 없는 값은 꼴도 그대로다"


@pytest.mark.parametrize("uid", SAME)
def test_campaign_tables_read_every_report_in_the_same_units(uid):
    stress, disp, at = SAME[uid]
    row = in_common_units({"1": {"peak_stress": stress, "peak_disp": disp, "peak_g": 9.0, "time_of_peak_g": at}, "2": None}, to_common({"unit_system": {"id": uid}}, None))
    assert row["1"] == {"peak_stress": pytest.approx(300), "peak_disp": pytest.approx(2), "peak_g": 9.0, "time_of_peak_g": pytest.approx(5e-4)} and row["2"] is None


def test_the_worst_stress_of_a_row():
    row = lambda uid, v: SimpleNamespace(worst_stress=v, summary={"unit_system": {"id": uid}}, sim_params=None)
    assert [worst_mpa(row(u, SAME[u][0])) for u in SAME] == [pytest.approx(300)] * 4 and worst_mpa(row("SI", None)) is None


@pytest_asyncio.fixture(loop_scope="session")
async def client():
    await engine.dispose()
    try:
        async with SessionLocal() as s:
            await s.execute(delete(User).where(User.id == -1))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"DB unavailable: {exc}")
    from app.main import create_app

    prev, settings.ratelimit_enabled = settings.ratelimit_enabled, False
    async with httpx.AsyncClient(transport=ASGITransport(app=create_app()), base_url="http://test", timeout=60) as c:
        yield c
    settings.ratelimit_enabled = prev


@_aio
async def test_search_and_single_reports_say_and_use_the_right_unit(client):
    from app.shared import security

    sid, rid = ulid.new().str, {u: ulid.new().str for u in ("ton-mm-s", "kg-mm-ms", "SI", "old")}
    worst = {"ton-mm-s": 300.0, "kg-mm-ms": 0.9, "SI": 2.0e8, "old": 500.0}          # MPa 로 300 · 900 · 200 · 500(단위계가 적혀 있지 않다)
    async with SessionLocal() as s:
        u = User(email=f"units_{ulid.new().str.lower()}@test.local", password_hash="x", display_name="단위", is_active=True)
        s.add(u)
        await s.flush()
        s.add(Session(id=sid, user_id=u.id, name="r", storage_path=f"x/{sid}", visibility="private"))
        await s.flush()
        for uid, i in rid.items():      # SI 는 옛 자리(sim_params)에만 적힌 리포트로 둔다
            s.add(ImpactReport(id=i, session_id=sid, user_id=u.id, kind="sphere", n_cases=1, worst_stress=worst[uid], parts=[{"part_id": 1, "name": "PCB"}],
                               summary=None if uid == "old" else {} if uid == "SI" else {"unit_system": {"id": uid, "detected": True}},
                               sim_params={"unit_system": "SI"} if uid == "SI" else None))
        await s.flush()
        for uid, i in rid.items():
            s.add(ImpactCase(report_id=i, case_key="c", identity={}, max_stress=worst[uid], parts_metrics={"1": {"peak_stress": worst[uid]}}))
        await s.commit()
        await s.refresh(u)
        h = {"Authorization": f"Bearer {security.create_access_token(u.id)}"}
    try:
        async def ask(**q):
            r = await client.get(f"{API}/reports", params={"sort": "worst_stress", **q}, headers=h)
            assert r.status_code == 200, r.text
            d = r.json()["data"]
            return [next(k for k, v in rid.items() if v == x["id"]) for x in (d["items"] if isinstance(d, dict) else d)]
        assert await ask() == ["kg-mm-ms", "old", "ton-mm-s", "SI"], "MPa 로 큰 차례여야 한다"
        assert await ask(min_worst_stress=400) == ["kg-mm-ms", "old"], "하한 400 MPa 는 0.9 GPa 를 고르고 2e8 Pa(200 MPa)는 거른다"
        for uid, want in (("ton-mm-s", "MPa"), ("kg-mm-ms", "GPa"), ("SI", "Pa"), ("old", "MPa")):
            for path in ("", "/parts", "/directional"):
                got = (await client.get(f"{API}/reports/{rid[uid]}{path}", headers=h)).json()["data"]
                assert got["stress_unit"] == want, (uid, path)
            assert got["directions"][0]["worst_stress"]["value"] == worst[uid], "리포트 하나의 값은 제 단위 그대로다"
    finally:
        await client.delete(f"{API}/sessions/{sid}", headers=h)
        async with SessionLocal() as s:
            await s.execute(delete(User).where(User.id == u.id))
            await s.commit()
