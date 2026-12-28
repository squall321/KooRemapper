// 파트 번호를 적는 카드의 칸 표 — 첫 줄만 보던 훑기가 쌓인 둘째 줄의 비운 파트를 놓쳤다(2026-12-25 검토)
#include "assembly/PartRefCards.h"

#include "assembly/CarryoverCards.h"     // 초기 속도 · 하중 · 감쇠 · 강제 운동의 칸 표
#include "parser/CardFields.h"
#include "parser/CarryoverPlan.h"       // integralField
#include "parser/ElementCardLayout.h"    // keywordFieldWidth

#include <algorithm>
#include <cstdlib>
#include <iterator>
#include <sstream>

namespace KooRemapper {
namespace partrefs {

namespace {

bool starts(const std::string& s, const char* p) { return s.rfind(p, 0) == 0; }

// 번호 · 갈래 칸 — 실수 꼴로 적은 정수(`40.0` · `4.0e1`)도 그 정수다(정본 `integralField`). 읽지 못하면 0
int intCell(const std::vector<std::string>& f, size_t i) {
    long long v = 0;
    return i < f.size() && carryover::integralField(f[i], v) && v >= -2147483647LL && v <= 2147483647LL ? static_cast<int>(v) : 0;
}

// *PART_MOVE 의 칸 — PID · XMOV YMOV ZMOV · CID · IFSET(Vol_I 218337). 정수 칸은 8(I10 이면 10) · 실수 칸은 16 이고 LONG 이면 모두 20 이라 고른 폭으로 자르면 밀린다
std::vector<std::string> moveCells(const std::string& line, int fw, bool& fixed) {
    if (fw >= 20 || cards::commaCard(line)) { const auto c = cardcut::cut(line, 20); fixed = c.fixed; return c.f; }
    const std::string body = line.substr(0, line.find('$'));
    std::vector<std::string> f;
    size_t at = 0;
    fixed = true;
    for (int k = 0; k < 6 && at < body.size(); ++k) {
        const size_t w = k >= 1 && k <= 3 ? 16 : static_cast<size_t>(fw);
        f.push_back(deckscan::trim(body.substr(at, w)));
        fixed = fixed && f.back().find_first_of(" \t") == std::string::npos;
        at += w;
    }
    if (fixed) return f;
    f.clear();   // 칸이 어긋난 줄 — 낱말로
    std::istringstream in(body);
    for (std::string t; in >> t;) f.push_back(t);
    return f;
}

}  // namespace

bool lines(const std::vector<std::string>& L, const cardcut::Block& b, int deckFw, const std::set<int>& pids, const std::function<void(size_t, int)>& fn, bool leaders) {
    size_t last = static_cast<size_t>(-1);
    return cells(L, b, deckFw, pids, [&](const Cell& c) {
        if (c.line == last) return;
        last = c.line;
        fn(c.line, c.pid);
    }, leaders);
}

bool cells(const std::vector<std::string>& L, const cardcut::Block& b, int deckFw, const std::set<int>& pids, const std::function<void(const Cell&)>& fn, bool leaders) {
    const std::string kw = b.kw.size() > 6 && b.kw.compare(b.kw.size() - 6, 6, "_TITLE") == 0 ? b.kw.substr(0, b.kw.size() - 6) : b.kw;
    const size_t title = kw != b.kw ? 1 : 0;
    const int fw = keywordFieldWidth(L[b.kwLine], deckFw);
    const size_t n = b.data.size();
    auto row = [&](size_t k, int w) { return k < n ? cardcut::cut(L[b.data[k]], w).f : std::vector<std::string>(); };
    const int w10 = fw >= 20 ? 20 : 10;
    auto note = [&](size_t k, size_t q, int col, int w, int pid) {
        if (k < n && pid > 0 && pids.count(pid)) fn({b.data[k], q, col, w, pid});
    };
    auto cell = [&](size_t k, size_t q) {
        const int pid = intCell(row(k, w10), q);
        if (pid > 0) note(k, q, cardcut::cut(L[b.data[k]], w10).fixed ? static_cast<int>(q) * w10 : -1, w10, pid);
    };
    auto word = [&](size_t k, size_t q) { const auto f = row(k, w10); return q < f.size() ? deckscan::upper(deckscan::trim(f[q])) : std::string(); };

    if (kw == "*CONSTRAINED_RIGID_BODIES" || kw == "*CONSTRAINED_RIGID_BODIES_SET") {   // PIDL · PIDC(_SET 이면 파트 세트) · IFLAG
        for (size_t k = title; k < n; ++k) { cell(k, 0); if (kw == "*CONSTRAINED_RIGID_BODIES") cell(k, 1); }
    } else if (kw == "*PART_MOVE") {   // PID · XMOV YMOV ZMOV · CID · IFSET — 1 이면 파트 세트
        for (size_t k = title; k < n; ++k) {
            bool fixed = false;
            const auto f = moveCells(L[b.data[k]], fw, fixed);
            if (intCell(f, 5) != 1) note(k, 0, fixed ? 0 : -1, fw, intCell(f, 0));
        }
    } else if (kw == "*INITIAL_VELOCITY_GENERATION_START_TIME") {   // STIME 하나 — 파트 칸이 없다(Vol_I 192031)
    } else if (kw == "*DEFORMABLE_TO_RIGID") {   // PID · LRB · PTYPE
        for (size_t k = title; k < n; ++k) { if (word(k, 2) != "PSET") cell(k, 0); if (leaders) cell(k, 1); }
    } else if (kw == "*DEFORMABLE_TO_RIGID_INERTIA") {
        cell(title, 0);
    } else if (kw == "*DEFORMABLE_TO_RIGID_AUTOMATIC") {   // 두 줄 뒤에 D2R 줄(PID LRB PTYPE) · R2D 줄(PID PTYPE)
        const int d2r = intCell(row(title + 1, w10), 4);
        for (size_t k = title + 2; k < n; ++k) {
            const bool rigid = static_cast<int>(k - title - 2) < d2r;
            if (word(k, rigid ? 2 : 1) != "PSET") cell(k, 0);
            if (rigid && leaders) cell(k, 1);
        }
    } else if (kw == "*CONSTRAINED_EXTRA_NODES_NODE" || kw == "*CONSTRAINED_EXTRA_NODES_SET" || kw == "*TERMINATION_BODY" || kw == "*INITIAL_STRESS_DEPTH" ||
               kw == "*MAT_ADD_THERMAL_EXPANSION") {
        for (size_t k = title; k < n; ++k) cell(k, 0);
    } else if (kw == "*PART_ANNEAL" || kw == "*PART_SENSOR" || kw == "*PART_ADAPTIVE_FAILURE") {
        for (size_t k = title; k < n; ++k) cell(k, 0);
    } else if (starts(kw, "*DAMPING_FREQUENCY_RANGE")) {   // CDAMP FLOW FHIGH PSID (빈 칸) PIDREL — 상대 운동의 기준 강체
        for (size_t k = title; k < n; ++k) cell(k, 5);
    } else if (starts(kw, "*BOUNDARY_PRESCRIBED_MOTION_RIGID")) {   // 강체 · DOF · VAD … — VAD 4(상대 변위)면 다음 카드의 셋째 칸 LRB(기준 강체)도 파트다(Vol_I 5-76 · 5-81)
        const size_t id = cards::has(kw, "_ID") ? 1 : 0, option = cards::has(kw, "_BNDOUT2DYNAIN") ? 1 : 0;
        for (size_t k = title; k < n;) {
            const auto f = row(k + id, w10);
            const int dof = std::abs(intCell(f, 1)), vad = intCell(f, 2);
            cell(k + id, 0);
            if (vad == 4 && leaders) cell(k + id + 1, 2);
            k += id + 1 + ((dof >= 9 && dof <= 11) || vad == 4 ? 1 : 0) + option;
        }
    } else if (kw == "*DAMPING_RELATIVE") {   // CDAMP FREQ PIDRB PSID
        for (size_t k = title; k < n; ++k) cell(k, 2);
    } else if (partContact(kw)) {
        const size_t k = title + (cards::has(kw, "_ID") ? 1 : 0);                              // _GUIDED_CABLE_ID 의 번호 줄
        auto part = [&](size_t type) { return intCell(row(k, w10), type) == 1; };   // SURFATYP 1 이면 SURFA 가 파트다
        if (starts(kw, "*CONTACT_SPG")) { for (size_t q = 0; q < 8; ++q) cell(k, q); }         // PID1 ~ PID8(Vol_I 11-183)
        else if (starts(kw, "*CONTACT_GEBOD")) { if (part(2)) cell(k, 1); }                    // DID SURFA SURFATYP(11-172)
        else if (starts(kw, "*CONTACT_ENTITY")) { cell(k, 0); if (part(3)) cell(k, 2); }       // PID GEOTYP SURFA SURFATYP(11-157)
        else cell(k, 1);                                                                       // NSID PID(11-175)
    } else if (kw == "*MAT_NONLOCAL") {   // IDNL · PID
        cell(title, 1);
    } else if (starts(kw, "*PART_DUPLICATE")) {   // PTYPE · TYPEID
        for (size_t k = title; k < n; ++k) if (word(k, 0) == "PART") cell(k, 1);
    } else {
        return newcontacts::cardRefs(L, b, deckFw, [&](const newcontacts::CardRef& r) {
            if (r.by != newcontacts::CardRef::By::Part || r.id <= 0 || r.id >= 2147483647LL || r.card >= n) return;
            const int w = kw == "*ELEMENT_MASS_PART" ? fw : w10;
            note(r.card, r.field, cardcut::cut(L[b.data[r.card]], w).fixed ? static_cast<int>(r.field) * w : -1, w, static_cast<int>(r.id));
        });
    }
    return true;
}

bool noPartCell(const std::string& kw) {
    static const char* const kFree[] = {
        "*LOAD_ACOUSTIC_SOURCE", "*LOAD_BEAM_", "*LOAD_BLAST_CLEARING", "*LOAD_BLAST_ENHANCED", "*LOAD_BODY_X", "*LOAD_BODY_Y", "*LOAD_BODY_Z", "*LOAD_BODY_R",
        "*LOAD_BODY_VECTOR", "*LOAD_BRODE", "*LOAD_DENSITY_DEPTH", "*LOAD_ERODING_PART_SET", "*LOAD_EXPANSION_PRESSURE", "*LOAD_HEAT_EXOTHERMIC_REACTION",
        "*LOAD_HEAT_GENERATION_", "*LOAD_MOTION_NODE", "*LOAD_NODE_", "*LOAD_PYRO_ACTUATOR", "*LOAD_PZE", "*LOAD_SEGMENT", "*LOAD_SEISMIC_SSI", "*LOAD_SHELL_",
        "*LOAD_SPCFORC", "*LOAD_SSA", "*LOAD_STEADY_STATE_ROLLING", "*LOAD_THERMAL_", "*LOAD_VOLUME_LOSS",
        "*BOUNDARY_ACOUSTIC_COUPLING", "*BOUNDARY_ACOUSTIC_FREE_SURFACE", "*BOUNDARY_ACOUSTIC_IMPEDANCE", "*BOUNDARY_ACOUSTIC_INTERFACE",
        "*BOUNDARY_ACOUSTIC_NON_REFLECTING", "*BOUNDARY_ACOUSTIC_PRESCRIBED_MOTION", "*BOUNDARY_ACOUSTIC_PRESSURE_SPECTRAL", "*BOUNDARY_CONVECTION_",
        "*BOUNDARY_COUPLED", "*BOUNDARY_CYCLIC", "*BOUNDARY_DE_NON_REFLECTING", "*BOUNDARY_FLUIDM", "*BOUNDARY_FLUX_", "*BOUNDARY_NON_REFLECTING", "*BOUNDARY_PAP",
        "*BOUNDARY_PRESCRIBED_FINAL_GEOMETRY", "*BOUNDARY_PRESCRIBED_MOTION_NODE", "*BOUNDARY_PRESCRIBED_MOTION_SET", "*BOUNDARY_PRESSURE_OUTFLOW_",
        "*BOUNDARY_PZEPOT", "*BOUNDARY_RADIATION_", "*BOUNDARY_SLIDING_PLANE", "*BOUNDARY_SPC_NODE", "*BOUNDARY_SPC_SET", "*BOUNDARY_SYMMETRY_FAILURE",
        "*BOUNDARY_TEMPERATURE_NODE", "*BOUNDARY_TEMPERATURE_SET", "*BOUNDARY_TEMPERATURE_PERIODIC_SET", "*BOUNDARY_TEMPERATURE_RSW", "*BOUNDARY_THERMAL_BULKFLOW",
        "*BOUNDARY_USA_SURFACE"};
    return kw == "*LOAD_BLAST" || std::any_of(std::begin(kFree), std::end(kFree), [&](const char* p) { return starts(kw, p); });
}

bool partContact(const std::string& kw) {
    return starts(kw, "*CONTACT_ENTITY") || starts(kw, "*CONTACT_GEBOD") || starts(kw, "*CONTACT_SPG") || (starts(kw, "*CONTACT_GUIDED_CABLE") && !cards::has(kw, "_SET"));
}

size_t generalPartCells(const std::string& setKeyword, const std::string& option) {
    if (option == "DPART") return 7;
    const bool face = starts(option, "PSLDF") && option.size() == 6;
    if (option != "PART" && option != "PART_IO" && !face) return 0;
    return starts(setKeyword, "*SET_SEGMENT") ? 3 : 7;
}

}  // namespace partrefs
}  // namespace KooRemapper
