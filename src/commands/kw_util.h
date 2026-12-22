#pragma once
// ============================================================
// kw_util.h — Common LS-DYNA keyword file manipulation utilities
// Used by multiple command implementations.
// All functions are inline to keep this header-only.
// ============================================================

#include <string>
#include <vector>
#include <algorithm>
#include <cctype>
#include <sstream>
#include <cstdio>
#include <cmath>
#include <cstdlib>
#include <cstring>

#include "parser/DeckScan.h"   // isKeywordLine · firstEndLine — 리더와 같은 1열 키워드 규칙
#include "parser/ElementCardLayout.h"   // deckFieldWidth · keywordFieldWidth — 칸 폭의 정본

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]

// ---------------------------------------------------------------------------
// String helpers
// ---------------------------------------------------------------------------

inline std::string kw_trim(const std::string& s) {
    size_t a = s.find_first_not_of(" \t\r\n");
    if (a == std::string::npos) return "";
    size_t b = s.find_last_not_of(" \t\r\n");
    return s.substr(a, b - a + 1);
}

inline std::string kw_upper(const std::string& s) {
    std::string r = s;
    std::transform(r.begin(), r.end(), r.begin(),
                   [](unsigned char c){ return (char)std::toupper(c); });
    return r;
}

// 키워드 줄 — 리더 · LS-DYNA 와 같은 1열 규칙(`*` 가 1열 · 그다음 글자 — Vol_I 17940 · `deckscan::isKeywordLine`). 들여쓴 `*` 줄은
// 앞 블록의 데이터다(`*COMMENT` 글 속의 「  *END」 가 덱을 끝내지 않는다 · 2026-11-08). 아래 걸음은 다 이것으로 키워드를 가른다
inline bool kw_isKeyword(const std::string& line) { return KooRemapper::deckscan::isKeywordLine(line); }

// Split a line into 10-character fixed-width tokens (trimmed)
// ⚠ LS-DYNA 규칙 — 줄에 쉼표가 있으면 **자유 형식**이다(칸 폭이 아니라 쉼표로 가른다). 예전엔 10칸으로만 잘라
//   접촉 Card 1 `1,3,3,3`(PID 1 대 PID 3)을 「SET_SEGMENT 1 · SSTYP 0」 으로, Card 2 `0.3,0.2` 의 FD 를 0 으로 읽었다(10-23 실측).
// `w` — 칸 폭. LONG(20 칸) 덱의 카드는 20 으로 준다(2026-11-22). 쉼표 줄은 폭과 상관없이 자유형식이다.
inline std::vector<std::string> kw_tok10(const std::string& s, int w = 10) {
    std::vector<std::string> toks;
    if (s.find(',') != std::string::npos) {
        std::string cur;
        for (char c : s) {
            if (c == ',') { toks.push_back(kw_trim(cur)); cur.clear(); }
            else cur += c;
        }
        toks.push_back(kw_trim(cur));
        return toks;
    }
    for (int i = 0; i < (int)s.size(); i += w)
        toks.push_back(kw_trim(s.substr(i, std::min(w, (int)s.size()-i))));
    return toks;
}

// ---------------------------------------------------------------------------
// Real-number fields — 값을 바꾸지 않는 표기
// ---------------------------------------------------------------------------

// w 칸에 들어가는 실수 표기. 값을 그대로 돌려주는 가장 짧은 표기를 먼저 고르고, 그것이 칸을 넘으면 칸 안에서 가장
// 정밀한 것을 고른다(오른쪽 맞춤). 예전 카드 쓰기는 `%10.2f` · `%10.3g` 라 마찰 0.125 → 0.13 · 시각 0.0005 → 0.00 ·
// 파손 응력 123.456 → 123 으로 **조용히 바꿨다**.
inline std::string kw_real(double v, int w = 10) {
    char buf[64];
    if (!std::isfinite(v)) { snprintf(buf, sizeof(buf), "%*g", w, v); return buf; }
    std::string s;
    for (int p = 1; p <= 17; ++p) {
        snprintf(buf, sizeof(buf), "%.*g", p, v);
        if (std::strtod(buf, nullptr) == v) { s = buf; break; }
    }
    if ((int)s.size() > w) {
        for (int p = 16; p >= 1; --p) {
            snprintf(buf, sizeof(buf), "%.*g", p, v);
            if ((int)std::strlen(buf) <= w) { s = buf; break; }
        }
    }
    // 실수 칸이라는 표시 — 점이나 지수가 없으면 점을 붙인다("1" → "1.").
    if (s.find_first_of(".eE") == std::string::npos && (int)s.size() < w) s += ".";
    return std::string(w - std::min<int>(w, (int)s.size()), ' ') + s;
}

