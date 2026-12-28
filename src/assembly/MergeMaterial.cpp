// merge 가 섞는 재질의 밀도 · E · 푸아송비와 열팽창 카드를 읽고 섞고 쓴다 — 단독 merge 와 assemble 의 merge 가 함께 쓴다
#include "assembly/MergeMaterial.h"

#include "export/ExportMaterials.h"      // elasticCells · materialName — 재질마다의 칸 정본
#include "export/ExportModel.h"          // resolveParameters — *PARAMETER 의 값
#include "parser/CardCut.h"
#include "parser/CarryoverPlan.h"        // integralField · realField
#include "parser/ElementCardLayout.h"
#include "parser/IncludeClosure.h"
#include "parser/MaterialIds.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <sstream>

namespace KooRemapper {
namespace mergemat {

namespace {

const char* const kExpansion = "*MAT_ADD_THERMAL_EXPANSION";

bool endsTitle(const std::string& kw) { return kw.size() > 6 && kw.compare(kw.size() - 6, 6, "_TITLE") == 0; }

// 카드 줄의 칸 — 첫 칸이 비면 왼쪽으로 붙여 쓴 짧은 줄이라 공백 토큰
std::vector<std::string> fields(const std::string& line, int w) {
    auto f = cardcut::cut(line, w).f;
    if (!f.empty() && !f[0].empty()) return f;
    f.clear();
    std::istringstream is(line);
    for (std::string t; is >> t;) f.push_back(t);
    return f;
}
std::string cell(const std::vector<std::string>& f, size_t i) { return i < f.size() ? deckscan::trim(f[i]) : std::string(); }

Cell realCell(const std::vector<std::string>& f, size_t i) {
    Cell c;
    c.text = cell(f, i);
    if (c.text.empty()) return c;
    c.kind = carryover::realField(c.text, c.v) ? Cell::Kind::Number : c.text.find_first_of("&<") != std::string::npos ? Cell::Kind::Variable : Cell::Kind::Text;
    return c;
}

// 실수 칸(빈 칸은 0) — 수가 아니면 처음 것을 why 에
double number(const Cell& c, const char* what, std::string& why) {
    if (c.kind == Cell::Kind::Variable || c.kind == Cell::Kind::Text) {
        if (why.empty()) why = std::string(what) + " 칸이 수가 아니다(" + c.text + (c.text[0] == '&' || c.text[0] == '<' ? " — 값을 모르는 변수다)" : ")");
        return 0;
    }
    return c.v;
}
double number(const std::vector<std::string>& f, size_t i, const char* what, std::string& why) { return number(realCell(f, i), what, why); }

// 체적탄성률과 다 풀린 뒤의 전단탄성률로 E · 푸아송비
void relaxed(Material& m, double K, double G, const char* what) {
    if (!m.why.empty()) return;
    if (!(K > 0 && G > 0)) { m.why = std::string("체적탄성률(BULK)이나 다 풀린 뒤의 전단탄성률(") + what + ")이 0 이하라 E 를 셈하지 못한다"; return; }
    m.E = 9.0 * K * G / (3.0 * K + G);
    m.nu = (3.0 * K - 2.0 * G) / (2.0 * (3.0 * K + G));
}

Material readOne(const std::string& keyword, const std::vector<std::string>& L, const matids::Set& s, int w) {
    Material m;
    const ElasticCard c = elasticCard(keyword, L[s.card1], w);
    const std::string& name = c.name;
    m.type = name.substr(5);
    const auto f = fields(L[s.card1], w);
    if (name == "*MAT_GENERAL_VISCOELASTIC") {                  // Card 1 MID RO BULK … · Card 2 이완 곡선 · Card 3 ~ GI BETAI …
        m.rho = number(f, 1, "밀도(RO)", m.why);
        const double K = number(f, 2, "BULK", m.why);
        double G = 0;
        int card = 1;
        for (size_t i = s.card1 + 1; i <= s.last; ++i) {
            if (cardcut::isCommentLine(L[i]) || ++card < 3) continue;
            const auto g = fields(L[i], w);
            const double gi = number(g, 0, "GI", m.why), beta = number(g, 1, "BETAI", m.why);
            if (beta == 0.0) G += gi;
        }
        relaxed(m, K, G, "BETAI 가 0 인 GI 의 합");
    } else if (name == "*MAT_VISCOELASTIC") {                   // MID RO BULK G0 GI BETA
        m.rho = number(f, 1, "밀도(RO)", m.why);
        const double K = number(f, 2, "BULK", m.why), G = number(f, 4, "GI", m.why);
        relaxed(m, K, G, "GI");
    } else if (m.type == "HONEYCOMB" || m.type == "MODIFIED_HONEYCOMB") {   // Vol_II 27410 · 70324 「for compacted honeycomb material」
        m.why = "이 재질의 E 는 다 눌린 뒤의 값이다 — 눌리기 전의 층에 쓰면 단단해진다";
    } else if (m.type == "ELASTIC_FLUID") {                     // Vol_II 18222 — 압력은 K 가 정하고 전단은 점성뿐이다
        m.why = "유체라 전단 강성이 없다 — E · 푸아송비로 섞으면 솔리드가 된다";
    } else if (!c.known) {
        m.why = "첫 카드에 밀도 · E · 푸아송비가 있는 재질이 아니거나 칸을 모르는 재질이다";
    } else {
        m.rho = number(c.rho, "밀도(RO)", m.why);
        m.E = number(c.E, "탄성 계수(E)", m.why);
        m.nu = number(c.nu, "푸아송비(PR)", m.why);
        if (m.why.empty() && !(m.E > 0)) m.why = "탄성 계수(E)가 0 이하다 — 음수면 곡선 번호다";
        if (m.why.empty() && !(m.nu > -1 && m.nu <= 0.5)) m.why = "푸아송비(PR) " + c.nu.text + " 가 -1 ~ 0.5 밖이다";
    }
    return m;
}

}  // namespace

ElasticCard elasticCard(const std::string& keyword, const std::string& card1, int width) {
    ElasticCard c;
    c.name = solver_export::materialName(keyword);
    if (endsTitle(c.name)) c.name.resize(c.name.size() - 6);
    int ro = 0, e = 0, pr = 0;
    if (!(c.known = solver_export::elasticCells(c.name, ro, e, pr))) return c;
    const auto f = fields(card1, width);
    c.rho = realCell(f, static_cast<size_t>(ro));
    c.E = realCell(f, static_cast<size_t>(e));
    c.nu = realCell(f, static_cast<size_t>(pr));
    return c;
}

std::string noElasticReason(const std::string& keyword, const std::string& card1, int width) {
    const auto c = elasticCard(keyword, card1, width);
    const bool visco = c.name == "*MAT_VISCOELASTIC";
    if (!visco && c.name != "*MAT_ELASTIC" && c.name != "*MAT_RIGID" && c.name != "*MAT_PIECEWISE_LINEAR_PLASTICITY") return "";
    const auto f = fields(card1, width);
    const auto text = [](const Cell& x) { return x.kind == Cell::Kind::Variable || x.kind == Cell::Kind::Text; };
    return (visco ? text(realCell(f, 2)) || text(realCell(f, 4)) : text(c.E)) ? "value_not_read" : "e_not_known";
}

std::string rubberCurve(const std::string& card2, int width) {
    const std::string t = cell(deckscan::cardFields(card2, width), 3);
    double v = 0;
    return carryover::realField(t, v) && v == 0 ? std::string() : t;
}

std::vector<std::string> withParameterValues(const std::vector<std::string>& lines, const std::vector<std::string>& params, bool counting) {
    if (params.empty() && std::none_of(lines.begin(), lines.end(), [](const std::string& l) { return l.find('<') != std::string::npos; })) return lines;   // `<0.3*2>` 는 정의 없이도 셈한다
    solver_export::Deck d;
    d.files = {""};
    d.includedBy = {-1};
    d.fieldWidth = deckFieldWidth(lines);
    d.scattered = true;   // 차례와 파일을 잃었다 — 이름마다 정의가 모두 같은 값일 때만 풀린다
    d.counting = counting;
    d.lines = lines;
    d.lines.insert(d.lines.end(), params.begin(), params.end());   // 쓰는 자리 뒤의 정의도 읽는다
    for (size_t i = 0; i < d.lines.size(); ++i) {
        d.origin.push_back({0, static_cast<int>(i) + 1});
        if (!deckscan::isKeywordLine(d.lines[i])) continue;
        if (!d.blocks.empty()) d.blocks.back().end = i;
        solver_export::Block b;
        b.keyword = deckscan::kwBare(deckscan::keywordToken(d.lines[i]));
        b.begin = i;
        b.end = d.lines.size();
        d.blocks.push_back(b);
    }
    std::vector<solver_export::Mark> marks;
    solver_export::resolveParameters(d, marks);
    d.lines.resize(lines.size());
    return d.lines;
}

void parameterBlocks(const std::vector<std::string>& lines, int deckFw, std::vector<std::string>& out) {
    bool on = false;
    const size_t end = std::min(deckscan::firstEndLine(lines), lines.size());
    for (size_t i = 0; i < end; ++i) {
        if (deckscan::isKeywordLine(lines[i])) {
            const std::string kw = deckscan::kwBare(deckscan::keywordToken(lines[i]));
            if ((on = kw.rfind("*PARAMETER", 0) == 0)) out.push_back(kw + (keywordFieldWidth(lines[i], deckFw) >= 20 ? "+" : "-"));
        } else if (on) out.push_back(lines[i]);
    }
}

// 파일 하나를 흘려 읽어 키워드 줄과 *PARAMETER 의 카드만 담는다 — 큰 메시 파일의 절점 · 요소 줄은 담지 않는다. sign(줄) — 키워드 줄에 폭의 부호를 단다
template <class Sign>
static std::vector<std::string> parameterLinesOf(const std::string& path, const Sign& sign) {
    std::ifstream in(path, std::ios::binary);
    std::vector<std::string> keep;
    bool on = false;
    for (std::string l; std::getline(in, l);) {
        if (!l.empty() && l.back() == '\r') l.pop_back();
        if (keep.empty() && l.compare(0, 3, "\xEF\xBB\xBF") == 0) l.erase(0, 3);
        if (deckscan::isKeywordLine(l)) {
            if (deckscan::kwBare(deckscan::keywordToken(l)) == "*END") break;
            on = deckscan::keywordToken(l).rfind("*PARAMETER", 0) == 0;
            keep.push_back(sign(l));
        } else if (on) keep.push_back(l);
    }
    return keep;
}

void includedParameterBlocks(const std::string& mainDeck, int mainFw, std::vector<std::string>& out) {
    for (const auto& f : include_closure::readPaths(mainDeck).files) {
        const auto keep = parameterLinesOf(f.path, [&](const std::string& l) { return include_closure::signedKeyword(l, f.sign); });
        parameterBlocks(keep, hasKeywordCard(keep) ? deckFieldWidth(keep) : mainFw, out);
    }
}

std::vector<std::string> solvedAgainstDeck(const std::vector<std::string>& lines, const std::string& mainDeck, int deckFw) {
    if (std::none_of(lines.begin(), lines.end(), [](const std::string& l) {
            return l.find_first_of("&<") != std::string::npos && l[0] != '$' && !deckscan::isKeywordLine(l); })) return lines;
    std::vector<std::string> params, a{deckFw >= 20 ? "*KEYWORD LONG=Y" : deckFw == 10 ? "*KEYWORD I10=Y" : "*KEYWORD"};
    parameterBlocks(parameterLinesOf(mainDeck, [](const std::string& l) { return l; }), deckFw, params);
    includedParameterBlocks(mainDeck, deckFw, params);
    a.insert(a.end(), lines.begin(), lines.end());
    a = withParameterValues(a, params, true);
    a.erase(a.begin());
    return a;
}

std::vector<std::string> solvedCards(const std::vector<std::string>& mainLines, const std::vector<include_closure::File>& files, bool guess) {
    using Lines = std::vector<std::string>;
    const auto open = [](const std::string& l) { return (l.find('&') != std::string::npos || l.find('<') != std::string::npos) && l[0] != '$'; };
    std::vector<const Lines*> src{&mainLines};
    for (const auto& f : files) src.push_back(&f.lines);
    std::vector<Lines> cards(src.size());
    bool any = false;
    for (size_t k = 0; k < src.size(); ++k) {
        const Lines& L = *src[k];
        const size_t end = std::min(deckscan::firstEndLine(L), L.size());
        for (size_t i = 0, next = 0; i < end; i = next) {
            bool hit = false;
            for (next = i + 1; next < end && !deckscan::isKeywordLine(L[next]); ++next) hit = hit || open(L[next]);
            if (!hit || !deckscan::isKeywordLine(L[i])) continue;
            const std::string kw = deckscan::kwBare(deckscan::keywordToken(L[i]));
            if (kw.rfind("*PARAMETER", 0) == 0 || kw.rfind("*INCLUDE", 0) == 0) continue;
            cards[k].insert(cards[k].end(), L.begin() + static_cast<std::ptrdiff_t>(i), L.begin() + static_cast<std::ptrdiff_t>(next));
            any = true;
        }
    }
    if (!any) return {};
    const int fw = deckFieldWidth(mainLines);               // 폭이 다른 파일은 readScan 이 키워드 줄마다 제 폭을 달아 두었다
    std::vector<Lines> params(src.size());
    Lines all, out;
    for (size_t k = 0; k < src.size(); ++k) {
        parameterBlocks(*src[k], fw, params[k]);
        all.insert(all.end(), params[k].begin(), params[k].end());
        for (auto& l : params[k])                           // 그 파일 안에서는 _LOCAL 의 값이 그 이름의 값이다
            if (const size_t at = l.find("_LOCAL"); deckscan::isKeywordLine(l) && at != std::string::npos) l.erase(at, 6);
    }
    for (const auto& l : mainLines)
        if (deckscan::isKeywordLine(l) && deckscan::keywordToken(l).rfind("*KEYWORD", 0) == 0) { out.push_back(l); break; }
    const Lines head = out;
    const auto solve = [&](const Lines& L, const Lines& p) {
        Lines a = head;
        a.insert(a.end(), L.begin(), L.end());
        a = withParameterValues(a, p, true);
        a.erase(a.begin(), a.begin() + static_cast<std::ptrdiff_t>(head.size()));
        return a;
    };
    for (size_t k = 0; k < src.size(); ++k) {
        if (cards[k].empty()) continue;
        const Lines mine = solve(solve(cards[k], params[k]), all);
        out.insert(out.end(), mine.begin(), mine.end());
        if (!guess || std::none_of(mine.begin(), mine.end(), open)) continue;
        for (size_t o = 0; o < src.size(); ++o) {
            if (o == k || params[o].empty()) continue;
            const Lines other = solve(mine, params[o]);
            if (other != mine) out.insert(out.end(), other.begin(), other.end());
        }
    }
    return out;
}

std::map<int, Material> materials(const std::vector<std::string>& lines, std::vector<std::string>* log) {
    std::map<int, Material> out;
    for (const auto& b : matids::scan(lines).blocks) {
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(lines[b.keyword]));
        for (const auto& s : b.sets) out[s.mid] = readOne(kw, lines, s, b.width);
    }
    if (log)
        for (const auto& l : lines) {
            if (!deckscan::isKeywordLine(l)) continue;
            const std::string kw = deckscan::kwBare(deckscan::keywordToken(l));
            if (kw.rfind("*MAT_", 0) == 0 && kw.rfind(kExpansion, 0) != 0 && !matids::isStructuralKeyword(kw)) log->push_back("[merge-mat] SKIP: " + kw);
        }
    return out;
}

std::string materialWhy(const std::map<int, Material>& mats, int mid) {
    const auto it = mats.find(mid);
    const std::string id = "MID " + std::to_string(mid);
    if (it == mats.end()) return id + " 의 재질 카드가 이 덱에 없다(인클루드 안에 있으면 `flatten_includes: true` · 번호를 매개변수로 적은 *MAT 카드는 읽지 못한다)";
    return it->second.why.empty() ? std::string() : id + " 의 재질 *MAT_" + it->second.type + " 을 섞을 수 없다 — " + it->second.why;
}

std::string rigidWarning(const std::map<int, Material>& mats, const std::map<int, double>& pidVolume, const std::map<int, int>& midOf) {
    std::string who;
    for (const auto& [pid, v] : pidVolume) {
        (void)v;
        const auto mid = midOf.find(pid);
        const auto it = mid == midOf.end() ? mats.end() : mats.find(mid->second);
        if (it == mats.end() || it->second.type.rfind("RIGID", 0) != 0) continue;
        who += (who.empty() ? "PID " : " · PID ") + std::to_string(pid) + "(MID " + std::to_string(it->first) + " *MAT_" + it->second.type + ")";
    }
    // Vol_II 2-230 — *MAT_020 의 E · PR 은 「Reasonable values must be chosen for contact analysis (choice of penalty)」
    return who.empty() ? who : who + " 가 강체다 — 합친 파트는 탄성 재질이라 강체가 사라지고, 섞은 E 에는 접촉 강성에만 쓰던 그 카드의 E 가 들었다. "
                                     "강체로 두려면 그 파트를 빼고 합치고, 변형체로 볼 것이면 실제 재질로 바꾼 뒤(matswap) 합치십시오";
}

std::vector<Expansion> expansions(const std::vector<std::string>& L, int deckFw) {
    std::vector<Expansion> out;
    for (size_t i = 0; i < L.size(); ++i) {
        if (!deckscan::isKeywordLine(L[i])) continue;
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(L[i]));
        if (kw.rfind(kExpansion, 0) != 0) continue;
        const int w = keywordFieldWidth(L[i], deckFw) >= 20 ? 20 : 10;
        std::vector<size_t> rows;
        for (size_t j = i + 1; j < L.size() && !deckscan::isKeywordLine(L[j]); ++j) if (!cardcut::isCommentLine(L[j])) rows.push_back(j);
        for (size_t r = endsTitle(kw) ? 1 : 0; r < rows.size(); ++r) {
            if (cardcut::isBlank(L[rows[r]])) continue;
            const auto f = fields(L[rows[r]], w);
            Expansion e;
            e.keyword = i;
            e.first = e.last = rows[r];
            long long id = 0;
            if (carryover::integralField(cell(f, 0), id) && id > 0 && id <= 2147483647) e.id = static_cast<int>(id);
            if (!cell(f, 1).empty() && !carryover::integralField(cell(f, 1), e.lcid)) e.why = "LCID 칸이 번호가 아니다(" + cell(f, 1) + ")";
            e.mult = number(f, 2, "MULT", e.why);
            // 옛 꼴 — 둘째 줄이 값 하나뿐이고 번호(양의 정수)가 아니다. 매뉴얼 꼴에는 그런 줄이 없다
            if (e.why.empty() && e.lcid == 0 && e.mult == 1.0 && r + 1 < rows.size()) {
                const auto g = fields(L[rows[r + 1]], w);
                double a = 0;
                if (std::count_if(g.begin(), g.end(), [](const std::string& t) { return !deckscan::trim(t).empty(); }) == 1 &&
                    carryover::realField(cell(g, 0), a) && std::fabs(a) < 1) {
                    e.old = true;
                    e.mult = a;
                    e.last = rows[++r];
                }
            }
            if (!e.old && e.why.empty() && e.mult == 0.0) {     // 0 · 빈 칸은 기본값 1.0 이다
                if (e.lcid != 0) e.mult = 1.0;
                else e.why = "LCID 와 MULT 가 둘 다 0 이거나 비었다 — LS-DYNA 는 빈 MULT 를 기본값 1.0 으로 읽는다. 계수를 MULT 에 적거나, 팽창이 없는 파트면 그 카드를 지우십시오";
            }
            out.push_back(std::move(e));
        }
    }
    return out;
}

