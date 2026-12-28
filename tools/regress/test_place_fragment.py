#!/usr/bin/env python3
# place_fragment 가 조각을 파트 자리에 넣는 일을 손으로 지은 작은 덱과 손 계산으로 견주는 회귀 시험
"""조각을 파트 자리에 넣기 (2026-12-25).

왜 이 시험이 있나.

  부품 앱(방열 시트 · 무선충전 · 패키지 · 회로 기판)은 제 원점과 제 번호로 된 조각 덱을 준다. 그것을 전화기 덱의 자리표시 파트 자리에 넣으려면
  번호를 겹치지 않게 밀고, 단위를 맞추고, 자리를 옮기고, 옛 파트를 가리키던 세트 · 접촉 · 초기 속도를 새 파트로 옮겨야 한다. 손으로 하면 하나쯤
  빠지고, 빠진 자리는 솔버가 말하지 않는다.

무엇을 보나.
  A. 넣기 — 자리 · 번호 · 세트 · 접촉 · 초기 속도 · 비운 요소와 절점 · 보고서 · 질량
  B. 번호 — 겹치지 않으면 그대로 · 종류째 민다 · I8 칸을 넘으면 거절 · I10=Y · LONG=Y 덱
  C. 자리 — align bottom · center · top(셸 두께 포함) · 더하기만
  D. 못 옮긴 자리 — 세그먼트 세트 · 절점 세트 · 이웃과 나눠 쓰는 절점 · 두 면이 모두 비운 파트. strict 는 아무것도 안 쓰고 warn 은 치우고 쓴다
  E. 조각의 닫힌 목록 — 모르는 카드 · 인클루드 · 변수 · 해석 설정 · 조각 밖을 가리키는 번호
  F. 단위 — 어긋나 보이면 멈춘다 · 두 칸을 적으면 바꾼다 · 같은 값이면 지나간다 · 모르는 칸은 거절
  G. 회전 — 재질 방향 · 초기 응력 텐서 · 기준 형상 · 방향을 모르는 재질은 이름을 대고 거절
  H. 회로 기판 두 파일 — 메시 + 휨 기준 형상. 90도 · 단위 · 번호를 함께. REF 1.0 은 그대로
  I. 인클루드 · 설정 파일 — 비울 파트가 인클루드 안 · flatten_includes · at 과 align · 모르는 키 · 목록 꼴 · BOM · 탭
  J. 조용히 틀리던 자리 — 쌓인 둘째 줄 · *_GENERAL 의 PART 줄 · 번호 범위 세트 · 매개변수 · 못 읽은 인클루드 · 조각의 방향 · 곡선 · 열 재질 번호
  K. 조각의 새 판으로 간다 — 옛 조각을 카드째 비우고, 이름이 같은 것은 번호를 물려받고, 자리 · 각도 · 단위는 지난번 값을 쓴다
  L. 두께 셸의 초기 응력 · 응력의 단위
  M. 새 판으로 갈 때 끊기던 자리 — 조각 밖의 카드가 쓰는 번호 · 따로 적은 줄 · 이름이 겹치는 파트 · 돌려진 조각 · 표시 줄 사이의 카드
  N. 번호를 물려받는 규칙 — 안내한 번호가 맞나 · 세트의 종류마다 · 종류가 달라진 섹션과 재질 · 새 파트가 빠진 강체 카드 · 매개변수로 적은 번호 · 접촉 번호
  O. 정의 없이 적힌 번호 · 매개변수 · 인클루드의 폭
  P. 재질의 파손 기준(*MAT_ADD_EROSION) — 번호 · 단위 · 곡선 · 쓰지 않는 기준 · 새 판에서 한 재질에 두 장이 되지 않게
  Q. 한 줄에 한 층인 두께 셸(*PART_COMPOSITE_TSHELL_LONG)과 요소마다의 각도(*ELEMENT_TSHELL_BETA)
  R. 파트 번호 칸이 없는 하중 · 경계 카드 — 곡선 · 세트 번호가 비운 파트와 같은 수여도 그 파트를 가리킨다고 하지 않는다. 강제 운동의 기준 강체(LRB)는 말한다
  S. 이어 준 묶는 접촉의 두 면이 묶임 거리(Vol_I 11-124)보다 벌어졌으면 말한다 — 접촉 카드는 그대로다
  T. 그 거리를 재는 몫 — 세트의 다른 파트가 묶여 있어도 새 파트를 따로 잰다. 재지 못하는 면은 재지 못했다고 한다
  U. 면 둘로 적지 않는 접촉(*CONTACT_ENTITY · _GEBOD · _SPG · _INTERIOR …) — 파트를 적은 칸은 말하고, 세트 · 접촉 번호 칸은 건드리지 않는다

usage: test_place_fragment.py <KooRemapper 바이너리>
"""
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

BIN = ""
FAILS = []


def check(name, ok, detail=""):
    print("  %-100s %s" % (name, "OK" if ok else "FAIL"))
    if not ok:
        FAILS.append("%s   %s" % (name, str(detail)[-900:]))


def near(a, b, tol=1e-6):
    return a is not None and abs(a - b) <= tol * max(1.0, abs(b)) if abs(b) > 1e-3 else a is not None and abs(a - b) <= max(tol * abs(b), 1e-15)


def c10(*v):
    return "".join("%10s" % x for x in v)


def i8(*v):
    return "".join("%8s" % x for x in v)


def nline(n, p):
    return "%8d%16.6f%16.6f%16.6f" % ((n,) + tuple(p))


def box(n0, e0, pid, lo, hi, nx=1):
    """nx × 1 × 1 육면체. (절점 줄, 요소 줄)"""
    N, E = [], []
    for i in range(nx + 1):
        x = lo[0] + (hi[0] - lo[0]) * i / nx
        for y, z in ((lo[1], lo[2]), (hi[1], lo[2]), (hi[1], hi[2]), (lo[1], hi[2])):
            N.append(nline(n0 + len(N), (x, y, z)))
    for i in range(nx):
        a = n0 + 4 * i
        E.append(i8(e0 + i, pid, a, a + 4, a + 5, a + 1, a + 3, a + 7, a + 6, a + 2))
    return N, E


DAMP = "*DAMPING_PART_STIFFNESS"


def deck(extra=(), head="*KEYWORD", share=False, contact=True, tail="*END"):
    """바닥판(파트 1) 위에 자리표시 솔리드(파트 40). share 면 이웃 파트 7 이 그 절점 넷을 나눠 쓴다. t-mm-s"""
    n1, e1 = box(1, 1, 1, (0, 0, 0), (20, 10, 1), 2)
    n2, e2 = box(101, 101, 40, (4, 2, 1), (8, 6, 3))
    L = [head, "*TITLE", "base", "*NODE"] + n1 + n2
    if share:
        L += [nline(120, (12, 2, 1)), nline(121, (12, 6, 1)), nline(122, (12, 6, 3)), nline(123, (12, 2, 3))]
    L += ["*ELEMENT_SOLID"] + e1 + e2
    if share:
        L += [i8(120, 7, 105, 120, 121, 106, 108, 123, 122, 107)]
    L += ["*PART", "plate", c10(1, 1, 1), "*PART", "holder", c10(40, 1, 2, 0, 0, 0, 0, 0)]
    if share:
        L += ["*PART", "rib", c10(7, 1, 1)]
    L += ["*SECTION_SOLID", c10(1, 1),
          "*MAT_ELASTIC", c10(1, "2.7e-9", "70000.", "0.33"), "*MAT_ELASTIC", c10(2, "7.8e-9", "200000.", "0.3"),
          "*SET_PART_LIST", c10(50, 0.0, 0.0, 0.0, 0.0), c10(1, 40),
          "*INITIAL_VELOCITY_GENERATION", c10(40, 2, 0.0, 0.0, 0.0, -1000.0), c10(0, 0, 0)]
    if contact:
        L += ["*CONTACT_TIED_SURFACE_TO_SURFACE_ID", "%10d%s" % (11, "holder on plate"), c10(40, 1, 3, 3), c10(0.1), c10(1.0, 1.0)]
    return L + list(extra) + ([tail] if tail else [])


def solid_frag(pids=(1,), rho="8.9e-9", mat=None, extra=(), size=(4, 4, 2), title="chip", head="*KEYWORD", n0=1):
    """원점이 바닥 가운데인 솔리드 조각 — 파트마다 위로 한 켜씩."""
    L = [head, "$ from an app", "*NODE"]
    E = []
    for k, p in enumerate(pids):
        a, e = box(n0 + 8 * k, 1 + k, p, (-size[0] / 2, -size[1] / 2, k * size[2]), (size[0] / 2, size[1] / 2, (k + 1) * size[2]))
        L += a
        E += e
    L += ["*ELEMENT_SOLID"] + E
    for p in pids:
        L += ["*PART", "%s %d" % (title, p), c10(p, 1, 1)]
    L += ["*SECTION_SOLID_TITLE", "sol", c10(1, 1)]
    L += mat or ["*MAT_ELASTIC_TITLE", "copper", c10(1, rho, "120000.", "0.34")]
    return L + list(extra) + ["*END"]


# ── 산출 읽기 ────────────────────────────────────────────────────────────────
def blocks(lines):
    out = []
    for l in lines:
        if l.startswith("*"):
            out.append([l.strip().upper(), []])
        elif out and not l.startswith("$"):
            out[-1][1].append(l)
    return out


def cells(line, w=10):
    if "," in line:
        return [x.strip() for x in line.split(",")]
    return [line[i:i + w].strip() for i in range(0, len(line), w)]


class Out:
    def __init__(self, path, iw=8, cw=10):
        self.raw = open(path, encoding="utf-8").read()
        self.b = blocks(self.raw.splitlines())
        self.nodes, self.elems = {}, {}
        rw = 20 if iw == 20 else 16
        for kw, d in self.b:
            wide = kw.endswith("+")
            i, r = (20, 20) if wide else (iw, rw)
            if kw.rstrip("+") == "*NODE":
                for l in d:
                    self.nodes[int(l[:i])] = tuple(float(l[i + r * k:i + r * (k + 1)]) for k in range(3))
            if kw.startswith("*ELEMENT_") and "_MASS" not in kw:
                for l in d[::2] if "_BETA" in kw else d:   # 둘째 줄은 각도다
                    v = [int(x) for x in cells(l, i) if x]
                    self.elems[(kw.rstrip("+"), v[0])] = v[1:]
        self.cw = cw

    def of(self, name):
        return [d for kw, d in self.b if kw.rstrip("+") == name]

    def pid_nodes(self, pid):
        s = set()
        for v in self.elems.values():
            if v[0] == pid:
                s |= set(v[1:]) - {0}
        return s

    def bbox(self, pid):
        P = [self.nodes[n] for n in self.pid_nodes(pid)]
        return [min(p[k] for p in P) for k in range(3)] + [max(p[k] for p in P) for k in range(3)]


