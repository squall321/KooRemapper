# 업무 개정 따라가기 — 덱 올리기 → 「개정 따라가기」 에 이월 묶음 고르기 → 파생 짓기 → 새 세션의 계보 · 적용 요약 · 계보의 머리 → 앞 세션의 파생 목록
import re
from pathlib import Path

from playwright.sync_api import expect

from conftest import open_tab, session_id_from

EX = Path(__file__).resolve().parents[3] / "examples" / "apply_carryover_plan"
BUNDLE = [EX / n for n in ("plan.json", "field_2.bin", "fragment_4.k", "fragment_5.k", "fragment_6.k")]


def test_revision_follow(open_as, stack):
    page = open_as("me")
    name = f"E2E 개정 따라가기 {stack.tag}"
    page.goto("/sessions")
    page.get_by_role("button", name="새 세션").click()
    page.get_by_label("세션 이름").fill(name)
    page.get_by_role("button", name="만들기").click()
    expect(page.get_by_role("heading", name=name)).to_be_visible()
    prior = session_id_from(page)
    with page.expect_file_chooser() as fc:
        page.get_by_role("button", name="업로드", exact=True).click()
    fc.value.set_files(str(EX / "deck.k"))
    open_tab(page, "파일")
    expect(page.get_by_text("파일 (1)")).to_be_visible()
    open_tab(page, "과제 · 개정")
    expect(page.get_by_text("다른 세션에서 이어진 세션이 아닙니다.")).to_be_visible()

    # 이월 묶음 — 계획 하나 + 동반 넷. 기본 정책(거절)은 칸을 보내지 않는다
    with page.expect_file_chooser() as fc:
        page.get_by_role("button", name="이월 묶음 파일 고르기").click()
    fc.value.set_files([str(p) for p in BUNDLE])
    expect(page.get_by_text("5개 — 계획 plan.json · 동반 4개")).to_be_visible()
    page.get_by_role("button", name="파생 짓기").click()
    expect(page).not_to_have_url(re.compile(rf"/sessions/{prior}\b"))
    expect(page).to_have_url(re.compile(r"/sessions/[0-9A-Za-z]+\?tab=revision$"))     # 짓는 걸음 · 적용 요약이 보이는 자리로
    derived = session_id_from(page)

    # 새 세션 — 앞 세션 · 적용 잡(작은 워커가 실제 바이너리로 돈다) · 요약 · 머리
    before = page.get_by_role("tabpanel", name="과제 · 개정").get_by_role("link", name=name, exact=True)      # 앞 세션은 번호가 아니라 이름으로 잇는다
    expect(before).to_be_visible()
    expect(page.get_by_text("파생 끝")).to_be_visible(timeout=90_000)
    expect(page.get_by_text("보고 통과 · 덱 씀")).to_be_visible()
    expect(page.get_by_text("이 세션이 계보의 머리입니다 — 다음 판의 원천입니다.")).to_be_visible()
    expect(page.get_by_text(re.compile(r"계획 줄 — keep 2 · morph 1 · transform 1 · remesh 3 · delete 1 · add 1"))).to_be_visible()
    lin = stack.rest("me", "GET", f"/sessions/{derived}/lineage")["data"]
    assert lin["derived_from"]["session_id"] == prior and lin["job"]["state"] == "done" and lin["summary"]["ok"] is True

    # 앞 세션 — 파생 목록에 새 세션이 계보의 머리로
    before.click()
    expect(page).to_have_url(re.compile(rf"/sessions/{prior}$"))
    open_tab(page, "과제 · 개정")
    row = page.get_by_role("tabpanel", name="과제 · 개정").get_by_role("listitem").filter(has=page.get_by_role("link", name=re.compile(re.escape(name))))
    expect(row).to_contain_text("계보의 머리")
    expect(row).to_contain_text("파생 끝")
