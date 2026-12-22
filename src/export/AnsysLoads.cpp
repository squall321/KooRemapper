// ANSYS 대상 — 구속 · 강체 · 구속식 · 묶음 · 접촉 · 시간 표 · 초기 속도 · 하중(/PREP7)과 해석 설정(/SOLU)을 .cdb 글로 쓴다
//
// 강체 · 묶음은 내부 다점 구속(CONTA175 KEYOPT(2)=2)이다 — 강체는 파일럿 절점 하나에 그 절점을 모두, 묶음은 우리가 고른 절점만 단다. 출처는 ANSYS 18.2 명령 · 요소 설명서(CR · ER)와
// 2026 R1 접촉 안내서(CTG)다. CONTA175 쪽 설명서는 이 박스에 없어 CONTA174 쪽 표와 CTG 에서 옮겼다. 이 박스에 ANSYS 가 없어 본체로 확인하지 못했다
#include "export/ExportLoads.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <sstream>

namespace KooRemapper {
namespace solver_export {

// 이어진 구간은 「처음 · -마지막」 으로 적는다
void ansysComponent(std::ostream& o, const std::string& name, bool nodes, const std::vector<int>& ids) {
    char b[64];
    std::vector<int> items;
    for (size_t i = 0; i < ids.size();) {
        size_t j = i;
        while (j + 1 < ids.size() && ids[j + 1] == ids[j] + 1) ++j;
        items.push_back(ids[i]);
        if (j == i + 1) items.push_back(ids[j]);
        else if (j > i) items.push_back(-ids[j]);
        i = j + 1;
    }
    std::snprintf(b, sizeof(b), "%zu", items.size());
    o << "CMBLOCK," << name << ',' << (nodes ? "NODE" : "ELEM") << ',' << b << "\n(8i10)\n";
    for (size_t i = 0; i < items.size(); ++i) {
        std::snprintf(b, sizeof(b), "%10d", items[i]);
        o << b << (i % 8 == 7 || i + 1 == items.size() ? "\n" : "");
    }
}

namespace {

const char* const kAxis[] = {"X", "Y", "Z"};

class AnsysLoads : public LoadWriter {
public:
    explicit AnsysLoads(const WriterContext& c)
        : m_(c.m), p_(c.plan), num_(c.num), first_(*std::max_element(c.num.node.begin(), c.num.node.end())), type_(c.type), real_(c.real), mat_(c.mat), elem_(c.num.nextElem) {
        for (const auto& [name, ids] : c.nsets) names_.emplace(ids, name);
        for (size_t i = 0; i < p_.added.size(); ++i) add("N," + std::to_string(no(-static_cast<int>(i) - 1)) + "," + real(p_.added[i][0]) + "," + real(p_.added[i][1]) + "," + real(p_.added[i][2]));
        rigid();
        ties();
        contacts();
        fixed();
        equations();
        size_t k = 0;
        for (const auto& [v, nodes] : p_.velocity) {
            const std::string who = set(nodes, "V0_" + std::to_string(++k));
            for (size_t i = 0; i < 6; ++i) if (v[i] != 0) add("IC," + who + "," + (i < 3 ? "VEL" : "OMG") + kAxis[i % 3] + "," + real(v[i]));
        }
        loads();
    }
    void model(std::ostream& o) const override { for (const auto& l : out_) o << l << '\n'; }
    void step(std::ostream& o) const override {
        if (!p_.step) return;
        const bool eigen = p_.kind == Analysis::Eigen, dynamic = p_.kind == Analysis::Dynamic;
        o << "/SOLU\nANTYPE," << (eigen ? "MODAL" : dynamic ? "TRANS" : "STATIC") << '\n';
        if (eigen) o << "MODOPT,LANB," << p_.modes << "\nMXPAND," << p_.modes << '\n';
        else {
            o << "NLGEOM," << (p_.linear ? "OFF" : "ON") << '\n';
            if (dynamic) o << "TRNOPT,FULL\nTIMINT,ON\nTINTP,," << real(p_.beta) << ',' << real(p_.gamma) << '\n';
            o << "KBC,1\nTIME," << real(p_.end) << "\nAUTOTS," << (p_.autoStep ? "ON" : "OFF") << "\nDELTIM," << real(p_.dt0) << (p_.autoStep ? "," + real(p_.dtMin) + "," + real(p_.dtMax) : "") << "\nOUTRES,ALL,ALL\n";
        }
        o << "FINISH\n";
    }

private:
    const Model& m_;
    const LoadPlan& p_;
    const Numbering& num_;
    int first_, type_, real_, mat_;
    long long elem_;
    std::map<std::vector<int>, std::string> names_;
    std::map<std::string, int> types_;                             // ET 줄 → 번호
    std::map<std::pair<int, double>, std::string> tables_;
    size_t tableCount_ = 0;
    std::vector<std::string> out_;

