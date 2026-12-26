# 업무 deck_ops — 세션 만들기 → 덱 올리기 → 실행 칸에서 info → 끝남 알림 → 작업 화면(로그 · 산출) → section 산출(그림 보기 · 받기 · 모두 받기 zip) · 전체 작업 목록
import json
import re
import zipfile

from playwright.sync_api import expect

from conftest import DECK_A, blob_img_revoked, expect_toast, job_link, open_tab, session_id_from


def _run_op(page, op: str, fields: dict[str, tuple[str, str]]) -> None:
    """실행 칸에서 오퍼레이션을 고르고 칸을 채워 실행한다 — fields: 인자 이름 → ('select' | 'fill', 값)."""
    open_tab(page, "실행")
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
    # 개요 — 올리면 그 자리에서 덱의 요지가 나온다(파트 셋 · 돌릴 준비)
    expect(page.get_by_text("해석 설정이 없는 모델입니다.")).to_be_visible(timeout=60_000)
    expect(page.get_by_role("definition").filter(has_text="34.5 g").first).to_be_visible()
    open_tab(page, "파일")
    row = page.get_by_role("listitem").filter(has_text="e2e_deck_a.k")
    expect(row).to_contain_text("요소 20")
    row.get_by_role("button", name="e2e_deck_a.k 자세히").click()
    expect(row).to_contain_text("노드 78 · 요소 20 · 파트 3")
    expect(page.get_by_text("파일 (1)")).to_be_visible()

    # info — 실행 칸에서. 끝남은 작업 이력이 보이고, 알림(바뀐 것 목록)이 토스트로 알린다 — 토스트의 「작업 보기」 로 작업 화면에
    _run_op(page, "info", {"mesh_file": ("select", "e2e_deck_a.k")})
    info = page.get_by_role("listitem").filter(has=job_link(page, "info"))
    expect(info).to_contain_text("성공", timeout=60_000)
    if expect_toast(page, stack, "me", "작업 성공 — info"):
        page.get_by_label("알림").filter(has_text="작업 성공 — info").get_by_role("link", name=re.compile("작업 보기")).click()
    else:
        job_link(info, "info").click()
    expect(page).to_have_url(re.compile(r"/jobs/[0-9A-Z]+$"))
    expect(page.get_by_role("heading", name="노드·요소·파트 등 모델 정보 조회", exact=True)).to_be_visible()
    expect(page.get_by_text("성공", exact=True).first).to_be_visible()
    expect(page.get_by_text("이 작업은 산출 파일을 남기지 않았습니다")).to_be_visible()
    expect(page.get_by_label(re.compile("작업 로그")).first).to_contain_text("Nodes:")

    # section — 산출이 있는 작업: 그림 보기 · 파일 받기 · 모두 받기(zip)
    page.goto(f"/sessions/{sid}")
    _run_op(page, "section", {"model": ("select", "e2e_deck_a.k"), "output": ("fill", "cut")})
    jobs = page.get_by_role("listitem").filter(has=job_link(page, "section"))
    expect(jobs).to_contain_text("성공", timeout=60_000)
    svg = jobs.get_by_role("button", name=re.compile(r"cut_section\.svg"))
    expect(svg).to_be_visible()
    jobs.get_by_role("button", name="그림 보기").click()
    expect(jobs.get_by_role("img", name="단면 그림")).to_be_visible()
    # 그림 blob 은 그린 뒤 바로 거둔다(사용자 결정 12-13 Q-a) — 닫았다 다시 열면 새 blob 으로 다시 그린다(거둔 주소를 다시 쓰지 않는다)
    first = blob_img_revoked(page, jobs.get_by_role("img", name="단면 그림"))
    jobs.get_by_role("button", name="닫기").click()
    expect(jobs.get_by_role("img", name="단면 그림")).to_have_count(0)
    jobs.get_by_role("button", name="그림 보기").click()
    assert blob_img_revoked(page, jobs.get_by_role("img", name="단면 그림")) != first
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
    jid = job_link(jobs, "section").first.get_attribute("href").rsplit("/", 1)[1]
    want = sorted(f["filename"] for f in stack.rest("me", "GET", f"/jobs/{jid}/outputs")["data"])
    with zipfile.ZipFile(dl.value.path()) as z:
        assert sorted(z.namelist()) == want and z.testzip() is None, (z.namelist(), want)

    # 덱 내려받기(파일 칸)
    open_tab(page, "파일")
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

    # 받기 틀은 문서에 붙기 전에 sandbox 를 건다(보안 검토 R6) — /dl 이 inline HTML(스크립트 · 실패 글)을 내도 틀 안 스크립트는 돌지 않고, 실패 글은
    # 같은 원천이라 읽힌다. 받기 길의 응답을 그런 HTML 로 바꿔 잰다(지금 /dl 은 첨부 · zip · 이스케이프한 오류 HTML 뿐 — 나중에 inline 응답이 생겨도
    # 같은지). sandbox 를 붙인 뒤에 걸면 첫 이동에 안 걸려 스크립트가 돈다(콘솔 검토 10차 T1 — 크로미움 · 파이어폭스 잼)
    inline = re.compile(r".*/api/v1/dl/[^/]+$")
    page.route(inline, lambda route: route.fulfill(status=404, content_type="text/html; charset=utf-8", body=(
        '<!doctype html><meta charset="utf-8"><p id="dl-error">e2e 틀 안 실패 글</p>'
        '<script>parent.document.body.setAttribute("data-e2e-dl-script", "1")</script>')))
    page.get_by_role("button", name="e2e_deck_a.k 내려받기").click()
    expect(page.get_by_role("alert").filter(has_text="내려받기가 실패했습니다 — e2e 틀 안 실패 글")).to_be_visible()
    assert page.evaluate("document.body.hasAttribute('data-e2e-dl-script')") is False, "받기 틀 안 스크립트가 돌았다 — sandbox 가 첫 이동에 안 걸렸다"
    page.unroute(inline)

    # 전체 작업 목록 — 두 작업이 세션 이름과 함께
    page.get_by_role("link", name="작업 목록").first.click()
    expect(page).to_have_url(re.compile(r"/jobs$"))
    table = page.get_by_role("main")
    expect(job_link(table, "info").first).to_be_visible()
    expect(job_link(table, "section").first).to_be_visible()
    expect(table.get_by_text(name).first).to_be_visible()
