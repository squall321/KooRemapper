#!/usr/bin/env python3
"""요소→파트·파트→섹션·재질 참조와 **망가진 `*CONTACT_` 카드** 를 `info` 가 보는가 (P1-6).

왜 이 시험이 있나 (2026-09-26):

  `checkSetReferences` 는 **세트만** 봤다. 그래서 요소가 없는 파트를 가리키는 덱이,
  파트가 없는 섹션을 가리키는 덱이 `info` 에서 통째로 통과했다. LS-DYNA 는 그 덱에서
  키워드 단계에서 즉사한다. 특히 P1-2 이전의 `convert` 는 파트를 못 읽으면 PID 자리에
  **`-1` 을 써 냈고**, `info` 는 그 덱을 `[OK]` 로 통과시켰다 — 그 구멍이 이 시험의 A-5 다.

이 시험의 절반은 **오탐이 없는지**다. 오탐을 한 번 내면 사람은 보고를 통째로 무시한다.
그래서 리포의 실제 덱들을 지목해 못 박아 둔다:

  · `*PART` 카드2 의 칸이 어긋난 덱(2026-12-22 부터 `restack_result.k` 의 카드를 옛 꼴로 되돌려 짓는다 — 예제 덱은 바로잡았다) — 읽는 쪽(`KFileReader::parsePartSection`)
    처럼 **자유형식 토큰을 먼저** 보지 않으면 SECID 가 빈칸으로 읽혀 그 파트가 '정의된 적 없다'
    가 되고, 그 파트를 쓰는 요소 전부가 가짜 미정의 참조로 뜬다. 실제로 그렇게 떴다.
  · 파트 표가 아예 없는 메시 조각(`arc30_flat.k`) — 대조할 표가 없으니 조용해야 한다.
  · 반대로 진짜 결함인 덱은 **계속 보고해야** 한다(B 묶음). 이 덱들은 고치지 않는다 —
    픽스처를 고치면 이 시험이 무엇을 지키는지 알 수 없게 된다.

  요소의 갈래(셸 · 솔리드 · 두께 셸 · 보)와 섹션 카드의 갈래가 다르면 의심 줄로 말하는지도 본다(G 묶음 · 2026-12-28).

`info` 의 rc 는 이 검사와 무관하게 0 이어야 한다 — 상위 파이프라인이 그렇게 기대한다.

usage: test_element_part_references.py <KooRemapper 바이너리>
"""
import os
import re
import subprocess
import sys
import tempfile

FAILS = []
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))

