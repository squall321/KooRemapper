# 콘솔 e2e 공용 준비 — 임시 API · 작은 워커 · 꼬리표 사용자(harness.Stack)를 세션에 한 번, 사용자마다 토큰을 심은 브라우저 문맥, 실패하면 캡처
from __future__ import annotations

import os
import re
import shutil
import warnings
from pathlib import Path

import pytest
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, expect, sync_playwright

import harness

FIXTURES = Path(__file__).resolve().parent / "fixtures"
DECK_A = FIXTURES / "e2e_deck_a.k"
DECK_B = FIXTURES / "e2e_deck_b.k"
# 낙하 리포트 표본 — 리포의 줄인 표본(fixtures/make_report_fixtures.py 가 생성기 리포트에서 각도 · 시계열을 줄여 만든다 · 피크 · 단위계 ·
# 핫스팟은 원본 그대로). 표본이 없으면 백엔드 시험과 같은 /data 원본을 쓴다(그것도 없으면 그 시험은 건너뛴다)
_SPHERE_FALLBACK = (Path("/data/SmartTwinPostprocessor/lib/koo_sphere_report/examples/Test_001_report.html"),
                    Path("/data/koopark/report_fixtures/sphere_hotspot_v1018/report.html"))
SPHERE_REPORTS = tuple(f if f.is_file() else d for f, d in zip((FIXTURES / "e2e_sphere_test001.html", FIXTURES / "e2e_sphere_hotspot.html"),
                                                               _SPHERE_FALLBACK))
# 단위계(ton-mm-s)가 적힌 표본 — 응력 기준(MPa)을 잴 수 있다(최악 응력 315.4). Test_001 은 단위계가 없어 응력 판정이 「판정 없음」 이다
UNIT_REPORT = SPHERE_REPORTS[1]

expect.set_options(timeout=30_000)


_ARTIFACTS: list[Path] = []      # 이 실행이 만든 캡처 · 로그 폴더(KOORM_E2E_ARTIFACTS 를 주지 않았을 때) — 모두 초록이면 지운다
# Ctrl-C(SIGINT)로 멈췄나 — playwright 동기 부르기 한가운데서 KeyboardInterrupt 가 나면 그 뒤의 playwright 부르기(문맥 · 브라우저 닫기)가
# 영영 기다린다(12-04 잼 — 문맥 닫기에서 멈춰 임시 API · 워커 내리기 · 꼬리표 지우기가 돌지 못했다). 멈췄으면 playwright 닫기는 건너뛰고
# (드라이버는 pytest 가 끝나면 함께 끝난다) 하니스 뒷정리만 돈다
_INTERRUPTED = False


def pytest_keyboard_interrupt(excinfo):
    global _INTERRUPTED
    _INTERRUPTED = True


def pytest_sessionfinish(session, exitstatus):
    if exitstatus == 0:
        for d in _ARTIFACTS:
            shutil.rmtree(d, ignore_errors=True)
    elif _ARTIFACTS:
        print(f"\n콘솔 e2e 캡처 · API 로그 — {', '.join(map(str, _ARTIFACTS))}")


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    out = yield
    rep = out.get_result()
    setattr(item, f"rep_{rep.when}", rep)


@pytest.fixture(scope="session")
def stack():
    if not os.environ.get("KOORM_E2E_DATABASE_URL"):
        pytest.skip("KOORM_E2E_DATABASE_URL 이 없다 — 시험 DB 를 주면 돈다(console-gate.sh 는 없으면 실패한다)")
    st, dist = harness.make_stack()
    if not os.environ.get("KOORM_E2E_ARTIFACTS"):
        _ARTIFACTS.append(st.artifacts)
    try:
        if dist is None:
            dist = harness.build_dist(st.root / "dist")
        st.start(dist)
        yield st
    finally:
        left = st.stop()
        harness.remove_root(st)
    leftover = {k: v for k, v in left.items() if v}
    if leftover:
        pytest.fail(f"뒷정리 뒤에도 남았다 {leftover} — backend_helper.py cleanup {st.tag}")


