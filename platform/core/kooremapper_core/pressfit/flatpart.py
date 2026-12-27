# flatpart/1 보기의 검사기 — 필수 칸 · 단위 · 층 번호 · 압축 곡선 · 파일 지문을 보고 까닭을 칸 이름과 함께 말한다
"""계약 §2.1 · §2.3. 읽는 쪽이 지어내지 않는다 — 두께 기준이 없으면 거절하고, 모르는 칸은 알리고, 빈칸은 0 으로 채우지 않는다."""
from __future__ import annotations

import csv
import io
import re

from kooremapper_core.pressfit.box import SHA, Box, Notes, Unreadable, is_number
from kooremapper_core.pressfit.column import HEADER, Law

SCHEMA = "flatpart/1"
BASIS = {"free": "누르기 전 두께", "installed": "조립한 뒤 두께"}
UNITS = {"length": "mm", "force": "N", "stress": "MPa", "temperature": "degC", "time": "s"}
STATUS = ("confirmed", "assumed", "missing")
WHEN = ("before_bend", "after_install")
LAW_CELLS = ("curve", "curve_file", "modulus_MPa", "pressed")

# 아는 칸 — 여기 없는 이름은 무시하지 않고 알린다. `specific` · `field_status` 의 안쪽은 부품마다 달라 보지 않는다
CELLS = {
    "": {"schema", "part_uid", "forge", "kind", "name", "revision", "units", "frame", "geometry", "thickness_basis", "layers", "regions", "terminals",
         "bends", "free_spans", "bonds", "through_thickness", "aging", "set_refs", "field_status", "specific", "already_installed", "own_prestress"},
    "revision": {"part_rev", "stage", "date", "source_sha256"},
    "units": set(UNITS),
    "frame": {"origin", "plus_x", "plus_z"},
    "geometry": {"flat_step", "free_state", "terminal_to_terminal_mm", "flex_width_mm"},
    "layers": {"index", "name", "material_ref", "thickness_mm", "tolerance_mm", "regions"},
    "regions": {"name", "outline", "total_thickness_mm", "bendable"},
    "terminals": {"name", "primary", "center_mm", "outward", "insert_direction", "mates_with"},
    "bends": {"name", "order", "line_mm", "inner_radius_mm", "angle_deg", "direction", "heat_formed"},
    "free_spans": {"from_x_mm", "to_x_mm", "comment"},
    "bonds": {"layer", "face", "outline", "partner_uid", "when"},
    "through_thickness": {"layer", *LAW_CELLS, "curve_columns", "curve_sha256", "rate_per_s", "temperature_degC", "permanent_set_ratio"},
    "aging": {"elapsed_days", "temperature_degC", "relaxation_file"},
    "set_refs": {"project", "revision", "body_paths", "deck_part_ids"},
}
_LISTS = {"layers", "regions", "terminals", "bends", "free_spans", "bonds", "through_thickness", "set_refs"}


def blank(v) -> bool:
    return v is None or v == "" or v == [] or v == {}


def plain(v):
    """`_` 로 시작하는 칸(주석)을 뺀 사본."""
    if isinstance(v, dict):
        return {k: plain(x) for k, x in v.items() if not k.startswith("_")}
    return [plain(x) for x in v] if isinstance(v, list) else v


def shape(doc: dict, notes: Notes) -> dict:
    """칸의 꼴(목록 · 객체)을 보고 모르는 칸을 알린다. 꼴이 틀린 칸은 거절 까닭을 남기고 뺀 사본을 돌려준다."""
    out = {}
    for key, value in doc.items():
        if key not in CELLS[""]:
            notes.warn(key, "모르는 칸이라 읽지 않았습니다. 이름이 틀렸는지 확인하십시오.")
        elif blank(value):
            continue
        elif key in _LISTS:
            if not isinstance(value, list) or not all(isinstance(r, dict) for r in value):
                notes.bad(key, "객체의 목록이어야 합니다.")
                continue
            out[key] = value
            for i, row in enumerate(value, 1):
                for k in row.keys() - CELLS[key]:
                    notes.warn(f"{key}[{i}].{k}", "모르는 칸이라 읽지 않았습니다. 이름이 틀렸는지 확인하십시오.")
        elif key in CELLS or key in ("field_status", "specific", "already_installed", "own_prestress"):
            if not isinstance(value, dict):
                notes.bad(key, "객체여야 합니다.")
                continue
            out[key] = value
            for k in value.keys() - CELLS.get(key, value.keys()):
                notes.warn(f"{key}.{k}", "모르는 칸이라 읽지 않았습니다. 이름이 틀렸는지 확인하십시오.")
        else:
            out[key] = value
    return out


