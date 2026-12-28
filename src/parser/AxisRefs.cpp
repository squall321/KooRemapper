// 국부 좌표계 · 방향 벡터 · 스프링 방향 · 상자 · 점용접 연결의 정의와 가리키는 칸 구현 — 구속 · 하중 · 출력 · 섹션 카드의 칸 자리는 `cardids::references` 의 표가 안다
#include "parser/AxisRefs.h"

#include "parser/CardCut.h"
#include "parser/CardIds.h"
#include "parser/MaterialIds.h"
#include "parser/PartCards.h"

#include <algorithm>
#include <cstdlib>

namespace KooRemapper {
namespace axisrefs {

namespace {
bool starts(const std::string& s, const char* t) { return s.rfind(t, 0) == 0; }

// 상자(*DEFINE_BOX)의 번호를 적는 칸 — 데이터 줄 · 칸의 차례(Vol_I *CONTROL_REFINE_ALE 12-465 · _ALE2D 12-471 · _SHELL 12-479 · _SOLID 12-485 · *CONTROL_SPH 12-530 ·
// *DEFINE_CURVE_FEEDBACK 17-118 · *SECTION_SOLID_SPG 41-83 의 Card 2b.2)
struct BoxCell { const char* kw; size_t row, cell; };
const BoxCell* boxCell(std::string kw) {
    static const BoxCell cells[] = {{"*CONTROL_REFINE_ALE", 0, 4}, {"*CONTROL_REFINE_ALE2D", 0, 4}, {"*CONTROL_REFINE_SHELL", 0, 3}, {"*CONTROL_REFINE_SOLID", 0, 3},
                                    {"*CONTROL_SPH", 0, 1}, {"*DEFINE_CURVE_FEEDBACK", 0, 2}, {"*SECTION_SOLID_SPG", 2, 6}};
    if (cards::titleLines(kw) > 0) kw.resize(kw.size() - 6);
    const auto it = std::find_if(std::begin(cells), std::end(cells), [&](const BoxCell& b) { return kw == b.kw; });
    return it == std::end(cells) ? nullptr : it;
}

// 이 칸들을 담을 수 있는 키워드 — 나머지 블록(절점 · 곡선 · 세트 …)은 모으지 않는다
bool mayRefer(const std::string& kw) {
    static const char* const heads[] = {"*BOUNDARY_SPC_", "*BOUNDARY_PRESCRIBED_MOTION", "*LOAD_NODE_", "*LOAD_BODY_", "*LOAD_RIGID_BODY", "*INITIAL_VELOCITY",
                                        "*CONSTRAINED_NODAL_RIGID_BODY", "*DATABASE_CROSS_SECTION_", "*DATABASE_NODAL_FORCE_GROUP", "*CONTROL_IMPLICIT_ROTATIONAL_DYNAMICS",
                                        "*SECTION_BEAM", "*MAT_", "*PART_INERTIA", "*CONTROL_2D_REMESHING_REGION", "*DATABASE_ALE_MAT"};
    return boxCell(kw) || std::any_of(std::begin(heads), std::end(heads), [&](const char* h) { return starts(kw, h); });
}

// `*MAT_SPOTWELD_DAIMLERCHRYSLER` — Card 3 의 CON_ID 가 점용접 연결을 가리킨다(Vol_II 2-703). `*MAT_100_DAMAGE-FAILURE` 는 딴 재질이다
bool weldMaterial(std::string kw) {
    if (cards::titleLines(kw) > 0) kw.resize(kw.size() - 6);
    return kw == "*MAT_SPOTWELD_DAIMLERCHRYSLER" || kw == "*MAT_SPOTWELD_DAIMLERCHRYSLER_UNIAXIAL" || kw == "*MAT_100_DA" || kw == "*MAT_100_DA_UNIAXIAL";
}

// 정의 — 칸 자리는 Vol_I(*DEFINE_COORDINATE_NODES 17-67 · _SYSTEM 17-69 · _VECTOR 17-75 · *DEFINE_SD_ORIENTATION 17-372 · *DEFINE_VECTOR 17-457 · _NODES 17-458 ·
// *DEFINE_BOX 17-16 · *DEFINE_CONNECTION_PROPERTIES 17-42)
void readDefinitions(const std::vector<std::string>& L, int w, size_t offset, std::vector<Def>& out, std::set<char>& unread, std::vector<std::string>& unreadIds) {
    std::string kw = deckscan::kwBare(deckscan::keywordToken(L[0]));
    const bool titled = cards::titleLines(kw) > 0;
    if (titled) kw.resize(kw.size() - 6);
    const char kind = starts(kw, "*DEFINE_COORDINATE") ? 'c' : starts(kw, "*DEFINE_VECTOR") ? 'v' : starts(kw, "*DEFINE_BOX") ? 'b' : starts(kw, "*DEFINE_CONNECTION") ? 'w' : 'o';
    const bool add = kw == "*DEFINE_CONNECTION_PROPERTIES_ADD";   // Card 1 과 재질마다 두 줄 — 키워드 끝까지
    std::vector<size_t> data;
    for (size_t i = 1; i < L.size(); ++i) if (!cardcut::isCommentLine(L[i])) data.push_back(i);
    while (kind != 'b' && kind != 'w' && !data.empty() && cardcut::isBlank(L[data.back()])) data.pop_back();   // 상자 · 연결의 빈 줄은 기본값을 적은 카드다
    const size_t rows = add ? std::max<size_t>(data.size(), 1) : kind == 'w' || kw == "*DEFINE_BOX_LOCAL" ? 3 : kw == "*DEFINE_COORDINATE_SYSTEM" ? 2 : 1;
    for (size_t k = titled ? 1 : 0; k < data.size(); k += rows + (titled ? 1 : 0)) {
        const auto f = cardcut::cut(L[data[k]], w).f;
        auto cell = [&](size_t q) { int v = 0; return q < f.size() && cards::flagInt(f[q], v) ? v : 0; };
        Def d;
        d.kind = kind;
        d.id = cell(0);
        if (d.id <= 0) {
            if (!f.empty() && f[0].find_first_of("&<") != std::string::npos) { unread.insert(kind); unreadIds.push_back(f[0]); }
            continue;
        }
        d.first = offset + data[k - (titled ? 1 : 0)];
        d.last = offset + data[std::min(k + rows, data.size()) - 1];
        if (kw == "*DEFINE_COORDINATE_SYSTEM" || kw == "*DEFINE_VECTOR") d.base = cell(7);
        std::vector<int> at;
        if (kw == "*DEFINE_COORDINATE_NODES") at = {1, 2, 3};
        else if (kw == "*DEFINE_COORDINATE_VECTOR") at = {7};
        else if (kw == "*DEFINE_VECTOR_NODES") at = {1, 2};
        else if (kind == 'o' && (cell(1) == 2 || cell(1) == 3)) at = {5, 6};   // IOP 2 · 3 만 두 절점으로 방향을 잡는다
        for (int q : at) if (const int n = cell(static_cast<size_t>(q)); n > 0) { d.cells.push_back({offset + data[k], q}); d.nodes.push_back(n); }
        for (size_t q = k + 1; add && q < data.size() && !cardcut::isBlank(L[data[q]]); q += 2) {
            const auto m = cardcut::cut(L[data[q]], w).f;
            int mid = 0;
            d.mats.push_back({offset + data[q], !m.empty() && cards::flagInt(m[0], mid) ? mid : 0});
        }
        out.push_back(d);
    }
}
}  // namespace

const char* label(char kind) { return kind == 'c' ? "좌표계" : kind == 'v' ? "벡터" : kind == 'b' ? "상자" : kind == 'w' ? "점용접 연결" : "스프링 방향"; }
bool defines(const std::string& kw) {
    return starts(kw, "*DEFINE_COORDINATE_") || starts(kw, "*DEFINE_VECTOR") || starts(kw, "*DEFINE_SD_ORIENTATION") || starts(kw, "*DEFINE_CONNECTION_PROPERTIES") ||
           kw == "*DEFINE_BOX" || kw == "*DEFINE_BOX_TITLE" || kw == "*DEFINE_BOX_LOCAL" || kw == "*DEFINE_BOX_LOCAL_TITLE";
}

void Scan::say(char kind, int id, size_t line, bool sure) {
    if (id > 0 && seen_.insert({{kind, id}, sure}).second) refs.push_back({kind, id, line, kw_, sure});
}

int Scan::number(const std::vector<std::string>& f, size_t k) const {
    int v = 0;
    if (k >= f.size() || cards::flagInt(f[k], v)) return v;
    if (!values_ || f[k].find_first_of("&<") == std::string::npos) return 0;
    const std::string l = values_({"*SET_PART_LIST", "1", f[k] + ","})[2];   // 칸 하나를 카드로 꾸며 값을 얻는다
    return cards::flagInt(deckscan::trim(l.substr(0, l.find(','))), v) ? v : 0;
}

std::vector<Ref> Scan::undefined() const {
    std::set<std::pair<char, int>> have;
    for (const auto& d : defs) have.insert({d.kind, d.id});
    std::vector<Ref> out;
    for (const auto& r : refs) if (r.sure && !unread_.count(r.kind) && !have.count({r.kind, r.id})) out.push_back(r);
    return out;
}

void Scan::add(const std::string& line) {
    const size_t n = n_++;
    if (deckscan::isKeywordLine(line)) {
        flush();
        kw_ = deckscan::kwBare(deckscan::keywordToken(line));
        fw_ = keywordFieldWidth(line, deckFw_);
        elemKind_ = 0;
        at_ = 0;
        shell_ = ElementKeywordInfo();
        if (starts(kw_, "*ELEMENT_DISCRETE") || starts(kw_, "*ELEMENT_BEAM")) {
            const auto a = auxElementCard(line);
            if (!a.supported) return;
            cardLines_ = a.lines;
            if (starts(kw_, "*ELEMENT_DISCRETE")) {           // EID PID N1 N2 VID S PF OFFSET
                elemKind_ = 'o'; row_ = 0; w_ = fw_; cells_ = {4};
            } else if (kw_.find("_SCALAR") != std::string::npos || kw_.find("_SCALR") != std::string::npos) {
                // VOL INER CID DOFN1 DOFN2 · VOL INER CID1 CID2 DOFNS — 두께 · 섹션 카드 다음 줄(Vol_I 19-10 · 19-11)
                elemKind_ = 'c'; w_ = realFieldWidth(fw_);
                row_ = 1 + (kw_.find("_THICKNESS") != std::string::npos ? 1 : 0) + (kw_.find("_SECTION") != std::string::npos ? 1 : 0);
                cells_ = kw_.find("_SCALR") != std::string::npos ? std::vector<size_t>{2, 3} : std::vector<size_t>{2};
            }
        } else if (starts(kw_, "*ELEMENT_SHELL") && kw_.find("_MCID") != std::string::npos) {
            shell_ = parseElementKeyword(line);
            if (!shell_.supported || shell_.dataDependent) return;
            elemKind_ = 'c'; row_ = 1; w_ = realFieldWidth(fw_); cells_ = {4};   // THIC1 THIC2 THIC3 THIC4 MCID
        } else if (defines(kw_) || mayRefer(kw_)) {
            block_ = {line};
            blockAt_ = n;
        }
        return;
    }
    if (!block_.empty()) { block_.push_back(line); return; }
    if (!elemKind_ || cardcut::isCommentLine(line) || (at_ == 0 && cardcut::isBlank(line))) return;
    if (at_ == 0 && shell_.family == ElemFamily::SHELL) cardLines_ = elementCardSpan(shell_, deckscan::cardFields(line, fw_), 0).lines;   // 중간절점이 있으면 두께 카드가 하나 더 온다
    if (at_ == row_) {
        const auto f = deckscan::cardFields(line, w_);
        for (size_t k : cells_) say(elemKind_, number(f, k), n, true);
    }
    if (++at_ >= cardLines_) at_ = 0;
}

void Scan::flush() {
    if (block_.empty()) return;
    std::vector<std::string> L{deckFw_ >= 20 ? "*KEYWORD LONG=Y" : deckFw_ == 10 ? "*KEYWORD I10=Y" : "*KEYWORD"};
    L.insert(L.end(), block_.begin(), block_.end());
    block_.clear();
    if (values_) L = values_(L);
    const int w = keywordFieldWidth(L[1], deckFw_) >= 20 ? 20 : 10;
    auto at = [&](size_t i) { return blockAt_ + i - 1; };     // L 의 줄 → 넣은 줄의 차례
    if (defines(kw_)) {
        std::vector<Def> got;
        readDefinitions({L.begin() + 1, L.end()}, w, blockAt_, got, unread_, unreadIds);
        for (auto& d : got) if (d.base > 0) say('c', d.base, d.first, true);
        defs.insert(defs.end(), got.begin(), got.end());
        return;
    }
    // 상자와 점용접 연결 — 데이터 줄의 차례로 센다(빈 줄도 카드다)
    std::vector<size_t> rows;
    for (size_t i = 2; i < L.size(); ++i) if (!cardcut::isCommentLine(L[i])) rows.push_back(i);
    const size_t titles = cards::titleLines(kw_) > 0 ? 1 : 0;
    const auto cell = [&](size_t row, size_t k) { return row < rows.size() ? number(cardcut::cut(L[rows[row]], w).f, k) : 0; };
    if (const BoxCell* b = boxCell(kw_); b && titles + b->row < rows.size()) say('b', cell(titles + b->row, b->cell), at(rows[titles + b->row]), true);
    if (kw_ == "*CONTROL_2D_REMESHING_REGION")                // LTYP 1 인 줄의 PAR1
        for (size_t r = 0; r < rows.size(); ++r) if (cell(r, 0) == 1) say('b', cell(r, 1), at(rows[r]), true);
    if (kw_ == "*DATABASE_ALE_MAT" && cell(0, 1) > 0) refs.push_back({'b', cell(0, 1), at(rows[0]), kw_, false, std::max(cell(0, 1), cell(0, 2))});   // BOXLOW ~ BOXUP
    if (weldMaterial(kw_))                                    // Card 3 은 RS ASFF (빈 칸) TRUE_T CON_ID RFILTF JTOL DMGOPT — CON_ID 가 음수면 파손을 끄고 절댓값이 번호다. DMGOPT 가 -1 이면 한 줄 더 있다
        for (size_t r = titles; r + 2 < rows.size(); r += 3 + titles + (cell(r + 2, 7) == -1 ? 1 : 0)) say('w', std::abs(cell(r + 2, 4)), at(rows[r + 2]), true);
    cardids::references(L, deckFw_, [&](const cardids::Id& r) { if (r.kind == 'c' || r.kind == 'v') say(r.kind, r.id, at(r.line), true); }, nullptr, true);
    if (starts(kw_, "*PART_INERTIA"))                         // IRCS 1 이면 관성 카드 셋 다음에 좌표계 카드(칸 7 = CID)가 온다
        for (const auto& p : part_cards::parts(L, deckFw_)) {
            std::vector<size_t> d;
            for (size_t i = p.card + 1; i <= p.last && i < L.size(); ++i) if (!cardcut::isCommentLine(L[i])) d.push_back(i);
            if (d.size() > 3 && number(cardcut::cut(L[d[0]], w).f, 4) == 1) say('c', number(cardcut::cut(L[d[3]], w).f, 6), at(d[3]), true);
        }
    if (!starts(kw_, "*MAT_")) return;
    // AOPT 가 음수면 그 절댓값이 좌표계 번호다. 자리를 모르는 재질은 음수 칸을 모두 「그럴 수 있다」 로만 말한다
    bool known = true;
    for (int mid : matids::defined(L)) {
        std::string name, cell;
        if (matids::aoptOf(L, mid, name, cell)) { int v = 0; if (cards::flagInt(cell, v) && v < 0) say('c', -v, blockAt_, true); }
        else known = false;
    }
    if (!known)
        for (size_t i = 2; i < L.size(); ++i) {
            if (cardcut::isCommentLine(L[i])) continue;
            const auto f = cardcut::cut(L[i], w).f;
            for (size_t k = 0; k < f.size(); ++k) if (const int v = number(f, k); v < 0) say('c', -v, at(i), false);
        }
}

}  // namespace axisrefs
}  // namespace KooRemapper
