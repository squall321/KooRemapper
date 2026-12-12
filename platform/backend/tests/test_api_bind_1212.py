# API 컨테이너의 uvicorn 은 127.0.0.1 에만 붙는다 — api.def 의 기동 줄 모두(사용자 결정 12-12 「긴급 판에 바인드도 넣음」)
"""왜 이 시험이 있나 (2026-12-12, 보안 긴급 판).

api.def 의 `%runscript` · `%startscript` 가 `--host 0.0.0.0` 이라 dev 8700 이 바깥에 열려 있었다 — 바깥 스캐너가 8700 에 바로 붙어
SPA fallback 구멍으로 파일을 받아 갔다(12-12 주 세션 잼). 이 박스에서 8700 을 부르는 것(nginx · MCP · 허브 게이트웨이 Caddy · HWAX
게이트웨이 · 포털 스크립트 · 감독자)은 모두 같은 호스트의 127.0.0.1 이다(12-12 잼 — 15 일 접근 로그의 바깥 상대는 스캐너뿐). 기동 줄은
SIF 에 구워지므로(`%startscript` 는 인자를 받지 않는다) 바꾸면 api.sif 를 다시 굽는다.
"""
import re
from pathlib import Path

API_DEF = Path(__file__).resolve().parents[2] / "infra" / "apptainer" / "api.def"


def _uvicorn_lines() -> list[str]:
    return [ln.strip() for ln in API_DEF.read_text(encoding="utf-8").splitlines()
            if re.match(r"\s*exec uvicorn\b", ln)]


def test_every_uvicorn_line_binds_loopback_only():
    lines = _uvicorn_lines()
    assert len(lines) == 2, lines                     # %runscript · %startscript
    for ln in lines:
        assert re.search(r"--host 127\.0\.0\.1(\s|$)", ln), ln
        assert "0.0.0.0" not in ln, ln
