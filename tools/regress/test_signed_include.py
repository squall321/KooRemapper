#!/usr/bin/env python3
# `*INCLUDE` 이름 뒤의 `+` · `-` (끌어온 파일의 칸 폭)를 인클루드를 읽는 op 이 다 맞게 읽는지 — 띄어 쓴 꼴 · 붙여 쓴 꼴
"""**`*INCLUDE +` · `*INCLUDE -`** (2026-12-23).

왜 이 시험이 있나.

  Vol_I 19349-19351 — `*INCLUDE` 이름 끝의 `+` 는 그 파일의 카드가 모두 LONG(20 칸), `-` 는 모두 표준(8 칸)이라는 뜻이다. 예전 도구는
    · 띄어 쓴 꼴(`*INCLUDE -`)을 주 덱 폭으로 읽었다 — LONG 주 덱의 `cleanup-nodes` 가 인클루드의 요소가 쓰는 절점을 고아로 보아 지웠고
      (rc 0 · 27 개 가운데 23 개), `info --strict` 는 성한 덱에 거짓 미정의를, 망가진 덱에 「참조 무결성 OK」 를 말했다
    · 붙여 쓴 꼴(`*INCLUDE-`)은 따라가지 않아 「오프셋 · 변환을 모른다」 는 엉뚱한 까닭으로 거절했다
  이제 닫힘(`include_closure`)이 부호를 알고 그 파일의 키워드 줄마다 폭을 달아 담는다. 여러 폭을 한 파일로 펼쳐 쓰는 길은 예전처럼 거절한다.

  신탁은 같은 메시를 한 폭으로 쓴 한 파일 덱이다.

usage: test_signed_include.py <KooRemapper 바이너리>
"""
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]
KW = {8: "*KEYWORD", 10: "*KEYWORD I10=Y", 20: "*KEYWORD LONG=Y"}
B = 12345000            # 번호를 크게 — 폭을 틀리면 칸 경계를 넘는다
CORNER = [(a, b, c) for c in (0, 1) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:500]))


def row(w, *v):
    return "".join("%*s" % (w, x) for x in v)


def nid(x, y, z):
    return B + 1 + x + 3 * y + 9 * z


def nodes(w, zs=(0, 1, 2), orphan=True):
    # 좌표는 음수로 — 8 자리 번호와 붙어 폭을 틀리면 공백으로 갈라 읽어도 안 맞는다
    fmt = 20 if w == 20 else 16
    L = [row(w, nid(x, y, z)) + "".join("%*.9e" % (fmt, c - 3.0) for c in (x, y, z)) for z in zs for y in range(3) for x in range(3)]
    return L + ([row(w, B + 900) + "".join("%*.9e" % (fmt, -9.0) for _ in range(3))] if orphan else [])


def solids(w, bad=None):
    L = []
    for k, (z, y, x) in enumerate(itertools.product(range(2), repeat=3)):
        n = [nid(x + a, y + b, z + c) for a, b, c in CORNER]
        if bad and k == 7:
            n[0] = bad
        L.append(row(w, B + 1 + k, 1, *n))
    return L


def cards(w):
    c = 20 if w == 20 else 10
    return ["*PART", "p1", row(c, 1, 1, 1), "*SECTION_SOLID", row(c, 1, 1), "*MAT_ELASTIC", row(c, 1, "7.85e-9", "210000.0", "0.3")]


def put(d, name, lines):
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, name), "w", newline="\n", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300)
    return p.returncode, re.sub(r"\x1b\[[0-9;]*m", "", p.stdout.decode("utf-8", "replace"))


def kv(out, key):
    m = re.search(r"^%s:\s+(\S+)" % re.escape(key), out, re.M)
    return m.group(1) if m else None


def first_ints(path, kw, w):
    """그 블록(이름이 kw 로 시작)의 데이터 줄 첫 칸"""
    ids, on = [], False
    for l in open(path, encoding="utf-8").read().splitlines():
        if l.startswith("*"):
            on = l.split()[0] == kw
        elif on and l.strip() and not l.startswith("$"):
            ids.append(int(l[:w]))
    return ids


