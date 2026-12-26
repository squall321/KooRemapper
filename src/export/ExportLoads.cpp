// 솔버 내보내기 — 구속 · 강제 운동 · 초기 속도 · 하중 · 강체 · 구속식 · 해석 설정 카드를 읽어 대상과 무관한 계획을 짓는다. 묶음 · 접촉은 ExportContact.cpp
//
// 옮기지 못한 칸 · 카드 · 절점은 모두 그 블록에 말한다(DeckRefs::lost · near). 뜻을 짐작하지 않는다 — 매뉴얼에 없는 값은 덱 결함으로 말하고 뺀다.
// 강체는 기준 절점 하나로 다룬다 — 강체 절점에 걸린 구속 · 운동은 그 절점으로 옮긴다. 줄 번호는 Vol_I(R16)의 것이다
#include "export/ExportLoads.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <limits>

namespace KooRemapper {
namespace solver_export {

namespace {

using Dofs = LoadPlan::Dofs;
using Six = LoadPlan::Six;

std::string str(long long v) { return std::to_string(v); }
bool starts(const std::string& s, const char* head) { return s.rfind(head, 0) == 0; }
double norm(const Vec3& a) { return std::sqrt(dot(a, a)); }
Vec3 at(const Node& n) { return {{n.x, n.y, n.z}}; }

// 1 x · 2 y · 3 z · 4 xy · 5 yz · 6 zx · 7 xyz(*NODE 의 TC · RC, CNRB 의 CON1 · CON2, *CONSTRAINED_NODE_SET 의 DOF — 62201)
std::array<bool, 3> codeDofs(int c) { return {{c == 1 || c == 4 || c == 6 || c == 7, c == 2 || c == 4 || c == 5 || c == 7, c == 3 || c == 5 || c == 6 || c == 7}}; }

// 방향들(줄마다 u·row = 0)을 소거해 서로 독립인 줄로 — 앞 칸이 1 이고 그 칸은 다른 줄에 없다
std::vector<Vec3> reduce(std::vector<Vec3> r) {
    size_t rank = 0;
    for (size_t c = 0; c < 3 && rank < r.size(); ++c) {
        size_t best = rank;
        for (size_t i = rank; i < r.size(); ++i) if (std::fabs(r[i][c]) > std::fabs(r[best][c])) best = i;
        if (std::fabs(r[best][c]) < 1e-9) continue;
        std::swap(r[rank], r[best]);
        const double p = r[rank][c];
        for (double& v : r[rank]) v /= p;
        for (size_t i = 0; i < r.size(); ++i) {
            if (i == rank) continue;
            const double f = r[i][c];
            for (size_t k = 0; k < 3; ++k) r[i][k] -= f * r[rank][k];
        }
        ++rank;
    }
    r.resize(rank);
    for (Vec3& v : r) for (double& x : v) if (std::fabs(x) < 1e-9) x = 0;
    return r;
}

// 3 x 3 대칭 행렬의 역(특이하면 false)
bool invert(const Frame& a, Frame& inv) {
    const Vec3 c0 = cross(a[1], a[2]), c1 = cross(a[2], a[0]), c2 = cross(a[0], a[1]);
    const double d = dot(a[0], c0), size = std::max({norm(a[0]), norm(a[1]), norm(a[2])});
    if (!(std::fabs(d) > 1e-9 * size * size * size)) return false;
    for (size_t k = 0; k < 3; ++k) inv[k] = {{c0[k] / d, c1[k] / d, c2[k] / d}};
    return true;
}
Vec3 product(const Frame& a, const Vec3& v) { return {{dot(a[0], v), dot(a[1], v), dot(a[2], v)}}; }

const char* const kRigidNode = "강체에 든 절점의 몫은 강체의 기준 절점에 걸었다 — LS-DYNA 는 강체 절점에 걸지 말라고 한다. 병진만 걸었으면 강체의 회전은 풀려 있다";
const char* const kNoStep = "스텝을 쓰지 않는 덱이라(끝 시각이 없거나 이 대상이 풀지 못하는 해석이다) 시간에 따른 카드를 적을 자리가 없다";
const char* const kHeldAndMoved = "SPC 로도 붙잡은 절점 자유도는 강제 운동만 걸었다 — LS-DYNA 가 어느 쪽을 따르는지는 확인하지 않았다";
const char* const kSecondCard = "ID 카드가 붙은 블록의 둘째 카드부터는 읽지 않았다";

struct Planner {
    Planner(const Model& model, const Physics& physics, const Materials& materials, const LoadTarget& target, Ledger& led) : m(model), ph(physics), mats(materials), t(target), d(model, led) {}
    const Model& m;
    const Physics& ph;
    const Materials& mats;
    const LoadTarget& t;
    DeckRefs d;
    LoadPlan plan;
    std::unordered_map<int, int> rigidOf;                 // 절점 → plan.rigids 의 차례
    std::map<int, int> rigidId;                           // PID(파트 · CNRB) → plan.rigids 의 차례
    std::vector<int> inertiaBlock;                        // 관성 카드가 처음 속도를 정하는 강체의 블록(-1 없음)
    std::unordered_map<int, double> lump;                 // 강체 절점의 질량
    std::map<std::tuple<int, double, int>, int> tableAt;
    std::map<int, std::array<std::vector<Vec3>, 2>> along;   // 절점 → 국소 좌표계로 붙잡은 방향(병진 · 회전)
    std::map<int, int> alongBlock;
    std::set<std::pair<int, int>> moved, gone;
    struct Eq { LoadPlan::Equation e; int block; };
    std::vector<Eq> averages;                             // *CONSTRAINED_INTERPOLATION
    std::array<std::map<int, int>, 3> tied;               // 병진마다 — 절점 → 어버이(합집합 찾기)
    std::map<std::pair<int, int>, int> tiedBlock;

    bool history() const { return t.ansys || plan.step; }
    // 해석이 끝나기 전의 시각인가 — 끝 시각을 모르면 그렇다고 본다(기본값인 1e20 · 1e28 은 아니다). 고유치는 시각 0 의 모형을 푼다
    bool early(double time) const { return plan.kind != Analysis::Eigen && time != 0 && time < (plan.end > 0 ? plan.end : 1e19); }

    // ── 시간 곡선 ───────────────────────────────────────────────────────────

    // form 0 곡선 그대로 · 1 한 번 적분(속도 → 변위) · 2 두 번 적분(가속도 → 변위). 쓸 수 없으면 -1 과 까닭
    int table(int lcid, double shift, int form, int block, std::string& why) {
        const auto key = std::make_tuple(lcid, shift, form);
        if (const auto it = tableAt.find(key); it != tableAt.end()) return it->second;
        const auto c = ph.curves.find(lcid);
        if (c == ph.curves.end()) { why = ph.noCurve(lcid); return -1; }
        if (!c->second.bad.empty()) { why = "곡선 " + str(lcid) + " 을 쓸 수 없다 — " + c->second.bad; return -1; }
        for (const Note& n : c->second.notes) d.say(n.block, n.cls, n.why);
        if (c->second.relaxes) d.say(c->second.block, Cls::Dropped, "동적 이완에도 쓰는 곡선이다(SIDR 2) — 이완 단계는 옮기지 않았다");
        plan.curves.insert(c->second.block);
        Points p = c->second.p;
        if (const double zero = 0.999 * c->second.starts; zero > 0) {                                      // LS-DYNA 가 0 인 점 둘을 앞에 만든다(130884)
            if (p[0].first > zero) p.insert(p.begin(), {{0.0, 0.0}, {zero, 0.0}});
            else d.say(c->second.block, Cls::Approx, "옮긴 첫 점(가로축 " + real(p[0].first) + ")이 0.999 × OFFA 보다 앞이라 LS-DYNA 가 만드는 0 점과 엇갈린다 — 덱의 점만 썼다");
        }
        for (auto& q : p) q.first += shift;
        size_t from = 0;                                                                                   // 시각 0 앞은 잘라 낸다
        while (from + 1 < p.size() && p[from + 1].first <= 0) ++from;
        p.erase(p.begin(), p.begin() + static_cast<std::ptrdiff_t>(from));
        if (p[0].first < 0) {
            if (p.size() > 1) p[0].second += (p[1].second - p[0].second) * -p[0].first / (p[1].first - p[0].first);
            else p[0].second = 0;
            p[0].first = 0;
        }
        if (p[0].first > 0) {                                                                              // 곡선 밖은 0 이다(130899)
            if (p[0].second != 0) p.insert(p.begin(), {p[0].first * (1 - 1e-6), 0.0});
            p.insert(p.begin(), {0.0, 0.0});
        }
        if (const double last = p.back().first; plan.end <= 0 || last < plan.end) {
            if (p.back().second != 0) p.push_back({last > 0 ? last * (1 + 1e-6) : (plan.end > 0 ? 1e-6 * plan.end : 1e-9), 0.0});
            if (p.back().first < plan.end) p.push_back({plan.end, 0.0});
        }
        if (form) {
            if (plan.end <= 0) { why = "정적 해석의 속도 · 가속도인데 끝 시각을 몰라 변위로 적분하지 못했다"; return -1; }
            while (p.size() > 2 && p[p.size() - 2].first >= plan.end) p.pop_back();
            if (Points::value_type &z = p.back(), &y = p[p.size() - 2]; z.first > plan.end) z = {plan.end, y.second + (z.second - y.second) * (plan.end - y.first) / (z.first - y.first)};   // 끝 시각 뒤는 나누지 않는다
            Points q{{p[0].first, 0.0}};
            double v = 0, u = 0;                                                                           // form 1 이면 v 를 쓰지 않는다
            for (size_t i = 1; i < p.size(); ++i) {
                const double span = p[i].first - p[i - 1].first, slope = (p[i].second - p[i - 1].second) / span;
                const int parts = p[i].second == 0 && p[i - 1].second == 0 && (form == 1 || v == 0) ? 1 : 10;
                for (int k = 0; k < parts; ++k) {
                    const double h = span / parts, a = p[i - 1].second + slope * h * k;
                    if (form == 1) u += h * (a + 0.5 * slope * h);
                    else { u += h * (v + h * (a / 2 + slope * h / 6)); v += h * (a + 0.5 * slope * h); }
                    q.push_back({p[i - 1].first + h * (k + 1), u});
                }
            }
            p = std::move(q);
            d.near(block, form == 1 ? "정적 해석의 속도 곡선을 적분해 변위로 적었다(구간마다 열로 나눔)" : "정적 해석의 가속도 곡선을 두 번 적분해 변위로 적었다(구간마다 열로 나눔)");
        }
        std::string name = "LC" + str(lcid);
        const size_t same = static_cast<size_t>(std::count_if(tableAt.begin(), tableAt.end(), [&](const auto& k) { return std::get<0>(k.first) == lcid; }));
        if (same) name += "_" + str(static_cast<long long>(same) + 1);
        plan.tables.push_back({name, std::move(p)});
        return tableAt[key] = static_cast<int>(plan.tables.size()) - 1;
    }

    // ── 해석 설정 ───────────────────────────────────────────────────────────

