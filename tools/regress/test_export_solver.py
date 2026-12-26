#!/usr/bin/env python3
# export_solver — 덱을 Abaqus(.inp) · ANSYS(.cdb) · Gmsh(.msh)로 내고 따로 짠 리더로 되읽어 절점 · 연결 · 부피 · 파트 · 세트 · 표면 · 대장을 본다
"""`export_solver` 의 계약 (2026-12-22 · 솔버 내보내기 단계 1).

왜 이 시험이 있나.

  내보낸 파일은 다른 솔버가 읽는다. 절점 차례 하나가 틀려도 파일은 멀쩡해 보이고 풀이만 틀린다. 그래서 쓰는 쪽과 다른 코드로 되읽어
  (1) 요소 꼴마다 부피가 양수이고 닫힌식과 같은가 (2) 2차 요소의 중간절점이 제 변의 가운데인가 (3) 파트 · 세트가 덱과 같은가를 본다.
  그리고 이 기능의 절반은 「무엇을 못 옮겼나」 다 — 덱의 카드 블록이 하나도 빠짐없이 대장에 한 번씩 오르는지, 종료 코드와 strict 를 본다.

  A 요소 꼴 — 육면체 1 · 2차, 사면체 두 꼴 · 2차, 피라미드, 쐐기 축퇴 열두 꼴, 셸 1 · 2차, 두께 셸, 보, 점 질량
  B 번호 — 족을 건너 겹친 요소 번호(솔리드 1 · 셸 1 · 두께 셸 1 …) · 9 자리를 넘는 절점 번호
  C 세트 — 절점 · 범위 · 파트 · 합집합 · 세그먼트(면 이름 · SPOS · SNEG) · 요소 · 못 푸는 꼴 · 빈 제목 · 없는 멤버
  D 대장 — 블록 수 = 덱의 키워드 줄 수 · 모르는 키워드는 못 옮김 · 0 · 3 · 1 · strict 는 파일을 쓰지 않고 앞 파일을 그대로 둔다
  E 덱 꼴 — 인클루드 · I10 · LONG · CRLF · BOM · CP949 제목 · 칸을 어긋나게 쓴 덱 · *END 뒤
  F 거절 — 못 찾은 인클루드 · *INCLUDE_TRANSFORM · 절점 줄의 &변수 · 절점 없음 · 모르는 target · 산출이 모델
  H 셸 두께 — 요소 카드 · 층 파트 · 빈 T2 ~ T4 · 절점의 TC/RC
  I 10 절점 사면체 — 덱의 중간절점 차례(매뉴얼 · 옛 convert · 뒤섞은 차례)가 무엇이든 대상의 중간절점은 제 변의 가운데에 있다
  J 유리(페리다이나믹스) — 요소마다 따로인 같은 자리 절점을 파트 안에서만 합친다 · 세트 · 세그먼트 · 보고의 갈래와 합친 수
  K 해석 종류 — 대상이 풀지 못하는 해석이면 모델만 옮기고 파일과 보고 맨 앞에 말한다 · rc 3 · OpenRadioss 는 끝 시각을 뺀다
  L 메시만 담는 대상(Gmsh) — 재질 · 섹션 · 구속 · 하중 · 접촉은 뜻 없음 · rc 0 · strict 도 쓴다 · 몇 장인지 말한다 · 메시를 바꾸는 카드는 그대로 못 옮김
    덱 결함 — 매뉴얼에 없는 이름은 짐작하지 않고 그렇게 말한다
  M 칸 규칙 — 절점 · 요소 줄의 빈 칸은 기본값이고 뒤 값이 당겨지지 않는다 · 끝까지 수가 아닌 칸 · PID 가 없는 요소는 덱 결함이다 · N4 를 비운 삼각 셸
  N 카드 표 — 인클루드의 *KEYWORD · *END 도 오른다 · 두 번 적은 인클루드는 순환이 아니다 · 들여 쓴 키워드 · 빈 카드만 있는 접촉 · 읽은 뒤 2차로 바꾸는 셸
  O 명시 해석의 Abaqus — 10 절점 사면체는 C3D10M · Explicit 이 받지 않는 요소는 못 옮김 · 이름이 길어도 줄은 256 글자까지
  T 암호문(PGP) — 앞 카드의 자료로 읽지 않고 낸 파일에도 적지 않는다 · 자리와 그 앞 카드를 말한다 · 끝 표시가 없는 것 · 인클루드 · 자료가 모두 암호문 안에 있는 카드
  P 파일 이름 — 표지 없는 `<산출>_loads.inp` 는 덮지 않고 멈춘다 · 보고의 기본 이름은 대상마다 다르다
  G gmsh 로 되읽기(KOOREMAPPER_GMSH 가 있을 때)

usage: test_export_solver.py <KooRemapper 바이너리>
"""
import collections
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

FAILS = []
OKS = []


def check(name, cond, detail=""):
    print("  %-90s %s" % (name, "OK" if cond else "FAIL"))
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-600:]))
    return cond


# ── 되읽기 — 쓰는 쪽(src/export)과 따로 짠 리더 ────────────────────────────────────────────────

class Read:
    def __init__(self):
        self.nodes, self.elems, self.parts, self.sets, self.surf = {}, {}, collections.defaultdict(set), {}, {}
        self.mass, self.thick, self.offset, self.sec_of, self.mat_of, self.etype = {}, {}, {}, {}, {}, {}


NN = {"hex8": 8, "wedge6": 6, "pyramid5": 5, "tet4": 4, "tet10": 10, "hex20": 20, "quad4": 4, "tri3": 3, "quad8": 8, "tri6": 6,
      "line2": 2, "point1": 1}
ABQ = {"C3D8": "hex8", "C3D8R": "hex8", "C3D8I": "hex8", "COH3D8": "hex8", "SC8R": "hex8", "C3D6": "wedge6", "COH3D6": "wedge6",
       "SC6R": "wedge6", "C3D5": "pyramid5", "C3D4": "tet4", "C3D10": "tet10", "C3D10M": "tet10", "C3D20": "hex20", "S4": "quad4",
       "S4R": "quad4", "S3R": "tri3", "S8R": "quad8", "STRI65": "tri6", "B31": "line2", "MASS": "point1"}


# 재질 · 섹션 카드 — 값은 test_export_materials.py 가 본다. 여기서는 모르는 카드가 섞이지 않는지만 본다
CARDS = {"MATERIAL", "DENSITY", "ELASTIC", "SOLID SECTION", "SHELL SECTION", "TRANSVERSE SHEAR STIFFNESS", "COHESIVE SECTION", "SECTION CONTROLS"}
# 구속 · 하중 · 접촉 · 스텝 카드 — 값은 test_export_loads.py 가 본다
CARDS |= {"BOUNDARY", "EQUATION", "RIGID BODY", "TIE", "SURFACE INTERACTION", "FRICTION", "CONTACT PAIR", "AMPLITUDE", "INITIAL CONDITIONS", "STEP", "END STEP", "DYNAMIC", "STATIC", "FREQUENCY",
          "CONTACT", "CONTACT INCLUSIONS", "CONTACT EXCLUSIONS", "CONTACT PROPERTY ASSIGNMENT", "SURFACE PROPERTY ASSIGNMENT", "CLOAD", "DSLOAD", "DLOAD"}


def lines(path):
    raw = open(path, "rb").read()
    raw.decode("ascii")                       # Abaqus 는 7 비트 ASCII 만 받는다 — 세 꼴 모두 그렇게 쓴다
    return raw.decode("ascii").split("\n")


def read_inp(path):
    m, L, i, kw, par, named = Read(), lines(path), 0, None, {}, {}
    while i < len(L):
        l = L[i]
        assert len(l) <= 256, l
        if l.startswith("**") or not l.strip():
            i += 1
            continue
        if l.startswith("*"):
            while l.endswith(","):                                             # 쉼표로 끝난 키워드 줄은 다음 줄로 이어진다(UG 1.2.1)
                i += 1
                assert len(L[i]) <= 256 and L[i][:1] not in "*", L[i]
                l += L[i]
            f = [x.strip() for x in l[1:].split(",")]
            kw = f[0].upper()
            par = {k.split("=")[0].strip().upper(): (k.split("=")[1].strip() if "=" in k else "") for k in f[1:]}
            for k in ("ELSET", "NSET", "NAME"):
                assert k not in par or (len(par[k]) <= 80 and re.match(r"[A-Za-z]\w*$", par[k])), par
            i += 1
            continue
        if kw == "NODE":
            a = l.split(",")
            assert 0 < int(a[0]) < 10 ** 9 and int(a[0]) not in m.nodes, l
            m.nodes[int(a[0])] = tuple(float(x) for x in a[1:4])
        elif kw == "ELEMENT":
            rows = [l]
            while rows[-1].endswith(","):
                i += 1
                rows.append(L[i])
            for r in rows:
                assert len(r) <= 80 and len([x for x in r.split(",") if x]) <= 16, r
            a = [int(x) for x in "".join(rows).split(",") if x]
            sh = ABQ[par["TYPE"]]
            assert 0 < a[0] < 10 ** 9 and a[0] not in m.elems, a
            assert len(a) - 1 == NN[sh] or (sh == "line2" and len(a) == 4), a
            m.elems[a[0]] = (sh, tuple(a[1:1 + NN[sh]]))
            m.etype[a[0]] = par["TYPE"]
            named.setdefault(par["ELSET"], set()).add(a[0])
        elif kw == "MASS":
            for e in named[par["ELSET"]]:
                m.mass[e] = float(l.split(",")[0])
        elif kw in ("ELSET", "NSET"):
            v = [x.strip() for x in l.split(",") if x.strip()]
            assert len(v) <= 16
            for x in v:
                m.sets.setdefault(par[kw], set()).update([int(x)] if x.isdigit() else named[x])
        elif kw == "SURFACE" and par.get("TYPE") != "NODE":                  # 절점 표면은 접촉의 것이다 — test_export_loads.py 가 본다
            e, f = [x.strip() for x in l.split(",")]
            m.surf.setdefault(par["NAME"], []).append((int(e), f))
        else:
            assert kw in ("HEADING", "SURFACE") or kw in CARDS, kw
        i += 1
    for k, v in named.items():
        if re.match(r"P\d", k):
            m.parts[int(re.match(r"P(\d+)", k).group(1))] |= v
    return m


def read_cdb(path):
    m, L, i, et, reals, sec = Read(), lines(path), 0, {}, {}, 0
    while i < len(L):
        l = L[i]
        a = l.split(",")
        if a[0] == "ET":
            et[int(a[1])] = int(a[2])
        elif a[0] == "RLBLOCK":                                               # 질량의 실상수는 값 하나다. 접촉 것은 여기서 보지 않는다(test_export_loads.py)
            i += 2
            for _ in range(int(a[1])):
                i += 1
                n = int(L[i][8:16])
                if n == 1:
                    reals[int(L[i][:8])] = float(L[i][16:32])
                i += (max(n - 6, 0) + 6) // 7
        elif a[0] == "SECTYPE":
            sec = int(a[1])
        elif a[0] == "SECDATA":
            m.thick[sec] = m.thick.get(sec, 0) + float(a[1])                # 층마다 한 줄이다
        elif a[0] == "SECOFFSET":
            m.offset[sec] = ",".join(a[1:])
        elif a[0] == "NBLOCK":
            assert L[i + 1] == "(3i9,6e21.13e3)"
            for s in L[i + 2:i + 2 + int(a[4])]:
                assert len(s) == 90 and re.match(r"( *\d+){3}( *-?\d\.\d{13}E[+-]\d{3}){3}$", s), s      # e21.13e3 — 지수 세 자리
                m.nodes[int(s[:9])] = tuple(float(s[27 + 21 * q:48 + 21 * q]) for q in range(3))
            i += 2 + int(a[4])
            assert L[i] == "N,UNBL,LOC,       -1,", L[i]
        elif a[0] == "EBLOCK":
            assert L[i + 1] == "(19i9)"
            i += 2
            for _ in range(int(a[4])):
                f = [int(L[i][q:q + 9]) for q in range(0, len(L[i]), 9)]
                assert len(f) == min(11 + f[8], 19), L[i]                  # 첫 줄은 절점 여덟까지(Programmer's Reference 3.2.7)
                while len(f) < 11 + f[8]:
                    i += 1
                    f += [int(L[i][q:q + 9]) for q in range(0, len(L[i]), 9)]
                v, t, e = f[11:], et[f[1]], f[10]
                assert len(v) == f[8] and e not in m.elems, f
                if t in (170, 174, 175):                                       # 접촉 · 표적 요소 — test_export_loads.py 가 본다
                    i += 1
                    continue
                if t in (185, 190):
                    if len(set(v)) == 8:
                        sh = "hex8"
                    elif v[4] == v[5] == v[6] == v[7]:
                        sh, v = "pyramid5", v[:5]
                    else:
                        assert v[2] == v[3] and v[6] == v[7], v
                        sh, v = "wedge6", v[:3] + v[4:7]
                elif t == 205 and v[2] == v[3] and v[6] == v[7]:
                    sh, v = "wedge6", v[:3] + v[4:7]
                elif t in (186, 187, 205, 285):
                    sh = {186: "hex20", 187: "tet10", 205: "hex8", 285: "tet4"}[t]
                elif t == 181:
                    sh, v = ("tri3", v[:3]) if v[2] == v[3] else ("quad4", v)
                elif t == 281:
                    sh, v = ("tri6", v[:3] + [v[4], v[5], v[7]]) if v[2] == v[3] == v[6] else ("quad8", v)
                elif t == 188:
                    sh, v = "line2", v[:2]
                else:
                    assert t == 21, t
                    sh = "point1"
                    m.mass[e] = reals[f[2]]
                assert len(v) == NN[sh], (sh, v)
                assert t == 21 or f[2] not in reals, f                      # 솔리드가 질량의 실상수를 읽으면 모래시계 배율이 된다
                m.elems[e], m.etype[e], m.mat_of[e], m.sec_of[e] = (sh, tuple(v)), t, f[0], f[3]
                i += 1
            assert L[i].strip() == "-1", L[i]
            solids = {m.sec_of[x] for x, y in m.elems.items() if y[0] not in ("quad4", "tri3", "quad8", "tri6") and m.etype[x] != 190}
            assert not solids & set(m.thick), (solids, m.thick)             # 셸이 아닌 요소가 셸 섹션을 가리키지 않는다
        elif a[0] == "CMBLOCK":
            assert len(a[1]) <= 32 and re.match(r"[A-Za-z]\w*$", a[1]) and L[i + 1] == "(8i10)", l
            i += 2
            it, out = [], set()
            while len(it) < int(a[3]):
                it += [int(L[i][q:q + 10]) for q in range(0, len(L[i]), 10)]
                i += 1
            i -= 1
            for k, x in enumerate(it):
                out |= set(range(it[k - 1], -x + 1)) if x < 0 else {x}
            if a[2] == "ELEM" and re.match(r"P\d", a[1]):
                m.parts[int(re.match(r"P(\d+)", a[1]).group(1))] = out
            else:
                m.sets[a[1]] = out
        i += 1
    return m


GMSH = {15: "point1", 1: "line2", 2: "tri3", 3: "quad4", 4: "tet4", 5: "hex8", 6: "wedge6", 7: "pyramid5", 9: "tri6", 11: "tet10",
        16: "quad8", 17: "hex20"}
MID = {"tet10": ((0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3)), "tri6": ((0, 1), (1, 2), (2, 0)),
       "quad8": ((0, 1), (1, 2), (2, 3), (3, 0)),
       "hex20": ((0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7))}
# LS-DYNA 덱의 차례 — 10 절점 사면체만 다르다(Vol_I R16 그림 19-31 · N8 = 2-4 · N9 = 3-4 · N10 = 1-4)
DMID = dict(MID, tet10=((0, 1), (1, 2), (2, 0), (1, 3), (2, 3), (0, 3)))
# gmsh 설명서 10.2.2 의 변 표
GMID = dict(MID, tet10=((0, 1), (1, 2), (2, 0), (3, 0), (3, 2), (3, 1)),
            hex20=((0, 1), (0, 3), (0, 4), (1, 2), (1, 5), (2, 3), (2, 6), (3, 7), (4, 5), (4, 7), (5, 6), (6, 7)))


def read_msh(path):
    m, L, i, phys, ent = Read(), lines(path), 0, {}, {}
    while i < len(L):
        if L[i] == "$PhysicalNames":
            for s in L[i + 2:i + 2 + int(L[i + 1])]:
                d, t, n = s.split(" ", 2)
                phys[int(d), int(t)] = n.strip('"')
        elif L[i] == "$Entities":
            j = i + 2
            for d, c in enumerate(int(x) for x in L[i + 1].split()):
                for s in L[j:j + c]:
                    a = s.split()
                    o = 4 if d == 0 else 7
                    ent[d, int(a[0])] = [phys[d, int(x)] for x in a[o + 1:o + 1 + int(a[o])]]
                j += c
        elif L[i] == "$Nodes":
            nb, nn, lo, hi = (int(x) for x in L[i + 1].split())
            j = i + 2
            for _ in range(nb):
                d, t, _p, n = (int(x) for x in L[j].split())
                assert (d, t) in ent
                for q in range(n):
                    m.nodes[int(L[j + 1 + q])] = tuple(float(x) for x in L[j + 1 + n + q].split())
                j += 1 + 2 * n
            assert len(m.nodes) == nn and (min(m.nodes), max(m.nodes)) == (lo, hi) and L[j] == "$EndNodes"
        elif L[i] == "$Elements":
            nb, ne, lo, hi = (int(x) for x in L[i + 1].split())
            j, tags = i + 2, set()
            for _ in range(nb):
                d, t, ty, n = (int(x) for x in L[j].split())
                sh = GMSH[ty]
                for s in L[j + 1:j + 1 + n]:
                    a = [int(x) for x in s.split()]
                    c = a[1:]
                    assert len(c) == NN[sh] and a[0] not in tags
                    tags.add(a[0])
                    if sh in GMID:
                        k = NN[sh] - len(GMID[sh])
                        at = {frozenset(e): c[k + z] for z, e in enumerate(GMID[sh])}
                        c = c[:k] + [at[frozenset(e)] for e in MID[sh]]
                    names = ent[d, t]
                    if any(x.startswith(("NSET", "SEG")) for x in names):
                        for x in names:
                            if x.startswith("SEG"):
                                m.surf.setdefault(x, []).append(tuple(c))
                            else:
                                m.sets.setdefault(x, set()).add(c[0])
                        continue
                    m.elems[a[0]] = (sh, tuple(c))
                    for x in names:
                        if re.match(r"P\d", x):
                            m.parts[int(re.match(r"P(\d+)", x).group(1))].add(a[0])
                        else:
                            m.sets.setdefault(x, set()).add(a[0])
                j += 1 + n
            assert len(tags) == ne and (min(tags), max(tags)) == (lo, hi) and L[j] == "$EndElements"
        i += 1
    return m


MESH_RC = {"abaqus": 3, "ansys": 3, "gmsh": 0}      # 메시가 온전한 덱의 종료 코드 — Gmsh 에는 재질 · 섹션이 뜻이 없다(사용자 결정 2026-12-22)
READERS = {"abaqus": (".inp", read_inp), "ansys": (".cdb", read_cdb), "gmsh": (".msh", read_msh)}

# ── 기하 ──
FACES = {"tet4": ((0, 2, 1), (0, 1, 3), (1, 2, 3), (2, 0, 3)), "pyramid5": ((0, 3, 2, 1), (0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)),
         "wedge6": ((0, 2, 1), (3, 4, 5), (0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5)),
         "hex8": ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))}
FACES["tet10"], FACES["hex20"] = FACES["tet4"], FACES["hex8"]
# Abaqus UG 28.1.4 의 면 표(S1 ~)
SFACE = {"tet4": ((0, 1, 2), (0, 3, 1), (1, 3, 2), (2, 3, 0)), "pyramid5": ((0, 1, 2, 3), (0, 4, 1), (1, 4, 2), (2, 4, 3), (3, 4, 0)),
         "wedge6": ((0, 1, 2), (3, 5, 4), (0, 3, 4, 1), (1, 4, 5, 2), (2, 5, 3, 0)),
         "hex8": ((0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0))}