def read_curve(raw: bytes) -> tuple[tuple[tuple[float, float], ...], str | None]:
    """압축 곡선 CSV → (점들, 까닭). 까닭이 있으면 쓰지 않는다."""
    try:
        rows = [r for r in csv.reader(io.StringIO(raw.decode("utf-8-sig"))) if any(c.strip() for c in r)]
    except (UnicodeDecodeError, csv.Error) as exc:
        return (), f"CSV 로 읽지 못했습니다({exc})."
    if not rows or ",".join(c.strip() for c in rows[0]) != HEADER:
        return (), f"머리글이 `{HEADER}` 이어야 합니다" + (f"(지금 `{','.join(rows[0])[:80]}`)." if rows else ".")
    try:
        points = tuple((float(a), float(b)) for a, b in rows[1:])
    except ValueError:
        return (), "머리글 아래의 줄마다 수 두 개(압축률, 압력 MPa)만 있어야 합니다."
    return points, curve_fault(points)


def curve_fault(points) -> str | None:
    if len(points) < 2:
        return "점이 두 개 이상이어야 합니다."
    if not all(is_number(v) for p in points for v in p):
        return "수가 아닌 값이 있습니다."
    if tuple(points[0]) != (0.0, 0.0):
        return f"첫 점이 0,0 이어야 합니다(지금 {points[0][0]:g},{points[0][1]:g})."
    for i, ((e0, p0), (e1, p1)) in enumerate(zip(points, points[1:]), 2):
        if e1 <= e0 or p1 <= p0:
            return f"{i}번째 점({e1:g},{p1:g})이 앞 점보다 크지 않습니다. 압축률과 압력 모두 늘어나기만 해야 합니다."
    if points[-1][0] >= 1:
        return f"압축률이 1 이상입니다({points[-1][0]:g}). %로 적었으면 100 으로 나누십시오."
    return None


def check(doc: dict, box: Box, notes: Notes) -> dict[int, Law]:
    """보기 한 벌을 검사해 까닭을 notes 에 적고, 층마다의 눌림 법칙 {층 번호: Law} 를 돌려준다(적지 않은 층은 빠진다)."""
    if doc.get("schema") != SCHEMA:
        notes.bad("schema", f"`{SCHEMA}` 이어야 합니다(지금 {doc.get('schema')!r}).")
    if not isinstance(doc.get("part_uid"), str) or not doc["part_uid"].strip():
        notes.bad("part_uid", "부품 번호가 없습니다. 부품 앱의 항목 번호를 글자로 적으십시오.")
    if doc.get("thickness_basis") not in tuple(BASIS):
        got = doc.get("thickness_basis")
        notes.bad("thickness_basis", ("두께 기준이 없습니다." if blank(got) else f"두께 기준 {got!r} 을 모릅니다.")
                  + " 층 두께가 누르기 전 값이면 free, 조립한 뒤 값이면 installed 를 사람이 적어야 합니다. 겹침을 보고 짐작하지 않습니다.")
    for key, unit in (doc.get("units") or {}).items():
        if key in UNITS and unit != UNITS[key]:
            notes.bad(f"units.{key}", f"{UNITS[key]} 이어야 합니다(지금 {unit!r}). 값을 바꿔 적으십시오.")
    n = _layers(doc, notes)
    laws = _laws(doc, box, notes, n)
    for i, row in enumerate(doc.get("bonds") or [], 1):
        if not _is_layer(row.get("layer"), n):
            notes.bad(f"bonds[{i}].layer", f"없는 층 번호입니다({row.get('layer')!r}).")
        if row.get("when") is not None and row["when"] not in WHEN:
            notes.bad(f"bonds[{i}].when", f"{' · '.join(WHEN)} 가운데 하나여야 합니다(지금 {row['when']!r}).")
    for key, row in (doc.get("field_status") or {}).items():
        if not isinstance(row, dict) or row.get("status") not in STATUS:
            notes.bad(f"field_status.{key}", f"status 가 {' · '.join(STATUS)} 가운데 하나여야 합니다.")
    _prints(doc, box, notes)
    return laws


def _row(doc: dict, field: str) -> dict:
    row = (doc.get("field_status") or {}).get(field)
    return row if isinstance(row, dict) else {}


def _is_layer(v, n: int) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= n


