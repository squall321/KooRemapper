#include "hfdamp.h"
#include "parser/OutputGuard.h"   // 쓸 파일이 읽는 파일을 덮는지(2026-11-07)
#include "parser/IdAllocator.h"   // 인클루드 닫힘까지 센 최대값 · 못 본 자리 경고
#include "parser/DeckWriter.h"
#include "parser/DeckScan.h"      // firstEndLine — 덧붙이는 자리는 첫 *END
#include "assembly/ModelAssembler.h"   // forEachElementCard — 요소 카드 걸음의 정본(2026-12-04)
#include "parser/ElementCardLayout.h"   // compositePlies — COMPOSITE 층 카드
#include "parser/MaterialIds.h"   // 구조 재질의 Card 1 — 공용 재질 훑기(열 재질 · *MAT_ADD_* 는 재질이 아니다 · _TITLE · 쌓인 묶음)
#include "cli/ConsoleOutput.h"
#include "util/YamlComment.h"
#include "util/YamlUnknownKey.h"   // 모르는 키 경고 한 줄(D12)

#include <string>
#include <vector>
#include <array>
#include <map>
#include <set>
#include <cmath>
#include <sstream>
#include <fstream>
#include <algorithm>
#include <cstdio>
#include <climits>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]

using KooRemapper::ConsoleOutput;

// ============================================================
// String helpers
// ============================================================

static std::string hf_trim(const std::string& s) {
    size_t a = s.find_first_not_of(" \t\r\n");
    if (a == std::string::npos) return "";
    size_t b = s.find_last_not_of(" \t\r\n");
    return s.substr(a, b - a + 1);
}

// 값을 감싼 따옴표를 푼다 — 공통 규칙(util/YamlComment.h · 큰따옴표 안 이스케이프 \uXXXX 도 · 작은따옴표 안 '' 는 ' 하나).
//   예전엔 바깥 따옴표만 벗겨 pyKooCAE 가 비 ASCII 경로를 큰따옴표 "\uD55C…" 로 쓰면 그 글자 그대로인 파일을 찾았다(2026-12-03)
static std::string hf_stripQuotes(const std::string& s) {
    return KooRemapper::yamlDecodeQuotedScalar(s);
}

static std::string hf_upper(const std::string& s) {
    std::string r = s;
    for (auto& c : r) c = (char)toupper((unsigned char)c);
    return r;
}

static std::vector<std::string> hf_splitWS(const std::string& s) {
    std::vector<std::string> toks;
    std::istringstream ss(s);
    std::string t;
    while (ss >> t) toks.push_back(t);
    return toks;
}

// 10-char fixed-width field
static std::string hf_field10(const std::string& line, int idx) {
    int pos = idx * 10;
    if (pos >= (int)line.size()) return "";
    int len = std::min(10, (int)line.size() - pos);
    return hf_trim(line.substr(pos, len));
}

static double hf_parseDouble(const std::string& s) {
    try { return std::stod(hf_trim(s)); } catch (...) { return 0.0; }
}

// Format float in 12-char scientific notation
static std::string hf_fmtSci(double v) {
    char buf[32];
    snprintf(buf, sizeof(buf), "%12.4E", v);
    return std::string(buf);
}
// 10-char integer field
static std::string hf_fmtInt10(int v) {
    char buf[16];
    snprintf(buf, sizeof(buf), "%10d", v);
    return std::string(buf);
}

// ============================================================
// Geometry helpers
// ============================================================

struct Vec3d { double x, y, z; };

static double hf_dist(const Vec3d& a, const Vec3d& b) {
    double dx = a.x-b.x, dy = a.y-b.y, dz = a.z-b.z;
    return std::sqrt(dx*dx + dy*dy + dz*dz);
}

