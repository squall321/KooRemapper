#!/usr/bin/env python3
# 재질 · 섹션 · 모래시계를 나눠 쓰는 다른 파트를 빠짐없이 세는지 보는 회귀 시험(matswap · matdb · ale · cclip · extract_surface)
"""**다른 파트가 쓰는 번호** — 파트 하나의 재질 · 섹션을 바꾸는 op 이 같은 번호를 쓰는 다른 파트를 다 본다.

왜 이 시험이 있나 (2026-12-26).

  op 마다 「이 번호를 쓰는 파트가 또 있나」 를 제 손으로 세었고, 모두 맨 *PART 만 보았다. 그래서 *PART_CONTACT · *PART_INERTIA 파트, *PART_COMPOSITE 의 층,
  인클루드의 파트, 같은 실행의 앞 op 이 더한 파트가 쓰는 *MAT · *SECTION · *HOURGLASS 를 matswap 이 지우고 그 번호에 번들 재질을 적었다 — 남은 파트는 없는
  섹션을 가리키거나 말없이 고무가 됐다(종료 코드 0). ale 는 그 섹션을 ALE 요소식으로 바꿨고, matdb 는 층의 재질을 고아로 지웠다. 이제 한 셈
  (`part_cards::addUses`)을 함께 쓴다.

신탁은 이 시험이 따로 짓는다 — 산출(과 그 인클루드)의 파트 · 층이 가리키는 번호마다 정의가 있는지, 고르지 않은 파트의 카드와 그 재질의 E · 섹션의 ELFORM 이
입력과 같은지 본다.

  A matswap — 이웃 파트의 꼴마다 × 세 길(자리 인자 · YAML · assemble) × 칸 꼴(표준 · LONG · 쉼표)
  B extract_surface → matswap 한 번에 = 두 걸음
  C 옵션 꼴 파트도 바꾼다(고르기 · swap_all) · 층 파트는 까닭을 대고 rc 1
  D matdb — 층의 재질은 고아가 아니다
  E ale — 나눠 쓰는 섹션은 사본을 고친다
  F cclip — 나눠 쓰는 섹션 · 재질을 지우지 않는다
  G extract_surface — 옵션 꼴 파트의 재질을 잇는다

usage: test_part_uses.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
FAILS, N = [], [0]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-110s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-600:]))


class Form:
    """칸 꼴 — 표준 · LONG · 쉼표"""

    def __init__(self, kind):
        self.kind, self.w = kind, 20 if kind == "LONG" else 10

    def __call__(self, *a):
        return ",".join(str(x) for x in a) if self.kind == "쉼표" else "".join(str(x).rjust(self.w) for x in a)


def neighbor(kind, f):
    """둘째 파트(PID 2) — 첫 파트의 SECID 1 · MID 1 · HGID 5 를 함께 쓴다(층 꼴은 MID 만)"""
    card = f(2, 1, 1, 0, 5, 0, 0, 0)
    inertia = [f("3.5", "0.5", "0.5", "1.0", 0, 0), f("1.0", "0.0", "0.0", "1.0", "0.0", "1.0"), f("0.0", "0.0", "0.0", "0.0", "0.0", "0.0")]
    return {
        "맨 *PART": ["*PART", "second", card],
        "*PART_CONTACT": ["*PART_CONTACT", "second", card, f("0.2", "0.1")],
        "*PART_CONTACT 의 둘째": ["*PART_CONTACT", "other", f(9, 1, 7, 0, 5), f("0.2", "0.1"), "second", card, f("0.2", "0.1")],
        "*PART_INERTIA": ["*PART_INERTIA", "second", card] + inertia,
        "*PART_INERTIA_CONTACT": ["*PART_INERTIA_CONTACT", "second", card] + inertia + [f("0.2", "0.1")],
        "빈 제목": ["*PART", "", card],
        "*PART_COMPOSITE 의 층": ["*PART_COMPOSITE", "layers", f(2, 2), f(7, "0.1", "0.0", 0, 1, "0.2", "0.0", 0)],
        "*PART_STACKED_ELEMENTS 의 층": ["*PART_STACKED_ELEMENTS", "stack", f(9, 1), f(2, 1, 1, 5, 0, "0.1", 1)],
        "MID 가 &변수": ["*PARAMETER", "I M2               1", "*PART", "second", f(2, 1, "&M2", 0, 5)],
    }[kind]


def deck(second, f):
    """PID 1 · 2 육면체 하나씩"""
    long = f.w == 20
    I = lambda *v: "".join(str(x).rjust(20 if long else 8) for x in v)
    o = ["*KEYWORD LONG=Y" if long else "*KEYWORD", "*NODE"]
    nid = 0
    for p in range(2):
        for z in (0, 1):
            for x, y in ((0, 0), (1, 0), (1, 1), (0, 1)):
                nid += 1
                o.append(I(nid) + "".join(("%.6f" % c).rjust(20 if long else 16) for c in (x + 3 * p, y, z)))
    o.append("*ELEMENT_SOLID")
    for p in range(2):
        n = [8 * p + k for k in range(1, 9)]
        o += [I(p + 1, p + 1), I(*n)] if long else [I(p + 1, p + 1, *n)]
    o += ["*PART", "first", f(1, 1, 1, 0, 5, 0, 0, 0)] + second
    o += ["*SECTION_SOLID", f(1, 1), "*MAT_ELASTIC", f(1, "7.85E-9", "210000.0", "0.3"), "*MAT_ELASTIC", f(7, "1.1E-9", "3000.0", "0.4"), "*HOURGLASS", f(5, 4, "0.05")]
    return "\n".join(o + ["*END"]) + "\n"


BUNDLE = """*PARAMETER
I HGID1            1I MID1             1
I SECID1           1I PID1             1
*HOURGLASS
    &HGID1         5    0.0500
