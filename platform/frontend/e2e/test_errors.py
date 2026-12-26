# 오류 정직 — 칸 검사에 걸린 422 는 어느 칸이 왜 틀렸는지(errors[] 를 한글로) 보이고, 칸 하나가 못 불러오면 빈 결과가 아니라 실패 상자(메시지 · 다시 시도)를 그린다
import json
import re

from playwright.sync_api import expect

FAIL = {"success": False, "data": None, "message": "시험이 낸 실패 — 서버가 답하지 못했다", "errors": None}


def test_422_shows_field_details(open_as, stack):
    sid = stack.new_session("me", f"E2E 오류 {stack.tag}")
    page = open_as("me")
    page.goto(f"/sessions/{sid}?tab=revision")
    page.get_by_label("개발 단계").fill("dv1-너무-긴-단계")      # 서버 규칙: 8자 이하
    page.get_by_role("button", name="저장", exact=True).click()
    alert = page.get_by_role("alert").filter(has_text="요청 형식이 올바르지 않습니다")
    expect(alert).to_contain_text("dev_rev: 8자 이하여야 합니다")


def test_failed_panel_is_not_an_empty_state(open_as, stack):
    sid = stack.new_session("me", f"E2E 실패 칸 {stack.tag}")
    page = open_as("me")
    # 세션의 작업 이력만 500 으로 — 다른 칸은 그대로 그려져야 한다
    page.route(re.compile(rf"/api/v1/sessions/{sid}/jobs(\?.*)?$"),
               lambda route: route.fulfill(status=500, content_type="application/json", body=json.dumps(FAIL, ensure_ascii=False)))
    page.goto(f"/sessions/{sid}?tab=run")
    box = page.get_by_role("alert").filter(has_text="작업 이력을 불러오지 못했습니다")
    expect(box).to_contain_text("(500)")
    expect(box).to_contain_text("시험이 낸 실패")
    expect(page.get_by_text("아직 실행한 작업이 없습니다")).to_have_count(0)
    expect(page.get_by_label("오퍼레이션 고르기")).to_be_visible()     # 옆 칸은 그대로(실행 칸)

    # 다시 시도 — 이번엔 서버로 보내면 빈 결과(작업 없음)로 바뀐다
    page.unroute(re.compile(rf"/api/v1/sessions/{sid}/jobs(\?.*)?$"))
    box.get_by_role("button", name="다시 시도").click()
    expect(page.get_by_text("아직 실행한 작업이 없습니다")).to_be_visible()

    # 화면 전체 목록도 — 리포트 찾기가 실패하면 「볼 수 있는 리포트가 없습니다」 가 아니다
    page.route(re.compile(r"/api/v1/reports(\?.*)?$"),
               lambda route: route.fulfill(status=503, content_type="application/json", body=json.dumps(FAIL, ensure_ascii=False)))
    page.goto("/reports")
    expect(page.get_by_role("alert").filter(has_text="리포트를 찾지 못했습니다")).to_contain_text("(503)")
    expect(page.get_by_text("볼 수 있는 리포트가 없습니다")).to_have_count(0)
