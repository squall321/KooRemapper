#!/usr/bin/env python3
# meshfix 가 gmsh 를 시간 · 로그 크기 상한 안에서만 돌리고, 넘으면 gmsh 프로세스 그룹을 죽여 rc 1 · 덱 없음으로 멈추는지 보는 회귀 시험
"""meshfix 의 gmsh 상한 (2026-12-03 · B9 — 미룬 결함 3차 1판 5-3 「4판 후보」).

왜 이 시험이 있나.

  meshfix 는 gmsh 를 `std::system("gmsh … > log 2>&1")` 한 줄로 불렀다 — 시간 · 로그 크기에 끝이 없었다. 퇴화한 면에서 gmsh 가
  7 분을 돌며 로그 2.7 GB 를 썼다(실패 때 남기는 `__mf.log` 가 그 크기다). 이제 gmsh 를 자식으로 띄워 출력을 관으로 받아 로그에 쓰고,
  벽시계 `gmsh_timeout_s`(기본 900 초) · 로그 `gmsh_log_max_mb`(기본 64 MB)를 넘으면 자식의 프로세스 그룹을 SIGKILL 로 죽이고 rc 1 —
  어느 상한인지 말하고 덱 · 반쯤 쓴 .msh 를 남기지 않는다. 화면에는 로그의 끝 100 줄만 찍는다(전엔 로그를 통째로 찍었다).

무엇을 보나(examples/mesh/tetramesh.k PID 1 · gmsh 대역은 `--version` 에만 판번호로 답하는 셸 스크립트).
  T  잠드는 대역 · gmsh_timeout_s: 2 → rc 1 · 「gmsh_timeout_s = 2 초」 · 몇 초 안에 끝 · 덱 · .msh 없음 · 잠든 프로세스가 죽었다
  W  래퍼가 exec 없이 손주를 띄운다 → 그룹째 죽여 손주도 없다
  B  래퍼가 출력을 쥔 프로세스를 뒤에 남기고 끝난다 → 시간 상한까지 기다리지 않는다(예전 `system` 처럼 2 초 뒤 놓는다) · 「Gmsh failed」
  M  .msh 를 반쯤 쓰고 잠든다 → 그 .msh 를 남기지 않는다(남긴 이름 `__mf.msh` 도 · 임시 이름도)
  L  출력을 쏟는 대역 · gmsh_log_max_mb: 1(안전망 prlimit --fsize 256 MB) → rc 1 · 「gmsh_log_max_mb = 1 MB」 · 남긴 로그가 1 MiB · 빨리 끝 · 프로세스 없음
  S  `gmsh:` 절 안의 gmsh_log_max_mb: 0.5 도 받는다 → 로그 512 KiB
  F  `prlimit --fsize` 8 MB 아래 기본 상한(64 MB) → SIGXFSZ 로 죽지 않고 rc 1 · 「파일 크기 상한」 · 로그 ≤ 8 MB
  E  상한 아닌 실패(rc 3 · 250 줄) → 「Gmsh failed (exit」 · 상한 안내 없음 · 화면에 끝 100 줄만(「앞 150 줄 생략」)
  K  설정 값 0 · -1 · abc → rc 1 Config 오류(그 키를 댄다) · gmsh 를 돌리지 않는다
  Z  ★줄바꿈 없는 3 MB 출력(\r 진행 표시 꼴) · exit 1 → 화면이 64 KiB 아래 · 「바이트 가운데 끝」 생략 안내(2026-12-04 · 리뷰 — 줄 수로만
     잘라 한 줄 3 MB 가 화면에 통째로 찍혔다)
  D  meshfix 가 SIGKILL 로 죽으면 gmsh(exec 로 바뀐 자식)도 죽는다(PR_SET_PDEATHSIG — 자식은 제 그룹이라 바깥의 그룹 죽이기가 안 닿는다)
  X  ★exec 없는 래퍼가 띄운 gmsh(손주) · meshfix 를 바깥에서 그룹째 SIGKILL → 손주도 몇 초 안에 없다(2026-12-04 · 리뷰 14 — 자식이 gmsh
     그룹에 남아 지키다 부모가 죽으면 그룹째 죽인다 · 예전엔 PDEATHSIG 가 셸에만 걸려 손주가 남았다)
  C  ★SIGCHLD 를 무시(SIG_IGN)한 채 띄운 meshfix · 곧 끝나는 gmsh(exit 9) · gmsh_timeout_s: 15 → 몇 초 안에 「Gmsh failed (exit」
     (2026-12-04 · 리뷰 13 — 예전엔 끝난 자식이 저절로 거둬져 끝을 못 보고 15 초 뒤 시간 상한 오류)
  R  진짜 gmsh(KOOREMAPPER_GMSH 또는 dist/gmsh/gmsh) · gmsh_timeout_s: 600 → rc 0 · 덱
  Y  ★진짜 gmsh 가 쓴 .msh 를 90 % 로 자르고 exit 139(신호로 죽은 꼴) → rc 1 「비정상으로 끝났다」 · 덱 없음 · 같은 자르기에 exit 1(경고 꼴)
     → rc 1 「.msh 가 끝까지 쓰이지 않았다」 · 덱 없음(2026-12-04 · 리뷰 — 예전엔 .msh 가 있으면 믿어 사면체가 빠진 덱을 rc 0 으로)
  P  polish 의 gmsh 만 잠드는 래퍼 · polish: true · gmsh_timeout_s: 8 → rc 1 「polish」 · 덱 없음 · 임시 파일 없음

usage: test_meshfix_gmsh_limits.py <KooRemapper 바이너리>
"""
import glob
import os
import random
import shutil
import signal
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
FAILS, OKS = [], []
VERSION = '[ "$1" = --version ] && { echo 4.14.1; exit 0; }\n'


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-500:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def gmsh_path():
    env = os.environ.get("KOOREMAPPER_GMSH")
    if env and os.path.exists(env):
        return env
    cand = os.path.join(REPO, "dist", "gmsh", "gmsh")
    return cand if os.path.exists(cand) else None


