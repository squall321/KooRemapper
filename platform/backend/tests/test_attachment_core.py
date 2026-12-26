# 부착 검토의 셈(코어 모듈) 시험 — 옮긴 계획 · TIED 접촉 찾기 · 맞닿은 면의 절점 · 더 나은 자리를 손으로 지은 작은 덱에서 잰다
from __future__ import annotations

from math import cos, radians, sin

import app.runner.catalog  # noqa: F401 — 공유 코어의 경로를 연다
import pytest
from kooremapper_core import attachment_plan, tied_faces, tied_pose
from kooremapper_core.tied_faces import NotEvaluated

# ── 작은 덱 ──────────────────────────────────────────────────────────────


class Deck:
    """격자 상자 몇 개로 된 덱 — 절점 · 요소 번호는 놓는 차례다."""

    def __init__(self):
        self.nodes, self.solids = [], []

    def node(self, *xyz):
        self.nodes.append(xyz)
        return len(self.nodes)

    def solid(self, pid, *nodes):
        self.solids.append((pid, nodes))
        return len(self.solids)

    def box(self, pid, x, y, z, nx, ny, nz=1, h=1.0, hz=1.0, skip=()):
        ids = {(i, j, k): self.node(x + i*h, y + j*h, z + k*hz) for k in range(nz+1) for j in range(ny+1) for i in range(nx+1)}
        for k in range(nz):
            for j in range(ny):
                for i in range(nx):
                    if (i, j) not in skip:
                        self.solid(pid, *(ids[i+a, j+b, k+c] for c in (0, 1) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))))
        return ids

    def raw(self, wide=False, move=None):
        out = ["*KEYWORD", "*NODE"]
        for n, xyz in enumerate(self.nodes, 1):
            out.append("%8d" % n + "".join("%16.9g" % v for v in (move(n, xyz) if move else xyz)))
        out.append("*ELEMENT_SOLID (ten nodes format)" if wide else "*ELEMENT_SOLID")
        for e, (pid, ns) in enumerate(self.solids, 1):
            ns = [*ns, *[ns[-1]] * (8 - len(ns))]
            out += ["%8d%8d" % (e, pid), "".join("%8d" % n for n in (*ns, 0, 0))] if wide else ["%8d%8d" % (e, pid) + "".join("%8d" % n for n in ns)]
        return ("\n".join([*out, "*END"]) + "\n").encode()


def pair(**kw):
    """4 × 4 판(PID 2) 위에 2 × 2 덩어리(PID 1)."""
    d = Deck()
    d.box(2, 0, 0, 0, 4, 4, **kw)
    d.box(1, 1, 1, 1, 2, 2)
    return d


# ── 옮긴 계획 ────────────────────────────────────────────────────────────

SLIDE = [1., 0., 0., .5, 0., 1., 0., 0., 0., 0., 1., .1, 0., 0., 0., 1.]


def _plan():
    return {"parts": [
        {"pid": 1, "name": "MASS", "action": "keep", "mapping": "deck_only", "members": [], "why": "w", "touches_changed": [2, 3]},
        {"pid": 2, "name": "BRACKET", "action": "transform", "mapping": "one_to_one", "transform": list(SLIDE),
         "translation": [.5, 0., .1], "rotation_deg": 0.},
        {"pid": 3, "name": "RIB", "action": "morph", "mapping": "one_to_one"},
        {"pid": 4, "name": "CAN", "action": "keep", "mapping": "one_to_one"}],
        "summary": {"actions": {"keep": 2, "transform": 1, "morph": 1}}}


def test_review_rows_tell_what_the_neighbours_did():
    row, = attachment_plan.review_rows(_plan())
    assert (row["pid"], row["name"], [w["pid"] for w in row["with"]]) == (1, "MASS", [2, 3])
    assert row["with"][0]["translation"] == [.5, 0., .1] and row["with"][1] == dict(
        pid=3, name="RIB", action="morph", translation=None, rotation_deg=None)


