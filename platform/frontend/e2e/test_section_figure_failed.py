# 단면 비교의 그림 blob 은 그리지 못해도(onError — XHTML 뿌리 · 깨진 XML) 바로 거둬, 새 탭에서 콘솔 원천의 문서로 열리지 않는다(콘솔 검토 11차 D1 · 사용자 결정 12-13 Q-a)
"""왜 이 시험이 있나 (2026-12-14, 콘솔 검토 11차 D1 — 사용자 결정 12-13 Q-a 「그림 blob 을 onLoad 뒤 바로 거둔다 — 그림은 그대로 그려지고 새 탭은
열리지 않는다(원본 리포트 1 초 거두기와 같은 꼴).」 의 결과에 못 미친 자리).

BlobImg 는 onLoad 에서만 주소를 거둬, `<img>` 가 그리지 못한 Blob(뿌리가 XHTML 인 image/svg+xml 따위)의 주소는 살아 있었다. 그 주소를 새 탭으로
열면 콘솔 원천의 문서로 열려 그 안 스크립트가 localStorage 의 토큰을 읽었다(검토 탐침 test_rv11_blobimg::test_rv11_failed_img — 크로미움 ·
파이어폭스). 이제 onError 에서도 바로 거두므로 세 꼴(XHTML 뿌리 — 못 그림 · 스크립트 든 SVG — 그림 · 깨진 XML — 못 그림) 모두 주소가 거둬지고
새 탭은 ERR_FILE_NOT_FOUND 다. 단면 비교 응답은 page.route 로 바꿔 낸다(엔진 그림에는 이런 꼴이 없다 — 받는 쪽만 잰다).
"""
import json
import re

from playwright.sync_api import expect

from conftest import DECK_A, blob_img_revoked

_PWN = ('<script>try { localStorage.setItem("e2e_pwned", localStorage.getItem("koorm_token") ? "token-readable" : "no-token") } catch (e) {}'
        ' document.title = "e2e-script-ran"</script>')
XHTML = f'<html xmlns="http://www.w3.org/1999/xhtml"><head><title>e2e</title></head><body><p>e2e xhtml</p>{_PWN}</body></html>'
SVG_SCRIPT = f'<svg xmlns="http://www.w3.org/2000/svg" width="200" height="80"><rect width="200" height="80" fill="#c33"/>{_PWN}</svg>'
BROKEN = '<svg xmlns="http://www.w3.org/2000/svg"><text>e2e 깨진'


def _fake_section(svg: str):
    body = {"success": True, "data": {"svg": svg, "summary": {"axis": "z", "at": 1.5}, "cache": "miss",
                                     "a": {"session_id": "x", "file_id": 1, "filename": "e2e_deck_a.k"}, "b": None},
            "message": None, "errors": None}
    return lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps(body))


def test_section_figure_blob_is_revoked_even_when_it_fails_to_draw(open_as, stack):
    sid = stack.new_session("me", f"E2E 못 그린 그림 {stack.tag}", (DECK_A,))
    try:
        page = open_as("me")
        page.goto(f"/sessions/{sid}?tab=files")
        page.get_by_role("link", name="e2e_deck_a.k 3D 로 보기").click()
        expect(page.get_by_role("heading", name="e2e_deck_a.k — 3D")).to_be_visible()
        page.get_by_role("button", name="Z", exact=True).click()
        section = re.compile(r".*/api/v1/section-compare$")
        img = page.get_by_role("img", name="단면 그림")
        before = None
        for name, svg, drawn in (("XHTML 뿌리", XHTML, False), ("스크립트 든 SVG", SVG_SCRIPT, True), ("깨진 XML", BROKEN, False)):
            page.route(section, _fake_section(svg))
            page.get_by_role("button", name=re.compile(r"^정확한 단면 그림")).click()
            if before:
                expect(img).not_to_have_attribute("src", before, timeout=30_000)     # 새 응답의 새 blob
            expect(img).to_have_count(1, timeout=30_000)
            before = blob_img_revoked(page, img, drawn=drawn)
            assert page.evaluate("localStorage.getItem('e2e_pwned')") is None, name      # 새 탭 문서의 스크립트가 돌지 않았다
            page.unroute(section)
    finally:
        stack.rest("me", "DELETE", f"/sessions/{sid}")
