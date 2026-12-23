// 솔버 내보내기 — 덱 카드 한 장의 칸을 수로 읽는 규칙(빈 칸은 0 · 수가 아닌 칸은 까닭을 남긴다). 재질 · 곡선 · 구속 · 하중 · 접촉을 읽는 쪽이 함께 쓴다
#pragma once

#include "export/ExportTarget.h"         // kNoVariables
#include "parser/CardCut.h"
#include "parser/CarryoverPlan.h"        // integralField · realField
#include "parser/ElementCardLayout.h"

#include <cmath>
#include <string>
#include <vector>

namespace KooRemapper {
namespace solver_export {

inline std::string bareTitle(std::string kw) {
    if (kw.size() > 6 && kw.compare(kw.size() - 6, 6, "_TITLE") == 0) kw.resize(kw.size() - 6);
    return kw;
}

// 카드 한 장 — 빈 칸은 0(LS-DYNA 의 기본)이고, 수가 아닌 칸은 처음 하나를 bad 에 남긴다. 뜻이 있는 칸은 bad 를 보기 전에 다 읽는다 — 뒤에 읽으면
// 읽지 못한 칸이 기본값으로 적힌다(*LOAD_NODE_POINT 의 SF 가 &변수면 배율 1 로 나갔다)
struct Row {
    std::vector<std::string> f;
    std::string* bad = nullptr;
    double operator()(size_t i) const {
        const std::string t = i < f.size() ? deckscan::trim(f[i]) : std::string();
        double v = 0;
        if (!t.empty() && !carryover::realField(t, v)) {
            if (bad && bad->empty()) *bad = "수가 아닌 칸이 있다(" + t + (t[0] == '&' ? std::string(" — 변수다. ") + kNoVariables : std::string()) + ")";
            return 0;
        }
        return v;
    }
    int id(size_t i) const { return static_cast<int>(std::lround((*this)(i))); }
};

// 키워드 줄이 정하는 카드의 칸 폭(10 · LONG 이면 20)
inline int cardWidth(const Model& m, size_t kwLine) { return keywordFieldWidth(m.deck.lines[kwLine], m.deck.fieldWidth) >= 20 ? 20 : 10; }

}  // namespace solver_export
}  // namespace KooRemapper
