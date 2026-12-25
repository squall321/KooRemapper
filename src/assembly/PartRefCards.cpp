// 파트 번호를 적는 카드의 칸 표 — 첫 줄만 보던 훑기가 쌓인 둘째 줄의 비운 파트를 놓쳤다(2026-12-25 검토)
#include "assembly/PartRefCards.h"

#include "assembly/CarryoverCards.h"     // 초기 속도 · 하중 · 감쇠 · 강제 운동의 칸 표
#include "parser/ElementCardLayout.h"    // keywordFieldWidth

namespace KooRemapper {
namespace partrefs {

namespace {

bool starts(const std::string& s, const char* p) { return s.rfind(p, 0) == 0; }

}  // namespace

bool lines(const std::vector<std::string>& L, const cardcut::Block& b, int deckFw, const std::set<int>& pids, const std::function<void(size_t, int)>& fn) {
    const std::string kw = b.kw.size() > 6 && b.kw.compare(b.kw.size() - 6, 6, "_TITLE") == 0 ? b.kw.substr(0, b.kw.size() - 6) : b.kw;
    const size_t title = kw != b.kw ? 1 : 0;
    const int fw = keywordFieldWidth(L[b.kwLine], deckFw);
    const size_t n = b.data.size();
    auto row = [&](size_t k, int w) { return k < n ? cardcut::cut(L[b.data[k]], w).f : std::vector<std::string>(); };
    const int w10 = fw >= 20 ? 20 : 10;
    size_t last = static_cast<size_t>(-1);
    auto note = [&](size_t k, int pid) {
        if (k >= n || pid <= 0 || !pids.count(pid) || last == k) return;
        last = k;
        fn(b.data[k], pid);
    };
    auto cell = [&](size_t k, size_t q) { note(k, deckscan::fieldInt(row(k, w10), q)); };
    auto word = [&](size_t k, size_t q) { const auto f = row(k, w10); return q < f.size() ? deckscan::upper(deckscan::trim(f[q])) : std::string(); };

    if (kw == "*CONSTRAINED_RIGID_BODIES" || kw == "*CONSTRAINED_RIGID_BODIES_SET") {   // PIDL · PIDC(_SET 이면 파트 세트) · IFLAG
        for (size_t k = title; k < n; ++k) { cell(k, 0); if (kw == "*CONSTRAINED_RIGID_BODIES") cell(k, 1); }
    } else if (kw == "*PART_MOVE") {   // PID(8) · XMOV YMOV ZMOV(16) · CID(8) · IFSET(8) — 1 이면 파트 세트
        for (size_t k = title; k < n; ++k) {
            const bool comma = L[b.data[k]].find(',') != std::string::npos;
            const auto f = row(k, comma || fw >= 20 ? w10 : 8);
            if (deckscan::fieldInt(f, comma || fw >= 20 ? 5 : 8) != 1) note(k, deckscan::fieldInt(f, 0));
        }
    } else if (kw == "*DEFORMABLE_TO_RIGID") {   // PID · LRB · PTYPE
        for (size_t k = title; k < n; ++k) { if (word(k, 2) != "PSET") cell(k, 0); cell(k, 1); }
    } else if (kw == "*DEFORMABLE_TO_RIGID_INERTIA") {
        cell(title, 0);
    } else if (kw == "*DEFORMABLE_TO_RIGID_AUTOMATIC") {   // 두 줄 뒤에 D2R 줄(PID LRB PTYPE) · R2D 줄(PID PTYPE)
        const int d2r = deckscan::fieldInt(row(title + 1, w10), 4);
        for (size_t k = title + 2; k < n; ++k) {
            const bool rigid = static_cast<int>(k - title - 2) < d2r;
            if (word(k, rigid ? 2 : 1) != "PSET") cell(k, 0);
            if (rigid) cell(k, 1);
        }
    } else if (kw == "*CONSTRAINED_EXTRA_NODES_NODE" || kw == "*CONSTRAINED_EXTRA_NODES_SET" || kw == "*TERMINATION_BODY" || kw == "*INITIAL_STRESS_DEPTH" ||
               kw == "*MAT_ADD_THERMAL_EXPANSION") {
        for (size_t k = title; k < n; ++k) cell(k, 0);
    } else if (kw == "*PART_ANNEAL" || kw == "*PART_SENSOR" || kw == "*PART_ADAPTIVE_FAILURE") {
        for (size_t k = title; k < n; ++k) cell(k, 0);
    } else if (starts(kw, "*DAMPING_FREQUENCY_RANGE")) {   // CDAMP FLOW FHIGH PSID (빈 칸) PIDREL — 상대 운동의 기준 강체
        for (size_t k = title; k < n; ++k) cell(k, 5);
    } else if (kw == "*DAMPING_RELATIVE") {   // CDAMP FREQ PIDRB PSID
        for (size_t k = title; k < n; ++k) cell(k, 2);
    } else if (kw == "*CONTACT_ENTITY") {
        cell(title, 0);
    } else if (kw == "*MAT_NONLOCAL") {   // IDNL · PID
        cell(title, 1);
    } else if (starts(kw, "*PART_DUPLICATE")) {   // PTYPE · TYPEID
        for (size_t k = title; k < n; ++k) if (word(k, 0) == "PART") cell(k, 1);
    } else {
        return newcontacts::cardRefs(L, b, deckFw, [&](const newcontacts::CardRef& r) {
            if (r.by == newcontacts::CardRef::By::Part && r.id > 0 && r.id < 2147483647LL) note(r.card, static_cast<int>(r.id));
        });
    }
    return true;
}

size_t generalPartCells(const std::string& setKeyword, const std::string& option) {
    if (option == "DPART") return 7;
    const bool face = starts(option, "PSLDF") && option.size() == 6;
    if (option != "PART" && option != "PART_IO" && !face) return 0;
    return starts(setKeyword, "*SET_SEGMENT") ? 3 : 7;
}

}  // namespace partrefs
}  // namespace KooRemapper
