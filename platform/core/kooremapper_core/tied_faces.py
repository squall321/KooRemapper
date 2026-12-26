# 덱 전용 부품이 상대에 TIED 로 묶이는 자리를 덱 바이트에서 잰다 — 수평으로 맞닿은 솔리드 면의 절점과 겹친 넓이
"""TIED 접촉은 처음 자리에서 종속 절점을 기준 면에 묶는다. 이웃만 옮겨 가면 카드는 그대로인데 묶이는 절점이 달라진다 — 그 차이를
원본과 후보 덱에서 같은 방법으로 잰다. 솔버를 돌리지 않는 기하 셈이라 실제로 묶였는지는 해석 로그로 확인해야 한다.

표준 라이브러리만 쓴다(플랫폼과 CLI 가 함께 쓴다). 재는 것은 좁다 — 고정 폭 덱, 솔리드(HEX8 · 쐐기 · 사면체), XY 평면에 나란한 면.
못 재면 까닭을 적은 NotEvaluated 를 낸다.
"""
import re
from math import dist, floor, hypot

EPS = 1e-4          # mm — 같은 자리로 보는 거리. 덱 좌표의 자리수보다 크고 요소보다 훨씬 작다
TIE_RATIO = 0.05    # 솔리드 면에 묶이는 거리 — 짧은 대각선의 5 %(LS-DYNA TIED 의 기본 규칙)
PAIRS_MAX = 10_000_000   # 벗어난 절점 · 면 대조 수의 상한(덱 하나에 몇 초)

_HEX = ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))   # 바깥 법선이 밖을 보는 차례
_TET = ((0, 2, 1), (0, 1, 3), (1, 2, 3), (0, 3, 2))


class NotEvaluated(ValueError):
    """잴 수 없는 까닭(한국어 한 문장)."""


def tie_between(recipe: dict, pid: int, leader: int) -> dict:
    """두 부품을 묶는 TIED 접촉 — `modelmeta` 의 덱 레시피(`modeling_recipe`)에서 찾는다.

    status 는 defined(하나 이상) · not_found · unresolved(풀지 못한 접촉이 있어 없다고 말할 수 없다). notes 는 함께 볼 것이다.
    """
    contacts = {}
    for part in recipe["parts"]:
        for c in part["deck"]["contacts"]:
            row = contacts.setdefault(c["id"], {"contact": c["id"], "type": c["type"], "slave": [], "master": []})
            row[c["side"]].append(part["pid"])
    pair, notes = {pid, leader}, []
    ties = [c for c in contacts.values() if "TIED" in c["type"]
            and any(a in c["slave"] and b in c["master"] for a, b in ((pid, leader), (leader, pid)))]
    single = [c for c in contacts.values() if "TIED" in c["type"] and not c["master"] and pair <= set(c["slave"])]
    lost = recipe["deck"]["unresolved"]
    if single:
        notes.append(f"한 면으로 적은 TIED 접촉 {len(single)}개도 두 부품을 담습니다")
    if lost:
        notes.append(f"덱에서 파트로 풀지 못한 접촉 · 연결이 {len(lost)}건 있습니다(첫 까닭 — {lost[0]['why']})")
    for part in recipe["parts"]:
        others = [f"{c['type']} {c['count']}" for c in part["deck"]["connections"] if c["type"] != "tie"]
        if part["pid"] in pair and others:
            notes.append(f"PID {part['pid']} 에는 다른 연결도 있습니다({' · '.join(others)})")
    hidden = single or any(u["what"] == "contact" for u in lost)
    return {"status": "defined" if ties else "unresolved" if hidden else "not_found", "ties": ties, "notes": notes}


def tied_sides(tie: dict, pid: int, leader: int) -> tuple[int, list[int]]:
    """잴 접촉 하나의 (종속 부품, 기준 부품들). 하나로 정하지 못하면 NotEvaluated."""
    if not tie["ties"]:
        raise NotEvaluated("두 부품을 묶는 TIED 접촉을 덱에서 찾지 못했습니다" if tie["status"] == "not_found"
                           else "두 부품을 묶는 TIED 접촉이 있는지 덱에서 풀지 못했습니다")
    if len(tie["ties"]) > 1:
        raise NotEvaluated(f"두 부품을 묶는 TIED 접촉이 {len(tie['ties'])}개라 한 자리로 재지 않습니다")
    row = tie["ties"][0]
    return (pid if pid in row["slave"] and leader in row["master"] else leader), row["master"]