# 리포 실제 덱 — (경로, 이 검사가 조용해야 하나, 왜)
QUIET = [
    ("examples/replace_test/restack_result.k",
     "파트 1·2 가 모두 정의돼 있다"),
    ("examples/replace_test/base_model_3part.k",
     "파트 1·2·3 이 전부 정의돼 있다"),
    ("examples/arc30/arc30_flat.k",
     "*PART 가 하나도 없는 메시 조각 — 대조할 표가 없다"),
    ("examples/indent/small/block.k",
     "평범한 온전한 덱"),
    # ⚠ 이 둘은 처음에 **진짜 결함으로 잘못 세었다.** `*SECTION_SOLID` 하나 아래 섹션 1·2 가,
    # `*MAT_ELASTIC` 하나 아래 재질 1·2 가 있다 — 매뉴얼이 "Card Sets. For each section,
    # include one set of data cards. This input ends at the next keyword" 라고 못 박아 둔 형태다.
    # 블록의 첫 카드만 읽으면 둘째 정의가 안 보여 그 파트가 미정의 참조로 뜬다.
    ("examples/wrap/cylinder_2layer.k",
     "한 키워드 아래 정의가 여러 장 — 섹션 1·2 와 재질 1·2 가 모두 정의돼 있다"),
    ("examples/wrap/cylinder_wrapped.k",
     "같은 형태 + *INCLUDE 가 있어 더더욱 단정할 수 없다"),
]
# ★**누락 축의 재고** — 리포의 추적 덱 전수에서 이 검사가 실제로 보고하는 덱 **전부**를
#   이름으로 적는다(2026-10-15 실측: 추적 496장 중 41장).
#
#   왜 이름으로 적나 — 전에는 아래 `LOUD` 한 장뿐이었다. 오탐 축(`QUIET`)은 7장으로 촘촘한데
#   **진짜를 못 보게 되는 쪽**은 1/41 만 잠겨 있었다. 검출이 조용히 멎어도 40장은 아무도
#   빨갛게 만들지 않는다 — `3a84739`(오탐 2장을 회귀가 지키고 있던 사고)의 **거울상**이다.
#
#   양방향으로 본다. 여기 있는데 조용해지면 **검출이 멎은 것**이고, 여기 없는데 보고되면
#   **새 결함 덱이 들어온 것**이다(둘 다 사람이 봐야 한다 — 목록을 고치든 덱을 고치든).
DEFECT_DECKS = [
    # StepForge 이월 조각(apply_carryover_plan 의 입력) — 받는 덱의 SECID · MID 를 가리키는 꼴이 계약이다(조각 안에 섹션 ·
    # 물성 카드가 없다). 혼자서는 「참조가 없다」 로 보이는 것이 맞다 — 덱이 아니라 받는 덱에 넣을 조각이다(11-07).
    "examples/apply_carryover_plan/fragment_4.k",
    "examples/apply_carryover_plan/fragment_5.k",
    "examples/apply_carryover_plan/fragment_6.k",
    "examples/extract-parts/part2_include.k",
    "examples/offset/01_basic_result.k",
    "examples/offset/02_multi_layer_result.k",
    "examples/offset/03_tshell_result.k",
    "examples/offset/04_shell_result.k",
    "examples/offset/05_normal_result.k",
    "examples/offset/06_czm_result.k",
    "examples/offset/07_contact_result.k",
    "examples/offset/08_local_normals_result.k",
    "examples/offset/09_region_result.k",
    "examples/offset/10_variable_thickness_result.k",
    "examples/offset/11_combined_result.k",
    "examples/offset/12_dual_prestress_result.k",
    "examples/offset/solid_tied_result.k",
    "examples/squeeze_interference/assembled_result.k",
    "examples/squeeze_interference/interference_model.k",
    "examples/squeeze_interference/interference_squeezed.k",   # 위 덱의 산출 — 2026-12-26 에 다시 만들어 *PART 카드가 남는다(전 파일엔 없었다)
    "materials/test_matdb_pidmid.k",
    "materials/test_matdb_pidmid_result.k",
    "test_data/missing_mat_test_bent.k",
    "test_data/sample_packed.k",
    "test_data/sample_two_line_element.k",
    "test_data/sample_two_line_lf.k",
    "tests/offset/comprehensive_test_result.k",
    "tests/offset/local_normal_result.k",
    "tests/offset/region_bbox_result.k",
    "tests/offset/region_node_range_result.k",
    "tests/offset/regression/01_solid_tied.k",
    "tests/offset/regression/02_tshell_multi.k",
    "tests/offset/regression/03_shell_offset.k",
    "tests/offset/regression/04_czm_mode.k",
    "tests/offset/regression/05_contact_mode.k",
    "tests/offset/regression/06_dual_prestress.k",
    "tests/offset/regression/07_normal_direction.k",
    "tests/offset/regression/08_multi_layer_solid.k",
    "tests/offset/test_negative_normal_result.k",
    "tests/offset/test_negative_z_result.k",
    "tests/offset/variable_thickness_result.k",
    "tests/offset_shell_result.k",
    "tests/offset_test_result.k",
    "tests/offset_tshell_result.k",
    "tools/regress/data/apply_carryover_plan/live_v2_decided/fragment_4.k",   # 새 파트를 정한 판 2 실물의 이월 조각 — 위와 같은 까닭
    "tools/regress/data/apply_carryover_plan/live_v2_decided/fragment_5.k",
    "tools/regress/data/apply_carryover_plan/stepforge_revision/shallow-spc/fragment_6.k",   # 합성 개정의 이월 조각 — 같은 까닭
    "tools/regress/data/apply_carryover_plan/live_v2_decided/fragment_6.k",
    "tools/regress/data/apply_carryover_plan/live_v2_mesh/fragment_1.k",   # 판 2 실물(메시 덱 f8ff42845904)의 이월 조각 — 위와 같은 까닭
    "tools/regress/data/apply_carryover_plan/mesh12/fragment_1.k",     # 이월 조각 — 위와 같은 까닭
    "tools/regress/data/apply_carryover_plan/mesh12/fragment_11.k",
    "tools/regress/data/apply_carryover_plan/mesh12/fragment_13.k",
    "tools/regress/data/apply_carryover_plan/mesh12/fragment_14.k",
    "tools/regress/data/apply_carryover_plan/mesh12/fragment_4.k",
]

# 진짜 결함이 있는 리포 덱 — 계속 보고해야 한다(여기는 **메시지**까지 본다)
LOUD = [
    ("examples/squeeze_interference/interference_model.k", r"\*PART: 섹션 1",
     "*SECTION 이 덱에 아예 없는데 파트 둘이 섹션 1 을 가리킨다"),
]

