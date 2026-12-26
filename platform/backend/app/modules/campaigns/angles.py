# 캠페인 각도 행(방향 · 26 방향 라벨 · 무리 피크 · 충격 차수)과 그 위의 통계 · 여유 · 리비전 비교 · 설정 쌍 셈 — 순수 함수(DB 를 모른다)
"""캠페인 분석의 공용 바탕(요청서 DF-05 · 06 · 08 · 11 · 12 · 계획 docs/01-plan/features/df-campaign-analysis-1122.plan.md 3 · 4절).

각도 행 하나는 런(또는 전각도 리포트의 케이스) 하나다. 방향은 요청서 식 그대로 두께 틀에서 d = (sin p·cos r, −sin r, −cos p·cos r)이고(케이스에 yaw 가 있으면 두께축 둘레로 더 돌린다),
덱 틀로는 두께축에 따라 오른손 순환으로 옮긴다. 라벨 · 범주는 덱 틀에서 가장 가까운 26 방향이다.
"""
from __future__ import annotations

import itertools
import math
from array import array
from itertools import product

from app.modules.analysis.ndjson import FACTS, UNITS

# 요청서의 지표 이름 → 리포트 파트 지표
METRIC_ALIASES = {"MET-STRESS": "peak_stress", "MET-STRAIN": "peak_strain", "MET-ACCEL": "peak_g", "MET-DISP": "peak_disp"}
# 지표 → 단위(ReportArchive 내보내기 표 · ton-mm-s) — 표에 없는 주응력 · 변형률 이름은 같은 물리량으로
METRIC_UNITS: dict[str, str] = {k: UNITS.get(q, "") for k, q, _t in FACTS}
METRIC_UNITS.update({"peak_principal_stress": "MPa", "min_principal_stress": "MPa", "peak_plastic_strain": "",
                     "peak_principal_strain": "", "min_principal_strain": ""})
METRICS = tuple(METRIC_UNITS)
# 피크 시각 칸(초) — 없으면 시각 · 충격 차수가 null
TIME_KEYS = {"peak_stress": "time_of_peak_stress", "peak_g": "time_of_peak_g"}
AXES_THICK = ("X", "Y", "Z")

# 여유의 지표 축(DF-08) — (읽을 파트 지표 · 앞의 것부터, 배율, 단위, 절댓값)
MARGIN_AXES: dict[str, tuple[tuple[str, ...], float, str, bool]] = {
    "tension_principal_stress": (("peak_principal_stress", "peak_principal"), 1.0, "MPa", False),
    "von_mises": (("peak_stress",), 1.0, "MPa", False),
    "compressive_strain": (("min_principal_strain",), 1.0, "", True),
    "board_strain_ue": (("peak_principal_strain",), 1e6, "µε", False),
    "effective_plastic_strain": (("peak_plastic_strain", "peak_strain"), 1.0, "", False),
}
AXIS_LABEL = {"tension_principal_stress": "최대 주응력(인장)", "von_mises": "von Mises 응력", "compressive_strain": "압축 변형률",
              "board_strain_ue": "보드 변형률", "effective_plastic_strain": "유효 소성 변형률"}


def resolve_metric(name: str) -> str | None:
    """요청서 별칭 · 리포트 지표 이름 → 리포트 지표(모르면 None)."""
    m = METRIC_ALIASES.get(name, name)
    return m if m in METRIC_UNITS else None


def _num(v) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


# ── 방향 ─────────────────────────────────────────────────────────────────────

def frame_vec(pitch_deg: float, roll_deg: float, yaw_deg: float = 0.0) -> tuple[float, float, float]:
    """두께 틀의 방향 — d = (sin p·cos r, −sin r, −cos p·cos r). yaw 가 있으면 낙하 덱을 짓는 식(Rz(−yaw))대로 두께축 둘레로 돌린다."""
    p, r, y = math.radians(pitch_deg), math.radians(roll_deg), math.radians(yaw_deg)
    a, b = math.sin(p) * math.cos(r), -math.sin(r)
    return (a * math.cos(y) + b * math.sin(y), b * math.cos(y) - a * math.sin(y), -math.cos(p) * math.cos(r))