    // 끝 시각을 먼저 읽는다 — 다른 카드가 그것으로 판단하니 카드의 차례를 타면 안 된다. 같은 카드가 둘이면 뒤의 것을 쓴다(Builder::readAnalysis 와 같다)
    void analysis() {
        const Analysis kind = m.deck.analysis;
        plan.kind = kind;
        plan.pairs = kind != Analysis::Explicit;
        plan.step = t.step && (kind == Analysis::Explicit || kind == Analysis::Static || kind == Analysis::Dynamic || kind == Analysis::Eigen);
        const bool implicit = kind == Analysis::Static || kind == Analysis::Dynamic || kind == Analysis::Eigen;
        std::map<std::string, size_t> last;
        for (size_t b = 0; b < d.cards.size(); ++b) if (!d.cards[b].data.empty()) last[d.cards[b].kw] = b;
        std::string unread;
        if (const auto e = last.find("*CONTROL_TERMINATION"); e != last.end()) plan.end = std::max(0.0, d.row(e->second, 0, &unread)(0));
        if (kind != Analysis::Eigen && plan.end <= 0) plan.step = false;
        for (size_t b = 0; b < d.cards.size(); ++b) {
            const std::string& kw = d.cards[b].kw;
            const int bi = static_cast<int>(b);
            const bool ending = kw == "*CONTROL_TERMINATION", solution = kw == "*CONTROL_IMPLICIT_SOLUTION";
            if (!ending && !solution && kw != "*CONTROL_IMPLICIT_GENERAL" && kw != "*CONTROL_IMPLICIT_AUTO" && kw != "*CONTROL_IMPLICIT_DYNAMICS" && kw != "*CONTROL_IMPLICIT_EIGENVALUE") continue;
            if (d.cards[b].data.empty()) { if (last.count(kw)) d.led.unused(bi, "데이터 줄이 없는 카드라 쓰지 않았다 — 데이터가 있는 같은 카드를 썼다"); continue; }
            std::string bad;
            const Row r = d.row(b, 0, &bad);
            const double first = r(0);
            auto unreadable = [&](size_t i) { std::string no; Row{r.f, &no}(i); return !no.empty(); };      // 푸는 법을 정하는 칸은 기본값으로 두고 그 값을 말한다
            const bool idle = kind == Analysis::None || (kind == Analysis::Explicit && !ending);
            // 규칙이 뜻 없음으로 말한다 — 뒤의 카드가 이겨서 그 해석이 된 덱이면 앞 카드(암시로 켜는 IMFLAG · 끝 시각)는 아래에서 말한다
            if (idle && (last.at(kw) == b || (first == 0 && bad.empty()) || (!ending && kw != "*CONTROL_IMPLICIT_GENERAL"))) continue;
            if (last.at(kw) != b) { d.led.leave(bi, Cls::Approx, kLastWins); continue; }
            if (!plan.step) { d.lost(bi, kind == Analysis::Thermal ? "열 해석은 옮기지 않는다" : t.step && !unread.empty() ? "끝 시각을 읽지 못해 스텝을 쓰지 않았다 — " + unread : modelOnlyWhy(m)); continue; }
            if (ending) {
                if (kind == Analysis::Eigen && plan.end <= 0) { d.led.unused(bi, "고유치 해석이라 끝 시각이 쓰이지 않는다"); continue; }
                d.used(bi);
                if (r(1) != 0 || r(2) != 0 || r(3) != 0 || (r(4) != 0 && r(4) != 1e8)) d.near(bi, "안전 멈춤(ENDCYC · DTMIN · ENDENG · ENDMAS)은 옮기지 않았다 — 걸리는 해석이면 LS-DYNA 가 더 일찍 멈춘다");
                if (r(5) != 0) d.near(bi, "풀지 않고 끝내는 스위치(NOSOL " + real(r(5)) + ")는 옮기지 않았다");
            } else if (kw == "*CONTROL_IMPLICIT_GENERAL") {
                d.used(bi);
                plan.dt0 = r(1);
                if (plan.dt0 < 0) { plan.dt0 = -plan.dt0; d.near(bi, "기하 강성에서 음의 주응력을 빼는 설정(DT0 < 0)은 옮기지 않았다 — 크기만 처음 간격으로 썼다"); }
                if (plan.dt0 == 0) { plan.dt0 = plan.end > 0 ? plan.end / 100 : 1; d.near(bi, std::string("처음 시간 간격(DT0)") + (unreadable(1) ? "을 읽지 못했다" : "이 없다") + " — 끝 시각의 1/100 로 두었다"); }
                if (r(4) != 0) d.near(bi, "기하 강성 설정(IGS " + real(r(4)) + ")은 옮기지 않았다 — 대상은 기하 비선형이면 늘 넣는다");
                if (r(2) != 0 || r(3) != 0 || r(5) != 0 || r(6) != 0 || r(7) != 0) d.near(bi, "IMFORM · NSBS · CNSTN · FORM · ZERO_V(스프링백과 풀이의 갈래)는 옮기지 않았다");
            } else if (solution) {
                if (first == 1 || first == -1 || first == -12) { plan.linear = true; d.used(bi); d.near(bi, "선형 해석(NSOLVR " + str(r.id(0)) + ")이라 기하 비선형을 껐다 — 재질 · 접촉의 비선형은 대상이 그대로 푼다"); }
                if (d.cards[b].data.size() > 2 && d.row(b, 2, &bad)(0) != 0) d.lost(bi, "호장법(ARCCTL)은 옮기지 않았다");
            } else if (kw == "*CONTROL_IMPLICIT_AUTO") {
                d.used(bi);
                plan.autoStep = first != 0;
                if (first < 0) d.lost(bi, "시간 간격 곡선(IAUTO < 0)은 옮기지 않았다 — 자동 간격으로 두었다");
                if (first != 0 && first != 1) d.near(bi, "IAUTO " + str(r.id(0)) + " 의 간격 규칙은 대상의 자동 간격으로 바뀐다");
                if ((r(1) != 0 && r(1) != 11) || (r(2) != 0 && r(2) != 5) || r(5) != 0 || r(6) != 0 || r(7) != 0) d.near(bi, "간격을 늘리고 줄이는 규칙(ITEOPT · ITEWIN · DTEXP · KFAIL · KCYCLE)은 옮기지 않았다 — 대상의 규칙을 따른다");
                if (r(3) < 0) d.near(bi, "키 시각 맞추기(DTMIN < 0)는 옮기지 않았다 — 아래 한계만 적었다");
                if (r(4) < 0) d.lost(bi, "위 한계 곡선(DTMAX < 0)은 옮기지 않았다 — 기본(DT0 의 열 배)으로 두었다");
                if (unreadable(0)) d.lost(bi, "자동 간격을 켜는 칸(IAUTO)을 읽지 못했다 — 간격 고정으로 두었다");
                if (unreadable(3) || unreadable(4)) d.lost(bi, "간격의 한계(DTMIN · DTMAX)를 읽지 못했다 — 읽지 못한 것은 기본(DT0 의 1/1000 · 열 배)으로 두었다");
                plan.dtMin = std::fabs(r(3));
                plan.dtMax = std::max(0.0, r(4));
            } else if (kw == "*CONTROL_IMPLICIT_DYNAMICS") {
                d.used(bi);
                if (r(6) != 0) d.lost(bi, "속도 효과를 켜고 끄는 칸(IRATE " + real(r(6)) + ")은 옮기지 않았다");
                if (kind != Analysis::Dynamic) continue;
                if (first != 1) d.lost(bi, "IMASS " + real(first) + "(모드 중첩 · 곡선으로 켜는 동적 항 …)은 옮기지 않았다 — 뉴마크 직접 적분으로 적었다");
                plan.gamma = r(1) == 0 ? 0.5 : r(1);
                plan.beta = r(2) == 0 ? 0.25 : r(2);
                if (unreadable(1) || unreadable(2)) d.lost(bi, "뉴마크 상수(GAMMA · BETA)를 읽지 못했다 — 읽지 못한 것은 기본(0.5 · 0.25)으로 두었다");
                if (plan.gamma < 0.5) { d.near(bi, "GAMMA " + real(plan.gamma) + " 를 0.5 로 올렸다 — 대상이 받는 아래 한계다"); plan.gamma = 0.5; }
                if (r(3) > 0 || early(r(4)) || early(r(5))) d.lost(bi, "도중에 동적 항을 켜고 끄는 시각(TDYBIR · TDYDTH · TDYBUR)은 옮기지 않았다");
                if (r(7) != 0) d.lost(bi, "ALPHA " + real(r(7)) + "(다른 적분법)은 옮기지 않았다 — 뉴마크로 적었다");
            } else {                                                                                      // *CONTROL_IMPLICIT_EIGENVALUE
                if (kind != Analysis::Eigen) { d.lost(bi, "도중에 뽑는 고유치(NEIG " + str(r.id(0)) + ")는 옮기지 않았다"); continue; }
                d.used(bi);
                plan.modes = r.id(0);
                if (r(1) != 0 || r(2) != 0 || r(4) != 0) d.lost(bi, "주파수 범위(CENTER · LFLAG · RFLAG)는 옮기지 않았다 — 아래에서부터 뽑는다");
            }
            if (!bad.empty()) d.lost(bi, bad);
        }
        if (plan.dtMin == 0) plan.dtMin = plan.dt0 / 1000;                                                // 94782 의 Default
        if (plan.dtMax == 0) plan.dtMax = plan.dt0 * 10;
        if (implicit && plan.step && kind != Analysis::Eigen && plan.dt0 > plan.end) plan.dt0 = plan.end;
    }

    // ── 강체 ────────────────────────────────────────────────────────────────

    double density(int mid) const { const Law* k = mats.of(mid); return k ? k->ro : 0; }
    // 요소 하나의 질량 — 부피 · 넓이 × 밀도. 보는 단면을 읽지 않아 0 이다
    double massOf(uint32_t i) const {
        const Elem& e = m.elems[i];
        if (e.family == Family::Mass) return m.mass.at(i);
        const auto p = m.parts.find(e.pid);
        if (p == m.parts.end()) return 0;
        const int* n = m.nodesOf(e);
        auto X = [&](int k) { return at(*m.node(n[k])); };
        if (e.family == Family::Shell) {
            const int c = shapeCorners(e.shape);
            const double area = 0.5 * norm(cross(minus(X(2), X(0)), minus(X(c == 4 ? 3 : 2), X(1))));
            if (p->second.composite) { double s = 0; for (const Ply& y : p->second.plies) s += y.thickness * density(y.mid); return area * s; }
            bool even = true;
            return area * meanThickness(m, i, even) * density(p->second.mid);
        }
        return solidVolume(m, e) * density(p->second.composite ? p->second.plies.front().mid : p->second.mid);
    }

