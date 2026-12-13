#!/usr/bin/env python3
# battery 적층 · 권취 phase 2 의 부풂 초기 변형률이 양극 · 음극 파트의 실제 요소를 그 꼴의 키워드로 가리키는지 보는 회귀 시험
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

권취(2026-12-04 · 사용자 결정 「권취도 쓴다」) — battery wound · tier −1 · phase 2 · mode dent 를 넷으로(곧은 권취 기본 = 두께 셸 ·
solid_electrode · all_shell · 나선 wound.flat: false). 권취 전극의 두께 방향은 곧은 구간 ±z · 호는 지름 방향이라 요소마다 다르다.
예전엔 솔리드 전극만 전역 ε_z 로 쓰고(호에서 틀림) 두께 셸 · 셸은 하나도 쓰지 않았다.
  W-1 ★카드 EID 집합 == 덱의 Wound_Cathode · Wound_Anode 요소 집합 · W-2 ★키워드가 요소 꼴과 맞는다
  W-3 ★변형률 텐서(꼴마다 줄 수 — 줄마다 같다)가 ε_t · d dᵀ 이다 — d 는 시험이 덱 절점으로 따로 잰 두께 방향(솔리드 · 두께 셸 N1-N4 면
      중심 → N5-N8 면 중심 · 셸 (N3 − N1) × (N4 − N2)), ε_t = 대각합 < 0 · 양극 하나 · 음극 하나의 값(소수 여섯 자리 반올림 안)
  W-4 호 요소가 있다 — d 가 z 에서 30° 넘게 기운 카드가 있어 W-3 이 돌린 텐서를 잰다(전역 ε_z 만 쓰는 변이를 잡는다)
  ★솔버로 못 쟀다(라이선스 만료) — *INITIAL_STRAIN_* 은 후처리용(Vol_I §28)이라 변형을 몰지 않는다

모드 처리(2026-12-04 · 사용자 결정 「적층과 맞춘다」) — 권취 부풂이 켜지는 조건을 적층과 같게. phase 2 는 초기 변형률만, 그 밖의
mode: swell 은 열팽창만(둘 중 하나). 예전 권취는 「phase 2 이거나 swell」 이면 초기 변형률을, mode: swell 이면 열팽창도 써서 phase 1 swell
덱에 초기 변형률이 · phase 2 swell 덱에 열팽창이 겹쳐 실렸다.
  M-1 ★(phase 1 · swell) · (phase 2 · swell) · (phase 2 · dent) 마다 권취 덱의 카드 묶음(*INITIAL_STRAIN_* 있나 · *MAT_ADD_THERMAL_EXPANSION
      있나)이 적층 덱과 같다 · 적층은 phase 2 → 변형률만 · phase 1 swell → 열팽창만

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


def parse_wound(path):
    """요소 {번호: (키워드, PID, [절점])} · 파트 {PID: 제목} · 절점 {번호: (x, y, z)} · 카드 [(키워드, EID, [변형률 줄])]."""
    elems, parts, cards = {}, {}, []
    _e, parts, cards = parse(path)
    nodes = {}
    kw = None
    for l in open(path, errors="replace").read().split("\n"):
        if l.startswith("*"):
            kw = l.strip().split()[0].upper()
            continue
        if l.startswith("$") or not l.strip() or kw is None:
            continue
        if kw == "*NODE":
            nodes[int(l[0:8])] = tuple(float(l[8 + 16 * k:24 + 16 * k]) for k in range(3))
        elif kw.startswith("*ELEMENT_"):
            ns = [int(l[k:k + 8]) for k in range(16, len(l.rstrip()), 8)]
            elems[int(l[0:8])] = (kw, int(l[8:16]), ns)
    return elems, parts, nodes, cards


