# 게시가 컨테이너에서 못 도는 바이너리를 내보내지 않는다 — glibc 관문(P0-4)
"""왜 이 시험이 있나 (2026-09-25, 덱 계약 2차 P0-4).

09-24 에 다른 세션이 호스트 cmake 로 빌드해 `platform/backend/bin/KooRemapper` 가 GLIBC_2.38 을
요구하고 있었다. 그대로 게시했으면 폐쇄망 운영에 **실행 자체가 안 되는** 바이너리가 나갔다.
예전 `dist-to-drive.sh` 는 그 값을 BUILD_INFO 에 **적기만** 했다 — 거절 분기가 한 줄도 없었다.

상한이 2.36 이 아니라 **2.35** 인 이유(2026-09-25 실측 `ldd --version`).
  SmartTwinPreprocessor.sif  2.35   ← pyKooCAE REMAP 체인이 돌리는 그것. 가장 낮다
  cli.sif                    2.36
  api.sif / mcp.sif          2.41
계획서의 "2.37 이상 거절" 은 두 칸 느슨하다 — 2.36 을 요구하는 바이너리는 그 관문을 통과하고도
REMAP 체인에서 죽는다. 그래서 **2.36 도 거절**하는지를 여기서 못 박는다.
"""
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
PLATFORM = BACKEND.parent
SCRIPTS = PLATFORM / "infra" / "scripts"


def _stub(path: Path, body: str) -> Path:
    path.write_text("#!/usr/bin/env bash\n" + body, encoding="utf-8")
    path.chmod(0o755)
    return path


def _tree(tmp_path, *, glibc: str | None, cli_md5: str | None = None):
    """dist-to-drive.sh 를 **스크립트째** 돌릴 수 있는 가짜 리포. objdump·rclone·apptainer 만 가짜다.

    `cli_md5` 를 주면 `cli.sif` 가 있는 것처럼 꾸미고, 가짜 apptainer 가 그 안의 바이너리
    md5 로 그 값을 내놓는다. None 이면 cli.sif 를 두지 않는다(관문이 조용해야 한다).
    """
    root = tmp_path / "repo"
    scripts = root / "platform" / "infra" / "scripts"
    scripts.mkdir(parents=True)
    shutil.copy(SCRIPTS / "dist-to-drive.sh", scripts / "dist-to-drive.sh")
    (root / "platform" / ".env").write_text("KOORM_DRIVE_REMOTE=Stub:KooRemapper/dist\n",
                                            encoding="utf-8")
    binp = root / "platform" / "backend" / "bin" / "KooRemapper"
    binp.parent.mkdir(parents=True)
    binp.write_bytes(b"\x7fELF fake binary\n")
    dist = root / "platform" / "frontend" / "dist"
    dist.mkdir(parents=True)
    (dist / "index.html").write_text("<html></html>", encoding="utf-8")
    (dist / "index.portal.html").write_text("<html></html>", encoding="utf-8")
    # 제3자 고지 · 라이선스 원문(2026-12-04) — 게시가 판에 싣는다(없으면 멈춘다)
    (root / "THIRD_PARTY_NOTICES.md").write_text("# notices\n", encoding="utf-8")
    (root / "LICENSE").write_text("MIT License\n", encoding="utf-8")   # 이 리포의 MIT 원문(2026-12-05)
    (root / "licenses").mkdir()
    (root / "licenses" / "gmsh-LICENSE.txt").write_text("gmsh license\n", encoding="utf-8")
    (root / "third_party" / "tetgen").mkdir(parents=True)
    (root / "third_party" / "tetgen" / "LICENSE").write_text("TetGen License\n", encoding="utf-8")

    if cli_md5 is not None:
        appt = root / "platform" / "infra" / "apptainer"
        appt.mkdir(parents=True)
        (appt / "cli.sif").write_bytes(b"fake-sif")

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    if cli_md5 is not None:
        # `apptainer exec <sif> md5sum <path>` 만 흉내낸다.
        _stub(bin_dir / "apptainer",
              f'if [ "${{1:-}}" = "exec" ]; then echo "{cli_md5}  /opt/kooremapper/bin/KooRemapper"; fi\n'
              'exit 0\n')
    rclone_log = tmp_path / "rclone.calls"
    # ⚠ 스텁이 스테이지를 **떠 둔다.** dist-to-drive.sh 는 mktemp + trap 으로 스테이지를 지우므로,
    # 올라간 tar 안을 열어 보려면 rclone 이 불린 그 순간에 사본을 남겨야 한다.
    capture = tmp_path / "uploaded"
    _stub(bin_dir / "rclone",
          f'echo "$*" >> "{rclone_log}"\n'
          f'if [ "${{1:-}}" = "copy" ]; then\n'
          f'  for a in "$@"; do case "$a" in /*/) [ -d "$a" ] && mkdir -p "{capture}" && cp -a "$a". "{capture}/" ;; esac; done\n'
          f'fi\nexit 0\n')
    if glibc is not None:
        # objdump -T 의 실제 출력 모양을 흉내낸다(심볼 여러 개 + 여러 버전).
        _stub(bin_dir / "objdump",
              'cat <<EOF\n'
              '0000000000000000      DF *UND*  0000000000000000  GLIBC_2.2.5 memcpy\n'
              '0000000000000000      DF *UND*  0000000000000000  GLIBC_2.14  memmove\n'
              f'0000000000000000      DF *UND*  0000000000000000  GLIBC_{glibc}  someSym\n'
              'EOF\n')
    return root, scripts, bin_dir, rclone_log, capture


