# 업무 해석 온톨로지 찾기(U5) — 꾸러미를 실은 리포트 하나(심기) → 같은 그룹 동료가 리포트 찾기에서 「해석 온톨로지 찾기」 → 파트 판정(판정 거르기 · 리포트로) → 하중 경로(차례) · 다른 그룹은 못 본다
import collections
import json
import re
from pathlib import Path

from playwright.sync_api import expect

PKG = Path(__file__).resolve().parents[2] / "backend" / "tests" / "fixtures" / "cae_package_v14_min.json"


def test_cae_find_across_reports(open_as, stack):
    objs = json.loads(PKG.read_text(encoding="utf-8"))["objects"]
    n = collections.Counter(o["type"] for o in objs)
    crit = sum(1 for o in objs if o["type"] == "cae_part" and o["properties"].get("severity") == "CRITICAL")
    project = f"E2E-CAE-{stack.tag}"
    sid = stack.new_session("me", f"E2E 해석 {stack.tag}")
    rid = stack.seed_cae(sid, project)

    page = open_as("peer")                       # 같은 그룹 — 그 세션을 읽을 수 있다
    page.goto("/reports")
    page.get_by_role("link", name="해석 온톨로지 찾기").click()
    expect(page).to_have_url(re.compile(r"/reports/cae$"))
    page.get_by_label("과제").fill(project)
    expect(page.get_by_text(f"파트 판정 {n['cae_part']}건")).to_be_visible()
    page.get_by_label("판정(이 판정 이상)").select_option(label="위험 이상")
    expect(page.get_by_text(f"파트 판정 {crit}건")).to_be_visible()
    expect(page).to_have_url(re.compile(r"[?&]sev=CRITICAL"))
    rows = page.get_by_role("table").get_by_role("row")
    expect(rows).to_have_count(crit + 1)                          # 머리 줄 + 위험만
    expect(page.get_by_role("table").get_by_text("경고", exact=True)).to_have_count(0)

    page.get_by_role("tab", name="하중 경로").click()
    expect(page).to_have_url(re.compile(r"tab=paths"))
    expect(page).not_to_have_url(re.compile(r"sev="))              # 탭을 바꾸면 그 탭의 칸만(과제는 남는다)
    expect(page.get_by_text(f"하중 경로 {n['cae_load_path']}건")).to_be_visible()
    page.get_by_label("차례(큰 것부터)").select_option(label="최대 힘")
    expect(page).to_have_url(re.compile(r"sort=peak_force_max"))
    page.get_by_role("table").get_by_role("link").first.click()
    expect(page).to_have_url(re.compile(rf"/reports/{rid}$"))

    other = open_as("submit")                    # 다른 그룹 — 그 리포트를 못 읽으니 없다
    other.goto(f"/reports/cae?project={project}")
    expect(other.get_by_text("걸리는 것이 없습니다")).to_be_visible()
