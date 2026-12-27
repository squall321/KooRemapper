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
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_battery_deck_width as B  # noqa: E402 — battery 설정
import test_yaml_unknown_keys as YK  # noqa: E402 — 도움말 사례(명령마다 돌아가는 설정 하나)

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
    print("[A 파트마다 도는 op — 여럿을 적은 산출 = 항목을 하나씩 적은 산출(바이트) · 범위 · 블록 목록 · 겹친 번호 · 목록 자리]")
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
        mix = bx.asm(it(many("[%d, 99999]" % last)), deck)   # 없는 PID 의 rc 1 은 H 가 모든 단계를 잰다
        check("%s — 멈춘 파트를 오류 줄 앞에 적는다(PID 99999(목록 2/2) · elform · iga 는 한 번에 돌아 자리를 적지 않는다)" % op,
              mix.rc == 1 and not mix.files and (op in ("elform", "iga") or "[ERROR] PID 99999(목록 2/2) — " in mix.text), mix.text[-300:])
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
    # 덱 전체의 match_part — 제목이 같은 파트가 여럿이면 모두 옮긴다(2026-12-23 — 예전엔 마지막 하나만 옮기고 나머지는 옛 재질로 남았다 · rc 0)
    steel = "    mat_type: MAT_ELASTIC\n    materials:\n      - match_part: \"Steel*\"\n        match: \"Glass\"\n"
    bad = []
    for tag, parts, hit in (("같은 MID 둘", None, {1, 2}), ("셋 · 떨어져 있다", ((1, "Steel plate", 10), (2, "Rubber", 30), (3, "Steel plate", 10), (4, "Steel plate", 10)), {1, 3, 4}),
                            ("MID 가 다르다", ((1, "Steel plate", 10), (2, "Steel plate", 30), (3, "Rubber", 30), (4, "Frame", 10)), {1, 2})):
        old = {p: m for p, _, m in parts or ((1, 0, 10), (2, 0, 10), (3, 0, 30), (4, 0, 10))}
        r = go("", mat_deck(parts=parts), steel)
        m, c = (mids(r.k), mat_cards(r.k)) if r.k else ({}, {})
        if not (r.rc == 0 and all(c.get(m.get(p)) == "Glass" for p in hit) and all(m.get(p) == old[p] and c.get(old[p]) != "Glass" for p in set(old) - hit)):
            bad.append((tag, r.rc, m, c, r.text[-200:]))
    # 제목이 빈 파트는 match_part 가 볼 글이 없다 — 고르지 않은 사실을 말한다(2026-12-23 — 예전엔 말없이 옛 재질로 남았다 · rc 0)
    anon = lambda r: [l for l in r.text.splitlines() if "[WARN]" in l and "제목이 빈 파트" in l]
    blank = ((1, "Steel plate", 10), (2, "", 10), (3, "Rubber", 30), (4, "   ", 10))
    r = go("", mat_deck(parts=blank), steel)
    m, w = {int(l[:10]): int(l[20:30]) for l in re.findall(r"(?m)^\*PART\n.*\n(.*)$", r.k or "")}, anon(r)      # 빈 제목 줄도 제목이다
    check("match_part — 제목이 빈 파트 둘(2 · 4)은 그대로 두고 [WARN] 한 줄로 PID 와 고르는 법을 말한다", r.rc == 0 and m.get(2) == m.get(4) == 10 and m.get(1) != 10 and
          len(w) == 1 and "2 개(PID 2, 4)" in w[0] and "target_pid(s)" in w[0], (r.rc, m, w))
    r, r2, r3 = go("", mat_deck(), steel), go("", mat_deck(parts=blank)), go(one(1), mat_deck(parts=blank), steel)
    check("match_part — 빈 제목이 없거나 · match 규칙뿐이거나 · 파트를 번호로 골랐으면 그 글이 없다", r.rc == r2.rc == r3.rc == 0 and not anon(r) + anon(r2) + anon(r3),
          (r.rc, r2.rc, r3.rc, anon(r), anon(r2), anon(r3)))
    check("★match_part(덱 전체) — 제목이 같은 파트가 모두 Glass · 다른 파트와 그 재질은 그대로", not bad, bad)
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

    print("[G-2 restack × 보간 구속의 절점 칸(ITYP 0 의 INID · DNID) — 세트와 같이 막는다]")

    def row(nodes, dnid=20, kw="*CONSTRAINED_INTERPOLATION", ityp=0):
        out = [kw, f10(1, dnid, 123456, 0, ityp)]
        for n in nodes:
            out += [f10(n, 123456, "1.0")] + ([f10(0)] if kw.endswith("_LOCAL") else [])
        return out
    r = go(row([1, 5, 6]))
    check("★ITYP 0 — rc 1 · 산출 없음 · 카드 줄 · 지운 절점 5, 6(예전엔 rc 1 이어도 없는 절점을 가리키는 덱을 썼다)", r.rc == 1 and not r.files and
          "*CONSTRAINED_INTERPOLATION(line " in r.text and "지운 절점 5, 6" in r.text and "출력 파일을 쓰지 않았습니다" in r.text, (r.rc, sorted(r.files), r.text[-500:]))
    bad = []
    for tag, extra, mode, want in (
            ("DNID 가 지운 절점(ITYP 0)", row([1, 2], 7), "", "지운 절점 7"), ("DNID 가 지운 절점(ITYP 1)", lst[:2] + [f10(1, 2)] + row([91], 7, ityp=1), "", "지운 절점 7"),
            ("_LOCAL", row([1, 5], kw="*CONSTRAINED_INTERPOLATION_LOCAL"), "", "지운 절점 5"), ("쉼표 줄", row([1])[:2] + ["5,123456,1.0"], "", "지운 절점 5"),
            ("pid_refs: warn", row([1, 5]), "    pid_refs: warn\n", "지운 절점 5"), ("한 덱에 둘", row([1, 5]) + row([6, 7]), "", "지운 절점 6, 7")):
        r = go(extra, mode=mode)
        if not (r.rc == 1 and not r.files and want in r.text and "출력 파일을 쓰지 않았습니다" in r.text):
            bad.append((tag, r.rc, sorted(r.files), r.text[-300:]))
    check("★꼴마다 같다 — DNID · _LOCAL · 쉼표 줄 · pid_refs: warn · 구속 둘", not bad, bad[:3])
    r = go(["*INCLUDE", "s.k"], files={"s.k": "*KEYWORD\n" + "\n".join(row([1, 5])) + "\n*END\n"})
    check("구속이 인클루드에 있어도 같다 — 파일 이름", r.rc == 1 and not r.files and "s.k" in r.text and "지운 절점 5" in r.text, (r.rc, r.text[-300:]))
    r = go(lst + itp(91) + row([1, 5]))
    check("세트로 적은 것과 칸으로 적은 것이 함께 있으면 한 글에 둘 다", r.rc == 1 and not r.files and "절점 세트 91 — 지운 절점 5, 6, 7" in r.text and
          r.text.count("*CONSTRAINED_INTERPOLATION(line ") == 2, (r.rc, r.text[-500:]))
    r = go(row([1, 2, 17]))
    check("지운 절점이 없으면 rc 0 · 카드 그대로", r.rc == 0 and "\n".join(row([1, 2, 17])) in r.k, (r.rc, r.text[-300:]))
    r = go(row([1, 5, 6]), n=2)
    got = [x for kw, x in blocks(r.k or "") if kw == "*CONSTRAINED_INTERPOLATION"]
    ids = [int(x[:10]) for x in got[0][1:]] if got else []
    check("같은 자리의 새 절점이 있으면(2 층) 번호만 바꾸고 rc 0", r.rc == 0 and len(ids) == 3 and ids[0] == 1 and not set(ids) & {5, 6, 7, 8}, (r.rc, ids, r.text[-300:]))
    bad = []
    for tag, extra, files in (("인클루드", ["*INCLUDE", "s.k"], {"s.k": "*KEYWORD\n" + "\n".join(row([1, 5])) + "\n*END\n"}), ("쉼표 줄", row([1])[:2] + ["5,123456,1.0"], None)):
        r = go(extra, n=2, files=files)
        if not (r.rc == 1 and not r.files and "지운 절점 5" in r.text and "출력 파일을 쓰지 않았습니다" in r.text):
            bad.append((tag, r.rc, sorted(r.files), r.text[-300:]))
    check("같은 자리의 새 절점이 있어도 옮기지 못하는 줄(인클루드 · 쉼표 줄)은 막는다", not bad, bad)
    r = go(row([1, 2]) + ["*LOAD_NODE_POINT", f10(5, 3, 0, "1.0")], mode="    pid_refs: warn\n")
    check("보간 구속이 성하면 다른 카드가 가리키는 지운 절점은 보간 구속의 글로 막지 않는다", "*LOAD_NODE_POINT(line " not in r.text and bool(r.k), (r.rc, sorted(r.files), r.text[-500:]))


