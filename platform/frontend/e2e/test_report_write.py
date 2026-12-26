# 업무 리포트 쓰기 칸(U5) — 「K 한 번에」 의 반입 칸(이름표 · 종류 · 단계 · 설계안 · DOE · 초점) → 메타 편집기의 이름표 · DOE → DataHub 등재 칸(설계안 · DOE · 단위계 · 제목) → 렌더 결과 · CAD 묶음 붙이기 → 덱 파트 제목 바꾸기, 같은 그룹 동료에게는 쓰는 칸이 없다
import hashlib
import io
import json
import re
import zipfile

from playwright.sync_api import expect

from conftest import DECK_A, SPHERE_REPORTS, open_tab

PNG = b"\x89PNG\r\n\x1a\n" + b"e2e" * 40


def _render_zip(report_id: str, case_key: str) -> bytes:
    """SceneForge 렌더 결과 계약의 가장 작은 꼴 — 정지 화면 하나(백엔드 test_render_import 의 꼴)."""
    out = {"kind": "still", "file": "still.png", "sha256": hashlib.sha256(PNG).hexdigest(), "bytes": len(PNG)}
    result = {"format": "sceneforge.render_result", "version": 1, "render_id": "e2e-r1", "request_id": "q1", "ok": True, "reason": None,
              "warnings": [], "run": {"report_id": report_id, "case_key": case_key, "run_id": f"{report_id}:{case_key}"}, "outputs": [out],
              "meta": {"mode": "report", "notice": "보기 전용", "created_at": "2026-12-04T12:00:00+09:00"}}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("render_result.json", json.dumps(result, ensure_ascii=False))
        z.writestr("still.png", PNG)
    return buf.getvalue()


