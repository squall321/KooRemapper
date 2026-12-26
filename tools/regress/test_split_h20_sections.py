#!/usr/bin/env python3
# 옵션 없는 20 절점 솔리드 카드를 섹션이 다른 파일에 있거나 · 쌓여 있거나 · 없을 때도 세 줄 카드로 읽는지 재는 회귀 시험
"""옵션 없는 20 절점 `*ELEMENT_SOLID` 카드의 줄 수 (2026-12-26 · 미룬 결함 52 · 53 · 54).

왜 이 시험이 있나 — 옵션(`_H20`)이 없는 카드가 몇 줄인지는 그 파트의 섹션(ELFORM)이 말한다. 섹션을 못 찾으면 한 줄 카드로 읽어 둘째 절점 줄(N11 ~ N20)이
요소가 아닌 줄로 남거나 없는 파트의 요소가 됐다.

  52 섹션이 인클루드에 있는 덱의 merge · refine 이 둘째 절점 줄을 고아로 남겼다(rc 0). disconnect 도 요소를 다르게 셌다
  53 섹션이 바뀌는 op(elform · matswap · hex20) 다음의 op 이 카드를 다시 갈라 요소를 잃거나 없는 파트를 만들었다(rc 0)
  54 인클루드의 20 절점 카드를 셀 때 주 덱의 섹션을 보지 않아 없는 파트를 말하며 rc 1 이었다
  그 밖 — 한 키워드 아래 쌓인 섹션 · 섹션이 아예 없는 조각에서 cleanup-nodes 가 쓰이는 절점을 지우고 extract-parts 가 절점 줄 반을 잃었다(rc 0)

무엇을 보나.
  S-1 섹션의 자리 넷(한 파일 · 섹션만 · 파트와 섹션 · 옵션 있는 카드)에서 같은 op 이 같은 답을 낸다
  S-2 op 을 이어 돌려도 요소 넷이 20 절점으로 남고, 산출을 되읽어 미정의 참조가 없다
  S-3 요소가 인클루드에만 있는 파트를 말할 때 없는 파트를 섞지 않는다
  S-4 하나씩 · 쌓은 · 제목 붙은 · 없는 섹션 — cleanup-nodes · extract-parts · info 를 세 칸 폭에서
  S-5 섹션이 1차 ELFORM 인데 카드가 20 절점이면 짐작하지 않는다(그 덱은 그대로 `--strict` 에 걸린다)

usage: test_split_h20_sections.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

BIN, TMP = "", ""
FAILS = []
CORNER = ((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1))
EDGE = ((0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7))
RUBBER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "examples", "matswap", "rubber.k")


def check(name, ok, detail=""):
    print("  %-112s %s" % (name, "OK" if ok else "FAIL"))
    if not ok:
        FAILS.append("%s   %s" % (name, str(detail)[:500]))


def row(w, *v):
    return "".join("%*s" % (w, x) for x in v) + "\n"


def mesh(order):
    """2 x 1 x 2 상자 — 요소 넷(z 층마다 파트 하나), 절점 {자리: 번호}"""
    ids, els = {}, []
    at = lambda p: ids.setdefault(p, len(ids) + 1)
    for k in range(2):
        for i in range(2):
            c = [(x + i, y, z + k) for x, y, z in CORNER]
            m = [tuple((a + b) / 2 for a, b in zip(c[p], c[q])) for p, q in EDGE] if order == 2 else []
            els.append((len(els) + 1, k + 1, [at(p) for p in c + m]))
    return ids, els


def deck(order=2, iw=8, cw=10, opt="", kw="*ELEMENT_SOLID", sections="each", elform=None, two=False, orphan=False):
    ids, els = mesh(order)
    rw = 20 if cw == 20 else 16
    ef = elform or (23 if order == 2 else 1)
    s = "*KEYWORD%s\n*NODE\n" % opt + "".join(row(iw, n).rstrip("\n") + row(rw, *("%.6f" % v for v in p)) for p, n in ids.items())
    if orphan:
        s += row(iw, 999).rstrip("\n") + row(rw, "50.0", "50.0", "50.0")
    s += kw + "\n"
    for e, p, n in els:
        s += row(iw, e, p) + "".join(row(iw, *n[i:i + 10]) for i in range(0, len(n), 10)) if order == 2 or two else row(iw, e, p, *n)
    s += "".join("*PART\npart %d\n" % p + row(cw, p, p, p) for p in (1, 2))
    s += {"each": "".join("*SECTION_SOLID\n" + row(cw, p, ef) for p in (1, 2)), "stacked": "*SECTION_SOLID\n" + row(cw, 1, ef) + row(cw, 2, ef),
          "titled": "*SECTION_SOLID_TITLE\nsec 1\n" + row(cw, 1, ef) + "sec 2\n" + row(cw, 2, ef), "none": ""}[sections]
    return s + "".join("*MAT_ELASTIC\n" + row(cw, p, "7.85e-9", "210000.", "0.3") for p in (1, 2)) + "*END\n"


def run(files, *args):
    d = tempfile.mkdtemp(dir=TMP)
    for n, t in files.items():
        with open(os.path.join(d, n), "w", newline="") as f:
            f.write(t)
    r = subprocess.run([BIN, *args], cwd=d, capture_output=True, text=True, errors="replace", timeout=300)
    o = os.path.join(d, "o.k")
    return r.returncode, r.stdout + r.stderr, open(o, errors="replace").read() if os.path.exists(o) else ""


def assemble(files, *ops):
    y = "base_model: in.k\noutput: o.k\nmaterial:\n  E: 1000\n  nu: 0.3\noperations:\n" + "".join(ops)
    return run({**files, "c.yaml": y}, "assemble", "c.yaml")


def op(kind, **kv):
    return "  - type: %s\n" % kind + "".join("    %s: %s\n" % (k, v) for k, v in kv.items())


def move(text, heads):
    """머리말이 heads 인 블록을 인클루드 b.k 로"""
    a, b, cur = [], [], None
    for ln in text.splitlines(True):
        if ln.startswith("*"):
            cur = b if ln.split()[0].startswith(heads) else a
        cur.append(ln)
    return {"in.k": "".join(a).replace("*KEYWORD\n", "*KEYWORD\n*INCLUDE\nb.k\n", 1), "b.k": "".join(b)}


def solids(text):
    """산출의 솔리드 — 요소마다 절점 수. 두 칸 줄(EID PID)이 여러 줄 카드의 머리이고, 머리 없이 온 줄은 한 줄 카드다"""
    out, kw, head = [], "", False
    for ln in text.splitlines():
        if ln.startswith("*"):
            kw = ln.split()[0]
        elif kw.startswith("*ELEMENT_SOLID") and ln.strip() and ln[0] != "$":
            f = ln.split()
            if len(f) == 2:
                head = True
                out.append(0)
            elif head:
                out[-1] += len(f)
            else:
                out.append(len(f) - 2)
    return out


def rows(text, kw):
    n, on = 0, False
    for ln in text.splitlines():
        if ln.startswith("*"):
            on = ln.split()[0] == kw
        elif on and ln.strip() and ln[0] != "$":
            n += 1
    return n


def strict(files, text):
    return run({**files, "o2.k": text}, "info", "--strict", "o2.k")


def bundle(ef):
    """rubber.k 의 섹션을 ELFORM ef 로"""
    out, kw, n = [], "", 0
    for ln in open(RUBBER).read().splitlines():
        if ln.startswith("*"):
            kw, n = ln.split()[0], 0
        elif not ln.startswith("$"):
            n += 1
            if kw.startswith("*SECTION_SOLID") and n == (2 if "TITLE" in kw else 1):
                ln = ln[:10] + "%10d" % ef
        out.append(ln)
    return "\n".join(out) + "\n"


def main(b):
    global BIN, TMP
    BIN, TMP = os.path.abspath(b), tempfile.mkdtemp(prefix="split_h20_")
    try:
        # ── S-1 섹션의 자리 ──
        plain, h20 = deck(), deck(kw="*ELEMENT_SOLID_H20")
        forms = {"한 파일": {"in.k": plain}, "섹션이 인클루드에": move(plain, ("*SECTION",)), "파트 · 섹션이 인클루드에": move(plain, ("*SECTION", "*PART")),
                 "섹션이 인클루드에 · 옵션 있는 카드": move(h20, ("*SECTION",))}
        ops = {"disconnect": [op("disconnect", mode="full")], "merge": [op("merge", direction="z", target_pids="[1, 2]")],
               "refine": [op("refine", target_pids="[1]", direction="z", layers=2)]}
        for tag, files in forms.items():
            rc, t, o = assemble(files, *ops["disconnect"])
            if "*PART" in files.get("b.k", ""):   # 고쳐 쓸 *PART 가 인클루드에 있어 거절한다 — 그래도 요소는 바로 센다
                check("S-1 ★[52] disconnect — %s: 요소 넷으로 세고 *PART 가 인클루드에 있다고 거절한다" % tag, rc == 1 and not o and " 4 elements" in t, (rc, t[-300:]))
            else:
                r2 = strict(files, o)
                check("S-1 ★[52] disconnect — %s: 요소 넷(페리다이나믹 8 절점) · 되읽기 rc 0" % tag, rc == 0 and solids(o) == [8] * 4 and r2[0] == 0, (rc, solids(o), r2[0], t[-300:]))
            for k in ("merge", "refine"):
                rc, t, o = assemble(files, *ops[k])
                check("S-1 ★[52] %s — %s: 2차 요소라 거절한다(rc 1 · 산출 없음)" % (k, tag), rc == 1 and not o and "2차" in t, (rc, len(o), t[-300:]))
            y = "model: in.k\noutput: o.k\ndirection: z\nmerge:\n  - pids: [1, 2]\n"
            rc, t, o = run({**files, "c.yaml": y}, "merge", "c.yaml")
            check("S-1 ★[52] 단독 merge — %s: 같은 답" % tag, rc == 1 and not o and "2차" in t, (rc, len(o), t[-300:]))

        # ── S-2 이어 돌리기 ──
        low = op("elform", target_elform=1, target_pids="[1, 2]")
        cut, swap = op("disconnect", mode="full"), op("matswap", bundle="rubber.k", pid=1)
        for tag, chain in (("elform 1 → matswap", [low, swap]), ("elform 1(파트 1) → disconnect", [op("elform", target_elform=1, target_pids="[1]"), cut]),
                           ("disconnect → matswap", [cut, swap]), ("disconnect → disconnect", [cut, cut])):
            f = {"in.k": plain, "rubber.k": bundle(1)}
            rc, t, o = assemble(f, *chain)
            r2 = strict(f, o)
            check("S-2 ★[53] %s — 요소 넷이 8 절점 · 되읽기 rc 0" % tag, rc == 0 and r2[0] == 0 and solids(o) == [8] * 4, (rc, r2[0], solids(o), t[-300:], r2[1][-400:]))
        for tag, two in (("한 줄 꼴", False), ("두 줄 꼴", True)):
            for name, up in (("hex20", op("hex20", target_pids="[1]")), ("elform 23", op("elform", target_elform=23, target_pids="[1]"))):
                f = {"in.k": deck(1, two=two), "rubber.k": bundle(23)}
                rc, t, o = assemble(f, up, swap)
                r2 = strict(f, o)
                e = re.search(r"Elements:\s+(\d+)", r2[1])
                check("S-2 ★먼저 %s 로 올리고 2차 번들로 matswap(1차 카드가 %s) — 요소 넷이 다 남는다" % (name, tag), rc == 0 and r2[0] == 0 and e and e.group(1) == "4", (rc, r2[0], e and e.group(1), r2[1][-400:]))

        # ── S-3 요소가 인클루드에만 ──
        a, inc, kw, to = [], ["*ELEMENT_SOLID\n"], "", None
        for ln in plain.splitlines(True):
            if ln.startswith("*"):
                kw = ln.split()[0]
            if kw == "*ELEMENT_SOLID" and not ln.startswith("*"):
                f = ln.split()
                to = inc if len(f) == 2 and f[1] == "2" else a if len(f) == 2 else to
                to.append(ln)
            else:
                a.append(ln)
        far = {"in.k": "".join(a).replace("*KEYWORD\n", "*KEYWORD\n*INCLUDE\nb.k\n", 1), "b.k": "".join(inc)}
        rc, t, o = assemble(far, cut)
        check("S-3 ★[54] 파트 2 의 요소가 인클루드에 있으면 그 파트 하나만 말한다(rc 1)", rc == 1 and "파트 1개(PID 2 —" in t, (rc, t[-400:]))
        rc, t, o = assemble(far, op("disconnect", mode="full", target_pid=1))
        check("S-3 [54] 파트를 적으면 주 덱의 요소 둘을 낸다", rc == 0 and solids(o) == [8] * 2, (rc, solids(o), t[-300:]))

        # ── S-4 섹션의 꼴 × 칸 폭 ──
        for width, iw, cw, opt in (("표준", 8, 10, ""), ("I10", 10, 10, " I10=Y"), ("LONG", 20, 20, " LONG=Y")):
            for kind, name in (("each", "하나씩"), ("stacked", "쌓은 섹션"), ("titled", "쌓은 섹션 · 제목"), ("none", "섹션 없음")):
                d = deck(iw=iw, cw=cw, opt=opt, sections=kind, orphan=True)
                n = len(mesh(2)[0])
                rc, t, o = run({"in.k": d, "c.yaml": "model: in.k\noutput: o.k\nmode: safe\n"}, "cleanup-nodes", "c.yaml")
                check("S-4 ★cleanup-nodes — %s · %s: 고아 하나만 지운다" % (width, name), rc == 0 and rows(o, "*NODE") == n and solids(o) == [20] * 4, (rc, rows(o, "*NODE"), n, t[-300:]))
                rc, t, o = run({"in.k": d}, "info", "in.k")
                e, q = re.search(r"Elements:\s+(\d+)", t), re.search(r"고아[^\n]*?(\d+)", t) or re.search(r"[Oo]rphan[^\n]*?(\d+)", t)
                check("S-4 ★info — %s · %s: 요소 넷 · 고아 하나" % (width, name), e and e.group(1) == "4" and q and q.group(1) == "1", (e and e.group(1), q and q.group(0)))
                if kind != "none":
                    rc, t, o = run({"in.k": d, "c.yaml": "model: in.k\noutput: o.k\nparts: [2]\n"}, "extract-parts", "c.yaml")
                    used = {x for _, p, v in mesh(2)[1] if p == 2 for x in v}
                    check("S-4 ★extract-parts — %s · %s: 파트 2 의 절점을 다 싣는다" % (width, name), rc == 0 and rows(o, "*NODE") == len(used) and solids(o) == [20] * 2, (rc, rows(o, "*NODE"), len(used), t[-300:]))

        # ── S-5 섹션이 1차라고 말하는 덱 ──
        rc, t, o = run({"in.k": deck(elform=1)}, "info", "--strict", "in.k")
        check("S-5 섹션이 ELFORM 1 이면 20 절점 카드로 짐작하지 않는다 — `--strict` rc 1 그대로", rc == 1, (rc, t[-300:]))
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print("\n실패 %d" % len(FAILS))
    for f in FAILS:
        print("  FAIL", f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