# 파트를 고르는 단계 — type 글자 → 본문. 고르지 않는 단계 — type 글자 → (본문, 거절 글이 알려 줄 자리). 둘을 합치면 assemble 의 단계 전부여야 한다
def uses():
    m = {op: body for op, body, _ in per_part_cases()}
    m.update({"bend": "    plane: xy\n    mode: deform\n    source: formula\n    expression: \"0.05*sin(pi*x1/L1)*sin(pi*x2/L2)\"\n",
              "warpage": "    dat_file: w.dat\n    plane: xy\n    deflection_axis: +z\n    unit: um\n    mode: deform\n",
              "wrap": "    direction: z\n    tension: 1.0\n    center: [5.0, 5.0]\n", "merge": "    name: M\n    direction: z\n    method: vrh\n    pid_refs: warn\n",
              "fillet": "    radius: 0.1\n", "tet10": "", "hex20": "", "quad8": "", "tria6": "", "matswap": "    bundle: b.k\n", "matdb": GLASS,
              "hfdamp": "    mode: global\n    cdamp: 0.1\n    dt_target: 1.0e-7\n", "cnrb2solid": "    E: 200000.0\n"})
    m["extract-surface"] = m["extract_surface"]
    return m


SURF = "        select: direction\n        direction: [0, 0, %s1]\n        angle: 45.0\n"
LOAD = "    loads:\n      - part: 1\n        mode: pressure\n        value: 1.0\n" + SURF % "" + "        curve:\n          - [0.0, 0.0]\n          - [1.0, 1.0]\n"
SPC = "    boundaries:\n      - part: 1\n        dof: xyz\n" + SURF % "-"
RBE = "    constraints:\n      - part: 1\n        type: rbe2\n        mode: spider\n" + SURF % "-"
CONT = "    contacts:\n      - action: create\n        type: automatic_surface_to_surface\n        slave: 1\n        master: 2\n        friction: 0.1\n"
NOPART = "파트를 고르지 않는 단계다"
NOT_USES = {
    "load": (LOAD, "loads[] 항목의 part"), "boundary": (SPC, "boundaries[] 항목의 part"), "rbe": (RBE, "constraints[] · rbe[] 항목의 part"),
    "contact": (CONT, "contacts[] 항목의 slave · master 에 pid · pids"),
    "generate": ("    shape: box\n    pid: 50\n    lx: 1\n    ly: 1\n    lz: 1\n    nx: 1\n    ny: 1\n    nz: 1\n", "번호는 pid 에"),
    "update": ("    dynain: d.dynain\n", NOPART), "database": ("    preset: drop\n    dt: 1.0e-5\n", NOPART), "control": ("    endtime: 0.01\n", NOPART),
    "strip": ("    keywords: [CONTROL]\n", NOPART), "identity": ("", NOPART), "battery": ("    config: none.yaml\n", NOPART),
}
MERGE12 = "  - type: merge\n    pids: [1, 2]\n    name: M\n    direction: z\n    method: vrh\n    pid_refs: warn\n"


def side_files():
    return {"w.dat": open(os.path.join(EX, "bend", "small", "warpage_3x3.dat"), encoding="utf-8").read(),
            "b.k": "*KEYWORD\n*MAT_ELASTIC\n%s\n*SECTION_SOLID\n%s\n*END\n" % (f10(9, "1.0e-9", "1000.0", "0.3"), f10(9, 1)),
            "d.dynain": "*KEYWORD\n*NODE\n%8d%16.6f%16.6f%16.6f\n*END\n" % (1, 0.01, 0, 0)}


def part_h(bx):
    print("[H 파트를 고르지 않는 단계의 target_pid(s) 는 rc 1 — 단계 전부를 리더의 갈래에서 뽑아 표와 맞춘다(새 단계가 생기면 빨개진다)]")
    src = open(os.path.join(KR, "src", "assembly", "AssemblyConfigReader.cpp"), encoding="utf-8").read()
    sec = src[src.index('if (key == "type") {'):src.index('"Unknown operation type: "')]
    kinds = set(re.findall(r'val == "([^"]+)"', sec))
    U = uses()
    check("★단계 전부가 두 표 가운데 꼭 하나에 있다 — 새 단계는 파트를 고르는지 정해 표에 넣는다", len(kinds) >= 36 and kinds == set(U) | set(NOT_USES) and not set(U) & set(NOT_USES),
          (sorted(kinds ^ (set(U) | set(NOT_USES))), sorted(set(U) & set(NOT_USES))))
    f = side_files()
    for op, (body, hint) in NOT_USES.items():
        plain = bx.asm([item(op, "", body)], THREE, f)
        bad = []
        for n, text in (("target_pid 첫 줄", item(op, one(1), body)), ("끝 줄", item(op, "", body) + one(1)), ("target_pids", item(op, many("[1, 2]"), body)),
                        ("블록 목록", item(op, "", body) + blk([1])), ("값 없음", item(op, "    target_pid:\n", body)), ("0", item(op, one(0), body))):
            r = bx.asm([text], THREE, f)
            key = "target_pids" if n in ("target_pids", "블록 목록") else "target_pid"
            if r.rc != 1 or r.files or "Operation 1 (%s): 이 단계는 %s 를 쓰지 않는다 — " % (op, key) not in r.text or hint not in r.text:
                bad.append((n, r.rc, sorted(r.files), r.text[-300:]))
        check("★%s 에 적은 target_pid · target_pids — rc 1 · 산출 없음 · 단계 이름과 「%s」(적지 않으면 그대로 돈다)" % (op, hint), not bad and (plain.rc == 0 or op == "battery"),
              (plain.rc, bad[:2]))
    bad = []
    for op, (body, hint) in NOT_USES.items():   # 다른 이름 pid · pids — 예전엔 말없이 버렸다(2026-12-23). generate 의 pid 는 제 칸이다
        for key, v in (("pid", "1"), ("pids", "[1, 2]"), ("pids", "")):
            if (op, key) == ("generate", "pid"):
                continue
            r = bx.asm([item(op, "", body) + "    %s: %s\n" % (key, v)], THREE, f)
            if r.rc != 1 or r.files or "Operation 1 (%s): 이 단계는 %s 를 쓰지 않는다 — " % (op, key) not in r.text or hint not in r.text:
                bad.append((op, key, v, r.rc, r.text[-300:]))
    check("★다른 이름 pid · pids 도 같다(generate 의 pid 는 제 칸)", not bad, (len(bad), bad[:2]))
    bad = []
    for op, body in (("load", LOAD.replace("part: 1\n", "part: 1\n        target_pid: 2\n")), ("boundary", SPC.replace("part: 1\n", "part: 1\n        target_pids: [2]\n")),
                     ("rbe", RBE.replace("part: 1\n", "part: 1\n        target_pid: 2\n")), ("contact", CONT.replace("slave: 1\n", "slave: 1\n        target_pid: 2\n")),
                     ("contact", CONT.replace("slave: 1\n", "slave: { target_pid: 1 }\n")), ("contact", CONT.replace("master: 2\n", "master:\n          target_pids: [2]\n")),
                     ("load", LOAD.replace("part: 1\n", "target_pid: 1\n"))):
        r = bx.asm([item(op, "", body)], THREE, f)
        if r.rc != 1 or r.files or "(%s): 이 단계는 target_pid" % op not in r.text or NOT_USES[op][1] not in r.text:
            bad.append((op, body[:60], r.rc, r.text[-300:]))
    check("★loads[] · boundaries[] · constraints[] · contacts[] 항목 안 · slave · master 안에 적어도 같다", not bad, bad[:2])
    r = bx.asm([item("refine", one(1), "    ratio: 2\n"), item("control", one(1), "    endtime: 0.01\n")], THREE)
    check("뒤 항목에 적어도 처음부터 멈춘다 — 항목 번호 2 · 산출 없음", r.rc == 1 and not r.files and "Operation 2 (control)" in r.text, (r.rc, r.text[-300:]))


