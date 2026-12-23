#!/usr/bin/env python3
# modelmeta 의 셸 질량이 요소가 제 두께를 가진 셸(*ELEMENT_SHELL_THICKNESS · COMPOSITE)을 그 두께로 세는지 손 계산과 견주는 회귀 시험
"""modelmeta 셸 질량과 요소 두께 (2026-12-22).

왜 이 시험이 있나.

  modelmeta 는 셸 질량을 넓이 × *SECTION_SHELL T1 × 밀도로만 셌다. 요소가 제 두께(*ELEMENT_SHELL_THICKNESS · _BETA · _MCID 의 THIC1-4)를 가지면
  LS-DYNA 는 섹션 두께가 아니라 그 값을 쓴다(Vol_I *ELEMENT_SHELL 주석 6 — 0 · 빈 칸만 섹션 두께). 말뭉치 894 덱 가운데 여섯 덱의 질량이
  달라졌고 가장 큰 것이 2.5 배였다(StepForge 덱 셋 · 성형 뒤 두께를 실은 덱 셋 — 예전엔 rc 0 · 까닭 없음).

무엇을 보나.
  A. 요소마다 코너 두께의 평균 — 사각 · 삼각(THIC1-3) · 0 칸은 섹션 T1 · 콤마 · I10 · LONG · 인클루드
  B. 한 파트에 맨 셸이 섞이면 그 요소만 섹션 T1
  C. 못 세면 null + 까닭 — 못 읽은 칸 · 섹션도 없는 0 칸 · 밀도 없음
  D. COMPOSITE — 층마다 두께 × 그 층 MID 의 밀도
  E. 맨 셸만 든 파트는 예전 그대로(area*t*rho) · `thickness` 칸은 어느 쪽이든 섹션 T1
  F. 굽은(네 절점이 한 평면에 없는) 사각 셸(2026-12-23) — 질량의 넓이는 LS-DYNA 의 것(½ d13×d24 를 네 코너의 법선에 정사영한 값의 평균)이고
     area_ext 는 면 중심 4 분할이다. 둘 다 카드가 어느 절점부터 적혔는지와 무관하다. 예전엔 둘 다 v0-v2 대각으로 나눈 넓이라 같은
     요소가 적는 차례에 따라 1.41421 · 1.36603 으로 갈렸다. 식은 성형 덱 넷의 d3hsp 파트 질량(0.33800937E-03 …)과 여섯 자리가 같다(ELFORM 16)

usage: test_modelmeta_shell_thickness.py <KooRemapper 바이너리>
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
NODES = [(0, 0), (2, 0), (2, 1), (0, 1), (4, 0), (4, 1), (6, 0)]   # 1-2-3-4 넓이 2 · 2-5-6-3 넓이 2 · 5-7-6 넓이 1


def check(name, ok, detail=""):
    print("  %-92s %s" % (name, "OK" if ok else "FAIL"))
    if not ok:
        FAILS.append("%s   %s" % (name, detail))


def deck(blocks, t1="0.5", rho="2.0", fmt="std", mats=(), nodes=None):
    """fmt — std(8 · 16) · i10(10 · 16) · long(20 · 20). blocks 는 (키워드, [(정수 칸들, 실수 칸들 | None)…])."""
    iw, rw, cw = {"std": (8, 16, 10), "i10": (10, 16, 10), "long": (20, 20, 20)}[fmt]
    ints = lambda *v: "".join(("%%%ds" % iw) % x for x in v)
    card = lambda *v: "".join(("%%%ds" % cw) % x for x in v)
    L = [{"std": "*KEYWORD", "i10": "*KEYWORD I10=Y", "long": "*KEYWORD LONG=Y"}[fmt], "*NODE"]
    L += [ints(i + 1) + "".join(("%%%d.4f" % rw) % v for v in p) for i, p in enumerate(nodes or [(x, y, 0.0) for x, y in NODES])]
    for kw, cards in blocks:
        L.append(kw)
        for c, r in cards:
            L.append(ints(*c))
            if isinstance(r, str):
                L.append(r)
            elif r is not None:
                L.append("".join(("%%%ds" % rw) % v for v in r))
    L += ["*PART", "sheet", card(1, 1, 1)]
    if t1 is not None:
        L += ["*SECTION_SHELL", card(1, 2), card(t1, t1, t1, t1)]
    for mid, r in ((1, rho),) + tuple(mats):
        L += ["*MAT_ELASTIC", card(mid, r, "1000.0", "0.3")]
    return "\n".join(L + ["*END", ""])


def meta(files, main="m.k"):
    d = tempfile.mkdtemp(prefix="mmt_")
    try:
        for n, t in files.items():
            open(os.path.join(d, n), "w", encoding="utf-8").write(t)
        open(os.path.join(d, "c.yaml"), "w").write("model: %s\ndetect: false\n" % main)
        p = subprocess.run([BIN, "modelmeta", "c.yaml"], cwd=d, capture_output=True, text=True, timeout=300)
        j = glob.glob(os.path.join(d, "*_modelmeta.json"))
        out = json.load(open(j[0], encoding="utf-8")) if p.returncode == 0 and j else {}
    finally:
        shutil.rmtree(d, ignore_errors=True)
    parts = out.get("parts") or [{}]
    return parts[0], out


def mass(name, text, want, basis="area*t_elem*rho", t=0.5):
    p, _ = meta(text if isinstance(text, dict) else {"m.k": text})
    ok = p.get("mass") is not None and abs(p["mass"] - want) < 1e-5 * want and p.get("mass_basis") == basis and p.get("thickness") == t
    check("%s — 질량 %g · %s" % (name, want, basis), ok, {k: p.get(k) for k in ("mass", "mass_basis", "mass_reason", "thickness")})


def null(name, text, word):
    p, _ = meta({"m.k": text})
    check("%s — null + 「%s」" % (name, word), "mass" in p and p["mass"] is None and p["mass_basis"] is None and word in (p["mass_reason"] or ""),
          {k: p.get(k) for k in ("mass", "mass_basis", "mass_reason")})


def main():
    global BIN
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    BIN = os.path.abspath(sys.argv[1])
    TH = "*ELEMENT_SHELL_THICKNESS"
    q1, q2, tri = (1, 1, 1, 2, 3, 4), (2, 1, 2, 5, 6, 3), (3, 1, 5, 7, 6, 6)

    print("[A 코너 두께의 평균]")
    var = [(TH, [(q1, ("1.0", "2.0", "3.0", "4.0"))])]                       # 평균 2.5 × 넓이 2 × 밀도 2
    for fmt in ("std", "i10", "long"):
        mass("A 사각 · %s" % fmt, deck(var, fmt=fmt), 10.0)
    mass("A 삼각은 THIC1-3 만", deck([(TH, [(tri, ("1.0", "2.0", "3.0", "9.0"))])]), 4.0)
    mass("A 0 · 빈 칸은 섹션 T1(0.5)", deck([(TH, [(q1, ("1.0", "0.0", "", "2.0"))])]), 4.0)
    mass("A 콤마 두께 줄", deck([(TH, [(q1, "1.0,2.0,3.0,4.0")])]), 10.0)
    mass("A _BETA · _MCID", deck([("*ELEMENT_SHELL_BETA", [(q1, ("1.0", "1.0", "1.0", "1.0", "45.0"))]),
                                  ("*ELEMENT_SHELL_MCID", [(q2, ("3.0", "3.0", "3.0", "3.0", "7"))])]), 16.0)
    mass("A 섹션이 없어도 요소 두께가 다 차 있으면 센다", deck(var, t1=None), 10.0, t=None)
    body = deck(var)
    i, j = body.index(TH), body.index("*PART")
    mass("A 인클루드 안의 두께 셸", {"m.k": body[:i] + "*INCLUDE\ne.k\n" + body[j:], "e.k": body[i:j]}, 10.0)

    print("[B 맨 셸이 섞인 파트]")
    mass("B 맨 셸은 섹션 T1", deck([(TH, [(q1, ("1.0", "2.0", "3.0", "4.0"))]), ("*ELEMENT_SHELL", [(q2, None)])]), 12.0)
    mass("B 같은 번호의 뒤 정의가 맨 셸이면 섹션 T1", deck([(TH, [(q1, ("9.0", "9.0", "9.0", "9.0")), (q2, ("1.0", "1.0", "1.0", "1.0"))]),
                                                   ("*ELEMENT_SHELL", [(q1, None)])]), 6.0)

    print("[C 못 세면 null]")
    null("C 못 읽은 칸", deck([(TH, [(q1, ("1.0", "abc", "1.0", "1.0"))])]), "두께 칸(THIC)을 읽지 못했다")
    null("C 섹션도 없는 0 칸", deck([(TH, [(q1, ("1.0", "0.0", "1.0", "1.0"))])], t1=None), "두께를 모른다")
    null("C 밀도 없음", deck(var, rho="0.0"), "재질 밀도를 모른다")

    print("[D COMPOSITE]")
    comp = [("*ELEMENT_SHELL_COMPOSITE", [(q1, "%10d%10.2f%10.1f%10s%10d%10.2f%10.1f" % (1, 0.25, 0.0, "", 2, 0.75, 0.0))])]
    mass("D 층 0.25 × 밀도 2 + 0.75 × 밀도 4", deck(comp, mats=((2, "4.0"),)), 7.0)
    null("D 층 재질의 밀도를 모르면", deck(comp), "층 재질 밀도를 모른다(MID 2)")

    print("[E 맨 셸 파트는 예전 그대로]")
    mass("E 맨 셸", deck([("*ELEMENT_SHELL", [(q1, None), (q2, None)])]), 4.0, basis="area*t*rho")
    _, out = meta({"m.k": deck(var)})
    check("E conventions.mass 가 요소 두께를 말한다", "area*t_elem*rho" in (out.get("conventions") or {}).get("mass", ""), (out.get("conventions") or {}).get("mass"))

    print("[F 굽은 사각 셸]")
    warp = [(0, 0, 0), (1, 0, 0), (1, 1, 1), (0, 1, 0)]                      # 코너마다 1 · 1.5/√2 · 2/√3 · 1.5/√2
    solver = (1 + 2 * 1.5 / 2 ** 0.5 + 2 / 3 ** 0.5) / 4                      # 1.069005
    patch = 1.309017                                                          # 면 중심(0.5, 0.5, 0.25)으로 나눈 네 삼각형
    for start in range(4):
        n = [(k + start) % 4 + 1 for k in range(4)]
        p, _ = meta({"m.k": deck([("*ELEMENT_SHELL", [((1, 1) + tuple(n), None)])], nodes=warp)})
        check("F ★%d 번 절점부터 — 질량 %.6g · area_ext %.6g" % (n[0], solver, patch),
              abs((p.get("mass") or 0) - solver) < 1e-5 and abs((p.get("area_ext") or 0) - patch) < 1e-5, {k: p.get(k) for k in ("mass", "area_ext")})
    mass("F ★요소 두께 셸도 같은 넓이", deck([(TH, [(q1, ("1.0", "1.0", "1.0", "1.0"))])], nodes=warp), 2 * solver)
    mass("F ★COMPOSITE 도 같은 넓이", deck([("*ELEMENT_SHELL_COMPOSITE", [(q1, "%10d%10.2f%10.1f" % (1, 1.0, 0.0))])], nodes=warp), 2 * solver)
    for name, pts, n, a in (("비뚤어진 평면 사각", [(0, 0, 0), (3, 0, 0), (2, 2, 2), (0, 1, 1)], (1, 2, 3, 4), 4 * 2 ** 0.5),
                            ("삼각", [(0, 0, 0), (1, 0, 0), (0, 1, 1)], (1, 2, 3, 3), 2 ** 0.5 / 2),
                            ("두 절점이 한 자리인 사각", [(0, 0, 0), (0, 0, 0), (1, 0, 0), (0, 1, 1)], (1, 2, 3, 4), 2 ** 0.5 / 2)):
        p, _ = meta({"m.k": deck([("*ELEMENT_SHELL", [((1, 1) + n, None)])], nodes=pts)})
        check("F %s — 넓이 %.6g 그대로 · 질량 = 넓이 × 두께 × 밀도" % (name, a), abs((p.get("area_ext") or 0) - a) < 1e-5 and abs((p.get("mass") or 0) - a) < 1e-5,
              {k: p.get(k) for k in ("mass", "area_ext")})
    null("F 절점 차례가 꼬인(나비꼴) 사각은 LS-DYNA 의 넓이가 0 이다", deck([("*ELEMENT_SHELL", [((1, 1, 1, 2, 4, 3), None)])], nodes=[(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]), "셸의 넓이가 0 이다")
    _, out = meta({"m.k": deck([("*ELEMENT_SHELL", [(q1, None)])], nodes=warp)})
    check("F conventions 가 굽은 셸의 넓이를 말한다", all("굽은" in (out.get("conventions") or {}).get(k, "") for k in ("mass", "area_ext")), "")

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
