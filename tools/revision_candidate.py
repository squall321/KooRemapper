#!/usr/bin/env python3
# 개정 계획으로 후보 덱을 만들고 실제 덱과 적용 보고를 대조한다 — 그대로 둔 안과 이웃을 따라 옮긴 안을 나란히
"""덱 전용 부품(질량 · 접착층)의 이웃이 새 CAD 에서 옮겨 가면, 그 부품을 그대로 둘지 함께 옮길지는 사람이 정한다. 이 도구는 그 판단에 쓸
후보를 만든다. 해석은 제출하지 않는다.

    python3 tools/revision_candidate.py <KooRemapper> <기준 덱> <plan.json> <결과 폴더> [선택지]

    --compare-geometric            사라진 절점 참조를 자리로 다시 이은 안(`rebind: geometric`)도 만든다
    --compare-follow PID LEADER    부착 검토가 붙은 PID 를 LEADER 의 이동대로 함께 옮긴 안도 만든다
    --check-tied-faces             두 부품을 묶는 TIED 접촉과, 안마다 묶일 자리의 절점 · 겹친 넓이를 잰다
    --compare-unrotated            따라간 자리에서 X · Y 로 더 옮겨 벗어난 절점을 줄인 안도 만든다
    --compare-optimized            같은 일에 Z 축 둘레 회전도 허락한 안을 만든다
    --reference DECK               이전 정상 산출과 바이트로 같은지 적는다

실행마다 결과 폴더에 `revision-*` 를 새로 만들고 `summary.json` 의 경로를 찍는다. 안마다 폴더가 하나다 — `candidate.k` · 적용 보고
(`apply.json`) · 구조 검사(`strict.log`) · 옮긴 안이면 쓴 계획(`bundle/`). 마지막으로 청한 안을 만들지 못하면 rc 1.

표준 라이브러리만 쓴다. 옮긴 계획은 플랫폼과 같은 함수(`kooremapper_core/attachment_plan.py`)로 짓는다.
"""
import argparse
from hashlib import sha256
import json
from math import dist
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "platform/core/kooremapper_core"))
try:    # 묶음째 읽으면 카탈로그의 외부 패키지가 따라온다 — 모듈만 읽는다
    from attachment_plan import follow_document
    from tied_faces import TIE_RATIO, NotEvaluated, interface, summarize, tie_between, tied_sides
    from tied_pose import search
finally:
    sys.path.pop(0)

POLICY = {"shared_nodes": "refuse", "rebind_tol": None, "new_part_contacts": "report", "new_part_velocity": "report"}


def digest(raw: bytes) -> str:
    return sha256(raw).hexdigest()


def fingerprint(path: Path) -> dict:
    return {"path": str(path), "sha256": digest(path.read_bytes())}


def run(binary, cwd, log, *args) -> int:
    with log.open("wb") as stream:
        return subprocess.run([binary, *args], cwd=cwd, stdout=stream, stderr=subprocess.STDOUT).returncode


def write_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def write_bundle(plan: dict, source: Path, folder: Path) -> Path:
    """고친 계획과, 원계획이 적은 지문대로인 동반 파일을 한 폴더에."""
    folder.mkdir(parents=True)
    for name, spec in plan["files"].items():
        if Path(name).name != name or name in ("", "..", "plan.json"):
            raise ValueError(f"동반 파일 이름이 올바르지 않습니다 — {name}")
        raw = (source.parent / name).read_bytes()
        if digest(raw) != spec["sha256"] or len(raw) != spec["bytes"]:
            raise ValueError(f"계획이 적은 동반 파일과 다릅니다 — {name}")
        (folder / name).write_bytes(raw)
    write_json(folder / "plan.json", plan)
    return folder / "plan.json"


def review_items(plan: dict) -> list[dict]:
    """사람이 볼 것 — 부착 검토 · 검토 처리 · 넣지 않은 새 부품."""
    rows = [{"kind": "touches_changed" if p.get("touches_changed") else "review", "pid": p["pid"], "why": p["why"]}
            for p in plan["parts"] if p["action"] == "review" or p.get("touches_changed")]
    return rows + [{"kind": "added", "name": p["name"], "why": p["why"]} for p in plan["added"] if not _built(p)]


def _built(added: dict) -> bool:
    return (added["fragment"] or {}).get("ok") is True