    void rigids() {
        std::map<int, const Law*> law;                       // 강체 파트
        std::set<int> withElems;
        for (const Elem& e : m.elems) if (carriesMaterial(e.family)) withElems.insert(e.pid);
        for (const auto& [pid, p] : m.parts) {
            const Law* k = mats.of(p.composite ? p.plies.front().mid : p.mid);
            if (k && k->kind == Law::Kind::Rigid && p.kind != PartKind::Flow && withElems.count(pid)) law[pid] = k;
        }
        std::map<int, int> lead;                             // 합침 — 파트 → 이끄는 파트
        for (const auto& [pid, k] : law) { (void)k; lead[pid] = pid; }
        auto root = [&](int p) { while (lead.at(p) != p) p = lead.at(p); return p; };
        for (size_t b = 0; b < d.cards.size(); ++b) {
            const bool sets = d.cards[b].kw == "*CONSTRAINED_RIGID_BODIES_SET";
            if (!sets && d.cards[b].kw != "*CONSTRAINED_RIGID_BODIES") continue;
            const int bi = static_cast<int>(b);
            for (size_t k = 0; k < d.cards[b].data.size(); ++k) {
                std::string bad;
                const Row r = d.row(b, k, &bad);
                const int a = r.id(0);
                std::vector<int> with{r.id(1)};
                if (sets && bad.empty()) { const Set* s = d.set(Set::Kind::Part, r.id(1), bad); with = s ? s->ids : std::vector<int>(); }
                if (bad.empty() && !law.count(a)) bad = "이끄는 파트 " + str(a) + " 가 요소가 있는 강체(*MAT_RIGID) 파트가 아니다";
                if (!bad.empty()) { d.lost(bi, bad); continue; }
                for (const int c : with) {
                    if (!law.count(c)) { d.lost(bi, "묶는 파트 " + str(c) + " 가 요소가 있는 강체(*MAT_RIGID) 파트가 아니다"); continue; }
                    if (std::any_of(law.at(c)->fixed.begin(), law.at(c)->fixed.end(), [](bool f) { return f; }) && root(c) != root(a)) d.near(bi, "묶인 파트의 구속(CMO)은 걸지 않았다 — 이끄는 파트의 것만 걸었다");
                    lead[root(c)] = root(a);
                    d.used(bi);
                }
            }
        }
        for (const auto& [pid, k] : law) {                   // 이끄는 파트마다 강체 하나
            if (root(pid) != pid) continue;
            const Part& p = m.parts.at(pid);
            const bool inertia = p.block >= 0 && starts(m.deck.blocks[static_cast<size_t>(p.block)].keyword, "*PART_INERTIA");
            rigidId[pid] = add(pid, !k->atPoint, inertia ? p.block : -1);
            if (k->atPoint) plan.added.back() = k->point;
            Dofs& f = plan.fixed[plan.rigids.back().ref];
            for (size_t i = 0; i < 6; ++i) f[i] = k->fixed[i];
            if (inertia) d.lost(p.block, "강체에 지정한 질량 · 관성 · 처음 속도는 옮기지 않았다 — 무게중심과 관성은 메시에서 셈한다");
        }
        for (const auto& [pid, k] : law) { (void)k; rigidId[pid] = rigidId.at(root(pid)); plan.rigids[static_cast<size_t>(rigidId.at(pid))].parts.push_back(pid); }
        std::map<int, size_t> twice;                         // *PART 블록 → 두 강체가 나눠 쓰는 절점 수
        for (const Elem& e : m.elems) {
            if (!law.count(e.pid) || !carriesMaterial(e.family)) continue;
            for (int k = 0; k < e.n; ++k) {
                const int n = m.nodesOf(e)[k], r = rigidId.at(e.pid);
                const auto in = rigidOf.emplace(n, r);
                if (in.second) plan.rigids[static_cast<size_t>(r)].nodes.push_back(n);
                else if (in.first->second != r) ++twice[m.parts.at(e.pid).block];
            }
        }
        for (const auto& [b, n] : twice) d.lost(b, "다른 강체 파트와 절점을 나눠 쓴다 — 합치지 않은 강체끼리는 나눠 쓸 수 없다(62657). 그 절점은 앞 강체에만 묶었다", n);
        std::unordered_set<int> extra;
        for (size_t b = 0; b < d.cards.size(); ++b)
            if (d.cards[b].kw == "*CONSTRAINED_EXTRA_NODES_SET" || d.cards[b].kw == "*CONSTRAINED_EXTRA_NODES_NODE") extraNodes(b, d.cards[b].kw.back() == 'T', extra);
        for (size_t b = 0; b < d.cards.size(); ++b)
            if (starts(d.cards[b].kw, "*CONSTRAINED_NODAL_RIGID_BODY")) nodalRigid(b);

        for (uint32_t i = 0; i < m.elems.size(); ++i) {
            const Elem& e = m.elems[i];
            double share = -1;
            for (int k = 0; k < e.n; ++k) {
                const auto r = rigidOf.find(m.nodesOf(e)[k]);
                if (r == rigidOf.end()) continue;
                const auto& parts = plan.rigids[static_cast<size_t>(r->second)].parts;
                if (!parts.empty() && e.family != Family::Mass && !extra.count(r->first) && std::find(parts.begin(), parts.end(), e.pid) == parts.end()) continue;
                if (share < 0) share = massOf(i) / e.n;
                lump[r->first] += share;
            }
        }
        for (const auto& r : plan.rigids) if (r.centre) plan.added[static_cast<size_t>(-r.ref - 1)] = centreOf(r);
    }

    // *CONSTRAINED_EXTRA_NODES_NODE|SET — PID NID/NSID IFLAG(52798). 자리를 가리지 않고 그 절점이 강체의 일부가 된다(52866) — 연성 요소의 절점이면 그 질량 몫까지
    void extraNodes(size_t b, bool sets, std::unordered_set<int>& extra) {
        const int bi = static_cast<int>(b);
        for (size_t k = 0; k < d.cards[b].data.size(); ++k) {
            std::string bad;
            const Row r = d.row(b, k, &bad);
            const auto body = rigidId.find(r.id(0));
            if (bad.empty() && body == rigidId.end()) bad = "파트 " + str(r.id(0)) + " 가 요소가 있는 강체(*MAT_RIGID) 파트가 아니다";
            std::vector<int> nodes;
            if (bad.empty() && sets) { if (const Set* s = d.set(Set::Kind::Node, r.id(1), bad)) nodes = d.nodes(*s, bi); }
            else if (bad.empty()) { if (const int n = d.node(r.id(1))) nodes.push_back(n); else bad = std::string(kDeckFault) + "덱에 없는 절점이다"; }
            if (!bad.empty()) { d.lost(bi, bad); continue; }
            LoadPlan::Rigid& to = plan.rigids[static_cast<size_t>(body->second)];
            size_t taken = 0;
            for (const int n : nodes) {
                if (rigidOf.emplace(n, body->second).second) { to.nodes.push_back(n); to.extra.push_back(n); extra.insert(n); }
                else if (rigidOf.at(n) != body->second) ++taken;
            }
            if (taken) d.lost(bi, "다른 강체에 이미 든 절점은 뺐다 — 한 절점이 강체 둘에 들 수 없다", taken);
            d.used(bi);
        }
    }

    int add(int id, bool centre, int inertia) {
        plan.added.push_back({{0, 0, 0}});
        LoadPlan::Rigid r;
        r.id = id;
        r.ref = -static_cast<int>(plan.added.size());
        r.centre = centre;
        plan.rigids.push_back(std::move(r));
        inertiaBlock.push_back(inertia);
        return static_cast<int>(plan.rigids.size()) - 1;
    }
    std::vector<double> weights(const LoadPlan::Rigid& r) const {     // 질량이 하나도 없는 강체는 절점마다 같게 센다
        std::vector<double> w;
        double sum = 0;
        for (const int n : r.nodes) { const auto it = lump.find(n); w.push_back(it == lump.end() ? 0 : it->second); sum += w.back(); }
        if (!(sum > 0)) std::fill(w.begin(), w.end(), 1.0);
        return w;
    }
    Vec3 centreOf(const LoadPlan::Rigid& r) const {
        const auto w = weights(r);
        Vec3 c{{0, 0, 0}};
        double sum = 0;
        for (size_t i = 0; i < r.nodes.size(); ++i) {
            const Vec3 x = at(*m.node(r.nodes[i]));
            for (size_t k = 0; k < 3; ++k) c[k] += w[i] * x[k];
            sum += w[i];
        }
        for (double& v : c) v /= sum;
        return c;
    }

    // *CONSTRAINED_NODAL_RIGID_BODY — PID CID NSID PNODE IPRT DRFLAG RRFLAG, _SPC 면 둘째 카드 CMO CON1 CON2(61140)
    void nodalRigid(size_t b) {
        const int bi = static_cast<int>(b);
        std::string rest = d.cards[b].kw.substr(std::string("*CONSTRAINED_NODAL_RIGID_BODY").size());
        bool title = false, spcCard = false, inertia = false;
        while (!rest.empty()) {
            const size_t next = rest.find('_', 1);
            const std::string w = rest.substr(0, next);
            rest = next == std::string::npos ? std::string() : rest.substr(next);
            if (w == "_TITLE") title = true;
            else if (w == "_SPC") spcCard = true;
            else if (w == "_INERTIA") inertia = true;
            else { d.lost(bi, "이 꼴(" + w.substr(1) + ")의 절점 강체는 옮기지 않는다"); return; }
        }
        const size_t from = title ? 1 : 0;
        if (d.cards[b].data.size() <= from) return;
        std::string bad;
        const Row r = d.row(b, from, &bad);
        const int pid = r.id(0), sid = r.id(2) ? r.id(2) : pid;
        const Row c = spcCard ? d.row(b, from + 1, &bad) : Row{};
        const int cmo = c.id(0), con1 = c.id(1), con2 = c.id(2);
        const bool freed = r(5) != 0 || r(6) != 0;
        const Set* s = bad.empty() ? d.set(Set::Kind::Node, sid, bad) : nullptr;
        if (bad.empty() && rigidId.count(pid)) bad = "같은 PID " + str(pid) + " 의 강체가 앞에 있다";
        if (!bad.empty()) { d.lost(bi, bad); return; }
        const int at = add(pid, true, inertia ? bi : -1);
        auto& nodes = plan.rigids.back().nodes;
        size_t taken = 0;
        for (const int n : d.nodes(*s, bi)) { if (rigidOf.emplace(n, at).second) nodes.push_back(n); else if (rigidOf.at(n) != at) ++taken; }
        if (taken) d.lost(bi, "다른 강체에 이미 든 절점은 뺐다 — 한 절점이 강체 둘에 들 수 없다", taken);
        if (nodes.empty()) { d.lost(bi, "묶을 절점이 없다"); plan.rigids.pop_back(); plan.added.pop_back(); inertiaBlock.pop_back(); return; }
        rigidId[pid] = at;
        d.used(bi);
        if (r(3) != 0) d.near(bi, "출력용 절점(PNODE " + str(r.id(3)) + ")을 무게중심으로 옮기는 일은 하지 않았다");
        if (freed) d.lost(bi, "풀어 준 자유도(DRFLAG · RRFLAG)는 옮기지 않았다 — 온 강체로 냈다");
        if (inertia) d.lost(bi, "지정한 질량 · 관성 · 처음 속도(INERTIA)는 옮기지 않았다 — 무게중심과 관성은 메시에서 셈한다");
        else if (d.cards[b].data.size() > from + 1 + (spcCard ? 1 : 0)) d.lost(bi, "둘째 카드부터는 읽지 않았다");
        if (spcCard) {
            if (cmo == 0) return;
            if (cmo != 1 || con1 < 0 || con1 > 7 || con2 < 0 || con2 > 7) { d.lost(bi, "국소 좌표계나 지정 점의 구속(CMO " + str(cmo) + ")은 옮기지 않았다"); return; }
            const auto u = codeDofs(con1), w = codeDofs(con2);
            Dofs& f = plan.fixed[plan.rigids.back().ref];
            for (size_t k = 0; k < 3; ++k) { f[k] = u[k]; f[k + 3] = w[k]; }
        }
    }

    // ── SPC ─────────────────────────────────────────────────────────────────

    void hold(int node, const Dofs& f, const Frame* axes, int block) {
        if (const auto r = rigidOf.find(node); r != rigidOf.end()) {
            d.near(block, kRigidNode);
            node = plan.rigids[static_cast<size_t>(r->second)].ref;
        }
        for (size_t k = 0; k < 6; ++k) {
            if (!f[k] || (k > 2 && !plan.hasRotation(node))) continue;                                    // 회전이 없는 절점의 회전 구속은 뜻이 없다
            if (axes) { along[node][k / 3].push_back((*axes)[k % 3]); alongBlock[node] = block; }
            else plan.fixed[node][k] = true;
        }
    }

    // *BOUNDARY_SPC_NODE|SET[_ID] — NID/NSID CID DOFX ~ DOFRZ, 1 이면 붙잡는다(47083)
    void spc(size_t b, bool sets, bool id) {
        const int bi = static_cast<int>(b);
        for (size_t k = id ? 1 : 0; k < d.cards[b].data.size(); ++k) {
            if (id && k > 1) { d.lost(bi, kSecondCard, d.cards[b].data.size() - k); break; }
            std::string bad;
            const Row r = d.row(b, k, &bad);
            const int who = r.id(0), cid = r.id(1);
            Dofs f{};
            for (size_t i = 0; i < 6; ++i) {
                const double v = r(i + 2);
                if (v != 0 && v != 1 && bad.empty()) bad = std::string(kDeckFault) + "자유도 칸이 0 도 1 도 아니다(" + real(v) + ")";
                f[i] = v == 1;
            }
            Frame axes{};
            if (bad.empty() && cid) d.frame(cid, axes, bad);
            std::vector<int> nodes;
            if (bad.empty() && sets) { if (const Set* s = d.set(Set::Kind::Node, who, bad)) nodes = d.nodes(*s, bi); }
            else if (bad.empty()) { if (const int n = d.node(who)) nodes.push_back(n); else bad = std::string(kDeckFault) + "덱에 없는 절점이다"; }
            if (!bad.empty()) { d.lost(bi, bad); continue; }
            d.used(bi);
            for (const int n : nodes) hold(n, f, cid ? &axes : nullptr, bi);
        }
    }

