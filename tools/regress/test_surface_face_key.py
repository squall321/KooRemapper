#!/usr/bin/env python3
# 겉면 뽑기가 맞닿은 사면체 · 쐐기의 삼각 면(안쪽 면)을 겉면으로 세지 않는지 보는 회귀 시험(12차 K23 갈래가 찾은 결함 · 2026-12-19 고침)
"""겉면 뽑기의 면 열쇠(2026-12-19 · 사용자 결정 「계속 모두 고친다」 — 12차 K23 갈래가 boundary 말뭉치에서 찾음).

왜 이 시험이 있나.

  솔리드 파트의 겉면은 「요소 하나에만 나온 면」 이다. 면을 셀 때 쓰는 열쇠가 절점 번호를 정렬만 했는데, `Element::getFaceNodeIds` 는
  삼각 면을 `[a,b,c,c]` 로 주고 어느 꼭짓점이 겹치는지가 요소마다 달랐다 — 맞닿은 두 사면체(· 사면체와 쐐기)의 같은 면이 {1,2,2,3} ·
  {1,2,3,3} 처럼 다른 열쇠가 돼 안쪽 면이 겉면으로 두 번 세어졌다(rc 0 · 말 없음). 그 면을 boundary(-z 45° 에 안쪽 면 1-2-3) · load(압력
  세그먼트) · rbe(면마다 구속) · contact(as_segment 의 SET_SEGMENT — assemble 과 contact 명령 둘) · extract-surface(셸)가 골랐다.
  이제 열쇠는 겹친 꼭짓점을 걷은 꼴(삼각 면은 세 꼭짓점 · `topo::faceKey`)이다 — offset 은 2026-12-04(D13)에 같은 고침을 받았다.

무엇을 보나(덱 넷 — 두 사면체 · 사면체 + 쐐기 · 육면체 + 쐐기(맞닿은 면이 사변형 — 예전에도 맞았다) · 10 절점 사면체 둘).
  F-1 ★boundary ±z 45°(바깥 법선이 그쪽을 향하는 면만 — 2026-12-23 사용자 결정. 예전엔 양쪽 면을 다 골랐다) — 두 사면체 · 10 절점은 양쪽 다
      고를 면이 없다(rc 1 · 출력 없음) · 사면체 + 쐐기는 +z 에 쐐기 윗면만(-z 는 rc 1 — 안쪽 면 1-2-3 을 고르면 rc 0 이 된다) · 육면체 + 쐐기는
      +z 에 윗면 · -z 에 바닥 면
  F-2 ★load 압력(각도 180° — 겉면 전체) — 세그먼트 수 = 겉면 수 · 안쪽 면이 없다
  F-3 ★rbe2 face(면 전체) — 구속 수 = 겉면 수
  F-4 ★assemble contact(as_segment) — slave SET_SEGMENT 수 = 겉면 수
  F-5 ★contact 명령(as_segment) — slave SET_SEGMENT 수 = 겉면 수
  F-6 ★extract-surface --face all — 셸 수 = 겉면 수
  F-7 ★assemble extract_surface(face all) — 셸 수 = 겉면 수
  F-8 10 절점 사면체 boundary 면 전체 — 삼각 2차 면의 중간절점(D1)을 같은 열쇠로 찾는다
  F-9 ★disconnect 쐐기 + 사면체(사용자 결정 F1 (나)) — 쐐기 번호 둘(`1 2 3 3 6 7 8 8` · `2 3 1 1 7 8 6 6`) × czm · mefem · full 모두 맞닿은 면 1 · 새 절점 3
  F-10 disconnect 접힌 모서리만 나눈 두 쐐기 — 선은 사이 면이 아니다(rc 1 · 예전엔 넓이 0 의 접착 요소 · rc 0)
  F-11 disconnect 쐐기 + 사면체 + 삼각 셸(N4 = 0) — 정본 열쇠의 0 칸을 사이 절점으로 세지 않는다
  F-12 ★czm 삼각 사이 면의 접착 요소 꼴(사용자 결정 Q4) — 쐐기가 낮은 PID · 쐐기 번호 셋 × 이웃 둘 — 겹친 꼭짓점이 N3 = N4 · N7 = N8
  F-13 ★절점 칸이 0 인 요소 — disconnect full rc 1(예전엔 절점 0 사본 · rc 0) · 없는 번호는 정의되지 않은 절점 관문 그대로
  시작 판(021bcf51)에서 빨강 — 시험 끝에 센다.

usage: test_surface_face_key.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-600:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def f10(*v):
    return "".join("%10s" % x for x in v)


# 덱 넷 — 파트 1 이 대상(안쪽 면 하나 또는 없음) · 파트 2 는 멀리 떨어진 사면체 하나(contact 의 master)
P = {1: (0, 0, 0), 2: (1, 0, 0), 3: (0, 1, 0), 4: (0.3, 0.3, 1), 5: (0.3, 0.3, -1),
     6: (0, 0, 1), 7: (1, 0, 1), 8: (0, 1, 1), 9: (0, -1, 0), 10: (1, -1, 0), 11: (1, -1, 1), 12: (0, -1, 1),
     21: (5, 0, 0), 22: (6, 0, 0), 23: (5, 1, 0), 24: (5, 0, 1)}
TET = lambda a, b, c, d: [a, b, c, d, d, d, d, d]
WEDGE = lambda a, b, c, d, e, f: [a, b, c, c, d, e, f, f]
DECKS = {   # 이름 → (파트 1 요소들, 겉면 수(새) · 안쪽 삼각 면(없으면 None))
    "tt": ([TET(1, 2, 3, 4), TET(1, 3, 2, 5)], 6, (1, 2, 3)),
    "tw": ([WEDGE(1, 2, 3, 6, 7, 8), TET(1, 3, 2, 5)], 7, (1, 2, 3)),
    "hw": ([WEDGE(1, 2, 3, 6, 7, 8), [9, 10, 2, 1, 12, 11, 7, 6]], 9, None),
    "t10": (None, 6, (1, 2, 3)),
}
MID = {}   # 10 절점 사면체의 중간절점 — 모서리 → 번호


def t10_nodes(t):
    """LS-DYNA 10 절점 사면체 차례(Vol_I R16 그림 19-31) N5 = 1-2 · N6 = 2-3 · N7 = 3-1 · N8 = 2-4 · N9 = 3-4 · N10 = 1-4"""
    a, b, c, d = t
    out = []
    for e in ((a, b), (b, c), (c, a), (b, d), (c, d), (a, d)):
        k = tuple(sorted(e))
        if k not in MID:
            MID[k] = 100 + len(MID)
            P[MID[k]] = tuple((P[k[0]][i] + P[k[1]][i]) / 2 for i in range(3))
        out.append(MID[k])
    return [a, b, c, d] + out


def deck(kind):
    els = DECKS[kind][0]
    L = ["*KEYWORD", "*NODE"]
    solid10 = []
    if kind == "t10":
        solid10 = [t10_nodes((1, 2, 3, 4)), t10_nodes((1, 3, 2, 5))]
    used = sorted({n for e in (els or []) for n in e} | {n for e in solid10 for n in e} | {21, 22, 23, 24})
    L += ["%8d%16.6f%16.6f%16.6f" % (n, *P[n]) for n in used]
    eid = 0
    if els:
        L.append("*ELEMENT_SOLID")
        for e in els:
            eid += 1
            L.append("%8d%8d" % (eid, 1) + "".join("%8d" % n for n in e))
    if solid10:
        L.append("*ELEMENT_SOLID")
        for e in solid10:
            eid += 1
            L += ["%8d%8d" % (eid, 1), "".join("%8d" % n for n in e)]
    L.append("*ELEMENT_SOLID")
    L.append("%8d%8d" % (eid + 1, 2) + "".join("%8d" % n for n in TET(21, 22, 23, 24)))
    for pid in (1, 2):
        L += ["*PART", "part%d" % pid, f10(pid, 1, 1)]
    L += ["*SECTION_SOLID", f10(1, 16 if kind == "t10" else 1), "*MAT_ELASTIC", f10(1, "7.85E-9", "210000.0", "0.3"), "*END", ""]
    return "\n".join(L)


def blocks(path):
    out, kw = {}, None
    for l in open(path, encoding="utf-8", errors="replace").read().split("\n"):
        if l.startswith("*"):
            kw = l.split()[0].upper()
            out.setdefault(kw, []).append([])
            continue
        if kw and l.strip() and not l.startswith("$"):
            out[kw][-1].append(l.rstrip())
    return out


def all_seg_sets(path):
    out = []
    for kw, lst in blocks(path).items():
        if not kw.startswith("*SET_SEGMENT"):
            continue
        title = "_TITLE" in kw
        for blk in lst:
            rows = blk[2:] if title else blk[1:]
            ss = []
            for r in rows:
                try:
                    v = [int(r[k:k + 10]) for k in range(0, 40, 10)]
                except ValueError:
                    continue
                ss.append(tuple(v))
            out.append(ss)
    return out


def has_face(ss, tri):
    return any(set(s) == set(tri) for s in ss)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="facekey_")
    try:
        for kind in ("tt", "tw", "hw", "t10"):
            nf, inner = DECKS[kind][1], DECKS[kind][2]
            d = os.path.join(root, kind)
            os.makedirs(d)
            open(os.path.join(d, "m.k"), "w").write(deck(kind))
            print("[%s] 겉면 %d · 안쪽 면 %s" % (kind, nf, inner))
            # F-1 boundary ±z 45° — 바깥 법선이 그쪽을 향하는 면만
            for sgn, table in ((-1, {"tt": set(), "tw": set(), "hw": {1, 2, 3, 9, 10}, "t10": set()}),
                               (1, {"tt": set(), "tw": {6, 7, 8}, "hw": {6, 7, 8, 11, 12}, "t10": set()})):
                out = os.path.join(d, "b%+d.k" % sgn)
                open(os.path.join(d, "b.yaml"), "w").write("model: m.k\noutput: %s\nboundaries:\n  - part: 1\n    dof: xyz\n    direction: [0, 0, %d]\n"
                                                            "    select: direction\n    angle: 45.0\n" % (os.path.basename(out), sgn))
                rc, con = run(binary, d, "boundary", "b.yaml")
                members = set()
                for b in (blocks(out).get("*SET_NODE_LIST_TITLE", []) if os.path.exists(out) else []):
                    for r in b[2:]:
                        members |= {int(r[k:k + 10]) for k in range(0, len(r), 10) if r[k:k + 10].strip()}
                want = table[kind]
                check("F-1 %s boundary %+dz 45° — %s(안쪽 면을 고르지 않는다)" % (kind, sgn, "세트 절점 %s" % sorted(want) if want else "면 없음 rc 1 · 출력 없음"),
                      (rc == 0 and members == want) if want else (rc == 1 and not os.path.exists(out)), (rc, sorted(members), con[-300:]))
            if kind == "t10":   # F-8 boundary 면 전체 — 삼각 2차 면의 중간절점(결정 D1)도 같은 열쇠로 찾는다
                open(os.path.join(d, "ba.yaml"), "w").write("model: m.k\noutput: ba.k\nboundaries:\n  - part: 1\n    dof: xyz\n    select: all\n")
                rc, con = run(binary, d, "boundary", "ba.yaml")
                members = set()
                for b in (blocks(os.path.join(d, "ba.k")).get("*SET_NODE_LIST_TITLE", []) if rc == 0 else []):
                    for r in b[2:]:
                        members |= {int(r[k:k + 10]) for k in range(0, len(r), 10) if r[k:k + 10].strip()}
                check("F-8 t10 boundary 면 전체 — 코너 5 + 중간절점 9(글 「2차 중간절점 9 포함」)",
                      rc == 0 and len(members) == 14 and "(2차 중간절점 9 포함)" in con, (rc, sorted(members), con[-300:]))
            # F-2 load 압력 — 겉면 전체
            open(os.path.join(d, "l.yaml"), "w").write("model: m.k\noutput: l.k\nloads:\n  - part: 1\n    mode: pressure\n    value: 1.0\n"
                                                        "    direction: [0, 0, 1]\n    angle: 180.0\n    curve:\n      - [0.0, 0.0]\n      - [0.01, 1.0]\n")
            rc, con = run(binary, d, "load", "l.yaml")
            ss = all_seg_sets(os.path.join(d, "l.k")) if rc == 0 else []
            n = sum(len(x) for x in ss)
            check("F-2 %s load 압력(겉면 전체) — 세그먼트 %d = 겉면 %d · 안쪽 면 없음" % (kind, n, nf),
                  rc == 0 and n == nf and not (inner and any(has_face(x, inner) for x in ss)), (rc, n, con[-300:]))
            # F-3 rbe2 face — 면마다 구속
            open(os.path.join(d, "r.yaml"), "w").write("model: m.k\noutput: r.k\nrbe:\n  - part: 1\n    select: all\n    type: rbe2\n    mode: face\n")
            rc, con = run(binary, d, "rbe", "r.yaml")
            m = re.search(r"Created (\d+) constraint", con)
            check("F-3 %s rbe2 face(면 전체) — 구속 %s = 겉면 %d" % (kind, m.group(1) if m else "?", nf),
                  rc == 0 and m and int(m.group(1)) == nf, (rc, con[-300:]))
            # F-4 assemble contact as_segment · F-5 contact 명령 as_segment
            body = ("    type: automatic_surface_to_surface\n    slave: { pid: 1, as_segment: true }\n    master: { pid: 2, as_segment: true }\n")
            open(os.path.join(d, "a.yaml"), "w").write("base_model: m.k\noutput: a\noperations:\n  - type: contact\n    contacts:\n      - action: create\n" +
                                                        "".join("    " + l + "\n" for l in body.rstrip("\n").split("\n")))
            rc, con = run(binary, d, "assemble", "a.yaml")
            ss = all_seg_sets(os.path.join(d, "a.k")) if rc == 0 else []
            sizes = sorted(len(x) for x in ss)
            check("F-4 %s assemble contact(as_segment) — slave 세그먼트 %d = 겉면 %d(master 4)" % (kind, max(sizes) if sizes else -1, nf),
                  rc == 0 and sizes == sorted([nf, 4]) and not (inner and any(has_face(x, inner) for x in ss)), (rc, sizes, con[-300:]))
            open(os.path.join(d, "c.yaml"), "w").write("model: m.k\noutput: c.k\ncontacts:\n  - action: create\n" + body)
            rc, con = run(binary, d, "contact", "c.yaml")
            ss = all_seg_sets(os.path.join(d, "c.k")) if rc == 0 else []
            sizes = sorted(len(x) for x in ss)
            check("F-5 %s contact 명령(as_segment) — slave 세그먼트 %d = 겉면 %d(master 4)" % (kind, max(sizes) if sizes else -1, nf),
                  rc == 0 and sizes == sorted([nf, 4]) and not (inner and any(has_face(x, inner) for x in ss)), (rc, sizes, con[-300:]))
            # F-6 extract-surface --face all
            rc, con = run(binary, d, "extract-surface", "m.k", "e.k", "--pid", "1", "--face", "all", "--output-pid", "10", "--thickness", "0.5")
            m = re.search(r"Extracted (\d+) surface faces", con)
            check("F-6 %s extract-surface --face all — 셸 %s = 겉면 %d" % (kind, m.group(1) if m else "?", nf),
                  rc == 0 and m and int(m.group(1)) == nf, (rc, con[-300:]))
            # F-7 assemble extract_surface(face all) — 새 셸 파트 50 의 셸 수
            open(os.path.join(d, "x.yaml"), "w").write("base_model: m.k\noutput: x\noperations:\n  - type: extract_surface\n    target_pid: 1\n"
                                                        "    face: all\n    output_pid: 50\n    thickness: 0.5\n")
            rc, con = run(binary, d, "assemble", "x.yaml")
            shells = 0
            if rc == 0:
                for blk in blocks(os.path.join(d, "x.k")).get("*ELEMENT_SHELL", []):
                    shells += sum(1 for r in blk if len(r) >= 16 and r[8:16].strip() == "50")
            check("F-7 %s assemble extract_surface(face all) — 셸 %d = 겉면 %d" % (kind, shells, nf), rc == 0 and shells == nf, (rc, con[-300:]))
        # F-9 disconnect — 쐐기(파트 1) + 사면체(파트 2)가 삼각 면 1-2-3 을 나눔. 쐐기 번호 둘(겹친 꼭짓점이 가장 큰 번호 · 아닌 번호) × czm · mefem · full
        print("[disconnect] 쐐기 + 사면체")
        for wtag, wedge in (("a", WEDGE(1, 2, 3, 6, 7, 8)), ("b", WEDGE(2, 3, 1, 7, 8, 6))):
            d = os.path.join(root, "disc_" + wtag)
            os.makedirs(d)
            L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (n, *P[n]) for n in (1, 2, 3, 5, 6, 7, 8)] + ["*ELEMENT_SOLID"]
            L.append("%8d%8d" % (1, 1) + "".join("%8d" % n for n in wedge))
            L.append("%8d%8d" % (2, 2) + "".join("%8d" % n for n in TET(1, 3, 2, 5)))
            L += ["*PART", "w", f10(1, 1, 1), "*PART", "t", f10(2, 1, 1), "*SECTION_SOLID", f10(1, 1), "*MAT_ELASTIC", f10(1, "7.85E-9", "210000.0", "0.3"),
                  "*END", ""]
            open(os.path.join(d, "m.k"), "w").write("\n".join(L))
            for mode in ("czm", "mefem", "full"):
                open(os.path.join(d, mode + ".yaml"), "w").write("base_model: m.k\noutput: o_%s\noperations:\n  - type: disconnect\n    mode: %s\n"
                                                                 "    target_pid: 0\n" % (mode, mode))
                rc, con = run(binary, d, "assemble", mode + ".yaml")
                if mode == "full":
                    ok = rc == 0 and "Disconnect (full): 2 elements, 3 new nodes" in con
                else:
                    ok = rc == 0 and ("Disconnect (%s): 1 interface faces, 3 new nodes" % mode) in con
                if ok and mode == "czm":   # 접착 요소의 아랫면 절점 = 맞닿은 면 1 2 3
                    rows = [r for b in blocks(os.path.join(d, "o_czm.k")).get("*ELEMENT_SOLID", []) for r in b if r[8:16].strip() == "3"]
                    ok = len(rows) == 1 and {int(rows[0][16 + 8 * k:24 + 8 * k]) for k in range(4)} == {1, 2, 3}
                check("F-9 disconnect %s 쐐기 %s + 사면체 — 맞닿은 삼각 면 1 개 · 새 절점 3%s" % (mode, " ".join(map(str, wedge)), " · 접착 요소 아랫면 1 2 3" if mode == "czm" else ""),
                      ok, (rc, con[-300:]))
        # F-11 쐐기 + 사면체 + 다른 파트의 삼각 셸 둘(N4 = 0) — 정본 열쇠의 0 칸을 사이 절점으로 세지 않는다(세면 절점 0 의 사본이 생긴다)
        d = os.path.join(root, "disc_tria0")
        os.makedirs(d)
        P.update({41: (5, 5, 0), 42: (6, 5, 0), 43: (5, 6, 0), 44: (8, 5, 0), 45: (9, 5, 0), 46: (8, 6, 0)})
        L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (n, *P[n]) for n in (1, 2, 3, 5, 6, 7, 8, 41, 42, 43, 44, 45, 46)] + ["*ELEMENT_SOLID"]
        L.append("%8d%8d" % (1, 1) + "".join("%8d" % n for n in WEDGE(2, 3, 1, 7, 8, 6)))
        L.append("%8d%8d" % (2, 2) + "".join("%8d" % n for n in TET(1, 3, 2, 5)))
        L += ["*ELEMENT_SHELL", "%8d%8d%8d%8d%8d%8d" % (3, 3, 41, 42, 43, 0), "%8d%8d%8d%8d%8d%8d" % (4, 4, 44, 45, 46, 0)]
        L += ["*PART", "w", f10(1, 1, 1), "*PART", "t", f10(2, 1, 1), "*PART", "s3", f10(3, 2, 1), "*PART", "s4", f10(4, 2, 1),
              "*SECTION_SOLID", f10(1, 1), "*SECTION_SHELL", f10(2, 2), f10("1.0", "1.0", "1.0", "1.0"),
              "*MAT_ELASTIC", f10(1, "7.85E-9", "210000.0", "0.3"), "*END", ""]
        open(os.path.join(d, "m.k"), "w").write("\n".join(L))
        open(os.path.join(d, "c.yaml"), "w").write("base_model: m.k\noutput: o\noperations:\n  - type: disconnect\n    mode: czm\n    target_pid: 0\n")
        rc, con = run(binary, d, "assemble", "c.yaml")
        check("F-11 disconnect czm 쐐기 + 사면체 + 삼각 셸(N4 = 0) 둘 — 새 절점 3(열쇠의 0 칸은 절점이 아니다)",
              rc == 0 and "Disconnect (czm): 1 interface faces, 3 new nodes" in con, (rc, con[-300:]))
        # F-10 접힌 모서리(3-8)만 나눈 두 쐐기 — 선은 면이 아니다(예전엔 넓이 0 의 접착 요소를 지었다 · rc 0)
        P.update({31: (-1, 1.5, 0), 32: (-1, 0.5, 0), 36: (-1, 1.5, 1), 37: (-1, 0.5, 1)})
        d = os.path.join(root, "disc_edge")
        os.makedirs(d)
        L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (n, *P[n]) for n in (1, 2, 3, 6, 7, 8, 31, 32, 36, 37)] + ["*ELEMENT_SOLID"]
        L.append("%8d%8d" % (1, 1) + "".join("%8d" % n for n in WEDGE(1, 2, 3, 6, 7, 8)))
        L.append("%8d%8d" % (2, 2) + "".join("%8d" % n for n in WEDGE(31, 32, 3, 36, 37, 8)))
        L += ["*PART", "w1", f10(1, 1, 1), "*PART", "w2", f10(2, 1, 1), "*SECTION_SOLID", f10(1, 1), "*MAT_ELASTIC", f10(1, "7.85E-9", "210000.0", "0.3"),
              "*END", ""]
        open(os.path.join(d, "m.k"), "w").write("\n".join(L))
        for mode in ("czm", "mefem"):
            open(os.path.join(d, mode + ".yaml"), "w").write("base_model: m.k\noutput: o_%s\noperations:\n  - type: disconnect\n    mode: %s\n"
                                                             "    target_pid: 0\n" % (mode, mode))
            rc, con = run(binary, d, "assemble", mode + ".yaml")
            check("F-10 disconnect %s 접힌 모서리만 나눈 두 쐐기 — 「no inter-part faces found」 rc 1(선을 사이 면으로 보지 않는다)" % mode,
                  rc == 1 and "no inter-part faces found" in con and not os.path.exists(os.path.join(d, "o_%s.k" % mode)), (rc, con[-300:]))
        # F-12 삼각 사이 면의 접착 요소 꼴(사용자 결정 Q4) — 쐐기가 낮은 PID · 쐐기 번호 셋 × 이웃(사면체 · 아래 쐐기) — N3 = N4 · N7 = N8
        print("[disconnect] 접착 요소 꼴")
        P.update({51: (0, 0, -1), 52: (1, 0, -1), 53: (0, 1, -1)})
        for wtag, wedge in (("a", WEDGE(1, 2, 3, 6, 7, 8)), ("b", WEDGE(2, 3, 1, 7, 8, 6)), ("c", WEDGE(3, 1, 2, 8, 6, 7))):
            for nb, nbel, nbn in (("tet", TET(1, 3, 2, 5), (5,)), ("wedge", WEDGE(51, 52, 53, 1, 2, 3), (51, 52, 53))):
                d = os.path.join(root, "coh_%s_%s" % (wtag, nb))
                os.makedirs(d)
                L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (n, *P[n]) for n in sorted((1, 2, 3, 6, 7, 8) + nbn)] + ["*ELEMENT_SOLID"]
                L.append("%8d%8d" % (1, 1) + "".join("%8d" % n for n in wedge))
                L.append("%8d%8d" % (2, 2) + "".join("%8d" % n for n in nbel))
                L += ["*PART", "w", f10(1, 1, 1), "*PART", "n", f10(2, 1, 1), "*SECTION_SOLID", f10(1, 1),
                      "*MAT_ELASTIC", f10(1, "7.85E-9", "210000.0", "0.3"), "*END", ""]
                open(os.path.join(d, "m.k"), "w").write("\n".join(L))
                open(os.path.join(d, "c.yaml"), "w").write("base_model: m.k\noutput: o\noperations:\n  - type: disconnect\n    mode: czm\n    target_pid: 0\n")
                rc, con = run(binary, d, "assemble", "c.yaml")
                rows = [r for b in (blocks(os.path.join(d, "o.k")).get("*ELEMENT_SOLID", []) if rc == 0 else []) for r in b if r[8:16].strip() == "3"]
                v = [int(rows[0][16 + 8 * k:24 + 8 * k]) for k in range(8)] if len(rows) == 1 else []
                check("F-12 czm 쐐기 %s + %s(쐐기가 낮은 PID) — 접착 요소 %s 가 N3 = N4 · N7 = N8 · 아랫면 1 2 3" % (" ".join(map(str, wedge)), nb, v),
                      rc == 0 and len(v) == 8 and v[2] == v[3] and v[6] == v[7] and set(v[:4]) == {1, 2, 3} and len(set(v[4:])) == 3, (rc, rows, con[-300:]))
        # F-13 없는 절점(0 · 덱에 없는 번호)을 가리키는 요소 — disconnect 는 rc 1(까닭 글 · 산출 없음)
        for mtag, bad in (("0", 0), ("없는 번호", 999)):
            d = os.path.join(root, "miss_" + ("z" if bad == 0 else "n"))
            os.makedirs(d)
            L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (n, *P[n]) for n in (1, 2, 3, 5, 6, 7, 8)] + ["*ELEMENT_SOLID"]
            L.append("%8d%8d" % (1, 1) + "".join("%8d" % n for n in WEDGE(1, 2, 3, 6, 7, 8)))
            L.append("%8d%8d" % (2, 2) + "".join("%8d" % n for n in [1, 3, bad, 5, 5, 5, 5, 5]))
            L += ["*PART", "w", f10(1, 1, 1), "*PART", "t", f10(2, 1, 1), "*SECTION_SOLID", f10(1, 1),
                  "*MAT_ELASTIC", f10(1, "7.85E-9", "210000.0", "0.3"), "*END", ""]
            open(os.path.join(d, "m.k"), "w").write("\n".join(L))
            open(os.path.join(d, "c.yaml"), "w").write("base_model: m.k\noutput: o\noperations:\n  - type: disconnect\n    mode: full\n    target_pid: 0\n")
            rc, con = run(binary, d, "assemble", "c.yaml")
            want = "disconnect: 요소 2 의 절점 칸이 0 이다(N3)" if bad == 0 else "disconnect: 대상 요소가 정의되지 않은 절점 1 개를 가리킨다(첫째 절점 999 · 요소 2)"
            check("F-13 disconnect full · 요소가 %s 절점을 가리킴 — rc 1 「%s」 · 산출 없음" % (mtag, want[:30]),
                  rc == 1 and want in con and not os.path.exists(os.path.join(d, "o.k")), (rc, con[-300:]))
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print()
    if FAILS:
        print("FAIL %d  (OK %d)" % (len(FAILS), len(OKS)))
        for f in FAILS:
            print("  - " + f)
        sys.exit(1)
    print("OK %d" % len(OKS))


if __name__ == "__main__":
    main()
