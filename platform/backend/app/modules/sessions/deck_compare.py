# 두 덱의 차이와 점검 줄 — 올릴 때 잰 메타(파트 표 · 접촉)만 읽어 파트 · 접촉 · 질량 · 자리 · 단위를 견준다
"""부품 앱(배터리 · FPCB · 방열 …)이 돌려준 덱을 원본과 견준다(계획 docs/01-plan/features/forge-roundtrip-1224.plan.md).

덱을 다시 열지 않는다 — 업로드 때 `kfile_inspect` 가 남긴 meta 만 본다. 값은 덱 단위 그대로다. 파트는 PID 로, 접촉은 번호 · 형 · 제목으로 짝짓고
번호가 밀린 접촉(`_ID` 없는 접촉은 덱 차례가 번호다)은 형과 두 덱에 다 있는 파트의 겹침으로 짝짓는다.
"""
from __future__ import annotations

import math

LIMIT = 30                 # 목록마다 싣는 줄(기본)
LIMIT_MAX = 200
PIDS_MAX = 30              # 한 줄에 싣는 PID
REL_TOL = 1e-5             # 메타의 실수는 유효 숫자 여섯 자리다
PLACE_TOL = 0.05           # 새 파트가 원본 크기를 벗어나도 되는 거리(원본 대각선의 몫)
MASS_FACTOR = 2.0          # 바꿔 넣은 자리의 질량이 이 배를 넘거나 그 역수보다 작으면 말한다
SOUND_MAX = 3.0e4          # 재질의 음속 상한(m/s) — 흑연 시트의 면 방향이 2만 남짓이다
# 고체의 밀도(20 ~ 25,000 kg/m³)는 세 자릿수 폭이라 단위마다 자리가 겹치지 않는다 — (아래 끝, 단위, 음속을 m/s 로 바꾸는 몫)
DENSITY_UNITS = ((2e-11, "ton/mm³", 1e-3), (2.5e-8, "kg/mm³", 1.0), (2.5e-5, "g/mm³", 1.0), (2.5e-2, "g/cm³", None),
                 (25.0, "kg/m³", 1.0), (2.5e4, None, None))
LEVELS = ("error", "warn", "info")


def _num(v) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def _same(x, y) -> bool:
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


class Deck:
    """한 덱의 메타에서 견줄 것만 뽑는다."""

    def __init__(self, meta: dict | None):
        self.meta = meta if isinstance(meta, dict) else {}
        mm = self.meta.get("modelmeta")
        self.mm = mm if isinstance(mm, dict) else {}
        self.parts = {int(p["pid"]): _part(p) for p in self.mm.get("parts") or [] if isinstance(p, dict) and "pid" in p}
        recipe = self.mm.get("modeling_recipe")
        self.recipe = recipe if isinstance(recipe, dict) and isinstance(recipe.get("parts"), list) else None
        self.cards = {int(p["pid"]) for p in self.recipe["parts"]} if self.recipe else set(self.parts)
        self.contacts = self._contacts() if self.recipe else None
        self.joined = {int(p["pid"]) for p in self.recipe["parts"]
                       if (p.get("deck") or {}).get("contacts") or (p.get("deck") or {}).get("connections")} if self.recipe else set()
        closure = self.mm.get("include_closure")
        rows = closure.get("not_followed") if isinstance(closure, dict) else None
        self.unread = list(dict.fromkeys((str(r.get("keyword")), str(r["name"])) for r in rows or [] if isinstance(r, dict) and r.get("name")))
        self.unresolved = {(u.get("id"), u.get("side")) for u in ((self.recipe or {}).get("deck") or {}).get("unresolved") or []
                           if isinstance(u, dict) and u.get("what") == "contact"}

    @property
    def measured(self) -> bool:
        return bool(self.parts) and not self.mm.get("error")

    def why_not(self) -> str:
        return str(self.mm.get("error") or self.meta.get("info_error") or "파트가 있는 K파일이 아닙니다")[:300]

    def _contacts(self) -> list[dict]:
        conn = self.mm.get("connectivity") if isinstance(self.mm.get("connectivity"), dict) else {}
        titles = {(c.get("cid"), c.get("type")): c.get("title") or ""
                  for k in ("contact_edges", "single_surface") for c in conn.get(k) or [] if isinstance(c, dict)}
        out: dict[tuple, dict] = {}
        for p in self.recipe["parts"]:
            for c in (p.get("deck") or {}).get("contacts") or []:
                key = (c.get("id"), c.get("type"))
                row = out.setdefault(key, {"id": key[0], "type": key[1], "title": titles.get(key, ""), "slave": set(), "master": set()})
                if int(p["pid"]) in self.parts and c.get("side") in ("slave", "master"):       # 요소 없는 *PART 는 닿을 것이 없다
                    row[c["side"]].add(int(p["pid"]))
        return list(out.values())

    def box(self, pids=None) -> tuple[list, list] | None:
        got = [p["bbox"] for i, p in self.parts.items() if (pids is None or i in pids) and p["bbox"]]
        return ([min(b[0][k] for b in got) for k in range(3)], [max(b[1][k] for b in got) for k in range(3)]) if got else None

    def mass(self, pids=None) -> tuple[float, list[int]]:
        rows = [(i, p["mass"]) for i, p in sorted(self.parts.items()) if pids is None or i in pids]
        return sum(m for _, m in rows if m is not None), [i for i, m in rows if m is None]


