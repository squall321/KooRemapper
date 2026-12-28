# 억지끼움 — 부품 보기(flatpart/1) · 설치 정보(setinstall/1) 검사와 누르기 설정 만들기 시험(DB 없이)
"""계약 `docs/01-plan/features/pressfit-flatpart-1227.plan.md`. 손계산 값은 0.05(1.0 MPa) · 0.30(0.5) · 0.05(1.0) 를 높이 0.30 에 넣은 것 — p 0.142857 MPa."""
import copy
import hashlib
import json

import pytest
import yaml

import app.runner.catalog  # noqa: F401  (kooremapper_core 를 sys.path 에 넣는다)
from kooremapper_core import setdeck
from kooremapper_core.pressfit import config, parts, setinstall
from kooremapper_core.pressfit.box import Box, Unreadable, parse_json
from tests import pressfit_samples as S


def box(files) -> Box:
    return Box({k: v if isinstance(v, bytes) else S.raw(v) for k, v in files.items()})


def view(files, extra=None):
    return parts.read(box(files), extra)


def fields(rows) -> set[str]:
    return {r["field"] for r in rows}


def problems(files, extra=None) -> set[str]:
    return fields(view(files, extra).notes.problems)


# ── 앱 다섯 → 보기 ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("app", S.APPS)
def test_each_app_becomes_a_view(app):
    part = view(S.APPS[app](), None if app == "ThermalForge" else {"thickness_basis": "free"})
    assert part.notes.problems == []
    doc = part.view
    assert (part.app, doc["schema"], doc["units"]["length"]) == (app, "flatpart/1", "mm")
    assert doc["part_uid"] and doc["revision"]["part_rev"]
    assert [r["index"] for r in doc["layers"]] == list(range(1, len(doc["layers"]) + 1))
    assert all(r["thickness_mm"] > 0 for r in doc["layers"])
    # 확인되지 않은 값은 모두 상태와 출처가 남는다
    for r in doc["layers"]:
        st = doc["field_status"][f"layers[{r['index']}].thickness_mm"]
        assert st["source"] and st["status"] in ("confirmed", "assumed")


@pytest.mark.parametrize("app", [a for a in S.APPS if a != "ThermalForge"])
def test_thickness_basis_is_never_guessed(app):
    part = view(S.APPS[app]())
    assert "thickness_basis" in fields(part.notes.problems) and part.view["thickness_basis"] is None
    assert part.view["field_status"]["thickness_basis"]["status"] == "missing"


def test_app_units_become_mm_and_mpa():
    # 물성 JSON 에 곡선이 없으면 등록 본문의 % · kPa 를 읽는다 — 20 % · 80 kPa → 0.2 · 0.08 MPa
    part = view(S.thermal_pad(record=True, curve=False))
    assert part.view["through_thickness"] == [{"layer": 1, "curve": [[0, 0], [0.2, 0.08], [0.4, 0.4]]}]
    assert "kPa" in part.view["field_status"]["through_thickness[1]"]["source"]
    assert part.view["layers"][0]["tolerance_mm"] == 0.06
    assert part.view["specific"]["installed_thickness_mm"] == 0.9
    # µm → mm, 공차 % → mm(35 µm 의 10 % = 0.0035)
    sheet = view(S.thermal_sheet(), {"thickness_basis": "free"}).view
    assert [r["thickness_mm"] for r in sheet["layers"]] == [0.008, 0.035, 0.006]
    assert sheet["layers"][1]["tolerance_mm"] == 0.0035 and "µm" in sheet["field_status"]["layers[2].thickness_mm"]["source"]


def test_two_files_of_one_app_must_agree():
    files = S.thermal_pad(record=True)
    files["record.json"]["body"]["curve"][1][1] = 500      # 물성 JSON 은 0.4 MPa 다
    assert "through_thickness[1]" in problems(files)
    files = S.thermal_pad(record=True)
    files["record.json"]["version"] = 9
    assert "part_uid" in problems(files)


def test_board_is_turned_bottom_up():
    layers = view(S.board(), {"thickness_basis": "installed"}).view["layers"]
    assert [r["name"] for r in layers] == ["아랫면 잉크", "아랫면 동박", "심재", "윗면 동박", "윗면 잉크"]
    assert [r["thickness_mm"] for r in layers] == [0.025, 0.03, 0.5, 0.03, 0.02]


