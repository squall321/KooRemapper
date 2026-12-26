#!/usr/bin/env python3
# 계획 문서의 체크 칸을 세어 bkit 상태(.bkit/state/pdca-status.json)와 계획 목록(docs/01-plan/_INDEX.md)을 실제 진행에 맞춘다
"""사용: python3 tools/bkit/sync_status.py [--root <저장소>] [--dry-run]

bkit 의 훅은 고친 파일의 폴더 이름(tests · src · sessions …)을 기능으로 적는다. 그래서 상태가 실제 계획과 아무 상관이 없었다. 여기서는 계획 문서
(docs/01-plan/features/<이름>.plan.md · .checklist.md)만 기능으로 세고, 단계를 증거로 정한다.
  plan       체크 칸이 하나도 채워지지 않았다          design     설계 문서까지 있다
  do         채운 칸과 빈 칸이 다 있다                completed  빈 칸이 없다
  matchRate  docs/03-analysis/<이름>.analysis.md 의 「Match Rate: NN%」 — 없으면 null(재지 않은 것을 지어내지 않는다)
"""
import argparse
import json
import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

PHASE = {"plan": 1, "design": 2, "do": 3, "check": 4, "completed": 6}
ACTIVE_DAYS = 14          # 빈 칸이 있고 이 안에 고친 계획만 「지금 하는 일」 로 본다
BOX = re.compile(r"^\s*[-*] \[([ xX])\] ?(.*)$", re.M)


def commits(root: Path, paths: list[Path]) -> tuple[str, str]:
    """그 문서들의 (첫 커밋, 마지막 커밋) 시각 — 아직 커밋하지 않았으면 지금."""
    out = subprocess.run(["git", "log", "--format=%cI", "--", *map(str, paths)], cwd=root, capture_output=True, text=True).stdout.split()
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return (out[-1], out[0]) if out else (now, now)


def scan(root: Path) -> list[dict]:
    plans, rows = root / "docs/01-plan/features", []
    for name in sorted({p.name.rsplit(".", 2)[0] for k in ("plan", "checklist") for p in plans.glob(f"*.{k}.md")}):
        docs = {"plan": plans / f"{name}.plan.md", "checklist": plans / f"{name}.checklist.md", "notes": plans / f"{name}.context-notes.md",
                "design": root / f"docs/02-design/features/{name}.design.md", "analysis": root / f"docs/03-analysis/{name}.analysis.md",
                "report": root / f"docs/04-report/{name}.report.md"}
        docs = {k: p for k, p in docs.items() if p.exists()}
        text = {k: p.read_text(encoding="utf-8") for k, p in docs.items() if k in ("plan", "checklist", "analysis")}
        boxes = [m for k in ("checklist", "plan") for m in BOX.findall(text.get(k, ""))]
        left = [t for mark, t in boxes if mark == " "]
        done = len(boxes) - len(left)
        rate = re.search(r"Match Rate:\**\s*(\d+(?:\.\d+)?)\s*%", text.get("analysis", ""))
        title = re.search(r"^# (.+)$", text.get("plan") or text.get("checklist", ""), re.M)
        started, last = commits(root, list(docs.values()))
        phase = "completed" if done and not left else "do" if done else "design" if "design" in docs else "plan"
        rows.append({"name": name, "title": title.group(1).strip() if title else name, "phase": phase, "done": done, "left": left, "started": started, "last": last,
                     "rate": float(rate.group(1)) if rate else None, "docs": {k: str(p.relative_to(root)) for k, p in docs.items()}})
    return sorted(rows, key=lambda r: (r["last"], r["name"]), reverse=True)


def status(rows: list[dict], old: dict) -> dict:
    now = datetime.now(timezone.utc)
    recent = (now - timedelta(days=ACTIVE_DAYS)).isoformat()
    active = [r["name"] for r in rows if r["left"] and datetime.fromisoformat(r["last"]).astimezone(timezone.utc).isoformat() >= recent]
    stamp = now.isoformat(timespec="seconds")
    return {"version": "2.0", "lastUpdated": stamp, "activeFeatures": active, "primaryFeature": active[0] if active else None,
            "features": {r["name"]: {"phase": r["phase"], "phaseNumber": PHASE[r["phase"]], "matchRate": r["rate"], "iterationCount": 0, "requirements": [],
                                     "documents": r["docs"], "progress": {"done": r["done"], "left": len(r["left"])},
                                     "timestamps": {"started": r["started"], "lastUpdated": r["last"], **({"completed": r["last"]} if r["phase"] == "completed" else {})}}
                         for r in rows},
            "pipeline": old.get("pipeline") or {"currentPhase": 1, "level": "Dynamic", "phaseHistory": []},
            "session": old.get("session") or {"startedAt": stamp, "onboardingCompleted": False, "lastActivity": stamp},
            "history": [{"timestamp": stamp, "action": "synced", "from": "docs/01-plan/features", "features": len(rows)}]}


def index(rows: list[dict]) -> str:
    word = {"plan": "계획", "design": "설계", "do": "진행", "completed": "끝"}
    cell = lambda s, n: (s if len(s) <= n else s[:n - 1] + "…").replace("|", "\\|")
    done, left = sum(r["done"] for r in rows), sum(len(r["left"]) for r in rows)
    out = ["# 계획 목록", "",
           "`python3 tools/bkit/sync_status.py` 가 계획 문서의 체크 칸을 세어 적습니다. 손으로 고치지 마십시오.", "",
           f"계획 {len(rows)}개 가운데 {sum(r['phase'] == 'completed' for r in rows)}개가 끝났습니다. 칸은 {done + left:,}개 가운데 {done:,}개를 채웠습니다.", "",
           "| 계획 | 단계 | 채운 칸 | 마지막 변경 | 남은 첫 줄 |", "|---|---|---|---|---|"]
    for r in rows:
        path = (r["docs"].get("plan") or r["docs"]["checklist"]).removeprefix("docs/01-plan/")
        first = re.sub(r"[*`]|\[([^\]]*)\]\([^)]*\)", lambda m: m.group(1) or "", r["left"][0]) if r["left"] else ""
        out.append(f"| [{cell(r['title'], 70)}]({path}) | {word[r['phase']]} | {r['done']} / {r['done'] + len(r['left'])} | {r['last'][:10]} | {cell(first, 70)} |")
    return "\n".join(out) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    ap.add_argument("--dry-run", action="store_true", help="쓰지 않고 목록만 보인다")
    a = ap.parse_args()
    rows, path = scan(a.root), a.root / ".bkit/state/pdca-status.json"
    if a.dry_run:
        print(index(rows))
        return
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(status(rows, old), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (a.root / "docs/01-plan/_INDEX.md").write_text(index(rows), encoding="utf-8")
    print(f"계획 {len(rows)}개 · 진행 {sum(r['phase'] == 'do' for r in rows)}개 · 끝 {sum(r['phase'] == 'completed' for r in rows)}개")


if __name__ == "__main__":
    main()