bool owns(const Expansion& e, int pid, int mid, const PidsOfMid& pidsOfMid) {
    if (e.id <= 0) return false;
    return e.old && !pidsOfMid(e.id).empty() ? e.id == mid : e.id == pid;
}

Mixed mix(const std::vector<Expansion>& all, const std::map<int, double>& pidVolume, const std::map<int, int>& midOf, const PidsOfMid& pidsOfMid) {
    Mixed m;
    double total = 0;
    for (const auto& [pid, v] : pidVolume) total += v;
    int firstPid = 0;
    for (const auto& [pid, v] : pidVolume) {
        const Expansion* e = nullptr;
        const auto mid = midOf.find(pid);
        for (const auto& x : all) {
            if (!owns(x, pid, mid == midOf.end() ? 0 : mid->second, pidsOfMid)) continue;
            // 옛 꼴끼리면 뒤 카드다 — 전의 merge 는 옮긴 카드들 뒤에 섞은 카드를 적었다
            if (e && !(e->old && x.old) && (e->lcid != x.lcid || e->mult != x.mult)) {
                m.why = "PID " + std::to_string(pid) + " 의 " + kExpansion + " 가 둘이고 값이 다르다(줄 " + std::to_string(e->first + 1) + " · " + std::to_string(x.first + 1) + ") — 하나만 남기십시오";
                return m;
            }
            e = &x;
        }
        if (!e || !(total > 0)) continue;
        if (!e->why.empty()) {
            m.why = "PID " + std::to_string(pid) + " 의 " + kExpansion + "(줄 " + std::to_string(e->first + 1) + ") — " + e->why;
            return m;
        }
        if (firstPid && e->lcid != m.lcid) {
            m.why = "PID " + std::to_string(firstPid) + "(LCID " + std::to_string(m.lcid) + ") 와 PID " + std::to_string(pid) + "(LCID " + std::to_string(e->lcid) +
                    ") 의 열팽창 계수가 서로 다른 곡선이거나 곡선과 상수다 — 합친 카드 한 장에 섞어 담을 수 없다";
            return m;
        }
        if (!firstPid) { firstPid = pid; m.lcid = e->lcid; }
        m.mult += v / total * e->mult;
    }
    m.card = m.mult != 0;
    return m;
}

