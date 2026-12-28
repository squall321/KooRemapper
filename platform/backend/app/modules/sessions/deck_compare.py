# 두 덱의 차이와 점검 줄 — 올릴 때 잰 메타(파트 표 · 접촉)만 읽어 파트 · 접촉 · 질량 · 자리 · 단위를 견준다
"""부품 앱(배터리 · FPCB · 방열 …)이 돌려준 덱을 원본과 견준다(계획 docs/01-plan/features/forge-roundtrip-1224.plan.md).

덱을 다시 열지 않는다 — 업로드 때 `kfile_inspect` 가 남긴 meta 만 본다(CNTCO 는 부르는 쪽이 읽어 준다). 값은 덱 단위 그대로다. 파트는 PID 로 짝짓는다(세트에서 켠 상세의
부품은 켠 자리에 따라 번호가 달라지므로 부르는 쪽이 짝을 준다 — `placed`). 접촉은 `_ID` 로 적은
번호나 제목으로 짝짓고, 둘 다 없는 접촉(덱 차례가 번호라 하나 끼면 다 밀린다)은 형과 두 덱에 다 있는 파트의 겹침으로 짝짓는다.
"""
from __future__ import annotations

import math
import re

LIMIT = 30                 # 목록마다 싣는 줄(기본)
LIMIT_MAX = 200
PIDS_MAX = 30              # 한 줄에 싣는 PID
REL_TOL = 1e-5             # 메타의 실수는 유효 숫자 여섯 자리다
PLACE_TOL = 0.05           # 새 파트가 원본 크기를 벗어나도 되는 거리(원본 대각선의 몫)
STICK_TOL = 1e-3           # 원본의 겉면 밖으로 나와도 되는 거리(원본 대각선의 몫 · 셸 두께는 따로 더한다)
MASS_FACTOR = 2.0          # 바꿔 넣은 자리의 질량이 이 배를 넘거나 그 역수보다 작으면 말한다
SOUND_MAX = 3.0e4          # 재질의 음속 상한(m/s) — 흑연 시트의 면 방향이 2만 남짓이다
SOUND_MIN = 500.0          # 금속의 음속 하한(m/s) — 금 2,000 · 납 1,200. 무른 고체(고무 · 접착제)는 이보다 느려 금속의 밀도일 때만 본다
METAL = 5000.0             # 금속으로 볼 밀도(kg/m³)
SOFTER = 50.0              # 새 파트들의 탄성계수가 없어진 파트들보다 이 배 넘게 작으면 말한다(GPa 를 MPa 자리에 적으면 1,000 배)
# 고체의 밀도(20 ~ 25,000 kg/m³)는 세 자릿수 폭이라 단위마다 자리가 겹치지 않는다 — (아래 끝, 단위, 음속을 m/s 로 바꾸는 몫)
DENSITY_UNITS = ((2e-11, "ton/mm³", 1e-3), (2.5e-8, "kg/mm³", 1.0), (2.5e-5, "g/mm³", 1.0), (2.5e-2, "g/cm³", None),
                 (25.0, "kg/m³", 1.0), (2.5e4, None, None))
KG_M3 = {"ton/mm³": 1e-12, "kg/mm³": 1e-9, "g/mm³": 1e-6, "kg/m³": 1.0}      # 1 kg/m³ 를 그 단위로
LEVELS = ("error", "warn", "info")
LINES_MAX = 5              # 같은 점검을 접촉마다 말할 때의 줄 수
LINE_SECTIONS = ("beam", "discrete", "seatbelt")      # 파트 표(솔리드 · 셸)에 들지 않는 요소의 섹션
CELLS_MAX = 6              # 파트 하나에 싣는 층 · 재질 칸의 차이
AREA_TOL = 0.01            # 묶는 접촉의 넓이가 이 몫 넘게 다르면 접촉 줄에 싣는다
AREA_PAIRS = 5000          # 접촉 하나에서 맞대 보는 파트 짝 — 넘으면 넓이를 셈하지 않는다
YIELD_MIN = 1e-5           # 항복응력 / 탄성계수의 아래 끝 — 납과 순알루미늄이 3e-4 다. GPa 를 MPa 자리에 적으면 1,000 배 작다
APART = 10 ** 12           # 짝이 없는데 번호만 겹친 파트를 비켜 두는 자리 — 답에 싣기 전에 원래 번호로 되돌린다(PID 는 열 자리까지다)
# 밀도의 단위 → (질량을 g 로, 길이를 mm 로, 시간을 s 로, 단위계의 이름)
SYSTEMS = {"ton/mm³": (1e6, 1.0, 1.0, "ton · mm · s"), "kg/mm³": (1e3, 1.0, 1e-3, "kg · mm · ms"), "g/mm³": (1.0, 1.0, 1e-3, "g · mm · ms"),
           "kg/m³": (1e3, 1e3, 1.0, "kg · m · s"), "g/cm³": (1.0, 10.0, None, "g · cm")}
# 파트를 바꿔도 남아 있어야 할 카드 — 파트 · 재질 · 섹션 · 세트 · 접촉은 따로 보거나 부품과 함께 바뀐다
KEEP_CARDS = re.compile(r"\*((?:ELEMENT_(?:BEAM|DISCRETE|MASS|INERTIA|SEATBELT)|INITIAL_(?!STRESS|STRAIN|FOAM|HISTORY)[A-Z]+|"
                        r"(?:LOAD|BOUNDARY|CONSTRAINED|CONTROL|DATABASE|RIGIDWALL|DAMPING)_[A-Z0-9]+))")


def _num(v) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def _same(x, y) -> bool:
    if isinstance(x, int) and isinstance(y, int):
        return x == y
    if isinstance(x, (int, float)) and isinstance(y, (int, float)):
        return math.isclose(x, y, rel_tol=REL_TOL, abs_tol=1e-30)
    return x == y


def density_unit(rho: float) -> tuple[str | None, float | None]:
    """밀도 값의 크기로 본 단위와, sqrt(E/rho) 를 m/s 로 바꾸는 몫 — 고체의 밀도로 볼 수 없으면 (None, None)."""
    out = (None, None)
    for low, unit, scale in DENSITY_UNITS:
        if rho >= low:
            out = (unit, scale)
    return out


def amount(x: float | None, units: tuple[tuple[float, str], ...], sig: int = 3) -> str:
    """사람이 읽을 크기 — 가장 큰 맞는 단위로 유효 숫자 sig 자리."""
    if x is None:
        return "-"
    for scale, name in units:
        if abs(x) >= scale * 0.9995:
            break
    v = x / scale
    digits = max(0, sig - 1 - math.floor(math.log10(abs(float(f"{v:.{sig}g}"))))) if v else 0          # 반올림한 값의 자릿수로 — 0.9997 은 1.00 이다
    return f"{v:,.{min(digits, 4)}f}" + (f" {name}" if name else "")


def grams(x: float | None, sig: int = 3) -> str:
    return amount(x, ((1e3, "kg"), (1.0, "g"), (1e-3, "mg"), (1e-6, "µg")), sig)