def _part(p: dict) -> dict:
    kf = (p.get("material") or {}).get("kfile") or {}
    lo, hi = p.get("bbox_min"), p.get("bbox_max")
    box = ([float(v) for v in lo], [float(v) for v in hi]) if isinstance(lo, list) and isinstance(hi, list) and len(lo) == len(hi) == 3 else None
    return {"pid": int(p["pid"]), "title": str(p.get("title") or ""), "type": p.get("elem_class"), "elements": p.get("n_elems"),
            "nodes": p.get("n_node"), "thickness": _num(p.get("thickness")), "mass": _num(p.get("mass")),
            "material": (kf.get("keyword") or "").removeprefix("*").removesuffix("_TITLE") or None,
            "density": _num(kf.get("rho")) or None, "modulus": _num(kf.get("E")) or None, "bbox": box}


def _brief(p: dict) -> dict:
    return {k: p[k] for k in ("pid", "title", "type", "elements", "thickness", "mass", "material")}


def _changes(x: dict, y: dict, slack: float) -> dict:
    out = {k: [x[k], y[k]] for k in ("title", "type", "elements", "nodes", "thickness", "mass", "material", "density", "modulus")
           if not _same(x[k], y[k])}
    if x["bbox"] and y["bbox"] and any(abs(p - q) > slack for a, b in zip(x["bbox"], y["bbox"]) for p, q in zip(a, b)):
        out["bbox"] = [x["bbox"], y["bbox"]]
    return out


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
    """접촉 짝 — 번호 · 형 · 제목이 같은 것, 번호 · 형, 그리고 형이 같고 두 덱에 다 있는 파트가 절반 넘게 겹치는 것."""
    left, right, pairs = list(a), list(b), []
    for key in (lambda c: (c["id"], c["type"], c["title"]), lambda c: (c["title"] or None, c["type"]), lambda c: (c["id"], c["type"])):
        index: dict = {}
        for c in right:
            index.setdefault(key(c), []).append(c)
        for c in list(left):
            k = key(c)
            if k[0] is not None and len(index.get(k, ())) == 1 and sum(key(x) == k for x in left) == 1:
                pairs.append((c, index[k][0]))
                left.remove(c)
                right.remove(index.pop(k)[0])

    def overlap(x, y) -> float:
        x, y = ({(s, i) for s in ("slave", "master") for i in c[s] & common} for c in (x, y))
        return len(x & y) / len(x | y) if x | y else 0.0
    scored = sorted(((overlap(x, y), i, j) for i, x in enumerate(left) for j, y in enumerate(right) if x["type"] == y["type"]), key=lambda t: (-t[0], t[1], t[2]))
    ui, uj = set(), set()
    for s, i, j in scored:
        if s >= 0.5 and i not in ui and j not in uj:
            pairs.append((left[i], right[j]))
            ui.add(i)
            uj.add(j)
    pairs += [(c, None) for i, c in enumerate(left) if i not in ui] + [(None, c) for j, c in enumerate(right) if j not in uj]
    return pairs


