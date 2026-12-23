# 작업 프로그램(KooRemapper 바이너리)을 세션 폴더에 가두는 자리 — 기동 명령 · 환경 · 임시 폴더와 세션 밖 경로 검사
"""바이너리를 부르는 길(잡 · 업로드 검사 · 표면 · 단면)이 모두 여기서 명령을 짓는다(사용자 결정 12-22 「폴더 가두기 + 경로 검사」).

두 겹이다.

1. **커널 규칙**(`confine_main` · Landlock) — 바이너리는 제 세션 폴더만 쓰고, 세션 폴더와 프로그램 · 재료 DB · 시스템 라이브러리만
   읽는다. 환경은 허용 목록만 물려주므로 API 의 비밀이 가지 않고, 임시 폴더는 실행마다 새로 만들어 끝나면 지운다.
2. **경로 검사**(`outside_args` · `outside_refs`) — 세션 밖을 가리키는 인자와 `*INCLUDE` 를 접수 때 까닭을 적어 거절하고, 잡은 돌리기
   직전에 한 번 더 본다(접수와 실행 사이에 파일이 바뀔 수 있다). 커널에 Landlock 이 없는 박스를 지키는 것은 이 겹뿐이다.

어느 커널인지는 기동 로그의 경고와 관리자의 `/api/v1/system/status` `confine.landlock_abi` 에 나온다(0 이면 없다).
"""
from __future__ import annotations

import json
import os
import posixpath
import re
import shutil
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

import yaml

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


_TMP_PREFIX = "koorm-box-"


def _tmp_base() -> Path | None:
    """임시 폴더의 자리 — 실행기를 쓰면 다른 노드에서도 보이는 저장 루트 아래, 아니면 시스템 임시 폴더(None)."""
    return settings.storage_dir / ".tmp" if settings.job_launcher else None


@contextmanager
def private_tmp():
    """이 실행만 쓰는 임시 폴더."""
    base = _tmp_base()
    if base:
        base.mkdir(mode=0o700, parents=True, exist_ok=True)
    d = tempfile.mkdtemp(prefix=_TMP_PREFIX, dir=base)
    try:
        yield Path(d)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def sweep_tmp() -> int:
    """API 가 잡 도중에 죽어 남은 임시 폴더를 치운다(기동 때 한 번). 같은 자리를 쓰는 다른 API 의 도는 잡은 건드리지 않게 잡 시간 상한의
    두 배보다 오래된 것만 지운다."""
    n, old = 0, time.time() - 2 * settings.job_timeout_sec
    for d in Path(_tmp_base() or tempfile.gettempdir()).glob(_TMP_PREFIX + "*"):
        try:
            if d.stat().st_uid == os.getuid() and d.stat().st_mtime < old:
                shutil.rmtree(d)
                n += 1
        except OSError:
            continue
    return n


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
    out += ["--list", "/opt"]           # meshfix 는 /opt 를 훑어 gmsh* 를 고른다 — 이름만 보인다(읽기는 위의 _gmsh_roots)
    return [*out, "--", str(binary), *argv]


# ── 세션 밖 경로 검사 ─────────────────────────────────────────────────────────

# 파일이 아니라 이름 · 글인 칸 — 「/」 로 시작하는 파트 이름이 있다(CAD 나무의 「/TOP/BODY」). 바이너리는 이 칸들로 파일을 열지 않는다.
_LABEL_KEYS = re.compile(r"(^|_)(titles?|names?)$|^(title_prefix|part|match|match_part|include|exclude|slave|master|note|description)$")
# JSON 안에서 바이너리가 파일로 여는 칸 — 이월 계획의 `file` 과 덱 변수(`param: op`)에 적는 assemble 처리의 파일 칸들. 그 밖의 칸은 보지 않는다
# (StepForge 가 낸 JSON 에는 저쪽 서버의 경로 · CAD 나무의 이름이 글로 실린다).
_JSON_KEYS = ("file", "dat", "dat_file", "dat_top", "dat_bottom", "detail_flat", "shell_bent", "simple_bent", "bundle", "database",
              "dynain", "dynain_file", "config", "debug_prefix", "output")
_JSON_FILE = re.compile(          # 칸 이름은 `\u0066ile` 로도 적을 수 있다. 값의 길이를 묶어 어떤 글에도 한 번 훑기로 끝난다
    ('("(?:%s)")' % "|".join("".join(r"(?:%s|\\u00%02x)" % (c, ord(c)) for c in k) for k in _JSON_KEYS)
     + r'\s*:\s*("(?:[^"\\]|\\.){0,8192}")').encode(), re.I | re.S)
RULE = ("작업은 그 세션 폴더 안의 파일만 읽고 씁니다 — 파일은 세션에 올리고, 경로는 폴더 이름부터(예: sub/part.k) 적으십시오")

