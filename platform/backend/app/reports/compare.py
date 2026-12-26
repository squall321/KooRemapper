# 리포트를 견준 결론 — 나아졌는지 · 어느 파트가 달라졌는지 · 같은 방향끼리도 그런지 · 견주어도 되는지를 문장으로(DB 를 모르는 셈)
"""첫 리포트가 기준이다. 케이스마다의 파트 최댓값만 읽는다. 콘솔의 리포트 비교 화면과 MCP compare_reports 가 같은 글을 쓴다.

최댓값은 떨어뜨린 방향이 많을수록 커지기 쉽다. 그래서 방향 세트가 다르면 방향의 가운뎃값을 함께 보고, 둘이 반대로 말하면 그것을 결론에 적는다.
같은 방향은 이름이 아니라 자세가 가리키는 실제 낙하 방향으로 맞춘다(옛 시나리오에는 이름과 다른 쪽으로 떨어진 케이스가 있다).
셈은 두 리포트에 다 있는 파트로만 한다 — 가장 나쁘던 파트가 한쪽에만 있으면 나머지가 모두 높아졌는데도 최악값은 낮아져 보인다."""
from __future__ import annotations

import math
import statistics
from collections import defaultdict
from itertools import product

from app.reports import analyze, parser
from app.reports.headline import TO_MPA, _clean, _where, direction, josa, num, stress_unit, times

COMPARE_MAX = 8
MATCH_DEG = 3.0        # 이 안이면 같은 방향이다
SAME = 0.1             # ±10 % 안은 비슷한 것으로 본다
MIN_PLACES = 5         # 가운뎃값과 같은 방향의 셈은 이만큼은 있어야 말한다
WHOLE = 0.8            # 두 세트의 이만큼이 같은 방향이면 같은 세트로 본다
KIND = {"deep": "단건 심층", "sphere": "전각도 낙하", "impact": "전위치 부분충격"}      # 콘솔의 종류 이름과 같다


def change(r: float, but: bool = False) -> str:
    """기준의 r 배 — 「거의 같습니다」 · 「4.7배입니다」 · 「44% 높습니다」 · 「79% 낮습니다」. but — 「79% 낮지만」."""
    if abs(r - 1) <= SAME:
        return "거의 같" + ("지만" if but else "습니다")
    if r >= 2:
        return times(r) + ("지만" if but else "입니다")
    return (f"{r - 1:.0%} 높" if r > 1 else f"{1 - r:.0%} 낮") + ("지만" if but else "습니다")


def _value(m, key: str) -> float | None:
    v = m.get(key) if isinstance(m, dict) else None
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _place(identity: dict, kind: str):
    """같은 곳인지 가르는 값 — sphere 는 실제 낙하 방향의 벡터, impact 는 면과 자리."""
    if kind == "sphere":
        return parser._angle_vec(identity.get("angle") or {}) if direction(identity, kind) else None
    if kind == "impact":
        x, y = identity.get("pos_x"), identity.get("pos_y")
        return (identity.get("face"), round(x, 2), round(y, 2)) if x is not None and y is not None else identity.get("pos_id")
    return None


def _top(parts: dict) -> tuple | None:
    return max(((p, r["value"], r) for p, r in parts.items()), key=lambda r: r[1], default=None)


def _shared(side: dict, keep: set) -> dict:
    """그 파트들만 남긴 리포트 — 케이스마다의 최댓값도 그 파트들로 센다."""
    cases = [{**c, "v": v} for c in side["cases"] if (v := {p: x for p, x in c["v"].items() if p in keep})]
    parts = {p: r for p, r in side["parts"].items() if p in keep}
    return {**side, "cases": cases, "parts": parts, "top": _top(parts)}


