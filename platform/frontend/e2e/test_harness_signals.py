# e2e 하니스 · 일회 DB 래퍼의 멈춤 시험 — fresh_db 를 멈추면 명령(pytest)에 SIGINT 를 넘겨 뒷정리를 기다리고, 하니스가 띄운 임시 API · 워커는 부모가 죽으면 함께 내린다(검토 12-04 — 멈추면 임시 API 가 고아로 남았다). DB · 브라우저가 필요 없다
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent

# 하니스 흉내 — 「임시 API」 를 제 세션으로 띄우고, 멈추면(KeyboardInterrupt) 1초 걸려 내린 뒤 표지를 남긴다(pytest 뒷정리 흉내 · rv_console/fake_e2e.py)
FAKE = """
import os, signal, subprocess, sys, time
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"], start_new_session=True)
open(sys.argv[1], "w").write(str(child.pid))
try:
    while True:
        time.sleep(0.1)
except KeyboardInterrupt:
    time.sleep(1.0)
    os.killpg(child.pid, signal.SIGTERM)
    open(sys.argv[1] + ".done", "w").write("1")
"""
# fresh_db 의 명령 돌리기만 — main 처럼 SIGTERM 을 멈춤으로 받는다
RUNNER = ("import os, signal, sys; sys.path.insert(0, sys.argv[1]); import fresh_db; signal.signal(signal.SIGTERM, fresh_db._term); "
          "sys.exit(fresh_db._run([sys.executable, sys.argv[2], sys.argv[3]], dict(os.environ)))")
# 하니스의 띄우기 꼴 — 제 세션 + 부모 죽음 신호
PARENT = ("import os, subprocess, sys, time; sys.path.insert(0, sys.argv[1]); import harness; "
          "p = subprocess.Popen(['sleep', '600'], start_new_session=True, preexec_fn=harness.die_with_parent(os.getpid())); "
          "print(p.pid, flush=True); time.sleep(600)")


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    try:                                   # 거두지 않은 좀비는 죽은 것으로 본다
        return Path(f"/proc/{pid}/stat").read_text().split(") ", 1)[1][0] != "Z"
    except (FileNotFoundError, ProcessLookupError, IndexError):      # 읽는 사이에 거둬지면 ESRCH 다
        return False


def _gone_within(pid: int, seconds: float) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if not _alive(pid):
            return True
        time.sleep(0.1)
    return not _alive(pid)


def test_stopping_fresh_db_hands_sigint_to_the_run_and_waits_for_its_teardown(tmp_path):
    fake = tmp_path / "fake_e2e.py"
    fake.write_text(FAKE)
    pidf = tmp_path / "child.pid"
    runner = subprocess.Popen([sys.executable, "-c", RUNNER, str(HERE), str(fake), str(pidf)], start_new_session=True,
                              stderr=subprocess.PIPE, text=True)
    end = time.monotonic() + 20
    while not pidf.exists() or not pidf.read_text():
        assert time.monotonic() < end and runner.poll() is None, "가짜 e2e 가 뜨지 않았다"
        time.sleep(0.05)
    child = int(pidf.read_text())
    try:
        runner.send_signal(signal.SIGTERM)          # 바깥이 fresh_db 만 멈춘다(터미널의 Ctrl-C 도 제 세션의 명령에는 닿지 않는다)
        err = runner.communicate(timeout=30)[1]
        assert (tmp_path / "child.pid.done").exists(), f"뒷정리가 돌지 못했다 — {err}"
        assert _gone_within(child, 5), "임시 API(흉내)가 고아로 남았다"
        assert "명령에 SIGINT 를 넘기고" in err
    finally:
        if _alive(child):
            os.kill(child, signal.SIGKILL)


def test_spawned_servers_die_with_the_harness_even_when_it_is_killed():
    parent = subprocess.Popen([sys.executable, "-c", PARENT, str(HERE)], stdout=subprocess.PIPE, text=True)
    child = int(parent.stdout.readline())
    try:
        assert _alive(child)
        parent.kill()                               # 뒷정리 없이 죽는다(SIGKILL)
        parent.wait(timeout=10)
        assert _gone_within(child, 5), "부모가 죽어도 띄운 서버가 남았다"
    finally:
        if _alive(child):
            os.kill(child, signal.SIGKILL)


