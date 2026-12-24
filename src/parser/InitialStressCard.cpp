// 덱에 이미 있는 초기 응력 카드의 요소를 읽어, 이번에 쓴 카드와 두 벌이 된 요소를 말한다
#include "parser/InitialStressCard.h"

#include "parser/DeckScan.h"
#include "parser/ElementCardLayout.h"   // deckFieldWidth
#include "parser/IdRefs.h"
#include "parser/IncludeClosure.h"
#include "util/YamlComment.h"   // yamlSkipBOM

#include <algorithm>
#include <fstream>

namespace KooRemapper {
namespace initial_stress {

void Carried::add(const std::vector<std::string>& lines, int deckFw, const std::string& from) {
    const size_t end = std::min(deckscan::firstEndLine(lines), lines.size());   // 첫 *END 뒤는 LS-DYNA 가 읽지 않는다
    std::vector<std::string> sub;   // 초기 응력 블록만 — 카드 길이는 정본(idrefs)이 잰다
    bool in = false;
    for (size_t i = 0; i < end; ++i) {
        if (deckscan::isKeywordLine(lines[i])) {
            const std::string kw = deckscan::kwBare(deckscan::keywordToken(lines[i]));
            in = kw == "*INITIAL_STRESS_SOLID" || kw == "*INITIAL_STRESS_SHELL";
            if (kw == "*INITIAL_STRESS_SOLID_SET" || kw == "*INITIAL_STRESS_SHELL_SET") { ++unread; if (file.empty()) file = from; }
        }
        if (in) sub.push_back(lines[i]);
    }
    if (sub.empty()) return;
    const auto sc = idrefs::find(sub, deckFw, [](idrefs::Axis ax, int) { return ax == idrefs::Axis::Elem; });
    for (const auto& r : sc.refs) (idrefs::elemFamily(idrefs::keywordOf(sub, r)) == idrefs::ElemFamily::Shell ? shell : solid).insert(r.value);
    unread += sc.notChecked;
    if (file.empty()) file = from;
}

std::string Carried::doubledWhy(const std::set<int>& solids, const std::set<int>& shells, const std::string& how) const {
    int n[2] = {0, 0}, first = 0;
    for (int k = 0; k < 2; ++k)
        for (int eid : k ? shells : solids)
            if ((k ? shell : solid).count(eid)) { if (first == 0) first = eid; ++n[k]; }
    if (n[0] + n[1] == 0 && unread == 0) return std::string();
    const std::string at = "입력 덱" + (file.empty() ? std::string() : "(인클루드 「" + file + "」)");
    std::string s;
    if (n[0] + n[1] > 0)
        s = "초기 응력 카드가 두 벌인 요소 " + std::to_string(n[0] + n[1]) + " 개(솔리드 " + std::to_string(n[0]) + " · 셸 " + std::to_string(n[1]) +
            " · 첫 요소 " + std::to_string(first) + ") — " + at + "에 이미 있는 카드에 이번에 쓴 카드가 더해졌다. 솔버가 둘을 더하는지 하나만 쓰는지는 재지 않았다";
    if (unread > 0)
        s += (s.empty() ? "초기 응력 카드가 두 벌인지 모른다 — " + at + "의 카드 " : " · ") + std::to_string(unread) +
             " 블록은 요소를 읽지 못했다(세트로 적었거나 길이가 맞지 않는다)";
    return s + ". " + how;
}

std::string doubledInDeck(const std::string& deckPath, const std::set<int>& solids, const std::string& how) {
    // 필요한 블록만 담는다 — 큰 덱을 통째로 들지 않는다. sign 은 끌어온 카드의 폭 부호(`*INCLUDE +` · `-`)
    auto blocks = [](const std::string& path, char sign) {
        std::ifstream f(path, std::ios::binary);
        yamlSkipBOM(f);
        std::vector<std::string> out;
        bool in = false;
        for (std::string l; std::getline(f, l);) {
            if (!l.empty() && l.back() == '\r') l.pop_back();
            if (deckscan::isKeywordLine(l)) {
                const std::string kw = deckscan::kwBare(deckscan::keywordToken(l));
                if (kw == "*END") break;
                in = kw == "*KEYWORD" || kw.rfind("*INITIAL_STRESS_S", 0) == 0;
                if (in && sign) l = include_closure::signedKeyword(l, sign);
            }
            if (in) out.push_back(std::move(l));
        }
        return out;
    };
    const auto lines = blocks(deckPath, 0);
    const int fw = deckFieldWidth(lines);
    Carried had;
    had.add(lines, fw);
    for (const auto& inc : include_closure::readPaths(deckPath).files) had.add(blocks(inc.path, inc.sign), fw, inc.path);
    return had.doubledWhy(solids, {}, how);
}

}  // namespace initial_stress
}  // namespace KooRemapper
