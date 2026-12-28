"""Async job worker — claims queued jobs and runs the KooRemapper binary.

Runs as a background asyncio task inside the API process (started in lifespan).
Concurrency is bounded by settings.worker_concurrency. Each job:
  1. atomic-claim (status queued→running)
  2. argbuild → argv + any written config.yaml
  3. snapshot session dir, run binary (cwd=session dir), capture stdout/stderr to files
     (through the KOORM_JOB_LAUNCHER command when set — it may run the binary on another node)
  4. register NEW files as session_files(kind=output, origin_job_id)
  5. status → succeeded|failed|canceled, exit_code, output_file_ids, error_summary
     (export_solver exit 3 = written with approximations → succeeded + a warning)
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
import shlex
import signal
import subprocess
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import func, select, text, update
from sqlalchemy.orm.exc import StaleDataError

from app.config import settings
from app.database import SessionLocal
from app.models import Job, RecipeRun, Session, SessionFile
from app.runner import catalog, confine, export_solver
from app.runner.argbuild import build_command
from app.runner.gmsh_probe import probe as gmsh_probe
from app.runner.kfile_inspect import inspect_kfile
from app.runner.log_warnings import log_warnings
from app.runner.newline_audit import audit_newlines
from app.runner.stcx_client import (StcxClient, StcxUploader, details_from_status, parse_status, parse_submit,
                                    registry_id_of, result_dir_of)
from app.shared import storage
from app.worker import plm_sync
from app.shared.buildinfo import build_info
from app.shared.errors import short_error
from app.shared.logctx import reset_correlator, set_correlator

logger = logging.getLogger("koorm.worker")

# 외부 잡 표식. Job.external_kind 에 들어가고, 고아 회수·세션 직렬화가 이 값으로 갈린다.
EXTERNAL_KIND = "stcx_mcp"
# 한 번의 폴링 스캔에서 볼 잡 수. 많이 잡으면 게이트웨이를 한꺼번에 두드린다.
_POLL_BATCH = 20

# job_id -> Popen, for cancellation
_running: dict[str, subprocess.Popen] = {}
# job_id -> stderr 파일 경로. **잡 행이 사라져도** 크래시를 적을 자리가 필요해서 둔다.
# 실측(2026-09-29): 잡이 도는 중에 세션이 지워지면 `ON DELETE CASCADE` 로 행이 사라지고,
# 복구가 `db.get(Job, jid)` 로 None 을 받아 아무것도 쓰지 못했다 — 잡 4건이 제품에서 흔적 없이
# 사라졌고 `error_summary='worker exception'` 인 잡은 **0건**이었다. 행에서 경로를 되찾을 수
# 없으므로 여기에 들고 있는다(`_running` 과 같은 규율).
_err_paths: dict[str, str] = {}
_stop = asyncio.Event()


def _env_snapshot() -> dict:
    """이 잡이 **어느 빌드·어느 환경**에서 돌았나. 기존 계산기를 그대로 쓴다 — 새로 세지 않는다.

    ⚠ gmsh 의 **경로는 담지 않는다.** 호스트 절대 경로라 번들로 내보낼 때 접어야 하고, 정작 그
    값은 이미 잡 stdout 에 찍힌다(`meshfix.cpp` 가 `Gmsh: <경로> (v…)` 를 낸다). 없는 정보를
    만드는 칸이 아니라, **바이너리 리비전**을 남기는 칸이다 — 배너는 상수 `Version 1.8.0` 이어서
    로그만으로는 어느 빌드였는지 알 수 없었다.

    `launcher` 는 실행기 명령 줄 그대로다(없으면 None). `host.nodename` 은 **API 노드**다 — 실행기를 쓰면
    job 이 실제로 돈 노드는 실행기가 `.job_<id>.node` 에 남기고, 잡이 끝난 뒤 `host.job_node` 로 옮긴다
    (`_job_node` — HWAX 답신 ③ 안 A, 10-23).
    `omp_num_threads` 는 바이너리가 받은 OpenMP 스레드 수다 — 실행기가 없으면 `_omp_threads` 가 정하고
    (운영자가 API 환경에 준 값이 있으면 그 값), 실행기가 있으면 실행기 몫이라 None 이다.
    """
    b = build_info(settings.kooremapper_bin)
    g = gmsh_probe(settings.kooremapper_bin)
    return {
        "binary": {
            "revision": b.get("revision"),
            "revision_describe": b.get("revision_describe"),
            "revision_matches_binary": b.get("revision_matches_binary"),
            "sha256": b.get("binary_sha256"),
            "mtime_utc": b.get("binary_mtime_utc"),
            "published_utc": b.get("published_utc"),
            "build_method": b.get("build_method"),
        },
        "gmsh": {"available": g.get("available"), "version": g.get("version")},
        "platform": {"app_env": settings.app_env},
        "host": {"nodename": os.uname().nodename},
        "launcher": settings.job_launcher or None,
        "omp_num_threads": (None if settings.job_launcher
                            else os.environ.get("OMP_NUM_THREADS") or _omp_threads()),
    }


def _omp_threads() -> int | None:
    """실행기가 없을 때 잡 하나가 쓸 OpenMP 스레드 수 — 코어 ÷ 동시 슬롯(10-23 결정 4B).

    OpenMP 를 쓰는 op(map · prestress 등)은 스레드 수를 주지 않으면 libgomp 가 코어를 **다** 쓴다. 슬롯이
    넷이면 그런 잡 넷이 32코어에 128스레드를 올려 서로 다툰다. 운영자가 API 환경에 `OMP_NUM_THREADS` 를
    줬으면 그 값을 존중한다(None — 환경을 건드리지 않는다). 코어는 이 프로세스가 쓸 수 있는 CPU 다(affinity).
    """
    if "OMP_NUM_THREADS" in os.environ:
        return None
    try:
        cores = len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        cores = os.cpu_count() or 1
    return max(1, cores // max(1, settings.worker_concurrency))


# 실행기가 남기는 노드 이름 한 줄(계약 — 노드 이름만, 영숫자 · `.` · `-` · `_`). 꼴이 아니면 적지 않는다.
_JOB_NODE_RE = re.compile(r"[A-Za-z0-9._-]{1,64}")


def _job_node(work_dir: Path, job_id: str) -> str | None:
    """실행기가 cwd 에 남긴 `.job_<id>.node` 의 첫 줄 — job 이 **실제로 돈** 노드. 없거나 꼴이 아니면 None."""
    try:
        with (work_dir / f".job_{job_id}.node").open("r", encoding="utf-8", errors="replace") as f:
            line = f.readline(256).strip()
    except OSError:
        return None
    return line if _JOB_NODE_RE.fullmatch(line) else None


def _note_crash(job_id: str, exc: BaseException) -> bool:
    """크래시를 **잡 행이 없어도 남는 자리**에 적는다. 파일에 적었으면 True.

    행이 사라지는 경우가 실제로 있다 — 잡이 도는 중에 세션을 지우면 `ON DELETE CASCADE` 로
    행이 날아가고 `UPDATE` 가 `StaleDataError` 를 낸다. 그때 DB 에만 쓰려 하면 아무것도 남지
    않는다(실측 4건).

    ⚠ **로그가 정본이다.** 처음 판은 "파일은 세션 삭제와 별개로 남는다" 고 보고 잡의 stderr
    파일에만 적었는데 **그것이 틀렸다.** `delete_session` 이 세션 폴더를 `shutil.rmtree` 로
    통째로 없앤다(`sessions/services.py:287-289`). 그러면 이 함수의 `open(path, "a")` 가
    `FileNotFoundError` 로 실패해서, 정작 이 함수가 대비하려던 바로 그 부류에서 아무것도 남지
    않는다(손으로 재현해 확인했다). 인스턴스 로그는 세션 삭제와 무관하게 남으므로 **먼저**
    로그에 적고, 파일은 보조 수단으로 둔다(세션이 살아 있는 크래시에서는 잡 옆에 남는 편이 낫다).
    """
    stale = isinstance(exc, StaleDataError)
    why = (
        "잡이 도는 중에 이 잡의 행이 사라졌습니다 — 세션 삭제(ON DELETE CASCADE)가 가장 흔한 원인입니다."
        if stale
        else "워커가 예외로 멈췄습니다."
    )
    logger.error("job %s crash: %s | %s: %s", job_id, why, type(exc).__name__, exc)
    path = _err_paths.get(job_id)
    if not path:
        return False
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        with open(path, "a", encoding="utf-8", errors="replace") as fh:
            fh.write(
                f"\n===== KOORM WORKER CRASH {stamp} =====\n"
                f"job    : {job_id}\n"
                f"reason : {why}\n"
                f"error  : {short_error(exc)}\n"           # 잡 주인이 읽는 로그 — 짧은 꼴(전문은 위 서버 로그, 재검토 11-14 P-05)
                f"=====================================\n"
            )
        return True
    except OSError as werr:
        # 세션 폴더가 이미 지워진 경우가 여기다 — 조용히 넘기면 위 로그만 남는데, 그것이 정본이다.
        logger.warning("job %s: 크래시 기록을 파일에 쓰지 못했다(%s) — 로그가 정본이다",
                       job_id, type(werr).__name__)
        return False


_unrecorded: dict[str, str] = {}        # DB 가 끊겨 실패를 적지 못한 잡 → 적을 글. 이어지면 고리가 적는다(_close_unrecorded)


async def _close_failed(db, jid: str, why: str) -> bool:
    """도는 잡의 행을 실패로 닫는다 — 레시피 잡이면 그 실행도(도는 채로 남아 끝 알림이 나지 않는다). 행이 없으면 False. 커밋은 부르는 쪽이 한다."""
    j = await db.get(Job, jid)
    if j is not None and j.status == "running":
        j.status, j.error_summary, j.finished_at = "failed", why, func.clock_timestamp()
        await db.execute(update(RecipeRun).where(RecipeRun.job_id == jid, RecipeRun.status.in_(("queued", "running")))
                         .values(status="failed", error=why, finished_at=func.clock_timestamp()).execution_options(synchronize_session=False))
    return j is not None


async def _close_unrecorded() -> None:
    """끊긴 동안 깨진 잡들을 닫는다 — 그대로 두면 API 를 다시 띄울 때까지 running 이고 그 세션의 다음 잡도 서 있다."""
    todo = dict(_unrecorded)
    async with SessionLocal() as db:
        for jid, why in todo.items():
            await _close_failed(db, jid, why)
        await db.commit()
    for jid in todo:
        _unrecorded.pop(jid, None)
    logger.warning("worker: recorded %d job(s) that failed while the database was away", len(todo))


async def _record_crash(jid: str, exc: Exception) -> None:
    """워커 예외로 깨진 잡을 남긴다 — 파일(잡 로그)에 먼저, 그다음 잡 행에(`failed` · 짧은 꼴의 `error_summary`).

    ⚠ **DB 에만 쓰려 하면 안 된다.** 잡 행은 도는 중에 사라질 수 있고(세션 삭제 + ON DELETE CASCADE) 그러면 복구가 None 을 받아 아무것도
    남기지 못한다. 실측 — 그렇게 사라진 잡 4건이 로그에만 있고 DB 에는 없었으며 `error_summary='worker exception'` 인 잡은 **0건**이었다
    (복구가 한 번도 성공한 적이 없다). 그래서 파일에 **먼저** 적는다.
    잡 주인이 읽는 두 자리(잡 로그 · `error_summary`)는 짧은 꼴이다 — 코드와 뜻만(사용자 결정 D10 ⑤). 예전엔 날것(「클래스: 전문」,
    2000자까지)이라 DB 오류면 SQL 문 · 매개변수 값이 실렸다(재검토 11-14 P-05). 전문은 서버 로그(`logger.exception`)에 있다.
    잡이 깨진 까닭이 DB 가 끊긴 것이면 여기서도 적지 못한다 — 들고 있다가 이어지면 적는다(12-26 — 행이 running 으로 남았다).
    """
    noted = _note_crash(jid, exc)
    why = f"worker exception: {short_error(exc)}"[:2000]
    try:
        async with SessionLocal() as db:
            there = await _close_failed(db, jid, why)
            await db.commit()
    except Exception as lost:
        _unrecorded[jid] = why
        logger.error("job %s: 실패를 잡 행에 적지 못했다(%s) — DB 가 이어지면 적는다", jid, type(lost).__name__)
        return
    if not there:
        # 행이 없다는 사실 자체가 진단이다 — 조용히 넘기지 않는다.
        # ⚠ 파일에 남겼다고 **단정하지 않는다.** 세션 폴더가 지워졌으면 못 남긴다.
        logger.error(
            "job %s crashed and its row is gone — %s",
            jid,
            ("진단을 %s 에도 남겼다" % _err_paths.get(jid)) if noted
            else "세션 폴더까지 지워져 파일에는 못 남겼다 — 위 crash 로그가 정본이다",
        )


async def _claim_one(db) -> str | None:
    """Atomically claim the oldest queued job whose session has no running job.

    Jobs in the SAME session are serialized: they share one work_dir, so running
    two concurrently would let one overwrite the other's config.yaml and mis-
    attribute outputs. Different sessions still run concurrently (up to the
    worker concurrency).

    ⚠ 외부 잡은 그 직렬화의 **이유에 해당하지 않는다.** 그것은 세션 work_dir 에 쓰지
    않고 다른 클러스터에서 돈다. 그런데도 막는 쪽에 세면, 몇 시간짜리 stcx 잡 하나가
    그 세션의 모든 로컬 작업을 그 시간 내내 잠근다 — 사용자에게는 "큐에 걸린 채로
    아무 일도 안 일어나는" 것으로 보인다."""
    row = (
        await db.execute(
            text(
                "UPDATE jobs SET status='running', started_at=now() "
                "WHERE id = (SELECT id FROM jobs q WHERE q.status='queued' "
                "AND NOT EXISTS (SELECT 1 FROM jobs r WHERE r.status='running' "
                "AND r.session_id = q.session_id AND r.external_kind IS NULL) "
                "ORDER BY q.created_at LIMIT 1 FOR UPDATE SKIP LOCKED) "
                "RETURNING id"
            )
        )
    ).first()
    await db.commit()
    return row[0] if row else None