def _read(raw: bytes, pids) -> tuple[dict, dict]:
    """고정 폭 덱에서 {pid: {요소: 절점들}} 과 그 절점의 좌표."""
    heads = [(m.start(), m.end(), m.group().split()[0].upper()) for m in re.finditer(rb"(?m)^\*[^\r\n]*", raw)]
    if any(h.endswith((b"+", b"%")) for *_, h in heads) or re.search(rb"(?mi)^\*KEYWORD\b[^\r\n]*\s(LONG|I10)\b(?!\s*=\s*[NS])", raw):
        raise NotEvaluated("칸 폭을 넓힌 덱(LONG · I10)은 읽지 않습니다")
    if any(h.startswith(b"*INCLUDE") for *_, h in heads):
        raise NotEvaluated("인클루드로 나뉜 덱은 읽지 않습니다")

    def rows(name):
        for k, (_, start, head) in enumerate(heads):
            if head == name:
                for line in raw[start:heads[k+1][0] if k + 1 < len(heads) else None].splitlines():
                    if line.strip() and not line.startswith(b"$"):
                        yield line

    solids, wide = {pid: {} for pid in pids}, None
    try:
        for line in rows(b"*ELEMENT_SOLID"):
            if wide:   # 열 절점 꼴 — 앞줄에 번호 · 파트, 이 줄에 절점
                (eid, pid), wide, at = wide, None, 0
            else:
                eid, pid, at = int(line[:8]), int(line[8:16]), 16
                if not line[16:].strip():
                    wide = eid, pid
                    continue
            if pid in solids:
                nodes = [int(line[i:i+8]) for i in range(at, min(len(line), 80), 8) if line[i:i+8].strip()]
                solids[pid][eid] = [n for n in nodes if n]
        need = {n for part in solids.values() for ns in part.values() for n in ns}
        xyz = {}
        for line in rows(b"*NODE"):
            nid = int(line[:8])
            if nid in need:
                xyz[nid] = tuple(float(line[i:i+16]) for i in (8, 24, 40))
    except ValueError:
        raise NotEvaluated("고정 폭(8 · 16 칸)으로 적은 덱만 읽습니다") from None
    for pid, part in solids.items():
        if not part:
            raise NotEvaluated(f"PID {pid} — *ELEMENT_SOLID 로 적은 요소가 이 덱에 없습니다(솔리드만 잽니다)")
    if len(xyz) != len(need):
        raise NotEvaluated(f"절점 {min(need - xyz.keys())} 의 좌표가 이 덱에 없습니다")
    return solids, xyz


def edges(poly):
    return zip(poly, poly[1:] + poly[:1])


def _signed_area(poly) -> float:
    x0, y0 = poly[0]    # 원점에서 먼 작은 면의 자리수를 지킨다
    return sum((x-x0)*(v-y0) - (y-y0)*(u-x0) for (x, y), (u, v) in edges(poly)) / 2


def _side(a, b, p) -> float:
    """반시계 다각형의 변 a → b 에서 안쪽을 양수로 잰 거리."""
    return ((b[0]-a[0])*(p[1]-a[1]) - (b[1]-a[1])*(p[0]-a[0])) / dist(a, b)


def _reach(poly, p) -> float:
    """점에서 다각형까지의 평면 거리(안이면 0)."""
    if min(_side(a, b, p) for a, b in edges(poly)) >= -EPS:
        return 0.
    best = float("inf")
    for a, b in edges(poly):
        t = ((b[0]-a[0])*(p[0]-a[0]) + (b[1]-a[1])*(p[1]-a[1])) / dist(a, b)**2
        t = max(0., min(1., t))
        best = min(best, hypot(a[0] + t*(b[0]-a[0]) - p[0], a[1] + t*(b[1]-a[1]) - p[1]))
    return best


def overlap(poly, other) -> float:
    """두 볼록 다각형이 겹친 넓이 — other 의 변으로 poly 를 차례로 자른다."""
    for a, b in edges(other):
        cut = []
        for u, v in edges(poly):
            du, dv = _side(a, b, u), _side(a, b, v)
            if (du >= 0) != (dv >= 0):
                cut.append([x + du/(du-dv)*(y-x) for x, y in zip(u, v)])
            if dv >= 0:
                cut.append(v)
        if len(cut) < 3:
            return 0.
        poly = cut
    return abs(_signed_area(poly))


