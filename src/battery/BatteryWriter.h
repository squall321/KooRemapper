#pragma once
// =============================================================
// BatteryWriter.h — K-file formatting utilities for battery
// =============================================================
// All output routines write to a std::ostream (usually ostringstream
// that feeds into the final K-file).
// Units: t/mm/s throughout (MPa, N, ton).
// =============================================================

#include "parser/ElementCardLayout.h"   // realFieldWidth — 칸 폭 정본
#include "commands/kw_util.h"   // kw_realKeep · kw_realNear — 실수 칸의 값을 지킨다
#include <algorithm>
#include <array>
#include <limits>
#include <ostream>
#include <string>
#include <vector>
#include <utility>
#include <cstdio>

// Knowledge graph (lat.md):
//   @lat: [[modules/battery]]

namespace bat {

// ── Fixed-width field helpers ──────────────────────────────────

// Right-aligned integer in width-char field
inline std::string iField(int v, int w = 10) {
    char buf[32];
    snprintf(buf, sizeof(buf), "%*d", w, v);
    return std::string(buf);
}

// Right-aligned float in 10-char field (scientific notation)
inline std::string fField(double v, int w = 10) {
    char buf[32];
    snprintf(buf, sizeof(buf), "%*g", w, v);
    // If it doesn't fit, use scientific
    if ((int)std::string(buf).size() > w) {
        snprintf(buf, sizeof(buf), "%*.4E", w, v);
    }
    return std::string(buf);
}

// Force scientific notation in 10-char field: e.g. "2.7000E-09"
inline std::string sciField(double v, int w = 10) {
    char buf[32];
    snprintf(buf, sizeof(buf), "%*.4E", w, v);
    return std::string(buf);
}

// Right-aligned float in 10-char field, general notation
inline std::string fldG(double v) { return fField(v, 10); }
inline std::string fldI(int v)    { return iField(v, 10); }
inline std::string fldS(double v) { return sciField(v, 10); }

// 사용자가 줄 수 있는 값의 칸 — fmt 의 글자가 같은 값이면 그대로, 아니면 값을 지키는 표기(고정 소수는 GPa 의 E 0.03 을 0.0 으로 만들었다 · 2026-12-23)
inline std::string keepF(double v, const char* fmt) { return kw_realKeep(v, fmt); }

// Write comment header for a section
inline void writeComment(std::ostream& out, const std::string& text) {
    out << "$\n$ --- " << text << " ---\n$\n";
}

// 파우치 세그먼트를 모두 바깥을 보게 적는다(2026-12-24) — 압력은 법선의 반대로 누르고(Vol_I 그림 33-12) *AIRBAG 의 세그먼트도 바깥을 봐야 한다(Vol_I
//   *AIRBAG 비고). 전엔 세트를 통째로만 뒤집거나 안쪽을 보게 적어, 마주 보는 두 면의 압력이 한쪽으로 걸렸다. 파우치는 볼록하다 — 상자의 중심에서 본다
template <class Pos>
inline void writeOutwardSegments(std::ostream& out, const std::vector<std::array<int, 4>>& segs, Pos pos) {
    double lo[3], hi[3];
    for (int a = 0; a < 3; ++a) { lo[a] = std::numeric_limits<double>::max(); hi[a] = -lo[a]; }
    for (const auto& s : segs)
        for (int n : s) {
            const auto p = pos(n);
            const double v[3] = {p.x, p.y, p.z};
            for (int a = 0; a < 3; ++a) { lo[a] = v[a] < lo[a] ? v[a] : lo[a]; hi[a] = v[a] > hi[a] ? v[a] : hi[a]; }
        }
    for (auto s : segs) {
        const auto p1 = pos(s[0]), p2 = pos(s[1]), p3 = pos(s[2]), p4 = pos(s[3]);
        const double ux = p3.x - p1.x, uy = p3.y - p1.y, uz = p3.z - p1.z, vx = p4.x - p2.x, vy = p4.y - p2.y, vz = p4.z - p2.z;   // 두 대각선
        const double cx = (p1.x + p2.x + p3.x + p4.x) / 4 - (lo[0] + hi[0]) / 2, cy = (p1.y + p2.y + p3.y + p4.y) / 4 - (lo[1] + hi[1]) / 2,
                     cz = (p1.z + p2.z + p3.z + p4.z) / 4 - (lo[2] + hi[2]) / 2;
        if ((uy * vz - uz * vy) * cx + (uz * vx - ux * vz) * cy + (ux * vy - uy * vx) * cz < 0.0) { std::swap(s[0], s[1]); std::swap(s[2], s[3]); }
        out << iField(s[0]) << iField(s[1]) << iField(s[2]) << iField(s[3]) << "\n";
    }
}

// Write a blank keyword separator
inline void writeSeparator(std::ostream& out) {
    out << "$\n";
}

// ── Common keyword builders ────────────────────────────────────

// *PART  (no title variant — always outputs title line)
// PID SID MID EOSID HGID GRAV ADPOPT TMID
inline void writePart(std::ostream& out,
                      const std::string& title,
                      int pid, int sid, int mid,
                      int hgid = 0, int tmid = 0) {
    out << "*PART\n"
        << title << "\n"
        << iField(pid) << iField(sid) << iField(mid)
        << iField(0)   // EOSID
        << iField(hgid)
        << iField(0)   // GRAV
        << iField(0)   // ADPOPT
        << iField(tmid) << "\n";
}

// *SECTION_SHELL
// Card 1: SID  ELFORM  SHRF  NIP  PROPT  QR/IRID  ICOMP  SETYP
// Card 2: T1   T2      T3    T4
inline void writeSectionShell(std::ostream& out,
                               int sid, int elform, double thick,
                               int nip = 5, double shrf = 0.8333) {
    out << "*SECTION_SHELL\n"
        << iField(sid) << iField(elform)
        << fldG(shrf)  << iField(nip)
        << iField(1)   << iField(0) << iField(0) << iField(1) << "\n"   // PROPT=1 QR=0 ICOMP=0 SETYP=1
        << fldG(thick) << fldG(thick) << fldG(thick) << fldG(thick) << "\n";
}

// *SECTION_SOLID  SID ELFORM AET
inline void writeSectionSolid(std::ostream& out, int sid, int elform = 1) {
    out << "*SECTION_SOLID\n"
        << iField(sid) << iField(elform) << "\n";
}

// *SECTION_TSHELL  SID ELFORM SHRF NIP
inline void writeSectionTshell(std::ostream& out,
                                int sid, int elform = 1, int nip = 3) {
    out << "*SECTION_TSHELL\n"
        << iField(sid) << iField(elform)
        << fldG(0.8333) << iField(nip) << "\n";
}

// *HOURGLASS  HGID IHQ QH
inline void writeHourglass(std::ostream& out, int hgid, int ihq, double qh) {
    out << "*HOURGLASS\n"
        << iField(hgid) << iField(ihq) << fldG(qh) << "\n";
}

// Write *NODE block header
inline void writeNodeHeader(std::ostream& out) {
    out << "*NODE\n"
        << "$#   nid               x               y               z\n";
}

// Write a single node line. `fw` = 덱의 정수 칸 폭(8 표준 · 10 i10 · 20 long — `deckFieldWidth`).
// ⚠ 예전에는 `%8d` 로 박혀 있어 i10 덱에 8칸 노드를 끼웠다(i10 폭 훑기 실측 — cclip). 좌표 칸은 long 이면
//   20 으로 같이 넓어진다(`realFieldWidth`).
inline void writeNode(std::ostream& out, int nid, double x, double y, double z, int fw = 8) {
    const int rw = KooRemapper::realFieldWidth(fw);
    char buf[256];
    snprintf(buf, sizeof(buf), "%*d%*.6f%*.6f%*.6f\n", fw, nid, rw, x, rw, y, rw, z);
    out << buf;
}

// Write *ELEMENT_SHELL header
inline void writeShellHeader(std::ostream& out) {
    out << "*ELEMENT_SHELL\n"
        << "$#   eid     pid      n1      n2      n3      n4\n";
}

// Write a single SHELL element. `fw` = 덱의 정수 칸 폭(위 `writeNode` 와 같은 까닭).
inline void writeShell(std::ostream& out, int eid, int pid,
                        int n1, int n2, int n3, int n4, int fw = 8) {
    char buf[256];
    snprintf(buf, sizeof(buf), "%*d%*d%*d%*d%*d%*d\n",
             fw, eid, fw, pid, fw, n1, fw, n2, fw, n3, fw, n4);
    out << buf;
}

// Write *ELEMENT_SOLID header
inline void writeSolidHeader(std::ostream& out) {
    out << "*ELEMENT_SOLID\n"
        << "$#   eid     pid      n1      n2      n3      n4"
           "      n5      n6      n7      n8\n";
}

// Write a single SOLID (HEX8) element
inline void writeSolid(std::ostream& out, int eid, int pid,
                        int n1, int n2, int n3, int n4,
                        int n5, int n6, int n7, int n8, int fw = 8) {
    char buf[256];
    snprintf(buf, sizeof(buf),
             "%*d%*d%*d%*d%*d%*d%*d%*d%*d%*d\n",
             fw, eid, fw, pid, fw, n1, fw, n2, fw, n3, fw, n4, fw, n5, fw, n6, fw, n7, fw, n8);
    out << buf;
}

// Write *ELEMENT_TSHELL header
inline void writeTshellHeader(std::ostream& out) {
    out << "*ELEMENT_TSHELL\n"
        << "$#   eid     pid      n1      n2      n3      n4"
           "      n5      n6      n7      n8\n";
}
// TSHELL connectivity same format as SOLID
inline void writeTshell(std::ostream& out, int eid, int pid,
                         int n1, int n2, int n3, int n4,
                         int n5, int n6, int n7, int n8) {
    writeSolid(out, eid, pid, n1, n2, n3, n4, n5, n6, n7, n8);
}

// *SET_NODE_LIST_TITLE  SID, then 8 NIDs per line (0-padded)
void writeSetNodeList(std::ostream& out, int sid,
                      const std::string& title,
                      const std::vector<int>& nids);

// *SET_PART_LIST_TITLE  SID, then 8 PIDs per line
void writeSetPartList(std::ostream& out, int sid,
                      const std::string& title,
                      const std::vector<int>& pids);

// 하중 곡선이 끝까지 붙드는 값의 마지막 시간 — 하중 · 운동 곡선은 끝점 뒤에서 0 이다(Vol_I 17-100 비고 5). 끝점을 해석 끝에 두면 해석을 늘리거나 더 긴
//   덱에 얹었을 때 하중이 사라진다. 이 곡선들은 다시 나누지 않아(LCINT 는 재질의 곡선에만 — Vol_I 12-527) 끝점이 멀어도 앞의 점이 뭉개지지 않는다
inline double farEnd(double tEnd) { return std::max(1.0e20, 10.0 * tEnd); }

// *DEFINE_CURVE_TITLE  LCID, then (time, value) pairs
void writeDefineCurve(std::ostream& out, int lcid,
                      const std::string& title,
                      const std::vector<std::pair<double,double>>& pts);

} // namespace bat
