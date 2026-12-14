# 리포트 화면에서 캐시에 든 같은 세션의 다른 리포트로 옮기면 본문을 새로 붙여, 앞 리포트의 원본 틀이 남지 않는다(콘솔 검토 11차 D4 · 사용자 결정 12-14)
"""왜 이 시험이 있나 (2026-12-14, 콘솔 검토 11차 D4 · 사용자 결정 「ReportPage 에서 리포트마다 본문 부품을 새로 붙이게(`key={r.id}`) 하고, 재현
탐침을 e2e 로 옮긴다.」).

리포트 화면(/reports/:id)은 리포트가 바뀌어도 본문(ReportBody)을 그대로 두어, 같은 세션의 다른 리포트로 화면 안에서 옮기면(앞뒤 이동 — 리포트가
캐시에 있어 불러오는 갈래를 지나지 않는다) 원본 리포트 주소 상태와 틀이 앞 리포트 것으로 남았다 — B 화면 아래에 A 의 원본이 보였다(검토 탐침
test_rv11_report_switch · 크로미움). 이제 리포트마다 본문을 새로 붙이므로 옮긴 화면에는 틀이 없고, 다시 누르면 그 리포트의 원본이 그려진다.
"""
import pytest
from playwright.sync_api import expect

from conftest import SPHERE_REPORTS

TEXT = {0: "Test_001_Full26_1Step", 1: "Test_HotspotKeys_v118"}       # 표본마다 원본에 든 글


def test_report_page_remounts_the_body_for_each_report(open_as, stack):
    if not all(p.is_file() for p in SPHERE_REPORTS):
        pytest.skip(f"낙하 리포트 표본이 없다 — {[str(p) for p in SPHERE_REPORTS]}")
    sid = stack.new_session("me", f"E2E 리포트 옮김 {stack.tag}")
    ids = [stack.rest("me", "POST", f"/sessions/{sid}/reports", files={"file": (f"e2e_switch_{i}.html", p.read_bytes())})["data"]["id"]
           for i, p in enumerate(SPHERE_REPORTS)]
    a, b = ids[1], ids[0]                                              # A — hotspot 표본 · B — Test_001 표본
    try:
        page = open_as("me")
        page.goto(f"/reports/{b}")                                     # B 를 먼저 열어 캐시에 담는다
        expect(page.get_by_role("button", name="원본 리포트 보기")).to_be_visible()
        # 화면 안 이동(새로 불러오기 없이) — 라우터의 history 로 A 로 가서 A 의 원본을 연다
        page.evaluate(f"() => {{ history.pushState({{}}, '', '/reports/{a}'); dispatchEvent(new PopStateEvent('popstate')) }}")
        expect(page).to_have_url(f"{stack.base_url}/reports/{a}")
        page.get_by_role("button", name="원본 리포트 보기").click()
        frame = page.frame_locator("iframe[title=report]")
        expect(frame.get_by_text(TEXT[1]).first).to_be_visible()
        page.wait_for_timeout(1500)                                    # 붙인 직후 1 초 거두기가 지났다
        # 앞 리포트(B)로 — 캐시에 있어 불러오는 갈래를 지나지 않는다. 본문을 새로 붙이므로 A 의 틀이 남지 않는다
        page.go_back()
        expect(page).to_have_url(f"{stack.base_url}/reports/{b}")
        expect(page.get_by_role("button", name="원본 리포트 보기")).to_be_visible()
        page.wait_for_timeout(1000)
        expect(page.locator("iframe[title=report]")).to_have_count(0)
        # 다시 누르면 B 의 원본이 그려진다
        page.get_by_role("button", name="원본 리포트 보기").click()
        expect(frame.get_by_text(TEXT[0]).first).to_be_visible()
    finally:
        stack.rest("me", "DELETE", f"/sessions/{sid}")