def _contact_name(c: dict) -> str:
    return f"접촉 {c['id']}" + (f"({c['title']})" if c["title"] else f"({c['type']})")


def _contact_row(c: dict) -> dict:
    return {"id": c["id"], "type": c["type"], "title": c["title"], "slave": _pids(c["slave"]), "slave_total": len(c["slave"]),
            "master": _pids(c["master"]), "master_total": len(c["master"])}


def compare(meta_a: dict | None, meta_b: dict | None, *, missing_a: list[str] | None = None, missing_b: list[str] | None = None,
            moved: list[str] | None = None, same_file: bool = False, limit: int = LIMIT) -> dict:
    """a 를 기준으로 b 가 무엇이 다른지 — {verdict, summary, totals, replaced, parts, contacts, checks}.

    missing_* 는 덱이 부르는데 세션에 없는 파일, moved 는 새 덱을 지을 때와 지금이 다른 원본 파일의 이름이다."""
    a, b, checks = Deck(meta_a), Deck(meta_b), []

    def say(level: str, code: str, message: str, pids=()) -> None:
        checks.append({"level": level, "code": code, "message": message, **({"pids": _pids(pids)} if pids else {})})

    if missing_b:
        say("error", "include_missing", f"새 덱이 부르는 파일 {len(missing_b)}개가 세션에 없습니다 — {', '.join(missing_b[:5])}. 같은 이름(하위 폴더까지)으로 올리십시오.")
    if missing_a:
        say("warn", "include_missing", f"원본 덱이 부르는 파일 {len(missing_a)}개가 세션에 없어 원본의 값이 온전하지 않습니다 — {', '.join(missing_a[:5])}.")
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

    pa, pb = set(a.parts), set(b.parts)
    common, removed, added = pa & pb, pa - pb, pb - pa
    box_a, box_b = a.box(), b.box()
    diag = math.dist(*box_a) if box_a else 0.0
    changed = {i: c for i in sorted(common) if (c := _changes(a.parts[i], b.parts[i], max(diag * REL_TOL, 1e-9)))}
    mass_a, unknown_a = a.mass()
    mass_b, unknown_b = b.mass()

    # 바꿔 넣은 자리 — 없어진 파트들과 새 파트들
    replaced = None
    if removed and added:
        (ma, ua), (mb, ub) = a.mass(removed), b.mass(added)
        ba, bb = a.box(removed), b.box(added)
        shift = math.dist(*([(p + q) / 2 for p, q in zip(*x)] for x in (ba, bb))) if ba and bb else None
        replaced = {"mass": [ma, mb], "mass_unknown": [_pids(ua), _pids(ub)], "box": [ba, bb], "center_shift": shift}
        if ba and bb and any(bb[0][k] > ba[1][k] + 1e-9 * diag or ba[0][k] > bb[1][k] + 1e-9 * diag for k in range(3)):
            say("warn", "out_of_place", f"새 파트들의 자리가 없어진 파트들의 자리와 겹치지 않습니다(중심이 {shift:.4g} 떨어짐). 좌표계를 확인하십시오.", added)
        if ma > 0 and (mb > MASS_FACTOR * ma or (not ub and mb * MASS_FACTOR < ma)):
            say("warn", "mass_shift", f"바꿔 넣은 자리의 질량이 {ma:.4g} 에서 {mb:.4g} 로 {mb / ma:.3g} 배가 됐습니다. 밀도와 두께를 확인하십시오.", added)
    if box_a:
        far = [i for i in added if (p := b.parts[i]["bbox"]) and max(max(box_a[0][k] - p[0][k], p[1][k] - box_a[1][k]) for k in range(3)) > PLACE_TOL * diag]
        if far:
            say("warn", "out_of_place", f"새 파트가 원본 모델의 바깥으로 나갔습니다 — {_named(b, far)}. 좌표계와 길이 단위를 확인하십시오.", far)

    # 재질의 단위 — 새 파트와 재질 값이 바뀐 파트만
    units = [u for p in a.parts.values() if p["density"] and (u := density_unit(p["density"])[0])]
    main_unit = max(set(units), key=units.count) if units else None
    fresh = added | {i for i, c in changed.items() if "density" in c or "modulus" in c}
    odd: dict[str, list[int]] = {}
    stiff = []
    for i in sorted(fresh):
        rho, e = b.parts[i]["density"], b.parts[i]["modulus"]
        if not rho:
            continue
        unit, scale = density_unit(rho)
        if main_unit and unit not in units:
            odd.setdefault(unit or "고체의 밀도로 볼 수 없는 값", []).append(i)
        elif e and scale and math.sqrt(e / rho) * scale > SOUND_MAX:
            stiff.append(i)
    for unit, pids in odd.items():
        say("warn", "density_unit", f"새 재질의 밀도가 {unit} 크기입니다. 원본은 {main_unit} 크기입니다 — {_named(b, pids)}"
                                    f"(예 {b.parts[pids[0]]['density']:.4g}). 단위를 확인하십시오.", pids)
    if stiff:
        say("warn", "modulus_unit", f"탄성계수가 밀도에 견줘 너무 큽니다(음속이 {SOUND_MAX:,.0f} m/s 를 넘습니다) — {_named(b, stiff)}"
                                    f"(예 E {b.parts[stiff[0]]['modulus']:.4g}). Pa 와 MPa 를 확인하십시오.", stiff)

    contacts = _contacts(a, b, common, removed, added, say, limit)

    # 덱이 깨진 표지 — 원본보다 늘어난 것만
    more = (b.mm.get("element_id_collisions") or 0, a.mm.get("element_id_collisions") or 0)
    if more[0] > more[1]:
        say("error", "element_collision", f"요소 번호가 겹쳐 {more[0]:,}개를 잃었습니다(원본 {more[1]:,}개). 새 부품의 요소 번호를 원본의 가장 큰 번호 위로 옮기십시오.")
    ra, rb = ((d.meta.get("ref_dangling") or {}) for d in (a, b))
    if (rb.get("count") or 0) + (rb.get("damaged") or 0) > (ra.get("count") or 0) + (ra.get("damaged") or 0):
        top = "; ".join(f"{t.get('line')}행 {t.get('keyword')} {t.get('what')}" for t in (rb.get("top") or [])[:3])
        say("error" if rb.get("grade") == "certain" else "warn", "ref_dangling",
            f"없는 것을 가리키는 카드가 {ra.get('count') or 0}건에서 {rb.get('count') or 0}건으로 늘었습니다" + (f" — {top}" if top else "") + ".")
    empty = (b.cards - pb) - (a.cards - pa)
    if empty:
        say("info", "empty_part", f"요소가 없는 *PART 가 남았습니다 — {' · '.join(map(str, _pids(empty)))}. 풀이에는 영향이 없습니다.", empty)
    new_unknown = [i for i in unknown_b if i not in unknown_a]
    if new_unknown:
        say("info", "mass_unknown", f"밀도를 읽지 못해 질량이 빈 파트가 있습니다 — {_named(b, new_unknown)}. 질량 합계는 잰 파트만의 값입니다.", new_unknown)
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
                   "mass": [mass_a, mass_b], "mass_unknown": [len(unknown_a), len(unknown_b)], "size": [size(box_a), size(box_b)]},
        "replaced": replaced,
        "parts": {"same": len(common) - len(changed), "removed": _cut([_brief(a.parts[i]) for i in sorted(removed)], limit),
                  "added": _cut([_brief(b.parts[i]) for i in sorted(added)], limit),
                  "changed": _cut([{"pid": i, "title": b.parts[i]["title"], "changes": c} for i, c in changed.items()], limit)},
        "contacts": contacts}
    text = (f"파트 {len(pa)} → {len(pb)}개(없어짐 {len(removed)} · 새로 {len(added)} · 바뀜 {len(changed)})"
            + (f", 접촉 {len(a.contacts)} → {len(b.contacts)}개" if contacts is not None else "") + f", 질량 {mass_a:.4g} → {mass_b:.4g}"
            + (f"(못 잰 파트 {len(unknown_a)} → {len(unknown_b)}개)" if unknown_a or unknown_b else "") + ".")
    return _done(checks, text, **out)


