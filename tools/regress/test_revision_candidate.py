#!/usr/bin/env python3
# 개정 후보 도구가 이월 명령과 같은 덱을 내고, 거절 · 뒤섞인 결과에서는 후보를 남기지 않는지 대조한다.
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch

from test_stepforge_revision import DATA, SOURCE, SPC, read_deck

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import revision_candidate as tool

TOOL = tool.__file__


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def reject_mixed_results(binary, work, model, plan, normal):
    # 실제 정상 덱과 보고를 되돌려 주면서 근거 하나만 바꾼다. 구조 검사 전부터 막아야 한다.
    for case in ("exit", "missing", "no_deck", "plan", "source", "output", "policy", "part", "touches", "rebind"):
        folder = work / case
        folder.mkdir()
        report = json.loads(normal.with_suffix(".json").read_bytes())
        if case == "plan":
            report["plan"]["sha256"] = digest(model)
        elif case == "source":
            report["deck"]["sha256_in"] = digest(normal)
        elif case == "policy":
            report["policy"]["rebind"] = "geometric"
        elif case == "part":
            report["parts"][1]["result"] = "skipped"
        elif case == "touches":
            report["touches_changed"] = []
        elif case == "rebind":
            report["rebind"] = [{"id": 95}]

        def replay(_binary, cwd, _log, *_args):
            if case != "missing":
                (folder / "apply.json").write_text(json.dumps(report))
            if case != "no_deck":
                shutil.copyfile(model if case == "output" else normal, cwd / "generated.k")
            return int(case == "exit")

        with patch.object(tool, "run", side_effect=replay) as command:
            try:
                tool.apply_plan(binary, model, digest(model), plan, folder, {})
            except (ValueError, FileNotFoundError):
                assert command.call_count == 1 and not (folder / "candidate.k").exists(), case
            else:
                raise AssertionError(case)
    print("종료값 · 보고와 덱 누락 · 계획 · 덱 지문 · 정책 · 처리 결과 · 부착 · 재연결이 섞이면 막는다")


