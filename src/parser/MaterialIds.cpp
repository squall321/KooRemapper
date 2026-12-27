// 재질 번호(MID) 공용 훑기 — 구조 재질 블록을 카드 묶음으로 갈라 MID 를 세고, 그 정의를 지우거나 베낀다(MaterialIds.h)
#include "parser/MaterialIds.h"

#include "parser/CardFields.h"
#include "parser/CarryoverPlan.h"
#include "parser/DeckScan.h"
#include "parser/ElementCardLayout.h"

#include <algorithm>
#include <cstdio>

namespace KooRemapper {
namespace matids {

namespace {

bool blankLine(const std::string& l) { return l.find_first_not_of(" \t\r") == std::string::npos; }

// 키워드 줄인가 — 공용 1열 규칙(리더와 같다 · 2026-11-23 3차 7판). 예전엔 첫 비공백 글자가 `*` 면 키워드로 보아, 들여 쓴 `*` 제목 · `*COMMENT`
// 글 속의 `  *MAT_…` 에서 재질 블록을 닫거나 열었다
bool keywordLine(const std::string& l) { return deckscan::isKeywordLine(l); }

// 주석 줄인가 — **1열의 `$`** 뿐이다(Vol_I 17862 · 리더 `KFileReader::isCommentLine` · 섹션 묶음 훑기와 같다). 들여쓴 `$` 줄은 데이터다
// (제목 「  $5 steel」) — 주석으로 건너면 묶음이 한 줄 밀려 다음 카드의 칸(`40.0`)을 MID 로 읽거나 제목 줄 다음부터 세는 넉넉한 셈이
// 진짜 Card 1 을 건넜다(11-08 S8 · S10 의 퇴행)
bool commentLine(const std::string& l) { return !l.empty() && l[0] == '$'; }

// `*MAT_ORIENTED_CRACK` 의 Card 2(SOFT CVELO)는 선택이다(Vol II 2-220) — Card 1 다음 줄이 그 카드인가. 칸이 둘뿐이라 셋째 칸부터 차 있으면 다음 묶음의 Card 1
// 이고(E 가 셋째 칸이다), 앞 두 칸이 수가 아니면 다음 묶음의 제목이다. 제목이 있는 블록에서 그다음 줄이 Card 1 꼴이면(번호 · E) 그 줄은 수로 적은 · 빈 제목이다
bool crackCard2(const std::vector<std::string>& lines, const std::vector<size_t>& rows, size_t card1, int w, bool title) {
    if (card1 + 1 >= rows.size()) return false;
    double v = 0;
    const auto f = deckscan::cardFields(lines[rows[card1 + 1]], w);
    for (size_t k = 0; k < f.size(); ++k) {
        const std::string t = deckscan::trim(f[k]);
        if (!t.empty() && (k >= 2 || (t[0] != '&' && !carryover::realField(t, v)))) return false;
    }
    if (!title || card1 + 2 >= rows.size()) return true;
    const auto g = deckscan::cardFields(lines[rows[card1 + 2]], w);
    long long id = 0;
    return !(g.size() > 2 && carryover::integralField(g[0], id) && carryover::realField(deckscan::trim(g[2]), v));
}

// 묶음 한 벌의 데이터 줄 수(`_TITLE` 제목 줄은 뺀다) — 모르면 -1. Vol II R16 의 카드 요약 그대로(MaterialIds.h 머리말). at — rows 에서 Card 1 의 차례
int setRows(const std::string& base, const std::vector<std::string>& lines, const std::vector<size_t>& rows, size_t at, int w, bool title) {
    const std::string& card1 = lines[rows[at]];
    if (base == "*MAT_ORIENTED_CRACK" || base == "*MAT_017") return crackCard2(lines, rows, at, w, title) ? 2 : 1;
    const bool fluid = base == "*MAT_ELASTIC_FLUID" || base == "*MAT_001_FLUID";
    if (fluid || base == "*MAT_ELASTIC" || base == "*MAT_001") {
        // Card 1.1(EFUNC CNVT ITERLM)은 E < 0 일 때 온다 · Card 2(VC CP)는 `_FLUID` 일 때 온다
        const auto f = deckscan::cardFields(card1, w);
        const std::string e = f.size() > 2 ? deckscan::trim(f[2]) : std::string();
        double ev = 0;
        if (!e.empty() && !carryover::realField(e, ev)) return -1;   // E 가 수가 아니다(매개변수 `&E` 따위) — 지어내지 않는다
        return 1 + (!e.empty() && ev < 0 ? 1 : 0) + (fluid ? 1 : 0);
    }
    static const std::map<std::string, int> fixed = {
        {"*MAT_PLASTIC_KINEMATIC", 2}, {"*MAT_003", 2},
        {"*MAT_VISCOELASTIC", 1}, {"*MAT_006", 1},
        {"*MAT_NULL", 1}, {"*MAT_009", 1},
        {"*MAT_RIGID", 3}, {"*MAT_020", 3},
        {"*MAT_PIECEWISE_LINEAR_PLASTICITY", 4}, {"*MAT_024", 4},
        {"*MAT_MOONEY-RIVLIN_RUBBER", 2}, {"*MAT_027", 2},
    };
    const auto it = fixed.find(base);
    return it == fixed.end() ? -1 : it->second;
}

// Card 1 의 MID — 옛 첫 카드 훑기와 같은 칸 읽기(고정폭 · 어긋난 줄이면 공백 토큰). 정수 글자(부호 · 앞의 0 · 칸 폭)에 더해 실수 꼴의 정수 값
// (`6.0` · `6.000e+00`)도 그 정수로 읽는다 — 리더(`KFileReader::parseInt`)가 그렇게 읽고 정수 칸의 실수 꼴은 `carryover::integralField` 하나로
// 읽는다(섹션 묶음의 SECID 와 같은 규칙 · 적대적 검토 11-08 S8). 정수가 아닌 값 · 0 이하 · int 밖은 0
int midOf(const std::string& card1, int w) {
    const auto f = deckscan::cardFields(card1, w);
    long long x = 0;
    if (f.empty() || !carryover::integralField(f[0], x) || x <= 0 || x > 2147483647LL) return 0;
    return static_cast<int>(x);
}

// MID 칸을 newMid 로 — 고정폭 칸이 수(정수 · 실수 꼴의 정수 `6.0` — `midOf` 가 읽는 꼴)면 그 칸을 오른쪽 맞춤으로, 쉼표 줄이면 첫 값을, 칸이
// 어긋난 줄이면 첫 토큰을 바꾼다(토큰 길이가 바뀌면 고정폭 줄의 뒤 칸이 밀린다 — 칸이 맞는 줄은 그 길로 가지 않는다)
std::string withMid(const std::string& line, int w, int newMid) {
    const std::string val = std::to_string(newMid);
    if (cards::commaCard(line)) return val + line.substr(line.find(','));
    const std::string head0 = deckscan::trim(line.substr(0, std::min(line.size(), static_cast<size_t>(w))));
    long long probe = 0;
    if (!head0.empty() && carryover::integralField(head0, probe) && val.size() <= static_cast<size_t>(w)) {
        std::string head(static_cast<size_t>(w) - val.size(), ' ');
        head += val;
        return line.size() > static_cast<size_t>(w) ? head + line.substr(static_cast<size_t>(w)) : head;
    }
    const size_t a = line.find_first_not_of(" \t");
    if (a == std::string::npos) return line;
    const size_t b = line.find_first_of(" \t", a);
    return line.substr(0, a) + val + (b == std::string::npos ? std::string() : line.substr(b));
}

}  // namespace

bool isStructuralKeyword(const std::string& kw) {
    return kw.rfind("*MAT_", 0) == 0 && kw.rfind("*MAT_ADD_", 0) != 0 && !cards::isThermalMaterialKeyword(kw);
}

Scan scan(const std::vector<std::string>& lines) {
    Scan out;
    const int deckFw = deckFieldWidth(lines);
    for (size_t i = 0; i < lines.size();) {
        if (!keywordLine(lines[i])) { ++i; continue; }
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(lines[i]));
        size_t j = i + 1;
        std::vector<size_t> rows;   // 블록의 데이터 줄(빈 줄 포함 · 주석 뺌)
        for (; j < lines.size() && !keywordLine(lines[j]); ++j)
            if (!commentLine(lines[j])) rows.push_back(j);
        if (!isStructuralKeyword(kw)) { i = j; continue; }
        const std::vector<size_t> all = rows;
        while (!rows.empty() && blankLine(lines[rows.back()])) rows.pop_back();   // 끝의 빈 줄은 여백(마지막 묶음에 모자란 만큼만 카드로 되돌린다)
        Block blk;
        blk.keyword = i;
        blk.end = j;
        blk.width = keywordFieldWidth(lines[i], deckFw) == 20 ? 20 : 10;
        const int w = blk.width;
        const bool title = kw.size() > 6 && kw.compare(kw.size() - 6, 6, "_TITLE") == 0;
        const std::string base = title ? kw.substr(0, kw.size() - 6) : kw;
        const size_t t = title ? 1 : 0;
        size_t rest = std::string::npos;   // 못 가른 자리(행 차례)
        for (size_t a = 0; a < rows.size();) {
            if (a + t >= rows.size()) break;                                  // 묶음이 제목 줄에서 끝났다 — Card 1 이 없다
            const int mid = midOf(lines[rows[a + t]], w);
            const int n = setRows(base, lines, rows, a + t, w, title);
            if (mid <= 0) { rest = a; break; }                                // 묶음의 MID 칸이 정수가 아니다(빈 칸 · 이름표)
            Set s;
            s.mid = mid;
            s.first = rows[a];
            s.card1 = rows[a + t];
            if (n < 0) {
                // 행 수를 모르는 꼴 — 그 묶음의 MID 는 읽고, 그 자리부터 행마다 넉넉히 센다(뒤에 묶음이 더 쌓였는지 모른다)
                s.last = rows.back();
                s.exact = false;
                blk.sets.push_back(s);
                rest = a;
                break;
            }
            if (a + t + static_cast<size_t>(n) > rows.size()) {
                // 마지막 묶음이 모자란다 — 뒤의 빈 줄이 그 카드다(MAT_024 의 2 ~ 4 번 카드를 비운 꼴. 2026-12-28 — 예전엔 여백으로 보아, 베낀 재질에서 빠지고 지운
                //   재질에서는 남았다). 빈 줄도 모자라면 블록 끝까지가 그 묶음이다(뒤에 남는 줄이 없다 · StepForge 도 읽은 만큼 싣는다)
                s.last = all[std::min(a + t + static_cast<size_t>(n), all.size()) - 1];
                s.exact = true;
                blk.sets.push_back(s);
                break;
            }
            s.last = rows[a + t + static_cast<size_t>(n) - 1];
            s.exact = true;
            blk.sets.push_back(s);
            a += t + static_cast<size_t>(n);
        }
        if (rest != std::string::npos) {
            blk.remainder = true;
            // 묶음의 제목 줄은 세지 않는다 — `rest` 는 묶음의 첫 줄이고 `_TITLE` 이면 꼴을 몰라도 제목이다(섹션 묶음 셈과 같다 · 11-08 S10)
            for (size_t r = rest + t; r < rows.size(); ++r) {
                int v = 0;
                if (deckscan::digitsField(lines[rows[r]], w, v)) out.loose.insert(v);
            }
        }
        const size_t bi = out.blocks.size();
        for (size_t k = 0; k < blk.sets.size(); ++k) out.defs[blk.sets[k].mid].emplace_back(bi, k);
        out.blocks.push_back(std::move(blk));
        i = j;
    }
    return out;
}

std::set<int> defined(const std::vector<std::string>& lines) {
    std::set<int> out;
    for (const auto& [mid, at] : scan(lines).defs) {
        (void)at;
        out.insert(mid);
    }
    return out;
}

std::set<int> inUse(const std::vector<std::string>& lines) {
    const Scan s = scan(lines);
    std::set<int> out = s.loose;
    for (const auto& [mid, at] : s.defs) {
        (void)at;
        out.insert(mid);
    }
    return out;
}

int maxId(const std::vector<std::string>& lines) {
    const auto ids = inUse(lines);
    return ids.empty() ? 0 : *ids.rbegin();
}

std::map<int, std::vector<size_t>> definitionLines(const std::vector<std::string>& lines) {
    const Scan s = scan(lines);
    std::map<int, std::vector<size_t>> out;
    for (const auto& [mid, at] : s.defs)
        for (const auto& [b, k] : at) out[mid].push_back(s.blocks[b].sets[k].card1);
    return out;
}

namespace {

// 그 MID 들의 구조 재질 정의를 지울 줄 표시 — 길이를 아는 묶음은 그 묶음 줄만, 블록의 묶음이 다 지워지면(못 가른 자리 없이) 키워드 줄째
// (빈 재질 키워드를 남기지 않는다), 길이를 모르는 첫 묶음은 블록째(예전 그대로 — 뒤에 쌓인 재질이 있는지 모른다), 길이를 모르는 쌓인
// 묶음은 그 자리부터 블록 끝까지. `sets` 에 지운 묶음 수를 더한다
std::vector<bool> maskFor(const Scan& s, size_t n, const std::set<int>& mids, int* sets) {
    std::vector<bool> cut(n, false);
    std::map<size_t, std::set<size_t>> hits;   // 블록 → 지울 묶음
    for (int mid : mids) {
        const auto it = s.defs.find(mid);
        if (it == s.defs.end()) continue;
        for (const auto& [b, k] : it->second) hits[b].insert(k);
    }
    for (const auto& [b, ks] : hits) {
        const Block& blk = s.blocks[b];
        bool whole = !blk.remainder && ks.size() == blk.sets.size();
        if (ks.count(0) && !blk.sets[0].exact) whole = true;
        if (whole) {
            for (size_t l = blk.keyword; l < blk.end && l < n; ++l) cut[l] = true;
        } else {
            for (size_t k : ks) {
                const size_t to = blk.sets[k].exact ? blk.sets[k].last + 1 : blk.end;
                for (size_t l = blk.sets[k].first; l < to && l < n; ++l) cut[l] = true;
            }
        }
        if (sets) *sets += static_cast<int>(ks.size());
    }
    return cut;
}

}  // namespace

std::vector<bool> definitionMask(const std::vector<std::string>& lines, const std::set<int>& mids) {
    return maskFor(scan(lines), lines.size(), mids, nullptr);
}

std::string sweptBy(const std::vector<std::string>& lines, const std::set<int>& mids, const std::set<int>& used,
                    const std::vector<const std::vector<std::string>*>& elsewhere) {
    const Scan s = scan(lines);
    const auto cut = maskFor(s, lines.size(), mids, nullptr);
    std::set<int> safe = mids;   // 지우려는 번호 · 지운 뒤에도 정의가 남는 번호
    for (const auto& b : s.blocks)
        for (const auto& st : b.sets) if (!cut[st.card1]) safe.insert(st.mid);
    for (const auto& b : s.blocks)
        for (const auto& st : b.sets) {
            if (st.exact || !cut[st.card1]) continue;
            for (size_t l = st.card1 + 1; l < b.end; ++l) {
                int v = 0;
                if (commentLine(lines[l]) || !deckscan::digitsField(lines[l], b.width, v) || !used.count(v) || safe.count(v)) continue;
                if (std::any_of(elsewhere.begin(), elsewhere.end(), [v](const auto* L) { return defined(*L).count(v) > 0; })) { safe.insert(v); continue; }
                return "MID " + std::to_string(st.mid) + " 의 재질(" + deckscan::kwBare(deckscan::keywordToken(lines[b.keyword])) +
                       ")은 묶음 한 벌의 카드 수를 몰라 블록 끝까지 지워야 하는데, 같은 키워드 아래에 다른 파트가 쓰는 재질(MID " + std::to_string(v) +
                       ")이 쌓여 있어 그것까지 사라진다. 그 재질을 제 키워드로 떼어 다시 돌리십시오 — 출력 파일을 쓰지 않았습니다";
            }
        }
    return "";
}

Removed removeDefinition(std::vector<std::string>& lines, int mid) {
    Removed r;
    const auto cut = maskFor(scan(lines), lines.size(), {mid}, &r.sets);
    if (r.sets > 0) {
        std::vector<std::string> keep;
        keep.reserve(lines.size());
        for (size_t l = 0; l < lines.size(); ++l)
            if (!cut[l]) keep.push_back(std::move(lines[l]));
        lines.swap(keep);
    }
    r.stillUsed = inUse(lines).count(mid) > 0;
    return r;
}

bool isMidKeyedAddOn(const std::string& kw) {
    if (kw.rfind("*MAT_ADD_", 0) != 0) return false;
    std::string base = kw;
    if (base.size() > 6 && base.compare(base.size() - 6, 6, "_TITLE") == 0) base.resize(base.size() - 6);
    static const std::set<std::string> mid = {
        "*MAT_ADD_EROSION", "*MAT_ADD_DAMAGE_GISSMO", "*MAT_ADD_DAMAGE_DIEM", "*MAT_ADD_FATIGUE", "*MAT_ADD_GENERALIZED_DAMAGE",
        "*MAT_ADD_INELASTICITY", "*MAT_ADD_PERMEABILITY", "*MAT_ADD_PORE_AIR", "*MAT_ADD_PROPERTY_DEPENDENCE", "*MAT_ADD_PZELECTRIC",
        "*MAT_ADD_AIRBAG_POROSITY_LEAKAGE", "*MAT_ADD_BASIC_INCREMENTAL_FAILURE"};
    return mid.count(base) > 0;
}

int removeMidAddOns(std::vector<std::string>& lines, int mid) {
    int n = 0;
    const std::vector<bool> cut = midAddOnMask(lines, mid, n);
    if (n > 0) {
        std::vector<std::string> keep;
        keep.reserve(lines.size());
        for (size_t l = 0; l < lines.size(); ++l)
            if (!cut[l]) keep.push_back(std::move(lines[l]));
        lines.swap(keep);
    }
    return n;
}

std::vector<bool> midAddOnMask(const std::vector<std::string>& lines, int mid, int& n) {
    const int deckFw = deckFieldWidth(lines);
    std::vector<bool> cut(lines.size(), false);
    n = 0;
    for (size_t i = 0; i < lines.size();) {
        if (!keywordLine(lines[i])) { ++i; continue; }
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(lines[i]));
        size_t j = i + 1;
        while (j < lines.size() && !keywordLine(lines[j])) ++j;
        if (isMidKeyedAddOn(kw)) {
            const int w = keywordFieldWidth(lines[i], deckFw) == 20 ? 20 : 10;
            bool title = kw.size() > 6 && kw.compare(kw.size() - 6, 6, "_TITLE") == 0;
            for (size_t r = i + 1; r < j; ++r) {
                if (commentLine(lines[r])) continue;
                if (title) { title = false; continue; }
                if (midOf(lines[r], w) == mid) {
                    for (size_t l = i; l < j; ++l) cut[l] = true;
                    ++n;
                }
                break;
            }
        }
        i = j;
    }
    return cut;
}

