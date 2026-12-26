# 업무 section_compare — 세션 A 의 덱을 3D 뷰어로 열고, 다른 세션 B 의 덱을 두 번째 덱으로 골라 같은 평면 단면을 겹쳐 본다(훑어보기 · 엔진의 정확한 단면 그림)
import re

from playwright.sync_api import expect

from conftest import DECK_A, DECK_B, blob_img_revoked, svg_download_button


def test_section_compare_across_sessions(open_as, stack):
    a = stack.new_session("me", f"E2E 단면 A {stack.tag}", (DECK_A,))
    b_name = f"E2E 단면 B {stack.tag}"
    stack.new_session("me", b_name, (DECK_B,))
    page = open_as("me")
    page.goto(f"/sessions/{a}?tab=files")
    page.get_by_role("link", name="e2e_deck_a.k 3D 로 보기").click()
    expect(page.get_by_role("heading", name="e2e_deck_a.k — 3D")).to_be_visible()

    # 두 번째 덱 — 다른 세션을 찾아 고르고 그 세션의 덱을 고른다
    page.get_by_label("세션 찾기").fill(b_name)
    picker = page.get_by_label("세션 고르기")
    expect(picker.locator("option", has_text=b_name)).to_have_count(1)
    picker.select_option(label=b_name)
    page.get_by_label("두 번째 덱 고르기").select_option(label="e2e_deck_b.k")
    expect(page.get_by_text("두 번째 덱 표면을 만드는 중")).to_have_count(0)

    # Z 방향으로 자르면 훑어보기 단면에 두 덱이 함께(두 번째 덱은 점선)
    page.get_by_role("button", name="Z", exact=True).click()
    plot = page.locator("svg").filter(has_text="(덱 단위)")
    expect(plot).to_contain_text("e2e_deck_a.k")
    expect(plot).to_contain_text("두 번째 덱")

    # 엔진의 정확한 단면 그림 — 두 덱 겹침 SVG 가 그림으로 뜨고 받을 수 있다
    page.get_by_role("button", name="정확한 단면 그림(두 덱 겹침)").click()
    expect(page.get_by_role("img", name="단면 그림")).to_be_visible(timeout=60_000)
    # 그림은 svg 형 blob 을 그린 뒤 바로 거둔다 — 그림은 그대로, 그 주소의 새 탭은 ERR_FILE_NOT_FOUND(사용자 결정 12-13 Q-a). 창 크기를 바꿔도 그려 둔
    # 그림을 다시 받지 않는다(거둔 주소를 다시 쓰지 않는다)
    img = page.get_by_role("img", name="단면 그림")
    src = blob_img_revoked(page, img)
    page.set_viewport_size({"width": 1000, "height": 760})
    page.wait_for_timeout(300)
    assert img.evaluate("el => el.complete && el.naturalWidth > 0") and img.get_attribute("src") == src
    expect(img).to_be_visible()
    page.set_viewport_size({"width": 1440, "height": 1000})
    # SVG 내려받기 단추 — 누를 때만 octet-stream 주소를 지어 받고 바로 거둔다(링크가 없어 새 탭 길이 없다 · 보안 검토 R8 · 사용자 결정 12-13 Q3).
    # 이름은 사람이 알아볼 이름 — 단면 · 두 덱 · 축 · 위치(유효 숫자 넷)
    body = svg_download_button(page, page.get_by_role("button", name="SVG 내려받기"),
                               re.compile(r"단면_e2e_deck_a_e2e_deck_b_z_-?[0-9.]+(e[-+]?[0-9]+)?\.svg"))
    assert "e2e_deck_a" in body and "e2e_deck_b" in body, body[:300]   # 범례에 두 덱이 다 있다
