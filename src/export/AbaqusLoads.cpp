// Abaqus 대상 — 구속 · 강체 · 구속식 · 묶음 · 접촉 · 시간 곡선 · 초기 속도(모형 자료)와 스텝 · 강제 운동 · 하중 · 일반 접촉(스텝)을 .inp 글로 쓴다
//
// 묶음은 우리가 고른 절점만 *TIE 의 TIED NSET 으로 묶는다 — 거리를 기본값(면 대각선의 5 · 10 %)에 맡기면 덱에서는 묶이는 절점이 풀린다. 접촉은 명시 해석이면 일반 접촉, 그 밖이면
// 접촉 쌍이다(사용자 결정 2026-12-22). 출처는 Abaqus 2016 Keywords Guide(KW) · Analysis User's Guide(UG)
#include "export/ExportLoads.h"

#include <algorithm>
#include <cmath>

namespace KooRemapper {
namespace solver_export {

// 면 번호 — UG 28.1.4 「Element faces」 표(코너 묶음으로 찾는다)
std::string abaqusFace(const Elem& e, int face) {
    if (e.family == Family::Shell) return face < 0 ? "" : face == 0 ? "SPOS" : "SNEG";
    static const std::map<int, std::vector<std::set<int>>> table = {
        {4, {{0, 1, 2}, {0, 3, 1}, {1, 3, 2}, {2, 3, 0}}},
        {5, {{0, 1, 2, 3}, {0, 4, 1}, {1, 4, 2}, {2, 4, 3}, {3, 4, 0}}},
        {6, {{0, 1, 2}, {3, 5, 4}, {0, 3, 4, 1}, {1, 4, 5, 2}, {2, 5, 3, 0}}},
        {8, {{0, 1, 2, 3}, {4, 7, 6, 5}, {0, 4, 5, 1}, {1, 5, 6, 2}, {2, 6, 7, 3}, {3, 7, 4, 0}}}};
    const auto& corners = shapeFaces(e.shape)[static_cast<size_t>(face)];
    const auto& t = table.at(shapeCorners(e.shape));
    return "S" + std::to_string(std::find(t.begin(), t.end(), std::set<int>(corners.begin(), corners.end())) - t.begin() + 1);
}

std::string abaqusLine(const std::string& line) {
    constexpr size_t kMax = 256;
    std::string out, rest = line;
    while (line[0] == '*' && rest.size() > kMax) {
        const size_t cut = rest.rfind(", ", kMax - 1);
        if (cut == std::string::npos) break;
        out += rest.substr(0, cut) + ",\n";
        rest.erase(0, cut + 2);
    }
    return out + rest;
}

namespace {

class AbaqusLoads : public LoadWriter {
public:
    explicit AbaqusLoads(const WriterContext& c) : m_(c.m), p_(c.plan), num_(c.num) {
        for (const auto& [name, ids] : c.nsets) names_.emplace(ids, name);
        FreeNumber node{*std::max_element(num_.node.begin(), num_.node.end()), c.maxNumber};
        while (added_.size() < p_.added.size()) added_.push_back(node.next(num_.node));
        reference();
        rigid(c);
        fixed();
        equations();
        surfaces();
        ties();
        interactions();
        for (const auto& t : p_.tables) {
            if (!p_.step) break;
            // SMOOTH — 직접 적분 동적 해석(Standard)은 변위 · 속도 경계의 곡선을 점마다 앞뒤 1/4 구간씩 둥글린다(KW *AMPLITUDE). LS-DYNA 는 꺾인 그대로다
            model_.push_back("*AMPLITUDE, NAME=" + t.name + ", DEFINITION=TABULAR, TIME=TOTAL TIME" + (p_.kind == Analysis::Dynamic ? ", SMOOTH=0." : ""));
            std::vector<std::string> v;
            for (const auto& [x, y] : t.p) { v.push_back(real(x)); v.push_back(real(y)); }
            list(model_, v, 8);
        }
        size_t k = 0;
        for (const auto& [v, nodes] : p_.velocity) {
            const std::string who = set(nodes, "V0_" + std::to_string(++k));
            model_.push_back("*INITIAL CONDITIONS, TYPE=VELOCITY");
            for (size_t i = 0; i < 6; ++i) if (v[i] != 0) model_.push_back(who + ", " + std::to_string(i + 1) + ", " + real(v[i]));
        }
        if (p_.step) history(c);
    }
    void model(std::ostream& o) const override { for (const auto& l : model_) o << abaqusLine(l) << '\n'; }
    void step(std::ostream& o) const override { for (const auto& l : step_) o << abaqusLine(l) << '\n'; }

private:
    using Lines = std::vector<std::string>;
    const Model& m_;
    const LoadPlan& p_;
    const Numbering& num_;
    std::vector<int> added_;                                     // 새로 짓는 절점(강체의 기준 절점)의 번호
    std::map<std::vector<int>, std::string> names_;              // 절점 묶음 → 이미 지은 세트
    std::map<std::tuple<double, double, double>, std::string> frictions_;
    Lines model_, step_;

