# 리포트의 결론 — 어느 파트가 · 어느 방향에서 나쁜지, 쏠림 · 앞 리포트와의 차이 · 믿을 수 있는 범위를 실제 셈으로 잰다
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
import ulid
from sqlalchemy import delete

from app.models import ImpactCase, ImpactReport, Session, User
from app.modules.reports import services as svc
from app.reports.headline import direction, group_findings, headline, josa, num, where_text
from app.shared import security, storage

PARTS = [{"part_id": 1, "name": "Front\\Metal"}, {"part_id": 2, "name": "PKG\\Motor"}, {"part_id": 3, "name": None}]
# 정육면체의 26 방향 — 이름은 생성기가 적는 꼴, 각도는 위도(roll) · 경도(pitch)
FACE = {"F1_Back": (0, 0), "F2_Front": (0, 180), "F3_Right": (0, -90), "F4_Left": (0, 90), "F5_Top": (90, 0), "F6_Bottom": (-90, 0)}


def _sphere(values: dict, more=None):
    """{이름: 파트 1 의 응력} → 케이스. 파트 2 는 늘 100, 파트 3 은 50."""
    out = []
    for name, v in values.items():
        roll, pitch = FACE.get(name) or (more or {})[name]
        out.append({"case_key": name, "identity": {"angle": {"name": name, "roll": roll, "pitch": pitch}},
                    "parts_metrics": {"1": {"peak_stress": v, "peak_g": 1000.0}, "2": {"peak_stress": 100.0, "peak_g": 900.0}, "3": {"peak_stress": 50.0}}})
    return out


def _texts(h):
    return {p["key"]: p["text"] for p in h["points"]}


def test_one_part_far_above_the_rest_is_the_headline():
    h = headline("sphere", PARTS, _sphere({"F1_Back": 300, "F2_Front": 310, "F3_Right": 290, "F4_Left": 305, "F5_Top": 1300, "F6_Bottom": 320}))
    assert h["measured"] and h["metric"] == "peak_stress" and h["unit"] == "MPa"
    assert h["headline"] == "Front · Metal 한 파트에 응력이 몰립니다 — 1,300 MPa, 둘째 파트(PKG · Motor 100 MPa)의 13배입니다."
    assert _texts(h)["where"] == "가장 나쁜 방향은 F5_Top(위쪽, 덱 -Y)입니다. 이 파트의 방향 6개 가운뎃값(308 MPa)의 4.2배라 방향을 크게 탑니다."
    assert [(p["part_id"], p["name"], p["value"], p["case_key"]) for p in h["parts"]] == [(1, "Front · Metal", 1300.0, "F5_Top"), (2, "PKG · Motor", 100.0, "F1_Back"), (3, "파트 3", 50.0, "F1_Back")]
    assert "crowd" not in _texts(h)      # 방향이 여섯이면 쏠림을 말하지 않는다


def test_even_directions_and_close_parts_are_said_as_such():
    h = headline("sphere", PARTS, _sphere({n: 120 + i for i, n in enumerate(FACE)}))
    assert h["headline"] == "응력이 가장 큰 파트는 Front · Metal(125 MPa)입니다. 그다음은 PKG · Motor(100 MPa)입니다."
    assert "어느 방향이든 비슷합니다" in _texts(h)["where"]


def test_crowded_side_is_said_only_when_it_beats_its_share():
    ring = {f"P{i:04d}": (0, -180 + 360 * i / 24) for i in range(24)}      # 뒷면 · 오른쪽 · 앞면 · 왼쪽을 도는 스물넷
    top = {f"T{i}": (70, 60 * i) for i in range(6)}      # 위쪽 여섯
    hot = _sphere({**{n: 100 + i for i, n in enumerate(ring)}, **{n: 900 + i for i, n in enumerate(top)}}, {**ring, **top})
    h = headline("sphere", PARTS, hot)
    assert _texts(h)["crowd"] == "응력이 큰 방향 5개 가운데 5개는 위쪽(덱 -Y)으로 떨어질 때입니다 — 전체 방향에서 이쪽은 20%입니다."
    assert h["sides"][0]["side"] == "위쪽" and h["sides"][0]["in_top"] == 5 and h["sides"][0]["n"] == 6
    flat = headline("sphere", PARTS, _sphere({n: 100 + (i * 7) % 30 for i, n in enumerate({**ring, **top})}, {**ring, **top}))
    assert "crowd" not in _texts(flat)


