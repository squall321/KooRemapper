// 덱의 파트 카드 · 재질 · 섹션 · 접촉 · 세트를 표(JSON 줄 목록)로 내는 op — 플랫폼의 덱 표(OData)가 읽는다
#pragma once
#include <string>

namespace KooRemapper { class ConsoleOutput; }

int runDeckTables(const std::string& yamlFile, KooRemapper::ConsoleOutput& console);
