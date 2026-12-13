# 3D 뷰어 표면 API(같은 그룹 보기 B) — 읽기 판정 · 캐시 · 꼴(파트별 · 겉면 · 자동 넘김) · 고른 파트 · 바이너리 거절의 HTTP 꼴
"""계획 docs/01-plan/features/group-view-1202.plan.md §2 B. 바이너리 `surfmesh` 가 있어야 돈다(없으면 까닭을 적고 건너뛴다)."""
from __future__ import annotations

import os
import stat
import subprocess
import sys
import uuid
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest

from app.config import settings
from group_helpers import auth, client, drop, make_user

pytestmark = pytest.mark.asyncio(loop_scope="session")


def _knows_surfmesh() -> bool:
    try:
        r = subprocess.run([str(settings.kooremapper_bin), "surfmesh"], capture_output=True, text=True, timeout=30)
    except OSError:
        return False
    return "Unknown command" not in (r.stdout + r.stderr)


needs_bin = pytest.mark.skipif(not _knows_surfmesh(), reason="이 바이너리는 surfmesh 를 모른다(새 바이너리 전)")

# 두 HEX8(파트 1 · 2)이 한 면을 맞댄다 — 파트별 경계면 12 면 = 24 삼각형, 겉면 10 면 = 20 삼각형
_NODES = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1),
          (2, 0, 0), (2, 1, 0), (2, 0, 1), (2, 1, 1)]


def _deck() -> bytes:
    # 주석 한 줄로 실행마다 다른 덱 — 캐시는 덱 지문이 열쇠라 같은 덱이면 지난 실행의 것을 맞게 꺼낸다
    L = ["*KEYWORD", f"$ {uuid.uuid4().hex}", "*NODE"] + [f"{i + 1:8d}{x:16.4f}{y:16.4f}{z:16.4f}" for i, (x, y, z) in enumerate(_NODES)]
    L += ["*PART", "BKT_LEFT", f"{1:10d}{1:10d}{1:10d}", "*PART", "BKT_RIGHT", f"{2:10d}{1:10d}{1:10d}", "*ELEMENT_SOLID"]
    L += [f"{1:8d}{1:8d}" + "".join(f"{n:8d}" for n in (1, 2, 3, 4, 5, 6, 7, 8)),
          f"{2:8d}{2:8d}" + "".join(f"{n:8d}" for n in (2, 9, 10, 3, 6, 11, 12, 7)), "*END"]
    return ("\n".join(L) + "\n").encode()


async def _setup(c, owner):
    s = (await c.post("/api/v1/sessions", json={"name": "3D"}, headers=auth(owner))).json()["data"]
    up = await c.post(f"/api/v1/sessions/{s['id']}/files", files=[("files", ("two.k", _deck())), ("files", ("n.txt", b"x\n"))],
                      headers=auth(owner))
    return s, {f["filename"]: f["id"] for f in up.json()["data"]}


@needs_bin
async def test_the_group_reads_a_cached_surface_and_its_binary(db):
    a, b, other = await make_user(db, "G1"), await make_user(db, "G1"), await make_user(db, "G2")
    try:
        async with client() as c:
            s, ids = await _setup(c, b)
            url = f"/api/v1/sessions/{s['id']}/files/{ids['two.k']}/surface-mesh"
            r = await c.get(url, headers=auth(a))
            assert r.status_code == 200, r.text
            d = r.json()["data"]
            assert (d["mode_used"], d["n_triangles"], d["fallback"], d["cache"]) == ("parts", 24, None, "miss"), d
            assert [p["pid"] for p in d["parts"]] == [1, 2] and d["faces"]["interfaces"] == 2
            assert (await c.get(url, headers=auth(a))).json()["data"]["cache"] == "hit"
            binr = await c.get("/api/v1" + d["bin_url"], headers=auth(a))
            assert binr.status_code == 200 and binr.content[:4] == b"KRSM" and len(binr.content) == d["bin_bytes"]
            assert (await c.get(url, headers=auth(other))).status_code == 404
            assert (await c.get(url + ".bin", headers=auth(other))).status_code == 404
            # 세션의 올린 파일이 바뀌면(인클루드일 수 있다) 다시 잰다
            await c.post(f"/api/v1/sessions/{s['id']}/files", files=[("files", ("more.k", b"*KEYWORD\n*END\n"))], headers=auth(b))
            assert (await c.get(url, headers=auth(a))).json()["data"]["cache"] == "miss"
            # 고른 파트만 · 겉면
            one = (await c.get(url, params={"mode": "parts", "pids": "2"}, headers=auth(a))).json()["data"]
            assert [p["pid"] for p in one["parts"]] == [2] and one["n_triangles"] == 12 and "pids=2" in one["bin_url"], one
            outer = (await c.get(url, params={"mode": "outer"}, headers=auth(a))).json()["data"]
            assert outer["mode_used"] == "outer" and outer["n_triangles"] == 20, outer
            # 기하가 없는 파일은 422 — 까닭을 말한다
            bad = await c.get(f"/api/v1/sessions/{s['id']}/files/{ids['n.txt']}/surface-mesh", headers=auth(b))
            assert bad.status_code == 422 and "표면을 만들지 못했습니다" in bad.json()["message"], bad.text
    finally:
        await drop(a, b, other)