class Deck:
    """한 덱의 메타에서 견줄 것만 뽑는다."""

    def __init__(self, meta: dict | None):
        self.meta = meta if isinstance(meta, dict) else {}
        mm = self.meta.get("modelmeta")
        self.mm = mm if isinstance(mm, dict) else {}
        materials = self.mm.get("materials")
        self.materials = materials if isinstance(materials, dict) else None
        self.parts = {int(p["pid"]): _part(p, self.materials or {}) for p in self.mm.get("parts") or [] if isinstance(p, dict) and "pid" in p}
        recipe = self.mm.get("modeling_recipe")
        self.recipe = recipe if isinstance(recipe, dict) and isinstance(recipe.get("parts"), list) else None
        self.cards = {int(p["pid"]) for p in self.recipe["parts"]} if self.recipe else set(self.parts)
        section = {int(p["pid"]): (p.get("deck") or {}).get("section") for p in self.recipe["parts"]} if self.recipe else {}
        self.lines = {i for i, k in section.items() if k in LINE_SECTIONS}
        self.solids = {i for i, k in section.items() if k in ("solid", "shell")}
        self.measured_by = ((self.recipe or {}).get("source") or {}).get("deck_by")
        self.contacts = self._contacts() if self.recipe else None
        self.joined = {int(p["pid"]) for p in self.recipe["parts"]
                       if (p.get("deck") or {}).get("contacts") or (p.get("deck") or {}).get("connections")} if self.recipe else set()
        closure = self.mm.get("include_closure")
        rows = closure.get("not_followed") if isinstance(closure, dict) else None
        names = closure.get("names") if isinstance(closure, dict) else None
        self.repeats = list(dict.fromkeys(str(r.get("name")) for r in names or [] if isinstance(r, dict) and r.get("what") == "cycle"))
        self.unread = list(dict.fromkeys((str(r.get("keyword")), str(r["name"])) for r in rows or [] if isinstance(r, dict) and r.get("name")))
        conn = self.mm.get("connectivity")
        self.edges_cut = bool(isinstance(conn, dict) and conn.get("edges_truncated"))
        open_sides = {(u.get("id"), u.get("side")): str(u.get("why") or "") for u in ((self.recipe or {}).get("deck") or {}).get("unresolved") or []
                      if isinstance(u, dict) and u.get("what") == "contact"}
        # 덱에 없는 파트를 가리키는 면은 못 푼 것이 아니라 빈 것이다
        self.absent = {k: m[1] for k, why in open_sides.items() if (m := re.match(r"덱에 없는 파트 (\d+)$", why))}
        self.unresolved = set(open_sides) - set(self.absent)

    def renumber(self, to: dict[int, int]) -> None:
        """파트 번호를 바꿔 부른다 — 표와 접촉에서 한꺼번에(메타는 그대로 둔다)."""
        move = lambda pids: {to.get(i, i) for i in pids}
        self.parts = {to.get(i, i): p | {"pid": to.get(i, i)} for i, p in self.parts.items()}
        self.cards, self.lines, self.solids, self.joined = move(self.cards), move(self.lines), move(self.solids), move(self.joined)
        for c in self.contacts or []:
            c["slave"], c["master"] = move(c["slave"]), move(c["master"])

    @property
    def measured(self) -> bool:
        return bool(self.parts) and not self.mm.get("error")

    def why_not(self) -> str:
        if not self.mm.get("error") and self.lines:
            return "솔리드와 셸 요소가 없는 덱입니다(빔 · 스프링 · 안전띠만 있음). 이 비교는 솔리드와 셸만 잽니다."
        lines = [x.strip() for x in str(self.mm.get("error") or self.meta.get("info_error") or "파트가 있는 K파일이 아닙니다").splitlines() if x.strip()]
        return " ".join([x for x in lines if "[ERROR]" in x][-2:] or lines[-2:])[-300:]

    @property
    def mesh_errors(self) -> int:
        """없는 절점을 가리키는 요소 따위 메시 점검(info)에 걸린 수 — 수를 남기기 전에 잰 파일은 걸렸으면 1."""
        got = self.meta.get("mesh_errors")
        return int(got.get("count") or 0) if isinstance(got, dict) else int(self.meta.get("valid") is False and not self.meta.get("info_error"))

    def _contacts(self) -> list[dict]:
        conn = self.mm.get("connectivity") if isinstance(self.mm.get("connectivity"), dict) else {}
        rows = [c for k in ("contact_edges", "single_surface") for c in conn.get(k) or [] if isinstance(c, dict)]
        titles = {(c.get("cid"), c.get("type")): c.get("title") or "" for c in rows}          # `_ID` 가 없는 접촉은 cid 가 null 이라 여기 없다
        # 마찰과 SHLOFF — `_ID` 가 없는 접촉은 표에 번호가 없어 형으로 찾고, 같은 형의 값이 갈리면 모름(None)이다. SHLOFF 는 0 이면 표에 칸이 없다. 그 칸을 읽지 않은 예전 판의
        # 표(shloff_read 가 없다)와 읽지 못한 값(null)도 모름이다
        rubs: dict[tuple, set] = {}
        planes: dict[tuple, set] = {}
        for c in rows:
            rubs.setdefault((c.get("cid"), c.get("type")), set()).add(_num(c.get("fs")))
            if conn.get("shloff_read"):
                planes.setdefault((c.get("cid"), c.get("type")), set()).add(_num(c.get("shloff", 0)))
        one = lambda seen, key: next(iter(v)) if len(v := seen.get(key) or seen.get((None, key[1])) or ()) == 1 else None
        out: dict[tuple, dict] = {}
        for p in self.recipe["parts"]:
            for c in (p.get("deck") or {}).get("contacts") or []:
                key = (c.get("id"), c.get("type"))
                row = out.setdefault(key, {"id": key[0], "type": key[1], "title": titles.get(key, ""), "own_id": key in titles,
                                           "friction": one(rubs, key), "shloff": one(planes, key), "slave": set(), "master": set(), "whole": True})
                row["whole"] &= c.get("via") in ("part", "part_set", "part_set_exempt")      # 세그먼트 · 셸 · 절점 세트는 파트의 일부다
                if int(p["pid"]) in self.parts and c.get("side") in ("slave", "master"):       # 요소 없는 *PART 는 닿을 것이 없다
                    row[c["side"]].add(int(p["pid"]))
        return list(out.values())

    def box(self, pids=None) -> tuple[list, list] | None:
        got = [p["bbox"] for i, p in self.parts.items() if (pids is None or i in pids) and p["bbox"]]
        return ([min(b[0][k] for b in got) for k in range(3)], [max(b[1][k] for b in got) for k in range(3)]) if got else None

    def units(self) -> dict[str, set[int]]:
        """밀도의 크기로 본 단위 → 그 크기인 파트."""
        out: dict[str, set[int]] = {}
        for i, p in self.parts.items():
            for m in p["layers"] or [p]:
                if m["density"] and (u := density_unit(m["density"])[0]):
                    out.setdefault(u, set()).add(i)
        return out

    def mass(self, pids=None) -> tuple[float, list[int]]:
        rows = [(i, p["mass"]) for i, p in sorted(self.parts.items()) if pids is None or i in pids]
        return sum(m for _, m in rows if m is not None), [i for i, m in rows if m is None]


def _stiffness(p: dict) -> list[tuple]:
    """그 파트의 재질마다 (밀도, 탄성계수, 항복응력) — 층 파트는 층마다."""
    return [(m["density"], m["modulus"], m["yield"]) for m in p["layers"] or [p]]


def _material(kf: dict) -> dict:
    return {"material": (kf.get("keyword") or "").removeprefix("*").removesuffix("_TITLE") or None, "density": _num(kf.get("rho")) or None,
            "modulus": _num(kf.get("E")) or None, "poisson": _num(kf.get("nu")), "yield": _num(kf.get("sigy")) or None}


def _part(p: dict, materials: dict) -> dict:
    kf = (p.get("material") or {}).get("kfile") or {}
    card = lambda mid: materials.get(str(mid)) or {}
    layers = [{"thickness": _num(t), "angle": _num(b), "name": card(mid).get("name") or "", **_material(card(mid)), "cards": card(mid).get("cards")}
              for mid, t, b in p.get("layers") or []]
    lo, hi = p.get("bbox_min"), p.get("bbox_max")
    box = ([float(v) for v in lo], [float(v) for v in hi]) if isinstance(lo, list) and isinstance(hi, list) and len(lo) == len(hi) == 3 else None
    proj = [_num((p.get("proj") or {}).get(k)) for k in "xyz"]
    return {"pid": int(p["pid"]), "title": str(p.get("title") or ""), "type": p.get("elem_class"), "elements": p.get("n_elems"),
            "nodes": p.get("n_node"), "thickness": _num(p.get("thickness")), "mass": _num(p.get("mass")), "mass_why": p.get("mass_reason"),
            **_material(kf), **({"material": f"층 {len(layers)}개"} if layers else {}), "layers": layers, "cards": card((p.get("material") or {}).get("mid")).get("cards"), "bbox": box,
            "proj": None if None in proj else proj}


def _brief(p: dict, to_g: float | None) -> dict:
    return {**{k: p[k] for k in ("pid", "title", "type", "elements", "thickness", "mass", "material")}, "mass_g": p["mass"] * to_g if to_g and p["mass"] is not None else None}


def _cells(x: list | None, y: list | None) -> dict:
    """재질 카드에서 값이 다른 칸 — {"카드.칸": [a, b]}. 첫 카드의 첫 칸(MID)은 표에 없어 둘째 칸부터다."""
    out = {}
    for i in range(max(len(x), len(y)) if x is not None and y is not None else 0):
        a, b = ((v[i].split(",") if i < len(v) and v[i] else []) for v in (x, y))
        for k in range(max(len(a), len(b))):
            p, q = (v[k] if k < len(v) else "0" for v in (a, b))
            try:
                p, q = (float(re.sub(r"(?<=[\d.])([+-]\d+)$", r"e\1", v)) for v in (p, q))      # 7.733-4 는 LS-DYNA 가 받는 지수 꼴이다
            except ValueError:
                pass
            if not _same(p, q):
                out[f"{i + 1}.{k + (2 if i == 0 else 1)}"] = [p, q]
    return out


