# 덱을 **쓰는** 새 op 들을 살아 있는 플랫폼에서 끝까지 부르는 스모크 — 게시본이 낡으면 빨개진다
"""KooRemapper 덱 op 스모크 (2026-10-11).

왜 이것이 따로 있나.

  `figures_smoke.py` 와 **같은 사고**를 덱 op 쪽에서 막는다. 2026-10-02 에 새 op 셋을 만들고
  검증을 `build/dev` 바이너리 직접 실행으로 했는데, 플랫폼이 쓰는
  `platform/backend/bin/KooRemapper` 는 게시 아티팩트라 **git 으로 가지 않아** 옛 바이너리가
  그대로 있었다. 체크리스트는 34/34 초록이었고 op 은 플랫폼에서 하나도 돌지 않았다.
  2026-10-10 에는 **재부팅**이 그 슬롯을 게시본으로 되돌려 같은 상태를 다시 만들었다.

  그림 op 은 `figures_smoke.py` 가 지킨다. 덱을 쓰는 op 은 지키는 것이 없었다 — 이 파일이
  그 자리다. 통과하려면 **바이너리·카탈로그·API·MCP 프로세스가 모두 최신**이어야 한다.

  판정은 "잡이 succeeded 이고 산출물이 왔나" 다 — op 의 내용은 각 op 의 회귀가 본다.
  여기서 보는 것은 **플랫폼이 그 op 을 아는가** 뿐이다.

  `smoke.py` 와 같은 전제(api+mcp+postgres 가 떠 있어야 한다)이고, 닿지 않으면 **건너뛴다**(rc=0).

새 덱 op 을 만들면 `CASES` 에 한 줄 더한다. 예제 폴더의 덱을 그대로 올린다.

실행:
    mcp_server/venv/bin/python mcp_server/deckops_smoke.py
"""
import asyncio
import json
import os
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent))
import smoke as S
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

REPO = Path(__file__).resolve().parents[2]

# (op, 주 입력 덱, 함께 올릴 파일들, args) — `model` 은 주 덱의 파일명으로 자동 채운다
# (args 가 주 덱을 이미 다른 키로 가리키면 채우지 않는다).
CASES = [
    ("cleanup-nodes",
     REPO / "examples" / "cleanup-nodes" / "cleanup_demo.k", [],
     {"mode": "safe", "output": "clean.k", "report": "cleanup_report.json"}),
    ("extract-parts",
     REPO / "examples" / "extract-parts" / "assembly.k",
     [REPO / "examples" / "extract-parts" / "part2_include.k"],
     {"output": "extracted.k", "parts": [1, 2], "report": "extract_report.json"}),
    # 삽입 흐름 — 바닥을 내고(id_floor 는 덱 대신 JSON 을 쓴다) StepForge 조각을 넣는다
    ("id_floor",
     REPO / "examples" / "cad_solid_merge_to_deck" / "deck.k",
     [REPO / "examples" / "cad_solid_merge_to_deck" / "stepforge_fragment.json"],
     {"output": "floor.json", "fragment_map": "stepforge_fragment.json"}),
    ("cad_solid_merge_to_deck",
     REPO / "examples" / "cad_solid_merge_to_deck" / "deck.k",
     [REPO / "examples" / "cad_solid_merge_to_deck" / f for f in ("stepforge_fragment.k", "stepforge_fragment.json")],
     {"output": "merged.k", "fragment": "stepforge_fragment.k", "fragment_map": "stepforge_fragment.json"}),
    # 이월 계획 적용 — StepForge 진리값 판(계획 · 변위장 하나 · 조각 셋, 계획이 덱의 바이트 지문을 고정한다)
    ("apply_carryover_plan",
     REPO / "examples" / "apply_carryover_plan" / "deck.k",
     [REPO / "examples" / "apply_carryover_plan" / f
      for f in ("plan.json", "field_2.bin", "fragment_4.k", "fragment_5.k", "fragment_6.k")],
     {"plan": "plan.json", "output": "deck_applied.k", "report": "deck_applied_carryover.json"}),
    # 부품 앱의 조각을 파트 자리에 — 두 파일로 된 회로 기판(단위 · 회전 · 번호를 함께 바꾼다)
    ("place_fragment",
     REPO / "examples" / "place_fragment" / "deck.k",
     [REPO / "examples" / "place_fragment" / f for f in ("pcb.k", "pcb_warpage.k")],
     {"output": "deck_board.k", "fragment": "pcb.k", "fragment_extra": "pcb_warpage.k", "target_pids": [40], "at": [7, 2, 1],
      "angle": 90, "fragment_units": "kg-mm-ms", "deck_units": "t-mm-s", "report": "deck_board_place_fragment.json"}),
    # 자리에 맞춰 누르기 — 층마다 법칙이 다르고(직선 · 곡선 파일) 초기응력과 기준 형상을 함께 쓴다
    ("pressmap",
     REPO / "examples" / "pressmap" / "deck.k",
     [REPO / "examples" / "pressmap" / "foam.csv"],
     {"output": "pressed.k", "drawn": "free", "seats": [{"name": "seat1", "hard": [10, 50], "order": [20, 30, 40]}],
      "layers": [{"pid": 20, "law": {"modulus_MPa": 1.0}, "method": "stress"}, {"pid": 30, "law": {"curve": "foam.csv"}, "method": "refgeom"},
                 {"pid": 40, "law": {"modulus_MPa": 1.0}, "method": "stress"}]}),
    # 그 산출이 이력과 맞는지 — 보고 JSON 만 낸다
    ("prestressgate",
     REPO / "examples" / "prestressgate" / "pressed.k",
     [REPO / "examples" / "prestressgate" / f for f in ("pressed_prestress.k", "pressed.prestress.json")],
     {"manifest": "pressed.prestress.json"}),
    # 이완 세 걸음 — 묶음 자르기 · 솔버 출력 판정(세션에 올린 파일이 한 폴더에 놓인다) · 풀린 상태를 낙하 덱에
    ("relaxbundle",
     REPO / "examples" / "relaxbundle" / "full.k", [],
     {"core": [20, 30, 40], "output": "bundle"}),
    ("relaxjudge",
     REPO / "examples" / "relaxjudge" / "bundle.json",
     [REPO / "examples" / "relaxjudge" / "run" / f for f in ("glstat", "matsum", "rcforc", "nodout", "mes0000")],
     {"results": ".", "bundle": "bundle.json", "output": "judge.json"}),
    ("statetransfer",
     REPO / "examples" / "statetransfer" / "drop.k",
     [REPO / "examples" / "statetransfer" / "dynain"],
     {"dynain": "dynain", "parts": [20, 30, 40], "output": "drop_relaxed.k"}),
    ("rebind_entities_after_remesh",
     REPO / "examples" / "rebind_entities_after_remesh" / "ours.k",
     [REPO / "examples" / "rebind_entities_after_remesh" / f for f in ("v1.k", "v2.k", "range_diff.json")],
     {"old_deck": "v1.k", "new_deck": "v2.k", "entities": "ours.k", "output": "ours_rebound.k",
      "range_diff": "range_diff.json"}),
    # contact 는 자유 형식(`config`). 플랫폼(argbuild)은 JSONB 가 키 순서를 잃어 항목을 `type` 부터 쓰는데, 예전 바이너리는
    # `- action` 으로 시작하는 항목만 알아봐 이 잡을 「YAML has no contact actions」 로 떨어뜨렸다(10-23 — 이 목록에 contact 가
    # 없어 아무도 못 잡았다). tiebreak 은 option · nfls · sfls 를 줘야 만든다.
    ("contact",
     REPO / "examples" / "contact" / "model.k", [],
     {"config": {"model": "model.k", "output": "smoke_contact.k", "contacts": [
         {"action": "create", "type": "tiebreak", "slave": {"pids": [1]}, "master": {"pids": [2]},
          "option": 2, "nfls": 10.0, "sfls": 50.0}]}}),
]

