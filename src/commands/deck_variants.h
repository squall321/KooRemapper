// deck_variants — 기준 덱 한 번 읽고 설계 변수 후보 N 개를 덱 N 개로(모프 기저 + 덱 변수 · 계약 §7 · §8)
#pragma once
#include <string>

namespace KooRemapper { class ConsoleOutput; }

int runDeckVariants(const std::string& yamlFile, KooRemapper::ConsoleOutput& console);
