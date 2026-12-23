# 작업 프로그램(KooRemapper 바이너리)을 세션 폴더에 가두는 자리 — 기동 명령 · 환경 · 임시 폴더와 세션 밖 경로 검사
"""바이너리를 부르는 길(잡 · 업로드 검사 · 표면 · 단면)이 모두 여기서 명령을 짓는다(사용자 결정 12-22 「폴더 가두기 + 경로 검사」).

두 겹이다.

1. **커널 규칙**(`confine_main` · Landlock) — 바이너리는 제 세션 폴더만 쓰고, 세션 폴더와 프로그램 · 재료 DB · 시스템 라이브러리만
   읽는다. 환경은 허용 목록만 물려주므로 API 의 비밀이 가지 않고, 임시 폴더는 실행마다 새로 만들어 끝나면 지운다.
2. **경로 검사**(`outside_args` · `outside_refs`) — 세션 밖을 가리키는 인자와 `*INCLUDE` 를 접수 때 까닭을 적어 거절하고, 잡은 돌리기
   직전에 한 번 더 본다(접수와 실행 사이에 파일이 바뀔 수 있다). 커널에 Landlock 이 없는 박스를 지키는 것은 이 겹뿐이다.

어느 커널인지는 /api/health 의 `confine` 에 나온다.
"""
from __future__ import annotations

import json
import os
import posixpath
import re
import shutil
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

from app.config import settings
from app.runner import confine_main

# 물려주는 환경의 허용 목록. 바이너리가 읽는 이름은 `KOOREMAPPER_GMSH` · `PATH`(meshfix)와 `KOO_*_DEBUG` 뿐이고 `OMP_*` 는 OpenMP
# 런타임이 읽는다. API 환경에는 DB 주소 · JWT 비밀 · 게이트웨이 토큰이 있다 — 자식에게도, 실행기가 고른 다른 노드로도 가지 않게 한다.
_ENV_NAMES = frozenset({"PATH", "LANG", "HOME", "TMPDIR", "KOOREMAPPER_GMSH", "LD_LIBRARY_PATH"})
_ENV_PREFIXES = ("LC_", "OMP_")

# 바이너리가 도는 데 드는 시스템 자리(읽기 · 실행). /proc · /etc · 홈은 통째로 주지 않는다 — 남의 프로세스 환경 · 설정 · 열쇠가 있다.
_SYSTEM_RO = ("/usr", "/lib", "/lib64", "/bin", "/etc/ld.so.cache", "/etc/localtime",
              "/proc/meminfo", "/proc/cpuinfo", "/sys/devices/system/cpu", "/dev/urandom")


def clean_env() -> dict[str, str]:
    """작업 프로그램에 물려줄 환경 — 허용 목록만."""
    return {
        k: v for k, v in os.environ.items()
        if k in _ENV_NAMES or k.startswith(_ENV_PREFIXES)
        or (k.startswith("KOO_") and k.endswith("_DEBUG"))
    }


def kernel_abi() -> int:
    """이 박스 커널의 Landlock 판(0 = 없다 — 경로 검사만 선다)."""
    try:
        return confine_main.abi()
    except (OSError, AttributeError):
        return 0


def _gmsh_roots() -> list[str]:
    """meshfix 가 고를 수 있는 gmsh 자리 — /opt/gmsh* 와, 지목한 것(`KOOREMAPPER_GMSH`) · PATH 의 것은 그 파일(배포 tar 꼴 `gmsh*/bin/`
    이면 그 폴더째 — 라이브러리가 옆에 있다). 번들은 바이너리 폴더 안이라 이미 든다."""
    out = [str(p) for p in Path("/opt").glob("gmsh*")]
    for c in filter(None, (os.environ.get("KOOREMAPPER_GMSH"), shutil.which("gmsh"))):
        for p in (Path(c), Path(c).resolve()):
            home = p.parent.parent
            out.append(str(home if p.parent.name == "bin" and home.name.startswith("gmsh") else p))
    return out


def session_root(path: Path) -> Path:
    """세션 파일의 세션 폴더(`<저장 루트>/<사용자>/<세션>`) — 저장 루트 밖의 파일이면 그 파일의 폴더."""
    root, p = settings.storage_dir.resolve(), path.resolve()
    if root in p.parents:
        parts = p.relative_to(root).parts
        if len(parts) >= 3 and not parts[0].startswith("."):
            return root / parts[0] / parts[1]
    return p.parent


