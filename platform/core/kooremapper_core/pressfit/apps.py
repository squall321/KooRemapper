# 부품 앱 다섯이 이미 내는 JSON 을 flatpart/1 보기로 옮기는 읽개(앱마다 함수 하나)
"""계약 §2.2. 앱에 새 파일을 청하지 않는다 — 묶음의 `report.json` · `manifest.json` 과 물성 JSON, 함께 온 등록 본문(app 칸이 없다)을 읽는다.

지킬 것
- 옮기며 바꾼 단위와 읽은 자리를 `field_status` 의 출처에 적는다. 앱이 확인했다고 적은 것만 confirmed 다.
- 이름이 바뀌어 못 읽은 칸은 빈칸(missing)이다. 0 이나 어림값을 넣지 않는다.
- 재료의 탄성계수(E)를 누름 법칙으로 쓰지 않는다 — 얇은 점착 · 폼의 누름 강성과 다르다.
"""
from __future__ import annotations

import math
import re

from kooremapper_core.pressfit.box import SHA, Box, Notes, is_number, number
from kooremapper_core.pressfit.flatpart import SCHEMA, UNITS, blank, fingerprint, same

FORGES = {"ThermalForge": "thermal", "InterconnectForge": "interconnect", "BatteryForge": "battery", "MagneticsForge": "magnet", "PCBForge": "pcb"}


def app_of(doc: dict) -> str | None:
    """이 JSON 을 낸 앱. InterconnectForge 의 report.json 은 `manifest` 안에 적는다."""
    inner = doc.get("manifest")
    name = doc.get("app") or (inner.get("app") if isinstance(inner, dict) else None)
    return name if isinstance(name, str) else None


