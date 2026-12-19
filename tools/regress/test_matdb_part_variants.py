#!/usr/bin/env python3
# matdb 가 옵션 *PART_*(CONTACT · INERTIA)만 쓰는 재질을 고아로 지우지 않는지 보는 회귀 시험(2026-12-19 · deck_variants 적대적 검토 #1)
"""`matdb` — 재질 바꾸기 뒤 「고아 재질」 지우기가 옵션 *PART_* 파트가 쓰는 MID 를 지우지 않는다.

왜 이 시험이 있나 (2026-12-19).

  matdb 의 MID → 파트 제목 표(3b)는 *PART_CONTACT 를 건너고 *PART_INERTIA 를 제목 없이 읽는다. 그래서 그 파트만 쓰는 재질은 「쓰는 파트가 없는
  재질」 로 보여, 규칙이 있는 실행(match · mid · match_part)에서 고아로 지워졌다 — 그 파트는 없는 MID 를 가리키는 덱이 rc 0 으로 나갔다(deck_variants 의 mat 이
  matdb 엔진을 쓰다 드러났다). 이제 어느 *PART 묶음(옵션 접미사 포함 · 주 덱 · 인클루드)이든 쓰는 MID 는 고아가 아니다.

usage: test_matdb_part_variants.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
FAILS = []

DECK = """*KEYWORD
*NODE
       1       0.0       0.0       0.0
       2       1.0       0.0       0.0
       3       1.0       1.0       0.0
       4       0.0       1.0       0.0
       5       2.0       0.0       0.0
       6       2.0       1.0       0.0
       7       3.0       0.0       0.0
       8       3.0       1.0       0.0
*ELEMENT_SHELL
       1       1       1       2       3       4
       2       2       2       5       6       3
       3       3       5       7       8       6
*PART
PLATE_STS
         1         1         1
*PART_CONTACT
CONTACT_PART
         2         1         2
       0.2       0.1
*PART_INERTIA
INERTIA_PART
         3         1         3
       0.0       0.0       0.0
       1.0       0.0       0.0       1.0       0.0       1.0
       0.0       0.0       0.0
*SECTION_SHELL
         1         2       1.0         2
       1.0       1.0       1.0       1.0
*MAT_ELASTIC_TITLE
Mobile.STS304
         1   7.8e-09  210000.0       0.3
*MAT_ELASTIC_TITLE
contact_mat
         2   7.8e-09  100000.0       0.3
*MAT_ELASTIC_TITLE
inertia_mat
         3   7.8e-09   50000.0       0.3
*END
"""


def check(name, cond, detail=""):
    print("  %-90s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail)[-500:]))


def mat_ids(path):
    ids, kw, row = set(), None, 0
    for ln in open(path, encoding="utf-8", errors="replace"):
        if ln.startswith("*"):
            kw, row = ln.strip().upper(), 0
            continue
        if ln.startswith("$") or not ln.strip() or not kw or not kw.startswith("*MAT_"):
            continue
        row += 1
        if (kw.endswith("_TITLE") and row == 2) or (not kw.endswith("_TITLE") and row == 1):
            m = re.match(r"\s*(\d+)", ln[:10])
            if m:
                ids.add(int(m.group(1)))
    return ids


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    tmp = tempfile.mkdtemp(prefix="matdbpv_")
    try:
        for tag, rule in (("match", "  - match: \"Mobile.STS304\"\n"), ("match_part", "  - match_part: \"PLATE_STS\"\n    match: \"TPU\"\n")):
            d = os.path.join(tmp, tag)
            os.makedirs(d)
            shutil.copytree(os.path.join(REPO, "materials"), os.path.join(d, "materials"))
            with open(os.path.join(d, "deck.k"), "w", newline="\n") as f:
                f.write(DECK)
            with open(os.path.join(d, "m.yaml"), "w", newline="\n") as f:
                f.write("model: deck.k\noutput: out.k\nmaterials:\n" + rule)
            p = subprocess.run([binary, "matdb", "m.yaml"], cwd=d, capture_output=True, text=True, timeout=300)
            out = os.path.join(d, "out.k")
            ids = mat_ids(out) if os.path.isfile(out) else set()
            check("%s — rc 0 · *PART_CONTACT 의 MID 2 · *PART_INERTIA 의 MID 3 재질이 남는다" % tag,
                  p.returncode == 0 and {2, 3} <= ids, (p.returncode, sorted(ids), (p.stdout + p.stderr)[-400:]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d FAIL" % len(FAILS) if FAILS else "\nALL PASS")
    for f in FAILS:
        print("FAIL: " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
