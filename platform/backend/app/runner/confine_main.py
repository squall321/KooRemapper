# 작업 프로그램을 제 폴더에 가두는 기동기 — 커널(Landlock) 규칙을 자기에게 건 뒤 그 자리에서 바이너리가 된다(exec)
"""`python3 -I -S confine_main.py --tmp <폴더> [--rw <길>]… [--ro <길>]… [--list <길>]… -- <바이너리> <argv…>`

`app.runner.confine.command` 가 이 명령을 짓는다. 표준 라이브러리만 쓰고 앱을 들이지 않는다(잡마다 뜨므로 가볍게 · 실행기가 다른
노드에서 띄워도 같은 이미지의 파이썬 하나면 된다).

**exec 로 자리를 바꾼다** — pid · 프로세스 그룹 · 종료 코드 · 신호로 죽은 표시가 바이너리를 바로 띄운 것과 같다(취소 · 시간 초과 ·
실행기 계약이 그대로 선다). 규칙은 exec 뒤와 그 자식(gmsh · TetGen)까지 따라간다.

커널에 Landlock 이 없으면 규칙 없이 돌린다 — 그 박스를 지키는 것은 접수 · 실행 직전의 경로 검사(`confine.outside_refs`)이고,
어느 쪽인지는 기동 로그와 관리자의 `/api/v1/system/status` 가 말한다. 규칙을 걸 수 있는 커널인데 걸지 못했으면 돌리지 않는다(126).
"""
import ctypes
import os
import signal
import sys

_CREATE, _ADD, _RESTRICT = 444, 445, 446          # landlock_* 시스템 콜 번호 — 모든 아키텍처가 같다
_EXEC, _WRITE, _READ, _LIST = 1, 2, 4, 8          # 파일 실행 · 쓰기 · 읽기 · 폴더 읽기
_ALL_V1 = (1 << 13) - 1                           # ABI 1 의 권한 열셋(만들기 · 지우기까지)
_FILE_RIGHTS = _EXEC | _WRITE | _READ             # 파일 하나를 가리키는 규칙에 줄 수 있는 것


class _Ruleset(ctypes.Structure):
    _fields_ = [("handled_access_fs", ctypes.c_uint64)]


class _PathBeneath(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("allowed_access", ctypes.c_uint64), ("parent_fd", ctypes.c_int32)]


def abi() -> int:
    """이 커널의 Landlock 판(없으면 0)."""
    sc = ctypes.CDLL(None, use_errno=True).syscall
    sc.restype = ctypes.c_long
    return max(0, int(sc(_CREATE, None, ctypes.c_size_t(0), ctypes.c_uint32(1))))


def restrict(rw, ro, ls=()) -> None:
    """이 프로세스(와 exec 뒤 · 자식)를 `rw` 는 읽기 · 쓰기, `ro` 는 읽기 · 실행, `ls` 는 폴더 훑기만으로 가둔다. 없는 길은 건너뛴다.
    못 걸면 OSError."""
    libc = ctypes.CDLL(None, use_errno=True)
    sc = libc.syscall
    sc.restype = ctypes.c_long

    def must(r, what):
        if r < 0:
            e = ctypes.get_errno()
            raise OSError(e, f"{what}: {os.strerror(e)}")
        return r

    attr = _Ruleset(_ALL_V1)
    rs = must(sc(_CREATE, ctypes.byref(attr), ctypes.c_size_t(ctypes.sizeof(attr)), ctypes.c_uint32(0)), "ruleset")
    for paths, rights in ((rw, _ALL_V1), (ro, _EXEC | _READ | _LIST), (ls, _LIST)):
        for p in paths:
            try:
                fd = os.open(p, os.O_PATH | os.O_CLOEXEC)
            except OSError:
                continue
            try:
                r = rights if os.path.isdir(p) else rights & _FILE_RIGHTS
                pb = _PathBeneath(r, fd)
                must(sc(_ADD, rs, 1, ctypes.byref(pb), ctypes.c_uint32(0)), f"rule {p}")
            finally:
                os.close(fd)
    must(libc.prctl(38, 1, 0, 0, 0), "no_new_privs")
    must(sc(_RESTRICT, rs, ctypes.c_uint32(0)), "restrict")
    os.close(rs)


def main(argv) -> int:
    rw, ro, ls, tmp = [], [], [], None
    i = 0
    while i < len(argv) and argv[i] != "--":
        key, val = argv[i], argv[i + 1]
        if key == "--rw":
            rw.append(val)
        elif key == "--ro":
            ro.append(val)
        elif key == "--list":
            ls.append(val)
        elif key == "--tmp":
            tmp = val
        else:
            raise SystemExit(f"[confine] 모르는 인자: {key}")
        i += 2
    cmd = argv[i + 1:]
    if tmp:
        rw.append(tmp)
        os.environ["TMPDIR"] = os.environ["HOME"] = tmp
    if abi() > 0:
        try:
            restrict(rw, ro, ls)
        except OSError as exc:
            print(f"[confine] 폴더 가두기를 걸지 못해 돌리지 않았습니다 — {exc}", file=sys.stderr)
            return 126
    for sig in (signal.SIGPIPE, signal.SIGXFSZ):       # 파이썬이 뜰 때 무시로 돌린 둘 — exec 를 건너 물려가므로 되돌린다
        signal.signal(sig, signal.SIG_DFL)
    try:
        os.execv(cmd[0], cmd)
    except OSError as exc:
        print(f"[confine] 작업 프로그램을 띄우지 못했습니다 — {exc.strerror}: {cmd[0]}", file=sys.stderr)
        return 127


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
