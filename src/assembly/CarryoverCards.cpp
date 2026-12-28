// 파트 · 파트 세트 · 절점 세트로 파트를 담는 카드의 칸 표 — 까닭은 CarryoverCards.h 머리
#include "assembly/CarryoverCards.h"

#include "commands/kw_util.h"
#include "parser/CardFields.h"
#include "parser/CarryoverPlan.h"
#include "parser/DeckScan.h"
#include "parser/NodeRefs.h"

#include <algorithm>
#include <limits>
#include <sstream>

namespace KooRemapper {
namespace newcontacts {
namespace {

using cards::has;
using cards::starts;
using By = CardRef::By;
using Fields = std::vector<std::string>;

// ── 파트 세트를 쓰는 다른 카드 — 매뉴얼 Vol_I 에서 「part set」 칸이 있는 키워드를 훑은 표(R16) ───────────────
struct SetCell { size_t card, field; bool negative; };   // negative — 음수일 때만 파트 세트 번호다
enum class SetUse { None, Cells, Any };
SetUse partSetCells(const std::string& kwIn, std::vector<SetCell>& cells) {
    const bool title = kwIn.size() > 6 && kwIn.compare(kwIn.size() - 6, 6, "_TITLE") == 0;
    const std::string kw = title ? kwIn.substr(0, kwIn.size() - 6) : kwIn;
    auto is = [&](std::initializer_list<const char*> l) { return std::any_of(l.begin(), l.end(), [&](const char* k) { return kw == k; }); };
    auto pre = [&](std::initializer_list<const char*> l) { return std::any_of(l.begin(), l.end(), [&](const char* k) { return starts(kw, k); }); };
    // 자리를 아는 카드(번호는 카드 · 칸 0-기반)
    if (kw == "*CONTROL_ACCURACY") { cells = {{0, 2, false}}; return SetUse::Cells; }                       // PIDOSU
    if (kw == "*CONTROL_SHELL") { cells = {{2, 0, false}, {2, 0, true}, {2, 1, false}, {3, 2, false}, {3, 5, false}, {4, 1, false}}; return SetUse::Cells; }   // ±PSTUPD SIDT4TU PSNFAIL DRCPSID LISPSID
    if (kw == "*CONTROL_SOLID") { cells = {{0, 4, false}}; return SetUse::Cells; }                          // PSFAIL
    if (kw == "*CONTROL_TIMESTEP") { cells = {{1, 2, true}}; return SetUse::Cells; }   // IMSCL < 0
    if (kw == "*CONTROL_IMPLICIT_GENERAL") { cells = {{0, 4, true}}; return SetUse::Cells; }                // IGS < 0
    if (starts(kw, "*DATABASE_BINARY_")) { cells = {{0, 4, false}, {1, 5, false}}; return SetUse::Cells; }  // PSETID · PSET
    if (kw == "*INITIAL_VELOCITY") { cells = {{0, 3, false}}; return SetUse::Cells; }                       // IRIGID
    // 파트 세트 칸이 없는 카드
    if (is({"*KEYWORD", "*TITLE", "*COMMENT", "*PART", "*DAMPING_GLOBAL", "*DEFINE_CURVE", "*DEFINE_CURVE_SMOOTH", "*DEFINE_CURVE_FUNCTION", "*DEFINE_BOX",
            "*DEFINE_VECTOR", "*DEFINE_TRANSFORMATION", "*DEFINE_FUNCTION", "*CONSTRAINED_RIGID_BODIES", "*LOAD_BODY_X", "*LOAD_BODY_Y", "*LOAD_BODY_Z",
            "*LOAD_BODY_RX", "*LOAD_BODY_RY", "*LOAD_BODY_RZ", "*LOAD_BODY_VECTOR"}))
        return SetUse::None;
    if (noderefs::isNodeLineCard(kw)) return SetUse::None;   // 줄마다 절점 번호인 카드(온도 · 열 하중 · 선형 구속 …) — 파트 세트 칸이 없다
    if (starts(kw, "*BOUNDARY_SPC_SYMMETRY_PLANE")) {   // _SET 이면 둘째 칸이 파트 세트(Vol_I PID/PSID) — 묶음마다 두 줄
        if (kw != "*BOUNDARY_SPC_SYMMETRY_PLANE_SET") return SetUse::None;
        cells = {{0, 1, false}};
        return SetUse::Cells;
    }
    if (pre({"*NODE", "*PARAMETER", "*SECTION_", "*EOS_", "*HOURGLASS", "*DEFINE_TABLE", "*DEFINE_COORDINATE_", "*BOUNDARY_SPC_", "*RIGIDWALL_",
             "*BOUNDARY_PRESCRIBED_MOTION_NODE", "*BOUNDARY_PRESCRIBED_MOTION_SET", "*BOUNDARY_PRESCRIBED_MOTION_RIGID", "*CONSTRAINED_NODAL_RIGID_BODY",
             "*CONSTRAINED_JOINT_", "*CONSTRAINED_SPOTWELD", "*CONSTRAINED_GENERALIZED_WELD", "*CONSTRAINED_EXTRA_NODES_", "*CONSTRAINED_TIED_NODES_FAILURE",
             "*LOAD_NODE_", "*LOAD_SEGMENT", "*LOAD_SHELL_", "*INITIAL_VELOCITY_NODE", "*INITIAL_STRESS_SOLID", "*INITIAL_STRESS_SHELL",
             "*INITIAL_STRESS_BEAM", "*INITIAL_STRESS_TSHELL", "*INITIAL_STRAIN_", "*PART_INERTIA", "*PART_CONTACT", "*PART_COMPOSITE"}))
        return SetUse::None;
    if (starts(kw, "*MAT_")) return starts(kw, "*MAT_ADD_") ? SetUse::Any : SetUse::None;
    if (starts(kw, "*INCLUDE")) return starts(kw, "*INCLUDE_STAMPED") || starts(kw, "*INCLUDE_COMPENSATION") ? SetUse::Any : SetUse::None;
    if (starts(kw, "*ELEMENT_")) return has(kw, "MASS_PART_SET") || has(kw, "BLANKING") || has(kw, "LANCING") ? SetUse::Any : SetUse::None;
    if (starts(kw, "*SET_")) {   // 멤버가 파트 세트인 것(_ADD · _INTERSECT · 가지)과 옵션 줄(_GENERAL) — 목록 · 범위의 멤버는 파트 번호다
        if (starts(kw, "*SET_PART")) return has(kw, "_ADD") || has(kw, "_INTERSECT") || has(kw, "_TREE") || has(kw, "_GENERAL") ? SetUse::Any : SetUse::None;
        return has(kw, "_GENERAL") || starts(kw, "*SET_2D") ? SetUse::Any : SetUse::None;
    }
    if (starts(kw, "*DATABASE_"))
        return pre({"*DATABASE_CROSS_SECTION", "*DATABASE_EXTENT_SSSTAT", "*DATABASE_FREQUENCY", "*DATABASE_FSI", "*DATABASE_ISPHHTC", "*DATABASE_RECOVER_NODE",
                    "*DATABASE_PROFILE"}) ? SetUse::Any : SetUse::None;
    if (starts(kw, "*CONTROL_"))
        return pre({"*CONTROL_ADAPTIVE", "*CONTROL_AIRBAG", "*CONTROL_CHECK_SHELL", "*CONTROL_COARSEN", "*CONTROL_DYNAMIC_RELAXATION",
                    "*CONTROL_EXPLICIT_THERMAL", "*CONTROL_FORMING", "*CONTROL_IMPLICIT_DYNAMICS", "*CONTROL_IMPLICIT_ROTATIONAL", "*CONTROL_IMPLICIT_STATIC",
                    "*CONTROL_MPP_DECOMPOSITION", "*CONTROL_REFINE", "*CONTROL_SEGMENTS", "*CONTROL_STAGED", "*CONTROL_SUBCYCLE", "*CONTROL_2D"})
                   ? SetUse::Any : SetUse::None;
    return SetUse::Any;
}


bool parseInt(const std::string& s, long long& v) {
    long long x = 0;
    if (!carryover::integralField(s, x)) return false;
    v = x;
    return x != 0;
}

// 자리를 아는 카드의 카드 묶음 길이 — 묶음이 되풀이되는 것만(0 이면 한 묶음)
size_t cellCycle(const std::string& kw) { return starts(kw, "*BOUNDARY_SPC_SYMMETRY_PLANE") ? 2 : 0; }

bool noted(const std::set<int>& sids, long long v, int& sid) {
    if (v < 0) v = -v;
    if (v > std::numeric_limits<int>::max() || !sids.count(static_cast<int>(v))) return false;
    sid = static_cast<int>(v);
    return true;
}

// 자리를 아는 칸(Cells)마다 fn(값)
void eachCell(const std::vector<std::string>& L, const cardcut::Block& b, const std::vector<SetCell>& cells, int width, const std::function<void(const std::string&, bool)>& fn) {
    const size_t cyc = cellCycle(b.kw);
    for (size_t k = 0; k < b.data.size(); ++k) {
        const auto f = kw_tok10(L[b.data[k]], width);
        for (const auto& c : cells)
            if (c.card == (cyc ? k % cyc : k) && c.field < f.size()) fn(f[c.field], c.negative);
    }
}

}  // namespace

// Card 1 이 SURFA SURFB SURFATYP SURFBTYP 꼴이 아닌 접촉(Vol_I 접촉 장의 따로 선 키워드 — 이월 적용의 참조 덮음 표와 같은 목록 + FEM_PERI — 줄마다
// CID MSID SSID FT FC 라 둘째 줄이 Card 1 로 읽힌다 · 매뉴얼에 없고 말뭉치에 있다)
bool otherContactLayout(const std::string& type) {
    for (const char* t : {"ENTITY", "GEBOD", "1D", "2D", "RIGID_SURFACE", "AUTO_MOVE", "COUPLING", "ADD_WEAR", "EXCLUDE_INTERACTION", "INTERIOR", "SPG",
                          "GUIDED_CABLE", "FEM_PERI"})
        if (starts(type, t)) return true;
    return false;
}

void looseNumbers(const std::string& line, int width, const std::function<void(long long)>& fn) {
    long long v = 0;
    for (const auto& t : kw_tok10(line, width == 20 ? 20 : 10)) if (parseInt(t, v)) fn(v);
    for (const auto& t : kw_tok10(line, 8)) if (parseInt(t, v)) fn(v);
    std::istringstream is(line);
    for (std::string t; is >> t;) if (parseInt(t, v)) fn(v);
}

void partSetNumbers(const std::vector<std::string>& L, const cardcut::Block& b, int deckFw, const std::set<int>& sids, const std::function<void(int)>& fn) {
    std::vector<SetCell> cells;
    if (starts(b.kw, "*CONTACT_") || partSetCells(b.kw, cells) != SetUse::Any) return;
    std::set<int> seen;
    for (size_t j : b.data)
        looseNumbers(L[j], keywordFieldWidth(L[b.kwLine], deckFw), [&](long long v) {
            int sid = 0;
            if (noted(sids, v, sid)) seen.insert(sid);
        });
    for (int s : seen) fn(s);
}

std::map<int, std::string> otherSetUsers(const std::vector<std::string>& L, int deckFw, const std::set<int>& sids) {
    std::map<int, std::string> out;
    for (const auto& b : cardcut::blocks(L)) {
        if (out.size() == sids.size()) break;
        if (starts(b.kw, "*CONTACT_") && !otherContactLayout(b.kw.substr(9))) continue;   // 접촉은 부르는 쪽이 Card 1 로 본다
        std::vector<SetCell> cells;
        const SetUse use = partSetCells(b.kw, cells);
        if (use == SetUse::None) continue;
        const int w = keywordFieldWidth(L[b.kwLine], deckFw);
        auto note = [&](long long v) {
            int sid = 0;
            if (noted(sids, v, sid)) out.emplace(sid, b.kw);
        };
        if (use == SetUse::Any) {
            for (size_t j : b.data) {
                if (L[j].find('&') != std::string::npos) for (int s : sids) out.emplace(s, b.kw);   // 매개변수 — 어느 세트인지 모르니 쓴다고 본다
                looseNumbers(L[j], w, note);
            }
            continue;
        }
        eachCell(L, b, cells, w == 20 ? 20 : 10, [&](const std::string& t, bool negative) {
            long long v = 0;
            if (t.find('&') != std::string::npos) for (int s : sids) out.emplace(s, b.kw);
            else if (parseInt(t, v) && (v < 0) == negative) note(v);
        });
    }
    return out;
}

bool isInitialVelocity(const std::string& kw) { return starts(kw, "*INITIAL_VELOCITY") || kw == "*PART_INERTIA"; }

bool cardRefs(const std::vector<std::string>& L, const cardcut::Block& b, int deckFw, const std::function<void(const CardRef&)>& fn) {
    std::string kw = b.kw;
    auto drop = [&](const std::string& tail) {
        const bool end = kw.size() > tail.size() && kw.compare(kw.size() - tail.size(), tail.size(), tail) == 0;
        if (end) kw.resize(kw.size() - tail.size());
        return end;
    };
    drop("_TITLE");
    const size_t idCard = drop("_ID") ? 1 : 0;   // 묶음마다 ID 카드 한 장이 앞선다
    const int w = keywordFieldWidth(L[b.kwLine], deckFw);
    auto row = [&](size_t k, int width = 10) { return k < b.data.size() ? kw_tok10(L[b.data[k]], w == 20 ? 20 : width) : Fields(); };
    auto num = [](const Fields& f, size_t i, long long& v) {   // 빈 칸은 0 · 못 읽는 글자(매개변수 · 실수)는 false
        v = 0;
        return i >= f.size() || f[i].empty() || carryover::integralField(f[i], v);
    };
    size_t at = 0;   // 지금 읽는 묶음의 첫 줄
    // 칸 하나 → 부름. zeroAll — 0(빈 칸)이 「모두」 인 칸
    auto ref = [&](const Fields& f, size_t i, By by, bool zeroAll, long long box = 0, bool except = false, bool still = false) {
        CardRef r;
        r.box = box;
        r.except = except;
        r.card = at;
        r.field = i;
        r.still = still;
        if (num(f, i, r.id)) {
            if (r.id == 0 && !zeroAll) return;
            r.by = r.id == 0 ? By::All : by;
            r.id = std::llabs(r.id);
        }
        fn(r);
    };
    // 절점 세트 셋(NSID 0 = 모든 절점 · NSIDEX 빼는 절점 · BOXID)
    auto nodeSets = [&](const Fields& f) {
        long long box = 0;
        if (!num(f, 2, box)) box = -1;   // 상자 번호를 못 읽어도 상자가 있다
        ref(f, 0, By::NodeSet, true, box);
        ref(f, 1, By::NodeSet, false, 0, true);
    };
    const size_t n = b.data.size();
    auto each = [&](size_t step, const std::function<void(const Fields&)>& f) {   // 길이가 같은 묶음
        for (size_t k = 0; k < n; k += idCard + step) f(row(at = k + idCard));
    };

    if (kw == "*INITIAL_VELOCITY") {
        for (size_t k = 0; k < n;) {
            const Fields f = row(at = k);
            nodeSets(f);
            long long ex = 0;
            k += !num(f, 1, ex) || ex > 0 ? 3 : 2;   // 빼는 세트가 있으면 그 절점의 속도 카드가 잇는다
        }
    } else if (kw == "*INITIAL_VELOCITY_GENERATION") {   // STYP 1 파트 세트 · 2 파트 · 3 절점 세트 · ID 0 = 모두
        each(2, [&](const Fields& f) {
            long long styp = 0;
            num(f, 1, styp);
            ref(f, 0, styp == 1 ? By::PartSet : styp == 2 ? By::Part : styp == 3 ? By::NodeSet : By::Unread, true);
        });
    } else if (kw == "*INITIAL_VELOCITY_NODE") {
        each(1, [&](const Fields& f) { ref(f, 0, By::Node, false); });
    } else if (kw == "*INITIAL_VELOCITY_RIGID_BODY" || kw == "*LOAD_RIGID_BODY") {
        each(1, [&](const Fields& f) { ref(f, 0, By::Part, false); });
    } else if (kw == "*PART_INERTIA") {   // 제목 · PID · XC YC ZC TM IRCS · IXX … · VTX VTY VTZ VRX VRY VRZ · (IRCS 1)
        for (size_t k = 0; k + 1 < n;) {
            long long ircs = 0;
            num(row(k + 2), 4, ircs);
            const Fields v = row(k + 4);
            bool still = true;
            for (size_t i = 0; i < v.size() && i < 6; ++i) {
                double x = 0;
                still = still && (v[i].empty() || (carryover::realField(v[i], x) && x == 0));
            }
            at = k;
            ref(row(k + 1), 0, By::Part, false, 0, false, still);
            k += ircs == 1 ? 6 : 5;
        }
    } else if (kw == "*INITIAL_TEMPERATURE_SET") {
        each(1, [&](const Fields& f) { ref(f, 0, By::NodeSet, true); });
    } else if (kw == "*BOUNDARY_TEMPERATURE_SET" || kw == "*BOUNDARY_SPC_SET" || kw == "*LOAD_NODE_SET") {
        each(1, [&](const Fields& f) { ref(f, 0, By::NodeSet, false); });
    } else if (kw == "*BOUNDARY_SPC_SET_BIRTH_DEATH" || kw == "*LOAD_NODE_SET_ONCE" || kw == "*LOAD_BODY_GENERALIZED_SET_NODE") {
        each(2, [&](const Fields& f) { ref(f, 0, By::NodeSet, false); });
    } else if (kw == "*LOAD_THERMAL_CONSTANT" || kw == "*LOAD_THERMAL_VARIABLE") {
        each(2, nodeSets);
    } else if (starts(kw, "*BOUNDARY_PRESCRIBED_MOTION_SET") || starts(kw, "*BOUNDARY_PRESCRIBED_MOTION_RIGID")) {
        const bool rigid = starts(kw, "*BOUNDARY_PRESCRIBED_MOTION_RIGID");
        if (!rigid && kw != "*BOUNDARY_PRESCRIBED_MOTION_SET") return false;   // _SET_BOX · _SET_SEGMENT … 는 카드 꼴이 다르다
        for (size_t k = 0; k < n;) {
            const Fields f = row(at = k + idCard);
            ref(f, 0, rigid ? By::Part : By::NodeSet, false);
            long long dof = 0, vad = 0;
            num(f, 1, dof);
            num(f, 2, vad);
            k += idCard + ((std::llabs(dof) >= 9 && std::llabs(dof) <= 11) || vad == 4 ? 2 : 1);
        }
    } else if (starts(kw, "*BOUNDARY_SPC_SYMMETRY_PLANE")) {
        each(2, [&](const Fields& f) { ref(f, 1, kw == "*BOUNDARY_SPC_SYMMETRY_PLANE" ? By::Part : By::PartSet, false); });
    } else if (starts(kw, "*RIGIDWALL_PLANAR")) {   // 옵션의 차례는 뜻이 없다(_ID 가 가운데 올 수 있다)
        const size_t id = idCard || has(kw, "_ID") ? 1 : 0;
        const size_t len = id + 2 + (has(kw, "_ORTHO") ? 2 : 0) + (has(kw, "_FINITE") ? 1 : 0) + (has(kw, "_MOVING") ? 1 : 0) + (has(kw, "_FORCES") ? 1 : 0);
        for (size_t k = 0; k < n; k += len) nodeSets(row(k + id));
    } else if (starts(kw, "*RIGIDWALL_GEOMETRIC_")) {   // CYLINDER 는 NSEGS 줄 · DISPLAY 는 있어도 없어도 되는 줄이라 첫 묶음만 센다
        const size_t id = idCard || has(kw, "_ID") ? 1 : 0;
        const bool one = has(kw, "_CYLINDER") || has(kw, "_DISPLAY") || has(kw, "_DEFORM");
        for (size_t k = 0; k < n; k += one ? n : id + 3 + (has(kw, "_MOTION") ? 1 : 0)) nodeSets(row(k + id));
    } else if (kw == "*LOAD_BODY_PARTS") {
        each(1, [&](const Fields& f) { ref(f, 0, By::PartSet, false); });
    } else if (kw == "*LOAD_BODY_GENERALIZED_SET_PART") {
        each(2, [&](const Fields& f) { ref(f, 0, By::PartSet, false); });
    } else if (kw == "*LOAD_GRAVITY_PART" || kw == "*DAMPING_PART_STIFFNESS" || kw == "*DAMPING_PART_STRUCTURAL") {
        each(1, [&](const Fields& f) { ref(f, 0, By::Part, false); });
    } else if (kw == "*LOAD_GRAVITY_PART_SET" || kw == "*DAMPING_PART_STIFFNESS_SET" || kw == "*DAMPING_PART_STRUCTURAL_SET") {
        each(1, [&](const Fields& f) { ref(f, 0, By::PartSet, false); });
    } else if (kw == "*DAMPING_PART_MASS" || kw == "*DAMPING_PART_MASS_SET") {   // FLAG 1 이면 배율 카드가 잇는다
        for (size_t k = 0; k < n;) {
            const Fields f = row(at = k);
            ref(f, 0, kw == "*DAMPING_PART_MASS" ? By::Part : By::PartSet, false);
            long long flag = 0;
            num(f, 3, flag);
            k += flag == 1 ? 2 : 1;
        }
    } else if (kw == "*DAMPING_FREQUENCY_RANGE" || kw == "*DAMPING_FREQUENCY_RANGE_DEFORM") {   // PSID 0 = 모든 파트 · ICARD2 1 이면 한 줄 더(_DEFORM)
        for (size_t k = 0; k < n;) {
            const Fields f = row(k);
            ref(f, 3, By::PartSet, true);
            long long more = 0;
            num(f, 7, more);                             // CDAMP FLOW FHIGH PSID (빈 칸) PIDREL IFLG ICARD2
            k += more == 1 && has(kw, "_DEFORM") ? 2 : 1;
        }
    } else if (kw == "*DAMPING_RELATIVE") {
        each(1, [&](const Fields& f) { ref(f, 3, By::PartSet, false); });
    } else if (kw == "*DEFORMABLE_TO_RIGID") {
        each(1, [&](const Fields& f) { ref(f, 0, f.size() > 2 && f[2] == "PSET" ? By::PartSet : By::Part, false); });
    } else if (kw == "*ELEMENT_MASS_PART" || kw == "*ELEMENT_MASS_PART_SET") {   // 정수 칸 여덟 글자(요소 카드 꼴)
        for (size_t k = 0; k < n; ++k) ref(row(at = k, w), 0, kw == "*ELEMENT_MASS_PART" ? By::Part : By::PartSet, false);
    } else if (starts(kw, "*CONTROL_")) {
        std::vector<SetCell> cells;
        if (partSetCells(kw, cells) != SetUse::Cells) return false;
        eachCell(L, b, cells, w == 20 ? 20 : 10, [&](const std::string& t, bool negative) {
            CardRef r;
            r.by = By::PartSet;
            if (!t.empty() && !carryover::integralField(t, r.id)) return;   // 이 칸들은 대개 세트가 아닌 값(실수 배율 · 깃발)이다
            if (r.id == 0 || (r.id < 0) != negative) return;
            r.id = std::llabs(r.id);
            fn(r);
        });
    } else {
        return false;
    }
    return true;
}

}  // namespace newcontacts
}  // namespace KooRemapper
