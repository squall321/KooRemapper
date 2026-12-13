# 부품 찾기(같은 그룹 보기 D · 사용자 결정 12-02 「사전 + LLM 보조」) — 사전 · 흐린 일치 · 읽기 판정 · LLM 보조(가짜 OpenAI 꼴 서버)
"""계획 docs/01-plan/features/group-view-1202.plan.md §2 D.

LLM 은 사전으로 다 채우는 파트가 없을 때만 부른다. 목록 밖 PID 는 버리고, 닿지 않거나 늦거나 꼴이 틀리면 사전 결과만 돌려준다(그렇다고 적는다).
"""
from __future__ import annotations

import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest

from app.config import settings
from app.shared import part_search
from group_helpers import auth, client, drop, make_user

pytestmark = pytest.mark.asyncio(loop_scope="session")
TITLES = ["BKT_CAM_L", "BATT_CELL", "PORON_A", "MID_FRAME"]


def _deck() -> bytes:
    lines = ["*KEYWORD", "*NODE"]
    for k in range(len(TITLES)):
        for j, (x, y) in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
            lines.append(f"{k * 4 + j + 1:8d}{x + 2.0 * k:16.4f}{float(y):16.4f}{0.0:16.4f}")
    for k, t in enumerate(TITLES):
        lines += ["*PART", t, f"{k + 1:10d}{1:10d}{1:10d}"]   # PID · SECID · MID — 칸이 셋 아니면 리더가 그 파트를 안 읽는다
    lines.append("*ELEMENT_SHELL")
    for k in range(len(TITLES)):
        n = k * 4
        lines.append(f"{k + 1:8d}{k + 1:8d}{n + 1:8d}{n + 2:8d}{n + 3:8d}{n + 4:8d}")
    lines.append("*END")
    return ("\n".join(lines) + "\n").encode()


# ── 가짜 LLM — 주소의 첫 칸이 꼴을 정한다(ok · broken · slow · err) ──
class _Fake(BaseHTTPRequestHandler):
    hits: list[dict] = []

    def log_message(self, *a):  # 시험 출력에 섞지 않는다
        pass

    def do_POST(self):
        mode = self.path.strip("/").split("/")[0]
        body = json.loads(self.rfile.read(int(self.headers.get("content-length") or 0)) or b"{}")
        _Fake.hits.append({"mode": mode, "auth": self.headers.get("authorization"), "model": body.get("model"),
                           "user": (body.get("messages") or [{}, {}])[-1].get("content", "")})
        if mode == "slow":
            time.sleep(1.5)
        if mode == "err":
            self.send_response(500); self.end_headers(); self.wfile.write(b"boom"); return
        content = {"ok": '설명: {"pids": [3, 999, "x"], "why": "충격을 흡수하는 폼 부품"}',
                   "broken": "아마 PORON 일 것", "slow": '{"pids": [3], "why": ""}'}[mode]
        out = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
        self.send_response(200); self.send_header("content-type", "application/json"); self.end_headers(); self.wfile.write(out)


@pytest.fixture()
def fake_llm(monkeypatch):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Fake)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    _Fake.hits.clear()
    part_search._CACHE.clear()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    monkeypatch.setattr(settings, "llm_model", "fake-glm")
    monkeypatch.setattr(settings, "llm_api_key", "k-test")
    monkeypatch.setattr(settings, "llm_timeout_s", 0.7)
    yield lambda mode: monkeypatch.setattr(settings, "llm_base_url", f"{base}/{mode}/v1")
    srv.shutdown()


def test_the_lexicon_splits_a_korean_query_and_resolves_abbreviations_and_typos():
    units = part_search.parse_query("카메라브라켓")
    assert sorted(u.concept for u in units) == ["bracket", "camera"]
    parts = [{"pid": i + 1, "title": t} for i, t in enumerate(TITLES + ["CAM_DECO", "SUBPKG2", "SHIELD_CAN_AP"])]
    top = part_search.search_lexicon(parts, "카메라 브라켓")
    assert top[0].title == "BKT_CAM_L" and top[0].score >= part_search.FULL_AT and top[1].score < part_search.FULL_AT
    assert part_search.search_lexicon(parts, "camra")[0].title in ("BKT_CAM_L", "CAM_DECO")      # 오타 → camera
    assert part_search.search_lexicon(parts, "3")[0].title == "PORON_A"                          # PID
    sub = part_search.search_lexicon(parts, "SUBPKG")
    assert sub[0].title == "SUBPKG2" and sub[0].score > sub[1].score, "친 낱말 그대로 맞은 파트가 사전으로 넓혀 맞은 것보다 위여야 한다"
    assert part_search.search_lexicon(parts, "알루미늄") == []                                     # 재질 칸이 없으면 없다
    assert part_search.search_lexicon([{"pid": 9, "title": "X", "material": {"kfile": {"name": "AL6061"}}}], "알루미늄")[0].pid == 9


