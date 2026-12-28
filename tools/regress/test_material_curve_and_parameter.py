#!/usr/bin/env python3
# 재질의 E · PR 이 곡선이나 *PARAMETER 에서 오는 덱에서 틀린 값을 내지 않는지 보는 회귀 시험
"""**재질 값이 카드의 수가 아닐 때** (2026-12-26 · mat-2 · mat-3).

왜 이 시험이 있나 — *MAT_027 의 Card 2 에 곡선(LCID)을 주면 LS-DYNA 는 그것에 맞춘 값을 쓰고 Card 1 의 A · B 를 버린다(Vol_II 2-279 「A and B are ignored if this field is
defined」). 그런데 A · B 로 셈한 E 를 modelmeta 가 내고 초기 응력 다섯 op 이 썼다. PR 이 `&변수` 면 0 으로 읽어 assemble 의 replace 가 nu 0 의 응력을 쓰고 modelmeta 가
nu 0 을 냈다. 모두 rc 0 이고 말이 없었다.

무엇을 보나(★ 는 옛 바이너리에서 빨갛다)
  C-1 ★027 + 곡선 — modelmeta 는 E 를 빼고 [WARN] · decktables 는 null 과 e_not_known. nu · 밀도는 그대로다. 폭 넷 · 제목 · 쌓인 둘째 벌
  C-2 LCID 가 0 이거나 비면 E = 4(A + B)(1 + nu) 그대로다(전단 탄성률 2(A + B) — Vol_II 2-280)
  C-3 ★초기 응력 — squeeze · bend · indent · replace(assemble) · 단독 squeeze · prestress 는 rc 1 · 「LCID 9」 를 말하고 산출이 없다. 단독 prestress 는 셀 수 있는 다른 파트가 있으면
      그 파트만 0 으로 두고 [WARN](고무와 같다)
  V-1 ★PR `&pr1` — modelmeta 의 값이 수로 적은 덱과 같다. *PARAMETER 가 앞 · 뒤 · 쉼표 · 식 · 인클루드에 있어도, 재질이 인클루드에 있어도, 폭 넷
  V-2 ★다섯 op 의 초기 응력이 수로 적은 덱과 같은 줄이다 · E 까지 변수여도
  V-3 ★값이 없거나 갈리는 변수 — 다섯 op 은 rc 1 · 이름을 말하고 산출이 없다. modelmeta 는 nu 를 빼고 [WARN]. decktables 는 null 과 value_not_read. E 는 그대로 낸다
  V-4 ★값이 없는 변수로 적은 RO — decktables 의 ro 는 0 이 아니라 null 과 value_not_read. 값이 있으면 modelmeta 의 질량도 난다(예전엔 null). 값이 0 이면 ro 는 0
  V-5 ★같은 이름을 인클루드가 다른 값으로 정하면(_MUTABLE · _LOCAL 도) 여섯 입구가 rc 1 · neutralaxis 는 그 파트를 빼거나 멈춘다 · modelmeta · decktables · section 은 E 를 내지 않는다. LS-DYNA 의 기본은 먼저 나온
      정의라(Vol_I 36-6 DFLAG 1) 주 덱의 값으로 세면 틀린다. 값이 어디서나 같거나 인클루드에만 있으면 모두 푼다
  V-6 ★다른 이름의 중복 · _LOCAL · 깨진 값은 값이 하나인 이름을 막지 않는다 — 주 덱에 있든 인클루드에 있든 수로 적은 덱과 같다
  L-1 ★027 의 LCID 가 `&변수` 면 그 값으로 가린다 — 0 이면 곡선이 없는 재질 그대로, 9 면 곡선, 값이 없으면 rc 1
  L-2 ★E · nu 를 싣지 않는 재질(003)의 `&변수` 에는 「모르는 것은 내지 않는다」 를 말하지 않는다
  L-3 ★027 의 PR · A · B 와 006(*MAT_VISCOELASTIC)의 BULK · GI 가 글이거나 못 푼 변수면 그 값에서 나오는 E · nu 를 내지 않고 [WARN] · value_not_read. 응력을 쓰는
      입구는 rc 1(2026-12-28 — 027 은 PR `abc` 를 0 으로 읽어 E 2.4 · nu 0 을 냈고, 006 은 말없이 빠졌다)
  L-4 ★006 의 GI 가 0 · 빈 칸 · 음수(곡선 번호)이거나 BULK 가 0 · 빈 칸이면 다 풀린 뒤의 E 가 없다 — modelmeta 는 [WARN] 으로, decktables 는 e_not_known 으로 말하고 밀도는
      낸다. G0 으로 대신하지 않는다. E 가 0 · 빈 칸인 *MAT_ELASTIC · 024 · 020 도 같다(2026-12-28 — modelmeta 는 말이 없었고 decktables 는 「읽지 않는 재질」 이라 했다)
  V-7 ★`&` 없는 식 `<pr*1.0>` · `<0.3>` · E `<2.1e5*1>` 도 값이다 — 여섯 입구와 표 둘이 수로 적은 덱과 같다. 정의가 없는 이름을 쓴 식은 rc 1
  N-1 ★단독 prestress 의 콘솔에 nan 이나 지어낸 E 0 이 없다 · section 의 JSON 은 모르는 E 가 null 이고 [WARN] 이 파트를 댄다
  K-1 ★cclip — PR 만 모르면 카드의 E 로 짓고(판 두께가 수로 적은 덱과 같다) PR 의 기본값을 말한다. E 를 모를 때만 재질 기본값이다

usage: test_material_curve_and_parameter.py <KooRemapper 바이너리>
"""
import json
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_results_on_removed_elements as T  # noqa: E402 — 그 시험의 덱 · 단계 글
from elem_decks import FMTS, Case, Grid, deck, rows  # noqa: E402