    void add(std::string l) { out_.push_back(std::move(l)); }
    int no(int key) const { return key < 0 ? first_ - key : num_.nodeOf(m_, key); }
    void block(const std::string& name, bool nodes, const std::vector<int>& ids) {
        std::ostringstream o;
        ansysComponent(o, name, nodes, ids);
        std::string s = o.str();
        s.pop_back();                                             // 줄바꿈은 model() 이 붙인다
        add(std::move(s));
    }
    std::string set(const std::vector<int>& nodes, const std::string& name) {
        std::vector<int> ids;
        for (const int n : nodes) ids.push_back(no(n));
        std::sort(ids.begin(), ids.end());
        ids.erase(std::unique(ids.begin(), ids.end()), ids.end());
        if (ids.size() == 1) return std::to_string(ids[0]);
        const auto it = names_.emplace(ids, name);
        if (it.second) block(name, true, ids);
        return it.first->second;
    }
    // 요소 종류 — KEYOPT 까지 같은 것은 한 번만 정의한다
    int type(int number, const std::vector<std::pair<int, int>>& keys) {
        std::string l = std::to_string(number);
        for (const auto& k : keys) l += "," + std::to_string(k.first) + "=" + std::to_string(k.second);
        const auto it = types_.emplace(l, type_);
        if (it.second) {
            add("ET," + std::to_string(type_) + "," + std::to_string(number));
            for (const auto& k : keys) add("KEYOPT," + std::to_string(type_) + "," + std::to_string(k.first) + "," + std::to_string(k.second));
            ++type_;
        }
        return it.first->second;
    }
    void use(int t, int r, int mat) { add("TYPE," + std::to_string(t)); add("REAL," + std::to_string(r)); add("MAT," + std::to_string(mat)); }
    int element(const std::vector<int>& nodes) {
        std::string l = "EN," + std::to_string(elem_);
        for (const int n : nodes) l += "," + std::to_string(no(n));
        add(std::move(l));
        return static_cast<int>(elem_++);
    }
    // 면 요소 — 코너만(삼각은 넷째 = 셋째). target 이면 TSHAP 으로 꼴을 먼저 말한다(CR EN · ER TARGE170)
    void faces(const std::vector<LoadPlan::Facet>& all, bool target) {
        std::string shape;
        for (const auto& f : all) {
            std::vector<int> ring;
            facetRing(m_, f, ring);
            if (target) {
                const std::string s = ring.size() == 3 ? "TRIA" : "QUAD";
                if (s != shape) add("TSHAP," + s);
                shape = s;
            } else if (ring.size() == 3) ring.push_back(ring[2]);
            element(ring);
        }
    }