@pytest.mark.parametrize("move, matrix, degrees", [
    (dict(leader=2), SLIDE, 0),
    (dict(leader=2, offset_mm=[0, .25, -.1]), [*SLIDE[:7], .25, *SLIDE[8:11], 0, *SLIDE[12:]], 0),
    (dict(offset_mm=[0, 0, .3]), [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, .3, 0, 0, 0, 1], 0),
    # 따라간 다음 (1, 2) 둘레로 90° — 원점은 (.5, 0) 으로 갔다가 (3, 1.5) 로 온다
    (dict(leader=2, turn_deg=90, pivot_mm=[1, 2]), [0, -1, 0, 3, 1, 0, 0, 1.5, 0, 0, 1, .1, 0, 0, 0, 1], 90),
])
def test_follow_document(move, matrix, degrees):
    before = _plan()
    after = attachment_plan.follow_document(before, [dict(pid=1, **move)])
    row = after["parts"][0]
    assert row["transform"] == pytest.approx(matrix) and row["translation"] == [row["transform"][i] for i in (3, 7, 11)]
    assert row["rotation_deg"] == pytest.approx(degrees) and row["action"] == "transform" and "touches_changed" not in row
    assert after["summary"]["actions"] == {"keep": 1, "transform": 2, "morph": 1}
    assert before == _plan() and after["parts"][1:] == before["parts"][1:]


@pytest.mark.parametrize("move, why", [
    (dict(pid=1, leader=3), "따라갈 이동이 없습니다"), (dict(pid=1, leader=4), "상대가 아닙니다"), (dict(pid=1), "옮길 거리가 없습니다"),
    (dict(pid=4, leader=2), "덱 전용 부품이 아닙니다"), (dict(pid=9, leader=2), "덱 전용 부품이 아닙니다")])
def test_follow_document_refuses(move, why):
    with pytest.raises(ValueError, match=why):
        attachment_plan.follow_document(_plan(), [move])


# ── TIED 접촉 ────────────────────────────────────────────────────────────


def _recipe(*contacts, unresolved=(), connections=()):
    parts = {p: {"pid": p, "deck": {"contacts": [], "connections": list(connections) if p == 1 else []}} for p in (1, 2, 3)}
    for cid, (kind, slave, master) in enumerate(contacts, 1):
        for side, pids in (("slave", slave), ("master", master)):
            for p in pids:
                parts[p]["deck"]["contacts"].append({"id": cid, "type": kind, "side": side, "via": "part"})
    return {"parts": list(parts.values()), "deck": {"unresolved": list(unresolved)}}


TIED = "TIED_SURFACE_TO_SURFACE_OFFSET"


def test_tie_between():
    tie = tied_faces.tie_between(_recipe((TIED, [1, 3], [2]), ("AUTOMATIC_SURFACE_TO_SURFACE", [1], [2]), (TIED, [3], [2])), 1, 2)
    assert tie["status"] == "defined" and [t["contact"] for t in tie["ties"]] == [1] and tied_faces.tied_sides(tie, 1, 2) == (1, [2])
    assert tied_faces.tied_sides(tied_faces.tie_between(_recipe((TIED, [2], [1, 3])), 1, 2), 1, 2) == (2, [1, 3])
    lost = {"what": "contact", "why": "세트 7 이 덱에 없다"}
    for recipe, status, why in ((_recipe(), "not_found", "찾지 못했습니다"), (_recipe(unresolved=[lost]), "unresolved", "풀지 못했습니다"),
                                (_recipe(("TIED_SINGLE_SURFACE", [1, 2], [])), "unresolved", "풀지 못했습니다"),
                                (_recipe((TIED, [1], [2]), (TIED, [2], [1])), "defined", "2개라")):
        tie = tied_faces.tie_between(recipe, 1, 2)
        assert tie["status"] == status
        with pytest.raises(NotEvaluated, match=why):
            tied_faces.tied_sides(tie, 1, 2)
    notes = tied_faces.tie_between(_recipe((TIED, [1], [2]), unresolved=[lost], connections=[{"type": "tie", "count": 1}, {"type": "cnrb", "count": 2}]), 1, 2)["notes"]
    assert len(notes) == 2 and "세트 7" in notes[0] and "cnrb 2" in notes[1]


