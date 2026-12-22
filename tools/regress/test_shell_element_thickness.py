#!/usr/bin/env python3
# 셸 두께를 쓰는 op(formstrain · indent · neutralaxis · stackdiagram · stackwrap · section)이 요소의 제 두께(*ELEMENT_SHELL_THICKNESS · COMPOSITE)를 섹션 T1 보다 앞세우는지 보는 회귀 시험
"""요소가 제 두께를 가진 셸 (2026-12-22).

왜 이 시험이 있나.

  Vol_I *ELEMENT_SHELL — THICKNESS · BETA · MCID 카드의 THIC1-4 는 *SECTION_SHELL T1 을 덮고(0 이면 T1), COMPOSITE 셸의 두께는 층 두께의 합이다.
  warpage 와 modelmeta 는 그 두께를 썼지만 위 여섯 op 은 섹션 T1 하나로 셌다. 두께 2 인 요소에서 formstrain 의 소성 변형률과 indent 의 면 응력이
  두께 1 의 값으로, 중립축 · 굽힘강성 · 단면 그림의 띠 폭이 T1 의 것으로 나왔다. rc 는 0 이었다.

무엇을 보나.
  A. 섹션 T1 = 2 인 맨 셸 덱 = 요소 두께 2(T1 1) 덱 = COMPOSITE(층 0.5 + 1.5) 덱 — 여섯 op 의 수가 같고, T1 = 1 덱과는 다르다
  B. 요소마다 다른 두께 · 0(= 섹션 T1) — 요소마다 제 두께의 값이고, 층 하나로 셈하는 op 은 넓이 평균과 범위를 말한다
  C. 섹션 T1 이 없어도 요소 두께로 센다 · 못 읽는 THIC 칸은 까닭과 함께 rc 1 · YAML shell_thickness 는 여전히 앞선다
  D. 인클루드 안의 요소 두께(section · stackdiagram — 닫힘까지 읽는다)

usage: test_shell_element_thickness.py <KooRemapper 바이너리>
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS = []
BIN = ""
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BENT = open(os.path.join(ROOT, "examples", "formstrain", "bent_shell.k"), encoding="utf-8").read()
PLATE = open(os.path.join(ROOT, "examples", "indent", "small", "shell_plate.k"), encoding="utf-8").read()
FS = "base_model: m.k\noutput: o\ndynain_embed: true\noperations:\n  - type: formstrain\n%s"
IND = ("base_model: m.k\noutput: o\ndynain_embed: true\nmaterial:\n  E: 210000.0\n  nu: 0.3\noperations:\n  - type: indent\n    target_pid: 1\n    plane: xy\n"
       "    direction: -z\n    depth: 0.005\n    r1: 1.0\n    r2: 1.0\n    stress: true\n%s    shape:\n      type: polygon\n"
       "      points:\n        - [3, 3]\n        - [7, 3]\n        - [7, 7]\n        - [3, 7]\n")


def check(name, cond, detail=""):
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-700:]))
    return cond


def t1(text, t):
    """*SECTION_SHELL 의 T1-4 칸을 t 로(모든 섹션)"""
    out, kw, n = [], "", 0
    for ln in text.split("\n"):
        if ln.startswith("*"):
            kw, n = ln.strip(), 0
        elif kw == "*SECTION_SHELL" and ln and not ln.startswith("$"):
            n += 1
            if n % 2 == 0:
                ln = ("%10.4f" % t) * 4 + ln[40:]
        out.append(ln)
    return "\n".join(out)


def own(text, thick):
    """*ELEMENT_SHELL → _THICKNESS. thick(eid) = THIC1-4 칸(글 넷)"""
    out, kw = [], ""
    for ln in text.split("\n"):
        if ln.startswith("*"):
            kw = ln.strip()
            ln = "*ELEMENT_SHELL_THICKNESS" if kw == "*ELEMENT_SHELL" else ln
        out.append(ln)
        if kw == "*ELEMENT_SHELL" and ln and ln[0] not in "*$":
            out.append("".join("%16s" % t for t in thick(int(ln[:8]))))
    return "\n".join(out)


def comp(text):
    out, kw = [], ""
    for ln in text.split("\n"):
        if ln.startswith("*"):
            kw = ln.strip()
            ln = "*ELEMENT_SHELL_COMPOSITE" if kw == "*ELEMENT_SHELL" else ln
        out.append(ln)
        if kw == "*ELEMENT_SHELL" and ln and ln[0] not in "*$":
            out.append("%10d%10.4f%10.4f%10s%10d%10.4f%10.4f" % (int(ln[8:16]), 0.5, 0, "", int(ln[8:16]), 1.5, 0))
    return "\n".join(out)


def layers(t=(1.0, 1.0)):
    """평평한 셸 층 둘(z = 0 · 3, 4 x 2 요소씩) — 재질 E 가 다르다"""
    out, el, n, e = ["*KEYWORD", "*NODE"], [], 0, 0
    for p in (1, 2):
        base = n
        for j in range(3):
            for i in range(5):
                n += 1
                out.append("%8d%16.6f%16.6f%16.6f" % (n, i, j, 3.0 * (p - 1)))
        for j in range(2):
            for i in range(4):
                e += 1
                a = base + 5 * j + i + 1
                el.append("%8d%8d%8d%8d%8d%8d" % (e, p, a, a + 1, a + 6, a + 5))
    out += ["*ELEMENT_SHELL"] + el
    for p, ee in ((1, "70000."), (2, "210000.")):
        out += ["*PART", "layer%d" % p, "%10d%10d%10d" % (p, p, p), "*SECTION_SHELL", "%10d%10d" % (p, 2), ("%10.4f" % t[p - 1]) * 4,
                "*MAT_ELASTIC", "%10d%10s%10s%10s" % (p, "7.85E-9", ee, "0.3")]
    return "\n".join(out + ["*END"]) + "\n"


def put(d, name, text):
    with open(os.path.join(d, name), "w", encoding="utf-8") as f:
        f.write(text)


def run(d, *args):
    p = subprocess.run([BIN] + list(args), cwd=d, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    return p.returncode, p.stdout + p.stderr


def stress(d, op_yaml, text):
    """(rc, {eid: 두 두께 점의 수}, 로그)"""
    for f in os.listdir(d):
        if os.path.isfile(os.path.join(d, f)):
            os.remove(os.path.join(d, f))
    put(d, "m.k", text)
    put(d, "a.yaml", op_yaml)
    rc, log = run(d, "assemble", "a.yaml")
    out, kw, cur = {}, "", None
    if os.path.exists(os.path.join(d, "o.k")):
        for ln in open(os.path.join(d, "o.k"), encoding="utf-8"):
            if ln.startswith("*"):
                kw, cur = ln.strip(), None
            elif kw == "*INITIAL_STRESS_SHELL" and not ln.startswith("$"):
                if cur is None or left == 0:
                    f = [int(x) for x in (ln[:10], ln[10:20], ln[20:30])]
                    cur, left = f[0], f[1] * f[2]
                    out[cur] = []
                else:
                    out[cur].append(tuple(float(ln[i:i + 10] or 0) for i in range(0, 80, 10)))
                    left -= 1
    return rc, out, log


def numbers(d, text, inc=None):
    """층 op 넷의 수 — neutralaxis 의 줄 · stackdiagram 의 그림 · section 의 두께와 띠 · stackwrap 의 중립축"""
    for f in os.listdir(d):
        if os.path.isfile(os.path.join(d, f)):
            os.remove(os.path.join(d, f))
    put(d, "m.k", text)
    if inc is not None:
        put(d, "inc.k", inc)
    r = {}
    rc, log = run(d, "neutralaxis", "m.k", "--axis", "z")
    r["neutralaxis"] = (rc, re.findall(r"(?m)^\s+\d+\s+shell.*$", log), re.findall(r"(?:Neutral axis|Bending stiffness D|Stack extent)\s*:?\s*([-0-9.e+]+)", log))
    r["na_log"] = log
    put(d, "sd.yaml", "model: m.k\noutput: sd\naxis: z\n")
    rc, log = run(d, "stackdiagram", "sd.yaml")
    svg = os.path.join(d, "sd_stackdiagram.svg")
    r["stackdiagram"] = (rc, open(svg, encoding="utf-8").read() if os.path.exists(svg) else log)
    put(d, "s.yaml", "model: m.k\noutput: s\naxis: y\nat: 0.5\n")
    rc, log = run(d, "section", "s.yaml")
    js = os.path.join(d, "s_section.json")
    j = json.load(open(js, encoding="utf-8")) if os.path.exists(js) else {}

    def find(o):
        if isinstance(o, dict):
            if "thickness_note" in o:
                yield o
            for v in o.values():
                yield from find(v)
        elif isinstance(o, list):
            for v in o:
                yield from find(v)

    parts = list(find(j))
    svg = [f for f in os.listdir(d) if f.startswith("s_") and f.endswith(".svg")]
    poly = re.findall(r'<polygon points="[^"]*"', open(os.path.join(d, svg[0]), encoding="utf-8").read()) if svg else []
    r["section"] = (rc, [(p["pid"], p["thickness"]) for p in parts], poly)
    r["notes"] = [p["thickness_note"] for p in parts]
    shutil.copy(os.path.join(ROOT, "examples", "stackwrap", "ref_shell.k"), d)
    put(d, "w.yaml", "bent_shell: ref_shell.k\nflat_stack: m.k\noutput: w\n")
    rc, log = run(d, "stackwrap", "w.yaml")
    r["stackwrap"] = re.findall(r"(?:Neutral axis|Stack extent)[^\n]*", log)
    return r


def main():
    global BIN
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    BIN = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="shthk_")
    two = lambda eid: ("2.0",) * 4
    try:
        for name, base, y, probe in (("formstrain", BENT, FS % "", 7), ("indent", PLATE, IND % "", 0)):
            print("== %s" % name)
            rc1, one, log1 = stress(d, y, t1(base, 1.0))
            rc2, sec, log2 = stress(d, y, t1(base, 2.0))
            check("맨 셸 T1 1 · 2 — rc 0 · 값이 나오고 서로 다르다", rc1 == rc2 == 0 and one and sec and one != sec, (log1, len(one), len(sec)))
            for label, text in (("요소 두께 2 (T1 1)", own(base, two)), ("COMPOSITE 0.5 + 1.5 (T1 1)", comp(base)), ("요소 두께 2 (T1 0)", own(t1(base, 0.0), two))):
                rc, got, log = stress(d, y, text)
                check("A · C %s = 섹션 T1 2 의 값" % label, rc == 0 and got == sec, (rc, sorted(got.items())[:2], sorted(sec.items())[:2], log[-300:]))
            rc, got, log = stress(d, y, own(base, lambda e: two(e) if e % 2 else ("0.0",) * 4))
            want = {e: v for e, v in sec.items() if e % 2}
            want.update({e: v for e, v in one.items() if e % 2 == 0})
            check("B 홀수 요소 2 · 짝수 요소 0(= T1 1) — 요소마다 제 두께의 값", rc == 0 and got == want, (rc, len(got), len(want), [e for e in set(got) ^ set(want)][:5]))
            rc, got, log = stress(d, y, own(base, lambda e: ("1.0", "abc", "1.0", "1.0") if e == sorted(sec)[0] else two(e)))
            check("C 못 읽는 THIC 칸 — rc 1 · 요소 번호와 까닭", rc == 1 and "요소 두께" in log and str(sorted(sec)[0]) in log, (rc, log))
            yy = (FS if name == "formstrain" else IND) % "    shell_thickness: 1.0\n"
            rc, got, log = stress(d, yy, own(base, two))
            check("C YAML shell_thickness: 1.0 은 여전히 앞선다", rc == 0 and got == one, (rc, len(got), len(one), log[-300:]))

        print("== neutralaxis · stackdiagram · section · stackwrap")
        one, sec = numbers(d, layers()), numbers(d, layers((2.0, 2.0)))
        ops = ("neutralaxis", "stackdiagram", "section", "stackwrap")
        check("맨 셸 T1 1 · 2 — 넷 다 수가 다르다", all(one[k] != sec[k] for k in ops) and sec["neutralaxis"][0] == 0 and sec["section"][1], (one["section"][:2], sec["section"][:2], sec["neutralaxis"], sec["stackwrap"]))
        for label, text in (("요소 두께 2 (T1 1)", own(layers(), two)), ("COMPOSITE 0.5 + 1.5 (T1 1)", comp(layers())), ("요소 두께 2 (T1 0)", own(layers((0.0, 0.0)), two))):
            got = numbers(d, text)
            for k in ops:
                same = got[k] == sec[k]
                if k == "stackdiagram":
                    same = got[k][0] == 0 and re.sub(r"\s", "", got[k][1]) == re.sub(r"\s", "", sec[k][1])
                check("A · C %s — %s 의 수가 섹션 T1 2 와 같다" % (label, k), same, (str(got[k])[:500], str(sec[k])[:500]))
            check("%s — section 의 두께 출처가 요소 두께다" % label, all("요소 두께" in n for n in got["notes"]) and got["notes"], got["notes"])
        got = numbers(d, own(layers(), lambda e: ("3.0",) * 4 if e in (1, 5) else ("0",) * 4))
        half = numbers(d, layers((1.5, 1.0)))
        check("B 층 1 의 요소 여덟 가운데 둘이 3 — 중립축은 넓이 평균 1.5 의 값 · 범위 1 ~ 3 을 말한다",
              got["neutralaxis"] == half["neutralaxis"] and re.search(r"PID 1: 요소마다 두께가 다르다\(1 ~ 3\)", got["na_log"]), (got["neutralaxis"], half["neutralaxis"], got["na_log"][-500:]))
        ps = got["section"][2]
        check("B section — 잘린 요소마다 제 두께로 그린다(띠 폭 둘)", len(ps) == 8 and "1 ~ 3" in got["notes"][0] and dict(got["section"][1])[1] == 1.5, (ps, got["notes"], got["section"][1]))
        got = numbers(d, own(layers(), lambda e: ("x",) * 4 if e == 1 else two(e)))
        check("C 못 읽는 THIC — neutralaxis 는 그 층을 까닭과 함께 뺀다", "PID 1: 요소 두께" in got["na_log"], got["na_log"][-500:])
        text = own(layers(), two)
        i, j = text.index("*ELEMENT_SHELL_THICKNESS"), text.index("*PART")
        got = numbers(d, text[:i] + "*INCLUDE\ninc.k\n" + text[j:], text[i:j] + "*END\n")
        check("D 인클루드 안의 요소 두께 — section · stackdiagram", got["section"] == sec["section"] and got["stackdiagram"][0] == 0 and
              re.sub(r"\s", "", got["stackdiagram"][1]) == re.sub(r"\s", "", sec["stackdiagram"][1]), (got["section"], sec["section"]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%s" % ("FAILED %d" % len(FAILS) if FAILS else "ALL PASS"))
    for f in FAILS:
        print("  - " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
