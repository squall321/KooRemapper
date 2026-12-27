# iga 수정 요청(12-28) 회귀 시험 — 재질 베끼기 · 칸 폭 · 상자 자릿수 · 차수 · 형상 점검 · 격자 후보
"""
사용: python3 tools/regress/test_iga_request_1228.py <KooRemapper 바이너리>

배경
  요청서의 인수 시험 T1 ~ T4 와, 점검하며 찾은 것이다. T1 · T3 과 T2 의 앞 절반은 12-24 판부터 이미 맞았다(지키는 시험이다).
  나머지는 12-27 판(`d7fbea2f`)에서 빨갛다.
    · 재질을 끝내 못 찾으면 물성이 0 인 *MAT_ELASTIC 을 쓰고 rc 0 이었다
    · 비워 둔 재질 카드(MAT_024 의 2 ~ 4 번)를 베낄 때 잃었다 — 뒤의 카드가 그 자리로 읽힌다
    · 카드 칸이 9 자, 상자 자리가 여섯 자리였다
    · pr 2 이상이면 상자의 절점을 늘리고 크기로 나누는 정제를 걸었다(Vol_I *IGA_REFINE_SOLID Remark 1 이 막는 꼴)
    · 떨어진 덩어리 · 매달린 조각 · 부피를 말하지 않았다
"""
import itertools
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], 0
MINI = """*KEYWORD
*PART
front
         1         1         1
*SECTION_SOLID
         1        13
*MAT_PIECEWISE_LINEAR_PLASTICITY
         1  2.70E-09   63100.0      0.33     126.2     631.0



*MAT_ELASTIC
    100234  1.00E-09    1000.0       0.3
*NODE
       1    -37.91636000     -0.01580523     -6.43905000
       2     37.91925000     -0.01580523     -6.43905000
       3    -37.91636000     83.63128000     -6.43905000
       4    -37.91636000     -0.01580523     -0.45623120
*ELEMENT_SOLID
       1       1       1       2       3       4       4       4       4       4
*END
"""
TARGET = "      - target_pid: 1\n        element_size: 1.0\n        ir: 0\n"


def check(name, cond, detail=""):
    global OKS
    print("  %-78s %s" % (name[:78], "OK" if cond else "FAIL"))
    if cond:
        OKS += 1
    else:
        FAILS.append("%s   %s" % (name, str(detail)[-600:]))