SFACE["tet10"], SFACE["hex20"] = SFACE["tet4"], SFACE["hex8"]


def det(a, b, c):
    return (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0]) + a[2] * (b[0] * c[1] - b[1] * c[0]))


def volume(m, e):
    """부호 있는 부피 — 면중심 4분할"""
    sh, c = m.elems[e]
    X = [m.nodes[n] for n in c]
    v = 0.0
    for f in FACES[sh]:
        P = [tuple(X[k][q] - X[0][q] for q in range(3)) for k in f]
        if len(P) == 3:
            v += det(*P) / 6
        else:
            h = tuple(sum(p[q] for p in P) / 4 for q in range(3))
            v += sum(det(P[z], P[(z + 1) % 4], h) for z in range(4)) / 6
    return v


def normal(m, e):
    X = [m.nodes[n] for n in m.elems[e][1]]
    u, w = [X[1][q] - X[0][q] for q in range(3)], [X[2][q] - X[0][q] for q in range(3)]
    return (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])


def mids_ok(m, e):
    sh, c = m.elems[e]
    k = NN[sh] - len(MID[sh])
    return all(max(abs(m.nodes[c[k + z]][q] - (m.nodes[c[a]][q] + m.nodes[c[b]][q]) / 2) for q in range(3)) < 1e-9
               for z, (a, b) in enumerate(MID[sh]))


# ── 덱 짓기 ──
HEX = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
# 쐐기 축퇴 — 겹치는 두 쌍(국소 차례). 단위 정육면체의 둘째 절점을 첫째 자리로 당기면 늘 부피 1/2 다
COLLAPSE = [((2, 3), (6, 7)), ((0, 1), (4, 5)), ((0, 3), (4, 7)), ((1, 2), (5, 6)), ((0, 4), (1, 5)), ((2, 6), (3, 7)), ((0, 4), (3, 7)),
            ((1, 5), (2, 6)), ((0, 1), (2, 3)), ((4, 5), (6, 7)), ((0, 3), (1, 2)), ((4, 7), (5, 6))]


class Deck:
    def __init__(self):
        self.nodes, self.blocks, self.x = [], [], 0.0
        self.parts, self.order = {}, collections.defaultdict(list)

    def add(self, pts):
        """점들을 자리(x 로 3 씩 옮긴 칸)에 놓고 번호를 돌려준다"""
        ids = []
        for p in pts:
            self.nodes.append((p[0] + self.x - 7.5, p[1] - 0.25, p[2]))
            ids.append(len(self.nodes))
        self.x += 3.0
        return ids

    def text(self, tail="", nid=lambda n: n, w=8):
        o = ["*KEYWORD" + (" I10=Y" if w == 10 else " LONG=Y" if w == 20 else ""), "*TITLE", "zoo", "*NODE"]
        rw = 20 if w == 20 else 16
        for i, p in enumerate(self.nodes, 1):
            o.append("%*d" % (w, nid(i)) + "".join("%*.9f" % (rw, v) for v in p))
        for kw, rows in self.order.items():
            o.append(kw)
            for r in rows:
                o += r(nid, w)
        cw = 20 if w == 20 else 10
        for pid, (title, sec, body) in self.parts.items():
            o += ["*PART", title, "%*d%*d%*d" % (cw, pid, cw, pid, cw, 1), "*SECTION_" + sec]
            o += ["".join("%*s" % (cw, v) for v in row) for row in [(pid,) + body[0]] + list(body[1:])]
        o += ["*MAT_ELASTIC", "%*d%*s%*s%*s" % (cw, 1, cw, "7.85E-9", cw, "210000.", cw, "0.3")]
        return "\n".join(o) + "\n" + tail + "*END\n"


def ints(vals, nid=None, w=8):
    return "".join("%*d" % (w, v) for v in vals)


def solid(eid, pid, ns):
    if len(ns) > 8:       # 2차 — Card 1 · 열 칸씩
        def rows(nid, w):
            v = [nid(n) for n in ns]
            return [ints([eid, pid], w=w)] + [ints(v[k:k + 10], w=w) for k in range(0, len(v), 10)]
        return rows
    return lambda nid, w: [ints([eid, pid] + [nid(n) for n in ns], w=w)]


def line(head, ns, tail=()):
    return lambda nid, w: [ints(list(head) + [nid(n) if n else 0 for n in ns] + list(tail), w=w)]


def mid(a, b):
    return tuple((p + q) / 2 for p, q in zip(a, b))


def zoo(eids=None):
    """요소 꼴마다 파트 하나 — {pid: (꼴, 부피 또는 None)}. eids 를 주면 족마다 1 부터 같은 번호를 쓴다(족을 건너 겹친다)"""
    d, want, count = Deck(), {}, collections.Counter()

    def eid(fam):
        count[fam] += 1
        count["all"] += 1
        return count[fam] if eids else count["all"]

    def put(pid, kw, ns, shape, vol, sec, title="p"):
        fam = kw.split("_")[1]
        e = eid(fam)
        d.order[kw].append(solid(e, pid, ns))
        d.parts[pid] = (title, sec[0], sec[1:])
        want[pid] = (shape, vol, e, fam)

    S = lambda ef: ("SOLID", (ef,))
    H = lambda ef, *t: ("SHELL", (ef,), tuple(t) if len(t) == 5 else (t[0],) * 4 + (0.0,))
    put(1, "*ELEMENT_SOLID", d.add(HEX), "hex8", 1.0, S(1), "hex one")
    put(2, "*ELEMENT_SOLID", d.add(HEX), "hex8", 1.0, S(2))
    n = d.add([HEX[0], HEX[1], HEX[2], HEX[3], (0.5, 0.5, 1)])
    put(3, "*ELEMENT_SOLID", n[:4] + [n[4]] * 4, "pyramid5", 1 / 3, S(1))
    n = d.add([(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)])
    put(4, "*ELEMENT_SOLID", n[:3] + [n[3]] * 5, "tet4", 1 / 6, S(10))                        # 설명서 꼴 n1 n2 n3 n4 n4 …
    n = d.add([(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)])
    put(5, "*ELEMENT_SOLID", [n[0], n[1], n[2], n[2]] + [n[3]] * 4, "tet4", 1 / 6, S(13))    # 면이 접힌 꼴
    t = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)]
    put(6, "*ELEMENT_SOLID", d.add(t + [mid(t[a], t[b]) for a, b in DMID["tet10"]]), "tet10", 1 / 6, S(16))
    put(7, "*ELEMENT_SOLID", d.add(HEX + [mid(HEX[a], HEX[b]) for a, b in MID["hex20"]]), "hex20", 1.0, S(23))
    for k, pairs in enumerate(COLLAPSE):
        P = list(HEX)
        ns = d.add(P)
        for a, b in pairs:
            ns[b] = ns[a]
        put(20 + k, "*ELEMENT_SOLID", ns, "wedge6", 0.5, S(15))
    Q = HEX[:4]
    put(40, "*ELEMENT_SHELL", d.add(Q), "quad4", None, H(2, 0.5, 0.5, 0.5, 0.5, 1.0), "top shell")   # NLOC 1 — 절점이 윗면에
    n = d.add(Q[:3])
    put(41, "*ELEMENT_SHELL", n + [n[2]], "tri3", None, H(16, 0.25))
    put(42, "*ELEMENT_SHELL", d.add(Q + [mid(Q[a], Q[b]) for a, b in MID["quad8"]]), "quad8", None, H(23, 0.125))
    n = d.add(Q[:3] + [mid(Q[a], Q[b]) for a, b in MID["tri6"]])
    put(43, "*ELEMENT_SHELL", n[:3] + [n[2]] + n[3:] + [n[5]], "tri6", None, H(24, 0.375))           # N1 N2 N3 N3 m12 m23 m31 m31
    put(50, "*ELEMENT_TSHELL", d.add([(x, y, z * 0.1) for x, y, z in HEX]), "hex8", 0.1, ("TSHELL", (1,)))
    n = d.add([(x, y, z * 0.1) for x, y, z in HEX])
    put(51, "*ELEMENT_TSHELL", [n[0], n[1], n[2], n[2], n[4], n[5], n[6], n[6]], "wedge6", 0.05, ("TSHELL", (1,)))
    b = d.add([(0, 0, 0), (1, 0, 0), (0, 1, 0)])
    e = eid("BEAM")
    d.order["*ELEMENT_BEAM"].append(line([e, 60], b))
    d.parts[60] = ("beam", "BEAM", ((1,), (0.1, 0.1, 0.1, 0.1)))
    want[60] = ("line2", None, e, "BEAM")
    for v in (0.5, 0.25, 0.5):      # 점 질량 — 값이 같은 둘은 한 묶음
        e = eid("MASS")
        n0 = d.order["*ELEMENT_MASS"]
        n0.append(lambda nid, w, e=e, v=v, n=1 + len(n0): [("%*d%*d%*.6f" % (w, e, w, nid(n), 20 if w == 20 else 16, v))])
        want[("mass", e)] = v
    return d, want


# ── 실행 ──
def run(binary, cwd, target, model="d.k", name=None, **kw):
    ext, reader = READERS.get(target, (".k", None))
    name = name or target
    out = os.path.join(cwd, name + ext)
    cfg = dict(model=model, target=target, output=name + ext, report=name + ".json", **kw)
    with open(os.path.join(cwd, name + ".yaml"), "w") as f:
        f.write("".join("%s: %s\n" % kv for kv in cfg.items()))
    p = subprocess.run([binary, "export_solver", name + ".yaml"], cwd=cwd, capture_output=True, timeout=600)
    rep = os.path.join(cwd, name + ".json")
    return (p.returncode, p.stdout.decode("utf-8", "replace") + p.stderr.decode("utf-8", "replace"),
            reader(out) if reader and os.path.exists(out) and p.returncode in (0, 3) else None,
            json.load(open(rep, encoding="utf-8")) if os.path.exists(rep) else None)


def write(path, text, enc="utf-8"):
    with open(path, "wb") as f:
        f.write(text if isinstance(text, bytes) else text.encode(enc))


def kws(rep):
    return {k["keyword"]: k for k in rep["keywords"]}


def section_a(binary, wd):
    print("[A 요소 꼴 — 부피 · 중간절점 · 법선 · 두께]")
    d, want = zoo()
    write(os.path.join(wd, "d.k"), d.text())
    got = {}
    for t in READERS:
        rc, out, m, rep = run(binary, wd, t)
        got[t] = m
        if not check("A-1 %s — rc %d(재질 · 섹션을 %s)이고 되읽힌다" % (t, MESH_RC[t], "못 옮겼다" if MESH_RC[t] else "세지 않는다"), rc == MESH_RC[t] and m is not None, out):
            continue
        check("A-2 %s — 절점 번호 · 자리가 덱과 같다" % t, len(m.nodes) == len(d.nodes) and
              all(max(abs(a - b) for a, b in zip(m.nodes[i], p)) < 1e-12 for i, p in enumerate(d.nodes, 1)))
        bad = []
        for pid, w in want.items():
            if isinstance(pid, tuple):
                if abs(m.mass.get(pid[1], -1) - w) > 1e-12 and t != "gmsh":
                    bad.append(("질량", pid, m.mass.get(pid[1])))
                continue
            sh, vol, e, fam = w
            if m.parts[pid] != {e} or m.elems[e][0] != sh:
                bad.append((pid, sh, m.parts[pid], m.elems.get(e)))
            elif vol is not None and abs(volume(m, e) - vol) > 1e-9:
                bad.append((pid, sh, "부피", volume(m, e), vol))
            elif sh in MID and not mids_ok(m, e):
                bad.append((pid, sh, "중간절점"))
            elif fam == "SHELL" and normal(m, e)[2] <= 0:
                bad.append((pid, sh, "법선"))
        check("A-3 ★%s — 파트 %d 개의 꼴 · 부피(양수) · 중간절점 · 셸 법선" % (t, len(d.parts)), not bad, bad)
        if t != "gmsh":
            check("A-4 %s — 점 질량 셋(값이 같은 둘은 한 묶음)" % t, sorted(m.mass.values()) == [0.25, 0.5, 0.5], m.mass)
        tb, tt = want[50][2], [m.nodes[n][2] for n in m.elems[want[50][2]][1]]
        check("A-5 %s — 두께 셸은 앞 넷이 바닥 · 뒤 넷이 위다" % t, max(tt[:4]) < min(tt[4:]), (tb, tt))
    a, b, c = got["abaqus"], got["ansys"], got["gmsh"]
    check("A-6 ★세 꼴의 요소 · 연결이 같다", a.elems == b.elems == c.elems)
    check("A-7 .inp — ELFORM 1 → C3D8R · 2 → C3D8 · 셸 16 → S3R · 두께 셸 → SC8R · SC6R",
          [a.etype[want[p][2]] for p in (1, 2, 41, 50, 51)] == ["C3D8R", "C3D8", "S3R", "SC8R", "SC6R"])
    check("A-8 .cdb — 셸 두께 넷과 기준면(NLOC 1 → TOP) · 요소의 섹션 · 재질 번호가 덱 번호",
          [b.thick.get(p) for p in (40, 41, 42, 43)] == [0.5, 0.25, 0.125, 0.375] and b.offset == {40: "TOP"} and
          [b.sec_of[want[p][2]] for p in (40, 41, 42, 43)] == [40, 41, 42, 43] and {b.mat_of[want[p][2]] for p in want if not isinstance(p, tuple)} == {1}, (b.thick, b.offset, b.mat_of))
    inp = open(os.path.join(wd, "abaqus.inp")).read()
    k = kws(json.load(open(os.path.join(wd, "abaqus.json"), encoding="utf-8")))
    check("A-12 .inp — 셸 · 솔리드 섹션을 못 옮김 없이 냈다", k["*SECTION_SHELL"]["dropped"] == k["*SECTION_SOLID"]["dropped"] == 0, (k["*SECTION_SHELL"], k["*SECTION_SOLID"]))
    check("A-9 .inp — 섹션을 걸지 못한 파트(보)는 재질 껍데기 대신 주석으로 말한다", inp.count("*MATERIAL") == 1 and
          re.search(r"(?m)^\*\* P60\w*: beam section", inp) and not re.search(r"(?mi)^\*BEAM SECTION", inp))
    rep = json.load(open(os.path.join(wd, "gmsh.json"), encoding="utf-8"))
    P = {p["pid"]: p for p in rep["parts"]}
    check("A-11 보고 — 파트마다 섹션 · ELFORM · 두께 · 기준면 · 요소 수(msh 에 자리가 없는 값도 여기 있다)",
          P[40]["thickness"] == [0.5] * 4 and P[40]["nloc"] == 1 and P[40]["elform"] == 2 and P[40]["elements"] == {"shell.quad4": 1} and P[1]["thickness"] is None, P[40])
    check("A-10 보의 방향 절점은 .inp 요소 줄의 셋째 절점", re.search(r"(?m)^%d,\d+,\d+,\d+$" % want[60][2], inp))
    return d, want


def section_b(binary, wd):
    print("[B 번호]")
    d, want = zoo(eids=True)
    write(os.path.join(wd, "d.k"), d.text())
    n = sum(1 for _ in d.parts) + 3
    for t in READERS:
        rc, out, m, rep = run(binary, wd, t)
        ren = {(f, a): b for f, a, b in rep["target_detail"]["renumbered"]["elements"]}
        check("B-1 ★%s — 족을 건너 겹친 번호(솔리드 1 · 셸 1 · 두께 셸 1 · 보 1 · 질량 1): 요소 %d 개가 다 있다" % (t, n), len(m.elems) == n, len(m.elems))
        fam = {"SOLID": "solid", "SHELL": "shell", "TSHELL": "tshell", "BEAM": "beam"}
        bad = [p for p, w in want.items() if not isinstance(p, tuple) and
               (m.parts[p] != {ren.get((fam[w[3]], w[2]), w[2])} or m.elems[next(iter(m.parts[p]))][0] != w[0])]
        check("B-2 %s — 새 번호 지도로 파트마다 그 요소가 그 꼴이다 · 솔리드는 번호 그대로" % t, not bad and not any(k[0] == "solid" for k in ren), bad)
        k = kws(rep)
        check("B-3 %s — 번호가 바뀐 블록은 근사로 말한다" % t, k["*ELEMENT_SHELL"]["approx"] == 1 and k["*ELEMENT_SOLID"]["exact"] == 1, k["*ELEMENT_SHELL"])
    d, want = zoo()
    write(os.path.join(wd, "d.k"), d.text(nid=lambda n: 1999999900 + n, w=10))
    for t in READERS:
        rc, out, m, rep = run(binary, wd, t)
        big = t == "gmsh"
        ok = rc == MESH_RC[t] and (min(m.nodes) == 1999999901 if big else sorted(m.nodes) == list(range(1, len(d.nodes) + 1)))
        ren = rep["target_detail"]["renumbered"]["nodes"] if ok else None
        check("B-4 ★%s — 10 자리 절점 번호%s" % (t, "를 그대로 쓴다" if big else "는 1 부터 다시 매기고 지도를 낸다"),
              ok and (ren == [] if big else ren == [[1999999901, 1, len(d.nodes)]] and kws(rep)["*NODE"]["approx"] == 1) and
              abs(volume(m, want[7][2]) - 1) < 1e-9, out)
    d, want = zoo(eids=True)
    d.order["*ELEMENT_SOLID"].append(solid(999999999, 1, d.add(HEX)))
    write(os.path.join(wd, "d.k"), d.text(w=10))
    for t in ("abaqus", "ansys"):
        rc, out, m, rep = run(binary, wd, t)
        check("B-5 %s — 요소 번호가 상한에 닿은 덱: 겹친 번호는 아래의 빈 번호를 받는다" % t, len(m.elems) == n + 1 and 999999999 in m.elems, (len(m.elems), out[-300:]))


