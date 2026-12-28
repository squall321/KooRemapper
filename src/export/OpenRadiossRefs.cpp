// OpenRadioss 쓰는 쪽 — 카드끼리의 이음: 칸 폭과 쉼표 · 세트 · 남긴 카드가 가리키는 것 · 국소 축과 상자 · 강체 절점
//
// 여기의 자리는 모두 starter(0809b7b)가 오류 없이 다르게 읽던 것이다 — 안쪽 값과 engine 의 운동 에너지로 쟀다(2026-12-23).
//   폭    그 카드만 20 칸이라는 `+` 를 읽지 못해 요소를 말없이 버린다. LONG · 쉼표로 적은 강제 운동(SET · NODE)은 DEATH 가 빈 칸이면 멈춘다(오류 137).
//         쉼표로 적은 세트는 *SET_SEGMENT 가 멈추고(1903) *SET_NODE_GENERAL 도 멈추며(1906) _LIST_GENERATE · *SET_SEGMENT_GENERAL 은 다른 멤버가 된다
//   세트  읽는 꼴은 그대로 두고, 읽지 못하거나 틀리게 읽는 꼴(*SET_PART_ADD · _GENERATE 는 강체 파트를 놓친다)은 푼 목록으로 적는다
//   참조  뺀 세트 · 없는 파트 · 강체가 아닌 파트를 가리키는 속도 · 벽은 모델 전체에 걸리고 강제 운동 · 절점 강체는 사라진다 — 가리키는 카드까지 뺀다(더 뺄 것이 없을 때까지)
//   겹침  같은 번호를 두 번 정의하면 앞의 것만 남긴다(laterCards). 세트 · 절점 강체 · 벽은 글자를 두고 못 옮김으로 말한다 — starter 가 멈추거나(오류 2000 · 79) 하나만 쓴다
//   강체  구속 세트가 강체 절점의 일부만 담으면 그 구속이 사라지고, 강제 운동 세트는 강체를 움직이지 못한다
#include "export/ExportLoads.h"
#include "export/OpenRadiossWriter.h"

#include "commands/contact_helpers.h"   // ct_parseContacts — 접촉 카드 자리의 정본
#include "commands/kw_util.h"           // kw_setField — 칸 하나를 제자리에서
#include "parser/MaterialIds.h"         // isStructuralKeyword
#include "parser/NewNodeRefs.h"          // realField — 실수 하나를 칸에

#include <algorithm>
#include <cmath>
#include <memory>
#include <unordered_set>

