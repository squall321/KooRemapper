# 내려받기 주소 REST — 인증된 요청이 한 번 쓰는 짧은 주소를 받고(POST …/link), 브라우저가 그 주소(GET /dl/{표})로 파일 · 산출 zip 을 흘려 받는다
"""표의 꼴 · 한 번 · TTL 은 app/shared/download_links.py 머리글. 받을 때 사용자 · 로그인 판 · 읽기 권한을 다시 본다 — 표를 낸 뒤 공개 범위가
닫혔으면 404. 산출 묶음은 zip 을 지으면서 흘려 보낸다(임시 파일 없음 · 1 MB 씩 — 다 지은 뒤 보내면 큰 산출에서 프록시 시간 한도에 걸리고
표는 이미 쓴 뒤라 다시 받을 길이 없었다). 동시에 짓는 묶음은 _ZIP_SLOTS 개까지(넘으면 429) — 자리는 받기(라우트)에서 잠금 안에 잡고 흘려 보내기
(생성기)가 끝나면 돌려준다. 응답이 끝내 시작되지 않은 자리는 _ZIP_LEASE_S 뒤 거둔다(예전엔 생성기가 시작할 때 세어, 같은 순간 들어온 받기가
모두 빈 자리로 보고 상한을 넘었다 — 검토 12-04).

받기(GET /dl/{표})의 실패는 브라우저가 화면으로 열면(Accept 에 text/html — 콘솔은 숨은 iframe 으로 연다) 같은 원천의 작은 오류 HTML
(`#dl-error` 에 글 · data-status 에 상태)로, 아니면 지금처럼 JSON 봉투로 낸다. 콘솔은 그 글을 읽어 화면에 말한다 — 예전엔 <a download> 로
열어 실패가 브라우저 내려받기 표시에만 남고 화면은 아무 말도 없었다(검토 12-04)."""
from __future__ import annotations

import html
import io
import itertools
import re
import threading
import time
import zipfile
from collections.abc import Iterator
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Job, SessionFile, User
from app.modules.sessions.services import get_viewable_file, get_viewable_session
from app.shared import download_links as links
from app.shared import storage
from app.shared.auth import get_current_user
from app.shared.responses import ok

router = APIRouter(tags=["downloads"])

_ZIP_SLOTS = 3                 # 동시에 짓는 산출 묶음 — 압축은 CPU 를 쓴다
_ZIP_LEASE_S = 30.0            # 잡고도 흘리기 시작하지 않은 자리를 거두는 때(응답이 끝내 시작되지 않으면 생성기의 finally 가 돌지 않는다)
_zip_slots: dict[int, float | None] = {}    # 자리 → 잡은 시각(아직 흘리지 않음) · None(흘리는 중)
_zip_seq = itertools.count(1)
_zip_lock = threading.Lock()
_CHUNK = 1 << 20


def _take_zip_slot() -> int | None:
    """묶음 자리 하나를 잡는다(잠금 안에서 세고 잡는다) — 다 찼으면 None. 오래 흘리지 않은 자리는 먼저 거둔다."""
    now = time.monotonic()
    with _zip_lock:
        for k, at in list(_zip_slots.items()):
            if at is not None and now - at > _ZIP_LEASE_S:
                del _zip_slots[k]
        if len(_zip_slots) >= _ZIP_SLOTS:
            return None
        k = next(_zip_seq)
        _zip_slots[k] = now
        return k


async def _viewable_job(db: AsyncSession, user: User, job_id: str) -> Job | None:
    """잡 읽기 관문(jobs/routes._require_viewable_job 과 같은 술어) — 주인이거나 잡이 든 세션이 보이면."""
    job = await db.get(Job, job_id)
    if job is not None and (job.user_id == user.id
                            or (job.session_id and await get_viewable_session(db, user, job.session_id) is not None)):
        return job
    return None


def _real_path(rel: str) -> Path:
    """저장 경로 → 실물 경로. 저장소 밖을 가리키는 행은 500 이 아니라 404 로."""
    try:
        return storage.abs_path(rel)
    except ValueError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "파일을 찾을 수 없습니다.") from None


def _link(token: str, filename: str) -> dict:
    # path 는 API 뿌리(/api/v1) 기준 — 콘솔이 제 API 주소(서브패스 배포 포함) 뒤에 붙인다
    return {"path": f"/dl/{token}", "filename": filename, "expires_in": links.TTL_S}


@router.post("/sessions/{session_id}/files/{file_id}/link")
async def file_link(session_id: str, file_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """세션 파일 하나의 내려받기 주소 — 60초 안에 한 번. 읽을 수 있는 파일만(세션이 보이면)."""
    f = await get_viewable_file(db, user, session_id, file_id)
    if f is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "파일을 찾을 수 없습니다.")
    if not _real_path(f.rel_path).exists():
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
    """zip 안 이름 — 하위 경로(sub/part.k)는 살리되 절대 경로 · .. 는 뗀다. 같은 이름은 (2) 를 붙인다(확장자는 마지막 마디에서만 — dir.v2/part
    가 dir (2).v2/part 가 되지 않게)."""
    parts = [p for p in re.split(r"[\\/]+", name) if p not in ("", ".", "..")]
    base = "/".join(parts) or "file"
    head, _, leaf = base.rpartition("/")
    stem, dot, ext = leaf.rpartition(".")
    out, n = base, 2
    while out in seen:
        leaf_n = f"{stem} ({n}).{ext}" if dot and stem else f"{leaf} ({n})"
        out = f"{head}/{leaf_n}" if head else leaf_n
        n += 1
    seen.add(out)
    return out


