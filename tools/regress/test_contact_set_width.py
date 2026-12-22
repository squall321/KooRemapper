#!/usr/bin/env python3
# 접촉 · 세트 카드를 덱이 선언한 칸 폭(LONG 20 · I10 · % · + · -)과 빈 제목 줄 규칙으로 읽고 고치는지 보는 회귀 시험
"""접촉 · 세트 카드의 칸 폭과 빈 제목 줄 (2026-12-22).

왜 이 시험이 있나.

  `ct_parseSets` · `ct_parseContacts`(contact · modelmeta · optimize · 레시피 표가 쓰는 정본)가 카드를 늘 10 칸으로 잘랐다. `*KEYWORD LONG=Y`
  덱(모든 칸 20 — Vol_I 2-29)과 키워드 끝 `+` 에서 세트 번호 · SSID 가 0 으로, 접촉의 SSTYP 가 다음 칸의 SSID 로 읽혔다. rc 는 0 이었다.
  키워드 끝 접미사(`+` `%` `-`)는 떼지 않아 종류가 「PART+」 로 남았고 세그먼트 세트는 절점 번호를 요소처럼 셌다. contact modify · convert 와
  optimize 는 그 LONG 카드의 10 칸 자리에 써서 값을 다른 칸에 넣었다.
  `_TITLE` 세트의 제목 줄이 비어 있으면 그 줄을 건너뛰어 SID 줄을 제목으로 · 첫 멤버를 SID 로 읽었다.
  `_GENERATE_COLLECT` 의 범위쌍은 멤버 목록으로 읽었다(`1 3` 이 파트 1 과 3 — 뜻은 1 ~ 3).
  범위(`_GENERATE`)를 정의된 절점으로 좁히는 걸음이 멤버 수의 제곱이었다(8 만 절점 0.66 초 · 30 만 9 초).

무엇을 보나.
  A. 같은 모형을 일곱 꼴(표준 · I10 · LONG · `+` · `-` · `%` · 쉼표)로 쓴 덱 — contact analyze 의 접촉 · 세트 줄과 modelmeta 의 연결이 표준과 같다
  B. 빈 제목 줄(표준 · LONG) — SID · 멤버 · 접촉 연결
  C. `_GENERATE_COLLECT` · `_GENERATE_INCREMENT_COLLECT`
  D. LONG 덱을 고치는 길 — create 의 새 번호 · modify 의 칸 · 선택 카드 · convert · optimize 의 Card A · assemble 의 skip_existing
  E. 제 `*KEYWORD` 가 없는 인클루드는 주 덱 폭을 물려받고, 있는 인클루드는 그 줄이 정한다 — 새 세트 · 접촉 번호가 그 안의 번호 위
  F. 큰 범위 세트 — 제곱으로 늘지 않는다

usage: test_contact_set_width.py <KooRemapper 바이너리>
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

FAILS = []
BIN = ""
FORMS = ("std", "i10", "long", "plus", "minus", "pct", "comma")
SUFFIX = {"plus": "+", "minus": "-", "pct": "%"}


def check(name, cond, detail=""):
    print("  %-96s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-700:]))
    return cond


def run(d, *args):
    p = subprocess.run([BIN] + list(args), cwd=d, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    return p.returncode, p.stdout + p.stderr


class Form:
    """덱 한 벌의 칸 폭 — iw 정수 8 칸짜리 · rw 좌표 · cw 접촉 · 세트 카드 · gw 그 밖의 10 칸 카드"""

    def __init__(self, name):
        self.name = name
        lng = name in ("long", "minus")
        self.kw = "*KEYWORD LONG=Y" if lng else ("*KEYWORD I10=Y" if name == "i10" else "*KEYWORD")
        self.iw = 20 if lng else (10 if name == "i10" else 8)
        self.rw = 20 if lng else 16
        self.gw = 20 if lng else 10
        self.cw = 20 if name in ("long", "plus") else 10
        self.suf = SUFFIX.get(name, "")

    def card(self, *v):
        if self.name == "comma":
            return ",".join(str(x) for x in v)
        return "".join(str(x).rjust(self.cw) for x in v)

    def g(self, *v):
        return "".join(str(x).rjust(self.gw) for x in v)

    def mesh(self):
        """1 × 1 × 1 육면체 셋을 z 로 쌓는다(절점을 나눠 쓰지 않는다 · 닿은 면은 같은 자리)"""
        L = [self.kw, "*NODE"]
        n = 0
        for b in range(3):
            for z in (0, 1):
                for x, y in ((0, 0), (1, 0), (1, 1), (0, 1)):
                    n += 1
                    L.append(str(n).rjust(self.iw) + "".join(("%.6f" % v).rjust(self.rw) for v in (x, y, z + b)))
        L.append("*ELEMENT_SOLID")
        for b in range(3):
            L.append("".join(str(v).rjust(self.iw) for v in [b + 1, b + 1] + [b * 8 + k for k in range(1, 9)]))
        for b in range(3):
            L += ["*PART", "part%d" % (b + 1), self.g(b + 1, 1, 1)]
        return L + ["*SECTION_SOLID", self.g(1, 1), "*MAT_ELASTIC", self.g(1, "7.85E-9", "210000.", "0.3")]


def write(d, name, lines):
    with open(os.path.join(d, name), "w", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def analyze(d, model):
    write(d, "an.yaml", ["model: " + model, "contacts:", "  - action: analyze"])
    rc, out = run(d, "contact", "an.yaml")
    keep = [re.sub(r"[+%-]$", "", l.strip()) for l in out.splitlines()
            if re.match(r"\s*(\[\d+\] \*CONTACT|Slave:|Master:|FS=|SET_|PID \d|Card |THRM)", l)]
    return rc, keep, out


def edges(d, model):
    write(d, "mm.yaml", ["model: " + model, "output: mm"])
    rc, out = run(d, "modelmeta", "mm.yaml")
    if rc:
        return rc, out, None
    c = json.load(open(os.path.join(d, "mm_modelmeta.json"), encoding="utf-8"))["connectivity"]
    return rc, sorted((e["a"], e["b"], e["type"], e.get("cid")) for e in c["contact_edges"]), c["unresolved_sides"]


def cards(path, prefix):
    """그 키워드로 시작하는 블록마다 (키워드, 주석 아닌 줄들)"""
    out, cur = [], None
    for l in open(path, encoding="utf-8", errors="replace").read().split("\n"):
        if l[:1] == "*":
            cur = (l.strip(), []) if l.upper().startswith(prefix) else None
            if cur:
                out.append(cur)
        elif cur and l[:1] != "$" and l != "":
            cur[1].append(l)
    return out


def cell(line, k, w=20):
    return line[k * w:(k + 1) * w].strip()


def num(line, k):
    try:
        return float(cell(line, k))
    except ValueError:
        return cell(line, k)


def contact_block(f):
    s = f.suf
    return ["*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID" + s, (f.card(41, "") if f.name == "comma" else f.card(41)) + "lower pair",
            f.card(7, 8, 2, 2), f.card("0.25", "0.125"), f.card("1.0", "1.0"), f.card(1, "0.1", 0, 0, 1),
            "*CONTACT_TIED_SURFACE_TO_SURFACE" + s, f.card(9, 10, 0, 0), f.card("0.3"), f.card("1.0", "1.0")]


def set_block(f, title="seg b"):
    s = f.suf
    return ["*SET_PART_LIST" + s, f.card(7), f.card(1, 2), "*SET_PART_LIST_TITLE" + s, title, f.card(8), f.card(3),
            "*SET_SEGMENT" + s, f.card(9), f.card(5, 6, 7, 8), "*SET_SEGMENT_TITLE" + s, title, f.card(10), f.card(9, 10, 11, 12),
            "*SET_NODE_LIST_GENERATE" + s, f.card(11), f.card(1, 8, 17, 99), "*SET_PART_ADD" + s, f.card(12), f.card(7, 8)]


def sec_a(d):
    print("[A 일곱 꼴 — 같은 모형 · 같은 답]")
    ref = refe = None
    for name in FORMS:
        f = Form(name)
        write(d, name + ".k", f.mesh() + set_block(f) + contact_block(f) + ["*END"])
        rc, keep, out = analyze(d, name + ".k")
        rce, e, unres = edges(d, name + ".k")
        if name == "std":
            ref, refe = keep, e
            check("A-0 표준 — 접촉 둘 · 세트 여섯 · 연결 셋(1-3 · 2-3 · 1-2) · 못 푼 면 0",
                  rc == 0 and len([k for k in keep if k.startswith("SET_")]) == 6 and [x[:2] for x in e] == [(1, 2), (1, 3), (2, 3)]
                  and unres == 0, (keep, e, unres))
            check("A-0 범위 세트 11 은 정의된 절점 16 개 · CID 41 · 제목", any("SET_NODE_GENERATE 11: 16 entries" in k for k in keep)
                  and e[1][3] == 41, keep)
            continue
        check("A %-5s contact analyze 줄 %d 개가 표준과 같다" % (name, len(ref)), rc == 0 and keep == ref,
              [x for x in zip(keep, ref) if x[0] != x[1]][:4])
        check("A %-5s modelmeta 연결이 표준과 같다" % name, rce == 0 and e == refe and unres == 0, (e, unres))


def sec_b(d):
    print("[B 빈 제목 줄]")
    for name in ("std", "long", "plus"):
        f = Form(name)
        write(d, "b.k", f.mesh() + set_block(f, title="") + contact_block(f) + ["*END"])
        rc, keep, out = analyze(d, "b.k")
        rce, e, unres = edges(d, "b.k")
        check("B %-4s 빈 제목 — SET_PART 8 [3] · SET_SEGMENT 10 · 연결 셋" % name,
              rc == 0 and any(k.startswith("SET_PART 8: 1 entries [3]") for k in keep) and any(k.startswith("SET_SEGMENT 10: 1 segments") for k in keep)
              and [x[:2] for x in e] == [(1, 2), (1, 3), (2, 3)] and unres == 0, (keep, e, unres))
    f = Form("std")
    write(d, "b2.k", f.mesh() + ["*SET_PART_LIST_TITLE", "$ comment", "", "$ comment", f.card(5), "", f.card(1, 3), "*END"])
    rc, keep, _ = analyze(d, "b2.k")
    check("B 주석 사이의 빈 제목 · SID 뒤의 빈 줄 — SET_PART 5 [1, 3]", any(k.startswith("SET_PART 5: 2 entries [1, 3]") for k in keep), keep)


def sec_c(d):
    print("[C _GENERATE_COLLECT]")
    f = Form("std")
    write(d, "c.k", f.mesh() + ["*SET_PART_LIST_GENERATE_COLLECT", f.card(5), f.card(1, 2), "*SET_PART_LIST_GENERATE_COLLECT", f.card(5), f.card(3, 9),
                                "*SET_NODE_LIST_GENERATE_INCREMENT_COLLECT", f.card(6), f.card(1, 24, 2),
                                "*SET_PART_LIST", f.card(7), f.card(3), "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE", f.card(5, 7, 2, 2),
                                f.card("0.2"), f.card("1.0"), "*END"])
    rc, keep, _ = analyze(d, "c.k")
    check("C 범위 두 정의 — 앞은 1 ~ 2 · 뒤는 3 ~ 9(정의된 것만 3)", any("SET_PART_GENERATE_COLLECT 5: 2 entries (범위 1-2" in k for k in keep)
          and any("SET_PART_GENERATE_COLLECT 5: 1 entries (범위 3-9" in k for k in keep), keep)
    check("C 증분 범위 — 1 ~ 24 하나 걸러 12", any("SET_NODE_GENERATE_INCREMENT_COLLECT 6: 12 entries (범위 1-24/2" in k for k in keep), keep)
    check("C 접촉 면은 두 정의를 합친 1 · 2 · 3", any(k.startswith("Slave:  SET_PART 5") and "[1, 2, 3]" in k for k in keep), keep)


def sec_d(d):
    print("[D LONG 덱을 고치는 길]")
    for name in ("long", "plus"):
        f = Form(name)
        other = 20 if name == "long" else 10   # 새로 덧붙는 카드의 폭 — 덱 폭
        write(d, "d.k", f.mesh() + set_block(f) + contact_block(f) + ["*END"])
        write(d, "d1.yaml", ["model: d.k", "output: d1.k", "contacts:", "  - action: create", "    type: automatic_surface_to_surface",
                             "    slave: { pids: [1, 2] }", "    master: { pids: [3] }", "    friction: 0.25", "    title: NEW"])
        rc, out = run(d, "contact", "d1.yaml")
        sets = [cell(c[1][0] if "_TITLE" not in c[0] else c[1][1], 0, f.cw if c[0].endswith(f.suf) and f.suf else other)
                for c in cards(os.path.join(d, "d1.k"), "*SET_")] if rc == 0 else []
        cid = [cell(c[1][0], 0, f.cw if c[0].endswith("+") else other) for c in cards(os.path.join(d, "d1.k"), "*CONTACT_") if "_ID" in c[0]] if rc == 0 else []
        check("D %-4s create — 새 세트 13 · 14 · 새 CID 42(덱의 12 · 41 위)" % name, rc == 0 and sets[-2:] == ["13", "14"] and cid == ["41", "42"], (sets, cid, out[-300:]))

        write(d, "d2.yaml", ["model: d.k", "output: d2.k", "contacts:", "  - action: modify", "    contact_index: 0", "    friction: 0.5", "    vdc: 20",
                             "    sfsb: 0.7", "    mpr: 1", "  - action: modify", "    contact_index: 1", "    soft: 1", "    depth: 5", "    igap: 2"])
        rc, out = run(d, "contact", "d2.yaml")
        cs = cards(os.path.join(d, "d2.k"), "*CONTACT_") if rc == 0 else [("", [""] * 5)] * 2
        c1, c2, c3 = cs[0][1][1], cs[0][1][2], cs[0][1][3]
        check("D %-4s modify — FS 0.5 · FD 0.125 그대로 · VDC 20 · SFSB 0.7 · MPR 1 이 제 칸에" % name,
              rc == 0 and [num(c2, 0), num(c2, 1), num(c2, 4), num(c3, 1)] == [0.5, 0.125, 20.0, 0.7]
              and [cell(c1, k) for k in (0, 1, 2, 3, 7)] == ["7", "8", "2", "2", "1"], (c1, c2, c3))
        ca = cs[1][1][3:]
        check("D %-4s modify 선택 카드 — Card A · B · C 가 20 칸(SOFT 1 · DEPTH 5 · IGAP 2)" % name,
              len(ca) == 3 and cell(ca[0], 0) == "1" and cell(ca[0], 5) == "5" and cell(ca[2], 0) == "2", ca)
        rc, keep, _ = analyze(d, "d2.k")
        check("D %-4s 되읽기 — FS 0.5 FD 0.125 · Card A DEPTH=5" % name,
              any(k.startswith("FS=0.5  FD=0.125") for k in keep) and any("DEPTH=5" in k for k in keep), keep)

        write(d, "d3.yaml", ["model: d.k", "output: d3.k", "contacts:", "  - action: convert", "    contact_index: 0", "    slave_to: segment", "    master_to: segment"])
        rc, out = run(d, "contact", "d3.yaml")
        c1 = cards(os.path.join(d, "d3.k"), "*CONTACT_")[0][1][1] if rc == 0 else ""
        check("D %-4s convert — SSID 13 · MSID 14 · SSTYP 0 · MSTYP 0" % name, [cell(c1, k) for k in range(4)] == ["13", "14", "0", "0"], (c1, out[-300:]))

        write(d, "d4.yaml", ["model: d.k", "output: d4.k", "optimize: rubber", "pids: [3]"])
        rc, out = run(d, "optimize", "d4.yaml")
        ca = cards(os.path.join(d, "d4.k"), "*CONTACT_")[0][1][4] if rc == 0 else ""
        check("D %-4s optimize — Card A 의 SOFT 0 · SBOPT 2 · SOFSCL 0.1 그대로(세트로 건 접촉)" % name,
              [num(ca, 0), num(ca, 1), num(ca, 4)] == [0, 0.1, 2], (ca, out[-300:]))

        pid = ["*CONTACT_TIED_SURFACE_TO_SURFACE" + f.suf, f.card(1, 2, 3, 3), f.card("0.3"), f.card("1.0", "1.0")]
        write(d, "d5.k", f.mesh() + pid + ["*END"])
        write(d, "d5.yaml", ["base_model: d5.k", "output: d5o", "operations:", "  - type: contact", "    actions:", "      - action: detect", "        scope: all",
                             "        contact_type: tied", "        skip_existing: tied", "        auto_create: true"])
        rc, out = run(d, "assemble", "d5.yaml")
        n = len(cards(os.path.join(d, "d5o.k"), "*CONTACT_")) if rc == 0 else -1
        check("D %-4s assemble detect skip_existing — 이미 묶인 1-2 는 건너뛰고 2-3 만 더한다" % name, n == 2, (n, out[-500:]))

    f = Form("std")
    L = f.mesh()
    k = L.index("*PART")
    L[k:k + 9] = ["*PART", "", f.g(1, 1, 1), "part2", f.g(2, 1, 1), "", f.g(3, 1, 1)]   # 한 블록에 쌓인 파트 셋 · 빈 제목 둘
    write(d, "d6.k", L + ["*END"])
    write(d, "d6.yaml", ["base_model: d6.k", "output: d6o", "operations:", "  - type: contact", "    actions:", "      - action: detect", "        scope: all",
                         "        contact_type: tied", "        auto_create: true"])
    rc, out = run(d, "assemble", "d6.yaml")
    n = len(cards(os.path.join(d, "d6o.k"), "*CONTACT_")) if rc == 0 else -1
    check("D 표준 덱 · 한 *PART 블록에 쌓인 셋(빈 제목 둘) — assemble detect 가 1-2 · 2-3 을 다 찾는다", n == 2, (n, out[-500:]))


def sec_e(d):
    print("[E 제 *KEYWORD 가 없는 인클루드는 주 덱 폭]")
    f = Form("long")
    write(d, "inc.k", ["*SET_PART_LIST_TITLE", "", f.card(77), f.card(1), "*CONTACT_TIED_SURFACE_TO_SURFACE_ID", f.card(55) + "in include", f.card(1, 2, 3, 3),
                       f.card("0.3"), f.card("1.0", "1.0"), "*END"])
    write(d, "e.k", f.mesh() + ["*INCLUDE", "inc.k", "*END"])
    write(d, "e.yaml", ["model: e.k", "output: eo.k", "contacts:", "  - action: create", "    type: tied_surface_to_surface",
                        "    slave: { pids: [1, 2] }", "    master: { pids: [3] }", "    title: NEW"])
    rc, out = run(d, "contact", "e.yaml")
    s = [cell(c[1][0] if "_TITLE" not in c[0] else c[1][1], 0) for c in cards(os.path.join(d, "eo.k"), "*SET_")] if rc == 0 else []
    c = [cell(c[1][0], 0) for c in cards(os.path.join(d, "eo.k"), "*CONTACT_")] if rc == 0 else []
    check("E contact create — 새 세트 78 · 79 · 새 CID 56", s == ["78", "79"] and c == ["56"], (s, c, out[-300:]))
    write(d, "ea.yaml", ["base_model: e.k", "output: ea", "operations:", "  - type: contact", "    actions:", "      - action: create", "        contact_type: tied",
                         "        slave: { pid: 2 }", "        master: { pid: 3 }", "        title: NEW"])
    rc, out = run(d, "assemble", "ea.yaml")
    c = [cell(c[1][0], 0) for c in cards(os.path.join(d, "ea.k"), "*CONTACT_")] if rc == 0 else []
    check("E assemble contact create — 새 CID 56", c == ["56"], (c, out[-300:]))
    # 제 *KEYWORD 가 있는 인클루드는 그 줄이 정한다 — LONG 주 덱 안의 표준(10 칸) 인클루드. 숫자로 시작하는 접촉 제목이 11 칸부터라, 20 칸으로 읽으면 CID 551
    g = Form("std")
    write(d, "inc.k", ["*KEYWORD", "*SET_PART_LIST_TITLE", "", g.card(77), g.card(1), "*CONTACT_TIED_SURFACE_TO_SURFACE_ID", g.card(55) + "1st tie", g.card(1, 2, 3, 3),
                       g.card("0.3"), g.card("1.0", "1.0"), "*END"])
    rc, out = run(d, "contact", "e.yaml")
    s = [cell(c[1][0] if "_TITLE" not in c[0] else c[1][1], 0) for c in cards(os.path.join(d, "eo.k"), "*SET_")] if rc == 0 else []
    c = [cell(c[1][0], 0) for c in cards(os.path.join(d, "eo.k"), "*CONTACT_")] if rc == 0 else []
    check("E 제 *KEYWORD 가 있는 표준 인클루드(LONG 주 덱) — 새 세트 78 · 79 · 새 CID 56", s == ["78", "79"] and c == ["56"], (s, c, out[-300:]))


def sec_f(d):
    print("[F 큰 범위 세트]")
    n = 300000
    head = ["*KEYWORD", "*NODE"] + ["%8d%16.4f%16.4f%16.4f" % (i, i % 97, i % 89, i * 1e-3) for i in range(1, n + 1)]
    tail = ["*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % v for v in (1, 2, 3, 4, 5, 6, 7, 8)), "*PART", "p", "%10d%10d%10d" % (1, 1, 1)]
    write(d, "f0.k", head + tail + ["*END"])
    write(d, "f1.k", head + tail + ["*SET_NODE_LIST_GENERATE", "%10d" % 5, "%10d%10d%10d%10d" % (10, n, 1, 20), "*END"])
    best = []
    for m in ("f0.k", "f1.k"):
        ts = []
        for _ in range(2):
            t = time.time()
            rc, keep, _ = analyze(d, m)
            ts.append(time.time() - t)
        best.append(min(ts))
    check("F 절점 30 만 · 겹친 범위 둘 — 멤버 30 만(겹침은 한 번)", any("SET_NODE_GENERATE 5: %d entries" % n in k for k in keep), keep)
    check("F 범위 세트가 더하는 시간 2 초 아래(예전 9 초쯤)", best[1] - best[0] < 2.0, best)


def main():
    global BIN
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    BIN = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="ctwidth_")
    try:
        for sec in (sec_a, sec_b, sec_c, sec_d, sec_e, sec_f):
            sec(d)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print()
    if FAILS:
        print("--- 실패 %d건 ---" % len(FAILS))
        for f in FAILS:
            print("  " + f)
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