def test_the_deck_axis_beside_the_words_is_the_direction_the_deck_really_falls():
    """이름은 보는 사람 기준이라 덱의 x · y 와 반대다 — 옆에 적는 덱 축은 낙하 덱의 초기 속도에서 잰 식(캠페인 각도 표의 라벨)과 같아야 한다."""
    from app.modules.campaigns import angles as G
    for roll in range(-180, 181, 15):
        for pitch in range(-180, 181, 15):
            for yaw in (0, 20, 90):
                d = direction({"angle": {"name": "P1", "roll": roll, "pitch": pitch, "yaw": yaw}}, "sphere")
                v = G.frame_vec(pitch, roll, yaw)
                near = sorted((sum(a * b for a, b in zip(c[2], v)) for c in G.CANON), reverse=True)
                if near[0] - near[1] > 1e-6:          # 두 방향의 꼭 가운데면 어느 쪽이든 된다
                    assert d["deck"] == G.label_of(v)[0], (roll, pitch, yaw)
    # 실제 낙하 덱(roll -11.51 · pitch 84.98)의 *INITIAL_VELOCITY 는 (5295, 1082, -465) mm/s 다
    assert where_text({"angle": {"name": "P7", "roll": -11.51, "pitch": 84.98}}, "sphere") == "P7(왼쪽 근처, 덱 +X)"


def test_direction_is_where_it_really_fell_not_what_the_name_says():
    """이름이 말하는 모서리와 실제로 떨어진 쪽이 다른 케이스가 있다 — roll ±90° 에서는 pitch 가 방향을 바꾸지 못한다."""
    at = lambda name, roll, pitch: direction({"angle": {"name": name, "roll": roll, "pitch": pitch}}, "sphere")
    d = at("E05_Front_Right", 180, 45)
    assert d["text"] == "앞면 · 오른쪽 모서리" and d["sides"] == {"앞면", "오른쪽"} and not d["off"]
    d = at("C1_Back_Right_Top", 45, -45)
    assert d["text"] == "뒷면 · 오른쪽 · 위쪽 꼭짓점" and d["sides"] == {"뒷면", "오른쪽", "위쪽"} and not d["off"]
    d = at("E09_Right_Top", 90, -45)
    assert d["text"] == "위쪽" and d["sides"] == {"위쪽"} and d["off"]
    assert at("P0041", -78, 3)["text"] == "아래쪽 근처" and not at("P0041", -78, 3)["off"]
    assert direction({"angle": {}}, "sphere") is None and direction({"run_id": "1"}, "deep") is None
    h = headline("sphere", PARTS, _sphere({"E09_Right_Top": 500, "F1_Back": 100}, {"E09_Right_Top": (90, -45)}))
    assert "E09_Right_Top(실제로는 위쪽, 덱 -Y)" in _texts(h)["where"] and any("다른 케이스가 1개" in c for c in h["caveats"])