def test_confirmed_only_when_the_app_says_so():
    def status(files, extra={"thickness_basis": "free"}):
        table = view(files, extra).view["field_status"]
        return [v["status"] for k, v in sorted(table.items()) if k.startswith("layers[") and k.endswith("thickness_mm")]
    assert status(S.fpcb()) == ["assumed", "confirmed", "assumed"]                 # checked: true 인 동박만
    assert status(S.cell()) == ["assumed", "assumed", "confirmed", "assumed"]      # 「확인 전」 인 테이프는 아니다
    assert status(S.coil()) == ["confirmed", "assumed", "confirmed"]               # 확인 안 된 값 목록의 차폐시트
    del (bare := S.coil())["body.json"]
    assert status(bare) == ["assumed"] * 3                                          # 목록에 없다는 것만으로 확인된 값이 아니다
    assert status(S.board()) == ["assumed"] * 5
    # 계산한 곡선은 확인된 값이 아니다
    assert view(S.cell(), {"thickness_basis": "free"}).view["field_status"]["through_thickness[3]"]["status"] == "assumed"


def test_parts_that_already_carry_their_state():
    pad = view(S.thermal_pad(deck=True))
    assert pad.ok and pad.view["already_installed"]["file"] == "pad_part.k" and pad.report()["press_ready"] is False
    assert view(S.fpcb(), {"thickness_basis": "free"}).view["own_prestress"] | {"why": ""} == {"kind": "stress", "file": "fpcb_stress.k", "on": "fpcb.k", "flat": "fpcb_flat.k", "why": ""}
    own = view(S.board(), {"thickness_basis": "free"}).view["own_prestress"]
    assert (own["kind"], own["file"], own["with"]) == ("refgeom", "bd_warpage.k", "bd_dr.k")


def test_unknown_or_mixed_apps_are_refused():
    assert problems({"a.json": {"app": "SomeForge", "id": "1"}}) == {"app"}
    assert problems({"a.json": {"id": "1"}}) == {"app"}
    assert problems({**S.cell(), **S.board()}) == {"app"}
    assert problems({"a.json": S.raw(S.hand("A", (1, None))), "b.json": S.raw(S.hand("B", (1, None)))}) == {"schema"}


# ── 손으로 쓴 부품 ──────────────────────────────────────────────────────────

FOAM = S.hand("FOAM", (0.05, {"modulus_MPa": 1.0}), (0.30, {"curve": [[0, 0], [0.3, 0.12], [0.6, 0.9]]}))


@pytest.mark.parametrize("cell, field", [("part_uid", "part_uid"), ("thickness_basis", "thickness_basis"), ("layers", "layers"), ("layers.0.index", "layers[1].index"), ("layers.1.thickness_mm", "layers[2].thickness_mm"),
                                         ("through_thickness.0.layer", "through_thickness[1].layer")])
def test_each_required_cell_is_named(cell, field):
    assert view({"f.json": FOAM}).notes.problems == []
    doc = copy.deepcopy(FOAM)
    *path, last = [int(k) if k.isdigit() else k for k in cell.split(".")]
    row = doc
    for k in path:
        row = row[k]
    del row[last]
    assert field in problems({"f.json": doc})


@pytest.mark.parametrize("change, field", [
    ({"units": {"length": "um"}}, "units.length"), ({"thickness_basis": "그림"}, "thickness_basis"), ({"layers": [{"index": 2, "thickness_mm": 1}]}, "layers[1].index"),
    ({"through_thickness": [{"layer": 1, "curve": [[0.1, 0.1], [0.2, 0.2]]}]}, "through_thickness[1].curve"),       # 0,0 에서 시작하지 않음
    ({"through_thickness": [{"layer": 1, "curve": [[0, 0], [0.2, 0.2], [0.3, 0.1]]}]}, "through_thickness[1].curve"),   # 압력이 줄어듦
    ({"through_thickness": [{"layer": 1, "curve": [[0, 0], [20, 0.2]]}]}, "through_thickness[1].curve"),            # % 로 적음
    ({"through_thickness": [{"layer": 1, "modulus_MPa": 1, "pressed": False}]}, "through_thickness[1]"),
    ({"through_thickness": [{"layer": 1, "curve_file": "없음.csv"}]}, "through_thickness[1].curve_file")])
def test_wrong_cells_are_named(change, field):
    assert field in problems({"f.json": FOAM | change})


def test_unknown_cells_warn_and_notes_are_ignored():
    part = view({"f.json": FOAM | {"thicknes": 1, "_출처": "메모", "layers": [{"index": 1, "thickness_mm": 0.05, "color": "검정"}, {"index": 2, "thickness_mm": 0.3}]}})
    assert part.ok and fields(part.notes.warnings) == {"thicknes", "layers[1].color"}