def section_c(binary, wd):
    print("[C 세트 · 표면]")
    d, want = zoo()
    hx, wd4, pyr, tet, shl = (want[p][2] for p in (1, 20, 3, 4, 40))
    rows = {p: d.order["*ELEMENT_SOLID"][i](lambda n: n, 8)[0] for i, p in enumerate([1, 2, 3, 4, 5])}
    n1 = [int(rows[1][k:k + 8]) for k in range(16, 80, 8)]
    n3 = [int(rows[3][k:k + 8]) for k in range(16, 80, 8)][:5]
    n4 = [int(rows[4][k:k + 8]) for k in range(16, 80, 8)][:4]
    s40 = [int(d.order["*ELEMENT_SHELL"][0](lambda n: n, 8)[0][k:k + 8]) for k in range(16, 48, 8)]
    c10 = lambda *v: "".join("%10d" % x for x in v)
    segs = [[n1[k] for k in f] for f in FACES["hex8"]] + [[n3[k] for k in f] for f in FACES["pyramid5"]] + [[n4[k] for k in f] for f in FACES["tet4"]]
    seg = [c10(*(s if len(s) == 4 else s + [s[2]])) for s in segs]
    tail = "\n".join(["*SET_NODE_LIST_TITLE", "fix nodes, of: the (one)", c10(1), c10(*n1), c10(99999999),
                      "*SET_NODE_LIST_GENERATE", c10(2), c10(1, 10, 20, 21),
                      "*SET_PART_LIST_TITLE", "", c10(3), c10(1, 2, 40),
                      "*SET_PART_ADD", c10(4), c10(3),
                      "*SET_SEGMENT_TITLE", "faces", c10(5)] + seg + [c10(1, 2, 9, 10),
                      "*SET_SEGMENT", c10(6), c10(*s40), "*SET_SEGMENT", c10(7), c10(*reversed(s40)),
                      "*SET_SOLID", c10(8), c10(hx, wd4), "*SET_SHELL_LIST", c10(9), c10(shl),
                      "*SET_NODE_GENERAL", c10(10), "%10s%10d" % ("PART", 1),
                      "*SET_SOLID_GENERATE", c10(11), c10(1, 3)]) + "\n"
    write(os.path.join(wd, "d.k"), d.text(tail))
    for t in READERS:
        rc, out, m, rep = run(binary, wd, t)
        S = {(h.group(1), h.group(2)): v for k, v in m.sets.items() for h in [re.match(r"([A-Z]+(?:_[A-Z]+)?)(\d+)", k)] if h}
        p = lambda *ids: set().union(*(m.parts[i] for i in ids))
        check("C-1 ★%s — 절점 세트(없는 멤버 뺌) · 범위(덱에 있는 번호만)" % t, S["NSET", "1"] == set(n1) and S["NSET", "2"] == set(range(1, 11)) | {20, 21}, S)
        check("C-2 %s — 파트 세트(빈 제목) · 세트의 합" % t, S["PSET", "3"] == p(1, 2, 40) == S["PSET", "4"], S)
        check("C-3 %s — 솔리드 · 셸 세트 · 솔리드 범위" % t, S["ESET_SOLID", "8"] == {hx, wd4} and S["ESET_SHELL", "9"] == {shl} and S["ESET_SOLID", "11"] == {1, 2, 3}, S)
        k = kws(rep)
        check("C-4 %s — 못 푸는 세트는 못 옮김 · 없는 멤버는 근사" % t, k["*SET_NODE_GENERAL"]["dropped"] == 1 and k["*SET_NODE_LIST_TITLE"]["approx"] == 1 and
              ("NSET", "10") not in S, k)
        name = "NSET1_fix_nodes_of_the_one"
        check("C-5 %s — 이름은 번호 + 제목의 영문자 · 숫자" % t, name in m.sets, list(m.sets))
        if t == "abaqus":
            f = next(v for n, v in m.surf.items() if n.startswith("SEG5"))
            got = []
            for e, s in f:
                sh, c = m.elems[e]
                got.append(frozenset(c[q] for q in SFACE[sh][int(s[1:]) - 1]))
            check("C-6 ★.inp 표면 — 육면체 여섯 · 피라미드 다섯 · 사면체 네 면의 이름이 UG 28.1.4 표와 같다 · 면이 아닌 세그먼트는 뺀다",
                  got == [frozenset(s) for s in segs] and k["*SET_SEGMENT_TITLE"]["approx"] == 1, f)
            check("C-7 ★.inp 셸 표면 — 감김이 같으면 SPOS · 반대면 SNEG", [m.surf.get("SEG6"), m.surf.get("SEG7")] == [[(shl, "SPOS")], [(shl, "SNEG")]], m.surf)
        elif t == "gmsh":
            f = next(v for n, v in m.surf.items() if n.startswith("SEG5"))
            check("C-6 .msh 표면 — 면 요소의 절점이 세그먼트와 같은 차례", sorted(list(x) for x in f) == sorted(segs + [[1, 2, 9, 10]]), f)
        else:
            check("C-6 .cdb — 세그먼트 세트는 절점 컴포넌트(근사로 말한다)", next(v for n, v in m.sets.items() if n.startswith("SEG6")) == set(s40) and
                  k["*SET_SEGMENT"]["approx"] == 2, k["*SET_SEGMENT"])


def section_d(binary, wd):
    print("[D 대장 · 종료 코드 · strict]")
    d, _ = zoo()
    tail = "*BOUNDARY_SPC_NODE\n         1         0         1         1         1\n*FROBNICATE_THINGS\n         1\n*DATABASE_GLSTAT\n       1.0\n*PARAMETER\nR thk      1.0\n"
    txt = d.text(tail)
    write(os.path.join(wd, "d.k"), txt + "*NODE\n       1       9.0\n")
    for t in READERS:
        rc, out, m, rep = run(binary, wd, t)
        n = sum(1 for l in txt.split("\n") if re.match(r"\*[A-Za-z]", l))
        s = rep["summary"]
        check("D-1 ★%s — 대장의 블록 수가 *END 까지의 키워드 줄 수 %d 와 같다 · 분류 합도 같다" % (t, n),
              len(rep["cards"]) == s["blocks"] == n == s["exact"] + s["approx"] + s["dropped"] + s["ignored"] and rep["keywords_after_end"] == 1, s)
        k = kws(rep)
        held = "ignored" if t == "gmsh" else "exact"
        check("D-2 %s — 모르는 키워드는 못 옮김이고 대장 밖이라고 말한다 · 구속은 %s · 재질은 .msh 에서만 뜻 없음 · 출력 요청은 ignored" % (t, held),
              rc == 3 and k["*FROBNICATE_THINGS"]["dropped"] == 1 and not k["*FROBNICATE_THINGS"]["in_table"] and s["outside_table"] == 1 and
              k["*BOUNDARY_SPC_NODE"][held] == 1 and k["*MAT_ELASTIC"]["ignored" if t == "gmsh" else "exact"] == 1 and k["*DATABASE_GLSTAT"]["ignored"] == 1, k)
        check("D-3 %s — 못 옮김 · 근사마다 까닭이 있다" % t, all(c["why"] for c in rep["cards"] if c["class"] in ("dropped", "approx")))
        head = open(os.path.join(wd, t + READERS[t][0])).read()[:4000]
        check("D-4 ★%s — 파일 머리가 못 옮긴 카드를 말한다" % t, "dropped: " in head and "*FROBNICATE_THINGS (1)" in head and "*BOUNDARY_SPC_NODE" not in head, head[:900])
        rc2, out2, _m, rep2 = run(binary, wd, t, name="s", strict="true")
        check("D-5 ★%s — strict: rc 1 · 파일 없음 · 보고가 까닭을 말한다" % t,
              rc2 == 1 and not os.path.exists(os.path.join(wd, "s" + READERS[t][0])) and rep2["output_written"] is False and "strict" in rep2["error"], out2)
        write(os.path.join(wd, "s" + READERS[t][0]), "앞 파일")
        run(binary, wd, t, name="s", strict="true")
        check("D-6 %s — strict 거절은 그 자리의 앞 파일을 건드리지 않는다" % t, open(os.path.join(wd, "s" + READERS[t][0]), encoding="utf-8").read() == "앞 파일")
    pure = "*KEYWORD\n*NODE\n" + "".join("%8d%16.6f%16.6f%16.6f\n" % ((i,) + p) for i, p in enumerate(HEX, 1)) + \
           "*ELEMENT_SOLID\n" + ints([1, 7] + list(range(1, 9))) + "\n*END\n"
    write(os.path.join(wd, "d.k"), pure)
    for t in READERS:
        rc, out, m, rep = run(binary, wd, t, strict="true")
        check("D-7 %s — 메시뿐인 덱은 strict 에서도 rc 0(*PART 가 없는 파트도 그룹이 된다)" % t, rc == 0 and m.parts[7] == {1} and rep["exit_code"] == 0, out)
    check("D-8 임시 파일이 남지 않는다", not [f for f in os.listdir(wd) if "kr_tmp" in f], os.listdir(wd))


def section_e(binary, wd):
    print("[E 덱 꼴]")
    d, want = zoo()
    base = {}
    c10 = lambda *v: "".join("%10d" % x for x in v)
    sets = "*SET_NODE_LIST\n" + c10(1) + "\n" + c10(1, 2, 3) + "\n"
    write(os.path.join(wd, "d.k"), d.text(sets))
    for t in READERS:
        base[t] = run(binary, wd, t)[2]
    same = lambda a, b: a.nodes == b.nodes and a.elems == b.elems and a.parts == b.parts and a.sets == b.sets and a.mass == b.mass and a.thick == b.thick

    def each(tag, name):
        for t in READERS:
            rc, out, m, rep = run(binary, wd, t)
            check("%s %s — %s" % (tag, t, name), rc == MESH_RC[t] and same(m, base[t]), out)
    each("E-0", "바탕")
    write(os.path.join(wd, "d.k"), d.text(sets).replace("\n", "\r\n"))
    each("E-1", "CRLF 덱")
    write(os.path.join(wd, "d.k"), b"\xef\xbb\xbf" + d.text(sets).encode())
    each("E-2", "BOM 이 붙은 덱")
    write(os.path.join(wd, "d.k"), d.text(sets, w=10))
    each("E-3", "I10=Y 덱")
    c20 = lambda *v: "".join("%20d" % x for x in v)
    write(os.path.join(wd, "d.k"), d.text("*SET_NODE_LIST\n" + c20(1) + "\n" + c20(1, 2, 3) + "\n", w=20))
    each("E-4", "★LONG=Y 덱(세트 카드 20 칸까지)")
    # 인클루드 — 요소와 파트가 딸린 파일에
    txt = d.text(sets)
    cut = txt.index("*ELEMENT_SHELL")
    end = txt.index("*PART\n", cut)
    write(os.path.join(wd, "d.k"), txt[:cut] + "*INCLUDE\ninc.k\n" + txt[end:])
    write(os.path.join(wd, "inc.k"), "*KEYWORD\n" + txt[cut:end] + "*END\n")
    each("E-5", "★인클루드를 펼쳐 넣는다")
    rep = run(binary, wd, "gmsh")[3]
    k = kws(rep)
    check("E-6 대장이 인클루드의 카드를 그 파일의 줄로 말한다 · *INCLUDE 는 뜻 없음(펼쳤다)",
          any(c["keyword"] == "*ELEMENT_SHELL" and c["file"] == "inc.k" and c["line"] == 2 for c in rep["cards"]) and k["*INCLUDE"]["ignored"] == 1, k.get("*INCLUDE"))
    # 제목 — CP949 · 80 자 넘김 · 겹침 · 빈 제목
    long = "very long part title " * 8
    write(os.path.join(wd, "d.k"), txt.replace("hex one", "배터리 팩", 1).replace("top shell", long, 1), "cp949")
    for t, lim in (("abaqus", 80), ("ansys", 32), ("gmsh", 127)):
        rc, out, m, rep = run(binary, wd, t)
        names = re.findall(r"\bP40_\w+", open(os.path.join(wd, t + READERS[t][0])).read())
        check("E-7 ★%s — 한글(CP949) 제목 · %d 자를 넘는 제목 · 겹친 제목이어도 파트가 다 있다" % (t, lim),
              rc == MESH_RC[t] and m.parts == base[t].parts and names and max(map(len, names)) <= lim, (out, names[:2]))
    # 칸을 어긋나게 쓴 덱(10 칸 간격) — 리더가 빈칸으로 가른다
    sh = "*KEYWORD\n*NODE\n" + "".join("%10d%16.4f%16.4f%16.4f\n" % ((i,) + p) for i, p in enumerate(HEX[:4], 1)) + \
         "*ELEMENT_SHELL\n" + "".join("%10d" % v for v in (7, 3, 1, 2, 3, 4)) + "\n*END\n"
    write(os.path.join(wd, "d.k"), sh)
    for t in READERS:
        rc, out, m, rep = run(binary, wd, t)
        check("E-8 %s — 칸을 어긋나게 쓴 셸 줄도 옮긴다(리더의 메시가 정본)" % t, rc in (0, 3) and m.elems == {7: ("quad4", (1, 2, 3, 4))} and m.parts[3] == {7} and
              kws(rep)["*ELEMENT_SHELL"]["dropped"] == 0, (out, kws(rep)["*ELEMENT_SHELL"]))
    # 카드 사이에 낀 빈 줄 — 카드 걸음은 빈 줄도 카드로 세어 뒤 요소를 놓치지만 리더는 읽는다. 요소는 다 싣고, 어긋났다는 말을 한다
    F = [(1, (1, 2, 3, 4)), (2, (2, 5, 6, 3)), (3, (5, 7, 8, 6))]
    gap = "*KEYWORD\n*NODE\n" + "".join("%8d%16.4f%16.4f%16.4f\n" % ((i,) + q) for i, q in enumerate(
        [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (2, 0, 0), (2, 1, 0), (3, 0, 0), (3, 1, 0)], 1)) + "*ELEMENT_SHELL_THICKNESS\n" + \
        "".join(ints((e, 1) + c) + ("\n\n" if e == 1 else "\n") + "%16.4f" * 4 % ((0.5,) * 4) + "\n" for e, c in F) + "*END\n"
    write(os.path.join(wd, "d.k"), gap)
    for t in READERS:
        rc, out, m, rep = run(binary, wd, t)
        check("E-9 %s — 카드 사이에 빈 줄이 낀 덱도 리더가 읽은 요소를 다 싣고 그 블록을 못 옮김으로 말한다" % t,
              rc == 3 and m.elems == {e: ("quad4", c) for e, c in F} and kws(rep)["*ELEMENT_SHELL_THICKNESS"]["dropped"] == 1, out)


def section_f(binary, wd):
    print("[F 거절]")
    d, _ = zoo()
    txt = d.text()

    def refuse(tag, text, word, target="gmsh", **kw):
        write(os.path.join(wd, "d.k"), text)
        for f in ("r.msh", "r.json"):
            if os.path.exists(os.path.join(wd, f)):
                os.remove(os.path.join(wd, f))
        rc, out, _m, rep = run(binary, wd, target, name="r", **kw)
        check("%s — rc 1 · 파일 없음 · 까닭" % tag, rc == 1 and word in out and not os.path.exists(os.path.join(wd, "r.msh")), out)
        return rep
    rep = refuse("F-1 못 찾은 인클루드", txt.replace("*PART\n", "*INCLUDE\nnope.k\n*PART\n", 1), "nope.k")
    check("F-1b 거절도 보고를 쓴다", rep and rep["exit_code"] == 1 and "nope.k" in rep["error"], rep)
    refuse("F-2 *INCLUDE_TRANSFORM", txt.replace("*PART\n", "*INCLUDE_TRANSFORM\nd.k\n         0\n*PART\n", 1), "INCLUDE_TRANSFORM")
    node1 = lambda x: re.sub(r"(\*NODE\n {7}1).{16}", lambda h: h.group(1) + "%16s" % x, txt, count=1)     # 첫 절점의 x 칸
    refuse("F-3 ★절점 줄의 &변수(리더는 0 으로 읽는다)", node1("&x0"), "&")
    refuse("F-3c 요소 줄의 &변수", txt.replace("*ELEMENT_SOLID\n       1", "*ELEMENT_SOLID\n      &e", 1), "&")
    refuse("F-3b 유한하지 않은 좌표", node1("inf"), "유한")
    refuse("F-4 절점이 없다", "*KEYWORD\n*MAT_ELASTIC\n         1       1.0       1.0       0.3\n*END\n", "절점")
    refuse("F-5 요소가 없다", "*KEYWORD\n*NODE\n       1             0.0             0.0             0.0\n*END\n", "요소")
    refuse("F-6 모르는 target", txt, "nastran", target="nastran")
    write(os.path.join(wd, "d.k"), txt)
    with open(os.path.join(wd, "m.yaml"), "w") as f:
        f.write("model: d.k\ntarget: gmsh\noutput: d.k\n")
    p = subprocess.run([binary, "export_solver", "m.yaml"], cwd=wd, capture_output=True)
    check("F-7 산출이 모델 자신이면 거절하고 모델을 건드리지 않는다", p.returncode == 1 and open(os.path.join(wd, "d.k")).read() == txt)
    # 선으로 접힌 세그먼트 · 데이터 줄이 없는 블록 · 제 변에서 먼 중간절점
    odd = txt.replace("*PART\n", "*SET_SEGMENT\n         1\n         1         2         2         2\n         1         2         3         4\n"
                                  "*SET_SEGMENT\n         2\n         1         2         2         2\n*ELEMENT_SOLID\n$ 비었다\n*PART\n", 1)
    odd = odd.replace("*ELEMENT_SHELL\n", "*ELEMENT_SHELL\n" + ints([901, 42, 1, 2, 3, 4, 5, 6, 7, 8]) + "\n", 1)
    write(os.path.join(wd, "d.k"), odd)
    for t in READERS:
        rc, out, m, rep = run(binary, wd, t)
        c = [x for x in rep["cards"] if x["keyword"] in ("*SET_SEGMENT", "*ELEMENT_SOLID", "*ELEMENT_SHELL")]
        by = {k: [x for x in c if x["keyword"] == k] for k in ("*SET_SEGMENT", "*ELEMENT_SOLID", "*ELEMENT_SHELL")}
        check("F-9 %s — 선으로 접힌 세그먼트는 면이 아니다(빼고 말한다) · 빈 블록은 뜻 없음 · 먼 중간절점은 근사로 말한다" % t,
              (t == "ansys" or [x["class"] for x in by["*SET_SEGMENT"]] == ["approx", "dropped"]) and by["*ELEMENT_SOLID"][1]["class"] == "ignored" and
              by["*ELEMENT_SHELL"][0]["class"] == "approx" and "먼 2차 요소" in "".join(by["*ELEMENT_SHELL"][0]["why"]), c)
        check("F-10 %s — 그래도 덱에 적힌 연결 그대로다" % t, m.elems[901] == ("quad8", (1, 2, 3, 4, 5, 6, 7, 8)))
    # 정의되지 않은 절점 · 겹친 요소 번호 — 거절하지 않고 그 요소만 빼고 말한다
    bad = txt.replace("*PART\n", "*ELEMENT_SOLID\n" + ints([900, 1, 1, 2, 3, 4, 5, 6, 7, 99999]) + "\n*PART\n", 1)
    write(os.path.join(wd, "d.k"), bad)
    rc, out, m, rep = run(binary, wd, "gmsh")
    c = [x for x in rep["cards"] if x["keyword"] == "*ELEMENT_SOLID"]
    check("F-8 ★정의되지 않은 절점을 쓰는 요소는 빼고 그 블록을 못 옮김으로 센다", 900 not in m.elems and c[1]["class"] == "dropped" and c[1]["written"] == 0 and c[0]["class"] == "exact", c)