    // ── 강제 운동 ───────────────────────────────────────────────────────────

    // *BOUNDARY_PRESCRIBED_MOTION_NODE|SET|RIGID[_ID] — TYPEID DOF VAD LCID SF VID DEATH BIRTH(43440)
    void motion(size_t b, const std::string& what, bool id) {
        const int bi = static_cast<int>(b);
        for (size_t k = id ? 1 : 0; k < d.cards[b].data.size(); ++k) {
            if (id && k > 1) { d.lost(bi, kSecondCard, d.cards[b].data.size() - k); break; }
            std::string bad;
            const Row r = d.row(b, k, &bad);
            const int who = r.id(0), dof = r.id(1), vad = r.id(2);
            const double sf = r(4) == 0 ? 1 : r(4), death = r(6), birth = r(7);
            if (bad.empty() && !((dof >= 1 && dof <= 3) || (dof >= 5 && dof <= 7))) bad = "DOF " + str(dof) + "(벡터 · 축을 따르는 운동)은 옮기지 않는다";
            if (bad.empty() && (vad < 0 || vad > 2)) bad = "VAD " + str(vad) + " 은 옮기지 않는다";
            if (bad.empty() && plan.kind == Analysis::Eigen) bad = "고유치 해석의 강제 운동은 옮기지 않는다";
            if (bad.empty() && !history()) bad = kNoStep;
            if (bad.empty() && early(death)) bad = plan.end > 0 ? "끝나기 전에 풀리는 강제 운동(DEATH " + real(death) + ")은 옮기지 않는다" : "풀리는 시각(DEATH " + real(death) + ")이 있는데 덱의 끝 시각을 몰라 옮기지 않았다";
            if (bad.empty() && birth > 0 && plan.end > 0 && birth >= plan.end) bad = "끝 시각 뒤에 켜지는 강제 운동이다(BIRTH " + real(birth) + ")";
            std::vector<int> nodes;
            if (bad.empty()) {
                if (what == "NODE") { if (const int n = d.node(who)) nodes.push_back(n); else bad = std::string(kDeckFault) + "덱에 없는 절점이다"; }
                else if (what == "SET") { if (const Set* s = d.set(Set::Kind::Node, who, bad)) nodes = d.nodes(*s, bi); }
                else if (const auto g = rigidId.find(who); g != rigidId.end()) nodes.push_back(plan.rigids[static_cast<size_t>(g->second)].ref);
                else bad = "파트 " + str(who) + " 가 옮긴 강체가 아니다";
            }
            const int form = plan.kind == Analysis::Static && vad < 2 ? vad + 1 : 0;
            const int tab = bad.empty() ? table(r.id(3), std::max(0.0, birth), form, bi, bad) : -1;
            if (!bad.empty()) { d.lost(bi, bad); continue; }
            LoadPlan::Motion out;
            out.dof = dof > 4 ? dof - 2 : dof - 1;
            out.vad = form ? 2 : vad;
            out.size = sf;
            out.table = tab;
            std::set<int> once;
            for (int n : nodes) {
                if (const auto g = rigidOf.find(n); g != rigidOf.end()) { n = plan.rigids[static_cast<size_t>(g->second)].ref; d.near(bi, kRigidNode); if (!once.insert(n).second) continue; }
                if (out.dof > 2 && !plan.hasRotation(n)) { d.say(bi, Cls::Exact, "회전 자유도가 없는 절점의 회전 운동은 뺐다 — LS-DYNA 에서도 없는 자유도다"); continue; }
                if (!moved.insert({n, out.dof}).second) { d.lost(bi, "앞 카드가 이미 움직이는 절점 자유도는 뺐다"); continue; }
                if (const auto f = plan.fixed.find(n); f != plan.fixed.end() && f->second[static_cast<size_t>(out.dof)]) {
                    f->second[static_cast<size_t>(out.dof)] = false;
                    d.near(bi, kHeldAndMoved);
                }
                out.nodes.push_back(n);
            }
            d.used(bi);
            if (birth > 0) d.near(bi, "BIRTH 앞에는 0 으로 붙잡힌다 — LS-DYNA 는 그때까지 풀어 둔다");
            if (out.vad == 2 && (plan.kind == Analysis::Explicit || plan.kind == Analysis::Dynamic)) {
                const Points& p = plan.tables[static_cast<size_t>(tab)].p;
                bool jump = p[0].second != 0;
                for (size_t i = 1; i < p.size() && p[i - 1].first < plan.end; ++i) jump = jump || (p[i].second != p[i - 1].second && p[i].first - p[i - 1].first < 1e-5 * plan.end);
                if (jump) d.near(bi, "변위 곡선이 뛰는 자리가 있다 — 그 순간의 속도가 솔버마다 다르다");
            }
            if (!out.nodes.empty()) plan.motions.push_back(std::move(out));
        }
    }

    // ── 초기 속도 ───────────────────────────────────────────────────────────

    static Six turned(const Six& v, const Frame& f) {
        Six o{};
        for (size_t i = 0; i < 3; ++i) for (size_t k = 0; k < 3; ++k) { o[k] += v[i] * f[i][k]; o[k + 3] += v[i + 3] * f[i][k]; }
        return o;
    }

    void velocities() {
        if (plan.kind == Analysis::Static || plan.kind == Analysis::Eigen) return;                         // 규칙이 뜻 없음으로 말한다
        std::vector<Six> v(m.nodes.size(), Six{});
        std::vector<int> from(m.nodes.size(), -1);                                                         // 정한 블록
        std::map<int, std::pair<Six, int>> body;                                                           // 강체 차례 → (속도, 블록)
        auto slot = [&](int n) { return static_cast<size_t>(m.node(n) - m.nodes.data()); };
        auto give = [&](int n, const Six& s, int block) { v[slot(n)] = s; from[slot(n)] = block; };
        auto six = [](const Row& r, size_t at) { Six s{}; for (size_t k = 0; k < 6; ++k) s[k] = r(at + k); return s; };
        for (const bool nodal : {false, true})                                                             // _NODE 가 이긴다(191742)
            for (size_t b = 0; b < d.cards.size(); ++b) {
                const std::string& kw = d.cards[b].kw;
                const int bi = static_cast<int>(b);
                const size_t lines = d.cards[b].data.size();
                if (nodal && kw == "*INITIAL_VELOCITY_NODE") {
                    for (size_t k = 0; k < lines; ++k) {                                                   // NID VX VY VZ VXR VYR VZR ICID
                        std::string bad;
                        const Row r = d.row(b, k, &bad);
                        Six s = six(r, 1);
                        const int cid = r.id(7), n = d.node(r.id(0));
                        Frame f{};
                        if (bad.empty() && cid > 0 && d.frame(cid, f, bad)) s = turned(s, f);
                        if (bad.empty() && !n) bad = std::string(kDeckFault) + "덱에 없는 절점이다";
                        if (!bad.empty()) { d.lost(bi, bad); continue; }
                        give(n, s, bi);
                        d.used(bi);
                    }
                } else if (!nodal && kw == "*INITIAL_VELOCITY") {
                    for (size_t k = 0; k + 1 < lines;) {                                                   // NSID NSIDEX BOXID IRIGID ICID / V / 뺀 절점의 V
                        std::string bad;
                        const Row r = d.row(b, k, &bad);
                        const int sid = r.id(0), ex = r.id(1), box = r.id(2), cid = r.id(4);
                        const bool rigidToo = r(3) != 0;
                        Six s = six(d.row(b, k + 1, &bad), 0), e = ex > 0 ? six(d.row(b, k + 2, &bad), 0) : Six{};
                        k += ex > 0 ? 3 : 2;
                        Frame f{};
                        std::array<double, 6> lim{};
                        if (bad.empty() && cid > 0 && d.frame(cid, f, bad)) { s = turned(s, f); e = turned(e, f); }
                        if (bad.empty() && box) d.box(box, lim, bad);
                        std::vector<int> who, except;
                        if (bad.empty() && sid) { if (const Set* q = d.set(Set::Kind::Node, sid, bad)) who = d.nodes(*q, bi); }
                        if (bad.empty() && ex > 0) if (const Set* q = d.set(Set::Kind::Node, ex, bad)) except = d.nodes(*q, bi);
                        if (!bad.empty()) { d.lost(bi, bad); continue; }
                        if (!sid) for (const Node& n : m.nodes) who.push_back(n.id);
                        for (const int n : who) {
                            const Vec3 x = at(*m.node(n));
                            if (box && (x[0] < lim[0] || x[0] > lim[1] || x[1] < lim[2] || x[1] > lim[3] || x[2] < lim[4] || x[2] > lim[5])) continue;
                            give(n, s, bi);
                        }
                        for (const int n : except) give(n, e, bi);
                        if (rigidToo) d.near(bi, "IRIGID(관성 카드가 준 속도를 덮는 칸)는 쓰지 않았다");
                        d.used(bi);
                    }
                } else if (!nodal && kw == "*INITIAL_VELOCITY_GENERATION") generation(b, give);
                else if (!nodal && kw == "*INITIAL_VELOCITY_RIGID_BODY") {
                    for (size_t k = 0; k < lines; ++k) {                                                   // PID VX VY VZ VXR VYR VZR ICID
                        std::string bad;
                        const Row r = d.row(b, k, &bad);
                        Six s = six(r, 1);
                        const int cid = r.id(7);
                        Frame f{};
                        if (bad.empty() && cid > 0 && d.frame(cid, f, bad)) s = turned(s, f);
                        const auto g = rigidId.find(r.id(0));
                        if (bad.empty() && g == rigidId.end()) bad = "파트 " + str(r.id(0)) + " 가 옮긴 강체가 아니다";
                        if (!bad.empty()) { d.lost(bi, bad); continue; }
                        body[g->second] = {s, bi};
                        d.used(bi);
                    }
                }
            }

        // 강체 — 절점 속도의 운동량에서 무게중심의 속도와 각속도를 셈한다(191755)
        for (size_t g = 0; g < plan.rigids.size(); ++g) {
            const auto& r = plan.rigids[g];
            const Vec3 c = centreOf(r), ref = plan.added[static_cast<size_t>(-r.ref - 1)];
            Six out{};
            bool any = false;
            if (const auto k = body.find(static_cast<int>(g)); k != body.end()) { out = k->second.first; any = true; }
            else {
                const auto w = weights(r);
                Vec3 p{{0, 0, 0}}, l{{0, 0, 0}};
                Frame in{};
                double mass = 0, top = 0;
                int block = -1;
                for (size_t i = 0; i < r.nodes.size(); ++i) {
                    const Six& s = v[slot(r.nodes[i])];
                    if (from[slot(r.nodes[i])] >= 0) block = from[slot(r.nodes[i])];
                    for (size_t k = 0; k < 3; ++k) p[k] += w[i] * s[k];
                    mass += w[i];
                }
                if (block < 0) continue;
                if (inertiaBlock[g] >= 0) {
                    d.near(block, "관성 카드가 처음 속도를 정하는 강체(파트 " + str(r.id) + ")에는 걸지 않았다 — 그 카드가 이긴다(191748)");
                    for (const int n : r.nodes) from[slot(n)] = -1;
                    continue;
                }
                for (double& x : p) x /= mass;
                for (size_t i = 0; i < r.nodes.size(); ++i) {
                    const Six& s = v[slot(r.nodes[i])];
                    const Vec3 x = minus(at(*m.node(r.nodes[i])), c), h = cross(x, minus({{s[0], s[1], s[2]}}, p));
                    for (size_t k = 0; k < 3; ++k) { l[k] += w[i] * h[k]; for (size_t q = 0; q < 3; ++q) in[k][q] += w[i] * ((k == q ? dot(x, x) : 0) - x[k] * x[q]); }
                    top = std::max(top, norm({{s[0], s[1], s[2]}}));
                }
                Frame inv{};
                const Vec3 turn = invert(in, inv) ? product(inv, l) : Vec3{{0, 0, 0}};
                double off = 0;
                for (const int n : r.nodes) {
                    const Vec3 q = cross(turn, minus(at(*m.node(n)), c));
                    for (size_t k = 0; k < 3; ++k) off = std::max(off, std::fabs(p[k] + q[k] - v[slot(n)][k]));
                }
                if (off > 1e-6 * top) d.near(block, "강체 절점의 처음 속도가 강체 운동이 아니라, 운동량에서 셈한 강체의 속도로 바꿨다(LS-DYNA 와 같은 길 — 질량은 절점에 모은 것이다)");
                const Vec3 shift = cross(turn, minus(ref, c));
                for (size_t k = 0; k < 3; ++k) { out[k] = p[k] + shift[k]; out[k + 3] = std::fabs(turn[k]) * (norm(ref) + 1) > 1e-12 * top ? turn[k] : 0; }
                any = true;
            }
            for (const int n : r.nodes) from[slot(n)] = -1;
            if (!any) continue;
            plan.velocity[out].push_back(r.ref);
            if (!t.ansys) continue;
            for (const int n : r.nodes) {                                                                  // MAPDL 은 절점마다 제 속도를 갖는다
                const Vec3 turn{{out[3], out[4], out[5]}}, q = cross(turn, minus(at(*m.node(n)), ref));
                Six s{};
                for (size_t k = 0; k < 3; ++k) { s[k] = out[k] + q[k]; if (plan.hasRotation(n)) s[k + 3] = out[k + 3]; }
                plan.velocity[s].push_back(n);
            }
        }
        for (size_t i = 0; i < v.size(); ++i) {
            if (from[i] < 0) continue;
            Six s = v[i];
            if (!plan.hasRotation(m.nodes[i].id)) s[3] = s[4] = s[5] = 0;
            plan.velocity[s].push_back(m.nodes[i].id);
        }
        plan.velocity.erase(Six{});
    }

