// 동적 이완 곡선(SIDR 1 인 *DEFINE_CURVE) 지우기 — 가리키는 카드가 있으면 남긴다(dr_curves.h)
#include "dr_curves.h"

#include "battery/BatteryIdShift.h"   // curveCells — 카드마다 곡선 번호 칸의 자리
#include "cli/ConsoleOutput.h"
#include "contact_helpers.h"          // ct_parseContacts — 접촉 카드 자리의 정본
#include "kw_util.h"
#include "parser/CardCut.h"
#include "parser/IncludeClosure.h"

#include <cmath>
#include <map>
#include <set>

namespace {

using KooRemapper::cardcut::Block;

struct DrCurve {
    size_t from = 0, to = 0;         // 주 덱 줄 [from, to)
    std::string id;                  // 견주는 열쇠
    std::vector<std::string> by;     // 가리키는 카드
};

// 번호 칸 글 → 견줄 열쇠: 부호를 떼고 정수로(`5` · `-5` · `5.0` → 5) · `&이름` 은 대문자 글. 번호가 아니면 빈 글
std::string idKey(std::string t) {
    t = kw_trim(t);
    if (!t.empty() && (t[0] == '-' || t[0] == '+')) t.erase(0, 1);
    if (t.empty()) return t;
    if (t[0] == '&') return kw_upper(t);
    char* end = nullptr;
    const double v = std::strtod(t.c_str(), &end);
    if (*end != '\0' || !(v >= 1.0 && v < 2147483648.0) || v != std::floor(v)) return std::string();
    return std::to_string(static_cast<long long>(v));
}

// |값| ≥ 1 인 음수일 때만 곡선 번호인 칸
std::string negativeKey(const std::string& t) { return !t.empty() && t[0] == '-' ? idKey(t) : std::string(); }

// *DEFINE_CURVE 의 꼴 — 둘째 칸이 SIDR 인 것(맨 이름 · _FUNCTION · _SMOOTH)만. *DEFINE_CURVE_TRIM 의 둘째 칸은 TCTYPE 이다
bool hasSidr(const std::string& kw, bool& title) {
    if (kw.rfind("*DEFINE_CURVE", 0) != 0) return false;
    std::string kind = kw.substr(13);
    title = kind.find("_TITLE") != std::string::npos;
    if (title) kind = kind.substr(0, kind.rfind("_TITLE"));
    return kind.empty() || kind == "_FUNCTION" || kind == "_SMOOTH";
}

// 곡선 함수 글의 LCn — n
std::vector<std::string> functionCurves(const std::string& text) {
    std::vector<std::string> out;
    const std::string up = kw_upper(text);
    for (size_t p = up.find("LC"); p != std::string::npos; p = up.find("LC", p + 1)) {
        if (p > 0 && (std::isalnum(static_cast<unsigned char>(up[p - 1])) || up[p - 1] == '_')) continue;
        size_t e = p + 2;
        while (e < up.size() && std::isdigit(static_cast<unsigned char>(up[e]))) ++e;
        if (e > p + 2) out.push_back(idKey(up.substr(p + 2, e - p - 2)));
    }
    return out;
}

bool startsAny(const std::string& kw, std::initializer_list<const char*> heads) {
    for (const char* h : heads) if (kw.rfind(h, 0) == 0) return true;
    return false;
}

std::string joined(const std::vector<std::string>& v, size_t most) {
    std::string s;
    for (size_t i = 0; i < v.size() && i < most; ++i) s += (i ? " · " : "") + v[i];
    return v.size() > most ? s + " 외 " + std::to_string(v.size() - most) : s;
}

void addOnce(std::vector<std::string>& v, const std::string& s) {
    if (std::find(v.begin(), v.end(), s) == v.end()) v.push_back(s);
}

}  // namespace

