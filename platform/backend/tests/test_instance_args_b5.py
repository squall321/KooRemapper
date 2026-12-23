# 감독자가 되살린 MCP 가 start.sh 와 같은 바인드 · env 로 뜨는지 — 세 스크립트가 _common.sh 의 한 벌을 쓰는지 본다(B5, 12-03)
"""왜 — 감독자(`supervisor.sh`)가 MCP 를 되살리는 줄에는 `/data` 바인드(`/data/svc/kooremapper`) · `KOORM_STORAGE_DIR` ·
`KOORM_MCP_API_TIMEOUT_S` 가 없었다. 그래서 MCP 가 죽었다 되살아난 뒤에는 `/data` 아래 경로를 읽고 쓰는 도구(upload_local_path ·
save_result_to_path)가 닿지 못했다(11-15 실측 · corelink-src08-11 계획 「다음 판 목록」). 바인드 줄은 start.sh · restart-api-only.sh 에
베껴 있었다 — 이제 `_common.sh` 의 `koorm_data_args` · `koorm_mcp_args` 한 벌이다.

스크립트를 실제로 돌린다 — apptainer · curl · pgrep · build.sh · setup-gmsh.sh 는 스텁이고, 가짜 apptainer 가 `instance start` 의 인자를
낱낱이 적는다. start.sh 는 postgres · migrate 를 빼고 머리(공용 읽기 · 네트워크 인자 · start_instance)와 api · mcp 절을 그대로 돌린다.
"""
import shutil
import subprocess
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
PLATFORM = BACKEND.parent
SCRIPTS = PLATFORM / "infra" / "scripts"
SEP = "\x1f"


def _stub(path: Path, body: str) -> Path:
    path.write_text("#!/usr/bin/env bash\n" + body, encoding="utf-8")
    path.chmod(0o755)
    return path


@pytest.fixture()
def tree(tmp_path):
    root = tmp_path / "repo"
    scripts = root / "platform" / "infra" / "scripts"
    scripts.mkdir(parents=True)
    (root / "platform" / "infra" / "data").mkdir(parents=True)
    appt_dir = root / "platform" / "infra" / "apptainer"
    appt_dir.mkdir(parents=True)
    for sif in ("api.sif", "mcp.sif"):
        (appt_dir / sif).write_text("")
    for f in ("_common.sh", "supervisor.sh", "restart-api-only.sh"):
        shutil.copy(SCRIPTS / f, scripts / f)
    _stub(scripts / "build.sh", "exit 0\n")
    _stub(scripts / "setup-gmsh.sh", "exit 0\n")
    # start.sh — postgres · migrate 를 뺀 진짜 코드(머리 + api 절 + mcp 절)
    src = (SCRIPTS / "start.sh").read_text(encoding="utf-8")
    head = src[:src.index("# ── postgres")]
    body = src[src.index("# ── api "):src.index("# ── nginx")]
    (scripts / "start_api_mcp.sh").write_text(head + body, encoding="utf-8")
    env_file = root / "platform" / ".env"
    shutil.copy(PLATFORM / ".env.example", env_file)
    data_root = tmp_path / "dataroot"
    (data_root / "svc" / "kooremapper").mkdir(parents=True)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _stub(bin_dir / "curl", '''case "$*" in
  */mcp*) printf "000" ;;
  *http_code*) printf "200" ;;
  *) printf "{}" ;;
esac
''')
    _stub(bin_dir / "pgrep", 'printf "1\\n"\n')
    argv_log = tmp_path / "argv"
    # 목록 — postgres 만 있다(api · mcp 는 없다). start 는 인자를 낱낱이 적는다
    appt = _stub(tmp_path / "apptainer", f'''case "$1 $2" in
  "instance list") printf '{{"instances":[{{"instance": "koorm_postgres"}}]}}\\n' ;;
  "instance start") shift 2; {{ printf '%s{SEP}' "$@"; printf '\\n'; }} >> "{argv_log}" ;;
  "instance stop") : ;;
  exec*) exit 0 ;;
esac
''')

    def run(script: str, *args: str, dotenv: str = "", data: bool = True, **env):
        shutil.copy(PLATFORM / ".env.example", env_file)
        if dotenv:
            with env_file.open("a", encoding="utf-8") as f:
                f.write("\n" + dotenv + "\n")
        argv_log.unlink(missing_ok=True)
        full = {"PATH": f"{bin_dir}:/usr/bin:/bin", "APPTAINER": str(appt), "ALLOW_PLACEHOLDER_SECRETS": "1",
                "HOME": str(root), "KOORM_PG_RECHECK_S": "0", "KOORM_MCP_RECHECK_S": "0", "KOORM_UPLOAD_DRAIN_S": "0",
                "HWAX_DATA_ROOT": str(data_root if data else tmp_path / "nowhere"), **env}
        r = subprocess.run(["bash", str(scripts / script), *args], capture_output=True, text=True, cwd=str(root),
                           env=full, timeout=120)
        starts = {}
        for line in (argv_log.read_text(encoding="utf-8").splitlines() if argv_log.exists() else []):
            argv = line.split(SEP)[:-1]
            starts[argv[-1]] = argv[:-2]                       # 이름 → sif 앞 인자
        return r, starts

    return run, root, data_root / "svc" / "kooremapper"


