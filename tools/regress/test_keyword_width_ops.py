#!/usr/bin/env python3
# hfdamp selective · ale · matswap 이 키워드마다의 칸 폭(LONG · `+` · `-` · 콤마)과 쌓인 *PART · 빈 제목을 제대로 읽는지 재는 회귀 시험
"""키워드마다의 칸 폭 (2026-12-22 · 적대적 검토 C).

무엇이 문제였나. 모두 rc 0 이었다.

  hfdamp selective — 재질 Card 1 을 늘 10 칸으로 잘라 LONG · `+` · 콤마 재질의 밀도 · 탄성계수를 못 읽었고(재질 폭), `*NODE+` 는 모르는 키워드로,
    LONG 덱의 `*PART-` 는 이름째 못 알아봤다. 고른 파트가 0 이 되면 **전체 파트**에 감쇠를 걸었다. `*SET_PART_LIST_TITLE` 의 제목이 비면 SID 줄을
    제목으로 버려 그 번호를 다시 냈다.
  ale — *PART · *SECTION 을 덱 폭 하나로 읽어 LONG 덱의 `*PART-` 카드에 엉뚱한 칸을 썼다. 한 *PART 블록에 쌓인 둘째 파트를 못 봐, 그 파트가 같이
    쓰는 섹션의 ELFORM 을 ALE 로 바꿨다(고체 파트가 ALE 요소가 된다).
  matswap — `*DEFINE_CURVE+` · 빈 제목 `*DEFINE_CURVE_TITLE` 의 LCID 를 못 봐 번들 곡선이 그 번호를 다시 냈다. `*PART+` · 콤마 *PART 가 옛 재질 · 섹션을 같이
    쓰는 줄 모르고 그 정의를 지웠다.

무엇을 보나. 칸 꼴 여섯(표준 · LONG 덱 · `+` · 콤마 · LONG 덱의 `-` · 꼬리글) × op. 꼴이 달라도 표준 덱과 같은 답이어야 한다.
  A. hfdamp selective — 고른 파트 목록 · 새 SID
  B. ale — 고친 *PART 칸 · 섹션 사본 · 남의 섹션은 그대로(쌓인 *PART 블록도)
  C. matswap(assemble · 단독 YAML · 위치 인자) — 새 LCID 가 겹치지 않는다 · 같이 쓰는 재질 · 섹션은 남는다 · 대상 파트의 칸
  D. matdb — 같은 읽개를 쓰는 자리: `*PART+` 의 열팽창 · TMID

usage: test_keyword_width_ops.py <KooRemapper 바이너리>
"""
import os
import subprocess
import sys
import tempfile
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
FAILS = []
BIN = ""
FORMS = ("std", "long", "plus", "comma", "minus", "tail")
NAME = {"std": "표준", "long": "LONG 덱", "plus": "`+`", "comma": "콤마", "minus": "LONG 덱의 `-`", "tail": "꼬리글"}