def test_curve_file_is_checked_with_its_print():
    raw = S.curve_csv((0, 0), (0.2, 0.05), (0.5, 0.4))
    doc = S.hand("F", (0.3, {"curve_file": "foam.csv", "curve_sha256": hashlib.sha256(raw).hexdigest()}))
    part = view({"f.json": doc, "foam.csv": raw})
    assert part.ok and part.laws[1].points[-1] == (0.5, 0.4) and part.curve_files == {1: "foam.csv"}
    assert "through_thickness[1].curve_sha256" in problems({"f.json": doc, "foam.csv": raw + b"0.6,0.9\n"})
    del doc["through_thickness"][0]["curve_sha256"]
    for bad in (b"strain,stress\n0,0\n0.2,0.1\n", S.curve_csv((0, 0), (0.2, "x")), S.curve_csv((0, 0))):
        assert "through_thickness[1].curve_file" in problems({"f.json": doc, "foam.csv": bad})


def test_json_is_read_strictly():
    for raw in (b'{"a": 1, "a": 2}', b'{"a": NaN}', b"[1]", b"{"):
        with pytest.raises(Unreadable):
            parse_json(raw, "x.json")


# ── 앱 + extra ──────────────────────────────────────────────────────────────

def test_extra_fills_only_blanks_and_keeps_its_source():
    extra = {"thickness_basis": "free", "through_thickness": [{"layer": 2, "modulus_MPa": 800}, {"layer": 1, "pressed": False}],
             "field_status": {"through_thickness[2]": {"status": "confirmed", "source": "시험 성적서"}, "thickness_basis": {"status": "confirmed"}}}
    table = view(S.fpcb(), extra).view["field_status"]
    assert table["through_thickness[2]"] == {"status": "confirmed", "source": "사람이 적음(extra). 시험 성적서"}
    assert table["thickness_basis"]["status"] == "assumed"          # 출처 없는 confirmed 는 받지 않는다
    assert table["through_thickness[1]"]["status"] == "assumed"


def test_extra_against_the_app_shows_both_values():
    part = view(S.fpcb(), {"thickness_basis": "free", "layers": [{"index": 2, "thickness_mm": 0.018}]})
    row = next(p for p in part.notes.problems if p["field"] == "layers[2].thickness_mm")
    assert (row["app"], row["extra"]) == (0.012, 0.018) and "0.012" in row["text"] and "0.018" in row["text"]
    assert part.view["layers"][1]["thickness_mm"] == 0.012
    assert view(S.fpcb(), {"thickness_basis": "free", "layers": [{"index": 2, "thickness_mm": 0.012}]}).ok        # 같은 값이면 된다
    assert "layers[9]" in problems(S.fpcb(), {"thickness_basis": "free", "layers": [{"index": 9, "thickness_mm": 1}]})
    assert "through_thickness[1]" in problems(S.thermal_pad(), {"through_thickness": [{"layer": 1, "modulus_MPa": 2}]})
    # 앱이 정한 상태를 extra 가 confirmed 로 바꾸지 못한다
    told = view(S.fpcb(), {"thickness_basis": "free", "field_status": {"layers[1].thickness_mm": {"status": "confirmed", "source": "내가"}}})
    assert told.view["field_status"]["layers[1].thickness_mm"]["status"] == "assumed" and "field_status.layers[1].thickness_mm" in fields(told.notes.warnings)


# ── 설치 정보 ───────────────────────────────────────────────────────────────

def read_install(whole=None, **change):
    return setinstall.read(Box.unzip(S.zipped(whole or S.install(**change))))


def test_install_reads_the_seat_height():
    got = read_install()
    assert got.notes.problems == got.notes.warnings == []
    seat = got.report()["seats"][0]
    assert seat["height_mm"] == {"min": 0.3, "p50": 0.3, "max": 0.3} and seat["order"] == ["/판/테이프 아래", "/판/폼", "/판/테이프 위"]
    assert seat["drawn_mm"] == {"/판/테이프 아래": 0.05, "/판/폼": 0.3, "/판/테이프 위": 0.05}


def test_install_in_a_folder_is_found():
    assert setinstall.read(Box.unzip(S.zipped({f"묶음/{k}": v for k, v in S.install().items()}))).ok


GOOD = S.columns_csv()


