# StepForge 가 낸 setinstall/1 묶음의 검사기 — 부품 키 · 층 번호 · 단위 법선 · 지문을 보고 자리마다의 높이를 센다
"""계약 §3(1.5). 부품을 가리키는 열쇠는 `path` 이고 `key` 는 이 묶음 안의 번호다. 역할을 모르는 부품을 무른 것으로 보지 않는다."""
from __future__ import annotations

import csv
import io
import math
from dataclasses import dataclass, field
from functools import cached_property
from statistics import median

from kooremapper_core.pressfit.box import SHA, Box, Notes, Unreadable, is_number, number
from kooremapper_core.pressfit.flatpart import BASIS, fingerprint, plain

SCHEMA = "setinstall/1"
NAME = "setinstall.json"
ROLES = ("hard", "soft", "thin", "unknown")
COLUMNS = ("column", "x", "y", "z", "nx", "ny", "nz", "layer", "part", "enter_mm", "leave_mm")
DEPTHS = ("x", "y", "z", "nx", "ny", "nz", "depth_mm")
UNITS = {"length": "mm", "volume": "mm3", "area": "mm2"}
WORDS = {"role": ROLES, "role_source": ("ledger", "name", "person"), "body": ("solid", "sheet"), "thickness_basis": tuple(BASIS)}
METHODS = ("ledger", "outside", "midplane", "person")
# 단단한 면이 한쪽에 없는 자리는 누르지 않을 뿐이다. 나머지는 그 자리의 층을 알 수 없어 설정을 내지 못한다
OPEN = ("no_hard_below", "no_hard_above")
BLOCKING = ("fully_buried", "order_cycle", "role_unknown", "sheet_thickness_unknown")
CELLS = {
    "": {"schema", "set_ref", "units", "made_by", "parts", "columns", "overlaps", "order", "seats", "unresolved", "field_status"},
    "parts": {"key", "name", "path", "material", "role", "role_source", "body", "sheet_thickness_mm", "part_uid", "body_uid", "deck_pids", "thickness_basis"},
    "columns": {"file", "sha256", "grid_mm", "grid_source", "count", "truncated", "truncated_note"},
    "overlaps": {"a", "b", "volume_mm3", "max_normal_depth_mm", "p90_normal_depth_mm", "area_mm2", "field_volume_mm3", "file", "sha256"},
    "order": {"region", "bottom_to_top", "columns", "method"},
    "seats": {"region", "hard_below", "hard_above", "seat_height_mm", "drawn_thickness_mm", "press_mm"},
    "unresolved": {"type", "parts", "columns", "question"},
}
_UNIT = 1e-3        # 단위 법선의 길이가 1 에서 벗어나도 되는 만큼


