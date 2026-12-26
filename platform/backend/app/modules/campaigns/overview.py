# 캠페인 하나의 결론 — 기준을 넘은 것이 있는지 · 어느 파트가 어느 방향에서 나쁜지 · 무엇이 빠졌고 다음에 할 일이 무엇인지를 문장으로(DB 를 모르는 셈)
"""셈에 넣은 런만 본다(각도 표 · 여유 표와 같은 규칙 — `analysis.analysis_runs`). 기준은 여유 표와 같은 경계로 가른다 — 같거나 크면 넘은 것이다.

기준을 넘은 것은 런이 더 와도 바뀌지 않는 사실이고 「지킨다」 는 지금까지 센 런의 말이다. 그래서 뺀 런이나 오지 않은 런이 있으면 뒤의 말에만 그 단서를 단다.
방향은 리포트 화면과 같은 낱말(`headline.direction`)로 적고, 덱의 축은 각도 표의 라벨(캠페인의 두께 축까지 넣은 것)을 옆에 단다. 콘솔의 캠페인 개요와 MCP campaign_overview 가
같은 글을 쓴다."""
from __future__ import annotations

import statistics
from collections import Counter

from app.modules.campaigns import angles as G
from app.reports.headline import FACES, _clean, _crowd, _sides_table, _where, direction, josa, num, times
from app.reports.parser import _angle_lonlat

SHOW = 8
NEXT = 3
WARN = {"energy_ratio": "에너지비", "hourglass": "아워글래스 비", "added_mass": "추가 질량", "ke0_mismatch": "처음 운동 에너지", "contact_energy": "접촉 에너지"}
# 셈에서 뺀 까닭 → (어떤 런인가, 할 일, 할 일이 있는 탭)
LEFT_OUT = {
    "provenance_missing": ("출처가 적혀 있지 않은 런", "런 목록의 provenance 칸(래퍼 · 처방 · 설정 sha 가운데 하나 이상)을 채워 다시 올리면 셈에 들어갑니다.", "intake"),
    "health_missing": ("건강 수치가 없는 런", "런 목록의 health 칸(정상 종료 · 에너지비)을 채워 다시 올리면 셈에 들어갑니다.", "intake"),
    "termination_unknown": ("정상 종료인지 적혀 있지 않은 런", "런 목록의 health.normal_termination 칸을 채워 다시 올리면 셈에 들어갑니다.", "intake"),
    "abnormal_termination": ("끝까지 풀리지 않은 런", "까닭을 고쳐 다시 풀고 그 리포트를 반입하십시오.", "health"),
    "nan": ("계산이 발산한 런", "까닭을 고쳐 다시 풀고 그 리포트를 반입하십시오.", "health"),
    "json_incomplete": ("결과 파일을 덜 쓴 런", "후처리를 다시 돌려 그 리포트를 반입하십시오.", "health"),
    "ke0_zero": ("처음 운동 에너지가 0인 런", "초기 속도가 걸렸는지 보고 다시 푸십시오.", "health"),
    "ke_jump": ("처음 운동 에너지가 ½mv²와 어긋난 런", "초기 속도와 질량이 맞는지 보십시오. 분석 탭에서 넣어 볼 수도 있습니다.", "health"),
    "superseded": ("새 런으로 대체된 런", None, None),
}


def _amount(v: float, unit: str) -> str:
    return f"{num(v)} {unit}".strip()


def _share(ratio: float) -> str:
    """기준의 몇 % — 100% 로 뭉개지는 값은 넘었는지 보일 때까지 자리를 늘린다(99.6% · 100.4%)."""
    if ratio >= 2:
        return times(ratio)
    return next((t for n in range(4) if (t := f"{ratio:.{n}%}") != f"{1:.{n}%}"), "100%")