def _run(root, scripts, bin_dir, *args):
    # ⚠ PATH 에서 실제 objdump 를 가린다 — 가짜를 앞에 두는 것으로는 부족하고, 스텁을 안 만든
    # 경우(glibc=None)에 진짜가 잡히면 '알 수 없음' 갈래를 시험할 수 없다.
    env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(root)}
    return subprocess.run(["bash", str(scripts / "dist-to-drive.sh"), *args],
                          capture_output=True, text=True, cwd=str(root), env=env, timeout=300)


@pytest.mark.parametrize("glibc,ok", [
    ("2.34", True),    # compat 빌더(debian:12) 산출물의 실제 값
    ("2.35", True),    # 상한과 같다 — 통과해야 한다
    ("2.36", False),   # ⚠ cli.sif 는 되지만 SmartTwinPreprocessor.sif(2.35)에서 죽는다
    ("2.38", False),   # 09-24 사고의 그 값(호스트 cmake)
    ("2.41", False),
])
def test_the_gate_uses_the_lowest_consumer_not_cli_sif(tmp_path, glibc, ok):
    root, scripts, bin_dir, rclone_log, _cap = _tree(tmp_path, glibc=glibc)
    r = _run(root, scripts, bin_dir)
    if ok:
        assert r.returncode == 0, f"GLIBC_{glibc} 를 거절했다 — {r.stdout[-400:]} {r.stderr[-300:]}"
        assert f"GLIBC_{glibc} <= 2.35" in r.stdout, r.stdout[-300:]
    else:
        assert r.returncode != 0, f"GLIBC_{glibc} 를 통과시켰다 — {r.stdout[-400:]}"
        assert f"GLIBC_{glibc} 를 요구한다" in r.stdout, r.stdout[-300:]
        # ⚠ 거절이 **업로드 전**이어야 의미가 있다. 올린 뒤 거절하면 이미 나간 것이다.
        assert not rclone_log.exists(), f"거절했는데 rclone 을 불렀다 — {rclone_log.read_text()}"


def test_an_unknown_glibc_is_refused_by_default(tmp_path):
    """확인 못 한 것을 게시하지 않는다. 폐쇄망(binutils 없음)에서 조용히 통과하면 관문이 없는 것과 같다."""
    root, scripts, bin_dir, rclone_log, _cap = _tree(tmp_path, glibc=None)
    r = _run(root, scripts, bin_dir)
    assert r.returncode != 0, f"확인 못 한 채 게시했다 — {r.stdout[-400:]}"
    assert "확인할 수 없다" in r.stdout, r.stdout[-300:]
    assert not rclone_log.exists(), "거절했는데 rclone 을 불렀다"