std::string copyDefinition(const std::vector<std::string>& lines, int mid, int newMid) {
    const Scan s = scan(lines);
    const auto it = s.defs.find(mid);
    if (it == s.defs.end()) return "";
    const auto [b, k] = it->second.front();
    const Block& blk = s.blocks[b];
    const Set& set = blk.sets[k];
    // 묶음 앞의 주석(머리말 `$#  mid  ro …`)도 싣는다 — 첫 묶음이면 키워드 다음 줄부터, 쌓인 묶음이면 앞 묶음 다음 줄부터
    const size_t from = k == 0 ? blk.keyword + 1 : blk.sets[k - 1].last + 1;
    const size_t to = set.exact ? set.last + 1 : blk.end;
    std::string out = lines[blk.keyword] + "\n";
    for (size_t l = from; l < to; ++l) {
        if (k == 0 && l < set.first && !commentLine(lines[l])) continue;   // 키워드와 첫 묶음 사이는 주석뿐이다(빈 줄은 여백)
        out += (l == set.card1 ? withMid(lines[l], blk.width, newMid) : lines[l]) + "\n";
    }
    return out;
}

bool aoptOf(const std::vector<std::string>& lines, int mid, std::string& kw, std::string& cell) {
    // 키워드 → AOPT 칸(묶음 안의 카드 차례 · 칸 차례, 1 부터) — Vol II R16
    static const std::map<std::string, std::pair<size_t, size_t>> at = {
        {"*MAT_ORTHOTROPIC_ELASTIC", {2, 4}}, {"*MAT_002", {2, 4}}, {"*MAT_ANISOTROPIC_ELASTIC", {3, 8}}, {"*MAT_002_ANIS", {3, 8}},
        {"*MAT_ORTHOTROPIC_THERMAL", {2, 7}}, {"*MAT_021", {2, 7}}, {"*MAT_ORTHOTROPIC_THERMAL_FAILURE", {2, 7}}, {"*MAT_021_FAILURE", {2, 7}},
        {"*MAT_ORTHOTROPIC_THERMAL_CURING", {2, 7}}, {"*MAT_021_CURING", {2, 7}}, {"*MAT_COMPOSITE_DAMAGE", {2, 5}}, {"*MAT_022", {2, 5}},
        {"*MAT_TEMPERATURE_DEPENDENT_ORTHOTROPIC", {1, 3}}, {"*MAT_023", {1, 3}}, {"*MAT_HONEYCOMB", {3, 7}}, {"*MAT_026", {3, 7}},
        {"*MAT_BARLAT_ANISOTROPIC_PLASTICITY", {3, 1}}, {"*MAT_033", {3, 1}}, {"*MAT_NONLINEAR_ORTHOTROPIC", {3, 6}}, {"*MAT_040", {3, 6}},
        {"*MAT_ENHANCED_COMPOSITE_DAMAGE", {2, 5}}, {"*MAT_054", {2, 5}}, {"*MAT_055", {2, 5}}, {"*MAT_LAMINATED_COMPOSITE_FABRIC_SOLID", {3, 1}},
        {"*MAT_058_SOLID", {3, 1}}, {"*MAT_COMPOSITE_FAILURE_SOLID_MODEL", {2, 5}}, {"*MAT_059_SOLID", {2, 5}},
        {"*MAT_ANISOTROPIC_VISCOPLASTIC", {4, 1}}, {"*MAT_103", {4, 1}}, {"*MAT_DAMAGE_1", {4, 1}}, {"*MAT_104", {4, 1}},
        {"*MAT_UNIFIED_CREEP_ORTHO", {3, 1}}, {"*MAT_115_O", {3, 1}}, {"*MAT_HILL_3R_3D", {4, 1}}, {"*MAT_122_3D", {4, 1}},
        {"*MAT_MODIFIED_HONEYCOMB", {3, 7}}, {"*MAT_126", {3, 7}}, {"*MAT_ORTHOTROPIC_SMEARED_CRACK", {3, 4}}, {"*MAT_132", {3, 4}},
        {"*MAT_TRANSVERSELY_ISOTROPIC_CRUSHABLE_FOAM", {3, 1}}, {"*MAT_142", {3, 1}}, {"*MAT_ANISOTROPIC_ELASTIC_PLASTIC", {5, 4}},
        {"*MAT_157", {5, 4}}, {"*MAT_COMPOSITE_MSC", {2, 4}}, {"*MAT_COMPOSITE_MSC_DMG", {2, 4}}, {"*MAT_161", {2, 4}}, {"*MAT_162", {2, 4}},
        {"*MAT_ANISOTROPIC_THERMOELASTIC", {4, 8}}, {"*MAT_189", {4, 8}}, {"*MAT_COMPOSITE_TABULATED_PLASTICITY_DAMAGE", {2, 5}},
        {"*MAT_213", {2, 5}}, {"*MAT_4A_MICROMEC", {2, 1}}, {"*MAT_215", {2, 1}}, {"*MAT_CODAM2", {3, 7}}, {"*MAT_219", {3, 7}},
        {"*MAT_ORTHOTROPIC_SIMPLIFIED_DAMAGE", {2, 4}}, {"*MAT_221", {2, 4}}, {"*MAT_CAZACU_BARLAT", {3, 1}}, {"*MAT_233", {3, 1}},
        {"*MAT_LAMINATED_FRACTURE_DAIMLER_PINHO", {2, 4}}, {"*MAT_LAMINATED_FRACTURE_DAIMLER_CAMANHO", {2, 4}}, {"*MAT_261", {2, 4}},
        {"*MAT_262", {2, 4}}, {"*MAT_TABULATED_JOHNSON_COOK_ORTHO_PLASTICITY", {3, 8}}, {"*MAT_264", {3, 8}}, {"*MAT_PAPER", {7, 1}},
        {"*MAT_274", {7, 1}}, {"*MAT_ANISOTROPIC_HYPERELASTIC", {1, 3}}, {"*MAT_295", {1, 3}},
    };
    const Scan s = scan(lines);
    const auto d = s.defs.find(mid);
    if (d == s.defs.end()) return false;
    const Block& blk = s.blocks[d->second.front().first];
    const Set& set = blk.sets[d->second.front().second];
    kw = deckscan::kwBare(deckscan::keywordToken(lines[blk.keyword]));
    if (kw.size() > 6 && kw.compare(kw.size() - 6, 6, "_TITLE") == 0) kw.resize(kw.size() - 6);
    const auto it = at.find(kw);
    if (it == at.end()) return false;
    size_t card = 0;
    for (size_t i = set.card1; i <= set.last; ++i) {
        if (commentLine(lines[i]) || ++card != it->second.first) continue;
        const auto f = deckscan::cardFields(lines[i], blk.width);
        cell = f.size() < it->second.second ? std::string() : deckscan::trim(f[it->second.second - 1]);
        return true;
    }
    return false;
}

std::string elementAxesMaterial(const std::vector<std::string>& lines, int mid) {
    std::string kw, a;
    double v = 0;
    if (!aoptOf(lines, mid, kw, a)) return {};
    return a.empty() || (carryover::realField(a, v) && v == 0) ? kw : std::string();
}

}  // namespace matids
}  // namespace KooRemapper