// Hexahedron (8 nodes) characteristic length = min edge length
// LS-DYNA HEX8 node ordering: 1-2-3-4 bottom, 5-6-7-8 top
//   Edges: bottom(0-1,1-2,2-3,3-0), top(4-5,5-6,6-7,7-4), vertical(0-4,1-5,2-6,3-7)
static double hf_hexMinEdge(const Vec3d n[8]) {
    static const int edges[12][2] = {
        {0,1},{1,2},{2,3},{3,0},   // bottom ring
        {4,5},{5,6},{6,7},{7,4},   // top ring
        {0,4},{1,5},{2,6},{3,7}    // verticals
    };
    double minL = 1e30;
    for (auto& e : edges) {
        double l = hf_dist(n[e[0]], n[e[1]]);
        if (l < minL) minL = l;
    }
    return minL;
}

// Quad4 characteristic length = sqrt(area)
// area = 0.5 * |d1 × d2| where d1,d2 are diagonals
static double hf_quadCharLen(const Vec3d n[4]) {
    // Diagonals: n0-n2 and n1-n3
    Vec3d d1 = {n[2].x-n[0].x, n[2].y-n[0].y, n[2].z-n[0].z};
    Vec3d d2 = {n[3].x-n[1].x, n[3].y-n[1].y, n[3].z-n[1].z};
    // cross product
    double cx = d1.y*d2.z - d1.z*d2.y;
    double cy = d1.z*d2.x - d1.x*d2.z;
    double cz = d1.x*d2.y - d1.y*d2.x;
    double area = 0.5 * std::sqrt(cx*cx + cy*cy + cz*cz);
    return (area > 0.0) ? std::sqrt(area) : 0.0;
}

// ============================================================
// Material data
// ============================================================

struct MatData {
    double E   = 0.0;   // Young's modulus
    double PR  = 0.0;   // Poisson's ratio
    double RHO = 0.0;   // density
    bool   valid = false;
};

// P-wave speed for isotropic solid
static double hf_pWaveSpeed(const MatData& m) {
    if (!m.valid || m.RHO <= 0.0 || m.E <= 0.0) return 0.0;
    double nu = m.PR;
    // c_L = sqrt(E(1-nu) / rho(1+nu)(1-2nu))
    double denom = m.RHO * (1.0 + nu) * (1.0 - 2.0*nu);
    if (denom <= 0.0) return 0.0;
    return std::sqrt(m.E * (1.0 - nu) / denom);
}

// Plane-stress membrane wave speed for shells: c = sqrt(E / rho(1-nu^2))
static double hf_shellWaveSpeed(const MatData& m) {
    if (!m.valid || m.RHO <= 0.0 || m.E <= 0.0) return 0.0;
    double nu = m.PR;
    double denom = m.RHO * (1.0 - nu*nu);
    if (denom <= 0.0) return 0.0;
    return std::sqrt(m.E / denom);
}

// ============================================================
// Minimal K-file parser for selective mode
// Parses: nodes, solid elements, shell elements, parts, materials
// ============================================================

struct HFParseResult {
    // nodeId → position
    std::map<int, Vec3d> nodes;
    // eid → {pid, nodeIds[8]}  (solid HEX8; unused slots = -1 for tet/wedge)
    std::map<int, std::pair<int, std::array<int,8>>> solidElems;
    // eid → {pid, nodeIds[4]}
    std::map<int, std::pair<int, std::array<int,4>>> shellElems;
    // COMPOSITE 셸의 층 MID(층마다 — 파트 MID 를 덮는다 · 설명서 「these values overrule values specified elsewhere」)
    std::map<int, std::vector<int>> shellPlyMids;
    // pid → mid
    std::map<int, int> partMid;
    // mid → material
    std::map<int, MatData> mats;
    // max set ID found
    int maxSetId = 0;
};