def go(files, cfg, name="out", raw=None, env=None):
    """임시 폴더에서 한 번 돌린다 → (rc, 화면, 폴더)"""
    d = tempfile.mkdtemp(dir=ROOT)
    for k, v in files.items():
        with open(os.path.join(d, k), "wb") as fh:
            fh.write(v if isinstance(v, bytes) else ("\n".join(v) + "\n").encode("utf-8"))
    body = raw if raw is not None else "\n".join("%s: %s" % kv for kv in cfg.items()) + "\n"
    with open(os.path.join(d, "c.yaml"), "wb") as fh:
        fh.write(body if isinstance(body, bytes) else body.encode("utf-8"))
    p = subprocess.run([BIN, "place_fragment", "c.yaml"], cwd=d, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
    return p.returncode, p.stdout.decode("utf-8", "replace"), d


BASE = {"model": "phone.k", "output": "out", "fragment": "part.k", "target_pid": 40, "at": "[6, 4, 1]"}


def wrote(d):
    return sorted(f for f in os.listdir(d) if f.startswith("out"))


def run(files, iw=8, cw=10, drop=(), **cfg):
    c = dict(BASE)
    c.update(cfg)
    for k in drop:
        c.pop(k, None)
    rc, log, d = go(files, c)
    ok = rc == 0 and os.path.exists(os.path.join(d, "out.k"))
    rep = json.load(open(os.path.join(d, "out_place_fragment.json"), encoding="utf-8")) if ok else None
    return rc, log, (Out(os.path.join(d, "out.k"), iw, cw) if ok else None), rep, d


def refused(name, files, words, drop=(), **cfg):
    rc, log, o, rep, d = run(files, drop=drop, **cfg)
    miss = [w for w in ([words] if isinstance(words, str) else words) if w not in log]
    check(name, rc == 1 and not wrote(d) and not miss, "rc=%d 쓴 것=%s 빠진 말=%s\n%s" % (rc, wrote(d), miss, log))


def part_a():
    print("A. 넣기")
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": solid_frag()})
    check("rc 0 · 덱과 보고서를 쓴다", rc == 0 and wrote(d) == ["out.k", "out_place_fragment.json"], log)
    if not o:
        return
    new = rep["new_parts"][0]["pid"]
    check("조각의 파트 1 은 덱의 가장 큰 파트 번호 위(41)로 간다", new == 41 and rep["new_parts"][0]["title"] == "chip 1", rep["new_parts"])
    check("자리 — 원점이 (6, 4, 1) 로 갔다", o.bbox(new) == [4, 2, 1, 8, 6, 3], o.bbox(new))
    check("비운 파트의 요소 · 절점 · 파트 카드가 없다",
          not [v for v in o.elems.values() if v[0] == 40] and not [n for n in range(101, 109) if n in o.nodes and n not in o.pid_nodes(new)] and "holder\n" not in o.raw)
    check("바닥판은 그대로", len(o.pid_nodes(1)) == 12 and o.bbox(1) == [0, 0, 0, 20, 10, 1])
    check("파트 세트 50 의 구성원 40 → 41", cells(o.of("*SET_PART_LIST")[0][0])[0] == "50" and cells(o.of("*SET_PART_LIST")[0][1])[:2] == ["1", "41"], o.of("*SET_PART_LIST"))
    con = o.of("*CONTACT_TIED_SURFACE_TO_SURFACE_ID")[0]
    check("접촉의 파트 면 40 → 41(면 종류 3 그대로)", cells(con[1])[:4] == ["41", "1", "3", "3"], con)
    vel = o.of("*INITIAL_VELOCITY_GENERATION")[0]
    check("초기 속도의 파트 40 → 41", cells(vel[0])[:2] == ["41", "2"], vel)
    check("보고서 — 비운 것 요소 1 · 절점 8 · 파트 1", rep["removed"]["elements"] == 1 and rep["removed"]["nodes"] == 8 and rep["removed"]["parts"] == 1, rep["removed"])
    check("보고서 — 질량(32 mm³ × 8.9e-9)", near(rep["placed"]["mass"], 32 * 8.9e-9) and near(rep["removed"]["mass"], 32 * 7.8e-9), rep["placed"])
    check("보고서 — 상자 · 가운데 이동 0", rep["box"]["placed"] == {"min": [4, 2, 1], "max": [8, 6, 3]} and rep["box"]["center_shift"] == [0, 0, 0], rep["box"])
    check("옮긴 자리 셋이 모두 moved", sorted(r["grade"] for r in rep["references"]) == ["moved"] * 3, rep["references"])
    check("산출 덱에 인클루드가 없다", "*INCLUDE" not in o.raw)

    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": solid_frag((1, 2))})
    check("새 파트 둘 — rc 0", rc == 0, log)
    if o:
        con = cells(o.of("*CONTACT_TIED_SURFACE_TO_SURFACE_ID")[0][1])
        sets = [d2 for d2 in o.of("*SET_PART_LIST") + o.of("*SET_PART_LIST_TITLE") if any(con[0] == x for x in cells(d2[0]) + cells(d2[1]))]
        check("새 파트 둘 — 접촉은 새 파트 세트로(면 종류 2)", con[1:4] == ["1", "2", "3"] and con[0] != "50" and len(sets) == 1 and "41" in cells(sets[0][-1]) and "42" in cells(sets[0][-1]), (con, o.of("*SET_PART_LIST_TITLE")))
        vel = cells(o.of("*INITIAL_VELOCITY_GENERATION")[0][0])
        check("새 파트 둘 — 초기 속도도 그 파트 세트로(STYP 1)", vel[:2] == [con[0], "1"], vel)
        check("새 파트 둘 — 세트 50 은 1 · 41 · 42", cells(o.of("*SET_PART_LIST")[0][1])[:3] == ["1", "41", "42"], o.of("*SET_PART_LIST")[0])

    far = solid_frag()
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": far}, at="[60, 4, 1]")
    check("상자가 만나지 않으면 알린다", rc == 0 and rep["warnings"] and "만나지 않는다" in log, log)

    comp = solid_frag()[:-1] + ["*NODE", nline(50, (-2, -2, 2)), nline(51, (2, -2, 2)), nline(52, (2, 2, 2)), nline(53, (-2, 2, 2)), "*ELEMENT_SHELL", i8(9, 5, 50, 51, 52, 53),
                                "*PART_COMPOSITE", "sheet", c10(5, 16), c10(1, 0.05, 0.0, 0, 1, 0.05, 0.0), "*END"]
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": comp})
    check("층 파트 + *CONTROL_SHELL 없음 → 카드를 더하라고 알린다", rc == 0 and "덱에 *CONTROL_SHELL 이 없다(LAMSHT 기본값 0)" in log and "*CONTROL_SHELL 을 더한다. *CONTROL_SHELL 둘째 카드 셋째 칸(LAMSHT)의 값은 3 이다" in log and near(rep["new_parts"][1]["mass"], 16 * 0.1 * 8.9e-9), log)
    rc, log, o, rep, d = run({"phone.k": deck(["*CONTROL_SHELL", c10(20.0), c10(0, 0, 3)]), "part.k": comp})
    check("층 파트 + LAMSHT 3 → 조용하다", rc == 0 and "LAMSHT" not in log, log)
    rc, log, o, rep, d = run({"phone.k": deck(["*CONTROL_SHELL", c10(20.0), c10(0, 0, 0)]), "part.k": comp})
    check("층 파트 + 있는 카드의 LAMSHT 0 → 카드를 더하라고 하지 않는다", rc == 0 and "덱의 *CONTROL_SHELL LAMSHT 가 0 이다" in log and "을 더한다" not in log and "값은 3 이다" in log, log)


def part_b():
    print("B. 번호")
    f = solid_frag((41000,), n0=5001)
    f = [l.replace(i8(1, 41000), i8(7001, 41000)) for l in f]
    f = [c10(41000, 901, 902) if l == c10(41000, 1, 1) else l.replace(c10(1, 1), c10(901, 1)) if l == c10(1, 1) else l.replace(c10(1, "8.9e-9"), c10(902, "8.9e-9")) for l in f]
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": f})
    check("겹치지 않으면 앱이 정한 번호 그대로", rc == 0 and rep["new_parts"][0]["pid"] == 41000 and all(v["shift"] == 0 for v in rep["ids"].values()) and 5001 in o.nodes, rep and rep["ids"])

    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": solid_frag()})
    ids = rep["ids"]
    check("겹친 종류는 통째로 덱의 가장 큰 번호 위로", ids["node"] == {"count": 8, "shift": 108, "fragment": [1, 8], "deck": [109, 116]} and ids["element"]["shift"] == 101 and ids["part"]["shift"] == 40
          and ids["section"]["shift"] == 1 and ids["material"]["shift"] == 2, ids)
    p = cells(o.of("*PART")[-1][1])
    check("파트가 밀린 섹션 · 재질을 가리킨다", p[:3] == ["41", "2", "3"] and cells(o.of("*MAT_ELASTIC_TITLE")[0][1])[0] == "3" and cells(o.of("*SECTION_SOLID_TITLE")[0][1])[0] == "2", p)

    f = solid_frag()
    f = f[:-1] + ["*SET_NODE_LIST_TITLE", "bottom", c10(50), c10(1, 2, 5, 6), "*SET_SEGMENT", c10(3), c10(1, 2, 6, 5), "*CONTACT_TIED_NODES_TO_SURFACE_ID", "%10d%s" % (11, "in"),
                  c10(50, 1, 4, 3), "", "", "*END"]
    refused("조각의 접촉이 절점 세트(면 종류 4)면 거절", {"phone.k": deck(), "part.k": f}, "면 종류")
    f = solid_frag((1, 2))[:-1] + ["*SET_PART_LIST", c10(50), c10(1, 2), "*SET_SEGMENT_TITLE", "face", c10(51), c10(1, 2, 6, 5),
                                   "*CONTACT_TIED_SURFACE_TO_SURFACE_ID", "%10d%s" % (11, "in"), c10(51, 2, 0, 3), "", c10("", "", 0.01, 0.01), "*END"]
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": f})
    if rc == 0:
        con = [x for x in o.of("*CONTACT_TIED_SURFACE_TO_SURFACE_ID") if x[0].endswith("in")][0]
        seg = o.of("*SET_SEGMENT_TITLE")[0]
        check("세트 · 접촉 번호와 그 안의 번호가 함께 밀린다", cells(con[1])[:4] == ["52", "42", "0", "3"] and int(con[0][:10]) == 12 and cells(seg[1])[0] == "52" and cells(seg[2])[:4] == ["109", "110", "114", "113"], (con, seg))
    else:
        check("세트 · 접촉 번호와 그 안의 번호가 함께 밀린다", False, log)

    big = [l.replace(i8(101, 40), i8(99999999, 40)) for l in deck()]
    refused("I8 칸을 넘기면 거절", {"phone.k": big, "part.k": solid_frag()}, "들어가지 않는다")

    lng = ["*KEYWORD LONG=Y", "*NODE"]
    n1, _ = box(1, 1, 1, (0, 0, 0), (20, 10, 1), 1)
    n2, _ = box(101, 101, 40, (4, 2, 1), (8, 6, 3))
    w20 = lambda *v: "".join("%20s" % x for x in v)
    for l in n1 + n2:
        lng.append("%20d%20.6f%20.6f%20.6f" % ((int(l[:8]),) + tuple(float(l[8 + 16 * k:24 + 16 * k]) for k in range(3))))
    lng += ["*ELEMENT_SOLID"]
    for e, p, a in ((1, 1, 1), (101, 40, 101)):
        lng += [w20(e, p, a, a + 4, a + 5, a + 1, a + 3, a + 7, a + 6, a + 2)]
    lng += ["*PART", "plate", w20(1, 1, 1), "*PART", "holder", w20(40, 1, 1), "*SECTION_SOLID", w20(1, 1), "*MAT_ELASTIC", w20(1, "7.8e-9", "2.0e5", "0.3"),
            "*SET_PART_LIST", w20(50), w20(1, 40), "*CONTACT_TIED_SURFACE_TO_SURFACE", w20(40, 1, 3, 3), w20(0.1), w20(1.0), "*END"]
    rc, log, o, rep, d = run({"phone.k": lng, "part.k": solid_frag((1, 2))}, iw=20, cw=20)
    check("LONG=Y 덱에 I8 조각 — rc 0", rc == 0, log)
    if o:
        con = cells(o.of("*CONTACT_TIED_SURFACE_TO_SURFACE")[0][0], 20)
        st = [x for x in o.of("*SET_PART_LIST_TITLE") + o.of("*SET_PART_LIST") if con[0] in cells(x[0], 20) + cells(x[1], 20)]
        check("LONG=Y — 넣은 카드 · 새 세트 · 접촉이 모두 20 칸", o.bbox(41) == [4, 2, 1, 8, 6, 3] and len(st) == 1 and cells(st[0][-1], 20)[:2] == ["41", "42"]
              and cells(o.of("*MAT_ELASTIC_TITLE")[0][1], 20)[1] in ("8.9e-9", "8.9e-09"), (con, st, o.of("*MAT_ELASTIC_TITLE")))
    i10 = []
    kw = ""
    for l in deck():
        if l.startswith("*"):
            kw = l
        elif kw == "*NODE":
            l = "%10d%s" % (int(l[:8]), l[8:])
        elif kw == "*ELEMENT_SOLID":
            l = c10(*[x for x in cells(l, 8)])
        i10.append(l)
    i10[0] = "*KEYWORD I10=Y"
    i10 = [l.replace(c10(101, 40), c10(100000000, 40)) for l in i10]
    rc, log, o, rep, d = run({"phone.k": i10, "part.k": solid_frag()}, iw=10)
    check("I10=Y 덱 — 여덟 자리를 넘는 요소 번호도 받는다", rc == 0 and ("*ELEMENT_SOLID", 100000001) in o.elems and o.bbox(41) == [4, 2, 1, 8, 6, 3], log)


def part_c():
    print("C. 자리")
    small = solid_frag(size=(2, 2, 1))
    for how, lo in (("bottom", 1), ("center", 1.5), ("top", 2)):
        # 자리표시는 4 × 4 × 2 — 가장 얇은 축은 z 다
        rc, log, o, rep, d = run({"phone.k": deck(), "part.k": small}, drop=("at",), align=how)
        check("align %s — 평면은 가운데, z 는 %g 부터" % (how, lo), rc == 0 and o.bbox(41) == [5, 3, lo, 7, 5, lo + 1] and rep["placement"]["thin_axis"] == "z", o and o.bbox(41))
    shell = ["*KEYWORD", "*NODE", nline(1, (0, 0, 0)), nline(2, (2, 0, 0)), nline(3, (2, 2, 0)), nline(4, (0, 2, 0)), "*ELEMENT_SHELL", i8(1, 1, 1, 2, 3, 4),
             "*PART", "film", c10(1, 1, 1), "*SECTION_SHELL", c10(1, 16, 0.833, 3), c10(0.2, 0.2, 0.2, 0.2), "*MAT_ELASTIC", c10(1, "1.4e-9", 5000.0, 0.3), "*END"]
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": shell}, drop=("at",), align="bottom")
    check("align bottom — 셸은 두께의 절반만큼 띄운다", rc == 0 and near(o.bbox(41)[2], 1.1) and near(rep["placed"]["mass"], 4 * 0.2 * 1.4e-9), (o and o.bbox(41), log))
    off = [l if l != c10(0.2, 0.2, 0.2, 0.2) else c10(0.2, 0.2, 0.2, 0.2, 1.0) for l in shell]
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": off}, drop=("at",), align="bottom")
    check("align bottom — NLOC 1(기준면이 윗면)이면 두께만큼 띄운다", rc == 0 and near(o.bbox(41)[2], 1.2), (o and o.bbox(41), log))
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": solid_frag()}, drop=("target_pid",), at="[100, 0, 0]")
    check("target 없이 더하기만 — 덱의 파트는 그대로다", rc == 0 and rep["target_pids"] == [] and 40 in [v[0] for v in o.elems.values()] and o.bbox(41) == [98, -2, 0, 102, 2, 2] and rep["box"]["target"] is None, log)
    refused("더하기만인데 align 이면 거절", {"phone.k": deck(), "part.k": solid_frag()}, "target_pid", drop=("target_pid", "at"), align="top")


def part_d():
    print("D. 못 옮긴 자리")
    seg = ["*SET_SEGMENT", c10(60), c10(101, 105, 106, 102)]
    refused("비운 파트의 면을 담은 세그먼트 세트 — strict 는 안 쓴다", {"phone.k": deck(seg), "part.k": solid_frag()}, ["*SET_SEGMENT", "KOOREMAPPER-PIDREF", "pid_refs: warn"])
    rc, log, o, rep, d = run({"phone.k": deck(seg), "part.k": solid_frag()}, pid_refs="warn")
    left = [r for r in rep["references"] if r["grade"] == "left"] if rep else []
    check("같은 것을 warn 으로 — 쓰고, 그 자리는 비우고, 보고서에 left 로 남긴다", rc == 0 and len(left) == 1 and not any("101" in cells(l) and "105" in cells(l) for d2 in o.of("*SET_SEGMENT") for l in d2), (log, o and o.of("*SET_SEGMENT")))
    refused("절점 세트", {"phone.k": deck(["*SET_NODE_LIST", c10(61), c10(1, 101, 102)]), "part.k": solid_frag()}, "*SET_NODE_LIST")
    refused("솔리드 요소 세트", {"phone.k": deck(["*SET_SOLID", c10(62), c10(1, 101)]), "part.k": solid_frag()}, "*SET_SOLID")
    refused("이웃과 나눠 쓰는 절점 — 이웃 번호와 개수, 접촉 권유", {"phone.k": deck(share=True), "part.k": solid_frag()}, ["PID 7(rib)", "4 개", "tied"])
    rc, log, o, rep, d = run({"phone.k": deck(share=True), "part.k": solid_frag()}, pid_refs="warn")
    check("이웃과 나눠 쓰는 절점 — warn 이면 그 절점은 남긴다", rc == 0 and all(n in o.nodes for n in (105, 106, 107, 108)) and len(o.pid_nodes(7)) == 8 and rep["removed"]["nodes"] == 4, log)
    self_c = ["*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE", c10(40, 40, 3, 3), c10(0.1), c10(1.0)]
    rc, log, o, rep, d = run({"phone.k": deck(self_c), "part.k": solid_frag()})
    check("두 면이 같은 비운 파트인 접촉은 두 면을 함께 옮긴다", rc == 0 and cells(o.of(self_c[0])[-1][0])[:4] == ["41", "41", "3", "3"], log)
    two = deck(["*PART", "die2", c10(43, 1, 1), "*ELEMENT_SOLID", "".join("%8d" % v for v in [943, 43] + list(range(1, 9)))] + [self_c[0], c10(40, 43, 3, 3)] + self_c[2:])
    refused("두 면이 서로 다른 비운 파트인 접촉", {"phone.k": two, "part.k": solid_frag()}, "두 면이 모두", drop=("target_pid", "at"), target_pids="[40, 43]", align="bottom")
    gen = ["*SET_PART_LIST_GENERATE", c10(70), c10(30, 45), "*SET_PART_COLUMN", c10(71), c10(40, 0.5), "*SET_PART_GENERAL", c10(72), c10("PART", 40, 1), DAMP, c10(40, 0.1)]
    rc, log, o, rep, d = run({"phone.k": deck(gen), "part.k": solid_frag((60, 61))})
    if rc == 0:
        check("세트 네 꼴 · 감쇠 — 범위에는 더하고, 열 · 옵션 · 감쇠는 파트마다 한 줄",
              o.of("*SET_PART_LIST_GENERATE")[0][1:] == [c10(30, 45), c10(60, 60, 61, 61)] and [cells(l)[:2] for l in o.of("*SET_PART_COLUMN")[0][1:]] == [["60", "0.5"], ["61", "0.5"]]
              and cells(o.of("*SET_PART_GENERAL")[0][1])[:4] == ["PART", "60", "61", "1"] and [cells(l)[0] for l in o.of(DAMP)[0]] == ["60", "61"],
              [o.of(k) for k in ("*SET_PART_LIST_GENERATE", "*SET_PART_COLUMN", "*SET_PART_GENERAL", DAMP)])
    else:
        check("세트 네 꼴 · 감쇠 — 범위에는 더하고, 열 · 옵션 · 감쇠는 파트마다 한 줄", False, log)
    refused("없는 파트 — 있는 파트를 늘어놓는다", {"phone.k": deck(), "part.k": solid_frag()}, ["99", "40(holder)"], target_pid=99)


def part_e():
    print("E. 조각의 닫힌 목록")
    for name, card, word in (
            ("해석 설정", ["*CONTROL_TERMINATION", c10(0.001)], "부품만"),
            ("하중", ["*LOAD_BODY_Z", c10(1, 1.0)], "*LOAD_BODY_Z"),
            ("인클루드", ["*INCLUDE", "mesh.k"], "인클루드를 풀어서"),
            ("변수", ["*PARAMETER", "R t       0.1"], "값으로 풀어서"),
            ("모르는 카드", ["*CONSTRAINED_NODAL_RIGID_BODY", c10(9, 0, 1)], "*CONSTRAINED_NODAL_RIGID_BODY"),
            ("재질에 붙는 카드", ["*MAT_ADD_DAMAGE_DIEM", c10(1)], "*MAT_ADD_DAMAGE_DIEM"),
            ("등기하 층 파트", ["*PART_COMPOSITE_IGA_SHELL", "x", c10(9, 0, 1)], "*PART_COMPOSITE_IGA_SHELL")):
        refused("거절 — " + name, {"phone.k": deck(), "part.k": solid_frag(extra=card)}, word)
    refused("거절 — 조각에 없는 파트를 가리키는 세트", {"phone.k": deck(), "part.k": solid_frag(extra=["*SET_PART_LIST", c10(9), c10(1, 40)])}, "조각 안에 없다")
    refused("거절 — SURFA 가 빈 접촉", {"phone.k": deck(), "part.k": solid_frag(extra=["*CONTACT_AUTOMATIC_SINGLE_SURFACE", c10(0, 0, 0, 0), "", ""])}, "SURFA")
    refused("거절 — 여러 카드를 한 번에 말한다", {"phone.k": deck(), "part.k": solid_frag(extra=["*CONTROL_TERMINATION", c10(0.1), "*DATABASE_GLSTAT", c10(0.1)])}, ["*CONTROL_TERMINATION", "*DATABASE_GLSTAT"])


def part_f():
    print("F. 단위")
    kg = lambda extra=(): solid_frag(rho="8.9e-6", mat=["*MAT_ELASTIC", c10(1, "8.9e-6", "120.", "0.34")], extra=extra)
    refused("밀도가 1000 배면 멈추고 두 칸을 말한다", {"phone.k": deck(), "part.k": kg()}, ["fragment_units: kg-mm-ms", "deck_units: t-mm-s"])
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": kg()}, fragment_units="kg-mm-ms", deck_units="t-mm-s")
    m = cells(o.of("*MAT_ELASTIC")[-1][0]) if o else []
    check("kg-mm-ms → t-mm-s — 밀도 ÷ 1000 · 탄성계수 × 1000 · 푸아송비 그대로", rc == 0 and near(float(m[1]), 8.9e-9) and near(float(m[2]), 120000) and m[3] == "0.34" and near(rep["placed"]["mass"], 32 * 8.9e-9), (m, log))
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": kg()}, fragment_units="kg-mm-ms", deck_units="kg-mm-ms")
    check("두 칸이 같으면 그대로 넣는다", rc == 0 and rep["units"]["converted"] is False and cells(o.of("*MAT_ELASTIC")[-1][0])[1] == "8.9e-6", log)
    si = solid_frag(mat=["*MAT_ELASTIC", c10(1, "8900.", "1.2e11", "0.34")], size=(0.004, 0.004, 0.002))
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": si}, fragment_units="kg-m-s", deck_units="t-mm-s")
    m = cells(o.of("*MAT_ELASTIC")[-1][0]) if o else []
    check("kg-m-s → t-mm-s — 길이 × 1000 · 밀도 · 탄성계수", rc == 0 and [round(v, 6) for v in o.bbox(41)] == [4, 2, 1, 8, 6, 3] and near(float(m[1]), 8.9e-9) and near(float(m[2]), 120000), (o and o.bbox(41), m, log))
    refused("한 칸만 적으면 거절", {"phone.k": deck(), "part.k": kg()}, "둘 다", fragment_units="kg-mm-ms")
    refused("단위를 모르는 재질은 바꾸지 않는다", {"phone.k": deck(), "part.k": solid_frag(mat=["*MAT_PLASTIC_KINEMATIC", c10(1, "8.9e-6", "120.", "0.34", "0.2"), ""])}, "단위를 모른다", fragment_units="kg-mm-ms", deck_units="t-mm-s")
    refused("곡선이 있으면 바꾸지 않는다", {"phone.k": deck(), "part.k": kg(["*DEFINE_CURVE", c10(1), "%20s%20s" % (0.0, 1.0)])}, "*DEFINE_CURVE", fragment_units="kg-mm-ms", deck_units="t-mm-s")
    refused("모르는 단위 이름", {"phone.k": deck(), "part.k": kg()}, "t-mm-s", fragment_units="lb-in-s", deck_units="t-mm-s")


def part_g():
    print("G. 회전")
    m54 = ["*MAT_ENHANCED_COMPOSITE_DAMAGE", c10(1, "1.6e-9", 100000.0, 9000.0, 9000.0, 0.02, 0.02, 0.3), c10(4000.0, 3000.0, 4000.0, 0.0, 2.0),
           c10(0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0), c10(0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0), c10(0.0), c10(1500.0, 1200.0, 60.0, 200.0, 80.0, 54.0)]
    st = ["*INITIAL_STRESS_SOLID", c10(1, 1), c10(100.0, 20.0, 3.0, 5.0, 7.0, 11.0, 0.001),
          "*INITIAL_FOAM_REFERENCE_GEOMETRY"] + [nline(n, (1.0 * n, 0.5, 0.25)) for n in (1, 2)]
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": solid_frag(mat=m54, extra=st, size=(4, 2, 2))}, angle=90, axis="[0, 0, 1]")
    check("돌린 뒤 rc 0", rc == 0, log)
    if o:
        check("상자 — x 4 · y 2 가 x 2 · y 4 로", o.bbox(41) == [5, 2, 1, 7, 6, 3], o.bbox(41))
        mat = o.of("*MAT_ENHANCED_COMPOSITE_DAMAGE")[0]
        a, dv = [float(x) for x in cells(mat[2])[3:6]], [float(x) for x in cells(mat[3])[3:6]]
        check("054 의 A · D 방향이 함께 돈다", a == [0, 1, 0] and dv == [-1, 0, 0], (a, dv))
        s = [float(x) for x in cells(o.of("*INITIAL_STRESS_SOLID")[0][1])[:7]]
        check("초기 응력 — 전역 성분을 돌린다(xx↔yy · xy 부호 · yz↔zx)", s == [20, 100, 3, -5, 11, -7, 0.001], s)
        ref = [(int(l[:8]), [float(l[8 + 16 * k:24 + 16 * k]) for k in range(3)]) for l in o.of("*INITIAL_FOAM_REFERENCE_GEOMETRY")[0]]
        check("기준 형상 — 번호와 좌표가 메시와 함께 간다", ref == [(109, [5.5, 5.0, 1.25]), (110, [5.5, 6.0, 1.25])], ref)
    odd = ["*MAT_HONEYCOMB", c10(1, "1.6e-9", 100.0, 0.3, 1.0, 0.1), "", "", ""]
    refused("방향 칸을 모르는 재질은 이름을 대고 거절", {"phone.k": deck(), "part.k": solid_frag(mat=odd)}, ["*MAT_HONEYCOMB", "방향"], angle=90)
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": solid_frag(mat=odd)})
    check("같은 재질도 돌리지 않으면 넣는다", rc == 0, log)
    # 돌린 값이 -1e-3 과 -1e-4 사이거나 지수가 두 자리인 음수면 소수 꼴 · 지수 꼴이 11 자다 — 10 칸에서 다섯 자리를 지켜 적는다
    c, w, wide = math.cos(math.radians(30)), math.sin(math.radians(30)), []
    for xx, yy, xy in (("-8.7815e-4", "-8.7815e-4", "0.0"), ("-1.234e-10", "-1.234e-10", "0.0"), ("-1.2345e10", "-1.2345e10", "0.0"), ("-3.3e-4", "-7.7e-4", "1.1e-4"), ("-0.02", "-0.02", "0.0"), ("8.7815e-4", "1.234e-10", "-2.2e-7")):
        sxx, syy, sxy = float(xx), float(yy), float(xy)
        rc, log, o, rep, d = run({"phone.k": deck(), "part.k": solid_frag(extra=["*INITIAL_STRESS_SOLID", c10(1, 1), c10(xx, yy, 0.0, xy, 0.0, 0.0, 0.0)])}, angle=30)
        got = cells(o.of("*INITIAL_STRESS_SOLID")[0][1]) if o else []
        want = [c * c * sxx + w * w * syy - 2 * c * w * sxy, w * w * sxx + c * c * syy + 2 * c * w * sxy, 0.0, c * w * (sxx - syy) + (c * c - w * w) * sxy]
        ok = rc == 0 and all(len(g) <= 10 and abs(float(g) - x) <= 6e-5 * max(abs(x), 1e-13 * abs(sxx)) for g, x in zip(got, want))
        wide.append("" if ok else (sxx, syy, sxy, got[:4], want, log[-300:]))
    check("돌린 초기 응력의 작은 음수 · 지수 두 자리도 10 칸에 다섯 자리로 적는다", not any(wide), [x for x in wide if x])
    hist = ["*INITIAL_STRESS_SOLID", c10(1, 1, 2, 1), "%16s" % 1.0 + "%16s" % 0.0 * 4, "%16s" % 0.0 * 5]
    refused("이력 변수가 있는 초기 응력은 돌리지 않는다", {"phone.k": deck(), "part.k": solid_frag(extra=hist)}, "이력 변수", angle=30)
    m24 = lambda lc: ["*MAT_PIECEWISE_LINEAR_PLASTICITY", c10(1, "8.9e-9", 120000.0, 0.34, 200.0), c10(0.0, 0.0, lc), "", "", "*DEFINE_CURVE", c10(lc), "%20s%20s" % (0.0, 200.0), "%20s%20s" % (1.0, 300.0)]
    base = deck(["*DEFINE_CURVE", c10(1), "%20s%20s" % (0.0, 1.0), "%20s%20s" % (1.0, 1.0)])
    rc, log, o, rep, d = run({"phone.k": base, "part.k": solid_frag(mat=m24(1))}, angle=37)
    check("024 의 곡선 번호는 곡선과 함께 밀린다", rc == 0 and cells(o.of("*MAT_PIECEWISE_LINEAR_PLASTICITY")[0][1])[2] == "2" and cells(o.of("*DEFINE_CURVE")[-1][0])[0] == "2", log)
    # *DEFINE_TABLE_COMPACT 가 스스로 짓는 곡선 — 번호를 매뉴얼이 말하지 않는다(Vol_I 17-440 비고 1)
    compact = deck(["*DEFINE_CURVE", c10(1), "%20s%20s" % (0.0, 1.0), "%20s%20s" % (1.0, 1.0), "*DEFINE_TABLE_COMPACT", c10(50, 0, 1, 1)])
    for name, mat, want in (("★곡선을 가져오는", m24(1), 1), ("곡선이 없는", None, 0)):
        rc, log, o, rep, d = run({"phone.k": compact, "part.k": solid_frag(mat=mat) if mat else solid_frag()}, angle=37)
        says = [l for l in log.splitlines() if "*DEFINE_TABLE_COMPACT 50" in l and "[WARN]" in l]
        check("%s 조각 — 덱의 표가 짓는 곡선과 겹칠 수 있다고 %s" % (name, "말한다" if want else "말하지 않는다"), rc == 0 and len(says) == want, (rc, says, log))
    odd_curve = odd + ["*DEFINE_CURVE", c10(1), "%20s%20s" % (0.0, 1.0)]
    refused("곡선 칸을 모르는 재질 + 곡선 번호가 겹침 → 거절", {"phone.k": base, "part.k": solid_frag(mat=odd_curve)}, ["*MAT_HONEYCOMB", "곡선"])


def board(warp_extra=()):
    """회로 기판 앱의 두 파일 — 두께 셸 층 판 + 쐐기 솔리드 + 껍질 셸. kg-mm-ms 로 적어 단위 바꾸기도 함께 본다."""
    e = lambda x: "%.3E" % x
    n = [(0, 0, 0), (4, 0, 0), (4, 2, 0), (0, 2, 0), (0, 0, 1), (4, 0, 1), (4, 2, 1), (0, 2, 1), (5, 0, 0), (5, 0, 1)]
    pcb = ["*KEYWORD", "$ board mesh", "*MAT_ORTHOTROPIC_THERMAL_TITLE", "core", c10(1, e(1.9e-6), e(20), e(18), e(8), 0.02, 0.11, 0.11), c10(e(4), e(3), e(3), e(1.4e-5), e(1.5e-5), e(5e-5), 2.0),
           c10(0.0, 0.0, 0.0, 1.0, 0.0, 0.0), c10(0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 1.0),
           "*MAT_ORTHOTROPIC_ELASTIC_TITLE", "copper", c10(2, e(8.9e-6), e(110), e(110), e(110), 0.34, 0.34, 0.34), c10(e(41), e(41), e(41), 2.0, 0.0, 0.0, 0.0),
           c10(0.0, 0.0, 0.0, 1.0, 0.0, 0.0), c10(0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 1.0),
           "*MAT_ELASTIC_TITLE", "mask", c10(3, e(1.4e-6), e(3), 0.3),
           "*MAT_THERMAL_ORTHOTROPIC_TITLE", "core th", c10(1, e(1.9e-6), 0.0, 0.0, 2.0), c10(e(1000), e(1e-6), e(1e-6), e(3e-7)), c10(0.0, 0.0, 0.0, 1.0, 0.0, 0.0), c10(0.0, 1.0, 0.0),
           "*MAT_THERMAL_ISOTROPIC_TITLE", "mask th", c10(3, e(1.4e-6)), c10(e(1000), e(2e-7)),
           "*MAT_ADD_THERMAL_EXPANSION", c10(3, 0, e(3e-5)),
           "*SECTION_SOLID_TITLE", "BOARD", c10(1, 1), "*SECTION_SOLID_TITLE", "WEDGES", c10(2, 15), "*SECTION_SHELL_TITLE", "MASK", c10(3, 16, 0.8333, 2), c10(0.02, 0.02, 0.02, 0.02),
           "*HOURGLASS_TITLE", "HG", c10(1, 4, 0.05),
           "*PART", "EDGE", c10(2, 2, 2, 0, 1, 0, 0, 1), "*PART", "MASK", c10(3, 3, 3, 0, 0, 0, 0, 3),
           "*PART_COMPOSITE_TSHELL", "BOARD 1", "%10d%10d%10.6f%10s%10s%10d%10s%10d" % (1, 5, 0.8333, "", "", 1, "", 0), c10(1, e(0.3), 0.0, 1, 2, e(0.1), 0.0, 1), c10(1, e(0.6), 0.0, 1),
           "*NODE"] + ["%8d%16.8g%16.8g%16.8g" % ((k,) + p) for k, p in enumerate(n, 1)]
    pcb += ["*ELEMENT_TSHELL", i8(1, 1, 1, 2, 3, 4, 5, 6, 7, 8), "*ELEMENT_SOLID", i8(2, 2, 2, 9, 3, 3, 6, 10, 7, 7), "*ELEMENT_SHELL", i8(3, 3, 5, 6, 7, 8),
            "*SET_NODE_LIST_TITLE", "edge", c10(1), c10(1, 2, 9), "*SET_PART_LIST_TITLE", "all", c10(2), c10(1, 2, 3), "*SET_SEGMENT_TITLE", "top", c10(3), c10(5, 6, 7, 8), "*END"]
    warp = ["*KEYWORD", "$ stress-free shape", "*INITIAL_FOAM_REFERENCE_GEOMETRY", "$     nid               x               y               z"]
    warp += ["%8d%16.10g%16.10g%16.10g" % (k, p[0], p[1], p[2] + 0.01 * p[0]) for k, p in enumerate(n, 1)] + list(warp_extra) + ["*END"]
    return pcb, warp


def part_h():
    print("H. 회로 기판 두 파일")
    pcb, warp = board()
    files = {"phone.k": deck(), "part.k": pcb, "warp.k": warp}
    cfg = dict(fragment_extra="warp.k", fragment_units="kg-mm-ms", deck_units="t-mm-s", angle=90, at="[10, 1, 1]")
    rc, log, o, rep, d = run(files, **cfg)
    check("90도 + 단위 + 번호 — rc 0", rc == 0, log)
    if not o:
        return
    # 90도 — (x, y, z) → (10 − y, 1 + x, 1 + z)
    want = lambda p: (10 - p[1], 1 + p[0], 1 + p[2])
    n = [(0, 0, 0), (4, 0, 0), (4, 2, 0), (0, 2, 0), (0, 0, 1), (4, 0, 1), (4, 2, 1), (0, 2, 1), (5, 0, 0), (5, 0, 1)]
    s = rep["ids"]["node"]["shift"]
    check("절점 자리", s == 108 and all(all(near(a, b) for a, b in zip(o.nodes[k + s], want(p))) for k, p in enumerate(n, 1)), rep["ids"]["node"])
    ref = {int(l[:8]): [float(l[8 + 16 * k:24 + 16 * k]) for k in range(3)] for l in o.of("*INITIAL_FOAM_REFERENCE_GEOMETRY")[0]}
    check("기준 형상 — 번호가 메시와 같이 밀리고 좌표가 같이 돌고 옮겨졌다", sorted(ref) == [k + s for k in range(1, 11)]
          and all(all(near(a, b) for a, b in zip(ref[k + s], want((p[0], p[1], p[2] + 0.01 * p[0])))) for k, p in enumerate(n, 1)), ref)
    th, el = o.of("*MAT_ORTHOTROPIC_THERMAL_TITLE")[0], o.of("*MAT_ORTHOTROPIC_ELASTIC_TITLE")[0]
    for name, m in (("021", th), ("002", el)):
        check("%s — A (0 1 0) · D (−1 0 0) · REF 1.0 그대로" % name, [float(x) for x in cells(m[3])[3:6]] == [0, 1, 0] and [float(x) for x in cells(m[4])[3:6]] == [-1, 0, 0] and float(cells(m[4])[7]) == 1.0, m)
    check("021 — 밀도 · 탄성 · 전단은 바뀌고 열팽창 · AOPT 는 그대로", near(float(cells(th[1])[1]), 1.9e-9) and near(float(cells(th[1])[2]), 20000) and near(float(cells(th[2])[0]), 4000)
          and near(float(cells(th[2])[3]), 1.4e-5) and float(cells(th[2])[6]) == 2, th)
    tm = o.of("*MAT_THERMAL_ORTHOTROPIC_TITLE")[0]
    check("열 재질 — 비열 × 1e6 · 전도율 × 1e6 · 방향 회전", near(float(cells(tm[2])[0]), 1e9) and near(float(cells(tm[2])[1]), 1.0) and [float(x) for x in cells(tm[3])[3:6]] == [0, 1, 0] and [float(x or 0) for x in cells(tm[4])[:3]] == [-1, 0, 0], tm)
    comp = o.of("*PART_COMPOSITE_TSHELL")[0]
    check("층 판 — 파트 · 재질 · 열 재질 번호가 밀리고 두께는 그대로", cells(comp[1])[0] == "41" and cells(comp[2])[0] == "3" and cells(comp[2])[4] == "4" and near(float(cells(comp[2])[1]), 0.3), comp)
    exp = cells(o.of("*MAT_ADD_THERMAL_EXPANSION")[0][0])
    check("열팽창 카드의 파트 번호가 밀린다", exp[0] == "43" and near(float(exp[2]), 3e-5), exp)
    # 판 8 mm³ × 층 평균 밀도(0.9 · 1.9 + 0.1 · 8.9)e-9 · 쐐기 1 mm³ × 8.9e-9 · 껍질 8 mm² × 0.02 × 1.4e-9
    m = {p["title"]: p["mass"] for p in rep["new_parts"]}
    check("질량 — 층 판은 요소 부피 × 층 평균 밀도", near(m["BOARD 1"], 8 * 2.6e-9) and near(m["EDGE"], 8.9e-9) and near(m["MASK"], 8 * 0.02 * 1.4e-9), m)
    check("층 판의 LAMSHT 를 알린다(두께 셸은 4 또는 5)", "LAMSHT" in log)
    check("쐐기의 되풀이 절점이 그대로다", o.elems[("*ELEMENT_SOLID", rep["ids"]["element"]["shift"] + 2)][1:] == [k + s for k in (2, 9, 3, 3, 6, 10, 7, 7)])

    rc, log, o, rep, d = run(files, fragment_extra="warp.k", fragment_units="kg-mm-ms", deck_units="t-mm-s", at="[4, 2, 1]")
    check("돌리지 않아도 두 파일을 함께 넣는다", rc == 0 and rep["fragment_extra"] == "warp.k" and len(o.of("*INITIAL_FOAM_REFERENCE_GEOMETRY")[0]) == 10, log)
    rc, log, o, rep, d = run(dict(files, **{"phone.k": deck(["*HOURGLASS", c10(1, 4, 0.05)])}), **cfg)
    hg = o and [int(cells(b[-1])[0]) for b in o.of("*HOURGLASS_TITLE")]
    comp = o and cells(o.of("*PART_COMPOSITE_TSHELL")[0][1])
    check("층 판의 모래시계 번호는 여섯째 칸이다(Vol_I Card 3b) — 덱에 같은 번호가 있으면 카드와 같이 밀린다", rc == 0 and o and hg[0] == 2 and comp[5] == str(hg[0]) and comp[3] == "", (hg, comp, log[-400:]))
    rows = ["*INITIAL_FOAM_REFERENCE_GEOMETRY"] + [nline(k, (0.0, 0.0, k)) for k in (1, 101, 105, 108)]
    rc, log, o, rep, d = run({"phone.k": deck(rows), "part.k": solid_frag()})
    check("덱에 있던 기준 형상 — 비운 파트의 줄만 빠지고 나머지는 바이트 그대로 · 몇 줄인지 말한다", rc == 0 and o.of(rows[0]) == [[rows[1]]] and "줄 3 개를 뺐다" in log, log)
    refused("그 줄이 인클루드에 있으면 거절하고 펼치라고 말한다", {"phone.k": deck(["*INCLUDE", "ref.k"]), "ref.k": rows, "part.k": solid_frag()}, [rows[0], "flatten_includes"])
    refused("기준 형상이 어느 파일에도 없는 절점을 가리키면 거절", dict(files, **{"warp.k": board(["%8d%16.10g%16.10g%16.10g" % (77, 0, 0, 0)])[1]}), ["warp.k", "77"], **cfg)
    refused("fragment 에 목록을 주면 fragment_extra 를 말한다", files, "fragment_extra", fragment="[part.k, warp.k]", drop=("at",), align="bottom")
    refused("홀로 도는 완화 덱(인클루드 · 해석 설정)은 거절", dict(files, **{"warp.k": ["*KEYWORD", "*INCLUDE", "part.k", "*CONTROL_DYNAMIC_RELAXATION", c10(250), "*END"]}), ["*INCLUDE", "*CONTROL_DYNAMIC_RELAXATION"], **cfg)
    refused("둘째 파일이 없다", {"phone.k": deck(), "part.k": pcb}, "warp.k", **cfg)


def part_i():
    print("I. 인클루드 · 설정 파일")
    both = {"part.k": solid_frag()}
    sub = {"phone.k": ["*KEYWORD", "*INCLUDE", "body.k", "*END"], "body.k": deck()}
    refused("비울 파트가 인클루드 안 — flatten_includes 를 말한다", dict(both, **sub), ["body.k", "flatten_includes"])
    rc, log, o, rep, d = run(dict(both, **sub), flatten_includes="true")
    check("flatten_includes 면 한 덱으로 펼쳐 넣는다", rc == 0 and "*INCLUDE" not in o.raw and o.bbox(41) == [4, 2, 1, 8, 6, 3], log)
    # 인클루드 안의 번호도 센다 — 절점 500 이 인클루드에 있으면 501 부터
    side = {"phone.k": deck(["*INCLUDE", "side.k"]), "side.k": ["*KEYWORD", "*NODE", nline(500, (50, 0, 0)), "*SET_PART_LIST", c10(80), c10(1), "*END"]}
    rc, log, o, rep, d = run(dict(both, **side))
    check("인클루드가 쓰는 번호 위로 민다 · 인클루드는 남는다", rc == 0 and rep["ids"]["node"]["shift"] == 500 and "*INCLUDE" in o.raw, log)
    side["side.k"] = ["*KEYWORD", "*SET_PART_LIST", c10(80), c10(1, 40), "*END"]
    refused("인클루드 안의 세트가 비운 파트를 가리키면 못 옮긴 자리다", dict(both, **side), ["side.k", "*SET_PART_LIST (left)"])

    f = {"phone.k": deck(), "part.k": solid_frag()}
    refused("at 도 align 도 없다", f, "가운데 하나", drop=("at",))
    refused("at 과 align 을 함께", f, "함께", align="top")
    refused("align 의 모르는 값", f, "bottom", drop=("at",), align="middle")
    refused("target_pid: all 은 받지 않는다", f, "all", target_pid="all")
    rc, log, o, rep, d = run(f, target_pit=40)
    check("모르는 키는 한 줄 경고(비슷한 키) — 종료 코드는 그대로", rc == 0 and "모르는 키 target_pit (비슷한 키: target_pid)" in log, log)
    refused("산출이 입력 덱과 같다", f, "phone.k", output="phone.k")
    refused("산출이 조각과 같다", f, "part.k", output="part")
    refused("조각 파일이 없다", {"phone.k": deck()}, "part.k")
    refused("at 의 칸이 셋이 아니다", f, "at", at="[1, 2]")
    refused("pid_refs 의 모르는 값", f, "strict", pid_refs="loose")

    base = "model: phone.k\noutput: out\nfragment: part.k\n"
    ok = lambda r: r[0] == 0 and Out(os.path.join(r[2], "out.k")).bbox(41) == [4, 2, 1, 8, 6, 3]
    r = go(f, {}, raw=base + "target_pids:\n  - 40\nat:\n  - 6\n  - 4\n  - 1   # 바닥\n")
    check("여러 줄 목록 꼴(플랫폼이 내는 꼴)", ok(r), r[1])
    r = go(f, {}, raw=b"\xef\xbb\xbf" + (base + "target_pids: [40]\nat: [6, 4, 1]\n").replace("\n", "\r\n").encode())
    check("BOM · CRLF 설정", ok(r), r[1])
    r = go(f, {}, raw=base + "target_pid: 40\nat:\n\t- 6\n")
    check("탭 들여쓰기는 거절", r[0] == 1 and not wrote(r[2]) and "탭" in r[1], r[1])
    r = go(f, {}, raw=base + "target_pid: 40\ntarget_pids: [40]\nat: [6, 4, 1]\n")
    check("target_pid 와 target_pids 를 함께 주면 거절", r[0] == 1 and not wrote(r[2]), r[1])
    crlf = {"phone.k": ("\r\n".join(deck()) + "\r\n").encode(), "part.k": b"\xef\xbb\xbf" + ("\n".join(solid_frag()) + "\n").encode()}
    rc, log, o, rep, d = run(crlf)
    raw = open(os.path.join(d, "out.k"), "rb").read() if rc == 0 else b""
    check("덱의 CRLF 를 따른다 · 조각의 BOM 은 떼고 읽는다", rc == 0 and raw.count(b"\r\n") == raw.count(b"\n") and b"\xef\xbb\xbf" not in raw, log)
    rc, log, o, rep, d = run({"phone.k": deck(tail=None), "part.k": solid_frag()})
    check("*END 없는 덱 — 한 번 적는다", rc == 0 and o.raw.count("*END") == 1 and o.raw.rstrip().endswith("*END"), log)
    rc, log, o, rep, d = run(f, report="log/place.json", drop=())
    check("report 의 폴더가 없으면 덱도 쓰지 않는다", rc == 1 and not wrote(d), log)


def part_j():
    print("── J. 조용히 틀리던 자리")
    f = lambda *extra, **kw: {"phone.k": deck(list(extra), **kw), "part.k": solid_frag()}
    left = lambda name, card, *extra: refused(name, f(*extra), [card + " (left)"])
    manual = lambda name, card, *extra: refused(name, f(*extra), [card + " (manual)"])   # 새 조각에 옮길지 지울지 사람이 정할 자리

    # 한 키워드 아래 쌓인 둘째 줄 — 첫 줄만 보면 비운 파트가 남는다
    curve = ["*DEFINE_CURVE", c10(7), "%20s%20s" % ("0.", "0."), "%20s%20s" % ("1.", "1.")]
    manual("강제 운동의 둘째 줄", "*BOUNDARY_PRESCRIBED_MOTION_RIGID", "*BOUNDARY_PRESCRIBED_MOTION_RIGID", c10(1, 1, 0, 7, "1.0"), c10(40, 3, 0, 7, "1.0"), *curve)
    manual("강체 묶기의 둘째 줄", "*CONSTRAINED_RIGID_BODIES", "*CONSTRAINED_RIGID_BODIES", c10(1, 5), c10(1, 40))
    manual("변형체 → 강체의 둘째 줄", "*DEFORMABLE_TO_RIGID", "*DEFORMABLE_TO_RIGID", c10(1, 0), c10(40, 1))
    manual("자동 전환의 D2R 줄", "*DEFORMABLE_TO_RIGID_AUTOMATIC", "*DEFORMABLE_TO_RIGID_AUTOMATIC", c10(1, 1, 0, "0.001"), c10(0, 0, 0, 0, 1, 0), c10(40, 1))
    move = lambda pid, ifset: "%8d%16s%16s%16s%8d%8d" % (pid, 0.0, 0.0, 1.0, 0, ifset)
    manual("파트 옮기기의 둘째 줄", "*PART_MOVE", "*PART_MOVE", move(1, 0), move(40, 0))
    rc, log, o, rep, d = run(f("*PART_MOVE", move(1, 0), move(40, 1)))
    check("파트 옮기기의 IFSET 1 은 파트 세트 번호다 — 비운 파트가 아니다", rc == 0, log)
    manual("접촉 형상", "*CONTACT_ENTITY", "*CONTACT_ENTITY", c10(40, 1, 50, 2), *[c10(0)] * 5)
    rc, log, o, rep, d = run({"phone.k": deck(["*LOAD_GRAVITY_PART", c10(1, 3, 7), c10(40, 3, 7)] + curve), "part.k": solid_frag((1, 2))})
    g = [cells(l) for l in o.of("*LOAD_GRAVITY_PART")[0]] if o else []
    check("파트별 중력은 새 파트마다 한 줄", [int(r[0]) for r in g] == [1, 41, 42] and all(r[1:3] == ["3", "7"] for r in g), (g, log))

    # *_GENERAL 세트의 PART 줄
    for i, kw in enumerate(("NODE", "SEGMENT", "SOLID", "SHELL")):
        rc, log, o, rep, d = run(f("*SET_%s_GENERAL" % kw, c10(60 + i), c10("PART      ", 40)))
        row = o.of("*SET_%s_GENERAL" % kw)[0][1] if o else ""
        check("*SET_%s_GENERAL 의 PART 줄이 새 파트를 가리킨다" % kw, cells(row)[:2] == ["PART", "41"], (row, log))
    left("일반 세트의 요소 줄", "*SET_SOLID_GENERAL", "*SET_SOLID_GENERAL", c10(62), c10("ELEM      ", 101))
    left("요소 센서", "*SENSOR_DEFINE_ELEMENT", "*SENSOR_DEFINE_ELEMENT", c10(1, "SOLID", 101, "XX", "STRESS"))

    # 번호 범위 세트 — 비운 것이 없는 범위(고정 지그)에는 새 번호가 들어가지 않는다. 비운 것이 든 범위는 「모두」 로 적은 것이라 새 조각도 들어간다
    n9, e9 = box(9000, 9000, 9, (0, 0, -5), (20, 10, -1))
    jig = ["*NODE"] + n9 + ["*ELEMENT_SOLID"] + e9 + ["*PART", "jig", c10(9, 1, 1)]
    spc = lambda lo, hi: jig + ["*SET_NODE_LIST_GENERATE", c10(70), c10(lo, hi), "*BOUNDARY_SPC_SET", c10(70, 0, 1, 1, 1)]
    rc, log, o, rep, d = run(f(*spc(9000, 9999)))
    check("고정 지그의 절점 범위(9000 ~ 9999)를 피해 민다", rc == 0 and min(o.pid_nodes(41)) == 10000, (o and sorted(o.pid_nodes(41)), log))
    rc, log, o, rep, d = run(f("*SET_PART_LIST_GENERATE", c10(71), c10(500, 599)) | {"part.k": solid_frag((510,))})
    check("덱에 없는 번호라도 범위 안이면 민다(파트 510 → 600)", rc == 0 and o.bbox(600) == [4, 2, 1, 8, 6, 3], log)
    rc, log, o, rep, d = run(f("*SET_NODE_LIST_GENERATE", c10(70), c10(1, 99999999)))
    check("모든 절점을 적은 범위는 그대로 둔다 — 새 절점도 들어간다", rc == 0 and min(o.pid_nodes(41)) < 99999999 and "(left)" not in log, log)
    refused("좁은 범위에 비운 절점과 새 절점의 일부만 든다", f("*SET_NODE_LIST_GENERATE", c10(70), c10(101, 110)), ["*SET_NODE_LIST_GENERATE (left)"])
    everywhere = {"phone.k": deck(jig + ["*SET_PART_LIST_GENERATE", c10(72), c10(9, 9), c10(41, 99999999)]), "part.k": solid_frag()}
    refused("피할 자리가 없는 범위면 말하고 멈춘다", everywhere, ["*SET_PART_LIST_GENERATE (left)"])
    refused("더하기만 해도 범위를 본다", everywhere, ["*SET_PART_LIST_GENERATE (left)"], drop=("target_pid",), at="[6, 4, 9]")

    # 번호로 읽히지 않는 구성원 · 매개변수
    left("매개변수로 적은 비운 파트", "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE", "*PARAMETER", "I pid40           40", "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE", c10("&pid40", 1, 3, 3), c10(0.1), c10("1.0"))
    rc, log, o, rep, d = run(f("*PARAMETER", "I n1               1", "*SET_NODE_LIST", c10(9), c10(101, "&n1", 2)), pid_refs="warn")
    check("&n1 이 든 절점 목록은 지우지 않고 알린다", rc == 0 and cells(o.of("*SET_NODE_LIST")[0][1])[:3] == ["101", "&n1", "2"] and "&n1" in log, log)

    # warn 으로 두고 간 자리는 산출을 막지 않는다 — 알린 것이기 때문이다
    hist = f("*DATABASE_HISTORY_NODE_ID", c10(101, "corner"))
    refused("비운 절점을 재는 카드 — strict", hist, ["*DATABASE_HISTORY_NODE_ID (manual)"])
    rc, log, o, rep, d = run(hist, pid_refs="warn")
    check("비운 절점을 재는 카드 — warn 이면 쓰고 남은 것을 말한다", rc == 0 and "산출에 남았다" in log, log)

    # 인클루드 — 다 읽지 못하면 번호가 겹치는지 모른다. 산출을 다른 폴더에 쓰면 이름이 어긋난다
    inc = f("*INCLUDE", "fix.k")
    refused("없는 인클루드", inc, "fix.k")
    rc, log, o, rep, d = run(inc, pid_refs="warn")
    check("없는 인클루드 — warn 이면 알리고 쓴다", rc == 0 and "fix.k" in log, log)
    inc["fix.k"] = ["*KEYWORD", "*SET_PART_LIST", c10(80), c10(1), "*END"]
    refused("인클루드가 있는데 산출이 다른 폴더", inc, "flatten_includes", output="res/out")
    inc["fix.k"] = ["*KEYWORD", "*LOAD_GRAVITY_PART", c10(40, 3, 0), "*END"]
    refused("인클루드 안의 파트별 중력", inc, ["fix.k", "*LOAD_GRAVITY_PART (left)"])

    # 조각의 재질 — 자리를 옮기면 못 따라가는 방향 · 조각 밖을 가리키는 곡선 · 바꾼 값이 칸에 안 들어감
    comp = lambda aopt, vec: solid_frag(mat=["*MAT_COMPOSITE_DAMAGE", c10(1, "8.9e-9", "100000.", "10000.", "10000.", 0.02, 0.02, 0.02), c10("5000.", "5000.", "5000.", 0, aopt),
                                             c10("0.0", "0.0", "0.0", *vec), c10("0.0", "0.0", "1.0", 0, 0, 0), c10("0.0")])
    refused("AOPT 4 의 기준점은 옮기지 못한다", {"phone.k": deck(), "part.k": comp("4.0", (0, 0, 0))}, "AOPT")
    refused("AOPT 가 좌표계 번호면(음수) 조각 밖을 가리킨다", {"phone.k": deck(), "part.k": comp("-3.0", (0, 0, 0))}, "AOPT")
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": comp("2.0", ("1.0", "0.0", "0.0"))})
    check("AOPT 2 의 벡터는 자리를 옮겨도 그대로다", rc == 0, log)
    mpl = ["*MAT_MODIFIED_PIECEWISE_LINEAR_PLASTICITY", c10(1, "8.9e-9", "120000.", "0.34", "200.0", "0.0", "0.0", "0.0"), c10("0.0", "0.0", 5, 0, "0.0"), c10("0.0"), c10("0.0")]
    refused("조각이 덱의 곡선에 걸린다", {"phone.k": deck(["*DEFINE_CURVE", c10(5)] + curve[2:]), "part.k": solid_frag(mat=mpl)}, "곡선")
    rc, log, o, rep, d = run({"phone.k": deck(["*DEFINE_CURVE", c10(5)] + curve[2:]), "part.k": solid_frag(mat=mpl, extra=["*DEFINE_CURVE", c10(5)] + curve[2:])})
    m = o.of("*MAT_MODIFIED_PIECEWISE_LINEAR_PLASTICITY") if o else []
    check("곡선을 함께 주면 카드와 곡선이 같이 밀린다", rc == 0 and cells(m[0][1])[2] == "6" and [int(cells(b[0])[0]) for b in o.of("*DEFINE_CURVE")] == [5, 6], log)
    refused("비국소 재질은 담지 않는다", {"phone.k": deck(), "part.k": solid_frag(extra=["*MAT_NONLOCAL", c10(5, 1, 8, 2, 0.5, 10), c10(1)])}, "*MAT_NONLOCAL")
    th = ["*MAT_THERMAL_ISOTROPIC", c10(8, "8900.", 0, "-12.34567"), c10("385.", "400.")]
    si = {"phone.k": deck(), "part.k": solid_frag(mat=["*MAT_ELASTIC", c10(1, "8900.", "1.2e11", "0.34")], extra=th)}
    rc, log, o, rep, d = run(si, fragment_units="kg-m-s", deck_units="kg-mm-ms")
    got = cells(o.of("*MAT_THERMAL_ISOTROPIC")[0][0])[3] if o else ""
    check("바꾼 음수의 지수가 두 자리여도 다섯 자리로 적는다", rc == 0 and len(got) <= 10 and near(float(got), -12.34567e-12, 5e-5), (got, log))
    si["part.k"] = solid_frag(mat=["*MAT_ELASTIC", c10(1, "8900.", "1.2e11", "0.34")], extra=[l.replace(" -12.34567", "-12345e-99") for l in th])
    refused("바꾼 값이 칸에 들어가지 않으면 0 으로 적지 않는다", si, "칸에 들어가지 않는다", fragment_units="kg-m-s", deck_units="kg-mm-ms")

    # 번호 — 한 키워드 아래 쌓인 열 재질 · 강체 묶음도 센다
    stack = ["*MAT_THERMAL_ISOTROPIC", c10(7, "2.7e-9"), c10("9.0e8", "200."), c10(8, "1.0e-9"), c10("1.0e9", "0.2")]
    part = solid_frag(extra=["*MAT_THERMAL_ISOTROPIC", c10(8, "8.9e-9"), c10("3.85e8", "400.")])
    part = [c10(1, 1, 1, 0, 0, 0, 0, 8) if l == c10(1, 1, 1) else l for l in part]
    rc, log, o, rep, d = run({"phone.k": deck(stack), "part.k": part})
    t = o.of("*MAT_THERMAL_ISOTROPIC") if o else []
    check("쌓인 둘째 열 재질의 번호를 피한다", rc == 0 and int(cells(t[-1][0])[0]) == 9 and cells(o.of("*PART")[-1][1])[7] == "9", log)
    cnrb = ["*SET_NODE_LIST", c10(5), c10(1, 2), "*SET_NODE_LIST", c10(6), c10(3, 4), "*CONSTRAINED_NODAL_RIGID_BODY", c10(76, 0, 5), c10(77, 0, 6)]
    rc, log, o, rep, d = run({"phone.k": deck(cnrb), "part.k": solid_frag((77,))})
    check("쌓인 둘째 강체 묶음의 번호를 피한다", rc == 0 and o.bbox(78) == [4, 2, 1, 8, 6, 3], log)


def titled(names, tops=("TOP",), extra=(), n0=1, size=(4, 2, 2), rho="8.9e-9", pid0=1):
    """이름으로 알아보는 조각 — names 는 파트 이름, tops 는 맨 위 면의 세그먼트 세트 이름(번호 21 부터), 바닥 절점 세트 BASE(30)"""
    L = solid_frag(tuple(range(pid0, pid0 + len(names))), size=size, n0=n0, rho=rho)
    for i, n in enumerate(names):
        L[L.index("chip %d" % (pid0 + i))] = n
    a = n0 + 8 * (len(names) - 1)
    sets = []
    for i, t in enumerate(tops):
        sets += ["*SET_SEGMENT_TITLE", t, c10(21 + i), c10(a + 2, a + 3, a + 7, a + 6)]
    return L[:-1] + sets + ["*SET_NODE_LIST_TITLE", "BASE", c10(30), c10(n0, n0 + 1, n0 + 4, n0 + 5)] + list(extra) + ["*END"]


def part_k():
    print("── K. 조각의 새 판으로 간다")
    old = titled(["die", "mold"])
    rc, log, o, rep, d = run({"phone.k": deck([DAMP, c10(40, 0.1)]), "part.k": old}, angle=90)
    lines = o.raw.splitlines() if o else []
    mark = [json.loads(l.split("record: ", 1)[1]) for l in lines if l.startswith("$ place_fragment-record: ")]
    check("넣은 자리 · 각도 · 상자를 표시 줄 다음에 적는다", rc == 0 and len(mark) == 1 and mark[0]["at"] == [6, 4, 1] and mark[0]["axis"] == [0, 0, 1] and mark[0]["angle"] == [90]
          and mark[0]["box"] == [5, 2, 1, 7, 6, 5] and "deck_units" not in mark[0], (mark, log))
    if not o:
        return
    top = [int(cells(b[1])[0]) for b in o.of("*SET_SEGMENT_TITLE") if b[0] == "TOP"][0]
    base = [int(cells(b[1])[0]) for b in o.of("*SET_NODE_LIST_TITLE") if b[0] == "BASE"][0]
    # 넣은 뒤 사람이 덧붙인 카드 — 조각의 이름 붙은 세트에 거는 접촉 · 구속, 파트 하나를 고른 세트
    mine = ["*CONTACT_TIED_SURFACE_TO_SURFACE_ID", "%10d%s" % (90, "top to plate"), c10(top, 1, 0, 3), c10(0.1), c10(1.0, 1.0),
            "*BOUNDARY_SPC_SET", c10(base, 0, 1, 1, 1), "*SET_PART_LIST", c10(91), c10(42), "*DATABASE_HISTORY_PART", c10(41)]
    second = lines[:lines.index("*END")] + mine + ["*END"]
    new = titled(["mold", "die", "ball"], n0=501, pid0=3)
    keep = dict(target_fragment="part.k", fragment="part_r2.k")
    rc, log, o2, rep, d = run({"phone.k": second, "part_r2.k": new}, drop=("target_pid", "at"), **keep)
    check("at · angle 없이 rc 0 — 지난번 값을 썼다고 말한다", rc == 0 and "지난번 값" in log and rep["placement"]["at"] == [6, 4, 1] and rep["placement"]["angle"] == 90 and rep["reused"], log)
    if o2:
        ids = {p["title"]: p["pid"] for p in rep["new_parts"]}
        check("같은 자리 · 같은 각도", o2.bbox(ids["mold"]) == [5, 2, 1, 7, 6, 3] and o2.bbox(ids["ball"]) == [5, 2, 5, 7, 6, 7], [o2.bbox(p) for p in ids.values()])
        check("옛 조각은 카드째 없다", sorted(int(cells(b[1])[0]) for b in o2.of("*PART")) == sorted([1] + list(ids.values())) and len(o2.of("*SECTION_SOLID_TITLE")) == 1 and len(o2.of("*MAT_ELASTIC_TITLE")) == 1
              and len(o2.of("*SET_SEGMENT_TITLE")) == 1 and o2.raw.count("에서 넣은 카드 (시작)") == 1 and "part_r2.k 에서 넣은" in o2.raw and len(o2.nodes) == 12 + 24, o2.raw[-2500:])
        t = [b for b in o2.of("*SET_SEGMENT_TITLE")][0]
        near_top = {round(o2.nodes[int(n)][2], 6) for n in cells(t[2])[:4]}
        check("이름이 같은 세트는 옛 번호 그대로 — 새 판의 면을 담고, 접촉 · 구속은 손대지 않아도 이어진다", int(cells(t[1])[0]) == top and near_top == {7.0} and int(cells(o2.of("*SET_NODE_LIST_TITLE")[0][1])[0]) == base
              and mine[2] in o2.raw and mine[6] in o2.raw and rep["kept_ids"] == {"part": {"3": 42, "4": 41}, "section": {"1": 2}, "material": {"1": 3}, "segment_set": {"21": 21}, "node_set": {"30": 30}}, (t, near_top, rep["kept_ids"]))
        check("이름이 같은 파트도 옛 번호 그대로 — 옮긴 자리만 있으면 덱에 표시를 쌓지 않는다", ids["die"] == 41 and ids["mold"] == 42 and "KOOREMAPPER-PIDREF" not in o2.raw, (ids, o2.raw[:900]))
        check("모두 물려받은 번호는 「밀었다」 고 하지 않는다", "번호 세트" not in log and "번호 섹션" not in log and "번호 요소" in log, log)
        check("보고서 — 모두 물려받은 종류의 이동은 비우고, 민 종류는 그 값", rep["ids"]["section"]["shift"] is None and rep["ids"]["material"]["shift"] is None and rep["ids"]["element"]["shift"] > 0 and rep["ids"]["part"]["shift"] is not None, rep["ids"])
        sets = {int(cells(b[0])[0]): [int(x) for l in b[1:] for x in cells(l) if x] for b in o2.of("*SET_PART_LIST")}
        check("파트 하나를 고른 세트 · 이력은 이름이 같은 파트로", sets[91] == [ids["mold"]] and [int(x) for x in cells(o2.of("*DATABASE_HISTORY_PART")[0][0]) if x] == [ids["die"]], (sets, o2.of("*DATABASE_HISTORY_PART")))
        check("모두를 담은 세트에는 새로 생긴 파트까지", sorted(sets[50]) == sorted([1] + list(ids.values())), sets)
        damp = [cells(l) for l in o2.of(DAMP)[0]]
        check("파트마다 펼쳐 둔 감쇠 — 새로 생긴 파트에도 같은 값, 한 줄씩", sorted(int(r[0]) for r in damp) == sorted(ids.values()) and all(r[1] == "0.1" for r in damp), damp)
        check("보고서 — 옛 파트가 간 곳", {p["title"]: p["to"] for p in rep["replaced"][0]["parts"]} == {"die": [ids["die"]], "mold": [ids["mold"]]} and rep["replaced"][0]["fragment"] == "part.k", rep["replaced"])
        check("새로 생긴 파트를 말한다", "새로 생긴 파트" in log and "(ball)" in log, log)
        third = {"phone.k": o2.raw.splitlines(), "part_r3.k": titled(["mold", "die"])}
        rc, log, o3, rep, d = run(third, drop=("target_pid", "at"), target_fragment="part_r2.k", fragment="part_r3.k")
        check("한 번 더 — 없어진 파트는 세트에서 빠진다", rc == 0 and "옛 조각에만 있던 파트" in log and len(o3.of("*PART")) == 3 and len(o3.nodes) == 12 + 16, log)
    f = lambda frag=None, base=second, **kw: {"phone.k": base, "part_r2.k": frag or new}
    go2 = dict(drop=("target_pid", "at"), **keep)
    rc, log, o4, rep, d = run(f(), drop=("target_pid",), at="[10, 4, 1]", angle=0, **keep)
    check("at · angle 을 적으면 그것을 쓴다", rc == 0 and rep["reused"] is None and o4.bbox({p["title"]: p["pid"] for p in rep["new_parts"]}["mold"]) == [8, 3, 1, 12, 5, 3], log)
    rc, log, o4, rep, d = run(f(), drop=("at", "target_pid"), align="bottom", target_pids="[41, 42]", fragment="part_r2.k", angle=90)
    check("target_pids 로 조각의 파트를 다 적어도 카드째 비운다", rc == 0 and len(o4.of("*SECTION_SOLID_TITLE")) == 1 and rep["kept_ids"]["segment_set"] and rep["kept_ids"]["node_set"], log)
    refused("한 조각의 일부 파트만 적으면 그 조각의 세트가 걸린다", f(), "*SET_NODE_LIST_TITLE", drop=("at", "target_pid"), align="bottom", target_pids="[41]", fragment="part_r2.k", angle=90)
    refused("없는 이름 — 있는 조각을 늘어놓는다", f(), ["part.k(파트 2 개 · PID 41 ~ 42)"], drop=("target_pid", "at"), target_fragment="chip.k", fragment="part_r2.k")
    refused("표시 줄이 지워진 덱", f(base=[l for l in second if not l.startswith("$")]), "표시 줄이 하나도 없다", **go2)
    refused("target_pids 와 함께 적으면 거절", f(), "함께 줬다", drop=("at",), **keep)
    refused("at 없이 처음 넣기", {"phone.k": deck(), "part.k": old}, "at 과 align 가운데", drop=("at",))
    lost = titled(["mold", "die"], tops=("UPPER",))
    refused("새 판에 없는 세트를 밖에서 쓰고 있다", f(lost), ["*CONTACT_TIED_SURFACE_TO_SURFACE_ID (left)", "세그먼트 세트 21(TOP)", "(UPPER)"], **go2)
    refused("고른 파트가 새 판에 없다", f(titled(["die"])), ["*SET_PART_LIST (left)", "이름이 같은 파트가"], **go2)
    moved = [(nline(int(l[:8]), [float(l[8 + 16 * k:24 + 16 * k]) + (3 if k == 0 else 0) for k in range(3)]) if len(l) == 56 and l[:8].strip().isdigit() and int(l[:8]) >= 101 else l) for l in second]
    refused("그 뒤로 옮긴 조각 — 지난번 자리를 쓰지 않는다", f(base=moved), ["(3, 0, 0) 만큼 옮겨졌다", "at: [9, 4, 1]"], **go2)
    rc, log, o4, rep, d = run(f(base=moved), drop=("target_pid", "at"), align="bottom", **keep)
    check("옮긴 조각도 align 이면 지금 자리에", rc == 0 and o4.bbox(rep["new_parts"][0]["pid"])[0] == 8, log)
    twice = {"phone.k": lines, "part.k": old}
    rc, log, o5, rep, d = run(twice, drop=("target_pid",), at="[16, 4, 1]")
    refused("같은 이름으로 두 번 넣은 덱 — 어느 것인지 묻는다", f(base=o5.raw.splitlines() if o5 else []), ["2 개다", "target_pids"], **go2)
    other = [i8(*([int(x) for x in cells(l, 8)][:1] + [1] + [int(x) for x in cells(l, 8)][2:])) if l.startswith(i8(102, 41)) else l for l in second]
    check("시험 준비 — 요소 하나의 파트를 바꿨다", other != second)
    refused("넣은 뒤 요소의 파트를 바꾼 덱", f(base=other), "요소의 파트를 바꾼", **go2)

    # 단위 — 처음에 적은 단위를 기억한다. 새 판이 다른 단위로 왔으면 멈춘다
    kg = lambda rho, e, names=("die",): [l.replace("8.9e-9", rho).replace("120000.", e) for l in titled(list(names))]
    rc, log, o6, rep, d = run({"phone.k": deck(), "part.k": kg("8.9e-6", "120.")}, fragment_units="kg-mm-ms", deck_units="t-mm-s")
    base6 = o6.raw.splitlines() if o6 else []
    rc, log, o7, rep, d = run(f(kg("8.8e-6", "110."), base6), **go2)
    m = cells(o7.of("*MAT_ELASTIC_TITLE")[0][1]) if o7 else []
    check("단위도 지난번 값으로 바꾼다", rc == 0 and near(float(m[1]), 8.8e-9) and near(float(m[2]), 110000) and rep["units"]["converted"] is True and "kg-mm-ms" in rep["reused"], (m, log))
    refused("새 판이 덱과 같은 단위로 왔다 — 두 번 바꾸지 않는다", f(kg("8.8e-9", "110000."), base6), ["지난번 단위", "fragment_units"], **go2)

    # 두 파일로 넣은 조각은 첫 파일의 이름으로 부른다
    warp = ["*KEYWORD", "*INITIAL_FOAM_REFERENCE_GEOMETRY", nline(1, (-2, -1, -0.1)), "*END"]
    rc, log, o8, rep, d = run({"phone.k": deck(), "part.k": titled(["die"]), "warp.k": warp}, fragment_extra="warp.k")
    rc, log, o9, rep, d = run(f(titled(["die"]), o8.raw.splitlines() if o8 else []), **go2)
    check("함께 넣은 둘째 파일의 카드도 비운다", rc == 0 and "*INITIAL_FOAM_REFERENCE_GEOMETRY" not in o9.raw and rep["replaced"][0]["fragment"] == "part.k + warp.k", log)


def part_l():
    print("── L. 두께 셸의 초기 응력 · 응력의 단위")
    def tshell(extra, rho="8.9e-9", e="120000."):
        N, E = box(1, 1, 1, (-2, -1, 0), (2, 1, 1))
        return ["*KEYWORD", "*NODE"] + N + ["*ELEMENT_TSHELL", i8(1, 1, 1, 5, 6, 2, 4, 8, 7, 3), "*PART_COMPOSITE_TSHELL", "board", c10(1, 1, 0.833), c10(1, 0.5, 0.0, 0, 1, 0.5, 0.0, 0),
                "*MAT_ELASTIC", c10(1, rho, e, 0.3)] + extra + ["*END"]
    small = ["*INITIAL_STRESS_TSHELL", c10(1, 1, 2, 0, 0), c10(-0.5, 100.0, 20.0, 3.0, 5.0, 7.0, 11.0, 0.001), c10(0.5, -100.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)]
    e16 = lambda *v: "".join("%16s" % x for x in v)
    large = ["*INITIAL_STRESS_TSHELL", c10(1, 1, 1, 0, 1), e16(0.0, 100.0, 20.0, 3.0, 5.0), e16(7.0, 11.0, 0.001)]
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": tshell(small)}, angle=90)
    s = o.of("*INITIAL_STRESS_TSHELL")[0] if o else []
    check("요소 번호는 요소를 따라가고 전역 성분은 돈다", rc == 0 and int(cells(s[0])[0]) == [e for k, e in o.elems if k == "*ELEMENT_TSHELL"][0] and cells(s[0])[1:3] == ["1", "2"]
          and [float(x) for x in cells(s[1])] == [-0.5, 20, 100, 3, -5, 11, -7, 0.001] and [float(x) for x in cells(s[2])][:3] == [0.5, 0, -100], (s, log))
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": tshell(large)}, angle=90)
    s = o.of("*INITIAL_STRESS_TSHELL")[0] if o else []
    check("LARGE 1 — 열여섯 칸 두 줄", rc == 0 and [float(x) for x in cells(s[1], 16)] == [0, 20, 100, 3, -5] and [float(x) for x in cells(s[2], 16)[:3]] == [11, -7, 0.001], (s, log))
    refused("여섯째 칸부터는 비어 있어야 한다", {"phone.k": deck(), "part.k": tshell([small[0], c10(1, 1, 1, 0, 0, 1), small[2]])}, "다섯 칸")
    hist = ["*INITIAL_STRESS_TSHELL", c10(1, 1, 1, 3, 0), small[2], c10(1.0, 2.0, 3.0)]
    refused("이력 변수가 있으면 돌리지 않는다", {"phone.k": deck(), "part.k": tshell(hist)}, "이력 변수", angle=90)
    u = dict(fragment_units="kg-mm-ms", deck_units="t-mm-s")
    refused("이력 변수가 있으면 단위도 바꾸지 않는다", {"phone.k": deck(), "part.k": tshell(hist, "8.9e-6", "120.")}, ["이력 변수", "단위"], **u)
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": tshell([small[0], small[1], c10(-0.5, 0.1, 0.02, 0.0, 0.005, 0.0, 0.0, 0.001), c10(0.5, -0.1, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)], "8.9e-6", "120.")}, **u)
    s = o.of("*INITIAL_STRESS_TSHELL")[0] if o else []
    check("응력은 단위를 바꾼다(GPa → MPa) · 자리와 소성 변형률은 그대로", rc == 0 and [float(x) for x in cells(s[1])] == [-0.5, 100, 20, 0, 5, 0, 0, 0.001] and [float(x) for x in cells(s[2])][:2] == [0.5, -100], (s, log))
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": solid_frag(mat=["*MAT_ELASTIC", c10(1, "8.9e-6", "120.", "0.34")], extra=["*INITIAL_STRESS_SOLID", c10(1, 1), c10(0.1, 0.0, 0.0, 0.02, 0.0, 0.0, 0.0)])}, angle=90, **u)
    s = o.of("*INITIAL_STRESS_SOLID")[0] if o else []
    check("솔리드의 응력 — 돌리면서 단위도", rc == 0 and [float(x) for x in cells(s[1])[:4]] == [0, 100, 0, -20], (s, log))
    # 비우는 두께 셸 파트의 초기 응력은 함께 빠진다
    base = tshell(small)
    base = base[:1] + deck(tail=None)[1:] + ["*NODE"] + [nline(int(l[:8]) + 200, [float(l[8 + 16 * k:24 + 16 * k]) + (30 if k == 0 else 0) for k in range(3)]) for l in base[2:10]] + [
        "*ELEMENT_TSHELL", i8(1, 60, 201, 205, 206, 202, 204, 208, 207, 203), "*PART", "old board", c10(60, 3, 1), "*SECTION_TSHELL", c10(3, 1), ""] + small + ["*END"]
    rc, log, o, rep, d = run({"phone.k": base, "part.k": solid_frag()}, target_pid=60, at="[30, 0, 0]", pid_refs="warn")
    check("비운 두께 셸의 초기 응력 카드를 뺀다", rc == 0 and not o.of("*INITIAL_STRESS_TSHELL") and any(r["keyword"] == "*INITIAL_STRESS_TSHELL" and r["grade"] == "left" for r in rep["references"]), log)


def second_edition(after, old=None, new=None, base=None, edit=None, **cfg):
    """old 를 자리표시 파트에 넣고 after(산출) 이 준 카드를 덧붙인 덱에서 새 판 new 로 간다"""
    old = old or titled(["die", "mold"])
    rc, log, o, rep, d = run({"phone.k": base or deck(), "part.k": old})
    L = o.raw.splitlines()
    L = L[:L.index("*END")] + list(after(o) if after else []) + ["*END"]
    drop = ["target_pid"] + [k for k in ("at",) if k not in cfg]
    return run({"phone.k": edit(L) if edit else L, "part_r2.k": new or old}, drop=tuple(drop), **dict(dict(target_fragment="part.k", fragment="part_r2.k"), **cfg))


def part_m():
    print("── M. 새 판으로 갈 때 끊기던 자리")
    def stops(name, after, words, **kv):
        rc, log, o, rep, d = second_edition(after, **kv)
        miss = [w for w in ([words] if isinstance(words, str) else words) if w not in log]
        check(name, rc == 1 and not wrote(d) and not miss, "rc=%d 쓴 것=%s 빠진 말=%s\n%s" % (rc, wrote(d), miss, log))
    amp = lambda t="amp", y=1: ["*DEFINE_CURVE_TITLE", t, c10(7), "%20s%20s" % (0, 0), "%20s%20s" % (1, y)]

    # 1. 새 판에 없는 이름의 세트(TOP 21 · BASE 30)를 조각 밖의 카드가 쓴다 — 어느 카드든 말하고 멈춘다
    new = titled(["die", "mold"], tops=("UPPER",))
    new[new.index("BASE")] = "FLOOR"
    outside = {
        "BOUNDARY_FLUX_SET": [c10(21), c10(0, 5.0, 5.0, 5.0, 5.0)], "BOUNDARY_CONVECTION_SET": [c10(21), c10(0, 5.0, 0, 25.0)], "BOUNDARY_RADIATION_SET": [c10(21, 1), c10(0, 5.0, 0, 25.0)],
        "BOUNDARY_TEMPERATURE_SET": [c10(30, 0, 25.0)], "INITIAL_TEMPERATURE_SET": [c10(30, 25.0)], "LOAD_SEGMENT_SET": [c10(21, 1, 1.0)], "LOAD_NODE_SET": [c10(30, 3, 1, 1.0)],
        "LOAD_THERMAL_VARIABLE": [c10(30), c10(1.0, 25.0, 1)], "LOAD_THERMAL_CONSTANT": [c10(30), c10(25.0, 0.0)], "BOUNDARY_SPC_SET": [c10(30, 0, 1, 1, 1)],
        "BOUNDARY_PRESCRIBED_MOTION_SET": [c10(30, 3, 0, 1)], "INITIAL_VELOCITY": [c10(30), c10(0.0, 0.0, -5.0)], "INITIAL_VELOCITY_GENERATION": [c10(30, 3, 0.0, 0.0, 0.0, -5.0), c10(0, 0, 0)],
        "CONSTRAINED_NODAL_RIGID_BODY": [c10(800, 0, 30)], "CONSTRAINED_EXTRA_NODES_SET": [c10(1, 30)], "DATABASE_CROSS_SECTION_SET": [c10(30, 50)], "DATABASE_HISTORY_NODE_SET": [c10(30)],
        "DATABASE_NODAL_FORCE_GROUP": [c10(30, 0)], "SET_NODE_ADD": [c10(300), c10(30)], "SENSOR_DEFINE_NODE_SET": [c10(3, 30, 1, 0, "X")], "RIGIDWALL_PLANAR": [c10(30, 0, 0), c10(0, 0, 0, 0, 0, 1, 0.1)],
        "CONSTRAINED_INTERPOLATION": [c10(5, 1, 123456, 0, 1), c10(30, 123, 1.0)], "AIRBAG_SIMPLE_PRESSURE_VOLUME": [c10(21, 0), c10(1.0, 1.0)], "CONTACT_AUTOMATIC_NODES_TO_SURFACE": [c10(30, 1, 4, 3), c10(0.1), c10(1.0, 1.0)],
        "CONSTRAINED_NODE_SET": [c10(30, 4)], "CONSTRAINED_TIED_NODES_FAILURE": [c10(30, 0.1)]}
    silent = []
    for k, rows in outside.items():
        rc, log, o, rep, d = second_edition(lambda o: ["*" + k] + rows, new=new)
        if rc != 1 or wrote(d) or "*%s (left)" % k not in log or ("UPPER" if "21" in cells(rows[0]) else "FLOOR") not in log:
            silent.append(k)
    check("없어진 세트를 쓰는 조각 밖의 카드 %d 가지 — 모두 이름을 대고 멈춘다" % len(outside), not silent, silent)
    kept = []
    for k, rows in outside.items():
        rc, log, o, rep, d = second_edition(lambda o: ["*" + k] + rows)
        if rc != 0 or "\n".join(["*" + k] + rows) not in o.raw:
            kept.append((k, log[-300:]))
    check("이름이 같으면 같은 카드가 모두 손대지 않은 채 이어진다", not kept, kept)

    # 재질 · 섹션 · 곡선 · 모래시계 · 열 재질을 조각 밖에서 쓴다
    N9, E9 = box(9001, 9001, 900, (30, 0, 0), (34, 4, 2))
    bracket = lambda *v: ["*NODE"] + N9 + ["*ELEMENT_SOLID"] + E9 + ["*PART", "my bracket", c10(900, *v)]
    rc, log, o, rep, d = second_edition(lambda o: bracket(2, 3))
    check("조각의 섹션 · 재질을 쓰는 파트 — 이름이 같으면 이어진다", rc == 0 and [cells(b[1])[1:3] for b in o.of("*PART") if b[0] == "my bracket"] == [["2", "3"]] and cells(o.of("*MAT_ELASTIC_TITLE")[0][1])[0] == "3", log)
    steel = titled(["die", "mold"])
    steel[steel.index("copper")] = "steel"
    stops("조각의 재질을 쓰는데 새 판에는 그 이름이 없다", lambda o: bracket(2, 3), ["*PART (left)", "재질 3(copper)", "(steel)"], new=steel)
    stops("조각의 곡선을 쓰는데 새 판에는 없다", lambda o: ["*LOAD_NODE_SET", c10(50, 3, 7, 1.0)], ["*LOAD_NODE_SET (left)", "곡선 7(amp)"], old=titled(["die"], extra=amp()), new=titled(["die"]))
    stops("이름이 다른 곡선에 조용히 붙지 않는다", lambda o: ["*LOAD_NODE_SET", c10(50, 3, 7, 1.0)], ["곡선 7(amp)", "k of T"], old=titled(["die"], extra=amp()), new=titled(["die"], extra=amp("k of T", 400)))
    rc, log, o, rep, d = second_edition(lambda o: ["*LOAD_NODE_SET", c10(50, 3, 7, 1.0)], old=titled(["die"], extra=amp()), new=titled(["die"], extra=amp("amp", 5)))
    check("이름이 같은 곡선 — 번호는 그대로, 값은 새 판", rc == 0 and [cells(b[1])[0] for b in o.of("*DEFINE_CURVE_TITLE")] == ["7"] and o.of("*DEFINE_CURVE_TITLE")[0][3].split() == ["1", "5"], log)
    def hot():
        L = titled(["die"], extra=["*HOURGLASS", c10(5, 4, 0.05), "*MAT_THERMAL_ISOTROPIC", c10(6, "8.9e-9"), c10("3.8e8", "400.")])
        L[L.index("die") + 1] = c10(1, 1, 1, 0, 5, 0, 0, 6)
        return L
    rc, log, o, rep, d = second_edition(lambda o: bracket(1, 1, 0, 5, 0, 0, 6), old=hot())
    check("모래시계 · 열 재질은 이름이 없어 이을 수 없다 — 있는 번호를 대고 멈춘다", rc == 1 and "모래시계 5" in log and "열 재질 6" in log and "38000000" not in log, log)

    # 2. 파트마다 따로 적은 줄 · 카드 — 새로 생긴 파트에도 한 번씩
    base = deck(contact=False)
    i = base.index("*INITIAL_VELOCITY_GENERATION")
    del base[i:i + 3]
    vel = lambda p, v=-1000.0: [c10(p, 2, 0.0, 0.0, 0.0, v), c10(0, 0, 0)]
    apart = lambda o: ["*INITIAL_VELOCITY_GENERATION"] + vel(41) + ["*INITIAL_VELOCITY_GENERATION"] + vel(42) + [DAMP, c10(41, 0.1), DAMP, c10(42, 0.1), "*SET_PART_GENERAL", c10(95), "%-10s" % "PART" + c10(41), "%-10s" % "PART" + c10(42)]
    three = titled(["die", "mold", "ball"])
    rc, log, o, rep, d = second_edition(apart, base=base, new=three)
    check("카드를 나눠 적은 덱 — rc 0", rc == 0, log)
    if o:
        ball = {p["title"]: p["pid"] for p in rep["new_parts"]}["ball"]
        sets = {int(cells(b[1])[0]): sorted(int(x) for x in cells(b[2]) if x) for b in o.of("*SET_PART_LIST_TITLE")}
        moving = sorted(p for b in o.of("*INITIAL_VELOCITY_GENERATION") for p in ([int(cells(b[0])[0])] if cells(b[0])[1] == "2" else sets[int(cells(b[0])[0])]))
        check("초기 속도 — 파트마다 정확히 한 번", moving == sorted([41, 42, ball]), (moving, o.of("*INITIAL_VELOCITY_GENERATION")))
        check("감쇠 — 파트마다 한 줄", sorted(int(cells(l)[0]) for b in o.of(DAMP) for l in b) == sorted([41, 42, ball]), o.of(DAMP))
        check("*SET_PART_GENERAL 의 PART 줄에도", sorted(int(x) for b in o.of("*SET_PART_GENERAL") for l in b[1:] for x in cells(l)[1:] if x) == sorted([41, 42, ball]), o.of("*SET_PART_GENERAL"))

    # 3. 파트 하나짜리 조각 — 그 파트를 고른 자리에 새 파트를 조용히 넣지 않고 말한다
    tie = lambda p, n=90: ["*CONTACT_TIED_SURFACE_TO_SURFACE_ID", "%10d%s" % (n, "die to plate"), c10(p, 1, 3, 3), c10(0.1), c10(1.0, 1.0)]
    rc, log, o, rep, d = second_edition(lambda o: tie(41), base=base, old=titled(["die"]), new=titled(["die", "ball"]))
    check("파트 하나짜리 조각의 접촉은 그 파트로 남고, 새 파트가 빠진 자리를 말한다", rc == 0 and cells(o.of("*CONTACT_TIED_SURFACE_TO_SURFACE_ID")[0][1])[:4] == ["41", "1", "3", "3"] and "들어가지 않은 자리" in log and "*CONTACT_TIED_SURFACE_TO_SURFACE_ID" in log.split("들어가지 않은 자리")[1], log)
    rc, log, o, rep, d = second_edition(lambda o: tie(41), base=base, old=titled(["die"]), new=titled(["body"]))
    check("파트 하나 → 하나면 이름이 달라도 같은 자리의 파트다", rc == 0 and rep["new_parts"][0]["pid"] == 41 and o.of("*PART")[-1][0] == "body", log)

    # 4. 이름이 겹치는 파트의 수가 달라졌는데 값이 다른 줄이 있다 — 고르지 않고 멈춘다
    twin = lambda n: titled(["ball"] * n)
    split = lambda o: ["*INITIAL_VELOCITY_GENERATION"] + vel(41) + vel(42, -500.0)
    stops("이름이 겹치는 파트 2 → 3, 속도가 다르다", split, ["*INITIAL_VELOCITY_GENERATION (left)", "수가 달라졌는데"], base=base, old=twin(2), new=twin(3))
    stops("이름이 겹치는 파트 2 → 1", split, "*INITIAL_VELOCITY_GENERATION (left)", base=base, old=twin(2), new=twin(1))
    rc, log, o, rep, d = second_edition(split, base=base, old=twin(2))
    check("수가 같으면 번호 순서대로 잇는다", rc == 0 and [cells(l)[0] for l in o.of("*INITIAL_VELOCITY_GENERATION")[0][::2]] == ["41", "42"], log)

    # 5. 넣은 뒤에 돌려진 조각 — 상자가 그대로여도 알아본다
    def spun(L):                                          # 조각의 절점을 (6, 4) 둘레로 반 바퀴
        out, on = [], False
        for l in L:
            on = "(시작)" in l or (on and "(끝)" not in l)
            if on and len(l) == 56 and l[:8].strip().isdigit():
                p = [float(l[8 + 16 * k:24 + 16 * k]) for k in range(3)]
                l = nline(int(l[:8]), (12 - p[0], 8 - p[1], p[2]))
            out.append(l)
        return out
    stops("반 바퀴 돌려진 조각 — 지난번 자리를 쓰지 않는다", None, ["돌려졌거나", "angle: 0"], edit=spun)
    stops("align 만 적어도 각도를 묻는다", None, ["돌려졌거나", "angle"], edit=spun, align="bottom")
    rc, log, o, rep, d = second_edition(None, edit=spun, align="bottom", angle=180)
    check("자리와 각도를 함께 적으면 간다", rc == 0, log)
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": titled(["die"])}, axis="[1, 0, 0]", angle=90)
    rc, log, o, rep, d = run({"phone.k": o.raw.splitlines(), "part_r2.k": titled(["die"])}, drop=("target_pid", "at"), target_fragment="part.k", fragment="part_r2.k", angle=90)
    check("angle 만 적으면 지난번 축 둘레다 — 그렇게 말한다", rc == 0 and rep["placement"]["axis"] == [1, 0, 0] and "축 (1, 0, 0)" in log, log)

    # 6. 이름에 빈칸이 있는 파트 이력
    rc, log, o, rep, d = run({"phone.k": deck(["*DATABASE_HISTORY_PART_ID", c10(1) + "base plate", c10(40) + "holder top"]), "part.k": titled(["die", "mold"])})
    check("*DATABASE_HISTORY_PART_ID — 이름의 낱말을 번호로 읽지 않는다", rc == 0 and o.of("*DATABASE_HISTORY_PART_ID") == [[c10(1) + "base plate", c10(41) + "holder top", c10(42) + "holder top"]], (o and o.of("*DATABASE_HISTORY_PART_ID"), log))

    # 7. 표시 줄 사이에 사람이 넣은 카드 — 함께 지우지 않고 멈춘다
    def between(cards):
        def e(L):
            k = [i for i, l in enumerate(L) if l == "*SET_SEGMENT_TITLE"][0]
            return L[:k] + cards + L[k:]
        return e
    stops("표시 줄 사이에 넣은 접촉", None, ["*CONTACT_TIED_SURFACE_TO_SURFACE_ID", "표시 줄 사이", "아래로 옮기고"], edit=between(tie(41)))
    stops("표시 줄 사이에 넣은 파트", None, ["*PART", "표시 줄 사이"], edit=between(bracket(1, 1)))

    # 8. 넣은 뒤 요소의 파트를 바꾼 덱 — 거절 글이 시키는 길이 정말 된다
    move = lambda L: [l.replace(i8(103, 42), i8(103, 1), 1) if l.startswith(i8(103, 42)) else l for l in L]
    stops("요소의 파트를 바꾼 덱", None, ["요소의 파트를 바꾼", "target_pids"], edit=move)
    rc, log, o, rep, d = run({"phone.k": move(run({"phone.k": deck(), "part.k": titled(["die", "mold"])})[2].raw.splitlines()), "part_r2.k": titled(["die", "mold"])}, drop=("target_pid",), target_pids="[41, 42]", fragment="part_r2.k", pid_refs="warn")
    check("target_pids 로 고른 파트만 비우면 간다 — 파트를 바꾼 요소는 남는다", rc == 0 and ("*ELEMENT_SOLID", 103) in o.elems and len(rep["new_parts"]) == 2, log)

    # 9. 판을 거듭해도 옮긴 기록이 덱에 쌓이지 않는다
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": titled(["die", "mold"])})
    for n in range(3):
        rc, log, o, rep, d = run({"phone.k": o.raw.splitlines(), "part.k": titled(["die", "mold"])}, drop=("target_pid", "at"), target_fragment="part.k")
    check("같은 판으로 세 번 — 번호 · 파트 수 · 표시 줄이 그대로", rc == 0 and [p["pid"] for p in rep["new_parts"]] == [41, 42] and o.raw.count("place_fragment-record") == 1 and "KOOREMAPPER-PIDREF" not in o.raw and len(o.nodes) == 28, (log, o and o.raw[:600]))


def part_n():
    print("── N. 번호를 물려받는 규칙")
    bare = deck(contact=False)
    amp = lambda t="amp", i=7: ["*DEFINE_CURVE_TITLE", t, c10(i), "%20s%20s" % (0, 0), "%20s%20s" % (1, 1)]
    tie = lambda a, b, ta, tb, n=90: ["*CONTACT_TIED_SURFACE_TO_SURFACE_ID", "%10d%s" % (n, "tie"), c10(a, b, ta, tb), c10(0.1), c10(1.0, 1.0)]
    contact = lambda o, t="*CONTACT_TIED_SURFACE_TO_SURFACE_ID": [int(x or 0) for x in cells(o.of(t)[0][1])[:4]]
    ids = lambda o, kw: {b[0]: int(cells(b[1])[0]) for b in o.of(kw)}
    warned = lambda log, *w: any("[WARN]" in l and all(x in l for x in w) for l in log.splitlines())
    pids = lambda rep: {p["title"]: p["pid"] for p in rep["new_parts"]}

    def stops(name, after, words, **kv):
        rc, log, o, rep, d = second_edition(after, **kv)
        miss = [w for w in ([words] if isinstance(words, str) else words) if w not in log]
        check(name, rc == 1 and not wrote(d) and not miss, "rc=%d 쓴 것=%s 빠진 말=%s\n%s" % (rc, wrote(d), miss, log))

    # 1. 멈추면서 알려 준 번호로 고치면 그 번호가 맞아야 한다
    upper = titled(["die", "mold"], tops=("UPPER",))
    rc, log, o, rep, d = second_edition(lambda o: tie(21, 1, 0, 3), base=bare, new=upper)
    told = sorted({l.split("(UPPER)")[0].split()[-1] for l in log.splitlines() if "(UPPER)" in l})
    check("이름이 바뀐 세트 — 새 번호를 알려 주며 멈춘다", rc == 1 and len(told) == 1 and told[0].isdigit(), log)
    check("오류 줄 하나만 보아도 어느 카드인지 안다", any("[ERROR]" in l and "*CONTACT_TIED" in l and "(UPPER)" in l for l in log.splitlines()), log)
    if told:
        rc, log, o, rep, d = second_edition(lambda o: tie(told[0], 1, 0, 3), base=bare, new=upper)
        check("알려 준 번호로 고치면 그 세트에 걸린다", rc == 0 and contact(o)[0] == ids(o, "*SET_SEGMENT_TITLE")["UPPER"] == int(told[0]), log)
        check("입력 덱에 없던 번호가 새 조각에 걸리는 것을 말한다", warned(log, "세그먼트 세트 %s(UPPER)" % told[0], "아무것도 가리키지 않던"), log)

    # 2. 파트마다 적은 강체 · 이동 · 질량 카드 — 새로 생긴 파트는 거기 없다고 말한다
    three = titled(["die", "mold", "ball"])
    each = {
        "*PART_MOVE": ["%8d%16.4f%16.4f%16.4f" % (p, 0, 0, 0.5) for p in (41, 42)], "*DEFORMABLE_TO_RIGID": [c10(41), c10(42)], "*CONSTRAINED_RIGID_BODIES": [c10(1, 41), c10(1, 42)],
        "*BOUNDARY_PRESCRIBED_MOTION_RIGID": [c10(41, 3, 0, 1, 1.0), c10(42, 3, 0, 1, 1.0)], "*ELEMENT_MASS_PART": [i8(41) + "%16s" % "1.0e-6", i8(42) + "%16s" % "1.0e-6"],
        "*MAT_ADD_THERMAL_EXPANSION": [c10(41, 0, "1.7e-5"), c10(42, 0, "1.7e-5")], "*INITIAL_VELOCITY_RIGID_BODY": [c10(41, 0, 0, -5.0), c10(42, 0, 0, -5.0)]}
    quiet = []
    for k, rows in each.items():
        rc, log, o, rep, d = second_edition(lambda o: [k] + rows, base=bare, new=three)
        if rc != 0 or not warned(log, "들어가지 않은 자리", k) or "\n".join([k] + rows) not in o.raw:
            quiet.append((k, rc, log[-300:]))
    check("파트마다 적은 카드 %d 가지 — 새 파트가 빠졌다고 말한다" % len(each), not quiet, quiet)
    rc, log, o, rep, d = second_edition(lambda o: tie(50, 1, 2, 3), base=bare, new=three)
    check("모두를 담은 세트에 거는 접촉은 빠졌다고 하지 않는다", rc == 0 and "들어가지 않은" not in log, log)

    # 3. 조각 밖의 카드가 쓰는 세트 · 곡선 — 칸이 아니라 카드로 찾던 것. 매개변수로 적은 번호도 읽는다
    smd = ["*SET_PART_LIST_TITLE", "SMD", c10(77), c10(1)]
    solids = ["*SET_SOLID_TITLE", "ELS", c10(78), c10(1, 2)]
    gone = titled(["die", "mold"], tops=("UPPER",))
    gone[gone.index("BASE")] = "FLOOR"
    val = lambda n, v: ["*PARAMETER", "I %-8s%10d" % (n, v)]
    uses = {
        "DATABASE_BINARY_D3PART": [c10("1e-5", 0, 0, 0, 77)], "DATABASE_BINARY_D3PLOT": [c10("1e-5", 0, 0, 0, 77)], "DATABASE_BINARY_D3PART LCDT": [c10("1e-5", 7)], "DATABASE_EXTENT_SSSTAT": [c10(77)],
        "CONTROL_SOLID": [c10(0, 0, 0, 0, 77)], "CONTROL_TIMESTEP": [c10(0, 0.9, 0, 0, "-1e-7"), c10(0, 0, -77)], "CONTROL_TIMESTEP DT2MSLC": [c10(0, 0.9, 0, 0, "-1e-7"), c10(0, 7, 0)],
        "CONTROL_DYNAMIC_RELAXATION": [c10(250, 0.001, 0.995, 0, 0, 0, 0, 3), c10(77)], "CONTROL_SHELL": [c10(20, 0, 0, 1), c10(0), c10(0, 77)], "PART_MOVE": ["%8d%16.4f%16.4f%16.4f%8d%8d" % (77, 0, 0, 0.5, 0, 1)],
        "PART_MOVE I10": ["*PART_MOVE %", "%10d%16.4f%16.4f%16.4f%10d%10d" % (77, 0, 0, 0.5, 0, 1)], "PART_MOVE LONG": ["*PART_MOVE +", "%20d%20.4f%20.4f%20.4f%20d%20d" % (77, 0, 0, 0.5, 0, 1)],
        "LOAD_BODY_GENERALIZED_SET_PART": [c10(77, 0, 1, 0), c10(0, 0, 0, 1.0)], "LOAD_BODY_GENERALIZED_SET_NODE": [c10(30, 0, 1, 0), c10(0, 0, 0, 1.0)],
        "INITIAL_STRESS_SOLID_SET": [c10(78, 1), c10(1, 1, 1, 0, 0, 0, 0)], "BOUNDARY_PRESCRIBED_MOTION_SET_SEGMENT": [c10(21, 3, 0, 1)], "LOAD_SEGMENT_SET_NONUNIFORM": [c10(21, 1, 1.0), c10(0)],
        "DEFORMABLE_TO_RIGID": [c10(77, 0, "PSET")], "LOAD_GRAVITY_PART_SET": [c10(77, 3, 1, 9810.0)], "SET_PART_ADD": [c10(500), c10(50, 77)],
        "MAT_024": [c10(300, "7.8e-9", "2e5", 0.3, 200.0), c10(0, 0, 7, 0), c10(0), c10(0)], "DEFINE_TABLE_2D": [c10(400), "%20s%20s" % (0.0, 7), "%20s%20s" % (100.0, 7)],
        "CONTACT_AUTOMATIC_SINGLE_SURFACE": [c10(50, 0, 2, 0), c10(2.0, 7), c10(1.0, 1.0)], "CONTACT_AUTOMATIC_SINGLE_SURFACE BT": [c10(50, 0, 2, 0), c10(0.1, 0, 0, 0, 0, 0, 7, -9999), c10(1.0, 1.0)],
        "LOAD_SEGMENT_SET &top": val("top", 21) + ["*LOAD_SEGMENT_SET", c10("&top", 1, 1.0)], "BOUNDARY_SPC_SET &bas": val("bas", 30) + ["*BOUNDARY_SPC_SET", c10("&bas", 0, 1, 1, 1)],
        "LOAD_NODE_SET &lc": val("lc", 7) + ["*LOAD_NODE_SET", c10(501, 3, "&lc", 1.0), "*SET_NODE_LIST", c10(501), c10(1, 2)],
        "BOUNDARY_SPC_SET ,&bas": val("bas", 30) + ["*BOUNDARY_SPC_SET", "&bas,0,1,1,1"]}
    quiet = []
    for k, rows in uses.items():
        kw = "*" + k.split()[0]
        rc, log, o, rep, d = second_edition(lambda o: rows if rows[0][0] == "*" else [kw] + rows, base=bare, old=titled(["die", "mold"], extra=amp() + smd + solids), new=gone)
        if rc != 1 or wrote(d) or kw + " (left)" not in log or "새 판에 같은 이름의 것이 없습니다" not in log:
            quiet.append((k, rc, log[-300:]))
    check("없어진 세트 · 곡선을 쓰는 카드 %d 가지 — 이름을 대고 멈춘다" % len(uses), not quiet, quiet)

    # 4. 이름은 같지만 종류가 바뀐 섹션 · 재질
    n9, e9 = box(9001, 9001, 900, (30, 0, 0), (34, 4, 2))
    bracket = lambda mid: ["*NODE"] + n9 + ["*ELEMENT_SOLID"] + e9 + ["*PART", "my bracket", c10(900, 1, mid)]
    jig = ["*MAT_RIGID_TITLE", "copper", c10(1, "7.8e-9", "210000.", "0.3"), c10(0), c10(0)]
    hard = solid_frag(mat=jig, title="die")
    soft = solid_frag(title="die")
    soft[soft.index("*MAT_ELASTIC_TITLE") + 1:soft.index("*MAT_ELASTIC_TITLE") + 2] = ["copper"]
    stops("강체 재질이 변형체로 — 그 재질을 쓰는 조각 밖의 파트", lambda o: bracket(3), ["*PART (left)", "종류가 다릅니다(*MAT_RIGID → *MAT_ELASTIC"], base=bare, old=hard, new=soft)
    stops("강체 파트가 변형체로 — 강체에만 쓰는 카드", lambda o: ["*BOUNDARY_PRESCRIBED_MOTION_RIGID", c10(41, 3, 0, 1, 1.0)], ["*BOUNDARY_PRESCRIBED_MOTION_RIGID (left)", "강체가 아닙니다"], base=bare, old=hard, new=soft)
    rc, log, o, rep, d = second_edition(lambda o: ["*BOUNDARY_PRESCRIBED_MOTION_RIGID", c10(41, 3, 0, 1, 1.0)] + bracket(3), base=bare, old=hard)
    check("강체 그대로면 둘 다 이어진다", rc == 0 and rep["kept_ids"]["material"] == {"1": 3}, log)

    # 5. 물려받은 파트의 열팽창은 하나만 — LONG=Y 의 칸 폭 · 인클루드
    warm = lambda L: L[:-1] + ["*MAT_ADD_THERMAL_EXPANSION", c10(1, 0, "9.9e-5"), "*END"]
    files = {"phone.k": deck(contact=False), "part.k": titled(["die"])}
    rc, log, o, rep, d = run(files)
    L = o.raw.splitlines()
    mte = ["*KEYWORD", "*MAT_ADD_THERMAL_EXPANSION", c10(41, 0, "1.7e-5"), "*END"]
    go2 = dict(drop=("target_pid", "at"), target_fragment="part.k", fragment="part_r2.k")
    inc = {"phone.k": L[:-1] + ["*INCLUDE", "heat.k", "*END"], "heat.k": mte, "part_r2.k": warm(titled(["die"]))}
    refused("인클루드가 준 열팽창과 새 조각의 열팽창이 겹친다", inc, ["heat.k", "*MAT_ADD_THERMAL_EXPANSION (left)"], **go2)
    c20 = lambda *v: "".join("%20s" % x for x in v)
    long_deck = ["*KEYWORD LONG=Y", "*NODE"] + ["%20d%20.6f%20.6f%20.6f" % ((n,) + p) for n, p in enumerate([(0, 0, 0), (4, 0, 0), (4, 4, 0), (0, 4, 0), (0, 0, 2), (4, 0, 2), (4, 4, 2), (0, 4, 2)], 101)] + \
        ["*ELEMENT_SOLID", c20(101, 40), c20(101, 102, 103, 104, 105, 106, 107, 108), "*PART", "holder", c20(40, 1, 2), "*SECTION_SOLID", c20(1, 1), "*MAT_ELASTIC", c20(2, "7.8e-9", "200000.", "0.3"), "*END"]
    rc, log, o, rep, d = run({"phone.k": long_deck, "part.k": titled(["die"])}, iw=20, cw=20)
    check("LONG=Y 덱에 넣는다", rc == 0, log)
    if o:
        L = o.raw.splitlines()
        L = L[:L.index("*END")] + ["*MAT_ADD_THERMAL_EXPANSION", c20(pids(rep)["die"], 0, "1.7e-5"), "*END"]
        rc, log, o, rep, d = run({"phone.k": L, "part_r2.k": warm(titled(["die"]))}, iw=20, cw=20, **go2)
        check("LONG=Y — 새 조각의 열팽창 하나만 남는다", rc == 0 and "1.7e-5" not in o.raw and len(o.of("*MAT_ADD_THERMAL_EXPANSION")) == 1, log)

    # 6. 접촉 번호도 제목으로 물려받는다 — 힘 센서 · 마모가 접촉 번호를 적는다
    own = lambda t="die-mold": titled(["die", "mold"], extra=["*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID", "%10d%s" % (3, t), c10(1, 2, 3, 3), c10(0.1), c10(1.0, 1.0)])
    sensor = lambda o: ["*SENSOR_DEFINE_FORCE", c10(5, "CONTACT", ids(o, "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID") and int(o.of("*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID")[0][0][:10]), "X")]
    rc, log, o, rep, d = second_edition(sensor, base=bare, old=own())
    check("같은 제목의 접촉은 번호를 물려받는다", rc == 0 and rep["kept_ids"]["contact"] == {"3": 3} and int(o.of("*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID")[0][0][:10]) == 3, log)
    stops("그 접촉의 제목이 바뀌면 멈춘다", sensor, ["*SENSOR_DEFINE_FORCE (left)", "접촉 3(die-mold)"], base=bare, old=own(), new=own("die to mold"))

    # 7. 파트가 하나로 줄었다가 다시 늘어도 이 op 이 지은 「새 파트 모두」 세트에는 모두 들어간다
    step = lambda phone, frag, name, was: run({"phone.k": phone, name: frag}, drop=("target_pid", "at"), target_fragment=was, fragment=name)
    rc, log, o, rep, d = run({"phone.k": bare, "part.k": titled(["die", "mold"])})
    rc, log, o, rep, d = step(o.raw.splitlines(), titled(["die"]), "one.k", "part.k")
    rc, log, o, rep, d = step(o.raw.splitlines(), titled(["die", "mold"]), "two.k", "one.k")
    have = {b[0]: sorted(int(x) for x in cells(b[2]) if x) for b in o.of("*SET_PART_LIST_TITLE")}
    check("둘 → 하나 → 둘 — 초기 속도의 세트에 돌아온 파트가 든다", have.get("KooRemapper place_fragment parts") == sorted(pids(rep).values()) and len(pids(rep)) == 2 and "들어가지 않은" not in log, (have, log))

    # 8. 번호 범위 세트가 새로 생긴 파트의 번호를 담으면 그렇게 말한다(빠졌다고 하지 않는다)
    rc, log, o, rep, d = second_edition(lambda o: ["*SET_PART_LIST_GENERATE", c10(91), c10(10, 41)], base=bare, new=titled(["die", "mold", "ball"], pid0=20))
    check("범위가 새 파트를 담는다", rc == 0 and pids(rep)["ball"] == 22 and "번호 범위가 새로 생긴 파트 22 도 담습니다" in log and "들어가지 않은" not in log, log)

    # 9. 세트 번호는 종류마다 따로다 — *SET_NODE 1 과 *SET_SEGMENT 1 을 함께 쓰는 앱
    def apart(tops):
        L = titled(["die"], tops=("TOP",))
        i = L.index("*SET_SEGMENT_TITLE")
        L[i:i + 4] = [x for n, t in enumerate(tops) for x in ("*SET_SEGMENT_TITLE", t, c10(n + 1), c10(3, 4, 8, 7))]
        L[L.index("BASE") + 1] = c10(1)
        return L
    hold = lambda o: tie(ids(o, "*SET_SEGMENT_TITLE")["TOP"], 1, 0, 3) + ["*BOUNDARY_SPC_SET", c10(ids(o, "*SET_NODE_LIST_TITLE")["BASE"], 0, 1, 1, 1)]
    rc, log, o, rep, d = second_edition(hold, base=bare, old=apart(["TOP"]), new=apart(["SIDE", "TOP"]))
    check("종류가 다른 세트가 번호를 나눠 써도 이름대로 이어진다", rc == 0 and contact(o)[0] == ids(o, "*SET_SEGMENT_TITLE")["TOP"] != ids(o, "*SET_SEGMENT_TITLE")["SIDE"]
          and int(cells(o.of("*BOUNDARY_SPC_SET")[0][0])[0]) == ids(o, "*SET_NODE_LIST_TITLE")["BASE"] and set(rep["kept_ids"]) >= {"segment_set", "node_set"}, log)
    refused("조각 안에서도 종류로 본다 — 세그먼트 세트가 없는 접촉", {"phone.k": deck(), "part.k": solid_frag(extra=["*SET_NODE_LIST", c10(6), c10(1, 2), "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE", c10(6, 6, 0, 0), c10(0.1), c10(1.0)])}, "세그먼트 세트 6")

    # 10. 번호가 아닌 칸 — 층의 이름표(PLYID) · 표의 값
    plies = ["*NODE"] + [nline(n, p) for n, p in ((9001, (30, 0, 0)), (9002, (34, 0, 0)), (9003, (34, 4, 0)), (9004, (30, 4, 0)))] + ["*ELEMENT_SHELL", i8(9001, 900, 9001, 9002, 9003, 9004),
             "*PART_COMPOSITE_LONG", "laminate", c10(900, 16)] + [c10(1, 0.1, 0.0, 0, k) for k in (1, 2, 3)]
    other = titled(["die", "mold"])
    other[other.index("copper")] = "steel"
    rc, log, o, rep, d = second_edition(lambda o: plies, base=bare, new=other)
    check("층의 이름표 3 을 없어진 재질 3 으로 보지 않는다", rc == 0, log)
    rc, log, o, rep, d = second_edition(lambda o: amp("mine", 300) + ["*DEFINE_TABLE_2D", c10(400), "%20s%20s" % ("1.0", 300), "%20s%20s" % ("7", 300)], base=bare, old=titled(["die"], extra=amp()), new=titled(["die"]))
    check("표의 값 7 을 없어진 곡선 7 로 보지 않는다", rc == 0, log)

    # 11. 칸 뜻을 모르는 재질이 든 조각 — 곡선 번호를 밀 수 없지만, 제 번호를 피할 까닭은 없다
    glue = titled(["die"], extra=amp() + ["*MAT_COHESIVE_TH_TITLE", "glue", c10(9, "1e-9", 0, 1, 0.1, 0.1, 7)])
    rc, log, o, rep, d = second_edition(None, base=bare, old=glue)
    check("칸 뜻을 모르는 재질이 든 조각도 같은 조각으로 갈린다", rc == 0 and [cells(b[1])[0] for b in o.of("*DEFINE_CURVE_TITLE")] == ["7"], log)
    stops("그 조각의 다른 이름 곡선이 우연히 같은 번호면 이어진 것이 아니다", lambda o: ["*LOAD_NODE_SET", c10(501, 3, 7, 1.0), "*SET_NODE_LIST", c10(501), c10(1, 2)], ["*LOAD_NODE_SET (left)", "곡선 7(amp)"],
          base=bare, old=glue, new=[x if x != "amp" else "k of T" for x in glue])

    # 12. 두 면이 같은 파트인 접촉
    rc, log, o, rep, d = second_edition(lambda o: tie(41, 41, 3, 3), base=bare)
    check("두 면이 같은 파트 — 물려받았으면 그대로 둔다", rc == 0 and contact(o) == [41, 41, 3, 3], log)

    # 13. 이름 견주기 — 대소문자 · 빈칸만 다르면 같은 이름. 하나도 안 맞으면 일부만 적은 자리를 넓히지 않는다. 손댄 카드는 말한다
    rc, log, o, rep, d = second_edition(lambda o: tie(41, 1, 3, 3), base=bare, new=titled(["Die ", "MOLD"], tops=("top",)))
    check("대소문자 · 빈칸만 다른 이름은 이어진다", rc == 0 and contact(o) == [41, 1, 3, 3] and rep["kept_ids"]["segment_set"] == {"21": 21}, log)
    rc, log, o, rep, d = second_edition(lambda o: tie(41, 1, 3, 3), base=bare, old=titled(["DIE", "die"]), new=titled(["die", "DIE"]))
    check("대소문자로 갈라 쓰는 조각은 적힌 대로", rc == 0 and contact(o)[0] == 41 and pids(rep)["DIE"] == 41, log)
    stops("이름이 하나도 안 맞는데 일부만 적은 자리", lambda o: tie(41, 1, 3, 3), ["*CONTACT_TIED_SURFACE_TO_SURFACE_ID (left)", "하나도 없습니다"], base=bare, new=titled(["body", "lid"]))
    rc, log, o, rep, d = second_edition(None, base=bare, edit=lambda L: [l.replace("120000.", "  9999.") for l in L])
    check("넣은 뒤 손댄 카드는 새 판으로 가면 없어진다고 말한다", rc == 0 and warned(log, "바뀌어 있었다(*MAT_ELASTIC_TITLE)"), log)
    rc, log, o, rep, d = second_edition(None, base=bare)
    check("손대지 않았으면 아무 말도 하지 않는다", rc == 0 and "[WARN]" not in log, log)


def part_o():
    print("── O. 정의 없이 적힌 번호 · 매개변수 · 인클루드의 폭")
    bare = deck(contact=False)
    pids = lambda rep: {p["title"]: p["pid"] for p in rep["new_parts"]}
    warned = lambda log, *w: any("[WARN]" in l and all(x in l for x in w) for l in log.splitlines())
    amp = lambda t="amp", i=7: ["*DEFINE_CURVE_TITLE", t, c10(i), "%20s%20s" % (0, 0), "%20s%20s" % (1, 1)]
    w20 = lambda *v: "".join("%20s" % x for x in v)

    # 1. 덱이 정의 없이 적은 번호 — 처음 넣을 때 새 조각이 그 번호를 갖지 않는다
    free = run({"phone.k": bare, "part.k": titled(["die", "mold"])})[2]
    first = {"n": min(n for n in free.nodes if n > 108), "e": min(e for k, e in free.elems if e > 101)}
    plain = {"세트": ["*SET_PART_LIST", c10(700), c10(1, 41)], "초기 속도": ["*INITIAL_VELOCITY_GENERATION", c10(41, 2, 0, 0, 0, -1.0), c10(0, 0, 0)], "감쇠": ["*DAMPING_PART_STIFFNESS", c10(41, 0.1)],
             "접촉": ["*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE", c10(1, 41, 3, 3), c10(0.1), c10(1.0, 1.0)], "규정 운동": ["*BOUNDARY_PRESCRIBED_MOTION_RIGID", c10(41, 3, 2, 9, 1.0)]}
    took = []
    for k, v in plain.items():
        rc, log, o, rep, d = run({"phone.k": bare[:-1] + v + ["*END"], "part.k": titled(["die", "mold"])})
        if rc != 0 or 41 in pids(rep).values():
            took.append((k, rc, log[-200:]))
    check("정의 없이 적힌 파트 번호 41 을 새 파트가 갖지 않는다(카드 %d 가지)" % len(plain), not took, took)
    took = []
    for k, v in {"구속": ["*BOUNDARY_SPC_NODE", c10(first["n"], 0, 1, 1, 1)], "세트": ["*SET_NODE_LIST", c10(700), c10(1, first["n"])], "출력": ["*DATABASE_HISTORY_NODE", c10(first["n"])]}.items():
        rc, log, o, rep, d = run({"phone.k": bare[:-1] + v + ["*END"], "part.k": titled(["die", "mold"])})
        if rc != 0 or first["n"] in o.nodes:
            took.append((k, rc, log[-200:]))
    check("정의 없이 적힌 절점 번호도 피한다", not took, took)
    rc, log, o, rep, d = run({"phone.k": bare[:-1] + ["*DATABASE_HISTORY_SOLID", c10(first["e"]), "*END"], "part.k": titled(["die", "mold"])})
    check("정의 없이 적힌 요소 번호도 피한다", rc == 0 and first["e"] not in {e for k, e in o.elems}, log)
    rc, log, o, rep, d = run({"phone.k": bare[:-1] + ["*SET_NODE_LIST", c10(700), c10(1, 99999999), "*END"], "part.k": titled(["die", "mold"])})
    check("멀리 있는 번호 하나가 새 번호를 칸 밖으로 밀지 않는다", rc == 0 and min(n for n in o.nodes if n > 108) == first["n"], log)

    # 2. 조각을 갈 때 — 새로 생긴 파트가 이미 적힌 번호를 갖게 되면 말한다(앞선 안내대로 고친 것일 수 있어 피하지는 않는다)
    rc, log, o, rep, d = second_edition(None, base=bare, new=titled(["die", "mold", "ball"]))
    ball = pids(rep)["ball"]
    rc, log, o, rep, d = second_edition(lambda o: ["*DAMPING_PART_STIFFNESS", c10(ball, 0.1)], base=bare, new=titled(["die", "mold", "ball"]))
    check("새로 생긴 파트에 걸리게 된 카드를 말한다", rc == 0 and pids(rep)["ball"] == ball and warned(log, "*DAMPING_PART_STIFFNESS → 파트 %d(ball)" % ball), log)

    # 3. 매개변수 — 실수로 적은 정수 · 식 · 정의마다 다른 값
    load = ["*LOAD_SEGMENT_SET", c10("&SID", 1, 1.0)]
    gone = titled(["die", "mold"], tops=("UPPER",))
    hold = lambda rows: second_edition(lambda o: rows + load, base=bare, new=gone)
    for name, rows in (("700. 꼴", ["*PARAMETER", "RSID             21."]), ("정수를 적은 식", ["*PARAMETER_EXPRESSION", "ISID      21"])):
        rc, log, o, rep, d = hold(rows)
        check("매개변수(%s)로 적은 세트를 읽는다" % name, rc == 1 and "*LOAD_SEGMENT_SET" in log and "21(TOP)" in log, log)
    for name, rows, word in (("식", ["*PARAMETER", "IBASE             20", "*PARAMETER_EXPRESSION", "ISID      BASE+1"], "식으로 적혀"),
                             ("겹친 정의", ["*PARAMETER_MUTABLE", "ISID               5", "*PARAMETER_MUTABLE", "ISID              21"], "5 · 21")):
        rc, log, o, rep, d = hold(rows)
        said = [r for r in rep["references"] if r["grade"] == "maybe" and "*LOAD_SEGMENT_SET" in r["keyword"]] if rep else []
        check("값을 단정하지 못하는 매개변수(%s)를 말한다" % name, rc == 0 and len(said) == 1 and "&SID" in said[0]["note"] and word in said[0]["note"], log)
    rc, log, o, rep, d = second_edition(lambda o: ["*PARAMETER_EXPRESSION", "RVZ       -1.0*3", "*INITIAL_VELOCITY_GENERATION", c10(1, 2, 0, 0, 0, "&VZ"), c10(0, 0, 0)], base=bare, new=gone)
    check("번호 칸이 아닌 매개변수는 말하지 않는다", rc == 0 and not [r for r in rep["references"] if r["grade"] == "maybe"], log)
    refused("비운 절점을 매개변수로 적은 구속", {"phone.k": deck(contact=False, extra=["*PARAMETER", "INID      %10d" % 101, "*BOUNDARY_SPC_NODE", c10("&NID", 0, 1, 1, 1)]), "part.k": solid_frag()}, ["*BOUNDARY_SPC_NODE", "매개변수로 적은 줄"])

    # 4. 제 *KEYWORD 로 다른 칸 폭을 밝힌 인클루드
    for main, inc, w in (("*KEYWORD", "*KEYWORD LONG=Y", w20), ("*KEYWORD", "*KEYWORD I10=Y", c10)):
        phone = deck(contact=False, head=main, extra=["*INCLUDE", "inc.k"])
        for kw, rows in (("*CONSTRAINED_RIGID_BODIES", [w(1, 40)]), ("*SET_PART_LIST", [w(700), w(1, 40)]), ("*INITIAL_VELOCITY_GENERATION", [w(40, 2, 0, 0, 0, -1.0), w(0, 0, 0)])):
            refused("인클루드가 %s — %s 의 비운 파트" % (inc, kw), {"phone.k": phone, "part.k": solid_frag(), "inc.k": [inc, kw] + rows + ["*END"]}, ["인클루드", kw + " (left)"])

    # 5. 이름이 같은 세트 여럿 — 파일에 적힌 차례가 바뀌어도 번호 차례로 짝짓는다
    def pads(order):
        L = titled(["die"], tops=())
        faces = {21: (1, 2, 6, 5), 22: (3, 4, 8, 7)}
        return L[:-1] + [x for n in order for x in ("*SET_SEGMENT_TITLE", "PAD", c10(n), c10(*faces[n]))] + ["*END"]
    rc, log, o, rep, d = second_edition(None, base=bare, old=pads((21, 22)), new=pads((22, 21)))
    where = {int(cells(b[1])[0]): sorted(o.nodes[int(x)] for x in cells(b[2])[:4]) for b in o.of("*SET_SEGMENT_TITLE")} if o else {}
    rc2, log2, o2, rep2, d2 = run({"phone.k": bare, "part.k": pads((21, 22))})
    was = {int(cells(b[1])[0]): sorted(o2.nodes[int(x)] for x in cells(b[2])[:4]) for b in o2.of("*SET_SEGMENT_TITLE")}
    check("이름이 같은 세트 둘 — 차례가 바뀌어도 같은 면이 같은 번호다", rc == 0 and where == was, (where, was, log[-300:]))

    # 6. 칸 표에 없던 자리
    pid = {"DAMPING_FREQUENCY_RANGE": c10(0.01, 1.0, 30.0, 0, "", 40), "DAMPING_RELATIVE": c10(0.05, 20.0, 40, 0), "PART_ANNEAL": c10(40, 1), "PART_SENSOR": c10(40, 1, 0), "PART_ADAPTIVE_FAILURE": c10(40, 1.0)}
    for k, row in pid.items():
        refused("*%s 의 비운 파트" % k, {"phone.k": deck(contact=False, extra=["*" + k, row]), "part.k": solid_frag()}, "*%s (manual)" % k)
    miss = []
    solids = ["*SET_SOLID_TITLE", "ELS", c10(78), c10(1, 2)]
    for k, rows in {"SET_SEGMENT_GENERAL": [c10(888), c10("SET_SLDIO", 78)], "INITIAL_STRESS_DEPTH": [c10(1, 1.0, 0.0, 0.0, 0, 7)], "MAT_VISCOELASTIC": [c10(66, "1.e-9", 1000.0, -7, 1.0)], "MAT_ELASTIC": [c10(66, "1.e-9", -7, 0.3)],
                    "ELEMENT_MASS_NODE_SET": [i8(9001, 30) + "%16s" % "1.0e-6"], "ELEMENT_MASS_PART": [i8(1) + "%16s%16s" % (0.0, 0.0) + i8(7)], "ELEMENT_SEATBELT_SLIPRING": [i8(1, 1, 2, 3), c10(0, 0, 0, 0, 0, 7)]}.items():
        fresh = titled(["die", "mold"])
        fresh[fresh.index("BASE")] = "FLOOR"
        rc, log, o, rep, d = second_edition(lambda o: ["*" + k] + rows, base=bare, old=titled(["die", "mold"], extra=solids + amp()), new=fresh)
        if rc != 1 or "*%s (left)" % k not in log:
            miss.append((k, rc, log[-300:]))
    check("없어진 세트 · 곡선을 적은 자리", not miss, miss)
    fresh = titled(["die", "mold"])
    fresh[fresh.index("BASE")] = "FLOOR"
    W = "*RIGIDWALL_FORCE_TRANSDUCER"                      # Card 1 은 TID · RWID, 절점 세트는 이름 줄 뒤부터다(Vol_I 40-2)
    for name, rows, want in (("★TID · RWID 가 없어진 절점 세트 30 과 같은 수", [c10(30, 30), "wall", c10(5)], 0), ("NSID 가 없어진 절점 세트 30", [c10(1, 1), "wall", c10(5), c10(30)], 1)):
        rc, log, o, rep, d = second_edition(lambda o: [W] + rows, base=bare, old=titled(["die", "mold"]), new=fresh)
        check("%s — 힘을 재는 강체 벽%s" % (name, "을 말하고 멈춘다" if want else "은 그 세트를 쓰지 않는다"), rc == want and ("%s (left)" % W in log) == bool(want), (rc, log[-400:]))


ERODE = [c10(1, "", "", -0.005, 0, 0, 1, 1), c10(0, 50.0)]     # 자석 앱이 내는 꼴 — 변형률 −0.005(압축) · 주응력 50 MPa


def part_p():
    print("── P. 재질의 파손 기준")
    val = lambda s: float(s) if s else 0.0
    row = lambda o, k=0, n=0: [val(x) for x in (cells(o.of("*MAT_ADD_EROSION")[n][k]) + [""] * 8)[:8]] if o and len(o.of("*MAT_ADD_EROSION")) > n else None
    frag = lambda e=ERODE, kw="*MAT_ADD_EROSION", **k: solid_frag(extra=[kw] + e, **k)
    mid = lambda o: int(cells(o.of("*MAT_ELASTIC_TITLE")[0][1])[0]) if o else None
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": frag()}, angle=90)
    check("재질과 함께 번호가 밀리고 기준은 그대로다 — 돌려도 같다", rc == 0 and mid(o) == 3 and row(o) == [3, 0, 0, -0.005, 0, 0, 1, 1] and row(o, 1) == [0, 50] + [0] * 6, (row(o), log))
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": frag(["copper limit"] + ["1,0,0,-0.005,0,0,1,1", "0,50"], "*MAT_ADD_EROSION_TITLE")})
    b = o.of("*MAT_ADD_EROSION_TITLE") if o else []
    check("_TITLE 의 제목 줄 · 콤마로 적은 줄", rc == 0 and b and b[0][0] == "copper limit" and [val(x) for x in cells(b[0][1])] == [3, 0, 0, -0.005, 0, 0, 1, 1], (b, log))
    w20 = lambda *v: "".join("%20s" % x for x in v)
    n, e = box(1, 1, 1, (-2, -2, 0), (2, 2, 2))
    big = ["*KEYWORD LONG=Y", "*NODE"] + ["%20s" % l[:8].strip() + "".join("%20s" % l[8 + 16 * k:24 + 16 * k].strip() for k in range(3)) for l in n] + ["*ELEMENT_SOLID", w20(*cells(e[0], 8))[:200], "*PART", "chip", w20(1, 1, 1), "*SECTION_SOLID", w20(1, 1),
           "*MAT_ELASTIC_TITLE", "copper", w20(1, "8.9e-9", "120000.", "0.34"), "*MAT_ADD_EROSION", w20(1, 0, 0, -0.005, 0, 0, 1, 1), w20(0, 50.0), "*END"]
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": big})
    b = o.of("*MAT_ADD_EROSION") if o else []
    wide = [[val(x) for x in cells(l, 20)] for l in b[0]] if b else []
    check("LONG 꼴 조각의 스무 칸 — 표준 폭 덱에도 스무 칸(`+`)으로 적는다", rc == 0 and wide == [[3, 0, 0, -0.005, 0, 0, 1, 1], [0, 50]] and "*MAT_ADD_EROSION+" in o.raw, (wide, log))

    # 단위 — 손 셈. kg-mm-ms → t-mm-s 는 응력 × 1000 · 시간 ÷ 1000 · 에너지 × 1000 · 응력² × 시간은 10⁶ × 10⁻³, 길이는 그대로
    kg = dict(fragment_units="kg-mm-ms", deck_units="t-mm-s")
    el = ["*MAT_ELASTIC_TITLE", "copper", c10(1, "8.9e-6", "120.", "0.34")]
    full = [c10(1, "1234.", 0.05, -0.005, 0.1, "1234.", 1, 1), c10(-0.02, 0.05, "1234.", 0.2, 0.3, 0.04, "2.0e-5", 5.0), c10(0), c10(0, 10.0, 0.4, 0.5, 3.0), c10(0.25, 0.1, 900.0, 0.004)]
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": frag(full, mat=el)}, **kg)
    got = [row(o, k) for k in range(5)] if o else None
    want = [[3, 1234, 50, -0.005, 0.1, 1234, 1, 1], [-20, 50, 1234, 0.2, 0.3, 40, 0.02, 0.005], [0] * 8, [0, 10, 0.4, 500, 3, 0, 0, 0], [0.00025, 0.1, 900, 4e-6, 0, 0, 0, 0]]
    check("다섯 카드의 단위 — 응력 · 시간 · 에너지 · 응력² × 시간만 바뀌고, 변형률 · 수 · 온도 · EXCL 과 같은 값은 그대로",
          rc == 0 and all(near(a, b) or a == b for g, w in zip(got, want) for a, b in zip(g, w)), (got, log))
    si = [c10(1), c10(0, "5.0e7", 0, 0, 0, 0, "1.0e12", 0.002), c10(0), c10(0, 0, 0, 0.5, 0.003)]
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": frag(si, mat=["*MAT_ELASTIC_TITLE", "copper", c10(1, "8900.", "1.2e11", "0.34")], size=(0.004, 0.004, 0.002))}, fragment_units="kg-m-s", deck_units="t-mm-s")
    check("kg-m-s → t-mm-s — Pa → MPa · Pa²·s → MPa²·s · J → mJ · m → mm · 초는 그대로", rc == 0 and near(row(o, 1)[1], 50) and near(row(o, 1)[6], 1.0) and row(o, 1)[7] == 0.002 and near(row(o, 3)[3], 500) and near(row(o, 3)[4], 3), (o and [row(o, k) for k in range(4)], log))
    refused("넷째 카드에 EXCL 과 같은 값 — 쓰지 않는다는 뜻인지 매뉴얼이 말하지 않아 단위를 바꾸지 않는다", {"phone.k": deck(), "part.k": frag([c10(1, "1234."), c10(0), c10(0), c10(0, 0, 0, "1234.")], mat=el)}, "*MAT_ADD_EROSION", **kg)

    for name, two in (("SIGP1", c10(0, 1.234)), ("SIGVM", c10(0, 0, "1.2340")), ("SIGTH", c10(0, 0, 0, 0, 0, "1234.e-3")), ("FAILTM", c10(0, 0, 0, 0, 0, 0, 0, "1234000."))):
        refused("★단위를 바꾼 %s 가 EXCL(1234) 과 같아진다 — 그 기준이 꺼지므로 멈춘다" % name, {"phone.k": deck(), "part.k": frag([c10(1, "1234."), two], mat=el)}, ["*MAT_ADD_EROSION", "EXCL", "2-81"], **kg)
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": frag([c10(1, "1234."), c10(0, 1.2341)], mat=el)}, **kg)
    check("다르면 그대로 바꾼다", rc == 0 and near(row(o, 1)[1], 1234.1), (o and row(o, 1), log))

    # 곡선 — SIGP1 · SIGVM · MXEPS 의 음수는 곡선 번호다
    lc = ["*DEFINE_CURVE", c10(7), "%20s%20s" % (0.0, 50.0), "%20s%20s" % (1.0, 60.0)]
    busy = deck(["*DEFINE_CURVE", c10(7), "%20s%20s" % (0.0, 1.0), "%20s%20s" % (1.0, 1.0)])
    for name, second, k in (("SIGP1", c10(0, -7), 1), ("SIGVM", c10(0, 0, "-7."), 2), ("MXEPS", c10(0, 0, 0, -7), 3)):
        rc, log, o, rep, d = run({"phone.k": busy, "part.k": solid_frag(extra=["*MAT_ADD_EROSION", c10(1), second] + lc)})
        check("%s 의 음수는 곡선과 함께 밀린다" % name, rc == 0 and row(o, 1)[k] == -8 and int(cells(o.of("*DEFINE_CURVE")[-1][0])[0]) == 8, (row(o, 1), log))
    rc, log, o, rep, d = run({"phone.k": busy, "part.k": solid_frag(extra=["*MAT_ADD_EROSION", c10(1), c10(0, 0, 0, 0.1), c10(0, "", "", "", "", "", "", 7), c10(7, 0, 0, 0, 0, 7, -7, 7)] + lc)})
    check("셋째 · 넷째 카드의 곡선 칸 다섯", rc == 0 and row(o, 2)[7] == 8 and [row(o, 3)[k] for k in (0, 5, 6, 7)] == [8, 8, -8, 8], (o and row(o, 3), log))
    refused("조각에 없는 곡선을 가리키는 음수", {"phone.k": deck(), "part.k": frag([c10(1), c10(0, -7)])}, ["함수 7", "조각 안에 없다"])
    refused("조각에 없는 재질", {"phone.k": deck(), "part.k": frag([c10(5, 0, 0, -0.005), c10(0, 50.0)])}, ["재질 5", "조각 안에 없다"])
    refused("MID 가 0", {"phone.k": deck(), "part.k": frag([c10(0, 0, 0, -0.005), c10(0, 50.0)])}, "MID")
    refused("손상 모형을 켠 카드(IDAM 1)", {"phone.k": deck(), "part.k": frag([c10(1), c10(0), c10(1, 1), c10(0)])}, ["*MAT_ADD_EROSION", "IDAM"])
    refused("한 키워드 아래 둘째 재질", {"phone.k": deck(), "part.k": frag(ERODE + [c10(0), c10(0, 1.0), c10(0, 0.1), c10(1, 0, 0, 0.1)])}, "다섯을 넘는다")

    # 새 판 — 한 재질에 두 장이 되지 않는다
    old, new = titled(["die"], extra=["*MAT_ADD_EROSION"] + ERODE), titled(["die"], extra=["*MAT_ADD_EROSION", ERODE[0], c10(0, 60.0)])
    rc, log, o, rep, d = second_edition(None, old=old, new=new)
    check("새 판의 값으로 — 카드는 하나, 재질 번호는 물려받은 그대로", rc == 0 and len(o.of("*MAT_ADD_EROSION")) == 1 and row(o)[0] == mid(o) == 3 and row(o, 1)[1] == 60, (o and o.of("*MAT_ADD_EROSION"), log))
    mine = lambda o: ["*MAT_ADD_EROSION_TITLE", "my limit", c10(3, 0, 0, 0.2), c10(0, 90.0), c10(0)]
    rc, log, o, rep, d = second_edition(mine, old=titled(["die"]), new=new)
    said = [r for r in rep["references"] if r["keyword"].startswith("*MAT_ADD_EROSION")] if rep else []
    check("조각 밖에 적어 둔 기준은 새 조각이 제 기준을 가져오면 카드째 지우고 말한다", rc == 0 and len(o.of("*MAT_ADD_EROSION")) == 1 and "my limit" not in o.raw and c10(0, 90.0) not in o.raw and [r["grade"] for r in said] == ["moved"], (said, log))
    five = lambda m, sig: [c10(m, 0, 0, 0.2), c10(0, sig), c10(0), c10(0), c10(0)]
    for name, cards in (("재질 3 다음에 1", five(3, 90.0) + five(1, 70.0)[:2]), ("재질 1 다음에 3", five(1, 70.0) + five(3, 90.0)[:2])):      # 매뉴얼은 재질 하나에 다섯 장까지다(Vol_II 2-80)
        stacked = lambda o: ["*MAT_ADD_EROSION"] + cards
        rc, log, o, rep, d = second_edition(stacked, old=titled(["die"]), new=new)
        check("★한 키워드에 재질 둘을 쌓은 기준 — 함께 지워질 재질 1 도 말하고 멈춘다: " + name, rc == 1 and not wrote(d) and "*MAT_ADD_EROSION (left)" in log and "재질 3" in log and "나머지 줄(재질 1)" in log, (rc, log))
        rc, log, o, rep, d = second_edition(stacked, old=titled(["die"]), new=new, pid_refs="warn")
        check("★pid_refs: warn 이면 말하고 적는다 — 재질 3 의 기준은 새 조각의 한 장이다: " + name, rc == 0 and "나머지 줄(재질 1)" in log and len(o.of("*MAT_ADD_EROSION")) == 1 and row(o, 1)[1] == 60, (rc, log))
    # 손상 모형을 켠 카드(IDAM 이 0 이 아니다)는 손상 카드가 더 붙어 다섯 장을 넘는다(Vol_II 2-80 ~ 2-85) — 다섯 장째 뒤의 첫 칸(DITYP · LCFLD)은 재질 번호가 아니다(2026-12-26)
    diem = lambda m, d2: [c10(m), c10(0), c10(-2), c10(0, 55, 0), c10(0, 1, 0.5), c10(d2, 56, 0), c10(0, 1, 0.5)]
    gissmo = [c10(1), c10(0), c10(1, 1, 55, 56, 2.0, 1.0, 2.0), c10(0, 5.0, 0, 57), c10(0), c10(3, 0, 0, 0.5)]
    for name, cards in (("DIEM 둘 — 둘째의 DITYP 3", diem(1, 3)), ("GISSMO — 여섯째 카드의 LCFLD 3", gissmo)):
        rc, log, o, rep, d = second_edition(lambda o: ["*MAT_ADD_EROSION"] + cards, old=titled(["die"]), new=new)
        kept = [b for b in o.of("*MAT_ADD_EROSION") if b == cards] if o else []
        check("★다른 재질 1 의 손상 모형은 건드리지 않는다 — " + name, rc == 0 and len(kept) == 1 and len(o.of("*MAT_ADD_EROSION")) == 2, (rc, o and o.of("*MAT_ADD_EROSION"), log))
    rc, log, o, rep, d = second_edition(lambda o: ["*MAT_ADD_EROSION"] + diem(3, 1), old=titled(["die"]), new=new)
    said = [r["grade"] for r in rep["references"] if r["keyword"] == "*MAT_ADD_EROSION"] if rep else []
    check("★그 재질 자신의 손상 모형은 카드째 지우고 말한다 — 둘째 DITYP 1 을 다른 재질로 읽지 않는다", rc == 0 and len(o.of("*MAT_ADD_EROSION")) == 1 and row(o, 1)[1] == 60 and said == ["moved"], (rc, said, log))
    rc, log, o, rep, d = second_edition(mine, old=titled(["die"]))
    check("새 조각이 가져오지 않으면 조각 밖의 기준은 그대로 이어진다", rc == 0 and "\n".join(mine(o)) in o.raw, log)
    rc, log, o, rep, d = second_edition(lambda o: ["*MAT_ADD_EROSION", c10(1, 0, 0, 0.2), c10(0)], old=titled(["die"]), new=new)
    check("다른 재질의 기준은 건드리지 않는다", rc == 0 and [int(cells(b[0])[0]) for b in o.of("*MAT_ADD_EROSION")] in ([1, 3], [3, 1]), (o and o.of("*MAT_ADD_EROSION"), log))
    first = run({"phone.k": deck(extra=["*INCLUDE", "inc.k"]), "part.k": titled(["die"]), "inc.k": ["*KEYWORD", "*END"]})[2]
    inc = {"phone.k": first.raw.splitlines() if first else [], "part_r2.k": new, "inc.k": ["*KEYWORD", "*MAT_ADD_EROSION", c10(3, 0, 0, 0.2), c10(0), "*END"]}
    again = dict(drop=("target_pid", "at"), target_fragment="part.k", fragment="part_r2.k")
    refused("인클루드가 그 재질에 기준을 준다 — 멈추고 펼치라고 한다", inc, ["*MAT_ADD_EROSION", "flatten_includes"], **again)
    rc, log, o, rep, d = run(inc, flatten_includes="true", **again)
    check("펼치면 인클루드의 것도 지운다", rc == 0 and [row(o, 0, n)[0] for n in range(len(o.of("*MAT_ADD_EROSION")))] == [3], (o and o.of("*MAT_ADD_EROSION"), log))

    # 번호를 소수점이나 매개변수로 적어도 같은 재질이다. 열팽창의 파트 번호도 같다
    par = lambda n, v, k="I": ["*PARAMETER", "%s%9s%10s" % (k, n, v)]
    limit = lambda m: ["*MAT_ADD_EROSION", c10(m, 0, 0, 0.2), c10(0, 90.0)]
    warm = lambda q: ["*MAT_ADD_THERMAL_EXPANSION", c10(q, 0, "1.7e-5")]
    hot = titled(["die"], extra=["*MAT_ADD_THERMAL_EXPANSION", c10(1, 0, "9.9e-5")])
    for name, cards, to, kw, mark in (("재질 3.0", limit("3.0"), new, "*MAT_ADD_EROSION", "90.0"), ("재질 &mid", par("mid", 3) + limit("&mid"), new, "*MAT_ADD_EROSION", "90.0"),
                                      ("재질 &MID — 정의가 뒤에 있고 값이 3.0", limit("&MID") + par("mid", "3.0", "R"), new, "*MAT_ADD_EROSION", "90.0"),
                                      ("재질 &mid — 콤마 · _TITLE", ["*PARAMETER", "I mid,3", "*MAT_ADD_EROSION_TITLE", "my limit", "&mid,0,0,0.2", "0,90.0"], new, "*MAT_ADD_EROSION", "90.0"),
                                      ("파트 41.0", warm("41.0"), hot, "*MAT_ADD_THERMAL_EXPANSION", "1.7e-5"), ("파트 &pid", par("pid", 41) + warm("&pid"), hot, "*MAT_ADD_THERMAL_EXPANSION", "1.7e-5")):
        rc, log, o, rep, d = second_edition(lambda o: cards, old=titled(["die"]), new=to)
        said = [r["grade"] for r in rep["references"] if r["keyword"].startswith(kw)] if rep else []
        check("★조각 밖의 카드가 번호를 달리 적어도 두 장이 되지 않는다 — " + name, rc == 0 and len(o.of(kw)) + len(o.of(kw + "_TITLE")) == 1 and mark not in o.raw and said == ["moved"], (said, log))
    rc, log, o, rep, d = second_edition(lambda o: par("mid", 1) + limit("&mid"), old=titled(["die"]), new=new)
    check("다른 재질을 가리키는 매개변수는 그대로 둔다", rc == 0 and len(o.of("*MAT_ADD_EROSION")) == 2 and c10("&mid", 0, 0, 0.2) in o.raw, log)
    rc, log, o, rep, d = second_edition(lambda o: ["*PARAMETER_EXPRESSION", "I      mid1+2"] + limit("&mid"), old=titled(["die"]), new=new)
    check("식으로 적은 매개변수는 값을 단정할 수 없다고 말한다", rc == 0 and [r["grade"] for r in rep["references"] if r["keyword"] == "*MAT_ADD_EROSION"] == ["maybe"], log)
    three = [l.replace(c10(1, 1, 1), c10(1, 1, 3)).replace(c10(1, "8.9e-9"), c10(3, "8.9e-9")).replace(c10(1, "", ""), c10("3.0", "", "")) for l in new]
    rc, log, o, rep, d = second_edition(lambda o: limit(3), old=titled(["die"]), new=three)
    check("★새 조각이 제 재질 번호를 3.0 으로 적어도 같다", rc == 0 and len(o.of("*MAT_ADD_EROSION")) == 1 and "90.0" not in o.raw, (o and o.of("*MAT_ADD_EROSION"), log))
    for name, m, head in (("3.0", "3.0", []), ("&mid", "&mid", par("mid", 3))):
        base = first.raw.splitlines()
        part = {"phone.k": base[:base.index("*NODE")] + head + base[base.index("*NODE"):], "part_r2.k": new, "inc.k": ["*KEYWORD"] + limit(m) + ["*END"]}
        refused("★인클루드의 기준이 재질 번호를 %s 로 적은 것" % name, part, ["*MAT_ADD_EROSION", "flatten_includes"], **again)


def wound(beta=" " * 64 + "%16.4f" % 37.5, head="*PART_COMPOSITE_TSHELL_LONG", layers=None, extra=(), rho="8.9e-9", kw="*KEYWORD", size=(4, 2, 1)):
    """감은 코일을 두께 셸 한 켜로 — 층마다 한 줄(재질 · 두께 · 각도 · 열 재질 · 겹 번호). 요소마다 각도 한 줄"""
    x, y, z = size
    N, E = box(1, 1, 1, (-x / 2, -y / 2, 0), (x / 2, y / 2, z))
    return [kw, "*NODE"] + N + ["*ELEMENT_TSHELL_BETA", i8(1, 1, 1, 5, 6, 2, 4, 8, 7, 3), beta, head, "coil", c10(1, 1, 0.833, "", "", 0)] + (layers or [c10(1, 0.5, 10.0, 0, 1), c10(2, 0.3, 20.0, 0, 2), c10(1, 0.2, 30.0, 0, 3)]) + [
        "*MAT_ELASTIC_TITLE", "copper", c10(1, rho, "120000.", 0.34), "*MAT_ELASTIC_TITLE", "tape", c10(2, "1.2e-9", "3000.", 0.4)] + list(extra) + ["*END"]


def part_q():
    print("── Q. 한 줄에 한 층인 두께 셸 · 요소마다의 각도")
    num = lambda l, w=10: [float(x) if x else 0.0 for x in cells(l, w)]
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": wound()}, angle=90)
    lay = o.of("*PART_COMPOSITE_TSHELL_LONG")[0] if o else []
    el = o.of("*ELEMENT_TSHELL_BETA")[0] if o else []
    check("rc 0 — 층의 재질 번호는 재질과 함께 밀리고 두께 · 각도 · 겹 번호는 그대로", rc == 0 and [num(l)[:5] for l in lay[2:]] == [[3, 0.5, 10, 0, 1], [4, 0.3, 20, 0, 2], [3, 0.2, 30, 0, 3]]
          and [int(cells(b[1])[0]) for b in o.of("*MAT_ELASTIC_TITLE")] == [3, 4], (lay, log))
    check("요소의 번호 · 파트 · 절점은 함께 가고 각도 줄은 돌려도 글자 그대로", rc == 0 and len(el) == 2 and int(cells(el[0], 8)[1]) == int(cells(lay[1])[0]) == 41 and el[1] == " " * 64 + "%16.4f" % 37.5
          and all(int(x) in o.nodes for x in cells(el[0], 8)[2:]), (el, log))
    if rep:
        pts = [o.nodes[int(x)] for x in cells(el[0], 8)[2:]]
        box_ = [min(p[k] for p in pts) for k in range(3)] + [max(p[k] for p in pts) for k in range(3)]
        check("상자 — x 4 · y 2 가 x 2 · y 4 로", box_ == [5, 2, 1, 7, 6, 2], box_)
        check("질량 — 부피 8 × 층 두께로 나눈 밀도(0.5 + 0.2 구리 · 0.3 테이프)", near(rep["placed"]["mass"], 8 * (0.7 * 8.9e-9 + 0.3 * 1.2e-9), 1e-5), rep["placed"])
        check("LAMSHT 를 말한다 — 두께 셸은 4", "[WARN]" in log and "LAMSHT" in log and "4" in log.split("LAMSHT")[-1], log)
    hot = ["*MAT_THERMAL_ISOTROPIC", c10(5, "8.9e-9"), c10("3.8e8", "400.")]
    warm = deck(["*MAT_THERMAL_ISOTROPIC", c10(5, "7.8e-9"), c10("4.6e8", "50.")])
    rc, log, o, rep, d = run({"phone.k": warm, "part.k": wound(layers=[c10(1, 0.5, 0, 5, 1), c10(2, 0.5, 0, 5, 2)], extra=hot)})
    check("층마다의 열 재질도 함께 밀린다", rc == 0 and [num(l)[3] for l in o.of("*PART_COMPOSITE_TSHELL_LONG")[0][2:]] == [6, 6], log)
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": [l.replace("120000.", "1.2e11").replace("3000.", "3.0e9").replace("8.9e-9", "8900.").replace("1.2e-9", "1200.") for l in
                              wound(size=(0.004, 0.002, 0.001), layers=[c10(1, "5.0e-4", 10.0, 0, 1), c10(2, "5.0e-4", 20.0, 0, 2)])]}, fragment_units="kg-m-s", deck_units="t-mm-s")
    check("단위 — 층 두께는 길이라 바뀌고 각도는 그대로", rc == 0 and [num(l)[1:3] for l in o.of("*PART_COMPOSITE_TSHELL_LONG")[0][2:]] == [[0.5, 10], [0.5, 20]] and o.of("*ELEMENT_TSHELL_BETA")[0][1].split() == ["37.5000"], (o and o.of("*PART_COMPOSITE_TSHELL_LONG"), log))

    # 각도의 자리 — 다섯째 칸(65 ~ 80). LS-PrePost 도 그 칸만 읽는다
    refused("첫 칸에 적은 각도 — 솔버가 0 으로 읽는다고 말한다", {"phone.k": deck(), "part.k": wound(beta="%16.4f" % 37.5)}, ["*ELEMENT_TSHELL_BETA", "다섯째 칸", "65 ~ 80", "37.5"])
    refused("서른 칸 뒤에 적은 각도", {"phone.k": deck(), "part.k": wound(beta=" " * 30 + "%10.3f" % 37.5)}, ["*ELEMENT_TSHELL_BETA", "다섯째 칸"])
    for name, line in (("첫 칸의 0.0", "%16.4f" % 0.0), ("빈 줄", ""), ("콤마", ",,,,37.5"), ("다섯 칸을 다 적은 줄", "%16.1f" * 4 % (0, 0, 0, 0) + "%16.4f" % 37.5)):
        rc, log, o, rep, d = run({"phone.k": deck(), "part.k": wound(beta=line)})
        b = o.of("*ELEMENT_TSHELL_BETA")[0] if o else []
        check("받는 꼴 — " + name, rc == 0 and len(b) == 2 and b[1].strip() == line.strip(), (b, log))
    rows = [l for l in wound() if l != " " * 64 + "%16.4f" % 37.5]
    refused("각도 줄이 빠진 요소", {"phone.k": deck(), "part.k": rows}, "*ELEMENT_TSHELL_BETA")

    # 옵션의 조합 — 접촉 카드가 더 오는 꼴, 한 줄에 두 층인 꼴
    skin = c10(0.2, 0.1, 0.0, 0.0, 0.0, 1.0, 1.0)
    for head in ("*PART_COMPOSITE_TSHELL_LONG_CONTACT", "*PART_COMPOSITE_TSHELL_CONTACT_LONG"):
        rc, log, o, rep, d = run({"phone.k": deck(), "part.k": wound(head=head, layers=[skin, c10(1, 0.5, 10.0, 0, 1), c10(2, 0.5, 20.0, 0, 2)])})
        b = o.of(head)[0] if o else []
        check("받는 꼴 — " + head, rc == 0 and num(b[2])[:2] == [0.2, 0.1] and [num(l)[0] for l in b[3:]] == [3, 4], (b, log))
    rc, log, o, rep, d = run({"phone.k": deck(), "part.k": wound(head="*PART_COMPOSITE_TSHELL_CONTACT", layers=[skin, c10(1, 0.5, 10.0, 0, 2, 0.5, 20.0, 0)])})
    b = o.of("*PART_COMPOSITE_TSHELL_CONTACT")[0] if o else []
    check("받는 꼴 — *PART_COMPOSITE_TSHELL_CONTACT(한 줄에 두 층)", rc == 0 and num(b[3])[:7] == [3, 0.5, 10, 0, 4, 0.5, 20], (b, log))

    # 새 판
    rc, log, o, rep, d = second_edition(lambda o: ["*DATABASE_HISTORY_PART", c10(41)], old=wound(), new=wound(beta=" " * 64 + "%16.4f" % 40.0, layers=[c10(2, 0.4, 0, 0, 1), c10(1, 0.6, 5.0, 0, 2)]))
    lay = o.of("*PART_COMPOSITE_TSHELL_LONG") if o else []
    check("새 판 — 파트 · 재질 번호를 물려받고 층과 각도는 새 판의 것", rc == 0 and len(lay) == 1 and int(cells(lay[0][1])[0]) == 41 and [num(l)[:3] for l in lay[0][2:]] == [[4, 0.4, 0], [3, 0.6, 5]]
          and len(o.of("*ELEMENT_TSHELL_BETA")) == 1 and o.of("*ELEMENT_TSHELL_BETA")[0][1].split() == ["40.0000"], (lay, log))


