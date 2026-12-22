#!/usr/bin/env python3
"""덱을 쓰는 `std::ofstream` 이 새로 들어오면 잡는다 — 개행 계약이 다시 새지 않게.

왜 이 시험이 있나 (2026-09-25, 덱 계약 2차 P0-2 잔여):

  개행 소실을 12곳 고쳤지만, **다음 op 이 또 `std::ofstream` 을 직접 열면** 같은 결함이
  돌아온다. 실제로 그렇게 됐던 것이다 — 25곳 넘는 자체 라이터가 각자 개행을 정했고,
  누가 어디서 덱을 쓰는지 아무도 셀 수 없었다.

  그래서 `src/`·`include/` 의 `std::ofstream` 을 **파일별로 선언**해 둔다. 수가 달라지거나
  선언에 없는 파일에서 나오면 FAIL 이다. 새로 쓰는 사람은 둘 중 하나를 해야 한다 —
  덱이면 `KooRemapper::DeckWriter` 를 쓰고, 덱이 아니면 여기에 **이유를 적어** 수를 늘린다.

  왜 수만 세나 — 줄 번호는 흔들리고 변수 이름은 파일 안에서 겹친다(meshfix 의 `o` 가 둘이다).
  "파일별 수 + 이유" 는 흔들리지 않으면서도 **분류를 강제**한다. 이 시험이 막는 것은
  "아무도 모르게 늘어나는 것" 이다.

usage: test_deck_ofstream_allowlist.py [<KooRemapper 바이너리, 무시>]
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
PAT = re.compile(r"std::ofstream")

# 파일 → (개수, 분류와 이유)
#
# 분류는 셋뿐이다.
#   덱(보존)   — 입력 덱을 읽어 쓴다. **DeckWriter 를 써야 한다.**
#   덱(신규)   — 입력 없이 새로 만든다. 보존할 원본 개행이 없다.
#   덱 아님    — STL·JSON·CSV·로그·VTK 등.
DECLARED = {
    # ── 덱 아님 ─────────────────────────────────────────────────────────────
    "src/analysis/StrainCalculator.cpp": (1, "덱 아님 — 변형률 CSV"),
    "src/commands/foldsurface.cpp": (1, "덱 아님 — 접힘 중심선 CSV(덱을 읽지도 쓰지도 않는다)"),
    "src/commands/linkage_fit.cpp": (1, "덱 아님 — 군별 변환 YAML(applyfold 가 읽는다). 덱은 읽기만 한다"),
    "src/assembly/WarpageGrid.cpp": (3, "덱 아님 — 휨 진단용 _raw.dat / _curvature.dat / _warpage.vtk"),
    "src/commands/modelmeta.cpp": (1, "덱 아님 — 메타 JSON"),
    "src/commands/section.cpp": (2, "덱 아님 — 단면 다각형 JSON + 그림 SVG(덱은 읽기만 한다)"),
    "src/commands/surfview.cpp": (1, "덱 아님 — 자유면 그림 SVG(덱은 읽기만 한다)"),
    "src/commands/surfmesh.cpp": (2, "덱 아님 — 파트별 경계면 삼각형 바이너리 + 요지 JSON(덱은 읽기만 한다)"),
    "src/commands/export_solver.cpp": (1, "덱 아님 — 다른 솔버의 파일(.inp · .cdb · .msh · OpenRadioss 용 .k)을 공용 staged_write 의 임시 자리에 쓴다(되돌림 · 끝 확인이 있다). 덱은 읽기만 하고 "
                                          "보고 JSON 은 staged_write 가 쓴다"),
    "src/commands/deck_tables.cpp": (1, "덱 아님 — 카드 표 JSON(덱은 읽기만 한다)"),
    "src/commands/mesh_tables.cpp": (2, "덱 아님 — 절점 · 요소 · 세트 멤버 표 TSV 와 요지 JSON(덱은 읽기만 한다)"),
    "src/commands/stackdiagram.cpp": (1, "덱 아님 — 층 모식도 SVG(덱은 읽기만 한다)"),
    "src/commands/cleanup_nodes.cpp": (1, "덱 아님 — 분류 리포트 JSON. 덱은 KooRemapper::DeckWriter 로 쓴다(rewriteDeck)"),
    "src/commands/standalone_ops.cpp": (2, "덱 아님 — 옮긴 조각 대응표 JSON(cad_solid_merge_to_deck) · 번호 바닥 JSON(id_floor). "
                                           "이월 적용 보고는 공용 staged_write 가 쓰고(ofstream 아님) 덱은 ModelAssembler 가 쓴다"),
    "src/util/Validator.cpp": (1, "덱 아님 — 검증 로그(append)"),
    "src/util/Logger.cpp": (1, "덱 아님 — 로그 파일"),
    "include/util/Logger.h": (1, "덱 아님 — 로그 스트림 멤버 선언"),
    "src/commands/meshfix.cpp": (8, "덱 아님 — gmsh 왕복용 ASCII STL 4곳 · .geo 3곳(gmsh 실패 때 남긴 .geo 의 경로 고쳐 쓰기 1 · 11-08) · "
                                    ".bat 1곳. 덱 산출물은 DeckWriter 로 쓴다(2e47878)"),
    # ── 덱(신규) ────────────────────────────────────────────────────────────
    "src/commands/core_ops.cpp": (1, "덱(신규) — `generate box` 가 덱을 새로 만든다. 입력 덱이 없다"),
    "src/commands/battery.cpp": (1, "덱(신규) — 배터리 덱을 새로 만든다(writeBatteryKFileText 하나 — 단독 battery 와 assemble 의 battery "
                                    "가 같이 쓴다). 입력 덱을 읽지 않는다"),
    "src/parser/KFileReader.cpp": (1, "덱(임시) — 인클루드 닫힘을 펼친 **읽기용** 임시 덱(readFileWithIncludes). 같은 파서로 "
                                      "읽고 곧 지운다 — 산출 덱이 아니다"),
    "src/export/ExportModelBuild.cpp": (1, "덱(임시) — 인클루드를 펼친 줄(족을 건너 겹친 요소 번호가 있으면 족마다)을 같은 리더로 읽으려고 쓰는 "
                                           "**읽기용** 임시 덱(시스템 임시 폴더). 읽고 곧 지운다 — 산출 덱이 아니다"),
    "src/parser/IncludeClosure.cpp": (1, "덱(임시) — 제 *KEYWORD 가 없는 인클루드를 주 덱 폭으로 읽으려고 주 덱 *KEYWORD 줄을 앞에 붙인 "
                                         "**읽기용** 임시 사본(readerMax · 12차 RD 검토 결정 Q2). 같은 파서로 읽고 곧 지운다 — 산출 덱이 아니다"),
    "src/assembly/CadSolidMerge.cpp": (1, "덱(신규) — 넣을 조각 블록만 담은 검산용 임시 덱(다시 읽어 coord_sha 를 재고 곧 지운다). "
                                          "본 덱은 ModelAssembler::writeOutput 이 쓴다"),
    "src/commands/cclip.cpp": (2, "덱(신규) — F-δ 검증용 독립 압축 덱 1곳 + 리포트 1곳. "
                                  "본 덱·dynain·_free.k 는 DeckWriter 로 쓴다"),
    # ── 덱(보존) — 개행을 스스로 되붙이는 자리 ───────────────────────────────
    "src/assembly/ModelAssembler.cpp": (5, "덱(보존) — deckNewline_ 을 붙여 쓴다(본 덱·dynain·IGA) + CSV 1곳 + 쓰기 결과를 보는 "
                                           "finishDeckFile 의 매개변수 1곳(새 쓰기가 아니다 — 여섯째 검토 S2)"),
    "src/parser/DynainWriter.cpp": (2, "덱(보존) — refFile 에서 deck_newline::detect 한 값을 쓴다"),
    # ── 계층 자신 ───────────────────────────────────────────────────────────
    "include/parser/DeckWriter.h": (2, "계층 자신 — 모든 덱 쓰기의 단일 진입점 + 닫으며 실패를 보는 "
                                       "deck_write::finish 의 매개변수 1곳(새 쓰기가 아니다 — 3차 4판 L-18)"),
}

FAILS = []


def check(name, cond, detail=""):
    print("  %-70s %s" % (name[:70], "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s%s" % (name, ("   " + str(detail).strip()[:250]) if detail else ""))


def scan():
    found = {}
    for root in ("src", "include"):
        for dirpath, _dirs, files in os.walk(os.path.join(REPO, root)):
            for fn in files:
                if not fn.endswith((".cpp", ".h", ".hpp")):
                    continue
                p = os.path.join(dirpath, fn)
                rel = os.path.relpath(p, REPO)
                n = len(PAT.findall(open(p, encoding="utf-8", errors="replace").read()))
                if n:
                    found[rel] = n
    return found


def main():
    found = scan()
    print("[std::ofstream 전수 선언 관문] 찾은 파일 %d개 · 선언 %d개" % (len(found), len(DECLARED)))

    for rel in sorted(set(found) - set(DECLARED)):
        check("선언에 없는 파일: %s (%d곳)" % (rel, found[rel]), False,
              "덱이면 KooRemapper::DeckWriter 를 쓰고, 아니면 DECLARED 에 이유를 적어라")
    for rel in sorted(set(DECLARED) - set(found)):
        check("선언은 있는데 파일에 없다: %s" % rel, False, "DECLARED 에서 지워라")
    for rel in sorted(set(found) & set(DECLARED)):
        want, why = DECLARED[rel]
        check("%s  %d곳 — %s" % (rel, want, why.split(" — ")[0]), found[rel] == want,
              "선언 %d · 실제 %d — %s" % (want, found[rel], why))

    print("")
    if FAILS:
        print("FAIL %d" % len(FAILS))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