def check_report(report: dict, plan: dict, plan_sha: str, source_sha: str, *, geometric: bool) -> None:
    """적용 보고가 이 계획 · 이 정책의 것인가 — 줄마다의 처리까지 맞춘다."""
    policy = {"rebind": "geometric" if geometric else "refuse", **POLICY}
    head = report["plan"]
    if (report["format"] != "dynaforge-carryover-apply" or report["version"] != 1
            or {k: report["policy"].get(k) for k in policy} != policy or plan["deck"]["sha256"] != source_sha
            or (head["sha256"], head["version"], head["report_key"], head["deck_from"])
            != (plan_sha, plan["version"], plan["report_key"], plan["deck"].get("deck_from"))):
        raise ValueError("이번 계획 · 정책의 적용 보고가 아닙니다")
    rows = [(p["pid"], p["action"], "skipped" if p["action"] in ("keep", "review") else "applied") for p in plan["parts"]]
    added = [(p["name"], "applied" if _built(p) else "skipped") for p in plan["added"]]
    touches = [{"pid": p["pid"], "with": p["touches_changed"]} for p in plan["parts"] if p.get("touches_changed")]
    if ([(p["pid"], p["action"], p["result"]) for p in report["parts"]] != rows
            or [(p["name"], p["result"]) for p in report["added"]] != added or report["touches_changed"] != touches):
        raise ValueError("계획과 적용 보고의 부품 처리나 부착 검토가 다릅니다")
    if report["shared"] or report["rebind"] and not geometric:
        raise ValueError("고르지 않은 재연결 · 공유 절점 이동이 보고되었습니다")


def apply_plan(binary, model: Path, source_sha: str, plan_path: Path, folder: Path, result: dict, *, geometric=False):
    """계획을 적용하고 구조 검사까지 지나면 (계획, 덱)을 준다. 바이너리가 거절하면 까닭을 result 에 적고 None."""
    with tempfile.TemporaryDirectory(dir=folder) as tmp:    # 검사를 지나기 전의 덱은 후보 이름을 갖지 않는다
        scratch = Path(tmp)
        output = scratch / "generated.k"
        config = {"model": str(model), "plan": str(plan_path), "output": "generated.k", "report": "../apply.json"}
        if geometric:
            config["rebind"] = "geometric"
        (scratch / "job.yaml").write_text("".join(f"{k}: {json.dumps(v, ensure_ascii=False)}\n" for k, v in config.items()), encoding="utf-8")
        plan_raw = plan_path.read_bytes()
        rc = result["apply_rc"] = run(binary, scratch, folder / "apply.log", "apply_carryover_plan", "job.yaml")
        result["output_written"] = output.is_file()
        report = json.loads((folder / "apply.json").read_bytes())
        deck = report["deck"]
        if rc == 1 and report["ok"] is False and report["problems"]:
            # 계획 문법이 틀리면 덱을 읽기 전에 거절해 입력 지문이 비어 있다
            if deck["sha256_in"] not in (None, source_sha) or deck["sha256_out"] is not None or output.exists():
                raise ValueError("거절 보고와 실제 입출력이 다릅니다")
            result.update(status="refused", problems=report["problems"])
            return None
        after = output.read_bytes()
        if (rc or report["ok"] is not True or report["problems"]
                or (deck["sha256_in"], deck["sha256_out"]) != (source_sha, digest(after))):
            raise ValueError("적용 종료값 · 보고와 산출 덱이 서로 맞지 않습니다")
        plan = json.loads(plan_raw)
        check_report(report, plan, digest(plan_raw), source_sha, geometric=geometric)
        result.update(changes=[p for p in report["parts"] if p["result"] == "applied"], added=report["added"],
                      touches_changed=report["touches_changed"], warnings=report["warnings"], rebind=report["rebind"],
                      review=review_items(plan))
        if report["rebind"]:
            result["review"].append({"kind": "rebind", "why": "다시 이은 참조가 원래 뜻과 맞는지 봅니다"})
        strict = folder / "strict.log"
        result["strict_rc"] = run(binary, scratch, strict, "info", "--strict", output.name)
        if result["strict_rc"]:
            raise ValueError(f"구조 검사가 막았습니다 — {folder.name}/strict.log")
        result["strict_warnings"] = [line for line in strict.read_text(encoding="utf-8", errors="replace").splitlines() if "[WARN]" in line]
        output.rename(folder / "candidate.k")
        result.update(status="candidate", candidate=f"{folder.name}/candidate.k", sha256_out=digest(after))
        return plan, after