def test_findings_that_differ_only_by_part_become_one_line():
    f = [{"severity": "CRITICAL", "title": f"Part {i} (PKG\\PKG {i}): peak 0.{i}3 MG", "detail": "Extreme impact acceleration at P0001"} for i in range(1, 5)]
    f += [{"severity": "WARNING", "title": "Part 9 (Bond): peak 0.06 MG"}, {"severity": "CRITICAL", "title": "Part 2 (PKG\\Motor): stress exceeds yield (612 > 500 MPa)", "detail": "Safety Factor = 0.82 at F1_Back"},
          {"severity": "INFO", "title": "26/26 simulations analyzed", "detail": "DOE: x"}, None]
    got = group_findings(f)
    assert [(g["severity"], g["title"], g["count"], g["critical"]) for g in got] == [("CRITICAL", "충격 가속도가 큰 파트", 5, 4), ("CRITICAL", "항복을 넘은 파트", 1, 1), ("INFO", "26/26 simulations analyzed", 1, 0)]
    assert got[0]["parts"][0] == {"part_id": 1, "name": "PKG · PKG 1", "severity": "CRITICAL", "text": "peak 0.13 MG", "detail": "Extreme impact acceleration at P0001", "safety_factor": None}
    assert got[1]["parts"][0]["safety_factor"] == 0.82 and got[2]["detail"] == "DOE: x"
    # 부분 충격 리포트는 파트의 이름만 적는다
    g = group_findings([{"severity": "CRITICAL", "title": "PKG\\AP: peak_g 2.310e+05 at P003", "detail": "face=back"}])
    assert g[0]["title"] == "충격 가속도가 큰 파트" and g[0]["parts"][0]["name"] == "PKG · AP" and g[0]["parts"][0]["part_id"] is None


def test_recurring_findings_count_reports_and_hide_part_names():
    from app.modules.corpus.services import recurring
    over = lambda pid, name, v: {"severity": "CRITICAL", "title": f"Part {pid} ({name}): peak stress exceeds yield ({v} MPa)"}
    rows = [[over(1, "Secret Bracket", 900), over(2, "Lid", 700), {"severity": "INFO", "title": "Part 7 (Hidden Name): hourglass 12%"}, {"severity": "INFO", "title": "26/26 simulations analyzed"}],
            [{"severity": "WARNING", "title": "Part 1 (Lid): peak stress exceeds yield (501 MPa)"}, {"severity": "INFO", "title": "100/100 simulations analyzed"}], [{"severity": "INFO", "title": "x" * 200}] * 5, ["글이 아닌 줄", None]]
    got = recurring(rows)
    assert [(g["title"], g["severity"], g["reports"], g["count"]) for g in got] == [
        ("항복을 넘은 파트", "CRITICAL", 2, 3), ("N/N simulations analyzed", "INFO", 2, 2), ("x" * 80, "INFO", 1, 5), ("hourglass N%", "INFO", 1, 1)]
    assert "Secret" not in str(got) and "Hidden" not in str(got)
    assert len(recurring([[{"title": f"소견 {chr(65 + i)}"}] for i in range(20)])) == 10


def test_yield_leads_whether_it_is_a_value_or_only_a_finding():
    cases = [{"case_key": "run", "identity": {"run_id": "r"}, "parts_metrics": {"1": {"peak_stress": 480.0, "safety_factor": 0.71}, "2": {"peak_stress": 470.0, "safety_factor": 1.6}}}]
    h = headline("deep", PARTS, cases, summary={"unit_system": {"id": "ton-mm-s", "detected": True}})
    assert h["headline"] == "항복을 넘은 파트가 1개입니다 — 가장 나쁜 파트는 Front · Metal(안전율 0.71)입니다."
    assert _texts(h)["top"] == "응력이 가장 큰 파트는 Front · Metal(480 MPa)입니다." and h["caveats"] == []
    only = [{"severity": "CRITICAL", "title": "Part 2 (PKG\\Motor): stress exceeds yield (612 > 500 MPa)", "detail": "Safety Factor = 0.82 at F1_Back"}]
    h = headline("sphere", PARTS, _sphere({n: 120 for n in FACE}), findings=only)
    assert h["headline"].startswith("항복을 넘은 파트가 1개입니다 — 가장 나쁜 파트는 PKG · Motor(안전율 0.82)")
    assert not any("안전율은 재지 못했습니다" in c for c in h["caveats"])


