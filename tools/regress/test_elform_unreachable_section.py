#!/usr/bin/env python3
# 차수 바꾸기가 ELFORM 을 고칠 수 없는 섹션(인클루드 안 · 옵션 섹션 · 카드 없음)에서 요소만 올린 덱을 내지 않는지 보는 회귀 시험
"""ELFORM 을 고칠 수 없는 섹션 (15차 검토 A10 · 2026-12-23).

왜 이 시험이 있나.

  *PART 나 *SECTION 이 인클루드에만 있으면 hex20 · tet10 · quad8 · tria6 은 주 덱의 요소만 2차로 올리고 섹션은 1차 ELFORM 그대로 두면서
  「ELFORM -> 23」 이라 말했다(rc 0 · 경고 없음 — LS-DYNA 는 그 섹션으로 20 절점 카드를 읽는다). 옵션 섹션(*SECTION_SOLID_EFG …)과 *PART_COMPOSITE 도
  같았고, disconnect full 은 *PART 가 인클루드에 있으면 요소만 떼고 페리다이나믹 섹션을 짓지 않았다.

무엇을 보나.
  1. *PART · 섹션이 인클루드에만 있다 — rc 1 · 파일 이름 · 두 길(`flatten_includes: true` · 주 덱으로 옮긴다) · 산출 없음(네 convert · disconnect full).
  2. 두 길이 다 된다 — flatten_includes 로 돌린 산출과 카드를 주 덱으로 옮긴 덱의 산출이 rc 0 이고 섹션이 그 ELFORM 이다.
  3. 고칠 것이 없거나 고칠 수 있으면 그대로다 — 인클루드의 섹션이 이미 그 ELFORM · 대상 밖 파트와 나눠 쓰는 섹션(주 덱에 사본).
  4. 옵션 섹션 · *PART_COMPOSITE — rc 1. 카드가 없는 조각 덱 — rc 0 · [WARN] · 「ELFORM ->」 라 말하지 않는다.
  5. elform — 고칠 수 없는 파트를 건너뛴다고 말하고 그 파트의 요소를 올리지 않는다.

usage: test_elform_unreachable_section.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:900]))


def g(*v):
    return "".join("%10s" % x for x in v)


def ints(*v):
    return "".join("%8d" % x for x in v)


# 꼴 — (op, 올린 ELFORM, 원 ELFORM, 요소 키워드, 섹션 키워드, 올린 카드의 절점 수)
SHAPES = {"hex": ("hex20", 23, 1, "*ELEMENT_SOLID", "*SECTION_SOLID", 20), "tet": ("tet10", 17, 10, "*ELEMENT_SOLID", "*SECTION_SOLID", 10),
          "quad": ("quad8", 23, 2, "*ELEMENT_SHELL", "*SECTION_SHELL", 8), "tri": ("tria6", 24, 4, "*ELEMENT_SHELL", "*SECTION_SHELL", 6)}


def body(shape):
    """단위 상자 넷(2 x 2 x 1) — 아랫줄이 PID 1, 윗줄이 PID 2"""
    ids, nodes = {}, []
    for z in range(2):
        for y in range(3):
            for x in range(3):
                ids[x, y, z] = len(ids) + 1
                nodes.append("%8d%16.6f%16.6f%16.6f" % (ids[x, y, z], x, y, z))
    out, e = [], 0
    for y in range(2):
        for x in range(2):
            c = [ids[x + a, y + b, z] for z in (0, 1) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]
            cards = {"hex": [c], "quad": [c[:4]], "tri": [[c[0], c[1], c[2], c[2]], [c[0], c[2], c[3], c[3]]],
                     "tet": [[c[i] for i in t] + [c[t[3]]] * 4 for t in ((0, 1, 3, 4), (1, 2, 3, 6), (1, 3, 4, 6), (1, 4, 5, 6), (3, 4, 6, 7))]}[shape]
            for n in cards:
                e += 1
                out.append(ints(e, y + 1, *n))
    return ["*NODE"] + nodes + [SHAPES[shape][3]] + out


def part(pid, sec=None):
    return ["*PART", "p%d" % pid, g(pid, sec or pid, pid)]


def sect(sid, shape, ef=None, kw=None):
    out = [kw or SHAPES[shape][4], g(sid, ef or SHAPES[shape][2])]
    return out + ([g(0.1, 0.1, 0.1, 0.1)] if shape in ("quad", "tri") else [])


MAT = ["*MAT_ELASTIC", g(1, 7.85e-9, 2.1e5, 0.3), "*MAT_ELASTIC", g(2, 7.85e-9, 2.1e5, 0.3)]


def read(path):
    """({SECID: (키워드, ELFORM)}, {EID: 절점 수}, {PID: SECID}) — 인클루드까지"""
    secs, els, parts, kw, rows = {}, {}, {}, "", []

    def flush():
        if kw.startswith("*SECTION"):
            secs[int(rows[0][:10])] = (kw, int(float(rows[0][10:20])))
        elif kw == "*PART":
            parts[int(rows[1][:10])] = int(rows[1][10:20])
        elif kw.startswith("*ELEMENT"):
            i = 0
            while i < len(rows):
                f = [int(x) for x in rows[i].split()]
                if len(f) == 2:                                  # 두 줄 꼴 — EID PID 다음 줄부터 절점
                    n = [int(x) for x in rows[i + 1].split()]
                    if len(n) == 10 and i + 2 < len(rows) and len(rows[i + 2].split()) != 2:
                        n += [int(x) for x in rows[i + 2].split()]
                        i += 1
                    i += 1
                else:
                    n = f[2:]
                els[f[0]] = len(set(x for x in n if x))
                i += 1
        elif kw == "*INCLUDE":
            a, b, c = read(os.path.join(os.path.dirname(path), rows[0].strip()))
            secs.update(a), els.update(b), parts.update(c)

    for l in open(path, errors="replace"):
        l = l.rstrip("\n")
        if l[:1] == "*":
            flush()
            kw, rows = l.split()[0], []
        elif l[:1] != "$" and l.strip():
            rows.append(l)
    flush()
    return secs, els, parts


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="secaway_")
    out = os.path.join(d, "o.k")

    def run(main_, inc, op, extra="", head="", cmd="assemble"):
        for f in ("o.k", "inc.k"):
            if os.path.exists(os.path.join(d, f)):
                os.remove(os.path.join(d, f))
        with open(os.path.join(d, "m.k"), "w") as f:
            f.write("\n".join(["*KEYWORD"] + (["*INCLUDE", "inc.k"] if inc else []) + main_ + ["*END"]) + "\n")
        if inc:
            with open(os.path.join(d, "inc.k"), "w") as f:
                f.write("\n".join(["*KEYWORD"] + inc + ["*END"]) + "\n")
        with open(os.path.join(d, "c.yaml"), "w") as f:
            f.write("base_model: m.k\noutput: o\n" + head + "operations:\n  - type: %s\n%s" % (op, extra) if cmd == "assemble"
                    else "model: m.k\noutput: o.k\n" + head + "".join(l[4:] + "\n" for l in extra.splitlines()))
        r = subprocess.run([b, cmd, "c.yaml"], cwd=d, capture_output=True, text=True, errors="replace", timeout=60)
        return r.returncode, r.stdout + r.stderr, os.path.exists(out)

    P1, P2 = part(1), part(2)
    try:
        for shape, (op, up, ef, _, skw, nn) in SHAPES.items():
            B, S1, S2 = body(shape), sect(1, shape), sect(2, shape)
            rc, log, _ = run(B + P1 + P2 + S1 + S2 + MAT, None, op)
            secs, els, _ = read(out) if rc == 0 else ({}, {}, {})
            whole = (secs, els)
            check("%s — 섹션이 주 덱이면 그대로(요소 %d 절점 · 두 섹션 ELFORM %d)" % (op, nn, up),
                  rc == 0 and set(els.values()) == {nn} and secs == {1: (skw, up), 2: (skw, up)} and "ELFORM -> %d" % up in log, (rc, secs, log[-300:]))
            bad = []
            for name, m, inc in (("섹션", P1 + P2 + S2, S1), ("*PART 와 섹션", P2 + S2, P1 + S1), ("*PART", P2 + S1 + S2, P1)):
                rc, log, wrote = run(B + m + MAT, inc, op)
                err = " ".join(x for x in log.splitlines() if "[ERROR]" in x)
                if rc != 1 or wrote or "inc.k" not in err or "flatten_includes: true" not in err or "주 덱으로" not in err or "PID 1" not in err or "PID 2" in err:
                    bad.append((name, rc, wrote, err[:300] or log[-300:]))
                rc, log, _ = run(B + m + MAT, inc, op, head="flatten_includes: true\n")
                got = read(out)[:2] if rc == 0 else log[-300:]
                if got != whole:
                    bad.append((name, "펼침", rc, got))
            check("%s — 인클루드에만 있는 섹션 · *PART 는 rc 1 · 파일 · 두 길 · 산출 없음(펼치면 주 덱과 같다)" % op, not bad, bad[:2])
            rc, log, _ = run(B + P1 + P2 + S2 + MAT, sect(1, shape, up), op)
            secs, els, _ = read(out) if rc == 0 else ({}, {}, {})
            check("%s — 인클루드의 섹션이 이미 ELFORM %d 이면 rc 0" % (op, up), rc == 0 and (secs, els) == whole, (rc, secs, log[-300:]))
            rc, log, _ = run(B + part(1, 7) + part(2, 7) + MAT, sect(7, shape), op, "    target_pid: 1\n")
            secs, els, parts = read(out) if rc == 0 else ({}, {}, {})
            check("%s — 대상 밖 파트와 나눠 쓰는 인클루드 섹션은 주 덱에 사본(그대로)" % op,
                  rc == 0 and secs.get(parts.get(1)) == (skw, up) and secs.get(parts.get(2)) == (skw, ef), (rc, secs, parts, log[-300:]))
            for name, m in (("섹션 없음", P1 + P2 + MAT), ("카드 없음", [])):
                rc, log, _ = run(B + m, None, op)
                els = read(out)[1] if rc == 0 else {}
                check("%s — 조각 덱(%s)은 rc 0 · [WARN] · 「ELFORM ->」 라 말하지 않는다" % (op, name),
                      rc == 0 and set(els.values()) == {nn} and "ELFORM ->" not in log and any("[WARN]" in x and "PID 1, 2" in x and op in x for x in log.splitlines()), (rc, log[-400:]))

            # elform 의 같은 수 — 건너뛴다고 말하고 요소를 올리지 않는다
            bad = []
            for name, m, inc, word in (("섹션", P1 + P2 + S2, S1, "섹션(SECID 1)"), ("*PART 와 섹션", P2 + S2, P1 + S1, "*PART 카드가 인클루드"), ("*PART", P2 + S1 + S2, P1, "*PART 카드가 인클루드")):
                rc, log, _ = run(B + m + MAT, inc, "elform", "    target_elform: %d\n" % up)
                secs, els, _ = read(out) if rc == 0 else ({}, {}, {})
                half = len(els) // 2
                if rc or not any("[WARN]" in x and "PID 1)" in x and word in x for x in log.splitlines()) or secs.get(1) != (skw, ef) or secs.get(2) != (skw, up) \
                        or [n for e, n in els.items() if e <= half] != [{"hex": 8, "tet": 4, "quad": 4, "tri": 3}[shape]] * half:
                    bad.append((name, rc, secs, els, log[-400:]))
            check("elform %d(%s) — 고칠 수 없는 파트는 [WARN] 으로 건너뛰고 요소도 그대로" % (up, shape), not bad, bad[:2])
        rc, log, wrote = run(body("hex") + P2 + sect(2, "hex") + MAT, P1 + sect(1, "hex"), "elform", "    target_pid: 1\n    target_elform: 2\n")
        check("elform target_pid — *PART 가 인클루드에 있으면 rc 1 · 파일 이름", rc == 1 and not wrote and "inc.k" in log and "flatten_includes" in log, (rc, log[-300:]))

        # 고쳐 쓰지 못하는 꼴
        B = body("hex")
        rc, log, wrote = run(B + P1 + P2 + sect(1, "hex", 41, "*SECTION_SOLID_EFG") + [g(1.1, 1.1, 1.1)] + sect(2, "hex") + MAT, None, "hex20")
        check("hex20 — 옵션 섹션(*SECTION_SOLID_EFG)은 rc 1 · 키워드 · 산출 없음", rc == 1 and not wrote and "*SECTION_SOLID_EFG" in log and "target_pid" in log, (rc, log[-400:]))
        rc, log, _ = run(B + P1 + P2 + sect(1, "hex", 41, "*SECTION_SOLID_EFG") + [g(1.1, 1.1, 1.1)] + sect(2, "hex") + MAT, None, "hex20", "    target_pid: 2\n")
        check("hex20 — 그 파트를 빼면 rc 0", rc == 0 and read(out)[0].get(2) == ("*SECTION_SOLID", 23), (rc, log[-300:]))
        comp = ["*PART_COMPOSITE", "p1", g(1, 2, 0.8333), g(1, 0.05, 0.0, 0, 1, 0.05, 0.0, 0)]
        rc, log, wrote = run(body("quad") + comp + part(2) + sect(2, "quad") + MAT, None, "quad8", "    target_pid: 1\n")
        check("quad8 — *PART_COMPOSITE 는 rc 1 · 산출 없음", rc == 1 and not wrote and "*PART_COMPOSITE" in log, (rc, log[-400:]))

        # disconnect full — 페리다이나믹 섹션
        full = "    mode: full\n    target_pid: 1\n"
        for name, m, inc in (("*PART 와 섹션", P2 + sect(2, "hex"), P1 + sect(1, "hex")), ("*PART", P2 + sect(1, "hex") + sect(2, "hex"), P1)):
            rc, log, wrote = run(B + m + MAT, inc, "disconnect", full)
            check("disconnect full — %s 가 인클루드에만 있으면 rc 1 · 파일 · 두 길 · 산출 없음" % name,
                  rc == 1 and not wrote and "inc.k" in log and "flatten_includes: true" in log and "주 덱으로" in log, (rc, wrote, log[-400:]))
            rc, log, _ = run(B + m + MAT, inc, "disconnect", full, "flatten_includes: true\n")
            secs, _, parts = read(out) if rc == 0 else ({}, {}, {})
            check("disconnect full — %s · 펼치면 PID 1 이 *SECTION_SOLID_PERI" % name, rc == 0 and secs.get(parts.get(1), ("",))[0] == "*SECTION_SOLID_PERI", (rc, secs, parts, log[-300:]))
        rc, log, _ = run(B + P1 + P2 + sect(2, "hex") + MAT, sect(1, "hex"), "disconnect", full)
        secs, _, parts = read(out) if rc == 0 else ({}, {}, {})
        check("disconnect full — 섹션만 인클루드에 있으면 그대로(새 SECID 의 PERI)", rc == 0 and secs.get(parts.get(1), ("",))[0] == "*SECTION_SOLID_PERI", (rc, secs, parts, log[-300:]))
        rc, log, _ = run(B, None, "disconnect", full)
        check("disconnect full — 카드 없는 조각 덱은 rc 0 · [WARN]", rc == 0 and any("[WARN]" in x and "PERI" in x and "PID 1" in x for x in log.splitlines()), (rc, log[-300:]))

        # 단독 명령도 같다
        rc, log, wrote = run(B + P1 + P2 + sect(2, "hex") + MAT, sect(1, "hex"), "hex20", "    type: hex20\n", cmd="convert")
        check("단독 convert — 인클루드에만 있는 섹션은 rc 1 · 파일 · 산출 없음", rc == 1 and not wrote and "inc.k" in log and "flatten_includes: true" in log, (rc, wrote, log[-300:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    if FAILS:
        print("\nFAIL %d / %d" % (len(FAILS), N[0]))
        for f in FAILS:
            print("  -", f)
        return 1
    print("\nALL PASS — %d 항" % N[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