static HFParseResult hf_parseKFile(const std::vector<std::string>& lines) {
    HFParseResult res;

    std::string section;
    bool inPartTitle  = false;
    bool inSetTitle   = false;  // true if *SET_*_TITLE: skip one title line before SID

    for (const auto& raw : lines) {
        std::string line = raw;
        if (!line.empty() && line.back() == '\r') line.pop_back();

        // Keywords
        if (!line.empty() && line[0] == '*') {
            std::string kw = hf_upper(hf_trim(line));
            // Strip options to get base keyword
            size_t us = kw.find('_', 1);
            inPartTitle = false;

            if (kw == "*NODE") { section = "NODE"; }
            // 요소는 아래 정본 걸음이 읽는다(2026-12-04) — 여기서는 지나간다
            else if (kw.substr(0,9) == "*ELEMENT_") { section = "OTHER"; }
            else if (kw.substr(0,5) == "*PART") { section = "PART"; inPartTitle = true; }
            // *MAT_ 블록은 줄마다 걷지 않는다 — 재질은 아래에서 공용 재질 훑기로 읽는다
            else if (kw.substr(0,9) == "*SET_PART") {
                section = "SETPART";
                // _TITLE suffix: first data line is a title string, not SID
                inSetTitle = (kw.find("_TITLE") != std::string::npos);
            }
            else { section = "OTHER"; }
            (void)us;
            continue;
        }
        // Skip comments
        if (!line.empty() && line[0] == '$') continue;
        if (hf_trim(line).empty()) continue;

        // --- NODE ---
        if (section == "NODE") {
            // NID X Y Z (free format or fixed)
            auto toks = hf_splitWS(line);
            if (toks.size() >= 4) {
                int nid = std::stoi(toks[0]);
                Vec3d p;
                p.x = std::stod(toks[1]);
                p.y = std::stod(toks[2]);
                p.z = std::stod(toks[3]);
                res.nodes[nid] = p;
            }
        }
        // --- PART ---
        else if (section == "PART") {
            if (inPartTitle) { inPartTitle = false; continue; } // skip title line
            // data: PID SECID MID
            auto toks = hf_splitWS(line);
            if (toks.size() >= 3) {
                int pid = std::stoi(toks[0]);
                int mid = std::stoi(toks[2]);
                res.partMid[pid] = mid;
            }
        }
        // --- SET_PART (find max SID) ---
        else if (section == "SETPART") {
            if (inSetTitle) {
                inSetTitle = false; // this line is the title string — skip, read SID next
            } else {
                auto toks = hf_splitWS(line);
                if (!toks.empty()) {
                    try {
                        int sid = std::stoi(toks[0]);
                        if (sid > res.maxSetId) res.maxSetId = sid;
                    } catch (...) {}
                }
                section = "OTHER"; // done — only need the SID line
            }
        }
    }
    // ★요소 — 정본 걸음(`forEachElementCard` — 공용 리더의 카드 자리 · 2026-12-04 · 사용자 결정 「COMPOSITE 를 아는 걸음 전부」). 예전 걸음은
    //   줄마다 공백 토큰 수로 갈라 두 줄 꼴 솔리드(Card 1 `EID PID` + 절점 줄 — ORTHO · DOF · 2차 · 맨 두 줄 카드)를 절점 줄 하나로 읽어 EID =
    //   N1 · PID = N2 인 요소로 만들었고(그 파트의 시간 간격을 재지 않았다), COMPOSITE 층 줄을 셸로 읽었다. 솔리드는 코너(10 절점 사면체는
    //   코너 넷), 셸은 N1-N4, COMPOSITE 셸은 층 MID 도 든다. 두께 셸은 예전처럼 재지 않는다
    KooRemapper::forEachElementCard(lines, [&res, &lines](const KooRemapper::ElementCardView& c) {
        if (c.eid <= 0) return;
        if (c.family == KooRemapper::ElemFamily::SOLID) {
            std::array<int,8> ns; ns.fill(0);
            if (c.nodes.size() == 10) {   // 10 절점 사면체 — 코너 넷(N5-N10 은 중간절점)
                for (int i = 0; i < 8; ++i) ns[i] = c.nodes[static_cast<size_t>(std::min(i, 3))];
            } else {
                for (size_t i = 0; i < 8 && i < c.nodes.size(); ++i) ns[i] = c.nodes[i];
            }
            res.solidElems[c.eid] = std::make_pair(c.pid, ns);
        } else if (c.family == KooRemapper::ElemFamily::SHELL) {
            std::array<int,4> ns; ns.fill(0);
            for (size_t i = 0; i < 4 && i < c.nodes.size(); ++i) ns[i] = c.nodes[i];
            res.shellElems[c.eid] = std::make_pair(c.pid, ns);
            if (c.composite) {
                std::vector<int> mids;
                for (size_t k = 1; k < c.own->size(); ++k)
                    for (const auto& ply : KooRemapper::compositePlies(lines[(*c.own)[k]], c.fw, c.compositeLong))
                        mids.push_back(ply.mid);
                res.shellPlyMids[c.eid] = std::move(mids);
            }
        }
    });
    // --- MAT (Card 1: MID RHO E PR ...) — 구조 재질 정의마다(공용 재질 훑기 `matids` — 카드 묶음 · `_TITLE` 의 제목 줄 · 쌓인 묶음).
    // 열 재질(`*MAT_THERMAL_*` · `*MAT_T01`~`T18`)과 `*MAT_ADD_*` 는 재질이 아니다. 예전엔 `*MAT_` 블록마다 첫 데이터 줄을 Card 1 로 읽어
    // `*MAT_ADD_EROSION`(첫 칸이 같은 MID · 그 뒤가 EXCL MXPRES MNEPS)이 그 재질의 RO · E 를 덮었고 `_TITLE` 재질은 제목 줄을 Card 1 로
    // 읽어 selective 가 그 파트를 고르지 못했다(적대적 검토 11-08 P1 — 시간 간격을 못 잰 파트에 감쇠가 빠졌다). Card 1 에 RO · E · PR 가
    // 없는 꼴(NULL · RIGID · SPRING · DAMPER · VACUUM · HE_BURN — 이름 꼴)은 예전처럼 건너뛴다. 같은 MID 를 두 번 정의하면 나중 것(예전 그대로)
    const auto ms = KooRemapper::matids::scan(lines);
    for (const auto& blk : ms.blocks) {
        const std::string kw = hf_upper(hf_trim(lines[blk.keyword]));
        if (kw.find("MAT_NULL") != std::string::npos || kw.find("MAT_RIGID") != std::string::npos ||
            kw.find("MAT_SPRING") != std::string::npos || kw.find("MAT_DAMPER") != std::string::npos ||
            kw.find("MAT_VACUUM") != std::string::npos || kw.find("MAT_HE_BURN") != std::string::npos)
            continue;
        for (const auto& set : blk.sets) {
            std::string line = lines[set.card1];
            if (!line.empty() && line.back() == '\r') line.pop_back();
            MatData m;
            m.RHO = hf_parseDouble(hf_field10(line, 1));
            m.E   = hf_parseDouble(hf_field10(line, 2));
            m.PR  = hf_parseDouble(hf_field10(line, 3));
            m.valid = (m.E > 0.0 && m.RHO > 0.0);
            res.mats[set.mid] = m;
        }
    }
    return res;
}

