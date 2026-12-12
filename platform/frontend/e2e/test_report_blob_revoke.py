# 원본 리포트 틀의 blob 주소는 붙인 직후 거둔다 — 리포트가 제 주소를 보여 주며 새 탭에 열라고 해도 새 탭은 열리지 않고, 틀은 그대로 그려지며 리포트 안 내려받기 · 새 창(sandbox 가 주는 만큼)은 그대로다(콘솔 검토 D2 · 12-12 긴급 판)
"""왜 이 시험이 있나 (2026-12-12, 콘솔 검토 D2 · 사용자 결정 「긴급 판」).

blob 주소는 콘솔과 같은 원천이다. 틀은 sandbox 로 가뒀지만(12-04) 주소를 언마운트 때만 거둬서, 리포트가 제 주소(location.href)를 보여 주며
「새 탭에 여십시오」 하면 새 탭(sandbox 없는 맨 위 창)에서 리포트가 콘솔 원천으로 돌아 localStorage 의 로그인 토큰을 읽었다. load 뒤에 거두는
것으로는 모자란다 — load 를 끝없이 늦추는 리포트(끝나지 않는 그림)는 그동안 주소가 산다. 그래서 끝나지 않는 그림을 심은 리포트로 잰다.

큰 판 e2e 하니스(conftest · harness — open_as · stack · SPHERE_REPORTS)에서 돈다. main 에는 아직 하니스가 없다 — 긴급 판(12-12)은 같은
fixture 꼴의 임시 하니스로 main 백엔드 · 콘솔에서 쟀다. 리포트는 세션 화면에서 줄을 펼쳐 연다(두 판에 같은 흐름).
"""
import re

import pytest
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import expect

from conftest import SPHERE_REPORTS

HANG = "/e2e-hang/never.png"     # 콘솔과 같은 원천의 이 길을 page.route 가 붙잡고 답하지 않는다 — 틀의 load 가 오지 않는다. 다른 원천이면 콘솔 CSP(img-src —
                                 # 리포트 틀이 물려받는다 · 12-12)가 요청 전에 막아 load 가 바로 온다

# 리포트에 심는 것 — 끝나지 않는 그림(load 를 늦춘다) · 제 주소를 보여 주는 칸(사람이 복사해 새 탭에 붙이는 사슬의 첫 고리) · 새 탭으로
# 열렸을 때 토큰을 읽어 두는 탐침 · 새 창을 여는 단추(열리면 그 창의 저장소에 닿아 본다) · 리포트 제 내려받기를 부르는 단추
INJECT = ("""<img id="e2e-hang" alt="" src="__BASE__%s">
<p id="e2e-href"></p>
<button id="e2e-popup" onclick="var w = window.open('', '_blank'); if (!w) { document.title = 'popup:blocked' } else { try { w.localStorage.getItem('koorm_token'); document.title = 'popup:ls-ok' } catch (e) { document.title = 'popup:' + e.name } w.close() }">e2e 새 창</button>
<button id="e2e-dl" onclick="reDownloadYAML()">e2e 내려받기</button>
<script>
document.getElementById('e2e-href').textContent = location.href;
try { if (window.top === window) { window.__stolen = localStorage.getItem('koorm_token') } } catch (e) { window.__stolen = 'ERR:' + e.name }
</script>
</body>""" % HANG).encode()


