# 캠페인 작업대(U3) — 만들기 → 런 목록 올리기 → run_key 로 리포트 반입(세션 「K 한 번에」 · 다른 내용은 거절) → 건강 · 분석(각도 표 · 구면 지도 · SVG 내려받기) → 설정 폼으로 무리 · 기준값 all(모든 파트) → 여유 · 자동 파이프라인 판정 → 묶음 · 부분충격 자리 지도 · 고치기 · 지우기(리포트는 남는다)
"""stcx · 후처리 예약은 돌지 않는다 — test_auto_pipeline 과 같이 backend_helper 가 잡 상태를 바꾼다. 화면 동작은 브라우저로만 잰다."""
import re

import pytest
from playwright.sync_api import expect

from conftest import DECK_A, SPHERE_REPORTS, UNIT_REPORT, blob_img_revoked, svg_download_button


@pytest.fixture()
def samples():
    if not all(p.is_file() for p in SPHERE_REPORTS):
        pytest.skip(f"낙하 리포트 표본이 없다 — {[str(p) for p in SPHERE_REPORTS]}")
    return SPHERE_REPORTS


def _tab(page, name: str) -> None:
    page.get_by_role("tablist", name="캠페인 작업대").get_by_role("tab", name=name).click()
    expect(page.get_by_role("tablist", name="캠페인 작업대").get_by_role("tab", name=name)).to_have_attribute("aria-selected", "true")