class Draft:
    """보기 한 벌을 채우는 자리. 같은 칸을 두 파일이 다르게 말하면 거절 까닭을 남긴다."""

    def __init__(self, app: str, main: list[tuple[str, dict]], rest: list[tuple[str, dict]], box: Box, notes: Notes, together: bool):
        self.app, self.main, self.rest, self.box, self.notes, self.together = app, main, rest, box, notes, together
        self.status: dict[str, dict] = {}
        self.assumptions: list[dict] = []
        self.said: list[str] = []
        self.used: set[str] = set()
        self.doc: dict = {"schema": SCHEMA, "forge": FORGES[app], "units": dict(UNITS), "revision": {}, "layers": [], "through_thickness": [], "specific": {}}

    # ── 파일 고르기 ──
    def find(self, *cells: str, rest: bool = False, **equal) -> dict:
        """이 칸들이 모두 있는 첫 파일(없으면 빈 객체). rest 는 app 칸이 없는, 함께 온 파일이다."""
        for name, doc in self.rest if rest else self.main:
            if all(c in doc for c in cells) and all(doc.get(k) == v for k, v in equal.items()):
                self.used.add(name)
                return doc
        return {}

    def identity(self, uid, rev, name) -> None:
        self.doc.update(part_uid=None if uid is None else str(uid), name=name)
        self.doc["revision"]["part_rev"] = None if rev is None else str(rev)

    def same_item(self) -> None:
        """파일마다의 번호 · 판이 하나인지. 번호가 없는 파일은 한 묶음에서 온 것이 아니면 알린다."""
        ids = {(str(d.get("id")), str(d.get("version"))): n for n, d in self.main + [(n, d) for n, d in self.rest if "id" in d]}
        if len(ids) > 1:
            self.notes.bad("part_uid", "서로 다른 부품이나 판의 파일이 섞였습니다(" + " · ".join(f"{n}: {i} 판 {v}" for (i, v), n in ids.items()) + "). 한 판의 것만 주십시오.")
        for n, d in self.rest:
            if "id" not in d and not self.together:
                self.notes.warn(n, "부품 번호가 적혀 있지 않아 같은 부품의 것인지 확인하지 못했습니다.")

    # ── 값 적기 ──
    def pick(self, field: str, *found: tuple) -> tuple:
        """[(값, 출처)] 가운데 처음 있는 것. 뒤의 것이 다르면 거절 까닭을 남긴다."""
        found = [f for f in found if not blank(f[0])]
        if not found:
            return None, ""
        for value, source in found[1:]:
            if not _near(found[0][0], value):
                self.notes.bad(field, f"함께 온 두 파일의 값이 다릅니다({found[0][1]} {found[0][0]}, {source} {value}). 같은 판의 파일인지 확인하십시오.")
        return found[0]

    def mark(self, field: str, source: str, sure: bool = False) -> None:
        self.status[field] = {"status": "confirmed" if sure else "assumed", "source": source}

    def lack(self, field: str, why: str) -> None:
        self.status[field] = {"status": "missing", "source": why}

    def layer(self, name, material, t, source: str, sure: bool = False, tol=None, tol_source: str = "", regions=None) -> int:
        i = len(self.doc["layers"]) + 1
        row = {"index": i, "name": name or f"층 {i}", "material_ref": material, "thickness_mm": number(t) if is_number(t) else None}
        if tol is not None:
            row["tolerance_mm"] = [number(x) for x in tol] if isinstance(tol, (list, tuple)) else number(tol)
            self.mark(f"layers[{i}].tolerance_mm", tol_source or f"{self.app} 의 공차")
        if regions:
            row["regions"] = regions
        self.doc["layers"].append(row)
        if row["thickness_mm"] is None:
            self.lack(f"layers[{i}].thickness_mm", f"{source} — 값이 없음")
        else:
            self.mark(f"layers[{i}].thickness_mm", source, sure)
        return i

    def basis(self, value: str | None, why: str) -> None:
        self.doc["thickness_basis"] = value
        self.status["thickness_basis"] = {"status": "confirmed" if value else "missing", "source": why}

    def curve(self, layer: int, points, source: str, sure: bool = False) -> None:
        """앱의 압축 곡선. 앱은 0,0 을 적지 않고 처음 점까지 곧게 잇는다 — 같게 앞에 붙이고 그렇게 했다고 적는다."""
        points = [[number(e), number(p)] for e, p in points]
        if points and points[0][0] > 0:
            points.insert(0, [0, 0])
            self.assumptions.append({"field": f"through_thickness[{layer}]", "used": "첫 점 앞에 0,0 을 붙임", "why": f"{self.app} 의 곡선은 0,0 을 적지 않고 처음 점까지 곧게 잇습니다",
                                     "effect": "처음 점보다 덜 눌린 곳의 힘은 직선으로 본 값입니다"})
        self.doc["through_thickness"].append({"layer": layer, "curve": points})
        self.mark(f"through_thickness[{layer}]", source, sure)

    def files(self, rows, main: str | None = None) -> None:
        """묶음에 적힌 파일의 지문을 실제 바이트와 견주고, 해석 파일의 지문을 판의 지문으로 적는다."""
        rows = [r for r in rows or [] if isinstance(r, dict) and r.get("name")]
        away = [r["name"] for r in rows if self.box.find(r["name"]) is None]
        for r in rows:
            if r["name"] not in away:
                fingerprint(r["name"], r.get("sha256"), self.box, self.notes, f"files[{r['name']}].sha256")
        if away:
            self.notes.warn("files", f"묶음에 적힌 파일 {len(away)}개가 함께 오지 않아 지문을 견주지 못했습니다({', '.join(away[:3])}{' …' if len(away) > 3 else ''}).")
        deck = next((r for r in rows if r["name"] == main), None) or next((r for r in rows if str(r["name"]).endswith(".k")), None)
        if deck and SHA.fullmatch(str(deck.get("sha256"))):
            self.sha(deck["sha256"], f"묶음의 {deck['name']}")

    def sha(self, value, source: str) -> None:
        if value and not self.doc["revision"].get("source_sha256"):
            self.doc["revision"]["source_sha256"] = value
            self.mark("revision.source_sha256", source, True)

    def total(self, cell, source: str) -> None:
        """앱이 적은 전체 두께와 층의 합을 견준다."""
        whole, got = length(cell), [r["thickness_mm"] for r in self.doc["layers"]]
        if whole and got and all(got) and not _near(whole, sum(got)):
            self.notes.warn("layers", f"층의 합 {number(sum(got))} mm 가 {source} {number(whole)} mm 와 다릅니다.")


def _near(a, b) -> bool:
    if is_number(a) and is_number(b):
        return math.isclose(a, b, rel_tol=1e-3, abs_tol=1e-6)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(map(_near, a, b))
    return same(a, b)


