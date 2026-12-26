"""Parse an LS-DYNA .k file into structured metadata.

Three sources combined:
  1. `KooRemapper info <file>`       → nodes / elements / parts / bounding box
  2. direct text scan (1열 규칙)      → newline kind + *PART titles + keyword counts
  3. `KooRemapper modelmeta <cfg>`   → per-part metrics · connectivity · ★*INCLUDE 닫힘(`meta.includes` 의 정본 —
                                       옛 바이너리 · modelmeta 실패 때만 2 의 훑기가 이름을 댄다)

The result is cached in session_files.meta so the frontend / MCP can answer
"안에 어떤 파일이 들어있는지" (what's inside) without re-running the binary.
"""
from __future__ import annotations

import mmap
import re
from pathlib import Path

from app.runner import confine
from app.runner.binary import run_kooremapper
from app.runner.kfile_modelmeta import run_modelmeta

_NUM = r"([-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)"
_RE_NODES = re.compile(r"^Nodes:\s+(\d+)", re.M)
_RE_ELEMS = re.compile(r"^Elements:\s+(\d+)", re.M)
_RE_PARTS = re.compile(r"^Parts:\s+(\d+)", re.M)
_RE_MIN = re.compile(rf"^Min bound:\s+\({_NUM},\s*{_NUM},\s*{_NUM}\)", re.M)
_RE_MAX = re.compile(rf"^Max bound:\s+\({_NUM},\s*{_NUM},\s*{_NUM}\)", re.M)
_RE_SIZE = re.compile(rf"^Size:\s+\({_NUM},\s*{_NUM},\s*{_NUM}\)", re.M)


def _parse_info_stdout(text: str) -> dict:
    out: dict = {}
    if m := _RE_NODES.search(text):
        out["nodes"] = int(m.group(1))
    if m := _RE_ELEMS.search(text):
        out["elements"] = int(m.group(1))
    if m := _RE_PARTS.search(text):
        out["parts"] = int(m.group(1))
    if m := _RE_MIN.search(text):
        out["bbox_min"] = [float(m.group(i)) for i in (1, 2, 3)]
    if m := _RE_MAX.search(text):
        out["bbox_max"] = [float(m.group(i)) for i in (1, 2, 3)]
    if m := _RE_SIZE.search(text):
        out["size"] = [float(m.group(i)) for i in (1, 2, 3)]
    out["valid"] = "[OK] Mesh is valid" in text
    if (at := text.find("Mesh has validation errors:")) >= 0:
        # 없는 절점을 가리키는 요소 — 수와 앞의 몇 줄(덱 비교가 원본보다 늘었는지 본다)
        lines = re.findall(r"^  - (.+)$", text[at:], re.M)
        out["mesh_errors"] = {"count": len(lines), "top": [re.sub(r"^Element (\d+) references non-existent node (-?\d+)$", r"요소 \1 → 절점 \2", x)[:200]
                                                          for x in lines[:3]]}
    if ref := _parse_ref_dangling(text):
        out["ref_dangling"] = ref
    return out


# `info` 의 참조 무결성 보고를 업로드 메타로 옮긴다 (P1-5).
#
# ⚠ **등급을 지운 채 옮기면 안 된다.** `*INCLUDE` 를 못 읽었으면 그 안에 정의됐을 수 있어
# 단정할 수 없다 — 바이너리가 `[ERROR] 정의되지 않은 …`(단정)과
# `[WARN] … 정의를 못 찾은 …`(불확실)으로 나눠 말한다. 잡 제출 게이트는 **단정 등급만** 막는다.
_RE_REF_CERTAIN = re.compile(r"^\[ERROR\] 정의되지 않은 것을 가리키는 카드 (\d+)건", re.M)
_RE_REF_MAYBE = re.compile(r"^\[WARN\] 이 덱 안에서 정의를 못 찾은 참조 (\d+)건", re.M)
_RE_REF_DAMAGED = re.compile(r"^\[ERROR\] 망가진 카드 (\d+)건", re.M)
_RE_REF_ITEM = re.compile(r"^  line (\d+) (\*\S+): (.+)$", re.M)
_RE_REF_UNREAD = re.compile(r"^  \*INCLUDE 안은 보지 않았습니다: (.+)$", re.M)


