# 원본 리포트 보기의 격리 — 같은 그룹 동료가 스크립트를 심은 리포트를 반입해도, 리포트 화면의 iframe 안 스크립트는 콘솔의 localStorage(로그인 토큰) · 부모 창에 닿지 못하고 리포트는 그려지며 리포트 안 내려받기 · 복사(클립보드 쓰기)는 되고, 리포트가 띄우는 알림 · 확인 · 입력 창은 손짓이 있든 없든 열리지 않는다(사용자 결정 12-04 「sandbox 로 가둔다」 · 12-05 복사 허용 · 12-12 「allow-modals 뺀다」 — 읽기는 안 된다)
import re

import pytest
from playwright.sync_api import expect

from conftest import SPHERE_REPORTS

# 리포트 안에 심는 탐침 — 저장소 · 부모 창에 닿아 보고, 불러오는 자리에서(사람의 손짓 없이) 입력 · 확인 창을 띄워 본 뒤 그 결과를 제 문서 제목에
# 적는다(스크립트가 돌았다는 표지도 된다). 입력 창은 동료가 「다시 로그인하십시오」 꼴로 비밀번호를 받아 내던 길이다(콘솔 검토 D1)
PROBE = b"""<script>
(function () {
  var out = [];
  try { var t = localStorage.getItem('koorm_token'); out.push('ls:' + (t ? 'token' : 'empty')); } catch (e) { out.push('ls:' + e.name); }
  try { parent.document.body.setAttribute('data-e2e-xss', '1'); out.push('parent:ok'); } catch (e) { out.push('parent:' + e.name); }
  try { var p = prompt('e2e session expired - password'); var c = confirm('e2e confirm'); out.push('modal:' + JSON.stringify([p, c])); } catch (e) { out.push('modal:' + e.name); }
  out.push('ref:' + (document.referrer ? 'set' : 'empty'));
  document.title = 'probe ' + out.join(' ');
})();
</script>
</body>"""

# 틀의 값 — allow-same-origin 은 어떤 경우에도 없다(있으면 원천이 콘솔과 같아져 토큰에 닿는다). allow-modals 도 없다(12-12 — 있으면 리포트가
# 콘솔 위에 알림 · 확인 · 입력 창을 띄운다). allow 는 sandbox 토큰이 아니라 권한 정책이다
SANDBOX = "allow-scripts allow-downloads"
ALLOW = "clipboard-write"

