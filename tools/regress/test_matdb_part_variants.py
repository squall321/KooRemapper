#!/usr/bin/env python3
# matdb 가 옵션 *PART_*(CONTACT · INERTIA)만 쓰는 재질을 고아로 지우지 않는지 · match_part 가 그 파트와 짧은 카드 줄의 파트를 고르는지 보는 회귀 시험(2026-12-19 · 12-26)
"""`matdb` — 재질 바꾸기 뒤 「고아 재질」 지우기가 옵션 *PART_* 파트가 쓰는 MID 를 지우지 않는다.

왜 이 시험이 있나 (2026-12-19).

  matdb 의 MID → 파트 제목 표(3b)는 *PART_CONTACT 를 건너고 *PART_INERTIA 를 제목 없이 읽는다. 그래서 그 파트만 쓰는 재질은 「쓰는 파트가 없는
  재질」 로 보여, 규칙이 있는 실행(match · mid · match_part)에서 고아로 지워졌다 — 그 파트는 없는 MID 를 가리키는 덱이 rc 0 으로 나갔다(deck_variants 의 mat 이
  matdb 엔진을 쓰다 드러났다). 이제 어느 *PART 묶음(옵션 접미사 포함 · 주 덱 · 인클루드)이든 쓰는 MID 는 고아가 아니다.

  B(2026-12-26 · 미룬 결함 36) — match_part 가 카드 줄이 서른 칸보다 짧은 파트(왼쪽 맞춤 · 쉼표 · 공백으로 벌린 줄)와 옵션 *PART 의 파트를 건너뛰고 「No DB match」 라고
  틀린 까닭을 댔다(rc 0 · 재질 그대로). 이제 그 파트도 새 MID 를 받는다. 단독과 assemble 이 같다.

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


TITLES = {"PLATE_STS": 1, "CONTACT_PART": 2, "INERTIA_PART": 3}


def part_mids(path):
    """제목 다음 줄(파트 카드)의 (PID, MID) — 쉼표 · 칸 · 20 칸 꼴"""
    L = [l.rstrip("\n") for l in open(path, encoding="utf-8", errors="replace")]
    out = {}
    for t, l in zip(L, L[1:]):
        if t in TITLES:
            c = l.split(",") if "," in l else l.split()
            out[int(c[0])] = int(c[2])
    return out


def match_part(binary, tmp):
    card = "         1         1         1\n"
    forms = [("왼쪽 맞춤", "PLATE_STS", DECK.replace(card, "1         1         1\n", 1)),
             ("쉼표", "PLATE_STS", DECK.replace(card, "1,1,1\n", 1)),
             ("공백으로 벌린 줄", "PLATE_STS", DECK.replace(card, "  1  1  1\n", 1)),
             ("20 칸(*PART+)", "PLATE_STS", DECK.replace("*PART\nPLATE_STS\n" + card, "*PART+\nPLATE_STS\n%20d%20d%20d\n" % (1, 1, 1), 1)),
             ("*PART_CONTACT", "CONTACT_PART", DECK), ("*PART_INERTIA", "INERTIA_PART", DECK),
             ("*PART_CONTACT · 쉼표", "CONTACT_PART", DECK.replace("         2         1         2\n", "2,1,2\n", 1))]
    for i, (what, title, text) in enumerate(forms):
        got = []
        for chain in (False, True):
            d = os.path.join(tmp, "mp%d%d" % (i, chain))
            os.makedirs(d)
            os.symlink(os.path.join(REPO, "materials"), os.path.join(d, "materials"))
            with open(os.path.join(d, "deck.k"), "w", newline="\n") as f:
                f.write(text)
            rule = "materials:\n  - match_part: \"%s\"\n    match: \"TPU\"\n" % title
            with open(os.path.join(d, "m.yaml"), "w", newline="\n") as f:
                f.write("base_model: deck.k\noutput: out\noperations:\n  - type: matdb\n" + "".join("    " + l + "\n" for l in rule.splitlines()) if chain
                        else "model: deck.k\noutput: out\n" + rule)
            p = subprocess.run([binary, "assemble" if chain else "matdb", "m.yaml"], cwd=d, capture_output=True, text=True, timeout=300)
            out, say = os.path.join(d, "out.k"), p.stdout + p.stderr
            mids = part_mids(out) if os.path.isfile(out) else {}
            pid = TITLES[title]
            ok = p.returncode == 0 and 'part "%s"' % title in say and mids.get(pid, 0) > 3 and mids[pid] in mat_ids(out) and all(mids.get(q) == q for q in (1, 2, 3) if q != pid)
            got.append(mids)
            check("B %s — match_part 가 그 파트에 새 재질을 준다 · 나머지 그대로 [%s]" % (what, "assemble" if chain else "단독"), ok, (p.returncode, mids, say[-300:]))
        check("B %s — 두 길이 같다" % what, got[0] == got[1], got)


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
        match_part(binary, tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d FAIL" % len(FAILS) if FAILS else "\nALL PASS")
    for f in FAILS:
        print("FAIL: " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
