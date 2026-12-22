# 덱 표 OData 의 큰 표(절점 · 요소 · 세트 멤버)와 접촉 쌍 — 값 · 처음 청할 때만 짓기 · 한 번만 짓기 · 오래 걸리면 503 과 Retry-After
"""설계 docs/02-design/features/deck-odata-1222.design.md §6. 바이너리 `meshtables` 가 있어야 도는 시험은 없으면 까닭을 적고 건너뛴다."""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import xml.etree.ElementTree as ET
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest

from app.config import settings
from app.models import SessionFile
from app.modules.odata import store
from app.runner import surfmesh
from group_helpers import auth, client, drop, make_user
from test_odata import _deck, _setup, f10

pytestmark = pytest.mark.asyncio(loop_scope="session")


def _knows() -> bool:
    try:
        r = subprocess.run([str(settings.kooremapper_bin), "meshtables"], capture_output=True, text=True, timeout=30)
    except OSError:
        return False
    return "Unknown command" not in (r.stdout + r.stderr)


needs_bin = pytest.mark.skipif(not _knows(), reason="이 바이너리는 meshtables 를 모른다(새 바이너리 전)")


def _with(*cards: str) -> bytes:
    return ("\n".join(_deck().decode().splitlines()[:-1] + list(cards) + ["*END"]) + "\n").encode()


def _mesh() -> bytes:
    """부를 때마다 다른 덱(지문이 다르다) — 앞 시험이 지은 표를 만나지 않게."""
    return _with("*NODE", "%8d%16s%16s%16s%8d" % (20, 0.77342611, "-1.2345678901", "3.0e-07", 3), "*ELEMENT_SHELL_THICKNESS", "".join("%8d" % v for v in (1, 2, 5, 6, 7, 8)),
                 "%16s%16s%16s%16s" % (0.5, 0.5, 0.25, 0.5), "*ELEMENT_SPH", "%8d%8d%16s" % (20, 2, 1.0),
                 "*SET_NODE_LIST_GENERATE", f10(1), f10(6, 900), "*SET_SEGMENT", f10(1), f10(1, 2, 3, 4), "*SET_SHELL_LIST", f10(4), f10(1))