def _parse_ref_dangling(text: str, top_n: int = 5) -> dict | None:
    certain = int(m.group(1)) if (m := _RE_REF_CERTAIN.search(text)) else 0
    maybe = int(m.group(1)) if (m := _RE_REF_MAYBE.search(text)) else 0
    damaged = int(m.group(1)) if (m := _RE_REF_DAMAGED.search(text)) else 0
    if not (certain or maybe or damaged):
        return None
    items = [
        {"line": int(li), "keyword": kw, "what": what.strip()}
        for li, kw, what in _RE_REF_ITEM.findall(text)[:top_n]
    ]
    unread = []
    if m := _RE_REF_UNREAD.search(text):
        unread = [s.strip() for s in confine.one_reason(m.group(1)).split(",") if s.strip()]
    return {
        "count": certain or maybe,
        # 단정할 수 있는가 — 잡 제출을 막을지 가르는 값이다. 망가진 카드는 인클루드와 무관하다.
        "grade": "certain" if (certain or damaged) else "uncertain",
        "damaged": damaged,
        "top": items,
        "unread_includes": unread,
    }


# Only scan files that look like keyword decks (skip binary/large blobs).
_KEYWORD_HINT = re.compile(r"^\s*\*", re.M)


def _is_keyword_line(line: str) -> bool:
    """키워드 줄 — **1열이 `*`** 이고 그다음이 글자다(LS-DYNA 「키워드 앞 `*` 는 1열」 · 바이너리 `deckscan::isKeywordLine` 과 같다).

    들여 쓴 `*` 줄 · `*` 뒤가 글자가 아닌 줄은 앞 블록의 데이터다(`*COMMENT` 글 속의 「  *PART」 는 파트가 아니다). 예전엔 앞뒤 빈칸을
    떼고 `*` 를 보아 그 줄도 키워드로 셌다(2026-12-12 · 사용자 결정 Q4 — 훑기를 1열 규칙으로 맞춘다).
    """
    return len(line) > 1 and line[0] == "*" and line[1].isascii() and line[1].isalpha()


def _last_byte(path: Path) -> bytes:
    with path.open("rb") as fh:
        fh.seek(0, 2)
        if not fh.tell():
            return b""
        fh.seek(-1, 2)
        return fh.read(1)


def _keyword_lines(mm: mmap.mmap):
    """파일의 키워드 줄 (자리, 줄) — 1열의 `*` 를 바이트로 찾아 그 줄만 푼다(수백 MB 도 메모리에 올리지 않는다)."""
    at = 0 if mm[:1] == b"*" else mm.find(b"\n*") + 1
    while mm[at:at + 1] == b"*":
        line = mm[at:at + 200].split(b"\n", 1)[0].decode("latin-1")
        if _is_keyword_line(line):
            yield at, line
        hit = mm.find(b"\n*", at)
        if hit < 0:
            break
        at = hit + 1


def _count_keywords(path: Path) -> dict[str, int]:
    """파일 전체의 키워드 수."""
    out: dict[str, int] = {}
    with path.open("rb") as fh, mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ) as mm:
        for _, line in _keyword_lines(mm):
            kw = line.split()[0].upper()
            out[kw] = out.get(kw, 0) + 1
    return out


def _cell(mm: mmap.mmap, at: int, card: int, cell: int, width: int) -> str:
    """키워드 줄(at) 아래 card 번째 줄의 cell 번째 칸 — 주석은 세지 않고, 쉼표로 적은 줄도 읽는다. 없으면 빈 글."""
    rows = []
    for row in mm[at:at + 8192].split(b"\n")[1:]:
        if row[:1] == b"*":
            break
        if row[:1] != b"$":
            rows.append(row.decode("latin-1"))
    row = rows[card - 1] if len(rows) >= card else ""
    cells = row.split(",") if "," in row else [row[k:k + width] for k in range(0, len(row), width)]
    return cells[cell - 1].strip() if len(cells) >= cell else ""


