#!/usr/bin/env python3
# 그대로 둔 안과 이웃을 따라 옮긴 안의 절점 자리를 덱에서 다시 세고, TIED 로 묶일 자리를 surfmesh 겉면 · 삼각형 거리로 맞춰 본다.
from hashlib import sha256
import json
from math import cos, dist, radians, sin
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from test_apply_carryover_plan import add_before_end, pid_nodes, read_deck
from test_carryover_rebind import pt_tri
from test_set_add_resolution import contact
from test_stepforge_revision import DATA, SOURCE
from test_surfmesh import go

TOOL = Path(__file__).resolve().parents[1] / "revision_candidate.py"
CARD = contact("PID8-PID3", 8, 3, 3, 3, tied=True, cid=801)


def area(poly):
    return abs(sum(x*v - y*u for (x, y), (u, v) in zip(poly, poly[1:] + poly[:1]))) / 2


def clip(poly, axis, bound, sign):
    # 직사각형 한 변의 안쪽만 남기고 이 변을 가로지르는 선분은 교점에서 자른다.
    out = []
    for a, b in zip(poly, poly[1:] + poly[:1]):
        da, db = sign * (a[axis] - bound), sign * (b[axis] - bound)
        if (da >= 0) != (db >= 0):
            out.append(tuple(x + (y-x)*da/(da-db) for x, y in zip(a, b)))
        if db >= 0:
            out.append(b)
    return out


def covered(xyz, elems):
    """브래킷 윗면(z = 4)이 질량의 직사각형 밑면을 덮는 넓이 — 도구와 다른 차례(면을 직사각형으로 자른다)로 센다."""
    faces = {3: [], 8: []}
    for pid, ns in elems.values():
        if pid in faces:
            poly = [xyz[n][:2] for n in ns if xyz[n][2] == 4]
            if poly:
                assert len(poly) == 4
                faces[pid].append(poly)
    assert (len(faces[3]), len(faces[8])) == (50, 12)
    xs, ys = zip(*{p for face in faces[8] for p in face})
    assert abs(sum(map(area, faces[8])) - 6) < 1e-8 and (max(xs)-min(xs)) * (max(ys)-min(ys)) == 6
    total = 0.
    for poly in faces[3]:
        for axis, values in enumerate((xs, ys)):
            poly = clip(clip(poly, axis, min(values), 1), axis, max(values), -1)
        total += area(poly)
    return total


def check_decks(source, keep, follow):
    """좌표 칸 말고는 원본과 바이트가 같고, 유지안은 PID 2 · 3 만, 추종안은 PID 8 까지 계획대로 옮겼다."""
    original, elems, *cards = read_deck(source)
    ids = pid_nodes(elems)
    assert [len(ids[p]) for p in (2, 3, 8)] == [178, 204, 38]
    assert all(not ids[8] & ns for p, ns in ids.items() if p != 8)
    lines = source.read_bytes().splitlines(True)
    start = lines.index(b"*NODE\n") + 2
    for path, moving in ((keep, ids[2] | ids[3]), (follow, ids[2] | ids[3] | ids[8])):
        nodes, elements, *other = read_deck(path)
        assert elements == elems and other == cards and nodes.keys() == original.keys()
        assert {n for n in nodes if nodes[n][1] != original[n][1]} == moving
        raw = path.read_bytes().splitlines(True)
        for n in moving:
            x, y, z = original[n][1]
            if n in ids[2]:
                y = {15.5: 15.4, 16.5: 16.6}[y]
            else:
                x += .5
            assert dist(nodes[n][1], (x, y, z)) < 1e-8, n
            i = start + n - 1
            raw[i] = raw[i][:8] + lines[i][8:56] + raw[i][56:]
        assert raw == lines