@needs_bin
async def test_the_mesh_tables_hold_the_deck_and_are_built_only_when_asked(db, monkeypatch):
    u = await make_user(db)
    try:
        async with client() as c:
            _, url = await _setup(c, u, _mesh())
            h, built, real = auth(u), [], store.run_kooremapper
            monkeypatch.setattr(store, "run_kooremapper", lambda args, **k: (built.append(args[0]), real(args, **k))[1])

            async def rows(path):
                r = await c.get(f"{url}/{path}", headers=h)
                assert r.status_code == 200, r.text
                return r.json()["value"]
            for path in ("", "/$metadata", "/Parts", "/Sets", "/ContactPairs"):
                assert (await c.get(url + path, headers=h)).status_code == 200
            assert built == ["decktables"]                                      # 큰 표는 아직 짓지 않았다
            nodes = await rows("Nodes")
            assert built == ["decktables", "meshtables"] and [n["nid"] for n in nodes] == [*range(1, 9), 20]
            assert nodes[-1] == {"nid": 20, "x": 0.77342611, "y": -1.2345678901, "z": 3.0e-07, "tc": 3, "rc": None} and nodes[1]["x"] == 1.0
            solid, shell = await rows("Elements")
            assert (solid["type"], solid["eid"], solid["pid"], solid["shape"], [solid[f"n{i}"] for i in range(1, 10)]) == ("SOLID", 1, 1, "hex8", [*range(1, 9), None])
            assert (shell["type"], shell["eid"], shell["pid"], [shell[f"thic{i}"] for i in range(1, 5)], shell["mass"]) == ("SHELL", 1, 2, [0.5, 0.5, 0.25, 0.5], None)
            sets, members = await rows("Sets"), await rows("SetMembers")
            assert {(s["type"], s["sid"]): s["n_members"] for s in sets} == \
                {k: sum((m["type"], m["sid"]) == k for m in members) for k in {(m["type"], m["sid"]) for m in members}}
            assert [m["member"] for m in members if m["type"] == "NODE"] == [6, 7, 8, 20]
            assert [(m["member"], m["n1"], m["n4"]) for m in members if m["type"] == "SEGMENT"] == [(None, 1, 4)]
            note, = await rows("MeshNotes")
            assert note["kind"] == "element" and "*ELEMENT_SPH" in note["text"] and "d.k:" in note["text"] and str(settings.storage_dir) not in note["text"], note
            # 거르기는 모든 칸 · 차례는 열쇠 칸만
            assert [n["nid"] for n in await rows("Nodes?$filter=x gt 0.5 and z eq 1")] == [6, 7]
            assert [n["nid"] for n in await rows("Nodes?$filter=tc ne null&$select=nid")] == [20]
            assert [e["eid"] for e in await rows("Elements?$filter=type eq 'SHELL' and (n1 eq 5 or n2 eq 5)")] == [1]
            assert (await c.get(f"{url}/Nodes/$count?$filter=x eq 0", headers=h)).text == "4"
            seen, link = [], f"{url}/Nodes?$orderby=nid desc"
            while link:
                r = (await c.get(link, headers=auth(u, Prefer="odata.maxpagesize=4"))).json()
                seen, link = seen + [n["nid"] for n in r["value"]], r.get("@odata.nextLink")
            assert seen == [20, *range(8, 0, -1)]
            for path in ("Nodes?$orderby=x", "Elements?$orderby=eid", "SetMembers?$orderby=row,sid"):
                r = await c.get(f"{url}/{path}", headers=h)
                assert r.status_code == 501 and "차례로만" in r.json()["error"]["message"], r.text
            assert built == ["decktables", "meshtables"]
            meta = ET.fromstring((await c.get(f"{url}/$metadata", headers=h)).text)
            edm = "{http://docs.oasis-open.org/odata/ns/edm}"
            fixed = {s.get("Name"): [p.text for p in s.iter(edm + "PropertyPath")] for s in meta.iter(edm + "EntitySet")}
            assert fixed["Nodes"] == ["x", "y", "z", "tc", "rc"] and "row" not in fixed["Elements"] and fixed["Parts"] == [], fixed
    finally:
        await drop(u)


@needs_bin
async def test_a_deck_the_mesh_reader_refuses_says_why(db):
    """모자란 표를 내지 않는다 — 카드 표(Notes 가 못 본 것을 말한다)는 그대로 열린다."""
    u = await make_user(db)
    try:
        async with client() as c:
            _, url = await _setup(c, u, _with("*INCLUDE", "gone.k"))
            assert (await c.get(f"{url}/Parts", headers=auth(u))).status_code == 200
            r = await c.get(f"{url}/Nodes", headers=auth(u))
            assert r.status_code == 422 and "gone.k" in r.json()["error"]["message"], r.text
    finally:
        await drop(u)


CONTACTS = _with("*ELEMENT_SHELL", "".join("%8d" % v for v in (1, 2, 5, 6, 7, 8)),
                 "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID", f10(7) + "face pair", f10(2, 1, 3, 3), f10(0.2), f10(0),
                 "*CONTACT_AUTOMATIC_SINGLE_SURFACE", f10(0, 0, 5), f10(0.1), f10(0),
                 "*CONTACT_AUTOMATIC_SINGLE_SURFACE", f10(4, 0, 2), f10(0.1), f10(0),
                 "*CONTACT_TIED_NODES_TO_SURFACE", f10(77, 1, 4, 3), f10(0), f10(0),
                 "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE", f10(1, 1, 3, 3), f10(0), f10(0))


