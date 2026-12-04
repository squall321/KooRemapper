// 격자 요소 카드 걸음(forEachGridCard)과 셸 요소 두께 카드 읽기(shellCardThickness) — 이월 적용 · warpage 가 같이 쓴다
#include "parser/GridCardWalk.h"
#include "parser/CardCut.h"
#include "parser/CardFields.h"
#include "parser/DeckScan.h"

#include <cmath>
#include <cstdlib>
#include <limits>

namespace KooRemapper {

void forEachGridCard(const std::vector<std::string>& L, const Mesh& m, const std::function<void(const GridCard&)>& fn) {
    const int deckFw = deckFieldWidth(L);
    ElementKeywordInfo info;
    bool in = false;
    int fw = deckFw, remaining = 0;
    GridCard c;
    for (size_t i = 0; i < L.size(); ++i) {
        const std::string& l = L[i];
        const size_t g = l.find_first_not_of(" \t");
        if (deckscan::isKeywordLine(l)) {
            in = gridReaderReadsKeyword(l);
            if (in) info = parseElementKeyword(l);
            fw = keywordFieldWidth(l, deckFw);
            remaining = 0;
            continue;
        }
        if (!in) continue;
        if (g != std::string::npos && l[g] == '$') continue;
        if (g == std::string::npos && remaining == 0) continue;
        if (remaining == 0) {
            c.line = i;
            c.family = info.family;
            c.keyword = &info.keyword;
            c.f = deckscan::cardFields(l, fw);
            c.fw = fw;
            c.thicknessCard = info.thicknessCard;
            int pidN = 0;
            if (info.family == ElemFamily::SOLID)
                if (auto it = m.partSolidElform.find(deckscan::fieldInt(c.f, 1)); it != m.partSolidElform.end())
                    pidN = solidNodesFromElform(it->second);
            remaining = elementCardSpan(info, c.f, pidN).lines;
            fn(c);
        }
        --remaining;
    }
}

std::vector<double> shellCardThickness(const std::vector<std::string>& L, const GridCard& c) {
    std::vector<double> out;
    if (c.family != ElemFamily::SHELL || !c.thicknessCard) return out;
    const int rw = realFieldWidth(c.fw);
    bool mid = false;
    for (size_t q = 6; q < 10; ++q) mid = mid || deckscan::fieldInt(c.f, q) > 0;
    size_t j = c.line;
    for (int card = 0; card < (mid ? 2 : 1); ++card) {
        ++j;
        while (j < L.size() && cardcut::isCommentLine(L[j])) ++j;
        if (j >= L.size() || cardcut::isKeywordLine(L[j])) break;
        // 콤마가 있으면 자유형식(2026-12-04 · 리뷰 — 예전엔 고정폭으로만 잘라 '1.0,1.0,1.0,1.0' 이 숫자가 아닌 칸이 되어 warpage 가 rc 1)
        const auto f = deckscan::cardFields(L[j], rw);
        for (size_t q = 0; q < 4; ++q) {
            if (q >= f.size() || f[q].empty()) { out.push_back(0.0); continue; }
            char* end = nullptr;
            const double t = std::strtod(f[q].c_str(), &end);
            out.push_back(end == f[q].c_str() + f[q].size() ? t : std::numeric_limits<double>::quiet_NaN());
        }
    }
    return out;
}

}  // namespace KooRemapper
