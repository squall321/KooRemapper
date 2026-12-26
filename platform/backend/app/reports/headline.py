# 리포트 하나의 결론 — 어느 파트가 · 어느 방향에서 · 얼마나 두드러지게 나쁜지와 어디까지 믿을 수 있는지를 문장으로(DB 를 모르는 셈)
"""케이스마다의 파트 최댓값만 읽는다(원본 HTML 을 다시 열지 않는다). 콘솔의 리포트 화면 · 대시보드의 「지금 볼 것」 · MCP 가 같은 글을 쓴다.

차례 — 항복을 넘은 파트가 있으면 그것이 먼저이고, 없으면 응력, 응력도 없으면 가속도다. 방향의 쏠림은 나쁜 방향 k 개와 전체 방향의 몫을 견주어 1.5 배가
넘을 때만 말한다. 방향은 케이스의 이름이 아니라 자세가 가리키는 실제 낙하 방향(`parser._angle_vec`)으로 말한다 — 옛 시나리오에는 이름의 모서리와 다른
쪽으로 떨어진 케이스가 있다(roll ±90° 의 E09 ~ E12)."""
from __future__ import annotations

import math
import re
import statistics

from app.reports import analyze, parser

STRONG_METAL = 2500.0      # MPa — 구조용 금속의 강도는 이보다 작다
GAUGE_G = 200_000.0        # G — 충격 시험의 가속도계가 재는 범위를 넘는다
SPARSE_DEG = 15.0
OFF_NAME_DEG = 20.0        # 이름이 가리키는 방향과 이만큼 넘게 다르면 이름을 믿지 않는다
# 땅에 닿는 면 → `_angle_vec` 축의 법선. 앞의 것부터 부른다(뒷면 · 오른쪽 · 위쪽 꼭짓점)
FACES = {"뒷면": (0, 0, -1), "앞면": (0, 0, 1), "오른쪽": (1, 0, 0), "왼쪽": (-1, 0, 0), "위쪽": (0, 1, 0), "아래쪽": (0, -1, 0)}
AXES = (("앞면", "뒷면"), ("위쪽", "아래쪽"), ("왼쪽", "오른쪽"))
# 그 면이 덱에서는 어느 축인가 — 생성기의 이름은 보는 사람 기준이라 x · y 가 덱과 반대다(F3_Right 는 덱의 -X, F5_Top 은 -Y 로 떨어진다 — sphere 리포트의
# chartDir 와 같은 규약). 낱말만 보고 덱의 엉뚱한 쪽을 고치지 않게 늘 함께 적는다
DECK = {"오른쪽": "-X", "왼쪽": "+X", "위쪽": "-Y", "아래쪽": "+Y", "뒷면": "-Z", "앞면": "+Z"}
WORDS = {"Back": "뒷면", "Front": "앞면", "Right": "오른쪽", "Left": "왼쪽", "Top": "위쪽", "Bottom": "아래쪽"}
SHAPE = {"face": "", "edge": " 모서리", "corner": " 꼭짓점"}
UNIT = {"SI": "Pa", "si": "Pa", "kg-mm-ms": "GPa"}      # 그 밖(ton-mm-s · g-mm-ms …)은 MPa
TO_MPA = {"Pa": 1e-6, "MPa": 1.0, "GPa": 1e3}
MS = {"g-mm-ms", "kg-mm-ms", "ton-mm-ms"}                # 시각이 ms 인 단위계(생성기의 표와 같다) — 그 밖은 초
YIELDED = "항복을 넘은 파트"
RANK = {"CRITICAL": 0, "WARNING": 1, "INFO": 2}
FINDINGS = (      # (제목의 꼴, 묶음 이름, 할 일)
    (re.compile(r"stress exceeds yield"), YIELDED, "두께 · 재질을 바꾸거나 그 방향의 접촉을 살피십시오."),
    (re.compile(r"low safety factor"), "안전율이 낮은 파트", "보강하거나 설계를 바꿀 수 있는지 보십시오."),
    (re.compile(r"\(불완전\)"), "안전율을 다 재지 못한 파트", "빠진 기준을 내도록 다시 풀면 완전한 판정이 나옵니다."),
    (re.compile(r"peak [\d.]+ MG|peak_g "), "충격 가속도가 큰 파트", "부품의 내충격 사양(G)과 견주십시오."),
)
PART = re.compile(r"^(?:Part (\d+) \((.*)\)|(.+?)): ")
FACTOR = re.compile(r"(?:안전율|Safety Factor =)\s*([\d.]+)")