def _kill_proc_group(proc: subprocess.Popen, sig: int) -> None:
    """Signal the whole process group (the binary + any children like gmsh),
    falling back to the direct child if the group can't be addressed."""
    try:
        os.killpg(os.getpgid(proc.pid), sig)
    except (ProcessLookupError, PermissionError, OSError):
        try:
            proc.send_signal(sig)
        except ProcessLookupError:
            pass


def _run_blocking(job_id: str, argv: list[str], cwd: Path, out_path: Path, err_path: Path) -> int:
    """Run the binary synchronously (called via asyncio.to_thread) — 세션 폴더에 가둔 채로(`runner/confine.py`)."""
    launcher = settings.job_launcher
    env = confine.clean_env()
    with confine.private_tmp() as tmp, out_path.open("w") as out, err_path.open("w") as err:
        if job_id in _CANCELED or _stop.is_set():       # 경로 검사 · 목록 훑기를 하는 사이에 취소 · 종료가 왔다 — 띄우지 않는다
            return -signal.SIGTERM
        cmd = confine.command(argv, tmp=tmp, rw=[cwd])
        if launcher:
            # 실행기가 노드를 골라 같은 이미지 · 같은 cwd 로 원래 명령을 띄운다. 앱은 노드를 모른다.
            # cwd · 로그 파일 · 프로세스 그룹은 그대로 준다 — 실행기가 그룹 리더가 된다.
            cmd = [*shlex.split(launcher), "--job-id", job_id, "--kind", argv[0], "--", *cmd]
        elif (threads := _omp_threads()) is not None:
            env["OMP_NUM_THREADS"] = str(threads)
        # start_new_session=True → the binary leads its own process group, so a
        # timeout/cancel can kill the whole group (incl. gmsh grandchildren).
        proc = subprocess.Popen(
            cmd, cwd=str(cwd), env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=err, text=True, start_new_session=True
        )
        _running[job_id] = proc
        if job_id in _CANCELED or _stop.is_set():       # 위에서 본 뒤 등록하기 전에 왔다 — 그쪽은 이 자식을 못 보았다
            _kill_proc_group(proc, signal.SIGTERM)
        try:
            return proc.wait(timeout=settings.job_timeout_sec)
        except subprocess.TimeoutExpired:
            if launcher:
                # ⚠ 실행기는 **TERM 먼저**다. 로컬에서는 바이너리가 그룹 리더라 wait() 가 돌아오면 바이너리도
                # 죽어 있지만, 실행기를 바로 죽이면 원격 job 은 실행기 쪽 임대가 끊을 때까지 계속 돈다. 그 사이
                # `_execute` 가 아직 쓰이는 파일을 출력으로 등록하고, 같은 세션의 다음 job 이 같은 폴더에서 먼저
                # 시작될 수 있다. TERM 을 받은 실행기는 원격이 끝난 것을 보고 나온다(계약 L6).
                _kill_proc_group(proc, signal.SIGTERM)
                try:
                    proc.wait(timeout=settings.job_term_grace_sec)
                except subprocess.TimeoutExpired:
                    _kill_proc_group(proc, signal.SIGKILL)
                    proc.wait()
            else:
                _kill_proc_group(proc, signal.SIGKILL)
                proc.wait()
            # 값과 손잡이 이름을 표지 **앞** 줄에 — 잡 요약(stderr 꼬리)에 실린다(포털 time-limits 1-2). 마지막 줄 `[timeout exceeded]`
            # 는 HWAX 실행기 계약(K2 · V7)이 약속한 그대로 둔다.
            err.write(f"\n전처리 잡이 {settings.job_timeout_sec}초 벽시계에 걸렸습니다(KOORM_JOB_TIMEOUT_SEC)\n[timeout exceeded]\n")
            return 124
        finally:
            _running.pop(job_id, None)


def _is_external(op: str) -> bool:
    entry = catalog.get_operation(op)
    return bool(entry) and entry.get("invocation") == "external"


