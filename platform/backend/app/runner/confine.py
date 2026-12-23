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

import contextlib
import json
import os
import posixpath
import re
import shutil
import sys
import tempfile
import time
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


_TMP_PREFIX = "koorm-box-"


def _tmp_base() -> Path | None:
    """임시 폴더의 자리 — 실행기를 쓰면 다른 노드에서도 보이는 저장 루트 아래, 아니면 시스템 임시 폴더(None)."""
    return settings.storage_dir / ".tmp" if settings.job_launcher else None


@contextlib.contextmanager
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
    두 배보다 오래된 것만 지운다 — 죽은 직후에 다시 뜬 API 는 두고, 그 뒤의 기동이 치운다."""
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
_JSON_KEY = re.compile(           # 칸 이름은 `\u0066ile` 로도 적을 수 있다
    ('"(?:%s)"' % "|".join("".join(r"(?:%s|\\u00%02x)" % (c, ord(c)) for c in k) for k in _JSON_KEYS)).encode(), re.I)
_JSON_OPEN, _JSON_REST = re.compile(rb'\s*:\s*"'), re.compile(rb'(?:[^"\\]|\\.)*"', re.S)
RULE = ("작업은 그 세션 폴더 안의 파일만 읽고 씁니다 — 파일은 세션에 올리고, 경로는 폴더 이름부터(예: sub/part.k) 적으십시오")

# 살피는 품의 상한 — 이름 하나 · 찾아볼 자리 하나 · 인클루드 카드의 줄 하나를 1 로, 통째로 읽는 글은 YAML 16 바이트 · JSON 512 바이트를 1 로 센다
# (실물 덱은 수천 안이다). 넘으면 커널 규칙이 서는 박스는 여기까지만 보고 돌리고(규칙이 막는다), 커널이 막아 주지 못하는 박스는 거절한다.
_MAX_LOOKS = 100_000
_MAX_LINE = 64 << 20         # 덱의 한 줄
_MAX_VALUE = 8192            # JSON 의 파일 칸 값(적힌 바이트)


class _TooMuch(Exception):
    """다 살피지 못했다."""


def escapes(name: str, base: str = "") -> bool:
    """`base`(세션 폴더 기준 상대 폴더)에서 푼 `name` 이 세션 폴더 밖을 가리키나 — 절대 경로 · 드라이브 문자 · 벗어나는 `..`."""
    s = name.strip(" \t\r\n\"'")
    for s in {s, s.replace("\\", "/")}:         # 역슬래시는 이 박스에서 이름의 글자이고 윈도우 덱에서는 폴더다 — 두 뜻 다 본다
        n = posixpath.normpath(posixpath.join(base, s))
        if s.startswith("/") or re.match(r"[A-Za-z]:/", s) or n == ".." or n.startswith("../"):
            return True
    return False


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


_YAML_ESCAPE = re.compile(r"\\(?:x([0-9A-Fa-f]{2})|u([0-9A-Fa-f]{4})|U([0-9A-Fa-f]{8})|([^xuU]))")


def _yaml_unescape(s: str) -> str:
    """큰따옴표 안의 이스케이프를 바이너리처럼 푼다(`util/YamlComment.h`) — 제어 글자는 폴더를 가르지 않으므로 `_` 로 둔다."""
    return _YAML_ESCAPE.sub(lambda m: chr(int(h, 16) % 0x110000) if (h := m[1] or m[2] or m[3])
                            else m[4] if m[4] in "\"\\/ \t" else "_", s)


def _yaml_names(text: str):
    """YAML 글에서 파일일 수 있는 (칸, 값) — 바이너리의 리더처럼 줄 단위로 본다(흐름 목록 · 흐름 묶음 · 다음 줄로 이은 값까지).

    따옴표가 든 줄은 ` #` 뒤와 이스케이프를 푼 꼴까지 본다 — 어디까지가 따옴표 안인지를 여기서 다시 가르지 않고 넓게 본다."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    seen = set()
    for whole in dict.fromkeys((text, re.sub(r"\\\n\s*", "", text))):
        key = ""
        for line in whole.split("\n"):
            looks = [re.sub(r"(^|\s)#.*", "", line)]
            if '"' in line or "'" in line:
                looks += [line, _yaml_unescape(line)]
            for piece in (p for look in dict.fromkeys(looks) for p in re.split(r"[\[\]{},]", look)):
                if m := re.match(r"""[\s-]*["']?([A-Za-z_]\w*)["']?\s*:(.*)""", piece, re.S):
                    key, piece = m.groups()
                v = piece.strip().removeprefix("- ").strip().strip("\"'")
                if v and key and (key, v) not in seen and not _LABEL_KEYS.search(key):
                    seen.add((key, v))
                    yield key, v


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
            if len(buf) > _MAX_LINE:            # 줄바꿈이 없는 파일
                raise _TooMuch
        yield buf


def _include_names(blocks, look=lambda: None):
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
            look()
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