void dropDrCurves(std::vector<std::string>& lines, const std::string& modelPath, const std::string& op, const KooRemapper::ConsoleOutput& console) {
    using namespace KooRemapper;
    std::vector<DrCurve> dr;
    {
        const int deckFw = deckFieldWidth(lines);
        for (size_t i = 0; i < lines.size(); ++i) {
            bool title = false;
            if (!kw_isKeyword(lines[i]) || !hasSidr(deckscan::kwBare(deckscan::keywordToken(lines[i])), title)) continue;
            DrCurve c;
            c.from = i;
            for (c.to = i + 1; c.to < lines.size() && !kw_isKeyword(lines[c.to]);) ++c.to;
            for (size_t j = i + 1; j < c.to; ++j) {
                const std::string t = kw_trim(lines[j]);
                if (!t.empty() && t[0] == '$') continue;
                if (title) { title = false; continue; }   // 빈 줄이어도 제목 한 줄
                if (t.empty()) continue;
                const auto f = kw_tok10(lines[j], kw_cardWidth(lines[i], deckFw));
                if (f.size() >= 2 && std::atoi(f[1].c_str()) == 1) {
                    c.id = idKey(f[0]);
                    dr.push_back(c);
                }
                break;
            }
            i = c.to - 1;
        }
    }
    if (dr.empty()) return;

    // 가리키는 카드 — 주 덱과 인클루드 닫힘을 LS-DYNA 가 읽는 차례로 이어 첫 *END 까지
    const auto closure = include_closure::readScan(modelPath, lines);
    std::vector<std::string> all = closure.files.empty() ? lines : include_closure::flatten(lines, modelPath, closure);
    all.resize(deckscan::firstEndLine(all));
    const int deckFw = deckFieldWidth(all);
    std::map<std::string, std::vector<std::string>> refs, unknown;                     // 곡선 → 가리키는 카드 · 표가 모르는 카드 가운데 같은 수가 있는 것
    std::vector<std::pair<std::string, std::vector<std::string>>> functions;           // SIDR 1 곡선 함수 → 글 속의 곡선(그 함수가 남을 때만 참조)
    std::set<std::string> wanted;
    for (const auto& c : dr) wanted.insert(c.id);
    std::map<std::string, std::vector<std::string>> named;     // &이름 → 그것을 곡선 칸에 적은 카드(값은 풀지 않는다)
    std::set<std::string> others;                              // 이완 곡선이 아닌 곡선 · 표의 번호
    auto refer = [&](const std::string& key, const std::string& card) {
        if (key.empty()) return;
        if (wanted.count(key)) addOnce(refs[key], card);
        else if (key[0] == '&') addOnce(named[key], card);
    };
    // 모르는 카드의 칸 — 정수로 적은 수나 음수(「음수면 곡선 번호」 꼴)만. 실수로 적은 1.0 은 값이다
    auto suspect = [&](const std::string& cell, const std::string& card) {
        const std::string key = cell.find('.') != std::string::npos ? negativeKey(cell) : idKey(cell);
        if (!key.empty() && wanted.count(key)) addOnce(unknown[key], card);
    };

    const auto blocks = cardcut::blocks(all);
    size_t tableLeft = 0;       // 앞 *DEFINE_TABLE 이 차례로 무는 곡선 가운데 남은 수
    std::string tableName;
    for (const Block& b : blocks) {
        const std::string& kw = b.kw;
        if (startsAny(kw, {"*NODE", "*ELEMENT_S", "*ELEMENT_T", "*ELEMENT_BEAM", "*ELEMENT_DISCRETE", "*ELEMENT_MASS", "*SET_", "*KEYWORD", "*TITLE", "*COMMENT",
                           "*PARAMETER", "*INCLUDE", "*CONTACT", "*INITIAL_VELOCITY", "*INITIAL_STRESS_SOLID",
                           "*INITIAL_STRESS_SHELL", "*INITIAL_STRESS_TSHELL", "*INITIAL_STRAIN", "*INITIAL_TEMPERATURE", "*BOUNDARY_SPC",
                           "*DATABASE_HISTORY", "*DEFINE_BOX", "*DEFINE_COORDINATE", "*DEFINE_VECTOR", "*DEFINE_TRANSFORMATION"}) &&
            !startsAny(kw, {"*ELEMENT_SEATBELT"}))
            continue;
        // implicit · modal 이 이 뒤에 지우고 다시 쓰는 카드(explicit 은 이미 지웠다)
        if (startsAny(kw, {"*CONTROL_IMPLICIT_GENERAL", "*CONTROL_IMPLICIT_DYNAMICS", "*CONTROL_IMPLICIT_SOLUTION", "*CONTROL_IMPLICIT_AUTO",
                           "*CONTROL_IMPLICIT_STABILIZATION", "*CONTROL_IMPLICIT_SOLVER", "*CONTROL_IMPLICIT_EIGENVALUE", "*CONTROL_IMPLICIT_BUCKLE",
                           "*CONTROL_IMPLICIT_FORMING", "*CONTROL_IMPLICIT_ROTATIONAL_DYNAMICS"}))
            continue;
        const int w = kw_cardWidth(all[b.kwLine], deckFw);
        const bool titled = kw.find("_TITLE") != std::string::npos;
        auto field = [&](size_t card, size_t n) {
            if (card >= b.data.size()) return std::string();
            const auto f = cardcut::cut(all[b.data[card]], w).f;
            return n < f.size() ? f[n] : std::string();
        };
        bool title = false;
        if (hasSidr(kw, title)) {
            const std::string id = idKey(field(title, 0));
            if (tableLeft > 0) { --tableLeft; refer(id, tableName); }
            if (!wanted.count(id)) others.insert(id);
            if (kw.rfind("*DEFINE_CURVE_FUNCTION", 0) != 0) continue;
            std::vector<std::string> uses;
            for (size_t n = title + 1; n < b.data.size(); ++n)
                for (const auto& u : functionCurves(all[b.data[n]])) uses.push_back(u);
            if (wanted.count(id)) functions.emplace_back(id, uses);
            else for (const auto& u : uses) refer(u, kw + " " + id);
            continue;
        }
        if (kw == "*DEFINE_TABLE" || kw == "*DEFINE_TABLE_TITLE") {   // Card 1 · VALUE 카드 N 장 — 뒤따르는 곡선 N 개가 그 차례로 표의 곡선이다
            tableLeft = b.data.size() > static_cast<size_t>(titled) + 1 ? b.data.size() - titled - 1 : 0;
            tableName = "*DEFINE_TABLE " + idKey(field(titled, 0));
            others.insert(idKey(field(titled, 0)));
            continue;
        }
        if (startsAny(kw, {"*DEFINE_TABLE", "*DEFINE_CURVE", "*DEFINE_FUNCTION"})) others.insert(idKey(field(titled, 0)));
        if (kw.rfind("*DEFINE_FUNCTION", 0) == 0) {
            for (size_t li : b.data) for (const auto& u : functionCurves(all[li])) refer(u, kw);
            continue;
        }
        std::vector<std::vector<std::string>> cards;
        const int cellW = startsAny(kw, {"*DEFINE_TABLE_2D", "*DEFINE_TABLE_3D"}) ? 20 : w;   // 점 카드가 20 칸이다(Card 1 의 TBID 는 첫 칸이라 같다)
        for (size_t li : b.data) cards.push_back(cardcut::cut(all[li], cellW).f);
        std::vector<std::string> cells;
        if (bat::curveCells(kw, cards, cells)) {
            for (const auto& c : cells) refer(idKey(c), kw);
            continue;
        }
        if (startsAny(kw, {"*PART"})) continue;   // 곡선을 가리키는 칸이 없다
        // 첫 카드의 첫 칸은 그 카드 자신의 번호(재질 · 섹션 …)라 견주지 않는다
        const bool own = startsAny(kw, {"*MAT", "*SECTION", "*EOS", "*HOURGLASS", "*DEFINE"});
        for (size_t n = titled; n < cards.size(); ++n)
            for (size_t f = own && n == static_cast<size_t>(titled) ? 1 : 0; f < cards[n].size(); ++f) suspect(cards[n][f], kw);
    }
    for (const auto& c : ct_parseContacts(all)) {
        const std::string kw = deckscan::kwBare(kw_upper(c.fullKeyword));
        auto field = [&](size_t opt, int n) { return opt < c.optLines.size() && c.optLines[opt] >= 0 ? kw_cardCell(all[c.optLines[opt]], c.cw, n) : std::string(); };
        refer(idKey(field(0, 2)), kw);                                                          // Card A — LCIDAB
        for (int n : {5, 6}) refer(negativeKey(field(0, n)), kw);                               // DEPTH · BSORT 가 음수
        for (int n : {2, 3}) refer(negativeKey(field(2, n)), kw);                               // Card C — DPRFAC · DTSTIF 가 -1 이하
        for (const auto* v : {&c.card4Lines, &c.thrmLines, &c.orfrLines})                       // 형마다 다른 카드(_RIGID · _DRAWBEAD · _THERMAL …)
            for (int li : *v)
                if (li >= 0) for (const auto& f : kw_tok10(all[li], c.cw)) suspect(f, kw);
    }

    // 남기는 곡선 함수가 부르는 곡선도 남긴다 — 더 늘지 않을 때까지
    for (bool grew = true; grew;) {
        grew = false;
        for (auto& f : functions) {
            if (f.second.empty() || !refs.count(f.first)) continue;
            for (const auto& u : f.second) if (u != f.first) refer(u, "*DEFINE_CURVE_FUNCTION " + f.first);
            f.second.clear();
            grew = true;
        }
    }

    std::vector<std::string> kept, guess, blind;
    for (const auto& u : closure.unresolved) addOnce(blind, "읽지 않은 인클루드 " + u.name);
    for (const auto& u : closure.notFollowed) addOnce(blind, "읽지 않은 인클루드 " + u.name + "(" + u.keyword + ")");
    if (closure.depthCut) addOnce(blind, "너무 깊은 인클루드");
    for (const auto& n : named) if (!others.count(n.first)) addOnce(blind, n.first + "(" + joined(n.second, 3) + ")");
    std::vector<bool> rm(lines.size(), false);
    size_t removed = 0;
    for (const auto& c : dr) {
        const auto r = refs.find(c.id);
        if (r != refs.end()) { addOnce(kept, c.id + "(" + joined(r->second, 3) + ")"); continue; }
        if (!c.id.empty() && c.id[0] == '&') addOnce(blind, "곡선 번호 " + c.id);
        const auto u = unknown.find(c.id);
        if (u != unknown.end()) addOnce(guess, c.id + "(" + joined(u->second, 3) + ")");
        for (size_t k = c.from; k < c.to; ++k) rm[k] = true;
        ++removed;
    }
    if (removed > 0) {
        std::vector<std::string> out;
        out.reserve(lines.size());
        for (size_t i = 0; i < lines.size(); ++i) if (!rm[i]) out.push_back(std::move(lines[i]));
        lines = std::move(out);
        console.println("[" + op + "] Removed : " + std::to_string(removed) + " *DEFINE_CURVE (SIDR=1)");
    }
    if (!kept.empty())
        console.warning(op + ": 이완 곡선(SIDR 1)을 가리키는 카드가 있어 남겼다 — 곡선 " + joined(kept, 20) +
                        ". SIDR 1 곡선이 있으면 LS-DYNA 는 해석 앞에 동적 이완 단계를 돈다 — 돌지 않게 하려면 *CONTROL_DYNAMIC_RELAXATION 의 IDRFLG 를 -999 로 적는다");
    if (!guess.empty())
        console.warning(op + ": 지운 이완 곡선의 번호와 같은 수가, 곡선 칸을 모르는 카드에 있다 — 곡선 " + joined(guess, 20) +
                        ". 그 칸이 곡선 번호면 `keep_dr_curves: true` 로 남기고 다시 돌리십시오");
    if (removed > 0 && !blind.empty())
        console.warning(op + ": 지운 이완 곡선을 가리키는지 모르는 자리가 있다 — " + joined(blind, 5) +
                        "(매개변수 값은 풀지 않는다). 가리키면 `keep_dr_curves: true` 로 남기고 다시 돌리십시오");
}