@pytest.mark.parametrize("table, word", [
    (GOOD.replace("enter_mm", "enter"), "머리글"), (GOOD.replace("0.0,0.0,1.0,2,", "0.0,0.0,0.9,2,", 1), "단위 벡터"), (GOOD.replace(",3,P3,", ",4,P3,", 1), "층 번호"),
    (GOOD.replace(",P3,", ",P9,", 1), "부품 key"), (GOOD.replace("P3,0.0,0.3", "P3,0.3,0.0", 1), "낮습니다"), (GOOD.replace("1,1.0,", "1,7.0,", 1), "기준점"), (GOOD.replace("P3,0.0,", "P3,nan,", 1), "수가 아닌")])
def test_broken_columns_say_where(table, word):
    assert table != GOOD
    rows = [r for r in read_install(table=table).notes.problems if r["field"] == "columns.file"]
    assert rows and word in rows[0]["text"] and "columns.csv" in rows[0]["text"]


def test_install_prints_keys_and_paths():
    files = S.install()
    files["columns.csv"] += b"5,5.0,0,0,0,0,1,1,P1,0,1\n"
    assert fields(read_install(files).notes.problems) == {"columns.sha256"}
    del (files := S.install())["columns.csv"]
    assert fields(read_install(files).notes.problems) == {"columns.sha256"}
    doc = json.loads(S.install()["setinstall.json"])
    twice = copy.deepcopy(doc["parts"])
    twice[1]["path"] = twice[0]["path"]
    assert "parts[2].path" in fields(read_install(parts=twice).notes.problems)
    twice[1]["key"] = "P1"
    assert "parts[2].key" in fields(read_install(parts=twice).notes.problems)
    assert "schema" in fields(read_install(schema="setinstall/2").notes.problems)
    assert "seats[1].hard_above" in fields(read_install(roles={"P5": ("/판/유리", "soft")}).notes.problems)
    assert "unresolved[1].parts" in fields(read_install(unresolved=[{"type": "role_unknown", "parts": ["P7"]}]).notes.problems)
    assert "모르는칸" in fields(read_install(모르는칸=1).notes.warnings)


def _spots(doc, path=()):
    """이 문서의 모든 칸의 자리."""
    inner = doc.items() if isinstance(doc, dict) else enumerate(doc) if isinstance(doc, list) else ()
    return ([path] if path else []) + [p for k, v in inner for p in _spots(v, (*path, k))]


def _put(doc, path, value):
    out = at = copy.deepcopy(doc)
    for k in path[:-1]:
        at = at[k]
    at[path[-1]] = value
    return out


@pytest.mark.parametrize("wrong", [None, "글", -1, [], ["글"], {"글": 1}, 10 ** 400], ids=lambda v: type(v).__name__ + str(v)[:4])
def test_wrong_shapes_never_break_the_reader(wrong):
    """칸 하나가 엉뚱한 꼴이어도 까닭을 말하거나 그 칸만 빼고 읽는다."""
    for files in (*(make() for make in S.APPS.values()), S.thermal_pad(deck=True), {"f.json": FOAM}):
        for name, doc in files.items():
            for path in _spots(doc):
                json.dumps(view({**files, name: _put(doc, path, wrong)}, {"thickness_basis": "free"}).report())
    files = S.install(unresolved=[{"type": "role_unknown", "parts": ["P3"], "columns": 1, "question": "?"}])
    doc = json.loads(files["setinstall.json"])
    for path in _spots(doc):
        json.dumps(read_install({**files, "setinstall.json": S.raw(_put(doc, path, wrong))}).report())


def test_overlap_files_are_checked():
    table = "x,y,z,nx,ny,nz,depth_mm\n0,0,0,0,0,1,0.02\n"
    row = {"a": "P2", "b": "P3", "volume_mm3": 1, "max_normal_depth_mm": 0.02, "file": "overlap_P2_P3.csv", "sha256": hashlib.sha256(table.encode()).hexdigest()}
    assert read_install(overlaps=[row], files={row["file"]: table.encode()}).ok
    assert "overlaps[1].sha256" in fields(read_install(overlaps=[row], files={row["file"]: table.encode() + b"0,0,0,0,0,1,0.03\n"}).notes.problems)


# ── 누르기 설정 ─────────────────────────────────────────────────────────────

def tape(uid):
    return view({"t.json": S.hand(uid, (0.05, {"modulus_MPa": 1.0}))})


def foam(*layers, **more):
    return view({"f.json": S.hand("FOAM", *(layers or [(0.30, {"modulus_MPa": 0.5})]), **more)})


def slots(**change):
    rows = {"below": config.Slot("/판/프레임", [10]), "low": config.Slot("/판/테이프 아래", [20], tape("T-1")), "foam": config.Slot("/판/폼", [30], foam(), method="refgeom"),
            "high": config.Slot("/판/테이프 위", [40], tape("T-2")), "above": config.Slot("/판/유리", [50])} | change
    return [s for s in rows.values() if s]


