#!/usr/bin/env python3
# modelmeta 의 dt_len(시간 간격에 쓰는 요소 길이의 가장 작은 값)이 손으로 센 값과 같은지 보는 회귀 시험
"""modelmeta dt_len (2026-12-26).

왜 이 시험이 있나.

  덱의 시간 간격은 가장 작은 요소 하나가 정한다. 콘솔의 덱 요지가 「무엇이 시간 간격을 정하나」 를 말하려면 파트마다 LS-DYNA 가 쓰는 요소 길이가
  있어야 한다. edge_len 의 가장 짧은 변은 그 길이가 아니다 — 납작한 사면체 · 얇은 삼각형은 변이 길어도 높이가 짧다.

무엇을 보나(이론서 26.1 · 26.3 · Vol_I *CONTROL_TIMESTEP ISDO 0 · *SECTION_SOLID Remark 11 — 값은 손으로 셌다).
  A. 육면체 = 부피 / 가장 넓은 면 · 직육면체 2x3x0.5 → 0.5 · 쐐기 · 사면체는 가장 짧은 높이
  B. 셸 사각 = 넓이 / min(가장 긴 변, 가장 긴 대각선) · 셸 삼각 = 가장 짧은 높이
  C. 파트에서 가장 작은 요소와 그 번호 · 납작한 사면체는 가장 짧은 변보다 짧다
  D. 못 재는 것은 null + 까닭 — 응집 요소(ELFORM 19) · 두께 셸 · 넓이가 0 인 요소만 든 파트. 재는 값은 까닭이 null
  E. 절점 칸의 차례(시작점)가 달라도 같은 값
  F. 10 절점 사면체(ELFORM 16 · 17)의 길이는 4 절점 사면체의 절반이다 — 10 절점 카드도, 풀 때 10 절점이 되는 _TET4TOTET10 도

usage: test_modelmeta_dt_len.py <KooRemapper 바이너리>
"""
import glob
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile

BIN = ""
FAILS = []


def check(name, ok, detail=""):
    print("  %-92s %s" % (name, "OK" if ok else "FAIL"))
    if not ok:
        FAILS.append("%s   %s" % (name, detail))


def deck(nodes, elems, kind="solid", elform=1, option=""):
    """elems = [절점 번호들…] — 번호는 1 부터, 솔리드는 여덟 칸으로 채운다(열 개면 두 줄 카드). elform 이 None 이면 섹션을 안 적는다."""
    L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (i + 1, *p) for i, p in enumerate(nodes)]
    L.append({"solid": "*ELEMENT_SOLID", "shell": "*ELEMENT_SHELL", "tshell": "*ELEMENT_TSHELL"}[kind] + option)
    for i, e in enumerate(elems):
        L += ["%8d%8d" % (i + 1, 1), "".join("%8d" % v for v in e)] if len(e) == 10 else ["".join("%8d" % v for v in (i + 1, 1, *e))]
    L += ["*PART", "p", "%10d%10d%10d" % (1, 1, 1)]
    if elform is not None:
        L += {"solid": ["*SECTION_SOLID", "%10d%10d" % (1, elform)], "tshell": ["*SECTION_TSHELL", "%10d%10d" % (1, elform)],
              "shell": ["*SECTION_SHELL", "%10d%10d" % (1, 2), "%10.2f" % 0.5 * 4]}[kind]
    return "\n".join(L + ["*MAT_ELASTIC", "%10d%10s%10s%10s" % (1, "7.85E-9", "210000.0", "0.3"), "*END", ""])


def part(text):
    d = tempfile.mkdtemp(prefix="mmd_")
    try:
        open(os.path.join(d, "m.k"), "w", encoding="utf-8").write(text)
        open(os.path.join(d, "c.yaml"), "w").write("model: m.k\ndetect: false\n")
        p = subprocess.run([BIN, "modelmeta", "c.yaml"], cwd=d, capture_output=True, text=True, timeout=300)
        j = glob.glob(os.path.join(d, "*_modelmeta.json"))
        return (json.load(open(j[0], encoding="utf-8"))["parts"] if p.returncode == 0 and j else [{}])[0]
    finally:
        shutil.rmtree(d, ignore_errors=True)


def length(name, text, want, eid=1):
    p = part(text)
    got = p.get("dt_len") or {}
    check("%s — %.6g · 요소 %d" % (name, want, eid), abs(got.get("min", 0) - want) < 2e-5 * want and got.get("eid") == eid and p.get("dt_len_reason") is None,
          {k: p.get(k) for k in ("dt_len", "dt_len_reason", "geometry_reason")})


def none(name, text, word):
    p = part(text)
    check("%s — null + 「%s」" % (name, word), "dt_len" in p and p["dt_len"] is None and word in (p.get("dt_len_reason") or ""),
          {k: p.get(k) for k in ("dt_len", "dt_len_reason")})


def brick(x, y, z, at=0.0):
    return [(at, 0, 0), (at + x, 0, 0), (at + x, y, 0), (at, y, 0), (at, 0, z), (at + x, 0, z), (at + x, y, z), (at, y, z)]


HEX = (1, 2, 3, 4, 5, 6, 7, 8)


