# 세션 폴더의 이름 자리(O_EXCL)에 쓰는 네 길이 끊길 때 fd 를 한 번만 닫고 잡은 자리를 지우는지 — 쓰기가 줄에 선 동안 · 쓰레드가 도는 동안
"""적대 검토 12-05 §2 의 시험 구멍 — 고침 일꾼 시험이 못 잡던 변이 다섯(리포트 HTML · 시나리오 실패 길의 fd 닫기 · 자리 지우기, 꾸러미 끊김
길의 fd 닫기)을 잡는다. 검토 탐침(e03a · e03b)을 리포 꼴로 옮겼다. 규격은 `storage.reserve_name` · `write_reserved` · `close_unwritten`
머리글 — 「잡은 자리의 파일은 잡은 쪽이 만든 것」 · 「쓰기 · 지문이 깨지거나 끊기면 잡은 자리를 지운다」 · 「쓰기가 시작하기 전에
끊기면 fd 를 닫는다」. 만든 사용자 · 세션 · 파일은 끝에 지운다."""
from __future__ import annotations

import asyncio
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest

from app.database import SessionLocal
from app.models import ImpactReport, Session
from app.modules.reports import services as rsvc
from app.modules.sessions import services as svc
from app.shared import storage

from test_cae_bridges import FIX, _drop, _make

_aio = pytest.mark.asyncio(loop_scope="session")
RAW = b"*KEYWORD\n$ cut\n*END\n"


def fds(marker: str) -> dict[str, str]:
    """이 프로세스가 연 fd 가운데 경로에 `marker`(세션 id)가 든 것."""
    out = {}
    for fd in os.listdir("/proc/self/fd"):
        try:
            link = os.readlink(f"/proc/self/fd/{fd}")
        except OSError:
            continue
        if marker in link:
            out[fd] = link.rsplit("/", 1)[-1]
    return out


async def settle(marker: str, timeout: float = 5.0) -> dict[str, str]:
    """쓰기 쓰레드가 끝나 그 자리의 fd 가 닫히기를 기다린다 — 끝까지 남은 것을 돌려준다(남았으면 닫아 둔다)."""
    end = time.monotonic() + timeout
    while True:
        left = fds(marker)
        if not left:
            return {}
        if time.monotonic() > end:
            for k in left:
                try:
                    os.close(int(k))
                except OSError:
                    pass
            return left
        await asyncio.sleep(0.02)


def tree(root: Path) -> list[str]:
    """세션 폴더 안의 파일(상대 경로 · 크기) — 폴더는 끝에 `/`."""
    if not root.exists():
        return []
    out = []
    for p in sorted(root.rglob("*")):
        rel = str(p.relative_to(root))
        out.append(rel + "/" if p.is_dir() and not p.is_symlink() else f"{rel}:{p.lstat().st_size}")
    return out


def files(root: Path) -> list[str]:
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()) if root.exists() else []


def _writer(kind: str, sid: str, rid: str, raw: bytes, name: str):
    async def run():
        async with SessionLocal() as d:
            sess = await d.get(Session, sid)
            if kind == "upload":
                return (await svc.add_uploaded_file(d, sess, filename=name, raw=raw)).filename
            if kind == "html":
                return (await rsvc._store_report_html(sess, name, raw)).filename
            if kind == "scenario":
                return (await rsvc._store_scenario(d, sess, raw, name, summary={}))[0].filename
            rep = await d.get(ImpactReport, rid)
            return (await rsvc.attach_ontology(d, rep, raw, filename=name))["file"]
    return run


_NAMES = {"upload": "cut.k", "html": "cut.html", "scenario": "cut.json", "bundle": "cut.ontology.json"}


@_aio
@pytest.mark.parametrize("kind", ["upload", "html", "scenario", "bundle"])
async def test_a_write_cut_while_still_queued_closes_its_fd_and_removes_its_place(db, monkeypatch, kind):
    """쓰기 일이 실행기 줄에 서 있는 동안 끊는다 — 실행기를 쓰레드 하나로 바꾸고 그 하나를 막아 둔다(가로채기 없이 진짜 줄). 규격 — fd 를
    닫고 잡은 자리를 지운다. 막힌 것이 풀린 뒤에도 그 쓰기는 돌지 않는다(파일이 다시 생기지 않는다)."""
    u, rep = await _make(db)
    uid, sid, rid = u.id, rep.session_id, rep.id
    root = storage.ensure_session_dir(uid, sid)
    raw = FIX.read_bytes() if kind == "bundle" else RAW
    monkeypatch.setattr(svc, "inspect_kfile", lambda _p: {})
    loop = asyncio.get_running_loop()
    async with SessionLocal() as warm:          # 접속을 미리 열어 둔다 — 새 접속의 이름 풀기도 실행기를 쓴다
        await warm.get(Session, sid)
    old, gate, ex = loop._default_executor, threading.Event(), ThreadPoolExecutor(1)
    loop.set_default_executor(ex)
    blocker = loop.run_in_executor(None, gate.wait, 30)
    try:
        task = asyncio.create_task(_writer(kind, sid, rid, raw, _NAMES[kind])())
        end = time.monotonic() + 10
        while not any(_NAMES[kind].split(".")[0] in f for f in files(root)) and time.monotonic() < end and not task.done():
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.05)
        held, placed = fds(sid), tree(root)
        task.cancel()
        res = (await asyncio.gather(task, return_exceptions=True))[0]
        after_cut_fd, after_cut = fds(sid), tree(root)
        gate.set()
        await blocker
        await asyncio.sleep(0.3)               # 줄에 있던 쓰기가 돈다면 지금 돈다
        left = await settle(sid, 3)
        end_tree = tree(root)
    finally:
        gate.set()
        loop._default_executor = old
        ex.shutdown(wait=True)
        monkeypatch.undo()
    try:
        assert isinstance(res, asyncio.CancelledError), repr(res)
        assert held, "자리를 잡았을 때 fd 가 열려 있지 않았다(탐침이 틈을 못 만들었다)"
        assert not after_cut_fd and not left, f"끊긴 뒤 fd 가 남았다: {after_cut_fd or left}"
        assert not [f for f in files(root) if "cut" in f], f"끊긴 쓰기가 자리를 남겼거나 다시 만들었다: {end_tree}"
    finally:
        await _drop(db, u)


