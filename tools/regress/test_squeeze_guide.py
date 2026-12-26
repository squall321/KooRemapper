#!/usr/bin/env python3
# squeeze 안내서(docx · md)가 뒤처지지 않았는지 — docx 의 글 = 만드는 스크립트의 글 · 예시 카드와 인용한 오류 글 = 바이너리의 출력
"""**안내서가 말없이 낡지 않게** (2026-12-26).

`examples/squeeze/squeeze_guide.docx` 는 `make_squeeze_docx.py` 가 만든다. 스크립트만 고치고 다시 내지 않아 docx 는 아홉 달 전 글(부풀지 않는 옛
열팽창 카드)이었고, 두 안내서의 예시 카드는 부호 · 값이 실제 산출과 달랐다. 고치면 `python3 make_squeeze_docx.py` 로 docx 도 다시 낸다(python-docx).
이 시험은 python-docx 없이 docx 의 XML 을 바로 읽는다.

usage: test_squeeze_guide.py <KooRemapper 바이너리>
"""
import ast
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile

sys.dont_write_bytecode = True
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "examples", "squeeze")
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
FAILS, N = [], [0]
# 예시 카드의 첫 줄 → 그 카드를 내는 동봉한 예제
SAMPLES = {"*INITIAL_STRESS_SOLID": "ex01_stress_yaml_material.yaml", "*INITIAL_STRAIN_SOLID": "ex03_strain_no_material.yaml",
           "*MAT_ADD_THERMAL_EXPANSION": "ex04_swelling.yaml", "*CONTROL_DYNAMIC_RELAXATION": "ex05_mixed_with_dr.yaml"}
SHELL = """*KEYWORD
*PART
SHELL
         1         1         1
*SECTION_SHELL
         1         2
       1.0       1.0       1.0       1.0
*MAT_ELASTIC
         1  7.85E-09  210000.0       0.3
*NODE
       1             0.0             0.0             0.0
       2             1.0             0.0             0.0
       3             1.0             1.0             0.0
       4             0.0             1.0             0.0
*ELEMENT_SHELL
       1       1       1       2       3       4
*END
"""


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:700]))


def docx_lines(path):
    """(본문 문단의 줄, 표 칸의 줄) — 문단 안의 줄 바꿈은 나눈다"""
    def lines(p):
        return "".join(e.text or "" if e.tag == W + "t" else "\n" if e.tag == W + "br" else "" for e in p.iter()).split("\n")
    body = ET.fromstring(zipfile.ZipFile(path).read("word/document.xml")).find(W + "body")
    return ([l for p in body.findall(W + "p") for l in lines(p)], [l for t in body.findall(W + "tbl") for p in t.iter(W + "p") for l in lines(p)])


def script_lines(path):
    """스크립트가 문서에 넣는 글 — add_…( ) 부름이 받는 문자열"""
    out = []
    for n in ast.walk(ast.parse(open(path, encoding="utf-8").read())):
        if isinstance(n, ast.Call) and getattr(n.func, "id", getattr(n.func, "attr", "")).startswith("add_"):
            out += [l for a in n.args for c in ast.walk(a) if isinstance(c, ast.Constant) and isinstance(c.value, str) for l in c.value.split("\n")]
    return out


def samples(lines):
    """예시 카드 묶음 {첫 줄: 줄들} — 카드 이름만 있는 줄에서 빈 줄(코드 울타리)까지"""
    out, cur = {}, None
    for l in lines:
        if cur is not None and (not l.strip() or l.startswith("```")):
            cur = None
        elif cur is not None:
            cur.append(l)
        elif l in SAMPLES:
            cur = out[l] = [l]
    return out


def missing(sample, text):
    """예시의 줄이 산출에 그 차례로 있나 — 없는 줄들"""
    it = iter(text)
    return [l for l in sample if l.strip() != "..." and not any(l.rstrip() == x.rstrip() for x in it)]