namespace {

// 덱 줄의 이완 카드마다 IDRFLG 칸의 글(카드가 비면 빈 글) — 첫 *END 까지
std::vector<std::string> drFlags(const std::vector<std::string>& lines, int deckFw) {
    using namespace KooRemapper;
    std::vector<std::string> out;
    const size_t end = deckscan::firstEndLine(lines);
    for (const Block& b : cardcut::blocks(lines)) {
        if (b.kwLine >= end) break;
        if (b.kw != "*CONTROL_DYNAMIC_RELAXATION") continue;
        const auto f = b.data.empty() ? std::vector<std::string>() : cardcut::cut(lines[b.data[0]], kw_cardWidth(lines[b.kwLine], deckFw)).f;
        out.push_back(f.size() < 8 ? std::string() : f[7]);
    }
    return out;
}

bool isOff(const std::string& flag) { return std::atoi(flag.c_str()) == -999; }

// 첫 *END 까지의 SIDR 1 · 2 곡선 — (곡선 번호 글, SIDR)
std::vector<std::pair<std::string, int>> drCurveIds(const std::vector<std::string>& lines, int deckFw) {
    using namespace KooRemapper;
    std::vector<std::pair<std::string, int>> out;
    const size_t end = deckscan::firstEndLine(lines);
    for (const Block& b : cardcut::blocks(lines)) {
        if (b.kwLine >= end) break;
        bool title = false;
        if (!hasSidr(b.kw, title) || b.data.size() <= static_cast<size_t>(title)) continue;
        const auto f = cardcut::cut(lines[b.data[title]], kw_cardWidth(lines[b.kwLine], deckFw)).f;
        const int sidr = f.size() < 2 ? 0 : std::atoi(f[1].c_str());
        if (sidr == 1 || sidr == 2) out.emplace_back(idKey(f[0]), sidr);
    }
    return out;
}

// 닫힘의 인클루드 파일에 있는 kws(앞머리가 같은 키워드)를 말하는 글(없으면 빈 글)
std::string leftIn(const KooRemapper::include_closure::Closure& closure, const std::vector<std::string>& kws_) {
    using namespace KooRemapper;
    std::vector<std::string> at;
    for (const auto& f : closure.files) {
        std::vector<std::string> kws;
        for (const auto& l : f.lines) {
            if (!deckscan::isKeywordLine(l)) continue;
            const std::string kw = deckscan::kwBare(deckscan::keywordToken(l));
            if (std::any_of(kws_.begin(), kws_.end(), [&](const std::string& k) { return kw.rfind(k, 0) == 0; })) addOnce(kws, kw);
        }
        if (!kws.empty()) at.push_back(joined(kws, 5) + " 가 인클루드 「" + f.path + "」 안에");
    }
    return at.empty() ? std::string() : "지울 카드 " + joined(at, 5) + " 남아 있다 — 주 덱만 고친다(인클루드 파일은 고치지 않는다)";
}

const std::vector<std::string> kDrCards = {"*CONTROL_DYNAMIC_RELAXATION", "*DATABASE_BINARY_D3DRLF"};

}  // namespace