std::string text(const Mixed& m) {
    char buf[64];
    snprintf(buf, sizeof(buf), "%.4E", m.mult);
    return (m.lcid ? "LCID " + std::to_string(m.lcid) + " x " : std::string()) + buf;
}

std::string card(int pid, const Mixed& m) {
    if (!m.card) return "";
    char buf[64];
    snprintf(buf, sizeof(buf), "%10d%10lld%10.3E\n", pid, m.lcid, m.mult);
    return std::string(kExpansion) + "\n$#     pid      lcid      mult\n" + buf;
}

std::string expansionWarning(const std::vector<Expansion>& all) {
    auto say = [&](const char* what, const std::function<bool(const Expansion&)>& pick) {
        size_t n = 0;
        std::string at;
        for (const auto& e : all) if (pick(e) && ++n <= 5) at += (at.empty() ? "줄 " : ", ") + std::to_string(e.first + 1);
        return n ? std::string(kExpansion) + " " + std::to_string(n) + " 장(" + at + (n > 5 ? " …" : "") + ")" + what : std::string();
    };
    const std::string a = say("이 2026-12-23 전의 merge 가 쓴 꼴이다(LCID 0 · MULT 1.0 에 계수가 둘째 줄) — LS-DYNA 는 첫 칸을 PID 로, MULT 1.0 을 계수로 읽는다. "
                              "합치는 파트의 것은 첫 칸을 MID 로 · 계수를 둘째 줄에서 읽어 섞었고, 합치지 않는 파트의 것은 그대로 두었다 — 첫 칸에 PID 를, MULT 에 계수를 적고 둘째 줄을 지우십시오",
                              [](const Expansion& e) { return e.old; });
    const std::string b = say("의 PID 칸을 번호로 읽지 못했다 — 합치는 파트의 것이어도 섞지 않았다", [](const Expansion& e) { return e.id <= 0; });
    return a + (a.empty() || b.empty() ? "" : " · ") + b;
}

std::set<size_t> absorbed(const std::vector<Expansion>& all, const std::set<int>& dead, const PidsOfMid& pidsOfMid, std::vector<size_t>& cards, std::vector<size_t>& left) {
    std::set<size_t> drop;
    std::map<size_t, std::pair<size_t, bool>> blocks;           // 키워드 줄 → (끝 줄, 남는 카드가 있나)
    for (const auto& e : all) {
        const std::vector<int> users = e.old ? pidsOfMid(e.id) : std::vector<int>();
        const bool gone = users.empty() ? dead.count(e.id) > 0 : std::all_of(users.begin(), users.end(), [&](int p) { return dead.count(p) > 0; });
        auto& b = blocks[e.keyword];
        b.first = e.last;
        if (!gone) {
            b.second = true;
            if (e.old && dead.count(e.id)) left.push_back(e.first);
            continue;
        }
        cards.push_back(e.first);
        for (size_t i = e.first; i <= e.last; ++i) drop.insert(i);
    }
    for (const auto& [kw, b] : blocks) if (!b.second) for (size_t i = kw; i <= b.first; ++i) drop.insert(i);
    return drop;
}

}  // namespace mergemat
}  // namespace KooRemapper