def section_h(binary, wd):
    print("[H 셸 두께 — 요소 카드 · 층 파트 · 빈 칸 · TC/RC]")
    n = [(x, y, 0.0) for y in (0, 1) for x in range(8)]
    quad = lambda i: [i, i + 1, i + 9, i + 8]
    L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f%8d%8d" % (i, x, y, z, 7 if i == 1 else 0, 0) for i, (x, y, z) in enumerate(n, 1)]
    L += ["*ELEMENT_SHELL", ints([1, 1] + quad(1)), ints([2, 2] + quad(2)), ints([3, 3] + quad(3)),
          "*ELEMENT_SHELL_THICKNESS", ints([4, 1] + quad(4)), "%16.4f" * 4 % ((0.7,) * 4), ints([5, 1] + quad(5)), "%16.4f" * 4 % (0.1, 0.2, 0.3, 0.4),
          ints([6, 1] + quad(6)), "%16.4f" * 4 % ((0.0,) * 4)]
    c = lambda *v: "".join("%10s" % x for x in v)
    L += ["*PART", "", c(1, 1, 1), "*SECTION_SHELL", c(1, 2), c(0.5), "*PART_COMPOSITE", "two layers", c(2, 16), c(1, 0.1, 0.0, 0, 1, 0.25), c(1, 0.05),
          "*PART", "no thickness", c(3, 3, 1), "*SECTION_SHELL", c(3, 2), c(0.0), "*END"]
    write(os.path.join(wd, "d.k"), "\n".join(L) + "\n")
    rc, out, m, rep = run(binary, wd, "ansys")
    th = {e: m.thick.get(m.sec_of[e]) for e in m.elems}
    check("H-1 ★.cdb — 섹션 T1(빈 T2 ~ T4) · 층의 합 · 요소 카드의 두께 · 절점마다 다르면 평균 · 0 이면 섹션 두께",
          rc == 3 and all(th[e] is not None and abs(th[e] - v) < 1e-12 for e, v in {1: 0.5, 2: 0.4, 4: 0.7, 5: 0.25, 6: 0.5}.items()), th)
    k = {(c["keyword"], c["line"]): c for c in rep["cards"]}
    thk = [c for c in rep["cards"] if c["keyword"] == "*ELEMENT_SHELL_THICKNESS"][0]
    bare = [c for c in rep["cards"] if c["keyword"] == "*PART"][1]
    check("H-2 두께를 모르는 셸은 섹션 없이 내고 그 파트를 못 옮김으로 말한다 · 평균도 말한다", 3 in m.elems and th[3] is None and bare["class"] == "dropped" and
          "두께" in "".join(bare["why"]) and thk["class"] == "approx" and "평균" in "".join(thk["why"]), (bare, thk, len(k)))
    check("H-3 *NODE 의 TC · RC 를 구속으로 옮긴다(값은 test_export_loads.py)", kws(rep)["*NODE"]["exact"] == 1 and re.search(r"(?m)^D,", open(os.path.join(wd, "ansys.cdb")).read()), kws(rep)["*NODE"])
    P = {p["pid"]: p for p in rep["parts"]}
    check("H-4 보고 — 층 파트의 두께는 층의 합 · 재질 번호", P[2]["section"] == "*PART_COMPOSITE" and abs(P[2]["thickness"][0] - 0.4) < 1e-12 and P[2]["elform"] == 16, P[2])


    hexes = "".join("%8d%16.6f%16.6f%16.6f\n" % (i + 8 * k, x + 2 * k, y, z) for k in range(7) for i, (x, y, z) in enumerate(HEX, 1))
    body = "*KEYWORD\n*NODE\n" + hexes + "*ELEMENT_SOLID\n" + "".join(ints([k + 1, k + 1] + [i + 8 * k for i in range(1, 9)]) + "\n" for k in range(7))
    for k, ef in enumerate(("", "0", "1", "-2", "19", "11", "48"), 1):
        body += "*PART\n\n" + c(k, k, 1) + "\n*SECTION_SOLID\n" + c(k, ef) + "\n"
    write(os.path.join(wd, "d.k"), body + "*MAT_ELASTIC\n" + c(1, 1.0, 1.0, 0.3) + "\n*END\n")
    rc, out, m, rep = run(binary, wd, "abaqus")
    w = ["".join(x["why"]) for x in rep["cards"] if x["keyword"] == "*SECTION_SOLID"]
    check("H-5 .inp — 빈 ELFORM 은 기본 정식(솔리드 1) · 0 은 벌집 정식이라 같지 않다고 말한다 · -2 → C3D8I · 19 → COH3D8",
          [m.etype[e] for e in range(1, 6)] == ["C3D8R", "C3D8R", "C3D8R", "C3D8I", "COH3D8"] and
          ["같지는 않다" in x for x in w[:3]] == [False, True, False], (m.etype, w))
    rc, out, m, rep2 = run(binary, wd, "ansys")
    check("H-6 .cdb — 응집은 INTER205 · -2 는 강화 변형률", [m.etype[e] for e in (1, 4, 5)] == [185, 185, 205], m.etype)
    # 응집 쐐기 — 정식 ±19 · 20 의 쐐기는 LS-DYNA 가 ±21 · 22 로 고른다(Vol_I *CONTROL_SOLID ESORT). 카드의 절점은 바닥 셋 · 위 셋(N3 = N4 · N7 = N8)
    efs, tri = (19, -19, 20, 21, -21, 22, 15), [HEX[k] for k in (0, 1, 2, 4, 5, 6)]
    body = "*KEYWORD\n*NODE\n" + "".join("%8d%16.6f%16.6f%16.6f\n" % (i + 6 * k, x + 2 * k, y, z) for k in range(len(efs)) for i, (x, y, z) in enumerate(tri, 1))
    body += "*ELEMENT_SOLID\n" + "".join(ints([k + 1, k + 1] + [6 * k + i for i in (1, 2, 3, 3, 4, 5, 6, 6)]) + "\n" for k in range(len(efs)))
    for k, ef in enumerate(efs, 1):
        body += "*PART\n\n" + c(k, k, 1) + "\n*SECTION_SOLID\n" + c(k, ef) + "\n"
    write(os.path.join(wd, "d.k"), body + "*MAT_ELASTIC\n" + c(1, 1.0, 1.0, 0.3) + "\n*END\n")
    for t, want, kind in (("abaqus", ["COH3D6"] * 6 + ["C3D6"], "COHESIVE"), ("ansys", [205] * 6 + [185], "INTER205")):
        rc, out, m, r = run(binary, wd, t)
        parts = [x for x in r["cards"] if x["keyword"] == "*PART"]
        check("H-8 ★%s — 응집 쐐기도 응집 요소다(바닥 · 위의 차례 그대로) · 재질이 없으니 못 옮김으로 말한다 · 정식 15 는 그대로" % t, rc == 3 and
              [m.etype[e] for e in range(1, 8)] == want and all(m.elems[k + 1] == ("wedge6", tuple(range(6 * k + 1, 6 * k + 7))) for k in range(7)) and
              (t == "abaqus" or [x["class"] for x in parts] == ["dropped"] * 6 + ["exact"] and all("응집" in "".join(x["why"]) for x in parts[:6])), (m.etype, m.elems, parts))
    for r in (rep, rep2):
        cls = [x["class"] for x in r["cards"] if x["keyword"] == "*SECTION_SOLID"]
        check("H-7 ★%s — ALE(11) · 페리다이나믹스(48) 정식은 못 옮김으로 말한다(요소는 낸다)" % r["target"], cls == ["approx"] * 5 + ["dropped"] * 2, cls)


def section_g(binary, wd):
    g = os.environ.get("KOOREMAPPER_GMSH", "")
    if not g or not os.path.exists(g):
        print("[G gmsh 되읽기 — KOOREMAPPER_GMSH 가 없어 건너뛴다]")
        return
    print("[G gmsh 되읽기]")
    d, want = zoo(eids=True)
    write(os.path.join(wd, "d.k"), d.text("*SET_NODE_LIST\n%10d\n%10d%10d\n*SET_PART_LIST\n%10d\n%10d%10d\n" % (1, 1, 2, 2, 1, 40)))
    rc, out, m, rep = run(binary, wd, "gmsh")
    p = subprocess.run([g, "gmsh.msh", "-save", "-format", "msh41", "-o", "back.msh"], cwd=wd, capture_output=True, text=True, timeout=300)
    log = p.stdout + p.stderr
    check("G-1 gmsh 가 경고 · 오류 없이 읽는다", p.returncode == 0 and not re.search(r"(?m)^(Warning|Error)", log), log)
    b = read_msh(os.path.join(wd, "back.msh"))
    used = {n for _sh, c in m.elems.values() for n in c}      # 물리 그룹 밖(아무 요소도 쓰지 않는 절점)은 gmsh 가 다시 쓰지 않는다
    check("G-2 ★gmsh 가 다시 쓴 파일의 절점 · 요소 · 파트 · 세트가 같다",
          b.elems == m.elems and b.parts == m.parts and b.sets == m.sets and
          used <= set(b.nodes) and all(max(abs(x - y) for x, y in zip(q, m.nodes[n])) < 1e-9 for n, q in b.nodes.items()),
          (len(b.elems), len(m.elems), len(b.nodes), len(m.nodes)))
    # gmsh 는 제 소스의 차례로 Abaqus 파일을 쓴다 — 우리가 쓴 .msh 를 gmsh 가 .inp 로 바꾼 연결이 우리가 쓴 .inp 와 같은가(쓰는 쪽 둘의 차례 표가 따로다)
    write(os.path.join(wd, "d.k"), zoo()[0].text())
    m = run(binary, wd, "gmsh")[2]
    a = run(binary, wd, "abaqus")[2]
    p = subprocess.run([g, "gmsh.msh", "-save", "-format", "inp", "-o", "back.inp"], cwd=wd, capture_output=True, text=True, timeout=300)
    got, ty = {}, ""
    for l in "".join(x if not x.endswith(", \n") else x[:-1] for x in open(os.path.join(wd, "back.inp")).readlines()).split("\n"):
        if l.startswith("*"):
            ty = l.upper().replace(" ", "").split("TYPE=")[1].split(",")[0] if l.upper().startswith("*ELEMENT") else ""
        elif ty.startswith("C3D"):
            v = [int(x) for x in l.replace(" ", "").split(",") if x]
            got[frozenset(v[1:])] = tuple(v[1:])
    mine = {frozenset(c): c for sh, c in a.elems.values() if sh in ("tet10", "tet4", "hex8", "wedge6", "hex20", "pyramid5")}
    bad = [(c, got[k]) for k, c in mine.items() if k in got and got[k] != c]
    ten = next(frozenset(c) for sh, c in a.elems.values() if sh == "tet10")
    check("G-3 ★gmsh 가 .msh 에서 지은 .inp 의 솔리드 연결이 우리 .inp 와 같다(10 절점 사면체 포함)", ten in got and not bad, (p.stderr[-300:], len(got), bad[:3]))


def section_i(binary, wd):
    print("[I 10 절점 사면체의 중간절점 차례]")
    T = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)]
    orders = {"매뉴얼": (0, 1, 2, 3, 4, 5), "옛 convert(1-4 · 2-4 · 3-4)": (0, 1, 2, 5, 3, 4), "뒤섞은": (4, 2, 0, 5, 1, 3)}
    for name, perm in orders.items():
        d = Deck()
        n = d.add(T + [mid(T[a], T[b]) for a, b in DMID["tet10"]])
        n = n[:4] + [n[4 + k] for k in perm]
        d.order["*ELEMENT_SOLID"].append(solid(1, 1, n))
        d.parts[1] = ("t", "SOLID", ((16,),))
        write(os.path.join(wd, "d.k"), d.text())
        right = perm == (0, 1, 2, 3, 4, 5)
        for t in READERS:
            rc, out, m, rep = run(binary, wd, t)
            k = kws(rep)["*ELEMENT_SOLID"]
            check("I-1 ★%s 차례의 덱 → %s — 중간절점이 대상의 제 변 가운데에 있다" % (name, t), m.elems[1][0] == "tet10" and mids_ok(m, 1), m.elems)
            check("I-2 %s — %s" % (t, "매뉴얼 차례면 그대로" if right else "바로잡았고 덱도 고쳐야 한다고 말한다"),
                  k["exact" if right else "approx"] == 1 and ("매뉴얼 차례" in "".join(k["why"])) == (not right), k)
    # 중간절점이 두 변의 가운데 사이에 있어 어느 변의 것인지 가르지 못하는 요소 — 매뉴얼 차례로 읽고 그렇게 말한다
    d = Deck()
    M = [mid(T[a], T[b]) for a, b in DMID["tet10"]]
    near = lambda p, q: tuple(0.6 * x + 0.4 * y for x, y in zip(p, q))
    n = d.add(T + M[:3] + [near(M[4], M[3]), near(M[3], M[4]), M[5]])
    d.order["*ELEMENT_SOLID"].append(solid(1, 1, n))
    d.parts[1] = ("t", "SOLID", ((16,),))
    write(os.path.join(wd, "d.k"), d.text())
    rc, out, m, rep = run(binary, wd, "gmsh")
    k = kws(rep)["*ELEMENT_SOLID"]
    check("I-3 가르지 못하는 요소는 바꾸지 않고 근사로 말한다", k["approx"] == 1 and "가르지 못해" in "".join(k["why"]) and "바로잡은" not in "".join(k["why"]), k)


def section_j(binary, wd):
    print("[J 유리 — 같은 자리 절점 합치기]")
    c = lambda *v: "".join("%10s" % x for x in v)
    # 요소 넷 · 저마다 제 절점 여덟 — 1 · 2 는 맞닿고(파트 1), 3 은 조금 떨어지고(파트 1 · 0.01), 4 는 2 의 옆면에 붙은 다른 파트(유리)
    cubes = [(1, (0, 0, 0)), (1, (0, 0, 1)), (1, (0, 0, 2.01)), (2, (1, 0, 1))]
    N, E = [], []
    for k, (pid, o) in enumerate(cubes):
        E.append((k + 1, pid, [len(N) + i + 1 for i in range(8)]))
        N += [tuple(a + b + (1e-9 if k == 1 else 0) for a, b in zip(o, p)) for p in HEX]
    sec = {"section": "*SECTION_SOLID_PERI\n" + c(1, 48) + "\n" + c(1.01, 1) + "\n*MAT_ELASTIC\n" + c(1, "2.0E-9", 7.0e4, 0.2) + "\n",
           "material": "*SECTION_SOLID\n" + c(1, 1) + "\n*MAT_ELASTIC_PERI\n" + c(1, "2.0E-9", 7.0e4, 1.0, 1e20) + "\n"}
    for name, cards in sec.items():
        body = "*KEYWORD\n*NODE\n" + "".join("%8d%16.9f%16.9f%16.9f\n" % ((i,) + p) for i, p in enumerate(N, 1)) + "*ELEMENT_SOLID\n" + \
               "".join(ints([e, pid] + n) + "\n" for e, pid, n in E) + "*PART\n\n" + c(1, 1, 1) + "\n*PART\n\n" + c(2, 1, 1) + "\n" + cards + \
               "*SET_NODE_LIST\n" + c(1) + "\n" + c(5, 9, 10) + "\n*SET_NODE_LIST\n" + c(2) + "\n" + c(1, 2) + "\n*SET_SEGMENT\n" + c(1) + "\n" + c(9, 10, 14, 13) + "\n*END\n"
        write(os.path.join(wd, "d.k"), body)
        for t in READERS:
            rc, out, m, rep = run(binary, wd, t)
            P = {p["pid"]: p for p in rep["parts"]}
            check("J-1 ★%s · %s 가 말하는 유리 — 맞닿은 두 요소가 절점 넷을 나눈다 · 틈이 있는 요소와 다른 파트는 그대로" % (t, name),
                  m.elems[2][1] == m.elems[1][1][4:] + tuple(range(13, 17)) and m.elems[3][1] == tuple(range(17, 25)) and m.elems[4][1] == tuple(range(25, 33)) and len(m.nodes) == 28,
                  (m.elems, len(m.nodes)))
            check("J-2 %s — 보고에 갈래 · 합친 수 · 문턱" % t, (P[1]["kind"], P[1]["joined_nodes"], P[2]["joined_nodes"]) == ("glass", 4, 0) and abs(P[1]["join_tolerance"] - 1e-3) < 1e-6, P)
            k = kws(rep)
            check("J-3 %s — 절점 · 요소 · 파트 카드에 말한다(파트 2 에는 말하지 않는다)" % t, all("합쳐" in "".join(k[x]["why"]) for x in ("*NODE", "*ELEMENT_SOLID", "*PART")) and
                  "파트 2 은" not in "".join(k["*PART"]["why"]) and k["*NODE"]["items"] == 28, k)
            check("J-4 ★%s — 세트의 멤버도 남은 절점을 가리키고 멤버가 줄었다고 말한다" % t, sorted(map(sorted, (v for n, v in m.sets.items() if n.startswith("NSET")))) == [[1, 2], [5, 6]] and
                  [x["class"] for x in rep["cards"] if x["keyword"] == "*SET_NODE_LIST"] == ["approx", "exact"], (m.sets, rep["cards"]))
            if t == "gmsh":
                check("J-6 ★세그먼트도 남은 절점을 가리킨다", [tuple(x) for n, v in m.surf.items() if n.startswith("SEG1") for x in v] == [(5, 6, 14, 13)], m.surf)
    write(os.path.join(wd, "d.k"), body.replace("*MAT_ELASTIC_PERI", "*MAT_ELASTIC"))
    rc, out, m, rep = run(binary, wd, "gmsh")
    check("J-5 유리가 아니면 같은 자리 절점을 합치지 않는다", len(m.nodes) == 32 and rep["parts"][0]["kind"] == "plain" and "joined_nodes" not in rep["parts"][0], rep["parts"])
    # 문턱 안에서 어긋난 자리(칸막이의 이웃 칸) · 한 요소의 두 절점이 같은 자리인 요소
    X = list(HEX) + [(x - (2e-4 if z == 0 and x == 0 else 0), y, z + 1) for x, y, z in HEX] + [(x + 5, y, z) if i != 7 else (HEX[6][0] + 5, HEX[6][1], HEX[6][2]) for i, (x, y, z) in enumerate(HEX)]
    body = "*KEYWORD\n*NODE\n" + "".join("%8d%16.9f%16.9f%16.9f\n" % ((i,) + p) for i, p in enumerate(X, 1)) + "*ELEMENT_SOLID\n" + "".join(ints([e + 1, 1] + list(range(8 * e + 1, 8 * e + 9))) + "\n" for e in range(3)) + \
           "*PART\n\n" + c(1, 1, 1) + "\n" + sec["section"] + "*END\n"
    write(os.path.join(wd, "d.k"), body)
    rc, out, m, rep = run(binary, wd, "gmsh")
    check("J-7 문턱(변 1 의 0.001 배) 안에서 0.0002 어긋난 절점도 합친다", m.elems[2][1] == (5, 6, 7, 8, 13, 14, 15, 16), m.elems[2])
    check("J-8 합치면 요소가 찌그러지는 절점은 합치지 않고 말한다", m.elems[3][1] == tuple(range(17, 25)) and any("찌그러지는" in w for w in kws(rep)["*ELEMENT_SOLID"]["why"]), (m.elems[3], kws(rep)["*ELEMENT_SOLID"]["why"]))