DrCards readDrCards(const std::vector<std::string>& lines, const std::string& modelPath, const std::string& op, const KooRemapper::ConsoleOutput& console) {
    using namespace KooRemapper;
    const auto closure = include_closure::readScan(modelPath, lines);
    const std::vector<std::string> flat = closure.files.empty() ? std::vector<std::string>() : include_closure::flatten(lines, modelPath, closure);
    const int deckFw = deckFieldWidth(flat.empty() ? lines : flat);
    const auto all = drFlags(flat.empty() ? lines : flat, deckFw);
    DrCards c;
    c.off = !all.empty() && std::all_of(all.begin(), all.end(), isOff);
    for (const auto& f : flat.empty() ? all : drFlags(lines, deckFw))
        if (f[0] == '&' || (std::atoi(f.c_str()) != 0 && !isOff(f))) addOnce(c.on, f);
    if (c.off)
        console.println("[" + op + "] Kept    : *CONTROL_DYNAMIC_RELAXATION (IDRFLG -999 — 이완 단계를 꺼 둔 덱이라 이완 카드와 SIDR 1 곡선을 그대로 둔다)");
    return c;
}

std::string drLeftInIncludes(const std::vector<std::string>& lines, const std::string& modelPath) {
    return leftIn(KooRemapper::include_closure::readScan(modelPath, lines), kDrCards);
}

