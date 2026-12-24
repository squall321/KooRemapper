#!/usr/bin/env python3
# 앞 단계가 옵션을 떼거나 차수를 내린 요소를 뒤 단계가 옛 옵션 · 옛 차수로 되읽지 않는지 — 한 번에 돌린 덱과 단계마다 나눠 돌린 덱을 견준다
"""**앞 단계가 바꾼 요소를 뒤 단계가 원문대로 읽지 않는다** (2026-12-24 적대적 검토).

disconnect full 은 옵션 카드(`_H20` · `_H8TOH20` …)를 맨 카드로 다시 적는다. 같은 assemble 의 split · fillet 이 덱의 원문을 보고 버린 옵션을 자식에게
되살려, `_H20` 은 rc 1, 변환 옵션은 PERI 48 아래 `*ELEMENT_SOLID_H8TOH20` 이 나갔다(rc 0). `elform 1` 로 내린 파트를 다시 `elform 23` 으로 올리면 섹션만
23 이고 카드는 8 절점이었다(rc 0).

usage: test_chain_dropped_options.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]
FULL = "  - type: disconnect\n    target_pid: 1\n    mode: full\n"
SPLIT = "  - type: split\n    target_pid: 1\n    divisions: 2\n    direction: z\n"
FILLET = "  - type: fillet\n    target_pid: 1\n    radius: 0.2\n    smooth_iter: 2\n    fix_jacobian: true\n    pid_refs: warn\n"
ELFORM = "  - type: elform\n    target_pid: 1\n    target_elform: %d\n"
SWAP = "  - type: matswap\n    bundle: b.k\n    pids: [1]\n"
BUNDLE = """*KEYWORD
*PARAMETER
I MID              1
I SECID            1
*PART
rubber
         1&SECID    &MID
