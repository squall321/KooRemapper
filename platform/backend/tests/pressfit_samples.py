# 억지끼움 시험의 견본 — 부품 앱 다섯이 내는 JSON 의 꼴과 손으로 쓴 부품 · 설치 정보 묶음. 이름과 값은 모두 지어낸 것이다
import hashlib
import io
import json
import zipfile

SHA = "ab" * 32


def raw(doc) -> bytes:
    return json.dumps(doc, ensure_ascii=False).encode("utf-8")


def curve_csv(*points) -> bytes:
    return ("compressive_strain,pressure_MPa\n" + "".join(f"{e},{p}\n" for e, p in points)).encode()


def hand(uid: str, *layers, basis="free", **more) -> dict:
    """손으로 쓴 부품 — layers 는 (두께, 눌림 칸)."""
    return {"schema": "flatpart/1", "part_uid": uid, "name": uid, "thickness_basis": basis, "_메모": "주석은 읽지 않는다",
            "layers": [{"index": i, "name": f"{uid}-{i}", "thickness_mm": t} for i, (t, _) in enumerate(layers, 1)],
            "through_thickness": [{"layer": i, **law} for i, (_, law) in enumerate(layers, 1) if law], **more}


# ── 부품 앱 다섯 — 파일 이름 → JSON ─────────────────────────────────────────

def thermal_pad(*, deck=False, record=False, curve=True) -> dict[str, dict]:
    """고상 TIM 1.2 mm 를 0.9 mm 자리에. 물성 JSON 은 mm · 비 · MPa, 등록 본문은 mm · % · kPa 다."""
    head = {"app": "ThermalForge", "id": "ST-7001", "version": 3, "name": "시험 패드", "kind": "solid_tim"}
    out = {"properties.json": {**head, "thickness": {"value": 0.9, "unit": "mm"}, "materials": [{"name": "패드재", "thickness": {"value": 1.2, "unit": "mm"}, "properties": []}],
                               "properties": [{"name": "E", "direction": "z", "value": None, "unit": "MPa", "source": "적은 압축 곡선", "confirmed": False,
                                               **({"curve": [[0.2, 0.08], [0.4, 0.4]]} if curve else {})}]}}
    if record:
        out["record.json"] = {"id": "ST-7001", "version": 3, "type": "solid_tim", "body": {"thickness": 1.2, "gap": 0.9, "curve": [[20, 80], [40, 400]], "tol": {"thickness": 0.06, "gap": 0.02}}}
    if deck:
        out["manifest.json"] = {**head, "main": "pad_part.k", "files": [], "parts": [{"pid": 1, "label": "TIM"}], "box": {"min": [0, 0, 0], "max": [12, 9, 0.9], "unit": "mm"},
                                "materials": [{"card": "*MAT_LOW_DENSITY_FOAM", "curve": [[0, 0], [0.3, 0.6]]}], "unverified": ["열 접촉은 확인하지 않음"]}
    return out


def thermal_sheet() -> dict[str, dict]:
    """그라파이트 시트 — 물성 JSON 에는 층이 없고 등록 본문의 층이 µm 인 경우."""
    return {"manifest.json": {"app": "ThermalForge", "id": "GR-7002", "version": 1, "name": "시험 시트", "kind": "graphite", "main": "sheet.k", "files": [], "parts": []},
            "record.json": {"id": "GR-7002", "version": 1, "type": "graphite", "body": {"tol": {"sheet": 10}, "layers": [
                {"name": "점착", "role": "점착", "t": 8}, {"name": "흑연", "role": "그라파이트", "t": 35}, {"name": "보호필름", "role": "필름", "t": 6}]}}}


def fpcb() -> dict[str, dict]:
    made = {"app": "InterconnectForge", "item": "FI-7003", "version": 2, "assembly_version": 5, "files": [{"name": n, "sha256": SHA, "bytes": 1} for n in ("fpcb.k", "fpcb_flat.k", "fpcb_stress.k")]}
    plies = [("덮개아래", "PI", 0.02, None), ("동박", "Cu", 0.012, {"text": "적층 사양서", "checked": True}), ("덮개위", "PI", 0.02, {"text": "추정", "checked": False})]
    return {"report.json": {"manifest": made, "parts": [{"name": "동박_C1", "copper": 0.4, "t": 0.012}], "zones": []},
            "input.json": {"source": {"version": 2, "assembly_version": 5}, "installation": {"thickness": 0.052, "bends": [{"name": "목", "x": 10, "y": 0, "axis": 90, "angle": 180, "radius": 0.5}]},
                           "assembly": {"plies": [{"name": n, "material": m, "t": t, "tol": 0.002, "sources": {"t": s} if s else {}} for n, m, t, s in plies],
                                        "zones": [{"name": "목", "plies": ["덮개아래", "동박", "덮개위"]}]}}}


def cell() -> dict[str, dict]:
    head = {"app": "BatteryForge", "id": "ce11ce11ce11", "version": 4, "name": "시험 셀"}
    return {"materials.json": {**head, "thickness": {"value": 3.6, "unit": "mm"}, "materials": [{"key": "tape", "thickness": {"value": 0.12, "unit": "mm"}}, {"key": "wrap", "thickness": {"value": 0.04, "unit": "mm"}}],
                               "properties": [{"name": "sigma", "direction": "z", "basis": "compression", "unit": "MPa", "source": "앱의 계산", "confirmed": False, "curve": [[0, 0], [0.01, 6.0], [0.05, 30.0]]}]},
            "input.json": {"battery": {"cell": {"thickness": 3.6, "thickness_min": 3.55, "thickness_max": 3.7}, "wrap": {"thickness": 0.04, "tol": 0.004}, "attach": {"thickness": 0.12, "tol": 0.01, "pattern": "strips"},
                                       "sources": {"cell.thickness": "셀 사양서", "attach.thickness": "확인 전"}}, "options": {}}}