def _stcx() -> StcxClient:
    return StcxClient(settings.gateway_mcp, settings.gateway_pat)


async def _upload_token(db, job: Job) -> dict:
    """덱 올리기에 실을 신원 — 스위치(`stcx_upload_delegated`)가 꺼져 있으면 없음(`token: None` — 예전처럼 이름 없이), 켜져 있으면
    잡 소유자의 위임 토큰(kst_ — 7-1 과 같은 KooSlurm 위임 창구 · 들고 있는 것이 살아 있으면 그것). 받지 못하면 실패를 돌려준다 —
    이름 없이 올려 401 을 받느니 까닭을 말하고 잡을 닫는다(사용자 결정 12-03 D5)."""
    if not settings.stcx_upload_delegated:
        return {"ok": True, "token": None}
    if not str(settings.kooslurm_sso_secret or "").strip():
        return {"ok": False, "error": "not_configured", "detail": "KOORM_KOOSLURM_SSO_SECRET 가 비었습니다(위임 창구 공유 비밀)"}
    from app.models import User
    from app.worker.postprocess_return import _owner_token
    owner = await db.get(User, job.user_id)
    email = owner.email if owner is not None else None
    # 위임 창구를 부르고 덱을 올리는 동안 트랜잭션을 열어 두지 않는다 — 바뀐 것 목록의 울타리가 멈추고 유휴 한도에 끊긴다
    await db.commit()
    if not email:
        return {"ok": False, "error": "no_owner", "detail": "잡 소유자의 이메일이 없습니다"}
    got = await _owner_token(email)
    return {"ok": True, "token": got["token"], "fresh": bool(got.get("fresh")), "email": email} if got.get("ok") else got


def _drop_rejected(tok: dict, reply: dict) -> bool:
    """올리기 · 지우기가 위임 토큰으로 401 · 403 을 받았으면 그 토큰을 들고 있는 자리(`postprocess_return._TOKENS`)에서 버리고 True.
    그사이 다른 곳이 새로 받아 둔 토큰은 두고 거절된 그 토큰만 버린다."""
    if reply.get("ok") or reply.get("error") not in ("http_401", "http_403") or not tok.get("token"):
        return False
    from app.worker import postprocess_return as pr
    hit = pr._TOKENS.get(tok["email"])
    if hit and hit[0] == tok["token"]:
        pr._TOKENS.pop(tok["email"], None)
    return True


async def _token_after_reject(tok: dict, reply: dict) -> dict | None:
    """올리기 · 지우기가 위임 토큰으로 401 · 403 을 받았다 — 들고 있던 토큰을 버리고, 그것이 들고 있던 것(fresh 아님)이면 한 번 새로 받아
    돌려준다(부르는 쪽이 한 번만 다시 한다). 같은 사람 · 같은 이름으로 다른 곳(7-1 확인 · 다른 잡)이 다시 받으면 들고 있던 것은 회수된다 —
    버리지 않으면 들고 있는 동안(최대 10분) 그 사람의 잡이 모두 같은 토큰으로 실패했다(검토 3차). 7-1 확인(`postprocess_return._step`)과
    같은 꼴이다. 다시 할 까닭이 없으면 None — 성공 · 다른 오류 · 이름 없이 올림 · 방금 받은 토큰도 거절됨(그때는 지금처럼 실패한다)."""
    if not _drop_rejected(tok, reply) or tok.get("fresh"):
        return None
    from app.worker import postprocess_return as pr
    got = await pr._owner_token(tok["email"])
    return {"ok": True, "token": got["token"], "fresh": bool(got.get("fresh")), "email": tok["email"]} if got.get("ok") else got


async def _upload_deck(model_path: Path, job_id: str, token: str | None) -> dict:
    uploader = StcxUploader(settings.stcx_backend_url, token=token)
    try:
        return await uploader.upload(model_path, job_id=job_id)
    finally:
        await uploader.close()


async def _delete_upload(upload_id: str, token: str | None) -> dict:
    uploader = StcxUploader(settings.stcx_backend_url, token=token)   # 지우기는 올린 사람만 — 같은 신원
    try:
        return await uploader.delete(upload_id)
    finally:
        await uploader.close()


def _fail(job: Job, why: str) -> None:
    job.status = "failed"
    job.error_summary = why[:2000]
    job.finished_at = func.clock_timestamp()


def _next_poll_delay(prev: int | None) -> int:
    """처음엔 자주, 그다음 늘린다. 시간 단위 잡을 30초마다 두드리지 않는다."""
    lo, hi = settings.stcx_poll_min_sec, settings.stcx_poll_max_sec
    return lo if not prev else min(int(prev) * 2, hi)


# ── stcx 인자 매핑 (요청서 §2) ─────────────────────────────────────────────
# 우리 폼 이름 → 받는 쪽(`fullangle_drop_simulation`) 이름.
# **여기 없는 것은 보내지 않는다** — 받는 쪽 스키마가 `additionalProperties: False` 라
# 모르는 인자를 보내면 제출이 통째로 거절된다(조용히 버려지지는 않는다).
STCX_ARG_MAP: dict[str, str] = {
    "num_directions": "num_angles",
    "height": "drop_height_mm",
    "t_final": "simulation_time_s",
    "drop_surface": "drop_surface_type",
    "ncpu": "ncpu",
    "memory": "memory",
    "time_limit": "time_limit",
    "postprocess_enabled": "enable_postprocess",
    "auto_deep": "auto_deep",
    "auto_sphere": "auto_sphere",
    "yield_stress_mpa": "yield_stress_mpa",
}
# `project_name` 은 이 중 먼저 값이 있는 것을 쓴다.
STCX_PROJECT_KEYS = ("scenario_name", "job_name")
# 이번 판에 보낼 수 있는 폼 칸 전부. 나머지가 값으로 들어오면 **거절**한다.
STCX_SUPPORTED = frozenset({"model", *STCX_ARG_MAP, *STCX_PROJECT_KEYS})

_INCLUDE_TOKEN = b"*INCLUDE"


def _deck_has_include(path: Path, chunk: int = 4 << 20) -> bool:
    """덱 **전체**에서 줄머리의 `*INCLUDE` 를 찾는다.

    ⚠ `session_files.meta["includes"]` 를 쓰지 않는다 — 그 값은 맨 `*INCLUDE` 이름만 싣고(`_PATH` ·
    `_TRANSFORM` 은 없다), 정본인 modelmeta 닫힘(덱 전체)이 없으면(옛 바이너리 · 실패 · 시간 넘김)
    **앞 8MB 만** 보는 훑기로 되돌아간다(`kfile_inspect._scan_keywords` 의 `max_bytes` · 2026-12-12 Q4).
    큰 덱에서 뒤쪽 `*INCLUDE` 를 놓치면 **반쪽
    모델이 stcx 로 올라가 조용히 틀린 결과**가 나온다. 제출 한 번에 GB 를 나르는 길이므로
    전수 훑는 값은 싸다.

    `$` 로 주석 처리된 줄은 넘긴다. `*INCLUDE_PATH`·`*INCLUDE_TRANSFORM` 도 걸리는데,
    그것들도 바깥 파일을 전제하므로 막는 쪽이 맞다. 청크 경계에서는 안전한 방향으로
    (막는 쪽으로) 틀릴 수 있다.
    """
    tail = b""
    with path.open("rb") as fh:
        while True:
            buf = fh.read(chunk)
            if not buf:
                return False
            hay = (tail + buf).upper()
            pos = hay.find(_INCLUDE_TOKEN)
            while pos != -1:
                head = hay.rfind(b"\n", 0, pos) + 1
                if hay[head:pos].strip(b" \t") == b"":      # 줄머리에서 공백만 지나왔다
                    return True
                pos = hay.find(_INCLUDE_TOKEN, pos + 1)
            tail = hay[-(len(_INCLUDE_TOKEN) - 1):]


def _stcx_tool_args(args: dict, *, job: Job, model_file_path: str) -> dict:
    """폼 값을 받는 쪽 이름으로 옮긴다. `work_dir` 는 **잡마다 고유**해야 한다."""
    out: dict = {
        # ★고유해야 하는 이유 — 받는 쪽은 `work_dir/<model_file>` 이 이미 있으면 새 덱을
        #   조용히 무시한다(`fullangle_drop_simulation/latest/script.sh:46-52`).
        "work_dir": f"{settings.stcx_work_root.rstrip('/')}/{job.id}",
        "lstc_license_ip": settings.stcx_lstc_ip.strip(),
        "model_file_path": model_file_path,
    }
    for ours, theirs in STCX_ARG_MAP.items():
        v = args.get(ours)
        if v not in (None, ""):
            out[theirs] = v
    for key in STCX_PROJECT_KEYS:
        if args.get(key):
            out["project_name"] = str(args[key])
            break
    return out


def _stcx_disabled() -> list[str]:
    """비어서 이 작업을 꺼 놓는 설정 이름들. 비면 **조용히 성공하지 않고** 실패한다."""
    return [name for name, value in (
        ("KOORM_GATEWAY_PAT", settings.gateway_pat),
        ("KOORM_STCX_BACKEND_URL", settings.stcx_backend_url),
        ("KOORM_STCX_WORK_ROOT", settings.stcx_work_root),
        ("KOORM_STCX_LSTC_IP", settings.stcx_lstc_ip),
    ) if not str(value or "").strip()]


