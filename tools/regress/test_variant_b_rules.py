#!/usr/bin/env python3
# δ6a 설계 「권고대로 모두」 의 물려주기 짓기(셸 COMPOSITE 차수 바꿈 · fillet 변환 옵션 · restack · merge · meshfix)를 보는 회귀 시험(2026-12-04)
"""변형 요소 물려주기 — δ6a 설계 「권고대로 모두」(사용자 결정 2026-12-04).

왜 이 시험이 있나.

  δ6a 물려주기 규칙은 뜻이 정해지지 않은 것을 rc 1 로 두었다. 사용자가 δ6a 설계 권고를 모두 받았다.
    B-1 셸 COMPOSITE 의 차수 바꿈(convert quad8 · tria6 · elform 올림 · 내림)은 같은 요소 — 층 카드(MID · THICK · B) 그대로 Card 1 의 절점만

무엇을 보나.
  B-1 ★quad8 — COMPOSITE 셸 둘(층 둘 · 셋)이 8 절점 Card 1(새 중간절점은 모서리 가운데 1e-9) · 층 줄 원문 그대로 · info --strict rc 0
      · elform 2 로 내리면 4 절점 · 층 줄 그대로 · tria6 — 삼각형 COMPOSITE 도 층 줄 그대로

usage: test_variant_b_rules.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-500:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=900, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


def read(path):
    return open(path, encoding="utf-8", errors="replace").read()


def node_line(nid, p):
    return "%8d%16.6f%16.6f%16.6f" % (nid, p[0], p[1], p[2])


def nodes_of(text):
    out, on = {}, False
    for l in text.split("\n"):
        if l.startswith("*"):
            on = l.split()[0].upper() == "*NODE"
            continue
        if on and l.strip() and not l.startswith("$"):
            out[int(l[:8])] = tuple(float(l[8 + 16 * k:24 + 16 * k]) for k in range(3))
    return out


def block(text, kw):
    rows, cur = [], None
    for l in text.split("\n"):
        if l.startswith("*"):
            cur = l.split()[0].upper()
            continue
        if cur == kw and l.strip() and not l.startswith("$"):
            rows.append(l.rstrip())
    return rows


PLY1 = "%10d%10.2f%10.2f%10s%10d%10.2f%10.2f" % (1, 0.25, 0.0, "", 1, 0.25, 90.0)
PLY2 = "%10d%10.2f%10.2f" % (1, 0.1, 45.0)


def deck_composite():
    pts = [(0, 0, 0), (2, 0, 0), (2, 2, 0), (0, 2, 0), (4, 0, 0), (4, 2, 0), (6, 0, 0)]
    return "\n".join(["*KEYWORD", "*NODE"] + [node_line(k + 1, p) for k, p in enumerate(pts)] + [
        "*PART", "comp", "%10d%10d%10d" % (1, 1, 1), "*PART", "tri", "%10d%10d%10d" % (2, 2, 1),
        "*SECTION_SHELL", "%10d%10d%10.1f%10d" % (1, 16, 1.0, 2), "%10.1f%10.1f%10.1f%10.1f" % (0.5, 0.5, 0.5, 0.5),
        "*SECTION_SHELL", "%10d%10d%10.1f%10d" % (2, 16, 1.0, 2), "%10.1f%10.1f%10.1f%10.1f" % (0.5, 0.5, 0.5, 0.5),
        "*MAT_ELASTIC", "%10d%10.2e%10.1f%10.2f" % (1, 7.8e-9, 210000.0, 0.3),
        "*ELEMENT_SHELL_COMPOSITE",
        "%8d%8d%8d%8d%8d%8d" % (1, 1, 1, 2, 3, 4), PLY1,
        "%8d%8d%8d%8d%8d%8d" % (2, 1, 2, 5, 6, 3), PLY1, PLY2,
        "%8d%8d%8d%8d%8d%8d" % (3, 2, 5, 7, 6, 6), PLY2,
        "*END", ""])


def comp_cards(rows):
    """COMPOSITE 블록 — Card 1(EID 와 절점) 뒤 층 줄들. 층 줄은 넷째 칸(10 칸 표)이 비었다."""
    out, cur = {}, None
    for r in rows:
        if r[30:40].strip() == "" and len(r) > 30 or (len(r) <= 30 and "." in r):
            if cur is not None:
                out[cur][1].append(r)
            continue
        f = [int(r[k:k + 8]) for k in range(0, len(r), 8)]
        cur = f[0]
        out[cur] = (f[2:], [])
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="variant_b_")
    try:
        write(os.path.join(d, "c.k"), deck_composite())
        print("[B-1] 셸 COMPOSITE 차수 바꿈")
        write(os.path.join(d, "q.yaml"), "base_model: c.k\noutput: q\noperations:\n  - type: quad8\n    target_pid: 1\n  - type: tria6\n    target_pid: 2\n")
        rc, out = run(binary, d, "assemble", "q.yaml")
        t = read(os.path.join(d, "q.k")) if rc == 0 else ""
        nn, cc = nodes_of(t), comp_cards(block(t, "*ELEMENT_SHELL_COMPOSITE"))
        check("B-1 rc 0(예전엔 「셸 COMPOSITE 의 차수를 바꿀 뜻이 정해지지 않았다」 rc 1)", rc == 0, out[-300:])
        mid_ok = True
        for eid in (1, 2):
            ns = cc.get(eid, ([], []))[0]
            if len(ns) != 8:
                mid_ok = False
                continue
            for k, (a, b) in enumerate(((0, 1), (1, 2), (2, 3), (3, 0))):
                m = nn[ns[4 + k]]
                mid_ok = mid_ok and all(abs(m[q] - (nn[ns[a]][q] + nn[ns[b]][q]) / 2) < 1e-9 for q in range(3))
        check("B-1 ★사각형 COMPOSITE 둘 — 8 절점 · 중간절점이 모서리 가운데(1e-9)", mid_ok, cc)
        check("B-1 ★층 줄 원문 그대로(요소 1: 한 줄 · 요소 2: 두 줄 · 삼각형 3: 한 줄)",
              cc.get(1, ([], []))[1] == [PLY1] and cc.get(2, ([], []))[1] == [PLY1, PLY2] and cc.get(3, ([], []))[1] == [PLY2], cc)
        check("B-1 ★삼각형 COMPOSITE(tria6) — 6 절점 칸", len([v for v in cc.get(3, ([], []))[0] if v]) == 6, cc.get(3))
        rc2, o2 = run(binary, d, "info", "q.k", "--strict")
        check("B-1 되읽기 info --strict rc 0", rc2 == 0, re.findall(r"\[ERROR\].*", o2)[:3])
        write(os.path.join(d, "dn.yaml"), "base_model: q.k\noutput: dn\noperations:\n  - type: elform\n    target_pid: 1\n    target_elform: 2\n")
        rc, out = run(binary, d, "assemble", "dn.yaml")
        cc = comp_cards(block(read(os.path.join(d, "dn.k")) if rc == 0 else "", "*ELEMENT_SHELL_COMPOSITE"))
        check("B-1 ★elform 2 내림 — 4 절점 · 층 줄 그대로", rc == 0 and len(cc.get(1, ([], []))[0]) == 4 and cc.get(2, ([], []))[1] == [PLY1, PLY2],
              (rc, cc, out[-200:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f[:500])
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