def errors(out):
    return " ".join(l for l in out.splitlines() if "ERROR" in l)[:400]


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="sgi_")
    num = itertools.count()
    here = lambda: os.path.join(root, "%03d" % next(num))
    form = {"띄어 쓴": "*INCLUDE %s", "붙여 쓴": "*INCLUDE%s"}
    combos = [(8, "+", 20), (10, "+", 20), (20, "-", 8), (10, "-", 8)]
    try:
        print("[A info --strict — 성한 덱은 rc 0 · 요소가 없는 절점을 가리키면 rc 1]")
        for (mw, sign, iw), (tag, card) in itertools.product(combos, form.items()):
            res = []
            for bad in (None, B + 999):
                d = here()
                put(d, "inc.k", ["*ELEMENT_SOLID"] + solids(iw, bad))
                put(d, "m.k", [KW[mw], "*NODE"] + nodes(mw) + cards(mw) + [card % sign, "inc.k", "*END"])
                rc, out = run(binary, d, "info", "m.k", "--strict")
                res.append((rc, "참조 무결성 OK" in out and "단정할 수 없" not in out, kv(out, "Elements"),
                            "없는 노드를 가리키는 요소 1" in out))
            check("A 주 덱 %d 칸 · %s `%s` — 성한 덱 (rc 0 · 무결성 OK · 요소 8) · 나쁜 덱 (rc 1 · 요소 1 개를 짚는다)" % (mw, tag, card % sign),
                  res[0][:3] == (0, True, "8") and res[1][0] == 1 and res[1][3], res)

        print("[B cleanup-nodes — 인클루드의 요소가 쓰는 절점을 지우지 않는다]")
        used = sorted(nid(x, y, z) for x, y, z in itertools.product(range(3), repeat=3))
        for (mw, sign, iw), (tag, card) in itertools.product(combos, form.items()):
            d = here()
            put(d, "inc.k", ["*ELEMENT_SOLID"] + solids(iw))
            put(d, "m.k", [KW[mw], "*NODE"] + nodes(mw) + cards(mw) + [card % sign, "inc.k", "*END"])
            put(d, "c.yaml", ["model: m.k", "output: c.k", "mode: safe"])
            rc, out = run(binary, d, "cleanup-nodes", "c.yaml")
            left = sorted(first_ints(os.path.join(d, "c.k"), "*NODE", mw)) if os.path.exists(os.path.join(d, "c.k")) else []
            check("B 주 덱 %d 칸 · %s `%s` — rc 0 · 고아 하나만 지우고 쓰이는 27 개는 남는다" % (mw, tag, card % sign),
                  rc == 0 and left == used, (rc, len(left), errors(out)))

        for mw, sign, iw in combos:
            d = here()
            put(d, "inc.k", ["*NODE"] + nodes(iw))
            put(d, "m.k", [KW[mw], "*NODE", row(mw, 1) + "".join("%*.6f" % (20 if mw == 20 else 16, v) for v in (0, 0, 0)), "*ELEMENT_SOLID"] +
                solids(mw) + cards(mw) + ["*INCLUDE %s" % sign, "inc.k", "*END"])
            put(d, "c.yaml", ["model: m.k", "output: c.k", "mode: safe", "report: r.json"])
            rc, out = run(binary, d, "cleanup-nodes", "c.yaml")
            r = json.load(open(os.path.join(d, "r.json"), encoding="utf-8")) if os.path.exists(os.path.join(d, "r.json")) else {}
            check("B 주 덱 %d 칸 · `*INCLUDE %s` 에 절점 — 지운 뒤의 상자에도 인클루드 절점이 든다(-9 ~ 0)" % (mw, sign),
                  rc == 0 and [r.get(k, {}).get("min") for k in ("bbox_before", "bbox_after")] == [[-9.0] * 3] * 2, (rc, r.get("bbox_before"), r.get("bbox_after"), errors(out)))

        print("[C 한 파일로 펼쳐 쓰는 길 — 붙여 쓴 꼴도 폭 때문이라고 말하고 거절한다]")
        for tag, card in form.items():
            d = here()
            put(d, "inc.k", ["*ELEMENT_SOLID"] + solids(20))
            put(d, "m.k", [KW[8], "*NODE"] + nodes(8) + cards(8) + [card % "+", "inc.k", "*END"])
            put(d, "a.yaml", ["base_model: m.k", "output: a", "flatten_includes: true", "operations:", "  - type: refine", "    target_pid: 1"])
            rc, out = run(binary, d, "assemble", "a.yaml")
            check("C-1 assemble flatten_includes · %s 꼴 — rc 1 · 「칸 폭을 바꾼다」 · 산출 없음" % tag,
                  rc == 1 and "칸 폭을 바꾼다" in errors(out) and not os.path.exists(os.path.join(d, "a.k")), (rc, errors(out)))
            put(d, "e.yaml", ["model: m.k", "output: e.k", "parts: [1]"])
            rc, out = run(binary, d, "extract-parts", "e.yaml")
            check("C-2 extract-parts · %s 꼴 — rc 1 · 「칸 폭을 바꾼다」 · 산출 없음" % tag,
                  rc == 1 and "칸 폭을 바꾼다" in out and not os.path.exists(os.path.join(d, "e.k")), (rc, errors(out)))

        print("[D assemble — 인클루드의 절점 자리와 번호를 그 폭으로 읽는다]")
        for (mw, sign, iw), (tag, card) in itertools.product(((8, "+", 20), (10, "-", 8)), form.items()):   # LONG 주 덱은 요소를 더하는 op 이 받지 않는다
            d, one = here(), here()
            op = ["base_model: m.k", "output: a", "operations:", "  - type: split", "    target_pid: 1", "    direction: z", "    factor: 2"]
            body = ["*ELEMENT_SOLID"] + solids(mw) + cards(mw)
            put(d, "inc.k", ["*NODE"] + nodes(iw))
            put(d, "m.k", [KW[mw]] + body + [card % sign, "inc.k", "*END"])
            put(one, "m.k", [KW[mw], "*NODE"] + nodes(mw) + body + ["*END"])
            got = []
            for dd in (d, one):
                put(dd, "a.yaml", op)
                rc, out = run(binary, dd, "assemble", "a.yaml")
                ok = rc == 0 and os.path.exists(os.path.join(dd, "a.k"))
                p = os.path.join(dd, "a.k")
                got.append((rc, sorted(first_ints(p, "*NODE", mw)) if ok else [], first_ints(p, "*ELEMENT_SOLID", mw) if ok else [], out))
            old = set(used) | {B + 900}
            check("D 주 덱 %d 칸 · %s `%s` 에 절점 — split 이 한 파일 덱과 같은 새 절점 · 요소를 낸다 · 「단정하지 못한다」 없음" % (mw, tag, card % sign),
                  got[0][0] == got[1][0] == 0 and got[0][1] == [n for n in got[1][1] if n not in old] and got[0][1] and
                  got[0][2] == got[1][2] and "단정하지" not in got[0][3], [(g[0], len(g[1]), len(g[2]), errors(g[3])) for g in got])

        for mw, sign, iw, head in ((8, "+", 20, []), (8, "+", 20, [KW[20]]), (10, "-", 8, [KW[20]])):
            d = here()
            shift = lambda rows: [l[:iw].replace("12345", "22345") + l[iw:] for l in rows]
            put(d, "inc.k", head + ["*NODE"] + shift(nodes(iw)) + ["*ELEMENT_SOLID"] +
                [row(iw, B + 10000001 + k, 2, *[nid(x + a, y + b, z + c) + 10000000 for a, b, c in CORNER])
                 for k, (z, y, x) in enumerate(itertools.product(range(2), repeat=3))])
            put(d, "m.k", [KW[mw], "*NODE"] + nodes(mw) + ["*ELEMENT_SOLID"] + solids(mw) + cards(mw) + ["*INCLUDE %s" % sign, "inc.k", "*END"])
            put(d, "a.yaml", op)
            rc, out = run(binary, d, "assemble", "a.yaml")
            p = os.path.join(d, "a.k")
            new = [i for kw in ("*NODE", "*ELEMENT_SOLID") for i in first_ints(p, kw, mw) if i not in old and i > B + 8] if rc == 0 else []
            low = {"*NODE": B + 10000900, "*ELEMENT_SOLID": B + 10000008}
            check("D 주 덱 %d 칸 · `*INCLUDE %s` 의 요소 · 절점 번호 위로 새 번호를 낸다%s — 「단정하지 못한다」 없음" % (mw, sign, "(그 파일에 제 `*KEYWORD LONG=Y`)" if head else ""),
                  rc == 0 and new and "단정하지" not in out and
                  all(i > low[kw] for kw in low for i in first_ints(p, kw, mw) if i not in old and i > B + 8), (rc, sorted(new)[:4], errors(out)))

        print("[E 중첩 · 그 파일 안의 접미사 · 다음 인클루드]")
        d = here()
        put(d, "deep.k", ["*ELEMENT_SOLID"] + solids(20))
        put(d, "mid.k", ["*INCLUDE", "deep.k"])
        put(d, "m.k", [KW[8], "*NODE"] + nodes(8) + cards(8) + ["*INCLUDE+", "mid.k", "*END"])
        rc, out = run(binary, d, "info", "m.k", "--strict")
        check("E-1 `*INCLUDE+` 가 끌어온 파일이 다시 끌어온 파일도 LONG 이다 — rc 0 · 요소 8", rc == 0 and kv(out, "Elements") == "8", out[-400:])
        d = here()
        put(d, "inc.k", ["*NODE -"] + nodes(8) + ["*ELEMENT_SOLID"] + solids(20))
        put(d, "m.k", [KW[8]] + cards(8) + ["*INCLUDE +", "inc.k", "*END"])
        rc, out = run(binary, d, "info", "m.k", "--strict")
        check("E-2 `+` 파일 안의 `*NODE -` 는 표준 폭이다(제 접미사가 이긴다) — rc 0 · 절점 28 · 요소 8",
              rc == 0 and kv(out, "Nodes") == "28" and kv(out, "Elements") == "8", out[-400:])
        d = here()
        put(d, "n.k", ["*NODE"] + nodes(20))
        put(d, "e.k", ["*ELEMENT_SOLID"] + solids(8))
        put(d, "m.k", [KW[8], "*INCLUDE+", "n.k", "*INCLUDE", "e.k"] + cards(8) + ["*END"])
        rc, out = run(binary, d, "info", "m.k", "--strict")
        check("E-3 부호는 그 카드의 파일에만 먹는다(다음 `*INCLUDE` 는 주 덱 폭) — rc 0 · 절점 28 · 요소 8",
              rc == 0 and kv(out, "Nodes") == "28" and kv(out, "Elements") == "8", out[-400:])
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d  (OK %d)" % (len(FAILS), N[0] - len(FAILS)))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % N[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
