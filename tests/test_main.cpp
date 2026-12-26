#include "TestFramework.h"

#include <cstdlib>
#include <filesystem>
#include <string>
#ifndef _WIN32
#include <unistd.h>
#endif

// Include all test files
#include "test_Vector3D.cpp"
#include "test_Mesh.cpp"
#include "test_Interpolation.cpp"
#include "test_Mapping.cpp"
// 덱 계약의 기본 조각 — 2026-10-15 에 더했다. 그 전에는 단언 52개가 전부 기하였다.
#include "test_DeckContract.cpp"
#include "test_IncludeClosure.cpp"
// 쓸 파일이 읽는 파일을 덮는지 묻는 공용 관문 — 2026-11-07
#include "test_OutputGuard.cpp"
#include "test_IdAllocator.cpp"
// StepForge 조각 계약 — 2026-10-16
#include "test_FragmentMap.cpp"
// 세트 멤버 해석 정본 — 2026-10-23(`_ADD`·`_INTERSECT`·`_COLLECT`)
#include "test_SetMembers.cpp"
#include "test_ContactCards.cpp"
// 주응력 퇴행 고유값 회귀 — 2026-10-27(KR-03)
#include "test_StressTensor.cpp"
// StepForge 이월 계획 리더(계획 · 변위장 · 조각 · 보고) — 2026-11-07
#include "test_CarryoverPlan.cpp"
// 주 덱 폴더 기준 상대 경로 공용 함수 — 2026-11-08(이월 적용 · assemble battery 가 같이 쓴다)
#include "test_RelPath.cpp"
// battery 덱 번호 옮기기(assemble battery) — 2026-11-08
#include "test_BatteryIdShift.cpp"
// 임시 파일 + 바꿔 넣기 공용 도우미(extract-parts · apply_carryover_plan) — 2026-11-08
#include "test_StagedWrite.cpp"
// 보고 글자를 바른 UTF-8 로(공용 util::validUtf8) — 2026-11-08
#include "test_Utf8.cpp"
// 재질 번호 공용 훑기(쌓인 재질 묶음 · 열 재질 · 덧붙임 카드) — 2026-11-08
#include "test_MaterialIds.cpp"
// 구조 격자 색인 · 절점 순서를 면 위상으로(접힌 블록 · 닫히지 않는 격자) — 2026-11-21
#include "test_GridIndexer.cpp"
// 사면체 산출이 패치를 그대로 채우는지 재는 공용 검사(겉면 건너편 가르기 · 패치마다 검증) — 2026-12-05
#include "test_TetCheck.cpp"
// 새 절점의 부모 절점 규칙(목록 절점 세트 · 초기 속도 · SPC 넓히기 · 사용자 결정 K23) — 2026-12-19
#include "test_NewNodeRefs.cpp"
// 이월 적용 geometric 재결속 · follow 이웃 관문의 자리 셈(DF-RL2 · 2026-12-19)
#include "test_CarryoverRebind.cpp"
// refine 의 솔리드 꼴 가르기 · 쐐기 · 피라미드 · 사면체의 자식 격자 — 2026-12-22
#include "test_RefineForms.cpp"
#include "test_RefineSegments.cpp"
// 모델링 레시피 덱 반쪽(섹션 · 두께 · 재질 · 접촉 · 연결 낱말 — DF-RL3 · 2026-12-19)
#include "test_DeckRecipe.cpp"
// deck_variants 순수 읽기(값 지문 — pyKooCAE 고정 벡터 · 파이썬 repr · 정의 · 기저 머리 · 일괄 열쇠) — 2026-12-19
#include "test_DeckVariants.cpp"
// 솔버 내보내기(export_solver) — 대장 · 번호 · 이름 · 면 찾기 — 2026-12-22
#include "test_SolverExport.cpp"

int main(int argc, char* argv[]) {
    (void)argc;
    (void)argv;

    // 시험들은 고정된 이름의 임시 파일을 쓴다 — 나란히 돌린 다른 실행과 겹치지 않게 프로세스마다 제 임시 폴더를 준다
    namespace fs = std::filesystem;
    fs::path own;
#ifndef _WIN32
    own = fs::temp_directory_path() / ("koorm_tests_" + std::to_string(::getpid()));
    fs::create_directories(own);
    ::setenv("TMPDIR", own.c_str(), 1);
#endif
    const int rc = KooRemapper::Test::TestFramework::instance().runAll();
    std::error_code ec;
    if (!own.empty()) fs::remove_all(own, ec);
    return rc;
}
