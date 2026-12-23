#!/usr/bin/env python3
# map 의 명령줄이 모르는 옵션 · 넘친 인자에서 멈추는지 재는 회귀 시험
"""map 의 명령줄 인자 (2026-12-23).

무엇이 문제였나.

  다른 명령은 모르는 `-` 옵션에서 「Unknown option」 rc 1 이다. map 은 말없이 건너뛰어, `--flipx` 라고 적은 실행이 뒤집지 않은 산출을 rc 0 으로 냈다.
  위치 인자가 넷이면 넷째를 버리고 셋째 자리에 산출을 썼다(rc 0) — 평판 덱을 둘 적으면 둘째 평판이 산출로 덮였다.

무엇을 보나.
  A. 모르는 옵션(앞 · 가운데 · 끝) · 값이 빠진 --bbox-align · --bbox-align-max-drift — rc 1 · 옵션 이름 · 산출 없음
  B. 위치 인자 넷 — rc 1 · 넘친 인자 · 셋째 자리의 파일이 그대로다
  C. 아는 옵션 · YAML 하나는 그대로 rc 0

usage: test_map_arguments.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS = []


def check(name, cond, detail=""):
    print("  %-96s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-600:]))


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="maparg_")

    def run(*a):
        for f in ("o.k",):
            if os.path.exists(os.path.join(d, f)):
                os.remove(os.path.join(d, f))
        p = subprocess.run([binary, *a], cwd=d, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        return p.returncode, p.stdout + p.stderr, os.path.exists(os.path.join(d, "o.k"))

    try:
        run("generate", "--dim-i", "6", "--dim-j", "3", "arc", "a")
        three = ["a_bent.k", "a_flat.k", "o.k"]
        for name, args, bad in (("앞 --flipx", ["--flipx"] + three, "--flipx"), ("가운데 -t", three[:1] + ["-t"] + three[1:], "-t"),
                                ("끝 --bbox_align", three + ["--bbox_align"], "--bbox_align"), ("끝 --bbox-align(값 없음)", three + ["--bbox-align"], "--bbox-align — 값이 없다"),
                                ("끝 --bbox-align-max-drift(값 없음)", three + ["--bbox-align-max-drift"], "--bbox-align-max-drift — 값이 없다")):
            rc, log, out = run("map", *args)
            check("A %s — rc 1 · 이름 · 산출 없음" % name, rc == 1 and any("[ERROR]" in l and "Unknown option: " + bad in l for l in log.splitlines()) and not out, (rc, out, log))
        shutil.copy(os.path.join(d, "a_flat.k"), os.path.join(d, "b_flat.k"))
        before = open(os.path.join(d, "b_flat.k"), "rb").read()
        rc, log, out = run("map", "a_bent.k", "a_flat.k", "b_flat.k", "o.k")
        check("B 위치 인자 넷 — rc 1 · 넘친 인자 o.k · 셋째 파일이 그대로다", rc == 1 and "인자가 4 개다" in log and "넘친 첫 인자: o.k" in log and not out and
              open(os.path.join(d, "b_flat.k"), "rb").read() == before, (rc, log))
        for name, args in (("셋", three), ("--single · --flip-x · --flip-input-z", ["--single", "--flip-x"] + three + ["--flip-input-z"]), ("-s · --bbox-align source · --bbox-align-max-drift 50", ["-s", "--bbox-align", "source"] + three + ["--bbox-align-max-drift", "50"])):
            rc, log, out = run("map", *args)
            check("C %s — rc 0 · 산출" % name, rc == 0 and out, (rc, log))
        with open(os.path.join(d, "c.yaml"), "w") as f:
            f.write("bent: a_bent.k\nflat: a_flat.k\noutput: o.k\n")
        rc, log, out = run("map", "c.yaml")
        check("C 설정 파일 하나 — rc 0 · 산출", rc == 0 and out, (rc, log))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%s" % ("FAILED %d" % len(FAILS) if FAILS else "ALL PASS"))
    for f in FAILS:
        print("  - " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
