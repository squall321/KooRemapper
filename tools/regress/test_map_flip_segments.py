#!/usr/bin/env python3
# map 이 형상을 비출 때(거울 · 축이 바뀌는 매핑) 면 묶음(*SET_SEGMENT · *LOAD_SEGMENT …)의 압력 방향이 그대로인지 좌표로 재는 회귀 시험
"""요소를 뒤집을 때 같은 메시의 면 묶음 절점 차례도 함께 뒤집어 압력 방향을 지킨다(사용자 결정 2026-12-22).

왜 이 시험이 있나.

  양의 압력은 세그먼트 법선(N1 ~ N4 의 차례)의 반대쪽으로 민다(Vol_I 그림 33-12). 거울은 법선을 요소의 안쪽으로 돌리는데 map 은 면의 차례를
  원문 그대로 베껴, 누르던 압력이 당기는 압력이 됐다(rc 0). 뒤집지 않아도 축이 바뀌는 매핑이면 같았다.

신탁 — 덱을 이 시험의 제 리더로 읽어, 면마다 (면 법선) · (면 가운데 − 그 면을 가진 솔리드의 가운데) 의 부호를 원래 평판과 산출에서 잰다. 둘이
같아야 한다. 곧은 기준(매핑이 항등)에서는 면마다 면적 벡터가 거울의 상과 같은지 크기까지 본다.
  A ★꼴 전수 × 뒤집기 · 축이 바뀌는 매핑(바깥을 보는 면과 안을 보는 면을 섞는다)  B ★면적 벡터가 거울의 상
  C ★카드 꼴 — _TITLE · _GENERAL 의 SEG · LONG · I10 · 콤마 · 어긋난 줄 · *LOAD_SEGMENT(8 절점 · 6 절점 · _ID) · _NONUNIFORM 의 P · 열 유속의 MLC ·
    폭발 · 대류 · 세트로 거는 하중과 _ADD 는 그대로  D ★인클루드의 면  E ★따라 뒤집을 수 없는 꼴은 rc 1 · 산출 없음
  F 비치지 않으면 바이트 그대로(짝수 축 · 입력 + 출력 · --force-positive)  G 요소의 면이 아닌 면  H replace · 고리 prestress  I 바꾼 묶음 한 줄

usage: test_map_flip_segments.py <KooRemapper 바이너리>
"""
import glob
import math
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_map_flip_winding as W
from test_map_flip_winding import check, cross, dot, parse, run, sub, write