@needs_bin
async def test_the_contact_pairs_come_from_the_upload_and_every_contact_has_a_row(db):
    u = await make_user(db)
    try:
        async with client() as c:
            _, url = await _setup(c, u, CONTACTS)
            h = auth(u)
            contacts = (await c.get(f"{url}/Contacts", headers=h)).json()["value"]
            rows = (await c.get(f"{url}/ContactPairs", headers=h)).json()["value"]
            brief = [(r["contact"], r["kind"], r["a"], r["b"]) for r in rows]
            assert brief == [(1, "pair", 1, 2), (2, "all", None, None), (3, "single", 1, None), (3, "single", 2, None),
                             (4, "unresolved", None, None), (5, "none", None, None)], rows
            assert {r["contact"] for r in rows} == {k["row"] for k in contacts}
            assert all(next(k for k in contacts if k["row"] == r["contact"])["type"] == r["type"] for r in rows)
            assert (rows[0]["cid"], rows[0]["title"], rows[0]["fs"], rows[0]["a_title"], rows[0]["b_title"]) == (7, "face pair", 0.2, "PCB 상판", "SPARE") and rows[3]["a_title"] == "SPARE", rows
            assert (rows[4]["side"], rows[4]["sid"], rows[4]["styp"]) == ("slave", 77, 4) and "77" in rows[4]["why"] and "같은 파트" in rows[5]["why"], rows
            assert [r["contact"] for r in (await c.get(f"{url}/ContactPairs?$filter=a eq 2 or b eq 2&$orderby=b desc,contact", headers=h)).json()["value"]] == [1, 3]
            # 업로드 때 재지 못한 덱 — 빈 표로 끝내지 않고 Notes 가 말한다(캐시 열쇠에 접촉이 들어 있어 다시 짓는다)
            f = await db.get(SessionFile, int(url.split("/")[-2]))
            f.meta = {**f.meta, "modelmeta": {k: v for k, v in f.meta["modelmeta"].items() if k != "connectivity"}}
            await db.commit()
            assert (await c.get(f"{url}/ContactPairs", headers=h)).json()["value"] == []
            notes = (await c.get(f"{url}/Notes", headers=h)).json()["value"]
            assert notes[-1]["kind"] == "contact_pairs" and "재지 못한" in notes[-1]["text"] and [n["row"] for n in notes] == list(range(1, len(notes) + 1)), notes
    finally:
        await drop(u)


async def test_contact_pairs_say_what_the_upload_did_not_measure():
    def edge(i, a, b):
        return {"contact": i, "a": a, "b": b, "cid": None, "type": "X", "title": "", "fs": 0.1}
    two = [{"type": "X", "ss_kind": "part"}, {"type": "Y", "ss_kind": "part"}]
    for mm in (None, {}, {"connectivity": {}}):
        rows, notes = store.contact_pairs(mm, two)
        assert rows == [] and "재지 못한" in notes[0]["text"] and store.contact_pairs(mm, []) == ([], [])
    rows, notes = store.contact_pairs({"connectivity": {"contact_edges": [edge(0, 1, 2)], "contacts_total": 2, "edges_truncated": True}}, two)
    assert [(r["contact"], r["kind"]) for r in rows] == [(1, "pair"), (2, "none")] and "상한" in rows[1]["why"] and "1쌍에서" in notes[0]["text"], (rows, notes)
    rows, notes = store.contact_pairs({"connectivity": {"contact_edges": [edge(0, 1, 2)], "contacts_total": 1}}, two)      # 그 뒤 인클루드가 바뀐 덱
    assert len(rows) == 1 and "어긋날 수" in notes[0]["text"], (rows, notes)
    # 파트로 푼 것이 없는 한 면 접촉 — 「모든 파트」 가 아니다
    rows, _ = store.contact_pairs({"connectivity": {"contact_edges": [], "contacts_total": 2, "single_surface": [{"contact": 0, "pids": []}, {"contact": 1, "pids": []}]}},
                                  [{"type": "X", "ss_kind": "all"}, {"type": "Y", "ss_kind": "part_set"}])
    assert [(r["contact"], r["kind"], r["type"]) for r in rows] == [(1, "all", None), (2, "none", "Y")], rows