def build(install=None, rows=None, **more):
    return config.build(install or read_install(), slots() if rows is None else rows, **{"model": "set.k", "setinstall": "x.zip", "drawn": "free", **more})


def test_coupon_config_matches_pressmap():
    got = build()
    assert got["ready"] and got["needs"] == []
    assert got["yaml"] == """model: set.k
drawn: free
source: setinstall
setinstall: x.zip
part_map:
  - {part: "/판/프레임", pid: 10}
  - {part: "/판/테이프 아래", pid: 20}
  - {part: "/판/폼", pid: 30}
  - {part: "/판/테이프 위", pid: 40}
  - {part: "/판/유리", pid: 50}
seats:
  - {name: seat1, hard: [10, 50], order: [20, 30, 40], normal: auto}
layers:
  - {pid: 20, part_uid: "T-1", law: {modulus_MPa: 1.0}, method: stress}
  - {pid: 30, part_uid: "FOAM", law: {modulus_MPa: 0.5}, method: refgeom}
  - {pid: 40, part_uid: "T-2", law: {modulus_MPa: 1.0}, method: stress}
limits: {max_pressure_MPa: 5, min_thickness_ratio: 0.3, min_jacobian: 0.3}
output: pressed.k
"""
    assert yaml.safe_load(got["yaml"]) == got["config"]
    # 손계산 — 계약 §4
    seat = got["preview"][0]
    assert seat["free_mm"] == 0.4 and seat["height_mm"]["p50"] == 0.3
    assert seat["pressure_MPa"]["p50"] == pytest.approx(0.1 / 0.7, abs=1e-9)
    assert [v for row in seat["compression"].values() for v in row] == pytest.approx([1 / 7, 2 / 7, 1 / 7], abs=1e-6)
    assert any("직선으로 봤습니다" in a["effect"] for a in got["assumptions"]) and all(set(a) == {"field", "used", "why", "effect", "part_uid"} for a in got["assumptions"])


def test_stacked_part_becomes_one_series_law():
    # 테이프 - 폼 - 테이프가 덱에서 한 파트(30) — 0.4 / (0.05/1 + 0.3/0.5 + 0.05/1) = 0.571428… MPa
    rows = [("P1", -1.0, 0.0), ("P3", 0.0, 0.40), ("P5", 0.30, 1.0)]
    stack = foam((0.05, {"modulus_MPa": 1.0}), (0.30, {"modulus_MPa": 0.5}), (0.05, {"modulus_MPa": 1.0}))
    got = build(read_install(rows=rows), slots(low=None, high=None, foam=config.Slot("/판/폼", [30], stack)))
    assert got["config"]["layers"] == [{"pid": 30, "part_uid": "FOAM", "law": {"modulus_MPa": pytest.approx(0.4 / 0.7)}, "method": "stress"}]
    assert got["preview"][0]["pressure_MPa"]["p50"] == pytest.approx(0.1 / 0.7, abs=1e-9)
    assert any("직렬" in a["used"] for a in got["assumptions"])
    # 곡선이 하나라도 있으면 합친 곡선 파일 — 압력마다의 눌림이 층별로 셈한 것과 같다
    curved = foam((0.05, {"modulus_MPa": 1.0}), (0.30, {"curve": [[0, 0], [0.3, 0.15], [0.6, 0.6]]}), (0.05, {"pressed": False}))
    got = build(read_install(rows=rows), slots(low=None, high=None, foam=config.Slot("/판/폼", [30], curved)))
    assert got["config"]["layers"][0]["law"] == {"curve": "press_curve_30.csv"}
    lines = [tuple(map(float, r.split(","))) for r in got["curves"]["press_curve_30.csv"].splitlines()[1:]]
    assert lines[0] == (0, 0) and dict((p, e) for e, p in lines)[0.15] == pytest.approx((0.05 * 0.15 + 0.30 * 0.3) / 0.4)
    # 층마다 파트가 다르면 층별 법칙 그대로, 눌리지 않는 층은 thin
    got = build(read_install(rows=rows), slots(low=None, high=None, foam=config.Slot("/판/폼", [31, 32, 33], curved, flipped=True)))
    assert got["config"]["seats"][0]["order"] == [33, 32, 31] and got["config"]["layers"][0] == {"pid": 33, "role": "thin"}


