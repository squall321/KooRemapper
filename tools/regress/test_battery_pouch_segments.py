#!/usr/bin/env python3
# battery 의 외압 · 공기주머니 세그먼트가 모두 바깥을 보고 외압이 셀을 안으로 누르는지 재는 회귀 시험
"""**battery 파우치 세그먼트의 방향과 외압의 부호** (2026-12-24).

왜 이 시험이 있나 — mode: bare 의 외압은 음의 배율로 적혀 파우치를 바깥으로 당겼고, 적층의 아랫면은 세그먼트가 안을 봐서 위아래 압력이 한쪽으로 걸렸다(셀이
통째로 밀린다). 공기주머니의 세그먼트는 적층에서 모두 안을, 권취에서는 양 끝면이 안을 봤다. 모두 rc 0 이었고 솔버도 조용하다.

규칙(LS-DYNA 매뉴얼 Vol_I) — *LOAD_SEGMENT 의 양의 압력은 세그먼트 법선의 반대로 누른다(그림 33-12). *AIRBAG 의 세그먼트는 바깥을 본다.

무엇을 보나 — 세그먼트의 절점 자리에서 이 시험이 법선을 직접 셈한다
  S-1 ★세그먼트가 하나도 빠짐없이 바깥을 본다 — 적층 · 위아래가 둥근 적층(dome_cap) · 권취 · 얇은 권취 · 나선 권취 × 외압 · 공기주머니
  S-2 ★맞붙은 두 세그먼트가 나눠 가진 모서리를 서로 반대로 돈다(방향이 이어진다)
  S-3 ★외압의 배율은 적은 값 그대로 양수다 · 온 면의 압력을 더하면 셀을 통째로 미는 힘이 거의 없다
  S-4 세그먼트의 수와 절점은 파우치 셸 그대로다

usage: test_battery_pouch_segments.py <KooRemapper 바이너리>
"""
import math
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_battery_indenter_place import Deck, build, ints  # noqa: E402

FAILS, N = [], [0]
STACKED = "geometry:\n  n_unit_cells: 2\n"
WOUND = "model_type: wound\nwound:\n  n_winds: %d\n"
KINDS = {"적층": STACKED, "둥근 적층(dome_cap)": STACKED + "pouch:\n  dome_cap: true\n", "권취 10": WOUND % 10, "권취 3(얇다)": WOUND % 3, "나선 권취": WOUND % 3 + "  flat: false\n"}
SID = {"bare": 503, "airbag": 504}


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-118s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-600:]))
    return cond


def segments(D, sid):
    for k, d in D.C:
        if k.startswith("*SET_SEGMENT"):
            d = d[1:] if k.endswith("_TITLE") else d
            if int(d[0][:10]) == sid:
                return [tuple(ints(l)[:4]) for l in d[1:]]
    return []


def area(D, g):
    """넓이를 곱한 법선 — 두 대각선의 외적의 절반"""
    P = [D.at[n] for n in g]
    a, b = [P[2][i] - P[0][i] for i in range(3)], [P[3][i] - P[1][i] for i in range(3)]
    return [(a[1] * b[2] - a[2] * b[1]) / 2, (a[2] * b[0] - a[0] * b[2]) / 2, (a[0] * b[1] - a[1] * b[0]) / 2]


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="bps_")
    try:
        for kind, geo in KINDS.items():
            for what, keys in (("bare", "external_pressure: 5.0\n"), ("airbag", "airbag_fill: true\n")):
                label = "%s · %s" % (kind, {"bare": "외압", "airbag": "공기주머니"}[what])
                rc, out, k = build(binary, d, "mode: bare\n" + geo + keys)
                D = Deck(k[0]) if k else None
                G = segments(D, SID[what]) if D else []
                if not check("%s — 덱 하나 · 세그먼트 세트 %d" % (label, SID[what]), rc == 0 and G, (rc, out[-300:])):
                    continue
                ids = {n for g in G for n in g}
                mid = [(min(D.at[n][a] for n in ids) + max(D.at[n][a] for n in ids)) / 2 for a in range(3)]
                A = [area(D, g) for g in G]
                back = [g for g, a in zip(G, A) if sum(a[i] * (sum(D.at[n][i] for n in g) / 4 - mid[i]) for i in range(3)) <= 0]
                check("★%s — 세그먼트 %d 개가 모두 바깥을 본다" % (label, len(G)), not back, (len(back), back[:2]))
                turn, twice = {}, 0
                for g in G:
                    c = [n for i, n in enumerate(g) if n != g[i - 1]]
                    for i, n in enumerate(c):
                        e = (n, c[(i + 1) % len(c)])
                        twice += e in turn
                        turn[e] = 1
                shared = sum((b, a) in turn for a, b in turn)
                check("★%s — 맞붙은 세그먼트의 모서리 %d 개를 서로 반대로 돈다" % (label, shared // 2), not twice and shared > len(G), (twice, shared))
                shell = [tuple(sorted(set(ints(l, 8)[2:6]))) for k_, x in D.C if k_ == "*ELEMENT_SHELL" for l in x if set(ints(l, 8)[2:6]) <= ids]
                check("%s — 세그먼트는 파우치 셸 그대로다" % label, sorted(tuple(sorted(set(g))) for g in G) == sorted(shell), (len(G), len(shell)))
                if what == "bare":
                    load = [l for k_, x in D.C if k_ == "*LOAD_SEGMENT_SET" for l in x]
                    sf = [float(l[20:30]) for l in load if int(l[:10]) == SID[what]]
                    check("★%s — 배율은 적은 값 그대로 +5" % label, sf == [5.0], load)
                    whole, net = sum(math.hypot(*a) for a in A), math.hypot(*[sum(a[i] for a in A) for i in range(3)])
                    check("★%s — 온 면을 더한 힘이 넓이의 1%% 아래다(셀을 통째로 밀지 않는다)" % label, net < 0.01 * whole, (net, whole))
    finally:
        shutil.rmtree(d, ignore_errors=True)

    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), N[0]))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % N[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
