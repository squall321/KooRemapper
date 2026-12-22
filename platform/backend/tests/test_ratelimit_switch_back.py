# 시험이 끈 율 한도 스위치가 뒤 시험으로 새지 않는지 본다(conftest 의 되돌림)
"""율 한도 스위치(`settings.ratelimit_enabled`)는 프로세스에 하나다. 시험 파일 일곱(cad_bundle · recipe_db · render_import · include_integrity ·
diagnostics_bundle · postprocess_return · gmsh_probe)이 끄기만 하고 되돌리지 않아, 뒤에 도는 시험이 꺼진 채로 돌았다(2026-12-22).
한도가 걸려야 할 시험이 초록으로 지나가고, 시험을 도는 차례에 따라 답이 달라졌다."""
import pytest

from app.config import settings

_AT_IMPORT = settings.ratelimit_enabled   # 모으기 단계 — 아직 어느 시험도 돌지 않았다


@pytest.mark.parametrize("turn", [1, 2])
def test_a_switched_limiter_does_not_leak(turn):
    assert settings.ratelimit_enabled == _AT_IMPORT
    settings.ratelimit_enabled = not _AT_IMPORT   # 되돌리지 않고 끝낸다
