# 세션 파일이나 zip 묶음을 이름으로 찾아 읽고 지문을 견주는 읽기 전용 상자
from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile
from pathlib import Path

MAX_MEMBERS = 2000
MAX_TOTAL_BYTES = 2 * 1024 ** 3      # 묶음을 풀었을 때의 합 — 덱이 든 묶음까지
MAX_TEXT_BYTES = 128 * 1024 ** 2     # JSON · CSV 하나

_UNSAFE = re.compile(r"[^A-Za-z0-9._/-]")
SHA = re.compile(r"[0-9a-f]{64}")


class Unreadable(ValueError):
    """읽지 못하는 파일 — 글을 그대로 사람에게 보인다."""


class Box:
    """이름 → 내용. 내용은 바이트 · 디스크 경로 · zip 안의 파일이고, 부를 때만 읽는다."""

    def __init__(self, items: dict[str, bytes | Path] | None = None):
        self._items: dict = dict(items or {})

    @classmethod
    def unzip(cls, source: bytes | Path, name: str = "묶음") -> "Box":
        try:
            zf = zipfile.ZipFile(io.BytesIO(source) if isinstance(source, bytes) else source)
        except (zipfile.BadZipFile, OSError) as exc:
            raise Unreadable(f"{name}: zip 을 읽지 못했습니다({exc})")
        infos = [i for i in zf.infolist() if not i.is_dir()]
        if len(infos) > MAX_MEMBERS:
            raise Unreadable(f"{name}: 파일이 너무 많습니다({len(infos)} > {MAX_MEMBERS})")
        if sum(i.file_size for i in infos) > MAX_TOTAL_BYTES:
            raise Unreadable(f"{name}: 풀면 {MAX_TOTAL_BYTES >> 30} GB 를 넘습니다")
        items = {i.filename.replace("\\", "/"): (zf, i) for i in infos}
        if len(items) != len(infos):
            raise Unreadable(f"{name}: 같은 이름의 파일이 두 번 들어 있습니다")
        return cls(items)

    @classmethod
    def gather(cls, files: list[tuple[str, Path]]) -> "Box":
        """(이름, 디스크 경로)들을 한 상자로. zip 은 풀어 넣고, 이름이 겹치면 어느 것인지 고르지 않는다."""
        items: dict = {}
        for name, path in files:
            for key, item in (cls.unzip(path, name)._items if name.lower().endswith(".zip") else {name: path}).items():
                if key in items:
                    raise Unreadable(f"{name}: 「{key}」 이 다른 파일에도 있습니다. 한쪽만 주십시오")
                items[key] = item
        return cls(items)

    def add(self, name: str, path: Path) -> None:
        """이름으로 찾을 때만 쓰는 파일을 더한다. 이미 있는 이름은 그대로 둔다."""
        self._items.setdefault(name, path)

    def loose(self, key: str) -> bool:
        """묶음 안이 아니라 따로 있는 파일인가."""
        return not isinstance(self._items[key], tuple)

    @property
    def names(self) -> list[str]:
        return list(self._items)

    def find(self, name: str) -> str | None:
        """적힌 이름의 파일. 그대로 없으면 세션이 바꿔 적은 이름(한글 · 공백 → _), 그다음 폴더를 뺀 이름이 하나뿐인 것."""
        want = name.replace("\\", "/")
        for got in (want, _UNSAFE.sub("_", want)):
            if got in self._items:
                return got
        leaf = _UNSAFE.sub("_", want).rsplit("/", 1)[-1]
        hits = [n for n in self._items if _UNSAFE.sub("_", n).rsplit("/", 1)[-1] == leaf]
        return hits[0] if len(hits) == 1 else None

    def _open(self, key: str):
        item = self._items[key]
        return io.BytesIO(item) if isinstance(item, bytes) else item[0].open(item[1]) if isinstance(item, tuple) else open(item, "rb")

    def read(self, key: str, limit: int = MAX_TEXT_BYTES) -> bytes:
        try:
            with self._open(key) as f:
                raw = f.read(limit + 1)
        except (OSError, zipfile.BadZipFile, RuntimeError, NotImplementedError) as exc:
            raise Unreadable(f"{key}: 읽지 못했습니다({exc})")
        if len(raw) > limit:
            raise Unreadable(f"{key}: {limit >> 20} MB 를 넘습니다")
        return raw

    def sha256(self, key: str) -> str:
        digest = hashlib.sha256()
        try:
            with self._open(key) as f:
                while chunk := f.read(1 << 20):
                    digest.update(chunk)
        except (OSError, zipfile.BadZipFile, RuntimeError, NotImplementedError) as exc:
            raise Unreadable(f"{key}: 읽지 못했습니다({exc})")
        return digest.hexdigest()

    def json(self, key: str) -> dict:
        return parse_json(self.read(key), key)


def parse_json(raw: bytes, name: str) -> dict:
    def number(text):
        raise Unreadable(f"{name}: 수가 아닌 값({text})이 있습니다")

    def once(pairs):
        out = {}
        for k, v in pairs:
            if k in out:
                raise Unreadable(f"{name}: 칸 「{k}」 이 두 번 적혀 있습니다")
            out[k] = v
        return out
    try:
        doc = json.loads(raw.decode("utf-8-sig"), parse_constant=number, object_pairs_hook=once)
    except (UnicodeDecodeError, RecursionError, json.JSONDecodeError) as exc:
        raise Unreadable(f"{name}: JSON 으로 읽지 못했습니다({exc})")
    if not isinstance(doc, dict):
        raise Unreadable(f"{name}: JSON 객체가 아닙니다")
    return doc


def is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) < 1e300


def number(v: float) -> float | int:
    """덧셈 · 단위 바꾸기가 남긴 끝수를 뗀다(35 µm → 0.035)."""
    r = float(f"{v:.9g}")
    return int(r) if r == int(r) and abs(r) < 1e15 else r


class Notes:
    """거절 까닭 · 경고 · 빈칸. 한 줄마다 칸 이름과 한국어 한 문장."""

    def __init__(self):
        self.problems: list[dict] = []
        self.warnings: list[dict] = []

    def bad(self, field: str, text: str, **more) -> None:
        row = {"field": field, "text": text, **more}
        if row not in self.problems:
            self.problems.append(row)

    def warn(self, field: str, text: str) -> None:
        if (row := {"field": field, "text": text}) not in self.warnings:
            self.warnings.append(row)
