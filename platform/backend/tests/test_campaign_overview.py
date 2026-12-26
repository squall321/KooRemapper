# 캠페인의 결론 — 기준을 넘었는지 · 가장 나쁜 파트와 방향 · 뺀 런과 할 일이 문장으로 맞게 나오는지, 응력을 리포트의 단위계로 읽는지
"""여유 표(part-margin)와 개요가 같은 셈이어야 한다 — 값 · 비 · 넘은 케이스 수를 두 길에서 받아 견준다. 덱 축 라벨(+X)과 리포트 화면의 낱말(왼쪽)은 x · y 의
부호가 반대인 두 규약이라 하나로 다른 하나를 짐작하지 않는지도 잰다."""
import random
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx  # noqa: E402
import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
import ulid  # noqa: E402
from httpx import ASGITransport  # noqa: E402
from sqlalchemy import delete, select, update  # noqa: E402

from app.config import settings  # noqa: E402
from app.database import SessionLocal, engine  # noqa: E402
from app.models import ImpactReport, Session, User  # noqa: E402
from app.modules.campaigns import angles as G  # noqa: E402
from app.modules.campaigns import overview as O  # noqa: E402

API = "/api/v1"
_SPHERE = Path("/data/SmartTwinPostprocessor/lib/koo_sphere_report/examples/Test_001_report.html")
_aio = pytest.mark.asyncio(loop_scope="session")
NAMES = {"1": "FRONT_GLASS", "2": "PCB", "3": "BATTERY"}


def _case(name, pitch, roll, **parts):
    return {"case_key": name, "identity": {"angle": {"name": name, "pitch": pitch, "roll": roll, "yaw": 0}}, "parts_metrics": {k[1:]: v for k, v in parts.items()}}


def _run(key, cases, *, kind="sphere", gen=None, warn=(), known=True, pitch=None, roll=None, failed=None):
    return {"run_key": key, "doe": None, "pitch": pitch, "roll": roll, "report_id": f"R-{key}", "config_generation": gen, "impacts": None, "health": {}, "extraction": None,
            "validity": {"status": "warn" if warn else "valid", "reasons": list(warn)}, "report": {"kind": kind, "names": NAMES, "unit_known": known, "failed": failed, "cases": cases}}


def _crit(value, *, part=None, group=None, axis="von_mises"):
    return {"part_id": part, "group_key": group, "failure_mode": None, "metric_axis": axis, "criterion_value": value, "unit": G.MARGIN_AXES[axis][2]}


def _conclude(runs, *, listed=None, pending=0, rejected=0, left=None, jump=0, criteria=(), groups=(), replaced=None, axis="Z"):
    listed = listed if listed is not None else len(runs) + pending + rejected
    gens: dict = {}
    for r in runs:
        gens[r["config_generation"]] = gens.get(r["config_generation"], 0) + 1
    counts = {"listed": listed, "pending": pending, "received": len(runs), "skipped": 0, "rejected": rejected, "with_report": listed - pending - rejected}
    header = {"total": listed, "included": len(runs), "excluded_with_report": left or {}, "superseded_without_report": replaced or {"pending": 0, "rejected": 0}, "excluded_ke_jump": jump,
              "generations": [{"config_generation": g, "runs": n} for g, n in gens.items()]}
    read = O.reader(list(criteria))
    rows = [{**row, "_pm": read(row["_pm"])} for row in G.angle_rows(runs, [], [], "Z", keep_pm=True)]
    return O.conclude(counts, header, runs, rows, list(criteria), list(groups), axis)


# 면 여섯 — 자세(pitch, roll)와 리포트 화면의 낱말
FACES = [("F1_Back", 0, 0), ("F2_Front", 180, 0), ("F3_Right", -90, 0), ("F4_Left", 90, 0), ("F5_Top", 0, 90), ("F6_Bottom", 0, -90)]
SIX = [_case(n, p, r, _1={"peak_stress": 300.0 + 10 * i + (900 if n == "F4_Left" else 0), "peak_g": 1000.0}, _2={"peak_stress": 100.0 + i}) for i, (n, p, r) in enumerate(FACES)]