def test_campaign_workbench(open_as, stack, samples):
    tag = stack.tag
    name, project = f"E2E 캠페인 {tag}", f"E2E-CAMP-{tag}"
    run1, run2 = f"stcx:9{tag}:p0", f"stcx:9{tag}:p1"
    page = open_as("me")

    # 만들기 — 목록의 「새 캠페인」, 칸 검사(빈 이름)는 보내지 않고 말한다, 만들면 그 캠페인으로 들어간다
    page.goto("/campaigns")
    expect(page.get_by_role("heading", name="캠페인", exact=True)).to_be_visible()
    page.get_by_role("button", name="새 캠페인").click()
    dlg = page.get_by_role("dialog", name="새 캠페인")
    dlg.get_by_role("button", name="만들기").click()
    expect(dlg.get_by_role("alert")).to_contain_text("이름을 넣으십시오")
    dlg.get_by_label("이름 *").fill(name)
    dlg.get_by_label("과제", exact=True).fill(project)
    dlg.get_by_label("개발 단계").fill("dv2")
    dlg.get_by_role("button", name="만들기").click()
    expect(page.get_by_role("heading", name=name)).to_be_visible()
    cid = re.search(r"/campaigns/([0-9A-Z]{26})", page.url).group(1)

    # 런 목록 — CSV 를 미리 보고(런 2개) 올린다
    _tab(page, "반입")
    page.get_by_label(re.compile("매니페스트 내용")).fill(
        "run_key,doe,health.normal_termination,health.energy_ratio_max,provenance.wrapper_name\n"
        f"{run1},1,true,1.01,e2e\n{run2},2,,,\n")
    expect(page.get_by_role("status").filter(has_text="런 2개(CSV)")).to_be_visible()
    page.get_by_role("button", name=re.compile("런 목록 올리기")).click()
    expect(page.get_by_role("status").filter(has_text="런 목록을 올렸습니다")).to_contain_text("새로 2")
    expect(page.get_by_label("상태", exact=True)).to_contain_text("모두 (2)")

    # run_key 로 반입 — 세션 리포트 칸의 「K 한 번에」 에 캠페인 · 런 열쇠
    sid = stack.new_session("me", f"E2E 캠페인 반입 {tag}")
    page.goto(f"/sessions/{sid}?tab=reports")
    page.get_by_role("button", name="+ K 한 번에").click()
    page.get_by_role("group", name="리포트 한 번에 반입").get_by_label("리포트", exact=True).set_input_files(str(UNIT_REPORT))
    page.get_by_label("과제명", exact=True).fill(project)
    page.get_by_label("캠페인", exact=True).select_option(cid)
    page.get_by_label("런 열쇠", exact=True).fill(run1)
    page.get_by_role("button", name="반입", exact=True).click()
    expect(page.get_by_role("status").filter(has_text=f"캠페인 런 {run1} 의 리포트로 받았습니다")).to_be_visible(timeout=180_000)
    expect(page.get_by_text("낙하/충격 리포트 (1)")).to_be_visible()

    # 같은 런에 다른 내용 — 캠페인 반입 탭에서 내면 거절(409)이고 까닭이 런에 남는다(가진 리포트는 그대로)
    page.goto(f"/campaigns/{cid}?tab=intake")
    page.get_by_label("런 열쇠", exact=True).fill(run1)
    page.get_by_label("리포트 HTML").set_input_files(str(SPHERE_REPORTS[0]))
    page.get_by_role("button", name="반입", exact=True).click()
    refused = page.get_by_role("alert").filter(has_text="반입하지 못했습니다")
    expect(refused).to_contain_text("(409)")
    expect(refused).to_contain_text("이미 다른 내용의 리포트를 가졌습니다")
    row = page.get_by_role("table", name="적재 상태 표").get_by_role("row").filter(has_text=run1)
    expect(row).to_contain_text("거절")
    expect(row).to_contain_text("가진 것 sha256")
    rid = row.get_by_role("link").get_attribute("href").rsplit("/", 1)[1]

    # 건강 — 유효 1 / 전체 2(기다리는 런은 리포트 없음으로 빠진다)
    _tab(page, "건강")
    expect(page.get_by_role("status").filter(has_text="유효 1 / 전체 2")).to_be_visible()
    expect(page.get_by_role("table", name="런 건강 표").get_by_role("row").filter(has_text=run1)).to_contain_text("유효")

    # 분석 — 각도 표 · 구면 지도
    _tab(page, "분석")
    angles = page.get_by_role("table", name="각도 표")
    expect(angles.get_by_role("row").filter(has_text=run1)).to_contain_text("315.4")
    page.get_by_role("navigation", name="분석 보기").get_by_role("button", name="구면 지도").click()
    expect(page.get_by_role("img", name="구면 위험도 지도")).to_be_visible()
    blob_img_revoked(page, page.get_by_role("img", name="구면 위험도 지도"))     # 그린 뒤 바로 거둔다(사용자 결정 12-13 Q-a)
    # SVG 내려받기 단추 — 누를 때만 octet-stream 주소를 지어 받고 바로 거둔다 · 사람이 알아볼 파일 이름(캠페인 · 지도 종류 · 지표 — 사용자 결정
    # 12-13 Q2 · Q3)
    svg_download_button(page, page.get_by_role("button", name="SVG 내려받기"), f"E2E_캠페인_{tag}_구면위험도_peak_stress.svg")

    # 설정 — 무리 하나(최대 응력 파트 1 은 뺀다)와 기준값 all 을 폼에서(빈 값은 그 구역에 말하고 보내지 않는다) → 한 번에 저장.
    # all 은 무리를 정해도 모든 파트다(사용자 결정 12-04 「all 은 모든 파트」)
    _tab(page, "설정")
    grp = page.get_by_role("group", name=re.compile("^부품 무리"))
    grp.get_by_role("button", name="무리 더하기").click()
    grp.get_by_label("무리 키 1").fill("front")
    grp.get_by_label("파트 id(쉼표로)").fill("2, 3")
    crit = page.get_by_role("group", name=re.compile("^기준값"))
    crit.get_by_role("button", name="기준값 더하기").click()
    page.get_by_role("button", name=re.compile("설정 저장")).click()
    expect(crit.get_by_role("alert")).to_contain_text("기준값은 0 보다 큰 수")
    expect(page.get_by_role("alert").filter(has_text="고칠 것이 있어 보내지 않았습니다")).to_be_visible()
    crit.get_by_label("기준값(MPa)").fill("900")
    crit.get_by_label("출처 플랫폼").fill("e2e")
    page.get_by_role("button", name=re.compile("설정 저장")).click()
    expect(page.get_by_role("status").filter(has_text="한 번에 바꿨습니다")).to_contain_text("설정 2개 구역을 한 번에 바꿨습니다 — 부품 무리 · 기준값")

    # 여유 — 그 기준값으로, 무리 all 은 모든 파트(315.4 / 900 — 무리 front 의 값이 아니다)
    _tab(page, "분석")
    page.get_by_role("navigation", name="분석 보기").get_by_role("button", name="여유").click()
    margin = page.get_by_role("table", name="여유 표").get_by_role("row").filter(has_text="무리 all")
    expect(margin).to_contain_text("모든 파트")
    expect(margin).to_contain_text("315.4 MPa")
    expect(margin).to_contain_text("0.35")
    expect(margin).to_contain_text("900")
    expect(page.get_by_role("table", name="여유 표").get_by_role("row").filter(has_text="무리 front")).to_contain_text("기준 미지정")

    # 자동 파이프라인 — 개요의 링크로 이 캠페인을 판정 캠페인으로 골라 낸다 → 결과 봉투의 판정이 이 기준값
    src = f"E2E 캠페인 원천 {tag}"
    src_id = stack.new_session("me", src, (DECK_A,))
    stack.helper("set-subject", src_id, project, "dv2")
    _tab(page, "개요")
    page.get_by_role("link", name=re.compile("이 캠페인의 기준값으로 자동 파이프라인 판정")).click()
    expect(page.get_by_label(re.compile("③ 판정 캠페인"))).to_have_value(cid)
    page.get_by_label("세션 찾기").fill(src)
    picker = page.get_by_label("세션 고르기")
    expect(picker.locator("option", has_text=src)).to_have_count(1)
    picker.select_option(label=src)
    page.get_by_role("button", name="④ 확인").click()
    expect(page.get_by_role("status").filter(has_text="낼 수 있습니다")).to_be_visible()
    page.get_by_role("button", name="⑤ 제출").click()
    made = page.get_by_role("status").filter(has_text="새 실행을 만들었습니다")
    run_ref = made.get_by_role("button").inner_text().strip()
    stack.helper("auto", "stcx", run_ref, "4343")
    expect(page.get_by_text("sphere 리포트 반입을 기다립니다(Slurm 4343)").first).to_be_visible()
    stack.helper("auto", "pp", run_ref)
    stack.helper("auto", "done", run_ref, str(UNIT_REPORT))
    source = page.get_by_text(re.compile(rf"기준 출처 — DynaForge 캠페인 {re.escape(name)}"))
    expect(source).to_be_visible()
    detail = source.locator(f"xpath=ancestor::div[.//*[starts-with(normalize-space(), '실행 {run_ref}')]][1]")
    expect(detail.get_by_text("판정", exact=True).locator("xpath=following-sibling::*[1]")).to_have_text("통과")
    judged = detail.get_by_role("row").filter(has_text=f"캠페인 {name}")
    expect(judged).to_contain_text("900")
    expect(judged).to_contain_text("e2e")

    # 묶음 — 짓기(첫 판)
    page.goto(f"/campaigns/{cid}?tab=bundles")
    expect(page.get_by_text("이 캠페인을 담은 묶음이 없습니다")).to_be_visible()
    page.get_by_role("button", name="묶음 짓기").click()
    expect(page.get_by_role("status").filter(has_text=re.compile(r"판 1 — 숫자 \d+"))).to_be_visible()

    # 부분충격 자리 지도 — 자리 하나를 심는다(결과 없는 자리는 빈 원으로 그린다). 그림은 그린 뒤 거두고 SVG 내려받기 단추는 사람이 알아볼 이름으로
    # (사용자 결정 12-13 Q-a · Q2 · Q3 — 지표를 고르지 않으면 가장 큰 기준 대비 비 max_ratio 로 칠한다)
    stack.rest("me", "PUT", f"/campaigns/{cid}/sites", json_body={"sites": [{"site_id": "S1", "face": "TOP", "x_mm": 10.0, "y_mm": 5.0}]})
    _tab(page, "분석")
    page.get_by_role("navigation", name="분석 보기").get_by_role("button", name="부분충격 자리").click()
    blob_img_revoked(page, page.get_by_role("img", name="부분충격 자리 지도"))
    svg_download_button(page, page.get_by_role("button", name="SVG 내려받기"), f"E2E_캠페인_{tag}_부분충격자리_max_ratio.svg")

    # 고치기 — 바뀐 칸만
    _tab(page, "개요")
    page.get_by_role("button", name="고치기").click()
    edit = page.get_by_role("dialog", name="캠페인 고치기")
    edit.get_by_label("해석 방법").fill("전각도 낙하")
    edit.get_by_role("button", name="저장").click()
    expect(page.get_by_role("status").filter(has_text="고쳤습니다")).to_contain_text("analysis_method")
    expect(page.get_by_text("전각도 낙하", exact=True)).to_be_visible()

    # 지우기 — 확인 창이 리포트는 남는다고 말하고, 지운 뒤 리포트는 그대로 열린다(캠페인 런 칸은 없다)
    page.get_by_role("button", name="지우기").click()
    confirm = page.get_by_role("dialog", name="캠페인 지우기")
    expect(confirm).to_contain_text("리포트 · 세션 · 파일은 그대로 남고")
    confirm.get_by_role("button", name="지우기").click()
    expect(page).to_have_url(re.compile(r"/campaigns$"))
    expect(page.get_by_role("link", name=name)).to_have_count(0)
    page.goto(f"/reports/{rid}")
    expect(page.get_by_role("tablist", name="리포트 보기")).to_be_visible()
    expect(page.get_by_role("region", name="캠페인 런")).to_have_count(0)