def to_deck(f: tuple[float, float, float], thickness_axis: str) -> tuple[float, float, float]:
    """두께 틀(셋째 성분이 두께) → 덱 틀. Z 는 그대로, X 는 (f₃, f₁, f₂), Y 는 (f₂, f₃, f₁) — 오른손 순환."""
    if thickness_axis == "X":
        return (f[2], f[0], f[1])
    if thickness_axis == "Y":
        return (f[1], f[2], f[0])
    return f


def lonlat(f: tuple[float, float, float]) -> tuple[float, float]:
    """두께 틀의 경도 · 위도(도) — 위도 = asin(f₃), 경도 = atan2(f₂, f₁)."""
    lat = math.degrees(math.asin(max(-1.0, min(1.0, f[2]))))
    lon = math.degrees(math.atan2(f[1], f[0])) if abs(f[0]) + abs(f[1]) > 1e-15 else 0.0
    return lon, lat


def _canon() -> list[tuple[str, str, tuple[float, float, float]]]:
    out = []
    for s in product((-1, 0, 1), repeat=3):
        k = sum(1 for c in s if c)
        if not k:
            continue
        name = "".join(("+" if c > 0 else "-") + ax for c, ax in zip(s, AXES_THICK) if c)
        n = math.sqrt(k)
        out.append((name, ("face", "edge", "corner")[k - 1], (s[0] / n, s[1] / n, s[2] / n)))
    return out


CANON = _canon()   # 26 방향 — 면(face) 6 · 모서리(edge) 12 · 꼭짓점(corner) 8 — 범주 이름은 전각도 리포트 생성기와 같다


def label_of(d: tuple[float, float, float]) -> tuple[str, str]:
    """덱 틀 방향 → 가장 가까운 26 방향의 (라벨, 범주)."""
    best = max(CANON, key=lambda c: c[2][0] * d[0] + c[2][1] * d[1] + c[2][2] * d[2])
    return best[0], best[1]


# ── 무리 ─────────────────────────────────────────────────────────────────────

ALL_GROUP = "all"


def all_parts_group() -> dict:
    """무리 「all」 — 모든 파트(part_ids None)."""
    return {"group_key": ALL_GROUP, "label": "모든 파트", "part_ids": None, "part_key": None}


def group_key(key: str | None) -> str:
    """무리 키의 바른 꼴 — 비었거나 all(대소문자 무관 — all · ALL · All)이면 「all」, 그 밖에는 앞뒤 빈칸만 뗀다. `resolve_group` 이 이
    꼴로 풀고, 무리 키로 값을 찾는 자리(설정 쌍의 피크 · 여유의 「기준 없는 무리」 셈)도 같은 꼴을 쓴다(사용자 결정 12-04 「대소문자 없이
    모든 파트」)."""
    k = (key or "").strip()
    return ALL_GROUP if not k or k.lower() == ALL_GROUP else k


def resolve_group(key: str | None, groups: list[dict]) -> dict | None:
    """무리 키 → 무리 — 기준값(여유 · 자동 판정) · 쌍 규칙 · 분석의 무리 고르기가 함께 쓰는 한 자리.

    비었거나 「all」(대소문자 무관 — all · ALL · All)이면 모든 파트(part_ids None)다 — 무리를 정한 캠페인에서도 그렇다(사용자 결정 12-04
    「all 은 모든 파트」 · 「대소문자 없이 모든 파트」). 「all」 은 무리 이름으로 쓸 수 없으므로(사용자 결정 12-04 — 무리 만들기 · 고치기가
    대소문자 없이 거절, `reserved_group_keys`) 정한 무리와 겹치지 않는다. 그 밖에 정한 무리에 없는 키는 None(모르는 무리).
    """
    k = group_key(key)
    if k == ALL_GROUP:
        return all_parts_group()
    for g in groups:
        if g.get("group_key") == k:
            return g
    return None


