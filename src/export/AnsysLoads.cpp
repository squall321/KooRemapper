// ANSYS 대상 — 구속 · 강체 · 구속식 · 묶음 · 접촉은 .cdb 의 덩이로 나눠 주고(요소는 모두 EBLOCK 에 실린다), 시간 표 · 강제 운동 · 힘 · 압력 · 중력 · 초기 속도는 하중 파일의 줄로 낸다
//
// 강체 · 묶음은 내부 다점 구속(CONTA175 KEYOPT(2)=2)이다 — 강체는 파일럿 절점 하나에 그 절점을 모두, 묶음은 우리가 고른 절점만 단다. 출처는 ANSYS 18.2 명령 · 요소 설명서(CR · ER)와
// 2026 R1 접촉 안내서(CTG)다. CONTA175 쪽 설명서는 이 박스에 없어 CONTA174 쪽 표와 CTG 에서 옮겼다. 이 박스에 ANSYS 가 없어 본체로 확인하지 못했다
//
// Workbench 의 External Model 은 Blocked 꼴(.cdb 의 NBLOCK · EBLOCK)만 읽고 표로 준 하중은 가져오지 않는다. 하중은 그래서 Mechanical 의 명령(Commands) 개체에 붙일 파일로 따로 내고,
// 번호가 바뀔 수 있어 모두 컴포넌트 이름으로 건다(2024 R2 도움말 wb2h_ModelLoadapp · ds_import_mesh_dB_load · ds_named_selection_to_ansys_component)
#include "export/ExportLoads.h"

#include <algorithm>
#include <cmath>

namespace KooRemapper {
namespace solver_export {
namespace {

const char* const kAxis[] = {"X", "Y", "Z"};
enum TargetShape { kTria = 6, kQuad = 7, kPilot = 19 };          // EBLOCK 여덟째 칸 — 6 · 7 은 ds_import_mesh_dB_contact(2024 R2), 19(PILO)는 ansys/pymapdl-reader 의 SHAPE_MAP(6 ~ 9 가 앞의 것과 같다)

class AnsysLoads {
public:
    AnsysParts out;

