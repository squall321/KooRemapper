#!/usr/bin/env python3
# 덱에 적는 실수 칸이 작은 값을 0(기본값)으로 만들거나 큰 값으로 칸을 넘기지 않는지 — 카드를 매뉴얼의 칸으로 다시 읽어 재는 회귀 시험
"""**실수 칸의 표기** (2026-12-23 · 새 눈 검토 A1 · A5 · A6 · A7 · A9 · A12 · A14 · A15 와 쓸기).

왜 이 시험이 있나.

  카드를 `%10.4f` 같은 고정 소수로 쓰면 작은 값이 0.0000 이 된다. LS-DYNA 는 카드의 0 을 「기본값」 으로 읽어, 압력 4.8e-5 를 달라는 `load` 가
  압력 1.0 이 되고 수렴 허용값 1e-7 을 달라는 `implicit` 이 느슨한 기본값이 됐다. 큰 값은 칸을 넘겨 옆 칸을 밀었다(kg-m-s 덱의 `merge` E 2.1e11).
  경고는 없고 종료 코드는 0 이었다. `ale` 의 pfac 는 PFAC 가 아니라 DAMP 칸에 들어갔고, `relax mode: implicit` 의 *CONTROL_IMPLICIT_SOLUTION 은
  9 칸으로 써 10 칸으로 읽으면 어긋났다.

무엇을 보나.
  A. 어려운 값(작은 값 · 큰 값) — 산출의 카드를 매뉴얼의 칸 차례(10 칸 · LONG 20 칸)로 잘라 읽으면 준 값이다. 칸을 넘지 않는다.
  B. 평범한 값 — 산출의 줄이 예전 서식의 글자 그대로다(바이트 불변이 규격).
  C. 사용자가 준 0 은 0 그대로다.
  10 칸에 다 안 들어가는 값(0.000123456)은 칸 안의 가장 정밀한 글자라 상대 1e-4 로 견준다.

기대값은 시험이 손으로 셈한다(넓이 150 × 70 · 섞음 뒤 E = 두 재료의 같은 E …). 제품의 함수를 부르지 않는다.

usage: test_real_field_format.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
FAILS, N, TMP = [], [0], [None, None]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-112s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:600]))


def i10(*v):
    return "".join("%10s" % x for x in v)


def run(op, yaml, files, keep=()):
    """op 을 새 폴더에서 돌리고 (rc, 말, {파일: 글})"""
    d = tempfile.mkdtemp(dir=TMP[1])
    for n, t in files.items():
        with open(os.path.join(d, n), "w", encoding="utf-8", newline="\n") as f:
            f.write(t)
    with open(os.path.join(d, "c.yaml"), "w", encoding="utf-8") as f:
        f.write(yaml)
    args = [TMP[0]] + (op if isinstance(op, list) else [op, "c.yaml"])
    p = subprocess.run(args, cwd=d, capture_output=True, text=True, errors="replace", timeout=900)
    out = {n: open(os.path.join(d, n), encoding="utf-8", errors="replace").read() for n in os.listdir(d) if n not in files and n != "c.yaml"}
    shutil.rmtree(d, ignore_errors=True)
    return p.returncode, p.stdout + p.stderr, out


def cards(text, kw, nth=0):
    """nth 째 그 키워드의 데이터 줄들(제목 줄은 _TITLE 이면 하나 버린다)"""
    out, on = [], False
    for ln in text.splitlines():
        if ln.startswith("*"):
            on = ln.split()[0].upper() == kw
            if on:
                out.append([])
            continue
        if on and not ln.startswith("$"):
            out[-1].append(ln)
    if nth >= len(out):
        return []
    return out[nth][1:] if kw.endswith("_TITLE") else out[nth]


def cells(line, w=10):
    """고정폭 줄을 칸으로 — 칸마다 앞뒤 빈칸을 뗀 글"""
    return [line[k:k + w].strip() for k in range(0, len(line), w)]


def num(line, i, w=10):
    c = cells(line, w)
    if i >= len(c) or c[i] == "":
        return 0.0
    try:
        return float(c[i])
    except ValueError:
        return "읽을 수 없는 칸 「%s」" % c[i]


def same(got, want, tol):
    if not isinstance(got, float):
        return False
    return got == want if want == 0 else abs(got - want) <= tol * abs(want)


def expect(name, text, kw, card, want, tol=1e-6, w=10, nth=0):
    """want = {칸(0 부터): 값} — 카드 줄을 칸으로 잘라 읽어 견준다. 줄의 길이도 카드 하나(80 · LONG 160)를 넘지 않는다"""
    rows = cards(text or "", kw, nth)
    if card >= len(rows):
        return check(name, False, "%s 의 카드 %d 가 없다" % (kw, card))
    ln = rows[card]
    bad = {i: (num(ln, i, w), v) for i, v in want.items() if not same(num(ln, i, w), v, tol)}
    check(name, not bad and len(ln) <= 8 * w, "%s 카드 %d 「%s」 — 칸: (읽은 값, 바라는 값) %s" % (kw, card, ln, bad))


def has(name, text, line):
    check(name, line in (text or "").splitlines(), "없는 줄 「%s」" % line)


# ── 덱 ────────────────────────────────────────────────────────
def deck(nx, ny, nz, h, pids, mats, extra="", head="*KEYWORD"):
    """직육면체 격자 — 층(z)마다 pids 의 파트. mats = {pid: (rho, E, nu)}"""
    nid = lambda i, j, k: 1 + i + (nx + 1) * (j + (ny + 1) * k)
    o = [head, "*NODE"]
    for k in range(nz + 1):
        for j in range(ny + 1):
            for i in range(nx + 1):
                o.append("%8d%16s%16s%16s" % (nid(i, j, k), repr(round(float(i * h[0]), 9)), repr(round(float(j * h[1]), 9)), repr(round(float(k * h[2]), 9))))
    o.append("*ELEMENT_SOLID")
    e = 0
    for k in range(nz):
        for j in range(ny):
            for i in range(nx):
                e += 1
                o.append("%8d%8d" % (e, pids[k]) + "".join("%8d" % n for n in (
                    nid(i, j, k), nid(i + 1, j, k), nid(i + 1, j + 1, k), nid(i, j + 1, k),
                    nid(i, j, k + 1), nid(i + 1, j, k + 1), nid(i + 1, j + 1, k + 1), nid(i, j + 1, k + 1))))
    for p in sorted(set(pids)):
        o += ["*PART", "part %d" % p, i10(p, p, p), "*SECTION_SOLID", i10(p, 1), "*MAT_ELASTIC", i10(p, *mats[p])]
    return "\n".join(o) + "\n" + extra + "*END\n"


STEEL = ("7.85e-9", "2.1e5", "0.3")
TERM = "*CONTROL_TERMINATION\n     0.001\n"
PLATE = deck(2, 2, 1, (75, 35, 8), [1], {1: STEEL})                    # 윗면 150 x 70 = 10500 mm2
TWO = deck(2, 2, 2, (1, 1, 1), [1, 2], {1: STEEL, 2: STEEL}, TERM)
HEAD = "model: m.k\noutput: o.k\n"


def longdeck(t):
    """표준 덱을 LONG=Y 로 — 데이터 줄의 모든 칸을 20 으로"""
    o, kw = [], ""
    for ln in t.splitlines():
        if ln.startswith("*"):
            kw = ln.split()[0]
            o.append("*KEYWORD LONG=Y" if kw == "*KEYWORD" else ln)
        elif ln.startswith("$") or ln.startswith("part "):
            o.append(ln)
        elif kw == "*NODE":
            o.append("%20s" % ln[:8].strip() + "".join("%20s" % ln[8 + 16 * k:24 + 16 * k].strip() for k in range(3)))
        else:
            w = 8 if kw == "*ELEMENT_SOLID" else 10
            o.append("".join("%20s" % c for c in cells(ln, w)))
    return "\n".join(o) + "\n"


# ── 갈래 ──────────────────────────────────────────────────────
def t_load():
    print("== load — *LOAD_SEGMENT_SET 의 SF(셋째 칸 · 0 은 기본값 1.0)")
    Y = HEAD + "loads:\n  - part: 1\n    mode: %s\n    value: %s\n    direction: [0, 0, 1]\n"
    A = "base_model: m.k\noutput: o\noperations:\n  - type: load\n    loads:\n      - part: 1\n        mode: %s\n        value: %s\n        direction: [0, 0, 1]\n"
    AREA = 150.0 * 70.0
    for mode, value, want, why in (
            ("force", "0.5", 0.5 / AREA, "총 힘 0.5 N — 예전 0.0000 → 압력 1.0"), ("force", "10", 10 / AREA, "총 힘 10 N — 예전 0.0010 = 10.5 N"),
            ("force", "100", 100 / AREA, "총 힘 100 N — 예전 0.0095 = 99.75 N"), ("pressure", "4.9e-5", 4.9e-5, "압력 4.9e-5 — 예전 0.0000"),
            ("pressure", "123456.789", 123456.789, "압력 123456.789 — 예전 열한 자라 AT 칸을 밀었다"), ("pressure", "-4.9e-5", -4.9e-5, "당기는 압력 -4.9e-5"),
            ("normal_pressure", "4.9e-5", 4.9e-5, "normal_pressure 4.9e-5"), ("pressure", "0", 0.0, "사용자가 준 0 은 0")):
        rc, log, out = run("load", Y % (mode, value), {"m.k": PLATE})
        expect("load %s %s — %s" % (mode, value, why), out.get("o.k") if rc == 0 else None, "*LOAD_SEGMENT_SET", 0, {2: want, 3: 0.0}, 1e-4)
    rc, log, out = run("assemble", A % ("force", "0.5"), {"m.k": PLATE})
    expect("assemble 의 load force 0.5", out.get("o.k") if rc == 0 else None, "*LOAD_SEGMENT_SET", 0, {2: 0.5 / AREA, 3: 0.0}, 1e-4)
    rc, log, out = run("load", Y % ("force", "0.5"), {"m.k": longdeck(PLATE)})
    expect("LONG=Y 덱의 load force 0.5", out.get("o.k") if rc == 0 else None, "*LOAD_SEGMENT_SET", 0, {2: 0.5 / AREA, 3: 0.0}, 1e-4, w=20)
    for mode, value, sf in (("pressure", "1.0", "    1.0000"), ("pressure", "10", "   10.0000"), ("force", "1050", "    0.1000"),
                            ("force", "3333.3333", "    0.3175"), ("pressure", "0.1", "    0.1000")):
        rc, log, out = run("load", Y % (mode, value), {"m.k": PLATE})
        rows = cards(out.get("o.k", ""), "*LOAD_SEGMENT_SET")
        check("평범한 값 load %s %s — 예전 글자 「%s」 그대로" % (mode, value, sf), bool(rows) and rows[0][20:] == sf + "       0.0", rows)


def t_implicit():
    print("== implicit — DT0 · DCTOL · ECTOL · STABILIZATION SCALE · ENDTIM")
    go = lambda y: (lambda r: r[2].get("o.k") if r[0] == 0 else None)(run("implicit", HEAD + "mode: static\n" + y, {"m.k": TWO}))
    G, SOL = "*CONTROL_IMPLICIT_GENERAL", "*CONTROL_IMPLICIT_SOLUTION"
    expect("implicit level 2 · endtime 0.0002 — DT0 4e-7(예전 0.000000 = 솔버가 고른다)", go("level: 2\nendtime: 0.0002\n"), G, 0, {0: 1, 1: 4e-7, 2: 2, 4: 2})
    expect("implicit level 5 · endtime 0.001 — DT0 2e-7", go("level: 5\nendtime: 0.001\n"), G, 0, {0: 1, 1: 2e-7})
    expect("implicit dt0 1e-7(준 값)", go("level: 2\nendtime: 0.001\ndt0: 1.0e-7\n"), G, 0, {1: 1e-7})
    expect("implicit dt0 12345.6789 — 예전 열두 자", go("level: 2\nendtime: 1000000\ndt0: 12345.6789\n"), G, 0, {1: 12345.6789, 2: 2})
    t = go("level: 5\nendtime: 1.0\ndctol: 1.0e-7\nectol: 2.5e-7\nstab: true\nstab_scale: 1.0e-7\n")
    expect("implicit dctol 1e-7 · ectol 2.5e-7(예전 0.000000 = 기본 0.001 · 0.01)", t, SOL, 0, {0: -2, 1: 25, 2: 30, 3: 1e-7, 4: 2.5e-7, 5: 1e10, 6: 0.99, 7: 1e-10})
    expect("implicit stab_scale 1e-7", t, "*CONTROL_IMPLICIT_STABILIZATION", 0, {0: 1, 1: 1e-7, 2: 0, 3: 1e28})
    expect("implicit endtime 1.23457e-05 — ENDTIM(예전 앞 글자가 잘려 .23457e-05)", go("level: 1\nendtime: 1.23457e-05\n"), "*CONTROL_TERMINATION", 0, {0: 1.23457e-5}, 1e-4)
    t = go("level: 2\nendtime: 1.0\n")
    has("평범한 값 implicit level 2 — DT0 줄이 예전 글자 그대로", t, "         1  0.002000         2         1         2         0         0         0")
    has("평범한 값 implicit level 2 — SOLUTION 줄이 예전 글자 그대로", t, "        12        11        15  0.001000  0.010000 1.000E+10  0.900000 1.000E-10")
    has("평범한 값 implicit endtime 1.0 — ENDTIM 이 예전 글자 그대로", t, "         1")
    t = go("level: 5\nendtime: 1.0\ndt0: 0.25\nstab: true\nstab_scale: 0.5\n")
    has("평범한 값 implicit dt0 0.25(준 값) — 예전 글자 그대로", t, "         1  0.250000         2         1         2         0         0         0")
    has("평범한 값 implicit stab_scale 0.5 — 예전 글자 그대로", t, "         1  0.500000       0.0 1.000E+28")
    has("셈한 DT0 0.7777 / 500 = 0.0015554 — 상대 1e-3 안이라 예전 글자 그대로", go("level: 2\nendtime: 0.7777\n"),
        "         1  0.001555         2         1         2         0         0         0")
    has("셈한 DT0 0.001 / 500 = 2e-6 — 예전 글자 그대로", go("level: 2\nendtime: 0.001\n"),
        "         1  0.000002         2         1         2         0         0         0")


def t_relax():
    print("== relax — 이완 카드의 실수 칸 · implicit 의 카드 칸(A9 · A12)")
    go = lambda y, m=TWO: (lambda r: r[2].get("o.k") if r[0] == 0 else None)(run("relax", HEAD + y, {"m.k": m}))
    DR, SOL = "*CONTROL_DYNAMIC_RELAXATION", "*CONTROL_IMPLICIT_SOLUTION"
    t = go("mode: explicit\nlevel: 2\ndrtol: 1.0e-7\nedttl: 2.0e-7\ndrterm: 1.23456e-05\ndrfctr: 0.99999975\ntssfdr: 3.0e-7\n")
    expect("relax drtol 1e-7 · edttl 2e-7 · drterm 1.23456e-05 · drfctr 0.99999975 · tssfdr 3e-7(예전 0 = 기본값 · 1.000000)", t, DR, 0,
           {0: 250, 1: 1e-7, 2: 0.99999975, 3: 1.23456e-5, 4: 3e-7, 5: 0, 6: 2e-7, 7: 1}, 1e-4)
    WANT = {0: 12, 1: 11, 2: 15, 3: 1e-3, 4: 1e-2, 5: 1e10, 6: 0.9, 7: 0.0}
    t = go("mode: implicit\nlevel: 3\n")
    expect("relax mode: implicit — *CONTROL_IMPLICIT_SOLUTION 이 10 칸 여덟(예전 9 칸이라 DCTOL 0 · ECTOL 0.01 0. · …)", t, SOL, 0, WANT, 1e-12)
    expect("relax mode: implicit — *CONTROL_IMPLICIT_GENERAL 의 칸", t, "*CONTROL_IMPLICIT_GENERAL", 0, {0: 0, 1: 1, 2: 2, 3: 1, 4: 2, 5: 0, 6: 0, 7: 0}, 1e-12)
    expect("relax — *DATABASE_BINARY_D3DRLF 의 칸", t, "*DATABASE_BINARY_D3DRLF", 0, {0: 1e-3, 1: 0}, 1e-12)
    expect("relax mode: implicit · LONG=Y 덱 — SOLUTION 이 20 칸 여덟", go("mode: implicit\nlevel: 3\n", longdeck(TWO)), SOL, 0, WANT, 1e-12, w=20)
    head = [l for l in (t or "").splitlines() if l.startswith("$") and "nsolvr" in l.lower()]
    check("relax mode: implicit — SOLUTION 의 머리글도 10 칸으로 값 위에 선다", head and [c.strip(" $#").lower() for c in cells(head[0])]
          == ["nsolvr", "ilimit", "maxref", "dctol", "ectol", "rctol", "lstol", "abstol"], head)
    y = "parts:\n  - pid: 1\n    eps_x: -0.01\n    eps_y: 0.0\n    eps_z: 0.0\nmaterial:\n  E: 210000.0\n  nu: 0.3\nrelax:\n  level: 3\n  mode: implicit\n"
    rc, log, out = run(["squeeze", "m.k", "c.yaml", "o"], y, {"m.k": TWO})
    expect("squeeze 의 relax mode: implicit — SOLUTION 이 10 칸 여덟", out.get("o.k") if rc == 0 else None, SOL, 0, WANT, 1e-12)
    for lv, ln in ((2, "       250  0.001000  0.995000         0  0.900000         0  0.040000         1"),
                   (5, "        25  0.000010  0.999000         0  0.500000         1  0.001000         1")):
        has("평범한 값 relax level %d — 이완 카드가 예전 글자 그대로" % lv, go("mode: explicit\nlevel: %d\n" % lv), ln)
    has("평범한 값 relax — 이완 카드의 머리글도 예전 글자 그대로(바이트 불변)", go("mode: explicit\nlevel: 2\n"),
        "$#  nrcyck    drtol   drfctr   drterm   tssfdr   irelal    edttl    idrflg")
    has("평범한 값 relax drterm 0.05 — 예전 글자 그대로", go("mode: explicit\nlevel: 2\ndrterm: 0.05\n"),
        "       250  0.001000  0.995000      0.05  0.900000         0  0.040000         1")


def t_controls():
    print("== modal · stabilize · optimize — 제어 카드의 실수 칸")
    go = lambda op, y, m=TWO: (lambda r: r[2].get("o.k") if r[0] == 0 else None)(run(op, HEAD + y, {"m.k": m}))
    EIG = "*CONTROL_IMPLICIT_EIGENVALUE"
    t = go("modal", "nmode: 5\nfmin: 0.00001\nfmax: 123456\ncenter: 2.0e-5\n")
    expect("modal fmin 1e-5 · fmax 123456 Hz · center 2e-5(예전 0.0000 · 열한 자)", t, EIG, 0, {0: 5, 1: 2e-5, 2: 1, 3: 1e-5, 4: 1, 5: 123456, 6: 2, 7: 0})
    has("평범한 값 modal — 예전 글자 그대로", go("modal", "nmode: 5\nfmin: 10\nfmax: 2000\n"),
        "         5    0.0000         1   10.0000         1 2000.0000         2  0.000000")
    Y = "stabilize: explicit\nlevel: 0\nqh: 1.0e-5\nxpene: 123456.75\ntssfac: 1.0e-7\nbulk_q1: 123456.75\nbulk_q2: 2.0e-5\n"
    C5 = "*CONTROL_CONTACT\n" + i10("0.1", 0, 1, 1) + "\n" + i10(0, 0, 0, 0, "4.0") + "\n*CONTROL_TIMESTEP\n" + i10("0.0", "0.9", 0, "0.0", "0.0") + \
         "\n*CONTROL_HOURGLASS\n" + i10(1, "0.1") + "\n*CONTROL_BULK_VISCOSITY\n" + i10("1.5", "0.06") + "\n"
    for what, m in (("끼운", TWO), ("고친", TWO.replace("*END\n", C5 + "*END\n"))):
        t = go("stabilize", Y, m)
        expect("stabilize qh 1e-5 — %s 카드(예전 0.0000)" % what, t, "*CONTROL_HOURGLASS", 0, {1: 1e-5})
        expect("stabilize tssfac 1e-7 — %s 카드" % what, t, "*CONTROL_TIMESTEP", 0, {0: 0, 1: 1e-7, 2: 0})
        expect("stabilize xpene 123456.75 — %s 카드(예전 앞 글자가 잘렸다)" % what, t, "*CONTROL_CONTACT", 1, {4: 123456.75})
        expect("stabilize bulk_q1 123456.75 · bulk_q2 2e-5 — %s 카드" % what, t, "*CONTROL_BULK_VISCOSITY", 0, {0: 123456.75, 1: 2e-5})
    t = go("stabilize", "stabilize: explicit\nlevel: 0\nqh: 0.05\ntssfac: 0.5\nbulk_q1: 2.0\nbulk_q2: 0.1\n")
    for ln in ("         1    0.0500", "       0.0  0.500000         0       0.0       0.0         0         0         0", "    2.0000    0.1000"):
        has("평범한 값 stabilize — 예전 글자 「%s」 그대로" % ln.strip(), t, ln)
    t = go("stabilize", "stabilize: explicit\nlevel: 0\nqh: 0.05\nxpene: 5.0\ntssfac: 0.5\nbulk_q1: 2.0\nbulk_q2: 0.1\n", TWO.replace("*END\n", C5 + "*END\n"))
    for ln in ("         1    0.0500", "       0.0  0.500000         0       0.0       0.0", "         0         0         0         0    5.0000", "    2.0000    0.1000"):
        has("평범한 값 stabilize 고친 카드 — 예전 글자 「%s」 그대로" % ln.strip(), t, ln)
    has("평범한 값 stabilize 끼운 *CONTROL_CONTACT 카드 2 — XPENE 5 가 예전 글자 그대로", "\n".join(l[40:50] for l in cards(go("stabilize", "stabilize: explicit\nlevel: 0\nxpene: 5.0\n") or "", "*CONTROL_CONTACT")), "    5.0000")
    SHELL = re.sub(r"\*END\n$", "*PART\nshell\n" + i10(9, 9, 1) + "\n*SECTION_SHELL\n" + i10(9, 2) + "\n" + i10(*["0.1"] * 4)
                   + "\n*ELEMENT_SHELL\n" + "".join("%8d" % v for v in (900, 9, 1, 2, 5, 4)) + "\n*END\n", TWO)
    for what, m in (("끼운", SHELL), ("고친", SHELL.replace("*END\n", "*CONTROL_SHELL\n" + i10("20.0", 0, -1) + "\n*END\n"))):
        expect("stabilize wrpang 1e-5 — %s 카드(예전 0.0000)" % what, go("stabilize", "stabilize: explicit\nlevel: 0\nwrpang: 1.0e-5\n", m), "*CONTROL_SHELL", 0, {0: 1e-5})
        r = cards(go("stabilize", "stabilize: explicit\nlevel: 0\nwrpang: 10.0\n", m) or "", "*CONTROL_SHELL")
        check("평범한 값 stabilize wrpang 10 — %s 카드가 예전 글자 그대로" % what, bool(r) and r[0][:10] == "   10.0000", r)
    for what, m in (("끼운", TWO), ("고친", TWO.replace("*END\n", C5 + "*END\n"))):
        expect("optimize tssfac 1.5e-7 — %s 카드(예전 0.000000)" % what, go("optimize", "optimize: rubber\npids: [1]\ntssfac: 1.5e-7\n", m), "*CONTROL_TIMESTEP", 0, {0: 0, 1: 1.5e-7, 2: 0})
    has("평범한 값 optimize tssfac 0.6 — 예전 글자 그대로", go("optimize", "optimize: rubber\npids: [1]\ntssfac: 0.6\n"),
        "       0.0  0.600000         0       0.0       0.0         0         0         0")


def t_merge():
    print("== merge — 새 *MAT_ELASTIC 의 E · PR(단위계마다)")
    SOLO = "model: m.k\noutput: o.k\ndirection: z\npid_refs: warn\nmerge:\n  - pids: [1, 2]\n    name: G\n"
    ASM = "base_model: m.k\noutput: o\noperations:\n  - type: merge\n    target_pids: [1, 2]\n    direction: z\n    pid_refs: warn\n    name: G\n"
    for name, (r, e, nu) in (("kg-m-s 강철 2.1e11(예전 열네 자)", ("7850.0", "2.1e11", "0.3")), ("GPa 폼 0.02(예전 0.0)", ("1.0e-10", "0.02", "0.3")),
                             ("GPa 플라스틱 2.35(예전 2.4 · 2 %)", ("1.2e-6", "2.35", "0.3")), ("아주 작은 PR 0.00002", ("7.85e-9", "2.1e5", "0.00002"))):
        m = deck(2, 2, 2, (1, 1, 1), [1, 2], {1: (r, e, nu), 2: (r, e, nu)})
        for how, op, y in (("단독", "merge", SOLO), ("assemble", "assemble", ASM)):
            rc, log, out = run(op, y, {"m.k": m})
            expect("merge %s — %s" % (how, name), out.get("o.k") if rc == 0 else None, "*MAT_ELASTIC_TITLE", 0,
                   {1: float(r), 2: float(e), 3: float(nu)}, 1e-3)
    MIX = deck(2, 2, 2, (1, 1, 1), [1, 2], {1: STEEL, 2: ("2.7e-9", "7.03e4", "0.3333")})
    for how, op, y in (("단독", "merge", SOLO), ("assemble", "assemble", ASM)):
        rc, log, out = run(op, y, {"m.k": MIX})
        rows = cards(out.get("o.k", ""), "*MAT_ELASTIC_TITLE")
        check("셈한 값 merge %s — 강철과 알루미늄을 섞은 E · PR 이 예전 글자 그대로" % how, bool(rows) and rows[0][20:40] == "  122743.6    0.3166", rows)
        rc, log, out = run(op, y, {"m.k": TWO})
        rows = cards(out.get("o.k", ""), "*MAT_ELASTIC_TITLE")
        check("평범한 값 merge %s — t-mm-s 강철은 예전 글자 그대로" % how, bool(rows) and rows[0][10:] == " 7.850E-09  210000.0    0.3000       0.0       0.0       0.0", rows)


def t_ale():
    print("== ale — *CONSTRAINED_LAGRANGE_IN_SOLID 의 칸(A6) · *INITIAL_DETONATION(A14)")
    Y = HEAD + "ale_parts:\n  - pid: 2\n    material: tnt\ndetonation:\n  pid: 2\n  x: %s\n  y: 0.5\n  z: 1.5\n  lt: %s\nfsi_pids: [1]\n"
    go = lambda y: (lambda r: r[2].get("o.k") if r[0] == 0 else None)(run("ale", y, {"m.k": TWO}))
    CLIS = "*CONSTRAINED_LAGRANGE_IN_SOLID"
    # 카드 2 는 START END PFAC FRIC FRCMIN NORM NORMTYP DAMP(Vol_I) — 예전엔 pfac 가 여덟째 DAMP 에 들어갔다
    for what, extra, pf in (("준 0.5", "pfac: 0.5\n", 0.5), ("준 1e-7", "pfac: 1.0e-7\n", 1e-7), ("안 준 기본 0.1", "", 0.1)):
        t = go(Y % ("0.5", "0.0") + extra)
        expect("ale pfac %s — 카드 2 의 셋째 칸(PFAC) · DAMP 는 0" % what, t, CLIS, 1, {0: 0, 1: 0, 2: pf, 3: 0, 4: 0, 5: 0, 6: 0, 7: 0})
    t = go(Y % ("0.5", "0.0") + "ctype: 4\ndirec: 2\nnquad: 3\n")
    expect("ale 카드 1 — LSTRSID ALESID LSTRSTYP ALESTYP NQUAD CTYPE DIREC MCOUP", t, CLIS, 0, {0: 1, 1: 2, 2: 1, 3: 1, 4: 3, 5: 4, 6: 2, 7: 0})
    expect("ale 카드 3 — K HMIN HMAX ILEAK PLEAK LCIDPOR NVENT IBLOCK 이 모두 기본값", t, CLIS, 2, {i: 0 for i in range(8)})
    NAMES = [["lstrsid", "alesid", "lstrstyp", "alestyp", "nquad", "ctype", "direc", "mcoup"], ["start", "end", "pfac", "fric", "frcmin", "norm", "normtyp", "damp"],
             ["k", "hmin", "hmax", "ileak", "pleak", "lcidpor", "nvent", "iblock"]]
    L = (t or "").splitlines()
    k = L.index(CLIS) if CLIS in L else 0
    check("ale 머리글 셋이 매뉴얼 이름으로 값 위에 선다", [[c.strip(" $#").lower() for c in cells(h)] for h in L[k + 1:k + 6:2]] == NAMES, L[k:k + 7])
    t = go(Y % ("123456.75", "2.0e-5"))
    expect("ale 점화 x 123456.75 · lt 2e-5(예전 칸 밀림 · 0.0000)", t, "*INITIAL_DETONATION", 0, {0: 2, 1: 123456.75, 2: 0.5, 3: 1.5, 4: 2e-5})
    t = go(Y.replace("y: 0.5", "y: 123456.75").replace("z: 1.5", "z: 2.0e-5") % ("0.5", "0.0"))
    expect("ale 점화 y 123456.75 · z 2e-5", t, "*INITIAL_DETONATION", 0, {0: 2, 1: 0.5, 2: 123456.75, 3: 2e-5, 4: 0})
    has("ale pfac 0.1 — 글자는 예전 「0.100000」 그대로이고 칸만 옮겼다", t, "       0.0       0.0  0.100000       0.0       0.0         0         0       0.0")
    has("평범한 값 ale 점화 — 예전 글자 그대로", go(Y % ("0.5", "0.001")), "         2    0.5000    0.5000    1.5000    0.0010")


def t_disconnect():
    print("== disconnect mefem — *CONSTRAINED_TIED_NODES_FAILURE 의 EPPF(A15)")
    Y = "base_model: m.k\noutput: o\noperations:\n  - type: disconnect\n    mode: mefem\n    failure_strain: %s\n"
    KW = "*CONSTRAINED_TIED_NODES_FAILURE"
    for v in ("0.0004", "0.0126"):
        rc, log, out = run("assemble", Y % v, {"m.k": TWO})
        expect("disconnect mefem failure_strain %s — EPPF" % v, out.get("o.k") if rc == 0 else None, KW, 0, {1: float(v), 2: 1})
    rc, log, out = run("assemble", Y % "0.3", {"m.k": TWO})
    rows = cards(out.get("o.k", ""), KW)
    check("평범한 값 disconnect failure_strain 0.3 — 예전 글자 그대로", bool(rows) and rows[0][10:] == "     0.300         1", rows)


def t_restack():
    print("== restack — 셸 두께 · 두께 어긋남의 *INITIAL_STRAIN_SOLID")
    MAT = "        material_card: |\n          *MAT_ELASTIC\n              MID001  7.85e-09  2.10e+05      0.30\n"
    Y = "base_model: m.k\noutput: o\noperations:\n  - type: restack\n    target_pid: 1\n    direction: z\n    element_type: %s\n    layers:\n%s"
    for t0, w0 in (("0.000123456", 0.000123456), ("1.0e-7", 1e-7)):
        rc, log, out = run("assemble", Y % ("shell", "      - thickness: %s\n" % t0 + MAT), {"m.k": PLATE})
        expect("restack 셸 층 두께 %s — *SECTION_SHELL 카드 2(예전 소수 여섯 자리)" % t0, out.get("o.k") if rc == 0 else None, "*SECTION_SHELL", 1, {i: w0 for i in range(4)}, 1e-4)
    rc, log, out = run("assemble", Y % ("shell", "      - thickness: 0.1\n" + MAT), {"m.k": PLATE})
    has("평범한 값 restack 셸 두께 0.1 — 예전 글자 그대로", out.get("o.k"), "  0.100000  0.100000  0.100000  0.100000       0.0")
    # 두께 8 을 8.016 으로 — 변형률 8/8.016 - 1 = -0.00199601(열한 자)
    rc, log, out = run("assemble", Y % ("solid", "      - thickness: 8.016\n" + MAT), {"m.k": PLATE})
    expect("restack 두께 8 → 8.016 — EPSZZ -0.00199601(예전 열한 자라 끝 글자가 EPSXY 칸으로)", out.get("o.k") if rc == 0 else None, "*INITIAL_STRAIN_SOLID", 1,
           {0: 0, 1: 0, 2: 8 / 8.016 - 1, 3: 0, 4: 0, 5: 0}, 1e-4)
    for i, (ax, T) in enumerate((("x", 150.3), ("y", 70.14))):
        rc, log, out = run("assemble", Y.replace("direction: z", "direction: " + ax) % ("solid", "      - thickness: %s\n" % T + MAT), {"m.k": PLATE})
        expect("restack %s 로 — 같은 변형률이 칸 %d 에(열한 자였다)" % (ax, i + 1), out.get("o.k") if rc == 0 else None, "*INITIAL_STRAIN_SOLID", 1,
               {k: (150 / 150.3 - 1 if k == i else 0) for k in range(6)}, 1e-4)
    for ax, T, ln in (("x", 170.0, " -0.117647         0         0"), ("y", 90.0, "         0 -0.222222         0"), ("z", 9.0, "         0         0 -0.111111")):
        rc, log, out = run("assemble", Y.replace("direction: z", "direction: " + ax) % ("solid", "      - thickness: %s\n" % T + MAT), {"m.k": PLATE})
        has("셈한 값 restack %s 로 %g — 변형률이 예전 글자 그대로" % (ax, T), out.get("o.k"), ln + "       0.0       0.0       0.0")
    rc, log, out = run("assemble", Y % ("solid", "      - thickness: 4.0\n" + MAT), {"m.k": PLATE})
    has("평범한 값 restack 두께 8 → 4 — 변형률 1 이 예전 글자 그대로", out.get("o.k"), "         0         0         1       0.0       0.0       0.0")
    rc, log, out = run("assemble", Y % ("solid", "      - thickness: 10.0\n" + MAT), {"m.k": PLATE})
    has("평범한 값 restack 두께 8 → 10 — 변형률 -0.2 가 예전 글자 그대로", out.get("o.k"), "         0         0      -0.2       0.0       0.0       0.0")


def t_others():
    print("== refshell · cclip · squeeze strain_mode · iga")
    rows = "s,x,y\n" + "".join("%d,%d,0\n" % (i, i) for i in range(11))
    Y = "curve: l.csv\noutput: o.k\nwidth: 4\ndivisions: 5\nwidth_divisions: 2\nthickness: %s\nrho: 7.85e-9\nE: %s\nnu: 0.3\n"
    rc, log, out = run("refshell", Y % ("0.000123456", "123456.789"), {"l.csv": rows})
    expect("refshell 두께 0.000123456(예전 열한 자)", out.get("o.k") if rc == 0 else None, "*SECTION_SHELL", 1, {i: 0.000123456 for i in range(4)}, 1e-4)
    expect("refshell E 123456.789", out.get("o.k") if rc == 0 else None, "*MAT_ELASTIC", 0, {1: 7.85e-9, 2: 123456.789, 3: 0.3}, 1e-9)
    rc, log, out = run("refshell", Y % ("0.1", "210000"), {"l.csv": rows})
    has("평범한 값 refshell 두께 0.1 — 예전 글자 그대로", out.get("o.k"), "       0.1       0.1       0.1       0.1")
    rc, log, out = run("refshell", Y % ("1.0", "210000"), {"l.csv": rows})
    has("평범한 값 refshell 두께 1 — 예전 글자 그대로", out.get("o.k"), "         1         1         1         1")
    has("평범한 값 refshell 물성 — 예전 글자 그대로", out.get("o.k"), "         1  7.85e-09    210000       0.3")

    BOX = "output: b.k\nlx: 3.0\nly: 1.5\nlz: 0.5\nnx: 6\nny: 3\nnz: 1\nrho: 8.36e-9\nE: 131000.0\nnu: 0.3\nmid: 2\nsecid: 2\npid: 2\n"
    rc, log, out = run(["generate", "box", "c.yaml"], BOX, {})
    CC = "model: b.k\noutput: o\nmode: analytic\nattach: none\nfree_output: false\nmaterial: {E: %s, nu: %s, rho: 8.36e-9}\nclips:\n  - pid: 2\n    overtravel: 0.15\ncalibration:\n  point: {deflection: 0.15, force: %s}\n  tolerance: 0.05\n"
    for e, nu, fo in (("131000000000.0", "0.3", "1.2e6"), ("0.04", "0.00002", "3.66e-7")):
        rc, log, o2 = run("cclip", CC % (e, nu, fo), {"b.k": out["b.k"]})
        deckt = next((t for t in o2.values() if "CCLIP_2" in t), None)
        expect("cclip E %s · nu %s — 새 *MAT_ELASTIC(예전 %s)" % (e, nu, "%10.1f%10.4f" % (float(e), float(nu))), deckt if rc == 0 else None, "*MAT_ELASTIC_TITLE", 0,
               {1: 8.36e-9, 2: float(e), 3: float(nu)}, 1e-6)
    rc, log, o2 = run("cclip", CC % ("131000.0", "0.3", "1.2"), {"b.k": out["b.k"]})
    deckt = next((t for t in o2.values() if "CCLIP_2" in t), "")
    r = cards(deckt, "*MAT_ELASTIC_TITLE")
    check("평범한 값 cclip E 131000 · nu 0.3 — 예전 글자 그대로", bool(r) and r[0][20:] == "  131000.0    0.3000", r)

    # squeeze strain_mode — *INITIAL_STRAIN_SOLID 카드 2 는 10 칸 여섯(Vol_I · 예전엔 13 칸이라 10 칸으로 읽으면 다른 값)
    rc, log, o2 = run(["squeeze", "b.k", "c.yaml", "o"], "strain_mode: true\nparts:\n  - pid: 2\n    eps_x: -0.01\n    eps_y: 0.0125\n    eps_z: 0.002\n", {"b.k": out["b.k"]})
    expect("squeeze strain_mode — *INITIAL_STRAIN_SOLID 카드 2 가 10 칸 여섯", o2.get("o.dynain") if rc == 0 else None, "*INITIAL_STRAIN_SOLID", 1,
           {0: 0.01, 1: -0.0125, 2: -0.002, 3: 0, 4: 0, 5: 0})
    expect("squeeze strain_mode — 카드 1 의 EID 가 첫 칸", o2.get("o.dynain") if rc == 0 else None, "*INITIAL_STRAIN_SOLID", 0, {0: 1})

    # iga — *PARAMETER_LOCAL 의 값 칸(10 칸). 상자를 -0.0123456789 에서 시작한다
    m = deck(2, 2, 1, (4, 4, 4), [1], {1: STEEL})
    shift = lambda t: re.sub(r"(?m)^( *\d+)( +0\.0)( +\S+)( +\S+)$", lambda g: g.group(1) + "%16s" % "-0.0123456789" + g.group(3) + g.group(4), t)
    IG = "base_model: m.k\noutput: o\noperations:\n  - type: iga\n    targets:\n      - target_pid: 1\n        element_size: 4.0\n        bbox_scale: %s\n"
    rc, log, o2 = run("assemble", IG % "1.0", {"m.k": shift(m)})
    t = next((t for n, t in o2.items() if "iga" in n), "") if rc == 0 else ""
    v = {l[:10].strip(): l[10:] for l in cards(t, "*PARAMETER_LOCAL")}
    check("iga *PARAMETER_LOCAL — 값마다 10 칸 안(예전 -0.01234568 열한 자)", v and all(len(x) == 10 for x in v.values()), {k: x for k, x in v.items() if len(x) != 10} or (rc, log[-300:]))
    for ln in ("       &id     &styp                                  &tollg", "      &id        0      &ir", "   &fepid"):
        has("평범한 값 iga — 매개변수 뒤의 카드도 예전 맞춤 그대로 「%s」" % ln.strip(), t, ln)
    has("평범한 값 iga ymax 8 — 예전 글자 그대로", t, "Rymax              8")
    lo = v.get("Rxmin", "")
    check("iga 의 xmin 이 상자의 왼쪽 끝(-0.0123457)", lo and abs(float(lo) + 0.0123456789) < 1e-6 * 8, (lo, sorted(v)[:20]))
    rc, log, o2 = run("assemble", IG % "1.0333777", {"m.k": m})
    has("셈한 값 iga 늘린 상자의 끝 4 + 4 × 1.0333777 — 예전 글자(유효 일곱 자리) 그대로", next((x for n, x in o2.items() if "iga" in n), ""), "Rrymaxx     8.133511")


def t_battery():
    print("== battery — 사용자가 준 물성 · 접촉 · 제어 값")
    src = open(os.path.join(REPO, "examples", "battery", "swell", "stacked", "stacked_swell.yaml"), encoding="utf-8").read()
    src = re.sub(r"(?m)^output:.*$", "output: b", src).replace("n_unit_cells: 11", "n_unit_cells: 1").replace("tier: 0", "tier: -1")
    go = lambda y: (lambda r: (next((t for n, t in r[2].items() if n.endswith(".k")), None) if r[0] == 0 else None))(run("battery", y, {}))
    mats = "materials:\n  al_cc:\n    E: 69.0e9\n    nu: 0.33333\n  separator:\n    E: 0.03\n    nu: 0.31234\n  nmc_cathode:\n    E_elastic: 0.02\n    nu_elastic: 0.21234\n" \
           "  graphite_anode:\n    E_elastic: 512.345\n  nmc_cathode:\n    bulk: 0.04\n    G0: 0.03\n    G_inf: 0.02\n    beta: 0.0004\n"
    t = go(src.replace("dr_tolerance:   1.0e-3", "dr_tolerance:   1.25e-3").replace("dr_factor:      0.995", "dr_factor:      0.99995")
           .replace("nmc_cte:      0.04 ", "nmc_cte:      0.0002 ").replace("timestep_safety:   0.67", "timestep_safety:   0.66667") + "\ndt2ms: -1.234e-8\ncontact:\n  sst_external: 0.00002\n  sst_self: 0.00003\n  sofscl_base: 0.00001\n" + mats)
    if t is None:
        return check("battery 덱을 짓는다", False, "rc 가 0 이 아니다")
    expect("battery dr_tolerance 1.25e-3 · dr_factor 0.99995(예전 1.2E-03 · 1.0000 = 기본)", t, "*CONTROL_DYNAMIC_RELAXATION", 0, {0: 250, 1: 1.25e-3, 2: 0.99995})
    expect("battery dt2ms -1.234e-8(예전 -1.23E-08)", t, "*CONTROL_TIMESTEP", 0, {1: 0.66667, 4: -1.234e-8})
    names = {}
    for blk in re.split(r"(?m)^(?=\*)", t):
        L = [l for l in blk.splitlines() if not l.startswith("$")]
        if L and L[0].startswith("*MAT_") and L[0].endswith("_TITLE"):
            names[L[1]] = (L[0], L[2:])
    get = lambda n, c, i: num(names[n][1][c], i) if n in names else None
    for n, i, v, why in (("Al1050", 3, 69.0e9, "E · 예전 열세 자"), ("Al1050", 4, 0.33333, "PR · 예전 0.3333"), ("PE_Separator", 2, 0.03, "E · 예전 0.0"), ("PE_Separator", 3, 0.31234, "PR"),
                         ("NMC_Cathode", 2, 0.02, "E · 예전 0.0"), ("NMC_Cathode", 3, 0.21234, "PR"), ("Graphite_Anode", 2, 512.345, "E · 예전 512.3")):
        check("battery %s 의 칸 %d = %g(%s)" % (n, i + 1, v, why), isinstance(get(n, 0, i), float) and same(get(n, 0, i), v, 1e-6), names.get(n))
    self_ = cards(t, "*CONTACT_AUTOMATIC_SINGLE_SURFACE_ID")
    check("battery sst_self 3e-5 — 자기 접촉 카드 3 의 SST · MST(예전 0.0000)", len(self_) > 4 and num(self_[3], 2) == 3e-5 and num(self_[3], 3) == 3e-5, self_[:6])
    check("battery sofscl_base 1e-5 — Card A 의 SOFSCL 이 0 이 아니다(예전 0.0000 = 기본 0.1)", len(self_) > 4 and same(num(self_[4], 1), 1e-5, 1e-6), self_[:6])
    sw = [l for b in re.findall(r"(?ms)^\*MAT_ADD_THERMAL_EXPANSION\n(.*?)(?=^\*)", t) for l in b.splitlines() if not l.startswith("$")]
    check("battery nmc_cte 2e-4 — 열팽창 MULT 이 2e-4", any(same(num(l, 2), 2e-4, 1e-6) for l in sw), sw[:4])
    # 접촉 카드를 짓는 자리가 넷(적층 · 권취 × 압입 · 자기) — dent 덱마다 카드 3 의 SST · MST 와 Card A 의 SOFSCL 을 본다. bare 는 바깥 압력(음의 SF)
    wound = open(os.path.join(REPO, "examples", "battery", "swell", "wound", "wound_swell_small.yaml"), encoding="utf-8").read()
    wound = re.sub(r"(?m)^output:.*$", "output: b", wound).replace("tier: 0", "tier: -1")
    dent0 = lambda y: re.sub(r"(?m)^mode:.*$", "mode: dent", y).replace("no_pcm:          true", "no_pcm:          true\nground_plate:\n  gap: 0.05")
    dent = lambda y: dent0(y) + "\ncontact:\n  sst_external: 0.00002\n  sst_self: 0.00003\n  sofscl_base: 0.00001\n"
    for name, y in (("적층", src), ("권취", wound)):
        td = go(dent(y) + mats) or ""
        expect("battery %s dent — *MAT_VISCOELASTIC 의 BULK G0 GI BETA(예전 모두 0.0)" % name, td, "*MAT_VISCOELASTIC_TITLE", 0, {2: 0.04, 3: 0.03, 4: 0.02, 5: 0.0004}, 1e-6)
        for kw, s in (("*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID", 2e-5), ("*CONTACT_AUTOMATIC_SINGLE_SURFACE_ID", 3e-5)):
            c = cards(td, kw)
            check("battery %s dent %s — SST · MST %g · SOFSCL 1e-5" % (name, kw[19:], s), len(c) > 4 and num(c[3], 2) == s and num(c[3], 3) == s and num(c[4], 1) == 1e-5, c[:5])
    for v, want in (("0.00002", -2e-5), ("0.1", None)):
        tb = go(re.sub(r"(?m)^mode:.*$", "mode: bare\nexternal_pressure: " + v, src))
        if want is None:
            has("평범한 값 battery 바깥 압력 0.1 — 예전 글자 그대로", tb, next((l for l in (tb or "").splitlines() if l[20:30] == "   -0.1000"), "(없음)"))
        else:
            expect("battery bare external_pressure 2e-5 — SF -2e-5(예전 -0.0000 = 기본 1.0)", tb, "*LOAD_SEGMENT_SET", 0, {2: want, 3: 0})
    t2 = go(src.replace("nmc_cte:      0.04 ", "nmc_cte:      0.00000025 ").replace("graphite_cte: 0.10", "graphite_cte: 0.0000035"))
    sw = [l for b in re.findall(r"(?ms)^\*MAT_ADD_THERMAL_EXPANSION\n(.*?)(?=^\*)", t2 or "") for l in b.splitlines() if not l.startswith("$")]
    check("battery nmc_cte 2.5e-7 — 열팽창 MULT 이 2.5e-7(예전 0.000000)", any(same(num(l, 2), 2.5e-7, 1e-6) for l in sw), sw[:4])
    check("battery graphite_cte 3.5e-6 — 열팽창 MULT 이 3.5e-6(예전 0.000003)", any(same(num(l, 2), 3.5e-6, 1e-6) for l in sw), sw[-4:])
    tp = go(src + "\npouch_expand_ratio: 0.0000005\n") or ""
    r = cards(tp, "*INITIAL_STRESS_SHELL")
    check("battery pouch_expand_ratio 5e-7 — 초기 응력 0.035 가 0 이 아니다(예전 0.0)", len(r) > 1 and num(r[1], 0) == -1.0 and same(num(r[1], 1), 0.035, 1e-6) and same(num(r[1], 2), 0.035, 1e-6), r[:2])
    t3 = go(re.sub(r"(?m)^phase: 1", "phase: 2", src).replace("nmc_cte:      0.04 ", "nmc_cte:      0.00000025 "))
    ez = {num(b[k], 2) for kw in ("*INITIAL_STRAIN_SOLID", "*INITIAL_STRAIN_TSHELL", "*INITIAL_STRAIN_SHELL") for n in range(100000)
          for b in [cards(t3 or "", kw, n) if n < 3 else []] for k in range(1, len(b))}
    check("battery phase 2 · nmc_cte 2.5e-7 — 초기 변형률 EPSZZ 가 0 이 아니다", ez and 0.0 not in ez, sorted(ez, key=str)[:6])
    # 평범한 덱 — 기대 줄은 바탕 판(4d6cfc00)이 쓴 글자 그대로다(파우치 초기 응력 줄만 2026-12-23 에 맨 앞 T 칸이 더해졌다)
    p2 = lambda y: re.sub(r"(?m)^phase: 1", "phase: 2", y)
    CONTACT = "     1.000     1.000    0.0%d00    0.0%d00     1.000     1.000     1.000     1.000"
    DENT = ("         12.7000E-09   26923.0   69000.0    0.3300         0         0         0", "         22.5000E-09     666.0     307.7     269.2    1000.0",
            "         39.0000E-10    3000.0    0.3500     100.0       0.0     0.000     0.000", "     0.000    0.6700         0  0.00E+00  0.00E+00         0         1         0",
            CONTACT % (5, 5), CONTACT % (1, 1), "         1    0.0010         0    1.3750         3         5         0         1", "         2    0.0010         0    1.3750         3         5         0         1")
    for name, y, want in (("적층 swell", src, ("         22.5000E-09     800.0    0.3000", "       250   1.0E-03    0.9950     0.000    0.0000         0         0         0",
                                              "      1002         0  0.040000", "      1004         0  0.100000")),
                          ("적층 dent", dent0(src), DENT), ("권취 dent", dent0(wound), DENT),
                          ("적층 dent · G0 300 · G_inf 200", dent0(src) + "\nmaterials:\n  nmc_cathode:\n    G0: 300\n    G_inf: 200\n", ("         22.5000E-09     666.0     300.0     200.0    1000.0",)),
                          ("적층 dent · sofscl_base 0.0111111", dent0(src) + "\ncontact:\n  sofscl_base: 0.0111111\n", ("         1    0.0111         0    1.3750         3         5         0         1", "         2    0.0111         0    1.3750         3         5         0         1")),
                          ("권취 dent · sofscl_base 0.0111111", dent0(wound) + "\ncontact:\n  sofscl_base: 0.0111111\n", ("         1    0.0111         0    1.3750         3         5         0         1", "         2    0.0111         0    1.3750         3         5         0         1")),
                          ("섞은 집전체", src + "\nmerge_cc: true\n", ("         95.2040E-09   32009.0   85400.0    0.3340         0         0         0",)),
                          ("셈한 열팽창 0.04137 · 0.10137 × 0.37", src.replace("nmc_cte:      0.04 ", "nmc_cte:      0.04137 ").replace("graphite_cte: 0.10", "graphite_cte: 0.10137").replace("soc:          1.0", "soc:          0.37"),
                           ("      1002         0  0.015307", "      1004         0  0.037507")),
                          ("셈한 파우치 응력 70000 × 0.0012345", src + "\npouch_expand_ratio: 0.0012345\n", ("      -1.0      86.4      86.4       0.0       0.0       0.0       0.0       0.0",)),
                          ("적층 phase 2 · nmc_cte 0.0004321234", p2(src).replace("nmc_cte:      0.04 ", "nmc_cte:      0.0004321234 "), ("  0.000000  0.000000 -0.000432  0.000000  0.000000  0.000000",)),
                          ("파우치 초기 응력", src + "\npouch_expand_ratio: 0.002\n", ("      -1.0     140.0     140.0       0.0       0.0       0.0       0.0       0.0",)),
                          ("권취 phase 2 · nmc_cte 0.0137", p2(wound).replace("nmc_cte:      0.04", "nmc_cte:      0.0137"), (" -0.013467  0.000000 -0.000233  0.000000  0.000000 -0.001773",)),
                          ("적층 phase 2 · nmc_cte 0.0001", p2(src).replace("nmc_cte:      0.04 ", "nmc_cte:      0.0001 "), ("  0.000000  0.000000 -0.000100  0.000000  0.000000  0.000000",))):
        L = set((go(y) or "").splitlines())
        check("평범한 값 battery %s — 예전 글자의 줄 %d 개가 그대로" % (name, len(want)), all(l in L for l in want), [l for l in want if l not in L])


def main():
    if len(sys.argv) < 2 or not os.path.exists(sys.argv[1]):
        print(__doc__.strip().splitlines()[-1])
        return 2
    TMP[0], TMP[1] = os.path.abspath(sys.argv[1]), tempfile.mkdtemp(prefix="realfmt_")
    try:
        for f in (t_load, t_implicit, t_relax, t_controls, t_merge, t_ale, t_disconnect, t_restack, t_others, t_battery):
            if len(sys.argv) < 3 or f.__name__ in sys.argv[2:]:
                f()
    finally:
        shutil.rmtree(TMP[1], ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d  (OK %d)" % (len(FAILS), N[0] - len(FAILS)))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % N[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
