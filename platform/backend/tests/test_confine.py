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
    ("..", "", True), ("..\\part.k", "", True), ("C:\\data\\part.k", "", True), ("a\\b/../../part.k", "", True),
    ("a\\..\\part.k", "", False), (" '/data/part.k' ", "", True),
])
def test_what_counts_as_outside(name, base, out):
    assert confine.escapes(name, base) is out


def test_args_are_checked_wherever_they_nest():
    args = {"output": "../o.k", "config": {"model": "a.k", "ops": [{"file": "/x/y.k"}, {"file": "b.k"}]},
            "part_title": "/TOP/BODY", "card": "*INCLUDE\n/x/z.k\n", "note": "*MAT_ELASTIC\n         1    7.8e-9\n"}
    assert confine.outside_args(args) == ["output = ../o.k", "config.ops[0].file = /x/y.k", "card = /x/z.k"]


def test_names_are_not_paths_but_what_nests_under_them_is():
    """「/」 로 시작하는 파트 이름은 경로가 아니다 — 그 칸이 묶음이면 안의 파일 칸은 본다."""
    names = {"title": "/TOP", "part_titles": ["/TOP/A", "/TOP/B"], "target_name": "/TOP/A", "exclude_name": "/x", "slave": "/TOP/A",
             "match_part": "/A", "include": ["/A"], "layers": [{"name": "/TOP/L1"}], "title_prefix": "/T"}
    assert confine.outside_args({"config": names}) == []
    assert confine.outside_args({"config": {"title": {"dat_file": "/x/a.dat"}, "part": [{"file": "../b"}]}}) == [
        "config.title.dat_file = /x/a.dat", "config.part[0].file = ../b"]


def test_the_catalog_has_no_file_argument_that_reads_as_a_name():
    from app.runner import catalog
    for op in catalog.operation_names():
        for q in catalog.get_operation(op)["params"]:
            assert q["type"] not in ("file", "output") or not confine._LABEL_KEYS.search(q["name"]), (op, q["name"])


def test_a_key_inside_a_many_line_text_is_seen():
    """여러 줄 글자는 YAML 의 글 묶음으로 나가고, 줄 단위로 읽는 리더는 그 안의 「칸: 값」 을 칸으로 읽는다."""
    card = "*MAT_ELASTIC_TITLE\n/TOP/BODY\n$ see: /doc\n         1    7.8e-9\n"
    assert confine.outside_args({"material_card": card}) == []
    for line in ("dat_file: /x/y", "  dat_file:/x/y", "- dat_file: ../y", '"dat_file" : "/x/y"', "op: {dat_file: /x/y}",
                 "dat_file:\n  /x/y", 'dat_file: "\\x2fx/y"', "dat_file: C:\\y"):
        assert confine.outside_args({"material_card": card + line + "\n"}), line
        assert confine.outside_args({"title": card.replace("\n", "\r") + line.replace("\n", "\r") + "\r"}), line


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
    assert confine.outside_refs(tmp_path, {"plan": "plan.json"}) == ["plan.json → /x/b.k (file)"]
    (tmp_path / "out.k").symlink_to(__file__)
    assert "링크" in confine.outside_refs(tmp_path, {"model": "out.k"})[0]


def test_continued_names_end_where_the_binary_ends_them():
    """` +` 이음은 세 줄까지고 빈 줄에서 끝난다(`include_closure::namesFrom`) — 더 길게 이으면 다음 줄의 절대 경로가 앞 이름에 묻힌다."""
    def names(t):
        return [n for _, n in confine._include_names([b"*INCLUDE\n" + t])]
    assert names(b"a +\nb +\nc\nd\n") == ["abc", "d"]
    assert names(b"a +\n\n/x/b.k\n") == ["a", "/x/b.k"]
    assert names(b"a +\nb +\nc +\n/x/b.k\n") == ["abc +", "/x/b.k"]


def test_a_search_folder_named_later_still_counts(tmp_path):
    """`*INCLUDE_PATH` 가 이름보다 뒤에(또는 인클루드 안에) 나와도 그 폴더에서 다시 찾는다."""
    (tmp_path / "lib").mkdir()
    (tmp_path / "main.k").write_text("*INCLUDE\npart.k\npaths.k\n")
    (tmp_path / "paths.k").write_text("*INCLUDE_PATH\nlib\n")
    (tmp_path / "lib" / "part.k").write_text("*INCLUDE\n/x/y.k\n")
    assert confine.outside_refs(tmp_path, {"model": "main.k"}) == ["lib/part.k → /x/y.k (*INCLUDE)"]


