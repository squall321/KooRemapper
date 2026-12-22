// 격자 요소 카드 걸음(forEachGridCard)과 셸 요소 두께 읽기(shellCardThickness · shellElementThickness) — 셸 두께를 쓰는 op 이 같이 쓴다
#include "parser/GridCardWalk.h"
#include "parser/CardCut.h"
#include "parser/CardFields.h"
#include "parser/DeckScan.h"
#include "parser/IncludeClosure.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <fstream>
#include <limits>

namespace KooRemapper {

namespace {

// 걸음의 한 줄 — 줄 묶음(forEachGridCard)과 덱 글(forEachGridCardInText)이 같은 규칙으로 걷는다
struct GridWalk {
    ElementKeywordInfo info;
    bool in = false;
    // ★COMPOSITE 계열(다른 옵션과 쌓지 않은 것) — 카드는 Card 1 과 그 뒤 층 카드(`compositePlyLine` — 리더 · 색인과 같은 규칙)다(2026-12-04 ·
    //   「COMPOSITE 를 아는 걸음 전부」). 예전엔 줄 수 사다리가 Card 1 한 줄로 보아 층 줄마다 카드로 넘겨 — 이월 적용이 층의 MID 를 EID 로
    //   세었고(EID 겹침 의심) 셸 중간절점 읽기가 층의 두께 · 각을 절점으로 읽었다
    bool composite = false, card1Seen = false;
    int deckFw = 8, fw = 8, remaining = 0;
    GridCard c;

    void line(const std::string& l, size_t i, const Mesh& m, const std::function<void(const GridCard&)>& fn) {
        const size_t g = l.find_first_not_of(" \t");
        if (deckscan::isKeywordLine(l)) {
            in = gridReaderReadsKeyword(l);
            if (in) info = parseElementKeyword(l);
            composite = in && info.dataDependent && gridVariantKeyword(l);
            card1Seen = false;
            fw = keywordFieldWidth(l, deckFw);
            remaining = 0;
            return;
        }
        if (!in) return;
        if (g != std::string::npos && l[g] == '$') return;
        if (g == std::string::npos && remaining == 0) return;
        if (composite && remaining == 0 && card1Seen && compositePlyLine(l, fw)) return;   // 앞 카드의 층 줄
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
            remaining = composite ? 1 : elementCardSpan(info, c.f, pidN).lines;
            card1Seen = true;
            fn(c);
        }
        --remaining;
    }
};

// 덱 글을 줄마다 — 줄 끝 '\n' 을 떼고(getline 과 같다) 마지막 줄은 '\n' 이 없어도 한 줄
template <class Fn>
void eachTextLine(const std::string& text, Fn&& fn) {
    std::string l;
    size_t a = 0, i = 0;
    while (a < text.size()) {
        size_t b = text.find('\n', a);
        if (b == std::string::npos) b = text.size();
        l.assign(text, a, b - a);
        fn(l, i++);
        a = b + 1;
    }
}

}  // namespace

void forEachGridCard(const std::vector<std::string>& L, const Mesh& m, const std::function<void(const GridCard&)>& fn) {
    GridWalk w;
    w.deckFw = w.fw = deckFieldWidth(L);
    for (size_t i = 0; i < L.size(); ++i) w.line(L[i], i, m, fn);
}

void forEachGridCardInText(const std::string& text, const Mesh& m, const std::function<void(const GridCard&)>& fn) {
    std::vector<std::string> kw;   // 덱 칸 폭은 *KEYWORD 줄이 정한다 — 키워드 줄만 모아 정본(deckFieldWidth)에 넘긴다
    eachTextLine(text, [&](const std::string& l, size_t) { if (deckscan::isKeywordLine(l)) kw.push_back(l); });
    GridWalk w;
    w.deckFw = w.fw = deckFieldWidth(kw);
    eachTextLine(text, [&](const std::string& l, size_t i) { w.line(l, i, m, fn); });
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

double shellCardMeanThickness(const std::vector<std::string>& L, const GridCard& c, double sectionT) {
    const std::vector<double> th = shellCardThickness(L, c);
    const size_t corners = deckscan::fieldInt(c.f, 4) == deckscan::fieldInt(c.f, 5) ? 3 : 4;
    double sum = 0.0;
    bool needSection = false;
    for (size_t q = 0; q < corners; ++q) {
        const double t = q < th.size() ? th[q] : 0.0;
        if (!(t >= 0.0)) return std::numeric_limits<double>::quiet_NaN();
        if (t == 0.0) needSection = true;
        sum += t > 0.0 ? t : sectionT;
    }
    return needSection && !(sectionT > 0.0) ? 0.0 : sum / static_cast<double>(corners);
}

std::vector<CompositePly> shellElementPlies(const Mesh& m, int eid) {
    std::vector<CompositePly> out;
    const auto* v = m.variantOf(eid);
    if (!v || v->kw < 0) return out;
    const std::string& kw = m.variantKeywords[static_cast<size_t>(v->kw)];
    if (kw.rfind("*ELEMENT_SHELL", 0) != 0 || kw.find("COMPOSITE") == std::string::npos) return out;
    for (const auto& l : v->extra)
        for (const auto& ply : compositePlies(l, v->fw, kw.find("_LONG") != std::string::npos)) out.push_back(ply);
    return out;
}

std::map<int, double> shellElementThickness(const std::vector<std::string>& L, const Mesh& m) {
    std::map<int, double> out;
    if (std::none_of(L.begin(), L.end(), [](const std::string& l) {
            return !l.empty() && l[0] == '*' && deckscan::keywordToken(l).rfind("*ELEMENT_SHELL_", 0) == 0; }))
        return out;
    auto sectionT = [&](int pid) {
        const auto p = m.parts.find(pid);
        if (p == m.parts.end()) return 0.0;
        const auto s = m.shellSections.find(p->second.sectionId);
        return s == m.shellSections.end() ? 0.0 : s->second.thickness;
    };
    forEachGridCard(L, m, [&](const GridCard& c) {
        if (c.family != ElemFamily::SHELL) return;
        const int eid = deckscan::fieldInt(c.f, 0);
        if (c.thicknessCard) out[eid] = shellCardMeanThickness(L, c, sectionT(deckscan::fieldInt(c.f, 1)));
        else out.erase(eid);   // 같은 번호는 뒤 정의가 이긴다(리더와 같다)
    });
    for (const auto& kv : m.elementVariants) {   // COMPOSITE — 층 줄은 리더가 담은 덧카드 원문
        const int eid = kv.first;
        double sum = 0.0;
        for (const auto& ply : shellElementPlies(m, eid))
            sum += ply.thick >= 0.0 ? ply.thick : std::numeric_limits<double>::quiet_NaN();
        if (sum != 0.0) out[eid] = sum;
    }
    return out;
}

std::map<int, double> shellElementThicknessOfDeck(const std::string& path, const Mesh& m, bool withIncludes) {
    std::vector<std::string> L;
    std::ifstream f(path, std::ios::binary);
    for (std::string ln; std::getline(f, ln);) {
        if (!ln.empty() && ln.back() == '\r') ln.pop_back();
        if (L.empty() && ln.rfind("\xEF\xBB\xBF", 0) == 0) ln.erase(0, 3);
        L.push_back(std::move(ln));
    }
    if (withIncludes) {
        const auto clo = include_closure::read(path, L);
        if (!clo.files.empty()) L = include_closure::flatten(L, path, clo);
    }
    return shellElementThickness(L, m);
}

}  // namespace KooRemapper
