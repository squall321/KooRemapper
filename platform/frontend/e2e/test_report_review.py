# 업무 report_review — 세션의 「K 한 번에」 로 낙하 리포트 둘을 반입(과제 꼬리표) → 리포트 찾기에서 과제 · 종류로 걸러 찾고 → 리포트 화면의 분석 탭(주소 ?tab=) → 둘을 나란히 비교
import re

import pytest
from playwright.sync_api import expect

from conftest import SPHERE_REPORTS, open_tab


@pytest.fixture()
def samples():
    have = [p for p in SPHERE_REPORTS if p.is_file()]
    if len(have) < 2:
        pytest.skip(f"낙하 리포트 표본이 없다 — {[str(p) for p in SPHERE_REPORTS]}")
    return have


def test_report_review(open_as, stack, samples):
    project = f"E2E-{stack.tag}"
    sid = stack.new_session("me", f"E2E 리포트 {stack.tag}")
    page = open_as("me")
    page.goto(f"/sessions/{sid}?tab=reports")

    # 반입 — 리포트 HTML 과 과제명(꼬리표)만, 둘
    for n, path in enumerate(samples, start=1):
        page.get_by_role("button", name="+ K 한 번에").click()
        page.get_by_role("group", name="리포트 한 번에 반입").get_by_label("리포트", exact=True).set_input_files(str(path))
        page.get_by_label("과제명", exact=True).fill(project)
        page.get_by_role("button", name="반입", exact=True).click()
        expect(page.get_by_text(f"낙하/충격 리포트 ({n})")).to_be_visible(timeout=180_000)

    # 리포트 찾기 — 과제 · 종류 거르기(주소에 남는다)
    page.get_by_role("link", name="리포트", exact=True).first.click()
    expect(page.get_by_role("heading", name="리포트 찾기")).to_be_visible()
    page.get_by_label("과제", exact=True).select_option(project)
    expect(page).to_have_url(re.compile(rf"project={project}"))
    page.get_by_label("종류", exact=True).select_option("sphere")
    rows = page.get_by_role("row").filter(has=page.get_by_role("checkbox", name=re.compile("비교에 고르기")))
    expect(rows).to_have_count(2)
    titles = [rows.nth(i).get_by_role("link").first.inner_text() for i in range(2)]

    # 리포트 화면 — 분석 탭이 주소에 산다(새로 고쳐도 그 탭)
    rows.nth(0).get_by_role("link").first.click()
    expect(page).to_have_url(re.compile(r"/reports/[0-9A-Za-z]+$"))
    rid = page.url.rsplit("/", 1)[1]
    # 결론부터 — 개요에 가장 나쁜 파트가 문장으로, 전각도 낙하면 방향 지도가 그려진다
    expect(page.get_by_role("tablist", name="리포트 보기").get_by_role("tab", name="개요")).to_have_attribute("aria-selected", "true")
    expect(page.get_by_role("region", name="리포트 결론")).to_contain_text(re.compile(r"MPa"))
    open_tab(page, "분석")
    expect(page).to_have_url(re.compile(rf"/reports/{rid}\?view=analysis$"))
    tabs = page.get_by_role("tablist", name="결과 분석")
    expect(tabs.get_by_role("tab", name="파트 위험도")).to_have_attribute("aria-selected", "true")
    for name, key in (("방향 산포", "scatter"), ("각도군 통계", "anglestats")):
        tabs.get_by_role("tab", name=name).click()
        expect(page).to_have_url(re.compile(rf"/reports/{rid}\?(view=analysis&)?tab={key}$"))
        panel = page.get_by_role("tabpanel", name=name, exact=True)
        expect(panel).not_to_be_empty()
        expect(panel.get_by_role("alert")).to_have_count(0)
    page.goto(f"/reports/{rid}?tab=hotspots")
    expect(page.get_by_role("tablist", name="결과 분석").get_by_role("tab", name="핫스팟 군집")).to_have_attribute("aria-selected", "true")
    expect(page.get_by_role("tabpanel", name="핫스팟 군집", exact=True).get_by_role("alert")).to_have_count(0)

    # 나란히 비교 — 찾기 화면에서 둘을 고른다
    page.goto(f"/reports?project={project}")
    page.get_by_role("checkbox", name="이 쪽 모두 고르기").check()
    expect(page.get_by_role("status").filter(has_text="고른 리포트 2개")).to_be_visible()
    page.get_by_role("button", name="나란히 비교").click()
    expect(page).to_have_url(re.compile(r"/reports/compare\?ids="))
    expect(page.get_by_role("heading", name="리포트 비교")).to_be_visible()
    for t in titles:
        expect(page.get_by_role("main").get_by_text(t, exact=True).first).to_be_visible()
    expect(page.get_by_text("비교할 리포트가 둘 이상이어야 합니다")).to_have_count(0)