def _layer_order(x: dict, y: dict) -> list[int] | None:
    """y 의 층마다 x 의 몇째 층인지(이름은 보지 않는다) — 층의 구성이 다르면 None."""
    a, b = x["layers"], y["layers"]
    same = lambda p, q: all(_same(p[k], q[k]) for k in ("thickness", "angle", "material", "density", "modulus", "poisson", "yield")) and not _cells(p["cards"], q["cards"])
    if len(a) != len(b):
        return None
    for order in (range(len(a)), range(len(a))[::-1]):
        if all(same(a[i], q) for i, q in zip(order, b)):
            return [i + 1 for i in order]
    left, out = list(range(len(a))), []
    for q in b:
        i = min((i for i in left if same(a[i], q)), key=lambda i: a[i]["name"] != q["name"], default=None)
        if i is None:
            return None
        left.remove(i)
        out.append(i + 1)
    return out


def _inside(x: dict, y: dict) -> dict:
    """층과 재질 카드에서 달라진 칸 — 앞의 CELLS_MAX 개와 나머지 수."""
    read = ("material", "density", "modulus", "poisson", "yield")
    out: dict = {}
    if (order := _layer_order(x, y)) and order != sorted(order):
        out["layer_order"] = [" · ".join(map(str, v)) for v in (sorted(order), order)]
        out |= {f"layer.{n}.name": [x["layers"][i - 1]["name"], q["name"]] for n, (i, q) in enumerate(zip(order, y["layers"]), 1) if x["layers"][i - 1]["name"] != q["name"]}
    elif len(x["layers"]) == len(y["layers"]):
        for n, (p, q) in enumerate(zip(x["layers"], y["layers"]), 1):
            got = {k: [p[k], q[k]] for k in ("thickness", "angle", "name", *read) if not _same(p[k], q[k])}
            if not got.keys() & set(read):
                got |= {f"card.{k}": v for k, v in _cells(p["cards"], q["cards"]).items()}
            out |= {f"layer.{n}.{k}": v for k, v in got.items()}
    if not x["layers"] and not y["layers"] and all(_same(x[k], y[k]) for k in read):
        out |= {f"material_card.{k}": v for k, v in _cells(x["cards"], y["cards"]).items()}
    more = len(out) - CELLS_MAX
    return dict(list(out.items())[:CELLS_MAX]) | ({"more_cells": [None, more]} if more > 0 else {})


def _changes(x: dict, y: dict, slack: float, same_reader: bool) -> dict:
    """달라진 칸. 두 덱을 잰 판이 다르면 한쪽만 빈 칸은 세지 않는다 — 덱이 아니라 읽는 판이 달라진 것이다."""
    out = {k: [x[k], y[k]] for k in ("title", "type", "elements", "nodes", "thickness", "mass", "material", "density", "modulus", "poisson", "yield")
           if not _same(x[k], y[k]) and (same_reader or (x[k] not in (None, "") and y[k] not in (None, "")))}
    if x["bbox"] and y["bbox"] and any(abs(p - q) > slack for a, b in zip(x["bbox"], y["bbox"]) for p, q in zip(a, b)):
        out["bbox"] = [x["bbox"], y["bbox"]]
    return out | _inside(x, y)


def _pids(v) -> list[int]:
    return sorted(v)[:PIDS_MAX]


def _named(d: Deck, pids) -> str:
    """메시지에 적을 파트 — 다섯까지."""
    pids = sorted(pids)
    text = " · ".join(f"{i}({d.parts[i]['title']})" if d.parts.get(i, {}).get("title") else str(i) for i in pids[:5])
    return text + (f" 외 {len(pids) - 5}개" if len(pids) > 5 else "")


def _cut(rows: list, limit: int) -> dict:
    return {"total": len(rows), "items": rows[:limit]}


def _pair(a: list[dict], b: list[dict], common: set[int]) -> list[tuple[dict | None, dict | None]]:
    """접촉 짝 — 덱이 적은 번호와 제목, 제목, 형이 같고 두 덱에 다 있는 파트가 절반 넘게 겹치는 것(비기면 번호가 같은 것), 끝으로 번호."""
    left, right, pairs = list(a), list(b), []

    def by(key) -> None:
        index: dict = {}
        for c in right:
            index.setdefault(key(c), []).append(c)
        count: dict = {}
        for c in left:
            count[key(c)] = count.get(key(c), 0) + 1
        for c in list(left):
            k = key(c)
            if k is not None and len(index.get(k, ())) == 1 and count[k] == 1:
                pairs.append((c, index[k][0]))
                left.remove(c)
                right.remove(index.pop(k)[0])

    def overlap(x, y) -> float:
        x, y = ({(s, i) for s in ("slave", "master") for i in c[s] & common} for c in (x, y))
        return len(x & y) / len(x | y) if x | y else 0.0
    by(lambda c: (c["id"], c["type"], c["title"]) if c["own_id"] else None)
    by(lambda c: (c["title"], c["type"]) if c["title"] else None)
    scored = sorted(((-overlap(x, y), x["id"] != y["id"], i, j) for i, x in enumerate(left) for j, y in enumerate(right) if x["type"] == y["type"]))
    ui, uj = set(), set()
    for s, _, i, j in scored:
        if s <= -0.5 and i not in ui and j not in uj:
            pairs.append((left[i], right[j]))
            ui.add(i)
            uj.add(j)
    left, right = [c for i, c in enumerate(left) if i not in ui], [c for j, c in enumerate(right) if j not in uj]
    by(lambda c: (c["id"], c["type"]))
    return pairs + [(c, None) for c in left] + [(None, c) for c in right]


def _tied(c: dict) -> bool:
    return "TIED" in str(c["type"]) or "TIEBREAK" in str(c["type"])


def _tied_area(d: Deck, c: dict, pad: float) -> float | None:
    """묶는 접촉의 두 쪽이 마주 보는 넓이의 어림 — 파트 짝마다 두 상자가 겹치는 네모를 더하되, 한 파트의 몫은 그 방향의 투영 면적까지다. 겹쳐 쌓은 층은
    가장 가까운 짝만 센다.

    어느 짝도 마주 보지 않으면(두 방향으로 pad 넘게 떨어짐) 0. 면을 파트의 일부로 적었거나, 상자끼리 파고들었거나(휜 파트 · 감싼 파트), 잰 값이 없으면 None."""
    if not (c["slave"] and c["master"]) or len(c["slave"]) * len(c["master"]) > AREA_PAIRS:
        return None
    faces, edge = [], bool(c["slave"] & c["master"])      # 저와 묶인 파트와 모서리만 닿은 짝은 넓이를 말하지 못한다
    for p, q in ((d.parts[i], d.parts[j]) for i in c["slave"] for j in c["master"] if i != j):
        if not (p["bbox"] and q["bbox"] and p["proj"] and q["proj"]):
            return None
        over = [min(p["bbox"][1][k], q["bbox"][1][k]) - max(p["bbox"][0][k], q["bbox"][0][k]) for k in range(3)]
        if sum(v < -pad for v in over) > 1:
            continue
        k = over.index(min(over))
        thin = min(max(r["bbox"][1][k] - r["bbox"][0][k], r["thickness"] or 0.0) for r in (p, q))
        if over[k] > .1 * thin:
            return None
        face = min(math.prod(max(v, 0.0) for i, v in enumerate(over) if i != k), p["proj"][k], q["proj"][k])
        if face > 0:
            faces.append((-over[k], thin, face, (p["pid"], k), (q["pid"], k)))
        else:
            edge = True
    if not faces:
        return None if edge else 0.0
    near = min(gap for gap, *_ in faces)
    sums: tuple[dict, dict] = {}, {}               # 쪽마다 {(파트, 방향): 넓이} — 같은 높이에서 상자가 겹친 파트들을 두 번 세지 않는다
    for gap, thin, face, *keys in faces:
        if gap <= near + .1 * thin:
            for side, key in zip(sums, keys):
                side[key] = side.get(key, 0.0) + face
    return min(sum(min(v, d.parts[i]["proj"][k]) for (i, k), v in side.items()) for side in sums) if c["whole"] else None