    // *INITIAL_VELOCITY_GENERATION — ID STYP OMEGA VX VY VZ IVATN ICID / XC YC ZC NX NY NZ PHASE IRIGID(191862)
    template <class Give> void generation(size_t b, Give&& give) {
        const int bi = static_cast<int>(b);
        for (size_t k = 0; k < d.cards[b].data.size(); k += 2) {
            std::string bad;
            const Row r = d.row(b, k, &bad), a = d.row(b, k + 1, &bad);
            const int id = r.id(0), styp = r.id(1), cid = r.id(7);
            Vec3 vel{{r(3), r(4), r(5)}}, on{{a(0), a(1), a(2)}}, axis{{a(3), a(4), a(5)}};
            const double omega = r(2);
            const bool slaved = r(6) != 0, rigidToo = a(7) != 0;
            if (bad.empty() && a(6) != 0) bad = "나중에 켜지는 처음 속도(PHASE 1)는 옮기지 않는다";
            Frame f{};
            if (bad.empty() && cid && d.frame(cid, f, bad)) { const Six s = turned({{vel[0], vel[1], vel[2], axis[0], axis[1], axis[2]}}, f); vel = {{s[0], s[1], s[2]}}; if (axis[0] != -999) axis = {{s[3], s[4], s[5]}}; }
            if (bad.empty() && a(3) == -999) {
                const Node *p = m.node(d.node(a.id(4))), *q = m.node(d.node(a.id(5)));
                if (!p || !q) bad = "회전 축의 절점이 덱에 없다";
                else { on = at(*p); axis = minus(at(*q), on); }
            }
            const double len = norm(axis);
            if (bad.empty() && omega != 0 && !(len > 0)) bad = "회전 축의 방향이 없다";
            std::set<int> pids;
            const Set* nodes = nullptr;
            if (bad.empty() && id != 0) {
                if (styp == 1) { if (const Set* s = d.set(Set::Kind::Part, id, bad)) pids.insert(s->ids.begin(), s->ids.end()); }
                else if (styp == 2) pids.insert(id);
                else if (styp == 3) nodes = d.set(Set::Kind::Node, id, bad);
                else bad = std::string(kDeckFault) + "STYP " + str(styp) + " 은 매뉴얼에 없는 값이다(1 ~ 3)";
            }
            std::vector<int> who;
            if (bad.empty()) {
                if (id == 0) for (const Node& n : m.nodes) who.push_back(n.id);
                else if (nodes) who = d.nodes(*nodes, bi);
                else {
                    std::set<int> seen;
                    for (const Elem& e : m.elems) if (pids.count(e.pid)) seen.insert(m.nodesOf(e), m.nodesOf(e) + e.n);
                    who.assign(seen.begin(), seen.end());
                    if (who.empty()) bad = "그 파트에 요소가 없다(관성 카드 없는 CNRB 는 LS-DYNA 도 여기서 알아보지 못한다)";
                }
            }
            if (!bad.empty()) { d.lost(bi, bad); continue; }
            if (slaved) {                                                                                  // 묶인 파트 · 절점에도 준다(191907)
                std::set<int> more(who.begin(), who.end());
                const size_t own = more.size();
                for (const auto& q : plan.rigids) if (std::any_of(q.parts.begin(), q.parts.end(), [&](int p) { return pids.count(p) > 0; })) more.insert(q.nodes.begin(), q.nodes.end());
                who.assign(more.begin(), more.end());
                d.near(bi, more.size() > own ? "IVATN 1(묶인 파트 · 절점에도 주기)은 강체에 합친 파트와 더한 절점에만 걸었다" : "IVATN 1(묶인 파트 · 절점에도 주기)은 걸지 않았다 — 적힌 파트 · 세트의 절점에만 주었다");
            }
            if (rigidToo) d.near(bi, "IRIGID(관성 카드가 준 속도를 덮는 칸)는 쓰지 않았다");
            const Vec3 w = omega == 0 ? Vec3{{0, 0, 0}} : Vec3{{omega * axis[0] / len, omega * axis[1] / len, omega * axis[2] / len}};
            if (std::any_of(d.cards.begin(), d.cards.end(), [](const cardcut::Block& c) { return (c.kw == "*INITIAL_VELOCITY" || c.kw == "*INITIAL_VELOCITY_NODE") && !c.data.empty(); }))
                d.near(bi, "*INITIAL_VELOCITY · _NODE 와 함께 쓸 수 없는 카드다(191963) — 카드 차례대로 덮고 _NODE 가 이기게 했다");
            for (const int n : who) {
                const Vec3 q = cross(w, minus(at(*m.node(n)), on));
                give(n, Six{{vel[0] + q[0], vel[1] + q[1], vel[2] + q[2], w[0], w[1], w[2]}}, bi);
            }
            d.used(bi);
        }
    }

    // ── 하중 ────────────────────────────────────────────────────────────────

    struct Pending { int block; std::string name; std::vector<std::array<int, 4>> segs; double size; int table; };
    std::vector<Pending> pending;

    // 곡선 하나를 부르는 하중의 공통 검사 — 까닭이 없으면 표의 차례
    int loadTable(int lcid, double shift, int block, std::string& bad) {
        if (bad.empty() && !history()) bad = kNoStep;
        if (bad.empty() && plan.kind == Analysis::Eigen) bad = "고유치 해석의 하중은 옮기지 않는다";
        if (bad.empty() && lcid < 0) bad = "음수 곡선 번호(변위의 함수 · 폭풍압 …)는 옮기지 않는다";
        return bad.empty() ? table(lcid, shift, 0, block, bad) : -1;
    }

    void force(int bi, const std::vector<int>& nodes, int dof, double sf, int cid, int tab, std::string& bad) {
        Frame f{};
        if (cid && !d.frame(cid, f, bad)) return;
        const size_t turn = dof > 4 ? 3 : 0, axis = static_cast<size_t>(dof > 4 ? dof - 5 : dof - 1);
        std::vector<int> who;
        std::map<int, int> body;                              // 강체의 기준 절점 → 모멘트를 넘겨받은 절점 수
        for (const int n : nodes) {
            if (!turn || plan.hasRotation(n)) who.push_back(n);
            else if (const auto r = rigidOf.find(n); r != rigidOf.end()) ++body[plan.rigids[static_cast<size_t>(r->second)].ref];
            else d.say(bi, Cls::Exact, "회전 자유도가 없는 절점의 모멘트는 뺐다 — LS-DYNA 도 걸지 않는다(207285)");
        }
        if (!body.empty()) d.near(bi, "회전 자유도가 없는 강체 절점의 모멘트는 강체의 기준 절점에 걸었다 — LS-DYNA 가 이 모멘트를 강체에 거는지는 확인하지 않았다(207285 는 회전 자유도가 있는 절점만 말한다)");
        for (size_t k = 0; k < 3; ++k) {
            const double c = cid ? f[axis][k] : k == axis ? 1 : 0;
            if (std::fabs(c) <= 1e-12) continue;
            if (!who.empty()) plan.forces.push_back({who, static_cast<int>(k + turn), sf * c, tab});
            for (const auto& [ref, count] : body) plan.forces.push_back({{ref}, static_cast<int>(k + turn), sf * c * count, tab});
        }
    }

    // *LOAD_NODE_POINT|SET · *LOAD_RIGID_BODY — ID DOF LCID SF CID M1 M2 M3(207121 · 208364)
    void nodeLoad(size_t b, char what) {
        const int bi = static_cast<int>(b);
        for (size_t k = 0; k < d.cards[b].data.size(); ++k) {
            std::string bad;
            const Row r = d.row(b, k, &bad);
            const int who = r.id(0), dof = r.id(1), cid = r.id(4);
            const double sf = r(3) == 0 ? 1 : r(3);
            if (bad.empty() && (dof == 4 || dof == 8)) bad = "면을 따라가는 힘(DOF " + str(dof) + ")은 옮기지 않는다";
            if (bad.empty() && (dof < 1 || dof > 7)) bad = std::string(kDeckFault) + "DOF " + str(dof) + " 은 매뉴얼에 없는 값이다";
            std::vector<int> nodes;
            if (bad.empty()) {
                if (what == 's') { if (const Set* s = d.set(Set::Kind::Node, who, bad)) nodes = d.nodes(*s, bi); }
                else if (what == 'n') { if (const int n = d.node(who)) nodes.push_back(n); else bad = std::string(kDeckFault) + "덱에 없는 절점이다"; }
                else if (const auto g = rigidId.find(who); g != rigidId.end()) {
                    nodes.push_back(plan.rigids[static_cast<size_t>(g->second)].ref);
                    if (!plan.rigids[static_cast<size_t>(g->second)].centre) d.near(bi, "힘을 무게중심이 아니라 강체의 지정 점(CMO 2)에 걸었다");
                } else bad = "파트 " + str(who) + " 가 옮긴 강체가 아니다";
            }
            const int tab = loadTable(r.id(2), 0, bi, bad);
            if (bad.empty()) force(bi, nodes, dof, sf, cid, tab, bad);
            if (!bad.empty()) { d.lost(bi, bad); continue; }
            d.used(bi);
        }
    }

