#!/usr/bin/env python3
# merge(단독 · assemble)가 2차 솔리드 파트를 카드 꼴 · 걸음 수와 무관하게 거절하고, 2차 이웃은 그대로 두는지 잰다
"""**merge 와 2차 솔리드** (2026-12-23).

왜 이 시험이 있나 — 20 절점 육면체 파트를 merge 하면 카드 꼴에 따라 답이 갈렸다. `*ELEMENT_SOLID_H20` 은 rc 1 이고, 옛 꼴(옵션 없는 세 줄 카드 · ELFORM 23)과
같은 실행에서 hex20 을 먼저 건 것은 1차 육면체 하나로 합쳐 중간절점의 자리를 말없이 버렸다(rc 0). 1차로 내린 뒤(elform 1)의 merge 는 한 번에 하든
두 걸음으로 하든 된다.

usage: test_merge_second_order.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]
I10 = lambda *v: "".join("%10s" % x for x in v)
I8 = lambda *v: "".join("%8d" % x for x in v)


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:700]))


def deck():
    """육면체 1 x 1 x 6 — 아래 둘 PID 1 · 가운데 둘 PID 2 · 위 둘 PID 3"""
    o = ["*KEYWORD", "*NODE"]
    o += ["%8d%16.4f%16.4f%16.4f" % (4 * k + i + 1, x, y, k) for k in range(7) for i, (x, y) in enumerate(((0, 0), (1, 0), (1, 1), (0, 1)))]
    o.append("*ELEMENT_SOLID")
    o += [I8(k + 1, k // 2 + 1, *range(4 * k + 1, 4 * k + 9)) for k in range(6)]
    for p in (1, 2, 3):
        o += ["*PART", "P%d" % p, I10(p, p, p), "*SECTION_SOLID", I10(p, 1), "*MAT_ELASTIC", I10(p, "1.0E-9", 1000.0 * p, 0.3)]
    return "\n".join(o + ["*END"]) + "\n"


def solids(text):
    """{EID: (PID, 절점)} — 한 줄 카드와 `EID PID` + 절점 줄 꼴"""
    out, on, head = {}, False, None
    for l in text.splitlines():
        if l[:1] == "*":
            on, head = l.startswith("*ELEMENT_SOLID"), None
        elif on and l[:1] != "$" and l.strip():
            v = [int(l[i:i + 8]) for i in range(0, len(l.rstrip()), 8)]
            if len(v) == 2:
                head = v[0]
                out[head] = (v[1], [])
            elif head and len(out[head][1]) in (0, 10):
                out[head][1].extend(v)
            else:
                out[v[0]] = (v[1], v[2:])
                head = None
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="m2o_")
    p = lambda n: os.path.join(d, n)

    def call(op, text, cfg):
        for x in os.listdir(d):
            if x.startswith("o"):
                os.remove(p(x))
        with open(p("in.k"), "w") as f:
            f.write(text)
        with open(p("c.yaml"), "w") as f:
            f.write(cfg)
        r = subprocess.run([b, op, "c.yaml"], cwd=d, capture_output=True, text=True, timeout=120)
        return r.returncode, r.stdout + r.stderr, (open(p("o.k")).read() if os.path.exists(p("o.k")) else "")

    asm = lambda text, ops: call("assemble", text, "base_model: in.k\noutput: o\nmaterial:\n  E: 1000\n  nu: 0.3\noperations:\n" + ops)
    MG = lambda pids: "  - type: merge\n    direction: z\n    target_pids: %s\n" % pids
    solo = lambda text, pids: call("merge", text, "model: in.k\noutput: o.k\ndirection: z\nmerge:\n  - pids: %s\n" % pids)
    UP = lambda pids: "  - type: hex20\n" + ("    target_pids: %s\n" % pids if pids else "")
    DOWN = lambda pids: "  - type: elform\n    target_elform: 1\n    target_pids: %s\n" % pids
    err = lambda r: "rc %d %s" % (r[0], " ".join(l for l in r[1].splitlines() if "ERROR" in l))
    refused = lambda r, pids: r[0] == 1 and not r[2] and "2차 솔리드" in r[1] and "elform" in r[1] and re.search(r"PID %s\b" % pids, r[1])

    try:
        lin = deck()
        check("바탕 — 8 절점 덱의 merge(PID 1 · 2)는 단독 · assemble 이 rc 0", asm(lin, MG([1, 2]))[0] == 0 and solo(lin, [1, 2])[0] == 0)
        for tag, up, pids, bad in (("모든 파트가 20 절점", None, [1, 2], "1 · 2"), ("PID 2 만 20 절점", [2], [1, 2], "2"), ("한 파트(PID 1)", [1], [1], "1")):
            new = asm(lin, UP(up))[2]
            old = new.replace("*ELEMENT_SOLID_H20", "*ELEMENT_SOLID")
            check("바탕 — %s: 두 꼴의 덱이 섰다" % tag, "*ELEMENT_SOLID_H20\n" in new and "_H20" not in old and solids(new) == solids(old))
            rs = {"_H20 꼴 · assemble": asm(new, MG(pids)), "_H20 꼴 · 단독": solo(new, pids), "옛 꼴 · assemble": asm(old, MG(pids)), "옛 꼴 · 단독": solo(old, pids),
                  "한 번에(hex20 → merge)": asm(lin, UP(up) + MG(pids))}
            for k, r in rs.items():
                check("%s — %s 는 rc 1 · 파일 없음 · 「2차 솔리드」 와 PID %s 를 말한다" % (tag, k, bad), refused(r, bad), err(r))
            say = {re.sub(r"^\W*\[ERROR\]\s*", "", l) for r in rs.values() for l in r[1].splitlines() if "2차 솔리드" in l}
            check("%s — 다섯 길의 글이 같다" % tag, len(say) == 1, say)

        # ── 20 절점은 이웃일 뿐 ──
        new = asm(lin, UP([3]))[2]
        old = new.replace("*ELEMENT_SOLID_H20", "*ELEMENT_SOLID")
        one = asm(lin, UP([3]) + MG([1, 2]))
        got = {}
        for tag, r in (("_H20 꼴 · assemble", asm(new, MG([1, 2]))), ("옛 꼴 · assemble", asm(old, MG([1, 2]))), ("_H20 꼴 · 단독", solo(new, [1, 2])), ("옛 꼴 · 단독", solo(old, [1, 2])), ("한 번에", one)):
            s = solids(r[2])
            got[tag] = s
            keep = {e: v for e, v in s.items() if v[0] == 3}
            check("이웃(PID 3)만 20 절점 — %s 는 rc 0 · 이웃의 절점 스물 그대로 · PID 1 · 2 는 하나로" % tag,
                  r[0] == 0 and keep == {e: v for e, v in solids(new).items() if v[0] == 3} and len(keep) == 2 and all(len(v[1]) == 20 for v in keep.values()) and
                  len(s) == 3 and not any(v[0] in (1, 2) for v in s.values()), err(r))
        check("이웃만 20 절점 — 다섯 길의 솔리드가 같다", len({str(sorted(v.items())) for v in got.values()}) == 1, got)

        # ── 2차로 보지 않는 것 · 카드의 0 ──
        pad, on = [], False
        for l in lin.splitlines():
            on = l == "*ELEMENT_SOLID" if l[:1] == "*" else on
            pad += [l[:16], l[16:] + I8(0, 0)] if on and l[:1] != "*" else [l]
        pad = "\n".join(pad) + "\n"
        ref = solids(asm(lin, MG([1, 2]))[2])
        for tag, r in (("assemble", asm(pad, MG([1, 2]))), ("단독", solo(pad, [1, 2]))):
            s = solids(r[2])
            check("열 칸 줄의 8 절점 카드(뒤 두 칸이 0)는 1차다 — %s 가 rc 0" % tag, r[0] == 0 and {e: (v[0], v[1][:8]) for e, v in s.items()} == ref, err(r))
        up, n = [], 0
        for l in asm(lin, UP(None))[2].splitlines():
            n = 0 if l[:1] == "*" else n + 1
            up.append(l if l[:1] == "*" or n % 3 or len(l) != 80 else l[:72] + I8(0))
        up = "\n".join(up) + "\n"
        for tag, src in (("_H20 꼴", up), ("옛 꼴", up.replace("*ELEMENT_SOLID_H20", "*ELEMENT_SOLID"))):
            check("끝 절점이 0 인 20 절점 카드도 2차다 — %s 는 단독 · assemble 이 rc 1" % tag,
                  src != asm(lin, UP(None))[2] and refused(asm(src, MG([1, 2])), "1 · 2") and refused(solo(src, [1, 2]), "1 · 2"), err(solo(src, [1, 2])))
        q8 = lin.replace("*PART\nP1", "*ELEMENT_SHELL\n" + I8(50, 4, 1, 2, 3, 4, 2, 3, 4, 1) + "\n*PART\nP4\n" + I10(4, 4, 1) + "\n*SECTION_SHELL\n" + I10(4, 23) + "\n" +
                         I10(*["0.1"] * 4) + "\n*PART\nP1", 1)
        t10 = lin.replace("*PART\nP1", "*NODE\n" + "\n".join("%8d%16.4f%16.4f%16.4f" % (101 + i, *q) for i, q in enumerate(((5, 0, 0), (6, 0, 0), (5, 1, 0), (5, 0, 1), (5.5, 0, 0), (5.5, .5, 0),
                          (5, .5, 0), (5.5, 0, .5), (5, .5, .5), (5, 0, .5)))) + "\n*ELEMENT_SOLID\n" + I8(50, 4) + "\n" + I8(*range(101, 111)) + "\n*PART\nP4\n" + I10(4, 4, 1) +
                          "\n*SECTION_SOLID\n" + I10(4, 16) + "\n*PART\nP1", 1)
        for kind, src in (("8 절점 셸", q8), ("10 절점 사면체", t10)):
            for tag, r in (("assemble", asm(src, MG([1, 4]))), ("단독", solo(src, [1, 4]))):
                check("%s 파트는 꼴 때문에 거절한다(1차로 내리라고 하지 않는다) — %s" % (kind, tag), r[0] == 1 and not r[2] and "PID 4" in r[1] and "2차 솔리드" not in r[1], err(r))

        # ── 1차로 내린 뒤 ──
        for tag, up in (("모든 파트가 20 절점", [1, 2, 3]), ("PID 2 만 20 절점", [2])):
            new = asm(lin, UP(up))[2]
            for form, src in (("_H20 꼴", new), ("옛 꼴", new.replace("*ELEMENT_SOLID_H20", "*ELEMENT_SOLID"))):
                step = asm(src, DOWN(up))
                two = asm(step[2], MG([1, 2]))
                once = asm(src, DOWN(up) + MG([1, 2]))
                check("%s · %s — elform 1 뒤의 merge 는 두 걸음과 한 번에가 rc 0 이고 솔리드가 같다" % (tag, form),
                      step[0] == two[0] == once[0] == 0 and solids(two[2]) == solids(once[2]) and len(solids(two[2])) == 3, "%s / %s / %s" % (err(step), err(two), err(once)))
                check("%s · %s — 내린 덱은 단독 merge 도 된다" % (tag, form), solo(step[2], [1, 2])[0] == 0)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    if FAILS:
        print("FAIL %d/%d" % (len(FAILS), N[0]))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % N[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