def _tie_partners(d: Deck, bit: dict[int, int]) -> dict[int, int]:
    """파트 → 묶는 접촉(tied)으로 이어진 상대 파트들(비트 묶음)."""
    mask = lambda pids: sum(1 << bit[i] for i in pids)
    out: dict[int, int] = {}
    for c in d.contacts:
        if not _tied(c):
            continue
        sides = (c["slave"], c["master"]) if c["master"] else (c["slave"], c["slave"])
        for own, other in (sides, sides[::-1]):
            m = mask(other)
            for i in own:
                out[i] = out.get(i, 0) | (m & ~(1 << bit[i]))
    return out


def _contact_name(c: dict) -> str:
    return f"접촉 {c['id']}" + (f"({c['title']})" if c["title"] else f"({c['type']})")


def _contact_row(c: dict) -> dict:
    return {"id": c["id"], "type": c["type"], "title": c["title"], "slave": _pids(c["slave"]), "slave_total": len(c["slave"]),
            "master": _pids(c["master"]), "master_total": len(c["master"])}


def compare(meta_a: dict | None, meta_b: dict | None, *, missing_a: list[str] | None = None, missing_b: list[str] | None = None,
            moved: list[str] | None = None, newer: list[tuple[str, str]] | None = None, same_file: bool = False,
            cards_a: dict | None = None, cards_b: dict | None = None, no_end: list[tuple[str, bool]] | None = None,
            cntco: tuple[int | None, int | None] = (None, None), placed: tuple[dict[int, int], set[int], set[int]] | None = None,
            stale: list[str] | None = None, limit: int = LIMIT) -> dict:
    """a 를 기준으로 b 가 무엇이 다른지 — {verdict, summary, totals, replaced, parts, contacts, checks}.

    missing_* 는 덱이 부르는데 세션에 없는 파일, moved 는 새 덱을 지을 때와 지금이 다른 원본 파일의 이름, newer 는
    새 덱이 쓰는 파일과 나중에 같은 이름으로 다시 올린 파일의 짝이다(다시 올리면 `_1` 이 붙어 덱은 옛 파일을 계속 쓴다). cards_* 는 덱과 그
    인클루드에 든 키워드의 수(파일을 끝까지 센 것만 · 모르면 None), no_end 는 새 덱의 인클루드 가운데 *END 가 없는 것과 그 파일이 줄바꿈으로
    끝나는지, cntco 는 두 덱의 `*CONTROL_SHELL` CNTCO(모르면 None)다. placed 는 세트에서 켠 상세의 부품 — ({a 의 PID: 같은 부품인 b 의 PID}, a 에서 켠
    PID, b 에서 켠 PID). 짝이 있는 부품은 b 의 번호로 견주고(번호가 다르면 바뀐 파트 줄에 `pid_a`), 짝이 없는데 번호만 같은 부품은 서로 다른 부품으로 본다.
    stale 은 켠 상세의 기록이 있으나 지문이 다른 덱의 이름이다."""
    a, b, checks = Deck(meta_a), Deck(meta_b), []
    same, on_a, on_b = placed or ({}, set(), set())
    aside = {i: i + APART for i in a.cards | set(a.parts) if i not in same and i in b.cards | set(b.parts) and i in on_a | on_b}
    a.renumber(same | aside)
    was = {j: i for i, j in same.items() if i != j}

    def say(level: str, code: str, message: str, pids=()) -> None:
        checks.append({"level": level, "code": code, "message": message, **({"pids": _pids(pids)} if pids else {})})

    if missing_b:
        odd = any(not re.fullmatch(r"[A-Za-z0-9._/\\-]+", n) for n in missing_b)
        say("error", "include_missing", f"새 덱이 부르는 파일 {len(missing_b)}개를 세션에서 찾지 못했습니다 — {', '.join(missing_b[:5])}. "
                                        "덱에 적힌 이름 그대로(하위 폴더까지) 올리십시오."
                                        + (" 올릴 때 공백과 한글은 _ 로 바뀌므로, 덱이 부르는 이름과 파일 이름을 영문과 숫자로 바꾸십시오." if odd else ""))
    if missing_a:
        say("warn", "include_missing", f"원본 덱이 부르는 파일 {len(missing_a)}개를 세션에서 찾지 못해 원본의 값이 온전하지 않습니다 — {', '.join(missing_a[:5])}.")
    if newer:
        say("warn", "newer_upload", f"같은 이름으로 나중에 다시 올린 것으로 보이는 파일이 있습니다 — {', '.join(f'{old} → {new}' for old, new in newer[:5])}. "
                                    "덱은 먼저 올린 것을 쓰고, 아래 값도 그것입니다. 고친 파일을 다시 올린 것이면 둘 다 지우고 원래 이름으로 올리십시오. 따로 둔 다른 파일이면 그대로 두십시오.")
    if repeats := [n for n in b.repeats if n not in a.repeats]:
        say("error", "include_repeated", f"새 덱이 같은 파일을 두 번 넘게 부르거나 자기 자신을 부릅니다 — {', '.join(repeats[:5])}. "
                                         "그 안의 절점과 요소가 겹쳐 정의됩니다. 한 번만 부르게 고치십시오.")
    if moved:
        say("warn", "source_changed", f"덱을 가져간 뒤 원본 세션의 파일 {len(moved)}개가 바뀌거나 없어졌습니다 — {', '.join(moved[:5])}. "
                                      "아래 차이에는 그 변경도 섞여 있습니다.")
    known = set(a.unread)
    fresh_unread = [n for n in b.unread if n not in known]
    if fresh_unread:
        say("warn", "include_not_read", f"새 덱이 {fresh_unread[0][0]} 로 부르는 파일은 따라가 읽지 않습니다 — {', '.join(n for _, n in fresh_unread[:5])}. "
                                        "그 안의 파트와 접촉은 아래 값에 없습니다. 번호와 자리를 옮겨 쓴 파일을 *INCLUDE 로 부르면 견줍니다.")
    elif known or b.unread:
        say("info", "include_not_read", f"따라가 읽지 않는 인클루드가 있습니다 — {', '.join(sorted(n for _, n in known | set(b.unread))[:5])}. "
                                        "그 안의 파트와 접촉은 견주지 않았습니다.")
    for d, who in ((a, "원본"), (b, "새")):
        if not d.measured:
            say("error", "not_measured", f"{who} 덱의 파트 표를 재지 못해 견줄 수 없습니다 — {d.why_not()}")
    if not (a.measured and b.measured):
        return _done(checks, "덱을 재지 못해 견주지 못했습니다.")
    if stale:
        say("warn", "record_mismatch", f"켠 상세의 기록과 덱이 다릅니다 — {', '.join(stale)}. 켠 뒤에 이 플랫폼 밖에서 고친 덱입니다. 켠 부품을 자리가 아니라 번호로 견줬습니다.")
    if was:
        say("info", "paired_by_place", f"켠 상세의 부품 {len(was)}개는 두 덱에서 번호가 달라 자리와 몸체 이름으로 짝지었습니다. 아래 번호는 새 덱의 것입니다.", was)
    ends = [whole_counts(d.meta) for d in (a, b)]
    if all(isinstance(k, dict) for k in ends) and ends[0].get("*END") and not ends[1].get("*END"):
        say("warn", "end_missing", "새 덱에 *END 가 없습니다. 원본에는 있었습니다. 옮기다 뒤가 잘리지 않았는지 파일을 확인하십시오.")
    # 인클루드는 *END 없이도 바르다 — 줄 가운데서 끝났거나, 쓰이지 않는 절점이 함께 늘었을 때만 잘린 것으로 본다
    spare = (b.mm.get("orphan_nodes") or 0) > (a.mm.get("orphan_nodes") or 0)
    if cut := [n for n, closed in no_end or [] if spare or not closed]:
        say("warn", "end_missing", f"새 덱이 부르는 파일의 뒤가 잘린 것으로 보입니다 — {', '.join(cut[:5])}. *END 가 없고 "
                                   + ("요소가 쓰지 않는 절점이 늘었습니다" if spare else "마지막 줄이 줄바꿈 없이 끝납니다") + ". 원래 파일과 크기를 견주십시오.")
    cards_a, cards_b = (c if c is not None else whole_counts(d.meta) for c, d in ((cards_a, a), (cards_b, b)))
    if cards_a and cards_b and not missing_b and not fresh_unread:
        kinds = lambda cards: {m[1]: k for k in sorted(cards) if (m := KEEP_CARDS.match(k))}
        ka, kb = kinds(cards_a), kinds(cards_b)
        if len(ka) > 1 and not kb and len(b.parts) < len(a.parts):   # 부품 앱의 조각을 덱과 견준 것 — 줄마다 경고하는 대신 할 일을 말한다
            say("warn", "part_fragment", f"하중 · 구속 · 해석 설정 카드가 하나도 없고 파트가 {len(b.parts):,}개뿐입니다 — 덱 전체가 아니라 부품 조각으로 보입니다. "
                                         "조각이면 원본 덱에 place_fragment 로 넣고 그 산출을 견주십시오. 덱 전체를 보낸 것이면 앱에서 내보낼 때 그 카드들이 빠진 것입니다.")
            return _done(checks, "부품 조각으로 보여 견주지 않았습니다.")
        if lost_cards := [ka[k] for k in ka if k not in kb]:
            say("warn", "card_gone", f"원본에 있던 카드가 새 덱에 하나도 없습니다 — {', '.join(lost_cards[:8])}" + (f" 외 {len(lost_cards) - 8}종" if len(lost_cards) > 8 else "")
                                     + ". 바꾼 부품에만 쓰이던 것이면 정상입니다.")
    if None not in cntco and cntco[0] != cntco[1] and not (missing_a or missing_b or fresh_unread):
        say("warn", "contact_plane", f"셸의 접촉면을 정하는 값이 바뀌었습니다 — *CONTROL_SHELL 의 CNTCO {cntco[0]} → {cntco[1]}. 0 이면 접촉이 절점 면을 기준으로 재고, "
                                     "1 이상이면 NLOC 나 OFFSET 이 접촉면도 옮깁니다. 기준면을 옮긴 셸이 있으면 처음부터 파고들거나 틈이 생깁니다. 일부러 바꾼 것이 아니면 원본의 값으로 되돌리십시오.")

    pa, pb = set(a.parts), set(b.parts)
    common, removed, added = pa & pb, pa - pb, pb - pa
    box_a, box_b = a.box(), b.box()
    diag = math.dist(*box_a) if box_a else 0.0
    same_reader = a.measured_by == b.measured_by
    changed = {i: c for i in sorted(common) if (c := _changes(a.parts[i], b.parts[i], max(diag * REL_TOL, 1e-9), same_reader))}
    mass_a, unknown_a = a.mass()
    mass_b, unknown_b = b.mass()
    # 두 덱의 밀도가 모두 한 크기일 때만 질량을 g 로, 크기를 mm 로도 적는다
    units = {u for d in (a, b) for u in d.units()}
    to_g, to_mm = SYSTEMS[units.pop()][:2] if len(units) == 1 else (None, None)
    in_g = lambda *m: [x * to_g for x in m] if to_g else None
    said = lambda x: grams(x * to_g, 4) if to_g else f"{x:.4g}"

    # 바꿔 넣은 자리 — 없어진 파트들과 새 파트들. PID 를 그대로 쓴 파트는 질량이 크게 달라졌을 때 두 쪽에 다 넣는다(껍데기만 남기고 속을 새로 넣은 꼴)
    # 셸의 상자는 절점 면이라 두께가 없다 — 같은 자리의 셸도 기준면(가운데 · 아랫면)이 다르면 두께만큼 어긋난다. 두께를 모르면 제 크기의 2 % 로 본다
    slab = lambda d, ids: max((p["thickness"] or .02 * math.dist(*p["bbox"]) for i in ids if (p := d.parts[i])["bbox"] and p["type"] in ("shell", "mixed")), default=0.0)
    apart = lambda x, y, pad: any(max(y[0][k] - x[1][k], x[0][k] - y[1][k]) > pad + 1e-9 * diag for k in range(3))
    off = lambda x, y: x > 0 and not 1 / MASS_FACTOR <= y / x <= MASS_FACTOR
    kept = {i for i, c in changed.items() if "mass" in c and None not in c["mass"] and off(*c["mass"])}
    replaced = None
    elsewhere = False
    if (removed and added) or kept:
        before, after = removed | kept, added | kept
        (ma, ua), (mb, ub) = a.mass(before), b.mass(after)
        ba, bb = a.box(before), b.box(after)
        shift = math.dist(*([(p + q) / 2 for p, q in zip(*x)] for x in (ba, bb))) if ba and bb else None
        replaced = {"mass": [ma, mb], "mass_g": in_g(ma, mb), "mass_unknown": [_pids(ua), _pids(ub)], "box": [ba, bb], "center_shift": shift, "kept": _pids(kept)}
        # 못 잰 파트가 있는 쪽의 합은 아래 끝일 뿐이다 — 그쪽이 더 컸을 수 있으면 말하지 않는다
        if ma > 0 and ((not ua and mb > MASS_FACTOR * ma) or (not ub and mb * MASS_FACTOR < ma)):
            say("warn", "mass_shift", f"바꿔 넣은 자리의 질량이 {said(ma)} 에서 {said(mb)} 로 {mb / ma:.3g} 배가 됐습니다. 밀도와 두께, 길이 단위를 확인하십시오.", after)
        old, came = a.box(removed), b.box(added)
        if elsewhere := bool(old and came and apart(old, came, slab(a, removed) + slab(b, added))):
            say("warn", "out_of_place", "새 파트들의 자리가 없어진 파트들의 자리와 겹치지 않습니다"
                                        f"(중심이 {math.dist(*([(p + q) / 2 for p, q in zip(*x)] for x in (old, came))):.4g} 떨어짐). 좌표계를 확인하십시오.", added)
    placed = added | {i for i, c in changed.items() if "bbox" in c}
    vacant: set[int] = set()
    if removed and not elsewhere:                  # 새 파트들이 통째로 딴 자리에 있으면 위에서 말했다
        cover = [p["bbox"] for i in placed | kept if (p := b.parts[i])["bbox"]]
        near = slab(b, placed | kept) + STICK_TOL * diag
        for i in removed:
            if box := a.parts[i]["bbox"]:
                pad = near + slab(a, {i})
                (x0, y0, z0), (x1, y1, z1) = ([v - pad for v in box[0]], [v + pad for v in box[1]])
                if not any(q[0] <= x1 and r[0] >= x0 and q[1] <= y1 and r[1] >= y0 and q[2] <= z1 and r[2] >= z0 for q, r in cover):
                    vacant.add(i)
        if vacant:
            say("warn", "part_gone", f"없어진 파트의 자리에 새로 온 파트가 없습니다 — {_named(a, vacant)}. 요소가 빠지지 않았는지 확인하십시오. 일부러 뺀 것이면 그대로 두어도 됩니다.", vacant)
    if box_a:
        far = {i for i in placed if (p := b.parts[i]["bbox"]) and max(max(box_a[0][k] - p[0][k], p[1][k] - box_a[1][k]) for k in range(3)) > PLACE_TOL * diag}
        # 조금 삐져나온 것 — 셸은 기준면이 달라 두께만큼 나갈 수 있어 그만큼은 봐준다
        sticks = {}
        for i in placed - far:
            if box := b.parts[i]["bbox"]:
                over, k, way = max((v, k, w) for k in range(3) for v, w in ((box_a[0][k] - box[0][k], "아래"), (box[1][k] - box_a[1][k], "위")))
                if over > slab(b, {i}) + slab(a, removed) + STICK_TOL * diag:
                    sticks[i] = (over, f"{'XYZ'[k]} {way}쪽으로 {over:.3g}")
        if sticks:
            worst = max(sticks, key=lambda i: sticks[i][0])
            say("warn", "sticks_out", f"원본 모델의 겉면보다 밖으로 나온 파트가 있습니다 — {_named(b, sticks)}(가장 큰 것 {worst} 가 {sticks[worst][1]}). "
                                      "부품의 크기와 자리를 확인하십시오.", sticks)
        if far:
            say("warn", "out_of_place", f"원본 모델의 바깥으로 나간 파트가 있습니다 — {_named(b, far)}. 좌표계와 길이 단위를 확인하십시오.", far)
        gone = {i for i in placed - added - far if apart(a.parts[i]["bbox"], b.parts[i]["bbox"], slab(a, {i}) + slab(b, {i}))}
        if gone:
            say("warn", "out_of_place", f"원본에서 있던 자리를 벗어난 파트가 있습니다 — {_named(b, gone)}. 좌표계를 확인하십시오.", gone)

    # 층의 차례 — 두께와 질량이 그대로라 다른 줄에는 걸리지 않는다. 새 번호로 온 파트는 자리가 겹치는 없어진 파트와 견준다(하나라도 차례까지 같으면 그것이다)
    turned = {i: _layer_order(a.parts[i], b.parts[i]) for i, c in changed.items() if "layer_order" in c}
    for i in (i for i in added if b.parts[i]["layers"] and b.parts[i]["bbox"]):
        orders = [o for j in removed if a.parts[j]["bbox"] and (o := _layer_order(a.parts[j], b.parts[i]))
                  and not apart(a.parts[j]["bbox"], b.parts[i]["bbox"], slab(a, {j}) + slab(b, {i}))]
        if orders and all(o != sorted(o) for o in orders):
            turned[i] = orders[0]
    if turned:
        rows = " · ".join(f"{_named(b, {i})} {' · '.join(map(str, turned[i][:12]))}{' …' if len(turned[i]) > 12 else ''}" for i in sorted(turned)[:LINES_MAX])
        say("warn", "layer_order", f"층의 구성은 같은데 쌓은 차례가 바뀐 파트가 있습니다 — {rows}(새 덱의 첫 층부터, 원본의 몇째 층인지)"
                                   + (f" 외 {len(turned) - LINES_MAX}개" if len(turned) > LINES_MAX else "")
                                   + ". 첫 층이 셸의 아랫면입니다. 요소의 법선도 함께 뒤집었으면 같은 부품이고, 아니면 굽힘과 휨이 달라집니다. 법선은 재지 않으니 확인하십시오.", turned)

    # 재질의 단위 — 새 파트와 재질 값이 바뀐 파트만. 층 파트는 층마다 본다
    if common and (a.materials is None or b.materials is None):
        say("info", "materials_not_compared", f"재질 카드의 칸과 층은 견주지 못했습니다 — {' · '.join(n for n, d in (('원본', a), ('새 덱', b)) if d.materials is None)}이(가) "
                                              "그 값을 읽기 전 판에서 올라온 파일입니다. 덱을 새로 올리면 견줍니다.")
    units = [u for p in a.parts.values() for rho, *_ in _stiffness(p) if rho and (u := density_unit(rho)[0])]
    main_unit = max(set(units), key=units.count) if units else None
    fresh = added | {i for i, c in changed.items() if c.keys() & {"density", "modulus", "yield"} or any(k.startswith("layer.") for k in c)}
    odd: dict[str, dict[int, tuple]] = {}
    stiff, soft, weak = {}, {}, {}                 # 파트 → 걸린 첫 재질의 (밀도, 탄성계수, 항복응력)
    for i in sorted(fresh):
        for row in _stiffness(b.parts[i]):
            rho, e, sigy = row
            if e and sigy and sigy < YIELD_MIN * e:
                weak.setdefault(i, row)
            if not rho:
                continue
            unit, scale = density_unit(rho)
            if main_unit and unit not in units:
                odd.setdefault(unit or "고체의 밀도로 볼 수 없는 값", {}).setdefault(i, row)
            elif e and scale and math.sqrt(e / rho) * scale > SOUND_MAX:
                stiff.setdefault(i, row)
            elif e and scale and rho >= METAL * KG_M3[unit] and math.sqrt(e / rho) * scale < SOUND_MIN:
                soft.setdefault(i, row)
    first = lambda rows: next(iter(rows.values()))
    for unit, pids in odd.items():
        # kg · mm · ms 덱은 응력이 GPa 다 — 밀도만 고치면 1,000 배 무른 덱이 된다
        also = (" 이 단위계(kg · mm · ms)의 탄성계수와 응력은 GPa 입니다. 밀도만 고치면 1,000배 무른 덱이 됩니다. 밀도는 1/1000 배, 탄성계수와 응력은 1,000배로 "
                "함께 바꾸십시오." if (unit, main_unit) == ("kg/mm³", "ton/mm³") else "")
        say("warn", "density_unit", f"새 재질의 밀도가 {unit} 크기입니다. 원본은 {main_unit} 크기입니다 — {_named(b, pids)}"
                                    f"(예 {first(pids)[0]:.4g}). 단위를 확인하십시오.{also}", pids)
    # 바꿔 넣은 자리가 통째로 물러졌다 — 밀도만 고친 덱(음속으로는 고무와 가려지지 않는다)
    ea, eb = ([e for i in ids for _, e, _ in _stiffness(d.parts[i])] for d, ids in ((a, removed - vacant), (b, added)))
    if not odd and not soft and ea and eb and all(ea) and all(eb) and max(eb) * SOFTER < max(ea):
        soft = {i: _stiffness(b.parts[i])[0] for i in sorted(added)}
    if stiff:
        say("warn", "modulus_unit", f"탄성계수가 밀도에 견줘 너무 큽니다(음속이 {SOUND_MAX:,.0f} m/s 를 넘습니다) — {_named(b, stiff)}"
                                    f"(예 E {first(stiff)[1]:.4g}). Pa 와 MPa 를 확인하십시오.", stiff)
    if soft:
        say("warn", "modulus_unit", f"새 재질이 너무 무릅니다 — {_named(b, soft)}(예 E {first(soft)[1]:.4g}, 밀도 {first(soft)[0] or 0:.4g}). "
                                    "GPa 값을 MPa 자리에 적지 않았는지 확인하십시오.", soft)
    if weak:
        say("warn", "modulus_unit", f"항복응력이 탄성계수에 견줘 너무 작습니다 — {_named(b, weak)}(예 항복응력 {first(weak)[2]:.4g}, E {first(weak)[1]:.4g}). "
                                    "GPa 값을 MPa 자리에 적지 않았는지 확인하십시오.", weak)

    contacts = _contacts(a, b, common, removed, added, say, limit, STICK_TOL * diag, cntco)

    # 덱이 깨진 표지 — 원본보다 늘어난 것만
    twice = lambda d: {int(i) for i in d.mm.get("duplicate_parts") or [] if isinstance(i, int)}
    if reused := twice(b) - twice(a):
        say("error", "part_duplicate", f"같은 번호의 *PART 가 두 장 넘게 있습니다 — {_named(b, reused)}. 새 부품이 이미 쓰는 번호를 다시 쓰면 두 부품이 한 파트로 섞입니다. "
                                       "새 부품의 파트 번호를 원본의 가장 큰 번호 위로 옮기십시오.", reused)
    more = (b.mm.get("element_id_collisions") or 0, a.mm.get("element_id_collisions") or 0)
    if more[0] > more[1]:
        say("error", "element_collision", f"요소 번호가 겹쳐 {more[0]:,}개를 잃었습니다(원본 {more[1]:,}개). 새 부품의 요소 번호를 원본의 가장 큰 번호 위로 옮기십시오.")
    ma, mb = a.mesh_errors, b.mesh_errors
    if mb > ma and not missing_b:                                     # 인클루드가 빠졌으면 절점이 거기 있을 수 있고, 그 줄이 이미 있다
        top = "; ".join((b.meta.get("mesh_errors") or {}).get("top") or [])
        say("warn" if b.unread else "error", "mesh_invalid", "없는 절점을 가리키는 요소가 있습니다" + (f" — {top}" if top else "") + ". 새 부품의 절점을 빠짐없이 옮겼는지 확인하십시오.")
    elif mb:
        say("info", "mesh_invalid", "없는 절점을 가리키는 요소가 있습니다." + (" 원본에도 있던 것입니다." if ma else ""))
    ra, rb = ((d.meta.get("ref_dangling") or {}) for d in (a, b))
    rose = [f"{what} {ra.get(k) or 0}건에서 {rb.get(k) or 0}건으로" for k, what in (("count", "없는 것을 가리키는 카드가"), ("damaged", "망가진 카드가"))
            if (rb.get(k) or 0) > (ra.get(k) or 0)]
    if rose:
        top = "; ".join(f"{t.get('line')}행 {t.get('keyword')} {t.get('what')}" for t in (rb.get("top") or [])[:3])
        say("error" if rb.get("grade") == "certain" else "warn", "ref_dangling", " · ".join(rose) + " 늘었습니다" + (f" — {top}" if top else "") + ".")
    elif rb.get("grade") == "certain" and not missing_b:
        had = [f"{what} {rb[k]}건" for k, what in (("count", "없는 것을 가리키는 카드"), ("damaged", "망가진 카드")) if rb.get(k)]
        say("info", "ref_dangling", " · ".join(had) + "이 있습니다. 원본에도 있던 것이지만 LS-DYNA 가 그 자리에서 멈출 수 있습니다. 어느 줄인지는 info 가 말합니다.")
    # 파트 표에 없는 *PART — 솔리드 · 셸 요소가 없다
    bare_a, bare_b = a.cards - pa, b.cards - pb
    names = lambda pids: " · ".join(map(str, sorted(pids)[:LINES_MAX])) + (f" 외 {len(pids) - LINES_MAX}개" if len(pids) > LINES_MAX else "")
    for pids, text in (((bare_a - b.cards) & a.lines, "없어졌습니다"), ((bare_b - a.cards) & b.lines, "새로 생겼습니다")):
        if pids:
            say("info", "line_part", f"빔 · 스프링 · 안전띠 파트가 {text} — {names(pids)}. 이 비교는 솔리드와 셸만 재므로 그 요소의 값은 아래에 없습니다.", pids)
    empty = bare_b - bare_a - b.lines
    # 새 PID 인데 요소가 없다 — 부품 파일의 꼬리가 잘리면 요소만 사라져 다른 점검에는 걸리지 않는다
    if hollow := (empty - a.cards) & b.solids:
        empty -= hollow
        say("warn", "part_without_elements", f"새로 온 파트에 요소가 없습니다 — {names(hollow)}. 부품 파일의 뒤가 잘리지 않았는지, 요소 카드가 빠지지 않았는지 확인하십시오.", hollow)
    if emptied := empty & pa:
        empty -= emptied
        say("info", "empty_part", f"원본에서 요소가 있던 파트가 비고 *PART 카드만 남았습니다 — {names(emptied)}. 새 부품으로 바꿔 넣었으면 정상입니다.", emptied)
    if empty:
        say("info", "empty_part", f"솔리드 · 셸 요소가 없는 *PART 가 있습니다 — {names(empty)}. 다른 요소도 쓰지 않으면 풀이에 영향이 없습니다.", empty)
    new_unknown = [i for i in unknown_b if i not in unknown_a]
    if new_unknown:
        why = next((w for i in new_unknown if (w := b.parts[i]["mass_why"])), None)
        say("info", "mass_unknown", f"질량을 셈하지 못한 파트가 있습니다 — {_named(b, new_unknown)}" + (f"(예: {why})" if why else "")
                                    + ". 질량 합계는 잰 파트만의 값입니다.", new_unknown)
    oa, ob = a.mm.get("orphan_nodes") or 0, b.mm.get("orphan_nodes") or 0
    if ob > oa:
        say("info", "orphan_nodes", f"요소가 쓰지 않는 절점이 {oa:,}개에서 {ob:,}개로 늘었습니다.")
    if same_file:
        say("info", "same_file", "두 주 덱 파일은 내용이 바이트까지 같습니다.")

    num = lambda d, k: d.meta.get(k) if isinstance(d.meta.get(k), int) else None
    size = lambda x: [q - p for p, q in zip(*x)] if x else None
    out = {
        "totals": {"nodes": [num(a, "nodes"), num(b, "nodes")], "elements": [num(a, "elements"), num(b, "elements")],
                   "parts": [len(pa), len(pb)], "contacts": [len(a.contacts), len(b.contacts)] if contacts is not None else None,
                   "mass": [mass_a, mass_b], "mass_g": in_g(mass_a, mass_b), "mass_unknown": [len(unknown_a), len(unknown_b)], "size": [size(box_a), size(box_b)],
                   "size_mm": [[v * to_mm for v in size(x)] if x else None for x in (box_a, box_b)] if to_mm else None},
        "replaced": replaced,
        "parts": {"same": len(common) - len(changed), "removed": _cut([_brief(a.parts[i], to_g) for i in sorted(removed)], limit),
                  "added": _cut([_brief(b.parts[i], to_g) for i in sorted(added)], limit),
                  "changed": _cut([{"pid": i, **({"pid_a": was[i]} if i in was else {}), "title": b.parts[i]["title"], "changes": c} for i, c in changed.items()], limit)},
        "contacts": contacts}
    text = (f"파트 {len(pa)} → {len(pb)}개(없어짐 {len(removed)} · 새로 {len(added)} · 바뀜 {len(changed)})"
            + (f", 접촉 {len(a.contacts)} → {len(b.contacts)}개" if contacts is not None else "") + f", 질량 {said(mass_a)} → {said(mass_b)}"
            + (f"(못 잰 파트 {len(unknown_a)} → {len(unknown_b)}개)" if unknown_a or unknown_b else "") + ".")
    return _restore(_done(checks, text, **out), {j: i for i, j in aside.items()})