def num(v: float) -> str:
    """유효 숫자 셋 — 100 이 넘으면 자리 쉼표."""
    if abs(v) >= 99.95:
        return f"{v:,.0f}"
    return f"{v:.3g}" if v else "0"


def times(r: float) -> str:
    return f"{r:.0f}배" if r >= 9.95 else f"{r:.1f}배"


def josa(word: str, closed: str, opened: str) -> str:
    """받침이 있으면 closed, 없으면 opened — 우리가 고른 한글 낱말에만 쓴다."""
    return word + (closed if (ord(word[-1]) - 0xAC00) % 28 else opened)


def _clean(name) -> str:
    return re.sub(r"\s*\\+\s*", " · ", str(name or "")).strip()


def _dot(a, b) -> float:
    return sum(x * y for x, y in zip(a, b))


def direction(identity: dict, kind: str) -> dict | None:
    """케이스의 방향 · 위치 — {name(생성기의 이름), text(실제로 떨어진 쪽), side(가장 가까운 면), sides(60° 안의 면 — 모서리는 둘, 꼭짓점은 셋),
    deck(덱의 축 — 「-X-Z」. 위치에는 없다), off(이름과 다른 쪽인가)}."""
    if kind == "impact":
        pos = identity.get("pos_id") or identity.get("face")
        return {"name": str(pos), "text": str(pos), "side": identity.get("face"), "sides": {identity.get("face")}, "off": False} if pos else None
    a = identity.get("angle") or {}
    if kind != "sphere" or a.get("roll") is None and a.get("pitch") is None:
        return None
    v = parser._angle_vec(a)
    key, err = parser._nearest_base(v)
    faces = [n for n, f in FACES.items() if _dot(key, f) > 0]
    text = " · ".join(faces) + SHAPE[parser._base_category(key)] + (" 근처" if err > 10 else "")
    named = [FACES[WORDS[w]] for w in str(a.get("name") or "").split("_") if w in WORDS]
    aim = [sum(c) for c in zip(*named)] if named else None
    size = math.sqrt(_dot(aim, aim)) if aim else 0
    return {"name": str(a.get("name") or "") or text, "text": text, "side": max(FACES, key=lambda n: _dot(v, FACES[n])), "sides": {n for n, f in FACES.items() if _dot(v, f) >= 0.5 - 1e-9},
            "deck": "".join(axis for n, axis in DECK.items() if n in faces),
            "off": bool(size) and _dot(v, aim) / size < math.cos(math.radians(OFF_NAME_DEG))}


def _where(d: dict) -> str:
    """「E01_Back_Right(뒷면 · 오른쪽 모서리, 덱 -X-Z)」. 위치에는 덱의 축이 없다."""
    said = [] if d["name"] == d["text"] else [("실제로는 " if d["off"] else "") + d["text"]]
    said += [f"덱 {d['deck']}"] if d.get("deck") else []
    return d["name"] + (f"({', '.join(said)})" if said else "")


def where_text(identity: dict | None, kind: str) -> str | None:
    """케이스가 어디인가 한 마디 — 「E01_Back_Right(뒷면 · 오른쪽 모서리, 덱 -X-Z)」. 방향 · 위치가 없으면 None."""
    d = direction(identity or {}, kind)
    return _where(d) if d else None


def _rank(cases: list, key: str, lower: bool = False) -> list[tuple[int, float, str]]:
    """파트마다 가장 나쁜 값과 그 케이스 — 나쁜 차례로."""
    got: dict[int, tuple[float, str]] = {}
    for c in cases:
        case, _, pm = analyze._view(c)
        for pid, m in pm.items():
            v = (m or {}).get(key) if isinstance(m, dict) else None
            if not isinstance(v, (int, float)) or isinstance(v, bool) or not str(pid).lstrip("-").isdigit():
                continue
            old = got.get(int(pid))
            if old is None or (v < old[0] if lower else v > old[0]):
                got[int(pid)] = (float(v), case)
    return sorted(((p, v, c) for p, (v, c) in got.items()), key=lambda r: (r[1] if lower else -r[1], r[0]))


