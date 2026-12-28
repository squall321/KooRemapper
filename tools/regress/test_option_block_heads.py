#!/usr/bin/env python3
# 옵션이 붙은 *ELEMENT_SOLID_… 블록에 새 맨 카드를 섞지 않고, 카드가 다 떠난 블록의 키워드 줄을 남기지 않는지 잰다
"""**옵션 붙은 솔리드 블록의 머리 줄** (2026-12-23).

왜 이 시험이 있나 — 1차로 되돌린(elform 1 · disconnect full) `*ELEMENT_SOLID_H20` 덱에는 카드 없는 `*ELEMENT_SOLID_H20` 줄이 남았고, 그 덱을 다음
base_model 로 주면 refine · split · merge · restack 이 새 8 절점 카드를 그 줄 아래 적어 rc 1 「왕복 검증 실패」 였다. 한 줄 카드로 적은 변환 옵션 블록
(`*ELEMENT_SOLID_TET4TOTET10` · `_H8TOH20`)에는 다른 파트의 새 육면체가 섞여 그 옵션까지 받았다(rc 0).

usage: test_option_block_heads.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]
MAT = "material:\n  E: 1000\n  nu: 0.3\n"
CARD = "        material_card: |\n          *MAT_ELASTIC\n          %10d    1.0E-9    2000.0       0.3\n"
OPS = {
    "refine": "  - type: refine\n    target_pid: 1\n    ratio: 2\n",
    "split": "  - type: split\n    target_pid: 1\n    direction: z\n    divisions: 2\n",
    "merge": "  - type: merge\n    target_pid: 1\n    direction: z\n",
    "restack": "  - type: restack\n    target_pid: 1\n    direction: z\n    layers:\n      - thickness: 1.0\n" + CARD % 80 + "      - thickness: 1.0\n" + CARD % 81,
    "disconnect full": "  - type: disconnect\n    mode: full\n    target_pid: 1\n",
    "offset": "  - type: offset\n    source_pid: 1\n    offset_direction: +z\n    thickness: 1.0\n    num_layers: 1\n    connection_mode: tied\n    material_card: |\n"
              "      *MAT_ELASTIC\n              90    1.0E-9    2000.0       0.3\n",
}


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-112s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:700]))


def deck(before="", after="", tet=None, i10=False):
    """PID 1 — 육면체 2 x 2 x 2(한 줄 카드) · PID 2 — 떨어진 육면체 하나(tet 면 그 키워드 블록의 사면체 둘 · 한 줄 카드 · 맨 앞 블록)"""
    w = 10 if i10 else 8
    f = lambda *v: "".join(("%%%dd" % w) % x for x in v)
    pt = {}
    nid = lambda *p: pt.setdefault(p, len(pt) + 1)
    hexa = lambda x, y, z: [nid(x + a, y + b, z + c) for c in (0, 1) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]
    one = [f(4 * k + 2 * j + i + 1, 1, *hexa(i, j, k)) for k in range(2) for j in range(2) for i in range(2)]
    if tet and "TET4" in tet:
        a = [nid(9, 0, 0), nid(10, 0, 0), nid(9, 1, 0), nid(9, 0, 1), nid(10, 1, 1)]
        two = [f(11, 2, a[0], a[1], a[2], *[a[3]] * 5), f(12, 2, a[1], a[4], a[2], *[a[3]] * 5)]
    else:
        two = [f(11, 2, *hexa(9, 0, 0))]
    o = ["*KEYWORD" + (" I10=Y" if i10 else ""), "*NODE"] + [f(i) + "%16.4f%16.4f%16.4f" % p for p, i in pt.items()]
    if tet:
        o += [tet] + two + ["*ELEMENT_SOLID"] + one
    else:
        o += ([before] if before else []) + ["*ELEMENT_SOLID"] + one + two + ([after] if after else [])
    for p in (1, 2):
        o += ["*PART", "P%d" % p, "%10d%10d%10d" % (p, p, p), "*SECTION_SOLID", "%10d%10d" % (p, 1), "*MAT_ELASTIC", "%10d    1.0E-9    1000.0       0.3" % p]
    return "\n".join(o + ["*END"]) + "\n"


def solids(text):
    """{EID: (키워드, PID, 절점)} — 표준 폭의 한 줄 카드와 두 줄 꼴"""
    out, kw, head = {}, "", None
    for l in text.splitlines():
        if l[:1] == "*":
            kw, head = l.split()[0].rstrip("%+-"), None
        elif kw.startswith("*ELEMENT_SOLID") and l[:1] != "$" and l.strip():
            v = [int(l[i:i + 8]) for i in range(0, len(l.rstrip()), 8)]
            if head:
                out[head[0]] = (kw, head[1], v)
                head = None
            elif len(v) == 2:
                head = v
            else:
                out[v[0]] = (kw, v[1], v[2:])
    return out


def heads(text):
    """카드 없는 옵션 붙은 솔리드 줄(*ELEMENT_SOLID_…)"""
    L = [l for l in text.splitlines() if l[:1] != "$" and l.strip()]
    return [l for l, n in zip(L, L[1:] + ["*"]) if l.startswith("*ELEMENT_SOLID_") and n[:1] == "*"]


def view(text):
    """(솔리드 카드 · 솔리드 블록 말고 남은 줄) — 새 맨 블록이 어디에 열렸는지는 견주지 않는다"""
    rest, on = [], False
    for l in text.splitlines():
        if l[:1] == "*":
            on = l.startswith("*ELEMENT_SOLID")
        if not on:
            rest.append(l)
    return solids(text), rest


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="obh_")
    p = lambda n: os.path.join(d, n)

    def run(text, ops, out="o"):
        for x in os.listdir(d):
            if x.startswith("o"):
                os.remove(p(x))
        with open(p("in.k"), "w") as f:
            f.write(text)
        with open(p("c.yaml"), "w") as f:
            f.write("base_model: in.k\noutput: o\n" + MAT + "operations:\n" + ops)
        r = subprocess.run([b, "assemble", "c.yaml"], cwd=d, capture_output=True, text=True, timeout=120)
        return r.returncode, r.stdout + r.stderr, (open(p("o.k")).read() if os.path.exists(p("o.k")) else "")

    err = lambda r: "rc %d %s" % (r[0], " ".join(l for l in r[1].splitlines() if "ERROR" in l))
    try:
        # ── 1. 카드 없는 옵션 줄이 든 덱 — 그 줄이 없는 덱과 산출이 같다 ──
        plain = {i10: {op: run(deck(i10=i10), y) for op, y in OPS.items()} for i10 in (False, True)}
        for op, r in plain[False].items():
            check("바탕 — 옵션 줄이 없는 덱의 %s 는 rc 0 · 카드 없는 줄이 없다" % op, r[0] == 0 and r[2] and not heads(r[2]), err(r))
        for head in ("*ELEMENT_SOLID_H20", "*ELEMENT_SOLID_ORTHO", "*ELEMENT_SOLID_DOF", "*ELEMENT_SOLID_TET4TOTET10", "*ELEMENT_SOLID_H8TOH20", "*ELEMENT_SOLID_H27",
                     "*ELEMENT_SOLID_ORTHO_DOF", "*ELEMENT_SOLID_H20 %"):
            for op, y in OPS.items():
                for where in ("before", "after"):
                    r = run(deck(**{where: head}), y)
                    same = view(r[2]) == view(plain[False][op][2])
                    check("카드 없는 %s 줄이 솔리드 블록 %s — %s 의 솔리드 카드와 나머지 줄이 그 줄 없는 덱과 같다" % (head, "앞" if where == "before" else "뒤", op),
                          r[0] == 0 and r[2].count(head + "\n") == 1 and same, err(r))
        r = run(deck(before="*ELEMENT_SOLID_H20", i10=True), OPS["refine"])
        lines = lambda t: sorted(l for l in t.splitlines() if not l.startswith("*ELEMENT_SOLID"))
        check("I10 덱에서도 같다(refine)", r[0] == 0 and r[2] and lines(r[2]) == lines(plain[True]["refine"][2]) and "\n*ELEMENT_SOLID\n" in r[2], err(r))
        r = run(deck(before="*ELEMENT_SOLID_H20\n$ 사람이 쓴 줄"), OPS["refine"])
        check("사람이 쓴 카드 없는 줄과 주석은 그대로 둔다", r[0] == 0 and "*ELEMENT_SOLID_H20\n$ 사람이 쓴 줄\n" in r[2], err(r))

        # ── 2. 카드가 한 줄인 옵션 블록 — 다른 파트의 새 카드가 그 옵션을 받지 않는다 ──
        for tet in ("*ELEMENT_SOLID_TET4TOTET10", "*ELEMENT_SOLID_H8TOH20"):
            for op, y in OPS.items():
                r = run(deck(tet=tet), y)
                s = solids(r[2])
                new = {e: v for e, v in s.items() if e not in (11, 12)}
                check("%s 블록이 앞선 덱의 %s(PID 1) — 새 카드는 모두 맨 *ELEMENT_SOLID 에" % (tet, op),
                      r[0] == 0 and new and {v[0] for v in new.values()} == {"*ELEMENT_SOLID"} and s[11][0] == tet, "%s %s" % (err(r), sorted({(v[0], v[1]) for v in new.values()})))

        # ── 3. 카드가 모두 떠난 옵션 블록의 줄은 남지 않는다 ──
        h20 = run(deck(), "  - type: hex20\n")[2]
        note = h20.replace("*ELEMENT_SOLID_H20\n", "*ELEMENT_SOLID_H20\n$ 메모\n", 1)
        mixed = run(deck(), "  - type: hex20\n    target_pid: 1\n")[2]
        check("바탕 — hex20 은 *ELEMENT_SOLID_H20 블록을 낸다", "*ELEMENT_SOLID_H20\n" in h20 and "*ELEMENT_SOLID_H20\n" in mixed and "*ELEMENT_SOLID\n" in mixed)
        for tag, src, y in (("elform 1(모든 파트)", h20, "  - type: elform\n    target_elform: 1\n"), ("elform 1(PID 1 만 2차)", mixed, "  - type: elform\n    target_elform: 1\n    target_pid: 1\n"),
                            ("disconnect full", mixed, OPS["disconnect full"])):
            r = run(src, y)
            check("%s — 카드 없는 *ELEMENT_SOLID_H20 줄이 남지 않는다" % tag, r[0] == 0 and r[2] and "_H20" not in r[2] and not heads(r[2]), "%s %s" % (err(r), heads(r[2])))
            for op in ("refine", "split", "merge", "restack", "disconnect full"):
                if (tag, op) == ("disconnect full", "restack") or (tag == op):
                    continue   # 나눈 요소는 층을 이루지 않는다
                q = run(r[2], OPS[op])
                check("%s 로 되돌린 덱을 다음 base_model 로 — %s 가 rc 0" % (tag, op), q[0] == 0 and q[2] and not heads(q[2]), err(q))
        r = run(mixed.replace("*ELEMENT_SOLID_H20\n", "*ELEMENT_SOLID_H20\n$ 메모\n", 1), "  - type: elform\n    target_elform: 1\n    target_pid: 1\n")
        check("그 블록에 있던 주석은 남긴다", r[0] == 0 and "$ 메모\n" in r[2] and "_H20" not in r[2], err(r))
        down = "  - type: elform\n    target_elform: 1\n    target_pid: 1\n"
        i = mixed.index("\n*", mixed.index("*ELEMENT_SOLID_H20"))
        for tag, src in (("앞", mixed.replace("*ELEMENT_SOLID_H20\n", "*ELEMENT_SOLID_H20\n\n", 1)), ("끝", mixed[:i] + "\n  " + mixed[i:])):
            r = run(src, down)
            check("그 블록 %s의 빈 줄은 줄과 함께 뺀다(앞 블록의 빈 카드가 된다)" % tag, r[0] == 0 and r[2] == run(mixed, down)[2], err(r))
        r = run(mixed[:i] + "\n*TITLE\nT\n\n" + mixed[i + 1:], down)
        check("다른 블록의 빈 줄은 그대로다", r[0] == 0 and "*TITLE\nT\n\n" in r[2] and "_H20" not in r[2], err(r))
        amp = "\n&e      &p\n" + "\n".join(mixed[:i].split("\n")[-2:])
        r = run(mixed[:i] + amp + mixed[i:], down)
        check("읽지 못한 카드(EID · PID 가 정의 없는 매개변수)가 남는 블록은 키워드 줄도 남고 그 줄을 말한다", r[0] == 0 and "*ELEMENT_SOLID_H20" + amp + "\n*" in r[2] and "값을 정할 수 없다" in r[1], err(r))
        r = run((mixed[:i] + amp + mixed[i:]).replace("*NODE\n", "*PARAMETER\nI        e        99I        p         1\n*NODE\n", 1), down)
        e99 = solids(r[2]).get(99, ("없음", 0))
        check("값이 정해지는 매개변수로 적은 카드는 수로 적은 카드와 같이 내린다(2026-12-28)", r[0] == 0 and e99[0] == "*ELEMENT_SOLID" and "_H20" not in r[2] and not heads(r[2]), "%s %s" % (err(r), e99))
        r = run(deck().replace("*ELEMENT_SOLID\n", "*ELEMENT_SOLID-\n"), OPS["refine"])
        check("폭 접미사만 붙은 맨 블록에는 새 카드를 그대로 이어 적는다", r[0] == 0 and [l for l in r[2].splitlines() if l.startswith("*ELEMENT_SOLID")] == ["*ELEMENT_SOLID-"], err(r))
        r = run(h20, "  - type: elform\n    target_elform: 1\n    target_pid: 2\n")
        k = {v[0] for e, v in solids(r[2]).items() if e == 11}
        check("카드가 남는 블록의 줄은 그대로다(PID 2 만 내림)", r[0] == 0 and "*ELEMENT_SOLID_H20\n" in r[2] and k == {"*ELEMENT_SOLID"} and not heads(r[2]), "%s %s" % (err(r), k))
        for tet, y in (("*ELEMENT_SOLID_TET4TOTET10", "  - type: tet10\n    target_pid: 2\n"), ("*ELEMENT_SOLID_H8TOH20", "  - type: hex20\n    target_pid: 2\n")):
            r = run(deck(tet=tet), y)
            check("%s 카드를 모두 그 차수로 올리면 그 줄도 남지 않는다" % tet, r[0] == 0 and tet not in r[2] and r[2] and not heads(r[2]), "%s %s" % (err(r), heads(r[2])))
        with open(p("in.k"), "w") as f:
            f.write(note)
        with open(p("c.yaml"), "w") as f:
            f.write("model: in.k\noutput: o\ntarget_elform: 1\n")
        for x in os.listdir(d):
            if x.startswith("o"):
                os.remove(p(x))
        r = subprocess.run([b, "elform", "c.yaml"], cwd=d, capture_output=True, text=True, timeout=120)
        t = open(p("o.k")).read() if os.path.exists(p("o.k")) else ""
        check("단독 elform 도 같다", r.returncode == 0 and t and "_H20" not in t and not heads(t), r.stdout + r.stderr)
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