def _load(rep: dict, key: str, scale: float) -> dict:
    """한 리포트 — cases[{case, at, place, v{파트: 값}}] · top(가장 나쁜 파트 · 값 · 케이스) · parts{파트: {value, mid, case_key, where, safety_factor}}."""
    cases, by, margin = [], defaultdict(list), {}
    for case, identity, pm in map(analyze._view, rep["cases"]):
        got = {}
        for p, m in pm.items():
            if not str(p).lstrip("-").isdigit():
                continue
            v, sf = _value(m, key), _value(m, "safety_factor")
            if v is not None:
                got[int(p)] = v * scale
            if sf is not None:
                margin[int(p)] = min(sf, margin.get(int(p), sf))
        if got:
            c = {"case": case, "at": direction(identity, rep["kind"]), "place": _place(identity, rep["kind"]), "v": got}
            cases.append(c)
            for p, v in got.items():
                by[p].append((v, c))
    parts = {}
    for p, vs in by.items():
        v, c = max(vs, key=lambda r: r[0])
        parts[p] = {"value": v, "mid": statistics.median(x for x, _ in vs) if len(vs) >= MIN_PLACES else None, "case_key": c["case"],
                    "where": _where(c["at"]) if c["at"] else None, "safety_factor": margin.get(p)}
    return {"cases": cases, "parts": parts, "top": _top(parts), "names": {p: _clean(n) for p, n in analyze._name_map(rep.get("parts")).items() if _clean(n)}}


def _pairs(a: list, b: list, kind: str) -> list[tuple[int, int]]:
    """같은 방향(위치)끼리의 짝 — 하나는 한 번만 쓴다."""
    if kind == "impact":
        free = defaultdict(list)
        for i, c in enumerate(a):
            free[c["place"]].append(i)
        return [(free[c["place"]].pop(0), j) for j, c in enumerate(b) if c["place"] is not None and free.get(c["place"])]
    if kind != "sphere":
        return []
    near = 2 * math.sin(math.radians(MATCH_DEG) / 2)
    cell = lambda v: tuple(math.floor(x / near) for x in v)
    grid, found = defaultdict(list), []
    for i, c in enumerate(a):
        if c["place"]:
            grid[cell(c["place"])].append(i)
    for j, c in enumerate(b):
        if c["place"]:
            at = cell(c["place"])
            for step in product((-1, 0, 1), repeat=3):
                for i in grid.get(tuple(x + d for x, d in zip(at, step)), ()):
                    d = math.dist(a[i]["place"], c["place"])
                    if d <= near:
                        found.append((d, i, j))
    left, right, out = set(), set(), []
    for _, i, j in sorted(found):
        if i not in left and j not in right:
            left.add(i), right.add(j), out.append((i, j))
    return out


def _height(mm: float) -> str:
    return f"{mm / 1000:.2f} m" if mm >= 1000 else f"{mm:.0f} mm"