// ============================================================
// Selective mode: find parts with element dt <= dt_target
// ============================================================

static std::vector<int> hf_findTargetParts(
    const HFParseResult& pr,
    const HFDampConfig& cfg,
    ConsoleOutput& console)
{
    // pid → minimum element dt found
    std::map<int, double> partMinDt;

    // Build pid→mid→material lookup
    // (partMid and mats already in pr)

    // Helper: get wave speed for a pid
    auto getWaveSpeed = [&](int pid, bool isShell) -> double {
        auto it = pr.partMid.find(pid);
        if (it == pr.partMid.end()) return 0.0;
        auto jt = pr.mats.find(it->second);
        if (jt == pr.mats.end()) return 0.0;
        return isShell ? hf_shellWaveSpeed(jt->second) : hf_pWaveSpeed(jt->second);
    };

    // Solid elements
    for (auto& kv : pr.solidElems) {
        int pid = kv.second.first;
        const auto& ns = kv.second.second;
        double c = getWaveSpeed(pid, false);
        if (c <= 0.0) continue;

        // Gather node positions
        Vec3d pts[8];
        bool ok = true;
        for (int i = 0; i < 8; ++i) {
            if (ns[i] == 0) { pts[i] = pts[0]; continue; } // degenerate
            auto it = pr.nodes.find(ns[i]);
            if (it == pr.nodes.end()) { ok = false; break; }
            pts[i] = it->second;
        }
        if (!ok) continue;

        double L = hf_hexMinEdge(pts);
        if (L <= 0.0) continue;
        double dt_e = cfg.tssfac * L / c;

        auto it = partMinDt.find(pid);
        if (it == partMinDt.end() || dt_e < it->second)
            partMinDt[pid] = dt_e;
    }

    // Shell elements
    for (auto& kv : pr.shellElems) {
        int pid = kv.second.first;
        const auto& ns = kv.second.second;
        double c = getWaveSpeed(pid, true);
        // COMPOSITE 셸 — 층 MID 가 파트 MID 를 덮는다(설명서). 가장 빠른 층의 파동 속도(가장 짧은 시간 간격)를 쓴다(2026-12-04)
        if (auto pm = pr.shellPlyMids.find(kv.first); pm != pr.shellPlyMids.end() && !pm->second.empty()) {
            c = 0.0;
            for (int mid : pm->second)
                if (auto jt = pr.mats.find(mid); jt != pr.mats.end()) c = std::max(c, hf_shellWaveSpeed(jt->second));
        }
        if (c <= 0.0) continue;

        Vec3d pts[4] = {};
        bool ok = true;
        // First, find node 0
        {
            auto it0 = pr.nodes.find(ns[0]);
            if (it0 == pr.nodes.end()) { ok = false; }
            else pts[0] = it0->second;
        }
        if (!ok) continue;
        for (int i = 1; i < 4; ++i) {
            if (ns[i] == 0 || ns[i] == ns[0]) { pts[i] = pts[0]; continue; } // degenerate (tria3)
            auto it = pr.nodes.find(ns[i]);
            if (it == pr.nodes.end()) { ok = false; break; }
            pts[i] = it->second;
        }
        if (!ok) continue;

        double L = hf_quadCharLen(pts);
        if (L <= 0.0) continue;
        double dt_e = cfg.tssfac * L / c;

        auto it = partMinDt.find(pid);
        if (it == partMinDt.end() || dt_e < it->second)
            partMinDt[pid] = dt_e;
    }

    // Collect PIDs where min dt <= dt_target
    std::vector<int> targetPids;
    for (auto& kv : partMinDt) {
        if (kv.second <= cfg.dtTarget) {
            targetPids.push_back(kv.first);
            char buf[128];
            snprintf(buf, sizeof(buf), "  [selective] PID=%-5d min_dt=%.3e <= %.3e → targeted",
                     kv.first, kv.second, cfg.dtTarget);
            console.println(std::string(buf));
        }
    }
    std::sort(targetPids.begin(), targetPids.end());

    // Warn about parts with unknown material
    for (auto& kv : pr.partMid) {
        if (pr.mats.find(kv.second) == pr.mats.end()) {
            char buf[80];
            snprintf(buf, sizeof(buf), "  [selective] PID=%-5d MID=%-5d unknown material, skipped",
                     kv.first, kv.second);
            console.println(std::string(buf));
        }
    }

    return targetPids;
}