@contextmanager
def private_tmp():
    """이 실행만 쓰는 임시 폴더. 실행기를 쓰면 다른 노드에서도 보이는 저장 루트 아래에 둔다."""
    base = None
    if settings.job_launcher:
        base = settings.storage_dir / ".tmp"
        base.mkdir(mode=0o700, parents=True, exist_ok=True)
    d = tempfile.mkdtemp(prefix="koorm-box-", dir=base)
    try:
        yield Path(d)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def command(argv: list[str], *, tmp: Path, rw: list[Path], ro: list[Path] = ()) -> list[str]:
    """가둔 채 `KooRemapper <argv…>` 를 돌리는 명령. 바이너리가 없으면 FileNotFoundError."""
    binary = settings.kooremapper_bin
    if not binary.exists():
        raise FileNotFoundError(f"KooRemapper binary not found: {binary}")
    # 바이너리 옆의 것은 링크일 수 있다(setup-gmsh.sh 가 bin/gmsh/gmsh.exe 를 dist/ 로 잇는다) — 링크가 가리키는 파일도 읽히게 한다
    beside = [str(p.resolve()) for p in binary.parent.rglob("*") if p.is_symlink()]
    reads = [*map(str, ro), *_SYSTEM_RO, str(binary.parent), str(binary.resolve().parent), *beside, *_gmsh_roots(),
             *filter(None, [*os.environ.get("LD_LIBRARY_PATH", "").split(":"), *settings.confine_read_roots.split(":")])]
    out = [sys.executable, "-I", "-S", confine_main.__file__, "--tmp", str(tmp)]
    for p in [*map(str, rw), "/dev/null"]:
        out += ["--rw", p]
    for p in dict.fromkeys(reads):
        out += ["--ro", p]
    return [*out, "--", str(binary), *argv]


# ── 세션 밖 경로 검사 ─────────────────────────────────────────────────────────

_LABEL_KEYS = re.compile(r"(^|_)titles?$")          # 파트 제목 칸 — 경로가 아니라 글자다(「/」 로 시작하는 제목이 있다)
RULE = ("작업은 그 세션 폴더 안의 파일만 읽고 씁니다 — 파일은 세션에 올리고, 경로는 폴더 이름부터(예: sub/part.k) 적으십시오")


def escapes(name: str, base: str = "") -> bool:
    """`base`(세션 폴더 기준 상대 폴더)에서 푼 `name` 이 세션 폴더 밖을 가리키나 — 절대 경로 · 드라이브 문자 · 벗어나는 `..`."""
    s = name.strip(" \t\r\n\"'").replace("\\", "/")
    if s.startswith("/") or re.match(r"[A-Za-z]:/", s):
        return True
    n = posixpath.normpath(posixpath.join(base, s))
    return n == ".." or n.startswith("../")


def _strings(value) -> list[tuple[str, str]]:
    """(자리, 글자) 목록 — 중첩 dict · 목록 안까지. 제목 칸은 뺀다."""
    out, todo = [], [("", value)]
    while todo:
        where, v = todo.pop()
        if isinstance(v, str):
            out.append((where, v))
        elif isinstance(v, dict):
            todo += [(f"{where}.{k}" if where else str(k), x) for k, x in v.items() if not _LABEL_KEYS.search(str(k))][::-1]
        elif isinstance(v, (list, tuple)):
            todo += [(f"{where}[{i}]", x) for i, x in enumerate(v)][::-1]
    return out


def outside_args(args: dict) -> list[str]:
    """세션 밖을 가리키는 인자 — 「칸 = 값」 목록. 여러 줄 글자(재료 카드 등)는 그 안의 `*INCLUDE` 만 본다."""
    bad = []
    for where, s in _strings(args):
        names = [n for _, n in _include_names([s.encode("utf-8", "replace")])] if "\n" in s.strip() else [s]
        bad += [f"{where} = {n.strip()}" for n in names if escapes(n)]
    return bad


def _blocks(fh, size: int = 4 << 20):
    """파일을 줄 끝에 맞춘 덩어리로 — 큰 덱을 메모리에 담지 않고, 덩어리마다 GIL 을 놓아 이벤트 루프를 막지 않는다."""
    while buf := fh.read(size):
        yield buf if buf.endswith(b"\n") else buf + fh.readline(1 << 20)