def main():
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="sqguide_")
    try:
        for f in os.listdir(HERE):
            if f.endswith((".yaml", ".k")):
                shutil.copy(os.path.join(HERE, f), d)

        def run(deck, cfg, out="out"):
            r = subprocess.run([binary, "squeeze", deck, cfg, out], cwd=d, capture_output=True, text=True, timeout=120)
            text = [l for e in (".k", ".dynain") if os.path.exists(os.path.join(d, out + e)) for l in open(os.path.join(d, out + e), encoding="utf-8").read().splitlines()]
            return r.returncode, r.stdout + r.stderr, text

        def write(name, text):
            open(os.path.join(d, name), "w", encoding="utf-8").write(text)
            return name
        body, cells = docx_lines(os.path.join(HERE, "squeeze_guide.docx"))
        md = open(os.path.join(HERE, "squeeze_guide.md"), encoding="utf-8").read()
        made = {l.rstrip() for l in script_lines(os.path.join(HERE, "make_squeeze_docx.py")) if l.strip()}
        have = {l.rstrip() for l in body + cells if l.strip()}
        check("docx 의 글이 스크립트의 글과 같다", made == have, "스크립트에만 %s · docx 에만 %s" % (sorted(made - have)[:4], sorted(have - made)[:4]))

        for doc, lines, want in (("docx", body, set(SAMPLES)), ("md", md.split("\n"), {"*INITIAL_STRAIN_SOLID", "*MAT_ADD_THERMAL_EXPANSION"})):
            got = samples(lines)
            check("%s — 예시 카드가 다 있다" % doc, set(got) == want, sorted(got))
            for card, sample in sorted(got.items()):
                rc, out, text = run("squeeze_box.k", SAMPLES[card], "s_" + SAMPLES[card][:4])
                gone = missing(sample, text)
                check("%s — %s 의 예시가 %s 의 산출 그대로다" % (doc, card, SAMPLES[card][:4]), rc == 0 and len(sample) > 3 and not gone, (rc, gone))

        box = open(os.path.join(HERE, "squeeze_box.k"), encoding="utf-8").read()
        eps = write("eps.yaml", "parts:\n  - pid: 1\n    eps_x: -0.01\n")
        told = "\n".join(cells)
        for phrase, deck, cfg, rc_want in (
                ("No material specified", write("nomat.k", re.sub(r"\*MAT_ELASTIC\n[^*]*", "", box)), eps, 1),
                ("초기 응력을 셀 재질을 찾지 못했다", write("noe.k", box.replace("  210000.0       0.3", "                 0.3")), eps, 1),
                ("PID 7 not found in model", "squeeze_box.k", write("p7.yaml", "parts:\n  - pid: 7\n    eps_x: -0.01\n"), 1),
                ("squeeze 는 솔리드만", write("shell.k", SHELL), eps, 1),
                ("swelling 과 eps_x · eps_y · eps_z 를 함께 줬다", "squeeze_box.k", write("both.yaml", "parts:\n  - pid: 1\n    eps_x: -0.01\n    swelling: 0.03\nswelling_time: 1.0\n"), 1),
                ("초기 응력 카드가 두 벌", "s_ex01.k", eps, 0)):
            rc, out, text = run(deck, cfg, "e")
            check("「%s」 — 두 안내서가 적은 글을 바이너리가 말한다" % phrase, rc == rc_want and phrase in out and phrase in told and phrase in md, (rc, out[-300:]))
        rc, out, text = run("squeeze_box.k", "both.yaml", "b")
        check("swelling 과 eps 를 함께 적으면 파일을 쓰지 않는다 · 안내서가 「swelling 만 쓰인다」 고 말하지 않는다", rc == 1 and not text and not re.search("swelling`?만 쓰인다", "\n".join(body + cells) + md), (rc, out[-300:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    if FAILS:
        print("\nFAIL %d / %d 항" % (len(FAILS), N[0]))
        for f in FAILS:
            print(" -", f)
        return 1
    print("\nALL PASS — %d 항" % N[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