    // *LOAD_SEGMENT[_SET] · *LOAD_SHELL_ELEMENT|SET, 저마다 [_ID] — 압력은 세그먼트(셸) 법선의 반대쪽으로 민다(210548 · 210550). 가로축은 AT 만큼 민다(209713)
    void pressure(size_t b, const std::string& kw) {
        const int bi = static_cast<int>(b);
        const bool id = kw.size() > 3 && kw.compare(kw.size() - 3, 3, "_ID") == 0, segment = starts(kw, "*LOAD_SEGMENT") && kw.find("_SET") == std::string::npos;
        const auto& data = d.cards[b].data;
        std::map<std::tuple<int, double, double>, size_t> group;                                           // *LOAD_SEGMENT — 같은 곡선 · 배율 · AT 을 하나로
        for (size_t k = id ? 1 : 0; k < data.size(); ++k) {
            std::string bad;
            const Row r = d.row(b, k, &bad);
            const size_t at0 = segment ? 0 : 1;
            const int who = segment ? 0 : r.id(0), lcid = r.id(at0);
            const double sf = r(at0 + 1) == 0 ? 1 : r(at0 + 1), arrive = r(at0 + 2);
            std::vector<std::array<int, 4>> segs;
            if (segment) {
                std::array<int, 4> s{{r.id(3), r.id(4), r.id(5), r.id(6)}};
                for (int& n : s) n = d.node(n);
                if (!s[3]) s[3] = s[2];
                segs.push_back(s);
                if (r(7) != 0) { ++k; d.near(bi, "세그먼트의 중간 절점(N5 ~ N8)은 쓰지 않았다"); }
            } else if (bad.empty()) {
                if (starts(kw, "*LOAD_SEGMENT_SET")) { if (const Set* s = d.set(Set::Kind::Segment, who, bad)) segs = s->segments; }
                else shellPressure(bi, starts(kw, "*LOAD_SHELL_SET"), who, segs, bad);
            }
            const int tab = loadTable(lcid, std::max(0.0, arrive), bi, bad);
            if (!bad.empty()) { d.lost(bi, bad); continue; }
            if (segment) {
                const auto in = group.emplace(std::make_tuple(lcid, sf, arrive), pending.size());
                if (!in.second) { pending[in.first->second].segs.push_back(segs[0]); continue; }
            }
            pending.push_back({bi, "PRESS" + str(static_cast<long long>(pending.size()) + 1), std::move(segs), sf, tab});
        }
    }
    void shellPressure(int bi, bool sets, int who, std::vector<std::array<int, 4>>& segs, std::string& bad) {
        std::set<int> want{who};
        if (sets) { const Set* s = d.set(Set::Kind::Shell, who, bad); if (!s) return; want.clear(); want.insert(s->ids.begin(), s->ids.end()); }
        for (const Elem& e : m.elems) {
            if (e.family != Family::Shell || !want.erase(e.id)) continue;
            const int* n = m.nodesOf(e);
            segs.push_back({{n[0], n[1], n[2], shapeCorners(e.shape) == 4 ? n[3] : n[2]}});
        }
        if (segs.empty()) bad = "덱에 없는 셸이다";
        else if (!want.empty()) d.lost(bi, "덱에 없는 셸은 뺐다", want.size());
    }
    void pressures() {
        std::vector<const std::vector<std::array<int, 4>>*> lists;
        for (const Pending& p : pending) lists.push_back(&p.segs);
        const auto hits = facesOfSegments(m, lists);
        for (size_t i = 0; i < pending.size(); ++i) {
            const Pending& p = pending[i];
            LoadPlan::Pressure out;
            out.name = p.name;
            out.size = p.size;
            out.table = p.table;
            size_t missing = 0;
            for (size_t g = 0; g < p.segs.size(); ++g) {
                const FaceHit& h = hits[i][g];
                if (h.elem < 0) { ++missing; continue; }
                const Elem& e = m.elems[static_cast<size_t>(h.elem)];
                if (t.ansys && e.n > shapeCorners(e.shape)) d.near(p.block, "중간 절점이 있는 면의 압력을 중간 절점까지 나눠 걸었다 — 덱의 세그먼트는 코너 절점뿐이다. 합력은 같고 나뉨이 다르다");
                out.faces.push_back({{static_cast<uint32_t>(h.elem), h.face}, h.reversed, p.segs[g]});
            }
            if (missing) d.lost(p.block, "옮긴 요소의 면이 아닌 세그먼트의 압력은 뺐다", missing);
            if (out.faces.empty()) { if (!missing) d.lost(p.block, "압력을 걸 면이 없다"); continue; }
            d.used(p.block);
            plan.pressures.push_back(std::move(out));
        }
    }

    // *LOAD_BODY_X|Y|Z|VECTOR — LCID SF LCIDDR XC YC ZC CID, 기준틀의 가속이라 힘은 반대쪽이다(203834). _PARTS 는 모든 *LOAD_BODY 에 걸린다(203626)
    void body() {
        std::vector<int> parts;
        int partsBlock = -1;
        std::string noParts;
        std::set<int> withElems;
        for (const Elem& e : m.elems) if (carriesMaterial(e.family)) withElems.insert(e.pid);
        for (size_t b = 0; b < d.cards.size(); ++b) {
            if (d.cards[b].kw != "*LOAD_BODY_PARTS" || d.cards[b].data.empty()) continue;
            if (partsBlock >= 0) { d.lost(static_cast<int>(b), "한 덱에 하나만 쓰는 카드다 — 앞의 것을 썼다"); continue; }
            partsBlock = static_cast<int>(b);
            const Row r = d.row(b, 0, &noParts);
            const Set* s = noParts.empty() ? d.set(Set::Kind::Part, r.id(0), noParts) : nullptr;
            if (s) for (const int p : s->ids) if (withElems.count(p)) parts.push_back(p);
            if (noParts.empty() && parts.empty()) noParts = "요소가 있는 파트가 없다";
            if (!noParts.empty()) d.lost(partsBlock, noParts);
        }
        const size_t before = plan.gravity.size();
        for (size_t b = 0; b < d.cards.size(); ++b) {
            const std::string& kw = d.cards[b].kw;
            const bool vector = kw == "*LOAD_BODY_VECTOR";
            if (!vector && kw != "*LOAD_BODY_X" && kw != "*LOAD_BODY_Y" && kw != "*LOAD_BODY_Z") continue;
            const int bi = static_cast<int>(b);
            for (size_t k = 0; k < d.cards[b].data.size(); k += vector ? 2 : 1) {
                std::string bad = noParts.empty() ? "" : "걸 파트(*LOAD_BODY_PARTS)를 정하지 못했다 — " + noParts;
                const Row r = d.row(b, k, &bad);
                const double sf = r(1) == 0 ? 1 : r(1);
                const bool relaxed = r(2) != 0;
                Vec3 a{{0, 0, 0}};
                if (vector) {
                    const Row w = d.row(b, k + 1, &bad);
                    a = {{w(0), w(1), w(2)}};
                    if (bad.empty() && std::fabs(norm(a) - 1) > 1e-6) bad = "벡터의 길이가 1 이 아니다 — 길이가 가속에 곱해지는지 매뉴얼이 말하지 않아 옮기지 않았다";
                } else a[static_cast<size_t>(kw.back() - 'X')] = 1;
                Frame f{};
                if (bad.empty() && r.id(6) && d.frame(r.id(6), f, bad)) { const Six s = turned({{a[0], a[1], a[2], 0, 0, 0}}, f); a = {{s[0], s[1], s[2]}}; }
                const int tab = loadTable(r.id(0), 0, bi, bad);
                if (!bad.empty()) { d.lost(bi, bad); continue; }
                if (relaxed) d.lost(bi, "동적 이완 때의 곡선(LCIDDR)은 옮기지 않았다");
                if (t.ansys && plan.kind == Analysis::Static) d.near(bi, "시간 표로 준 체적 가속이다 — ANSYS 문서는 ACEL · CMACEL 의 표를 전이 · 조화 해석에만 적어, 정적 해석이 받는지 확인하지 못했다");
                for (double& x : a) x *= sf;
                plan.gravity.push_back({a, tab, partsBlock < 0, parts});
                d.used(bi);
            }
        }
        if (partsBlock < 0 || !noParts.empty()) return;
        if (plan.gravity.size() == before) { d.lost(partsBlock, "옮긴 체적 하중이 없어 걸 것이 없다"); return; }
        d.used(partsBlock);
        if (t.ansys) d.near(partsBlock, "ANSYS 문서는 체적 가속을 건 요소가 다른 컴포넌트에도 들거나 밖의 요소와 절점을 나눠 쓰는 것을 막는다(CMACEL) — 파트의 컴포넌트와 겹친 것을 받는지 확인하지 못했다");
    }

    // ── 구속식 ──────────────────────────────────────────────────────────────

    int leader(size_t dof, int n) { auto& p = tied[dof]; auto it = p.emplace(n, n).first; while (it->second != it->first) it = p.find(it->second); return it->first; }
    void bind(const std::vector<int>& nodes, const std::array<bool, 3>& f, int block) {
        for (size_t k = 0; k < 3; ++k)
            for (const int n : nodes) if (f[k]) { tied[k][leader(k, n)] = leader(k, nodes[0]); tiedBlock[{n, static_cast<int>(k)}] = block; }
    }

    // *CONSTRAINED_NODE_SET[_ID] — NSID DOF TF(62102) · *CONSTRAINED_TIED_NODES_FAILURE — NSID EPPF ETYPE(66273)
    void nodeSet(size_t b, bool id, bool failure) {
        const int bi = static_cast<int>(b);
        for (size_t k = id ? 1 : 0; k < d.cards[b].data.size(); ++k) {
            if (id && k > 1) { d.lost(bi, kSecondCard, d.cards[b].data.size() - k); break; }
            std::string bad;
            const Row r = d.row(b, k, &bad);
            const int sid = r.id(0), dof = failure ? 7 : r.id(1);
            const double until = failure ? 0 : r(2), strain = failure ? r(1) : 0;
            if (bad.empty() && dof == 8) bad = "전위의 묶음(DOF 8)은 옮기지 않는다";
            if (bad.empty() && (dof < 1 || dof > 7)) bad = std::string(kDeckFault) + "DOF " + str(dof) + " 는 매뉴얼에 없는 값이다(1 ~ 8 — 4 = xy · 7 = xyz)";
            if (bad.empty() && until > 0 && early(until)) bad = plan.end > 0 ? "끝나기 전에 풀리는 묶음(TF " + real(until) + ")은 옮기지 않는다" : "풀리는 시각(TF " + real(until) + ")이 있는데 덱의 끝 시각을 몰라 옮기지 않았다";
            const Set* s = bad.empty() ? d.set(Set::Kind::Node, sid, bad) : nullptr;
            const std::vector<int> nodes = s ? d.nodes(*s, bi) : std::vector<int>();
            if (bad.empty() && nodes.size() < 2) bad = "묶을 절점이 둘이 안 된다";
            if (!bad.empty()) { d.lost(bi, bad); continue; }
            bind(nodes, codeDofs(dof), bi);
            d.used(bi);
            if (failure) d.near(bi, "깨짐(EPPF " + real(strain) + ")은 옮기지 않았다 — 끝까지 붙어 있다");
        }
    }

