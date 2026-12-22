// 덱의 절점 · 요소 · 세트 멤버를 줄마다 표(TSV)로 내는 op — 플랫폼의 덱 표(OData)가 처음 청해질 때 부른다
#pragma once
#include <string>

namespace KooRemapper { class ConsoleOutput; }

int runMeshTables(const std::string& yamlFile, KooRemapper::ConsoleOutput& console);
