// 카드가 어느 케이스(*CASE)에서 읽히나 — 부분 케이스의 범위와 케이스가 고른 부분 케이스를 읽어 두 카드가 함께 읽히는지 답한다(CaseScope.h)
#include "parser/CaseScope.h"

#include "parser/DeckScan.h"
#include "parser/ElementCardLayout.h"   // 덱 · 키워드의 칸 폭

#include <algorithm>
#include <cctype>

namespace KooRemapper {

namespace {

// `*CASE_BEGIN_5` 의 5 — 그 꼴이 아니면 0
int numberAfter(const std::string& kw, const std::string& head) {
    int n = 0;
    return kw.compare(0, head.size(), head) == 0 && deckscan::toInt(kw.substr(head.size()), n) ? n : 0;
}

// 키워드 줄 끝의 `CID = n` — 없으면 0
int taggedSubcase(const std::string& line) {
    const std::string u = deckscan::upper(line);
    const size_t at = u.rfind("CID"), eq = at == std::string::npos ? at : u.find_first_not_of(" \t", at + 3);
    if (eq == std::string::npos || u[eq] != '=' || (u[at - 1] != ' ' && u[at - 1] != '\t')) return 0;   // at 앞에는 늘 `*키워드` 가 있다
    int n = 0;
    return deckscan::toInt(deckscan::trim(u.substr(eq + 1)), n) ? n : 0;
}

}  // namespace

CaseScope::CaseScope(const std::vector<std::string>& lines, const std::map<size_t, size_t>& joined) {
    std::map<int, std::set<int>> cases;   // CASEID → 부분 케이스
    std::set<int> begun;
    const int deckFw = deckFieldWidth(lines);
    for (size_t i = 0; i < lines.size(); ++i) {
        if (!deckscan::isKeywordLine(lines[i])) continue;
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(lines[i]));
        if (const int n = numberAfter(kw, "*CASE_BEGIN_")) begun.insert(n);
        if (kw != "*CASE") continue;
        // Card 1 CASEID JOBID · 명령줄 카드(첫 글자가 숫자인 줄 앞까지) · 부분 케이스 번호 카드(다음 키워드까지)
        const int w = realFieldWidth(keywordFieldWidth(lines[i], deckFw));
        std::set<int>* in = nullptr;
        bool numbers = false;
        for (size_t j = i + 1; j < lines.size() && !deckscan::isKeywordLine(lines[j]); ++j) {
            const size_t c = lines[j].find_first_not_of(" \t\r");
            if (c == std::string::npos || lines[j][0] == '$') continue;
            const auto f = deckscan::cardFields(lines[j], w);
            if (!in) { in = &cases[deckscan::fieldInt(f, 0)]; continue; }
            numbers = numbers || std::isdigit(static_cast<unsigned char>(lines[j][c])) != 0;
            for (size_t k = 0; numbers && k < f.size(); ++k)
                if (const int n = deckscan::fieldInt(f, k)) in->insert(n);
        }
    }
    const bool chosen = !cases.empty();
    if (!chosen) for (int n : begun) cases[n] = {n};
    if (cases.empty()) return;

    std::map<std::set<int>, size_t> known;
    const auto open = [&](size_t line, const std::set<int>& in) {
        const auto it = known.emplace(in, subcases_.size());
        if (it.second) {
            subcases_.push_back(in);
            read_.emplace_back();
            for (const auto& [id, has] : cases) {
                (void)id;
                read_.back().push_back(in.empty() || std::any_of(in.begin(), in.end(), [&has](int n) { return has.count(n) > 0; }));
            }
        }
        from_.push_back({line, it.first->second});
    };
    std::set<int> now;
    open(0, now);
    for (size_t i = 0; i < lines.size(); ++i) {
        const auto inc = joined.find(i);
        if (inc != joined.end()) open(i, now = subcases_[scopeAt(inc->second)]);
        if (!deckscan::isKeywordLine(lines[i])) continue;
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(lines[i]));
        if (const int n = numberAfter(kw, "*CASE_BEGIN_")) now.insert(n);
        if (const int n = numberAfter(kw, "*CASE_END_")) now.erase(n);
        std::set<int> in = now;
        if (const int n = chosen ? taggedSubcase(lines[i]) : 0) in.insert(n);
        if (in != subcases_[from_.back().second]) open(i, in);
    }
}

size_t CaseScope::scopeAt(size_t line) const {
    return (std::upper_bound(from_.begin(), from_.end(), line, [](size_t l, const std::pair<size_t, size_t>& f) { return l < f.first; }) - 1)->second;
}

bool CaseScope::together(size_t a, size_t b) const {
    if (from_.empty()) return true;
    const auto &x = read_[scopeAt(a)], &y = read_[scopeAt(b)];
    for (size_t k = 0; k < x.size(); ++k)
        if (x[k] && y[k]) return true;
    return false;
}

size_t CaseScope::firstTogether(const std::vector<size_t>& at, size_t k) const {
    size_t m = 0;
    while (m < k && !together(at[m], at[k])) ++m;
    return m;
}

}  // namespace KooRemapper
