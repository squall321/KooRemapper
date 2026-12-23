// 이월 적용의 새 파트가 맞닿은 이웃 파트의 초기 속도를 물려받는 셈 — 규칙과 까닭은 CarryoverVelocity.h 머리
#include "assembly/CarryoverVelocity.h"

#include "commands/contact_helpers.h"
#include "commands/kw_util.h"
#include "parser/CardCut.h"
#include "parser/CardFields.h"
#include "parser/CarryoverPlan.h"
#include "parser/DeckScan.h"
#include "parser/ElementCardLayout.h"

#include <algorithm>
#include <cstdio>

namespace KooRemapper {
namespace newcontacts {
namespace {

using cards::has;
using cards::starts;
using By = CardRef::By;
using Fields = std::vector<std::string>;

// 견주는 글자 — 수는 값으로(`-5.0E+03` = `-5000.`), 매개변수는 대문자 이름으로. 못 읽으면 false
bool normal(const std::string& t, std::string& out) {
    double x = 0;
    if (t.empty()) { out = "0"; return true; }
    if (t.find('&') != std::string::npos) { out = kw_upper(t); return true; }
    if (!carryover::realField(t, x)) return false;
    char b[40];
    std::snprintf(b, sizeof b, "%.17g", x == 0 ? 0.0 : x);
    out = b;
    return true;
}

bool spins(const Motion& m) { return !m.key.empty() && (m.key[3] != "0" || m.key[4] != "0" || m.key[5] != "0"); }

std::string rowText(const Fields& cells, int w) {
    std::string l;
    for (const auto& c : cells) l += (c.size() < static_cast<size_t>(w) ? std::string(static_cast<size_t>(w) - c.size(), ' ') : std::string()) + c;
    return l + "\n";
}

}  // namespace

bool PartVelocity::same(const PartVelocity& o) const {
    return v.size() == o.v.size() && std::equal(v.begin(), v.end(), o.v.begin(), [](const Motion& a, const Motion& b) { return a.phase == b.phase && a.key == b.key; });
}

std::string PartVelocity::say() const {
    if (v.empty()) return "없음";
    std::string s;
    for (const auto& m : v) {
        auto cell = [&](size_t k) { return m.text[k].empty() ? std::string("0") : m.text[k]; };
        s += (s.empty() ? "(" : " · PHASE " + std::to_string(m.phase) + " (") + cell(0) + ", " + cell(1) + ", " + cell(2) + ")";
        if (spins(m)) s += " 회전 (" + cell(3) + ", " + cell(4) + ", " + cell(5) + ")";
        if (m.text.size() > 7) s += " 각속도 " + cell(7);
        if (m.key.size() > 6 && m.key[6] != "0") s += " 좌표계 " + cell(6);
    }
    return s;
}

InitialVelocities::~InitialVelocities() = default;

InitialVelocities::InitialVelocities(const std::vector<std::string>& body, int deckFw, const std::vector<SetDef>& sets, const std::function<bool(size_t)>& localParam)
    : sets_(sets) {
    bool standard = false;
    for (const auto& b : cardcut::blocks(body)) {
        const bool inertia = starts(b.kw, "*PART") && has(b.kw, "_INERTIA");
        if (!inertia && !starts(b.kw, "*INITIAL_VELOCITY")) continue;
        bool ours = false;
        if (!inertia) {
            any_ = true;
            for (const char* k : {"", "_NODE", "_RIGID_BODY", "_GENERATION", "_GENERATION_START_TIME"}) ours = ours || b.kw == std::string("*INITIAL_VELOCITY") + k;
            if (!ours) { problem_ = b.kw + " 는 읽지 않는 꼴의 카드다"; continue; }
            (starts(b.kw, "*INITIAL_VELOCITY_GENERATION") ? generation_ : standard) = true;
            if (b.kw == "*INITIAL_VELOCITY_GENERATION_START_TIME") continue;   // 거는 때만 정한다 — PHASE 를 그대로 옮기면 새 카드도 그때 걸린다
        }
        const int w = keywordFieldWidth(body[b.kwLine], deckFw) == 20 ? 20 : 10;
        auto row = [&](size_t k) { return k < b.data.size() ? kw_tok10(body[b.data[k]], w) : Fields(); };
        auto cell = [](const Fields& f, size_t k) { return k < f.size() ? f[k] : std::string(); };
        auto integer = [&](const Fields& f, size_t k) {   // 빈 칸 0 · 못 읽으면 -99
            long long v = 0;
            return cell(f, k).empty() || carryover::integralField(cell(f, k), v) ? v : -99LL;
        };
        auto add = [&](size_t card, size_t from, const std::string& icid, const Fields& axis = {}) {   // 카드 card 의 from 칸부터 VX … VZR
            Value v;
            const Fields f = row(card);
            for (size_t k = 0; k < 6; ++k) v.m.text.push_back(!axis.empty() && k > 2 ? std::string() : cell(f, from + k));
            v.m.text.push_back(icid);
            v.m.text.insert(v.m.text.end(), axis.begin(), axis.end());
            for (const auto& t : v.m.text) {
                v.m.key.emplace_back();
                if (!normal(t, v.m.key.back())) v.bad = "속도 칸 '" + t + "' 을 읽지 못한다";
            }
            if (card < b.data.size() && localParam(b.data[card])) v.bad = "인클루드의 지역 매개변수(*PARAMETER_LOCAL)를 쓰는 값이라 주 덱으로 옮기지 못한다";
            if (axis.empty() || v.m.key[7] == "0") {   // 각속도가 0 이면 축은 뜻이 없다
                v.m.text.resize(7);
                v.m.key.resize(7);
                if (std::all_of(v.m.key.begin(), v.m.key.begin() + 6, [](const std::string& k) { return k == "0"; })) v.m.key.clear();
            }
            values_.push_back(std::move(v));
            return values_.size() - 1;
        };
        if (inertia && b.kw != "*PART_INERTIA") {   // 카드 수가 다른 변형 — 그 파트의 속도는 모른다
            for (size_t k = 0; k < b.data.size(); ++k)
                if (const long long id = integer(row(k), 0); id > 0 && id <= 2147483647LL) variants_[static_cast<int>(id)] = b.kw;
            continue;
        }
        cardRefs(body, b, deckFw, [&](const CardRef& r) {
            any_ = any_ || !r.still;
            if (r.by == By::Unread) { problem_ = b.kw + " 의 번호 칸을 읽지 못했다(매개변수 등)"; return; }
            const int id = r.id > 2147483647LL ? 0 : static_cast<int>(r.id);
            if (inertia) { inertia_[id] = add(r.card + 4, 0, ""); return; }
            if (b.kw == "*INITIAL_VELOCITY_RIGID_BODY") { rigid_[id] = add(r.card, 1, cell(row(r.card), 7)); return; }
            if (b.kw == "*INITIAL_VELOCITY_NODE") { node_[id] = add(r.card, 1, cell(row(r.card), 7)); return; }
            const Fields f = row(r.card), g = row(r.card + 1);
            if (r.except) {   // 같은 묶음의 NSID 가 앞서 불렸다
                entries_.back().except = r.id;
                entries_.back().exceptValue = add(r.card + 2, 0, cell(f, 4));
                return;
            }
            Entry e;
            e.by = r.by;
            e.id = r.id;
            e.box = r.box;
            e.kw = b.kw;
            if (b.kw == "*INITIAL_VELOCITY") {
                e.irigid = integer(f, 3);
                e.value = add(r.card + 1, 0, cell(f, 4));
            } else {
                e.phase = static_cast<int>(integer(g, 6));
                e.irigid = r.by == By::NodeSet ? 0 : integer(g, 7);   // STYP 3 에는 뜻이 없다
                Fields axis = {cell(f, 2)};
                for (size_t k = 0; k < 6; ++k) axis.push_back(cell(g, k));
                e.value = add(r.card, 3, cell(f, 7), axis);
                if (r.card + 1 < b.data.size() && localParam(b.data[r.card + 1]) && values_[e.value].m.text.size() > 7)
                    values_[e.value].bad = "회전축이 인클루드의 지역 매개변수(*PARAMETER_LOCAL)를 쓴다";
                if (e.phase != 0 && e.phase != 1) problem_ = b.kw + " 의 PHASE 를 읽지 못했다";
            }
            entries_.push_back(std::move(e));
        });
    }
    if (standard && generation_) problem_ = "*INITIAL_VELOCITY_GENERATION 과 다른 초기 속도 카드를 섞은 덱이다(매뉴얼이 함께 쓰지 못한다고 한다)";
}

int InitialVelocities::overrides(const Entry& e, int pid) const {
    const int id = static_cast<int>(e.id);
    if (e.irigid == 0) return 0;
    if (generation_) {
        if (e.irigid != 1) return -1;
        return e.by == By::All ? 1 : e.by == By::Part ? id == pid : e.by == By::PartSet ? ct_setHas(sets_, id, "PART", pid) : 0;
    }
    if (e.irigid == -2) return 1;
    if (e.irigid == -1) return e.box ? -1 : 1;
    return e.irigid > 0 ? both(ct_setHas(sets_, static_cast<int>(e.irigid), "PART", pid), e.box ? -1 : 1) : -1;
}

PartVelocity InitialVelocities::of(int pid, const std::vector<int>& nodes) {
    PartVelocity out;
    auto fail = [&](const std::string& why) {
        out.v.clear();
        out.why = why;
        return out;
    };
    auto rigid = [&](const Value& v, const std::string& kw) {
        if (!v.bad.empty()) return fail(kw + " — " + v.bad);
        if (spins(v.m)) return fail(kw + " 의 회전 속도는 그 강체의 무게중심 둘레라 다른 파트로 옮기지 않는다");
        if (!v.m.key.empty()) out.v.push_back(v.m);
        return out;
    };
    if (!problem_.empty()) return fail(problem_);
    if (auto it = variants_.find(pid); it != variants_.end()) return fail(it->second + " 는 읽지 않는 꼴의 카드다");
    if (auto it = rigid_.find(pid); it != rigid_.end()) return rigid(values_[it->second], "*INITIAL_VELOCITY_RIGID_BODY");
    const auto inert = inertia_.find(pid);
    int over = 0;
    for (const auto& e : entries_) over = inert == inertia_.end() ? 0 : either(over, overrides(e, pid));
    if (inert != inertia_.end() && over == 0) return rigid(values_[inert->second], "*PART_INERTIA");

    std::map<int, std::vector<int>> at;   // PHASE → 절점마다 값 번호(-1 = 없다)
    bool none = true, lost = false;   // *PART_INERTIA 를 덮는 카드가 이 파트의 절점에 하나도 안 걸렸다 · 덮지 않는 카드도 걸렸다
    auto hit = [&](const Entry& e, long long set, size_t value) {   // set 0 — 파트 전부. 하나라도 걸렸나(-1 = 세트를 못 풀었다)
        const SetMembers* m = nullptr;
        if (set) {
            auto [it, fresh] = nodeSets_.try_emplace(static_cast<int>(set));
            if (fresh) it->second = ct_setMembers(sets_, static_cast<int>(set), "NODE");
            m = &it->second;
            if (!m->found || !m->resolved) return -1;
        }
        std::vector<int>& a = at.try_emplace(e.phase, nodes.size(), -1).first->second;
        int any = 0;
        for (size_t k = 0; k < nodes.size(); ++k)
            if (!m || std::binary_search(m->ids.begin(), m->ids.end(), nodes[k])) { a[k] = static_cast<int>(value); any = 1; }
        return any;
    };
    for (const auto& e : entries_) {
        const int id = static_cast<int>(e.id);
        const int in = e.by == By::Part ? id == pid : e.by == By::PartSet ? ct_setHas(sets_, id, "PART", pid) : 1;
        if (in < 0) return fail(e.kw + " 의 파트 세트 " + std::to_string(id) + " 의 멤버를 풀지 못했다");
        if (in == 0) continue;
        int got = hit(e, e.by == By::NodeSet ? e.id : 0, e.value);
        if (got == 1 && e.box) return fail(e.kw + " 가 상자 " + (e.box > 0 ? std::to_string(e.box) + " " : std::string()) + "안의 절점만 담는다");
        const int out1 = e.except ? hit(e, e.except, e.exceptValue) : 0;
        if (got < 0 || out1 < 0) return fail(e.kw + " 의 절점 세트 " + std::to_string(got < 0 ? e.id : e.except) + " 의 멤버를 풀지 못했다");
        if (!got && !out1) continue;
        if (overrides(e, pid) == 1) none = false;
        else lost = true;
    }
    for (size_t k = 0; k < nodes.size() && !node_.empty(); ++k)
        if (auto it = node_.find(nodes[k]); it != node_.end()) {
            at.try_emplace(0, nodes.size(), -1).first->second[k] = static_cast<int>(it->second);
            lost = true;
        }
    if (inert != inertia_.end() && (over < 0 || lost || none)) return fail("*PART_INERTIA 의 속도와 절점의 속도 가운데 어느 것이 이기는지 정하지 못한다(IRIGID)");
    for (const auto& [phase, a] : at) {
        static const Fields rest;
        auto keyOf = [&](int v) -> const Fields& { return v < 0 ? rest : values_[static_cast<size_t>(v)].m.key; };
        std::set<int> used(a.begin(), a.end());
        for (int v : used)
            if (v >= 0 && !values_[static_cast<size_t>(v)].bad.empty()) return fail(values_[static_cast<size_t>(v)].bad);
        for (int v : used)
            if (keyOf(v) != keyOf(*used.begin())) return fail("절점마다 속도가 다르다");
        if (*used.rbegin() < 0) continue;
        out.v.push_back(values_[static_cast<size_t>(*used.rbegin())].m);
        out.v.back().phase = phase;
    }
    if (std::all_of(out.v.begin(), out.v.end(), [](const Motion& m) { return m.key.empty(); })) out.v.clear();
    return out;
}

int InitialVelocities::covers(int pid, int lo, int hi, std::string& why) const {
    if (!problem_.empty()) { why = problem_; return -1; }
    const auto first = node_.lower_bound(lo);
    if (rigid_.count(pid) || inertia_.count(pid) || (first != node_.end() && first->first <= hi)) return 1;
    int in = 0;
    for (const auto& e : entries_) {
        const int id = static_cast<int>(e.id);
        int h = 1;
        if (e.by == By::Part) h = id == pid;
        else if (e.by == By::PartSet) h = ct_setHas(sets_, id, "PART", pid);
        else if (e.by == By::NodeSet) h = both(ct_setHas(sets_, id, "NODE", lo), ct_setHas(sets_, id, "NODE", hi));
        if (e.box) h = both(h, -1);
        if (h < 0) why = e.kw + (e.box ? " 가 상자 안의 것만 담아" : " 의 세트 " + std::to_string(id) + " 의 멤버를 풀지 못해") + " 새 파트가 드는지 모른다";
        in = either(in, h);
    }
    return in;
}

std::string velocityBlocks(const VelocityGiven& g) {
    std::string out;
    bool wide = false;   // 열 칸에 안 들어가는 글자가 있나(long 폭 덱은 이 op 이 받지 않는다)
    for (const auto& m : g.v.v)
        for (const auto& t : m.text) wide = wide || t.size() > 10;
    const int w = wide ? 20 : 10;
    const std::string plus = wide ? "+" : "";
    auto cell = [](const Motion& m, size_t k) { return k < m.text.size() && !m.text[k].empty() ? m.text[k] : std::string("0"); };
    if (g.generation) {
        out += "*INITIAL_VELOCITY_GENERATION" + plus + "\n";
        for (const auto& m : g.v.v) {
            out += rowText({std::to_string(g.pid), "2", cell(m, 7), cell(m, 0), cell(m, 1), cell(m, 2), "0", cell(m, 6)}, w);
            out += rowText({cell(m, 8), cell(m, 9), cell(m, 10), cell(m, 11), cell(m, 12), cell(m, 13), std::to_string(m.phase), "0"}, w);
        }
        return out;
    }
    out += "*SET_NODE_LIST\n" + rowText({std::to_string(g.sid)}, 10);
    for (size_t k = 0; k < g.nodes.size(); k += 8) {
        Fields f;
        for (size_t i = k; i < std::min(k + 8, g.nodes.size()); ++i) f.push_back(std::to_string(g.nodes[i]));
        out += rowText(f, 10);
    }
    const Motion& m = g.v.v.front();
    out += "*INITIAL_VELOCITY" + plus + "\n" + rowText({std::to_string(g.sid), "0", "0", "0", cell(m, 6)}, w);
    return out + rowText({cell(m, 0), cell(m, 1), cell(m, 2), cell(m, 3), cell(m, 4), cell(m, 5)}, w);
}

std::vector<std::string> verifyVelocity(const std::vector<std::string>& L, int deckFw, const std::vector<VelocityGiven>& given) {
    std::vector<std::string> out;
    if (given.empty()) return out;
    size_t limit = L.size();
    for (size_t i = 0; i < L.size(); ++i)
        if (cardcut::isKeywordLine(L[i]) && starts(deckscan::kwBare(deckscan::keywordToken(L[i])), "*END")) { limit = i; break; }
    const std::vector<std::string> body(L.begin(), L.begin() + static_cast<long>(limit));
    std::vector<size_t> at;   // 속도 카드의 키워드 줄 — 준 카드는 맨 뒤 given 개다
    const auto blocks = cardcut::blocks(body);
    for (const auto& b : blocks)
        if (starts(b.kw, "*INITIAL_VELOCITY")) at.push_back(b.kwLine);
    std::vector<std::string> tail;
    for (const auto& b : blocks)
        if (at.size() >= given.size() && b.kwLine >= at[at.size() - given.size()] && starts(b.kw, "*INITIAL_VELOCITY")) {
            tail.push_back(body[b.kwLine]);
            for (size_t j : b.data) tail.push_back(body[j]);
        }
    const std::vector<SetDef> sets = ct_parseSets(body);
    InitialVelocities read(tail, deckFw, sets, [](size_t) { return false; });
    for (const auto& g : given) {
        const PartVelocity got = read.of(static_cast<int>(g.pid), g.nodes);
        if (!got.why.empty() || !got.same(g.v))
            out.push_back("쓴 덱에서 새 파트 PID " + std::to_string(g.pid) + " 의 초기 속도를 다시 읽으니 " + (got.why.empty() ? got.say() : got.why) + " 이다 — " + g.v.say() +
                          " 을 걸었다");
    }
    return out;
}

}  // namespace newcontacts
}  // namespace KooRemapper
