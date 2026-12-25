// 번호 범위로 적은 세트(*SET_…_GENERATE · _GENERATE_INCREMENT)의 구간을 읽는다 — 칸은 Vol_I *SET_PART · _NODE · _SOLID · _SHELL · _BEAM · _TSHELL
#include "parser/RangeSets.h"

#include "parser/CardCut.h"
#include "parser/ElementCardLayout.h"   // keywordFieldWidth

#include <algorithm>

namespace KooRemapper {
namespace rangesets {

std::vector<RangeSet> find(const std::vector<std::string>& L, int deckFw) {
    std::vector<RangeSet> out;
    for (const auto& b : cardcut::blocks(L)) {
        if (b.kw.rfind("*SET_", 0) != 0 || b.kw.find("_GENERATE") == std::string::npos) continue;
        RangeSet s;
        s.kw = b.kw;
        s.kwLine = b.kwLine;
        auto is = [&](const char* k) { return b.kw.rfind(k, 0) == 0; };
        s.of = is("*SET_PART") ? RangeSet::Of::Part : is("*SET_NODE") ? RangeSet::Of::Node : is("*SET_SOLID") ? RangeSet::Of::Solid : is("*SET_SHELL") ? RangeSet::Of::Shell
             : is("*SET_TSHELL") ? RangeSet::Of::TShell : is("*SET_BEAM") ? RangeSet::Of::Beam : RangeSet::Of::Other;
        const int w = keywordFieldWidth(L[b.kwLine], deckFw) >= 20 ? 20 : 10;
        const size_t head = b.kw.find("_TITLE") != std::string::npos ? 1 : 0;
        const bool step = b.kw.find("_INCREMENT") != std::string::npos;
        if (head >= b.data.size()) continue;
        s.sid = deckscan::fieldInt(cardcut::cut(L[b.data[head]], w).f, 0);
        for (size_t m = head + 1; m < b.data.size(); ++m) {
            const auto f = cardcut::cut(L[b.data[m]], w).f;
            for (size_t q = 0; q + 1 < f.size(); q += step ? f.size() : 2) {
                const int lo = deckscan::fieldInt(f, q), hi = deckscan::fieldInt(f, q + 1);
                if (lo <= 0) continue;
                if (s.spans.empty()) s.line = b.data[m];
                s.spans.push_back({lo, std::max(lo, hi), step ? std::max(1, deckscan::fieldInt(f, 2)) : 1});
            }
        }
        if (!s.spans.empty()) out.push_back(std::move(s));
    }
    return out;
}

}  // namespace rangesets
}  // namespace KooRemapper