async def _deck_session(c, owner):
    s = (await c.post("/api/v1/sessions", json={"name": "부품 찾기"}, headers=auth(owner))).json()["data"]
    up = await c.post(f"/api/v1/sessions/{s['id']}/files",
                      files=[("files", ("phone.k", _deck())), ("files", ("note.txt", b"not a deck\n"))], headers=auth(owner))
    ids = {f["filename"]: f["id"] for f in up.json()["data"]}
    return s, ids


async def test_search_reads_with_the_session_visibility_and_needs_a_part_table(db):
    a, b, other = await make_user(db, "G1"), await make_user(db, "G1"), await make_user(db, "G2")
    try:
        async with client() as c:
            s, ids = await _deck_session(c, b)
            url = f"/api/v1/sessions/{s['id']}/files/{ids['phone.k']}/parts/search"
            r = await c.get(url, params={"q": "카메라 브라켓"}, headers=auth(a))
            assert r.status_code == 200, r.text
            d = r.json()["data"]
            assert d["n_parts"] == len(TITLES) and d["items"][0]["title"] == "BKT_CAM_L", d
            assert d["items"][0]["why"] and d["llm"]["state"] in ("off", "skipped")
            assert (await c.get(url, params={"q": "배터리"}, headers=auth(other))).status_code == 404
            assert (await c.get(f"/api/v1/sessions/{s['id']}/files/{ids['note.txt']}/parts/search", params={"q": "x"},
                                headers=auth(b))).status_code == 400
            assert (await c.get(url, params={"q": ""}, headers=auth(b))).status_code == 422
    finally:
        await drop(a, b, other)


async def test_llm_assists_only_when_the_lexicon_falls_short_and_never_breaks_the_search(db, fake_llm):
    b = await make_user(db, "G1")
    try:
        async with client() as c:
            s, ids = await _deck_session(c, b)
            url = f"/api/v1/sessions/{s['id']}/files/{ids['phone.k']}/parts/search"
            fake_llm("ok")
            d = (await c.get(url, params={"q": "충격 흡수"}, headers=auth(b))).json()["data"]
            assert d["llm"]["state"] == "ok" and [i["title"] for i in d["items"]] == ["PORON_A"], d
            assert d["items"][0]["how"] == "llm" and "목록 밖 PID 2개" in d["llm"]["note"], d["llm"]
            assert _Fake.hits[-1]["auth"] == "Bearer k-test" and _Fake.hits[-1]["model"] == "fake-glm"
            assert "3: PORON_A" in _Fake.hits[-1]["user"]
            n = len(_Fake.hits)
            again = (await c.get(url, params={"q": "충격 흡수"}, headers=auth(b))).json()["data"]
            assert again["llm"]["cached"] and len(_Fake.hits) == n, "같은 덱 · 같은 질의는 캐시"
            # 사전으로 다 채우면 부르지 않는다 · 끄면 부르지 않는다
            full = (await c.get(url, params={"q": "카메라 브라켓"}, headers=auth(b))).json()["data"]
            off = (await c.get(url, params={"q": "흡수 소재", "llm": "off"}, headers=auth(b))).json()["data"]
            assert full["llm"]["state"] == "skipped" and off["llm"]["state"] == "skipped" and len(_Fake.hits) == n
            # 망가진 LLM 은 찾기를 깨지 않는다 — 사전 결과(여기서는 없음)와 까닭
            for mode, word in (("broken", "꼴이 틀렸습니다"), ("slow", "초 안에"), ("err", "HTTP 500")):
                fake_llm(mode)
                r = await c.get(url, params={"q": f"충격 흡수 {mode}"}, headers=auth(b))
                assert r.status_code == 200, r.text
                e = r.json()["data"]
                assert e["llm"]["state"] == "error" and word in e["llm"]["note"] and e["items"] == [], (mode, e)
    finally:
        await drop(b)
