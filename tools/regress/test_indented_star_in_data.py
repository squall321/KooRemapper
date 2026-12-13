#!/usr/bin/env python3
# 데이터 블록 한가운데(설명서로는 그 자리에 올 수 없는 곳)의 들여 쓴 `*` 줄을 그 블록의 데이터 줄로 읽는 지금 동작을 못박는 회귀 시험
"""들여 쓴 `*` 줄 — LS-DYNA 가 못 읽는 덱에서만 1열 판정이 갈리는 자리 열넷(2026-12-05 · 사용자 결정 D14 「42 곳 모두 쓴다」 · 갈림길 J3).

왜 이 시험이 따로 있나.

  3차 7판(2026-11-23) 변이에서 살아남은 42 자리 가운데 열넷은 들여 쓴 `*` 줄이 **데이터 블록 한가운데**(요소 카드 사이 · `*PART` 의
  데이터 자리 · 감쇠 · 열 카드 블록 안 · 덱의 첫 키워드 앞 · DB 카드 글의 키워드 앞 · 키워드 줄 뒤쪽의 「*MAT」 글)에 있을 때만 옛 꼴과
  답이 갈린다. 맞는 덱에는 그런 줄이 없어 `test_indented_star_ops3.py` 의 「끼운 줄만 다르다」 꼴로는 못 죽인다. 여기서는 그 줄을
  별 없는 같은 글(`  vendor … note`)과 견준다 — 지금 동작은 들여 쓴 `*` 줄을 그 자리의 다른 데이터 줄과 똑같이 읽는다(블록을 끊지 않는다).
  그런 줄을 LS-DYNA 가 실제로 어떻게 읽는지는 솔버로 재지 못했다(라이선스 만료) — 설명서의 1열 규칙(Vol_I 17861 · 17940)으로는 데이터다.
  갈림길 J3 이 (나)(사례 없음) · (다)(거절)로 정해지면 이 파일만 걷거나 고친다.

usage: test_indented_star_in_data.py <KooRemapper 바이너리>
"""
import hashlib
import json
import os
import shutil
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_indented_star_ops3 as H   # noqa: E402 — 곧은 판 대 끼운 판 틀(Bench · put · retitle)을 같이 쓴다

EX = H.EX


def relabel(key, plain, starred):
    """파일 `key` 의 줄 `plain`(별 없는 글)을 `starred` 로 바꾸는 star 와 산출에서 되돌리는 undo — 줄이 그대로 실린다."""
    return H.retitle(key, plain, starred)


