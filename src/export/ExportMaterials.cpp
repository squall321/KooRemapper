// 솔버 내보내기 — 재질 표(번호 · 이름 · RO · E · PR 칸)와 파트의 갈래, 유리(페리다이나믹스)의 같은 자리 절점을 합치는 일
#include "export/ExportMaterials.h"

#include "export/ExportTarget.h"         // real
#include "parser/CardCut.h"
#include "parser/CarryoverPlan.h"        // integralField · realField — 덱 정수 · 실수 칸 한 규칙
#include "parser/DeckScan.h"
#include "parser/ElementCardLayout.h"
#include "parser/MaterialIds.h"
#include "parser/NodeRefs.h"             // 절점을 가리키는 칸의 정본

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <limits>

namespace KooRemapper {
namespace solver_export {

namespace {

struct MaterialForm {
    const char* number;     // 024
    const char* name;       // PIECEWISE_LINEAR_PLASTICITY
    int ro, e, pr;          // 첫 카드의 칸(0 부터) — 셋 다 0 이면 그 셋이 첫 카드에 다 있지 않다
    bool options;           // 이름 뒤에 옵션(_LOG_INTERPOLATION …)이 붙어도 첫 카드가 같다
    int line;               // Vol_II 줄
};
const MaterialForm kForms[] = {
#include "rules/materials.inc"
};

bool endsTitle(const std::string& s) { return s.size() > 6 && s.compare(s.size() - 6, 6, "_TITLE") == 0; }

// 이름(*MAT_ 포함 · _TITLE 뗌)의 줄 — 똑같은 이름이 먼저, 다음은 옵션이 붙어도 되는 가장 긴 머리
const MaterialForm* formOf(const std::string& name) {
    const MaterialForm* best = nullptr;
    for (const MaterialForm& f : kForms) {
        const std::string n = std::string("*MAT_") + f.name;
        if (name == n) return &f;
        if (f.options && name.compare(0, n.size() + 1, n + "_") == 0 && (!best || std::strlen(best->name) < std::strlen(f.name))) best = &f;
    }
    return best;
}

// 블록의 자료 줄(주석 뺌 · 끝의 빈 줄 뺌)
std::vector<size_t> dataLines(const Model& m, const Block& b) {
    std::vector<size_t> d;
    for (size_t j = b.begin + 1; j < b.end; ++j) if (!cardcut::isCommentLine(m.deck.lines[j])) d.push_back(j);
    while (!d.empty() && cardcut::isBlank(m.deck.lines[d.back()])) d.pop_back();
    return d;
}

}  // namespace

const char* const kFlowNote = "재질이 메시를 지나 흐르는 파트(ALE · 오일러)다 — 메시만 남기고 재질 · 상태식은 걸지 않았다";

std::string materialName(const std::string& keyword) {
    auto digit = [&](size_t i) { return keyword[i] >= '0' && keyword[i] <= '9'; };
    if (keyword.size() < 8 || keyword.compare(0, 5, "*MAT_") != 0 || !(digit(5) || ((keyword[5] == 'S' || keyword[5] == 'B') && digit(6)))) return keyword;
    const MaterialForm* best = nullptr;
    size_t len = 0;
    for (const MaterialForm& f : kForms) {
        const size_t n = std::strlen(f.number);
        if (n <= len || keyword.compare(5, n, f.number) != 0) continue;
        if (keyword.size() == 5 + n || keyword[5 + n] == '_') { best = &f; len = n; }
    }
    return best ? std::string("*MAT_") + best->name + keyword.substr(5 + len) : keyword;
}

bool elasticCells(const std::string& name, int& ro, int& e, int& pr) {
    const MaterialForm* f = formOf(name);
    if (!f || !f->ro || !f->e || !f->pr) return false;
    ro = f->ro;
    e = f->e;
    pr = f->pr;
    return true;
}

bool fluidMaterial(const std::string& name) {
    for (const char* k : {"*MAT_NULL", "*MAT_HIGH_EXPLOSIVE_BURN", "*MAT_VACUUM", "*MAT_GAS_MIXTURE"}) if (name == k) return true;
    return name.rfind("*MAT_ALE_", 0) == 0;
}

std::set<int> materialsOf(const Part& p) {
    std::set<int> s;
    if (!p.composite) s.insert(p.mid);
    for (const Ply& y : p.plies) s.insert(y.mid);
    return s;
}

void readMaterials(Model& m) {
    for (size_t bi = 0; bi < m.deck.blocks.size(); ++bi) {
        const Block& b = m.deck.blocks[bi];
        if (b.begin == b.end || b.keyword.rfind("*MAT_", 0) != 0 || b.keyword.rfind("*MAT_ADD_", 0) == 0 || b.keyword.rfind("*MAT_THERMAL_", 0) == 0) continue;
        const auto d = dataLines(m, b);
        const size_t at = endsTitle(b.keyword) ? 1 : 0;
        if (d.size() <= at) continue;
        const int w = keywordFieldWidth(m.deck.lines[b.begin], m.deck.fieldWidth) >= 20 ? 20 : 10;
        const auto f = cardcut::cut(m.deck.lines[d[at]], w).f;
        long long id = 0;
        if (f.empty() || !carryover::integralField(f[0], id) || id <= 0) continue;
        Material k;
        k.id = static_cast<int>(id);
        k.block = static_cast<int>(bi);
        k.name = materialName(b.keyword);
        if (at) { k.name.resize(k.name.size() - 6); k.title = deckscan::trim(m.deck.lines[d[0]]); }
        const MaterialForm* form = formOf(k.name);
        // 칸 하나 — 빈 칸은 0(LS-DYNA 의 기본)
        auto value = [&](int c, const char* what) {
            const std::string t = static_cast<size_t>(c) < f.size() ? deckscan::trim(f[static_cast<size_t>(c)]) : std::string();
            double v = 0;
            if (!t.empty() && !carryover::realField(t, v) && k.noElastic.empty())
                k.noElastic = std::string(what) + " 칸이 수가 아니다(" + t + (t[0] != '&' ? std::string() : m.deck.parametersLeft ? std::string(" — 값을 풀지 못한 변수다") : std::string(" — 변수다. ") + kNoVariables) + ")";
            return v;
        };
        if (!form) k.noElastic = "밀도 · E · 푸아송비의 자리를 모르는 재질이다";
        else if (!form->ro) k.noElastic = "첫 카드에 밀도 · E · 푸아송비가 나란히 있는 재질이 아니다";
        else {
            k.ro = value(form->ro, "밀도(RO)");
            k.e = value(form->e, "탄성 계수(E)");
            k.pr = form->pr ? value(form->pr, "푸아송비(PR)") : kGlassPoisson;
            if (k.noElastic.empty() && !(k.ro > 0)) k.noElastic = "밀도(RO)가 0 이하다";
            if (k.noElastic.empty() && !(k.e > 0)) k.noElastic = "탄성 계수(E)가 0 이하다 — 음수면 곡선 번호다";
            if (k.noElastic.empty() && !(k.pr > -1 && k.pr < 0.5)) k.noElastic = "푸아송비(PR)가 -1 ~ 0.5 밖이다";
        }
        if (form && (k.name == "*MAT_HONEYCOMB" || k.name == "*MAT_MODIFIED_HONEYCOMB")) {      // E · PR 은 다 눌린 뒤의 것이고(Vol_II 2-271 · 2-872) 눌리기 전의 것은 셋째 카드에 있다
            const auto g = d.size() > at + 2 ? cardcut::cut(m.deck.lines[d[at + 2]], w).f : std::vector<std::string>();
            std::string before;
            for (const auto& [c, n] : {std::pair<size_t, const char*>{0, "EAAU"}, {1, "EBBU"}, {2, "ECCU"}})
                if (const std::string t = c < g.size() ? deckscan::trim(g[c]) : std::string(); !t.empty()) before += (before.empty() ? "" : " · ") + std::string(n) + " " + t;
            k.caution = "이 E 와 푸아송비는 다 눌린 뒤의 값이다. 눌리기 전의 허니컴은 훨씬 무르다" + (before.empty() ? std::string() : "(" + before + ")") + " — 재질을 대상에서 직접 넣는 것이 낫다";
        }
        if (!m.materials.emplace(k.id, std::move(k)).second)        // 앞 것을 쓴다 — OpenRadioss starter 도 오류 없이 앞 것을 쓴다(재 봄)
            m.marks.push_back({static_cast<int>(bi), Cls::Dropped, "MID " + std::to_string(id) + " 를 두 번 정의한다 — 앞 정의를 썼다", false, true});
    }
    std::map<size_t, int> blockAt;                                  // 키워드 줄 → 블록
    for (size_t bi = 0; bi < m.deck.blocks.size(); ++bi) if (m.deck.blocks[bi].begin != m.deck.blocks[bi].end) blockAt[m.deck.blocks[bi].begin] = static_cast<int>(bi);
    for (const auto& b : matids::scan(m.deck.lines).blocks)
        for (size_t i = 1; i < b.sets.size(); ++i)
            if (const auto at = blockAt.find(b.keyword); at != blockAt.end())
                m.marks.push_back({at->second, Cls::Dropped, "한 키워드 아래 쌓인 재질 카드 가운데 MID " + std::to_string(b.sets[i].mid) + " 는 읽지 않았다 — 재질을 쌓는 꼴을 매뉴얼에서 찾지 못했다. 재질마다 키워드를 따로 적는다", false, true});
}

void classifyParts(Model& m) {
    for (auto& [pid, p] : m.parts) {
        const auto sec = m.sections.find(p.secid);
        const auto mat = m.materials.find(p.mid);
        if (p.composite) continue;
        const std::string name = mat == m.materials.end() ? std::string() : mat->second.name;
        const bool solid = sec != m.sections.end() && sec->second.keyword.rfind("*SECTION_SOLID", 0) == 0;
        const int ef = solid ? sec->second.elform : 0;
        if ((solid && (ef == 48 || sec->second.keyword.rfind("*SECTION_SOLID_PERI", 0) == 0)) || name == "*MAT_ELASTIC_PERI") p.kind = PartKind::Glass;
        // Vol_I *SECTION_SOLID ELFORM 227790-227808 — 6 · 7 오일러, 11 · 12 는 한 요소에 여러 물질(또는 물질과 빈 곳). 5(1 점 ALE)는 메시만 다시 고르고 파트의 재질이 하나라,
        // 재질이 흐르는 것일 때만 흐르는 파트로 본다(덱의 5 는 고무 · 접착층을 덜 찌그러지게 하려고도 쓴다)
        else if (ef == 6 || ef == 7 || ef == 11 || ef == 12 || (ef == 5 && fluidMaterial(name))) p.kind = PartKind::Flow;
    }
}

// ── 유리의 같은 자리 절점 ───────────────────────────────────────────────────

namespace {

using Range = std::pair<size_t, size_t>;

// 한 줄을 칸 자리로 — 쉼표 줄은 쉼표 사이, 아니면 정수 칸(columns)이나 빈칸 낱말
std::vector<Range> fieldRanges(const std::string& l, size_t w, bool columns) {
    std::vector<Range> r;
    const size_t end = std::min(l.find('$'), l.size());
    if (l.find(',') != std::string::npos) {
        for (size_t p = 0; p <= end;) { const size_t q = std::min(l.find(',', p), end); r.push_back({p, q}); p = q + 1; }
    } else if (columns) {
        for (size_t p = 0; p < end; p += w) r.push_back({p, std::min(p + w, end)});
    } else {
        for (size_t p = l.find_first_not_of(" \t"); p < end; p = l.find_first_not_of(" \t", p)) { const size_t q = std::min(l.find_first_of(" \t", p), end); r.push_back({p, q}); p = q; }
    }
    return r;
}

bool nodeIn(const std::string& l, const Range& r, int& id) {
    long long v = 0;
    if (!carryover::integralField(l.substr(r.first, r.second - r.first), v)) return false;
    id = static_cast<int>(v);
    return true;
}

// 칸 하나를 남은 번호로 — 남은 번호가 늘 더 작아 그 자리에 들어간다
void putNode(std::string& l, const Range& r, int id) {
    const std::string t = std::to_string(id);
    const size_t w = r.second - r.first;
    l.replace(r.first, w, std::string(w > t.size() ? w - t.size() : 0, ' ') + t);
}

// 요소 하나의 덱 글자를 고친다. 카드에서 읽은 절점이 그 요소의 연결을 다 담을 때만 — 아니면 거짓
bool rewriteCard(Model& m, size_t ei) {
    const CardAt& c = m.cards[ei];
    if (c.line < 0) return false;
    std::vector<std::string>& L = m.deck.lines;
    std::vector<size_t> rows;
    for (size_t j = static_cast<size_t>(c.line), k = 0; j < L.size() && rows.size() < c.nodeLines; ++j) {
        if (cardcut::isCommentLine(L[j])) continue;
        if (k++ >= c.nodeFirst) rows.push_back(j);
    }
    const Elem& e = m.elems[ei];
    for (const bool columns : {true, false}) {
        std::vector<std::pair<size_t, Range>> at;
        std::vector<int> id;
        bool ok = true;
        for (size_t k = 0; k < rows.size() && ok; ++k) {
            const auto r = fieldRanges(L[rows[k]], c.width, columns);
            for (size_t q = k ? 0 : c.skip; q < r.size() && ok && (!c.count || q < static_cast<size_t>(c.skip) + c.count); ++q) {
                if (cardcut::isBlank(L[rows[k]].substr(r[q].first, r[q].second - r[q].first))) continue;
                int v = 0;
                ok = nodeIn(L[rows[k]], r[q], v);
                at.push_back({rows[k], r[q]});
                id.push_back(v);
            }
        }
        const int* n = m.nodesOf(e);
        if (!ok || !std::all_of(n, n + e.n, [&](int v) { return std::find(id.begin(), id.end(), v) != id.end(); })) continue;
        for (size_t k = at.size(); k-- > 0;)                // 뒤에서부터 — 앞 칸의 자리가 밀리지 않게
            if (const auto it = m.joined.find(id[k]); it != m.joined.end()) putNode(L[at[k].first], at[k].second, it->second);
        return true;
    }
    return false;
}

struct CellHash {
    size_t operator()(const std::array<long long, 3>& k) const {
        size_t h = 1469598103934665603ULL;
        for (const long long v : k) h = (h ^ static_cast<size_t>(v)) * 1099511628211ULL;
        return h;
    }
};

}  // namespace

void joinGlassNodes(Model& m) {
    std::unordered_map<int, int> up;                        // 절점 → 더 작은 같은 자리 절점
    auto root = [&](int id) {
        for (auto it = up.find(id); it != up.end(); it = up.find(id)) id = it->second;
        return id;
    };
    std::map<int, std::vector<int>> nodesOfPart;
    for (auto& [pid, p] : m.parts) {
        if (p.kind != PartKind::Glass) continue;
        std::vector<int>& ids = nodesOfPart[pid];
        double least = std::numeric_limits<double>::infinity();   // 가장 짧은(0 이 아닌) 변의 제곱
        for (const Elem& e : m.elems) {
            if (e.pid != pid) continue;
            const int* n = m.nodesOf(e);
            ids.insert(ids.end(), n, n + e.n);
            for (const auto& f : shapeFaces(e.shape))
                for (size_t k = 0; k < f.size(); ++k) {
                    const Node &a = *m.node(n[f[k]]), &b = *m.node(n[f[(k + 1) % f.size()]]);
                    const double d = (a.x - b.x) * (a.x - b.x) + (a.y - b.y) * (a.y - b.y) + (a.z - b.z) * (a.z - b.z);
                    if (d > 0) least = std::min(least, d);
                }
        }
        std::sort(ids.begin(), ids.end());
        ids.erase(std::unique(ids.begin(), ids.end()), ids.end());
        if (!std::isfinite(least)) continue;
        const double tol = p.joinTolerance = std::sqrt(least) * 1e-3;
        std::unordered_map<std::array<long long, 3>, std::vector<int>, CellHash> grid;
        auto cell = [&](double v) { return static_cast<long long>(std::floor(v / tol)); };
        for (const int id : ids) {
            const Node& a = *m.node(id);
            int hit = 0;
            for (long long i = -1; i < 2 && !hit; ++i)
                for (long long j = -1; j < 2 && !hit; ++j)
                    for (long long k = -1; k < 2 && !hit; ++k) {
                        const auto g = grid.find({{cell(a.x) + i, cell(a.y) + j, cell(a.z) + k}});
                        if (g == grid.end()) continue;
                        for (const int o : g->second) {
                            const Node& b = *m.node(o);
                            if ((a.x - b.x) * (a.x - b.x) + (a.y - b.y) * (a.y - b.y) + (a.z - b.z) * (a.z - b.z) <= tol * tol) { hit = o; break; }
                        }
                    }
            if (!hit) { grid[{{cell(a.x), cell(a.y), cell(a.z)}}].push_back(id); continue; }
            const int ra = root(id), rb = root(hit);
            if (ra != rb) up[std::max(ra, rb)] = std::min(ra, rb);
        }
    }
    if (up.empty()) return;

    // 한 요소의 두 절점이 하나로 모이면 요소가 찌그러진다 — 그 절점은 합치지 않는다
    std::set<int> apart;
    std::map<int, size_t> kept;                             // 블록 → 그런 요소 수
    for (const Elem& e : m.elems) {
        const int* n = m.nodesOf(e);
        bool clash = false;
        for (int a = 0; a < e.n; ++a)
            for (int b = a + 1; b < e.n; ++b)
                if (n[a] != n[b] && root(n[a]) == root(n[b])) { clash = true; for (const int v : {n[a], n[b]}) if (root(v) != v) apart.insert(v); }
        if (clash) ++kept[e.block];
    }
    for (const auto& [id, next] : up) if (!apart.count(id)) m.joined.emplace(id, root(next));
    for (const auto& [b, n] : kept) m.marks.push_back({b, Cls::Approx, "같은 자리 절점을 합치면 찌그러지는 요소 " + std::to_string(n) + " 개는 그 절점을 합치지 않았다"});
    if (m.joined.empty()) return;
    auto to = [&](int id) { const auto it = m.joined.find(id); return it == m.joined.end() ? id : it->second; };

    // 덱의 글자 — 요소 카드, 그 밖의 카드의 절점 칸(정본 NodeRefs)
    std::vector<int> blockOf(m.deck.lines.size(), -1);
    for (size_t b = 0; b < m.deck.blocks.size(); ++b)
        for (size_t j = m.deck.blocks[b].begin; j < m.deck.blocks[b].end; ++j) blockOf[j] = static_cast<int>(b);
    std::map<int, size_t> moved;                            // 블록 → 절점이 바뀐 요소 수
    for (size_t i = 0; i < m.elems.size(); ++i) {
        const Elem& e = m.elems[i];
        int* n = m.conn.data() + e.first;
        if (std::none_of(n, n + e.n, [&](int v) { return m.joined.count(v) != 0; })) continue;
        ++moved[e.block];
        if (rewriteCard(m, i)) continue;
        ++m.joinedLeft[e.block];
        for (int k = 0; k < e.n; ++k) if (m.joined.count(n[k])) m.joinedKept.insert(n[k]);
    }
    auto gone = [&](int id) { return m.joined.count(id) != 0; };
    for (const auto& r : noderefs::find(m.deck.lines, m.deck.fieldWidth, gone).refs) {
        std::string& l = m.deck.lines[r.line];
        if (r.col >= 0 && static_cast<size_t>(r.col) < l.size()) { putNode(l, {static_cast<size_t>(r.col), std::min(l.size(), static_cast<size_t>(r.col + r.width))}, to(r.value)); continue; }
        ++m.joinedLeft[blockOf[r.line]];
        m.joinedKept.insert(r.value);
    }
    for (const auto& r : noderefs::findLoose(m.deck.lines, m.deck.fieldWidth, gone).refs) { ++m.joinedLeft[blockOf[r.line]]; m.joinedKept.insert(r.value); }

    // 모델 — 연결 · 보의 방향 절점 · 세트 · 절점 표
    for (int& v : m.conn) v = to(v);
    for (auto& [ei, v] : m.beamNode3) v = to(v);
    for (Set& s : m.sets) {
        size_t before = 0, after = 0;
        if (s.kind == Set::Kind::Node) {
            before = s.ids.size();
            const size_t outside = static_cast<size_t>(std::count_if(s.ids.begin(), s.ids.end(), [&](int v) { return gone(v) && !std::binary_search(s.ids.begin(), s.ids.end(), to(v)); }));
            for (const int b : s.blocks)                    // 범위로 적은 세트의 글자는 못 고친다 — 남은 절점이 범위 밖이면 그 절점이 빠진다
                if (outside && m.deck.blocks[static_cast<size_t>(b)].keyword.find("_GENERA") != std::string::npos) m.joinedLeft[b] += outside;
            for (int& v : s.ids) v = to(v);
            std::sort(s.ids.begin(), s.ids.end());
            s.ids.erase(std::unique(s.ids.begin(), s.ids.end()), s.ids.end());
            after = s.ids.size();
        }
        for (auto& g : s.segments) for (int& v : g) v = to(v);
        if (before != after)
            for (const int b : s.blocks)
                m.marks.push_back({b, Cls::Approx, "유리의 같은 자리 절점을 합쳐 멤버가 " + std::to_string(before) + " 에서 " + std::to_string(after) + " 로 줄었다 — 절점마다 거는 하중이면 합이 그만큼 준다"});
    }
    for (auto& [pid, ids] : nodesOfPart) {
        Part& p = m.parts[pid];
        p.joinedNodes = static_cast<size_t>(std::count_if(ids.begin(), ids.end(), gone));
        char tol[32];
        std::snprintf(tol, sizeof(tol), "%.3g", p.joinTolerance);
        if (p.joinedNodes && p.block >= 0)
            m.marks.push_back({p.block, Cls::Approx, "파트 " + std::to_string(pid) + " 은 페리다이나믹스(유리)라 요소끼리 떨어진 메시다 — 같은 자리(" + std::string(tol) + " 안) 절점 " +
                                                         std::to_string(ids.size()) + " 개를 " + std::to_string(ids.size() - p.joinedNodes) + " 개로 합쳐 이어진 메시로 냈다. 갈라지는 거동은 옮겨지지 않는다"});
    }
    for (const auto& [b, n] : moved) m.marks.push_back({b, Cls::Approx, "유리의 같은 자리 절점을 합쳐 요소 " + std::to_string(n) + " 개의 절점 번호가 바뀌었다"});
    for (size_t b = 0; b < m.deck.blocks.size(); ++b) {
        Block& k = m.deck.blocks[b];
        if (k.keyword != "*NODE" || k.begin == k.end) continue;
        const int fw = keywordFieldWidth(m.deck.lines[k.begin], m.deck.fieldWidth);
        size_t n = 0;
        for (size_t j = k.begin + 1; j < k.end; ++j) {
            int id = 0;
            double x[3];
            if (deckscan::isDataLine(m.deck.lines[j]) && deckscan::readNodeLine(m.deck.lines[j], fw, id, x) && gone(id)) ++n;
        }
        if (!n) continue;
        k.items -= std::min(n, k.items);
        m.marks.push_back({static_cast<int>(b), Cls::Approx, "유리의 같은 자리 절점 " + std::to_string(n) + " 개를 합쳐 없앴다(보고의 parts[].joined_nodes)"});
    }
    m.nodes.erase(std::remove_if(m.nodes.begin(), m.nodes.end(), [&](const Node& n) { return gone(n.id); }), m.nodes.end());
    m.indexNodes();
}

// ── 재질을 어떻게 낼까 ──────────────────────────────────────────────────────

MaterialPlan planMaterials(const Model& m, const std::function<bool(int)>& takes, bool springs, const std::function<std::string(int)>& cannot, const std::set<int>& more) {
    MaterialPlan r;
    std::set<int> used = more;
    for (const Elem& e : m.elems) if (springs ? e.family != Family::Mass && e.family != Family::Plotel : carriesMaterial(e.family)) used.insert(e.pid);
    std::string bad;
    size_t n = 0;
    for (const int pid : used) {
        const auto p = m.parts.find(pid);
        if (p == m.parts.end()) continue;
        if (p->second.kind == PartKind::Flow) { r.meshOnly.insert(pid); continue; }
        for (const int mid : materialsOf(p->second)) {
            const auto k = m.materials.find(mid);
            if (k == m.materials.end() || takes(mid)) continue;
            const std::string why = cannot ? cannot(mid) : k->second.noElastic;
            if (why.empty()) r.elastic.insert(mid);
            else if (++n <= 10) bad += (bad.empty() ? "" : ", ") + std::string("파트 ") + std::to_string(pid) + "(" + k->second.name + " " + std::to_string(mid) + " — " + why + ")";
        }
    }
    if (n) r.refuse = "이 대상이 받지 못하는 재질인데 대신할 탄성 재질의 값(밀도 · E · 푸아송비)을 읽지 못한 파트가 있다 — " + bad + (n > 10 ? " 외 " + std::to_string(n - 10) + " 파트" : "");
    return r;
}

std::string elasticNote(const Material& k) {
    auto say = [&](double v) { return k.how.empty() ? real(v) : sixDigits(v); };      // 셈한 값은 글에 여섯 자리만 — 파일에는 다 적는다
    return "대신 탄성 재질(밀도 " + say(k.ro) + " · E " + say(k.e) + " · 푸아송비 " + say(k.pr) + ")을 넣었다" + (k.how.empty() ? "" : " — " + k.how) + (k.caution.empty() ? "" : " — " + k.caution);
}

}  // namespace solver_export
}  // namespace KooRemapper
