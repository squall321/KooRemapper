# 3D 뷰어 표면 — 바이너리 `surfmesh` 를 잡 없이 API 에서 돌려 KRSM(.bin)과 요지(.json)를 캐시에 둔다(같은 그룹 보기 B)
"""계획 docs/01-plan/features/group-view-1202.plan.md §2 B.

보기는 세션에 산출을 남길 일이 아니고, 공유받은 사람은 남의 세션에 잡을 낼 수 없다 — 그래서 잡이 아니라 API 가 바로 돌리고, 결과는 세션 폴더
밖의 캐시(`<storage>/.cache/surfmesh/<열쇠>/`)에 둔다. 열쇠는 덱 지문 · 세션 파일 지문 묶음(인클루드가 바뀌면 다시 잰다) · 꼴 · 고른 파트 ·
상한 · 바이너리(크기 · 시각)다. 같은 열쇠는 한 번만 돌고(열쇠마다 잠금), 동시에 둘까지만 돈다.

꼴 — `parts`(파트별 경계면 — 파트 사이 면이 양쪽에 남아 단면에서 층이 보인다) · `outer`(전체 자유면 — 작다) · `auto`(파트별을 상한까지
해 보고 넘으면 겉면으로 — 그렇다고 `fallback` 에 적는다). `pids` 를 주면 그 파트만(큰 덱에서 고른 부품을 자세히).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

from app.config import settings
from app.runner.binary import run_kooremapper

_SEM = asyncio.Semaphore(2)
_LOCKS: dict[str, asyncio.Lock] = {}
_TOO_MANY = re.compile(r"삼각형이 (\d+)개로 max_triangles")


class SurfMeshError(Exception):
    """사람에게 보일 까닭과 HTTP 상태를 함께 든다."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


@dataclass
class SurfMesh:
    summary: dict
    bin_path: Path
    mode_used: str
    fallback: str | None
    cache: str


def cache_root() -> Path:
    return Path(settings.storage_dir) / ".cache" / "surfmesh"


def prune(keep: Path | None = None) -> int:
    """캐시(표면 · 단면) 전체가 상한(KOORM_SURFACE_MESH_CACHE_MB)을 넘으면 오래 안 쓴 항목(done.json 시각)부터 지운다 — 지운 수.

    keep 은 방금 쓴 항목이라 지우지 않는다. 다른 요청이 쓰는 중인 항목(done.json 이 아직 없다)은 건드리지 않는다 — 다만 하루가 지난 것은 짓다 죽은
    프로세스가 남긴 것이라 지운다(덱의 표는 짓는 중의 파일이 덱보다 크다).
    """
    root = cache_root().parent
    entries = []
    for d in root.glob("*/*/*"):
        try:
            if not (d / "done.json").exists() and time.time() - d.stat().st_mtime > 86400:
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            continue
    for done in root.glob("*/*/*/done.json"):
        d = done.parent
        try:
            size = sum(f.stat().st_size for f in d.rglob("*") if f.is_file())
            entries.append((done.stat().st_mtime, size, d))
        except OSError:
            continue
    total, cap, n = sum(e[1] for e in entries), settings.surface_mesh_cache_mb * 1024 * 1024, 0
    for _, size, d in sorted(entries):
        if total <= cap:
            break
        if keep is not None and d == keep:
            continue
        shutil.rmtree(d, ignore_errors=True)
        total -= size
        n += 1
    return n


def _bin_identity() -> str:
    b = Path(settings.kooremapper_bin)
    try:
        st = b.stat()
        return f"{st.st_size}:{int(st.st_mtime)}"
    except OSError:
        return "missing"


def cache_key(file_sha: str, session_sig: str, mode: str, pids: list[int] | None, limit: int) -> str:
    raw = json.dumps([file_sha, session_sig, mode, sorted(pids) if pids else None, limit, _bin_identity()])
    return hashlib.sha256(raw.encode()).hexdigest()[:40]


def session_signature(files: list[tuple[str, str | None]]) -> str:
    """세션 파일(이름 · 지문) 묶음의 지문 — 인클루드가 바뀌면 열쇠가 바뀐다."""
    return hashlib.sha256(json.dumps(sorted((n, s or "") for n, s in files)).encode()).hexdigest()[:24]


def yaml_path(p: Path) -> str:
    """YAML 값으로 쓸 경로 — 따옴표 없이 쓴다(`section` 은 따옴표를 벗기지 않아 글자 그대로 경로에 붙인다 · 12-02 실측). 그래서 YAML 에서
    뜻이 바뀌는 글자(# · 따옴표 · 앞뒤 공백 · 줄바꿈)가 든 경로는 부르기 전에 거절한다. 세션 파일 이름은 이미 [A-Za-z0-9._-] 만 남기므로
    이 거절은 설정된 저장 경로(KOORM_STORAGE_DIR)를 지키는 안전띠다."""
    s = str(p)
    if any(c in s for c in "#\"'\n\r") or s != s.strip():
        raise SurfMeshError(422, "경로에 YAML 에서 뜻이 바뀌는 글자가 있습니다 — 저장 경로 설정을 보십시오.")
    return s