def reserved_group_keys(keys) -> list[str]:
    """무리 이름으로 쓸 수 없는 키 — 「all」(대소문자 무관). all 은 늘 모든 파트 하나의 뜻이다(사용자 결정 12-04)."""
    return sorted({k for k in keys if (k or "").strip().lower() == ALL_GROUP})


# ── 무리 피크 · 충격 ────────────────────────────────────────────────────────

def group_peak(parts_metrics: dict, part_ids, metric: str) -> dict:
    """무리의 파트 가운데 지표 최댓값(`min_` 지표는 최솟값)과 그 파트 · 시각(ms). 값이 없으면 value None."""
    want = None if part_ids is None else {str(p) for p in part_ids}
    best = None
    lowest = metric.startswith("min_")
    for pid, m in (parts_metrics or {}).items():
        if want is not None and str(pid) not in want or not isinstance(m, dict):
            continue
        v = _num(m.get(metric))
        if v is None:
            continue
        if best is None or (v < best[0] if lowest else v > best[0]):
            t = _num(m.get(TIME_KEYS.get(metric, ""))) if metric in TIME_KEYS else None
            best = (v, pid, None if t is None else t * 1000.0)
    if best is None:
        return {"value": None, "part_id": None, "t_peak_ms": None}
    pid = best[1]
    return {"value": best[0], "part_id": int(pid) if str(pid).lstrip("-").isdigit() else pid, "t_peak_ms": best[2]}


def impact_info(impacts: list | None, t_ms: float | None) -> dict:
    """충격 구간으로 충격 수 · 두 번째 충격 시작 · 피크가 난 충격의 차수와 KE 비. 구간이 없으면 모두 None."""
    if not impacts:
        return {"n_impacts": None, "second_impact_ms": None, "peak_impact": None, "ke_frac_at_impact": None}
    imps = sorted((i for i in impacts if isinstance(i, dict)), key=lambda i: (i.get("index") or 0))
    out = {"n_impacts": len(imps), "second_impact_ms": _num(imps[1].get("t_start_ms")) if len(imps) > 1 else None,
           "peak_impact": None, "ke_frac_at_impact": None}
    if t_ms is None:
        return out
    for k, i in enumerate(imps):
        a = _num(i.get("t_start_ms"))
        b = _num(i.get("t_end_ms"))
        if b is None and k + 1 < len(imps):
            b = _num(imps[k + 1].get("t_start_ms"))
        if a is not None and t_ms >= a and (b is None or t_ms <= b):
            out["peak_impact"] = i.get("index")
            out["ke_frac_at_impact"] = _num(i.get("ke_frac"))
            break
    return out


