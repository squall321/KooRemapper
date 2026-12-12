# postgres 가 붙는 주소 — 환경 값 POSTGRES_LISTEN_ADDRESSES, 비우면 127.0.0.1(사용자 결정 12-12 「127.0.0.1 에만 — 환경 값으로」)
"""왜 이 시험이 있나 (2026-12-12, 보안 긴급 판 후속).

postgres.def 의 기동 줄이 붙는 주소를 받지 않아 이미지 기본(listen_addresses='*')으로 0.0.0.0:5436 · [::]:5436 에 열려 있었다 — 인터넷
스캐너가 11-29 부터 프로토콜 탐침을 했다(12-12 postgres 로그). 역할은 슈퍼유저 하나이고 바깥 접속은 비밀번호만 지켰다. API · 감독자 ·
백업 · start.sh 의 점검은 모두 127.0.0.1 · 유닉스 소켓으로 붙는다.

기동 줄은 SIF 에 구워지고 주소는 인스턴스 환경에서 읽는다 — start.sh 의 postgres 기동 셋(처음 · 포트 막힘 재기동 · mmap 재기동)이 .env 값을
넘긴다(감독자는 start.sh 로 되살린다). 기동 줄을 진짜 bash 로 돌려(docker-entrypoint.sh 는 받은 인자를 찍는 가짜) 주소를 본다.
"""
import os
import re
import subprocess
from pathlib import Path

PLATFORM = Path(__file__).resolve().parents[2]
PG_DEF = PLATFORM / "infra" / "apptainer" / "postgres.def"
START = PLATFORM / "infra" / "scripts" / "start.sh"
ENV_LINE = '--env "POSTGRES_LISTEN_ADDRESSES=${POSTGRES_LISTEN_ADDRESSES:-127.0.0.1}"'


def _startscript() -> str:
    m = re.search(r"^%startscript\n(.*?)(?=^%\w|\Z)", PG_DEF.read_text(encoding="utf-8"), re.S | re.M)
    assert m
    return m.group(1)


def _listen_given(tmp_path: Path, extra: dict[str, str]) -> str:
    stub = tmp_path / "bin"
    stub.mkdir(exist_ok=True)
    (stub / "docker-entrypoint.sh").write_text('#!/bin/sh\nfor a in "$@"; do printf "%s\\n" "$a"; done\n', encoding="utf-8")
    (stub / "docker-entrypoint.sh").chmod(0o755)
    env = {k: v for k, v in os.environ.items() if not k.startswith("POSTGRES_")}
    env.update(PATH=f"{stub}:{env.get('PATH', '/usr/bin:/bin')}", **extra)
    r = subprocess.run(["bash", "-c", _startscript(), "startscript"], env=env, capture_output=True, text=True, timeout=30)
    args = r.stdout.splitlines()
    assert args[:1] == ["postgres"], (r.stdout, r.stderr)
    opts = [args[i + 1] for i, a in enumerate(args[:-1]) if a == "-c"]
    got = [o.split("=", 1)[1] for o in opts if o.startswith("listen_addresses=")]
    assert len(got) == 1, opts
    return got[0]


def test_default_listen_is_loopback(tmp_path):
    assert _listen_given(tmp_path, {}) == "127.0.0.1"
    assert _listen_given(tmp_path, {"POSTGRES_LISTEN_ADDRESSES": ""}) == "127.0.0.1"   # .env 에 빈 값으로 둔 것도 기본값


def test_listen_follows_env_when_given(tmp_path):
    assert _listen_given(tmp_path, {"POSTGRES_LISTEN_ADDRESSES": "127.0.0.1,10.0.0.5"}) == "127.0.0.1,10.0.0.5"


def test_every_postgres_start_passes_the_listen_address():
    lines = START.read_text(encoding="utf-8").splitlines()
    blocks = []
    for i, line in enumerate(lines):
        if re.match(r'\s*start_instance "\$INST_POSTGRES"', line):
            j, block = i, [line]
            while lines[j].rstrip().endswith("\\"):
                j += 1
                block.append(lines[j])
            blocks.append("\n".join(block))
    assert len(blocks) == 3, len(blocks)   # 처음 · 포트 막힘 재기동 · mmap 재기동
    for b in blocks:
        assert ENV_LINE in b, b