def section_k(binary, wd):
    print("[K 해석 종류 — 풀지 못하면 모델만]")
    c = lambda *v: "".join("%10s" % x for x in v)
    body = "*KEYWORD\n*NODE\n" + "".join("%8d%16.9f%16.9f%16.9f\n" % ((i,) + tuple(p)) for i, p in enumerate(HEX, 1)) + "*ELEMENT_SOLID\n" + ints([1, 1] + list(range(1, 9))) + \
           "\n*PART\n\n" + c(1, 1, 1) + "\n*SECTION_SOLID\n" + c(1, 1) + "\n*MAT_ELASTIC\n" + c(1, "2.0E-9", 7.0e4, 0.2) + "\n"
    end, step = "*CONTROL_TERMINATION\n" + c(0.5) + "\n", "*CONTROL_TIMESTEP\n" + c(0, 0.9) + "\n"
    imp = lambda f: "*CONTROL_IMPLICIT_GENERAL\n" + c(f, 0.1) + "\n"
    dyn = lambda v: "*CONTROL_IMPLICIT_DYNAMICS\n" + c(v) + "\n"
    eig = lambda n: "*CONTROL_IMPLICIT_EIGENVALUE\n" + c(n) + "\n"
    off = lambda text: text.replace(c(0.5), c(0.0))
    cases = [("끝 시각이 없다", step + imp(1), "none"), ("끝 시각이 0", off(end) + imp(1), "none"), ("명시", end + step, "explicit"), ("IMFLAG 0", end + imp(0) + dyn(1), "explicit"),
             ("암시 정적", end + step + imp(1), "implicit static"), ("IMASS 0", end + imp(1) + dyn(0), "implicit static"), ("IMASS 1", end + imp(1) + dyn(1), "implicit dynamic"),
             ("IMASS 가 곡선", end + imp(1) + dyn(-3), "implicit dynamic"), ("고유치 · 끝 시각 0", off(end) + imp(1) + eig(10), "eigenvalue"), ("NEIG 가 곡선", end + imp(1) + eig(-2), "implicit static"),
             ("명시인데 NEIG", end + eig(10), "explicit"), ("오감", end + imp(4), "explicit-implicit mixed"), ("IMFLAG 가 곡선", end + imp(-7), "explicit-implicit mixed"),
             ("IMFLAG 가 변수", end + imp("&flag"), "explicit-implicit mixed"), ("끝 시각이 변수", end.replace(c(0.5), c("&tend")), "explicit"),
             ("쉼표 줄", "*CONTROL_TERMINATION\n0.5\n*CONTROL_IMPLICIT_GENERAL\n1,0.1\n", "implicit static"), ("열 해석", end + "*CONTROL_SOLUTION\n" + c(1) + "\n", "thermal"),
             ("구조 해석", end + "*CONTROL_SOLUTION\n" + c(0) + "\n", "explicit")]
    implicit = {"implicit static", "implicit dynamic", "eigenvalue", "thermal"}
    cannot = {"openradioss": implicit | {"explicit-implicit mixed"}, "ansys": {"explicit", "explicit-implicit mixed"}, "abaqus": {"explicit-implicit mixed"}, "gmsh": set()}
    for name, cards, kind in cases:
        # 종류를 정하는 칸이 변수면 풀지 못하는 해석이 아니라 읽지 못한 칸을 말한다
        var = "&flag" in cards
        said = "해석 종류를 정하는 칸(IMFLAG &flag)을 읽지 못했다. 모델만 옮겼다" if var else "이 대상은 이 해석 종류를 풀지 못한다. 모델만 옮겼다"
        write(os.path.join(wd, "d.k"), body + cards + "*END\n")
        for t, no in cannot.items():
            rc, out, m, rep = run(binary, wd, t)
            text = open(os.path.join(wd, t + READERS.get(t, (".k", None))[0]), encoding="utf-8").read()
            only, first = kind in no, [l for l in text.split("\n") if l[:1] in "$!" or l[:2] == "**"][:1]
            if t == "abaqus":
                first = text.split("\n")[2:3]
            a = rep["analysis"]
            check("K-1 ★%s · %s — 해석 종류를 읽고 풀지 못할 때만 말한다" % (name, t), (a["type"], a["model_only"], a["note"]) == (kind, only, said if only else None) and
                  list(rep)[0] == "analysis" and (said + "(" in out) == only and ("MODEL ONLY" in text) == only and (not only or rc == 3), (rc, a, out))
            if only:
                check("K-2 %s · %s — 파일 머리의 맨 앞 줄이 그 말이다" % (name, t), "MODEL ONLY" in first[0] and "(%s)" % ("IMFLAG &flag" if var else kind) in first[0] and first[0].isascii(), first)
                k = kws(rep)
                check("K-3 %s · %s — 끝 시각 카드가 못 옮김이고 까닭이 그 말이다" % (name, t), k["*CONTROL_TERMINATION"]["dropped"] == 1 and k["*CONTROL_TERMINATION"]["why"] == [said], k["*CONTROL_TERMINATION"])
            if t == "openradioss":
                cards_out = [l for l in text.split("\n") if l.startswith("*CONTROL_")]
                want = [x for x in ("*CONTROL_TERMINATION", "*CONTROL_TIMESTEP") if x in cards] if not only and "&tend" not in cards else []      # 정의 없는 변수를 쓰는 카드는 뺀다
                check("K-4 ★%s · openradioss — 풀지 못하면 끝 시각과 시간 간격이 파일에 없고, 풀면 그대로 있다" % name, [x for x in cards_out if x in ("*CONTROL_TERMINATION", "*CONTROL_TIMESTEP")] == want, cards_out)
                check("K-5 %s · openradioss — 재질 · 섹션 · 파트는 남는다" % name, all(x in text for x in ("*MAT_ELASTIC", "*SECTION_SOLID", "*PART")))
    write(os.path.join(wd, "d.k"), body + end + imp(1) + "*END\n")
    rc, out, m, rep = run(binary, wd, "openradioss", name="s", strict="true")
    check("K-6 strict — 모델만 옮길 덱은 쓰지 않는다", rc == 1 and not os.path.exists(os.path.join(wd, "s.k")) and rep["analysis"]["model_only"] is True, (rc, rep))


def section_l(binary, wd):
    print("[L 메시만 담는 대상 · 덱 결함]")
    c = lambda *v: "".join("%10s" % x for x in v)
    held = "".join("%8d%16.6f%16.6f%16.6f%8d%8d\n" % ((i,) + p + ((7, 0) if i == 1 else (0, 0))) for i, p in enumerate(HEX, 1))
    body = "*KEYWORD\n*NODE\n" + held + "*ELEMENT_SOLID_ORTHO\n" + ints([1, 1] + list(range(1, 9))) + "\n" + "%16.4f" * 3 % (1, 0, 0) + "\n" + "%16.4f" * 3 % (0, 1, 0) + "\n" + \
           "*PART\nblock\n" + c(1, 1, 1) + "\n*SECTION_SOLID\n" + c(1, 1) + "\n"
    rest = ["*MAT_ELASTIC", c(1, "2.0E-9", 7.0e4, 0.2), "*EOS_GRUNEISEN", c(1), "*HOURGLASS", c(1), "*DEFINE_CURVE", c(1), "%20g%20g" % (0, 0), "%20g%20g" % (1, 1), "*BOUNDARY_SPC_NODE", c(1, 0, 1), "*LOAD_NODE_POINT", c(1, 1, 1),
            "*INITIAL_VELOCITY_GENERATION", c(1, 2, 0.0, 1.0), c(0), "*DAMPING_GLOBAL", c(0, 0.1), "*CONTACT_AUTOMATIC_SINGLE_SURFACE", c(0), c(0), c(0), "*CONSTRAINED_NODAL_RIGID_BODY", c(1, 0, 1), "*CONSTRAINED_RIGID_BODY", c(1, 2),
            "*RIGIDWALL_PLANAR", c(0), c(0), c(0), "*CONTROL_TERMINATION", c(1.0), "*PARAMETER", "R thk      1.0", "*DATABASE_GLSTAT", c(1.0), "*ELEMENT_PLOTEL", "$ 빈 블록"]
    write(os.path.join(wd, "d.k"), body + "\n".join(rest) + "\n*END\n")
    rc, out, m, rep = run(binary, wd, "gmsh", strict="true")
    k = kws(rep)
    names = [l for l in rest if l[0] == "*" and l not in ("*DATABASE_GLSTAT", "*ELEMENT_PLOTEL")] + ["*SECTION_SOLID"]
    check("L-1 ★메시가 온전하면 strict 에서도 rc 0 — 절점 여덟 · 요소 하나 · 파트 하나", rc == 0 and len(m.nodes) == 8 and m.parts[1] == {1} and rep["summary"]["approx"] == rep["summary"]["dropped"] == 0, out)
    check("L-2 재질 · 섹션 · 구속 · 하중 · 접촉 · 해석 설정은 뜻 없음이고 까닭이 있다", all(k[x]["ignored"] == 1 and "메시만 담는다" in k[x]["why"][0] for x in names), {x: k[x] for x in names if k[x]["ignored"] != 1})
    check("L-3 몇 장을 안 실었는지 말한다(덱의 틀 · 출력 요청은 세지 않는다)", "싣지 않은 카드 %d 장" % len(names) in out, (len(names), out))
    check("L-4 절점 카드의 구속 · 요소의 재질축은 까닭만 남기고 분류를 올리지 않는다", k["*NODE"]["exact"] == 1 and "TC · RC" in " ".join(k["*NODE"]["why"]) and k["*ELEMENT_SOLID_ORTHO"]["exact"] == 1 and "ORTHO" in " ".join(k["*ELEMENT_SOLID_ORTHO"]["why"]), k["*NODE"])
    for t in ("abaqus", "ansys"):
        k = kws(run(binary, wd, t)[3])
        check("L-5 %s — 같은 카드가 옮겨지거나 근사 · 못 옮김으로 남는다" % t, k["*NODE"]["exact"] == 1 and not k["*NODE"]["why"] and k["*MAT_ELASTIC"]["ignored"] == 0 and k["*CONTACT_AUTOMATIC_SINGLE_SURFACE"]["ignored"] == 0, k["*NODE"])
        check("L-6 ★%s — 매뉴얼에 없는 이름(*CONSTRAINED_RIGID_BODY)은 덱 결함으로 말한다" % t, k["*CONSTRAINED_RIGID_BODY"]["dropped"] == 1 and k["*CONSTRAINED_RIGID_BODY"]["why"][0].startswith("덱 결함") and "*CONSTRAINED_RIGID_BODIES" in k["*CONSTRAINED_RIGID_BODY"]["why"][0], k["*CONSTRAINED_RIGID_BODY"])
    for kw, card in (("*PART_MOVE", c(1, 1.0)), ("*NODE_TRANSFORM", c(1, 1)), ("*FROBNICATE", c(1))):
        write(os.path.join(wd, "d.k"), body + "\n".join(rest + [kw, card]) + "\n*END\n")
        rc, out, m, rep = run(binary, wd, "gmsh")
        check("L-7 %s — 메시를 바꾸거나 모르는 카드는 Gmsh 에서도 못 옮김 · rc 3" % kw, rc == 3 and kws(rep)[kw]["dropped"] == 1, out)


def section_m(binary, wd):
    print("[M 칸 규칙 — 빈 칸 · 수가 아닌 칸 · PID · N4]")
    c = lambda *v: "".join("%10s" % x for x in v)
    n8 = lambda i, x, y, z, *hold: "%8s" % i + "".join("%16s" % v for v in (x, y, z)) + "".join("%8s" % v for v in hold)
    rest = "*PART\nbox\n" + c(1, 1, 1) + "\n*SECTION_SOLID\n" + c(1, 1) + "\n*MAT_ELASTIC\n" + c(1, "7.85E-9", "210000.", 0.3) + "\n"
    hexa = "*ELEMENT_SOLID\n" + ints([1, 1] + list(range(1, 9))) + "\n"

    def deck(nodes=None, elems=hexa, tail=rest, kw="*KEYWORD\n*NODE\n"):
        """nodes = {번호: 줄} — 그 절점의 줄만 바꾼다"""
        rows = {i: n8(i, *p) for i, p in enumerate(HEX, 1)}
        rows.update(nodes or {})
        write(os.path.join(wd, "d.k"), kw + "\n".join(rows.values()) + "\n" + elems + tail + "*END\n")

    # 절점 줄 — 칸 값이 이긴다(Vol_I 19252 — 빈 칸은 기본값)
    good = [("고정폭 x · y 를 비움", 5, n8(5, "", "", 1.0, 7, 7), (0, 0, 1)), ("고정폭 y 를 비움(TC/RC 없음)", 2, n8(2, 1.0, "", 0.0), (1, 0, 0)), ("쉼표 y · z 를 비움", 2, "2,1.5,,,7,7", (1.5, 0, 0)),
            ("쉼표 x · y 를 비움", 5, "5,,,1.0", (0, 0, 1)), ("쉼표 뒤를 안 적음", 1, "1", (0, 0, 0)), ("D 지수", 2, "2,1.0D0,0.,0.", (1, 0, 0)), ("칸이 꽉 차 붙은 좌표", 7, "%8d%16.9E%16.9E%16.9E%8d%8d" % (7, 1.0, -1.0, 1.0, 0, 0), (1, -1, 1)),
            ("칸에 맞지 않는 띄어쓰기", 3, "3 1.0 1.0 0.0", (1, 1, 0)), ("줄 끝 주석", 3, n8(3, 1.0, 1.0, "") + " $ 0.7 8 9", (1, 1, 0)),
            ("번호가 칸을 넘는 띄어쓰기", 900, "%10d%16.7e%16.7e%16.7e" % (900, 1.0, 1.0, 0.5), (1, 1, 0.5))]
    for name, i, row, want in good:
        for t in ("abaqus", "ansys", "gmsh"):
            deck({i: row})
            rc, out, m, rep = run(binary, wd, t)
            got = m.nodes.get(i) if m else None
            check("M-1 ★%s — 절점 줄 · %s: 좌표가 칸 자리대로다" % (t, name), got is not None and all(abs(a - b) < 1e-12 for a, b in zip(got, want)) and kws(rep)["*NODE"]["exact"] == 1 and len(m.nodes) == 8 + (i > 8), (rc, got, want, out[-400:]))
    deck({1: n8(1, 0.0, 0.0, 0.0, "", 7)})
    run(binary, wd, "abaqus")
    inp = open(os.path.join(wd, "abaqus.inp")).read()
    run(binary, wd, "ansys")
    cdb = open(os.path.join(wd, "ansys.cdb")).read()
    held = set(re.findall(r"^D,1,(\w+)", cdb, re.M))
    check("M-2 ★TC 를 비우고 RC 7 만 적은 절점은 회전만 고정이다(솔리드 절점에는 회전이 없다)", not re.search(r"^1, [123],", inp, re.M) and not held & {"UX", "UY", "UZ"}, (held, re.findall(r"^1, \d.*", inp, re.M)))
    for name, i, row in (("포트란 지수 150-2", 2, "2,150-2,0.,0."), ("1.x", 2, n8(2, "1.x", 0.0, 0.0)), ("번호를 비움", 2, ",1.0,0.0,0.0"), ("넘치는 수", 2, "2,1E400,0.,0.")):
        for t in ("abaqus", "gmsh"):
            deck({i: row, 9: n8(9, 5.0, 5.0, 5.0), 10: n8(10, 6.0, 5.0, 5.0), 11: n8(11, 6.0, 6.0, 5.0), 12: n8(12, 5.0, 5.0, 6.0)}, hexa + ints([2, 1, 9, 10, 11, 12, 12, 12, 12, 12]) + "\n")
            rc, out, m, rep = run(binary, wd, t)
            k = kws(rep)["*NODE"]
            check("M-3 ★%s — 절점 줄의 %s 는 짐작하지 않고 덱 결함으로 말한다 · 그 절점을 쓰는 요소도 못 옮김" % (t, name), rc == 3 and i not in m.nodes and k["dropped"] == 1 and "덱 결함" in " ".join(k["why"]) and
                  kws(rep)["*ELEMENT_SOLID"]["dropped"] == 1 and len(m.elems) == 1, (rc, k, m and m.nodes.get(i)))
    deck({2: n8(2, 1.0, 0.0, 0.0, "x", 7)})
    rc, out, m, rep = run(binary, wd, "gmsh")
    check("M-4 TC 칸만 수가 아니면 좌표는 옮기고 덱 결함으로 말한다", m.nodes[2] == (1, 0, 0) and "TC · RC" in " ".join(kws(rep)["*NODE"]["why"]), kws(rep)["*NODE"])
    deck({i: "%8d%32.16f%32.16f%32.16f" % ((i,) + p) for i, p in enumerate(HEX, 1)})
    rc, out, m, rep = run(binary, wd, "gmsh")
    check("M-5 ★칸 자리와 띄어쓰기가 다른 값인 줄(칸 폭을 넓게 쓴 덱)은 띄어쓰기로 읽고 덱 결함으로 말한다", rc == 3 and m.nodes == dict(enumerate(HEX, 1)) and "칸 자리" in " ".join(kws(rep)["*NODE"]["why"]), (rc, kws(rep)["*NODE"]))

    # 같은 번호를 두 번 적은 요소는 뒤의 카드가 이긴다 — 두께도 뒤의 것이고, 못 옮긴 것은 앞의 카드다. 방향 절점이 없는 보는 요소째 뺀다
    shell = "*PART\nskin\n" + c(3, 3, 1) + "\n*SECTION_SHELL\n" + c(3, 2) + "\n" + c(0.5) + "\n*ELEMENT_SHELL_THICKNESS\n"
    quad = lambda n, t: ints([11, 3] + n) + "\n" + "%16.4f" * 4 % ((t,) * 4) + "\n"
    deck(elems=hexa, tail=rest + shell + quad([1, 2, 3, 4], 0.7) + "*ELEMENT_SHELL_THICKNESS\n" + quad([5, 6, 7, 8], 0.2))
    rc, out, m, rep = run(binary, wd, "ansys")
    two = [x["class"] for x in rep["cards"] if x["keyword"] == "*ELEMENT_SHELL_THICKNESS"]
    check("M-5b ★겹친 셸 번호 — 뒤 카드의 절점 · 두께이고 앞 카드가 dropped 다", m.elems[11][1] == (5, 6, 7, 8) and abs(m.thick[m.sec_of[11]] - 0.2) < 1e-12 and two == ["dropped", "exact"], (m.elems[11], m.thick, two))
    beam = "*PART\nbar\n" + c(4, 4, 1) + "\n*SECTION_BEAM\n" + c(4, 1) + "\n" + c(1.0, 1.0) + "\n*ELEMENT_BEAM\n" + ints([21, 4, 1, 2, 4]) + "\n" + ints([22, 4, 1, 2, 999]) + "\n"
    deck(elems=hexa, tail=rest + beam)
    rc, out, m, rep = run(binary, wd, "abaqus")
    check("M-5c ★방향 절점(N3)이 정의되지 않은 보는 빼고 dropped 로 말한다", 21 in m.elems and 22 not in m.elems and "정의되지 않은" in " ".join(kws(rep)["*ELEMENT_BEAM"]["why"]), (list(m.elems), kws(rep)["*ELEMENT_BEAM"]))

    # 요소 줄 — PID 가 없으면 그 요소만 뺀다. 보고는 늘 쓴다
    solid2 = lambda pid: hexa + "%8d%8s" % (2, pid) + ints([2, 3, 4, 1, 6, 7, 8, 5]) + "\n"
    faults = [("고정폭 0", solid2(0)), ("고정폭 비움", solid2("")), ("고정폭 음수", solid2(-1)), ("쉼표 비움", hexa + "2,,2,3,4,1,6,7,8,5\n"), ("쉼표 0", hexa + "2,0,2,3,4,1,6,7,8,5\n"), ("두 줄 꼴", hexa + "2,\n2,3,4,1,6,7,8,5,0,0\n"),
              ("셸 비움", hexa + "*ELEMENT_SHELL\n2,,1,2,3,4\n"), ("셸 0", hexa + "*ELEMENT_SHELL\n" + ints([2, 0, 1, 2, 3, 4]) + "\n"), ("두께 셸 비움", hexa + "*ELEMENT_TSHELL\n2,,1,2,3,4,5,6,7,8\n"), ("보 0", hexa + "*ELEMENT_BEAM\n" + ints([2, 0, 1, 2, 3]) + "\n"),
              ("보 비움", hexa + "*ELEMENT_BEAM\n2,,1,2,3\n"), ("이산 0", hexa + "*ELEMENT_DISCRETE\n" + ints([2, 0, 1, 2]) + "\n")]
    for name, el in faults:
        for t in ("abaqus", "ansys", "gmsh"):
            deck(elems=el)
            for f in (t + ".json",):
                if os.path.exists(os.path.join(wd, f)):
                    os.remove(os.path.join(wd, f))
            rc, out, m, rep = run(binary, wd, t)
            kw = [l for l in el.split("\n") if l.startswith("*")][-1]
            check("M-6 ★%s — PID 가 없는 요소(%s): 죽지 않고 그 요소만 빼며 덱 결함으로 말한다" % (t, name), rc == 3 and rep and len(m.elems) == 1 and any(x["keyword"] == kw and x["class"] == "dropped" and "PID" in " ".join(x["why"]) for x in rep["cards"]), (rc, out[-500:]))
    shell = "*PART\nsh\n" + c(2, 2, 1) + "\n*SECTION_SHELL\n" + c(2, 2) + "\n" + c(1.0) + "\n"
    rows = "11,2,1,2,3,4\n12,2,1,2,3\n13,2,1,2,3,3\n14,2,1,2,3,0\n15,2,5,6,7,\n" + ints([16, 2, 5, 6, 7]) + "\n" + ints([17, 2, 5, 6, 7]) + " " * 8 + "\n18 2 5 6 7 8\n"
    for t in ("abaqus", "ansys", "gmsh"):
        deck(elems=hexa + "*ELEMENT_SHELL\n" + rows, tail=rest + shell)
        rc, out, m, rep = run(binary, wd, t)
        tri = sorted(v for v in (tuple(e[2]) if len(e) > 2 else e[1] for e in m.elems.values()) if len(v) == 3) if m else None
        check("M-7 ★%s — N4 를 비운 셸 줄은 삼각형이다(쉼표 · 고정폭 · 0 과 같다)" % t, m and len(m.elems) == 9 and tri == [(1, 2, 3)] * 3 + [(5, 6, 7)] * 3 and kws(rep)["*ELEMENT_SHELL"]["exact"] == 1, (rc, tri, kws(rep)["*ELEMENT_SHELL"]))
        deck(elems=hexa + "*ELEMENT_SHELL\n11,2,1,,3,4\n" + ints([12, 2, 1]) + " " * 8 + ints([3, 4]) + "\n", tail=rest + shell)
        rc, out, m, rep = run(binary, wd, t)
        check("M-8 ★%s — 앞 세 절점 칸을 비운 셸은 삼각형으로 짐작하지 않고 뺀다" % t, m and len(m.elems) == 1 and kws(rep)["*ELEMENT_SHELL"]["dropped"] == 1, (rc, m and m.elems))

    # 값 칸 — 수가 아닌 글자를 0(= 기본값)으로 읽고 지나가지 않는다
    quad = "*ELEMENT_SHELL\n" + ints([11, 2, 1, 2, 3, 4]) + "\n"
    sec = lambda one, two: "*PART\nsh\n" + c(2, 2, 1) + "\n*SECTION_SHELL\n" + one + "\n" + two + "\n"
    bad = [("섹션 T2", "*SECTION_SHELL", quad, sec(c(2, 2), c(1.0, "2.x", 1.0, 1.0))), ("섹션 ELFORM", "*SECTION_SHELL", quad, sec(c(2, "2x"), c(1.0))), ("섹션 NIP", "*SECTION_SHELL", quad, sec(c(2, 2, 1.0, "5x"), c(1.0))),
           ("요소 두께", "*ELEMENT_SHELL_THICKNESS", quad.replace("SHELL", "SHELL_THICKNESS") + "%16s" * 4 % ("2.x", 2.0, 2.0, 2.0) + "\n", shell), ("질량", "*ELEMENT_MASS", quad + "*ELEMENT_MASS\n%8d%8d%16s\n" % (21, 1, "1.x"), shell),
           ("층 두께", "*PART_COMPOSITE", quad, "*PART_COMPOSITE\nsh\n" + c(2, 2) + "\n" + c(1, 0.5, 0.0, "", 1, "0.5x", 90.0) + "\n")]
    for name, kw, el, tail in bad:
        for t in ("abaqus", "ansys"):
            deck(elems=hexa + el, tail=rest + tail)
            rc, out, m, rep = run(binary, wd, t)
            k = kws(rep)[kw]
            check("M-9 ★%s — %s 칸이 수가 아니면 덱 결함으로 말한다" % (t, name), rc == 3 and k["dropped"] == 1 and any("덱 결함" in w and "수가 아" in w for w in k["why"]), k)
    for t in ("abaqus", "ansys"):
        deck(elems=hexa + quad.replace("SHELL", "SHELL_THICKNESS") + "%16s" * 5 % (2.0, 2.0, 2.0, 2.0, 30.0) + "\n*ELEMENT_MASS\n%8d%8d%16s\n" % (21, 1, "1.5D-3"), tail=rest + shell)
        rc, out, m, rep = run(binary, wd, t)
        k = kws(rep)
        check("M-10 %s — 두께 카드의 BETA 는 근사로 말하고, D 지수의 질량은 그 값이다" % t, k["*ELEMENT_SHELL_THICKNESS"]["approx"] == 1 and "BETA" in " ".join(k["*ELEMENT_SHELL_THICKNESS"]["why"]) and sorted(m.mass.values()) == [1.5e-3], (k["*ELEMENT_SHELL_THICKNESS"], m.mass))