def _layers(doc: dict, notes: Notes) -> int:
    rows = doc.get("layers") or []
    if not rows:
        told = _row(doc, "layers").get("source")
        notes.bad("layers", f"{told}." if told else "층이 없습니다. 아래에서 위로 층마다 index · name · thickness_mm 를 적으십시오.")
    for want, row in enumerate(rows, 1):
        here = f"layers[{want}]"
        if row.get("index") != want or isinstance(row.get("index"), bool):
            notes.bad(f"{here}.index", f"층 번호는 맨 아래가 1 이고 위로 하나씩 늘어야 합니다({want} 이어야 하는데 {row.get('index')!r}).")
        t, tol = row.get("thickness_mm"), row.get("tolerance_mm")
        if not is_number(t) or t <= 0:
            notes.bad(f"{here}.thickness_mm", "두께(mm)가 없습니다." if t is None else f"0 보다 큰 수(mm)여야 합니다(지금 {t!r}).")
        elif t >= 10:
            notes.warn(f"{here}.thickness_mm", f"{t:g} mm 입니다. µm 로 적은 값이 아닌지 확인하십시오.")
        if tol is not None and not all(is_number(x) and x >= 0 for x in (tol if isinstance(tol, list) and len(tol) == 2 else [tol])):
            notes.bad(f"{here}.tolerance_mm", f"0 이상의 수 하나(±) 또는 [아래로, 위로] 여야 합니다(지금 {tol!r}).")
    return len(rows)


def _laws(doc: dict, box: Box, notes: Notes, n: int) -> dict[int, Law]:
    laws: dict[int, Law] = {}
    for i, row in enumerate(doc.get("through_thickness") or [], 1):
        layer, given = row.get("layer"), [k for k in LAW_CELLS if row.get(k) is not None and row.get(k) != ""]
        here = f"through_thickness[{layer if _is_layer(layer, n) else i}]"
        if not _is_layer(layer, n):
            notes.bad(f"{here}.layer", f"없는 층 번호입니다({layer!r}). 층은 {n}장입니다.")
            continue
        if not given:
            continue
        if layer in laws or len(given) > 1:
            notes.bad(here, f"{layer}번 층의 눌림을 두 번 적었습니다. curve_file(또는 curve) · modulus_MPa · pressed: false 가운데 하나만 적으십시오.")
            continue
        value = row[given[0]]
        if given[0] == "pressed":
            if value is not False:
                notes.bad(f"{here}.pressed", "눌리지 않는 층에만 false 로 적습니다. 눌리는 층이면 압축 곡선이나 modulus_MPa 를 적으십시오.")
                continue
            laws[layer] = Law("rigid")
        elif given[0] == "modulus_MPa":
            if not is_number(value) or value <= 0:
                notes.bad(f"{here}.modulus_MPa", f"0 보다 큰 수(MPa)여야 합니다(지금 {value!r}).")
                continue
            laws[layer] = Law("modulus", modulus=float(value))
        else:
            points, fault = _points(row, given[0], box)
            if fault:
                notes.bad(f"{here}.{given[0]}", fault)
                continue
            laws[layer] = Law("curve", points=points)
    return laws


def _points(row: dict, cell: str, box: Box) -> tuple[tuple[tuple[float, float], ...], str | None]:
    if cell == "curve":
        try:
            points = tuple((float(e), float(p)) for e, p in row["curve"])
        except (TypeError, ValueError, OverflowError):
            return (), "[[압축률, 압력 MPa], …] 꼴이어야 합니다."
        return points, curve_fault(points)
    if (cols := row.get("curve_columns")) and ",".join(map(str, cols)) != HEADER:
        return (), f"curve_columns 가 [{HEADER.replace(',', ', ')}] 이어야 합니다."
    key = box.find(str(row["curve_file"]))
    if key is None:
        return (), f"곡선 파일 「{row['curve_file']}」 을 찾지 못했습니다. 같은 세션에 올리십시오."
    try:
        return read_curve(box.read(key))
    except Unreadable as exc:
        return (), str(exc)


_PAIRS = (("file", "sha256"), ("curve_file", "curve_sha256"))


def _prints(v, box: Box, notes: Notes, path: str = "") -> None:
    """지문이 적힌 파일을 실제 바이트와 견준다. 파일이 없으면 견주지 못했다고 말한다."""
    if isinstance(v, list):
        for i, x in enumerate(v, 1):
            _prints(x, box, notes, f"{path}[{i}]")
        return
    if not isinstance(v, dict):
        return
    for name, sha in _PAIRS:
        if isinstance(v.get(name), str) and v.get(sha):
            fingerprint(v[name], v[sha], box, notes, f"{path}.{sha}".lstrip("."))
    for k, x in v.items():
        _prints(x, box, notes, f"{path}.{k}".lstrip("."))


def fingerprint(name: str, sha, box: Box, notes: Notes, field: str, *, required: bool = False) -> bool:
    if not isinstance(sha, str) or not SHA.fullmatch(sha.lower()):
        notes.bad(field, f"「{name}」 의 sha256 은 64자리 16진수여야 합니다(지금 {str(sha)[:20]!r}).")
        return False
    key = box.find(name)
    if key is None:
        (notes.bad if required else notes.warn)(field, f"「{name}」 이 함께 오지 않아 지문을 견주지 못했습니다.")
        return False
    if (got := box.sha256(key)) != sha.lower():
        notes.bad(field, f"「{name}」 의 지문이 적힌 것과 다릅니다(적힌 것 {sha[:12]}…, 실제 {got[:12]}…). 판이 다른 파일입니다.")
        return False
    return True


