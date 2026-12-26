// 덱의 변수 — *PARAMETER 류의 정의와 식을 매뉴얼의 규칙으로 풀어 카드의 &변수 칸을 값으로 적는다
#include "export/ExportCards.h"
#include "export/ExportModel.h"

#include "parser/CardCut.h"
#include "parser/CarryoverPlan.h"        // integralField · realField
#include "parser/ElementCardLayout.h"
#include "parser/NewNodeRefs.h"          // realField — 실수 하나를 칸에

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <functional>
#include <map>
#include <set>
#include <sstream>

namespace KooRemapper {
namespace solver_export {

namespace {

bool nameChar(char c) { return std::isalnum(static_cast<unsigned char>(c)) || c == '_'; }
bool starts(const std::string& s, const char* head) { return s.rfind(head, 0) == 0; }

struct Value {
    char type = 0;          // I · R · C(글자), 0 = 풀지 못했다
    long long i = 0;
    double r = 0;
    std::string text;       // 덱에 적힌 글(*PARAMETER 의 값 · C). 식의 값은 비었다
    double real() const { return type == 'I' ? static_cast<double>(i) : r; }
    bool number() const { return type == 'I' || type == 'R'; }
};
Value whole(long long v) { Value x; x.type = 'I'; x.i = v; return x; }
Value real(double v) { Value x; if (std::isfinite(v)) { x.type = 'R'; x.r = v; } return x; }

// 식 하나 — Vol_I *PARAMETER_EXPRESSION Remark 2 · 3: 정수끼리는 정수 셈(2/5 는 0), 앞의 - 가 ** 보다 먼저(-3**2 는 9), 각은 라디안
class Expression {
public:
    using Lookup = std::function<Value(const std::string&)>;
    Expression(const std::string& s, const Lookup& look) : s_(s), look_(look) {}
    Value value() {
        const Value v = sum();
        return blank() && p_ >= s_.size() ? v : Value();
    }

private:
    const std::string& s_;
    const Lookup& look_;
    size_t p_ = 0;

