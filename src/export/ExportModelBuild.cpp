// 덱 → 가운데 모델 — 인클루드 정본으로 펼치고, 덱 리더(KFileReader) · 카드 걸음(GridCardWalk) · 세트 정본(set_members)을 불러 채운다(고치지 않는다)
#include "export/ExportMaterials.h"
#include "export/ExportModel.h"
#include "export/ExportTarget.h"       // kDeckFault

#include "assembly/ModelAssembler.h"   // sectionDefinitionLines — 섹션 카드 묶음 셈의 정본
#include "commands/contact_helpers.h"  // ct_parseSets · ct_resolveSetRanges · ct_setMembers
#include "commands/kw_util.h"          // kw_fixedFromFree — 쉼표 줄을 고정 칸으로
#include "core/Mesh.h"
#include "core/Platform.h"
#include "parser/CardCut.h"
#include "parser/CarryoverPlan.h"      // integralField · realField — 덱 정수 · 실수 칸 한 규칙
#include "parser/DeckScan.h"
#include "parser/DeckWriter.h"
#include "parser/ElementCardLayout.h"
#include "parser/GridCardWalk.h"
#include "parser/IncludeClosure.h"
#include "parser/KFileReader.h"
#include "util/MidNodeOrder.h"        // midorder::tet10Edges — 10 절점 사면체의 차례를 좌표로

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <functional>
#include <set>
#include <stdexcept>
#include <string_view>
#include <tuple>

namespace KooRemapper {
namespace solver_export {

namespace {

// ── 축퇴 육면체 접기 ────────────────────────────────────────────────────────

// 여덟 칸(겹친 절점이 있을 수 있다)을 제 꼴로 접는다. 면을 위상 정본(topo::facesOf)에서 얻어 겹친 꼭짓점을 걷고, 남은 면의 수로 꼴을 가른다 —
// 축퇴가 어느 변에서 일어났는지(바닥 변 · 세로 변 · 위 변) 묻지 않는다. 사면체의 LS-DYNA 꼴 n1 n2 n3 n4 n4 n4 n4 n4 (Vol_I *ELEMENT_SOLID Remark 2)는
// 바닥 면이 네 꼭짓점을 다 지나 면 수로 못 가르므로 먼저 본다
bool collapseHex(const int n[8], int out[8], Shape& shape) {
    std::vector<int> uniq(n, n + 8);
    std::sort(uniq.begin(), uniq.end());
    uniq.erase(std::unique(uniq.begin(), uniq.end()), uniq.end());
    if (uniq.size() == 8) { std::copy(n, n + 8, out); shape = Shape::Hex8; return true; }
    if (uniq.size() == 4 && n[4] == n[3] && n[5] == n[3] && n[6] == n[3] && n[7] == n[3]) {
        std::copy(n, n + 4, out);
        shape = Shape::Tet4;
        return true;
    }
    std::vector<std::vector<int>> tri, quad;   // 바깥에서 볼 때 반시계인 절점 번호 — 바닥(k-) 면을 맨 앞에
    const auto& faces = topo::facesOf(ElementType::HEX8);
    for (const size_t fi : {size_t(4), size_t(5), size_t(0), size_t(1), size_t(2), size_t(3)}) {
        std::vector<int> f;
        for (int k = 0; k < 4; ++k) {
            const int v = n[faces[fi].v[k]];
            if (f.empty() || f.back() != v) f.push_back(v);
        }
        while (f.size() > 1 && f.front() == f.back()) f.pop_back();
        std::vector<int> u = f;
        std::sort(u.begin(), u.end());
        if (std::unique(u.begin(), u.end()) != u.end()) {     // 마주보는 꼭짓점이 겹쳤다 — 접힌 면(선)이다
            if (f.size() == 4 && (f[0] == f[2] || f[1] == f[3])) continue;
            return false;
        }
        if (f.size() == 3) tri.push_back(f);
        else if (f.size() == 4) quad.push_back(f);
    }
    auto reversed = [](std::vector<int> f) { std::reverse(f.begin() + 1, f.end()); return f; };   // 바깥 감김 → 안에서 볼 때 감김(첫 절점 그대로)
    auto has = [](const std::vector<int>& f, int v) { return std::find(f.begin(), f.end(), v) != f.end(); };
    if (uniq.size() == 6 && tri.size() == 2 && quad.size() == 3) {
        const std::vector<int> base = reversed(tri[0]);
        for (int k = 0; k < 3; ++k) {
            int up = 0;
            for (const auto& q : quad)
                for (int i = 0; i < 4 && !up; ++i)
                    if (q[static_cast<size_t>(i)] == base[static_cast<size_t>(k)])
                        for (const int d : {1, 3}) {
                            const int v = q[static_cast<size_t>((i + d) % 4)];
                            if (!has(base, v)) up = v;
                        }
            if (!up || !has(tri[1], up)) return false;
            out[k] = base[static_cast<size_t>(k)];
            out[3 + k] = up;
        }
        shape = Shape::Wedge6;
        return true;
    }
    if (uniq.size() == 5 && tri.size() == 4 && quad.size() == 1) {
        const std::vector<int> base = reversed(quad[0]);
        std::copy(base.begin(), base.end(), out);
        for (int v : uniq) if (!has(base, v)) out[4] = v;
        shape = Shape::Pyr5;
        return true;
    }
    if (uniq.size() == 4 && tri.size() == 4 && quad.empty()) {
        const std::vector<int> base = reversed(tri[0]);
        std::copy(base.begin(), base.end(), out);
        for (int v : uniq) if (!has(base, v)) out[3] = v;
        shape = Shape::Tet4;
        return true;
    }
    return false;
}

// ── 펼친 덱을 리더에 먹일 임시 파일 ─────────────────────────────────────────

class TempDeck {
public:
    ~TempDeck() { std::error_code ec; if (!path_.empty()) std::filesystem::remove(path_, ec); }
    // line(줄 차례)이 주는 글을 쓴다 — 없으면(nullptr) 그 줄을 뺀다
    bool write(size_t n, const std::function<const std::string*(size_t)>& line, std::string& why) {
        std::error_code ec;
        path_ = (std::filesystem::temp_directory_path(ec) /
                 (".koorm_export.kr_tmp_" + std::to_string(std::hash<const void*>{}(this)) + "_" +
                  std::to_string(static_cast<long long>(std::filesystem::file_time_type::clock::now().time_since_epoch().count())) + ".k")).string();
        std::ofstream o(path_, std::ios::binary);
        if (!o.is_open()) { why = "펼친 덱을 임시 파일에 쓰지 못했다(" + path_ + ")"; return false; }
        for (size_t i = 0; i < n; ++i) if (const std::string* l = line(i)) o << *l << '\n';
        return deck_write::finish(o, path_, &why);
    }
    const std::string& path() const { return path_; }

private:
    std::string path_;
};

// ── 카드 칸 ─────────────────────────────────────────────────────────────────

int intAt(const std::vector<std::string>& f, size_t i) {
    long long v = 0;
    return i < f.size() && carryover::integralField(f[i], v) ? static_cast<int>(v) : 0;
}
// 칸 하나 — 빈 칸은 0(기본값). 끝까지 수가 아니면 거짓
bool realCell(const std::vector<std::string>& f, size_t i, double& v) {
    v = 0;
    const std::string t = i < f.size() ? deckscan::trim(f[i]) : std::string();
    return t.empty() || carryover::realField(t, v);
}
double realAt(const std::vector<std::string>& f, size_t i) { double v = 0; return realCell(f, i, v) ? v : 0.0; }

// ── 리더에 먹일 줄을 칸 규칙대로 다시 적기 ──────────────────────────────────
//
// 리더(KFileReader)는 `150-2` · `1.x` 의 앞머리만 읽는다 — 여기서는 그런 줄을 말하고(내보낸 덱이 달라진다) 칸을 다 채워 먹인다. 덱의 줄(Deck::lines)은 그대로다.

// 끝까지 수인가 — 지수는 E · D · 글자를 뺀 꼴(`1.5+2`)(리더가 받는 꼴). 넘치는 수는 아니다. inf · nan 은 리더가 그대로 읽어 유한하지 않은 좌표로 거절한다
bool wholeNumber(std::string_view s) {
    size_t i = 0, digits = 0;
    if (s.size() >= 3 && s.size() <= 9 && s.find_first_of("nN") != std::string_view::npos) {
        char* end = nullptr;
        const std::string t(s);
        const double v = std::strtod(t.c_str(), &end);
        return end == t.c_str() + t.size() && !std::isfinite(v);
    }
    auto run = [&] { size_t n = 0; while (i < s.size() && s[i] >= '0' && s[i] <= '9') { ++i; ++n; } return n; };
    if (i < s.size() && (s[i] == '+' || s[i] == '-')) ++i;
    digits = run();
    if (i < s.size() && s[i] == '.') { ++i; digits += run(); }
    if (!digits) return false;
    if (i == s.size()) return digits < 300;
    if (s[i] != 'e' && s[i] != 'E' && s[i] != 'd' && s[i] != 'D') { double v = 0; return cards::wholeReal(std::string(s), v); }
    ++i;
    if (i < s.size() && (s[i] == '+' || s[i] == '-')) ++i;
    const size_t power = run();
    return power > 0 && i == s.size() && (power < 3 || std::isfinite(std::strtod(std::string(s).c_str(), nullptr)));
}

enum class NodeAs { Same, Cells, Odd, NoHold, Bad };   // 그대로 먹인다 · 칸대로 다시 적는다 · 그대로 먹이고 말한다(칸 자리로는 다른 값) · TC/RC 칸이 수가 아니다 · 번호나 좌표가 수가 아니다

// *NODE 한 줄 — NID X Y Z TC RC. 칸이 모두 수이거나 비었으면 칸이 이긴다(왼쪽 · 가운데 맞춤도). 칸에 맞춰 쓰지 않은 줄(낱말 하나가 두 칸에 걸친다)은 리더처럼 띄어쓰기로 본다
NodeAs nodeByCells(const std::string& line, int fw, std::string& out) {
    using sv = std::string_view;
    const bool comma = cards::commaCard(line);
    sv body(line);
    body = body.substr(0, cards::readLength(line, static_cast<size_t>(3 * fw + 3 * realFieldWidth(fw))));      // 여섯 칸 뒤의 글은 뺀다
    auto gap = [](char c) { return c == ' ' || c == '\t' || c == '\r'; };
    auto trimmed = [&](sv s) { while (!s.empty() && gap(s.front())) s.remove_prefix(1); while (!s.empty() && gap(s.back())) s.remove_suffix(1); return s; };
    std::array<sv, 6> cell{}, word{};
    size_t words = 0;
    for (size_t i = 0; i < body.size();) {
        if (gap(body[i]) || body[i] == ',') { ++i; continue; }
        size_t j = i;
        while (j < body.size() && !gap(body[j]) && body[j] != ',') ++j;
        if (words < 6) word[words] = body.substr(i, j - i);
        ++words;
        i = j;
    }
    for (size_t k = 0, at = 0; k < 6 && at <= body.size(); ++k) {
        const size_t edge = at + static_cast<size_t>(k >= 1 && k <= 3 ? realFieldWidth(fw) : fw);
        const size_t end = std::min(comma ? body.find(',', at) : edge, body.size());
        cell[k] = trimmed(body.substr(at, end - at));
        at = end + (comma ? 1 : 0);
        if (!comma && at == body.size()) break;
    }
    auto good = [](const std::array<sv, 6>& f, size_t a, size_t b) { return std::all_of(f.begin() + static_cast<std::ptrdiff_t>(a), f.begin() + static_cast<std::ptrdiff_t>(b), [](sv s) { return s.empty() || wholeNumber(s); }); };
    auto put = [&](const std::array<sv, 6>& f, size_t n) {
        out.clear();
        for (size_t k = 0; k < 6; ++k) { if (k) out += ' '; if (k < n && !f[k].empty()) out += f[k]; else out += '0'; }
        long long id = 0;                                    // 번호가 int 를 넘는 줄은 리더가 거절하게 그대로 둔다
        return carryover::integralField(std::string(f[0]), id) && id > 0;
    };
    const bool coords = !cell[0].empty() && good(cell, 0, 4), free = words >= 4 && good(word, 0, 4);
    if (coords && good(cell, 4, 6)) {
        if (cell == word && words >= 4) return NodeAs::Same;
        const size_t filled = static_cast<size_t>(std::count_if(cell.begin(), cell.end(), [](sv s) { return !s.empty(); }));
        if (free && good(word, 4, 6) && filled != words) return NodeAs::Odd;                        // 찬 칸과 낱말의 수가 다르다 — 낱말 하나가 두 칸에 걸쳤다
        return put(cell, 6) ? NodeAs::Cells : NodeAs::Bad;
    }
    if (free && good(word, 4, 6)) return NodeAs::Same;
    if (!coords && !free) return NodeAs::Bad;
    return put(coords ? cell : word, 4) ? NodeAs::NoHold : NodeAs::Bad;
}

// 칸에 맞춰 쓰지 않은 줄의 번호 — 리더는 빈칸으로 가른 첫 글자를 번호로 읽는다. 정수가 아니면 0
int firstWord(const std::string& line) {
    const size_t a = line.find_first_not_of(" \t");
    int v = 0;
    return a != std::string::npos && cards::toInt(line.substr(a, line.find_first_of(" \t,", a) - a), v) ? v : 0;
}

// 요소 카드 한 줄 — 뒤에 값이 있는 빈 칸을 0 으로 채운 글. 채울 것이 없으면 빈 글. least 는 있어야 할 칸 수(셸은 N4 까지 여섯)
std::string filledCard(const std::string& line, int fw, size_t least) {
    std::vector<std::string> f = cardcut::cut(line, fw).f;
    while (!f.empty() && f.back().empty()) f.pop_back();
    int n = 0;                                               // 번호 줄이 아니면(두께 · 층) 손대지 않는다. 첫 칸이 비었으면 칸에 맞춰 쓰지 않은 줄이다
    if (f.empty() || f[0].empty() || f.size() + 1 < least || std::any_of(f.begin(), f.end(), [&](const std::string& s) { return !s.empty() && !cards::toInt(s, n); })) return std::string();
    if (f.size() >= least && std::none_of(f.begin(), f.end(), [](const std::string& s) { return s.empty(); })) return std::string();
    f.resize(std::max(f.size(), least));
    std::string out;
    for (const auto& s : f) out += (out.empty() ? "" : ",") + (s.empty() ? std::string("0") : s);
    return out;
}
// 그럴 줄인지 빨리 보는 것 — 셸은 여섯 칸이 안 되는 줄도 든다(걸음이 카드마다 다시 본다)
bool mayHaveBlank(const std::string& line, int fw, bool shell) {
    if (cards::commaCard(line)) {
        size_t commas = 0;
        bool empty = true;
        for (const char ch : line) {
            if (ch == '$') break;
            if (ch == ',') { if (empty) return true; empty = true; ++commas; }
            else if (ch != ' ' && ch != '\t' && ch != '\r') empty = false;
        }
        return shell ? commas < 5 : empty && commas < 2;      // 「2,」 — 두 줄 꼴의 PID 를 비웠다
    }
    const size_t last = line.find_last_not_of(" \t\r"), w = static_cast<size_t>(fw);
    if (last == std::string::npos) return false;
    if (shell && last < 5 * w) return true;
    for (size_t p = 0; p + w <= last; p += w) if (const size_t q = line.find_first_not_of(" \t", p); q >= p + w) return true;
    return false;
}

std::string bareTitle(std::string kw) {
    if (kw.size() > 6 && kw.compare(kw.size() - 6, 6, "_TITLE") == 0) kw.resize(kw.size() - 6);
    return kw;
}

struct Builder {
    Model& m;
    std::vector<int> blockOfLine;   // 줄 → 블록 차례(블록 앞의 글은 -1)
    int deckFw = 8;
    bool asWritten = false;         // readAsWritten — 요소를 카드의 칸 그대로 남긴다
    midorder::Tet10Order tets{};    // 매뉴얼 차례가 아닌 10 절점 사면체

