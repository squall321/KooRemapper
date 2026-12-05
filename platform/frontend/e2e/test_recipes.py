# 업무 레시피(U5) — 새 레시피 올리기(자기 시험 → 후보) → 관문 미통과 → 내 세션의 리포트로 돌리기(격리 샌드박스 잡) → 평가 → 등록 → 남도 찾고 돌린다(내리기 · 등록 단추는 없다) → 내리기 → 찾기에서 빠지고 이름으로는 경고
import re

from playwright.sync_api import expect

from conftest import SPHERE_REPORTS
from harness import FRONT


def test_recipe_lifecycle(open_as, stack):
    name = f"e2e_{stack.tag}_cases"
    session = f"E2E 레시피 {stack.tag}"
    sid = stack.new_session("me", session)
    stack.rest("me", "POST", f"/sessions/{sid}/reports", files={"file": (SPHERE_REPORTS[0].name, SPHERE_REPORTS[0].read_bytes())})
    page = open_as("me")

    # 올리기 — 시작 코드(run + test_*) 그대로, 이름 · 제목만. 자기 시험을 통과해 후보가 된다
    page.goto("/recipes")
    page.get_by_role("button", name="새 레시피 올리기").click()
    page.get_by_label("이름 *").fill(name)
    page.get_by_label("제목", exact=True).fill("케이스 수 세기")
    page.get_by_label("태그(쉼표로)").fill("e2e, count")
    page.get_by_role("button", name=re.compile("올리기\\(검사")).click()
    expect(page).to_have_url(re.compile(rf"/recipes/{name}\?proposed=1$"), timeout=60_000)
    expect(page.get_by_role("status").filter(has_text="후보가 됐습니다")).to_be_visible()
    expect(page.get_by_role("heading", name=f"레시피 {name}")).to_be_visible()

    # 실행 · 평가 전에는 등록 관문이 막는다(서버 글 그대로)
    page.get_by_role("button", name="등록(관문)").click()
    expect(page.get_by_role("alert").filter(has_text="등록 관문 미통과")).to_be_visible()

    # 돌리기 — 내 세션 · 그 세션의 리포트 하나 · 인자 {} → 샌드박스 잡이 끝나면 결과가 나온다(주소 ?run=)
    page.get_by_label("세션 고르기").select_option(label=session)
    reports = page.get_by_role("group", name=re.compile("^리포트"))
    reports.get_by_role("checkbox").first.check()
    page.get_by_role("button", name="돌리기", exact=True).click()
    expect(page).to_have_url(re.compile(r"[?&]run=[0-9A-Z]{26}"))
    expect(page.get_by_label("레시피 결과")).to_contain_text('"n_cases"', timeout=120_000)

    # 평가 — 쓸모 있었다 + 20자 이상 → 등록 근거. 내 실행 목록에 표지
    page.get_by_label(re.compile("^까닭")).fill("시험 리포트의 케이스 수를 한 번에 세어 반입이 맞는지 바로 확인했다")
    page.get_by_role("button", name="평가 남기기").click()
    expect(page.get_by_role("status").filter(has_text="등록 근거로 셉니다")).to_be_visible()
    expect(page.get_by_text("쓸모 있음").first).to_be_visible()

    # 등록 — 관문을 넘어 바로 모두가 찾고 돌린다
    page.get_by_role("button", name="등록(관문)").click()
    expect(page.get_by_role("status").filter(has_text="v1 을 등록했습니다")).to_be_visible()
    expect(page.get_by_text("등록 v1").first).to_be_visible()

    # 남(같은 그룹 동료) — 찾고 돌릴 수 있지만 등록 · 내리기 단추는 없다(올린 사람 · 관리자만 — 서버와 같은 자리)
    peer = open_as("peer")
    peer.goto(f"/recipes?q={name}")
    expect(peer.get_by_role("link", name=name)).to_be_visible()
    peer.get_by_role("link", name=name).click()
    expect(peer.get_by_role("button", name="돌리기", exact=True)).to_be_visible()
    expect(peer.get_by_role("button", name="레시피 내리기")).to_have_count(0)
    expect(peer.get_by_role("button", name="등록(관문)")).to_have_count(0)

    # 동료가 내 레시피에 새 후보 v2 를 올린다 — 동료는 보고 돌리되 등록은 주인이 한다(사용자 결정 12-04 「보기 · 돌리기는 둘, 등록은 주인」)
    code = ('def run(reports, params):\n    return {"reports": [{"report": rep.id, "n_cases": len(rep.cases), "v": 2} for rep in reports]}\n\n\n'
            'def test_v2():\n    import recipe_kit\n    rep = recipe_kit.make_report(kind="sphere", cases=[{"case_key": "a"}])\n'
            '    assert run([rep], {})["reports"][0] == {"report": rep.id, "n_cases": 1, "v": 2}\n')   # 앞 판(v1) 시험도 함께 통과해야 후보
    got = stack.rest("peer", "POST", "/recipes/propose", json_body={"name": name, "code": code, "meta": {"title": "동료 후보"}})["data"]
    assert (got["version"], got["status"]) == (2, "candidate"), got
    peer.reload()
    v2 = peer.get_by_role("listitem").filter(has=peer.get_by_role("button", name=re.compile(r"^v2")))
    expect(v2.get_by_text("내가 올린 판")).to_be_visible()
    expect(peer.get_by_label("판", exact=True).locator("option", has_text="v2")).to_have_count(1)     # 동료도 돌린다
    expect(peer.get_by_text("레시피 주인 · 시스템 관리자가 등록합니다")).to_be_visible()
    expect(peer.get_by_role("button", name="등록(관문)")).to_have_count(0)
    page.reload()
    expect(page.get_by_label("등록할 후보 판").locator("option", has_text="v2")).to_have_count(1)        # 주인은 등록 단추에 v2

    # 시스템 관리자는 이 레시피의 모든 실행을 본다(누가 돌렸는지와 함께 · 사용자 결정 12-04 「관리자는 모두」) — 동료의 실행 목록은 비었다
    expect(peer.get_by_text("내 실행 0개")).to_be_visible()
    admin = open_as("admin")
    admin.goto(f"/recipes/{name}")
    expect(admin.get_by_text("모든 실행(시스템 관리자) 1개")).to_be_visible()
    expect(admin.get_by_text(re.compile(r"돌린 사람 e2e_me_"))).to_be_visible()

    # 내리기 — 까닭 · 확인 창 → 경고. 찾기에서는 빠진다
    page.get_by_label("내리는 까닭").fill("e2e 시험이 끝났다")
    page.get_by_role("button", name="레시피 내리기").click()
    page.get_by_role("dialog").get_by_role("button", name="내리기").click()
    expect(page.get_by_role("alert").filter(has_text="내린 레시피입니다")).to_be_visible()
    page.goto(f"/recipes?q={name}")
    expect(page.get_by_text("걸리는 레시피가 없습니다")).to_be_visible()