    // 파일럿 절점 하나에 절점을 단다 — translation 이면 병진만(TARGE170 KEYOPT(4)=111)
    void pilot(int ref, const std::vector<int>& nodes, bool translation) {
        std::vector<std::pair<int, int>> keys{{2, 1}};
        if (translation) keys.push_back({4, 111});
        const int target = type(170, keys), held = type(175, {{2, 2}, {4, 0}, {12, 5}}), r = real_++;
        use(target, r, mat_);
        add("TSHAP,PILO");
        element({ref});
        use(held, r, mat_);
        for (const int n : nodes) element({n});
    }
    void rigid() { for (const auto& r : p_.rigids) { add("! rigid body " + std::to_string(r.id)); pilot(r.ref, r.nodes, false); } }
    void ties() {
        for (const auto& t : p_.ties) {
            add("! " + t.name);
            if (t.body >= 0) { pilot(p_.rigids[static_cast<size_t>(t.body)].ref, t.nodes, !t.rotation); continue; }     // 강체 면에 묶인 절점은 그 강체에 단다 — 구속이 사슬이 되지 않는다
            std::vector<std::pair<int, int>> keys;
            if (!t.rotation) keys.push_back({5, 1});
            const int target = type(170, keys), held = type(175, {{2, 2}, {4, 0}, {9, 1}, {12, 5}}), r = real_++;
            if (t.reach > 0) add("R," + std::to_string(r) + ",,,,,," + real(-1.01 * t.reach));                         // PINB — 음수면 절대 거리다(CTG)
            use(target, r, mat_);
            faces(p_.surfaces[static_cast<size_t>(t.master)].faces, true);
            use(held, r, mat_);
            for (const int n : t.nodes) element({n});
        }
    }
    void contacts() {
        int mat = mat_;
        for (const auto& c : p_.contacts) {
            const auto &a = p_.surfaces[static_cast<size_t>(c.a)], &b = p_.surfaces[static_cast<size_t>(c.b)];
            add("! " + c.name);
            // DC 가 0 이면 늘 FS, 아니면 MU = FD · FACT = FS / FD(CTG 3.9.2 — ANSYS 의 FACT 는 붙어 있을 때의 배율이다). FD 가 0 이면 FACT 를 쓸 수 없어 FS 로 둔다
            const bool decay = c.dc != 0 && c.fd > 0;
            add("MP,MU," + std::to_string(++mat) + "," + real(decay ? c.fd : c.fs));
            const int target = type(170, {}), side = a.nodes.empty() ? type(174, {{11, 1}, {12, 0}}) : type(175, {{11, 1}, {12, 0}}), r = real_++;
            add("R," + std::to_string(r));
            if (decay) add("RMODIF," + std::to_string(r) + ",21," + real(c.fs / c.fd) + "," + real(c.dc));
            use(target, r, mat);
            faces(b.faces, true);
            use(side, r, mat);
            faces(a.faces, false);
            for (const int n : a.nodes) element({n});
        }
    }
    void fixed() {
        std::map<LoadPlan::Dofs, std::vector<int>> by;
        for (const auto& [n, f] : p_.fixed) by[f].push_back(n);
        for (const auto& [f, nodes] : by) {
            std::string digits, first, more;
            for (size_t k = 0; k < 6; ++k) {
                if (!f[k]) continue;
                digits += static_cast<char>('1' + k);
                const std::string lab = std::string(k < 3 ? "U" : "ROT") + kAxis[k % 3];
                if (first.empty()) first = lab; else more += "," + lab;
            }
            const std::string who = set(nodes, "FIX_" + digits);
            add("D," + who + "," + first + ",0" + (more.empty() ? "" : ",,,") + more);                                // Lab2 ~ Lab6 은 값 뒤 셋째 칸부터다
        }
    }
    void equations() {
        for (const auto& e : p_.equations)
            for (size_t i = 0; i < e.size(); i += 3) {
                std::string l = i ? "CE,HIGH,0" : "CE,NEXT,0";
                for (size_t k = i; k < std::min(e.size(), i + 3); ++k) l += "," + std::to_string(no(e[k].node)) + "," + (e[k].dof < 3 ? "U" : "ROT") + kAxis[e[k].dof % 3] + "," + real(e[k].c);
                add(std::move(l));
            }
    }

    std::string define(const Points& p, const std::string& what) {
        const std::string name = "TAB" + std::to_string(++tableCount_);
        add("! " + name + " = " + what);
        add("*DIM," + name + ",TABLE," + std::to_string(p.size()) + ",1,1,TIME");
        for (const int col : {0, 1})
            for (size_t i = 0; i < p.size(); i += 10) {            // *SET 은 한 줄에 값 열 개다
                std::string l = "*SET," + name + "(" + std::to_string(i + 1) + "," + std::to_string(col) + ")";
                for (size_t k = i; k < std::min(p.size(), i + 10); ++k) l += "," + real(col ? p[k].second : p[k].first);
                add(std::move(l));
            }
        return "%" + name + "%";
    }
    std::string table(int t, double size) {                       // 표에 배율을 먹인다 — 표 이름에는 곱을 붙일 수 없다
        const auto it = tables_.find({t, size});
        if (it != tables_.end()) return it->second;
        const auto& src = p_.tables[static_cast<size_t>(t)];
        Points p = src.p;
        for (auto& q : p) q.second = q.second * size + 0.0;       // -0 을 0 으로
        return tables_[{t, size}] = define(p, src.name + " x " + real(size));
    }
    using Parts = std::vector<std::pair<int, double>>;            // (표, 배율)들
    // 같은 방향의 표 여럿을 하나로 더한다(ACEL 은 한 번만 준다 · F 는 뒤의 것이 앞의 것을 갈음한다)
    std::string total(const Parts& all) {
        std::map<int, double> by;                                 // 같은 표는 배율만 더한다
        for (const auto& q : all) by[q.first] += q.second;
        const Parts parts(by.begin(), by.end());
        if (parts.empty()) return "0";
        if (parts.size() == 1) return table(parts[0].first, parts[0].second);
        std::set<double> times;
        for (const auto& q : parts) for (const auto& x : p_.tables[static_cast<size_t>(q.first)].p) times.insert(x.first);
        Points sum;
        for (const double t : times) {
            double v = 0;
            for (const auto& q : parts) {
                const Points& p = p_.tables[static_cast<size_t>(q.first)].p;
                const auto hi = std::lower_bound(p.begin(), p.end(), t, [](const auto& a, double b) { return a.first < b; });
                if (hi == p.end()) continue;
                const double y = hi == p.begin() ? hi->second : (hi - 1)->second + (hi->second - (hi - 1)->second) * (t - (hi - 1)->first) / (hi->first - (hi - 1)->first);
                v += q.second * y;
            }
            sum.push_back({t, v});
        }
        return define(sum, "sum of loads");
    }