# ── 맞닿은 면 ────────────────────────────────────────────────────────────


def _seen(raw, source=None, slave=1, masters=(2,)):
    deck = tied_faces.interface(raw, slave, list(masters), source)
    return deck, tied_faces.summarize(deck, source or deck)


def test_interface_counts_nodes_over_the_master_faces():
    d = pair()
    source, row = _seen(d.raw())
    assert (row["nodes"], row["tied"], row["overlap_mm2"], row["footprint_mm2"], len(source["faces"])) == (9, 9, 4, 4, 16)
    assert source["up"] is False and all(len(source["nodes"][n]["faces"]) == 4 for n in source["nodes"])
    # 덩어리(26 번부터의 절점)를 X 로 1.5 옮기면 셋이 판 밖이다 — 0.5 mm 벗어난다
    plate = 50
    moved, row = _seen(d.raw(move=lambda n, p: (p[0] + 1.5 * (n > plate), p[1], p[2])), source)
    assert (row["tied"], len(row["lost"]), row["max_gap_mm"], row["overlap_mm2"]) == (6, 3, .5, 3) and len(row["moved"]) == 9
    # 위로 0.05 뜨면 아직 묶일 거리(대각선 √2 의 5 % = 0.0707)이고 0.1 이면 아니다
    lift = lambda dz: d.raw(move=lambda n, p: (p[0], p[1], p[2] + dz * (n > plate)))
    assert _seen(lift(.05), source)[1]["lost"] == []
    row = _seen(lift(.1), source)[1]
    assert (row["tied"], row["max_gap_mm"], row["overlap_mm2"]) == (0, pytest.approx(.1), 0)
    with pytest.raises(NotEvaluated, match="묶일 거리 안에"):
        _seen(lift(.1))
    # 덱을 짓지 않고 옮겨 본 것이 실제로 옮긴 덱과 같다 — 종속 쪽이든 기준 쪽이든
    slide = lambda x: [1., 0., 0., x, 0., 1., 0., 0., 0., 0., 1., 0., 0., 0., 0., 1.]
    assert tied_faces.interface(d.raw(), 1, [2], source, {1: slide(1.5)}) == moved
    back = tied_faces.summarize(tied_faces.interface(d.raw(), 1, [2], source, {2: slide(-1.5)}), source)
    assert back == tied_faces.summarize(moved, source)
    # 기준 면에서 제 크기보다 멀리 가면 거리를 적지 않는다
    assert _seen(d.raw(move=lambda n, p: (p[0] + 40 * (n > plate), p[1], p[2])), source)[1]["max_gap_mm"] is None


