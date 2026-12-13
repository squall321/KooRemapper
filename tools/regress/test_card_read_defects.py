#!/usr/bin/env python3
# 카드를 읽는 자리 넷(셸 중간절점 칸 · 점탄성 Prony 카드 둘 · 재질 DB 카드 글의 제목)이 rc 0 으로 틀리게 읽던 것을 재는 회귀 시험
"""카드 읽기 결함 넷(2026-12-05 · 8차 물결 D14 — 1열 판정 사례를 쓰다 찾은 다른 뿌리 · 사용자 결정 「계속 모두 고친다」).

왜 이 시험이 있나.

  모두 종료 코드 0 으로 조용히 틀린 덱을 냈다.
  Z  셸 차수 짐작 · 내림 쓰기가 토큰 수로 갈랐다 — N5 ~ N8 을 0 으로 적은 QUAD4 카드(`EID PID N1 N2 N3 N4 0 0 0 0` · 칸이 0 =
     중간절점 없음)를 6 절점 삼각형으로 보아 elform 1차 목표에서 `N1 N2 N3 N3` 으로 썼다(사각형이 퇴화 삼각형 — 절점 N4 가 빠진다).
  V  restack `interface_contact: czm_auto` 의 VC 셈(parsePronyShear)이 `_TITLE` 카드의 제목 줄을 Card 1 로 셌고(`*MAT_VISCOELASTIC_TITLE`
     → Prony 항 0 · VC 0), `*MAT_VISCOELASTIC` Card 1 의 MID 를 수로 읽어 자리표(`MID002` — 카탈로그 「placeholders like MID001 are
     auto-renumbered」)에서 실패했다(VC 0).
  M  matdb 가 DB 카드 글의 `_TITLE` 여부를 글 첫 줄에서 읽었다 — 사용자 DB 의 카드 글이 `$` 주석으로 시작하면 제목 줄에 모델 MID 를
     쓰고 데이터 줄은 DB 의 MID 그대로 두었다(파트가 가리키는 MID 의 재질이 사라진다 · 열 카드 TMID 도 같다).

무엇을 보나.
  Z-1 ★0 중간절점 QUAD4 하나 · elform 2 — 카드가 그대로다(절점 넷 · 「changed to 2」)
  Z-2 ★진짜 QUAD8 둘과 0 중간절점 QUAD4 하나가 한 파트 · elform 2(내림) — QUAD8 은 코너 넷으로, QUAD4 는 입력 카드 그대로
      (`5 14 15 6 0 0 0 0` — 내림은 2차 카드만 고쳐 쓰고 1차 셸 카드는 건드리지 않는다 · δ8a G1 · D17 과 같은 규칙)
  Z-3 ★내림 쓰기의 삼각형 판정이 리더(G3 — 옛 꼴은 N4 ≠ N3 · N5 · N6 양수 · N7 = N8 = 0)와 같다(10차 재검토 R6 · 2026-12-12) — N5 만 양수인
      카드 「1 2 3 4 7 0 0 0」(리더가 사각형으로 읽는다) · elform 2 → 「1 2 3 4」(예전엔 N5 > 0 · N7 = N8 = 0 만 보아 「1 2 3 3」 — N4 를 잃었다 ·
      rc 0). 옛 꼴 삼각 「1 2 3 7 8 10 0 0」 · Vol_I 꼴 삼각 「1 2 3 3 7 8 10 10」 은 그대로 「1 2 3 3」 · N4 가 0 인 카드 「1 2 3 0 7 8 0 0」 은
      옛 꼴이 아니라(리더도 N4 를 0 그대로 읽는다) 코너를 읽은 그대로 「1 2 3 0」(예전엔 「1 2 3 3」)
  Z-4 ★내림 쓰기가 카드를 그 블록의 고정폭으로 가른다(2026-12-12 · 새로 찾은 결함) — 8 자리를 꽉 채운 번호(칸 사이 빈칸 없음) · 콤마 꼴의
      8 절점 셸 · elform 2 → 코너 넷(예전엔 빈칸 토큰으로 갈라 못 읽고 카드를 그대로 두었다 — 「downgrade to 2」 라 말하고 8 절점 카드가 ELFORM 2
      아래 · rc 0)
  V-1 ★`*MAT_VISCOELASTIC_TITLE` 의 VC 가 제목 없는 같은 카드의 VC 와 같다(0 이 아니다)
  V-2 ★`*MAT_VISCOELASTIC` 의 MID 자리표 `MID002` — VC 가 수 MID 카드의 VC 와 같다(0 이 아니다)
  M-1 ★DB 카드 글이 `$` 주석으로 시작해도 구조 재질의 MID · 열 카드의 TMID 는 데이터 줄에, 제목 줄은 그대로

usage: test_card_read_defects.py <KooRemapper 바이너리>
"""
import json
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
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-500:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def text_of(*path):
    with open(os.path.join(*path), "rb") as f:
        return f.read().decode("utf-8")


