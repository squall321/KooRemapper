# 호환 빌드 스크립트(scripts/build_linux_compat.sh)의 TetGen 관문 — TetGen 든 바이너리는 깔고 스텁 바이너리는 막는다
"""왜 이 시험이 있나(2026-12-13 · 11차 통합).

build_linux_compat.sh 는 「TetGen 이 빠진 판(스텁)은 설치하지 않는다」 를 바이너리에 스텁 글 「TetGenRemesher not built」 가 있나로 가렸다.
2026-12-04(a72b69b3)부터 tetremesh 도움말이 「예전엔 패치마다 「TetGenRemesher not built」 로 실패하고 …」 를 실어, TetGen 이 든 빌드에도
그 낱말이 들어가 관문이 늘 막았다(12-13 통합 판 호환 빌드에서 잼 — 설정은 「TetGen backend: ENABLED」 · 바이너리에 TetGen 글이 있는데 「스텁」 으로
멈춤). dist-to-drive.sh --build 도 이 스크립트를 부르므로 게시가 멈춘다. 이제 회귀 시험(tools/regress/test_tetremesh_patches.py)과 같은 규칙 —
TetGen 만 가진 글 「Delaunizing vertices」 가 바이너리에 있나 — 로 가린다. 스크립트째 가짜 리포에서 돌린다(apptainer · objdump 만 가짜).
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "scripts" / "build_linux_compat.sh"

HELP_PHRASE = "예전엔 패치마다 「TetGenRemesher not built」 로 실패하고 rc 0 · 산출은 입력 그대로였다".encode()
TETGEN_BIN = b"\x7fELF ... Delaunizing vertices ... " + HELP_PHRASE + b"\n"
STUB_BIN = (b"\x7fELF ... TetGenRemesher not built. Rebuild with -DKOOREMAPPER_BUILD_TETGEN=ON (note: TetGen is AGPL v3). ... "
            + HELP_PHRASE + b"\n")


def _stub(path: Path, body: str) -> None:
    path.write_text("#!/usr/bin/env bash\n" + body, encoding="utf-8")
    path.chmod(0o755)


def _run(tmp_path: Path, built: bytes, glibc: str = "2.35") -> tuple[subprocess.CompletedProcess, Path]:
    root = tmp_path / "repo"
    (root / "scripts").mkdir(parents=True)
    shutil.copy(SCRIPT, root / "scripts" / "build_linux_compat.sh")
    appt = root / "platform" / "infra" / "apptainer"
    appt.mkdir(parents=True)
    (appt / "builder.sif").write_bytes(b"fake-sif")            # builder.def 가 없으니 다시 굽지 않는다
    (root / "build" / "linux" / "bin").mkdir(parents=True)
    (root / "platform" / "backend" / "bin").mkdir(parents=True)
    src = tmp_path / "built.bin"
    src.write_bytes(built)
    tools = tmp_path / "bin"
    tools.mkdir()
    out = root / "build" / "linux-compat" / "bin" / "KooRemapper"
    # `apptainer exec … sh -c "cmake … && cmake --build …"` 를 흉내 — 빌드 산출 자리에 주어진 바이트를 둔다
    _stub(tools / "apptainer", f'mkdir -p "{out.parent}" && cp "{src}" "{out}"\n')
    _stub(tools / "objdump", f'echo "0000000000000000      DF *UND*  0000000000000000 (GLIBC_{glibc}) memcpy"\n')
    env = {"PATH": f"{tools}:/usr/bin:/bin", "HOME": str(tmp_path)}
    p = subprocess.run(["bash", str(root / "scripts" / "build_linux_compat.sh")], cwd=root, env=env,
                       capture_output=True, text=True, timeout=60)
    return p, root


def test_a_tetgen_build_whose_help_quotes_the_stub_message_is_installed(tmp_path):
    """TetGen 이 든 바이너리는 도움말이 옛 스텁 글을 인용해도 깔린다 — 예전 관문은 그 인용에 걸려 「스텁」 으로 멈췄다."""
    p, root = _run(tmp_path, TETGEN_BIN)
    assert p.returncode == 0, p.stdout + p.stderr
    for dst in (root / "build" / "linux" / "bin" / "KooRemapper", root / "platform" / "backend" / "bin" / "KooRemapper"):
        assert dst.read_bytes() == TETGEN_BIN, dst


def test_a_stub_build_is_refused_and_not_installed(tmp_path):
    """TetGen 이 빠진 바이너리(스텁)는 깔지 않고 rc 1 — 관문의 뜻 그대로."""
    p, root = _run(tmp_path, STUB_BIN)
    assert p.returncode != 0, p.stdout
    assert "TetGen 이 링크되지 않았다" in p.stdout, p.stdout
    assert not (root / "build" / "linux" / "bin" / "KooRemapper").exists()
    assert not (root / "platform" / "backend" / "bin" / "KooRemapper").exists()


def test_the_gate_marker_is_tetgens_own_text_and_not_in_our_help():
    """관문이 찾는 글은 TetGen 소스에만 있는 글이어야 한다 — 우리 도움말 · 설명서가 그 글을 실으면 스텁 빌드가 관문을 지난다(예전 결함의 거울)."""
    m = re.search(r'grep -q "([^"]+)" "\$BIN"', SCRIPT.read_text(encoding="utf-8"))
    assert m, "build_linux_compat.sh 의 TetGen 관문 줄을 찾지 못했다"
    marker = m.group(1)
    tetgen_src = "".join(p.read_text(encoding="utf-8", errors="replace")
                         for p in (REPO / "third_party" / "tetgen").glob("*.cxx"))
    if not tetgen_src:
        pytest.skip("third_party/tetgen 소스가 없다")
    assert marker in tetgen_src, marker
    for ours in (REPO / "src" / "cli" / "HelpCatalogData.inc", REPO / "tools" / "help" / "ops_help.py",
                 REPO / "docs" / "KooRemapper_Manual.md"):
        assert marker not in ours.read_text(encoding="utf-8"), ours
