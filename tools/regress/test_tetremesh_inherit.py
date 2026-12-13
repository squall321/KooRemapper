#!/usr/bin/env python3
# tetremesh 가 옵션 변형 사면체(_ORTHO · _TET4TOTET10 …)를 다시 나눌 때 부모가 모두 같은 키워드 · 덧카드면 물려주고 섞였으면 rc 1 인지 보는 회귀 시험(δ7b)
"""tetremesh 물려주기 (2026-12-04 · δ7b · δ6a 설계 「권고대로」 — restack · merge · tetremesh · meshfix 는 부모가 모두 같은 키워드 · 덧카드일 때만).

왜 이 시험이 있나.

  D17(2026-12-04)부터 리더가 옵션 변형 요소(`*ELEMENT_SOLID_ORTHO` · `_DOF` · `_TET4TOTET10` …)를 메시에 담는다. tetremesh 는 그런 사면체가
  패치에 들어 새 사면체로 바뀌면 덧카드를 물려줄 규칙이 없어 늘 rc 1 이었다. 사용자 결정 「권고대로」 — 패치의 부모 사면체가 모두 같은
  키워드 · 덧카드(ORTHO 의 A · D 줄 · DOF 의 NS 줄 · 칸 폭까지)면 새 사면체가 그 키워드 · 덧카드를 그대로 받고, 섞였으면(맨 요소와 변형 ·
  덧카드가 다른 변형) 지금처럼 rc 1 이다.

무엇을 보나(흔든 Kuhn 4³ — 사면체 384 · localimprove · node 고리).
  V-1  모든 사면체가 같은 A · D 의 `*ELEMENT_SOLID_ORTHO` — rc 0 · 사면체가 모두 그 블록에(맨 `*ELEMENT_SOLID` 없음) · 요소마다 A · D 줄
       그대로 · 패치가 실제로 바뀌었다 · `info --strict` 로 다시 읽힌다.
  V-2  모든 사면체가 `*ELEMENT_SOLID_TET4TOTET10`(덧카드 없음) — rc 0 · 사면체가 모두 그 블록에.
  V-3  맨 사면체와 `_ORTHO` 가 칸마다 섞인 덱 — rc 1 · 「섞여」 · 산출 없음.
  V-4  A · D 가 다른 `_ORTHO` 둘이 섞인 덱 — rc 1 · 「섞여」 · 산출 없음.

usage: test_tetremesh_inherit.py <KooRemapper 바이너리>
"""
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, OKS = [], []
A_X = "%16.6f%16.6f%16.6f" % (1.0, 0.0, 0.0)
D_Y = "%16.6f%16.6f%16.6f" % (0.0, 1.0, 0.0)
A_Z = "%16.6f%16.6f%16.6f" % (0.0, 0.0, 1.0)


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, cwd, *args):
    p = subprocess.run([binary, *args], cwd=cwd, capture_output=True, text=True, timeout=600,
                       encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def kuhn_cards(n=4, jiggle=0.45, seed=5):
    """흔든 Kuhn n³ — (절점 줄, [(EID, 절점 넷)]). 안쪽 절점만 칸 크기의 jiggle 몫까지 흔든다."""
    def nid(i, j, k):
        return 1 + i + (n + 1) * (j + (n + 1) * k)
    rnd = random.Random(seed)
    nodes = []
    for k in range(n + 1):
        for j in range(n + 1):
            for i in range(n + 1):
                p = [float(i), float(j), float(k)]
                if 0 < i < n and 0 < j < n and 0 < k < n and rnd.random() < 0.6:
                    p = [c + rnd.uniform(-jiggle, jiggle) for c in p]
                nodes.append("%8d%16.9e%16.9e%16.9e" % (nid(i, j, k), *p))
    tets, e = [], 0
    for k in range(n):
        for j in range(n):
            for i in range(n):
                for a, b in ((1, 2), (2, 1), (1, 3), (3, 1), (2, 3), (3, 2)):
                    p, seq = [0, 0, 0], [nid(i, j, k)]
                    for ax in (a, b, 6 - a - b):
                        p[ax - 1] += 1
                        seq.append(nid(i + p[0], j + p[1], k + p[2]))
                    n0, n1, n2, n3 = seq
                    if (a, b) in ((2, 1), (1, 3), (3, 2)):
                        n1, n2 = n2, n1
                    e += 1
                    tets.append((e, (n0, n1, n2, n3)))
    return nodes, tets


def deck(path, kind):
    """kind(EID) → None(맨 *ELEMENT_SOLID) · ("ORTHO", A, D) · ("TET4TOTET10",) 로 블록을 가른 덱."""
    nodes, tets = kuhn_cards()
    blocks = {}
    for eid, t in tets:
        blocks.setdefault(kind(eid), []).append((eid, t))
    L = ["*KEYWORD", "*NODE"] + nodes
    for key, items in blocks.items():
        if key is None:
            L.append("*ELEMENT_SOLID")
            L += ["%8d%8d" % (eid, 1) + "".join("%8d" % v for v in t + (t[3],) * 4) for eid, t in items]
        elif key[0] == "ORTHO":
            L.append("*ELEMENT_SOLID_ORTHO")
            for eid, t in items:
                L += ["%8d%8d" % (eid, 1), "".join("%8d" % v for v in t + (t[3],) * 4), key[1], key[2]]
        else:
            L.append("*ELEMENT_SOLID_TET4TOTET10")
            for eid, t in items:
                L += ["%8d%8d" % (eid, 1), "".join("%8d" % v for v in t + (t[3],) * 4)]
    L += ["*PART", "box", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SOLID", "%10d%10d" % (1, 10),
          "*MAT_ELASTIC", "%10d%10s%10s%10s" % (1, "7.8E-09", "2.1E+05", "0.3"), "*END"]
    open(path, "w").write("\n".join(L) + "\n")


def blocks_of(path):
    """키워드 → 데이터 줄 목록(주석 · 빈 줄 뺌)."""
    out, kw = {}, None
    for line in open(path, encoding="utf-8", errors="replace").read().split("\n"):
        if line.startswith("*"):
            kw = line.split()[0].upper()
            out.setdefault(kw, [])
            continue
        if kw and line.strip() and not line.startswith("$"):
            out[kw].append(line.rstrip())
    return out


def removed(out):
    m = re.search(r"Elements removed:\s+(\d+)", out)
    return int(m.group(1)) if m else -1


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="tetremesh_inherit_")
    yaml = "model: %s\noutput: %s\nbackend: localimprove\nring_mode: node\n"
    try:
        print("V-1  모든 사면체가 같은 A · D 의 _ORTHO — 새 사면체가 키워드 · 덧카드를 물려받는다")
        deck(os.path.join(d, "o.k"), lambda e: ("ORTHO", A_X, D_Y))
        open(os.path.join(d, "o.yaml"), "w").write(yaml % ("o.k", "o_out.k"))
        rc, out = run(binary, d, "tetremesh", "o.yaml")
        made = os.path.exists(os.path.join(d, "o_out.k"))
        if check("rc 0 · 산출 · 패치가 바뀌었다(지운 요소 %d)" % removed(out), rc == 0 and made and removed(out) > 0, out[-500:]):
            B = blocks_of(os.path.join(d, "o_out.k"))
            rows = B.get("*ELEMENT_SOLID_ORTHO", [])
            cards = [rows[i:i + 4] for i in range(0, len(rows), 4)]
            plain = B.get("*ELEMENT_SOLID", [])
            check("사면체가 모두 *ELEMENT_SOLID_ORTHO 에(%d · 맨 *ELEMENT_SOLID 줄 %d)" % (len(cards), len(plain)),
                  len(cards) >= 384 and not plain and len(rows) % 4 == 0)
            check("요소마다 A · D 줄 그대로(1 0 0 · 0 1 0)",
                  cards and all(c[2] == A_X and c[3] == D_Y for c in cards), cards[:1])
            rc2, info = run(binary, d, "info", "o_out.k", "--strict")
            check("info --strict 로 다시 읽힌다(rc 0 · 요소 %d)" % len(cards), rc2 == 0, info[-400:])

        print("V-2  모든 사면체가 _TET4TOTET10 — 새 사면체도 그 블록에")
        deck(os.path.join(d, "c.k"), lambda e: ("TET4TOTET10",))
        open(os.path.join(d, "c.yaml"), "w").write(yaml % ("c.k", "c_out.k"))
        rc, out = run(binary, d, "tetremesh", "c.yaml")
        made = os.path.exists(os.path.join(d, "c_out.k"))
        if check("rc 0 · 산출 · 패치가 바뀌었다(지운 요소 %d)" % removed(out), rc == 0 and made and removed(out) > 0, out[-500:]):
            B = blocks_of(os.path.join(d, "c_out.k"))
            rows = B.get("*ELEMENT_SOLID_TET4TOTET10", [])
            check("사면체가 모두 *ELEMENT_SOLID_TET4TOTET10 에(%d · 맨 *ELEMENT_SOLID 줄 %d)" % (len(rows) // 2, len(B.get("*ELEMENT_SOLID", []))),
                  len(rows) // 2 >= 384 and len(rows) % 2 == 0 and not B.get("*ELEMENT_SOLID"))

        print("V-3 · V-4  부모가 섞인 패치 — 물려줄 부모가 하나로 정해지지 않아 rc 1")
        for tag, kind in (("맨 사면체와 _ORTHO 가 칸마다 섞임", lambda e: ("ORTHO", A_X, D_Y) if ((e - 1) // 6) % 2 else None),
                          ("A · D 가 다른 _ORTHO 둘이 섞임", lambda e: ("ORTHO", A_X, D_Y) if ((e - 1) // 6) % 2 else ("ORTHO", A_Z, D_Y))):
            deck(os.path.join(d, "m.k"), kind)
            open(os.path.join(d, "m.yaml"), "w").write(yaml % ("m.k", "m_out.k"))
            if os.path.exists(os.path.join(d, "m_out.k")):
                os.remove(os.path.join(d, "m_out.k"))
            rc, out = run(binary, d, "tetremesh", "m.yaml")
            check("%s — rc 1 · 「섞여」 · 산출 없음" % tag,
                  rc == 1 and "섞여" in out and not os.path.exists(os.path.join(d, "m_out.k")), out[-400:])
    finally:
        shutil.rmtree(d, ignore_errors=True)

    print()
    if FAILS:
        print("FAIL %d  (OK %d)" % (len(FAILS), len(OKS)))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