def test_caveats_name_what_the_number_cannot_say():
    one = headline("sphere", PARTS, _sphere({"F1_Back": 4900.0}))
    assert any("방향이 하나뿐인" in c for c in one["caveats"]) and any(c.startswith("응력 최댓값(4,900 MPa)이 구조용 금속") for c in one["caveats"]) and any("단위계가 적혀 있지 않은" in c for c in one["caveats"])
    h = headline("sphere", PARTS, _sphere({n: 120 for n in FACE}), summary={"unit_system": {"id": "ton-mm-s", "detected": True}, "failed_runs": 2, "angular_spacing_deg": 37.0, "sphere_coverage": 0.6})
    assert any("방향 2개가 실패" in c for c in h["caveats"]) and any("구면의 60%만" in c for c in h["caveats"]) and not any("단위계" in c for c in h["caveats"])
    # 다른 단위계는 그 단위로 — 금속 강도 견줌은 MPa 에서만 한다
    si = headline("sphere", PARTS, _sphere({n: 4.0e8 for n in FACE}), summary={"unit_system": {"id": "SI", "detected": True}})
    assert si["unit"] == "Pa" and not any("구조용 금속" in c for c in si["caveats"])


def test_previous_is_compared_only_in_the_same_unit():
    cases = _sphere({n: 400 for n in FACE})
    say = lambda **kw: _texts(headline("sphere", PARTS, cases, previous={"id": "x", "label": "1차", "n_cases": 6, "unit_system": None, "peak_g": None, **kw})).get("previous")
    assert say(peak_stress=100.0) == "같은 세션의 앞 리포트 「1차」는 최댓값이 100 MPa입니다 — 이번이 4.0배입니다."
    assert say(peak_stress=390.0).endswith("거의 같습니다.") and say(peak_stress=800.0).endswith("이번이 50% 작습니다.") and "(방향 26개)" in say(peak_stress=100.0, n_cases=26)
    assert say(peak_stress=100.0, unit_system="SI") is None and say(peak_stress=None) is None


def test_nothing_to_measure_says_so_and_words_are_well_formed():
    assert headline("sphere", None, [])["measured"] is False
    assert headline("impact", PARTS, [{"case_key": "P1", "identity": {"pos_id": "P1", "face": "F1"}, "parts_metrics": {"1": {"peak_g": 250000.0}, "2": {"peak_g": 90000.0}}}])["headline"] \
        == "Front · Metal 한 파트에 가속도가 몰립니다 — 250,000 G, 둘째 파트(PKG · Motor 90,000 G)의 2.8배입니다."
    assert [josa(w, "을", "를") for w in ("방향", "위치")] == ["방향을", "위치를"] and [num(v) for v in (0, 0.0123, 99.96, 1234.5)] == ["0", "0.0123", "100", "1,234"]


async def _mk(db):
    u = User(email=f"head_{ulid.new().str}@kooremapper.test", password_hash=security.hash_password("x"), is_active=True)
    db.add(u)
    await db.commit()
    sid = ulid.new().str
    db.add(Session(id=sid, user_id=u.id, name="head", storage_path=storage.session_rel_dir(u.id, sid)))
    await db.commit()
    return u, sid


