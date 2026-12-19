#!/usr/bin/env python3
# strip 이 keywords 없이 flatten_includes: true 면 인클루드 닫힘을 펼친 한 덱을 거르지 않고 쓰는지(펼치기만) 보는 회귀 시험(12차 RD · PY B (나))
"""strip 펼치기만(2026-12-19 · 사용자 결정 PY 갈림길 B (나) — C++ 몫).

왜 이 시험이 있나.

  결정 원문 — 「다음 바이너리 판(이번 물결)에 「strip 이 flatten_includes: true 일 때 keywords 를 비워도 된다(펼치기만)」 를 C++ 갈래에 더하고,
  그 판이 서기 전에는 인클루드 덱 파생을 422 include_flatten_pending 으로 거절한다.」 플랫폼은 인클루드 덱을 파생할 때 이 꼴로 strip 을 불러
  펼친 한 덱을 얻는다. 예전 strip 은 keywords 가 비면 늘 rc 1(「'keywords' list is required」)이었다.

무엇을 보나(덱 — 주 덱 요소 · 파트 + 인클루드 둘(절점 · 재질)).
  F-1 ★keywords 없이 flatten_includes: true → rc 0 · 산출에 *INCLUDE 없음 · 절점 · 요소 · 재질이 다 든다 · 산출에 info --strict rc 0
  F-2 ★keywords: [] · keywords:(빈 값)도 같다(산출 바이트가 F-1 과 같다)
  F-3 keywords 도 flatten_includes 도 없다 → rc 1 · 「'keywords' list is required」(예전 그대로)
  F-4 ★인클루드 없는 덱의 펼치기만 → rc 0 · 산출이 입력과 줄마다 같다
  F-5 ★펼칠 수 없는 닫힘(못 찾은 인클루드)의 펼치기만 → rc 1 · 「flatten_includes:」 · 산출 없음(예전 글은 「keywords list is required」)
  F-6 keywords 와 flatten_includes 를 함께 → 펼친 덱에서 거른다(예전 그대로 — *NODE 가 빠진다)
  시작 판(8ebc61a9)에서 ★ 는 빨강.

usage: test_strip_flatten_only.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
HERE = os.path.dirname(os.path.abspath(__file__))
BLOCK = os.path.normpath(os.path.join(HERE, "..", "..", "examples", "indent", "small", "block.k"))


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def blk(L, name):
    i = next(k for k, l in enumerate(L) if l.startswith(name))
    j = next(k for k in range(i + 1, len(L)) if L[k].startswith("*"))
    return L[i:j]


def write(path, lines):
    with open(path, "w", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def run(binary, d, body):
    with open(os.path.join(d, "s.yaml"), "w") as f:
        f.write(body)
    out = os.path.join(d, "o.k")
    if os.path.exists(out):
        os.remove(out)
    p = subprocess.run([binary, "strip", "s.yaml"], cwd=d, capture_output=True, text=True, timeout=120, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr, (open(out, "rb").read() if os.path.exists(out) else None)


def count(text, kw):
    on, n = False, 0
    for l in text.split("\n"):
        if l.startswith("*"):
            on = l.split()[0].upper() == kw
            continue
        if on and l.strip() and not l.startswith("$"):
            n += 1
    return n


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="strip_flat_")
    try:
        L = open(BLOCK, encoding="utf-8").read().split("\n")
        node, elem, mat = blk(L, "*NODE"), blk(L, "*ELEMENT_SOLID"), blk(L, "*MAT_ELASTIC")
        rest = blk(L, "*SECTION_SOLID") + blk(L, "*PART")
        d = os.path.join(root, "inc")
        os.makedirs(d)
        write(os.path.join(d, "nodes.k"), ["*KEYWORD"] + node + ["*END"])
        write(os.path.join(d, "mat.k"), ["*KEYWORD"] + mat + ["*END"])
        write(os.path.join(d, "main.k"), ["*KEYWORD", "*INCLUDE", "nodes.k", "mat.k"] + elem + rest + ["*END"])
        n_nodes = sum(1 for l in node[1:] if l.strip() and not l.startswith("$"))
        n_elems = sum(1 for l in elem[1:] if l.strip() and not l.startswith("$"))
        base = "model: main.k\noutput: o.k\n"
        print("[F-1 펼치기만]")
        rc, out, b1 = run(binary, d, base + "flatten_includes: true\n")
        t = (b1 or b"").decode("utf-8", "replace")
        ok = rc == 0 and b1 is not None and "*INCLUDE" not in t.upper() and count(t, "*NODE") == n_nodes and \
            count(t, "*ELEMENT_SOLID") == n_elems and "*MAT_ELASTIC" in t
        check("F-1 ★keywords 없이 flatten_includes: true → rc 0 · *INCLUDE 없음 · 절점 %d · 요소 %d · 재질" % (n_nodes, n_elems), ok,
              (rc, out[-300:]))
        if b1 is not None:
            q = subprocess.run([binary, "info", "o.k", "--strict"], cwd=d, capture_output=True, text=True, timeout=120)
            check("F-1 산출에 info --strict rc 0", q.returncode == 0, (q.stdout + q.stderr)[-300:])
        print("[F-2 keywords: [] · 빈 값]")
        for label, extra in (("keywords: []", "keywords: []\n"), ("keywords:(빈 값)", "keywords:\n")):
            rc, out, b = run(binary, d, base + "flatten_includes: true\n" + extra)
            check("F-2 ★%s + flatten_includes: true → rc 0 · 산출이 F-1 과 같다" % label, rc == 0 and b is not None and b == b1, (rc, out[-300:]))
        print("[F-3 keywords · flatten_includes 둘 다 없음]")
        rc, out, b = run(binary, d, base)
        check("F-3 keywords 도 flatten_includes 도 없음 → rc 1 · 「'keywords' list is required」 · 산출 없음",
              rc == 1 and "'keywords' list is required" in out and b is None, (rc, out[-300:]))
        rc, out, b = run(binary, d, base + "flatten_includes: false\n")
        check("F-3 flatten_includes: false · keywords 없음 → rc 1(예전 그대로)", rc == 1 and "'keywords' list is required" in out and b is None,
              (rc, out[-300:]))
        print("[F-4 인클루드 없는 덱]")
        d2 = os.path.join(root, "plain")
        os.makedirs(d2)
        shutil.copy(BLOCK, os.path.join(d2, "main.k"))
        rc, out, b = run(binary, d2, base + "flatten_includes: true\n")
        check("F-4 ★인클루드 없는 덱의 펼치기만 → rc 0 · 산출이 입력과 줄마다 같다(strip 은 끝 줄에 개행을 붙인다)",
              rc == 0 and b is not None and b.decode("utf-8").split("\n")[:-1] == open(BLOCK, encoding="utf-8").read().rstrip("\n").split("\n"),
              (rc, out[-300:]))
        print("[F-5 펼칠 수 없는 닫힘]")
        d3 = os.path.join(root, "missing")
        os.makedirs(d3)
        write(os.path.join(d3, "main.k"), ["*KEYWORD", "*INCLUDE", "nowhere.k"] + elem + rest + ["*END"])
        rc, out, b = run(binary, d3, base + "flatten_includes: true\n")
        check("F-5 못 찾은 인클루드의 펼치기만 → rc 1 · 「flatten_includes:」 · 산출 없음", rc == 1 and "flatten_includes:" in out and b is None,
              (rc, out[-300:]))
        print("[F-6 keywords + flatten_includes]")
        rc, out, b = run(binary, d, base + "flatten_includes: true\nkeywords: [\"*NODE\"]\n")
        t = (b or b"").decode("utf-8", "replace")
        check("F-6 keywords [*NODE] + flatten_includes: true → rc 0 · 펼친 덱에서 *NODE 가 빠진다 · 요소는 남는다",
              rc == 0 and b is not None and count(t, "*NODE") == 0 and count(t, "*ELEMENT_SOLID") == n_elems and "*INCLUDE" not in t.upper(),
              (rc, out[-300:]))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f[:400])
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
