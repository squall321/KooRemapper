# 파일 묶음(앱 JSON 이나 손으로 쓴 flatpart/1)과 extra 를 한 부품의 보기로 모은다
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field

from kooremapper_core.pressfit.apps import READERS, Draft, app_of
from kooremapper_core.pressfit.box import Box, Notes, Unreadable, number
from kooremapper_core.pressfit.column import Law
from kooremapper_core.pressfit.flatpart import SCHEMA, UNITS, check, merge, plain, shape

LINE = "직선으로 봤습니다. 큰 압축에서 힘을 작게 봅니다"


@dataclass
class Part:
    """한 부품의 보기와 검사 결과."""
    app: str | None = None
    view: dict = field(default_factory=dict)
    notes: Notes = field(default_factory=Notes)
    laws: dict[int, Law] = field(default_factory=dict)       # 층 번호 → 눌림 법칙
    curve_files: dict[int, str] = field(default_factory=dict)  # 층 번호 → 그대로 가리킬 수 있는 곡선 파일(묶음 안의 것은 빼고)
    assumed: list[dict] = field(default_factory=list)
    said: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.notes.problems

    @property
    def uid(self) -> str | None:
        return self.view.get("part_uid")

    @property
    def layers(self) -> list[dict]:
        return self.view.get("layers") or []

    @property
    def thickness(self) -> float:
        return number(sum(r["thickness_mm"] for r in self.layers))

    def status(self, path: str) -> dict:
        table = self.view.get("field_status") or {}
        hit = max((k for k in table if path == k or path.startswith((k + ".", k + "["))), key=len, default=None)
        return table.get(hit) or {}

    def press_needs(self) -> list[dict]:
        """눌러 넣는 데 꼭 필요한데 없는 것(계약 §2.3) — 무엇을 누가 적어야 하는지."""
        if not self.ok or "already_installed" in self.view:
            return []
        needs = []
        if self.view["thickness_basis"] == "installed":
            needs.append({"field": "thickness_basis", "text": "조립한 뒤 두께만 있어 얼마나 눌리는지 셈할 수 없습니다. 누르기 전 두께로 적은 보기가 필요합니다.", "who": "부품 앱 담당"})
        for row in self.layers:
            if (i := row["index"]) not in self.laws:
                needs.append({"field": f"through_thickness[{i}]", "who": "부품의 물성을 아는 사람(extra 의 through_thickness)", "text":
                              f"{i}번 층 「{row.get('name')}」 의 눌림이 없습니다. curve_file(압축 곡선)이나 modulus_MPa(겉보기 압축 탄성계수)를, 눌리지 않는 층이면 pressed: false 를 적으십시오."})
        if self.laws and len(self.laws) == len(self.layers) and all(law.kind == "rigid" for law in self.laws.values()):
            needs.append({"field": "through_thickness", "text": "눌리는 층이 하나도 없습니다.", "who": "부품의 물성을 아는 사람(extra 의 through_thickness)"})
        return needs

    def assumptions(self) -> list[dict]:
        """확인되지 않은 채 쓰는 값 — {field, used, why, effect}(계약 §5 의 꼴)."""
        out = list(self.assumed)
        for row in self.layers:
            here = f"layers[{row['index']}].thickness_mm"
            if (st := self.status(here)).get("status") != "confirmed" and row.get("thickness_mm") is not None:
                out.append({"field": here, "used": f"{row['thickness_mm']:g} mm", "why": st.get("source") or "확인했다는 표시가 없음", "effect": "두께가 다르면 눌림량과 압력이 함께 바뀝니다"})
        for i, law in sorted(self.laws.items()):
            here = f"through_thickness[{i}]"
            st = self.status(here)
            if law.kind == "modulus":
                out.append({"field": here, "used": f"겉보기 압축 탄성계수 {law.modulus:g} MPa", "why": st.get("source") or "압축 곡선이 없음", "effect": LINE})
            elif st.get("status") != "confirmed":
                out.append({"field": here, "used": "눌리지 않는 층으로 봄" if law.kind == "rigid" else f"압축 곡선(점 {len(law.points)}개, 끝 {law.points[-1][0]:g} · {law.points[-1][1]:g} MPa)",
                            "why": st.get("source") or "확인했다는 표시가 없음", "effect": "곡선이 다르면 압력과 층마다의 눌림이 바뀝니다"})
        return [{**row, "part_uid": self.uid} for row in out]

    def report(self) -> dict:
        needs = self.press_needs()
        table = self.view.get("field_status") or {}
        lacking = [{"field": k, "text": r.get("source")} for k, r in table.items() if isinstance(r, dict) and r.get("status") == "missing"]
        laws = [{"layer": i, "kind": law.kind, **({"modulus_MPa": law.modulus} if law.kind == "modulus" else {}),
                 **({"points": len(law.points), "strain_max": law.points[-1][0], "pressure_max_MPa": law.points[-1][1]} if law.kind == "curve" else {})} for i, law in sorted(self.laws.items())]
        return {"kind": "flatpart", "ok": self.ok, "press_ready": self.ok and not needs and "already_installed" not in self.view, "app": self.app, "part_uid": self.uid, "view": self.view,
                "problems": self.notes.problems, "warnings": self.notes.warnings, "needs_for_press": needs, "missing": lacking,
                "laws": laws, "assumptions": self.assumptions() if self.ok else [], "app_notes": [str(s) for s in self.said][:12]}