@pytest.mark.asyncio(loop_scope="session")
async def test_endpoint_core_finds_the_previous_report_it_may_read(db):
    owner, sid = await _mk(db)
    reader, other = await _mk(db)
    now = datetime.now(timezone.utc)
    try:
        ids = []
        for i, (height, worst, shared) in enumerate(((1500.0, 100.0, None), (800.0, 999.0, None), (1500.0, 400.0, "본부 A"))):
            r = ImpactReport(id=ulid.new().str, session_id=sid, user_id=owner.id, kind="sphere", label=f"{i + 1}차", drop_height=height, worst_stress=worst, n_cases=6, parts=PARTS,
                             shared_affiliation=shared, created_at=now + timedelta(seconds=i))
            db.add(r)
            await db.flush()
            for c in _sphere({n: worst for n in FACE}):
                db.add(ImpactCase(report_id=r.id, **c))
            ids.append(r.id)
        await db.commit()
        last = await db.get(ImpactReport, ids[2])
        h = await svc.report_headline(db, last, user_id=owner.id, viewer=owner)
        assert h["report_id"] == ids[2] and h["previous"] == {"id": ids[0], "label": "1차", "n_cases": 6}      # 높이가 다른 2차는 건너뛴다
        assert "이번이 4.0배입니다" in _texts(h)["previous"]
        # 소속으로 이 리포트만 읽는 사람에게는 못 읽는 앞 리포트의 값을 말하지 않는다
        h = await svc.report_headline(db, last, user_id=reader.id, affiliation="본부 A", viewer=reader)
        assert h["previous"] is None and "previous" not in _texts(h)
    finally:
        await db.execute(delete(ImpactReport).where(ImpactReport.user_id == owner.id))
        await db.execute(delete(Session).where(Session.id.in_((sid, other))))
        await db.execute(delete(User).where(User.id.in_((owner.id, reader.id))))
        await db.commit()


@pytest.mark.asyncio(loop_scope="session")
async def test_part_table_says_where_each_worst_value_fell(db):
    """파트별 최악 표의 where — 케이스 이름이 아니라 그 값이 난 케이스의 자세에서 센 쪽을 이름 옆에 적는다. 자세가 없으면 null."""
    owner, sid = await _mk(db)
    try:
        r = ImpactReport(id=ulid.new().str, session_id=sid, user_id=owner.id, kind="sphere", label="쪽", n_cases=3, parts=PARTS)
        db.add(r)
        await db.flush()
        for key, angle, stress, g in (("F5_Top", {"roll": 90, "pitch": 0}, 300.0, 10.0), ("E09_Right_Top", {"roll": 0, "pitch": -90}, 100.0, 90.0), ("이름뿐", None, 50.0, 5.0)):
            db.add(ImpactCase(report_id=r.id, case_key=key, identity={"angle": {"name": key, **angle}} if angle else {},
                              parts_metrics={"1": {"peak_stress": stress, "peak_g": g, "peak_disp": 9.0 if angle is None else 1.0}}))
        await db.commit()
        row = (await svc.part_risk(db, r, 1))["parts"][0]
        assert [(row[k]["case_key"], row[k]["where"]) for k in ("worst_stress", "worst_g", "worst_disp")] == [("F5_Top", "F5_Top(위쪽, 덱 -Y)"), ("E09_Right_Top", "E09_Right_Top(실제로는 오른쪽, 덱 -X)"), ("이름뿐", None)]
    finally:
        await db.execute(delete(ImpactReport).where(ImpactReport.user_id == owner.id))
        await db.execute(delete(Session).where(Session.id == sid))
        await db.execute(delete(User).where(User.id == owner.id))
        await db.commit()


@pytest.mark.parametrize("summary,sim_params,unit", [
    (None, None, "MPa"), ({"unit_system": {"id": "ton-mm-s"}}, None, "MPa"), ({"unit_system": {"id": "SI"}}, None, "Pa"),
    ({}, {"unit_system": "kg-mm-ms"}, "GPa"), ({"unit_system": {"id": "ton-mm-s"}}, {"unit_system": "SI"}, "MPa")])
def test_list_row_names_the_unit_of_its_worst_stress(summary, sim_params, unit):
    from types import SimpleNamespace

    from app.modules.reports.schemas import ReportListItem
    row = SimpleNamespace(id="r1", kind="sphere", label=None, project_name=None, n_cases=1, created_at=datetime.now(timezone.utc), worst_stress=1.0, summary=summary, sim_params=sim_params)
    out = ReportListItem.model_validate(row).model_dump()
    assert out["stress_unit"] == unit and "summary" not in out and "sim_params" not in out