def _contacts(a: Deck, b: Deck, common, removed, added, say, limit) -> dict | None:
    """접촉의 차이 — 두 덱 가운데 하나라도 접촉 표가 없으면 null(그렇다고 말한다)."""
    if a.contacts is None or b.contacts is None:
        who = " · ".join(n for d, n in ((a, "원본"), (b, "새")) if d.contacts is None)
        say("info", "contacts_unknown", f"{who} 덱에 접촉 표가 없습니다(예전 판이 잰 파일). 그 덱을 다시 올리면 접촉도 견줍니다.")
        return None
    gone, new, diff, same, side_empty = [], [], [], 0, []
    for x, y in _pair(a.contacts, b.contacts, common):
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
        if sides or x["title"] != y["title"]:
            diff.append({"id": y["id"], "type": y["type"], "title": y["title"], "follows": follows, **sides})
        else:
            same += 1
    for c, s in side_empty:
        say("warn", "contact_side_empty", f"{_contact_name(c)}의 {s} 쪽에 요소 있는 파트가 하나도 없습니다. 원본에는 있었습니다. "
                                                + ("따라가지 않은 인클루드 안에 있는지 보십시오." if b.unread else "세트나 파트 번호를 새 파트로 옮기십시오."))
    lost = [c for c in gone if all(not c[s] or c[s] & common for s in ("slave", "master"))]
    for c in lost[:5]:
        say("warn", "contact_lost", f"{_contact_name(c)}이 새 덱에 없습니다. 남아 있는 파트가 쓰던 접촉입니다 — {_named(a, (c['slave'] | c['master']) & common)}.",
            (c["slave"] | c["master"]) & common)
    ties = lambda d: {i: sum(1 for c in d.contacts if "TIED" in str(c["type"]) or "TIEBREAK" in str(c["type"]) if i in c["slave"] | c["master"]) for i in common}
    ta, tb = ties(a), ties(b)
    loose = {i for i in common if tb[i] < ta[i]} - {i for c in lost for i in c["slave"] | c["master"]} - {i for c, _ in side_empty for i in c["slave"] | c["master"]}
    if loose:
        say("warn", "contact_lost", f"묶는 접촉(tied)이 줄어든 파트가 있습니다 — {_named(b, loose)}. 새 부품과 이어졌는지 확인하십시오.", loose)
    alone = {i for i in added if i not in b.joined}
    if alone:
        say("info", "part_alone", f"새 파트에 접촉도 연결도 없습니다 — {_named(b, alone)}. 이웃과 절점을 나눠 쓰면 정상입니다.", alone)
    if b.unresolved:
        say("info", "contact_unresolved", f"새 덱의 접촉 면 {len(b.unresolved)}개는 어느 파트인지 풀지 못해 견주지 못했습니다.")
    return {"same": same, "removed": _cut([_contact_row(c) for c in gone], limit), "added": _cut([_contact_row(c) for c in new], limit), "changed": _cut(diff, limit)}


def _done(checks: list[dict], text: str, **out) -> dict:
    checks.sort(key=lambda c: LEVELS.index(c["level"]))
    n = {lv: sum(c["level"] == lv for c in checks) for lv in LEVELS}
    verdict = "broken" if n["error"] else "check" if n["warn"] else "ok"
    tail = " · ".join(f"{name} {n[lv]}" for lv, name in (("error", "오류"), ("warn", "경고"), ("info", "참고")) if n[lv])
    return {"verdict": verdict, "summary": text + (f" 점검 — {tail}." if tail else " 점검에서 걸린 것이 없습니다."),
            "totals": None, "replaced": None, "parts": None, "contacts": None, **out, "checks": checks}