    // *CONSTRAINED_INTERPOLATION — ICID DNID DDOF CIDD ITYP INDSW FGM / INID IDOF TWGHTX TWGHTY TWGHTZ …(54080).
    // 독립 절점의 움직임에 가장 가까운 강체 운동(무게 최소 제곱)을 종속 절점 자리에서 읽는 식이다 — 작은 회전
    void interpolation(size_t b) {
        const int bi = static_cast<int>(b);
        std::string bad;
        const Row c = d.row(b, 0, &bad);
        const int dep = d.node(c.id(1));
        const bool sets = c.id(4) == 1;
        std::array<bool, 6> f{};
        std::string digits = c.f.size() > 2 ? deckscan::trim(c.f[2]) : std::string();
        if (digits.empty() || digits == "0") digits = "123456";
        for (const char ch : digits) { if (ch < '1' || ch > '6') { if (bad.empty()) bad = std::string(kDeckFault) + "DDOF " + digits + " 는 매뉴얼에 없는 값이다"; } else f[static_cast<size_t>(ch - '1')] = true; }
        if (bad.empty() && !dep) bad = "종속 절점이 덱에 없다";
        if (bad.empty() && c.id(3)) bad = "국소 좌표계(CIDD)는 옮기지 않는다";
        if (c(5) != 0 && c(5) != 1) d.near(bi, "절점이 지워진 뒤에도 이어 푸는 설정(INDSW " + real(c(5)) + ")은 옮기지 않았다");
        std::map<int, double> w;
        for (size_t k = 1; k < d.cards[b].data.size() && bad.empty(); ++k) {
            const Row r = d.row(b, k, &bad);
            const std::string idof = r.f.size() > 1 ? deckscan::trim(r.f[1]) : std::string();
            if (idof != "123" && idof != "123456" && !idof.empty() && idof != "0") { if (bad.empty()) bad = "병진 셋을 다 쓰지 않는 독립 절점(IDOF " + idof + ")은 옮기지 않는다"; break; }
            if (idof != "123") d.near(bi, "독립 절점의 회전은 쓰지 않았다 — 병진만으로 식을 지었다");
            const double x = r(2) == 0 ? 1 : r(2);
            if ((r(3) != 0 && r(3) != x) || (r(4) != 0 && r(4) != x)) { if (bad.empty()) bad = "방향마다 무게가 다른 독립 절점은 옮기지 않는다"; break; }
            std::vector<int> ids;
            if (sets) { if (const Set* s = d.set(Set::Kind::Node, r.id(0), bad)) ids = d.nodes(*s, bi); }
            else if (const int n = d.node(r.id(0))) ids.push_back(n);
            else if (bad.empty()) d.lost(bi, "덱에 없는 독립 절점은 뺐다");
            for (const int n : ids) w[n] += x;
        }
        w.erase(dep);
        double sum = 0;
        Vec3 mid{{0, 0, 0}};
        for (const auto& [n, x] : w) { sum += x; const Vec3 p = at(*m.node(n)); for (size_t k = 0; k < 3; ++k) mid[k] += x * p[k]; }
        if (bad.empty() && !(sum > 0)) bad = "독립 절점이 없다";
        if (!bad.empty()) { d.lost(bi, bad); return; }
        for (double& x : mid) x /= sum;
        Frame in{}, inv{};
        for (const auto& [n, x] : w) { const Vec3 r = minus(at(*m.node(n)), mid); for (size_t k = 0; k < 3; ++k) for (size_t q = 0; q < 3; ++q) in[k][q] += x * ((k == q ? dot(r, r) : 0) - r[k] * r[q]); }
        const bool turns = invert(in, inv);
        const Vec3 arm = minus(at(*m.node(dep)), mid);
        for (size_t k = 0; k < 6; ++k) {
            if (!f[k] || (k > 2 && !plan.hasRotation(dep))) continue;
            Vec3 unit{{0, 0, 0}};
            unit[k % 3] = 1;
            const Vec3 row = k < 3 ? cross(arm, unit) : unit;                                              // (θ × r)·e = θ·(r × e)
            if (!turns && norm(row) > 1e-9 * (norm(arm) + 1)) { d.lost(bi, "독립 절점이 한 줄이나 한 점에 있어 회전을 정할 수 없다 — 그 자유도의 식을 적지 않았다"); continue; }
            const Vec3 g = turns ? product(inv, row) : Vec3{{0, 0, 0}};
            Eq e;
            e.block = bi;
            e.e.push_back({dep, static_cast<int>(k), 1});
            for (const auto& [n, x] : w) {
                const Vec3 q = cross(g, minus(at(*m.node(n)), mid));
                for (size_t j = 0; j < 3; ++j) {
                    const double v = x * q[j] + (k == j ? x / sum : 0);
                    if (std::fabs(v) > 1e-12) e.e.push_back({n, static_cast<int>(j), -v});
                }
            }
            averages.push_back(std::move(e));
        }
        d.near(bi, "작은 회전의 식으로 적었다 — 크게 돌면 다르다");
        d.used(bi);
    }

    // 모은 묶음 · 식을 차례로 적는다 — 지워진 자유도는 뒤에서 쓸 수 없고 구속도 받을 수 없다(AU:pt08ch35s02aus131:29)
    void equations() {
        std::map<std::pair<int, int>, int> rep;                                                            // 지운 자유도 → 대신하는 절점
        auto held = [&](int n, int k) { const auto f = plan.fixed.find(n); return f != plan.fixed.end() && f->second[static_cast<size_t>(k)]; };
        std::set<std::pair<int, int>> pivots;
        for (const Eq& e : averages) pivots.insert({e.e[0].node, e.e[0].dof});
        for (int k = 0; k < 3; ++k) {
            std::map<int, std::vector<int>> group;
            std::vector<int> all;
            for (const auto& q : tied[static_cast<size_t>(k)]) all.push_back(q.first);
            for (const int n : all) group[leader(static_cast<size_t>(k), n)].push_back(n);
            for (auto& [lead, nodes] : group) {
                (void)lead;
                // 남길 절점 — 움직임이 이미 정해진 것(운동 · 구속 · 강체 · 다른 식의 종속)이 먼저다
                auto rank = [&](int n) { return moved.count({n, k}) ? 0 : held(n, k) ? 1 : rigidOf.count(n) ? 2 : along.count(n) ? 3 : pivots.count({n, k}) ? 4 : 5; };
                std::stable_sort(nodes.begin(), nodes.end(), [&](int a, int b) { return rank(a) < rank(b); });
                const int keep = nodes[0];
                if (rank(keep) == 2) d.near(tiedBlock.at({keep, k}), "강체에 든 절점을 기준으로 묶었다 — Abaqus/Standard 가 그 식을 받는지는 확인하지 않았다");
                for (size_t i = 1; i < nodes.size(); ++i) {
                    const int n = nodes[i], r = rank(n);
                    if (r == 1 && rank(keep) == 1) continue;                                               // 둘 다 0 으로 붙잡혀 있다
                    if (r < 5) { d.lost(tiedBlock.at({n, k}), "이미 다른 구속이 정하는 절점 자유도는 묶지 않았다"); continue; }
                    plan.equations.push_back({{n, k, 1}, {keep, k, -1}});
                    gone.insert({n, k});
                    rep[{n, k}] = keep;
                }
            }
        }
        auto place = [&](const Eq& q) {
            LoadPlan::Equation e;
            for (LoadPlan::Term x : q.e) {
                if (const auto r = rep.find({x.node, x.dof}); r != rep.end() && !e.empty()) x.node = r->second;
                const auto same = std::find_if(e.begin(), e.end(), [&](const LoadPlan::Term& o) { return o.node == x.node && o.dof == x.dof; });
                if (same == e.end()) e.push_back(x); else same->c += x.c;
            }
            const bool clash = held(e[0].node, e[0].dof) || moved.count({e[0].node, e[0].dof}) || rigidOf.count(e[0].node) || std::fabs(e[0].c) < 1e-9 ||
                               std::any_of(e.begin(), e.end(), [&](const LoadPlan::Term& x) { return gone.count({x.node, x.dof}) > 0; });
            if (clash) { d.lost(q.block, "이미 다른 구속이 정하는 자유도의 식은 적지 않았다"); return; }
            gone.insert({e[0].node, e[0].dof});
            plan.equations.push_back(std::move(e));
        };
        for (const Eq& e : averages) place(e);
        for (auto& [n, two] : along)                                                                       // 국소 좌표계의 SPC — 전역 구속과 함께 소거한다
            for (size_t g = 0; g < 2; ++g) {
                if (two[g].empty()) continue;
                auto rows = two[g];
                for (size_t k = 0; k < 3; ++k) if (held(n, static_cast<int>(k + 3 * g))) { Vec3 u{{0, 0, 0}}; u[k] = 1; rows.push_back(u); }
                for (const Vec3& r : reduce(std::move(rows))) {
                    Eq e;
                    e.block = alongBlock.at(n);
                    for (size_t k = 0; k < 3; ++k) if (r[k] != 0) e.e.push_back({n, static_cast<int>(k + 3 * g), r[k]});
                    if (e.e.size() > 1) place(e);
                    else if (moved.count({n, e.e[0].dof})) d.near(e.block, kHeldAndMoved);
                    else plan.fixed[n][static_cast<size_t>(e.e[0].dof)] = true;
                }
            }
    }

