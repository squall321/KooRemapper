# meshtables — 덱의 절점 · 요소 · 세트 멤버를 줄로 내는 표를 작은 덱의 손으로 적은 답과 맞춘다(플랫폼의 덱 표 OData 가 읽는다)
"""`meshtables` 의 계약 (2026-12-22 · deck-odata-1222).

  덱은 솔버 내보내기의 가운데 모델이 읽지만 표는 「덱에 적힌 그대로」 다. 못 박는 것
    · 요소의 절점은 카드의 칸 차례 — 축퇴 쐐기도 접지 않고 shape 만 접은 꼴 · 10 절점 사면체의 어긋난 중간절점도 바로잡지 않는다
    · 내보내기가 버리는 요소(접지 못한 꼴 · 정의되지 않은 절점)도 줄이 있다 · 유리의 같은 자리 절점을 합치지 않는다
    · 솔리드 1 과 셸 1 처럼 족을 건너 같은 번호 · 셸의 두께 칸 · 보의 셋째 절점 · 질량 · TC RC
    · 세트는 푼 멤버(ADD · GENERATE · 요소 세트) · 못 푼 세트는 줄이 없고 notes 가 말한다 · 멤버 수는 decktables 의 n_members 와 같다
    · 담지 못한 것은 notes 에 · 못 찾은 인클루드 · & 는 rc 1 이고 파일이 없다 · 좌표는 덱의 값 그대로 되읽힌다
    · LONG=Y 덱 · 인클루드 안의 카드 · 첫 *END 뒤는 없다

usage: test_mesh_tables.py <KooRemapper 바이너리>
"""
import json
import os
import subprocess
import sys
import tempfile

FAILS = []