def test_file_fields_inside_uploaded_yaml_and_json(tmp_path):
    (tmp_path / "bat.yaml").write_text("title: /TOP\ndynain_file: /x/d.k\n")
    (tmp_path / "bat.txt").write_text("output: ../o\n")
    (tmp_path / "good.yml").write_text("model: a.k   # /x/y\nlayers:\n  - {name: /TOP/L1, dat_file: a.dat}\n")
    (tmp_path / "v.json").write_text('[{"op": {"dat_file": "/x/a.dat"}, "source_path": "/home/x", "path": "/TOP/BODY"}]')
    (tmp_path / "v.txt").write_text(' [{"\\u0066ile": "..\\/a.dat"}]')
    (tmp_path / "good.json").write_text('{"parts": [{"file": "a.k", "path": "/TOP/BODY", "why": "\\"file\\": \\"/x\\""}]}')

    def refs(**args):
        return confine.outside_refs(tmp_path, args)
    assert refs(a="bat.yaml") == ["bat.yaml → /x/d.k (dynain_file)"]
    assert refs(config={"operations": [{"config": "bat.txt"}]}) == ["bat.txt → ../o (output)"]
    assert refs(a="v.json") == ["v.json → /x/a.dat (dat_file)"]
    assert refs(a="v.txt") == ["v.txt → ../a.dat (file)"]
    assert refs(a="good.yml", b="good.json") == []


def test_names_inside_a_json_are_read_from_where_the_binary_reads_them(tmp_path):
    """덱 변수 JSON 의 파일 칸은 그 JSON 의 폴더가 아니라 세션 뿌리에서 풀린다. 이월 계획의 짝 파일은 계획의 폴더에 있다."""
    (tmp_path / "a" / "b").mkdir(parents=True)
    (tmp_path / "a" / "b" / "v.json").write_text('[{"op": {"dat_file": "../../x.dat"}}]')
    (tmp_path / "a" / "b" / "plan.json").write_text('{"parts": [{"fragment": {"file": "f.k"}}]}')
    (tmp_path / "a" / "b" / "f.k").write_text("*INCLUDE\n/x/y.k\n")
    assert confine.outside_refs(tmp_path, {"variables": "a/b/v.json"}) == ["a/b/v.json → ../../x.dat (dat_file)"]
    assert confine.outside_refs(tmp_path, {"plan": "a/b/plan.json"}) == ["a/b/f.k → /x/y.k (*INCLUDE)"]


@pytest.mark.parametrize("line,out", [
    ("thickness: 1.0   # 출처 [1], /home/kim/notes", []), ("model: a.k  # ../b, /x/c", []), ("# output: /x/y", []),
    ('output: "a # b"', []), ("output: 'it''s/a.k'", []), ('output: "a\\u002fb.k"', []), ("title: '/TOP # 1'", []),
    ('output: "a #/../../b"', ["a #/../../b"]), ("output: 'a #/../../b'", ["a #/../../b"]),
    ('output: "a\\u002f..\\u002f..\\x2fb"', ["a/../../b"]), ('files: ["a,b\\u002f..\\u002f..\\u002fc"]', ["b/../../c"]),
])
def test_yaml_values_are_read_like_the_binary(tmp_path, line, out):
    """주석은 값이 아니고, 따옴표 안의 ` #` 와 이스케이프는 값이다."""
    (tmp_path / "c.yaml").write_text(line + "\n")
    bad = confine.outside_refs(tmp_path, {"config": "c.yaml"})
    assert bool(bad) == bool(out) and all(f"c.yaml → {x} (" in "\n".join(bad) for x in out), bad