def test_the_stack_repr_never_carries_the_database_url(tmp_path):
    """실패한 e2e 의 pytest 추적은 시험 인자(stack)를 repr 로 찍는다 — DB 주소(비밀번호 포함)가 거기 실리면 로그 · 대화에 남는다(12-19 — 실제로
    찍혔다). 주소 칸은 repr 에서 빠지고 나머지 칸(꼬리표 · 폴더)은 그대로다."""
    sys.path.insert(0, str(HERE))
    import harness
    secret = "postgresql+asyncpg://user:s3cr3t-pass@127.0.0.1:1/koorm_e2e_x"
    st = harness.Stack(db_url=secret, root=tmp_path / "root", artifacts=tmp_path / "art", tag="t1219")
    text = repr(st)
    assert "s3cr3t" not in text and "db_url" not in text and "t1219" in text, text
    assert st.db_url == secret


def test_the_child_environment_never_shows_its_values_in_a_traceback(tmp_path, monkeypatch):
    """`_serve` · `_spawn` 이 깨지면 pytest 추적이 그 인자 env 를 repr 로 찍는다 — 호스트 환경의 비밀 · DB 주소가 값째 남지 않는다(검토 D6)."""
    sys.path.insert(0, str(HERE))
    import harness
    monkeypatch.setenv("E2E_FAKE_API_KEY", "k3y-must-not-leak")
    st = harness.Stack(db_url="postgresql+asyncpg://u:pw-must-not-leak@127.0.0.1:1/x", root=tmp_path / "root", artifacts=tmp_path / "art")
    env = st.env()
    assert env["E2E_FAKE_API_KEY"] == "k3y-must-not-leak" and env["KOORM_DATABASE_URL"].endswith("/x")
    shown = repr(env) + str(env) + repr({"env": env}) + repr([env])
    assert "must-not-leak" not in shown and "KOORM_DATABASE_URL" not in shown, shown


def test_a_failing_spawn_or_extra_api_never_prints_the_environment_in_its_traceback(tmp_path, monkeypatch):
    """pytest 가 찍는 추적(인자 · 지역 값) 그대로 잰다 — extra_api 길(설정 덮어쓰기)과 dict 로 부른 _spawn 도 환경 값이 남지 않는다(검토 D2 —
    extra_api 가 {**env} 로 푼 dict 를 넘겨 호스트 환경 앞머리가 찍혔다). 값은 가짜 표지만 쓰고, 추적이 이 시험의 소스 줄도 찍으므로 표지는
    소스에 이어 붙은 꼴로 두지 않는다."""
    import pytest

    sys.path.insert(0, str(HERE))
    import harness
    mark, dsn_key = "-".join(("sealed", "mark", "1220")), "_".join(("KOORM", "DATABASE", "URL"))
    monkeypatch.setenv("E2E_FAKE_API_KEY", mark)
    st = harness.Stack(db_url=f"postgresql+asyncpg://u:{mark}@127.0.0.1:1/x", root=tmp_path / "root", artifacts=tmp_path / "art")
    st.python = Path("/bin/false")                   # 임시 API 가 뜨자마자 죽는다 → _serve 가 깨진다
    st._dist = tmp_path
    try:
        with pytest.raises(RuntimeError) as api:
            st.extra_api("onto", {"KOORM_ONTOLOGY": "1"})
        with pytest.raises(OSError) as spawn:
            st._spawn("gone", [str(tmp_path / "no-such-binary")], {"E2E_FAKE_API_KEY": mark})
        for ex in (api, spawn):
            # pytest 기본 추적(틀마다 인자) — 추적 글은 찍지 않는다(호스트 환경이 실릴 수 있다)
            shown = str(ex.getrepr(funcargs=True, style="long"))
            assert "_serve" in shown or "_spawn" in shown, "추적에 하니스 틀이 없다"
            assert mark not in shown and dsn_key not in shown, "추적에 환경 값이 찍혔다"
            # -l(지역 값)로 찍어도 하니스 틀의 지역 값에는 없다(표준 모듈 subprocess 안의 지역 값은 하니스 밖이다)
            tb = ex.tb
            while tb is not None:
                f = tb.tb_frame
                if f.f_code.co_filename == harness.__file__:
                    local = " ".join(repr(v) for v in f.f_locals.values())
                    assert mark not in local and dsn_key not in local, f"{f.f_code.co_name} 지역 값에 환경 값"
                tb = tb.tb_next
    finally:
        for p in st._procs:
            p.wait(timeout=10)
        for log in st._logs:
            log.close()