def section_n(binary, wd):
    print("[N 카드 표 — 인클루드의 틀 · 들여 쓴 키워드 · 빈 접촉]")
    c = lambda *v: "".join("%10s" % x for x in v)
    mesh = "*NODE\n" + "".join("%8d%16.6f%16.6f%16.6f\n" % ((i,) + p) for i, p in enumerate(HEX, 1)) + "*ELEMENT_SOLID\n" + ints([1, 1] + list(range(1, 9))) + "\n"
    rest = "*PART\nbox\n" + c(1, 1, 1) + "\n*SECTION_SOLID\n" + c(1, 1) + "\n*MAT_ELASTIC\n" + c(1, "7.85E-9", "210000.", 0.3) + "\n"
    end = "*CONTROL_TERMINATION\n" + c(0.001) + "\n*END\n"
    write(os.path.join(wd, "m.k"), "*KEYWORD\n" + mesh + "*END\n*SET_NODE_LIST\n" + c(1) + "\n" + c(1, 2) + "\n*PART\n")
    write(os.path.join(wd, "d.k"), "*KEYWORD\n*INCLUDE\nm.k\n" + rest + "*END\n*NODE\n")
    rc, out, m, rep = run(binary, wd, "gmsh")
    got = [(x["keyword"], x["file"], x["line"]) for x in rep["cards"]]
    want = {("*KEYWORD", "d.k", 1), ("*INCLUDE", "d.k", 3), ("*KEYWORD", "m.k", 1), ("*NODE", "m.k", 2), ("*ELEMENT_SOLID", "m.k", 11), ("*END", "m.k", 13), ("*END", "d.k", 11)}
    check("N-1 ★인클루드의 *KEYWORD · *END 도 대장에 하나씩 오른다(뜻 없음)", rc == 0 and want <= set(got) and len(got) == len(set(got)) == 10 and kws(rep)["*END"]["ignored"] == 2 and kws(rep)["*KEYWORD"]["ignored"] == 2, got)
    check("N-2 인클루드의 *END 뒤 키워드도 센다(주 덱 하나 · 인클루드 둘)", rep["keywords_after_end"] == 3, rep["keywords_after_end"])
    write(os.path.join(wd, "m.k"), mesh)
    write(os.path.join(wd, "d.k"), "*KEYWORD\n*INCLUDE\nm.k\n*INCLUDE\nm.k\n" + rest + "*END\n")
    rc, out, m, rep = run(binary, wd, "gmsh")
    check("N-3 ★같은 파일을 두 번 끌어온 덱 — 순환이 아니라 두 번이라고 말한다(파일 · 줄)", rc == 1 and "두 번" in rep["error"] and "순환" not in rep["error"] and "d.k:5" in rep["error"], rep["error"])
    write(os.path.join(wd, "m.k"), mesh + "*INCLUDE\nd.k\n")
    write(os.path.join(wd, "d.k"), "*KEYWORD\n*INCLUDE\nm.k\n" + rest + "*END\n")
    rc, out, m, rep = run(binary, wd, "gmsh")
    check("N-4 정말 돌아오는 인클루드는 그대로 순환이라 말한다", rc == 1 and "순환" in rep["error"], rep["error"])
    write(os.path.join(wd, "d.k"), "*KEYWORD\n" + mesh + rest + " *CONTACT_AUTOMATIC_SINGLE_SURFACE\n" + c(0) + "\n\n\n" + end)
    for t in ("abaqus", "ansys", "openradioss", "gmsh"):
        rc, out, m, rep = run(binary, wd, t)
        k = kws(rep)["*MAT_ELASTIC"]
        check("N-5 ★%s — 들여 쓴 *CONTACT 는 앞 카드의 자료다: 그 카드에 덱 결함이라 말한다" % t, (rc == 0 and k["ignored"] == 1 if t == "gmsh" else rc == 3 and k["approx"] == 1) and "1 열" in " ".join(k["why"]) and "*CONTACT_AUTOMATIC_SINGLE_SURFACE" in " ".join(k["why"]), k)
    text, classes = {}, {}
    for name, cards in (("0 하나", c(0) + "\n\n\n"), ("빈 줄 셋", "\n\n\n"), ("칸만큼의 빈칸", (" " * 80 + "\n") * 3)):
        write(os.path.join(wd, "d.k"), "*KEYWORD\n" + mesh + rest + "*CONTACT_AUTOMATIC_SINGLE_SURFACE\n" + cards + end)
        for t in ("abaqus", "ansys", "openradioss"):
            rc, out, m, rep = run(binary, wd, t)
            text[t, name] = [l for l in open(os.path.join(wd, t + {"abaqus": ".inp", "ansys": ".cdb", "openradioss": ".k"}[t])).read().split("\n") if not l.startswith(("**", "!", "$"))]
            classes[t, name] = [(x["class"], x["why"]) for x in rep["cards"] if x["keyword"].startswith("*CONTACT_")]
    for t in ("abaqus", "ansys"):
        check("N-6 ★%s — 빈 카드 셋인 접촉은 첫 칸에 0 을 적은 접촉과 같은 산출 · 같은 말이다" % t, all(text[t, x] == text[t, "0 하나"] and classes[t, x] == classes[t, "0 하나"] for x in ("빈 줄 셋", "칸만큼의 빈칸")) and classes[t, "0 하나"][0][0] != "ignored", {k: v for k, v in classes.items() if k[0] == t})
    check("N-7 .inp — 그 접촉은 모든 면의 일반 접촉이다", any(l.upper().startswith("*CONTACT INCLUSIONS, ALL EXTERIOR") for l in text["abaqus", "빈 줄 셋"]), [l for l in text["abaqus", "빈 줄 셋"] if "CONTACT" in l.upper()])
    for name, cards, cls in (("카드 없음", "", "ignored"), ("주석만", "$ 면\n$\n", "ignored"), ("빈 줄 하나", "\n", "dropped")):
        write(os.path.join(wd, "d.k"), "*KEYWORD\n" + mesh + rest + "*CONTACT_AUTOMATIC_SINGLE_SURFACE\n" + cards + end)
        rc, out, m, rep = run(binary, wd, "abaqus")
        got = [x for x in rep["cards"] if x["keyword"].startswith("*CONTACT_")][0]
        check("N-8 %s 인 접촉 블록은 %s" % (name, cls), got["class"] == cls and (cls == "ignored" or "덱 결함" in got["why"][0]), got)
    write(os.path.join(wd, "d.k"), "*KEYWORD\n" + mesh.split("*ELEMENT")[0] + "*ELEMENT_SHELL_SHL4_TO_SHL8\n" + ints([1, 1, 1, 2, 3, 4]) + "\n*PART\nbox\n" + c(1, 1, 1) + "\n*SECTION_SHELL\n" + c(1, 23, 1, 5) + "\n" + c(.5, .5, .5, .5) + "\n*MAT_ELASTIC\n" + c(1, "7.85E-9", "210000.", 0.3) + "\n" + end)
    for t in ("abaqus", "ansys", "gmsh"):
        rc, out, m, rep = run(binary, wd, t)
        k = kws(rep)["*ELEMENT_SHELL_SHL4_TO_SHL8"]
        check("N-9 ★%s — LS-DYNA 가 읽은 뒤 2차 셸로 바꾸는 카드(SHL4_TO_SHL8)는 근사라고 말한다" % t, rc == 3 and k["approx"] == 1 and "2차" in " ".join(k["why"]), (rc, k))


def section_o(binary, wd):
    print("[O 명시 해석의 Abaqus 요소 · 줄 길이]")
    c = lambda *v: "".join("%10s" % x for x in v)
    end, imp = "*CONTROL_TERMINATION\n" + c(0.001) + "\n", "*CONTROL_IMPLICIT_GENERAL\n" + c(1, 0.001) + "\n"
    d, want = zoo()
    quad = {6: "C3D10", 3: "C3D5", 7: "C3D20", 42: "S8R", 43: "STRI65"}
    says = lambda k: " ".join(k["why"])
    for name, tail in (("스텝 없음", ""), ("암시", end + imp)):
        write(os.path.join(wd, "d.k"), d.text(tail))
        rc, out, m, rep = run(binary, wd, "abaqus")
        k = kws(rep)
        check("O-1 %s — 2차 요소의 이름은 그대로이고 Explicit 말이 없다" % name, {p: m.etype[want[p][2]] for p in quad} == quad and "Abaqus/Explicit" not in says(k["*ELEMENT_SOLID"]) + says(k["*ELEMENT_SHELL"]) and
              k["*ELEMENT_SOLID"]["dropped"] == k["*ELEMENT_SHELL"]["dropped"] == 0, (rc, {p: m.etype[want[p][2]] for p in quad}))
    write(os.path.join(wd, "d.k"), d.text(end))
    rc, out, m, rep = run(binary, wd, "abaqus")
    k = kws(rep)
    check("O-2 ★명시 — 10 절점 사면체는 ELFORM 16 도 C3D10M 이다(C3D10 은 Standard 에만 있다)", m.etype[want[6][2]] == "C3D10M" and mids_ok(m, want[6][2]), m.etype[want[6][2]])
    check("O-3 ★명시 — C3D5 · C3D20 · S8R · STRI65 는 요소를 그대로 적고 못 옮김이라 말한다(이름마다)", rc == 3 and all(m.etype[want[p][2]] == quad[p] for p in (3, 7, 42, 43)) and
          k["*ELEMENT_SOLID"]["dropped"] == k["*ELEMENT_SHELL"]["dropped"] == 1 and all(x in says(k["*ELEMENT_SOLID"]) for x in ("C3D5", "C3D20", "Abaqus/Explicit")) and
          all(x in says(k["*ELEMENT_SHELL"]) for x in ("S8R", "STRI65", "Abaqus/Explicit")) and "C3D10" not in says(k["*ELEMENT_SOLID"]), (k["*ELEMENT_SOLID"], k["*ELEMENT_SHELL"]))
    check("O-4 명시 — 두께 셸 · 보 · 질량 카드에는 그 말이 없다", not any("Abaqus/Explicit" in says(k[x]) for x in ("*ELEMENT_TSHELL", "*ELEMENT_BEAM", "*ELEMENT_MASS")))
    T = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)]
    for ef in (16, 17):
        t = Deck()
        t.order["*ELEMENT_SOLID"].append(solid(1, 1, t.add(T + [mid(T[a], T[b]) for a, b in DMID["tet10"]])))
        t.parts[1] = ("tet", "SOLID", ((ef,),))
        write(os.path.join(wd, "d.k"), t.text(end))
        rc, out, m, rep = run(binary, wd, "abaqus")
        check("O-5 ★10 절점 사면체뿐인 명시 덱(ELFORM %d) — 못 옮김이 없다" % ef, rep["summary"]["dropped"] == 0 and m.etype[1] == "C3D10M" and "C3D10M" in says(kws(rep)["*SECTION_SOLID"]), rep["summary"])

    # 줄 길이 — 파트 · 재질 제목이 80 글자인 셸 · 솔리드 · 응집 · 강체 · 묶음
    L = lambda ch: (ch + "ong_name_") * 9
    nodes = "".join("%8d%16.6f%16.6f%16.6f\n" % ((i,) + p) for i, p in enumerate(HEX + [(x + 3, y, z) for x, y, z in HEX] + [(x + 6, y, z) for x, y, z in HEX], 1))
    deck = "*KEYWORD\n*NODE\n" + nodes + "*ELEMENT_SHELL\n" + ints([1, 1, 1, 2, 3, 4]) + "\n*ELEMENT_SOLID\n" + ints([2, 2] + list(range(9, 17))) + "\n" + ints([3, 3] + list(range(17, 25))) + "\n"
    deck += "*PART\n%s\n%s\n*PART\n%s\n%s\n*PART\n%s\n%s\n" % (L("L"), c(1, 1, 1, 0, 1), L("M"), c(2, 2, 2, 0, 1), L("N"), c(3, 2, 3))
    deck += "*SECTION_SHELL\n" + c(1, 2, 0.8333, 5) + "\n" + c(*[".12345678"] * 4, ".7654321", "1.2345E-9") + "\n*SECTION_SOLID\n" + c(2, 1) + "\n*HOURGLASS\n" + c(1, 4, 0.05) + "\n"
    for mid_, ch in ((1, "R"), (2, "S")):
        deck += "*MAT_ELASTIC_TITLE\n%s\n%s\n" % (L(ch), c(mid_, "7.85E-9", "210000.", 0.3))
    deck += "*MAT_RIGID_TITLE\n%s\n%s\n%s\n\n" % (L("T"), c(3, "7.85E-9", "210000.", 0.3), c(1, 1, 1))
    deck += "*CONSTRAINED_EXTRA_NODES_SET\n" + c(3, 7) + "\n*SET_NODE_LIST_TITLE\n%s\n%s\n%s\n" % (L("X"), c(7), c(9, 10, 11, 12))
    write(os.path.join(wd, "d.k"), deck + end + "*END\n")
    subprocess.run([binary, "export_solver", "abaqus.yaml"], cwd=wd, capture_output=True, timeout=600)
    text = open(os.path.join(wd, "abaqus.inp")).read()
    check("O-6 ★이름이 길어도 256 글자를 넘는 줄이 없다(UG 1.2.1)", max(map(len, text.split("\n"))) <= 256, [(len(l), l) for l in text.split("\n") if len(l) > 256])
    joined = re.sub(r"(?m)^(\*[^*].*),\n", r"\1, ", text)                    # 쉼표로 끝난 키워드 줄은 다음 줄로 이어진다
    line = lambda kw: [l for l in joined.split("\n") if l.startswith(kw + ",")]
    shell = {k.split("=")[0].strip(): k.split("=")[-1].strip() for k in line("*SHELL SECTION")[0].split(",")[1:]} if line("*SHELL SECTION") else {}
    check("O-7 ★셸 섹션 — 이은 줄에 인자가 다 있다(요소 세트 · 재질 · 적분 · 기준면 · 덧질량 · 제어)", set(shell) == {"ELSET", "MATERIAL", "SECTION INTEGRATION", "OFFSET", "DENSITY", "CONTROLS"} and
          len(shell["ELSET"]) == len(shell["MATERIAL"]) == 80 and shell["OFFSET"] == "0.38271605" and shell["CONTROLS"] == "HG_STIFFNESS", (shell, line("*SHELL SECTION")))
    check("O-8 강체 — 이은 줄에 요소 세트와 더한 절점이 다 있다", line("*RIGID BODY") and "ELSET=P3_" in line("*RIGID BODY")[0] and "NSET=" in line("*RIGID BODY")[0], line("*RIGID BODY"))


def section_p(binary, wd):
    print("[P 파일 이름 — 남의 파일 · 보고]")
    c = lambda *v: "".join("%10s" % x for x in v)
    body = "*KEYWORD\n*NODE\n" + "".join("%8d%16.9f%16.9f%16.9f\n" % ((i,) + tuple(p)) for i, p in enumerate(HEX, 1)) + "*ELEMENT_SOLID\n" + ints([1, 1] + list(range(1, 9))) + \
           "\n*PART\n\n" + c(1, 1, 1) + "\n*SECTION_SOLID\n" + c(1, 1) + "\n*MAT_ELASTIC\n" + c(1, "2.0E-9", 7.0e4, 0.2) + "\n"
    load = "*CONTROL_TERMINATION\n" + c(1.0) + "\n*CONTROL_IMPLICIT_GENERAL\n" + c(1, 0.1) + "\n*DEFINE_CURVE\n" + c(9) + "\n%20g%20g\n%20g%20g\n" % (0, 0, 1, 1) + "*LOAD_NODE_POINT\n" + c(7, 1, 9, 5.0) + "\n"
    write(os.path.join(wd, "d.k"), body + load + "*END\n")
    write(os.path.join(wd, "plain.k"), body + "*END\n")
    path = lambda n: os.path.join(wd, n)
    mine = "! my own load steps\nD,ALL,ALL\n"
    for name, text in (("글", mine), ("빈 파일", ""), ("CRLF 로 바꾼 표지", "! KooRemapper export_solver load file\r\nFINISH\r\n")):
        write(path("a_loads.inp"), text)
        write(path("a.cdb"), "앞 산출\n")
        rc, out, m, rep = run(binary, wd, "ansys", name="a")
        check("P-1 ★우리 표지가 없는 a_loads.inp(%s)가 있으면 rc 1 — 이름을 말하고 세 파일 가운데 보고만 쓴다" % name, rc == 1 and "a_loads.inp" in rep["error"] and "a_loads.inp" in out and
              open(path("a_loads.inp"), newline="").read() == text and open(path("a.cdb"), encoding="utf-8").read() == "앞 산출\n" and rep["output_written"] is False, (rc, rep.get("error"), out))
    rc, out, m, rep = run(binary, wd, "ansys", name="a", model="plain.k")
    check("P-2 하중이 없는 덱은 그 파일과 상관없다 — 쓰고 그대로 둔다", rc in (0, 3) and rep["output_written"] and rep["loads_file"] is None and os.path.exists(path("a_loads.inp")), (rc, out))
    for n in ("a_loads.inp", "a.cdb"):
        if os.path.exists(path(n)):
            os.remove(path(n))
    first = run(binary, wd, "ansys", name="a")
    again = run(binary, wd, "ansys", name="a")
    check("P-3 우리가 쓴 하중 파일은 다시 낼 때 덮는다", first[0] == again[0] == 3 and again[3]["loads_file"] == "a_loads.inp" and open(path("a_loads.inp")).readline() == "! KooRemapper export_solver load file\n", (first[0], again[0], again[1]))
    names = {}
    for t, ext in (("abaqus", ".inp"), ("ansys", ".cdb"), ("gmsh", ".msh"), ("openradioss", ".rad.k")):
        write(path("n.yaml"), "model: d.k\ntarget: %s\noutput: n%s\n" % (t, ext))
        before = set(os.listdir(wd))
        p = subprocess.run([binary, "export_solver", "n.yaml"], cwd=wd, capture_output=True, timeout=600)
        names[t] = sorted(f for f in set(os.listdir(wd)) - before if f.endswith(".json"))
    check("P-4 ★산출 이름의 앞이 같아도 보고는 대상마다 따로다", names == {"abaqus": ["n_abaqus_export.json"], "ansys": ["n_ansys_export.json"], "gmsh": ["n_gmsh_export.json"], "openradioss": ["n.rad_openradioss_export.json"]}, names)
    check("P-5 보고마다 제 대상이다", all(os.path.exists(path(f[0])) and json.load(open(path(f[0]), encoding="utf-8"))["target"] == t for t, f in names.items() if f), names)
    write(path("n.yaml"), "model: d.k\ntarget: abaqus\n")
    subprocess.run([binary, "export_solver", "n.yaml"], cwd=wd, capture_output=True, timeout=600)
    check("P-6 산출을 안 적으면 앞 판과 같은 이름(d_abaqus.inp · d_abaqus_export.json)", os.path.exists(path("d_abaqus.inp")) and os.path.exists(path("d_abaqus_export.json")) and not os.path.exists(path("d_abaqus_abaqus_export.json")), os.listdir(wd))


