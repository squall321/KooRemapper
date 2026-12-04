#include "BatterySwelling.h"
#include "BatteryWriter.h"
#include "BatteryIds.h"
#include "core/Mesh.h"
#include "parser/DeckScan.h"
#include "parser/GridCardWalk.h"
#include <ostream>
#include <vector>
#include <set>
#include <map>
#include <sstream>
#include <cmath>
#include <cstdio>

// Knowledge graph (lat.md):
//   @lat: [[modules/battery]]

namespace bat {

// ─────────────────────────────────────────────────────────────
// collectSwellElementsFromDeck
//
// ★2026-12-04 · 리뷰 4 — 예전엔 적층 메시가 요소 번호를 「주머니 셸 → 단위 셀마다 Al 셸 · 양극 솔리드 · 분리막 셸 · 음극 솔리드 · Cu 셸」
//   차례로 매긴다고 짐작해 번호를 셈했다. tier −1 의 전극은 *ELEMENT_TSHELL 이고 차례도 달라, phase 2 의 *INITIAL_STRAIN_SOLID 5148 개가
//   셸 1529 · 두께 셸 1045 번호를 가리켰다(솔리드는 하나도 없었다). 이제 지은 덱 글을 공용 격자 카드 걸음(forEachGridCard)으로 읽어
//   양극 · 음극 PID(bat_pid_stacked)의 요소를 꼴(솔리드 · 셸 · 두께 셸)째 모은다.
// ─────────────────────────────────────────────────────────────
std::vector<SwellElement> collectSwellElementsFromDeck(const std::string& deckText, const BatteryConfig& cfg) {
    double catCte = cfg.matCat.cte;
    double anoCte = cfg.matAno.cte;
    // Override from swelling config if provided
    if (cfg.swelling.nmcCte > 0.0)     catCte = cfg.swelling.nmcCte;
    if (cfg.swelling.graphiteCte > 0.0) anoCte = cfg.swelling.graphiteCte;
    std::map<int, double> cteOf;   // 부푸는 PID → CTE
    for (int uc = 0; uc < cfg.geo.nUnitCells; ++uc) {
        cteOf[bat_pid_stacked(uc, LT_CAT)] = catCte;
        cteOf[bat_pid_stacked(uc, LT_ANO)] = anoCte;
    }
    std::vector<std::string> lines;
    {
        std::istringstream in(deckText);
        std::string ln;
        while (std::getline(in, ln)) lines.push_back(ln);
    }
    std::vector<SwellElement> result;
    const KooRemapper::Mesh none;
    KooRemapper::forEachGridCard(lines, none, [&](const KooRemapper::GridCard& c) {
        auto it = cteOf.find(KooRemapper::deckscan::fieldInt(c.f, 1));
        if (it == cteOf.end()) return;
        const SwellKind k = (c.family == KooRemapper::ElemFamily::SHELL)  ? SwellKind::Shell
                          : (c.family == KooRemapper::ElemFamily::TSHELL) ? SwellKind::TShell
                                                                          : SwellKind::Solid;
        result.push_back({KooRemapper::deckscan::fieldInt(c.f, 0), it->second, k});
    });
    return result;
}

// ─────────────────────────────────────────────────────────────
// writeSwellingStrains (legacy — post-processing only)
// Writes *INITIAL_STRAIN_SOLID · _SHELL · _TSHELL for each electrode element(꼴마다).
// NOTE: This is post-processing only and does NOT drive deformation.
//       Crashes LS-DYNA R16.1 with large element counts.
//       Use writeSwellingThermal() instead for swell mode.
// ─────────────────────────────────────────────────────────────
void writeSwellingStrains(std::ostream& out,
                          const std::vector<SwellElement>& elems,
                          double soc) {
    if (elems.empty()) return;

    out << "$\n$ --- Phase 2: Intercalation Swelling Strains ---\n"
        << "$ eps_z = -(cte * soc),  eps_x = eps_y = 0\n"
        << "$ Sign: negative = tensile expansion (P1 convention)\n$\n";

    // 요소 꼴마다 그 키워드(Vol_I §28) — 솔리드 *INITIAL_STRAIN_SOLID · 셸 *INITIAL_STRAIN_SHELL(카드 1 EID · 안 · 바깥 적분점 두 장,
    //   NPLANE · NTHICK 를 비우면 T = −1 · +1) · 두께 셸 *INITIAL_STRAIN_TSHELL(카드 1 EID · 안 층 · 바깥 층 두 장). 셋 다 전역 좌표
    //   변형률이다. 예전엔 꼴과 상관없이 *INITIAL_STRAIN_SOLID 를 썼다(셸 · 두께 셸 번호)
    char buf[160];
    for (const auto& el : elems) {
        double eps_z = swellEps(el.cte, soc);
        if (el.kind == SwellKind::Solid) {
            writeInitialStrainSolid(out, el.eid,
                                    0.0, 0.0, eps_z,   // exx eyy ezz
                                    0.0, 0.0, 0.0);    // exy eyz exz
        } else if (el.kind == SwellKind::Shell) {
            out << "*INITIAL_STRAIN_SHELL\n"
                << "$#     eid\n"
                << "$#   epsxx     epsyy     epszz     epsxy     epsyz     epszx         t\n";
            std::snprintf(buf, sizeof(buf), "%10d\n", el.eid);
            out << buf;
            for (double t : {-1.0, 1.0}) {
                std::snprintf(buf, sizeof(buf), "%10.6f%10.6f%10.6f%10.6f%10.6f%10.6f%10.1f\n", 0.0, 0.0, eps_z, 0.0, 0.0, 0.0, t);
                out << buf;
            }
        } else {
            out << "*INITIAL_STRAIN_TSHELL\n"
                << "$#     eid\n"
                << "$#   epsxx     epsyy     epszz     epsxy     epsyz     epszx\n";
            std::snprintf(buf, sizeof(buf), "%10d\n", el.eid);
            out << buf;
            for (int layer = 0; layer < 2; ++layer) {   // 안 층 · 바깥 층
                std::snprintf(buf, sizeof(buf), "%10.6f%10.6f%10.6f%10.6f%10.6f%10.6f\n", 0.0, 0.0, eps_z, 0.0, 0.0, 0.0);
                out << buf;
            }
        }
    }
}

// ─────────────────────────────────────────────────────────────
// writeSwellingThermal
//
// Drives intercalation swelling via thermal expansion mechanism:
//   *MAT_ADD_THERMAL_EXPANSION  alpha = CTE * SOC  (per electrode PID, z-only)
//   *LOAD_THERMAL_VARIABLE      T = 1.0 instant (DR finds equilibrium)
//
// Instant T=1.0 approach (same as squeeze_assemble pattern):
//   DR starts with full thermal strain applied → finds static equilibrium.
//   Requires elastic material (not viscoelastic) + VDC > 0 for stability.
// ─────────────────────────────────────────────────────────────
void writeSwellingThermal(std::ostream& out,
                          const BatteryConfig& cfg,
                          const std::vector<int>& catPids,
                          const std::vector<int>& anoPids) {
    double catCte = cfg.matCat.cte;
    double anoCte = cfg.matAno.cte;
    if (cfg.swelling.nmcCte > 0.0)     catCte = cfg.swelling.nmcCte;
    if (cfg.swelling.graphiteCte > 0.0) anoCte = cfg.swelling.graphiteCte;

    double soc = cfg.swelling.soc;
    double catAlpha = catCte * soc;
    double anoAlpha = anoCte * soc;

    writeComment(out, "Swelling via Thermal Expansion (CTE*SOC)");
    out << "$ Cathode alpha=" << catAlpha
        << "  Anode alpha=" << anoAlpha << "\n"
        << "$ T=1.0 instant — DR finds equilibrium of swelled state\n";

    // *MAT_ADD_THERMAL_EXPANSION per electrode PID
    // Isotropic: same alpha in all directions (physically correct for lattice expansion)
    // LCID=0, MULT=alpha → isotropic CTE
    // Isotropic: only PID, LCID=0, MULT=alpha needed.
    // Leave LCIDY/MULTY/LCIDZ/MULTZ blank (not zero) for isotropic materials.
    char buf[128];
    for (int pid : catPids) {
        out << "*MAT_ADD_THERMAL_EXPANSION\n"
            << "$#     pid      lcid      mult\n";
        std::snprintf(buf, sizeof(buf), "%10d%10d%10.6f\n",
                      pid, 0, catAlpha);
        out << buf;
    }
    for (int pid : anoPids) {
        out << "*MAT_ADD_THERMAL_EXPANSION\n"
            << "$#     pid      lcid      mult\n";
        std::snprintf(buf, sizeof(buf), "%10d%10d%10.6f\n",
                      pid, 0, anoAlpha);
        out << buf;
    }

    // Constant temperature curve: f(t) = 1.0 for all time
    std::vector<std::pair<double,double>> constPts = {
        {0.0,    1.0},
        {1.0e20, 1.0}
    };
    writeDefineCurve(out, LCID_SWELL_RAMP, "Swell_Temp_Const", constPts);

    // *LOAD_THERMAL_VARIABLE: T = TB + TS × f(t) = 0 + 1.0 × 1.0 = 1.0
    // LCID must reference a real curve (LCID=0 means no curve → f(t)=0)
    out << "*LOAD_THERMAL_VARIABLE\n"
        << "$#    nsid    nsidex     boxid\n";
    std::snprintf(buf, sizeof(buf), "%10d%10d%10d\n", 0, 0, 0);
    out << buf;
    out << "$#      ts        tb      lcid       tse       tbe     lcide     lcidr   lcidedr\n";
    std::snprintf(buf, sizeof(buf),
        "%10.4f%10.4f%10d%10.4f%10.4f%10d%10d%10d\n",
        1.0, 0.0, LCID_SWELL_RAMP, 0.0, 0.0, 0, LCID_SWELL_RAMP, 0);
    out << buf;
}

} // namespace bat
