# 작업 프로그램은 제 세션 폴더 밖을 읽지도 쓰지도 못한다 — 커널 규칙 · 물려주는 환경 · 접수 때의 경로 검사
"""사용자 결정 2026-12-22 「폴더 가두기 + 경로 검사」(`app/runner/confine.py`).

겹마다 따로 잰다 — 커널 규칙은 경로 검사를 지나지 않고 바로 불러서, 경로 검사는 커널이 없다고 한 채로. 한 겹이 다른 겹의 구멍을 가리지 않게.
"""
import os
import signal
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from sqlalchemy import select

from app.config import settings
from app.models import Job
from app.runner import confine
from app.runner.binary import run_kooremapper
from app.runner.kfile_inspect import inspect_kfile
from app.shared import storage
from app.worker import runner_loop as rl
from group_helpers import auth, client, drop, make_user

_aio = pytest.mark.asyncio(loop_scope="session")
_needs_bin = pytest.mark.skipif(not settings.kooremapper_bin.exists(), reason="KooRemapper 바이너리 없음")
_needs_kernel = pytest.mark.skipif(not confine.kernel_abi(), reason="이 커널에 Landlock 이 없다")


def _deck(title: str = "MINE", extra: str = "") -> str:
    return ("*KEYWORD\n*NODE\n" + "".join(f"{i:8d}{x:16.1f}{y:16.1f}{z:16.1f}\n" for i, (x, y, z) in enumerate(
        [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)], 1))
        + "*ELEMENT_SOLID\n" + f"{1:8d}{1:8d}" + "".join(f"{i:8d}" for i in range(1, 9)) + "\n"
        + f"*PART\n{title}\n         1         1         1\n{extra}*END\n")


# ── 경로 검사(글자만 본다) ─────────────────────────────────────────────────────
@pytest.mark.parametrize("name,base,out", [
    ("part.k", "", False), ("sub/part.k", "", False), ("../inc/part.k", "sub", False), ("a/../part.k", "", False),
    ("..part.k", "", False), ("N/mm", "", False), ("", "", False),
    ("../part.k", "", True), ("a/../../part.k", "", True), ("../../part.k", "sub", True), ("/data/part.k", "", True),
    ("..", "", True), ("..\\part.k", "", True), ("C:\\data\\part.k", "", True), (" '/data/part.k' ", "", True),
])
def test_what_counts_as_outside(name, base, out):
    assert confine.escapes(name, base) is out


def test_args_are_checked_wherever_they_nest():
    args = {"output": "../o.k", "config": {"model": "a.k", "ops": [{"file": "/x/y.k"}, {"file": "b.k"}]},
            "part_title": "/TOP/BODY", "card": "*INCLUDE\n/x/z.k\n", "note": "*MAT_ELASTIC\n         1    7.8e-9\n"}
    assert confine.outside_args(args) == ["output = ../o.k", "config.ops[0].file = /x/y.k", "card = /x/z.k"]


def test_include_names_follow_the_reader(monkeypatch):
    text = (b"\xef\xbb\xbf*INCLUDE\n$ note\n a.k \nlong/na +\nme.k\n*include_path\ninc\n*NODE\n$ * * *\n       1\n"
            b"*INCLUDE_TRANSFORM\nt.k\n         0         0\n*END\n*INCLUDE\nafter.k")
    want = [("*INCLUDE", "a.k"), ("*INCLUDE", "long/name.k"), ("*INCLUDE_PATH", "inc"), ("*INCLUDE_TRANSFORM", "t.k"),
            ("*INCLUDE_TRANSFORM", "0         0"), ("*INCLUDE", "after.k")]
    assert list(confine._include_names([text])) == want
    import io
    for size in range(1, 60):        # 덩어리 경계가 어디에 떨어져도 같다
        assert list(confine._include_names(confine._blocks(io.BytesIO(text), size))) == want, size