def _kind(path: str, key: str) -> str:
    """덱 말고도 읽을 꼴 — "yaml" · "json" · "" (확장자가 달라도 바이너리는 칸이 가리키는 대로 읽는다)."""
    if key == "config" or path.lower().endswith((".yaml", ".yml")):
        return "yaml"
    head = b""
    with contextlib.suppress(OSError), open(path, "rb") as fh:
        head = fh.read(4096).lstrip(b"\xef\xbb\xbf \t\r\n")
    return "json" if path.lower().endswith(".json") or head[:1] in (b"{", b"[") else ""


def _names_in(path: str, key: str, look):
    """파일 하나가 가리키는 (자리, 이름) — 덱의 `*INCLUDE` 이름, YAML(assemble battery 의 `config` 등)의 칸 값, JSON 의 파일 칸."""
    kind = _kind(path, key)
    with open(path, "rb") as fh:
        yield from _include_names(_blocks(fh), look)
        if not kind:
            return
        size = fh.tell()
        look(size // (16 if kind == "yaml" else 512))
        fh.seek(0)
        raw = fh.read(size)
    if kind == "yaml":
        yield from _yaml_names(raw.decode("utf-8-sig", "replace"))
        return
    step = 1 << 18                                # 나눠 훑는다 — 정규식 한 번이 도는 동안은 이벤트 루프가 멎는다
    for at in range(0, len(raw), step):
        for m in _JSON_KEY.finditer(raw, at, at + step + 128):
            if m.start() >= at + step or not (o := _JSON_OPEN.match(raw, m.end())):
                continue                          # 다음 조각의 몫이거나, 값이 글이 아니다
            v = _JSON_REST.match(raw, o.end(), o.end() + _MAX_VALUE)
            if not v:
                raise _TooMuch
            look()
            try:
                yield json.loads(m[0]), json.loads(b'"' + v[0], strict=False)
            except ValueError:
                yield "JSON", v[0][:-1].decode("utf-8", "replace")


def _walk(root: str, top: str, key: str, parsed: dict, look, bad: list[str]) -> None:
    """`top` 에서 시작해 인클루드 닫힘을 따라가며 세션 밖을 가리키는 자리를 `bad` 에 모은다.

    상대 이름은 바이너리의 규칙대로(`include_closure::resolvePath`) **주 덱의 폴더**에서 풀고, 경로 없는 이름은 `*INCLUDE_PATH` 폴더에서도
    찾는다. 그 폴더가 이름보다 뒤에 나와도 앞의 이름을 다시 찾는다 — 어느 차례로 읽어도 빠지지 않게. JSON 이 적은 이름은 그 JSON 의 폴더가
    아니라 설정 YAML 의 폴더(세션 뿌리)에서 풀린다(덱 변수). 이월 계획의 짝 파일은 계획의 폴더에 있으므로 거기서도 찾는다."""
    if not os.path.isfile(os.path.join(root, top)):
        return
    base = posixpath.dirname(top)
    homes = [base]                             # 이름을 찾아볼 폴더(벗어났는지는 base 에서 잰다)
    if _kind(os.path.join(root, top), key) == "json":
        base, homes = "", ["", base]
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
            with contextlib.suppress(OSError):
                parsed[me] += _names_in(real, key, look)
        for card, name in parsed[me]:
            look()                             # 한 파일을 여러 덱이 부르면 부를 때마다 센다
            if escapes(name, base):
                bad.append(f"{os.path.relpath(real, root)} → {name[:200]} ({card})")
                continue
            if card.startswith("*INCLUDE_PATH"):
                dirs.append(posixpath.join(base, name))
                spots = [(dirs[-1], *b) for b in bare]
            else:
                spots = [(h, name, card) for h in homes]
                if "/" not in name:
                    bare.append((name, card))
                    spots += [(d, name, card) for d in dirs]
            for d, n, c in spots:
                look()
                if os.path.isfile(os.path.join(root, d, n)):
                    todo.append((posixpath.join(d, n), c))


def outside_refs(root: Path, args: dict) -> list[str]:
    """인자가 가리키는 세션 파일(과 그 인클루드 닫힘)이 세션 밖을 가리키는 자리 — 「파일 → 이름(카드)」 목록."""
    left = _MAX_LOOKS

    def look(n: int = 1):
        nonlocal left
        left -= n
        if left < 0:
            raise _TooMuch

    bad: list[str] = []
    parsed: dict[tuple, list] = {}
    tops = {(posixpath.normpath(s.strip()), key == "config"): key for _, key, s in _strings(args)
            if "\n" not in s and "\0" not in s and not escapes(s)}
    for (top, _), key in tops.items():
        try:
            _walk(os.path.realpath(root), top, key, parsed, look, bad)
        except _TooMuch:
            if settings.job_launcher or not kernel_abi():       # 실행기가 고른 노드의 커널은 여기서 모른다
                bad.append(f"{top} → 인클루드가 너무 많거나 파일이 너무 커서 다 살피지 못했습니다")
            break
    return list(dict.fromkeys(bad))            # 한 파일을 여러 덱이 부르면 같은 말이 되풀이된다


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