# 살피는 품의 상한 — 이름 하나와 찾아볼 자리 하나를 1 로 센다(실물 덱은 수천 안이다). 넘으면 커널 규칙이 서는 박스는 여기까지만 보고
# 돌리고(규칙이 막는다), 커널이 막아 주지 못하는 박스는 거절한다. YAML · JSON 은 통째로 읽으므로 크기도 묶는다.
_MAX_LOOKS = 100_000
_MAX_TEXT = 64 << 20


class _TooMuch(Exception):
    """다 살피지 못했다."""


def escapes(name: str, base: str = "") -> bool:
    """`base`(세션 폴더 기준 상대 폴더)에서 푼 `name` 이 세션 폴더 밖을 가리키나 — 절대 경로 · 드라이브 문자 · 벗어나는 `..`."""
    s = name.strip(" \t\r\n\"'").replace("\\", "/")
    if s.startswith("/") or re.match(r"[A-Za-z]:/", s):
        return True
    n = posixpath.normpath(posixpath.join(base, s))
    return n == ".." or n.startswith("../")


def _strings(value) -> list[tuple[str, str, str]]:
    """(자리, 칸 이름, 글자) 목록 — 중첩 dict · 목록 안까지. 목록 항목의 칸 이름은 그 목록의 것이다."""
    out, todo = [], [("", "", value)]
    while todo:
        where, key, v = todo.pop()
        if isinstance(v, str):
            out.append((where, key, v))
        elif isinstance(v, dict):
            todo += [(f"{where}.{k}" if where else str(k), str(k), x) for k, x in v.items()][::-1]
        elif isinstance(v, (list, tuple)):
            todo += [(f"{where}[{i}]", key, x) for i, x in enumerate(v)][::-1]
    return out


def _yaml_names(text: str):
    """YAML 글에서 파일일 수 있는 (칸, 값) — 바이너리의 리더처럼 줄 단위로 본다(흐름 목록 · 흐름 묶음 · 다음 줄로 이은 값까지)."""
    key = ""
    for line in re.sub(r"\\\n\s*", "", text.replace("\r\n", "\n").replace("\r", "\n")).split("\n"):
        for piece in re.split(r"[\[\]{},]", line):
            if m := re.match(r"""[\s-]*["']?([A-Za-z_]\w*)["']?\s*:(.*)""", piece):
                key, piece = m.groups()
            v = re.sub(r"(^|\s)#.*", "", piece).strip().removeprefix("- ").strip()
            if v.startswith('"') and "\\" in v:          # 큰따옴표 안의 역슬래시는 이스케이프로 풀린다
                try:
                    v = str(yaml.safe_load(v))
                except yaml.YAMLError:
                    pass
            if v and key and not _LABEL_KEYS.search(key):
                yield key, v.strip("\"'")


def outside_args(args: dict) -> list[str]:
    """세션 밖을 가리키는 인자 — 「칸 = 값」 목록. 여러 줄 글자(재료 카드 등)는 그 안의 `*INCLUDE` 와 「칸: 값」 줄을 본다."""
    bad = []
    for where, key, s in _strings(args):
        if "\n" in s.strip() or "\r" in s.strip():
            text = s.replace("\r\n", "\n").replace("\r", "\n")
            names = [n for _, n in (*_include_names([text.encode("utf-8", "replace")]), *_yaml_names(text))]
        else:
            names = [] if _LABEL_KEYS.search(key) else [s]
        bad += [f"{where} = {n.strip()}" for n in names if escapes(n)]
    return bad


def _blocks(fh, size: int = 4 << 20):
    """파일을 줄 끝에 맞춘 덩어리로 — 큰 덱을 메모리에 담지 않고, 덩어리마다 GIL 을 놓아 이벤트 루프를 막지 않는다."""
    while buf := fh.read(size):
        while not buf.endswith(b"\n") and (more := fh.readline(size)):
            buf += more
            if len(buf) > _MAX_TEXT:            # 줄바꿈이 없는 파일
                raise _TooMuch
        yield buf


def _include_names(blocks):
    """덱 바이트에서 `*INCLUDE` 계열 카드의 (카드, 이름) — 이름 줄의 ` +` 이음(세 줄까지) · `$` 주석은 바이너리의 규칙 그대로이고
    (`include_closure::namesFrom`), `*END` 뒤와 들여쓴 카드 · `_TRANSFORM` 의 뒤 줄까지 넓게 본다(넓게 보는 쪽이 안전하다)."""
    card, held, joins = None, "", 0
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
                card, held, joins = None, "", 0
                continue
            pos = end + 1
            t = line.strip().decode("utf-8", "replace")
            if not joins and (not t or t.startswith("$")):
                continue
            if t.endswith(" +") and joins < 2:
                held, joins = held + t[:-2], joins + 1
            else:
                yield card, held + t
                held, joins = "", 0
    if card and held:
        yield card, held