// 예전 형식으로 쓴 글자를 다시 읽어 **같은 값이면 그 글자**를 쓴다 — 0.2 · 1.0 같은 흔한 값은 바이트가 그대로다(골든).
// 값이 바뀌는 경우에만 `kw_real`.
inline std::string kw_realKeep(double v, const char* legacyFmt, int w = 10) {
    char buf[64];
    snprintf(buf, sizeof(buf), legacyFmt, v);
    if ((int)std::strlen(buf) == w && std::strtod(buf, nullptr) == v) return buf;
    return kw_real(v, w);
}

// ---------------------------------------------------------------------------
// Fixed-width field manipulation
// ---------------------------------------------------------------------------

// 자유 형식(쉼표) 줄을 10칸 고정폭 줄로 바꾼다 — 칸을 고치기 전에. 10칸을 넘는 수는 값을 지키는 가장 정밀한 표기로.
inline std::string kw_fixedFromFree(const std::string& line, int width = 10) {
    std::string out;
    for (const std::string& t : kw_tok10(line)) {
        std::string v = t;
        if ((int)v.size() > width) {
            char* end = nullptr;
            const double d = std::strtod(v.c_str(), &end);
            if (end && *end == '\0') v = kw_trim(kw_real(d, width));
        }
        if ((int)v.size() > width) v = v.substr(0, width);
        out += std::string(width - (int)v.size(), ' ') + v;
    }
    return out;
}

// Set a fixed-width field at [pos, pos+width) in a line (right-aligned)
// ⚠ 자유 형식(쉼표) 줄이면 먼저 고정폭으로 바꾼다 — 칸 위치에 그대로 쓰면 쉼표 줄이 깨진다.
inline std::string kw_setField(const std::string& line, int pos, int width,
                                const std::string& val) {
    std::string r = line.find(',') != std::string::npos ? kw_fixedFromFree(line, width) : line;
    while ((int)r.size() < pos + width) r += ' ';
    std::string v = val;
    if ((int)v.size() > width) v = v.substr(v.size() - width);
    r.replace(pos, width, std::string(width - (int)v.size(), ' ') + v);
    return r;
}

// 10 칸 카드(접촉 · 세트 · *CONTROL · *SECTION …)의 칸 폭 — LONG(덱 `LONG=Y` · 키워드 끝 `+`)에서만 20 이고 I10 · `%` · `-` 는 10 그대로다
// (Vol_I 2-29 · 2-30). `deckFw` 는 `deckFieldWidth(lines)`.
// ⚠ 이 파일의 카드 고치는 함수들은 예전에 늘 10 칸 자리에 써서 LONG 덱의 *CONTROL_* · *SECTION_SHELL 을 rc 0 으로 깨뜨렸다(2026-12-22)
inline int kw_cardWidth(const std::string& keywordLine, int deckFw) {
    return KooRemapper::keywordFieldWidth(keywordLine, deckFw) >= 20 ? 20 : 10;
}

// ---------------------------------------------------------------------------
// Keyword block operations
// ---------------------------------------------------------------------------

// Remove all blocks whose keyword line starts with keyword (case-insensitive)
inline std::vector<std::string> kw_removeKeyword(
        const std::vector<std::string>& lines, const std::string& keyword) {
    std::vector<bool> rm(lines.size(), false);
    std::string kwUp = kw_upper(keyword);
    for (int i = 0; i < (int)lines.size(); ) {
        std::string up = kw_upper(kw_trim(lines[i]));
        if (!kw_isKeyword(lines[i]) || up.rfind(kwUp, 0) != 0) { ++i; continue; }
        int end = i + 1;
        while (end < (int)lines.size()) {
            if (kw_isKeyword(lines[end])) break;
            ++end;
        }
        for (int k = i; k < end; ++k) rm[k] = true;
        i = end;
    }
    std::vector<std::string> out;
    for (size_t i = 0; i < lines.size(); ++i) if (!rm[i]) out.push_back(lines[i]);
    return out;
}

