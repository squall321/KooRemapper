// 지우는 요소를 가리키는 카드 찾기의 몸 — 요소를 가리킬 수 있는 블록만 흘려 담아 정본 idrefs::find 로 재고 족으로 가른다
#include "parser/ElemRefScan.h"

#include "assembly/MergeMaterial.h"    // solvedAgainstDeck — 번호를 `&변수` 로 적은 칸
#include "parser/DeckScan.h"
#include "parser/ElementCardLayout.h"   // deckFieldWidth · isKeywordCardName — 덱 폭은 첫 `*KEYWORD` 가 정한다
#include "parser/IncludeClosure.h"
#include "parser/IncludeScan.h"

#include <algorithm>
#include <fstream>
#include <map>
#include <sstream>

// Knowledge graph (lat.md):
//   @lat: [[modules/parser]]

namespace KooRemapper {
namespace elemrefs {

const char* familyName(idrefs::ElemFamily fam) {
    switch (fam) {
        case idrefs::ElemFamily::Solid: return "솔리드";
        case idrefs::ElemFamily::Shell: return "셸";
        case idrefs::ElemFamily::TShell: return "두께 셸";
        case idrefs::ElemFamily::Beam: return "보";
        default: return "요소";
    }
}

Report scanLines(const std::vector<std::string>& L, int deckFw, const std::set<int>& eids, idrefs::ElemFamily fam,
                 const std::string& file, const std::vector<size_t>* origLine) {
    Report rep;
    if (eids.empty() || L.empty()) return rep;
    auto lineNo = [&](size_t i) { return origLine && i < origLine->size() ? (*origLine)[i] : i + 1; };
    const auto sc = idrefs::find(L, deckFw, [&](idrefs::Axis ax, int v) { return ax == idrefs::Axis::Elem && eids.count(v) != 0; });
    std::map<size_t, Block> byKw;   // 키워드 줄 → 블록
    std::map<size_t, std::set<int>> values;
    for (const auto& r : sc.refs) {
        const std::string kw = idrefs::keywordOf(L, r);
        if (idrefs::elemFamily(kw) != fam) continue;   // 다른 족의 같은 번호는 다른 요소다
        Block& b = byKw[r.kwLine];
        if (b.count++ == 0) {
            b.file = file;
            b.kw = kw;
            b.kwLine = lineNo(r.kwLine);
            b.firstLine = lineNo(r.line);
        }
        values[r.kwLine].insert(r.value);
    }
    for (auto& [kl, b] : byKw) {
        for (int v : values[kl]) {
            if (b.first.size() >= 5) break;
            b.first.push_back(v);
        }
        rep.blocks.push_back(b);
    }
    for (const auto& [kw, n] : sc.notCheckedByKeyword) {
        if (idrefs::elemFamily(kw) != fam) continue;
        rep.unresolvedBlocks += n;
        rep.unresolvedKeywords.push_back(kw);
    }
    return rep;
}

namespace {

// 흘려 읽어 요소를 가리킬 수 있는 블록만 담는다(원래 줄 번호와 함께)
void collect(std::istream& in, std::vector<std::string>& L, std::vector<size_t>& orig, int* deckFw) {
    bool on = false, seenKeyword = false;
    size_t no = 0;
    for (std::string ln; std::getline(in, ln);) {
        ++no;
        if (!ln.empty() && ln.back() == '\r') ln.pop_back();
        if (deckscan::isKeywordLine(ln)) {   // 1열 규칙(리더와 같다)
            const std::string kw = deckscan::kwBare(deckscan::keywordToken(ln));
            if (deckFw && isKeywordCardName(kw) && !seenKeyword) {
                *deckFw = deckFieldWidth({ln});
                seenKeyword = true;
            }
            on = idrefs::mayReference(kw);
        }
        if (on) {
            L.push_back(ln);
            orig.push_back(no);
        }
    }
}

void merge(Report& into, Report&& part) {
    for (auto& b : part.blocks) into.blocks.push_back(std::move(b));
    into.unresolvedBlocks += part.unresolvedBlocks;
    for (auto& k : part.unresolvedKeywords)
        if (std::find(into.unresolvedKeywords.begin(), into.unresolvedKeywords.end(), k) == into.unresolvedKeywords.end())
            into.unresolvedKeywords.push_back(k);
}

}  // namespace

Report scanDeck(const std::string& model, const std::set<int>& eids, idrefs::ElemFamily fam) {
    Report rep;
    if (eids.empty()) return rep;
    int deckFw = 8;
    {
        std::ifstream mf(model);
        std::vector<std::string> L;
        std::vector<size_t> orig;
        collect(mf, L, orig, &deckFw);
        merge(rep, scanLines(mergemat::solvedAgainstDeck(L, model, deckFw), deckFw, eids, fam, std::string(), &orig));
    }
    if (include_scan::scanFile(model).count > 0) {
        std::vector<std::string> mainLines;
        std::ifstream mf(model);
        for (std::string ln; std::getline(mf, ln);) {
            if (!ln.empty() && ln.back() == '\r') ln.pop_back();
            mainLines.push_back(ln);
        }
        const auto incl = include_closure::readScan(model, mainLines);
        for (const auto& f : incl.files) {
            std::string text;
            for (const auto& ln : f.lines) { text += ln; text += '\n'; }
            std::istringstream is(text);
            std::vector<std::string> L;
            std::vector<size_t> orig;
            collect(is, L, orig, nullptr);
            merge(rep, scanLines(mergemat::solvedAgainstDeck(L, model, deckFw), deckFw, eids, fam, f.path, &orig));
        }
    }
    return rep;
}

std::string describe(const Block& b) {
    std::ostringstream m;
    m << b.kw << "(줄 " << b.kwLine << ") " << b.count << " 곳 · 첫 줄 " << b.firstLine << " · 요소 ";
    for (size_t i = 0; i < b.first.size(); ++i) m << (i ? ", " : "") << b.first[i];
    if (static_cast<long long>(b.first.size()) < b.count) m << " …";
    if (!b.file.empty()) m << " · 인클루드 " << b.file;
    return m.str();
}

std::string leftAfterStrip(const std::vector<Report>& reports, size_t removed) {
    std::map<std::string, std::pair<long long, int>> byKw;   // 키워드(와 인클루드) → 가리킨 칸 수 · 가장 작은 요소
    for (const auto& r : reports)
        for (const auto& b : r.blocks) {
            auto& [n, first] = byKw[b.kw + (b.file.empty() ? "" : "(인클루드 「" + b.file + "」)")];
            first = n == 0 ? b.first.front() : std::min(first, b.first.front());
            n += b.count;
        }
    if (byKw.empty()) return std::string();
    std::string list;
    for (const auto& [kw, v] : byKw) list += (list.empty() ? "" : " · ") + kw + " " + std::to_string(v.first) + " 곳(첫 요소 " + std::to_string(v.second) + ")";
    return "strip: 지운 요소 " + std::to_string(removed) + " 개 가운데 산출이 아직 가리키는 것이 있다 — " + list +
           ". 없는 요소를 가리키므로 요소를 다시 넣을 덱이 아니면 그 키워드도 keywords 에 적는다";
}

}  // namespace elemrefs
}  // namespace KooRemapper