def _run_once(deck: Path, out_dir: Path, *, outer: bool, pids: list[int] | None, limit: int, timeout: int) -> dict:
    """바이너리를 한 번 — {ok, summary?, bin?, too_many?, message}. 예외를 내지 않는다(바이너리가 없으면 FileNotFoundError)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    cfg = out_dir / "surfmesh.yaml"
    lines = [f"model: {yaml_path(deck)}", f"output: {yaml_path(out_dir / 'm')}", f"max_triangles: {limit}",
             f"outer_only: {'true' if outer else 'false'}"]
    if pids:
        lines.append("pids: [" + ", ".join(str(int(p)) for p in pids) + "]")
    cfg.write_text("\n".join(lines) + "\n", encoding="utf-8")
    res = run_kooremapper(["surfmesh", str(cfg)], cwd=out_dir, decks=[deck], timeout=timeout)
    text = (res.stdout or "") + "\n" + (res.stderr or "")
    js, bn = out_dir / "m_surfmesh.json", out_dir / "m_surfmesh.bin"
    if res.exit_code == 0 and js.exists() and bn.exists():
        return {"ok": True, "summary": json.loads(js.read_text(encoding="utf-8")), "bin": bn}
    m = _TOO_MANY.search(text)
    last = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.startswith("===")][-4:]
    return {"ok": False, "too_many": int(m.group(1)) if m else None, "timed_out": res.timed_out,
            "unknown": "Unknown command" in text, "message": " / ".join(last)[-600:]}


async def get_surface(deck: Path, *, file_sha: str, session_sig: str, mode: str, pids: list[int] | None) -> SurfMesh:
    """캐시에서 꺼내거나 돌려 만든다. mode 는 auto · parts · outer."""
    limit, outer_limit = settings.surface_mesh_max_triangles, settings.surface_mesh_outer_max_triangles
    tries = {"parts": [("parts", limit)], "outer": [("outer", outer_limit)],
             "auto": [("parts", limit), ("outer", outer_limit)]}[mode]
    first_refusal: int | None = None
    for used, lim in tries:
        key = cache_key(file_sha, session_sig, used, pids, lim)
        d = cache_root() / key[:2] / key
        done = d / "done.json"
        lock = _LOCKS.setdefault(key, asyncio.Lock())
        async with lock:
            state = json.loads(done.read_text(encoding="utf-8")) if done.exists() else None
            hit = state is not None
            if hit:
                done.touch()
            if state is None:
                async with _SEM:
                    try:
                        r = await asyncio.to_thread(_run_once, deck, d / "work", outer=(used == "outer"), pids=pids, limit=lim,
                                                    timeout=settings.surface_mesh_timeout_s)
                    except FileNotFoundError:
                        raise SurfMeshError(503, "KooRemapper 바이너리가 없습니다 — 표면을 만들 수 없습니다.")
                if r["ok"]:
                    shutil.move(str(r["bin"]), d / "mesh.bin")
                    state = {"ok": True, "summary": r["summary"]}
                elif r["too_many"] is not None:
                    state = {"ok": False, "too_many": r["too_many"], "limit": lim}
                else:
                    shutil.rmtree(d / "work", ignore_errors=True)
                    if r["unknown"]:
                        raise SurfMeshError(501, "이 바이너리는 surfmesh 를 모릅니다 — 새 KooRemapper 바이너리를 깔아야 3D 뷰어가 돕니다.")
                    if r["timed_out"]:
                        raise SurfMeshError(504, f"표면 만들기가 {settings.surface_mesh_timeout_s}초를 넘겼습니다.")
                    raise SurfMeshError(422, "표면을 만들지 못했습니다 — " + (r["message"] or "까닭 모름"))
                shutil.rmtree(d / "work", ignore_errors=True)
                done.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
                prune(keep=d)
        if state["ok"]:
            fb = None
            if first_refusal is not None:
                fb = (f"파트별 경계면이 삼각형 {first_refusal:,}개로 상한 {limit:,}개를 넘어 겉면(전체 자유면)만 보냅니다 — "
                      "부품을 골라 그 파트만 자세히 받을 수 있습니다.")
            return SurfMesh(summary=state["summary"], bin_path=d / "mesh.bin", mode_used=used, fallback=fb,
                            cache="hit" if hit else "miss")
        first_refusal = first_refusal if first_refusal is not None else state["too_many"]
    raise SurfMeshError(413, f"표면이 삼각형 {first_refusal:,}개로 상한을 넘습니다 — 부품을 골라(pids) 그 파트만 받으십시오.")