def part_i(bx):
    print("[I 없는 파트 번호 — 파트를 고르는 단계 전부 rc 1 · 산출 없음 · 그 번호를 적는다 · 이어 돌리기는 그 단계 시점의 덱으로]")
    f = side_files()
    U = uses()
    sel = {"99999": ("99999", one(99999)), "[1, 99999]": ("99999", many("[1, 99999]")), "[99999, 1, 88888]": ("88888, 99999", many("[99999, 1, 88888]")),
           "-5": ("", one(-5)), "[1, -5]": ("", many("[1, -5]")), "[1, 0]": ("", many("[1, 0]")), "0-2": ("", one("0-2"))}
    each = {op for op, _, _ in per_part_cases()} - {"elform"} | {"extract-surface"}   # 파트마다 돈다 — 첫 없는 번호에서 멈춘다
    bolt = open(os.path.join(EX, "cnrb2solid", "bolt_simple.k"), encoding="utf-8").read()
    for op, body in U.items():
        deck = bolt if op == "cnrb2solid" else bent_two() if op in ("formstrain", "quad8", "tria6") else mat_deck() if op == "matdb" else THREE
        bad = []
        for n, (ids, s) in sel.items():
            r = bx.asm([item(op, s, body)], deck, f)
            want = "은 파트 번호가 아니다" if not ids else ids if op == "cnrb2solid" else "PID %s not found in model" % ("99999" if op in each else ids)
            if r.rc != 1 or r.files or want not in r.text:
                bad.append((n, r.rc, sorted(r.files), r.text[-300:]))
        check("★%s — 없는 번호 하나 · 섞임 · 여럿 · 음수 · 목록의 0 이 모두 rc 1 · 산출 없음" % op, not bad, bad[:2])
    miss = {"load": (LOAD, "part: 1\n", "part: 99999\n"), "boundary": (SPC, "part: 1\n", "part: 99999\n"), "rbe": (RBE, "part: 1\n", "part: 99999\n"),
            "contact": (CONT, "slave: 1\n", "slave: 99999\n"), "contact pid": (CONT, "slave: 1\n", "slave: { pid: 99999 }\n"),
            "contact pids": (CONT, "master: 2\n", "master: { pids: [2, 99999] }\n"), "contact 세그먼트": (CONT, "slave: 1\n", "slave: { pid: 99999, as_segment: true }\n")}
    bad = []
    for n, (body, a, b) in miss.items():
        op = n.split()[0]
        alone = lambda x, op=op: "model: m.k\noutput: o.k\n" + textwrap.dedent(re.sub(r"(slave|master): (\d+)", r"\1: { pid: \2 }", x.replace("constraints:", "rbe:")))   # 단독의 목록 키 · 쪽 꼴
        r = bx.asm([item(op, "", body.replace(a, b))], THREE, f)
        r2 = bx.run(op, alone(body.replace(a, b)), THREE, f)
        ok = bx.run(op, alone(body), THREE, f)
        if r.rc != 1 or r2.rc != 1 or r.files or r2.files or ok.rc != 0 or any("%s: PID 99999 not found in model" % op not in x.text for x in (r, r2)):
            bad.append((n, r.rc, r2.rc, ok.rc, r.text[-200:], r2.text[-200:]))
    check("★제 칸을 쓰는 단계(load · boundary · rbe 의 part, contact 의 slave · master)도 같다 — assemble · 단독", not bad, bad[:2])
    r, r2 = bx.asm([item("contact", "", CONT.replace("slave: 1\n", "slave: { pids: [1, -5] }\n"))], THREE), bx.run(
        "contact", "model: m.k\noutput: o.k\n" + textwrap.dedent(CONT.replace("slave: 1\n", "slave: { pids: [1, -5] }\n")), THREE)
    check("contact pids 의 음수 — rc 1 · 산출 없음(assemble · 단독)", r.rc == r2.rc == 1 and not r.files and not r2.files and "-5" in r.text and "-5" in r2.text, (r.rc, r2.rc))
    # 이어 돌리기 — 앞 단계(merge)가 비운 파트 1
    bad = []
    for op, body in U.items():
        if op in ("cnrb2solid", "formstrain", "quad8", "tria6", "matdb", "extract-surface"):
            continue
        r = bx.asm([MERGE12, item(op, one(1), body)], THREE, f)
        if r.rc != 1 or r.files or "PID 1 not found in model" not in r.text or "앞 단계가 모두 지웠다" not in r.text:
            bad.append((op, r.rc, sorted(r.files), r.text[-300:]))
    for op, body in (("matdb", GLASS), ("load", LOAD), ("boundary", SPC), ("rbe", RBE), ("contact", CONT)):
        r = bx.asm([MERGE12, item(op, one(1) if op == "matdb" else "", body)], THREE, f)
        if r.rc != 1 or r.files or "PID 1" not in r.text or "앞 단계가 모두 지웠다" not in r.text:
            bad.append((op, r.rc, sorted(r.files), r.text[-300:]))
    check("★같은 실행의 앞 merge 가 요소를 모두 지운 파트를 고르면 rc 1 — *PART 카드가 남아 있어도(단계 전부)", not bad, bad[:3])
    # 앞 단계가 지은 파트
    m = bx.asm([MERGE12], THREE)
    new = max(mids(m.k)) if m.k else 0
    bad = []
    for op, s, body in (("hfdamp", one(new), U["hfdamp"]), ("elform", one(new), "    target_elform: 1\n"),
                        ("contact", "", CONT.replace("slave: 1\n", "slave: %d\n" % new).replace("master: 2\n", "master: 3\n"))):
        r = bx.asm([MERGE12, item(op, s, body)], THREE, f)
        if r.rc != 0 or not r.files:
            bad.append((op, r.rc, r.text[-300:]))
    gen = bx.asm([item("generate", "", NOT_USES["generate"][0]), item("contact", "", CONT.replace("slave: 1\n", "slave: 50\n").replace("master: 2\n", "master: 50\n"))], THREE)
    check("★앞 단계가 새로 지은 파트(merge 의 새 번호 · generate 의 pid)는 있는 번호다 — rc 0", new > 3 and not bad and gen.rc == 0, (new, bad[:2], gen.rc, gen.text[-300:]))
    bat = B.battery_yaml("stacked", {"mode": "dent"})
    bt = lambda v: bx.asm(["  - type: battery\n    config: bat.yaml\n", item("contact", "", CONT.replace("slave: 1\n", "slave: %d\n" % v))], THREE, {"bat.yaml": bat})
    r, r2 = bt(11), bt(99999)
    check("앞 battery 가 얹은 파트(11)도 있는 번호 · 없으면 rc 1", r.rc == 0 and "PID 99999 not found" in r2.text and r2.rc == 1, (r.rc, r2.rc, r.text[-400:]))
    st = lambda kws, op, s, body: bx.asm([item("strip", "", "    keywords: [%s]\n" % kws), item(op, s, body)], THREE, f)
    r, r2, r3 = st("ELEMENT, PART", "refine", one(1), "    ratio: 2\n"), st("ELEMENT", "hfdamp", one(1), U["hfdamp"]), st("PART", "refine", one(1), "    ratio: 2\n")
    check("앞 strip 이 요소와 *PART 를 다 지운 파트는 없는 번호 · 한쪽이 남으면 있는 번호", r.rc == 1 and not r.files and "PID 1 not found in model" in r.text and r2.rc == r3.rc == 0,
          (r.rc, r2.rc, r3.rc, r.text[-300:]))
    r = bx.asm([item("strip", "", "    keywords: [ELEMENT_SHELL, PART]\n"), item("refine", one(1), "    ratio: 2\n")], THREE, f)
    check("strip 이 다른 요소 키워드만 지웠으면 남은 덱 줄의 요소로 본다", r.rc == 0, (r.rc, r.text[-300:]))
    ref = item("refine", one(1), "    ratio: 2\n")
    r, r2 = bx.asm([ref, item("contact", "", CONT)], THREE), bx.asm([ref, item("contact", "", CONT)], bent_two())
    check("앞 refine 이 자식으로 갈아 끼운 파트는 있는 번호(솔리드 · 셸)", r.rc == r2.rc == 0, (r.rc, r2.rc, r.text[-300:], r2.text[-300:]))
    # 카드만 있는 파트 — 번호는 덱에 있다
    beam = THREE.rstrip()[:-4] + "\n".join(["*SECTION_BEAM", f10(91, 1), f10("1.0", "1.0"), "*PART", "beam", f10(9, 91, 1), "*NODE", "%8d%16.6f%16.6f%16.6f" % (9001, 0, 0, 20),
                                            "%8d%16.6f%16.6f%16.6f" % (9002, 1, 0, 20), "*ELEMENT_BEAM", "%8d%8d%8d%8d%8d" % (9001, 9, 9001, 9002, 0), "*END", ""])
    r = bx.asm([item("hfdamp", many("[1, 9]"), U["hfdamp"])], beam, f)
    r2 = bx.asm([item("contact", "", CONT.replace("slave: 1\n", "slave: 9\n"))], beam, f)
    r3 = bx.run("contact", "model: m.k\noutput: o.k\n" + textwrap.dedent(CONT.replace("slave: 1\n", "slave: { pid: 9 }\n").replace("master: 2\n", "master: { pid: 2 }\n")), beam)
    check("보 요소만 있는 파트는 없는 번호가 아니다(hfdamp · contact · 단독 contact rc 0)", r.rc == r2.rc == r3.rc == 0, (r.rc, r2.rc, r3.rc, r.text[-200:], r2.text[-200:], r3.text[-200:]))
    # 인클루드 — 보 파트의 카드가 인클루드에만 · 요소만 인클루드에 있고 *PART 카드는 없는 파트
    head, tail = beam[:beam.index("*SECTION_BEAM")], beam[beam.index("*SECTION_BEAM"):]
    split_deck, inc = head + "*INCLUDE\np.k\n*END\n", dict(f, **{"p.k": "*KEYWORD\n" + tail})
    r, r2 = bx.asm([item("hfdamp", one(9), U["hfdamp"])], split_deck, inc), bx.asm([item("hfdamp", one(8), U["hfdamp"])], split_deck, inc)
    r3 = bx.run("contact", "model: m.k\noutput: o.k\n" + textwrap.dedent(CONT.replace("slave: 1\n", "slave: { pid: 9 }\n").replace("master: 2\n", "master: { pid: 2 }\n")), split_deck, inc)
    check("*PART 카드가 인클루드에만 있어도 있는 번호(assemble hfdamp · 단독 contact) · 어디에도 없으면 rc 1", r.rc == r3.rc == 0 and r2.rc == 1 and "PID 8 not found" in r2.text,
          (r.rc, r2.rc, r3.rc, r.text[-200:], r3.text[-200:]))
    bare = {"p.k": "*KEYWORD\n*ELEMENT_SOLID\n%8d%8d%s\n*END\n" % (900, 6, "".join("%8d" % n for n in (1, 2, 5, 4, 10, 11, 14, 13)))}
    r = bx.asm([item("refine", one(6), "    ratio: 2\n")], THREE.rstrip()[:-4] + "*INCLUDE\np.k\n*END\n", bare)
    r2 = bx.run("contact", "model: m.k\noutput: o.k\n" + textwrap.dedent(CONT.replace("slave: 1\n", "slave: { pid: 6 }\n").replace("master: 2\n", "master: { pid: 2 }\n")),
                THREE.rstrip()[:-4] + "*INCLUDE\np.k\n*END\n", bare)
    check("요소만 인클루드에 있는 파트도 있는 번호 — refine 은 인클루드 안내로 rc 1 · contact 은 rc 0", r.rc == 1 and "not found in model" not in r.text and "flatten_includes" in r.text and
          r2.rc == 0, (r.rc, r2.rc, r.text[-300:], r2.text[-300:]))


