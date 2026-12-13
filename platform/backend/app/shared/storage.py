"""Filesystem layout for session files.

  storage_dir / {user_id} / {session_id} / <files>

Paths stored in the DB are relative to storage_dir so the data dir can be
relocated / bind-mounted without rewriting rows.
"""
from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

from app.config import settings

_SAFE = re.compile(r"[^A-Za-z0-9._-]")


def safe_filename(name: str) -> str:
    """Strip path components and unsafe chars from an uploaded filename."""
    base = Path(name).name  # drop any directory parts
    cleaned = _SAFE.sub("_", base).lstrip(".") or "file"
    return cleaned[:255]


# 하위 경로 깊이·전체 길이 상한. filename 컬럼이 String(512) 이고 rel_path 는 String(1024) 인데
# rel_path 는 "<user>/<session>/<name>" 이라 여유가 더 적다 — 400 으로 잡아 둔다.
_MAX_DEPTH = 8
_MAX_RELPATH = 400


def safe_relpath(name: str) -> str:
    """업로드 이름을 **하위 경로를 살린** 안전한 상대 경로로 바꾼다.

    ⚠ 왜 평탄화(`safe_filename`)로는 안 되는가 — KooRemapper 는 `*INCLUDE` 를 **읽지는 않지만
    출력 덱에 그 줄을 그대로 보존한다**(실측: indent 산출물 4-5행에 입력의 `*INCLUDE sub/extra.k`
    가 남는다). 업로드가 `sub/part.k` 를 `part.k` 로 눕혀 버리면, 산출물은 `sub/part.k` 를
    가리키는데 세션에는 그 경로가 없다. 내려받아 LS-DYNA 에 넣으면 — LS-DYNA 는 인클루드를
    따라가므로 — 실패하거나 조용히 파트가 빠진다.

    안전 규칙(트래버설):
      · 구분자는 `/`·`\\` 둘 다 받는다(윈도 클라이언트가 `sub\\part.k` 로 보낸다).
      · `..` 과 `.` 구성요소는 **버린다**(올려 주지 않는다 — 남기면 탈출 경로가 된다).
      · 절대경로·드라이브 문자(`C:`)는 접두를 떼어 상대로 만든다.
      · 구성요소마다 `safe_filename` 과 같은 문자 규칙을 적용하고, 비면 버린다.
      · 깊이·길이 상한을 넘으면 뒤쪽(파일명)을 살리고 앞쪽을 버린다.
    결과는 항상 `..` 없는 순수 상대 경로다. 쓰는 쪽은 그래도 목적지를 한 번 더 확인한다.
    """
    raw = (name or "").replace("\\", "/")
    parts: list[str] = []
    for comp in raw.split("/"):
        comp = comp.strip()
        if not comp or comp == "." or comp == "..":
            continue
        if ":" in comp and not parts:      # 드라이브 문자(C:) 또는 UNC 잔재
            comp = comp.split(":", 1)[-1]
        cleaned = _SAFE.sub("_", comp).lstrip(".")
        if cleaned:
            parts.append(_clip(cleaned, 255))
    if not parts:
        return "file"
    # 깊이 상한 — 파일명 쪽을 살린다
    if len(parts) > _MAX_DEPTH:
        parts = parts[-_MAX_DEPTH:]
    # 길이 상한 — 앞쪽 디렉터리부터 버리고, 그래도 넘으면 파일명 자체를 줄인다
    while len("/".join(parts)) > _MAX_RELPATH and len(parts) > 1:
        parts.pop(0)
    if len("/".join(parts)) > _MAX_RELPATH:
        parts = [_clip(parts[-1], _MAX_RELPATH)]
    return "/".join(parts)


def _clip(comp: str, limit: int) -> str:
    """길이를 줄이되 **확장자는 살린다** — 꼬리를 그냥 자르면 `.k` 가 날아가 파일 형식 판정이 달라진다."""
    if len(comp) <= limit:
        return comp
    stem, dot, suffix = comp.rpartition(".")
    if dot and 0 < len(suffix) <= 16:
        keep = limit - len(suffix) - 1
        if keep > 0:
            return f"{stem[:keep]}.{suffix}"
    return comp[:limit]