def run(binary, d, files, *args):
    os.makedirs(d)
    for name, text in files.items():
        with open(os.path.join(d, name), "wb") as f:
            f.write(text.encode("utf-8"))
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def block(text, kw):
    """`kw` 와 똑같은 키워드 줄 뒤의 데이터 줄(`$` 주석 빼고 · 다음 1열 `*` 앞까지)."""
    L = text.split("\n")
    i = L.index(kw)
    out = []
    for l in L[i + 1:]:
        if l.startswith("*"):
            break
        if not l.startswith("$"):
            out.append(l)
    return out


def shell_cards(text):
    return [l.split() for l in block(text, "*ELEMENT_SHELL") if l.strip()]


def vcs(text):
    """접촉 카드(*CONTACT_TIED_…)마다 Card 2 의 VC 칸(31 ~ 40열) — 덱에 실린 글 그대로."""
    L = (text or "").split("\n")
    out = []
    for i, l in enumerate(L):
        if l.startswith("*CONTACT_TIED"):
            data = [x for x in L[i + 1:i + 8] if not x.startswith("$")]
            out.append(data[1][30:40].strip() if len(data) > 1 else None)
    return out


def shell_z(binary, top):
    print("[Z 셸 중간절점 칸이 0 인 QUAD4 카드]")
    quad = text_of(EX, "elform", "simple_quad.k")
    card = "       1       1       1       2       3       4\n"
    if card not in quad:
        raise SystemExit("닻 줄이 없다(사례가 낡았다) — simple_quad.k 의 셸 카드")
    zero = quad.replace(card, card.rstrip("\n") + "       0       0       0       0\n")
    yaml = "base_model: m.k\noutput: o\noperations:\n  - type: elform\n    target_pid: 1\n    target_elform: 2\n"
    d = os.path.join(top, "z1")
    rc, out = run(binary, d, {"m.k": zero, "c.yaml": yaml}, "assemble", "c.yaml")
    got = shell_cards(text_of(d, "o.k")) if rc == 0 else []
    check("Z-1 ★N5 ~ N8 이 0 인 QUAD4 · elform 2 — 카드가 절점 넷 그대로(N4 = 4 · 「changed to 2」)",
          rc == 0 and got and got[0][2:6] == ["1", "2", "3", "4"] and "changed to 2" in out, (rc, got, out[-300:]))

    q8 = text_of(EX, "quadratic", "quad8_result.k")
    tail = "       3       2       1       2       3       3\n"
    if tail not in q8 or "      13 " not in q8:
        raise SystemExit("닻 줄이 없다(사례가 낡았다) — quad8_result.k")
    mixed = q8.replace("*ELEMENT_SHELL\n", "*ELEMENT_SHELL\n", 1).replace(
        tail, tail + "       4       1       5      14      15       6       0       0       0       0\n").replace(
        "*ELEMENT_SHELL\n", "      14 3.000000000e+00 0.000000000e+00 0.000000000e+00\n"
                            "      15 3.000000000e+00 1.000000000e+00 0.000000000e+00\n*ELEMENT_SHELL\n", 1)
    d = os.path.join(top, "z2")
    rc, out = run(binary, d, {"m.k": mixed, "c.yaml": yaml}, "assemble", "c.yaml")
    got = {c[0]: c[2:] for c in shell_cards(text_of(d, "o.k"))} if rc == 0 else {}
    check("Z-2 ★QUAD8 둘 · 0 중간절점 QUAD4 하나(한 파트) · elform 2 — QUAD8 은 코너 넷 · QUAD4 는 입력 카드 「5 14 15 6 0 0 0 0」 그대로",
          rc == 0 and got.get("1") == ["1", "2", "3", "4"] and got.get("2") == ["2", "5", "6", "3"]
          and got.get("4") == ["5", "14", "15", "6", "0", "0", "0", "0"],
          (rc, got, out[-300:]))