def _names_in(path: Path, key: str):
    """파일 하나가 가리키는 (자리, 이름) — 덱의 `*INCLUDE` 이름, YAML(assemble battery 의 `config` 등)의 칸 값, JSON 의 파일 칸."""
    with path.open("rb") as fh:
        head = fh.read(4096).lstrip(b"\xef\xbb\xbf \t\r\n")
        fh.seek(0)
        yield from _include_names(_blocks(fh))
        ext = path.suffix.lower()
        is_yaml = ext in (".yaml", ".yml") or key == "config"
        if not is_yaml and ext != ".json" and head[:1] not in (b"{", b"["):
            return
        if path.stat().st_size > _MAX_TEXT:
            raise _TooMuch
        fh.seek(0)
        raw = fh.read()
    if is_yaml:
        yield from _yaml_names(raw.decode("utf-8-sig", "replace"))
    else:
        for m in _JSON_FILE.finditer(raw):
            try:
                yield json.loads(m[1]), json.loads(m[2], strict=False)
            except ValueError:
                yield "JSON", m[2][1:-1].decode("utf-8", "replace")


def _walk(root: str, top: str, key: str, parsed: dict, look) -> list[str]:
    """`top` 에서 시작해 인클루드 닫힘을 따라가며 세션 밖을 가리키는 자리를 모은다.

    상대 이름은 바이너리의 규칙대로(`include_closure::resolvePath`) **주 덱의 폴더**에서 풀고, 경로 없는 이름은 `*INCLUDE_PATH` 폴더에서도
    찾는다. 그 폴더가 이름보다 뒤에 나와도 앞의 이름을 다시 찾는다 — 어느 차례로 읽어도 빠지지 않게."""
    base = posixpath.dirname(top)
    bad: list[str] = []
    dirs: list[str] = []
    bare: list[tuple[str, str]] = []           # 경로 없는 이름과 그 칸
    todo, seen = [(top, key)], set()
    while todo:
        rel, key = todo.pop()
        real = os.path.realpath(os.path.join(root, rel))
        me = (real, key == "config")           # 같은 파일이라도 `config` 칸이 가리키면 YAML 로도 읽는다
        if me in seen or not os.path.isfile(real):
            continue
        seen.add(me)
        if not real.startswith(root + os.sep):             # 세션 안에 놓인 링크가 밖을 가리킨다
            bad.append(f"{rel} → 세션 밖 파일로 이어지는 링크")
            continue
        if me not in parsed:
            parsed[me] = []
            try:
                for pair in _names_in(Path(real), key):
                    look()
                    parsed[me].append(pair)
            except OSError:
                pass
        for card, name in parsed[me]:
            if escapes(name, base):
                bad.append(f"{os.path.relpath(real, root)} → {name[:200]} ({card})")
                continue
            if card.startswith("*INCLUDE_PATH"):
                dirs.append(posixpath.join(base, name))
                spots = [(dirs[-1], *b) for b in bare]
            else:
                spots = [(base, name, card)]
                if "/" not in name:
                    bare.append((name, card))
                    spots += [(d, name, card) for d in dirs]
            for d, n, c in spots:
                look()
                if os.path.isfile(os.path.join(root, d, n)):
                    todo.append((posixpath.join(d, n), c))
    return bad


def outside_refs(root: Path, args: dict) -> list[str]:
    """인자가 가리키는 세션 파일(과 그 인클루드 닫힘)이 세션 밖을 가리키는 자리 — 「파일 → 이름(카드)」 목록."""
    left = _MAX_LOOKS

    def look():
        nonlocal left
        left -= 1
        if left < 0:
            raise _TooMuch

    bad: list[str] = []
    parsed: dict[tuple, list] = {}
    tops = {(posixpath.normpath(s.strip()), key == "config"): key for _, key, s in _strings(args)
            if "\n" not in s and "\0" not in s and not escapes(s)}
    for (top, _), key in tops.items():
        try:
            bad += _walk(os.path.realpath(root), top, key, parsed, look)
        except _TooMuch:
            if not kernel_abi():
                bad.append(f"{top} → 인클루드가 너무 많거나 파일이 너무 커서 다 살피지 못했습니다")
            break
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


def one_reason(text: str) -> str:
    """바이너리가 못 읽은 인클루드의 까닭을 하나로 — 「없다」 와 「열 수 없다」 를 가르면 세션 밖에 그 파일이 있는지를 알려 준다."""
    return text.replace("열 수 없", "없")
