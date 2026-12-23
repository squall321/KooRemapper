# 덱 표 OData API — 읽기 판정 · 규격 꼴(서비스 문서 · $metadata · 쪽 · 세기 · 오류) · 바깥 주소 · 캐시와 덱이 바뀐 쪽 표
"""설계 docs/02-design/features/deck-odata-1222.design.md. 바이너리 `decktables` 가 있어야 돈다(없으면 까닭을 적고 건너뛴다)."""
from __future__ import annotations

import json
import subprocess
import sys
import time
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest

from app.config import settings
from group_helpers import auth, client, drop, make_user

pytestmark = pytest.mark.asyncio(loop_scope="session")


def _knows() -> bool:
    try:
        r = subprocess.run([str(settings.kooremapper_bin), "decktables"], capture_output=True, text=True, timeout=30)
    except OSError:
        return False
    return "Unknown command" not in (r.stdout + r.stderr)


needs_bin = pytest.mark.skipif(not _knows(), reason="이 바이너리는 decktables 를 모른다(새 바이너리 전)")


HTTPS = {"X-Forwarded-Proto": "https", "X-Forwarded-Host": "box.example", "X-Forwarded-Port": "8443"}      # 우리 nginx(8443)가 적는 머리


def f10(*v):
    return "".join("%10s" % x for x in v)


def _deck(n_mats: int = 12, title: str = "PCB 상판") -> bytes:
    nodes = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
    out = ["*KEYWORD", f"$ {uuid.uuid4().hex}", "*NODE"] + ["%8d%16.4f%16.4f%16.4f" % (i + 1, *p) for i, p in enumerate(nodes)]
    out += ["*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % i for i in range(1, 9)), "*PART", title, f10(1, 1, 1), "*PART", "SPARE", f10(2, 1, 99),
            "*SECTION_SOLID", f10(1, 1)]
    for m in range(1, n_mats + 1):
        out += ["*MAT_ELASTIC", f10(m, f"{m}.0e-9", 1000 * m, 0.3)]
    return ("\n".join(out + ["*SET_PART_LIST", f10(4), f10(1, 2), "*END"]) + "\n").encode()


async def _setup(c, owner, deck=None, public=True):
    s = (await c.post("/api/v1/sessions", json={"name": "덱 표", **({} if public else {"visibility": "private"})}, headers=auth(owner))).json()["data"]
    up = await c.post(f"/api/v1/sessions/{s['id']}/files", files=[("files", ("d.k", deck or _deck()))], headers=auth(owner))
    return s, f"/api/v1/sessions/{s['id']}/files/{up.json()['data'][0]['id']}/odata"


@needs_bin
async def test_the_feed_a_spreadsheet_walks(db):
    """Power Query 가 하는 차례 — 뿌리 → $metadata → 표 → 이어지는 쪽 → 거르기."""
    a, b = await make_user(db, "G1"), await make_user(db, "G1")
    try:
        async with client() as c:
            _, url = await _setup(c, b)
            for root in (url, url + "/"):
                r = await c.get(root, headers=auth(a, **{"OData-MaxVersion": "4.0", "Accept": "application/json;odata.metadata=minimal;q=1.0,application/xml;q=0.7"}))
                assert r.status_code == 200 and r.headers["odata-version"] == "4.0", r.text
                assert r.headers["content-type"].startswith("application/json;odata.metadata=minimal"), r.headers
                doc = r.json()
                assert doc["@odata.context"] == f"http://t{url}/$metadata" and [e["url"] for e in doc["value"]] == \
                    ["Parts", "Materials", "Sections", "Contacts", "ContactPairs", "Sets", "Notes", "Nodes", "Elements", "SetMembers", "MeshNotes"]
            m = await c.get(doc["@odata.context"], headers=auth(a))
            assert m.status_code == 200 and m.headers["content-type"].startswith("application/xml") and ET.fromstring(m.text) is not None
            parts = (await c.get(f"{url}/Parts", headers=auth(a))).json()
            assert parts["@odata.context"] == f"http://t{url}/$metadata#Parts" and "@odata.nextLink" not in parts and "@odata.count" not in parts
            one, two = parts["value"]
            assert (one["pid"], one["title"], one["volume"], one["n_elems"], one["n_nodes"], one["bbox_max_z"], one["second_order"], one["mid"]) == \
                (1, "PCB 상판", 1.0, 1, 8, 1.0, False, 1), one
            assert one["mass"] == pytest.approx(1.0e-9) and (two["pid"], two["volume"], two["second_order"]) == (2, None, None), (one, two)
            # 쪽 — 받는 쪽이 더 작게 청한다. 쪽을 이으면 전체이고 겹치거나 빠지지 않는다
            seen, link, pages = [], f"{url}/Materials?$filter=e gt 2000&$select=mid,e&$count=true", 0
            while link:
                r = await c.get(link, headers=auth(a, Prefer="odata.maxpagesize=4"))
                assert r.status_code == 200 and r.headers["preference-applied"] == "odata.maxpagesize=4", r.text
                d = r.json()
                assert d["@odata.count"] == 10 and len(d["value"]) <= 4 and set(d["value"][0]) == {"mid", "e"}
                assert d["@odata.context"].endswith("$metadata#Materials(mid,e)")
                seen += [x["mid"] for x in d["value"]]
                link, pages = d.get("@odata.nextLink"), pages + 1
                assert pages <= 3
            assert seen == list(range(3, 13)) and pages == 3
    finally:
        await drop(a, b)