*MAT_ELASTIC_TITLE
new_mat
     &MID1   2.7E-09   70000.0      0.33
*SECTION_SOLID
   &SECID1         2
*PART
new_part
     &PID1   &SECID1     &MID1         0    &HGID1
*END
"""


def blocks(path, w=10):
    """(키워드, 칸으로 가른 줄들) — 첫 *END 까지, 인클루드는 산출 폴더에서 따라간다"""
    out, kw, rows, fw = [], "", [], w
    cut = lambda l: [c.strip() for c in (l.split(",") if "," in l else [l[i:i + fw] for i in range(0, max(len(l), 1), fw)])]

    def close():
        if kw == "*INCLUDE":
            for r in rows:
                out.extend(blocks(os.path.join(os.path.dirname(path), "".join(r)), w))
        elif kw:
            out.append((kw, rows))

    for l in open(path, encoding="utf-8", errors="replace"):
        l = l.rstrip("\r\n")
        if l[:1] == "*":
            close()
            kw, rows = l.split()[0].upper(), []
            if kw == "*KEYWORD" and "LONG=Y" in l.upper():
                w = fw = 20
            if kw == "*END":
                return out
        elif l[:1] != "$":
            rows.append(cut(l))
    close()
    return out


class Out:
    """산출의 파트(PID → SECID · MID · HGID) · 층의 MID · 정의(MID → E · SECID → ELFORM · HGID)"""

    def __init__(self, path):
        self.parts, self.plies, self.mat, self.sec, self.hg, self.twice = {}, set(), {}, {}, set(), []
        num = lambda c, i: int(c[i]) if i < len(c) and c[i].lstrip("-").isdigit() else (c[i] if i < len(c) and c[i][:1] == "&" else 0)

        def put(d, k, v, what):
            if k in d:
                self.twice.append("%s %s" % (what, k))
            d[k] = v

        for kw, rows in blocks(path):
            title = kw.endswith("_TITLE")
            if kw.startswith("*PART_COMPOSITE"):
                self.plies |= {num(r, i) for r in rows[2:] for i in (0, 4) if num(r, i)}
            elif kw == "*PART_STACKED_ELEMENTS":
                self.parts.update({num(r, 0): (num(r, 1), num(r, 2), num(r, 3)) for r in rows[2:]})
            elif kw.startswith("*PART"):
                n = 2 + ("_CONTACT" in kw) + (3 if "_INERTIA" in kw else 0)
                for i in range(0, len(rows) - 1, n):
                    c = rows[i + 1]
                    self.parts[num(c, 0)] = (num(c, 1), num(c, 2), num(c, 4))
            elif kw.startswith("*MAT_") and "_ADD_" not in kw:
                c = rows[1 if title else 0]
                put(self.mat, num(c, 0), float(c[2]) if len(c) > 2 and c[2] else 0.0, "MID")
            elif kw.startswith("*SECTION_"):
                c = rows[1 if title else 0]
                put(self.sec, num(c, 0), num(c, 1), "SECID")
            elif kw.startswith("*HOURGLASS"):
                self.hg.add(num(rows[1 if title else 0], 0))

    def dangling(self):
        d = []
        for p, (s, m, h) in sorted(self.parts.items()):
            d += [("PID %s" % p, what, i) for what, i, have in (("SECID", s, self.sec), ("MID", m, self.mat), ("HGID", h, self.hg)) if isinstance(i, int) and i and i not in have]
        return d + [("층", "MID", m) for m in sorted(self.plies) if m not in self.mat]


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    b = os.path.abspath(sys.argv[1])
    top = tempfile.mkdtemp(prefix="partuses_")
    k = [0]

    def room(**files):
        k[0] += 1
        d = os.path.join(top, "r%d" % k[0])
        os.makedirs(d)
        for n, t in files.items():
            with open(os.path.join(d, n.replace("_K", ".k").replace("_Y", ".yaml")), "w", newline="\n") as f:
                f.write(t)
        return d

    def run(d, *args):
        p = subprocess.run([b, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
        return p.returncode, p.stdout + p.stderr

    def swap(d, way, pid, base="m.k", out="o.k"):
        """matswap 의 세 길"""
        if way == "자리 인자":
            return run(d, "matswap", base, "b.k", str(pid), out)
        with open(os.path.join(d, "s.yaml"), "w") as f:
            f.write("model: %s\noutput: %s\nswaps:\n  - bundle: b.k\n    pid: %s\n" % (base, out, pid) if way == "YAML" else
                    "base_model: %s\noutput: %s\noperations:\n  - type: matswap\n    pid: %s\n    bundle: b.k\n" % (base, out, pid))
        return run(d, "matswap" if way == "YAML" else "assemble", "s.yaml")

    WAYS = ("자리 인자", "YAML", "assemble")
    std, long, comma = Form("표준"), Form("LONG"), Form("쉼표")
    try:
        print("A. matswap — 이웃 파트의 꼴")
        cases = [(kind, std) for kind in ("맨 *PART", "*PART_CONTACT", "*PART_CONTACT 의 둘째", "*PART_INERTIA", "*PART_INERTIA_CONTACT", "빈 제목", "*PART_COMPOSITE 의 층",
                                          "*PART_STACKED_ELEMENTS 의 층", "MID 가 &변수")]
        cases += [("*PART_CONTACT", long), ("*PART_CONTACT", comma), ("*PART_INERTIA", long), ("맨 *PART", comma)]
        for kind, f in cases + [("인클루드의 파트", std), ("인클루드의 파트", long)]:
            for way in WAYS:
                if kind == "인클루드의 파트":   # 머리 없는 인클루드는 주 덱의 칸 폭이다
                    d = room(m_K=deck(["*INCLUDE", "inc.k"], f), inc_K="*PART\nsecond\n" + f(2, 1, 1, 0, 5) + "\n", b_K=BUNDLE)
                else:
                    d = room(m_K=deck(neighbor(kind, f), f), b_K=BUNDLE)
                was = Out(os.path.join(d, "m.k"))
                rc, log = swap(d, way, 1)
                name = "%s · %s · %s" % (kind, f.kind, way)
                if rc != 0:
                    check(name + " — rc 0", False, log)
                    continue
                o = Out(os.path.join(d, "o.k"))
                new = o.parts.get(1, (0, 0, 0))
                same = all(o.parts.get(p) == v for p, v in was.parts.items() if p != 1) and o.plies == was.plies
                check(name + " — 이웃의 카드 · 재질 · 섹션이 그대로고 바꾼 파트만 새 재질이다",
                      not o.dangling() and not o.twice and same and o.mat.get(1) == 210000.0 and o.mat.get(new[1]) == 70000.0 and o.sec.get(new[0]) == 2 and
                      (o.sec.get(1) == 1 or kind.startswith("*PART_COMPOSITE")), (o.dangling(), o.twice, o.parts, o.mat, o.sec, log))

        print("B. extract_surface → matswap — 한 번에 = 두 걸음")
        X = "  - type: extract_surface\n    target_pid: 1\n    output_pid: 101\n    thickness: 0.1\n    face: all\n"
        for key, want in (("pid: 1", 210000.0), ("mid: 1", 70000.0)):
            Y = "  - type: matswap\n    %s\n    bundle: b.k\n" % key
            d = room(m_K=deck(["*PART", "second", std(2, 1, 7, 0, 5)], std), b_K=BUNDLE, one_Y="base_model: m.k\noutput: one.k\noperations:\n" + X + Y,
                     s1_Y="base_model: m.k\noutput: s1.k\noperations:\n" + X, s2_Y="base_model: s1.k\noutput: two.k\noperations:\n" + Y)
            got = [run(d, "assemble", y) for y in ("one.yaml", "s1.yaml", "s2.yaml")]
            if any(rc for rc, _ in got):
                check("%s — rc 0" % key, False, got)
                continue
            one, two = Out(os.path.join(d, "one.k")), Out(os.path.join(d, "two.k"))
            view = lambda o: {p: (o.sec.get(s), o.mat.get(m), h) for p, (s, m, h) in o.parts.items()}
            check("%s — 파트마다 재질 · 섹션 · 모래시계가 같고, 뽑은 셸의 E 는 %g 이다" % (key, want),
                  view(one) == view(two) and one.parts == two.parts and not one.dangling() and not one.twice and one.mat.get(one.parts[101][1]) == want,
                  (one.parts, two.parts, one.mat, two.mat, one.dangling()))

        print("C. 옵션 꼴 파트도 바꾼다 · 층 파트는 rc 1")
        for way in WAYS:
            for f in (std, long):
                d = room(m_K=deck(neighbor("*PART_CONTACT", f), f), b_K=BUNDLE)
                rc, log = swap(d, way, 2)
                o = Out(os.path.join(d, "o.k")) if rc == 0 else None
                check("*PART_CONTACT 를 고른다 · %s · %s — 그 파트만 새 재질" % (f.kind, way),
                      o and not o.dangling() and o.mat.get(o.parts[2][1]) == 70000.0 and o.mat.get(o.parts[1][1]) == 210000.0, log)
            d = room(m_K=deck(neighbor("*PART_COMPOSITE 의 층", std), std), b_K=BUNDLE)
            rc, log = swap(d, way, 2)
            check("*PART_COMPOSITE 를 고른다 · %s — rc 1 · 층마다 재질을 적는다는 까닭 · 산출 없음" % way,
                  rc == 1 and "층마다 재질" in log and not os.path.exists(os.path.join(d, "o.k")), (rc, log))
        d = room(m_K=deck(neighbor("*PART_CONTACT", std), std), b_K=BUNDLE, s_Y="model: m.k\noutput: o.k\nswaps:\n  - bundle: b.k\n    swap_all: true\n")
        rc, log = run(d, "matswap", "s.yaml")
        o = Out(os.path.join(d, "o.k")) if rc == 0 else None
        check("swap_all — *PART_CONTACT 파트까지 둘 다 바꾼다", o and not o.dangling() and {o.mat.get(m) for _, m, _ in o.parts.values()} == {70000.0}, log)

        print("D. matdb — 층의 재질은 고아가 아니다")
        shutil.copytree(os.path.join(REPO, "materials"), os.path.join(top, "materials"))
        for kind, f in (("*PART_COMPOSITE 의 층", std), ("*PART_COMPOSITE 의 층", long), ("*PART_STACKED_ELEMENTS 의 층", std)):
            d = room(m_K=deck(neighbor(kind, f), f), s_Y="model: m.k\noutput: o.k\ndatabase: ../materials/material_db.json\nmaterials:\n  - match_part: first\n    match: SUS304\n")
            rc, log = run(d, "matdb", "s.yaml")
            o = Out(os.path.join(d, "o.k")) if rc == 0 else None
            check("%s · %s — 층이 쓰는 재질이 남고 고른 파트만 새 재질이다" % (kind, f.kind),
                  o and not o.dangling() and o.mat.get(1) == 210000.0 and o.parts[1][1] != 1, (log, o and (o.parts, o.mat, o.dangling())))

        print("E. ale — 나눠 쓰는 섹션은 사본을 고친다")
        for kind in ("맨 *PART", "*PART_CONTACT", "짧은 카드", "인클루드의 파트"):
            second = {"짧은 카드": ["*PART", "second", std(2, 1, 1)], "인클루드의 파트": ["*INCLUDE", "inc.k"]}.get(kind) or neighbor(kind, std)
            d = room(m_K=deck(second, std), inc_K="*PART\nsecond\n" + std(2, 1, 1, 0, 5) + "\n", s_Y="model: m.k\noutput: o.k\nale_parts:\n  - pid: 1\n    material: air\n")
            rc, log = run(d, "ale", "s.yaml")
            o = Out(os.path.join(d, "o.k")) if rc == 0 else None
            check("%s — 이웃의 섹션은 ELFORM 1 그대로, 바꾼 파트만 ALE" % kind, o and not o.dangling() and o.sec.get(o.parts[2][0]) == 1 and o.sec.get(o.parts[1][0]) == 11,
                  (log, o and (o.parts, o.sec)))

        print("F. cclip — 나눠 쓰는 섹션 · 재질을 지우지 않는다")
        gen = ("output: board.k\nlx: 3.0\nly: 1.5\nlz: 0.5\nnx: 6\nny: 3\nnz: 1\nrho: 8.36e-9\nE: 131000.0\nnu: 0.3\nmid: 2\nsecid: 2\npid: 2\npart_title: CLIP\n")
        clip = ("model: m.k\noutput: o\nmode: analytic\nattach: none\nstress_output: embed\nfree_output: false\ncalibration:\n  point: {deflection: 0.15, force: 1.2}\n"
                "  tolerance: 0.05\nclips:\n  - pid: 2\n    overtravel: 0.15\n")
        d0 = room(g_Y=gen)
        rc0, log0 = run(d0, "generate", "box", "g.yaml")
        board = open(os.path.join(d0, "board.k")).read() if rc0 == 0 else ""
        for kind, cards in (("*PART_CONTACT", ["*PART_CONTACT", "n7", std(7, 2, 2), std("0.2", "0.1")]),
                            ("*PART_CONTACT 뒤의 파트", ["*PART_CONTACT", "n8", std(8, 2, 2), std("0.2", "0.1"), "n7", std(7, 2, 2), std("0.2", "0.1")]),
                            ("빈 제목", ["*PART", "", std(7, 2, 2)]), ("인클루드의 파트", ["*INCLUDE", "inc.k"])):
            d = room(m_K=board.replace("*END", "\n".join(cards) + "\n*END"), inc_K="*PART\nn7\n" + std(7, 2, 2) + "\n", s_Y=clip)
            rc, log = run(d, "cclip", "s.yaml")
            out = os.path.join(d, "o.k")
            o = Out(out) if rc == 0 and os.path.exists(out) else None
            check("%s — 이웃 파트의 SECID 2 · MID 2 가 남는다" % kind, o and not o.dangling() and o.parts.get(7, ())[:2] == (2, 2) and o.mat.get(2) == 131000.0,
                  (rc, log0 if rc0 else log, o and (o.parts, o.mat, o.sec, o.dangling())))

        print("G. extract_surface — 옵션 꼴 파트의 재질을 잇는다")
        for kind in ("*PART_CONTACT", "*PART_INERTIA"):
            d = room(m_K=deck(neighbor(kind, std), std), s_Y="base_model: m.k\noutput: o.k\noperations:\n" + X.replace("target_pid: 1", "target_pid: 2"))
            rc, log = run(d, "assemble", "s.yaml")
            o = Out(os.path.join(d, "o.k")) if rc == 0 else None
            check("%s 에서 뽑은 셸의 MID 는 그 파트의 것이다" % kind, o and o.parts.get(101, (0, 0))[1] == 1 and not o.dangling(), (log, o and o.parts))
    finally:
        shutil.rmtree(top, ignore_errors=True)
    print("\n%d 항 — %s" % (N[0], "ALL PASS" if not FAILS else "%d FAIL" % len(FAILS)))
    for f in FAILS:
        print("FAIL: " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