A, B, NU = 0.5, 0.1, 0.49
E027 = 4 * (A + B) * (1 + NU)
CURVE = ["*DEFINE_CURVE", ("c", 9)] + ["%20s%20s" % p for p in ((-0.1, -30), (0, 0), (0.1, 30))]


def cube(mats, fmt="표준"):
    """파트 둘(재질 1 · 2)의 육면체 두 개"""
    g = Grid()
    els = rows(1, 1, g.hexa(0, 0, 0)) + rows(2, 2, g.hexa(5, 0, 0))
    return deck(["*PART", "p1", ("c", 1, 1, 1), "*PART", "p2", ("c", 2, 1, 2), "*SECTION_SOLID", ("c", 1, 1)] + list(mats) + ["*ELEMENT_SOLID"] + els, g, fmt)


def rubber(mid, lcid):
    return [("c", mid, "1.1e-9", NU, A, B), ("c", "1.0", "1.0", "1.0", lcid)]


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    c = Case(sys.argv[1], "matval")

    def meta(name):
        c.put("mm.yaml", "model: %s\noutput: mm\n" % name)
        p = c.path("mm_modelmeta.json")
        if os.path.exists(p):
            os.remove(p)
        rc, log = c.run("modelmeta", "mm.yaml")
        js = json.load(open(p, encoding="utf-8")) if rc == 0 else {"parts": []}
        return {q["material"]["mid"]: q["material"]["kfile"] for q in js["parts"]}, [l for l in log.splitlines() if "[WARN]" in l and "모르는 것은 내지 않는다" in l]

    def table(name):
        c.put("dt.yaml", "model: %s\noutput: dt\n" % name)
        rc, log = c.run("decktables", "dt.yaml")
        js = json.load(open(c.path("dt_decktables.json"), encoding="utf-8")) if rc == 0 else {"materials": []}
        rowsof = js.get("materials") or js["tables"]["materials"]
        return {r["mid"]: (r["e"], r["pr"], r["values_reason"]) for r in rowsof}

    near = lambda x, y: x is not None and abs(x - y) <= 1e-5 * abs(y)

    print("[C 곡선으로 준 고무]")
    bad = []
    for fmt in FMTS:
        for title in (False, True):
            for stacked in (False, True):
                key = "*MAT_027" + ("_TITLE" if title else "")
                one, two = (["gum"] if title else []) + rubber(1, 0), (["gum2"] if title else []) + rubber(2, 9)
                c.put("c.k", cube([key] + one + ([] if stacked else [key]) + two + (CURVE if fmt != "쉼표" else ["*DEFINE_CURVE", ("c", 9), "-0.1,-30", "0,0", "0.1,30"]), fmt))
                m, w = meta("c.k")
                t = table("c.k")
                ok = near(m.get(1, {}).get("E"), E027) and "E" not in m.get(2, {"E": 0}) and near(m[2].get("nu"), NU) and near(m[2].get("rho"), 1.1e-9)
                if not (ok and len(w) == 1 and "MID 2(" in w[0] and "MID 1(" not in w[0] and t.get(2) == (None, NU, "e_not_known") and near(t[1][0], E027) and t[1][2] is None):
                    bad.append((fmt, title, stacked, m, w, t))
    c.check("C-1 ★곡선이 있는 재질 2 는 E 가 없고 말한다 · 곡선이 없는 재질 1 은 E %.3f 그대로(폭 넷 · 제목 · 쌓인 벌)" % E027, not bad, bad[:1])
    bad = []
    for lcid in (0, "", "0.0"):
        c.put("c.k", cube(["*MAT_MOONEY-RIVLIN_RUBBER"] + rubber(1, lcid) + ["*MAT_ELASTIC", ("c", 2, "7.85e-9", 1000, 0.3)]))
        m, w = meta("c.k")
        if not near(m.get(1, {}).get("E"), E027) or w:
            bad.append((lcid, m, w))
    c.check("C-2 LCID 가 0 이거나 비면 예전 E 그대로 · 말이 없다", not bad, bad[:2])

    # 응력을 쓰는 입구 여섯 — 덱 · 변형 덱 · 상세 평판
    base = T.deck({1: ((0, 0, 0), (4, 4, 2), 1.0), 2: ((20, 0, 0), (2, 2, 2), 1.0)})
    m1 = "*MAT_ELASTIC\n" + T.g(1, 7.85e-9, 2.1e5, 0.3) + "\n"
    assert base.count(m1) == 1
    c.put("flat.k", T.deck({1: ((0, 0, 0), (8, 4, 2), 1.0)}).replace(m1, ""))
    c.put("bent.k", T.deck({}, plate=1))
    c.put("q.yaml", "parts:\n  - pid: 1\n    eps_x: 0.1\n    eps_z: -0.2\n")
    ops = {k: T.STRESS[k] for k in ("squeeze", "bend", "indent")}
    ops["replace"] = (T.REMOVE["replace"] % 1).replace("prestress: false", "prestress: true")

    def stretch(text):
        out, on = [], False
        for l in text.split("\n"):
            if l[:1] == "*":
                on = l == "*NODE"
            elif on and l.strip():
                l = l[:8] + "%16.8f" % (float(l[8:24]) * 1.01) + l[24:]
            out.append(l)
        return "\n".join(out)

    def stresses(text):
        """입구마다 (rc, 글, 초기 응력 줄, 남은 산출)"""
        c.put("s.k", text)
        c.put("def.k", stretch(text))
        out = {}
        for name, args, files in [("assemble " + k, None, ["o.k", "o.dynain"]) for k in ops] + [("단독 squeeze", ["squeeze", "s.k", "q.yaml", "q"], ["q.k", "q.dynain"]),
                                                                                             ("단독 prestress", ["prestress", "s.k", "def.k", "p.dynain"], ["p.dynain", "p.k", "p.csv"])]:
            for f in files:
                if os.path.exists(c.path(f)):
                    os.remove(c.path(f))
            if args is None:
                c.put("o.yaml", "base_model: s.k\noutput: o\noperations:\n" + ops[name.split()[1]])
                args = ["assemble", "o.yaml"]
            rc, log = c.run(*args)
            made, got, on = [f for f in files if os.path.exists(c.path(f))], [], False
            for f in made:
                for l in open(c.path(f), errors="replace"):
                    if l[:1] == "*":
                        on = l.startswith("*INITIAL_STRESS")
                    elif on and l[:1] != "$":
                        got.append(l.rstrip())
            out[name] = (rc, log, got, made)
        return out

    mat = lambda e, pr: "*MAT_ELASTIC\n" + T.g(1, 7.85e-9, e, pr) + "\n"
    ref = stresses(base)
    c.check("수로 적은 덱은 여섯 입구가 다 응력을 쓴다", all(r[0] == 0 and r[2] for r in ref.values()), {k: (r[0], len(r[2])) for k, r in ref.items()})
    gum = "*MAT_027\n" + T.g(1, 1.1e-9, NU, A, B) + "\n" + T.g(1.0, 1.0, 1.0, 9) + "\n*DEFINE_CURVE\n" + T.g(9) + "\n" + "".join("%20s%20s\n" % p for p in ((-0.1, -30), (0, 0), (0.1, 30)))
    got = stresses(base.replace(m1, gum))
    single = got.pop("단독 prestress")
    bad = [(k, r[0], r[3], r[1][-300:]) for k, r in got.items() if r[0] != 1 or r[3] or "LCID 9" not in r[1]]
    c.check("C-3 ★곡선으로 준 고무 — 다섯 입구가 rc 1 · LCID 를 말한다 · 산출 없음", not bad, bad[:2])
    c.check("C-3 ★단독 prestress — 셀 수 있는 파트 2 만 세고 파트 1 은 0 이라고 말한다", single[0] == 0 and any("[WARN]" in l and "PID 1: MID 1(" in l for l in single[1].splitlines()),
            (single[0], single[1][-600:]))

    print("[V 변수로 준 PR]")
    want = {1: (2.1e5, 0.3), 2: (1000.0, 0.3)}
    P = ["*PARAMETER", "R PR1          0.3"]
    steel = lambda pr, e="2.1e5": ["*MAT_ELASTIC", ("c", 1, "7.85e-9", e, pr)]
    two = ["*MAT_ELASTIC", ("c", 2, "7.85e-9", 1000, 0.3)]
    wide = ["*PARAMETER +", "%-20s%20s" % ("R PR1", "0.3")]
    decks = {"앞": cube(P + steel("&pr1") + two), "뒤": cube(steel("&PR1") + two + P), "쉼표": cube(["*PARAMETER", "R PR1,0.3"] + steel("&pr1") + two),
             "식": cube(["*PARAMETER", "R HALF        0.15", "*PARAMETER_EXPRESSION", "R PR1     half*2"] + steel("&pr1") + two),
             "인클루드의 *PARAMETER": cube(["*INCLUDE", "par.k"] + steel("&pr1") + two), "인클루드의 재질": cube(P + ["*INCLUDE", "mat.k"] + two),
             "긴 꼴의 *PARAMETER": cube(wide + steel("&pr1") + two), "쌓인 벌": cube(P + steel("&pr1") + two[1:]), "E 도 변수": cube(P + ["R E1         2.1E+05"] + steel("&pr1", "&e1") + two)}
    for fmt in ("I10", "LONG", "쉼표"):
        decks[fmt] = cube((["*PARAMETER", "%-20s%20s" % ("R PR1", "0.3")] if fmt == "LONG" else P) + steel("&pr1") + two, fmt)
    c.put("par.k", "*KEYWORD\n" + "\n".join(P) + "\n*END\n")
    c.put("mat.k", "*KEYWORD\n*MAT_ELASTIC\n" + T.g(1, 7.85e-9, 2.1e5, "&pr1") + "\n*END\n")
    bad = []
    for tag, text in decks.items():
        c.put("v.k", text)
        m, w = meta("v.k")
        t = table("v.k")
        if any(not near(m.get(k, {}).get("E"), e) or not near(m[k].get("nu"), v) or t.get(k, (0, 0))[:2] != (e, v) for k, (e, v) in want.items()) or w:
            bad.append((tag, m, w, t))
    c.check("V-1 ★modelmeta · decktables 의 E · nu 가 수로 적은 덱과 같다(%d 꼴)" % len(decks), not bad, bad[:2])
    bad = []
    par = "*PARAMETER\n%-10s%10s%-10s%10s\n" % ("R PR1", "0.3", "R E1", "2.1E+05")
    c.put("par2.k", "*KEYWORD\n" + par + "*END\n")
    for tag, text in (("PR", par + mat(2.1e5, "&pr1")), ("E 도", par + mat("&e1", "&pr1")), ("인클루드의 *PARAMETER", "*INCLUDE\npar2.k\n" + mat(2.1e5, "&pr1")), ("017", par + "*MAT_ORIENTED_CRACK\n" + T.g(1, 7.85e-9, 2.1e5, "&pr1") + "\n\n")):
        for name, r in stresses(base.replace(m1, text)).items():
            if r[0] != 0 or r[2] != ref[name][2]:
                bad.append((tag, name, r[0], len(r[2]), r[2][:2], ref[name][2][:2], r[1][-200:]))
    c.check("V-2 ★여섯 입구의 초기 응력 줄이 수로 적은 덱과 같다(PR · E 도 · 인클루드의 *PARAMETER · *MAT_ORIENTED_CRACK)", not bad, bad[:2])
    bad = []
    for tag, head in (("정의 없음", ""), ("값이 둘", "*PARAMETER\nR PR1          0.3\n*PARAMETER\nR PR1          0.4\n"), ("_LOCAL", "*PARAMETER_LOCAL\nR PR1          0.3\n")):
        text = base.replace(m1, head + mat(2.1e5, "&pr1"))
        for name, r in stresses(text).items():
            if r[0] != 1 or r[3] or "&pr1" not in r[1]:
                bad.append((tag, name, r[0], r[3], r[1][-300:]))
        m, w = meta("s.k")
        t = table("s.k")
        if "nu" in m.get(1, {"nu": 0}) or not near(m[1].get("E"), 2.1e5) or len(w) != 1 or "MID 1(" not in w[0] or t.get(1) != (2.1e5, None, "value_not_read"):
            bad.append((tag, "modelmeta · decktables", m, w, t))
    c.check("V-3 ★값이 없거나 갈리면 여섯 입구가 rc 1 · 이름을 말한다 · 산출 없음 — modelmeta · decktables 는 nu 를 내지 않는다", not bad, bad[:2])
    got = []
    for ro, head in (("&dens", []), ("&dens", ["*PARAMETER", "R DENS     7.85E-9"]), (0, []), ("", []), ("&dens", ["*PARAMETER", "R DENS         0.0"])):
        c.put("v.k", cube(head + ["*MAT_ELASTIC", ("c", 1, ro, "2.1e5", 0.3)] + two))
        table("v.k")
        js = json.load(open(c.path("dt_decktables.json"), encoding="utf-8"))
        meta("v.k")
        got.append([(r["ro"], r["values_reason"]) for r in js.get("materials") or js["tables"]["materials"] if r["mid"] == 1] + [json.load(open(c.path("mm_modelmeta.json"), encoding="utf-8"))["parts"][0]["mass"]])
    c.check("V-4 ★RO — 값 없는 변수는 null · 값 있는 변수는 그 값과 질량(한 변 1 의 육면체) · 0 과 빈 칸과 값이 0 인 변수는 0",
            got == [[(None, "value_not_read"), None], [(7.85e-9, None), 7.85e-9]] + [[(0, None), None]] * 3, got)

    def section():
        """(rc, 파트의 E, [WARN] 줄)"""
        c.put("sec.yaml", "model: s.k\noutput: sec\naxis: z\n")
        if os.path.exists(c.path("sec_section.json")):
            os.remove(c.path("sec_section.json"))
        rc, log = c.run("section", "sec.yaml")
        js = json.load(open(c.path("sec_section.json"), encoding="utf-8")) if rc == 0 else {"parts": []}
        return rc, {q["pid"]: q["E"] for q in js["parts"]}, [l for l in log.splitlines() if "[WARN]" in l and "E 를 읽지 못한" in l]

    def axisE():
        """neutralaxis 표의 파트 1 줄 E"""
        rc, log = c.run("neutralaxis", "s.k", "--axis", "z")
        return rc, [float(l.split()[4]) for l in log.splitlines() if l.split()[:1] == ["1"] and len(l.split()) == 6], log

    e1 = mat("&e1", 0.3)
    P2 = lambda *kv, kw="*PARAMETER": kw + "\n" + "".join("%-10s%10s\n" % x for x in kv)
    inc = lambda *blocks: c.put("i.k", "*KEYWORD\n" + "".join(blocks) + "*END\n")
    I, bad = "*INCLUDE\ni.k\n", []
    for tag, other in (("먼저 7.0E+04", P2(("R E1", "7.0E+04"))), ("_MUTABLE 7.0E+04", P2(("R E1", "7.0E+04"), kw="*PARAMETER_MUTABLE")), ("_LOCAL 7.0E+04", P2(("R E1", "7.0E+04"), kw="*PARAMETER_LOCAL"))):
        inc(other)
        for name, r in stresses(base.replace(m1, I + P2(("R E1", "2.1E+05")) + e1)).items():
            if r[0] != 1 or r[3] or "&e1" not in r[1]:
                bad.append((tag, name, r[0], r[3], r[2][:2], r[1][-300:]))
        rc, got, log = axisE()
        m, w = meta("s.k")
        s, t = section(), table("s.k")
        if got or "PID 1: MID 1 의 E 를 못 읽었다" not in log or "E" in m.get(1, {"E": 0}) or len(w) != 1 or s[1].get(1, 0) is not None or len(s[2]) != 1 or t.get(1, (0,))[0] is not None:
            bad.append((tag, "neutralaxis · modelmeta · section · decktables", rc, got, m, w, s, t.get(1)))
        c.put("s.k", T.deck({1: ((0, 0, 0), (4, 4, 2), 1.0)}).replace(m1, I + P2(("R E1", "2.1E+05")) + e1))   # 파트가 하나뿐인 덱
        rc, log = c.run("squeeze", "s.k", "q.yaml", "q")
        rc2 = axisE()[0]
        if rc != 1 or rc2 != 1 or "&e1" not in log:
            bad.append((tag, "파트가 하나", rc, rc2, log[-300:]))
    c.check("V-5 ★인클루드가 같은 이름을 다른 값으로 정하면 여섯 입구는 rc 1 · 이름을 말한다 · neutralaxis 는 그 파트를 빼거나 멈춘다 · modelmeta · decktables · section 은 E 를 내지 않는다", not bad, bad[:2])

    bad = []
    whole = (("둘 다 같은 값", (P2(("R E1", "2.1E+05")),), P2(("R E1", "210000.0"))), ("인클루드에만", (P2(("R E1", "2.1E+05")),), ""),
             ("인클루드의 다른 이름이 갈린다", (P2(("R T", "1.0")), P2(("R T", "2.0"))), P2(("R E1", "2.1E+05"))),
             ("인클루드의 다른 이름이 _LOCAL", (P2(("R T", "1.0"), kw="*PARAMETER_LOCAL"),), P2(("R E1", "2.1E+05"))),
             ("주 덱의 다른 이름이 갈린다", ("*TITLE\nx\n",), P2(("R E1", "2.1E+05"), ("R T", "1.0")) + P2(("R T", "2.0"))),
             ("주 덱의 다른 이름이 _LOCAL", ("*TITLE\nx\n",), P2(("R T", "1.0"), kw="*PARAMETER_LOCAL") + P2(("R E1", "2.1E+05"))),
             ("주 덱의 다른 이름의 값이 글자", ("*TITLE\nx\n",), P2(("R E1", "2.1E+05"), ("R T", "abc"))))
    for tag, blocks, head in whole:
        inc(*blocks)
        for name, r in stresses(base.replace(m1, I + head + e1)).items():
            if r[0] != 0 or r[2] != ref[name][2]:
                bad.append((tag, name, r[0], len(r[2]), r[2][:2], r[1][-200:]))
        rc, got, log = axisE()
        m, w = meta("s.k")
        s, t = section(), table("s.k")
        if (rc, got) != (0, [2.1e5]) or m.get(1, {}).get("E") != 2.1e5 or w or s[1].get(1) != 2.1e5 or s[2] or t.get(1) != (2.1e5, 0.3, None):
            bad.append((tag, "neutralaxis · modelmeta · section · decktables", rc, got, m, w, s, t.get(1), log[-200:]))
    c.check("V-6 ★값이 어디서나 하나면 푼다 — 다른 이름의 중복 · _LOCAL · 깨진 값이 막지 않는다(%d 꼴 · 여섯 입구와 표 넷이 수로 적은 덱과 같다)" % len(whole), not bad, bad[:2])

    print("[L 곡선 번호가 변수]")
    gumv = lambda lc, head: head + "*MAT_027\n" + T.g(1, 1.1e-9, NU, A, B) + "\n" + T.g(1.0, 1.0, 1.0, lc) + "\n"
    plain = stresses(base.replace(m1, gumv(0, "")))
    bad = [("수 0", k, r[0], r[1][-200:]) for k, r in plain.items() if r[0] != 0 or not r[2]]
    for name, r in stresses(base.replace(m1, gumv("&lc", P2(("I LC", "0"))))).items():
        if r[0] != 0 or r[2] != plain[name][2]:
            bad.append(("&lc = 0", name, r[0], r[1][-200:]))
    m, w = meta("s.k")
    t = table("s.k")
    if not near(m.get(1, {}).get("E"), E027) or w or not near(t[1][0], E027) or t[1][2] is not None:
        bad.append(("&lc = 0", "modelmeta · decktables", m, w, t))
    for tag, head, says in (("&lc = 9", P2(("I LC", "9")), "LCID 9"), ("값이 없다", "", "&lc")):
        got = stresses(base.replace(m1, gumv("&lc", head)))
        got.pop("단독 prestress")
        bad += [(tag, k, r[0], r[3], r[1][-300:]) for k, r in got.items() if r[0] != 1 or r[3] or says not in r[1]]
        m, w = meta("s.k")
        t = table("s.k")
        if "E" in m.get(1, {"E": 0}) or len(w) != 1 or t[1][0] is not None:
            bad.append((tag, "modelmeta · decktables", m, w, t))
    c.check("L-1 ★*MAT_027 의 LCID 가 변수면 그 값으로 가린다(0 · 9 · 값 없음)", not bad, bad[:2])
    c.put("v.k", cube(["*PARAMETER", "R SY         250.0", "*MAT_PLASTIC_KINEMATIC", ("c", 1, "7.85e-9", "2.1e5", 0.3, "&sy"), ("c", 0, 0, 0)] + two))
    m, w = meta("v.k")
    c.check("L-2 ★003 의 항복 응력이 변수라고 E · nu 를 모른다고 말하지 않는다", not w and near(m.get(2, {}).get("E"), 1000.0), (m, w))

    print("[L-3 글로 적은 칸]")
    bad = []
    mooney = lambda pr="0.49", a="0.5", b="0.1": ["*MAT_027", ("c", 1, "1.1e-9", pr, a, b), ("c", "1.0", "1.0", "1.0", 0)]
    visco = lambda k="1000", gi="20": ["*MAT_VISCOELASTIC", ("c", 1, "1.1e-9", k, 50, gi, 0.1)]
    bulk, gi = 1000.0, 20.0
    e006, n006 = 9 * bulk * gi / (3 * bulk + gi), (3 * bulk - 2 * gi) / (2 * (3 * bulk + gi))
    for tag, m1c, e, nu in (("027", mooney(), E027, 0.49), ("027 PR 빈 칸", mooney(""), 2.4, 0.0), ("027 PR 글", mooney("abc"), None, None), ("027 PR 글이 섞인 수", mooney("0.4x"), None, None),
                            ("027 A 글", mooney(a="abc"), None, 0.49), ("027 B 글", mooney(b="x"), None, 0.49), ("006", visco(), e006, n006), ("006 BULK &k", visco("&k"), None, None),
                            ("006 GI &g", visco(gi="&g"), None, None), ("006 BULK 글", visco("abc"), None, None), ("006 BULK 글이 섞인 수", visco("1000x"), None, None),
                            ("006 BULK &k 의 값", visco("&k") + ["*PARAMETER", "R        k     1000."], e006, n006)):
        c.put("v.k", cube(m1c + two))
        m, w = meta("v.k")
        t = table("v.k").get(1, (0, 0, 0))
        got = (m.get(1, {}).get("E"), m.get(1, {}).get("nu"))
        ok = all((x is None and y is None) or (x is not None and y is not None and abs(x - y) <= 1e-4 * max(1.0, abs(y))) for x, y in zip(got + t[:2], (e, nu) * 2))
        if not ok or len(w) != (e is None) or (nu is None and t[2] != "value_not_read"):
            bad.append((tag, got, w, t))
    c.check("L-3 ★027 · 006 의 글 · 못 푼 변수 — 모르는 E · nu 는 내지 않고 말한다. 빈 칸은 0 그대로", not bad, bad[:3])
    bad = []
    for tag, text in (("027 PR 글", "*MAT_027\n" + T.g(1, 1.1e-9, "abc", A, B) + "\n" + T.g(1.0, 1.0, 1.0, 0) + "\n"), ("006 BULK &k", "*MAT_VISCOELASTIC\n" + T.g(1, 1.1e-9, "&k", 50, 20, 0.1) + "\n")):
        got = stresses(base.replace(m1, text))
        got.pop("단독 prestress")                       # 셀 수 있는 파트 2 만 센다(C-3)
        bad += [(tag, k, r[0], r[3], r[1][-300:]) for k, r in got.items() if r[0] != 1 or r[3]]
    c.check("L-3 ★응력을 쓰는 다섯 입구는 rc 1 · 산출 없음", not bad, bad[:2])

    print("[L-4 읽었는데 E 가 나오지 않는 칸]")
    def reason(name):
        table(name)
        js = json.load(open(c.path("dt_decktables.json"), encoding="utf-8"))
        r = [x for x in (js.get("materials") or js["tables"]["materials"]) if x["mid"] == 1][0]
        return r["ro"], r["e"], r["pr"], r["values_reason"]
    bad = []
    short = ["*MAT_VISCOELASTIC", ("c", 1, "1.1e-9", 1000, 50)]
    stiff = lambda e, kw="*MAT_ELASTIC": [kw, ("c", 1, "1.1e-9", e, 0.3)]
    for tag, m1c, pr, why in (("006 GI 0", visco(gi="0"), None, "e_not_known"), ("006 GI 0.0", visco(gi="0.0"), None, "e_not_known"), ("006 GI 빈 칸", visco(gi=""), None, "e_not_known"),
                              ("006 G0 에서 끝난 줄", short, None, "e_not_known"), ("006 GI 음수", visco(gi="-5"), None, "e_not_known"), ("006 BULK 0", visco("0"), None, "e_not_known"),
                              ("006 BULK 빈 칸", visco(""), None, "e_not_known"), ("006 GI &z 의 값 0", visco(gi="&z") + ["*PARAMETER", "R z,0."], None, "e_not_known"),
                              ("006 GI 글", visco(gi="abc"), None, "value_not_read"), ("번호 이름", ["*MAT_006"] + visco(gi="0")[1:], None, "e_not_known"),
                              ("001 E 0", stiff("0"), 0.3, "e_not_known"), ("001 E 빈 칸", stiff(""), 0.3, "e_not_known"), ("001 E 글", stiff("abc"), 0.3, "value_not_read"),
                              ("020 E 0", stiff("0", "*MAT_RIGID") + [("c", 0), ("c", 0)], 0.3, "e_not_known"), ("024 E 빈 칸", stiff("", "*MAT_024"), 0.3, "e_not_known")):
        for fmt in FMTS:
            c.put("v.k", cube(m1c + two, fmt))
            m, w = meta("v.k")
            r, one = reason("v.k"), m.get(1, {})
            if "E" in one or "nu" in one or not near(one.get("rho"), 1.1e-9) or len(w) != 1 or "MID 1(" not in w[0] or "MID 2(" in w[0] or not near(r[0], 1.1e-9) or r[1:] != (None, pr, why):
                bad.append((tag, fmt, one, [x[:120] for x in w], r))
    c.check("L-4 ★E 가 나오지 않는 카드 열다섯 · 폭 넷 — 지어내지 않고 modelmeta · decktables 가 말한다", not bad, bad[:3])
    bad = []
    for tag, m1c in (("003", ["*MAT_PLASTIC_KINEMATIC", ("c", 1, "1.1e-9", "2.1e5", 0.3), ("c", 0, 0, 0)]), ("009", ["*MAT_NULL", ("c", 1, "1.1e-9")])):
        c.put("v.k", cube(m1c + two))
        m, w = meta("v.k")
        if w or reason("v.k")[3] != "keyword_not_read":
            bad.append((tag, w, reason("v.k")))
    c.check("L-4 칸을 읽지 않는 재질은 예전대로 — 말이 없고 keyword_not_read", not bad, bad)

    print("[V-7 & 없는 식]")
    bad = []
    for tag, text in (("<pr1*1.0>", par + mat(2.1e5, "<pr1*1.0>")), ("<0.3>", mat(2.1e5, "<0.3>")), ("E <2.1e5*1>", mat("<2.1e5*1>", 0.3)), ("003", par + "*MAT_ORIENTED_CRACK\n" + T.g(1, 7.85e-9, 2.1e5, "<pr1*1>") + "\n\n")):
        for name, r in stresses(base.replace(m1, text)).items():
            if r[0] != 0 or r[2] != ref[name][2]:
                bad.append((tag, name, r[0], len(r[2]), r[1][-200:]))
    for tag, m1c in (("<pr1*1.0>", P + steel("<pr1*1.0>")), ("<0.3>", steel("<0.3>")), ("E", steel(0.3, "<2.1e5*1>"))):
        c.put("v.k", cube(m1c + two))
        m, w = meta("v.k")
        t = table("v.k")
        if any(not near(m.get(k, {}).get("E"), e) or not near(m[k].get("nu"), v) or t.get(k, (0, 0))[:2] != (e, v) for k, (e, v) in want.items()) or w:
            bad.append((tag, m, w, t))
    c.check("V-7 ★고정폭 칸의 `<식>` 은 그 값이다 — 여섯 입구 · modelmeta · decktables", not bad, bad[:2])
    bad = [(k, r[0], r[3], r[1][-300:]) for k, r in stresses(base.replace(m1, mat(2.1e5, "<none*1>"))).items() if r[0] != 1 or r[3] or "<none*1>" not in r[1]]
    c.check("V-7 정의가 없는 이름을 쓴 식은 rc 1 · 식을 말한다", not bad, bad[:2])

    print("[N 모르는 값을 수로 적지 않는다]")
    c.put("s.k", base.replace(m1, mat(1000.0, "&zz")))
    c.put("def.k", stretch(open(c.path("s.k")).read()))
    rc, log = c.run("prestress", "--E", "1000", "--nu", "0.3", "s.k", "def.k", "p.dynain")
    c.put("s.k", base.replace(m1, gum))
    c.put("def.k", stretch(open(c.path("s.k")).read()))
    rc2, log2 = c.run("prestress", "--E", "1000", "--nu", "0.3", "s.k", "def.k", "p.dynain")
    line = lambda text: [l for l in text.splitlines() if "Material 1:" in l]
    s = section()
    c.check("N-1 ★단독 prestress 의 콘솔은 모르는 PR 과 E 를 모른다고 적는다(nan · 0 이 아니라)", rc == rc2 == 0 and "=nan" not in (log + log2).lower() and "E=1.0000e+03" in line(log)[0] and "nu=모름" in line(log)[0]
            and "E=모름" in line(log2)[0] and "nu=0.4900" in line(log2)[0], (rc, rc2, line(log), line(log2)))
    c.check("N-1 ★section — 곡선으로 준 고무의 E 는 null 이고 [WARN] 이 PID 1 을 댄다", s[0] == 0 and s[1].get(1, 0) is None and len(s[2]) == 1 and "PID 1)" in s[2][0], s)

    print("[K cclip]")
    g = Grid()
    els = [q for i in range(18) for q in rows(i + 1, 2, g.hexa(0.5 * (i % 6), 0.5 * (i // 6), 0, 0.5, 0.5, 0.5))]
    c.put("cc.yaml", "model: cc.k\noutput: cco\nmode: analytic\nattach: none\nstress_output: embed\ncalibration:\n  point: {deflection: 0.15, force: 1.2}\n  tolerance: 0.05\nclips:\n  - pid: 2\n    overtravel: 0.15\n")

    def clip(e, pr, head=()):
        """(rc, 새 재질 카드의 E · PR, 판 두께, [WARN] 의 재질 줄)"""
        c.put("cc.k", deck(["*PART", "CCLIP_ANT_01", ("c", 2, 2, 2), "*SECTION_SOLID", ("c", 2, 1)] + list(head) + ["*MAT_ELASTIC", ("c", 2, "8.36e-9", e, pr), "*ELEMENT_SOLID"] + els, g))
        rc, log = c.run("cclip", "cc.yaml")
        L = [l for l in open(c.path("cco.k"), encoding="utf-8", errors="replace").read().splitlines() if l[:1] != "$"]
        i, k = [next(j for j, l in enumerate(L) if l.startswith(w)) for w in ("*MAT_ELASTIC", "*SECTION_SHELL")]
        card = L[i + 1 + ("_TITLE" in L[i])]
        return rc, (float(card[20:30]), float(card[30:40])), float(L[k + 2 + ("_TITLE" in L[k])][:10]), [l for l in log.splitlines() if "[WARN]" in l and ("PR" in l or "BeCu" in l)]

    want, bad = clip("200000.0", 0.3), []
    if want[:2] != (0, (200000.0, 0.3)) or want[3]:
        bad.append(("수", want))
    c.put("i.k", "*KEYWORD\n" + P2(("R PR", "0.25")) + "*END\n")
    for tag, got, nu, says in (("정의 없음", clip("200000.0", "&pr"), 0.3, "0.3"), ("값이 갈림", clip("200000.0", "&pr", ["*PARAMETER", "R PR           0.3", "R PR           0.4"]), 0.3, "0.3"), ("PR 0.6", clip("200000.0", 0.6), 0.3, "0.6"),
                               ("인클루드의 정의", clip("200000.0", "&pr", ["*INCLUDE", "i.k"]), 0.25, None), ("음수", clip("200000.0", -0.3), -0.3, None)):
        if got[:3] != (0, (200000.0, nu), want[2]) or (says is None) != (not got[3]) or (says and (says not in got[3][0] or "BeCu" in got[3][0] or "200000" not in got[3][0])):
            bad.append((tag, got, want))
    got = clip("&ee", 0.3)
    if got[0] != 0 or got[1][0] == 200000.0 or len(got[3]) != 1 or "BeCu" not in got[3][0]:
        bad.append(("E 를 모른다", got))
    c.check("K-1 ★PR 만 모르면 카드의 E 200000 으로 짓고 판 두께가 수로 적은 덱과 같다 · 쓴 PR 을 말한다", not bad, bad[:2])
    return c.done()


if __name__ == "__main__":
    sys.exit(main())