# 어느 칸도 파트 번호가 아닌 하중 · 경계 카드(Vol_I R16 5 장 · 33 장) — 곡선 · 세트 · 절점 · 요소 번호, 또는 파트 세트만 적는다
NO_PART_CELL = """LOAD_ACOUSTIC_SOURCE LOAD_BEAM_ELEMENT LOAD_BEAM_SET LOAD_BLAST LOAD_BLAST_CLEARING LOAD_BLAST_ENHANCED LOAD_BODY_X LOAD_BODY_Y LOAD_BODY_Z LOAD_BODY_RX LOAD_BODY_RY LOAD_BODY_RZ
LOAD_BODY_VECTOR LOAD_BRODE LOAD_DENSITY_DEPTH LOAD_ERODING_PART_SET LOAD_EXPANSION_PRESSURE LOAD_HEAT_EXOTHERMIC_REACTION LOAD_HEAT_GENERATION_SET LOAD_HEAT_GENERATION_SOLID LOAD_MOTION_NODE
LOAD_NODE_POINT LOAD_NODE_SET LOAD_NODE_SET_ONCE LOAD_PYRO_ACTUATOR LOAD_PZE LOAD_SEGMENT LOAD_SEGMENT_SET LOAD_SEGMENT_SET_ID LOAD_SEGMENT_CONTACT_MASK LOAD_SEGMENT_FILE LOAD_SEGMENT_FSILNK
LOAD_SEGMENT_NONUNIFORM LOAD_SEGMENT_SET_NONUNIFORM LOAD_SEGMENT_SET_ANGLE LOAD_SEISMIC_SSI_NODE LOAD_SHELL_ELEMENT LOAD_SHELL_SET LOAD_SPCFORC LOAD_SSA LOAD_STEADY_STATE_ROLLING
LOAD_THERMAL_CONSTANT LOAD_THERMAL_CONSTANT_NODE LOAD_THERMAL_LOAD_CURVE LOAD_THERMAL_VARIABLE LOAD_THERMAL_VARIABLE_NODE LOAD_THERMAL_D3PLOT LOAD_VOLUME_LOSS
BOUNDARY_ACOUSTIC_COUPLING BOUNDARY_ACOUSTIC_FREE_SURFACE BOUNDARY_ACOUSTIC_IMPEDANCE BOUNDARY_CONVECTION_SET BOUNDARY_CONVECTION_SEGMENT BOUNDARY_COUPLED BOUNDARY_CYCLIC BOUNDARY_FLUX_SET
BOUNDARY_FLUX_SEGMENT BOUNDARY_NON_REFLECTING BOUNDARY_PAP BOUNDARY_PRESCRIBED_FINAL_GEOMETRY BOUNDARY_PRESCRIBED_MOTION_NODE BOUNDARY_PRESCRIBED_MOTION_SET BOUNDARY_PRESCRIBED_MOTION_SET_BOX
BOUNDARY_PRESCRIBED_MOTION_SET_SEGMENT BOUNDARY_PRESSURE_OUTFLOW_SET BOUNDARY_PZEPOT BOUNDARY_RADIATION_SET BOUNDARY_RADIATION_SEGMENT BOUNDARY_SLIDING_PLANE BOUNDARY_SPC_NODE BOUNDARY_SPC_SET
BOUNDARY_SPC_NODE_ID BOUNDARY_SPC_SET_BIRTH_DEATH BOUNDARY_SYMMETRY_FAILURE BOUNDARY_TEMPERATURE_NODE BOUNDARY_TEMPERATURE_SET BOUNDARY_TEMPERATURE_RSW BOUNDARY_THERMAL_BULKFLOW_SET BOUNDARY_USA_SURFACE""".split()
# 파트 번호를 적는 칸이 있는 카드 — 앞의 것과 이름의 앞머리가 같은 것도 있다(*LOAD_BLAST 와 _SEGMENT, *BOUNDARY_SPC_… 와 _SYMMETRY_PLANE)
WITH_PART_CELL = """LOAD_ALE_CONVECTION LOAD_BLAST_SEGMENT LOAD_BLAST_SEGMENT_SET LOAD_BODY_POROUS LOAD_EXTERNAL_VARIABLE LOAD_GRAVITY_PART LOAD_HEAT_CONTROLLER LOAD_MASK LOAD_MOVING_PRESSURE LOAD_REMOVE_PART
LOAD_RIGID_BODY LOAD_STIFFEN_PART LOAD_SURFACE_STRESS BOUNDARY_ACOUSTIC_MAPPING BOUNDARY_ALE_MAPPING BOUNDARY_AMBIENT_EOS BOUNDARY_MCOL BOUNDARY_PORE_FLUID_PART BOUNDARY_PRECRACK
BOUNDARY_PRESCRIBED_ACCELEROMETER_RIGID BOUNDARY_PRESCRIBED_MOTION_RIGID BOUNDARY_PRESCRIBED_MOTION_RIGID_LOCAL BOUNDARY_PRESCRIBED_ORIENTATION_RIGID_DIRCOS BOUNDARY_PWP_TABLE BOUNDARY_SPC_SYMMETRY_PLANE
BOUNDARY_SPH_FLOW BOUNDARY_SPH_NOSLIP BOUNDARY_TEMPERATURE_TRAJECTORY BOUNDARY_THERMAL_BULKNODE BOUNDARY_THERMAL_WELD BOUNDARY_THERMAL_WELD_TRAJECTORY""".split()