    int no(int key) const { return key < 0 ? added_[static_cast<size_t>(-key - 1)] : num_.nodeOf(m_, key); }
    static void list(Lines& out, const std::vector<std::string>& v, size_t perLine) {
        for (size_t i = 0; i < v.size(); i += perLine) {
            std::string l = v[i];
            for (size_t k = i + 1; k < std::min(v.size(), i + perLine); ++k) l += ", " + v[k];
            out.push_back(std::move(l));
        }
    }
    // 절점 묶음의 이름 — 같은 절점의 세트가 있으면 그 이름, 절점 하나면 번호(named 면 늘 세트)
    std::string set(const std::vector<int>& nodes, const std::string& name, bool named = false) {
        std::vector<int> ids;
        for (const int n : nodes) ids.push_back(no(n));
        std::sort(ids.begin(), ids.end());
        ids.erase(std::unique(ids.begin(), ids.end()), ids.end());
        if (ids.size() == 1 && !named) return std::to_string(ids[0]);
        const auto it = names_.emplace(ids, name);
        if (!it.second) return it.first->second;
        model_.push_back("*NSET, NSET=" + name);
        std::vector<std::string> v;
        for (const int i : ids) v.push_back(std::to_string(i));
        list(model_, v, 12);
        return name;
    }

    void reference() {
        if (p_.added.empty()) return;
        model_.push_back("*NODE, NSET=RIGID_REF");
        for (size_t i = 0; i < p_.added.size(); ++i) model_.push_back(std::to_string(added_[i]) + ", " + real(p_.added[i][0]) + ", " + real(p_.added[i][1]) + ", " + real(p_.added[i][2]));
    }
    void rigid(const WriterContext& c) {
        for (const auto& r : p_.rigids) {
            std::string line = "*RIGID BODY, REF NODE=" + std::to_string(no(r.ref));
            if (!r.parts.empty()) {
                std::string who = c.partName(r.parts[0]);
                if (r.parts.size() > 1) {
                    who = "RB" + std::to_string(r.id);
                    model_.push_back("*ELSET, ELSET=" + who);
                    for (const int p : r.parts) model_.push_back(c.partName(p));
                }
                // 더한 절점의 질량 몫은 Abaqus 가 무게중심을 다시 셈할 때 들지 않는다(UG 2.4.1 — 강체의 요소와 점 질량만). 기준 절점을 우리가 셈한 자리에 그대로 둔다
                line += ", ELSET=" + who + (r.centre && r.extra.empty() ? ", POSITION=CENTER OF MASS" : ", POSITION=INPUT");
            } else line += ", POSITION=INPUT";
            // 요소 밖의 절점(CNRB · 더한 절점) — 회전이 있는 절점은 회전까지, 없는 절점은 병진만 묶는다
            const std::string head = (r.parts.empty() ? "CNRB" : "RB") + std::to_string(r.id);
            std::vector<int> turning, plain;
            for (const int n : r.parts.empty() ? r.nodes : r.extra) (p_.hasRotation(n) ? turning : plain).push_back(n);
            if (!plain.empty()) line += ", PIN NSET=" + set(plain, head + "_PIN", true);
            if (!turning.empty()) line += ", TIE NSET=" + set(turning, head + "_TIE", true);
            model_.push_back(line);
        }
    }
    void fixed() {
        std::map<LoadPlan::Dofs, std::vector<int>> by;
        for (const auto& [n, f] : p_.fixed) by[f].push_back(n);
        for (const auto& [f, nodes] : by) {
            std::string digits;
            for (int k = 0; k < 6; ++k) if (f[static_cast<size_t>(k)]) digits += static_cast<char>('1' + k);
            const std::string who = set(nodes, "FIX_" + digits);
            model_.push_back("*BOUNDARY");
            for (size_t k = 0; k < 6; ++k) {
                if (!f[k]) continue;
                size_t last = k;
                while (last < 5 && f[last + 1]) ++last;
                model_.push_back(who + ", " + std::to_string(k + 1) + ", " + std::to_string(last + 1));
                k = last;
            }
        }
    }
    void equations() {
        if (!p_.equations.empty()) model_.push_back("*EQUATION");
        for (const auto& e : p_.equations) {
            model_.push_back(std::to_string(e.size()));
            std::vector<std::string> v;
            for (const auto& t : e) { v.push_back(std::to_string(no(t.node))); v.push_back(std::to_string(t.dof + 1)); v.push_back(real(t.c)); }
            list(model_, v, 12);                                 // 한 줄에 네 항(KW *EQUATION)
        }
    }

