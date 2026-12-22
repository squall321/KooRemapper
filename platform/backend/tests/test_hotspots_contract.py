# report_hotspots(view="contract") — 핫스팟 군집을 포털 이월 계약 §9 꼴로(DF-RL8) · 단위 배수 · 요소 없음 · 덱 ref · 차례 · 자르기
"""계획 docs/01-plan/features/cad-revision-loop-1212.plan.md §2.7 · 계약 v1.7 §9 · forks D1 (가)(사용자 확인 전 — pyKooCAE 와 같은 셈).

군집 읽기(parser.hotspot_clusters)는 기존 시험이 지킨다 — 여기서는 그 결과를 계약 꼴로 옮기는 셈을 본다. 상세 데이터는 합성(생성기 압축
꼴 그대로)과 실제 고정본(있을 때만)으로 넣고, 리포트 행은 이 시험이 만든 것만 쓰고 지운다.
"""
from __future__ import annotations

import sys
import uuid
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from sqlalchemy import delete

from app.models import ImpactReport, Session, SessionFile, User
from app.modules.reports import services as svc
from app.reports import parser as P
from app.shared import security, storage

pytestmark = pytest.mark.asyncio(loop_scope="session")
_DEEP = Path("/data/koopark/Test_hs_shell_e2e/report.html")
_SPHERE = Path("/data/koopark/report_fixtures/sphere_hotspot_v1018/report.html")
KEYS = {"deck", "pid", "elem", "xyz_mm", "frame", "quantity", "value", "unit", "time_ms", "run", "reason"}


def _sphere_data():
    a = [{"p": 1, "cr": "von_mises", "cl": [{"c": [1.0, 2.0, 3.0], "r": 1.0, "k": 1, "n": 5, "s": 100.0, "t": 0.0012},
                                            {"c": [1.0, 0.0, 0.0], "r": 0.5, "k": 2, "n": 3, "s": 80.0}]},
         {"p": 2, "cr": "plastic_strain", "cl": [{"c": [0.0, 1.0, 0.0], "r": 2.0, "k": 1, "n": 9, "s": 0.12}]},
         {"p": 2, "cr": "min_principal", "cl": [{"c": [0.0, 1.0, 0.0], "r": 2.0, "k": 1, "n": 9, "s": -300.0, "t": 5e-5}]}]
    return {"parts": {"1": {"name": "Case"}, "2": {"name": "Board"}},
            "results": [{"folder": "Run_A", "angle": {"name": "P0001"}, "parts": {}, "hotspot": a}]}


def _deep_data():
    return {"hotspot": [{"part_id": 4, "criterion": "von_mises", "direction": "max",
                         "clusters": [{"rank": 1, "center": [10.0, 0.0, 0.0], "stress_max": 312.0, "peak_element_id": 1234,
                                       "peak_time": 0.0021},
                                      {"rank": 2, "center": None, "stress_max": 50.0, "peak_element_id": None}]}]}


async def _mk(db, *, kind, unit_system, with_kfile=True):
    u = User(email=f"hc_{uuid.uuid4().hex}@kooremapper.test", password_hash=security.hash_password("x"), is_active=True)
    db.add(u)
    await db.commit()
    await db.refresh(u)
    sid = uuid.uuid4().hex[:26]
    s = Session(id=sid, user_id=u.id, name="hc", storage_path=storage.session_rel_dir(u.id, sid))
    db.add(s)
    await db.flush()
    kf = None
    if with_kfile:
        kf = SessionFile(session_id=sid, filename="model.k", rel_path=f"{s.storage_path}/model.k", kind="input", size_bytes=1,
                         sha256="c" * 64)
        db.add(kf)
        await db.flush()
    rid = uuid.uuid4().hex[:26].upper()
    r = ImpactReport(id=rid, session_id=sid, user_id=u.id, kind=kind, source_kfile_id=kf.id if kf else None,
                     summary={"unit_system": unit_system} if unit_system is not None else {},
                     external_job_key=f"stcx:{uuid.uuid4().int % 10**8}" if kind == "sphere" else None)
    db.add(r)
    await db.commit()
    return u, s, r, kf