class _Sink(io.RawIOBase):
    """zipfile 이 쓰는 곳 — 쌓인 바이트를 생성기가 꺼내 보낸다. tell/seek 가 없어 zipfile 은 흘려 쓰기(데이터 서술자)로 짓는다."""

    def __init__(self) -> None:
        self.buf = bytearray()

    def writable(self) -> bool:
        return True

    def write(self, b) -> int:
        self.buf += b
        return len(b)

    def take(self) -> bytes:
        out = bytes(self.buf)
        self.buf.clear()
        return out


def _zip_stream(entries: list[tuple[str, Path | None]], slot: int | None = None) -> Iterator[bytes]:
    """(파일 이름, 실물 경로 | None) → zip 바이트를 1 MB 씩. 실물이 없는 산출은 「_빠진_파일.txt」 에 적는다(조용히 빼지 않는다).
    slot — 라우트가 잡은 자리(없으면 여기서 하나). 시작하면 「흘리는 중」 으로 표시하고(거두지 않는다) 끝나면(끊겨도) 돌려준다."""
    with _zip_lock:
        if slot is None:
            slot = next(_zip_seq)
        _zip_slots[slot] = None
    sink = _Sink()
    seen: set[str] = set()
    missing: list[str] = []
    try:
        with zipfile.ZipFile(sink, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1, allowZip64=True) as zf:
            for fname, path in entries:
                try:
                    src = open(path, "rb") if path is not None else None
                except OSError:
                    src = None
                if src is None:
                    missing.append(fname)
                    continue
                with src, zf.open(_arcname(fname, seen), "w", force_zip64=True) as dst:
                    while chunk := src.read(_CHUNK):
                        dst.write(chunk)
                        if len(sink.buf) >= _CHUNK:
                            yield sink.take()
                yield sink.take()
            if missing:
                zf.writestr(_arcname("_빠진_파일.txt", seen),
                            "아래 산출은 기록에는 있지만 저장소에 실물이 없어 넣지 못했습니다:\n" + "\n".join(missing) + "\n")
        yield sink.take()
    finally:
        with _zip_lock:
            _zip_slots.pop(slot, None)


def _wants_html(request: Request) -> bool:
    return "text/html" in (request.headers.get("accept") or "").lower()


def _error_page(code: int, message: str) -> HTMLResponse:
    """받기 실패를 화면용 작은 HTML 로 — 콘솔(숨은 iframe · 같은 원천)이 #dl-error 의 글을 읽고, 주소를 바로 연 사람도 글을 본다."""
    body = ('<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            '<title>내려받기 실패</title></head><body style="font-family:sans-serif;padding:2rem">'
            f'<p id="dl-error" data-status="{code}">{html.escape(message)}</p></body></html>')
    return HTMLResponse(body, status_code=code, headers={"Cache-Control": "no-store"})


@router.get("/dl/{token}")
async def redeem(token: str, request: Request, db: AsyncSession = Depends(get_db)):
    """한 번 쓰는 주소로 받기 — 인증 머리 없이 연다(표가 곧 인증). 끝났거나 이미 쓴 표는 410, 읽을 수 없는 표 · 권한이 사라진 것은 404,
    묶음 자리가 다 찼으면 429. 실패는 브라우저 화면 요청(Accept text/html)이면 오류 HTML, 아니면 JSON 봉투."""
    try:
        return await _redeem(token, db)
    except HTTPException as exc:
        if _wants_html(request):
            return _error_page(exc.status_code, str(exc.detail))
        raise


async def _redeem(token: str, db: AsyncSession):
    try:
        claims = links.redeem(token)
    except links.BadLink as exc:
        raise HTTPException(status.HTTP_410_GONE if exc.gone else status.HTTP_404_NOT_FOUND, str(exc))
    user = await db.get(User, claims["u"])
    if user is None or not user.is_active or (user.token_version or 0) != claims.get("tv", 0):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "내려받기 주소를 쓸 수 없습니다 — 다시 로그인한 뒤 화면에서 누르십시오.")
    if claims["k"] == "file":
        f = await get_viewable_file(db, user, claims["s"], claims["f"])
        if f is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "파일을 찾을 수 없습니다.")
        path = _real_path(f.rel_path)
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
    await db.commit()     # 보내는 동안 트랜잭션을 쥐지 않는다(바뀐 것 목록의 울타리 — changes/services.py)
    slot = _take_zip_slot()
    if slot is None:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "다른 산출 묶음을 짓는 중입니다 — 잠시 뒤 화면에서 다시 누르십시오.")
    # 파일 이름은 RFC 5987 꼴로(FileResponse 와 같다) — ASCII 이름이라 그대로도 된다
    return StreamingResponse(_zip_stream(entries, slot), media_type="application/zip",
                             headers={"Content-Disposition": f'attachment; filename="{name}"'})
