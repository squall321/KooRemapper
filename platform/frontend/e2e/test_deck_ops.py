# 업무 deck_ops — 세션 만들기 → 덱 올리기 → 실행 칸에서 info → 끝남 알림 → 작업 화면(로그 · 산출) → section 산출(그림 보기 · 받기 · 모두 받기 zip) · 전체 작업 목록
import json
import re
import zipfile

from playwright.sync_api import expect

from conftest import DECK_A, expect_toast, session_id_from


def _run_op(page, op: str, fields: dict[str, tuple[str, str]]) -> None:
    """실행 칸에서 오퍼레이션을 고르고 칸을 채워 실행한다 — fields: 인자 이름 → ('select' | 'fill', 값)."""
    page.get_by_label("오퍼레이션 고르기").select_option(op)
    for name, (how, value) in fields.items():
        box = page.get_by_label(re.compile(rf"^{re.escape(name)}\*?\s*—"))
        box.select_option(value) if how == "select" else box.fill(value)
    page.get_by_role("button", name="실행", exact=True).click()


def test_deck_ops(open_as, stack):
    page = open_as("me")
    name = f"E2E 덱 작업 {stack.tag}"
    page.goto("/sessions")
    page.get_by_role("button", name="새 세션").click()
    page.get_by_label("세션 이름").fill(name)
    page.get_by_role("button", name="만들기").click()
    expect(page.get_by_role("heading", name=name)).to_be_visible()
    sid = session_id_from(page)

    # 덱 올리기 — 「업로드」 의 파일 고르기 창
    with page.expect_file_chooser() as fc:
        page.get_by_role("button", name="업로드", exact=True).click()
    fc.value.set_files(str(DECK_A))
    row = page.get_by_role("listitem").filter(has_text="e2e_deck_a.k")
    expect(row).to_contain_text("78N/20E")
    expect(page.get_by_text("파일 (1)")).to_be_visible()

    # info — 실행 칸에서. 끝남은 작업 이력이 보이고, 알림(바뀐 것 목록)이 토스트로 알린다 — 토스트의 「작업 보기」 로 작업 화면에
    _run_op(page, "info", {"mesh_file": ("select", "e2e_deck_a.k")})
    info = page.get_by_role("listitem").filter(has=page.get_by_role("link", name="info", exact=True))
    expect(info).to_contain_text("성공", timeout=60_000)
    if expect_toast(page, stack, "me", "작업 성공 — info"):
        page.get_by_label("알림").filter(has_text="작업 성공 — info").get_by_role("link", name=re.compile("작업 보기")).click()
    else:
        info.get_by_role("link", name="info", exact=True).click()
    expect(page).to_have_url(re.compile(r"/jobs/[0-9A-Z]+$"))
    expect(page.get_by_role("heading", name="info 작업")).to_be_visible()
    expect(page.get_by_text("성공", exact=True).first).to_be_visible()
    expect(page.get_by_text("이 작업은 산출 파일을 남기지 않았습니다")).to_be_visible()
    expect(page.get_by_label(re.compile("작업 로그")).first).to_contain_text("Nodes:")

    # section — 산출이 있는 작업: 그림 보기 · 파일 받기 · 모두 받기(zip)
    page.goto(f"/sessions/{sid}")
    _run_op(page, "section", {"model": ("select", "e2e_deck_a.k"), "output": ("fill", "cut")})
    jobs = page.get_by_role("listitem").filter(has=page.get_by_role("link", name="section", exact=True))
    expect(jobs).to_contain_text("성공", timeout=60_000)
    svg = jobs.get_by_role("button", name=re.compile(r"cut_section\.svg"))
    expect(svg).to_be_visible()
    jobs.get_by_role("button", name="그림 보기").click()
    expect(jobs.get_by_role("img", name="단면 그림")).to_be_visible()
    with page.expect_download() as dl:
        svg.click()
    assert dl.value.failure() is None
    assert dl.value.suggested_filename == "cut_section.svg"
    assert dl.value.path().stat().st_size > 100
    with page.expect_download() as dl:
        jobs.get_by_role("button", name=re.compile(r"출력 모두 받기")).click()
    assert dl.value.failure() is None, dl.value.failure()
    assert dl.value.suggested_filename.endswith(".zip")
    # zip 안 파일이 작업 산출 목록과 같다(이름 그대로 · 빠진 파일 없음)
    jid = jobs.get_by_role("link", name="section", exact=True).first.get_attribute("href").rsplit("/", 1)[1]
    want = sorted(f["filename"] for f in stack.rest("me", "GET", f"/jobs/{jid}/outputs")["data"])
    with zipfile.ZipFile(dl.value.path()) as z:
        assert sorted(z.namelist()) == want and z.testzip() is None, (z.namelist(), want)

    # 덱 내려받기(파일 칸)
    with page.expect_download() as dl:
        page.get_by_role("button", name="e2e_deck_a.k 내려받기").click()
    assert dl.value.failure() is None
    assert dl.value.suggested_filename == "e2e_deck_a.k"
    assert dl.value.path().read_bytes() == DECK_A.read_bytes()

    # 받기 자체가 실패하면(쓸 수 없는 주소) 화면이 서버 글을 말한다 — 발급 응답의 주소를 망가뜨려 진짜 서버 실패를 낸다(검토 12-04)
    def broken(route):
        res = route.fetch()
        body = res.json()
        body["data"]["path"] += "x"
        route.fulfill(response=res, body=json.dumps(body))
    page.route(re.compile(r".*/api/v1/sessions/[^/]+/files/\d+/link$"), broken)
    page.get_by_role("button", name="e2e_deck_a.k 내려받기").click()
    expect(page.get_by_role("alert").filter(has_text="내려받기가 실패했습니다 — 내려받기 주소를 읽을 수 없습니다")).to_be_visible()
    page.unroute(re.compile(r".*/api/v1/sessions/[^/]+/files/\d+/link$"))

    # 전체 작업 목록 — 두 작업이 세션 이름과 함께
    page.get_by_role("link", name="작업 목록").first.click()
    expect(page).to_have_url(re.compile(r"/jobs$"))
    table = page.get_by_role("main")
    expect(table.get_by_role("link", name="info", exact=True).first).to_be_visible()
    expect(table.get_by_role("link", name="section", exact=True).first).to_be_visible()
    expect(table.get_by_text(name).first).to_be_visible()
