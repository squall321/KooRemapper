#!/usr/bin/env python3
# StepForge의 합성 개정 계획에서 부착 검토·구속 거절·선택 재연결을 실제 덱과 대조한다.
"""사용법은 python3 tools/regress/test_stepforge_revision.py <KooRemapper 실행 파일>이다."""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1] / "examples/apply_carryover_plan/deck.k"
DATA = HERE / "data/apply_carryover_plan/stepforge_revision"
SPC = b"""*SET_NODE_LIST
        95
      3103
*BOUNDARY_SPC_SET
        95         0         1         1         1         0         0         0
"""


def read_deck(raw):
    # 이 합성 덱만 읽는다. 재메시 조각의 두 번째 *NODE와 *ELEMENT_SOLID도 포함한다.
    nodes, parts = {}, defaultdict(set)
    card = ""
    for line in raw.decode().splitlines():
        if line.startswith("*"):
            card = line
        elif line.strip() and not line.startswith("$"):
            if card == "*NODE":
                nid = int(line[:8])
                assert nid not in nodes
                nodes[nid] = tuple(float(line[i:i+16]) for i in (8, 24, 40))
            elif card in ("*ELEMENT_SOLID", "*ELEMENT_SHELL"):
                _, pid, *ids = map(int, line.split())
                parts[pid].update(ids)
    assert all(ids <= nodes.keys() for ids in parts.values())
    return nodes, parts


def verify(binary, work):
    base = SOURCE.read_bytes()
    assert base.endswith(b"*END\n")
    (work / "revA.k").write_bytes(base)
    (work / "revA-spc.k").write_bytes(base[:-5] + SPC + b"*END\n")
    for name in ("minor", "shallow-spc"):
        shutil.copytree(DATA / name, work / name)
    original = {p: p.read_bytes() for p in work.rglob("*") if p.is_file()}

    def run(*args, expected=0):
        p = subprocess.run([binary, *args], cwd=work, capture_output=True, text=True)
        assert p.returncode == expected, (p.stdout, p.stderr)

    def apply(name, output, *, geometric=False, refused=False):
        model = "revA.k" if name == "minor" else "revA-spc.k"
        cfg = f"model: {model}\nplan: {name}/plan.json\noutput: {output}\nreport: report.json\n"
        (work / "job.yaml").write_text(cfg + ("rebind: geometric\n" if geometric else ""))
        run("apply_carryover_plan", "job.yaml", expected=int(refused))
        r = json.loads((work / "report.json").read_bytes())
        assert r["plan"]["sha256"] == sha256(original[work / name / "plan.json"]).hexdigest()
        assert r["policy"]["rebind"] == ("geometric" if geometric else "refuse")
        assert r["deck"]["sha256_in"] == sha256(original[work / model]).hexdigest()
        assert r["ok"] is r["output_written"] is (not refused)
        if refused:
            assert r["deck"]["sha256_out"] is None and not r["rebind"]
            problem, = r["problems"]
            assert (problem["kind"], problem["pid"]) == ("node_ref", 6)
            assert "*SET_NODE_LIST" in problem["detail"] and "3103" in problem["detail"]
        else:
            assert r["deck"]["sha256_out"] == sha256((work / output).read_bytes()).hexdigest()
            run("info", "--strict", output)
        return r

    r = apply("minor", "minor.k")
    assert r["ok"] and not r["warnings"] and all(p["action"] != "review" for p in r["parts"])
    assert r["touches_changed"] == [{"pid": 8, "with": [3]}]
    minor = (work / "minor.k").read_bytes()
    assert base.partition(b"*ELEMENT_SOLID")[2] == minor.partition(b"*ELEMENT_SOLID")[2]
    before, parts = read_deck(base)
    after, _ = read_deck(minor)
    assert len(before) == 3420 and before.keys() == after.keys()
    assert (len(parts[2]), len(parts[3])) == (178, 204) and not parts[2] & parts[3]
    for nid, (x, y, z) in before.items():
        if nid in parts[2]:
            y = {15.5: 15.4, 16.5: 16.6}[y]
        if nid in parts[3]:
            x += .5
        assert all(abs(want - got) < 1e-8 for want, got in zip((x, y, z), after[nid])), nid
    assert {n for n in before if before[n] != after[n]} == parts[2] | parts[3]
    apply("minor", "minor.k")
    assert (work / "minor.k").read_bytes() == minor
    print("개정 덱 반복 일치 · 382/3420 이동 · 부착 검토 PID 8 ↔ 3")

    # 직전 실행의 정상 덱이 남아 있어도 같은 경로로 시도한 이번 실행은 산출이 없다.
    apply("shallow-spc", "minor.k", refused=True)
    assert (work / "minor.k").read_bytes() == minor
    apply("shallow-spc", "refused.k", refused=True)
    assert not (work / "refused.k").exists()
    print("기본 거절 node_ref · 이전 출력 보존 · 새 출력 없음")

    r = apply("shallow-spc", "linked.k", geometric=True)
    link, = r["rebind"]
    assert (link["kind"], link["pid"], link["id"], link["before"], link["after"]) == ("node_set", 6, 95, 1, 1)
    assert link["isolated_max_mm"] == 0 and link["refused"] == []
    linked = (work / "linked.k").read_bytes()
    nodes, new_parts = read_deck(linked)
    assert 3103 not in nodes and 3421 in new_parts[6]
    assert nodes[3421] == before[3103] == (20., 10., 2.)
    assert linked.count(b"*SET_NODE_LIST") == linked.count(b"*BOUNDARY_SPC_SET") == 1
    assert SPC.replace(b"3103", b"3421") in linked
    assert all(p.read_bytes() == raw for p, raw in original.items())
    print("선택 재연결 · 세트 95의 3103 → 3421 · 좌표·구속값과 원본 유지")


if __name__ == "__main__":
    if not __debug__:
        sys.exit("검증에는 Python 최적화 옵션을 끈다")
    with tempfile.TemporaryDirectory() as folder:
        verify(Path(sys.argv[1]).resolve(), Path(folder))
