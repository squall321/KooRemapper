# 솔버 내보내기의 플랫폼 쪽 — REST 로 걸고 실제 바이너리로 돌려, 종료 코드 3 이 성공 + 경고인지 · 다른 op 의 3 은 실패 그대로인지
"""사용자 결정 12-22 「잡은 성공이고 경고에 「근사 N · 못 옮김 N」 을 싣는다. 종료 코드 3 은 그대로 남는다. 새 상태 낱말을 만들지 않는다.」"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest
import ulid

from app.config import settings
from app.models import Job
from app.runner import export_solver
from app.shared import storage
from app.worker import runner_loop
from group_helpers import auth, client, drop, make_user

_aio = pytest.mark.asyncio(loop_scope="session")


def _knows() -> bool:
    try:
        return export_solver.binary_knows()
    except (OSError, subprocess.SubprocessError):
        return False


needs_bin = pytest.mark.skipif(not _knows(), reason="이 바이너리는 export_solver 를 모른다(새 바이너리 전)")


def f10(*v):
    return "".join("%10s" % x for x in v)


def _deck(material=True) -> bytes:
    nodes = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
    out = ["*KEYWORD", "*NODE"] + ["%8d%16.4f%16.4f%16.4f" % (i + 1, *p) for i, p in enumerate(nodes)]
    out += ["*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % i for i in range(1, 9))]
    if material:
        out += ["*PART", "PCB", f10(1, 1, 1), "*SECTION_SOLID", f10(1, 1), "*MAT_ELASTIC", f10(1, "1.0e-9", 1000.0, 0.3), "*CONTROL_TERMINATION", f10(0.001)]
    return ("\n".join(out + ["*END"]) + "\n").encode()


async def _session(c, u, files: dict[str, bytes]) -> str:
    sid = (await c.post("/api/v1/sessions", json={"name": "내보내기"}, headers=auth(u))).json()["data"]["id"]
    up = await c.post(f"/api/v1/sessions/{sid}/files", files=[("files", (n, b)) for n, b in files.items()], headers=auth(u))
    assert up.status_code in (200, 201), up.text
    return sid


async def _export(c, u, sid, **body):
    return await c.post(f"/api/v1/sessions/{sid}/export_solver", json=body, headers=auth(u))


def test_names_match_what_the_binary_would_pick():
    assert export_solver.output_names("a.k", "abaqus") == ("a_abaqus.inp", "a_abaqus_export.json", None)
    assert export_solver.output_names("sub/b.v2.key", "gmsh") == ("sub/b.v2_gmsh.msh", "sub/b.v2_gmsh_export.json", None)
    assert export_solver.output_names("x.y/deck", "openradioss") == ("x.y/deck_openradioss.k", "x.y/deck_openradioss_export.json", None)
    assert export_solver.output_names("sub/a.k", "ansys") == ("sub/a_ansys.cdb", "sub/a_ansys_export.json", "sub/a_ansys_loads.inp")


@needs_bin
@_aio
async def test_partial_export_succeeds_with_the_counts_as_a_warning(db):
    u = await make_user(db)
    try:
        async with client() as c:
            sid = await _session(c, u, {"a.k": _deck()})
            for target, ext in export_solver.EXTENSIONS.items():
                r = await _export(c, u, sid, model="a.k", target=target)
                assert r.status_code == 201, r.text
                job = r.json()["data"]
                assert (job["operation"], job["status"]) == ("export_solver", "queued")
                assert job["export"] == {"file": f"a_{target}.{ext}", "report": f"a_{target}_export.json",
                                         "loads_file": "a_ansys_loads.inp" if target == "ansys" else None, "outputs": f"/api/v1/jobs/{job['id']}/outputs"}
                await runner_loop._execute(job["id"])
                done = (await c.get(f"/api/v1/jobs/{job['id']}", headers=auth(u))).json()["data"]
                mesh_only = target == "gmsh"                         # 메시만 담는 형식 — 재질 · 해석 설정은 「뜻 없음」 이고 0 으로 끝난다(사용자 결정 12-22)
                assert (done["status"], done["exit_code"], done["progress"], done["error_summary"]) == ("succeeded", 0 if mesh_only else 3, 100, None), done
                outs = {f["filename"]: f["id"] for f in (await c.get(job["export"]["outputs"], headers=auth(u))).json()["data"]}
                assert {job["export"]["file"], job["export"]["report"]} <= set(outs)
                got = await c.get(f"/api/v1/sessions/{sid}/files/{outs[job['export']['report']]}/download", headers=auth(u))
                n = got.json()["summary"]
                if mesh_only:
                    assert (n["approx"], n["dropped"], done["warnings"]) == (0, 0, None) and n["ignored"] > 0, (n, done)
                    continue
                assert n["approx"] + n["dropped"] > 0
                assert done["warnings"][0].startswith(f"근사 {n['approx']} · 못 옮김 {n['dropped']} — {target} "), done["warnings"]
                assert job["export"]["report"] in done["warnings"][0]
                # 요약 뒤에는 바이너리의 [WARN] 줄(키워드마다)이 이어진다 — 요약은 한 번만(사용자 결정 12-23 「작업 경고로 올린다」)
                assert any(w.startswith("*") and ("approx" in w or "dropped" in w) for w in done["warnings"][1:]), done["warnings"]
                assert sum(w.startswith("근사 ") for w in done["warnings"]) == 1, done["warnings"]
            rows = (await c.get(f"/api/v1/sessions/{sid}/jobs", headers=auth(u))).json()["data"]["items"]                      # 이력
            assert len(rows) == 4 and sorted((x["status"], x["exit_code"], bool(x["warnings"])) for x in rows) == [("succeeded", 0, False)] + [("succeeded", 3, True)] * 3
            # 보고는 그대로 덱 표 주소로도 읽힌다
            r = await c.get(f"/api/v1/sessions/{sid}/files/{outs[job['export']['report']]}/odata/ExportCards/$count", headers=auth(u))
            assert r.status_code == 200 and int(r.text) == n["blocks"]
    finally:
        await drop(u)


@needs_bin
@_aio
async def test_strict_writes_no_file_and_a_clean_deck_has_no_warning(db):
    u = await make_user(db)
    try:
        async with client() as c:
            sid = await _session(c, u, {"a.k": _deck(), "mesh.k": _deck(material=False)})
            root = storage.session_abs_dir(u.id, sid)
            job = (await _export(c, u, sid, model="a.k", target="abaqus", strict=True)).json()["data"]
            await runner_loop._execute(job["id"])
            done = (await c.get(f"/api/v1/jobs/{job['id']}", headers=auth(u))).json()["data"]
            assert (done["status"], done["exit_code"]) == ("failed", 1) and "strict" in done["error_summary"], done
            assert done["warnings"] and not any(w.startswith("근사 ") for w in done["warnings"]), done      # 멈춘 까닭의 키워드 줄만 — 「파일을 썼다」 는 요약은 없다
            assert not (root / "a_abaqus.inp").exists() and (root / "a_abaqus_export.json").exists()
            job = (await _export(c, u, sid, model="mesh.k", target="gmsh", strict=True)).json()["data"]
            await runner_loop._execute(job["id"])
            done = (await c.get(f"/api/v1/jobs/{job['id']}", headers=auth(u))).json()["data"]
            assert (done["status"], done["exit_code"], done["warnings"]) == ("succeeded", 0, None), done
            assert (await _export(c, u, sid, model="mesh.k", target="gmsh")).status_code == 201        # 앞 내보내기의 산출은 덮어도 된다
    finally:
        await drop(u)


@needs_bin
@_aio
async def test_only_the_includes_of_the_model_can_stop_an_export(db):
    """빠진 인클루드는 내보낼 덱이 (여러 겹이어도) 쓰는 것만 막는다 — 세션의 다른 덱은 상관없다. 칸을 주면 걸리고, 그때의 까닭은 잡이 말한다."""
    u = await make_user(db)
    inc = lambda *names: ("*KEYWORD\n" + "".join(f"*INCLUDE\n{n}\n" for n in names) + "*END\n").encode()
    try:
        async with client() as c:
            sid = await _session(c, u, {"a.k": _deck(), "other.k": inc("nope.k"), "top.k": inc("mid/one.k"), "mid/one.k": inc("mid/two.k"), "mid/two.k": inc("deep.k"),
                                        "good.k": _deck(), "whole.k": inc("good.k"), "sub/m.k": inc("two.k"), "sub/two.k": _deck()})
            jobs = f"/api/v1/sessions/{sid}/jobs"
            for model in ("a.k", "whole.k", "sub/m.k"):                  # 인클루드는 덱의 폴더에서 먼저 찾는다(바이너리와 같다) — mid/two.k 가 아니라 sub/two.k
                assert (await _export(c, u, sid, model=model, target="gmsh")).status_code == 201, model
                r = await c.post(jobs, json={"operation": "export_solver", "args": {"model": model, "target": "gmsh"}}, headers=auth(u))
                assert r.status_code == 201, r.text
            for model, names in (("other.k", ["other.k → nope.k"]), ("top.k", ["mid/two.k → deep.k"])):
                r = await _export(c, u, sid, model=model, target="gmsh")
                assert r.status_code == 422 and all(n in r.text for n in names) and (model == "other.k") == ("nope.k" in r.text), r.text
                assert "allow_missing_includes" in r.text and "실패" in r.text, r.text
            r = await _export(c, u, sid, model="other.k", target="gmsh", allow_missing_includes=True)
            assert r.status_code == 201, r.text
            job = r.json()["data"]
            await runner_loop._execute(job["id"])
            done = (await c.get(f"/api/v1/jobs/{job['id']}", headers=auth(u))).json()["data"]
            assert (done["status"], done["exit_code"]) == ("failed", 1) and "nope.k" in done["error_summary"], done
            # 다른 op 은 예전 그대로 — 쓰는 덱에 빠진 것이 없어도 세션의 빠진 인클루드가 막는다
            r = await c.post(jobs, json={"operation": "info", "args": {"mesh_file": "a.k"}}, headers=auth(u))
            assert r.status_code == 422 and "nope.k" in r.text, r.text
    finally:
        await drop(u)


@needs_bin
@_aio
async def test_ansys_loads_file_is_an_output_and_its_row_goes_with_it(db):
    """시간 하중이 있는 덱의 ANSYS 산출은 셋이고, 하중을 뺀 덱을 다시 내면 앞 실행의 하중 파일이 디스크에서도 목록에서도 사라진다."""
    u = await make_user(db)
    loaded = _deck().replace(b"*END", b"\n".join([b"*INITIAL_VELOCITY_NODE", f10(1, 0, 0, -1.0).encode(), b"*END"]))
    try:
        async with client() as c:
            sid = await _session(c, u, {"a.k": loaded})
            root = storage.session_abs_dir(u.id, sid)

            async def names():
                job = (await _export(c, u, sid, model="a.k", target="ansys")).json()["data"]
                await runner_loop._execute(job["id"])
                assert (await c.get(f"/api/v1/jobs/{job['id']}", headers=auth(u))).json()["data"]["status"] == "succeeded"
                outs = {f["filename"]: f["id"] for f in (await c.get(job["export"]["outputs"], headers=auth(u))).json()["data"]}
                return job["export"], outs
            export, outs = await names()
            assert {export["file"], export["report"], export["loads_file"]} <= set(outs), outs
            got = await c.get(f"/api/v1/sessions/{sid}/files/{outs[export['loads_file']]}/download", headers=auth(u))
            assert got.status_code == 200 and "IC," in got.text
            rep = await c.get(f"/api/v1/sessions/{sid}/files/{outs[export['report']]}/download", headers=auth(u))
            assert rep.json()["loads_file"] == export["loads_file"]
            (root / "a.k").write_bytes(_deck(material=False))                                        # 하중을 뺀 덱
            export, outs = await names()
            assert export["loads_file"] not in outs and {export["file"], export["report"]} <= set(outs), outs
            assert not (root / export["loads_file"]).exists()
            files = (await c.get(f"/api/v1/sessions/{sid}/files", headers=auth(u))).json()["data"]
            files = files["items"] if isinstance(files, dict) else files
            assert {f["filename"] for f in files} == {"a.k", export["file"], export["report"]} | {f["filename"] for f in files if f["kind"] == "generated"}, files
    finally:
        await drop(u)


@_aio
async def test_only_this_op_and_only_with_its_own_report(db, monkeypatch):
    """3 이라는 수만으로는 성공이 아니다 — 다른 op 의 3 · 보고 없는 3 · 앞 잡이 남긴 보고 · 파일을 못 쓴 보고."""
    u = await make_user(db)
    good = {"format": export_solver.REPORT_FORMAT, "version": 1, "target": "gmsh", "exit_code": 3, "output_written": True, "summary": {"approx": 2, "dropped": 1}}
    try:
        async with client() as c:
            sid = await _session(c, u, {"a.k": _deck()})
            root = storage.session_abs_dir(u.id, sid)

            async def run(op, args, writes: dict, rc=3, before=None):
                job = Job(id=ulid.new().str, session_id=sid, user_id=u.id, operation=op, args=args, status="queued", warnings=before)
                db.add(job)
                await db.commit()

                def fake(job_id, argv, cwd, out, err):
                    out.write_text("[ERROR] 멈춤\n")
                    err.write_text("")
                    for name, text in writes.items():
                        (cwd / name).write_text(text)
                    return rc
                monkeypatch.setattr(runner_loop, "_run_blocking", fake)
                await runner_loop._execute(job.id)
                await db.refresh(job)
                return job
            ex = {"model": "a.k", "target": "gmsh"}
            db_args = {"config": {"model": "a.k", "output": "a_db.k", "preset": "all", "dt": 0.001, "dt_plot": 0.01}}
            for op, args, writes in (("database", db_args, {"r_export.json": json.dumps(good)}), (export_solver.OPERATION, ex, {}),
                                     (export_solver.OPERATION, ex, {"r_export.json": "{"}), (export_solver.OPERATION, ex, {"r_export.json": "[]"}),
                                     (export_solver.OPERATION, ex, {"r_export.json": json.dumps({**good, "output_written": False})}),
                                     (export_solver.OPERATION, ex, {"r_export.json": json.dumps({**good, "exit_code": 1})}),
                                     (export_solver.OPERATION, ex, {"r_export.json": json.dumps({**good, "format": "x"})}),
                                     (export_solver.OPERATION, ex, {"r_export.json": json.dumps({k: v for k, v in good.items() if k != "summary"})}),
                                     (export_solver.OPERATION, {**ex, "report": "mine.txt"}, {"mine.txt": "x"})):
                job = await run(op, args, writes)
                assert (job.status, job.exit_code) == ("failed", 3) and job.error_summary.startswith("exit 3: ") and not job.warnings, (op, writes, job.status)
            (root / "r_export.json").write_text(json.dumps(good))
            assert (await run(export_solver.OPERATION, ex, {"a_gmsh.msh": "x"})).status == "failed"                 # 이번에 쓴 보고가 아니다
            for args, name in ((ex, "r_export.json"), ({**ex, "report": "mine.txt"}, "mine.txt")):
                job = await run(export_solver.OPERATION, args, {name: json.dumps(good)}, before=["덱이 정의되지 않은 것을 가리킵니다"])
                assert (job.status, job.exit_code, job.error_summary) == ("succeeded", 3, None)
                assert job.warnings == [f"근사 2 · 못 옮김 1 — gmsh 파일은 썼지만 뜻이 달라졌거나 빠진 카드가 있습니다. 카드마다의 까닭은 {name} 에 있습니다.",
                                        "덱이 정의되지 않은 것을 가리킵니다"]
            assert (await run(export_solver.OPERATION, ex, {"r_export.json": json.dumps(good)}, rc=1)).status == "failed"

            class Always(set):                                   # 도는 사이 취소된 잡
                def __contains__(self, x):
                    return True
            monkeypatch.setattr(runner_loop, "_CANCELED", Always())
            assert (await run(export_solver.OPERATION, ex, {"r_export.json": json.dumps(good)})).status == "canceled"
    finally:
        await drop(u)


@needs_bin
@_aio
async def test_refusals_before_the_queue(db, monkeypatch, tmp_path):
    u, other = await make_user(db), await make_user(db)
    try:
        async with client() as c:
            sid = await _session(c, u, {"a.k": _deck(), "inc.k": _deck().replace(b"*END", b"*INCLUDE\nnope.k\n*END"), "a_gmsh.msh": b"x", "sub_openradioss.k": _deck(), "b.k": _deck(), "b_ansys_loads.inp": b"x"})
            for body, code in (({"model": "a.k", "target": "nastran"}, 422), ({"model": "a.k"}, 422), ({"model": "", "target": "gmsh"}, 422),
                               ({"model": "zz.k", "target": "ansys"}, 422), ({"model": "inc.k", "target": "ansys"}, 422),
                               ({"model": "a.k", "target": "gmsh"}, 409), ({"model": "sub.k", "target": "openradioss"}, 409),
                               ({"model": "b.k", "target": "ansys"}, 409)):
                r = await _export(c, u, sid, **body)
                assert r.status_code == code, (body, r.text)
            assert (await _export(c, other, sid, model="a.k", target="ansys")).status_code == 404
            assert (await c.post(f"/api/v1/sessions/{sid}/export_solver", json={"model": "a.k", "target": "ansys"})).status_code == 401
            generic = {"operation": "export_solver", "args": {"model": "a.k", "target": "ansys"}}
            old = tmp_path / "KooRemapper"
            old.write_text("#!/bin/sh\necho '[ERROR] Unknown command'\nexit 1\n")
            stuck = tmp_path / "stuck"
            stuck.write_text("#!/bin/sh\nexit 126\n")
            old.chmod(0o755), stuck.chmod(0o755)
            for path, code in ((old, 501), (tmp_path / "none", 503), (stuck, 503)):
                monkeypatch.setattr(settings, "kooremapper_bin", path)
                for r in (await _export(c, u, sid, model="a.k", target="ansys"), await c.post(f"/api/v1/sessions/{sid}/jobs", json=generic, headers=auth(u))):
                    assert r.status_code == code and "바이너리" in r.json()["message"], r.text
            assert (await c.get(f"/api/v1/sessions/{sid}/jobs", headers=auth(u))).json()["data"]["total"] == 0
    finally:
        await drop(u, other)


def test_every_layer_offers_the_same_targets():
    """REST 스키마 · 카탈로그 · 러너의 확장자 표 · MCP 도구가 같은 대상을 말한다."""
    import ast
    import json
    import pathlib
    from typing import get_args

    from app.modules.jobs.schemas import ExportSolverCreate
    from app.runner import export_solver as xs

    platform = pathlib.Path(__file__).resolve().parents[2]
    rest = set(get_args(ExportSolverCreate.model_fields["target"].annotation))
    ops = json.loads((platform / "core/kooremapper_core/catalog_data.json").read_text(encoding="utf-8"))
    ops = ops["operations"] if isinstance(ops, dict) else ops
    op = next(o for o in ops if o["name"] == xs.OPERATION)
    catalog = next(set(p["enum"]) for p in op["params"] if p["name"] == "target")
    tree = ast.parse((platform / "mcp_server/server.py").read_text(encoding="utf-8"))
    mcp = next(set(ast.literal_eval(n.value)) for n in tree.body
               if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "EXPORT_TARGETS")
    assert rest == catalog == mcp == set(xs.EXTENSIONS)
