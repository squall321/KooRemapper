# 리포트 파서(deep/sphere/impact)를 실제 생성 HTML 로 검증한다.
"""Contract tests for app.reports.parser against REAL generated report HTML.

Sample HTML lives outside the repo (SmartTwinPostprocessor sample outputs +
one freshly generated impact report). Tests skip gracefully when a sample is
absent, so CI without the samples still passes; the assertions that DO run pin
the normalized schema against ground truth.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from app.reports import parser

_DEEP = Path("/data/SmartTwinPostprocessor/lib/koo_deep_report/single_report/report.html")
_SPHERE = Path("/data/SmartTwinPostprocessor/lib/koo_sphere_report/examples/Test_001_report.html")
_SPHERE_DENSE = Path("/data/SmartTwinPostprocessor/lib/koo_sphere_report/examples/Test_006_report.html")
# ⚠ 예전에는 이 목록이 **작업 세션의 스크래치패드 절대경로(UUID 포함)** 하나였다. 그 경로는 세션이
# 끝나면 사라지므로 시험이 어느 박스에서도 영구 skip 이 됐고, 사유 문구는 "impact 샘플 없음" 이라
# 거짓말을 했다(샘플은 디스크에 있었다). 2026-09-26 실측 감사가 그것을 잡았다.
# 안정 경로만 둔다 — 없으면 skip 하지만 그때는 정말로 없는 것이다.
_IMPACT_CANDIDATES = [
    Path("/data/koopark/Test_Impact_A/impact_report.html"),
]


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="replace")


@pytest.mark.skipif(not _DEEP.exists(), reason="deep 샘플 없음")
def test_deep_normalizes():
    study = parser.parse_html(_read(_DEEP))
    assert study["kind"] == "deep"
    assert study["source"]["generator"] == "koo_deep_report"
    # 예제는 파트 23종(비연속: "23" 누락).
    assert len(study["parts"]) == 23
    assert len(study["cases"]) == 1
    c = study["cases"][0]
    assert c["case_key"] == "single"
    # 글로벌 최악 응력이 요약과 케이스 롤업에 일관.
    assert study["summary"]["peak_stress"] == pytest.approx(3748.51419693, rel=1e-6)
    assert study["summary"]["peak_stress_part_id"] == 1
    assert c["rollup"]["max_stress"] == pytest.approx(3748.51419693, rel=1e-6)
    # 파트 이름의 리터럴 백슬래시 → 그룹 추출.
    p1 = next(p for p in study["parts"] if p["part_id"] == 1)
    assert p1["group"] == "Front"


@pytest.mark.skipif(not _SPHERE.exists(), reason="sphere 샘플 없음")
def test_sphere_normalizes():
    study = parser.parse_html(_read(_SPHERE))
    assert study["kind"] == "sphere"
    assert study["source"]["generator"] == "koo_sphere_report"
    # Test_001 = 26방향(cuboid).
    assert len(study["cases"]) == 26
    assert study["project"]["doe_strategy"] == "cuboid_26"
    # 각 케이스는 각도 identity 를 갖는다(마커 투영용 lon/lat/swap 포함).
    a0 = study["cases"][0]["identity"]["angle"]
    assert set(a0) == {"name", "roll", "pitch", "yaw", "category", "swap", "lon", "lat"}
    # lon/lat 은 방향 지도의 좌표(정의역 안).
    assert -180.0 <= a0["lon"] <= 180.0 and -90.0 <= a0["lat"] <= 90.0
    # 전역 최악 응력이 어느 각도에서 났는지 롤업.
    ws = study["summary"]["worst_stress"]
    assert ws["value"] is not None and ws["case_key"] is not None
    # findings 정규화(severity 문자열).
    assert all(isinstance(f["severity"], str) for f in study["findings"])


@pytest.mark.skipif(not any(p.exists() for p in _IMPACT_CANDIDATES), reason="impact 샘플 없음")
def test_impact_normalizes():
    path = next(p for p in _IMPACT_CANDIDATES if p.exists())
    study = parser.parse_html(_read(path))
    # ⚠ 여기의 단언은 **표본 고유 숫자가 아니라 계약**이다. 예전 판은 `cases == 50`(2면×25위치) ·
    # `parts == 12` · `face in {"F1","F2"}` 로 적어 두었는데, 그것은 **한 번의 산출물**에 맞춘
    # 숫자였다. 실제 샘플(1면×25위치 · 파트 25 · face F5)에 대면 셋 다 깨진다 — 표본이 바뀌면
    # 깨지는 단언은 계약을 지키지 못하고 사람을 시험에서 멀어지게 한다.
    assert study["kind"] == "impact"
    assert study["source"]["generator"] == "koo_impact_report"
    cases = study["cases"]
    assert cases, "케이스가 하나도 없으면 파싱이 실패한 것이다"
    # 케이스는 (면, 위치) 하나에 하나다 — 표본 크기와 무관한 불변식이다.
    keys = [(c["identity"]["face"], c["identity"]["pos_id"]) for c in cases]
    assert len(keys) == len(set(keys)), "같은 (면, 위치)가 두 케이스로 갈렸다"
    for c in cases:
        ident = c["identity"]
        assert set(ident) >= {"face", "pos_id", "pos_x", "pos_y"}
        # 면 이름은 `F<숫자>` 형식이다(어느 면인지는 덱마다 다르다).
        assert re.fullmatch(r"F\d+", str(ident["face"])), ident["face"]
    # 위치당 파트 메트릭(g/s/e/d → 공통 키). 더 있어도 되고 없으면 안 된다.
    pm = next(iter(cases[0]["parts_metrics"].values()))
    assert set(pm) >= {"peak_stress", "peak_strain", "peak_g", "peak_disp"}
    assert study["parts"], "파트가 비면 파싱이 실패한 것이다"


@pytest.mark.skipif(not _SPHERE.exists(), reason="sphere 샘플 없음")
def test_sphere_lonlat_all_on_canvas():
    # cuboid_26 은 roll 이 ±90 을 넘는 방향(Front 반구)이 있어, roll/pitch 를 그대로 위경도로 쓰면
    # 9/26 이 캔버스 밖으로 잘렸다. 지도의 자리는 이름이 말하는 자리다(뒷면이 가운데 · 오른쪽이 동쪽 · 위쪽이 북쪽).
    study = parser.parse_html(_read(_SPHERE))
    angs = [c["identity"]["angle"] for c in study["cases"]]
    assert all(-180.0 <= a["lon"] <= 180.0 for a in angs)
    assert all(-90.0 <= a["lat"] <= 90.0 for a in angs)
    at = {a["name"]: (a["lon"], a["lat"]) for a in angs}
    assert all(a["swap"] for a in angs)      # 생성기의 swap 표지는 자리에 쓰지 않는다 — 이 표본은 모두 참이다
    for name, where in {"F1_Back": (0, 0), "F2_Front": (-180, 0), "F3_Right": (90, 0), "F4_Left": (-90, 0), "F5_Top": (0, 90), "F6_Bottom": (0, -90),
                        "E05_Front_Right": (135, 0), "E08_Front_Bottom": (-180, -45), "C5_Front_Right_Top": (135, 45)}.items():
        assert at[name] == pytest.approx(where), name


# 실제 낙하 덱 열한 개(Test_010_Sequential_Quick)의 DropSet.json 자세와 *INITIAL_VELOCITY 의 세 성분(mm/s)
_REAL_DROPS = [
    ((0.0, 0.0), (0.0, 0.0, -5425.0)), ((-8.13, -137.51), (-3628.0, 767.2, 3960.0)), ((-11.51, 84.98), (5295.0, 1082.0, -465.2)),
    ((-14.11, -52.52), (-4175.0, 1323.0, -3201.0)), ((-16.3, 169.97), (906.9, 1523.0, 5127.0)), ((-18.24, 32.46), (2765.0, 1698.0, -4347.0)),
    ((-20.0, -105.05), (-4923.0, 1855.0, 1324.0)), ((-21.62, 117.45), (4475.0, 1999.0, 2325.0)), ((-23.13, -20.06), (-1711.0, 2131.0, -4686.0)),
    ((-24.56, -157.57), (-1883.0, 2255.0, 4561.0)), ((-25.91, 64.92), (4420.0, 2370.0, -2068.0))]


@pytest.mark.parametrize("swap", [False, True])
def test_the_direction_is_the_one_the_deck_falls_in(swap):
    """방향은 덱의 초기 속도다 — 이름은 보는 사람 기준이라 x · y 의 부호만 반대다. swap 표지는 답을 바꾸지 않는다."""
    for (roll, pitch), v in _REAL_DROPS:
        a = {"roll": roll, "pitch": pitch, "yaw": 0.0, "swap": swap}
        got, size = parser._angle_vec(a), sum(c * c for c in v) ** 0.5
        assert got == pytest.approx((-v[0] / size, -v[1] / size, v[2] / size), abs=2e-4), (roll, pitch)
        assert parser._lonlat_vec(*parser._angle_lonlat(a)) == pytest.approx(got, abs=1e-6)


def test_yaw_turns_the_direction_the_way_the_deck_does():
    # Rz(-yaw)·Ry(-pitch)·Rx(-roll)·(0,0,-1) 을 행렬로 곱한 값과 같다(yaw 가 있는 자세)
    import math
    def rot(axis, deg):
        c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
        return {"x": ((1, 0, 0), (0, c, -s), (0, s, c)), "y": ((c, 0, s), (0, 1, 0), (-s, 0, c)), "z": ((c, -s, 0), (s, c, 0), (0, 0, 1))}[axis]
    for roll, pitch, yaw in ((30, -50, 70), (135, 45, -20), (-10, 160, 180)):
        v = (0, 0, -1)
        for m in (rot("x", -roll), rot("y", -pitch), rot("z", -yaw)):
            v = tuple(sum(a * b for a, b in zip(row, v)) for row in m)
        assert parser._angle_vec({"roll": roll, "pitch": pitch, "yaw": yaw}) == pytest.approx((-v[0], -v[1], v[2]), abs=1e-12)


@pytest.mark.asyncio(loop_scope="session")
async def test_stored_cases_are_rewritten_with_the_same_formula(db):
    """0036 — 이미 저장된 케이스의 lon/lat 을 파서와 같은 식으로 다시 적고, 되돌리면 예전 값이 된다. 임시 표에서만 돈다."""
    import importlib.util
    import json
    from sqlalchemy import text
    path = next((Path(__file__).resolve().parents[1] / "alembic" / "versions").glob("0036_*.py"))
    spec = importlib.util.spec_from_file_location("m0036", path)
    mig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig)
    angles = [{"name": "a", "roll": r, "pitch": p, "yaw": y, "swap": swap, "lon": 1.0, "lat": 2.0, "category": "edge"}
              for r, p in [*(d[0] for d in _REAL_DROPS), (180.0, 0.0), (180.0, 45.0), (90.0, -45.0), (-90.0, 0.0), (0.0, 180.0), (135.0, 45.0)] for y in (0.0, 30.0) for swap in (False, True)]
    others = [None, {"face": "F1", "pos_id": "P1"}, {"angle": {"name": "x", "roll": None, "pitch": 3.0}}]
    await db.execute(text("CREATE TEMP TABLE impact_cases (id int, identity jsonb) ON COMMIT DROP"))
    for i, ident in enumerate([*({"angle": a} for a in angles), *others]):
        await db.execute(text("INSERT INTO impact_cases VALUES (:i, CAST(:v AS jsonb))"), {"i": i, "v": None if ident is None else json.dumps(ident)})
    read = lambda: db.execute(text("SELECT identity FROM impact_cases ORDER BY id"))
    await db.execute(text(mig.UP))
    got = [r[0] for r in await read()]
    for a, g in zip(angles, got):
        lon, lat = parser._angle_lonlat(a)
        assert (g["angle"]["lon"], g["angle"]["lat"]) == pytest.approx((lon, lat), abs=2e-6), a
        assert {k: v for k, v in g["angle"].items() if k not in ("lon", "lat")} == {k: v for k, v in a.items() if k not in ("lon", "lat")}
    assert got[len(angles):] == others
    await db.execute(text(mig.DOWN))
    for a, (g,) in zip(angles, await read()):
        lat, lon = (a["pitch"], a["roll"]) if a["swap"] else (a["roll"], a["pitch"])
        assert (g["angle"]["lon"], g["angle"]["lat"]) == pytest.approx(((lon + 180) % 360 - 180, max(-90.0, min(90.0, lat)))), a
    await db.rollback()


@pytest.mark.skipif(not any(p.exists() for p in _IMPACT_CANDIDATES), reason="impact 샘플 없음")
def test_extract_geometry_impact():
    path = next(p for p in _IMPACT_CANDIDATES if p.exists())
    data = parser.extract_embedded_data(_read(path))
    g = parser.extract_geometry(data, "impact")
    assert g["kind"] == "impact"
    assert g["device_bbox"] and {"xmin", "xmax", "ymin", "ymax"} <= set(g["device_bbox"])
    # ⚠ `device_outline` 은 **없을 수 있다.** 이 리포트 종류의 원본 DATA 에 그 키가 있어도 값이
    # `None` 인 산출물이 실재한다(생성기가 null 을 낸다 — 파서 결함이 아니다. 실측으로 확인했다).
    # 그래서 계약은 "없거나, 있으면 3점 이상 다각형" 이다. 예전 판은 `len >= 3` 을 무조건 걸어
    # 그 산출물에서 깨졌다.
    outline = g["device_outline"]
    assert outline is None or (isinstance(outline, list) and len(outline) >= 3)
    # 파트별 footprint(XY 다각형)로 '부품이 어디인지'를 그린다 — 이쪽은 없으면 안 된다.
    assert g["parts"] and any(p["footprint"] for p in g["parts"])


@pytest.mark.skipif(not any(p.exists() for p in _IMPACT_CANDIDATES), reason="impact 샘플 없음")
def test_extract_geometry_marks_synthetic_footprints():
    """★지어낸 footprint 를 **실측처럼 내보내지 않는다.**

    상류 생성기(`koo_impact_report/report/payload/__init__.py`)는 실제 형상이 없는 파트에
    **파트 id 해시로 사각형을 합성**하고(황금비 각 + 해시 반지름) `_synthetic_footprint` 를
    달며 자기 HTML 에 "SYNTHETIC FOOTPRINTS n/전체" 배지를 띄운다. 파서가 그 플래그를 떼면
    DynaForge 는 **지어낸 사각형을 실측 외곽선처럼** 내려준다 — 실측으로 이 샘플은
    **25/25 가 합성**이고 zmin/zmax 도 전부 None 이다. 그림이 조용히 거짓이 되는 자리다."""
    path = next(p for p in _IMPACT_CANDIDATES if p.exists())
    data = parser.extract_embedded_data(_read(path))
    g = parser.extract_geometry(data, "impact")
    src = [p for p in (data.get("parts") or []) if isinstance(p, dict)]
    want = sum(1 for p in src if p.get("_synthetic_footprint"))

    # 파트마다 플래그가 보존된다
    assert all("synthetic_footprint" in p for p in g["parts"])
    assert sum(1 for p in g["parts"] if p["synthetic_footprint"]) == want
    # 한눈 요약이 원본과 맞는다
    assert g["synthetic_footprints"] == want
    assert g["footprints_are_measured"] == (want == 0)
    # 합성이 있으면 **말한다** (요약만 보는 쪽도 알 수 있어야 한다)
    if want:
        assert "footprint_warning" in g and "지어낸" in g["footprint_warning"]
    else:
        assert "footprint_warning" not in g


@pytest.mark.skipif(not _SPHERE.exists(), reason="sphere 샘플 없음")
def test_extract_geometry_sphere_empty():
    data = parser.extract_embedded_data(_read(_SPHERE))
    g = parser.extract_geometry(data, "sphere")
    assert g["kind"] == "sphere" and g["device_outline"] is None and g["parts"] == []


def test_detect_kind_signatures():
    assert parser.detect_kind({"results": [], "sphere_coverage": 1.0}) == "sphere"
    assert parser.detect_kind({"positions": [], "results": []}) == "impact"
    assert parser.detect_kind({"generated_by": "koo_impact_report", "x": 1}) == "impact"
    assert parser.detect_kind({"sim": {}, "glstat": {}}) == "deep"
    with pytest.raises(parser.ReportParseError):
        parser.detect_kind({"nope": 1})


@pytest.mark.skipif(not _DEEP.exists(), reason="deep 샘플 없음")
def test_deep_case_energy_and_series():
    data = parser.extract_embedded_data(_read(_DEEP))
    e = parser.case_energy(data, "deep")
    assert e["kind"] == "deep"
    assert e["energy_balance"]["energy_ratio_min"] == pytest.approx(0.999311, rel=1e-4)
    assert "t" in e["energy_series"]  # glstat 에너지 시계열
    # 파트 1 시계열: von_mises global_max = 전역 최악.
    s = parser.part_series(data, "deep", "single", 1)
    assert s["part_id"] == 1
    assert s["stress"]["von_mises"]["global_max"] == pytest.approx(3748.51419693, rel=1e-6)


@pytest.mark.skipif(not _SPHERE.exists(), reason="sphere 샘플 없음")
def test_sphere_part_series():
    data = parser.extract_embedded_data(_read(_SPHERE))
    # 첫 케이스의 folder 를 case_key 로.
    r0 = (data.get("results") or [])[0]
    key = r0.get("folder") or (r0.get("angle") or {}).get("name")
    s = parser.part_series(data, "sphere", key, 1)
    assert s["kind"] == "sphere" and s["part_id"] == 1
    # 다운샘플 시계열이 있거나(측정됨) 최소한 케이스는 찾았다.
    assert "note" not in s


def test_part_energy_series_part_major():
    # 임베드 기본 형태(파트-메이저): internal_energy[part_idx] = 시계열.
    data = {"binout": {"matsum": {
        "part_ids": [1, 2], "part_names": ["A", "B"], "t": [0.0, 0.5, 1.0],
        "internal_energy": [[0.0, 10.0, 25.0], [0.0, 5.0, 8.0]],
        "kinetic_energy": [[30.0, 12.0, 1.0], [10.0, 6.0, 2.0]],
    }}}
    r = parser.part_energy_series(data, "deep")
    assert r["kind"] == "deep" and r["t"] == [0.0, 0.5, 1.0] and len(r["parts"]) == 2
    p1 = next(p for p in r["parts"] if p["part_id"] == 1)
    assert p1["internal_energy"] == [0.0, 10.0, 25.0] and p1["peak_internal_energy"] == 25.0
    assert p1["kinetic_energy"][0] == 30.0 and p1["peak_kinetic_energy"] == 30.0
    # part_id 한정.
    only2 = parser.part_energy_series(data, "deep", part_id=2)
    assert [p["part_id"] for p in only2["parts"]] == [2]


def test_part_energy_series_time_major_transposed():
    # [n_times][n_parts] 로 와도 part_ids/t 길이로 감지해 전치.
    data = {"binout": {"matsum": {
        "part_ids": [1, 2], "part_names": ["A", "B"], "t": [0.0, 0.5, 1.0],
        "internal_energy": [[0.0, 0.0], [10.0, 5.0], [25.0, 8.0]],  # [n_times][n_parts]
        "kinetic_energy": [[30.0, 10.0], [12.0, 6.0], [1.0, 2.0]],
    }}}
    r = parser.part_energy_series(data, "deep")
    p1 = next(p for p in r["parts"] if p["part_id"] == 1)
    assert p1["internal_energy"] == [0.0, 10.0, 25.0]  # 파트1 시계열로 전치됨
    assert p1["peak_internal_energy"] == 25.0


def test_part_energy_series_absent_and_non_deep():
    # matsum 없음(run 미덤프) → 빈 parts + 안내.
    r = parser.part_energy_series({"binout": {"matsum": None}}, "deep")
    assert r["parts"] == [] and r["note"] and "matsum" in r["note"]
    # sphere/impact 는 파트별 에너지 시계열 미지원 → note.
    rs = parser.part_energy_series({"results": []}, "sphere")
    assert rs["parts"] == [] and rs["note"] and "deep" in rs["note"]


@pytest.mark.skipif(not _DEEP.exists(), reason="deep 샘플 없음")
def test_part_energy_series_real_deep_sample():
    # 실측 deep 샘플은 matsum 이 None(이 run 은 미덤프) — 크래시 없이 안내.
    data = parser.extract_embedded_data(_read(_DEEP))
    r = parser.part_energy_series(data, "deep")
    assert r["kind"] == "deep" and r["parts"] == [] and "matsum" in (r["note"] or "")


def test_garbage_inputs_raise_cleanly():
    # 임베드 데이터가 없거나 빈/비HTML 입력은 ReportParseError(→400) 여야 하고, 크래시 금지.
    for bad in ("", "   ", "<html><body>no data</body></html>", "*KEYWORD\n*END\n"):
        with pytest.raises(parser.ReportParseError):
            parser.parse_html(bad)


def test_wrong_kind_hint_does_not_crash():
    # kind 힌트가 데이터 모양과 어긋나도 500(예외 누수)이 아니라 ReportParseError 로.
    sphere_like = {"results": [], "sphere_coverage": 1.0, "parts": {"1": {"name": "A", "group": "G"}}}
    # sphere dict parts 를 impact 로 강제 → 과거엔 AttributeError(500). 이제 방어.
    study = parser.parse_data(sphere_like, kind_hint="impact")
    assert study["kind"] == "impact"  # 방어적으로 정규화(케이스 0 → 상위에서 400)
    assert study["cases"] == []


@pytest.mark.skipif(not _SPHERE.exists(), reason="sphere 샘플 없음")
def test_wrong_kind_hint_on_real_sphere_html():
    # 실제 sphere HTML 에 impact 힌트 → 크래시 없이 빈 케이스(상위 인제스트가 400 처리).
    study = parser.parse_html(_read(_SPHERE), kind_hint="impact")
    assert study["cases"] == []


@pytest.mark.skipif(not _SPHERE.exists(), reason="sphere 샘플 없음")
def test_scatter_pure26_is_degenerate():
    # 순수 26면(방향당 1 run) → degenerate. 이름은 26 이지만 옆 모서리 넷(roll ±90 · pitch ±45)은 위쪽 · 아래쪽 면과 같은 낙하라 방향은 22 다 —
    # 값도 같다(Front\Metal 605.5 · 605.4 · 603.7 MPa). 같은 낙하의 반복은 산포가 아니다.
    data = parser.extract_embedded_data(_read(_SPHERE))
    r = parser.scatter_analysis(data, "sphere", metric="peak_stress")
    assert r["kind"] == "sphere" and r["n_bases"] == 22 and r["n_cases"] == 26
    assert r["degenerate"] is True and r["most_scattered"] is None
    top = next(g for g in r["groups"] if g["base"] == "0,1,0")
    assert (top["n"], top["category"], top["representative"]) == (3, "face", "F5_Top") and top["cov"] < 0.01
    assert r["most_severe"]["mean"] == pytest.approx(1046.2, rel=1e-3)


@pytest.mark.skipif(not _SPHERE_DENSE.exists(), reason="dense sphere 샘플 없음")
def test_scatter_dense_sphere_real_spread():
    # 조밀 구면(1146방향) → 방향당 표본 다수 → 진짜 산포·민감도.
    data = parser.extract_embedded_data(_read(_SPHERE_DENSE))
    r = parser.scatter_analysis(data, "sphere", metric="peak_stress")
    assert r["degenerate"] is False
    assert r["n_bases"] == 26 and r["n_cases"] > 100
    assert r["most_scattered"] is not None and r["most_scattered"]["n"] >= 2
    assert r["most_scattered"]["cov"] > 0
    # 각 그룹은 방향 범주를 갖는다.
    assert {g["category"] for g in r["groups"]} <= {"face", "edge", "corner"}


def test_scatter_non_sphere_noted():
    r = parser.scatter_analysis({"sim": {}, "glstat": {}}, "deep", metric="peak_stress")
    assert "note" in r  # deep/impact 는 스캐터 미지원 안내


def test_num_rejects_nan_inf():
    # JSONB 커밋을 깨뜨리는 NaN/Inf 는 None 으로. (json.loads 는 JS NaN/Infinity 를 파싱함)
    assert parser._num(float("nan")) is None
    assert parser._num(float("inf")) is None
    assert parser._num(float("-inf")) is None
    assert parser._num(3.5) == 3.5
    assert parser._num(True) is None and parser._num("x") is None


def test_normalize_sphere_scrubs_nan_metrics():
    data = {
        "results": [{"folder": "R1", "angle": {"name": "F1", "category": "face"},
                     "parts": {"1": {"peak_stress": float("nan"), "peak_g": 5.0}}}],
        "sphere_coverage": 1.0, "parts": {"1": {"name": "A", "group": "G"}},
    }
    study = parser.parse_data(data, kind_hint="sphere")
    pm = study["cases"][0]["parts_metrics"]["1"]
    assert pm["peak_stress"] is None  # NaN → None (JSONB 안전)
    assert pm["peak_g"] == 5.0
    assert study["cases"][0]["rollup"]["max_g"] == 5.0


_SPHERE_ENRICHED = Path("/data/Tests/Test_001_Full26_1Step/report.html")  # energy+peak_vel 실산출물


def test_sphere_part_metrics_passthrough_and_energy():
    # 스칼라 물리량 전부 통과(시계열 제외), energy 평탄화, 소성 별칭.
    p = {"peak_stress": 100.0, "peak_strain": 5.0, "peak_vel": 3.2,
         "stress_ts": {"t": [0.0]},
         "energy": {"peak_ie": 10.0, "peak_ke": 7.0, "final_ie": 2.0, "final_ke": 1.0}}
    m = parser._sphere_part_metrics(p)
    assert m["peak_vel"] == 3.2 and "stress_ts" not in m and "energy" not in m
    assert m["peak_ie"] == 10.0 and m["peak_ke"] == 7.0 and m["final_ie"] == 2.0 and m["final_ke"] == 1.0
    assert m["peak_plastic_strain"] == 5.0  # peak_strain 명시 별칭(상류 확인)


def test_ts_with_max_alias():
    assert parser._ts_with_max({"t": [0, 1], "g": [3, 5]}, "g")["max"] == [3, 5]
    assert parser._ts_with_max({"t": [0, 1], "mag": [2, 4]}, "mag")["max"] == [2, 4]
    assert parser._ts_with_max({"t": [0], "max": [9], "g": [1]}, "g")["max"] == [9]  # 기존 max 유지
    assert parser._ts_with_max(None, "g") is None


@pytest.mark.skipif(not _SPHERE_ENRICHED.exists(), reason="enriched sphere 샘플 없음")
def test_sphere_enriched_real_report():
    # 실 enriched 리포트(energy+peak_vel) 를 normalize 가 전부 소비하는지.
    study = parser.parse_html(_read(_SPHERE_ENRICHED))
    keys = set()
    for c in study["cases"]:
        for m in c["parts_metrics"].values():
            keys |= set(m.keys())
    assert "peak_vel" in keys
    assert {"peak_ie", "peak_ke", "final_ie", "final_ke"} <= keys   # energy 평탄화
    assert "peak_plastic_strain" in keys
    # part_series 의 g_ts/disp_ts 에 표준 max 별칭이 붙는지(값이 있는 파트에서).
    data = parser.extract_embedded_data(_read(_SPHERE_ENRICHED))
    for r in data.get("results") or []:
        ck = r.get("folder") or (r.get("angle") or {}).get("name")
        for pid, pk in (r.get("parts") or {}).items():
            if isinstance(pk.get("g_ts"), dict):
                s = parser.part_series(data, "sphere", ck, int(pid))
                assert "max" in s["g_ts"] and "max" in s["disp_ts"]
                return
    pytest.skip("g_ts 있는 파트를 찾지 못함")


def test_maybe_gunzip_roundtrip_passthrough_and_corrupt():
    import gzip as _gz
    from fastapi import HTTPException
    from app.modules.reports.routes import _maybe_gunzip
    html = b"<html><body><script>const DATA={}</script></body></html>"
    gz = _gz.compress(html)
    # .gz 확장자 → 해제 + 확장자 제거
    out, name = _maybe_gunzip(gz, "report.html.gz")
    assert out == html and name == "report.html"
    # 매직바이트로도 감지(확장자 없어도)
    out2, name2 = _maybe_gunzip(gz, "report")
    assert out2 == html and name2 == "report"
    # 비압축은 그대로 통과
    assert _maybe_gunzip(html, "report.html") == (html, "report.html")
    # 손상된 gzip(헤더만) → 400
    with pytest.raises(HTTPException) as ei:
        _maybe_gunzip(b"\x1f\x8bbroken-not-really-gzip", "x.gz")
    assert ei.value.status_code == 400
    # 헤더는 정상인데 deflate 본문이 깨진 경우(zlib.error) 도 500 아니라 400 이어야 한다
    good = _gz.compress(b"A" * 4096)
    corrupt = bytearray(good)
    for i in range(12, min(40, len(corrupt))):   # 본문(deflate) 바이트를 뒤집는다
        corrupt[i] ^= 0xFF
    with pytest.raises(HTTPException) as ei2:
        _maybe_gunzip(bytes(corrupt), "x.html.gz")
    assert ei2.value.status_code == 400


def test_available_metrics_excludes_time_and_series():
    # 시각(_time·time_of_)·시계열(*_ts) 필드는 분석 가능 물리량으로 노출되면 안 된다.
    from types import SimpleNamespace
    from app.modules.reports import services as svc
    cases = [SimpleNamespace(parts_metrics={"1": {
        "peak_stress": 100.0, "peak_ie": 5.0, "peak_plastic_strain": 2.0,
        "peak_ie_time": 3.4e-5, "peak_ke_time": 1.0e-5,
        "time_of_peak_stress": 2.0, "stress_ts": {"t": [0]},
    }})]
    m = svc._available_metrics(cases)
    assert {"peak_stress", "peak_ie", "peak_plastic_strain"} <= set(m)
    assert not ({"peak_ie_time", "peak_ke_time", "time_of_peak_stress", "stress_ts"} & set(m))


@pytest.mark.skipif(not _SPHERE.exists(), reason="sphere 샘플 없음")
def test_cli_analyzes_standalone(capsys):
    # 서버·DB 없이 CLI 가 리포트를 분석하고, analyze 코어를 서비스와 공유하는지.
    from app.reports import analyze, cli
    rc = cli.main([str(_SPHERE), "--do",
                   "summary,available-metrics,angle-stats,directional,scatter", "--metric", "peak_stress"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["summary"]["kind"] == "sphere" and out["summary"]["n_cases"] == 26
    assert "peak_stress" in out["available-metrics"]
    assert out["angle-stats"]["n_groups"] == 22 and out["angle-stats"]["groups"]
    assert out["directional"]["directions"]
    assert out["scatter"]["n_bases"] == 22
    # 코어 1벌 — CLI 결과가 analyze 직접 호출과 동일(서비스도 같은 함수에 위임).
    study = parser.parse_data(parser.extract_embedded_data(_read(_SPHERE)), kind_hint="sphere")
    direct = analyze.angle_group_stats(study["cases"], "sphere", study["parts"], metric="peak_stress")
    assert direct["n_groups"] == out["angle-stats"]["n_groups"]
    assert direct["groups"][0]["stats"]["mean"] == out["angle-stats"]["groups"][0]["stats"]["mean"]


def test_cli_bad_report_errors(capsys, tmp_path):
    from app.reports import cli
    p = tmp_path / "x.html"
    p.write_text("<html>not a report</html>")
    rc = cli.main([str(p), "--do", "summary"])
    assert rc == 2 and "파싱 실패" in capsys.readouterr().err


def test_deferred_koo_data_script():
    # deferred(tier C) 임베드: <script type=application/json id=koo-data>.
    payload = {"positions": [], "results": [], "faces": [], "doe_analysis": {}}
    html = (
        "<html><body>"
        f'<script type="application/json" id="koo-data">{json.dumps(payload)}</script>'
        "</body></html>"
    )
    data = parser.extract_embedded_data(html)
    assert parser.detect_kind(data) == "impact"


def test_extract_braces_in_strings_and_non_json_candidates():
    # raw_decode 로 바꾼 뒤의 계약(10-28) — 문자열 안의 중괄호·이스케이프 따옴표에 속지 않고,
    # 앞뒤의 비-JSON 대입식(JS 객체 리터럴)은 건너뛴다.
    data = {
        "project_name": "p",
        "results": [],
        "parts": {"1": {"name": 'Front\\Metal {x} "q"'}},
        "findings": [{"text": "} { 닫는 괄호가 먼저 온다"}],
    }
    html = (
        "<script>const cfg = {mode: 'x'};\n"
        f"const REPORT_DATA = {json.dumps(data, ensure_ascii=False)};\n"
        "const after = {b: 2};</script>"
    )
    assert parser.extract_embedded_data(html) == data


def test_extract_truncated_json_raises():
    # 잘린 임베드 데이터는 조용히 부분 객체가 되지 않고 ReportParseError 다.
    with pytest.raises(parser.ReportParseError):
        parser.extract_embedded_data('<script>const REPORT_DATA = {"a": [1, 2,</script>')