@needs_bin
async def test_paging_top_skip_and_order_agree_with_one_big_page(db, monkeypatch):
    u = await make_user(db)
    try:
        async with client() as c:
            _, url = await _setup(c, u, _deck(23))
            h = auth(u)
            whole = (await c.get(f"{url}/Materials", headers=h)).json()["value"]
            assert len(whole) == 23
            for size in (1, 5, 23, 24):
                monkeypatch.setattr(settings, "odata_page_size", size)
                for order, key in (("", lambda x: x["row"]), ("&$orderby=pr,e desc", lambda x: -x["e"])):
                    want = sorted(whole, key=key)
                    for top, skip in ((None, 0), (7, 0), (7, 3), (0, 0), (100, 20), (3, 50), (5, 18), (6, 18)):
                        link, got, n = f"{url}/Materials?$skip={skip}" + (f"&$top={top}" if top is not None else "") + order, [], 0
                        while link:
                            r = await c.get(link, headers=h)
                            assert r.status_code == 200, r.text
                            got += r.json()["value"]
                            link, n = r.json().get("@odata.nextLink"), n + 1
                            assert n <= 30, (size, order, top, skip)          # 끝나지 않는 쪽 이음
                        expect = want[skip:][: top if top is not None else None]
                        assert got == expect, (size, order, top, skip)
                        assert n == max(1, -(-len(expect) // size)), (size, order, top, skip, n)       # 빈 끝 쪽을 주지 않는다
            assert (await c.get(f"{url}/Materials/$count?$filter=mid le 5", headers=h)).text == "5"
            r = await c.get(f"{url}/Materials(3)?$select=mid,ro", headers=h)
            assert r.json() == {"@odata.context": f"http://t{url}/$metadata#Materials(mid,ro)/$entity", "mid": 3, "ro": 3e-9}
            assert (await c.get(f"{url}/Parts(pid=1)", headers=h)).json()["pid"] == 1
            # 큰 정수를 글자로(IEEE754Compatible) · metadata=none
            r = await c.get(f"{url}/Sets?$count=true", headers=auth(u, Accept="application/json;odata.metadata=none;IEEE754Compatible=true"))
            assert "@odata.context" not in r.json() and r.json()["@odata.count"] == "1" and r.json()["value"][0]["sid"] == "4", r.text
            assert "IEEE754Compatible=true" in r.headers["content-type"]
    finally:
        await drop(u)


@needs_bin
async def test_only_who_sees_the_session_reads_and_errors_have_the_odata_shape(db):
    a, owner, other = await make_user(db, "G1"), await make_user(db, "G1"), await make_user(db, "G2")
    try:
        async with client() as c:
            _, url = await _setup(c, owner)
            _, hidden = await _setup(c, owner, public=False)
            assert (await c.get(f"{url}/Parts", headers=auth(a))).status_code == 200
            for path in ("", "/$metadata", "/Parts", "/Parts/$count", "/Parts(1)", "/Nope", "/$batch"):
                for who, base in ((other, url), (a, hidden)):
                    r = await c.get(base + path, headers=auth(who))
                    assert r.status_code == 404 and r.json()["error"]["message"] == "파일을 찾을 수 없습니다.", (path, r.text)
                r = await c.get(url + path, headers=HTTPS)
                assert r.status_code == 401 and r.headers["www-authenticate"].startswith("Basic ") and r.json()["error"]["code"] == "Unauthorized", r.text
            for path, status in (("/Nope", 404), ("/Parts(77)", 404), ("/Parts(mid=1)", 400), ("/Parts?$filter=nope eq 1", 400), ("/Parts?$expand=x", 501),
                                 ("/Parts?filter=pid eq 1", 400), ("/$batch", 501), ("/Parts(1)/title", 501), ("/Parts?$format=atom", 406),
                                 ("/Parts?$skiptoken=zz", 400), ("/Parts(1)?$filter=pid eq 1", 501), ("/Parts/$count?$top=1", 501), ("?$top=1", 501)):
                r = await c.get(url + path, headers=auth(a))
                assert r.status_code == status and set(r.json()["error"]) == {"code", "message"} and r.headers["odata-version"] == "4.0", (path, r.text)
            for accept, status in (("application/atom+xml", 406), ("application/json;odata.metadata=full", 406), ("text/html,*/*;q=0.8", 200),
                                   ("application/json;odata.metadata=full,application/json;q=0.5", 200), ("application/json;q=0", 406)):
                assert (await c.get(f"{url}/Parts", headers=auth(a, Accept=accept))).status_code == status, accept
            assert (await c.get(f"{url}/Parts", headers=auth(a, **{"OData-MaxVersion": "3.0"}))).status_code == 400
            assert (await c.post(f"{url}/Parts", json={}, headers=auth(a))).status_code == 405
            assert (await c.get(url.replace("/files/", "/files/x"), headers=auth(a))).status_code == 400
    finally:
        await drop(a, owner, other)


@needs_bin
async def test_the_links_carry_the_outside_address(db, monkeypatch):
    """받는 쪽은 이 주소로 비밀을 싣고 다시 온다 — 틀린 주소면 다른 곳(또는 평문)으로 간다."""
    u = await make_user(db)
    try:
        async with client() as c:
            _, url = await _setup(c, u)

            async def ctx(**h):
                r = await c.get(url, headers=auth(u, **h))
                return r.status_code, (r.json().get("@odata.context") or r.json()["error"]["code"])
            assert await ctx(**HTTPS) == (200, f"https://box.example:8443{url}/$metadata")
            assert await ctx(**{**HTTPS, "X-Forwarded-Port": "443"}) == (200, f"https://box.example{url}/$metadata")
            assert await ctx(**{**HTTPS, "X-Forwarded-Host": "a/b?c"}) == (200, f"http://t{url}/$metadata")
            hub = {"X-Forwarded-Proto": "http", "X-Forwarded-Host": "10.0.0.9:4180", "X-Forwarded-Prefix": "/apps/kooremapper_api"}
            monkeypatch.setattr(settings, "public_base", "")
            assert await ctx(**hub) == (503, "PublicAddressUnknown")
            monkeypatch.setattr(settings, "public_base", "https://portal.example:8088")
            assert await ctx(**hub) == (200, f"https://portal.example:8088/apps/kooremapper_api{url}/$metadata")
            assert (await ctx(**{**hub, "X-Forwarded-Prefix": "//evil/x"}))[0] == 503
            # 운영 노드 — 허브가 터널로 닿아 이웃이 루프백이 아니다. 접두를 못 본 체하면 http 로 시작하는 틀린 주소를 낸다
            async with client(peer="10.1.2.3") as far:
                r = await far.get(url, headers=auth(u, **hub))
                assert r.json()["@odata.context"] == f"https://portal.example:8088/apps/kooremapper_api{url}/$metadata", r.text
                r = await far.get(url, headers=auth(u, **HTTPS))                  # 접두가 없으면 그 이웃의 다른 머리는 믿지 않는다
                assert r.json()["@odata.context"] == f"http://t{url}/$metadata", r.text
            r = await c.get(f"{url}/Materials?$select=mid&$filter=e gt 0", headers=auth(u, Prefer="maxpagesize=2", **hub))
            link = urlsplit(r.json()["@odata.nextLink"])
            assert link.netloc == "portal.example:8088" and link.path == f"/apps/kooremapper_api{url}/Materials"
            q = parse_qs(link.query)
            assert q["$filter"] == ["e gt 0"] and q["$select"] == ["mid"] and len(q["$skiptoken"]) == 1
    finally:
        await drop(u)


@needs_bin
async def test_the_tables_are_built_once_and_a_changed_deck_ends_the_pages(db, monkeypatch):
    from app.modules.odata import store
    u = await make_user(db)
    try:
        async with client() as c:
            s, url = await _setup(c, u, ("\n".join(_deck().decode().splitlines()[:-1] + ["*INCLUDE", "more.k", "*END"]) + "\n").encode())
            h, built = auth(u, Prefer="odata.maxpagesize=5"), []
            real = store.run_kooremapper
            monkeypatch.setattr(store, "run_kooremapper", lambda args, **k: (built.append(args), real(args, **k))[1])
            first = (await c.get(f"{url}/Materials", headers=h)).json()
            note = (await c.get(f"{url}/Notes", headers=h)).json()["value"]
            assert [n["kind"] for n in note] == ["include", "material"] and "more.k" in note[0]["text"] and "99" in note[1]["text"], note
            await c.get(f"{url}/Parts", headers=h)
            assert len(built) == 1 and (await c.get(first["@odata.nextLink"], headers=h)).status_code == 200 and len(built) == 1
            # 인클루드가 올라오면 표가 바뀐다 — 다시 짓고, 앞 덱의 쪽 표는 410
            await c.post(f"/api/v1/sessions/{s['id']}/files", files=[("files", ("more.k", ("*KEYWORD\n*MAT_ELASTIC\n" + f10(500, 1, 2, 0.1) + "\n*END\n").encode()))],
                         headers=auth(u))
            r = await c.get(f"{url}/Materials/$count", headers=h)
            assert r.text == "13" and len(built) == 2, r.text
            assert [n["kind"] for n in (await c.get(f"{url}/Notes", headers=h)).json()["value"]] == ["material"]
            r = await c.get(first["@odata.nextLink"], headers=h)
            assert r.status_code == 410 and r.json()["error"]["code"] == "Gone"
            # 덱이 아닌 파일 · 바이너리가 모르는 명령 · 바이너리 없음
            up = await c.post(f"/api/v1/sessions/{s['id']}/files", files=[("files", ("n.bin", b"\x00\x01"))], headers=auth(u))
            other = url.rsplit("/", 2)[0] + f"/{up.json()['data'][0]['id']}/odata"
            r = await c.get(f"{other}/Parts", headers=h)
            assert r.status_code == 422 and r.json()["error"]["code"] == "NoTables", r.text

            class Old:
                exit_code, timed_out, stdout, stderr = 1, False, "[ERROR] Unknown command: decktables", ""
            _, fresh = await _setup(c, u)
            monkeypatch.setattr(store, "run_kooremapper", lambda *a, **k: Old)
            assert (await c.get(f"{fresh}/Parts", headers=h)).status_code == 501

            def missing(*a, **k):
                raise FileNotFoundError("x")
            monkeypatch.setattr(store, "run_kooremapper", missing)
            assert (await c.get(f"{fresh}/Parts", headers=h)).status_code == 503
            monkeypatch.setattr(store, "run_kooremapper", real)
            assert (await c.get(f"{fresh}/Parts", headers=h)).status_code == 200          # 실패를 캐시에 남기지 않는다
    finally:
        await drop(u)


async def test_the_export_report_is_two_tables(db, monkeypatch):
    """`export_solver` 의 보고 JSON(판 1)도 같은 뿌리 꼴로 — 바이너리 없이. 사람이 올린 .json 이라 꼴이 어긋나도 500 이 아니다."""
    from app.modules.odata import store
    u = await make_user(db)
    report = {"format": "kooremapper.export_solver", "version": 1, "target": "abaqus", "exit_code": 3,
              "keywords": [{"keyword": "*NODE", "blocks": 2, "exact": 2, "approx": 0, "dropped": 0, "ignored": 0, "items": 9, "written": 9, "in_table": True,
                            "why": [], "source": "A 1"},
                           {"keyword": "*DEFINE_FOO", "blocks": 1, "exact": 0, "approx": 0, "dropped": 1, "ignored": 0, "items": 1, "written": 0,
                            "in_table": False, "why": ["규칙표에 없다", "둘째"], "source": None}],
              "cards": [{"keyword": "*DEFINE_FOO", "file": "a.k", "line": 7, "class": "dropped", "items": 1, "written": 0, "why": ["규칙표에 없다"]}]}
    try:
        async with client() as c:
            s, _ = await _setup(c, u)
            up = await c.post(f"/api/v1/sessions/{s['id']}/files", headers=auth(u), files=[
                ("files", ("d_export.json", json.dumps(report).encode())), ("files", ("other.json", b'{"format": "x", "version": 1}')), ("files", ("bad.json", b"{"))])
            good, other, broken = (f"/api/v1/sessions/{s['id']}/files/{f['id']}/odata" for f in up.json()["data"])
            assert [e["name"] for e in (await c.get(good, headers=auth(u))).json()["value"]] == ["ExportKeywords", "ExportCards"]
            assert 'Namespace="DynaForge.Export"' in (await c.get(good + "/$metadata", headers=auth(u))).text
            r = (await c.get(f"{good}/ExportKeywords?$filter=dropped gt 0 and not in_table&$select=row,target,keyword,why", headers=auth(u))).json()
            assert r["value"] == [{"row": 2, "target": "abaqus", "keyword": "*DEFINE_FOO", "why": "규칙표에 없다 · 둘째"}]
            r = (await c.get(f"{good}/ExportCards", headers=auth(u))).json()
            assert r["value"] == [{"row": 1, "target": "abaqus", "keyword": "*DEFINE_FOO", "file": "a.k", "line": 7, "class": "dropped", "items": 1, "written": 0,
                                   "why": "규칙표에 없다"}]
            assert (await c.get(f"{good}/Parts", headers=auth(u))).status_code == 404
            wrong = {**report, "keywords": [{"keyword": {"a": 1}, "blocks": 10 ** 30}]}
            deep = b'{"format": "kooremapper.export_solver", "version": 1, "cards": ' + b"[" * 100000
            up = await c.post(f"/api/v1/sessions/{s['id']}/files", headers=auth(u),
                              files=[("files", ("w.json", json.dumps(wrong).encode())), ("files", ("deep.json", deep))])
            for url in (other, broken, *(f"/api/v1/sessions/{s['id']}/files/{f['id']}/odata" for f in up.json()["data"])):
                r = await c.get(f"{url}/ExportCards", headers=auth(u))
                assert r.status_code == 422 and r.json()["error"]["code"] == "DeckUnreadable", r.text
            monkeypatch.setattr(store, "MAX_REPORT_BYTES", 10)
            assert (await c.get(f"{good}/ExportCards", headers=auth(u))).status_code == 200          # 이미 지은 표
            up = await c.post(f"/api/v1/sessions/{s['id']}/files", headers=auth(u), files=[("files", ("big.json", json.dumps({**report, "strict": False}).encode()))])
            assert (await c.get(f"/api/v1/sessions/{s['id']}/files/{up.json()['data'][0]['id']}/odata/ExportCards", headers=auth(u))).status_code == 413
    finally:
        await drop(u)


async def test_the_rate_limit_answers_in_the_odata_shape(db, monkeypatch):
    from fastapi.security import HTTPAuthorizationCredentials

    from app.shared import ratelimit
    monkeypatch.setattr(settings, "ratelimit_enabled", True)          # 앞선 시험이 끄고 간다(test_cad_bundle)
    u, key = await make_user(db), None
    try:
        async with client() as c:
            h = auth(u)
            key = ratelimit._client_key(None, HTTPAuthorizationCredentials(scheme="Bearer", credentials=h["authorization"][7:]), "odata")
            ratelimit._hits[key].extend([time.monotonic()] * settings.ratelimit_odata_per_min)
            r = await c.get("/api/v1/sessions/none/files/1/odata/Parts", headers=h)
            assert r.status_code == 429 and r.json()["error"]["code"] == "TooManyRequests" and "retry-after" in r.headers, r.text
    finally:
        ratelimit._hits.pop(key, None)
        await drop(u)