def check(name, cond, detail=""):
    print("  %-96s %s" % (name[:96], "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s — %s" % (name, detail))


def f8(*v):
    return "".join("%8s" % x for x in v)


def f10(*v):
    return "".join("%10s" % x for x in v)


def node(i, x, y, z, *fix, w=8):
    return ("%" + str(w) + "d%16s%16s%16s") % (i, x, y, z) + "".join("%8d" % v for v in fix)


NODES = [(1, 0, 0, 0), (2, 1, 0, 0), (3, 1, 1, 0), (4, 0, 1, 0), (5, 0, 0, 1), (6, 1, 0, 1), (7, 1, 1, 1), (8, 0, 1, 1),
         (11, 0.1, -1.2345678901, 3.0e-7), (12, 1, 0, 0),                  # 12 는 2 와 같은 자리(유리)
         (21, 0, 0, 5), (22, 1, 0, 5), (23, 0, 1, 5), (24, 0, 0, 6),       # 10 절점 사면체의 코너
         (25, 0.5, 0, 5), (26, 0.5, 0.5, 5), (27, 0, 0.5, 5), (28, 0, 0, 5.5), (29, 0.5, 0, 5.5), (30, 0, 0.5, 5.5)]
DECK = ["*KEYWORD", "*NODE"] + [node(*n) for n in NODES[:8]] + [node(*NODES[8], 3, 7), node(*NODES[9], 1, 0)] + [node(*n) for n in NODES[10:]] + [
    "*ELEMENT_SOLID", f8(1, 1, 1, 2, 3, 4, 5, 6, 7, 8), f8(2, 1, 1, 2, 3, 4, 5, 5, 8, 8),        # 둘째는 접은 쐐기
    f8(3, 1, 1, 2, 3, 3, 3, 3, 3, 3), f8(4, 1, 12, 3, 4, 5, 6, 7, 8, 999),                       # 납작한 꼴 · 없는 절점
    "*ELEMENT_SOLID", f8(5, 5), f8(21, 22, 23, 24, 25, 26, 27, 28, 29, 30),                      # 중간절점이 1-4 · 2-4 · 3-4 차례(매뉴얼과 다르다)
    "*ELEMENT_SHELL_THICKNESS", f8(1, 2, 5, 6, 7, 8), "%16s%16s%16s%16s" % (0.5, 0.5, 0.25, 0.5),
    "*ELEMENT_SHELL", f8(2, 2, 5, 6, 7, 7), f8(3, 2, 21, 22, 26, 27, 25, 23, 30, 28),               # 둘째는 여덟 절점
    "*ELEMENT_SHELL_COMPOSITE", f8(4, 2, 1, 2, 3, 4), f10(1, 0.1, 0, "", 1, 0.2, 90),            # 층의 합은 요소 카드의 두께 칸이 아니다
    "*ELEMENT_BEAM", f8(1, 3, 1, 5, 2), "*ELEMENT_MASS", f8(7, 8) + "%16s" % 0.125, "*ELEMENT_DISCRETE", f8(1, 4, 3, 0),
    "*ELEMENT_SPH", f8(8, 6) + "%16s" % 1.0,
    "*PART", "a", f10(1, 1, 1), "*PART", "b", f10(2, 2, 1), "*PART", "c", f10(3, 3, 1), "*PART", "d", f10(4, 4, 1), "*PART", "e", f10(5, 5, 1), "*PART", "없는 요소", f10(40, 2, 1),
    "*SECTION_SOLID", f10(1, 1), f10(5, 16), "*SECTION_SHELL", f10(2, 2), f10(1, 1, 1, 1), "*MAT_ELASTIC_PERI", f10(1, 1, 1, 0.3),
    "*SET_NODE_LIST", f10(1), f10(7, 3, 5, 3), "*SET_NODE_LIST_GENERATE", f10(2), f10(6, 12), "*SET_NODE_ADD", f10(3), f10(1, 2),
    "*SET_PART_LIST_GENERATE", f10(1), f10(1, 40), "*SET_SHELL_LIST_GENERATE", f10(1), f10(1, 9), "*SET_SOLID", f10(1), f10(4),
    "*SET_SEGMENT", f10(9), f10(1, 2, 3, 4), f10(5, 6, 7, 7), "*SET_NODE_ADD", f10(4), f10(1, 77), "*SET_MULTI-MATERIAL_GROUP_LIST", f10(1), f10(1, 2),
    "*INCLUDE", "more.k", "*END", "*NODE", node(99, 9, 9, 9)]
MORE = ["*KEYWORD", "*NODE", node(50, 5, 5, 5), "*SET_NODE_LIST", f10(50), f10(50), "*END", "*NODE", node(98, 9, 9, 9)]


def run(binary, d, deck, name="m.k", op="meshtables", output="o"):
    with open(os.path.join(d, name), "w", encoding="utf-8") as f:
        f.write("\n".join(deck) + "\n")
    with open(os.path.join(d, "t.yaml"), "w") as f:
        f.write("model: %s\noutput: %s\n" % (name, output))
    p = subprocess.run([binary, op, os.path.join(d, "t.yaml")], capture_output=True, text=True, timeout=120, errors="replace")
    return p.returncode, p.stdout + p.stderr


def table(d, name, output="o"):
    """TSV → 줄마다 {칸: 글자}. 빈 칸은 뺀다."""
    with open(os.path.join(d, "%s_%s.tsv" % (output, name)), encoding="utf-8") as f:
        head, *rows = f.read().split("\n")[:-1]
    cols = head.split("\t")
    out = []
    for r in rows:
        v = r.split("\t")
        assert len(v) == len(cols), (name, r)
        out.append({c: x for c, x in zip(cols, v) if x})
    return out


def nodes_of(e):
    return [int(e.get("n%d" % k, 0)) for k in range(1, 21) if any(e.get("n%d" % j) for j in range(k, 21))]


def main():
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="meshtables_")
    with open(os.path.join(d, "more.k"), "w", encoding="utf-8") as f:
        f.write("\n".join(MORE) + "\n")
    rc, out = run(binary, d, DECK)
    check("rc 0", rc == 0, out[-600:])
    if rc:
        return 1
    js = json.load(open(os.path.join(d, "o_meshtables.json"), encoding="utf-8"))

    nodes = {int(r["nid"]): r for r in table(d, "nodes")}
    check("절점 — 인클루드 안까지 · 첫 *END 뒤는 없다", sorted(nodes) == sorted([n[0] for n in NODES] + [50]), sorted(nodes))
    check("좌표가 덱의 값 그대로 되읽힌다", all((float(nodes[i]["x"]), float(nodes[i]["y"]), float(nodes[i]["z"])) == (x, y, z) for i, x, y, z in NODES))
    check("TC · RC 는 0 이 아닌 것만", {i: (r.get("tc"), r.get("rc")) for i, r in nodes.items() if "tc" in r or "rc" in r} == {11: ("3", "7"), 12: ("1", None)})

    el = table(d, "elements")
    got = [(r["type"], int(r["eid"]), int(r.get("pid", 0)), r["shape"], nodes_of(r)) for r in el]
    want = [("SOLID", 1, 1, "hex8", [1, 2, 3, 4, 5, 6, 7, 8]), ("SOLID", 2, 1, "wedge6", [1, 2, 3, 4, 5, 5, 8, 8]),
            ("SOLID", 3, 1, "other", [1, 2, 3, 3, 3, 3, 3, 3]), ("SOLID", 4, 1, "hex8", [12, 3, 4, 5, 6, 7, 8, 999]),
            ("SOLID", 5, 5, "tet10", [21, 22, 23, 24, 25, 26, 27, 28, 29, 30]),
            ("SHELL", 1, 2, "quad4", [5, 6, 7, 8]), ("SHELL", 2, 2, "tri3", [5, 6, 7, 7]), ("SHELL", 3, 2, "quad8", [21, 22, 26, 27, 25, 23, 30, 28]),
            ("SHELL", 4, 2, "quad4", [1, 2, 3, 4]),
            ("BEAM", 1, 3, "line2", [1, 5, 2]), ("MASS", 7, 0, "point1", [8]), ("DISCRETE", 1, 4, "line2", [3])]
    check("요소 — 덱의 카드 차례와 칸 그대로(접지 못한 꼴 · 없는 절점도 남는다)", got == want, got)
    check("row 는 1부터 이어진다", [int(r["row"]) for r in el] == list(range(1, len(el) + 1)))
    thick = {(r["type"], int(r["eid"])): [float(r["thic%d" % k]) for k in range(1, 5)] for r in el if "thic1" in r}
    check("셸 두께 칸은 적힌 요소만", thick == {("SHELL", 1): [0.5, 0.5, 0.25, 0.5]}, thick)
    check("질량", [(int(r["eid"]), float(r["mass"]), r.get("pid")) for r in el if "mass" in r] == [(7, 0.125, None)])

    mem = table(d, "set_members")
    ids = {}
    for r in mem:
        ids.setdefault((r["type"], int(r["sid"])), []).append(int(r["member"]) if "member" in r else [int(r["n%d" % k]) for k in range(1, 5)])
    check("세트 멤버 — ADD · GENERATE 를 푼 뒤 · 종류마다 따로",
          ids == {("NODE", 1): [3, 5, 7], ("NODE", 2): [6, 7, 8, 11, 12], ("NODE", 3): [3, 5, 6, 7, 8, 11, 12], ("PART", 1): [1, 2, 3, 4, 5, 40],
                  ("SHELL", 1): [1, 2, 3, 4], ("SOLID", 1): [4], ("SEGMENT", 9): [[1, 2, 3, 4], [5, 6, 7, 7]], ("NODE", 4): [3, 5, 7], ("NODE", 50): [50]}, ids)
    check("줄 수가 요지와 같다", (js["format"], js["version"], js["nodes"], js["elements"], js["set_members"]) == ("koorm-mesh-tables", 1, len(nodes), len(el), len(mem)), js)
    text = " | ".join(n["text"] for n in js["notes"])
    check("못 담은 것 — 이 표가 읽지 않는 요소 키워드와 풀면서 뺀 세트(자리와 함께)",
          len(js["notes"]) == 3 and "*ELEMENT_SPH — 이 표가 읽지 않는" in text and "*SET_NODE_ADD" in text and "77" in text and "m.k:" in text and d not in text, js["notes"])

    rc, out = run(binary, d, DECK, op="decktables")
    dt = json.load(open(os.path.join(d, "o_decktables.json"), encoding="utf-8")) if rc == 0 else {"sets": []}
    counts = {(s["type"], s["sid"]): s["n_members"] for s in dt["sets"] if s["n_members"] is not None}
    # 요소 범위 세트(SHELL 1 — _GENERATE)는 이 표만 풀고, 절점 · 파트 · 요소 · 세그먼트가 아닌 세트는 decktables 만 센다(이 표는 notes 로 말한다)
    counts.pop(("MULTI-MATERIAL_GROUP", 1), None)
    check("멤버 수가 decktables 의 n_members 와 같다", counts == {k: len(v) for k, v in ids.items() if k != ("SHELL", 1)}, counts)

    dup = ["*KEYWORD", "*NODE"] + [node(*n) for n in NODES[:8]] + [node(1, 9, 9, 9), "*ELEMENT_SOLID", f8(1, 1, 1, 2, 3, 4, 5, 6, 7, 8), "*ELEMENT_SOLID", f8(1, 2, 8, 7, 6, 5, 4, 3, 2, 1), "*END"]
    rc, out = run(binary, d, dup, output="dup")
    note = " | ".join(n["text"] for n in json.load(open(os.path.join(d, "dup_meshtables.json"), encoding="utf-8"))["notes"]) if rc == 0 else out
    check("겹친 번호 — 하나만 싣고 notes 가 말한다", rc == 0 and len(table(d, "elements", "dup")) == 1 and len(table(d, "nodes", "dup")) == 8 and "겹친 요소 번호" in note
          and "같은 번호의 절점" in note and "1 장" in note and "읽지 않는" not in note, note)

    lost = ["*KEYWORD", "*NODE", node(*NODES[0]), "*SET_NODE_LIST", f10(1), f10(1), "*SET_NODE_LIST", f10(2), f10("&n"), "*END"]
    rc, out = run(binary, d, lost, output="lost")
    note = " | ".join(n["text"] for n in json.load(open(os.path.join(d, "lost_meshtables.json"), encoding="utf-8"))["notes"]) if rc == 0 else out
    check("못 푼 세트 — 줄이 없고 notes 가 말한다", rc == 0 and [r["sid"] for r in table(d, "set_members", "lost")] == ["1"] and "변수 참조" in note, (note, out[-300:]))

    wide = ["*KEYWORD LONG=Y", "*NODE", "%20d%20s%20s%20s%20d%20d" % (123456789, 1.5, 2.5, -3.5, 0, 0), "%20d%20s%20s%20s" % (2, 0, 0, 0),
            "*ELEMENT_MASS", "%20d%20d%20s" % (1, 123456789, 2.5), "*SET_NODE_LIST", "%20d" % 123456, "%20d%20d" % (123456789, 2), "*END"]
    rc, out = run(binary, d, wide, output="long")
    check("LONG=Y — 20 칸 카드", rc == 0 and {int(r["nid"]): float(r["x"]) for r in table(d, "nodes", "long")} == {2: 0.0, 123456789: 1.5}
          and [(int(r["sid"]), int(r["member"])) for r in table(d, "set_members", "long")] == [(123456, 2), (123456, 123456789)], out[-400:])

    h27 = ["*KEYWORD", "*NODE"] + [node(i, i, i * i, 0) for i in range(1, 28)] + ["*ELEMENT_SOLID_H27", f8(1, 1)] + \
          [f8(*range(1, 11)), f8(*range(11, 21)), f8(*range(21, 28))] + ["*END"]
    rc, out = run(binary, d, h27, output="h27")
    row = table(d, "elements", "h27")[0] if rc == 0 else {}
    check("절점이 스물을 넘는 요소 — 앞의 스물과 notes", row.get("shape") == "other" and nodes_of(row) == list(range(1, 21)) and "20 개를 넘는" in out, (row, out[-300:]))

    for name, deck, word in (("못 찾은 인클루드", ["*KEYWORD", "*INCLUDE", "gone.k", "*END"], "gone.k"),
                             ("절점 줄의 &", ["*KEYWORD", "*NODE", f8(1) + "%16s%16s%16s" % ("&x", 0, 0), "*END"], "&")):
        rc, out = run(binary, d, deck, output="bad")
        check("%s — rc 1 이고 파일이 없다" % name, rc == 1 and word in out and not [f for f in os.listdir(d) if f.startswith("bad_")], out[-300:])

    print("\n실패 %d" % len(FAILS))
    for f in FAILS:
        print("  -", f[:900])
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