def section_q(binary, wd):
    print("[Q 재검토 — 명시의 쐐기 · 칸 안의 절점 줄 · 거절의 까닭 · 옮긴 수 · *PART 없는 요소 · 변수 · 두 번 적은 번호]")
    c = lambda *v, w=10: "".join("%*s" % (w, x) for x in v)
    grid = lambda rows, w=8: "*NODE\n" + "".join("%*d" % (w, i) + "".join("%*.9g" % (20 if w == 20 else 16, v) for v in p) + "\n" for i, p in rows)
    cube = list(enumerate(HEX, 1))
    brick = lambda e, p, n, w=8: "*ELEMENT_SOLID\n" + ints([e, p] + n, w=w) + "\n"
    part = lambda p, s, m, w=10: "*PART\np%d\n" % p + c(p, s, m, w=w) + "\n"
    steel = lambda m=1, w=10: "*MAT_ELASTIC\n" + c(m, "7.85E-9", "210000.", 0.3, w=w) + "\n"
    end = lambda t="0.001", more="": "*CONTROL_TERMINATION\n" + c(t) + "\n" + more + "*END\n"
    static = "*CONTROL_IMPLICIT_GENERAL\n" + c(1, 0.1) + "\n"
    path = lambda n: os.path.join(wd, n)
    say = lambda k: " ".join(k["why"])
    head = "*KEYWORD\n"

    # N6 — Abaqus/Explicit 의 C3D6 은 한 점 적분 + 모래시계 제어다(UG 28.1.4). LS-DYNA 15 는 두 점이다(Vol_I 3509). Standard 의 C3D6 은 두 점이라 그대로다
    for form, nodes, etype, wants in ((15, [1, 2, 6, 5, 4, 4, 7, 7], "C3D6", ("approx", "exact")), (2, list(range(1, 9)), "C3D8", ("exact", "exact")), (10, [1, 2, 4, 5, 5, 5, 5, 5], "C3D4", ("exact", "exact"))):
        for more, want in (("", wants[0]), (static, wants[1])):
            write(path("d.k"), head + grid(cube) + brick(1, 1, nodes) + part(1, 1, 1) + "*SECTION_SOLID\n" + c(1, form) + "\n" + steel() + end(more=more))
            rc, out, m, rep = run(binary, wd, "abaqus")
            k = kws(rep)["*SECTION_SOLID"]
            check("Q-1 ★ELFORM %d → %s(%s)는 %s 다" % (form, etype, "정적" if more else "명시", want), m.etype[1] == etype and k[want] == 1 and (want == "exact" or etype + "(정식이 꼭 같지는 않다)" in say(k)), (rc, m.etype, k))

    # B7 — 낱말이 저마다 제 칸 안이면 칸 자리대로다(왼쪽 · 가운데 맞춤). 두 칸에 걸친 줄은 M-5
    for w in (8, 10, 20):
        rw = 20 if w == 20 else 16
        flag = {8: "", 10: " I10=Y", 20: " LONG=Y"}[w]
        for how, fit in (("왼쪽", str.ljust), ("가운데", str.center), ("오른쪽", str.rjust)):
            row = lambda i, x, y, z, tc="0", rot="0": (fit(str(i), w) + "".join(fit(v, rw) for v in (x, y, z)) + fit(tc, w) + fit(rot, w)).rstrip() + "\n"
            rows = [row(i, *("%.1f" % v for v in p)) for i, p in cube]
            for name, i, line_, xyz, held in (("TC 를 비움", 1, row(1, "0.0", "0.0", "0.0", "", "7"), (0, 0, 0), {4, 5, 6}), ("TC 만 적음", 2, row(2, "1.0", "0.0", "0.0", "7", ""), (1, 0, 0), {1, 2, 3}),
                                              ("X 를 비움", 5, row(5, "", "0.0", "1.0", "", "4"), (0, 0, 1), {4, 5}), ("Y 를 비움", 3, row(3, "1.0", "", "0.5", "1", "2"), (1, 0, 0.5), {1, 5})):
                rows2 = list(rows)
                rows2[i - 1] = line_
                write(path("d.k"), "*KEYWORD" + flag + "\n*NODE\n" + "".join(rows2) + "*ELEMENT_SHELL\n" + ints([1, 1, 1, 2, 3, 4], w=w) + "\n" + ints([2, 1, 5, 6, 7, 8], w=w) + "\n" + part(1, 1, 1, 20 if w == 20 else 10) + "*SECTION_SHELL\n" +
                      c(1, 2, w=20 if w == 20 else 10) + "\n" + c(1.0, 1.0, 1.0, 1.0, w=20 if w == 20 else 10) + "\n" + steel(w=20 if w == 20 else 10) + "*END\n")
                got = {}
                for t in ("abaqus", "ansys", "gmsh"):
                    rc, out, m, rep = run(binary, wd, t)
                    text = open(path(t + READERS[t][0])).read()
                    dof = set()
                    if t == "abaqus":
                        for a, z in re.findall(r"^%d, (\d)(?:, (\d))?" % i, text.split("*BOUNDARY", 1)[-1], re.M):
                            dof |= set(range(int(a), int(z or a) + 1))
                    if t == "ansys":
                        dof = {("UX", "UY", "UZ", "ROTX", "ROTY", "ROTZ").index(q) + 1 for q in re.findall(r"^D,%d,(\w+)" % i, text, re.M)}
                    k = kws(rep)["*NODE"]
                    got[t] = (m.nodes.get(i), dof, k["dropped"] + k["approx"], "칸 자리" in say(k))
                check("Q-2 ★폭 %d · %s 맞춤 · %s — 세 대상이 같은 좌표 · 구속이고 덱 결함이라 하지 않는다" % (w, how, name), all(g[0] == xyz and not g[3] for g in got.values()) and got["abaqus"][1:3] == (held, 0) and got["ansys"][1:3] == (held, 0), got)

    # B10 — 못 읽은 절점 때문에 옮길 것이 없으면 거절하는 말에 그 수와 첫 줄이 있다
    bad = lambda x, i=2: "".join("%8d%16s%16.1f%16.1f\n" % (n, x if n == i else p[0], p[1], p[2]) for n, p in cube)
    rest = brick(1, 1, list(range(1, 9))) + part(1, 1, 1) + "*SECTION_SOLID\n" + c(1, 1) + "\n" + steel() + "*END\n"
    for name, x in (("포트란 지수", "150-2"), ("넘치는 수", "1E400"), ("글자", "abc")):
        for t in ("abaqus", "ansys", "gmsh", "openradioss"):
            write(path("d.k"), head + "$ note\n*NODE\n" + bad(x) + rest)
            rc, out, m, rep = run(binary, wd, t)
            e = rep["error"] or ""
            check("Q-3 ★%s · %s — 거절의 까닭에 못 읽은 절점 줄의 수와 첫 줄이 있다" % (t, name), rc == 1 and "절점 줄 1 개" in e and "d.k:5" in e and "정의되지 않은 절점을 쓰는 요소 1 개" in e and e in out, (rc, e))
    write(path("d.k"), head + "$ a\n$ b\n*INCLUDE\nsub.k\n" + rest)
    write(path("sub.k"), "*KEYWORD\n*NODE\n$ x\n" + "".join("%8d%16s\n" % (n, "abc") for n, p in cube) + "*END\n")
    rc, out, m, rep = run(binary, wd, "gmsh")
    check("Q-3b 절점이 하나도 안 읽히는 덱 — 인클루드의 파일 이름과 줄로 말한다", rc == 1 and "절점이 없다" in rep["error"] and "절점 줄 8 개" in rep["error"] and "sub.k:4" in rep["error"], rep["error"])
    write(path("d.k"), head + rest)
    rc, out, m, rep = run(binary, wd, "gmsh")
    check("Q-3c 절점 카드가 없는 덱은 전처럼 짧게 말한다", rc == 1 and "절점 줄" not in (rep["error"] or ""), rep["error"])

    # B11 — 보고의 written 은 파일에 있는 수다
    twice = grid(cube + [(8, (0, 1, 1.5))])
    for t in ("abaqus", "ansys", "gmsh"):
        write(path("d.k"), head + twice + grid([(7, (1, 1, 1.25)), (9, (2, 0, 0))]) + brick(1, 1, list(range(1, 9))) + part(1, 1, 1) + "*PART\nidle\n" + c(2, 2, 1) + "\nidle too\n" + c(3, 1, 1) + "\n*SECTION_SOLID\n" + c(1, 1) + "\n" + c(2, 1) + "\n" + steel() + "*END\n")
        rc, out, m, rep = run(binary, wd, t)
        k = kws(rep)
        rows = [(x["class"], x["items"], x["written"]) for x in rep["cards"] if x["keyword"] == "*NODE"]
        check("Q-4 ★%s — 두 번 적은 절점은 뒤의 것만 세고 까닭은 그대로다" % t, len(m.nodes) == 9 and m.nodes[8] == (0, 1, 1.5) and m.nodes[7] == (1, 1, 1.25) and rows == [("approx", 9, 7), ("approx", 2, 2)] and k["*NODE"]["written"] == 9 and "가운데" not in say(k["*NODE"]), (rows, len(m.nodes), k["*NODE"]))
        parts = {"abaqus": m.parts, "ansys": m.parts, "gmsh": m.parts}[t]
        rows = [(x["class"], x["items"], x["written"]) for x in rep["cards"] if x["keyword"] == "*PART"]
        check("Q-5 ★%s — 요소가 없는 파트는 옮긴 수에 들지 않는다" % t, len(parts) == 1 and rows == [("exact", 1, 1), ("approx", 2, 0)] and "가운데" not in say(k["*PART"]), (rows, k["*PART"], sorted(parts)))
        s = k["*SECTION_SOLID"]
        check("Q-6 ★%s — 쓰지 않은 섹션도 그렇다" % t, (s["items"], s["written"]) == ((2, 0) if t == "gmsh" else (2, 1)) and s["dropped"] == 0 and "가운데" not in say(s), s)

    # B12 — *PART 카드가 덱에 없는 요소. 재질 · 섹션 없이 나가니 못 옮김이다(gmsh 는 메시만 담으니 까닭만)
    bar = "*ELEMENT_BEAM\n" + ints([7, 6, 1, 2, 4]) + "\n"
    for name, el, kw in (("솔리드", brick(1, 5, list(range(1, 9))) + brick(2, 5, [2, 1, 4, 3, 6, 5, 8, 7]).split("\n", 1)[1], "*ELEMENT_SOLID"), ("셸", "*ELEMENT_SHELL\n" + ints([3, 5, 1, 2, 3, 4]) + "\n", "*ELEMENT_SHELL"), ("보", bar, "*ELEMENT_BEAM")):
        for t in ("abaqus", "ansys", "gmsh"):
            write(path("d.k"), head + grid(cube) + brick(9, 1, list(range(1, 9))) + el + part(1, 1, 1) + "*SECTION_SOLID\n" + c(1, 1) + "\n" + steel() + "*END\n")
            rc, out, m, rep = run(binary, wd, t)
            x = [x for x in rep["cards"] if x["keyword"] == kw][-1]
            pid = "6" if name == "보" else "5"
            check("Q-7 ★%s — *PART 가 없는 %s 요소를 말한다" % (t, name), x["class"] == ("exact" if t == "gmsh" else "dropped") and "*PART 카드가 덱에 없" in say(x) and "PID " + pid in say(x) and x["written"] == x["items"] and (rc == 0 if t == "gmsh" else rc == 3), (rc, x))
    write(path("d.k"), head + grid(cube) + brick(1, 1, list(range(1, 9))) + part(1, 1, 1) + "*SECTION_SOLID\n" + c(1, 1) + "\n" + steel() + "*END\n")
    rc, out, m, rep = run(binary, wd, "gmsh")
    check("Q-7b *PART 가 있는 덱에는 그 말이 없다", "*PART 카드가 덱에 없" not in json.dumps(rep, ensure_ascii=False), rep["cards"])
    write(path("d.k"), head + grid(cube) + brick(1, 7, list(range(1, 9))) + "*END\n")
    rc, out, m, rep = run(binary, wd, "abaqus")
    check("Q-7c 파트 · 섹션 · 재질 카드가 하나도 없는 덱(메시뿐)은 잃은 것이 없다 — 그래도 말은 한다", rc == 0 and kws(rep)["*ELEMENT_SOLID"]["exact"] == 1 and "PID 7" in say(kws(rep)["*ELEMENT_SOLID"]) and "덱 결함" not in say(kws(rep)["*ELEMENT_SOLID"]), (rc, rep["cards"]))

    # &변수 — 그 칸을 읽지 못한 카드는 못 옮김이다(제목의 & 는 변수가 아니다)
    par = "*PARAMETER\nR       th       1.0\nI       cs         2\n"
    shell = lambda t: "*ELEMENT_SHELL\n" + ints([2, 2, 1, 2, 3, 4]) + "\n" + part(2, 2, 1) + "*SECTION_SHELL\n" + c(2, 2) + "\n" + c(*[t] * 4) + "\n"
    nrb = "*SET_NODE_LIST\n" + c(3) + "\n" + c(5, 6) + "\n*CONSTRAINED_NODAL_RIGID_BODY\n" + c(9, "&cs", 3) + "\n"
    base = head + grid(cube) + brick(1, 1, list(range(1, 9))) + "*PART\nR&D box & lid\n" + c(1, 1, 1) + "\n*SECTION_SOLID_TITLE\nA & B\n" + c(1, 1) + "\n" + steel()
    for t in ("abaqus", "ansys"):
        for name, more, kw in (("셸 두께", shell("&th"), "*SECTION_SHELL"), ("셸의 SHRF", shell(1.0).replace("SHELL\n" + c(2, 2), "SHELL\n" + c(2, 2, "&th")), "*SECTION_SHELL"), ("음수 꼴의 SHRF", shell(1.0).replace("SHELL\n" + c(2, 2), "SHELL\n" + c(2, 2, "-&th")), "*SECTION_SHELL"), ("절점 강체의 CID", nrb, "*CONSTRAINED_NODAL_RIGID_BODY")):
            write(path("d.k"), base + more + par + end())
            rc, out, m, rep = run(binary, wd, t)
            k = kws(rep)
            check("Q-8 ★%s — %s 칸이 변수면 그 카드가 못 옮김이고 변수 탓이라 한다" % (t, name), rc == 3 and k[kw]["dropped"] == 1 and "&" in say(k[kw]) and k["*SECTION_SOLID_TITLE"]["dropped"] == 0 and [x["class"] for x in rep["cards"] if x["keyword"] == "*PART"][0] == "exact", (k[kw], k["*PART"]))

    # 같은 번호를 두 번 적은 곡선 · 좌표계 — 앞의 것을 썼다고 말한다(「쓰지 않는 곡선이다」 가 아니다)
    lc = lambda n, v, title="": "*DEFINE_CURVE%s\n" % ("_TITLE\n" + title if title else "") + c(n) + "\n%20g%20g\n%20g%20g\n" % (0, 0, 1, v)
    load = lc(9, 1.0) + lc(9, 3.0, "again") + lc(8, 1.0) + "*LOAD_NODE_POINT\n" + c(7, 1, 9, 5.0) + "\n"
    for t in ("abaqus", "ansys"):
        write(path("d.k"), base + load + end(more=static))
        rc, out, m, rep = run(binary, wd, t)
        rows = [(x["class"], say(x)) for x in rep["cards"] if x["keyword"].startswith("*DEFINE_CURVE")]
        check("Q-9 ★%s — 두 번 적은 곡선은 앞의 것을 쓰고 뒤의 것을 그렇게 말한다" % t, [r[0] for r in rows] == ["exact", "dropped", "dropped"] and "LCID 9 를 두 번 정의한다 — 앞 정의를 썼다" in rows[1][1] and "쓰지 않는" not in rows[1][1] and "쓰지 않는 곡선" in rows[2][1], rows)
    cs = lambda n, x: "*DEFINE_COORDINATE_VECTOR\n" + c(n, x, 1, 0, 0, 1, 0) + "\n"
    write(path("d.k"), base + "*SET_NODE_LIST\n" + c(3) + "\n" + c(1, 2) + "\n" + cs(2, 1) + cs(2, 0) + cs(4, 1) + "*BOUNDARY_SPC_SET\n" + c(3, 2, 1) + "\n" + end(more=static))
    rc, out, m, rep = run(binary, wd, "abaqus")
    rows = [(x["class"], say(x)) for x in rep["cards"] if x["keyword"].startswith("*DEFINE_COORDINATE")]
    check("Q-10 ★두 번 적은 좌표계도 그렇다", [r[0] for r in rows] == ["exact", "dropped", "dropped"] and "두 번 정의한다" in rows[1][1] and "두 번" not in rows[2][1], rows)