def test_interface_sees_holes_walls_and_the_underside():
    holed = pair(skip={(1, 1)})
    row = _seen(holed.raw())[1]
    assert (row["nodes"], row["tied"], row["overlap_mm2"]) == (9, 9, 3)    # 구멍 가장자리의 절점은 이웃 면에 걸린다
    loops = tied_faces.outline(_seen(holed.raw())[0]["faces"].values())    # 바깥 16 변과 구멍 4 변 — 도는 쪽이 반대다
    assert sorted((len(p), round(tied_faces._signed_area(p), 9)) for p in loops) == [(4, -1), (16, 16)]
    walls = Deck()    # 두 층 판 위의 벽 — 맨 위가 아니라 덩어리가 놓인 바닥을 고르고, 판의 속 면은 세지 않는다
    floor = walls.box(2, 0, 0, 0, 6, 4, nz=2, hz=.5)
    walls.solid(2, *(floor[i, j, 2] for i, j in ((0, 0), (1, 0), (1, 1), (0, 1))), *(walls.node(x, y, 9) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))))
    walls.box(1, 2, 1, 1, 2, 2)
    walls.solids.reverse()
    source, row = _seen(walls.raw())
    assert (source["z_mm"], row["tied"], len(source["faces"])) == (1, 9, 23)
    legs = pair()    # 더 낮은 데서 작은 받침에도 닿는다 — 넓게 겹치는 높이를 고르고, 후보에서도 그 면만 잰다
    legs.box(2, 5, 0, -1, 1, 1)
    legs.box(1, 5, 0, 0, 1, 1)
    source, row = _seen(legs.raw())
    assert (source["z_mm"], row["nodes"], row["footprint_mm2"]) == (1, 9, 4) and _seen(legs.raw(), source)[1] == row
    under = Deck()    # 덩어리가 판 아래에 붙어도 같다
    under.box(2, 0, 0, 1, 4, 4)
    under.box(1, 1, 1, 0, 2, 2)
    source, row = _seen(under.raw())
    assert source["up"] is True and row["tied"] == 9 and row["overlap_mm2"] == 4


def test_interface_reads_wedges_tets_and_the_ten_node_layout():
    d = pair()
    want = _seen(d.raw())[1]
    assert _seen(d.raw(wide=True))[1] == want
    for split in (lambda n: [(n[0], n[1], n[5], n[5], n[3], n[2], n[6], n[6]), (n[0], n[5], n[4], n[4], n[3], n[6], n[7], n[7])],    # 옆으로 누운 쐐기 둘
                  lambda n: [tuple(n[i] for i in t) for t in ((0, 1, 2, 5), (0, 2, 3, 7), (0, 5, 7, 4), (2, 5, 6, 7), (0, 2, 7, 5))]):    # 사면체 다섯
        cut = pair()
        cut.solids = [(pid, ns) for pid, nodes in cut.solids for ns in split(nodes)]
        row = _seen(cut.raw())[1]
        assert (row["nodes"], row["tied"], row["overlap_mm2"], row["footprint_mm2"]) == (9, 9, pytest.approx(4), pytest.approx(4))


def test_interface_says_why_it_does_not_measure():
    d = pair()
    raw = d.raw()
    source = _seen(raw)[0]
    tilt = d.raw(move=lambda n, p: (p[0], p[1], p[2] + .1 * p[0] * (n > 50)))
    for bad, why in ((raw.replace(b"*KEYWORD\n", b"*KEYWORD LONG=Y\n"), "칸 폭을 넓힌 덱"), (raw.replace(b"*NODE\n", b"*NODE+\n"), "칸 폭을 넓힌 덱"),
                     (raw.replace(b"*END", b"*INCLUDE\nmore.k\n*END"), "인클루드로 나뉜 덱"),
                     (raw.replace(b"*ELEMENT_SOLID\n", b"*ELEMENT_SHELL\n"), "솔리드만"), (raw.replace(b"*NODE\n", b"*NODE_MERGE\n"), "좌표가"),
                     (raw.replace(b"       1               1", b"1,1", 1), "고정 폭")):
        with pytest.raises(NotEvaluated, match=why):
            _seen(bad)
    assert _seen(raw.replace(b"*KEYWORD\n", b"*KEYWORD LONG=S\n"))[1]["tied"] == 9    # 표준 폭으로 읽는다는 뜻이다
    with pytest.raises(NotEvaluated, match="나란하지 않습니다"):
        _seen(tilt, source)
    far = 1e6    # 원점에서 먼 좌표에서도 작은 겹침을 잃지 않는다
    unit = [(far, far), (far+1, far), (far+1, far+1), (far, far+1)]
    assert tied_faces.overlap([(x+.9999, y+.9999) for x, y in unit], unit) == pytest.approx(1e-8, rel=1e-3)
    assert tied_faces.overlap([(x+1, y) for x, y in unit], unit) == 0