def _verdict(a: dict, b: dict, ra: dict, rb: dict, what: str, unit: str) -> dict:
    """기준 a 에 견준 b — {headline, points[], caveats[], ratio, same_places, same_set}. 같은 번호의 파트가 하나도 없거나 기준의 값이 0 이면 ratio 가 null 이다."""
    kind = ra["kind"] if ra["kind"] == rb["kind"] else None
    place = "위치" if kind == "impact" else "방향"
    name = lambda p: a["names"].get(p) or b["names"].get(p) or f"파트 {p}"
    keep = set(a["parts"]) & set(b["parts"])
    single = len(set(a["parts"]) ^ set(b["parts"]))
    if not keep:
        return {"headline": "번호가 같은 파트가 하나도 없어 견주지 못했습니다.", "points": [], "ratio": None, "same_places": 0, "same_set": False,
                "caveats": ["파트는 번호로 맞춥니다. 번호를 다시 매긴 덱이면 이 비교로는 나아졌는지 알 수 없습니다."]}
    # 가장 나쁜 파트가 한쪽에만 있으면 견준 값에서 빠지므로 따로 말한다
    apart = [f"{which} 리포트에만 있는 {name(s['top'][0])}({num(s['top'][1])} {unit})" for which, s in (("기준", a), ("견준", b)) if s["top"][0] not in keep]
    a, b = _shared(a, keep), _shared(b, keep)
    (pa, va, wa), (pb, vb, wb) = a["top"], b["top"]
    r, na, nb = vb / va if va > 0 else None, len(a["cases"]), len(b["cases"])
    peak = lambda side, i: max(side["cases"][i]["v"].values())
    pairs = _pairs(a["cases"], b["cases"], kind) if kind else []
    whole = bool(pairs) and len(pairs) >= WHOLE * max(na, nb)
    many = kind in ("sphere", "impact") and min(na, nb) >= MIN_PLACES
    ma, mb = (statistics.median(peak(s, i) for i in range(len(s["cases"]))) for s in (a, b)) if many else (0, 0)
    met = [(peak(a, i), peak(b, j)) for i, j in pairs if peak(a, i) > 0]      # 같은 방향의 최댓값 짝
    alike = statistics.median(y / x for x, y in met) if met else None
    # 최댓값의 차이를 받쳐 줄 경향 — 같은 세트면 같은 방향끼리, 다른 세트면 방향의 가운뎃값, 그것도 못 세면 짝지어진 몇 방향
    trend = alike if whole or not many else mb / ma if ma > 0 else None
    alone = bool(met) and not whole and not many
    one = f"({num(met[0][0])} → {num(met[0][1])} {unit})" if len(met) == 1 else ""

    span = f"{num(va)} → {num(vb)} {unit}"
    split = r is not None and trend is not None and (r > 1 + SAME > trend or r < 1 - SAME < trend)
    if r is None:             # 기준의 값이 0 — 몇 배인지는 말할 수 없다
        lead = f"최악 {josa(what, '은', '는')} 기준이 0이라 몇 배인지 셀 수 없습니다({span})." if vb > 0 else f"{josa(what, '은', '는')} 두 리포트 모두 0입니다."
    elif split:
        lead = f"최악 {josa(what, '은', '는')} {change(r, True)}({span}), " + (
            f"같은 {place} {len(met)}개에서는 {change(trend)}{one}." if alone else f"같은 {place}끼리 견주면 가운뎃값이 {change(trend)}." if whole else f"{place}의 가운뎃값은 {change(trend)}({num(ma)} → {num(mb)} {unit}).")
    else:
        lead = f"최악 {josa(what, '이', '가')} {change(r)} — {span}."
    if apart:
        lead = "두 리포트에 다 있는 파트로 보면 " + lead
    placed = all(c["place"] is not None for s in (a, b) for c in s["cases"])
    if placed and max(na, nb) == 1 and kind in ("sphere", "impact") and not pairs:
        lead += f" 다만 두 리포트의 {josa(place, '이', '가')} 다릅니다."

    points: list[dict] = []
    say = lambda k, t: points.append({"key": k, "text": t})
    if len(met) == 1 and not (split and alone) and max(na, nb) > 1:
        say("same", f"같은 {josa(place, '은', '는')} 하나이고, 거기서는 {change(alike)}{one}.")
    elif len(met) > 1:
        up, down = sum(y > x * (1 + SAME) for x, y in met), sum(y < x * (1 - SAME) for x, y in met)
        say("same", f"같은 {place} {len(met)}개끼리 견주면 {up}개에서 높아지고 {down}개에서 낮아졌습니다({place}마다의 최댓값).")
    if many and not whole and ma > 0:
        say("middle", ("" if split else f"{place}의 가운뎃값은 {change(mb / ma)} — {num(ma)} → {num(mb)} {unit}. ") + f"최댓값은 한 {josa(place, '이', '가')} 정하고, 가운뎃값은 전체의 경향입니다.")
    both = [(p, a["parts"][p]["value"], b["parts"][p]["value"]) for p in a["parts"] if p in b["parts"]]
    up, down = [x for x in both if x[2] > x[1] * (1 + SAME)], [x for x in both if x[2] < x[1] * (1 - SAME)]
    if both:
        n = len(both)
        text = (f"견준 파트 {n}개가 모두 {'높아졌' if up else '낮아졌'}습니다." if n > 1 and n in (len(up), len(down)) else f"견준 파트 {n}개가 모두 비슷합니다(±{SAME:.0%} 안)." if not up and not down
                else f"견준 파트 {n}개 가운데 {len(up)}개가 높아지고 {len(down)}개가 낮아졌습니다.")
        for word, moved in (("높아진", up), ("낮아진", down)):
            if moved:
                p, x, y = max(moved, key=lambda q: abs(q[2] - q[1]))
                text += f" 가장 크게 {word} 파트는 {name(p)}입니다({num(x)} → {num(y)} {unit})."
        say("parts", text)
    among = "두 리포트에 다 있는 파트 가운데 " if apart else ""
    some = va > 0 and vb > 0      # 모두 0 이면 가장 나쁜 파트 · 방향이 없다
    if some:
        say("worst", f"{among}가장 나쁜 파트는 두 리포트 모두 {name(pa)}입니다." if pa == pb else f"{among}가장 나쁜 파트가 바뀌었습니다 — {name(pa)} → {name(pb)}.")
    if some and wa["where"] and wb["where"]:
        at = {(a["cases"][i]["case"], b["cases"][j]["case"]) for i, j in pairs}
        say("where", f"가장 나쁜 {place}도 같습니다 — {wb['where']}." if (wa["case_key"], wb["case_key"]) in at else f"가장 나쁜 {josa(place, '이', '가')} 바뀌었습니다 — {wa['where']} → {wb['where']}.")

    caveats: list[str] = []
    if not kind:
        caveats.append(f"종류가 다른 리포트입니다({KIND.get(ra['kind'], ra['kind'])} · {KIND.get(rb['kind'], rb['kind'])}) — 물리적으로 다른 시험이라 값을 그대로 견줄 수 없습니다.")
    ha, hb = ra.get("drop_height"), rb.get("drop_height")
    if ha and hb and abs(ha - hb) > 0.01 * max(ha, hb):
        caveats.append(f"낙하 높이가 다릅니다({_height(ha)} · {_height(hb)}) — 설계가 같아도 값이 달라집니다.")
    if kind in ("sphere", "impact") and max(na, nb) == 1 and placed and not pairs:
        caveats.append(f"한 {place}씩만 푼 리포트인데 그 {josa(place, '이', '가')} 다릅니다({wa['where']} · {wb['where']}) — 설계가 같아도 값이 달라집니다.")
    elif kind in ("sphere", "impact") and not whole and max(na, nb) > 1:
        caveats.append(f"떨어뜨린 {josa(place, '이', '가')} 다릅니다({na}개 · {nb}개, 같은 {place} {len(pairs)}개) — {josa(place, '이', '가')} 많을수록 최댓값은 커지기 쉽습니다.")
    renamed = [(p, a["names"][p], b["names"][p]) for p, _, _ in both if a["names"].get(p) and b["names"].get(p) and a["names"][p].lower() != b["names"][p].lower()]
    if renamed:
        p, x, y = renamed[0]
        caveats.append(f"번호는 같은데 이름이 다른 파트가 {len(renamed)}개입니다(예: {p}번 {x} · {y}) — 번호로 맞췄으니 같은 부품인지 확인하십시오.")
    if apart:
        caveats.append(f"한쪽에만 있는 파트 {single}개는 견주지 않았습니다. 그 가운데 가장 큰 값은 {', '.join(apart)}입니다.")
    elif single:
        caveats.append(f"한쪽에만 있는 파트 {single}개는 견주지 않았습니다.")
    return {"headline": lead, "points": points, "caveats": caveats, "ratio": r, "same_places": len(pairs), "same_set": whole}


