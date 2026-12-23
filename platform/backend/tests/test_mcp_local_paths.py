# 이 머신의 경로를 받는 MCP 도구는 운영자가 정한 폴더 안에서만, 누구인지 확인한 뒤에 디스크를 만진다
"""도구 다섯(upload_local_path · save_result_to_path · attach_render · attach_cad · attach_cae_package)은 부르는 사람이 아니라 서버의
권한으로 읽고 쓴다(`KOORM_MCP_READ_ROOTS` · `KOORM_MCP_WRITE_ROOTS`). MCP 서버는 그쪽 venv 로 잰다(`mcp_probe.py local`)."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

PLATFORM = Path(__file__).resolve().parents[2]
MCP_PY = PLATFORM / "mcp_server" / "venv" / "bin" / "python"
pytestmark = pytest.mark.skipif(not MCP_PY.exists(), reason="MCP venv 없음(platform/mcp_server/venv)")


@pytest.fixture(scope="module")
def got(tmp_path_factory) -> tuple[dict, Path]:
    base = tmp_path_factory.mktemp("local")
    for d in ("read/dir", "read/dirlink", "reader", "write", "out"):
        (base / d).mkdir(parents=True)
    for f, t in {"read/a.k": "MINE", "read/dir/r.json": "R1", "out/s.k": "THEIRS", "reader/s.k": "THEIRS", "write/w.k": "THEIRS"}.items():
        (base / f).write_text(t)
    (base / "read/link.k").symlink_to(base / "out/s.k")
    (base / "read/dirlink/x.k").symlink_to(base / "out/s.k")
    r = subprocess.run([str(MCP_PY), "-I", str(Path(__file__).with_name("mcp_probe.py")), "local", str(base)],
                       capture_output=True, text=True, timeout=120,
                       env={"PATH": "/usr/bin:/bin", "KOORM_MCP_READ_ROOTS": f"{base}/read", "KOORM_MCP_WRITE_ROOTS": f"{base}/write"})
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout.strip().splitlines()[-1]), base


def test_reading_stays_inside_the_folder_the_operator_named(got):
    c, _ = got
    for name in ("upload_in", "attach_render_in", "attach_cad_in", "attach_cae_package_in"):
        assert c[name]["error"] is None and "MINE" in c[name]["sent"][0][1], (name, c[name])
    for name in ("attach_render_folder", "attach_cad_folder"):
        assert c[name]["error"] is None and "r.json" in c[name]["sent"][0][1], (name, c[name])
    for name in ("upload_out", "upload_out_missing", "upload_link", "upload_dots", "upload_prefix", "upload_write_root", "unset_read",
                 "attach_render_out", "attach_cad_out", "attach_cae_package_out", "attach_render_folder_link", "attach_cad_folder_link"):
        assert c[name]["sent"] == [] and "KOORM_MCP_READ_ROOTS" in c[name]["error"], (name, c[name])
    assert c["upload_out"]["error"] == c["upload_out_missing"]["error"], "밖에 그 파일이 있는지를 말하지 않는다"
    assert "not found" in c["upload_missing"]["error"]
    assert 'filename="a.k"' in c["upload_slash"]["sent"][0][1]


def test_only_absolute_folders_open_and_the_whole_disk_does_not(got):
    c, _ = got
    for name in ("knob_root", "knob_relative"):
        assert c[name]["sent"] == [] and "정한 폴더가 없습니다" in c[name]["error"], (name, c[name])
    assert c["knob_spaced"]["error"] is None, c["knob_spaced"]


def test_writing_stays_inside_its_own_folder(got):
    c, base = got
    assert c["save_in"]["error"] is None and (base / "write/new/o.k").read_text() == "RESULT"
    for name in ("save_folder", "save_slash"):
        assert "파일 이름까지" in c[name]["error"] and not (base / "write/d").exists(), (name, c[name])
    for name in ("save_out", "save_read_root", "unset_write"):
        assert "KOORM_MCP_WRITE_ROOTS" in c[name]["error"], (name, c[name])
    assert (base / "read/a.k").read_text() == "MINE" and [p.name for p in (base / "out").iterdir()] == ["s.k"]
    assert not (base / "write/x.k").exists()


def test_the_disk_is_not_looked_at_before_the_caller_is_known(got):
    c, _ = got
    assert c["no_token"]["sent"] == [] and c["no_token"]["error"] == c["no_token_missing"]["error"], c["no_token"]