# ── 앱의 보기 + 사람이 적은 extra ────────────────────────────────────────────

_KEYS = {"layers": "index", "through_thickness": "layer", "regions": "name", "terminals": "name", "bends": "name"}


def merge(view: dict, extra: dict, notes: Notes) -> None:
    """extra 로 빈칸만 채운다. 앱의 값과 다르면 어느 쪽도 이기지 않고 둘 다 보여 주며 거절한다(계약 §2.1)."""
    told = extra.get("field_status") or {}
    filled: list[str] = []
    _fill(view, {k: v for k, v in extra.items() if k not in ("field_status", "schema")}, "", filled, notes)
    status = view.setdefault("field_status", {})
    for path in filled:
        for old in [k for k, r in status.items() if r.get("status") == "missing" and _under(path, k)]:
            del status[old]
        status[path] = _person(next((told[k] for k in sorted(told, key=len, reverse=True) if _under(path, k)), None))
    for key, row in told.items():
        if any(_under(key, p) for p in filled):
            status[key] = _person(row)
        elif row["status"] == "missing":
            status.setdefault(key, row)
        elif not any(_under(p, key) for p in filled):
            notes.warn(f"field_status.{key}", "앱이 준 칸의 상태는 앱이 정합니다. extra 의 표시는 쓰지 않았습니다.")


def _person(row: dict | None) -> dict:
    """사람이 채운 칸의 상태 — 출처를 함께 적은 confirmed 만 확인된 값이다."""
    why = str((row or {}).get("source") or "").strip()
    sure = bool(why) and row["status"] == "confirmed"
    return {"status": "confirmed" if sure else "assumed",
            "source": f"사람이 적음(extra). {why}" if why else "사람이 적음(extra). 확인한 출처를 적지 않음"}


def _under(path: str, key: str) -> bool:
    """path 가 key 이거나 그 안쪽 칸인가. key 는 층 번호 없이 적은 것(`layers.thickness_mm`)도 받는다."""
    return any(p == key or p.startswith((key + ".", key + "[")) for p in (path, re.sub(r"\[[^\]]*\]", "", path)))


def same(a, b) -> bool:
    if is_number(a) and is_number(b):
        return abs(a - b) <= 1e-6 * max(abs(a), abs(b))
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(map(same, a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    return a == b


def clash(field: str, app, person, notes: Notes) -> None:
    say = lambda v: str(v) if len(str(v)) < 120 else str(v)[:117] + "…"
    notes.bad(field, f"앱의 값({say(app)})과 사람이 적은 값({say(person)})이 다릅니다. 어느 쪽이 맞는지 정해 하나로 맞추십시오.", app=app, extra=person)


def _fill(base: dict, add: dict, path: str, filled: list[str], notes: Notes) -> None:
    for key, value in add.items():
        here = f"{path}.{key}" if path else key
        have = base.get(key)
        if blank(value):
            continue
        if not path and key in _KEYS:
            _rows(base, value, key, filled, notes)
        elif blank(have):
            base[key] = value
            filled.append(here)
        elif isinstance(have, dict) and isinstance(value, dict):
            _fill(have, value, here, filled, notes)
        elif not same(have, value):
            clash(here, have, value, notes)


def _rows(base: dict, add: list[dict], key: str, filled: list[str], notes: Notes) -> None:
    by, fixed = _KEYS[key], key == "layers" and bool(base.get(key))
    have = base[key] = list(base.get(key) or [])
    for i, row in enumerate(add, 1):
        name = row.get(by)
        if name is None:
            notes.bad(f"{key}[{i}].{by}", f"어느 것을 채우는지 {by} 로 적으십시오.")
            continue
        here = f"{key}[{name}]"
        mine = next((r for r in have if same(r.get(by), name)), None)
        if mine is None and fixed:
            notes.bad(here, f"앱의 층은 {len(have)}장인데 extra 가 없는 층을 적었습니다. 층은 앱에서 고치십시오.")
        elif mine is None:
            have.append(dict(row))
            filled.append(here)
        elif key == "through_thickness" and _law(mine) and _law(row) and not same(_law(mine), _law(row)):
            clash(here, _law(mine), _law(row), notes)
        else:
            _fill(mine, {k: v for k, v in row.items() if k != by}, here, filled, notes)


def _law(row: dict) -> dict:
    return {k: row[k] for k in LAW_CELLS if row.get(k) is not None}