    void surface(const std::string& name, const std::vector<LoadPlan::Facet>& faces, Lines& out) const {
        out.push_back("*SURFACE, NAME=" + name + ", TYPE=ELEMENT");
        for (const auto& f : faces) out.push_back(std::to_string(num_.elem[f.elem]) + ", " + abaqusFace(m_.elems[f.elem], f.face));
    }
    void nodeSurface(const std::string& name, const std::vector<int>& nodes) {
        const std::string who = set(nodes, name + "_N", true);
        model_.push_back("*SURFACE, NAME=" + name + ", TYPE=NODE");
        model_.push_back(who + ",");
    }
    void surfaces() {
        for (const auto& s : p_.surfaces) { if (s.nodes.empty()) surface(s.name, s.faces, model_); else nodeSurface(s.name, s.nodes); }
        for (const auto& s : p_.pressures) {                     // 감김이 바깥 법선과 반대인 면은 힘이 반대쪽이라 따로 모은다
            std::vector<LoadPlan::Facet> out, in;
            for (const auto& f : s.faces) (f.inward ? in : out).push_back(f.at);
            if (!out.empty()) surface(s.name, out, model_);
            if (!in.empty()) surface(s.name + "R", in, model_);
        }
    }
    void ties() {
        for (const auto& t : p_.ties) {
            nodeSurface(t.name + "_S", t.nodes);
            model_.push_back("*TIE, NAME=" + t.name + ", TYPE=NODE TO SURFACE, TIED NSET=" + set(t.nodes, "", true) + (t.move ? ", ADJUST=YES, NO THICKNESS" : ", ADJUST=NO") + (t.rotation ? "" : ", NO ROTATION"));
            model_.push_back(t.name + "_S, " + p_.surfaces[static_cast<size_t>(t.master)].name);
        }
    }

    std::string side(int i) const { return i < 0 ? std::string() : p_.surfaces[static_cast<size_t>(i)].name; }
    void interactions() {
        for (const auto& c : p_.contacts) {
            const auto it = frictions_.emplace(std::make_tuple(c.fs, c.fd, c.dc), "INT" + std::to_string(frictions_.size() + 1));
            if (!it.second) continue;
            model_.push_back("*SURFACE INTERACTION, NAME=" + it.first->second);
            if (c.fs == 0 && c.fd == 0) continue;
            model_.push_back(c.dc != 0 ? "*FRICTION, EXPONENTIAL DECAY" : "*FRICTION");
            model_.push_back(real(c.fs) + (c.dc != 0 ? ", " + real(c.fd) + ", " + real(c.dc) : ","));
        }
        if (!p_.pairs) return;
        for (const auto& c : p_.contacts) {
            const bool nodal = !p_.surfaces[static_cast<size_t>(c.a)].nodes.empty();
            model_.push_back("*CONTACT PAIR, INTERACTION=" + frictions_.at({c.fs, c.fd, c.dc}) + (nodal ? ", TYPE=NODE TO SURFACE" : ", TYPE=SURFACE TO SURFACE"));
            model_.push_back(side(c.a) + ", " + side(c.b));
        }
    }

    // 일반 접촉 — 전체 접촉을 먼저 적어 좁은 접촉의 마찰이 이기게 한다(KW *CONTACT PROPERTY ASSIGNMENT)
    void general() {
        if (p_.contacts.empty() || p_.pairs) return;
        std::vector<const LoadPlan::Contact*> all;
        for (const auto& c : p_.contacts) all.push_back(&c);
        std::stable_sort(all.begin(), all.end(), [](auto* a, auto* b) { return (a->a < 0 && a->b < 0) > (b->a < 0 && b->b < 0); });
        auto nodal = [&](const LoadPlan::Contact* c) { return c->a >= 0 && !p_.surfaces[static_cast<size_t>(c->a)].nodes.empty(); };
        step_.push_back("*CONTACT");
        if (all[0]->a < 0 && all[0]->b < 0 && std::none_of(all.begin(), all.end(), nodal)) step_.push_back("*CONTACT INCLUSIONS, ALL EXTERIOR");
        else {
            step_.push_back("*CONTACT INCLUSIONS");
            for (const auto* c : all) step_.push_back(side(c->a) + ", " + side(c->b));                      // 둘 다 비면 모형 전체다(UG 36.4.1)
        }
        bool any = false;
        for (const auto& t : p_.ties) {
            if (t.slave < 0) continue;
            if (!any) step_.push_back("*CONTACT EXCLUSIONS");
            any = true;
            step_.push_back(side(t.slave) + ", " + side(t.master));
        }
        step_.push_back("*CONTACT PROPERTY ASSIGNMENT");
        for (const auto* c : all) step_.push_back(side(c->a) + ", " + side(c->b) + ", " + frictions_.at({c->fs, c->fd, c->dc}));
        any = false;
        for (const auto* c : all)
            for (size_t k = 0; k < 2; ++k) {
                if (c->thick[k] == 0 && c->scale[k] == 1) continue;
                if (!any) step_.push_back("*SURFACE PROPERTY ASSIGNMENT, PROPERTY=THICKNESS");
                any = true;
                step_.push_back(side(k ? c->b : c->a) + ", " + (c->thick[k] > 0 ? real(c->thick[k]) : "ORIGINAL") + ", " + real(c->scale[k]));
            }
    }