def length(cell) -> float | None:
    """{value, unit} → mm. 모르는 단위면 읽지 않는다."""
    if not isinstance(cell, dict) or not is_number(cell.get("value")):
        return None
    scale = {"mm": 1.0, "µm": 1e-3, "μm": 1e-3, "um": 1e-3}.get(cell.get("unit"))
    return None if scale is None else cell["value"] * scale


def _dict(v) -> dict:
    return v if isinstance(v, dict) else {}


def _list(v) -> list[dict]:
    return [r for r in v if isinstance(r, dict)] if isinstance(v, list) else []


def _points(rows) -> list | None:
    ok = isinstance(rows, list) and rows and all(isinstance(r, (list, tuple)) and len(r) == 2 and all(map(is_number, r)) for r in rows)
    return [list(r) for r in rows] if ok else None


def _height(box) -> float | None:
    """덱의 상자 {min, max, unit: mm} 의 z 크기."""
    low, high = (_dict(box).get(k) for k in ("min", "max"))
    if _dict(box).get("unit") != "mm" or not all(isinstance(v, list) and len(v) == 3 and all(map(is_number, v)) for v in (low, high)):
        return None
    return high[2] - low[2]


# ── ThermalForge ─────────────────────────────────────────────────────────────

def thermal(d: Draft) -> None:
    deck, sheet, record = d.find("files", "parts", "kind"), d.find("properties", "materials"), d.find("type", "body", rest=True)
    d.same_item()
    head, body, kind = deck or sheet, _dict(record.get("body")), (deck or sheet).get("kind")
    d.identity(head.get("id"), head.get("version"), head.get("name"))
    d.doc["kind"] = kind
    if record and record["type"] != kind:
        d.notes.bad("kind", f"함께 온 등록 본문의 종류({record['type']})가 {kind} 와 다릅니다.")
    d.files(deck.get("files"), deck.get("main"))
    d.said += deck.get("unverified") or []
    mats, tol, top = _list(sheet.get("materials")), _dict(body.get("tol")), length(sheet.get("thickness"))
    first = _dict(mats[0]) if mats else {}
    name = first.get("name") or _dict(body.get("material")).get("name") or (_list(deck.get("parts")) or [{}])[0].get("label") or kind
    box_z = _height(deck.get("box"))
    unknown = "앱이 확인 표시를 두지 않는 칸"

    if kind == "solid_tim":
        t, source = d.pick("layers[1].thickness_mm", (length(first.get("thickness")), "물성 JSON 의 materials[0].thickness(mm)"), (body.get("thickness"), "등록 본문의 thickness(mm)"))
        gap, gap_source = d.pick("specific.installed_thickness_mm", (top if t and top and top < t * (1 - 1e-6) else None, "물성 JSON 의 thickness(조립 두께)"),
                                 (body.get("gap"), "등록 본문의 gap(mm)"), (box_z, "덱의 z 크기"))
        if t is None:
            d.layer(name, name, gap, f"ThermalForge {gap_source}. 조립한 뒤 두께")
            d.basis("installed", "ThermalForge 의 덱은 조립 두께로 그려짐(계약 §2.2)")
        else:
            d.layer(name, name, t, f"ThermalForge {source}. {unknown}", tol=tol.get("thickness"), tol_source="ThermalForge 등록 본문의 tol.thickness(mm)")
            d.basis("free", "ThermalForge 고상 TIM 의 두께는 누르기 전 값(계약 §2.2)")
            if gap is not None:
                d.doc["specific"]["installed_thickness_mm"] = number(gap)
                d.mark("specific.installed_thickness_mm", f"ThermalForge {gap_source}")
        row = next((r for r in _list(sheet.get("properties")) if r.get("curve") and r.get("direction") == "z" and r.get("unit") == "MPa"), {})
        raw = _points(body.get("curve"))
        points, source = d.pick("through_thickness[1]", (_points(row.get("curve")), f"ThermalForge 물성 JSON 의 압축 곡선. {row.get('source', '')}"),
                                (raw and [[e / 100, p / 1000] for e, p in raw], "ThermalForge 등록 본문의 curve. 압축률 % 와 kPa 를 비와 MPa 로 바꿈"))
        if points:
            d.curve(1, points, source, row.get("confirmed") is True)
        else:
            d.lack("through_thickness[1]", "덱의 곡선은 조립 두께에서 시작하도록 옮긴 것이라 쓰지 않음. ThermalForge 의 물성 JSON 을 함께 주십시오" if deck and not sheet else "ThermalForge 에 압축 곡선이 없음")
        shifted = next((m for m in _list(deck.get("materials")) if m.get("card") == "*MAT_LOW_DENSITY_FOAM" and m.get("curve")), None)
        if shifted:
            d.doc["already_installed"] = {"file": deck.get("main"), "thickness_mm": number(gap) if gap is not None else None,
                                          "why": "ThermalForge 덱의 재료가 조립한 두께를 0 으로 옮긴 압축 곡선을 씁니다. 초기응력을 더하면 누름을 두 번 셉니다."}
        elif points and not deck:
            d.notes.warn("already_installed", "ThermalForge 가 낸 덱의 재료를 그대로 쓰는 파트라면 이미 조립 두께에서 시작하는 곡선입니다. 그때는 덱 묶음의 manifest.json 을 함께 주십시오.")
    elif kind == "liquid_tim":
        t, source = d.pick("layers[1].thickness_mm", (top, "물성 JSON 의 thickness(조립 두께, mm)"), (body.get("gap"), "등록 본문의 gap(mm)"), (box_z, "덱의 z 크기"))
        d.layer(name, name, t, f"ThermalForge {source}. {unknown}", tol=tol.get("gap"), tol_source="ThermalForge 등록 본문의 tol.gap(mm)")
        d.basis("installed", "ThermalForge 액상 TIM 의 두께는 조립한 뒤 값(계약 §2.2)")
        d.lack("through_thickness[1]", "액상 TIM 은 눌러 넣는 부품이 아니라 압축 곡선이 없음")
    elif kind == "pcm":
        t, source = d.pick("layers[1].thickness_mm", (length(first.get("thickness")), "물성 JSON 의 materials[0].thickness(녹기 전, mm)"), (body.get("thickness"), "등록 본문의 thickness(녹기 전, mm)"))
        melted, melted_source = d.pick("specific.melted_thickness_mm", (top if t and top != t else None, "물성 JSON 의 thickness"), (body.get("melted"), "등록 본문의 melted(mm)"))
        percent = tol.get("thickness")
        d.layer(name, name, t, f"ThermalForge {source}. {unknown}", tol=t * percent / 100 if t and is_number(percent) else None, tol_source=f"ThermalForge 등록 본문의 tol.thickness({percent} %)")
        d.basis(None, "ThermalForge 는 상변화 TIM 의 두께 기준을 적지 않음")
        if melted is not None:
            d.doc["specific"]["melted_thickness_mm"] = number(melted)
            d.mark("specific.melted_thickness_mm", f"ThermalForge {melted_source}")
        d.lack("through_thickness[1]", "ThermalForge 에 압축 곡선이 없음")
    elif kind == "graphite":
        seen, told, percent = [(m.get("name"), m.get("role"), length(m.get("thickness"))) for m in mats], _list(body.get("layers")), tol.get("sheet")
        rows = seen or [(r.get("name"), r.get("role"), r["t"] / 1000 if is_number(r.get("t")) else None) for r in told]
        if seen and told and not _near([t for *_, t in seen], [r["t"] / 1000 if is_number(r.get("t")) else None for r in told]):
            d.notes.bad("layers", "물성 JSON 과 등록 본문의 층 두께가 다릅니다. 같은 판의 파일인지 확인하십시오.")
        for label, role, t in rows:
            sheet_tol = t * percent / 100 if t and role == "그라파이트" and is_number(percent) else None
            i = d.layer(label, label, t, f"ThermalForge {'물성 JSON 의 materials[].thickness(mm)' if seen else '등록 본문의 layers[].t. µm 를 mm 로 바꿈'}. {unknown}", tol=sheet_tol,
                        tol_source=f"ThermalForge 등록 본문의 tol.sheet({percent} %)")
            d.lack(f"through_thickness[{i}]", "ThermalForge 에 압축 곡선이 없음")
        d.basis(None, "ThermalForge 는 그라파이트 시트의 두께 기준을 적지 않음")
        d.total(sheet.get("thickness"), "물성 JSON 의 전체 두께")
    else:
        d.layer(kind, None, top if top is not None else box_z, f"ThermalForge 의 전체 두께. {kind} 는 층으로 나눠 주지 않아 한 장으로 적음")
        d.basis(None, f"ThermalForge 는 {kind} 의 두께 기준을 적지 않음")


