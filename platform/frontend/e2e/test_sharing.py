# 같은 그룹 공유 — 주인이 공개 범위를 「같은 그룹」 으로 바꾸면 같은 그룹 동료는 읽기 전용으로 보고(실행 · 올리기 · 지우기 없음) 파일을 내 세션으로 가져가고, 다른 그룹은 못 본다
import re

from playwright.sync_api import expect

from conftest import DECK_A, open_tab


def test_shared_session_is_read_only_for_the_same_group(open_as, stack):
    name = f"E2E 공유 {stack.tag}"
    sid = stack.new_session("me", name, (DECK_A,), visibility="private")
    mine = f"E2E 동료 세션 {stack.tag}"
    stack.new_session("peer", mine)

    # 주인 — 공개 범위를 같은 그룹으로
    owner = open_as("me")
    owner.goto(f"/sessions/{sid}")
    owner.get_by_label("공개 범위").select_option(label="같은 그룹")
    expect(owner.get_by_text(f"그룹 「e2e-{stack.tag}」 사람이 보고 가져갈 수 있습니다")).to_be_visible()

    # 같은 그룹 동료 — 「공유받은 세션」 거르기에 보이고, 열면 읽기 전용
    peer = open_as("peer")
    peer.goto("/sessions")
    peer.get_by_role("radio", name="공유받은 세션").click()
    card = peer.get_by_role("link").filter(has_text=name)
    expect(card).to_contain_text("공유받음")
    card.click()
    expect(peer.get_by_role("heading", name=name)).to_be_visible()
    expect(peer.get_by_text(re.compile(r"공유받은 세션 — 주인 E2E 나"))).to_be_visible()
    open_tab(peer, "작업")
    expect(peer.get_by_text("아직 실행한 작업이 없습니다")).to_be_visible()
    open_tab(peer, "파일")
    expect(peer.get_by_role("button", name="e2e_deck_a.k 내려받기")).to_be_visible()
    for gone in ("업로드", "e2e_deck_a.k 삭제", "실행"):
        expect(peer.get_by_role("button", name=gone, exact=True)).to_have_count(0)
    expect(peer.get_by_text("오퍼레이션 실행", exact=True)).to_have_count(0)    # 실행 칸 머리(안내 글 속 같은 말은 아니다)
    expect(peer.get_by_label("공개 범위")).to_have_count(0)

    # 파일은 내 세션으로 가져간다
    row = peer.get_by_role("listitem").filter(has_text="e2e_deck_a.k")     # 「덱 비교」 에도 세션 고르기가 있다 — 파일 줄의 것을 고른다
    row.get_by_role("button", name="e2e_deck_a.k 내 세션으로 가져오기").click()
    row.get_by_label("세션 고르기").select_option(label=mine)
    row.get_by_role("button", name="가져오기", exact=True).click()
    expect(peer.get_by_text(f"1개를 {mine} 로 가져왔습니다.")).to_be_visible()
    peer.get_by_role("status").get_by_role("link", name=mine).click()
    open_tab(peer, "파일")
    expect(peer.get_by_role("listitem").filter(has_text="e2e_deck_a.k")).to_contain_text("요소 20")

    # 다른 그룹 — 목록에 없고 주소로 가도 「찾을 수 없습니다」
    other = open_as("submit")
    other.goto("/sessions?scope=shared")
    expect(other.get_by_role("link").filter(has_text=name)).to_have_count(0)
    other.goto(f"/sessions/{sid}")
    expect(other.get_by_text("세션을 찾을 수 없습니다")).to_be_visible()
