#!/usr/bin/env python3
# 10 절점 사면체의 중간절점 차례(N8 = 2-4 · N9 = 3-4 · N10 = 1-4)를 쓰는 op · 읽는 op 전수에서 좌표로 재는 회귀 시험
"""10 절점 사면체의 중간절점 차례(2026-12-22).

왜 이 시험이 있나.

  LS-DYNA 의 10 절점 사면체는 N5 = 1-2 · N6 = 2-3 · N7 = 3-1 · N8 = 2-4 · N9 = 3-4 · N10 = 1-4 모서리의 가운데다(Vol_I R16 그림 19-31 — 같은 쪽
  글은 이 차례가 아니면 초기화에서 음수 부피로 멈춘다고 적는다 · LS-DYNA 가 _TET4TOTET10 으로 스스로 지은 요소의 덤프도 N8 = 2-4). 우리는
  N8 = 1-4 · N9 = 2-4 · N10 = 3-4 로 썼고 같은 차례로 읽었다 — 우리 산출끼리는 맞아 보여 아무도 몰랐다(OpenRadioss 의 질량이 30 % 적었다).

신탁은 표가 아니라 **좌표**다. 중간절점이 어느 두 코너의 가운데인지 덱의 절점 자리로 찾아 매뉴얼의 글자('2-4' …)와 견주고, 2차 형상함수를
매뉴얼 차례로 적분한 부피를 네 코너의 닫힌식과 견준다(차례가 틀리면 부피가 어긋난다). 읽는 쪽은 매뉴얼 차례로 이 시험이 직접 적은 덱에서
고른 절점의 자리가 그 면 위인지 본다 — 붙은 면 · 고른 면을 사면체의 네 면으로 돌려 간다.

무엇을 보나.
  W 쓰기 — convert(단독 · assemble) · elform 16 · 17 · 이름(tet10 · tet10_16) × 단위 사면체 · 여섯 사면체 상자(코너 차례를 돌린 두 파트) ×
      칸 폭(8 · I10=Y) × 맨 카드 · _ORTHO · _TET4TOTET10 — 요소마다 N5 ~ N10 의 모서리 · 부피
  W-10 저장된 예제 두 장이 지금 판의 산출과 바이트가 같다
  W-9 1차로 내린 뒤 올려도 매뉴얼 차례
  F 고침 — 이미 10 절점인 옛 차례 요소는 convert tet10(단독 · assemble) · elform 16 · 17 이 N8 ~ N10 만 바로잡는다(사용자 결정 12-22 — 바른 요소 ·
      다른 줄은 바이트 그대로 · 두 번째는 아무것도 바꾸지 않는다 · 좌표로 못 가리거나 N5 ~ N7 도 어긋난 요소는 고치지 않고 수를 말한다)
  G 거절 — 중간절점을 고르는 op(disconnect czm · mefem · boundary · rbe2 · deck_variants 의 자리 관문)은 대상이 옛 차례면 rc 1 · 산출 없음 · 고칠
      길을 말한다. 대상이 아닌 파트 · 중간절점을 안 쓰는 길(disconnect full · boundary select set · rbe3)은 경고만
  R 읽기 — disconnect(mefem · czm) · boundary · rbe(rbe2 · rbe3) · apply_carryover_plan 과 같은 판정(deck_variants 의 1/4 ~ 3/4 관문)
  A 경고 — 옛 차례 덱에 한 줄(수 · 첫 EID) · 매뉴얼 차례 · 휜 모서리 · 납작한 요소 · 20 절점 육면체에는 없다 · rc 와 --strict 는 그대로

usage: test_tet10_node_order.py <KooRemapper 바이너리>
"""
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
MANUAL = ["1-2", "2-3", "1-3", "2-4", "3-4", "1-4"]   # Vol_I R16 그림 19-31 의 N5 ~ N10(모서리의 두 코너를 작은 번호 먼저)
OLD = ["1-2", "2-3", "1-3", "1-4", "2-4", "3-4"]      # 2026-12-22 앞 판이 쓴 차례
WARN = "의 중간절점이 매뉴얼 차례(N8 = 2-4 · N9 = 3-4 · N10 = 1-4 모서리의 가운데)가 아니다"


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-600:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def det3(a, b, c):
    return (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0]) + a[2] * (b[0] * c[1] - b[1] * c[0]))


def mid(a, b):
    return tuple((x + y) / 2 for x, y in zip(a, b))