@_aio
@pytest.mark.parametrize("cut", ["prepop", "midwrite"])
@pytest.mark.parametrize("kind", ["upload", "html", "scenario", "bundle"])
async def test_a_write_cut_while_its_thread_runs_closes_the_fd_once_and_spares_the_next_file(db, monkeypatch, kind, cut):
    """쓰기 쓰레드가 **도는 중**에 끊는다 — `prepop` 은 쓰레드가 fd 를 상자에서 꺼내기 전(정리가 먼저 꺼내 닫는다), `midwrite` 는 꺼낸 뒤
    (쓰레드가 닫는다). 끊긴 뒤 · 쓰레드가 끝나기 전에 같은 이름을 다른 쓰기가 잡는다. 규격 — fd 는 한 번만 닫힌다(두 번 닫으면 그사이 다시
    쓰인 번호에 남의 바이트를 쓴다) · 늦게 끝난 쓰레드가 뒤에 선 파일을 건드리지 않는다."""
    u, rep = await _make(db)
    uid, sid, rid = u.id, rep.session_id, rep.id
    root = storage.ensure_session_dir(uid, sid)
    raw = FIX.read_bytes() if kind == "bundle" else RAW
    monkeypatch.setattr(svc, "inspect_kfile", lambda _p: {})
    started, release, thread_err = threading.Event(), threading.Event(), []
    if cut == "prepop":
        real = storage.write_reserved

        def held(box, data):
            first = not started.is_set()
            if first:
                started.set()
                release.wait(30)
            try:
                return real(box, data)
            except BaseException as exc:    # noqa: BLE001 — 쓰레드 안의 오류를 적는다
                thread_err.append(repr(exc))
                raise
        monkeypatch.setattr(storage, "write_reserved", held)
    else:
        real_fdopen = os.fdopen

        def slow_fdopen(fd, *a, **k):
            try:
                link = os.readlink(f"/proc/self/fd/{fd}")
            except OSError as exc:
                thread_err.append(f"fdopen 에 온 fd 가 이미 닫혀 있다: {exc!r}")
                link = ""
            if sid in link and not started.is_set():
                started.set()
                release.wait(30)
            try:
                return real_fdopen(fd, *a, **k)
            except BaseException as exc:    # noqa: BLE001
                thread_err.append(repr(exc))
                raise
        monkeypatch.setattr(os, "fdopen", slow_fdopen)
    try:
        task = asyncio.create_task(_writer(kind, sid, rid, raw, _NAMES[kind])())
        end = time.monotonic() + 10
        while not started.is_set() and time.monotonic() < end and not task.done():
            await asyncio.sleep(0.01)
        was_started = started.is_set()
        task.cancel()
        res = (await asyncio.gather(task, return_exceptions=True))[0]
        mid_fd, mid_tree = fds(sid), tree(root)
        # 끊긴 자리가 비었다 — 같은 이름을 다른 쓰기가 잡는다(바이트가 다르다 · 꾸러미는 같은 꾸러미를 다시 붙인다)
        other = RAW + b"$ second\n" if kind != "bundle" else raw
        second = await asyncio.wait_for(_writer(kind, sid, rid, other, _NAMES[kind])(), 30)
        second_tree = tree(root)
        release.set()
        left = await settle(sid, 5)
        await asyncio.sleep(0.2)
        end_tree = tree(root)
        second_path = root / second
        second_ok = second_path.is_file() and second_path.read_bytes() == other
    finally:
        release.set()
        monkeypatch.undo()
    try:
        assert was_started and isinstance(res, asyncio.CancelledError), (was_started, repr(res))
        assert not thread_err, thread_err
        assert not left, f"fd 가 남았다: {left}"
        assert second_ok, "늦게 끝난 쓰레드가 뒤에 선 파일을 덮었거나 지웠다"
        assert [f for f in files(root) if "cut" in f] == [second], end_tree
    finally:
        await _drop(db, u)