def _place(run: dict, row: dict) -> tuple[dict | None, dict | None]:
    """그 행의 방향 · 위치(`headline.direction` 의 꼴)와 자세 — 자세의 pitch · roll 은 각도 표가 쓴 값(런 목록이 주면 그것)이다."""
    report = run["report"]
    identity = next((c["identity"] for c in report["cases"] if c["case_key"] == row["case_key"]), None) or {}
    if report.get("kind") == "impact":
        return direction(identity, "impact"), None
    if row["pitch"] is None or row["roll"] is None:
        return None, None
    angle = {**(identity.get("angle") or {}), "pitch": row["pitch"], "roll": row["roll"]}
    d = direction({"angle": angle}, "sphere")
    return d and {**d, "deck": row["label"]}, angle


def _side_axis(side: str, thickness_axis: str | None) -> str | None:
    """떨어진 쪽(낱말)의 덱 축 — 낱말은 보는 사람 기준이라 x · y 를 뒤집고, 캠페인의 두께 축으로 덱 틀에 옮긴다."""
    if side not in FACES:
        return None
    x, y, z = FACES[side]
    return G.label_of(G.to_deck((-x, -y, z), thickness_axis or "Z"))[0]


def reader(criteria: list[dict]) -> G.ColumnReader:
    """결론이 읽는 열 — 줄을 세우는 두 지표와 기준마다의 축."""
    return G.ColumnReader(dict.fromkeys(["peak_stress", "peak_g", *(c["metric_axis"] for c in criteria)]))


def _checks(criteria: list[dict], groups: list[dict], rows: list[dict], name) -> list[dict]:
    """기준마다 가장 큰 값 · 기준의 몇 배 · 넘은 방향 수 — 많이 찬 차례로. 재지 못한 기준은 까닭과 함께 뒤에."""
    out = []
    for b in criteria:
        axis, limit = b["metric_axis"], float(b["criterion_value"])
        base = {"axis": axis, "axis_label": G.AXIS_LABEL[axis], "unit": G.MARGIN_AXES[axis][2], "criterion": limit, "failure_mode": b.get("failure_mode"),
                "scope": None, "part_id": b["part_id"], "part": None, "value": None, "ratio": None, "n": 0, "over": 0, "row": None, "why": None}
        group = None if b["part_id"] is not None else G.resolve_group(b["group_key"], groups)
        if b["part_id"] is None and group is None:
            out.append({**base, "target": f"무리 {b['group_key']}", "why": "그 이름의 부품 무리가 이 캠페인에 없습니다"})
            continue
        ids = [b["part_id"]] if group is None else group["part_ids"]
        base["scope"] = "모든 파트" if ids is None else None
        hits = [(*got, row) for row in rows if (got := row["_pm"].peak(ids, axis))]
        who = None if group is None or group["part_ids"] is None else f"무리 {group.get('label') or group['group_key']}"
        if not hits:
            out.append({**base, "target": who or (name(b["part_id"]) if group is None else "모든 파트"), "why": "셈에 넣은 리포트에 그 값이 없습니다"})
            continue
        value, pid, row = max(hits, key=lambda h: h[0])
        part = name(pid, row)
        out.append({**base, "target": f"{who}({part})" if who else part, "part_id": int(pid) if pid.lstrip("-").isdigit() else pid, "part": part, "value": value, "ratio": value / limit,
                    "n": len(hits), "over": sum(h[0] >= limit for h in hits), "row": row})
    return sorted(out, key=lambda c: (c["ratio"] is None, -(c["ratio"] or 0)))


def _verdict(checks: list[dict], blind: int, partial: str) -> str:
    """기준을 견준 첫 문장 — 넘은 것이 있으면 그것, 없으면 가장 빠듯한 것. blind — 재지 못한 기준의 수."""
    over, c = [x for x in checks if x["ratio"] >= 1], checks[0]
    whole = f"{'잰 ' if blind else ''}기준 {len(checks)}개"
    what, value, limit = josa(c["axis_label"].split("(")[0], "이", "가"), _amount(c["value"], c["unit"]), _amount(c["criterion"], c["unit"])
    if over:
        lead = "기준을 넘었습니다" if len(checks) == 1 else f"{whole}를 모두 넘었습니다" if len(over) == len(checks) else f"{whole} 가운데 {len(over)}개를 넘었습니다"
        return f"{lead} — {c['target']}의 {what} {value}, 기준({limit})의 {_share(c['ratio'])}입니다."
    lead = f"{partial}기준을 지킵니다" if len(checks) == 1 else f"{partial}{whole}를 모두 지킵니다"
    return f"{lead} — {'' if len(checks) == 1 else '가장 빠듯한 '}{c['target']}의 {what} {value}, 기준({limit})의 {_share(c['ratio'])}입니다."


