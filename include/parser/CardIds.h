// 세트 · 곡선 · 섹션 · 재질 · 모래시계 · 열 재질의 번호를 정의하는 줄과 그 번호를 가리키는 칸을 덱 줄에서 모은다
#pragma once
// 왜 있나 (2026-12-25). place_fragment 가 전에 넣은 조각을 통째로 갈면 그 조각의 세트 · 곡선 · 재질이 함께 없어진다. 조각 밖의 구속 · 하중 · 출력 ·
//   파트가 그 번호를 쓰고 있으면 LS-DYNA 가 멈추거나 말없이 다른 것에 걸린다 — 그런 칸을 찾는다. 새 조각이 덱의 번호를 피할 때도 정의 없이
//   쓰인 번호를 함께 본다. 파트 · 요소 · 절점을 가리키는 칸은 `partrefs` · `idrefs` · `noderefs` 가 본다.
//
// 갈래(kind) — n 절점 세트 · p 파트 세트 · s 세그먼트 세트 · e 셸 세트 · h 솔리드 세트 · t 두께 셸 세트 · x 그 밖의 세트 · f 곡선(표 · 함수와 번호를 나눈다) ·
//   S 섹션 · M 재질 · H 모래시계 · T 열 재질 · K 접촉. 세트 번호는 종류마다 따로다(*SET_NODE 6 과 *SET_PART 6 은 다른 세트다)

#include "parser/CardCut.h"

#include <functional>
#include <string>
#include <vector>

namespace KooRemapper {
namespace cardids {

struct Id { char kind = 0; int id = 0; size_t line = 0; std::string name, kw; };   // 정의일 때만 — name 은 `_TITLE` 의 제목 줄(없으면 빈 글) · kw 는 `_TITLE` 을 뗀 키워드(섹션 · 재질 · 곡선)

bool isSet(char kind);
const char* label(char kind);

std::vector<Id> defined(const std::vector<std::string>& lines, int deckFw);

// 가리키는 칸마다 ref 를 부른다(음수로 적은 곡선은 절댓값). 세트 · 곡선 칸을 다 안다고 말할 수 없는 카드는 unknown 으로도 — curves 면 곡선 칸만 모르는 카드(재질 · 접촉의 덧카드)다
void references(const std::vector<std::string>& lines, int deckFw, const std::function<void(const Id&)>& ref,
                const std::function<void(const cardcut::Block&, bool curves)>& unknown = nullptr);

}  // namespace cardids
}  // namespace KooRemapper
