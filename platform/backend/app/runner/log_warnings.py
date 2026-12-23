# 바이너리 로그의 [WARN] 줄을 잡의 경고 글로 추리는 순수 함수 — 앞 20줄 · 한 줄 상한 · 세션 기준 이름
"""왜 이 모듈이 있나 (2026-12-23 · 사용자 결정 「작업 경고로 올린다」).

바이너리의 `[WARN]` 은 로그에만 남아, 켜진 이완을 지웠다는 말도 로그를 열어야 보였다. 모든 단계의 [WARN] 줄을 잡의 `warnings` 에
싣는다 — 앞의 20줄까지만, 넘으면 남은 수를 적는다. 잡의 상태 · 종료 코드는 그대로고, 실패한 잡에도 싣는다.

로그는 크기 상한이 없어 조각으로 읽는다(한 줄이 끝없이 길어도 한 조각만 든다). 색 글자(ANSI)와 앞의 진행 막대는 걷는다. 글머리가 [WARN] 인
줄만 본다 — [ERROR] 글이나 도움말이 [WARN] 이라는 낱말을 인용한 줄은 경고가 아니다. 앞에 `[INFO]` 나 시각 `[2026-12-23 09:00:00.123]` 이 붙은 꼴도
글머리다(바이너리의 안내 목록 · 기록기가 그렇게 찍는다).
"""
from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path

from app.shared.diagnostics import redact
from app.shared.text import one_line

MAX_LINES = 20
MAX_CHARS = 400
_CHUNK = 64 << 10
_ANSI = re.compile(rb"\x1b\[[0-9;]*m")
_WARN = re.compile(rb"(?:^|\r|\d%)\s*(?:\[(?:INFO|\d{4}-[\d :.-]+)\]\s*)*\[WARN\]\s*([^\r\n]*)")


def _clean(raw: bytes, work_dir: Path) -> str | None:
    """세션 폴더 안의 경로는 세션 기준 이름으로, 그 밖의 서버 경로는 접어서(`redact`) 한 줄로. 비면 None."""
    text = raw.decode("utf-8", errors="replace")
    for root in sorted({str(work_dir), str(work_dir.resolve())}, key=len, reverse=True):
        text = text.replace(f"{root}/", "")
    text = one_line(redact(text), MAX_CHARS + 1)
    return text if text is None or len(text) <= MAX_CHARS else text[:MAX_CHARS] + "…"


def log_warnings(paths: Iterable[Path], work_dir: Path, already: Iterable[str] = ()) -> list[str]:
    """로그 파일들(차례대로)의 [WARN] 줄. 같은 글은 한 번만이고 `already`(잡에 이미 실린 경고)에 있는 글은 뺀다."""
    seen = set(already)
    out: list[str] = []
    more = 0
    for path in paths:
        try:
            with Path(path).open("rb") as f:
                while chunk := f.readline(_CHUNK):
                    if b"[WARN]" not in chunk or not (m := _WARN.search(_ANSI.sub(b"", chunk))):
                        continue
                    text = _clean(m.group(1), work_dir)
                    if text is None or text in seen:
                        continue
                    if len(out) >= MAX_LINES:
                        more += 1
                        continue
                    seen.add(text)
                    out.append(text)
        except OSError:
            continue
    if more:
        out.append(f"경고 줄이 {more}개 더 있습니다 — 잡 로그에서 [WARN] 줄을 보십시오.")
    return out