    void loads() {
        size_t k = 0;
        for (const auto& q : p_.motions) {
            const char* head = q.dof < 3 ? (q.vad == 0 ? "VEL" : q.vad == 1 ? "ACC" : "U") : (q.vad == 0 ? "OMG" : q.vad == 1 ? "DMG" : "ROT");
            const std::string value = table(q.table, q.size), who = set(q.nodes, "MOTION" + std::to_string(++k));
            add("D," + who + "," + head + kAxis[q.dof % 3] + "," + value);
        }
        // F 는 같은 절점 · 방향에 다시 주면 뒤의 것만 남고(CR FCUM — 기본 REPL) 표로 준 것은 더하게 할 수도 없다(「does not work for tabular boundary conditions」) — 몫을 더해 한 번만 준다
        std::map<std::pair<int, int>, Parts> shares;               // (절점, 방향) → 몫
        for (const auto& q : p_.forces) for (const int n : std::set<int>(q.nodes.begin(), q.nodes.end())) shares[{n, q.dof}].push_back({q.table, q.size});
        std::map<std::pair<int, Parts>, std::vector<int>> groups;  // (방향, 몫) → 절점
        for (const auto& [at, sum] : shares) groups[{at.second, sum}].push_back(at.first);
        k = 0;
        for (const auto& [key, nodes] : groups) {
            const std::string value = total(key.second), who = set(nodes, "FORCE" + std::to_string(++k));
            add("F," + who + "," + (key.first < 3 ? "F" : "M") + kAxis[key.first % 3] + "," + value);
        }
        for (const auto& q : p_.pressures) {                       // SURF154 의 양의 압력은 요소 법선의 반대쪽이다(ER) — 덱 세그먼트의 감김 그대로 적는다
            const std::string value = table(q.table, q.size);
            use(type(154, {{4, 1}}), 1, mat_);
            std::vector<int> ids;
            for (const auto& f : q.faces) ids.push_back(element({f.ring[0], f.ring[1], f.ring[2], f.ring[3]}));
            block(q.name, false, ids);
            add("SFE," + q.name + ",1,PRES,1," + value);
        }
        std::array<Parts, 3> axis;
        for (const auto& q : p_.gravity) for (size_t i = 0; i < 3; ++i) if (q.accel[i] != 0) axis[i].push_back({q.table, q.accel[i]});
        if (p_.gravity.empty()) return;                            // ACEL 은 기준틀의 가속이라 LS-DYNA 의 부호 그대로다(CR)
        const std::string value = total(axis[0]) + "," + total(axis[1]) + "," + total(axis[2]);
        if (p_.gravity[0].whole) { add("ACEL," + value); return; }
        std::vector<int> ids;
        for (uint32_t i = 0; i < m_.elems.size(); ++i) if (std::count(p_.gravity[0].parts.begin(), p_.gravity[0].parts.end(), m_.elems[i].pid)) ids.push_back(num_.elem[i]);
        std::sort(ids.begin(), ids.end());
        block("BODY_PARTS", false, ids);
        add("CMACEL,BODY_PARTS," + value);
    }
};

}  // namespace

std::unique_ptr<LoadWriter> ansysLoads(const WriterContext& c) { return std::make_unique<AnsysLoads>(c); }

}  // namespace solver_export
}  // namespace KooRemapper