*SECTION_SOLID
&SECID            13
*MAT_ELASTIC
&MID       1.0E-9    1000.0       0.3
*END
"""


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-112s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:700]))


def deck(kind, bent=False):
    """PID 2 — 맨 육면체 하나(앞 블록) · PID 1 — 2 x 2 x 2 를 kind 블록에. bent 면 가운데 절점을 밀어 야코비안이 음수인 요소를 만든다"""
    pt = {}
    nid = lambda *p: pt.setdefault(p, len(pt) + 1)
    hexa = lambda x, y, z: [nid(x + a, y + b, z + c) for c in (0, 1) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]
    f = lambda *v: "".join("%8d" % x for x in v)
    far = f(1, 2, *hexa(-9, 0, 0))
    own = [(2 + n, hexa(i, j, k)) for n, (i, j, k) in enumerate((i, j, k) for k in (0, 1) for j in (0, 1) for i in (0, 1))]
    pos = {i: p for p, i in pt.items()}
    if bent:
        pos[pt[(1, 1, 1)]] = (1.75, 1.75, 1.75)
    cards = []
    edges = ((0, 1), (1, 2), (2, 3), (3, 0), (0, 4), (1, 5), (2, 6), (3, 7), (4, 5), (5, 6), (6, 7), (7, 4))
    mids = {}
    for e, c in own:
        if kind == "*ELEMENT_SOLID_H20":
            n = list(c)
            for a, b in edges:
                key = tuple(sorted((c[a], c[b])))
                if key not in mids:
                    mids[key] = len(pos) + 1
                    pos[mids[key]] = tuple((u + v) / 2 for u, v in zip(pos[key[0]], pos[key[1]]))
                n.append(mids[key])
            cards += [f(e, 1), f(*n[:10]), f(*n[10:])]
        elif "ORTHO" in kind:
            cards += [f(e, 1), f(*c), "%16.4f%16.4f%16.4f" % (1, 0, 0), "%16.4f%16.4f%16.4f" % (0, 1, 0)]
        else:
            cards.append(f(e, 1, *c))
    o = ["*KEYWORD", "*NODE"] + [f(i) + "%16.8f%16.8f%16.8f" % p for i, p in sorted(pos.items())] + ["*ELEMENT_SOLID", far, kind] + cards
    for p, ef in ((2, 1), (1, 24 if "H27" in kind else 23 if "20" in kind else 1)):
        o += ["*PART", "p%d" % p, "%10d%10d%10d" % (p, p, p), "*SECTION_SOLID", "%10d%10d" % (p, ef), "*MAT_ELASTIC", "%10d%10s%10.1f%10.1f" % (p, "7.85e-09", 1000.0 * p, 0.3)]
    return "\n".join(o + ["*END"]) + "\n"


def cards(text):
    """솔리드 카드 묶음(키워드 · 그 아래 줄들)과 섹션 줄 — 주석을 뺀다"""
    out, kw = {}, ""
    for l in text.splitlines():
        if l[:1] == "*":
            kw = l.split()[0]
            if kw.startswith("*ELEMENT_SOLID"):
                out.setdefault(kw, [])
        elif l[:1] != "$" and l.strip() and (kw.startswith("*ELEMENT_SOLID") or kw.startswith("*SECTION")):
            out.setdefault(kw, []).append(l.rstrip())
    return {k: sorted(v) for k, v in out.items() if v or k != "*ELEMENT_SOLID"}


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="cdo_")

    def run(text, ops):
        for x in os.listdir(d):
            if x.startswith("o"):
                os.remove(os.path.join(d, x))
        for n, t in (("in.k", text), ("b.k", BUNDLE), ("c.yaml", "base_model: in.k\noutput: o\noperations:\n" + ops)):
            open(os.path.join(d, n), "w", encoding="utf-8").write(t)
        r = subprocess.run([b, "assemble", "c.yaml"], cwd=d, capture_output=True, text=True, timeout=120, encoding="utf-8", errors="replace")
        o = os.path.join(d, "o.k")
        return r.returncode, r.stdout + r.stderr, open(o, encoding="utf-8").read() if os.path.exists(o) else ""

    err = lambda r: "rc %d %s" % (r[0], " ".join(l for l in r[1].splitlines() if "ERROR" in l))
    try:
        for kind in ("*ELEMENT_SOLID_H20", "*ELEMENT_SOLID_H8TOH20", "*ELEMENT_SOLID_H8TOH27", "*ELEMENT_SOLID_ORTHO_H8TOH20", "*ELEMENT_SOLID_ORTHO"):
            for name, op, bent in (("split", SPLIT, False), ("fillet", FILLET, True)):
                if kind == "*ELEMENT_SOLID_ORTHO" and name == "fillet":
                    continue   # 옵션을 지킨 채 절점만 나눈 요소 — fillet 이 단계를 나누라고 멈춘다(사용자 결정 12-22 · test_chain_after_disconnect)
                src = deck(kind, bent)
                one, first = run(src, FULL + op), run(src, FULL)
                two = run(first[2], op)
                if name == "fillet":
                    check("바탕 — %s 의 fillet 이 사면체로 쪼갠다" % kind, two[0] == 0 and cards(two[2]) != cards(first[2]), err(two))
                check("%s — disconnect full 다음 %s 를 한 번에 돌린 솔리드 카드 · 섹션이 나눠 돌린 덱과 같다" % (kind, name),
                      one[0] == 0 and two[0] == 0 and cards(one[2]) == cards(two[2]), "%s / %s\n%s\n%s" % (err(one), err(two), sorted(cards(one[2])), sorted(cards(two[2]))))

        src = deck("*ELEMENT_SOLID_H20")
        for name, mid in (("바로", ""), ("matswap 을 거쳐", SWAP)):
            r = run(src, ELFORM % 1 + mid + ELFORM % 23)
            check("elform 1 로 내린 파트를 %s elform 23 — rc 1 · 산출 없음 · 앞 단계와 나누는 길을 말한다" % name,
                  r[0] == 1 and not r[2] and "elform" in err(r) and "둘로 나눠" in r[1], err(r))
        r = run(src, ELFORM % 1 + ELFORM % 2)
        check("내린 뒤 다른 1차 ELFORM 은 전처럼 앞 단계를 말하며 멈추거나 그 섹션을 쓴다", (r[0] == 1 and "둘로 나눠" in r[1]) or (r[0] == 0 and "_H20" not in r[2]), err(r))
        r = run(deck("*ELEMENT_SOLID"), "  - type: hex20\n    target_pid: 1\n" + ELFORM % 23)
        check("올린 뒤 같은 차수의 elform 23 은 막지 않는다", r[0] == 0 and "*ELEMENT_SOLID_H20" in r[2], err(r))

        # 앞 블록을 20 절점으로 올리고 뒤 `_H20` 블록을 모두 내리면 그 키워드 줄이 카드 없이 남았다
        r = run(src, "  - type: hex20\n    target_pid: 2\n" + ELFORM % 1)
        c = cards(r[2])
        check("hex20 뒤에 다른 _H20 파트를 내려도 카드 없는 *ELEMENT_SOLID_H20 줄이 남지 않는다", r[0] == 0 and r[2].count("*ELEMENT_SOLID_H20") == 1 and len(c["*ELEMENT_SOLID_H20"]) == 3, "%s %s" % (err(r), r[2].count("*ELEMENT_SOLID_H20")))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    if FAILS:
        print("\nFAIL %d / %d 항" % (len(FAILS), N[0]))
        for f in FAILS:
            print(" -", f)
        return 1
    print("\nALL PASS — %d 항" % N[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
