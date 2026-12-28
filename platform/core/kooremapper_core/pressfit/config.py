# 설치 정보(setinstall/1)와 부품 보기(flatpart/1)를 합쳐 pressmap 설정을 만든다
"""꼭 필요한 것이 빠지면 설정을 내지 않고 무엇을 누가 적어야 하는지 `needs` 로 말한다. 짐작해서 채운 값은 모두 `assumptions` 에 남는다.

`pressmap` 설정의 꼴은 여기 두 곳에만 있다 — 칸은 `_config`, 글(YAML)은 `yaml_text`. 정본은 C++ `pressmap` 이다.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field

from kooremapper_core.pressfit.box import is_number, number
from kooremapper_core.pressfit.column import Law, csv_text, series
from kooremapper_core.pressfit.flatpart import BASIS
from kooremapper_core.pressfit.parts import Part
from kooremapper_core.pressfit.setinstall import OPEN, Install

LIMITS = {"max_pressure_MPa": 5, "min_thickness_ratio": 0.3, "min_jacobian": 0.3}
METHODS = ("stress", "refgeom")
_THICK = 0.02            # 공차가 없을 때 그려진 두께와 적힌 두께가 달라도 되는 몫

STEPFORGE, PERSON = "StepForge 에서 설치 정보를 낸 사람", "이 설정을 만드는 사람"


@dataclass
class Slot:
    """부품 하나 — 설치 정보의 path 와 덱 파트 번호, 그 부품의 보기. 층마다 파트가 다른 덱이면 pids 를 1번 층부터 차례로 적는다."""
    path: str
    pids: list[int] = field(default_factory=list)
    part: Part | None = None
    method: str = "stress"
    flipped: bool | None = None      # 이 부품의 1번 층이 위로 가게 들어갔나


@dataclass
class _Work:
    needs: list[dict] = field(default_factory=list)
    warnings: list[dict] = field(default_factory=list)
    assumptions: list[dict] = field(default_factory=list)
    curves: dict[str, str] = field(default_factory=dict)

    def need(self, field_name: str, text: str, who: str) -> None:
        if (row := {"field": field_name, "text": text, "who": who}) not in self.needs:
            self.needs.append(row)

    def assume(self, field_name: str, used: str, why: str, effect: str, part_uid=None) -> None:
        self.assumptions.append({"field": field_name, "used": used, "why": why, "effect": effect, "part_uid": part_uid})


def build(install: Install, slots: list[Slot], *, model: str, setinstall: str, drawn: str | None = None, regions: list | None = None,
          limits: dict | None = None, output: str = "pressed.k", deck_parts: set[int] | None = None, bodies: dict[str, list[int]] | None = None) -> dict:
    """설정 한 벌. deck_parts 는 덱의 파트 표에 있는 번호(모르면 None), bodies 는 켠 덱의 기록에서 찾은 상세의 몸체 {path: 파트 번호}.
    돌려주는 것 — ready · needs · yaml · config · curves(함께 둘 곡선 CSV) · assumptions · warnings · preview · left_out · from_deck."""
    w = _Work()
    out = {"kind": "pressmap_config", "ready": False, "needs": w.needs, "yaml": None, "config": None, "curves": w.curves,
           "assumptions": w.assumptions, "warnings": w.warnings, "preview": [], "left_out": [], "from_deck": []}
    for p in install.notes.problems:
        w.need(f"setinstall: {p['field']}", p["text"], STEPFORGE)
    w.warnings += [{**r, "field": f"setinstall: {r['field']}"} for r in install.notes.warnings]
    for s in slots:
        if s.part:
            for p in s.part.notes.problems:
                w.need(f"{s.path}: {p['field']}", p["text"], "부품 앱 담당이나 extra 를 적는 사람")
            w.warnings += [{**r, "field": f"{s.path}: {r['field']}"} for r in s.part.notes.warnings]
    for key, value in (limits or {}).items():
        if key not in LIMITS or not is_number(value) or value <= 0:
            w.need(f"limits.{key}", f"{' · '.join(LIMITS)} 만 0 보다 큰 수로 적습니다(지금 {value!r}).", PERSON)
    if w.needs:
        return out

    seats = _choose(install, regions, w, out["left_out"])
    linked = {k: pids for k, p in install.parts.items() if (pids := (bodies or {}).get(p["path"]))}
    table = _table(install, slots, linked, w)
    if not seats or w.needs:
        return out
    keys = {k for s in seats for k in (s["hard_below"], s["hard_above"], *install.inner(s))}
    out["from_deck"] = [{"path": install.parts[k]["path"], "pids": linked[k]} for k in linked if k in keys]
    _shared(install, seats, linked, w)
    if w.needs:
        return out
    drawn = _drawn(install, keys, drawn, w)
    _open_questions(install, seats, w, out["left_out"])
    _roles(install, keys, w)
    rows, layers = [], {}
    for s in seats:
        got = _seat(install, s, table, drawn, w, layers)
        out["preview"].append(got.pop("preview"))
        rows.append(got)
    _coverage(install, w)
    if deck_parts and (lost := sorted({pid for k in keys if k in table for pid in table[k].pids} - deck_parts)):
        w.warnings.append({"field": "pids", "text": f"{model} 의 파트 표에 없는 번호입니다({', '.join(map(str, lost))}). 번호가 맞는지 보십시오."})
    if w.needs:
        w.curves.clear()
        return out
    part_map = [{"part": install.parts[k]["path"], "pid": pid} for k in install.parts if k in keys and (k in linked or not install.parts[k].get("deck_pids")) for pid in table[k].pids]
    out["config"] = _config(model, drawn, setinstall, part_map, rows, [r for got, _ in layers.values() for r in got], {**LIMITS, **(limits or {})}, output)
    out["yaml"], out["ready"] = yaml_text(out["config"]), True
    return out


def _choose(install: Install, regions, w: _Work, left: list) -> list[dict]:
    seats = install.doc["seats"]
    if not seats:
        w.need("setinstall: seats", "단단한 면 사이의 자리가 하나도 없습니다. 부품의 역할(단단함 · 무름 · 얇음)이 정해졌는지 보고 다시 내십시오.", STEPFORGE)
    if regions is None:
        return _with_layers(install, seats, w, left)
    if lost := [r for r in regions if r not in [s["region"] for s in seats]]:
        w.need("regions", f"설치 정보에 없는 자리입니다({', '.join(map(str, lost))}). 있는 자리는 {', '.join(str(s['region']) for s in seats)} 입니다.", PERSON)
    left += [{"region": s["region"], "why": "고르지 않은 자리"} for s in seats if s["region"] not in regions]
    return _with_layers(install, [s for s in seats if s["region"] in regions], w, left)


def _with_layers(install: Install, seats: list[dict], w: _Work, left: list) -> list[dict]:
    """단단한 면 둘이 바로 맞붙거나 겹친 자리는 누를 층이 없다 — 빼고 말한다(겹친 것은 overlaps 의 경고가 따로 말한다)."""
    bare = [s for s in seats if not install.inner(s)]
    left += [{"region": s["region"], "why": "단단한 면 사이에 누를 층이 없는 자리"} for s in bare]
    if seats and len(bare) == len(seats):
        w.need("setinstall: seats", "단단한 면 사이에 누를 층이 있는 자리가 없습니다. 층의 역할(무름 · 얇음)이 정해졌는지 보고 다시 내십시오.", STEPFORGE)
    return [s for s in seats if s not in bare]


def _table(install: Install, slots: list[Slot], linked: dict[str, list[int]], w: _Work) -> dict[str, Slot]:
    """부품 key → 자리. 열쇠는 path 이고, 묶음 안의 key 는 편의로만 받는다. 켠 덱의 기록(linked)이나 설치 정보의 deck_pids 는 빈 곳만 채운다. 새 파트의 번호는
    켤 때마다 달라 상세의 몸체는 기록이 앞선다."""
    paths, table, used = install.by_path(), {}, {}
    many = Counter(pid for pids in linked.values() for pid in pids)
    for s in slots:
        p = paths.get(s.path) or install.parts.get(s.path)
        if p is None:
            w.need(f"parts: {s.path}", f"설치 정보에 이 path 의 부품이 없습니다. 있는 path 는 {', '.join(list(paths)[:6])}{' …' if len(paths) > 6 else ''} 입니다.", PERSON)
        elif p["key"] in table:
            w.need(f"parts: {s.path}", "같은 부품을 두 번 적었습니다.", PERSON)
        else:
            table[p["key"]] = s
        if s.method not in METHODS:
            w.need(f"{s.path}: method", f"{' · '.join(METHODS)} 가운데 하나여야 합니다(지금 {s.method!r}).", PERSON)
    for key, p in install.parts.items():
        told, s, whose = linked.get(key) or p.get("deck_pids") or [], table.get(key), "켠 덱의 기록에 있는" if key in linked else "설치 정보의"
        if told and s and s.pids and sorted(told) != sorted(s.pids):
            w.need(f"{p['path']}: pids", f"{whose} 덱 파트 번호({', '.join(map(str, told))})와 적은 번호({', '.join(map(str, s.pids))})가 다릅니다. 어느 쪽이 맞는지 정하십시오.", PERSON)
        elif told and not (s and s.pids) and (len(told) == 1 or p["role"] == "hard"):
            table.setdefault(key, Slot(path=p["path"])).pids = list(told)
        elif key in linked and not (s and s.pids) and all(many[pid] == 1 for pid in told):          # 몸체 여럿이 나눠 쓰는 파트는 _shared 가 자리마다 본다
            w.warnings.append({"field": f"{p['path']}: pids", "text": f"켠 덱에서 파트 {len(told)}개({', '.join(map(str, told))})로 나뉜 몸체입니다. 층의 차례는 기록에 없으므로 1번 층부터 적으십시오."})
        for pid in table[key].pids if key in table else []:
            if (was := used.setdefault(pid, key)) != key and not (pid in linked.get(key, ()) and pid in linked.get(was, ())):
                w.need(f"{p['path']}: pids", f"덱 파트 {pid} 을 「{install.parts[was]['path']}」 도 씁니다. 번호를 확인하십시오.", PERSON)
    return table


def _shared(install: Install, seats: list[dict], linked: dict[str, list[int]], w: _Work) -> None:
    """켠 상세의 파트 하나가 몸체 여럿(적층 셸 · 등가 판)인데 한 자리에 함께 드는 것 — 층마다 누를 수 없어 멈춘다. 다른 자리의 것은 두어도 된다."""
    told = set()
    for s in seats:
        whose: dict[int, list[str]] = {}
        for k in dict.fromkeys((s["hard_below"], *install.inner(s), s["hard_above"])):
            for pid in linked.get(k, ()):
                whose.setdefault(pid, []).append(install.parts[k]["path"])
        for pid, paths in whose.items():
            if len(paths) > 1 and pid not in told:
                told.add(pid)
                w.need(f"{paths[0]}: pids", f"켠 덱에서 파트 {pid} 하나가 몸체 {len(paths)}개({', '.join(paths[:5])}{' …' if len(paths) > 5 else ''})입니다. 누르는 자리에서는 층마다 파트가 달라야 합니다. "
                                            "부품 앱에서 층마다 파트를 나눈 모델 수준으로 내어 다시 켜거나, regions 로 다른 자리만 고르십시오.", PERSON)


def _drawn(install: Install, keys: set[str], drawn: str | None, w: _Work) -> str | None:
    """그려진 메시가 누르기 전인지 조립한 뒤인지. 사람이 적은 것과 설치 정보의 것이 다르면 멈추고, 둘 다 없으면 묻는다."""
    told = {install.parts[k]["thickness_basis"] for k in keys if install.parts[k]["role"] == "soft" and install.parts[k].get("thickness_basis")}
    if drawn is None and len(told) == 1:
        return told.pop()
    if drawn not in BASIS:
        w.need("drawn", "덱에 그려진 무른 부품이 누르기 전 두께(free)인지 조립한 뒤 두께(installed)인지 적으십시오. 겹쳐 있다고 짐작하지 않습니다.", PERSON)
    elif told - {drawn}:
        w.need("drawn", f"적은 기준({drawn})과 설치 정보의 두께 기준({', '.join(sorted(told))})이 다릅니다. 어느 쪽이 맞는지 정하십시오.", PERSON)
    return drawn


def _roles(install: Install, keys: set[str], w: _Work) -> None:
    """부품 이름만 보고 정한 역할은 가정이다 — 무른 부품을 단단하다고 읽었으면 자리부터 틀린다."""
    said = {"hard": "단단함", "soft": "무름", "thin": "얇음"}
    for p in (install.parts[k] for k in install.parts if k in keys):
        if p.get("role_source") == "name":
            w.assume(f"{p['path']}: role", said.get(p["role"], p["role"]), "층 장부나 사람이 아니라 부품 이름에서 읽은 역할", "역할이 다르면 자리의 위아래와 눌리는 층이 바뀝니다", p.get("part_uid"))


def _open_questions(install: Install, seats: list[dict], w: _Work, left: list) -> None:
    """정해지지 않은 자리와 단단한 것끼리의 겹침 — 고른 자리에 걸리면 멈추고, 아니면 넣지 않은 것으로 적는다."""
    parts, name = install.parts, lambda ks: ", ".join(install.parts[k]["path"] for k in ks)
    ends = [{s["hard_below"], s["hard_above"]} for s in seats]
    near = set().union(*ends, *(install.measure(s)["near"] | set(install.inner(s)) for s in seats))
    for u in install.doc["unresolved"]:
        whose, what = u.get("parts") or [], str(u.get("question") or u.get("type"))
        if u.get("type") in OPEN:
            left.append({"parts": name(whose), "why": f"위나 아래에 단단한 면이 없는 곳은 누르지 않습니다({u.get('columns', '?')}자리). {what}"})
        elif not whose or near & set(whose):
            w.need(f"setinstall: unresolved({u.get('type')})", f"{name(whose) or '어느 부품인지 적히지 않은 자리'} — {what}", STEPFORGE)
        else:
            left.append({"parts": name(whose), "why": f"정해지지 않은 자리({u.get('type')}). 고른 자리의 부품이 아니라 두었습니다. {what}"})
    for o in install.doc["overlaps"]:
        pair = {o["a"], o["b"]}
        if parts[o["a"]]["role"] == parts[o["b"]]["role"] == "hard":
            deep = o.get("max_normal_depth_mm")
            text = f"{name([o['a'], o['b']])} — 단단한 것끼리 {'' if deep is None else f'{deep:g} mm '}겹쳐 있습니다. 눌러서 풀 문제가 아닙니다."
            if pair in ends:
                w.need("setinstall: overlaps", text + " 설계를 고치십시오.", "설계 담당")
            else:
                w.warnings.append({"field": "setinstall: overlaps", "text": text})
    for k in near - set().union(*ends):
        if parts[k]["role"] == "unknown":
            w.need(f"{parts[k]['path']}: role", "단단한지 무른지 얇은지 모르는 부품이 자리에 끼어 있습니다. 무른 것으로 짐작하지 않습니다. 역할을 정해 다시 내십시오.", STEPFORGE)


def _seat(install: Install, seat: dict, table: dict[str, Slot], drawn, w: _Work, layers: dict[int, dict]) -> dict:
    parts, got, here = install.parts, install.measure(seat), f"setinstall: seats[{seat['region']}]"
    hard, order, stack = [], [], []
    for k in (seat["hard_below"], *install.inner(seat), seat["hard_above"]):
        p, s, end = parts[k], table.get(k), k in (seat["hard_below"], seat["hard_above"])
        if s is None or not s.pids:
            w.need(f"{p['path']}: pids", ("자리의 단단한 면입니다. " if end else "") + "덱 파트 번호를 적으십시오.", PERSON)
        elif end:
            hard.append(s.pids)
        elif k not in layers:
            layers[k] = _soft(p, s, got["drawn_mm"].get(k), drawn, w) if p["role"] == "soft" else (_thin(p, s, w), None)
        if s and s.pids and not end and layers[k][0]:
            order += [row["pid"] for row in layers[k][0]]
            stack.append((p["path"], layers[k][1] or [(got["drawn_mm"].get(k, 0.0), Law("rigid"))]))
    told = (seat.get("seat_height_mm") or {}).get("p50")
    if got["height_mm"] is None:
        w.need(here, "이 자리의 층 차례대로 지나는 줄이 columns.csv 에 하나도 없습니다. 자리와 표가 맞지 않는 묶음입니다.", STEPFORGE)
    elif is_number(told) and not got["height_mm"]["min"] - 1e-3 <= told <= got["height_mm"]["max"] + 1e-3:
        w.warnings.append({"field": here, "text": f"적힌 자리 높이 {told:g} mm 가 표에서 센 범위({got['height_mm']['min']:g} ~ {got['height_mm']['max']:g} mm) 밖입니다."})
    if got["other_columns"]:
        w.warnings.append({"field": here, "text": f"이 부품들을 지나지만 order 에 없는 차례인 줄이 {got['other_columns']}개 있습니다. 설치 정보에서 차례가 정해지지 않은 곳입니다."})
    flat = [p[0] if len(p) == 1 else p for p in hard]
    name = f"seat{seat['region']}"
    return {"name": name, "hard": flat if all(isinstance(v, int) for v in flat) else hard, "order": order, "normal": "auto", "preview": _preview(name, seat, got, stack)}


def _thin(p: dict, s: Slot, w: _Work) -> list[dict]:
    if s.part and (own := s.part.view.get("own_prestress")):
        w.assume(f"{p['path']}: own_prestress", f"{own.get('file')} 을 그대로 씀", own.get("why", ""), "이 파일을 덱에 함께 넣지 않으면 초기응력이 빠집니다", s.part.uid)
    return [{"pid": pid, "role": "thin"} for pid in _in_order(p, s, w)]


def _in_order(p: dict, s: Slot, w: _Work) -> list[int]:
    """덱에서 아래에서 위로의 파트 번호."""
    if len(s.pids) > 1 and s.flipped is None:
        w.assume(f"{p['path']}: flipped", "1번 층이 아래인 채로 들어감", "뒤집혀 들어가는지 적지 않음(flipped)", "뒤집혔으면 층마다의 응력이 거꾸로 놓입니다", s.part.uid if s.part else None)
    return s.pids[::-1] if s.flipped else list(s.pids)


def _soft(p: dict, s: Slot, seen: float | None, drawn, w: _Work) -> tuple[list[dict], list[tuple[float, Law]] | None]:
    """눌리는 부품 하나 → (설정의 층 줄, 손계산에 쓸 [(자유 두께, 법칙)])."""
    path, part, nothing = p["path"], s.part, ([], None)
    if part is None:
        w.need(f"{path}: 부품 정보", "눌리는 부품인데 두께와 눌림을 모릅니다. 부품 앱의 JSON 이나 손으로 쓴 flatpart/1 을 주십시오.", "부품의 물성을 아는 사람")
        return nothing
    if part.view.get("already_installed"):
        w.assume(f"{path}: already_installed", "두께가 그대로인 층으로 두고 초기응력을 적지 않음", part.view["already_installed"].get("why", ""), "초기응력을 더하면 누름을 두 번 셉니다", part.uid)
        return _thin(p, s, w), None
    if own := part.view.get("own_prestress"):
        w.need(f"{path}: own_prestress", f"이미 제 초기응력을 가진 부품입니다({own.get('file')}). 누르는 응력을 더하면 같은 요소에 응력이 두 번 적힙니다. 얇은 부품(thin)이면 역할을 고쳐 다시 내십시오.", STEPFORGE)
        return nothing
    if needs := part.press_needs():
        for n in needs:
            w.need(f"{path}: {n['field']}", n["text"], n["who"])
        return nothing
    if p.get("part_uid") and p["part_uid"] != part.uid:
        w.need(f"{path}: part_uid", f"설치 정보의 부품 번호({p['part_uid']})와 부품 정보의 번호({part.uid})가 다릅니다.", PERSON)
    if len(s.pids) not in (1, len(part.layers)):
        w.need(f"{path}: pids", f"층이 {len(part.layers)}장인 부품입니다. 덱에서 한 파트면 번호 하나를, 층마다 파트가 다르면 1번 층부터 {len(part.layers)}개를 적으십시오(지금 {len(s.pids)}개).", PERSON)
        return nothing
    _same_thickness(path, part, seen, drawn, w)
    w.assumptions += [{**a, "field": f"{path}: {a['field']}"} for a in part.assumptions()]
    column = [(r["thickness_mm"], part.laws[r["index"]]) for r in part.layers]

    def row(pid: int, thick: float, law: Law, ready: str | None) -> dict:
        if law.kind == "rigid":
            return {"pid": pid, "role": "thin"}
        # 그려진 것이 조립한 뒤 형상이면 pressmap 이 누르기 전 두께를 알 길이 없어 함께 적는다
        return {"pid": pid, "part_uid": part.uid, "law": _law(pid, law, ready, w), "method": s.method, **({"free_thickness_mm": number(thick)} if drawn == "installed" else {})}
    if len(s.pids) > 1:
        rows = {pid: row(pid, t, law, part.curve_files.get(i)) for i, (pid, (t, law)) in enumerate(zip(s.pids, column), 1)}
        return [rows[pid] for pid in _in_order(p, s, w)], column
    total, law = series(column)
    if len(column) > 1:
        w.assume(f"{path}: law", f"층 {len(column)}장을 직렬로 합친 " + (f"탄성계수 {law.modulus:.4g} MPa" if law.kind == "modulus" else "압축 곡선"), "덱에서 한 파트라 층마다 다른 법칙을 줄 수 없음",
                 "압력과 전체 눌림은 층별로 셈한 것과 같지만, 층마다 다른 눌림과 응력은 나오지 않습니다", part.uid)
    return [row(s.pids[0], total, law, part.curve_files.get(1) if len(column) == 1 else None)], column


def _law(pid: int, law: Law, ready: str | None, w: _Work) -> dict:
    """설정에 적을 법칙. 세션에 이미 있는 곡선 파일은 그대로 가리키고, 앱의 곡선 · 합친 곡선은 새 CSV 로 낸다."""
    if law.kind == "modulus":
        return {"modulus_MPa": float(f"{law.modulus:.9g}")}
    name = ready or f"press_curve_{pid}.csv"
    if not ready:
        w.curves[name] = csv_text(law.points)
    return {"curve": name}


def _same_thickness(path: str, part: Part, seen: float | None, drawn, w: _Work) -> None:
    """그려진 것이 누르기 전 형상이면 그 두께가 부품 정보의 두께와 같아야 한다 — 다르면 어느 두께로 눌렀는지 알 수 없다."""
    if seen is None or drawn != "free":
        return
    slack = 0.0
    for r in part.layers:
        tol = r.get("tolerance_mm")
        slack += max(tol) if isinstance(tol, list) else tol or 0.0
    if abs(seen - part.thickness) > max(slack, _THICK * part.thickness):
        w.need(f"{path}: 두께", f"CAD 에 그려진 두께 {seen:g} mm 와 부품 정보의 누르기 전 두께 {part.thickness:g} mm 가 다릅니다. 그림이 조립한 뒤 두께이면 drawn 을 installed 로, 아니면 한쪽을 고치십시오.", PERSON)


def _coverage(install: Install, w: _Work) -> None:
    c = install.doc["columns"]
    lost = install.uncovered()
    if c.get("truncated"):
        w.assume("setinstall: columns", f"{len(install.columns)}자리까지만 잰 표를 씀", c.get("truncated_note") or "다 재지 못함(어디까지인지 적히지 않음)",
                 "재지 못한 곳의 자리 높이는 모릅니다" + (f". 한 자리도 재지 못한 부품: {', '.join(lost)}" if lost else ""))
    elif lost:
        w.warnings.append({"field": "setinstall: columns", "text": f"한 자리도 재지 않은 부품이 있습니다({', '.join(lost)})."})


def _preview(name: str, seat: dict, got: dict, stack: list[tuple[str, list[tuple[float, Law]]]]) -> dict:
    """손계산 — 자리 높이의 가운데 값과 가장 낮은 곳에서 압력과 눌림. 거절은 pressmap 이 한다."""
    out = {"seat": name, "region": seat["region"], "columns": got["columns"], "height_mm": got["height_mm"]}
    column = [row for _, rows in stack for row in rows]
    if got["height_mm"] is None or not column:
        return out
    total, law = series(column)
    press = {k: total - got["height_mm"][k] for k in ("p50", "min")}
    out.update(free_mm=number(total), press_mm={"p50": number(press["p50"]), "max": number(press["min"])})
    if press["min"] <= 0:
        return {**out, "note": "틈이 있어 눌리지 않습니다"}
    if law.kind == "rigid":
        return {**out, "note": "눌리는 층이 없는데 두께의 합이 자리보다 큽니다"}
    p, worst = (law.pressure(max(press[k], 0) / total) for k in ("p50", "min"))
    out["pressure_MPa"] = {"p50": None if p is None else number(p), "max": None if worst is None else number(worst)}
    if p is not None:
        out["compression"] = {path: [round(row.strain(p), 6) for _, row in rows] for path, rows in stack}
    if worst is None:
        out["note"] = "압축 곡선의 끝을 넘게 눌립니다. pressmap 이 거절합니다 — 더 눌린 곳까지 잰 곡선이 필요합니다"
    return out


# ── 설정의 꼴(정본은 C++ pressmap) ───────────────────────────────────────────

def _config(model: str, drawn: str, setinstall: str, part_map: list[dict], seats: list[dict], layers: list[dict], limits: dict, output: str) -> dict:
    """part_map 은 설치 정보에 덱 파트 번호(deck_pids)가 비어 있는 부품의 짝이다. 다 적혀 있으면 넣지 않는다."""
    return {"model": model, "drawn": drawn, "source": "setinstall", "setinstall": setinstall, **({"part_map": part_map} if part_map else {}),
            "seats": seats, "layers": layers, "limits": limits, "output": output}


def rename_curves(config: dict, names: dict[str, str]) -> dict:
    """곡선 파일이 다른 이름으로 저장됐으면 그 이름을 가리키게 한 사본."""
    def law(row: dict) -> dict:
        got = row.get("law") or {}
        return {**row, "law": {**got, "curve": names.get(got["curve"], got["curve"])}} if "curve" in got else row
    return {**config, "layers": [law(r) for r in config["layers"]]}


def yaml_text(config: dict) -> str:
    """설정 → YAML. 목록의 항목과 limits 는 한 줄짜리 묶음(flow)으로 쓴다."""
    lines = []
    for key, value in config.items():
        if isinstance(value, list):
            lines += [f"{key}:"] + [f"  - {_flow(v)}" for v in value]
        else:
            lines.append(f"{key}: {_flow(value)}")
    return "\n".join(lines) + "\n"


def _flow(v) -> str:
    if isinstance(v, dict):
        return "{" + ", ".join(f"{k}: {_flow(x) if k != 'part_uid' else json.dumps(x, ensure_ascii=False)}" for k, x in v.items()) + "}"
    if isinstance(v, list):
        return "[" + ", ".join(map(_flow, v)) + "]"
    if isinstance(v, float):
        return repr(v) if "e" not in repr(v) else f"{v:.15f}".rstrip("0")
    if isinstance(v, int):
        return str(v)
    return v if re.fullmatch(r"[A-Za-z_][A-Za-z0-9._/-]*", v) and v.lower() not in ("true", "false", "yes", "no", "on", "off", "null", "y", "n") else json.dumps(v, ensure_ascii=False)
