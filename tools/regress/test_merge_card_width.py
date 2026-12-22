#!/usr/bin/env python3
# merge 가 *PART · *MAT · *NODE 와 죽은 PID 를 가리키는 카드를 그 블록의 꼴(콤마 · 키워드 끝 `+` `-` `%` · LONG 20 칸)대로 읽고 쓰는지 보는 회귀 시험
"""merge 의 카드 꼴 (2026-12-22).

왜 이 시험이 있나.

  1) PID 이관(`migrateDeadReferences` — 단독 merge · assemble merge · restack 이 같이 쓴다)이 칸 폭을 덱 폭으로만 봤다. `*KEYWORD LONG=Y` 덱의
     `*DAMPING_PART_MASS -`(그 블록만 10 칸 — Vol_I 2-29)에 새 PID 를 20 칸으로 덮어 LCID 가 사라졌고, 표준 덱의 `+` 블록(20 칸)은 옮길 PID 를
     아예 못 봐 죽은 번호가 보고 없이 남았다. 콤마 카드는 첫 10 자를 PID 칸으로 덮어 뒤 칸이 없어졌다. 셋 다 rc 0 이었다.
  2) 단독 merge 는 콤마로 적은 *MAT · *PART 를 못 읽었다. 재질 없이 E 0 인 카드에 새 PID 1(쓰고 있는 번호)을 붙여 rc 0 이었다.
     한 *PART 블록에 파트를 여럿 쌓은 덱은 첫 파트만 읽어, 나머지 재질을 말없이 빼고 균질화했다. 빈 제목 줄은 다음 줄(Card 1)을 제목으로 셌다.
     `*SET_PART_LIST` 의 `&이름` 구성원은 목록을 다시 쓸 때 말없이 빠졌다.
  3) assemble merge 는 재질을 못 찾으면 WARNING 한 줄만 내고 그 op 을 건너뛴 채 rc 0 이었다(단독은 rc 1).

무엇을 보나.
  A. 같은 덱을 일곱 꼴로 써서 합치면 — 새 재질 · 새 *PART · 옮긴 참조가 값으로 풀어 표준과 같다(단독 · assemble — 뒤엣것은 LONG 덱을 rc 1 로 거절한다)
  B. 표준 덱의 값 자체(E 는 체적분율 · 참조는 새 PID · 옆 칸은 그대로)
  C. 쌓은 *PART · 빈 제목 줄 · `&이름` 구성원 · *PART 가 없는 덱 · 재질이 없는 덱(뒤 둘은 rc 1 과 까닭)
  D. *NODE 줄의 꼴 — 좌표를 10 · 20 칸으로 적은 덱(리포의 예제 · 자체 산출에 있다) · 음수 좌표가 붙은 줄 · 콤마 줄이 표준 덱과 같은 요소를 낸다

usage: test_merge_card_width.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS = []
BIN = ""
FORMS = ("std", "comma", "plus", "minus", "pct", "long", "i10")
SFX = {"plus": "+", "minus": "-", "pct": "%"}
YAML = {
    "merge": "model: m.k\noutput: o.k\ndirection: z\nmethod: vrh\npid_refs: %s\nmerge:\n  - pids: [1, 2]\n    name: \"HS\"\n",
    "assemble": "base_model: m.k\noutput: o\noperations:\n  - type: merge\n    pids: [1, 2]\n    name: HS\n    direction: 2\n    pid_refs: %s\n",
}


def check(name, cond, detail=""):
    print("  %-96s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-700:]))
    return cond


def deck(form, stacked=False, title="part%d", nopart=0, nomat=0, sep=""):
    lng = form in ("long", "minus", "pct")     # `-` · `%` 는 LONG 덱 안의 10 칸 블록, `+` 는 표준 덱 안의 20 칸 블록
    s = sep + SFX[form] if form in SFX else ""
    w = 20 if form in ("plus", "long") else 10

    def c(*v):
        return ",".join(str(x) for x in v) if form == "comma" else "".join(str(x).rjust(w) for x in v)

    iw = 20 if lng else 10 if form == "i10" else 8
    out = ["*KEYWORD LONG=Y" if lng else "*KEYWORD I10=Y" if form == "i10" else "*KEYWORD", "*NODE"]
    nid = 0
    for k in range(4):
        for y, x in ((0, 0), (0, 1), (1, 1), (1, 0)):
            nid += 1
            out.append(str(nid).rjust(iw) + "".join(("%.4f" % q).rjust(20 if lng else 16) for q in (x, y, k)))
    out.append("*ELEMENT_SOLID")
    for e in range(3):
        ids = [e + 1, e + 1] + [4 * e + i for i in range(1, 9)]
        out += ["".join(str(x).rjust(iw) for x in ids[a:b]) for a, b in (((0, 2), (2, 10)) if lng else ((0, 10),))]
    for p in range(1, 4):
        if p == nopart:
            continue
        if p == 1 or not stacked:
            out.append("*PART" + s)
        out += [title % p if "%" in title else title, c(p, 1, min(p, 2))]
    out += ["*SECTION_SOLID" + s, c(1, 1)]
    for m, ro, e in ((1, "7.85E-9", "210000."), (2, "2.70E-9", "70000.")):
        if m != nomat:
            out += ["*MAT_ELASTIC" + s, c(m, ro, e, "0.3")]
    out += ["*DAMPING_PART_MASS" + s, c(2, 71, "1.5", 0), "*DAMPING_PART_STIFFNESS" + s, c(2, "0.1"),
            "*BOUNDARY_PRESCRIBED_MOTION_RIGID" + s, c(2, 3, 2, 71, "1.0", 0), "*SET_PART_LIST" + s, c(77), c(2, 3),
            "*SET_PART_COLUMN" + s, c(78), c(2, "0.5", "0.25"), c(3, "0.75", "0.125"),
            "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE" + s, c(2, 3, 3, 3), c("0.3", "0.2"), c("1.0", "1.0"),
            "*DEFINE_CURVE", ("%20d" if lng else "%10d") % 71, "%20s%20s" % ("0.0", "1.0"), "%20s%20s" % ("1.0", "1.0"), "*END"]
    return "\n".join(out) + "\n"


def cards(path):
    """{키워드: [칸 …]} — 블록마다 제 폭으로 잘라 숫자로. *PART · *MAT · 옮길 참조만. 뒤쪽 0 · 빈 칸은 뗀다"""
    out, kw, w, lng, skip = {}, "", 10, False, 0
    for ln in open(path, encoding="utf-8", errors="replace"):
        ln = ln.rstrip("\n")
        if ln.startswith("*"):
            if ln.startswith("*KEYWORD"):
                lng = "LONG=Y" in ln
            m = re.match(r"(\*[A-Z0-9_]+)\s*([-+%]?)", ln)
            kw = m.group(1)
            w = 20 if m.group(2) == "+" or (lng and not m.group(2)) else 10
            out.setdefault(kw, []).append([])
            skip = 1 if kw == "*PART" else 0
            continue
        if ln.startswith("$") or not re.match(r"\*(PART|MAT_|DAMPING|BOUNDARY|SET_PART|CONTACT)", kw):
            continue
        if skip:
            skip = 0
            continue
        row = []
        for x in (ln.split(",") if "," in ln else [ln[i:i + w] for i in range(0, len(ln), w)]):
            x = x.strip()
            try:
                row.append(float(x or 0))
            except ValueError:
                row.append("?" + x)
        while row and row[-1] == 0:
            row.pop()
        out[kw][-1].append(tuple(row))
        if kw == "*PART":
            skip = 1
    # 쌓은 블록 · 나눈 블록은 같은 뜻이다
    return {k: tuple(r for b in v for r in b) for k, v in out.items() if re.match(r"\*(PART|MAT_|DAMPING|BOUNDARY|SET_PART|CONTACT)", k)}


def run(d, op, text, refs="strict"):
    for f in os.listdir(d):
        os.remove(os.path.join(d, f))
    with open(os.path.join(d, "m.k"), "w", encoding="utf-8") as f:
        f.write(text)
    with open(os.path.join(d, "c.yaml"), "w", encoding="utf-8") as f:
        f.write(YAML[op] % refs)
    p = subprocess.run([BIN, op, "c.yaml"], cwd=d, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    o = os.path.join(d, "o.k")
    return p.returncode, (cards(o) if os.path.exists(o) else {}), p.stdout + p.stderr


def main():
    global BIN
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    BIN = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="mergew_")
    try:
        for op in ("merge", "assemble"):
            print("== A · B. %s" % op)
            rc, std, log = run(d, op, deck("std"))
            new = std.get("*PART", ((0, 0, 0),))[-1]
            pid = new[0] if new else 0
            check("표준 덱 rc 0 · 새 파트 번호가 쓰던 번호(1 ~ 3)가 아니다", rc == 0 and pid > 3, (new, log))
            # VRH — E 210000 · 70000 이 반씩. 층 방향 Reuss 105000 과 면내 Voigt 140000 사이
            mats = [r for k, v in std.items() if k.startswith("*MAT_") for r in v if r and r[0] == new[2]] if len(new) > 2 else []
            es = [x for r in mats for x in r[2:] if isinstance(x, float) and x > 1000]
            check("새 재질의 E 가 두 재질 사이(70000 ~ 210000)", es and all(70000 < x < 210000 for x in es), mats)
            want = {"*DAMPING_PART_MASS": ((pid, 71, 1.5),), "*DAMPING_PART_STIFFNESS": ((pid, 0.1),),
                    "*BOUNDARY_PRESCRIBED_MOTION_RIGID": ((pid, 3, 2, 71, 1),), "*SET_PART_COLUMN": ((78,), (pid, 0.5, 0.25), (3, 0.75, 0.125)),
                    "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE": ((pid, 3, 3, 3), (0.3, 0.2), (1, 1))}
            bad = [(k, v, std.get(k)) for k, v in want.items() if std.get(k) != v]
            check("참조 다섯이 새 PID · 옆 칸은 그대로", not bad, bad)
            check("*SET_PART_LIST 구성원 — 새 PID · 3", sorted(x for r in std.get("*SET_PART_LIST", ((), ()))[1:] for x in r) == sorted((pid, 3)), std.get("*SET_PART_LIST"))
            for form in FORMS[1:]:
                for sep in ("", " ") if form in SFX else ("",):
                    rc, b, log = run(d, op, deck(form, sep=sep))
                    if op == "assemble" and form in ("long", "minus", "pct"):
                        check("%s%s — LONG 덱은 손대지 않고 rc 1(assemble 이 요소를 더하지 못한다)" % (form, "(띄어 씀)" if sep else ""), rc == 1 and not b and "long" in log, (rc, b, log))
                        continue
                    diff = [(k, std.get(k), b.get(k)) for k in sorted(set(std) | set(b)) if std.get(k) != b.get(k)]
                    check("%s%s — 카드가 값으로 표준과 같다" % (form, "(띄어 씀)" if sep else ""), rc == 0 and b and not diff, diff or log)

            print("== C. %s — 쌓은 *PART · 빈 제목 · 없는 카드" % op)
            for form in ("std", "comma", "plus") + (("long",) if op == "merge" else ()):
                for label, kw in (("쌓은 *PART", {"stacked": True}), ("빈 제목 줄", {"title": ""}), ("쌓은 *PART · 빈 제목 줄", {"stacked": True, "title": ""})):
                    rc, b, log = run(d, op, deck(form, **kw))
                    diff = [(k, std.get(k), b.get(k)) for k in sorted(set(std) | set(b)) if std.get(k) != b.get(k)]
                    check("%s %s — 표준과 같다" % (form, label), rc == 0 and b and not diff, diff or log)
            text = deck("std").replace("%10d%10d\n*SET_PART_COLUMN" % (2, 3), "%10d%10s\n*SET_PART_COLUMN" % (2, "&P3")).replace("*SET_PART_LIST", "*PARAMETER\nI      P3         3\n*SET_PART_LIST")
            rc, b, log = run(d, op, text, refs="warn")
            check("번호가 아닌 구성원(&P3)이 있는 *SET_PART_LIST 는 다시 쓰지 않고 남겼다고 말한다", rc == 0 and b.get("*SET_PART_LIST") == ((77,), (2, "?&P3")) and "&P3" in log, (b.get("*SET_PART_LIST"), log))
            # 합친 요소는 절점 좌표로 짓는다 — 같은 상자를 다른 꼴의 *NODE 로 적어도 같은 요소여야 한다
            print("== D. %s — *NODE 줄의 꼴" % op)
            shapes = {"표준 16 칸": "%8d%16.4f%16.4f%16.4f", "좌표 20 칸(칸을 넘긴 덱)": "%8d%20.6f%20.6f%20.6f", "좌표 10 칸(예제 덱)": "%8d%10.6f%10.6f%10.6f",
                      "붙은 음수 좌표": "%8d%16.9E%16.9E%16.9E", "콤마": "%d,%g,%g,%g"}
            got = {}
            for label, f in shapes.items():
                off = -5.0 if "음수" in label else 0.0
                body = "\n".join(f % (int(ln[:8]), *(float(ln[8 + 16 * k:24 + 16 * k]) + off for k in range(3)))
                                 for ln in deck("std").split("*ELEMENT_SOLID")[0].split("*NODE\n")[1].splitlines())
                if label == "콤마" and op == "merge":      # 빈 칸은 0 이다(assemble 의 덱 리더는 콤마 줄의 빈 좌표 칸을 아직 못 읽는다)
                    body = re.sub(r",0(?=,|$)", ",", body, flags=re.M)
                run(d, op, deck("std").split("*NODE\n")[0] + "*NODE\n" + body + "\n*ELEMENT_SOLID" + deck("std").split("*ELEMENT_SOLID", 1)[1])
                try:
                    with open(os.path.join(d, "o.k"), encoding="utf-8") as h:
                        got[label] = sorted(tuple(ln.split()[1:]) for b in h.read().split("*ELEMENT_SOLID")[1:] for ln in b.split("\n*")[0].splitlines()[1:] if ln[:1] not in ("$", ""))
                except OSError:
                    got[label] = None
            for label in list(shapes)[1:]:
                check("%s — 합친 요소가 표준 덱과 같다" % label, got[label] and got[label] == got["표준 16 칸"], (got[label], got["표준 16 칸"]))
            for label, kw, word in (("*PART 2 가 없다", {"nopart": 2}, "PID 2"), ("*MAT 2 가 없다", {"nomat": 2}, "MID 2")):
                rc, _, log = run(d, op, deck("std", **kw), refs="warn")
                check("%s — rc 1 과 까닭(%s)" % (label, word), rc == 1 and word in log, (rc, log))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%s" % ("FAILED %d" % len(FAILS) if FAILS else "ALL PASS"))
    for f in FAILS:
        print("  - " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