def test_refs_are_followed_through_the_closure(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "main.k").write_text("*INCLUDE_PATH\nsub\n*INCLUDE\none.k\n*END\n")
    (tmp_path / "sub" / "one.k").write_text("*INCLUDE\nsub/two.k\n*INCLUDE\nmain.k\n")
    (tmp_path / "sub" / "two.k").write_text("*INCLUDE\n../three.k\n")
    (tmp_path / "ok.k").write_text("*INCLUDE\nsub/fine.k\nnot_yet.k\n")
    (tmp_path / "sub" / "fine.k").write_text("*NODE\n")
    (tmp_path / "sub" / "up.k").write_text("*INCLUDE\n../ok.k\n")
    (tmp_path / "plan.json").write_text('{"parts": [{"file": "a.k", "path": "/TOP/BODY"}, {"file": "/x/b.k"}]}')
    (tmp_path / "link.k").symlink_to(tmp_path.parent)
    assert confine.outside_refs(tmp_path, {"model": "main.k"}) == ["sub/two.k → ../three.k (*INCLUDE)"]
    assert confine.outside_refs(tmp_path, {"files": ["ok.k", "sub/up.k", "missing.k"]}) == []
    assert confine.outside_refs(tmp_path, {"plan": "plan.json"}) == ["plan.json → /x/b.k (parts[1].file)"]
    (tmp_path / "out.k").symlink_to(__file__)
    assert "링크" in confine.outside_refs(tmp_path, {"model": "out.k"})[0]


# ── 커널 규칙 · 환경(경로 검사를 지나지 않고 바로 부른다) ───────────────────────────
@_needs_kernel
def test_the_child_sees_only_its_folder_and_no_api_names(tmp_path, monkeypatch):
    mine, other = tmp_path / "mine", tmp_path / "other"
    mine.mkdir(), other.mkdir()
    (other / "s.k").write_text("theirs")
    (mine / "m.k").write_text("mine")
    fake = tmp_path / "bin" / "KooRemapper"
    fake.parent.mkdir()
    fake.write_text(f"""#!/bin/sh
env | sed 's/=.*//' > names.txt
echo "$TMPDIR" > tmp.txt; echo t > "$TMPDIR/t"; cat m.k > copy.k
cat {other}/s.k > read.txt; echo x > {other}/new.k; echo x > {other}/s.k; rm -f {other}/s.k; mv m.k {other}/
cat /proc/$PPID/environ > env.txt
exit 7
""")
    fake.chmod(0o755)
    monkeypatch.setattr(settings, "kooremapper_bin", fake)
    monkeypatch.setattr(settings, "job_launcher", "")
    monkeypatch.setenv("KOORM_TEST_MARK", "x")
    monkeypatch.setenv("SOME_TOKEN", "x")
    assert rl._run_blocking("J1", ["info"], mine, tmp_path / "o", tmp_path / "e") == 7, (tmp_path / "e").read_text()
    names = set((mine / "names.txt").read_text().split())
    assert not {n for n in names if n.startswith("KOORM_") or "TOKEN" in n} and "PATH" in names, names
    assert (mine / "copy.k").read_text() == "mine"
    assert (mine / "read.txt").read_text() == "" and (mine / "env.txt").read_bytes() == b""
    assert [p.name for p in other.iterdir()] == ["s.k"] and (other / "s.k").read_text() == "theirs"
    assert not Path((mine / "tmp.txt").read_text().strip()).exists(), "임시 폴더는 끝나면 치운다"