def angle_rows(runs: list[dict], groups: list[dict], metrics: list[str], thickness_axis: str, *, keep_pm: bool = False) -> list[dict]:
    """넣는 런 → 각도 행. 런의 리포트 케이스가 하나면 런이 한 각도, 여럿이고 각도가 있으면 케이스마다 한 각도.

    `runs` 항목 — `{run_key, doe, pitch, roll, impacts, health, extraction, report: {cases: [{case_key, identity, parts_metrics}]}}`.
    `groups` — `[{group_key, label, part_ids}]`(비면 `all` 하나). `keep_pm` 이면 행에 케이스의 파트 지표(`_pm`)를 남긴다(여유 · 비교가 쓴다).
    """
    gs = groups or [all_parts_group()]
    rows = []
    for r in runs:
        cases = (r.get("report") or {}).get("cases") or []
        multi = len(cases) > 1
        for cs in cases:
            ang = ((cs.get("identity") or {}).get("angle") or {}) if isinstance(cs.get("identity"), dict) else {}
            if multi and (ang.get("pitch") is None or ang.get("roll") is None):
                continue
            # 케이스의 pitch · roll 도 식의 p · r 이다 — 생성기의 `swap` 은 각도 범위로 짐작한 표지라 쓰지 않는다(parser._angle_vec 의 글)
            cp, cr = ang.get("pitch"), ang.get("roll")
            pitch = _num(cp) if multi else (_num(r.get("pitch")) if r.get("pitch") is not None else _num(cp))
            roll = _num(cr) if multi else (_num(r.get("roll")) if r.get("roll") is not None else _num(cr))
            row = {"run_key": r["run_key"], "case_key": cs.get("case_key"), "doe": r.get("doe"), "report_id": r.get("report_id"),
                   "pitch": pitch, "roll": roll, "direction": None, "lon": None, "lat": None, "label": None, "category": None,
                   "ke0": _num((r.get("health") or {}).get("ke0_measured")),
                   "peak_source": (r.get("extraction") or {}).get("peak_source")}
            if pitch is not None and roll is not None:
                f = frame_vec(pitch, roll, _num(ang.get("yaw")) or 0.0)
                d = to_deck(f, thickness_axis)
                row["direction"] = [round(c, 12) for c in d]
                row["lon"], row["lat"] = lonlat(f)
                row["label"], row["category"] = label_of(d)
            imp = impact_info(r.get("impacts"), None)
            row["n_impacts"], row["second_impact_ms"] = imp["n_impacts"], imp["second_impact_ms"]
            peaks = {}
            for g in gs:
                pm = {}
                for m in metrics:
                    gp = group_peak(cs.get("parts_metrics") or {}, g.get("part_ids"), m)
                    gp.update({k: v for k, v in impact_info(r.get("impacts"), gp["t_peak_ms"]).items()
                               if k in ("peak_impact", "ke_frac_at_impact")})
                    pm[m] = gp
                peaks[g["group_key"]] = pm
            row["peaks"] = peaks
            if keep_pm:
                row["_pm"] = cs.get("parts_metrics") or {}
            rows.append(row)
    return rows


# ── 분포 · 통계 ─────────────────────────────────────────────────────────────

def quantile(sorted_vals: list[float], q: float) -> float | None:
    """선형 보간 분위수(numpy 기본과 같다)."""
    if not sorted_vals:
        return None
    pos = (len(sorted_vals) - 1) * q
    lo = int(math.floor(pos))
    hi = min(lo + 1, len(sorted_vals) - 1)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def distribution(vals: list[float]) -> dict:
    v = sorted(x for x in vals if x is not None)
    if not v:
        return {"n": 0, "min": None, "p10": None, "median": None, "p90": None, "max": None, "mean": None}
    return {"n": len(v), "min": v[0], "p10": quantile(v, 0.1), "median": quantile(v, 0.5), "p90": quantile(v, 0.9), "max": v[-1],
            "mean": sum(v) / len(v)}


def angle_stats(rows: list[dict], group_keys: list[str], metric: str, *, top: int = 10) -> dict:
    """요약 — n · 다회 충격 비율 · 무리별 분포 · 상위 · 하위 · 범주별 · 라벨별 · 덮임(26 방향 가운데 맞은 라벨 수)."""
    known = [r for r in rows if r["n_impacts"] is not None]
    multi = sum(1 for r in known if r["n_impacts"] >= 2)
    out = {"n": len(rows), "impacts_known": len(known), "multi_impact": multi,
           "multi_impact_ratio": (multi / len(known)) if known else None, "groups": {}}
    for g in group_keys:
        vals = [(r, r["peaks"][g][metric]["value"]) for r in rows if r["peaks"].get(g, {}).get(metric, {}).get("value") is not None]
        ranked = sorted(vals, key=lambda rv: rv[1], reverse=True)

        def key(rv):
            r, v = rv
            return {"run_key": r["run_key"], "case_key": r["case_key"], "doe": r["doe"], "label": r["label"], "value": v,
                    "peak_impact": r["peaks"][g][metric]["peak_impact"]}
        by_cat: dict = {}
        by_lab: dict = {}
        for r, v in vals:
            by_cat.setdefault(r["category"], []).append(v)
            by_lab.setdefault(r["label"], []).append(v)
        imp_known = [r["peaks"][g][metric]["peak_impact"] for r, _v in vals if r["peaks"][g][metric]["peak_impact"] is not None]
        out["groups"][g] = {
            "distribution": distribution([v for _r, v in vals]),
            "top": [key(x) for x in ranked[:top]], "bottom": [key(x) for x in ranked[::-1][:top]],
            "by_category": {str(k): distribution(v) for k, v in sorted(by_cat.items(), key=lambda kv: str(kv[0]))},
            "by_label": {str(k): distribution(v) for k, v in sorted(by_lab.items(), key=lambda kv: str(kv[0]))},
            "peak_impact_counts": {str(k): imp_known.count(k) for k in sorted(set(imp_known))},
        }
    labels = {r["label"] for r in rows if r["label"]}
    out["coverage"] = {"labels_hit": len(labels), "labels_total": len(CANON), "missing_labels": sorted(c[0] for c in CANON if c[0] not in labels)}
    return out


