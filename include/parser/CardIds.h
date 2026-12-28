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
#include <set>
#include <string>
#include <vector>

namespace KooRemapper {
namespace cardids {

struct Id { char kind = 0; int id = 0; size_t line = 0; std::string name, kw; };   // 정의일 때만 — name 은 `_TITLE` 의 제목 줄(없으면 빈 글) · kw 는 `_TITLE` 을 뗀 키워드(섹션 · 재질 · 곡선)

bool isSet(char kind);
const char* label(char kind);

std::vector<Id> defined(const std::vector<std::string>& lines, int deckFw);

// 가리키는 칸마다 ref 를 부른다(음수로 적은 곡선은 절댓값). 세트 · 곡선 칸을 다 안다고 말할 수 없는 카드는 unknown 으로도 — curves 면 곡선 칸만 모르는 카드(재질 · 접촉의 덧카드)다
// axes — 좌표계(c) · 벡터(v) 칸도 부른다(`axisrefs` 가 쓴다)
void references(const std::vector<std::string>& lines, int deckFw, const std::function<void(const Id&)>& ref,
                const std::function<void(const cardcut::Block&, bool curves)>& unknown = nullptr, bool axes = false);

// ── `_ID` 카드의 ID 줄(번호 · 제목) ──
// 매뉴얼은 벌마다 적으라 하지만(Vol_I 5-76 · 5-130 · 33-99 · 33-115) 하나만 적고 카드를 이어 적은 덱도 있어 둘째 벌부터는 글로 가린다 — 값이 아닌 글이 있거나 번호뿐이면 ID 줄이다.
// 번호 뒤가 「&이름」 하나뿐이면, 두 칸으로는 서지 않는 카드(idTwoCells)에서는 늘, 다른 카드에서는 그 이름의 정의가 없을 때 제목이다. ID 줄 뒤에는 카드가 와야 하므로 마지막 줄은
// 카드다. 그렇게 읽어도 ID 줄 없이 이어지는 카드가 남으면 ID 줄을 하나만 적은 블록이라, 정의가 없는 변수 하나뿐인 줄도 카드다
enum class IdCell { Blank, Number, Known, Unknown, Text };   // 값을 아는 변수 · 정의가 없는 변수 · 글
// 구속 · 강제 운동 · *LOAD_SEGMENT — 번호 뒤 한 칸으로는 카드가 되지 않는다
inline bool idTwoCells(const std::string& kw) { return kw.rfind("*BOUNDARY_SPC_", 0) == 0 || kw.rfind("*BOUNDARY_PRESCRIBED_MOTION", 0) == 0 || kw == "*LOAD_SEGMENT_ID"; }
// rows 는 주석을 뺀 자료 줄의 칸들. cell(줄, 칸) 은 그 칸의 갈래, span(줄) 은 그 줄에서 시작하는 카드의 줄 수다. ID 줄의 차례들을 돌려준다
// (여기 적는 까닭 — CardIds.cpp 를 끌면 ModelAssembler 까지 따라와 단위 시험이 이어지지 않는다)
inline std::set<size_t> idRows(const std::string& kw, const std::vector<std::vector<std::string>>& rows, const std::function<IdCell(size_t, size_t)>& cell, const std::function<size_t(size_t)>& span) {
    const bool full = idTwoCells(kw);
    std::set<size_t> ids;
    bool single = false;                                // ID 줄을 하나만 적은 블록
    for (size_t i = 0; i < rows.size();) {
        size_t cells = 0;
        bool text = false;
        for (size_t k = 1; k < rows[i].size(); ++k) if (const IdCell c = cell(i, k); c != IdCell::Blank) { ++cells; text = text || c == IdCell::Text; }
        const IdCell second = cell(i, 1);
        const bool title = cells == 1 && i + 1 < rows.size() && ((second == IdCell::Unknown && !single) || ((second == IdCell::Unknown || second == IdCell::Known) && full));
        if (i == 0 || text || !cells || title) ids.insert(i++);
        else if (!single && !full) {                    // 앞 카드에 바로 이어지는 카드 — 제목으로 본 줄이 있으면 처음부터 다시 읽는다
            single = true;
            if (ids.size() > 1) { ids.clear(); i = 0; continue; }
        }
        if (i == rows.size()) break;
        i += span(i);
    }
    return ids;
}

}  // namespace cardids
}  // namespace KooRemapper