def alive(marker):
    """cmdline 에 marker 가 든 프로세스 번호들."""
    out = []
    for d in glob.glob("/proc/[0-9]*"):
        try:
            with open(os.path.join(d, "cmdline"), "rb") as f:
                if marker.encode() in f.read():
                    out.append(int(os.path.basename(d)))
        except OSError:
            pass
    return out


class Case:
    def __init__(self, root, tag, script, yaml_extra=""):
        self.d = os.path.join(root, tag)
        os.makedirs(self.d)
        shutil.copy(os.path.join(REPO, "examples", "mesh", "tetramesh.k"), self.d)
        self.stub = os.path.join(self.d, "gmsh_stub.sh")
        with open(self.stub, "w") as f:
            f.write("#!/bin/sh\n" + VERSION + script)
        os.chmod(self.stub, 0o755)
        with open(os.path.join(self.d, "mf.yaml"), "w") as f:
            f.write("model: tetramesh.k\noutput: mf_out.k\npid: 1\n" + yaml_extra)

    def run(self, pre=(), gmsh=None, timeout=60):
        """→ (rc, 화면, 걸린 초). 상한이 없는 판(고치기 전)은 끝나지 않는다 — timeout 초에 끊고 rc None."""
        env = dict(os.environ, KOOREMAPPER_GMSH=gmsh or self.stub)
        t = time.time()
        try:
            p = subprocess.run([*pre, BIN, "meshfix", "mf.yaml"], cwd=self.d, env=env, capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired as e:
            return None, ((e.stdout or b"") + (e.stderr or b"")).decode("utf-8", "replace") + "\n(%d 초에 끊었다)" % timeout, time.time() - t
        return p.returncode, (p.stdout + p.stderr).decode("utf-8", "replace"), time.time() - t

    def leftovers(self, pat):
        return sorted(os.path.basename(x) for x in glob.glob(os.path.join(self.d, pat)))


def main():
    global BIN
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    BIN = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="kr_mf_lim_")
    tok = "%d.%d" % (random.randint(700, 799), random.randint(1000, 9999))   # 이 실행의 잠자기 표지(다른 실행과 안 겹치게)
    try:
        # T — 시간 상한
        c = Case(root, "T", "exec sleep 3%s\n" % tok, "gmsh_timeout_s: 2\n")
        rc, out, dt = c.run()
        check("T · 잠드는 gmsh · gmsh_timeout_s: 2 → rc 1 · 「gmsh_timeout_s = 2 초」 · %.1f 초에 끝" % dt,
              rc == 1 and "gmsh_timeout_s = 2 초" in out and dt < 60, (rc, dt, out[-400:]))
        check("T · 덱 · .msh 없음 · 잠든 gmsh 프로세스가 없다", not os.path.exists(os.path.join(c.d, "mf_out.k")) and
              not c.leftovers("*.msh") and not alive("3" + tok), (c.leftovers("*"), alive("3" + tok)))
        check("T · 살펴보라고 남긴 것은 __mf.stl/.geo/.log · 상한 안내 줄", c.leftovers("*__mf.*") ==
              ["mf_out__mf.geo", "mf_out__mf.log", "mf_out__mf.stl"] and "gmsh_log_max_mb(기본 64 MB)" in out, c.leftovers("*"))

        # W — 래퍼가 exec 없이 손주를 띄운다
        c = Case(root, "W", "sleep 4%s\necho never\n" % tok, "gmsh_timeout_s: 2\n")
        rc, out, dt = c.run()
        time.sleep(0.5)
        check("W · exec 없는 래퍼의 손주 gmsh — rc 1 · 시간 상한 · 그룹째 죽여 손주도 없다",
              rc == 1 and "gmsh_timeout_s" in out and not alive("4" + tok), (rc, alive("4" + tok), out[-300:]))

        # B — 출력을 쥔 프로세스를 뒤에 남기고 래퍼가 끝난다
        c = Case(root, "B", "sleep 8%s &\nexit 3\n" % tok, "gmsh_timeout_s: 60\n")
        rc, out, dt = c.run()
        check("B · 래퍼가 끝나면 뒤에 남은 프로세스가 출력을 쥐어도 %.1f 초에 놓는다(< 20) · rc 1 「Gmsh failed」 · 시간 상한 아님" % dt,
              rc == 1 and dt < 20 and "Gmsh failed (exit" in out and "gmsh_timeout_s =" not in out, (rc, dt, out[-300:]))

        # M — .msh 를 반쯤 쓰고 잠든다
        c = Case(root, "M", 'msh=$(sed -n \'s/^Save "\\(.*\\)";$/\\1/p\' "$1")\nprintf "$MeshFormat\\n2.2 0 8\\n" > "$msh"\n'
                            "exec sleep 5%s\n" % tok, "gmsh_timeout_s: 2\n")
        rc, out, dt = c.run()
        check("M · 반쯤 쓴 .msh 를 남기지 않는다(__mf.msh · .kr_tmp_mf.msh 모두) · rc 1", rc == 1 and not c.leftovers("*.msh") and
              not alive("5" + tok), (rc, c.leftovers("*")))

        # L — 로그 상한
        c = Case(root, "L", 'exec yes "Info    : gmsh spam %s"\n' % tok, "gmsh_log_max_mb: 1\n")
        SAFETY = ("prlimit", "--fsize=268435456")   # 상한 없는 판(고치기 전)이 로그로 디스크를 채우지 않게 — 고친 판에는 닿지 않는다
        rc, out, dt = c.run(pre=SAFETY)
        log = os.path.join(c.d, "mf_out__mf.log")
        size = os.path.getsize(log) if os.path.exists(log) else -1
        check("L · 쏟는 gmsh · gmsh_log_max_mb: 1 → rc 1 · 「gmsh_log_max_mb = 1 MB」 · 남긴 로그 %d 바이트(= 1 MiB) · %.1f 초" % (size, dt),
              rc == 1 and "gmsh_log_max_mb = 1 MB" in out and size == 1 << 20 and dt < 60, (rc, size, dt, out[-300:]))
        check("L · 덱 없음 · 쏟던 프로세스가 없다 · 화면은 로그 끝 100 줄만",
              not os.path.exists(os.path.join(c.d, "mf_out.k")) and not alive("spam " + tok) and
              sum(1 for l in out.splitlines() if ("spam " + tok) in l) <= 100 and "줄 생략" in out,
              (alive("spam " + tok), sum(1 for l in out.splitlines() if ("spam " + tok) in l)))

        # S — `gmsh:` 절 안의 키
        c = Case(root, "S", 'exec yes "Info    : gmsh spam %s"\n' % tok, "gmsh:\n  algorithm: hxt\n  gmsh_log_max_mb: 0.5\n")
        rc, out, dt = c.run(pre=SAFETY)
        log = os.path.join(c.d, "mf_out__mf.log")
        size = os.path.getsize(log) if os.path.exists(log) else -1
        check("S · gmsh: 절 안의 gmsh_log_max_mb: 0.5 → rc 1 · 로그 %d 바이트(= 512 KiB)" % size,
              rc == 1 and size == 1 << 19 and "gmsh_log_max_mb = 0.5 MB" in out, (rc, size, out[-300:]))

        # F — 이 프로세스의 파일 크기 상한이 더 작다
        c = Case(root, "F", 'exec yes "Info    : gmsh spam %s"\n' % tok)
        rc, out, dt = c.run(pre=("prlimit", "--fsize=8000000"))
        log = os.path.join(c.d, "mf_out__mf.log")
        size = os.path.getsize(log) if os.path.exists(log) else -1
        check("F · prlimit --fsize 8 MB 아래 기본 상한 → SIGXFSZ 로 죽지 않고 rc 1 · 「파일 크기 상한」 · 로그 %d ≤ 8000000" % size,
              rc == 1 and "파일 크기 상한" in out and 0 < size <= 8000000, (rc, size, out[-300:]))

        # E — 상한이 아닌 실패 · 긴 로그
        c = Case(root, "E", 'i=1\nwhile [ $i -le 250 ]; do echo "Info    : line $i"; i=$((i+1)); done\nexit 3\n')
        rc, out, dt = c.run()
        check("E · 상한 아닌 실패 → rc 1 · 「Gmsh failed (exit」 · 상한 안내 없음 · 끝 100 줄만(「앞 150 줄 생략」 · 첫 줄 없음 · 끝 줄 있음)",
              rc == 1 and "Gmsh failed (exit" in out and "gmsh_timeout_s" not in out and "앞 150 줄 생략" in out and
              "Info    : line 250" in out and "Info    : line 1\n" not in out and "Info    : line 151" in out and
              "Info    : line 150\n" not in out, out[-600:])

        # K — 설정 값 거절
        for key, val in (("gmsh_timeout_s", "0"), ("gmsh_timeout_s", "-1"), ("gmsh_timeout_s", "abc"), ("gmsh_log_max_mb", "0")):
            c = Case(root, "K_%s_%s" % (key, val.replace("-", "m")), "exit 0\n", "%s: %s\n" % (key, val))
            rc, out, dt = c.run()
            check("K · %s: %s → rc 1 · Config 오류가 그 키를 댄다 · gmsh 를 돌리지 않았다" % (key, val),
                  rc == 1 and "Config:" in out and key in out and not c.leftovers("*.kr_tmp_mf.*") and not c.leftovers("*__mf.*"),
                  out[-300:])

        # X — exec 없는 래퍼의 손주 gmsh · meshfix 를 바깥(제 세션 · 그룹)에서 죽인다
        c = Case(root, "X", "sleep 9%s\necho wrapper-done\n" % tok, "gmsh_timeout_s: 120\n")
        env = dict(os.environ, KOOREMAPPER_GMSH=c.stub)
        p = subprocess.Popen([BIN, "meshfix", "mf.yaml"], cwd=c.d, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
        t = time.time()
        while not alive("9" + tok) and time.time() - t < 60:
            time.sleep(0.1)
        started = bool(alive("9" + tok))
        os.killpg(p.pid, signal.SIGKILL)
        p.wait()
        t = time.time()
        while alive("9" + tok) and time.time() - t < 5:
            time.sleep(0.1)
        left = alive("9" + tok)
        for pid in left:
            os.kill(pid, signal.SIGKILL)
        check("X · meshfix 를 바깥에서 그룹째 SIGKILL 하면 exec 없는 래퍼가 띄운 gmsh(손주)도 5 초 안에 없다",
              started and not left, (started, left))

        # C — SIGCHLD 를 무시한 채 물려받았다
        c = Case(root, "C", "exit 9\n", "gmsh_timeout_s: 15\n")
        launch = "import signal, os, sys; signal.signal(signal.SIGCHLD, signal.SIG_IGN); os.execv(sys.argv[1], sys.argv[1:])"
        rc, out, dt = c.run(pre=("python3", "-I", "-c", launch), timeout=120)
        check("C · SIGCHLD SIG_IGN 을 물려받아도 곧 끝난 gmsh 를 본다 — rc 1 「Gmsh failed (exit」 · %.1f 초(< 10) · 시간 상한 아님" % dt,
              rc == 1 and "Gmsh failed (exit" in out and "gmsh_timeout_s =" not in out and dt < 10, (rc, dt, out[-300:]))

        # Z — 줄바꿈 없이 쏟는 출력의 화면 끝
        for tag, scr in (("nl", "head -c 3000000 /dev/zero | tr '\\0' 'a'\nexit 1\n"),
                         ("cr", "i=0\nwhile [ $i -lt 20000 ]; do printf 'Info    : [ %3d%%] meshing\\r' $((i%100)); i=$((i+1)); done\nexit 1\n")):
            c = Case(root, "Z" + tag, scr, "gmsh_log_max_mb: 8\n")
            rc, out, dt = c.run()
            check("Z · 줄바꿈 없는 긴 출력(%s) → rc 1 · 화면 %d 바이트(< 64 KiB) · 「바이트 가운데 끝」" % (tag, len(out.encode())),
                  rc == 1 and len(out.encode()) < 65536 and "바이트 가운데 끝" in out, (rc, len(out.encode()), out[:200]))

        # D — meshfix 가 SIGKILL 로 죽으면 gmsh 도
        c = Case(root, "D", "exec sleep 6%s\n" % tok, "gmsh_timeout_s: 120\n")
        env = dict(os.environ, KOOREMAPPER_GMSH=c.stub)
        p = subprocess.Popen([BIN, "meshfix", "mf.yaml"], cwd=c.d, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        t = time.time()
        while not alive("6" + tok) and time.time() - t < 60:
            time.sleep(0.1)
        started = bool(alive("6" + tok))
        p.send_signal(signal.SIGKILL)
        p.wait()
        t = time.time()
        while alive("6" + tok) and time.time() - t < 5:
            time.sleep(0.1)
        left = alive("6" + tok)
        for pid in left:
            os.kill(pid, signal.SIGKILL)
        check("D · meshfix 를 SIGKILL 로 죽이면 gmsh(제 그룹의 자식)도 죽는다(PR_SET_PDEATHSIG)", started and not left, (started, left))

        g = gmsh_path()
        if not check("gmsh 를 찾았다(KOOREMAPPER_GMSH 또는 dist/gmsh/gmsh) — 진짜 gmsh 항목 R · P", g is not None):
            raise SystemExit
        # R — 진짜 gmsh 는 그대로 돈다
        c = Case(root, "R", "exit 9\n", "gmsh_timeout_s: 600\ngmsh_log_max_mb: 64\n")
        rc, out, dt = c.run(gmsh=g, timeout=600)
        check("R · 진짜 gmsh · 상한 키를 적어도 rc 0 · 덱 · 임시 파일 없음",
              rc == 0 and os.path.exists(os.path.join(c.d, "mf_out.k")) and not c.leftovers("*.kr_tmp_*") and not c.leftovers("*__mf.*"),
              (rc, out[-400:]))

        # Y — gmsh 가 .msh 를 쓰다 죽었다(잘라 흉내)
        for code, want in (("139", "비정상으로 끝났다"), ("1", "끝까지 쓰이지 않았다")):
            script = ('"%s" "$@"\nmsh=$(sed -n \'s/^Save "\\(.*\\)";$/\\1/p\' "$1")\n'
                      'n=$(wc -c < "$msh"); keep=$((n * 9 / 10))\nhead -c "$keep" "$msh" > "$msh.t" && mv "$msh.t" "$msh"\nexit %s\n') % (g, code)
            c = Case(root, "Y" + code, script, "gmsh_timeout_s: 600\n")
            rc, out, dt = c.run(timeout=600)
            check("Y · .msh 를 90 %% 로 자르고 exit %s → rc 1 「%s」 · 덱 없음" % (code, want),
                  rc == 1 and want in out and not os.path.exists(os.path.join(c.d, "mf_out.k")), (rc, out[-400:]))

        # P — polish 의 gmsh 만 잠든다
        c = Case(root, "P", 'case "$1" in *.kr_tmp_pol*) exec sleep 7%s ;; esac\nexec "%s" "$@"\n' % (tok, g),
                 "gmsh_timeout_s: 8\npolish: true\npolish_jac: 0.2\npolish_max_iter: 1\n")
        rc, out, dt = c.run()
        check("P · polish 의 gmsh 가 상한에 걸리면 rc 1 · 「polish」 · 덱 없음 · 임시 파일 없음 · 잠든 프로세스 없음",
              rc == 1 and "polish" in out and "gmsh_timeout_s = 8 초" in out and not os.path.exists(os.path.join(c.d, "mf_out.k"))
              and not c.leftovers("*.kr_tmp_*") and not alive("7" + tok), (rc, c.leftovers("*"), out[-500:]))
    except SystemExit:
        pass
    finally:
        for marker in ("3" + tok, "4" + tok, "5" + tok, "6" + tok, "7" + tok, "8" + tok, "9" + tok, "spam " + tok):
            for pid in alive(marker):
                try:
                    os.kill(pid, signal.SIGKILL)
                except OSError:
                    pass
        shutil.rmtree(root, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL — %d 항 실패 / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f)
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
