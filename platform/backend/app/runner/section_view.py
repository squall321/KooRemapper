# 두 덱 단면 그림 — 바이너리 `section` 을 잡 없이 API 에서 돌려 SVG · 요지를 캐시에 둔다(같은 그룹 보기 C1 · 다른 과제 두 덱 비교)
"""계획 docs/01-plan/features/group-view-1202.plan.md §2 C1.

엔진은 `section`(모서리 ∩ 평면 — 그림 op 의 검증된 길) 그대로다. 다른 세션 · 다른 과제의 덱을 고르므로 잡(한 세션 안) 대신 API 가 두 덱을
제자리에서 읽어 그린다 — 주인 폴더에 아무것도 쓰지 않는다. 캐시 · 동시 상한 · 바이너리 거절의 꼴은 표면(`surfmesh`)과 같다.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import shutil
from pathlib import Path

from app.config import settings
from app.runner import surfmesh
from app.runner.binary import run_kooremapper


def _key(parts: list) -> str:
    return hashlib.sha256(json.dumps([*parts, surfmesh._bin_identity()]).encode()).hexdigest()[:40]


def _run(deck_a: Path, deck_b: Path | None, out: Path, p: dict) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    lines = [f"model: {surfmesh.yaml_path(deck_a)}", f"output: {surfmesh.yaml_path(out / 's')}", f"axis: {p['axis']}", f"mode: {p['mode']}",
             f"isotropic: {'true' if p['isotropic'] else 'false'}", f"width: {p['width']}", f"height: {p['height']}"]
    if p.get("at") is not None:
        lines.append(f"at: {float(p['at']):.17g}")
    if deck_b is not None:
        lines.append(f"compare: {surfmesh.yaml_path(deck_b)}")
    (out / "section.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    res = run_kooremapper(["section", str(out / "section.yaml")], cwd=out, decks=[d for d in (deck_a, deck_b) if d],
                          timeout=settings.surface_mesh_timeout_s)
    text = (res.stdout or "") + "\n" + (res.stderr or "")
    js, svg = out / "s_section.json", out / "s_section.svg"
    if res.exit_code == 0 and js.exists() and svg.exists():
        return {"ok": True, "summary": json.loads(js.read_text(encoding="utf-8")), "svg": svg.read_text(encoding="utf-8")}
    last = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.startswith("===")][-4:]
    return {"ok": False, "timed_out": res.timed_out, "unknown": "Unknown command" in text, "message": " / ".join(last)[-600:]}


async def compare(deck_a: Path, sig_a: list, deck_b: Path | None, sig_b: list | None, params: dict) -> tuple[dict, str, str]:
    """(요지, SVG, 캐시 hit|miss). 거절은 surfmesh.SurfMeshError(상태 · 까닭)."""
    key = _key([sig_a, sig_b, params])
    d = surfmesh.cache_root().parent / "section" / key[:2] / key
    lock = surfmesh._LOCKS.setdefault("sec:" + key, asyncio.Lock())
    async with lock:
        if (d / "done.json").exists():
            (d / "done.json").touch()
            st = json.loads((d / "done.json").read_text(encoding="utf-8"))
            return st, (d / "section.svg").read_text(encoding="utf-8"), "hit"
        async with surfmesh._SEM:
            try:
                r = await asyncio.to_thread(_run, deck_a, deck_b, d / "work", params)
            except FileNotFoundError:
                raise surfmesh.SurfMeshError(503, "KooRemapper 바이너리가 없습니다 — 단면을 그릴 수 없습니다.")
        if not r["ok"]:
            shutil.rmtree(d, ignore_errors=True)
            if r["unknown"]:
                raise surfmesh.SurfMeshError(501, "이 바이너리는 section 을 모릅니다.")
            if r["timed_out"]:
                raise surfmesh.SurfMeshError(504, f"단면 그리기가 {settings.surface_mesh_timeout_s}초를 넘겼습니다.")
            raise surfmesh.SurfMeshError(422, "단면을 그리지 못했습니다 — " + (r["message"] or "까닭 모름"))
        (d / "section.svg").write_text(r["svg"], encoding="utf-8")
        (d / "done.json").write_text(json.dumps(r["summary"], ensure_ascii=False), encoding="utf-8")
        shutil.rmtree(d / "work", ignore_errors=True)
        surfmesh.prune(keep=d)
        return r["summary"], r["svg"], "miss"
