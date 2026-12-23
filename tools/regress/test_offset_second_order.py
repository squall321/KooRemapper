#!/usr/bin/env python3
# offset 원천이 20 절점 육면체면 돋는 층도 20 절점으로 짓고 붙는 면의 중간절점을 나눠 쓰는지 수치로 재는 회귀 시험(2026-12-04)
"""2차 offset — 중간절점까지 잇는다(2026-12-04 · 사용자 결정 「중간절점까지 잇는다」).

왜 이 시험이 있나.

  offset 은 원천 솔리드의 바깥면을 코너 넷으로만 뽑아 8 절점 층을 돋웠다 — 원천이 20 절점 육면체(ELFORM 23 맨 두 카드 · `_H20`)면 새 층이
  원천 면의 중간절점과 떨어져(코너만 나눠 쓴다) rc 0 으로 틀린 덱이 나갔다. 이제 돋는 층도 20 절점(ELFORM 23)으로 짓고 붙는 면의 중간절점을
  나눠 쓴다.

무엇을 보나(덱 — 20 절점 육면체 둘(PID 1 · 2 × 1 × 1) · 윗면(z = 1)의 모서리 중간절점을 z 로 +0.1 올려 휜 면 · +z 로 두께 1 · 두 층).
  S-1 ★rc 0 · 새 PID 10 요소 넷이 `*ELEMENT_SOLID_H20`(2026-12-23 — 그 전엔 옵션 없는 두 줄 꼴)의 20 절점 카드 · *SECTION_SOLID ELFORM 23 · info --strict 가 받는다(요소 6)
  S-2 ★첫 층의 아랫면 — 새 요소가 쓰는 원천 절점이 원천 윗면의 코너 여섯 + 중간절점 일곱(나눠 쓴다)
  S-3 ★새 중간절점 자리 — 세로 모서리는 두 끝의 가운데(1e-9) · 가로 모서리는 원천 중간절점 + 옮김(휜 면을 따른다 — z = 1.1 + 층 높이 · x y 는
      가운데 · 1e-9)
  S-4 이웃 요소 · 위아래 층이 모서리 중간절점을 나눠 쓴다 — 새 중간절점 수 26(층마다 세로 6 + 가로 7)
  S-5 2차 원천 + element_type: tshell · connection_mode: czm · contact · offset_direction: both → rc 1 · 산출 없음
  S-6 1차 원천은 그대로 — 8 절점 한 줄 카드 · ELFORM 1
  S-7 다층(material_cards) — 둘째 층도 2차로 · 첫 층 윗면의 중간절점을 나눠 쓴다

usage: test_offset_second_order.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
EDGES = ((0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7))
MAT = ("    material_card: |\n      *MAT_ELASTIC\n      $#     mid        ro         e        pr\n"
       "           @MID@  7.85E-09  2.10E+05       0.3\n")


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-500:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


def read(path):
    return open(path, encoding="utf-8", errors="replace").read()


def deck(second=True):
    co, nid = {}, [0]

    def node(p):
        nid[0] += 1
        co[nid[0]] = p
        return nid[0]
    g = {(i, j, k): node((float(i), float(j), float(k))) for k in range(2) for j in range(2) for i in range(3)}
    hexes = [[g[(i, 0, 0)], g[(i + 1, 0, 0)], g[(i + 1, 1, 0)], g[(i, 1, 0)], g[(i, 0, 1)], g[(i + 1, 0, 1)], g[(i + 1, 1, 1)], g[(i, 1, 1)]]
             for i in range(2)]
    mids, cards = {}, []
    for h in hexes:
        allv = list(h)
        for a, b in EDGES:
            key = tuple(sorted((h[a], h[b])))
            if key not in mids:
                p = [(co[h[a]][q] + co[h[b]][q]) / 2 for q in range(3)]
                if co[h[a]][2] == 1.0 and co[h[b]][2] == 1.0:
                    p[2] += 0.1   # 윗면 모서리 — 휜 면
                mids[key] = node(tuple(p))
            allv.append(mids[key])
        cards.append(allv)
    L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (n, *co[n]) for n in sorted(co)]
    L.append("*ELEMENT_SOLID")
    for e, a in enumerate(cards, 1):
        if second:
            L += ["%8d%8d" % (e, 1), "".join("%8d" % v for v in a[:10]), "".join("%8d" % v for v in a[10:])]
        else:
            L += ["%8d%8d" % (e, 1) + "".join("%8d" % v for v in a[:8])]
    L += ["*PART", "src", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SOLID", "%10d%10d" % (1, 23 if second else 1),
          "*MAT_ELASTIC", "%10d%10.3e%10.1f%10.2f" % (1, 7.85e-9, 210000.0, 0.3), "*END"]
    return "\n".join(L) + "\n", co, cards, mids


def parse(path):
    nodes, elems, kw, secs = {}, {}, None, {}
    lines = read(path).split("\n")
    i = 0
    while i < len(lines):
        l = lines[i]
        if l.startswith("*"):
            kw = l.split()[0]
            i += 1
            continue
        if not l.strip() or l.startswith("$"):
            i += 1
            continue
        if kw == "*NODE":
            nodes[int(l[:8])] = tuple(float(l[8 + 16 * q:24 + 16 * q]) for q in range(3))
        elif kw in ("*ELEMENT_SOLID", "*ELEMENT_SOLID_H20"):   # 새 층은 `_H20`(2026-12-23)
            nums = [int(l[k:k + 8]) for k in range(0, len(l.rstrip()), 8)]
            if len(nums) == 2:
                ns = []
                while len(ns) < 20 and i + 1 < len(lines) and not lines[i + 1].startswith("*"):
                    i += 1
                    ns += [int(lines[i][k:k + 8]) for k in range(0, len(lines[i].rstrip()), 8)]
                elems[nums[0]] = (nums[1], ns)
            else:
                elems[nums[0]] = (nums[1], nums[2:])
        elif kw == "*SECTION_SOLID":
            t = l.split()
            secs[int(t[0])] = int(t[1])
        i += 1
    return nodes, elems, secs


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="off2_")
    try:
        d = os.path.join(root, "s")
        os.makedirs(d)
        text, co, cards, mids = deck(True)
        write(os.path.join(d, "m.k"), text)
        base = ("base_model: m.k\noutput: o\noperations:\n  - type: offset\n    source_pid: 1\n    element_type: %s\n    thickness: 1.0\n"
                "    num_layers: 2\n    offset_direction: %s\n    connection_mode: %s\n    new_pid: 10\n    new_secid: 10\n" + MAT)
        write(os.path.join(d, "o.yaml"), base % ("solid", "+z", "tied"))
        rc, out = run(binary, d, "offset", "o.yaml")
        nodes, elems, secs = parse(os.path.join(d, "o.k")) if rc == 0 else ({}, {}, {})
        new = {e: v for e, v in elems.items() if v[0] == 10}
        ok = rc == 0 and len(new) == 4 and all(len(v[1]) == 20 for v in new.values()) and secs.get(10) == 23
        check("★S-1 rc 0 · 새 PID 10 요소 넷이 20 절점 두 줄 카드 · *SECTION_SOLID 10 ELFORM 23(예전엔 8 절점 한 줄 · ELFORM 1)",
              ok, (rc, {e: len(v[1]) for e, v in new.items()}, secs.get(10), out[-300:]))
        if rc == 0:
            rc2, out2 = run(binary, d, "info", "o.k", "--strict")
            m = re.search(r"Elements:\s+(\d+)", out2)
            check("S-1 info --strict 가 받는다 · 요소 6", rc2 == 0 and m and int(m.group(1)) == 6, (rc2, out2[-300:]))
        if ok:
            src_ids = set(co)
            top_corners = {n for n, p in co.items() if p[2] == 1.0}
            top_mids = {m for (a, b), m in mids.items() if co[a][2] == 1.0 and co[b][2] == 1.0}
            used_src = set()
            for _e, (_p, ns) in new.items():
                used_src |= set(ns) & src_ids
            check("★S-2 첫 층 아랫면 — 새 요소가 쓰는 원천 절점 == 원천 윗면 코너 %d + 중간절점 %d(나눠 쓴다)" % (len(top_corners), len(top_mids)),
                  used_src == top_corners | top_mids, (sorted(used_src), sorted(top_corners | top_mids)))
            bad, new_mids = [], set()
            for _e, (_p, ns) in new.items():
                for k, (a, b) in enumerate(EDGES):
                    m_, pa, pb = ns[8 + k], nodes[ns[a]], nodes[ns[b]]
                    if m_ not in src_ids:
                        new_mids.add(m_)
                    pm = nodes[m_]
                    mid = [(pa[q] + pb[q]) / 2 for q in range(3)]
                    vertical = abs(pa[0] - pb[0]) < 1e-9 and abs(pa[1] - pb[1]) < 1e-9
                    want = mid if vertical else [mid[0], mid[1], mid[2] + 0.1]
                    if max(abs(pm[q] - want[q]) for q in range(3)) > 1e-9:
                        bad.append((ns[a], ns[b], m_, pm, want))
            check("★S-3 중간절점 자리 — 세로 모서리는 가운데 · 가로 모서리는 원천의 휜 면을 따라 +0.1(1e-9) · 모서리 48 개", not bad, bad[:3])
            check("S-4 이웃 요소 · 위아래 층이 나눠 쓴다 — 새 중간절점 %d 개(기대 26 = 층마다 세로 6 + 가로 7)" % len(new_mids), len(new_mids) == 26,
                  len(new_mids))
        for tag, (et, direc, conn) in (("tshell", ("tshell", "+z", "tied")), ("czm", ("solid", "+z", "czm")),
                                       ("contact", ("solid", "+z", "contact")), ("both", ("solid", "both", "tied"))):
            write(os.path.join(d, "x.yaml"), (base % (et, direc, conn)).replace("output: o\n", "output: x_%s\n" % tag))
            rc, out = run(binary, d, "offset", "x.yaml")
            check("S-5 2차 원천 + %s → rc 1 · 산출 없음 · 「2차 솔리드」" % tag,
                  rc == 1 and not os.path.exists(os.path.join(d, "x_%s.k" % tag)) and "2차 솔리드" in out, (rc, out[-300:]))
        # S-7 다층(material_cards) — 둘째 층도 2차로 · 첫 층 윗면의 중간절점을 나눠 쓴다
        mm = ("base_model: m.k\noutput: mm\noperations:\n  - type: offset\n    source_pid: 1\n    element_type: solid\n    thickness: 1.0\n"
              "    num_layers: 2\n    offset_direction: +z\n    connection_mode: tied\n    new_pid: 10\n    new_secid: 20\n    new_mid: 30\n"
              "    material_cards:\n" + "".join("      - |\n        *MAT_ELASTIC\n        $#     mid        ro         e        pr\n"
                                                   "             @MID@  7.85E-09  2.10E+05       0.3\n" for _ in range(2)))
        write(os.path.join(d, "mm.yaml"), mm)
        rc, out = run(binary, d, "offset", "mm.yaml")
        nodes, elems, secs = parse(os.path.join(d, "mm.k")) if rc == 0 else ({}, {}, {})
        new = {e: v for e, v in elems.items() if v[0] != 1}
        pids = sorted({v[0] for v in new.values()})
        shared = False
        if len(pids) == 2 and all(len(v[1]) == 20 for v in new.values()):
            a = set().union(*[set(v[1][8:]) for v in new.values() if v[0] == pids[0]])
            b = set().union(*[set(v[1][8:]) for v in new.values() if v[0] == pids[1]])
            shared = len(a & b) == 7   # 첫 층 윗면 가로 모서리 일곱
        check("S-7 다층(material_cards) — 두 층(PID %s) 모두 20 절점 · ELFORM 23 · 둘째 층이 첫 층 윗면 중간절점 일곱을 나눠 쓴다" % pids,
              rc == 0 and len(pids) == 2 and all(secs.get(s_) == 23 for s_ in secs if s_ != 1) and shared, (rc, pids, secs, out[-300:]))
        d1 = os.path.join(root, "lin")
        os.makedirs(d1)
        write(os.path.join(d1, "m.k"), deck(False)[0])
        write(os.path.join(d1, "o.yaml"), base % ("solid", "+z", "tied"))
        rc, out = run(binary, d1, "offset", "o.yaml")
        nodes, elems, secs = parse(os.path.join(d1, "o.k")) if rc == 0 else ({}, {}, {})
        new = {e: v for e, v in elems.items() if v[0] == 10}
        check("S-6 1차 원천은 그대로 — rc 0 · 새 요소 넷이 8 절점 한 줄 · ELFORM 1",
              rc == 0 and len(new) == 4 and all(len(v[1]) == 8 for v in new.values()) and secs.get(10) == 1, (rc, secs.get(10), out[-300:]))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL — %d 항 실패 / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f)
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