void warnImplicitLeft(const std::vector<std::string>& lines, const std::string& modelPath, const std::string& op, const std::vector<std::string>& kws,
                      const KooRemapper::ConsoleOutput& console) {
    if (const std::string left = leftIn(KooRemapper::include_closure::readScan(modelPath, lines), kws); !left.empty()) console.warning(op + ": " + left);
}

void warnDrLeft(const std::vector<std::string>& lines, const std::string& modelPath, const std::string& op, const DrCards& cards, int curves,
                const KooRemapper::ConsoleOutput& console) {
    using namespace KooRemapper;
    if (!cards.on.empty())
        console.warning(op + ": 켜진 동적 이완(*CONTROL_DYNAMIC_RELAXATION, IDRFLG " + joined(cards.on, 5) + ")을 지웠다 — 다시 넣으려면 원본의 그 카드를 산출의 *END 앞에 옮겨 적으십시오" +
                        (op == "explicit" ? "(IDRFLG 1 이면 산출에 relax 를 걸어도 된다)" : "(relax 는 *CONTROL_IMPLICIT_* 를 지우므로 이 산출에는 맞지 않는다)"));
    const auto closure = include_closure::readScan(modelPath, lines);
    if (const std::string left = leftIn(closure, kDrCards); !left.empty()) console.warning(op + ": " + left);
    if (curves == 0) return;
    const std::vector<std::string> flat = closure.files.empty() ? std::vector<std::string>() : include_closure::flatten(lines, modelPath, closure);
    const int deckFw = deckFieldWidth(flat.empty() ? lines : flat);
    const auto flags = drFlags(flat.empty() ? lines : flat, deckFw);
    if (!flags.empty() && std::all_of(flags.begin(), flags.end(), isOff)) return;   // 남은 카드가 이완을 끈다
    const auto mine = drCurveIds(lines, deckFw);
    std::vector<std::string> names;
    for (const auto& c : mine) if (c.second == 2 || curves == 2) addOnce(names, c.first + "(SIDR " + std::to_string(c.second) + ")");
    if (!flat.empty())
        for (const auto& c : drCurveIds(flat, deckFw))
            if (std::find(mine.begin(), mine.end(), c) == mine.end()) addOnce(names, "인클루드의 " + c.first + "(SIDR " + std::to_string(c.second) + ")");
    if (!names.empty())
        console.warning(op + ": 이완 단계를 켜는 곡선이 남는다 — 곡선 " + joined(names, 20) +
                        ". SIDR 1 · 2 곡선이 있으면 LS-DYNA 는 해석 앞에 동적 이완 단계를 돈다 — 돌지 않게 하려면 *CONTROL_DYNAMIC_RELAXATION 의 IDRFLG 를 -999 로 적는다");
}