    std::string amplitude(int table) const { return ", AMPLITUDE=" + p_.tables[static_cast<size_t>(table)].name; }
    void history(const WriterContext& c) {
        const std::string large = std::string(", NLGEOM=") + (p_.linear ? "NO" : "YES") + ", INC=1000000";
        if (p_.kind == Analysis::Explicit) {
            step_.push_back("*STEP");
            step_.push_back("*DYNAMIC, EXPLICIT");
            step_.push_back(", " + real(p_.end));
        } else if (p_.kind == Analysis::Eigen) {
            step_.push_back("*STEP");
            step_.push_back("*FREQUENCY");
            step_.push_back(std::to_string(p_.modes) + ",");
        } else {
            step_.push_back("*STEP" + large);
            step_.push_back((p_.kind == Analysis::Static ? std::string("*STATIC") : "*DYNAMIC, TIME INTEGRATOR=HHT-TF, ALPHA=0., BETA=" + real(p_.beta) + ", GAMMA=" + real(p_.gamma)) + (p_.autoStep ? "" : ", DIRECT"));
            step_.push_back(real(p_.dt0) + ", " + real(p_.end) + (p_.autoStep ? ", " + real(p_.dtMin) + ", " + real(p_.dtMax) : ""));
        }
        general();
        size_t k = 0;
        for (const auto& q : p_.motions) {
            const std::string who = set(q.nodes, "MOTION" + std::to_string(++k)), dof = std::to_string(q.dof + 1);
            step_.push_back(std::string("*BOUNDARY, TYPE=") + (q.vad == 0 ? "VELOCITY" : q.vad == 1 ? "ACCELERATION" : "DISPLACEMENT") + amplitude(q.table));
            step_.push_back(who + ", " + dof + ", " + dof + ", " + real(q.size));
        }
        k = 0;
        for (const auto& q : p_.forces) {
            const std::string who = set(q.nodes, "FORCE" + std::to_string(++k));
            step_.push_back("*CLOAD" + amplitude(q.table));
            step_.push_back(who + ", " + std::to_string(q.dof + 1) + ", " + real(q.size));
        }
        for (const auto& q : p_.pressures) {
            step_.push_back("*DSLOAD" + amplitude(q.table));
            if (std::any_of(q.faces.begin(), q.faces.end(), [](const auto& f) { return !f.inward; })) step_.push_back(q.name + ", P, " + real(q.size));
            if (std::any_of(q.faces.begin(), q.faces.end(), [](const auto& f) { return f.inward; })) step_.push_back(q.name + "R, P, " + real(-q.size));
        }
        k = 0;
        for (const auto& q : p_.gravity) {                       // 기준틀의 가속이라 힘은 반대쪽이다(Vol_I 203834)
            const double g = std::sqrt(dot(q.accel, q.accel));
            const std::string who = "GRAV" + std::to_string(++k);
            model_.push_back("*ELSET, ELSET=" + who);
            if (q.whole) for (const auto& n : c.elsets) model_.push_back(n);
            else for (const int p : q.parts) model_.push_back(c.partName(p));
            step_.push_back("*DLOAD" + amplitude(q.table));
            auto toward = [&](size_t i) { return real(q.accel[i] == 0 ? 0 : -q.accel[i] / g); };
            step_.push_back(who + ", GRAV, " + real(g) + ", " + toward(0) + ", " + toward(1) + ", " + toward(2));
        }
        step_.push_back("*END STEP");
    }
};

}  // namespace

std::unique_ptr<LoadWriter> abaqusLoads(const WriterContext& c) { return std::make_unique<AbaqusLoads>(c); }

}  // namespace solver_export
}  // namespace KooRemapper