CLEAN = """*KEYWORD
*PART
cube
       7       1       1
*SECTION_SOLID
       1       1
*MAT_ELASTIC
       1 7.85E-9  210000     0.3
*NODE
       1     0.0     0.0     0.0
       2     1.0     0.0     0.0
       3     1.0     1.0     0.0
       4     0.0     1.0     0.0
       5     0.0     0.0     1.0
       6     1.0     0.0     1.0
       7     1.0     1.0     1.0
       8     0.0     1.0     1.0
*ELEMENT_SOLID
       1       7       1       2       3       4       5       6       7       8
*END
"""
ELEM_LINE = "       1       7       1       2       3       4       5       6       7       8"


def check(name, cond, detail=""):
    print("  %-70s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s%s" % (name, ("   " + detail.strip()[:400]) if detail else ""))


def info(binary, path):
    p = subprocess.run([binary, "info", path], capture_output=True, text=True, timeout=600)
    return p.returncode, p.stdout + p.stderr


def reports(out):
    """이 검사가 낸 줄만 — `*PART:` · `*PART_CONTACT:` … / `*ELEMENT:` 로 시작하는 것."""
    return [l.strip() for l in out.splitlines() if re.search(r"^\s+line \d+ \*(PART[A-Z_]*|ELEMENT):", l)]


def widen_to_i10(text, pid_override=None):
    """8칸 덱을 I10 덱으로 다시 쓴다. 제목줄은 건드리지 않는다."""
    out, in_elem = [], False
    for ln in text.split("\n"):
        if ln.startswith("*KEYWORD"):
            out.append("*KEYWORD I10=Y")
            continue
        if ln.startswith("*ELEMENT_SOLID"):
            in_elem = True
            out.append(ln)
            continue
        if ln.startswith("*"):
            in_elem = False
            out.append(ln)
            continue
        if not ln.strip() or not ln[:8].strip().lstrip("-").isdigit():
            out.append(ln)
            continue
        f = [x for x in (ln[i:i + 8].strip() for i in range(0, len(ln), 8)) if x]
        if in_elem and pid_override is not None:
            f[1] = str(pid_override)
        out.append("".join(x.rjust(10) for x in f))
    return "\n".join(out)


INERTIA = "%10d%10d%10d\n         3         4         5         6\n       1.0       0.0       0.0       1.0       0.0       1.0\n         9         9         9"


def part_as(kw, cards):
    """CLEAN 의 *PART 하나를 옵션 꼴 kw 와 그 카드로 바꾼 덱"""
    assert CLEAN.count("*PART\ncube\n       7       1       1") == 1
    return CLEAN.replace("*PART\ncube\n       7       1       1", kw + "\ncube\n" + cards)