def test_the_escape_hatch_is_explicit(tmp_path):
    """알고 넘기는 길은 있어야 한다 — 다만 **게시 명령에 흔적이 남는** 플래그여야 한다."""
    root, scripts, bin_dir, rclone_log, _cap = _tree(tmp_path, glibc=None)
    r = _run(root, scripts, bin_dir, "--allow-unknown-glibc")
    assert r.returncode == 0, f"{r.stdout[-400:]} {r.stderr[-300:]}"
    assert "--allow-unknown-glibc 로 넘어간다" in r.stdout, r.stdout[-300:]
    assert rclone_log.exists(), "통과했는데 업로드하지 않았다"


def test_the_build_info_records_the_limit_it_used(tmp_path):
    """BUILD_INFO 가 '컨테이너 허용' 을 적는데 그 숫자가 관문과 달라지면 다음 사람이 속는다."""
    root, scripts, bin_dir, _log, capture = _tree(tmp_path, glibc="2.34")
    r = _run(root, scripts, bin_dir, "--dry-run")
    assert r.returncode == 0, f"{r.stdout[-400:]} {r.stderr[-300:]}"
    assert "실사용 상한: <= GLIBC_2.35" in r.stdout, r.stdout[-600:]
    assert "SmartTwinPreprocessor.sif" in r.stdout, "어느 컨테이너 기준인지 안 적었다"


def test_build_info_is_not_duplicated_inside_the_binary_tar(tmp_path):
    """받는 쪽은 BUILD_INFO 를 bin/ 에 내려놓는다 — 그것이 tar 에도 실리면 **옛 것**이 섞인다.

    ⚠ `--dry-run` 으로는 못 본다(tar 의 **내용**을 찍지 않는다 — 처음에 그렇게 써서 헛통과했다).
    실제로 업로드를 태우고 rclone 스텁이 떠 둔 tar 를 열어 본다."""
    import tarfile

    root, scripts, bin_dir, _log, capture = _tree(tmp_path, glibc="2.34")
    stale = root / "platform" / "backend" / "bin" / "BUILD_INFO.txt"
    stale.write_text("commit        : deadbeef_STALE\n", encoding="utf-8")
    r = _run(root, scripts, bin_dir)
    assert r.returncode == 0, f"{r.stdout[-400:]} {r.stderr[-300:]}"
    tgz = capture / "koorm-bin.tar.gz"
    assert tgz.is_file(), f"업로드된 tar 를 못 떠 왔다 — {sorted(p.name for p in capture.glob('*')) if capture.exists() else '없음'}"
    with tarfile.open(tgz) as tf:
        names = tf.getnames()
    assert "bin/KooRemapper" in names, names
    assert "bin/BUILD_INFO.txt" not in names, f"옛 BUILD_INFO 가 tar 에 실렸다 — {names}"
    # 그리고 게시물에는 **새로 만든** BUILD_INFO 가 따로 올라가 있어야 한다
    published = capture / "BUILD_INFO.txt"
    assert published.is_file(), "BUILD_INFO.txt 가 게시물에 없다"
    assert "deadbeef_STALE" not in published.read_text(encoding="utf-8")


def test_the_stage_carries_third_party_notices(tmp_path):
    """게시물에 제3자 고지와 라이선스 원문이 실린다(2026-12-04 · 사용자 결정 「고지 파일을 넣는다」) — 바이너리의 TetGen(AGPL) ·
    bin/gmsh(GPL)가 함께 나가므로 그 원문도 같은 판에 있어야 한다. 고지는 낱 파일로, 원문 모음은 tar 로(SHA256SUMS 가 ./* 를 센다)."""
    import tarfile

    root, scripts, bin_dir, _log, capture = _tree(tmp_path, glibc="2.34")
    r = _run(root, scripts, bin_dir)
    assert r.returncode == 0, f"{r.stdout[-400:]} {r.stderr[-300:]}"
    assert (capture / "THIRD_PARTY_NOTICES.md").is_file(), sorted(p.name for p in capture.glob("*"))
    with tarfile.open(capture / "koorm-licenses.tar.gz") as tf:
        names = tf.getnames()
    for want in ("THIRD_PARTY_NOTICES.md", "LICENSE", "licenses/gmsh-LICENSE.txt", "third_party/tetgen/LICENSE"):
        assert want in names, f"{want} 가 koorm-licenses.tar.gz 에 없다 — {names}"
    sums = (capture / "SHA256SUMS").read_text(encoding="utf-8")
    assert "koorm-licenses.tar.gz" in sums and "THIRD_PARTY_NOTICES.md" in sums, sums


