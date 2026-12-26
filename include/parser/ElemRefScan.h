// 지우는 요소를 가리키는 카드를 덱(주 덱 · 인클루드 닫힘)에서 찾는다 — 정본 idrefs::find 를 흘려 읽기로 감싼 공용 길(tetremesh · meshfix · refine)
#pragma once

#include "parser/IdRefs.h"

#include <cstddef>
#include <set>
#include <string>
#include <vector>

// Knowledge graph (lat.md):
//   @lat: [[modules/parser]]

namespace KooRemapper {
namespace elemrefs {

// 지우는 요소를 가리키는 블록 하나(키워드 줄마다 한 문장으로 모은다 — 세트 한 블록이 수천 줄이다)
struct Block {
    std::string file;            // 비었으면 주 덱
    std::string kw;              // 그 블록의 키워드(대문자)
    size_t kwLine = 0;           // 키워드 줄(1-기반)
    size_t firstLine = 0;        // 지우는 요소를 처음 가리킨 줄(1-기반)
    long long count = 0;         // 가리킨 칸 수
    std::vector<int> first;      // 앞의 번호 몇(작은 것부터 · 다섯까지)
};

struct Report {
    std::vector<Block> blocks;
    int unresolvedBlocks = 0;                  // 그 족을 가리킬 수 있는데 정본이 칸 뜻을 단정하지 못한 블록(`_GENERATE` · 이력 `_ID` …)
    std::vector<std::string> unresolvedKeywords;
    bool any() const { return !blocks.empty() || unresolvedBlocks > 0; }
};

// ★덱에서 `eids`(족 `fam` 의 요소 번호)를 가리키는 카드를 모은다(2026-12-05 · δ8b · 사용자 결정 H3 · K2 · K3). 원문을 통째로 들지 않고
//   요소를 가리킬 수 있는 블록(`idrefs::mayReference`)만 담아 정본 `idrefs::find` 에 넘긴다(700MB 덱). 주 덱과 인클루드 닫힘 모두 —
//   줄 번호는 원래 번호(1-기반)다. 족이 다른 칸(솔리드를 지웠는데 `*SET_SHELL` 의 같은 번호)은 다른 요소라 세지 않는다.
Report scanDeck(const std::string& model, const std::set<int>& eids, idrefs::ElemFamily fam);

// 줄로 받은 덱(이미 든 원문)에서 같은 일을 한다 — `origLine` 이 있으면 그 줄 번호(1-기반)로, 없으면 줄 차례 + 1 로 적는다
Report scanLines(const std::vector<std::string>& lines, int deckFw, const std::set<int>& eids, idrefs::ElemFamily fam,
                 const std::string& file = std::string(), const std::vector<size_t>* origLine = nullptr);

// 보고 한 줄 — 「*SET_SOLID(줄 12) 3 곳 · 첫 줄 13 · 요소 1, 2, 100」(인클루드면 「· 인클루드 <경로>」)
std::string describe(const Block& b);

// strip 이 지운 요소(removed 개)를 가리키는 카드가 남았으면 경고 글, 아니면 빈 글 — 키워드마다 한 칸으로 모은다. 단독 strip 과 assemble 의 strip 이 함께 쓴다(2026-12-26)
std::string leftAfterStrip(const std::vector<Report>& reports, size_t removed);

// 족 이름(글에 쓴다) — 솔리드 · 셸 · 두께 셸 · 보
const char* familyName(idrefs::ElemFamily fam);

}  // namespace elemrefs
}  // namespace KooRemapper
