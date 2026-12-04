#!/usr/bin/env python3
# battery 적층 phase 2 의 부풂 초기 변형률이 양극 · 음극 파트의 실제 요소를 그 꼴의 키워드로 가리키는지 보는 회귀 시험
"""battery 적층 phase 2 — *INITIAL_STRAIN_* (2026-12-04 · 리뷰 4).

왜 이 시험이 있나.

  phase 2(부풂 swelling)는 양극(Cathode) · 음극(Anode) 요소마다 변형률 ε_z = −CTE · SOC 를 *INITIAL_STRAIN_SOLID 로 썼다. 요소 번호는
  메시가 「주머니 셸 → 단위 셀마다 Al 셸 · 양극 솔리드 · 분리막 셸 · 음극 솔리드 · Cu 셸」 차례로 매긴다고 짐작해 셈했는데, tier −1
  의 전극은 *ELEMENT_TSHELL 이고 차례도 달라 5148 개 카드가 셸 1529 · 두께 셸 1045 번호를 가리켰다(솔리드 0 — rc 0).
  이제 지은 덱에서 양극 · 음극 파트의 요소를 꼴째 모아 꼴마다 그 키워드(Vol_I §28)를 쓴다 — 솔리드 *INITIAL_STRAIN_SOLID ·
  셸 *INITIAL_STRAIN_SHELL(안 · 바깥 적분점 T = −1 · +1) · 두께 셸 *INITIAL_STRAIN_TSHELL(안 층 · 바깥 층).

무엇을 보나 — battery stacked · tier −1 · phase 2 · mode dent 를 전극 꼴 셋으로(기본 = 두께 셸 · solid_electrode · all_shell).
  B-1 ★카드가 가리키는 요소 번호 집합 == 덱의 양극 · 음극 파트(제목 Cathode_* · Anode_*) 요소 번호 집합
  B-2 ★카드 키워드가 그 요소의 꼴과 맞는다(*ELEMENT_TSHELL ↔ *INITIAL_STRAIN_TSHELL · SOLID ↔ SOLID · SHELL ↔ SHELL)
  B-3 변형률 줄 — 꼴마다 줄 수(솔리드 1 · 셸 2(T −1 · +1) · 두께 셸 2) · ε_z 가 −CTE·SOC(음수) · 나머지 0

usage: test_battery_swell_strain_types.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []


def check(name, cond, detail=""):
    print("  %-90s %s" % (name, "OK" if cond else "FAIL"))
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail)[:400]))
    return cond


def parse(path):
    """요소 {번호: (키워드, PID)} · 파트 {PID: 제목} · 카드 [(키워드, EID, [변형률 줄])]."""
    lines = open(path, errors="replace").read().split("\n")
    elems, parts, cards = {}, {}, []
    kw, i = None, 0
    while i < len(lines):
        l = lines[i]
        if l.startswith("*"):
            kw = l.strip().split()[0].upper()
            if kw == "*PART":
                j = i + 1
                while lines[j].startswith("$"):
                    j += 1
                title = lines[j].strip()
                j += 1
                while lines[j].startswith("$"):
                    j += 1
                parts[int(lines[j][0:10])] = title
            i += 1
            continue
        if l.startswith("$") or not l.strip() or kw is None:
            i += 1
            continue
        if kw.startswith("*ELEMENT_"):
            elems[int(l[0:8])] = (kw, int(l[8:16]))
        elif kw.startswith("*INITIAL_STRAIN_"):
            eid = int(l[0:10])
            rows = []
            j = i + 1
            while j < len(lines) and not lines[j].startswith("*"):
                if lines[j].strip() and not lines[j].startswith("$"):
                    rows.append([float(lines[j][k:k + 10]) for k in range(0, len(lines[j].rstrip()), 10)])
                j += 1
            cards.append((kw, eid, rows))
            i = j
            continue
        i += 1
    return elems, parts, cards


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="bswell_")
    try:
        for tag, extra, kind in (("기본(두께 셸)", "", "TSHELL"), ("solid_electrode", "solid_electrode: true\n", "SOLID"),
                                 ("all_shell", "all_shell: true\n", "SHELL")):
            print("[%s]" % tag)
            d = os.path.join(root, re.sub(r"\W", "_", tag))
            os.makedirs(d)
            with open(os.path.join(d, "c.yaml"), "w") as f:
                f.write("output: d\nmodel_type: stacked\ntier: -1\nphase: 2\nmode: dent\n" + extra)
            p = subprocess.run([binary, "battery", "c.yaml"], cwd=d, capture_output=True, text=True, timeout=600, errors="replace")
            decks = [x for x in os.listdir(d) if x.endswith(".k")]
            if not check("%s — rc 0 · 덱 하나" % tag, p.returncode == 0 and len(decks) == 1, (p.returncode, decks, p.stdout[-300:])):
                continue
            elems, parts, cards = parse(os.path.join(d, decks[0]))
            elec = {e for e, (k, pid) in elems.items() if parts.get(pid, "").startswith(("Cathode_", "Anode_"))}
            ids = {eid for _k, eid, _r in cards}
            check("★B-1 카드 %d 개가 양극 · 음극 요소 %d 개와 같은 집합(짐작한 번호 아님)" % (len(cards), len(elec)),
                  len(elec) > 0 and ids == elec and len(cards) == len(ids),
                  (len(ids - elec), len(elec - ids), sorted(ids - elec)[:5]))
            bad = [(k, eid, elems.get(eid, ("없음",))[0]) for k, eid, _r in cards
                   if elems.get(eid, ("",))[0] != "*ELEMENT_" + kind or k != "*INITIAL_STRAIN_" + kind]
            check("★B-2 카드가 모두 *INITIAL_STRAIN_%s · 가리키는 요소가 모두 *ELEMENT_%s" % (kind, kind), not bad, bad[:5])
            want_rows = {"SOLID": 1, "SHELL": 2, "TSHELL": 2}[kind]
            badr = [(eid, r) for _k, eid, r in cards
                    if len(r) != want_rows or any(not (row[2] < 0 and row[0] == row[1] == row[3] == row[4] == row[5] == 0) for row in r)
                    or (kind == "SHELL" and [row[6] for row in r] != [-1.0, 1.0])]
            check("B-3 변형률 줄 %d 장 · ε_z < 0 · 나머지 0%s" % (want_rows, " · T = −1 · +1" if kind == "SHELL" else ""), not badr, badr[:3])
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL — %d 항 실패 / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f)
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