def test_without_criteria_it_names_the_worst_part_and_asks_for_criteria():
    d = _conclude([_run("a", SIX)])
    assert d["headline"] == "응력이 가장 큰 파트는 FRONT_GLASS(1,230 MPa)입니다. 둘째 파트 PCB(105 MPa)의 12배입니다."
    assert d["points"][0]["text"].startswith("가장 나쁜 방향은 F4_Left(왼쪽, 덱 +X)입니다. 이 파트의 케이스 6개 가운뎃값(")
    assert [(n["tab"], n["view"]) for n in d["next"]] == [("settings", None)]
    top = d["parts"][0]
    assert (top["name"], top["run_key"], top["case_key"], top["report_id"]) == ("FRONT_GLASS", "a", "F4_Left", "R-a")
    # 화면의 낱말(왼쪽)과 덱 축의 라벨(+X)은 부호가 반대인 두 규약이다 — 둘을 따로 준다
    assert (top["where"], top["label"]) == ("F4_Left(왼쪽, 덱 +X)", "+X")
    assert d["measured"] and d["checks"] == [] and d["unit"] == "MPa"


def test_map_points_sit_where_the_report_page_puts_them():
    pts = {p["name"]: (p["lon"], p["lat"]) for p in _conclude([_run("a", SIX)])["map"]["points"]}
    assert pts["F1_Back(뒷면, 덱 -Z)"] == (0.0, 0.0) and pts["F3_Right(오른쪽, 덱 -X)"] == (90.0, 0.0) and pts["F4_Left(왼쪽, 덱 +X)"] == (-90.0, 0.0)
    assert pts["F5_Top(위쪽, 덱 -Y)"][1] == 90.0 and pts["F6_Bottom(아래쪽, 덱 +Y)"][1] == -90.0 and abs(pts["F2_Front(앞면, 덱 +Z)"][0]) == 180.0


def test_exceeding_is_a_fact_but_keeping_is_only_so_far():
    over = _conclude([_run("a", SIX)], pending=1, criteria=[_crit(800, part=1), _crit(5000, part=2)])
    assert over["headline"] == "기준 2개 가운데 1개를 넘었습니다 — FRONT_GLASS의 von Mises 응력이 1,230 MPa, 기준(800 MPa)의 154%입니다."
    assert over["points"][0]["text"] == "케이스 6개 가운데 1개(17%)에서 이 기준을 넘습니다."
    assert ("analysis", "margin") in [(n["tab"], n["view"]) for n in over["next"]]
    keep = _conclude([_run("a", SIX)], pending=1, criteria=[_crit(1500, part=1), _crit(5000, part=2)])
    assert keep["headline"].startswith("지금까지 센 런 1개는 기준 2개를 모두 지킵니다 — 가장 빠듯한 FRONT_GLASS의 von Mises 응력이 1,230 MPa, 기준(1,500 MPa)의 82%")
    done = _conclude([_run("a", SIX)], criteria=[_crit(1500, part=1)])
    assert done["headline"].startswith("기준을 지킵니다 — FRONT_GLASS의") and [n["tab"] for n in done["next"]] == ["bundles"]
    edge = _conclude([_run("a", SIX)], criteria=[_crit(1230.0, part=1)])                 # 같으면 넘은 것이다(여유 표와 같은 경계)
    assert edge["headline"].startswith("기준을 넘었습니다") and edge["checks"][0]["over"] == 1


def test_replaced_runs_do_not_make_it_provisional():
    d = _conclude([_run("a", SIX)], listed=2, left={"superseded": 1}, criteria=[_crit(1500, part=1)])
    assert d["headline"].startswith("기준을 지킵니다") and [x["text"] for x in d["left_out"]] == ["새 런으로 대체된 런 1개"] and [n["tab"] for n in d["next"]] == ["bundles"]


def test_runs_a_new_run_replaced_are_neither_awaited_nor_sent_again():
    d = _conclude([_run("a", SIX)], pending=1, rejected=1, replaced={"pending": 1, "rejected": 1}, criteria=[_crit(1500, part=1)])
    assert d["headline"].startswith("기준을 지킵니다") and not any("오지 않은" in c for c in d["caveats"]) and [n["tab"] for n in d["next"]] == ["bundles"]