def test_a_missing_mit_license_stops_the_publish(tmp_path):
    """이 리포의 MIT 원문(LICENSE — 2026-12-05 · 사용자 결정 「squall321」)이 없으면 올리지 않는다 — 원문 없이 MIT 코드가 나가지 않게."""
    root, scripts, bin_dir, rclone_log, _cap = _tree(tmp_path, glibc="2.34")
    (root / "LICENSE").unlink()
    r = _run(root, scripts, bin_dir)
    assert r.returncode != 0, f"LICENSE 없이 게시했다 — {r.stdout[-400:]}"
    assert not rclone_log.exists(), "LICENSE 가 없는데 rclone 을 불렀다"


def test_cli_def_bakes_the_mit_license():
    """cli.sif 정의가 이 리포의 MIT 원문을 굽는다(2026-12-05) — 게시물의 SIF 만 받은 쪽에도 원문이 있다."""
    text = (PLATFORM / "infra" / "apptainer" / "cli.def").read_text(encoding="utf-8")
    assert "../../../LICENSE /opt/kooremapper/LICENSE" in text, "cli.def 의 %files 에 LICENSE 가 없다"


def test_a_missing_notice_stops_the_publish(tmp_path):
    """고지 파일이 없으면 올리지 않는다 — 원문 없이 AGPL · GPL 실행 파일이 나가지 않게(set -e 로 멈춘다)."""
    root, scripts, bin_dir, rclone_log, _cap = _tree(tmp_path, glibc="2.34")
    (root / "THIRD_PARTY_NOTICES.md").unlink()
    r = _run(root, scripts, bin_dir)
    assert r.returncode != 0, f"고지 없이 게시했다 — {r.stdout[-400:]}"
    assert not rclone_log.exists(), "고지가 없는데 rclone 을 불렀다"


# ── 게시물 내부 정합 — cli.sif 는 바이너리를 **안에 굽는다** ────────────────
# ⚠ 이것은 실제로 일어난 일이다. 09-21 에 구운 cli.sif 가 그 뒤 모든 게시본에 실려 나갔다 —
# 게시물 안에서 `koorm-bin.tar.gz` 의 바이너리와 `cli.sif` 안의 바이너리가 **서로 달랐고**,
# 배치/HPC 잡은 옛 바이너리를 썼다. 받는 쪽은 그것을 알 방법이 없었다.
_FAKE_BIN_MD5 = hashlib.md5(b"\x7fELF fake binary\n").hexdigest()


def test_a_stale_cli_sif_is_refused(tmp_path):
    root, scripts, bin_dir, rclone_log, _cap = _tree(
        tmp_path, glibc="2.34", cli_md5="deadbeef" * 4)
    r = _run(root, scripts, bin_dir)
    assert r.returncode != 0, f"낡은 cli.sif 를 그대로 게시했다 — {r.stdout[-400:]}"
    assert "cli.sif 안의 바이너리가" in r.stdout, r.stdout[-300:]
    assert "build-cli.sh" in r.stdout, "고치는 법을 안 알려 준다"
    assert not rclone_log.exists(), "거절했는데 업로드했다"


def test_a_matching_cli_sif_passes(tmp_path):
    root, scripts, bin_dir, rclone_log, _cap = _tree(
        tmp_path, glibc="2.34", cli_md5=_FAKE_BIN_MD5)
    r = _run(root, scripts, bin_dir)
    assert r.returncode == 0, f"{r.stdout[-400:]} {r.stderr[-300:]}"
    assert "cli.sif 안 바이너리가 게시본과 같다" in r.stdout, r.stdout[-300:]