def test_report_write_fields(open_as, stack, tmp_path):
    name = f"E2E 리포트 쓰기 {stack.tag}"
    sid = stack.new_session("me", name, decks=(DECK_A,))
    page = open_as("me")
    page.goto(f"/sessions/{sid}?tab=reports")

    # 반입 칸 — 리포트 HTML + 과제 · 이름표 · 종류 · 단계 · 설계안 · DOE · 초점
    page.get_by_role("button", name="+ K 한 번에").click()
    intake = page.get_by_role("group", name="리포트 한 번에 반입")
    intake.get_by_label("리포트", exact=True).set_input_files(str(SPHERE_REPORTS[0]))
    intake.get_by_label("과제명", exact=True).fill(f"E2E-W-{stack.tag}")
    intake.get_by_label("이름표", exact=True).fill("E2E 반입 이름표")
    intake.get_by_role("combobox", name=re.compile("^종류")).select_option(label="전각도 낙하")     # 칸 이름에 고른 값이 붙는다
    intake.get_by_label("개발 단계", exact=True).fill("dv1")
    intake.get_by_label("설계안", exact=True).fill("A")
    intake.get_by_label("DOE", exact=True).fill("e2e:c1")
    intake.get_by_label("초점", exact=True).fill("camera-detail")
    intake.get_by_role("button", name="반입", exact=True).click()
    row = page.get_by_role("listitem").filter(has_text="E2E 반입 이름표")
    expect(row).to_be_visible()
    rid = stack.rest("me", "GET", f"/sessions/{sid}/reports")["data"][0]["id"]
    got = stack.rest("me", "GET", f"/reports/{rid}")["data"]
    assert got["label"] == "E2E 반입 이름표" and got["focus"] == "camera-detail", got
    assert got["eng_meta"]["doe"] == {"study": "e2e", "case": "c1"} and got["eng_meta"]["design_variation"] == "A", got["eng_meta"]

    # 메타 편집기 — 이름표 · DOE 를 고친다(비우면 지운다)
    body = page.locator("li").filter(has=page.get_by_role("button", name=re.compile("E2E 반입 이름표 (접기|펼치기)")))
    open_tab(body, "자료 · 설정")
    expect(body.get_by_role("button", name="과제/조건 설정")).to_be_visible()
    body.get_by_role("button", name="과제/조건 설정").click()
    body.get_by_label("이름표", exact=True).fill("E2E 고친 이름표")
    body.get_by_label("DOE", exact=True).fill("e2e2")
    body.get_by_role("button", name="저장", exact=True).click()
    expect(page.get_by_role("listitem").filter(has_text="E2E 고친 이름표").first).to_be_visible()
    em = stack.rest("me", "GET", f"/reports/{rid}")["data"]["eng_meta"]
    assert em["doe"] == {"study": "e2e2"}, em
    body = page.locator("li").filter(has=page.get_by_role("button", name=re.compile("E2E 고친 이름표 (접기|펼치기)")))   # 이름표가 바뀌었다

    # DataHub 등재 칸 — 보낸 값을 잰다(이 박스는 DataHub 주소가 없어 서버가 거절한다 — 그 글이 보인다)
    body.get_by_role("button", name="DataHub 등재").click()
    body.get_by_label("등재 설계안").fill("B")
    body.get_by_label("등재 DOE").fill("e2e3:c9")
    body.get_by_label("단위계 표지").fill("mm-kg-ms")
    body.get_by_label("레코드 제목").fill("E2E 등재 제목")
    with page.expect_request(re.compile(r"/publish-datahub$")) as req:
        body.get_by_role("button", name="등재", exact=True).click()
    sent = req.value.post_data_json
    assert sent["variation"] == "B" and sent["doe"] == "e2e3:c9" and sent["unit"] == "mm-kg-ms" and sent["title"] == "E2E 등재 제목", sent
    expect(body.get_by_text("datahub_url 이 설정되지 않았습니다")).to_be_visible()

    # 렌더 결과 붙이기 — 브라우저 zip(이 리포트 · 이 리포트의 각도)
    case_key = stack.rest("me", "GET", f"/reports/{rid}/cases?limit=1")["data"][0]["case_key"]
    zp = tmp_path / "render_result.zip"
    zp.write_bytes(_render_zip(rid, case_key))
    body.get_by_role("button", name="렌더 결과 붙이기").click()
    render = body.get_by_role("group", name="렌더 결과 붙이기")
    render.get_by_label("렌더 결과 붙이기 — zip 파일").set_input_files(str(zp))
    render.get_by_role("button", name="붙이기", exact=True).click()
    expect(render.get_by_role("status")).to_contain_text("렌더 결과를 붙였습니다")

    # CAD 묶음 붙이기 — 묶음이 아닌 zip 은 통째로 거절(서버 글 그대로 · 아무것도 바뀌지 않는다)
    bad = tmp_path / "not_a_bundle.zip"
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("readme.txt", "not a bundle")
    body.get_by_role("button", name="CAD 묶음 붙이기").click()
    cad = body.get_by_role("group", name="CAD 묶음 붙이기")
    cad.get_by_label("CAD 묶음 붙이기 — zip 파일").set_input_files(str(bad))
    cad.get_by_role("button", name="붙이기", exact=True).click()
    expect(cad.get_by_role("alert")).to_contain_text("CAD 묶음을 받지 않았습니다")

    # 덱 파트 제목 바꾸기 — 파일 자세히 · 연결도 표의 연필. 한글 제목은 막고(ASCII 만), 바꾸면 그 줄만
    open_tab(page, "파일")
    page.get_by_role("button", name=f"{DECK_A.name} 자세히").click()
    page.get_by_role("button", name="파트 2 제목 바꾸기").click()
    form = page.get_by_role("group", name="파트 2 제목 바꾸기")
    form.get_by_label("새 제목").fill("카메라")
    expect(form.get_by_role("button", name="바꾸기", exact=True)).to_be_disabled()
    form.get_by_label("새 제목").fill("CAMERA_BRACKET_V2")
    form.get_by_role("button", name="바꾸기", exact=True).click()
    expect(page.get_by_role("status").filter(has_text="「CAMERA_BRACKET」 → 「CAMERA_BRACKET_V2」")).to_be_visible()
    expect(page.get_by_role("cell", name="CAMERA_BRACKET_V2", exact=True)).to_be_visible()

    # 같은 그룹 동료 — 읽기는 되지만 쓰는 칸(붙이기 · 메타 · 등재 · 제목 바꾸기)은 없다
    stack.rest("me", "PATCH", f"/sessions/{sid}", json_body={"visibility": "department"})
    peer = open_as("peer")
    peer.goto(f"/reports/{rid}?view=setup")
    expect(peer.get_by_text("읽기 전용(내 세션이 아님)")).to_be_visible()
    for gone in ("렌더 결과 붙이기", "CAD 묶음 붙이기", "과제/조건 설정", "DataHub 등재"):
        expect(peer.get_by_role("button", name=gone)).to_have_count(0)
    peer.goto(f"/sessions/{sid}?tab=files")
    peer.get_by_role("button", name=f"{DECK_A.name} 자세히").click()
    expect(peer.get_by_role("cell", name="CAMERA_BRACKET_V2", exact=True)).to_be_visible()
    expect(peer.get_by_role("button", name="파트 2 제목 바꾸기")).to_have_count(0)