# ── InterconnectForge ────────────────────────────────────────────────────────

def interconnect(d: Draft) -> None:
    report = next((doc for _, doc in d.main if isinstance(doc.get("manifest"), dict)), {})
    made = _dict(report.get("manifest"))
    placed, bare = d.find("properties", kind="installation"), d.find("properties", kind="assembly")
    place, stack = d.find("body", rest=True, kind="installation"), d.find("body", rest=True, kind="assembly")
    given = d.find("assembly", "installation", rest=True)
    uid, rev = (made.get("item"), made.get("version")) if made else (placed.get("id"), placed.get("version")) if placed else (bare.get("id"), bare.get("version"))
    d.identity(uid, rev, placed.get("name") or bare.get("name"))
    d.doc["kind"] = "fpcb"
    _same_fpcb(d, made, placed, bare, place, stack, given)
    d.files(made.get("files"), "fpcb.k")
    d.said += made.get("unverified") or []
    kit, fitted = _dict(stack.get("body")) or _dict(given.get("assembly")), _dict(place.get("body")) or _dict(given.get("installation"))
    zones = _list(kit.get("zones")) or _list(report.get("zones"))
    where = lambda name: [z["name"] for z in zones if name in (z.get("plies") or [])]
    if plies := _list(kit.get("plies")):
        for p in plies:
            told = _dict(_dict(p.get("sources")).get("t"))
            d.layer(p.get("name"), p.get("material"), p.get("t"), "InterconnectForge 적층의 t(mm). " + (told.get("text") or "출처가 적히지 않음"), told.get("checked") is True,
                    tol=p.get("tol"), tol_source="InterconnectForge 적층의 tol(±mm)", regions=where(p.get("name")))
    else:
        last = None
        for p in _list(report.get("parts")):          # 동박은 동박률이 비슷한 자리끼리 파트를 나눈다(`<층>_C1` …) — 같은 층 하나다
            name = re.sub(r"_C\d+$", "", str(p.get("name"))) if p.get("copper") is not None else p.get("name")
            if name != last:
                d.layer(name, None, p.get("t"), "InterconnectForge 묶음의 parts[].t(mm). 앱이 확인 표시를 두지 않는 칸", regions=where(name))
            last = name
    d.doc["regions"] = [{"name": z["name"], "total_thickness_mm": number(z["t"]) if is_number(z.get("t")) else _sum(d, z)} for z in zones if z.get("name")]
    d.basis(None, "InterconnectForge 는 두께 기준을 적지 않음")
    if d.doc["layers"]:
        d.lack("through_thickness", "InterconnectForge 에 압축 곡선이 없음")
    _bends(d, fitted)
    names = [f.get("name") for f in _list(made.get("files"))]
    if "fpcb_stress.k" in names:
        d.doc["own_prestress"] = {"kind": "stress", "file": "fpcb_stress.k", "on": "fpcb.k", "flat": "fpcb_flat.k" if "fpcb_flat.k" in names else None,
                                  "why": "InterconnectForge 가 굽힘의 초기응력을 이미 냈습니다. 다시 계산하지 말고 이 파일을 옮겨 씁니다(세 덱의 번호가 같습니다)."}