def test_no_cli_sif_is_not_an_error(tmp_path):
    """cli.sif 는 선택이다(없으면 배치 SIF 를 안 쓰는 배포다) — 없다고 막으면 안 된다."""
    root, scripts, bin_dir, rclone_log, _cap = _tree(tmp_path, glibc="2.34")
    r = _run(root, scripts, bin_dir)
    assert r.returncode == 0, f"cli.sif 가 없다고 막았다 — {r.stdout[-400:]}"
    assert "cli.sif 안" not in r.stdout


# ── 게시한 박스 자신의 BUILD_INFO ────────────────────────────────────────────
# ⚠ 2026-10-11 실측 — 게시 직후 이 박스의 `/api/health` 가 `revision` 을 **닷새 전 커밋**으로,
#   `published_utc` 를 그 날짜로 내놓았다. 바이너리는 방금 구운 것인데 그 옆 BUILD_INFO 가
#   지난 **반입분**이었다. BUILD_INFO 를 bin/ 에 내려놓는 것이 받는 쪽(`dist-from-drive.sh`)
#   에만 있었기 때문이다 — 그래서 **게시하는 박스는 영원히 뒤처진 revision 으로 서비스한다.**
#   게시 박스도 서비스 박스다(dev 가 :8700 을 띄운다). "지금 무엇이 도는가" 를 물을 곳이
#   없어지는 것은 BUILD_INFO 를 둔 목적 그 자체를 잃는 것이다.

def test_publishing_box_gets_its_own_build_info(tmp_path):
    """게시가 끝나면 **이 박스의** bin/BUILD_INFO.txt 도 방금 올린 것과 같아야 한다."""
    root, scripts, bin_dir, _log, capture = _tree(tmp_path, glibc="2.34")
    stale = root / "platform" / "backend" / "bin" / "BUILD_INFO.txt"
    stale.write_text("published_utc : 2000-01-01T00:00:00Z\ncommit        : deadbeef\n",
                     encoding="utf-8")
    r = _run(root, scripts, bin_dir)
    assert r.returncode == 0, r.stdout + r.stderr
    got = stale.read_text(encoding="utf-8")
    assert "deadbeef" not in got, "옛 BUILD_INFO 가 그대로 남았다 — health 가 거짓 revision 을 말한다"
    uploaded = (capture / "BUILD_INFO.txt")
    assert uploaded.exists(), "스텁이 업로드분을 못 잡았다(시험 하네스 문제)"
    assert got == uploaded.read_text(encoding="utf-8"), "올린 것과 박스에 둔 것이 다르다"


def test_build_info_install_is_idempotent(tmp_path):
    """이미 같으면 손대지 않는다 — `cp` 가 mtime 을 리셋하면 포털 update-all 의 재기동 판정
    지문(이름·크기·mtime)이 매번 달라져 '바뀌었다' 로 오판한다.

    ⚠ `date` 를 고정한다. BUILD_INFO 에 `published_utc` 가 들어가므로, 고정하지 않으면 두
    실행이 **같은 초 안에 끝날 때만** 내용이 같아 이 시험이 초 경계에서 깜빡인다."""
    root, scripts, bin_dir, _log, _cap = _tree(tmp_path, glibc="2.34")
    _stub(bin_dir / "date",
          'for a in "$@"; do case "$a" in +*) printf "%s\\n" "${a#+}" ; exit 0 ;; esac; done\n'
          'exit 0\n')
    assert _run(root, scripts, bin_dir).returncode == 0
    info = root / "platform" / "backend" / "bin" / "BUILD_INFO.txt"
    first = info.stat().st_mtime_ns
    r = _run(root, scripts, bin_dir)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "같음" in r.stdout, r.stdout[-400:]
    assert info.stat().st_mtime_ns == first, "내용이 같은데 mtime 이 바뀌었다"
