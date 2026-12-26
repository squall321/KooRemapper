# 개정 계획의 부착 검토 — 이웃이 바뀌었는데 그대로 둔 덱 전용 부품을 읽고, 그 부품을 옮긴 계획을 만든다
"""CAD 원천이 없는 파트(질량 · 접착층)는 이월 계획에서 그대로 둔다. 닿은 파트가 바뀌면 그 줄에 `touches_changed` 가 붙고 함께 옮길지는
사람이 정한다. 여기서는 그 줄을 읽고(`review_rows`), 사람이 정한 대로 옮기는 계획을 새로 만든다(`follow_document`).

표준 라이브러리만 쓴다 — 플랫폼(`sessions/attachment.py`)과 CLI(`tools/revision_candidate.py`)가 같은 계획을 만든다.
"""
from copy import deepcopy
from math import acos, cos, degrees, radians, sin

_STAY = (1., 0., 0., 0., 0., 1., 0., 0., 0., 0., 1., 0., 0., 0., 0., 1.)


def review_rows(plan: dict) -> list[dict]:
    """부착 검토 줄 — 그대로 둔 덱 전용 부품마다, 닿은 이웃이 무엇을 했는지."""
    parts = {p["pid"]: p for p in plan["parts"]}
    return [{"pid": p["pid"], "name": p.get("name"), "why": p.get("why"),
             "with": [{"pid": q, **{k: parts.get(q, {}).get(k) for k in ("name", "action", "translation", "rotation_deg")}}
                      for q in p["touches_changed"]]}
            for p in plan["parts"] if p.get("touches_changed")]


def _turn(deg: float, pivot) -> list[float]:
    """pivot(x, y) 을 지나는 Z 축 둘레 회전 — 4×4(행 우선)."""
    c, s = (round(f(radians(deg)), 15) for f in (cos, sin))
    x, y = pivot
    return [c, -s, 0., x - c*x + s*y, s, c, 0., y - s*x - c*y, 0., 0., 1., 0., 0., 0., 0., 1.]


def follow_document(original: dict, moves: list[dict]) -> dict:
    """부착 검토 줄을 옮긴 계획 — moves 는 `[{pid, leader?, offset_mm?, turn_deg?, pivot_mm?}]`.

    leader 의 강체 이동을 그대로 따르고(없으면 제자리에서), pivot 둘레로 turn_deg 돌린 뒤 offset_mm 만큼 더 옮긴다. 그 줄의
    `touches_changed` 는 뗀다 — 이월 op 은 옮기는 줄에 그 칸을 받지 않는다. 못 만들면 까닭을 적은 ValueError.
    """
    plan = deepcopy(original)
    rows = {p["pid"]: p for p in plan["parts"]}
    for move in moves:
        pid, leader, turn = move["pid"], move.get("leader"), move.get("turn_deg")
        offset = move.get("offset_mm") or (0., 0., 0.)
        row = rows.get(pid, {})
        if row.get("action") != "keep" or row.get("mapping") != "deck_only" or not row.get("touches_changed"):
            raise ValueError(f"PID {pid} — 부착 검토가 붙은 덱 전용 부품이 아닙니다")
        matrix, turned = list(_STAY), 0.
        if leader is not None:
            if leader not in row["touches_changed"]:
                raise ValueError(f"PID {leader} — PID {pid} 의 부착 검토 상대가 아닙니다")
            lead = rows.get(leader, {})
            if lead.get("action") != "transform":
                raise ValueError(f"PID {leader} — 통째로 옮긴 부품이 아니라 따라갈 이동이 없습니다(처리 {lead.get('action')})")
            matrix, turned = list(lead["transform"]), lead["rotation_deg"]
        if turn:
            a, b = _turn(turn, move["pivot_mm"]), matrix
            matrix = [sum(a[4*i+k] * b[4*k+j] for k in range(4)) for i in range(4) for j in range(4)]
            turned = degrees(acos(max(-1., min(1., (matrix[0] + matrix[5] + matrix[10] - 1) / 2))))
        for i in range(3):
            matrix[4*i+3] += offset[i]
        if tuple(matrix) == _STAY:
            raise ValueError(f"PID {pid} — 옮길 거리가 없습니다. 따라갈 부품이나 더할 거리를 정하십시오")
        why = ["제자리에서" if leader is None else f"PID {leader} 의 이동을 따라"]
        if turn:
            why.append(f"Z 축 둘레로 {turn:g}° 돌려")
        if any(offset):
            why.append(" ".join(f"{axis} {v:+g}" for axis, v in zip("XYZ", offset) if v) + " mm 더")
        del row["touches_changed"]
        row.update(action="transform", why=f"부착 검토 — {' · '.join(why)} 옮깁니다", transform=matrix,
                   translation=[matrix[3], matrix[7], matrix[11]], rotation_deg=turned)
        counts = plan["summary"]["actions"]
        counts["keep"] -= 1
        counts["transform"] = counts.get("transform", 0) + 1
    return plan