OK = []


def chk(name, cond, detail=""):
    print("  %-56s %s" % (name, "OK" if cond else "FAIL"))
    OK.append(bool(cond))
    if not cond and detail:
        print("      %s" % str(detail)[:400])


async def _wait(s, jid):
    """잡이 끝날 때까지(60초) — 마지막으로 읽은 잡."""
    j = None
    for _ in range(60):
        j = S._data(await s.call_tool("get_job", {"job_id": jid}))
        if not isinstance(j, dict) or j.get("status") in ("succeeded", "failed"):
            break
        await asyncio.sleep(1)
    return j


async def export_and_tables(s, pat):
    """솔버 내보내기 넷과 덱 표(OData) — 전용 도구 · 전용 주소라 위 `CASES` 로는 닿지 않는다(12-23)."""
    deck = REPO / "examples" / "export_solver" / "03_contact_tie.k"
    sess = S._data(await s.call_tool("create_session", {"name": "deckop_export_solver"}))
    sid = sess.get("id") if isinstance(sess, dict) else None
    chk("export_solver: 세션 생성", bool(sid), sess)
    if not sid:
        return
    up = S._data(await S.upload(s, sid, deck))
    fid, report_fid = (up.get("id") if isinstance(up, dict) else None), None
    for target, ext in (("abaqus", ".inp"), ("ansys", ".cdb"), ("gmsh", ".msh"), ("openradioss", ".k")):
        job = S._data(await s.call_tool("export_solver", {"session_id": sid, "model": deck.name, "target": target}))
        done = await _wait(s, job["id"]) if isinstance(job, dict) and job.get("id") else job
        chk(f"export_solver {target}: succeeded", isinstance(done, dict) and done.get("status") == "succeeded", done)
        want, files = (job.get("export") or {}, {}) if isinstance(job, dict) else ({}, {})
        if want:
            outs = await s.call_tool("get_job_outputs", {"job_id": job["id"]})
            rows = [json.loads(b.text) for b in outs.content if getattr(b, "type", None) == "text"]   # 목록은 줄마다 글 하나로 온다
            files = {f["filename"]: f["id"] for f in rows}
        chk(f"export_solver {target}: {ext} 와 보고가 왔다", str(want.get("file", "")).endswith(ext) and {want.get("file"), want.get("report")} <= set(files), (want, files))
        report_fid = files.get(want.get("report"), report_fid)
    async with httpx.AsyncClient(base_url=S.API, timeout=60) as c:
        bearer = {"Authorization": f"Bearer {pat}"}
        root = f"/sessions/{sid}/files/{fid}/odata"
        r = await c.get(root, headers=bearer)
        names = {e["name"] for e in r.json().get("value", [])} if r.status_code == 200 else set()
        chk("덱 표: 표 목록", {"Parts", "Materials", "Contacts", "Nodes", "Elements"} <= names, r.text[:300])
        r = await c.get(f"{root}/Elements/$count", headers=bearer)
        chk("덱 표: 요소 수", r.status_code == 200 and r.text.isdigit() and int(r.text) > 0, r.text[:300])
        r = await c.get(f"{root}/Parts", headers=bearer, params={"$filter": "n_elems gt 0", "$select": "pid,mass"})
        chk("덱 표: 걸러 읽기", r.status_code == 200 and len(r.json()["value"]) > 0, r.text[:300])
        r = await c.get(f"/sessions/{sid}/files/{report_fid}/odata/ExportKeywords", headers=bearer)
        chk("덱 표: 내보내기 보고", r.status_code == 200 and len(r.json()["value"]) > 0, r.text[:300])
        if S.API.startswith("http://"):   # https 가 아니면 토큰을 되묻지 않고 끝낸다(사용자 결정 12-22) — 가짜 비밀번호로 잰다
            r = await c.get(root, auth=("excel", "kr_smoke_not_a_token"))
            chk("덱 표: http 의 Basic 로그인은 403 · 되묻지 않는다", r.status_code == 403 and "www-authenticate" not in r.headers, (r.status_code, r.text[:200]))
    await s.call_tool("delete_session", {"session_id": sid})