def test_missing_pieces_stop_the_config():
    def needs(**more):
        got = build(**more)
        assert not got["ready"] and got["yaml"] is None and got["config"] is None and got["curves"] == {}
        assert all(r["text"] and r["who"] for r in got["needs"])
        return fields(got["needs"])
    assert needs(drawn=None) == {"drawn"}
    assert needs(rows=slots(foam=config.Slot("/판/폼", [30]))) == {"/판/폼: 부품 정보"}
    assert needs(rows=slots(above=None)) == {"/판/유리: pids"}
    assert needs(rows=slots(foam=config.Slot("/판/폼", [30], foam((0.30, None))))) == {"/판/폼: through_thickness[1]"}
    assert needs(rows=slots(foam=config.Slot("/판/폼", [30], foam((0.20, {"modulus_MPa": 0.5}))))) == {"/판/폼: 두께"}          # 그림은 0.30 이다
    assert needs(rows=slots(foam=config.Slot("/판/폼", [30], foam(basis="installed")))) == {"/판/폼: thickness_basis"}
    assert needs(rows=slots(foam=config.Slot("/판/폼", [20], foam()))) == {"/판/폼: pids"}                                        # 테이프와 같은 번호
    assert needs(rows=slots(foam=config.Slot("/판/폼", [30, 31], foam()))) == {"/판/폼: pids"}
    assert needs(rows=slots(extra=config.Slot("/판/없음", [60]))) == {"parts: /판/없음"}
    assert needs(limits={"max_pressure_MPa": -1}) == {"limits.max_pressure_MPa"} and needs(regions=[7]) == {"regions"}
    own = {"own_prestress": {"kind": "stress", "file": "f.k"}}
    assert needs(rows=slots(foam=config.Slot("/판/폼", [30], foam(**own)))) == {"/판/폼: own_prestress"}


def test_seats_without_a_layer_are_left_out():
    """단단한 부품 둘이 층 없이 겹친 자리 — StepForge 는 그려진 두께 0 · 음수 높이로 낸다."""
    doc = json.loads(S.install()["setinstall.json"])
    bare = {"region": 2, "hard_below": "P1", "hard_above": "P5", "seat_height_mm": {"min": -0.1, "p50": -0.1, "max": -0.1}, "drawn_thickness_mm": 0.0, "press_mm": {"min": 0.1, "p50": 0.1, "max": 0.1}}
    line = {"region": 2, "bottom_to_top": ["P1", "P5"], "columns": 1, "method": "outside"}
    got = build(read_install(order=[*doc["order"], line], seats=[*doc["seats"], bare]))
    assert got["ready"] and [s["name"] for s in got["config"]["seats"]] == ["seat1"]
    assert [r["region"] for r in got["left_out"]] == [2] and "누를 층이 없는" in got["left_out"][0]["why"]
    only = build(read_install(order=[*doc["order"], line], seats=[*doc["seats"], bare]), regions=[2])
    assert not only["ready"] and fields(only["needs"]) == {"setinstall: seats"}


def test_open_seats_and_clashes():
    ask = lambda kind, *who: [{"type": kind, "parts": list(who), "columns": 3, "question": "어느 쪽이 아래인가?"}]
    assert fields(build(read_install(unresolved=ask("order_cycle", "P2", "P3")))["needs"]) == {"setinstall: unresolved(order_cycle)"}
    far = {"P8": ("/판/먼 부품", "soft")}
    got = build(read_install(roles=far, unresolved=ask("order_cycle", "P8") + ask("no_hard_above", "P3")))
    assert got["ready"] and [r["parts"] for r in got["left_out"]] == ["/판/먼 부품", "/판/폼"]
    table = "x,y,z,nx,ny,nz,depth_mm\n"
    clash = {"volume_mm3": 1, "max_normal_depth_mm": None, "file": "o.csv", "sha256": hashlib.sha256(table.encode()).hexdigest()}
    files = {"o.csv": table.encode()}
    assert fields(build(read_install(files=files, overlaps=[{"a": "P1", "b": "P5", **clash}]))["needs"]) == {"setinstall: overlaps"}
    got = build(read_install(files=files, roles={"P9": ("/판/나사", "hard")}, overlaps=[{"a": "P1", "b": "P9", **clash}]))
    assert got["ready"] and fields(got["warnings"]) == {"setinstall: overlaps"}


def test_truncated_table_is_an_assumption():
    cols = json.loads(S.install()["setinstall.json"])["columns"]
    got = build(read_install(columns={**cols, "truncated": True, "truncated_note": "앞의 네 자리만"}, roles={"P8": ("/판/먼 부품", "soft")}))
    row = next(a for a in got["assumptions"] if a["field"] == "setinstall: columns")
    assert got["ready"] and row["why"] == "앞의 네 자리만" and "/판/먼 부품" in row["effect"]


