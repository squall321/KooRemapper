#!/usr/bin/env python3
# 파트 지정 전수 회귀 시험 — op 마다 하나 · 여럿 · 범위 · 블록 목록 · 없는 PID, 그리고 restack 의 보간 구속 세트
"""파트 지정(target_pid · target_pids)을 모든 op 이 파트마다(2026-12-22 · 사용자 결정 「모두 파트마다 돌린다」).

왜 이 시험이 있나.

  ① replace · squeeze · restack · indent · disconnect · extract_surface 는 여럿을 적으면 **마지막 하나만** 고쳤다(rc 0).
  ② matdb · hfdamp 는 파트를 적어도 **덱 전체**에 적용했다(rc 0). offset · matswap · iga(항목 바로 아래)는 제 키만 읽었다.
  ③ restack 이 지운 절점을 보간 구속(ITYP 1)의 독립 절점 세트가 품으면 세트에서 말없이 빼고 rc 0 이었다.

기준 — 여럿을 적은 산출이 assemble 항목을 파트마다 하나씩 적은 산출과 **바이트까지** 같다(three_layer.k 의 파트 1 · 2 · 3 은 면을 함께
쓰는 이웃이다). 묶음으로 도는 op(bend · warpage · wrap · merge · fillet · hex20 · tet10 · elform · matswap · matdb · hfdamp)은 목록이 한 묶음이라
바이트 기준 대신 고른 파트만 바뀌는지를 본다.

usage: test_pid_selection.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap

sys.dont_write_bytecode = True

KR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EX = os.path.join(KR, "examples")
FAILS = []
THREE = open(os.path.join(EX, "merge", "three_layer.k"), encoding="utf-8").read()
MAT = "      *MAT_ELASTIC\n      $#     mid        ro         e        pr\n        MID001  7.85E-09    210000       0.3\n"
DATE = re.compile(rb"\d{4}-\d\d-\d\d[ T]\d\d:\d\d(:\d\d)?")


def check(name, cond, detail=""):
    print("  %-118s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s%s" % (name, ("   " + str(detail).strip()[:600]) if detail else ""))


def f10(*a):
    return "".join("%10s" % x for x in a)


def hexes(n=4, kw="*KEYWORD", w=10):
    """z 로 쌓은 육면체 n 개(1 × 1 × 1 · 파트 1 … n — 이웃끼리 면을 함께 쓴다)의 절점 · 요소 줄"""
    out = [kw, "*NODE"]
    for i, (z, y, x) in enumerate((z, y, x) for z in range(n + 1) for y in (0, 1) for x in (0, 1)):
        out.append(("%20d" if w == 20 else "%8d") % (i + 1) + ("%20.6f" if w == 20 else "%16.6f") * 3 % (x, y, z))
    out.append("*ELEMENT_SOLID")
    for k in range(n):
        ids = [4 * k + q for q in (1, 2, 4, 3, 5, 6, 8, 7)]
        if w == 20:
            out += ["%20d%20d" % (k + 1, k + 1), "".join("%20d" % v for v in ids + [0, 0])]
        else:
            out.append("%8d%8d" % (k + 1, k + 1) + "".join("%8d" % v for v in ids))
    return out


def bent_two():
    """굽은 셸 덱(examples/formstrain 의 상자)의 요소 끝 1/4 을 새 파트 2 로 — formstrain 이 재는 덱"""
    t = open(os.path.join(EX, "formstrain", "shield_can.k"), encoding="utf-8").read().split("\n")
    out, kw, k, n = [], "", 0, 0
    for l in t:
        if l.startswith("*"):
            kw = l.strip().upper()
        elif kw.startswith("*ELEMENT_SHELL") and l.strip() and not l.startswith("$"):
            n += 1
    for l in t:
        if l.startswith("*"):
            if l.strip().upper() == "*END":
                out += ["*PART", "second half", f10(2, 1, 1)]
            kw = l.strip().upper()
        elif kw.startswith("*ELEMENT_SHELL") and l.strip() and not l.startswith("$"):
            k += 1
            if k > 3 * n // 4:
                l = l[:8] + "%8d" % 2 + l[16:]
        out.append(l)
    return "\n".join(out)


class Box:
    def __init__(self, binary):
        self.b = binary
        self.top = tempfile.mkdtemp(prefix="pidsel_")

    def run(self, cmd, text, deck, files=None):
        d = tempfile.mkdtemp(dir=self.top)
        with open(os.path.join(d, "m.k"), "w", encoding="utf-8") as f:
            f.write(deck)
        for n, t in (files or {}).items():
            with open(os.path.join(d, n), "w", encoding="utf-8") as f:
                f.write(t)
        with open(os.path.join(d, "a.yaml"), "w", encoding="utf-8") as f:
            f.write(text)
        p = subprocess.run([self.b, cmd, "a.yaml"], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
        blob = {}
        for n in sorted(os.listdir(d)):
            if n.startswith("o") and os.path.isfile(os.path.join(d, n)):
                blob[n] = DATE.sub(b"D", open(os.path.join(d, n), "rb").read())
        return Out(p.returncode, p.stdout + p.stderr, blob)

    def asm(self, items, deck, files=None, head=""):
        return self.run("assemble", "base_model: m.k\noutput: o\n" + head + "operations:\n" + "".join(items) + "material:\n  E: 210000.0\n  nu: 0.3\n",
                        deck, files)


class Out:
    def __init__(self, rc, text, files):
        self.rc, self.text, self.files = rc, text, files
        self.k = files["o.k"].decode("utf-8", "replace") if "o.k" in files else None

    def lines(self):
        return self.k.split("\n") if self.k is not None else []


def item(op, sel, body):
    return "  - type: %s\n%s%s" % (op, sel, body)


def one(n):
    return "    target_pid: %s\n" % n


def many(v):
    return "    target_pids: %s\n" % v


def blk(ids):
    return "    target_pids:\n" + "".join("      - %d\n" % i for i in ids)


def blocks(k):
    """[(키워드, 데이터 줄들)]"""
    out = []
    for l in k.split("\n"):
        if l.startswith("*"):
            out.append((l.strip().upper(), []))
        elif out and l.strip() and not l.startswith("$"):
            out[-1][1].append(l)
    return out


def mids(k, w=10):
    """PID → MID(*PART 의 제목 · 데이터 줄 짝)"""
    out = {}
    for kw, rows in blocks(k):
        if kw == "*PART":
            for i in range(1, len(rows), 2):
                out[int(rows[i][:w])] = int(rows[i][2 * w:3 * w])
    return out


def eids_by_pid(k):
    out = {}
    for kw, rows in blocks(k):
        if kw.startswith("*ELEMENT_S"):
            for r in rows:
                out.setdefault(int(r[8:16]), []).append(r)
    return out


# 하나만 받던 op 과 파트마다 돌던 op — (이름, 본문, 덱)
def per_part_cases():
    sh = tuple(os.path.join(KR, "tests", n) for n in ("test_shell_flat.k", "test_shell_bent.k"))
    layers = ("    direction: z\n    pid_refs: warn\n    layers:\n      - title: A\n        thickness: 1.0\n        num_elements: 2\n"
              "        material_card: |\n" + textwrap.indent(MAT, "    "))
    return [
        ("replace", "    detail_flat: %s\n    shell_bent: %s\n" % sh, THREE),
        ("squeeze", "    eps_x: 0.0\n    eps_y: 0.0\n    eps_z: 0.01\n", THREE),
        ("restack", layers, THREE),
        ("indent", "    plane: xy\n    direction: -z\n    depth: 0.05\n    r1: 0.3\n    r2: 0.6\n    bottom_ratio: 0.0\n    shape:\n      type: polygon\n"
                   "      points:\n        - [3, 3]\n        - [7, 3]\n        - [7, 7]\n        - [3, 7]\n", THREE),
        ("disconnect", "    mode: full\n", THREE),
        ("offset", "    offset_direction: +z\n    thickness: 0.1\n    num_layers: 1\n    connection_mode: tied\n    material_card: |\n" + MAT, THREE),
        ("extract_surface", "    thickness: 0.1\n", THREE),
        ("refine", "    ratio: 2\n", THREE),
        ("split", "    direction: z\n    divisions: 2\n", THREE),
        ("iga", "    targets:\n      - element_size: 1.0\n", THREE),
        ("elform", "    target_elform: 2\n", THREE),
        ("formstrain", "", bent_two()),
    ]


def part_a(bx):
    print("[A 파트마다 도는 op — 여럿을 적은 산출 = 항목을 하나씩 적은 산출(바이트) · 범위 · 블록 목록 · 겹친 번호 · 없는 PID]")
    for op, body, deck in per_part_cases():
        two = op == "formstrain"
        last = 2 if two else 3
        it = lambda *sel: [item(op, s, body) for s in sel]
        base = bx.asm(it(one(1), one(2)), deck)
        single = bx.asm(it(one(2)), deck)
        ok = base.rc == 0 and base.k is not None and base.files != single.files
        check("%s 항목 둘(PID 1 · 2) — rc 0 · 하나만 고친 것과 다르다" % op, ok, (base.rc, base.text[-300:]))
        forms = {"[1, 2]": many("[1, 2]"), "1-2": one("1-2"), "target_pid [1, 2]": one("[1, 2]"), "블록 목록": blk([1, 2]), "[1, 2, 1]": many("[1, 2, 1]")}
        bad = {n: (r.rc, sorted(r.files), r.text[-200:]) for n, r in ((n, bx.asm(it(s), deck)) for n, s in forms.items()) if r.rc != 0 or r.files != base.files}
        check("★%s 여럿 — 목록 · 범위 · 블록 · 겹친 번호 모두 맞닿은 두 파트를 항목 둘로 적은 산출과 바이트까지 같다" % op, not bad, bad)
        rev, rev2 = bx.asm(it(many("[2, 1]")), deck), bx.asm(it(one(2), one(1)), deck)
        check("%s [2, 1] — 적은 차례대로(항목 둘 2 → 1 과 같다)" % op, rev.rc == 0 and rev.files == rev2.files, (rev.rc, rev.text[-200:]))
        if not two:
            far, far2 = bx.asm(it(many("[1, 3]")), deck), bx.asm(it(one(1), one(3)), deck)
            al, al2 = bx.asm(it(one("1-3")), deck), bx.asm(it(one(1), one(2), one(3)), deck)
            check("%s [1, 3] · 1-3 — 떨어진 파트 · 셋도 같다" % op, far.rc == al.rc == 0 and far.files == far2.files and al.files == al2.files, (far.rc, al.rc))
        gone, mix = bx.asm(it(one(99999)), deck), bx.asm(it(many("[%d, 99999]" % last)), deck)
        if op in ("refine", "split"):   # 표 — 이 둘은 없는 PID 를 말없이 넘긴다(이 판에 바꾸지 않았다)
            check("%s 없는 PID — rc 0 · 하나도 바꾸지 않는다(지금 규칙)" % op, gone.rc == mix.rc == 0 and mix.files == bx.asm(it(one(last)), deck).files, (gone.rc, mix.rc))
        else:
            check("★%s 없는 PID — rc 1 · 산출 없음 · 목록에 섞여도 같다(앞 파트를 고친 반쪽 덱을 내지 않는다)" % op,
                  gone.rc == mix.rc == 1 and not gone.files and not mix.files and "99999" in mix.text, (gone.rc, mix.rc, sorted(mix.files), mix.text[-200:]))
            check("%s — 멈춘 파트를 오류 줄 앞에 적는다(PID 99999(목록 2/2) · iga 는 표적마다 제 글)" % op, op in ("elform", "iga") or "[ERROR] PID 99999(목록 2/2) — " in mix.text, mix.text[-300:])
    r = bx.asm([item("squeeze", many("[1, 2]"), "    eps_z: 0.01\n"), item("control", "", "    endtime: 0.01\n")], THREE)
    check("항목 번호는 YAML 의 항목으로 센다 — Config: 2 operation(s) · Operation 1/2 두 줄 · 목록 자리", "Config: 2 operation(s)" in r.text and
          len(re.findall(r"Operation 1/2:", r.text)) == 2 and "PID 2(목록 2/2)" in r.text and "Operation 2/2:" in r.text, r.text[-800:])


def part_b(bx):
    print("[B 묶음으로 도는 op — 목록 꼴 넷이 같은 산출 · 고른 파트 모두에 닿는다]")
    warp = {"w.dat": open(os.path.join(EX, "bend", "small", "warpage_3x3.dat"), encoding="utf-8").read()}
    for op, body in (("bend", "    plane: xy\n    mode: deform\n    source: formula\n    expression: \"0.05*sin(pi*x1/L1)*sin(pi*x2/L2)\"\n"),
                     ("warpage", "    dat_file: w.dat\n    plane: xy\n    deflection_axis: +z\n    unit: um\n    mode: deform\n"),
                     ("wrap", "    direction: z\n    tension: 1.0\n    center: [5.0, 5.0]\n"),
                     ("merge", "    name: M\n    direction: z\n    method: vrh\n    pid_refs: warn\n"),
                     ("fillet", "    radius: 0.1\n"), ("hex20", ""),
                     ("matswap", "    bundle: b.k\n"), ("hfdamp", "    mode: global\n    cdamp: 0.1\n    dt_target: 1.0e-7\n")):
        files = dict(warp)
        files["b.k"] = "*KEYWORD\n*MAT_ELASTIC\n%s\n*SECTION_SOLID\n%s\n*END\n" % (f10(9, "1.0e-9", "1000.0", "0.3"), f10(9, 1))
        rs = [bx.asm([item(op, s, body)], THREE, files) for s in (many("[1, 2]"), one("1-2"), one("[1, 2]"), blk([1, 2]))]
        a = bx.asm([item(op, one(1), body)], THREE, files)
        check("%s — 목록 · 범위 · 블록이 같은 산출 · 하나만 고른 것과 다르다" % op,
              all(r.rc == 0 and r.files == rs[0].files for r in rs) and a.rc == 0 and a.files != rs[0].files, [(r.rc, r.text[-200:]) for r in rs + [a]])


# 재질을 나눠 쓰는 파트 넷 — 1 · 2 · 4 는 MID 10(같은 제목 둘), 3 은 MID 30
def mat_deck(extra=(), kw="*KEYWORD", w=10, parts=None):
    c = (lambda *a: "".join("%20s" % x for x in a)) if w == 20 else f10
    out = hexes(4, kw, w)
    for p, t, m in parts or ((1, "Steel plate", 10), (2, "Steel plate", 10), (3, "Rubber", 30), (4, "Frame", 10)):
        out += ["*PART", t, c(p, 1, m)]
    out += ["*SECTION_SOLID", c(1, 1), "*MAT_ELASTIC_TITLE", "Steel", c(10, "7.85E-9", "210000.", "0.3"), "*MAT_ELASTIC_TITLE", "Rubber", c(30, "1.0E-9", "10.0", "0.49")]
    return "\n".join(out + list(extra) + ["*END"]) + "\n"


GLASS = "    mat_type: MAT_ELASTIC\n    materials:\n      - match: \"Glass\"\n"


def mat_cards(k, w=10):
    out = {}
    for kw, rows in blocks(k):
        if kw == "*MAT_ELASTIC_TITLE":
            for i in range(0, len(rows) - 1, 2):
                out[int(rows[i + 1][:w])] = rows[i].strip()
    return out


def damp_parts(k):
    """감쇠 카드가 가리키는 파트 — {키워드: [파트 집합]}(카드 차례)"""
    sets = {}
    for kw, rows in blocks(k):
        if kw.startswith("*SET_PART_LIST"):
            r = rows[1:] if "_TITLE" in kw else rows
            sets[int(r[0][:10])] = {int(l[i:i + 10] or 0) for l in r[1:] for i in range(0, len(l.rstrip()), 10)} - {0}
    out = {}
    for kw, rows in blocks(k):
        if kw.startswith("*DAMPING_PART"):
            v = int(rows[0][:10])
            out.setdefault(kw, []).append(sets.get(v, {-v}) if "_SET" in kw else {v})
        elif kw.startswith("*DAMPING_FREQUENCY_RANGE"):   # 네 번째 칸이 파트 세트(0 = 모든 파트)
            v = int(rows[0][30:40])
            out.setdefault(kw, []).append(sets.get(v, {-v}) if v else {0})
    return out


def part_c(bx):
    print("[C matdb — 고른 파트의 재질만 바꾼다(예전엔 덱 전체 · rc 0)]")
    go = lambda sel, deck, body=GLASS, files=None, head="": bx.asm([item("matdb", sel, body)], deck, files, head)
    r = go(one(1), mat_deck())
    m = mids(r.k) if r.k else {}
    c = mat_cards(r.k) if r.k else {}
    check("★파트 1 — 나눠 쓰는 MID 10 은 두고 파트 1 만 새 MID 의 Glass 로 · 2 · 3 · 4 와 그 재질은 그대로",
          r.rc == 0 and m == {1: 31, 2: 10, 3: 30, 4: 10} and c == {10: "Steel", 30: "Rubber", 31: "Glass"}, (r.rc, m, c, r.text[-300:]))
    r = go(many("[1, 4]"), mat_deck())
    check("파트 [1, 4] — 함께 쓰던 두 파트는 새 MID 하나를 함께 쓴다", r.rc == 0 and mids(r.k) == {1: 31, 2: 10, 3: 30, 4: 31} and mat_cards(r.k)[10] == "Steel",
          (r.rc, r.k and mids(r.k)))
    r = go(many("[1, 2, 4]"), mat_deck())
    check("그 재질을 쓰는 파트를 다 고르면 MID 는 그대로 · 카드만 바뀐다", r.rc == 0 and mids(r.k) == {1: 10, 2: 10, 3: 30, 4: 10} and
          mat_cards(r.k) == {10: "Glass", 30: "Rubber"}, (r.rc, r.k and mat_cards(r.k)))
    al, no, ev = go(one("all"), mat_deck()), go("", mat_deck()), go("", mat_deck())
    check("all = 키를 뺀 것(덱 전체)", al.rc == no.rc == 0 and al.files == no.files == ev.files and set(mat_cards(al.k).values()) == {"Glass"}, (al.rc, no.rc))
    r = go(one(9), mat_deck())
    r2 = go(many("[1, 9]"), mat_deck())
    check("없는 PID — rc 1 · 산출 없음(목록에 섞여도)", r.rc == r2.rc == 1 and not r.files and not r2.files and "PID 9 " in r2.text, (r.rc, r2.rc, r2.text[-200:]))
    r, r2 = go("    target_pid:\n", mat_deck()), go(many("[]"), mat_deck())
    check("빈 값 — rc 1(「파트 없음」 을 덱 전체로 읽지 않는다)", r.rc == r2.rc == 1 and not r.files, (r.rc, r2.rc, r.text[-200:]))
    r = go("    pid: 1\n", mat_deck())
    check("pid: 1 도 같은 뜻", r.rc == 0 and mids(r.k) == {1: 31, 2: 10, 3: 30, 4: 10}, (r.rc, r.text[-300:]))
    # 규칙 match_part — 제목이 같은 이웃(PID 2)은 고르지 않았으니 그대로다
    r = go(one(1), mat_deck(), "    mat_type: MAT_ELASTIC\n    materials:\n      - match_part: \"Steel*\"\n        match: \"Glass\"\n")
    m = mids(r.k) if r.k else {}
    check("match_part — 제목이 같아도 고른 파트만 옮긴다", r.rc == 0 and m.get(2) == 10 and m.get(4) == 10 and m.get(1) not in (10, 30, None), (r.rc, m, r.text[-300:]))
    r = go(one(3), mat_deck(), "    mat_type: MAT_ELASTIC\n    materials:\n      - match_part: \"Rubber\"\n        match: \"Glass\"\n")
    m = mids(r.k) if r.k else {}
    check("match_part — 떠난 옛 재질을 아무도 안 쓰면 지우고, 그 밖의 재질(MID 10)은 둔다", r.rc == 0 and m.get(1) == 10 and 10 in mat_cards(r.k) and
          "Rubber" not in mat_cards(r.k).values() and m[3] in mat_cards(r.k), (r.rc, m, r.k and mat_cards(r.k)))
    # 열 재질 · 열팽창은 고른 파트에만
    r = go(one(1), mat_deck(), GLASS.replace("    materials", "    thermal: true\n    materials"))
    ex = [int(x[0][:10]) for kw, x in blocks(r.k or "") if kw == "*MAT_ADD_THERMAL_EXPANSION"]
    check("thermal — *MAT_ADD_THERMAL_EXPANSION · TMID 는 고른 파트에만", r.rc == 0 and ex == [1] and
          [l[70:80].strip() for kw, x in blocks(r.k) if kw == "*PART" for l in x[1::2]] == ["31", "", "", ""], (r.rc, ex))
    # 감쇠 — 고른 파트의 옛 감쇠만 지운다(섞인 세트는 나머지를 새 세트로)
    damp = ["*SET_PART_LIST", f10(5), f10(1, 2, 3), "*DAMPING_PART_MASS_SET", f10(5, 0, "7.0"), "*DAMPING_PART_STIFFNESS", f10(1, "0.1"), f10(2, "0.2"),
            "*DAMPING_PART_MASS", f10(4, 0, "9.0", 1), f10("1.0", "1.0", "1.0", "1.0", "1.0", "1.0")]
    pre = GLASS + "    damping_preset: smartphone_drop\n"
    r = go(one(1), mat_deck(damp), pre)
    dp = damp_parts(r.k) if r.k else {}
    mass = dp.get("*DAMPING_PART_MASS_SET", [])
    check("★감쇠 프리셋 — 섞인 세트에서 고른 파트만 빠지고(2 · 3 은 옛 α 7.0 그대로) 파트 4 의 카드와 파트 2 의 강성 감쇠는 남는다",
          r.rc == 0 and {2, 3} in mass and {1} in mass and dp.get("*DAMPING_PART_MASS") == [{4}] and dp.get("*DAMPING_PART_STIFFNESS") == [{2}] and
          not any(4 in s for s in mass), (r.rc, dp, r.text[-400:]))
    r = go("", mat_deck(damp), pre)
    check("키를 빼면 예전 그대로 — 옛 감쇠를 모두 지우고 모든 파트에", r.rc == 0 and "*DAMPING_PART_MASS" not in damp_parts(r.k) and
          set().union(*damp_parts(r.k)["*DAMPING_PART_MASS_SET"]) == {1, 2, 3, 4}, (r.rc, r.k and damp_parts(r.k)))
    gen = ["*SET_PART_LIST_GENERATE", f10(5), f10(1, 3), "*DAMPING_PART_MASS_SET", f10(5, 0, "7.0")]
    r = go(one(2), mat_deck(gen), pre)
    mass = damp_parts(r.k).get("*DAMPING_PART_MASS_SET", []) if r.k else []
    check("감쇠 세트가 범위 꼴이어도 나머지(1 · 3)만 새 세트로", r.rc == 0 and {1, 3} in mass and {2} in mass, (r.rc, mass, r.text[-300:]))
    opq = ["*SET_PART_GENERAL", f10(5), f10("BOX", 1), "*DAMPING_PART_MASS_SET", f10(5, 0, "7.0")]
    r = go(one(2), mat_deck(opq), pre)
    check("풀 수 없는 파트 세트의 감쇠 — rc 1 · 산출 없음(고른 파트가 드는지 모른다)", r.rc == 1 and not r.files and "5" in r.text, (r.rc, r.text[-300:]))
    # 칸 폭 · 쉼표 · 층 재질 · 인클루드
    r = go(one(1), mat_deck(kw="*KEYWORD LONG=Y", w=20))
    m = mids(r.k, 20) if r.k else {}
    check("LONG=Y 덱 — 20 칸에서 읽고 쓴다", r.rc == 0 and m == {1: 31, 2: 10, 3: 30, 4: 10} and mat_cards(r.k, 20).get(31) == "Glass", (r.rc, m, r.text[-300:]))
    d = mat_deck().replace("*PART\nSteel plate\n" + f10(1, 1, 10), "*PART\nSteel plate\n1,1,10")
    r = go(one(1), d)
    check("쉼표 *PART 줄도 고른 파트로 읽는다", r.rc == 0 and re.search(r"\n1, *1, *31\b", r.k) and mat_cards(r.k).get(10) == "Steel", (r.rc, r.text[-300:]))
    comp = ["*PART_COMPOSITE", "laminate", f10(7, 2), f10(10, "0.1", 0, 0, 30, "0.1")]
    r = go(one(7), mat_deck(comp))
    check("*PART_COMPOSITE 를 고르면 rc 1 — 층마다 재질이라 파트로 고를 수 없다", r.rc == 1 and not r.files and "층" in r.text, (r.rc, r.text[-300:]))
    r = go(one(3), mat_deck(comp))
    check("고른 파트의 재질을 적층판의 층이 함께 쓰면 층의 재질은 그대로 · 파트만 새 MID", r.rc == 0 and mids(r.k)[3] == 31 and mat_cards(r.k)[30] == "Rubber",
          (r.rc, r.k and mids(r.k)))
    inc = {"mat.k": "*KEYWORD\n*MAT_ELASTIC_TITLE\nIncl\n" + f10(50, "1.0E-9", "10.0", "0.49") + "\n*PART\nin inc\n" + f10(60, 1, 30) + "\n*END\n"}
    d = mat_deck(["*INCLUDE", "mat.k"], parts=((1, "A", 10), (2, "B", 50), (3, "C", 30), (4, "D", 10)))
    r, r2, r3, r4 = go(one(2), d, files=inc), go(one(60), d, files=inc), go(one(3), d, files=inc), go(one(2), d, files=inc, head="flatten_includes: true\n")
    check("재질이 인클루드에만 있으면 rc 1 · 파트가 인클루드에 있으면 rc 1 — 둘 다 flatten_includes 를 말한다",
          r.rc == r2.rc == 1 and "flatten_includes" in r.text and "flatten_includes" in r2.text and not r.files, (r.rc, r2.rc, r.text[-200:], r2.text[-200:]))
    check("인클루드의 파트가 함께 쓰는 재질은 두고 새 MID 로 · 펼치면 인클루드의 재질도 바꾼다", r3.rc == 0 and mids(r3.k)[3] not in (30, 50) and
          mat_cards(r3.k)[30] == "Rubber" and r4.rc == 0 and mat_cards(r4.k)[mids(r4.k)[2]] == "Glass" and mids(r4.k)[60] == 30, (r3.rc, r4.rc, r4.text[-300:]))
    # 앞 op 이 덧붙인 파트 — offset 의 새 파트를 뒤 matdb 가 고른다
    off = item("offset", one(4), "    offset_direction: +z\n    thickness: 0.1\n    num_layers: 1\n    connection_mode: tied\n    material_card: |\n" + MAT)
    r = bx.asm([off], mat_deck())
    new = (set(mids(r.k)) - {1, 2, 3, 4}).pop() if r.rc == 0 else 0
    r = bx.asm([off, item("matdb", one(new), GLASS)], mat_deck())
    check("앞 op 이 지은 파트(PID %s)도 고를 수 있다" % new, r.rc == 0 and {p: mat_cards(r.k).get(m) for p, m in mids(r.k).items()}.get(1) == "Steel", (r.rc, r.text[-400:]))
    solo = bx.run("matdb", "model: m.k\noutput: o.k\ntarget_pid: 1\n" + textwrap.dedent(GLASS), mat_deck())
    check("단독 matdb target_pid: 1 = assemble 의 그것", solo.rc == 0 and solo.k == go(one(1), mat_deck()).k, (solo.rc, solo.text[-300:]))


def part_d(bx):
    print("[D hfdamp — 고른 파트만 감쇠한다(예전엔 덱 전체 · rc 0)]")
    g = "    mode: global\n    cdamp: 0.1\n    dt_target: 1.0e-7\n"

    def pairs(r):
        return {k: v for k, v in damp_parts(r.k).items()} if r.k else {}
    r, r0 = bx.asm([item("hfdamp", many("[1, 3]"), g)], mat_deck()), bx.asm([item("hfdamp", "", g)], mat_deck())
    d = pairs(r)
    check("★global [1, 3] — 두 파트의 세트만 가리킨다", r.rc == 0 and d and all(s == {1, 3} for v in d.values() for s in v), (r.rc, d, r.text[-300:]))
    check("키를 빼면 예전 그대로(모든 파트 — PSID 0 또는 전 파트 세트)", r0.rc == 0 and r0.files != r.files and "*DAMPING" in r0.k, (r0.rc, pairs(r0)))
    s = "    mode: selective\n    cdamp: 0.1\n    dt_target: %s\n"
    a, n = bx.asm([item("hfdamp", one(2), s % "1.0")], mat_deck()), bx.asm([item("hfdamp", one(2), s % "1.0e-30")], mat_deck())
    check("selective — 고른 파트 가운데서만 고른다 · dt 에 걸리는 파트가 없어도 고른 파트까지만", a.rc == n.rc == 0 and
          all(x == {2} for r in (a, n) for v in pairs(r).values() for x in v) and pairs(a) and pairs(n), (a.rc, n.rc, pairs(a), pairs(n), n.text[-300:]))
    r = bx.asm([item("hfdamp", many("[1, 9]"), g)], mat_deck())
    r2 = bx.asm([item("hfdamp", "    target_pid:\n", g)], mat_deck())
    check("없는 PID · 빈 값 — rc 1 · 산출 없음", r.rc == r2.rc == 1 and not r.files and not r2.files and "PID 9 " in r.text, (r.rc, r2.rc, r.text[-200:]))
    solo = bx.run("hfdamp", "model: m.k\noutput: o.k\ntarget_pids: [1, 3]\n" + textwrap.dedent(g), mat_deck())
    check("단독 hfdamp target_pids = 같은 파트", solo.rc == 0 and all(x == {1, 3} for v in pairs(solo).values() for x in v) and pairs(solo), (solo.rc, solo.text[-300:]))
    solo = bx.run("hfdamp", "model: m.k\noutput: o.k\ntarget_pids: [1, 9]\n" + textwrap.dedent(g), mat_deck())
    check("단독 hfdamp 없는 PID — rc 1 · 산출 없음 · assemble 과 같은 글", solo.rc == 1 and not solo.files and "hfdamp: PID 9 not found in model" in solo.text and
          "hfdamp: PID 9 not found in model" in r.text, (solo.rc, solo.text[-300:]))


def part_e(bx):
    print("[E 말없이 버리던 키 — offset · matswap · merge · iga · 두 키를 함께 준 꼴]")
    off = "    offset_direction: +z\n    thickness: 0.1\n    num_layers: 1\n    connection_mode: tied\n    material_card: |\n" + MAT
    a, b = bx.asm([item("offset", one(2), off)], THREE), bx.asm([item("offset", "    source_pid: 2\n", off)], THREE)
    check("★offset target_pid = source_pid", a.rc == b.rc == 0 and a.files == b.files, (a.rc, a.text[-300:]))
    b = {"b.k": open(os.path.join(EX, "matswap", "rubber.k"), encoding="utf-8").read()}
    sw = "    bundle: b.k\n"
    r = bx.asm([item("matswap", one(1), sw)], mat_deck(), b)
    r1 = bx.asm([item("matswap", "    pid: 1\n", sw)], mat_deck(), b)
    r2 = bx.asm([item("matswap", many("[1, 3]"), sw + "    swap_all: true\n")], mat_deck(), b)
    r3 = bx.asm([item("matswap", one("all"), sw)], mat_deck(), b)
    r4 = bx.asm([item("matswap", "", sw + "    swap_all: true\n")], mat_deck(), b)
    m = mids(r2.k) if r2.k else {}
    check("★matswap target_pid = pid · swap_all 과 함께면 고른 파트로 좁힌다 · all = swap_all", r.rc == r1.rc == r2.rc == r3.rc == r4.rc == 0 and r.files == r1.files and
          m[2] == m[4] == 10 and m[1] == m[3] != 10 and r3.files == r4.files, (r.rc, r1.rc, r2.rc, m, r3.rc, r.text[-300:]))
    r = bx.asm([item("matswap", one(2), sw + "    mid: 10\n")], mat_deck(), b)
    r2 = bx.asm([item("matswap", one(9), sw + "    mid: 10\n")], mat_deck(), b)
    m = mids(r.k) if r.k else {}
    check("matswap mid 규칙도 고른 파트로 좁힌다(1 · 4 는 그대로) · 없는 PID 는 rc 1", r.rc == 0 and m[1] == m[4] == 10 and m[2] != 10 and r2.rc == 1 and not r2.files, (r.rc, m, r2.rc))
    mg = "    name: M\n    direction: z\n    method: vrh\n    pid_refs: warn\n"
    r, r2 = bx.asm([item("merge", one(2), mg)], THREE), bx.asm([item("merge", many("[2]"), mg)], THREE)
    check("merge target_pid: 2 = target_pids: [2]", r.rc == r2.rc == 0 and r.files == r2.files, (r.rc, r.text[-300:]))
    ig = "    targets:\n      - target_pid: %s\n        element_size: 1.0\n"
    a, b2 = bx.asm([item("iga", one(2), "    targets:\n      - element_size: 1.0\n")], THREE), bx.asm([item("iga", "", ig % 2)], THREE)
    r = bx.asm([item("iga", one(1), ig % 2)], THREE)
    check("★iga 항목의 target_pid 는 제 파트가 없는 targets 항목의 파트 · 두 자리에 적으면 rc 1", a.rc == b2.rc == 0 and a.files == b2.files and r.rc == 1 and not r.files,
          (a.rc, b2.rc, r.rc, r.text[-300:]))
    bad = []
    for op, x, y, body in (("offset", "    source_pid: 1\n", one(2), off), ("matswap", "    pid: 1\n", one(2), sw), ("restack", one(1), many("[1, 2]"), "    direction: z\n"),
                           ("matdb", one(1), many("[1, 2]"), GLASS), ("hfdamp", one(1), many("[1, 2]"), "    mode: global\n    cdamp: 0.1\n    dt_target: 1.0e-7\n")):
        r = bx.asm([item(op, x + y, body)], mat_deck(), b)
        if r.rc != 1 or r.files or "함께" not in r.text:
            bad.append((op, r.rc, r.text[-200:]))
    check("파트를 고르는 두 키를 함께 주면 rc 1", not bad, bad)
    r = bx.asm([item("squeeze", many("[1, 0]"), "    eps_z: 0.01\n")], THREE)
    check("목록의 0 은 파트 번호가 아니다 — rc 1", r.rc == 1 and not r.files, (r.rc, r.text[-200:]))


def part_f(bx):
    print("[F 단독 명령 — 목록도 assemble 과 같은 산출 · 하나씩 두 걸음과 같다]")
    cases = {op: body for op, body, _ in per_part_cases()}
    held = THREE.replace("*END", "*SET_NODE_LIST\n%10d\n" % 77 + "".join("".join("%10d" % n for n in range(k, min(k + 8, 37))) + "\n" for k in range(1, 37, 8)) +
                         "*BOUNDARY_SPC_SET\n%10d%10d%10d%10d%10d\n*END" % (77, 0, 1, 1, 1))
    for op in ("restack", "indent", "disconnect", "offset"):
        body = textwrap.dedent(cases[op])
        head = "model: %s\noutput: o.k\n"
        lst = bx.run(op, head % "m.k" + "target_pids: [1, 2]\n" + body, THREE)
        rng = bx.run(op, head % "m.k" + "target_pid: 1-2\n" + body, THREE)
        a = bx.asm([item(op, many("[1, 2]"), cases[op])], THREE)
        s1 = bx.run(op, head % "m.k" + "target_pid: 1\n" + body, THREE)
        s2 = bx.run(op, head % "m.k" + "target_pid: 2\n" + body, s1.k or "")
        check("★단독 %s [1, 2] · 1-2 = assemble 의 목록 = 단독을 파트마다 두 번" % op, lst.rc == rng.rc == s2.rc == 0 and lst.k == rng.k == a.k == s2.k,
              (lst.rc, rng.rc, s2.rc, lst.text[-300:]))
        gone, empty = (bx.run(op, head % "m.k" + s + body, THREE) for s in ("target_pids: [1, 99999]\n", "target_pid:\n"))
        check("단독 %s 없는 PID · 빈 값 — rc 1 · 산출 없음" % op, gone.rc == empty.rc == 1 and not gone.files and not empty.files, (gone.rc, empty.rc))
        # 파트 사이마다 새 절점을 세트에 넣는다 — 모든 절점을 품은 세트가 붙은 덱에서 뒤 파트가 앞 파트의 새 절점을 본다
        a, lst = bx.asm([item(op, many("[1, 2]"), cases[op])], held), bx.run(op, head % "m.k" + "target_pids: [1, 2]\n" + body, held)
        check("단독 %s [1, 2] × 절점 세트 — assemble 의 목록과 같은 산출" % op, lst.rc == a.rc == 0 and lst.k == a.k, (lst.rc, a.rc, lst.text[-300:]))


def part_g(bx):
    print("[G restack × 보간 구속(ITYP 1) — 독립 절점 세트에서 절점을 빼지 않고 rc 1 · 산출 없음 · 카드 · 세트 · 절점 목록]")
    # 파트 1 은 z 0 ~ 2 의 두 층(가운데 절점 5 ~ 8 을 restack 3 층이 지운다) · 파트 2 는 떨어져 있다
    g = hexes(4)
    es = g.index("*ELEMENT_SOLID") + 1
    for k in range(4):
        g[es + k] = g[es + k][:8] + "%8d" % (1 if k < 2 else 2) + g[es + k][16:]
    base = g + ["*PART", "a", f10(1, 1, 10), "*PART", "b", f10(2, 1, 10), "*SECTION_SOLID", f10(1, 1), "*MAT_ELASTIC", f10(10, "7.85E-9", "210000.", "0.3")]
    itp = lambda inid, kw="*CONSTRAINED_INTERPOLATION", more=(): [kw, f10(1, 20, 123456, 0, 1), f10(inid, 123456, "1.0")] + list(more)

    def layers(n):
        return "    direction: z\n    layers:\n" + "".join("      - title: L%d\n        thickness: %.6f\n        num_elements: 1\n        material_card: |\n%s" %
                                                          (i, 2.0 / n, textwrap.indent(MAT, "    ")) for i in range(n))

    def go(extra, n=3, pre="", files=None, mode=""):
        return bx.asm([pre + item("restack", one(1), mode + layers(n))], "\n".join(base + list(extra) + ["*END"]) + "\n", files)
    lst = ["*SET_NODE_LIST", f10(91), f10(1, 5, 6, 7)]
    r = go(lst + itp(91))
    check("★목록 세트 — rc 1 · 산출 없음 · 카드 줄 · 세트 91 · 절점 5, 6, 7", r.rc == 1 and not r.files and "*CONSTRAINED_INTERPOLATION(line " in r.text and
          "절점 세트 91 — 지운 절점 5, 6, 7" in r.text, (r.rc, sorted(r.files), r.text[-500:]))
    bad = []
    for tag, extra, sid in (
            ("_ADD", lst + ["*SET_NODE_ADD", f10(92), f10(91, 93), "*SET_NODE_LIST", f10(93), f10(17)] + itp(92), 92),
            ("_ADD 의 _ADD", lst + ["*SET_NODE_ADD", f10(92), f10(91), "*SET_NODE_ADD", f10(94), f10(92)] + itp(94), 94),
            ("_LIST_TITLE", ["*SET_NODE_LIST_TITLE", "indep", f10(91), f10(1, 5, 6, 7)] + itp(91), 91),
            ("맨 *SET_NODE", ["*SET_NODE", f10(91), f10(1, 5, 6, 7)] + itp(91), 91),
            ("_LIST_SMOOTH", ["*SET_NODE_LIST_SMOOTH", f10(91), f10(1, 5, 6, 7)] + itp(91), 91),
            ("_COLUMN", ["*SET_NODE_COLUMN", f10(91), f10(1), f10(5), f10(6), f10(7)] + itp(91), 91),
            ("_GENERAL NODE", ["*SET_NODE_GENERAL", f10(91), f10("NODE", 1, 5, 6, 7)] + itp(91), 91),
            ("_GENERATE", ["*SET_NODE_LIST_GENERATE", f10(91), f10(1, 1, 5, 7)] + itp(91), 91),
            ("쉼표 줄", ["*SET_NODE_LIST", "91", "1,5,6,7"] + itp(91), 91),
            ("_LOCAL", lst + itp(91, "*CONSTRAINED_INTERPOLATION_LOCAL", [f10(0)]), 91)):
        r = go(extra)
        if not (r.rc == 1 and not r.files and "절점 세트 %d — 지운 절점 5, 6, 7" % sid in r.text):
            bad.append((tag, r.rc, sorted(r.files), r.text[-300:]))
    check("★세트 꼴마다 같다 — _ADD(두 겹까지) · _TITLE · 맨 이름 · _SMOOTH · _COLUMN · _GENERAL · 범위 · 쉼표 줄 · _LOCAL", not bad, bad[:3])
    r = go(lst + itp(91), mode="    pid_refs: warn\n")
    check("pid_refs: warn 이어도 rc 1 — 세트를 바꾼 덱을 내지 않는다", r.rc == 1 and not r.files and "세트 91" in r.text, (r.rc, r.text[-300:]))
    inc = "*KEYWORD\n" + "\n".join(lst) + "\n*END\n"
    r = go(["*INCLUDE", "s.k"] + itp(91), files={"s.k": inc})
    r2 = go(lst + ["*INCLUDE", "s.k"], files={"s.k": "*KEYWORD\n" + "\n".join(itp(91)) + "\n*END\n"})
    check("세트나 구속이 인클루드에 있어도 같다", r.rc == r2.rc == 1 and not r.files and not r2.files and "지운 절점 5, 6, 7" in r.text and "s.k" in r2.text,
          (r.rc, r2.rc, r.text[-300:], r2.text[-300:]))
    # 거절하지 않는 꼴
    r = go(["*SET_NODE_LIST", f10(91), f10(1, 2, 17, 18)] + itp(91))
    check("세트에 지운 절점이 없으면 rc 0 · 세트 그대로", r.rc == 0 and f10(1, 2, 17, 18) in r.k, (r.rc, r.text[-300:]))
    r = go(lst + itp(91), n=2)
    s = [x for kw, x in blocks(r.k or "") if kw == "*SET_NODE_LIST"]
    ids = [int(s[0][1][i:i + 10]) for i in range(0, 40, 10)] if s else []
    check("같은 자리의 새 절점이 있으면(2 층) 번호만 바꾸고 rc 0 — 멤버 수가 그대로다", r.rc == 0 and len(ids) == 4 and ids[0] == 1 and not set(ids) & {5, 6, 7}, (r.rc, ids, r.text[-300:]))
    r = go(["*SET_NODE_LIST_GENERATE", f10(91), f10(1, 8)] + itp(91), n=2)
    check("범위 꼴은 새 번호가 들지 않으니 2 층이어도 rc 1", r.rc == 1 and not r.files and "5, 6, 7, 8" in r.text, (r.rc, r.text[-300:]))
    r = go(lst + ["*SET_NODE_LIST", f10(92), f10(1, 2)] + itp(92))
    check("구속이 가리키지 않는 세트는 예전처럼 정리하고 rc 0", r.rc == 0 and [f10(91), f10(1)] in [x[:2] for kw, x in blocks(r.k)], (r.rc, r.text[-300:]))
    r = go(["*SET_NODE_LIST", f10(5), f10(1, 2)] + itp(5))
    check("ITYP 1 의 INID 는 세트 번호다 — 지운 절점과 같은 번호(5)여도 rc 0", r.rc == 0, (r.rc, r.text[-300:]))
    r = go(["*SET_NODE_INTERSECT", f10(92), f10(91, 93)] + lst + ["*SET_NODE_LIST", f10(93), f10(1, 17)] + itp(92))
    check("_INTERSECT 는 교집합으로 본다(지운 절점이 교집합에 없으면 rc 0)", r.rc == 0 and "판정하지 못했다" not in r.text, (r.rc, r.text[-300:]))
    r = go(["*SET_NODE_GENERAL", f10(91), f10("BOX", 1)] + itp(91))
    r2 = go(itp("&sid"))
    r3 = go(itp(77))
    check("풀지 못하는 세트(_GENERAL BOX) · & 칸 · 덱에 없는 세트는 [WARN] 한 줄", all(x.rc == 0 and "[WARN] restack: *CONSTRAINED_INTERPOLATION" in x.text and
          "판정하지 못했다" in x.text for x in (r, r2, r3)), [(x.rc, x.text[-300:]) for x in (r, r2, r3)])
    r = bx.run("restack", "model: m.k\noutput: o.k\ntarget_pid: 1\n" + textwrap.dedent(layers(3)), "\n".join(base + lst + itp(91) + ["*END"]) + "\n")
    check("단독 restack 도 같다", r.rc == 1 and not r.files and "절점 세트 91" in r.text, (r.rc, r.text[-300:]))


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    bx = Box(os.path.abspath(sys.argv[1]))
    try:
        for f in (part_a, part_b, part_c, part_d, part_e, part_f, part_g):
            f(bx)
    finally:
        shutil.rmtree(bx.top, ignore_errors=True)
    print("\n%d FAIL" % len(FAILS) if FAILS else "\nALL PASS")
    for f in FAILS:
        print("  - " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
