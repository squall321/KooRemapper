#!/usr/bin/env python3
# generate-var 의 reference.flat_mesh 를 설정 파일이 있는 폴더에서 찾는지 재는 회귀 시험
"""generate-var `reference.flat_mesh` — 설정 파일 폴더 기준(사용자 결정 2026-12-23).

왜 이 시험이 있나.

  YAML 에 적은 상대 경로는 그 YAML 이 있는 폴더에서 찾는다(설명서 §3.1 (a)). `generate-var` 의 참조 메시만 작업 폴더에서 찾아, 다른 폴더에서 부르면 열지 못하거나 작업
  폴더에 있는 같은 이름의 다른 메시로 크기를 맞췄다(rc 0). 명령행 `--ref` 는 작업 폴더 기준 그대로다.

크기는 산출의 절점 상자로 잰다(평평한 판 · 참조 메시의 상자와 같아야 한다).

usage: test_genvar_ref_dir.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]
ZONES = "type: flat\nelements_j: 2\nelements_k: 1\nvariable_density:\n" + "".join("  %s:\n    num_elements: 2\n    length: 1.0\n" % z for z in (
    "zone1_dense_start", "zone2_increasing", "zone3_sparse", "zone4_decreasing", "zone5_dense_end"))


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-500:]))


def box(lx, ly, lz):
    o = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (i + 1, x * lx, y * ly, z * lz) for i, (x, y, z) in enumerate(
        [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)])]
    return "\n".join(o + ["*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % i for i in range(1, 9)), "*END"]) + "\n"


def size(path):
    rows, on = [], False
    for l in open(path):
        if l[:1] == "*":
            on = l.startswith("*NODE")
        elif on and l[:1] != "$":
            rows.append([float(l[8 + 16 * a:24 + 16 * a]) for a in range(3)])
    return tuple(round(max(c) - min(c), 3) for c in zip(*rows))


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="gvref_")

    def put(rel, text):
        p = os.path.join(d, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)

    def go(ref, *args, cfg="cfg/v.yaml", out="out.k"):
        put(cfg, ("reference:\n  flat_mesh: \"%s\"\n" % ref if ref else "") + ZONES)
        o = os.path.join(d, out)
        if os.path.exists(o) and out == "out.k":
            os.remove(o)
        p = subprocess.run([b, "generate-var", *args, cfg, out], capture_output=True, text=True, timeout=300, cwd=d, encoding="utf-8", errors="replace")
        return p.returncode, size(o) if p.returncode == 0 and os.path.exists(o) else None, p.stdout + p.stderr

    try:
        put("cfg/ref.k", box(30, 7, 2))
        put("other/ref2.k", box(40, 8, 3))
        r = go("ref.k")
        check("A 설정 옆의 참조 메시를 찾는다(작업 폴더에는 없다)", r[:2] == (0, (30.0, 7.0, 2.0)), r)
        r = go("../other/ref2.k")
        check("A 폴더가 붙은 상대 경로도 설정 폴더에서 푼다", r[:2] == (0, (40.0, 8.0, 3.0)), r)
        r = go(os.path.join(d, "other", "ref2.k"))
        check("A 절대 경로는 그대로", r[:2] == (0, (40.0, 8.0, 3.0)), r)
        put("ref.k", box(99, 9, 9))                                    # 작업 폴더의 같은 이름 — 크기가 다르다
        r = go("ref.k")
        check("B 작업 폴더에 같은 이름이 있어도 설정 옆의 것을 쓴다(예전엔 작업 폴더의 것 · rc 0)", r[:2] == (0, (30.0, 7.0, 2.0)), r)
        r = go("ref.k", cfg="v.yaml")
        check("B 설정이 작업 폴더에 있으면 전과 같다", r[:2] == (0, (99.0, 9.0, 9.0)), r)
        r = go("ref.k", "--ref", "ref.k")
        check("B 명령행 --ref 는 작업 폴더 기준 · 설정의 것을 이긴다", r[:2] == (0, (99.0, 9.0, 9.0)), r)
        r = go("nowhere.k", "--no-scale")
        check("B --no-scale 이면 참조 메시를 열지 않는다", r[0] == 0 and r[1], r)
        os.remove(os.path.join(d, "cfg", "ref.k"))
        r = go("ref.k")
        check("C 설정 옆에 없으면 rc 1 — 찾은 자리를 말하고 작업 폴더로 되돌아가지 않는다", r[0] == 1 and "cfg/ref.k" in r[2] and not os.path.exists(os.path.join(d, "out.k")), r)
        put("cfg/ref.k", box(30, 7, 2))
        before = open(os.path.join(d, "cfg", "ref.k")).read()
        r = go("ref.k", out="cfg/ref.k")
        check("C 산출이 그 참조 메시와 같은 파일이면 쓰기 전에 거절한다", r[0] == 1 and open(os.path.join(d, "cfg", "ref.k")).read() == before, r)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d (OK %d)" % (len(FAILS), N[0] - len(FAILS)))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % N[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