HEXF = [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
TETF = [(0, 1, 3), (1, 2, 3), (0, 2, 1), (0, 3, 2)]


# ── 면 ───────────────────────────────────────────────────────────────────────
def faces_of(n):
    for f in (TETF if W.is_tet(n) else HEXF):
        q = [n[k] for k in f]
        q = [x for k, x in enumerate(q) if x != q[k - 1]]
        if len(set(q)) >= 3: yield q


def mean(P, ids): return [sum(P[i][k] for i in ids) / len(ids) for k in range(3)]


def corners(face):
    """적힌 절점 → 코너만(6 절점은 셋 · 8 절점은 넷 · N3 = N4 는 하나로)"""
    c = face[:3] if len(face) in (3, 6) else face[:4]
    return [x for k, x in enumerate(c) if x != c[k - 1]]


def area(P, face):
    c = corners(face)
    a = [0.0] * 3
    for k in range(1, len(c) - 1):
        v = cross(sub(P[c[k]], P[c[0]]), sub(P[c[k + 1]], P[c[0]]))
        a = [a[i] + v[i] / 2 for i in range(3)]
    return a


def outward(P, E, face, owner):
    """면 법선이 그 면을 가진 솔리드의 바깥을 보나 — +1 · -1 · 0(그런 솔리드 없음)"""
    e = owner.get(frozenset(face)) or owner.get(frozenset(corners(face)))
    if e is None:
        e = next((k for k, (_, n, _x) in E.items() if set(corners(face)) <= set(n)), None)
        if e is None: return 0
    s = dot(area(P, face), sub(mean(P, corners(face)), mean(P, set(E[e][1][:4 if len(E[e][1]) == 10 else 8]))))
    return (s > 0) - (s < 0)


def owners(E): return {frozenset(f): e for e, (_, n, _x) in E.items() for f in faces_of(n)}


def skin(P, E):
    """바깥 면 — 짝수째는 바깥을, 홀수째는 안을 보게 돌린다"""
    seen = {}
    for e, (_, n, _x) in sorted(E.items()):
        for f in faces_of(n): seen.setdefault(frozenset(f), []).append((e, f))
    out = []
    for v in seen.values():
        if len(v) != 1: continue
        e, f = v[0]
        s = dot(area(P, f), sub(mean(P, f), mean(P, set(E[e][1][:8]))))
        if (s > 0) != (len(out) % 2 == 0): f = f[::-1]
        out.append(f)
    return out


def card(vals, w=10, comma=False): return ",".join(str(v) for v in vals) if comma else "".join(str(v).rjust(w) for v in vals)


def seg_set(faces, sid=7, kw="*SET_SEGMENT", w=10, comma=False, title=None):
    L = [kw] + ([title] if title else []) + [card([sid, 0.0, 0.0, 0.0, 0.0], w, comma)]
    return L + [card(list(f) + ([f[2]] if len(f) == 3 else []) + ["%.2f" % (k % 7), 0.5, 1.0, 2.0], w, comma) for k, f in enumerate(faces)]


def cells(l, w):
    l = l.split("$")[0]
    if "," in l: return [t.strip() for t in l.split(",")]
    f = [l[q:q + w].strip() for q in range(0, len(l.rstrip()), w)]
    return l.split() if any(" " in t for t in f) else f


def segments(path):
    """[(키워드, 세트, 절점, 절점에 딸린 값, 나머지 칸)] — 덱 차례"""
    lines = [l.rstrip("\r\n") for l in open(path, encoding="utf-8", errors="replace")]
    w = 20 if any(l.startswith("*KEYWORD LONG=Y") for l in lines) else 10
    out, kw, body = [], "", []
    num = lambda f, a, b: [int(x) for x in (f + [""] * 8)[a:b] if x not in ("", "0")]

    def flush():
        L = [l for l in body if l[:1] != "$"]
        if kw.startswith("*SET_SEGMENT") and "_ADD" not in kw:
            L = L[1:] if "_TITLE" in kw else L
            sid = int(cells(L[0], w)[0])
            for l in L[1:]:
                f = cells(l, w)
                if "_GENERAL" in kw:
                    if f[0] == "SEG": out.append((kw, sid, num(f, 1, 5), [], f[5:]))
                else: out.append((kw, sid, num(f, 0, 4), [], f[4:]))
        elif kw in ("*LOAD_SEGMENT", "*LOAD_SEGMENT_ID"):
            i = 1 if kw.endswith("_ID") else 0
            while i < len(L):
                f = cells(L[i], w); n = num(f, 3, 8); i += 1
                if len(n) == 5: n += num(cells(L[i], w), 0, 3); i += 1
                out.append((kw, 0, n, [], f[:3]))
        elif kw == "*LOAD_SEGMENT_NONUNIFORM":
            for i in range(0, len(L), 3):
                n = num(cells(L[i + 1], w), 0, 8); out.append((kw, 0, n, (cells(L[i + 2], w) + [""] * 8)[:len(n)], cells(L[i], w)))
        elif kw == "*BOUNDARY_FLUX_SEGMENT":
            for i in range(0, len(L), 2):
                f = cells(L[i + 1], w); out.append((kw, 0, num(cells(L[i], w), 0, 4), f[1:5], f[:1] + f[5:]))
        elif kw == "*BOUNDARY_CONVECTION_SEGMENT":
            for i in range(0, len(L), 2): out.append((kw, 0, num(cells(L[i], w), 0, 4), [], cells(L[i + 1], w)))
        elif kw == "*LOAD_BLAST_SEGMENT":
            for l in L: f = cells(l, w); out.append((kw, 0, num(f, 1, 5), [], f[:1] + f[5:]))
    for l in lines:
        if l[:1] == "*":
            flush(); kw, body = l.split()[0].upper(), []
            if kw == "*END": break
        else: body.append(l)
    return out


def mids_ok(P, face):
    """중간절점이 제 변의 가운데인가(그림 33-12)"""
    if len(face) not in (6, 8): return True
    nc = len(face) // 2
    edge = [(0, 1), (1, 2), (2, 0)] if nc == 3 else [(0, 1), (1, 2), (2, 3), (3, 0)]
    M = [[(P[face[a]][k] + P[face[b]][k]) / 2 for k in range(3)] for a, b in edge]
    d2 = lambda a, b: dot(sub(a, b), sub(a, b))
    return all(min(range(nc), key=lambda q: d2(M[q], P[face[nc + k]])) == k for k in range(nc))


def compare(src, dst):
    """평판과 산출의 면을 견준다 → (면 수, 방향이 바뀐 면, 다른 것이 바뀐 면, 차례가 바뀐 면, 방향을 못 잰 면)"""
    P0, E0 = parse(src); P1, E1 = parse(dst)
    A, B = segments(src), segments(dst)
    o0, o1 = owners(E0), owners(E1)
    if len(A) != len(B): return len(A), len(A), len(A), 0, 0
    bad = other = moved = blind = 0
    for a, b in zip(A, B):
        s0, s1 = outward(P0, E0, a[2], o0), outward(P1, E1, b[2], o1)
        blind += s0 == 0
        bad += s0 != s1
        same = a[:2] == b[:2] and sorted(a[2]) == sorted(b[2]) and a[4] == b[4] and dict(zip(a[2], a[3])) == dict(zip(b[2], b[3]))
        other += not same or not mids_ok(P1, b[2]) or (len(a[2]) == 4 and a[2][2] == a[2][3]) != (len(b[2]) == 4 and b[2][2] == b[2][3])
        moved += a[2] != b[2]
    return len(A), bad, other, moved, blind


def put(text, cards): return text.replace("*END\n", "\n".join(cards) + "\n*END\n")


def rm(d, name):
    for g in glob.glob(os.path.join(d, name)): os.remove(g)


PRESSURE = ["*LOAD_SEGMENT_SET", card([7, 1, 1.0, 0.0]), "*DEFINE_CURVE", card([1]), "%20.4f%20.4f" % (0, 1), "%20.4f%20.4f" % (1, 1)]
SHAPES = ["hex", "hex20", "tet", "tet_conv", "wedge_a", "wedge_b", "pyramid", "mixed", "ortho", "tshell"]


def shapes(binary, d):
    print("A 꼴 전수 × 뒤집기 · B 면적 벡터")
    write(os.path.join(d, "arc.k"), W.bent("arc"))
    write(os.path.join(d, "straight.k"), W.bent())
    for s in SHAPES:
        for axis, size, n in [("x", (40.0, 12.0, 4.0), (4, 3, 2)), ("y", (12.0, 40.0, 4.0), (3, 4, 2))]:
            t = W.shape(s, size, n)
            P, E = W.parse_text(t)
            sk = skin(P, E)
            src = os.path.join(d, "s.k")
            write(src, put(t, seg_set(sk) + PRESSURE))
            for label, f in [("뒤집지 않음", [])] + W.FLIPS + [("입력 y", ["--flip-input-y"])]:
                rm(d, "o.k")
                rc, out = run(binary, d, "map", *f, "arc.k", "s.k", "o.k")
                r = compare(src, os.path.join(d, "o.k")) if rc == 0 else (0, 0, 0, 0, 0)
                odd = len(f) % 2 == 1   # 형상이 비쳤나(축이 바뀌는 매핑은 매퍼가 부호를 맞춰 비추지 않는다) — 비쳤을 때만 차례가 바뀐다
                check("A ★%s · 긴 축 %s · %s — 면 법선과 요소 바깥 방향의 부호가 그대로" % (s, axis, label),
                      rc == 0 and r[0] == len(sk) and r[1:3] == (0, 0) and r[3] == (len(sk) if odd else 0) and r[4] == 0, "rc %d %s\n%s" % (rc, r, out[-300:]))
                if rc == 0 and not odd:
                    pick = lambda name: [l for l in open(os.path.join(d, name)).read().split("*SET_SEGMENT\n")[1].split("*END")[0].split("\n")]
                    check("F %s · 긴 축 %s · %s — 비치지 않으면 면 줄은 바이트 그대로" % (s, axis, label), pick("o.k") == pick("s.k"))
    for s in ("hex", "tet", "wedge_a"):
        t = W.shape(s)
        P, E = W.parse_text(t)
        write(os.path.join(d, "s.k"), put(t, seg_set(skin(P, E))))
        for label, f, m in [("출력 x", ["--flip-x"], (-1, 1, 1)), ("출력 z", ["--flip-z"], (1, 1, -1)), ("출력 xyz", ["--flip-x", "--flip-y", "--flip-z"], (-1, -1, -1)),
                            ("입력 z", ["--flip-input-z"], (1, 1, -1)), ("입력 z + 출력 x", ["--flip-input-z", "--flip-x"], (-1, 1, -1))]:
            rc, out = run(binary, d, "map", *f, "straight.k", "s.k", "o.k")
            P1, _ = parse(os.path.join(d, "o.k"))
            A, B = segments(os.path.join(d, "s.k")), segments(os.path.join(d, "o.k"))
            err = max(max(abs(m[k] * area(P, a[2])[k] - area(P1, b[2])[k]) for k in range(3)) for a, b in zip(A, B))
            check("B ★%s · %s — 압력의 합력(−압력 × 면적 벡터)이 면마다 거울의 상과 같다" % (s, label), rc == 0 and len(A) == len(B) > 0 and err < 1e-5, "%g" % err)


def cards(binary, d):
    print("C 카드 꼴")
    t = W.shape("hex")
    P, E = W.parse_text(t)
    sk = skin(P, E)
    t20 = W.shape("hex20")
    P20, E20 = W.parse_text(t20)
    own = {frozenset(f): e for e, (_, n, _x) in E20.items() for f in faces_of(n)}

    def eight(f):   # 8 절점 면 — 코너 넷과 그 변의 중간절점
        n = E20[own[frozenset(f)]][1]
        return f + [next(n[8 + q] for q, (a, b) in enumerate(W.HEXE) if {n[a], n[b]} == {f[k], f[(k + 1) % 4]}) for k in range(4)]
    q8 = [eight(f) for f in skin(P20, E20)]
    six, more = [], []   # 6 절점 삼각형 — 코너 셋 · 두 변의 중간절점 · 대각선의 가운데(솔리드가 쓰지 않는 절점)
    for e, (_, n, _x) in sorted(E20.items()):
        c = max(P20) + 1 + len(more)
        more.append("%8d%16.9f%16.9f%16.9f\n" % (c, *[(P20[n[0]][k] + P20[n[2]][k]) / 2 for k in range(3)]))
        six.append([n[0], n[1], n[2], n[8], n[9], c] if e % 2 else [n[2], n[1], n[0], n[9], n[8], c])
    tt = W.shape("tet")
    Pt, Et = W.parse_text(tt)
    long8 = lambda f, w=10, comma=False: [card([1, 1.0, 0.0] + f[:5], w, comma), card(f[5:], w, comma)]
    wide = lambda deck, w: W.recut(deck, w)
    decks = [
        ("*SET_SEGMENT_TITLE", put(t, seg_set(sk, 12, "*SET_SEGMENT_TITLE", title="       3       1 skin")), []),
        ("*SET_SEGMENT_GENERAL — SEG 줄(PART · DSEG 는 그대로)", put(t, ["*SET_SEGMENT_GENERAL", card([9]), card(["PART", 1])] + [card(["SEG"] + f + ([f[2]] if len(f) == 3 else [])) for f in sk] + [card(["DSEG"] + sk[0])]), []),
        ("*SET_SEGMENT — 콤마 줄 · 사이 주석", put(t, ["$ skin"] + seg_set(sk, comma=True)[:4] + ["$ rest"] + seg_set(sk, comma=True)[4:]), []),
        ("*SET_SEGMENT — 칸이 어긋난 줄(공백 토큰)", put(t, ["*SET_SEGMENT", card([7])] + ["  %d  %d %d   %d 0.5 1.5" % tuple(f) for f in sk]), []),
        ("*SET_SEGMENT — I10=Y", put(wide(t, 10), seg_set(sk)), []),
        ("*SET_SEGMENT — LONG=Y", put(wide(t, 20), seg_set(sk, w=20)), []),
        ("*SET_SEGMENT — 삼각형의 N4 를 비운 줄", put(tt, ["*SET_SEGMENT", card([7])] + [card(f + ["", 0.5]) for f in skin(Pt, Et)]), []),
        ("*LOAD_SEGMENT — 4 절점", put(t, ["*LOAD_SEGMENT"] + [card([1, 1.0, 0.0] + f) for f in sk]), []),
        ("*LOAD_SEGMENT — 8 절점(두 줄)", put(t20, ["*LOAD_SEGMENT"] + [l for f in q8 for l in long8(f)]), []),
        ("*LOAD_SEGMENT — 6 절점 삼각형(중간절점이 두 줄에 걸친다)", put(t20.replace("*ELEMENT_SOLID", "".join(more) + "*ELEMENT_SOLID"), ["*LOAD_SEGMENT"] + [l for f in six for l in [card([1, 1.0, 0.0] + f[:5]), card(f[5:])]]), []),
        ("*LOAD_SEGMENT — 8 절점 · 콤마", put(t20, ["*LOAD_SEGMENT"] + [l for f in q8 for l in long8(f, comma=True)]), []),
        ("*LOAD_SEGMENT_ID — 8 절점과 4 절점을 섞음", put(t20, ["*LOAD_SEGMENT_ID", card([3]) + " press"] + [l for k, f in enumerate(q8) for l in (long8(f) if k % 2 else [card([1, 1.0, 0.0] + f[:4])])]), []),
        ("*LOAD_SEGMENT_NONUNIFORM — P1 … P8 은 제 절점을 따라간다", put(t20, ["*LOAD_SEGMENT_NONUNIFORM"] + [l for k, f in enumerate(q8) for l in
            [card([1, 1.0, 0.0, 1.0, 0, 0.0, 0.0, 1.0]), card(f), card(["%.1f" % (k + q) for q in range(8)])]]), []),
        ("*BOUNDARY_FLUX_SEGMENT — MLC1 … MLC4 도 따라간다", put(t, ["*BOUNDARY_FLUX_SEGMENT"] + [l for k, f in enumerate(sk) for l in [card(f), card([1] + ["%.1f" % (k + q) for q in range(4)] + [0])]]), []),
        ("*BOUNDARY_CONVECTION_SEGMENT", put(t, ["*BOUNDARY_CONVECTION_SEGMENT"] + [l for f in sk for l in [card(f), card([0, 1.5, 0, 20.0])]]), []),
        ("*LOAD_BLAST_SEGMENT", put(t, ["*LOAD_BLAST_SEGMENT"] + [card([1] + f + [0, 0.5, 1.0]) for f in sk]), []),
    ]
    for name, deck, _ in decks:
        write(os.path.join(d, "c.k"), deck)
        n0 = len(segments(os.path.join(d, "c.k")))
        for label, f, want in [("출력 z", ["--flip-z"], n0), ("입력 z + 출력 z", ["--flip-input-z", "--flip-z"], 0)]:
            rc, out = run(binary, d, "map", *f, "arc.k", "c.k", "o.k")
            r = compare(os.path.join(d, "c.k"), os.path.join(d, "o.k")) if rc == 0 else (0, 0, 0, 0, 0)
            check("C ★%s · %s — 방향 그대로 · 다른 칸 그대로" % (name, label), rc == 0 and r == (n0, 0, 0, want, 0) and n0 > 0, "rc %d %s / %d\n%s" % (rc, r, n0, out[-300:]))
    for kw, sid, deck in [("*SET_SEGMENT_TITLE", 12, decks[0][1]), ("*SET_SEGMENT_GENERAL", 9, decks[1][1])]:   # 제목 줄의 수 3 은 번호가 아니다 · DSEG 는 면으로 세지 않는다
        write(os.path.join(d, "c.k"), deck)
        rc, out = run(binary, d, "map", "--flip-z", "arc.k", "c.k", "o.k")
        dseg = card(["DSEG"] + sk[0])
        check("I ★%s — 말하는 세트 번호와 면 수 · DSEG 줄은 그대로" % decks[sid == 9][0], rc == 0 and "%s %d(%d 면)" % (kw, sid, len(sk)) in out and
              (dseg in deck.split("\n")) == (dseg in open(os.path.join(d, "o.k")).read().split("\n")), out[-400:])
    # 세트로 거는 하중 · 세트의 합은 손대지 않는다(두 번 뒤집지 않는다)
    keep = ["*SET_SEGMENT_ADD", card([20]), card([7, 8, 1, 2]), "*LOAD_SEGMENT_SET", card([20, 1, 1.0, 0.0]), "*LOAD_BLAST_SEGMENT_SET", card([1, 7, 0, 0.0, 1.0]),
            "*LOAD_SEGMENT_SET_NONUNIFORM", card([7, 1, 1.0, 0.0, 1.0]), card([0, 0.0, 0.0, 1.0]), "*CONTACT_SURFACE_TO_SURFACE", card([7, 8, 0, 0]), card([0.1]), card([0])]
    write(os.path.join(d, "c.k"), put(t, seg_set(sk[::2], 7) + seg_set(sk[1::2], 8) + keep))
    rc, out = run(binary, d, "map", "--flip-z", "arc.k", "c.k", "o.k")
    o = open(os.path.join(d, "o.k")).read()
    check("C 세트로 거는 하중 · *SET_SEGMENT_ADD · 접촉 카드는 바이트 그대로", rc == 0 and "\n".join(keep) + "\n*END" in o, out[-300:])
    check("I ★바꾼 묶음 번호와 면 수를 한 줄로 말한다", sum("*SET_SEGMENT 7(%d 면) · *SET_SEGMENT 8(%d 면)" % (len(sk[::2]), len(sk[1::2])) in l for l in out.split("\n")) == 1, out[-900:])
    rc, out = run(binary, d, "map", "arc.k", "c.k", "o.k")
    check("I 비치지 않으면 면 묶음 줄이 없다", rc == 0 and "면 묶음" not in out)


def includes(binary, d):
    print("D 인클루드")
    t = W.shape("hex")
    P, E = W.parse_text(t)
    sk = skin(P, E)
    write(os.path.join(d, "seg.inc"), "\n".join(["*KEYWORD"] + seg_set(sk, 31) + ["*END"]) + "\n")
    write(os.path.join(d, "i.k"), put(t, seg_set(sk[:4], 7) + ["*INCLUDE", "seg.inc"]))
    for label, f, want in [("출력 z", ["--flip-z"], 1), ("뒤집지 않음", [], 0), ("출력 xz", ["--flip-x", "--flip-z"], 0)]:
        rm(d, "o.k")
        rc, out = run(binary, d, "map", *f, "arc.k", "i.k", "o.k")
        if want: ok = rc == 1 and not os.path.exists(os.path.join(d, "o.k")) and "seg.inc" in out and "*SET_SEGMENT 31(%d 면)" % len(sk) in out and "flatten_includes" in out
        else: ok = rc == 0 and compare(os.path.join(d, "i.k"), os.path.join(d, "o.k"))[1:4] == (0, 0, 0)
        check("D ★인클루드에 든 면 묶음 · %s — %s" % (label, "rc 1 · 산출 없음 · 파일과 묶음을 댄다" if want else "그대로 된다"), ok, "rc %d\n%s" % (rc, out[-400:]))
    for name, main, inc in [("인클루드만 LONG=Y", t, "*KEYWORD LONG=Y\n"), ("주 덱이 LONG=Y 이고 인클루드에 *KEYWORD 가 없음", W.recut(t, 20), "")]:
        write(os.path.join(d, "seg.inc"), inc + "\n".join(seg_set(sk, 31, w=20)) + "\n")
        write(os.path.join(d, "w.k"), put(main, ["*INCLUDE", "seg.inc"]))
        rm(d, "o.k")
        rc, out = run(binary, d, "map", "--flip-z", "arc.k", "w.k", "o.k")
        check("D ★인클루드의 칸 폭 — %s · rc 1 · 묶음을 댄다" % name, rc == 1 and not os.path.exists(os.path.join(d, "o.k")) and "*SET_SEGMENT 31(%d 면)" % len(sk) in out, "rc %d\n%s" % (rc, out[-400:]))
    write(os.path.join(d, "seg.inc"), "*KEYWORD\n*SET_SEGMENT\n%s\n%s\n*END\n" % (card([31]), card([900001, 900002, 900003, 900004])))
    rc, out = run(binary, d, "map", "--flip-z", "arc.k", "i.k", "o.k")
    r = compare(os.path.join(d, "i.k"), os.path.join(d, "o.k")) if rc == 0 else None
    check("D ★인클루드의 면이 이 메시의 것이 아니면 주 덱의 면만 뒤집는다", rc == 0 and r == (4, 0, 0, 4, 0), "%s\n%s" % (r, out[-300:]))
    os.remove(os.path.join(d, "seg.inc"))
    rc, out = run(binary, d, "map", "--flip-z", "arc.k", "i.k", "o.k")
    check("D ★읽지 못한 인클루드 — 산출은 쓰고 그 파일의 면은 보지 못했다고 말한다", rc == 0 and any("seg.inc" in l and "면 묶음" in l for l in out.split("\n")), out[-500:])


def refusals(binary, d):
    print("E 따라 뒤집을 수 없는 꼴")
    t = W.shape("hex")
    P, E = W.parse_text(t)
    sk = skin(P, E)
    load = lambda eltype, ssid=7: ["*LOAD_SEGMENT_SET_NONUNIFORM", card([ssid, 1, 1.0, 0.0, 1.0, eltype]), card([0, 0.0, 0.0, 1.0])]
    for name, extra, word, plain in [
            ("요소의 몇째 면을 번호로 적은 세트(PSLDF5)", ["*SET_SEGMENT_GENERAL", card([9]), card(["PSLDF5", 1])], "PSLDF5", 0),
            ("요소의 몇째 면(SET_SLDF2)", ["*SET_SEGMENT_GENERAL", card([9]), card(["SET_SLDF2", 1])], "SET_SLDF2", 0),
            ("면의 몇째 변에 거는 하중(EF2)", seg_set(sk) + load("EF2"), "EF2", 0),
            ("면의 넷째 변(EF4)", seg_set(sk) + load("EF4"), "EF4", 0),
            ("중간이 빈 줄(N2 가 빔)", ["*SET_SEGMENT", card([7]), card([sk[0][0], ""] + sk[0][2:])], "*SET_SEGMENT", 0),
            ("5 절점 면", ["*LOAD_SEGMENT_NONUNIFORM", card([1, 1.0]), card(sk[0] + [E[1][1][0] if E[1][1][0] not in sk[0] else E[1][1][6]]), card([1.0] * 5)], "5 절점", None),
            ("매개변수로 적은 절점(&n1)", ["*PARAMETER", "I n1      %10d" % sk[0][0], "*SET_SEGMENT", card([7]), card(["&n1"] + sk[0][1:])], "*SET_SEGMENT", 0)]:
        write(os.path.join(d, "e.k"), put(t, extra))
        for label, f in [("출력 z", ["--flip-z"]), ("입력 z", ["--flip-input-z"])]:
            rm(d, "o.k")
            rc, out = run(binary, d, "map", *f, "arc.k", "e.k", "o.k")
            check("E ★%s · %s — rc 1 · 산출 없음 · 까닭" % (name, label), rc == 1 and not os.path.exists(os.path.join(d, "o.k")) and word in out and "출력 파일을 쓰지 않았습니다" in out, "rc %d\n%s" % (rc, out[-400:]))
        for label, f in [("뒤집지 않음", []), ("출력 xz", ["--flip-x", "--flip-z"]), ("입력 z + 출력 z", ["--flip-input-z", "--flip-z"])]:
            rc, out = run(binary, d, "map", *f, "arc.k", "e.k", "o.k")
            check("E %s · %s — 비치지 않으면 그대로 된다" % (name, label), rc == 0, "rc %d\n%s" % (rc, out[-300:]))
    write(os.path.join(d, "e.k"), put(t, seg_set(sk) + load("EF1") + ["*SET_SEGMENT_GENERAL", card([9]), card(["ALL"])]))
    rc, out = run(binary, d, "map", "--flip-z", "arc.k", "e.k", "o.k")
    check("E 첫째 변(EF1) · 바깥 면을 LS-DYNA 가 만드는 옵션(ALL)은 막지 않는다", rc == 0, out[-300:])


def others(binary, d):
    print("F force-positive · G 요소의 면이 아닌 면 · H replace · 고리")
    # 감김이 거꾸로인 요소가 섞인 평판 — 감김만 고치면(형상은 그대로) 면은 그대로여야 한다
    t = W.shape("hex")
    P, E = W.parse_text(t)
    sk = skin(P, E)
    out_lines, on = [], False
    for l in t.split("\n"):
        if l[:1] == "*": on = l.startswith("*ELEMENT")
        elif on and l.strip() and int(l[:8]) % 3 == 0: l = l[:16] + l[48:80] + l[16:48]
        out_lines.append(l)
    write(os.path.join(d, "f.k"), put("\n".join(out_lines), seg_set(sk)))
    for label, f, want in [("그대로", [], 0), ("--force-positive", ["--force-positive"], 0), ("--flip-z", ["--flip-z"], len(sk)), ("--force-positive --flip-z", ["--force-positive", "--flip-z"], len(sk))]:
        rc, out = run(binary, d, "map", *f, "arc.k", "f.k", "o.k")
        r = compare(os.path.join(d, "f.k"), os.path.join(d, "o.k")) if rc == 0 else None
        check("F ★감김이 섞인 평판 · %s — 면은 형상이 비쳤을 때만 뒤집힌다" % label, rc == 0 and r == (len(sk), 0, 0, want, 0), "%s\n%s" % (r, out[-300:]))
    # 두 요소에 걸친 면(가운데 절점을 건너뛴 큰 면)과 어느 요소에도 없는 절점의 면
    at = {tuple(round(x, 4) for x in p): i for i, p in P.items()}
    big = [at[(0.0, 0.0, 4.0)], at[(20.0, 0.0, 4.0)], at[(20.0, 4.0, 4.0)], at[(0.0, 4.0, 4.0)]]
    lone = {9001: (1.0, 1.0, 9.0), 9002: (2.0, 1.0, 9.0), 9003: (2.0, 2.0, 9.0), 9004: (1.0, 2.0, 9.0)}
    g = t.replace("*ELEMENT_SOLID", "".join("%8d%16.9f%16.9f%16.9f\n" % (i, *p) for i, p in lone.items()) + "*ELEMENT_SOLID")
    write(os.path.join(d, "g.k"), put(g, seg_set([big, list(lone)])))
    rc, out = run(binary, d, "map", "--flip-z", "straight.k", "g.k", "o.k")
    S = segments(os.path.join(d, "o.k"))
    P1, _ = parse(os.path.join(d, "o.k"))
    a0, a1 = area(P, big), area(P1, S[0][2])
    check("G ★두 요소에 걸친 면 — 그 절점의 솔리드가 모두 비쳤으면 뒤집는다", rc == 0 and max(abs(a - b) for a, b in zip((a0[0], a0[1], -a0[2]), a1)) < 1e-5, "%s %s" % (a0, a1))
    check("G ★솔리드에 붙지 않은 면은 그대로 두고 말한다", S[1][2] == list(lone) and any("9001-9002-9003-9004" in l for l in out.split("\n")), out[-500:])
    rc, out = run(binary, d, "map", "straight.k", "g.k", "o.k")
    check("G 비치지 않으면 솔리드에 붙지 않은 면을 말하지 않는다", rc == 0 and "9001-9002" not in out, out[-500:])
    line = [card([sk[0][0], sk[0][1]]), card([sk[0][0], sk[0][1], sk[0][1], sk[0][1]])]   # 2 차원 덱의 선분 — 면이 아니다
    write(os.path.join(d, "g.k"), put(t, ["*SET_SEGMENT", card([7])] + line))
    rc, out = run(binary, d, "map", "--flip-z", "straight.k", "g.k", "o.k")
    check("G 두 절점 선분은 그대로 둔다", rc == 0 and "\n".join(line) + "\n*END" in open(os.path.join(d, "o.k")).read(), "rc %d\n%s" % (rc, out[-400:]))
    # 두께가 곡률 반지름보다 큰 기준(R = 1.2 · 두께 4) — 안쪽 층만 뒤집혀 나온다. 면마다 제 솔리드를 따르고, 두 층에 걸친 면은 정하지 못한다
    F = W.Deck((2.0, 12.0, 4.0), (4, 3, 4))
    for i, p in F.P.items():
        a, r = p[0] / 1.2, 1.2 + p[2] - 2.0
        F.P[i] = [r * math.sin(a), p[1], r * math.cos(a) - 1.2]
    write(os.path.join(d, "fold.k"), F.text([("*ELEMENT_SOLID", [l for k, c in enumerate(F.cells) for l in W.one(k + 1, c)])]))
    t4 = W.shape("hex", n=(4, 3, 4))
    P4, E4 = W.parse_text(t4)
    at4 = {tuple(round(x, 4) for x in p): i for i, p in P4.items()}
    wide = [at4[(0.0, 0.0, 4.0)], at4[(10.0, 0.0, 4.0)], at4[(10.0, 8.0, 4.0)], at4[(0.0, 8.0, 4.0)]]
    s4 = skin(P4, E4)
    write(os.path.join(d, "g.k"), put(t4, seg_set(s4 + [wide])))
    for label, f in [("그대로", []), ("--flip-z", ["--flip-z"])]:
        rc, out = run(binary, d, "map", *f, "fold.k", "g.k", "o.k")
        r = compare(os.path.join(d, "g.k"), os.path.join(d, "o.k")) if rc == 0 else (0,) * 5
        check("G ★한 덱에 뒤집힌 솔리드와 그대로인 솔리드 · %s — 면마다 제 솔리드를 따른다" % label, rc == 0 and r[:3] == (len(s4) + 1, 0, 0) and 0 < r[3] < len(s4), "%s\n%s" % (r, out[-300:]))
        check("G ★둘에 걸친 면 · %s — 정하지 못해 그대로 두고 말한다" % label, rc == 0 and segments(os.path.join(d, "o.k"))[-1][2] == wide and
              any("%d-%d-%d-%d" % tuple(wide) in l and "면 1 개" in l for l in out.split("\n")), out[-500:])
    # replace — 다른 파트의 면은 그대로(그 파트는 비치지 않는다)
    write(os.path.join(d, "shell.k"), W.shell_arc())
    base = W.shape("hex", (40.0, 12.0, 4.0), (8, 3, 2))
    Pb, Eb = W.parse_text(base)
    n, e = max(Pb), max(Eb)
    second = ["%8d%16.9f%16.9f%16.9f" % (i + n, p[0], p[1], p[2] + 30.0) for i, p in sorted(Pb.items())]
    elems = [W.ints([k + e, 2] + [x + n for x in v[1]]) for k, v in sorted(Eb.items())]
    faces2 = [[x + n for x in f] for f in skin(Pb, Eb)]
    m = put(base, ["*NODE"] + second + ["*ELEMENT_SOLID"] + elems + ["*PART", "other", card([2, 1, 1])] + seg_set(faces2, 5))
    write(os.path.join(d, "model.k"), m)
    det = W.shape("hex")
    Pd, Ed = W.parse_text(det)
    det = "\n".join(("%8d%16.9f%16.9f%16.9f" % (int(l[:8]), *[Pd[int(l[:8])][k] - (2.0 if k == 2 else 0.0) for k in range(3)])) if on_node else l for on_node, l in W.node_lines(det)) + "\n"
    write(os.path.join(d, "det.k"), put(det, seg_set(skin(Pd, Ed), 6)))
    for label, y in [("flip_z", "    flip_z: true\n"), ("flip_input_z", "    flip_input_z: true\n")]:
        write(os.path.join(d, "a.yaml"), "base_model: model.k\noutput: a.k\noperations:\n  - type: replace\n    target_pid: 1\n    shell_bent: shell.k\n    detail_flat: det.k\n%s" % y)
        rm(d, "a.k")
        rc, out = run(binary, d, "assemble", "a.yaml")
        S = segments(os.path.join(d, "a.k")) if rc == 0 else []
        check("H replace %s — 비치지 않은 파트의 면은 그대로 · 상세 덱의 면은 옮기지 않는다(예전 그대로)" % label,
              rc == 0 and [s[2] for s in S] == [s[2] for s in segments(os.path.join(d, "model.k"))] and all(s[1] == 5 for s in S), "rc %d %d\n%s" % (rc, len(S), out[-400:]))
    # 고리 prestress — 메시 사본(map 산출과 다른 이름)도 뒤집은 면을 싣는다
    write(os.path.join(d, "s.k"), put(W.shape("hex"), seg_set(sk)))
    write(os.path.join(d, "m.yaml"), "bent: arc.k\nflat: s.k\noutput: m.k\nflip_z: true\nprestress:\n  enabled: true\n  output: m.dynain\n")
    rc, out = run(binary, d, "map", "m.yaml")
    r = compare(os.path.join(d, "s.k"), os.path.join(d, "m.k")) if rc == 0 else None
    check("H ★고리 prestress(YAML flip_z) — map 산출의 면 방향 그대로", rc == 0 and r == (len(sk), 0, 0, len(sk), 0), "%s\n%s" % (r, out[-400:]))
    # 셸이 든 평판은 map 이 예전부터 받지 않는다 — 셸 면과 솔리드 면이 섞일 자리가 없다
    write(os.path.join(d, "q.k"), put(W.shape("hex"), ["*ELEMENT_SHELL", W.ints([900, 1] + sk[0])] + seg_set(sk)))
    rc, out = run(binary, d, "map", "--flip-z", "arc.k", "q.k", "q_o.k")
    check("G 셸이 든 평판은 예전부터 rc 1 · 산출 없음", rc == 1 and not os.path.exists(os.path.join(d, "q_o.k")), out[-300:])


def main():
    if len(sys.argv) < 2:
        print(__doc__); return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="flipseg_")
    try:
        shapes(binary, root); cards(binary, root); includes(binary, root); refusals(binary, root); others(binary, root)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("\n%d OK · %d FAIL" % (len(W.OKS), len(W.FAILS)))
    for f in W.FAILS: print("FAIL " + f)
    return 1 if W.FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
