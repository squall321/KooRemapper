# 세션 화면의 리포트 본문이 질의 실패로 오류 상자가 됐다가 「다시 시도」 로 돌아와도 원본 틀이 거둔 주소로 빈 채 다시 붙지 않고(받기가 오류 상자 뒤에서 끝나는 경합 갈래도), 「원본 리포트 보기」 를 다시 누르면 새로 열린다(콘솔 검토 10차 D3 · 11차 D2 · 사용자 결정 12-13 Q-c)
"""왜 이 시험이 있나 (2026-12-13, 콘솔 검토 10차 D3 · 사용자 결정 「틀이 떨어지는 갈래에서 리포트 주소를 비워, 다시 누르면 새로 열리게 한다.」).

원본 리포트 틀의 blob 주소는 붙인 직후 1 초에 거둔다(12-12 긴급 판). 세션 화면의 리포트 본문(ReportBody)은 리포트 질의가 실패하면 본문을
오류 상자로 바꿔 틀이 빠지는데, 주소 상태는 남아 「다시 시도」 로 본문이 돌아오면 거둔 주소로 틀이 다시 붙어 빈 틀(chrome-error)이었다(검토 탐침
test_probe_remount — REMOUNT_VIEW=session). 이제 틀이 떨어지는 갈래에서 주소를 비우므로, 돌아온 본문에는 틀이 없고 다시 누르면 새 주소로 연다.
질의 실패는 메타 편집기의 저장(성공하면 리포트 질의를 다시 읽는다) 뒤 그 GET 을 503 으로 바꿔 낸다.
"""
import re

import pytest
from playwright.sync_api import expect

from conftest import SPHERE_REPORTS, open_tab


def test_report_frame_is_not_reattached_with_a_revoked_url_after_an_error(open_as, stack):
    base = SPHERE_REPORTS[1]
    if not base.is_file():
        pytest.skip(f"낙하 리포트 표본이 없다 — {base}")
    sid = stack.new_session("me", f"E2E 다시 붙임 {stack.tag}")
    rep = stack.rest("me", "POST", f"/sessions/{sid}/reports", files={"file": ("e2e_remount_report.html", base.read_bytes())})["data"]
    rid = rep["id"]
    shown = rep.get("label") or rep.get("project_name") or rid
    try:
        page = open_as("me")
        page.goto(f"/sessions/{sid}?tab=reports")                                   # 세션 화면의 리포트 줄 펼침(ReportsPanel → ReportBody)
        page.locator("li").filter(has_text=shown).locator("button").first.click()
        page.get_by_role("button", name="원본 리포트 보기").click()
        frame = page.frame_locator("iframe[title=report]")
        expect(frame.get_by_text("Test_HotspotKeys_v118").first).to_be_visible()
        first = page.locator("iframe[title=report]").get_attribute("src")
        page.wait_for_timeout(2500)                                     # 붙인 직후 1 초 거두기가 지났다

        # 리포트 질의를 실패시킨다 — 저장이 그 질의를 다시 읽게 하고 그 GET 만 503
        query = re.compile(rf".*/api/v1/reports/{re.escape(rid)}(\?.*)?$")

        def fail(route):
            if route.request.method == "GET":
                route.fulfill(status=503, content_type="application/json",
                              body='{"success":false,"data":null,"message":"e2e — 잠깐 실패","errors":null}')
            else:
                route.continue_()
        page.route(query, fail)
        open_tab(page, "자료 · 설정")
        page.get_by_role("button", name="과제/조건 설정").click()
        page.locator("button").filter(has_text=re.compile(r"^저장$")).first.click()
        expect(page.get_by_text("리포트를 불러오지 못했습니다")).to_be_visible(timeout=20_000)
        expect(page.locator("iframe[title=report]")).to_have_count(0)    # 오류 상자 — 틀이 빠졌다
        page.unroute(query)

        # 다시 시도 — 본문은 돌아오고 거둔 주소로 틀이 다시 붙지 않는다(빈 틀 없음)
        page.get_by_role("button", name="다시 시도").first.click()
        expect(page.get_by_role("button", name="원본 리포트 보기")).to_be_visible()
        page.wait_for_timeout(1500)
        expect(page.locator("iframe[title=report]")).to_have_count(0)
        # 다시 누르면 새 주소로 새로 열린다
        page.get_by_role("button", name="원본 리포트 보기").click()
        expect(frame.get_by_text("Test_HotspotKeys_v118").first).to_be_visible()
        again = page.locator("iframe[title=report]").get_attribute("src")
        assert again and again.startswith("blob:") and again != first, (first, again)
    finally:
        stack.rest("me", "DELETE", f"/sessions/{sid}")