@pytest.mark.parametrize("kernel,launcher", [(0, ""), (1, ""), (1, "/bin/launch")])
def test_the_look_has_a_ceiling(tmp_path, monkeypatch, kernel, launcher):
    """이름 × 찾는 폴더 · 이름 수 · 통째로 읽는 글의 크기를 묶는다 — 넘으면 커널이 막아 주는 박스는 돌리고 아니면 거절한다. 실행기가 고른 노드의
    커널은 모르므로 그때도 거절한다."""
    import time
    monkeypatch.setattr(confine, "kernel_abi", lambda: kernel)
    monkeypatch.setattr(settings, "job_launcher", launcher)
    monkeypatch.setattr(confine, "_MAX_LINE", 5 << 20)
    (tmp_path / "wide.k").write_text("*INCLUDE_PATH\n" + "".join(f"d{i}\n" for i in range(3000))
                                     + "*INCLUDE\n" + "".join(f"p{i}.k\n" for i in range(3000)))
    (tmp_path / "many.k").write_text("*INCLUDE\n" + "p.k\n" * 1_000_000)
    (tmp_path / "blank.k").write_text("*INCLUDE\n" + "\n" * 8_000_000)
    (tmp_path / "long.json").write_text('{"file": "' + "\\u0061" * 2000 + '"}')
    (tmp_path / "big.yaml").write_text("a: b\n" * 1_000_000)
    (tmp_path / "line.k").write_text("$" * (6 << 20))
    for name in ("wide.k", "many.k", "blank.k", "long.json", "big.yaml", "line.k"):
        t = time.time()
        r = confine.refusal(tmp_path, {"model": name})
        assert (r is None) if kernel and not launcher else ("다 살피지 못했습니다" in r), (name, r)
        assert time.time() - t < 4, name


def test_one_file_named_by_many_decks_is_counted_each_time(tmp_path, monkeypatch):
    """밖을 가리키는 이름이 많은 파일 하나를 여러 덱이 부르면 그 이름 수가 덱 수만큼 곱해진다 — 상한이 그 곱에 걸린다. 넘어도 앞에서 찾은 것은 남는다."""
    (tmp_path / "big.k").write_text("*INCLUDE\n" + "/x\n" * 30_000)
    names = [f"a{i}.k" for i in range(60)]
    for n in names:
        (tmp_path / n).write_text("*INCLUDE\nbig.k\n")
    n, real = [0], confine.escapes

    def counted(*a):
        n[0] += 1
        return real(*a)
    monkeypatch.setattr(confine, "escapes", counted)
    assert confine.outside_refs(tmp_path, {"files": names})[0] == "big.k → /x (*INCLUDE)"
    assert n[0] <= confine._MAX_LOOKS + 100


def test_names_in_a_json_are_counted_as_they_are_read(tmp_path):
    """다 읽은 뒤에 세면 이름 수백만 개가 먼저 메모리에 담긴다."""
    (tmp_path / "n.json").write_text("[" + '{"file": "a"},' * 1000 + "0]")
    looks = []

    def look(n=1):
        looks.append(n)
        if len(looks) > 50:
            raise confine._TooMuch
    with pytest.raises(confine._TooMuch):
        list(confine._names_in(str(tmp_path / "n.json"), "m", look))


def test_a_large_json_does_not_stop_the_others(tmp_path):
    """정규식 한 번이 도는 동안은 같은 프로세스의 다른 스레드(이벤트 루프)가 멎는다 — 나눠 훑는다."""
    import threading
    import time
    (tmp_path / "q.json").write_bytes(b'{"a": ' + b'"' * (16 << 20))
    done, gaps = threading.Event(), []

    def beat():
        last = time.perf_counter()
        while not done.is_set():
            time.sleep(0.005)
            now = time.perf_counter()
            gaps.append(now - last)
            last = now
    th = threading.Thread(target=beat)
    th.start()
    try:
        confine.outside_refs(tmp_path, {"m": "q.json"})
    finally:
        done.set(), th.join()
    assert max(gaps) < 0.8, max(gaps)


def test_a_large_json_is_scanned_without_unfolding_it(tmp_path):
    import tracemalloc
    (tmp_path / "m.json").write_text('{"ids": [' + "[1],[2]," * 1_000_000 + '0], "file": "/x/y"}')
    tracemalloc.start()
    try:
        assert confine.outside_refs(tmp_path, {"m": "m.json"}) == ["m.json → /x/y (file)"]
        assert tracemalloc.get_traced_memory()[1] < 40 << 20
    finally:
        tracemalloc.stop()