def _same_fpcb(d: Draft, made, placed, bare, place, stack, given) -> None:
    """과제 적용(installation)과 적층(assembly)은 번호가 따로다 — 갈래마다 하나인지, 서로 가리키는 것이 맞는지 본다."""
    link = _dict(placed.get("assembly"))
    groups = {"과제 적용": [(made.get("item"), made.get("version")), (placed.get("id"), placed.get("version")), (place.get("id"), place.get("version"))],
              "적층": [(link.get("id") or place.get("parent"), made.get("assembly_version") or link.get("version") or _dict(place.get("body")).get("assembly_version")),
                     (bare.get("id"), bare.get("version")), (stack.get("id"), stack.get("version"))]}
    for what, rows in groups.items():
        for k, word in enumerate(("번호", "판")):
            seen = {str(r[k]) for r in rows if r[k] is not None}
            if len(seen) > 1:
                d.notes.bad("part_uid", f"{what}의 {word}가 다른 파일이 섞였습니다({' · '.join(sorted(seen))}). 한 판의 것만 주십시오.")
    told = _dict(given.get("source"))
    if made and told and (told.get("version"), told.get("assembly_version")) != (made.get("version"), made.get("assembly_version")):
        d.notes.bad("part_uid", "함께 온 input.json 의 판이 report.json 과 다릅니다.")


