#!/usr/bin/env python3
# 합성 개정 두 번(A → B → C)을 후보 덱으로 이어, 단계마다의 이동 · 부착 검토와 엉뚱한 덱 · 동반 파일을 거절하는지 대조한다.
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from test_stepforge_revision import DATA, SOURCE, SPC, read_deck

TOOL = Path(__file__).resolve().parents[1] / "revision_candidate.py"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def check_decks(paths, constrained):
    """좌표 칸 말고는 세 덱의 바이트가 같고, 두 단계의 이동이 계획대로 쌓였다."""
    raws = [p.read_bytes() for p in paths]
    for lines in zip(*(raw.splitlines(True) for raw in raws), strict=True):
        assert len({line[:8] + line[56:] for line in lines}) == 1
        assert len(set(lines)) == 1 or lines[0][:8].strip().isdigit()
    before, parts = read_deck(raws[0])
    middle, after = (read_deck(raw)[0] for raw in raws[1:])
    for nid, (x, y, z) in before.items():
        if nid in parts[3]:
            x += .5
        by, cy = {15.5: (15.4, 15.35), 16.5: (16.6, 16.65)}[y] if nid in parts[2] else (y, y)
        for got, want in ((middle[nid], (x, by, z)), (after[nid], (x, cy, z))):
            assert all(abs(u - v) < 1e-8 for u, v in zip(got, want)), (nid, got, want)
    assert {n for n in before if middle[n] != after[n]} == parts[2]
    assert {n for n in before if before[n] != after[n]} == parts[2] | parts[3]
    assert all(raw.count(SPC) == int(constrained) for raw in raws)


def verify(binary, work):
    ab, bc = work / "ab", work / "bc"
    for stage in (ab, bc):
        shutil.copytree(DATA / "minor-chain" / stage.name, stage)
    shutil.copyfile(DATA / "minor/field_2.bin", ab / "field_2.bin")    # 첫 단계 변위장은 minor 사례와 같다
    a = Path(shutil.copyfile(SOURCE, ab / "deck.k"))
    first, second = (read(s / "plan.json") for s in (ab, bc))
    assert first["cad"]["new"] == second["cad"]["old"] and first["files"] != second["files"]
    protected = {p: digest(p) for p in work.rglob("*") if p.is_file()}

    def run(model, stage, *options, problem=None):
        proc = subprocess.run([sys.executable, "-B", "-S", TOOL, binary, model, stage / "plan.json", work / "runs", *options],
                              capture_output=True, text=True)
        assert proc.returncode == int(bool(problem)), (proc.stdout, proc.stderr)
        path = Path(proc.stdout.strip())
        summary = read(path)
        result = summary["runs"]["default"]
        assert "error" not in summary and summary["source"]["sha256"] == digest(model)
        protected.update({p: digest(p) for p in path.parent.rglob("*") if p.is_file()})
        if problem:
            assert result["status"] == "refused" and problem in {p["kind"] for p in result["problems"]}
            assert result["candidate"] is result["matches_reference"] is None and not list(path.parent.rglob("*.k"))
            return None
        assert result["status"] == "candidate" and not result["warnings"] and not result["strict_warnings"]
        return path.parent / result["candidate"], result

    b, result = run(a, ab, "--compare-follow", "8", "3")
    assert digest(b) == second["deck"]["sha256"]
    assert {p["pid"]: p["nodes_moved"] for p in result["changes"]} == {2: 178, 3: 204}
    assert result["touches_changed"] == [{"pid": 8, "with": [3]}]
    c, result = run(b, bc)
    assert {p["pid"]: p["nodes_moved"] for p in result["changes"]} == {2: 178} and result["touches_changed"] == []
    check_decks((a, b, c), False)
    print("이동 A→B 382, B→C 178 / 3420 · 부착 검토는 A→B 의 PID 8 ↔ 3 하나 — B→C 의 계획에는 다시 나오지 않는다")

    # 이전 C 를 대조 대상으로 주어도, 거절된 실행의 산출로 쓰지 않는다
    for wrong in (a, b.parents[1] / "follow/candidate.k", c):
        run(wrong, bc, "--reference", c, problem="deck_sha")
    bad = work / "mixed"
    bad.mkdir()
    shutil.copyfile(bc / "plan.json", bad / "plan.json")
    run(b, bad, "--reference", c, problem="file_missing")
    shutil.copyfile(ab / "field_2.bin", bad / "field_2.bin")
    run(b, bad, "--reference", c, problem="file_mismatch")
    again, result = run(a, ab, "--reference", b)
    assert result["matches_reference"] is True
    assert run(again, bc, "--reference", c)[1]["matches_reference"] is True
    print("원본 · 추종안 · 이전 C 와 빠진 · 섞인 변위장은 거절 · 두 단계 재실행 바이트 일치")

    # 구속을 더한 덱 — 단계마다 계획의 덱 지문을 다시 박는다
    decks = [work / "constrained.k"]
    decks[0].write_bytes(a.read_bytes()[:-5] + SPC + b"*END\n")
    for stage in (ab, bc):
        folder = Path(shutil.copytree(stage, work / ("spc-" + stage.name)))
        plan = read(folder / "plan.json")
        plan["deck"]["sha256"] = digest(decks[-1])
        (folder / "plan.json").write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
        decks.append(run(decks[-1], folder)[0])
    check_decks(decks, True)
    assert all(digest(p) == expected for p, expected in protected.items())
    print("세트 95 의 구속은 두 단계를 지나도 그대로 · 입력과 이전 결과 불변")


if __name__ == "__main__":
    if not __debug__:
        sys.exit("검증에는 Python 최적화 옵션을 끈다")
    with tempfile.TemporaryDirectory() as folder:
        verify(Path(sys.argv[1]).resolve(), Path(folder))