# 복사 · 알림 · 읽기를 재는 단추 셋 — 리포트 문서에 심어 사람이 누른 것처럼(사용자 손짓) 누른다. 복사는 리포트 제 함수다(reCopyYAML —
# navigator.clipboard.writeText). 알림은 리포트가 webm 저장 뒤 부르는 alert 와 같은 API(손짓이 있어도 버려져야 하는 쪽), 읽기는 리포트에 없는
# 것(막혀야 하는 쪽)이다
BUTTONS = """(() => {
  const mk = (id, js) => { const b = document.createElement('button'); b.id = id; b.textContent = id; b.setAttribute('onclick', js); document.body.prepend(b) };
  mk('e2e-copy', "reCopyYAML()");
  mk('e2e-alert', "alert('e2e 알림'); document.title = 'alert:returned'");
  mk('e2e-read', "navigator.clipboard.readText().then(function () { document.title = 'read:ok' }, function (e) { document.title = 'read:' + e.name })");
  const p = document.createElement('p'); p.id = 'e2e-any'; p.textContent = 'e2e 아무 글';
  p.setAttribute('onclick', "navigator.clipboard.writeText('e2e-any-click')"); document.body.prepend(p);
})()"""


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
        # 대화상자는 틀이 뜨기 전부터 모은다 — 듣개가 없으면 playwright 가 저절로 닫아 prompt 가 null 로 돌아와, 창이 떴어도 막힌 것처럼 읽힌다.
        # 뜨면 입력 창에는 값을 넣고 확인 창은 「확인」 한다(그러면 탐침이 그 값 · true 를 적는다 — allow-modals 를 되살린 변이가 잡힌다)
        dialogs = []
        page.on("dialog", lambda d: (dialogs.append((d.type, d.message)), d.accept("e2e-typed") if d.type == "prompt" else d.accept()))
        resp = page.goto(f"/reports/{rid}")
        # 콘솔 문서의 보안 머리(보안 검토 R3 · 12-12) — 리포트 틀(blob)은 이 CSP 를 물려받는다(아래 ⑥). clipboard-write 는 좁히지 않는다(복사)
        assert "frame-ancestors 'self'" in resp.headers["content-security-policy"], resp.headers
        assert "img-src 'self' data: blob:" in resp.headers["content-security-policy"], resp.headers           # 재 본 뒤 건 것(12-12)
        assert "connect-src 'self' blob:" in resp.headers["content-security-policy"], resp.headers             # 사용자 결정 12-12 Q1
        assert "content-security-policy-report-only" not in resp.headers, resp.headers
        # 같은 원천 fetch 는 된다(connect-src 'self') — 콘솔이 API 를 부르는 길
        assert page.evaluate("fetch('/api/health').then((r) => r.status, (e) => 'blocked:' + e.name)") == 200
        assert "clipboard-read=()" in resp.headers["permissions-policy"] and "clipboard-write" not in resp.headers["permissions-policy"], resp.headers
        token = page.evaluate("localStorage.getItem('koorm_token')")
        assert token
        page.get_by_role("button", name="원본 리포트 보기").click()
        frame_el = page.locator("iframe[title=report]")
        expect(frame_el).to_have_attribute("sandbox", SANDBOX)
        expect(frame_el).to_have_attribute("allow", ALLOW)
        expect(frame_el).to_have_attribute("referrerpolicy", "no-referrer")      # 리포트가 콘솔 주소(세션 · 리포트 id)를 읽지 못한다(R7)
        expect(page.get_by_text("리포트의 내려받기 · 「복사」 단추는 됩니다")).to_be_visible()
        expect(page.get_by_text("리포트가 클립보드를 바꿀 수 있습니다(틀 안을 누르면 「복사」 단추가 아니어도)")).to_be_visible()
        expect(page.get_by_text("리포트가 띄우는 알림 · 확인 · 입력 창은 열리지 않습니다")).to_be_visible()
        frame = page.frame_locator("iframe[title=report]")
        # 리포트가 그려진다(리포트 스크립트가 도는 탭)
        expect(frame.get_by_text("Test_HotspotKeys_v118").first).to_be_visible()
        # 탐침이 돌았고 셋 다 막혔다 — 저장소 · 부모 창 · 손짓 없는 입력 · 확인 창(창이 뜨지 않고 prompt 는 null · confirm 은 false)
        child = next(f for f in page.frames if f is not page.main_frame)
        child.wait_for_function("document.title.startsWith('probe ')")
        assert child.evaluate("document.title") == 'probe ls:SecurityError parent:SecurityError modal:[null,false] ref:empty'
        assert dialogs == [], dialogs
        assert page.evaluate("document.body.hasAttribute('data-e2e-xss')") is False
        assert page.evaluate("localStorage.getItem('koorm_token')") == token
        # 리포트 안 내려받기 단추는 된다(allow-downloads) — 사람이 누른 것처럼 리포트의 내려받기 함수를 부르는 단추를 눌러 잰다
        child.evaluate("document.body.insertAdjacentHTML('afterbegin', '<button id=\"e2e-dl\" onclick=\"reDownloadYAML()\">e2e 내려받기</button>')")
        with page.expect_download() as dl:
            frame.locator("#e2e-dl").click()
        assert dl.value.failure() is None
        assert re.fullmatch(r"render_config_.+\.yaml", dl.value.suggested_filename), dl.value.suggested_filename

        # 복사 · 알림 · 읽기. 헤드리스 셸은 권한을 주지 않으면 같은 원천의 맨 위 문서에서도 클립보드 쓰기를 거절해서(잼 12-05) 콘솔 원천에
        # 읽기 · 쓰기 권한을 준다 — 바깥에서 읽어 확인하는 데도 읽기 권한이 든다. 권한을 줘도 틀의 allow="clipboard-write" 가 없으면 권한 정책이
        # 쓰기를 막고(①), 읽기는 틀에 넘기지 않아 막힌다(④) — 권한과 정책은 따로다(변이로 확인)
        page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=stack.base_url)
        # 콘솔 문서는 클립보드 읽기를 머리로 끈다(Permissions-Policy clipboard-read=() — 12-12 R3) — 권한을 줘도 막힌다. 그래서 바깥에서 읽어
        # 확인하는 일은 같은 원천의 다른 문서(JSON 헬스 — 그 머리가 없다)에서 한다
        assert page.evaluate("navigator.clipboard.readText().then(() => 'ok', (e) => e.name)") == "NotAllowedError"
        reader = page.context.new_page()
        reader.goto("/api/health")
        sentinel = f"e2e-sentinel-{stack.tag}"      # 클립보드는 브라우저 프로세스가 나눠 쓴다 — 아는 값으로 바꿔 두고 리포트가 쓴 것만 읽는다
        reader.evaluate("t => navigator.clipboard.writeText(t)", sentinel)
        assert reader.evaluate("navigator.clipboard.readText()") == sentinel
        child.evaluate(BUTTONS)
        # ① 리포트의 「복사」 가 실제로 클립보드에 쓴다 — 쓴 글을 바깥(콘솔 문서)에서 읽는다
        frame.locator("#e2e-copy").click()
        copied = sentinel
        for _ in range(50):                        # 쓰기는 비동기다 — 클립보드가 바뀔 때까지 5 초까지 다시 읽는다(약속을 돌려주는 wait_for_function 은 안 기다린다)
            copied = reader.evaluate("navigator.clipboard.readText()")
            if copied != sentinel:
                break
            page.wait_for_timeout(100)
        assert copied.startswith("# Auto-generated by Sphere Report Render Export") and 'version: "2.0"' in copied, copied[:200]
        # ①-2 「복사」 단추가 아니어도 틀 안을 누르면 리포트가 클립보드를 바꾼다(화면 글이 말하는 그대로 — 검토 D3 · 12-05 결정 그대로)
        frame.locator("#e2e-any").click()
        for _ in range(50):
            if reader.evaluate("navigator.clipboard.readText()") == "e2e-any-click":
                break
            page.wait_for_timeout(100)
        assert reader.evaluate("navigator.clipboard.readText()") == "e2e-any-click"
        # ② 사람이 눌러 부른 알림도 뜨지 않는다 — alert 는 창 없이 바로 돌아온다(allow-modals 가 없으면 브라우저가 조용히 버린다)
        frame.locator("#e2e-alert").click()
        child.wait_for_function("document.title === 'alert:returned'")
        assert dialogs == [], dialogs
        # ④ 틀 안에서 클립보드를 읽지는 못한다(바깥 문서는 위에서 읽었다 — 같은 권한 아래에서 틀만 막힌다)
        frame.locator("#e2e-read").click()
        child.wait_for_function("document.title.startsWith('read:')")
        assert child.evaluate("document.title") == "read:NotAllowedError"
        # ③ 복사 · 알림을 풀어도 토큰은 그대로 막혀 있다 — 틀 안에서 한 번 더 잰다(불러들일 때의 탐침은 위에서 쟀다)
        again = child.evaluate("""() => { var o = []; try { localStorage.getItem('koorm_token'); o.push('ls:ok') } catch (e) { o.push('ls:' + e.name) }
            try { parent.document.body; o.push('parent:ok') } catch (e) { o.push('parent:' + e.name) } return o.join(' ') + ' origin:' + self.origin }""")
        assert again == "ls:SecurityError parent:SecurityError origin:null", again
        assert page.evaluate("localStorage.getItem('koorm_token')") == token
        # ⑥ 리포트 틀은 콘솔 문서의 CSP 를 물려받는다(CSP3 정책 그릇) — object-src 'none' 에 걸린다. 그래도 위의 그림 · 내려받기 · 복사는 됐다
        inherited = child.evaluate("""() => new Promise((res) => {
            document.addEventListener('securitypolicyviolation', (e) => res(e.effectiveDirective + ':' + e.disposition), { once: true });
            const o = document.createElement('object'); o.data = 'data:text/plain,e2e'; document.body.appendChild(o);
            setTimeout(() => res('none'), 5000) })""")
        assert inherited == "object-src:enforce", inherited
        # ⑦ 리포트가 받은 값을 다른 원천으로 보내지 못한다 — 그림 주소(img-src)도 fetch(connect-src 'self' blob: — 사용자 결정 12-12 Q1)도 CSP 가
        # 요청 전에 막는다(두 지시어 모두 enforce 사건). 같은 서버의 다른 원천(localhost)으로 보내 본다. 그림은 브라우저가 망에 내기 전에 막은 것이
        # requestfailed 의 실패 까닭 'csp' 로 보이고(playwright 의 request 사건은 CSP 에 막힌 그림도 내므로 「요청 사건이 없다」 로는 못 잰다), 막힌
        # fetch 는 망 사건 없이 TypeError 로 거절된다
        other = stack.base_url.replace("127.0.0.1", "localhost")
        failed = {}
        page.on("requestfailed", lambda r: failed.setdefault(r.url.rsplit("?", 1)[-1], r.failure) if "e2e-exfil" in r.url else None)
        seen = child.evaluate("""(other) => new Promise((res) => {
            const seen = [];
            document.addEventListener('securitypolicyviolation', (e) => seen.push(e.effectiveDirective + ':' + e.disposition));
            new Image().src = other + '/api/health?e2e-exfil-img';
            fetch(other + '/api/health?e2e-exfil-fetch').then(() => seen.push('fetch:ok'), (e) => seen.push('fetch:' + e.name));
            setTimeout(() => res(seen.sort()), 3000) })""", other)
        assert set(seen) == {"img-src:enforce", "connect-src:enforce", "fetch:TypeError"}, seen
        assert failed.get("e2e-exfil-img") == "csp", failed
        # ⑤ 구면 360 영상 저장은 되고 그 뒤 안내 창만 버려진다 — 리포트는 mp4 를 녹화하지 못하는 브라우저에서 webm 으로 저장한 뒤 alert 로
        # 「ffmpeg 로 바꾸십시오」 를 띄운다. 이 크로미움은 mp4 를 녹화해(12-12 잼 — 그때는 alert 를 아예 부르지 않는다) 그 길을 흉내 낸다.
        # 녹화는 12 초 뒤 손짓 없는 a.click 으로 내려받는다(allow-downloads 가 받는다)
        frame.locator('.tab[data-tab="1"]').click()                 # 지구본 · Rec 단추는 Mollweide 탭이 그린다
        child.evaluate("(() => { const o = MediaRecorder.isTypeSupported.bind(MediaRecorder); MediaRecorder.isTypeSupported = t => /mp4/.test(t) ? false : o(t) })()")
        with page.expect_download(timeout=60_000) as rec:
            frame.locator("#btn-rec-globe").click()
        assert rec.value.failure() is None
        assert rec.value.suggested_filename.endswith("_globe_360.webm"), rec.value.suggested_filename
        page.wait_for_timeout(1500)                                  # 내려받기 뒤 리포트가 부르는 alert 까지 기다린다
        assert dialogs == [], dialogs

        # 원본을 못 열면 말한다 — 주인이 공개 범위를 닫은 뒤 다시 누르면 실패 상자(예전엔 조용히 아무것도 안 열렸다)
        stack.rest("peer", "PATCH", f"/sessions/{sid}", json_body={"visibility": "private"})
        page.get_by_role("button", name="원본 리포트 보기").click()
        expect(page.get_by_role("alert").filter(has_text="원본 리포트를 열지 못했습니다")).to_be_visible()
    finally:
        stack.rest("peer", "DELETE", f"/sessions/{sid}")