def test_role_read_from_a_name_is_an_assumption():
    rows = json.loads(S.install()["setinstall.json"])["parts"]
    rows[2]["role_source"] = "name"
    assert "/판/폼: role" in fields(build(read_install(parts=rows))["assumptions"])


def test_deck_pids_of_the_bundle():
    rows = json.loads(S.install()["setinstall.json"])["parts"]
    for r, pid in zip(rows, (10, 20, 30, 40, 50)):
        r["deck_pids"] = [pid]
    rows[0]["deck_pids"] = [10, 11]
    ready = [config.Slot(s.path, [], s.part, s.method) for s in slots() if s.part]
    got = build(read_install(parts=rows), ready)
    assert got["ready"] and got["config"]["seats"][0]["hard"] == [[10, 11], [50]] and "part_map" not in got["config"]
    assert fields(build(read_install(parts=rows), slots(high=config.Slot("/판/테이프 위", [99], tape("T-2")), below=None))["needs"]) == {"/판/테이프 위: pids"}


def test_bodies_of_details_take_the_numbers_of_the_deck_record():
    """켠 상세의 몸체 — 번호는 켤 때마다 달라 켠 덱의 기록이 설치 정보의 번호보다 앞선다."""
    rows = json.loads(S.install()["setinstall.json"])["parts"]
    for r in rows[1:4]:
        r.update(part_uid="FOAM" if r["key"] == "P3" else None, body_uid=f"uid-{r['key']}")
    rows[2]["deck_pids"] = [7]                                                          # 원본 덱에서 읽은 옛 번호
    install, bare = read_install(parts=rows), lambda s: config.Slot(s.path, [], s.part, s.method)
    assert install.ok and fields(install.notes.warnings) == set() and install.report()["parts"][2]["body_uid"] == "uid-P3"
    deck = {"/판/테이프 아래": [20], "/판/폼": [30], "/판/테이프 위": [40]}
    frame, low, soft, high, glass = slots()
    got = build(install, [frame, bare(low), bare(soft), bare(high), glass], bodies=deck)
    assert got["ready"] and got["config"] == build()["config"]                          # 번호를 사람이 적은 것과 같은 설정이고 part_map 에 모두 있다
    assert got["from_deck"] == [{"path": p, "pids": n} for p, n in deck.items()]
    clash = build(install, [frame, bare(low), config.Slot("/판/폼", [31], foam()), bare(high), glass], bodies=deck)
    assert fields(clash["needs"]) == {"/판/폼: pids"} and "켠 덱의 기록에 있는 덱 파트 번호(30)" in clash["needs"][0]["text"]
    several = build(install, [frame, bare(low), bare(soft), bare(high), glass], bodies={**deck, "/판/폼": [30, 31]})
    assert fields(several["needs"]) == {"/판/폼: pids"} and "파트 2개(30, 31)" in several["warnings"][0]["text"]
    # 층의 차례를 적으면 그대로 쓴다
    told = build(install, [frame, bare(low), config.Slot("/판/폼", [31, 30], foam((0.15, {"modulus_MPa": 0.5}), (0.15, {"modulus_MPa": 0.5}))), bare(high), glass], bodies={**deck, "/판/폼": [30, 31]})
    assert told["ready"] and told["config"]["seats"][0]["order"] == [20, 31, 30, 40]


def test_bodies_that_share_one_part_stop_only_the_seat_they_are_in():
    """적층 셸 — 덱의 파트 하나가 몸체 여럿이다. 그 층을 누르는 자리만 까닭과 함께 멈추고, 다른 자리는 그대로 짓는다."""
    far = {"P8": ("/판/시트/graphite_1", "thin"), "P9": ("/판/시트/adhesive_1", "thin")}
    deck = {path: [80] for path, _ in far.values()}
    got = build(read_install(roles=far), bodies=deck)
    assert got["ready"] and got["config"] == build()["config"] and fields(got["warnings"]) == {"setinstall: columns"}, got["needs"]      # 견본의 표에 없는 부품이라는 말뿐이다
    # 파트가 여럿이고 파트마다 층이 다 든 셸도 같다
    zones = build(read_install(roles=far), bodies={path: [80, 81] for path in deck})
    assert zones["ready"] and zones["config"] == build()["config"] and fields(zones["warnings"]) == {"setinstall: columns"}
    rows = [("P1", -1.0, 0.0), ("P8", 0.0, 0.02), ("P9", 0.02, 0.05), ("P3", 0.0, 0.30), ("P5", 0.30, 1.0)]
    frame, _, soft, _, glass = slots()
    got = build(read_install(rows=rows, roles=far), [frame, soft, glass], bodies=deck)
    (need,) = got["needs"]
    assert not got["ready"] and need["field"] == "/판/시트/graphite_1: pids" and "파트 80 하나가 몸체 2개(/판/시트/graphite_1, /판/시트/adhesive_1)" in need["text"]
    # 기록에 없는 겹침은 사람이 잘못 적은 것이다 — 앞과 같이 묻는다
    wrong = build(rows=slots(high=config.Slot("/판/테이프 위", [20], tape("T-2"))))
    assert fields(wrong["needs"]) == {"/판/테이프 위: pids"} and "도 씁니다" in wrong["needs"][0]["text"]