    bool blank() { while (p_ < s_.size() && std::isspace(static_cast<unsigned char>(s_[p_]))) ++p_; return true; }
    bool eat(const char* t) {
        blank();
        const size_t n = std::string(t).size();
        if (s_.compare(p_, n, t) != 0) return false;
        p_ += n;
        return true;
    }
    template <class I, class R>
    static Value both(const Value& a, const Value& b, I&& i, R&& r) {
        if (!a.number() || !b.number()) return Value();
        long long v = 0;
        if (a.type == 'I' && b.type == 'I') return i(a.i, b.i, v) ? whole(v) : Value();
        return real(r(a.real(), b.real()));
    }
    Value sum() {
        Value v = product();
        for (;;) {
            if (eat("+")) v = both(v, product(), [](long long a, long long b, long long& o) { return !__builtin_add_overflow(a, b, &o); }, [](double a, double b) { return a + b; });
            else if (eat("-")) v = both(v, product(), [](long long a, long long b, long long& o) { return !__builtin_sub_overflow(a, b, &o); }, [](double a, double b) { return a - b; });
            else return v;
        }
    }
    Value product() {
        Value v = power();
        for (;;) {
            blank();
            if (s_.compare(p_, 2, "**") == 0) return Value();
            if (eat("*")) v = both(v, power(), [](long long a, long long b, long long& o) { return !__builtin_mul_overflow(a, b, &o); }, [](double a, double b) { return a * b; });
            else if (eat("/")) v = both(v, power(), [](long long a, long long b, long long& o) { if (b == 0) return false; o = a / b; return true; }, [](double a, double b) { return a / b; });
            else return v;
        }
    }
    Value power() {
        const Value a = unary();
        if (!eat("**")) return a;
        return both(a, power(),
                    [](long long x, long long n, long long& o) {      // 정수의 음수 거듭제곱은 매뉴얼에 없다 — 풀지 않는다
                        if (n < 0 || n > 62) return false;
                        o = 1;
                        while (n-- > 0) if (__builtin_mul_overflow(o, x, &o)) return false;
                        return true;
                    },
                    [](double x, double y) { return std::pow(x, y); });
    }
    Value unary() {
        if (eat("+")) return unary();
        if (!eat("-")) return atom();
        Value v = unary();
        v.i = -v.i;
        v.r = -v.r;
        return v;
    }
    Value atom() {
        if (eat("(")) { const Value v = sum(); return eat(")") ? v : Value(); }
        blank();
        if (p_ >= s_.size()) return Value();
        if (std::isdigit(static_cast<unsigned char>(s_[p_])) || s_[p_] == '.') return literal();
        const bool ref = s_[p_] == '&';
        const size_t a = p_ += ref;
        while (p_ < s_.size() && nameChar(s_[p_])) ++p_;
        const std::string name = s_.substr(a, p_ - a);
        if (name.empty()) return Value();
        if (!ref) {
            if (eat("(")) return call(deckscan::upper(name));
            if (deckscan::upper(name) == "PI") return real(std::acos(-1.0));
        }
        const Value v = look_(name);
        return v.number() ? v : Value();
    }
    Value literal() {
        const size_t a = p_;
        bool dot = false;
        while (p_ < s_.size() && (std::isdigit(static_cast<unsigned char>(s_[p_])) || (s_[p_] == '.' && !dot))) dot = s_[p_++] == '.' || dot;
        const size_t e = p_;
        if (p_ < s_.size() && std::strchr("eEdD", s_[p_])) {
            size_t q = p_ + 1;
            if (q < s_.size() && (s_[q] == '+' || s_[q] == '-')) ++q;
            if (q < s_.size() && std::isdigit(static_cast<unsigned char>(s_[q]))) { while (q < s_.size() && std::isdigit(static_cast<unsigned char>(s_[q]))) ++q; p_ = q; }
        }
        std::string t = s_.substr(a, p_ - a);
        long long i = 0;
        if (!dot && p_ == e) return carryover::integralField(t, i) ? whole(i) : Value();
        for (char& c : t) if (c == 'd' || c == 'D') c = 'e';
        return real(std::strtod(t.c_str(), nullptr));
    }
    Value call(const std::string& f) {
        if (f == "PI") return eat(")") ? real(std::acos(-1.0)) : Value();
        const Value x = sum();
        Value y;
        const bool two = f == "ATAN2" || f == "MIN" || f == "MAX" || f == "MOD" || f == "SIGN";
        if (two && !(eat(",") && (y = sum()).number())) return Value();
        if (!eat(")") || !x.number()) return Value();
        const double v = x.real(), w = y.real();
        const bool ints = x.type == 'I' && (!two || y.type == 'I');
        auto toInt = [](double a) { return std::fabs(a) < 9e18 ? whole(static_cast<long long>(a)) : Value(); };
        if (f == "MIN") return ints ? whole(std::min(x.i, y.i)) : real(std::min(v, w));
        if (f == "MAX") return ints ? whole(std::max(x.i, y.i)) : real(std::max(v, w));
        if (f == "MOD") {                                             // 정수만 — 실수는 반올림한다
            const Value a = toInt(std::round(v)), b = toInt(std::round(w));
            return a.number() && b.number() && b.i != 0 ? whole(a.i % b.i) : Value();
        }
        if (f == "ABS") return ints ? whole(std::llabs(x.i)) : real(std::fabs(v));
        if (f == "SIGN") return ints ? whole(y.i < 0 ? -std::llabs(x.i) : std::llabs(x.i)) : real(std::copysign(std::fabs(v), w));
        if (f == "INT") return toInt(v);
        if (f == "NINT") return toInt(std::round(v));
        static const std::map<std::string, double (*)(double)> one = {
            {"SIN", std::sin}, {"COS", std::cos}, {"TAN", std::tan}, {"ASIN", std::asin}, {"ACOS", std::acos}, {"ATAN", std::atan}, {"SINH", std::sinh}, {"COSH", std::cosh}, {"TANH", std::tanh},
            {"ASINH", std::asinh}, {"ACOSH", std::acosh}, {"ATANH", std::atanh}, {"SQRT", std::sqrt}, {"EXP", std::exp}, {"LOG", std::log}, {"LOG10", std::log10}, {"AINT", std::trunc}, {"ANINT", std::round},
            {"CSC", [](double a) { return 1 / std::sin(a); }}, {"SEC", [](double a) { return 1 / std::cos(a); }}, {"CTN", [](double a) { return 1 / std::tan(a); }}, {"FLOAT", [](double a) { return a; }}};
        if (f == "ATAN2") return real(std::atan2(v, w));
        const auto it = one.find(f);
        return it == one.end() ? Value() : real(it->second(v));
    }
};

bool differs(const Value& a, const Value& b) { return a.type != b.type || a.real() != b.real() || (a.type == 'C' && a.text != b.text); }

// 변수 표 — 정의를 덱의 차례로 쌓고, 줄마다 그 자리에서 보이는 값을 준다
struct Table {
    using Names = std::set<std::string>;
    struct Def { size_t line; Value v; Names uses; };               // uses — 식이 쓰는 이름(적힌 그대로)
    const Deck& deck;
    std::map<std::pair<int, std::string>, std::vector<Def>> defs;   // (파일 차례 — 전역은 -1, 이름) → 정의
    Names half;                                                     // 정의 카드에 있으나 정의로 읽지 못한 이름(형 글자가 없거나 틀렸다)
    std::set<std::pair<int, std::string>> isMutable;
    std::map<size_t, std::string> twice;                            // 블록 → 앞에 이미 있어 쓰지 않은 이름
    Names apart;                                                    // deck.scattered — 값을 정하지 않는 이름(_LOCAL 이거나 정의 하나가 읽히지 않는다)