async def main():
    missing = [str(d) for _, d, _, _ in CASES if not d.exists()]
    if missing:
        print("FAIL: 예제 덱이 없다 — " + ", ".join(missing))
        return 1
    pat, tid = S._mint_token()
    if not pat:
        print("SKIP: API 에 닿지 않거나 토큰을 발급할 수 없다 (스택이 떠 있어야 한다)")
        return 0
    try:
        async with streamablehttp_client(S.MCP_URL,
                                         headers={"Authorization": f"Bearer {pat}"}) as (r, w, _):
            async with ClientSession(r, w) as s:
                await s.initialize()
                tools = {t.name for t in (await s.list_tools()).tools}
                chk("run_operation 도구가 있다", "run_operation" in tools)
                for op, deck, extra, args in CASES:
                    sess = S._data(await s.call_tool("create_session", {"name": f"deckop_{op}"}))
                    sid = sess.get("id") if isinstance(sess, dict) else None
                    chk(f"{op}: 세션 생성", bool(sid), sess)
                    if not sid:
                        continue
                    ups = [(p.name, await S.upload(s, sid, p)) for p in [deck] + list(extra)]
                    bad_up = [(n, S._data(u)) for n, u in ups if u.isError]
                    if bad_up:      # 말없이 넘기면 아래가 「입력 파일이 없다」 로 떨어져 까닭이 가려진다(12-27)
                        chk(f"{op}: 입력을 올렸다", False, bad_up)
                        await s.call_tool("delete_session", {"session_id": sid})
                        continue
                    a = dict(args)
                    # 구조화 op 은 모르는 키를 거절한다 — `rebind_entities_after_remesh` 에는 `model` 이 없다.
                    # 자유 형식 op(`config`)은 `model` 을 config 안에 둔다.
                    if "config" not in a and os.path.basename(str(deck)) not in a.values():
                        a["model"] = os.path.basename(str(deck))
                    job = S._data(await s.call_tool("run_operation",
                                                    {"session_id": sid, "operation": op, "args": a}))
                    jid = job.get("id") if isinstance(job, dict) else None
                    chk(f"{op}: 잡이 생겼다 (플랫폼이 이 op 을 안다)", bool(jid), job)
                    st, last = None, None
                    for _ in range(60):
                        j = S._data(await s.call_tool("get_job", {"job_id": jid}))
                        last = j
                        st = j.get("status") if isinstance(j, dict) else str(j)
                        if st in ("succeeded", "failed"):
                            break
                        await asyncio.sleep(1)
                    chk(f"{op}: succeeded (exit 0)", st == "succeeded", last)
                    outs = await s.call_tool("get_job_outputs", {"job_id": jid})
                    chk(f"{op}: 산출물이 왔다", len(outs.content) >= 1, len(outs.content))
                    await s.call_tool("delete_session", {"session_id": sid})
                chk("export_solver 도구가 있다", "export_solver" in tools)
                if "export_solver" in tools:
                    await export_and_tables(s, pat)
    finally:
        if tid:
            S._revoke_token(tid)
    bad = OK.count(False)
    print("\n=== 덱 op 플랫폼 전수: %s (%d/%d) ===" %
          ("PASS" if bad == 0 else "FAIL", len(OK) - bad, len(OK)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
