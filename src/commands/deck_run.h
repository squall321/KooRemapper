// 덱의 해석 설정 읽기 — 종료 시간 · 시간 간격 칸 · d3plot 간격 · 가장 빠른 초기 속도(modelmeta JSON 의 model.run 칸)
#pragma once

#include "kw_util.h"

#include <cmath>
#include <limits>
#include <string>
#include <vector>

namespace KooRemapper {
namespace deckrun {

// 왜 이 단위가 있나 (2026-12-26). 덱 요지가 「몇 단계를 풀어야 하나 · 얼마나 빨리 떨어지나」 를 말하려면 종료 시간과 초기 속도의 값이 있어야 한다.
// 키워드 수(info)로는 카드가 있다는 것만 안다. 값은 덱에 적힌 그대로다 — `&변수` 처럼 수로 읽지 못한 칸은 지어내지 않고 글을 싣는다(unread).
// 같은 카드가 여럿이면 뒤의 것이다. 배우는 자리가 없는 칸(각속도 · 국소 좌표계)은 vector 가 아니라 표지로만 싣는다.
struct Run {
    bool hasEnd = false, hasStep = false, hasPlot = false;
    double end = 0, tssfac = 0, dt2ms = 0, plot = 0;
    // 종료 단계 · d3plot 의 곡선(LCDT)과 장 수(NPLTC — 있으면 DT 대신 종료 시간 ÷ NPLTC, Vol_I 16-35). 카드가 없거나 못 읽으면 NaN(JSON 은 null)
    double endcyc = std::numeric_limits<double>::quiet_NaN(), lcdt = endcyc, npltc = endcyc;
    double imflag = endcyc;                // *CONTROL_IMPLICIT_GENERAL 의 IMFLAG(0 · 6 은 양해다 — 카드가 있다고 음해가 아니다, Vol_I 12-319). 카드가 없으면 NaN
    int velocityCards = 0;                 // 0 이 아닌 속도를 적은 줄의 수
    double v[3] = {0, 0, 0};               // 크기가 가장 큰 것
    std::string velocityKeyword;
    bool local = false, spin = false;      // 그 줄이 국소 좌표계(ICID)를 쓰나 · 0 이 아닌 각속도가 하나라도 있나
    bool mixed = false;                    // 방향이 10° 넘게 다른 속도가 함께 있나(국소 좌표계와 전역이 섞여도) — v 하나로 덱의 움직임을 말할 수 없다
    std::vector<std::string> unread;
};

inline Run read(const std::vector<std::string>& L) {
    Run r;
    double way[3] = {0, 0, 0}, wayFrame = 0;      // 처음 나온 속도의 단위 방향과 좌표계
    const int deckFw = deckFieldWidth(L);
    auto number = [&](const std::string& kw, const std::string& line, int w, int i, const char* name, double& out) {
        const std::string t = kw_cardCell(line, w, i);
        if (t.empty()) { out = 0; return true; }
        if (cards::wholeReal(t, out) && std::isfinite(out)) return true;
        out = 0;
        if (r.unread.size() < 8) r.unread.push_back(kw + " " + name + " " + t);
        return false;
    };
    for (size_t i = 0; i < L.size(); ++i) {
        if (!kw_isKeyword(L[i])) continue;
        const char c = static_cast<char>(std::toupper(static_cast<unsigned char>(L[i][1])));
        if (c == 'E' && kw_upper(kw_trim(L[i])) == "*END") break;       // LS-DYNA 는 여기서 멈춘다 — 뒤의 카드는 없는 것이다
        if (c != 'C' && c != 'D' && c != 'I' && c != 'P') continue;
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(L[i]));
        const bool velocity = kw.rfind("*INITIAL_VELOCITY", 0) == 0 || kw == "*PART_INERTIA";
        if (!velocity && kw != "*CONTROL_TERMINATION" && kw != "*CONTROL_TIMESTEP" && kw != "*DATABASE_BINARY_D3PLOT" && kw != "*CONTROL_IMPLICIT_GENERAL") continue;
        const int w = kw_cardWidth(L[i], deckFw);
        std::vector<const std::string*> cards;
        size_t j = i + 1;
        for (; j < L.size() && !kw_isKeyword(L[j]); ++j) {
            const size_t g = L[j].find_first_not_of(" \t");
            if (g == std::string::npos || L[j][g] != '$') cards.push_back(&L[j]);
        }
        while (!cards.empty() && kw_trim(*cards.back()).empty()) cards.pop_back();
        i = j - 1;
        const std::string none;
        const std::string& first = cards.empty() ? none : *cards[0];
        auto also = [&](int cell, const char* name, double& out) { if (!number(kw, first, w, cell, name, out)) out = std::numeric_limits<double>::quiet_NaN(); };
        // 속도 한 줄 — vx 부터 세 칸이 속도, from ~ to 가 각속도, frame 은 국소 좌표계(ICID)의 번호
        auto take = [&](const std::string& line, int vx, int from, int to, double frame) {
            double v[3], turn = 0;
            bool ok = true;
            for (int q = 0; q < 3; ++q) ok = number(kw, line, w, vx + q, q == 0 ? "VX" : q == 1 ? "VY" : "VZ", v[q]) && ok;
            if (!ok) return;
            for (int q = from; q < to; ++q) { double t = 0; number(kw, line, w, q, "각속도", t); turn = std::max(turn, std::fabs(t)); }
            r.spin = r.spin || turn > 0;
            const double size = v[0] * v[0] + v[1] * v[1] + v[2] * v[2];
            if (!(size > 0)) return;
            const double len = std::sqrt(size);
            if (r.velocityCards++ == 0) { for (int q = 0; q < 3; ++q) way[q] = v[q] / len; wayFrame = frame; }
            else if (frame != wayFrame || (v[0] * way[0] + v[1] * way[1] + v[2] * way[2]) / len < 0.985) r.mixed = true;
            if (size <= r.v[0] * r.v[0] + r.v[1] * r.v[1] + r.v[2] * r.v[2]) return;
            for (int q = 0; q < 3; ++q) r.v[q] = v[q];
            r.velocityKeyword = kw;
            r.local = frame != 0;
        };
        if (kw == "*CONTROL_TERMINATION") {
            r.hasEnd = number(kw, first, w, 0, "ENDTIM", r.end);
            also(1, "ENDCYC", r.endcyc);
        } else if (kw == "*CONTROL_TIMESTEP") {
            const bool a = number(kw, first, w, 1, "TSSFAC", r.tssfac), b = number(kw, first, w, 4, "DT2MS", r.dt2ms);
            r.hasStep = a && b;
        } else if (kw == "*CONTROL_IMPLICIT_GENERAL") {
            also(0, "IMFLAG", r.imflag);
        } else if (kw == "*DATABASE_BINARY_D3PLOT") {
            r.hasPlot = number(kw, first, w, 0, "DT", r.plot);
            also(1, "LCDT", r.lcdt);
            also(3, "NPLTC", r.npltc);
        } else if (kw == "*PART_INERTIA") {
            // 파트마다 다섯 줄(제목 · PID · XC YC ZC TM IRCS · IXX … · VTX VTY VTZ VRX VRY VRZ), IRCS 가 1 이면 한 줄 더(Vol_I 37-8). 속도는 전역 좌표다
            for (size_t k = 0; k + 4 < cards.size();) {
                double ircs = 0;
                number(kw, *cards[k + 2], w, 4, "IRCS", ircs);
                take(*cards[k + 4], 0, 3, 6, 0);
                k += ircs == 1 ? 6 : 5;
            }
        } else {
            // 카드 꼴(Vol_I 28-121 ~ 130) — _GENERATION 은 두 줄 하나(VX 는 넷째 칸), _NODE · _RIGID_BODY 는 줄마다(VX 는 둘째 칸), 맨 카드는 둘째 줄의 첫 칸
            const bool gen = kw == "*INITIAL_VELOCITY_GENERATION", rows = kw == "*INITIAL_VELOCITY_NODE" || kw == "*INITIAL_VELOCITY_RIGID_BODY";
            if (!gen && !rows && kw != "*INITIAL_VELOCITY") continue;
            const size_t step = gen ? 2 : 1, from = gen || rows ? 0 : 1, to = gen || rows ? cards.size() : std::min<size_t>(cards.size(), 2);
            for (size_t k = from; k < to; k += step) {
                double frame = 0;
                number(kw, gen || rows ? *cards[k] : *cards[0], w, gen || rows ? 7 : 4, "ICID", frame);
                const int vx = gen ? 3 : rows ? 1 : 0;
                take(*cards[k], vx, gen ? 2 : vx + 3, gen ? 3 : vx + 6, frame);
            }
        }
    }
    return r;
}

}  // namespace deckrun
}  // namespace KooRemapper
