# 캠페인 작업대 e2e 자리 — U3(캠페인 작업대)가 들어오면 채운다. 지금 /campaigns 는 「준비 중」 이라 잴 화면이 없다
import pytest

pytestmark = pytest.mark.skip(reason="U3 캠페인 작업대 전 — /campaigns 가 「준비 중」 자리다. U3 가 화면을 지으면 만들기 · 매니페스트 반입 · 각도 표 · "
                                     "여유 · 구면 지도 · 비교를 여기서 잰다(계획 console-ux-1203 U3 · U6)")


def test_campaign_workbench():
    """U3 — 목록 · 하나 · 반입 상태 · 건강 · 각도 표/통계/봉우리 · 여유 · 구면/자리 지도 · 비교, 다음 쓰기(만들기 · 고치기 · 지우기 · 매니페스트 · 설정)."""