def test_an_unreadable_include_has_one_reason_wherever_it_is():
    assert confine.one_reason("a.k(열 수 없다), b.k(없다)") == "a.k(없다), b.k(없다)"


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
def test_what_the_child_gets_and_does_not_get(tmp_path, monkeypatch):
    """설정 · 남의 프로세스 · 부모의 입력은 안 보이고, 깨진 파이프는 기본대로 죽고, 홈은 임시 폴더고, /opt 는 이름만 보인다."""
    fake = tmp_path / "KooRemapper"
    fake.write_text("""#!/bin/sh
cat /etc/passwd > etc.txt; ls /etc > etcls.txt; cat /proc/self/environ > proc.txt; cat > in.txt
echo "$HOME $TMPDIR" > home.txt; ls /opt > opt.txt && echo ok > optok.txt
(yes; echo $? > pipe.txt) | head -1 > /dev/null
""")
    fake.chmod(0o755)
    monkeypatch.setattr(settings, "kooremapper_bin", fake)
    monkeypatch.setattr(settings, "job_launcher", "")
    r, w = os.pipe()
    os.write(w, b"typed"), os.close(w)
    keep = os.dup(0)
    os.dup2(r, 0)
    try:
        rl._run_blocking("J3", ["info"], tmp_path, tmp_path / "o", tmp_path / "e")
    finally:
        os.dup2(keep, 0), os.close(keep), os.close(r)
    got = {p.stem: p.read_text() for p in tmp_path.glob("*.txt")}
    assert (got["etc"], got["etcls"], got["proc"], got["in"]) == ("", "", "", ""), got
    home, tmp = got["home"].split()
    assert home == tmp and "koorm-box-" in tmp
    assert got.get("optok") == "ok\n", (tmp_path / "e").read_text()
    assert got["pipe"].strip() == "141", got          # 128 + SIGPIPE — 무시로 물려받으면 yes 가 1 로 끝난다


@_needs_kernel
def test_a_listed_folder_shows_names_only(tmp_path):
    (tmp_path / "f").write_text("inside")
    cmd = [sys.executable, "-I", "-S", confine.confine_main.__file__, "--list", str(tmp_path)]
    for q in confine._SYSTEM_RO:
        cmd += ["--ro", q]
    r = subprocess.run([*cmd, "--", "/bin/sh", "-c", f"ls {tmp_path}; cat {tmp_path}/f"], capture_output=True, text=True)
    assert r.stdout == "f\n" and r.returncode != 0, r


