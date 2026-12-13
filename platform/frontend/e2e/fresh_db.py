# 올리기 관문의 일회 시험 DB — KOORM_E2E_DATABASE_URL 과 같은 Postgres 에 빈 DB koorm_e2e_<시각> 을 만들어 이 체크아웃의 alembic upgrade head 를 올리고, 그 DB 로 명령 하나를 돌린 뒤 지운다(주소는 찍지 않는다)
"""console-gate.sh --release 가 백엔드 venv python 으로 부른다.

  python fresh_db.py -- <명령 …>

- 관리 접속은 주어진 URL 그대로다(그 DB 에 붙어 CREATE DATABASE) — 같은 서버 · 같은 계정이고 계정에 CREATEDB 권한이 있어야 한다.
- 새 DB 이름은 `koorm_e2e_<UTC 시각>_<난수 4자>`. 명령의 환경에는 KOORM_E2E_DATABASE_URL 을 새 DB 로 바꿔 싣는다.
- 끝나면(성공 · 실패 · Ctrl-C · SIGTERM) `DROP DATABASE … WITH (FORCE)`. 지우는 이름은 늘 이 꼴인지 한 번 더 본다(다른 DB 를 지우지 않는다).
- 명령은 제 세션에서 돈다 — Ctrl-C · SIGTERM 은 이 프로세스가 받아 명령에 SIGINT 를 한 번 넘기고 뒷정리(임시 API · 워커 내리기 · 꼬리표
  지우기)가 끝날 때까지 기다린다(`_run`). 두 번째 Ctrl-C 는 바로 끊는다 — 임시 API · 워커는 부모 죽음 신호로 함께 내린다(harness).
- 돌려주는 코드는 명령의 것 — DB 를 만들거나 올리거나 지우지 못하면 0 이 아닌 코드와 까닭(주소는 가린다).
"""
from __future__ import annotations

import asyncio
import os
import re
import secrets
import signal
import subprocess
import sys
import time
from pathlib import Path

import asyncpg
from sqlalchemy.engine import URL, make_url

BACKEND = Path(__file__).resolve().parents[2] / "backend"
NAME_RE = re.compile(r"koorm_e2e_\d{8}t\d{6}_[0-9a-f]{4}")


def _hide(text: str, *urls: URL) -> str:
    for u in urls:
        for form in {u.render_as_string(hide_password=False), u.set(drivername="postgresql").render_as_string(hide_password=False)}:
            text = text.replace(form, "<주소>")
        if u.password:
            text = text.replace(str(u.password), "<비밀>")
    return text


async def _admin(url: URL, sql: str) -> None:
    conn = await asyncpg.connect(url.set(drivername="postgresql").render_as_string(hide_password=False))
    try:
        await conn.execute(sql)
    finally:
        await conn.close()


def _drop(admin: URL, name: str) -> None:
    assert NAME_RE.fullmatch(name), name          # 이 꼴이 아니면 지우지 않는다
    asyncio.run(_admin(admin, f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))


def _term(*_) -> None:
    """SIGTERM 도 Ctrl-C 처럼 — main 의 finally 가 DB 를 지운다."""
    raise KeyboardInterrupt


def main(argv: list[str]) -> int:
    if not argv or argv[0] != "--" or len(argv) < 2:
        print("쓰기: fresh_db.py -- <명령 …>", file=sys.stderr)
        return 2
    cmd = argv[1:]
    raw = os.environ.get("KOORM_E2E_DATABASE_URL", "")
    if not raw:
        print("✗ KOORM_E2E_DATABASE_URL 이 없다 — 새 DB 를 만들 서버를 모른다", file=sys.stderr)
        return 2
    admin = make_url(raw)
    name = f"koorm_e2e_{time.strftime('%Y%m%dt%H%M%S', time.gmtime())}_{secrets.token_hex(2)}"
    fresh = admin.set(database=name)

    signal.signal(signal.SIGTERM, _term)
    try:
        asyncio.run(_admin(admin, f'CREATE DATABASE "{name}"'))
    except Exception as exc:  # noqa: BLE001 — 까닭을 말하고 끝낸다
        print(f"✗ 일회 DB 를 만들지 못했다 — {_hide(str(exc), admin)}", file=sys.stderr)
        return 1
    print(f"일회 시험 DB {name} — 만들었다(같은 서버)", flush=True)
    rc, dropped = 1, False
    try:
        rc = _migrate_and_run(fresh, admin, name, cmd)
    except KeyboardInterrupt:
        print("멈췄다 — 일회 DB 를 지운다", file=sys.stderr)
        rc = 130
    finally:
        try:
            _drop(admin, name)
            dropped = True
            print(f"일회 시험 DB {name} — 지웠다", flush=True)
        except Exception as exc:  # noqa: BLE001
            print(f"✗ 일회 DB {name} 를 지우지 못했다 — 손으로 지운다: {_hide(str(exc), admin, fresh)}", file=sys.stderr)
    return rc if dropped else (rc or 1)