@needs_bin
async def test_many_first_requests_build_once_and_a_long_build_answers_503(db, monkeypatch):
    u = await make_user(db)
    try:
        async with client() as c:
            _, url = await _setup(c, u, _mesh())
            h, built, go, real = auth(u), [], threading.Event(), store.run_kooremapper

            def slow(args, **k):
                built.append(args[0])
                assert go.wait(30)
                return real(args, **k)
            monkeypatch.setattr(store, "run_kooremapper", slow)
            monkeypatch.setattr(store, "BUILD_WAIT_S", 0.3)
            t = time.monotonic()
            got = await asyncio.gather(*(c.get(f"{url}/{name}", headers=h) for name in ("Nodes", "Nodes", "Elements", "SetMembers", "Nodes/$count")))
            assert time.monotonic() - t < 5
            for r in got:
                assert r.status_code == 503 and r.headers["retry-after"] == str(store.RETRY_AFTER_S) and r.json()["error"]["code"] == "Building", r.text
            assert built == ["meshtables"]
            go.set()                                                            # 큰 표를 짓는 동안에도 다른 자리에서 카드 표가 지어진다
            for _ in range(100):
                r = await c.get(f"{url}/Nodes", headers=h)
                if r.status_code != 503:
                    break
            assert r.status_code == 200 and built == ["meshtables"], (r.text, built)

            # 기다리던 이가 모두 떠난 뒤에 실패해도 까닭이 다음 요청에 간다 — 그리고 캐시에 남지 않는다
            _, other = await _setup(c, u, _mesh())
            go.clear()

            def fails(args, **k):
                built.append("fail")
                assert go.wait(30)

                class R:
                    exit_code, timed_out, stdout, stderr = 1, False, "[ERROR] 까닭 하나", ""
                return R
            monkeypatch.setattr(store, "run_kooremapper", fails)
            assert (await c.get(f"{other}/Nodes", headers=h)).status_code == 503
            go.set()
            for _ in range(100):
                if all(t.done() for t in store._BUILDS.values()):
                    break
                await asyncio.sleep(0.02)
            r = await c.get(f"{other}/Nodes", headers=h)
            assert r.status_code == 422 and "까닭 하나" in r.json()["error"]["message"] and built.count("fail") == 1, r.text
            monkeypatch.setattr(store, "run_kooremapper", real)
            monkeypatch.setattr(store, "BUILD_WAIT_S", 45)
            assert (await c.get(f"{other}/Nodes", headers=h)).status_code == 200 and not store._BUILDS
    finally:
        await drop(u)


@needs_bin
async def test_a_big_build_does_not_hold_the_seat_of_the_small_tables(db, monkeypatch):
    u = await make_user(db)
    try:
        async with client() as c:
            urls = [(await _setup(c, u, _mesh()))[1] for _ in range(3)]
            h, go, real, running = auth(u), threading.Event(), store.run_kooremapper, []

            def slow(args, **k):
                if args[0] == "meshtables":
                    running.append(1)
                    assert go.wait(30)
                return real(args, **k)
            monkeypatch.setattr(store, "run_kooremapper", slow)
            monkeypatch.setattr(store, "BUILD_WAIT_S", 0.3)
            for r in await asyncio.gather(*(c.get(f"{x}/Nodes", headers=h) for x in urls)):
                assert r.status_code == 503
            assert len(running) == 1                                            # 큰 표는 하나씩
            monkeypatch.setattr(store, "BUILD_WAIT_S", 45)
            assert (await c.get(f"{urls[0]}/Parts", headers=h)).status_code == 200
            go.set()
            for x in urls:
                assert (await c.get(f"{x}/Nodes/$count", headers=h)).text == "9"
    finally:
        await drop(u)