    void run() {
        for (const Elem& e : m.elems)
            if (e.family == Family::Shell || e.family == Family::Beam) plan.rotating.insert(m.nodesOf(e), m.nodesOf(e) + e.n);
        analysis();
        rigids();
        for (const auto& f : m.nodeFix) {                                                                  // *NODE 의 TC · RC
            const auto u = codeDofs(f.tc), w = codeDofs(f.rc);
            if (f.tc < 0 || f.tc > 7 || f.rc < 0 || f.rc > 7) d.lost(f.block, std::string(kDeckFault) + "TC · RC 가 0 ~ 7 밖인 절점이 있다");
            else hold(d.node(f.node), {{u[0], u[1], u[2], w[0], w[1], w[2]}}, nullptr, f.block);
        }
        for (size_t b = 0; b < d.cards.size(); ++b) {
            const std::string& kw = d.cards[b].kw;
            const bool id = kw.size() > 3 && kw.compare(kw.size() - 3, 3, "_ID") == 0;
            const std::string bare = id ? kw.substr(0, kw.size() - 3) : kw;
            if (bare == "*BOUNDARY_SPC_SET" || bare == "*BOUNDARY_SPC_NODE") spc(b, bare.back() == 'T', id);
            else if (bare == "*CONSTRAINED_NODE_SET") nodeSet(b, id, false);
            else if (kw == "*CONSTRAINED_TIED_NODES_FAILURE") nodeSet(b, false, true);
            else if (kw == "*CONSTRAINED_INTERPOLATION" && !d.cards[b].data.empty()) interpolation(b);
        }
        const std::string head = "*BOUNDARY_PRESCRIBED_MOTION_";
        for (size_t b = 0; b < d.cards.size(); ++b) {                                                      // SPC 를 다 안 뒤에
            std::string kw = d.cards[b].kw;
            const bool id = kw.size() > 3 && kw.compare(kw.size() - 3, 3, "_ID") == 0;
            if (id) kw.resize(kw.size() - 3);
            if (kw == head + "NODE" || kw == head + "SET" || kw == head + "RIGID") motion(b, kw.substr(head.size()), id);
            else if (kw == "*LOAD_NODE_POINT") nodeLoad(b, 'n');
            else if (kw == "*LOAD_NODE_SET") nodeLoad(b, 's');
            else if (kw == "*LOAD_RIGID_BODY") nodeLoad(b, 'r');
            else if (kw == "*LOAD_SEGMENT" || kw == "*LOAD_SEGMENT_SET" || kw == "*LOAD_SHELL_ELEMENT" || kw == "*LOAD_SHELL_SET") pressure(b, d.cards[b].kw);
        }
        pressures();
        body();
        equations();
        velocities();
        for (auto it = plan.fixed.begin(); it != plan.fixed.end();) it = std::any_of(it->second.begin(), it->second.end(), [](bool f) { return f; }) ? std::next(it) : plan.fixed.erase(it);
        planContacts(d, t, rigidOf, gone, plan);
        d.flush();
    }
};

}  // namespace

// ── 카드 찾기 ───────────────────────────────────────────────────────────────

DeckRefs::DeckRefs(const Model& model, Ledger& ledger) : m(model), led(ledger), cards(cardcut::blocks(model.deck.lines)) {}

Row DeckRefs::row(size_t block, size_t line, std::string* bad) const {
    const auto& d = cards[block].data;
    return {line < d.size() ? cardcut::cut(m.deck.lines[d[line]], cardWidth(m, cards[block].kwLine)).f : std::vector<std::string>(), bad};
}

const Set* DeckRefs::set(Set::Kind kind, int id, std::string& why) const {
    for (const Set& s : m.sets) {
        if (s.kind != kind || s.id != id) continue;
        if (s.resolved) return &s;
        why = "세트 " + str(id) + " 의 멤버를 정하지 못했다 — " + s.why;
        return nullptr;
    }
    static const char* const names[] = {"절점", "파트", "세그먼트", "솔리드", "셸", "보", "두께 셸", "이산", ""};
    static const char* const heads[] = {"*SET_NODE", "*SET_PART", "*SET_SEGMENT", "*SET_SOLID", "*SET_SHELL", "*SET_BEAM", "*SET_TSHELL", "*SET_DISCRETE"};
    std::string hidden;                                        // 번호를 읽지 못한(&변수) 세트 카드 — 없는 것인지 그것인지 알 수 없다
    if (static_cast<size_t>(kind) < std::size(heads))          // 가운데 모델의 리더가 모르는 꼴(*SET_NODE_LIST_SMOOTH …)이면 없는 것이 아니다
        for (size_t b = 0; b < cards.size(); ++b) {
            if (!starts(cards[b].kw, heads[static_cast<size_t>(kind)])) continue;
            std::string bad;
            if (row(b, bareTitle(cards[b].kw) == cards[b].kw ? 0 : 1, &bad).id(0) == id) {
                why = std::string(names[static_cast<size_t>(kind)]) + " 세트 " + str(id) + " 은 덱에 있지만 이 판이 멤버를 읽지 않는 꼴이다(" + cards[b].kw + ")";
                return nullptr;
            }
            if (!bad.empty() && hidden.empty()) hidden = cards[b].kw;
        }
    const std::string name = std::string(names[static_cast<size_t>(kind)]) + " 세트 " + str(id);
    why = hidden.empty() ? std::string(kDeckFault) + name + " 이 덱에 없다" : name + " 을 찾지 못했다 — 번호를 읽지 못한 " + hidden + " 가 있어 그것인지 알 수 없다";
    return nullptr;
}

int DeckRefs::node(int id) const {
    const auto j = m.joined.find(id);
    const int n = j == m.joined.end() ? id : j->second;
    return m.node(n) ? n : 0;
}

std::vector<int> DeckRefs::nodes(const Set& s, int block) {
    std::vector<int> out;
    size_t missing = 0;
    for (const int id : s.ids) { if (m.node(id)) out.push_back(id); else ++missing; }
    if (missing) near(block, "세트 " + str(s.id) + " 의 덱에 없는 절점은 뺐다", missing);
    return out;
}

bool DeckRefs::frame(int cid, Frame& f, std::string& why, Vec3* origin, int depth) {
    for (size_t b = 0; b < cards.size(); ++b) {
        const std::string kw = bareTitle(cards[b].kw);
        const bool system = kw == "*DEFINE_COORDINATE_SYSTEM", vector = kw == "*DEFINE_COORDINATE_VECTOR", three = kw == "*DEFINE_COORDINATE_NODES";
        if (!system && !vector && !three) continue;
        for (size_t k = kw == cards[b].kw ? 0 : 1; k < cards[b].data.size(); k += system ? 2 : 1) {
            std::string bad;
            bool based = false;                                // 바탕 좌표계의 탈이다
            const Row r = row(b, k, &bad);
            if (r.id(0) != cid) continue;
            Vec3 x{{0, 0, 0}}, p{{0, 0, 0}}, o{{0, 0, 0}};
            if (system) {                                      // CID XO YO ZO XL YL ZL CIDL / XP YP ZP
                const Row q = row(b, k + 1, &bad);
                o = {{r(1), r(2), r(3)}};
                x = minus({{r(4), r(5), r(6)}}, o);
                p = minus({{q(0), q(1), q(2)}}, o);
                if (const int base = r.id(7); bad.empty() && base) {      // CIDL — 점들을 그 좌표계에서 적었다(Vol_I 128831)
                    Frame a;
                    Vec3 from{{0, 0, 0}};
                    if (depth > 20) { why = "바탕 좌표계(CIDL)가 돌고 돈다"; return false; }
                    else if (frame(base, a, bad, &from, depth + 1)) {
                        auto out = [&](const Vec3& v) { Vec3 w{{0, 0, 0}}; for (size_t i = 0; i < 3; ++i) for (size_t j = 0; j < 3; ++j) w[j] += v[i] * a[i][j]; return w; };
                        x = out(x);
                        p = out(p);
                        o = out(o);
                        for (size_t j = 0; j < 3; ++j) o[j] += from[j];
                    } else based = true;
                }
            } else if (vector) {                               // CID XX YX ZX XV YV ZV NID
                x = {{r(1), r(2), r(3)}};
                p = {{r(4), r(5), r(6)}};
                if (bad.empty() && r(7) != 0) bad = "절점을 따라 도는 좌표계다(NID)";
            } else {                                           // CID N1 N2 N3 FLAG DIR
                const Node *a = m.node(node(r.id(1))), *c = m.node(node(r.id(2))), *e = m.node(node(r.id(3)));
                const std::string dir = r.f.size() > 5 ? deckscan::trim(r.f[5]) : std::string();
                if (bad.empty() && r(4) != 0) bad = "절점을 따라 도는 좌표계다(FLAG 1)";
                if (bad.empty() && !dir.empty() && dir != "X" && dir != "x" && dir != "0") bad = "x 축이 아닌 축으로 정의했다(DIR " + dir + ")";
                if (bad.empty() && (!a || !c || !e)) bad = "좌표계의 절점이 덱에 없다";
                if (bad.empty()) { o = at(*a); x = minus(at(*c), o); p = minus(at(*e), o); }
            }
            const Vec3 z = cross(x, p);
            if (bad.empty() && !(norm(z) > 1e-9 * norm(x) * norm(p))) bad = "두 방향이 나란하다";
            if (!bad.empty()) { why = based && depth ? bad : "좌표계 " + str(cid) + " 을 쓸 수 없다 — " + bad; return false; }
            const Vec3 y = cross(z, x);
            f = {{x, y, z}};
            for (Vec3& a : f) { const double l = norm(a); for (double& v : a) { v /= l; if (std::fabs(v) < 1e-14) v = 0; } }
            if (origin) *origin = o;
            used(static_cast<int>(b));
            return true;
        }
    }
    why = std::string(kDeckFault) + "좌표계 " + str(cid) + " 이 덱에 없다";
    return false;
}

bool DeckRefs::box(int id, std::array<double, 6>& b, std::string& why) {
    for (size_t i = 0; i < cards.size(); ++i) {
        if (bareTitle(cards[i].kw) != "*DEFINE_BOX") continue;
        for (size_t k = cards[i].kw == "*DEFINE_BOX" ? 0 : 1; k < cards[i].data.size(); ++k) {
            std::string bad;
            const Row r = row(i, k, &bad);
            if (r.id(0) != id) continue;
            for (size_t q = 0; q < 6; ++q) b[q] = r(q + 1);
            if (!bad.empty()) { why = bad; return false; }
            used(static_cast<int>(i));
            return true;
        }
    }
    why = "상자 " + str(id) + " 를 읽지 못했다(덱에 없거나 *DEFINE_BOX 밖의 꼴이다)";
    return false;
}

void DeckRefs::say(int block, Cls c, const std::string& why, size_t n) { tally_[{block, c, why}] += n; }

void DeckRefs::used(int block) {
    if (!used_.insert(block).second) return;
    led.mark(block, Cls::Exact, "");
    led.wrote(block);
}

void DeckRefs::flush() {
    for (const auto& [key, n] : tally_) led.mark(std::get<0>(key), std::get<1>(key), std::get<2>(key) + (n > 1 ? " — " + std::to_string(n) + " 곳" : ""));
    tally_.clear();
    std::set<std::pair<bool, int>> seen;                         // (상자인가, 번호) — 앞에서 정의한 것
    for (size_t b = 0; b < cards.size(); ++b) {
        const std::string kw = bareTitle(cards[b].kw);
        const bool box = starts(kw, "*DEFINE_BOX");
        if ((!box && !starts(kw, "*DEFINE_COORDINATE_")) || cards[b].data.empty()) continue;
        const int id = row(b, kw == cards[b].kw ? 0 : 1, nullptr).id(0);
        const bool again = !seen.insert({box, id}).second;
        if (!used_.count(static_cast<int>(b))) led.mark(static_cast<int>(b), Cls::Dropped, again ? (box ? "BOXID " : "CID ") + str(id) + kAgain : "옮긴 카드가 쓰지 않는다 — 적지 않았다");
    }
}

Vec3 facetRing(const Model& m, const LoadPlan::Facet& f, std::vector<int>& ring) {
    const Elem& e = m.elems[f.elem];
    const int* n = m.nodesOf(e);
    ring.clear();
    if (e.family == Family::Shell) {
        ring.assign(n, n + shapeCorners(e.shape));
        if (f.face == 1) std::reverse(ring.begin(), ring.end());
    } else for (const int k : shapeFaces(e.shape)[static_cast<size_t>(f.face)]) ring.push_back(n[k]);
    const Vec3 a = at(*m.node(ring[0])), b = at(*m.node(ring[1])), c = at(*m.node(ring[2])), q = ring.size() > 3 ? at(*m.node(ring[3])) : c;
    Vec3 z = cross(minus(c, a), minus(q, b));
    const double l = norm(z);
    if (l > 0) for (double& v : z) v /= l;
    return z;
}

double solidVolume(const Model& m, const Elem& e) { return std::fabs(signedVolume(m, e)); }

LoadPlan planLoads(const Model& m, const Physics& ph, const Materials& mats, const LoadTarget& t, Ledger& led) {
    Planner p(m, ph, mats, t, led);
    p.run();
    return std::move(p.plan);
}

std::string loadsJson(const LoadPlan& p) {
    auto num = [](double v) { char b[32]; std::snprintf(b, sizeof(b), "%.10g", v); return std::string(b); };
    size_t moving = 0, forced = 0, first = 0;
    for (const auto& x : p.motions) moving += x.nodes.size();
    for (const auto& x : p.forces) forced += x.nodes.size();
    for (const auto& x : p.velocity) first += x.second.size();
    std::string s = "{\"step\": \"" + std::string(p.step ? analysisName(p.kind) : "none") + "\", \"fixed_nodes\": " + str(static_cast<long long>(p.fixed.size())) + ", \"equations\": " + str(static_cast<long long>(p.equations.size())) +
                    ", \"moved_nodes\": " + str(static_cast<long long>(moving)) + ", \"loaded_nodes\": " + str(static_cast<long long>(forced)) + ", \"initial_velocity_nodes\": " + str(static_cast<long long>(first)) +
                    ", \"pressures\": " + str(static_cast<long long>(p.pressures.size())) + ", \"body_loads\": " + str(static_cast<long long>(p.gravity.size())) + ", \"rigid_bodies\": [";
    for (size_t i = 0; i < p.rigids.size(); ++i) {
        const auto& r = p.rigids[i];
        const Vec3& c = p.added[static_cast<size_t>(-r.ref - 1)];
        s += (i ? ", " : "") + std::string("{\"id\": ") + str(r.id) + ", \"kind\": \"" + (r.parts.empty() ? "nodes" : "parts") + "\", \"nodes\": " + str(static_cast<long long>(r.nodes.size())) + ", \"reference\": [" + num(c[0]) + ", " + num(c[1]) + ", " + num(c[2]) + "]}";
    }
    s += "], \"ties\": [";
    for (size_t i = 0; i < p.ties.size(); ++i) {
        const auto& t = p.ties[i];
        s += (i ? ", " : "") + std::string("{\"name\": \"") + t.name + "\", \"nodes\": " + str(static_cast<long long>(t.asked)) + ", \"tied\": " + str(static_cast<long long>(t.nodes.size())) + "}";
    }
    s += "], \"contacts\": [";
    for (size_t i = 0; i < p.contacts.size(); ++i) s += (i ? ", \"" : "\"") + p.contacts[i].name + "\"";
    return s + "]}";
}

}  // namespace solver_export
}  // namespace KooRemapper