def test_report_frame_is_not_reattached_when_the_download_finishes_behind_the_error_box(open_as, stack):
    """콘솔 검토 11차 D2 — 「원본 리포트 보기」 의 받기가 도는 동안 리포트 질의가 실패해 오류 상자가 되고, 그 뒤에 받기가 끝나 주소가 다시 서면
    (1 초 뒤 거둠) 「다시 시도」 에 거둔 주소로 빈 틀이 붙었다(검토 탐침 test_rv11_qc_race — 크로미움 · 파이어폭스). 이제 그 주소도 비운다."""
    base = SPHERE_REPORTS[1]
    if not base.is_file():
        pytest.skip(f"낙하 리포트 표본이 없다 — {base}")
    sid = stack.new_session("me", f"E2E 받기 경합 {stack.tag}")
    rep = stack.rest("me", "POST", f"/sessions/{sid}/reports", files={"file": ("e2e_race_report.html", base.read_bytes())})["data"]
    rid = rep["id"]
    shown = rep.get("label") or rep.get("project_name") or rid
    try:
        page = open_as("me")
        page.goto(f"/sessions/{sid}?tab=reports")
        page.locator("li").filter(has_text=shown).locator("button").first.click()
        held = []
        dl = re.compile(r".*/api/v1/sessions/[^/]+/files/\d+/download(\?.*)?$")
        page.route(dl, lambda route: held.append(route))                    # 원본 받기를 붙잡아 둔다(아직 안 끝남)
        page.get_by_role("button", name="원본 리포트 보기").click()
        page.wait_for_timeout(500)
        assert held, "받기 요청을 못 붙잡았다"
        query = re.compile(rf".*/api/v1/reports/{re.escape(rid)}(\?.*)?$")

        def fail(route):
            if route.request.method == "GET":
                route.fulfill(status=503, content_type="application/json",
                              body='{"success":false,"data":null,"message":"e2e — 잠깐 실패","errors":null}')
            else:
                route.continue_()
        page.route(query, fail)
        open_tab(page, "자료 · 설정")
        page.get_by_role("button", name="과제/조건 설정").click()
        page.locator("button").filter(has_text=re.compile(r"^저장$")).first.click()
        expect(page.get_by_text("리포트를 불러오지 못했습니다")).to_be_visible(timeout=20_000)
        page.unroute(dl)
        held[0].continue_()                                                  # 오류 상자 뒤에서 받기가 끝난다
        page.wait_for_timeout(2500)                                          # 주소가 섰다면 1 초 거두기도 지났다
        page.unroute(query)

        # 다시 시도 — 본문은 돌아오고 틀은 붙지 않는다(빈 틀 없음) · 다시 누르면 새로 열린다
        page.get_by_role("button", name="다시 시도").first.click()
        expect(page.get_by_role("button", name="원본 리포트 보기")).to_be_visible()
        page.wait_for_timeout(1500)
        expect(page.locator("iframe[title=report]")).to_have_count(0)
        page.get_by_role("button", name="원본 리포트 보기").click()
        expect(page.frame_locator("iframe[title=report]").get_by_text("Test_HotspotKeys_v118").first).to_be_visible()
    finally:
        stack.rest("me", "DELETE", f"/sessions/{sid}")