def compare_moved(keep: bytes, after: bytes, matrix: list[float], count: int) -> float:
    """유지안과 옮긴 안이 그 부품의 절점 좌표만 다르고, 그 자리가 계획의 4×4 대로인지. 가장 멀리 간 절점의 거리를 준다."""
    moved, far, card = 0, 0., b""
    for old, new in zip(keep.splitlines(True), after.splitlines(True), strict=True):
        if old.startswith(b"*"):
            card = old.split()[0].upper()
        if old == new:
            continue
        if card != b"*NODE" or old[:8] != new[:8] or old[56:] != new[56:]:
            raise ValueError("옮긴 부품의 절점 좌표 말고도 바뀐 줄이 있습니다")
        p, q = ([float(line[i:i+16]) for i in (8, 24, 40)] for line in (old, new))
        want = [sum(matrix[4*i+k] * p[k] for k in range(3)) + matrix[4*i+3] for i in range(3)]
        if dist(want, q) > max(1e-8, 1e-9 * max(map(abs, want))) * 2:
            raise ValueError(f"절점 {int(old[:8])} 의 자리가 계획과 다릅니다")
        moved, far = moved + 1, max(far, dist(p, q))
    if moved != count:
        raise ValueError(f"옮긴 절점이 {moved}개인데 적용 보고는 {count}개입니다")
    return far


def main() -> int:
    parser = argparse.ArgumentParser(allow_abbrev=False, description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("binary", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output_root", type=Path)
    parser.add_argument("--reference", type=Path, metavar="DECK")
    parser.add_argument("--compare-geometric", action="store_true")
    parser.add_argument("--compare-follow", type=int, nargs=2, metavar=("PID", "LEADER"))
    parser.add_argument("--check-tied-faces", action="store_true")
    parser.add_argument("--compare-unrotated", action="store_true")
    parser.add_argument("--compare-optimized", action="store_true")
    args = parser.parse_args()
    searches = [name for name in ("unrotated", "optimized") if getattr(args, f"compare_{name}")]
    if (searches or args.check_tied_faces) and not args.compare_follow:
        parser.error("--check-tied-faces · --compare-unrotated · --compare-optimized 는 --compare-follow PID LEADER 와 함께 씁니다")

    binary = args.binary.resolve()
    args.output_root.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="revision-", dir=args.output_root.resolve()))
    runs: dict[str, dict] = {}
    summary = {"runs": runs, "solver_submitted": False}
    decks: dict[str, bytes] = {}

    def attempt(name: str, plan: Path, *, geometric=False):
        folder = root / name
        folder.mkdir(exist_ok=True)
        result = runs[name] = {"status": "failed", "apply_rc": None, "strict_rc": None, "output_written": False,
                               "candidate": None, "sha256_out": None, "matches_reference": None, "problems": []}
        made = apply_plan(binary, model, source_sha, plan, folder, result, geometric=geometric)
        if made and args.reference:
            result["matches_reference"] = result["sha256_out"] == summary["reference"]["sha256"]
        return made

    def moved(name: str, move: dict) -> dict:
        """그 부품을 옮긴 안 — 유지안과 절점 좌표만 다른지까지 본다."""
        pid = move["pid"]
        plan = write_bundle(follow_document(original, [move]), plan_path, root / name / "bundle")
        made = attempt(name, plan)
        result = runs[name]
        result["plan"] = {"path": str(plan), "sha256": digest(plan.read_bytes()), "parent_sha256": summary["plan"]["sha256"], "move": move}
        if made is None:
            raise ValueError(f"{name} — 바이너리가 옮긴 계획을 거절했습니다")
        document, decks[name] = made
        row = next(p for p in document["parts"] if p["pid"] == pid)
        count = next(p["nodes_moved"] for p in result["changes"] if p["pid"] == pid)
        result["moved"] = {"pid": pid, "leader_pid": move["leader"], "translation_mm": row["translation"], "rotation_deg": row["rotation_deg"],
                           "nodes": count, "max_move_mm": compare_moved(decks["default"], decks[name], row["transform"], count)}
        # 옮긴 줄에는 부착 검토 칸이 없다 — 검토가 끝난 것이 아니라서 유지안의 검토를 그대로 넘긴다
        result["review"].extend({**r, "with": [move["leader"]]} for r in runs["default"]["review"] if r.get("pid") == pid)
        return result

    try:
        plan_path, model = args.plan.absolute(), args.model.absolute()
        summary.update(source=fingerprint(model), plan=fingerprint(plan_path), binary=fingerprint(binary),
                       reference=fingerprint(args.reference.absolute()) if args.reference else None)
        source_sha = summary["source"]["sha256"]
        made = attempt("default", plan_path)
        last = runs["default"]
        if args.compare_geometric:
            attempt("geometric", plan_path, geometric=True)
            last = runs["geometric"]
        if args.compare_follow:
            if made is None:
                raise ValueError("유지안이 없어 옮긴 안을 견주지 않습니다")
            original, decks["default"] = made
            pid, leader = args.compare_follow
            last = moved("follow", {"pid": pid, "leader": leader})
            if args.check_tied_faces or searches:
                last = compare_ties(binary, root, model, decks, summary, moved, pid, leader, searches) or last
    except (OSError, ValueError, KeyError, TypeError, StopIteration) as error:
        summary["error"] = str(error) or type(error).__name__
    write_json(root / "summary.json", summary)
    print(root / "summary.json")
    return int("error" in summary or last["status"] != "candidate")