async def _submit_external(db, job: Job, work_dir: Path) -> None:
    """stcx 로 **덱을 올린 뒤** 제출하고, 이 잡을 **running 인 채로** 둔다(폴링이 마무리한다).

    ★예전에는 파일을 나르지 않고 이 서버의 절대경로를 넘겼다 — 두 쪽이 같은 경로를 본다는
    전제였는데 사실이 아니다. cae00 `/data` 는 로컬 디스크, stcx `/data` 는 다른 NFS 다.
    """
    # 읽기는 끝났다(잡 · 세션 — `_execute`) — 덱을 훑고(GB) 올리고 제출하는 동안 트랜잭션을 열어 두지 않는다. 열어 두면 바뀐 것 목록의
    # 울타리가 그 시작에 멈추고(changes/services.py 머리글 · 검토 2차) 유휴 한도(db_idle_in_txn_timeout_s)를 넘는 올리기는 DB 가 접속을
    # 끊어 제출 기록을 못 적는다. 잡에는 아직 고친 칸이 없다 — 아래 쓰기는 저마다 새 트랜잭션에서 커밋한다.
    await db.commit()
    args = dict(job.args or {})
    errs = catalog.validate_args(job.operation, args)
    if errs:
        _fail(job, "; ".join(errs))
        await db.commit()
        return

    off = _stcx_disabled()
    if off:
        _fail(job, "stcx 제출이 꺼져 있습니다 — " + " · ".join(off) + " 가 비었습니다")
        await db.commit()
        return

    # 경로 탈출 방어 — 이름 성분만 남긴다(업로드 이름은 사용자가 준다).
    name = Path(str(args.get("model") or "")).name
    model_path = work_dir / name
    if not name or not model_path.is_file():
        _fail(job, f"모델 파일을 찾을 수 없습니다: {args.get('model')!r}")
        await db.commit()
        return

    # 이번 판이 못 보내는 옵션 — **조용히 버리지 않는다.** 화면에서 고른 값이 해석에 아무
    # 영향을 안 주는데 잡은 성공하는 것이 가장 나쁘다(실제로 한 번 그랬다).
    extra = sorted(k for k, v in args.items()
                   if k not in STCX_SUPPORTED and v not in (None, "", [], {}))
    if extra:
        _fail(job, "이번 판에서 stcx 가 받지 않는 옵션입니다 — " + " · ".join(extra)
                   + ". 각도 방식·공차·DR·접촉·연속 낙하는 다음 판입니다(조용히 버리지 않습니다)")
        await db.commit()
        return

    # 받는 쪽은 **모델 파일 하나**만 받는다 — 인클루드가 있으면 반쪽 모델이 올라간다.
    if await asyncio.to_thread(_deck_has_include, model_path):
        _fail(job, "*INCLUDE 가 있는 덱은 아직 stcx 로 못 보냅니다 — 받는 쪽은 모델 파일 하나만"
                   " 받습니다. `extract-parts` 로 인클루드를 펼쳐 **홀로 서는 덱**을 만들어 올리십시오")
        await db.commit()
        return

    # ① 반입 — stcx 는 이 서버의 경로를 못 연다. 대시보드 SSO 를 켠 박스는 잡 소유자의 위임 토큰으로 올린다(12-03 D5).
    tok = await _upload_token(db, job)
    if not tok["ok"]:
        _fail(job, f"덱 반입 신원을 받지 못했습니다({tok.get('error')}): {str(tok.get('detail'))[:300]}")
        await db.commit()
        return
    up = await _upload_deck(model_path, str(job.id), tok["token"])
    again = await _token_after_reject(tok, up)      # 들고 있던 토큰이 회수됐으면 버리고 새로 받아 한 번 더
    if again is not None:
        if not again["ok"]:
            _fail(job, f"덱 반입 신원을 받지 못했습니다({again.get('error')}): {str(again.get('detail'))[:300]}")
            await db.commit()
            return
        tok = again
        up = await _upload_deck(model_path, str(job.id), tok["token"])
        _drop_rejected(tok, up)                     # 다시 받은 것도 거절되면 버리기만 한다(다시 하지 않는다 — 다음 잡이 새로 받는다)
    if not up.get("ok"):
        _fail(job, f"덱 반입 실패({up.get('error')}): {str(up.get('detail'))[:400]}")
        await db.commit()
        return

    # ② 제출
    tool_args = _stcx_tool_args(args, job=job, model_file_path=up["file_path"])
    client = _stcx()
    try:
        res = await client.submit_fullangle_drop(tool_args, dry_run=False)
        parsed = parse_submit(res.get("result")) if res.get("ok") else {"ok": False}
        if not parsed.get("ok"):
            # ★**다시 제출하지 않는다.** 끊긴 것은 응답뿐이고 제출은 됐을 수 있다. 그리고 더
            #   나쁜 것 — 두 번째 제출은 첫 번째가 `work_dir` 에 둔 **묵은 덱**으로 돈다
            #   (`script.sh:46-52` 가 이미 있는 파일을 그냥 쓴다). 그래서 먼저 찾아본다.
            found = await client.job_status(work_dir=tool_args["work_dir"])
            recovered = registry_id_of(found.get("result")) if found.get("ok") else None
            if recovered in (None, ""):
                why = (f"제출 실패({res.get('error')}): {str(res.get('detail'))[:300]}"
                       if not res.get("ok")
                       else f"제출 응답을 해석하지 못했습니다({parsed.get('error')}):"
                            f" {str(parsed.get('detail'))[:300]}")
                _fail(job, why)
                await db.commit()
                return
            logger.warning("job %s: 제출 응답은 못 받았지만 레지스트리 %s 를 찾았다 — 재제출하지 않는다",
                           job.id, recovered)
            parsed = {"ok": True, "registry_id": recovered, "job_id": "",
                      "work_dir": tool_args["work_dir"], "output_dir": "",
                      "sphere_report_path": "",
                      "result_dir": result_dir_of(found.get("result")),
                      "detail": "recovered_by_work_dir"}
    finally:
        await client.close()

    delay = _next_poll_delay(None)
    job.external_kind = EXTERNAL_KIND
    job.external_ref = {
        # ⚠ `registry_id` 가 지목용이다. `slurm_job_id` 는 사람이 보는 값일 뿐이다 —
        #   받는 쪽 `job_status` 응답의 `job_id` 는 **레지스트리 행 id** 라 이름이 겹친다.
        "registry_id": parsed["registry_id"],
        "slurm_job_id": parsed.get("job_id") or None,
        "work_dir": parsed.get("work_dir") or tool_args["work_dir"],
        "output_dir": parsed.get("output_dir") or None,
        "sphere_report_path": parsed.get("sphere_report_path") or None,
        "result_dir": parsed.get("result_dir") or None,      # 결과를 가져올 때의 기준
        "model_source": parsed.get("model_source") or None,
        "model_path": str(model_path),
        "uploaded_path": up["file_path"],
        "uploaded_bytes": up.get("bytes"),
        "upload_id": up.get("upload_id") or None,     # 지우기가 실패했을 때 사람이 다시 지울 손잡이
        "submitted": str(parsed.get("detail", ""))[:2000],
        "poll_interval": delay,
    }
    job.external_poll_at = datetime.now(timezone.utc) + timedelta(seconds=delay)
    job.progress = 5
    job.resolved_cmd = {"external": EXTERNAL_KIND, "tool": "fullangle_drop_simulation",
                        "work_dir": tool_args["work_dir"],
                        "model_file_path": up["file_path"]}
    await db.commit()
    logger.info("external job %s submitted → registry %s (slurm %s)",
                job.id, parsed["registry_id"], parsed.get("job_id") or "-")
    if parsed.get("model_source") == "existing":
        # `work_dir` 이 잡마다 고유하니 늘 "copied" 여야 한다. existing 이면 받는 쪽이 올린 덱 대신
        # 작업 폴더에 이미 있던 덱으로 돌았다 — 결과가 이 잡의 덱 것이 아닐 수 있다.
        logger.warning("job %s: stcx 가 작업 폴더 %s 에 이미 있던 덱을 썼다(model_source=existing)"
                       " — 올린 덱이 아닐 수 있다", job.id, tool_args["work_dir"])

    # ③ 반입 정리 — 업로드는 잡마다 따로 쌓이는데 잡은 그것을 **다시 보지 않는다.** 받는 쪽
    #   도구가 스테이징으로 복사하고(`prepare_model_workdir`), backend 에는 그 **사본**을
    #   보낸다(`fullangle_drop_simulation/latest/script.sh`). `registry_id` 는 그 뒤에야 생기므로
    #   그것이 있다는 것이 복사가 끝났다는 근거다 — 못 받았으면 위에서 실패로 닫혀 여기 안 온다.
    #   잡을 **먼저 커밋하고** 지운다. 지우기가 걸리거나 실패해도 제출 기록은 남고, 경고뿐이다.
    gone = await _delete_upload(str(up.get("upload_id") or ""), tok["token"])
    # 올릴 때 받은 토큰도 제출하는 사이 회수될 수 있다 — 지금은 들고 있던 것으로 보고 거절되면 새로 받아 한 번 더(못 받으면 아래 경고)
    again = await _token_after_reject({**tok, "fresh": False}, gone)
    if again is not None and again["ok"]:
        gone = await _delete_upload(str(up.get("upload_id") or ""), again["token"])
        _drop_rejected(again, gone)
    if not gone.get("ok"):
        logger.warning("job %s: stcx 업로드 %s 를 지우지 못했다(%s): %s — 잡에는 영향 없음",
                       job.id, up.get("upload_id") or "-", gone.get("error"),
                       str(gone.get("detail"))[:200])


