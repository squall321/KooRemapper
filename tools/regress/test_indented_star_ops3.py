#!/usr/bin/env python3
# 1열 판정 자리마다 — 그 자리가 읽는 블록 안에 들여 쓴 `*` 줄(주석 글 · 제목)을 놓고 rc · 산출이 곧은 판과 같은지 재는 회귀 시험
"""들여 쓴 `*` 줄 — 판정 자리마다 그 길을 지나는 사례(2026-12-05 · 사용자 결정 D14 「42 곳 모두 쓴다」).

왜 이 시험이 있나.

  LS-DYNA 의 키워드는 `*` 가 1열에 있을 때만 키워드다(Vol_I 17861 · 17940) — 들여 쓴 `*` 줄은 앞 블록의 데이터(`*COMMENT` 의 글 ·
  제목 줄)다. 3차 7판(2026-11-23)이 덱 훑기 쉰여덟 자리를 공용 1열 규칙(deckscan::isKeywordLine · isDataLine)으로 맞췄고
  `test_indented_star_ops2.py` 가 op 열셋을 「독 *COMMENT」 · 「제목 「  *…」」 판으로 쟀다. 그런데 그 독은 `*KEYWORD` 바로 뒤 한 자리에만
  놓여, 판정 자리 마흔둘은 그 줄을 **제가 읽는 블록 안에서** 만나지 못했다 — 그 자리를 옛 꼴(첫 비공백 글자가 `*` 면 키워드)로 되돌려도
  시험이 초록이었다(변이 66 가운데 42 가 살아남음).

무엇을 보나.

  사례 하나가 판정 자리 하나를 지킨다 — 이름 앞의 함수 이름이 그 자리다. 곧은 판(끼우지 않은 덱)과 끼운 판(그 함수가 읽는 블록 안 · 바로
  앞에 들여 쓴 `*` 줄을 놓은 덱)을 같은 명령으로 돌려 rc 가 같고 산출이 같은지(끼운 줄만 다르다) 잰다. 그 자리의 판정이 옛 꼴로 돌아가면
  끼운 판의 산출이 달라진다(주석 글을 고쳐 쓴다 · 진짜 카드를 안 고친다 · 유령 번호를 센다 · 제목에서 블록을 끊는다).

usage: test_indented_star_ops3.py <KooRemapper 바이너리>
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
EX = os.path.join(REPO, "examples")
FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-500:]))
    print("  %-96s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=900,
                       encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def text_of(*path):
    with open(os.path.join(*path), "rb") as f:
        return f.read().decode("utf-8")


def put(text, anchor, lines, after=False, nth=1):
    """`anchor` 와 똑같은 줄(nth 번째)의 앞(after 면 뒤)에 줄들을 끼운다 — 닻이 없으면 사례가 낡은 것이라 멈춘다."""
    L = text.split("\n")
    at = [i for i, l in enumerate(L) if l == anchor]
    if len(at) < nth:
        raise SystemExit("닻 줄이 없다(사례가 낡았다) — %r" % anchor)
    i = at[nth - 1] + (1 if after else 0)
    L[i:i] = lines
    return "\n".join(L)


def drop(text, lines):
    """끼운 줄 묶음과 똑같은 연이은 줄들을 모두 뺀다."""
    L = text.split("\n")
    i = 0
    while i <= len(L) - len(lines):
        if L[i:i + len(lines)] == lines:
            del L[i:i + len(lines)]
        else:
            i += 1
    return "\n".join(L)


def retitle(key, plain, starred, shown=None):
    """파일 `key` 의 줄 `plain` 을 들여 쓴 `starred` 로 바꾸는 star 와, 산출에서 되돌리는 undo.

    산출에 그 줄이 다른 꼴로 실리면(YAML 블록 글의 들여쓰기가 빠진다) shown=(곧은 판의 줄, 끼운 판의 줄)."""
    a, b = "\n%s\n" % plain, "\n%s\n" % starred
    c, d = ("\n%s\n" % shown[0], "\n%s\n" % shown[1]) if shown else (a, b)

    def star(f):
        if a not in f[key]:
            raise SystemExit("닻 줄이 없다(사례가 낡았다) — %r" % plain)
        return dict(f, **{key: f[key].replace(a, b)})
    return star, (lambda t: t.replace(d, c))


def undated(text):
    """쓴 시각 머리줄을 빼고, `$` 진단 주석의 입력 줄 번호(「line 36」 — 끼운 줄만큼 밀린다)를 맞춘다."""
    out = []
    for l in text.split("\n"):
        if l.startswith("$ Date:") or l.startswith("$ Generated"):
            continue
        out.append(re.sub(r"line \d+", "line N", l) if l.startswith("$") else l)
    return "\n".join(out)


def first_diff(a, b):
    """두 산출이 처음 갈리는 줄 — 실패 글에 싣는다."""
    if a is None or b is None:
        return "산출 없음(곧은 판 %s · 끼운 판 %s)" % ("없음" if a is None else "있음", "없음" if b is None else "있음")
    A, B = a.split("\n"), b.split("\n")
    for i in range(max(len(A), len(B))):
        x, y = (A[i] if i < len(A) else "(끝)"), (B[i] if i < len(B) else "(끝)")
        if x != y:
            return "줄 %d — 곧은 판 「%s」 · 끼운 판 「%s」" % (i + 1, x, y)
    return ""


class Bench:
    """사례마다 곧은 판 · 끼운 판 폴더를 만들어 같은 명령을 돌린다."""

    def __init__(self, binary, top):
        self.binary, self.top, self.n = binary, top, 0

    def once(self, files, argv, outs):
        self.n += 1
        d = os.path.join(self.top, "c%03d" % self.n)
        for name, text in files.items():
            os.makedirs(os.path.dirname(os.path.join(d, name)), exist_ok=True)
            with open(os.path.join(d, name), "wb") as f:
                f.write(text.encode("utf-8"))
        rc, out = run(self.binary, d, *argv)
        got = [undated(text_of(d, o)) if os.path.exists(os.path.join(d, o)) else None for o in outs]
        return rc, out, got, d

    def pair(self, name, files, star, argv, outs, undo, rc=0, console=None):
        """곧은 판(files)과 끼운 판(star 로 고친 files)의 rc 가 둘 다 `rc` 이고 산출이 같다(끼운 판은 undo 로 끼운 줄만 되돌린다).

        console 을 주면 콘솔 글에서 그 함수가 고른 줄들도 같아야 한다(그 판정이 내는 것이 콘솔 한 줄뿐인 자리)."""
        rc0, out0, a, _ = self.once(files, argv, outs)
        rc1, out1, b, _ = self.once(star(dict(files)), argv, outs)
        b = [None if x is None else undo(x) for x in b]
        why = [first_diff(x, y) for x, y in zip(a, b) if x != y]
        ok = rc0 == rc and rc1 == rc and not why and (rc != 0 or None not in a)
        if console is not None:
            c0, c1 = console(out0), console(undo(out1))
            if c0 != c1:
                ok = False
                why.append("콘솔 — 곧은 판 %r · 끼운 판 %r" % (c0, c1))
        return check(name, ok, "rc 곧은 판 %d · 끼운 판 %d(기대 %d) · %s · %s" % (rc0, rc1, rc, " ".join(out1.split())[-160:], " / ".join(why)))


# ── stabilize ────────────────────────────────────────────────────────────────────────────────────────────────────────
def stabilize_cases(B):
    cubes = text_of(EX, "matswap", "two_cubes.k")           # 솔리드뿐인 덱 — 셸 없음 · *CONTROL_CONTACT 없음
    cc1 = ["*CONTROL_CONTACT", "       0.1       0.0         2         0         1         0         1         0"]
    cc2 = ["         0         0        10         0       4.0         0         0         0"]

    def cfg(level):
        return "model: m.k\noutput: st.k\nstabilize: explicit\nlevel: %d\n" % level

    note = ["*COMMENT", "  *ELEMENT_SHELL", "       901         1         1         2         3         4"]
    B.pair("★stabilize · stab_hasShellElements — `*COMMENT` 글의 「  *ELEMENT_SHELL」 은 셸 요소가 아니다(*CONTROL_SHELL 을 안 끼운다)",
           {"m.k": cubes, "c.yaml": cfg(3)}, lambda f: dict(f, **{"m.k": put(f["m.k"], "*KEYWORD", note, after=True)}),
           ["stabilize", "c.yaml"], ["st.k"], lambda t: drop(t, note))

    one = put(cubes, "*END", cc1)
    note = ["*COMMENT", "  *CONTROL_CONTACT", "  card one of the vendor deck stays as it was given"]
    B.pair("★stabilize · stab_ensureControlContactCard2 — Card 2 는 진짜 `*CONTROL_CONTACT` 에 붙는다(앞 주석 글의 「  *CONTROL_CONTACT」 가 아니라)",
           {"m.k": one, "c.yaml": cfg(6)}, lambda f: dict(f, **{"m.k": put(f["m.k"], "*CONTROL_CONTACT", note)}),
           ["stabilize", "c.yaml"], ["st.k"], lambda t: drop(t, note))

    two = put(cubes, "*END", cc1 + cc2)
    note = ["*COMMENT", "  *CONTROL_CONTACT", "  card one of the vendor deck stays as it was given",
            "  card two holds nsbcs and xpene which the stabilize level tunes"]
    B.pair("★stabilize · stab_patchControlFieldN — 진짜 `*CONTROL_CONTACT` 의 Card 2 를 고친다(앞 주석 글의 둘째 줄이 아니라)",
           {"m.k": two, "c.yaml": cfg(6)}, lambda f: dict(f, **{"m.k": put(f["m.k"], "*CONTROL_CONTACT", note)}),
           ["stabilize", "c.yaml"], ["st.k"], lambda t: drop(t, note))


# ── ale ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
def ale_cases(B):
    deck = text_of(EX, "ale", "explicit.k")                 # 파트 1 · 2 는 SECID 1, 파트 3 · 4 · 5 · 10 은 SECID 2(제목 없는 *SECTION_SOLID)
    alone = "model: m.k\noutput: a.k\nale_parts:\n" + "".join("  - pid: %d\n    material: %s\n" % pm for pm in
                                                               ((3, "air"), (4, "water"), (5, "air"), (10, "electrolyte")))
    shared = "model: m.k\noutput: a.k\nale_parts:\n  - pid: 3\n    material: air\n"
    sec2 = "         2         1"                           # 진짜 *SECTION_SOLID SECID 2 의 데이터 줄
    part3 = "Air domain"

    note = ["*COMMENT", "  *PART", "  ghost part that only this note names", "        99         2         3         0         0         0         0         0"]
    B.pair("★ale · ale_buildPartMap — `*COMMENT` 글의 「  *PART」 는 파트가 아니다(SECID 2 를 ALE 밖 파트가 함께 쓴다고 보지 않는다 — 섹션을 복제하지 않고 고친다)",
           {"m.k": deck, "c.yaml": alone}, lambda f: dict(f, **{"m.k": put(f["m.k"], "*KEYWORD", note, after=True)}),
           ["ale", "c.yaml"], ["a.k"], lambda t: drop(t, note))

    note = ["*COMMENT", "  *SECTION_SOLID", sec2]
    B.pair("★ale · ale_modifySectionElform — 진짜 `*SECTION_SOLID` 의 ELFORM 을 고친다(앞 주석 글의 「  *SECTION_SOLID」 줄이 아니라)",
           {"m.k": deck, "c.yaml": alone}, lambda f: dict(f, **{"m.k": put(f["m.k"], "*SECTION_SOLID", note)}),
           ["ale", "c.yaml"], ["a.k"], lambda t: drop(t, note))

    note = ["*COMMENT", "  *SECTION_SOLID", sec2 + "         7"]
    B.pair("★ale · ale_duplicateSection — 함께 쓰는 섹션의 사본은 진짜 `*SECTION_SOLID` 에서 뜬다(앞 주석 글의 줄 — AET 7 — 이 아니라)",
           {"m.k": deck, "c.yaml": shared}, lambda f: dict(f, **{"m.k": put(f["m.k"], "*SECTION_SOLID", note)}),
           ["ale", "c.yaml"], ["a.k"], lambda t: drop(t, note))

    note = ["*COMMENT", "  *PART", "  " + part3 + " as the vendor deck had it", "         3         2         3         0         0         0         0         0"]
    B.pair("★ale · ale_updatePartField — 진짜 `*PART` 의 SECID · MID · EOSID · HGID 를 고친다(앞 주석 글의 「  *PART」 줄이 아니라)",
           {"m.k": deck, "c.yaml": shared}, lambda f: dict(f, **{"m.k": put(f["m.k"], "*PART", note)}),
           ["ale", "c.yaml"], ["a.k"], lambda t: drop(t, note))


# ── matdb ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def matdb_cases(B):
    cubes = text_of(EX, "matswap", "two_cubes.k")           # MAT 둘(Steel_Top MID 1 · Steel_Bottom MID 2) · 파트 둘 · 열 카드 없음
    part1 = "         1         1         1         0         1         0         0         0"
    part2 = "         2         2         2         0         2         0         0         0"
    part1t, part2t = part1[:70] + "%10d" % 1, part2[:70] + "%10d" % 1   # 여덟째 칸(TMID)을 1 로
    th1 = ["*MAT_THERMAL_ISOTROPIC", "$     TMID       TRO     TGRLC    TGMULT      TLAT      HLAT",
           "         1 7.850E-09       0.0       0.0       0.0       0.0", "$       HC        TC", " 4.500E+08      50.0"]

    def db(set_title="Steel_Top_parts"):
        """시험 DB — 재질 하나(열쇠 700 · 이름 Steel_Top). 규칙 `match: "Steel_Top"` 이 모델의 MID 1(제목 Steel_Top)만 맞춘다."""
        return json.dumps({"materials": {"700": {
            "name": "Steel_Top", "tag": "STLTOP_DB", "category": "metal", "mat_type": "MAT_ELASTIC",
            "damping": {"zeta": 0.0, "alpha": 30.0, "beta": 0.0},
            "cards_structural": {"MAT_ELASTIC": "\n".join([
                "*MAT_ELASTIC_TITLE", "Steel_Top from the test DB",
                "$      MID       RHO         E        PR",
                "       700 7.800E-09  200000.0    0.3000"])},
            "card_thermal": "\n".join([
                "*MAT_THERMAL_ISOTROPIC_TITLE", "Steel_Top thermal from the test DB",
                "$     TMID       TRO     TGRLC    TGMULT      TLAT      HLAT",
                "       700 7.800E-09       0.0       0.0       0.0       0.0",
                "$       HC        TC",
                " 4.600E+08      45.0"]),
            "card_damping": "\n".join([
                "*SET_PART_LIST_TITLE", set_title,
                "$      SID       DA1       DA2       DA3       DA4",
                "    800700       0.0       0.5       0.0       0.0",
                "$     PID1      PID2      PID3      PID4      PID5      PID6      PID7      PID8",
                "         0         0         0         0         0         0         0         0",
                "*DAMPING_PART_MASS_SET",
                "$     PSID      LCID    VALDMP      FLAG",
                "    800700         0 3.000e+01         1"]),
        }}}, indent=1)

    def cfg(thermal=False, preset=None):
        return ("model: m.k\noutput: md.k\ndatabase: db.json\nmat_type: MAT_ELASTIC\n" + ("thermal: true\n" if thermal else "")
                + ("damping_preset: %s\n" % preset if preset else "") + "materials:\n  - match: \"Steel_Top\"\n")

    # thermal 꺼짐 — 맞춘 MID 1 의 옛 열 카드(TMID 1)는 파트 1 의 TMID 가 가리켜 남는다
    kept = put(cubes.replace(part1, part1t), "*END", th1)
    star, undo = retitle("m.k", "Cube_1", "  *Cube_1")
    B.pair("★matdb · md_partThermalRefs — 제목이 「  *Cube_1」 인 `*PART` 도 파트다(그 TMID 가 가리키는 열 카드를 지우지 않는다)",
           {"m.k": kept, "db.json": db(), "c.yaml": cfg()}, star, ["matdb", "c.yaml"], ["md.k"], undo)

    # thermal 켬 — 안 맞춘 MID 2 의 파트도 TMID 1 을 가리켜 옛 열 카드가 남고, MID 1 의 새 열 카드는 새 TMID 를 받는다
    both = put(cubes.replace(part1, part1t).replace(part2, part2t), "*END", th1)
    note = ["*COMMENT", "  *MAT_THERMAL_ISOTROPIC", "        77 is the thermal number the vendor deck once used"]
    B.pair("★matdb · md_thermalTmids(바깥) — `*COMMENT` 글의 「  *MAT_THERMAL_ISOTROPIC」 뒤 번호 77 은 쓴 TMID 가 아니다(새 TMID 는 2)",
           {"m.k": both, "db.json": db(), "c.yaml": cfg(thermal=True)},
           lambda f: dict(f, **{"m.k": put(f["m.k"], "*KEYWORD", note, after=True)}),
           ["matdb", "c.yaml"], ["md.k"], lambda t: drop(t, note))

    spare = ["*MAT_THERMAL_ISOTROPIC_TITLE", "Spare_thermal", "        50 7.850E-09       0.0       0.0       0.0       0.0", " 4.500E+08      50.0"]
    star, undo = retitle("m.k", "Spare_thermal", "  *Spare_thermal")
    B.pair("★matdb · md_thermalTmids(안쪽) — 제목이 「  *Spare_thermal」 인 열 카드의 TMID 50 도 쓴 번호다(새 TMID 는 51)",
           {"m.k": put(both, "*END", spare), "db.json": db(), "c.yaml": cfg(thermal=True)}, star, ["matdb", "c.yaml"], ["md.k"], undo)

    # 감쇠 프리셋 — DB 감쇠 카드의 `*DAMPING_PART_MASS_SET` 데이터 줄 alpha 만 다시 잰다
    undo = lambda t: t.replace("\n  *DAMPING_PART_MASS_parts\n", "\nSteel_Top_parts\n")
    B.pair("★matdb · md_substituteDampingCard — DB 감쇠 카드의 세트 제목 「  *DAMPING_PART_MASS_parts」 는 감쇠 키워드가 아니다(세트 줄의 DA2 를 alpha 로 고쳐 쓰지 않는다)",
           {"m.k": cubes, "db.json": db(), "c.yaml": cfg(preset="smartphone_drop")},
           lambda f: dict(f, **{"db.json": db("  *DAMPING_PART_MASS_parts")}), ["matdb", "c.yaml"], ["md.k"], undo)

    note = ["*COMMENT", "  *MAT_THERMAL_ISOTROPIC", "         1 is the steel number this note talks about", "  the second line of the note stays as well"]
    B.pair("★matdb · applyMatdb(열 카드 걷기) — `*COMMENT` 글의 「  *MAT_THERMAL_ISOTROPIC」 은 열 카드가 아니다(맞춘 MID 를 적은 주석 글을 지우지 않는다)",
           {"m.k": cubes, "db.json": db(), "c.yaml": cfg()},
           lambda f: dict(f, **{"m.k": put(f["m.k"], "*KEYWORD", note, after=True)}),
           ["matdb", "c.yaml"], ["md.k"], lambda t: drop(t, note))


# ── assemble 잡것(파트 변종 번호 · 정의 번호 · 재질 카드 도우미 둘 · 점탄성 자동 VC 둘 · elform 2차 셸 짐작) ──────────────────
def asm_cases(B):
    def card(*v):
        return "".join("%10s" % x for x in v)

    hexes = text_of(EX, "disconnect", "two_hex_2part.k")   # 육면체 둘 · 파트 1 · 2(PID 3 은 없다)
    variant = ["*PART_CONTACT", "contact part", card(3, 1, 1), card("0.0", "0.0", "0.0", "0.0", "0.0", 0, "0.0", "0.0")]
    star, undo = retitle("m.k", "contact part", "  *contact part")
    B.pair("★assemble · cur_scanPartVariantIds — 제목이 「  *contact part」 인 `*PART_CONTACT` 의 PID 3 도 쓴 번호다(disconnect czm 의 접착 파트는 PID 4)",
           {"m.k": put(hexes, "*END", variant),
            "c.yaml": "base_model: m.k\noutput: out\noperations:\n  - type: disconnect\n    mode: czm\n    target_pid: 0\n"},
           star, ["assemble", "c.yaml"], ["out.k"], undo)

    # battery 는 기준 덱과 겹치는 번호 족을 옮긴다 — 기준 덱의 곡선 9001 이 제목 있는 블록이어도 그 번호를 피한다(배터리 덱의 곡선이 18002 부터)
    bat = re.sub(r"^output:.*$", "output: bt", text_of(EX, "battery", "swell", "stacked", "stacked_swell.yaml"), count=1, flags=re.M)
    box = ["*KEYWORD", "*NODE"] + ["%8d%16.4f%16.4f%16.4f" % (i + 1, i % 2, (i // 2) % 2, i // 4) for i in range(8)]
    box += ["*ELEMENT_SOLID", "%8d%8d%s" % (1, 1, "".join("%8d" % n for n in range(1, 9))),
            "*PART", "p", card(1, 1, 1), "*SECTION_SOLID", card(1, 1), "*MAT_ELASTIC", "         1   7.85E-9    210000       0.3",
            "*DEFINE_CURVE_TITLE", "ramp curve", card(9001), "%20.1f%20.1f" % (0, 0), "%20.1f%20.1f" % (1, 1), "*END"]
    star, undo = retitle("box.k", "ramp curve", "  *ramp curve")
    B.pair("★assemble · ma_definedIdsIn — 제목이 「  *ramp curve」 인 `*DEFINE_CURVE_TITLE` 의 번호 9001 도 쓴 번호다(battery 덱의 곡선이 그 번호를 피한다)",
           {"box.k": "\n".join(box) + "\n", "bat.yaml": bat,
            "a.yaml": "base_model: box.k\noutput: ba\noperations:\n  - type: battery\n    config: bat.yaml\n"},
           star, ["assemble", "a.yaml"], ["ba.k", "bt_tier0_phase1.k"], undo)

    # restack 층 재질 카드(YAML 블록 글 — 들여쓰기 10 칸이 카드의 1열)
    base = text_of(EX, "replace_test", "restack_base.k")
    restack = text_of(EX, "replace_test", "assemble_restack_test.yaml")
    elastic = ("          *MAT_ELASTIC\n          $#     mid        ro         e        pr\n"
               "              MID001  7.85E-09  2.10E+05       0.3\n")
    if restack.count(elastic) != 2:
        raise SystemExit("닻 줄이 없다(사례가 낡았다) — restack 예제의 층 1 · 3 재질 카드")
    titled = restack.replace(elastic, "          *MAT_ELASTIC_TITLE\n          MAT_ELASTIC_TITLE steel\n" + elastic.split("\n", 1)[1], 1)
    star, undo = retitle("r.yaml", "          MAT_ELASTIC_TITLE steel", "            *MAT_ELASTIC_TITLE steel",
                         shown=("MAT_ELASTIC_TITLE steel", "  *MAT_ELASTIC_TITLE steel"))
    B.pair("★restack · matFindDataLines — 재질 카드의 제목 「  *MAT_ELASTIC_TITLE steel」 은 둘째 `_TITLE` 키워드가 아니다(제목 줄을 더 끼우지 않는다)",
           {"restack_base.k": base, "r.yaml": titled}, star, ["assemble", "r.yaml"], ["restack_result.k"], undo)

    nomat = restack.replace(elastic, "          *COMMENT\n            MAT_ELASTIC\n              MID001  7.85E-09  2.10E+05       0.3\n", 1)
    star, undo = retitle("r.yaml", "            MAT_ELASTIC", "            *MAT_ELASTIC")
    B.pair("★restack · matCardFillMissingTitles — 1열 `*MAT` 줄 없는 material_card 의 「  *MAT_ELASTIC」 글은 재질 키워드가 아니다(거절 까닭 「no *MAT keyword line」 · rc 1)",
           {"restack_base.k": base, "r.yaml": nomat}, star, ["assemble", "r.yaml"], ["restack_result.k"], undo, rc=1,
           console=lambda out: [l for l in out.split("\n") if l.startswith("[ERROR]")])

    # czm_auto — 셸 층(PSA)의 점탄성 카드에서 Prony 항을 읽어 접촉 카드의 VC 칸을 셈한다
    def czm(card_text):
        return ("base_model: restack_base.k\noutput: rs\n\noperations:\n  - type: restack\n    target_pid: 1\n    direction: auto\n"
                "    element_type: solid\n    interface_contact: czm_auto\n    drop_height: 1000.0\n    czm_normal: 50.0\n    czm_shear: 30.0\n"
                "    layers:\n      - thickness: 0.45\n        material_card: |\n" + elastic +
                "      - thickness: 0.1\n        element_type: shell\n        num_elements: 1\n        material_card: |\n" + card_text +
                "      - thickness: 0.45\n        material_card: |\n" + elastic.replace("MID001", "MID003"))
    general = ("          *MAT_GENERAL_VISCOELASTIC_TITLE\n          MAT_VISCOELASTIC family note\n"
               "          $#     mid        ro      bulk       pcf        ef      tref         a         b\n"
               "              MID002 1.100E-09 8.000E+02       0.0       0.0       0.0       0.0       0.0\n"
               "          $#    lcid        nt    bstart     tramp     lcidk       ntk   bstartk    trampk\n"
               "                   0         0       0.0       0.0         0         0       0.0       0.0\n"
               "          $#      gi     betai        ki    betaki\n"
               + "".join("           %s %s %s %s\n" % r for r in (("2.000E+00", "1.000E+00", "5.000E+01", "1.000E+00"),
                                                                ("5.000E+00", "1.000E+01", "1.000E+02", "1.000E+01"),
                                                                ("1.500E+01", "1.000E+02", "2.500E+02", "1.000E+02"),
                                                                ("4.000E+01", "1.000E+03", "4.500E+02", "1.000E+03"),
                                                                ("1.000E+02", "1.000E+04", "3.500E+02", "1.000E+04"))))
    star, undo = retitle("r.yaml", "          MAT_VISCOELASTIC family note", "            *MAT_VISCOELASTIC family note",
                         shown=("MAT_VISCOELASTIC family note", "  *MAT_VISCOELASTIC family note"))
    B.pair("★restack · parsePronyShear(키워드 줄) — 제목 「  *MAT_VISCOELASTIC family note」 는 둘째 점탄성 키워드가 아니다(Prony 다섯 항의 VC 그대로)",
           {"restack_base.k": base, "r.yaml": czm(general)}, star, ["assemble", "r.yaml"], ["rs.k"], undo)

    simple = ("          *MAT_VISCOELASTIC_TITLE\n          PSA adhesive\n"
              "          $#     mid        ro      bulk        g0        gi      beta\n"
              "                  12 1.100E-09 8.000E+02 1.000E+02 1.000E+01 1.000E+04\n")
    star, undo = retitle("r.yaml", "          PSA adhesive", "            *PSA adhesive", shown=("PSA adhesive", "  *PSA adhesive"))
    B.pair("★restack · parsePronyShear(데이터 줄 세기) — 제목 「  *PSA adhesive」 도 카드의 한 줄로 센다(제목 꼴이 VC 를 바꾸지 않는다)",
           {"restack_base.k": base, "r.yaml": czm(simple)}, star, ["assemble", "r.yaml"], ["rs.k"], undo)

    # elform — 셸 블록 안 토큰 9 개 넘는 줄을 2차 셸(QUAD8 · TRIA6)로 짐작해 내림 모드를 고른다
    tria = text_of(EX, "elform", "simple_tria.k")
    shell = "*ELEMENT_SHELL\n$#   eid     pid      n1      n2      n3      n4\n       1       1       1       2       3       3\n"
    if shell not in tria:
        raise SystemExit("닻 줄이 없다(사례가 낡았다) — simple_tria.k 의 셸 카드")
    thick = tria.replace(shell, "*ELEMENT_SHELL_THICKNESS\n" + shell.split("\n", 1)[1] +
                         "$#        thic1           thic2           thic3           thic4\n             0.8             0.9             1.0             0.0\n")
    note = ["*COMMENT", "  *ELEMENT_SHELL", "  the vendor list once held eight node numbers on this row per shell"]
    B.pair("★elform · applyElform — `*COMMENT` 글의 「  *ELEMENT_SHELL」 뒤 긴 줄은 2차 셸이 아니다(내림 모드로 삼각 셸의 두께 줄을 고쳐 쓰지 않는다)",
           {"m.k": thick, "c.yaml": "base_model: m.k\noutput: o\noperations:\n  - type: elform\n    target_pid: 1\n    target_elform: 2\n"},
           lambda f: dict(f, **{"m.k": put(f["m.k"], "*KEYWORD", note, after=True)}), ["assemble", "c.yaml"], ["o.k"], lambda t: drop(t, note))


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    top = tempfile.mkdtemp(prefix="istar3_")
    try:
        B = Bench(binary, top)
        stabilize_cases(B)
        ale_cases(B)
        matdb_cases(B)
        asm_cases(B)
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