async def _drop(db, u, s):
    await db.execute(delete(ImpactReport).where(ImpactReport.session_id == s.id))
    await db.execute(delete(SessionFile).where(SessionFile.session_id == s.id))
    await db.execute(delete(Session).where(Session.id == s.id))
    await db.execute(delete(User).where(User.id == u.id))
    await db.commit()


def _feed(monkeypatch, data, kind):
    async def fake(_db, _r, **_kw):
        return data, kind
    monkeypatch.setattr(svc, "_load_detail_data", fake)


async def test_sphere_clusters_become_contract_rows_of_one_quantity_with_units_and_no_element(db, monkeypatch):
    """양 하나만 — von_mises 먼저(검토 D11 · pyKooCAE 와 같다), 기준을 주면 그 양. 단위 · 차례 · 요소 없음 · 덱 ref."""
    u, s, r, kf = await _mk(db, kind="sphere", unit_system={"id": "ton-mm-s", "detected": True})
    try:
        _feed(monkeypatch, _sphere_data(), "sphere")
        got = await svc.hotspots_contract(db, r, top=20)
        assert got["view"] == "contract" and got["available"] is True and got["total"] == 2 and got["truncated"] is False
        assert got["quantity"] == "von_mises" and got["quantities"] == ["eff_plastic_strain", "min_principal", "von_mises"]
        rows = got["hotspots"]
        assert all(set(x) == KEYS for x in rows), rows[0]
        assert [x["value"] for x in rows] == [100.0, 80.0] and {x["quantity"] for x in rows} == {"von_mises"}
        vm = rows[0]
        assert vm["deck"] == {"session_id": s.id, "file_id": kf.id, "sha256": "c" * 64}
        assert (vm["pid"], vm["elem"], vm["xyz_mm"], vm["frame"], vm["unit"]) == (1, None, None, "initial", "MPa")   # 자리는 비운다(12-22)
        assert vm["time_ms"] == 1.2 and vm["run"] == f"{r.external_job_key}/Run_A"
        assert "요소 번호 없음" in vm["reason"] and "자리를 비웠습니다" in vm["reason"] and "각도 런" in vm["reason"]
        assert all(x["xyz_mm"] is None for x in rows)
        t1 = await svc.hotspots_contract(db, r, top=1)
        assert t1["truncated"] is True and len(t1["hotspots"]) == 1 and t1["total"] == 2
        mp = await svc.hotspots_contract(db, r, criterion="min_principal")
        assert mp["quantity"] == "min_principal" and [x["value"] for x in mp["hotspots"]] == [-300.0] and mp["hotspots"][0]["time_ms"] == 0.05
        eps = await svc.hotspots_contract(db, r, criterion="plastic_strain")
        assert eps["quantity"] == "eff_plastic_strain" and eps["hotspots"][0]["unit"] == "-" and eps["hotspots"][0]["time_ms"] is None
        # quantities 의 값(계약 낱말)으로 다시 불러도 그 양이 나온다 · 목록은 그대로(검토 D11 — eff_plastic_strain 이 빈 목록이었다)
        for q in got["quantities"]:
            again = await svc.hotspots_contract(db, r, criterion=q)
            assert again["quantity"] == q and again["hotspots"] and {x["quantity"] for x in again["hotspots"]} == {q}, (q, again)
            assert again["quantities"] == got["quantities"]
        assert (await svc.hotspots_contract(db, r, criterion="no_such"))["hotspots"] == []
    finally:
        await _drop(db, u, s)


@pytest.mark.parametrize("us, why", [(None, "단위계 기록이 없습니다"), ({"id": "ton-mm-s", "detected": False}, "검출하지 못했습니다"),
                                     ({"id": "ton-mm-ms", "detected": True}, "배수를 모릅니다")])
async def test_unknown_units_leave_place_and_time_null_with_a_reason(db, monkeypatch, us, why):
    u, s, r, _ = await _mk(db, kind="sphere", unit_system=us)
    try:
        _feed(monkeypatch, _sphere_data(), "sphere")
        rows = (await svc.hotspots_contract(db, r))["hotspots"]
        assert all(x["xyz_mm"] is None and x["time_ms"] is None and why in x["reason"] for x in rows), rows[0]
        assert rows[0]["unit"] is None
        eps = (await svc.hotspots_contract(db, r, criterion="plastic_strain"))["hotspots"]
        assert eps[0]["unit"] == "-"
    finally:
        await _drop(db, u, s)