# ── 더 나은 자리 ─────────────────────────────────────────────────────────


def test_search_moves_no_farther_than_it_needs():
    d = pair()
    source = _seen(d.raw())[0]
    assert tied_pose.search(source, rotate=False) is None    # 벗어난 절점이 없다
    away = _seen(d.raw(move=lambda n, p: (p[0] + 1.5 * (n > 50), p[1] - 1.25 * (n > 50), p[2])), source)[0]
    pose = tied_pose.search(away, rotate=False)
    assert pose["offset_mm"] == [-.5, .25, 0] and pose["outside"] == [] and pose["max_gap_mm"] == 0 and pose["turn_deg"] == 0
    assert pose["max_shift_mm"] == pytest.approx((.5**2 + .25**2) ** .5) and pose["budget_reached"] is False
    with pytest.raises(NotEvaluated, match="커서"):
        tied_pose.search(away, rotate=False, steps=1000)


def test_search_turns_when_moving_is_not_enough():
    turn, half = radians(31), [(-1.6, -1.1), (1.6, -1.1), (1.6, 1.1), (-1.6, 1.1)]    # 31° 기운 직사각형 — 옮기기만 해서는 담지 못한다
    deck = {"faces": {1: {"nids": [1, 2, 3, 4], "xy": [(x*cos(turn) - y*sin(turn), x*sin(turn) + y*cos(turn)) for x, y in half]}},
            "nodes": {n: {"xyz": (x, y, 0.)} for n, (x, y) in enumerate([(-1.5, -1), (1.5, -1), (1.5, 1), (-1.5, 1)], 1)}}
    assert len((tied_pose.search(deck, rotate=False) or {"outside": [1]})["outside"]) > 0
    pose = tied_pose.search(deck, rotate=True)
    assert pose["outside"] == [] and 20 < pose["turn_deg"] < 32 and pose["max_gap_mm"] == 0


def test_a_small_block_on_a_large_plate():
    """판이 커도 블록 언저리만 견준다 — 요소마다 끊긴 곧은 변은 하나로 이어 찾는다."""
    d = Deck()
    d.box(2, 0, 0, 0, 170, 170)
    d.box(1, 2.25, 2.25, 1, 20, 20)
    raw = d.raw()
    source, row = _seen(raw)
    assert (row["nodes"], row["tied"]) == (441, 441) and row["overlap_mm2"] == pytest.approx(400) and len(source["faces"]) < 2000
    away = tied_faces.interface(raw, 1, [2], source, {1: [1, 0, 0, -5, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]})
    pose = tied_pose.search(away, rotate=False, steps=10_000_000)
    assert pose["outside"] == [] and pose["offset_mm"][0] == pytest.approx(2.75, abs=.02) and pose["offset_mm"][1:] == [0, 0]


def test_straight_edges_join_and_corners_stay():
    lines = lambda raw: tied_pose._boundary(_seen(raw)[0]["faces"].values())
    assert len(lines(pair().raw())) == 4 and len(lines(pair(skip={(1, 1)}).raw())) == 8
    bent = pair().raw(move=lambda n, p: (p[0], p[1] - .001, p[2]) if p[:2] == (2, 0) else p)       # 곧은 변 가운데가 0.001 mm 나왔다
    assert sorted(round(a[4]**2 + a[5]**2, 3) for a in lines(bent)) == [1, 1, 1, 1, 16, 16, 16]


@pytest.mark.parametrize("x, y", [(.3, -.3), (1., 0.), (.7771, 12.25)])
def test_a_deck_moved_as_a_whole_changes_nothing(x, y):
    source = _seen(pair().raw())[0]
    _, row = _seen(pair().raw(move=lambda n, p: (p[0] + x, p[1] + y, p[2])), source)
    assert (row["moved"], row["lost"], row["tied"]) == ([], [], 9)
