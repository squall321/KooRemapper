// 덱의 파트 카드 · 재질 · 섹션 · 접촉 · 세트를 표(JSON 줄 목록)로 내는 op — 플랫폼의 덱 표(OData)가 읽는다
#pragma once
#include <string>

namespace KooRemapper { class ConsoleOutput; }

int runDeckTables(const std::string& yamlFile, KooRemapper::ConsoleOutput& console);

// 절점 · 요소 · 세트 멤버 표를 내는 op(mesh_tables.cpp)과 함께 쓰는 것 — 설정(model · output) 읽기 · 덱 글자를 JSON 글로
bool deckTablesConfig(const char* op, const std::string& yamlFile, std::string& model, std::string& output, KooRemapper::ConsoleOutput& console);
std::string deckTablesText(const std::string& s);