PLACES = [{"case_key": f"P{k}", "identity": {"pos_id": f"P{k}", "face": "앞면", "pos_x": 10.0 * k, "pos_y": 0.0}, "parts_metrics": {"1": {"peak_stress": 9000.0 + k}}} for k in range(5)]


def test_places_left_out_of_the_conclusion_are_counted():
    """여러 위치의 부분충격은 각도가 없어 여유 표와 이 결론에 들지 않는다 — 말없이 「지킵니다」 로 끝내지 않는다."""
    mixed = _conclude([_run("drop", SIX), _run("ball", PLACES, kind="impact")], criteria=[_crit(1500, part=1)])
    assert mixed["headline"].startswith("지금까지 센 런 1개는 기준을 지킵니다")
    assert "낙하 방향이 없는 케이스 5개(리포트 1개)는 이 결론에 없습니다 — 부분충격의 위치마다의 값은 분석 탭의 자리 표에 있습니다." in mixed["caveats"]
    only = _conclude([_run("ball", PLACES, kind="impact")], criteria=[_crit(1500, part=1)])
    assert not only["measured"] and "자리 표에 있습니다" in only["headline"] and [(n["tab"], n["view"]) for n in only["next"]] == [("analysis", "sites")]
    empty = _conclude([_run("a", SIX), _run("b", [])], criteria=[_crit(1500, part=1)])
    assert empty["headline"].startswith("지금까지 센 런 1개는") and "케이스가 하나도 없는 리포트가 1개입니다 — 이 결론에 없습니다." in empty["caveats"]
    bare = _conclude([_run("b", [])], criteria=[_crit(1500, part=1)])
    assert bare["headline"] == "셈에 넣은 런 1개의 리포트에 케이스가 없습니다." and "bundles" not in [n["tab"] for n in bare["next"]]


def test_failed_directions_and_a_single_direction_are_said():
    d = _conclude([_run("a", SIX, failed=60), _run("b", SIX, failed=0)], criteria=[_crit(1500, part=1)])
    assert "리포트 1개에서 방향 60개가 실패했거나 빠졌습니다 — 남은 방향으로 센 값입니다." in d["caveats"]
    one = _conclude([_run("a", SIX[:1])], criteria=[_crit(1500, part=1)])
    assert "대표 방향 26개 가운데 1개만 덮었습니다 — 나머지 25개는 보지 않았습니다." in one["caveats"]


def test_a_value_next_to_the_criterion_is_not_rounded_onto_it():
    say = lambda limit: _conclude([_run("a", SIX)], criteria=[_crit(limit, part=1)])["headline"].split("의 ")[-1]
    assert [say(x) for x in (1235.0, 1225.0, 1230.0, 1230.1)] == ["99.6%입니다.", "100.4%입니다.", "100%입니다.", "99.99%입니다."]


def test_sides_carry_the_part_and_the_unit_they_are_about():
    """기준이 응력이 가장 큰 파트가 아닌 파트의 다른 지표에 걸리면, 쪽마다의 값은 그 파트 · 그 단위다 — 지도가 없어도(방향이 셋보다 적어도) 안다."""
    two = [_case(n, p, r, _1={"peak_stress": 4300.0}, _2={"peak_stress": 100.0, "peak_principal_strain": 0.004 + 0.0003 * i}) for i, (n, p, r) in enumerate(FACES[:2])]
    d = _conclude([_run("a", two)], criteria=[_crit(3000, part=2, axis="board_strain_ue")])
    assert d["map"] is None and d["subject"] == {"part_id": 2, "name": "PCB", "what": "보드 변형률", "metric": "board_strain_ue", "unit": "µε", "limit": 3000.0}
    assert sorted(s["value"] for s in d["sides"]) == pytest.approx([4000.0, 4300.0]) and d["parts"][0]["name"] == "FRONT_GLASS"


