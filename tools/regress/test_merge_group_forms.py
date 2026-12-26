#!/usr/bin/env python3
# 단독 merge 가 묶음 항목을 키 차례 · 대시 꼴과 무관하게 같은 묶음으로 읽는지 잰다
"""**단독 merge 의 묶음 읽기** (2026-12-23).

왜 이 시험이 있나 — 묶음(`merge[]`)을 여는 자리가 대시 줄에 `pids` 가 올 때뿐이었다. 플랫폼은 설정을 JSONB 로 담아 키가 이름 차례로 돌아오므로
`- name: A / pids: [1, 2]` · `- name: B / pids: [3, 4]` 가 되고, 네 파트가 「B」 한 덩어리로 합쳐졌다(rc 0). 대시만 있는 줄도 묶음을 열지 못했고,
pids 가 없는 묶음은 말없이 버렸다. 산출은 `- pids:` 로 시작한 꼴과 바이트까지 같아야 한다.

usage: test_merge_group_forms.py <KooRemapper 바이너리>
"""
import itertools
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
        FAILS.append("%s   %s" % (name, str(detail).strip()[:600]))


def deck():
    """z 로 쌓은 파트 여섯(PID 1 ~ 6, 요소 하나씩) — 두께와 재질이 저마다 다르다"""
    o, z = ["*KEYWORD", "*NODE"], 0.0
    for k in range(7):
        o += ["%8d%16.6f%16.6f%16.6f" % (4 * k + i + 1, x, y, z) for i, (x, y) in enumerate(((0, 0), (1, 0), (1, 1), (0, 1)))]
        z += 0.1 * (k + 1)
    o.append("*ELEMENT_SOLID")
    o += [I8(k + 1, k + 1, *range(4 * k + 1, 4 * k + 9)) for k in range(6)]
    for p in range(1, 7):
        o += ["*PART", "P%d" % p, I10(p, p, p), "*SECTION_SOLID", I10(p, 1), "*MAT_ELASTIC", I10(p, "1.0E-9", 1000.0 * p, 0.3)]
    return "\n".join(o + ["*END"]) + "\n"


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="mgf_")
    p = lambda n: os.path.join(d, n)

    def run(groups):
        if os.path.exists(p("o.k")):
            os.remove(p("o.k"))
        with open(p("c.yaml"), "w") as f:
            f.write("model: in.k\noutput: o.k\ndirection: z\nmerge:\n" + groups)
        r = subprocess.run([b, "merge", "c.yaml"], cwd=d, capture_output=True, text=True, timeout=120)
        return r.returncode, r.stdout + r.stderr, (open(p("o.k")).read() if os.path.exists(p("o.k")) else None)

    try:
        with open(p("in.k"), "w") as f:
            f.write(deck())
        G = [{"pids": "[1, 2]", "name": "AA", "layers": "1"}, {"pids": "[3, 4]", "name": "BB", "layers": "2"}, {"pids": "[5, 6]", "name": "CC", "layers": "1"}]
        item = lambda g, order, ind="  ", dash="- ": ind + dash + ("\n" + ind + "  ").join("%s: %s" % (k, g[k]) for k in order) + "\n"
        base = ("pids", "name", "layers")
        rc, log, want = run("".join(item(g, base) for g in G))
        ok = rc == 0 and want and re.findall(r"Merge groups: (\d+)", log) == ["3"] and re.findall(r"\*PART\n([A-Z]{2})\n", want) == ["AA", "BB", "CC"]
        check("바탕 — `- pids:` 로 시작한 묶음 셋은 합친 파트 셋(rc 0)", ok, log)
        same = lambda r: r[0] == 0 and r[2] == want

        # ── 키 차례 ──
        for order in itertools.permutations(base):
            if order != base:
                r = run("".join(item(g, order) for g in G))
                check("키 차례 %s — 산출이 바탕과 바이트까지 같다" % " · ".join(order), same(r), r[1])
        r = run(item(G[0], base) + item(G[1], ("name", "layers", "pids")) + item(G[2], ("layers", "pids", "name")))
        check("묶음마다 키 차례가 달라도 같다", same(r), r[1])

        # ── 대시 꼴 ──
        for order in (base, ("name", "pids", "layers")):
            r = run("".join(item(g, order, dash="-\n    ") for g in G))
            check("대시만 있고 다음 줄부터 키(%s 먼저) — 같다" % order[0], same(r), r[1])
            r = run("".join(item(g, order, ind="") for g in G))
            check("대시가 merge 와 같은 열(%s 먼저) — 같다" % order[0], same(r), r[1])
            r = run("".join(item(g, order, ind="", dash="-\n  ") for g in G))
            check("대시만 있고 merge 와 같은 열(%s 먼저) — 같다" % order[0], same(r), r[1])
            r = run("".join(item(g, order, ind="        ") for g in G))
            check("깊이 들여 쓴 항목(%s 먼저) — 같다" % order[0], same(r), r[1])
        for tag, blk in (("키보다 깊은", "\n      - %s\n      - %s"), ("키와 같은 열의", "\n    - %s\n    - %s")):
            for order in (base, ("name", "pids", "layers")):
                H = [dict(g, pids=blk % tuple(re.findall(r"\d", g["pids"]))) for g in G]
                r = run("".join(item(g, order) for g in H))
                check("pids 가 여러 줄 목록(%s 대시 · %s 먼저) — 같다" % (tag, order[0]), same(r), r[1])

        # ── 모르는 키 ──
        for tag, head in (("홑 값", "note: x"), ("하위 매핑", "note:\n      name: ZZ\n      pids: [1, 6]"), ("하위 목록", "note:\n      - name: ZZ\n      - 7")):
            r = run("".join("  - %s\n" % head + item(g, base, ind="    ", dash="") .replace("\n      ", "\n    ") for g in G))
            check("모르는 키(%s)로 시작한 묶음 — [WARN] 이 그 키를 말하고 산출은 같다" % tag, same(r) and re.search(r"\[WARN\][^\n]*note", r[1]), r[1])

        # ── pids 가 없는 묶음 ──
        for tag, bad in (("키가 없다", "  - name: XX\n"), ("값이 비었다", "  - name: XX\n    pids:\n"), ("빈 목록", "  - pids: []\n    name: XX\n"), ("대시만", "  -\n")):
            for at in (1, 2, 3):
                gs = [item(G[0], base), item(G[2], base)]
                gs.insert(at - 1, bad)
                rc, log, out = run("".join(gs))
                check("pids 가 없는 묶음(%s · %d번째) — rc 1 · 파일 없음 · 몇째인지 말한다" % (tag, at), rc == 1 and out is None and "%d번째 묶음" % at in log, "rc %d %s" % (rc, log))
        # 한 줄 꼴은 pids 가 있어도 읽지 않는다 — 어떻게 적는지 말하고 멈춘다(2026-12-26, 모든 연산이 같은 글)
        for at in (1, 2, 3):
            gs = [item(G[0], base), item(G[2], base)]
            gs.insert(at - 1, "  - {pids: [3, 4], name: XX}\n")
            rc, log, out = run("".join(gs))
            check("한 줄 꼴 묶음(%d번째) — rc 1 · 파일 없음 · 적는 꼴을 말한다" % at, rc == 1 and out is None and "한 줄 꼴 「- {pids: …}」" in log, "rc %d %s" % (rc, log))
        r = run("  - pids: 3\n    name: AA\n")
        w = run("  - pids: [3]\n    name: AA\n")
        check("pids 에 홑 수 하나 — [3] 과 같다", r[0] == 0 and w[0] == 0 and r[2] == w[2] and r[2] is not None, r[1])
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