// ============================================================
// Core: insert DAMPING_FREQUENCY_RANGE_DEFORM keyword
// ============================================================

int hfdamp_apply(std::vector<std::string>& lines,
                 const HFDampConfig& cfg,
                 int& maxSetId,
                 ConsoleOutput& console,
                 const std::vector<std::string>* analysis,
                 bool analysisComplete)
{
    if (cfg.dtTarget <= 0.0) {
        console.error("hfdamp: dt_target must be > 0");
        return -1;
    }
    if (cfg.cdamp <= 0.0 || cfg.cdamp > 1.0) {
        console.error("hfdamp: cdamp must be in (0, 1]");
        return -1;
    }
    if (cfg.fhighRatio < 2.0) {
        console.error("hfdamp: fhigh_ratio must be >= 2");
        return -1;
    }

    // Compute frequency band
    double fLow  = 1.0 / (2.0 * cfg.dtTarget);
    double fHigh = fLow * cfg.fhighRatio;

    char buf[256];
    snprintf(buf, sizeof(buf),
             "[hfdamp] dt_target=%.3e  FLOW=%.4E Hz  FHIGH=%.4E Hz  CDAMP=%.4f",
             cfg.dtTarget, fLow, fHigh, cfg.cdamp);
    console.println(std::string(buf));

    // Selective mode: find target PIDs
    int psid = 0; // 0 = all parts
    std::vector<int> targetPids;

    if (cfg.mode == "selective") {
        HFParseResult pr = hf_parseKFile(analysis ? *analysis : lines);
        // Update maxSetId from what we found in the file
        if (pr.maxSetId > maxSetId) maxSetId = pr.maxSetId;
        targetPids = hf_findTargetParts(pr, cfg, console);

        if (targetPids.empty() && !analysisComplete) {
            // 못 본 인클루드 안에 대상 파트가 있을 수 있다 — 그때 전체로 바꾸면 요청과 다른 덱이 조용히 나간다
            console.error("[hfdamp] Selective mode: *INCLUDE 를 다 읽지 못해 파트를 다 보지 못했다 — "
                          "전체 감쇠(PSID=0)로 바꾸지 않는다. 인클루드를 찾게 하거나 mode: global 로 주라");
            return -1;
        }
        if (!targetPids.empty() && !analysisComplete)
            console.warning("[hfdamp] Selective mode: 읽지 못한 *INCLUDE 안의 파트는 보지 않았다");
        if (targetPids.empty()) {
            console.println("[hfdamp] Selective mode: no parts found with dt <= dt_target");
            console.println("[hfdamp] Falling back to global (PSID=0)");
        } else {
            psid = ++maxSetId;
            snprintf(buf, sizeof(buf),
                     "[hfdamp] Selective mode: %d part(s) targeted → SET_PART SID=%d",
                     (int)targetPids.size(), psid);
            console.println(std::string(buf));
        }
    }

    // Build the keyword lines to insert
    std::vector<std::string> insert;

    // --- SET_PART_LIST for selective mode ---
    if (psid > 0) {
        insert.push_back("*SET_PART_LIST_TITLE");
        snprintf(buf, sizeof(buf), "HFDamp parts (dt<=%g)", cfg.dtTarget);
        insert.push_back(std::string(buf));
        insert.push_back(hf_fmtInt10(psid)); // SID on its own line
        // PIDs: 8 per line, 10-char fields
        std::string pidLine;
        for (int i = 0; i < (int)targetPids.size(); ++i) {
            pidLine += hf_fmtInt10(targetPids[i]);
            if ((i+1) % 8 == 0 || i+1 == (int)targetPids.size()) {
                insert.push_back(pidLine);
                pidLine.clear();
            }
        }
        insert.push_back("$");
    }

    // --- DAMPING_FREQUENCY_RANGE_DEFORM ---
    insert.push_back("*DAMPING_FREQUENCY_RANGE_DEFORM");
    insert.push_back("$#     CDAMP          FLOW         FHIGH          PSID            PIDREL        IFLG      ICARD2");
    // Card 1: CDAMP FLOW FHIGH PSID (blank) PIDREL IFLG ICARD2
    // 10-char fields
    snprintf(buf, sizeof(buf), "%10.4E%10.4E%10.4E%10d%10s%10d%10d%10d",
             cfg.cdamp, fLow, fHigh, psid, "", 0, 0, 0);
    insert.push_back(std::string(buf));

    // 주 덱의 **첫** *END 앞에 — 예전엔 마지막 *END 앞이라 *END 가 둘인 덱에서 LS-DYNA 가 이 감쇠 카드를 읽지 않았다(셋째 묶음)
    KooRemapper::widenGeneratedCards(insert, KooRemapper::deckFieldWidth(lines));   // LONG 덱이면 새 카드도 20 칸으로(2026-11-22)
    const size_t endAt = KooRemapper::deckscan::firstEndLine(lines);
    const int endIdx = endAt < lines.size() ? static_cast<int>(endAt) : -1;

    if (endIdx < 0) {
        // No *END found: append at end
        lines.insert(lines.end(), insert.begin(), insert.end());
        lines.push_back("*END");
    } else {
        lines.insert(lines.begin() + endIdx, insert.begin(), insert.end());
    }

    return 0;
}