@needs_bin
async def test_a_wrong_binary_a_full_disk_and_a_dead_build(db, monkeypatch):
    u = await make_user(db)
    try:
        async with client() as c:
            _, url = await _setup(c, u, _mesh())
            h, real, work = auth(u), store.run_kooremapper, []

            def changed(edit):
                def run(args, **k):
                    work.append((k["cwd"], k["env"]))
                    res = real(args, **k)
                    edit(k["cwd"] / "t_nodes.tsv")
                    return res
                return run
            monkeypatch.setattr(store, "run_kooremapper", changed(lambda p: p.write_text(p.read_text().replace("nid\tx\ty", "nid\ty\tx", 1))))
            r = await c.get(f"{url}/Nodes", headers=h)
            assert r.status_code == 501 and r.json()["error"]["code"] == "BinaryMismatch", r.text
            monkeypatch.setattr(store, "run_kooremapper", changed(lambda p: p.write_text(p.read_text().rsplit("\n", 2)[0] + "\n")))
            r = await c.get(f"{url}/Nodes", headers=h)
            assert r.status_code == 422 and "줄 수가 다릅니다" in r.json()["error"]["message"], r.text
            assert work[0][1] == {"TMPDIR": str(work[0][0])} and not work[0][0].exists()                   # 임시 덱도 그 폴더에, 폴더째 지운다
            monkeypatch.setattr(store, "run_kooremapper", real)

            def full(*a):
                raise sqlite3.OperationalError("database or disk is full")
            monkeypatch.setattr(store, "_table", full)
            r = await c.get(f"{url}/Nodes", headers=h)
            assert r.status_code == 507 and r.json()["error"]["code"] == "InsufficientStorage", r.text
            monkeypatch.undo()
            left, table = [], store._table                                      # 넣은 글은 바로 지운다 — 두 벌이 겹치는 때를 줄인다
            monkeypatch.setattr(store, "_table", lambda b, es: (left.append(sorted(p.name for p in surfmesh.cache_root().parent.glob("odata/*/*/work/*.tsv"))), table(b, es))[1])
            assert (await c.get(f"{url}/Nodes/$count", headers=h)).text == "9"
            assert left == [["t_elements.tsv", "t_nodes.tsv", "t_set_members.tsv"], ["t_elements.tsv", "t_set_members.tsv"], ["t_set_members.tsv"], []], left
            # 짓다 죽은 프로세스의 자리에서 다시 짓는다
            d = max(surfmesh.cache_root().parent.glob("odata/*/*/done.json"), key=lambda p: p.stat().st_mtime_ns).parent
            (d / "done.json").unlink(), (d / "work").mkdir(), (d / "work" / "t.sqlite").write_bytes(b"x")
            assert (await c.get(f"{url}/Nodes/$count", headers=h)).text == "9" and len(left) == 8
            # 짓다 죽은 프로세스가 남긴 자리 — 하루가 지나면 지운다. 방금 짓기 시작한 자리는 둔다
            root = surfmesh.cache_root().parent / "odata" / "zz"
            for name, age in (("old", 90000), ("new", 60), ("whole", 90000)):
                (root / name / "work").mkdir(parents=True)
                if name == "whole":
                    (root / name / "done.json").write_text("{}")
                os.utime(root / name, (time.time() - age,) * 2)
            surfmesh.prune()
            assert sorted(p.name for p in root.iterdir()) == ["new", "whole"]
            shutil.rmtree(root)
    finally:
        await drop(u)


@needs_bin
async def test_a_page_stays_under_what_the_microsoft_reader_takes(db, monkeypatch):
    """줄 수보다 글자 한도에 먼저 닿으면 거기서 끊고 잇는다 — 빠지거나 겹치는 줄이 없다."""
    u = await make_user(db)
    try:
        async with client() as c:
            _, url = await _setup(c, u, _mesh())
            h = auth(u)
            whole = (await c.get(f"{url}/Nodes", headers=h)).json()["value"]
            for limit in (1, 160, 500):
                monkeypatch.setattr(store, "MAX_PAGE_BYTES", limit)
                for query in ("", "?$orderby=nid desc", "?$top=7&$skip=1", "?$count=true&$filter=nid gt 2"):
                    link, got, pages = f"{url}/Nodes{query}", [], 0
                    while link:
                        r = await c.get(link, headers=h)
                        rows, link, pages = r.json()["value"], r.json().get("@odata.nextLink"), pages + 1
                        assert rows and (len(rows) == 1 or sum(len(json.dumps(x, separators=(",", ":"))) + 1 for x in rows) <= limit) and pages < 20
                        got += rows
                    want = {"": whole, "?$orderby=nid desc": whole[::-1], "?$top=7&$skip=1": whole[1:8]}.get(query, whole[2:])
                    assert got == want and (pages > 1 or limit == 500), (limit, query, pages)
    finally:
        await drop(u)


def test_the_binary_gets_the_extra_environment(tmp_path, monkeypatch):
    from app.runner.binary import run_kooremapper
    fake = tmp_path / "k"
    fake.write_text("#!/bin/sh\necho \"$TMPDIR|$HOME\"\n")
    fake.chmod(0o755)
    monkeypatch.setattr(settings, "kooremapper_bin", fake)
    monkeypatch.setenv("HOME", "/h")
    monkeypatch.setenv("TMPDIR", "/t")
    assert run_kooremapper(["x"], env={"TMPDIR": "/w"}).stdout == "/w|/h\n" and run_kooremapper(["x"]).stdout == "/t|/h\n"