def _restore(v, back: dict[int, int]):
    """비켜 두었던 번호를 답의 수와 글에서 원래대로."""
    if not back:
        return v
    if isinstance(v, dict):
        return {k: _restore(x, back) for k, x in v.items()}
    if isinstance(v, list):
        return [_restore(x, back) for x in v]
    if isinstance(v, str):
        return re.sub(r"\d{13}", lambda m: str(back.get(int(m[0]), m[0])), v)
    return back.get(v, v) if type(v) is int else v


def _contacts(a: Deck, b: Deck, common, removed, added, say, limit, pad: float, cntco) -> dict | None:
    """접촉의 차이 — 두 덱 가운데 하나라도 접촉 표가 없으면 null(그렇다고 말한다)."""
    if a.contacts is None or b.contacts is None:
        who = " · ".join(n for d, n in ((a, "원본"), (b, "새")) if d.contacts is None)
        say("info", "contacts_unknown", f"{who} 덱에 접촉 표가 없습니다(예전 판이 잰 파일). 그 덱을 다시 올리면 접촉도 견줍니다.")
        return None
    gone, new, diff, same, side_empty, dropped = [], [], [], 0, [], []
    pairs = _pair(a.contacts, b.contacts, common)
    resized = {i for i in common if any(a.parts[i][k] != b.parts[i][k] for k in ("bbox", "proj"))}
    unfaced, areas, planes = [], [], []
    on_reference = lambda c, k: c["shloff"] != 0 or cntco[k] in (1, 3)       # 그 접촉의 접촉면이 셸의 기준면인가(Vol_I 11-122 · 12-511)
    for x, y in pairs:
        if y is None:
            gone.append(x)
            continue
        if x is None:
            new.append(y)
            continue
        sides, follows = {}, True
        for s in ("slave", "master"):
            out, came = x[s] - y[s], y[s] - x[s]
            if x[s] and not y[s] and (y["id"], s) not in b.unresolved:
                side_empty.append((y, s))
            if out or came:
                sides[s] = {"removed": _pids(out), "removed_total": len(out), "added": _pids(came), "added_total": len(came)}
                follows &= out <= removed and came <= added and bool(came or not out)
        if None not in (x["friction"], y["friction"]) and not _same(x["friction"], y["friction"]):
            sides["friction"] = [x["friction"], y["friction"]]
        if None not in (x["shloff"], y["shloff"]) and x["shloff"] != y["shloff"]:
            sides["shloff"] = [x["shloff"], y["shloff"]]
            if not (on_reference(x, 0) and on_reference(y, 1)):
                planes.append(f"{_contact_name(y)} {x['shloff']:g} → {y['shloff']:g}")
        # 묶는 접촉이 맞붙는 넓이 — 파트가 바뀌었거나 그 크기 · 자리가 바뀐 접촉만 셈한다
        if _tied(x) and _tied(y) and (sides.keys() & {"slave", "master"} or (y["slave"] | y["master"]) & resized):
            was, now = _tied_area(a, x, pad), _tied_area(b, y, pad)
            if now == 0 and was != 0 and not any((y["id"], s) in b.unresolved for s in ("slave", "master")):
                unfaced.append(y)
            if None not in (was, now) and abs(now - was) > AREA_TOL * max(was, now):
                sides["area"] = [was, now]
                if now and was and not 1 / MASS_FACTOR <= now / was <= MASS_FACTOR:
                    areas.append(f"{_contact_name(y)} {was:.4g} → {now:.4g}")
        # 묶는 접촉은 아래에서 상대까지 본다
        out = (x["slave"] | x["master"]) - (y["slave"] | y["master"])
        if (out := out & common) and not _tied(y) and not any((y["id"], s) in b.unresolved for s in ("slave", "master")):
            dropped.append((x, y, out))
        # 접촉 표가 잘린 덱은 제목이 빈다 — 이름만 다른 것으로 세지 않는다
        renamed = x["title"] != y["title"] and not ((a.edges_cut or b.edges_cut) and not (x["title"] and y["title"]))
        if sides or renamed:
            diff.append({"id": y["id"], "type": y["type"], "title": y["title"], "follows": follows if sides.keys() & {"slave", "master"} else None, **sides,
                         **({"renamed": [x["title"], y["title"]]} if renamed else {})})
        else:
            same += 1
    for c, s in side_empty[:LINES_MAX]:
        gone_pid = b.absent.get((c["id"], s))
        say("warn", "contact_side_empty", f"{_contact_name(c)}의 {s} 쪽에 솔리드 · 셸 요소가 있는 파트가 하나도 없습니다"
                                                + (f"(가리키는 파트 {gone_pid} 번이 덱에 없음)" if gone_pid else "") + ". 원본에는 있었습니다. "
                                                + ("따라가지 않은 인클루드 안에 있는지 보십시오." if b.unread else "세트나 파트 번호를 새 파트로 옮기십시오."))
    if len(side_empty) > LINES_MAX:
        say("warn", "contact_side_empty", f"한쪽이 빈 접촉이 그 밖에 {len(side_empty) - LINES_MAX}개 더 있습니다.")
    # 덱에 없는 파트를 가리키는 접촉 — 원본부터 그랬으면 참고로, 새로 온 접촉이면 경고로
    told, new_gone, old_gone = {(c["id"], s) for c, s in side_empty}, [], []
    for (cid, s), pid in sorted(b.absent.items(), key=str):
        if (cid, s) in told:
            continue
        x, y = next(((x, y) for x, y in pairs if y is not None and y["id"] == cid), (None, None))
        before = (cid, s) in a.absent or (x is not None and not x[s] and (x["id"], s) not in a.unresolved)
        (old_gone if before else new_gone).append(f"{_contact_name(y) if y else f'접촉 {cid}'}의 {s} 쪽(파트 {pid})")
    some = lambda rows: " · ".join(rows[:LINES_MAX]) + (f" 외 {len(rows) - LINES_MAX}개" if len(rows) > LINES_MAX else "")
    if unfaced:
        say("warn", "tied_area", f"묶는 접촉의 두 쪽이 새 덱에서는 마주 보지 않습니다 — {some([_contact_name(c) for c in unfaced])}. 이 접촉은 아무것도 붙이지 못합니다. "
                                 "새 부품의 자리와 접촉이 가리키는 파트를 확인하십시오.", {i for c in unfaced for i in c["slave"] | c["master"]})
    if areas:
        say("info", "tied_area", f"묶는 접촉이 맞붙는 넓이가 두 배 넘게 달라졌습니다 — {some(areas)}. 파트의 상자와 투영 면적으로 셈한 어림입니다. 붙는 자리의 크기가 의도한 것인지 확인하십시오.")
    if planes:
        say("warn", "contact_plane", f"셸의 접촉면을 접촉마다 정하는 값이 바뀌었습니다 — 선택 카드 G 의 SHLOFF, {some(planes)}. 1 이면 셸의 기준면이 접촉면이고 0 이면 "
                                     "*CONTROL_SHELL 의 CNTCO 를 따릅니다. NLOC 나 OFFSET 으로 기준면을 옮긴 셸이 있으면 처음부터 파고들거나 틈이 생깁니다. 일부러 바꾼 것이 아니면 "
                                     "원본의 값으로 되돌리십시오.")
    if new_gone:
        say("warn", "contact_side_empty", f"새 접촉이 덱에 없는 파트를 가리킵니다 — {some(new_gone)}. 그 접촉은 걸리지 않습니다. 파트 번호를 확인하십시오.")
    if old_gone:
        say("info", "contact_side_empty", f"덱에 없는 파트를 가리키는 접촉이 있습니다 — {some(old_gone)}. 원본에도 있던 것이지만 그 접촉은 걸리지 않습니다. 풀기 전에 상대 파트를 정하십시오.")
    # 남은 파트가 접촉에서 빠졌다 — 다른 접촉으로 옮겨 간 파트는 뺀다
    came_to = {i for c in new for i in c["slave"] | c["master"]} | {i for x, y in pairs if x and y for i in (y["slave"] | y["master"]) - (x["slave"] | x["master"])}
    empty_ids = {id(c) for c, _ in side_empty}
    dropped = [(x, y, left) for x, y, out in dropped if id(y) not in empty_ids and (left := out - came_to)]
    for x, y, left in dropped[:LINES_MAX]:
        say("warn", "contact_lost", f"남아 있는 파트가 {_contact_name(x)}에서 빠졌습니다 — {_named(b, left)}. 접촉의 파트 세트에 넣으십시오.", left)
    if len(dropped) > LINES_MAX:
        say("warn", "contact_lost", f"남아 있는 파트가 빠진 접촉이 그 밖에 {len(dropped) - LINES_MAX}개 더 있습니다.")
    lost = [c for c in gone if all(not c[s] or c[s] & common for s in ("slave", "master"))]
    for c in lost[:LINES_MAX]:
        say("warn", "contact_lost", f"{_contact_name(c)}이 새 덱에 없습니다. 남아 있는 파트가 쓰던 접촉입니다 — {_named(a, (c['slave'] | c['master']) & common)}.",
            (c["slave"] | c["master"]) & common)
    if len(lost) > LINES_MAX:
        say("warn", "contact_lost", f"남아 있는 파트가 쓰던 접촉이 그 밖에 {len(lost) - LINES_MAX}개 더 없어졌습니다.")
    # 묶는 접촉의 상대 — 남은 파트끼리의 묶임이 풀렸거나, 없어진 파트와 묶여 있었는데 새 파트 어느 것과도 묶이지 않았다
    bit = {i: k for k, i in enumerate(sorted(common | removed | added))}
    ta, tb = _tie_partners(a, bit), _tie_partners(b, bit)
    group = lambda pids: sum(1 << bit[i] for i in pids)
    stay, left_out, came_in = group(common), group(removed), group(added)
    loose = {i for i in common if ta.get(i, 0) & stay & ~tb.get(i, 0) or (added and ta.get(i, 0) & left_out and not tb.get(i, 0) & came_in)}
    loose -= {i for c in lost for i in c["slave"] | c["master"]} | {i for c, _ in side_empty for i in c["slave"] | c["master"]}
    if loose:
        say("warn", "contact_lost", f"묶는 접촉(tied)의 상대를 잃은 파트가 있습니다 — {_named(b, loose)}. 새 부품과 이어졌는지 확인하십시오.", loose)
    alone = {i for i in added if i not in b.joined}
    if alone:
        say("info", "part_alone", f"새 파트에 접촉도 연결도 없습니다 — {_named(b, alone)}. 이웃과 절점을 나눠 쓰면 정상입니다.", alone)
    if a.edges_cut or b.edges_cut:
        say("info", "contacts_partial", "접촉 표가 2,000줄에서 잘려 접촉의 제목과 마찰은 일부만 견줬습니다. 어느 파트가 어느 접촉에 드는지는 모두 견줬습니다.")
    if b.unresolved:
        say("info", "contact_unresolved", f"새 덱의 접촉 면 {len(b.unresolved)}개는 어느 파트인지 풀지 못해 견주지 못했습니다.")
    return {"same": same, "removed": _cut([_contact_row(c) for c in gone], limit), "added": _cut([_contact_row(c) for c in new], limit), "changed": _cut(diff, limit)}


def whole_counts(meta) -> dict | None:
    """그 파일의 키워드 수 — 끝까지 센 것만. 예전 판은 큰 파일의 앞 8 MB 만 세었다."""
    got = meta.get("keyword_counts") if isinstance(meta, dict) else None
    return got if isinstance(got, dict) and (meta.get("keyword_counts_whole") or not meta.get("truncated_scan")) else None


def _done(checks: list[dict], text: str, **out) -> dict:
    checks.sort(key=lambda c: LEVELS.index(c["level"]))
    n = {lv: sum(c["level"] == lv for c in checks) for lv in LEVELS}
    verdict = "broken" if n["error"] else "check" if n["warn"] else "ok"
    tail = " · ".join(f"{name} {n[lv]}" for lv, name in (("error", "오류"), ("warn", "경고"), ("info", "참고")) if n[lv])
    return {"verdict": verdict, "summary": text + (f" 점검 — {tail}." if tail else " 점검에서 걸린 것이 없습니다."),
            "totals": None, "replaced": None, "parts": None, "contacts": None, **out, "checks": checks}