def _sum(d: Draft, zone: dict) -> float | None:
    got = [r["thickness_mm"] for r in d.doc["layers"] if zone["name"] in r.get("regions", [])]
    return number(sum(got)) if got and all(got) else None


def _bends(d: Draft, fitted: dict) -> None:
    rows, t = _list(fitted.get("bends")), fitted.get("thickness")
    for i, b in enumerate(rows, 1):
        if not all(is_number(b.get(k)) for k in ("x", "y", "axis", "angle", "radius")):
            continue
        a = math.radians(b["axis"])
        line = [[number(round(b["x"] + s * math.cos(a), 6)), number(round(b["y"] + s * math.sin(a), 6))] for s in (-.5, .5)]
        inner = b["radius"] - t / 2 if is_number(t) else None
        d.doc.setdefault("bends", []).append({"name": b.get("name") or f"굽힘 {i}", "line_mm": line, "inner_radius_mm": None if inner is None else number(inner), "angle_deg": b["angle"]})
    if d.doc.get("bends"):
        d.mark("bends", "InterconnectForge 의 굽힘. line_mm 은 굽힘선 위의 두 점(길이는 뜻이 없음), 안쪽 반경은 두께 가운데 반경에서 두께의 절반을 뺀 값, 각도의 + 는 부품면 쪽")
        d.lack("bends.order", "굽히는 순서와 열성형 여부는 InterconnectForge 에 없음")


# ── BatteryForge ─────────────────────────────────────────────────────────────

def battery(d: Draft) -> None:
    report, sheet = d.find("files", "parts"), d.find("properties", "materials")
    given, item = d.find("battery", rest=True), d.find("body", rest=True)
    given = given or _dict(item.get("body"))
    d.same_item()
    head, spec = report or sheet, _dict(given.get("battery"))
    d.identity(head.get("id"), head.get("version"), head.get("name"))
    d.doc["kind"] = "pouch_cell"
    d.files(report.get("files"), "battery.k")
    d.said += _dict(report.get("unconfirmed")).get("notes") or []
    unsure = {r.get("path") for r in _list(_dict(report.get("unconfirmed")).get("unsure"))}
    side = {m.get("key"): length(m.get("thickness")) for m in _list(sheet.get("materials"))}
    cell, wrap, tape = (_dict(spec.get(k)) for k in ("cell", "wrap", "attach"))
    sources = _dict(spec.get("sources"))

    def told(path):
        text = sources.get(path) or sources.get(path.split(".")[0])
        sure = bool(text) and text not in ("확인 전", "가정") and path not in unsure
        return f"BatteryForge 의 {path}(mm). {text or '출처가 적히지 않은 대표값'}", sure

    def add(label, path, part, key):
        t, _ = d.pick(f"{path}", (part.get("thickness"), "사양"), (side.get(key), "물성 JSON"))
        tol = part.get("tol")
        return d.layer(label, label, t, *told(path), tol=tol, tol_source=f"BatteryForge 의 {path.split('.')[0]}.tol(±mm)")

    if not spec and not sheet:
        d.lack("layers", "BatteryForge 의 덱 명세만으로는 층의 차례와 두께를 알 수 없음. 묶음의 input.json 이나 물성 JSON(/materials)을 함께 주십시오")
    else:
        taped, wrapped = tape.get("pattern") != "none" if tape else side.get("tape") is not None, (wrap.get("thickness") if wrap else side.get("wrap"))
        if taped:
            i = add("부착 테이프", "attach.thickness", tape, "tape")
            d.lack(f"through_thickness[{i}]", "부착 테이프의 누름 곡선이 BatteryForge 에 없음(탄성계수는 누름 시험값이 아니라 쓰지 않음)")
            if tape.get("pattern"):
                d.doc["specific"]["attach_pattern"] = tape["pattern"]
        around = "셀을 감싼 래핑 테이프"
        if wrapped:
            i = add(f"{around}(아래)", "wrap.thickness", wrap, "wrap")
            d.lack(f"through_thickness[{i}]", "래핑 테이프의 누름 곡선이 BatteryForge 에 없음")
        t, _ = d.pick("cell.thickness", (cell.get("thickness"), "사양"), (length(sheet.get("thickness")), "물성 JSON"))
        low, high = cell.get("thickness_min"), cell.get("thickness_max")
        tol = [t - low, high - t] if t and is_number(low) and is_number(high) and low <= t <= high else None
        n = d.layer("셀(파우치까지)", None, t, *told("cell.thickness"), tol=tol, tol_source="BatteryForge 의 셀 두께 최소 · 최대")
        if wrapped:
            i = add(f"{around}(위)", "wrap.thickness", wrap, "wrap")
            d.lack(f"through_thickness[{i}]", "래핑 테이프의 누름 곡선이 BatteryForge 에 없음")
        row = next((r for r in _list(sheet.get("properties")) if r.get("curve") and r.get("direction") == "z" and r.get("basis") == "compression" and r.get("unit") == "MPa"), {})
        if points := _points(row.get("curve")):
            d.curve(n, points, f"계산값. {row.get('source', '')}")
        else:
            d.lack(f"through_thickness[{n}]", "BatteryForge 의 물성 JSON(/materials)에 있는 두께 방향 누름 곡선이 오지 않음")
        d.assumptions.append({"field": "layers", "used": "셀을 한 층으로 봄", "why": "BatteryForge 의 누름 곡선이 파우치까지 넣은 셀 전체의 값", "effect": "셀 안의 층마다 다른 눌림은 나오지 않습니다"})
    d.basis(None, "BatteryForge 는 두께 기준을 적지 않음")


