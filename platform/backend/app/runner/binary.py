"""Subprocess wrapper around the KooRemapper binary.

Used by the k-file inspector (Phase 3) and the job runner (Phase 5). Runs the
binary with a working directory and timeout, capturing stdout/stderr.
"""
from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from app.config import settings
from app.runner import confine


@dataclass
class RunResult:
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool = False


def _outside(decks: list[Path], roots: list[Path]) -> RunResult | None:
    """세션 밖을 가리키는 덱이면 거절 결과, 아니면 None."""
    for deck, root in zip(decks, roots):
        bad = confine.outside_refs(root, {"deck": deck.resolve().relative_to(root).as_posix()})
        if bad:
            return RunResult(1, "", "[ERROR] 덱이 세션 폴더 밖의 파일을 가리킵니다: " + "; ".join(bad[:5]))
    return None


def run_kooremapper(
    args: list[str],
    *,
    cwd: Path,
    decks: list[Path],
    timeout: int | None = None,
) -> RunResult:
    """Run `KooRemapper <args...>`. Returns captured output (never raises on
    non-zero exit; raises FileNotFoundError only if the binary is missing).

    바이너리는 `cwd` 만 쓰고 `decks` 의 세션 폴더만 읽는다(`runner/confine.py`)."""
    roots = [confine.session_root(d) for d in decks]
    if not confine.kernel_abi():       # 커널이 막아 주지 못하는 박스 — 세션 밖을 가리키는 덱은 열지 않는다
        if refused := _outside(decks, roots):
            return refused
    try:
        with confine.private_tmp() as tmp:
            proc = subprocess.run(
                confine.command(args, tmp=tmp, rw=[cwd], ro=roots),
                cwd=str(cwd),
                env=confine.clean_env(),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=timeout or settings.job_timeout_sec,
            )
        # 크기 관문은 열기 전에 크기를 본다 — 그 말에 세션 밖 파일의 크기가 실리지 않게 까닭을 갈음한다
        if proc.returncode and "너무 크" in proc.stdout + proc.stderr and (refused := _outside(decks, roots)):
            return refused
        return RunResult(proc.returncode, proc.stdout, proc.stderr)
    except subprocess.TimeoutExpired as exc:
        return RunResult(
            exit_code=124,
            stdout=exc.stdout.decode() if isinstance(exc.stdout, bytes) else (exc.stdout or ""),
            stderr=(exc.stderr.decode() if isinstance(exc.stderr, bytes) else (exc.stderr or ""))
            + "\n[timeout exceeded]",
            timed_out=True,
        )
