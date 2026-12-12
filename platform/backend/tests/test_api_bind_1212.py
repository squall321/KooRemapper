# API 컨테이너의 uvicorn 이 붙는 주소 — 환경 값 KOORM_API_BIND, 비우면 127.0.0.1(사용자 결정 12-12 「KOORM_API_BIND 로 읽고 기본은 127.0.0.1」)
"""왜 이 시험이 있나 (2026-12-12, 보안 긴급 판).

api.def 의 `%runscript` · `%startscript` 가 `--host 0.0.0.0` 이라 dev 8700 이 바깥에 열려 있었다 — 바깥 스캐너가 8700 에 바로 붙어
SPA fallback 구멍으로 파일을 받아 갔다(12-12 주 세션 잼). 이 박스에서 8700 을 부르는 것(nginx · MCP · 허브 게이트웨이 Caddy · HWAX
게이트웨이 · 포털 스크립트 · 감독자)은 모두 같은 호스트의 127.0.0.1 이다(12-12 잼 — 15 일 접근 로그의 바깥 상대는 스캐너뿐). 그래서 기본은
127.0.0.1 이고, 루프백이 아닌 터널이 붙어야 하는 노드만 그 노드의 .env 에 KOORM_API_BIND 를 넣는다.

기동 줄은 SIF 에 구워지고(`%startscript` 는 인자를 받지 않는다) 주소는 인스턴스 환경에서 읽는다 — start.sh · restart-api-only.sh(감독자가
API 를 되살리는 길)가 .env 의 값을 `--env` 로 넘긴다. 기동 줄을 진짜 bash 로 돌려(uvicorn 은 받은 인자를 찍는 가짜) --host 를 본다.
"""
import os
import re
import subprocess
from pathlib import Path

import pytest

PLATFORM = Path(__file__).resolve().parents[2]
API_DEF = PLATFORM / "infra" / "apptainer" / "api.def"
SCRIPTS = PLATFORM / "infra" / "scripts"


def _section(name: str) -> str:
    """api.def 의 `%<name>` 본문(다음 `%` 절 앞까지)."""
    m = re.search(rf"^%{name}\n(.*?)(?=^%\w|\Z)", API_DEF.read_text(encoding="utf-8"), re.S | re.M)
    assert m, name
    return m.group(1)


def _host_given(section: str, tmp_path: Path, extra: dict[str, str]) -> str:
    stub = tmp_path / "bin"
    stub.mkdir(exist_ok=True)
    (stub / "uvicorn").write_text('#!/bin/sh\nfor a in "$@"; do printf "%s\\n" "$a"; done\n', encoding="utf-8")
    (stub / "uvicorn").chmod(0o755)
    env = {k: v for k, v in os.environ.items() if not k.startswith("KOORM_")}
    env.update(PATH=f"{stub}:{env.get('PATH', '/usr/bin:/bin')}", **extra)
    r = subprocess.run(["bash", "-c", _section(section), section], env=env, capture_output=True, text=True, timeout=30)
    args = r.stdout.splitlines()
    assert "--host" in args, (r.stdout, r.stderr)
    return args[args.index("--host") + 1]


@pytest.mark.parametrize("section", ["runscript", "startscript"])
def test_default_bind_is_loopback(section, tmp_path):
    assert _host_given(section, tmp_path, {}) == "127.0.0.1"
    assert _host_given(section, tmp_path, {"KOORM_API_BIND": ""}) == "127.0.0.1"     # .env 에 빈 값으로 둔 것도 기본값


@pytest.mark.parametrize("section", ["runscript", "startscript"])
def test_bind_follows_env_when_given(section, tmp_path):
    assert _host_given(section, tmp_path, {"KOORM_API_BIND": "0.0.0.0"}) == "0.0.0.0"


@pytest.mark.parametrize("script", ["start.sh", "restart-api-only.sh"])
def test_scripts_pass_the_bind_to_the_api_instance(script):
    assert '--env "KOORM_API_BIND=${KOORM_API_BIND:-127.0.0.1}"' in (SCRIPTS / script).read_text(encoding="utf-8")