DOTENV = "KOORM_STORAGE_DIR=/data/svc/kooremapper/storage\nKOORM_MCP_API_TIMEOUT_S=777\nKOORM_MCP_READ_ROOTS=/srv/a:/srv/b\nKOORM_MCP_WRITE_ROOTS=/srv/w"


def _data_part(args: list[str], repo: Path) -> list[str]:
    """`--bind <리포>:/workspace` 앞의 인자(네트워크 인자 빼고) — 데이터 바인드 · 저장 자리 env 자리."""
    i = args.index(f"{repo}:/workspace") - 1
    return [a for a in args[:i] if a not in ("--net", "--network=host")]


def test_the_supervisor_restarts_the_mcp_with_exactly_the_start_sh_arguments(tree):
    run, root, svc = tree
    r1, started = run("start_api_mcp.sh", dotenv=DOTENV)
    assert r1.returncode == 0 and "koorm_mcp" in started, (r1.stdout, r1.stderr)
    r2, revived = run("supervisor.sh", "--once", dotenv=DOTENV)
    assert r2.returncode == 0 and "mcp down → start" in r2.stdout and "mcp restart 성공" in r2.stdout, (r2.stdout, r2.stderr)
    assert revived["koorm_mcp"] == started["koorm_mcp"], "감독자가 되살린 MCP 의 인자가 start.sh 와 다르다"
    mcp = started["koorm_mcp"]
    for want in (["--bind", f"{svc}:{svc}"], ["--env", "KOORM_STORAGE_DIR=/data/svc/kooremapper/storage"],
                 ["--env", "KOORM_MCP_API_TIMEOUT_S=777"], ["--bind", f"{root}:/workspace"],
                 ["--env", "KOORM_MCP_READ_ROOTS=/srv/a:/srv/b"], ["--env", "KOORM_MCP_WRITE_ROOTS=/srv/w"],
                 ["--env", "KOORM_MCP_PORT=8701"], ["--env", "KOOREMAPPER_API_BASE=http://127.0.0.1:8700"]):
        assert any(mcp[i:i + 2] == want for i in range(len(mcp) - 1)), (want, mcp)


def test_host_network_stays_in_front_of_the_shared_arguments(tree):
    run, _, _ = tree
    host = DOTENV + "\nKOORM_APPT_HOST_NET=1"            # .env 가 env 를 덮는다(.env.example 은 0)
    _, started = run("start_api_mcp.sh", dotenv=host)
    _, revived = run("supervisor.sh", "--once", dotenv=host)
    assert started["koorm_mcp"][:2] == revived["koorm_mcp"][:2] == ["--net", "--network=host"]
    assert revived["koorm_mcp"] == started["koorm_mcp"]


def test_the_api_gets_the_same_data_arguments_from_start_sh_and_restart_api_only(tree):
    run, root, svc = tree
    _, started = run("start_api_mcp.sh", dotenv=DOTENV)
    r, restarted = run("restart-api-only.sh", dotenv=DOTENV)
    assert r.returncode == 0 and "koorm_api" in restarted, (r.stdout, r.stderr)
    want = ["--bind", f"{svc}:{svc}", "--env", "KOORM_STORAGE_DIR=/data/svc/kooremapper/storage"]
    assert _data_part(started["koorm_api"], root) == _data_part(restarted["koorm_api"], root) == want
    assert _data_part(started["koorm_mcp"], root) == want


def test_without_a_data_root_or_storage_dir_no_one_gets_a_data_bind(tree):
    """데이터 뿌리가 없는 박스(이관 전) — 셋 다 바인드 · 저장 자리 env 를 싣지 않는다(종전과 같다). 기한은 빈 값으로 간다(start.sh 종전)."""
    run, root, _ = tree
    _, started = run("start_api_mcp.sh", data=False)
    _, revived = run("supervisor.sh", "--once", data=False)
    _, restarted = run("restart-api-only.sh", data=False)
    assert _data_part(started["koorm_api"], root) == _data_part(restarted["koorm_api"], root) == []
    assert _data_part(started["koorm_mcp"], root) == []
    assert revived["koorm_mcp"] == started["koorm_mcp"] and "KOORM_MCP_API_TIMEOUT_S=" in started["koorm_mcp"]


def test_a_relative_data_root_falls_back_to_slash_data(tree):
    """상대값이면 apptainer --bind 가 거절해 기동이 죽는다 — /data 로 본다(종전 규칙 그대로)."""
    run, root, _ = tree
    _, started = run("start_api_mcp.sh", HWAX_DATA_ROOT="rel/path")
    want = ["--bind", "/data/svc/kooremapper:/data/svc/kooremapper"] if Path("/data/svc/kooremapper").is_dir() else []
    assert _data_part(started["koorm_mcp"], root) == want
