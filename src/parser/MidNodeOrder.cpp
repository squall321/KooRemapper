// 덱 파일로 부르는 10 절점 사면체 차례 경고 — 10 절점 사면체 섹션이 있는 덱만 메시를 읽는다
#include "util/MidNodeOrder.h"

#include "parser/DeckScan.h"
#include "parser/IncludeClosure.h"
#include "parser/KFileReader.h"

#include <algorithm>
#include <fstream>

namespace KooRemapper {
namespace midorder {

namespace {

// ELFORM 16 · 17 섹션이 있나 — 리더는 그 섹션의 파트만 10 절점 사면체로 읽는다. 칸 폭을 가리지 않고 두 폭으로 다 본다(헛집으면 메시를 한 번 읽을 뿐이다)
bool hasTet10Section(const std::string& path) {
    std::ifstream f(path, std::ios::binary);
    bool on = false;
    for (std::string l; std::getline(f, l);) {
        if (deckscan::isKeywordLine(l)) { on = deckscan::keywordToken(l).rfind("*SECTION_SOLID", 0) == 0; continue; }
        if (!on) continue;
        for (int w : {10, 20}) {
            const int elform = deckscan::fieldInt(deckscan::cardFields(l, w), 1);
            if (elform == 16 || elform == 17) return true;
        }
    }
    return false;
}

}  // namespace

std::string tet10OrderWarning(const std::string& deckPath) {
    try {
        bool any = hasTet10Section(deckPath);
        if (!any) {
            const auto files = include_closure::readPaths(deckPath).files;
            any = std::any_of(files.begin(), files.end(), [](const auto& f) { return hasTet10Section(f.path); });
        }
        return any ? tet10OrderWarning(KFileReader().readFileWithIncludes(deckPath)) : std::string();
    } catch (const std::exception&) {
        return std::string();
    }
}

}  // namespace midorder
}  // namespace KooRemapper