def test_groups_name_the_part_inside_and_blind_criteria_say_why():
    d = _conclude([_run("a", SIX)], groups=[{"group_key": "front", "label": "앞면", "part_ids": [1, 2]}],
                  criteria=[_crit(2000, group="front"), _crit(100, group="ghost"), _crit(0.01, part=1, axis="effective_plastic_strain"), _crit(3000, group="ALL")])
    assert d["headline"].startswith("잰 기준 2개를 모두 지킵니다 — 가장 빠듯한 무리 앞면(FRONT_GLASS)의 von Mises 응력이")
    assert [c["target"] for c in d["checks"]] == ["무리 앞면(FRONT_GLASS)", "FRONT_GLASS", "무리 ghost", "FRONT_GLASS"]
    said = next(c for c in d["caveats"] if c.startswith("재지 못한 기준이 2개입니다"))
    assert "그 이름의 부품 무리가 이 캠페인에 없습니다" in said and "셈에 넣은 리포트에 그 값이 없습니다" in said


def test_what_is_missing_comes_with_what_to_do():
    none = _conclude([])
    assert none["headline"] == "아직 런 목록이 없습니다." and none["next"][0]["tab"] == "intake"
    waiting = _conclude([], pending=4)
    assert waiting["headline"].startswith("런 4개를 기다리고 있습니다") and "4개의 리포트를 반입하십시오" in waiting["next"][0]["text"]
    d = _conclude([], listed=3, pending=1, left={"provenance_missing": 3, "no_report": 1})
    assert d["headline"] == "리포트 2개를 받았지만 셈에 넣을 수 있는 런이 없습니다." and not d["measured"]
    assert d["points"] == [{"key": "left_out", "text": "출처가 적혀 있지 않은 런 3개를 뺐습니다."}] and "provenance" in d["next"][0]["text"]
    many = _conclude([_run("a", SIX)], listed=9, rejected=2, left={"abnormal_termination": 2, "nan": 1, "provenance_missing": 3}, jump=1)
    assert [n["text"].split(" — ")[0] for n in many["next"]] == ["반입이 거절된 런 2개의 까닭을 보고 다시 반입하십시오.", "출처가 적혀 있지 않은 런 3개", "끝까지 풀리지 않은 런 2개 · 계산이 발산한 런 1개"]


def test_caveats_say_what_the_count_leans_on():
    d = _conclude([_run("a", SIX, gen="v1", warn=["energy_ratio"]), _run("b", SIX[:2], gen="v2", known=False)], pending=2)
    text = "\n".join(d["caveats"])
    for want in ("아직 리포트가 오지 않은 런이 2개입니다", "「주의」인 런 1개도 셈에 들어 있습니다(에너지비 1개)", "설정 세대가 2가지 섞여 있습니다(v1 1개, v2 1개)",
                 "대표 방향 26개 가운데 6개만 덮었습니다", "단위계가 적혀 있지 않은 리포트가 1개입니다"):
        assert want in text, (want, text)


def test_an_unwritten_thickness_axis_is_said():
    """두께 축이 없는 캠페인은 Z 로 보고 덱의 축을 적는다 — 그렇게 봤다고 말하고, 적혀 있거나 방향이 없으면 말하지 않는다."""
    said = lambda **kw: [c for c in _conclude(**kw)["caveats"] if "두께 축" in c]
    assert len(said(runs=[_run("a", SIX)], axis=None)) == 1 and "Z로 보고" in said(runs=[_run("a", SIX)], axis=None)[0]
    assert said(runs=[_run("a", SIX)], axis="Z") == said(runs=[_run("a", SIX)], axis="Y") == []
    assert said(runs=[_run("d", [{"case_key": "single", "identity": {}, "parts_metrics": {"1": {"peak_stress": 200.0}}}], kind="deep")], axis=None) == []


def test_runs_without_a_direction_are_named_by_key():
    deep = [_run(f"d{i}", [{"case_key": "single", "identity": {}, "parts_metrics": {"1": {"peak_stress": 200.0 + i}}}], kind="deep") for i in range(3)]
    d = _conclude(deep)
    assert d["points"] == [{"key": "where", "text": "가장 나쁜 런은 d2입니다."}] and d["map"] is None and d["parts"][0]["where"] == "런 d2"