def _migrate_and_run(fresh: URL, admin: URL, name: str, cmd: list[str]) -> int:
    """이 체크아웃의 alembic upgrade head → 명령(환경의 KOORM_E2E_DATABASE_URL 을 새 DB 로)."""
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
    env.update(KOORM_DATABASE_URL=fresh.render_as_string(hide_password=False), PYTHONPATH=str(BACKEND), PYTHONDONTWRITEBYTECODE="1")
    mig = subprocess.run([sys.executable, "-B", "-m", "alembic", "upgrade", "head"], cwd=BACKEND, env=env,
                         capture_output=True, text=True, timeout=600)
    if mig.returncode != 0:
        print(f"✗ alembic upgrade head 실패 rc={mig.returncode}\n{_hide((mig.stdout + mig.stderr)[-4000:], admin, fresh)}", file=sys.stderr)
        return 1
    head = subprocess.run([sys.executable, "-B", "-m", "alembic", "current"], cwd=BACKEND, env=env, capture_output=True, text=True, timeout=120)
    print(f"일회 시험 DB {name} — alembic {(head.stdout.strip().splitlines() or ['?'])[-1]}", flush=True)
    run_env = dict(os.environ, KOORM_E2E_DATABASE_URL=fresh.render_as_string(hide_password=False))
    return _run(cmd, run_env)


def _run(cmd: list[str], env: dict[str, str], grace: float = 120.0) -> int:
    """명령을 제 세션(새 프로세스 무리)에서 돌린다 — 터미널의 Ctrl-C 는 이 프로세스만 받는다. 멈추면(KeyboardInterrupt — SIGTERM 도
    `_term` 으로 같다) 명령에 SIGINT 를 한 번 넘기고 뒷정리가 끝날 때까지(grace 초) 기다린 뒤 다시 올린다(main 이 DB 를 지운다). 그사이 또
    멈추거나 grace 를 넘기면 명령의 무리를 SIGKILL 한다.

    예전엔 subprocess.run 이 멈춘 지 0.25 초 만에 명령(pytest)을 SIGKILL 해 그 뒷정리가 돌지 못했고, start_new_session 으로 띄운 임시
    API 가 지운 DB 를 붙든 채 고아로 남았다(검토 12-04)."""
    p = subprocess.Popen(cmd, env=env, start_new_session=True)
    try:
        return p.wait()
    except KeyboardInterrupt:
        print("멈췄다 — 명령에 SIGINT 를 넘기고 뒷정리를 기다린다(한 번 더 멈추면 바로 끊는다)", file=sys.stderr, flush=True)
        try:
            p.send_signal(signal.SIGINT)
            p.wait(timeout=grace)
        except subprocess.TimeoutExpired:
            print(f"뒷정리가 {grace:.0f}초 안에 끝나지 않았다 — 명령을 끊는다", file=sys.stderr, flush=True)
            _kill_group(p)
        except KeyboardInterrupt:
            print("다시 멈췄다 — 명령을 끊는다(임시 API · 워커는 부모 죽음 신호로 내린다)", file=sys.stderr, flush=True)
            _kill_group(p)
        raise


def _kill_group(p: subprocess.Popen) -> None:
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    p.wait()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