def shell_tria(binary, top):
    print("[Z-3 내림 쓰기의 삼각형 판정 — 리더 G3 규칙]")
    pts = [(0, 0), (1, 0), (1, 1), (0, 1), (2, 0), (2, 1), (.5, 0), (1, .5), (.5, 1), (0, .5)]
    nodes = "".join("%8d%16.6f%16.6f%16.6f\n" % (i, x, y, 0.0) for i, (x, y) in enumerate(pts, 1))
    yaml = "base_model: m.k\noutput: o\noperations:\n  - type: elform\n    target_pid: 1\n    target_elform: 2\n"
    for tag, card, ef, want in (("Z-3a ★N5 만 양수인 카드(리더가 사각형으로 읽는다)", (1, 2, 3, 4, 7, 0, 0, 0), 23, ["1", "2", "3", "4"]),
                                ("Z-3b 옛 꼴 6 절점 삼각(N4 ≠ N3 · N5 · N6 양수 · N7 = N8 = 0)", (1, 2, 3, 7, 8, 10, 0, 0), 24, ["1", "2", "3", "3"]),
                                ("Z-3c Vol_I 꼴 6 절점 삼각(N1 N2 N3 N3 m12 m23 m31 m31)", (1, 2, 3, 3, 7, 8, 10, 10), 24, ["1", "2", "3", "3"]),
                                ("Z-3d ★N4 가 0 인 카드(옛 꼴 아님 — 리더도 N4 0 그대로)", (1, 2, 3, 0, 7, 8, 0, 0), 24, ["1", "2", "3", "0"])):
        deck = ("*KEYWORD\n*NODE\n" + nodes + "*ELEMENT_SHELL\n" + "".join("%8d" % x for x in (1, 1) + card) + "\n"
                "*PART\npart1\n         1         1         1\n*SECTION_SHELL\n         1%10d       1.0         2       0.0         0         0\n"
                "       1.0       1.0       1.0       1.0\n*MAT_ELASTIC\n         1  7.85E-09    210000       0.3\n*END\n" % ef)
        d = os.path.join(top, tag.split()[0].replace("★", ""))
        rc, out = run(binary, d, {"m.k": deck, "c.yaml": yaml}, "assemble", "c.yaml")
        got = shell_cards(text_of(d, "o.k")) if rc == 0 else []
        check("%s · elform 2(내림) — 카드 「%s」" % (tag, " ".join(want)), rc == 0 and got and got[0][2:] == want, (rc, got, out[-300:]))


def shell_wide(binary, top):
    print("[Z-4 내림 쓰기의 칸 가르기 — 고정폭 · 콤마]")
    pts = [(0, 0), (1, 0), (1, 1), (0, 1), (.5, 0), (1, .5), (.5, 1), (0, .5)]
    b = 10000001
    nodes = "".join("%8d%16.6f%16.6f%16.6f\n" % (b + i, x, y, 0.0) for i, (x, y) in enumerate(pts))
    ids = (b, 1) + tuple(b + i for i in range(8))
    yaml = "base_model: m.k\noutput: o\noperations:\n  - type: elform\n    target_pid: 1\n    target_elform: 2\n"
    for tag, card in (("Z-4a ★8 자리를 꽉 채운 번호(칸 사이 빈칸 없음)", "".join("%8d" % v for v in ids)),
                      ("Z-4b ★콤마 꼴 8 절점 셸 카드", ",".join(str(v) for v in ids))):
        deck = ("*KEYWORD\n*NODE\n" + nodes + "*ELEMENT_SHELL\n" + card + "\n*PART\npart1\n         1         1         1\n"
                "*SECTION_SHELL\n         1        23       1.0         2       0.0         0         0\n       1.0       1.0       1.0       1.0\n"
                "*MAT_ELASTIC\n         1  7.85E-09    210000       0.3\n*END\n")
        d = os.path.join(top, tag.split()[0].replace("★", ""))
        rc, out = run(binary, d, {"m.k": deck, "c.yaml": yaml}, "assemble", "c.yaml")
        rows = [l for l in block(text_of(d, "o.k"), "*ELEMENT_SHELL") if l.strip()] if rc == 0 else []
        try:
            got = [int(rows[0][k:k + 8]) for k in range(0, len(rows[0].rstrip()), 8)] if rows else []
        except ValueError:   # 고정폭으로 못 읽는 줄(콤마 꼴 그대로 남은 카드)
            got = rows[:1]
        want = [b, 1, b, b + 1, b + 2, b + 3]
        check("%s · elform 2(내림) — 코너 넷 「%s」 · 카드 한 줄" % (tag, " ".join(str(v) for v in want[2:])), rc == 0 and got == want and len(rows) == 1,
              (rc, rows, out[-300:]))