def conclude(counts: dict, header: dict, runs: list[dict], rows: list[dict], criteria: list[dict], groups: list[dict], thickness_axis: str | None = None) -> dict:
    """{measured, headline, points[], caveats[], metric, unit, parts[], subject, sides[], checks[], left_out[], next[], map}. subject 는 결론이 말하는 파트와 지표다 — sides · map 의 값이 그것이다.

    counts — `services.run_counts`, header · runs — `analysis.analysis_runs(…, read=reader(criteria))`, rows — `angles.angle_rows(…, keep_pm=True)`."""
    by_key = {r["run_key"]: r for r in runs}
    seen: dict[str, str] = {}
    for r in runs:
        for pid, n in (r["report"].get("names") or {}).items():
            seen.setdefault(str(pid), n)
    name = lambda pid, row=None: _clean((by_key[row["run_key"]]["report"].get("names") or {}).get(str(pid)) if row else seen.get(str(pid))) or f"파트 {pid}"
    pose: dict[int, dict | None] = {}
    at: dict[int, dict | None] = {}
    for row in rows:
        at[id(row)], pose[id(row)] = _place(by_key[row["run_key"]], row)
    where = lambda row: _where(at[id(row)]) if at[id(row)] else f"런 {row['run_key']}"
    spot = lambda row: {"where": where(row), "label": row["label"], "run_key": row["run_key"], "case_key": row["case_key"], "report_id": row["report_id"]}
    impact = bool(runs) and all(r["report"].get("kind") == "impact" for r in runs)
    place = "위치" if impact else "방향"

    # 새 런이 대신한 런은 기다리지도 다시 반입하지도 않는다
    counts = {**counts, **{k: counts[k] - n for k, n in header["superseded_without_report"].items()}}
    left = [{"reason": k, "runs": n, "text": f"{LEFT_OUT[k][0]} {n}개", "fix": LEFT_OUT[k][1], "tab": LEFT_OUT[k][2]}
            for k, n in sorted({**header["excluded_with_report"], "ke_jump": header["excluded_ke_jump"]}.items(), key=lambda kv: -kv[1]) if n and k in LEFT_OUT]
    # 각도 표는 케이스가 여럿인 리포트에서 각도 없는 케이스를 세지 않는다(부분충격의 위치 따위) — 몇 개가 빠졌는지 말한다
    used = Counter(r["run_key"] for r in rows)
    unplaced = [(len(r["report"]["cases"]) - used[r["run_key"]], r) for r in runs]
    unplaced = {"cases": sum(n for n, _ in unplaced), "reports": sum(n > 0 for n, _ in unplaced), "impact": any(n and r["report"].get("kind") == "impact" for n, r in unplaced)}
    empty = sum(not r["report"]["cases"] for r in runs)
    out = {"measured": False, "points": [], "caveats": [], "metric": None, "unit": None, "parts": [], "subject": None, "sides": [], "checks": [], "map": None, "left_out": left,
           "counted": {"listed": counts["listed"], "with_report": counts["with_report"], "included": header["included"]}}
    if not counts["listed"]:
        return {**out, "headline": "아직 런 목록이 없습니다.", "next": _next(counts, header, left, [], False)}
    if not rows:
        lead = (f"런 {counts['listed']}개를 기다리고 있습니다 — 들어온 리포트가 아직 없습니다." if not counts["with_report"]
                else f"리포트 {counts['with_report']}개를 받았지만 셈에 넣을 수 있는 런이 없습니다." if not header["included"]
                else f"셈에 넣은 런 {header['included']}개의 리포트에 케이스가 없습니다." if empty == len(runs)
                else f"셈에 넣은 런 {header['included']}개의 리포트에 낙하 방향이 없습니다" + (" — 위치마다의 값은 분석 탭의 자리 표에 있습니다." if unplaced["impact"] else "."))
        return {**out, "headline": lead, "points": [{"key": "left_out", "text": f"{x['text']}를 뺐습니다."} for x in left], "next": _next(counts, header, left, [], bool(criteria), unplaced["impact"])}

    table = [row["_pm"] for row in rows]
    stress, accel = [r for r in G.rank_columns(table, "peak_stress") if r[1] > 0], G.rank_columns(table, "peak_g")
    ranked, key, unit = (stress, "peak_stress", "MPa") if stress else (accel, "peak_g", "G")
    what = "응력" if stress else "가속도"
    checks = _checks(criteria, groups, rows, name)
    known = [c for c in checks if c["ratio"] is not None]
    if not ranked and not known:
        return {**out, "headline": f"셈에 넣은 런 {header['included']}개의 리포트에 파트마다의 최댓값이 없습니다.", "next": _next(counts, header, left, checks, bool(criteria), unplaced["impact"])}

    points: list[dict] = []
    say = lambda k, t: points.append({"key": k, "text": t})
    top = None
    if ranked:
        pid, value, i = ranked[0]
        row = rows[i]
        top = {"part_id": pid, "name": name(pid, row), "value": value, "row": row}
        second = ranked[1] if len(ranked) > 1 else None
        gap = value / second[1] if second and second[1] > 0 else None
        other = f"{name(second[0], rows[second[2]])}({_amount(second[1], unit)})" if second else None
        worst = f"{josa(what, '이', '가')} 가장 큰 파트는 {top['name']}({_amount(value, unit)})입니다."
        beside = f" 둘째 파트 {other}의 {times(gap)}입니다." if gap and gap >= 2 else f" 그다음은 {other}입니다." if other else ""
    partial = f"지금까지 센 런 {len(used)}개는 " if counts["pending"] or counts["rejected"] or unplaced["cases"] or empty or any(x["fix"] for x in left) else ""
    if known:
        lead, focus = _verdict(known, len(checks) - len(known), partial), known[0]
        if focus["over"] and focus["n"] > 1:
            say("over", f"케이스 {focus['n']}개 가운데 {focus['over']}개({focus['over'] / focus['n']:.0%})에서 이 기준을 넘습니다.")
        rest = list({(c["part_id"], c["axis"]): c for c in reversed(known) if c["ratio"] >= 1}.values())[::-1]      # 같은 파트 · 같은 축의 기준이 둘이면 많이 찬 것 하나
        rest = [c for c in rest if (c["part_id"], c["axis"]) != (focus["part_id"], focus["axis"])]
        if rest:
            more = f" 외 {len(rest) - 3}개" if len(rest) > 3 else ""
            say("rest", "그 밖에 넘은 것은 " + " · ".join(f"{c['target']}의 {c['axis_label'].split('(')[0]}({_share(c['ratio'])})" for c in rest[:3]) + more + "입니다.")
        if top and not (focus["part_id"] == top["part_id"] and focus["axis"] == "von_mises"):
            say("top", worst + beside)
        subject = {"part_id": focus["part_id"], "name": focus["part"], "what": focus["axis_label"].split("(")[0], "metric": focus["axis"], "unit": focus["unit"], "row": focus["row"], "limit": focus["criterion"]}
        read = focus["axis"]
    else:
        lead = (partial and f"{partial}{josa(what, '이', '가')} {top['name']}에서 가장 큽니다({_amount(top['value'], unit)}).") or worst
        lead += beside
        subject = {"part_id": top["part_id"], "name": top["name"], "what": what, "metric": key, "unit": unit, "row": top["row"], "limit": None}
        read = key
    values = [(v, row) for row in rows if (v := row["_pm"].value(subject["part_id"], read)) is not None]

    if at[id(subject["row"])]:
        text = f"가장 나쁜 {josa(place, '은', '는')} {where(subject['row'])}입니다."
        peak, mid = max(v for v, _ in values), statistics.median(v for v, _ in values)
        if len(values) >= 5 and mid > 0:
            r = peak / mid
            text += f" 이 파트의 케이스 {len(values)}개 가운뎃값({_amount(mid, subject['unit'])})의 " + (
                f"{times(r)}라 {josa(place, '을', '를')} 크게 탑니다." if r >= 2 else f"{times(r)}라 어느 {josa(place, '이든', '든')} 비슷합니다." if r < 1.3 else f"{times(r)}입니다.")
        say("where", text)
    elif len(values) > 1:
        say("where", f"가장 나쁜 런은 {subject['row']['run_key']}입니다.")
    sides, crowd = _sides_table([(v, at[id(row)]) for v, row in values], "impact" if impact else "sphere")
    sides = [{**s, "deck": _side_axis(s["side"], thickness_axis)} for s in sides]
    if crowd:
        say("crowd", f"{josa(subject['what'], '이', '가')} 큰 케이스 {crowd['top']}개 가운데 {_crowd(crowd, sides)}으로 떨어질 때입니다 — 전체 케이스에서 이쪽은 {crowd['share']:.0%}입니다.")

    spots: dict[tuple, dict] = {}                 # 런이 여럿이면 같은 방향이 되풀이된다 — 방향마다 가장 나쁜 것 하나
    for v, row in sorted(((v, row) for v, row in values if pose[id(row)]), key=lambda x: -x[0]):
        lon, lat = _angle_lonlat(pose[id(row)])
        spots.setdefault((round(lon, 1), round(lat, 1)), {"key": f"{row['run_key']} {row['case_key']}", "name": where(row), "value": v, "lon": lon, "lat": lat})
    points_on_map = list(spots.values())
    parts = [{"part_id": p, "name": name(p, rows[i]), "value": v, **spot(rows[i])} for p, v, i in ranked[:SHOW]]
    return {**out, "measured": True, "headline": lead, "points": points, "caveats": _caveats(counts, header, runs, rows, checks, bool(stress), place, unplaced, empty, thickness_axis), "metric": key if ranked else None,
            "unit": unit if ranked else None, "parts": parts, "subject": {k: subject[k] for k in ("part_id", "name", "what", "metric", "unit", "limit")}, "sides": sides,
            "checks": [{**{k: v for k, v in c.items() if k != "row"}, **(spot(c["row"]) if c["row"] else {})} for c in checks],
            "map": {k: subject[k] for k in ("part_id", "name", "what", "metric", "unit", "limit")} | {"points": points_on_map} if not impact and len(points_on_map) >= 3 else None,
            "next": _next(counts, header, left, checks, bool(criteria))}