def resolve_within(base: Path, rel: str) -> Path:
    """`base/rel` 을 풀되 base 밖으로 나가면 거부한다 — 쓰기 직전의 두 번째 방어."""
    base_r = base.resolve()
    dest = (base_r / rel).resolve()
    if dest != base_r and base_r not in dest.parents:
        raise ValueError(f"path escapes session dir: {rel}")
    return dest


def reserve_name(sess_dir: Path, safe: str) -> tuple[str, Path, int]:
    """세션 폴더 안 새 파일의 이름 자리를 **원자적으로** 잡는다 — foo.k, foo_1.k, …(하위 폴더 안에서 센다) 가운데 처음 비어 있던 자리를
    `O_CREAT | O_EXCL` 로 만든다 → (이름, 경로, 쓰기로 연 fd). 만든 쪽만 그 자리를 갖는다 — 같은 이름을 같은 순간 고른 둘이 한 자리를 고를
    수 없다. 이름을 고르는 넷(올리기 · 리포트 HTML · 시나리오 · 온톨로지 꾸러미)이 이것으로 잡는다 — 하나라도 `exists()` 로 고르고
    나중에 쓰면 남이 O_EXCL 로 잡은 자리를 덮고, 그 남의 정리(끊긴 올리기는 제 자리를 지운다)가 덮어쓴 파일을 지웠다(최종 검토 · 고침 커밋
    적대 검토 12-04 RVX5). ★세션 폴더에 쓰는 길이 모두 이것은 아니다 — 잡 · 레시피는 세션 폴더를 작업 폴더로 삼아 산출을 쓰고(runner_loop ·
    recipes), 자동 반입(auto/drop.py)은 덱을 정한 이름으로 복사한다. 그 길은 자리를 잡지 않는다(적대 검토 12-05 §3 — 읽기로 확인).
    fd 는 상자에 담아 `write_reserved` 로 쓰고, 깨지면 `close_unwritten` 으로 닫는다."""
    parent, base = safe.rsplit("/", 1) if "/" in safe else ("", safe)
    stem, suffix = Path(base).stem, Path(base).suffix
    n = 0
    while True:
        name = safe if n == 0 else (f"{parent}/{stem}_{n}{suffix}" if parent else f"{stem}_{n}{suffix}")
        dest = resolve_within(sess_dir, name)   # 쓰기 직전 두 번째 방어
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            return name, dest, os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
        except FileExistsError:
            n += 1


def write_reserved(box: dict, raw: bytes) -> None:
    """잡은 자리의 fd 를 상자에서 **한 번만** 꺼내 쓰고 닫는다(쓰레드에서 부른다). 이미 비었으면(쓰기가 시작하기 전에 끊겨 정리가 꺼내
    닫았다) 아무것도 안 한다 — 꺼내기(`dict.pop`)는 쓰레드 사이에 하나로 끝나 둘이 같은 fd 를 닫지 않는다."""
    fd = box.pop("fd", None)
    if fd is None:
        return
    with os.fdopen(fd, "wb") as f:
        f.write(raw)


def close_unwritten(box: dict) -> None:
    """쓰기가 시작하기 전에 깨지거나 끊겼으면(실행기 줄에서 취소) 상자에 남은 fd 를 닫는다 — 쓰레드가 먼저 꺼냈으면 그쪽이 닫는다(고침 커밋
    적대 검토 12-04 RVX4 — 예전엔 지워진 파일의 fd 가 프로세스에 남았다)."""
    fd = box.pop("fd", None)
    if fd is not None:
        os.close(fd)


def session_rel_dir(user_id: int, session_id: str) -> str:
    return f"{user_id}/{session_id}"


def session_abs_dir(user_id: int, session_id: str) -> Path:
    return settings.storage_dir / session_rel_dir(user_id, session_id)


def ensure_session_dir(user_id: int, session_id: str) -> Path:
    d = session_abs_dir(user_id, session_id)
    d.mkdir(parents=True, exist_ok=True)
    return d


def abs_path(rel_path: str) -> Path:
    """Resolve a stored relative path, refusing anything that escapes storage_dir."""
    root = settings.storage_dir.resolve()
    resolved = (root / rel_path).resolve()
    if resolved != root and root not in resolved.parents:
        raise ValueError(f"path escapes storage dir: {rel_path}")
    return resolved


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()