def group_findings(findings: list | None) -> list[dict]:
    """생성기의 소견 — 파트만 다른 같은 말은 한 줄로 묶는다. {severity, title, count, parts[{part_id, name, text}], detail, recommendation}."""
    groups: dict[str, dict] = {}
    for f in findings or []:
        if not isinstance(f, dict):
            continue
        title, sev = str(f.get("title") or ""), str(f.get("severity") or "INFO").upper()
        part = PART.match(title)
        kind = next(((name, act) for pat, name, act in FINDINGS if part and pat.search(title)), None)
        key = kind[0] if kind else f"{title}\0{f.get('detail')}"
        g = groups.setdefault(key, {"severity": sev, "title": kind[0] if kind else title, "count": 0, "critical": 0, "parts": [],
                                    "detail": None if kind else f.get("detail") or None, "recommendation": kind[1] if kind else f.get("recommendation") or None})
        g["count"] += 1
        g["critical"] += sev == "CRITICAL"
        if RANK.get(sev, 2) < RANK.get(g["severity"], 2):
            g["severity"] = sev
        if kind:
            sf = FACTOR.search(f"{title} {f.get('detail') or ''}")
            g["parts"].append({"part_id": int(part[1]) if part[1] else None, "name": _clean(part[2] or part[3]), "severity": sev, "text": title[part.end():],
                               "detail": f.get("detail") or None, "safety_factor": float(sf[1].rstrip(".")) if sf else None})
    return sorted(groups.values(), key=lambda g: (RANK.get(g["severity"], 2), -g["count"]))


def unit_system(summary: dict | None, sim_params: dict | None) -> str:
    """생성기가 적은 단위계의 이름 — 적혀 있지 않으면 빈 글."""
    us = (summary or {}).get("unit_system")
    return (us.get("id") if isinstance(us, dict) else None) or (sim_params or {}).get("unit_system") or ""


def unit_known(summary: dict | None, sim_params: dict | None) -> bool:
    """단위계를 덱에서 읽었나 — 생성기는 못 찾으면 기본 이름을 적고 `detected: false` 를 단다."""
    us = (summary or {}).get("unit_system")
    return bool(unit_system(summary, sim_params)) and not (isinstance(us, dict) and us.get("detected") is False)


def stress_unit(summary: dict | None, sim_params: dict | None) -> str:
    """리포트의 응력 단위 — 단위계가 적혀 있지 않으면 MPa(ton · mm · s)로 본다."""
    return UNIT.get(unit_system(summary, sim_params), "MPa")


def to_common(summary: dict | None, sim_params: dict | None) -> dict[str, float]:
    """리포트의 값을 MPa · mm · 초로 옮기는 배수 — 단위계가 다른 리포트를 한 표에 놓을 때 곱한다. 응력이 Pa 인 단위계(SI)만 길이가 m 다."""
    u = stress_unit(summary, sim_params)
    return {"MPa": TO_MPA[u], "mm": 1e3 if u == "Pa" else 1.0, "s": 1e-3 if unit_system(summary, sim_params) in MS else 1.0}


def worst_mpa(report) -> float | None:
    """리포트 행의 최악 응력(MPa) — 단위계가 다른 리포트를 함께 셀 때 쓴다."""
    v, k = report.worst_stress, TO_MPA[stress_unit(report.summary, report.sim_params)]
    return v if v is None or k == 1.0 else float(f"{v * k:.9g}")