@needs_bin
async def test_auto_falls_back_to_the_outer_surface_and_says_so_then_refuses_beyond_both_limits(db, monkeypatch):
    b = await make_user(db, "G1")
    try:
        async with client() as c:
            s, ids = await _setup(c, b)
            url = f"/api/v1/sessions/{s['id']}/files/{ids['two.k']}/surface-mesh"
            monkeypatch.setattr(settings, "surface_mesh_max_triangles", 22)
            d = (await c.get(url, headers=auth(b))).json()["data"]
            assert d["mode_used"] == "outer" and d["n_triangles"] == 20 and "24개로 상한 22" in d["fallback"], d
            assert "mode=outer" in d["bin_url"]
            monkeypatch.setattr(settings, "surface_mesh_outer_max_triangles", 10)
            monkeypatch.setattr(settings, "surface_mesh_max_triangles", 21)
            r = await c.get(url, headers=auth(b))
            assert r.status_code == 413 and "pids" in r.json()["message"], r.text
    finally:
        await drop(b)


async def test_an_old_binary_that_lacks_surfmesh_answers_501_not_500(db, tmp_path, monkeypatch):
    fake = tmp_path / "KooRemapper"
    fake.write_text("#!/bin/sh\necho 'Unknown command: '\"$1\" >&2\nexit 1\n")
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    b = await make_user(db, "G1")
    try:
        async with client() as c:
            s, ids = await _setup(c, b)
            monkeypatch.setattr(settings, "kooremapper_bin", fake)
            monkeypatch.setattr(settings, "surface_mesh_max_triangles", 4_000_001)   # 열쇠를 다른 시험과 가른다
            r = await c.get(f"/api/v1/sessions/{s['id']}/files/{ids['two.k']}/surface-mesh", headers=auth(b))
            assert r.status_code == 501 and "새 KooRemapper 바이너리" in r.json()["message"], r.text
            assert (await c.get(f"/api/v1/sessions/{s['id']}/files/{ids['two.k']}/surface-mesh",
                                params={"pids": "1,x"}, headers=auth(b))).status_code == 422
    finally:
        await drop(b)
    assert os.access(fake, os.X_OK)


def test_paths_that_yaml_would_reread_are_refused_before_the_binary_runs():
    # section 은 따옴표를 벗기지 않는다(12-02 실측) — 따옴표로 감쌀 수 없어 뜻이 바뀌는 글자가 든 경로는 부르기 전에 거절한다
    from app.runner import surfmesh
    assert surfmesh.yaml_path(Path("/data/svc/kooremapper/storage/u1/s1/main.k")).endswith("main.k")
    for bad in ("/data/a #b/m.k", '/data/a"b/m.k', "/data/a'b/m.k", "/data/a\nb/m.k", " /data/m.k"):
        with pytest.raises(surfmesh.SurfMeshError) as e:
            surfmesh.yaml_path(Path(bad))
        assert e.value.status == 422


@needs_bin
async def test_the_cache_keeps_under_its_cap_by_dropping_the_least_recently_used(db, monkeypatch):
    b = await make_user(db, "G1")
    try:
        async with client() as c:
            s, ids = await _setup(c, b)
            url = f"/api/v1/sessions/{s['id']}/files/{ids['two.k']}/surface-mesh"
            monkeypatch.setattr(settings, "surface_mesh_cache_mb", 0)     # 상한 0 — 새로 쓴 것만 남는다
            assert (await c.get(url, params={"mode": "parts"}, headers=auth(b))).json()["data"]["cache"] == "miss"
            assert (await c.get(url, params={"mode": "outer"}, headers=auth(b))).json()["data"]["cache"] == "miss"
            again = (await c.get(url, params={"mode": "parts"}, headers=auth(b))).json()["data"]
            assert again["cache"] == "miss" and again["n_triangles"] == 24, "상한을 넘었는데 오래된 항목이 남았다"
            monkeypatch.setattr(settings, "surface_mesh_cache_mb", 5000)
            assert (await c.get(url, params={"mode": "parts"}, headers=auth(b))).json()["data"]["cache"] == "hit"
    finally:
        await drop(b)