@pytest.fixture(scope="session")
def browser():
    pw = sync_playwright().start()
    # 헤드리스에서도 3D 뷰어(WebGL)가 그려지게 — 소프트웨어 GL
    b = pw.chromium.launch(headless=True, args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
    yield b
    if not _INTERRUPTED:                 # 멈췄으면 닫기가 기다리기만 한다(위) — 드라이버 · 브라우저는 pytest 와 함께 끝난다
        b.close()
        pw.stop()


@pytest.fixture()
def open_as(stack, browser, request):
    """open_as('me' | 'peer' | 'submit' | 'admin') → 그 사용자로 로그인한(localStorage 의 koorm_token) 새 문맥의 페이지. 페이지 오류는 모아 끝에 잰다."""
    contexts, errors = [], []

    def _open(role: str = "me", base_url: str | None = None) -> Page:
        """base_url — 설정을 바꾼 둘째 임시 API(stack.extra_api)로 열 때."""
        base = base_url or stack.base_url
        ctx = browser.new_context(
            base_url=base, locale="ko-KR", timezone_id="Asia/Seoul", viewport={"width": 1440, "height": 1000},
            accept_downloads=True,
            storage_state={"cookies": [], "origins": [{"origin": base,
                                                        "localStorage": [{"name": "koorm_token", "value": stack.token(role)}]}]},
        )
        contexts.append((role, ctx))
        page = ctx.new_page()
        page.set_default_timeout(30_000)
        page.on("pageerror", lambda e: errors.append(f"{role}: {e}"))
        return page

    yield _open
    if _INTERRUPTED:                     # 멈췄다 — 캡처 · 문맥 닫기(playwright 부르기)는 건너뛴다(위)
        return
    rep = getattr(request.node, "rep_call", None)
    if rep is not None and rep.failed:
        for role, ctx in contexts:
            for i, pg in enumerate(ctx.pages):
                try:
                    pg.screenshot(path=str(stack.artifacts / f"{request.node.name}-{role}-{i}.png"), full_page=True)
                except Exception:  # noqa: BLE001 — 캡처가 실패해도 시험 결과는 그대로
                    pass
    for _, ctx in contexts:
        ctx.close()
    assert not errors, f"페이지에서 잡히지 않은 오류 — {errors}"


def blob_img_revoked(page: Page, img, drawn: bool = True) -> str:
    """그림 blob 은 그려진 뒤 바로 거둔다(사용자 결정 12-13 Q-a · 콘솔 BlobImg) — 그림이 그려졌고(naturalWidth) 그 주소는 곧 거둬지며(콘솔 문서의
    fetch 실패) 새 탭에 열면 ERR_FILE_NOT_FOUND 인지 잰다. 살아 있는 같은 원천 blob 주소는 새 탭에서 SVG 가 콘솔 원천의 문서로 열린다. 그 주소를 돌려준다.
    drawn=False 는 그리지 못한 그림(onError — naturalWidth 0)도 주소를 바로 거두는지 잰다(콘솔 검토 11차 D1)."""
    if drawn:
        expect(img).to_be_visible()
        page.wait_for_function("el => el.complete && el.naturalWidth > 0", arg=img.element_handle())
    else:
        expect(img).to_have_count(1)
        page.wait_for_function("el => el.complete && el.naturalWidth === 0", arg=img.element_handle())
    src = img.get_attribute("src") or ""
    assert src.startswith("blob:"), src
    alive = "alive"
    for _ in range(40):                      # onLoad 뒤 바로 — 콘솔 문서에서 읽어 본다(connect-src 'self' blob:)
        alive = page.evaluate("u => fetch(u).then(() => 'alive', () => 'revoked')", src)
        if alive == "revoked":
            break
        page.wait_for_timeout(100)
    tab = page.context.new_page()
    try:
        tab.goto(src, wait_until="domcontentloaded", timeout=8000)
        opened = f"열렸다 — {tab.evaluate('document.contentType')}"
    except PlaywrightError as e:
        opened = str(e).splitlines()[0]
    finally:
        tab.close()
    assert alive == "revoked" and "ERR_FILE_NOT_FOUND" in opened, (alive, opened)
    return src


def svg_download_button(page: Page, button, filename) -> str:
    """「SVG 내려받기」 단추 — 누를 때만 octet-stream blob 주소를 짓고 받기를 시작한 뒤 바로 거둔다(사용자 결정 12-13 Q3 · 리포트 그림 내려받기와
    같은 꼴). 화면에 blob 링크가 없어 새 탭 길(그 길의 이름은 blob 주소의 UUID 였다)이 없고, 누른 뒤에도 살아 있는 주소가 남지 않는다. 받은 파일은
    사람이 알아볼 이름(filename — 글이면 그대로, 정규식이면 통째 맞춤)이다. 받은 내용(글)을 돌려준다."""
    expect(button).to_be_visible()
    no_link = page.locator('a[href^="blob:"]')
    expect(no_link).to_have_count(0)                     # 새 탭으로 열 링크가 없다
    page.evaluate("""() => {
      const made = [], revoked = new Set(), create = URL.createObjectURL, revoke = URL.revokeObjectURL
      URL.createObjectURL = (b) => { const u = create.call(URL, b); made.push([u, b.type]); return u }
      URL.revokeObjectURL = (u) => { revoked.add(u); return revoke.call(URL, u) }
      window.__e2eDl = { made, revoked, restore: () => { URL.createObjectURL = create; URL.revokeObjectURL = revoke } }
    }""")
    try:
        with page.expect_download() as got:
            button.click()
        made = page.evaluate("() => window.__e2eDl.made.map(([u, t]) => [u, t, window.__e2eDl.revoked.has(u)])")
    finally:
        page.evaluate("() => { window.__e2eDl.restore(); delete window.__e2eDl }")
    name = got.value.suggested_filename
    assert (name == filename) if isinstance(filename, str) else filename.fullmatch(name), name
    body = Path(got.value.path()).read_text(encoding="utf-8", errors="replace")
    assert "<svg" in body, body[:200]
    assert len(made) == 1 and made[0][1] == "application/octet-stream" and made[0][2], made     # 누를 때 하나 · octet-stream · 거둠
    assert page.evaluate("u => fetch(u).then(() => 'alive', () => 'revoked')", made[0][0]) == "revoked", made
    expect(no_link).to_have_count(0)
    return body


def open_tab(page, name: str) -> None:
    """세션 · 리포트 화면의 갈래를 연다 — 이름 뒤에 수가 붙는다(「파일 1」)."""
    page.get_by_role("tab", name=re.compile(rf"^{re.escape(name)}( \d+)?$")).click()


def job_link(page, op: str):
    """작업 줄의 링크 — 하는 일을 한글로 먼저 쓰고 명령 이름을 뒤에 단다(「메시를 평면으로 잘라 … section」)."""
    return page.get_by_role("link", name=re.compile(rf"(^| ){re.escape(op)}$"))


def session_id_from(page: Page) -> str:
    m = re.search(r"/sessions/([0-9A-Za-z]+)", page.url)
    assert m, page.url
    return m.group(1)


def expect_toast(page: Page, stack, role: str, text: str, timeout: int = 45_000) -> bool:
    """알림 토스트를 기다린다. 못 보면 바뀐 것 목록이 울타리에 걸렸는지(같은 DB 의 다른 클라이언트가 트랜잭션을 열어 둠 — 시험 DB 를 나눠
    쓰면 생긴다) 묻고, 걸렸으면 경고로 남기고 False(사건은 빠지지 않고 늦게 온다 — 제품 동작이 맞다). 걸리지 않았는데 없으면 실패.
    올리기 관문(KOORM_E2E_STRICT_NOTIFY=1 — 일회 빈 DB)에서는 울타리 탓이어도 실패다(사용자 결정 12-04 「관문은 전용 DB 에서 · 실패로」)."""
    toast = page.get_by_label("알림").filter(has_text=text)
    try:
        expect(toast).to_be_visible(timeout=timeout)
        return True
    except AssertionError:
        held = stack.rest(role, "GET", "/changes?since=2000-01-01T00:00:00Z&limit=1")["data"].get("held_back")
        if held and os.environ.get("KOORM_E2E_STRICT_NOTIFY") == "1":
            pytest.fail(f"알림 「{text}」 이 오지 않았다 — 바뀐 것 목록이 울타리에 걸렸다: {held}(올리기 관문의 일회 DB 에서는 실패다)")
        if held:
            warnings.warn(UserWarning(f"알림 「{text}」 을 재지 못했다 — 바뀐 것 목록이 울타리에 걸렸다: {held}"))
            return False
        expect(toast).to_be_visible(timeout=15_000)       # 울타리가 막 풀렸으면 다음 부르기(10초)에 온다
        return True