@_needs_kernel
def test_a_program_linked_next_to_the_binary_still_runs(tmp_path, monkeypatch):
    """개발 박스의 번들 gmsh 는 저장소 dist/ 로 가는 링크다(setup-gmsh.sh)."""
    (tmp_path / "dist").mkdir(), (tmp_path / "bin" / "gmsh").mkdir(parents=True), (tmp_path / "s").mkdir()
    tool, fake = tmp_path / "dist" / "gmsh", tmp_path / "bin" / "KooRemapper"
    tool.write_text("#!/bin/sh\necho 4.14.1\n")
    (tmp_path / "bin" / "gmsh" / "gmsh.exe").symlink_to("../../dist/gmsh")
    fake.write_text(f"#!/bin/sh\n{tmp_path}/bin/gmsh/gmsh.exe\n")
    tool.chmod(0o755), fake.chmod(0o755)
    monkeypatch.setattr(settings, "kooremapper_bin", fake)
    r = run_kooremapper(["info"], cwd=tmp_path / "s", decks=[])
    assert (r.exit_code, r.stdout) == (0, "4.14.1\n"), r


def test_a_child_killed_by_a_signal_still_looks_killed(tmp_path, monkeypatch):
    fake = tmp_path / "KooRemapper"
    fake.write_text("#!/bin/sh\nkill -TERM $$\n")
    fake.chmod(0o755)
    monkeypatch.setattr(settings, "kooremapper_bin", fake)
    monkeypatch.setattr(settings, "job_launcher", "")
    assert rl._run_blocking("J2", ["info"], tmp_path, tmp_path / "o", tmp_path / "e") == -signal.SIGTERM


@_needs_kernel
def test_a_rule_that_cannot_be_set_stops_the_run(tmp_path):
    """규칙을 걸 수 있는 커널인데 걸지 못했으면 가두지 않은 채 돌리지 않는다."""
    code = ("import sys, runpy; sys.argv = ['x', '--rw', '.', '--', '/bin/true']\n"
            f"sys.path.insert(0, {str(Path(confine.__file__).parent)!r}); import confine_main as m\n"
            "m._RESTRICT = 100000\nsys.exit(m.main(sys.argv[1:]))")
    r = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 126 and "가두기" in r.stderr, (r.returncode, r.stderr)


@_needs_bin
@pytest.mark.parametrize("kernel", [True, False], ids=["kernel", "no-kernel"])
def test_reading_a_deck_does_not_reach_another_folder(tmp_path, monkeypatch, kernel):
    """업로드 때의 검사(info · modelmeta)와 표면 · 단면이 부르는 길 — 두 겹 가운데 하나만 서도 막힌다."""
    if kernel and not confine.kernel_abi():
        pytest.skip("이 커널에 Landlock 이 없다")
    if not kernel:
        monkeypatch.setattr(confine, "kernel_abi", lambda: 0)
        monkeypatch.setattr(confine, "command", lambda argv, **_: [str(settings.kooremapper_bin), *argv])
    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    mine, other = tmp_path / "1" / "A", tmp_path / "2" / "B"
    mine.mkdir(parents=True), other.mkdir(parents=True)
    (other / "s.k").write_text(_deck("THEIRS"))
    (mine / "ok.k").write_text(_deck())
    for i, ref in enumerate((str(other / "s.k"), "../../2/B/s.k")):
        (mine / f"m{i}.k").write_text(f"*KEYWORD\n*INCLUDE\n{ref}\n*END\n")
        meta = inspect_kfile(mine / f"m{i}.k")
        assert "THEIRS" not in str(meta), meta
        assert not meta.get("nodes"), meta
        (mine / "c.yaml").write_text(f"model: {mine}/m{i}.k\noutput: {mine}/o{i}\n")
        run_kooremapper(["modelmeta", str(mine / "c.yaml")], cwd=mine, decks=[mine / f"m{i}.k"], timeout=60)
        assert all("THEIRS" not in p.read_text() for p in mine.glob("o*"))
    assert inspect_kfile(mine / "ok.k")["nodes"] == 8


# ── 접수 · 실행 직전 ─────────────────────────────────────────────────────────
async def _session(c, u, files: dict[str, str]) -> str:
    sid = (await c.post("/api/v1/sessions", json={"name": "confine"}, headers=auth(u))).json()["data"]["id"]
    for name, text in files.items():
        r = await c.post(f"/api/v1/sessions/{sid}/files", files=[("files", (name, text.encode()))], headers=auth(u))
        assert r.status_code == 201, r.text
    return sid