def prony_v(binary, top):
    print("[V restack czm_auto 의 VC — 점탄성 Prony 카드 읽기]")
    base = text_of(EX, "replace_test", "restack_base.k")
    elastic = ("          *MAT_ELASTIC\n          $#     mid        ro         e        pr\n"
               "              MID001  7.85E-09  2.10E+05       0.3\n")

    def yaml(card):
        return ("base_model: restack_base.k\noutput: rs\n\noperations:\n  - type: restack\n    target_pid: 1\n    direction: auto\n"
                "    element_type: solid\n    interface_contact: czm_auto\n    drop_height: 1000.0\n    czm_normal: 50.0\n    czm_shear: 30.0\n"
                "    layers:\n      - thickness: 0.45\n        material_card: |\n" + elastic +
                "      - thickness: 0.1\n        element_type: shell\n        num_elements: 1\n        material_card: |\n" + card +
                "      - thickness: 0.45\n        material_card: |\n" + elastic.replace("MID001", "MID003"))

    def vc(tag, card):
        d = os.path.join(top, tag)
        rc, out = run(binary, d, {"restack_base.k": base, "r.yaml": yaml(card)}, "assemble", "r.yaml")
        return rc, (vcs(text_of(d, "rs.k")) if rc == 0 else None), out

    head = "          $#     mid        ro      bulk        g0        gi      beta\n"
    data = " 1.100E-09 8.000E+02 1.000E+02 1.000E+01 1.000E+04\n"
    rc0, plain, o0 = vc("v0", "          *MAT_VISCOELASTIC\n" + head + "          %10s" % "12" + data)
    nonzero = bool(plain) and all(v not in (None, "", "0", "0.0") for v in plain)
    rc1, titled, o1 = vc("v1", "          *MAT_VISCOELASTIC_TITLE\n          PSA adhesive\n" + head + "          %10s" % "12" + data)
    check("V-1 ★*MAT_VISCOELASTIC_TITLE 의 VC 가 제목 없는 같은 카드의 VC 와 같다(0 이 아니다)",
          rc0 == 0 and rc1 == 0 and nonzero and titled == plain, (rc0, rc1, plain, titled, o1[-200:]))
    rc2, label, o2 = vc("v2", "          *MAT_VISCOELASTIC\n" + head + "          %10s" % "MID002" + data)
    check("V-2 ★*MAT_VISCOELASTIC 의 MID 자리표 MID002 — VC 가 수 MID 카드와 같다(0 이 아니다)",
          rc0 == 0 and rc2 == 0 and nonzero and label == plain, (rc0, rc2, plain, label, o2[-200:]))


def matdb_m(binary, top):
    print("[M matdb DB 카드 글의 제목]")
    cubes = text_of(EX, "matswap", "two_cubes.k")           # MAT 둘(Steel_Top MID 1 · Steel_Bottom MID 2) · 열 카드 없음

    def db(lead):
        return json.dumps({"materials": {"700": {
            "name": "Steel_Top_DB", "tag": "STLTOP_DB", "category": "metal", "mat_type": "MAT_ELASTIC",
            "cards_structural": {"MAT_ELASTIC": "\n".join(lead + ["*MAT_ELASTIC_TITLE", "Steel_Top from the test DB",
                                                                  "$      MID       RHO         E        PR",
                                                                  "       700 7.800E-09  200000.0    0.3000"])},
            "card_thermal": "\n".join(lead + ["*MAT_THERMAL_ISOTROPIC_TITLE", "Steel_Top thermal from the test DB",
                                              "$     TMID       TRO     TGRLC    TGMULT      TLAT      HLAT",
                                              "       700 7.800E-09       0.0       0.0       0.0       0.0",
                                              "$       HC        TC", " 4.600E+08      45.0"])}}}, indent=1)

    yaml = "model: m.k\noutput: md.k\ndatabase: db.json\nmat_type: MAT_ELASTIC\nthermal: true\nmaterials:\n  - match: \"Steel_Top\"\n"
    got = {}
    for tag, lead in (("m0", []), ("m1", ["$ vendor export 2026-12"])):
        d = os.path.join(top, tag)
        rc, out = run(binary, d, {"m.k": cubes, "db.json": db(lead), "c.yaml": yaml}, "matdb", "c.yaml")
        t = text_of(d, "md.k") if rc == 0 else ""
        L = t.split("\n")
        mats = [L[i + 1:i + 4] for i, l in enumerate(L) if l in ("*MAT_ELASTIC_TITLE", "*MAT_THERMAL_ISOTROPIC_TITLE")]
        got[tag] = (rc, [[x for x in m if not x.startswith("$")][:2] for m in mats])
    rc0, m0 = got["m0"]
    rc1, m1 = got["m1"]
    want = ["Steel_Top from the test DB", "         1 7.800E-09  200000.0    0.3000"]
    check("M-1 ★DB 카드 글이 `$` 주석으로 시작해도 — 구조 재질 MID 1 · 열 카드 TMID 는 데이터 줄에 · 제목 줄 그대로(주석 없는 글과 같다)",
          rc0 == 0 and rc1 == 0 and want in m0 and m1 == m0, (rc0, rc1, m0, m1))


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    top = tempfile.mkdtemp(prefix="cardread_")
    try:
        shell_z(binary, top)
        shell_tria(binary, top)
        shell_wide(binary, top)
        prony_v(binary, top)
        matdb_m(binary, top)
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
