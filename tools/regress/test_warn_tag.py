#!/usr/bin/env python3
# 바이너리의 경고 줄이 모두 글머리 [WARN] 인지(플랫폼이 그 줄만 작업 경고로 올린다) 보는 회귀 시험
"""경고 줄의 글머리(2026-12-23 · 사용자 결정 「모든 단계의 [WARN] 줄을 작업의 경고 목록에 싣는다」).

왜 이 시험이 있나.

  플랫폼은 로그에서 글머리가 `[WARN]` 인 줄만 작업의 경고 목록에 싣는다. 경고 약 30 곳이 `[WARNING] …` · `[matdb] WARNING: …` ·
  `FormStrain: WARNING - …` 꼴이라 그 결정에서 빠졌다 — 묶인 접촉이 없어 겉면 전체에 하중을 걸었다는 말, 고른 재질이 하나도 없다는 말,
  빈 세트의 강체 요소를 건너뛰었다는 말이 로그에만 남았다.

무엇을 보나.
  A 소스의 글(문자열)에 `WARNING` 이 없다 — 덱에 쓰는 주석 카드(`$ WARNING: …`) 하나는 뺀다
  B 돌려서 잰다 — 같은 경고가 글머리 `[WARN]` 한 줄로 **한 번** 나오고 `WARNING` 이라는 낱말은 없다
  C 두께 식이 0 이하인 절점은 절점마다 한 줄이 아니라 한 줄로 모아 말한다(작업 경고는 앞 20 줄까지만 싣는다)
  D 합치지 않는 파트의 재질(E 칸이 0)은 경고가 아니다 — 합치는 재질을 못 읽으면 rc 1 이 말한다

usage: test_warn_tag.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HEAD = re.compile(r"^\s*(?:\[INFO\]\s*)*\[WARN\]\s*(.*)$")   # 플랫폼 app/runner/log_warnings.py 의 글머리와 같은 뜻
FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-700:]))
    print("  %-110s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def f10(*v):
    return "".join("%10s" % x for x in v)


def plate(nid, eid, pid, n, z0, z1, scale=1.0):
    """n × n 육면체 판 — (절점 줄, 요소 줄)"""
    at = lambda i, j, k: nid + i + (n + 1) * j + (n + 1) ** 2 * k
    N = ["%8d%16.6f%16.6f%16.6f" % (at(i, j, k), i * scale, j * scale, (z0, z1)[k]) for k in (0, 1) for j in range(n + 1) for i in range(n + 1)]
    E = ["%8d%8d" % (eid + i + n * j, pid) + "".join("%8d" % at(i + a, j + b, k) for k in (0, 1) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1)))
         for j in range(n) for i in range(n)]
    return N, E


PART = lambda pid, title, sec, mid: ["*PART", title, f10(pid, sec, mid)]
MAT = lambda mid, title="", e="210000.0": ["*MAT_ELASTIC_TITLE", title, f10(mid, "7.85E-9", e, "0.3")] if title else ["*MAT_ELASTIC", f10(mid, "7.85E-9", e, "0.3")]


MAT024 = ["*MAT_PIECEWISE_LINEAR_PLASTICITY", f10(1, "7.85E-9", "210000.0", "0.3", "200.0", "1000.0"), "", "", ""]


def solids(extra=(), parts=None, mats=None, gap=0.0):
    """맞닿은 판 둘(PID 1 · 2) — 절점은 나누지 않는다"""
    a, b = plate(1, 1, 1, 2, 0.0, 1.0), plate(101, 101, 2, 2, 1.0 + gap, 2.0 + gap)
    L = ["*KEYWORD", "*NODE"] + a[0] + b[0] + ["*ELEMENT_SOLID"] + a[1] + b[1]
    L += parts or (PART(1, "low", 1, 1) + PART(2, "high", 1, 2))
    return "\n".join(L + ["*SECTION_SOLID", f10(1, 1)] + (mats or MAT(1) + MAT(2)) + list(extra) + ["*END", ""])


def shells(z=lambda x, y: 0.0, n=4, order=lambda i, q: q, extra=(), elform=2, mat=None):
    """n × n 셸 판(PID 1)"""
    at = lambda i, j: 1 + i + (n + 1) * j
    L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (at(i, j), i, j, z(i, j)) for j in range(n + 1) for i in range(n + 1)] + ["*ELEMENT_SHELL"]
    for j in range(n):
        for i in range(n):
            L.append("%8d%8d" % (1 + i + n * j, 1) + "".join("%8d" % q for q in order(i + n * j, [at(i, j), at(i + 1, j), at(i + 1, j + 1), at(i, j + 1)])))
    return "\n".join(L + PART(1, "plate", 1, 1) + ["*SECTION_SHELL", f10(1, elform), f10("0.5", "0.5", "0.5", "0.5")] + (mat or MAT(1)) + list(extra) + ["*END", ""])


def rings(first):
    """동심 고리 둘(PID 1 · 2) — first 가 PID 1 의 반지름"""
    import math
    L, E, nid, eid = [], [], 0, 0
    for pid, r in ((1, first), (2, 15.0 - first)):
        for k in (0, 1):
            for rr in (r, r + 1.0):
                for a in range(12):
                    nid += 1
                    L.append("%8d%16.6f%16.6f%16.6f" % (nid, rr * math.cos(math.pi * a / 6), rr * math.sin(math.pi * a / 6), k))
        base = 48 * (pid - 1)
        q = lambda k, o, a: base + 1 + 24 * k + 12 * o + a % 12
        for a in range(12):
            eid += 1
            E.append("%8d%8d" % (eid, pid) + "".join("%8d" % v for k in (0, 1) for v in (q(k, 0, a), q(k, 1, a), q(k, 1, a + 1), q(k, 0, a + 1))))
    return "\n".join(["*KEYWORD", "*NODE"] + L + ["*ELEMENT_SOLID"] + E + PART(1, "a", 1, 1) + PART(2, "b", 1, 1) + ["*SECTION_SOLID", f10(1, 1)] + MAT(1) + ["*END", ""])


def dat(rows):
    return "\n".join(" ".join("%g" % v for v in r) for r in rows) + "\n"


BUMP = [[(i - 2) ** 2 * (j - 2) ** 2 * 1.0 for i in range(5)] for j in range(5)]
OFFSET = ("model: m.k\noutput: o\nsource_pid: 1\noffset_direction: %s\nthickness: %s\nnum_layers: 1\nconnection_mode: %s\nelement_type: %s\n"
          "material_card: |\n  *MAT_ELASTIC\n  $#     mid        ro         e        pr\n       @MID@   7.8E-9    1000.0       0.3\n")
WARP = ("base_model: m.k\noutput: o\nmaterial:\n  E: 210000\n  nu: 0.3\noperations:\n  - type: warpage\n    target_pid: 1\n    dat_file: w.dat\n    plane: xy\n"
        "    deflection_axis: +z\n    unit: %s\n    mode: %s\n    morph_factor: %s\n")
DET = "      - action: detect\n        type: tied\n        auto_create: true\n        tolerance: 0.1\n"
FACE = ("      - action: create\n        type: tied\n        slave: { pid: 1, facing: true, as_segment: true }\n        master: { pid: 2, facing: true, as_segment: true }\n"
        "        tolerance: 0.01\n")
ASM = "base_model: m.k\noutput: o\noperations:\n"
CONTACT = ASM + "  - type: contact\n    actions:\n"
IMPL = ["*CONTROL_IMPLICIT_GENERAL", f10(1, "0.1")]
OPT = "model: m.k\noutput: o.k\npids: [1]\n"
ALE = "model: m.k\noutput: o.k\nale_parts:\n  - pid: 1\n    material: water\nelform: 11\n"
CNRB = "model: m.k\noutput: o.k\nE: 200000.0\nPR: 0.3\nRHO: 7.85e-9\n"


def cnrb(cards):
    a = plate(1, 1, 1, 3, 0.0, 1.0)
    return "\n".join(["*KEYWORD", "*NODE"] + a[0] + ["*ELEMENT_SOLID"] + a[1] + PART(1, "p", 1, 1) + ["*SECTION_SOLID", f10(1, 1)] + MAT(1) + cards + ["*END", ""])


def nodeset(sid, ids):
    return ["*SET_NODE_LIST", f10(sid)] + [f10(*ids[k:k + 8]) for k in range(0, len(ids), 8)]


TERM = ["*CONTROL_TERMINATION", f10("0.01")]

# 이름 → (명령, 설정, 덱, 곁 파일, 경고에 든 글, 그 글이 나와야 하는 줄 수)
CASES = {
    "matdb — 고른 재질이 없다": ("matdb", "model: m.k\noutput: o\nmaterials:\n  - match: Nothing\n", solids(mats=MAT(1, "zz one") + MAT(2, "zz two")), {}, "No materials matched", 1),
    "matdb — DB 에 짝이 없는 재질 셋 · 한 줄": ("matdb", "model: m.k\noutput: o\nmaterials:\n  - match_part: low\n    match: Copper\n",
        solids(parts=PART(1, "low", 1, 1) + PART(2, "high", 1, 2) + PART(3, "e3", 1, 3) + PART(4, "e4", 1, 4), mats=MAT(1) + MAT(2, "zz two") + MAT(3, "zz three") + MAT(4, "zz four")), {},
        "No DB match for 3 material(s), left as they are: MID=2 (zz two), 3 (zz three), 4 (zz four)", 1),
    "matdb — 파트의 MID 를 정의한 재질이 없다": ("assemble", ASM + "  - type: matdb\n    target_pid: 2\n    materials:\n      - match: Copper\n        mid: 2\n", solids(mats=MAT(1)), {}, "PID 2 의 MID 2 을 정의한 재질이 덱에 없다", 1),
    "matdb — 열 카드가 없는 DB 재질": ("matdb", "model: m.k\noutput: o\nmaterials:\n  - match_part: low\n    match: OCA Rigid High Bond\n    thermal: true\n", solids(), {}, "No thermal card for DB MID=", 1),
    "matdb — 새 MID 로 옮길 때 *MAT_ADD_*": ("assemble", ASM + "  - type: matdb\n    target_pid: 1\n    materials:\n      - match: Copper\n        mid: 1\n",
        solids(parts=PART(1, "low", 1, 1) + PART(2, "high", 1, 1), mats=MAT(1) + ["*MAT_ADD_EROSION", f10(1), f10("0.0")]), {}, "*MAT_ADD_* 카드 1 장은 새 MID 로 베끼지 않았다", 1),
    "assemble contact — 모르는 형": ("assemble", CONTACT + "      - action: create\n        type: bogus\n        slave: { pid: 1 }\n        master: { pid: 2 }\n", solids(), {}, "is not a known contact keyword", 1),
    "assemble contact detect — 고른 파트가 없다": ("assemble", CONTACT + DET + "        include: [1]\n", solids(), {}, "no target parts matched", 1),
    "assemble contact detect — 파트가 하나": ("assemble", CONTACT + DET + "        scope: all\n", shells(), {}, "Less than 2 parts for detection", 1),
    "assemble contact facing — 마주 보는 면이 없다": ("assemble", CONTACT + FACE, solids(gap=5.0), {}, "No facing segments between PID 1 and PID 2", 1),
    "load tied — 묶인 접촉이 없다": ("load", "model: m.k\noutput: o.k\nloads:\n  - part: 1\n    mode: pressure\n    value: 1.0\n    direction: [0, 0, 1]\n    angle: 180.0\n    select: tied\n    curve:\n      - [0.0, 0.0]\n      - [0.01, 1.0]\n",
        solids(), {}, "No tied contacts found for PID=1", 1),
    "offset 솔리드 — 가는 요소": ("offset", OFFSET % ("+z", "0.04", "none", "solid"), solids(), {}, "elements with aspect ratio >", 1),
    "offset 솔리드 — 비틀린 면": ("offset", OFFSET % ("+z", "1.0", "none", "solid"), shells(z=lambda x, y: 1.5 * ((x + y) % 2)), {}, "elements with warping >", 1),
    "offset both 의 셸 층 tied": ("offset", OFFSET % ("both", "1.0", "tied", "shell"), solids(), {}, "의 셸 층은 묶지 않는다", 1),
    "warpage — morph_factor 20": ("assemble", WARP % ("um", "deform", "20"), shells(), {"w.dat": dat(BUMP)}, "morph_factor > 10.0", 1),
    "warpage — 고른 자료": ("assemble", WARP % ("um", "deform", "1"), shells(), {"w.dat": dat([[1.0] * 5] * 5)}, "nearly constant", 1),
    "formstrain — 감김이 엇갈린 셸": ("assemble", ASM + "  - type: formstrain\n    target_pid: 1\n", shells(z=lambda x, y: 0.2 * x * x, order=lambda i, q: q[::-1] if i % 3 == 0 else q, mat=MAT024), {}, "inconsistent normal pairs", 1),
    "wrap — 안쪽이 아닌 차례": ("wrap", "model: m.k\noutput: o\ntarget_pid: [1, 2]\naxis: z\ncenter: [0, 0]\ntension: 100.0\nmaterial:\n  E: 210000.0\n  nu: 0.3\n", rings(10.0), {}, "has smaller radius than PID 1", 1),
    "cnrb2solid — 빈 세트": ("cnrb2solid", CNRB, cnrb(["*CONSTRAINED_NODAL_RIGID_BODY", f10(9, 0, 77)]), {}, "NSID=77 not found or empty", 1),
    "cnrb2solid — 절점이 셋": ("cnrb2solid", CNRB, cnrb(nodeset(77, [1, 2, 3]) + ["*CONSTRAINED_NODAL_RIGID_BODY", f10(9, 0, 77)]), {}, "has too few nodes (3)", 1),
    "cnrb2solid — 한 층": ("cnrb2solid", CNRB + "axis_direction: z\n", cnrb(nodeset(77, [1, 2, 3, 4, 5, 6, 7, 8]) + ["*CONSTRAINED_NODAL_RIGID_BODY", f10(9, 0, 77)]), {}, "has only 1 Z-level", 1),
    "ale — 있던 카드 셋 · 폭발 재질에 기폭이 없다": ("ale", ALE.replace("water", "tnt"), solids(extra=["*CONTROL_ALE", f10(1), "*ALE_MULTI-MATERIAL_GROUP", f10(1, 1), "*ALE_REFERENCE_SYSTEM_GROUP", f10(1)]), {}, None, 4),
    "implicit — ENDTIM 0 · 있던 카드 · ELFORM 16": ("implicit", "model: m.k\noutput: o.k\n", shells(elform=16, extra=["*CONTROL_TERMINATION", f10("0.0")] + IMPL), {}, None, 3),
    "implicit — *CONTROL_TERMINATION 이 없다": ("implicit", "model: m.k\noutput: o.k\n", solids(), {}, "*CONTROL_TERMINATION not found", 1),
    "modal — 있던 카드 · ELFORM 16": ("modal", "model: m.k\noutput: o.k\n", shells(elform=16, extra=TERM + IMPL), {}, None, 2),
    "optimize — DT2MS · 부피 점성 · SSTYP 0": ("optimize", OPT, solids(extra=TERM + ["*CONTROL_TIMESTEP", f10("0.0", "0.9", 0, "0.0", "-1e-7"), "*CONTROL_BULK_VISCOSITY", f10("1.0", "0.1"),
        "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE", f10(1, 5, 3, 0), "", ""]), {}, None, 3),
    "stabilize — 요소 삭제를 묻는다": ("stabilize", "model: m.k\noutput: o.k\nlevel: 1\nerode: 11\n", solids(extra=TERM), {}, "ERODE=11 will allow element deletion", 1),
}


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])

    print("[A 소스의 글]")
    bad, seen = [], 0
    for base, _, names in os.walk(os.path.join(REPO, "src")):
        for n in names:
            if not n.endswith((".cpp", ".h")):
                continue
            for i, l in enumerate(open(os.path.join(base, n), encoding="utf-8", errors="replace"), 1):
                if l.lstrip().startswith("//"):
                    continue
                seen += 1
                if any("WARNING" in s and not s.startswith('"$ WARNING') and "GEOMETRY WARNING" not in s for s in re.findall(r'"(?:[^"\\]|\\.)*"', l)):
                    bad.append("%s:%d" % (n, i))
    check("A 소스(%s)의 문자열에 WARNING 이 없다 — 덱에 쓰는 `$ WARNING` 주석은 뺀다" % ("%d 줄" % seen if seen else "없음"), seen > 100000 and not bad, (seen, bad))

    root = tempfile.mkdtemp(prefix="warntag_")
    os.makedirs(os.path.join(root, "materials"))

    def run(k, cmd, yaml, deck, files):
        d = os.path.join(root, "c%02d" % k)
        os.makedirs(d)
        for n, t in {"m.k": deck, "c.yaml": yaml, **files}.items():
            with open(os.path.join(d, n), "w", encoding="utf-8") as f:
                f.write(t)
        p = subprocess.run([binary, cmd, "c.yaml"], cwd=d, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
        return p.returncode, p.stdout + p.stderr

    try:
        print("[B 돌려서]")
        for k, (name, (cmd, yaml, deck, files, say, want)) in enumerate(CASES.items()):
            rc, out = run(k, cmd, yaml, deck, files)
            warns = [m.group(1) for m in map(HEAD.match, out.splitlines()) if m]
            hit = [w for w in warns if say is None or say in w]
            check("B %s — [WARN] 줄 %s · WARNING 없음" % (name, "%d" % want if want else "≥ 1"),
                  rc == 0 and "WARNING" not in out and (len(hit) == want if want else hit) and (say is not None or len(set(hit)) == want), (rc, warns, out[-900:]))

        print("[C 두께 식]")
        rc, out = run(90, "offset", (OFFSET % ("+z", "1.0", "none", "solid")).replace("thickness: 1.0", "thickness: 1.0\nthickness_formula: x - 2"), shells(), {})
        hit = [m.group(1) for m in map(HEAD.match, out.splitlines()) if m and "thickness formula" in m.group(1)]
        check("C 0 이하인 절점 15 개를 한 줄로 — 수와 첫 절점", rc == 0 and len(hit) == 1 and " 15 node(s)" in hit[0] and "1, 2, 3, 6, 7, 8, " in hit[0], (rc, hit, out[-500:]))

        print("[D merge 가 훑은 재질]")
        rc, out = run(91, "assemble", ASM + "  - type: merge\n    target_pids: [1, 2]\n    direction: z\n", solids(mats=MAT(1) + MAT(2) + MAT(9, "", "0.0")), {})
        warns = [m.group(1) for m in map(HEAD.match, out.splitlines()) if m]
        check("D 합치지 않는 재질 9(E 0)는 경고가 아니다", rc == 0 and not any("9" in w for w in warns) and "WARNING" not in out, (rc, warns, out[-600:]))
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print()
    if FAILS:
        print("FAIL %d (OK %d)" % (len(FAILS), len(OKS)))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