def part_j(bx):
    print("[J 단독 명령 — 조립기를 거치지 않는 것까지 없는 번호는 rc 1 · 산출 없음 · 있는 번호만이면 그대로 돈다]")
    f = side_files()
    head = "model: m.k\noutput: o.k\n"
    U = uses()
    yaml = {op: (lambda v, op=op: (head + "target_pids: [%s]\n" % v + textwrap.dedent(U[op]))) for op in ("refine", "elform", "bend", "warpage", "hfdamp")}
    soft = yaml["bend"]   # PID 2 의 재질은 E 를 읽지 않는 종류다 — 초기 응력을 셀 E · nu 를 준다(2026-12-23 부터 없으면 rc 1)
    yaml["bend"] = lambda v: "material:\n  E: 210000.0\n  nu: 0.3\n" + soft(v)
    yaml.update({
        "matswap": lambda v: head + "bundle: b.k\npids: [%s]\n" % v, "convert": lambda v: head + "target_pids: [%s]\n" % v,
        "wrap": lambda v: head + "target_pid: [%s]\n" % v + textwrap.dedent(U["wrap"]),
        "merge": lambda v: head + "direction: z\nmethod: vrh\nmerge:\n  - pids: [%s]\n    name: H\n" % v,
        "tetremesh": lambda v: head + "backend: localimprove\ntarget_pids: [%s]\n" % v,
        "optimize": lambda v: head + "optimize: rubber\ntssfac: 0.67\npids: [%s]\n" % v,
        "ale": lambda v: head + "ale_parts:\n" + "".join("  - pid: %s\n    material: air\n" % x for x in v.split(", ")),
        "ale fsi": lambda v: head + "ale_parts:\n  - pid: 3\n    material: air\nfsi_pids: [%s]\n" % v,
        "ale detonation": lambda v: head + "ale_parts:\n  - pid: 3\n    material: tnt\ndetonation:\n  pid: %s\n  x: 0\n  y: 0\n  z: 0\n" % (v if ", " not in v else "2" if v == "1, 2" else "99999")})
    for n, y in yaml.items():
        op = n.split()[0]
        good = bx.run(op, y("1, 2"), THREE, f)
        bad = []
        for v in ("99999", "1, 99999", "99999, 1", "1, -5"):
            r = bx.run(op, y(v), THREE, f)
            if r.rc != 1 or r.files or ("-5" if "-5" in v and n != "ale detonation" else "99999") not in r.text:
                bad.append((v, r.rc, sorted(r.files), r.text[-300:]))
        check("★단독 %s — 없는 번호 하나 · 섞임 · 음수 rc 1 · 산출 없음 · 있는 번호 rc 0" % n, good.rc == 0 and good.files and not bad, (good.rc, good.text[-200:], bad[:2]))
    bad = []
    for n, form in (("블록", "  - pids:\n      - 1\n      - %d\n    name: H\n"), ("이름 뒤 한 줄", "  - name: H\n    pids: [1, %d]\n"), ("이름 뒤 블록", "  - name: H\n    pids:\n      - 1\n      - %d\n")):
        r, r2, r3 = (bx.run("merge", head + "direction: z\nmethod: vrh\nmerge:\n" + form % v, THREE) for v in (99999, 2, -5))
        if not (r.rc == r3.rc == 1 and not r.files and not r3.files and "PID 99999" in r.text and "PID -5" in r3.text and r2.rc == 0):
            bad.append((n, r.rc, r2.rc, r3.rc, r.text[-200:], r3.text[-200:]))
    check("단독 merge 의 다른 목록 꼴 셋도 같다", not bad, bad[:2])
    nocard = "\n".join(hexes(2) + ["*END", ""])
    r, r2 = (bx.run("optimize", head + "optimize: rubber\ntssfac: 0.67\npids: [%s]\n" % v, nocard) for v in ("1, 2", "1, 3"))
    check("*PART 카드가 없는 조각 덱은 요소의 파트 번호로 본다", r.rc == 0 and r2.rc == 1 and "PID 3 not found" in r2.text, (r.rc, r2.rc, r.text[-200:]))
    r = bx.run("ale", yaml["ale"]("1, 2"), THREE.replace("*PART\n", "*PART_INERTIA\n"), f)
    check("ale — 옵션 꼴 *PART_INERTIA 로 정의한 파트는 고칠 카드를 못 찾아 rc 1(없는 번호라 하지 않는다)", r.rc == 1 and not r.files and "옵션 꼴" in r.text, (r.rc, r.text[-300:]))

    def argv(args, name="a.yaml", text=""):
        d = tempfile.mkdtemp(dir=bx.top)
        for nm, tx in (("m.k", THREE), (name, text)):
            open(os.path.join(d, nm), "w", encoding="utf-8").write(tx)
        p = subprocess.run([bx.b] + args, cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
        return Out(p.returncode, p.stdout + p.stderr, {n: b"" for n in os.listdir(d) if n.startswith("o")})
    sq = lambda ids: "parts:\n" + "".join("  - pid: %d\n    eps_x: 0.0\n    eps_y: 0.0\n    eps_z: -0.01\n" % i for i in ids) + "material:\n  E: 210000.0\n  nu: 0.3\n"
    good, gone, mix = (argv(["squeeze", "m.k", "a.yaml", "o"], text=sq(v)) for v in ([1, 2], [99999], [1, 99999]))
    check("★단독 squeeze 도 같다(예전엔 「skipping」 경고 뒤 rc 0)", good.rc == 0 and good.files and gone.rc == mix.rc == 1 and not gone.files and not mix.files and "PID 99999 not found" in mix.text,
          (good.rc, gone.rc, mix.rc, mix.text[-300:]))
    ex = lambda v: argv(["extract-surface", "m.k", "o.k", "--pid", v, "--thickness", "0.1", "--output-pid", "500"])
    good, gone, neg = ex("1"), ex("99999"), ex("-5")
    check("extract-surface --pid 의 없는 번호 · 음수도 rc 1", good.rc == 0 and gone.rc == neg.rc == 1 and not gone.files and not neg.files and "파트 번호가 아니다" in neg.text,
          (good.rc, gone.rc, neg.rc, neg.text[-200:]))
    bent, flat = (os.path.join(EX, "teardrop", "teardrop_%s.k" % x) for x in ("bent", "flat"))
    good, gone, mix = (argv(["map", "--target-pids", v, bent, flat, "o.k"]) for v in ("1", "99999", "1,99999"))
    check("★map --target-pid(s) 도 같다", good.rc == 0 and good.files and gone.rc == mix.rc == 1 and not gone.files and not mix.files and "map: PID 99999 not found" in mix.text,
          (good.rc, gone.rc, mix.rc, good.text[-200:], mix.text[-300:]))


def part_k(bx):
    print("[K 없다고 단정할 수 없는 번호 — *PART 의 번호가 매개변수(iga 산출) · 못 읽은 인클루드]")
    slave = lambda v: CONT.replace("slave: 1\n", "slave: { pid: %d }\n" % v).replace("master: 2\n", "master: { pid: 1 }\n")
    con = lambda v: item("contact", "", slave(v))
    alone = lambda v: "model: m.k\noutput: o.k\n" + textwrap.dedent(slave(v))
    ref = lambda v: item("refine", one(v), "    ratio: 2\n")
    iga = item("iga", many("[1, 2]"), "    targets:\n      - element_size: 1.0\n")   # 새 파트 4 · 5 — 파일마다 `&id` 의 값이 다르다(*PARAMETER_LOCAL)
    g = bx.asm([iga], THREE)
    side = {n: b.decode("utf-8") for n, b in g.files.items() if n != "o.k"}
    got = []
    for v in (4, 5, 6):
        rs = [bx.asm([iga, con(v)], THREE), bx.asm([con(v)], g.k or "", side), bx.run("contact", alone(v), g.k or "", side)]
        got.append([(r.rc, "PID %d not found in model" % v in r.text, "[WARN] contact" in r.text) for r in rs])
    check("★iga 가 낸 파트(4 · 5)는 있는 번호다 — 같은 실행 · 두 걸음 · 단독 contact 모두 rc 0, 없는 6 은 rc 1", len(side) == 2 and got == [[(0, False, False)] * 3] * 2 + [[(1, True, False)] * 3], got)
    deck = lambda *cards: THREE.rstrip()[:-4] + "\n".join(cards) + "\n*END\n"
    part = ["*PART", "매개변수 파트", "     &newp         1         1"]
    bad = []
    for n, cards in (("고정 폭", ["*PARAMETER", "I     newp        50"]), ("쉼표", ["*PARAMETER", "I newp, 50"]), ("둘째 짝 · 대문자", ["*PARAMETER", "Rthick           1.0INEWP            50"])):
        for v, rc in ((50, 0), (51, 1)):
            for r in (bx.asm([con(v)], deck(*cards, *part)), bx.run("contact", alone(v), deck(*cards, *part))):
                if r.rc != rc or bool(r.files) != (rc == 0) or "[WARN] contact" in r.text or ("PID 51 not found in model — 덱에 없는" in r.text) != (rc == 1):
                    bad.append((n, v, r.rc, r.text[-300:]))
    check("★*PART 의 번호로 쓴 &이름 은 *PARAMETER 의 값으로 본다", not bad, bad[:2])
    local = {"p.k": "*KEYWORD\n*PARAMETER_LOCAL\nI     newp        50\n*END\n"}
    bad = []
    for n, d, side, why in (("식", deck("*PARAMETER_EXPRESSION", "I     newp 49+1", *part), {}, "&NEWP 의 값을 읽지 못했다"), ("정의 없음", deck(*part), {}, "&NEWP 의 값을 읽지 못했다"),
                            ("다른 파일의 _LOCAL", deck("*INCLUDE", "p.k", *part), local, "&NEWP 의 값을 읽지 못했다"), ("없는 인클루드", deck("*INCLUDE", "absent.k"), {}, "「absent.k」 를 찾지 못했다"),
                            ("_TRANSFORM", deck("*INCLUDE_TRANSFORM", "p.k", f10(0, 0, 100), f10(0, 0, 0), "", f10(0)), local, "`*INCLUDE_TRANSFORM` 「p.k」")):
        for r in (bx.asm([con(50)], d, side), bx.run("contact", alone(50), d, side)):   # 번호만 적는 op — 거기 있는 파트일 수 있다
            if r.rc != 0 or not r.files or "[WARN] contact: PID 50 이 읽은 덱에 없다" not in r.text or why not in r.text:
                bad.append((n, "contact", r.rc, r.text[-300:]))
        for op, r in (("refine", bx.asm([ref(50)], d, side)), ("load", bx.asm([item("load", "", LOAD.replace("part: 1\n", "part: 50\n"))], d, side)),
                      ("tetremesh", bx.run("tetremesh", "model: m.k\noutput: o.k\nbackend: localimprove\ntarget_pids: [50]\n", d, side))):   # 요소를 고치는 op — 고칠 것이 없다
            if r.rc != 1 or r.files or "%s: PID 50 not found in model — 읽은 덱에 없는" % op not in r.text or why not in r.text:
                bad.append((n, op, r.rc, r.text[-300:]))
        bads = CONT.replace("slave: 1\n", "slave: { pids: [1, -5] }\n").replace("master: 2\n", "master: { pid: 2 }\n")
        for want, r in (("-5", bx.asm([item("contact", "", bads)], d, side)), ("PID -5 not found", bx.run("contact", "model: m.k\noutput: o.k\n" + textwrap.dedent(bads), d, side)),
                        ("앞 단계가 모두 지웠다", bx.asm([MERGE12, con(50)], d, side))):   # 음수 · 앞 단계가 비운 파트(master 1)는 단정한다
            if r.rc != 1 or r.files or want not in r.text:
                bad.append((n, "단정", r.rc, r.text[-300:]))
    check("★덱을 다 못 읽었으면 까닭을 적는다 — 번호만 적는 contact 은 [WARN] 뒤 그대로 · 요소를 고치는 op 은 rc 1", not bad, bad[:3])
    d = deck("*INCLUDE", "absent.k")
    ale = lambda pid, fsi: bx.run("ale", "model: m.k\noutput: o.k\nale_parts:\n  - pid: %d\n    material: air\nfsi_pids: [%d]\n" % (pid, fsi), d)
    r, r2, r3 = ale(3, 50), ale(50, 1), bx.run("ale", "model: m.k\noutput: o.k\nale_parts:\n  - pid: 3\n    material: air\nfsi_pids: [50]\n", THREE)
    check("ale — 번호만 적는 fsi_pids 는 [WARN], 카드를 고치는 ale_parts 는 rc 1", r.rc == 0 and "[WARN] ale: PID 50" in r.text and r2.rc == r3.rc == 1 and not r2.files and "absent.k" in r2.text,
          (r.rc, r2.rc, r3.rc, r.text[-300:], r2.text[-300:]))


def six_kinds():
    """파트 일곱 갈래 — 1 육면체 · 2 사각 셸 · 3 사면체 · 4 보 · 5 *PART 카드만 · 6 두께 셸 · 7 삼각 셸. SIGY 있는 재질이라 formstrain 도 돈다"""
    L, n = ["*KEYWORD", "*NODE"], 0
    grid = {}
    for g in range(5):
        for k in range(2):
            for j in range(2):
                for i in range(3):
                    n += 1
                    grid[g, i, j, k] = n
                    L.append("%8d%16.6f%16.6f%16.6f" % (n, 10 * g + i, j, k + (0.2 * i * i if g == 1 else 0)))
    row = lambda *v: "".join("%8d" % x for x in v)
    hexa = lambda g, i: [grid[g, i, 0, 0], grid[g, i + 1, 0, 0], grid[g, i + 1, 1, 0], grid[g, i, 1, 0], grid[g, i, 0, 1], grid[g, i + 1, 0, 1], grid[g, i + 1, 1, 1], grid[g, i, 1, 1]]
    L += ["*ELEMENT_SOLID"] + [row(1 + i, 1, *hexa(0, i)) for i in (0, 1)]
    c = hexa(2, 0)
    for e, q in enumerate(((0, 1, 2, 6), (0, 2, 3, 6), (0, 3, 7, 6), (0, 7, 4, 6), (0, 4, 5, 6), (0, 5, 1, 6))):
        v = [c[z] for z in q]
        L.append(row(10 + e, 3, *(v + [v[3]] * 4)))
    c = hexa(1, 0), hexa(1, 1)
    L += ["*ELEMENT_SHELL", row(20, 2, *c[0][:4]), row(21, 2, *c[1][:4]), row(22, 7, c[0][4], c[0][5], c[0][6], c[0][6])]
    L += ["*ELEMENT_BEAM", row(30, 4, grid[3, 0, 0, 0], grid[3, 1, 0, 0], grid[3, 0, 1, 0]), "*ELEMENT_TSHELL"] + [row(40 + i, 6, *hexa(4, i)) for i in (0, 1)]
    for p, s in ((1, 1), (2, 2), (3, 3), (4, 4), (5, 1), (6, 6), (7, 2)):
        L += ["*PART", "p%d" % p, f10(p, s, 1)]
    L += ["*SECTION_SOLID", f10(1, 1), "*SECTION_SOLID", f10(3, 10), "*SECTION_SHELL", f10(2, 2, 0.83, 3), f10(0.5, 0.5, 0.5, 0.5), "*SECTION_BEAM", f10(4, 1), f10(1, 1),
          "*SECTION_TSHELL", f10(6, 1), "*MAT_PIECEWISE_LINEAR_PLASTICITY", f10(1, "7.85E-9", 210000.0, 0.3, 200.0, 1000.0), "", "", "", "*END"]
    return "\n".join(L) + "\n"


def part_l(bx):
    print("[L 번호는 있는데 이 단계가 바꿀 꼴의 요소가 없는 파트 — [WARN] 한 줄 · rc 는 그대로(사용자 결정 12-22 「경고 한 줄을 더한다」)]")
    U, deck = uses(), six_kinds()
    any_ = {1, 2, 3, 6, 7}
    takes = {"tet10": ({3}, "사면체"), "hex20": ({1, 6}, "육면체"), "quad8": ({2}, "사각 셸"), "tria6": ({7}, "삼각 셸"), "refine": (any_, "셸 · 솔리드"),
             "split": ({1, 6}, "육면체 · 오면체 · 두께 셸"), "wrap": ({1, 3}, "셸 · 솔리드"), "fillet": ({1, 6}, "육면체 · 오면체 · 두께 셸"), "formstrain": ({2, 7}, "사각 셸 · 삼각 셸")}
    stops = {"wrap": {2, 6, 7}}   # wrap 은 솔리드만 — 셸 · 두께 셸뿐인 파트는 멈춘다(2026-12-26 · squeeze · bend 와 같은 규칙)
    warn = lambda r: [l.strip() for l in r.text.splitlines() if "바꿀 요소(" in l]
    line = lambda op, ids, what: "[WARN] %s: PID %s 에는 이 단계가 바꿀 요소(%s)가 없다 — 그 파트는 그대로 둔다" % (op, ", ".join(map(str, ids)), what)
    for op, (ok, what) in takes.items():
        bad = []
        for p in range(1, 8):
            r = bx.asm([item(op, one(p), U[op])], deck)
            if p in stops.get(op, ()):
                if r.rc != 1 or r.files or op + " 은 솔리드만" not in r.text:
                    bad.append((p, r.rc, r.files, r.text[-200:]))
            elif r.rc != 0 or r.k is None or warn(r) != ([] if p in ok else [line(op, [p], what)]):
                bad.append((p, r.rc, warn(r), r.text[-200:]))
        check("★%s — 바꿀 요소가 있는 파트 %s 는 말이 없고 나머지는 [WARN] 한 줄 · rc 0%s" % (op, sorted(ok), " · %s 는 rc 1" % sorted(stops[op]) if op in stops else ""), not bad, bad[:2])
        it = lambda sel: [item(op, sel, U[op])]
        good = min(ok)
        mix, lone, every = bx.asm(it(many([good, 5, 4])), deck), bx.asm(it(one(good)), deck), bx.asm(it(""), deck)
        ids = sorted(int(x) for l in warn(mix) for x in re.search(r"PID ([\d, ]+) 에는", l).group(1).split(","))
        check("%s 섞인 목록 — 4 · 5 를 말하고 산출은 고칠 파트만 적은 것과 같다 · 파트를 안 적으면 말이 없다" % op,
              mix.rc == 0 and mix.files == lone.files and ids == [4, 5] and not warn(every), (mix.rc, warn(mix), warn(every), mix.text[-300:]))
    w = side_files()
    for op in ("bend", "warpage", "merge"):
        r, r2 = bx.asm([item(op, many([1, 4, 5]), U[op])], deck, w), bx.asm([item(op, one(5), U[op])], deck, w)
        check("%s 섞인 목록은 [WARN] · 요소 있는 파트가 하나도 없으면 예전처럼 rc 1" % op, r.rc == 0 and warn(r) == [line(op, [4, 5], "셸 · 솔리드")] and r2.rc == 1 and not r2.files,
              (r.rc, warn(r), r2.rc, r.text[-300:]))
    r, r2 = bx.asm([item("disconnect", one(2), "    mode: full\n")], deck), bx.asm([item("disconnect", one(6), "    mode: full\n")], deck)
    check("disconnect full — 셸 파트는 [WARN] · 두께 셸은 제 글 하나만", r.rc == 0 and warn(r) == [line("disconnect full", [2], "육면체 · 사면체 · 오면체")] and r2.rc == 0 and not warn(r2) and
          "두께 셸(*ELEMENT_TSHELL)" in r2.text, (r.rc, warn(r), r2.rc, r2.text[-300:]))
    r = bx.asm([item("refine", one(1), U["refine"]), item("wrap", one(1), U["wrap"])], deck)
    r2 = bx.run("refine", "model: m.k\noutput: o.k\ntarget_pids: [1, 5]\n" + textwrap.dedent(U["refine"]), deck)
    check("앞 단계가 더한 요소도 센다 · 단독 명령도 같은 글", r.rc == 0 and not warn(r) and r2.rc == 0 and warn(r2) == [line("refine", [5], "셸 · 솔리드")], (r.rc, warn(r), r2.rc, warn(r2)))
    r = bx.asm([item("wrap", many([1, 5]), U["wrap"])], deck)
    check("wrap — 요소 없는 파트의 반지름(1.0)을 층 차례와 견주지 않는다", r.rc == 0 and "has smaller radius" not in r.text, r.text[-300:])


# 단독 명령마다 맨 위에서 읽는 파트 칸(없으면 {}) · 받지 않는 target_pid(s) 에 답하는 말 — 도움말 사례가 있는 명령 전부가 여기 있어야 한다
PICK2 = ("target_pid", "target_pids")
OWN = {op: PICK2 for op in ("convert", "refine", "elform", "disconnect", "offset", "restack", "formstrain", "warpage", "bend", "indent", "matdb", "hfdamp", "place_fragment")}
OWN.update({"wrap": ("target_pid",), "tetremesh": ("target_pids",), "cnrb2spring": ("target_pids",), "matswap": ("pid", "pids"), "optimize": ("pid", "pids"),
            "generate": ("pid",), "refshell": ("pid",), "meshfix": ("pid",), "surfmesh": ("pids",)})
NOCMD = "파트를 고르지 않는 명령이다"
HINT = {"wrap": "대상 파트는 target_pid 에", "tetremesh": "대상 파트는 target_pids 에", "cnrb2spring": "대상 파트는 target_pids 에", "matswap": "pid · pids 에", "optimize": "pid · pids 에",
        "generate": "만들 파트의 번호는 pid 에", "refshell": "만들 파트의 번호는 pid 에", "meshfix": "대상 파트는 pid 에", "surfmesh": "대상 파트는 pids 에",
        "squeeze": "parts[] 항목의 pid 에", "iga": "targets[] 항목의 target_pid", "merge": "merge[] 항목의 pids 에", "ale": "ale_parts[] 항목의 pid 에", "cclip": "clips[] 항목의 pid 에",
        "pressmap": "layers[] 항목의 pid 에",
        "load": "loads[] 항목의 part 에", "boundary": "boundaries[] 항목의 part 에", "rbe": "constraints[] · rbe[] 항목의 part 에", "contact": "contacts[] 항목의 slave · master 에",
        "assemble": "operations[] 항목 바로 아래에", "cnrb2solid": "이 명령은 모든 CNRB 를 바꾼다", "applyfold": "groups 파일의 parts 에", "extract-parts": "parts · part_titles 에"}
STRICT = ("id_floor", "rebind_entities_after_remesh", "cad_solid_merge_to_deck", "apply_carryover_plan", "deck_variants", "place_fragment",
          "relaxbundle", "relaxjudge", "statetransfer")   # 모르는 키를 늘 거절한다
FREE = ("generate-var", "battery", "update", "strip", "relax", "stabilize", "database", "implicit", "explicit", "modal", "modelmeta", "foldsurface", "stackwrap",
        "linkage-fit", "section", "surfview", "stackdiagram", "cleanup-nodes", "export_solver", "decktables", "meshtables", "prestressgate")


def part_m(bx):
    print("[M 단독 명령 — 받지 않는 파트 칸은 rc 1 · 산출 없음 · 제 칸 이름(예전엔 모르는 키 경고 뒤 덱 전체 · rc 0)]")
    specs = [s for s in YK.OPS if s["cmds"] and YK.target_of(s)]
    names = {s["name"] for s in specs}
    known = set(OWN) | set(HINT) | set(STRICT) | set(FREE)
    check("★설정 파일을 읽는 명령 전부가 표에 있다 — 새 명령은 파트를 고르는지 정해 표에 넣는다", len(names) >= 45 and names <= known and not set(FREE) & (set(OWN) | set(HINT)), sorted(names - known))
    for spec in specs:
        op, tgt = spec["name"], YK.target_of(spec)
        base = tempfile.mkdtemp(dir=bx.top)
        for need in spec["needs"]:
            os.makedirs(os.path.dirname(os.path.join(base, need)), exist_ok=True)
            shutil.copy(os.path.join(KR, need), os.path.join(base, need))
        for n, t in spec["files"].items():
            os.makedirs(os.path.dirname(os.path.join(base, n)) or base, exist_ok=True)
            open(os.path.join(base, n), "w", encoding="utf-8").write(t)
        go = lambda d, c: subprocess.run([bx.b] + c.split()[1:], cwd=d, capture_output=True, text=True, timeout=900, env=YK.ENV, encoding="utf-8", errors="replace")
        for c in spec["cmds"][:-1]:
            go(base, c)
        tree = lambda d: sorted(os.path.relpath(os.path.join(r, x), d) for r, _, fs in os.walk(d) for x in fs)
        before, bad, quiet = tree(base), [], []
        own = OWN.get(op, ())
        for key in ("target_pid", "target_pids", "pid", "pids"):
            if key in own:
                continue
            many = key.endswith("s")
            for tag, line in (("값", "%s: %s\n" % (key, "[1]" if many else "1")), ("빈 값", key + ":\n"), ("블록", key + ":\n  - 1\n"), ("끝 줄", None)):
                d = tempfile.mkdtemp(dir=bx.top)
                shutil.copytree(base, d, dirs_exist_ok=True)
                y = os.path.join(d, tgt)
                text = open(y, encoding="utf-8").read()
                open(y, "w", encoding="utf-8").write(line + text if line else text + ("" if text.endswith("\n") else "\n") + "%s: 1\n" % key)
                p = go(d, spec["cmds"][-1])
                out = p.stdout + p.stderr
                if key.startswith("target") or "target_pid" in own or "target_pids" in own:
                    want = "%s 를 쓰지 않는다 — " % key
                    if p.returncode != 1 or [x for x in tree(d) if x != "extract_report.json"] != before or (op not in STRICT and (want not in out or HINT.get(op, NOCMD if not own else "대상 파트는 target_pid") not in out)):
                        bad.append((key, tag, p.returncode, [x for x in tree(d) if x not in before][:3], out[-300:]))
                elif tag == "값" and op not in STRICT and "쓰지 않는다 — " in out:
                    quiet.append((key, p.returncode, out[-300:]))
                shutil.rmtree(d, ignore_errors=True)
        check("★%s — %s" % (op, "파트 칸은 %s 뿐이다" % " · ".join(own) if own else "맨 위에서 파트 칸을 받지 않는다"), not bad and not quiet, (len(bad), bad[:2], quiet[:2]))
        shutil.rmtree(base, ignore_errors=True)
    f = side_files()
    head, bad = "model: m.k\noutput: o.k\n", []
    for op, text, says in (("load", head + textwrap.dedent(LOAD).replace("part: 1\n", "part: 1\n    target_pid: 2\n"), "loads[] 항목에서는 target_pid 를 쓰지 않는다 — 대상 파트는 part 에"),
                           ("boundary", head + textwrap.dedent(SPC).replace("part: 1\n", "part: 1\n    target_pids: [2]\n"), "boundaries[] 항목에서는 target_pids 를 쓰지 않는다 — 대상 파트는 part 에"),
                           ("rbe", head + textwrap.dedent(RBE).replace("constraints:", "rbe:").replace("part: 1\n", "part: 1\n    target_pid: 2\n"), "rbe[] 항목에서는 target_pid 를 쓰지 않는다 — 대상 파트는 part 에"),
                           ("contact", head + textwrap.dedent(CONT).replace("slave: 1\n", "slave: 1\n    target_pid: 2\n"), "contacts[] 항목에서는 target_pid 를 쓰지 않는다 — 두 쪽 파트는"),
                           ("matdb", head + textwrap.dedent(GLASS) + "    target_pid: 2\n", "materials[] 항목에서는 target_pid 를 쓰지 않는다 — 대상 파트는 맨 위의"),
                           ("matswap", head + "swaps:\n  - bundle: b.k\n    target_pids: [1]\n", "swaps[] 항목에서는 target_pids 를 쓰지 않는다 — 대상 파트는 pid · pids 에"),
                           ("restack", head + "target_pid: 1\n" + textwrap.dedent(uses()["restack"]) + "    target_pid: 2\n", "layers[] 항목에서는 target_pid 를 쓰지 않는다 — 대상 파트는 맨 위의"),
                           ("merge", head + "direction: z\nmethod: vrh\nmerge:\n  - target_pids: [1, 2]\n    name: H\n", "대상 파트는 merge[] 항목의 pids 에"),
                           ("tetremesh", head + "backend: localimprove\nquality:\n  target_pid: 1\n", "quality 아래에서는 target_pid 를 쓰지 않는다"),
                           ("battery", "output: o\ngeometry:\n  target_pid: 1\n", "geometry 아래에서는 target_pid 를 쓰지 않는다 — 파트를 고르지 않는 명령이다")):
        r = bx.run(op, text, THREE, f)
        if r.rc != 1 or r.files or says not in r.text:
            bad.append((op, r.rc, sorted(r.files), r.text[-400:]))
    check("★하위 목록 항목에 적어도 같다 — 그 목록과 제 칸 이름", not bad, bad[:3])
    plain = bx.run("load", head + textwrap.dedent(LOAD), THREE, f)
    r = bx.run("load", head + textwrap.dedent(LOAD).replace("part: 1\n", "part: 1\n    pid: 2\n"), THREE, f)
    check("part 를 받는 항목의 pid 는 모르는 키 경고 그대로다 — rc 0 · 산출은 pid 없는 것과 같다",
          plain.rc == 0 and plain.files and r.rc == 0 and r.files == plain.files and "모르는 키 pid" in r.text, (plain.rc, r.rc, r.text[-300:]))


def part_n(bx):
    print("[N 명령 인자의 파트 번호 — 값 전체가 정수여야 한다(예전엔 못 읽는 칸을 버리고 모든 파트 · 앞머리 수만)]")
    def argv(args):
        d = tempfile.mkdtemp(dir=bx.top)
        for nm, tx in (("m.k", THREE), ("b.k", side_files()["b.k"]), ("c.yaml", "bent: %s\nflat: %s\noutput: o.k\n" % (bent, flat)),
                       ("t.yaml", "bent: %s\nflat: %s\noutput: o.k\ntarget_pids: [1]\n" % (bent, flat))):
            open(os.path.join(d, nm), "w", encoding="utf-8").write(tx)
        p = subprocess.run([bx.b] + args, cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
        return Out(p.returncode, p.stdout + p.stderr, {n: DATE.sub(b"D", open(os.path.join(d, n), "rb").read()) for n in os.listdir(d) if n.startswith("o")})
    bent, flat = (os.path.join(EX, "teardrop", "teardrop_%s.k" % x) for x in ("bent", "flat"))
    good = argv(["map", "--target-pids", "1", bent, flat, "o.k"])
    same = [argv(["map"] + a) for a in (["--target-pid", "1", bent, flat, "o.k"], [bent, flat, "o.k", "--target-pids", " 1 "], ["--target-pids", "1,", bent, flat, "o.k"], ["--target-pids", "1", "c.yaml"])]
    check("map — 있는 번호 꼴 다섯(빈칸 · 끝 쉼표 · 설정 파일과 함께)은 그대로 돈다", good.rc == 0 and good.files and all(r.rc == 0 and r.files == good.files for r in same), [(r.rc, r.text[-200:]) for r in same if r.rc])
    bad = []
    for v in ("x", "1,x", "1-3", "1.5", "1x", "", ",", "all", "99999999999"):
        for a in (["--target-pids", v, bent, flat, "o.k"], ["--target-pid", v, "c.yaml"]):
            r = argv(["map"] + a)
            if r.rc != 1 or r.files or "--target-pids" not in r.text or "Unhandled" in r.text:
                bad.append((a[:2], r.rc, sorted(r.files), r.text[-300:]))
    for a in ([bent, flat, "o.k", "--target-pids"], ["--target-pids=1", bent, flat, "o.k"], [bent, flat, "o.k", "--target-pid=1"]):
        r = argv(["map"] + a)
        if r.rc != 1 or r.files or "한 칸 띄어" not in r.text:
            bad.append((a[-1], r.rc, sorted(r.files), r.text[-300:]))
    check("★map --target-pid(s) — 수가 아닌 값 · 빈 값 · 값 없음 · `=` 꼴은 rc 1 · 산출 없음", not bad, (len(bad), bad[:3]))
    r = argv(["map", "t.yaml"])
    check("★map 설정 파일의 target_pids — rc 1 · 산출 없음 · 명령 인자를 알려 준다", r.rc == 1 and not r.files and "명령 인자 --target-pids" in r.text, (r.rc, sorted(r.files), r.text[-300:]))
    bad = []
    for args, key in ((["extract-surface", "m.k", "o.k", "--pid", "%s", "--output-pid", "500", "--thickness", "0.1"], "--pid"), (["extract-surface", "m.k", "o.k", "--pid", "1", "--output-pid", "%s", "--thickness", "0.1"], "--output-pid"),
                      (["matswap", "m.k", "b.k", "%s", "o.k"], "target_pid")):
        ok = argv([x.replace("%s", "500" if key == "--output-pid" else "2") for x in args])
        for v in ("x", "1x", "1.5", "1-3", ""):
            r = argv([x.replace("%s", v) for x in args])
            if ok.rc != 0 or not ok.files or r.rc != 1 or r.files or "%s 를 수로 읽지 못했다" % key not in r.text:
                bad.append((args[0], key, v, ok.rc, r.rc, sorted(r.files), r.text[-300:]))
    check("★extract-surface --pid · --output-pid · matswap 의 파트 인자 — 값 전체가 정수가 아니면 rc 1 · 산출 없음", not bad, (len(bad), bad[:3]))


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    bx = Box(os.path.abspath(sys.argv[1]))
    try:
        for f in (part_a, part_b, part_c, part_d, part_e, part_f, part_g, part_h, part_i, part_j, part_k, part_l, part_m, part_n):
            f(bx)
    finally:
        shutil.rmtree(bx.top, ignore_errors=True)
    print("\n%d FAIL" % len(FAILS) if FAILS else "\nALL PASS")
    for f in FAILS:
        print("  - " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