// Remove *DEFINE_CURVE blocks where SIDR field (toks[1]) == 1 (DR load curves)
// Modifies lines in place; returns number of curves removed
inline int kw_removeDrCurves(std::vector<std::string>& lines) {
    int removed = 0;
    const int deckFw = KooRemapper::deckFieldWidth(lines);
    std::vector<bool> rm(lines.size(), false);
    for (int i = 0; i < (int)lines.size(); ) {
        std::string up = kw_upper(kw_trim(lines[i]));
        if (!kw_isKeyword(lines[i]) || up.rfind("*DEFINE_CURVE", 0) != 0) { ++i; continue; }
        const bool hasTitle = (up.find("_TITLE") != std::string::npos);
        // 둘째 칸이 SIDR 인 꼴만 — 예전엔 *DEFINE_CURVE_TRIM 의 TCTYPE 1(도려내기 곡선)도 DR 곡선으로 지웠다
        std::string kind = KooRemapper::deckscan::kwBare(KooRemapper::deckscan::keywordToken(lines[i])).substr(13);
        if (hasTitle) kind = kind.substr(0, kind.rfind("_TITLE"));
        if (!kind.empty() && kind != "_FUNCTION" && kind != "_SMOOTH") { ++i; continue; }
        int titlesLeft = hasTitle ? 1 : 0; int sidr = -1;
        for (int j = i+1; j < (int)lines.size(); ++j) {
            std::string jt = kw_trim(lines[j]);
            if (kw_isKeyword(lines[j])) break;
            if (!jt.empty() && jt[0]=='$') continue;
            if (titlesLeft-- > 0) continue;   // 빈 줄이어도 제목 한 줄
            if (jt.empty()) continue;
            auto toks = kw_tok10(lines[j], kw_cardWidth(lines[i], deckFw));
            if (toks.size() >= 2) { try { sidr = std::stoi(toks[1]); } catch(...){} }
            break;
        }
        if (sidr != 1) { ++i; continue; }
        int end = i+1;
        while (end < (int)lines.size()) {
            if (kw_isKeyword(lines[end])) break;
            ++end;
        }
        for (int k = i; k < end; ++k) rm[k] = true;
        ++removed; i = end;
    }
    std::vector<std::string> out;
    for (size_t i = 0; i < lines.size(); ++i) if (!rm[i]) out.push_back(lines[i]);
    lines = std::move(out);
    return removed;
}

// Insert content lines before the first *END (or append if *END not found) — 공용 첫 *END 찾기(1열 규칙 · `deckscan::firstEndLine`).
// 예전엔 들여쓴 「  *END」(`*COMMENT` 글 속)도 끝으로 보아 그 앞에 넣었다 — 그 줄이 넣은 블록의 데이터가 됐다(2026-11-08)
inline void kw_insertBeforeEnd(std::vector<std::string>& lines,
                                const std::string& content, bool widen = true) {
    KooRemapper::deckscan::insertBeforeFirstEnd(lines, {content}, widen);
}

// ---------------------------------------------------------------------------
// CONTROL card readers / modifiers
// ---------------------------------------------------------------------------

// Read endtim from *CONTROL_TERMINATION first data line.
// Returns -1.0 if keyword not found, 0.0 if found but field empty, else the value.
inline double kw_readEndtime(const std::vector<std::string>& lines) {
    bool inTerm=false, hasTitle=false, titleDone=false, found=false;
    const int deckFw = KooRemapper::deckFieldWidth(lines);
    int w = 10;
    for (const auto& ln : lines) {
        std::string tr = kw_trim(ln);
        if (tr.empty()) continue;
        if (kw_isKeyword(ln)) {
            std::string up = kw_upper(tr);
            inTerm = (up.rfind("*CONTROL_TERMINATION", 0) == 0);
            if (inTerm) found = true;
            w = kw_cardWidth(ln, deckFw);
            hasTitle = (up.find("_TITLE") != std::string::npos);
            titleDone = false; continue;
        }
        if (!inTerm || tr[0]=='$') continue;
        if (hasTitle && !titleDone) { titleDone = true; continue; }
        auto toks = kw_tok10(ln, w);
        if (!toks.empty()) { try { return std::stod(toks[0]); } catch(...) { return 0.0; } }
        inTerm = false;
    }
    return found ? 0.0 : -1.0;
}

// Update *CONTROL_TERMINATION endtim field (칸 1)
inline bool kw_modifyTermination(std::vector<std::string>& lines, double endtime) {
    bool inTerm=false, hasTitle=false, titleDone=false;
    const int deckFw = KooRemapper::deckFieldWidth(lines);
    int w = 10;
    for (auto& ln : lines) {
        std::string tr = kw_trim(ln);
        if (tr.empty()) continue;
        if (kw_isKeyword(ln)) {
            std::string up = kw_upper(tr);
            inTerm = (up.rfind("*CONTROL_TERMINATION", 0) == 0);
            w = kw_cardWidth(ln, deckFw);
            hasTitle = (up.find("_TITLE") != std::string::npos);
            titleDone = false; continue;
        }
        if (!inTerm || tr[0]=='$') continue;
        if (hasTitle && !titleDone) { titleDone = true; continue; }
        char buf[32]; snprintf(buf, sizeof(buf), "%g", endtime);
        ln = kw_setField(ln, 0, w, kw_trim(buf));
        return true;
    }
    return false;
}