def main():
    global BIN
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    BIN = os.path.abspath(sys.argv[1])

    print("[A 솔리드]")
    length("A 정육면체 1", deck(brick(1, 1, 1), [HEX]), 1.0)
    length("A 직육면체 2x3x0.5 = 3 / 6", deck(brick(2, 3, 0.5), [HEX]), 0.5)
    # 쐐기: 밑면 3-4-5 직각삼각형(넓이 6) x 높이 2 — 부피 12 · 가장 넓은 면 5x2 = 10
    wedge = [(0, 0, 0), (3, 0, 0), (0, 4, 0), (0, 0, 2), (3, 0, 2), (0, 4, 2)]
    length("A 쐐기 = 12 / 10", deck(wedge, [(1, 2, 3, 3, 4, 5, 6, 6)]), 1.2)
    # 정사면체(변 1)의 높이는 sqrt(2/3)
    tet = [(0, 0, 0), (1, 0, 0), (0.5, math.sqrt(3) / 2, 0), (0.5, math.sqrt(3) / 6, math.sqrt(2 / 3))]
    length("A 정사면체의 높이", deck(tet, [(1, 2, 3, 4, 4, 4, 4, 4)], elform=10), math.sqrt(2 / 3))
    # 납작한 사면체: 밑면 변 1 남짓, 꼭짓점 높이 0.05 — 가장 넓은 면은 밑면이 아니라 가장 큰 면이다
    sliver = [(0, 0, 0), (2, 0, 0), (0, 2, 0), (0.6, 0.6, 0.05)]
    length("A 납작한 사면체의 높이(가장 짧은 변 0.85)", deck(sliver, [(1, 2, 3, 4, 4, 4, 4, 4)], elform=10), 0.05)

    print("[B 셸]")
    length("B 사각 3x1 — 변 3 · 대각선 3.162 가운데 작은 변으로", deck([(0, 0, 0), (3, 0, 0), (3, 1, 0), (0, 1, 0)], [(1, 2, 3, 4)], "shell"), 1.0)
    # 마름모: 대각선 2 와 1, 변 sqrt(1.25) = 1.118 — 넓이 1 / min(1.118, 2)
    length("B 마름모 = 1 / 1.118", deck([(-1, 0, 0), (0, -0.5, 0), (1, 0, 0), (0, 0.5, 0)], [(1, 2, 3, 4)], "shell"), 1 / math.sqrt(1.25))
    # 삼각형 3-4-5 의 가장 짧은 높이 = 2 x 6 / 5
    length("B 삼각형 3-4-5 = 12 / 5", deck([(0, 0, 0), (3, 0, 0), (0, 4, 0)], [(1, 2, 3, 3)], "shell"), 2.4)

    print("[C 가장 작은 요소]")
    two = brick(1, 1, 1) + brick(1, 1, 0.25, at=5.0)
    length("C 둘 가운데 얇은 것", deck(two, [HEX, tuple(v + 8 for v in HEX)]), 0.25, eid=2)

    print("[D 못 재는 것]")
    none("D 응집 요소(ELFORM 19)", deck(brick(1, 1, 0.01), [HEX], elform=19), "응집 요소")
    none("D 두께 셸", deck(brick(1, 1, 0.1), [HEX], "tshell"), "두께 셸")
    flat = [(0, 0, 0), (1, 0, 0), (2, 0, 0), (3, 0, 0)]
    none("D 넓이가 없는 셸만", deck(flat, [(1, 2, 3, 4)], "shell"), "요소가 없다")

    print("[E 시작 절점]")
    skew = [(0, 0, 0), (2, 0, 0.3), (2.2, 1, 0), (0, 1.1, 0.2)]
    got = [part(deck([skew[(k + s) % 4] for k in range(4)], [(1, 2, 3, 4)], "shell")).get("dt_len") or {} for s in range(4)]
    check("E 굽은 사각을 네 자리에서 적어도 같다", len({round(g.get("min", 0), 6) for g in got}) == 1 and got[0].get("min", 0) > 0, got)

    print("[F 10 절점 사면체]")
    ten = tet + [tuple((p + q) / 2 for p, q in zip(tet[a], tet[b])) for a, b in ((0, 1), (1, 2), (0, 2), (0, 3), (1, 3), (2, 3))]
    high, card10, card4 = math.sqrt(2 / 3), [tuple(range(1, 11))], [(1, 2, 3, 4, 4, 4, 4, 4)]
    for ef in (16, 17):
        length("F ELFORM %d · 10 절점 카드 = 높이의 절반" % ef, deck(ten, card10, elform=ef), high / 2)
        length("F ELFORM %d · _TET4TOTET10 = 높이의 절반" % ef, deck(tet, card4, elform=ef, option="_TET4TOTET10"), high / 2)
    length("F ELFORM 10 은 10 절점을 적어도 코너 넷으로 센다 = 높이", deck(ten, card10, elform=10), high)
    length("F 섹션이 없으면 카드가 말한다 — 10 절점 카드", deck(ten, card10, elform=None), high / 2)
    length("F 섹션이 없으면 카드가 말한다 — _TET4TOTET10", deck(tet, card4, elform=None, option="_TET4TOTET10"), high / 2)
    length("F 섹션이 없는 4 절점 사면체 = 높이", deck(tet, card4, elform=None), high)

    print("\n%s" % ("전부 통과" if not FAILS else "실패 %d\n  - %s" % (len(FAILS), "\n  - ".join(FAILS))))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
