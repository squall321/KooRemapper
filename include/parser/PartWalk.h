// 파트 카드 걸음 — *PART 족의 제목 · 카드 · 옵션 카드를 묶어 파트를 하나씩 내준다(part_cards::parts 와 파일 리더가 함께 쓴다)
#pragma once
// 왜 헤더인가 (2026-12-26). PartCards.cpp 는 요소 · 섹션 걸음을 조립기에서 빌려 쓴다. 파일 리더가 그쪽을 부르면 조립기와 모든 op 이 딸려 오는데,
//   단위 시험은 조립기 없이 리더만 묶는다. 걸음 하나는 줄만 보므로 여기 둔다.

#include "parser/CardCut.h"
#include "parser/DeckScan.h"
#include "parser/PartCards.h"

#include <algorithm>
#include <functional>

namespace KooRemapper {
namespace part_cards {

// 제목(빈 줄도 제목) 다음의 첫 「PID 가 양수인 줄」 이 카드다(리더 · 레시피 · 솔버 내보내기와 같은 규칙). 옵션 카드 수는 Vol_I *PART Card 3 ~ 11 —
// INERTIA 셋(IRCS = 1 이면 넷) · REPOSITION · CONTACT · PRINT · ATTACHMENT_NODES · FIELD 하나씩. fn(파트, 그 카드의 칸) — PID 가 `&변수` 면 pid 0 이다
inline void walkParts(const std::vector<std::string>& lines, int deckWidth, const std::function<void(const Part&, const std::vector<std::string>&)>& fn) {
    const int deckFw = deckWidth > 0 ? deckWidth : deckFieldWidth(lines);
    for (size_t i = 0; i < lines.size(); ++i) {
        if (!deckscan::isKeywordLine(lines[i])) continue;
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(lines[i]));
        const bool layered = kw.rfind("*PART_COMPOSITE", 0) == 0;
        bool known = kw == "*PART" || kw == "*PART_TITLE" || layered;
        for (const char* o : {"*PART_INERTIA", "*PART_CONTACT", "*PART_AVERAGED", "*PART_PRINT", "*PART_REPOSITION", "*PART_ATTACHMENT_NODES", "*PART_FIELD"})
            known = known || kw.rfind(o, 0) == 0;
        if (!known) continue;
        const int w = keywordFieldWidth(lines[i], deckFw) >= 20 ? 20 : 10;
        std::vector<size_t> d;
        for (size_t j = i + 1; j < lines.size() && !deckscan::isKeywordLine(lines[j]); ++j)
            if (lines[j].empty() || lines[j][0] != '$') d.push_back(j);
        auto fields = [&](size_t li) { return cardcut::cut(lines[li], w).f; };
        Part p;
        p.kwLine = i;
        p.layered = layered;
        if (layered) {
            size_t c = 1;
            if (c < d.size() && deckscan::upper(deckscan::trim(lines[d[c]])).rfind("OPTCARD", 0) == 0) ++c;
            if (c >= d.size()) continue;
            const auto f = fields(d[c]);
            p.pid = deckscan::fieldInt(f, 0);
            p.hgid = deckscan::fieldInt(f, 5);
            p.title = d[0];
            p.card = d[c];
            p.last = d.back();
            p.name = deckscan::trim(lines[d[0]]);
            fn(p, f);
            continue;
        }
        size_t extra = 0;
        for (const char* o : {"_REPOSITION", "_CONTACT", "_PRINT", "_ATTACHMENT_NODES", "_FIELD"}) extra += cards::has(kw, o) ? 1 : 0;
        for (size_t k = 0; k < d.size();) {
            size_t j = k + 1;
            auto variable = [&](size_t q) { const auto f = fields(d[q]); return !f.empty() && deckscan::trim(f[0]).rfind('&', 0) == 0; };
            while (j < d.size() && deckscan::fieldInt(fields(d[j]), 0) <= 0 && !variable(j)) ++j;
            if (j >= d.size()) break;
            const auto f = fields(d[j]);
            p.pid = deckscan::fieldInt(f, 0);
            p.secid = deckscan::fieldInt(f, 1);
            p.mid = deckscan::fieldInt(f, 2);
            p.eosid = deckscan::fieldInt(f, 3);
            p.hgid = deckscan::fieldInt(f, 4);
            p.tmid = deckscan::fieldInt(f, 7);
            p.title = d[k];
            p.card = d[j];
            p.name = deckscan::trim(lines[d[k]]);
            size_t n = extra;
            if (cards::has(kw, "_INERTIA")) n += 3 + (j + 1 < d.size() && deckscan::fieldInt(fields(d[j + 1]), 4) == 1 ? 1 : 0);
            k = j + 1 + n;
            p.last = d[std::min(k, d.size()) - 1];
            fn(p, f);
        }
    }
}

}  // namespace part_cards
}  // namespace KooRemapper