def deck_cases(B):
    hexes = H.text_of(EX, "disconnect", "two_hex_2part.k")
    star, undo = relabel("deck.k", "  SECTION_SOLID vendor header", "  *SECTION_SOLID vendor header")
    B.pair("★I · cur_cardSetBlocks(바깥) — 덱의 첫 키워드 앞 머리 글 「  *SECTION_SOLID …」 + 「77 1」 은 섹션이 아니다(disconnect czm 의 새 SECID 3)",
           {"deck.k": "\n" + "  SECTION_SOLID vendor header\n        77         1\n" + hexes,
            "c.yaml": "base_model: deck.k\noutput: out\noperations:\n  - type: disconnect\n    mode: czm\n    target_pid: 0\n"},
           star, ["assemble", "c.yaml"], ["out.k"], undo)

    # 요소 카드 색인(ecWalk) — 두께 셸 카드(Card 1 · 두께 줄) 사이의 떠돌이 줄은 그 블록의 데이터 줄이다
    nodes = ["%8d%16.6f%16.6f%16.6f" % (k + 1, x, y, 0.0) for k, (x, y) in enumerate([(0, 0), (1, 0), (2, 0), (0, 1), (1, 1), (2, 1)])]
    th = "             1.0             1.0             1.0             1.0"

    def plate(where):
        body = ["%8d%8d%8d%8d%8d%8d" % (1, 1, 1, 2, 5, 4), th, "%8d%8d%8d%8d%8d%8d" % (2, 1, 2, 3, 6, 5), th]
        body.insert(where, "  vendor shell note")
        L = ["*KEYWORD", "*NODE"] + nodes + ["*ELEMENT_SHELL_THICKNESS"] + body + [
            "*PART", "plate", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SHELL", "%10d%10d" % (1, 2), "%10.1f%10.1f%10.1f%10.1f" % (1, 1, 1, 1),
            "*MAT_ELASTIC", "%10d%10.3e%10.1f%10.2f" % (1, 7.85e-9, 210000.0, 0.3), "*END"]
        return "\n".join(L) + "\n"
    refine = "base_model: m.k\noutput: o\noperations:\n  - type: refine\n    target_pid: 1\n    ratio: 2\n"
    star, undo = relabel("m.k", "  vendor shell note", "  *vendor shell note")
    B.pair("★I · ecIsData — 두께 셸 요소 둘 사이의 「  *vendor shell note」 는 그 블록의 데이터 줄이다(refine 이 읽는 카드 색인이 같다)",
           {"m.k": plate(2), "c.yaml": refine}, star, ["assemble", "c.yaml"], ["o.k"], undo)
    B.pair("★I · ecIsCardLine · ecWalk(카드 줄 모으기) — Card 1 과 두께 줄 사이의 「  *vendor shell note」 는 카드 줄이다(카드를 끊지 않는다)",
           {"m.k": plate(1), "c.yaml": refine}, star, ["assemble", "c.yaml"], ["o.k"], undo)
    c1 = "       1       1       1       2       3       4       5       6       7       8\n"
    if c1 not in hexes:
        raise SystemExit("닻 줄이 없다(사례가 낡았다) — two_hex_2part.k 의 요소 1")
    star, undo = relabel("m.k", "  vendor solid note", "  *vendor solid note")
    B.pair("★I · ecWalk(마지막 안전망) — 맨 솔리드 카드 뒤의 「  *vendor solid note」 는 그 카드가 삼키는 줄이다(hex20 이 요소 1 과 함께 지운다)",
           {"m.k": hexes.replace(c1, c1 + "  vendor solid note\n"), "c.yaml": "base_model: m.k\noutput: o\noperations:\n  - type: hex20\n    target_pid: 1\n"},
           star, ["assemble", "c.yaml"], ["o.k"], undo)

    # 재질 카드 검사기 — 1열 키워드 줄 뒤쪽의 「*MAT…」 글(`*COMMENT see *MAT_ELASTIC below`)은 재질 키워드 줄이 아니다
    y = ("base_model: m.k\noutput: o\noperations:\n  - type: offset\n    source_pid: 1\n    element_type: solid\n    thickness: 1.0\n"
         "    num_layers: 1\n    offset_direction: +z\n    connection_mode: contact\n    material_card: |\n"
         "      *COMMENT see MAT_ELASTIC below\n        vendor note line\n      *MAT_ELASTIC\n      $#     mid        ro         e        pr\n"
         "           @MID@       2.0     12000      0.25\n")
    star, undo = relabel("c.yaml", "      *COMMENT see MAT_ELASTIC below", "      *COMMENT see *MAT_ELASTIC below")
    undo2 = lambda t: t.replace("\n*COMMENT see *MAT_ELASTIC below\n", "\n*COMMENT see MAT_ELASTIC below\n")
    B.pair("★I · MaterialCardValidator::isKeywordLine(끝 줄) — 「*COMMENT see *MAT_ELASTIC below」 는 재질 키워드 줄이 아니다(offset 검사 통과 · rc 0)",
           {"m.k": H.text_of(EX, "elform", "simple_quad.k"), "c.yaml": y}, star, ["assemble", "c.yaml"], ["o.k"], undo2)