def check(name, cond, detail=""):
    print("  %-96s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-700:]))
    return cond


# ── 덱 ───────────────────────────────────────────────────────────────────────
class Form:
    """칸 꼴 하나 — 키워드 줄과 카드 줄을 그 꼴로 쓴다"""

    def __init__(self, form):
        self.form = form
        self.deck_long = form in ("long", "minus")
        self.w = 20 if form in ("long", "plus") else 10

    def kw(self, name):
        return name + {"plus": "+", "minus": "-", "tail": "  여기 설명"}.get(self.form, "")

    def row(self, *v):
        return ",".join(map(str, v)) if self.form == "comma" else "".join(str(x).rjust(self.w) for x in v)

    def node(self, n, p):
        if self.form == "comma":
            return "%d,%g,%g,%g" % ((n,) + p)
        iw, rw = (20, 20) if self.w == 20 else (8, 16)
        return str(n).rjust(iw) + "".join(("%.6f" % x).rjust(rw) for x in p)

    def solid(self, *v):
        return ",".join(map(str, v)) if self.form == "comma" else "".join(str(x).rjust(20 if self.w == 20 else 8) for x in v)


def deck(form, stacked=False, blank_titles=False, mids=(1, 1, 2), secs=(1, 2, 2), hgs=(0, 0, 0)):
    """육면체 셋(파트 1 · 2 · 3) — 재질 1 강철 · 재질 2 는 음속이 느리다. stacked 는 파트 셋이 한 *PART 블록에 쌓인 꼴"""
    F = Form(form)
    L = ["*KEYWORD LONG=Y" if F.deck_long else "*KEYWORD", F.kw("*NODE")]
    n = 0
    for b in range(3):
        for z in (0., 1.):
            for y in (0., 1.):
                for x in (0., 1.):
                    n += 1
                    L.append(F.node(n, (x + 3 * b, y, z)))
    L.append(F.kw("*ELEMENT_SOLID"))
    for b in range(3):
        o = 8 * b
        L.append(F.solid(b + 1, b + 1, o + 1, o + 2, o + 4, o + 3, o + 5, o + 6, o + 8, o + 7))
    for b in range(3):
        if b == 0 or not stacked:
            L.append(F.kw("*PART"))
        L += ["" if blank_titles else "part%d" % (b + 1), F.row(b + 1, secs[b], mids[b], 0, hgs[b])]
    L += [F.kw("*SECTION_SOLID"), F.row(1, 1), F.kw("*SECTION_SOLID"), F.row(2, 1)]
    L += [F.kw("*MAT_ELASTIC"), F.row(1, "7.85E-9", "210000.", "0.3"), F.kw("*MAT_ELASTIC"), F.row(2, "7.85E-9", "2.1", "0.3")]
    L += [F.kw("*SET_PART_LIST_TITLE"), "" if blank_titles else "old set", F.row(5), F.row(1, 2)]
    L += [F.kw("*DEFINE_CURVE_TITLE"), "" if blank_titles else "old curve", F.row(1, 0, "1.0", "1.0")]
    L += ["0.0,0.0", "1.0,1.0"] if form == "comma" else ["0.0".rjust(20) + "0.0".rjust(20), "1.0".rjust(20) + "1.0".rjust(20)]
    return "\n".join(L + ["*END"]) + "\n"


def read(path):
    """[(키워드, [칸 목록 · 제목 줄은 글])] — 폭은 키워드마다"""
    out, long_deck, w = [], False, 10
    for ln in open(path, encoding="utf-8", errors="replace").read().split("\n"):
        if ln.startswith("$"):
            continue
        if ln.startswith("*"):
            tok = ln.split()[0].upper()
            if tok == "*KEYWORD":
                long_deck = "LONG=Y" in ln.upper()
                continue
            whole = ln.rstrip()
            w = 20 if whole.endswith("+") else 10 if whole.endswith("-") else 20 if long_deck else 10
            out.append((tok.rstrip("+-%"), []))
            continue
        if not out:
            continue
        out[-1][1].append([c.strip() for c in ln.split(",")] if "," in ln else [ln[i:i + w].strip() for i in range(0, len(ln), w)])
    return out


def ival(row, i):
    try:
        return int(float(row[i])) if i < len(row) and row[i] else 0
    except ValueError:
        return None


def parts(B):
    out = {}
    for k, rows in B:
        if k not in ("*PART", "*PART_TITLE"):
            continue
        for q in range(1, len(rows), 2):
            out[ival(rows[q], 0)] = [ival(rows[q], i) for i in range(8)]
    return out


def ids(B, prefix, col=0):
    """그 키워드 블록들의 첫 카드 col 째 칸 — 나온 차례"""
    return [ival(rows[1 if k.endswith("_TITLE") else 0], col) for k, rows in B if k.startswith(prefix)]


def run(d, args, files, out="o.k"):
    for f in os.listdir(d):
        os.remove(os.path.join(d, f))
    for n, t in files.items():
        with open(os.path.join(d, n), "w", encoding="utf-8") as f:
            f.write(t)
    p = subprocess.run([BIN] + args, cwd=d, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    o = os.path.join(d, out)
    return p.returncode, (read(o) if os.path.exists(o) else []), p.stdout + p.stderr


# ── A ────────────────────────────────────────────────────────────────────────
def part_a(d):
    print("[A] hfdamp selective — 고른 파트와 새 SID")
    y = "model: m.k\noutput: o.k\ndt_target: 1.0e-6\ncdamp: 0.99\nfhigh_ratio: 100.0\nmode: selective\n"
    for form in FORMS:
        for blank in (False, True):
            rc, B, log = run(d, ["hfdamp", "a.yaml"], {"m.k": deck(form, blank_titles=blank), "a.yaml": y})
            sets = [[ival(r, 0) for r in rows[1:2]] + sorted(v for r in rows[2:] for v in (ival(r, i) for i in range(len(r))) if v) for k, rows in B if k == "*SET_PART_LIST_TITLE"]
            damp = [ival(rows[0], 3) for k, rows in B if k == "*DAMPING_FREQUENCY_RANGE_DEFORM"]
            check("A %s%s — 빠른 파트 1 · 2 만 고르고 새 SID 는 6" % (NAME[form], " · 빈 제목" if blank else ""),
                  rc == 0 and sets == [[5, 1, 2], [6, 1, 2]] and damp == [6], (rc, sets, damp, log[-300:]))


# ── B ────────────────────────────────────────────────────────────────────────
def part_b(d):
    print("[B] ale — *PART 칸 · 섹션 사본 · 남의 섹션")
    y = "model: m.k\noutput: o.k\nale_parts:\n  - pid: %d\n    material: air\n"
    for form in FORMS:
        for stacked in (False, True):
            tag = NAME[form] + (" · 쌓인 *PART" if stacked else "")
            rc, B, log = run(d, ["ale", "a.yaml"], {"m.k": deck(form, stacked), "a.yaml": y % 3})
            P, sec, elf = parts(B), ids(B, "*SECTION_SOLID"), ids(B, "*SECTION_SOLID", 1)
            hg, eos = ids(B, "*HOURGLASS"), ids(B, "*EOS_")
            check("B %s — 파트 3 은 새 섹션(ELFORM 11) · 재질 · EOS · 모래시계를 가리킨다" % tag,
                  rc == 0 and P.get(3, [])[:5] == [3, 3, 3, 1, 1] and dict(zip(sec, elf)).get(3) == 11 and hg == [1] and eos == [1], (rc, P, sec, elf, hg, eos, log[-300:]))
            check("B %s — 섹션 2 를 같이 쓰는 파트 2 와 그 섹션은 그대로" % tag,
                  P.get(2, [])[:5] == [2, 2, 1, 0, 0] and dict(zip(sec, elf)).get(2) == 1 and P.get(1, [])[:5] == [1, 1, 1, 0, 0], (P, sec, elf))
    rc, B, log = run(d, ["ale", "a.yaml"], {"m.k": deck("std"), "a.yaml": y % 1})
    check("B 혼자 쓰는 섹션은 제자리에서 ELFORM 11", rc == 0 and dict(zip(ids(B, "*SECTION_SOLID"), ids(B, "*SECTION_SOLID", 1))) == {1: 11, 2: 1}, (rc, log[-300:]))


# ── C ────────────────────────────────────────────────────────────────────────
def part_c(d):
    print("[C] matswap — 새 LCID · 같이 쓰는 재질 · 섹션 · 대상 파트")
    rubber = open(os.path.join(ROOT, "examples", "matswap", "rubber.k"), encoding="utf-8").read()
    ways = {
        "assemble": (["assemble", "a.yaml"], "base_model: m.k\noutput: o\noperations:\n  - type: matswap\n    bundle: rubber.k\n    pid: %d\n"),
        "단독 YAML": (["matswap", "a.yaml"], "model: m.k\noutput: o.k\nswaps:\n  - bundle: rubber.k\n    pid: %d\n"),
        "위치 인자": (None, ""),
    }
    for way, (args, y) in ways.items():
        for form in FORMS:
            for blank, stacked in ((False, False), (True, True)):
                tag = "%s · %s%s" % (way, NAME[form], " · 빈 제목 · 쌓인 *PART" if blank else "")
                files = {"m.k": deck(form, stacked, blank), "rubber.k": rubber}
                if y:
                    files["a.yaml"] = y % 2
                rc, B, log = run(d, args or ["matswap", "m.k", "rubber.k", "2", "o.k"], files)
                P, cur, sec, mat = parts(B), ids(B, "*DEFINE_CURVE"), ids(B, "*SECTION_"), ids(B, "*MAT_")
                check("C %s — LCID 1 · 2 · 재질 1 · 2 · 섹션 1 · 2 가 남고 새 번호는 3" % tag,
                      rc == 0 and cur == [1, 2] and sorted(mat) == [1, 2, 3] and sorted(sec) == [1, 2, 3], (rc, cur, mat, sec, log[-300:]))
                check("C %s — 파트 2 만 새 섹션 3 · 재질 3 · 모래시계 1" % tag,
                      P.get(2, [])[:5] == [2, 3, 3, 0, 1] and P.get(1, [])[:5] == [1, 1, 1, 0, 0] and P.get(3, [])[:5] == [3, 2, 2, 0, 0], P)
    # 윈도우 줄바꿈 — 짧은 *PART 카드에 칸을 덧쓸 때 CR 이 줄 가운데 남지 않는다
    with open(os.path.join(d, "m.k"), "wb") as f:
        f.write(deck("std").replace("         0         0\n*PART", "\n*PART").replace("\n", "\r\n").encode())
    p = subprocess.run([BIN, "matswap", "m.k", "rubber.k", "2", "o.k"], cwd=d, stdin=subprocess.DEVNULL, capture_output=True, timeout=300)
    raw = open(os.path.join(d, "o.k"), "rb").read()
    check("C 위치 인자 · 윈도우 줄바꿈 · 짧은 *PART 카드 — CR 이 줄 가운데 없다", p.returncode == 0 and not [l for l in raw.split(b"\n") if b"\r" in l[:-1]],
          [l for l in raw.split(b"\n") if b"\r" in l[:-1]][:3])


# ── D ────────────────────────────────────────────────────────────────────────
def part_d(d):
    print("[D] matdb — 같은 읽개를 쓰는 자리")
    # 재료 DB 는 저장소의 것을 적는다 — 빼면 바이너리 옆 materials/ 에 기대어, 그 폴더가 없는 빌드 트리에서 거짓으로 빨갛다
    db = os.path.join(HERE, "..", "..", "materials", "material_db.json")
    # mid 만 적는다 — DB 1 번은 열 카드가 있다(match 를 함께 적으면 그 이름의 DB 재질이 들어가고 SUS304 에는 열 카드가 없다)
    y = "model: m.k\noutput: o.k\ndatabase: \"%s\"\nmat_type: MAT_ELASTIC\nthermal: true\nmaterials:\n  - mid: 1\n" % os.path.abspath(db)
    base = None
    for form in FORMS:
        rc, B, log = run(d, ["matdb", "a.yaml"], {"m.k": deck(form), "a.yaml": y})
        P = {p: (v[2], v[7]) for p, v in parts(B).items()}
        got = (rc, P, sorted(ids(B, "*MAT_ADD_THERMAL_EXPANSION")), sorted(ids(B, "*MAT_THERMAL")))
        base = base or got
        check("D %s — 표준 덱과 같은 답(파트마다 MID · TMID · 열팽창 PID · 열 재질)" % NAME[form], rc == 0 and got == base, (got, base, log[-300:]))


def main():
    global BIN
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    BIN = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="koorm_kwwidth_")
    try:
        part_a(d)
        part_b(d)
        part_c(d)
        part_d(d)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\nFAIL %d" % len(FAILS) if FAILS else "\nall passed")
    for f in FAILS:
        print("  - " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