// Modify *CONTROL_TIMESTEP: set TSSFAC (칸 2) and DT2MS (칸 5)
inline bool kw_modifyTimestep(std::vector<std::string>& lines,
                               const std::string& tssfac = "0.900000",
                               const std::string& dt2ms  = "0.0") {
    bool inTs=false, hasTitle=false, titleDone=false;
    const int deckFw = KooRemapper::deckFieldWidth(lines);
    int w = 10;
    for (auto& ln : lines) {
        std::string tr = kw_trim(ln);
        if (tr.empty()) continue;
        if (kw_isKeyword(ln)) {
            std::string up = kw_upper(tr);
            inTs = (up.rfind("*CONTROL_TIMESTEP", 0) == 0);
            w = kw_cardWidth(ln, deckFw);
            hasTitle = (up.find("_TITLE") != std::string::npos);
            titleDone = false; continue;
        }
        if (!inTs || tr[0]=='$') continue;
        if (hasTitle && !titleDone) { titleDone = true; continue; }
        ln = kw_setField(ln, w, w, tssfac);
        ln = kw_setField(ln, 4 * w, w, dt2ms);
        return true;
    }
    return false;
}

// Check *SECTION_SHELL for ELFORM=16 (not supported in implicit)
// Appends warning strings; if fix==true, replaces ELFORM=16 with 2
inline void kw_checkShellElform(std::vector<std::string>& lines, bool fix,
                                 std::vector<std::string>& warnings) {
    bool inShell=false, hasTitle=false, titleDone=false;
    const int deckFw = KooRemapper::deckFieldWidth(lines);
    int w = 10;
    for (auto& ln : lines) {
        std::string tr = kw_trim(ln);
        if (kw_isKeyword(ln)) {
            std::string up = kw_upper(tr);
            inShell = (up.rfind("*SECTION_SHELL", 0) == 0);
            w = kw_cardWidth(ln, deckFw);
            hasTitle = (up.find("_TITLE") != std::string::npos);
            titleDone = false; continue;
        }
        if (!inShell || (!tr.empty() && tr[0]=='$')) continue;
        if (hasTitle && !titleDone) { titleDone = true; continue; }   // 빈 줄이어도 제목 한 줄
        if (tr.empty()) continue;
        auto toks = kw_tok10(ln, w);
        if (toks.size() >= 2) {
            int elform = -1;
            try { elform = std::stoi(toks[1]); } catch(...) {}
            if (elform == 16) {
                warnings.push_back("[WARNING]  *SECTION_SHELL SECID=" + toks[0] +
                    ": ELFORM=16 not supported in implicit"
                    " (set fix_shell_elform: true to auto-fix)");
                if (fix) ln = kw_setField(ln, w, w, "2");
            }
        }
        inShell = false; // one data line per section keyword
    }
}

// ---------------------------------------------------------------------------
// CONTROL card field patchers (used by stabilize, optimize, etc.)
// ---------------------------------------------------------------------------

// Returns 0=not found, 1=already has value, 2=modified. `stdPos` · `stdWidth` 는 10 칸 카드의 자리다 — LONG 블록이면 두 배로 옮긴다
inline int kw_patchControlField(std::vector<std::string>& lines,
                                  const std::string& keyword,
                                  int stdPos, int stdWidth,
                                  const std::string& newVal) {
    bool inBlock = false, hasTitle = false, titleDone = false;
    const int deckFw = KooRemapper::deckFieldWidth(lines);
    int fieldPos = stdPos, fieldWidth = stdWidth;
    for (auto& ln : lines) {
        std::string tr = kw_trim(ln);
        if (tr.empty()) continue;
        if (kw_isKeyword(ln)) {
            std::string up = kw_upper(tr);
            inBlock = (up.rfind(keyword, 0) == 0);
            const int w = kw_cardWidth(ln, deckFw);
            fieldPos = stdPos / 10 * w;
            fieldWidth = stdWidth / 10 * w;
            hasTitle = (up.find("_TITLE") != std::string::npos);
            titleDone = false;
            continue;
        }
        if (!inBlock || tr[0] == '$') continue;
        if (hasTitle && !titleDone) { titleDone = true; continue; }
        std::string curVal;
        if ((int)ln.size() > fieldPos) {
            int end = std::min((int)ln.size(), fieldPos + fieldWidth);
            curVal = kw_trim(ln.substr(fieldPos, end - fieldPos));
        }
        if (curVal == kw_trim(newVal)) return 1;
        ln = kw_setField(ln, fieldPos, fieldWidth, newVal);
        return 2;
    }
    return 0;
}

inline bool kw_hasKeyword(const std::vector<std::string>& lines, const std::string& keyword) {
    for (const auto& ln : lines) {
        std::string tr = kw_trim(ln);
        if (kw_isKeyword(ln)) {
            if (kw_upper(tr).rfind(keyword, 0) == 0) return true;
        }
    }
    return false;
}
