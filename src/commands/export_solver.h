#pragma once
// LS-DYNA 덱을 다른 솔버가 읽는 파일(Abaqus .inp · ANSYS .cdb · Gmsh .msh · OpenRadioss .k)로 내는 op
#include <string>

namespace KooRemapper { class ConsoleOutput; }

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/export_solver]]

// op 이름(사용자 결정 2026-12-22) — CLI · 콘솔 글 · 보고 머리가 이 하나를 쓴다
inline constexpr const char* kExportSolverOp = "export_solver";
// 옮기지 못했거나 달라진 카드가 있다(파일은 썼다). 0 은 모두 옮겼거나 뜻이 없는 카드뿐 · 1 은 쓰지 않았다
inline constexpr int kExportSolverPartial = 3;

int runExportSolver(const std::string& yamlFile, KooRemapper::ConsoleOutput& console);