def shell_contact_plane(files: list[tuple[Path, int]]) -> int | None:
    """덱의 CNTCO — `*CONTROL_SHELL` 셋째 카드의 셋째 칸(Vol_I 12-510 ~ 512). 카드나 칸이 없으면 기본 0, 카드끼리 다르거나 `&이름` 이면 None.

    files 는 (파일, 그 안의 `*CONTROL_SHELL` 수) — 주 덱이 먼저다. 그 수를 채우면 뒤는 읽지 않는다."""
    got, deck_long = set(), False
    try:
        for n, (path, left) in enumerate(files):
            with path.open("rb") as fh, mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ) as mm:
                long = deck_long                               # 인클루드는 주 덱의 칸 폭으로 읽는다
                for at, line in _keyword_lines(mm):
                    kw, end = line.split()[0].upper(), line.rstrip()[-1]
                    if kw == "*KEYWORD":
                        long |= bool(re.search(r"[\s,]LONG(=[YK]|[\s,]|$)", re.sub(r"\s*=\s*", "=", line.upper())))
                        deck_long |= n == 0 and long
                    if kw == "*END" or left <= 0:
                        break
                    if kw.rstrip("+-%") == "*CONTROL_SHELL":
                        left -= 1                              # 키워드 끝의 + 와 - 는 그 카드만 20 칸 · 10 칸으로 바꾼다(Vol_I 2-30)
                        got.add(int(_cell(mm, at, 3, 3, 20 if end == "+" or (long and end not in "-%") else 10) or 0))
    except (OSError, ValueError):
        return None
    return (got or {0}).pop() if len(got) < 2 else None


def _scan_keywords(path: Path, max_bytes: int = 8_000_000) -> dict:
    """Lightweight text scan for newline kind, *PART titles, and keyword counts (1열 규칙).

    `includes` 는 **되돌림 값**이다 — `inspect_kfile` 이 modelmeta 의 인클루드 닫힘(정본)으로 덮고, 그 칸이 없을 때(옛 바이너리 ·
    modelmeta 실패)만 이 값이 남는다. 이 훑기는 카드마다 첫 이름 하나만 보고 ` +` 이음 · 중첩 · `*END` 를 모른다.
    """
    includes: list[str] = []
    part_titles: list[str] = []
    keywords: dict[str, int] = {}
    try:
        size = path.stat().st_size
        # ⚠ 바이트로 읽는다. 예전에는 `open("r", errors="ignore")` 였는데 두 가지가 틀렸다 —
        # (1) universal-newlines 가 CRLF 를 LF 로 바꿔 **개행 종류를 보고할 수 없었고**,
        # (2) `errors="ignore"` 는 latin-1 바이트를 조용히 버려 원문과 어긋난다.
        # LS-DYNA 덱은 latin-1 이 1:1 이라 손실이 없다.
        with path.open("rb") as fh:
            raw = fh.read(max_bytes)
        text = raw.decode("latin-1")
    except OSError:
        return {}

    # 개행 판정 — 규약은 count(CRLF)*2 > count(LF)(요청서 DF-01). 덱을 왕복시켰을 때
    # 개행이 바뀌었는지 플랫폼에서 볼 수 있어야 한다.
    n_crlf = raw.count(b"\r\n")
    n_lf = raw.count(b"\n")
    newline = "crlf" if n_crlf * 2 > n_lf else "lf"
    final_newline = _last_byte(path) == b"\n"

    lines = text.splitlines()
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        if _is_keyword_line(line):
            kw = line.split()[0].upper()
            keywords[kw] = keywords.get(kw, 0) + 1
            if kw == "*INCLUDE":
                # next non-comment line is the path
                j = i + 1
                while j < n and (lines[j].lstrip().startswith("$") or not lines[j].strip()):
                    j += 1
                if j < n and not _is_keyword_line(lines[j]):     # 다음 키워드가 카드를 끝낸다 — 그 줄은 이름이 아니다
                    includes.append(lines[j].strip())
            elif kw == "*PART":
                # the title is the first non-comment data line after *PART
                j = i + 1
                while j < n and (lines[j].lstrip().startswith("$")):
                    j += 1
                if j < n and lines[j].strip() and not _is_keyword_line(lines[j]):
                    part_titles.append(lines[j].strip())
        i += 1

    whole = size <= max_bytes
    if not whole:                    # 큰 파일의 카드는 끝까지 센다 — 앞 8 MB 만 세면 뒤에 있는 하중 · 해석 설정 · *END 가 없는 것으로 보인다
        keywords = _count_keywords(path)

    return {
        "newline": newline,
        "n_crlf": n_crlf,
        "n_lines": n_lf,
        "final_newline": final_newline,
        "includes": includes,
        "part_titles": part_titles[:50],
        "keyword_counts": keywords,
        "keyword_counts_whole": True,
        "truncated_scan": not whole,
    }