def test_leftover_folders_are_swept_but_live_ones_stay(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    monkeypatch.setattr(settings, "job_launcher", "x")
    with confine.private_tmp() as live:
        old = live.parent / "koorm-box-old"
        old.mkdir(), (old / "f").write_text("x")
        os.utime(old, (1, 1))
        assert confine.sweep_tmp() == 1 and live.is_dir() and not old.exists()


@pytest.mark.parametrize("when", ["before", "between"])
def test_a_cancel_that_comes_while_looking_does_not_start_the_binary(tmp_path, monkeypatch, when):
    fake = tmp_path / "KooRemapper"
    fake.write_text("#!/bin/sh\nsleep 3\necho ran > ran.txt\n")
    fake.chmod(0o755)
    monkeypatch.setattr(settings, "kooremapper_bin", fake)
    monkeypatch.setattr(settings, "job_launcher", "")
    real, started = subprocess.Popen, []

    def popen(*a, **k):
        started.append(1)
        rl.request_cancel("J4")               # 띄우는 사이에 온 취소 — 아직 등록되지 않은 자식이라 그쪽이 못 죽인다
        return real(*a, **k)

    monkeypatch.setattr(rl.subprocess, "Popen", popen)
    if when == "before":
        rl.request_cancel("J4")
    try:
        assert rl._run_blocking("J4", ["info"], tmp_path, tmp_path / "o", tmp_path / "e") == -signal.SIGTERM
        assert not (tmp_path / "ran.txt").exists() and len(started) == (when == "between")
    finally:
        rl._CANCELED.discard("J4")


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


@_needs_bin
@_needs_kernel
def test_the_size_of_a_file_elsewhere_is_not_told(tmp_path, monkeypatch):
    """크기 관문은 파일을 열기 전에 크기를 본다 — 세션 안의 큰 파일이면 그 말을 그대로 두고, 밖이면 까닭만 말한다."""
    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    mine, other = tmp_path / "1" / "A", tmp_path / "2" / "B"
    mine.mkdir(parents=True), other.mkdir(parents=True)
    for d in (mine, other):
        with (d / "huge.k").open("wb") as fh:
            fh.truncate(1 << 40)                 # 희소 파일 — 디스크를 쓰지 않는다
    (mine / "in.k").write_text(_deck(extra="*INCLUDE\nhuge.k\n"))
    (mine / "out.k").write_text(_deck(extra="*INCLUDE\n../../2/B/huge.k\n"))
    assert "GB" in str(inspect_kfile(mine / "in.k"))
    meta = str(inspect_kfile(mine / "out.k"))
    assert "GB" not in meta and "세션 폴더 밖" in meta, meta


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
@pytest.mark.parametrize("swap,cancel", [(True, False), (False, False), (True, True)],
                         ids=["file-swapped-after-submit", "job-made-by-the-server", "canceled-while-looking"])
async def test_the_worker_looks_once_more_before_running(db, swap, cancel):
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
            if cancel:
                rl.request_cancel(jid)
            await rl._execute(jid)
            job = (await db.execute(select(Job).where(Job.id == jid).execution_options(populate_existing=True))).scalar_one()
            assert job.status == ("canceled" if cancel else "failed") and "세션 폴더 밖" in job.error_summary, (job.status, job.error_summary)
            assert jid not in rl._CANCELED
            assert not (d / "o.k").exists() and not (d.parent / "o.k").exists()
    finally:
        await drop(a)


def test_only_the_confined_path_starts_the_binary():
    """바이너리를 부르는 새 코드가 가두기 밖에서 서브프로세스를 띄우지 않는다 — 띄우는 파일은 여기 적은 것뿐이다."""
    app = Path(__file__).resolve().parents[1] / "app"
    starts = {p.relative_to(app).as_posix() for p in app.rglob("*.py")
              if any(w in p.read_text(encoding="utf-8") for w in ("subprocess.run(", "Popen(", "create_subprocess", "os.system("))}
    assert starts == {
        "runner/binary.py", "worker/runner_loop.py",           # confine.command 를 거친다
        "runner/gmsh_probe.py",                                # 운영자가 깐 gmsh --version
        "recipes/sandbox.py",                                  # 레시피 샌드박스(제 격리)
    }, starts


@_needs_bin
@_aio
@pytest.mark.parametrize("kernel", [True, False], ids=["kernel", "no-kernel"])
async def test_tables_and_exports_do_not_reach_another_folder(db, monkeypatch, tmp_path, kernel):
    """덱 표(OData)와 내보내기 — 세션 밖을 끌어오는 덱에서 남의 카드가 나오지 않는다. 빠진 인클루드를 넘기는 스위치로도."""
    if kernel and not confine.kernel_abi():
        pytest.skip("이 커널에 Landlock 이 없다")
    if not kernel:
        monkeypatch.setattr(confine, "kernel_abi", lambda: 0)
        monkeypatch.setattr(confine, "command", lambda argv, **_: [str(settings.kooremapper_bin), *argv])
    (tmp_path / "s.k").write_text(_deck("THEIRS").replace("         1         1         1", "         7         1         1"))
    u = await make_user(db)
    try:
        async with client() as c:
            h = auth(u)
            sid = (await c.post("/api/v1/sessions", json={"name": "표"}, headers=h)).json()["data"]["id"]
            deck = _deck(extra=f"*INCLUDE\n{tmp_path / 's.k'}\n*INCLUDE\n{tmp_path / 'none.k'}\n")
            fid = (await c.post(f"/api/v1/sessions/{sid}/files", files=[("files", ("d.k", deck.encode()))], headers=h)).json()["data"][0]["id"]
            for table in ("Parts", "Notes", "Nodes", "MeshNotes"):
                r = await c.get(f"/api/v1/sessions/{sid}/files/{fid}/odata/{table}", headers=h)
                assert "THEIRS" not in r.text and "열 수 없" not in r.text, r.text
                if kernel and table == "Parts":
                    assert [p["pid"] for p in r.json()["value"]] == [1], r.text
                if kernel and table == "Notes":
                    assert len({n["text"].split("—")[1] for n in r.json()["value"] if n["kind"] == "include"}) == 1, r.text
            r = await c.post(f"/api/v1/sessions/{sid}/export_solver", headers=h,
                             json={"model": "d.k", "target": "gmsh", "allow_missing_includes": True})
            assert r.status_code == 422 and "세션 폴더 밖" in r.text, r.text
    finally:
        await drop(u)
