// 새 절점을 부모 절점 규칙으로 목록 절점 세트 · 초기 속도 · SPC 절점 줄에 넣는다(사용자 결정 K23 · 2026-12-14 — 결정 원문은 헤더)
#include "parser/NewNodeRefs.h"

#include "parser/CardCut.h"
#include "parser/CardFields.h"
#include "parser/DeckScan.h"
#include "parser/ElementCardLayout.h"
#include "parser/IncludeClosure.h"
#include "parser/NodeRefs.h"

#include <algorithm>
#include <array>
#include <charconv>
#include <fstream>
#include <cstdlib>
#include <map>
#include <set>
#include <sstream>
#include <unordered_map>
#include <unordered_set>

namespace KooRemapper {
namespace newnoderefs {
namespace {

using cards::has;
using cards::starts;
using cards::toInt;
using cardcut::cut;

// 목록 절점 세트 한 블록(세트 하나) — 넣는 꼴(LIST · _SMOOTH · 맨 *SET_NODE)과 경고만 하는 꼴(COLUMN · GENERAL · GENERATE)
struct SetDef {
    enum Kind { List, Column, General, Range };
    Kind kind = List;
    size_t src = 0;            // Source 차례
    size_t after = 0;          // 블록의 마지막 데이터 줄 — 새 멤버 줄을 그 뒤에 넣는다
    int w = 10;                // 멤버 줄의 칸 폭(1-8 칸 표 — LONG 이면 20)
    int sid = 0;
    std::string kw;            // 블록 키워드(대문자 · 접미사 뗌)
    bool opaque = false;       // `&` 매개변수 칸 — 멤버를 단정하지 못한다(넓히지 않는다)
    std::vector<int> readMem;  // 매개변수 세트가 읽힌 줄에서 가진 부모 · 새 절점(경고를 부모가 걸릴 때만 낸다 — 12-20 D3)
    std::vector<std::array<long long, 3>> ranges;   // GENERATE — (시작 · 끝 · 증분 — 0 이면 1)
    std::vector<int> added;    // 넣을 새 절점(지은 차례)
    bool inRange(long long n) const {
        for (const auto& r : ranges) {
            const long long lo = std::min(r[0], r[1]), hi = std::max(r[0], r[1]), inc = r[2] > 0 ? r[2] : 1;
            if (n >= lo && n <= hi && (n - r[0]) % inc == 0) return true;
        }
        return false;
    }
};

// 한 절점의 *INITIAL_VELOCITY_NODE 값 · *BOUNDARY_SPC_NODE 자유도(여러 줄이면 줄마다)
struct IvEntry { std::array<double, 6> v{}; int icid = 0; bool ok = true; };
struct SpcEntry { int cid = 0; unsigned mask = 0; bool ok = true; };

// op 하나의 셈 — 글은 op 이 처음 나온 차례로 낸다
struct Tally {
    std::string op;
    size_t born = 0;
    size_t iv = 0, spc = 0;
    std::map<size_t, size_t> setAdd;                        // 세트 차례 → 넣은 수
    std::map<size_t, size_t> warnLoad, warnRange, warnForm, warnInclude, warnInterp;
    std::set<int> offSurface;                               // 세트에 넣었는데 그 세트 절점만으로 이룬 겉면 위가 아닌 새 절점(12-20 Q1)
    std::set<int> offSurfaceSids;
    size_t ivDone = 0, spcDone = 0;                         // 이미 줄이 있던 새 절점(같은 자리 옮기기가 옮겨 둔 줄 — 더하지 않는다)
    std::map<std::string, size_t> warnCard;                 // 그 밖의 절점 줄 카드 → 새 절점 수
    size_t ivPartial = 0, ivFrame = 0, ivConflict = 0, spcPartial = 0, spcFrame = 0, spcConflict = 0;
};

std::string upperOf(std::string s) { return cards::upper(std::move(s)); }

bool parseReal(const std::string& s, double& out) {
    if (s.empty()) { out = 0.0; return true; }   // 빈 칸 = 기본값 0
    char* end = nullptr;
    out = std::strtod(s.c_str(), &end);
    return end && *end == '\0';
}
bool parseIntField(const std::string& s, int& out) {
    if (s.empty()) { out = 0; return true; }
    if (toInt(s, out)) return true;
    double d = 0.0;
    if (!parseReal(s, d) || d != static_cast<double>(static_cast<long long>(d))) return false;
    out = static_cast<int>(d);
    return true;
}
std::string intField(long long v, int w) {
    std::string s = std::to_string(v);
    return static_cast<int>(s.size()) < w ? std::string(static_cast<size_t>(w) - s.size(), ' ') + s : s;
}
std::string sidList(const std::vector<std::pair<int, size_t>>& v) {
    std::string s;
    for (size_t k = 0; k < v.size() && k < 8; ++k) s += (k ? " · " : "") + std::string("SID ") + std::to_string(v[k].first) + " +" + std::to_string(v[k].second);
    if (v.size() > 8) s += " 외 " + std::to_string(v.size() - 8) + " 개";
    return s;
}

}  // namespace

NodeDofs commonDofs(const std::vector<int>& parents, const std::function<NodeDofs(int)>& of) {
    static const std::array<unsigned, 8> kMask = {0, 1, 2, 4, 3, 6, 5, 7};   // 코드 → x 1 · y 2 · z 4
    auto mask = [](int code) { return code > 0 && code < 8 ? kMask[static_cast<size_t>(code)] : 0u; };
    auto code = [](unsigned m) { return static_cast<int>(std::find(kMask.begin(), kMask.end(), m) - kMask.begin()); };
    unsigned t = parents.empty() ? 0u : 7u, r = t;
    for (int p : parents) {
        const NodeDofs d = of(p);
        t &= mask(d.tc);
        r &= mask(d.rc);
        if (!t && !r) break;
    }
    return {code(t), code(r)};
}

std::string realField(double v, int width) {
    if (v == 0.0) v = 0.0;   // -0 을 0 으로
    // 후보 — 가장 짧게 되살아나는 글 · 고정 소수(자릿수를 줄여 가며) · 지수 꼴. 칸에 드는 것 가운데 되읽은 값이 가장 가까운 것(같으면 앞 후보)
    std::vector<std::string> cand;
    char buf[64];
    const auto r = std::to_chars(buf, buf + sizeof(buf), v);
    if (r.ec == std::errc()) {
        std::string s(buf, r.ptr);
        if (s.find_first_of(".eEn") == std::string::npos) s += ".0";
        cand.push_back(s);
    }
    for (int p = 9; p >= 1; --p) {
        const auto f = std::to_chars(buf, buf + sizeof(buf), v, std::chars_format::fixed, p);
        if (f.ec == std::errc() && static_cast<int>(f.ptr - buf) <= width) { cand.emplace_back(buf, f.ptr); break; }
    }
    cand.push_back(formatRealField(v, width));
    std::string best;
    double err = -1.0;
    for (auto s : cand) {
        while (!s.empty() && s.front() == ' ') s.erase(s.begin());
        if (s.empty() || static_cast<int>(s.size()) > width) continue;
        const double back = std::strtod(s.c_str(), nullptr);
        const double e = back > v ? back - v : v - back;
        if (err < 0.0 || e < err) { err = e; best = s; }
    }
    return std::string(static_cast<size_t>(width) - std::min(best.size(), static_cast<size_t>(width)), ' ') + best;
}

Result expand(const std::vector<Source>& sources, int deckFw, const std::vector<Born>& bornAll,
              const std::function<bool(int)>& alive, const std::map<int, std::vector<int>>* lumpParts) {
    Result res;
    std::vector<const Born*> born;
    for (const auto& b : bornAll)
        if (b.id > 0 && !b.parents.empty() && (!alive || alive(b.id))) born.push_back(&b);
    if (born.empty()) return res;

    // 부모 · 새 절점만 담는다(전체 절점 세트가 1,300만 멤버인 덱이 있다 — NodeRefs.h)
    std::unordered_set<int> need;
    for (const auto* b : born) {
        need.insert(b->id);
        for (int p : b->parents) need.insert(p);
        for (const auto& f : b->faces) need.insert(f.begin(), f.end());   // 부모 꼴을 담는 겉면의 꼭짓점(Q1 — 그 세트에 다 드나)
    }
    // 덩어리 세트 판정(G2) — 새 절점의 파트 가운데 안쪽 꼭짓점이 있는 파트의 꼭짓점도 담는다(세트가 그 파트를 다 품나)
    std::set<int> lumpPids;
    if (lumpParts)
        for (const auto* b : born)
            if (b->facesKnown)
                for (int p : b->parts)
                    if (auto it = lumpParts->find(p); it != lumpParts->end() && lumpPids.insert(p).second) need.insert(it->second.begin(), it->second.end());

    std::vector<SetDef> sets;
    std::unordered_map<int, std::vector<size_t>> setsOf;     // 절점 → 그 절점이 든 세트(LIST · COLUMN · GENERAL 의 NODE 줄)
    std::map<int, std::vector<int>> setRefs;                  // _ADD · _INTERSECT · GENERAL 의 SET_NODE — 세트 → 품은 세트
    std::set<int> loadDirect;                                 // *LOAD_NODE_SET 이 쓰는 SID
    std::set<int> interpDirect;                               // *CONSTRAINED_INTERPOLATION ITYP 1 의 독립 절점 세트 SID(12-20 Q2)
    std::unordered_map<int, std::vector<IvEntry>> ivOf;
    std::unordered_map<int, std::vector<SpcEntry>> spcOf;
    std::map<std::string, std::unordered_set<int>> cardNodes; // 그 밖의 절점 줄 카드 → 가리킨 절점
    struct Target { bool found = false; size_t src = 0, after = 0; int w = 10; };
    Target ivTarget, spcTarget;                               // 새 줄을 넣을 블록 — 주 덱의 마지막 블록(없으면 덧붙인 블록의 마지막)
    auto noteTarget = [&](Target& t, size_t src, size_t after, int w) {
        if (t.found && t.src == 0 && src != 0) return;        // 주 덱 블록이 먼저다
        t.found = true; t.src = src; t.after = after; t.w = w;
    };

    static const char* const kWarnCards[] = {"*LOAD_NODE_POINT", "*CONSTRAINED_EXTRA_NODES_NODE", "*ELEMENT_MASS",
                                             "*BOUNDARY_PRESCRIBED_MOTION_NODE", "*DATABASE_HISTORY_NODE"};
    for (size_t si = 0; si < sources.size(); ++si) {
        const auto& S = sources[si];
        if (!S.lines) continue;
        const auto& L = *S.lines;
        for (const auto& b : cardcut::blocks(L)) {
            const std::string& kw = b.kw;
            const int ifw = keywordFieldWidth(L[b.kwLine], deckFw);
            const int w10 = ifw >= 20 ? 20 : 10;
            if (starts(kw, "*SET_NODE")) {
                const noderefs::ListCard lc = noderefs::listCardOf(kw);
                const size_t head = static_cast<size_t>(cards::titleLines(kw)) + 1;
                if (b.data.size() < head) continue;
                SetDef d;
                d.src = si; d.after = b.data.back(); d.w = w10; d.kw = kw;
                const std::string& card1 = L[b.data[head - 1]];
                const auto c1 = cut(card1, w10);
                if (cards::hasParameterRef(card1) || c1.f.empty() || !toInt(c1.f[0], d.sid)) d.opaque = true;
                std::vector<int> mem;
                if (lc == noderefs::ListCard::SetNodeList || lc == noderefs::ListCard::SetNodeColumn || lc == noderefs::ListCard::SetNodeGeneral) {
                    d.kind = lc == noderefs::ListCard::SetNodeList ? SetDef::List : lc == noderefs::ListCard::SetNodeColumn ? SetDef::Column : SetDef::General;
                    for (size_t m = head; m < b.data.size(); ++m) {
                        const std::string& ln = L[b.data[m]];
                        // `&` 줄은 세트를 단정하지 못하게 한다 — 그 줄의 숫자 칸은 읽힌 멤버로만 적는다(경고를 부모가 걸릴 때만 내려고 · 넓히지 않는다 · 12-20 D3)
                        if (cards::hasParameterRef(ln)) d.opaque = true;
                        const auto c = cut(ln, w10);
                        if (lc == noderefs::ListCard::SetNodeGeneral) {
                            if (c.f.empty()) continue;
                            const std::string opt = upperOf(c.f[0]);
                            if (opt == "SET_NODE")
                                for (size_t q = 1; q < c.f.size() && q < 8; ++q) { int v = 0; if (toInt(c.f[q], v) && v > 0) setRefs[d.sid].push_back(v); }
                            if (opt != "NODE") continue;
                        }
                        for (int q : noderefs::listCardFields(lc)) {
                            if (static_cast<size_t>(q) >= c.f.size()) continue;
                            int v = 0;
                            if (toInt(c.f[static_cast<size_t>(q)], v) && v > 0 && need.count(v)) mem.push_back(v);
                        }
                    }
                } else if (has(kw, "_GENERATE")) {
                    d.kind = SetDef::Range;
                    const bool incr = has(kw, "_INCREMENT");
                    for (size_t m = head; m < b.data.size(); ++m) {
                        const std::string& ln = L[b.data[m]];
                        if (cards::hasParameterRef(ln)) { d.opaque = true; continue; }
                        const auto c = cut(ln, w10);
                        std::vector<long long> v;
                        for (const auto& f : c.f) { int x = 0; v.push_back(toInt(f, x) ? x : 0); }
                        if (incr) { if (v.size() >= 2) d.ranges.push_back({v[0], v[1], v.size() >= 3 ? v[2] : 1}); }
                        else for (size_t k = 0; k + 1 < v.size(); k += 2) if (v[k] || v[k + 1]) d.ranges.push_back({v[k], v[k + 1], 1});
                    }
                } else {
                    // _ADD · _INTERSECT(+ _ADVANCED) — 멤버가 세트 번호다. 하중이 쓰는 세트를 따라가려고만 적는다(넉넉히 — 칸마다 정수)
                    if (!d.opaque)
                        for (size_t m = head; m < b.data.size(); ++m) {
                            const auto c = cut(L[b.data[m]], w10);
                            for (const auto& f : c.f) { int v = 0; if (toInt(f, v) && v > 0) setRefs[d.sid].push_back(v); }
                        }
                    continue;
                }
                const size_t idx = sets.size();
                if (!d.opaque) for (int v : mem) setsOf[v].push_back(idx);
                else d.readMem = std::move(mem);
                sets.push_back(std::move(d));
                continue;
            }
            if (starts(kw, "*LOAD_NODE_SET")) {
                const bool once = kw == "*LOAD_NODE_SET_ONCE";   // Card 1 · Card 2 짝(Vol_I *LOAD_NODE)
                for (size_t m = 0; m < b.data.size(); m += once ? 2 : 1) {
                    const auto c = cut(L[b.data[m]], w10);
                    int v = 0;
                    if (!c.f.empty() && toInt(c.f[0], v) && v != 0) loadDirect.insert(std::abs(v));
                }
                continue;
            }
            if (kw == "*INITIAL_VELOCITY_NODE") {   // NID VX VY VZ VXR VYR VZR ICID(Vol_I 192116)
                for (size_t m : b.data) {
                    const std::string& ln = L[m];
                    const auto c = cut(ln, w10);
                    int nid = 0;
                    if (c.f.empty() || !toInt(c.f[0], nid) || !need.count(nid)) continue;
                    IvEntry e;
                    e.ok = !cards::hasParameterRef(ln);
                    for (size_t k = 0; k < 6 && e.ok; ++k) e.ok = parseReal(k + 1 < c.f.size() ? c.f[k + 1] : std::string(), e.v[k]);
                    if (e.ok) e.ok = parseIntField(c.f.size() > 7 ? c.f[7] : std::string(), e.icid);
                    ivOf[nid].push_back(e);
                }
                if (S.editable && !b.data.empty()) noteTarget(ivTarget, si, b.data.back(), w10);
                continue;
            }
            if (kw == "*BOUNDARY_SPC_NODE") {   // NID CID DOFX … DOFRZ(Vol_I 46945)
                for (size_t m : b.data) {
                    const std::string& ln = L[m];
                    const auto c = cut(ln, w10);
                    int nid = 0;
                    if (c.f.empty() || !toInt(c.f[0], nid) || !need.count(nid)) continue;
                    SpcEntry e;
                    e.ok = !cards::hasParameterRef(ln) && parseIntField(c.f.size() > 1 ? c.f[1] : std::string(), e.cid);
                    for (size_t k = 0; k < 6 && e.ok; ++k) {
                        int dof = 0;
                        e.ok = parseIntField(k + 2 < c.f.size() ? c.f[k + 2] : std::string(), dof);
                        if (dof != 0) e.mask |= 1u << k;
                    }
                    spcOf[nid].push_back(e);
                }
                if (S.editable && !b.data.empty()) noteTarget(spcTarget, si, b.data.back(), w10);
                continue;
            }
            // SPC 절점 카드의 옵션 꼴(_ID 의 ID 카드 · _BIRTH_DEATH 의 둘째 카드가 Card 1 과 짝 — 줄을 더하지 않고 경고만)
            if (starts(kw, "*BOUNDARY_SPC_NODE_")) {
                const size_t idc = has(kw, "_ID") ? 1 : 0, grp = 1 + idc + (has(kw, "BIRTH_DEATH") ? 1 : 0);
                for (size_t m = idc; m < b.data.size(); m += grp) {
                    const auto c = cut(L[b.data[m]], w10);
                    int v = 0;
                    if (!c.f.empty() && toInt(c.f[0], v) && need.count(v)) cardNodes[kw].insert(v);
                }
                continue;
            }
            // ★보간 구속의 독립 절점 세트(2026-12-20 · 사용자 결정 Q2) — ITYP 1 이면 INID 는 절점 세트 ID 다(Vol_I 54076). *LOAD_NODE_SET 처럼 두고
            //   경고(넓히면 독립 절점의 가중이 바뀐다 — RBE3). 절점 칸(DNID · ITYP 0 의 INID)은 아래 정본 탐지기가 읽는다
            if (kw == "*CONSTRAINED_INTERPOLATION" || kw == "*CONSTRAINED_INTERPOLATION_LOCAL") {
                for (const auto& x : noderefs::interpolationSets(L, kw, b.data, w10))
                    if (x.sid > 0) interpDirect.insert(x.sid);
                continue;
            }
        }
        // 하중 점 · 이력 · 구속 · 질량 · 표 ④(온도 · 열 하중 · 선형 구속 · 점용접 — 12-20 · 온도 절점 카드는 경고만 · 결정 Q3) · 보간 구속의 절점 —
        //   칸 뜻은 정본 탐지기(`noderefs::find`)
        const auto scan = noderefs::find(L, deckFw, [&](int v) { return need.count(v) > 0; });
        for (const auto& r : scan.refs) {
            const std::string k = noderefs::keywordOf(L, r);
            if (noderefs::isNodeLineCard(k)) { cardNodes[k].insert(r.value); continue; }
            for (const char* w : kWarnCards)
                if (k == w) { cardNodes[k].insert(r.value); break; }
        }
    }

    // *LOAD_NODE_SET 이 쓰는 세트 — _ADD · _INTERSECT · GENERAL SET_NODE 로 품은 세트까지(그 세트가 커지면 하중 세트도 커진다)
    std::set<int> loadUsed = loadDirect;
    for (std::vector<int> todo(loadDirect.begin(), loadDirect.end()); !todo.empty();) {
        const int s = todo.back();
        todo.pop_back();
        auto it = setRefs.find(s);
        if (it == setRefs.end()) continue;
        for (int c : it->second)
            if (loadUsed.insert(c).second) todo.push_back(c);
    }

    // 보간 구속의 독립 절점 세트 — 하중 세트와 같은 닫힘(_ADD · _INTERSECT · GENERAL SET_NODE 로 품은 세트까지)
    std::set<int> interpUsed = interpDirect;
    for (std::vector<int> todo(interpDirect.begin(), interpDirect.end()); !todo.empty();) {
        const int s = todo.back();
        todo.pop_back();
        auto it = setRefs.find(s);
        if (it == setRefs.end()) continue;
        for (int c : it->second)
            if (interpUsed.insert(c).second) todo.push_back(c);
    }
    // 매개변수 세트 — 읽힌 줄에서 가진 절점 → 그 세트(부모가 걸리면 실행에 한 번 경고 — 12-20 D3)
    std::unordered_map<int, std::vector<size_t>> opaqueOf;
    for (size_t s = 0; s < sets.size(); ++s)
        if (sets[s].opaque)
            for (int v : sets[s].readMem) opaqueOf[v].push_back(s);
    std::set<int> opaqueHit;
    // 덩어리 세트(G2) — 세트 s 가 새 절점의 파트(안쪽 꼭짓점이 있는 파트) 하나의 꼭짓점을 모두 품는가(세트 · 파트마다 한 번 셈)
    std::map<std::pair<size_t, int>, bool> lumpMemo;
    auto isLump = [&](size_t s, const Born& b) {
        for (int p : b.parts) {
            if (!lumpPids.count(p)) continue;
            auto key = std::make_pair(s, p);
            auto m = lumpMemo.find(key);
            if (m == lumpMemo.end()) {
                bool all = true;
                for (int c : lumpParts->at(p)) {
                    auto ic = setsOf.find(c);
                    if (ic == setsOf.end() || std::find(ic->second.begin(), ic->second.end(), s) == ic->second.end()) { all = false; break; }
                }
                m = lumpMemo.emplace(key, all).first;
            }
            if (m->second) return true;
        }
        return false;
    };

    std::vector<size_t> rangeSets;   // 범위 꼴 세트만(새 절점마다 모든 세트를 돌지 않게)
    for (size_t s = 0; s < sets.size(); ++s)
        if (sets[s].kind == SetDef::Range && !sets[s].opaque && !sets[s].ranges.empty()) rangeSets.push_back(s);
    std::vector<Tally> tallies;
    std::map<std::string, size_t> tallyOf;   // op 이름 → 셈
    std::vector<std::string> ivLines, spcLines;
    for (const auto* b : born) {
        auto ti = tallyOf.find(b->op);
        if (ti == tallyOf.end()) {
            ti = tallyOf.emplace(b->op, tallies.size()).first;
            tallies.push_back(Tally());
            tallies.back().op = b->op.empty() ? std::string("새 절점") : b->op;
        }
        Tally& T = tallies[ti->second];
        ++T.born;
        const auto& P = b->parents;
        for (int p : P)
            if (auto io = opaqueOf.find(p); io != opaqueOf.end())
                for (size_t s : io->second) opaqueHit.insert(sets[s].sid);

        // ── 목록 절점 세트 — 부모가 모두 든 세트(첫 부모가 든 세트만 견준다) ──
        auto it0 = setsOf.find(P.front());
        if (it0 != setsOf.end()) {
            std::vector<size_t> cand = it0->second;   // 넣으면 setsOf 가 자란다 — 사본으로 돈다
            std::sort(cand.begin(), cand.end());
            cand.erase(std::unique(cand.begin(), cand.end()), cand.end());
            for (size_t s : cand) {
                bool all = true;
                for (size_t k = 1; k < P.size() && all; ++k) {
                    auto itk = setsOf.find(P[k]);
                    all = itk != setsOf.end() && std::find(itk->second.begin(), itk->second.end(), s) != itk->second.end();
                }
                if (!all) continue;
                SetDef& d = sets[s];
                if (auto own = setsOf.find(b->id); own != setsOf.end() && std::find(own->second.begin(), own->second.end(), s) != own->second.end())
                    continue;   // 이미 든 멤버(restack 의 같은 자리 옮기기가 넣었다 — 결정 A2 「그대로」)
                if (d.kind == SetDef::Column || d.kind == SetDef::General) { ++T.warnForm[s]; continue; }
                if (loadUsed.count(d.sid)) { ++T.warnLoad[s]; continue; }
                if (interpUsed.count(d.sid)) { ++T.warnInterp[s]; continue; }
                if (!sources[d.src].editable) { ++T.warnInclude[s]; continue; }
                d.added.push_back(b->id);
                setsOf[b->id].push_back(s);
                ++T.setAdd[s];
                ++res.setMembers;
                // ★Q1(12-20) — 넣되, 부모 꼴을 담는 겉면 가운데 그 세트 절점만으로 이룬 것이 없으면 센다(얇은 파트의 윗면 · 바닥 세트면 안쪽 절점).
                //   덩어리 세트(그 파트의 꼭짓점을 모두 품은 세트 — 안쪽 꼭짓점이 있는 파트)는 안쪽 절점이 드는 것이 뜻대로라 세지 않는다(G2)
                if (b->facesKnown && !isLump(s, *b)) {
                    bool onSurface = false;
                    for (const auto& f : b->faces) {
                        bool allIn = !f.empty();
                        for (int c : f) {
                            auto ic = setsOf.find(c);
                            allIn = allIn && ic != setsOf.end() && std::find(ic->second.begin(), ic->second.end(), s) != ic->second.end();
                        }
                        if (allIn) { onSurface = true; break; }
                    }
                    if (!onSurface) { T.offSurface.insert(b->id); T.offSurfaceSids.insert(d.sid); }
                }
            }
        }
        // ── 범위 꼴 세트(GENERATE) — 부모가 모두 범위 안인데 새 번호는 밖이면 경고 ──
        for (size_t s : rangeSets) {
            const SetDef& d = sets[s];
            if (d.inRange(b->id)) continue;
            bool all = true;
            for (int p : P) if (!d.inRange(p)) { all = false; break; }
            if (all) ++T.warnRange[s];
        }

        // ── *INITIAL_VELOCITY_NODE — 부모 값의 평균(부모 모두에 줄 · 같은 ICID 일 때) ──
        // 부모 가중(결정 B4 — 부모 안 보간 · 비면 고르게)
        const bool weighted = b->weights.size() == P.size();
        double wsum = 0.0;
        for (size_t k = 0; k < P.size(); ++k) wsum += weighted ? b->weights[k] : 1.0;
        if (!(wsum > 0.0)) wsum = 1.0;
        if (ivOf.count(b->id)) ++T.ivDone;   // 이미 줄이 있는 새 절점(옮겨 둔 줄)
        else {
            size_t have = 0;
            bool conflict = false, frame = false;
            std::array<double, 6> sum{};
            int icid = 0;
            bool icidSet = false;
            for (size_t k = 0; k < P.size(); ++k) {
                auto it = ivOf.find(P[k]);
                if (it == ivOf.end() || it->second.empty()) continue;
                ++have;
                const IvEntry& e0 = it->second.front();
                for (const auto& e : it->second)
                    if (!e.ok || e.v != e0.v || e.icid != e0.icid) conflict = true;
                if (!icidSet) { icid = e0.icid; icidSet = true; }
                else if (e0.icid != icid) frame = true;
                const double w = weighted ? b->weights[k] : 1.0;
                for (size_t q = 0; q < 6; ++q) sum[q] += w * e0.v[q];
            }
            if (have == P.size() && !conflict && !frame) {
                // 인클루드에만 있는 부모 줄도 받는다(결정 B2) — 주 덱 블록(없으면 덧붙인 블록 · 그것도 없으면 새 블록)
                IvEntry e;
                e.icid = icid;
                const int w = ivTarget.found ? ivTarget.w : (deckFw >= 20 ? 20 : 10);
                std::string ln = intField(b->id, w);
                for (size_t q = 0; q < 6; ++q) { e.v[q] = sum[q] / wsum; ln += realField(e.v[q], w); }
                ln += intField(icid, w);
                ivLines.push_back(ln);
                ivOf[b->id].push_back(e);
                ++T.iv;
                ++res.ivLines;
            } else if (have > 0) {
                if (have < P.size()) ++T.ivPartial;
                else if (conflict) ++T.ivConflict;
                else if (frame) ++T.ivFrame;
            }
        }
        // ── *BOUNDARY_SPC_NODE — 부모가 함께 막은 자유도(부모 모두에 줄 · 같은 CID 일 때 · 자유도가 하나라도 남으면) ──
        if (spcOf.count(b->id)) ++T.spcDone;   // 이미 줄이 있는 새 절점(옮겨 둔 줄)
        else {
            size_t have = 0;
            bool conflict = false, frame = false;
            unsigned common = 0x3f;
            int cid = 0;
            bool cidSet = false;
            for (int p : P) {
                auto it = spcOf.find(p);
                if (it == spcOf.end() || it->second.empty()) continue;
                ++have;
                unsigned mine = 0;
                for (const auto& e : it->second) {
                    if (!e.ok) conflict = true;
                    if (!cidSet) { cid = e.cid; cidSet = true; }
                    else if (e.cid != cid) frame = true;
                    mine |= e.mask;   // 한 절점의 줄은 모두 함께 걸린다
                }
                common &= mine;
            }
            if (have == P.size() && !conflict && !frame) {
                if (common != 0) {
                    const int w = spcTarget.found ? spcTarget.w : (deckFw >= 20 ? 20 : 10);
                    std::string ln = intField(b->id, w) + intField(cid, w);
                    for (size_t q = 0; q < 6; ++q) ln += intField((common >> q) & 1u, w);
                    spcLines.push_back(ln);
                    SpcEntry e;
                    e.cid = cid;
                    e.mask = common;
                    spcOf[b->id].push_back(e);
                    ++T.spc;
                    ++res.spcLines;
                }
            } else if (have > 0) {
                // 부모 일부에만 줄이 있으면 「함께 막은 자유도」 가 없다 — 문장대로 줄 없이 말도 없다(고정 면에서 나가는 모서리의 가운데 절점이 이 꼴이다)
                if (have < P.size()) {}
                else if (conflict) ++T.spcConflict;
                else if (frame) ++T.spcFrame;
            }
        }
        // ── 그 밖의 절점 줄 카드 — 부모 모두를 가리키면 경고만 ──
        for (const auto& [k, nodes] : cardNodes) {
            bool all = true;
            for (int p : P) if (!nodes.count(p)) { all = false; break; }
            if (all) ++T.warnCard[k];
        }
    }

    // ── 넣을 줄 — 세트마다 블록 끝 · 절점 줄은 대상 블록 끝(같은 자리는 합친다) ──
    std::map<std::pair<size_t, size_t>, std::vector<std::string>> ins;
    for (const auto& d : sets) {
        if (d.added.empty()) continue;
        res.setAdds.push_back({d.sid, d.added.size()});
        auto& v = ins[{d.src, d.after}];
        for (size_t k = 0; k < d.added.size(); k += 8) {
            std::string ln;
            for (size_t q = k; q < d.added.size() && q < k + 8; ++q) ln += intField(d.added[q], d.w);
            v.push_back(ln);
        }
    }
    // 절점 줄 — 고칠 수 있는 묶음의 그 카드 블록 끝, 없으면 새 블록(결정 B2 「없으면 새 블록」)
    if (!ivLines.empty()) {
        if (ivTarget.found) { auto& v = ins[{ivTarget.src, ivTarget.after}]; v.insert(v.end(), ivLines.begin(), ivLines.end()); }
        else res.newBlocks.push_back({"*INITIAL_VELOCITY_NODE", ivLines});
    }
    if (!spcLines.empty()) {
        if (spcTarget.found) { auto& v = ins[{spcTarget.src, spcTarget.after}]; v.insert(v.end(), spcLines.begin(), spcLines.end()); }
        else res.newBlocks.push_back({"*BOUNDARY_SPC_NODE", spcLines});
    }
    for (auto& [at, lines] : ins) res.inserts.push_back({at.first, at.second, std::move(lines)});

    // ── 글 — op 마다 요약 한 줄 · 경고(카드 · 세트마다 한 줄) ──
    auto warn = [&](const std::string& s) { res.messages.push_back(s); ++res.warnings; };
    for (const auto& T : tallies) {
        if (!T.setAdd.empty() || T.iv || T.spc) {
            std::vector<std::pair<int, size_t>> v;
            size_t members = 0;
            for (const auto& [s, n] : T.setAdd) { v.push_back({sets[s].sid, n}); members += n; }
            std::string m = "  " + T.op + ": 부모 절점 규칙 — 새 절점 " + std::to_string(T.born) + " 개";
            if (!v.empty()) m += " · 목록 절점 세트 " + std::to_string(v.size()) + " 개에 +" + std::to_string(members) + "(" + sidList(v) + ")";
            if (T.iv) m += " · *INITIAL_VELOCITY_NODE 줄 +" + std::to_string(T.iv);
            if (T.spc) m += " · *BOUNDARY_SPC_NODE 줄 +" + std::to_string(T.spc);
            res.messages.push_back(m);
        }
        const std::string head = "  [WARN] " + T.op + ": ";
        for (const auto& [s, n] : T.warnLoad)
            warn(head + "절점 세트 SID " + std::to_string(sets[s].sid) + " 는 *LOAD_NODE_SET 이 쓴다 — 부모가 모두 든 새 절점 " + std::to_string(n) +
                 " 개를 넣지 않았다(넣으면 총 힘이 커진다 · 세트는 그대로)");
        for (const auto& [s, n] : T.warnInterp)
            warn(head + "절점 세트 SID " + std::to_string(sets[s].sid) + " 는 *CONSTRAINED_INTERPOLATION 의 독립 절점 세트다 — 부모가 모두 든 새 절점 " +
                 std::to_string(n) + " 개를 넣지 않았다(넣으면 독립 절점의 가중이 바뀐다 · 세트는 그대로)");
        if (!T.offSurface.empty()) {
            std::string l;
            size_t k = 0;
            for (int sid : T.offSurfaceSids) { if (k == 8) { l += " 외 " + std::to_string(T.offSurfaceSids.size() - 8) + " 개"; break; } l += (k++ ? ", " : "") + std::to_string(sid); }
            warn(head + "목록 절점 세트(SID " + l + ")에 넣은 새 절점 " + std::to_string(T.offSurface.size()) + " 개는 그 세트 절점만으로 이룬 겉면 위가 아니다 — " +
                 "부모가 모두 세트에 들어 넣었다(얇은 파트의 윗면 · 바닥 세트면 안쪽 절점도 든다 · 사용자 결정 Q1)");
        }
        for (const auto& [s, n] : T.warnRange)
            warn(head + sets[s].kw + " SID " + std::to_string(sets[s].sid) + "(범위 꼴) — 부모가 모두 든 새 절점 " + std::to_string(n) +
                 " 개를 넣지 않았다(세트는 그대로)");
        for (const auto& [s, n] : T.warnForm)
            warn(head + sets[s].kw + " SID " + std::to_string(sets[s].sid) + " — 부모가 모두 든 새 절점 " + std::to_string(n) +
                 " 개를 넣지 않았다(세트는 그대로)");
        for (const auto& [s, n] : T.warnInclude)
            warn(head + "인클루드 " + sources[sets[s].src].label + " 의 절점 세트 SID " + std::to_string(sets[s].sid) + " — 부모가 모두 든 새 절점 " +
                 std::to_string(n) + " 개를 넣지 못했다(인클루드는 고치지 않는다 — flatten_includes: true 로 돌리십시오)");
        for (const auto& [k, n] : T.warnCard)
            warn(head + k + " 줄이 부모 모두에 있는 새 절점 " + std::to_string(n) + " 개에는 줄을 더하지 않았다(그대로)");
        auto lineWarn = [&](const std::string& card, const char* frameName, size_t partial, size_t frame, size_t conflict) {
            if (partial || frame || conflict) {
                std::string why, sep;
                if (partial) { why += std::to_string(partial) + " 개는 부모 일부에만 줄이 있다"; sep = " · "; }
                if (frame) { why += sep + std::to_string(frame) + " 개는 부모의 좌표계(" + frameName + ")가 다르다"; sep = " · "; }
                if (conflict) why += sep + std::to_string(conflict) + " 개는 한 부모에 값이 다른 줄이 둘 이상이거나 읽지 못한 칸이 있다";
                warn(head + card + " 줄을 더하지 않은 새 절점 " + std::to_string(partial + frame + conflict) + " 개 — " + why);
            }
        };
        lineWarn("*INITIAL_VELOCITY_NODE", "ICID", T.ivPartial, T.ivFrame, T.ivConflict);
        lineWarn("*BOUNDARY_SPC_NODE", "CID", T.spcPartial, T.spcFrame, T.spcConflict);
    }
    res.opaqueSids.assign(opaqueHit.begin(), opaqueHit.end());
    return res;
}

SourceRefs sourceRefs(const std::vector<Source>& sources, int deckFw, const std::vector<int>& nodes) {
    SourceRefs r;
    if (nodes.empty()) return r;
    const std::unordered_set<int> want(nodes.begin(), nodes.end());
    std::unordered_set<int> iv, spc;
    for (const auto& S : sources) {
        if (!S.lines) continue;
        const auto& L = *S.lines;
        for (const auto& b : cardcut::blocks(L)) {
            const std::string& kw = b.kw;
            const int w10 = keywordFieldWidth(L[b.kwLine], deckFw) >= 20 ? 20 : 10;
            if (starts(kw, "*SET_NODE")) {
                const noderefs::ListCard lc = noderefs::listCardOf(kw);
                if (lc != noderefs::ListCard::SetNodeList && lc != noderefs::ListCard::SetNodeColumn && lc != noderefs::ListCard::SetNodeGeneral) continue;
                const size_t head = static_cast<size_t>(cards::titleLines(kw)) + 1;
                if (b.data.size() < head) continue;
                int sid = 0;
                const auto c1 = cut(L[b.data[head - 1]], w10);
                if (c1.f.empty() || !toInt(c1.f[0], sid)) continue;
                for (size_t m = head; m < b.data.size(); ++m) {
                    const auto c = cut(L[b.data[m]], w10);
                    if (lc == noderefs::ListCard::SetNodeGeneral && (c.f.empty() || upperOf(c.f[0]) != "NODE")) continue;
                    bool hit = false;
                    for (int q : noderefs::listCardFields(lc)) {
                        int v = 0;
                        if (static_cast<size_t>(q) < c.f.size() && toInt(c.f[static_cast<size_t>(q)], v) && want.count(v)) { hit = true; break; }
                    }
                    if (hit) { r.sets.insert(sid); break; }
                }
                continue;
            }
            if (kw == "*INITIAL_VELOCITY_NODE" || kw == "*BOUNDARY_SPC_NODE") {
                for (size_t m : b.data) {
                    const auto c = cut(L[m], w10);
                    int v = 0;
                    if (!c.f.empty() && toInt(c.f[0], v) && want.count(v)) (kw == "*INITIAL_VELOCITY_NODE" ? iv : spc).insert(v);
                }
            }
        }
    }
    r.ivNodes = iv.size();
    r.spcNodes = spc.size();
    return r;
}

namespace {
// 파일의 줄 — refsOnly 면 *KEYWORD 줄(칸 폭) · 세트 · IV · SPC 블록만, 아니면 격자(*NODE · 솔리드 · 셸 · 두께 셸 · 보 요소) 블록만 뺀 줄
std::vector<std::string> deckLinesFile(const std::string& path, bool refsOnly) {
    std::ifstream f(path);
    std::vector<std::string> keep;
    bool on = false;
    for (std::string l; std::getline(f, l);) {
        if (!l.empty() && l.back() == '\r') l.pop_back();
        if (deckscan::isKeywordLine(l)) {
            const std::string kw = deckscan::kwBare(deckscan::keywordToken(l));
            if (refsOnly) on = starts(kw, "*SET_NODE") || kw == "*INITIAL_VELOCITY_NODE" || kw == "*BOUNDARY_SPC_NODE";
            else on = !(starts(kw, "*NODE") || starts(kw, "*ELEMENT_SOLID") || starts(kw, "*ELEMENT_SHELL") || starts(kw, "*ELEMENT_TSHELL") ||
                        starts(kw, "*ELEMENT_BEAM"));
            if (on || starts(kw, "*KEYWORD")) keep.push_back(l);
            continue;
        }
        if (on) keep.push_back(l);
    }
    return keep;
}
}  // namespace

SourceRefs sourceRefsFile(const std::string& path, const std::vector<int>& nodes) {
    const std::vector<std::string> keep = deckLinesFile(path, true);
    return sourceRefs({{&keep, false, path}}, deckFieldWidth(keep), nodes);
}

std::vector<std::string> pendingWarnings(const std::string& path, const std::vector<Born>& born, const std::function<bool(int)>& alive) {
    std::vector<std::string> out;
    size_t n = 0;
    for (const auto& b : born) if (!alive || alive(b.id)) ++n;
    if (n == 0) return out;
    const std::vector<std::string> keep = deckLinesFile(path, false);
    const Result r = expand({{&keep, true, "원본 덱"}}, deckFieldWidth(keep), born, alive);
    if (r.setAdds.empty() && !r.ivLines && !r.spcLines && !r.warnings && r.opaqueSids.empty()) return out;
    const std::string op = born.front().op;
    out.push_back(op + ": 나눔 절점 " + std::to_string(n) + " 개는 산출이 메시만이라 원본 덱의 세트 · 절점 줄에 넣지 않았다 — 원본 카드를 옮겨 붙일 때 "
                  "부모 절점 규칙(모서리 두 끝)으로 더할 것(사용자 결정 A3-2)");
    for (const auto& [sid, k] : r.setAdds) out.push_back("  · 목록 절점 세트 SID " + std::to_string(sid) + " — 새 절점 " + std::to_string(k) + " 개");
    if (r.ivLines) out.push_back("  · *INITIAL_VELOCITY_NODE — 줄 " + std::to_string(r.ivLines) + " 개(두 끝 값의 가운데)");
    if (r.spcLines) out.push_back("  · *BOUNDARY_SPC_NODE — 줄 " + std::to_string(r.spcLines) + " 개(두 끝이 함께 막은 자유도)");
    const std::string head = "  [WARN] " + op + ": ";
    for (const auto& m : r.messages)
        if (m.rfind(head, 0) == 0) out.push_back("  · " + m.substr(head.size()));
    if (const std::string w = opaqueWarning(op, r.opaqueSids); !w.empty()) out.push_back("  · " + w.substr(head.size()));
    return out;
}

std::string describe(const SourceRefs& r, bool withIv) {
    std::string s, sep;
    if (!r.sets.empty()) {
        s += "목록 세트(SID ";
        size_t k = 0;
        for (int sid : r.sets) { if (k == 8) { s += " 외 " + std::to_string(r.sets.size() - 8) + " 개"; break; } s += (k ? ", " : "") + std::to_string(sid); ++k; }
        s += ")";
        sep = " · ";
    }
    if (withIv && r.ivNodes) { s += sep + "*INITIAL_VELOCITY_NODE 줄(절점 " + std::to_string(r.ivNodes) + ")"; sep = " · "; }
    if (r.spcNodes) s += sep + "*BOUNDARY_SPC_NODE 줄(절점 " + std::to_string(r.spcNodes) + ")";
    return s;
}

std::string opaqueWarning(const std::string& op, const std::vector<int>& sids) {
    if (sids.empty()) return std::string();
    std::string l;
    for (size_t k = 0; k < sids.size() && k < 8; ++k) l += (k ? ", " : "") + std::to_string(sids[k]);
    if (sids.size() > 8) l += " 외 " + std::to_string(sids.size() - 8) + " 개";
    return "  [WARN] " + op + ": 매개변수(&) 칸이 든 절점 세트(SID " + l + ")는 멤버를 단정하지 못해 넓히지 않았다";
}

std::string deadNodeLineRefusal(const std::string& op, const std::vector<Source>& sources, int deckFw, const std::function<bool(int)>& dead,
                                const std::string& flatOf, std::string& warning) {
    std::string list;
    size_t n = 0;
    noderefs::DeadLines all;   // 읽지 못한 줄만 모은다
    for (size_t si = 0; si < sources.size(); ++si) {
        if (!sources[si].lines) continue;
        const auto d = noderefs::deadLines(*sources[si].lines, deckFw, dead, true);
        all.unread += d.unread;
        for (const auto& k : d.unreadKeywords)
            if (std::find(all.unreadKeywords.begin(), all.unreadKeywords.end(), k) == all.unreadKeywords.end()) all.unreadKeywords.push_back(k);
        std::vector<size_t> at;
        for (const auto& h : d.hits) if (at.size() < 20) at.push_back(h.refs.front().line);
        const bool flat = si == 0 && !flatOf.empty() && !at.empty();
        const auto places = flat ? include_closure::flatPlaces(flatOf, *sources[si].lines, at) : std::vector<std::pair<std::string, size_t>>();
        for (size_t k = 0; k < d.hits.size(); ++k) {
            if (++n > 20) continue;
            const auto& h = d.hits[k];
            const std::string where = si > 0 ? sources[si].label : !flat ? std::string() : places.empty() ? std::string("펼친 덱의 줄 번호") : places[k].first;
            list += "\n  line " + std::to_string(places.empty() ? h.refs.front().line + 1 : places[k].second) + " " + h.keyword + ": 지운 절점 " +
                    noderefs::hitNodes(h) + (where.empty() ? where : " — " + where);
        }
    }
    warning = noderefs::unreadWarning(op, all);
    if (n == 0) return std::string();
    if (n > 20) list += "\n  … 외 " + std::to_string(n - 20) + "줄";
    if (!warning.empty()) list += "\n" + warning;
    return op + ": 지운 절점을 가리키는 카드 " + std::to_string(n) + "줄이 남는다 — 줄이나 절점을 빼면 세트 · 구속 · 하중이 바뀌어 자동으로 고치지 않는다. 그 카드를 "
           "남는 절점으로 옮긴 뒤 다시 돌리십시오 — 출력 파일을 쓰지 않았습니다" + list;
}

std::string newGeometryWarning(const std::string& op, size_t newNodes, const SourceRefs& r) {
    if (newNodes == 0 || !r.any()) return std::string();
    return "  [WARN] " + op + ": 새 형상의 새 절점 " + std::to_string(newNodes) + " 개는 절점 세트 · *INITIAL_VELOCITY_NODE · *BOUNDARY_SPC_NODE 에 넣지 "
           "않았다 — 원천 절점이 " + describe(r) + "에 있었다(경계 조건 · 초기 속도를 새 절점에 따로 주십시오 · 사용자 결정 A4)";
}

}  // namespace newnoderefs
}  // namespace KooRemapper