async def _poll_external_once() -> int:
    """기한이 된 외부 잡의 상태를 한 번씩 본다. 돌본 개수를 돌려준다."""
    now = datetime.now(timezone.utc)
    async with SessionLocal() as db:
        due = (await db.execute(
            select(Job).where(Job.status == "running",
                              Job.external_kind == EXTERNAL_KIND,
                              Job.external_poll_at.is_not(None),
                              Job.external_poll_at <= now)
            .order_by(Job.external_poll_at).limit(_POLL_BATCH)
        )).scalars().all()
        if not due:
            return 0
        # 읽기를 끝낸다 — stcx 를 잡마다 한두 번 부르는 동안 트랜잭션을 열어 두지 않는다(울타리 · 검토 2차). 아래 고침은 메모리에만 하고
        # 마지막 커밋이 새 트랜잭션에서 한꺼번에 적는다(끝난 시각은 그 트랜잭션 안의 clock_timestamp — 예전과 같은 한 커밋).
        await db.commit()
        client = _stcx()
        try:
            for job in due:
                ref = dict(job.external_ref or {})
                rid = ref.get("registry_id")
                where = str(ref.get("work_dir") or "")
                # 끝났는지 판정할 근거(`slurm_job_ids`)가 옛 판 상태 응답에는 없다 — 그때는 두 번 부른다(이유는 `parse_status`
                # 의 주석). 상태 응답이 낱말과 id 목록을 함께 실으면(KR-10 판) 두 번째 부름을 건너뛴다(12-03 D22).
                status = await client.job_status(rid, work_dir=where)
                own = details_from_status(status.get("result")) if status.get("ok") else None
                details = ({"ok": True, "result": own} if own is not None
                           else await client.job_details(rid, work_dir=where))
                if not status.get("ok") or not details.get("ok"):
                    verdict = {
                        "state": "unknown",
                        "reason": status.get("error") or details.get("error") or "call_failed",
                        "raw": str(status.get("detail") or details.get("detail") or "")[:500],
                    }
                else:
                    verdict = parse_status(status["result"], details["result"])
                state = verdict["state"]
                if state == "succeeded":
                    job.status, job.progress = "succeeded", 100
                    job.finished_at = func.clock_timestamp()   # 이 잡을 적는 트랜잭션 안의 시각(스캔 첫 시각은 그 앞이다)
                elif state == "failed":
                    job.status = "failed"
                    job.error_summary = (f"클러스터 잡 {rid} 실패 — 각도 {verdict['runs_failed']} 개 실패(드라이버 잡은 끝났습니다)"
                                         if verdict.get("runs_failed") else
                                         f"클러스터 잡 {rid} 실패 — slurm 상태 {verdict.get('slurm')}")
                    job.finished_at = func.clock_timestamp()   # 이 잡을 적는 트랜잭션 안의 시각(스캔 첫 시각은 그 앞이다)
                else:
                    # **모르면 접지 않는다.** 도구가 고장 난 것과 잡이 끝난 것을 같은 모양으로
                    # 만들지 않는다 — 다음에 다시 본다. 대신 왜 몰랐는지는 남겨 화면에 뜨게 한다.
                    ref["last_unknown"] = verdict.get("reason") or "unparsed"
                    ref["unknown_count"] = int(ref.get("unknown_count") or 0) + (
                        1 if state == "unknown" else 0)
                delay = _next_poll_delay(ref.get("poll_interval"))
                ref["poll_interval"] = delay
                ref["last_state"] = state
                # 요청서 §4 — 종료 판정을 고치려면 **실제 응답**이 필요하다. 매번 남긴다.
                ref["last_raw"] = verdict.get("raw") or ""
                job.external_ref = ref
                job.external_poll_at = (None if job.status != "running"
                                        else now + timedelta(seconds=delay))
        finally:
            await client.close()
        await db.commit()
        return len(due)