def _include_names(blocks):
    """덱 바이트에서 `*INCLUDE` 계열 카드의 (카드, 이름) — 이름 줄의 ` +` 이음 · `$` 주석은 바이너리의 규칙 그대로이고, `*END` 뒤와
    들여쓴 카드 · `_TRANSFORM` 의 뒤 줄까지 넓게 본다(넓게 보는 쪽이 안전하다)."""
    card, held = None, ""
    for buf in blocks:
        pos, n = 0, len(buf)
        while pos < n:
            if card is None:
                hit = buf.find(b"*", pos)
                if hit < 0:
                    break
                end = buf.find(b"\n", hit)
                end = n if end < 0 else end
                if (buf[hit + 1:hit + 8].upper() == b"INCLUDE"
                        and not buf[buf.rfind(b"\n", 0, hit) + 1:hit].strip(b" \t\xef\xbb\xbf")):
                    card = buf[hit:end].split()[0].decode("latin-1").upper()
                pos = end + 1
                continue
            end = buf.find(b"\n", pos)
            end = n if end < 0 else end
            line = buf[pos:end]
            if line[:1] == b"*" and line[1:2].isalpha():      # 다음 키워드 — 이 줄부터 다시 본다
                if held:
                    yield card, held
                card, held = None, ""
                continue
            pos = end + 1
            t = line.strip().decode("utf-8", "replace")
            if t.endswith(" +"):
                held += t[:-2]
            elif t and (held or not t.startswith("$")):
                yield card, held + t
                held = ""
    if card and held:
        yield card, held


def _names_in(path: Path) -> list[tuple[str, str]]:
    """파일 하나가 가리키는 (자리, 이름) — 덱이면 `*INCLUDE` 이름, JSON 이면 `file` 칸."""
    if path.suffix.lower() == ".json":
        try:
            doc = json.loads(path.read_bytes().decode("utf-8-sig"))
        except (ValueError, RecursionError):
            return []
        return [(w, s) for w, s in _strings(doc) if w.rsplit(".", 1)[-1] == "file"]
    with path.open("rb") as fh:
        return list(_include_names(_blocks(fh)))


def outside_refs(root: Path, args: dict) -> list[str]:
    """인자가 가리키는 세션 파일(과 그 인클루드 닫힘)이 세션 밖을 가리키는 자리 — 「파일 → 이름(카드)」 목록.

    상대 이름은 LS-DYNA · 바이너리와 같이 **주 덱의 폴더**에서 풀고, `*INCLUDE_PATH` 폴더와 그 파일의 폴더에서도 찾는다."""
    root = root.resolve()
    bad: list[str] = []
    seen: set[tuple[Path, str]] = set()
    for _, s in _strings(args):
        if "\n" in s or escapes(s):
            continue
        top = posixpath.normpath(s.strip())
        base = posixpath.dirname(top)
        dirs: list[str] = []
        todo = [root / top]
        while todo:
            p = todo.pop()
            try:
                real = p.resolve()
                if (real, base) in seen or not real.is_file():
                    continue
                seen.add((real, base))
                if root not in real.parents:             # 세션 안에 놓인 링크가 밖을 가리킨다
                    bad.append(f"{top} → 세션 밖 파일로 이어지는 링크")
                    continue
                names = _names_in(real)
            except (OSError, ValueError):                # 못 여는 이름(너무 길다 · NUL)은 바이너리도 못 연다
                continue
            for card, name in names:
                if escapes(name, base):
                    bad.append(f"{real.relative_to(root).as_posix()} → {name[:200]} ({card})")
                elif card.startswith("*INCLUDE_PATH"):
                    dirs.append(posixpath.join(base, name))
                else:
                    todo += [root / d / name for d in (base, *dirs, real.parent.relative_to(root).as_posix())]
    return bad


def refusal(root: Path, args: dict) -> str | None:
    """세션 밖을 가리키면 거절할 말, 아니면 None. 파일을 읽으므로 이벤트 루프 밖에서 부른다."""
    bad = outside_args(args)
    if bad:
        return "세션 폴더 밖을 가리키는 인자가 있습니다: " + "; ".join(bad[:5]) + f" — {RULE}."
    bad = outside_refs(root, args)
    if bad:
        more = f" 외 {len(bad) - 5}건" if len(bad) > 5 else ""
        return ("덱이 세션 폴더 밖의 파일을 가리킵니다: " + "; ".join(bad[:5]) + more
                + f" — {RULE}. 덱의 *INCLUDE 도 그 이름으로 고치십시오.")
    return None