def headline(kind: str, parts: list | None, cases: list, *, summary: dict | None = None, sim_params: dict | None = None, findings: list | None = None,
             previous: dict | None = None) -> dict:
    """{measured, headline, points[], caveats[], metric, unit, parts[], sides[], findings[]}. previous — {id, label, n_cases, unit_system, peak_stress, peak_g}
    (같은 세션 · 같은 종류 · 같은 높이의 앞 리포트)."""
    summary, sim_params = summary or {}, sim_params or {}
    names = {p: _clean(n) or f"파트 {p}" for p, n in analyze._name_map(parts).items()}
    name = lambda p: names.get(p, f"파트 {p}")
    where = {analyze._view(c)[0]: direction(analyze._view(c)[1], kind) for c in cases}
    us = summary.get("unit_system") if isinstance(summary.get("unit_system"), dict) else {}
    uid = unit_system(summary, sim_params)
    stress, accel, margin = _rank(cases, "peak_stress"), _rank(cases, "peak_g"), _rank(cases, "safety_factor", lower=True)
    stress = [r for r in stress if r[1] > 0]
    grouped = group_findings(findings)
    ranked, key, unit = (stress, "peak_stress", stress_unit(summary, sim_params)) if stress else (accel, "peak_g", "G")
    if not ranked:
        return {"measured": False, "headline": "파트마다의 최댓값이 없는 리포트입니다.", "points": [], "caveats": [], "metric": None, "unit": None, "parts": [], "sides": [], "findings": grouped}
    what, place = ("응력" if stress else "가속도"), ("위치" if kind == "impact" else "방향")
    (p1, v1, c1), second = ranked[0], ranked[1] if len(ranked) > 1 else None
    gap = v1 / second[1] if second and second[1] > 0 else None
    at = where.get(c1)
    # 안전율은 파트 값에 있거나(단일 해석) 소견의 글에만 있다(전각도 · 부분 충격)
    broken = [(name(p), v, where.get(c)) for p, v, c in margin if v < 1] or sorted(
        ((x["name"], x["safety_factor"], None) for g in grouped if g["title"] == YIELDED for x in g["parts"] if x["safety_factor"] is not None), key=lambda r: r[1])

    if broken:
        worst, sf, w = broken[0]
        lead = f"항복을 넘은 파트가 {len(broken)}개입니다 — 가장 나쁜 파트는 {worst}(안전율 {sf:.2f}{', ' + _where(w) if w else ''})입니다."
    elif gap and gap >= 2:
        lead = f"{name(p1)} 한 파트에 {josa(what, '이', '가')} 몰립니다 — {num(v1)} {unit}, 둘째 파트({name(second[0])} {num(second[1])} {unit})의 {times(gap)}입니다."
    else:
        lead = f"{josa(what, '이', '가')} 가장 큰 파트는 {name(p1)}({num(v1)} {unit})입니다." + (f" 그다음은 {name(second[0])}({num(second[1])} {unit})입니다." if second else "")

    points: list[dict] = []
    say = lambda k, t: points.append({"key": k, "text": t})
    if broken:
        say("top", f"{josa(what, '이', '가')} 가장 큰 파트는 {name(p1)}({num(v1)} {unit}{f', 둘째 파트의 {times(gap)}' if gap and gap >= 2 else ''})입니다.")
    mine = [(float(m[key]), where.get(case)) for case, _, pm in map(analyze._view, cases)
            if isinstance(m := pm.get(str(p1)), dict) and isinstance(m.get(key), (int, float)) and not isinstance(m.get(key), bool)]
    if at:
        text = f"가장 나쁜 {josa(place, '은', '는')} {_where(at)}입니다."
        mid = statistics.median(v for v, _ in mine)
        if len(mine) >= 5 and mid > 0:
            r = v1 / mid
            text += f" 이 파트의 {place} {len(mine)}개 가운뎃값({num(mid)} {unit})의 " + (
                f"{times(r)}라 {josa(place, '을', '를')} 크게 탑니다." if r >= 2 else f"{times(r)}라 어느 {josa(place, '이든', '든')} 비슷합니다." if r < 1.3 else f"{times(r)}입니다.")
        say("where", text)
    sides, crowd = _sides_table(mine, kind)
    if crowd:
        say("crowd", f"{josa(what, '이', '가')} 큰 {place} {crowd['top']}개 가운데 {_crowd(crowd, sides)}으로 떨어질 때입니다 — 전체 {place}에서 이쪽은 {crowd['share']:.0%}입니다.")
    old = (previous or {}).get(key)
    if old and (not stress or UNIT.get(previous.get("unit_system") or "", "MPa") == unit):
        r, n = v1 / old, previous.get("n_cases")
        say("previous", f"같은 세션의 앞 리포트 「{previous['label']}」{f'({place} {n}개)' if n and n != len(cases) else ''}는 최댓값이 {num(old)} {unit}입니다 — "
                        + ("거의 같습니다." if 0.9 < r < 1.1 else f"이번이 {times(r)}입니다." if r >= 1.1 else f"이번이 {1 - r:.0%} 작습니다."))

    caveats: list[str] = []
    failed, spacing, cover = summary.get("failed_runs"), summary.get("angular_spacing_deg"), summary.get("sphere_coverage")
    if failed:
        caveats.append(f"방향 {failed}개가 실패했거나 빠졌습니다 — 남은 {len(cases)}개로 센 값입니다.")
    if kind == "sphere" and len(cases) > 1 and isinstance(cover, (int, float)) and cover < 0.9:
        caveats.append(f"방향이 구면의 {cover:.0%}만 덮습니다 — 그 밖의 방향은 보지 않았습니다.")
    elif kind == "sphere" and len(cases) > 1 and isinstance(spacing, (int, float)) and spacing >= SPARSE_DEG:
        caveats.append(f"방향 사이가 약 {spacing:.0f}°입니다 — 그 사이에 있는 더 나쁜 방향은 놓칠 수 있습니다.")
    elif kind == "sphere" and len(cases) == 1:
        caveats.append("방향이 하나뿐인 리포트라 다른 방향이 더 나쁜지는 알 수 없습니다.")
    off = sum(1 for d in where.values() if d and d["off"])
    if off:
        caveats.append(f"이름이 가리키는 쪽과 실제로 떨어진 쪽이 {OFF_NAME_DEG:.0f}° 넘게 다른 케이스가 {off}개입니다 — 이름이 아니라 실제 방향으로 셌습니다.")
    if stress and unit == "MPa" and v1 > STRONG_METAL:
        caveats.append(f"응력 최댓값({num(v1)} MPa)이 구조용 금속의 강도보다 큽니다. 소성이 없는 재질이거나 접촉 한 점에 몰린 값일 수 있으니, 크기보다 차례로 보십시오.")
    if accel and accel[0][1] > GAUGE_G:
        caveats.append(f"가속도 최댓값 {num(accel[0][1])} G({name(accel[0][0])})는 충격 시험의 가속도계가 재는 범위를 넘습니다. 걸러지지 않은 값인지 확인하고, 크기보다 차례로 보십시오.")
    if stress and not margin and not any(x["safety_factor"] is not None for g in grouped for x in g["parts"]):
        caveats.append("항복 응력이 없는 리포트라 안전율은 재지 못했습니다.")
    if not unit_known(summary, sim_params):
        caveats.append("덱의 단위계가 적혀 있지 않은 리포트입니다 — 단위는 ton · mm · s로 보고 적었습니다.")

    g, sf = {p: v for p, v, _ in accel}, {p: v for p, v, _ in margin}
    rows = [{"part_id": p, "name": name(p), "value": v, "g": g.get(p), "safety_factor": sf.get(p), "case_key": c, "where": _where(where[c]) if where.get(c) else None} for p, v, c in ranked[:8]]
    return {"measured": True, "headline": lead, "points": points, "caveats": caveats, "metric": key, "unit": unit, "parts": rows, "sides": sides, "findings": grouped}