def check_faces(binary, work, label, deck, detail, counts):
    """절점마다 묶일 면과 거리 — 겉면 삼각형(surfmesh)까지의 거리로 다시 센다."""
    nodes, elems, *_ = read_deck(deck)
    xyz = {n: row[1] for n, row in nodes.items()}
    rc, log, mesh, data = go(binary, work, label, deck.read_text(), pids="[3, 8]")
    assert rc == 0, log
    triangles, own = {}, {}
    for part in mesh["parts"]:
        first, pid = part["first_triangle"], part["pid"]
        for t in range(first, first + part["triangle_count"]):
            ns = [data["nids"][i] for i in data["idx"][3*t:3*t+3]]
            if all(xyz[n][2] == 4 for n in ns):    # 번호만 겉면에서 가져오고 좌표는 덱의 자리수로 본다
                e = str(data["eids"][t])
                own.setdefault(pid, {}).setdefault(e, set()).update(ns)
                if pid == 3:
                    triangles.setdefault(e, []).append([xyz[n] for n in ns])
    assert own[3] == {e: set(f["nids"]) for e, f in detail["faces"].items()} and own[8].keys() == detail["own"].keys()
    assert (len(triangles), len(detail["own"]), len(detail["nodes"])) == (50, 12, 19)
    outside, worst = [], 0.
    for n, row in detail["nodes"].items():
        gaps = {e: min(pt_tri(xyz[int(n)], *tri) for tri in ts) for e, ts in triangles.items()}
        assert list(xyz[int(n)]) == row["xyz"] and set(map(str, row["faces"])) == {e for e, d in gaps.items() if d < 1e-8}
        assert abs(row["gap_mm"] - min(gaps.values())) < 1e-8
        if min(gaps.values()) >= 1e-8:
            outside.append(int(n))
        worst = max(worst, min(gaps.values()))
    assert counts["outside"] == outside and counts["tied"] == 19 - len(outside) and abs(counts["max_gap_mm"] - worst) < 1e-8
    assert abs(counts["overlap_mm2"] - covered(xyz, elems)) < 1e-6 and abs(counts["footprint_mm2"] - 6) < 1e-8