def verify(binary, work):
    base = SOURCE.read_bytes()
    model, spc = work / "revA.k", work / "revA-spc.k"
    model.write_bytes(base)
    spc.write_bytes(base[:-5] + SPC + b"*END\n")
    shutil.copytree(DATA, work / "plans")
    minor = work / "plans/minor/plan.json"
    remesh = work / "plans/shallow-spc/plan.json"
    original = {p: digest(p) for p in work.rglob("*") if p.is_file()}
    root = work / "runs"
    seen = set()

    def run(*args, expected=0):
        p = subprocess.run(args, cwd=work, capture_output=True, text=True)
        assert p.returncode == expected, (args, p.stdout, p.stderr)
        return p.stdout.strip()

    def direct(source, plan, name, *, geometric=False, problem=None):
        cfg = f"model: {source.name}\nplan: {plan.relative_to(work)}\noutput: {name}.k\nreport: {name}.json\n"
        (work / "job.yaml").write_text(cfg + ("rebind: geometric\n" if geometric else ""))
        run(binary, "apply_carryover_plan", "job.yaml", expected=int(bool(problem)))
        report = json.loads((work / f"{name}.json").read_bytes())
        output = work / f"{name}.k"
        if problem:
            assert not output.exists() and problem in {p["kind"] for p in report["problems"]}
        else:
            assert report["ok"] and report["deck"]["sha256_out"] == digest(output)
            original[output] = digest(output)
        return output

    def candidate(source, plan, reference=None, *, problem=None, compare=False):
        args = ["--reference", reference] if reference else []
        if compare:
            args.append("--compare-geometric")
        path = Path(run(sys.executable, "-B", TOOL, binary, source, plan, root, *args, expected=int(bool(problem) and not compare)))
        folder = path.parent
        assert path.name == "summary.json" and folder.parent == root and folder not in seen
        seen.add(folder)
        summary = json.loads(path.read_bytes())
        assert summary["source"]["sha256"] == digest(source) and summary["plan"]["sha256"] == digest(plan)
        assert (summary["reference"] or {}).get("sha256") == (digest(reference) if reference else None)
        assert "error" not in summary and summary["solver_submitted"] is False
        runs = summary["runs"]
        assert set(runs) == ({"default", "geometric"} if compare else {"default"})
        for mode, result in runs.items():
            target = folder / mode
            report = json.loads((target / "apply.json").read_bytes())
            assert report["policy"]["rebind"] == ("geometric" if mode == "geometric" else "refuse")
            output = target / "candidate.k"
            if mode == "default" and problem:
                assert result["status"] == "refused" and result["output_written"] is False
                assert result["apply_rc"] == 1 and result["strict_rc"] is None
                assert problem in {p["kind"] for p in result["problems"]}
                assert result["candidate"] is result["sha256_out"] is result["matches_reference"] is None
                assert not output.exists()
                continue
            assert result["status"] == "candidate" and result["output_written"] is True
            assert result["apply_rc"] == result["strict_rc"] == 0
            assert result["candidate"] == f"{mode}/candidate.k"
            assert result["sha256_out"] == digest(output) == report["deck"]["sha256_out"]
            match = output.read_bytes() == reference.read_bytes() if reference else None
            assert result["matches_reference"] is match
        return folder, runs

    normal = direct(model, minor, "normal")
    first, runs = candidate(model, minor, normal)
    assert runs["default"]["matches_reference"] is True
    assert runs["default"]["touches_changed"] == [{"pid": 8, "with": [3]}]
    item, = runs["default"]["review"]
    assert (item["kind"], item["pid"]) == ("touches_changed", 8) and item["why"]
    before, _ = read_deck(base)
    after, _ = read_deck((first / "default/candidate.k").read_bytes())
    assert len(before) == 3420 and sum(before[n] != after[n] for n in before) == 382
    original.update({p: digest(p) for p in first.rglob("*") if p.is_file()})
    print("기본 후보 · 기존 덱 일치 · 382/3420 이동 · 부착 검토 유지")

    direct(spc, remesh, "refused", problem="node_ref")
    candidate(spc, remesh, problem="node_ref")
    linked = direct(spc, remesh, "linked", geometric=True)
    pair, runs = candidate(spc, remesh, linked, problem="node_ref", compare=True)
    assert runs["geometric"]["matches_reference"] is True
    assert runs["geometric"]["review"][-1]["kind"] == "rebind"
    raw = (pair / "geometric/candidate.k").read_bytes()
    nodes, parts = read_deck(raw)
    assert 3103 not in nodes and 3421 in parts[6] and nodes[3421] == before[3103]
    assert SPC.replace(b"3103", b"3421") in raw
    print("기본 node_ref 거절 · 고른 별도 후보만 세트 95 의 좌표 · 구속 유지")

    # 판 1 계획 — 조각을 넣고 지운 부품이 있고, 짓지 않은 새 부품은 볼 것으로 남는다
    example = SOURCE.with_name("plan.json")
    _, runs = candidate(model, example)
    assert [r["kind"] for r in runs["default"]["review"]] == ["touches_changed", "added"]

    direct(spc, minor, "wrong-deck", problem="deck_sha")
    candidate(spc, minor, normal, problem="deck_sha")

    def rejected(problem):
        direct(model, minor, problem, problem=problem)
        candidate(model, minor, normal, problem=problem)

    plan_bytes = minor.read_bytes()
    minor.write_bytes(plan_bytes[:-2])
    rejected("plan_json")
    minor.write_bytes(plan_bytes)
    field = minor.with_name("field_2.bin")
    saved = field.rename(work / field.name)
    rejected("file_missing")
    field.write_bytes(bytes(saved.stat().st_size))
    rejected("file_mismatch")
    saved.replace(field)
    retry, runs = candidate(model, minor, linked, compare=True)
    assert runs["default"]["matches_reference"] is False
    assert (retry / "default/candidate.k").read_bytes() == normal.read_bytes()
    assert (retry / "geometric/candidate.k").read_bytes() == normal.read_bytes()
    reject_mixed_results(binary, work, model, minor, normal)

    # 세트 정의 없이 구속만 있으면 적용은 성공하지만 info --strict 가 거절한다.
    broken = work / "세트 #누락.k"
    broken.write_bytes(base[:-5] + SPC[SPC.index(b"*BOUNDARY_SPC_SET"):] + b"*END\n")
    changed = json.loads(plan_bytes)
    changed["deck"]["sha256"] = digest(broken)
    invalid = minor.with_name("invalid.json")
    invalid.write_text(json.dumps(changed))
    path = Path(run(sys.executable, "-B", TOOL, binary, broken, invalid, root, expected=1))
    failed = json.loads(path.read_bytes())["runs"]["default"]
    assert failed["status"] == "failed" and failed["output_written"] is True
    assert (failed["apply_rc"], failed["strict_rc"]) == (0, 1)
    assert failed["candidate"] is failed["sha256_out"] is None and not list(path.parent.rglob("*.k"))
    assert "*BOUNDARY_SPC_SET: 세트 95" in (path.parent / "default/strict.log").read_text(encoding="utf-8")
    print("정의 없는 세트 95 · 적용 뒤 구조 검사 실패 · 후보 없음")
    assert all(digest(path) == expected for path, expected in original.items())
    print("계획 · 동반 파일 오류 거절 · 재시도 분리 · 원본과 이전 정상 결과 보존")


if __name__ == "__main__":
    if not __debug__:
        sys.exit("검증에는 Python 최적화 옵션을 끈다")
    with tempfile.TemporaryDirectory() as folder:
        verify(Path(sys.argv[1]).resolve(), Path(folder))
