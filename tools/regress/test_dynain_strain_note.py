#!/usr/bin/env python3
# assemble 이 따로 쓰는 dynain 머리의 「Strain type」 · 「Large deformation」 주석이 실제로 쓴 변형률 식을 말하는지 보는 회귀
"""dynain 머리의 주석(2026-12-26).

  replace 의 prestress 는 Green-Lagrange 변형률로 세는데 assemble 이 쓴 dynain 의 머리는 늘 「Engineering · Large deformation: No」 였다.
  1. replace(prestress: true) 만 — Green-Lagrange · Yes. 단독 prestress 의 머리와 같은 말이다.
  2. squeeze 만 — 예전 그대로 Engineering · No.
  3. 둘 다 — 두 식을 다 적는다. 카드(값)는 주석과 무관하게 그대로다.
사용: python3 -B tools/regress/test_dynain_strain_note.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_results_on_removed_elements as T   # noqa: E402 — 그 시험의 덱 · 단계 글 그대로


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="strainnote_")
    fails, n = [], 0
    try:
        for name, text in (("m.k", T.deck({1: ((0, 0, 0), (4, 4, 2), 1.0), 2: ((9, 0, 0), (2, 2, 1), 1.0)})), ("flat.k", T.deck({1: ((0, 0, 0), (8, 4, 2), 1.0)})), ("bent.k", T.deck({}, plate=1))):
            with open(os.path.join(d, name), "w") as f:
                f.write(text)
        rep = (T.REMOVE["replace"] % 1).replace("prestress: false", "prestress: true")
        squeeze = T.STRESS["squeeze"].replace("target_pid: 1", "target_pid: 2")
        for name, ops, kind, large in (("★replace(prestress) 만", rep, "Green-Lagrange", "Yes"), ("squeeze 만", squeeze, "Engineering", "No"),
                                       ("★squeeze · replace 둘 다", squeeze + rep, "Engineering · Green-Lagrange (replace)", "No")):
            with open(os.path.join(d, "c.yaml"), "w") as f:
                f.write("base_model: m.k\noutput: o\noperations:\n" + ops)
            r = subprocess.run([b, "assemble", "c.yaml"], cwd=d, capture_output=True, text=True, errors="replace", timeout=120)
            path = os.path.join(d, "o.dynain")
            head = [l.strip() for l in open(path, encoding="utf-8")][:20] if os.path.exists(path) else []
            ok = r.returncode == 0 and "$ Strain type: " + kind in head and "$ Large deformation: " + large in head
            n += 1
            print("  %-60s %s" % ("%s — %s · %s" % (name, kind, large), "OK" if ok else "FAIL"))
            if not ok:
                fails.append((name, r.returncode, [l for l in head if "train" in l or "deformation" in l], r.stdout[-300:]))
            if os.path.exists(path):
                os.remove(path)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print()
    if fails:
        print("FAIL %d / %d" % (len(fails), n))
        for f in fails:
            print("  - %s" % (f,))
        return 1
    print("ALL PASS — %d 항" % n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
