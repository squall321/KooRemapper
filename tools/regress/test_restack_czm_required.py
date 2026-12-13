#!/usr/bin/env python3
# restack czm · czm_auto 가 쓰는 값(czm_normal · czm_shear · drop_height · 셸 층 점탄성 카드의 Prony 항)이 없거나 못 읽으면 rc 1 로 막는지 단독 · assemble 두 진입에서 재는 회귀 시험
"""restack `interface_contact: czm` · `czm_auto` 의 필요한 값(2026-12-05 · 사용자 결정 J7 (가) · 셋째 조건은 J8 (다) 2026-12-09).

왜 이 시험이 있나.

  카탈로그 · 안내서는 czm · czm_auto 에 czm_normal · czm_shear 가, czm_auto 에 drop_height 가 「필요」 하다고 적었지만 엔진은 아무것도
  검사하지 않았다 — 없으면 접촉 카드(`*CONTACT_TIED_SURFACE_TO_SURFACE_FAILURE`)에 FS · FD 0(실패 식의 분모)과 VC 0 을 종료 코드 0 으로
  썼고, `drop_height: abc` 는 읽기 실패를 삼켜 0 이 되었다. 이제 셸 층마다(층 값이 없으면 op 값) czm_normal · czm_shear 가 0 보다 커야 하고,
  czm_auto 는 drop_height 가 0 보다 큰 수여야 한다 — 아니면 rc 1 · 산출 없음 · 층 번호와 키 이름. 단독 restack 과 assemble restack 이
  같은 자리(ModelAssembler::applyRestack)를 지난다.

  셸 층 카드(J8 (다) · J9 (나)) — czm_auto 에서 셸 층 카드가 점탄성 키워드(`*MAT_GENERAL_VISCOELASTIC` · `*MAT_VISCOELASTIC` ·
  GENERAL 과 같은 꼴로 읽는 `*MAT_VISCOELASTIC_THERMAL` — 번호 이름 `*MAT_076` · `*MAT_006` · `*MAT_175` 도 같은 키워드)인데 Prony 항
  (G_i > 0 · β_i > 0)을 하나도 못 읽으면 rc 1 이다. 점탄성이 아닌 재질의 셸 층은
  예전처럼 VC 0(G'' = 0)으로 쓰되 층마다 안내 한 줄 「층 N(셸) — 점탄성 카드가 아니어서 VC 0」 을 말한다(rc 0 · 덱 그대로). 막는
  조건이 읽기에 달렸으니 읽기도 바로잡았다 — 쉼표 자유 형식 · 빈 칸(GI · KI · BETAKI = 0 · 고정 칸) · 긴 꼴(`+`) · 번호 이름 · `_MOISTURE` 의 Card 3 · 뒤따르는
  다른 키워드(`*MAT_ADD_…`)의 줄 · 같은 머리의 다른 키워드(정확한 키워드로 가른다 — 옛 판은 THERMAL 의 Card 1 PCF · EF · TREF 를
  *MAT_VISCOELASTIC 의 G0 · GI · BETA 로 읽어 가짜 항을 셈했다).

무엇을 보나.
  B-1 ★저장소 예제 b7_czm.yaml — rc 0 · 접촉 카드 여섯의 FS/FD 가 YAML 그대로(층 값 · op 값) · 점탄성 셸 경계의 VC 는 0 이 아니다
  K-1 ★czm_auto · drop_height 없음 → rc 1(drop_height) · 산출 없음
  K-2 ★czm_auto · drop_height: abc → rc 1(「수로 읽지 못했다」)
  K-3 ★czm · czm_normal · czm_shear 없음 → rc 1(층 2(셸) · 두 키)
  K-4 ★czm · op 값은 있는데 셸 층 값 czm_normal: 0 → rc 1(층 값이 op 값보다 먼저)
  K-5 다 있으면 rc 0 · VC 가 0 이 아니다(czm_auto)
  K-6 tied 는 그 키들을 안 쓴다 — 없어도 · drop_height: abc 여도 rc 0
  K-7 셸 층이 없는 czm(모두 솔리드 — 접촉 카드를 안 쓴다)은 값을 쓰지 않으니 rc 0
  K-8 ★drop_height 는 값 전체가 수여야 한다(2026-12-12 · 10차 재검토 R3) — 「1,000」 · 「1000mm」 · 「1.0e3x」 → rc 1(「수로 읽지 못했다」 · 예전엔
      std::stod 가 앞머리만 읽어 「1,000」 을 1 로 받아 rc 0 · VC 가 1000 의 그것과 400 배 넘게 달랐다). 지수 꼴 1.0e3 · 따옴표 '1000' · 뒤 주석은 수다(rc 0)
  B-2 ★b7_czm 의 안내 — 탄성 셸 층 9(BarrierPI) 하나만 「층 9(셸) — 점탄성 카드가 아니어서 VC 0」
  J-1 ★czm_auto · 셸 층 *MAT_ELASTIC → rc 0 · 안내 한 줄 · 그 층 접촉 VC 0
  J-2 ★셸 층 *MAT_VISCOELASTIC 인데 G0 = GI(항 없음) → rc 1 · 층 번호와 키워드 · 산출 없음
  J-3 ★셸 층 *MAT_GENERAL_VISCOELASTIC_TITLE 인데 G∞(β 0)만 → rc 1(_TITLE 꼴)
  J-4 ★셸 층 *MAT_VISCOELASTIC 쉼표 꼴 · 항 없음 → rc 1(쉼표 꼴)
  J-5 ★쉼표 꼴 *MAT_VISCOELASTIC(항 있음) → rc 0 · 접촉 Card 2 가 곧은 꼴과 같다
  J-6 ★쉼표 꼴 *MAT_GENERAL_VISCOELASTIC(항 있음 · 빈 칸 섞임) → Card 2 가 곧은 꼴과 같다
  J-7 ★번호 이름 *MAT_006 → Card 2 가 *MAT_VISCOELASTIC 과 같다 · 안내 없음
  J-8 ★번호 이름 *MAT_076_TITLE → Card 2 가 *MAT_GENERAL_VISCOELASTIC 과 같다
  J-9 ★KI · BETAKI 를 비운 Prony 줄 → Card 2 가 넉 칸 꼴과 같다
  J-10 ★*MAT_VISCOELASTIC_THERMAL(Card 1 PCF 1 · TREF 293 · Card 3 항 하나) → rc 0 · 안내 없음 · Card 2 가 같은 항의
       *MAT_GENERAL_VISCOELASTIC 과 같다(J9 — 옛 판의 가짜 항 g 1 · β 293 이 없다)
  J-10b ★번호 이름 *MAT_175_TITLE · 항 없음(G∞ 만) → rc 1
  J-18 ★같은 머리의 다른 키워드 *MAT_VISCOELASTIC_FABRIC → 점탄성 키워드 밖(rc 0 · 안내 한 줄 · VC 0)
  J-11 ★*MAT_GENERAL_VISCOELASTIC_MOISTURE(Card 3 MO …) → Card 2 가 MOISTURE 없는 꼴과 같다
  J-12 ★항 없는 점탄성 카드 뒤 *MAT_ADD_EROSION → rc 1(덧붙임 카드 줄을 Prony 로 읽지 않는다)
  J-13 czm(자동 아님) · 셸 층 탄성 → rc 0 · 안내 없음(Prony 조건은 czm_auto 만)
  J-14 czm_auto · 셸 층 없음(가운데 솔리드 층이 항 없는 점탄성) → rc 0 · 안내 없음(셸 층만 본다)
  J-15 ★10 칸 고정 꼴 *MAT_VISCOELASTIC 의 GI 칸을 비움(= 0) → Card 2 가 GI 0.0 카드와 같다(뒤 칸이 당겨지지 않는다)
  J-16 칸을 맞추지 않고 빈칸으로 가른 *MAT_VISCOELASTIC → Card 2 가 곧은 꼴과 같다
  J-17 긴 꼴(`*MAT_VISCOELASTIC +` · 20 칸) → Card 2 가 곧은 꼴과 같다
  (K · J 는 단독 · assemble 두 진입 모두)

usage: test_restack_czm_required.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
EX = os.path.normpath(os.path.join(HERE, "..", "..", "examples"))
FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=900, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def card2(path):
    """접촉 카드마다 Card 2(FS FD DC VC …) 줄 글 그대로."""
    if not os.path.exists(path):
        return None
    L = open(path, encoding="utf-8").read().split("\n")
    out = []
    for i, l in enumerate(L):
        if l.startswith("*CONTACT_TIED"):
            out.append([x for x in L[i + 1:i + 8] if not x.startswith("$")][1])
    return out


def contacts(path):
    """접촉 카드마다 (FS, FD, VC) 글 — Card 2 의 1 · 2 · 4 칸(10 칸)."""
    if not os.path.exists(path):
        return None
    L = open(path, encoding="utf-8").read().split("\n")
    out = []
    for i, l in enumerate(L):
        if l.startswith("*CONTACT_TIED"):
            d = [x for x in L[i + 1:i + 8] if not x.startswith("$")]
            out.append((d[1][0:10].strip(), d[1][10:20].strip(), d[1][30:40].strip()))
    return out


ELASTIC = "*MAT_ELASTIC\n$#     mid        ro         e        pr\n    MID001  7.85E-09  2.10E+05       0.3\n"
VISCO = ("*MAT_VISCOELASTIC\n$#     mid        ro      bulk        g0        gi      beta\n"
         "    MID002 1.100E-09 8.000E+02 1.000E+02 1.000E+01 1.000E+04\n")


VISCO_NOTERM = VISCO.replace("1.000E+01 1.000E+04", "1.000E+02 1.000E+04")   # G0 = GI — 항 없음
GENERAL_HEAD = ("$#     mid        ro      bulk       pcf        ef      tref         a         b\n"
                "    MID002 1.100E-09 8.000E+02       0.0       0.0       0.0       0.0       0.0\n"
                "$#    lcid        nt    bstart     tramp     lcidk       ntk   bstartk    trampk\n"
                "         0         0       0.0       0.0         0         0       0.0       0.0\n")
PRONY4 = ("$#      gi     betai        ki    betaki\n"
          " 3.000E-01       0.0       0.0       0.0\n"
          " 2.000E+00 1.000E+00 5.000E+01 1.000E+00\n"
          " 4.000E+01 1.000E+03 4.500E+02 1.000E+03\n"
          " 1.000E+02 1.000E+04 3.500E+02 1.000E+04\n")
GENERAL = "*MAT_GENERAL_VISCOELASTIC\n" + GENERAL_HEAD + PRONY4
SHELL_CARDS = {
    "elastic": ELASTIC.replace("MID001", "MID002"),
    "visco_noterm": VISCO_NOTERM,
    "general_title_noterm": "*MAT_GENERAL_VISCOELASTIC_TITLE\nPSA_no_prony\n" + GENERAL_HEAD + " 3.000E-01       0.0       0.0       0.0\n",
    "visco_comma_noterm": "*MAT_VISCOELASTIC\nMID002,1.1E-09,800.0,100.0,100.0,1.0E+04\n",
    "visco_comma": "*MAT_VISCOELASTIC\nMID002,1.1E-09,800.0,100.0,10.0,1.0E+04\n",
    "general_comma": ("*MAT_GENERAL_VISCOELASTIC\nMID002,1.1E-09,800.0,0.0,0.0,0.0,0.0,0.0\n0,0,0.0,0.0,0,0,0.0,0.0\n"
                      "0.3,0.0,0.0,0.0\n2.0,1.0,,\n40.0,1000.0\n100.0,1.0E+04,350.0,1.0E+04\n"),
    "mat006": VISCO.replace("*MAT_VISCOELASTIC", "*MAT_006"),
    "mat076_title": "*MAT_076_TITLE\nPSA_numbered\n" + GENERAL_HEAD + PRONY4,
    "general_blank_ki": ("*MAT_GENERAL_VISCOELASTIC\n" + GENERAL_HEAD + "$#      gi     betai\n 3.000E-01       0.0\n"
                         " 2.000E+00 1.000E+00\n 4.000E+01 1.000E+03\n 1.000E+02 1.000E+04\n"),
    "thermal": ("*MAT_VISCOELASTIC_THERMAL\n$#     mid        ro      bulk       pcf        ef      tref         a         b\n"
                "    MID002 1.100E-09 8.000E+02       1.0       0.0     293.0       0.0       0.0\n"
                "         0         0       0.0       0.0         0         0       0.0       0.0\n"
                " 9.000E+01 1.000E+04       0.0       0.0\n"),
    "general_g90": "*MAT_GENERAL_VISCOELASTIC\n" + GENERAL_HEAD + " 9.000E+01 1.000E+04       0.0       0.0\n",
    "mat175_title_noterm": "*MAT_175_TITLE\nPSA_thermal\n" + GENERAL_HEAD + " 3.000E-01       0.0       0.0       0.0\n",
    "fabric": ("*MAT_VISCOELASTIC_FABRIC\n$#     mid        ro      bulk       cse\n    MID002 1.100E-09 8.000E+02       1.0\n"
               "         0         0       0.0       0.0         0         0       0.0       0.0\n"
               " 9.000E+01 1.000E+04       0.0       0.0\n"),
    "moisture": ("*MAT_GENERAL_VISCOELASTIC_MOISTURE\n" + GENERAL_HEAD +
                 "$#      mo     alpha      beta     gamma       mst\n 1.000E+00 2.000E+00 3.000E+00 4.000E+00 5.000E+00\n" + PRONY4),
    "visco_noterm_add": ("*MAT_GENERAL_VISCOELASTIC\n" + GENERAL_HEAD.replace("MID002", "    14") + " 3.000E-01       0.0       0.0       0.0\n"
                         "*MAT_ADD_EROSION\n$#     mid      excl    mxpres     mneps    effeps    voleps    numfip       ncs\n"
                         "        14       1.0       0.0       0.0       0.0       0.0       1.0       1.0\n"),
    "general": GENERAL,
    "visco_gi0": VISCO.replace("1.000E+01 1.000E+04", "      0.0 1.000E+04"),
    "visco_gi_blank": VISCO.replace("1.000E+01 1.000E+04", "          1.000E+04"),
    "visco_spaced": "*MAT_VISCOELASTIC\nMID002 1.1E-09 800.0 100.0 10.0 1.0E+04\n",
    "visco_long": "*MAT_VISCOELASTIC +\n" + "".join("%20s" % x for x in ("MID002", "1.100E-09", "8.000E+02", "1.000E+02", "1.000E+01", "1.000E+04")) + "\n",
}


def card(text, pad):
    return "".join(pad + l + "\n" for l in text.rstrip("\n").split("\n"))


def yaml(way, mode, keys, shell=True, shell_extra="", mid_card=VISCO):
    """restack_base.k 의 파트 1 을 세 층으로(가운데가 셸 · 기본 점탄성) — 단독 · assemble 같은 내용."""
    pad = "          " if way == "assemble" else "        "
    li = "      " if way == "assemble" else "  "
    body = (li + "- thickness: 0.45\n" + li + "  material_card: |\n" + card(ELASTIC, pad) +
            li + "- thickness: 0.1\n" + (li + "  element_type: shell\n" + li + "  num_elements: 1\n" if shell else "") + shell_extra +
            li + "  material_card: |\n" + card(mid_card, pad) +
            li + "- thickness: 0.45\n" + li + "  material_card: |\n" + card(ELASTIC.replace("MID001", "MID003"), pad))
    head = "target_pid: 1\ndirection: auto\nelement_type: solid\ninterface_contact: %s\n%s" % (mode, keys)
    if way == "assemble":
        return ("base_model: restack_base.k\noutput: rs\noperations:\n  - type: restack\n" +
                "".join("    " + l + "\n" for l in head.rstrip("\n").split("\n")) + "    layers:\n" + body)
    return "model: restack_base.k\noutput: rs\n" + head + "layers:\n" + body


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    top = tempfile.mkdtemp(prefix="czmreq_")
    try:
        print("[B 저장소 예제 b7_czm]")
        d = os.path.join(top, "b7")
        os.makedirs(d)
        for n in ("simplebox.yaml", "b7_czm.yaml"):
            shutil.copy(os.path.join(EX, "assemble_display", n), d)
        rc0, o0 = run(binary, d, "assemble", "simplebox.yaml")
        rc, out = run(binary, d, "assemble", "b7_czm.yaml")
        got = contacts(os.path.join(d, "b7_czm.k"))
        fsfd = [(a, b) for a, b, _ in (got or [])]
        want = [("45", "25"), ("45", "25"), ("50", "30"), ("50", "30"), ("80", "50"), ("50", "30")]
        visco_vc = [c for i, (a, b, c) in enumerate(got or []) if i != 4]
        check("B-1 ★b7_czm.yaml — rc 0 · 접촉 여섯 FS/FD 가 YAML 그대로 · 점탄성 셸 경계 VC 는 0 이 아니다(탄성 셸 BarrierPI 경계는 0)",
              rc0 == 0 and rc == 0 and fsfd == want and all(v not in ("", "0") for v in visco_vc) and got[4][2] == "0",
              (rc0, rc, got, out[-300:]))
        notes = [l.strip() for l in out.split("\n") if "[czm_auto]" in l]
        check("B-2 ★b7_czm 의 안내 — 탄성 셸 층 9(BarrierPI) 하나만 「층 9(셸) — 점탄성 카드가 아니어서 VC 0」",
              notes == ["[czm_auto] 층 9(셸) — 점탄성 카드가 아니어서 VC 0"], notes)

        print("[K 필요한 값 — 단독 · assemble]")
        base = open(os.path.join(EX, "replace_test", "restack_base.k"), encoding="utf-8").read()
        full = "drop_height: 1000.0\nczm_normal: 50.0\nczm_shear: 30.0\n"
        rows = [
            ("K-1 ★czm_auto · drop_height 없음 → rc 1", "czm_auto", "czm_normal: 50.0\nczm_shear: 30.0\n", True, "", 1, ["drop_height 가 없거나 0 이하"]),
            ("K-2 ★czm_auto · drop_height: abc → rc 1(수로 못 읽음)", "czm_auto", "drop_height: abc\nczm_normal: 50.0\nczm_shear: 30.0\n", True, "", 1,
             ["drop_height 를 수로 읽지 못했다"]),
            ("K-3 ★czm · czm_normal · czm_shear 없음 → rc 1(층 2 · 두 키)", "czm", "", True, "", 1,
             ["층 2(셸) 의 czm_normal", "층 2(셸) 의 czm_shear"]),
            ("K-4 ★czm · 셸 층 czm_normal: 0(op 값 50) → rc 1", "czm", full, True, "@czm_normal: 0.0\n", 1, ["층 2(셸) 의 czm_normal"]),
            ("K-5 czm_auto · 다 있음 → rc 0 · VC 가 0 이 아니다", "czm_auto", full, True, "", 0, []),
            ("K-6 tied · 키 없음 · drop_height: abc → rc 0", "tied", "drop_height: abc\n", True, "", 0, []),
            ("K-7 czm · 셸 층 없음(모두 솔리드) · 키 없음 → rc 0(접촉 카드를 안 쓴다)", "czm", "", False, "", 0, []),
            ("K-8a ★czm_auto · drop_height: 1,000 → rc 1(수로 못 읽음)", "czm_auto", full.replace("1000.0", "1,000"), True, "", 1, ["drop_height 를 수로 읽지 못했다"]),
            ("K-8b ★czm_auto · drop_height: 1000mm → rc 1(수로 못 읽음)", "czm_auto", full.replace("1000.0", "1000mm"), True, "", 1, ["drop_height 를 수로 읽지 못했다"]),
            ("K-8c ★czm_auto · drop_height: 1.0e3x → rc 1(수로 못 읽음)", "czm_auto", full.replace("1000.0", "1.0e3x"), True, "", 1, ["drop_height 를 수로 읽지 못했다"]),
            ("K-8d czm_auto · drop_height: 1.0e3 → rc 0 · VC 가 0 이 아니다", "czm_auto", full.replace("1000.0", "1.0e3"), True, "", 0, []),
            ("K-8e czm_auto · drop_height: '1000'  # mm → rc 0 · VC 가 0 이 아니다", "czm_auto", full.replace("1000.0", "'1000'  # mm"), True, "", 0, []),
        ]
        for k, (name, mode, keys, shell, extra, want_rc, words) in enumerate(rows):
            for way in ("alone", "assemble"):
                d = os.path.join(top, "k%d_%s" % (k, way))
                os.makedirs(d)
                open(os.path.join(d, "restack_base.k"), "w").write(base)
                li = "      " if way == "assemble" else "  "
                ex = extra.replace("@", li + "  ")
                open(os.path.join(d, "r.yaml"), "w").write(yaml(way, mode, keys, shell, ex))
                rc, out = run(binary, d, "restack" if way == "alone" else "assemble", "r.yaml")
                made = os.path.exists(os.path.join(d, "rs.k"))
                ok = rc == want_rc and all(w in out for w in words) and (made if want_rc == 0 else not made)
                if ok and (name.startswith("K-5") or name.startswith("K-8d") or name.startswith("K-8e")):
                    ok = all(c[2] not in ("", "0") for c in contacts(os.path.join(d, "rs.k")))
                check("%s [%s]" % (name, "단독" if way == "alone" else "assemble"), ok, (rc, made, out[-300:]))

        print("[J 셸 층 점탄성 카드(J8 (다)) — 단독 · assemble]")
        NOTE = "층 2(셸) — 점탄성 카드가 아니어서 VC 0"
        PRONY_ERR = "층 2(셸) 의 점탄성 카드(%s)에서 Prony 항"
        jrows = [
            # (이름, 모드, 셸 층 카드, 셸 층?, 기대 rc, 콘솔에 있어야 할 글, 안내 수, Card 2 를 견줄 기준 카드, VC 0 이어야 하나)
            ("J-1 ★czm_auto · 셸 층 *MAT_ELASTIC → rc 0 · 안내 한 줄 · VC 0", "czm_auto", "elastic", True, 0, [NOTE], 1, None, True),
            ("J-2 ★셸 층 *MAT_VISCOELASTIC · G0 = GI(항 없음) → rc 1", "czm_auto", "visco_noterm", True, 1,
             [PRONY_ERR % "*MAT_VISCOELASTIC"], 0, None, False),
            ("J-3 ★셸 층 *MAT_GENERAL_VISCOELASTIC_TITLE · G∞ 만 → rc 1(_TITLE 꼴)", "czm_auto", "general_title_noterm", True, 1,
             [PRONY_ERR % "*MAT_GENERAL_VISCOELASTIC_TITLE"], 0, None, False),
            ("J-4 ★셸 층 *MAT_VISCOELASTIC 쉼표 꼴 · 항 없음 → rc 1(쉼표 꼴)", "czm_auto", "visco_comma_noterm", True, 1,
             [PRONY_ERR % "*MAT_VISCOELASTIC"], 0, None, False),
            ("J-5 ★쉼표 꼴 *MAT_VISCOELASTIC(항 있음) → rc 0 · Card 2 가 곧은 꼴과 같다", "czm_auto", "visco_comma", True, 0, [], 0, "visco", False),
            ("J-6 ★쉼표 꼴 *MAT_GENERAL_VISCOELASTIC(빈 칸 섞임) → Card 2 가 곧은 꼴과 같다", "czm_auto", "general_comma", True, 0, [], 0, "general", False),
            ("J-7 ★번호 이름 *MAT_006 → Card 2 가 *MAT_VISCOELASTIC 과 같다", "czm_auto", "mat006", True, 0, [], 0, "visco", False),
            ("J-8 ★번호 이름 *MAT_076_TITLE → Card 2 가 *MAT_GENERAL_VISCOELASTIC 과 같다", "czm_auto", "mat076_title", True, 0, [], 0, "general", False),
            ("J-9 ★KI · BETAKI 를 비운 Prony 줄 → Card 2 가 넉 칸 꼴과 같다", "czm_auto", "general_blank_ki", True, 0, [], 0, "general", False),
            ("J-10 ★*MAT_VISCOELASTIC_THERMAL → rc 0 · 안내 없음 · Card 2 가 같은 항의 GENERAL 과 같다(가짜 항 없음)", "czm_auto", "thermal", True, 0, [], 0,
             "general_g90", False),
            ("J-10b ★번호 이름 *MAT_175_TITLE · 항 없음 → rc 1", "czm_auto", "mat175_title_noterm", True, 1, [PRONY_ERR % "*MAT_175_TITLE"], 0, None, False),
            ("J-11 ★*MAT_GENERAL_VISCOELASTIC_MOISTURE → Card 2 가 MOISTURE 없는 꼴과 같다", "czm_auto", "moisture", True, 0, [], 0, "general", False),
            ("J-12 ★항 없는 점탄성 카드 뒤 *MAT_ADD_EROSION → rc 1", "czm_auto", "visco_noterm_add", True, 1,
             [PRONY_ERR % "*MAT_GENERAL_VISCOELASTIC"], 0, None, False),
            ("J-13 czm · 셸 층 탄성 → rc 0 · 안내 없음", "czm", "elastic", True, 0, [], 0, None, False),
            ("J-14 czm_auto · 셸 층 없음 · 솔리드 층 점탄성 항 없음 → rc 0 · 안내 없음", "czm_auto", "visco_noterm", False, 0, [], 0, None, False),
            ("J-15 ★고정 꼴 *MAT_VISCOELASTIC 의 GI 칸 비움 → Card 2 가 GI 0.0 카드와 같다", "czm_auto", "visco_gi_blank", True, 0, [], 0, "visco_gi0", False),
            ("J-16 빈칸으로 가른 *MAT_VISCOELASTIC → Card 2 가 곧은 꼴과 같다", "czm_auto", "visco_spaced", True, 0, [], 0, "visco", False),
            ("J-17 긴 꼴 *MAT_VISCOELASTIC + → Card 2 가 곧은 꼴과 같다", "czm_auto", "visco_long", True, 0, [], 0, "visco", False),
            ("J-18 ★*MAT_VISCOELASTIC_FABRIC(점탄성 키워드 밖) → rc 0 · 안내 한 줄 · VC 0", "czm_auto", "fabric", True, 0, [NOTE], 1, None, True),
        ]
        for way in ("alone", "assemble"):
            ref = {}
            for rname in ("visco", "general", "visco_gi0", "general_g90"):
                d = os.path.join(top, "jref_%s_%s" % (rname, way))
                os.makedirs(d)
                open(os.path.join(d, "restack_base.k"), "w").write(base)
                open(os.path.join(d, "r.yaml"), "w").write(yaml(way, "czm_auto", full, True, "", VISCO if rname == "visco" else SHELL_CARDS[rname]))
                rc, out = run(binary, d, "restack" if way == "alone" else "assemble", "r.yaml")
                ref[rname] = card2(os.path.join(d, "rs.k")) if rc == 0 else None
            for k, (name, mode, sc, shell, want_rc, words, nnote, refname, vc0) in enumerate(jrows):
                d = os.path.join(top, "j%d_%s" % (k, way))
                os.makedirs(d)
                open(os.path.join(d, "restack_base.k"), "w").write(base)
                open(os.path.join(d, "r.yaml"), "w").write(yaml(way, mode, full, shell, "", SHELL_CARDS[sc]))
                rc, out = run(binary, d, "restack" if way == "alone" else "assemble", "r.yaml")
                made = os.path.exists(os.path.join(d, "rs.k"))
                notes = [l for l in out.split("\n") if "[czm_auto]" in l]
                ok = rc == want_rc and all(w in out for w in words) and (made if want_rc == 0 else not made) and len(notes) == nnote
                c2 = card2(os.path.join(d, "rs.k")) if made else None
                if ok and refname:
                    ok = c2 is not None and ref[refname] is not None and c2 == ref[refname] and all(x[30:40].strip() not in ("", "0") for x in c2)
                if ok and vc0:
                    ok = bool(c2) and all(float(x[30:40]) == 0.0 for x in c2)
                check("%s [%s]" % (name, "단독" if way == "alone" else "assemble"), ok,
                      (rc, made, notes, c2, ref.get(refname) if refname else None, out[-300:]))
    finally:
        shutil.rmtree(top, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d  (OK %d)" % (len(FAILS), len(OKS)))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