def test_a_candidate_on_a_seed_recipe_says_the_system_admin_registers(open_as, stack):
    """씨앗 레시피(git — 주인 없음)에 올린 후보는 시스템 관리자가 등록한다 — 상세 화면이 없는 「레시피 주인」 을 말하지 않는다(사용자 결정 12-05
    「그대로」 · 확인 2-5). 임시 API 는 씨앗을 넣지 않아(--lifespan off) 하니스가 넣는다. 씨앗 자기 코드를 그대로 올리면 앞 판 호환 시험까지
    지나 후보가 된다 — 판은 뒷정리가 지운다(레시피째 지워지지 않는다)."""
    seed = "angles_over_threshold"
    stack.helper("seed-recipes")
    code = (FRONT.parents[1] / "platform" / "recipes" / seed / "recipe.py").read_text(encoding="utf-8")
    got = stack.rest("peer", "POST", "/recipes/propose", json_body={"name": seed, "code": code, "meta": {"title": "e2e 씨앗 후보"}})["data"]
    assert got["status"] == "candidate" and got["version"] >= 2, got           # v1 이면 씨앗이 아니라 새 레시피를 만든 것이다
    peer = open_as("peer")
    peer.goto(f"/recipes/{seed}")
    expect(peer.get_by_role("heading", name=f"레시피 {seed}")).to_be_visible()
    expect(peer.get_by_text(f"v{got['version']} 은 시스템 관리자가 등록합니다(씨앗 레시피라 주인이 없습니다)")).to_be_visible()
    expect(peer.get_by_text("레시피 주인 · 시스템 관리자가 등록합니다")).to_have_count(0)
    expect(peer.get_by_role("button", name="등록(관문)")).to_have_count(0)