async def test_si_meters_and_seconds_become_mm_and_ms(db, monkeypatch):
    u, s, r, _ = await _mk(db, kind="sphere", unit_system={"id": "SI", "detected": True})
    try:
        _feed(monkeypatch, _sphere_data(), "sphere")
        vm = (await svc.hotspots_contract(db, r))["hotspots"][0]
        assert vm["xyz_mm"] is None and vm["time_ms"] == 1.2 and vm["unit"] == "Pa"
    finally:
        await _drop(db, u, s)


async def test_deep_rows_carry_the_peak_element_and_say_when_the_deck_ref_is_missing(db, monkeypatch):
    u, s, r, _ = await _mk(db, kind="deep", unit_system={"id": "g-mm-ms", "detected": True}, with_kfile=False)
    try:
        _feed(monkeypatch, _deep_data(), "deep")
        rows = (await svc.hotspots_contract(db, r))["hotspots"]
        top = rows[0]
        assert (top["elem"], top["xyz_mm"], top["time_ms"], top["run"]) == (1234, None, 0.0021, f"report:{r.id}")
        assert top["deck"] is None and "원본 K 파일이 없습니다" in top["reason"] and "요소 번호 없음" not in top["reason"]
        assert rows[1]["xyz_mm"] is None and "군집 중심이 없습니다" in rows[1]["reason"] and "피크 요소" in rows[1]["reason"]
    finally:
        await _drop(db, u, s)


async def test_no_clusters_is_said_not_faked(db, monkeypatch):
    u, s, r, _ = await _mk(db, kind="deep", unit_system=None)
    try:
        _feed(monkeypatch, {"hotspot": []}, "deep")
        got = await svc.hotspots_contract(db, r)
        assert got["available"] is False and got["hotspots"] == [] and got["total"] == 0 and got["note"]
    finally:
        await _drop(db, u, s)


@pytest.mark.skipif(not _SPHERE.exists(), reason="새 판 sphere 고정본 없음")
async def test_real_sphere_fixture_rows_are_contract_shaped(db, monkeypatch):
    raw = P.extract_embedded_data(_SPHERE.read_text(encoding="utf-8", errors="replace"))
    u, s, r, _ = await _mk(db, kind="sphere", unit_system=raw.get("unit_system") or {"id": "ton-mm-s", "detected": True})
    try:
        _feed(monkeypatch, raw, "sphere")
        got = await svc.hotspots_contract(db, r, top=500)
        clusters = [c for c in P.hotspot_clusters(raw, top=0)["clusters"] if c.get("stress_max") is not None]
        q = got["quantity"]
        assert q == ("von_mises" if "von_mises" in got["quantities"] else got["quantities"][0])
        assert got["total"] == sum(1 for c in clusters if svc._CONTRACT_QUANTITY.get(c["criterion"], c["criterion"]) == q) > 0
        assert all(set(x) == KEYS and x["elem"] is None and x["quantity"] == q for x in got["hotspots"]), got["total"]
        vals = [abs(x["value"]) for x in got["hotspots"]]
        assert vals == sorted(vals, reverse=True) and len(got["quantities"]) > 1, got["quantities"]
    finally:
        await _drop(db, u, s)


@pytest.mark.skipif(not _DEEP.exists(), reason="deep 고정본 없음")
async def test_real_deep_fixture_rows_keep_the_peak_elements(db, monkeypatch):
    raw = P.extract_embedded_data(_DEEP.read_text(encoding="utf-8", errors="replace"))
    u, s, r, _ = await _mk(db, kind="deep", unit_system=None)
    try:
        _feed(monkeypatch, raw, "deep")
        got = await svc.hotspots_contract(db, r, top=500)
        q = got["quantity"]
        clusters = [c for c in P.hotspot_clusters(raw, top=0)["clusters"] if c.get("stress_max") is not None
                    and svc._CONTRACT_QUANTITY.get(c["criterion"], c["criterion"]) == q]
        assert q == "von_mises" and got["total"] == len(clusters) > 0
        assert {x["elem"] for x in got["hotspots"]} == {c["peak_element_id"] for c in clusters}
        assert all(x["xyz_mm"] is None and "단위계 기록이 없습니다" in x["reason"] for x in got["hotspots"])
    finally:
        await _drop(db, u, s)