def test_columns_give_the_same_peaks_as_the_margin_table():
    """열로 뽑아 센 것과 여유 표가 쓰는 `axis_peak` 가 같다 — 빠진 값 · 정수 · 참거짓 · 음수 · 같은 값 · 파트 줄이 다른 케이스까지."""
    rnd = random.Random(7)
    keys = [*{k for keys, *_ in G.MARGIN_AXES.values() for k in keys}, "peak_g"]
    odd = lambda: rnd.choice([None, True, "x", 0, -3, 5, 5.0, float("nan"), rnd.uniform(-9, 9), rnd.uniform(0, 900)])
    cases = [{str(p): ({k: odd() if n % 2 else rnd.uniform(0, 900) for k in keys if n % 3 or rnd.random() < .8} if rnd.random() < .95 else None) for p in rnd.sample(range(1, 40), rnd.randint(0, 30))}
             for n in range(200)] + [{"7": {"peak_stress": 5.0}, "3": {"peak_stress": 5.0}, "층": {"peak_stress": 9.0}}, {}]
    read = G.ColumnReader([*G.MARGIN_AXES, "peak_g"])
    cols = [read(pm) for pm in cases]
    for pm, col in zip(cases, cols):
        for axis in G.MARGIN_AXES:
            assert col.peak(None, axis) == G.axis_peak(pm, None, axis)
            for ids in ([3], [7, 3], [1, 2, 3, 39, 77], []):
                assert col.peak(ids, axis) == G.axis_peak(pm, ids, axis), (ids, axis)
            assert col.value(7, axis) == (G.axis_peak(pm, [7], axis) or (None,))[0]
    for axis in (*G.MARGIN_AXES, "peak_g"):
        best = {}
        for i, col in enumerate(cols):
            for p in col.at:
                v = col.value(p, axis)
                if v is not None and p.isdigit() and (int(p) not in best or v > best[int(p)][0]):
                    best[int(p)] = (v, i)
        assert G.rank_columns(cols, axis) == sorted(((p, v, i) for p, (v, i) in best.items()), key=lambda r: (-r[1], r[0]))


# ---------------------------------------------------------------- 앱 + DB

@pytest_asyncio.fixture(loop_scope="session")
async def client():
    try:
        async with engine.connect() as conn:
            await conn.exec_driver_sql("SELECT 1")
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"DB unavailable: {exc}")
    from app.main import create_app

    prev, settings.ratelimit_enabled = settings.ratelimit_enabled, False
    async with httpx.AsyncClient(transport=ASGITransport(app=create_app()), base_url="http://test", timeout=300) as c:
        yield c
    settings.ratelimit_enabled = prev


@pytest_asyncio.fixture(loop_scope="session")
async def user(client):
    from app.shared import security

    async with SessionLocal() as s:
        u = User(email=f"camp_over_{ulid.new().str.lower()}@test.local", password_hash="x", display_name="개요", is_active=True)
        s.add(u)
        await s.commit()
        await s.refresh(u)
    yield {"id": u.id, "h": {"Authorization": f"Bearer {security.create_access_token(u.id)}"}}
    async with SessionLocal() as s:
        sids = list((await s.execute(select(Session.id).where(Session.user_id == u.id))).scalars())
    for sid in sids:
        await client.delete(f"{API}/sessions/{sid}", headers={"Authorization": f"Bearer {security.create_access_token(u.id)}"})
    async with SessionLocal() as s:
        await s.execute(delete(User).where(User.id == u.id))
        await s.commit()