def _box(poly):
    x, y = zip(*poly)
    return min(x), min(y), max(x), max(y)


def _apart(a, b) -> float:
    """두 상자 사이의 거리 — 이보다 가까울 수는 없다."""
    return hypot(max(a[0]-b[2], b[0]-a[2], 0.), max(a[1]-b[3], b[1]-a[3], 0.))


def _near(box, other) -> bool:
    """other 가 box 의 언저리에 걸친다 — box 의 크기보다 멀리 있는 것은 견줄 상대가 아니다."""
    return _apart(box, other) <= max(box[2] - box[0], box[3] - box[1])


def _finder(faces: list[dict]):
    """상자에 닿는 면을 찾는 함수 — 면을 가장 큰 면 크기의 칸에 담아 그 언저리만 견준다."""
    size, cells = max((max(b[2]-b[0], b[3]-b[1]) for b in (f["box"] for f in faces)), default=1.), {}

    def spots(b):
        x0, y0, x1, y1 = (floor(v / size) for v in (b[0]-EPS, b[1]-EPS, b[2]+EPS, b[3]+EPS))
        return ((x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1))
    for f in faces:
        for c in spots(f["box"]):
            cells.setdefault(c, []).append(f)
    return lambda box: [f for f in {id(f): f for c in spots(box) for f in cells.get(c, ())}.values() if _apart(f["box"], box) <= EPS]


def _level_faces(parts: list[dict], xyz: dict, up: bool) -> list[dict]:
    """법선이 위(up) 또는 아래인 수평 바깥 면 — 두 요소가 함께 쓰는 속 면은 뺀다. xy 는 늘 반시계."""
    found = {}
    for part in parts:
        for eid, nodes in part.items():
            own = list(dict.fromkeys(nodes))
            table, nodes = (_TET, own) if len(own) in (4, 10) else (_HEX, nodes)
            if table is _HEX and len(nodes) != 8:
                raise NotEvaluated(f"요소 {eid} 은 읽는 꼴(HEX8 · 쐐기 · 사면체)이 아닙니다")
            for order in table:
                nids = list(dict.fromkeys(nodes[i] for i in order))
                z = [xyz[n][2] for n in nids]
                if len(nids) < 3 or max(z) - min(z) > EPS:
                    continue
                key = frozenset(nids)
                if found.pop(key, None) is None:
                    found[key] = eid, nids, z[0]
    faces = []
    for eid, nids, z in found.values():
        xy = [xyz[n][:2] for n in nids]
        size = _signed_area(xy)
        if size > 0 if up else size < 0:
            if not up:
                nids, xy = nids[::-1], xy[::-1]
            if min(dist(a, b) for a, b in edges(xy)) <= EPS:
                raise NotEvaluated(f"요소 {eid} 의 면이 찌그러져 있습니다")
            a, b, c, d = xy if len(xy) == 4 else (*xy, xy[2])
            faces.append({"eid": eid, "nids": nids, "xy": xy, "z": z, "box": _box(xy), "tie": TIE_RATIO * min(dist(a, c), dist(b, d))})
    return faces


def _planes(faces: list[dict]) -> list[list[dict]]:
    """높이가 같은 면끼리."""
    planes = []
    for f in sorted(faces, key=lambda f: f["z"]):
        if planes and f["z"] - planes[-1][0]["z"] <= EPS:
            planes[-1].append(f)
        else:
            planes.append([f])
    return planes


