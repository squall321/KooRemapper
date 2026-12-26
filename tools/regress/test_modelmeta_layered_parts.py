#!/usr/bin/env python3
# modelmeta 가 층 파트(*PART_COMPOSITE)의 제목 · 두께 · 질량과 재질 카드의 밀도 칸을 읽는지 손 계산과 견주는 회귀 시험
"""modelmeta 의 층 파트와 재질 밀도 (2026-12-24).

왜 이 시험이 있나.

  부품 앱(방열 시트 · 무선충전 시트)이 돌려준 덱은 시트를 *PART_COMPOSITE 로 적는다. 리더의 파트 표는 이 카드를 읽지 않아 modelmeta 의
  제목 · 두께 · 질량이 비었고, 덱 비교가 그 파트를 「이름 없는 파트」 로만 보였다. 밀도도 리더가 물성을 읽는 재질 몇 가지에서만 알아
  나머지 재질의 파트는 질량이 비었다 — 구조 재질은 Card 1 의 둘째 칸이 RO 다(Vol II).

무엇을 보나.
  A. 층 파트 셸 — 제목 · 두께(층의 합) · 질량(넓이 × Σ 두께 × 밀도) · 두 층 한 줄 · _LONG · OPTCARD · _CONTACT · 콤마 · LONG=Y · 인클루드
  B. 요소가 제 두께를 가지면 층을 그 비로 늘인다(Vol_I *PART_COMPOSITE) · 0 칸은 층의 합
  C. 두께 셸(_TSHELL) — 부피 × 층 두께로 평균한 밀도
  D. 못 세면 null + 까닭 — 층 재질이 없다 · 밀도 칸이 없는 재질 · 층이 없다
  E. 리더가 물성을 읽지 않는 재질의 밀도(제목 붙은 것 · 쌓인 것 · 코히시브의 ROFLG) · 스프링의 강성을 밀도로 읽지 않는다
  F. 접촉 · 층 없는 파트의 값은 예전 그대로 · 접촉의 선택 카드 G 에 적은 SHLOFF(2026-12-26) — 0 이면 칸이 없고, 수로 읽지 못하거나 선택 카드의 자리를 모르면 null
  G. 넓이당 비구조 질량(MAREA — *SECTION_SHELL 의 여섯째 칸 · *PART_COMPOSITE 의 다섯째 칸)을 더한다 · *MAT_ADD_COHESIVE 의 ROFLG 1 은 넓이당 밀도라 세지 않는다(2026-12-26)
  H. PR 칸 앞에서 끝난 재질 줄의 E · PR(기본값 0) · 한 키워드 아래 쌓인 재질마다 제 카드(2026-12-26)

usage: test_modelmeta_layered_parts.py <KooRemapper 바이너리>
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile

BIN = ""
FAILS = []


def check(name, ok, detail=""):
    print("  %-96s %s" % (name, "OK" if ok else "FAIL"))
    if not ok:
        FAILS.append("%s   %s" % (name, detail))


def card(*v, w=10):
    return "".join(("%%%ds" % w) % x for x in v)


def shell_mesh(kw="*ELEMENT_SHELL", thick=None, w=8, rw=16):
    """2 × 1 사각 하나(파트 1)."""
    ints = lambda *v: "".join(("%%%ds" % w) % x for x in v)
    L = ["*NODE"] + [ints(i) + "".join(("%%%d.3f" % rw) % c for c in p) for i, p in
                     enumerate([(0, 0, 0), (2, 0, 0), (2, 1, 0), (0, 1, 0)], 1)]
    L += [kw, ints(1, 1, 1, 2, 3, 4)]
    if thick:
        L.append("".join(("%%%ds" % rw) % t for t in thick))
    return L


def hex_mesh(kw="*ELEMENT_SOLID", h=0.5):
    """2 × 1 × h 육면체 하나(파트 1)."""
    pts = [(x, y, z) for z in (0, h) for x, y in ((0, 0), (2, 0), (2, 1), (0, 1))]
    return (["*NODE"] + ["%8d%16.3f%16.3f%16.3f" % ((i,) + p) for i, p in enumerate(pts, 1)]
            + [kw, "".join("%8d" % x for x in (1, 1, 1, 2, 3, 4, 5, 6, 7, 8))])


def run(blocks, extra=None, head="*KEYWORD"):
    d = tempfile.mkdtemp(prefix="mml_")
    try:
        open(os.path.join(d, "m.k"), "w", encoding="utf-8").write("\n".join([head] + blocks + ["*END", ""]))
        for n, t in (extra or {}).items():
            open(os.path.join(d, n), "w", encoding="utf-8").write("\n".join(t + [""]))
        open(os.path.join(d, "c.yaml"), "w").write("model: m.k\ndetect: false\n")
        p = subprocess.run([BIN, "modelmeta", "c.yaml"], cwd=d, capture_output=True, text=True, timeout=300)
        j = glob.glob(os.path.join(d, "*_modelmeta.json"))
        out = json.load(open(j[0], encoding="utf-8")) if p.returncode == 0 and j else {}
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return (out.get("parts") or [{}])[0], out


def want(name, got, mass, basis, t=None, title=None):
    p = got[0]
    ok = p.get("mass") is not None and abs(p["mass"] - mass) <= 1e-6 * abs(mass) and p.get("mass_basis") == basis
    ok = ok and (t is None or (p.get("thickness") is not None and abs(p["thickness"] - t) < 1e-9))
    ok = ok and (title is None or p.get("title") == title)
    check("%s — 질량 %g · %s" % (name, mass, basis), ok,
          {k: p.get(k) for k in ("title", "thickness", "thickness_reason", "mass", "mass_basis", "mass_reason")})


def none(name, got, words):
    p = got[0]
    check(name, p != {} and p.get("mass") is None and all(w in (p.get("mass_reason") or "") for w in words),
          {k: p.get(k) for k in ("mass", "mass_reason")})


EL = lambda mid, ro: ["*MAT_ELASTIC", card(mid, ro, "1000.0", "0.3")]
MATS = EL(11, "2.0") + EL(12, "4.0")
AREA = "area*sum(t_ply*rho_ply)"
# 층 셋 — 0.1 × 2 + 0.3 × 4 + 0.1 × 2 = 1.6 · 두께 0.5 · 넓이 2 → 3.2
PLIES = [card(11, "0.1", "0.0", 0, 12, "0.3", "0.0", 0), card(11, "0.1", "0.0", 0)]


def comp(kw="*PART_COMPOSITE", plies=PLIES, opt=(), contact=(), title="graphite sheet"):
    return [kw, title] + list(opt) + [card(1, 16)] + list(contact) + list(plies)


def main():
    global BIN
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    BIN = os.path.abspath(sys.argv[1])

    print("A. 층 파트 셸")
    want("두 층 한 줄 · 홀수 층", run(shell_mesh() + comp() + MATS), 3.2, AREA, 0.5, "graphite sheet")
    want("빈 층 칸(MID 0) 은 층이 아니다", run(shell_mesh() + comp(plies=PLIES[:1] + [card(11, "0.1", "0.0", 0, 0, "9.0")]) + MATS), 3.2, AREA, 0.5)
    lng = [card(11, "0.1", "0.0", 0, 501, "1.0"), card(12, "0.3", "0.0", 0, 502, "1.0"), card(11, "0.1", "0.0", 0, 503, "1.0")]
    want("_LONG(층마다 한 줄 — PLYID 를 층으로 읽지 않는다)", run(shell_mesh() + comp("*PART_COMPOSITE_LONG", lng) + MATS), 3.2, AREA, 0.5)
    for name, opt in (("칸 왼쪽", "OPTCARD   " + card(103)), ("칸 오른쪽", card("OPTCARD", 103))):
        g = run(shell_mesh() + comp(opt=[opt]) + MATS)
        want("OPTCARD 줄(%s)" % name, g, 3.2, AREA, 0.5)
        rec = [r for r in (g[1].get("modeling_recipe") or {}).get("parts", []) if r.get("pid") == 1]
        check("  레시피도 그 파트를 층 파트로 읽는다", len(rec) == 1 and rec[0].get("title") == "graphite sheet", rec)
    want("_CONTACT 줄을 층으로 읽지 않는다", run(shell_mesh() + comp("*PART_COMPOSITE_CONTACT", contact=[card("12", "0.2", "0.0", "0.0")]) + MATS), 3.2, AREA, 0.5)
    want("콤마 줄", run(shell_mesh() + ["*PART_COMPOSITE", "g", "1,16", "11,0.1,0.0,0,12,0.3,0.0,0", "11,0.1"] + MATS), 3.2, AREA, 0.5)
    want("주석이 낀 블록 · 빈 제목", run(shell_mesh() + ["*PART_COMPOSITE", "$ note", "", "$#     pid    elform", card(1, 16), "$ ply"] + PLIES + MATS), 3.2, AREA, 0.5, "")
    c20 = lambda *v: card(*v, w=20)
    want("LONG=Y 덱", run(shell_mesh(w=20, rw=20) + ["*PART_COMPOSITE", "g", c20(1, 16), c20(11, "0.1", "0.0", 0, 12, "0.3", "0.0", 0), c20(11, "0.1")]
                         + ["*MAT_ELASTIC", c20(11, "2.0", "1000.0", "0.3"), "*MAT_ELASTIC", c20(12, "4.0", "1000.0", "0.3")],
                         head="*KEYWORD LONG=Y"), 3.2, AREA, 0.5)
    want("인클루드 안의 층 파트", run(shell_mesh() + ["*INCLUDE", "sheet.k"], {"sheet.k": ["*KEYWORD"] + comp() + MATS + ["*END"]}), 3.2, AREA, 0.5, "graphite sheet")

    print("B. 요소가 제 두께를 가진 층 파트 — 층을 그 비로 늘인다")
    want("두께 1.0(층의 합의 두 배)", run(shell_mesh("*ELEMENT_SHELL_THICKNESS", ("1.0",) * 4) + comp() + MATS), 6.4, "area*t_elem*rho", 0.5)
    want("두께 칸 0 은 층의 합", run(shell_mesh("*ELEMENT_SHELL_THICKNESS", ("0.0",) * 4) + comp() + MATS), 3.2, "area*t_elem*rho", 0.5)

    print("C. 두께 셸")
    # 부피 1 × 평균 밀도 1.6 / 0.5 = 3.2
    g = run(hex_mesh("*ELEMENT_TSHELL") + comp("*PART_COMPOSITE_TSHELL") + MATS)
    want("부피 × 층 두께로 평균한 밀도", g, 3.2, "volume*mean(rho_ply)", None, "graphite sheet")
    check("두께 셸의 thickness 는 null 그대로", g[0].get("thickness") is None, g[0].get("thickness"))

    print("D. 못 세는 자리")
    none("층 재질이 덱에 없다", run(shell_mesh() + comp() + EL(11, "2.0")), ["MID 12"])
    none("층 재질에 밀도 칸이 없다", run(shell_mesh() + comp() + EL(11, "2.0") + ["*MAT_SPRING_ELASTIC", card(12, "4.0")]), ["MID 12", "밀도 칸이 없다"])
    none("밀도 칸이 변수(&)", run(shell_mesh() + comp() + EL(11, "2.0") + ["*MAT_VISCOPLASTIC_MIXED_HARDENING", card(12, "&ro", "1.0")]), ["MID 12", "RO"])
    none("층이 없다", run(shell_mesh() + comp(plies=[]) + MATS), ["층이 없다"])
    for bad in ("&mcore", "CORE"):
        g = run(shell_mesh() + comp(plies=[card(11, "0.1", "0.0", 0, bad, "0.3", "0.0", 0), card(11, "0.1")]) + MATS)
        none("층 재질 번호가 %s — 그 층을 빼고 세지 않는다" % bad, g, ["층 재질 번호를 읽지 못했다"])
        check("  두께는 그 층까지 센다", g[0].get("thickness") is not None and abs(g[0]["thickness"] - 0.5) < 1e-9, g[0].get("thickness"))
    lng = [card(11, "0.1", "0.0", 0, 501, "1.0"), card(77, "0.0", "0.0", 0, 502, "1.0"), card(12, "0.3", "0.0", 0, 503, "1.0"), card(11, "0.1", "0.0", 0, 504, "1.0")]
    want("두께 0 인 층(빠진 층)의 재질은 몰라도 된다", run(shell_mesh() + comp("*PART_COMPOSITE_LONG", lng) + MATS), 3.2, AREA, 0.5)
    want("MID -1 인 층은 빠진 층이다", run(shell_mesh() + comp(plies=PLIES + [card(-1, "0.0", "0.0", 0)]) + MATS), 3.2, AREA, 0.5)
    p = run(shell_mesh() + comp(plies=[card(11, "abc")]) + MATS)[0]
    check("층 두께를 못 읽으면 두께 · 질량이 null 이고 까닭이 있다", p.get("thickness") is None and p.get("mass") is None
          and "층 두께" in (p.get("thickness_reason") or "") and "층 두께" in (p.get("mass_reason") or ""), p)

    print("E. 재질 카드의 밀도 칸")
    part = ["*PART", "block", card(1, 1, 7), "*SECTION_SOLID", card(1, 1)]
    vol = "volume*rho"
    for kw in ("*MAT_ORTHOTROPIC_ELASTIC", "*MAT_002", "*MAT_JOHNSON_COOK", "*MAT_OGDEN_RUBBER", "*MAT_SPOTWELD", "*MAT_FABRIC"):
        want(kw, run(hex_mesh() + part + [kw, card(7, "3.0", "1000.0", "0.3")] + [card("0.0")] * 4), 3.0, vol)
    g = run(hex_mesh() + part + ["*MAT_ORTHOTROPIC_ELASTIC_TITLE", "gasket", card(7, "3.0", "1.0"), card("0.0"), card("0.0"), card("0.0")])
    want("_TITLE 재질", g, 3.0, vol)
    check("material.kfile 에 rho 가 있고 E 는 없다", (g[0].get("material") or {}).get("kfile", {}).get("rho") == 3.0
          and "E" not in g[0]["material"]["kfile"], g[0].get("material"))
    coh = lambda flag: ["*MAT_COHESIVE_ELASTIC", card(7, "3.0", flag, 1, "1.0", "1.0")]
    want("코히시브 ROFLG 0 — 부피당", run(hex_mesh() + part + coh(0)), 3.0, vol)
    none("코히시브 ROFLG 1 — 넓이당이라 부피를 곱하지 않는다", run(hex_mesh() + part + coh(1)), ["넓이당"])
    none("열 재질의 TRO 를 밀도로 읽지 않는다", run(hex_mesh() + part + ["*MAT_THERMAL_ISOTROPIC", card(7, "3.0", 0, "0.0")]), ["MID 7"])
    none("*MAT_ADD_EROSION 의 칸을 밀도로 읽지 않는다", run(hex_mesh() + part + ["*MAT_ADD_EROSION", card(7, "3.0")]), ["MID 7"])

    for kw in ("*MAT_4A_MICROMEC", "*MAT_215", "*MAT_FHWA_SOIL_NEBRASKA", "*MAT_147_N"):   # 둘째 칸이 MMOPT · FCTIM 이다
        none("%s 의 둘째 칸을 밀도로 읽지 않는다" % kw, run(hex_mesh() + part + [kw, card(7, "1.0", "1.0", "1.0")] + [card("0.0")] * 7), ["MID 7", "밀도가 아니다"])
    want("*MAT_147(네브래스카가 아닌 흙)의 RO", run(hex_mesh() + part + ["*MAT_147", card(7, "3.0", "1.0")] + [card("0.0")] * 4), 3.0, vol)
    for kw in ("*MAT_ELASTIC", "*MAT_ORTHOTROPIC_ELASTIC"):
        want("%s — E 없는 지수 7.85-9" % kw, run(hex_mesh() + part + [kw, card(7, "7.85-9", "2.1+5", "0.3")] + [card("0.0")] * (0 if kw.endswith("T_ELASTIC") else 3)), 7.85e-9, vol)

    print("F. 예전 그대로")
    plain = ["*PART", "sheet", card(1, 1, 11), "*SECTION_SHELL", card(1, 2), card("0.5", "0.5", "0.5", "0.5")]
    want("맨 셸", run(shell_mesh() + plain + MATS), 2.0, "area*t*rho", 0.5, "sheet")
    # 모서리 두께 0.5 · 1.0 · 0.5 · 1.0 — 평균 0.75 × 넓이 2 × 2.0
    want("모서리 두께가 다른 섹션 — 평균으로 센다(thickness 는 T1 그대로)", run(shell_mesh() + plain[:-1] + [card("0.5", "1.0", "0.5", "1.0")] + MATS), 3.0, "area*t*rho", 0.5, "sheet")
    want("T2 ~ T4 가 0 이면 T1", run(shell_mesh() + plain[:-1] + [card("0.5", "0.0", "0.0", "0.0")] + MATS), 2.0, "area*t*rho", 0.5, "sheet")
    want("맨 솔리드", run(hex_mesh() + part + EL(7, "3.0")), 3.0, vol, None, "block")
    contact = ["*CONTACT_AUTOMATIC_SINGLE_SURFACE", card(0, 0, 0, 0), card("0.1"), card("0.0")]
    out = run(shell_mesh() + comp() + MATS + contact)[1]
    check("층 파트가 있어도 파트 수 · 접촉이 그대로", out.get("model", {}).get("parts") == 1 and len(out.get("connectivity", {}).get("single_surface") or []) == 1,
          (out.get("model", {}).get("parts"), out.get("connectivity")))

    contact[2] = card("0.35")
    out = run(shell_mesh() + comp() + MATS + contact)[1]
    check("단면 접촉에도 정지 마찰 fs 가 있다", [s.get("fs") for s in out["connectivity"]["single_surface"]] == [0.35], out["connectivity"]["single_surface"])
    contact[2] = card("&fs", "0.1")
    out = run(["*PARAMETER", "R       fs       0.3"] + shell_mesh() + comp() + MATS + contact)[1]
    check("FS 가 &변수면 0 이 아니라 null", [s.get("fs", 9) for s in out["connectivity"]["single_surface"]] == [None], out["connectivity"]["single_surface"])
    # SHLOFF — 선택 카드 G(일곱째)의 둘째 칸. A ~ F 를 다 적어야 G 다
    rows2 = lambda j: (j["connectivity"]["contact_edges"] or []) + (j["connectivity"]["single_surface"] or [])
    two = ["*PART", "other", card(2, 1, 11)]
    def offs(kw, g, head=(), more=(), cards=None, before=("0.0",) * 6, **kv):
        cards = cards or [card(1, 2, 3, 3), card("0.35"), card("1.0")]
        opt = [card(x) for x in before] + ([g] if g is not None else [])
        return [r.get("shloff", "없다") for r in rows2(run(list(head) + shell_mesh() + comp() + MATS + two + [kw] + list(more) + cards + opt, **kv)[1])]
    s2s, g1 = "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE", card("", "1.0")
    for name, got, want2 in (
            ("카드 G 의 SHLOFF 1", offs(s2s, g1), [1]), ("쉼표로 적은 카드 G", offs(s2s, ",1"), [1]), ("0", offs(s2s, card("", "0.0")), ["없다"]), ("빈 카드 G", offs(s2s, ""), ["없다"]),
            ("카드 F 까지만", offs(s2s, None), ["없다"]), ("선택 카드가 없는 접촉", offs(s2s, None, before=()), ["없다"]),
            ("카드 F 의 둘째 칸은 SHLOFF 가 아니다", offs(s2s, None, before=("0.0",) * 5 + (g1,)), ["없다"]),
            ("&변수", offs(s2s, card("", "&off"), head=["*PARAMETER", "R      off       1.0"]), [None]),
            ("번호를 단 접촉", offs(s2s + "_ID", g1, more=[card(7) + "case to glass"]), [1]),
            ("_MPP 접촉", offs(s2s + "_MPP", g1, more=[card(0)]), [1]),
            ("묶는 접촉(Card 4 가 있는 형)", offs("*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_TIEBREAK", g1, cards=[card(1, 2, 3, 3), card("0.35"), card("1.0"), card(2, "10.0", "10.0")]), [1]),
            ("단면 접촉", offs("*CONTACT_AUTOMATIC_SINGLE_SURFACE", g1, cards=[card(0, 0, 0, 0), card("0.35"), card("1.0")]), [1]),
            ("선택 카드의 자리를 모르는 형(_THERMAL_FRICTION)", offs(s2s + "_THERMAL_FRICTION", g1), [None])):
        check("접촉의 shloff — %s" % name, got == want2, got)
    wide = lambda *v: card(*v, w=20)
    long = run(shell_mesh(w=20, rw=20) + ["*PART", "sheet", wide(1, 1, 11), "*PART", "other", wide(2, 1, 11), "*SECTION_SHELL", wide(1, 2), wide("0.5", "0.5", "0.5", "0.5"), "*MAT_ELASTIC", wide(11, "2.0", "1000.0", "0.3"),
                                          s2s, wide(1, 2, 3, 3), wide("0.35"), wide("1.0")] + [wide("0.0")] * 6 + [wide("", "1.0")], head="*KEYWORD LONG=Y")[1]
    check("접촉의 shloff — LONG=Y 덱", [r.get("shloff") for r in rows2(long)] == [1], rows2(long))
    check("이 판이 SHLOFF 를 읽는다고 적는다(예전 메타와 가른다)", long["connectivity"].get("shloff_read") is True, long["connectivity"].get("shloff_read"))
    contact[2] = card("0.35")
    out = run(shell_mesh() + comp() + MATS + contact)[1]
    check("두 번 정의한 파트가 없으면 빈 목록", out["model"].get("duplicate_parts") == [], out["model"])
    more = ["*PART", "again", card(1, 1, 7), "third", card(3, 1, 7), "third again", card(3, 1, 7), "*INCLUDE", "p.k", "*INCLUDE", "p.k"]
    out = run(shell_mesh() + comp() + MATS + more, {"p.k": ["*PART", "five", card(5, 1, 7), "*END", "*PART", "past the end", card(6, 1, 7), "x", card(6, 1, 7)]})[1]
    check("파트 카드 둘 이상이 정의한 PID(층 파트와 맨 파트 · 쌓인 카드 · 한 번만 세는 인클루드 · *END 앞까지)", out["model"].get("duplicate_parts") == [1, 3], out["model"].get("duplicate_parts"))

    # PID 가 &변수인 카드 — 다음 파트의 제목 「       1  plate」 을 PID 1 로 읽지 않는다
    amp = ["*PARAMETER", "I       pp        20", "*PART", "first", card("&pp", 1, 7), "       1  plate", card(30, 1, 7)]
    out = run(shell_mesh() + comp() + MATS + amp)[1]
    check("PID 가 &변수인 파트 다음의 제목을 번호로 읽지 않는다", out["model"].get("duplicate_parts") == [], out["model"].get("duplicate_parts"))

    print("G. 넓이당 비구조 질량 · 넓이당 밀도")
    # 넓이 2 · 두께 0.5 · 밀도 2.0 · MAREA 0.25 → 2 × (0.5 × 2 + 0.25) = 2.5
    sec = lambda m, w=10: ["*PART", "sheet", card(1, 1, 11, w=w), "*SECTION_SHELL", card(1, 2, w=w), card("0.5", "0.5", "0.5", "0.5", "0.0", m, w=w)]
    want("*SECTION_SHELL 의 MAREA", run(shell_mesh() + sec("0.25") + MATS), 2.5, "area*t*rho+area*marea", 0.5, "sheet")
    want("  음수도 적은 대로 더한다", run(shell_mesh() + sec("-0.25") + MATS), 1.5, "area*t*rho+area*marea", 0.5)
    for m in ("0.0", ""):
        want("  MAREA %s — 예전 그대로" % (m or "빈 칸"), run(shell_mesh() + sec(m) + MATS), 2.0, "area*t*rho", 0.5)
    want("  쉼표 줄", run(shell_mesh() + sec("")[:-1] + ["0.5,0.5,0.5,0.5,0.0,0.25"] + MATS), 2.5, "area*t*rho+area*marea", 0.5)
    want("  쌓인 둘째 섹션", run(shell_mesh() + sec("")[:4] + [card(9, 2), card("9.0", "9.0", "9.0", "9.0", "0.0", "9.0")] + sec("0.25")[4:] + MATS), 2.5, "area*t*rho+area*marea", 0.5)
    want("  LONG=Y 덱", run(shell_mesh(w=20, rw=20) + sec("0.25", 20) + ["*MAT_ELASTIC", card(11, "2.0", "1000.0", "0.3", w=20)], head="*KEYWORD LONG=Y"), 2.5, "area*t*rho+area*marea", 0.5)
    want("  제 두께를 가진 요소", run(shell_mesh("*ELEMENT_SHELL_THICKNESS", ("1.0",) * 4) + sec("0.25") + MATS), 4.5, "area*t_elem*rho+area*marea", 0.5)
    none("  MAREA 가 &변수 — 빼고 세지 않는다", run(shell_mesh() + sec("&m") + MATS), ["MAREA"])
    lay = lambda kw, m: [kw, "graphite sheet", card(1, 16, "0.0", "0.0", m)] + PLIES
    want("*PART_COMPOSITE 의 MAREA", run(shell_mesh() + lay("*PART_COMPOSITE", "0.25") + MATS), 3.7, AREA + "+area*marea", 0.5)
    want("두께 셸 층 파트에는 MAREA 칸이 없다", run(hex_mesh("*ELEMENT_TSHELL") + lay("*PART_COMPOSITE_TSHELL", "0.25") + MATS), 3.2, "volume*mean(rho_ply)")
    add = lambda flag, pid=1: ["*MAT_ADD_COHESIVE", card(pid, flag, "1.0")]
    want("*MAT_ADD_COHESIVE ROFLG 0", run(hex_mesh() + part + EL(7, "3.0") + add(0)), 3.0, vol)
    want("  다른 파트의 ROFLG 1", run(hex_mesh() + part + EL(7, "3.0") + add(1, 5)), 3.0, vol)
    none("  ROFLG 1 — 밀도가 넓이당이다", run(hex_mesh() + part + EL(7, "3.0") + add(1)), ["넓이당", "ROFLG"])

    print("H. 짧은 재질 줄 · 쌓인 재질")
    for kw, more in (("*MAT_ELASTIC", 0), ("*MAT_RIGID", 2), ("*MAT_PIECEWISE_LINEAR_PLASTICITY", 3)):
        got = [run(hex_mesh() + part + [kw, l] + [card("0.0")] * more)[0]["material"]["kfile"] for l in (card(7, "3.0", "1000.0", "0.0"), card(7, "3.0", "1000.0"), card(7, "3.0", "1000.0", ""), "7,3.0,1000.0", "7,3.0,1000.,")]
        check("%s — PR 칸 앞에서 끝난 줄도 E 1000 · nu 0(0 을 적은 줄과 같다)" % kw, got[0].get("E") == 1000 and got[0].get("nu") == 0 and all(g == got[0] for g in got), got)
    k = run(hex_mesh() + part + ["*MAT_ELASTIC", card(7, "3.0")])[0]["material"]["kfile"]
    check("E 칸이 없으면 E 를 짓지 않는다", "E" not in k and k.get("rho") == 3, k)
    for name, rows in (("칸에 맞지 않게 적은", ["%15d%10s%10s%10s" % (7, "3.0", "1000.0", "0.25")]), ("빈 줄로 시작하는", ["", card(7, "3.0", "1000.0", "0.25")])):
        k = run(hex_mesh() + part + ["*MAT_ELASTIC"] + rows)[0]["material"]["kfile"]
        check("%s 재질 카드도 예전처럼 키워드와 밀도를 적는다" % name, k.get("keyword") == "*MAT_ELASTIC" and k.get("rho") == 3, k)
    out = run(shell_mesh() + comp() + ["*MAT_ELASTIC_TITLE", "soft", card(11, "2.0", "1000.0", "0.3"), "hard", card(12, "4.0", "2000.0", "0.2")])[1]["model"]["materials"]
    check("한 키워드 아래 쌓인 재질 — 저마다 제목 · 값 · 카드", {i: (m.get("name"), m.get("E"), m.get("cards")) for i, m in out.items()}
          == {"11": ("soft", 1000, ["2,1000,0.3"]), "12": ("hard", 2000, ["4,2000,0.2"])}, out)
    out = run(shell_mesh() + comp() + ["*MAT_VISCOELASTIC", card(11, "2.0", "5.0", "0.5", "0.1", "9.0"), card(12, "4.0", "6.0", "0.6", "0.1", "9.0")])[1]["model"]["materials"]
    check("  리더가 값을 읽지 않는 재질도", {i: m.get("cards") for i, m in out.items()} == {"11": ["2,5,0.5,0.1,9"], "12": ["4,6,0.6,0.1,9"]}, out)

    print("재질 표와 층 표 — 덱 비교가 견준다")
    tilt = [card(11, "0.1", "45.0", 0, 12, "0.3", "-45.0", 0), card(11, "0.1", "&b", 0)]
    ortho = ["*MAT_ORTHOTROPIC_ELASTIC_TITLE", "sheet", "$ note", card(12, "4.0", "1.5e3", "2.0E+03"), "", card("0.10", "", "7.73300-4"), card("", "0.0")]
    p, out = run(shell_mesh() + comp(plies=tilt) + EL(11, "2.0") + ortho + EL(99, "7.0"))
    check("층마다 [MID, 두께, 각] — 못 읽는 각은 null", p.get("layers") == [[11, 0.1, 45], [12, 0.3, -45], [11, 0.1, None]], p.get("layers"))
    mats = out["model"].get("materials", {})
    check("쓰는 재질만 · 카드의 모든 칸(빈 줄은 빈 카드 · 뒤의 0 은 뺀다)", set(mats) == {"11", "12"} and mats["12"].get("cards") == ["4,1500,2000", "", "0.1,0,0.0007733"]
          and mats["12"].get("name") == "sheet" and mats["12"].get("rho") == 4 and mats["11"].get("cards") == ["2,1000,0.3"], mats)
    c20 = lambda *f: "".join(str(x).rjust(20) for x in f)
    wide = run(shell_mesh(w=20, rw=20) + ["*PART_COMPOSITE", "g", c20(1, 16), c20(11, "0.1")] + ["*MAT_ELASTIC", c20(11, "2.000000E+00", "1.0E+3", "0.300")], head="*KEYWORD LONG=Y")[1]
    comma = run(shell_mesh() + comp(plies=[card(11, "0.1")]) + ["*MAT_ELASTIC", "11,2.0,1000.,.3"])[1]
    check("적는 꼴이 달라도(LONG=Y · 콤마) 같은 값이면 같은 글", wide["model"]["materials"]["11"]["cards"] == comma["model"]["materials"]["11"]["cards"] == ["2,1000,0.3"], (wide["model"], comma["model"]))
    out = run(shell_mesh() + ["*PART", "plain", card(1, 7, 11), "*SECTION_SHELL", card(7, 16), card("0.5", "0.5", "0.5", "0.5")] + EL(11, "2.0"))
    check("층이 없는 파트에는 layers 가 없고 재질 표는 있다", "layers" not in out[0] and set(out[1]["model"]["materials"]) == {"11"}, out[0])

    print("\n%s" % ("모두 통과" if not FAILS else "실패 %d 건" % len(FAILS)))
    for f in FAILS:
        print("  - " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
