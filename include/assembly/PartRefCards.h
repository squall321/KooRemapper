// 파트 번호를 적는 카드의 줄마다 그 번호 — 쌓인 묶음까지 본다(비운 파트를 가리키는 자리 찾기 · 2026-12-25)
#pragma once

#include "parser/CardCut.h"

#include <functional>
#include <set>
#include <string>
#include <vector>

namespace KooRemapper {
namespace partrefs {

// 칸 자리를 아는 카드면 true 이고, 파트 번호가 pids 에 드는 줄마다 한 번 fn(줄 번호 · 그 번호). 접촉 · 파트 세트 · 이력은 부르는 쪽이 따로 본다.
//   카드 칸은 Vol_I(R16) — 강체 묶기 · 강체 강제 운동 · 파트 이동 · 강체 전환(자동 포함) · 강체의 더한 절점 · 초기 속도 · 감쇠 · 중력 · 종료 조건 …
bool lines(const std::vector<std::string>& deck, const cardcut::Block& b, int deckFw, const std::set<int>& pids, const std::function<void(size_t, int)>& fn);

// `*SET_…_GENERAL` 의 한 줄이 파트를 담거나 빼는 줄인가 — 파트 번호가 드는 칸 수(없으면 0). 세그먼트의 담는 옵션은 앞 셋만 파트고 뒤 넷은 속성이다
size_t generalPartCells(const std::string& setKeyword, const std::string& option);

}  // namespace partrefs
}  // namespace KooRemapper
