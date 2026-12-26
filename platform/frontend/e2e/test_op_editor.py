# 업무 op 편집기 — 오퍼레이션 목록 「이 세션에서 돌리기」 → 예제가 채워진 키를 아는 편집기 → 세션 파일 · 파트 · 키 고르기(키보드만) → 모르는 키 경고(막지 않는다) → 서버 검사 → 실행 → 잡 끝남 → 다시 돌리기
import re

from playwright.sync_api import expect

from conftest import DECK_A, job_link

# CodeMirror 는 고르기 목록이 열린 뒤 75ms(interactionDelay) 동안 키를 목록에 주지 않는다 — 사람이 목록을 보기 전에 누른 키가 목록으로 가지
# 않게 하는 편집기 규칙이다. 그래서 목록이 보인 뒤 그보다 조금 더 기다렸다 고른다(기다리는 까닭이 정해진 값)
CM_INTERACTION_MS = 150


def _option(page, option: str):
    """편집기의 고르기 목록 안에서만 찾는다 — 「덱 비교」 의 고르기 칸에도 같은 파일 이름이 있다"""
    return page.get_by_role("listbox").get_by_role("option", name=re.compile(option))


def _choose(page, option: str, key: str = "Enter") -> None:
    expect(_option(page, option)).to_be_visible()
    page.wait_for_timeout(CM_INTERACTION_MS)
    page.keyboard.press(key)


def test_op_editor(open_as, stack):
    name = f"E2E 편집기 {stack.tag}"
    sid = stack.new_session("me", name, decks=(DECK_A,))
    page = open_as("me")

    # 카탈로그 → 세션 고르기 → 「이 세션에서 돌리기」 — 실행 폼이 예제로 채워진 채 열린다(예제 노트와 함께)
    page.goto("/operations")
    page.get_by_role("button", name=re.compile(r"^boundary —")).click()
    here = page.get_by_role("dialog").get_by_role("group", name="이 세션에서 돌리기")
    here.get_by_label("세션 고르기").select_option(label=name)
    here.get_by_role("button", name="이 세션에서 돌리기").click()
    expect(page).to_have_url(re.compile(rf"/sessions/{sid}\?op=boundary$"))
    expect(page.get_by_label("예제 노트")).to_contain_text("boundary_partial.yaml")
    editor = page.get_by_role("textbox", name=re.compile(r"^config\*"))
    expect(editor).to_contain_text("model: mesh.k")
    expect(editor).to_contain_text("direction: [0, 0, -1]")         # 스칼라 목록은 한 줄(플랫폼 설정 꼴)

    # 예제를 이 세션에 맞게 — 값 자리에서 세션 파일 · 덱의 파트를 고른다(Ctrl+Space · Enter — 키보드만)
    editor.click()
    page.keyboard.press("ControlOrMeta+a")
    page.keyboard.insert_text("model: \noutput: e2e_bc.k\nboundaries:\n  - part: \n    dof: z\n    select: all\n")
    page.keyboard.press("ControlOrMeta+Home")
    page.keyboard.press("End")
    page.keyboard.press("Control+Space")
    _choose(page, r"^e2e_deck_a\.k")
    for _ in range(3):
        page.keyboard.press("ArrowDown")
    page.keyboard.press("End")
    page.keyboard.press("Control+Space")
    expect(_option(page, r"^1BATTERY_PACK")).to_be_visible()      # 덱 A 의 파트 1 · 2 · 3
    page.keyboard.type("2")
    _choose(page, r"^2CAMERA_BRACKET")

    # 키 자리 — 글자를 치면 열리고 Tab 으로 고른다. 참거짓 키는 값 고르기가 이어 열린다
    page.keyboard.press("ControlOrMeta+End")
    page.keyboard.type("fl")
    _choose(page, r"^flatten_includes", "Tab")
    expect(_option(page, r"^false")).to_be_visible()
    page.keyboard.type("tr")
    _choose(page, r"^true")

    # 모르는 키 — 경고(바이너리 D12 와 같은 글)일 뿐 내는 것은 막지 않는다. 서버 검사는 통과
    page.keyboard.press("Enter")
    page.keyboard.insert_text("frction: 0.2")
    expect(editor).to_contain_text("model: e2e_deck_a.k")
    expect(editor).to_contain_text("part: 2")
    expect(editor).to_contain_text("flatten_includes: true")
    expect(page.get_by_role("list", name="config 편집기 진단")).to_have_text(re.compile(r"경고 8번째 줄 — 모르는 키 frction"))
    status = page.get_by_role("status", name="서버 검사")
    expect(status).to_contain_text("서버 검사 — 통과 · 편집기 경고 1건")
    run = page.get_by_role("button", name="실행", exact=True)
    expect(run).to_be_enabled()
    run.click()
    job = page.get_by_role("listitem").filter(has=job_link(page, "boundary"))
    expect(job).to_contain_text("성공", timeout=60_000)
    args = stack.rest("me", "GET", f"/sessions/{sid}/jobs")["data"]["items"][0]["args"]
    assert args == {"config": {"model": "e2e_deck_a.k", "output": "e2e_bc.k", "boundaries": [{"part": 2, "dof": "z", "select": "all"}],
                               "flatten_includes": True, "frction": 0.2}}, args

    # 다시 돌리기 — 작업 화면에서 같은 인자로 편집기가 채워진다
    job_link(job, "boundary").click()
    page.get_by_role("button", name=re.compile("다시 돌리기")).click()
    expect(page).to_have_url(re.compile(rf"/sessions/{sid}\?op=boundary$"))
    expect(page.get_by_text(re.compile(r"다시 돌리기 — 작업 \w+ 의 인자를 채웠습니다")).last).to_be_visible()
    expect(page.get_by_role("textbox", name=re.compile(r"^config\*"))).to_contain_text("frction: 0.2")

    # 서버가 거절하는 것만 막는다 — 필수 인자가 빈 info 는 실행이 막히고, 파일을 고르면 풀린다
    page.get_by_label("오퍼레이션 고르기").select_option("info")
    expect(page).to_have_url(re.compile(rf"/sessions/{sid}\?op=info&tab=run$"))
    expect(status).to_contain_text("표시한 칸을 채우면 서버가 미리 검사합니다")      # 아직 손대지 않았다 — 오류가 아니라 할 일로 보인다
    expect(run).to_be_disabled()
    page.get_by_label(re.compile(r"^mesh_file\*?\s*—")).select_option("e2e_deck_a.k")
    expect(status).to_contain_text("서버 검사 — 통과")
    expect(run).to_be_enabled()

    # 일부만 채우면 빠진 칸을 이름으로 말한다
    page.get_by_label("오퍼레이션 고르기").select_option("map")
    expect(page).to_have_url(re.compile(rf"/sessions/{sid}\?op=map&tab=run$"))
    page.get_by_label(re.compile(r"^bent_mesh\*?\s*—")).select_option("e2e_deck_a.k")
    expect(status).to_contain_text("서버 검사 — 오류")
    expect(status).to_contain_text("flat_mesh 칸이 비었습니다")
    expect(run).to_be_disabled()