def inspect_kfile(path: Path) -> dict:
    """Return combined metadata dict for a .k file (best-effort, never raises)."""
    meta: dict = {"filename": path.name}
    suffix = path.suffix.lower()

    # Mesh stats via the binary (only meaningful for keyword decks).
    if suffix in (".k", ".key", ".dyn", ".dynain", ".inc"):
        try:
            res = run_kooremapper(["info", str(path)], cwd=path.parent, decks=[path], timeout=120)
            meta.update(_parse_info_stdout(res.stdout))
            if res.exit_code != 0 and not meta.get("nodes"):
                meta["info_error"] = (res.stderr or res.stdout)[-500:]
        except FileNotFoundError as exc:
            meta["info_error"] = str(exc)
        meta.update(_scan_keywords(path))
        # 파트 메트릭·재료·접촉 connectivity 자동 추출 (detect off — 빠름; 카드 기반).
        # 기하 탐지(detect on)는 무거우므로 온디맨드 엔드포인트에서 실행한다.
        try:
            mm = run_modelmeta(path, detect=False)
            if mm is not None:
                meta["modelmeta"] = mm
        except Exception as exc:  # noqa: BLE001 — inspect 는 절대 실패하면 안 됨
            meta["modelmeta"] = {"error": str(exc)}
        # ★`meta.includes` 의 정본은 바이너리의 인클루드 닫힘이다(2026-12-12 · 사용자 결정 Q4) — 이름 여러 장 · ` +` 이음 · 중첩 ·
        #   파일마다 첫 `*END` · 1열 규칙 · `*INCLUDE_PATH` 를 LS-DYNA 처럼 읽은 맨 `*INCLUDE` 이름(적힌 그대로 · 읽은 차례)이다.
        #   소비자(`include_status` · `dangling_status` · `_reinspect_includers`)가 보는 꼴(이름 글자 목록)은 그대로고, 찾았나 ·
        #   따라가지 않은 카드는 `meta.modelmeta.include_closure` 에 있다. 그 칸이 없으면(옛 바이너리 · modelmeta 실패) 위 훑기의
        #   이름으로 되돌아간다 — 어느 쪽인지 `includes_source` 가 말한다
        names = _closure_names(meta.get("modelmeta"))
        if names is not None:
            meta["includes"] = names
            meta["includes_source"] = "modelmeta"
        elif "includes" in meta:
            meta["includes_source"] = "scan"

    return meta


def _closure_names(mm) -> list[str] | None:
    """modelmeta 결과의 인클루드 닫힘 이름 목록 — 칸이 없거나 꼴이 어긋나면 None(되돌림)."""
    closure = mm.get("include_closure") if isinstance(mm, dict) else None
    names = closure.get("names") if isinstance(closure, dict) else None
    if not isinstance(names, list) or not all(isinstance(n, dict) and isinstance(n.get("name"), str) for n in names):
        return None
    return [n["name"] for n in names]