def section_r(binary, wd):
    print("[R 덱 자체의 탈 — 옛 차례 10 절점 사면체 · 부피가 음수인 요소. 네 대상이 같은 말을 하고 요소는 그대로 낸다(보고의 warnings)]")
    c = lambda *v, w=10: "".join("%*s" % (w, x) for x in v)
    path = lambda n: os.path.join(wd, n)
    T = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)]
    PRISM = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (0, 1, 1)]
    card = {"hex": ("*ELEMENT_SOLID", HEX, lambda n: n), "wedge": ("*ELEMENT_SOLID", PRISM, lambda n: [n[3], n[4], n[1], n[0], n[5], n[5], n[2], n[2]]),
            "pyramid": ("*ELEMENT_SOLID", HEX[:5], lambda n: n + [n[4]] * 3), "tet": ("*ELEMENT_SOLID", T, lambda n: n + [n[3]] * 4), "tshell": ("*ELEMENT_TSHELL", HEX, lambda n: n)}

    def make(rows, tail="", flat=False):
        """rows = [(EID, PID, 꼴, 뒤집나)] — 요소마다 제 절점. 뒤집은 것은 z 를 거울로(카드의 차례는 같다)"""
        nodes, cards, k = "*NODE\n", "", 0
        for eid, pid, kind, bad in rows:
            kw, pts, order = card[kind]
            ids = [k + i for i in range(1, len(pts) + 1)]
            nodes += "".join("%8d%16.9g%16.9g%16.9g\n" % (i, x + 3 * eid, y, (0 if flat else -z if bad else z)) for i, (x, y, z) in zip(ids, pts))
            k += len(pts)
            cards += kw + "\n" + ints([eid, pid] + order(ids)) + "\n"
        sec = lambda p: "TSHELL" if any(r[1] == p and r[2] == "tshell" for r in rows) else "SOLID"
        cards += "".join("*PART\np%d\n" % p + c(p, p, 1) + "\n*SECTION_%s\n" % sec(p) + c(p, 1 if sec(p) == "TSHELL" else 1) + "\n" + ("\n" if sec(p) == "TSHELL" else "") for p in sorted({r[1] for r in rows}))
        return nodes + cards + "*MAT_ELASTIC\n" + c(1, "7.85E-9", "210000.", 0.3) + "\n" + tail

    four = ("abaqus", "ansys", "gmsh", "openradioss")
    flat = lambda s: "".join(s.split())
    kinds = [("hex", 11), ("wedge", 12), ("pyramid", 13), ("tet", 14)]
    rows = [(e, 1, k, False) for k, e in kinds] + [(e + 10, 2, k, True) for k, e in reversed(kinds)] + [(31, 3, "tshell", True), (32, 3, "tshell", False), (41, 5, "hex", True)]
    write(path("d.k"), "*KEYWORD\n" + make(rows) + "*END\n")
    want = [("파트 2", "4 개", "첫 EID 21"), ("파트 3", "1 개", "첫 EID 31"), ("파트 5", "1 개", "첫 EID 41")]
    said = {}
    for t in four:
        rc, out, m, rep = run(binary, wd, t)
        w = said[t] = rep.get("warnings")
        check("R-1 ★%s — 부피가 음수인 요소를 파트마다 한 줄로 센다(바른 파트는 말하지 않는다)" % t, w is not None and len(w) == 3 and all(all(x in l for x in ws) and "부피가 음수" in l for l, ws in zip(w, want)), w)
        check("R-2 ★%s — 콘솔도 같은 말을 한다" % t, bool(w) and all(flat(l) in flat(out) for l in w), out[-900:])
        if m: check("R-3 %s — 요소는 덱의 차례 그대로다" % t, len(m.elems) == 11 and all((volume(m, e) < 0) == bad for e, _, _, bad in rows), {e: volume(m, e) for e, _, _, _ in rows})
        if t == "gmsh": check("R-4 메시는 그대로 옮겼으므로 분류와 종료 코드는 그대로다", rc == 0 and kws(rep)["*ELEMENT_SOLID"]["exact"] == 9, (rc, rep["summary"]))
    check("R-5 ★네 대상이 같은 말이다", said["abaqus"] and all(said[t] == said["abaqus"] for t in four), said)

    # 두께가 0 인 요소는 뒤집힌 것이 아니다 — 응집 층이면 말하지 않고, 아니면 부피가 0 이라고 말한다
    void = make([(1, 1, "hex", False), (2, 1, "hex", True), (3, 2, "tshell", False)], flat=True)
    coh = "*SECTION_SOLID\n" + c(1, 1)
    for t in four:
        write(path("d.k"), "*KEYWORD\n" + void + "*END\n")
        rc, out, m, rep = run(binary, wd, t)
        w = rep.get("warnings") or []
        check("R-6 ★%s — 응집 층이 아닌 요소의 부피가 0 이면 파트마다 한 줄로 말한다" % t, len(w) == 2 and all("부피가 0" in l and "음수" not in l for l in w) and "파트 1" in w[0] and "2 개(첫 EID 1)" in w[0] and "파트 2" in w[1] and "1 개(첫 EID 3)" in w[1] and all(flat(l) in flat(out) for l in w), w)
    for name, sec in (("응집 정식", void.replace(coh, "*SECTION_SOLID\n" + c(1, 20))), ("섹션이 없는 것", void.replace(coh, "*SECTION_SOLID\n" + c(9, 1)))):
        write(path("d.k"), "*KEYWORD\n" + sec + "*END\n")
        rc, out, m, rep = run(binary, wd, "gmsh")
        check("R-6 두께가 0 인 솔리드 — %s 은 세지 않는다" % name, sec != void and len(rep.get("warnings") or []) == 1 and "파트 2" in rep["warnings"][0], rep.get("warnings"))
    z = 0.123456789
    tilt = "*NODE\n" + "".join("%8d%16.9g%16.9g%16.9g\n" % (i + 1, 1000 + x + z * y, 700 + y - z * x, 300 + 0.3 * x + 0.7 * y) for i, (x, y, _) in enumerate(HEX))
    for n in (list(range(1, 9)), [4, 3, 2, 1, 8, 7, 6, 5]):
        write(path("d.k"), "*KEYWORD\n" + tilt + "*ELEMENT_SOLID\n" + ints([1, 1] + n) + "\n*PART\np\n" + c(1, 1, 1) + "\n*SECTION_SOLID\n" + c(1, 19) + "\n*END\n")
        rc, out, m, rep = run(binary, wd, "gmsh")
        check("R-7 기울어진 두께 0 층도 세지 않는다", rep.get("warnings") == [], rep.get("warnings"))

    # 10 절점 사면체의 옛 차례 — 인클루드 안에서도, 파일을 쓰지 않을 때도 같은 말
    for form, perm in (("매뉴얼", (0, 1, 2, 3, 4, 5)), ("옛 convert", (0, 1, 2, 5, 3, 4)), ("뒤섞은", (4, 2, 0, 5, 1, 3))):
        M = [mid(T[a], T[b]) for a, b in DMID["tet10"]]
        n = [1, 2, 3, 4] + [5 + k for k in perm]
        mesh = "*NODE\n" + "".join("%8d%16.9g%16.9g%16.9g\n" % ((i,) + p) for i, p in enumerate(T + M, 1)) + "*ELEMENT_SOLID\n" + ints([7, 1]) + "\n" + ints(n) + "\n"
        rest = "*PART\nt\n" + c(1, 1, 1) + "\n*SECTION_SOLID\n" + c(1, 16) + "\n"
        said = {}
        for name, text in (("d.k", "*KEYWORD\n" + mesh + rest + "*END\n"), ("inc.k", "*KEYWORD\n*INCLUDE\nsub.k\n" + rest + "*END\n")):
            write(path("sub.k"), "*KEYWORD\n" + mesh + "*END\n")
            write(path(name), text)
            for t in four:
                rc, out, m, rep = run(binary, wd, t, model=name)
                said[name, t] = rep.get("warnings")
                if perm[3] != 3: check("R-8 %s 차례 %s → %s — 콘솔에 한 번" % (form, name, t), out.count("첫 EID 7") == 1 and "매뉴얼 차례" in out, out[-600:])
        one = said["d.k", "abaqus"]
        check("R-9 ★%s 차례 — 네 대상 · 인클루드가 같은 말이다" % form, one is not None and all(v == one for v in said.values()) and
              (one == [] if perm[3] == 3 else len(one) == 1 and all(x in one[0] for x in ("10 절점 사면체 1 개", "첫 EID 7", "convert" if form == "옛 convert" else "N5 ~ N7"))), said)
    write(path("d.k"), "*KEYWORD\n" + make([(8, 1, "hex", True)]) + "*DAMPING_GLOBAL\n" + c(0, 1.0) + "\n*END\n")
    rc, out, m, rep = run(binary, wd, "abaqus", strict="true")
    check("R-10 파일을 쓰지 않을 때도 말한다(strict)", rc == 1 and len(rep.get("warnings") or []) == 1 and "부피가 음수" in out, (rc, rep.get("warnings")))


def section_s(binary, wd):
    print("[S 네 대상의 같은 뜻 — 두 번 적은 번호 · *PART 없는 요소 · 옮긴 수 · 둘인 해석 카드]")
    c = lambda *v, w=10: "".join("%*s" % (w, x) for x in v)
    path = lambda n: os.path.join(wd, n)
    say = lambda k: " ".join(k["why"])
    grid = "*NODE\n" + "".join("%8d%16.9g%16.9g%16.9g\n" % ((i,) + tuple(p)) for i, p in enumerate(HEX, 1))
    brick = lambda e, p: "*ELEMENT_SOLID\n" + ints([e, p] + list(range(1, 9))) + "\n"
    part = lambda p, s, m: "*PART\np%d\n" % p + c(p, s, m) + "\n"
    sec = lambda s, form: "*SECTION_SOLID\n" + c(s, form) + "\n"
    mat = lambda m, e: "*MAT_ELASTIC\n" + c(m, "7.85E-9", e, 0.3) + "\n"
    lc = lambda n, v: "*DEFINE_CURVE\n" + c(n) + "\n%20g%20g\n%20g%20g\n" % (0, 0, 1, v)
    cs = lambda n, x: "*DEFINE_COORDINATE_VECTOR\n" + c(n, x, 1, 0, 0, 1, 0) + "\n"
    end = lambda t: "*CONTROL_TERMINATION\n" + c(t) + "\n"
    static = "*CONTROL_IMPLICIT_GENERAL\n" + c(1, 0.1) + "\n"
    base = grid + brick(1, 1) + part(1, 1, 1) + sec(1, 1) + mat(1, 210000.0) + "*SET_NODE_LIST\n" + c(3) + "\n" + c(1, 2) + "\n*LOAD_NODE_POINT\n" + c(7, 1, 9, 5.0) + "\n*BOUNDARY_SPC_SET\n" + c(3, 2, 1) + "\n"
    used = lc(9, 1.0) + cs(2, 1)
    four = ("abaqus", "ansys", "gmsh", "openradioss")

    def cards(text, kw, targets=four):
        write(path("d.k"), "*KEYWORD\n" + text + "*END\n")
        got = {}
        for t in targets:
            rc, out, m, rep = run(binary, wd, t)
            got[t] = [(x["class"], x["items"], x["written"], say(x)) for x in rep["cards"] if x["keyword"] == kw]
        return got

    for name, kw, more in (("재질", "*MAT_ELASTIC", mat(1, 70000.0)), ("섹션", "*SECTION_SOLID", sec(1, 2)), ("파트", "*PART", part(1, 1, 1)), ("곡선", "*DEFINE_CURVE", lc(9, 3.0)), ("좌표계", "*DEFINE_COORDINATE_VECTOR", cs(2, 0))):
        got = cards(base + used + more + static + end(1.0), kw, ("abaqus", "ansys", "openradioss"))
        check("S-1 ★두 번 정의한 %s — 앞의 것을 옮기고, 뒤의 것은 못 옮김 · 옮긴 수 0 이며 앞 정의를 썼다고 한다" % name, all(len(r) == 2 and r[0][0] != "dropped" and "두 번" not in r[0][3] and r[1][0] == "dropped" and r[1][2] == 0 and
              "두 번 정의한다 — 앞 정의를 썼다" in r[1][3] for r in got.values()), got)
    got = cards(grid + "*NODE\n" + "%8d%16.9g%16.9g%16.9g\n" % (8, 0, 1, 1.5) + base[len(grid):] + used + static + end(1.0), "*NODE")
    check("S-2 ★두 번 적은 절점 — 뒤 정의가 이기고, 네 대상이 같은 분류 · 수 · 말이다", all(r == got["abaqus"] for r in got.values()) and [r[:3] for r in got["abaqus"]] == [("approx", 8, 7), ("approx", 1, 1)] and "뒤 정의를 썼다" in got["abaqus"][0][3], got)
    got = cards(base + brick(5, 7) + brick(6, 8) + used + static + end(1.0), "*ELEMENT_SOLID")
    for i, pid in ((1, 7), (2, 8)):
        want = "덱 결함 — *PART 카드가 덱에 없는 요소 1 개(PID %d)" % pid
        check("S-3 ★*PART 카드가 덱에 없는 요소(PID %d) — 못 옮김이고 같은 말이다. 메시만 담는 gmsh 는 말만 한다" % pid, all(r[i][0] == ("exact" if t == "gmsh" else "dropped") and want in r[i][3] and r[i][1:3] == (1, 1) and r[0][0] == "exact" for t, r in got.items()), got)
    got = cards(grid + brick(1, 7), "*ELEMENT_SOLID")
    check("S-3b 파트 · 섹션 · 재질 카드가 하나도 없는 덱(메시뿐)은 덱 결함이 아니다 — starter 가 멈추는 openradioss 만 못 옮김이다", all(len(r) == 1 and r[0][0] == ("dropped" if t == "openradioss" else "exact") and r[0][3].startswith("*PART 카드가 덱에 없는 요소 1 개(PID 7)") for t, r in got.items()), got)
    got = cards(base + used + static + end(2.0) + end(1.0), "*CONTROL_TERMINATION", ("abaqus", "ansys"))
    got.update(cards(base + used + end(2.0) + end(1.0), "*CONTROL_TERMINATION", ("openradioss",)))
    check("S-4 ★끝 시각이 둘인 덱 — 뒤의 것을 쓰고 앞의 것을 같은 말로 알린다", all(r[0][0] == "approx" and r[0][3] == got["abaqus"][0][3] and "뒤의 것을 썼다" in r[0][3] and r[1][0] == "exact" for r in got.values()), got)


def section_t(binary, wd):
    print("[T 암호문 — LS-DYNA 는 푼 글을 그 자리에서 읽는다. 풀 수 없으면 빼고 말한다]")
    c = lambda *v, w=10: "".join("%*s" % (w, x) for x in v)
    head, tail = "-----BEGIN PGP MESSAGE-----", "-----END PGP MESSAGE-----"
    body = "Version: 1\n\nhQEMA0abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ012345\n       9       1       1       2       3       4       5       6       7       8\n=abcd\n"
    pgp = head + "\n" + body + tail + "\n"
    blocks = [("*NODE", "*NODE\n" + "".join("%8d%16.6f%16.6f%16.6f\n" % ((i,) + tuple(p)) for i, p in enumerate(HEX, 1))), ("*ELEMENT_SOLID", "*ELEMENT_SOLID\n" + ints([1, 1] + list(range(1, 9))) + "\n"), ("*PART", "*PART\nbox\n" + c(1, 1, 1) + "\n"),
              ("*SECTION_SOLID", "*SECTION_SOLID\n" + c(1, 1) + "\n"), ("*MAT_ELASTIC", "*MAT_ELASTIC\n" + c(1, "7.85E-9", "210000.", 0.3) + "\n"), ("*SET_NODE_LIST", "*SET_NODE_LIST\n" + c(3) + "\n" + c(1, 2) + "\n"),
              ("*DEFINE_CURVE", "*DEFINE_CURVE\n" + c(9) + "\n%20g%20g\n%20g%20g\n" % (0, 0, 1, 1)), ("*LOAD_NODE_SET", "*LOAD_NODE_SET\n" + c(3, 1, 9, 5.0) + "\n"), ("*BOUNDARY_SPC_SET", "*BOUNDARY_SPC_SET\n" + c(3, 0, 0, 1) + "\n"),
              ("*CONTROL_TERMINATION", "*CONTROL_TERMINATION\n" + c(1.0) + "\n")]
    ext = {"abaqus": ".inp", "ansys": ".cdb", "gmsh": ".msh", "openradioss": ".k"}
    note = {"abaqus": "**", "ansys": "!", "openradioss": "$"}
    four = ("abaqus", "ansys", "gmsh", "openradioss")

    def out(t, text, files=()):
        """(종료 코드, 낸 파일의 줄 — 주석 뺌, 대장)"""
        for n, x in files:
            write(os.path.join(wd, n), x)
        write(os.path.join(wd, "d.k"), "*KEYWORD\n" + text + "*END\n")
        path = os.path.join(wd, t + ext[t])
        if os.path.exists(path):
            os.remove(path)
        rc, log, m, rep = run(binary, wd, t)
        text = re.sub(r"\$Comments\n.*?\$EndComments\n", "", open(path).read(), flags=re.S) if os.path.exists(path) else ""      # .msh 의 대장
        return rc, [l for l in text.split("\n") if t not in note or not l.startswith(note[t])], rep["cards"]

    whole = "".join(x for _, x in blocks)
    plain = {t: out(t, whole) for t in four}
    for i, (kw, _) in enumerate(blocks[:9]):
        line = 2 + "".join(x for _, x in blocks[:i + 1]).count("\n")
        text = "".join(x + (pgp if k == i else "") for k, (_, x) in enumerate(blocks))
        for t in four:
            rc, lines_, cards = out(t, text)
            seal, me = [x for x in cards if x["keyword"] == head], [x for x in cards if x["keyword"] == kw][0]
            check("T-1 ★%s — %s 뒤의 암호문: 암호문이 없는 덱과 같은 파일을 쓴다" % (t, kw), rc == 3 and lines_ == plain[t][1], [l for l in lines_ if l not in plain[t][1]][:5])
            check("T-2 ★%s — %s 뒤의 암호문: 자리를 말하고, 앞 카드의 줄이 그 안에서 이어질 수 있다고 한다" % (t, kw), len(seal) == 1 and (seal[0]["class"], seal[0]["file"], seal[0]["line"]) == ("dropped", "d.k", line) and
                  (me["class"] == "ignored" or (me["class"] in ("approx", "dropped") and "암호문이 있다(d.k:%d)" % line in " ".join(me["why"]))), (seal, me))
    for t in four:
        rc, lines_, cards = out(t, whole + head + "\n" + body)
        check("T-3 ★%s — 끝 표시가 없으면 다음 키워드 앞까지가 암호문이다" % t, rc == 3 and lines_ == plain[t][1] and [x["class"] for x in cards if x["keyword"] == head] == ["dropped"], (rc, cards[-3:]))
        cut_ = [b for b in blocks if b[0] != "*NODE"]
        rc, lines_, cards = out(t, "*INCLUDE\nn.k\n" + "".join(x for _, x in cut_), [("n.k", blocks[0][1] + pgp)])
        seal = [x for x in cards if x["keyword"] == head]
        check("T-4 ★%s — 인클루드 끝의 암호문: 그 파일의 줄을 대고, 주 덱은 그대로다" % t, rc == 3 and lines_ == plain[t][1] and [(x["file"], x["line"]) for x in seal] == [("n.k", 10)], (rc, seal))
        rc, lines_, cards = out(t, whole.replace(blocks[7][1], "*LOAD_NODE_SET\n" + pgp))
        me = [x for x in cards if x["keyword"] == "*LOAD_NODE_SET"][0]
        check("T-5 ★%s — 자료가 모두 암호문 안에 있는 카드는 옮기지 못했다고 한다" % t, me["class"] == ("ignored" if t == "gmsh" else "dropped") and (t == "gmsh" or "자료가 암호문 안에 있다" in " ".join(me["why"])), me)
        rc, lines_, cards = out(t, whole.replace(blocks[1][1], blocks[1][1] + pgp + ints([2, 1] + list(range(1, 9))) + "\n"))
        me = [x for x in cards if x["keyword"] == "*ELEMENT_SOLID"][0]
        check("T-6 ★%s — 암호문 뒤에 키워드 없이 이어지는 줄은 앞 카드의 것으로 읽고 그렇게 말한다" % t, "암호문 뒤의 1 줄은 이 카드의 것으로 읽었다" in " ".join(me["why"]), me)


def main():
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="export_solver_")
    try:
        for name, fn in (("a", section_a), ("b", section_b), ("c", section_c), ("d", section_d), ("e", section_e), ("f", section_f), ("g", section_g), ("h", section_h), ("i", section_i), ("j", section_j), ("k", section_k), ("l", section_l), ("m", section_m), ("n", section_n), ("o", section_o), ("p", section_p), ("q", section_q), ("r", section_r), ("s", section_s), ("t", section_t)):
            wd = os.path.join(root, name)
            os.makedirs(wd)
            fn(binary, wd)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("\n%d OK, %d FAIL" % (len(OKS), len(FAILS)))
    for f in FAILS:
        print("FAIL", f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