# ── MagneticsForge ───────────────────────────────────────────────────────────

def magnetics(d: Draft) -> None:
    report, sheet, body = d.find("files", "parts"), d.find("properties", "layers"), d.find("layers", rest=True)
    d.same_item()
    head = report or sheet
    d.identity(head.get("id"), head.get("version"), head.get("name"))
    d.doc["kind"] = report.get("kind") or "coil"
    d.files(report.get("files"))
    if digest := report.get("digest"):
        d.doc["revision"]["source_sha256"] = digest
        d.mark("revision.source_sha256", f"MagneticsForge 의 digest. 설계 지문의 앞 {len(str(digest))}자리", True)
    d.said += report.get("unverified") or []
    waiting = set(sheet.get("unconfirmed") or []) | set(report.get("unconfirmed") or [])
    seen, told = _list(sheet.get("layers")), _list(body.get("layers"))
    if seen and told and [r.get("name") for r in seen] != [r.get("name") for r in told]:
        d.notes.bad("layers", "물성 JSON 과 개정 본문의 층이 다릅니다. 같은 판의 파일인지 확인하십시오.")
        told = []
    for i, r in enumerate(seen or told):
        mine = told[i] if told else {}
        a = r["z1"] - r["z0"] if seen and is_number(r.get("z0")) and is_number(r.get("z1")) else None
        t, source = d.pick(f"layers[{i + 1}].thickness_mm", (a, "물성 JSON 의 z1 − z0(mm)"), (mine.get("t"), "개정 본문의 t(mm)"))
        why = _dict(_dict(mine.get("why")).get("t"))
        note = "확인 안 된 값 목록에 있음" if f"{r.get('name')} 두께" in waiting else why.get("text") or "확인했다는 표시가 없음"
        tol = mine.get("tol") if isinstance(mine.get("tol"), list) else None
        n = d.layer(r.get("name"), r.get("material"), t, f"MagneticsForge {source}. {note}", why.get("ok") is True and f"{r.get('name')} 두께" not in waiting, tol=tol, tol_source="MagneticsForge 개정 본문의 tol [아래로, 위로](mm)")
        d.lack(f"through_thickness[{n}]", "MagneticsForge 에 압축 곡선이 없음(재료의 curve 는 투자율이라 읽지 않음)")
    if not d.doc["layers"]:
        d.lack("layers", "MagneticsForge 의 덱 명세만으로는 층의 두께를 알 수 없음. 개정의 물성 JSON(/properties)을 함께 주십시오")
    d.total(sheet.get("thickness"), "물성 JSON 의 전체 두께")
    d.basis(None, "MagneticsForge 는 두께 기준을 적지 않음")
    if _dict(report.get("placement")).get("flip"):
        d.notes.warn("layers", "이 묶음의 덱은 부품을 뒤집어 놓았습니다(placement.flip). 층은 도면의 아래에서 위로 적었으니 덱에서는 거꾸로입니다.")