def main():
    if len(sys.argv) < 2:
        print("usage: test_element_part_references.py <KooRemapper 바이너리>")
        return 2
    binary = os.path.abspath(sys.argv[1])
    if not os.path.exists(binary):
        print("binary not found: " + binary)
        return 2
    d = tempfile.mkdtemp(prefix="elempart_")

    def write(name, text):
        p = os.path.join(d, name)
        open(p, "w", newline="\n").write(text)
        return p

    print("[A 심은 결함을 잡는다]")
    cases = [
        ("A-1 요소가 없는 파트를 가리킨다",
         CLEAN.replace(ELEM_LINE, ELEM_LINE.replace("       7", "      99", 1)),
         r"\*ELEMENT: 파트 99"),
        ("A-2 파트가 없는 섹션을 가리킨다",
         CLEAN.replace("       7       1       1", "       7      55       1"),
         r"\*PART: 섹션 55"),
        ("A-3 파트가 없는 재질을 가리킨다",
         CLEAN.replace("       7       1       1", "       7       1      66"),
         r"\*PART: 재질 66"),
        ("A-4 I10 덱에서도 칸을 따라 읽는다",
         widen_to_i10(CLEAN, pid_override=99),
         r"\*ELEMENT: 파트 99"),
        ("A-5 요소 PID 가 -1 이다 (P1-2 의 convert 가 실제로 써 낸 값)",
         CLEAN.replace(ELEM_LINE, ELEM_LINE.replace("       7", "      -1", 1)),
         r"\*ELEMENT: 파트 -1"),
        # 옵션 꼴 *PART 의 섹션 · 재질과 *PART_COMPOSITE 의 층 재질(2026-12-26 — 예전엔 보지 않아 matswap 이 섹션을 지운 덱이 「참조 무결성 OK」 였다)
        ("A-6 *PART_CONTACT 의 파트가 없는 섹션을 가리킨다", part_as("*PART_CONTACT", "%10d%10d%10d\n%10s%10s" % (7, 55, 1, "0.2", "0.1")), r"\*PART_CONTACT: 섹션 55"),
        ("A-7 *PART_INERTIA 의 둘째 파트가 없는 재질을 가리킨다",
         part_as("*PART_INERTIA", INERTIA % (7, 1, 1) + "\nsecond\n" + INERTIA % (8, 1, 66)), r"\*PART_INERTIA: 재질 66"),
        ("A-8 *PART_COMPOSITE 의 둘째 층이 없는 재질을 가리킨다",
         part_as("*PART_COMPOSITE", "%10d%10d\n%10d%10s%10s%10s%10d%10s%10s" % (7, 2, 1, "0.1", "0.0", "", 66, "0.1", "90.0")), r"\*PART_COMPOSITE: 재질 66"),
    ]
    for i, (name, text, pat) in enumerate(cases):
        p = write("a%d.k" % i, text)
        rc, out = info(binary, p)
        hits = reports(out)
        check(name, any(re.search(pat, h) for h in hits), "보고=%r" % hits)
        check("   " + name.split()[0] + " rc 는 0 이다", rc == 0, out[-300:])

    print("[B 온전한 덱에는 조용하다 — 합성]")
    p = write("clean.k", CLEAN)
    rc, out = info(binary, p)
    check("B-1 온전한 8칸 덱", reports(out) == [], out)
    p = write("clean_i10.k", widen_to_i10(CLEAN))
    rc, out = info(binary, p)
    check("B-2 온전한 I10 덱", reports(out) == [], out)
    # PID 칸이 비었다 — 못 읽은 것이므로 단정하지 않는다(0 과 구별할 수 없다)
    p = write("pid_blank.k", CLEAN.replace(ELEM_LINE, "       1               1       2       3       4       5       6       7       8"))
    rc, out = info(binary, p)
    check("B-3 PID 칸이 비면 단정하지 않는다", reports(out) == [], out)
    check("   B-3 그래도 '검사하지 않았다' 고 말한다", "검사하지 않은 자리" in out, out[-400:])

    # `*MAT_ADD_*` 는 **재질을 새로 만들지 않는다** — 기존 MID 를 꾸민다. 정의 집합에 넣으면
    # 없는 재질을 있다고 말한다.
    p = write("mat_add.k", CLEAN.replace("       7       1       1", "       7       1      66")
                                .replace("*NODE", "*MAT_ADD_THERMAL_EXPANSION\n      66     1.0E-5\n*NODE", 1))
    rc, out = info(binary, p)
    check("B-4 *MAT_ADD_ 는 재질 정의가 아니다", any(re.search(r"\*PART: 재질 66", h) for h in reports(out)),
          "보고=%r" % reports(out))

    # 칸을 **꽉 채운** 덱 — 공백이 없어 자유형식 분해가 실패하고 고정폭 폴백으로 온다.
    # 그 폴백이 칸을 다듬지 않으면 PID 를 못 읽어 파트가 통째로 사라진다(M1 이 드러낸 길).
    # SECID 가 8자리여서 PID 칸에 **붙는다** → 공백 토큰이 2개뿐이라 고정폭 폴백으로 간다.
    # 그 폴백이 칸을 다듬지 않으면 PID 를 -1 로 읽어 파트 7 이 통째로 사라지고, 그 파트를 쓰는
    # 요소가 가짜 미정의 참조로 뜬다. 파트 8 을 같이 둬야 '파트 표가 아예 없다' 는 빠져나갈
    # 구멍이 막힌다 — 표가 비면 요소 검사를 아예 안 하기 때문이다.
    packed = (CLEAN.replace("*PART\ncube\n       7       1       1",
                            "*PART\ncube\n       712345678       1\n*PART\nspare\n       8       1       1")
                   .replace("*SECTION_SOLID\n       1       1",
                            "*SECTION_SOLID\n12345678       1\n*SECTION_SOLID\n       1       1"))
    p = write("packed.k", packed)
    rc, out = info(binary, p)
    check("B-5 칸을 꽉 채운 덱도 파트를 찾는다", reports(out) == [], "보고=%r" % reports(out))

    # 한 키워드 아래 **정의가 여러 장** — 카드 세트 길이는 키워드+옵션마다 달라 우리에겐 표가
    # 없다. 그래서 정의는 넘치게 모은다(놓칠 뿐, 없는 것을 있다고 말하지 않는다).
    multi = (CLEAN.replace("*SECTION_SOLID\n       1       1",
                           "*SECTION_SOLID\n       1       1\n       2       1")
                  .replace("*MAT_ELASTIC\n       1 7.85E-9  210000     0.3",
                           "*MAT_ELASTIC\n       1 7.85E-9  210000     0.3\n       2 7.85E-9  210000     0.3")
                  .replace("*PART\ncube\n       7       1       1",
                           "*PART\ncube\n       7       1       1\n*PART\nouter\n       8       2       2"))
    p = write("multi.k", multi)
    rc, out = info(binary, p)
    check("B-6 한 키워드 아래 둘째 정의도 본다", reports(out) == [], "보고=%r" % reports(out))

    # 온전한 옵션 꼴 — 옵션 카드의 수(마찰 · 질량 · 관성)를 파트로 읽지 않는다. 읽은 카드는 「검사하지 않은 자리」 로 세지 않는다
    for tag, text in (("*PART_CONTACT 둘", part_as("*PART_CONTACT", "%10d%10d%10d\n%10s%10s\nsecond\n%10d%10d%10d\n%10s%10s" % (7, 1, 1, "3", "4", 8, 1, 1, "5", "6"))),
                      ("*PART_INERTIA 둘", part_as("*PART_INERTIA", INERTIA % (7, 1, 1) + "\nsecond\n" + INERTIA % (8, 1, 1))),
                      ("*PART_COMPOSITE", part_as("*PART_COMPOSITE", "%10d%10d\n%10d%10s%10s%10s%10d%10s%10s" % (7, 2, 1, "0.1", "0.0", "", 1, "0.1", "90.0")))):
        rc, out = info(binary, write("opt.k", text))
        check("B-7 온전한 %s" % tag, reports(out) == [] and "검사하지 않은 자리" not in out, "보고=%r · %s" % (reports(out), out[-300:]))

    print("[C 리포의 실제 덱에 오탐이 없다]")
    for rel, why in QUIET:
        path = os.path.join(ROOT, rel)
        if not os.path.exists(path):
            check("C " + rel, False, "덱이 없다 — 시험을 고쳐라")
            continue
        rc, out = info(binary, path)
        check("C " + rel, reports(out) == [], why + " / 보고=%r" % reports(out))

    # *PART 카드2 의 칸이 어긋난 덱(SECID 자리가 빈칸) — 토큰으로 읽어야 파트 1·2 가 보인다. 예제 덱이 2026-12-22 까지 이 꼴이었다.
    right = open(os.path.join(ROOT, "examples/replace_test/restack_result.k"), encoding="utf-8").read()
    shifted, n = re.subn(r"(?m)^ {9}([12]) {9}1 {9}1(?: {9}0){5}$", r"         \1                1       1        0       0           0         0", right)
    p = write("shifted_part.k", shifted)
    rc, out = info(binary, p)
    check("C 칸이 어긋난 *PART 두 장 — 미정의로 보고하지 않는다", n == 2 and reports(out) == [], "바꾼 줄 %d · 보고=%r" % (n, reports(out)))
    # 조용한 것과 **못 본 것을 감추는 것**은 다르다 — 어긋난 카드는 세어서 말해야 한다.
    check("   C 어긋난 카드를 세어 말한다", "검사하지 않은 자리" in out, out[-400:])

    print("[D 누락 축 재고 — 추적 덱 전수에서 보고되는 집합이 그대로인가]")
    tracked = subprocess.run(["git", "ls-files", "*.k", "*.key", "*.dyn"],
                             capture_output=True, text=True, cwd=ROOT).stdout.split()
    check("D 추적 덱을 찾았다", len(tracked) > 400, "%d장" % len(tracked))
    seen, rc_bad = [], []
    for rel in tracked:
        rc, out = info(binary, os.path.join(ROOT, rel))
        if rc != 0:
            rc_bad.append("%s rc=%d" % (rel, rc))
        if reports(out):
            seen.append(rel)
    want, got = set(DEFECT_DECKS), set(seen)
    # ★`info` 의 rc 는 이 검사와 무관하게 **언제나 0** 이다(상위 파이프라인 계약).
    check("D rc 는 전수 0 이다", not rc_bad, "; ".join(rc_bad[:5]))
    check("D 검출이 멎은 덱이 없다", not (want - got),
          "조용해졌다: %s" % sorted(want - got)[:8])
    check("D 목록에 없는 새 결함 덱이 없다", not (got - want),
          "새로 보고된다: %s — 고쳤거나 목록에 더해야 한다" % sorted(got - want)[:8])

    print("[E 망가진 *CONTACT_ 카드 — 참조가 아니라 카드 자체가 깨진 축]")
    # `_ID` 덱에서 줄이 한 칸 밀리면 마찰계수가 SSID 칸에 덮어써진다(P1-4 가 그 쓰기를 고쳤다).
    # 이미 그렇게 망가진 덱을 알아보는 쪽이 이 검사다.
    ID_HEAD = "*CONTACT_TIED_SURFACE_TO_SURFACE_OFFSET_ID\n        11Contact_1\n"
    C1 = "         1         2         3         3         0         0         0         0\n"
    C2 = "       0.2       0.1       0.0       0.0       0.0         0       0.0  1.00E+20\n"
    C3 = "       1.0       1.0       0.0       0.0       1.0       1.0       1.0       1.0\n"
    dmg = [
        ("E-1 SSID 칸에 마찰계수가 덮어써졌다",
         ID_HEAD + "      0.33       0.1       3         3         0         0         0         0\n" + C2 + C3,
         r"SSID 칸에 실수 0\.33"),
        ("E-2 필수 Card 3 가 사라졌다",
         ID_HEAD + C1 + C2,
         r"필수 카드가 2장뿐입니다"),
    ]
    for i, (name, cards, pat) in enumerate(dmg):
        p = write("e%d.k" % i, CLEAN.replace("*END", cards + "*END", 1))
        rc, out = info(binary, p)
        hits = [l.strip() for l in out.splitlines() if re.search(r"^\s+line \d+ \*CONTACT", l)]
        check(name, any(re.search(pat, h) for h in hits), "보고=%r" % hits)
        check("   " + name.split()[0] + " rc 는 0 이다", rc == 0, out[-300:])
    # 온전한 `_ID` 덱은 조용해야 한다 — 여기서 오탐이 나면 `_ID` 줄을 Card 1 로 센 것이다.
    p = write("e_ok.k", CLEAN.replace("*END", ID_HEAD + C1 + C2 + C3 + "*END", 1))
    rc, out = info(binary, p)
    check("E-3 온전한 _ID 덱에는 조용하다",
          not [l for l in out.splitlines() if re.search(r"^\s+line \d+ \*CONTACT", l)], out)
    # 카드 구성이 **다른 변종**에 3장 규칙을 들이대면 안 된다. `*CONTACT_1D` 는 카드가 한 장이고
    # 3·4번째 칸이 SSTYP/MSTYP 가 아니라 ID 다 — 그 칸이 0-6 을 벗어나면 서명이 아니라고 보고
    # 검사를 접는다. 이 빗장을 빼면 이 덱이 "필수 카드가 1장뿐" 이라는 오탐으로 뜬다.
    p = write("e_1d.k", CLEAN.replace(
        "*END", "*CONTACT_1D\n         1         2        11        12\n*END", 1))
    rc, out = info(binary, p)
    check("E-4 카드 구성이 다른 변종에는 3장 규칙을 안 쓴다",
          not [l for l in out.splitlines() if re.search(r"^\s+line \d+ \*CONTACT", l)], out)

    # **빈 줄도 카드다.** Card 2·3 은 필수지만 칸을 전부 기본값으로 두는 접촉이 있어 빈 줄로
    # 적힌다. 건너뛰면 그 덱이 "필수 카드가 1장뿐" 으로 뜬다.
    p = write("e_ft.k", CLEAN.replace(
        "*END", "*CONTACT_FORCE_TRANSDUCER_PENALTY\n         1         0         2         0\n\n\n*END", 1))
    rc, out = info(binary, p)
    check("E-5 빈 Card 2·3 을 카드로 센다",
          not [l for l in out.splitlines() if re.search(r"필수 카드가", l)], out)
    # `_ID` 를 선언했는데 머리 카드가 **없는** 덱 — 우리가 한 칸 밀려 Card 2(실수가 든 줄)를
    # Card 1 로 본다. 서명 확인을 실수 검사보다 **먼저** 하지 않으면 그 덱 전부가 오탐이 된다.
    p = write("e_noid.k", CLEAN.replace("*END", ID_HEAD.split("\n")[0] + "\n" + C1 + C2 + C3 + "*END", 1))
    rc, out = info(binary, p)
    check("E-6 _ID 머리 카드가 없으면 아무 말도 하지 않는다",
          not [l for l in out.splitlines() if re.search(r"^\s+line \d+ \*CONTACT.*(실수|필수 카드)", l)], out)

    # 리포의 접촉 덱 21장 전부에 손상 보고가 없어야 한다(전수는 느리니 대표 2장을 못 박는다)
    for rel in ("examples/contact/model.k", "examples/replace_test/assembled_replace_result.k"):
        path = os.path.join(ROOT, rel)
        if not os.path.exists(path):
            check("E " + rel, False, "덱이 없다 — 시험을 고쳐라")
            continue
        rc, out = info(binary, path)
        check("E " + rel + " 에 손상 보고가 없다",
              not [l for l in out.splitlines() if re.search(r"^\s+line \d+ \*CONTACT", l)], out)

    print("[D 리포의 진짜 결함 덱은 계속 보고한다]")
    for rel, pat, why in LOUD:
        path = os.path.join(ROOT, rel)
        if not os.path.exists(path):
            check("D " + rel, False, "덱이 없다 — 시험을 고쳐라")
            continue
        rc, out = info(binary, path)
        hits = reports(out)
        check("D " + rel, any(re.search(pat, h) for h in hits), why + " / 보고=%r" % hits)

    print("[G 요소의 갈래와 섹션 카드의 갈래(2026-12-28)]")
    # 셸 파트가 두께 셸 · 솔리드 섹션을 가리키면 셸에 두께가 없다 — 예전엔 섹션이 있기만 하면 「참조 무결성 OK」 였다(all_shell 로 지은 옛 배터리 덱이 그랬다)
    SEC = {"SOLID": "*SECTION_SOLID\n%10d%10d\n", "SHELL": "*SECTION_SHELL\n%10d%10d\n       1.0       1.0       1.0       1.0\n", "TSHELL": "*SECTION_TSHELL\n%10d%10d\n",
           "BEAM": "*SECTION_BEAM\n%10d%10d\n       1.0       1.0       1.0       1.0\n", "SHELL_TITLE": "*SECTION_SHELL_TITLE\nskin\n%10d%10d\n       1.0       1.0       1.0       1.0\n",
           "ALE2D": "*SECTION_ALE2D\n%10d%10d\n"}
    ELEM = {"SOLID": ELEM_LINE, "TSHELL": ELEM_LINE, "SHELL": "       1       7       1       2       3       4", "BEAM": "       1       7       1       2       3"}

    def kinds(elems, sec, part="*PART\ncube\n%10d%10d%10d\n" % (7, 5, 1), more=""):
        """요소의 갈래들 · 섹션의 갈래로 지은 덱 → (rc, 의심 줄, 글)"""
        body = CLEAN[:CLEAN.index("*PART")] + part + SEC[sec] % (5, 2) + more + CLEAN[CLEAN.index("*MAT_ELASTIC"):CLEAN.index("*ELEMENT_SOLID")]
        for i, k in enumerate(elems):
            body += "*ELEMENT_%s\n%8d%s\n" % (k, i + 1, ELEM[k][8:])
        q = subprocess.run([binary, "info", "--strict", write("kind.k", body + "*END\n")], capture_output=True, text=True, timeout=600)
        return q.returncode, [l.strip() for l in q.stdout.splitlines() if "같은 갈래의 섹션" in l], q.stdout + q.stderr
    for elem, sec in (("SHELL", "TSHELL"), ("SHELL", "SOLID"), ("SOLID", "SHELL"), ("SOLID", "TSHELL"), ("TSHELL", "SHELL_TITLE"), ("TSHELL", "SOLID"), ("BEAM", "SHELL"), ("SOLID", "BEAM"), ("SHELL", "BEAM")):
        rc, hits, out = kinds([elem], sec)
        name = "*SECTION_" + sec.replace("_TITLE", "")
        check("G-1 ★*ELEMENT_%s 파트가 %s 를 가리킨다 — 의심 줄로 말한다(rc 0)" % (elem, name), rc == 0 and len(hits) == 1 and re.search(r"^의심 line \d+ \*PART: 파트 7 의 요소는 \*ELEMENT_%s 인데 섹션 5 의 카드는 %s " % (elem, re.escape(name)), hits[0]) and
              "의심 1건은 아래" in out, (rc, hits, out[-300:]).__repr__())
    rc, hits, out = kinds(["SOLID", "SHELL"], "SOLID")
    check("G-2 ★한 파트에 솔리드와 셸이 섞였으면 섹션과 다른 쪽만 말한다", rc == 0 and len(hits) == 1 and "*ELEMENT_SHELL 인데" in hits[0], repr(hits))
    rc, hits, out = kinds(["SHELL"], "SOLID", part="*PART_CONTACT\ncube\n%10d%10d%10d\n%10s%10s\n" % (7, 5, 1, "0.2", "0.1"))
    check("G-3 ★옵션 꼴 파트(*PART_CONTACT)도 같다", rc == 0 and len(hits) == 1 and "*PART_CONTACT: 파트 7" in hits[0], repr(hits))
    for tag, args in (("*ELEMENT_SOLID · *SECTION_SOLID", (["SOLID"], "SOLID")), ("*ELEMENT_SHELL · *SECTION_SHELL", (["SHELL"], "SHELL")), ("*ELEMENT_TSHELL · *SECTION_TSHELL", (["TSHELL"], "TSHELL")), ("*ELEMENT_BEAM · *SECTION_BEAM", (["BEAM"], "BEAM")),
                      ("요소가 없는 파트", ([], "SOLID")), ("*ELEMENT_SHELL · *SECTION_ALE2D(셸 요소가 쓰는 섹션이다)", (["SHELL"], "ALE2D"))):
        rc, hits, out = kinds(*args)
        check("G-4 %s — 조용하다" % tag, rc == 0 and not hits, (rc, hits, out[-300:]).__repr__())
    rc, hits, out = kinds(["SHELL"], "SHELL", more=SEC["SOLID"] % (6, 1) + "%10d%10d\n" % (8, 1))
    check("G-5 한 키워드 아래 쌓인 다른 섹션이 있어도 조용하다", rc == 0 and not hits, repr(hits))

    print("[F `*CONTACT_*` 에는 _TITLE 옵션이 없다 — _ID 다]")
    # 2026-10-02 현장 보고: `contact create` 가 `*CONTACT_<TYPE>_TITLE` 을 써서 LS-DYNA 가
    # 제목줄을 데이터 카드로 읽고 즉사했다(R16.1.1 MPP, Error 10060/10246/10450, 0 cycles).
    # **우리가 그 형식을 만들어 왔고** 커밋된 덱 41장이 그 상태였다. 두 방향을 다 못 박는다 —
    # 탐지가 살아 있는지, 그리고 만드는 쪽이 `_ID` 로 쓰는지.
    bad = write("ct_title.k", CLEAN.replace("*END",
        "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_TITLE\nmy title\n"
        "         1         2         3         3         0         0         0         0\n"
        "       0.0       0.0       0.0       0.0       0.0         0       0.01.0000E+20\n"
        "       1.0       1.0       0.0       0.0       1.0       1.0       1.0       1.0\n*END", 1))
    def ct_lines(o):
        return [l.strip() for l in o.splitlines() if re.search(r"^\s+line \d+ \*CONTACT", l)]

    rc, out = info(binary, bad)
    check("F-1 접촉 _TITLE 을 손상으로 보고한다",
          any("_TITLE" in h and "_ID" in h for h in ct_lines(out)), ct_lines(out))

    # 만드는 쪽 — 실제로 돌려서 산출 키워드를 본다(소스를 읽는 것으로는 부족하다. 이 결함이
    # 조립 자리가 아니라 **쓰기 함수**에 있었고, 골든을 열어서야 잡혔다).
    import shutil
    ex = os.path.join(ROOT, "examples", "contact")
    if not os.path.isfile(os.path.join(ex, "02_create_part.yaml")):
        check("F 예제가 있다", False, "examples/contact/02_create_part.yaml 이 없다")
    else:
        w = tempfile.mkdtemp(prefix="ctid_")
        for fn in os.listdir(ex):
            src = os.path.join(ex, fn)
            if os.path.isfile(src):
                shutil.copy(src, w)
        cfg = open(os.path.join(w, "02_create_part.yaml"), encoding="utf-8").read()
        cfg = cfg.replace("output: 02_create_part_result.k", "output: ctid_out.k")
        open(os.path.join(w, "ctid.yaml"), "w", newline="\n").write(cfg)
        p2 = subprocess.run([binary, "contact", "ctid.yaml"], capture_output=True, text=True,
                            timeout=600, cwd=w)
        made = os.path.join(w, "ctid_out.k")
        check("F-2 contact create rc=0", p2.returncode == 0, (p2.stdout + p2.stderr)[-200:])
        if os.path.exists(made):
            body = open(made, encoding="latin-1").read().splitlines()
            kws = [l for l in body if l.startswith("*CONTACT")]
            check("F-3 산출에 접촉 _TITLE 이 하나도 없다",
                  not [k for k in kws if k.endswith("_TITLE")], kws)
            check("F-4 새 접촉은 _ID 로 나간다", any(k.endswith("_ID") for k in kws), kws)
            # CID 는 1~10칸이다. 제목이 그 칸을 먹으면 LS-DYNA 가 CID 를 못 읽는다.
            cid_ok = False
            for i, l in enumerate(body):
                if l.startswith("*CONTACT") and l.endswith("_ID") and i + 1 < len(body):
                    head = body[i + 1]
                    cid_ok = len(head) > 10 and head[:10].strip().isdigit()
                    break
            check("F-5 CID 가 1~10칸에 오른쪽 정렬로 들어간다", cid_ok,
                  body[body.index(next(k for k in body if k.endswith("_ID"))) + 1]
                  if any(k.endswith("_ID") for k in kws) else "(_ID 카드 없음)")
            rc2, out2 = info(binary, made)
            # ⚠ `reports()` 로 쓰면 이 단언이 **공허하게 통과한다**(그 수집기는 *PART:/*ELEMENT:
            # 만 고른다 — 처음 판이 그래서 틀린 이유로 초록이었다).
            check("F-6 산출 덱에 접촉 손상 보고가 없다", not ct_lines(out2), ct_lines(out2))
        else:
            check("F-3 산출물이 생겼다", False, (p2.stdout + p2.stderr)[-200:])
        shutil.rmtree(w, ignore_errors=True)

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