def part_r():
    print("── R. 파트 번호 칸이 없는 카드")
    amp = ["*DEFINE_CURVE", c10(40), "%20s%20s" % (0, 0), "%20s%20s" % (1, 1)]
    load = ["*LOAD_SEGMENT_SET", c10(77, 40, 1.0, 0.0), "*SET_SEGMENT", c10(77), c10(1, 2, 3, 4)] + amp   # 곡선 번호가 비운 파트와 같은 40
    rc, log, o, rep, d = run({"phone.k": deck(load), "part.k": solid_frag()})
    check("곡선 40 을 쓰는 압력 하중 — 비운 파트 40 을 가리킨다고 하지 않는다", rc == 0 and "*LOAD_SEGMENT_SET" not in log and not [r for r in rep["references"] if "LOAD" in r["keyword"]] and load[1] in o.raw, log)
    first = run({"phone.k": deck(contact=False), "part.k": titled(["die"], pid0=41)})[2]
    rc, log, o, rep, d = run({"phone.k": first.raw.splitlines()[:-1] + [load[0], c10(77, 41, 1.0, 0.0)] + load[2:5] + ["*DEFINE_CURVE", c10(41)] + amp[2:] + ["*END"], "part_r2.k": titled(["lid", "die 2"], pid0=1)}, drop=("target_pid", "at"), target_fragment="part.k", fragment="part_r2.k")
    check("새 판으로 갈 때도 같다", rc == 0 and "*LOAD_SEGMENT_SET" not in log, log)

    def told(name):
        rc, log, o, rep, d = run({"phone.k": deck(["*" + name, c10(*[40] * 8), c10(*[40] * 8)]), "part.k": solid_frag()}, pid_refs="warn")
        return rc, [r["grade"] for r in rep["references"] if r["keyword"].startswith("*" + name)] if rep else [], log
    loud = [k for k in NO_PART_CELL if told(k)[:2] != (0, [])]
    check("파트 칸이 없는 하중 · 경계 카드 %d 가지 — 모든 칸이 비운 파트와 같은 수여도 조용하다" % len(NO_PART_CELL), not loud, loud)
    mute = [k for k in WITH_PART_CELL if not told(k)[1]]
    check("파트 칸이 있는 카드 %d 가지는 그대로 말한다" % len(WITH_PART_CELL), not mute, mute)

    # 강체 강제 운동 — VAD 4(상대 변위)면 다음 카드의 셋째 칸 LRB 도 파트다
    lc = ["*DEFINE_CURVE", c10(5), "%20s%20s" % (0, 0), "%20s%20s" % (1, 1)]
    for name, rows in (("한 묶음", [c10(1, 1, 4, 5, 1.0), c10(0, 0, 40)]), ("둘째 묶음", [c10(1, 1, 2, 5, 1.0), c10(7, 1, 4, 5, 1.0), c10(0, 0, 40)]), ("_ID 의 제목 줄", None)):
        kw = "*BOUNDARY_PRESCRIBED_MOTION_RIGID" + ("_ID" if rows is None else "")
        refused("상대 운동의 기준 강체(LRB)가 비운 파트 — " + name, {"phone.k": deck([kw] + (rows or [c10(3) + "push", c10(1, 1, 4, 5, 1.0), c10(0, 0, 40)]) + lc), "part.k": solid_frag()}, kw + " (manual)")
    for name, rows in (("VAD 2 뒤의 둘째 묶음", [c10(1, 1, 2, 5, 1.0), c10(1, 2, 2, 40, 1.0)]), ("회전(DOF 9)의 다음 카드", [c10(1, 9, 2, 5, 1.0), c10(0.5, 0.5, 40, 0, 0)])):
        rc, log, o, rep, d = run({"phone.k": deck(["*BOUNDARY_PRESCRIBED_MOTION_RIGID"] + rows + lc + amp), "part.k": solid_frag()})
        check("기준 강체가 아닌 칸의 40 은 말하지 않는다 — " + name, rc == 0 and "PRESCRIBED_MOTION" not in log, log)