    explicit Table(const Deck& d) : deck(d) {}

    // LOCAL 은 그 파일과 그 파일이 끌어온 파일에서만 보이고, 같은 이름의 전역을 가린다(Vol_I *PARAMETER Remark 5)
    template <class Fn>
    void scopes(size_t line, Fn&& fn) const {
        for (int f = deck.origin[line].first; f >= 0; f = deck.includedBy[static_cast<size_t>(f)]) if (!fn(f)) return;
        fn(-1);
    }
    const Def* at(const std::string& name, size_t line) const {     // 그 자리에서 보이는 정의. 없으면 nullptr
        const Def* got = nullptr;
        const std::string key = deckscan::upper(name);
        scopes(line, [&](int f) {
            const auto it = defs.find({f, key});
            if (it == defs.end()) return true;
            got = &it->second.front();                              // 쓰는 자리 뒤에서만 정의했으면 그 처음 것
            for (const Def& d : it->second) if (d.line < line) got = &d;
            return false;
        });
        return got;
    }
    Value find(const std::string& name, size_t line) const {
        if (deck.scattered) return sole(deckscan::upper(name));
        const Def* d = at(name, line);
        return d ? d->v : Value();
    }
    Value sole(const std::string& key) const {                      // 정의가 모두 셈되고 같은 값일 때만 그 값
        const auto it = defs.find({-1, key});
        if (it == defs.end() || apart.count(key)) return Value();
        const Value& v = it->second.front().v;
        return std::any_of(it->second.begin(), it->second.end(), [&](const Def& d) { return !d.v.type || differs(d.v, v); }) ? Value() : v;
    }
    Value solve(const std::string& text, size_t line, Names* uses = nullptr) const {
        const Expression::Lookup look = [&](const std::string& n) { if (uses) uses->insert(n); return find(n, line); };
        return Expression(text, look).value();
    }
    // 정의가 어디에도 없어 name 의 값을 알 수 없으면 그 이름을 out 에 — 정의가 식이면 그 식이 쓰는 이름까지 따라간다
    void lacking(const std::string& name, size_t line, Names& out, std::set<const Def*>& seen) const {
        const Def* d = at(name, line);
        if (!d) { if (!half.count(deckscan::upper(name))) out.insert(name); return; }
        if (!d->v.type && seen.insert(d).second) for (const auto& n : d->uses) lacking(n, d->line, out, seen);
    }
    // 그런 이름들을 보고에 적을 글로
    Names undefined(const Names& used, size_t line) const {
        Names say;
        for (const auto& u : used) {
            Names no;
            std::set<const Def*> seen;
            lacking(u, line, no, seen);
            for (const auto& n : no) {
                const std::string key = deckscan::upper(n);
                const bool other = std::any_of(defs.begin(), defs.end(), [&](const auto& d) { return d.first.second == key; });
                say.insert("&" + n + (key != deckscan::upper(u) ? "(&" + u + " 의 정의가 쓴다)" : other ? "(다른 파일의 *PARAMETER_LOCAL 은 여기서 보이지 않는다)" : ""));
            }
        }
        return say;
    }
};

std::string stripped(const std::string& l) { return l.substr(0, l.find('$')); }
std::vector<std::string> commas(const std::string& l) {
    std::vector<std::string> f;
    size_t p = 0;
    for (size_t q; (q = l.find(',', p)) != std::string::npos; p = q + 1) f.push_back(l.substr(p, q - p));
    f.push_back(l.substr(p));
    return f;
}

struct Raw { size_t line; std::string cell, text; };        // 정의 하나 — PRMR 칸 · VAL 칸(식)

std::vector<Raw> rawDefs(const Deck& deck, const Block& b, bool expression, size_t w) {
    std::vector<Raw> v;
    for (size_t j = b.begin + 1; j < b.end; ++j) {
        const std::string& l = deck.lines[j];
        if (cardcut::isCommentLine(l) || cardcut::isBlank(l)) continue;
        const std::string body = stripped(l);
        const size_t comma = cards::commaCard(body) ? body.find(',') : std::string::npos;      // 「R x  max(a,b)」 의 쉼표는 함수의 것이다
        if (expression) {
            if (!v.empty() && cardcut::isBlank(body.substr(0, w))) { v.back().text += " " + deckscan::trim(body); continue; }        // 앞 10 칸이 비면 이어 적은 식이다
            const bool free = comma != std::string::npos;
            const std::string head = deckscan::trim(free ? body.substr(0, comma) : body.substr(0, w)), rest = free ? body.substr(comma + 1) : body.size() > w ? body.substr(w) : std::string();
            if (!head.empty()) v.push_back({j, head, rest});
            continue;
        }
        std::vector<std::string> f = comma != std::string::npos ? commas(body) : std::vector<std::string>();
        if (f.empty()) for (size_t p = 0; p < body.size() && p < 8 * w; p += w) f.push_back(body.substr(p, w));
        for (size_t k = 0; k < f.size() && (k < 8 || comma != std::string::npos); k += 2)
            if (const std::string c = deckscan::trim(f[k]); !c.empty()) v.push_back({j, c, k + 1 < f.size() ? deckscan::trim(f[k + 1]) : std::string()});
    }
    return v;
}

// 정의를 읽는다. 식이 뒤에서 정의한 이름을 쓰면 다 읽은 뒤 다시 푼다
void define(Table& t, int deckFw) {
    struct Late { std::pair<int, std::string> key; size_t at; char type; std::string text; size_t line; };
    std::vector<Late> late;
    const bool scattered = t.deck.scattered;                 // 식은 모든 정의를 본 뒤(아래 late)에만 푼다 — 뒤에 갈리는 정의가 올 수 있다
    bool accept = false, flagged = false;                    // *PARAMETER_DUPLICATION — 2 · 4 면 새 정의를 받는다(첫 카드만 · 기본은 앞의 것)
    auto solve = [&](char type, const std::string& text, size_t line, Table::Names* uses = nullptr) {
        const Value v = t.solve(text, line, uses);
        if (!v.number() || v.type == type) return v;
        if (type == 'R') return real(v.real());
        return std::fabs(v.r) < 9e18 ? whole(static_cast<long long>(v.r)) : Value();
    };
    for (size_t bi = 0; bi < t.deck.blocks.size(); ++bi) {
        const Block& b = t.deck.blocks[bi];
        if (b.begin == b.end || !starts(b.keyword, "*PARAMETER")) continue;
        const size_t w = keywordFieldWidth(t.deck.lines[b.begin], deckFw) >= 20 ? 20 : 10;
        if (b.keyword == "*PARAMETER_DUPLICATION") {
            for (size_t j = b.begin + 1; j < b.end && !flagged; ++j) {
                long long n = 0;
                if (cardcut::isCommentLine(t.deck.lines[j])) continue;
                const auto f = cardcut::cut(t.deck.lines[j], static_cast<int>(w)).f;
                flagged = true;
                accept = !f.empty() && carryover::integralField(f[0], n) && (n == 2 || n == 4);
            }
            continue;
        }
        const bool expression = cards::has(b.keyword, "_EXPRESSION"), local = cards::has(b.keyword, "_LOCAL"), mut = cards::has(b.keyword, "_MUTABLE");
        std::vector<Raw> raw = rawDefs(t.deck, b, expression, w);
        if (b.keyword == "*PARAMETER_TYPE") {                // PRMR VAL PRTYP — 한 줄에 하나
            std::vector<Raw> one;
            for (const Raw& r : raw) if (one.empty() || one.back().line != r.line) one.push_back(r);
            raw = one;
        }
        for (const Raw& r : raw) {
            const char type = static_cast<char>(std::toupper(static_cast<unsigned char>(r.cell[0])));
            const std::string name = deckscan::upper(deckscan::trim(r.cell.substr(1)));
            if ((type != 'I' && type != 'R' && type != 'C') || name.empty() || !std::all_of(name.begin(), name.end(), nameChar)) {
                std::istringstream words(deckscan::upper(r.cell));      // 칸을 넘겨 적은 「R mb  2.5e-6」 이면 이름 칸이 「R mb  2.5e」 다
                for (std::string x, first; words >> x;) {
                    t.half.insert(x);
                    t.half.insert(x.substr(1));
                    if (first.empty() ? x.size() > 1 : first.size() == 1) t.apart.insert(first.empty() ? x.substr(1) : x);        // 이름은 형 글자 뒤의 첫 글이다
                    first += x;
                }
                continue;
            }
            const std::pair<int, std::string> key{local && !scattered ? t.deck.origin[r.line].first : -1, name};
            if (local) t.apart.insert(name);
            bool known = t.defs.count(key) != 0, changeable = t.isMutable.count(key) != 0;
            if (local) t.scopes(r.line, [&](int f) { if (f >= 0 && t.defs.count({f, name})) { known = true; changeable = changeable || t.isMutable.count({f, name}); } return f >= 0; });
            Value v;
            Table::Names uses;
            const bool formula = expression || r.text.find_first_of("&<") != std::string::npos;
            const std::string text = expression || r.text.find('<') == std::string::npos ? r.text : r.text.substr(1, r.text.rfind('>') - 1);
            if (type == 'C') { v.type = 'C'; v.text = deckscan::trim(r.text); }
            else if (formula) { if (!scattered) v = solve(type, text, r.line, &uses); }
            else if (type == 'I' ? !r.text.empty() && carryover::integralField(r.text, v.i) : carryover::realField(r.text, v.r)) { v.type = type; v.text = r.text; }
            if (known && !changeable && !accept && !scattered) {
                if (differs(v, t.find(name, r.line))) t.twice[bi] += (t.twice[bi].empty() ? "" : " · ") + name;
                continue;
            }
            if (!known && mut) t.isMutable.insert(key);
            t.defs[key].push_back({r.line, v, uses});
            if (!v.type && (scattered ? formula : expression)) late.push_back({key, t.defs[key].size() - 1, type, text, r.line});
        }
    }
    for (bool again = !late.empty(); again;) {
        again = false;
        for (Late& e : late) {
            Value& v = t.defs[e.key][e.at].v;
            if (!v.type) again = (v = solve(e.type, e.text, e.line)).type != 0 || again;
        }
    }
}

// 값을 w 칸에 들 글로. 들지 않거나 값이 1 % 넘게 달라지면 빈 글. rounded 는 자릿수가 준 것
std::string written(const Value& v, bool minus, size_t w, bool& rounded) {
    if (v.type == 'C') return minus || v.text.size() > w ? std::string() : v.text;
    if (v.type == 'I') { const std::string s = std::to_string(minus ? -v.i : v.i); return s.size() > w ? std::string() : s; }
    const double x = minus ? -v.r : v.r;
    std::string s = minus ? "" : v.text;
    if (minus && !v.text.empty()) s = v.text[0] == '-' ? v.text.substr(1) : "-" + v.text.substr(v.text[0] == '+');
    if (!s.empty() && s.size() <= w) return s;
    s = deckscan::trim(newnoderefs::realField(x, static_cast<int>(std::min<size_t>(w, 20))));
    double back = 0;
    if (s.empty() || !carryover::realField(s, back) || std::fabs(back - x) > 0.01 * std::fabs(x)) return std::string();     // 좁은 칸의 1.5e-6 이 0.0 이 되지 않게
    rounded = std::fabs(back - x) > 1e-6 * std::fabs(x);
    return s;
}

}  // namespace

// 칸 폭이 고르지 않은 절점 · 요소 카드 — i 정수 칸(표준 8 · I10 10 · LONG 20) · r 실수 칸(16 · 16 · 20)
static const std::pair<const char*, const char*> kMeshCells[] = {
    {"*NODE", "irrrii"},              {"*ELEMENT_MASS", "iiri"},      {"*ELEMENT_MASS_NODE_SET", "iiri"}, {"*ELEMENT_MASS_PART", "irrii"},
    {"*ELEMENT_MASS_PART_SET", "irrii"}, {"*ELEMENT_DISCRETE", "iiiiirir"}, {"*ELEMENT_SEATBELT", "iiiiirii"}, {"*ELEMENT_SPH", "iiri"},
    {"*ELEMENT_SPH_VOLUME", "iiri"},
};
const char* meshCells(const std::string& kw) {
    for (const auto& [k, p] : kMeshCells) if (kw == k) return p;
    return nullptr;
}

std::string joined(const std::set<std::string>& names) {
    std::string o;
    for (const auto& x : names) o += (o.empty() ? "" : " · ") + x;
    return o;
}
std::string undefinedWhy(const std::set<std::string>& names) {
    std::set<std::string> apart, none;                 // & 뒤를 띄운 글(정의가 있어도 읽히지 않는다) · 정의가 없는 변수
    for (const auto& n : names) (n.size() < 2 || n[1] == ' ' ? apart : none).insert(n);
    return (none.empty() ? std::string() : "변수 " + joined(none) + " 의 정의가 덱과 끌어온 파일에 없다") + (none.empty() || apart.empty() ? "" : " · ") +
           (apart.empty() ? std::string() : "「" + joined(apart) + "」 은 변수로 읽히지 않는다(& 바로 뒤에 이름이 와야 한다)");
}

// `_ID` 가 붙어 벌마다 ID 줄(번호 · 제목)이 오는 카드의 ID 줄들. 매뉴얼은 벌마다 적으라 하지만(Vol_I 5-76 · 5-130 · 33-99 · 33-115) 하나만 적고 카드를 이어 적은 덱도 있어 둘째 벌부터는
// 글로 가린다 — 값이 아닌 글이 있거나 번호뿐이면 ID 줄이다. 번호 뒤가 「&이름」 하나뿐이면, 두 칸으로는 서지 않는 구속 · 강제 운동 · *LOAD_SEGMENT 에서는 늘, 다른 카드에서는 그 이름의
// 정의가 없을 때 제목이다. ID 줄 뒤에는 카드가 와야 하므로 마지막 줄은 카드다. 그렇게 읽어도 ID 줄 없이 이어지는 카드가 남으면 ID 줄을 하나만 적은 블록이라, 정의가 없는
// 변수 하나뿐인 줄도 카드다(2026-12-26 — 예전엔 그 카드가 말없이 빠졌다)
static std::set<size_t> idLinesOf(const Deck& d, const Block& b, const Table& t) {
    const std::string& kw = b.keyword;
    const bool full = starts(kw, "*BOUNDARY_SPC_") || starts(kw, "*BOUNDARY_PRESCRIBED_MOTION") || kw == "*LOAD_SEGMENT_ID";
    std::set<size_t> ids;
    if (b.begin == b.end || kw.size() < 3 || kw.compare(kw.size() - 3, 3, "_ID") != 0 || !(full || idPerCard(kw))) return ids;
    std::vector<size_t> rows;
    for (size_t j = b.begin + 1; j < b.end; ++j) if (!cardcut::isCommentLine(d.lines[j])) rows.push_back(j);
    while (!rows.empty() && cardcut::isBlank(d.lines[rows.back()])) rows.pop_back();
    const int w = keywordFieldWidth(d.lines[b.begin], d.fieldWidth) >= 20 ? 20 : 10;
    enum Kind { Blank, Number, Known, Unknown, Text };  // 값을 아는 변수 · 정의가 없는 변수 · 글
    auto kind = [&](const std::vector<std::string>& f, size_t k, size_t line, double& v) {
        std::string s = k < f.size() ? deckscan::trim(f[k]) : std::string();
        v = 0;
        if (s.empty()) return Blank;
        if (carryover::realField(s, v)) return Number;
        const bool minus = s[0] == '-';
        if (minus || s[0] == '+') s.erase(0, 1);
        if (s.empty() || (s[0] != '&' && s[0] != '<') || (s[0] == '&' && s.size() > 1 && nameChar(s[1]) && !std::all_of(s.begin() + 1, s.end(), nameChar))) return Text;      // 「&bolt M8」 은 글이다
        const Value x = s[0] == '&' ? t.find(s.substr(1), line) : s.back() == '>' ? t.solve(s.substr(1, s.size() - 2), line) : Value();
        v = minus ? -x.real() : x.real();
        return d.sealed || (s[0] == '<' ? x.type != 0 : t.at(s.substr(1), line) || t.half.count(deckscan::upper(s.substr(1)))) ? Known : Unknown;
    };
    double v = 0;
    bool single = false;                                // ID 줄을 하나만 적은 블록
    for (size_t i = 0; i < rows.size();) {
        const auto f = cardcut::cut(stripped(d.lines[rows[i]]), w).f;
        size_t cells = 0;
        bool text = false;
        for (size_t k = 1; k < f.size(); ++k) if (const Kind c = kind(f, k, rows[i], v); c != Blank) { ++cells; text = text || c == Text; }
        const Kind second = kind(f, 1, rows[i], v);
        const bool title = cells == 1 && i + 1 < rows.size() && ((second == Unknown && !single) || ((second == Unknown || second == Known) && full));
        if (i == 0 || text || !cells || title) ids.insert(rows[i++]);
        else if (!single && !full) {                    // 앞 카드에 바로 이어지는 카드 — 제목으로 본 줄이 있으면 처음부터 다시 읽는다
            single = true;
            if (ids.size() > 1) { ids.clear(); i = 0; continue; }
        }
        if (i == rows.size()) break;
        const auto g = cardcut::cut(stripped(d.lines[rows[i]]), w).f;
        i += cardsInSet(kw, [&](size_t k) { kind(g, k, rows[i], v); return v; });
    }
    return ids;
}

// 카드의 &변수 · -&변수 · <식> 을 값으로 적는다(Vol_I *PARAMETER Remark 1 · *PARAMETER_EXPRESSION Remark 1). 값을 모르거나 칸에 들지 않으면 글자를 그대로 두고 말한다.
// 정의가 어디에도 없는 이름은 d.undefined 에 줄마다 적는다 — 읽지 못한 글(암호문)이 있는 덱이면 정의가 거기 있을 수 있어 적지 않는다(Vol_I *PARAMETER Remark 7)
void resolveParameters(Deck& d, std::vector<Mark>& marks) {
    Table t(d);
    define(t, d.fieldWidth);
    auto undefined = [&](const Table::Names& used, size_t line) { return d.sealed ? Table::Names() : t.undefined(used, line); };
    for (const Block& b : d.blocks) d.idLines.merge(idLinesOf(d, b, t));
    for (const auto& [key, defs] : t.defs)
        for (const auto& def : defs)
            if (!def.v.type) if (const auto no = undefined(def.uses, def.line); !no.empty()) d.undefined[def.line].insert(no.begin(), no.end());
    for (size_t bi = 0; bi < d.blocks.size(); ++bi) {
        const Block& b = d.blocks[bi];
        const std::string& kw = b.keyword;
        if (b.begin == b.end || starts(kw, "*PARAMETER") || kw == "*TITLE" || kw == "*COMMENT" || starts(kw, "*KEYWORD")) continue;
        const int iw = keywordFieldWidth(d.lines[b.begin], d.fieldWidth);
        const bool element = starts(kw, "*ELEMENT_"), curve = starts(kw, "*DEFINE_CURVE") || starts(kw, "*DEFINE_TABLE"), text = starts(kw, "*DEFINE_FUNCTION") || starts(kw, "*DEFINE_CURVE_FUNCTION");
        std::set<std::string> unread, rounded;
        size_t row = 0;                                      // 자료 줄의 차례
        const size_t titles = cards::has(kw, "_TITLE") ? 1 : 0;
        for (size_t j = b.begin + 1; j < b.end; ++j) {
            if (cardcut::isCommentLine(d.lines[j])) continue;
            const size_t r = row++;
            std::string& l = d.lines[j];
            if (l.find('&') == std::string::npos && l.find('<') == std::string::npos) continue;
            const std::string body = stripped(l);
            const bool title = r < titles || (kw == "*PART" && r % 2 == 0) || (r == 0 && starts(kw, "*PART_")), idRow = !title && cards::has(kw, "_ID") && (r == 0 || starts(kw, "*DATABASE_HISTORY_") || d.idLines.count(j));     // 글이 오는 줄(ID 줄은 번호 칸 뒤) — &이름 이 변수가 아닐 수 있다
            std::map<size_t, std::string> cell;              // 값을 적지 못한 칸 — & 의 자리 → 칸을 통째로 차지한 변수
            // 글 하나(줄의 at 째 글자부터)가 통째로 변수나 식인가 — 그러면 그 값을, 아니면 빈 글
            auto valueOf = [&](std::string s, size_t w, size_t at) {
                at += s.find('&');
                s = deckscan::trim(s);
                const bool minus = s[0] == '-';
                std::string name = s.substr(s[0] == '-' || s[0] == '+');
                if (name.size() > 2 && name[0] == '<' && name.back() == '>') {
                    const Value v = t.solve(name.substr(1, name.size() - 2), j);
                    bool cut = false;
                    const std::string o = v.type ? written(v, minus, w, cut) : std::string();
                    if (cut) rounded.insert(name);
                    return o;
                }
                if (name.size() < 2 || name[0] != '&' || !std::all_of(name.begin() + 1, name.end(), nameChar)) return std::string();
                const Value v = t.find(name.substr(1), j);
                bool cut = false;
                const std::string o = v.type ? written(v, minus, w, cut) : std::string();
                if (cut) rounded.insert(name);
                if (o.empty()) cell[at] = name;
                return o;
            };
            const std::string tail = l.substr(body.size());
            if (text) {}
            else if (cards::commaCard(body)) {   // 자유형식 — <식> 안의 쉼표는 식의 것이다
                std::string out, f;
                int depth = 0;
                auto put = [&] { const std::string v = f.find_first_of("&<") == std::string::npos ? std::string() : valueOf(f, 20, out.size()); out += v.empty() ? f : v; f.clear(); };
                for (const char c : body) {
                    if (c == '<') ++depth;
                    if (c == '>') --depth;
                    if (c == ',' && depth <= 0) { put(); out += c; } else f += c;
                }
                put();
                l = out + tail;
            } else {                                          // 고정폭
                std::string out = body;
                const size_t card = iw >= 20 ? 20 : 10, rw = static_cast<size_t>(realFieldWidth(iw)), num = static_cast<size_t>(iw);
                // [p, p + w) 칸이 통째로 변수면 그 값을 적는다 — 요소 줄은 그 낱말의 끝에, 거기 들지 않으면(다른 줄은 늘) 칸의 끝에 맞춘다
                auto fill = [&](size_t p, size_t w, bool narrow = false) {
                    const std::string c = p < out.size() ? out.substr(p, w) : std::string();
                    if (c.find('&') == std::string::npos) return false;
                    const std::string word = deckscan::trim(c), v = valueOf(c, narrow ? word.size() : w, p);
                    if (v.empty()) return false;
                    size_t end = c.find(word) + word.size();
                    if (!element || v.size() > end) end = w;
                    out = out.substr(0, p) + std::string(end - v.size(), ' ') + v + (p + end < out.size() ? out.substr(p + end) : std::string());
                    return true;
                };
                const char* cells = meshCells(kw);
                if (cells || !element) {                      // 칸의 차례를 안다 — 절점 · 질량 · 스프링은 표, 곡선의 점 20, 나머지는 카드 폭
                    const size_t n = cells ? std::strlen(cells) : 0;
                    for (size_t p = 0, k = 0, w = 0; p < out.size(); p += w, ++k) {
                        w = cells ? (k < n && cells[k] == 'r' ? rw : num) : curve && r > titles ? 20 : card;
                        fill(p, w);
                    }
                } else if (kw.find("_COMPOSITE") != std::string::npos || (kw != "*ELEMENT_BEAM" && !starts(kw, "*ELEMENT_SOLID") && !starts(kw, "*ELEMENT_SHELL") && !starts(kw, "*ELEMENT_TSHELL")))
                    for (size_t p = 0; p < out.size(); p += num) fill(p, num, true);       // 칸을 모르는 줄(층 · 보의 옵션 카드)이 섞인다 — 낱말의 자리 안에서만
                else                                          // 정수 칸의 줄과, 두께 · 각 · 축처럼 실수 칸만 있는 줄 — 실수 변수면 실수 칸부터 본다
                    for (size_t a = 0; (a = out.find('&', a)) != std::string::npos; ++a) {
                        size_t q = a + 1;
                        while (q < out.size() && nameChar(out[q])) ++q;
                        const bool real = t.find(out.substr(a + 1, q - a - 1), j).type == 'R';
                        if (real && fill(a / rw * rw, rw)) continue;
                        if (!fill(a / num * num, num) && q > (a / num + 1) * num) fill(a / rw * rw, rw);      // 정수 칸에 걸쳐 있으면 실수 칸이다
                    }
                l = out + tail;
            }
            // 남은 이름
            const std::string now = stripped(l);
            const size_t idEnd = !idRow ? now.size() : std::min(now.find(','), static_cast<size_t>(iw >= 20 ? 20 : 10));
            for (size_t p = 0; (p = now.find_first_of("&<", p)) != std::string::npos; ++p) {
                size_t q = p + 1;
                while (q < now.size() && nameChar(now[q])) ++q;
                const auto whole = cell.find(p);
                std::string name = now.substr(p, q - p);
                if (whole != cell.end() && !t.at(name.substr(1), j)) name = whole->second;      // 칸에 꽉 찬 이름 뒤에는 다음 칸의 글자가 붙는다. 이어 읽은 이름이 정의에 있으면 칸을 넘겨 적은 것이다
                const size_t close = now.find('>', p);
                if (now[p] == '&' && name.size() == 1 && !title && !text && p < idEnd) {      // 칸이 「& 이름」 이면 변수를 적다 만 것이다 — 이름은 & 바로 뒤에 온다(Vol_I 215243)
                    const size_t comma = now.rfind(',', p), w = element || meshCells(kw) ? static_cast<size_t>(iw) : curve && r > titles ? 20 : iw >= 20 ? 20 : 10;
                    const std::string before = deckscan::trim(now.substr(0, p).substr(comma != std::string::npos ? comma + 1 : p / w * w));
                    if (before.empty() || before == "-" || before == "+") {
                        size_t from = std::min(now.find_first_not_of(' ', p + 1), now.size()), to = from;
                        while (to < now.size() && nameChar(now[to])) ++to;
                        if (now.find(',', p) < from || (!cards::commaCard(now) && from >= (p / w + 1) * w)) to = from;      // 다음 칸의 글이다
                        d.undefined[j].insert(to > from ? "& " + now.substr(from, to - from) : "&");
                        continue;
                    }
                }
                const bool amp = now[p] == '&', ref = amp ? name.size() > 1 && (p == 0 || !nameChar(now[p - 1]) || whole != cell.end()) : close != std::string::npos;        // 「R&D」 는 변수가 아니다
                if (!ref && t.find(name.substr(1), j).type == 0) continue;
                const bool words = title || text || p >= idEnd;
                Table::Names used;
                if (amp) used.insert(name.substr(1)); else if (ref) t.solve(now.substr(p + 1, close - p - 1), j, &used);
                if (const auto no = undefined(used, j); !no.empty() && (words || !amp || whole != cell.end())) {
                    if (!words) d.undefined[j].insert(no.begin(), no.end());
                    if (!amp) p = close;
                    continue;
                }
                d.parametersLeft = true;
                if (!words) unread.insert(now[p] == '<' ? now.substr(p, close + 1 - p) : name);
            }
        }
        const int block = static_cast<int>(bi);
        if (!unread.empty()) marks.push_back({block, Cls::Approx, "변수 " + joined(unread) + " 의 값을 풀지 못했다 — 이 카드가 가리키는 것과 값을 확인하지 못했다. 글자는 그대로 두었다(정의가 없는 변수면 말없이 0 으로 읽힐 수 있다)"});
        if (!rounded.empty()) marks.push_back({block, Cls::Approx, "변수 " + joined(rounded) + " 의 값을 칸에 맞춰 줄여 적었다(자릿수가 준다)"});
    }
    for (const auto& [bi, names] : t.twice)
        marks.push_back({static_cast<int>(bi), Cls::Approx, "앞에서 이미 정의한 변수다(" + names + ") — 앞의 값을 썼다(Vol_I *PARAMETER_DUPLICATION 의 기본)"});
}

}  // namespace solver_export
}  // namespace KooRemapper