def thickness_dir(kind, ns, nodes):
    if kind == "SHELL":
        p = [nodes[n] for n in ns[:4]]
        a = [p[2][k] - p[0][k] for k in range(3)]
        b = [p[3][k] - p[1][k] for k in range(3)]
        d = [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
    else:
        d = [sum(nodes[ns[q + 4]][k] - nodes[ns[q]][k] for q in range(4)) / 4.0 for k in range(3)]
    n = sum(x * x for x in d) ** 0.5
    return [x / n for x in d]


def wound_case(binary, root, tag, extra, kind):
    print("[권취 %s]" % tag)
    d = os.path.join(root, "w_" + re.sub(r"\W", "_", tag))
    os.makedirs(d)
    with open(os.path.join(d, "c.yaml"), "w") as f:
        f.write("output: d\nmodel_type: wound\ntier: -1\nphase: 2\nmode: dent\n" + extra)
    p = subprocess.run([binary, "battery", "c.yaml"], cwd=d, capture_output=True, text=True, timeout=600, errors="replace")
    decks = [x for x in os.listdir(d) if x.endswith(".k")]
    if not check("권취 %s — rc 0 · 덱 하나" % tag, p.returncode == 0 and len(decks) == 1, (p.returncode, decks, p.stdout[-300:])):
        return
    elems, parts, nodes, cards = parse_wound(os.path.join(d, decks[0]))
    elec = {e for e, (k, pid, _n) in elems.items() if parts.get(pid, "") in ("Wound_Cathode", "Wound_Anode")}
    ids = {eid for _k, eid, _r in cards}
    check("★W-1 카드 %d 개가 Wound_Cathode · Wound_Anode 요소 %d 개와 같은 집합" % (len(cards), len(elec)),
          len(elec) > 0 and ids == elec and len(cards) == len(ids), (len(ids - elec), len(elec - ids)))
    bad = [(k, eid) for k, eid, _r in cards if elems.get(eid, ("",))[0] != "*ELEMENT_" + kind or k != "*INITIAL_STRAIN_" + kind]
    check("★W-2 카드가 모두 *INITIAL_STRAIN_%s · 요소가 모두 *ELEMENT_%s" % (kind, kind), not bad, bad[:5])
    want_rows = {"SOLID": 1, "SHELL": 2, "TSHELL": 2}[kind]
    badt, tilted, traces = [], 0, {}
    for _k, eid, rows in cards:
        if eid not in elems:
            continue
        _kw, pid, ns = elems[eid]
        if len(rows) != want_rows or any(r[:6] != rows[0][:6] for r in rows) or \
                (kind == "SHELL" and [r[6] for r in rows] != [-1.0, 1.0]):
            badt.append((eid, "줄", rows))
            continue
        e = rows[0][:6]
        tr = e[0] + e[1] + e[2]
        traces.setdefault(pid, set()).add(round(tr, 5))
        dv = thickness_dir(kind, ns, nodes)
        want = [tr * dv[0] * dv[0], tr * dv[1] * dv[1], tr * dv[2] * dv[2], tr * dv[0] * dv[1], tr * dv[1] * dv[2], tr * dv[2] * dv[0]]
        if tr >= 0 or max(abs(a - b) for a, b in zip(e, want)) > 2.5e-6:
            badt.append((eid, [round(x, 6) for x in e], [round(x, 6) for x in want]))
        if abs(dv[2]) < 0.866:
            tilted += 1
    vals = sorted(v for s_ in traces.values() for v in s_)
    check("★W-3 변형률 텐서 = ε_t · d dᵀ(d = 덱 절점으로 잰 두께 방향) · ε_t < 0 · 파트마다 한 값 %s" % vals,
          not badt and len(traces) == 2 and all(len(v) == 1 for v in traces.values()) and len(set(vals)) == 2, badt[:3])
    check("W-4 호 요소(두께 방향이 z 에서 30° 넘게 기운 카드) %d 개 — 돌린 텐서를 잰다" % tilted, tilted > 0, tilted)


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
        for tag, extra, kind in (("곧은 · 두께 셸(기본)", "", "TSHELL"), ("곧은 · solid_electrode", "solid_electrode: true\n", "SOLID"),
                                 ("곧은 · all_shell", "all_shell: true\n", "SHELL"), ("나선 · 두께 셸", "wound:\n  flat: false\n", "TSHELL")):
            wound_case(binary, root, tag, extra, kind)
        print("[모드 처리 — 권취 = 적층]")
        want = {(1, "swell"): (False, True), (2, "swell"): (True, False), (2, "dent"): (True, False)}
        for (ph, mode), exp in want.items():
            got = {}
            for mt in ("stacked", "wound"):
                d = os.path.join(root, "m_%s_%d_%s" % (mt, ph, mode))
                os.makedirs(d)
                with open(os.path.join(d, "c.yaml"), "w") as f:
                    f.write("output: d\nmodel_type: %s\ntier: -1\nphase: %d\nmode: %s\n" % (mt, ph, mode))
                p = subprocess.run([binary, "battery", "c.yaml"], cwd=d, capture_output=True, text=True, timeout=600, errors="replace")
                decks = [x for x in os.listdir(d) if x.endswith(".k")]
                t = open(os.path.join(d, decks[0]), errors="replace").read() if p.returncode == 0 and len(decks) == 1 else ""
                got[mt] = (bool(t), "*INITIAL_STRAIN_" in t, "*MAT_ADD_THERMAL_EXPANSION" in t)
            check("★M-1 phase %d · %-5s — 권취 (변형률 %s · 열팽창 %s) = 적층 (%s · %s) = 기대 (%s · %s)" % (
                  ph, mode, got["wound"][1], got["wound"][2], got["stacked"][1], got["stacked"][2], exp[0], exp[1]),
                  got["wound"][0] and got["stacked"][0] and got["wound"][1:] == got["stacked"][1:] == exp, got)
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