def compare(reports: list[dict]) -> dict:
    """{measured, metric, unit, base, others[], parts[]}. 리포트 하나는 {id, kind, drop_height, parts, summary, sim_params, cases}. 값은 기준의 단위로 적는다."""
    units = [stress_unit(r.get("summary"), r.get("sim_params")) for r in reports]
    has = lambda r, k: any((_value(m, k) or 0) > 0 for c in r["cases"] for m in analyze._view(c)[2].values())
    key = next((k for k in ("peak_stress", "peak_g") if all(has(r, k) for r in reports)), None)
    base = reports[0]["id"]
    if key is None:
        return {"measured": False, "metric": None, "unit": None, "base": base, "others": [], "parts": []}
    stress = key == "peak_stress"
    unit, what = (units[0], "응력") if stress else ("G", "가속도")
    sides = [_load(r, key, TO_MPA[u] / TO_MPA[units[0]] if stress else 1.0) for r, u in zip(reports, units)]
    others = []
    for r, side, u in zip(reports[1:], sides[1:], units[1:]):
        v = _verdict(sides[0], side, reports[0], r, what, unit)
        if stress and u != unit:
            v["caveats"].append(f"응력 단위가 다른 리포트입니다({unit} · {u}) — {unit}로 바꿔 적었습니다.")
        others.append({"id": r["id"], **v})
    rows = {}
    for r, side in zip(reports, sides):
        for p, v in side["parts"].items():
            row = rows.setdefault(p, {"part_id": p, "name": None, "by": {}})
            row["name"] = row["name"] or side["names"].get(p)
            row["by"][r["id"]] = v
    return {"measured": True, "metric": key, "unit": unit, "base": base, "others": others,
            "parts": sorted(rows.values(), key=lambda x: (-max(v["value"] for v in x["by"].values()), x["part_id"]))}