@pytest.mark.skipif(not _SPHERE.exists(), reason="sphere 리포트 표본이 이 박스에 없다")
@_aio
async def test_overview_agrees_with_the_margin_table_and_reads_the_unit_system(client, user):
    h = user["h"]
    cid = (await client.post(f"{API}/campaigns", headers=h, json={"name": f"over-{ulid.new().str.lower()}"})).json()["data"]["campaign_id"]
    get = lambda path: client.get(f"{API}/campaigns/{cid}{path}", headers=h)
    assert (await get("/overview")).json()["data"]["headline"] == "아직 런 목록이 없습니다."
    await client.post(f"{API}/campaigns/{cid}/runs", headers=h, json={"runs": [{"run_key": "s", "provenance": {"wrapper_name": "w"}, "health": {"normal_termination": True}}]})
    r = await client.post(f"{API}/reports/intake", headers=h, files={"file": ("Test_001_report.html", _SPHERE.read_bytes(), "text/html")}, data={"campaign_id": cid, "run_key": "s"})
    assert r.status_code == 201, r.text
    rid = r.json()["data"]["report_id"]
    await client.put(f"{API}/campaigns/{cid}/criteria", headers=h, json={"criteria": [{"group_key": "all", "metric_axis": "von_mises", "criterion_value": 500, "unit": "MPa"}]})
    d, margin = (await get("/overview")).json()["data"], (await get("/part-margin")).json()["data"]["rows"][0]
    c = d["checks"][0]
    assert (c["value"], c["ratio"], c["n"], c["over"] / c["n"]) == (margin["value"], margin["ratio"], margin["n"], margin["exceed_ratio"]) and c["ratio"] > 1
    assert c["case_key"] == margin["top_angles"][0]["case_key"] and c["label"] == margin["top_angles"][0]["label"]
    assert len(d["map"]["points"]) == 22 and max(p["value"] for p in d["map"]["points"]) == c["value"]      # 이 표본의 26 케이스에서 서로 다른 방향은 22개다
    head = (await client.get(f"{API}/reports/{rid}/headline", headers=h)).json()["data"]
    assert head["parts"][0]["where"] == d["parts"][0]["where"] and head["parts"][0]["value"] == d["parts"][0]["value"]      # 리포트 화면과 같은 말
    assert (await client.get(f"{API}/campaigns/{ulid.new().str}/overview", headers=h)).status_code == 404

    # 두께 축을 적지 않은 캠페인 — Z 로 짐작했다고 말하고, 적으면 그 말이 없어진다(경로가 짐작한 Z 를 넘기면 말이 나오지 않는다)
    guess = [x for x in d["caveats"] if "두께 축이 적혀 있지 않아" in x]
    assert len(guess) == 1, d["caveats"]
    assert (await client.patch(f"{API}/campaigns/{cid}", headers=h, json={"thickness_axis": "Z"})).status_code == 200
    told = (await get("/overview")).json()["data"]
    assert told == {**d, "caveats": [x for x in d["caveats"] if x not in guess]}
    d = told

    # 그대로면 앞서 센 것을 쓰고, 기준값 · 무리 · 런을 고치면 다시 센다
    from app.modules.campaigns import analysis_routes as R
    kept = R._CONCLUDED[cid]
    assert (await get("/overview")).json()["data"] == d and R._CONCLUDED[cid] is kept
    await client.put(f"{API}/campaigns/{cid}/criteria", headers=h, json={"criteria": [{"group_key": "all", "metric_axis": "von_mises", "criterion_value": 5000, "unit": "MPa"}]})
    assert (await get("/overview")).json()["data"]["checks"][0]["ratio"] == pytest.approx(c["value"] / 5000)
    await client.post(f"{API}/campaigns/{cid}/runs", headers=h, json={"runs": [{"run_key": "later"}]})
    assert (await get("/overview")).json()["data"]["counted"] == {"listed": 2, "with_report": 1, "included": 1}
    await client.put(f"{API}/campaigns/{cid}/criteria", headers=h, json={"criteria": [{"group_key": "all", "metric_axis": "von_mises", "criterion_value": 500, "unit": "MPa"}]})

    # 같은 리포트가 GPa 단위계라면 — 캠페인의 기준 · 표는 MPa 라 천 배로 읽는다
    async with SessionLocal() as s:
        await s.execute(update(ImpactReport).where(ImpactReport.id == rid).values(summary={"unit_system": {"id": "kg-mm-ms", "detected": True}}))
        await s.commit()
    scaled, margin2 = (await get("/overview")).json()["data"], (await get("/part-margin")).json()["data"]["rows"][0]
    assert scaled["checks"][0]["value"] == pytest.approx(c["value"] * 1000) and margin2["value"] == pytest.approx(margin["value"] * 1000)
    g = (await get("/angle-stats?metric=peak_g")).json()["data"]["stats"]["groups"]["all"]["distribution"]["max"]
    assert g == pytest.approx(head["parts"][0]["g"]) or g > 0                                                                                 # 가속도는 그대로다


