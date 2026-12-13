#!/usr/bin/env python3
# 단독 merge 가 새 *SECTION_SOLID 에 덱에 없는 SECID 를 주는지(_TITLE · 셸 섹션 번호까지 센다) 보는 회귀 시험(2026-12-04 · F3)
"""단독 merge 의 새 SECID(사용자 결정 2026-12-04 「열셋 모두 고친다」 F3).

왜 이 시험이 있나.

  단독 merge 는 새 섹션 번호의 바닥을 맨 *SECTION_SOLID 의 첫 데이터 줄로만 셌다 — `*SECTION_SOLID_TITLE` 은 제목 줄을 SECID 로 읽어(0) 그
  섹션 번호를 몰랐고 셸 · 보 섹션은 아예 세지 않았다. 새 *SECTION_SOLID 가 그 번호를 다시 받아 SECID 가 둘인 덱(LS-DYNA 는 SECID 겹침을
  받지 않는다 — Vol_I *SECTION 「All section identifiers … must be unique」 · info --strict 의 망가진 카드)을 rc 0 으로 냈다. 이제 정본 섹션 훑기
  (ModelAssembler::sectionIdTop — 번호 커서 · 이월 적용과 같은 카드 묶음 가르기)로 센다.

무엇을 보나(덱 — 솔리드 파트 1(*SECTION_SOLID 1) · 2(*SECTION_SOLID_TITLE 2) · 셸 섹션 7).
  M-1 ★merge [1, 2] — 새 파트의 SECID 가 8(덱의 가장 큰 SECID 7 + 1) · SECID 마다 정의 하나 · info --strict rc 0

usage: test_merge_secid_title.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


DECK = "\n".join(["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (k + 1, x, y, z) for k, (x, y, z) in enumerate(
    [(x, y, z) for z in (0.0, 1.0, 2.0) for (x, y) in ((0, 0), (1, 0), (1, 1), (0, 1))])] + [
    "*PART", "lower", "%10d%10d%10d" % (1, 1, 1),
    "*PART", "upper", "%10d%10d%10d" % (2, 2, 2),
    "*SECTION_SOLID", "%10d%10d" % (1, 1),
    "*SECTION_SOLID_TITLE", "upper section", "%10d%10d" % (2, 1),
    "*SECTION_SHELL", "%10d%10d%10.1f%10d" % (7, 16, 1.0, 2), "%10.1f%10.1f%10.1f%10.1f" % (0.5, 0.5, 0.5, 0.5),
    "*MAT_ELASTIC", "%10d%10.2e%10.1f%10.2f" % (1, 7.8e-9, 210000.0, 0.3),
    "*MAT_ELASTIC", "%10d%10.2e%10.1f%10.2f" % (2, 2.0e-9, 1000.0, 0.35),
    "*ELEMENT_SOLID",
    "%8d%8d" % (1, 1) + "".join("%8d" % v for v in (1, 2, 3, 4, 5, 6, 7, 8)),
    "%8d%8d" % (2, 2) + "".join("%8d" % v for v in (5, 6, 7, 8, 9, 10, 11, 12)),
    "*END", ""])


def section_ids(text):
    """SECID → 정의 수(`_TITLE` 은 묶음마다 제목 줄 · 셸은 Card 2 까지 한 묶음)."""
    out, kw, rows = {}, None, []

    def flush():
        if not kw or not kw.startswith("*SECTION"):
            return
        t = 1 if kw.endswith("_TITLE") else 0
        step = t + (2 if kw.startswith("*SECTION_SHELL") else 1)
        for a in range(0, len(rows), step):
            if a + t < len(rows):
                sid = int(rows[a + t][:10])
                out[sid] = out.get(sid, 0) + 1
    for l in text.split("\n"):
        if l.startswith("*"):
            flush()
            kw, rows = l.split()[0].upper(), []
        elif kw and l.strip() and not l.startswith("$"):
            rows.append(l)
    flush()
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="merge_secid_")
    try:
        write(os.path.join(d, "m.k"), DECK)
        write(os.path.join(d, "mg.yaml"), "model: m.k\noutput: o.k\ndirection: z\nmethod: vrh\nmerge:\n  - pids: [1, 2]\n    name: \"M\"\n")
        rc, out = run(binary, d, "merge", "mg.yaml")
        t = open(os.path.join(d, "o.k"), encoding="utf-8", errors="replace").read() if rc == 0 else ""
        sids = section_ids(t)
        newsec = None
        lines = t.split("\n")
        for i, l in enumerate(lines):
            if l.startswith("*PART"):
                j = i + 2
                while j < len(lines) and lines[j].startswith("$"):
                    j += 1
                if j < len(lines) and lines[i + 1].strip() == "M":
                    newsec = int(lines[j][10:20])
        check("M-1 rc 0", rc == 0, out[-300:])
        check("M-1 ★새 파트 「M」 의 SECID 가 8(덱의 가장 큰 SECID 7 + 1 — _TITLE 섹션 2 · 셸 섹션 7 을 센다)", newsec == 8, (newsec, sids))
        check("M-1 ★SECID 마다 정의 하나(겹침 없음)", sids and all(v == 1 for v in sids.values()), sids)
        rc2, o2 = run(binary, d, "info", "o.k", "--strict")
        check("M-1 되읽기 info --strict rc 0", rc2 == 0, re.findall(r"\[ERROR\].*", o2)[:3])
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f[:400])
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