// ============================================================
// Standalone command: runHFDamp
// ============================================================

int runHFDamp(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("hfdamp", tabLine));
            return 1;
        }
    }
    KooRemapper::YamlIn f(yamlFile);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!f.is_open()) {
        console.error(f.error().empty() ? "Cannot open config: " + yamlFile : f.error());
        return 1;
    }
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다

    // Determine config directory for relative path resolution
    std::string configDir;
    {
        size_t sl = yamlFile.find_last_of("/\\");
        if (sl != std::string::npos) configDir = yamlFile.substr(0, sl);
    }
    auto resolvePath = [&](const std::string& p) -> std::string {
        return KooRemapper::yamlResolvePath(configDir, p);   // YAML 폴더 기준(절대 경로는 그대로)
    };

    std::string modelFile, outputFile;
    HFDampConfig cfg;
    // D12(2026-12-03) — 아는 키 표(아래 분기가 읽는 그대로). 모르는 키는 경고 한 줄 · rc 그대로
    KooRemapper::YamlKeyGuard keyGuard("hfdamp", {"model", "output", "dt_target", "cdamp", "fhigh_ratio", "mode", "tssfac"});

    std::string line;
    while (std::getline(f, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        std::string t = hf_trim(line);
        if (t.empty() || t[0] == '#') continue;

        size_t colon = t.find(':');
        if (colon == std::string::npos) continue;
        std::string key = hf_trim(t.substr(0, colon));
        if (auto m = keyGuard.check(key); !m.empty()) console.warning(m);   // D12
        // 예전엔 find('#') 로 따옴표 안 # 까지 잘랐고 따옴표도 떼지 않았다 (mode: "selective" → 조용히 global)
        std::string val = hf_stripQuotes(hf_trim(KooRemapper::yamlStripComment(t.substr(colon + 1))));
        // 수 칸은 값 전체가 수일 때만 받는다(사용자 결정 Q3 · U4 — 못 읽으면 「<키> 를 수로 읽지 못했다」 rc 1). 예전엔 둘레의 말없는
        //   catch(...) 가 못 읽은 값을 버리고 std::stod 가 앞머리 수만 읽었다(「1,5」 → 1 · rc 0). 빈 값은 글 칸에서만 「안 준 것」 이고
        //   수 칸의 빈 값(`cdamp:`)은 rc 1 이다(2026-12-13 결정 「사람이 손으로 쓴 YAML 의 key:(값 빠뜨림)는 rc 1」)
        if (val.empty() && (key == "model" || key == "output" || key == "mode")) continue;

        if      (key == "model")        modelFile       = val;
        else if (key == "output")       outputFile      = val;
        else if (key == "dt_target")    cfg.dtTarget    = KooRemapper::yamlReal("dt_target", val);
        else if (key == "cdamp")        cfg.cdamp       = KooRemapper::yamlReal("cdamp", val);
        else if (key == "fhigh_ratio")  cfg.fhighRatio  = KooRemapper::yamlReal("fhigh_ratio", val);
        else if (key == "mode")         cfg.mode        = val;
        else if (key == "tssfac")       cfg.tssfac      = KooRemapper::yamlReal("tssfac", val);
    }

    if (modelFile.empty())  { console.error("hfdamp: 'model' not specified");     return 1; }
    if (outputFile.empty()) { console.error("hfdamp: 'output' not specified");    return 1; }
    if (cfg.dtTarget <= 0.0){ console.error("hfdamp: 'dt_target' not specified"); return 1; }

    std::string modelPath = resolvePath(modelFile);
    std::string outPath   = resolvePath(outputFile);
    // ★쓰기 관문(2026-11-07 · output_guard) — 쓸 파일이 설정 · 모델 · 그 인클루드와 같은 파일이면 열기 전에 거절한다
    if (KooRemapper::output_guard::refuse("hfdamp", {outPath}, KooRemapper::output_guard::configAndModel(yamlFile, modelPath), console)) return 1;

    // Read model
    std::vector<std::string> lines;
    {
        std::ifstream mf(modelPath);
        if (!mf.is_open()) { console.error("Cannot open model: " + modelPath); return 1; }
        KooRemapper::yamlSkipBOM(mf);   // 맨 앞 BOM 은 건너뛴다(주 덱 리더와 같다) — 산출에 싣지 않는다
        std::string ln;
        while (std::getline(mf, ln)) {
            if (!ln.empty() && ln.back() == '\r') ln.pop_back();
            lines.push_back(ln);
        }
    }

    console.println("[hfdamp] Model  : " + modelPath);
    console.println("[hfdamp] Output : " + outPath);
    // 자립 경로의 창구(P0-6). assemble 경로는 ModelAssembler::loadBaseModel 이 이미 읽고 말한다 —
    // 그쪽은 `hfdamp_apply` 를 rawLines_ 로 부르므로 여기와 겹치지 않는다.
    // 인클루드 닫힘을 읽어 그 안의 세트 번호까지 센다(2026-10-16) — 못 본 자리만 말한다.
    const auto inclClosure = KooRemapper::include_closure::read(modelPath, lines);
    KooRemapper::ids::warnGaps(console, inclClosure, "그 안의 *SET_PART 번호와 겹쳐 발급할 수 있습니다");
    console.println("[hfdamp] Mode   : " + cfg.mode);

    // Find max set ID in file (handles both plain and _TITLE variants) — 주 덱과 인클루드 파일마다 같은 훑기
    auto scanMaxSetId = [](const std::vector<std::string>& lines) {
        int maxSetId = 0;
        bool inSetSection = false;
        bool setHasTitle  = false;
        for (auto& l : lines) {
            std::string kw = hf_upper(hf_trim(l));
            if (!l.empty() && l[0] == '*') {
                if (kw.substr(0,4) == "*SET") {
                    inSetSection = true;
                    setHasTitle  = (kw.find("_TITLE") != std::string::npos);
                } else {
                    inSetSection = false;
                }
                continue;
            }
            if (!inSetSection || l[0] == '$') continue;
            if (setHasTitle) {
                setHasTitle = false; // skip title line, read SID on next iteration
                continue;
            }
            try {
                int sid = std::stoi(hf_trim(l));
                if (sid > maxSetId) maxSetId = sid;
            } catch (...) {}
            inSetSection = false;
        }
        return maxSetId;
    };
    int maxSetId = KooRemapper::ids::maxOverClosure(lines, inclClosure, scanMaxSetId);

    // Apply damping — 선택형은 인클루드 닫힘을 펼친 줄에서 파트를 본다(키워드는 주 덱에 넣는다)
    std::vector<std::string> flat;
    if (!inclClosure.files.empty()) flat = KooRemapper::include_closure::flatten(lines, modelPath, inclClosure);
    int rc = hfdamp_apply(lines, cfg, maxSetId, console, inclClosure.files.empty() ? nullptr : &flat,
                          inclClosure.complete());
    // `hfdamp_apply` 는 거절을 −1 로 알린다 — 그대로 돌려주면 셸이 255 로 받는다(2026-10-16 실측). 다른 op 처럼 1 이다.
    if (rc != 0) return 1;

    // Write output
    KooRemapper::DeckWriter out_w(outPath, KooRemapper::deck_newline::detect(modelPath));
    if (!out_w.ok()) { console.error("Cannot write output: " + outPath); return 1; }
    std::ostream& out = out_w.stream();
    for (auto& l : lines) out << l << "\n";
    out_w.close();

    console.println("[hfdamp] Done   -> " + outPath);
    return 0;
}