def part_s():
    print("── S. 묶는 접촉의 두 면이 벌어졌나")
    said = lambda log: [l for l in log.splitlines() if "묶는 접촉" in l]
    f = {"phone.k": deck(), "part.k": solid_frag()}
    tie = lambda a, b, three=(1.0, 1.0), kw="*CONTACT_TIED_SURFACE_TO_SURFACE", extra=(): [kw, c10(a, b, 3, 3), c10(0.1), c10(*three)] + list(extra)
    # 판은 두께 1(부피 ÷ 넓이) · 대각선 14.1 — 묶임 거리는 0.6 × 1 = 0.6 과 0.05 × 14.1 = 0.707 가운데 큰 쪽이다
    for z in (1, 1.3, 1.7):
        rc, log, o, rep, d = run(f, at="[6, 4, %g]" % z)
        check("틈 %.1f — 묶임 거리 안이라 말하지 않는다" % (z - 1), rc == 0 and not said(log) and rep["warnings"] == [], log)
    rc, log, o, rep, d = run(f, at="[6, 4, 1.75]")
    m = re.search(r"묶는 접촉 11\(산출 line (\d+) \*CONTACT_TIED_SURFACE_TO_SURFACE_ID\)", log)
    check("틈 0.75 — 접촉 번호 · 산출의 줄 · 두 거리를 말한다", rc == 0 and len(said(log)) == 1 and "[WARN]" in said(log)[0] and "0.75" in log and "0.7071" in log and m and o.raw.splitlines()[int(m.group(1)) - 1].startswith("*CONTACT_TIED"), log)
    check("보고서에도 싣고, 접촉 카드는 새 파트로 이어만 준다", rep and any("묶는 접촉 11" in w for w in rep["warnings"]) and cells(o.of("*CONTACT_TIED_SURFACE_TO_SURFACE_ID")[0][1])[:4] == ["41", "1", "3", "3"], rep)

    # 두께를 음수로 적으면 그 합의 0.6 배뿐이다. 양수면 그 두께를 쓴다
    own = lambda *t: {"phone.k": deck(tie(40, 1, t), contact=False), "part.k": solid_frag()}
    rc, log, *_ = run(own(1.0, 1.0, -0.1, -0.1), at="[6, 4, 1.3]")
    check("SAST · SBST 가 음수 — 틈 0.3 이 0.12 보다 크다", rc == 0 and len(said(log)) == 1 and "0.3 이고 묶임 거리는 0.12" in log, log)
    rc, log, *_ = run(own(1.0, 1.0, 0.5, 1.0), at="[6, 4, 1.85]")
    check("SAST · SBST 가 양수 — 0.6 × 1.5 안이다", rc == 0 and not said(log), log)

    # 셸 — 두께의 절반이 아니라 두 두께 합의 0.6 배
    sh = [nline(200 + i, (3 + 2 * (i % 4), 1 + 2 * (i // 4), 1.0)) for i in range(16)]
    skin = ["*NODE"] + sh + ["*ELEMENT_SHELL"] + [i8(300 + 3 * r + c, 60, 200 + 4 * r + c, 201 + 4 * r + c, 205 + 4 * r + c, 204 + 4 * r + c) for r in range(3) for c in range(3)]
    skin += ["*PART", "skin", c10(60, 9, 1), "*SECTION_SHELL", c10(9, 16, 0.833, 5), c10(*[0.4] * 4)]
    for z, wide in ((1.2, False), (1.3, True)):
        rc, log, *_ = run({"phone.k": deck(skin + tie(40, 60), contact=False), "part.k": solid_frag()}, at="[6, 4, %g]" % z)
        check("셸에 묶는 솔리드 — 두께 0.4 의 묶임 거리 0.24, 틈 %.1f" % (z - 1), rc == 0 and bool(said(log)) == wide and (not wide or "0.3 이고 묶임 거리는 0.24" in log), log)

    # 면은 닿았는데 묶일 쪽이 성기다 — 판의 절점(x 0 · 10 · 20)이 하나도 조각의 면 위에 오지 않는다
    rc, log, *_ = run({"phone.k": deck(tie(1, 40), contact=False), "part.k": solid_frag()})
    check("닿았지만 SURFA 의 절점이 SURFB 의 면 위에 없다", rc == 0 and len(said(log)) == 1 and "묶일 절점이 없다" in log and "바꿔 적는다" in log, log)

    # 그 밖의 꼴
    for kw, extra in (("*CONTACT_TIED_NODES_TO_SURFACE", ()), ("*CONTACT_TIED_SURFACE_TO_SURFACE_OFFSET", ()), ("*CONTACT_TIED_SHELL_EDGE_TO_SURFACE_BEAM_OFFSET", ()), ("*CONTACT_TIED_SHELL_EDGE_TO_SOLID", ()),
                      ("*CONTACT_TIED_SURFACE_TO_SURFACE_FAILURE", (c10(10.0, 10.0),)), ("*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_TIEBREAK", (c10(2, 10.0, 10.0),)),
                      ("*Contact_Tied_Surface_To_Surface", ())):
        rc, log, *_ = run({"phone.k": deck(tie(40, 1, kw=kw, extra=extra), contact=False), "part.k": solid_frag()}, at="[6, 4, 2]")
        check("꼴 — " + kw, rc == 0 and len(said(log)) == 1 and kw.upper() in said(log)[0].upper(), log)
    rc, log, *_ = run({"phone.k": deck(tie(40, 1, kw="*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE"), contact=False), "part.k": solid_frag()}, at="[6, 4, 2]")
    check("묶지 않는 접촉은 재지 않는다", rc == 0 and not said(log), log)
    rc, log, *_ = run({"phone.k": deck(tie(40, 1, extra=())[:2] + [c10(0.1, "", "", "", "", "", 0.5), c10(1.0, 1.0)], contact=False), "part.k": solid_frag()}, at="[6, 4, 2]")
    check("나중에 켜지는 접촉(BT 0.5)은 재지 않는다 — 그때의 자리를 모른다", rc == 0 and not said(log), log)

    # 새 파트에 닿지 않는 접촉 · 조각이 가져온 접촉은 이 op 이 벌린 것이 아니다
    n, e = box(401, 401, 70, (4, 2, 9), (8, 6, 11))
    far = ["*NODE"] + n + ["*ELEMENT_SOLID"] + e + ["*PART", "lid", c10(70, 1, 1)] + tie(70, 1)
    rc, log, *_ = run({"phone.k": deck(far), "part.k": solid_frag()})
    check("새 파트에 닿지 않는 접촉은 말하지 않는다", rc == 0 and not said(log), log)
    up = solid_frag(pids=(1, 2))
    k = [i for i, l in enumerate(up) if l.startswith(i8(9)) or l.startswith(i8(10)) or l.startswith(i8(11)) or l.startswith(i8(12)) or l.startswith(i8(13)) or l.startswith(i8(14)) or l.startswith(i8(15)) or l.startswith(i8(16))][:8]
    for i in k:
        up[i] = up[i][:40] + "%16.6f" % (float(up[i][40:56]) + 5)
    rc, log, *_ = run({"phone.k": deck(), "part.k": up[:-1] + tie(2, 1) + ["*END"]})
    check("조각 안의 접촉은 앱이 정한 것이다", rc == 0 and not said(log), log)

    # 새 판이 떠 있다 — 인클루드의 접촉이 물려받은 번호를 적었다
    first = run({"phone.k": deck(["*INCLUDE", "inc.k"], contact=False), "part.k": titled(["die"]), "inc.k": ["*KEYWORD", "*END"]})[2]
    inc = ["*KEYWORD", "$", "$"] + tie(41, 1) + ["*END"]
    for z, wide in ((0, False), (1, True)):
        new = titled(["die"])
        a, b = new.index("*NODE") + 1, next(i for i, l in enumerate(new) if l.startswith("*ELEMENT"))
        for i in range(a, b):
            new[i] = new[i][:40] + "%16.6f" % (float(new[i][40:56]) + z)
        rc, log, o, rep, d = run({"phone.k": first.raw.splitlines() if first else [], "part_r2.k": new, "inc.k": inc}, drop=("target_pid", "at"), target_fragment="part.k", fragment="part_r2.k")
        check("새 판이 %d 위에 떠 있다 — 인클루드의 접촉은 그 파일의 줄로 말한다" % z, rc == 0 and bool(said(log)) == wide and (not wide or "(inc.k line 4 *CONTACT_TIED_SURFACE_TO_SURFACE)" in log), log)

    # 재지 못하면 재지 못했다고 한다
    rc, log, o, rep, d = run({"phone.k": deck(["*INCLUDE_TRANSFORM", "more.k", c10(1000)] + ["*DEFINE_CURVE", c10(3), "%20s%20s" % (0, 0)]), "part.k": solid_frag(), "more.k": ["*KEYWORD", "*END"]}, pid_refs="warn")
    check("읽지 못하는 덱 — 재지 못했다고 하고 쓴다", rc == 0 and len(said(log)) == 1 and "재지 못했다" in said(log)[0] and "*INCLUDE_TRANSFORM" in said(log)[0], log)


def part_t():
    print("── T. 묶는 접촉에서 새 파트의 몫만 잰다")
    said = lambda log: [l for l in log.splitlines() if "묶는 접촉" in l]
    tie = lambda a, b, sa=3, sb=3, three=(1.0, 1.0), kw="*CONTACT_TIED_SURFACE_TO_SURFACE", extra=(): [kw, c10(a, b, sa, sb), c10(0.1), c10(*three)] + list(extra)
    pset = lambda sid, *p: ["*SET_PART_LIST", c10(sid), c10(*p)]

    def solid(n0, pid, lo, hi):
        n, e = box(n0, n0, pid, lo, hi)
        return ["*NODE"] + n + ["*ELEMENT_SOLID"] + e + ["*PART", "part %d" % pid, c10(pid, 1, 1)]
    lid, cap = solid(401, 70, (12, 2, 1), (16, 6, 3)), solid(421, 71, (5, 3, 3), (7, 5, 5))   # 판 위에 붙은 이웃 · 비울 파트(z 1 ~ 3) 위에 얹힌 이웃

    def one(extra, z=1, **k):
        rc, log, o, rep, d = run({"phone.k": deck(extra, contact=False), "part.k": solid_frag(**k)}, at="[6, 4, %g]" % z)
        return rc, said(log), log
    # SURFA 가 파트 세트 — 이웃 70 은 판에 붙어 있다
    a = lid + pset(60, 40, 70) + tie(60, 1, 2)
    rc, w, log = one(a)
    check("세트의 두 파트가 다 붙어 있으면 말하지 않는다", rc == 0 and not w, log)
    rc, w, log = one(a, 2.5)
    check("★이웃은 붙어 있고 새 파트만 1.5 떠 있다 — SURFA 의 세트", rc == 0 and len(w) == 1 and "1.5 이고 묶임 거리는 0.7071" in w[0], log)
    rc, w, log = one(lid + pset(60, 1) + tie(60, 1, 6), 2.5)
    check("★… 뺄 파트의 세트(SURFATYP 6)로 적은 것", rc == 0 and len(w) == 1 and "1.5 이고" in w[0], log)
    rc, w, log = one(a, pids=(1, 2))
    check("새 파트가 둘이고 아래 것만 닿는다 — 한 덩어리로 본다", rc == 0 and not w, log)
    # SURFB 가 파트 세트 — 71 은 비울 파트 위에, 70 은 판 위에 묶여 있었다
    b = lid + cap + pset(60, 70, 71) + pset(61, 1, 40) + tie(60, 61, 2, 2)
    rc, w, log = one(b)
    check("같은 높이의 새 파트에는 71 이 그대로 묶인다", rc == 0 and not w, log)
    rc, w, log = one(b, size=(4, 4, 1))
    check("★새 파트가 1 만큼 얇아 71 이 떴다 — SURFB 의 세트(70 은 판에 묶여 있다)", rc == 0 and len(w) == 1 and "1 이고 묶임 거리는 0.6" in w[0], log)
    # 새 파트끼리 붙어 있는 것은 이웃에 묶인 것이 아니다
    rc, w, log = one(lid + pset(60, 40, 70) + pset(61, 1, 40) + tie(60, 61, 2, 2), 2.5, pids=(1, 2))
    check("★두 새 파트가 서로는 붙어 있고 함께 1.5 떠 있다", rc == 0 and len(w) == 1 and "1.5 이고" in w[0], log)
    # 옛 파트도 그 접촉으로 묶이지 않았다 — 이 op 이 벌린 것이 아니다
    c = lid + pset(61, 1, 40) + tie(70, 61, 3, 2)
    for z in (1, 2.5):
        rc, w, log = one(c, z)
        check("SURFB 의 세트에 함께 들었을 뿐 옛 파트도 묶이지 않던 접촉은 말하지 않는다 — 높이 %g" % z, rc == 0 and not w, log)

    # 요소의 면이 아닌 세그먼트(판의 윗면 4-8-7-3 을 세모 둘로 적은 것) — 그 자리를 재지 못한다. 남은 세그먼트만 재면 붙어 있는 두 면을 벌어졌다고 한다
    seg = lambda *g: ["*SET_SEGMENT", c10(9)] + [c10(*x) for x in g] + tie(40, 9, 3, 0)
    half, other, left = ((4, 8, 7, 7), (4, 7, 3, 3)), (8, 12, 11, 7), (4, 8, 7, 3)
    rc, w, log = one(seg(*half, other))
    check("★면을 세모 둘로 적은 세그먼트 — 벌어졌다고 하지 않고 재지 못했다고 한다", rc == 0 and len(w) == 1 and "재지 못했다" in w[0] and "SURFB 의 세그먼트 2 개" in w[0] and "벌어져 있다" not in w[0], log)
    rc, w, log = one(seg(*half))
    check("★… 그런 세그먼트뿐이어도 까닭이 같다", rc == 0 and len(w) == 1 and "재지 못했다" in w[0] and "SURFB 의 세그먼트 2 개" in w[0], log)
    rc, w, log = one(seg(left, (8, 12, 11, 11), (8, 11, 7, 7)))
    check("새 파트가 닿은 면은 요소의 면이면 말하지 않는다", rc == 0 and not w, log)
    rc, w, log = one(seg(left, other), 3)
    check("다 요소의 면이면 거리를 말한다", rc == 0 and len(w) == 1 and "2 이고 묶임 거리는 0.7071" in w[0], log)

    # 묶는 규칙이 다른 꼴 — 재지 못한다고 말한다. 새 파트에 닿지 않는 것과 나중에 켜지는 것은 말하지 않는다
    four = lambda kw: [c10(0.0, 0.0, 0.0)] if "WELD" in kw and "SPOTWELD" not in kw else [c10(0.05)] if kw.endswith("SURFACE_TIED") else [c10(2, 30.0, 30.0)] if "TIEBREAK" in kw else []
    blind = lambda kw, a=40, b=1, sa=3, sb=3: tie(a, b, sa, sb, kw="*CONTACT_" + kw, extra=four(kw))
    for kw, page in (("AUTOMATIC_SURFACE_TO_SURFACE_TIED_WELD", "11-49"), ("AUTOMATIC_SURFACE_TO_SURFACE_MORTAR_TIED", "11-133"), ("AUTOMATIC_SURFACE_TO_SURFACE_TIEBREAK_MORTAR", "11-133"),
                     ("SPOTWELD", "11-125"), ("SPOTWELD_WITH_TORSION", "11-125")):
        rc, w, log = one(blind(kw), 2.5)
        check("★재는 자가 없는 묶음 — *CONTACT_" + kw, rc == 0 and len(w) == 1 and "재지 못했다" in w[0] and page in w[0] and kw + ")" in w[0], log)
        rc, w, log = one(lid + blind(kw, 70))
        check("… 새 파트에 닿지 않으면 말하지 않는다", rc == 0 and not w, log)
    for kw in ("AUTOMATIC_SINGLE_SURFACE_TIED", "AUTOMATIC_SINGLE_SURFACE_TIEBREAK", "AUTOMATIC_GENERAL_TIEBREAK"):
        for name, (a, sa), wide in (("파트 세트", (50, 2), 1), ("모든 파트(SURFA 0)", (0, 0), 1), ("다른 파트의 세트", (60, 2), 0)):
            rc, w, log = one(lid + pset(60, 1, 70) + blind(kw, a, 0, sa, 0), 2.5)
            check("%s한 면 안의 묶음 — *CONTACT_%s · %s" % ("★" if wide else "", kw, name), rc == 0 and len(w) == wide and (not wide or "재지 못했다" in w[0] and "11-9" in w[0]), log)
    rc, w, log = one(["*CONTACT_AUTOMATIC_SINGLE_SURFACE_TIED", c10(50, 0, 2, 0), c10(0.1, "", "", "", "", "", 0.5), c10(1.0, 1.0), c10(0.05)], 2.5)
    check("나중에 켜지는 것은 말하지 않는다", rc == 0 and not w, log)
    # 모형 전체(종류 5)를 한쪽으로 — 다른 파트 모두의 바깥면으로 잰다
    for name, cards in (("SURFBTYP 5", tie(40, 0, 3, 5)), ("SURFATYP 5", tie(0, 1, 5, 3))):
        rc, w, log = one(lid + cards)
        check("한쪽이 모형 전체인 묶음 — 붙어 있으면 말하지 않는다(%s)" % name, rc == 0 and not w, log)
        rc, w, log = one(lid + cards, 2.5)
        check("★한쪽이 모형 전체인 묶음 — 떠 있으면 거리를 말한다(%s)" % name, rc == 0 and len(w) == 1 and "1.5 이고 묶임 거리는" in w[0], log)

    # AUTOMATIC 의 TIEBREAK 는 TIED 보다 훨씬 가까워야 붙는다(Vol_I 11-41 주석 5) — 접촉 두께의 절반씩에 0.01 √(2 × 100) = 0.1414 를 더한 거리. 솔리드의 접촉 두께는 0 이다
    way, both = "*CONTACT_AUTOMATIC_ONE_WAY_SURFACE_TO_SURFACE_TIEBREAK", "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_TIEBREAK"
    glue = lambda a=40, b=1, kw=both, opt=(2, 30.0, 30.0), three=(1.0, 1.0), extra=(): tie(a, b, kw=kw, three=three, extra=[c10(*opt)] + list(extra))
    for kw in (both, way):
        for gap in (0, 0.1, 0.2, 0.3, 0.6):
            rc, w, log = one(glue(kw=kw), 1 + gap)
            wide = gap > 0.15
            check("%s%s · 틈 %g" % ("★" if wide else "", kw, gap), rc == 0 and len(w) == wide and (not wide or "%g 이고 묶임 거리는 0.1414" % gap in w[0] and "11-41" in w[0]), log)
    rc, w, log = one(glue(three=(1.0, 1.0, 0.5, 0.5)), 1.3)
    check("★… SAST · SBST 는 셸과 보의 칸이다 — 솔리드의 두께로 세지 않는다", rc == 0 and len(w) == 1 and "0.3 이고 묶임 거리는 0.1414" in w[0], log)
    for extra, gap, wide in (([c10(0)], 0.5, 1), ([c10(0), c10(0, 0, 0, 0, 0, 0, 0.4)], 0.5, 0), ([c10(0), c10(0, 0, 0, 0, 0, 0, 0.4)], 0.6, 1)):
        rc, w, log = one(glue(extra=extra), 1 + gap)
        check("%s… 솔리드의 접촉 두께(SLDTHK) %s · 틈 %g" % ("★" if wide else "", "0.4" if len(extra) > 1 else "없음", gap), rc == 0 and len(w) == wide and (not wide or ("0.5414" if len(extra) > 1 else "0.1414") in w[0]), log)
    rc, w, log = one(glue(), 0.7)
    check("0.3 만큼 파고든 것은 닿은 것이다", rc == 0 and not w, log)
    rc, w, log = one(glue(opt=(1,)), 1.3)
    check("★OPTION 1 은 닿기 전에 붙지 않을 뿐이라고 한다", rc == 0 and len(w) == 1 and "OPTION 1" in w[0] and "그때 붙는다" in w[0], log)
    # 두 쪽을 다 보는 꼴은 성긴 쪽이 SURFA 여도 붙는다(11-8). 한쪽만 보는 꼴은 아니다
    rc, w, log = one(glue(1, 40))
    check("★두 방향 — 성긴 판이 SURFA 여도 새 파트의 절점이 판에 붙는다", rc == 0 and not w, log)
    rc, w, log = one(glue(1, 40), 1.3)
    check("★… 떠 있으면 말한다. 거리는 가장 가까운 면의 것이다", rc == 0 and len(w) == 1 and "0.3 이고 묶임 거리는" in w[0], log)
    rc, w, log = one(glue(1, 40, way))
    check("한 방향 — 성긴 판이 SURFA 면 묶일 절점이 없다", rc == 0 and len(w) == 1 and "묶일 절점이 없다" in w[0] and "바꿔 적는다" in w[0], log)
    # 셸 — 두께 0.4 의 절반에 0.01 √(2 × 4) = 0.0283. SMP 는 0.9 × 0.4 = 0.36
    sh = [nline(500 + i, (3 + 2 * (i % 4), 1 + 2 * (i // 4), 1.0)) for i in range(16)]
    skin = ["*NODE"] + sh + ["*ELEMENT_SHELL"] + [i8(600 + 3 * r + c, 60, 500 + 4 * r + c, 501 + 4 * r + c, 505 + 4 * r + c, 504 + 4 * r + c) for r in range(3) for c in range(3)]
    skin += ["*PART", "skin", c10(60, 9, 1), "*SECTION_SHELL", c10(9, 16, 0.833, 5), c10(*[0.4] * 4)]
    for gap, opt, reach in ((0.2, (2, 30.0, 30.0), ""), (0.3, (2, 30.0, 30.0), "0.2283"), (0.2, (2, 30.0, 30.0, 1.0), "0.02828"), (0.2, (4, 30.0, 30.0, 1.0), "")):
        rc, w, log = one(skin + glue(40, 60, way, opt), 1 + gap)
        check("%s셸 두께 0.4 위 틈 %g · OPTION %d%s" % ("★" if reach else "", gap, opt[0], " · PARAM 1(두께를 세지 않는다)" if len(opt) > 3 and opt[0] == 2 else ""),
              rc == 0 and len(w) == bool(reach) and (not reach or "%g 이고 묶임 거리는 %s" % (gap, reach) in w[0] and ("SMP 는 0.36" in w[0]) == (len(opt) == 3)), log)
    # AUTOMATIC 이 아닌 TIEBREAK 에는 따로 적힌 거리가 없다 — TIED 와 같이 잰다
    for gap in (0.6, 0.75):
        rc, w, log = one(tie(40, 1, kw="*CONTACT_TIEBREAK_SURFACE_TO_SURFACE", extra=[c10(30.0, 30.0)]), 1 + gap)
        check("*CONTACT_TIEBREAK_SURFACE_TO_SURFACE · 틈 %g" % gap, rc == 0 and len(w) == (gap > 0.7) and (not w or "0.7071 이다(Vol_I 11-124)" in w[0]), log)


def part_u():
    print("── U. 면 둘로 적지 않는 접촉")
    geo = [c10(0), c10(0, 0, 0, 1, 0, 0), c10(0, 1, 0), c10(0, 0, 0, 0, 5)]
    f = lambda card, parts=(1,): {"phone.k": deck(card, contact=False), "part.k": solid_frag(pids=parts)}
    entity, gebod, spg = lambda *v: ["*CONTACT_ENTITY", c10(*v)] + geo, lambda *v: ["*CONTACT_GEBOD_HEAD", c10(*v), c10(0, 0, 0)], lambda *v: ["*CONTACT_SPG", c10(*v), c10(1, 1, 1), c10("1.0", "1.0", "1.0"), c10("0.1")]
    # 파트를 바로 적는 칸 — *CONTACT_ENTITY 의 PID · SURFA(면 종류 1), _GEBOD 의 SURFA(면 종류 1), _SPG 의 여덟 칸, _GUIDED_CABLE 의 PID(Vol_I 11-157 · 11-172 · 11-183 · 11-175)
    for name, card in (("*CONTACT_ENTITY 의 SURFA", entity(1, 2, 40, 1)), ("*CONTACT_ENTITY 의 PID(셋째 칸이 3)", entity(40, 2, 3, 0)), ("*CONTACT_GEBOD_HEAD 의 SURFA", gebod(1, 40, 1, "1.0")),
                       ("*CONTACT_SPG 의 둘째 칸", spg(2, 40)), ("*CONTACT_SPG 의 첫 칸(셋째 칸이 3)", spg(40, 2, 3)), ("*CONTACT_SPG 의 여덟째 칸", spg(2, 3, 4, 5, 6, 7, 8, 40)),
                       ("*CONTACT_GUIDED_CABLE 의 PID", ["*CONTACT_GUIDED_CABLE", c10(5, 40, 0, "1.0", 0.1)]), ("*CONTACT_GUIDED_CABLE_ID 의 PID", ["*CONTACT_GUIDED_CABLE_ID", c10(7) + "cable", c10(5, 40, 0, "1.0", 0.1)])):
        refused("★비운 파트를 적은 칸이면 멈춘다 — " + name, f(card), card[0] + " (manual)")
    refused("★인클루드 안의 카드도 멈춘다", {"phone.k": deck(["*INCLUDE", "spg.k"], contact=False), "spg.k": ["*KEYWORD"] + spg(2, 40) + ["*END"], "part.k": solid_frag()}, ["*CONTACT_SPG", "spg.k"])
    # 같은 수가 세트 · 접촉 · 스위치 칸에 있을 뿐이면 그대로다 — 셋째 · 넷째 칸이 3 이면 Card 1 을 면 둘로 읽어 앞 칸을 새 번호로 바꿨다
    for name, card in (("*CONTACT_ENTITY 의 절점 세트", entity(1, 2, 40, 0)), ("*CONTACT_ENTITY 의 파트 세트", entity(1, 2, 40, 2)), ("*CONTACT_GEBOD_HEAD 의 절점 세트", gebod(1, 40, 0, "1.0")),
                       ("*CONTACT_GUIDED_CABLE_SET 의 파트 세트", ["*CONTACT_GUIDED_CABLE_SET", c10(5, 40, 0, "1.0", 0.1)]), ("★*CONTACT_INTERIOR 의 파트 세트", ["*CONTACT_INTERIOR", c10(40, 2, 3)]),
                       ("★*CONTACT_RIGID_SURFACE 의 파트 세트", ["*CONTACT_RIGID_SURFACE", c10(1, 40, 0, 3, 0.1, 0.1), c10(0), c10("1.0")]), ("★*CONTACT_RIGID_SURFACE 의 접촉 번호", ["*CONTACT_RIGID_SURFACE", c10(40, 1, 3, 7, 0.1, 0.1), c10(0), c10("1.0")]),
                       ("★*CONTACT_AUTO_MOVE 의 번호", ["*CONTACT_AUTO_MOVE", c10(40, 5, 3, 0, "0.0")]), ("★*CONTACT_1D 의 절점 세트", ["*CONTACT_1D", c10(40, 41, 3)])):
        rc, log, o, rep, d = run(f(card, (1, 2)))
        check("파트가 아닌 칸의 40 은 그대로 둔다 — " + name, rc == 0 and "\n".join(card) + "\n" in o.raw and card[0] not in log, (log, o and "\n".join(l for l in o.raw.splitlines() if l.startswith("*CONTACT"))))
    # 새 판 — 번호를 물려받으면 그대로 맞다. 새로 생긴 파트는 거기 없다고 말한다
    rc, log, o, rep, d = second_edition(lambda o: spg(2, 41, 3), old=titled(["die"]), new=titled(["die", "lid"]), base=deck(contact=False))
    check("★새 판 — *CONTACT_SPG 의 물려받은 번호는 그대로, 새로 생긴 파트가 빠졌다고 말한다", rc == 0 and c10(2, 41, 3) in o.raw and any("*CONTACT_SPG" in l and "새로 생긴 파트" in l for l in log.splitlines()), log)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    BIN = os.path.abspath(sys.argv[1])
    ROOT = tempfile.mkdtemp(prefix="place_fragment_")
    try:
        for part in (part_a, part_b, part_c, part_d, part_e, part_f, part_g, part_h, part_i, part_j, part_k, part_l, part_m, part_n, part_o, part_p, part_q, part_r, part_s, part_t, part_u):
            part()
    finally:
        shutil.rmtree(ROOT, ignore_errors=True)
    print()
    if FAILS:
        print("실패 %d 건" % len(FAILS))
        for f in FAILS:
            print(" - " + f)
        sys.exit(1)
    print("모두 통과")
