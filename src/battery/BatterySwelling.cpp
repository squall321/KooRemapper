#include "BatterySwelling.h"
#include "BatteryWriter.h"
#include "BatteryIds.h"
#include "core/Mesh.h"
#include "parser/DeckScan.h"
#include "parser/GridCardWalk.h"
#include <ostream>
#include <vector>
#include <set>
#include <array>
#include <map>
#include <unordered_map>
#include <algorithm>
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
//   셸 1529 · 두께 셸 1045 번호를 가리켰다(솔리드는 하나도 없었다). 이제 지은 덱 글을 공용 격자 카드 걸음(forEachGridCardInText)으로 읽어
//   양극 · 음극 PID(bat_pid_stacked)의 요소를 꼴(솔리드 · 셸 · 두께 셸)째 모은다.
// ─────────────────────────────────────────────────────────────
// ★권취(2026-12-04 · 사용자 결정 「권취도 쓴다」) — 적층과 같은 규칙(요소 꼴마다 그 키워드)으로 권취 전극(PID_W_CAT · PID_W_ANO)에도 쓴다.
//   권취 전극의 두께 방향은 감긴 자리마다 다르다(곧은 구간은 전역 ±z · 호는 지름 방향) — 요소마다 덱의 절점 좌표로 두께 방향 d 를 잰다.
//   예전엔 솔리드 전극(solid_electrode: true)만 메시를 지으며 번호를 모아 전역 ε_z 로 썼고(호에서는 두께 방향이 아니다) 두께 셸(기본) ·
//   셸(all_shell)은 하나도 쓰지 않았다
std::vector<SwellElement> collectSwellElementsFromDeck(const std::string& deckText, const BatteryConfig& cfg) {
    double catCte = cfg.matCat.cte;
    double anoCte = cfg.matAno.cte;
    // Override from swelling config if provided
    if (cfg.swelling.nmcCte > 0.0)     catCte = cfg.swelling.nmcCte;
    if (cfg.swelling.graphiteCte > 0.0) anoCte = cfg.swelling.graphiteCte;
    const bool wound = (cfg.modelType == "wound");
    std::map<int, double> cteOf;   // 부푸는 PID → CTE
    if (wound) {
        cteOf[PID_W_CAT] = catCte;
        cteOf[PID_W_ANO] = anoCte;
    } else {
        for (int uc = 0; uc < cfg.geo.nUnitCells; ++uc) {
            cteOf[bat_pid_stacked(uc, LT_CAT)] = catCte;
            cteOf[bat_pid_stacked(uc, LT_ANO)] = anoCte;
        }
    }
    // 덱 글 위에서 바로 걷는다 — 줄 묶음 사본(덱 크기 + 줄마다 머리)을 만들지 않는다(battery 둘을 얹은 assemble 의 최고 RSS)
    std::vector<SwellElement> result;
    std::vector<std::array<int, 8>> conn;   // 권취만 — result 와 같은 차례의 절점(솔리드 · 두께 셸 N1-N8, 셸 N1-N4)
    const KooRemapper::Mesh none;
    KooRemapper::forEachGridCardInText(deckText, none, [&](const KooRemapper::GridCard& c) {
        auto it = cteOf.find(KooRemapper::deckscan::fieldInt(c.f, 1));
        if (it == cteOf.end()) return;
        const SwellKind k = (c.family == KooRemapper::ElemFamily::SHELL)  ? SwellKind::Shell
                          : (c.family == KooRemapper::ElemFamily::TSHELL) ? SwellKind::TShell
                                                                          : SwellKind::Solid;
        result.push_back({KooRemapper::deckscan::fieldInt(c.f, 0), it->second, k});
        if (wound) {
            std::array<int, 8> n{};
            for (size_t q = 0; q < 8; ++q) n[q] = KooRemapper::deckscan::fieldInt(c.f, q + 2);
            conn.push_back(n);
        }
    });
    if (!wound || result.empty()) return result;

    // 두께 방향 — 쓰는 절점의 좌표만 모은다(덱 전체 절점 표를 들지 않는다)
    std::unordered_map<int, std::array<double, 3>> xyz;
    for (const auto& n : conn)
        for (int v : n) if (v > 0) xyz.emplace(v, std::array<double, 3>{0.0, 0.0, 0.0});
    {
        bool inNode = false;
        std::string l;
        size_t a = 0;
        while (a <= deckText.size()) {
            size_t b = deckText.find('\n', a);
            if (b == std::string::npos) b = deckText.size();
            l.assign(deckText, a, b - a);
            if (!l.empty() && l.back() == '\r') l.pop_back();
            a = b + 1;
            if (KooRemapper::deckscan::isKeywordLine(l)) {
                inNode = KooRemapper::deckscan::kwBare(KooRemapper::deckscan::keywordToken(l)) == "*NODE";
                continue;
            }
            if (!inNode || !KooRemapper::deckscan::isDataLine(l)) continue;
            int nid = 0;
            double p[3];
            if (!KooRemapper::deckscan::readNodeLine(l, 8, nid, p)) continue;   // 지은 덱은 표준 폭(I8 · 3E16)
            auto it = xyz.find(nid);
            if (it != xyz.end()) it->second = {p[0], p[1], p[2]};
        }
    }
    auto P = [&](int v) { return xyz.at(v); };   // 지은 덱이라 요소의 절점은 늘 *NODE 에 있다
    for (size_t e = 0; e < result.size(); ++e) {
        const auto& n = conn[e];
        double d[3] = {0.0, 0.0, 0.0};
        if (result[e].kind == SwellKind::Shell) {
            const auto p1 = P(n[0]), p2 = P(n[1]), p3 = P(n[2]), p4 = P(n[3]);
            const double a1[3] = {p3[0] - p1[0], p3[1] - p1[1], p3[2] - p1[2]};
            const double a2[3] = {p4[0] - p2[0], p4[1] - p2[1], p4[2] - p2[2]};
            d[0] = a1[1] * a2[2] - a1[2] * a2[1];
            d[1] = a1[2] * a2[0] - a1[0] * a2[2];
            d[2] = a1[0] * a2[1] - a1[1] * a2[0];
        } else {
            for (int q = 0; q < 4; ++q) {
                const auto lo = P(n[q]), hi = P(n[q + 4]);
                for (int k = 0; k < 3; ++k) d[k] += (hi[k] - lo[k]) / 4.0;
            }
        }
        const double len = std::sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
        if (len > 0.0) {
            for (int k = 0; k < 3; ++k) result[e].dir[k] = d[k] / len;
            result[e].hasDir = true;
        }
    }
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

    bool rotated = false;   // 권취 — 두께 방향으로 돌린 전역 텐서(적층 덱의 머리 글은 예전 그대로)
    for (const auto& el : elems) rotated = rotated || el.hasDir;
    out << "$\n$ --- Phase 2: Intercalation Swelling Strains ---\n"
        << (rotated ? "$ eps_t = -(cte * soc) along the local thickness d,  eps_ij = eps_t * d_i * d_j (global)\n"
                    : "$ eps_z = -(cte * soc),  eps_x = eps_y = 0\n")
        << "$ Sign: negative = tensile expansion (P1 convention)\n$\n";

    // 요소 꼴마다 그 키워드(Vol_I §28) — 솔리드 *INITIAL_STRAIN_SOLID · 셸 *INITIAL_STRAIN_SHELL(카드 1 EID · 안 · 바깥 적분점 두 장,
    //   NPLANE · NTHICK 를 비우면 T = −1 · +1) · 두께 셸 *INITIAL_STRAIN_TSHELL(카드 1 EID · 안 층 · 바깥 층 두 장). 셋 다 전역 좌표
    //   변형률이다. 예전엔 꼴과 상관없이 *INITIAL_STRAIN_SOLID 를 썼다(셸 · 두께 셸 번호)
    // 권취 전극(dir 있음)은 두께 방향 ε_t 를 전역 텐서로 돌려 쓴다 — ε_ij = ε_t · d_i · d_j(세 키워드 모두 전역 직교 좌표의 변형률 텐서,
    //   Vol_I §28). 두께 셸의 두께 방향 성분은 그 요소의 두께 축(N1-N4 면 → N5-N8 면 — 지역 좌표의 t 축)에서 잡는다(사용자 결정
    //   2026-12-04 「두께 셸은 두께 방향 성분을 지역 좌표로」). 적층(dir 없음)은 예전 카드 그대로(ε_z 하나). ★솔버로 못 쟀다(라이선스 만료)
    char buf[160];
    for (const auto& el : elems) {
        double eps_z = swellEps(el.cte, soc);
        double e[6] = {0.0, 0.0, eps_z, 0.0, 0.0, 0.0};   // xx yy zz xy yz zx
        if (el.hasDir) {
            const double* d = el.dir;
            const double t[6] = {d[0] * d[0], d[1] * d[1], d[2] * d[2], d[0] * d[1], d[1] * d[2], d[2] * d[0]};
            for (int k = 0; k < 6; ++k) e[k] = (t[k] == 0.0) ? 0.0 : eps_z * t[k];   // −0 을 쓰지 않는다
        }
        const std::string strain = strainCells(e, eps_z);
        if (el.kind == SwellKind::Solid) {
            writeInitialStrainSolid(out, el.eid, strain);
        } else if (el.kind == SwellKind::Shell) {
            out << "*INITIAL_STRAIN_SHELL\n"
                << "$#     eid\n"
                << "$#   epsxx     epsyy     epszz     epsxy     epsyz     epszx         t\n";
            std::snprintf(buf, sizeof(buf), "%10d\n", el.eid);
            out << buf;
            for (double t : {-1.0, 1.0}) {
                std::snprintf(buf, sizeof(buf), "%s%10.1f\n", strain.c_str(), t);
                out << buf;
            }
        } else {
            out << "*INITIAL_STRAIN_TSHELL\n"
                << "$#     eid\n"
                << "$#   epsxx     epsyy     epszz     epsxy     epsyz     epszx\n";
            std::snprintf(buf, sizeof(buf), "%10d\n", el.eid);
            out << buf;
            for (int layer = 0; layer < 2; ++layer) {   // 안 층 · 바깥 층
                out << strain << "\n";
            }
        }
    }
}

// ─────────────────────────────────────────────────────────────
// writeSwellingThermal
//
// Drives intercalation swelling via thermal expansion mechanism:
//   *MAT_ADD_THERMAL_EXPANSION  alpha = CTE * SOC  (per electrode PID, z-only)
//   *LOAD_THERMAL_VARIABLE      T ramps 0 → 1 over the first half of dr_endtim, then holds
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
    out << "$ Cathode alpha=" << catAlpha
        << "  Anode alpha=" << anoAlpha << "\n"
        << (cfg.swellHeld ? "$ T=1.0 held - the dynain of the previous phase is already swelled\n"
                          : "$ T ramps 0 -> 1 over the first half of dr_endtim, then holds\n");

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
    if (!cfg.swellHeld) pts = {{0.0, 0.0}, {cfg.drEndtim * 0.5, 1.0}};
    else                pts = {{0.0, 1.0}};
    pts.push_back({std::max(1.0e20, 10.0 * cfg.drEndtim), 1.0});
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