def read(box: Box, extra: dict | None = None, *, together: bool = False) -> Part:
    """상자 안의 JSON 을 한 부품의 보기로. together 는 한 묶음(zip)에서 온 파일들인가 — 아니면 번호 없는 파일을 알린다."""
    part = Part()
    notes, main, rest, hand = part.notes, [], [], []
    for name in box.names:
        if not name.lower().endswith(".json"):
            continue
        try:
            doc = box.json(name)
        except Unreadable as exc:
            notes.bad(name, str(exc))
            continue
        kind = str(doc.get("schema") or "").split("/")[0]
        if kind == "setinstall":
            notes.bad(name, "부품이 아니라 StepForge 의 설치 정보(setinstall)입니다.")
        elif kind == "flatpart":
            hand.append((name, doc))
        else:
            (main if app_of(doc) else rest).append((name, doc))
    extras = [extra] if extra else []
    apps = sorted({app_of(doc) for _, doc in main})
    if unknown := [a for a in apps if a not in READERS]:
        notes.bad("app", f"모르는 앱입니다({', '.join(unknown)}). {' · '.join(READERS)} 의 JSON 이나 손으로 쓴 {SCHEMA} 만 읽습니다.")
    elif len(apps) > 1:
        notes.bad("app", f"두 앱의 파일이 섞였습니다({', '.join(apps)}). 부품 하나의 파일만 주십시오.")
    elif apps:
        _from_app(part, apps[0], main, rest, box, together)
        extras = [doc for _, doc in hand] + extras
    elif len(hand) == 1:
        view = shape(plain(hand[0][1]), notes)
        part.view = {**deepcopy(view), "units": view.get("units") or dict(UNITS)}
        if rest and not together:
            notes.warn(rest[0][0], "읽을 줄 모르는 JSON 이라 쓰지 않았습니다.")
    elif hand:
        notes.bad("schema", f"{SCHEMA} 가 {len(hand)}개입니다({', '.join(n for n, _ in hand)}). 부품 하나씩 주십시오.")
    else:
        notes.bad("app", f"어느 앱의 부품인지 알 수 없습니다. app 칸이 있는 앱의 JSON(report.json · manifest.json · 물성 JSON)이나 schema 가 {SCHEMA} 인 JSON 이 있어야 합니다.")
    if not part.view:
        return part
    for doc in extras:
        if doc.get("schema") not in (None, SCHEMA):
            notes.bad("extra.schema", f"extra 는 {SCHEMA} 의 칸 이름을 씁니다(지금 {doc.get('schema')!r}).")
            continue
        add = shape(plain(doc), notes)
        if bad := [k for k, r in (add.get("field_status") or {}).items() if not isinstance(r, dict) or "status" not in r]:
            notes.bad(f"field_status.{bad[0]}", "{status, source} 꼴이어야 합니다.")
            continue
        merge(part.view, deepcopy(add), notes)
    part.laws = check(part.view, box, notes)
    for row in part.view.get("through_thickness") or []:
        if isinstance(row.get("curve_file"), str) and row.get("layer") in part.laws and box.loose(key := box.find(row["curve_file"])):
            part.curve_files[row["layer"]] = key
    return part


def _from_app(part: Part, app: str, main, rest, box: Box, together: bool) -> None:
    draft = Draft(app, main, rest, box, part.notes, together)
    try:
        READERS[app](draft)
    except Unreadable:
        raise
    except (TypeError, ValueError, AttributeError, KeyError, OverflowError) as exc:
        part.app = app
        part.notes.bad("app", f"{app} 의 JSON 에 알던 것과 꼴이 다른 칸이 있어 읽지 못했습니다({exc}). 앱의 판이 바뀌었는지 확인하십시오.")
        return
    if idle := [n for n, _ in main + rest if n not in draft.used and not together and not _reported(draft, n)]:
        part.notes.warn(idle[0], f"{app} 의 부품 정보로 쓴 것이 없는 파일입니다({', '.join(idle)}).")
    part.app, part.assumed, part.said = app, draft.assumptions, draft.said
    part.view = {k: v for k, v in draft.doc.items() if v not in ([], {})} | {"revision": {k: v for k, v in draft.doc["revision"].items() if v is not None}, "field_status": draft.status}


def _reported(draft: Draft, name: str) -> bool:
    return any(n == name and isinstance(d.get("manifest"), dict) for n, d in draft.main)