def interface(raw: bytes, slave: int, masters, source: dict | None = None, moved: dict[int, list[float]] | None = None) -> dict:
    """종속 부품의 맞닿은 면 절점마다 어느 기준 면에 묶일 자리인지, 아니면 얼마나 떨어졌는지.

    원본에서는 기준 면과 가장 넓게 겹치는 높이의 면을 고르고, 후보에서는 원본에서 고른 그 면(source)을 잰다. moved({PID: 4×4})를
    주면 그 부품을 옮긴 덱을 짓지 않고 미리 잰다.
    """
    masters = [p for p in masters if p != slave]
    solids, xyz = _read(raw, {slave, *masters})
    for pid, m in (moved or {}).items():
        for n in {n for nodes in solids[pid].values() for n in nodes}:
            p = xyz[n]
            xyz[n] = tuple(sum(m[4*i+k] * p[k] for k in range(3)) + m[4*i+3] for i in range(3))
    around = _box([xyz[n][:2] for nodes in solids[slave].values() for n in nodes])
    beside = [{eid: nodes for eid, nodes in solids[p].items() if _near(around, _box([xyz[n][:2] for n in nodes]))} for p in masters]
    best = None
    for up in (False, True) if source is None else (source["up"],):
        faces = _level_faces(beside, xyz, not up)
        own = _level_faces([solids[slave]], xyz, up)
        if source is not None:
            own = [f for f in own if f["eid"] in source["own"]]
            if len(own) != len(source["own"]):
                raise NotEvaluated("옮긴 뒤 맞닿은 면이 XY 평면과 나란하지 않습니다")
        for plane in _planes(own):
            z, box = plane[0]["z"], _box([p for f in plane for p in f["xy"]])
            level = [f for f in faces if abs(f["z"] - z) <= f["tie"] + EPS and _near(box, f["box"])]
            if source is None and not level:
                continue
            touching = _finder(level)
            area = sum(overlap(f["xy"], g["xy"]) for f in plane for g in touching(f["box"]))
            if best is None or area > best[0]:
                best = area, up, z, plane, level, [f for f in faces if _near(box, f["box"])]
    if best is None or source is None and not best[0]:
        raise NotEvaluated("원본에서 두 부품이 묶일 거리 안에 수평으로 맞닿은 면이 없습니다")

    area, up, z, own, level, faces = best
    touching = _finder(level)
    nodes = {n: {"xyz": xyz[n], "faces": sorted(f["eid"] for f in touching(xyz[n][:2] * 2) if not _reach(f["xy"], xyz[n][:2])), "gap_mm": 0.}
             for n in sorted({n for f in own for n in f["nids"]})}
    away = [row for row in nodes.values() if not row["faces"]]
    if len(away) * len(faces) > PAIRS_MAX:
        raise NotEvaluated("벗어난 절점과 견줄 면이 많아 재지 않습니다")
    for row in away:
        p, gap = row["xyz"][:2], float("inf")
        for f in faces:
            rise = abs(f["z"] - z)
            if hypot(_apart(f["box"], p * 2), rise) < gap:
                gap = min(gap, hypot(_reach(f["xy"], p), rise))
        row["gap_mm"] = gap if gap < float("inf") else None
    def drawn(rows):
        return {f["eid"]: {"nids": f["nids"], "xy": f["xy"]} for f in rows}
    return {"up": up, "z_mm": z, "nodes": nodes, "own": drawn(own), "overlap_mm2": area, "faces": drawn(level)}


def boundary(faces) -> list[tuple]:
    """면들의 윤곽 변 (절점 a, 절점 b, a 의 자리, b 의 자리) — 두 면이 반대로 지나는 속 변을 뺀다. 바깥 윤곽과 구멍은 도는 쪽이 반대다."""
    segments = {}
    for face in faces:
        ns, ps = face["nids"], face["xy"]
        for i, b in enumerate(ns):
            a = ns[i-1]
            if segments.pop((b, a), None) is None:
                segments[a, b] = a, b, ps[i-1], ps[i]
    return list(segments.values())


def outline(faces) -> list[list]:
    """그림에 쓸 윤곽 고리 — 바깥 하나와 구멍마다 점 목록 하나."""
    after, loops = {}, []
    for a, b, p, _ in boundary(faces):
        after.setdefault(a, []).append((b, p))
    while after:
        at, loop = next(iter(after)), []
        while at in after:
            step, p = after[at].pop()
            if not after[at]:
                del after[at]
            loop.append(p)
            at = step
        loops.append(loop)
    return loops


def summarize(deck: dict, source: dict) -> dict:
    """화면과 보고에 싣는 수 — 묶일 자리의 절점, 벗어난 절점(원본보다 새로 벗어난 것은 lost), 원본과 다른 면에 놓인 절점, 겹친 넓이."""
    nodes, before = deck["nodes"], source["nodes"]
    outside = [n for n, row in nodes.items() if not row["faces"]]
    gaps = [row["gap_mm"] for row in nodes.values()]
    return {"nodes": len(nodes), "tied": len(nodes) - len(outside), "outside": outside,
            "lost": [n for n in outside if before[n]["faces"]],
            "moved": [n for n, row in nodes.items() if row["faces"] != before[n]["faces"]],
            "max_gap_mm": None if None in gaps else max(gaps),
            "overlap_mm2": deck["overlap_mm2"], "footprint_mm2": sum(_signed_area(f["xy"]) for f in deck["own"].values())}