def test_bodies_are_found_by_the_end_of_the_path():
    """지은 과제의 path 는 맨 앞 과제 이름만 다르다. 과제 이름에 / 가 들 수 있어 rel 과 몸체 이름으로 끝을 맞춘다."""
    body = lambda pid, name, uid: {"pid": pid, "name": name, "body": name, "body_uid": uid}
    record = {"slots": [{"slot": "/폰/set.step/판/칩", "rel": "set.step/판/칩", "pids_in": [body(42, "die", "u1"), body(43, "lid", "u2"), body(44, "lid", "u2")]},
                        {"slot": "/폰/겉/set.step/판/칩", "rel": "겉/set.step/판/칩", "pids_in": [body(52, "die", "u1")]}],
              "cad_only": [{"slot": "/폰/set.step/판/띠", "groups": [], "why": "조각이 없음"}]}
    at = "/폰 · 칩/상세/set.step/판/"
    found, notes = setdeck.body_pids(record, {at + "칩/die": "u1", at + "칩/lid": "u2", "/폰 · 칩/상세/겉/set.step/판/칩/die": "u1"})
    assert found == {at + "칩/die": [42], at + "칩/lid": [43, 44], "/폰 · 칩/상세/겉/set.step/판/칩/die": [52]} and notes == []
    found, notes = setdeck.body_pids(record, {at + "칩/die": "다른 번호", at + "띠/pad": "u3", at + "나사/head": "u4"})
    assert found == {} and [n["text"].split(" — ")[1] for n in notes] == [at + "칩/die", at + "띠/pad", at + "나사/head"]
    assert "body_uid" in notes[0]["text"] and "조각이 없음" in notes[1]["text"] and "이 덱에 없는" in notes[2]["text"]
    assert setdeck.body_pids(None, {}) == ({}, []) and "기록이 없습니다" in setdeck.body_pids(None, {"/a": "u"})[1][0]["text"]
    assert "on.setdeck.json" in setdeck.body_pids(None, {"/a": "u"}, "on.setdeck.json")[1][0]["text"]


def test_already_installed_and_thin_parts_are_not_pressed():
    rows = [("P1", -1.0, 0.0), ("P3", 0.0, 0.90), ("P5", 0.90, 1.8)]
    got = build(read_install(rows=rows), slots(low=None, high=None, foam=config.Slot("/판/폼", [30], view(S.thermal_pad(deck=True)))))
    assert got["config"]["layers"] == [{"pid": 30, "role": "thin"}] and any("두 번" in a["effect"] for a in got["assumptions"])
    got = build(read_install(roles={"P2": ("/판/연성기판", "thin")}), slots(low=config.Slot("P2", [20], view(S.fpcb(), {"thickness_basis": "free"}))))
    assert got["config"]["layers"][0] == {"pid": 20, "role": "thin"} and any(a["used"].startswith("fpcb_stress.k") for a in got["assumptions"])


def test_installed_drawing_carries_the_free_thickness():
    rows = [("P1", -1.0, 0.0), ("P3", 0.0, 0.20), ("P5", 0.20, 1.0)]
    got = build(read_install(rows=rows), slots(low=None, high=None), drawn="installed")
    assert got["config"]["layers"][0]["free_thickness_mm"] == 0.3 and got["preview"][0]["press_mm"]["p50"] == pytest.approx(0.1)


def test_beyond_the_curve_is_said():
    short = foam((0.30, {"curve": [[0, 0], [0.1, 0.05]]}))
    seat = build(rows=slots(foam=config.Slot("/판/폼", [30], short)))["preview"][0]
    assert seat["pressure_MPa"]["p50"] is None and "곡선의 끝" in seat["note"]