def matdb_cases(B):
    cubes = H.text_of(EX, "matswap", "two_cubes.k")

    def db(lead=None):
        lead = lead or {}
        return json.dumps({"materials": {"700": {
            "name": "Steel_Top_DB", "tag": "STLTOP_DB", "category": "metal", "mat_type": "MAT_ELASTIC",
            "damping": {"zeta": 0.0, "alpha": 30.0, "beta": 0.0},
            "cards_structural": {"MAT_ELASTIC": "\n".join(lead.get("s", []) + [
                "*MAT_ELASTIC_TITLE", "Steel_Top from the test DB", "$      MID       RHO         E        PR", "       700 7.800E-09  200000.0    0.3000"])},
            "card_thermal": "\n".join(lead.get("t", []) + [
                "*MAT_THERMAL_ISOTROPIC_TITLE", "Steel_Top thermal from the test DB", "$     TMID       TRO     TGRLC    TGMULT      TLAT      HLAT",
                "       700 7.800E-09       0.0       0.0       0.0       0.0", "$       HC        TC", " 4.600E+08      45.0"]),
            "card_thermal_expansion": "\n".join(lead.get("e", []) + [
                "*MAT_ADD_THERMAL_EXPANSION", "$      PID      LCID      MULT", "       700         0   1.2E-05"]),
        }}}, indent=1)

    def cfg(extra=""):
        return "model: m.k\noutput: md.k\ndatabase: db.json\nmat_type: MAT_ELASTIC\n" + extra + "materials:\n  - match: \"Steel_Top\"\n"

    for key, fn, what in (("s", "md_substituteCardMid", "구조 재질 카드"), ("t", "md_substituteCardTmid", "열 카드"),
                          ("e", "md_substituteCardPid", "열팽창 카드")):
        undo = lambda t: t.replace("\n  *vendor export note\n", "\n  vendor export note\n")
        B.pair("★I · %s — DB %s 글의 키워드 앞 「  *vendor export note」 는 키워드가 아니다(번호는 키워드 다음 데이터 줄에)" % (fn, what),
               {"m.k": cubes, "db.json": db({key: ["  vendor export note"]}), "c.yaml": cfg("thermal: true\n")},
               lambda f, key=key: dict(f, **{"db.json": db({key: ["  *vendor export note"]})}), ["matdb", "c.yaml"], ["md.k"], undo)

    part = "*PART\nCube_1\n$      PID     SECID       MID     EOSID      HGID      GRAV    ADPOPT      TMID\n"
    if cubes.count(part) != 1:
        raise SystemExit("닻 줄이 없다(사례가 낡았다) — two_cubes.k 의 Cube_1 파트")
    stacked = cubes.replace(part, "*PART\nCube_1\n  vendor part note\n" + part[len("*PART\n"):])   # 첫 짝(Cube_1 · 떠돌이 줄) 뒤 진짜 짝
    star, undo = relabel("m.k", "  vendor part note", "  *vendor part note")
    B.pair("★I · md_enumerateAllPids — `*PART` 데이터 자리의 「  *vendor part note」 는 블록을 끊지 않는다(뒤 짝의 PID 1 에도 감쇠 기본값)",
           {"m.k": stacked, "db.json": db(), "c.yaml": cfg("damping_preset: smartphone_drop\ndamping_apply_to_all_parts: true\n")},
           star, ["matdb", "c.yaml"], ["md.k"], undo)
    B.pair("★I · applyMatdb(파트 제목 표) — `*PART` 데이터 자리의 「  *vendor part note」 는 블록을 끊지 않는다(match_part 「Cube_1」 이 뒤 짝을 찾는다)",
           {"m.k": stacked, "db.json": db(),
            "c.yaml": "model: m.k\noutput: md.k\ndatabase: db.json\nmat_type: MAT_ELASTIC\nmaterials:\n  - match_part: \"Cube_1\"\n    match: \"Steel_Top\"\n"},
           star, ["matdb", "c.yaml"], ["md.k"], undo)

    damp = cubes.replace("*END", "*DAMPING_PART_MASS\n  vendor damping note\n         1         0       0.1\n*END")
    star, undo = relabel("m.k", "  vendor damping note", "  *vendor damping note")
    B.pair("★I · applyMatdb(감쇠 걷기) — `*DAMPING_PART_MASS` 블록 안 「  *vendor damping note」 도 그 블록과 함께 걷는다",
           {"m.k": damp, "db.json": db(), "c.yaml": cfg("damping_preset: smartphone_drop\n")}, star, ["matdb", "c.yaml"], ["md.k"], undo)
    th = cubes.replace("*END", "*MAT_THERMAL_ISOTROPIC\n         1 7.850E-09       0.0       0.0       0.0       0.0\n"
                               "  vendor thermal note\n 4.500E+08      50.0\n*END")
    star, undo = relabel("m.k", "  vendor thermal note", "  *vendor thermal note")
    B.pair("★I · applyMatdb(열 카드 지울 끝) — 맞춘 MID 1 의 옛 열 카드 안 「  *vendor thermal note」 도 그 카드와 함께 지운다",
           {"m.k": th, "db.json": db(), "c.yaml": cfg("thermal: true\n")}, star, ["matdb", "c.yaml"], ["md.k"], undo)


def carryover_cases(B):
    C = os.path.join(EX, "apply_carryover_plan")
    stage = {n: open(os.path.join(C, n), "rb").read() for n in sorted(os.listdir(C))}

    def massed(note):
        """덱 끝에 질량 요소 블록(PID 0 · 떠돌이 줄이 PID 든 줄 앞) — 계획의 덱 지문을 맞춘다."""
        deck = stage["deck.k"].decode("utf-8").replace("*END", "*ELEMENT_MASS\n%s\n%8d%8d%16s%8d\n*END" % (note, 990001, 1, "0.5", 0), 1)
        plan = json.loads(stage["plan.json"].decode("utf-8"))
        plan["deck"]["sha256"] = hashlib.sha256(deck.encode("utf-8")).hexdigest()
        return dict(stage, **{"deck.k": deck, "plan.json": json.dumps(plan, ensure_ascii=False, indent=1)})
    yaml = {"a.yaml": "model: deck.k\nplan: plan.json\noutput: deck_applied.k\n"}
    B.pair("★I · applyCarryoverPlan(auxOnly) — `*ELEMENT_MASS` 블록 안 「  *vendor mass note」 는 블록을 끊지 않는다(칸 뜻 못 정한 자리 셈이 같다 · rc 0)",
           dict(massed("  vendor mass note"), **yaml), lambda f: dict(massed("  *vendor mass note"), **yaml),
           ["apply_carryover_plan", "a.yaml"], ["deck_applied.k"],
           lambda t: t.replace("\n  *vendor mass note\n", "\n  vendor mass note\n"))


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    top = tempfile.mkdtemp(prefix="istarI_")
    try:
        B = H.Bench(binary, top)
        deck_cases(B)
        matdb_cases(B)
        carryover_cases(B)
    finally:
        shutil.rmtree(top, ignore_errors=True)
    print()
    if H.FAILS:
        print("FAIL %d  (OK %d)" % (len(H.FAILS), len(H.OKS)))
        for f in H.FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % len(H.OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