# ── 여유(DF-08) ─────────────────────────────────────────────────────────────

def axis_peak(parts_metrics: dict, part_ids, axis: str) -> tuple[float, str] | None:
    """무리(또는 파트)의 지표 축 최댓값과 그 파트 — 파트마다 축이 읽는 첫 지표를 배율 · 절댓값으로 바꿔 견준다."""
    keys, scale, _unit, absolute = MARGIN_AXES[axis]
    want = None if part_ids is None else {str(p) for p in part_ids}
    best = None
    for pid, m in (parts_metrics or {}).items():
        if want is not None and str(pid) not in want or not isinstance(m, dict):
            continue
        v = _axis_num(m, keys, scale, absolute)
        if v is not None and (best is None or v > best[0]):
            best = (v, str(pid))
    return best


def _axis_num(m: dict, keys: tuple[str, ...], scale: float, absolute: bool) -> float | None:
    """파트 하나의 축 값 — 축이 읽는 지표 가운데 앞의 것부터."""
    v = next((x for k in keys if (x := _num(m.get(k))) is not None), None)
    return None if v is None else abs(v) * scale if absolute else v * scale


class Columns:
    """케이스 하나의 파트 지표에서 쓸 축만 뽑은 열. 파트 300개 · 방향 5천 개를 dict 째 쥐면 GB 가 들고 열로는 수십 MB 다. 없는 값은 -inf.

    `peak` 는 `axis_peak` 와 같은 답을 낸다."""
    __slots__ = ("at", "cols")

    def __init__(self, at: dict[str, int], cols: dict[str, array]):
        self.at, self.cols = at, cols

    def peak(self, part_ids, axis: str) -> tuple[float, str] | None:
        col = self.cols[axis]
        if part_ids is None:
            best = max(col, default=-math.inf)
            return None if best == -math.inf else (best, self._pid(col.index(best)))
        at = sorted({self.at[p] for p in map(str, part_ids) if p in self.at})
        i = max(at, key=col.__getitem__, default=None)
        return None if i is None or col[i] == -math.inf else (col[i], self._pid(i))

    def value(self, pid, axis: str) -> float | None:
        i = self.at.get(str(pid))
        return None if i is None or self.cols[axis][i] == -math.inf else self.cols[axis][i]

    def _pid(self, i: int) -> str:
        return next(itertools.islice(self.at, i, None))


class ColumnReader:
    """케이스마다의 파트 지표 → `Columns`. 축은 여유의 지표 축(`MARGIN_AXES`)이나 리포트 지표의 이름이다. 파트 번호의 줄은 같은 것끼리 하나를 나눠 쓴다."""

    def __init__(self, axes):
        self.axes = {a: (MARGIN_AXES[a][0], MARGIN_AXES[a][1], MARGIN_AXES[a][3]) if a in MARGIN_AXES else ((a,), 1.0, False) for a in axes}
        self._at: dict[tuple, dict[str, int]] = {}

    def __call__(self, parts_metrics: dict | None) -> Columns:
        kept = {str(pid): m for pid, m in (parts_metrics or {}).items() if isinstance(m, dict)}
        pids, ms = tuple(kept), list(kept.values())
        at = self._at.get(pids)
        if at is None:
            at = self._at[pids] = {p: i for i, p in enumerate(pids)}
        return Columns(at, {a: self._column(ms, *how) for a, how in self.axes.items()})

    @staticmethod
    def _column(ms: list[dict], keys: tuple[str, ...], scale: float, absolute: bool) -> array:
        raw = [m.get(keys[0]) for m in ms]
        if scale == 1.0 and not absolute and set(map(type, raw)) <= {float, int}:      # 보통은 모두 수다
            col = array("d", raw)
            if math.isfinite(sum(col)):
                return col
        return array("d", [-math.inf if v is None else v for v in (_axis_num(m, keys, scale, absolute) for m in ms)])