def test_report_frame_url_is_revoked_right_after_attach(open_as, stack):
    base = SPHERE_REPORTS[1]                       # 핫스팟 표본 — 리포트 안 「렌더 설정 내려받기」(reDownloadYAML)가 있다
    if not base.is_file():
        pytest.skip(f"낙하 리포트 표본이 없다 — {base}")
    raw = base.read_bytes()
    assert raw.count(b"</body>") == 1, "표본의 </body> 가 하나가 아니다 — 심을 자리를 못 찾는다"
    sid = stack.new_session("me", f"E2E 주소 거두기 {stack.tag}")
    rep = stack.rest("me", "POST", f"/sessions/{sid}/reports",
                     files={"file": ("e2e_revoke_report.html", raw.replace(b"</body>", INJECT.replace(b"__BASE__", stack.base_url.encode())))})["data"]
    shown = rep.get("label") or rep.get("project_name") or rep["id"]
    try:
        page = open_as("me")
        page.route("**" + HANG, lambda route: None)       # 답하지 않는다 — 그림이 끝나지 않는다
        page.goto(f"/sessions/{sid}")
        token = page.evaluate("localStorage.getItem('koorm_token')")
        assert token
        page.locator("li").filter(has_text=shown).locator("button").first.click()
        page.get_by_role("button", name="원본 리포트 보기").click()
        frame_el = page.locator("iframe[title=report]")
        expect(frame_el).to_have_attribute("sandbox", re.compile(r"\ballow-scripts\b"))
        sandbox = frame_el.get_attribute("sandbox") or ""
        assert "allow-same-origin" not in sandbox, sandbox
        frame = page.frame_locator("iframe[title=report]")
        expect(frame.get_by_text("Test_HotspotKeys_v118").first).to_be_visible()   # 리포트가 그려진다(리포트 스크립트가 도는 탭)
        child = frame_el.element_handle().content_frame()
        url = child.evaluate("document.getElementById('e2e-href').textContent")
        assert url.startswith("blob:"), url
        assert child.evaluate("document.readyState") == "interactive", "load 가 왔다 — 끝나지 않는 그림이 load 를 늦추지 못했다"

        # 주소가 거둬지는가 — 같은 원천의 다른 문서(JSON 헬스)에서 그 주소를 읽어 본다. 거두면 읽기가 실패한다(10 초까지). 콘솔 문서에서는
        # 읽지 않는다 — 콘솔 CSP 의 connect-src 가 blob: 읽기를 보고(걸면 막아 거두지 않아도 실패로 읽힌다 · 12-12)
        reader = page.context.new_page()
        reader.goto("/api/health")
        alive = "alive"
        for _ in range(40):
            alive = reader.evaluate("u => fetch(u).then(() => 'alive', () => 'revoked')", url)
            if alive == "revoked":
                break
            page.wait_for_timeout(250)
        # 사람이 그 주소를 새 탭에 붙인다 — 열리면 리포트가 sandbox 없이 콘솔 원천에서 돌아 토큰을 읽는다
        tab = page.context.new_page()
        try:
            tab.goto(url, wait_until="domcontentloaded", timeout=8000)
            opened = f"열렸다 — origin {tab.evaluate('self.origin')} · 토큰 {'읽힘' if tab.evaluate('window.__stolen') == token else '안 읽힘'}"
        except PlaywrightError as e:
            opened = str(e).splitlines()[0]
        finally:
            tab.close()
        assert alive == "revoked", f"blob 주소가 붙인 뒤 10 초가 지나도 산다 — 새 탭: {opened}"
        assert "ERR_FILE_NOT_FOUND" in opened, opened
        assert page.evaluate("localStorage.getItem('koorm_token')") == token

        # 거둔 뒤에도 틀은 그대로 그려지고 리포트 스크립트가 돈다 — 리포트 제 내려받기(allow-downloads)
        expect(frame.get_by_text("Test_HotspotKeys_v118").first).to_be_visible()
        with page.expect_download() as dl:
            frame.locator("#e2e-dl").click()
        assert dl.value.failure() is None
        assert re.fullmatch(r"render_config_.+\.yaml", dl.value.suggested_filename), dl.value.suggested_filename
        # 새 창은 sandbox 가 주는 만큼 그대로다 — allow-popups 가 있으면 열리고(sandbox 를 물려받아 저장소에 못 닿는다) 없으면 막힌다
        frame.locator("#e2e-popup").click()
        child.wait_for_function("document.title.startsWith('popup:')")
        want = "popup:SecurityError" if "allow-popups" in sandbox.split() else "popup:blocked"
        assert child.evaluate("document.title") == want, (sandbox, child.evaluate("document.title"))
    finally:
        stack.rest("me", "DELETE", f"/sessions/{sid}")
