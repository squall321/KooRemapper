#include "BatterySwelling.h"
#include "BatteryWriter.h"
#include "BatteryIds.h"
#include "core/Mesh.h"
#include "parser/DeckScan.h"
#include "parser/GridCardWalk.h"
#include <ostream>
#include <vector>
#include <algorithm>
#include <cstdio>

// Knowledge graph (lat.md):
//   @lat: [[modules/battery]]

namespace bat {

// 부푸는 요소의 수(콘솔에 적는다) — 지은 덱 글을 공용 격자 카드 걸음으로 읽어 그 파트의 요소를 센다(번호를 짐작하지 않는다 · 2026-12-04 · 리뷰 4)
int countSwellElements(const std::string& deckText, const std::vector<int>& pids) {
    int n = 0;
    const KooRemapper::Mesh none;
    KooRemapper::forEachGridCardInText(deckText, none, [&](const KooRemapper::GridCard& c) {
        n += std::count(pids.begin(), pids.end(), KooRemapper::deckscan::fieldInt(c.f, 1)) != 0;
    });
    return n;
}

// ─────────────────────────────────────────────────────────────
// writeSwellingThermal
//
// Drives intercalation swelling via thermal expansion mechanism:
//   *MAT_ADD_THERMAL_EXPANSION  alpha = CTE * SOC  (per electrode PID, isotropic)
//   *LOAD_THERMAL_VARIABLE      T ramps 0 → 1 over the first half of the run (dr_endtim · termination_time), then holds
//
// Thermal strain follows the temperature change, so the curve must start at 0.
// Requires elastic material (not viscoelastic) + VDC > 0 for stability.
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
    const double tEnd = batteryEndTime(cfg);
    out << "$ Cathode alpha=" << catAlpha
        << "  Anode alpha=" << anoAlpha << "\n"
        << (cfg.swellHeld ? "$ T=1.0 held - the dynain of the previous phase is already swelled\n"
                          : std::string("$ T ramps 0 -> 1 over the first half of ") + batteryEndTimeKey(cfg) + ", then holds\n");

    // *MAT_ADD_THERMAL_EXPANSION per electrode PID
    // Isotropic: same alpha in all directions (physically correct for lattice expansion)
    // LCID=0, MULT=alpha → isotropic CTE
    // Isotropic: only PID, LCID=0, MULT=alpha needed.
    // Leave LCIDY/MULTY/LCIDZ/MULTZ blank (not zero) for isotropic materials.
    char buf[128];
    for (int pid : catPids) {
        out << "*MAT_ADD_THERMAL_EXPANSION\n"
            << "$#     pid      lcid      mult\n";
        std::snprintf(buf, sizeof(buf), "%10d%10d%s\n",
                      pid, 0, kw_realNear(catAlpha, "%10.6f").c_str());
        out << buf;
    }
    for (int pid : anoPids) {
        out << "*MAT_ADD_THERMAL_EXPANSION\n"
            << "$#     pid      lcid      mult\n";
        std::snprintf(buf, sizeof(buf), "%10d%10d%s\n",
                      pid, 0, kw_realNear(anoAlpha, "%10.6f").c_str());
        out << buf;
    }

    // ★온도는 해석 시간의 앞 절반에 0 → 1 로 오르고 그 뒤로 1 이다(2026-12-24 · 사용자 결정 — mode: bare 의 외압과 같은 시간). 기준 온도는
    //   TB + TS · f(0) 이고 열 변형률은 온도가 바뀐 만큼만 생긴다(Vol_I 33-169 · Vol_II 2-140) — 예전엔 처음부터 1 인 곡선이라 바뀌는 온도가
    //   없었다. 하중 곡선은 범위 밖에서 0 이고(Vol_I 17-100) 다시 나누지 않아(*CONTROL_SOLUTION 의 LCINT) 끝점을 멀리 둔다.
    //   앞 판이 이미 부풀린 사슬(swellHeld)은 1 로 붙든다 — 다시 올리면 두 번 부푼다
    std::vector<std::pair<double,double>> pts;
    if (!cfg.swellHeld) pts = {{0.0, 0.0}, {tEnd * 0.5, 1.0}};
    else                pts = {{0.0, 1.0}};
    pts.push_back({std::max(1.0e20, 10.0 * tEnd), 1.0});
    writeDefineCurve(out, LCID_SWELL_RAMP, cfg.swellHeld ? "Swell_Temp_Const" : "Swell_Temp_Ramp", pts);

    // *LOAD_THERMAL_VARIABLE: T = TB + TS × f(t) = f(t)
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
