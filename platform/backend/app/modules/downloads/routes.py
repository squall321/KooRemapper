# 내려받기 주소 REST — 인증된 요청이 한 번 쓰는 짧은 주소를 받고(POST …/link), 브라우저가 그 주소(GET /dl/{표})로 파일 · 산출 zip 을 흘려 받는다
"""표의 꼴 · 한 번 · TTL 은 app/shared/download_links.py 머리글. 받을 때 사용자 · 로그인 판 · 읽기 권한을 다시 본다 — 표를 낸 뒤 공개 범위가
닫혔으면 404. 산출 묶음은 출력 파일을 저장소 안 임시 폴더(.dl_tmp)에 zip 으로 지어(스레드 · 메모리에 올리지 않는다) 보낸 뒤 지운다."""
from __future__ import annotations

import asyncio
import os
import re
import tempfile
import time
import zipfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.background import BackgroundTask

from app.config import settings
from app.database import get_db
from app.models import Job, SessionFile, User
from app.modules.sessions.services import get_viewable_file, get_viewable_session
from app.shared import download_links as links
from app.shared import storage
from app.shared.auth import get_current_user
from app.shared.responses import ok

router = APIRouter(tags=["downloads"])

_TMP_MAX_AGE_S = 3600


async def _viewable_job(db: AsyncSession, user: User, job_id: str) -> Job | None:
    """잡 읽기 관문(jobs/routes._require_viewable_job 과 같은 술어) — 주인이거나 잡이 든 세션이 보이면."""
    job = await db.get(Job, job_id)
    if job is not None and (job.user_id == user.id
                            or (job.session_id and await get_viewable_session(db, user, job.session_id) is not None)):
        return job
    return None


def _link(token: str, filename: str) -> dict:
    # path 는 API 뿌리(/api/v1) 기준 — 콘솔이 제 API 주소(서브패스 배포 포함) 뒤에 붙인다
    return {"path": f"/dl/{token}", "filename": filename, "expires_in": links.TTL_S}


@router.post("/sessions/{session_id}/files/{file_id}/link")
async def file_link(session_id: str, file_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """세션 파일 하나의 내려받기 주소 — 60초 안에 한 번. 읽을 수 있는 파일만(세션이 보이면)."""
    f = await get_viewable_file(db, user, session_id, file_id)
    if f is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "파일을 찾을 수 없습니다.")
    if not storage.abs_path(f.rel_path).exists():
        raise HTTPException(status.HTTP_410_GONE, "파일 실물이 없습니다.")
    tok = links.issue(user.id, user.token_version, "file", session_id=session_id, file_id=file_id)
    return ok(_link(tok, f.filename))


def _outputs_name(job: Job) -> str:
    return f"{job.operation}-{job.id}-outputs.zip"


@router.post("/jobs/{job_id}/outputs/link")
async def outputs_link(job_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """작업 산출 전부를 zip 하나로 받는 주소 — 60초 안에 한 번. 산출이 없으면 409."""
    job = await _viewable_job(db, user, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "작업을 찾을 수 없습니다.")
    if not job.output_file_ids:
        raise HTTPException(status.HTTP_409_CONFLICT, "이 작업에는 산출 파일이 없습니다.")
    tok = links.issue(user.id, user.token_version, "outputs", session_id=job.session_id, job_id=job.id)
    return ok(_link(tok, _outputs_name(job)))


def _arcname(name: str, seen: set[str]) -> str:
    """zip 안 이름 — 하위 경로(sub/part.k)는 살리되 절대 경로 · .. 는 뗀다. 같은 이름은 (2) 를 붙인다."""
    parts = [p for p in re.split(r"[\\/]+", name) if p not in ("", ".", "..")]
    base = "/".join(parts) or "file"
    out, n = base, 2
    while out in seen:
        stem, dot, ext = base.rpartition(".")
        out = f"{stem} ({n}).{ext}" if dot and stem else f"{base} ({n})"
        n += 1
    seen.add(out)
    return out


def _build_zip(entries: list[tuple[str, Path | None]], tmp_dir: Path) -> Path:
    """(파일 이름, 실물 경로 | None) → 임시 zip. 실물이 없는 산출은 「_빠진_파일.txt」 에 적는다(조용히 빼지 않는다)."""
    tmp_dir.mkdir(parents=True, exist_ok=True)
    now = time.time()
    for old in tmp_dir.glob("*.zip"):          # 보내다 끊긴 옛 묶음
        try:
            if now - old.stat().st_mtime > _TMP_MAX_AGE_S:
                old.unlink()
        except OSError:
            pass
    fd, name = tempfile.mkstemp(suffix=".zip", dir=tmp_dir)
    os.close(fd)
    seen: set[str] = set()
    missing: list[str] = []
    with zipfile.ZipFile(name, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1, allowZip64=True) as zf:
        for fname, path in entries:
            if path is None or not path.exists():
                missing.append(fname)
                continue
            zf.write(path, arcname=_arcname(fname, seen))
        if missing:
            zf.writestr(_arcname("_빠진_파일.txt", seen),
                        "아래 산출은 기록에는 있지만 저장소에 실물이 없어 넣지 못했습니다:\n" + "\n".join(missing) + "\n")
    return Path(name)


def _unlink(p: Path) -> None:
    try:
        p.unlink()
    except OSError:
        pass


@router.get("/dl/{token}")
async def redeem(token: str, db: AsyncSession = Depends(get_db)):
    """한 번 쓰는 주소로 받기 — 인증 머리 없이 연다(표가 곧 인증). 끝났거나 이미 쓴 표는 410, 읽을 수 없는 표 · 권한이 사라진 것은 404."""
    try:
        claims = links.redeem(token)
    except links.BadLink as exc:
        raise HTTPException(status.HTTP_410_GONE if exc.gone else status.HTTP_404_NOT_FOUND, str(exc))
    user = await db.get(User, claims["u"])
    if user is None or not user.is_active or (user.token_version or 0) != claims.get("tv", 0):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "내려받기 주소를 쓸 수 없습니다 — 다시 로그인한 뒤 화면에서 누르세요.")
    if claims["k"] == "file":
        f = await get_viewable_file(db, user, claims["s"], claims["f"])
        if f is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "파일을 찾을 수 없습니다.")
        path = storage.abs_path(f.rel_path)
        if not path.exists():
            raise HTTPException(status.HTTP_410_GONE, "파일 실물이 없습니다.")
        return FileResponse(path, filename=f.filename, media_type="application/octet-stream")
    job = await _viewable_job(db, user, claims["j"])
    if job is None or not job.output_file_ids:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "작업을 찾을 수 없습니다.")
    rows = {f.id: f for f in (await db.execute(select(SessionFile).where(SessionFile.id.in_(job.output_file_ids)))).scalars()}
    entries: list[tuple[str, Path | None]] = []
    for fid in job.output_file_ids:
        f = rows.get(fid)
        if f is None:
            entries.append((f"(지워진 파일 #{fid})", None))
            continue
        try:
            entries.append((f.filename, storage.abs_path(f.rel_path)))
        except ValueError:
            entries.append((f.filename, None))
    name = _outputs_name(job)
    await db.commit()     # 묶는 동안 트랜잭션을 쥐지 않는다(바뀐 것 목록의 울타리 — changes/services.py)
    zpath = await asyncio.to_thread(_build_zip, entries, settings.storage_dir / ".dl_tmp")
    return FileResponse(zpath, filename=name, media_type="application/zip", background=BackgroundTask(_unlink, zpath))
