# 업무 코퍼스 통계(U5) — 덱 하나 올리고 info 를 한 번 돌린 뒤(심기는 REST) 「도구」 메뉴의 「코퍼스 통계」 → 규모 · 물성 카드 · 요소 정식 · 접촉 · 오퍼레이션 · 리포트 카드가 그 덱 · 작업을 센다 · 목록 상한은 주소에
import re
import time

from playwright.sync_api import expect

from conftest import DECK_A


def test_corpus_dashboard(open_as, stack):
    # 심기는 관리자 꼬리표 사용자로 — 「나」 의 작업이면 그 끝남 알림이 뒤 시험(test_deck_ops)의 「나」 화면에 함께 떠 토스트가 둘이 된다(--release 일회 DB 에서 잡힘)
    sid = stack.new_session("admin", f"E2E 코퍼스 {stack.tag}", decks=(DECK_A,))
    job = stack.rest("admin", "POST", f"/sessions/{sid}/jobs", json_body={"operation": "info", "args": {"mesh_file": DECK_A.name}})["data"]
    for _ in range(240):                                   # 작은 워커가 info 를 돌린다(몇 초)
        if stack.rest("admin", "GET", f"/jobs/{job['id']}")["data"]["status"] in ("succeeded", "failed"):
            break
        time.sleep(0.5)
    assert stack.rest("admin", "GET", f"/jobs/{job['id']}")["data"]["status"] == "succeeded"

    page = open_as("peer")                                 # 남의 덱 · 작업도 센다(전사 · 개인 식별 없음)
    page.goto("/")
    page.get_by_role("navigation").get_by_role("button", name="도구").click()
    page.get_by_role("link", name="코퍼스 통계").click()
    expect(page).to_have_url(re.compile(r"/corpus$"))
    expect(page.get_by_role("heading", name="코퍼스 통계", level=1)).to_be_visible()

    size = page.get_by_role("heading", name="모델 규모").locator("xpath=ancestor::div[contains(@class,'rounded-xl')][1]")
    expect(size.get_by_role("table")).to_contain_text("절점")
    mats = page.get_by_role("heading", name="물성 카드").locator("xpath=ancestor::div[contains(@class,'rounded-xl')][1]")
    expect(mats.get_by_role("cell", name="*MAT_ELASTIC", exact=True)).to_be_visible()     # 덱 A 의 물성 카드
    cards = page.get_by_role("heading", name="요소 정식 · 접촉 카드").locator("xpath=ancestor::div[contains(@class,'rounded-xl')][1]")
    expect(cards.get_by_role("cell", name="*SECTION_SOLID", exact=True)).to_be_visible()
    ops = page.get_by_role("heading", name="오퍼레이션 실행").locator("xpath=ancestor::div[contains(@class,'rounded-xl')][1]")
    expect(ops.get_by_role("row").filter(has=page.get_by_text("info", exact=True))).to_be_visible()    # 오퍼레이션 이름 칸
    expect(page.get_by_role("heading", name="리포트 분포")).to_be_visible()

    # 목록 상한은 주소에 남는다
    mats.get_by_label("목록").select_option(label="상위 100")
    expect(page).to_have_url(re.compile(r"[?&]materials=100"))
    page.reload()
    expect(mats.get_by_label("목록")).to_have_value("100")