def _caveats(counts: dict, header: dict, runs: list[dict], rows: list[dict], checks: list[dict], stress: bool, place: str, unplaced: dict, empty: int, thickness_axis: str | None = None) -> list[str]:
    out = []
    if counts["pending"]:
        out.append(f"아직 리포트가 오지 않은 런이 {counts['pending']}개입니다 — 더 나쁜 {josa(place, '이', '가')} 나올 수 있습니다.")
    if unplaced["cases"]:
        out.append(f"낙하 방향이 없는 케이스 {unplaced['cases']}개(리포트 {unplaced['reports']}개)는 이 결론에 없습니다" + (" — 부분충격의 위치마다의 값은 분석 탭의 자리 표에 있습니다." if unplaced["impact"] else "."))
    if empty:
        out.append(f"케이스가 하나도 없는 리포트가 {empty}개입니다 — 이 결론에 없습니다.")
    failed = [n for r in runs if isinstance(n := r["report"].get("failed"), int) and n > 0]
    if failed:
        out.append(f"리포트 {len(failed)}개에서 {place} {sum(failed)}개가 실패했거나 빠졌습니다 — 남은 {josa(place, '으로', '로')} 센 값입니다.")
    warned = [r["validity"]["reasons"] for r in runs if r["validity"]["status"] == "warn"]
    if warned:
        why = {WARN.get(x, x): sum(x in w for w in warned) for w in warned for x in w}
        out.append(f"건강 판정이 「주의」인 런 {len(warned)}개도 셈에 들어 있습니다({', '.join(f'{k} {n}개' for k, n in sorted(why.items(), key=lambda kv: -kv[1]))}).")
    named = [g for g in header["generations"] if g["config_generation"]]
    if len(named) > 1:
        out.append(f"설정 세대가 {len(named)}가지 섞여 있습니다({', '.join('{config_generation} {runs}개'.format(**g) for g in named[:4])}) — 설정이 달라 생긴 차이일 수 있으니 분석 탭에서 세대별로 보십시오.")
    hit = {r["label"] for r in rows if r["label"]}
    if 0 < len(hit) < len(G.CANON):
        out.append(f"대표 방향 {len(G.CANON)}개 가운데 {len(hit)}개만 덮었습니다 — 나머지 {len(G.CANON) - len(hit)}개는 보지 않았습니다.")
    if hit and not thickness_axis:
        out.append("캠페인에 두께 축이 적혀 있지 않아 Z로 보고 방향의 덱 축을 적었습니다 — 두께가 X나 Y인 덱이면 캠페인 설명에서 두께 축을 고치십시오.")
    blind = [c for c in checks if c["ratio"] is None]
    if blind:
        out.append(f"재지 못한 기준이 {len(blind)}개입니다 — " + ", ".join(f"{c['target']}의 {c['axis_label'].split('(')[0]}({c['why']})" for c in blind[:3]) + ".")
    unknown = sum(not r["report"].get("unit_known") for r in runs)
    if stress and unknown:
        out.append(f"덱의 단위계가 적혀 있지 않은 리포트가 {unknown}개입니다 — 응력은 MPa로 보고 견주었습니다.")
    return out


