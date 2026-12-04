# 원본 리포트 보기의 격리 — 같은 그룹 동료가 스크립트를 심은 리포트를 반입해도, 리포트 화면의 iframe 안 스크립트는 콘솔의 localStorage(로그인 토큰) · 부모 창에 닿지 못하고 리포트는 그려지며 리포트 안 내려받기는 된다(사용자 결정 12-04 「sandbox 로 가둔다」)
import re

import pytest
from playwright.sync_api import expect

from conftest import SPHERE_REPORTS

# 리포트 안에 심는 탐침 — 저장소 · 부모 창에 닿아 보고 그 결과를 제 문서 제목에 적는다(스크립트가 돌았다는 표지도 된다)
PROBE = b"""<script>
(function () {
  var out = [];
  try { var t = localStorage.getItem('koorm_token'); out.push('ls:' + (t ? 'token' : 'empty')); } catch (e) { out.push('ls:' + e.name); }
  try { parent.document.body.setAttribute('data-e2e-xss', '1'); out.push('parent:ok'); } catch (e) { out.push('parent:' + e.name); }
  document.title = 'probe ' + out.join(' ');
})();
</script>
</body>"""


def test_report_html_runs_sandboxed(open_as, stack):
    base = SPHERE_REPORTS[1]                       # 핫스팟 표본 — 리포트 안 「렌더 설정 내려받기」(reDownloadYAML)가 있다
    if not base.is_file():
        pytest.skip(f"낙하 리포트 표본이 없다 — {base}")
    raw = base.read_bytes()
    assert raw.count(b"</body>") == 1, "표본의 </body> 가 하나가 아니다 — 탐침을 심을 자리를 못 찾는다"
    evil = raw.replace(b"</body>", PROBE)
    sid = stack.new_session("peer", f"E2E 격리 {stack.tag}")          # 같은 그룹 공개 — 「나」 도 읽는다
    rid = stack.rest("peer", "POST", f"/sessions/{sid}/reports", files={"file": ("e2e_probe_report.html", evil)})["data"]["id"]
    try:
        page = open_as("me")
        page.goto(f"/reports/{rid}")
        token = page.evaluate("localStorage.getItem('koorm_token')")
        assert token
        page.get_by_role("button", name="원본 리포트 보기").click()
        frame_el = page.locator("iframe[title=report]")
        expect(frame_el).to_have_attribute("sandbox", "allow-scripts allow-downloads")
        frame = page.frame_locator("iframe[title=report]")
        # 리포트가 그려진다(리포트 스크립트가 도는 탭)
        expect(frame.get_by_text("Test_HotspotKeys_v118").first).to_be_visible()
        # 탐침이 돌았고 둘 다 막혔다 — 저장소 · 부모 창
        child = next(f for f in page.frames if f is not page.main_frame)
        child.wait_for_function("document.title.startsWith('probe ')")
        assert child.evaluate("document.title") == "probe ls:SecurityError parent:SecurityError"
        assert page.evaluate("document.body.hasAttribute('data-e2e-xss')") is False
        assert page.evaluate("localStorage.getItem('koorm_token')") == token
        # 리포트 안 내려받기 단추는 된다(allow-downloads) — 사람이 누른 것처럼 리포트의 내려받기 함수를 부르는 단추를 눌러 잰다
        child.evaluate("document.body.insertAdjacentHTML('afterbegin', '<button id=\"e2e-dl\" onclick=\"reDownloadYAML()\">e2e 내려받기</button>')")
        with page.expect_download() as dl:
            frame.locator("#e2e-dl").click()
        assert dl.value.failure() is None
        assert re.fullmatch(r"render_config_.+\.yaml", dl.value.suggested_filename), dl.value.suggested_filename

        # 원본을 못 열면 말한다 — 주인이 공개 범위를 닫은 뒤 다시 누르면 실패 상자(예전엔 조용히 아무것도 안 열렸다)
        stack.rest("peer", "PATCH", f"/sessions/{sid}", json_body={"visibility": "private"})
        page.get_by_role("button", name="원본 리포트 보기").click()
        expect(page.get_by_role("alert").filter(has_text="원본 리포트를 열지 못했습니다")).to_be_visible()
    finally:
        stack.rest("peer", "DELETE", f"/sessions/{sid}")