def coil() -> dict[str, dict]:
    names = [("보호필름", 0.0, 0.01), ("차폐시트", 0.01, 0.11), ("점착", 0.11, 0.13)]
    return {"properties.json": {"app": "MagneticsForge", "id": "c011c011c011", "version": 1, "name": "시험 코일", "thickness": {"value": 0.13, "unit": "mm"},
                                "layers": [{"name": n, "role": "", "material": f"{n}재", "z0": a, "z1": b} for n, a, b in names], "properties": [], "unconfirmed": ["차폐시트 두께"]},
            "body.json": {"layers": [{"name": n, "t": round(b - a, 6), "tol": [0.001, 0.002], "why": {"t": {"text": "도면", "ok": True}}} for n, a, b in names]}}


def board() -> dict[str, dict]:
    rows = [("윗면 잉크", 0.02), ("윗면 동박", 0.03), ("심재", 0.5), ("아랫면 동박", 0.03), ("아랫면 잉크", 0.025)]
    return {"report.json": {"app": "PCBForge", "id": "b0a4db0a4d00", "version": 1, "name": "시험 보드", "files": [{"name": n, "sha256": SHA} for n in ("bd.k", "bd_dr.k", "bd_warpage.k")], "odb": {"sha256": SHA},
                            "method": {"element": "solid"}, "warpage": {"range": 0.3, "bow_x": 0.2, "bow_y": -0.1, "twist": 0.05}, "unchecked": ["솔더 물성은 확인하지 않음"],
                            "stackup": [{"layer": {"name": n, "type": "", "thickness": t, "material": n}, "top": 0} for n, t in rows]}}


APPS = {"ThermalForge": lambda: thermal_pad(record=True), "InterconnectForge": fpcb, "BatteryForge": cell, "MagneticsForge": coil, "PCBForge": board}


# ── 설치 정보(setinstall/1) ─────────────────────────────────────────────────

COLUMNS = "column,x,y,z,nx,ny,nz,layer,part,enter_mm,leave_mm\n"
# 프레임 – 테이프 0.05 – 폼 0.30 – 테이프 0.05 – 유리. 자리 0.30 mm 에 겹쳐 그렸다
COUPON = [("P1", -1.0, 0.0), ("P2", -0.02, 0.03), ("P3", 0.0, 0.30), ("P4", 0.27, 0.32), ("P5", 0.30, 1.0)]
ROLES = {"P1": ("/판/프레임", "hard"), "P2": ("/판/테이프 아래", "soft"), "P3": ("/판/폼", "soft"), "P4": ("/판/테이프 위", "soft"), "P5": ("/판/유리", "hard")}


def columns_csv(rows=COUPON, count=4) -> str:
    return COLUMNS + "".join(f"{c},{c}.0,0.0,0.0,0.0,0.0,1.0,{i},{k},{lo},{hi}\n" for c in range(1, count + 1) for i, (k, lo, hi) in enumerate(rows, 1))


def install(*, rows=COUPON, roles=None, table=None, files=None, **change) -> dict[str, bytes]:
    """묶음 안의 파일들. change 는 setinstall.json 의 칸을 바꾼다."""
    table = columns_csv(rows) if table is None else table
    parts = [{"key": k, "name": path.rsplit("/", 1)[-1], "path": path, "material": None, "role": role, "role_source": "ledger", "body": "solid", "sheet_thickness_mm": None, "part_uid": None, "deck_pids": [], "thickness_basis": None}
             for k, (path, role) in {**ROLES, **(roles or {})}.items()]
    keys = [k for k, _, _ in rows]
    doc = {"schema": "setinstall/1", "set_ref": {"project": "견본", "revision": "A", "cad_sha256": SHA, "fold_state": {"fold_angle_deg": None}, "stage": None}, "units": {"length": "mm", "volume": "mm3", "area": "mm2"},
           "made_by": {"app": "step_forge", "commit": None}, "parts": parts,
           "columns": {"file": "columns.csv", "sha256": hashlib.sha256(table.encode()).hexdigest(), "grid_mm": 1.0, "grid_source": "person", "count": 4, "truncated": False, "truncated_note": None}, "overlaps": [],
           "order": [{"region": 1, "bottom_to_top": keys, "columns": 4, "method": "midplane"}],
           "seats": [{"region": 1, "hard_below": keys[0], "hard_above": keys[-1], "seat_height_mm": {"min": 0.3, "p50": 0.3, "max": 0.3}, "drawn_thickness_mm": 0.4, "press_mm": {"min": 0.1, "p50": 0.1, "max": 0.1}}],
           "unresolved": [], "field_status": {}} | change
    return {"setinstall.json": raw(doc), "columns.csv": table.encode(), **(files or {})}


def zipped(files: dict[str, bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as zf:
        for name, body in files.items():
            zf.writestr(name, body)
    return out.getvalue()