def rank_columns(rows: list[Columns], axis: str) -> list[tuple[int, float, int]]:
    """파트마다 가장 큰 값과 그 행의 차례 — 큰 차례로. 값이 같으면 앞 행이다."""
    same: dict[int, list[int]] = {}
    for i, row in enumerate(rows):
        same.setdefault(id(row.at), []).append(i)
    best: dict[str, tuple[float, int]] = {}
    for ids in same.values():
        cols = [rows[i].cols[axis] for i in ids]
        for p, vals in zip(rows[ids[0]].at, zip(*cols)):
            v = max(vals)
            if v == -math.inf or not p.lstrip("-").isdigit():
                continue
            i, old = ids[vals.index(v)], best.get(p)
            if old is None or (v, -i) > (old[0], -old[1]):
                best[p] = (v, i)
    return sorted(((int(p), v, i) for p, (v, i) in best.items()), key=lambda r: (-r[1], r[0]))


def axis_value(parts_metrics: dict, part_ids, axis: str) -> float | None:
    """`axis_peak` 의 값만."""
    got = axis_peak(parts_metrics, part_ids, axis)
    return got and got[0]


def margin(values: list[tuple[dict, float]], criterion: float | None) -> dict:
    """각도별 값 → 최댓값 · 가운데값 · (기준이 있으면) 비 · 넘은 비율 · 상위 10 % 각도."""
    vs = sorted(v for _r, v in values)
    ranked = sorted(values, key=lambda rv: rv[1], reverse=True)
    k = max(1, math.ceil(len(ranked) * 0.1)) if ranked else 0
    out = {"n": len(vs), "value": vs[-1] if vs else None, "median": quantile(vs, 0.5), "criterion": criterion,
           "ratio": None, "median_ratio": None, "exceed_ratio": None,
           "top_angles": [{"run_key": r["run_key"], "case_key": r["case_key"], "doe": r["doe"], "label": r["label"], "value": v}
                          for r, v in ranked[:k]]}
    if criterion and vs:
        out["ratio"] = vs[-1] / criterion
        out["median_ratio"] = out["median"] / criterion
        out["exceed_ratio"] = sum(1 for v in vs if v >= criterion) / len(vs)
    return out


# ── 순위 상관 · 설정 쌍(DF-12) ──────────────────────────────────────────────