@_needs_bin
@_aio
async def test_submission_refuses_outside_paths_and_says_why(db):
    a, b = await make_user(db), await make_user(db)
    try:
        async with client() as c:
            sb = await _session(c, b, {"s.k": _deck("THEIRS")})
            theirs = storage.session_abs_dir(b.id, sb) / "s.k"
            rel = f"../../{b.id}/{sb}/s.k"
            sa = await _session(c, a, {"a.k": _deck(), "inc.k": f"*KEYWORD\n*INCLUDE\n{rel}\n*END\n",
                                       "abs.k": f"*KEYWORD\n*INCLUDE\n{theirs}\n*END\n", "ok.k": _deck(extra="*INCLUDE\npart2.k\n")})

            async def post(args, op="strip", **kw):
                return await c.post(f"/api/v1/sessions/{sa}/jobs", json={"operation": op, "args": args, **kw}, headers=auth(a))

            base = {"model": "a.k", "keywords": ["*TITLE"]}
            for bad in (rel, str(theirs), str(theirs.parent / "new.k")):
                r = await post({**base, "output": bad})
                assert r.status_code == 422 and "세션 폴더 밖" in r.text and "output" in r.text, r.text
                r = await post({"config": {"model": "a.k", "output": bad}}, op="convert")
                assert r.status_code == 422 and "세션 폴더 밖" in r.text, r.text
                r = await c.post("/api/v1/operations/strip/validate", json={"args": {**base, "output": bad}}, headers=auth(a))
                assert r.json()["data"]["valid"] is False and "세션 폴더 밖" in r.text, r.text
            for m in ("inc.k", "abs.k"):
                r = await post({**base, "model": m, "output": "o.k", "flatten_includes": True}, allow_missing_includes=True)
                assert r.status_code == 422 and "세션 폴더 밖" in r.text and m in r.text, r.text
            # 이름만 적은 인클루드가 아직 없는 것은 그 스위치로 여전히 넘는다
            r = await post({**base, "model": "ok.k", "output": "o.k"}, allow_missing_includes=True)
            assert r.status_code == 201, r.text
            await rl._execute(r.json()["data"]["id"])
            job = (await c.get(f"/api/v1/jobs/{r.json()['data']['id']}", headers=auth(a))).json()["data"]
            assert job["status"] == "succeeded", job
            assert theirs.read_text() == _deck("THEIRS") and [p.name for p in theirs.parent.iterdir()] == ["s.k"]
    finally:
        await drop(a, b)


@_needs_bin
@_aio
@pytest.mark.parametrize("swap", [True, False], ids=["file-swapped-after-submit", "job-made-by-the-server"])
async def test_the_worker_looks_once_more_before_running(db, swap):
    a = await make_user(db)
    try:
        async with client() as c:
            sid = await _session(c, a, {"a.k": _deck()})
            d = storage.session_abs_dir(a.id, sid)
            args = {"model": "a.k", "keywords": ["*TITLE"], "output": "o.k" if swap else "../o.k"}
            if swap:
                r = await c.post(f"/api/v1/sessions/{sid}/jobs", json={"operation": "strip", "args": args}, headers=auth(a))
                jid = r.json()["data"]["id"]
                (d / "a.k").write_text("*KEYWORD\n*INCLUDE\n../../x.k\n*END\n")
            else:
                jid = os.urandom(13).hex()
                db.add(Job(id=jid, session_id=sid, user_id=a.id, operation="strip", args=args, status="queued"))
                await db.commit()
            await rl._execute(jid)
            job = (await db.execute(select(Job).where(Job.id == jid).execution_options(populate_existing=True))).scalar_one()
            assert job.status == "failed" and "세션 폴더 밖" in job.error_summary, (job.status, job.error_summary)
            assert not (d / "o.k").exists() and not (d.parent / "o.k").exists()
    finally:
        await drop(a)