@dataclass
class Install:
    """설치 정보 한 묶음. columns 는 자리마다 [(부품 key, 들어간 높이, 나온 높이), …] 아래에서 위로."""
    doc: dict = field(default_factory=dict)
    notes: Notes = field(default_factory=Notes)
    columns: list[list[tuple[str, float, float]]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.notes.problems

    @property
    def parts(self) -> dict[str, dict]:
        return {p["key"]: p for p in self.doc.get("parts") or []}

    def by_path(self) -> dict[str, dict]:
        return {p["path"]: p for p in self.doc.get("parts") or []}

    def inner(self, seat: dict) -> list[str]:
        """이 자리의 두 단단한 면 사이에 있는 부품을 아래에서 위로."""
        row = next(o for o in self.doc["order"] if o["region"] == seat["region"])
        stack, below, above = row["bottom_to_top"], seat["hard_below"], seat["hard_above"]
        lo = stack.index(below) + 1 if below in stack else 0
        hi = stack.index(above, lo) if above in stack[lo:] else len(stack)
        return stack[lo:hi]

    @cached_property
    def chains(self) -> dict[tuple[str, ...], list[list[tuple[str, float, float]]]]:
        """지나는 부품의 차례가 같은 자리끼리 묶은 것."""
        out: dict = {}
        for rows in self.columns:
            out.setdefault(tuple(k for k, _, _ in rows), []).append(rows)
        return out

    def measure(self, seat: dict) -> dict:
        """columns.csv 에서 이 자리를 다시 센다 — 층의 차례가 그대로인 자리만. near 는 두 단단한 면 사이에서 이 자리의 부품과 함께 나오는 모든 부품,
        other_columns 는 order 의 어느 구역에도 없는 차례로 지나는 자리의 수다."""
        want, known, heights, thick, near, stray = self.inner(seat), {tuple(o["bottom_to_top"]) for o in self.doc["order"]}, [], {}, set(), 0
        for keys, group in self.chains.items():
            if seat["hard_below"] not in keys or seat["hard_above"] not in keys[(lo := keys.index(seat["hard_below"])) + 1:]:
                continue
            hi = keys.index(seat["hard_above"], lo + 1)
            between = keys[lo + 1:hi]
            if not set(want) & set(between):
                continue
            near |= set(between)
            if list(between) != want:
                stray += 0 if keys[lo:hi + 1] in known else len(group)
                continue
            heights += [rows[hi][1] - rows[lo][2] for rows in group]
            for i, k in enumerate(between, lo + 1):
                thick.setdefault(k, []).extend(rows[i][2] - rows[i][1] for rows in group)
        return {"columns": len(heights), "other_columns": stray, "near": near, "drawn_mm": {k: number(median(v)) for k, v in thick.items()},
                "height_mm": {"min": number(min(heights)), "p50": number(median(heights)), "max": number(max(heights))} if heights else None}

    def uncovered(self) -> list[str]:
        """눌리거나 따라 움직이는 부품인데 잰 기둥이 하나도 지나지 않은 것(path)."""
        seen = {k for keys in self.chains for k in keys}
        return [p["path"] for p in self.doc.get("parts") or [] if p.get("role") in ("soft", "thin") and p["key"] not in seen]

    def report(self) -> dict:
        out = {"kind": "setinstall", "ok": self.ok, "problems": self.notes.problems, "warnings": self.notes.warnings}
        if not self.ok:
            return out
        parts, name = self.parts, lambda k: self.parts[k]["path"]
        seats = []
        for s in self.doc.get("seats") or []:
            got = self.measure(s)
            seats.append({"region": s["region"], "hard_below": name(s["hard_below"]), "hard_above": name(s["hard_above"]), "order": [name(k) for k in self.inner(s)],
                          "columns": got["columns"], "other_columns": got["other_columns"], "height_mm": got["height_mm"], "drawn_mm": {name(k): v for k, v in got["drawn_mm"].items()}})
        c = self.doc["columns"]
        return {**out, "set_ref": self.doc.get("set_ref"), "made_by": self.doc.get("made_by"),
                "parts": [{k: p.get(k) for k in ("path", "name", "role", "role_source", "body", "sheet_thickness_mm", "part_uid", "body_uid", "deck_pids", "thickness_basis")} for p in parts.values()],
                "columns": {"count": len(self.columns), "grid_mm": c.get("grid_mm"), "truncated": bool(c.get("truncated")), "truncated_note": c.get("truncated_note")},
                "seats": seats, "overlaps": [{**{k: o.get(k) for k in ("max_normal_depth_mm", "volume_mm3")}, "a": name(o["a"]), "b": name(o["b"])} for o in self.doc.get("overlaps") or []],
                "unresolved": [{**u, "parts": [name(k) for k in u.get("parts") or []]} for u in self.doc.get("unresolved") or []], "uncovered": self.uncovered()}


def read(box: Box) -> Install:
    """묶음(zip)을 검사한다. 상자 맨 위(또는 폴더 하나 안)의 setinstall.json 에서 시작한다."""
    out = Install()
    notes, key = out.notes, box.find(NAME)
    if key is None:
        notes.bad(NAME, f"묶음 안에 {NAME} 이 없습니다. StepForge 가 낸 zip 을 그대로 주십시오.")
        return out
    try:
        out.doc = doc = plain(box.json(key))
    except Unreadable as exc:
        notes.bad(NAME, str(exc))
        return out
    if doc.get("schema") != SCHEMA:
        notes.bad("schema", f"`{SCHEMA}` 이어야 합니다(지금 {doc.get('schema')!r}).")
        return out
    if not _shape(doc, notes):
        return out
    for k, unit in (doc.get("units") or {}).items():
        if k in UNITS and unit != UNITS[k]:
            notes.bad(f"units.{k}", f"{UNITS[k]} 이어야 합니다(지금 {unit!r}).")
    ref = doc.get("set_ref") or {}
    if not SHA.fullmatch(str(ref.get("cad_sha256"))):
        notes.warn("set_ref.cad_sha256", "CAD 의 지문이 없어 설치 정보가 낡았는지 나중에 가릴 수 없습니다.")
    _parts(doc, notes)
    _stacks(doc, notes)
    if notes.problems:
        return out
    _columns(out, box)
    for i, o in enumerate(doc.get("overlaps") or [], 1):
        here = f"overlaps[{i}]"
        if fingerprint(o["file"], o.get("sha256"), box, notes, f"{here}.sha256", required=True):
            for _ in _rows(box, o["file"], DEPTHS, notes, here):
                pass
    return out


def _shape(doc: dict, notes: Notes) -> bool:
    for k in doc.keys() - CELLS[""]:
        notes.warn(k, "모르는 칸이라 읽지 않았습니다.")
    for key in ("parts", "overlaps", "order", "seats", "unresolved"):
        rows = doc.setdefault(key, [])
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            notes.bad(key, "객체의 목록이어야 합니다.")
            continue
        for k in sorted({k for r in rows for k in r} - CELLS[key]):
            notes.warn(f"{key}[].{k}", "모르는 칸이라 읽지 않았습니다.")
    for key in ("columns", "units", "set_ref", "made_by"):
        if not isinstance(doc.setdefault(key, {}), dict):
            notes.bad(key, "객체여야 합니다.")
    if isinstance(doc["columns"], dict):
        for k in doc["columns"].keys() - CELLS["columns"]:
            notes.warn(f"columns.{k}", "모르는 칸이라 읽지 않았습니다.")
    return not notes.problems


def _parts(doc: dict, notes: Notes) -> None:
    keys, paths = set(), set()
    if not doc["parts"]:
        notes.bad("parts", "부품이 없습니다.")
    for i, p in enumerate(doc["parts"], 1):
        here = f"parts[{i}]"
        for cell, seen in (("key", keys), ("path", paths)):
            if not isinstance(p.get(cell), str) or not p[cell]:
                notes.bad(f"{here}.{cell}", "비어 있습니다.")
            elif p[cell] in seen:
                notes.bad(f"{here}.{cell}", f"「{p[cell]}」 이 두 번 나옵니다. " + ("path 는 부품을 가리키는 유일한 열쇠입니다." if cell == "path" else "key 는 묶음 안에서 하나여야 합니다."))
            else:
                seen.add(p[cell])
        for cell, words in WORDS.items():
            if p.get(cell) not in words and (p.get(cell) is not None or cell == "role"):
                notes.bad(f"{here}.{cell}", f"{' · '.join(words)} 가운데 하나여야 합니다(지금 {p.get(cell)!r}).")
        if p.get("body") == "sheet" and p.get("sheet_thickness_mm") is not None and not (is_number(p["sheet_thickness_mm"]) and p["sheet_thickness_mm"] > 0):
            notes.bad(f"{here}.sheet_thickness_mm", "0 보다 큰 수(mm)여야 합니다.")
        pids = p.get("deck_pids") or []
        if not isinstance(pids, list) or not all(isinstance(v, int) and not isinstance(v, bool) and v > 0 for v in pids):
            notes.bad(f"{here}.deck_pids", "덱 파트 번호(양의 정수)의 목록이어야 합니다.")


def _stacks(doc: dict, notes: Notes) -> None:
    parts, regions = {p["key"]: p for p in doc["parts"] if isinstance(p.get("key"), str)}, set()

    def known(field_name, *keys) -> bool:
        lost = [k for k in keys if k not in list(parts)]
        if lost:
            notes.bad(field_name, f"parts 에 없는 부품 key 입니다({', '.join(map(repr, lost[:5]))}).")
        return not lost
    for i, o in enumerate(doc["order"], 1):
        here, stack = f"order[{i}]", o.get("bottom_to_top")
        if not isinstance(o.get("region"), int) or o["region"] in regions:
            notes.bad(f"{here}.region", f"구역 번호(정수)가 없거나 두 번 나옵니다({o.get('region')!r}).")
        else:
            regions.add(o["region"])
        if not isinstance(stack, list) or not stack:
            notes.bad(f"{here}.bottom_to_top", "아래에서 위로 적은 부품 key 의 목록이어야 합니다.")
        else:
            known(f"{here}.bottom_to_top", *stack)
        if o.get("method") is not None and o["method"] not in METHODS:
            notes.bad(f"{here}.method", f"{' · '.join(METHODS)} 가운데 하나여야 합니다(지금 {o['method']!r}).")
    seated = set()
    for i, s in enumerate(doc["seats"], 1):
        here = f"seats[{i}]"
        if s.get("region") not in list(regions) or s["region"] in seated:
            notes.bad(f"{here}.region", f"order 에 없거나 두 번 나온 구역입니다({s.get('region')!r}).")
        else:
            seated.add(s["region"])
        if not isinstance(s.get("seat_height_mm") or {}, dict):
            notes.bad(f"{here}.seat_height_mm", "{min, p50, max} 객체여야 합니다.")
        if known(here, s.get("hard_below"), s.get("hard_above")):
            for side in ("hard_below", "hard_above"):
                if (role := parts[s[side]].get("role")) != "hard":
                    notes.bad(f"{here}.{side}", f"단단한 부품(role hard)이어야 하는데 「{parts[s[side]].get('path')}」 은 {role} 입니다.")
    for i, o in enumerate(doc["overlaps"], 1):
        known(f"overlaps[{i}]", o.get("a"), o.get("b"))
        if not isinstance(o.get("file"), str):
            notes.bad(f"overlaps[{i}].file", "겹침 CSV 의 이름이 없습니다.")
    for i, u in enumerate(doc["unresolved"], 1):
        if isinstance(whose := u.get("parts") or [], list):
            known(f"unresolved[{i}].parts", *whose)
        else:
            notes.bad(f"unresolved[{i}].parts", "부품 key 의 목록이어야 합니다.")
        if u.get("type") not in OPEN + BLOCKING:
            notes.warn(f"unresolved[{i}].type", f"모르는 종류입니다({u.get('type')!r}). 정해지지 않은 자리로 봅니다.")


def _rows(box: Box, name: str, header: tuple[str, ...], notes: Notes, here: str):
    """CSV 를 한 줄씩 — 머리글 · 수 · 단위 법선을 보고, 첫 잘못에서 멈춘다. (줄 번호, {칸: 값}) 을 준다."""
    try:
        reader = csv.reader(io.StringIO(box.read(box.find(name)).decode("utf-8-sig")))
        head = tuple(c.strip() for c in next(reader, []))
        if head != header:
            notes.bad(here, f"{name} 의 머리글이 `{','.join(header)}` 이어야 합니다(지금 `{','.join(head)[:120]}`).")
            return
        for line, cells in enumerate(reader, 2):
            if not cells:
                continue
            if len(cells) != len(header):
                notes.bad(here, f"{name} {line}번째 줄의 칸 수가 {len(header)} 이 아닙니다({len(cells)}).")
                return
            row = dict(zip(header, cells))
            try:
                row = {k: v if k in ("column", "part") else int(v) if k == "layer" else float(v) for k, v in row.items()}
            except ValueError as exc:
                notes.bad(here, f"{name} {line}번째 줄에 수가 아닌 값이 있습니다({exc}).")
                return
            if not all(math.isfinite(v) for v in row.values() if isinstance(v, float)):
                notes.bad(here, f"{name} {line}번째 줄에 수가 아닌 값이 있습니다.")
                return
            size = math.sqrt(row["nx"] ** 2 + row["ny"] ** 2 + row["nz"] ** 2)
            if abs(size - 1) > _UNIT:
                notes.bad(here, f"{name} {line}번째 줄의 법선이 단위 벡터가 아닙니다(길이 {size:.4g}).")
                return
            yield line, row
    except (Unreadable, UnicodeDecodeError, csv.Error) as exc:
        notes.bad(here, f"{name}: {exc}")


def _columns(out: Install, box: Box) -> None:
    c, notes, parts = out.doc["columns"], out.notes, out.parts
    if not isinstance(c.get("file"), str):
        notes.bad("columns.file", "자리 표(columns.csv)의 이름이 없습니다.")
        return
    if not is_number(c.get("grid_mm")) or c["grid_mm"] <= 0:
        notes.bad("columns.grid_mm", "격자 간격(mm)이 0 보다 큰 수여야 합니다.")
    if not fingerprint(c["file"], c.get("sha256"), box, notes, "columns.sha256", required=True):
        return
    seen: dict[str, tuple[tuple, list]] = {}
    for line, r in _rows(box, c["file"], COLUMNS, notes, "columns.file"):
        at = tuple(r[k] for k in COLUMNS[1:7])
        place, rows = seen.setdefault(r["column"], (at, []))
        fault = ("모르는 부품 key 「" + r["part"] + "」 입니다" if r["part"] not in parts
                 else f"{r['column']}번 자리의 기준점이나 법선이 앞 줄과 다릅니다" if at != place
                 else f"{r['column']}번 자리의 층 번호가 1 부터 하나씩 늘지 않습니다({len(rows) + 1} 이어야 하는데 {r['layer']})" if r["layer"] != len(rows) + 1
                 else f"나온 높이({r['leave_mm']:g})가 들어간 높이({r['enter_mm']:g})보다 낮습니다" if r["leave_mm"] < r["enter_mm"] else None)
        if fault:
            notes.bad("columns.file", f"{c['file']} {line}번째 줄 — {fault}.")
            return
        rows.append((r["part"], r["enter_mm"], r["leave_mm"]))
    out.columns = [rows for _, rows in seen.values()]
    lines = sum(map(len, out.columns))
    if not notes.problems and isinstance(c.get("count"), int) and c["count"] not in (len(out.columns), lines):
        notes.bad("columns.count", f"적힌 수({c['count']})가 {c['file']} 의 자리 수({len(out.columns)})나 줄 수({lines})와 다릅니다.")