namespace KooRemapper {
namespace solver_export {
namespace rad {

namespace {

// 남긴 카드의 칸이 가리키는 것 — rules/openradioss_refs.inc
struct Ref {
    const char* key;
    int row, col;
    char kind;
    int period;      // 한 블록에 여러 벌이면 한 벌의 줄 수, 아니면 0(블록이 한 장이다)
};
const Ref kRefs[] = {
#include "rules/openradioss_refs.inc"
};
bool refersFrom(const Ref& f, const std::string& kw) { const size_t n = std::strlen(f.key); return f.key[n - 1] == '*' ? kw.compare(0, n - 1, f.key, n - 1) == 0 : kw == f.key; }

std::vector<std::string> slice(const std::string& l, const std::string& cells, int iw) {     // 칸 배치대로(쉼표면 낱말대로)
    if (cards::commaCard(l)) return cardcut::cut(l, 10).f;
    std::vector<std::string> f;
    size_t p = 0;
    for (const char c : cells) {
        const size_t w = static_cast<size_t>(c == 'r' ? realFieldWidth(iw) : iw);
        f.push_back(p < l.size() ? deckscan::trim(l.substr(p, w)) : std::string());
        p += w;
    }
    return f;
}

// 글 하나를 w 칸에. 들지 않는 실수는 줄여 적고(rounded), 그 밖에 들지 않는 글은 ok 를 거짓으로
std::string cell(const std::string& t, int w, bool& ok, bool& rounded) {
    const size_t n = static_cast<size_t>(w);
    double v = 0, back = 0;
    long long i = 0;
    const bool num = carryover::realField(t, v);
    std::string s = t;
    if (s.size() > n) {
        if (!num || carryover::integralField(t, i)) { ok = false; return s; }
        s = deckscan::trim(newnoderefs::realField(v, w));
        rounded = rounded || !carryover::realField(s, back) || back != v;
    }
    const std::string pad(n > s.size() ? n - s.size() : 0, ' ');
    return num || t.empty() || t[0] == '&' || t[0] == '-' ? pad + s : s + pad;
}

Set::Kind kindOf(const std::string& kw, std::string& form) {     // *SET_<종류><꼴>(_COLLECT · _TITLE 뗌)
    static const std::pair<const char*, Set::Kind> kinds[] = {{"*SET_NODE", Set::Kind::Node},   {"*SET_PART", Set::Kind::Part},     {"*SET_SEGMENT", Set::Kind::Segment}, {"*SET_SOLID", Set::Kind::Solid},
                                                              {"*SET_SHELL", Set::Kind::Shell}, {"*SET_BEAM", Set::Kind::Beam},     {"*SET_TSHELL", Set::Kind::TShell},   {"*SET_DISCRETE", Set::Kind::Discrete}};
    for (const auto& [head, k] : kinds) {
        if (!starts(kw, head)) continue;
        form = kw.substr(std::strlen(head));
        for (const char* t : {"_TITLE", "_COLLECT"}) if (endsWith(form, t)) form.resize(form.size() - std::strlen(t));
        if (form.empty() || form[0] == '_') return k;
    }
    return Set::Kind::Other;
}
const char* listName(Set::Kind k) {
    switch (k) {
        case Set::Kind::Node:     return "*SET_NODE_LIST";
        case Set::Kind::Part:     return "*SET_PART_LIST";
        case Set::Kind::Segment:  return "*SET_SEGMENT";
        case Set::Kind::Solid:    return "*SET_SOLID";
        case Set::Kind::Shell:    return "*SET_SHELL_LIST";
        case Set::Kind::Beam:     return "*SET_BEAM";
        case Set::Kind::Discrete: return "*SET_DISCRETE";
        default:                  return "";
    }
}
bool oneOf(const std::string& s, std::initializer_list<const char*> v) { return std::any_of(v.begin(), v.end(), [&](const char* x) { return s == x; }); }

// starter 가 덱 그대로 바르게 읽는 꼴인가(꼴마다 두 요소 · 두 파트로 잼)
bool readable(Set::Kind k, const std::string& form) {
    switch (k) {
        case Set::Kind::Node:     return oneOf(form, {"", "_LIST", "_LIST_GENERATE", "_LIST_GENERATE_INCREMENT", "_LIST_SMOOTH", "_COLUMN", "_ADD", "_INTERSECT", "_GENERAL"});
        case Set::Kind::Shell:    return oneOf(form, {"", "_LIST", "_LIST_GENERATE", "_LIST_GENERATE_INCREMENT", "_COLUMN", "_ADD", "_INTERSECT", "_GENERAL"});
        case Set::Kind::Part:     return oneOf(form, {"", "_LIST", "_COLUMN"});          // _ADD · _GENERATE 는 오류 없이 강체 파트를 놓친다
        case Set::Kind::Segment:  return oneOf(form, {"", "_ADD", "_INTERSECT", "_GENERAL"});
        case Set::Kind::Solid:    return oneOf(form, {"", "_LIST"});                      // _LIST 는 이름만 바꾼다(그대로면 오류 100210)
        case Set::Kind::Beam:
        case Set::Kind::Discrete: return form.empty();
        default:                  return false;                                           // *SET_TSHELL 은 오류 100210
    }
}
bool readableOption(Set::Kind k, const std::string& o) {      // _GENERAL 의 OPTION
    if (k == Set::Kind::Node) return oneOf(o, {"ALL", "NODE", "DNODE", "PART", "DPART", "BOX", "DBOX"});      // SET_NODE · SET_<요소> 는 오류 1906
    if (k == Set::Kind::Shell) return oneOf(o, {"ALL", "ELEM", "DELEM", "PART", "DPART", "BOX", "DBOX"});
    return oneOf(o, {"ALL", "SEG", "PART", "DPART", "PART_IO", "BOX_SHELL", "DBOX_SHELL", "SHELL", "SET_SHELL", "SET_SOLID"});    // BOX · BOX_SOLID 는 면이 0 개, SET_SLDIO 는 속 면을 빠뜨린다
}
std::string twice(const std::string& what) { return std::string(kDeckFault) + what + " 을 두 번 넘게 정의했다 — starter 가 멈추거나(오류 79 · 2000) 말없이 하나만 쓴다. 하나만 남긴다"; }
bool removes(const std::string& o) { return oneOf(o, {"DNODE", "DPART", "DBOX", "DELEM", "DSEG", "DBOX_SHELL", "DSET_NODE"}); }

}  // namespace

// ── 줄과 칸 ─────────────────────────────────────────────────────────────────

bool pairOfSets(const std::vector<std::string>& f, int side) {      // *DEFINE_FRICTION 의 짝 — 그쪽(0 · 1)이 파트 세트인가(PTYPEi · PTYPEj)
    const size_t k = 6 + static_cast<size_t>(side);
    return k < f.size() && deckscan::upper(deckscan::trim(f[k])) == "PSET";
}

std::string rowOf(const std::vector<std::string>& f, int w) {
    std::string s;
    bool ok = true, rounded = false;
    for (const auto& t : f) s += cell(t, w, ok, rounded);
    return s;
}

std::vector<std::string> OrWriter::cut(size_t b, size_t line) const {
    if (starts(B(b).keyword, "*ELEMENT_"))
        if (const char* cells = meshCells(B(b).keyword)) return slice(L()[line], cells, keywordFieldWidth(L()[B(b).begin], m_.deck.fieldWidth));
    return cardcut::cut(L()[line], width(b)).f;
}

std::vector<std::string> OrWriter::beamCard(size_t b, size_t line) const { return slice(L()[line], "iiiiiiiiii", keywordFieldWidth(L()[B(b).begin], m_.deck.fieldWidth)); }

std::vector<size_t> OrWriter::cardsOf(size_t b) const {
    std::vector<size_t> d = dataOf(b);
    const std::string& kw = B(b).keyword;
    if (d.empty() || kw == "*PART" || (!endsWith(kw, "_TITLE") && !endsWith(kw, "_ID"))) return d;
    std::set<size_t> first;                            // 벌마다 첫 카드 — 그 앞 줄이 제목이다
    if (starts(kw, "*SECTION_")) for (const auto& [id, s] : m_.sections) { if (s.block == static_cast<int>(b)) first.insert(s.card1); }
    else if (kw == "*HOURGLASS_TITLE") for (size_t i = 1; i < d.size(); i += 2) first.insert(d[i]);
    else if (starts(kw, "*CONSTRAINED_NODAL_RIGID_BODY")) { for (const Card& c : nodalBodies(b)) first.insert(c.line); }
    else if (starts(kw, "*RIGIDWALL_")) { for (const Card& c : walls(b)) first.insert(c.line); }
    else if (idPerCard(kw)) for (const Card& c : cardsWithId(b)) if (c.all.front() != c.line) first.insert(c.line);
    if (first.empty() && d.size() > 1) first.insert(d[1]);
    std::vector<size_t> r;
    for (size_t i = 0; i < d.size(); ++i) if (i + 1 < d.size() ? !first.count(d[i + 1]) : d.size() > 1) r.push_back(d[i]);
    return r;
}

std::vector<OrWriter::Card> OrWriter::cardsWithId(size_t b) const {
    const auto d = dataOf(b);
    const std::string& kw = B(b).keyword;
    const bool id = endsWith(kw, "_ID");
    std::vector<Card> v;
    for (size_t i = 0; i < d.size();) {
        Card c;
        if (id) {                                      // 둘째 벌부터는 ID 줄이 낄 수도 안 낄 수도 있다 — resolveParameters 가 가렸다
            if (v.empty() || m_.deck.idLines.count(d[i])) c.all.push_back(d[i++]);
            if (i == d.size()) break;
        }
        c.line = d[i];
        const auto f = cut(b, d[i]);
        const size_t span = cardsInSet(kw, [&](size_t k) { return static_cast<double>(intOf(f, k)); });
        for (size_t k = 0; k < span && i < d.size(); ++k) c.all.push_back(d[i++]);
        v.push_back(c);
    }
    return v;
}

// 한 블록에 강체가 여럿이면 카드가 강체마다 되풀이된다(starter 가 그렇게 읽는다 — 재 봄). 카드 수는 옵션이 정한다(Vol_I 61026)
std::vector<OrWriter::Card> OrWriter::nodalBodies(size_t b) const {
    const auto d = dataOf(b);
    const std::string& kw = B(b).keyword;
    const bool title = kw.find("_TITLE") != std::string::npos, spc = kw.find("_SPC") != std::string::npos, inertia = kw.find("_INERTIA") != std::string::npos;
    std::vector<Card> v;
    for (size_t i = 0; i < d.size();) {
        Card c;
        if (title) c.all.push_back(d[i++]);
        if (i == d.size()) break;
        c.line = d[i];
        size_t n = 1 + (spc ? 1 : 0);
        if (inertia) n += i + n < d.size() && intOf(cut(b, d[i + n]), 4) == 1 ? 4 : 3;      // IRCS 1 이면 Card 6 이 더 온다
        while (n-- > 0 && i < d.size()) c.all.push_back(d[i++]);
        v.push_back(c);
    }
    return v;
}

// 카드의 차례와 수는 옵션이 정한다(Vol_I 216010 — 이름에 적힌 차례와는 상관없다). INERTIA 는 셋이고 IRCS 가 1 이면 넷이다
std::vector<OrWriter::Card> OrWriter::partCards(size_t b) const {
    static const std::pair<const char*, size_t> kOptions[] = {{"_INERTIA", 3}, {"_REPOSITION", 1}, {"_CONTACT", 1}, {"_PRINT", 1}, {"_ATTACHMENT_NODES", 1}, {"_FIELD", 1}, {"_AVERAGED", 0}};
    const std::string kw = bare(B(b).keyword);
    std::vector<Card> v;
    if (kw != "*PART" && std::none_of(std::begin(kOptions), std::end(kOptions), [&](const auto& o) { return starts(kw, (std::string("*PART") + o.first).c_str()); })) return v;
    size_t more = 0;
    for (const auto& [name, n] : kOptions) if (kw.find(name) != std::string::npos) more += n;
    const bool inertia = kw.find("_INERTIA") != std::string::npos;
    const auto d = dataOf(b);
    for (size_t i = 0; i + 1 < d.size();) {
        Card c;
        c.line = d[i + 1];
        const size_t n = 2 + more + (inertia && i + 2 < d.size() && intOf(cut(b, d[i + 2]), 4) == 1 ? 1 : 0);
        for (size_t k = 0; k < n && i < d.size(); ++k) c.all.push_back(d[i++]);
        v.push_back(c);
    }
    return v;
}

// 한 블록에 벽이 여럿이면 카드가 벽마다 되풀이된다(Vol_I 221387 — starter 가 그렇게 읽는다, 재 봄). 카드 수는 꼴과 옵션이 정한다(Vol_I 220570 · 221393)
std::vector<OrWriter::Card> OrWriter::walls(size_t b) const {
    const auto d = dataOf(b);
    const std::string& kw = B(b).keyword;
    auto has = [&](const char* o) { return static_cast<size_t>(kw.find(o) != std::string::npos); };
    const size_t n = 2 + (has("_GEOMETRIC") ? 1 + has("_MOTION") + has("_DISPLAY") : 2 * has("_ORTHO") + has("_FINITE") + has("_MOVING") + has("_FORCES"));
    std::vector<Card> v;
    for (size_t i = 0; i < d.size();) {
        Card c;
        if (endsWith(kw, "_ID")) c.all.push_back(d[i++]);
        if (i == d.size()) break;
        c.line = d[i];
        const size_t more = has("_CYLINDER") && i + 2 < d.size() ? static_cast<size_t>(std::max(0LL, intOf(cut(b, d[i + 2]), 2))) : 0;      // NSEGS
        for (size_t k = 0; k < n + more && i < d.size(); ++k) c.all.push_back(d[i++]);
        v.push_back(c);
    }
    return v;
}

void OrWriter::setCell(size_t b, size_t line, size_t col, const std::string& v) {
    std::string& l = lineOf(b, line);
    l = kw_setField(l, static_cast<int>(col) * width(b), width(b), v);
}

bool OrWriter::allCut(size_t b) const {
    const auto d = dataOf(b);
    return !d.empty() && std::all_of(d.begin(), d.end(), [&](size_t j) { return isCut(b, j); });
}

const Set* OrWriter::modelSet(Set::Kind kind, int sid) const {
    const auto s = std::find_if(m_.sets.begin(), m_.sets.end(), [&](const Set& x) { return x.kind == kind && x.id == sid && x.resolved; });
    return s == m_.sets.end() ? nullptr : &*s;
}

// ── 폭과 쉼표 ───────────────────────────────────────────────────────────────

// 줄 자리를 바꾸지 않고 덱의 글자만 고친다(own_) — 뒤의 고쳐 쓰기는 모두 이 글자를 본다
void OrWriter::plainCards(Ledger& led) {
    auto own = [&](size_t j) -> std::string& { if (own_.empty()) own_ = m_.deck.lines; return own_[j]; };
    size_t remarks = 0;
    for (size_t b = 0; b < out_.size(); ++b) {
        if (B(b).begin == B(b).end) continue;
        const std::string& kw = B(b).keyword;
        const int bi = static_cast<int>(b), w = width(b);
        // 카드 줄 끝의 주석 — starter 는 80 칸 안의 `$` 를 수로 읽으려다 멈추고(오류 100104), 칸 뒤에 있어도 그 안의 쉼표가 여기서 칸 구분으로 읽힌다. 제목의 `$` 는 글이다
        // 80 칸 뒤의 글(LS-DYNA 는 읽지 않는다 — Vol_I 2-27)도 쉼표가 들면 starter 가 그 줄을 쉼표 꼴로 읽는다
        const int fw = keywordFieldWidth(L()[B(b).begin], m_.deck.fieldWidth);
        auto remarkAt = [&](const std::string& l) { const size_t c = cards::cardLength(l, fw); return c < l.size() && (l[c] == '$' || l.find(',', c) != std::string::npos) ? c : std::string::npos; };
        bool remark = false;
        for (size_t j = B(b).begin + 1; j < B(b).end && !remark; ++j) remark = !cardcut::isCommentLine(L()[j]) && remarkAt(L()[j]) != std::string::npos;
        if (remark && kw != "*TITLE") {
            std::vector<size_t> at = cardsOf(b);
            if (const auto parts = partCards(b); !parts.empty()) { at.clear(); for (const Card& c : parts) at.insert(at.end(), c.all.begin() + 1, c.all.end()); }
            else if (starts(kw, "*PART_") && !at.empty()) at.erase(at.begin());
            for (const size_t j : at) {
                const size_t c = remarkAt(L()[j]);
                if (c == std::string::npos) continue;
                own(j).resize(c);
                ++remarks;
            }
        }
        const std::string token = deckscan::keywordToken(L()[B(b).begin]);      // 대문자다
        if (const std::string& head = L()[B(b).begin]; head.compare(head.find('*'), token.size(), token) != 0) own(B(b).begin).replace(head.find('*'), token.size(), token);      // 소문자 이름 — starter 는 *define_table 에 딸린 곡선을 찾지 못한다(오류 781)
        const std::string name = bare(kw);
        const bool motion = starts(name, "*BOUNDARY_PRESCRIBED_MOTION_");
        if (!token.empty() && token.back() == '+' && w > (m_.deck.fieldWidth >= 20 ? 20 : 10)) {
            // 그 카드만 20 칸 → 덱의 폭
            const int iw = m_.deck.fieldWidth, cw = 10;
            const auto d = dataOf(b);
            const bool mesh = kw == "*NODE" || starts(kw, "*ELEMENT_"), part = kw == "*PART", curve = starts(kw, "*DEFINE_CURVE") || starts(kw, "*DEFINE_TABLE");
            std::unordered_set<size_t> title, ints;
            if (part) for (size_t i = 0; i < d.size(); i += 2) title.insert(d[i]);
            else if (const auto cards = partCards(b); !cards.empty()) for (const Card& c : cards) title.insert(c.all[0]);
            else if (starts(kw, "*PART_") && !d.empty()) title.insert(d[0]);
            else if (endsWith(kw, "_TITLE")) { const auto c = cardsOf(b); title.insert(d.begin(), d.end()); for (const size_t j : c) title.erase(j); }
            std::set<size_t> id;
            if (endsWith(kw, "_ID") && !d.empty()) {
                if (starts(kw, "*BOUNDARY_")) for (const Card& c : cardsWithId(b)) { if (c.all[0] != c.line) id.insert(c.all[0]); }
                else id.insert(d[0]);
            }
            const char* cells = meshCells(kw);
            if (mesh && !cells && kw.find('_', 9) != std::string::npos)         // 딸린 줄(두께 · 각)이 있는 요소 — 번호 줄이 어느 것인가
                for (size_t i = 0; i < m_.elems.size(); ++i) {
                    if (m_.elems[i].block != bi || m_.cards[i].line < 0) continue;
                    const CardAt& c = m_.cards[i];
                    size_t k = 0;
                    for (size_t j = static_cast<size_t>(c.line); k < c.lines && j < B(b).end; ++j) {
                        if (cardcut::isCommentLine(L()[j])) continue;
                        if (k == 0 || (k >= c.nodeFirst && k < static_cast<size_t>(c.nodeFirst) + c.nodeLines)) ints.insert(j);
                        ++k;
                    }
                }
            bool ok = true, rounded = false;
            std::map<size_t, std::string> v;
            for (size_t i = 0; i < d.size() && ok; ++i) {
                const std::string& l = L()[d[i]];
                if (title.count(d[i]) || cardcut::isBlank(l) || cards::commaCard(l) || (curve && i > (endsWith(kw, "_TITLE") ? 1u : 0u))) continue;
                std::string s;
                if (id.count(d[i]) || starts(kw, "*PARAMETER_EXPRESSION")) s = cell(deckscan::trim(l.substr(0, 20)), cw, ok, rounded) + (l.size() > 20 ? l.substr(20) : std::string());
                else if (cells) {
                    const auto f = slice(l, cells, 20);
                    for (size_t k = 0; k < f.size(); ++k) s += cell(f[k], cells[k] == 'r' ? realFieldWidth(iw) : iw, ok, rounded);
                } else {
                    const bool whole = mesh && (ints.empty() || ints.count(d[i]));
                    for (size_t p = 0; p < l.size(); p += 20) s += cell(deckscan::trim(l.substr(p, 20)), !mesh ? cw : whole ? iw : starts(kw, "*ELEMENT_BEAM") ? cw : realFieldWidth(iw), ok, rounded);
                }
                v[d[i]] = s;
            }
            if (!ok) {
                led.drop(bi, "그 카드만 20 칸(`+`)인데 덱의 폭에 들지 않는 값이 있다 — starter 는 `+` 를 읽지 못한다");
                leaveOut(b, "a 20-column card that does not fit the width of the deck");
                continue;
            }
            for (auto& [j, s] : v) own(j) = s;
            std::string& head = own(B(b).begin);
            head.erase(head.find('+'), 1);
            if (rounded) led.mark(bi, Cls::Approx, "20 칸 값을 덱의 폭에 줄여 적었다(자릿수가 준다)");
            rewrites_.push_back(kw + " 의 20 칸 카드(+)를 덱의 폭으로");
        }
        // 강제 운동의 VID 는 20 칸 카드에서 읽히지 않아 전역 X 로 움직인다(엔진으로 재 봄) — 그 카드만 표준 폭으로
        if (motion && width(b) >= 20) {
            const auto cards = cardsWithId(b);
            if (std::any_of(cards.begin(), cards.end(), [&](const Card& c) { return idOf(cut(b, c.line), 5) != 0; })) {
                bool ok = true, rounded = false;
                std::map<size_t, std::string> v;
                for (const Card& c : cards)
                    for (const size_t j : c.all) {
                        std::string& s = v[j];
                        if (j == c.all[0] && j != c.line) {        // ID 줄 — 번호와 글
                            const std::string t = deckscan::trim(L()[j]);
                            const size_t p = std::min(t.find_first_not_of("0123456789"), t.size()), q = std::min(t.find_first_not_of(" ,", p), t.size());
                            s = cell(t.substr(0, p), 10, ok, rounded) + t.substr(q);
                        } else for (const std::string& x : cut(b, j)) s += cell(x, 10, ok, rounded);
                    }
                if (!ok) {
                    led.drop(bi, "VID 를 쓰는 강제 운동을 starter 는 20 칸에서 읽지 못하는데, 표준 폭(10 칸)에 들지 않는 번호가 있다");
                    leaveOut(b, "VID is not read in 20-column cards and a number does not fit in 10 columns");
                    continue;
                }
                for (auto& [j, s] : v) own(j) = s;
                own(B(b).begin) = headOf(kw, m_.deck.fieldWidth >= 20 ? 8 : m_.deck.fieldWidth);
                if (rounded) led.mark(bi, Cls::Approx, "20 칸 값을 표준 폭에 줄여 적었다(자릿수가 준다)");
                rewrites_.push_back(kw + " 를 표준 폭으로(20 칸이면 VID 가 읽히지 않는다)");
            }
        }
        const int cw = width(b);
        size_t n = 0;
        if (motion)
            for (const Card& c : cardsWithId(b)) {
                auto f = cut(b, c.line);
                const bool comma = cards::commaCard(L()[c.line]);
                f.resize(std::max<size_t>(f.size(), 8));
                if (!comma && (cw < 20 || (!deckscan::trim(f[5]).empty() && !deckscan::trim(f[6]).empty()))) continue;
                for (const size_t k : {4, 5, 6, 7}) if (deckscan::trim(f[k]).empty()) f[k] = k == 5 ? "0" : "0.0";       // 빈 VID 면 VAD 를 좌표계로 읽어 오류 137, 빈 DEATH 면 0 에 꺼진다(재 봄)
                own(c.line) = rowOf(f, cw);
                ++n;
            }
        if (starts(kw, "*SET_")) {
            const auto rows = cardsOf(b);
            size_t names = 0;
            for (size_t r = 0; r < rows.size(); ++r) {
                const size_t j = rows[r];
                auto f = cut(b, j);
                const bool comma = cards::commaCard(L()[j]);
                // _GENERAL 의 옵션 이름 — 칸의 왼쪽 끝에서 대문자로 시작하지 않으면 starter 가 멈춘다(오류 1906 — 재 봄)
                const std::string name = r && !f.empty() && kw.find("_GENERAL") != std::string::npos ? deckscan::upper(deckscan::trim(f[0])) : std::string();
                const bool move = !name.empty() && (f[0] != name || L()[j].compare(0, name.size(), name) != 0);
                if (!comma && !move) continue;
                if (move) f[0] = name;
                if (comma) { own(j) = rowOf(f, cw); ++n; continue; }
                own(j) = name + std::string(static_cast<size_t>(cw) - std::min(name.size(), static_cast<size_t>(cw)), ' ') + (L()[j].size() > static_cast<size_t>(cw) ? L()[j].substr(static_cast<size_t>(cw)) : std::string());
                ++names;
            }
            if (names) rewrites_.push_back(kw + " " + std::to_string(names) + " 줄의 옵션 이름을 칸의 왼쪽 끝에 대문자로(그대로면 starter 가 멈춘다)");
        }
        // 쉼표로 적으면 틀리게 읽히는 나머지 — 마찰표의 파트 짝(마찰 0) · 절점 변환(통째로 안 먹는다) · 적층 파트(층의 값이 쓰레기가 된다). 카드마다 쉼표로 바꿔 돌려 견줬다(2026-12-24)
        const bool layers = starts(kw, "*PART_COMPOSITE");
        if (layers || name == "*DEFINE_FRICTION" || name == "*DEFINE_TRANSFORMATION") {
            const auto rows = layers ? dataOf(b) : cardsOf(b);
            bool ok = true, rounded = false;
            for (size_t r = layers ? 1 : 0; r < rows.size(); ++r) {        // 적층 파트의 첫 줄은 제목이다
                auto f = cut(b, rows[r]);
                const std::string op = !r || layers || f.empty() ? std::string() : deckscan::upper(deckscan::trim(f[0]));      // 변환의 이름 — 소문자로도 적는다
                const bool lower = !op.empty() && op != deckscan::trim(f[0]);
                if (!cards::commaCard(L()[rows[r]]) && !lower) continue;
                if (lower) f[0] = op;
                std::string s;
                for (const std::string& x : f) s += cell(x, cw, ok, rounded);
                own(rows[r]) = s;
                ++n;
            }
            if (rounded || !ok) led.mark(bi, ok ? Cls::Approx : Cls::Dropped, ok ? "쉼표로 적은 값을 칸의 폭에 줄여 적었다(자릿수가 준다)" : "쉼표로 적은 칸이 폭에 들지 않는다 — starter 는 이 카드를 쉼표로 읽지 못한다");
        }
        if (n) rewrites_.push_back(kw + " " + std::to_string(n) + " 줄을 칸에 맞춰(빈 VID · DEATH 와 쉼표를 starter 가 잘못 읽는다)");
    }
    if (remarks) rewrites_.push_back("카드 줄 끝의 주석 " + std::to_string(remarks) + " 줄을 뗌(80 칸 안의 주석은 starter 가 멈춘다)");
}

// ── 세트 ────────────────────────────────────────────────────────────────────

// 가운데 모델이 풀지 않는 절점 세트(_COLUMN · _GENERAL)의 절점 — 적힌 차례대로 더하고 뺀다(Vol_I 234686)
bool OrWriter::resolveNodes(const std::vector<size_t>& blocks, std::vector<int>& ids, std::string& why, Ledger& led) const {
    std::set<int> got;
    std::unique_ptr<DeckRefs> deck;
    for (const size_t b : blocks) {
        std::string form;
        kindOf(B(b).keyword, form);
        const auto rows = cardsOf(b);
        if (std::any_of(rows.begin(), rows.end(), [&](size_t j) { return L()[j].find('&') != std::string::npos; })) { why = "값을 풀지 못한 변수가 있다"; return false; }
        for (size_t r = 1; r < rows.size(); ++r) {
            const auto f = cut(b, rows[r]);
            if (form == "_COLUMN") { if (const int n = idOf(f, 0)) got.insert(n); continue; }
            if (oneOf(form, {"", "_LIST", "_LIST_SMOOTH"})) { for (size_t k = 0; k < f.size(); ++k) if (const int n = idOf(f, k)) got.insert(n); continue; }
            if (form != "_GENERAL") { why = "세트의 멤버를 정하지 못했다"; return false; }
            std::string o = f.empty() ? std::string() : deckscan::upper(deckscan::trim(f[0]));
            const bool out = removes(o);
            if (out) o.erase(0, 1);
            std::vector<int> e;
            for (size_t k = 1; k < f.size(); ++k) if (const int n = idOf(f, k)) e.push_back(n);
            const std::set<int> want(e.begin(), e.end());
            std::vector<int> hit;
            auto elements = [&](auto&& take) { for (const Elem& x : m_.elems) if (take(x)) hit.insert(hit.end(), m_.nodesOf(x), m_.nodesOf(x) + x.n); };
            std::string kind;
            if (o == "ALL") for (const Node& n : m_.nodes) hit.push_back(n.id);
            else if (o == "NODE") hit = e;
            else if (o == "PART") elements([&](const Elem& x) { return want.count(x.pid) != 0; });
            else if (o == "BOX") {
                if (!deck) deck = std::make_unique<DeckRefs>(m_, led);
                for (const int id : e) {
                    std::array<double, 6> a{};
                    if (!deck->box(id, a, why)) { const auto have = boxes(); if (!have.count(id) && !have.count(0)) continue; return false; }      // 덱에 없는 상자는 아무것도 더하지 않는다
                    for (const Node& n : m_.nodes) if (n.x >= a[0] && n.x <= a[1] && n.y >= a[2] && n.y <= a[3] && n.z >= a[4] && n.z <= a[5]) hit.push_back(n.id);
                }
            } else if (const Set::Kind k = starts(o, "SET_") ? kindOf("*" + o, kind) : Set::Kind::Other; k != Set::Kind::Other && kind.empty() && k != Set::Kind::Segment && k != Set::Kind::Part) {
                static const std::map<Set::Kind, Family> family = {{Set::Kind::Solid, Family::Solid}, {Set::Kind::Shell, Family::Shell}, {Set::Kind::Beam, Family::Beam}, {Set::Kind::TShell, Family::TShell}, {Set::Kind::Discrete, Family::Discrete}};
                for (const int id : e) {
                    const Set* s = modelSet(k, id);
                    if (!s) { why = o + " " + std::to_string(id) + " 의 멤버를 정하지 못했다"; return false; }
                    if (k == Set::Kind::Node) hit.insert(hit.end(), s->ids.begin(), s->ids.end());
                    else elements([&](const Elem& x) { return x.family == family.at(k) && std::binary_search(s->ids.begin(), s->ids.end(), x.id); });
                }
            } else { why = "*SET_NODE_GENERAL 의 " + (o.empty() ? std::string("빈 칸") : o) + " 은 풀지 못한다"; return false; }
            for (const int n : hit) if (out) got.erase(n); else got.insert(n);
        }
    }
    ids.assign(got.begin(), got.end());
    return true;
}

// 덱의 상자 번호 → 낸 파일에서 starter 가 읽는가(*DEFINE_BOX_LOCAL 따위는 옮기지 않는다). 번호를 모르는 상자가 있으면 0 이 든다
std::map<int, bool> OrWriter::boxes() const {
    std::map<int, bool> v;
    for (size_t b = 0; b < out_.size(); ++b)
        if (const auto [k, cards] = definitions(b); k == 'b')
            for (const Card& c : cards) { const auto f = cut(b, c.line); v[unread(f, 0) ? 0 : idOf(f, 0)] |= bareTitle(B(b).keyword) == "*DEFINE_BOX"; }
    return v;
}

void OrWriter::sets(Ledger& led) {
    enum class Way { AsIs, List, Gone };
    struct Group { std::vector<size_t> blocks; Way way = Way::AsIs; std::string why; const Set* set = nullptr; std::vector<SetKey> uses; bool again = false; size_t gone = 0; std::set<int> noBox, lostBox; std::vector<std::pair<size_t, size_t>> cuts; };
    std::map<SetKey, Group> g;
    std::map<SetKey, std::string> partial;             // 정의 없는 변수를 쓰는 카드를 뺀 세트 → 그 번호의 남은 카드도 빼는 까닭
    for (const auto& [b, names] : undefined_) {
        std::string form;
        const auto rows = starts(B(b).keyword, "*SET_") ? cardsOf(b) : std::vector<size_t>();
        if (!rows.empty()) if (const int sid = idOf(cut(b, rows[0]), 0); sid > 0) { const SetKey key{kindOf(B(b).keyword, form), sid}; partial[key] = "같은 번호의 세트 카드를 정의 없는 변수 때문에 빼서 멤버를 다 알지 못한다"; sets_[key] = false; }
    }
    for (size_t b = 0; b < out_.size(); ++b) {
        if (!starts(B(b).keyword, "*SET_") || B(b).begin == B(b).end || !out_[b].note.empty()) continue;
        std::string form;
        const Set::Kind k = kindOf(B(b).keyword, form);
        const auto rows = cardsOf(b);
        if (rows.empty()) continue;                    // 데이터 줄이 없다
        const auto head = cut(b, rows[0]);
        const int sid = idOf(head, 0);
        const auto bad = m_.badSets.find(b);           // 번호 칸에 글이 있다 — starter 는 글이면 멈추고(100103) 숫자로 시작하면 앞의 숫자만 읽는다(재 봄)
        if (std::any_of(rows.begin(), rows.end(), [&](size_t j) { return L()[j].find('&') != std::string::npos; }))
            led.mark(static_cast<int>(b), Cls::Approx, "값을 풀지 못한 변수가 있어 세트의 번호와 멤버를 확인하지 못했다 — 글자 그대로 두었다");
        if (unread(head, 0) && readable(k, form)) {    // 번호를 모르는 세트 — 빼지 않는다. 이 갈래를 가리키는 카드는 「덱에 없다」 고 하지 않는다
            static const std::map<Set::Kind, char> kinds = {{Set::Kind::Node, 'n'}, {Set::Kind::Part, 'p'}, {Set::Kind::Segment, 's'}, {Set::Kind::Shell, 'e'}};
            if (const auto c = kinds.find(k); c != kinds.end()) open_.insert(c->second);
            if (bad != m_.badSets.end()) { led.drop(static_cast<int>(b), bad->second); leaveOut(b, "a number field of this set is not a number"); continue; }
            out_[b].keep = true;
            led.wrote(static_cast<int>(b), std::max<size_t>(B(b).items, 1));
            continue;
        }
        if (k == Set::Kind::Other || k == Set::Kind::TShell || sid <= 0) {
            led.drop(static_cast<int>(b), k == Set::Kind::Other || k == Set::Kind::TShell ? "이 세트 꼴은 옮기지 않는다" : "세트 번호를 읽지 못했다");
            leaveOut(b, "this kind of set is not read");
            if (k == Set::Kind::TShell && sid > 0) sets_[{k, sid}] = false;
            continue;
        }
        Group& x = g[{k, sid}];
        x.blocks.push_back(b);
        if (bad != m_.badSets.end()) partial[{k, sid}] = bad->second;
        std::string no = readable(k, form) ? "" : form;
        if (form == "_GENERAL" && no.empty()) {
            bool took = false;                         // 뺀 뒤에 더하는 줄 — starter 가 적힌 차례로 하는지 재지 않았다
            for (size_t r = 1; r < rows.size() && no.empty(); ++r) {
                const auto f = cut(b, rows[r]);
                const std::string o = f.empty() ? std::string() : deckscan::upper(deckscan::trim(f[0]));
                if (!readableOption(k, o) || (took && !removes(o))) no = "_GENERAL 의 " + o;
                took = took || removes(o);
                std::string tail;
                if (const Set::Kind u = starts(o, "SET_") ? kindOf("*" + o, tail) : Set::Kind::Other; u != Set::Kind::Other)
                    for (size_t c = 1; c < f.size(); ++c) if (const int id = idOf(f, c)) x.uses.push_back({u, id});
            }
        }
        if (form == "_ADD" || form == "_INTERSECT")
            for (size_t r = 1; r < rows.size(); ++r) { const auto f = cut(b, rows[r]); for (size_t c = 0; c < f.size(); ++c) if (const int id = idOf(f, c)) x.uses.push_back({k, id}); }
        if (!no.empty()) { x.way = Way::List; x.why = no; }
        if (form == "_COLUMN")
            for (size_t r = 1; r < rows.size(); ++r) {
                const auto f = cut(b, rows[r]);
                if (realOf(f, 1) != 0 || realOf(f, 2) != 0 || realOf(f, 3) != 0 || realOf(f, 4) != 0) { led.mark(static_cast<int>(b), Cls::Approx, "멤버마다 적은 값(A1 ~ A4)은 옮겨지지 않는다"); break; }
            }
    }
    // 번호가 같은 카드 여럿 — 모두 _COLLECT 면 한 세트고 아니면 LS-DYNA 가 멈춘다(Vol_I 232128). starter 는 이름이 글자까지 같은 _COLLECT 만 합치고
    // 세그먼트 세트는 그래도 첫 카드만 읽는다(재 봄)
    for (auto& [key, x] : g) {
        if (x.blocks.size() < 2) continue;
        const std::string& first = B(x.blocks[0]).keyword;
        x.again = std::any_of(x.blocks.begin(), x.blocks.end(), [&](size_t b) { return !endsWith(bareTitle(B(b).keyword), "_COLLECT"); });
        if (x.again && x.way == Way::List) x.why = std::string(kDeckFault) + "세트 " + std::to_string(key.second) + " 을 _COLLECT 없이 두 번 넘게 정의했다 — LS-DYNA 도 멈춘다. 하나만 남긴다";
        if (x.again || x.way == Way::List) continue;
        if (key.first == Set::Kind::Segment || std::any_of(x.blocks.begin(), x.blocks.end(), [&](size_t b) { return B(b).keyword != first; })) { x.way = Way::List; x.why = "_COLLECT"; }
    }
    // 멤버 — 가운데 모델이 풀었거나 여기서 푼 것. 푼 목록이 있어야 고쳐 적을 수 있다
    std::map<SetKey, std::vector<int>> elemSets;       // 여기서 푼 요소 세트(_GENERAL)
    auto idsOf = [&](const SetKey& key, const Group& x) -> const std::vector<int>* {
        if (const auto own = nodeSets_.find(key.second); key.first == Set::Kind::Node && own != nodeSets_.end()) return &own->second;
        if (const auto own = elemSets.find(key); own != elemSets.end()) return &own->second;
        return x.set ? &x.set->ids : nullptr;
    };
    auto count = [&](const SetKey& key, const Group& x) -> size_t {
        if (key.first == Set::Kind::Segment) return x.set ? x.set->segments.size() : 0;
        const auto* ids = idsOf(key, x);
        return ids ? ids->size() : 0;
    };
    // 요소 세트의 멤버가 될 수 있는 요소인가 — 그 종류의 요소, 그리고 starter 가 그 세트의 멤버로 읽는 두께 셸(솔리드 세트) · 안전띠(보 세트). 경고 1902 가 나지 않는다(재 봄)
    auto elementSet = [](Set::Kind k) { return k == Set::Kind::Solid || k == Set::Kind::Shell || k == Set::Kind::Beam || k == Set::Kind::Discrete; };
    auto own = [](Set::Kind k) { return k == Set::Kind::Solid ? Family::Solid : k == Set::Kind::Shell ? Family::Shell : k == Set::Kind::Beam ? Family::Beam : Family::Discrete; };
    auto also = [&](Set::Kind k) { return k == Set::Kind::Solid ? Family::TShell : k == Set::Kind::Beam ? Family::Seatbelt : own(k); };
    std::map<Family, std::set<int>> elems;
    bool unread = false;                               // 가운데 모델에 들지 않은 요소 카드(옮기지 않는 꼴 · 읽지 못한 카드)가 있다 — 못 찾은 요소 번호를 덱에 없다고 단정하지 않는다
    auto element = [&](Set::Kind k, int id) {
        if (elems.empty()) {
            std::vector<char> read(out_.size(), 0);
            for (const Elem& e : m_.elems) { elems[e.family].insert(e.id); if (e.block >= 0) read[static_cast<size_t>(e.block)] = 1; }
            for (size_t b = 0; b < out_.size() && !unread; ++b) unread = starts(B(b).keyword, "*ELEMENT_") && (m_.lostCards.count(static_cast<int>(b)) || (!read[b] && !dataOf(b).empty()));
        }
        return elems[own(k)].count(id) || elems[also(k)].count(id);
    };
    // starter 가 읽지 못하는 요소 세트의 _GENERAL — 적힌 차례대로 더하고 뺀다(Vol_I 237645). 상자 · 세트 · ALE 격자로 고르는 줄과, 두께 셸 · 안전띠가 걸리는 줄은 풀지 않는다
    auto resolveElements = [&](const SetKey& key, const Group& x) {
        std::set<int> got;
        for (const size_t b : x.blocks) {
            std::string form;
            if (kindOf(B(b).keyword, form) != key.first || form != "_GENERAL") return false;
            const auto rows = cardsOf(b);
            if (std::any_of(rows.begin(), rows.end(), [&](size_t j) { return L()[j].find('&') != std::string::npos; })) return false;
            for (size_t r = 1; r < rows.size(); ++r) {
                const auto f = cut(b, rows[r]);
                std::string o = f.empty() ? std::string() : deckscan::upper(deckscan::trim(f[0]));
                const bool out = removes(o);
                if (out) o.erase(0, 1);
                if (!oneOf(o, {"ALL", "ELEM", "PART"})) return false;
                std::set<int> want;
                for (size_t c = 1; c < f.size(); ++c) if (const int id = idOf(f, c)) want.insert(id);
                for (const Elem& e : m_.elems) {
                    if ((e.family != own(key.first) && e.family != also(key.first)) || (o != "ALL" && !want.count(o == "PART" ? e.pid : e.id))) continue;
                    if (e.family != own(key.first)) return false;
                    if (out) got.erase(e.id); else got.insert(e.id);
                }
            }
        }
        elemSets[key].assign(got.begin(), got.end());
        return true;
    };
    for (auto& [key, x] : g) {
        x.set = modelSet(key.first, key.second);
        if (x.set || x.again) continue;
        if (elementSet(key.first) && x.way == Way::List && resolveElements(key, x) && !count(key, x)) x.why = "세트가 비었다";
        if (key.first != Set::Kind::Node) continue;
        std::vector<int> ids;
        std::string why;
        if (resolveNodes(x.blocks, ids, why, led)) nodeSets_[key.second] = ids;
        else if (x.way == Way::List) x.why = why;
    }
    for (bool again = !partial.empty(); again;) {      // 그런 세트를 더하는 세트
        again = false;
        for (auto& [key, x] : g)
            for (const SetKey& u : x.uses)
                if (partial.count(u)) again = partial.emplace(key, "옮기지 못한 세트 " + std::to_string(u.second) + " 을 쓰는 꼴이라 멤버를 다 알지 못한다").second || again;
    }
    // 멤버 가운데 덱에 없는 것의 수
    auto there = [&](int n) { return m_.node(n) || m_.joinedKept.count(n); };
    auto whole = [&](const std::array<int, 4>& q) { return std::all_of(q.begin(), q.end(), [&](int n) { return !n || there(n); }); };
    auto absent = [&](const SetKey& key, const Group& x) -> size_t {
        const auto* ids = idsOf(key, x);
        if (!ids) return 0;
        if (key.first == Set::Kind::Segment) return static_cast<size_t>(std::count_if(x.set->segments.begin(), x.set->segments.end(), [&](const auto& q) { return !whole(q); }));
        return static_cast<size_t>(std::count_if(ids->begin(), ids->end(), [&](int n) { return key.first == Set::Kind::Node ? !there(n) : key.first == Set::Kind::Part ? !m_.parts.count(n) : !element(key.first, n); }));
    };
    // _GENERAL 의 멤버 줄 — 가운데 모델이 풀지 않아 여기서 센다. 덱에 없는 절점을 쓰는 SEG 는 줄째 빼고(두면 오류 1903), 없는 파트 · 셸 · 상자는 센다
    const auto box = boxes();
    for (auto& [key, x] : g) {
        size_t members = 0, idle = 0;                  // 멤버 줄 · 그 가운데 덱에 없는 것만 적은 줄
        bool unsure = false;
        for (const size_t b : x.blocks) {
            std::string form;
            if (kindOf(B(b).keyword, form) == Set::Kind::Other || form != "_GENERAL" || x.way == Way::Gone) continue;
            const auto rows = cardsOf(b);
            for (size_t r = 1; r < rows.size(); ++r) {
                const auto f = cut(b, rows[r]);
                const std::string o = f.empty() ? std::string() : deckscan::upper(deckscan::trim(f[0]));
                const bool attributes = key.first == Set::Kind::Segment && !removes(o);      // E4 ~ E7 은 번호가 아니라 속성이다(Vol_I 43-55)
                size_t ids = 0, lost = 0;
                auto each = [&](auto&& in) { for (size_t c = 1; c < (attributes ? 4u : 8u); ++c) if (const int id = idOf(f, c)) { ++ids; lost += !in(id); } };
                ++members;
                if (o == "SEG") { if (x.way == Way::AsIs && !whole({idOf(f, 1), idOf(f, 2), idOf(f, 3), idOf(f, 4)})) { x.cuts.push_back({b, rows[r]}); ++idle; } continue; }
                if (oneOf(o, {"BOX", "BOX_SHELL", "DBOX", "DBOX_SHELL"})) {
                    each([&](int id) {
                        const auto it = box.find(id);
                        if (it == box.end() && !box.count(0) && !removes(o)) x.noBox.insert(id);      // 없는 상자를 빼는 줄은 하는 일이 없다 — LS-DYNA 에서도 같다
                        else if (it != box.end() && !it->second) x.lostBox.insert(id);
                        return it != box.end() || box.count(0) || removes(o);
                    });
                    idle += ids && lost == ids;
                    continue;
                }
                if (oneOf(o, {"PART", "PART_IO"})) each([&](int id) { return m_.parts.count(id) != 0; });
                else if (key.first == Set::Kind::Segment ? o == "SHELL" : o == "ELEM" && elementSet(key.first)) {      // 그 세트의 종류에서 찾는다 — 솔리드 세트의 1 은 솔리드 1
                    each([&](int id) { return element(key.first == Set::Kind::Segment ? Set::Kind::Shell : key.first, id); });
                    unsure = unsure || (lost && unread);
                }
                x.gone += lost;
                idle += ids && lost == ids;
            }
        }
        if (members && idle == members) { x.way = Way::Gone; x.why = x.cuts.size() == members ? "덱에 없는 절점을 쓰는 세그먼트뿐이다" : unsure ? "세트가 비었다(적힌 요소가 덱에 없거나 옮기지 못한 요소다)" : std::string(kDeckFault) + "세트가 비었다(적힌 파트 · 요소 · 상자가 모두 덱에 없다)"; }
    }
    auto demote = [&](const SetKey& key, Group& x) { x.way = count(key, x) > (key.first == Set::Kind::Segment ? absent(key, x) : 0) ? Way::List : Way::Gone; };
    for (auto& [key, x] : g) {
        const bool known = idsOf(key, x) != nullptr;
        if (const auto p = partial.find(key); p != partial.end()) { x.way = Way::Gone; x.why = p->second; }
        else if (x.way == Way::List) demote(key, x);
        else if (known && !count(key, x)) { if (x.way != Way::Gone) x.why = "세트가 비었다"; x.way = Way::Gone; }
        else if (const size_t n = key.first == Set::Kind::Segment ? absent(key, x) : 0) {
            x.way = n == count(key, x) ? Way::Gone : Way::List;
            x.why = "덱에 없는 절점을 쓰는 세그먼트" + std::string(x.way == Way::Gone ? "뿐이다" : "");
        }
    }
    for (bool again = true; again;) {                  // 뺀 세트를 더하는 세트 — 남은 멤버로 다시 적거나 따라 뺀다
        again = false;
        for (auto& [key, x] : g) {
            if (x.way != Way::AsIs) continue;
            const auto lost = std::find_if(x.uses.begin(), x.uses.end(), [&](const SetKey& u) { const auto it = g.find(u); return it == g.end() || it->second.way == Way::Gone; });
            if (lost == x.uses.end()) continue;
            x.why = "옮기지 못한 세트 " + std::to_string(lost->second) + " 을 쓰는 꼴";
            demote(key, x);
            again = true;
        }
    }
    for (auto& [key, x] : g) {
        sets_[key] = x.way != Way::Gone;
        const std::string id = std::to_string(key.second);
        if (x.way == Way::Gone) {
            for (const size_t b : x.blocks) {
                led.drop(static_cast<int>(b), starts(x.why, "_") ? "이 세트 꼴(" + x.why + ")은 starter 가 읽지 못하고 멤버도 풀지 못했다" : x.why.empty() ? "세트의 멤버를 정하지 못했다" : x.why);
                leaveOut(b, "the members of set " + id + " could not be written");
            }
            continue;
        }
        for (const size_t b : x.blocks) { out_[b].keep = true; led.wrote(static_cast<int>(b), std::max<size_t>(B(b).items, 1)); }
        if (const size_t n = absent(key, x))
            led.mark(static_cast<int>(x.blocks[0]), Cls::Approx, key.first == Set::Kind::Segment ? "덱에 없는 절점을 쓰는 세그먼트 " + std::to_string(n) + " 개를 뺐다(두면 starter 가 오류 1903 으로 멈춘다 — 재 봄)"
                     : std::string("덱에 없는 ") + (key.first == Set::Kind::Node ? "절점 " : key.first == Set::Kind::Part ? "파트 " : "요소 ") + std::to_string(n) + " 개는 이 세트에서 빠진다(starter 가 경고 1902 를 내고 뺀다 — 재 봄)");
        for (const auto& [b, line] : x.cuts) cutLines(b, {line});
        if (!x.cuts.empty()) led.mark(static_cast<int>(x.blocks[0]), Cls::Approx, "덱에 없는 절점을 쓰는 세그먼트 " + std::to_string(x.cuts.size()) + " 개를 뺐다(두면 starter 가 오류 1903 으로 멈춘다 — 재 봄)");
        if (x.gone) led.mark(static_cast<int>(x.blocks[0]), Cls::Approx, "덱에 없는 " + std::string(key.first == Set::Kind::Node ? "파트 " : "파트나 요소 ") + std::to_string(x.gone) + " 개는 이 세트에서 빠진다" + (x.way == Way::AsIs ? "(starter 가 경고를 내고 뺀다 — 재 봄)" : ""));
        auto numbers = [](const std::set<int>& v) { std::string t; for (const int n : v) t += (t.empty() ? "" : ", ") + std::to_string(n); return t; };
        if (!x.noBox.empty()) led.mark(static_cast<int>(x.blocks[0]), Cls::Approx, std::string(kDeckFault) + "덱에 없는 상자(" + numbers(x.noBox) + ")는 이 세트에 아무것도 더하지 않는다" + (x.way == Way::AsIs ? "(starter 는 말없이 넘어간다 — 재 봄)" : ""));
        if (!x.lostBox.empty()) led.mark(static_cast<int>(x.blocks[0]), Cls::Approx, "옮기지 않는 꼴(*DEFINE_BOX_LOCAL 따위)의 상자(" + numbers(x.lostBox) + ")는 이 세트에 멤버를 더하거나 빼지 못한다(starter 는 말없이 넘어간다 — 재 봄)");
        if (x.way == Way::AsIs) {
            if (x.again) for (const size_t b : x.blocks) led.mark(static_cast<int>(b), Cls::Dropped, twice("세트 " + id));
            std::string form;
            for (const size_t b : x.blocks)
                if (kindOf(B(b).keyword, form) == Set::Kind::Solid && form == "_LIST") {      // starter 가 거절하는 이름 — 설명서 이름은 *SET_SOLID 다(자료 줄 꼴은 같다)
                    std::string kw = B(b).keyword;
                    rename(b, kw.erase(10, 5));
                    rewrites_.push_back(B(b).keyword + " 를 " + kw + " 로");
                }
            continue;
        }
        const size_t b = x.blocks[0];
        const int w = width(b);
        const bool title = endsWith(B(b).keyword, "_TITLE");
        std::vector<std::string> v = {listName(key.first) + std::string(title ? "_TITLE" : "")};
        if (title) v.push_back(L()[dataOf(b)[0]]);
        v.push_back(L()[cardsOf(b)[0]]);
        std::vector<std::string> row;
        auto put = [&](int n, size_t per) { row.push_back(std::to_string(n)); if (row.size() == per) { v.push_back(rowOf(row, w)); row.clear(); } };
        if (key.first == Set::Kind::Segment) for (const auto& s : x.set->segments) { if (whole(s)) for (const int n : s) put(n, 4); }
        else for (const int n : *idsOf(key, x)) put(n, 8);
        if (!row.empty()) v.push_back(rowOf(row, w));
        rewrite(b, v);
        for (size_t i = 0; i < x.blocks.size(); ++i) {
            if (i) leaveOut(x.blocks[i], "merged into the first card of set " + id);
            led.mark(static_cast<int>(x.blocks[i]), Cls::Exact, i ? "세트 " + id + " 의 첫 카드에 합쳐 적었다" : "starter 가 읽지 못하거나 틀리게 읽는 꼴(" + x.why + ")이라 푼 목록으로 적었다");
        }
        rewrites_.push_back(B(b).keyword + " " + id + " 을 푼 목록(" + listName(key.first) + ")으로");
    }
}

// ── 두 번 정의한 번호 ───────────────────────────────────────────────────────

std::pair<char, std::vector<OrWriter::Card>> OrWriter::definitions(size_t b) const {
    const std::string kw = bareTitle(B(b).keyword);
    const char k = starts(kw, "*DEFINE_CURVE") || starts(kw, "*DEFINE_TABLE") || starts(kw, "*DEFINE_FUNCTION") ? 'f'
                   : starts(kw, "*DEFINE_COORDINATE_") ? 'c' : starts(kw, "*DEFINE_VECTOR") ? 'v' : starts(kw, "*DEFINE_SD_ORIENTATION") ? 'o' : starts(kw, "*DEFINE_BOX") ? 'b' :
                   kw == "*DEFINE_TRANSFORMATION" ? 't' : 0;
    std::vector<Card> cards;
    if (!k) return {k, cards};
    const auto rows = cardsOf(b);
    const size_t step = k == 'f' || k == 't' || (k == 'b' && kw != "*DEFINE_BOX") ? rows.size() : kw == "*DEFINE_COORDINATE_SYSTEM" ? 2 : 1;
    for (size_t i = 0; i < rows.size(); i += step) cards.push_back({rows[i], {rows.begin() + static_cast<std::ptrdiff_t>(i), rows.begin() + static_cast<std::ptrdiff_t>(std::min(i + step, rows.size()))}});
    return {k, cards};
}

// 한 블록에 여럿인 카드는 갈라 센다 — 구속 · 하중 · 강체 · 파트 · 섹션 · 정의 · 가리키는 칸의 표(kRefs)에 줄 수가 있는 카드. 재질 · 상태식 · 해석 설정 · 접촉 · 세트 · 출력 요청은 블록에
// 한 장이고, 그 밖의 카드는 줄마다 한 장으로 센다
std::vector<std::vector<size_t>> OrWriter::cardGroups(size_t b) const {
    const std::string kw = bare(B(b).keyword);
    const auto rows = cardsOf(b);
    std::vector<std::vector<size_t>> v;
    auto take = [&](const std::vector<Card>& cards) { for (const Card& c : cards) v.push_back(c.all); };
    auto every = [&](size_t n) { for (size_t i = 0; i < rows.size(); i += n) v.emplace_back(rows.begin() + static_cast<std::ptrdiff_t>(i), rows.begin() + static_cast<std::ptrdiff_t>(std::min(i + n, rows.size()))); };
    const auto ref = std::find_if(std::begin(kRefs), std::end(kRefs), [&](const Ref& f) { return refersFrom(f, kw); });
    if (starts(kw, "*BOUNDARY_SPC_") || starts(kw, "*BOUNDARY_PRESCRIBED_MOTION") || idPerCard(kw)) take(cardsWithId(b));
    else if (starts(kw, "*CONSTRAINED_NODAL_RIGID_BODY")) take(nodalBodies(b));
    else if (const auto defs = definitions(b).second; !defs.empty()) take(defs);
    else if (starts(kw, "*SECTION_")) for (const size_t j : rows) { if (v.empty() || m_.sectionCards.count(j)) v.emplace_back(); v.back().push_back(j); }
    else if (const auto parts = partCards(b); !parts.empty()) take(parts);
    else if (ref != std::end(kRefs)) every(ref->period ? static_cast<size_t>(ref->period) : rows.size());
    else if (oneOf(kw.substr(0, kw.find('_')), {"*MAT", "*EOS", "*CONTROL", "*CONTACT", "*SET", "*PART", "*PARAMETER", "*RIGIDWALL"}) || (starts(kw, "*DEFINE_") && !starts(kw, "*DEFINE_ELEMENT_DEATH_")) || (starts(kw, "*DATABASE_") && !starts(kw, "*DATABASE_HISTORY_"))) every(rows.size());
    else every(1);
    return v;
}

std::string OrWriter::noCurve(int id) const {
    const auto c = curves_.find(id);
    if (!id || (c == curves_.end() ? curvesOpen_ : c->second.in)) return {};
    return c == curves_.end() ? std::string(kDeckFault) + "곡선 " + std::to_string(id) + " 이 덱에 없다" : "옮기지 못한 곡선 " + std::to_string(id) + " 을 가리킨다";
}

// 낸 파일에 없는 곡선(정의 없는 변수를 써서 뺀 것 · starter 가 받지 않는 꼴 · 덱에 없는 번호)을 쓰는 표와, 그런 곡선 · 표를 쓰는 재질도 뺀다 — 남기면 표의 값이 다음 곡선과
// 짝이 되거나 starter 가 멈춘다(오류 781 · 2000 · 3088 — 재 봄). 재질은 탄성으로 대신한다
void OrWriter::lostCurves(Ledger& led) {
    for (size_t b = 0; b < out_.size(); ++b) {
        const auto [k, cards] = definitions(b);
        const auto u = undefined_.find(b);
        const bool lost = u != undefined_.end();
        if (k == 'f') for (const Card& c : cards) {
            const auto f = cut(b, c.line);
            if (unread(f, 0) && !lost) curvesOpen_ = true;
            else curves_.emplace(idOf(f, 0), CurveAt{b, !lost && stays(b, led), lost ? u->second : std::set<std::string>()});
        }
    }
    auto drop = [&](size_t b, const std::string& why, const std::set<std::string>& names) {
        led.drop(static_cast<int>(b), why + (names.empty() ? "" : " — " + undefinedWhy(names)) + " — 이 카드를 옮기지 않았다");
        leaveOut(b, "it uses a curve that is not in this file");
        if (names.empty()) curveless_[b] = why; else undefined_[b] = names;
    };
    auto lost = [&](size_t b, int id) {                // 그 곡선이 낸 파일에 없으면 카드를 뺀다
        const std::string why = noCurve(id);
        if (why.empty()) return false;
        const auto c = curves_.find(id);
        drop(b, why, c == curves_.end() ? std::set<std::string>() : std::set<std::string>(c->second.names));
        return true;
    };
    for (size_t b = 0; b < out_.size(); ++b) {
        const std::string kw = bareTitle(B(b).keyword);
        const auto rows = cardsOf(b);
        if ((kw != "*DEFINE_TABLE" && kw != "*DEFINE_TABLE_2D") || undefined_.count(b) || rows.empty()) continue;
        const auto me = curves_.find(idOf(cut(b, rows[0]), 0));
        if (me != curves_.end() && me->first && me->second.block != b) continue;      // 뒤에서 다시 정의한 표는 laterCards 가 뺀다
        const size_t values = rows.size() - 1;
        bool gone = false;
        if (!values) { drop(b, std::string(kDeckFault) + "표에 값이 없다", {}); gone = true; }
        else if (kw == "*DEFINE_TABLE_2D") for (size_t r = 1; r <= values && !gone; ++r) gone = lost(b, idOf(cardcut::cut(L()[rows[r]], 20).f, 1));
        else {                                         // 값과 곡선은 자리로 짝이다 — i 번째 값에 바로 뒤따르는 i 번째 *DEFINE_CURVE(Vol_I 152614 · 152760). 남는 곡선은 표에 들지 않는다(재 봄)
            size_t n = 0;
            for (size_t next = b + 1; next < out_.size() && n < values && !gone; ++next) {
                const bool curve = bareTitle(B(next).keyword) == "*DEFINE_CURVE";
                if (!curve && !stays(next, led)) continue;      // 낸 파일에는 끼어 있지 않다(*COMMENT · 인클루드의 *KEYWORD …)
                if (!curve || B(next).empty) break;
                ++n;
                if (const auto u = undefined_.find(next); u != undefined_.end()) { drop(b, "표의 곡선을 옮기지 못했다", std::set<std::string>(u->second)); gone = true; }
            }
            if (!gone && n < values) {
                drop(b, std::string(kDeckFault) + "표의 값은 " + std::to_string(values) + " 개인데 바로 뒤따르는 *DEFINE_CURVE 는 " + std::to_string(n) + " 개다 — 값마다 곡선이 차례로 뒤따라야 하고 사이에 다른 카드가 끼면 안 된다", {});
                gone = true;
            }
        }
        if (const auto u = undefined_.find(b); gone && me != curves_.end()) { me->second.in = false; if (u != undefined_.end()) me->second.names = u->second; }
    }
    for (size_t b = 0; b < out_.size(); ++b)
        for (const Ref& f : kRefs) {
            if (f.kind != 'F' || !refersFrom(f, bare(B(b).keyword)) || undefined_.count(b)) continue;
            const auto rows = cardsOf(b);
            if (static_cast<size_t>(f.row) < rows.size() && lost(b, std::abs(idOf(cut(b, rows[static_cast<size_t>(f.row)]), static_cast<size_t>(f.col))))) break;
        }
    for (size_t b = 0; b < out_.size(); ++b) {         // 077 의 LCID1 — N 이 양수일 때이고, PR 이 음수면 한 줄 뒤에 있다
        const std::string kw = bare(B(b).keyword);
        const auto rows = cardsOf(b);
        if ((kw != "*MAT_OGDEN_RUBBER" && kw != "*MAT_HYPERELASTIC_RUBBER") || rows.empty() || undefined_.count(b)) continue;
        const auto head = cut(b, rows[0]);
        if (const size_t at = realOf(head, 2) < 0 ? 2 : 1; intOf(head, 3) > 0 && at < rows.size()) lost(b, idOf(cut(b, rows[at]), 3));
    }
}

// 앞에서 이미 정의한 번호의 카드(재질 · 섹션 · 파트 · 곡선 · 표 · 좌표계 · 벡터 · 상자)를 뺀다 — 어느 대상이든 앞 정의를 쓴다. 그대로면 starter 가 멈추거나(오류 79)
// 말없이 하나만 쓴다(재질 · 섹션은 앞의 것 — 재 봄)
void OrWriter::laterCards(Ledger& led) {
    std::set<std::pair<char, int>> seen;
    for (size_t b = 0; b < out_.size(); ++b) {
        const std::string kw = bareTitle(B(b).keyword);
        const auto d = dataOf(b);
        if (d.empty()) continue;
        auto [k, cards] = definitions(b);
        if (auto parts = partCards(b); !parts.empty()) {
            k = 'P';
            cards = std::move(parts);
        } else if (starts(kw, "*SECTION_")) {
            k = 'S';
            const size_t title = endsWith(B(b).keyword, "_TITLE") ? 1 : 0;
            for (size_t i = title; i < d.size(); ++i) {
                if (m_.sectionCards.count(d[i])) cards.push_back({d[i], title ? std::vector<size_t>{d[i - 1]} : std::vector<size_t>{}});
                if (!cards.empty() && !(title && i + 1 < d.size() && m_.sectionCards.count(d[i + 1]))) cards.back().all.push_back(d[i]);
            }
        } else if (matids::isStructuralKeyword(kw)) {
            k = 'M';
            if (const auto rows = cardsOf(b); !rows.empty()) cards.push_back({rows[0], d});
        }
        const std::string name = starts(kw, "*DEFINE_TABLE") ? "TBID " : starts(kw, "*DEFINE_FUNCTION") ? "FID " : k == 'f' ? "LCID " : k == 'c' ? "CID " : k == 'b' ? "BOXID " : k == 't' ? "TRANID " :
                                 k == 'P' ? "PID " : k == 'S' ? "SECID " : k == 'M' ? "MID " : "VID ";
        for (const Card& c : cards) {
            const int id = idOf(cut(b, c.line), 0);
            if (id <= 0 || seen.insert({k, id}).second || !out_[b].keep) continue;
            const std::string why = name + std::to_string(id) + kAgain;
            if (cards.size() == 1) {
                led.drop(static_cast<int>(b), why);
                leaveOut(b, "an earlier card defines the same number");
                break;
            }
            led.leave(static_cast<int>(b), Cls::Dropped, k == 'P' || k == 'S' ? "" : why, B(b).items ? 1 : 0);      // 파트 · 섹션은 읽는 쪽이 말했다
            cutLines(b, c.all);
        }
        if (out_[b].keep && !cards.empty() && allCut(b)) leaveOut(b, "an earlier card defines the same number");
    }
}

// 표에 들 곡선을 번호가 겹쳐 뺐으면 말한다. 값에 걸 SFA · OFFA(Vol_I 152767 — SFA × (값 + OFFA))는 셈해 넣는다: starter 는 함수표에만 걸고 재질의 변형률 속도에는 걸지 않는다(엔진으로 재 봄). 값이 하나뿐인 표는 starter 가 읽지 못한다(오류 778 — 재 봄) — 같은 곡선을 더 큰 값에 한 번 더 적는다(어느 값에서든 그 곡선이다)
void OrWriter::tables(Ledger& led) {
    for (size_t b = 0; b < out_.size(); ++b) {
        const std::string kw = bareTitle(B(b).keyword);
        const bool two = kw == "*DEFINE_TABLE_2D";
        if (!out_[b].keep || (kw != "*DEFINE_TABLE" && !two)) continue;
        const auto rows = cardsOf(b);
        const size_t values = rows.size() - 1;         // 값이 없는 표는 lostCurves 가 뺐다
        size_t curves = 0, lost = 0;
        int id = two && values ? idOf(cardcut::cut(L()[rows[1]], 20).f, 1) : 0;
        for (size_t next = b + 1; !two && next < out_.size() && curves < values; ++next) {
            if (bareTitle(B(next).keyword) != "*DEFINE_CURVE") continue;
            if (!curves++) id = idOf(cut(next, cardsOf(next)[0]), 0);
            lost += !out_[next].keep;
        }
        if (lost) led.mark(static_cast<int>(b), Cls::Dropped, "표의 곡선 가운데 " + std::to_string(lost) + " 개를 옮기지 않아 값과 곡선의 짝이 어긋난다");
        const auto head = cut(b, rows[0]);
        const double sfa = realOf(head, 1) == 0 ? 1.0 : realOf(head, 1), offa = realOf(head, 2);
        if (sfa != 1 || offa != 0) {
            const std::string scale = "표의 SFA " + real(sfa) + " · OFFA " + real(offa);
            bool open = unread(head, 1) || unread(head, 2);
            for (size_t r = 1; r < rows.size(); ++r) open = open || unread(cardcut::cut(L()[rows[r]], 20).f, 0);
            if (open || sfa < 0) led.mark(static_cast<int>(b), Cls::Dropped, (open ? "표의 SFA · OFFA 를 값에 셈해 넣지 못했다(풀지 못한 변수가 있다)" : scale + " 를 값에 셈해 넣지 않았다(값의 차례가 거꾸로 된다)") + " — 재질은 배율 전의 값으로 읽는다");
            else {
                for (size_t r = 1; r < rows.size(); ++r) lineOf(b, rows[r]) = kw_setField(L()[rows[r]], 0, 20, real(sfa * (realOf(cardcut::cut(L()[rows[r]], 20).f, 0) + offa)));
                setCell(b, rows[0], 1, "1.0");
                setCell(b, rows[0], 2, "0.0");
                led.mark(static_cast<int>(b), Cls::Exact, scale + " 를 값에 셈해 넣었다");
                rewrites_.push_back(B(b).keyword + " 의 값에 SFA · OFFA 를 셈해 넣음");
            }
        }
        if (lost || values != 1) continue;
        const std::string value = deckscan::trim(cardcut::cut(lineNow(b, rows[1]), 20).f[0]);
        const double x = realOf({value}, 0);
        const bool title = endsWith(B(b).keyword, "_TITLE");
        std::vector<std::string> v = {std::string("*DEFINE_TABLE_2D") + (title ? "_TITLE" : "")};
        if (title) v.push_back(L()[dataOf(b)[0]]);
        v.push_back(lineNow(b, rows[0]));
        v.push_back(rowOf({value.empty() ? "0.0" : value, std::to_string(id)}, 20));
        v.push_back(rowOf({real(x + std::max(1.0, std::fabs(x))), std::to_string(id)}, 20));
        rewrite(b, v);
        led.mark(static_cast<int>(b), Cls::Exact, "값이 하나뿐인 표라 같은 곡선 " + std::to_string(id) + " 을 더 큰 값에 한 번 더 적었다 — starter 는 값 하나인 표에서 멈춘다(오류 778)");
        rewrites_.push_back(B(b).keyword + " 의 값 하나를 *DEFINE_TABLE_2D 의 값 둘로");
    }
}

// 곡선의 배율 · 옮김(SFA · SFO · OFFA · OFFO)을 점에 셈해 넣는다 — starter 는 곡선을 다시 짓는 재질(005 · 063 · 224 의 LCF · 스프링 S08)에서 그것을 잊는다. SFO 0.5 인 063 의 항복이 두 배가 된다(재질마다 같은 점을 다르게 적어 재 봄, 2026-12-24)
void OrWriter::plainCurves(Ledger& led) {
    for (size_t b = 0; b < out_.size(); ++b) {
        const auto rows = cardsOf(b);
        if (!out_[b].keep || bareTitle(B(b).keyword) != "*DEFINE_CURVE" || rows.empty()) continue;
        Curve v = curveOf(b);
        if (v.sfa == 1 && v.sfo == 1 && v.offa == 0 && v.offo == 0) continue;
        if (!v.ok) {
            led.mark(static_cast<int>(b), Cls::Approx, "읽지 못한 점이 있어 배율과 옮김(SFA · SFO · OFFA · OFFO)을 점에 셈해 넣지 못했다 — starter 는 그것을 걸지 않는 재질이 있다");
            continue;
        }
        for (size_t i = 0; i < v.pt.size(); ++i) lineOf(b, rows[i + 1]) = newnoderefs::realField(v.pt[i].first, 20) + newnoderefs::realField(v.pt[i].second, 20);
        for (const auto& [c, one] : {std::pair<size_t, const char*>{2, "1.0"}, {3, "1.0"}, {4, "0.0"}, {5, "0.0"}}) setCell(b, rows[0], c, one);
        led.mark(static_cast<int>(b), Cls::Exact, "배율과 옮김(SFA " + real(v.sfa) + " · SFO " + real(v.sfo) + " · OFFA " + real(v.offa) + " · OFFO " + real(v.offo) + ")을 점에 셈해 넣었다 — starter 는 그것을 걸지 않는 재질이 있다");
        rewrites_.push_back(B(b).keyword + " " + std::to_string(intOf(cut(b, rows[0]), 0)) + " 의 배율 · 옮김을 점에 셈해 넣음");
    }
}

// ── 남긴 카드가 가리키는 것 ─────────────────────────────────────────────────

void OrWriter::refs(Ledger& led) {
    std::map<char, std::map<long long, bool>> have;   // 갈래(곡선 · 좌표계 · 벡터 · 스프링 방향 · 상자 · 파트 · 강체) → 번호 → 낸 파일에 있는가
    std::map<std::pair<char, int>, std::vector<int>> defs;   // (갈래, 번호) → 낸 파일에서 그 번호를 정의한 블록들
    static const std::map<char, const char*> names = {{'f', "곡선 "}, {'c', "좌표계 "}, {'v', "벡터 "}, {'o', "스프링 방향 "}, {'b', "상자 "}, {'t', "변환 "}, {'P', "파트 "}, {'R', "강체 "}, {'w', "강체 벽 "}, {'l', "절점 묶음 "}};
    auto collect = [&] {
        have.clear();
        defs.clear();
        for (const auto& [pid, p] : m_.parts)
            if (p.block >= 0) {
                have['P'][pid] = out_[static_cast<size_t>(p.block)].keep && !flow_.count(pid) && !gone_.count(pid);
                if (rigidPart(p) || !material(p.mid)) have['R'][pid] = have['P'][pid];      // 재질을 모르는 파트는 강체가 아니라고 하지 않는다
            }
        auto add = [&](char k, size_t b, size_t line) {
            const auto f = cut(b, line);
            if (unread(f, 0)) { if (!undefined_.count(b)) open_.insert(k); return; }
            const int id = k == 'w' || k == 'l' ? std::atoi(L()[line].c_str()) : idOf(f, 0);     // ID 줄 — 번호 뒤에 글이 붙는다
            const bool in = out_[b].keep && !isCut(b, line);
            if (!id) return;
            have[k][id] = have[k][id] || in;
            if (in) defs[{k, id}].push_back(static_cast<int>(b));
        };
        for (size_t b = 0; b < out_.size(); ++b) {
            const std::string& kw = B(b).keyword;
            if (starts(kw, "*CONSTRAINED_NODAL_RIGID_BODY")) { for (const Card& c : nodalBodies(b)) add('R', b, c.line); continue; }
            if (endsWith(kw, "_ID") && (starts(kw, "*RIGIDWALL_") || starts(kw, "*CONSTRAINED_NODE_SET"))) {
                if (endsWith(nameNow(b), "_ID")) for (const size_t j : dataOf(b)) if (const auto r = cardsOf(b); std::find(r.begin(), r.end(), j) == r.end()) add(kw[1] == 'R' ? 'w' : 'l', b, j);
                continue;
            }
            const auto [k, cards] = definitions(b);
            for (const Card& c : cards) add(k, b, c.line);
        }
    };
    // 가리키는 것이 낸 파일에 없으면 까닭, 있으면 빈 글자. 덱에 없는 번호인데 그 갈래에 번호를 풀지 못한 카드가 있으면 말만 하고 남긴다
    auto lost = [&](int at, char k, int id, bool applied = true) -> std::string {      // applied — 거는 데를 가리킨다(접촉 · 속도 · 벽에서 뺄 것을 가리키는 칸이면 거짓)
        if (k == 'k') return m_.node(id) || m_.joinedKept.count(id) ? std::string() : std::string(kDeckFault) + "절점 " + std::to_string(id) + " 이 덱에 없거나 읽지 못한 줄이다";
        static const std::map<char, std::pair<Set::Kind, const char*>> kinds = {{'n', {Set::Kind::Node, "세트 "}}, {'p', {Set::Kind::Part, "세트 "}}, {'s', {Set::Kind::Segment, "세트 "}}, {'e', {Set::Kind::Shell, "세트 "}}, {'h', {Set::Kind::Solid, "세트 "}}};
        bool there = false, known = false;
        std::string name;
        if (const auto s = kinds.find(k); s != kinds.end()) {
            const auto it = sets_.find({s->second.first, id});
            known = it != sets_.end();
            there = known && it->second;
            name = s->second.second;
        } else {
            const auto it = have[k].find(id);
            known = it != have[k].end();
            there = known && it->second;
            name = names.at(k);
        }
        name += std::to_string(id);
        if (there && !applied) return {};
        if (there) {                                   // 멤버가 하나도 덱에 없는 세트 — 아무 데도 걸리지 않고, 절점 하중이면 starter 가 멈춘다(오류 3026 — 재 봄)
            const Set* s = k == 'n' ? modelSet(Set::Kind::Node, id) : k == 'p' ? modelSet(Set::Kind::Part, id) : nullptr;
            const auto in = [&](int v) { return k == 'n' ? m_.node(v) || m_.joinedKept.count(v) : m_.parts.count(v) != 0; };
            if (!s || s->ids.empty() || std::any_of(s->ids.begin(), s->ids.end(), in)) return {};
            return std::string(kDeckFault) + name + (k == 'n' ? " 의 절점이" : " 의 파트가") + " 하나도 덱에 없다";
        }
        if (k == 'R' && !known && have['P'].count(id)) {
            const Material* mat = material(m_.parts.at(id).mid);
            return mat->name == "*MAT_RIGID" ? "강체 재질을 옮기지 못한 파트 " + std::to_string(id) + " 을 가리킨다" : std::string(kDeckFault) + "파트 " + std::to_string(id) + " 은 강체(*MAT_RIGID)가 아니다";
        }
        if (!known && open_.count(k)) {
            led.mark(at, Cls::Approx, name + " 이 덱에 있는지 확인하지 못했다 — 번호를 풀지 못한 변수로 적은 카드가 있다");
            return {};
        }
        return known ? "옮기지 못한 " + name + " 을 가리킨다" : std::string(kDeckFault) + name + " 이 덱에 없다";
    };
    // 한 번 — 뺀 것이 있으면 참. 뺀 절점 강체 · 좌표계를 가리키는 카드가 또 있을 수 있어 더 뺄 것이 없을 때까지 돈다
    auto pass = [&] {
        bool any = false;
        for (size_t b = 0; b < out_.size(); ++b) {
            if (!out_[b].keep || starts(B(b).keyword, "*SET_")) continue;
            const int bi = static_cast<int>(b);
            const std::string kw = bare(B(b).keyword);
            if (starts(kw, "*CONTACT_")) {             // SURFATYP — 0 세그먼트 세트 · 1 셸 세트 · 2 파트 세트 · 3 파트 · 4 절점 세트 · 6 뺄 파트 세트
                const auto c = contactOf(b, false);
                if (c.empty()) continue;
                for (const auto& [type, id] : {std::make_pair(c[0].sstyp, c[0].ssid), std::make_pair(c[0].mstyp, c[0].msid)}) {
                    const char k = type == 0 ? 's' : type == 1 ? 'e' : type == 2 || type == 6 ? 'p' : type == 3 ? 'P' : type == 4 ? 'n' : 0;
                    if (!k || id <= 0) continue;
                    const std::string why = lost(bi, k, id, type != 6);
                    if (why.empty()) continue;
                    led.drop(bi, why + " — 접촉을 뺐다");
                    leaveOut(b, type == 3 ? "its part is not in this file" : "its set is not in this file");
                    any = true;
                    break;
                }
                continue;
            }
            if (out_[b].whole) continue;
            const auto rows = cardsOf(b);
            const bool paired = starts(kw, "*BOUNDARY_SPC_") || starts(kw, "*BOUNDARY_PRESCRIBED_MOTION") || idPerCard(kw), nodal = starts(kw, "*CONSTRAINED_NODAL_RIGID_BODY"),
                       wall = starts(kw, "*RIGIDWALL_");
            for (const Ref& f : kRefs) {
                if (!refersFrom(f, kw)) continue;
                std::vector<Card> cards;
                if (paired) cards = cardsWithId(b);
                else if (nodal || wall) cards = nodal ? nodalBodies(b) : walls(b);
                else if (kw == "*DEFINE_FRICTION") { for (size_t r = 1; r < rows.size(); ++r) cards.push_back({rows[r], {rows[r]}}); }      // 첫 줄은 기본값, 그 뒤는 짝마다 한 줄
                else
                    for (size_t i = 0; i < rows.size(); i += f.period ? static_cast<size_t>(f.period) : rows.size()) {
                        Card c;
                        const size_t at = i + static_cast<size_t>(std::abs(f.row));
                        if (at >= rows.size()) break;
                        if (f.row < 0) for (size_t r = at + 1; r < rows.size(); ++r) cards.push_back({rows[r], {rows.begin(), rows.end()}});      // 첫 줄 뒤의 줄마다
                        c.line = rows[at];
                        c.all.assign(rows.begin() + static_cast<std::ptrdiff_t>(i), f.period ? rows.begin() + static_cast<std::ptrdiff_t>(std::min(i + static_cast<size_t>(f.period), rows.size())) : rows.end());
                        cards.push_back(c);
                    }
                for (const Card& c : cards) {
                    if (isCut(b, c.line)) continue;
                    const auto v = cut(b, c.line);
                    int id = idOf(v, static_cast<size_t>(f.col));
                    char k = f.kind;
                    if (k == 'g') k = idOf(v, 1) == 1 ? 'p' : idOf(v, 1) == 2 ? 'P' : idOf(v, 1) == 3 ? 'n' : 0;            // STYP — 1 파트 세트 · 2 파트 · 3 절점 세트
                    if (k == 'y') k = pairOfSets(v, f.col) ? 'p' : 'P';                                       // PTYPE — PSET 이면 파트 세트
                    if (k == 'i') k = unread(cut(b, c.all[0]), 4) ? 0 : idOf(cut(b, c.all[0]), 4) == 1 ? 'n' : 'k';           // INID — ITYP 1 이면 절점 세트(Vol_I 54080)
                    if (k == 'n' && !id && nodal && !unread(v, static_cast<size_t>(f.col))) id = idOf(v, 0);                // NSID 0 은 PID 가 세트 번호다
                    if (k == 'v' || k == 'm') { const long long dof = std::llabs(intOf(v, 1)); k = dof != 4 && dof != 8 ? 0 : k == 'm' ? 'k' : k; }     // VID · M1 ~ M3 은 DOF 4 · 8 에만 쓴다
                    const bool only = k == 'F' || k == 'o';                                                                      // 카드는 남기고 말만 한다
                    if (k == 'F') { k = 'f'; id = std::abs(id); }
                    double x = 0;
                    if (const size_t at = static_cast<size_t>(f.col); k && !id && !unread(v, at) && at < v.size() && !cardcut::isBlank(v[at]) && !numOf(v, at, x))
                        led.mark(bi, Cls::Approx, "번호 칸의 「" + deckscan::trim(v[at]) + "」 을 읽지 못했다 — 이 카드가 가리키는 것을 확인하지 못했다");
                    if (!k || (id <= 0 && k != 'f') || id == 0) continue;
                    const std::string why = id < 0 ? "LCID " + std::to_string(id) + " 은 곡선이 아니라 정해진 폭발 압력 식이다 — 옮기지 못한다" : lost(bi, k, id, !(f.col == 1 && (wall || kw == "*INITIAL_VELOCITY")));
                    if (why.empty()) continue;
                    if (only) { led.mark(bi, Cls::Dropped, why + (k == 'o' ? " — 스프링의 방향이 사라지고 두 절점을 잇는 방향이 된다" : "")); continue; }
                    any = true;
                    if (!f.period && !(wall && cards.size() > 1)) {
                        led.drop(bi, why + (starts(kw, "*MAT_ADD_") ? " — 카드를 뺐다(그대로면 starter 가 말없이 지나친다)" : " — 카드를 뺐다(그대로면 모델 전체에 걸리거나 starter 가 멈춘다)"));
                        leaveOut(b, "what it points to is not in this file");
                        break;
                    }
                    cutLines(b, c.all);
                    if (f.kind == 'y' && starts(why, kDeckFault) && idOf(cut(b, rows[0]), 5) == 1) { led.mark(bi, Cls::Exact, why.substr(std::strlen(kDeckFault)) + " — 그 짝의 줄을 뺐다(ICNEP 1 이면 LS-DYNA 도 지나간다)"); continue; }
                    led.leave(bi, Cls::Dropped, why + " — 걸릴 데가 없는 줄이라 뺐다(그대로면 모델 전체에 걸리거나 starter 가 멈추거나 말없이 지나간다)", starts(kw, "*ELEMENT_") ? 1 : 0);
                }
                if (!out_[b].keep) break;
            }
            if (out_[b].keep && allCut(b)) leaveOut(b, "what it points to is not in this file");
        }
        return any;
    };
    do collect(); while (pass());
    // 걸 파트를 잃은 중력 — 카드가 빠지거나 번호가 0 이면 starter 는 모델 전체에 건다. 카드가 둘이면 뒤의 것만 읽으므로 뒤의 것을 뺀다(모두 재 봄 — 다른 대상도 앞의 것을 쓴다)
    bool scoped = false, whole = false;
    for (size_t b = 0; b < out_.size(); ++b) {
        if (B(b).keyword != "*LOAD_BODY_PARTS" || B(b).begin == B(b).end || B(b).empty) continue;
        const auto f = cut(b, cardsOf(b)[0]);
        std::string why;
        if (scoped) why = "한 덱에 하나만 쓰는 카드다 — 앞의 것을 썼다";
        else if (out_[b].keep && idOf(f, 0) <= 0 && !unread(f, 0)) why = std::string(kDeckFault) + "파트 세트 번호가 0 이거나 비었다 — 카드를 뺐다";
        if (!why.empty() && out_[b].keep) {
            led.drop(static_cast<int>(b), why);
            leaveOut(b, scoped ? "an earlier card names the parts" : "it names no part set");
        }
        whole = whole || (!scoped && !out_[b].keep);
        scoped = true;
    }
    for (size_t b = 0; b < out_.size() && whole; ++b)
        if (out_[b].keep && starts(B(b).keyword, "*LOAD_BODY_")) {
            led.drop(static_cast<int>(b), "걸 파트(*LOAD_BODY_PARTS)를 옮기지 못했다 — 그대로면 모델 전체에 걸리므로 적지 않았다");
            leaveOut(b, "the parts it acts on could not be written");
        }
    for (const auto& [key, blocks] : defs)
        if (blocks.size() > 1) for (const int b : blocks) led.mark(b, Cls::Dropped, twice(names.at(key.first) + std::to_string(key.second)));
}

// 입자 — starter 는 NID · PID · MASS 만 읽는다. 양수가 아닌 질량은 입자마다 1 로 치고(경고 138), 없는 절점에서는 멈추고, 없는 파트의 입자는 다른 파트에 붙인다(재 봄). 부피로 적은 질량과 NEND 는 여기서 푼다(Vol_I 165080)
void OrWriter::particles(Ledger& led) {
    for (size_t b = 0; b < out_.size(); ++b) {
        if (!out_[b].keep || !starts(B(b).keyword, "*ELEMENT_SPH")) continue;
        const int bi = static_cast<int>(b), iw = fieldWidth(b), rw = realFieldWidth(iw);
        const bool named = B(b).keyword == "*ELEMENT_SPH_VOLUME";
        std::map<std::string, size_t> lost;            // 까닭 → 뺀 입자
        std::vector<std::string> more = {"*ELEMENT_SPH"};
        size_t weighed = 0;
        for (const size_t j : dataOf(b)) {
            const auto f = cut(b, j);
            const int pid = idOf(f, 1);
            const auto p = m_.parts.find(pid);
            const double given = realOf(f, 2);
            const Material* k = p == m_.parts.end() ? nullptr : material(p->second.mid);
            const bool volume = named || given < 0;
            const double ro = !volume || !k ? 0 : k->ro > 0 ? k->ro : realOf(cut(static_cast<size_t>(k->block), cardsOf(static_cast<size_t>(k->block))[0]), 1);      // 표에 없어도 입자에 쓰는 재질의 밀도는 모두 첫 카드의 둘째 칸이다
            const double mass = volume ? std::fabs(given) * ro : given;
            const std::string id = std::to_string(pid);
            const std::string why = p == m_.parts.end() || p->second.block < 0 ? "*PART " + id + " 가 덱에 없는 입자" : !sph_.count(pid) ? "파트 " + id + " 의 섹션이 *SECTION_SPH 로 남지 않는 입자"
                                  : gone_.count(pid) ? "재질이나 섹션이 옮겨지지 않아 파트 " + id + " 이 빠져 쓸 수 없는 입자"
                                  : !m_.node(idOf(f, 0)) ? std::string("절점이 덱에 없는 입자") : mass > 0 ? std::string()
                                  : volume && given != 0 ? "부피로 적었는데 재질 " + std::to_string(p->second.mid) + " 의 밀도(RO)를 읽지 못해 질량을 셈할 수 없는 입자" : std::string("질량(MASS)이 없는 입자");
            if (!why.empty()) { cutLines(b, {j}); ++lost[why]; continue; }
            bool ok = true, rounded = false;
            auto line = [&](int nid) { return cell(std::to_string(nid), iw, ok, rounded) + cell(id, iw, ok, rounded) + cell(volume ? newnoderefs::realField(mass, rw) : deckscan::trim(f[2]), rw, ok, rounded); };
            if (volume || cards::commaCard(L()[j])) lineOf(b, j) = line(idOf(f, 0));
            weighed += volume;
            if (idOf(f, 3) > idOf(f, 0)) for (const Node& n : m_.nodes) if (n.id > idOf(f, 0) && n.id <= idOf(f, 3)) more.push_back(line(n.id));
        }
        if (named) dropOption(b, "_VOLUME");
        if (weighed) led.mark(bi, Cls::Exact, "부피로 적은 입자 " + std::to_string(weighed) + " 개의 질량을 재질의 밀도를 곱해 적었다");
        if (more.size() > 1) {
            led.mark(bi, Cls::Exact, "NEND 로 줄여 적은 입자 " + std::to_string(more.size() - 1) + " 개를 하나씩 적었다");
            rewrites_.push_back(B(b).keyword + " 의 NEND 를 입자 " + std::to_string(more.size() - 1) + " 개로");
            addCopied(more, iw);
        }
        for (const auto& [why, n] : lost) led.leave(bi, Cls::Dropped, why + " " + std::to_string(n) + " 개를 뺐다", n);
        if (allCut(b)) leaveOut(b, "none of its particles could be used");
    }
    for (size_t b = 0; b < out_.size(); ++b)
        for (const Card& c : partCards(b))
            if (const auto f = cut(b, c.line); out_[b].keep && sph_.count(idOf(f, 0)) && intOf(f, 4) != 0) {
                setCell(b, c.line, 4, "0");
                led.mark(static_cast<int>(b), Cls::Exact, "입자 파트 " + std::to_string(idOf(f, 0)) + " 의 HGID 를 0 으로 적었다 — 입자에는 모래시계가 없고, starter 는 그 계수를 다듬기 길이로 읽는다");
            }
    // 접촉 — 입자는 …NODES_TO_SURFACE 의 절점 쪽(SURFA)과 묶음에서만 닿는다. 다른 접촉은 입자를 말없이 지나가고, 입자만 든 면은 starter 를 멈추기도 한다(오류 2087 · 760 — 엔진으로 재 봄)
    const auto live = [&](int pid) { return sph_.count(pid) && !gone_.count(pid); };
    enum : int { None, Whole, Named, Only };           // 한 쪽에 입자가 — 없다 · 온 모델이라 든다 · 적은 파트에 섞여 있다 · 입자뿐이다
    const auto side = [&](int type, int id) -> int {
        if (type == 3 && id > 0) return live(id) ? Only : None;
        if (type != 5 && type != 6 && !(type == 2 && id > 0) && !(id == 0 && type != 4)) return None;
        const Set* s = type == 5 || id == 0 ? nullptr : modelSet(Set::Kind::Part, id);
        if (type == 2 && id > 0) {
            if (!s) return None;
            if (std::none_of(s->ids.begin(), s->ids.end(), live)) return None;
            return std::any_of(m_.elems.begin(), m_.elems.end(), [&](const Elem& e) { return std::binary_search(s->ids.begin(), s->ids.end(), e.pid); }) ? Named : Only;      // 나머지가 덱에 없거나 요소가 없는 파트면 입자뿐이다
        }
        const auto in = [&](int p) { return !(s && std::binary_search(s->ids.begin(), s->ids.end(), p)); };
        if (std::none_of(sph_.begin(), sph_.end(), [&](int p) { return live(p) && in(p); })) return None;
        return std::any_of(m_.elems.begin(), m_.elems.end(), [&](const Elem& e) { return in(e.pid); }) ? Whole : Only;
    };
    for (size_t b = 0; b < out_.size() && !sph_.empty(); ++b) {
        const std::string kw = out_[b].keep && starts(B(b).keyword, "*CONTACT_") ? nameNow(b) : std::string();
        if (kw.empty() || tieName(kw)) continue;
        const auto c = contactOf(b, false);
        if (c.empty()) continue;
        const bool single = kw.find("SINGLE_SURFACE") != std::string::npos || kw.find("_GENERAL") != std::string::npos, nodes = kw.find("NODES_TO_SURFACE") != std::string::npos;
        const int a = side(c[0].sstyp, c[0].ssid), z = single || c[0].msid <= 0 ? None : side(c[0].mstyp, c[0].msid), most = nodes && z != Only ? None : std::max(a, z);
        if (most == None) continue;
        const std::string how = " — 입자는 *CONTACT_AUTOMATIC_NODES_TO_SURFACE 의 절점 쪽(SURFA)에 적어야 닿는다";
        led.mark(static_cast<int>(b), most == Whole ? Cls::Approx : Cls::Dropped, most == Only ? "한 쪽이 입자뿐이라 접촉을 뺐다" + how : "이 접촉에 든 입자는 닿지 않는다" + how);
        if (most == Only) leaveOut(b, "one side is only particles");
    }
}

// 마찰표 — 변환기는 FS −2 인 접촉 하나에만 표를 건다(표를 훑는 자리가 접촉마다 처음으로 돌아가지 않는다 — convertcontacts.cxx:354-376 · 재 봄). 나머지는 −2 를 마찰계수로
// 읽어 마찰이 말없이 사라지므로(엔진으로 재 봄) 표의 기본값을 접촉에 적는다. 파트마다의 마찰(−1)도 사라지고, 압력과 속도의 표(2)는 마찰계수 2 가 된다 — 마찰 없이 적고 말한다
void OrWriter::frictions(Ledger& led) {
    std::map<int, std::vector<size_t>> tables;         // 번호 → 덱의 마찰표(LS-DYNA 는 하나뿐이면 FD 를 보지 않는다)
    size_t count = 0;
    for (size_t b = 0; b < out_.size(); ++b) {
        if (bareTitle(B(b).keyword) != "*DEFINE_FRICTION" || B(b).begin == B(b).end || B(b).empty) continue;
        const auto rows = cardsOf(b);
        tables[idOf(cut(b, rows[0]), 0)].push_back(b);
        ++count;
        for (size_t r = 1; r < rows.size() && out_[b].keep; ++r) {      // PSET 은 대문자 · 고정폭으로만 읽힌다(소문자는 파트로 읽어 오류 1590 · 쉼표는 오류 100104)
            auto f = cut(b, rows[r]);
            if (isCut(b, rows[r]) || (!pairOfSets(f, 0) && !pairOfSets(f, 1))) continue;
            const bool comma = cards::commaCard(L()[rows[r]]);
            f.resize(8);
            bool turn = comma;
            for (const size_t k : {6, 7}) { const std::string t = deckscan::upper(deckscan::trim(f[k])); turn = turn || t != deckscan::trim(f[k]); f[k] = t; }
            if (!turn) continue;
            lineOf(b, rows[r]) = rowOf(f, width(b));
            rewrites_.push_back(B(b).keyword + " 의 PSET 을 대문자 · 고정폭으로");
        }
    }
    bool used = false;
    for (size_t b = 0; b < out_.size(); ++b) {
        if (!out_[b].keep || !starts(B(b).keyword, "*CONTACT_") || tieName(nameNow(b))) continue;
        const auto c = contactOf(b, true);
        if (c.empty() || c[0].cardLine[1] < 0) continue;
        const size_t line = B(b).begin + static_cast<size_t>(c[0].cardLine[1]);
        std::string l = lineNow(b, line);
        const int w = width(b);
        const auto f = cardcut::cut(l, w).f;
        const double fs = realOf(f, 0);
        if (fs != -1 && fs != -2 && fs != 2) continue;
        std::string why;
        std::vector<std::string> now(3);               // FS · FD · DC
        const int fd = idOf(f, 1);
        const auto t = tables.size() == 1 ? tables.begin() : tables.find(fd);
        if (fs == -1) why = "파트마다의 마찰(FS −1 — *PART_CONTACT)은 읽히지 않는다";
        else if (fs == 2) why = "압력과 속도의 표(FS 2 · FD " + std::to_string(fd) + ")로 적은 마찰은 읽히지 않는다";
        else if (tables.empty()) why = std::string(kDeckFault) + "FS −2 가 가리키는 마찰표(*DEFINE_FRICTION)가 덱에 없다";
        else if (t == tables.end()) why = std::string(kDeckFault) + "FD 가 가리키는 마찰표 " + std::to_string(fd) + " 이 덱에 없다";
        else if (!out_[t->second[0]].keep) why = "FS −2 가 가리키는 마찰표 " + std::to_string(t->first) + " 을 옮기지 못했다";
        else {
            const size_t q = t->second[0];
            const auto rows = cardsOf(q);
            const bool pairs = t->second.size() > 1 || std::any_of(rows.begin() + 1, rows.end(), [&](size_t r) { return !isCut(q, r); });
            if (pairs && !used && t->second.size() == 1) { used = true; continue; }
            const auto g = cut(q, rows[0]);
            for (size_t k = 0; k < 3; ++k) now[k] = newnoderefs::realField(realOf(g, k + 1), w);
            const std::string name = "마찰표 " + std::to_string(t->first);
            if (pairs) led.mark(static_cast<int>(b), Cls::Dropped, name + " 의 파트 짝마다의 마찰은 옮기지 못했다 — starter 는 마찰표를 접촉 하나에만 건다. 표의 기본값(FS_D · FD_D · DC_D)을 접촉에 적었다");
            else led.mark(static_cast<int>(b), Cls::Exact, name + " 에는 파트 짝이 없어 표의 값(FS_D · FD_D · DC_D)을 접촉에 적었다");
        }
        if (!why.empty()) led.mark(static_cast<int>(b), Cls::Dropped, why + " — 마찰 없이 적었다" + (fs == 2 ? "(그대로면 마찰계수가 2 가 된다)" : ""));
        for (size_t k = 0; k < 3; ++k) l = kw_setField(l, static_cast<int>(k) * w, w, now[k].empty() ? "0.0" : now[k]);
        lineOf(b, line) = l;
        rewrites_.push_back(B(b).keyword + " 의 FS " + real(fs) + " 을 " + (now[0].empty() ? "마찰 없음" : "마찰표의 기본값") + "으로");
    }
}

// 남기는 *DATABASE_HISTORY_NODE · _SOLID 의 번호가 낸 파일에 없으면 starter 가 멈춘다(오류 78 · 69 — 셸 · 보는 지나간다. 재 봄). 그 칸을 0 으로, ID 줄마다의 꼴은 줄째 뺀다.
// _NODE_SET 은 세트의 절점마다 같다 — 있는 절점만 담은 세트로 바꾼다
void OrWriter::histories(Ledger& led) {
    std::unordered_set<int> solids;
    for (size_t b = 0; b < out_.size(); ++b) {
        const std::string& kw = B(b).keyword;
        const bool id = endsWith(kw, "_ID"), node = starts(kw, "*DATABASE_HISTORY_NODE"), set = kw == "*DATABASE_HISTORY_NODE_SET";
        if (!out_[b].keep || (!node && !starts(kw, "*DATABASE_HISTORY_SOLID")) || (!set && kw.find("_SET") != std::string::npos)) continue;
        const auto there = [&](int n) { return node ? m_.node(n) || m_.joinedKept.count(n) : solids.count(n) != 0; };
        if (!node && solids.empty())
            for (size_t i = 0; i < m_.elems.size(); ++i)
                if (const Elem& e = m_.elems[i]; e.family == Family::Solid && !flow_.count(e.pid) && !(m_.cards[i].line >= 0 && isCut(static_cast<size_t>(e.block), static_cast<size_t>(m_.cards[i].line)))) solids.insert(e.id);
        size_t gone = 0, left = 0;
        int first = 0;
        for (const size_t j : dataOf(b)) {
            const auto f = cut(b, j);
            size_t here = 0;
            for (size_t k = 0; k < (id ? std::min<size_t>(f.size(), 1) : f.size()); ++k) {
                const int n = idOf(f, k);
                if (n <= 0) continue;
                if (set) {
                    const std::vector<int>* ids = nodesOf(n);
                    std::vector<int> in;
                    if (ids) for (int v : *ids) { if (there(v)) in.push_back(v); else if (!gone++) first = v; }
                    const bool all = !ids || in.size() == ids->size();
                    if (all || !in.empty()) ++here;
                    if (all) continue;
                    const int sid = in.empty() ? 0 : fresh(setIds_);
                    if (sid) addNodeSet(sid, "export_solver: nodes of set " + std::to_string(n) + " that are in this file", in);
                    setCell(b, j, k, std::to_string(sid));
                    continue;
                }
                if (there(n)) { ++here; continue; }
                if (!gone++) first = n;
                if (!id) setCell(b, j, k, "0");
            }
            left += here;
            if (!here && gone) cutLines(b, {j});
        }
        if (!gone) continue;
        const std::string why = std::string("낸 파일에 없는 ") + (node ? "절점 " : "요소 ") + std::to_string(first) + " 등 " + std::to_string(gone) + " 개";
        led.unused(static_cast<int>(b), "출력 요청이다 — " + (left ? why + "를 뺀 나머지는 그대로 두었다" : why + "만 가리켜 뺐다"));
        if (!left) leaveOut(b, "what it asks for is not in this file");
    }
}

// ── 국소 축과 상자 ──────────────────────────────────────────────────────────

// 다른 좌표계 위에 정의한 좌표계 · 벡터(*DEFINE_COORDINATE_SYSTEM 의 CIDL — Vol_I 128831 · *DEFINE_VECTOR 의 CID) — starter 는 그 칸을 읽지 않고 전역 좌표로 본다(재 봄).
// 전역 좌표로 고쳐 적는다. 축을 정하지 못하면 뺀다 — 그것을 쓰는 카드는 refs 가 뺀다
void OrWriter::definedAxes(Ledger& led) {
    std::unique_ptr<DeckRefs> deck;
    for (size_t b = 0; b < out_.size(); ++b) {
        const std::string kw = bareTitle(B(b).keyword);
        if (!out_[b].keep || (kw != "*DEFINE_COORDINATE_SYSTEM" && kw != "*DEFINE_VECTOR")) continue;
        const int bi = static_cast<int>(b);
        for (const Card& c : definitions(b).second) {
            const int id = idOf(cut(b, c.line), 0), cid = idOf(cut(b, c.line), 7);
            if (!cid || isCut(b, c.line)) continue;
            if (!deck) deck = std::make_unique<DeckRefs>(m_, led);
            Frame a;
            Vec3 o{{0, 0, 0}};
            std::string why;
            if (!deck->frame(cid, a, why, &o)) {
                cutLines(b, c.all);
                led.mark(bi, Cls::Dropped, std::to_string(id) + " 의 바탕 좌표계(" + (kw == "*DEFINE_VECTOR" ? "CID " : "CIDL ") + std::to_string(cid) + ")의 축을 정하지 못해 뺐다 — " + why);
                continue;
            }
            for (size_t p = 0; p < 3; ++p) {           // 점마다 세 칸 — 좌표계의 셋째 점(XP YP ZP)은 둘째 줄에 있다
                const size_t line = p < 2 ? c.line : c.all.size() > 1 ? c.all[1] : L().size(), at = p < 2 ? 1 + 3 * p : 0;
                if (line == L().size()) break;
                const auto f = cut(b, line);
                const Vec3 v{{realOf(f, at), realOf(f, at + 1), realOf(f, at + 2)}};
                const double size = std::sqrt(dot(v, v)) + std::sqrt(dot(o, o));
                for (size_t k = 0; k < 3; ++k) {
                    const double x = o[k] + v[0] * a[0][k] + v[1] * a[1][k] + v[2] * a[2][k];
                    setCell(b, line, at + k, newnoderefs::realField(std::fabs(x) < 1e-12 * size ? 0.0 : x, width(b)));
                }
            }
            setCell(b, c.line, 7, "0");
            led.mark(bi, Cls::Exact, std::to_string(id) + " 의 점을 좌표계 " + std::to_string(cid) + " 에서 전역 좌표로 고쳐 적었다(그 칸은 읽히지 않는다)");
            rewrites_.push_back(kw + " " + std::to_string(id) + " 의 점을 전역 좌표로");
        }
        if (allCut(b)) leaveOut(b, "its base coordinate system could not be read");
    }
}

// 회전 하중 — 엔진은 늘 Z 축으로 돌린다. 회전 중심은 CID 가 없을 때만, 좌표계는 *DEFINE_COORDINATE_SYSTEM · _NODES 로 적은 것만 읽힌다(재 봄 2026-12-23). 그 밖은 Z 축이 도는 축이고
// 원점이 회전 중심인 좌표계를 새로 지어 _RZ 로 적는다(2026-12-26)
void OrWriter::spin(size_t b, size_t line, Ledger& led) {
    const std::string& kw = B(b).keyword;
    const int bi = static_cast<int>(b);
    const size_t axis = kw == "*LOAD_BODY_RX" ? 0 : kw == "*LOAD_BODY_RY" ? 1 : 2;
    const auto f = cut(b, line);
    const int cid = idOf(f, 6);
    Vec3 o{{realOf(f, 3), realOf(f, 4), realOf(f, 5)}};
    const bool off = dot(o, o) > 0;
    bool vector = false;
    for (size_t d = 0; d < out_.size() && cid; ++d)
        if (starts(B(d).keyword, "*DEFINE_COORDINATE_VECTOR")) for (const Card& c : definitions(d).second) vector = vector || idOf(cut(d, c.line), 0) == cid;
    if (axis == 2 && !vector && !(cid && off)) return;
    if (cid && off) {                                  // 매뉴얼은 중심을 어느 좌표로 적는지 말하지 않는다(Vol_I 33-27)
        led.drop(bi, "좌표계(CID " + std::to_string(cid) + ") 안의 회전 중심(XC · YC · ZC)은 읽히지 않는다 — 좌표계의 원점을 지나는 축으로 돈다");
        return leaveOut(b, "its axis of rotation would move");
    }
    Frame a{{{{1, 0, 0}}, {{0, 1, 0}}, {{0, 0, 1}}}};
    if (std::string why; cid && !DeckRefs(m_, led).frame(cid, a, why, &o)) {
        led.drop(bi, "도는 축을 정하지 못했다 — " + why);
        return leaveOut(b, "its axis of rotation could not be found");
    }
    const long long id = fresh(coords_);
    const double size = std::max(1.0, std::sqrt(dot(o, o)));      // 원점에서 떨어진 만큼 멀리 잡는다 — 칸에 들며 잘린 자리가 축을 틀지 않게
    std::vector<std::string> one = {std::to_string(id)}, two;
    for (const double v : o) one.push_back(newnoderefs::realField(v, 20));
    for (size_t k = 0; k < 3; ++k) one.push_back(newnoderefs::realField(o[k] + size * a[(axis + 1) % 3][k], 20));
    for (size_t k = 0; k < 3; ++k) two.push_back(newnoderefs::realField(o[k] + size * a[(axis + 2) % 3][k], 20));
    addCopied({"*DEFINE_COORDINATE_SYSTEM", rowOf(one, 20), rowOf(two, 20)}, 20);
    if (axis != 2) rename(b, "*LOAD_BODY_RZ");
    if (off) for (size_t k = 3; k < 6; ++k) setCell(b, line, k, "0.0");
    setCell(b, line, 6, std::to_string(id));
    led.mark(bi, Cls::Exact, "도는 축이 Z 축인 새 좌표계 " + std::to_string(id) + (axis == 2 ? " 에 걸었다 — *DEFINE_COORDINATE_VECTOR 로 적은 좌표계는 이 하중에서 읽히지 않는다" : " 위의 *LOAD_BODY_RZ 로 적었다 — 엔진은 늘 Z 축으로 돌린다"));
    rewrites_.push_back(kw + " 를 새 좌표계 " + std::to_string(id) + " 위의 *LOAD_BODY_RZ 로");
}

// 회전 하중이 둘 넘게 함께 걸린 덱 — LS-DYNA 의 힘은 각속도 벡터의 ω×(ω×r) 이고(Vol_I 33-28) 엔진은 카드마다 따로 더한다(재 봄 2026-12-26). 두 축의 각속도가 곱해진 항이 빠진다
void OrWriter::spinsTogether(Ledger& led) {
    std::vector<int> all;
    for (size_t b = 0; b < out_.size(); ++b) if (out_[b].keep && starts(B(b).keyword, "*LOAD_BODY_R")) all.push_back(static_cast<int>(b));
    if (all.size() > 1)
        for (const int b : all) led.mark(b, Cls::Approx, "회전 하중이 여럿이고 엔진은 하나씩 따로 더한다 — LS-DYNA 의 힘은 각속도 벡터의 ω×(ω×r) 이라 두 축의 각속도가 곱해진 항이 빠진다. 도는 방향이 Z 축인 좌표계 위의 *LOAD_BODY_RZ 하나로 합쳐 적으면 같다");
}

// 절점 변환 하나 — 틀리게 읽히면 그 까닭. ROTATE 의 두 POINT 는 앞의 변환을 모두 따라간 자리에 있는데(Vol_I 154478) starter 는 적힌 자리를 쓰고, POINT 가 하나라도 있으면
// 축을 바로 적은 ROTATE 의 앞 두 칸까지 POINT 의 번호로 본다(convertdefinetransform.cxx:212-275 — 절점 좌표로 재 봄). 따라간 자리를 셈해 축을 바로 적는다 — 정수 부분이 0 인
// 칸은 번호로 보지 않으므로 방향의 길이는 0.5 다
std::string OrWriter::transformation(size_t b, const Card& c, Ledger& led) {
    const int w = width(b);
    std::map<int, Vec3> points;
    Frame r{{{{1, 0, 0}}, {{0, 1, 0}}, {{0, 0, 1}}}};  // 여기까지의 변환 — x' = r x + s
    Vec3 s{{0, 0, 0}};
    std::string byNodes;                               // 절점으로 정한 변환을 지났다 — 자리를 셈하지 못한다
    size_t moves = 0, turned = 0;
    const bool any = std::any_of(c.all.begin() + 1, c.all.end(), [&](size_t j) { return deckscan::trim(cut(b, j)[0]) == "POINT"; });
    auto at = [&](const Vec3& p) { return Vec3{{dot(r[0], p) + s[0], dot(r[1], p) + s[1], dot(r[2], p) + s[2]}}; };
    auto then = [&](const Frame& q, const Vec3& t) {
        const Frame old = r;
        const Vec3 o = s;
        for (size_t i = 0; i < 3; ++i) {
            for (size_t j = 0; j < 3; ++j) r[i][j] = q[i][0] * old[0][j] + q[i][1] * old[1][j] + q[i][2] * old[2][j];
            s[i] = dot(q[i], o) + t[i];
        }
    };
    for (size_t i = 1; i < c.all.size(); ++i) {
        const auto g = cut(b, c.all[i]);
        const std::string op = deckscan::trim(g[0]);
        auto xyz = [&](size_t k) { return Vec3{{realOf(g, k), realOf(g, k + 1), realOf(g, k + 2)}}; };
        if (op == "POINT") { points[idOf(g, 1)] = xyz(2); continue; }
        if (op == "TRANSL") then({{{{1, 0, 0}}, {{0, 1, 0}}, {{0, 0, 1}}}}, xyz(1));
        else if (op == "SCALE") {
            Vec3 k = xyz(1);
            for (double& x : k) if (x == 0) x = 1;
            then({{{{k[0], 0, 0}}, {{0, k[1], 0}}, {{0, 0, k[2]}}}}, {{0, 0, 0}});
        } else if (op == "ROTATE" || op == "MIRROR") {
            Vec3 p = xyz(op == "ROTATE" ? 4 : 1), d = xyz(op == "ROTATE" ? 1 : 4);
            double angle = realOf(g, 7);
            if (op == "MIRROR") for (size_t k = 0; k < 3; ++k) d[k] -= p[k];
            else if (p == Vec3{{0, 0, 0}} && angle == 0 && (idOf(g, 1) <= 0 || idOf(g, 2) <= 0 || realOf(g, 3) == 0)) {      // 어느 꼴로 읽어도 각이 0 이다 — 제자리
                if (any) lineOf(b, c.all[i]) = rowOf({"TRANSL", "0.0", "0.0", "0.0"}, w);      // starter 는 앞 두 칸을 POINT 번호로 읽는다
                ++moves;
                continue;
            } else if (p == Vec3{{0, 0, 0}} && angle == 0) {
                const auto from = points.find(idOf(g, 1)), to = points.find(idOf(g, 2));
                if (from == points.end() || to == points.end()) return std::string(kDeckFault) + "ROTATE 앞에 POINT " + std::to_string(idOf(g, from == points.end() ? 1 : 2)) + " 이 없다";
                if (!byNodes.empty()) return "POINT 를 앞의 변환으로 옮기지 않는데, 앞의 " + byNodes + " 은 절점으로 정한 것이라 옮긴 자리를 미리 셈하지 못했다";
                p = at(from->second);
                d = at(to->second);
                for (size_t k = 0; k < 3; ++k) d[k] -= p[k];
                angle = realOf(g, 3);
            }
            const double size = std::sqrt(dot(d, d));
            if (size == 0) return std::string(kDeckFault) + op + " 의 방향이 0 이다";
            for (double& x : d) x /= size;
            const bool mirror = op == "MIRROR";
            const double t = angle * std::acos(-1.0) / 180, co = mirror ? 1 : std::cos(t), si = mirror ? 0 : std::sin(t), k = mirror ? -2 : 1 - co;
            Frame q;
            for (size_t m = 0; m < 3; ++m) for (size_t n = 0; n < 3; ++n) q[m][n] = (m == n ? co : 0) + k * d[m] * d[n];
            q[0][1] -= si * d[2]; q[1][0] += si * d[2]; q[2][0] -= si * d[1]; q[0][2] += si * d[1]; q[1][2] -= si * d[0]; q[2][1] += si * d[0];
            then(q, {{p[0] - dot(q[0], p), p[1] - dot(q[1], p), p[2] - dot(q[2], p)}});
            if (any && !mirror) {
                std::vector<std::string> f{op};
                for (const double x : d) f.push_back(newnoderefs::realField(std::fabs(x) < 1e-12 ? 0.0 : 0.5 * x, w));
                for (const double x : p) f.push_back(newnoderefs::realField(x, w));
                f.push_back(newnoderefs::realField(angle, w));
                lineOf(b, c.all[i]) = rowOf(f, w);
                ++turned;
            }
        } else if (op == "ROTATE3NA" && idOf(g, 3) != idOf(g, 1)) return "ROTATE3NA 의 축을 N3 가 아니라 N1 을 지나게 놓는다";
        else if (op == "TRANSL2ND" && realOf(g, 3) == 0) return "TRANSL2ND 의 거리 0 을 두 절점의 거리로 보지 않는다";
        else if (op == "POS6P" && moves) return "앞의 변환이 있는 POS6P 의 점을 적힌 자리에 둔다(Vol_I 는 POINT 도 앞의 변환으로 옮긴다)";
        else if (oneOf(op, {"ROTATE3NA", "TRANSL2ND", "POS6P", "POS6N"})) byNodes = op;
        else return "변환 " + op + " 을 읽지 않는다";
        ++moves;
    }
    if (turned) {
        led.mark(static_cast<int>(b), Cls::Exact, "변환 " + std::to_string(idOf(cut(b, c.line), 0)) + " 의 ROTATE " + std::to_string(turned) + " 개에 축을 바로 적었다 — POINT 의 자리는 앞의 변환까지 셈한 것이다");
        rewrites_.push_back(B(b).keyword + " 의 ROTATE 에 축을 바로");
    }
    return "";
}

// starter 가 틀리게 읽는 스프링 방향과 절점 변환을 뺀다 — 그것을 쓰는 카드는 refs 가 말한다. 스프링 방향은 전역 X 에 수직인 벡터 · 딱 (1, 0, 0) · 두 절점을 잇는 방향만 바르고
// (convertsystems.cxx:190-276 — 엔진으로 재 봄), 변환은 MATRIX 를 말없이 건너뛰고 ROTATE3NA 의 축을 늘 N1 에 두며 TRANSL2ND 의 거리 0 을 두 절점의 거리로 보지 않는다(절점 좌표로 재 봄)
void OrWriter::misread(Ledger& led) {
    for (size_t b = 0; b < out_.size(); ++b) {
        const auto [k, cards] = definitions(b);
        if (!out_[b].keep || (k != 'o' && k != 't')) continue;
        for (const Card& c : cards) {
            if (isCut(b, c.line)) continue;
            const auto f = cut(b, c.line);
            std::string why;
            if (k == 't') why = transformation(b, c, led);
            else if (const long long iop = intOf(f, 1); iop == 2) {
                const Node *p = m_.node(idOf(f, 5)), *q = m_.node(idOf(f, 6));
                if (!p || !q) why = std::string(kDeckFault) + "절점 " + std::to_string(idOf(f, p ? 6 : 5)) + " 이 덱에 없다";
                else if (const bool along = p->y == q->y && p->z == q->z; p->x == (along ? 0 : -1) && p->y == (along ? -1 : 0) && p->z == 0) why = "첫 절점이 (" + std::string(along ? "0, -1" : "-1, 0") + ", 0) 에 있으면 이 방향을 읽지 않는다";
            } else if (iop) why = "IOP " + std::to_string(iop) + "(벡터에 수직인 면 안의 방향)은 읽지 않는다";
            else {
                const Vec3 t{{realOf(f, 2), realOf(f, 3), realOf(f, 4)}};
                const double side = std::hypot(t[1], t[2]);
                if (side == 0 && t[0] == 0) why = std::string(kDeckFault) + "방향 벡터가 0 이다";
                else if (t[0] > 0 && side <= 1e-6 * t[0]) { if (t[0] != 1 || side != 0) for (size_t i = 0; i < 3; ++i) setCell(b, c.line, 2 + i, i ? "0.0" : "1.0"); }
                else if (std::fabs(t[0]) > 1e-6 * side) why = "전역 X 축에 비스듬하거나 -X 쪽인 벡터를 다른 방향으로 놓는다";
            }
            if (why.empty()) continue;
            cutLines(b, c.all);
            led.mark(static_cast<int>(b), Cls::Dropped, (k == 't' ? "변환 " : "스프링 방향 ") + std::to_string(idOf(f, 0)) + " 을 뺐다 — " + (starts(why, kDeckFault) ? "" : "starter 는 ") + why);
        }
        if (allCut(b)) leaveOut(b, "the starter would read it wrong");
    }
}

// *INITIAL_VELOCITY_NODE 의 ICID(Vol_I 192174)와 벽 · 초기 속도의 BOXID(221571)는 읽히지 않는다 — 전역 성분과 절점 세트로 고쳐 적는다
void OrWriter::localAxes(Ledger& led) {
    std::unique_ptr<DeckRefs> made;
    auto deck = [&]() -> DeckRefs& { if (!made) made = std::make_unique<DeckRefs>(m_, led); return *made; };
    bool moved = false;                                // 절점을 옮기는 카드가 남았다 — 모델의 좌표는 옮기기 앞의 것이다
    for (size_t b = 0; b < out_.size(); ++b) moved = moved || (out_[b].keep && B(b).keyword == "*NODE_TRANSFORM");
    for (size_t b = 0; b < out_.size(); ++b) {
        if (!out_[b].keep) continue;
        const int bi = static_cast<int>(b);
        const std::string kw = bare(B(b).keyword);
        const auto rows = cardsOf(b);
        if (rows.empty()) continue;
        if (kw == "*INITIAL_VELOCITY_NODE") {
            for (const size_t r : rows) {
                const auto f = cut(b, r);
                const int cid = idOf(f, 7);
                if (!cid || isCut(b, r)) continue;
                Frame a;
                std::string why;
                if (!deck().frame(cid, a, why)) {
                    cutLines(b, {r});
                    led.mark(bi, Cls::Dropped, "ICID " + std::to_string(cid) + " 의 축을 정하지 못해 줄을 뺐다 — " + why);
                    continue;
                }
                for (size_t t = 1; t <= 4; t += 3) {
                    const Vec3 v{{realOf(f, t), realOf(f, t + 1), realOf(f, t + 2)}};
                    const double size = std::sqrt(dot(v, v));
                    if (size == 0) continue;
                    for (size_t k = 0; k < 3; ++k) {
                        const double x = v[0] * a[0][k] + v[1] * a[1][k] + v[2] * a[2][k];
                        setCell(b, r, t + k, newnoderefs::realField(std::fabs(x) < 1e-12 * size ? 0.0 : x, width(b)));
                    }
                }
                setCell(b, r, 7, "0");
                led.mark(bi, Cls::Exact, "좌표계 " + std::to_string(cid) + " 의 성분을 전역 성분으로 고쳐 적었다(ICID 는 읽히지 않는다)");
            }
            if (allCut(b)) leaveOut(b, "its coordinate system could not be read");
            continue;
        }
        const bool wall = starts(kw, "*RIGIDWALL_");
        if (!wall && kw != "*INITIAL_VELOCITY") continue;
        const auto each = wall ? walls(b) : std::vector<Card>{{rows[0], rows}};
        for (const Card& c : each) {
            const auto f = cut(b, c.line);
            const int box = idOf(f, 2), nsid = idOf(f, 0), ex = idOf(f, 1);
            if (!box || isCut(b, c.line)) continue;
            std::array<double, 6> a{};
            std::string why;
            auto nodesOf = [&](int sid) -> const std::vector<int>* {
                if (const auto it = nodeSets_.find(sid); it != nodeSets_.end()) return &it->second;
                const Set* s = modelSet(Set::Kind::Node, sid);
                if (!s) why = "세트 " + std::to_string(sid) + " 의 멤버를 정하지 못했다";
                return s ? &s->ids : nullptr;
            };
            const std::vector<int>*in = nsid ? nodesOf(nsid) : nullptr, *no = wall && ex ? nodesOf(ex) : nullptr;
            std::vector<int> ids;
            if (moved) why = "*NODE_TRANSFORM 이 절점을 옮겨 상자 안의 절점을 정하지 못한다";
            if (why.empty() && deck().box(box, a, why))
                for (const Node& n : m_.nodes)
                    if (n.x >= a[0] && n.x <= a[1] && n.y >= a[2] && n.y <= a[3] && n.z >= a[4] && n.z <= a[5] && (!in || std::binary_search(in->begin(), in->end(), n.id)) &&
                        (!no || !std::binary_search(no->begin(), no->end(), n.id))) ids.push_back(n.id);
            if (ids.empty()) {
                const std::string say = why.empty() ? "상자 " + std::to_string(box) + " 안에 걸릴 절점이 없다 — 카드를 뺐다" : "BOXID " + std::to_string(box) + " 을 풀지 못해 카드를 뺐다 — " + why;
                if (each.size() > 1) { cutLines(b, c.all); led.mark(bi, Cls::Dropped, say); continue; }
                led.drop(bi, say);
                leaveOut(b, "its box could not be written");
                continue;
            }
            const int sid = fresh(setIds_);
            addNodeSet(sid, "export_solver: nodes in box " + std::to_string(box), ids);
            nodeSets_[sid] = ids;
            setCell(b, c.line, 0, std::to_string(sid));
            if (wall) setCell(b, c.line, 1, "0");
            setCell(b, c.line, 2, "0");
            led.mark(bi, Cls::Exact, "상자 " + std::to_string(box) + " 안의 절점을 세트 " + std::to_string(sid) + " 로 적었다(BOXID 는 읽히지 않는다)");
            rewrites_.push_back(kw + " 의 BOXID " + std::to_string(box) + " 을 절점 세트 " + std::to_string(sid) + " 로");
        }
        if (allCut(b)) leaveOut(b, "its box could not be written");
    }
}

// ── 강체 절점 ───────────────────────────────────────────────────────────────

// 강체에 적은 질량 · 무게중심 · 관성(*PART_INERTIA · *CONSTRAINED_NODAL_RIGID_BODY_INERTIA) — starter 는 무게중심이 (0, 0, 0)이면 적지 않은 것으로 읽어 메시의 질량을 더하고, NODEID 의 절점은
// 강체 밖으로 빼며 그 절점의 질량을 더한다. 파트에서는 관성의 축을 CID 로만 읽는다(모두 재 봄)
void OrWriter::inertias(Ledger& led) {
    std::set<long long> axes;                          // 낸 파일의 좌표계
    std::set<int> leads;                               // 관성을 적은 강체 파트
    for (size_t b = 0; b < out_.size(); ++b)
        if (out_[b].keep) if (const auto [k, cards] = definitions(b); k == 'c') for (const Card& c : cards) if (!isCut(b, c.line)) axes.insert(intOf(cut(b, c.line), 0));
    for (size_t b = 0; b < out_.size(); ++b) {
        const std::string kw = bare(B(b).keyword);
        const bool part = starts(kw, "*PART"), spc = kw.find("_SPC") != std::string::npos;
        if (!out_[b].keep || kw.find("_INERTIA") == std::string::npos || (!part && !starts(kw, "*CONSTRAINED_NODAL_RIGID_BODY"))) continue;
        const int bi = static_cast<int>(b), w = width(b);
        for (const Card& c : part ? partCards(b) : nodalBodies(b)) {
            const size_t at = static_cast<size_t>(std::find(c.all.begin(), c.all.end(), c.line) - c.all.begin()) + (spc ? 2 : 1);
            if (isCut(b, c.line) || at >= c.all.size()) continue;
            if (part) {
                const auto p = m_.parts.find(idOf(cut(b, c.line), 0));
                if (p == m_.parts.end() || !rigidPart(p->second)) continue;      // 강체에만 쓰는 값이다
                leads.insert(p->first);
            }
            const size_t line = c.all[at];
            const auto f = cut(b, line);
            std::array<double, 3> x{{realOf(f, 0), realOf(f, 1), realOf(f, 2)}};
            if (const int id = idOf(f, 5)) {
                if (const Node* n = m_.node(id)) {
                    x = {{n->x, n->y, n->z}};
                    for (size_t k = 0; k < 3; ++k) setCell(b, line, k, newnoderefs::realField(x[k], w));
                    led.mark(bi, Cls::Exact, "무게중심을 절점 " + std::to_string(id) + " 의 좌표로 적었다(NODEID 로 두면 그 절점의 질량이 더해진다)");
                } else led.mark(bi, Cls::Dropped, std::string(kDeckFault) + "무게중심의 절점 " + std::to_string(id) + " 이 덱에 없다 — XC · YC · ZC 를 쓴다");
                setCell(b, line, 5, "0");
            }
            if (x[0] == 0 && x[1] == 0 && x[2] == 0) {
                setCell(b, line, 0, "1.0E-20");
                led.mark(bi, Cls::Exact, "원점의 무게중심을 1E-20 으로 적었다(모두 0 이면 적지 않은 것으로 읽혀 메시의 질량이 더해진다)");
            }
            if (idOf(f, 4) != 1) continue;             // 관성의 축 — 둘째 줄 다음다음의 카드
            const size_t row = at + 3 < c.all.size() ? c.all[at + 3] : 0;
            const auto g = row ? cut(b, row) : std::vector<std::string>();
            const int cid = idOf(g, 6);
            if (cid && axes.count(cid)) continue;
            const Vec3 a{{realOf(g, 0), realOf(g, 1), realOf(g, 2)}}, p{{realOf(g, 3), realOf(g, 4), realOf(g, 5)}}, z = cross(a, p);
            if (!cid && dot(z, z) > 1e-12 * dot(a, a) * dot(p, p)) {
                if (!part) continue;                   // 절점 강체의 두 벡터는 읽힌다(재 봄)
                const long long id = fresh(coords_);
                std::vector<std::string> v = {std::to_string(id)};
                for (size_t k = 0; k < 6; ++k) v.push_back(deckscan::trim(g[k]).empty() ? "0.0" : deckscan::trim(g[k]));
                addCopied({"*DEFINE_COORDINATE_VECTOR", rowOf(v, w)}, fieldWidth(b));
                setCell(b, row, 6, std::to_string(id));
                led.mark(bi, Cls::Exact, "관성의 축(XL · YL · ZL · XLIP · YLIP · ZLIP)을 좌표계 " + std::to_string(id) + " 로 적었다(벡터는 읽히지 않는다)");
                continue;
            }
            if (row) setCell(b, row, 6, "0");
            led.mark(bi, Cls::Dropped, (cid ? (coords_.count(cid) ? "옮기지 못한 " : kDeckFault) + std::string("좌표계 ") + std::to_string(cid) + (coords_.count(cid) ? "" : " 이 덱에 없다") : std::string(kDeckFault) + "IRCS 가 1 인데 축을 정하는 두 벡터가 없거나 나란하다") + " — 관성 텐서가 전역 축의 것으로 읽힌다");
        }
    }
    for (size_t b = 0; b < out_.size() && !leads.empty(); ++b)
        if (out_[b].keep && starts(B(b).keyword, "*CONSTRAINED_RIGID_BODIES"))
            for (const size_t r : cardsOf(b)) if (const auto f = cut(b, r); !isCut(b, r) && idOf(f, 2) == 1 && leads.count(idOf(f, 0)))
                led.mark(static_cast<int>(b), Cls::Dropped, "IFLAG 1 은 읽히지 않는다 — 파트 " + std::to_string(idOf(f, 0)) + " 의 *PART_INERTIA 값에 합친 강체의 질량과 관성이 더해지지 않는다");
}

void OrWriter::rigidBodies() {
    std::map<int, std::set<int>> nodes;                // PID → 절점
    std::map<int, int> up;                             // *CONSTRAINED_RIGID_BODIES — PIDC → PIDL
    for (const auto& [pid, p] : m_.parts) if (rigidPart(p)) nodes[pid];
    for (const Elem& e : m_.elems) if (const auto it = nodes.find(e.pid); it != nodes.end()) it->second.insert(m_.nodesOf(e), m_.nodesOf(e) + e.n);
    auto addSet = [&](int pid, int sid) {
        const auto own = nodeSets_.find(sid);
        const Set* s = modelSet(Set::Kind::Node, sid);
        if (own != nodeSets_.end()) nodes[pid].insert(own->second.begin(), own->second.end());
        else if (s) nodes[pid].insert(s->ids.begin(), s->ids.end());
    };
    for (size_t b = 0; b < out_.size(); ++b) {
        if (!out_[b].keep) continue;
        const std::string kw = bare(B(b).keyword);
        if (starts(kw, "*CONSTRAINED_NODAL_RIGID_BODY"))
            for (const Card& c : nodalBodies(b)) {
                const auto f = cut(b, c.line);
                const int pid = idOf(f, 0), sid = idOf(f, 2);
                if (!isCut(b, c.line)) addSet(pid, sid ? sid : pid);              // NSID 0 은 PID 를 세트 번호로 쓴다(Vol_I *CONSTRAINED_NODAL_RIGID_BODY)
            }
        else if (kw == "*CONSTRAINED_EXTRA_NODES_SET" || kw == "*CONSTRAINED_EXTRA_NODES_NODE" || kw == "*CONSTRAINED_RIGID_BODIES")
            for (const size_t r : cardsOf(b)) {
                const auto f = cut(b, r);
                const int pid = idOf(f, 0), x = idOf(f, 1);
                if (isCut(b, r) || !nodes.count(pid)) continue;
                if (kw == "*CONSTRAINED_RIGID_BODIES") up[x] = pid;
                else if (endsWith(kw, "_SET")) addSet(pid, x);
                else nodes[pid].insert(x);
            }
    }
    std::map<int, std::set<int>> whole;                // 이끄는 PID → 합친 절점
    std::map<int, int> lead;
    for (const auto& [pid, n] : nodes) {
        int top = pid;
        for (size_t k = 0; k <= up.size() && up.count(top); ++k) top = up[top];
        lead[pid] = top;
        whole[top].insert(n.begin(), n.end());
    }
    for (const auto& [top, n] : whole) {
        if (n.empty()) continue;
        const int at = static_cast<int>(bodies_.size());
        Body body;
        body.lead = top;
        body.nodes.assign(n.begin(), n.end());
        for (const int x : body.nodes) bodyOf_.emplace(x, at);
        for (const auto& [pid, t] : lead) if (t == top) leadOf_[pid] = at;
        bodies_.push_back(body);
    }
}

// 두 절점의 점용접(*CONSTRAINED_SPOTWELD — Vol_I 10-210) → 절점 둘의 세트와 *CONSTRAINED_GENERALIZED_WELD_SPOT(힘으로 끊어지는 강체). starter 가 바꾸는 꼴은 단위에서 어림한 강성의 스프링이라
// *CONTROL_UNITS 가 없으면 멈추고(오류 2000 · 200041), 있어도 무르게 늘어져 0.50 ms 에 끊어질 용접이 0.69 ms 에 끊어졌다. 바꾼 꼴은 0.50 ms 다(엔진으로 재 봄 2026-12-26)
void OrWriter::spotWelds(Ledger& led) {
    // 절점 하나가 강체 둘에 들면 starter 는 뒤의 것을 걸지 않는다(경고 1026 뿐 — 용접이 말없이 사라진다. 재 봄)
    auto shared = [&](const std::vector<int>& ids) -> std::string {
        for (const int n : ids)
            if (const auto it = bodyOf_.find(n); it != bodyOf_.end())
                return std::string(kDeckFault) + "절점 " + std::to_string(n) + " 이 " + (bodies_[static_cast<size_t>(it->second)].weld == Weld::No ? "강체" : "다른 점용접") + "에도 들어 있다 — 절점 하나는 강체 둘에 들 수 없다(Vol_I 10-212 주석 1)";
        return {};
    };
    // 용접도 강체다 — 그 절점을 가리키는 구속 · 강제 운동 · 속도 · 중력을 rigidSets 가 가른다. 적지 않으면 그 카드가 말없이 사라진다(고정한 판이 42 mm 날아갔다 — 재 봄)
    auto hold = [&](std::vector<int> ids, int set, double sn, double ss) {
        std::sort(ids.begin(), ids.end());
        for (const int n : ids) bodyOf_.emplace(n, static_cast<int>(bodies_.size()));
        bodies_.push_back({0, set, std::move(ids), ss > 0 ? Weld::Shears : sn > 0 ? Weld::Pulls : Weld::Holds});
    };
    for (size_t b = 0; b < out_.size(); ++b) {
        const std::string& kw = B(b).keyword;
        const int bi = static_cast<int>(b);
        if (!out_[b].keep) continue;
        if (bare(kw) == "*CONSTRAINED_GENERALIZED_WELD_SPOT") {
            for (const Card& c : cardsWithId(b))
                if (const Set* s = isCut(b, c.line) ? nullptr : modelSet(Set::Kind::Node, idOf(cut(b, c.line), 0))) {
                    if (const std::string why = shared(s->ids); !why.empty()) { led.mark(bi, Cls::Dropped, why + ". starter 는 이 용접을 걸지 않는다"); continue; }
                    const auto f = c.all.back() == c.line ? std::vector<std::string>() : cut(b, c.all.back());
                    hold(s->ids, s->id, realOf(f, 2), realOf(f, 3));
                }
            continue;
        }
        if (!starts(kw, "*CONSTRAINED_SPOTWELD")) continue;
        const size_t id = cards::has(kw, "_ID"), filter = cards::has(kw, "_FILTERED_FORCE");
        const auto rows = dataOf(b);
        std::set<std::string> say;                     // 잃는 것 — 용접마다 되풀이하지 않는다
        size_t welds = 0;
        for (size_t i = id; i < rows.size(); i += 1 + id + filter) {
            const auto f = cut(b, rows[i]);
            const std::vector<int> n = {idOf(f, 0), idOf(f, 1)};
            std::string why;
            for (const int x : n) if (why.empty() && !m_.node(x) && !m_.joinedKept.count(x)) why = std::string(kDeckFault) + "절점 " + std::to_string(x) + " 이 덱에 없거나 읽지 못한 줄이다";
            if (why.empty()) why = shared(n);
            if (!why.empty()) { led.mark(bi, Cls::Dropped, why + ". 그 용접을 뺐다"); continue; }
            std::vector<std::string> g = {"0.0", "0.0", "0.0", "0.0", "2.0", "2.0"};      // TFAIL EPSF SN SS N M
            bool breaks = false;
            for (size_t k = 0; k < 2; ++k) {           // 0 이면 그쪽 힘으로는 끊어지지 않는다
                const char* const force = k ? "SS " : "SN ";
                const double s = realOf(f, 2 + k), e = realOf(f, 4 + k);
                if (s < 0) say.insert("온도 곡선으로 준 세기(" + (force + deckscan::trim(f[2 + k])) + ")는 옮기지 못한다 — 그쪽 힘으로는 끊어지지 않는다");
                if (!(s > 0)) continue;
                breaks = true;
                g[2 + k] = deckscan::trim(f[2 + k]);
                if (e == 0) say.insert(std::string("지수 ") + (k ? "M" : "N") + " 이 비었다 — 매뉴얼에 기본값이 없어 2 로 적었다");
                else if (g[4 + k] = deckscan::trim(f[4 + k]); e != 2) say.insert(std::string("지수 ") + (k ? "M " : "N ") + g[4 + k] + " 은 읽히지 않는다 — 2 로 푼다. 당김과 전단이 함께 걸릴 때만 다르다");
            }
            if (const double t = realOf(f, 6); t > 0 && t < end_) { g[0] = deckscan::trim(f[6]); say.insert("끊는 시각(TF " + g[0] + ")은 읽히지 않는다 — 그 뒤에도 붙어 있다"); }
            if (const double e = realOf(f, 7); e > 0 && e < 1e10) { g[1] = deckscan::trim(f[7]); say.insert("소성 변형률로 끊는 조건(EP " + g[1] + ")은 읽히지 않는다"); }
            if (filter && breaks) say.insert("힘을 시간으로 고르는 조건(FILTERED_FORCE)은 읽히지 않는다 — 순간의 힘으로 끊는다");
            const int set = fresh(setIds_);
            addCards({"*SET_NODE_LIST", i10(set), i10(n[0]) + i10(n[1]), "*CONSTRAINED_GENERALIZED_WELD_SPOT", i10(set), rowOf(g, 10)});
            hold(n, set, realOf(g, 2), realOf(g, 3));
            ++welds;
        }
        if (!welds) { if (!B(b).empty) leaveOut(b, "none of its welds could be used"); continue; }
        for (const std::string& s : say) led.mark(bi, Cls::Approx, s);
        led.mark(bi, Cls::Exact, "절점 둘의 세트와 *CONSTRAINED_GENERALIZED_WELD_SPOT 으로 바꿔 적었다(" + std::to_string(welds) + " 개) — 그대로면 starter 가 무른 스프링으로 바꾸거나 멈춘다");
        rewrites_.push_back(kw + " 의 용접 " + std::to_string(welds) + " 개를 *CONSTRAINED_GENERALIZED_WELD_SPOT 으로");
        leaveOut(b, "written as *CONSTRAINED_GENERALIZED_WELD_SPOT at the end of this file");
    }
}

std::string OrWriter::nameOf(const Body& body) {
    if (body.weld == Weld::No) return "강체 " + std::to_string(body.lead);
    std::string s;
    for (size_t i = 0; i < body.nodes.size() && i < 4; ++i) s += (i ? " · " : "") + std::to_string(body.nodes[i]);
    return "점용접(절점 " + s + (body.nodes.size() > 4 ? " 외 " + std::to_string(body.nodes.size() - 4) : "") + ")";
}

int OrWriter::wholeBody(Body& body) {                  // 그 강체의 절점을 모두 담은 세트
    if (!body.set) {
        body.set = fresh(setIds_);
        addNodeSet(body.set, "export_solver: all nodes of rigid body " + std::to_string(body.lead), body.nodes);
    }
    return body.set;
}

static const char* const kRigidHeld = "강체에 든 절점의 구속은 그 강체 전체에 걸었다(병진은 무게중심에 걸리고, 회전을 적지 않았으면 회전은 풀려 있다) — LS-DYNA 는 강체 절점에 걸지 말라고 한다. "
                                      "starter 는 강체 절점의 일부만 담은 세트의 구속을 말없이 잃는다(재 봄)";
static const char* const kWeldRow = "점용접이 쥔 절점의 구속은 *BOUNDARY_SPC_NODE 로 갈라 적었다 — starter 는 용접 절점이 하나라도 든 세트의 구속을 말없이 잃는다(재 봄)";
static const char* const kWeldFreed = "점용접이 끊어지면 그 절점의 구속도 함께 풀린다(재 봄) — 둘레의 절점이 붙들려 있으면 차이가 없다";
static const char* const kWeldHeld = "전단(SS)으로 끊어지는 점용접의 절점 구속은 그 용접의 절점 모두에 걸었다 — 병진이 용접의 가운데에 걸려 그 절점은 조금 움직일 수 있고, 구속이 받는 힘까지 용접을 끊는 힘으로 세며, 끊어지면 구속도 풀린다. "
                                     "절점에 걸면 OpenRadioss 가 당기는 힘을 전단으로 세어 SS 에서 끊는다(모두 재 봄)";
static const char* const kWeldMoved = "점용접이 쥔 절점의 강제 운동은 *BOUNDARY_PRESCRIBED_MOTION_NODE 로 건다 — starter 는 용접의 가운데에 걸어 용접이 돌면 그 절점의 운동과 다르고, 끊어지면 운동도 풀린다. "
                                      "세트로 걸면 세트의 나머지 절점이 서 있다(재 봄)";

// 절점들의 구속을 새 카드로 — 연성 절점은 세트 하나로, 강체에 든 몫은 강체마다 절점 모두의 세트로. 점용접은 절점 줄로 적는다(대표 절점이 그 절점으로 옮겨 가 붙든 자리가 그대로다). 다만 그러면 그 절점의
// 힘이 모두 전단으로 세어져(SN 300 · SS 150 인 용접이 150 N 의 당김에 끊어졌다 — 재 봄) 전단으로도 끊어지는 용접은 절점 모두의 세트로 건다(대표 절점이 가운데에 남는다)
// cells 는 세트 뒤의 칸(CID · DOFX …), done 은 이미 건 (강체 · 절점, 칸). 원본 카드에 적을 말을 돌려준다
std::set<std::pair<Cls, std::string>> OrWriter::holdNodes(const std::vector<int>& nodes, const std::string& title, const std::vector<std::string>& cells, int fw, std::set<std::string>& done) {
    std::set<std::pair<Cls, std::string>> say;
    std::vector<int> soft;
    std::map<int, std::vector<int>> hard;              // 강체 → 여기 든 그 절점
    for (const int n : nodes) if (const auto it = bodyOf_.find(n); it == bodyOf_.end()) soft.push_back(n); else hard[it->second].push_back(n);
    std::vector<int> ids;
    if (!soft.empty()) { ids.push_back(fresh(setIds_)); addNodeSet(ids.back(), title, soft); }
    std::string code;
    for (const auto& c : cells) code += "|" + deckscan::trim(c);
    auto row = [&](int id) {
        std::vector<std::string> f = {std::to_string(id)};
        f.insert(f.end(), cells.begin(), cells.end());
        return rowOf(f, fw >= 20 ? 20 : 10);
    };
    std::vector<std::string> points = {"*BOUNDARY_SPC_NODE"};
    for (const auto& [k, held] : hard) {
        Body& body = bodies_[static_cast<size_t>(k)];
        if (body.weld == Weld::Holds || body.weld == Weld::Pulls) {
            for (const int n : held) if (done.insert("n" + std::to_string(n) + code).second) points.push_back(row(n));
            say.insert({Cls::Exact, kWeldRow});
            if (body.weld == Weld::Pulls) say.insert({Cls::Approx, kWeldFreed});
        } else {
            if (done.insert(std::to_string(k) + code).second) ids.push_back(wholeBody(body));
            say.insert({Cls::Approx, body.weld == Weld::No ? kRigidHeld : kWeldHeld});
        }
    }
    for (const int sid : ids) addCopied({"*BOUNDARY_SPC_SET", row(sid)}, fw);
    if (points.size() > 1) addCopied(points, fw);
    return say;
}

const std::vector<int>* OrWriter::nodesOf(int sid) const {
    if (const auto it = nodeSets_.find(sid); it != nodeSets_.end()) return &it->second;
    const Set* s = modelSet(Set::Kind::Node, sid);
    return s ? &s->ids : nullptr;
}

// 절점마다 적은 속도(*INITIAL_VELOCITY_NODE)는 LS-DYNA 에서 늘 이긴다(Vol_I 28-123 비고 2). starter 는 카드의 차례와 상관없이 세트로 준 속도로 그것을 덮는다(엔진으로 재 봄 2026-12-26 —
// 모두에 1000 · 절점에 500 이면 500 이 없어진다). 그 절점을 세트 카드의 NSIDEX 에 넣는다 — 뺀 절점은 제 속도로 움직인다(재 봄)
void OrWriter::nodeSpeeds(Ledger& led) {
    std::vector<int> own;
    auto merge = [](std::vector<int>& v) { std::sort(v.begin(), v.end()); v.erase(std::unique(v.begin(), v.end()), v.end()); };
    for (size_t b = 0; b < out_.size(); ++b)
        if (out_[b].keep && bare(B(b).keyword) == "*INITIAL_VELOCITY_NODE")
            for (const size_t r : cardsOf(b)) if (!isCut(b, r)) own.push_back(idOf(cut(b, r), 0));
    merge(own);
    for (size_t b = 0; b < out_.size() && !own.empty(); ++b) {
        if (!out_[b].keep || bare(B(b).keyword) != "*INITIAL_VELOCITY") continue;
        const auto rows = cardsOf(b);
        if (rows.size() < 2) continue;
        const auto f = cardcut::cut(lineNow(b, rows[0]), width(b)).f;
        const int nsid = idOf(f, 0), nsidex = idOf(f, 1), bi = static_cast<int>(b);
        const std::vector<int>*in = nsid ? nodesOf(nsid) : nullptr, *no = nsidex ? nodesOf(nsidex) : nullptr;
        if ((nsid && !in) || (nsidex && !no)) {
            led.mark(bi, Cls::Approx, "세트의 멤버를 정하지 못해 *INITIAL_VELOCITY_NODE 의 절점을 빼지 못했다 — 겹치는 절점은 이 카드의 속도로 움직인다(LS-DYNA 는 절점마다 적은 속도를 쓴다)");
            continue;
        }
        std::vector<int> out = no ? *no : std::vector<int>();
        const size_t before = out.size();
        for (const int n : own) if ((!in || std::binary_search(in->begin(), in->end(), n)) && (!no || !std::binary_search(no->begin(), no->end(), n))) out.push_back(n);
        const size_t added = out.size() - before;
        if (!added) continue;
        merge(out);
        const int sid = fresh(setIds_);
        addNodeSet(sid, "export_solver: nodes with their own initial velocity", out);
        nodeSets_[sid] = out;
        setCell(b, rows[0], 1, std::to_string(sid));
        led.mark(bi, Cls::Exact, "*INITIAL_VELOCITY_NODE 로 속도를 준 절점 " + std::to_string(added) + " 개를 이 카드에서 뺐다(NSIDEX 세트 " + std::to_string(sid) + ") — starter 는 세트의 속도로 그 값을 덮는다");
        rewrites_.push_back("*INITIAL_VELOCITY 의 NSIDEX 를 절점 세트 " + std::to_string(sid) + " 로(절점마다 적은 속도를 지킨다)");
    }
}

// 뒤 세트에 0 을 준 덱 — starter 는 속도가 모두 0 인 카드를 읽지 않아 앞 카드의 속도가 남는다(엔진으로 재 봄 2026-12-26). LS-DYNA 는 마지막 카드의 0 을 쓴다. 0 대신 아주 작은 수를 적는다
void OrWriter::zeroSpeeds(Ledger& led) {
    bool given = false;
    for (size_t b = 0; b < out_.size(); ++b) {
        if (!out_[b].keep || bare(B(b).keyword) != "*INITIAL_VELOCITY") continue;
        const auto rows = cardsOf(b);
        if (rows.size() < 2) continue;
        const auto f = cardcut::cut(lineNow(b, rows[1]), width(b)).f;
        bool zero = true;                              // 값을 모르는 변수는 0 이 아니다
        for (size_t k = 0; k < std::min<size_t>(f.size(), 6); ++k) { double v = 0; zero = zero && (deckscan::trim(f[k]).empty() || (numOf(f, k, v) && v == 0)); }
        if (!zero) { given = true; continue; }
        if (!given) continue;
        setCell(b, rows[1], 0, "1.0E-20");
        led.mark(static_cast<int>(b), Cls::Exact, "앞 카드의 속도를 0 으로 되돌리는 카드다 — starter 는 모두 0 인 카드를 읽지 않아 VX 에 1.0E-20 을 적었다");
        rewrites_.push_back("*INITIAL_VELOCITY 의 속도 0 을 1.0E-20 으로(0 이면 앞 카드의 속도가 남는다)");
    }
}

// 강체(점용접도)는 마지막에 적은 속도 하나를 통째로 받는다(재 봄 — 용접한 두 판 가운데 하나에만 1000 mm/s 를 주면 평균이 500 이 아니라 625 다). 절점마다 받을 속도가 다른 강체를 찾아 말한다
void OrWriter::initialSpeeds(Ledger& led) {
    std::unordered_map<int, std::string> speed;        // 강체에 든 절점 → 마지막에 받을 속도(0 이면 빈 글자)
    std::map<int, std::set<int>> gives;                // 블록 → 그것이 속도를 주는 강체
    std::map<int, std::vector<int>> inPart;            // 파트 → 강체에 든 그 절점(파트로 준 속도가 있을 때만 짓는다)
    bool indexed = false;
    auto velocity = [](const std::vector<std::string>& f, size_t from, size_t n) {
        std::string s;
        for (size_t k = from; k < from + n; ++k) { const double v = realOf(f, k); s += v == 0 ? "|" : real(v) + "|"; }
        return s.find_first_not_of('|') == std::string::npos ? std::string() : s;
    };
    std::vector<int> every;
    for (const auto& [n, k] : bodyOf_) { (void)k; every.push_back(n); }
    std::sort(every.begin(), every.end());
    for (size_t b = 0; b < out_.size() && !bodies_.empty(); ++b) {
        const std::string kw = bare(B(b).keyword);
        if (!out_[b].keep || out_[b].whole || !starts(kw, "*INITIAL_VELOCITY")) continue;
        const int bi = static_cast<int>(b), w = width(b);
        const auto rows = cardsOf(b);
        auto now = [&](size_t r) { return cardcut::cut(lineNow(b, rows[r]), w).f; };
        auto give = [&](const std::vector<int>& ids, const std::string& v) { for (const int n : ids) if (const auto it = bodyOf_.find(n); it != bodyOf_.end()) { speed[n] = v; gives[bi].insert(it->second); } };
        if (kw == "*INITIAL_VELOCITY_NODE") {
            for (size_t r = 0; r < rows.size(); ++r) if (!isCut(b, rows[r])) { const auto f = now(r); give({idOf(f, 0)}, velocity(f, 1, 6)); }
        } else if (kw == "*INITIAL_VELOCITY" && rows.size() > 1) {
            const auto f = now(0);
            const std::vector<int>*in = idOf(f, 0) ? nodesOf(idOf(f, 0)) : &every, *no = idOf(f, 1) ? nodesOf(idOf(f, 1)) : nullptr;
            std::vector<int> ids;
            if (in) for (const int n : *in) if (!no || !std::binary_search(no->begin(), no->end(), n)) ids.push_back(n);
            give(ids, velocity(now(1), 0, 6));
        } else if (kw == "*INITIAL_VELOCITY_GENERATION") {
            for (size_t r = 0; r < rows.size(); r += 2) {
                if (isCut(b, rows[r])) continue;
                const auto f = now(r);
                const int id = idOf(f, 0);
                const long long styp = intOf(f, 1);
                std::string v = velocity(f, 3, 3);
                if (realOf(f, 2) != 0) v += "w" + lineNow(b, rows[r]) + (r + 1 < rows.size() ? lineNow(b, rows[r + 1]) : std::string());     // 도는 속도 — 절점마다 다르다
                else if (!v.empty()) v += "|||";       // 위의 두 꼴과 같은 여섯 칸
                if (!id) { give(every, v); continue; }
                if (styp == 3) { if (const auto* ids = nodesOf(id)) give(*ids, v); continue; }
                if (!indexed) for (const Elem& e : m_.elems) for (int k = 0; k < e.n; ++k) if (bodyOf_.count(m_.nodesOf(e)[k])) inPart[e.pid].push_back(m_.nodesOf(e)[k]);
                indexed = true;
                std::vector<int> pids = {id};
                if (styp == 1) { const Set* s = modelSet(Set::Kind::Part, id); pids = s ? s->ids : std::vector<int>(); }
                for (const int p : pids) if (const auto it = inPart.find(p); it != inPart.end()) give(it->second, v);
            }
        }
    }
    std::map<int, bool> mixed;                         // 강체 → 절점마다 받을 속도가 다른가
    auto uneven = [&](int k) {
        const auto [it, fresh] = mixed.emplace(k, false);
        if (fresh) {
            const auto& ids = bodies_[static_cast<size_t>(k)].nodes;
            auto of = [&](int n) { const auto v = speed.find(n); return v == speed.end() ? std::string() : v->second; };
            const std::string first = of(ids.front());
            it->second = std::any_of(ids.begin(), ids.end(), [&](int n) { return of(n) != first; });
        }
        return it->second;
    };
    for (const auto& [b, ks] : gives) {
        std::string name;
        size_t more = 0;
        for (const int k : ks) if (uneven(k)) { if (name.empty()) name = nameOf(bodies_[static_cast<size_t>(k)]); else ++more; }
        if (!name.empty()) led.mark(b, Cls::Approx, name + (more ? " 외 " + std::to_string(more) + " 개" : "") + " 의 절점마다 받을 초기 속도가 다르다 — starter 는 마지막에 적은 하나를 그 전체에 주어 운동량이 달라진다(재 봄). LS-DYNA 는 강체의 속도를 절점의 운동량에서 셈한다(Vol_I *INITIAL_VELOCITY)");
    }
}

// 벽이 고르는 절점에 강체나 점용접의 절점이 든 것 — starter 는 그 절점을 벽에서 뺀다(메시지 446). 절점 모두에 거는 벽(NSID 0)은 강체의 대표 절점이 이를 때 서고, 세트에 거는 벽은 지나간다(엔진으로 재 봄 2026-12-26)
// LS-DYNA 는 강체의 절점을 움직이지 않는 평면 벽에서, RWPNAL 이 0 이 아닐 때만 본다(Vol_I 40-1 · 12-68). 카드는 그대로 두고, LS-DYNA 와 달라지는 벽을 말한다
// 묶는 접촉의 종속 절점도 같다 — 실제로 묶인 것만 뺀다(kinchk.F 의 ITF). 아래 판(두께 2)을 종속 쪽으로 묶어 벽 -0.5 로 1 m/s 로 떨어뜨리면 -2.0 까지 지나가고, 주 쪽으로 묶으면 -0.5 에서 선다(엔진으로 재 봄 2026-12-26)
void OrWriter::wallNodes(Ledger& led) {
    const bool implicit = m_.deck.analysis == Analysis::Static || m_.deck.analysis == Analysis::Dynamic;     // RWPNAL 이 -1 로 바뀐다
    bool penalty = implicit;
    for (size_t b = 0; b < out_.size(); ++b)
        if (B(b).keyword == "*CONTROL_CONTACT") if (const auto rows = cardsOf(b); !rows.empty()) penalty = implicit || realOf(cut(b, rows[0]), 1) != 0;
    auto names = [&](const std::vector<size_t>& v) { return nameOf(bodies_[v.front()]) + (v.size() > 1 ? " 외 " + std::to_string(v.size() - 1) + " 개" : ""); };
    struct Tie { std::string name; bool known = false; std::vector<int> nodes; };      // 묶는 접촉의 종속(SURFA) 쪽 절점 — known 이 아니면 세트를 풀지 못했다
    std::vector<Tie> ties;
    for (size_t b = 0; b < out_.size(); ++b) {
        if (!out_[b].keep || !tieName(nameNow(b))) continue;
        const auto c = contactOf(b, true);
        if (c.empty()) continue;
        Tie t;
        t.name = B(b).keyword + "(줄 " + std::to_string(B(b).line) + ")";
        const int type = c[0].sstyp, id = c[0].ssid;
        const Set* s = type == 4 || type == 3 ? nullptr : modelSet(type == 2 ? Set::Kind::Part : type == 1 ? Set::Kind::Shell : Set::Kind::Segment, id);
        if (type == 4) { if (const auto* v = nodesOf(id)) { t.known = true; t.nodes = *v; } }
        else if (s && type == 0) { t.known = true; for (const auto& g : s->segments) t.nodes.insert(t.nodes.end(), g.begin(), g.end()); }
        else if (s || type == 3) {
            t.known = true;
            for (const Elem& e : m_.elems)
                if (type == 3 ? e.pid == id : (type == 2 || e.family == Family::Shell) && std::binary_search(s->ids.begin(), s->ids.end(), type == 2 ? e.pid : e.id)) t.nodes.insert(t.nodes.end(), m_.nodesOf(e), m_.nodesOf(e) + e.n);
        }
        std::sort(t.nodes.begin(), t.nodes.end());
        ties.push_back(std::move(t));
    }
    for (size_t b = 0; b < out_.size() && !(bodies_.empty() && ties.empty()); ++b) {
        const std::string& kw = B(b).keyword;
        if (!out_[b].keep || !starts(kw, "*RIGIDWALL_")) continue;
        const int bi = static_cast<int>(b);
        const bool holds = penalty && starts(kw, "*RIGIDWALL_PLANAR") && kw.find("_MOVING") == std::string::npos;
        for (const Card& c : walls(b)) {
            if (isCut(b, c.line)) continue;
            const auto f = cardcut::cut(lineNow(b, c.line), width(b)).f;
            const int nsid = idOf(f, 0), ex = idOf(f, 1);
            const std::vector<int>*in = nsid ? nodesOf(nsid) : nullptr, *no = ex ? nodesOf(ex) : nullptr;
            if (nsid && !in) continue;
            const auto picks = [&](int n) { return (!in || std::binary_search(in->begin(), in->end(), n)) && (!no || !std::binary_search(no->begin(), no->end(), n)); };
            std::string tied;
            size_t more = 0;
            for (const Tie& t : ties) if (!t.known || std::any_of(t.nodes.begin(), t.nodes.end(), picks)) { if (tied.empty()) tied = t.name; else ++more; }
            if (!tied.empty()) led.mark(bi, Cls::Approx, tied + (more ? " 외 " + std::to_string(more) + " 개" : "") + " 의 종속(SURFA) 쪽에서 묶인 절점은 이 벽에 걸리지 않는다 — starter 가 묶인 절점을 벽에서 뺀다(메시지 446). "
                                                                     "그 절점이 벽에 닿는 모델이면 벽을 지나간다(재 봄). 벽에 닿는 쪽을 주(SURFB) 쪽으로 적으면 선다(재 봄)");
            std::vector<size_t> lost, past, left;      // 벽이 세워야 하는데 놓치는 것 · LS-DYNA 는 지나가는데 서는 것 · NSIDEX 로 뺐는데 서는 것
            for (size_t k = 0; k < bodies_.size(); ++k) {
                const auto& ids = bodies_[k].nodes;
                const bool tracked = std::any_of(ids.begin(), ids.end(), picks);
                if (tracked && (holds || bodies_[k].weld != Weld::No)) lost.push_back(k);
                else if (!nsid) (tracked ? past : left).push_back(k);
            }
            const std::string stops = " OpenRadioss 에서는 그 가운데(무게중심)가 벽에 이르면 선다(재 봄)";
            if (!lost.empty()) led.mark(bi, Cls::Dropped, names(lost) + " 의 절점은 이 벽에 걸리지 않는다 — starter 가 강체에 든 절점을 벽에서 뺀다(메시지 446). " +
                                                              (nsid ? "벽을 지나간다(재 봄)" : "절점이 아니라 그 가운데(무게중심)가 벽에 이를 때에야 선다(재 봄)"));
            if (!past.empty()) led.mark(bi, Cls::Approx, names(past) + " 은 LS-DYNA 에서는 이 벽을 지나가는데(강체의 절점은 움직이지 않는 평면 벽에서, *CONTROL_CONTACT 의 RWPNAL 이 0 이 아닐 때만 본다 — Vol_I 40-1)" + stops);
            if (!left.empty()) led.mark(bi, Cls::Approx, names(left) + " 은 NSIDEX 로 이 벽에서 뺐는데" + stops);
        }
    }
}

void OrWriter::rigidSets(Ledger& led) {
    std::set<std::string> held, moved;                 // 이미 건 (강체, 칸들)
    for (size_t b = 0; b < out_.size() && !bodies_.empty(); ++b) {
        if (!out_[b].keep || out_[b].whole) continue;
        const int bi = static_cast<int>(b), w = width(b);
        std::string kw = bare(B(b).keyword);
        if (const size_t at = kw.find("_BIRTH_DEATH"); at != std::string::npos) kw.resize(at);
        const bool spc = kw == "*BOUNDARY_SPC_SET" || kw == "*BOUNDARY_SPC_NODE", motion = starts(kw, "*BOUNDARY_PRESCRIBED_MOTION_"), set = endsWith(kw, "_SET");
        if (spc || motion) {
            for (const Card& c : cardsWithId(b)) {
                if (isCut(b, c.line)) continue;
                auto f = cardcut::cut(lineNow(b, c.line), w).f;
                const int id = idOf(f, 0);
                if (kw == "*BOUNDARY_PRESCRIBED_MOTION_RIGID") {                            // 합쳐진 쪽의 파트에 걸면 움직이지 않는다
                    const auto it = leadOf_.find(id);
                    if (it == leadOf_.end() || bodies_[static_cast<size_t>(it->second)].lead == id) continue;
                    setCell(b, c.line, 0, std::to_string(bodies_[static_cast<size_t>(it->second)].lead));
                    led.mark(bi, Cls::Exact, "합쳐진 강체 파트 " + std::to_string(id) + " 의 강제 운동을 이끄는 파트 " + std::to_string(bodies_[static_cast<size_t>(it->second)].lead) + " 에 걸었다");
                    continue;
                }
                const std::vector<int> one = {id}, *ids = set ? nodesOf(id) : &one;
                if (!ids) { led.mark(bi, Cls::Approx, "세트" + (id ? " " + std::to_string(id) : std::string()) + " 의 멤버를 정하지 못해 강체 절점이 섞였는지 보지 못했다"); continue; }
                std::vector<int> soft;
                std::set<int> hard;
                for (const int n : *ids) if (const auto it = bodyOf_.find(n); it == bodyOf_.end()) soft.push_back(n); else hard.insert(it->second);
                if (hard.empty()) continue;
                const Weld weld = bodies_[static_cast<size_t>(*hard.begin())].weld;
                if (!set && weld != Weld::No && !(spc && weld == Weld::Shears)) {           // 용접 절점 하나의 줄 — 그대로 맞다
                    if (motion) led.mark(bi, Cls::Approx, kWeldMoved);
                    else if (weld == Weld::Pulls) led.mark(bi, Cls::Approx, kWeldFreed);
                    continue;
                }
                f.resize(std::max<size_t>(f.size(), 8));
                const std::vector<std::string> cells(f.begin() + 1, f.begin() + 8);
                if (spc) {
                    cutLines(b, c.all);
                    for (const auto& [cls, why] : holdNodes(*ids, "export_solver: nodes of set " + std::to_string(id) + " that are not on a rigid body", cells, fieldWidth(b), held)) led.mark(bi, cls, why);
                    rewrites_.push_back(kw + " " + std::to_string(id) + " 을 연성 절점과 강체로 가름");
                    continue;
                }
                const long long dof = std::llabs(intOf(f, 1));
                const bool turn = dof >= 5;                                                 // 강체 절점에는 병진만 걸 수 있다(Vol_I 43299 · 43957)
                if (!set && !turn && leadOf_.count(bodies_[static_cast<size_t>(*hard.begin())].lead) &&
                    std::count_if(leadOf_.begin(), leadOf_.end(), [&](const auto& x) { return x.second == *hard.begin(); }) == 1) continue;     // 합치지 않은 강체의 절점 하나 — 그대로 맞다
                if (soft.empty()) cutLines(b, c.all);
                else {
                    const int sid = fresh(setIds_);
                    addNodeSet(sid, "export_solver: nodes of set " + std::to_string(id) + " that are not on a rigid body", soft);
                    setCell(b, c.line, 0, std::to_string(sid));
                }
                std::string code;
                for (const auto& x : cells) code += "|" + deckscan::trim(x);
                std::set<std::string> wrote;
                for (const int k : hard) {
                    const Body& body = bodies_[static_cast<size_t>(k)];
                    const bool rigid = body.weld == Weld::No;
                    if (rigid && turn) { led.mark(bi, Cls::Dropped, "강체 절점의 회전 강제 운동은 옮기지 않았다 — LS-DYNA 도 강체 절점에는 병진만 받는다(Vol_I *BOUNDARY_PRESCRIBED_MOTION). *BOUNDARY_PRESCRIBED_MOTION_RIGID 로 건다"); continue; }
                    led.mark(bi, Cls::Approx, rigid ? "강체 절점의 강제 운동은 그 강체의 *BOUNDARY_PRESCRIBED_MOTION_RIGID 로 적었다 — 절점 세트로 걸면 강체가 말없이 서 있다(재 봄). 강체가 돌고 있으면 절점의 속도와 무게중심의 속도가 다르다" : kWeldMoved);
                    if (!moved.insert(std::to_string(k) + code).second) continue;
                    const int at = rigid ? body.lead : *std::find_if(ids->begin(), ids->end(), [&](int n) { const auto it = bodyOf_.find(n); return it != bodyOf_.end() && it->second == k; });
                    const std::string to = rigid ? "*BOUNDARY_PRESCRIBED_MOTION_RIGID" : "*BOUNDARY_PRESCRIBED_MOTION_NODE";
                    std::vector<std::string> g = {std::to_string(at)};
                    g.insert(g.end(), cells.begin(), cells.end());
                    addCopied({to, rowOf(g, w)}, fieldWidth(b));
                    wrote.insert(std::string(rigid ? "강체" : "점용접") + " 몫을 " + to + " 로");
                }
                for (const auto& x : wrote) rewrites_.push_back(kw + " " + std::to_string(id) + " 의 " + x);
            }
            if (allCut(b)) { out_[b].keep = false; out_[b].note = "$ [export_solver] moved to the added cards: " + B(b).keyword + " (" + std::to_string(B(b).line) + ")"; }
        } else if (kw == "*LOAD_BODY_PARTS") {         // 고른 파트의 절점에만 걸려 강체의 대표 절점이 빠진다
            const auto rows = cardsOf(b);
            const Set* s = rows.empty() ? nullptr : modelSet(Set::Kind::Part, idOf(cut(b, rows[0]), 0));
            if (!s) continue;
            std::set<int> touched, all;                // 고른 파트에 든 강체(bodies_ 의 차례) · 요소가 있는 파트
            for (const Elem& e : m_.elems) {
                if (e.pid <= 0 || flow_.count(e.pid)) continue;
                all.insert(e.pid);
                if (!std::binary_search(s->ids.begin(), s->ids.end(), e.pid)) continue;
                for (int k = 0; k < e.n; ++k) if (const auto it = bodyOf_.find(m_.nodesOf(e)[k]); it != bodyOf_.end()) touched.insert(it->second);
            }
            if (touched.empty()) continue;
            if (std::includes(s->ids.begin(), s->ids.end(), all.begin(), all.end())) {
                led.mark(bi, Cls::Exact, "모든 파트에 거는 카드라 적지 않았다 — 중력은 본디 모든 파트에 걸리고, 적으면 강체에 걸리지 않는다(재 봄)");
                leaveOut(b, "it selects every part, which is what the body load does without it");
                continue;
            }
            std::string list;
            size_t n = 0, welds = 0;
            for (const int k : touched) {
                const Body& body = bodies_[static_cast<size_t>(k)];
                if (body.weld != Weld::No) ++welds;
                else if (++n <= 10) list += (list.empty() ? "" : " · ") + std::to_string(body.lead);
            }
            if (n) led.mark(bi, Cls::Dropped, "고른 파트에 든 강체(" + list + (n > 10 ? " 외 " + std::to_string(n - 10) : "") + ")에는 중력이 걸리지 않는다(재 봄) — 강체의 하중은 *LOAD_RIGID_BODY 로 따로 건다");
            if (welds) led.mark(bi, Cls::Dropped, "고른 파트에 든 점용접 " + std::to_string(welds) + " 개의 절점에는 중력이 걸리지 않는다(재 봄) — 그 절점들의 무게만큼 하중이 모자란다");
        }
    }
    for (const auto& [code, ids] : held_) {
        static const char* const dof[8] = {"000", "100", "010", "001", "110", "011", "101", "111"};   // Vol_I *NODE TC · RC 1 ~ 7
        const char *t = dof[code.first & 7], *r = dof[code.second & 7];
        const std::string name = "TC " + std::to_string(code.first) + " RC " + std::to_string(code.second);
        std::vector<std::string> cells = {"0"};
        for (const char* d : {t, r}) for (int k = 0; k < 3; ++k) cells.push_back(std::string(1, d[k]));
        const auto say = holdNodes(ids, "export_solver: nodes with " + name, cells, m_.deck.fieldWidth, held);
        for (size_t b = 0; b < out_.size() && !say.empty(); ++b)
            if (B(b).keyword == "*NODE" && std::any_of(m_.nodeFix.begin(), m_.nodeFix.end(), [&](const NodeFix& f) { return f.block == static_cast<int>(b) && bodyOf_.count(f.node); }))
                for (const auto& [cls, why] : say) led.mark(static_cast<int>(b), cls, why);
        rewrites_.push_back("*NODE 의 " + name + " 를 *BOUNDARY_SPC_SET 으로");
    }
}

}  // namespace rad
}  // namespace solver_export
}  // namespace KooRemapper