async def _register_file(
    db, session, name: str, fpath: Path, *, kind: str, job_id: str, inspect: bool = True
) -> int:
    """세션 디렉터리의 파일 하나를 session_files 에 등록(있으면 갱신)하고 id 를 돌려준다.

    산출물 등록과 설정 파일 등록이 같은 일을 하므로 한 자리로 모은다.
    `inspect=False` 는 K파일이 아닌 것(config.yaml 등)용 — `info` 를 돌려 봐야 실패만 한다.
    """
    # Offload hashing + the `info` subprocess off the event loop so registration
    # doesn't stall the API (worker shares the loop).
    sha = await asyncio.to_thread(storage.sha256_of, fpath)
    meta = await asyncio.to_thread(inspect_kfile, fpath) if inspect else None
    existing = (
        await db.execute(
            select(SessionFile).where(
                SessionFile.session_id == session.id,
                SessionFile.filename == name,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        existing.kind = kind
        existing.origin_job_id = job_id
        existing.size_bytes = fpath.stat().st_size
        existing.sha256 = sha
        if meta is not None:
            existing.meta = meta
        await db.flush()
        return existing.id
    row = SessionFile(
        session_id=session.id,
        filename=name,  # may include a subdir (posix) for nested files
        rel_path=f"{session.storage_path}/{name}",
        kind=kind,
        origin_job_id=job_id,
        size_bytes=fpath.stat().st_size,
        sha256=sha,
        meta=meta,
    )
    db.add(row)
    await db.flush()
    return row.id


VARIANT_OP = "deck_variants"
VARIANT_KIND = "variant"
_DECK_EXTS = (".k", ".key", ".dyn")


def _output_kind(job: Job, name: str) -> str:
    """잡 산출의 파일 종류 — 일괄 덱 op 이 산출 뿌리(output) 아래 쓴 덱은 variant(사용자 결정 12-12 DF-RL 4 「새 종류 variant」 — 입력 덱으로
    세지 않고, 고른 후보만 promote_variant 로 자식 세션이 된다), 보고 JSON 과 그 밖은 output."""
    if job.operation != VARIANT_OP:
        return "output"
    root = str((job.args or {}).get("output") or "variants").strip("/")
    return VARIANT_KIND if name.startswith(f"{root}/") and name.lower().endswith(_DECK_EXTS) else "output"


async def _execute(job_id: str) -> None:
    async with SessionLocal() as db:
        job = await db.get(Job, job_id)
        if job is None:
            return
        session = await db.get(Session, job.session_id)
        if session is None:
            job.status = "failed"
            job.error_summary = "session not found"
            job.finished_at = func.clock_timestamp()
            await db.commit()
            return

        work_dir = storage.ensure_session_dir(session.user_id, session.id)

        # 후처리 예약도 외부 잡이지만 stcx 제출이 아니다 — 귀환 매니페스트를 기다릴 뿐이다.
        # (그쪽 모듈이 이 모듈을 가져다 쓰므로 순환을 피해 여기서 들인다.)
        if job.operation == "postprocess":
            from app.worker import postprocess_return
            await postprocess_return.start(db, job)
            return

        # 외부 작업은 여기서 갈라 나간다 — 로컬 바이너리를 부르지 않는다.
        if _is_external(job.operation):
            await _submit_external(db, job, work_dir)
            return

        # 레시피 실행도 바이너리가 아니다 — 격리 샌드박스에서 파이썬 함수를 돌린다.
        # execute_run 이 RecipeRun 과 Job 상태를 모두 적는다(여기선 바로 반환).
        if job.operation == "recipe":
            from app.modules.recipes import services as recipe_svc
            await recipe_svc.execute_run(db, job)
            return

        built = build_command(job.operation, job.args or {}, work_dir)
        if built.error:
            job.status = "failed"
            job.error_summary = built.error
            job.resolved_cmd = {"error": built.error}
            job.finished_at = func.clock_timestamp()
            await db.commit()
            return

        # 접수 때 본 것을 돌리기 직전에 한 번 더 본다 — 그사이 파일이 바뀌었거나, 접수를 거치지 않은 잡(자동 반입)일 수 있다.
        refused = await asyncio.to_thread(confine.refusal, work_dir, job.args or {})
        if refused:
            job.status = "canceled" if job_id in _CANCELED else "failed"
            _CANCELED.discard(job_id)
            job.error_summary = refused
            job.finished_at = func.clock_timestamp()
            await db.commit()
            return

        job.resolved_cmd = {"argv": built.argv, "written_files": list(built.written_files)}
        out_path = work_dir / f".job_{job_id}.out"
        err_path = work_dir / f".job_{job_id}.err"
        job.stdout_path = str(out_path)
        job.stderr_path = str(err_path)
        # 행이 사라져도 크래시를 적을 자리를 알아야 한다(`_err_paths` 주석 참조).
        _err_paths[job_id] = str(err_path)
        job.env_snapshot = _env_snapshot()
        await db.commit()

        # 플랫폼이 만든 설정 파일(config.yaml 등)을 **파일 목록에 올린다.**
        # ⚠ 아래 스냅샷에 맡기면 안 된다 — build_command 가 이미 썼으므로 `before` 에 들어가
        # '새 파일'로 안 잡힌다. 그래서 디스크에는 있는데 목록·다운로드에는 영영 안 보였다.
        # kind 는 output 이 아니라 **generated** 다. 바이너리의 산출물이 아니라 플랫폼이 만든 입력이다.
        # (내용은 jobs.args 로도 복원되지만, 실제로 무엇이 실행됐는지는 이 파일이 정본이다.)
        for wname in built.written_files:
            wpath = work_dir / wname
            if not wpath.is_file():
                continue
            await _register_file(
                db, session, wname, wpath, kind="generated", job_id=job_id, inspect=False
            )
        await db.commit()

        # snapshot existing files (name -> mtime) to detect outputs (recursive —
        # some ops write into subdirs; paths are relative to the session dir). We
        # track mtime so an op that OVERWRITES an existing file (same name) is
        # still detected as an output, not silently missed.
        def _snap() -> dict[str, float]:
            return {
                p.relative_to(work_dir).as_posix(): p.stat().st_mtime
                for p in work_dir.rglob("*")
                if p.is_file()
            }

        before = _snap()

        # 개행 왕복 대조용 — 이 잡이 **덮어쓰기 전** 메타다. 디스크는 곧 바뀌지만 DB 행은
        # `_register_file` 이 갱신하기 전까지 옛 값을 들고 있으므로, 여기서 떠 두면 된다.
        # 칸만 읽는다 — 행 객체를 잡이 도는 내내 들고 있으면 뒤의 읽기가 옛 값을 돌려준다.
        rows_before = (await db.execute(select(SessionFile.filename, SessionFile.meta, SessionFile.kind, SessionFile.sha256)
                                        .where(SessionFile.session_id == session.id))).all()
        nl_before = {name: (meta or {}) for name, meta, _, _ in rows_before}
        inputs_before = {name for name, _, kind, _ in rows_before if kind == "input"}
        shas_before = {name: sha.lower() for name, _, _, sha in rows_before if sha}

        # 바이너리가 도는 동안 읽기 트랜잭션을 열어 두지 않는다 — 위 SELECT 가 연 트랜잭션이 잡 시간(최대 job_timeout_sec) 내내
        # 열려 있으면 바뀐 것 목록이 그 시작 시각에서 멈춘다(열린 트랜잭션의 울타리 — changes/services.py 머리글).
        await db.commit()

        try:
            exit_code = await asyncio.to_thread(
                _run_blocking, job_id, built.argv, work_dir, out_path, err_path
            )
        except FileNotFoundError as exc:
            logger.error("job %s: 실행 파일을 찾지 못했다 — %s", job_id, exc)
            job.status = "failed"
            job.error_summary = short_error(exc)           # 짧은 꼴 — 서버 경로는 위 로그에(재검토 11-14 P-05)
            job.finished_at = func.clock_timestamp()
            await db.commit()
            return

        canceled = job_id in _CANCELED
        _CANCELED.discard(job_id)

        # job 이 실제로 돈 노드(실행기가 남긴 한 줄). `nodename`(API 노드)은 그대로 둔다 — 같은 칸이 잡마다
        # 다른 뜻이 되지 않게 칸을 더한다(HWAX 답신 ③ 안 A). JSONB 는 새 dict 로 바꿔 넣어야 저장된다.
        snap = dict(job.env_snapshot or {})
        snap["host"] = {**(snap.get("host") or {}), "job_node": _job_node(work_dir, job_id)}
        job.env_snapshot = snap

        # register outputs: files that are new OR whose mtime advanced (overwritten
        # by this run). For an overwritten file, update the existing row instead of
        # inserting a duplicate.
        after = _snap()
        changed = sorted(
            n for n, mt in after.items()
            if n not in before or mt > before[n]
        )
        output_ids: list[int] = []
        for name in changed:
            base = name.rsplit("/", 1)[-1]
            if base.startswith(".job_"):  # our log files
                continue
            # NFS 는 열린 채로 지운 파일을 `.nfs<16진수>` 로 남겼다가 닫힐 때 지운다 — 곧 사라질 그 파일을
            # 산출로 올리지 않는다(HWAX 답신 ② 덧붙임, 10-23 결정).
            if base.startswith(".nfs"):
                continue
            # 바이너리의 임시 파일(`*.kr_tmp_*`)은 산출이 아니다 — 바꿔 넣기 전의 산출 · 보고와 그 잠금 파일(extract-parts ·
            # apply_carryover_plan 의 공용 staged_write), map 의 앞처리 평판 · 뒤집은 기준, flatten_includes 의 펼친 덱, meshfix 의 gmsh
            # 왕복 · polish 파일이 다 이 표지를 지닌다(11-08 — 이름을 맞춰 규칙 하나로 덮는다). 취소(SIGTERM → SIGKILL) · 시간 초과
            # (SIGKILL)된 잡이 반쯤 쓴 채 남길 수 있다(3차 검토 TPLAT · 여섯째 검토 — 그때까지 반쯤 쓴 덱이 산출로 올라갔다).
            # 일부러 남기는 파일은 표지가 없다 — meshfix 가 gmsh 실패 때 살펴보라고 남기는 `<줄기>__mf.*` 는 올린다(마지막 검토).
            if ".kr_tmp_" in base:
                continue
            fid = await _register_file(
                db, session, name, work_dir / name, kind=_output_kind(job, name), job_id=job_id
            )
            output_ids.append(fid)

        # 덱이 왕복에서 개행을 잃었나 — rc=0 인데 산출물이 상한 경우를 화면에 올린다(P1-8).
        # ⚠ 판정(`newline`) 대조만으로는 **섞인 덱**을 놓친다. `newline_audit` 가 그 규칙까지 본다.
        if output_ids:
            nl_after = {
                f.filename: (f.meta or {})
                for f in (
                    await db.execute(select(SessionFile).where(SessionFile.id.in_(output_ids)))
                ).scalars()
            }
            nl_warns = audit_newlines(nl_before, nl_after)
            if nl_warns:
                # ⚠ **이어 붙인다.** 덮어쓰면 제출 시점에 붙은 경고(미정의 참조 — 라우트에서
                # 넣는다)가 사라진다. 경고는 축마다 쌓이는 것이고 마지막 것만 남을 이유가 없다.
                job.warnings = (job.warnings or []) + nl_warns

        # 바이너리의 [WARN] 줄을 경고로(사용자 결정 12-23) — 잡의 결과와 상관없이, 위에서 붙은 경고 뒤에 이어 붙인다.
        log_warns = await asyncio.to_thread(log_warnings, (out_path, err_path), work_dir, job.warnings or [])
        if log_warns:
            job.warnings = (job.warnings or []) + log_warns

        job.exit_code = exit_code
        job.output_file_ids = output_ids
        job.finished_at = func.clock_timestamp()
        reaped = await asyncio.to_thread(reap_orphan_tmp, work_dir)   # 주인 없는 오래된 임시 파일(L-13)
        if reaped:
            logger.info("job %s: 주인 없는 임시 파일 %d개를 치웠다", job_id, len(reaped))
        # 솔버 내보내기의 3 은 「파일을 썼고 근사 · 못 옮김이 있다」 다 — 성공이고 수는 경고에(사용자 결정 12-22). 다른 op 의 3 은 실패 그대로다.
        partial = None
        if job.operation == export_solver.OPERATION and exit_code == export_solver.PARTIAL_EXIT:
            partial = await asyncio.to_thread(export_solver.partial_warning, work_dir, changed, job.args or {})
        if canceled:
            job.status = "canceled"
        elif exit_code == 0 or partial:
            job.status = "succeeded"
            job.progress = 100
            if partial:
                job.warnings = [partial, *(job.warnings or [])]
        else:
            job.status = "failed"
            try:
                tail = err_path.read_text()[-800:]
            except OSError:
                tail = ""
            if not tail.strip():
                # KooRemapper 는 [ERROR] 를 stdout 으로 찍는다 — stderr 가 비면 요약이 'exit 1:' 뿐이었다
                try:
                    out_lines = out_path.read_text(errors="replace").splitlines()
                except OSError:
                    out_lines = []
                errs = [ln for ln in out_lines if "[ERROR]" in ln]
                tail = "\n".join((errs or out_lines)[-5:])[-800:]
            job.error_summary = f"exit {exit_code}: {tail}".strip()
        await db.commit()
        logger.info("job %s %s (exit=%s, %d outputs)", job_id, job.status, exit_code, len(output_ids))
        if inputs_before & set(changed):
            # 산출 이름이 다른 입력 파일과 같았다 — 그 파일은 이제 산출이라 입력에서 빠졌다(파일 행의 잠금이 풀린 뒤에 따로 — 잠금 차례는 세션 행이 먼저다)
            from app.modules.sessions.services import touch_inputs
            await touch_inputs(db, session.id)
            await db.commit()
        if job.operation == export_solver.OPERATION:
            # 하중이 없어진 덱이면 바이너리가 앞 실행의 하중 파일(<산출>_loads.inp)을 지운다 — 그 행도 지운다(남으면 목록에는 있고 받으면 410)
            from app.modules.sessions.services import delete_file
            gone = [n for n in before if n not in after and not (work_dir / n).exists()]
            for f in (await db.execute(select(SessionFile).where(SessionFile.session_id == session.id, SessionFile.kind == "output",
                                                                 SessionFile.filename.in_(gone)))).scalars().all():
                await delete_file(db, f)
        if job.operation in ("apply_carryover_plan", "strip"):
            # 파생 세션(DF-RL1)이면 다음 걸음 — 적용 산출 덱을 입력으로(인클루드 덱은 펼침 잡 · 펼친 덱을 입력으로). 파생이 아닌 세션의
            # strip 은 아무것도 안 한다. 깨져도 잡 기록은 그대로(계보 읽기가 다시 민다)
            from app.modules.sessions import derive
            await derive.after_job(db, job_id)
        # 자리의 상세를 켠 덱(setdeck) — 지은 잡이면 기록을 짓고 덱을 입력으로, 그 덱을 더 고친 잡이면 산출에 기록을 잇는다
        from app.modules.sessions import setdeck
        await setdeck.after_job(db, job_id, shas_before)


# ★바이너리가 남긴 임시 파일 치우기(2026-11-22 · 미룬 결함 3차 4판 L-13) — 취소 · 시간 초과(SIGKILL)된 잡은 `*.kr_tmp_*`(반쯤 쓴 산출 ·
#   보고 · 잠금 · 펼친 덱 · gmsh 왕복)를 남긴다. 바이너리는 다음 실행이 **같은 산출 · 같은 호스트 · pid 이름공간**일 때만 주인 없는 것을
#   치워(실행기로 계산 노드에서 돈 잡 · 다른 산출 이름이면 영영 남았다) 잡이 끝날 때마다 작업 폴더에서 이만큼 오래 건드리지 않은 것을
#   지운다. 같은 세션의 로컬 잡은 한 줄로 돌지만 올리기 검사(modelmeta)가 같은 폴더에서 바이너리를 부를 수 있어 「지금 쓰는 중」 인
#   임시 파일(mtime 이 새롭다)은 건드리지 않는다.
_TMP_ORPHAN_AGE_SEC = 600


def reap_orphan_tmp(work_dir: Path, now: float | None = None) -> list[str]:
    """작업 폴더(하위 포함)에서 `_TMP_ORPHAN_AGE_SEC` 넘게 건드리지 않은 `*.kr_tmp_*` 파일을 지우고 지운 상대 경로를 돌려준다."""
    import time

    now = time.time() if now is None else now
    gone: list[str] = []
    try:
        files = [p for p in work_dir.rglob("*.kr_tmp_*") if p.is_file()]
    except OSError:
        return gone
    for p in files:
        try:
            if now - p.stat().st_mtime < _TMP_ORPHAN_AGE_SEC:
                continue
            p.unlink()
            gone.append(p.relative_to(work_dir).as_posix())
        except OSError:
            continue
    return gone


_CANCELED: set[str] = set()


def request_cancel(job_id: str) -> bool:
    """Mark a running job for cancellation and stop its process if active.
    SIGTERM first, then SIGKILL after a short grace period (binary may ignore TERM)."""
    _CANCELED.add(job_id)
    proc = _running.get(job_id)
    if proc is not None:
        _kill_proc_group(proc, signal.SIGTERM)

        def _kill_if_alive():
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                _kill_proc_group(proc, signal.SIGKILL)

        threading.Thread(target=_kill_if_alive, daemon=True).start()
        return True
    return False  # queued (not yet running) — worker will see _CANCELED


async def cancel_queued(db, job_id: str) -> bool:
    """아직 아무도 집지 않은(queued) 잡을 그 자리에서 끝낸다 — 끝냈으면 True. 워커가 살아 있는지에 기대지 않는다.

    집기(`_claim_one`)와 이 고침은 둘 다 queued 인 행만 바꾼다 — 같은 순간에 겹쳐도 한쪽만 이긴다. False 면 그사이 워커가 집었거나 이미 끝난
    잡이다. 끝난 시각은 DB 시각이다 — 없으면 바뀐 것 목록에 job.finished 가 안 난다."""
    got = await db.execute(update(Job).where(Job.id == job_id, Job.status == "queued")
                           .values(status="canceled", finished_at=func.clock_timestamp())
                           .execution_options(synchronize_session=False))
    if got.rowcount:
        await _cancel_recipe_run(db, job_id)
    await db.commit()
    return got.rowcount == 1


async def _cancel_recipe_run(db, job_id: str) -> None:
    """레시피 잡이면 그 실행 행도 같이 끝낸다 — 실행 목록에 queued 로 남고 끝 알림도 나지 않던 것. 커밋은 부르는 쪽이 한다."""
    await db.execute(update(RecipeRun).where(RecipeRun.job_id == job_id, RecipeRun.status == "queued")
                     .values(status="canceled", finished_at=func.clock_timestamp()).execution_options(synchronize_session=False))


# 실행기 정리 하위 명령(`--reap <id>`) 하나를 기다리는 상한. 계약은 10초 안에 끝나는 것이다(L10).
_REAP_TIMEOUT_SEC = 15


def _reap(job_id: str) -> None:
    """실행기에게 이 잡의 원격 프로세스를 끝내게 한다. 실패해도 회수는 진행한다 — 까닭만 로그에 남긴다."""
    cmd = [*shlex.split(settings.job_launcher), "--reap", job_id]
    try:
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           timeout=_REAP_TIMEOUT_SEC, env=confine.clean_env())
    except (OSError, subprocess.SubprocessError) as exc:
        logger.warning("job %s: 실행기 --reap 실패(%s) — 그대로 회수한다",
                       job_id, type(exc).__name__)
        return
    if r.returncode != 0:
        logger.warning("job %s: 실행기 --reap rc=%s — 그대로 회수한다 | %s",
                       job_id, r.returncode, (r.stderr or "").strip()[-300:])


async def reconcile_orphans() -> None:
    """On startup, fail any job left 'running' by a previous (crashed/restarted)
    worker — its subprocess is gone, so it can never complete.

    실행기를 쓰면 **행을 닫기 전에** 잡마다 `<실행기> --reap <id>` 를 부른다. 원격 job 은 API 와 함께 죽지
    않는다 — 행부터 닫으면 같은 세션의 다음 잡이 아직 끝나는 중인 원격 job 과 같은 폴더에서 겹친다.
    (로컬 바이너리도 새 세션이라 API 가 갑자기 죽으면 남는다 — 같은 틈이지만 이번 범위 밖이다.)

    ⚠ 외부 잡(`external_kind IS NOT NULL`)은 **제외한다.** 그것은 이 워커의 자식이
    아니라 다른 클러스터에서 도는 것이라, 워커가 죽었다는 사실과 잡의 생사가 무관하다.
    빼지 않으면 API 재기동 한 번에 4시간짜리 stcx 잡이 화면에서 failed 로 사라지고,
    정작 클러스터에서는 멀쩡히 계속 돈다 — 가장 나쁜 종류의 거짓말이다."""
    if settings.job_launcher:
        async with SessionLocal() as db:
            ids = list((await db.execute(text(
                "SELECT id FROM jobs WHERE status='running' AND external_kind IS NULL"
            ))).scalars())
        if ids:
            # 한꺼번에 부른다 — 하나씩이면 고아 8개에 최대 80초 동안 큐가 선다.
            await asyncio.gather(*(asyncio.to_thread(_reap, jid) for jid in ids))
    async with SessionLocal() as db:
        result = await db.execute(
            text(
                "UPDATE jobs SET status='failed', "
                "error_summary='worker restarted while job was running', "
                "finished_at=now() WHERE status='running' AND external_kind IS NULL"
            )
        )
        # 잡은 끝났는데 레시피 실행만 도는 채로 남은 것 — 실행 목록에 영영 도는 것으로 보이고 끝 알림도 나지 않는다
        await db.execute(text("UPDATE recipe_runs r SET status='failed', error='worker restarted while the recipe was running', finished_at=now() "
                              "FROM jobs j WHERE j.id = r.job_id AND r.status IN ('queued', 'running') AND j.status IN ('failed', 'canceled')"))
        await db.commit()
        if result.rowcount:
            logger.warning("reconciled %d orphaned running job(s) → failed", result.rowcount)


_DB_RETRY_SEC = 2.0
_db_fails = 0           # 고리의 DB 일이 잇달아 실패한 수 — 끊긴 동안 는다


async def _db_failed(what: str) -> None:
    """DB 일이 실패했다 — 고리를 끝내지 않고 잠깐 뒤 다시 한다. 끊긴 동안 로그를 채우지 않게 처음과 1분쯤마다만 적는다."""
    global _db_fails, _beat_at
    if _db_fails % 30 == 0:
        logger.exception("worker: %s failed (%d in a row) — trying again", what, _db_fails + 1)
    _db_fails += 1
    _beat_at = datetime.now(timezone.utc)
    await asyncio.sleep(_DB_RETRY_SEC)


async def _unclaim(db, since: datetime) -> None:
    """집기의 답을 받지 못한 잡을 도로 줄에 세운다 — DB 에는 running 인데 돌리는 이가 없다. 그 뒤로 집은 잡은 없으니 그때부터의 것만 본다."""
    await db.execute(update(Job).where(Job.status == "running", Job.external_kind.is_(None), Job.started_at >= since)
                     .values(status="queued", started_at=None).execution_options(synchronize_session=False))
    await db.commit()


async def _loop() -> None:
    global _beat_at, _db_fails
    sem = asyncio.Semaphore(settings.worker_concurrency)
    tasks: set[asyncio.Task] = set()
    while not _stop.is_set():
        try:
            await reconcile_orphans()
            break
        except Exception:       # DB 가 아직 안 떴다 — 남은 running 을 닫기 전에는 집지 않는다
            await _db_failed("closing orphaned jobs")
    logger.info("worker loop started (concurrency=%d)", settings.worker_concurrency)
    # 외부 잡 스캔은 **시간 기준**이다. "할 일이 없을 때만" 으로 하면 로컬 큐가 바쁜 동안
    # 외부 잡이 영영 마무리되지 않는다(기다리는 쪽은 그게 제일 답답하다).
    next_scan = 0.0
    # 기준정보 수신도 **시간 기준**이다(외부 잡 스캔과 같은 자리·같은 모양). 끄면 아예 안 돈다.
    # 첫 틱을 0 으로 두지 않는 이유 — 기동 직후에 바깥을 두드리면 기동 실패와 수신 실패가
    # 같은 순간에 섞여 로그에서 갈라지지 않는다.
    next_plm = asyncio.get_running_loop().time() + 30.0
    lost_since: datetime | None = None      # 집다가 연결이 끊긴 때
    while not _stop.is_set():
        _beat_at = datetime.now(timezone.utc)
        loop_now = asyncio.get_running_loop().time()
        if loop_now >= next_scan:
            next_scan = loop_now + max(5, settings.stcx_poll_min_sec // 2)
            try:
                await _poll_external_once()
            except Exception:       # 폴링 실패가 워커를 멈추면 로컬 잡까지 선다
                logger.exception("external job poll failed")
            # 후처리 예약은 따로 본다 — 한쪽이 깨져도 다른 쪽은 돈다(실패 영역을 가른다).
            try:
                from app.worker import postprocess_return
                await postprocess_return.poll_due()
            except Exception:
                logger.exception("postprocess reservation poll failed")
            # 자동 파이프라인 실행을 민다 — 안의 잡이 끝나면 포털이 묻지 않아도 실행이 끝난다(바뀐 것 목록의 auto_run.finished)
            try:
                from app.modules.auto import drop as auto_drop
                await auto_drop.advance_due()
            except Exception:
                logger.exception("auto run sweep failed")

        if plm_sync.enabled() and loop_now >= next_plm:
            next_plm = loop_now + max(60, settings.sp_core_sync_sec)
            try:
                # 시간마다 증분 + 주 1회 처음부터(사용자 결정 10-30 — 지시서 기본안)
                await plm_sync.sync_once(full=await plm_sync.full_due())
            except Exception:       # 수신 실패가 워커를 멈추면 로컬 잡까지 선다
                logger.exception("plm sync poll failed")

        if _unrecorded:
            try:
                await _close_unrecorded()
            except Exception:       # 아직 끊겨 있다 — 집기도 되지 않는다
                await _db_failed("recording jobs that crashed while the database was away")
                continue

        if sem.locked():
            # 자리가 다 찼다 — 날 때까지 집지 않는다. 집어 놓고 기다리면 돌지도 않는 잡이 running 으로 보여 그 취소가 자리가 날 때까지 밀리고,
            # 그동안 고리가 서서 심장 박동 · 바깥 일(위의 폴링들)도 멈춘다
            await asyncio.wait(tasks, timeout=1.0, return_when=asyncio.FIRST_COMPLETED)
            continue

        asked = datetime.now(timezone.utc)
        try:
            async with SessionLocal() as db:
                if lost_since is not None:
                    await _unclaim(db, lost_since)
                job_id = await _claim_one(db)
            # honor cancel requested while queued
            canceled = job_id in _CANCELED
            if canceled:
                async with SessionLocal() as db:
                    j = await db.get(Job, job_id)
                    if j:
                        j.status = "canceled"
                        j.finished_at = func.clock_timestamp()
                        await _cancel_recipe_run(db, job_id)
                        await db.commit()
                _CANCELED.discard(job_id)
        except Exception:       # DB 와 끊겼다 — 여기서 고리가 끝나면 API 를 다시 띄울 때까지 잡이 쌓인다
            lost_since = lost_since or asked
            await _db_failed("claiming a job")
            continue
        if _db_fails:
            logger.warning("worker: the database answers again after %d failure(s)", _db_fails)
        lost_since, _db_fails = None, 0
        if canceled:
            continue
        if job_id is None:
            await asyncio.sleep(1.0)
            continue

        await sem.acquire()

        async def _wrapped(jid=job_id):
            # 이 잡 구간의 모든 로그 줄에 **잡 id** 를 붙인다. 그러면 잡 기록과 로그 줄이 같은
            # 문자열로 만나고, 번들이 "이 잡의 서버 줄" 만 골라낼 수 있다.
            token = set_correlator(jid)
            try:
                await _execute(jid)
            except Exception as exc:
                logger.exception("job %s crashed", jid)
                await _record_crash(jid, exc)
            finally:
                reset_correlator(token)
                _err_paths.pop(jid, None)
                sem.release()

        t = asyncio.create_task(_wrapped())
        tasks.add(t)
        t.add_done_callback(tasks.discard)

    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)


_worker_task: asyncio.Task | None = None
_beat_at: datetime | None = None        # 고리가 마지막으로 돈 때(심장 박동) — 이 프로세스의 것이다


def _log_worker_end(task: asyncio.Task) -> None:
    """고리가 예외로 끝나면 그때 로그에 남긴다 — 서버가 내려갈 때까지 아무도 이 태스크를 기다리지 않는다."""
    if not task.cancelled() and (exc := task.exception()) is not None:
        logger.error("worker loop died — queued jobs will not run until the API is restarted", exc_info=exc)


def start_worker() -> None:
    global _worker_task
    _stop.clear()
    _worker_task = asyncio.create_task(_loop())
    _worker_task.add_done_callback(_log_worker_end)


def worker_state() -> dict:
    """이 서버의 워커가 살아 있나(system/status 의 worker 칸). 고리는 할 일이 없어도, 자리가 다 차도 1초쯤마다 돈다 — 바깥(외부 잡 ·
    기준정보)을 기다리는 동안만 박동이 늦는다."""
    note, alive = None, _worker_task is not None and not _worker_task.done()
    if alive and _db_fails:
        note = "DB 에 닿지 못해 잡을 집지 못하고 있습니다 — 다시 이어지면 저절로 돕니다"
    elif _worker_task is None:
        note = "이 서버에는 워커가 없습니다 — 대기 중인 잡이 돌지 않습니다"
    elif not alive:
        exc = None if _worker_task.cancelled() else _worker_task.exception()
        note = (f"워커가 멈췄습니다{f'({type(exc).__name__})' if exc else ''} — 대기 중인 잡이 돌지 않습니다. 까닭은 서버 로그에 있고, "
                "API 를 다시 띄우면 다시 돕니다")
    return {"alive": alive, "last_beat_at": _beat_at.isoformat() if _beat_at else None,
            "beat_age_s": round((datetime.now(timezone.utc) - _beat_at).total_seconds(), 1) if _beat_at else None, "note": note}


# 종료 때 실행기에 SIGTERM 을 보내고 SIGKILL 까지 기다리는 초. lifespan 이 stop_worker 를 3.5초(main.py),
# uvicorn 이 5초(api.def)에 끊으므로 그 안에 든다.
_STOP_TERM_GRACE_SEC = 2.0


async def stop_worker() -> None:
    _stop.set()
    if settings.job_launcher:
        # 시간 초과와 같은 까닭으로 TERM 먼저다 — 종료 때도 `_execute` 가 이어서 출력 목록을 뜬다.
        for proc in list(_running.values()):
            _kill_proc_group(proc, signal.SIGTERM)
        loop = asyncio.get_running_loop()
        deadline = loop.time() + _STOP_TERM_GRACE_SEC
        while _running and loop.time() < deadline:
            await asyncio.sleep(0.05)
    # Kill any in-flight subprocess groups so a shutdown/restart doesn't leave
    # orphaned binaries running (and mutating session dirs).
    for proc in list(_running.values()):
        _kill_proc_group(proc, signal.SIGKILL)
    if _worker_task is not None:
        await _worker_task