# ── PCBForge ─────────────────────────────────────────────────────────────────

def pcb(d: Draft) -> None:
    report, sheet, item = d.find("files", "stackup"), d.find("properties", "materials"), d.find("body", rest=True)
    d.same_item()
    head, body = report or sheet or (d.main[0][1] if d.main else {}), _dict(item.get("body"))
    d.identity(head.get("id"), head.get("version"), head.get("name"))
    d.doc["kind"] = "pcb"
    d.files(report.get("files"))
    odb, _ = d.pick("revision.source_sha256", (_dict(report.get("odb")).get("sha256"), "묶음"), (_dict(body.get("odb")).get("sha"), "등록 본문"))
    if odb:
        d.doc["revision"]["source_sha256"] = odb
        d.mark("revision.source_sha256", "PCBForge 가 읽은 ODB++ 묶음의 지문", True)
    d.said += report.get("unchecked") or []
    seen, told = [_dict(r.get("layer")) for r in _list(report.get("stackup"))], _list(body.get("stackup"))
    if seen and told and not _near([(r.get("name"), r.get("thickness")) for r in seen], [(r.get("name"), r.get("thickness")) for r in told]):
        d.notes.bad("layers", "묶음과 등록 본문의 적층이 다릅니다. 같은 판의 파일인지 확인하십시오.")
    note = {r.get("name"): r.get("note") for r in told}
    for r in reversed(seen or told):                  # PCBForge 는 위 → 아래로 적는다
        d.layer(r.get("name"), r.get("material"), r.get("thickness"), f"PCBForge 적층의 thickness(mm). {note.get(r.get('name')) or '앱이 확인 표시를 두지 않는 칸'}")
    if d.doc["layers"]:
        d.assumptions.append({"field": "layers", "used": "층의 차례를 뒤집음", "why": "PCBForge 는 위에서 아래로 적고 flatpart/1 은 아래에서 위로 적습니다", "effect": "1번 층이 보드의 아랫면입니다"})
        d.lack("through_thickness", "PCBForge 에 압축 곡선이 없음(솔더레지스트까지 단단해 보통 누르지 않음)")
    else:
        d.lack("layers", "PCBForge 의 물성 JSON 에는 적층이 없음. 묶음의 report.json 이나 버전의 등록 본문을 함께 주십시오")
    d.total(sheet.get("thickness"), "물성 JSON 의 전체 두께")
    d.basis(None, "PCBForge 는 두께 기준을 적지 않음")
    names = [str(f.get("name")) for f in _list(report.get("files"))]
    if bent := next((n for n in names if n.endswith("_warpage.k")), None):
        d.doc["own_prestress"] = {"kind": "stress" if _dict(report.get("method")).get("element") == "shell" else "refgeom", "file": bent, "on": bent.replace("_warpage.k", ".k"), "with": next((n for n in names if n.endswith("_dr.k")), None),
                                  "why": "PCBForge 가 휨을 이미 넣었습니다(솔리드는 기준 형상, 적층 셸은 초기응력). 다시 계산하지 말고 이 파일을 함께 씁니다."}
    if warp := _dict(report.get("warpage")):
        d.doc["specific"]["warpage"] = {"height": "부품면(TOP) 쪽 높이가 +", **{f"{k}_mm": number(warp[k]) for k in ("range", "bow_x", "bow_y", "twist") if is_number(warp.get(k))}}
        d.mark("specific.warpage", "PCBForge 의 휨 보고(range · bow_x · bow_y · twist, mm)")


READERS = {"ThermalForge": thermal, "InterconnectForge": interconnect, "BatteryForge": battery, "MagneticsForge": magnetics, "PCBForge": pcb}
