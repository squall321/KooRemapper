#!/usr/bin/env python3
# disconnect full 이 원 섹션을 *SECTION_SOLID_PERI 로 바꿀 때 섹션 꼴(_TITLE · 쌓인 묶음 · 옵션 · 인클루드 · 쉼표)마다 SECID 가 한 번만 남는지 보는 회귀 시험(δ7a N3)
"""disconnect full 의 PERI 바꿔치기와 섹션 꼴(δ7a N3 · 2026-12-06).

왜 이 시험이 있나.

  disconnect full 은 대상 파트의 *SECTION_SOLID 를 지우고 같은 SECID 의 *SECTION_SOLID_PERI 를 덱 끝에 더한다. 지우기는 맨 *SECTION_SOLID 블록의
  첫 데이터 줄만 보았다 — `*SECTION_SOLID_TITLE` · 한 블록의 둘째 묶음 · `*SECTION_SOLID_EFG` · 인클루드 안의 섹션이면 원 섹션이 남아 같은 SECID 가
  둘이었고(되읽기 strict rc 1), 그 SECID 가 블록의 첫 묶음이면 블록의 나머지 묶음까지 지워 다른 파트의 섹션이 사라졌다(rc 0).

무엇을 보나(덱 — PID 1(대상) SECID 1 · PID 2 SECID 2, 두 육면체가 면을 맞댐).
  P-1 맨 *SECTION_SOLID — PERI 1 · SECID 2 그대로(앞 판과 같다) · ★다 지운 블록의 주석 줄도 지운다(becf670d 는 키워드 · 카드만 지워 주석이 앞
      블록 *PART 아래에 매달렸다)
  P-2 ★*SECTION_SOLID_TITLE — *SECTION_SOLID_PERI_TITLE(제목 그대로) · 원 섹션은 사라진다
  P-3 ★한 블록에 쌓인 묶음(1 · 2 / 2 · 1 / _TITLE 2 · 1) — 그 묶음만 지우고 다른 묶음(PID 2 몫)은 바이트 그대로
  P-4 ★*SECTION_SOLID_EFG · 인클루드 안의 섹션 — 대상 파트를 새 SECID 3 으로 옮겨 PERI 3(원 섹션은 그대로 남는다) · 글 「원 섹션은 그대로 남는다」
  P-5 쉼표 Card 1(블록에 그 한 줄뿐) — 제자리에서 PERI 1(앞 판과 같다)
  P-6 같은 assemble 의 elform 2 → disconnect full(PID 1 · SECID 1 을 PID 3 도 쓴다) = 두 걸음(사본 SECID 4 가 PERI 로)
  P-7 되읽기 info --strict rc 0 · 덱의 SECID 가 저마다 한 번
  시작 판(3c451cd4)에서 빨강 — ★.

usage: test_disconnect_full_peri_sections.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-700:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def nd(i, x, y, z):
    return "%8d%16.6f%16.6f%16.6f" % (i, x, y, z)


S1, S2 = "%10d%10d" % (1, 1), "%10d%10d" % (2, 1)


def deck(secs, extra=(), third=False):
    c = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
    L = ["*KEYWORD", "*NODE"] + [nd(k + 1, *p) for k, p in enumerate(c)] + [nd(9, 2, 0, 0), nd(10, 2, 1, 0), nd(11, 2, 0, 1), nd(12, 2, 1, 1)]
    L += ["*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % n for n in range(1, 9)),
          "%8d%8d%8d%8d%8d%8d%8d%8d%8d%8d" % (2, 2, 2, 9, 10, 3, 6, 11, 12, 7)]
    if third:
        L[1:1] = []
        L += ["%8d%8d" % (3, 3) + "".join("%8d" % n for n in range(21, 29))]
        L[2:2] = [nd(21 + k, 5 + x, y, z) for k, (x, y, z) in enumerate(c)]
    L += ["*PART", "a", "%10d%10d%10d" % (1, 1, 1), "*PART", "b", "%10d%10d%10d" % (2, 2, 1)]
    if third:
        L += ["*PART", "c", "%10d%10d%10d" % (3, 1, 1)]
    L += secs + ["*MAT_ELASTIC", "         1 7.850e-09  210000.0      0.30"] + list(extra) + ["*END", ""]
    return "\n".join(L)


def blocks(text):
    out, cur = [], None
    for l in text.split("\n"):
        if l.startswith("*"):
            cur = [l.strip().upper(), []]
            out.append(cur)
            continue
        if cur is not None and l.strip() and not l.startswith("$"):
            cur[1].append(l.rstrip())
    return out


def secs_of(text):
    """[(키워드, SECID, 묶음 줄들)] — 쌓인 묶음도 저마다(맨 솔리드 · PERI 는 Card 1 · 2 를 아는 만큼)"""
    out = []
    for kw, rows in blocks(text):
        if not kw.startswith("*SECTION"):
            continue
        t = 1 if kw.endswith("_TITLE") else 0
        n = 2 if "PERI" in kw else (2 if "EFG" in kw else 1)
        k = 0
        while k < len(rows):
            grp = rows[k:k + t + n]
            card = grp[t] if len(grp) > t else ""
            sid = int(card.split(",")[0]) if "," in card else int(card[0:10])
            out.append((kw, sid, grp))
            k += t + n
    return out


def part_sec(text):
    r = {}
    for kw, rows in blocks(text):
        if kw.startswith("*PART"):
            for k in range(0, len(rows) - 1, 2):
                r[int(rows[k + 1][0:10])] = int(rows[k + 1][10:20])
    return r


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="peri_secs_")
    outs = []
    try:
        def go(tag, text, files=(), ops="  - type: disconnect\n    mode: full\n    target_pid: 1\n"):
            sub = os.path.join(d, tag)
            os.makedirs(sub)
            with open(os.path.join(sub, "m.k"), "w", newline="\n") as f:
                f.write(text)
            for name, t in files:
                with open(os.path.join(sub, name), "w", newline="\n") as f:
                    f.write(t)
            with open(os.path.join(sub, "c.yaml"), "w", newline="\n") as f:
                f.write("base_model: m.k\noutput: o\noperations:\n" + ops)
            rc, out = run(binary, sub, "assemble", "c.yaml")
            p = os.path.join(sub, "o.k")
            t = open(p).read() if rc == 0 and os.path.exists(p) else ""
            if t:
                outs.append(sub)
            return rc, out, t

        rc, out, t = go("plain", deck(["*SECTION_SOLID", "$#   secid    elform  (sec one)", S1, "*SECTION_SOLID", S2]))
        ss = secs_of(t)
        check("P-1 맨 *SECTION_SOLID — PERI 1 · SECID 2 그대로", rc == 0 and [(k, s) for k, s, _ in ss] == [("*SECTION_SOLID", 2), ("*SECTION_SOLID_PERI", 1)], (rc, ss, out[-300:]))
        check("P-1 ★다 지운 블록은 주석 줄까지 지운다(앞 블록에 매달린 「(sec one)」 주석 없음)", rc == 0 and "(sec one)" not in t, t[-600:])
        rc, out, t = go("title", deck(["*SECTION_SOLID_TITLE", "sec one", S1, "*SECTION_SOLID", S2]))
        ss = secs_of(t)
        check("P-2 ★_TITLE — *SECTION_SOLID_PERI_TITLE(제목 「sec one」) · 원 섹션 사라짐", rc == 0 and [(k, s) for k, s, _ in ss] == [("*SECTION_SOLID", 2), ("*SECTION_SOLID_PERI_TITLE", 1)] and
              ss[1][2][0] == "sec one", (rc, ss, out[-300:]))
        for tag, sec in (("stack1", ["*SECTION_SOLID", S1, S2]), ("stack2", ["*SECTION_SOLID", S2, S1]), ("stackT", ["*SECTION_SOLID_TITLE", "two", S2, "one", S1])):
            rc, out, t = go(tag, deck(sec))
            ss = secs_of(t)
            keep = [x for x in ss if x[1] == 2]
            want2 = ["two", S2] if tag == "stackT" else [S2]
            check("P-3 ★쌓인 묶음(%s) — SECID 1 만 PERI · SECID 2 묶음 바이트 그대로 · SECID 한 번씩" % tag, rc == 0 and sorted(s for _, s, _ in ss) == [1, 2] and
                  len(keep) == 1 and keep[0][2] == want2 and [k for k, s, _ in ss if s == 1][0].startswith("*SECTION_SOLID_PERI") and part_sec(t) == {1: 1, 2: 2},
                  (rc, ss, out[-300:]))
        for tag, text, files in (("efg", deck(["*SECTION_SOLID_EFG", S1, "%10.1f%10.1f%10.1f" % (1.1, 1.1, 1.1), "*SECTION_SOLID", S2]), ()),
                                 ("incl", deck(["*SECTION_SOLID", S2], extra=["*INCLUDE", "s1.k"]), (("s1.k", "*KEYWORD\n*SECTION_SOLID\n" + S1 + "\n*END\n"),))):
            rc, out, t = go(tag, text, files)
            ss = secs_of(t)
            check("P-4 ★%s — 대상 파트를 새 SECID 3 으로 · PERI 3 · 원 섹션은 그대로 남는다" % tag, rc == 0 and part_sec(t) == {1: 3, 2: 2} and
                  ("*SECTION_SOLID_PERI", 3) in [(k, s) for k, s, _ in ss] and "원 섹션은 그대로 남는다" in out and
                  sorted(s for _, s, _ in ss) == ([1, 2, 3] if tag == "efg" else [2, 3]), (rc, part_sec(t), ss, out[-400:]))
        rc, out, t = go("comma", deck(["*SECTION_SOLID", "1,1", "*SECTION_SOLID", S2]))
        ss = secs_of(t)
        check("P-5 쉼표 Card 1 — 제자리에서 PERI 1", rc == 0 and [(k, s) for k, s, _ in ss] == [("*SECTION_SOLID", 2), ("*SECTION_SOLID_PERI", 1)] and part_sec(t) == {1: 1, 2: 2},
              (rc, ss, out[-300:]))
        # P-6
        base6 = deck(["*SECTION_SOLID", S1, "*SECTION_SOLID", S2, "*SECTION_SOLID", "%10d%10d" % (3, 1)], third=True)
        rc, out, t = go("chain", base6, ops="  - type: elform\n    target_pid: 1\n    target_elform: 2\n  - type: disconnect\n    mode: full\n    target_pid: 1\n")
        rca, outa, ta = go("chain_a", base6, ops="  - type: elform\n    target_pid: 1\n    target_elform: 2\n")
        rcb, outb, tb = go("chain_b", ta, ops="  - type: disconnect\n    mode: full\n    target_pid: 1\n") if ta else (1, "", "")
        norm = lambda x: sorted((k, s, tuple(g)) for k, s, g in secs_of(x))
        check("P-6 같은 assemble 의 elform 2 → disconnect full = 두 걸음(사본 SECID 4 가 PERI)", rc == 0 and rcb == 0 and part_sec(t) == part_sec(tb) == {1: 4, 2: 2, 3: 1} and
              norm(t) == norm(tb) and ("*SECTION_SOLID_PERI", 4) in [(k, s) for k, s, _ in secs_of(t)], (rc, rcb, secs_of(t), secs_of(tb), out[-300:]))
        bad = []
        for sub in outs:
            rc, info = run(binary, sub, "info", "o.k", "--strict")
            ids = [s for _, s, _ in secs_of(open(os.path.join(sub, "o.k")).read())]
            if rc != 0 or len(ids) != len(set(ids)):
                bad.append((os.path.basename(sub), rc, ids, info[-200:]))
        check("P-7 되읽기 info --strict rc 0 · SECID 한 번씩(%d 덱)" % len(outs), outs and not bad, bad)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f[:700])
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
