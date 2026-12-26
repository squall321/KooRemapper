# 종속 부품을 기준 면 위에서 옮겨(필요하면 돌려) 벗어난 절점이 가장 적은 자리를 찾는다
"""`tied_faces.interface` 가 잰 자리 하나를 받아 XY 이동과 Z 축 회전을 가지치기로 훑는다. 구멍 · 바깥 윤곽을 그대로 두고 센다.

찾은 자리는 제안이다 — 만든 덱에서 다시 잰다. 표준 라이브러리만 쓴다.
"""
from collections import deque
from itertools import product
from math import cos, degrees, dist, hypot, pi, radians, sin, sqrt

if __package__:
    from .tied_faces import EPS, NotEvaluated, edges, outline
else:   # CLI 는 카탈로그 의존성 없이 모듈을 바로 읽는다
    from tied_faces import EPS, NotEvaluated, edges, outline

STEPS = 50_000_000   # 절점 × 윤곽 변의 셈 수 상한 — 다 쓰면 그때까지 가장 나은 자리(budget_reached)
BOXES_MIN = 500      # 이만큼도 못 훑는 큰 자리는 찾지 않는다
FINE = 1e-3          # mm — 이보다 덜 나은 자리는 더 찾지 않는다


def _bounds(points):
    x, y = zip(*points)
    return min(x), max(x), min(y), max(y)


def _straight(loop):
    """곧은 변 위의 점을 뺀 고리 — 요소마다 끊긴 변을 하나로 이어 셈을 줄인다."""
    k = max(range(len(loop)), key=lambda i: dist(loop[0], loop[i]))    # 가장 먼 점은 모서리다 — 거기서 시작한다
    loop, out, at = loop[k:] + loop[:k+1], [], 0
    while at < len(loop) - 1:
        out.append(loop[at])
        a, end = loop[at], at + 1
        while end + 1 < len(loop):
            b = loop[end + 1]
            length = dist(a, b)
            if length <= dist(a, loop[end]) or any(
                    abs((b[0]-a[0])*(p[1]-a[1]) - (b[1]-a[1])*(p[0]-a[0])) > EPS / 10 * length for p in loop[at+1:end+1]):
                break
            end += 1
        at = end
    return out


def _boundary(faces):
    """기준 면들의 윤곽 변을 거리 셈에 쓰는 꼴로 — 양 끝, 방향, 길이의 제곱."""
    return [(a, b, x, y, x-a, y-b, (x-a)**2 + (y-b)**2) for loop in outline(faces) for (a, b), (x, y) in edges(_straight(loop))]


def _distance(lines, x, y) -> float:
    """기준 면 밖으로 벗어난 거리(안이면 0)."""
    winding = 0
    for a, b, c, d, u, v, length in lines:
        if b <= y < d and u*(y-b) > v*(x-a):
            winding += 1
        elif d <= y < b and u*(y-b) < v*(x-a):
            winding -= 1
    if winding:
        return 0.
    best = float("inf")
    for a, b, c, d, u, v, length in lines:
        dx, dy = x-a, y-b
        dot = dx*u + dy*v
        if dot <= 0:
            far = dx*dx + dy*dy
        elif dot >= length:
            far = (x-c)**2 + (y-d)**2
        else:
            far = (u*dy - v*dx)**2 / length
        if far < best:
            best = far
    return sqrt(best)


def search(deck: dict, *, rotate: bool, steps: int = STEPS) -> dict | None:
    """지금 자리보다 나은 자리 — 벗어난 절점 수, 가장 먼 거리, 움직인 거리 순으로 견준다. 없으면 None, 자리가 너무 크면 NotEvaluated."""
    lines = _boundary(deck["faces"].values())
    points = {n: row["xyz"][:2] for n, row in deck["nodes"].items()}
    if not lines or steps < BOXES_MIN * len(points) * len(lines):
        raise NotEvaluated("맞닿은 면이 없거나 커서 나은 자리를 찾지 않습니다")
    left, right, bottom, top = _bounds([p for f in deck["faces"].values() for p in f["xy"]])
    xmin, xmax, ymin, ymax = _bounds(points.values())
    px, py = (xmin+xmax)/2, (ymin+ymax)/2
    nodes = sorted(((hypot(x-px, y-py), x-px, y-py, n) for n, (x, y) in points.items()), reverse=True)

    def measure(cx, cy, angle, slack=0., ha=0., best=None):
        """그 자리의 점수. 둘레 상자(slack · ha) 안의 어디도 best 보다 낫지 않으면 None."""
        c, s, spin = cos(angle), sin(angle), 2*sin(ha/2)
        moved = [(hypot(cx-px+(c-1)*x-s*y, cy-py+s*x+(c-1)*y), r) for r, x, y, _ in nodes]
        least = max(0., max(d - slack - r*spin for d, r in moved)) + FINE    # 상자 안에서 절점이 움직일 수 있는 만큼 뺀 하한
        worst = bound = 0.
        unavoidable, out = 0, []
        if best and (0, 0., least) >= best[:3]:
            return None
        for r, x, y, nid in nodes:
            gap = _distance(lines, cx+c*x-s*y, cy+s*x+c*y)
            if gap <= EPS:
                continue
            out.append(nid)
            worst = max(worst, gap)
            lower = gap - slack - r*spin
            if best and lower > EPS:
                unavoidable += 1
                bound = max(bound, lower)
                if (unavoidable, round(bound + FINE, 3), least) >= best[:3]:
                    return None
        return len(out), round(worst, 3), max(d for d, _ in moved), abs(angle), cx, cy, angle, sorted(out), worst

    start = best = measure(px, py, 0.)
    limit, boxes = steps // (len(nodes)*len(lines)), 0
    queue = deque([((left+right)/2, (bottom+top)/2, 0., (right-left)/2, (top-bottom)/2, pi if rotate else 0.)])
    while queue and boxes < limit and start[0]:
        x, y, angle, hx, hy, ha = queue.popleft()    # 넓게 먼저 — 한 구석에서 상한을 다 쓰지 않게
        boxes += 1
        score = measure(x, y, angle, hypot(hx, hy), ha, best)
        if score is None:
            continue
        best = min(best, score)
        turn = ha*nodes[0][0]
        if max(hx, hy, turn) < EPS:
            continue
        if turn > max(hx, hy):
            queue.extend((x, y, angle+k*ha/2, hx, hy, ha/2) for k in (-1, 1))
        elif hx >= hy:
            queue.extend((x+k*hx/2, y, angle, hx/2, hy, ha) for k in (-1, 1))
        else:
            queue.extend((x, y+k*hy/2, angle, hx, hy/2, ha) for k in (-1, 1))
    if best[:2] >= start[:2]:
        return None
    # 나빠지지 않는 짧은 값으로 — 사람이 읽고 적는다. 한 축만 옮겨도 되면 한 축만
    for near, turn, (ax, ay) in product((2, 3, 4), (0, 1, 2, 3), ((1, 0), (0, 1), (1, 1))):
        dx, dy, deg = round(best[4]-px, near)*ax, round(best[5]-py, near)*ay, round(degrees(best[6]), turn)
        tidy = measure(px+dx, py+dy, radians(deg))
        if tidy[:2] <= best[:2]:
            break
    else:
        dx, dy, deg, tidy = best[4]-px, best[5]-py, degrees(best[6]), best
    return {"offset_mm": [dx + 0., dy + 0., 0.], "turn_deg": deg + 0., "pivot_mm": [px, py], "outside": tidy[7], "max_gap_mm": tidy[8],
            "max_shift_mm": tidy[2], "boxes": boxes, "budget_reached": bool(queue)}
