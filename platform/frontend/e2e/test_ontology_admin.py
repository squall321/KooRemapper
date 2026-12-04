# 업무 온톨로지 관리(U5) — 과제 · 개정을 켠 둘째 임시 API 에서: 과거 리포트의 과제 잇기 계획(누구나 · 읽을 수 있는 리포트만) → 시스템 관리자가 별칭 붙이기 → 별칭 목록 · 떼기, 허브 받기 상태는 누구나 보되 단추는 관리자만
import re

from playwright.sync_api import expect

from conftest import SPHERE_REPORTS


def test_task_links_and_aliases(open_as, stack):
    base = stack.extra_api("onto", {"KOORM_ONTOLOGY": "1"})      # 과제 · 개정 기능을 켠 같은 DB 의 임시 API
    free = f"E2E-ALIAS-{stack.tag}"
    task = f"E2E-TASK-{stack.tag}"
    sid = stack.new_session("me", f"E2E 과제 잇기 {stack.tag}")
    rid = stack.rest("me", "POST", f"/sessions/{sid}/reports",
                     files={"file": (SPHERE_REPORTS[0].name, SPHERE_REPORTS[0].read_bytes())})["data"]["id"]
    stack.rest("me", "PATCH", f"/reports/{rid}", json_body={"project": free})

    # 일반 사용자 — 내 리포트만 든 계획(그렇다고 말한다) · 별칭 단추는 없다
    me = open_as("me", base)
    me.goto("/ontology")
    me.get_by_role("tab", name="과제 잇기").click()
    expect(me).to_have_url(re.compile(r"/ontology\?tab=links$"))
    expect(me.get_by_text("읽을 수 있는 리포트(내 것 · 같은 그룹 · 낸 자동 실행)만 센 계획입니다")).to_be_visible()
    me.get_by_label("자유 문자열 찾기").fill(free)
    row = me.get_by_role("listitem").filter(has_text=free)
    expect(row).to_have_count(1)
    expect(row.get_by_text("못 붙임")).to_be_visible()
    expect(row.get_by_role("button", name="별칭 붙이기")).to_have_count(0)
    expect(me.get_by_role("button", name="붙는 것 적용")).to_have_count(0)        # 적용은 시스템 관리자만(사용자 결정 12-04)
    expect(me.get_by_text("별칭 붙이기 · 떼기는 시스템 관리자가 합니다")).to_be_visible()
    row.get_by_role("button", name=free).click()                  # 펼치면 리포트로 간다
    row.get_by_role("link", name=rid).click()
    expect(me).to_have_url(re.compile(rf"/reports/{rid}$"))
    me.goto("/system")                                             # 받기 상태는 누구나 — 단추는 없다
    expect(me.get_by_role("heading", name="허브 받기 상태")).to_be_visible()
    expect(me.get_by_role("button", name="지금 받기")).to_have_count(0)

    # 시스템 관리자 — 계획 줄에서 별칭 붙이기 → 별칭 목록 → 떼기
    admin = open_as("admin", base)
    admin.goto(f"/ontology?tab=links&q={free}")
    expect(admin.get_by_text("모든 리포트를 센 계획입니다(시스템 관리자).")).to_be_visible()
    # 붙는 것 적용 — 시스템 관리자의 화면 단추(MCP 도구 없는 REST · 계획 2절의 예외로 사용자가 골랐다) · 확인 창 · 결과 수
    admin.get_by_role("button", name="붙는 것 적용").click()
    admin.get_by_role("dialog").get_by_role("button", name="적용").click()
    expect(admin.get_by_role("status").filter(has_text="적용했습니다 — 자유 문자열")).to_be_visible()
    arow = admin.get_by_role("listitem").filter(has_text=free)
    arow.get_by_role("button", name="별칭 붙이기").click()
    form = admin.get_by_role("group", name=f"「{free}」 별칭 붙이기")
    form.get_by_label("가리킬 과제(과제명 key)").fill(task)
    form.get_by_label("근거 메모(선택)").fill("e2e 시험 별칭")
    form.get_by_role("button", name="붙이기", exact=True).click()
    expect(form.get_by_role("status")).to_contain_text(f"「{free}」 → {task} 별칭을 붙였습니다")
    # 그 과제가 거울에 없어 별칭으로는 잇지 않는다 — 계획이 그렇게 말한다
    expect(admin.get_by_role("listitem").filter(has_text=free).get_by_text(f"과제 「{task}」 가 거울에 없어")).to_be_visible()
    aliases = admin.get_by_role("heading", name=re.compile("^별칭\\(시스템 관리자\\)")).locator("xpath=ancestor::div[contains(@class,'rounded-lg')][1]")
    aliases.get_by_label("별칭 찾기").fill(free)
    expect(aliases.get_by_role("row").filter(has_text=task)).to_have_count(1)
    aliases.get_by_role("button", name=f"별칭 {free} 떼기").click()
    admin.get_by_role("dialog").get_by_role("button", name="떼기").click()
    expect(aliases.get_by_role("status")).to_contain_text(f"「{free}」 별칭을 뗐습니다")
    expect(aliases.get_by_text("걸리는 별칭이 없습니다")).to_be_visible()
    admin.goto("/system")
    expect(admin.get_by_role("heading", name="허브 받기(관리자)")).to_be_visible()
    expect(admin.get_by_role("button", name="지금 받기")).to_be_visible()