def _next(counts: dict, header: dict, left: list[dict], checks: list[dict], has_criteria: bool, sites: bool | None = None) -> list[dict]:
    """다음에 할 일 — 급한 차례로 셋까지. {tab, view, text}. sites 는 잰 방향이 없을 때만 준다 — 부분충격의 위치가 있나."""
    if not counts["listed"]:
        return [{"tab": "intake", "view": None, "text": "무엇이 올 것인지 런 목록(매니페스트)부터 올리십시오."}]
    todo = []
    if counts["rejected"]:
        todo.append(("intake", None, f"반입이 거절된 런 {counts['rejected']}개의 까닭을 보고 다시 반입하십시오."))
    fixes: dict[tuple, list[dict]] = {}
    for x in left:
        if x["fix"]:
            fixes.setdefault((x["tab"], x["fix"]), []).append(x)
    todo += [(tab, None, " · ".join(x["text"] for x in xs) + " — " + fix) for (tab, fix), xs in fixes.items()]
    if counts["pending"]:
        todo.append(("intake", None, f"기다리는 런 {counts['pending']}개의 리포트를 반입하십시오."))
    if any((c["ratio"] or 0) >= 1 for c in checks):
        todo.append(("analysis", "margin", "여유 표에서 기준을 넘은 방향을 보고, 덱을 고쳐 다시 푼 뒤 비교 탭에서 견주십시오."))
    if sites:
        todo.append(("analysis", "sites", "부분충격의 위치마다의 값을 자리 표에서 보십시오."))
    if not has_criteria:
        todo.append(("settings", None, "기준값을 두십시오. 기준을 넘었는지와 남은 여유를 여기서 바로 말합니다."))
    if not todo:
        todo.append(("bundles", None, "보고서용 묶음을 지어 지금 숫자를 고정하십시오.") if sites is None else ("health", None, "리포트에 방향과 파트마다의 값이 들었는지 확인하십시오."))
    return [{"tab": t, "view": v, "text": x} for t, v, x in todo[:NEXT]]