class Case:
    def __init__(self, binary):
        self.binary, self.d = binary, tempfile.mkdtemp(prefix="iga1228_")

    def run(self, deck, target=TARGET, extra="", cmd="assemble", before="", after="", side=None):
        """덱 하나를 돌려 (rc, 글, 산출 {이름: 글}) 을 준다."""
        for f in os.listdir(self.d):
            os.remove(os.path.join(self.d, f))
        with open(os.path.join(self.d, "m.k"), "w", encoding="utf-8") as f:
            f.write(deck)
        with open(os.path.join(self.d, "a.yaml"), "w", encoding="utf-8") as f:
            f.write("base_model: m.k\noutput: o\noperations:\n" + before + "  - type: iga\n" + extra + "    targets:\n" + target + after)
        for name, text in (side or {}).items():
            with open(os.path.join(self.d, name), "w", encoding="utf-8") as f:
                f.write(text)
        p = subprocess.run([self.binary, cmd, "a.yaml"], cwd=self.d, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        made = {f: open(os.path.join(self.d, f), encoding="utf-8").read() for f in sorted(os.listdir(self.d)) if f not in ("m.k", "a.yaml") and f not in (side or {})}
        return p.returncode, p.stdout + p.stderr, made


def block(text, kw):
    """그 키워드의 데이터 줄(주석을 뺀 줄 — 빈 줄은 남긴다)."""
    L, out, on = text.split("\n"), [], False
    for l in L:
        if l.startswith("*"):
            on = l.split()[0].upper() == kw
            continue
        if on and not l.startswith("$"):
            out.append(l)
    return out


def cells(line, w=10):
    return [line[i:i + w].strip() for i in range(0, len(line), w)]


def tet_deck(cubes, extra_nodes=()):
    """단위 정육면체들을 사면체 여섯씩으로 나눈 덱 — cubes 는 (x, y, z, 절점을 나눠 쓰는 무리)."""
    ids, nodes, els = {}, [], []

    def nid(p, group):
        if (p, group) not in ids:
            ids[p, group] = len(nodes) + 1
            nodes.append(p)
        return ids[p, group]

    for x, y, z, group in cubes:
        for perm in itertools.permutations(range(3)):
            p, path = [x, y, z], [(x, y, z)]
            for k in perm:
                p[k] += 1
                path.append(tuple(p))
            n = [nid(q, group) for q in path]
            sign = 1 if perm in ((0, 1, 2), (1, 2, 0), (2, 0, 1)) else -1
            els.append(n if sign > 0 else [n[0], n[2], n[1], n[3]])
    out = ["*KEYWORD", "*PART", "body", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SOLID", "%10d%10d" % (1, 13), "*MAT_ELASTIC", "%10d%10s%10s%10s" % (1, "7.85E-9", "210000.0", "0.3"), "*NODE"]
    out += ["%8d%16.8f%16.8f%16.8f" % ((i + 1,) + tuple(p)) for i, p in enumerate(nodes)]
    out += ["*ELEMENT_SOLID"] + ["%8d%8d" % (i + 1, 1) + "".join("%8d" % n for n in e + [e[3]] * 4) for i, e in enumerate(els)]
    return "\n".join(out + ["*END", ""])


def main():
    c = Case(os.path.abspath(sys.argv[1]))
    print("[재질]")
    rc, log, made = c.run(MINI)
    iga = made.get("o_iga_p1.k", "")
    mat = block(iga, "*MAT_PIECEWISE_LINEAR_PLASTICITY")
    check("T1 새 재질의 첫 10 칸은 `    100235` 이고 뒤 칸은 그대로다", rc == 0 and mat[:1] == ["    100235  2.70E-09   63100.0      0.33     126.2     631.0"], (rc, mat, log))
    check("비워 둔 2 ~ 4 번 카드를 잃지 않는다", len(mat) == 4 and not any(l.strip() for l in mat[1:]), mat)
    titled = MINI.replace("*MAT_PIECEWISE_LINEAR_PLASTICITY\n", "*MAT_PIECEWISE_LINEAR_PLASTICITY_TITLE\naluminium\n")
    rc, log, made = c.run(titled)
    mat = block(made.get("o_iga_p1.k", ""), "*MAT_PIECEWISE_LINEAR_PLASTICITY_TITLE")
    check("T2 제목 붙은 재질을 제목째 베낀다", rc == 0 and mat[:2] == ["aluminium", "    100235  2.70E-09   63100.0      0.33     126.2     631.0"] and len(mat) == 5, (rc, mat, log))
    for cmd in ("assemble", "iga"):
        rc, log, made = c.run(MINI.replace("         1         1         1\n", "         1         1         7\n"), cmd=cmd)
        check("T2 없는 재질 번호 — rc 1 · 산출 없음 · 까닭(%s)" % cmd, rc != 0 and not made and "MID 7" in log, (rc, sorted(made), log))
    rc, log, made = c.run(MINI.replace("*SECTION_SOLID\n", "*EOS_GRUNEISEN\n         5    1000.0\n\n*SECTION_SOLID\n").replace(
        "         1         1         1\n", "         1         1         1         5         0         0         0         3\n"))
    part = block(made.get("o_iga_p1.k", ""), "*PART")
    check("원 파트의 상태 방정식 · 열 재질 번호를 새 파트에도 적는다", rc == 0 and len(part) == 2 and cells(part[1]) == ["&id", "&secid", "&mid", "5", "0", "0", "0", "3"] and "EOSID 5" in log, (rc, part, log))
    rc, log, made = c.run(MINI.replace("*NODE\n", "*MAT_ADD_EROSION\n         1\n       0.1\n*NODE\n"))
    check("덧붙인 *MAT_ADD_EROSION 은 옮기지 않았다고 말한다", rc == 0 and re.search(r"\[WARN\].*MAT_ADD_EROSION", log) is not None, (rc, log))
    rc, log, made = c.run(MINI)
    check("덧붙인 카드가 없으면 그 말이 없다", rc == 0 and "MAT_ADD" not in log and "[WARN]" not in log, (rc, log))

    shells = "*SECTION_SHELL\n         2         2\n       1.0       1.0       1.0       1.0\n"
    rc, log, made2 = c.run(MINI.replace("*NODE\n", shells + "*NODE\n"))
    ids = dict(re.findall(r"^I(\w+)\s+(\d+)$", made2.get("o_iga_p1.k", ""), re.M))
    check("파트보다 섹션이 많은 덱 — 섹션 번호가 있는 것과 겹치지 않는다", rc == 0 and (ids["id"], ids.get("secid")) == ("2", "3"), (rc, ids, log))

    print("[다른 op 과 함께]")
    warp = "  - type: warpage\n    target_pid: 1\n    mode: deform\n    dat_file: w.dat\n"
    dat = {"w.dat": "5000 5000 5000\n" * 3}      # 5 mm 를 고르게 올린다
    rc, log, out = c.run(MINI, after=warp, side=dat)
    check("감싼 뒤에 파트를 옮기면 rc 1 · 산출 없음", rc != 0 and not out and "iga 항목을 맨 뒤로" in log, (rc, sorted(out), log))
    rc, log, out = c.run(MINI, before=warp, side=dat)
    z = re.search(r"^Rzmin\s+(\S+)", out.get("o_iga_p1.k", ""), re.M)
    check("옮긴 뒤에 감싸면 상자가 새 자리다", rc == 0 and z and abs(float(z[1]) + 1.43905) < 1e-6, (rc, z and z[0], log))
    rc, log, out = c.run(MINI, after="  - type: database\n    preset: drop\n")
    check("파트를 건드리지 않는 op 은 뒤에 와도 된다", rc == 0 and "o_iga_p1.k" in out, (rc, log))

    cards = ("*SET_PART_LIST\n         9\n         1\n*INITIAL_VELOCITY_GENERATION\n         1         2       0.0       0.0       0.0   -5000.0\n\n"
             "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE\n         1         5         3         3\n\n\n")
    rc, log, _ = c.run(MINI.replace("*NODE\n", cards + "*NODE\n"))
    m = re.search(r"\[WARN\] iga: PID 1 를 번호로 적은 카드에 새 IGA 파트\(PID 2\)는 들지 않는다 — (.*?)\. 초기", log)
    check("속도 · 접촉 · 파트 세트에 새 파트가 들지 않는다고 말한다", rc == 0 and m and set(m[1].split(" · ")) == {"*INITIAL_VELOCITY_GENERATION", "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE", "*SET_PART(번호 9)"}, (rc, m and m[1], log))
    rc, log, _ = c.run(MINI.replace("*NODE\n", cards.replace("         1         2       0.0", "         7         2       0.0").replace("         1         5         3         3", "         1         5         2         3").replace("9\n         1\n", "9\n         8\n") + "*NODE\n"))
    check("다른 파트의 카드에는 그 말이 없다", rc == 0 and "들지 않는다" not in log, log)

    print("[칸과 자릿수]")
    iga = made.get("o_iga_p1.k", "")
    par = block(iga, "*PARAMETER_LOCAL")
    check("T3 *PARAMETER 값이 모두 10 칸 안이다", len([l for l in par if l.strip()]) == 25 and all(len(l) == 20 and l[:10].strip() and l[10:].strip() for l in par if l.strip()), par)
    want = {"*IGA_SOLID": ("&id", "&id", 1, 1, 1, "&id"), "*SECTION_IGA_SOLID": ("&secid", 0, "&ir"), "*IGA_3D_NURBS_XYZ": ("&id", 2, 2, 2, 1, 1, 1)}
    for kw, w in want.items():
        got = [l for l in block(iga, kw) if l.strip()][:1]
        check("%s 의 칸은 10 자씩 오른쪽 맞춤이다" % kw, got == ["".join("%10s" % v for v in w)], got)
    vol = block(iga, "*IGA_DEV_VOLUME_XYZ")
    check("*IGA_DEV_VOLUME_XYZ 의 -1 은 여섯째 칸에서 끝난다", len(vol) >= 3 and len(vol[0]) == 60 and vol[0][50:].strip() == "-1" and cells(vol[1]) == ["&fepid"], vol)
    box = block(iga, "*IGA_3D_NURBS_XYZ")
    pts = [[float(l[i:i + 20]) for i in range(0, 80, 20)] for l in box[5:13]] if len(box) >= 13 else []
    lo, hi = (-37.91636 - 1, -0.01580523 - 1, -6.43905 - 1), (37.91925 + 1, 83.63128 + 1, -0.4562312 + 1)
    good = len(pts) == 8 and all(abs(p[k] - (hi if i >> k & 1 else lo)[k]) < 1e-9 for i, p in enumerate(pts) for k in range(3))
    check("상자의 자리는 유효 12 자리다", good, box)
    far = MINI.replace("     37.91925000", "   1237.91925012")
    rc, log, made = c.run(far)
    box = block(made.get("o_iga_p1.k", ""), "*IGA_3D_NURBS_XYZ")
    check("먼 자리도 소수 여덟째 자리까지 맞는다", rc == 0 and len(box) > 6 and abs(float(box[6][:20]) - 1238.91925012) < 1e-7, box[:7])

    print("[차수]")
    seen = {}
    for deg in (None, 1, 2, 3):
        t = TARGET + ("" if deg is None else "        pr: %d\n        ps: %d\n        pt: %d\n" % (deg, deg, deg))
        rc, log, made = c.run(MINI, t)
        text = made.get("o_iga_p1.k", "")
        seen[deg] = (rc, cells(block(text, "*IGA_3D_NURBS_XYZ")[0]) if rc == 0 else [], cells([l for l in block(text, "*IGA_REFINE_SOLID") if l.strip()][-1]) if rc == 0 else [], text)
    check("상자는 늘 절점 2 × 2 × 2 · 1 차다", all(v[1] == ["&id", "2", "2", "2", "1", "1", "1"] for v in seen.values()), [v[1] for v in seen.values()])
    check("바라는 차수는 정제 카드의 목표 차수다(2 가 가장 낮다)", [v[2] for v in seen.values()] == [["2"] * 3, ["2"] * 3, ["2"] * 3, ["3"] * 3], [v[2] for v in seen.values()])
    check("pr 2 의 산출은 적지 않은 때와 같다", seen[2][3] == seen[None][3], "")
    for styp in (0, 3, 4):
        rc, log, _ = c.run(MINI, TARGET + "        styp: %d\n" % styp)
        check("styp %d — %s" % (styp, "말이 없다" if styp == 4 else "[WARN]"), rc == 0 and (re.search(r"\[WARN\].*styp", log) is not None) == (styp != 4), log)

    print("[형상 점검]")
    one = [(x, 0, 0, 0) for x in range(3)]
    shape = {
        "한 덩어리": (one, None, "", 3),
        "떨어진 둘": (one + [(5, 0, 0, 0)], 2, "떨어짐", 4),
        "변으로만": (one + [(3, 1, 0, 0)], 2, "변으로만", 4),
        "절점으로만": (one + [(3, 1, 1, 0)], 2, "절점으로만", 4),
        "맞닿았지만 절점이 따로": (one + [(3, 0, 0, 1)], 2, "떨어짐", 4),
    }
    for name, (cubes, lumps, word, volume) in shape.items():
        rc, log, made = c.run(tet_deck(cubes))
        m = re.search(r"\[WARN\].*한 덩어리가 아니다\. (\d+) 덩어리다 — 부피 ([\d.]+)\(요소 (\d+) 개, 가운데 \(1\.5, 0\.5, 0\.5\).*?/ 부피 ([\d.]+)\(요소 (\d+) 개, 가운데 \(([^)]*)\), (변으로만|절점으로만|떨어짐)", log)
        got = m and (int(m[1]), float(m[2]), int(m[3]), float(m[4]), int(m[5]), m[7])
        check("T4 %s — %s" % (name, "말이 없다" if lumps is None else "수 · 부피 · 요소 수 · 붙은 꼴"),
              rc == 0 and ((lumps is None and not m and "[WARN]" not in log) or got == (lumps, 3.0, 18, 1.0, 6, word)), (rc, got, log))
        check("   부피 %d 와 겉면이 감싼 부피가 같다" % volume, re.search(r"부피 %d\(요소 %d 개\).*감싼 부피 %d · 차이 0 %%" % (volume, volume * 6, volume), log) is not None, log)
        check("   면이 둘이 아닌 변 %s" % ("하나" if word == "변으로만" else "없음"), len(re.findall(r"변이 1 개 있다", log)) == (word == "변으로만") and ("면이 둘이 아닌 변" in log) == (word == "변으로만"), log)
    flipped = tet_deck(one).split("\n")
    at = flipped.index("*ELEMENT_SOLID") + 1
    e = [flipped[at][i:i + 8] for i in range(0, 80, 8)]
    flipped[at] = "".join(e[:2] + [e[3], e[2]] + e[4:])
    rc, log, _ = c.run("\n".join(flipped))
    check("차례가 뒤집힌 요소 하나 — 말한다. 부피는 그대로다", rc == 0 and "음수인 요소가 1 개" in log and "감싼 부피 3 · 차이 0 %" in log, log)
    # 정육면체를 가운데 절점과 겉면 삼각형 열둘로 나누고, 가운데 절점을 윗면 밖(z 1.2)으로 옮겼다 — 요소 부피의 합 1.13333, 겉면이 감싼 부피 1
    P8 = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1), (0.5, 0.5, 1.2)]
    quads = [(1, 4, 3, 2), (5, 6, 7, 8), (1, 2, 6, 5), (2, 3, 7, 6), (3, 4, 8, 7), (4, 1, 5, 8)]
    tets = [t for q in quads for t in ((q[0], q[2], q[1]), (q[0], q[3], q[2]))]
    fold = MINI.split("*NODE")[0] + "*NODE\n" + "".join("%8d%16.8f%16.8f%16.8f\n" % ((i + 1,) + p) for i, p in enumerate(P8)) + "*ELEMENT_SOLID\n" + \
        "".join("%8d%8d" % (i + 1, 1) + "".join("%8d" % n for n in t + (9,) * 5) + "\n" for i, t in enumerate(tets)) + "*END\n"
    rc, log, _ = c.run(fold)
    check("접힌 요소 — 두 부피가 11.8 % 다르다고 말한다", rc == 0 and "음수인 요소가 2 개" in log and "부피 1.13333(요소 12 개)" in log and "감싼 부피 1 · 차이 -11.7647 %" in log and
          re.search(r"\[WARN\].*-11\.7647 % 다르다", log) is not None, log)
    hexa = MINI.split("*NODE")[0] + "*NODE\n" + "".join("%8d%16.8f%16.8f%16.8f\n" % (i + 1, x, y, z) for i, (z, y, x) in enumerate(itertools.product((0, 1), (0, 1), (0, 1, 2)))) + \
        "*ELEMENT_SOLID\n" + "".join("%8d%8d" % (k + 1, 1) + "".join("%8d" % (n + k) for n in (1, 2, 5, 4, 7, 8, 11, 10)) + "\n" for k in (0, 1)) + "*END\n"
    rc, log, _ = c.run(hexa)
    check("육면체 둘 — 부피 2 · 한 덩어리", rc == 0 and "[WARN]" not in log and re.search(r"부피 2\(요소 2 개\).*감싼 부피 2 · 차이 0 %", log) is not None, log)

    print("[격자 후보]")
    plain = c.run(MINI)[2]
    for cmd, extra in itertools.product(("assemble", "iga"), ("    scan_element_size: [1.0, 1.5]\n    scan_offset: [0.95, 1.1, 2.0]\n",
                                                             "    scan_element_size:\n    - 1.0\n    - 1.5\n    scan_offset:\n    - 0.95\n    - 1.1\n    - 2.0\n")):
        rc, log, made = c.run(MINI, extra=extra, cmd=cmd)
        tags = ["_c%02d" % k for k in range(1, 7)]
        names = sorted(["o.k", "o_candidates.csv"] + ["o%s.k" % t for t in tags] + ["o%s_iga_p1.k" % t for t in tags])
        check("여섯 벌의 파일 이름(%s · %s)" % (cmd, "한 줄" if "[" in extra else "여러 줄"), rc == 0 and sorted(made) == names, (rc, sorted(made), log))
        if sorted(made) != names:
            continue
        rows = [l.split(",") for l in made["o_candidates.csv"].split()]
        check("   표의 짝", rows[0] == ["candidate", "deck", "element_size", "offset", "cells"] and
              [r[1:4] for r in rows[1:]] == [["o_c%02d.k" % (i + 1), s, o] for i, (s, o) in enumerate(itertools.product(("1", "1.5"), ("0.95", "1.1", "2")))], rows)
        got = [(float(re.search(r"^Rrr\s+(\S+)", made["o%s_iga_p1.k" % t], re.M)[1]), float(re.search(r"^Rofr\s+(\S+)", made["o%s_iga_p1.k" % t], re.M)[1])) for t in tags]
        check("   파일마다 제 크기와 여백", got == list(itertools.product((1.0, 1.5), (0.95, 1.1, 2.0))), got)
        check("   후보 덱은 산출 덱과 제 IGA 파일을 끌어온다", all([l.strip() for l in made["o%s.k" % t].split("\n") if l and l[0] != "$"] ==
              ["*KEYWORD", "*INCLUDE", "o.k", "*INCLUDE", "o%s_iga_p1.k" % t, "*END"] for t in tags), made["o_c01.k"])
        check("   산출 덱에는 IGA 인클루드가 없고 나머지는 그대로다", "iga_p" not in made["o.k"] and made["o.k"] == re.sub(r"\*INCLUDE\n o_iga_p1\.k\n", "", plain["o.k"]), made["o.k"])
    rc, log, made = c.run(MINI, extra="    scan_offset: 1.0\n")
    check("수 하나만 적어도 된다", rc == 0 and "o_c01.k" in made and "o_c02.k" not in made, (rc, sorted(made), log))
    rc, log, made = c.run("*KEYWORD 200M NCPU=2\n" + MINI.split("\n", 1)[1], extra="    scan_offset: [1.0]\n")
    check("후보 덱의 *KEYWORD 줄은 산출 덱의 것이다", rc == 0 and made.get("o_c01.k", "").startswith("*KEYWORD 200M NCPU=2\n"), made.get("o_c01.k"))
    bad = {"0 인 크기": ("    scan_element_size: [1.0, 0]\n", TARGET), "음수 여백": ("    scan_offset: [-1]\n", TARGET), "글자": ("    scan_offset: [a]\n", TARGET), "빈 목록": ("    scan_offset: []\n", TARGET),
           "백 벌": ("    scan_offset: [%s]\n" % ", ".join(map(str, range(100))), TARGET), "축마다 다른 크기와 함께": ("    scan_element_size: [1, 2]\n", TARGET + "        element_size_r: 2\n"),
           "배율과 함께": ("    scan_offset: [1, 2]\n", TARGET + "        bbox_scale: 1.2\n")}
    for name, (extra, target) in bad.items():
        for cmd in ("assemble", "iga"):
            rc, log, made = c.run(MINI, target, extra, cmd)
            check("거절 — %s(%s)" % (name, cmd), rc != 0 and not made and "scan_" in log, (rc, sorted(made), log))

    shutil.rmtree(c.d, ignore_errors=True)
    print("\n%d OK · %d FAIL" % (OKS, len(FAILS)))
    for f in FAILS:
        print("FAIL " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
