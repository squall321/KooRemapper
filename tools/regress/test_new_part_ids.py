#!/usr/bin/env python3
# restack · offset 의 새 파트 번호가 *PART 카드가 없는 요소 · 보 · 인클루드가 쓰는 번호와 겹치지 않는지 잰다
"""**새 파트 번호** (2026-12-23).

왜 이 시험이 있나.

  restack 과 offset 은 새 층 · 새 껍질의 PID 를 *PART 카드의 최대값 위에서 냈다. *PART 가 없는 덱(메시만 든 덱)이나 보 · 인클루드에만 쓰인 PID 는
  보지 않아, 새 요소가 남의 파트에 섞여 rc 0 으로 나갔다. 사람이 준 번호(`pid` · `new_pid`)도 offset 은 확인하지 않았다.

usage: test_new_part_ids.py <KooRemapper 바이너리>
"""
import collections
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]
I10 = lambda *v: "".join("%10s" % x for x in v)
I8 = lambda *v: "".join("%8d" % x for x in v)
CARD = "{0}material_card: |\n{0}  *MAT_ELASTIC\n{0}       @MID@   1.0E-09    5000.0       0.3\n"
RESTACK = lambda pid="": ("  - type: restack\n    target_pid: 1\n    direction: z\n    pid_refs: warn\n    layers:\n      - title: L1\n        thickness: 0.5\n" + (pid and "        pid: %s\n" % pid) +
                          CARD.format(" " * 8) + "      - title: L2\n        thickness: 0.5\n" + CARD.format(" " * 8))
OFFSET = lambda pid="": "  - type: offset\n    source_pid: 1\n    offset_direction: -z\n    thickness: 0.5\n    num_layers: 1\n" + (pid and "    new_pid: %s\n" % pid) + CARD.format(" " * 4)
PART = lambda p: ["*PART", "P%d" % p, I10(p, p, p)]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:600]))


def deck(parts, extra=()):
    """2 x 2 x 2 상자 — 아래 네 요소가 PID 1, 위 네 요소가 PID 2"""
    nid = lambda i, j, k: 1 + i + 3 * (j + 3 * k)
    o = ["*KEYWORD", "*NODE"] + ["%8d%16.1f%16.1f%16.1f" % (nid(i, j, k), i, j, k) for k in range(3) for j in range(3) for i in range(3)] + ["*ELEMENT_SOLID"]
    o += [I8(1 + i + 2 * j + 4 * k, 1 + k, *(nid(i + a, j + b, k + c) for c in (0, 1) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1)))) for k in range(2) for j in range(2) for i in range(2)]
    for p in (1, 2):
        o += (PART(p) if p in parts else []) + ["*SECTION_SOLID", I10(p, 1), "*MAT_ELASTIC", I10(p, "1e-9", 1000.0 * p, 0.3)]
    return "\n".join(o + list(extra) + ["*END"]) + "\n"


def owners(text):
    """PID → 요소 수(족 가림 없이), 그리고 *PART 의 PID 들"""
    c, part, kw, row = collections.Counter(), [], "", 0
    for l in text.splitlines():
        if l[:1] == "*":
            kw, row = l.split()[0], 0
        elif l[:1] != "$":
            if kw.startswith("*ELEMENT_"):
                c[int(l[8:16])] += 1
            elif kw == "*PART" and row % 2:
                part.append(int(l[:10]))
            row += 1
    return c, part


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="npi_")
    o = os.path.join(d, "o.k")

    def run(text, op, inc=""):
        if os.path.exists(o):
            os.remove(o)
        for n, t in (("m.k", text), ("i.k", inc), ("c.yaml", "base_model: m.k\noutput: o.k\noperations:\n" + op)):
            open(os.path.join(d, n), "w").write(t)
        p = subprocess.run([b, "assemble", "c.yaml"], capture_output=True, text=True, timeout=120, cwd=d, encoding="utf-8", errors="replace")
        return p.returncode, p.stdout + p.stderr, open(o).read() if os.path.exists(o) else None

    try:
        beam = ["*ELEMENT_BEAM", I8(900, 3, 1, 2, 10)]
        node = ["*KEYWORD", "*NODE", "%8d%16.1f%16.1f%16.1f" % (900, 9, 9, 9)]
        incBeam = "\n".join(node + ["*ELEMENT_BEAM", I8(900, 3, 1, 2, 900), "*END"]) + "\n"
        incPart = "\n".join(["*KEYWORD"] + PART(7) + ["*END"]) + "\n"
        read = ["*INCLUDE", "i.k"]
        for name, parts, extra, inc in (("*PART 가 다 있는 덱", (1, 2), [], ""), ("*PART 가 하나도 없는 덱", (), [], ""), ("PID 2 의 *PART 만 없는 덱", (1,), [], ""),
                                        ("보만 쓰는 PID 3", (1, 2), beam, ""), ("인클루드의 보만 쓰는 PID 3", (1, 2), read, incBeam)):
            text = deck(parts, extra)
            was, _ = owners(text + inc)
            for op, y, left, layers in (("restack", RESTACK(), 0, 2), ("offset", OFFSET(), 4, 1)):
                rc, out, t = run(text, y, inc)
                now, part = owners(t + inc) if t else ({}, [])
                want = dict(was)
                want[1] = left
                fresh = [p for p in now if p not in was]
                check("A %s — %s 의 새 파트가 남의 PID 에 섞이지 않는다" % (name, op), rc == 0 and len(fresh) == layers and all(now[p] == 4 for p in fresh) and set(fresh) <= set(part)
                      and all(now.get(p, 0) == n for p, n in want.items()), (rc, dict(now), part, out[-300:]))
        for name, parts, extra, inc, pid in (("*PART 가 있는 PID 2", (1, 2), [], "", 2), ("요소만 있는 PID 2", (1,), [], "", 2), ("인클루드의 *PART 7", (1, 2), read, incPart, 7)):
            for op, y in (("restack", RESTACK(pid)), ("offset", OFFSET(pid))):
                rc, out, t = run(deck(parts, extra), y, inc)
                check("B %s 를 새 번호로 주면 %s 이 rc 1 · 산출 없음" % (name, op), rc == 1 and t is None and any("[ERROR]" in l and "%s " % pid in l for l in out.splitlines()), (rc, out[-400:]))
        for op, y in (("restack", RESTACK(20)), ("offset", OFFSET(20))):
            rc, out, t = run(deck((1, 2)), y)
            check("B 비어 있는 번호 20 은 그대로 쓴다 — %s" % op, rc == 0 and t and owners(t)[0][20] == 4, (rc, out[-400:]))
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