def dist(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5


def edges_of(p):
    """절점 자리 열 → 중간절점 여섯이 놓인 모서리('2-4' 꼴 · 어느 가운데에도 없으면 '?')"""
    out = []
    for m in p[4:10]:
        hit = ["%d-%d" % (a + 1, b + 1) for a in range(4) for b in range(a + 1, 4) if dist(m, mid(p[a], p[b])) < 1e-5]
        out.append(hit[0] if len(hit) == 1 else "?")
    return out


def volume10(p):
    """2차 사면체의 부피 — 매뉴얼 차례의 형상함수(N5 = 4 L1 L2 … N10 = 4 L1 L4)를 3차까지 맞는 다섯 점으로 적분"""
    pts = [((0.25,) * 4, -0.8)] + [(tuple(0.5 if q == k else 1 / 6 for q in range(4)), 0.45) for k in range(4)]
    dl = ((-1, -1, -1), (1, 0, 0), (0, 1, 0), (0, 0, 1))   # L1 = 1 - r - s - t · L2 = r · L3 = s · L4 = t
    pair = [tuple(int(c) - 1 for c in e.split("-")) for e in MANUAL]
    vol = 0.0
    for L, w in pts:
        J = [[0.0] * 3 for _ in range(3)]
        for k in range(10):
            for q in range(3):
                g = (4 * L[k] - 1) * dl[k][q] if k < 4 else 4 * (L[pair[k - 4][0]] * dl[pair[k - 4][1]][q] + L[pair[k - 4][1]] * dl[pair[k - 4][0]][q])
                for x in range(3):
                    J[q][x] += g * p[k][x]
        vol += w * det3(*J) / 6
    return vol


def parse(path):
    """(절점 → 자리, EID → (키워드, PID, 절점 열), SID → 절점 열, 카드 줄 {EID: 절점 줄 수}) — 칸 폭은 *KEYWORD 줄(8 · I10=Y 10 · LONG=Y 20)"""
    fw, kw, nodes, elems, sets = 8, None, {}, {}, {}
    with open(path, encoding="utf-8", errors="replace") as f:
        lines = f.read().split("\n")
    i = 0
    while i < len(lines):
        l = lines[i]
        i += 1
        if l.startswith("*"):
            kw = l.split()[0].upper()
            if kw == "*KEYWORD":
                fw = 20 if "LONG=Y" in l.upper() else 10 if "I10=Y" in l.upper() else 8
            continue
        if not l.strip() or l.startswith("$"):
            continue
        if kw == "*NODE":
            cw = 20 if fw == 20 else 16
            nodes[int(l[:fw])] = tuple(float(l[fw + cw * q:fw + cw * (q + 1)]) for q in range(3))
        elif kw and kw.startswith("*ELEMENT_SOLID"):
            head = [int(l[k:k + fw]) for k in range(0, len(l.rstrip()), fw)]
            if len(head) > 2:
                elems[head[0]] = (kw, head[1], head[2:])
                continue
            ns = []
            while i < len(lines) and not lines[i].startswith("*") and "." not in lines[i]:
                row = [int(lines[i][k:k + fw]) for k in range(0, len(lines[i].rstrip()), fw)]
                if len(row) == 2:
                    break
                ns += row
                i += 1
            while i < len(lines) and "." in lines[i]:   # _ORTHO 의 A · D 줄
                i += 1
            elems[head[0]] = (kw, head[1], ns)
        elif kw and kw.startswith("*SET_NODE_LIST"):
            data = [l]
            while i < len(lines) and not lines[i].startswith("*"):
                if lines[i].strip() and not lines[i].startswith("$"):
                    data.append(lines[i])
                i += 1
            if "_TITLE" in kw:
                data = data[1:]
            sets[int(data[0].split()[0])] = [int(x) for row in data[1:] for x in row.split() if int(x) > 0]
    return nodes, elems, sets


UNIT = ({1: (0.0, 0.0, 0.0), 2: (1.0, 0.0, 0.0), 3: (0.0, 1.0, 0.0), 4: (0.0, 0.0, 1.0)}, {1: (1, (1, 2, 3, 4))})
EVEN = ((0, 1, 2, 3), (1, 2, 0, 3), (2, 0, 1, 3), (0, 3, 1, 2), (3, 1, 0, 2), (1, 3, 2, 0))   # 감김을 지키는 코너 차례 여섯


def box_tets():
    """2 × 1.5 × 3 상자를 가운데 절점 없이 사면체 여섯으로(대각선 1-7 둘레 · 코너 차례를 요소마다 돌린다 · 셋은 PID 2)"""
    c = {1: (0, 0, 0), 2: (2, 0, 0), 3: (2, 1.5, 0), 4: (0, 1.5, 0), 5: (0, 0, 3), 6: (2, 0, 3), 7: (2, 1.5, 3), 8: (0, 1.5, 3)}
    ring = (2, 3, 4, 8, 5, 6)
    el = {}
    for k in range(6):
        t = [1, ring[k], ring[(k + 1) % 6], 7]
        if det3(*(sub(c[t[q]], c[t[0]]) for q in (1, 2, 3))) < 0:
            t[1], t[2] = t[2], t[1]
        el[11 + k] = (1 + k % 2, tuple(t[q] for q in EVEN[k]))
    return {n: tuple(float(x) for x in p) for n, p in c.items()}, el


def deck(nodes, elems, fw=8, option="", elform=13, node_fmt="%.6f"):
    """1차 사면체 덱(elems — EID: (PID, 코너 넷)) 또는 10 절점 덱(절점 열인 요소가 있으면 모두 두 줄 카드). elform 은 수 또는 {PID: 수}"""
    two = option or fw == 20 or any(len(v[1]) == 10 for v in elems.values())
    I = "%%%dd" % fw
    W = 20 if fw == 20 else 16
    C = "%%%dd" % (20 if fw == 20 else 10)
    head = {8: "*KEYWORD", 10: "*KEYWORD I10=Y", 20: "*KEYWORD LONG=Y"}[fw]
    L = [head, "*NODE"] + [I % n + "".join("%*s" % (W, node_fmt % x) for x in nodes[n]) for n in sorted(nodes)]
    L.append("*ELEMENT_SOLID" + option)
    for e, (p, ns) in elems.items():
        ns = list(ns) if len(ns) == 10 else list(ns) + [ns[3]] * 4
        if two:
            L += [I % e + I % p, "".join(I % n for n in ns)]
        else:
            L += [I % e + I % p + "".join(I % n for n in ns)]
        if option == "_ORTHO":
            cw = 20 if fw == 20 else 16
            L += ["".join("%*s" % (cw, "%.4f" % v) for v in (1, 0, 0)), "".join("%*s" % (cw, "%.4f" % v) for v in (0, 1, 0))]
    for p in sorted({v[0] for v in elems.values()}):
        L += ["*PART", "p%d" % p, C % p + C % p + C % 1, "*SECTION_SOLID", C % p + C % (elform[p] if isinstance(elform, dict) else elform)]
    F = 20 if fw == 20 else 10
    L += ["*MAT_ELASTIC", C % 1 + "".join("%*s" % (F, v) for v in ("7.85e-9", "210000.0", "0.3")), "*END"]
    return "\n".join(L) + "\n"


def second(nodes, elems, order, first=1001):
    """1차 메시 → 10 절점 메시(order — 중간절점의 모서리 차례 '2-4' 꼴 여섯). 같은 모서리는 한 절점"""
    nn, key, out = dict(nodes), {}, {}
    for e, (p, c) in elems.items():
        ms = []
        for s in order:
            a, b = (c[int(x) - 1] for x in s.split("-"))
            k = (min(a, b), max(a, b))
            if k not in key:
                key[k] = first + len(key)
                nn[key[k]] = mid(nodes[a], nodes[b])
            ms.append(key[k])
        out[e] = (p, list(c) + ms)
    return nn, out


def order_and_volume(path, eids):
    nodes, elems, _ = parse(path)
    bad = []
    for e in eids:
        kw, pid, ns = elems.get(e, ("", 0, []))
        if len(ns) != 10 or any(n not in nodes for n in ns):
            bad.append((e, "절점 %d 개" % len(ns)))
            continue
        p = [nodes[n] for n in ns]
        v = det3(*(sub(p[q], p[0]) for q in (1, 2, 3))) / 6
        got = edges_of(p)
        if got != MANUAL or abs(volume10(p) - v) > 1e-6 * v:
            bad.append((e, got, "부피 %.6f / 코너 %.6f" % (volume10(p), v)))
    return bad


def writes(binary, root):
    print("[W 쓰기 — N5 ~ N10 이 놓인 모서리를 좌표로]")
    ops = {"convert(단독)": ("convert", "  - type: tet10\n"), "assemble tet10": ("assemble", "  - type: tet10\n"),
           "convert elform 16": ("convert", "  - type: tet10\n    elform: 16\n"),
           "elform 17": ("elform", "  - type: elform\n    target_elform: 17\n"), "elform 16": ("assemble", "  - type: elform\n    target_elform: 16\n"),
           "elform tet10": ("elform", "  - type: elform\n    target_elform: tet10\n"),
           "elform tet10_16": ("assemble", "  - type: elform\n    target_elform: tet10_16\n")}
    q = 0
    for mesh, (nodes, elems) in (("단위 사면체", UNIT), ("사면체 여섯 상자", box_tets())):
        for fw in (8, 10):   # LONG=Y 는 요소를 고치는 op 이 받지 않는다(rc 1)
            for option in ("", "_ORTHO", "_TET4TOTET10"):
                bad, warned = [], []
                for name, (cmd, body) in ops.items():
                    if option == "_TET4TOTET10" and cmd != "convert":
                        continue   # 변환 옵션 파트의 섹션은 이미 16 · 17 이라 elform 은 할 일이 없다(convert 만 두 줄 카드로 옮긴다)
                    q += 1
                    d = os.path.join(root, "w%d" % q)
                    os.makedirs(d)
                    write(os.path.join(d, "m.k"), deck(nodes, elems, fw, option, 17 if option == "_TET4TOTET10" else 13))
                    write(os.path.join(d, "a.yaml"), "base_model: m.k\noutput: o\noperations:\n" + body)
                    rc, out = run(binary, d, cmd, "a.yaml")
                    b = order_and_volume(os.path.join(d, "o.k"), elems) if rc == 0 else out[-200:]
                    if rc != 0 or b:
                        bad.append((name, rc, b))
                        continue
                    rc, out = run(binary, d, "info", "o.k")
                    if rc != 0 or WARN in out:
                        warned.append((name, rc))
                tag = "%s · 칸 %d · *ELEMENT_SOLID%s" % (mesh, fw, option)
                check("W ★%s — 쓰는 길마다 N8 = 2-4 · N9 = 3-4 · N10 = 1-4 · 적분 부피 = 코너 부피" % tag, not bad, bad)
                check("W %s — 산출에 info 의 차례 경고가 없다" % tag, not warned, warned)

    d = os.path.join(root, "w9")
    os.makedirs(d, exist_ok=True)
    nodes, elems = box_tets()
    n2, e2 = second(nodes, elems, OLD)
    write(os.path.join(d, "old.k"), deck(n2, e2, elform=17))
    write(os.path.join(d, "dn.yaml"), "base_model: old.k\noutput: lin\noperations:\n  - type: elform\n    target_elform: 13\n")
    write(os.path.join(d, "up.yaml"), "base_model: lin.k\noutput: re\noperations:\n  - type: tet10\n")
    r1, o1 = run(binary, d, "elform", "dn.yaml")
    r2, o2 = run(binary, d, "convert", "up.yaml")
    bad = order_and_volume(os.path.join(d, "re.k"), elems) if r1 == 0 and r2 == 0 else (o1[-200:], o2[-200:])
    check("W-9 ★elform 13 으로 내린 뒤 convert tet10(두 실행) — 매뉴얼 차례가 된다", not bad, (r1, r2, bad))

    diff = []   # 저장된 예제 두 장 — 지금 판의 산출과 바이트가 같다(중간절점의 번호도 앞 판과 같은 자리 — 연결 줄의 차례만 바뀌었다)
    for folder, cmd, cfg, out_k in (("tet10", "convert", "tet10_test.yaml", "tet10_result.k"), ("elform", "elform", "elform_case_b.yaml", "elform_case_b_result.k")):
        for sub_ in ("tet10", "elform"):
            shutil.copytree(os.path.join(REPO, "examples", sub_), os.path.join(root, "ex_" + folder, "examples", sub_))
        d = os.path.join(root, "ex_" + folder, "examples", folder)
        os.remove(os.path.join(d, out_k))
        rc, out = run(binary, d, cmd, cfg)
        same = rc == 0 and open(os.path.join(d, out_k), "rb").read() == open(os.path.join(REPO, "examples", folder, out_k), "rb").read()
        if not same or order_and_volume(os.path.join(d, out_k), (1, 2)):
            diff.append((folder, rc, out[-200:]))
    check("W-10 ★저장된 예제 tet10_result.k · elform_case_b_result.k — 지금 판의 산출과 같다 · 매뉴얼 차례", not diff, diff)


FIXED = "이미 10 절점인 사면체 %d 개(첫 EID %d)의 뒤 세 절점을 매뉴얼 차례(N8 = 2-4 · N9 = 3-4 · N10 = 1-4 모서리의 가운데)로 바로잡았다"
CURE = "convert tet10 을 다시 돌리면 뒤 세 절점(N8 ~ N10)을 바로잡는다"


def old_tail(ns):
    """매뉴얼 차례(2-4 · 3-4 · 1-4) → 옛 차례(1-4 · 2-4 · 3-4)"""
    return ns[:7] + [ns[9], ns[7], ns[8]]


def read(path):
    with open(path, "rb") as f:
        return f.read()


def fixes(binary, root):
    """F — 이미 10 절점인 옛 차례 요소를 convert · elform 이 바로잡는다. 기대 산출은 같은 덱을 매뉴얼 차례로 적은 글(이 시험이 짓는다)과 바이트 비교"""
    print("[F 고침 — 이미 10 절점인 옛 차례 요소]")
    d = os.path.join(root, "f")
    os.makedirs(d)
    nodes, elems = box_tets()
    nn, ee = second(nodes, elems, MANUAL)
    old = {e: (p, old_tail(ns)) for e, (p, ns) in ee.items()}
    mix = {e: (p, old_tail(ns) if e in (13, 15) else ns) for e, (p, ns) in ee.items()}
    ops = {"convert": ("convert", "  - type: tet10\n"), "assemble": ("assemble", "  - type: tet10\n"),
           "elform 17": ("elform", "  - type: elform\n    target_elform: 17\n"), "assemble elform 16": ("assemble", "  - type: elform\n    target_elform: 16\n")}
    bad, twice, said = [], [], []
    for fw in (8, 10):
        for option in ("", "_ORTHO"):
            for tag, el, n, first in (("모두", old, 6, 11), ("둘만", mix, 2, 13), ("없음", ee, 0, 0)):
                write(os.path.join(d, "m.k"), deck(nn, el, fw, option, 17))
                for name, (cmd, body) in ops.items():
                    who = (fw, option, tag, name)
                    write(os.path.join(d, "a.yaml"), "base_model: m.k\noutput: o\noperations:\n" + body)
                    rc, out = run(binary, d, cmd, "a.yaml")
                    want = deck(nn, ee, fw, option, 16 if "16" in name else 17).encode()
                    if rc != 0 or read(os.path.join(d, "o.k")) != want:
                        bad.append((who, rc, out[-200:]))
                        continue
                    if (FIXED % (n, first) not in out) if n else ("바로잡았다" in out):
                        said.append((who, out[-300:]))
                    write(os.path.join(d, "b.yaml"), "base_model: o.k\noutput: p\noperations:\n" + body)
                    rc, out = run(binary, d, cmd, "b.yaml")
                    if rc != 0 or read(os.path.join(d, "p.k")) != want or "바로잡았다" in out or WARN in out:
                        twice.append((who, rc, out[-200:]))
    check("F-1 ★convert · assemble · elform 16 · 17 × 칸 8 · 10 × 맨 · _ORTHO × 모두 · 둘만 · 없음 — 산출 = 매뉴얼 차례로 적은 같은 덱(바이트)", not bad, bad[:3])
    check("F-2 ★두 번째 돌리기 — 바이트 그대로 · 바로잡았다는 말 · 경고 없음", not twice, twice[:3])
    check("F-3 ★고친 수 · 첫 EID 를 말한다(고칠 것이 없으면 말하지 않는다)", not said, said[:3])

    # 대상 파트만 · 1차와 섞인 덱 · 못 고치는 요소
    write(os.path.join(d, "m.k"), deck(nn, old, elform=17))
    write(os.path.join(d, "a.yaml"), "base_model: m.k\noutput: o\noperations:\n  - type: tet10\n    target_pid: 2\n")
    rc, out = run(binary, d, "convert", "a.yaml")
    want = {e: (p, ns if p == 2 else old[e][1]) for e, (p, ns) in ee.items()}
    check("F-4 ★target_pid — 그 파트만 바로잡고 다른 파트의 옛 차례는 그대로(바이트)", rc == 0 and read(os.path.join(d, "o.k")) == deck(nn, want, elform=17).encode(), (rc, out[-300:]))
    lin = {n: p for n, p in nodes.items()}
    lin.update({n + 100: tuple(x + 10 for x in p) for n, p in nodes.items()})
    m2, e2 = second(lin, {e: v for e, v in elems.items()}, MANUAL)
    both = {e: (1, old_tail(ns)) for e, (p, ns) in e2.items()}
    both.update({e + 100: (2, tuple(n + 100 for n in c)) for e, (p, c) in elems.items()})   # 한 블록에 10 절점 파트와 4 절점 파트
    write(os.path.join(d, "m.k"), deck(m2, both, elform={1: 17, 2: 13}))
    write(os.path.join(d, "a.yaml"), "base_model: m.k\noutput: o\noperations:\n  - type: tet10\n")
    rc, out = run(binary, d, "convert", "a.yaml")
    b = order_and_volume(os.path.join(d, "o.k"), both) if rc == 0 else out[-300:]
    check("F-5 ★옛 차례 10 절점과 4 절점이 함께 있는 덱 — 옛 것은 바로잡고 4 절점은 올린다", rc == 0 and not b and FIXED % (6, 11) in out and "converted 6 elements" in out, (rc, b, out[-300:]))
    hard = dict(ee)
    head = ee[12][1]
    hard[12] = (ee[12][0], head[:4] + [head[5], head[4]] + head[6:])   # N5 · N6 이 바뀐 요소 — 어느 도구의 차례인지 모른다
    hard[14] = (ee[14][0], ee[14][1][:8] + [ee[14][1][7], ee[14][1][9]])   # N9 가 N8 과 같은 절점 — 좌표로 못 가린다
    hard[16] = (ee[16][0], old_tail(ee[16][1]))
    write(os.path.join(d, "m.k"), deck(nn, hard, elform=17))
    rc, out = run(binary, d, "convert", "a.yaml")
    want = dict(hard)
    want[16] = ee[16]
    check("F-6 ★N5 ~ N7 도 어긋난 요소 · 좌표로 못 가리는 요소 — 그대로 두고 수를 말한다 · 뒤 세 절점만 어긋난 것은 바로잡는다",
          rc == 0 and read(os.path.join(d, "o.k")) == deck(nn, want, elform=17).encode() and FIXED % (1, 16) in out and
          "10 절점 사면체 1 개(첫 EID 12)는 N5 ~ N7 도 매뉴얼 차례가 아니라 고치지 않았다" in out and
          "10 절점 사면체 1 개(첫 EID 14)는 중간절점 차례를 좌표로 가리지 못해 그대로 두었다" in out, (rc, out[-900:]))
    # 섞은 뒤 세 절점 — 옛 차례가 아닌 다른 치환도 좌표로 제자리를 찾는다
    left = []
    for perm in ((7, 9, 8), (8, 7, 9), (8, 9, 7), (9, 7, 8), (9, 8, 7)):
        write(os.path.join(d, "m.k"), deck(nn, {e: (p, ns[:7] + [ns[q] for q in perm]) for e, (p, ns) in ee.items()}, elform=17))
        rc, out = run(binary, d, "convert", "a.yaml")
        if rc != 0 or read(os.path.join(d, "o.k")) != deck(nn, ee, elform=17).encode():
            left.append((perm, rc, out[-200:]))
    check("F-7 ★뒤 세 절점의 다른 치환 다섯 — 모두 매뉴얼 차례로", not left, left)
    # 같은 실행의 뒤 op 이 바로잡은 차례를 읽는다 — 두 걸음과 산출이 같다
    write(os.path.join(d, "m.k"), deck(nn, old, elform=17))
    diff = []
    for name, body in (("boundary", "  - type: boundary\n    boundaries:\n      - part: 1\n        dof: xyz\n        select: all\n"),
                       ("disconnect mefem", "  - type: disconnect\n    mode: mefem\n    target_pid: 0\n    failure_strain: 0.1\n"),
                       ("disconnect czm", "  - type: disconnect\n    mode: czm\n    target_pid: 0\n    failure_strain: 0.1\n"),
                       ("disconnect full", "  - type: disconnect\n    mode: full\n    target_pid: 0\n"),
                       ("elform 13", "  - type: elform\n    target_elform: 13\n")):
        write(os.path.join(d, "one.yaml"), "base_model: m.k\noutput: one\noperations:\n  - type: tet10\n" + body)
        write(os.path.join(d, "s1.yaml"), "base_model: m.k\noutput: s1\noperations:\n  - type: tet10\n")
        write(os.path.join(d, "s2.yaml"), "base_model: s1.k\noutput: s2\noperations:\n" + body)
        rs = [run(binary, d, "assemble", y) for y in ("one.yaml", "s1.yaml", "s2.yaml")]
        if any(r[0] for r in rs) or read(os.path.join(d, "one.k")) != read(os.path.join(d, "s2.k")):
            diff.append((name, [r[0] for r in rs], rs[0][1][-200:]))
    check("F-8 ★tet10 다음 boundary · disconnect(셋) · elform 13 을 한 번에 — 두 걸음과 바이트가 같다", not diff, diff)


def refuses(binary, root):
    """G — 중간절점을 고르는 op 의 대상이 옛 차례면 rc 1 · 산출 없음. PID 2 만 옛 차례인 덱에서 대상을 바꿔 가며 본다"""
    print("[G 거절 — 중간절점을 고르는 op 의 대상이 옛 차례]")
    d = os.path.join(root, "g")
    os.makedirs(d)
    nodes, elems = box_tets()
    nn, ee = second(nodes, elems, MANUAL)
    half = {e: (p, old_tail(ns) if p == 2 else ns) for e, (p, ns) in ee.items()}
    write(os.path.join(d, "m.k"), deck(nn, half, elform=17))
    write(os.path.join(d, "fix.yaml"), "base_model: m.k\noutput: ok\noperations:\n  - type: tet10\n")
    run(binary, d, "convert", "fix.yaml")

    def dc(mode, pid):
        return ("disconnect", "base_model: %%s\noutput: o\noperations:\n  - type: disconnect\n    mode: %s\n    target_pid: %d\n    failure_strain: 0.1\n" % (mode, pid))

    def bc(pid, sel):
        return ("boundary", "model: %%s\noutput: o.k\nboundaries:\n  - part: %d\n    dof: xyz\n    select: %s\n" % (pid, sel))

    def rb(pid, ty, mode="spider"):
        return ("rbe", "model: %%s\noutput: o.k\nrbe:\n  - part: %d\n    select: all\n    type: %s\n    mode: %s\n" % (pid, ty, mode))

    cases = [("disconnect mefem 전체", dc("mefem", 0), 1), ("disconnect czm 전체", dc("czm", 0), 1), ("disconnect full 전체(코너만)", dc("full", 0), 0),
             ("boundary PID 2 all", bc(2, "all"), 1), ("boundary PID 2 direction", bc(2, "direction\n    direction: [0, 0, 1]\n    angle: 80"), 1),
             ("boundary PID 1 all", bc(1, "all"), 0), ("boundary PID 2 set", bc(2, "set\n    set_id: 7"), 0),
             ("rbe2 PID 2 spider", rb(2, "rbe2"), 1), ("rbe2 PID 2 face", rb(2, "rbe2", "face"), 1), ("rbe2 PID 1", rb(1, "rbe2"), 0), ("rbe3 PID 2(중간절점을 안 쓴다)", rb(2, "rbe3"), 0)]
    for name, (cmd, body), want in cases:
        for f in os.listdir(d):
            if f.startswith("o."):
                os.remove(os.path.join(d, f))
        write(os.path.join(d, "c.yaml"), body % "m.k")
        rc, out = run(binary, d, cmd, "c.yaml")
        left = [f for f in os.listdir(d) if f.startswith("o.")]
        if want:
            err = [l for l in out.split("\n") if "대상에 중간절점이 매뉴얼 차례" in l]
            check("G-1 ★%s — rc 1 · 산출 없음 · 수(3) · 첫 EID(12) · PID 2 · 고칠 길" % name,
                  rc == 1 and not left and len(err) == 1 and all(t in err[0] for t in ("3 개 있다(첫 EID 12 · PID 2)", CURE, "출력 파일을 쓰지 않았습니다")), (rc, left, out[-500:]))
            write(os.path.join(d, "c.yaml"), body % "ok.k")
            rc, out = run(binary, d, cmd, "c.yaml")
            check("G-2 ★%s — convert tet10 으로 바로잡은 덱이면 돈다" % name, rc == 0 and os.path.isfile(os.path.join(d, "o.k")), (rc, out[-400:]))
        else:
            check("G-3 %s — rc 0 · 덱을 쓴다(읽을 때의 경고 한 줄만)" % name, rc == 0 and "o.k" in left and out.count(WARN) == 1 and "대상에 중간절점" not in out, (rc, left, out[-400:]))
    # 대상 밖 — 옛 차례인 PID 2 를 빼고 PID 1 만 나눈다(한 파트라 붙은 면이 없다 — 까닭은 차례가 아니다)
    write(os.path.join(d, "c.yaml"), dc("mefem", 1)[1] % "m.k")
    rc, out = run(binary, d, "disconnect", "c.yaml")
    check("G-4 disconnect mefem · 대상이 아닌 파트가 옛 차례 — 차례로 멈추지 않는다", "대상에 중간절점" not in out and out.count(WARN) == 1, (rc, out[-400:]))
    # 좌표로 못 가리는 요소는 멈추지 않고 말한다
    amb = dict(ee)
    amb[14] = (ee[14][0], ee[14][1][:8] + [ee[14][1][7], ee[14][1][9]])
    write(os.path.join(d, "amb.k"), deck(nn, amb, elform=17))
    write(os.path.join(d, "c.yaml"), bc(2, "all")[1] % "amb.k")
    rc, out = run(binary, d, "boundary", "c.yaml")
    check("G-5 좌표로 못 가리는 요소가 대상 — rc 0 · 매뉴얼 차례로 읽었다고 말한다", rc == 0 and "10 절점 사면체 1 개(첫 EID 14)는 중간절점 차례를 좌표로 가리지 못했다" in out, (rc, out[-400:]))


FACES = ((0, 1, 2), (0, 1, 3), (0, 2, 3), (1, 2, 3))


def two_on_face(face):
    """단위에 가까운 사면체(PID 1 · 코너 1 ~ 4)와 그 면(face)에 붙은 사면체(PID 2 · 꼭짓점 5). 둘째의 코너 차례도 면마다 다르다"""
    c = {1: (0.0, 0.0, 0.0), 2: (1.0, 0.1, 0.0), 3: (0.2, 1.0, 0.1), 4: (0.1, 0.2, 1.0)}
    f = [q + 1 for q in face]
    opp = ({1, 2, 3, 4} - set(f)).pop()
    g = tuple(sum(c[n][q] for n in f) / 3 for q in range(3))
    c[5] = tuple(2 * g[q] - c[opp][q] for q in range(3))
    t = [f[0], f[1], f[2], 5]
    if det3(*(sub(c[t[q]], c[t[0]]) for q in (1, 2, 3))) < 0:
        t[1], t[2] = t[2], t[1]
    t = [t[q] for q in EVEN[1 + FACES.index(face)]]
    return second(c, {1: (1, (1, 2, 3, 4)), 2: (2, tuple(t))}, MANUAL) + ([c[n] for n in f],)


def on_plane(p, tri):
    a, b, c = tri
    n = [det3((1, 0, 0), sub(b, a), sub(c, a)), det3((0, 1, 0), sub(b, a), sub(c, a)), det3((0, 0, 1), sub(b, a), sub(c, a))]
    s = sum(x * x for x in n) ** 0.5
    return abs(sum(x * y for x, y in zip(n, sub(p, a)))) / s < 1e-5


def reads(binary, root):
    print("[R 읽기 — 매뉴얼 차례로 적은 덱에서 고른 중간절점의 자리]")
    for k, face in enumerate(FACES):
        nodes, elems, tri = two_on_face(face)
        lab = "-".join(str(q + 1) for q in face)
        shared = {n for n in elems[1][1]} & {n for n in elems[2][1]}
        assert len(shared) == 6
        for mode in ("mefem", "czm"):
            d = os.path.join(root, "r%d%s" % (k, mode))
            os.makedirs(d)
            write(os.path.join(d, "m.k"), deck(nodes, elems, elform=16))
            write(os.path.join(d, "d.yaml"), "base_model: m.k\noutput: o\noperations:\n  - type: disconnect\n    mode: %s\n    target_pid: 0\n"
                                             "    failure_strain: 0.085\n" % mode)
            rc, out = run(binary, d, "disconnect", "d.yaml")
            nn, el, sets = parse(os.path.join(d, "o.k")) if rc == 0 else ({}, {}, {})
            ok = rc == 0 and all(len(el[e][2]) == 10 for e in (1, 2))
            free = ok and not set(el[1][2]) & set(el[2][2])
            pos = ok and all(edges_of([nn[n] for n in el[e][2]]) == MANUAL for e in (1, 2))
            check("R-1 ★disconnect %s · 면 %s — 두 사면체가 절점을 나눠 쓰지 않는다 · 둘 다 매뉴얼 차례 그대로" % (mode, lab), free and pos,
                  (rc, el, out[-300:]))
            new = [n for n in nn if n not in nodes]
            check("R-1b ★disconnect %s · 면 %s — 새 절점 여섯이 모두 붙은 면 위(면 밖 중간절점을 나누지 않는다)" % (mode, lab),
                  len(new) == 6 and all(on_plane(nn[n], tri) for n in new), [(n, nn[n]) for n in new])
            if mode == "czm":
                coh = [v[2] for e, v in el.items() if e > 2]
                pair = [(a, b) for ns in coh for a, b in zip(ns[:4], ns[4:8])]
                check("R-1c ★disconnect czm · 면 %s — 접착 요소 넷의 짝이 모두 같은 자리 · 면의 절점 여섯을 다 쓴다" % lab,
                      len(coh) == 4 and all(dist(nn[a], nn[b]) < 1e-9 for a, b in pair) and len({a for a, _ in pair}) == 6, coh)
        # 고른 면의 세트 — 둘째 사면체를 떼고 첫 사면체의 그 면만 고른다
        one = {1: elems[1]}
        no = {n: nodes[n] for n in elems[1][1]}
        cen = tuple(sum(no[n][q] for n in range(1, 5)) / 4 for q in range(3))
        a, b, c = tri
        nv = [det3(u, sub(b, a), sub(c, a)) for u in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]
        if sum(x * y for x, y in zip(nv, sub(a, cen))) < 0:
            nv = [-x for x in nv]
        want = {n for n in no if on_plane(no[n], tri)}
        assert len(want) == 6
        sel = "    select: direction\n    direction: [%.6f, %.6f, %.6f]\n    angle: 5.0\n" % tuple(nv)
        d = os.path.join(root, "rb%d" % k)
        os.makedirs(d)
        write(os.path.join(d, "m.k"), deck(no, one, elform=16))
        write(os.path.join(d, "b.yaml"), "model: m.k\noutput: bc.k\nboundaries:\n  - part: 1\n    dof: xyz\n" + sel)
        rc, out = run(binary, d, "boundary", "b.yaml")
        got = [set(v) for v in parse(os.path.join(d, "bc.k"))[2].values()] if rc == 0 else []
        check("R-2 ★boundary · 면 %s — SPC 세트 = 그 면 위의 절점 여섯" % lab, got == [want], (rc, got, sorted(want), out[-300:]))
        for ty in ("rbe2", "rbe3"):
            write(os.path.join(d, ty + ".yaml"), "model: m.k\noutput: %s.k\nrbe:\n  - part: 1\n%s    type: %s\n    mode: spider\n" % (ty, sel, ty))
            rc, out = run(binary, d, "rbe", ty + ".yaml")
            if ty == "rbe3":
                check("R-3b rbe3 · 면 %s — 넣지 않은 중간절점 3 개를 말한다" % lab, rc == 0 and "2차 중간절점 3 개를 넣지 않았다" in out, (rc, out[-300:]))
                continue
            got = [set(v) & set(no) for v in parse(os.path.join(d, ty + ".k"))[2].values()] if rc == 0 else []
            check("R-3 ★rbe2 · 면 %s — CNRB 세트의 덱 절점 = 그 면 위의 절점 여섯" % lab, got == [want], (rc, got, sorted(want), out[-300:]))
        # 같은 실행에서 올린 뒤 고르기(assemble 체인)
        lin = {n: no[n] for n in range(1, 5)}
        write(os.path.join(d, "l.k"), deck(lin, {1: (1, (1, 2, 3, 4))}))
        write(os.path.join(d, "ch.yaml"), "base_model: l.k\noutput: ch\noperations:\n  - type: tet10\n  - type: boundary\n    boundaries:\n"
                                          "      - part: 1\n        dof: xyz\n" + sel.replace("\n    ", "\n        ").replace("    select", "        select", 1))
        rc, out = run(binary, d, "assemble", "ch.yaml")
        nn, _el, sets = parse(os.path.join(d, "ch.k")) if rc == 0 else ({}, {}, {})
        got = [sorted(v) for v in sets.values()]
        check("R-2b assemble tet10 → boundary · 면 %s — 세트 여섯이 모두 그 면 위" % lab,
              len(got) == 1 and len(set(got[0])) == 6 and all(on_plane(nn[n], tri) for n in got[0]), (rc, got, out[-300:]))


def variants(binary, root):
    """R-4 코너만 옮긴 2차 사면체의 1/4 ~ 3/4 관문 — 꼭짓점 4 만 옮기고 중간절점의 모서리 위 자리 t 를 이 시험이 좌표로 따로 잰다(거절이면 까닭
    글의 자리가 그중 하나여야 한다). 옛 차례로 읽으면 다른 모서리의 중간절점을 재 멀쩡한 후보를 거절하거나 밖인 후보를 짓는다"""
    print("[R 읽기 — 코너만 옮긴 뒤 중간절점의 자리(deck_variants · apply_carryover_plan 이 같은 판정)]")
    base = {1: (0.0, 0.0, 0.0), 2: (1.0, 0.0, 1.0), 3: (0.0, 1.0, 0.0), 4: (0.0, 0.0, 1.0)}
    cases = [("x −0.1", (-0.1, 0.0, 0.0)),               # 다 안(0.50 · 0.46 · 0.50) — 옛 차례로 읽으면 0.94 라 멀쩡한 후보를 거절했다
             ("x +0.8 · z +0.3", (0.8, 0.0, 0.3)),       # 모서리 2-4 만 밖(0.77) — 옛 차례로 읽으면 다 안(0.73 · 0.39 · 0.50)이라 지었다
             ("z +3", (0.0, 0.0, 3.0))]
    man = second(base, {1: (1, (1, 2, 3, 4))}, MANUAL)
    # R-5 옛 차례면 자리 셈이 엉뚱한 모서리를 본다 — 좌표로는 멀쩡한 첫 후보도 그 후보를 거절하고 고칠 길을 말한다(사용자 결정 12-22)
    old = (man[0], {1: (1, old_tail(man[1][1][1]))})
    for q, (name, dv, (nodes, elems)) in enumerate([(n, v, man) for n, v in cases] + [(n, v, old) for n, v in cases]):
        d = os.path.join(root, "v%d" % q)
        os.makedirs(d)
        text = deck(nodes, elems, elform=16)
        write(os.path.join(d, "deck.k"), text)
        sha = hashlib.sha256(text.encode()).hexdigest()
        blob = struct.pack("<I", 4) + bytes(4) + struct.pack("<3d", *dv) + bytes([4])
        with open(os.path.join(d, "basis.bin"), "wb") as f:
            f.write(blob)
        basis = {"format": "hwax-morph-basis", "version": 1, "base_deck_sha256": sha, "deck": {"sha256": sha, "includes": []}, "variable": "w",
                 "unit": "mm", "baseline": 0.0, "delta": 1.0, "field": "basis.bin", "valid": [0.0, 2.0], "nonlinearity": 0.0, "pids": [1], "nodes": 1,
                 "layout": [{"name": "node", "dtype": "<u4", "offset": 0, "count": 1}, {"name": "disp", "dtype": "<f8", "offset": 8, "shape": [1, 3], "unit": "mm"},
                            {"name": "kind", "dtype": "<u1", "offset": 32, "count": 1,
                             "codes": {"0": "interior", "1": "face", "2": "edge", "3": "corner", "4": "unlabeled"}, "shared_bit": 8}],
                 "files": [{"name": "basis.bin", "sha256": hashlib.sha256(blob).hexdigest(), "bytes": len(blob)}]}
        for fn, o in (("basis.json", basis), ("candidates.json", [{"values": {"w": 1.0}}]),
                      ("variables.json", [{"name": "w", "kind": "morph_basis", "target": "x", "unit": "mm", "bounds": [0.0, 2.0], "baseline": 0.0}])):
            write(os.path.join(d, fn), json.dumps(o))
        write(os.path.join(d, "cfg.yaml"), "model: deck.k\nvariables: variables.json\ncandidates: candidates.json\nbases: [basis.json]\noutput: variants\nreport: report.json\n")
        rc, out = run(binary, d, "deck_variants", "cfg.yaml")
        rows = json.load(open(os.path.join(d, "report.json"), encoding="utf-8")).get("candidates", []) if os.path.isfile(os.path.join(d, "report.json")) else []
        state, why = (rows[0]["state"], rows[0]["why"] or "") if rows else ("", out[-300:])
        if elems is old[1]:
            decks = [f for _p, _d, fs in os.walk(os.path.join(d, "variants")) for f in fs if f.endswith(".k")]
            check("R-5 ★옛 차례 · 꼭짓점 4 를 %s — 그 후보를 거절 · 덱 없음 · 수 · 첫 요소 · convert tet10" % name,
                  state == "refused" and not decks and "매뉴얼 차례가 아닌 것 1 개(첫 요소 1" in why and "convert tet10" in why and "1/4 ~ 3/4" not in why, (rc, state, decks, why))
            continue
        A = tuple(x + y for x, y in zip(base[4], dv))
        ts = []
        for c in (1, 2, 3):
            m, u = mid(base[c], base[4]), sub(A, base[c])
            ts.append(sum(x * y for x, y in zip(sub(m, base[c]), u)) / sum(x * x for x in u))
        out_t = [t for t in ts if not 0.25 <= t <= 0.75]
        said = [float(x) for x in re.findall(r"(?<![\d.])(-?\d+\.\d+)", why)]
        cond = state == ("refused" if out_t else "built") and (not out_t or ("1/4 ~ 3/4" in why and any(abs(s - t) < 6e-3 for s in said for t in out_t)))
        check("R-4 ★꼭짓점 4 를 %s — 좌표로 잰 자리 %s → %s" % (name, " · ".join("%.2f" % t for t in ts), "거절(까닭의 자리가 그중 하나)" if out_t else "짓는다"),
              cond, (rc, state, why))


def warns(binary, root):
    print("[A 경고 — 옛 차례 덱에 한 줄 · 헛경고 없음]")
    d = os.path.join(root, "a")
    os.makedirs(d)
    nodes, elems = box_tets()
    n_old, e_old = second(nodes, elems, OLD)
    n_new, e_new = second(nodes, elems, MANUAL)
    mixed = dict(e_new)
    for e in (13, 15):
        c = e_new[e][1]
        mixed[e] = (e_new[e][0], c[:7] + [c[9], c[7], c[8]])   # 매뉴얼 차례(2-4 · 3-4 · 1-4) → 옛 차례(1-4 · 2-4 · 3-4)
    write(os.path.join(d, "old.k"), deck(n_old, e_old, elform=17))
    write(os.path.join(d, "new.k"), deck(n_new, e_new, elform=17))
    write(os.path.join(d, "mix.k"), deck(n_new, mixed, elform=17))
    write(os.path.join(d, "main.k"), "*KEYWORD\n*INCLUDE\nold.k\n*END\n")
    two = "10 절점 사면체 %d 개(첫 EID %d)" + WARN
    for name, fn, want in (("옛 차례", "old.k", two % (6, 11)), ("둘만 옛 차례", "mix.k", two % (2, 13)), ("인클루드 안 옛 차례", "main.k", two % (6, 11)), ("매뉴얼 차례", "new.k", "")):
        rc, out = run(binary, d, "info", fn)
        rs, os_ = run(binary, d, "info", "--strict", fn)
        ok = (out.count(WARN) == 1 and want in out and os_.count(WARN) == 1) if want else WARN not in out + os_
        check("A-1 %sinfo · %s 덱 — %s · rc 0(--strict 도)" % ("★" if want else "", name, "경고 한 줄(수 · 첫 EID)" if want else "경고 없음"),
              ok and rc == 0 and rs == 0, (rc, rs, [l for l in out.split("\n") if "WARN" in l]))
        write(os.path.join(d, "mm.yaml"), "model: %s\noutput: mm_%s\n" % (fn, fn[:-2]))
        rc, out = run(binary, d, "modelmeta", "mm.yaml")
        check("A-2 modelmeta · %s 덱 — %s" % (name, "경고 한 줄" if want else "경고 없음"), rc == 0 and out.count(WARN) == (1 if want else 0), (rc, out[-300:]))
        if fn == "main.k":
            continue
        write(os.path.join(d, "dc.yaml"), "base_model: %s\noutput: dc_%s\noperations:\n  - type: disconnect\n    mode: mefem\n    target_pid: 0\n    failure_strain: 0.1\n" % (fn, fn[:-2]))
        rc, out = run(binary, d, "disconnect", "dc.yaml")
        check("A-3 disconnect · %s 덱 — %s" % (name, "경고 한 줄 · rc 1(G)" if want else "경고 없음 · rc 0"),
              rc == (1 if want else 0) and out.count(WARN) == (1 if want else 0), (rc, out[-300:]))

    # 헛경고 — 매뉴얼 차례로 적되 모양이 까다로운 요소들
    c = {1: (0.0, 0.0, 0.0), 2: (1.0, 0.0, 0.0), 3: (0.0, 1.0, 0.0), 4: (0.0, 0.0, 1.0)}
    shapes = {}
    for f in (0.1, 0.2, 0.3):   # 중간절점을 모두 비껴 놓은 휜 요소(모서리 길이의 f 배 · 방향은 요소마다 다르다)
        nn, ee = second(c, {1: (1, (1, 2, 3, 4))}, MANUAL)
        for q, n in enumerate(ee[1][1][4:]):
            v = ((1, 1, 1), (-1, 1, 0), (0, -1, 1), (1, 0, -1), (1, -1, 1), (-1, -1, -1))[q]
            s = f / sum(x * x for x in v) ** 0.5
            nn[n] = tuple(x + s * y for x, y in zip(nn[n], v))
        shapes["휜 모서리 %.1f" % f] = (nn, ee)
    for h in (1e-1, 1e-2, 1e-3):
        flat = dict(c)
        flat[4] = (0.3, 0.3, h)
        shapes["납작 %g" % h] = second(flat, {1: (1, (1, 2, 3, 4))}, MANUAL)
        thin = dict(c)
        thin[3] = (0.5, h, 0.0)
        shapes["바늘 %g" % h] = second(thin, {1: (1, (1, 2, 3, 4))}, MANUAL)
    one = dict(c)
    one[4] = one[3]
    shapes["코너 둘이 같은 자리"] = second(one, {1: (1, (1, 2, 3, 4))}, MANUAL)
    bad = []
    for q, (name, (nn, ee)) in enumerate(shapes.items()):
        write(os.path.join(d, "s%d.k" % q), deck(nn, ee, elform=16))
        rc, out = run(binary, d, "info", "s%d.k" % q)
        if WARN in out:
            bad.append(name)
    check("A-4 매뉴얼 차례의 휜 모서리 · 납작 · 바늘 · 겹친 코너 %d 꼴 — 경고 없음" % len(shapes), not bad, bad)
    # 옛 차례로 적은 휜 · 납작 요소는 가릴 수 있으면 말한다(휜 정도 0.1 · 납작 0.1 까지)
    miss = []
    for name in ("휜 모서리 0.1", "납작 0.1", "납작 0.01"):
        nn, ee = shapes[name]
        ns = ee[1][1]
        write(os.path.join(d, "so.k"), deck(nn, {1: (1, ns[:7] + [ns[9], ns[7], ns[8]])}, elform=16))
        rc, out = run(binary, d, "info", "so.k")
        if two % (1, 1) not in out:
            miss.append(name)
    check("A-5 옛 차례로 적은 조금 휜 · 납작한 요소는 말한다", not miss, miss)
    # 가릴 수 없는 요소는 말하지 않는다 — 가장 가까운 가운데가 둘째의 절반보다 멀거나(비율 0.67) 여섯이 여섯 모서리에 하나씩이 아니다
    nn, ee = second(c, {1: (1, (1, 2, 3, 4))}, MANUAL)
    ns = ee[1][1]
    far = dict(nn)
    for q in (7, 8, 9):
        to = nn[ns[7 + (q - 6) % 3]]
        far[ns[q]] = tuple(x + 0.6 * (y - x) for x, y in zip(nn[ns[q]], to))
    for name, nn_, ns_ in (("A-7 N8 ~ N10 이 이웃 모서리 가운데 쪽으로 60 % 간 요소(애매)", far, ns), ("A-8 N9 가 N8 과 같은 절점인 요소", nn, ns[:8] + [ns[7], ns[9]])):
        write(os.path.join(d, "amb.k"), deck(nn_, {1: (1, ns_)}, elform=16))
        rc, out = run(binary, d, "info", "amb.k")
        check(name + " — 경고 없음", "Elements" in out and WARN not in out, (rc, out[-300:]))
    write(os.path.join(d, "h.k"), deck({1: (0, 0, 0)}, {}).split("*ELEMENT")[0].replace("*NODE\n", "*NODE\n" + "".join(
        "%8d%16.6f%16.6f%16.6f\n" % (n + 2, n % 2 ^ (n // 2) % 2, (n // 2) % 2, n // 4) for n in range(8))) +
        "*ELEMENT_SOLID\n%8d%8d%s\n*PART\nh\n%10d%10d%10d\n*SECTION_SOLID\n%10d%10d\n*MAT_ELASTIC\n%10d%10s%10s%10s\n*END\n" % (
            1, 1, "".join("%8d" % n for n in range(2, 10)), 1, 1, 1, 1, 1, 1, "7.85e-9", "210000.0", "0.3"))
    write(os.path.join(d, "h.yaml"), "base_model: h.k\noutput: h20\noperations:\n  - type: hex20\n")
    rc, out = run(binary, d, "convert", "h.yaml")
    r2, o2 = run(binary, d, "info", "h20.k")
    check("A-6 20 절점 육면체 덱 — 경고 없음", rc == 0 and r2 == 0 and WARN not in out + o2, (rc, r2, out[-200:]))


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="t10o_")
    try:
        for f in (writes, fixes, refuses, reads, variants, warns):
            f(binary, root)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("\n%d/%d" % (len(OKS), len(OKS) + len(FAILS)))
    for f in FAILS:
        print("FAIL " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