def _crowd(crowd: dict, sides: list[dict]) -> str:
    """쏠린 면 — 「7개는 위쪽(덱 -Y)」."""
    deck = {r["side"]: r["deck"] for r in sides}
    return ", ".join(f"{n}개는 {s}" + (f"(덱 {deck[s]})" if deck.get(s) else "") for s, n in crowd["sides"])


def _sides_table(rows: list[tuple[float, dict | None]], kind: str) -> tuple[list[dict], dict | None]:
    """면마다의 최댓값과 나쁜 방향이 쏠린 면 — 방향이 열둘은 있어야 쏠림을 말한다. 모서리 · 꼭짓점은 닿는 면마다 센다."""
    rows = sorted(((v, d) for v, d in rows if d and d["side"]), key=lambda r: -r[0])
    if len(rows) < 2:
        return [], None
    k = min(10, max(5, round(len(rows) / 10)))
    top = rows[:k]
    order = list(FACES) if kind == "sphere" else sorted({d["side"] for _, d in rows})
    table = []
    for s in order:
        mine = [(v, d) for v, d in rows if s in d["sides"]]
        if mine:
            table.append({"side": s, "deck": DECK.get(s), "n": len(mine), "value": mine[0][0], "where": _where(mine[0][1]), "in_top": sum(s in d["sides"] for _, d in top)})
    table.sort(key=lambda r: -r["value"])
    if kind != "sphere" or len(rows) < 12:
        return table, None
    share = lambda group: sum(bool(d["sides"] & set(group)) for _, d in rows) / len(rows)
    for r in sorted(table, key=lambda r: -r["in_top"]):
        if r["in_top"] >= 0.6 * k and r["in_top"] / k >= 1.8 * share([r["side"]]):
            return table, {"top": k, "sides": [(r["side"], r["in_top"])], "share": share([r["side"]])}
    for axis in AXES:
        hit = sum(bool(d["sides"] & set(axis)) for _, d in top)
        if hit >= 0.8 * k and hit / k >= 1.5 * share(axis):
            return table, {"top": k, "sides": sorted(((s, sum(s in d["sides"] for _, d in top)) for s in axis if any(s in d["sides"] for _, d in top)), key=lambda r: -r[1]), "share": share(axis)}
    return table, None