def compare_ties(binary, root: Path, model: Path, decks: dict, summary: dict, moved, pid: int, leader: int, searches: list[str]):
    """두 부품을 묶는 TIED 접촉과 안마다 묶일 자리. 더 나은 자리를 찾으라면 그 안도 만들고 마지막 안의 결과를 준다."""
    folder = root / "tied-faces"
    folder.mkdir()
    (folder / "meta.yaml").write_text(f"model: {json.dumps(str(model), ensure_ascii=False)}\noutput: source\n", encoding="utf-8")
    if run(binary, folder, folder / "modelmeta.log", "modelmeta", "meta.yaml"):
        raise ValueError("기준 덱의 접촉을 읽지 못했습니다 — tied-faces/modelmeta.log")
    recipe = json.loads((folder / "source_modelmeta.json").read_bytes())["modeling_recipe"]
    report = summary["tied_faces"] = {"solver_verified": False, "tie_ratio": TIE_RATIO, **tie_between(recipe, pid, leader)}
    last, shift = None, {"default": summary["runs"]["follow"]["moved"]["max_move_mm"], "follow": 0.}
    try:
        slave, masters = tied_sides(report, pid, leader)
        faces = {"source": interface(model.read_bytes(), slave, masters)}
        for name in ("default", "follow"):
            faces[name] = interface(decks[name], slave, masters, faces["source"])
        for name in searches:
            try:
                if slave != pid:
                    raise NotEvaluated(f"PID {pid} 가 기준(마스터) 쪽이라 더 나은 자리를 찾지 않습니다")
                pose = search(faces["follow"], rotate=name == "optimized")
                if pose is None:
                    raise NotEvaluated("따라간 자리보다 나은 자리를 찾지 못했습니다")
            except NotEvaluated as error:
                last = summary["runs"][name] = {"status": "not_evaluated", "reason": str(error)}
                continue
            move = {"pid": pid, "leader": leader, **{k: pose[k] for k in ("offset_mm", "turn_deg", "pivot_mm")}}
            last = moved(name, move)
            last["search"], shift[name] = pose, pose["max_shift_mm"]
            faces[name] = interface(decks[name], slave, masters, faces["source"])
            if [n for n, row in faces[name]["nodes"].items() if not row["faces"]] != pose["outside"]:
                raise ValueError(f"{name} — 찾은 자리와 만든 덱의 벗어난 절점이 다릅니다")
        rows = report["decks"] = {name: summarize(deck, faces["source"]) for name, deck in faces.items()}

        def rank(name):    # 벗어난 절점 수, 가장 멀리 벗어난 거리(1 µm), 따라간 자리에서 움직인 거리
            gap = rows[name]["max_gap_mm"]
            return len(rows[name]["outside"]), float("inf") if gap is None else round(gap, 3), shift[name]

        report["fewest_outside"] = min(shift, key=rank)
        write_json(folder / "faces.json", faces)
    except NotEvaluated as error:
        report["not_evaluated"] = str(error)
        for name in searches:
            last = summary["runs"].setdefault(name, {"status": "not_evaluated", "reason": str(error)})
    return last


if __name__ == "__main__":
    sys.exit(main())