    explicit AnsysLoads(const WriterContext& c)
        : m_(c.m), p_(c.plan), num_(c.num), max_(c.maxNumber), node_{*std::max_element(c.num.node.begin(), c.num.node.end()), 0, {}}, elem_{c.num.nextElem - 1, 0, {}}, type_(c.type), real_(c.real), mat_(c.mat) {
        for (const auto& [name, ids] : c.nsets) names_.emplace(ids, name);
        for (const Vec3& x : p_.added) {
            added_.push_back(fresh(node_, num_.node));
            out.nodes.push_back({added_.back(), x});
        }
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

private:
    const Model& m_;
    const LoadPlan& p_;
    const Numbering& num_;
    const int max_;
    struct Free { long long top; int hole; std::unordered_set<int> used; };     // 쓴 가장 큰 번호 · 상한에 닿은 뒤에는 아래의 빈 번호(used 는 그때 채운다)
    Free node_, elem_;
    int type_, real_, mat_;
    std::vector<int> added_;
    std::map<std::vector<int>, std::string> names_;
    std::map<std::string, int> types_;                             // 종류와 KEYOPT → 번호
    std::map<std::pair<int, double>, std::string> tables_;
    size_t tableCount_ = 0;

    void add(std::string l) { out.loads.push_back(std::move(l)); }
    int no(int key) const { return key < 0 ? added_[static_cast<size_t>(-key - 1)] : num_.nodeOf(m_, key); }
    int fresh(Free& f, const std::vector<int>& taken) const {
        if (f.top < max_) return static_cast<int>(++f.top);
        if (!f.hole) f.used.insert(taken.begin(), taken.end());
        while (f.used.count(++f.hole)) {}
        return f.hole;
    }
    // 절점 묶음의 컴포넌트 이름 — 같은 묶음이 이미 있으면 그 이름이다
    std::string set(const std::vector<int>& nodes, const std::string& name) {
        std::vector<int> ids;
        for (const int n : nodes) ids.push_back(no(n));
        std::sort(ids.begin(), ids.end());
        ids.erase(std::unique(ids.begin(), ids.end()), ids.end());
        const auto it = names_.emplace(ids, name);
        if (it.second) out.comps.push_back({name, true, std::move(ids)});
        return it.first->second;
    }
    // 요소 종류 — KEYOPT 까지 같은 것은 한 번만 정의한다
    int type(int number, const std::vector<std::pair<int, int>>& keys) {
        std::string l = std::to_string(number);
        for (const auto& k : keys) l += "," + std::to_string(k.first) + "=" + std::to_string(k.second);
        const auto it = types_.emplace(l, type_);
        if (it.second) {
            out.types.push_back("ET," + std::to_string(type_) + "," + std::to_string(number));
            for (const auto& k : keys) out.types.push_back("KEYOP," + std::to_string(type_) + "," + std::to_string(k.first) + "," + std::to_string(k.second));
            ++type_;
        }
        return it.first->second;
    }
    void element(int mat, int type, int r, int shape, const std::vector<int>& nodes) {
        AnsysElement e{mat, type, r, shape, fresh(elem_, num_.elem), {}};
        for (const int n : nodes) e.nodes.push_back(no(n));
        out.elements.push_back(std::move(e));
    }
    // 면 요소 — 코너만(접촉 요소의 삼각은 넷째 = 셋째, 표적 요소는 꼴을 여덟째 칸에 적는다)
    void faces(int mat, int type, int r, const std::vector<LoadPlan::Facet>& all, bool target) {
        for (const auto& f : all) {
            std::vector<int> ring;
            facetRing(m_, f, ring);
            const int shape = !target ? 0 : ring.size() == 3 ? kTria : kQuad;
            if (!target && ring.size() == 3) ring.push_back(ring[2]);
            element(mat, type, r, shape, ring);
        }
    }

    // 파일럿 절점 하나에 절점을 단다 — translation 이면 병진만(TARGE170 KEYOPT(4)=111)
    void pilot(const std::string& what, int ref, const std::vector<int>& nodes, bool translation) {
        std::vector<std::pair<int, int>> keys{{2, 1}};
        if (translation) keys.push_back({4, 111});
        const int target = type(170, keys), held = type(175, {{2, 2}, {4, 0}, {12, 5}}), r = real_++;
        out.comments.push_back("real constant set " + std::to_string(r) + " = " + what);
        element(mat_, target, r, kPilot, {ref});
        for (const int n : nodes) element(mat_, held, r, 0, {n});
    }
    void rigid() { for (const auto& r : p_.rigids) pilot("rigid body " + std::to_string(r.id), r.ref, r.nodes, false); }
    void ties() {
        for (const auto& t : p_.ties) {
            if (t.body >= 0) { pilot(t.name, p_.rigids[static_cast<size_t>(t.body)].ref, t.nodes, !t.rotation); continue; }     // 강체 면에 묶인 절점은 그 강체에 단다 — 구속이 사슬이 되지 않는다
            std::vector<std::pair<int, int>> keys;
            if (!t.rotation) keys.push_back({5, 1});
            const int target = type(170, keys), held = type(175, {{2, 2}, {4, 0}, {9, 1}, {12, 5}}), r = real_++;
            out.comments.push_back("real constant set " + std::to_string(r) + " = " + t.name);
            if (t.reach > 0) out.reals.push_back({r, {0, 0, 0, 0, 0, -1.01 * t.reach}});                                // PINB — 음수면 절대 거리다(CTG)
            faces(mat_, target, r, p_.surfaces[static_cast<size_t>(t.master)].faces, true);
            for (const int n : t.nodes) element(mat_, held, r, 0, {n});
        }
    }
    void contacts() {
        int mat = mat_;
        for (const auto& c : p_.contacts) {
            const auto &a = p_.surfaces[static_cast<size_t>(c.a)], &b = p_.surfaces[static_cast<size_t>(c.b)];
            // DC 가 0 이면 늘 FS, 아니면 MU = FD · FACT = FS / FD(CTG 3.9.2 — ANSYS 의 FACT 는 붙어 있을 때의 배율이다). FD 가 0 이면 FACT 를 쓸 수 없어 FS 로 둔다
            const bool decay = c.dc != 0 && c.fd > 0;
            ansysProperty(out.properties, "MU", ++mat, decay ? c.fd : c.fs);
            const int target = type(170, {}), side = a.nodes.empty() ? type(174, {{11, 1}, {12, 0}}) : type(175, {{11, 1}, {12, 0}}), r = real_++;
            out.comments.push_back("real constant set " + std::to_string(r) + " = " + c.name);
            std::vector<double> v{0};                              // 0 은 기본값이다(CTG 실상수 표)
            if (decay) { v.assign(22, 0); v[20] = c.fs / c.fd; v[21] = c.dc; }                                         // 21 FACT · 22 DC
            out.reals.push_back({r, std::move(v)});
            faces(mat, target, r, b.faces, true);
            faces(mat, side, r, a.faces, false);
            for (const int n : a.nodes) element(mat, side, r, 0, {n});
        }
    }
    // 절점마다 한 줄 — CDWRITE 의 꼴이다. FIX_ 컴포넌트는 사람이 찾아보라고 남긴다
    void fixed() {
        std::map<LoadPlan::Dofs, std::vector<int>> by;
        for (const auto& [n, f] : p_.fixed) by[f].push_back(n);
        for (const auto& [f, nodes] : by) {
            std::string digits;
            for (size_t k = 0; k < 6; ++k) if (f[k]) digits += static_cast<char>('1' + k);
            set(nodes, "FIX_" + digits);
            for (const int n : nodes)
                for (size_t k = 0; k < 6; ++k) if (f[k]) out.constraints.push_back("D," + std::to_string(no(n)) + "," + (k < 3 ? "U" : "ROT") + kAxis[k % 3] + ",0,0");
        }
    }
    void equations() {                                             // PR 3.2.3 — 항 수 · 번호 · 상수, 그 뒤 항 둘씩
        int count = 0;
        for (const auto& e : p_.equations) {
            out.constraints.push_back("CE,UNBL,DEFI," + std::to_string(e.size()) + "," + std::to_string(++count) + ",0");
            for (size_t i = 0; i < e.size(); i += 2) {
                std::string l = "CE,UNBL,NODE";
                for (size_t k = i; k < std::min(e.size(), i + 2); ++k) l += "," + std::to_string(no(e[k].node)) + "," + (e[k].dof < 3 ? "U" : "ROT") + kAxis[e[k].dof % 3] + "," + real(e[k].c);
                out.constraints.push_back(std::move(l));
            }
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

    // 압력 — 요소의 면에 바로 건다. SURF154 를 덧대지 않는 까닭은 External Model 이 그 요소를 받지 않아서다(ds_cdb_el_types).
    // 솔리드는 SF — 고른 요소의 면 가운데 절점(중간 절점까지)이 모두 묶음에 든 자유면에 걸린다(CR SF). 요소마다 그런 면이 걸 면 하나뿐이도록 묶음을 나눈다. 양의 압력은 요소를 안으로 민다.
    // 셸은 SFE 의 면 번호로 — 면 1 의 양의 압력은 +N 으로, 면 2 는 −N 으로 민다(ER SHELL181 · 281). 같은 면에 다시 주면 뒤의 것만 남으므로 몫을 더해 한 번만 준다
    void pressures() {
        std::map<LoadPlan::Facet, Parts> shares;
        for (const auto& q : p_.pressures) for (const auto& f : q.faces) shares[f.at].push_back({q.table, f.inward ? -q.size : q.size});
        std::map<std::pair<int, Parts>, std::vector<LoadPlan::Facet>> groups;                    // (셸의 면 번호 · 솔리드는 0, 몫) → 면
        for (const auto& [at, sum] : shares) groups[{m_.elems[at.elem].family != Family::Shell ? 0 : at.face == 0 ? 2 : 1, sum}].push_back(at);
        size_t k = 0;
        for (auto& [key, left] : groups) {
            const std::string value = total(key.second);
            while (!left.empty()) {
                const std::string name = "PRESS" + std::to_string(++k);
                const std::vector<LoadPlan::Facet> now = key.first ? std::exchange(left, {}) : alone(left);
                std::vector<int> ids, nodes;
                for (const auto& f : now) { ids.push_back(num_.elem[f.elem]); faceNodes(m_.elems[f.elem], f.face, nodes); }
                std::sort(ids.begin(), ids.end());
                out.comps.push_back({name + "_E", false, std::move(ids)});
                if (key.first) { add("SFE," + name + "_E," + std::to_string(key.first) + ",PRES,1," + value); continue; }
                const std::string who = set(nodes, name + "_N");
                add("CMSEL,S," + name + "_E");
                add("SF," + who + ",PRES," + value);
                add("ESEL,ALL");
            }
        }
    }
    void faceNodes(const Elem& e, int face, std::vector<int>& to) const {                      // 솔리드 · 두께 셸의 면 — 셸이면 아무것도 더하지 않는다
        const auto& all = shapeFaces(e.shape);
        if (all.empty()) return;
        const auto& ring = all[static_cast<size_t>(face)];
        const int* n = m_.nodesOf(e);
        for (const int k : ring) to.push_back(n[k]);
        const auto& mids = midEdges(e.shape);
        for (size_t k = 0; k < mids.size(); ++k)
            if (std::count(ring.begin(), ring.end(), mids[k].first) && std::count(ring.begin(), ring.end(), mids[k].second)) to.push_back(n[static_cast<size_t>(shapeCorners(e.shape)) + k]);
    }
    // left 에서 SF 한 번으로 꼭 그 면에만 걸리는 묶음을 떼어 낸다 — 한 요소의 여러 면이나 모서리에서 옆 요소의 절점으로 채워지는 면은 다음 묶음으로 미룬다
    std::vector<LoadPlan::Facet> alone(std::vector<LoadPlan::Facet>& left) const {
        std::map<uint32_t, int> pick;                             // 요소 → 걸 면
        for (const auto& f : left) pick.emplace(f.elem, f.face);
        for (;;) {
            std::vector<int> nodes, at;
            for (const auto& [e, f] : pick) faceNodes(m_.elems[e], f, nodes);
            const std::unordered_set<int> in(nodes.begin(), nodes.end());
            std::map<std::vector<int>, int> seen;                  // 면(절점 오름차순) → 고른 요소 가운데 몇이 가졌나
            std::map<uint32_t, std::vector<std::vector<int>>> hit; // 요소 → 절점이 모두 든 면들
            for (const auto& [e, f] : pick)
                for (size_t k = 0; k < shapeFaces(m_.elems[e].shape).size(); ++k) {
                    at.clear();
                    faceNodes(m_.elems[e], static_cast<int>(k), at);
                    if (!std::all_of(at.begin(), at.end(), [&](int n) { return in.count(n) > 0; })) continue;
                    std::sort(at.begin(), at.end());
                    ++seen[at];
                    hit[e].push_back(at);
                }
            std::vector<uint32_t> bad;
            for (const auto& [e, f] : pick) if (hit[e].size() != 1 || seen[hit[e][0]] != 1) bad.push_back(e);
            if (bad.empty()) break;
            if (bad.size() == pick.size()) { pick.erase(std::next(pick.begin()), pick.end()); break; }      // 하나만 남기면 제 면뿐이다
            for (const uint32_t e : bad) pick.erase(e);
        }
        std::vector<LoadPlan::Facet> now, rest;
        for (const auto& f : left) { const auto it = pick.find(f.elem); (it != pick.end() && it->second == f.face ? now : rest).push_back(f); }
        left = std::move(rest);
        return now;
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
        pressures();
        std::array<Parts, 3> axis;
        for (const auto& q : p_.gravity) for (size_t i = 0; i < 3; ++i) if (q.accel[i] != 0) axis[i].push_back({q.table, q.accel[i]});
        if (p_.gravity.empty()) return;                            // ACEL 은 기준틀의 가속이라 LS-DYNA 의 부호 그대로다(CR)
        const std::string value = total(axis[0]) + "," + total(axis[1]) + "," + total(axis[2]);
        if (p_.gravity[0].whole) { add("ACEL," + value); return; }
        std::vector<int> ids;
        for (uint32_t i = 0; i < m_.elems.size(); ++i) if (std::count(p_.gravity[0].parts.begin(), p_.gravity[0].parts.end(), m_.elems[i].pid)) ids.push_back(num_.elem[i]);
        std::sort(ids.begin(), ids.end());
        out.comps.push_back({"BODY_PARTS", false, std::move(ids)});
        add("CMACEL,BODY_PARTS," + value);
    }
};

}  // namespace

AnsysParts ansysLoads(const WriterContext& c) { return AnsysLoads(c).out; }

std::vector<std::string> ansysSettings(const LoadPlan& p) {
    if (!p.step) return {};
    if (p.kind == Analysis::Eigen) return {"ANTYPE,MODAL", "MODOPT,LANB," + std::to_string(p.modes), "MXPAND," + std::to_string(p.modes)};
    const bool dynamic = p.kind == Analysis::Dynamic;
    std::vector<std::string> l{std::string("ANTYPE,") + (dynamic ? "TRANS" : "STATIC"), std::string("NLGEOM,") + (p.linear ? "OFF" : "ON")};
    if (dynamic) l.insert(l.end(), {"TRNOPT,FULL", "TIMINT,ON", "TINTP,," + real(p.beta) + "," + real(p.gamma)});
    l.insert(l.end(), {"KBC,1", "TIME," + real(p.end), std::string("AUTOTS,") + (p.autoStep ? "ON" : "OFF"), "DELTIM," + real(p.dt0) + (p.autoStep ? "," + real(p.dtMin) + "," + real(p.dtMax) : ""), "OUTRES,ALL,ALL"});
    return l;
}

}  // namespace solver_export
}  // namespace KooRemapper
