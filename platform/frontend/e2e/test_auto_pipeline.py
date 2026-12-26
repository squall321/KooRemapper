# 업무 auto_pipeline — /auto 에서 프로파일 → 원천 세션 → 확인(빠진 것과 고칠 곳) → 판정 캠페인 · 제출(같은 열쇠는 한 번만) → 상태 → 결과 봉투의 캠페인 판정
"""stcx · 후처리 예약은 돌지 않는다 — U2 확인처럼 잡 상태를 backend_helper 가 바꿔 워커가 한 일을 흉내 낸다(tests/test_auto_drop.py 와 같은
길). 화면의 상태 부르기가 사슬을 민다(stcx → 후처리 예약 → 끝남)."""
import re

import pytest
from playwright.sync_api import expect

from conftest import DECK_A, UNIT_REPORT, expect_toast


@pytest.fixture()
def report_html():
    if not UNIT_REPORT.is_file():
        pytest.skip(f"낙하 리포트 표본이 없다({UNIT_REPORT}) — 결과 봉투를 채울 단위계 있는 리포트가 필요하다")
    return UNIT_REPORT


def _pick_session(page, name: str) -> None:
    page.get_by_label("세션 찾기").fill(name)
    picker = page.get_by_label("세션 고르기")
    expect(picker.locator("option", has_text=name)).to_have_count(1)
    picker.select_option(label=name)


def test_auto_pipeline(open_as, stack, report_html):
    tag = stack.tag
    project = f"E2E-AUTO-{tag}"
    missing = f"E2E 자동 과제 없음 {tag}"
    ready = f"E2E 자동 준비 {tag}"
    stack.new_session("me", missing, (DECK_A,))
    rid = stack.new_session("me", ready, (DECK_A,))
    stack.helper("set-subject", rid, project, "dv2")
    camp = f"E2E 판정 {tag}"
    cid = stack.rest("me", "POST", "/campaigns", json_body={"name": camp, "project": project, "dev_rev": "dv2"})["data"]["campaign_id"]
    stack.rest("me", "PUT", f"/campaigns/{cid}/criteria", json_body={"criteria": [
        {"group_key": "all", "metric_axis": "von_mises", "criterion_value": 900, "unit": "MPa", "source_platform": "e2e"}]})

    page = open_as("me")
    page.goto("/auto")
    expect(page.get_by_role("heading", name="자동 파이프라인")).to_be_visible()
    profiles = page.get_by_role("radiogroup", name="낙하 방향 수")
    expect(profiles.get_by_role("radio")).to_have_count(2)
    expect(profiles.get_by_role("radio").first).to_have_attribute("aria-checked", "true")

    # 확인 — 과제 · 단계가 빈 세션은 빠진 것 둘과 고칠 곳을 말하고 제출을 막는다
    _pick_session(page, missing)
    page.get_by_role("button", name="④ 확인").click()
    check = page.get_by_role("status").filter(has_text="빠진 것")
    expect(check).to_contain_text("빠진 것 2개")
    expect(check).to_contain_text("허브 과제")
    expect(check).to_contain_text("개발 단계")
    expect(check.get_by_role("link", name=re.compile("허브 과제 · 개발 단계」 에서 정하기")).first).to_be_visible()
    expect(page.get_by_role("button", name="⑤ 제출")).to_be_disabled()

    # 준비된 세션 + 판정 캠페인 → 낼 수 있다 → 제출 → 같은 열쇠로 다시 내도 실행은 하나
    _pick_session(page, ready)
    page.get_by_label(re.compile("③ 판정 캠페인")).select_option(cid)
    page.get_by_role("button", name="④ 확인").click()
    expect(page.get_by_role("status").filter(has_text="낼 수 있습니다")).to_be_visible()
    page.get_by_role("button", name="⑤ 제출").click()
    made = page.get_by_role("status").filter(has_text="새 실행을 만들었습니다")
    expect(made).to_be_visible()
    run_ref = made.get_by_role("button").inner_text().strip()
    assert re.fullmatch(r"[0-9A-Z]{26}", run_ref), run_ref
    stack.helper("auto", "stcx", run_ref, "4242")       # 워커가 stcx 에 낸 것처럼 — queued 로 두지 않는다
    page.get_by_role("button", name="⑤ 다시 내기").click()
    expect(page.get_by_role("status").filter(has_text="앞서 낸 실행을 돌려받았습니다")).to_contain_text(run_ref)
    expect(page.get_by_text("2번 냈고 실행은 하나입니다.")).to_be_visible()
    # 입력을 바꾸면 새 열쇠 — 판정 캠페인을 빼면 열쇠가 바뀌고 앞 제출 줄이 비워진다(같은 열쇠로 다른 입력이 앞 실행을 돌려받지 않게 · 검토 12-04)
    key_box = page.locator("xpath=//span[normalize-space()='제출 번호']/following-sibling::code[1]")
    key = key_box.get_attribute("title")
    page.get_by_label(re.compile("③ 판정 캠페인")).select_option("")
    expect(key_box).not_to_have_attribute("title", key)
    expect(page.get_by_role("button", name="⑤ 제출")).to_be_visible()
    expect(page.get_by_text("2번 냈고 실행은 하나입니다.")).to_have_count(0)

    # 상태 — 화면이 부를 때마다 사슬이 민다: stcx 해석 중 → 후처리 예약(리포트 반입을 기다린다) → 끝남
    expect(page.get_by_text("sphere 리포트 반입을 기다립니다(Slurm 4242)")).to_be_visible()
    stack.helper("auto", "pp", run_ref)
    stack.helper("auto", "done", run_ref, str(report_html))
    source = page.get_by_text(re.compile(rf"기준 출처 — DynaForge 캠페인 {re.escape(camp)}"))
    expect(source).to_be_visible()
    expect_toast(page, stack, "me", "자동 파이프라인 끝남")

    # 결과 봉투 — 그 실행 칸(머리 「실행 <run_ref>」 를 품은 가장 가까운 상자) 안에서: 끝남 · 캠페인 기준값으로 잰 판정 · 수치 표
    detail = source.locator(f"xpath=ancestor::div[.//*[starts-with(normalize-space(), '실행 {run_ref}')]][1]")
    expect(detail.get_by_text("끝남", exact=True)).to_be_visible()
    verdict = detail.get_by_text("판정", exact=True).locator("xpath=following-sibling::*[1]")
    expect(verdict).to_have_text("통과")                   # 최악 응력 315.4 MPa < 기준 900 MPa
    row = detail.get_by_role("row").filter(has_text=f"캠페인 {camp}")
    expect(row).to_have_count(1)
    expect(row).to_contain_text("900")
    expect(row).to_contain_text("통과")
    expect(detail.get_by_text(re.compile("잰 기준 1개를 모두 지켰습니다"))).to_be_visible()

    # 내 실행 목록 — 끝남
    runs = page.get_by_role("button").filter(has_text="전각도 낙하")
    expect(runs.filter(has_text="끝남").first).to_be_visible()