def _ranks(xs: list[float]) -> list[float]:
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    ranks = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def spearman(a: list[float], b: list[float]) -> float | None:
    """스피어먼 순위 상관(같은 값은 평균 순위). 쌍이 둘 미만이거나 한쪽이 상수면 None."""
    if len(a) != len(b) or len(a) < 2:
        return None
    ra, rb = _ranks(a), _ranks(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    va = sum((x - ma) ** 2 for x in ra)
    vb = sum((y - mb) ** 2 for y in rb)
    if va == 0 or vb == 0:
        return None
    return sum((x - ma) * (y - mb) for x, y in zip(ra, rb)) / math.sqrt(va * vb)


def config_pairs(old_rows: list[dict], new_rows: list[dict], rule: dict) -> dict:
    """같은 DOE 의 옛 · 새 각도 행을 쌍으로 — 규칙의 지표 · 무리마다 차 % · 순위 상관 · 넘은 쌍 · 판정."""
    def by_doe(rows):
        out: dict = {}
        for r in rows:
            if r["doe"] is not None:
                out.setdefault(str(r["doe"]), r)
        return out
    o, n = by_doe(old_rows), by_doe(new_rows)
    common = sorted(o.keys() & n.keys())
    items = rule.get("metrics") or []
    pairs, failed_keys, corr = [], set(), []
    for it in items:
        g = group_key(it.get("group_key"))
        m = it["metric"]
        xs, ys = [], []
        for doe in common:
            a = o[doe]["peaks"].get(g, {}).get(m, {}).get("value")
            b = n[doe]["peaks"].get(g, {}).get(m, {}).get("value")
            diff = None if a in (None, 0) or b is None else (b - a) / abs(a) * 100.0
            over = diff is not None and abs(diff) > float(it["max_diff_pct"])
            if over:
                failed_keys.add(doe)
            if a is not None and b is not None:
                xs.append(a)
                ys.append(b)
            pairs.append({"doe": doe, "group_key": g, "metric": m, "old": a, "new": b, "diff_pct": diff,
                          "max_diff_pct": float(it["max_diff_pct"]), "over": over,
                          "old_run_key": o[doe]["run_key"], "new_run_key": n[doe]["run_key"]})
        rc = spearman(xs, ys)
        corr.append({"group_key": g, "metric": m, "n": len(xs), "rank_corr": rc,
                     "below_min": rc is not None and rc < float(rule.get("rank_corr_min", 0.9))})
    max_failed = int(rule.get("max_failed_pairs", 2))
    verdict = "pass"
    reasons = []
    if len(failed_keys) > max_failed:
        verdict, reasons = "rerun_required", reasons + ["failed_pairs"]
    if any(c["below_min"] for c in corr):
        verdict, reasons = "rerun_required", reasons + ["rank_corr"]
    if not common:
        verdict, reasons = "no_pairs", ["no_common_doe"]
    return {"common_doe": len(common), "only_old": sorted(o.keys() - n.keys()), "only_new": sorted(n.keys() - o.keys()),
            "pairs": pairs, "rank_correlation": corr, "failed_pairs": len(failed_keys), "failed_doe": sorted(failed_keys),
            "max_failed_pairs": max_failed, "rank_corr_min": float(rule.get("rank_corr_min", 0.9)), "verdict": verdict, "reasons": reasons}


# ── 리비전 비교(DF-11) ─────────────────────────────────────────────────────

def angular_deg(a: list[float], b: list[float]) -> float:
    dot = max(-1.0, min(1.0, a[0] * b[0] + a[1] * b[1] + a[2] * b[2]))
    return math.degrees(math.acos(dot))


def match_angles(rows_a: list[dict], rows_b: list[dict], *, mode: str, tol_deg: float) -> list[tuple[dict, dict]]:
    """공통 각도 — `doe`(같은 DOE) 또는 `angle`(각거리 허용치 안의 가장 가까운 짝 · 한 번씩만)."""
    if mode == "doe":
        b = {}
        for r in rows_b:
            if r["doe"] is not None:
                b.setdefault(str(r["doe"]), r)
        out, seen = [], set()
        for r in rows_a:
            k = None if r["doe"] is None else str(r["doe"])
            if k is not None and k in b and k not in seen:
                seen.add(k)
                out.append((r, b[k]))
        return out
    cand = []
    for i, ra in enumerate(rows_a):
        if ra["direction"] is None:
            continue
        for j, rb in enumerate(rows_b):
            if rb["direction"] is None:
                continue
            d = angular_deg(ra["direction"], rb["direction"])
            if d <= tol_deg:
                cand.append((d, i, j))
    out, ua, ub = [], set(), set()
    for d, i, j in sorted(cand):
        if i in ua or j in ub:
            continue
        ua.add(i)
        ub.add(j)
        out.append((rows_a[i], rows_b[j]))
    return out


def size_class(ratio: float | None) -> str | None:
    """크기 — |log₂ 비| 0.5 이상 상 · 0.25 이상 중 · 나머지 하."""
    if ratio is None or ratio <= 0:
        return None
    x = abs(math.log2(ratio))
    return "high" if x >= 0.5 else "mid" if x >= 0.25 else "low"
