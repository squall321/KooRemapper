#!/usr/bin/env python3
# contact detect 의 include · exclude · 짚은 쌍이 단독과 assemble 에서 같은 뜻인지 산출의 면으로 잰다
"""**detect 의 exclude** (2026-12-23).

왜 이 시험이 있나 — exclude 만 적은 detect 를 assemble 은 「그 파트를 뺀 나머지 모두」 로 읽는데, 단독 contact 는 PID 쌍을 짚은 꼴로 보아 빈 두 면을 견주고
[WARN] 한 줄만 낸 채 접촉을 만들지 않았다(rc 0).

무엇을 보나 — 네 파트를 z 로 쌓은 덱(BASE · MID · TOP · LID).
  X-1 ★exclude 만 — 단독과 assemble 이 같은 쌍 · 같은 면을 만든다(세그먼트의 절점 묶음으로 견준다)
  X-2 ★단독의 exclude 만 = scope: all + exclude(산출 바이트)
  X-3 slave · master 를 짚고 exclude 를 함께 적으면 전처럼 그 쌍이다 · include 와 함께면 전과 같다 · ★파트를 고르지 않았거나 한쪽만 짚었으면 단독 · assemble 이
      같은 까닭 한 줄과 rc 1(2026-12-26 · 전엔 단독이 빈 두 면을 견주고 rc 0, assemble 은 빈 [ERROR] 줄이었다)
  X-4 아무 파트도 빼지 않는 exclude 는 scope: all 과 같고, 다 빼면 쌍이 없다
  X-5 ★scope: all + exclude — assemble 도 그 파트를 뺀다(2026-12-24 · 전엔 scope: all 이면 exclude 를 읽고도 쓰지 않아 뺀 파트의 접촉까지 만들었다 · rc 0)
  X-6 ★detect 가 아닌 동작에 적은 scope · include · exclude 는 [WARN] 한 줄로 알린다 — 단독 · assemble 이 같은 글 · 산출은 그 키를 뺀 것과 같다
      (2026-12-24 · 전엔 `action: create` 의 exclude 를 말없이 버려 뺄 파트까지 든 접촉을 만들었다 · rc 0)
  X-7 ★assemble 의 create 에 pids 를 둘 이상 적으면 그 파트를 다 든 파트 세트로 접촉을 만든다 — 단독과 같은 파트 · 같은 꼴 · 덱의 세트 번호와 겹치지
      않는다 · LONG=Y 덱에서도(2026-12-24 · 전엔 첫 파트만 쓰고 나머지를 말없이 버렸다 · rc 0)
  X-8 ★include — 고른 파트를 덱의 다른 파트 모두(exclude 로 뺀 것 말고)와 견준다. assemble 이 단독과 같은 쌍 · 같은 면 · LONG=Y 덱에서도(2026-12-26 ·
      전엔 assemble 이 고른 파트끼리만 견줘 하나만 고르면 접촉을 만들지 않았다 · rc 0)
  X-9 ★slave · master 를 짚고 exclude 를 함께 적으면 assemble 도 그 쌍이다(2026-12-26 · 전엔 짚은 쌍 대신 exclude 의 나머지 모두 · rc 0) · pids 목록으로 짚은
      detect 도 단독과 같다(전엔 assemble 이 거절했다)
  X-10 ★skip_existing — 이미 묶인 쌍은 접촉을 파트 · 파트 세트 · 세그먼트 세트 어느 것으로 걸었든 건너뛴다(2026-12-26 · 전엔 assemble 이 두 쪽을 파트 번호로 건
      접촉만 알아봐, 제가 낸 세그먼트 세트 접촉이 있는 덱에 같은 접촉을 하나 더 만들었다 · rc 0)

usage: test_contact_detect_exclude.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, N = [], [0]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-600:]))


def deck():
    """파트마다 제 절점 — 쌓은 네 판의 맞닿은 면은 자리가 같고 절점이 다르다"""
    o, e = ["*KEYWORD", "*NODE"], ["*ELEMENT_SOLID"]
    n = 0
    for p in range(4):
        base = n
        for z in (p, p + 1):
            for y in range(3):
                for x in range(3):
                    n += 1
                    o.append("%8d%16.6f%16.6f%16.6f" % (n, x, y, z))
        for j in range(2):
            for i in range(2):
                a = base + 3 * j + i + 1
                q = (a, a + 1, a + 4, a + 3)
                e.append("%8d%8d" % (len(e), p + 1) + "".join("%8d" % (v + d) for d in (0, 9) for v in q))
    o += e
    for p, t in enumerate(("BASE", "MID", "TOP", "LID"), 1):
        o += ["*PART", t, "%10d%10d%10d" % (p, 1, 1)]
    return "\n".join(o + ["*SECTION_SOLID", "%10d%10d" % (1, 1), "*MAT_ELASTIC", "%10d%10s%10.1f%10.2f" % (1, "1.0E-9", 1000, 0.3), "*END"]) + "\n"


def pairs(text, w=10):
    """접촉마다 두 세그먼트 세트의 절점 묶음 — 세트 번호 · 줄 차례와 상관없이"""
    sets, cur, sid, out, L = {}, None, 0, [], (text or "").split("\n")
    for i, l in enumerate(L):
        if l.startswith("*"):
            cur = l.split()[0]
            data = [x for x in L[i + 1:i + 9] if x and x[0] != "$"]
            if cur.startswith("*CONTACT"):
                d = [x for x in data if x[0] != "*"][1 if ("_ID" in cur or "_TITLE" in cur) else 0]
                out.append((int(d[:w]), int(d[w:2 * w])))
            sid = 0
        elif cur and cur.startswith("*SET_SEGMENT") and l.strip() and l[0] != "$":
            f = l.split()
            if not sid:
                if f[0].isdigit():
                    sid = int(f[0])
                    sets[sid] = set()
            else:
                sets[sid].add(frozenset(int(v) for v in f[:4]))
    return sorted(sorted(sorted(sorted(s) for s in sets[k]) for k in p) for p in out)


def ends(text, w=10):
    """접촉마다 두 쪽의 파트 — [((1,), (2,)), …]. deck() 은 파트마다 절점 18 개를 차례로 갖는다"""
    return sorted(tuple(sorted(tuple(sorted({(n - 1) // 18 + 1 for q in s for n in q})) for s in p)) for p in pairs(text, w))


def blocks(text):
    """(키워드, 제목을 뺀 자료 줄들)"""
    out = []
    for l in (text or "").split("\n"):
        if l.startswith("*"):
            out.append((l.split()[0], []))
        elif out and l.strip() and l[0] != "$":
            out[-1][1].append(l)
    return [(k, d[1:] if k.endswith(("_TITLE", "_ID")) else d) for k, d in out]


def setids(text):
    return [(k, d[0][:10]) for k, d in blocks(text) if k.startswith("*SET_")]


def long_deck():
    """같은 덱을 LONG=Y 로 — 칸이 모두 20 자"""
    o, k = ["*KEYWORD LONG=Y"], ""
    for l in deck().split("\n")[1:-1]:
        if l.startswith("*"):
            k = l
        elif not (k == "*PART" and not l.strip().isdigit() and " " not in l.strip()):
            w = [8, 16, 16, 16] if k == "*NODE" else [8] * 10 if k == "*ELEMENT_SOLID" else [10] * 8
            f = [l[sum(w[:i]):sum(w[:i + 1])].strip() for i in range(len(w))]
            l = "".join("%20s" % v for v in f if v)
            l = l[:40] + "\n" + l[40:] if k == "*ELEMENT_SOLID" else l
        o.append(l)
    return "\n".join(o) + "\n"


def parts(text, w=10):
    """접촉마다 (형, 가리키는 파트들) 두 쪽 — 형 2 는 파트 세트를 풀고 0 은 세그먼트 세트가 있는지만 본다"""
    B = blocks(text)
    P = {int(d[0][:w]): tuple(int(v) for l in d[1:] for v in l.split()) for k, d in B if k.startswith("*SET_PART")}
    G = {int(d[0][:w]) for k, d in B if k.startswith("*SET_SEGMENT")}
    out = []
    for k, d in B:
        if k.startswith("*CONTACT_"):
            i, j, si, sj = (int(d[0][c * w:c * w + w]) for c in range(4))
            out.append(tuple((t, P[n] if t == 2 else (n,) if t == 3 else ("seg", n in G) if n else ()) for n, t in ((i, si), (j, sj))))
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b, d = os.path.abspath(sys.argv[1]), tempfile.mkdtemp(prefix="cdx_")
    try:
        def run(keys, asm=False, head=("- action: detect", "  auto_create: true", "  contact_type: tied", "  tolerance: 0.01"), body=None):
            for f in os.listdir(d):
                os.remove(os.path.join(d, f))
            with open(os.path.join(d, "m.k"), "w") as f:
                f.write(body or deck())
            item = list(head) + ["  " + k for k in keys]
            y = (["base_model: m.k", "output: o.k", "operations:", "  - type: contact", "    actions:"] + ["      " + x for x in item]) if asm else \
                (["model: m.k", "output: o.k", "contacts:"] + ["  " + x for x in item])
            with open(os.path.join(d, "c.yaml"), "w") as f:
                f.write("\n".join(y) + "\n")
            r = subprocess.run([b, "assemble" if asm else "contact", "c.yaml"], cwd=d, capture_output=True, text=True, timeout=120)
            p = os.path.join(d, "o.k")
            t = "\n".join(x for x in open(p).read().split("\n") if "Date" not in x) if os.path.exists(p) else None
            return r.returncode, t, r.stdout + r.stderr

        for ex, n in (("[MID]", 1), ("[BASE]", 2), ("[LID]", 2), ("[MID, LID]", 0), ("[NOPE]", 3), ("mid", 1)):
            s, a = run(["exclude: " + ex]), run(["exclude: " + ex], True)
            check("X-1 ★exclude: %s — 단독의 쌍 %d · assemble 과 같은 면" % (ex, n), s[0] == a[0] == 0 and len(pairs(s[1])) == n and pairs(s[1]) == pairs(a[1]),
                  (s[0], a[0], len(pairs(s[1])), len(pairs(a[1])), s[2][-300:]))
            z = run(["scope: all", "exclude: " + ex])
            check("X-2 ★exclude: %s — scope: all 을 함께 적은 것과 바이트까지 같다" % ex, s[:2] == z[:2], (s[0], z[0], s[2][-300:]))
            w = run(["scope: all", "exclude: " + ex], True)
            check("X-5 ★exclude: %s + scope: all — assemble 의 쌍 %d · 단독과 같은 면" % (ex, n), w[0] == 0 and len(pairs(w[1])) == n and pairs(w[1]) == pairs(z[1]),
                  (w[0], len(pairs(w[1])), w[2][-300:]))
        z = run(["scope: all"])
        check("X-5 exclude 가 없는 scope: all 은 전처럼 모든 쌍 — assemble 도 셋", pairs(run(["scope: all"], True)[1]) == pairs(z[1]) and len(pairs(z[1])) == 3)
        check("X-4 아무 파트도 빼지 않는 exclude = scope: all", run(["exclude: [NOPE]"])[1] == z[1] and len(pairs(z[1])) == 3, z[2])
        check("X-4 다 빼면 쌍이 없다 · rc 0", run(["exclude: [BASE, MID, TOP, LID]"])[0] == 0 and not pairs(run(["exclude: [BASE, MID, TOP, LID]"])[1]))
        q = ["slave: { pid: 1 }", "master: { pid: 2 }"]
        check("X-3 slave · master 를 짚었으면 그 쌍이다(exclude 는 보지 않는다)", run(q + ["exclude: [LID]"])[1] == run(q)[1] and len(pairs(run(q)[1])) == 1, run(q)[2])
        q = ["slave: { pids: [1, 2] }", "master: { pids: [3] }"]
        check("X-3 pids 목록으로 짚어도 같다", run(q + ["exclude: [LID]"])[1] == run(q)[1] and len(pairs(run(q)[1])) == 1, run(q)[2])
        for keys, side in (([], ""), (["slave: { pid: 1 }"], "master 의 파트를"), (["master: { pids: [2, 3] }", "exclude: [LID]"], "slave 의 파트를")):
            s, a = run(keys), run(keys, True)
            why = [[l[l.index("[contact]"):] for l in r[2].split("\n") if "[ERROR]" in l and "찾을 파트가 없다" in l] for r in (s, a)]
            check("X-3 ★%s — 단독 · assemble 이 같은 까닭 한 줄 · rc 1 · 산출 없음" % (" · ".join(keys) or "아무것도 적지 않으면"), (s[0], a[0], s[1], a[1]) == (1, 1, None, None) and
                  len(why[0]) == 1 and why[0] == why[1] and side in why[0][0], (s[0], a[0], why, a[2][-300:]))
        check("X-3 include 와 함께면 고른 파트와 남은 이웃 전부", len(pairs(run(["include: [TOP]", "exclude: [LID]"])[1])) == 1 and len(pairs(run(["include: [TOP]"])[1])) == 2)
        note = lambda out: [l[l.index("[contact] ["):] for l in out.split("\n") if "detect 만 쓴다" in l and "WARN" in l]
        single, pair = ("- action: create", "  type: automatic_single_surface"), ("- action: create", "  type: auto", "  slave: { pid: 1 }", "  master: { pid: 2 }")
        for head, keys, names in ((single, ["exclude: [LID]"], "exclude"), (single, ["include: [MID]", "exclude: LID"], "include · exclude"), (pair, ["scope: all"], "scope")):
            s, a, plain = run(keys, head=head), run(keys, True, head), run([], head=head)
            check("X-6 ★create + %s — [WARN] 한 줄이 단독 · assemble 에서 같다" % names,
                  s[0] == a[0] == 0 and len(note(s[2])) == 1 and note(s[2]) == note(a[2]) and note(s[2])[0].startswith("[contact] [0] create: %s 는" % names), (note(s[2]), note(a[2]), s[2][-300:]))
            check("X-6 create + %s — 산출은 그 키가 없는 것과 같고, 그때는 말이 없다" % names, s[1] == plain[1] and s[1] and not note(plain[2]) and not note(run([], True, head)[2]))
        rm = run(["exclude: [LID]"], head=("- action: analyze",))
        check("X-6 analyze 에 적어도 알린다 — slave · master 를 적으라는 말은 create 만 한다", rm[0] == 0 and len(note(rm[2])) == 1 and "slave" not in note(rm[2])[0], rm)
        sets = deck().replace("*END", "*SET_PART_LIST\n%10d\n%10d\n*SET_NODE_LIST\n%10d\n%10d\n*END" % (7, 4, 31, 1))
        for name, typ, sides in (("양쪽 pids", "auto", ["slave: { pids: [1, 2] }", "master: { pids: [3, 4] }"]), ("한쪽만 pids", "auto", ["slave: { pid: 1 }", "master: { pids: [2, 3, 4] }"]),
                                 ("한쪽은 면", "auto", ["slave: { pid: 1, as_segment: true }", "master: { pids: [2, 3] }"]), ("단일면", "automatic_single_surface", ["slave: { pids: [1, 2, 4] }"]),
                                 ("pids 하나", "auto", ["slave: { pids: [1] }", "master: { pids: [2] }"])):
            h = ("- action: create", "  type: " + typ)
            s, a = run(sides, head=h, body=sets), run(sides, True, h, body=sets)
            ps, pa = parts(s[1]), parts(a[1])
            check("X-7 ★create · %s — 단독과 같은 파트의 접촉" % name, s[0] == a[0] == 0 and len(pa) == 1 and (pa == ps or name == "pids 하나" and pa == [((3, (1,)), (3, (2,)))]), (ps, pa, a[2][-300:]))
            ids = [int(x[1]) for x in setids(a[1])]
            check("X-7 create · %s — 덱의 세트 번호와 겹치지 않는다" % name, len(ids) == len(set(ids)), ids)
        h, sides = ("- action: create", "  type: auto"), ["slave: { pids: [1, 2] }", "master: { pids: [3, 4] }"]
        s, a = run(sides, head=h, body=long_deck()), run(sides, True, h, body=long_deck())
        check("X-7 ★create · LONG=Y 덱 — 20 자 칸의 파트 세트 · 접촉", s[0] == a[0] == 0 and parts(s[1], 20) == parts(a[1], 20) == [((2, (1, 2)), (2, (3, 4)))], a[2][-300:])
        for keys, want in (("include: [MID]", [(1, 2), (2, 3)]), ("include: [LID]", [(3, 4)]), ("include: [BASE, MID]", [(1, 2), (2, 3)]), ("include: [BASE, LID]", [(1, 2), (3, 4)]),
                           ("include: [MID]\n  exclude: [TOP]", [(1, 2)]), ("include: [BASE, MID, TOP, LID]", [(1, 2), (2, 3), (3, 4)]), ("include: [NOPE]", [])):
            for w, body in ((10, None), (20, long_deck())):
                s, a = run(keys.split("\n  "), body=body), run(keys.split("\n  "), True, body=body)
                check("X-8 ★%s%s — 단독의 쌍 %s · assemble 과 같은 면" % (keys.replace("\n  ", " · "), " · LONG=Y" if w == 20 else "", want), s[0] == a[0] == 0 and
                      ends(s[1], w) == ends(a[1], w) == [((p,), (q,)) for p, q in want] and pairs(s[1], w) == pairs(a[1], w), (s[0], a[0], ends(s[1], w), ends(a[1], w), a[2][-300:]))
        for keys, want in ((["slave: { pid: 1 }", "master: { pid: 2 }", "exclude: [LID]"], ((1,), (2,))), (["slave: { pids: [1, 3] }", "master: { pid: 2 }"], ((1, 3), (2,))),
                           (["slave: { pid: 2 }", "master: { pids: [1, 3] }", "exclude: [LID]"], ((1, 3), (2,)))):
            s, a = run(keys), run(keys, True)
            check("X-9 ★%s — 단독 · assemble 이 짚은 쌍 하나" % " · ".join(keys), s[0] == a[0] == 0 and ends(s[1]) == ends(a[1]) == [want] and pairs(s[1]) == pairs(a[1]),
                  (s[0], a[0], ends(s[1]), ends(a[1]), a[2][-300:]))
        old = "*CONTACT_%s_SURFACE_TO_SURFACE_ID\n%10d%s\n%10d%10d%10d%10d\n\n\n*END"
        had = {"파트": deck().replace("*END", old % ("TIED", 5, "old", 1, 2, 3, 3)),
               "파트 세트": deck().replace("*END", "*SET_PART_LIST\n%10d\n%10d\n*SET_PART_LIST\n%10d\n%10d\n" % (7, 1, 8, 2) + old % ("TIED", 5, "old", 7, 8, 2, 2)),
               "세그먼트 세트": run(["slave: { pid: 1 }", "master: { pid: 2 }"])[1]}
        for name, body in had.items():
            s, a = run(["scope: all", "skip_existing: tied"], body=body), run(["scope: all", "skip_existing: tied"], True, body=body)
            n = lambda r: (r[1] or "").count("*CONTACT_") - body.count("*CONTACT_")
            check("X-10 ★skip_existing: tied — %s로 묶인 쌍 1 · 2 는 건너뛰고 둘만 만든다" % name, s[0] == a[0] == 0 and n(s) == n(a) == 2, (n(s), n(a), a[2][-300:]))
        body = deck().replace("*END", old % ("AUTOMATIC", 5, "old", 1, 2, 3, 3))
        s, a = run(["scope: all", "skip_existing: tied"], body=body), run(["scope: all", "skip_existing: tied"], True, body=body)
        check("X-10 묶는 접촉이 아니면 tied 는 건너뛰지 않는다 — 셋", s[0] == a[0] == 0 and (s[1].count("*CONTACT_"), a[1].count("*CONTACT_")) == (4, 4), (s[2][-200:], a[2][-200:]))
        check("X-6 detect 는 말하지 않는다", not note(run(["scope: all", "exclude: [LID]"])[2]) and not note(run(["exclude: [LID]"], True)[2]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%s — %d 항" % ("ALL PASS" if not FAILS else "FAIL %d" % len(FAILS), N[0]))
    for f in FAILS:
        print("  - " + f.replace("\n", " ⏎ "))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