def verify(binary, work):
    def run(name, card="", *options, follow=(8, 3), plan=None, model=None, expected=0):
        """합성 개정 하나를 새 폴더에 두고 돌린다 — 입력은 끝까지 그대로다."""
        folder = shutil.copytree(DATA / "minor", work / name)
        (folder / "deck.k").write_bytes(model(SOURCE.read_bytes()) if model else SOURCE.read_bytes())
        if plan:
            data = json.loads((folder / "plan.json").read_bytes())
            plan({p["pid"]: p for p in data["parts"]}, data)
            (folder / "plan.json").write_text(json.dumps(data, ensure_ascii=False))
        add_before_end(str(folder), card)
        inputs = {p: p.read_bytes() for p in folder.iterdir()}
        proc = subprocess.run([sys.executable, "-B", TOOL, binary, folder / "deck.k", folder / "plan.json", work / "runs",
                               "--compare-follow", *map(str, follow), *options], capture_output=True, text=True)
        assert proc.returncode == expected, (name, proc.stdout, proc.stderr)
        root = Path(proc.stdout.strip()).parent
        summary = json.loads((root / "summary.json").read_bytes())
        assert all(p.read_bytes() == raw for p, raw in inputs.items()) and summary["solver_submitted"] is False
        assert ("error" in summary) == ("follow" not in summary["runs"] or summary["runs"]["follow"]["status"] != "candidate"), summary.get("error")
        decks = {"source": folder / "deck.k"}
        for mode, result in summary["runs"].items():
            if result["status"] == "candidate":
                decks[mode] = root / result["candidate"]
                assert sha256(decks[mode].read_bytes()).hexdigest() == result["sha256_out"] and result["strict_rc"] == 0
                assert [r["pid"] for r in result["review"]] == [8]    # 옮긴 안도 검토가 끝난 것이 아니다
        return root, summary, decks

    # 1. 따라 옮긴 안 — 같은 이월 명령으로 만들고, 부착 검토는 그대로 남는다
    root, summary, decks = run("plain")
    check_decks(*decks.values())
    moved = summary["runs"]["follow"]
    assert "tied_faces" not in summary and moved["review"][0]["with"] == [3] and moved["touches_changed"] == []
    assert moved["moved"] == dict(pid=8, leader_pid=3, translation_mm=[.5, 0, 0], rotation_deg=0, nodes=38, max_move_mm=.5)
    bundle = root / "follow/bundle"
    assert (bundle / "field_2.bin").read_bytes() == (DATA / "minor/field_2.bin").read_bytes()
    report = json.loads((root / "follow/apply.json").read_bytes())
    assert report["plan"]["sha256"] == moved["plan"]["sha256"] == sha256((bundle / "plan.json").read_bytes()).hexdigest()
    row, before = ({p["pid"]: p for p in json.loads(p.read_bytes())["parts"]} for p in (bundle / "plan.json", work / "plain/plan.json"))
    assert {k: v for k, v in row.items() if k != 8} == {k: v for k, v in before.items() if k != 8}
    print("추종안 · PID 8 의 38 절점만 유지안과 다르고 브래킷과 같은 만큼 옮겼다")

    # 2. 묶일 자리 — 원본 · 유지 · 추종 · 더 옮긴 안을 따로 센 값과 맞춘다
    root, summary, tied = run("tied", CARD, "--compare-unrotated", "--compare-optimized")
    for mode, path in decks.items():
        assert tied[mode].read_bytes() == path.read_bytes().replace(b"*END", CARD.encode() + b"*END")
    report = summary["tied_faces"]
    assert (report["status"], report["notes"], report["solver_verified"]) == ("defined", [], False)
    assert report["ties"] == [dict(contact=801, type="TIED_SURFACE_TO_SURFACE", slave=[8], master=[3])]
    faces = json.loads((root / "tied-faces/faces.json").read_bytes())
    assert faces.keys() == report["decks"].keys() == {"source", "default", "follow", "unrotated", "optimized"}
    for mode, detail in faces.items():
        check_faces(binary, str(work), mode, tied[mode], detail, report["decks"][mode])
    rows = report["decks"]
    assert rows["source"]["outside"] == rows["follow"]["outside"] == [3385, 3394]
    assert rows["default"]["outside"] == [3383, 3384, 3385, 3391, 3394] and rows["default"]["lost"] == [3383, 3384, 3391]
    assert (len(rows["default"]["moved"]), rows["follow"]["moved"], rows["follow"]["lost"]) == (13, [], [])
    assert abs(rows["default"]["overlap_mm2"] - 4.71650635) < 1e-6 and abs(rows["follow"]["overlap_mm2"] - 5.5) < 1e-6
    # 더 옮긴 안은 벗어난 절점 수가 같고 가장 멀리 벗어난 거리만 줄었다. 돌려도 나아지지 않아 두 안이 같은 자리다
    best = summary["runs"]["unrotated"]
    assert best["search"]["offset_mm"] == [.625, 0, 0] and best["moved"]["translation_mm"] == [1.125, 0, 0]
    assert rows["unrotated"]["outside"] == [3393, 3394] and abs(rows["unrotated"]["max_gap_mm"] - .347207392) < 1e-7
    assert rows["follow"]["max_gap_mm"] > .4 and tied["unrotated"].read_bytes() == tied["optimized"].read_bytes()
    assert report["fewest_outside"] == "unrotated" and best["search"]["budget_reached"] is False
    before, after = (read_deck(tied[mode])[0] for mode in ("follow", "unrotated"))
    mass = pid_nodes(read_deck(tied["follow"])[1])[8]
    assert {n for n in before if before[n][1] != after[n][1]} == mass
    assert all(dist(after[n][1], [before[n][1][0] + .625, *before[n][1][1:]]) < 1e-8 for n in mass)
    print("묶일 자리 · 원본 17/19, 유지 14(잃음 3), 추종 17(같은 면), X +0.625 mm 는 17 에 거리만 준다")

    # 3. 돌아가며 옮긴 이웃도 그대로 따른다
    angle, pivot, shift = radians(10), (15., 6.), (.5, .2)
    c, s = cos(angle), sin(angle)
    tx, ty = pivot[0]*(1-c) + pivot[1]*s + shift[0], pivot[1]*(1-c) - pivot[0]*s + shift[1]

    def turn(parts, _data):
        parts[3].update(transform=[c, -s, 0, tx, s, c, 0, ty, 0, 0, 1, 0, 0, 0, 0, 1], translation=[tx, ty, 0], rotation_deg=10.)

    _, summary, decks = run("turned", CARD, "--check-tied-faces", plan=turn)
    before, after = (read_deck(decks[mode])[0] for mode in ("source", "follow"))
    for n in mass:
        x, y, z = before[n][1]
        assert dist(after[n][1], (c*x - s*y + tx, s*x + c*y + ty, z)) < 2e-8, n
    assert summary["tied_faces"]["decks"]["follow"]["moved"] == [] and summary["runs"]["follow"]["moved"]["rotation_deg"] == 10
    assert summary["tied_faces"]["decks"]["default"]["lost"]
    print("10° 돌며 옮긴 브래킷을 따라가면 원본과 같은 면에 놓인다")

    # 4. 재는 방향과 잴 수 없는 까닭
    def seen(name, card, *options, **kw):
        summary = run(name, card, *(options or ("--check-tied-faces",)), **kw)[1]
        return summary["tied_faces"], summary["runs"]

    report, _ = seen("reverse", contact("reversed", 3, 8, 3, 3, tied=True))    # 브래킷이 종속 — 그 윗면 절점으로 센다
    assert report["decks"]["follow"]["lost"] == [] and report["decks"]["source"]["tied"] == report["decks"]["follow"]["tied"] > 0
    report, runs = seen("reverse-search", contact("reversed", 3, 8, 3, 3, tied=True), "--compare-unrotated", expected=1)
    assert runs["unrotated"]["status"] == "not_evaluated" and "기준" in runs["unrotated"]["reason"] and report["decks"]
    sets = "*SET_PART_LIST\n        18\n         8\n"
    report, _ = seen("set", sets + contact("set", 18, 3, 2, 3, tied=True))
    assert report["status"] == "defined" and report["decks"]["default"]["lost"] == [3383, 3384, 3391]
    report, _ = seen("spot", CARD + "*CONSTRAINED_SPOTWELD\n      2423      3384       0.0       0.0\n")
    assert report["decks"] and any("spotweld_constraint" in n for n in report["notes"]), report["notes"]
    for name, card, word in (("none", "", "찾지 못했습니다"), ("automatic", contact("TIED", 8, 3, 3, 3), "찾지 못했습니다"),
                             ("other", contact("A", 8, 2, 3, 3, tied=True), "찾지 못했습니다"),
                             ("two", CARD + contact("B", 3, 8, 3, 3, tied=True, cid=2), "2개라")):
        report, runs = seen(name, card)
        assert "decks" not in report and word in report["not_evaluated"], (name, report)
        assert runs["follow"]["status"] == "candidate"
    _, runs = seen("none-search", "", "--compare-unrotated", expected=1)
    assert runs["unrotated"] == dict(status="not_evaluated", reason=runs["unrotated"]["reason"]) and runs["follow"]["status"] == "candidate"

    def lift(height):
        def apply(raw):
            lines = raw.decode().splitlines(True)
            start = lines.index("*NODE\n") + 2
            for n in mass:
                i = start + n - 1
                lines[i] = lines[i][:40] + "%16.9e" % (float(lines[i][40:56]) + height) + lines[i][56:]
            return "".join(lines).encode()
        return apply

    report, _ = seen("near", CARD, model=lift(.02))    # 면 대각선의 5 % 안 — 떠 있어도 묶인다
    assert report["decks"]["default"]["lost"] == [3383, 3384, 3391]
    report, _ = seen("far", CARD, model=lift(.1))
    assert "묶일 거리 안에" in report["not_evaluated"]
    print("종속 · 기준이 뒤집힌 접촉, 파트 세트, 5 % 안의 틈은 재고 그 밖은 까닭을 적는다")

    # 5. 따라갈 이동이 없으면 유지안만 남는다. 상대가 여럿이면 고른 상대를 따른다
    def both(parts, _data):
        parts[8]["touches_changed"] = [3, 2]

    for name, follow, word in (("morph", (8, 2), "따라갈 이동이 없습니다"), ("stranger", (8, 1), "상대가 아닙니다"), ("cad", (7, 3), "덱 전용 부품이 아닙니다")):
        root, summary, _ = run(name, "", follow=follow, plan=both, expected=1)
        assert word in summary["error"] and set(summary["runs"]) == {"default"} and not (root / "follow").exists(), summary["error"]
    assert run("both", plan=both)[2]["follow"].read_bytes() == run("retry")[2]["follow"].read_bytes()
    print("고른 상대만 따른다 · 변형된 이웃 · 상대가 아닌 부품 · CAD 부품은 까닭을 적고 유지안을 남긴다")


if __name__ == "__main__":
    if not __debug__:
        sys.exit("검증에는 Python 최적화 옵션을 끈다")
    with tempfile.TemporaryDirectory() as folder:
        verify(Path(sys.argv[1]).resolve(), Path(folder))
