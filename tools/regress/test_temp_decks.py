#!/usr/bin/env python3
# 덱 사본을 공용 임시 폴더에 둘 때 나만 읽는 권한 · 새로 만들기 · 프로세스마다 다른 이름인지 재는 회귀 시험
"""임시 덱 사본 (2026-12-23).

무엇이 문제였나. 인클루드를 펼쳐 읽는 자리(info · surfmesh · modelmeta …)와 조각 넣기(cad_solid_merge_to_deck)가 덱 본문을 임시 폴더에 0644 로 썼다.
펼쳐 읽는 자리의 이름은 덱 경로의 해시와 객체 주소뿐이라 같은 덱을 동시에 읽는 두 실행이 같은 이름을 쓸 수 있었다.

무엇을 보나(strace 가 없으면 권한 · 이름은 건너뛴다).
  A. 자리마다 처음 여는 것이 O_CREAT · O_EXCL · 0600 이고, 끝나면 임시 폴더가 빈다
  B. 주소 배치를 고정(setarch -R)하고 두 번 돌려도 이름이 다르고, 이름에 그 프로세스 번호가 있다
  C. 만들 수 없는 임시 폴더면 예전처럼 주 덱만 읽고 말한다

usage: test_temp_decks.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FAILS = []


def check(name, cond, detail=""):
    print("  %-96s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-900:]))
    return cond


def run(args, cwd, tmp):
    p = subprocess.run(args, cwd=cwd, capture_output=True, text=True, errors="replace", timeout=300, env=dict(os.environ, TMPDIR=tmp))
    return p.returncode, p.stdout + p.stderr


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="kr_tmpdeck_")
    tmp = os.path.join(d, "tmp")
    os.makedirs(tmp)
    cube = ["%8d%16.8f%16.8f%16.8f" % (i + 1, x, y, z) for i, (x, y, z) in
            enumerate(((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)))]
    card = ["*PART", "p", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SOLID", "%10d%10d" % (1, 1), "*MAT_ELASTIC", "%10d%10s%10s%10s" % (1, "7.8e-9", "2.1e5", "0.3"),
            "*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % n for n in range(1, 9))]
    inc = lambda kw: ("\n".join(kw + ["*NODE"] + cube + ["*END"]) + "\n")
    files = {"main.k": "\n".join(["*KEYWORD", "*INCLUDE", "mesh.k"] + card + ["*END"]) + "\n", "mesh.k": inc(["*KEYWORD"]),
             "i10.k": "\n".join(["*KEYWORD I10=Y", "*INCLUDE", "bare.k", "*PART", "p", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SOLID", "%10d%10d" % (1, 1),
                                 "*MAT_ELASTIC", "%10d%10s%10s%10s" % (1, "7.8e-9", "2.1e5", "0.3"), "*NODE"] + ["%10d%16.8f%16.8f%16.8f" % (n + 1, *p) for n, p in
                                 enumerate(((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)))] +
                                ["*ELEMENT_SOLID", "%10d%10d" % (1, 1) + "".join("%10d" % n for n in range(1, 9)), "*END"]) + "\n",
             "bare.k": "*SET_PART_LIST\n%10d\n%10d\n" % (1, 1), "split.yaml": "base_model: i10.k\noutput: s\noperations:\n  - type: split\n    target_pid: 1\n"}
    for n, t in files.items():
        with open(os.path.join(d, n), "w") as f:
            f.write(t)
    ex = os.path.join(ROOT, "examples", "cad_solid_merge_to_deck")
    m = os.path.join(d, "merge")
    shutil.copytree(ex, m)
    strace, setarch = shutil.which("strace"), shutil.which("setarch")
    fixed = [setarch, os.uname().machine, "-R"] if setarch and subprocess.run([setarch, os.uname().machine, "-R", "true"], capture_output=True).returncode == 0 else []
    log = os.path.join(d, "trace.log")
    places = (("펼쳐 읽기(info)", [b, "info", "main.k"], d, 0), ("조각 넣기(cad_solid_merge_to_deck)", [b, "cad_solid_merge_to_deck", "merge.yaml"], m, 0),
              ("폭 물려받기(I10 주 덱 · *KEYWORD 없는 인클루드)", [b, "assemble", "split.yaml"], d, 0))
    try:
        for name, args, cwd, want in places:
            names = []
            for _ in range(2):
                rc, out = run((fixed + [strace, "-f", "-e", "trace=open,openat", "-o", log] if strace else []) + args, cwd, tmp)
                if not check("A %s — rc %d · 임시 폴더에 남은 것 없음" % (name, want), rc == want and not os.listdir(tmp), (rc, os.listdir(tmp), out[-400:])):
                    break
                if not strace:
                    continue
                first = {}
                for l in open(log, encoding="utf-8", errors="replace"):
                    got = re.search(r'^(\d+)\s.*"(%s/[^"]+)".*O_CREAT' % re.escape(tmp), l)
                    if got and got.group(2) not in first:
                        first[got.group(2)] = (got.group(1), l.strip())
                names.append(first)
            if len(names) != 2:
                continue
            check("A ★%s — 처음 여는 것이 O_EXCL · 0600 이다" % name, all(f and all("O_EXCL" in l and "0600" in l for _, l in f.values()) for f in names), names)
            check("B ★%s — 주소를 고정해도 두 실행의 이름이 다르고 이름에 프로세스 번호가 있다" % name, not set(names[0]) & set(names[1]) and
                  all(f and all(pid in os.path.basename(p) for p, (pid, _) in f.items()) for f in names), names)
        rc, out = run([b, "info", "main.k"], d, tmp)
        ok_nodes = re.search(r"Nodes:\s*(\d+)", out)
        check("C 펼쳐 읽은 info 는 인클루드의 절점 8 개를 센다", rc == 0 and ok_nodes and ok_nodes.group(1) == "8", out[-500:])
        os.chmod(tmp, 0o500)
        if os.geteuid() != 0:
            rc, out = run([b, "info", "main.k"], d, tmp)
            check("C 임시 폴더에 쓸 수 없으면 주 덱만 읽었다고 말한다", "주 덱만 읽었다" in out, (rc, out[-500:]))
        os.chmod(tmp, 0o700)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%s" % ("ALL PASS" if not FAILS else "%d FAIL" % len(FAILS)))
    for f in FAILS:
        print("  - " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