    const std::vector<std::string>& L() const { return m.deck.lines; }
    int cardWidth(const Block& b) const { return keywordFieldWidth(L()[b.begin], deckFw) >= 20 ? 20 : 10; }
    // 덱의 줄이 적힌 자리 — 「sub.k:12」
    std::string where(size_t line) const {
        const auto& [file, at] = m.deck.origin[line];
        return Platform::getFilename(m.deck.files[static_cast<size_t>(file)]) + ":" + std::to_string(at);
    }
    void mark(int block, Cls c, const std::string& why, bool mesh = false, bool value = false) { m.marks.push_back({block, c, why, mesh, value}); }

    // 블록의 데이터 줄(주석 뺌 · 빈 줄은 카드 · 끝 빈 줄 뺌)
    std::vector<size_t> dataOf(const Block& b) const {
        std::vector<size_t> d;
        for (size_t j = b.begin + 1; j < b.end; ++j) if (!cardcut::isCommentLine(L()[j])) d.push_back(j);
        while (!d.empty() && cardcut::isBlank(L()[d.back()])) d.pop_back();
        return d;
    }

    bool openDeck(const std::string& path, std::string& why);
    bool refuseParameters(std::string& why, bool resolved = false) const;
    void readAnalysis();
    void readParts();
    std::map<int, std::vector<size_t>> sectionLines() const;
    void readSections();
    bool readMesh(std::string& why);
    void readOther();
    // 모델에 담지 못한 요소 카드의 줄(자료 줄 rows 개)
    void leaveOut(int bi, size_t line, int rows) {
        for (size_t i = line; rows > 0 && i < m.deck.blocks[static_cast<size_t>(bi)].end; ++i)
            if (!cardcut::isCommentLine(L()[i])) { m.reread[i].clear(); --rows; }
        ++m.lostCards[bi];
    }
    void readSets();
    void warn();
};

// 덱을 열어 인클루드를 펼치고 블록 표를 짓는다
bool Builder::openDeck(const std::string& path, std::string& why) {
    Deck& d = m.deck;
    d.path = path;
    std::vector<std::string> mainLines;
    {
        std::ifstream f(path, std::ios::binary);
        if (!f.is_open()) { why = "덱을 열 수 없다: " + path; return false; }
        for (std::string ln; std::getline(f, ln);) {
            if (!ln.empty() && ln.back() == '\r') ln.pop_back();
            if (mainLines.empty() && ln.compare(0, 3, "\xEF\xBB\xBF") == 0) ln.erase(0, 3);
            mainLines.push_back(std::move(ln));
        }
    }
    const size_t endLine = deckscan::firstEndLine(mainLines);
    for (size_t i = endLine + 1; i < mainLines.size(); ++i) if (deckscan::isKeywordLine(mainLines[i])) ++d.afterEndBlocks;
    if (endLine < mainLines.size()) mainLines.resize(endLine + 1);   // `*END` 까지 — 그 뒤는 LS-DYNA 가 읽지 않는다

    const auto clo = include_closure::read(path, mainLines);
    d.files.push_back(path);
    for (const auto& f : clo.files) d.files.push_back(f.path);
    d.includedBy.assign(1, -1);
    for (const auto& f : clo.files) d.includedBy.push_back(static_cast<int>(std::find(d.files.begin(), d.files.end(), f.from) - d.files.begin()) % static_cast<int>(d.files.size()));
    if (clo.refs.empty() && clo.notFollowed.empty()) {
        d.origin.reserve(mainLines.size());
        for (size_t i = 0; i < mainLines.size(); ++i) d.origin.push_back({0, static_cast<int>(i + 1)});
        d.lines = std::move(mainLines);
    } else {
        for (const auto& r : clo.refs) {   // 닫힘은 이미 읽은 파일을 모두 순환이라 한다 — 끌어오는 줄기에 없으면 그저 두 번 적은 것이다
            if (r.what != include_closure::NameRef::What::Cycle) continue;
            std::string at = r.file;
            while (!include_closure::sameFile(at, r.path) && !include_closure::sameFile(at, path)) {
                const auto up = std::find_if(clo.files.begin(), clo.files.end(), [&](const auto& f) { return f.path == at; });
                if (up == clo.files.end()) break;
                at = up->from;
            }
            if (include_closure::sameFile(at, r.path)) continue;
            why = "인클루드를 펼칠 수 없다 — 같은 파일을 두 번 끌어온다: " + r.name + "(" + r.file + ":" + std::to_string(r.firstLine) + ") — 절점 · 요소가 두 번 정의된다. 한 번만 적는다";
            return false;
        }
        std::vector<include_closure::LineOrigin> org;
        if (!include_closure::inlined(mainLines, path, clo, d.lines, why, &org)) {
            why = "인클루드를 펼칠 수 없다 — " + why;
            return false;
        }
        d.origin.reserve(org.size());
        for (const auto& o : org)
            d.origin.push_back({o.file == include_closure::LineOrigin::kMain ? 0 : static_cast<int>(o.file) + 1, static_cast<int>(o.line + 1)});
    }
    // 암호문(PGP) — LS-DYNA 는 푼 글을 그 자리에서 읽는다. 풀 수 없으므로 자리만 적어 두고 뺀다 — 남기면 앞 카드의 자료로 읽히고 낸 파일에도 적힌다. 끝 표시가 없으면 다음 키워드 앞까지다
    static const char* const kSealed = "-----BEGIN PGP MESSAGE-----";
    std::vector<std::pair<std::pair<int, int>, size_t>> sealed;      // (파일 · 줄, 뺀 뒤의 줄 자리)
    if (std::any_of(d.lines.begin(), d.lines.end(), [](const std::string& l) { return l.rfind(kSealed, 0) == 0; })) {
        size_t n = 0;
        bool in = false;
        for (size_t i = 0; i < d.lines.size(); ++i) {
            if (!in && d.lines[i].rfind(kSealed, 0) == 0) { in = true; sealed.push_back({d.origin[i], n}); }
            if (in && deckscan::isKeywordLine(d.lines[i])) in = false;
            const bool last = in && d.lines[i].rfind("-----END PGP MESSAGE-----", 0) == 0;
            if (!in) {
                if (n != i) { d.lines[n] = std::move(d.lines[i]); d.origin[n] = d.origin[i]; }
                ++n;
            }
            if (last) in = false;
        }
        d.lines.resize(n);
        d.origin.resize(n);
        d.sealed = true;
    }
    for (std::string& l : d.lines)                         // 칸이 끝난 뒤(80 칸)의 주석 — 그 안의 쉼표를 칸 구분으로 읽지 않게 뗀다
        if (const size_t c = l.find('$', 80); c != std::string::npos && l[0] != '$') l.resize(c);
    deckFw = d.fieldWidth = deckFieldWidth(d.lines);

    blockOfLine.assign(d.lines.size(), -1);
    for (size_t i = 0; i < d.lines.size(); ++i) {
        if (deckscan::isKeywordLine(d.lines[i])) {
            if (!d.blocks.empty()) d.blocks.back().end = i;
            Block b;
            b.keyword = deckscan::kwBare(deckscan::keywordToken(d.lines[i]));
            b.begin = i;
            b.end = d.lines.size();
            b.file = d.files[static_cast<size_t>(d.origin[i].first)];
            b.line = d.origin[i].second;
            d.blocks.push_back(std::move(b));
        }
        if (!d.blocks.empty()) blockOfLine[i] = static_cast<int>(d.blocks.size()) - 1;
    }
    for (auto& b : d.blocks) {
        b.empty = dataOf(b).empty();
        // 빈 카드만 있는 접촉은 모두 기본값인 접촉이다 — 면을 비우면 모든 요소가 서로 닿는다(Vol_I 78053). 다른 카드의 기본값은 하는 일이 없다
        if (b.empty && b.keyword.rfind("*CONTACT_", 0) == 0) for (size_t i = b.begin + 1; i < b.end; ++i) b.empty = b.empty && cardcut::isCommentLine(L()[i]);
    }
    auto ofMesh = [](const std::string& k) { return k.rfind("*NODE", 0) == 0 || k.rfind("*ELEMENT", 0) == 0 || k.rfind("*PART", 0) == 0 || k.rfind("*SET", 0) == 0 || k.rfind("*INCLUDE", 0) == 0; };
    for (size_t bi = 0; bi < d.blocks.size(); ++bi) {   // 1 열에서 시작하지 않은 키워드는 앞 카드의 자료다(Vol_I 17940) — 카드 하나가 말없이 사라진 덱이다
        const Block& b = d.blocks[bi];
        if (b.keyword == "*TITLE" || b.keyword == "*COMMENT") continue;
        for (size_t i = b.begin + 1; i < b.end; ++i) {
            const size_t g = d.lines[i].find_first_not_of(" \t");
            if (g == std::string::npos || g == 0 || d.lines[i][g] != '*' || g + 1 >= d.lines[i].size() || !std::isalpha(static_cast<unsigned char>(d.lines[i][g + 1]))) continue;
            const std::string kw = deckscan::kwBare(deckscan::keywordToken(d.lines[i].substr(g)));
            mark(static_cast<int>(bi), Cls::Approx, std::string(kDeckFault) + "1 열에서 시작하지 않은 " + kw + " 는 키워드가 아니라 이 카드의 자료다 — LS-DYNA 도 그 카드를 읽지 않는다", false, !ofMesh(kw) && !ofMesh(b.keyword));
        }
    }
    for (const auto& [at, line] : sealed) {   // 앞 카드의 줄이 암호문 안에서 이어질 수 있다 — 다른 파일의 처음에 있으면 이어지지 않는다
        if (line == 0 || d.origin[line - 1].first != at.first || blockOfLine[line - 1] < 0) continue;
        const int bi = blockOfLine[line - 1];
        const Block& b = d.blocks[static_cast<size_t>(bi)];
        if (b.keyword == "*KEYWORD" || b.keyword == "*TITLE" || b.keyword == "*COMMENT") continue;
        const auto rows = dataOf(b);
        const auto after = std::count_if(rows.begin(), rows.end(), [&, from = line](size_t j) { return j >= from; });
        const std::string where = "(" + d.files[static_cast<size_t>(at.first)] + ":" + std::to_string(at.second) + ")";
        mark(bi, rows.empty() ? Cls::Dropped : Cls::Approx, rows.empty() ? "이 카드의 자료가 암호문 안에 있다" + where + " — 읽지 못했다"
             : "이 카드의 줄 뒤에 암호문이 있다" + where + " — 그 안에 이 카드의 나머지 줄이 있으면 빠졌다" + (after ? ". 암호문 뒤의 " + std::to_string(after) + " 줄은 이 카드의 것으로 읽었다 — 암호문 안에서 다른 카드가 시작하면 그 카드의 줄이다" : ""), false, !ofMesh(b.keyword));
        m.marks.back().text = true;
    }
    for (const auto& b : d.blocks)
        if (b.keyword == "*TITLE" && b.begin + 1 < b.end) { d.title = deckscan::trim(d.lines[b.begin + 1]); break; }
    for (const auto& r : clo.refs) {   // 펼쳐 없어진 *INCLUDE 카드도 대장에 오른다
        Block b;
        b.keyword = "*INCLUDE";
        b.begin = b.end = d.lines.size();
        b.file = r.file;
        b.line = static_cast<int>(r.firstLine);
        d.blocks.push_back(std::move(b));
    }
    for (const auto& [at, line] : sealed) {   // 뺀 암호문도 대장에 오른다
        Block b;
        b.keyword = kSealed;
        b.begin = b.end = d.lines.size();
        b.file = d.files[static_cast<size_t>(at.first)];
        b.line = at.second;
        d.blocks.push_back(std::move(b));
    }
    for (const auto& f : clo.files) {   // 펼치며 뺀 인클루드의 *KEYWORD · *END 도 오른다. *END 뒤의 키워드는 주 덱처럼 센다
        auto add = [&](const char* kw, size_t line) {
            Block b;
            b.keyword = kw;
            b.begin = b.end = d.lines.size();
            b.file = f.path;
            b.line = static_cast<int>(line);
            d.blocks.push_back(std::move(b));
        };
        for (size_t i = 0; i < f.lines.size(); ++i)
            if (deckscan::isKeywordLine(f.lines[i]) && deckscan::kwBare(deckscan::keywordToken(f.lines[i])) == "*KEYWORD") add("*KEYWORD", i + 1);
        std::ifstream in(f.path, std::ios::binary);
        size_t n = 0;
        for (std::string ln; std::getline(in, ln); ++n) {
            if (n < f.lines.size()) continue;
            if (n == f.lines.size()) add("*END", n + 1);
            else if (deckscan::isKeywordLine(ln)) ++d.afterEndBlocks;
        }
    }
    return true;
}

// 절점 · 요소 줄의 &변수 — 리더가 0 으로 읽어 좌표 · 연결이 조용히 틀린다. 읽기 전에 거절한다. resolved 면 resolveParameters 가 값으로 적지 못하고 남긴 것이다
bool Builder::refuseParameters(std::string& why, bool resolved) const {
    for (const auto& b : m.deck.blocks) {
        if (b.keyword != "*NODE" && b.keyword.rfind("*ELEMENT_", 0) != 0) continue;
        for (size_t i = b.begin + 1; i < b.end; ++i) {
            if (cardcut::isCommentLine(L()[i]) || !cards::hasParameterRef(L()[i].substr(0, L()[i].find('$')))) continue;
            const auto no = m.deck.undefined.find(i);
            why = b.keyword + (no == m.deck.undefined.end() ? std::string(resolved ? " 줄의 변수 참조(&)를 값으로 적지 못했다 — 정의를 풀지 못했거나 값이 칸에 들지 않는다(" : " 줄에 변수 참조(&)가 있다 — 값으로 바꾸지 않아 읽지 못한다(") : " 줄에 쓴 " + undefinedWhy(no->second) + "(") +
                  m.deck.files[static_cast<size_t>(m.deck.origin[i].first)] + ":" + std::to_string(m.deck.origin[i].second) + ")";
            return false;
        }
    }
    return true;
}

// *PART — 제목(빈 줄도 제목) 다음의 첫 「PID 가 양수인 줄」 이 카드다(리더 parsePartSection · 레시피 readParts 와 같은 규칙). 옵션 카드 수는
// Vol_I *PART Card 3 ~ 11 — INERTIA 셋(IRCS = 1 이면 넷) · REPOSITION · CONTACT · PRINT · ATTACHMENT_NODES · FIELD 하나씩
void Builder::readParts() {
    for (size_t bi = 0; bi < m.deck.blocks.size(); ++bi) {
        Block& b = m.deck.blocks[bi];
        if (b.keyword.rfind("*PART", 0) != 0 || b.begin == b.end) continue;
        const std::string kw = bareTitle(b.keyword);
        const bool composite = kw.rfind("*PART_COMPOSITE", 0) == 0;
        const bool known = kw == "*PART" || composite || kw.rfind("*PART_INERTIA", 0) == 0 || kw.rfind("*PART_CONTACT", 0) == 0 ||
                           kw.rfind("*PART_AVERAGED", 0) == 0 || kw.rfind("*PART_PRINT", 0) == 0 || kw.rfind("*PART_REPOSITION", 0) == 0 ||
                           kw.rfind("*PART_ATTACHMENT_NODES", 0) == 0 || kw.rfind("*PART_FIELD", 0) == 0;
        if (!known) continue;
        const auto d = dataOf(b);
        const int w = cardWidth(b);
        auto fields = [&](size_t li) { return cardcut::cut(L()[li], w).f; };
        auto add = [&](size_t titleLine, const std::vector<std::string>& f) -> Part* {
            const int pid = intAt(f, 0);
            ++b.items;
            const auto ins = m.parts.emplace(pid, Part{});
            if (!ins.second) { mark(static_cast<int>(bi), Cls::Approx, "같은 PID 를 두 번 정의한다 — 앞 정의를 썼다"); return nullptr; }
            Part& p = ins.first->second;
            p.id = pid;
            p.title = deckscan::trim(L()[titleLine]);
            p.block = static_cast<int>(bi);
            return &p;
        };
        if (composite) {   // 층 카드가 블록 끝까지 — 파트 하나
            size_t c = 1;
            if (c < d.size() && deckscan::upper(deckscan::trim(L()[d[c]])).rfind("OPTCARD", 0) == 0) ++c;
            if (c >= d.size() || intAt(fields(d[c]), 0) <= 0) continue;
            const auto f = fields(d[c]);
            Part* p = add(d[0], f);
            if (!p) continue;
            p->composite = true;
            p->elform = intAt(f, 1);
            p->hgid = intAt(f, 5);
            if (cards::has(kw, "_CONTACT")) ++c;
            for (size_t k = c + 1; k < d.size(); ++k) {
                const auto g = fields(d[k]);
                for (size_t a = 0; a < (cards::has(kw, "_LONG") ? 1u : 2u); ++a)
                    if (intAt(g, 4 * a) > 0) {
                        double v = 0;
                        for (size_t q = 1; q < 3; ++q) if (!realCell(g, 4 * a + q, v)) mark(static_cast<int>(bi), Cls::Dropped, kDeckFault + std::string(q == 1 ? "층의 두께" : "층의 각") + " 칸이 수가 아니다(" + deckscan::trim(g[4 * a + q]) + ")", false, true);
                        p->plies.push_back({intAt(g, 4 * a), realAt(g, 4 * a + 1), realAt(g, 4 * a + 2)});
                        p->compositeThickness += p->plies.back().thickness;
                    }
            }
            continue;
        }
        const bool inertia = cards::has(kw, "_INERTIA");
        int fixedExtra = 0;
        for (const char* o : {"_REPOSITION", "_CONTACT", "_PRINT", "_ATTACHMENT_NODES", "_FIELD"}) fixedExtra += cards::has(kw, o) ? 1 : 0;
        for (size_t k = 0; k < d.size();) {
            size_t j = k + 1;
            while (j < d.size() && intAt(fields(d[j]), 0) <= 0) ++j;
            if (j >= d.size()) break;
            const auto f = fields(d[j]);
            if (Part* p = add(d[k], f)) {
                p->secid = intAt(f, 1);
                p->mid = intAt(f, 2);
                p->eosid = intAt(f, 3);
                p->hgid = intAt(f, 4);
                p->tmid = intAt(f, 7);
                for (const auto& [at, what] : {std::make_pair(size_t{5}, "중력 초기화 곡선(GRAV)"), std::make_pair(size_t{6}, "적응 메시(ADPOPT)")})
                    if (realAt(f, at) != 0) mark(static_cast<int>(bi), Cls::Approx, std::string(what) + "은 옮기지 않았다", true, true);
                for (size_t q = 1; q < 3; ++q)
                    if (q < f.size() && cards::hasParameterRef(f[q]))
                        mark(static_cast<int>(bi), Cls::Approx, "SECID · MID 에 변수 참조(&)가 있어 읽지 못했다", false, true);
            }
            size_t extra = static_cast<size_t>(fixedExtra);
            if (inertia) extra += 3 + (j + 1 < d.size() && intAt(fields(d[j + 1]), 4) == 1 ? 1 : 0);
            k = j + 1 + extra;
        }
    }
}

// 섹션 카드의 첫 줄 — SECID → 나온 차례. 묶음 셈의 정본(ModelAssembler::sectionDefinitionLines)은 보 · 이산 · 안전띠 · 입자 섹션과 쉼표로 적은 카드에서 첫 묶음만 안다.
// 앞의 넷은 묶음의 줄 수가 매뉴얼에 있으므로 이어 세고(Vol_I 222580 · 224516 · 225940 · 229201), 쉼표 카드는 고정 칸으로 고쳐 정본에 넘긴다
std::map<int, std::vector<size_t>> Builder::sectionLines() const {
    std::vector<std::string> text;
    std::vector<size_t> at;                            // text 의 줄 → 덱의 줄
    std::map<int, std::vector<size_t>> v;
    for (const Block& b : m.deck.blocks) {
        const bool section = b.begin < b.end && b.keyword.rfind("*SECTION_", 0) == 0;
        if (!section && b.keyword.rfind("*KEYWORD", 0) != 0) continue;
        for (size_t i = b.begin; i < b.end; ++i) {
            text.push_back(i > b.begin && !cardcut::isCommentLine(L()[i]) && cards::commaCard(L()[i]) ? kw_fixedFromFree(L()[i], cardWidth(b)) : L()[i]);
            at.push_back(i);
        }
        const std::string kw = bareTitle(b.keyword);
        const size_t title = kw == b.keyword ? 0 : 1;
        const bool beam = kw == "*SECTION_BEAM";
        const size_t n = beam || kw == "*SECTION_DISCRETE" || kw == "*SECTION_SPH_ELLIPSE" ? 2 : kw == "*SECTION_SEATBELT" || kw == "*SECTION_SPH" ? 1 : 0;
        if (!section || !n) continue;
        std::vector<size_t> d;                         // 빈 줄도 카드다
        for (size_t i = b.begin + 1; i < b.end; ++i) if (!cardcut::isCommentLine(L()[i])) d.push_back(i);
        for (size_t k = title; k < d.size(); k += n + title) {
            const auto f = cardcut::cut(L()[d[k]], cardWidth(b)).f;
            const int sid = intAt(f, 0), ef = beam ? intAt(f, 1) : 0;
            if (sid <= 0) break;
            if (k > title) v[sid].push_back(d[k]);     // 첫 묶음은 정본이 센다
            if (ef == 14) break;                       // 엘보 보 — 압력 줄(Card 2j)이 둘째인지 셋째인지 매뉴얼로 가려지지 않는다(Vol_I 222593 · 222707). 압력을 SECID 로 읽지 않게 여기서 멈춘다
            auto word = [&](size_t j, const char* s) { return j < d.size() && deckscan::upper(deckscan::trim(L()[d[j]])).rfind(s, 0) == 0; };
            if ((ef == 12 && !word(k + 1, "SECTION")) || (ef == 2 && word(k + 2, "OPTCARD"))) ++k;      // 셋째 카드
        }
    }
    for (const auto& [sid, lines] : ModelAssembler::sectionDefinitionLines(text)) for (const size_t i : lines) v[sid].push_back(at[i]);
    for (auto& [sid, lines] : v) std::sort(lines.begin(), lines.end());
    return v;
}

void Builder::readSections() {
    for (const auto& [sid, card1s] : sectionLines()) {
        for (size_t q = 0; q < card1s.size(); ++q) {
            const int bi = blockOfLine[card1s[q]];
            if (bi < 0) continue;
            Block& b = m.deck.blocks[static_cast<size_t>(bi)];
            ++b.items;
            m.sectionCards.emplace(card1s[q], sid);
            if (q) { mark(bi, Cls::Approx, "같은 SECID 를 두 번 정의한다 — 앞 정의를 썼다", false, true); continue; }
            Section s;
            s.id = sid;
            s.block = bi;
            s.card1 = card1s[q];
            s.keyword = bareTitle(b.keyword);
            const int w = cardWidth(b);
            const auto f1 = cardcut::cut(L()[card1s[q]], w).f;
            s.elform = intAt(f1, 1);
            auto odd = [&](const std::vector<std::string>& f, size_t k, const std::string& name) {      // 수가 아닌 칸을 0 으로 읽으면 기본값과 섞인다
                double v = 0;
                if (realCell(f, k, v)) return false;
                if (cards::hasParameterRef(f[k])) mark(bi, Cls::Approx, name + " 칸에 변수 참조(&)가 있어 읽지 못했다", false, true);
                else mark(bi, Cls::Dropped, kDeckFault + name + " 칸이 수가 아니다(" + deckscan::trim(f[k]) + ")", false, true);
                return true;
            };
            odd(f1, 1, "ELFORM");
            if (s.keyword == "*SECTION_SHELL" || s.keyword == "*SECTION_TSHELL") odd(f1, 3, "NIP");
            // 빈 ELFORM 은 기본 정식이다 — 솔리드 1(Vol_I *SECTION_SOLID EQ.1) · 셸 2(*CONTROL_SHELL THEORY 의 기본). 적힌 0 은 그대로 둔다(솔리드 0 은 벌집 정식)
            if (f1.size() < 2 || deckscan::trim(f1[1]).empty()) s.elform = s.keyword == "*SECTION_SHELL" ? 2 : 1;
            s.nip = intAt(f1, 3);
            size_t c2 = card1s[q] + 1;
            while (c2 < b.end && cardcut::isCommentLine(L()[c2])) ++c2;
            if (c2 < b.end) {
                const auto f2 = cardcut::cut(L()[c2], w).f;
                bool unread = false;
                for (size_t k = 0; k < 4; ++k) {
                    s.t[k] = realAt(f2, k);
                    if (s.keyword == "*SECTION_SHELL" || s.keyword == "*SECTION_BEAM") unread = odd(f2, k, "두께") || unread;
                }
                if (unread) s.t.fill(0);                   // 하나라도 모르면 두께를 모르는 섹션이다 — T2 ~ T4 의 0 은 T1 과 같다는 뜻이라 그대로 두면 틀린 두께가 된다
                s.nloc = s.keyword == "*SECTION_SHELL" ? realAt(f2, 4) : 0.0;
            }
            m.sections.emplace(sid, std::move(s));
        }
    }
}

// 절점과 격자 요소(솔리드 · 셸 · 두께 셸) — 리더가 읽은 메시를 카드 걸음의 차례로 옮긴다
bool Builder::readMesh(std::string& why) {
    std::set<ElemFamily> families;
    for (const auto& b : m.deck.blocks)
        if (b.begin < b.end && b.keyword.rfind("*ELEMENT_", 0) == 0) {
            const auto info = parseElementKeyword(L()[b.begin]);
            if (info.family != ElemFamily::NONE && gridReaderReadsKeyword(L()[b.begin])) families.insert(info.family);
        }
    auto familyOfLine = [&](size_t i) {
        const int bi = blockOfLine[i];
        if (bi < 0) return ElemFamily::NONE;
        const std::string& kl = L()[m.deck.blocks[static_cast<size_t>(bi)].begin];
        return gridReaderReadsKeyword(kl) ? parseElementKeyword(kl).family : ElemFamily::NONE;
    };
    std::unordered_map<size_t, std::string> feed;             // 줄 → 리더에 대신 먹일 글(빈 글이면 그 줄을 건너뛴다)
    std::map<int, std::array<size_t, 3>> nodeTrouble;         // *NODE 블록 → 못 읽은 줄 · 칸 자리로는 다른 값인 줄 · TC/RC 를 못 읽은 줄
    std::map<std::pair<int, size_t>, size_t> firstTrouble;    // (블록, 그 셋의 차례) → 첫 줄
    bool gaps = false;                                        // 요소 카드에 빈 칸이 있을지 모른다
    for (size_t bi = 0; bi < m.deck.blocks.size(); ++bi) {
        const Block& b = m.deck.blocks[bi];
        if (b.begin == b.end) continue;
        const int fw = keywordFieldWidth(L()[b.begin], deckFw);
        if (b.keyword == "*NODE") {
            std::string text;
            for (size_t i = b.begin + 1; i < b.end; ++i) {
                if (!deckscan::isDataLine(L()[i])) continue;
                const NodeAs as = nodeByCells(L()[i], fw, text);
                if (as == NodeAs::Same) continue;
                if (as != NodeAs::Odd) feed[i] = as == NodeAs::Bad ? std::string() : text;
                if (as == NodeAs::NoHold) m.reread[i] = text;
                if (as == NodeAs::Cells) continue;
                const size_t what = as == NodeAs::Bad ? 0 : as == NodeAs::Odd ? 1 : 2;
                ++nodeTrouble[static_cast<int>(bi)][what];
                firstTrouble.emplace(std::make_pair(static_cast<int>(bi), what), i);
            }
        } else if (!gaps && b.keyword.rfind("*ELEMENT_", 0) == 0 && gridReaderReadsKeyword(L()[b.begin])) {
            const bool shell = parseElementKeyword(L()[b.begin]).family == ElemFamily::SHELL;
            for (size_t i = b.begin + 1; i < b.end && !gaps; ++i) gaps = deckscan::isDataLine(L()[i]) && mayHaveBlank(L()[i], fw, shell);
        }
    }
    // 리더는 요소를 번호 하나의 표에 담는다 — 솔리드 1 과 셸 1 처럼 족을 건너 겹친 번호는 뒤 정의만 남는다. 그때는 족마다 따로 읽는다
    std::map<ElemFamily, Mesh> meshes;
    auto read = [&](ElemFamily only, Mesh& mesh) {
        TempDeck t;
        const std::string skip;
        auto line = [&](size_t i) -> const std::string* {
            if (only != ElemFamily::NONE) if (const ElemFamily f = familyOfLine(i); f != ElemFamily::NONE && f != only) return nullptr;
            const auto it = feed.find(i);
            return it == feed.end() ? &L()[i] : it->second.empty() ? nullptr : &it->second;
        };
        if (!t.write(L().size(), line, why)) return false;
        try {
            KFileReader reader;
            mesh = reader.readFile(t.path());
        } catch (const std::exception& e) {
            why = e.what();
            const size_t at = why.find(t.path());
            if (at != std::string::npos) why.replace(at, t.path().size(), m.deck.path);
            return false;
        }
        return true;
    };
    Mesh& all = meshes[ElemFamily::NONE];
    if (!read(ElemFamily::NONE, all)) return false;
    if (gaps) {                                               // 비운 칸이 있는 요소 카드 — 카드 걸음이 자리를 알아야 해서 먼저 한 번 읽고, 채운 줄로 다시 읽는다
        const size_t before = feed.size();
        forEachGridCard(L(), all, [&](const GridCard& c) {
            const auto span = elementCardSpan(parseElementKeyword(*c.keyword), c.f, all.solidCardNodes(deckscan::fieldInt(c.f, 1)));
            for (size_t k = 0, i = c.line; k < static_cast<size_t>(span.nodeFirst + span.nodeLines) && i < L().size() && !deckscan::isKeywordLine(L()[i]); ++i) {
                if (cardcut::isCommentLine(L()[i])) continue;
                if (std::string s = filledCard(L()[i], c.fw, k ? 0 : c.family == ElemFamily::SHELL ? 6 : 2); !s.empty()) feed[i] = std::move(s);
                ++k;
            }
        });
        if (feed.size() != before) { all = Mesh(); if (!read(ElemFamily::NONE, all)) return false; }
    }
    const bool split = !all.readerLostElements.empty() && families.size() > 1;
    if (split)
        for (const ElemFamily f : families)
            if (!read(f, meshes[f])) return false;
    auto meshOf = [&](ElemFamily f) -> Mesh& { return split ? meshes[f] : all; };

    m.nodes.reserve(all.nodes.size());
    for (const auto& [id, n] : all.nodes) {
        const Vector3D& p = n.position;
        if (!std::isfinite(p.x) || !std::isfinite(p.y) || !std::isfinite(p.z)) { why = "절점 " + std::to_string(id) + " 의 좌표가 유한한 수가 아니다"; return false; }
        m.nodes.push_back({id, -1, p.x, p.y, p.z});
    }
    m.indexNodes();
    for (size_t bi = 0; bi < m.deck.blocks.size(); ++bi) {   // *NODE 블록마다 절점 수 · 겹친 번호 · TC/RC
        Block& b = m.deck.blocks[bi];
        if (b.keyword != "*NODE" || b.begin == b.end) continue;
        const int fw = keywordFieldWidth(L()[b.begin], deckFw);
        size_t bad = 0, firstBad = 0;
        for (size_t i = b.begin + 1; i < b.end; ++i) {
            if (!deckscan::isDataLine(L()[i])) continue;
            int nid = 0;
            double p[3];
            const auto as = feed.find(i);
            if (as != feed.end() && as->second.empty()) { m.reread[i].clear(); continue; }            // 아래에서 센다
            const std::string& line = as == feed.end() ? L()[i] : as->second;
            auto it = all.nodes.find(nid = firstWord(line));                  // 칸을 넘는 번호(300 → 칸으로는 3)는 다른 절점이 된다
            if (it == all.nodes.end() && deckscan::readNodeLine(line, fw, nid, p)) it = all.nodes.find(nid);
            if (it == all.nodes.end()) { if (!bad++) firstBad = i; m.reread[i].clear(); continue; }
            ++b.items;
            m.nodes[static_cast<size_t>(m.node(nid) - m.nodes.data())].block = static_cast<int>(bi);
            if (it->second.tc || it->second.rc) m.nodeFix.push_back({nid, it->second.tc, it->second.rc, static_cast<int>(bi)});
        }
        if (bad) mark(static_cast<int>(bi), Cls::Dropped, "읽지 못한 절점 줄 " + std::to_string(bad) + " 개(첫 줄 " + where(firstBad) + ")");
    }
    for (const auto& [b, n] : nodeTrouble) {
        const int bi = b;
        auto count = [&, &n = n](size_t k) { return std::to_string(n[k]) + " 개(첫 줄 " + where(firstTrouble.at({bi, k})) + ")"; };
        if (n[0]) mark(bi, Cls::Dropped, std::string(kDeckFault) + "번호나 좌표가 수가 아닌 칸이 있어 읽지 못한 절점 줄 " + count(0));
        if (n[1]) mark(bi, Cls::Approx, std::string(kDeckFault) + "칸 자리와 띄어쓰기가 서로 다른 값인 절점 줄 " + count(1) + " — 띄어쓰기대로 읽었다. LS-DYNA 는 칸 자리로 읽어 다른 절점이 된다");
        if (n[2]) mark(bi, Cls::Dropped, std::string(kDeckFault) + "TC · RC 칸이 수가 아닌 절점 줄 " + count(2) + " — 구속을 읽지 못했다");
    }
    size_t nodeItems = 0;
    for (const auto& b : m.deck.blocks) if (b.keyword == "*NODE") nodeItems += b.items;
    if (nodeItems > m.nodes.size())
        for (size_t bi = 0; bi < m.deck.blocks.size(); ++bi)
            if (m.deck.blocks[bi].keyword == "*NODE" && m.deck.blocks[bi].items)
                mark(static_cast<int>(bi), Cls::Approx, "같은 번호의 절점이 두 번 이상 있다(덱 전체 " + std::to_string(nodeItems - m.nodes.size()) + " 개) — 뒤 정의를 썼다");

    std::map<std::tuple<int, Cls, std::string, bool>, size_t> trouble;   // (블록, 분류, 까닭, 메시를 다시 적는 대상만) → 요소 수
    auto lost = [&](int bi, const std::string& w, Cls c = Cls::Dropped, bool mesh = false) { ++trouble[{bi, c, w, mesh}]; };
    // 요소를 대상으로 내지 못할 까닭 — 덱에 적힌 그대로 읽을 때는 빼지도 말하지도 않는다(그 요소가 표에 그대로 있다). 뺐으면 참
    auto refused = [&](int bi, const std::string& w, Cls c = Cls::Dropped) { if (!asWritten) lost(bi, w, c); return !asWritten; };
    std::set<int> betaCards;                                  // 두께 카드의 BETA 가 0 이 아닌 블록
    m.elems.reserve(all.elements.size());
    m.conn.reserve(all.elements.size() * 8);
    // 그 족의 메시에 있는 요소인가(번호가 같아도 다른 족이면 아니다)
    auto inFamily = [&](ElemFamily fam, int eid) {
        Mesh& mesh = meshOf(fam);
        const Element* e = mesh.getElement(eid);
        if (!e) return false;
        const bool shell = e->type == ElementType::QUAD4;
        return shell == (fam == ElemFamily::SHELL) && (shell || (mesh.thickShellIds.count(eid) != 0) == (fam == ElemFamily::TSHELL));
    };
    auto add = [&](ElemFamily fam, int eid, int bi, const GridCard* c) {
        Block& b = m.deck.blocks[static_cast<size_t>(bi)];
        ++b.items;
        const std::string noPart = std::string(kDeckFault) + "파트 번호(PID)가 비었거나 0 이하인 요소";
        if (!inFamily(fam, eid)) { lost(bi, c && deckscan::fieldInt(c->f, 1) <= 0 ? noPart : "리더가 읽지 못한 요소 카드"); return; }
        Mesh& mesh = meshOf(fam);
        Element* src = mesh.getElement(eid);
        const bool shell = fam == ElemFamily::SHELL, tshell = fam == ElemFamily::TSHELL;
        if (src->indexAssigned) { lost(bi, "같은 족 안에서 겹친 요소 번호(뒤 정의 하나만 썼다)"); return; }
        src->indexAssigned = true;                            // 이미 옮긴 요소의 표지로 쓴다(격자 자리는 이 op 이 쓰지 않는다)
        Elem e;
        e.id = eid;
        e.pid = src->partId;
        if (e.pid <= 0 && refused(bi, noPart)) return;
        e.block = bi;
        e.first = static_cast<uint32_t>(m.conn.size());
        e.family = shell ? Family::Shell : tshell ? Family::TShell : Family::Solid;
        int out[20] = {0};
        const auto& n = src->nodeIds;
        const auto* full = mesh.allNodesOf(eid);
        std::string option;                                  // 절점 수 옵션(_H20 …)
        if (const auto* v = mesh.variantOf(eid)) option = mesh.variantKeywords[static_cast<size_t>(v->kw)];
        if (shell) {
            if ((n[0] <= 0 || n[1] <= 0 || n[2] <= 0) && refused(bi, "절점 칸이 빈 요소")) return;
            std::vector<int> c4;
            for (int k = 0; k < 4; ++k) if (n[static_cast<size_t>(k)] > 0 && std::find(c4.begin(), c4.end(), n[static_cast<size_t>(k)]) == c4.end()) c4.push_back(n[static_cast<size_t>(k)]);
            const auto mid = mesh.shellMidNodes.find(eid);
            if (c4.size() == 4) {
                std::copy(c4.begin(), c4.end(), out);
                e.shape = Shape::Quad4;
                if (mid != mesh.shellMidNodes.end()) {
                    if (std::all_of(mid->second.begin(), mid->second.end(), [](int v) { return v > 0; })) { std::copy(mid->second.begin(), mid->second.end(), out + 4); e.shape = Shape::Quad8; }
                    else refused(bi, "중간절점이 모자란 셸 — 코너 넷만 썼다", Cls::Approx);
                }
            } else if (c4.size() == 3) {
                std::copy(c4.begin(), c4.end(), out);
                e.shape = Shape::Tri3;
                if (mid != mesh.shellMidNodes.end()) {   // Vol_I 꼴 N1 N2 N3 N3 m12 m23 m31 m31
                    if ((n[3] == n[2] || n[3] <= 0) && mid->second[0] > 0 && mid->second[1] > 0 && mid->second[2] > 0) { std::copy(mid->second.begin(), mid->second.begin() + 3, out + 3); e.shape = Shape::Tri6; }
                    else refused(bi, "중간절점이 모자란 셸 — 코너 셋만 썼다", Cls::Approx);
                }
            }
        } else if (full) {
            const bool h20 = full->size() == 20 && (cards::has(option, "_H20") || (option.empty() && mesh.partSolidElform.count(e.pid) && mesh.partSolidElform.at(e.pid) == 23));
            const bool whole = std::all_of(full->begin(), full->end(), [](int v) { return v > 0; });
            std::set<int> corners(full->begin(), full->begin() + static_cast<std::ptrdiff_t>(std::min<size_t>(full->size(), h20 ? 8 : 4)));
            if (whole && src->type == ElementType::TET10 && full->size() == 10 && corners.size() == 4) { std::copy(full->begin(), full->end(), out); e.shape = Shape::Tet10; }
            else if (whole && h20 && corners.size() == 8) { std::copy(full->begin(), full->end(), out); e.shape = Shape::Hex20; }
            else if (refused(bi, whole ? "코너 차례를 확인하지 못한 2차 솔리드(" + std::to_string(full->size()) + " 절점)" : "절점 칸이 모자란 2차 솔리드")) return;
        } else {
            Shape s = Shape::Other;
            const bool gap = std::any_of(n.begin(), n.end(), [](int v) { return v <= 0; });
            if (gap && refused(bi, "절점 칸이 빈 요소")) return;
            if (!gap && collapseHex(n.data(), out, s)) e.shape = s;
            if (tshell && e.shape != Shape::Hex8 && !(e.shape == Shape::Wedge6 && std::set<int>(out, out + 3) == std::set<int>(n.begin(), n.begin() + 4)))
                e.shape = Shape::Other;                      // 두께 셸은 바닥 → 위가 두께다 — 바닥이 삼각인 쐐기만 접는다
        }
        if (e.shape == Shape::Other && refused(bi, "접지 못한 꼴(절점이 겹친 요소)")) return;
        e.n = static_cast<uint8_t>(shapeNodes(e.shape));
        for (int k = 0; k < e.n; ++k) if (!m.node(out[k]) && refused(bi, "정의되지 않은 절점을 쓰는 요소")) return;
        if (!asWritten && e.shape == Shape::Tet10) {                       // N8 ~ N10 이 매뉴얼 차례가 아니면 좌표대로 — 그대로 내면 세 중간절점이 엉뚱한 변에 붙는다
            std::vector<Vector3D> p;
            for (int k = 0; k < 10; ++k) { const Node& nd = *m.node(out[k]); p.emplace_back(nd.x, nd.y, nd.z); }
            std::array<size_t, 6> at{};
            const auto is = midorder::tet10Edges(p, at);
            if (is == midorder::Tet10At::Other) {
                if (!tets.wrong++ || eid < tets.first) tets.first = eid;
                tets.other += at[0] != 0 || at[1] != 1 || at[2] != 2;
                int turned[6];
                for (size_t k = 0; k < 6; ++k) turned[at[k]] = out[4 + k];
                std::copy(turned, turned + 6, out + 4);
                lost(bi, "중간절점이 매뉴얼 차례(N8 = 2-4 · N9 = 3-4 · N10 = 1-4 변의 가운데)가 아니라 좌표대로 바로잡은 10 절점 사면체(덱도 고쳐야 한다 — LS-DYNA 는 덱에 적힌 차례로 읽는다)", Cls::Approx, true);
            } else if (is == midorder::Tet10At::Unclear && at != std::array<size_t, 6>{{0, 1, 2, 3, 4, 5}})
                lost(bi, "중간절점이 어느 변의 것인지 좌표로 가르지 못해 매뉴얼 차례로 읽은 10 절점 사면체", Cls::Approx);
        }
        const auto& edges = midEdges(e.shape);
        for (size_t k = 0; !asWritten && k < edges.size(); ++k) {          // 중간절점이 제 변의 가운데에서 변 길이의 절반보다 먼 요소 — 덱의 연결이 그 꼴이 아닐 수 있다
            const Node &p = *m.node(out[edges[k].first]), &q = *m.node(out[edges[k].second]), &r = *m.node(out[static_cast<size_t>(shapeCorners(e.shape)) + k]);
            const double L2 = (p.x - q.x) * (p.x - q.x) + (p.y - q.y) * (p.y - q.y) + (p.z - q.z) * (p.z - q.z);
            const double dx = r.x - (p.x + q.x) / 2, dy = r.y - (p.y + q.y) / 2, dz = r.z - (p.z + q.z) / 2;
            if (dx * dx + dy * dy + dz * dz > 0.25 * L2) { lost(bi, "중간절점이 제 변에서 먼 2차 요소(덱에 적힌 대로 냈다)", Cls::Approx); break; }
        }
        if (asWritten) {                                     // 카드의 칸 — 셸은 코너 넷(+ 중간절점), 솔리드는 여덟 또는 2차 카드의 전부
            std::vector<int> card = full && !shell ? *full : std::vector<int>(n.begin(), n.begin() + (shell ? 4 : 8));
            if (const auto mid = mesh.shellMidNodes.find(eid); shell && mid != mesh.shellMidNodes.end()) card.insert(card.end(), mid->second.begin(), mid->second.end());
            e.n = static_cast<uint8_t>(std::min<size_t>(card.size(), 255));
            m.conn.insert(m.conn.end(), card.begin(), card.begin() + e.n);
        } else {
            m.conn.insert(m.conn.end(), out, out + e.n);
        }
        const uint32_t ei = static_cast<uint32_t>(m.elems.size());
        m.elems.push_back(e);
        CardAt at;
        if (c) {
            const auto span = elementCardSpan(parseElementKeyword(L()[b.begin]), c->f, mesh.solidCardNodes(deckscan::fieldInt(c->f, 1)));
            at.line = static_cast<int>(c->line);
            at.lines = static_cast<uint8_t>(span.lines);
            at.nodeFirst = static_cast<uint8_t>(span.nodeFirst);
            at.nodeLines = static_cast<uint8_t>(span.nodeLines);
            at.skip = static_cast<uint8_t>(span.nodeFieldSkip);
            at.width = static_cast<uint8_t>(c->fw);
        }
        m.cards.push_back(at);
        if (shell && c && c->thicknessCard) {
            const auto t = shellCardThickness(L(), *c);
            if (std::any_of(t.begin(), t.end(), [](double v) { return !std::isfinite(v); })) lost(bi, std::string(kDeckFault) + "두께 칸이 수가 아닌 요소");
            size_t card2 = c->line + 1;                      // THIC1 ~ 4 다음의 BETA(Vol_I *ELEMENT_SHELL Card 2)
            while (card2 < b.end && cardcut::isCommentLine(L()[card2])) ++card2;
            if (card2 < b.end && realAt(cardcut::cut(L()[card2], realFieldWidth(c->fw)).f, 4) != 0) betaCards.insert(bi);
            if (std::any_of(t.begin(), t.end(), [](double v) { return v > 0; })) {
                std::array<double, 4> a{{0, 0, 0, 0}};
                for (size_t k = 0; k < 4 && k < t.size(); ++k) a[k] = std::isfinite(t[k]) ? t[k] : 0.0;
                m.shellThickness.emplace(ei, a);
            }
        } else if (const auto* v = mesh.variantOf(eid); !asWritten && shell && v && cards::has(option, "_COMPOSITE")) {
            double sum = 0;
            for (const auto& ply : v->extra) for (const auto& p : compositePlies(ply, v->fw, cards::has(option, "_LONG"))) sum += p.thick;
            if (sum > 0 && std::isfinite(sum)) m.shellThickness.emplace(ei, std::array<double, 4>{{sum, sum, sum, sum}});
        }
    };
    std::map<ElemFamily, int> familyBlock;                    // 족의 첫 블록
    auto idOf = [&](const GridCard& c) {
        const int eid = deckscan::fieldInt(c.f, 0), word = inFamily(c.family, eid) ? 0 : firstWord(L()[c.line]);
        return word ? word : eid;
    };
    std::map<std::pair<ElemFamily, int>, int> passed;         // 카드 걸음이 앞 줄의 둘째 줄로 보고 지나간 요소 → 그 블록
    auto rowsOf = [&](const GridCard& c) {                    // 그 카드의 자료 줄 수 — PID 가 빈 카드는 두 줄 꼴로 보이지만, 둘째 줄이 리더가 따로 읽은 요소면 그 앞까지다
        const int span = elementCardSpan(parseElementKeyword(*c.keyword), c.f, all.solidCardNodes(deckscan::fieldInt(c.f, 1))).lines;
        int rows = 1;
        for (size_t i = c.line + 1; rows < span && i < m.deck.blocks[static_cast<size_t>(blockOfLine[c.line])].end; ++i) {
            if (cardcut::isCommentLine(L()[i])) continue;
            const auto f = cardcut::cut(L()[i], c.fw).f;
            const int eid = deckscan::fieldInt(f, 0);
            if (eid != idOf(c) && inFamily(c.family, eid)) {
                const Element& e = *meshOf(c.family).getElement(eid);
                if (e.partId == deckscan::fieldInt(f, 1) && e.nodeIds[0] == deckscan::fieldInt(f, 2) && e.nodeIds[1] == deckscan::fieldInt(f, 3)) { passed[{c.family, eid}] = blockOfLine[c.line]; break; }
            }
            ++rows;
        }
        return rows;
    };
    std::map<ElemFamily, std::unordered_map<int, size_t>> last;   // 겹친 번호가 있는 덱 — (족, 번호) → 마지막 카드의 줄
    if (!all.readerLostElements.empty()) forEachGridCard(L(), all, [&](const GridCard& c) { last[c.family][idOf(c)] = c.line; });
    forEachGridCard(L(), all, [&](const GridCard& c) {
        const int bi = blockOfLine[c.line], eid = idOf(c);
        familyBlock.emplace(c.family, bi);
        const size_t before = m.elems.size();
        if (!last.empty() && last[c.family][eid] != c.line) { ++m.deck.blocks[static_cast<size_t>(bi)].items; lost(bi, "같은 족 안에서 겹친 요소 번호(뒤 정의 하나만 썼다)"); }
        else add(c.family, eid, bi, &c);
        if (m.elems.size() == before) leaveOut(bi, c.line, rowsOf(c));
    });
    // 카드 걸음이 놓친 요소(리더만 읽은 줄)도 옮긴다 — 어느 줄인지 모르면 그 족의 첫 블록에 센다
    for (const auto& [fam, bi] : familyBlock) {
        std::vector<int> left;
        for (const auto& [eid, e] : meshOf(fam).elements) if (!e.indexAssigned && inFamily(fam, eid)) left.push_back(eid);
        for (int eid : left) { const auto p = passed.find({fam, eid}); add(fam, eid, p == passed.end() ? bi : p->second, nullptr); }
    }
    for (const auto& [k, cnt] : trouble) mark(std::get<0>(k), std::get<1>(k), std::get<2>(k) + " " + std::to_string(cnt) + " 개", std::get<3>(k));
    for (size_t bi = 0; bi < m.deck.blocks.size(); ++bi) {   // 연결은 옮겼지만 싣지 못한 옵션 카드(카드를 그대로 남기는 대상은 제 규칙이 말한다)
        const Block& b = m.deck.blocks[bi];
        if (b.begin == b.end || b.keyword.rfind("*ELEMENT_", 0) != 0 || !gridReaderReadsKeyword(L()[b.begin])) continue;
        const std::string& k = b.keyword;
        const int i = static_cast<int>(bi);
        if (cards::has(k, "_ORTHO")) mark(i, Cls::Approx, "요소마다의 재질축(ORTHO)을 옮기지 않았다", true, true);
        if (cards::has(k, "_BETA") || (betaCards.count(i) && !cards::has(k, "_MCID"))) mark(i, Cls::Approx, "요소마다의 재질각(BETA)을 옮기지 않았다", true, true);
        if (cards::has(k, "_MCID")) mark(i, Cls::Approx, "요소마다의 재질 좌표계(MCID)를 옮기지 않았다", true, true);
        if (cards::has(k, "_OFFSET")) mark(i, Cls::Approx, "요소마다의 기준면 어긋남(OFFSET)을 옮기지 않았다", true, true);
        if (cards::has(k, "_DOF")) mark(i, Cls::Approx, "스칼라 절점(DOF)을 옮기지 않았다", true, true);
        if (cards::has(k, "_COMPOSITE")) mark(i, Cls::Approx, "층(재질 · 각)을 옮기지 않았다 — 두께는 층의 합이다", true, true);
        if (parseElementKeyword(L()[b.begin]).conversion || cards::has(k, "_SHL4_TO_SHL8")) mark(i, Cls::Approx, "LS-DYNA 가 읽은 뒤 2차 요소로 바꾸는 카드다 — 덱에 적힌 1차 요소로 냈다", true);
    }
    for (const Elem& e : m.elems) if (e.pid > 0 && !m.parts.count(e.pid)) { Part p; p.id = e.pid; m.parts.emplace(e.pid, p); }
    readOther();
    readSets();
    std::map<std::pair<int, int>, size_t> loose;              // (블록, PID) → *PART 카드가 없는 파트의 요소 수
    for (const Elem& e : m.elems) if (e.pid > 0 && carriesMaterial(e.family) && m.parts.at(e.pid).block < 0) ++loose[{e.block, e.pid}];
    // 메시뿐인 덱(파트 · 섹션 · 재질 카드가 하나도 없다)이면 잃은 것이 없다
    const bool bareMesh = meshDeck(m);
    for (const auto& [at, n] : loose)
        mark(at.first, bareMesh ? Cls::Exact : Cls::Dropped, (bareMesh ? "" : kDeckFault) + std::string("*PART 카드가 덱에 없는 요소 ") + std::to_string(n) + " 개(PID " + std::to_string(at.second) + ") — 재질과 섹션 없이 냈다", true, true);
    return true;
}

// 덱이 시키는 해석의 종류. 근거는 Vol_I — ENDTIM 110603 · IMFLAG 97379-97391 · IMASS 95446-95469 · NEIG 96347(양수면 시각 0 에서 고유치를 세고 끝난다) · SOLN 109113
void Builder::readAnalysis() {
    // 그 카드의 field 째 값 — 카드가 없으면 none, 읽을 수 없으면(&변수 …) unread. said 는 읽지 못한 글(읽었으면 빈 글)
    auto value = [&](const char* kw, size_t field, double none, double unread, std::string* said = nullptr) {
        double v = none;
        for (const Block& b : m.deck.blocks)
            if (b.keyword == kw && b.begin != b.end)
                if (const auto d = dataOf(b); !d.empty()) {
                    const auto f = cardcut::cut(L()[d[0]], cardWidth(b)).f;
                    const std::string t = field < f.size() ? deckscan::trim(f[field]) : std::string();
                    const bool read = t.empty() || carryover::realField(t, v);
                    if (!read) v = unread;
                    else if (t.empty()) v = 0;
                    if (said) *said = read ? std::string() : t;
                }
        return v;
    };
    std::string imflag, neig;
    const double end = value("*CONTROL_TERMINATION", 0, -1, 1), flag = value("*CONTROL_IMPLICIT_GENERAL", 0, 0, 2, &imflag);
    const double modes = flag == 1 ? value("*CONTROL_IMPLICIT_EIGENVALUE", 0, 0, 0, &neig) : 0;
    Analysis& a = m.deck.analysis;
    if (end < 0) return;
    if (!imflag.empty() || !neig.empty()) {                  // 종류를 모른다 — 모델만 옮기고 그 칸을 말한다
        a = Analysis::Mixed;
        m.deck.analysisUnread = imflag.empty() ? "NEIG " + neig : "IMFLAG " + imflag;
    } else if (modes > 0) a = Analysis::Eigen;
    else if (end == 0) return;
    else if (value("*CONTROL_SOLUTION", 0, 0, 0) == 1) a = Analysis::Thermal;
    else if (flag == 0) a = Analysis::Explicit;
    else if (flag != 1) a = Analysis::Mixed;
    else a = value("*CONTROL_IMPLICIT_DYNAMICS", 0, 0, 1) == 0 ? Analysis::Static : Analysis::Dynamic;
}

// 격자 밖 요소 — 보 · 이산 · 질량 · 안전띠 · 플롯
void Builder::readOther() {
    forEachNonGridElementCard(L(), [&](const NonGridElementCard& c) {
        const int bi = blockOfLine[c.line];
        Block& b = m.deck.blocks[static_cast<size_t>(bi)];
        ++b.items;
        const AuxElementCard a = auxElementCard(c.keyword);
        if (!c.known || a.family == AuxFamily::NONE || !a.supported) return;   // 규칙표가 못 옮김으로 말한다
        auto drop = [&](const std::string& w) { mark(bi, Cls::Dropped, w); leaveOut(bi, c.line, a.lines); };
        const auto r = auxCardReadings(a, L()[c.line], keywordFieldWidth(L()[b.begin], deckFw));
        if (auxLineUnreadable(r)) { drop("칸으로 읽지 못한 카드가 있다"); return; }
        const auto& f = auxPrimaryFields(r);
        Elem e;
        e.id = intAt(f, 0);
        e.block = bi;
        e.pid = a.hasPart ? intAt(f, static_cast<size_t>(a.partField)) : 0;
        e.first = static_cast<uint32_t>(m.conn.size());
        switch (a.family) {
            case AuxFamily::BEAM:     e.family = Family::Beam; break;
            case AuxFamily::DISCRETE: e.family = Family::Discrete; break;
            case AuxFamily::MASS:     e.family = Family::Mass; break;
            case AuxFamily::SEATBELT: e.family = Family::Seatbelt; break;
            default:                  e.family = Family::Plotel; break;
        }
        if (e.pid <= 0 && !asWritten && e.family != Family::Mass && e.family != Family::Plotel) { drop(std::string(kDeckFault) + "파트 번호(PID)가 비었거나 0 이하인 카드가 있다"); return; }
        double mass = 0;
        if (e.family == Family::Mass && !realCell(f, 2, mass)) { drop(kDeckFault + std::string("질량 칸이 수가 아닌 카드가 있다")); return; }
        const int want = e.family == Family::Mass ? 1 : 2;
        e.shape = want == 1 ? Shape::Point1 : Shape::Line2;
        e.n = static_cast<uint8_t>(want);
        int nd[2] = {intAt(f, static_cast<size_t>(a.nodeSkip)), want == 2 ? intAt(f, static_cast<size_t>(a.nodeSkip) + 1) : 0};
        for (int k = 0; k < want; ++k)
            if (!asWritten && (nd[k] <= 0 || !m.node(nd[k]))) { drop("절점이 비었거나 정의되지 않은 카드가 있다"); return; }
        const int n3 = e.family == Family::Beam ? intAt(f, static_cast<size_t>(a.nodeSkip) + 2) : 0;       // 방향 절점
        if (!asWritten && n3 > 0 && !m.node(n3)) { drop("절점이 비었거나 정의되지 않은 카드가 있다"); return; }
        m.conn.insert(m.conn.end(), nd, nd + want);
        const uint32_t ei = static_cast<uint32_t>(m.elems.size());
        m.elems.push_back(e);
        CardAt at;
        at.line = static_cast<int>(c.line);
        at.lines = static_cast<uint8_t>(a.lines);
        at.skip = static_cast<uint8_t>(a.nodeSkip);
        at.count = static_cast<uint8_t>(e.family == Family::Beam ? 3 : want);
        at.width = static_cast<uint8_t>(keywordFieldWidth(L()[b.begin], deckFw));
        m.cards.push_back(at);
        if (e.family == Family::Mass) m.mass.emplace(ei, mass);
        if (e.family == Family::Beam) {
            if (n3 > 0) m.beamNode3.emplace(ei, n3);
            if (b.keyword != "*ELEMENT_BEAM") mark(bi, Cls::Approx, "보 옵션 카드의 값을 옮기지 않았다", true, true);
        }
        if (e.pid > 0 && !m.parts.count(e.pid)) { Part p; p.id = e.pid; m.parts.emplace(e.pid, p); }
    });
}

// 세트 카드에서 번호를 적는 칸 [first, last) — head 는 번호(SID) 줄이다. 뜻이 번호가 아닌 칸은 들지 않는다 — _GENERAL 의 옵션 이름과 세그먼트 옵션의 E4 ~ E7(속성) ·
// _COLUMN 과 세그먼트의 값 칸 · SID 뒤의 DA1 ~ SOLVER · 모르는 종류와 옵션(_GENERAL 의 옵션은 Vol_I 43-35 ~ 43-37 · 43-55 ~ 43-58)
std::pair<size_t, size_t> numberCells(const SetDef& kind, const std::vector<std::string>& f, bool head) {
    static const std::set<std::string> known = {"NODE", "PART", "SEGMENT", "SOLID", "SHELL", "BEAM", "TSHELL", "DISCRETE"};
    static const std::map<std::string, size_t> segment = {{"SEG", 5}, {"DSEG", 5}, {"PART", 4}, {"PART_IO", 4}, {"BOX", 4}, {"BOX_SHELL", 4}, {"BOX_SLDIO", 4}, {"BOX_SOLID", 4}, {"SET_SHELL", 4},
                                                          {"SET_SOLID", 4}, {"SET_SLDIO", 4}, {"DPART", 8}, {"DBOX", 8}, {"DBOX_SHELL", 8}, {"DBOX_SOLID", 8}};
    static const std::set<std::string> other = {"NODE", "DNODE", "ELEM", "DELEM", "PART", "DPART", "BOX", "DBOX", "SET_NODE", "DSET_NODE", "SET_SOLID", "SET_SHELL", "SET_BEAM", "SET_TSHELL", "SET_DISCRETE"};
    auto form = [&](const char* s) { return kind.dialect.find(s) != std::string::npos; };
    if (!known.count(kind.type)) return {0, 0};
    if (head || form("COLUMN")) return {0, 1};
    if (form("GENERAL")) {
        const std::string o = f.empty() ? std::string() : deckscan::upper(f[0]);
        const auto s = segment.find(o);
        return {1, kind.type != "SEGMENT" ? (other.count(o) ? 8 : 1) : s != segment.end() ? s->second : 1};
    }
    return {0, kind.type == "SEGMENT" && kind.membersKnown ? 4 : form("INCREMENT") ? 3 : 8};
}

void Builder::readSets() {
    // 세트 정본(ct_parseSets)은 카드를 늘 10 칸으로 자르고 빈 제목 줄을 건너뛴다 — LONG(20 칸) 덱의 카드와 빈 제목이 틀리게 읽힌다. 정본을 고치지 않고,
    // 세트 블록만 모아 20 칸 카드를 10 칸으로 옮기고 빈 제목에 표지를 넣은 줄을 먹인다
    static const char* const kBlankTitle = "\x01";
    std::vector<std::string> S;
    std::vector<int> blockOf;                              // 먹인 줄 → 블록
    std::vector<std::pair<int, std::string>> blind;        // 카드를 읽지 못한 세트의 블록과 까닭
    for (size_t bi = 0; bi < m.deck.blocks.size(); ++bi) {
        Block& b = m.deck.blocks[bi];
        if (b.begin == b.end || b.keyword.rfind("*SET_", 0) != 0) continue;
        b.items = 1;                                       // 세트 하나가 한 블록이다
        const auto d = dataOf(b);
        const bool title = cards::has(b.keyword, "_TITLE");
        const int w = cardWidth(b);
        std::vector<std::string> rows{b.keyword};
        const SetDef kind = ct_parseSets({b.keyword}).front();
        bool head = true;
        std::string trouble = cards::has(b.keyword, "_SMOOTH") ? "이 판이 멤버를 읽지 않는 꼴이다(" + b.keyword + ")" : std::string();
        for (size_t k = 0; k < d.size() && trouble.empty(); ++k) {
            const std::string& line = L()[d[k]];
            if (title && k == 0) { rows.push_back(cardcut::isBlank(line) ? std::string(kBlankTitle) : line); continue; }
            if (cards::hasParameterRef(line)) { trouble = std::string("세트 카드에 변수 참조(&)가 있다 — ") + kNoVariables; break; }
            const std::string body = line.substr(0, cards::cardLength(line, w));
            auto f = cards::commaCard(body) ? deckscan::cardFields(body, w) : cards::fieldsFixed(body, w);
            const auto [first, last] = numberCells(kind, f, head);
            bool over = false;                             // int 를 넘는 번호 — 정본이 말없이 버린다
            for (size_t i = first; i < std::min(last, f.size()) && trouble.empty(); ++i) {
                long long v = 0;
                if (f[i].empty()) continue;
                if (!carryover::integralField(f[i], v) || std::strtoll(f[i].c_str(), nullptr, 10) != v) {   // 정본은 `abc` 를 말없이 버리고 `3x` 는 앞의 숫자만 읽는다
                    trouble = std::string(kDeckFault) + "세트 카드의 번호 칸에 번호가 아닌 글이 있다(" + f[i] + ")";
                    m.badSets.emplace(bi, trouble);
                } else if (v > std::numeric_limits<int>::max() || f[i].size() > 10) {
                    over = true;
                    f[i] = std::to_string(std::min<long long>(v, std::numeric_limits<int>::max()));         // 덱에 없는 번호로 남는다
                }
            }
            std::string row;
            if (!over && (w == 10 || cards::commaCard(line))) row = line;
            else for (const auto& c : f) {
                if (c.size() > 10 && trouble.empty()) trouble = "20 칸 세트 카드의 값이 10 칸을 넘는다: " + c;
                row += std::string(10 - std::min<size_t>(c.size(), 10), ' ') + c;
            }
            if (!cardcut::isBlank(row)) head = false;
            rows.push_back(row);
        }
        if (!trouble.empty()) { mark(static_cast<int>(bi), Cls::Dropped, trouble); blind.push_back({static_cast<int>(bi), trouble}); continue; }
        S.insert(S.end(), rows.begin(), rows.end());
        blockOf.resize(S.size(), static_cast<int>(bi));
    }
    auto defs = ct_parseSets(S);
    for (auto& d : defs) {   // _GENERATE 범위는 한계값이다 — 덱에 정의된 번호로 좁힌다(정본 ct_resolveSetRanges 와 같은 뜻 · 요소 종류까지)
        if (d.title == kBlankTitle) d.title.clear();
        if (d.ranges.empty()) continue;
        SetDef probe = d;
        probe.ids.clear();                                 // 범위만 본다 — 모은 번호를 다시 훑지 않게
        std::vector<int> got;
        auto take = [&](int id) { if (ct_setContains(probe, id)) got.push_back(id); };
        if (d.type == "NODE") for (const Node& n : m.nodes) take(n.id);
        else if (d.type == "PART") for (const auto& p : m.parts) take(p.first);
        else {
            const Family f = d.type == "SOLID" ? Family::Solid : d.type == "SHELL" ? Family::Shell : d.type == "BEAM" ? Family::Beam
                           : d.type == "TSHELL" ? Family::TShell : Family::Discrete;
            for (const Elem& e : m.elems) if (e.family == f) take(e.id);
        }
        d.ids.insert(d.ids.end(), got.begin(), got.end());
        d.rangesResolved = true;
    }
    // 읽지 못한 세트도 번호와 종류는 남긴다 — 빼 두면 그것을 더하는 세트(_ADD · 같은 번호의 _COLLECT)가 「덱에 없는 세트」 로 보고 나머지만으로 다 푼 것이 된다.
    // 번호까지 못 읽었으면 그 종류의 세트가 가리키는 「없는」 번호가 그것인지 알 수 없다
    std::set<std::string> nameless, gathers;               // 번호를 읽지 못한 세트가 있는 종류 · 그 세트가 _COLLECT 인 종류
    for (const auto& [bi, trouble] : blind) {
        const Block& b = m.deck.blocks[static_cast<size_t>(bi)];
        const auto d = dataOf(b);
        const size_t head = cards::has(b.keyword, "_TITLE") ? 1 : 0;
        SetDef s = ct_parseSets({b.keyword}).front();       // 종류
        if (const size_t p = s.type.find("_SMOOTH"); p != std::string::npos) s.type.erase(p, 7);      // *SET_NODE_LIST_SMOOTH 도 절점 세트다
        const auto f = head < d.size() ? cardcut::cut(L()[d[head]], cardWidth(b)).f : std::vector<std::string>();
        s.id = intAt(f, 0);
        if (s.id <= 0) {
            nameless.insert(s.type);
            if (cards::has(b.keyword, "_COLLECT")) gathers.insert(s.type);
            continue;
        }
        s.dialect = cards::has(b.keyword, "_COLLECT") ? "COLLECT" : "";
        s.membersKnown = false;
        s.unread = trouble;
        s.startLine = static_cast<int>(S.size());
        S.push_back(b.keyword);
        blockOf.resize(S.size(), bi);
        defs.push_back(std::move(s));
    }
    auto collects = [](const SetDef& d) { return d.dialect.find("COLLECT") != std::string::npos; };
    for (const auto& d : defs) if (d.id <= 0) { nameless.insert(d.type); if (collects(d)) gathers.insert(d.type); }
    // 그 세트가 들었을 수 있는 세트 — 번호의 범위(음수)로 더하는 것(Vol_I 43-48), 같은 번호끼리 모으는 것(43-2), 그런 세트를 더하는 것
    std::set<std::pair<std::string, int>> open;
    for (bool grew = !nameless.empty(); grew;) {
        grew = false;
        for (const auto& d : defs)
            if (d.id > 0 && nameless.count(d.type) && ((collects(d) && gathers.count(d.type)) || std::any_of(d.memberSets.begin(), d.memberSets.end(), [&](int v) { return v < 0 || open.count({d.type, v}); })))
                grew |= open.insert({d.type, d.id}).second;
    }
    std::map<std::pair<std::string, int>, size_t> first;   // 같은 종류 · 번호는 하나로(_COLLECT — 정본이 합쳐 준다)
    for (const auto& d : defs) {
        const int bi = blockOf[static_cast<size_t>(d.startLine)];
        if (d.id <= 0) { mark(bi, Cls::Dropped, "세트 번호를 읽지 못했다"); continue; }
        const auto key = std::make_pair(d.type, d.id);
        if (const auto it = first.find(key); it != first.end()) { m.sets[it->second].blocks.push_back(bi); continue; }
        first.emplace(key, m.sets.size());
        Set s;
        s.id = d.id;
        s.title = d.title;
        s.blocks.push_back(bi);
        s.kind = d.type == "NODE" ? Set::Kind::Node : d.type == "PART" ? Set::Kind::Part : d.type == "SEGMENT" ? Set::Kind::Segment
               : d.type == "SOLID" ? Set::Kind::Solid : d.type == "SHELL" ? Set::Kind::Shell : d.type == "BEAM" ? Set::Kind::Beam
               : d.type == "TSHELL" ? Set::Kind::TShell : d.type == "DISCRETE" ? Set::Kind::Discrete : Set::Kind::Other;
        SetMembers mem = ct_setMembers(defs, d.id, d.type);
        if (mem.resolved && nameless.count(d.type) && (!mem.note.empty() || open.count(key))) {
            mem.resolved = false;
            mem.why = "번호를 읽지 못한 *SET_" + d.type + " 가 있어, " + (open.count(key) ? "그 세트가 여기에 드는지 알 수 없다" : "더하는 세트 가운데 덱에 없는 번호가 그것인지 알 수 없다");
            mem.note.clear();
        }
        s.resolved = mem.resolved && s.kind != Set::Kind::Other;
        s.why = s.kind == Set::Kind::Other ? "모르는 세트 종류다" : mem.why;
        s.ids = std::move(mem.ids);
        s.segments = std::move(mem.segments);
        if (!mem.note.empty()) mark(bi, Cls::Approx, mem.note);
        m.sets.push_back(std::move(s));
    }
    for (const Set& s : m.sets)
        if (!s.resolved)
            for (int bi : s.blocks)
                if (std::none_of(blind.begin(), blind.end(), [&](const auto& q) { return q.first == bi; })) mark(bi, Cls::Dropped, "세트의 멤버를 정하지 못했다 — " + (s.why.empty() ? std::string("까닭 모름") : s.why));
}

// 덱 자체의 탈 — 부피가 음수이거나 0 인 요소는 파트마다 한 줄. 두께가 0 인 응집 층(섹션이 없어 모르는 것까지)은 탈이 아니고 반올림만큼 음수일 수 있어 요소 크기의 세제곱에 견준다
void Builder::warn() {
    if (const std::string w = midorder::tet10OrderWarning(tets); !w.empty()) m.warnings.push_back(w);
    std::map<std::pair<int, bool>, std::pair<size_t, int>> bad;               // PID · 부피가 0 인가 → 요소 수 · 첫 EID
    for (const Elem& e : m.elems) {
        if (e.family != Family::Solid && e.family != Family::TShell) continue;
        const int* n = m.nodesOf(e);
        const Node& o = *m.node(n[0]);
        double L = 0;
        for (int k = 1; k < e.n; ++k) { const Node& q = *m.node(n[k]); L = std::max({L, std::fabs(q.x - o.x), std::fabs(q.y - o.y), std::fabs(q.z - o.z)}); }
        const double v = signedVolume(m, e);
        const bool flat = v >= -1e-6 * L * L * L;
        if (flat) {
            const auto p = m.parts.find(e.pid);
            const auto s = v > 1e-9 * L * L * L || p == m.parts.end() ? m.sections.end() : m.sections.find(p->second.secid);
            if (s == m.sections.end() || (e.family == Family::Solid && cohesiveForm(s->second.elform))) continue;
        }
        auto& [count, first] = bad[{e.pid, flat}];
        if (!count++ || e.id < first) first = e.id;
    }
    for (const auto& [key, b] : bad)
        m.warnings.push_back(std::string(kDeckFault) + "파트 " + std::to_string(key.first) + " 의 솔리드 · 두께 셸 " + std::to_string(b.first) + " 개(첫 EID " + std::to_string(b.second) +
                             (key.second ? ")의 부피가 0 이다. 절점이 한 면에 모였다" : ")의 부피가 음수다. 절점 차례가 뒤집혔거나 요소가 꼬였다") + " — 덱에 적힌 차례 그대로 냈다. 솔버가 그 요소에서 멈출 수 있다");
}

}  // namespace

bool buildModel(const std::string& deckPath, Model& out, std::string& why, bool resolve) {
    out = Model{};
    Builder b{out, {}, 8};
    if (!b.openDeck(deckPath, why)) return false;
    if (resolve) resolveParameters(out.deck, out.marks); else findIdLines(out.deck, out.marks);
    if (!b.refuseParameters(why, resolve)) return false;
    b.readAnalysis();
    b.readParts();
    b.readSections();
    readMaterials(out);
    if (!b.readMesh(why)) return false;
    b.warn();
    classifyParts(out);
    joinGlassNodes(out);
    return true;
}

bool readAsWritten(const std::string& deckPath, Model& out, std::string& why) {
    out = Model{};
    Builder b{out, {}, 8, true};
    if (!b.openDeck(deckPath, why) || !b.refuseParameters(why)) return false;
    b.readParts();                       // _GENERATE 파트 세트가 덱의 파트 번호로 좁힌다
    return b.readMesh(why);
}

}  // namespace solver_export
}  // namespace KooRemapper
