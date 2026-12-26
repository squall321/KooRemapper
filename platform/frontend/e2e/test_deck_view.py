# 업무 deck_view — 세션의 덱을 3D 뷰어로 연다 → 캔버스가 실제로 그려지고(색이 여럿) 파트 셋이 목록에 → 부품 찾기로 고르면 그 부품 단면이 나온다
import io

from PIL import Image
from playwright.sync_api import expect

from conftest import DECK_A

PARTS = ("BATTERY_PACK", "CAMERA_BRACKET", "DISPLAY_PANEL")


def test_deck_view(open_as, stack):
    sid = stack.new_session("me", f"E2E 3D 보기 {stack.tag}", (DECK_A,))
    page = open_as("me")
    page.goto(f"/sessions/{sid}?tab=files")
    page.get_by_role("link", name="e2e_deck_a.k 3D 로 보기").click()
    expect(page.get_by_role("heading", name="e2e_deck_a.k — 3D")).to_be_visible()

    # 파트 목록 — 셋 모두, 「부품 3」
    expect(page.get_by_text("부품 3", exact=True)).to_be_visible()
    for title in PARTS:
        expect(page.get_by_role("button", name=title, exact=True)).to_be_visible()

    # 캔버스 — 3D 뷰어 칸에 오류 상자가 없고, 그려진 그림에 색이 여럿(배경 한 색이 아니다)
    canvas = page.locator("canvas").first
    expect(canvas).to_be_visible()
    box = canvas.bounding_box()
    assert box and box["width"] > 200 and box["height"] > 200, box
    expect(page.get_by_role("alert")).to_have_count(0)
    shot = Image.open(io.BytesIO(canvas.screenshot())).convert("RGB")
    colors = shot.getcolors(maxcolors=1 << 20) or []
    assert len(colors) > 20, f"캔버스가 비었다(색 {len(colors)}개) — WebGL 이 그리지 못했다"

    # 부품 찾기 — 뜻으로 찾고(사전), 첫 결과를 고르면 그 부품이 걸친 범위로 단면이 나온다
    page.get_by_label("부품 찾기", exact=True).fill("BRACKET")
    page.get_by_role("button", name="찾기", exact=True).click()
    hit = page.get_by_role("button").filter(has_text="PID 2 ·")
    expect(hit.first).to_be_visible()
    expect(page.get_by_text("CAMERA_BRACKET 가 걸친 범위")).to_be_visible()
    expect(page.locator("svg").filter(has_text="(덱 단위)")).to_be_visible()
    expect(page.get_by_text("이 평면에는 단면이 없습니다")).to_have_count(0)

    # 글자로 목록 거르기 — 「BATT」 는 파트 하나만 남긴다
    page.get_by_label("부품 찾기", exact=True).fill("BATT")
    expect(page.get_by_text("부품 1 / 3")).to_be_visible()