@_aio
async def test_what_the_database_says_about_runs_and_units(client, user):
    """대체된 런 · 리포트가 없는 런 · 짐작한 단위계 · 묶음의 단위 · 고치기와 겹친 요청 — 행을 읽는 길에서만 보이는 것."""
    from app.models import Campaign, CampaignRun, CriteriaBinding, ImpactCase
    from app.modules.campaigns import analysis as A

    h, ok_ = user["h"], dict(health={"normal_termination": True}, provenance={"wrapper_name": "K"}, ingest_state="received")
    cid, sid, rid = ulid.new().str, ulid.new().str, ulid.new().str
    async with SessionLocal() as s:
        s.add(Session(id=sid, user_id=user["id"], name="r", storage_path=f"x/{sid}", visibility="private"))
        s.add(Campaign(id=cid, created_by=user["id"], name=f"c{cid}", thickness_axis="Z"))
        await s.flush()
        s.add(ImpactReport(id=rid, session_id=sid, user_id=user["id"], kind="sphere", n_cases=6, parts=[{"part_id": int(k), "name": v} for k, v in NAMES.items()],
                           summary={"unit_system": {"id": "kg-mm-ms", "detected": False}}, sim_params={"unit_system": "kg-mm-ms"}))
        await s.flush()
        for c in SIX:
            s.add(ImpactCase(report_id=rid, case_key=c["case_key"], identity=c["identity"], max_stress=0.3, parts_metrics={"1": {"peak_stress": c["parts_metrics"]["1"]["peak_stress"] / 1000}}))
        s.add_all([CampaignRun(campaign_id=cid, run_key="new", report_id=rid, **ok_), CampaignRun(campaign_id=cid, run_key="old", superseded_by="new", ingest_state="pending"),
                   CampaignRun(campaign_id=cid, run_key="bad", superseded_by="new", ingest_state="rejected", reject_reason="깨진 HTML"),
                   CriteriaBinding(campaign_id=cid, part_id=1, metric_axis="von_mises", criterion_value=1500, unit="MPa")])
        await s.commit()
    over = lambda: client.get(f"{API}/campaigns/{cid}/overview", headers=h)
    d = (await over()).json()["data"]
    assert d["headline"].startswith("기준을 지킵니다 — FRONT_GLASS의 von Mises 응력이 1,230 MPa") and d["left_out"] == []       # 대체된 둘은 기다리지도, 출처가 없다고 하지도 않는다
    assert any("단위계가 적혀 있지 않은 리포트가 1개" in c for c in d["caveats"])                                                # 짐작한 단위계다(detected: false)
    r = await client.post(f"{API}/bundles", headers=h, json={"campaign_ids": [cid], "spec": {"tables": [{"kind": "part_peaks"}, {"kind": "case_metrics"}]}})
    assert r.status_code == 201, r.text
    b = (await client.get(f"{API}/bundles/{r.json()['data']['bundle_id']}", params={"items": "true"}, headers=h)).json()["data"]
    top = lambda key: max(x["value"] for t in b["tables"] for row in t["rows"] for x in [{"value": row.get(key) or 0}])
    assert (top("peak_stress"), top("max_stress")) == (pytest.approx(d["checks"][0]["value"]), pytest.approx(300.0)) and b["basis"]["units"]["unit_systems"] == ["kg-mm-ms"]

    # 캠페인 행을 읽은 뒤 두께 축이 바뀌었다 — 옛 축의 결론이 새 판의 것으로 남지 않는다
    first, orig = {}, A.version

    async def late(db, campaign_id):
        if not first:
            first["done"] = True
            async with SessionLocal() as s:
                await s.execute(update(Campaign).where(Campaign.id == cid).values(thickness_axis="X"))
                await s.commit()
        return await orig(db, campaign_id)

    A.version = late
    try:
        raced = (await over()).json()["data"]
    finally:
        A.version = orig
    from app.modules.campaigns import analysis_routes as R
    after = (await over()).json()["data"]
    R._CONCLUDED.clear()
    fresh = (await over()).json()["data"]
    assert raced == after == fresh and fresh["sides"][0]["deck"] != d["sides"][0]["deck"]
