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
#include "parser/IncludeClosure.h"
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
inline std::vector<std::string> kw_tok10(const std::string& line, int w = 10) {
    const std::string s = line.substr(0, KooRemapper::cards::cardLength(line, w));   // 카드 뒤의 글은 칸이 아니다
    std::vector<std::string> toks;
    if (KooRemapper::cards::commaCard(s)) {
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

// 음수를 「안 적음」 으로 읽는 수 칸에 음수를 적었을 때의 한 줄(2026-12-26 — 예전엔 아무 말 없이 버렸다). given 은 kw_addNegative 로 모은 「dt_plot: -5 · …」 꼴(빈 글이면
// 빈 글) · instead 는 그래서 대신 하는 것
inline void kw_addNegative(std::string& given, const std::string& key, double v) {
    const std::string sep = " · ", head = key + ": ";       // 같은 키를 두 번 적으면 뒤의 값만 쓰인다 — 앞 값의 말은 버린다
    size_t at = given.rfind(head, 0) == 0 ? 0 : given.find(sep + head);
    if (at != std::string::npos) {
        const size_t next = given.find(sep, at + sep.size());
        given.erase(at, next == std::string::npos ? std::string::npos : next - at + (at == 0 ? sep.size() : 0));
    }
    if (!(v < 0)) return;
    char buf[40];
    snprintf(buf, sizeof(buf), "%.10g", v);
    given += (given.empty() ? "" : sep) + head + buf;
}
inline std::string kw_negativeIgnoredNote(const std::string& op, const std::string& given, const std::string& instead) {
    return given.empty() ? "" : "[" + op + "] " + given + " — 음수는 쓰지 않는다. 안 적은 것으로 보고 " + instead;
}

// level 이 정한 값을 덮는 수 칸(implicit · relax)에 음수를 적었을 때의 말 — 0 보다 큰 수만 덮으므로 음수는 안 적은 것이 된다(2026-12-26 — 예전엔 아무 말 없이
// level 의 값을 적었다). given 은 「dctol: -5 · dt0: -1」 꼴 · 빈 글이면 빈 글
inline std::string kw_negativeOverrideNote(const std::string& op, const std::string& given, int level) {
    if (given.empty()) return "";
    return "[" + op + "] " + given + " — 음수는 쓰지 않는다(LS-DYNA 카드에서 음수가 뜻하는 곡선 번호 같은 것도 받지 않는다). 안 적은 것으로 보고 level " +
           std::to_string(level) + " 의 값(endtime 은 덱의 종료 시간)을 쓴다";
}

// 셈한 값(힘 ÷ 넓이 · 섞은 E …)의 칸 — 예전 글자가 상대 오차 tol 안이면 그 글자, 아니면 `kw_real`. 셈한 값은 자리 수가 길어 `kw_realKeep` 의
// 「같은 값」 을 거의 못 지나 평범한 덱까지 바이트가 바뀐다. 1e-3 은 다른 카드의 `%10.3E`(유효 네 자리)가 버리는 크기다.
inline std::string kw_realNear(double v, const char* legacyFmt, int w = 10, double tol = 1e-3) {
    char buf[64];
    snprintf(buf, sizeof(buf), legacyFmt, v);
    const double back = std::strtod(buf, nullptr);
    if ((int)std::strlen(buf) == w && (back == v || (back != 0.0 && std::fabs(back - v) <= tol * std::fabs(v)))) return buf;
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
            double d = 0;
            if (KooRemapper::cards::wholeReal(v, d)) v = kw_trim(kw_real(d, width));
        }
        if ((int)v.size() > width) v = v.substr(0, width);
        out += std::string(width - (int)v.size(), ' ') + v;
    }
    return out;
}

// 카드 줄을 칸 폭에 맞춰(오른쪽으로 붙여) 다시 적는다 — 칸 자리에 쓰기 전에. 칸이 어긋난 줄(공백으로 벌린 카드 — 정본 리더는 토큰으로 읽는다)과 칸 안에는
// 들었지만 오른쪽 끝에 붙지 않은 줄(왼쪽으로 붙여 적은 카드)이 그렇다 — 뒤의 것을 그대로 두고 한 칸만 오른쪽으로 붙여 쓰면 옆 칸의 글자와 맞붙어, 공백으로
// 가르는 리더가 「2」 와 「0」 을 20 으로 읽었다(2026-12-26). 이미 오른쪽에 맞은 고정폭 · 쉼표 줄은 그대로이고, 카드 뒤의 글(`$` · 80 칸 뒤)은 남는다
inline std::string kw_aligned(const std::string& line, int width = 10) {
    if (KooRemapper::cards::commaCard(line)) return line;
    const std::string body = line.substr(0, KooRemapper::cards::cardLength(line, width));
    const auto cells = kw_tok10(body, width);
    std::string out;
    if (KooRemapper::cards::misalignedCells(cells, width)) {
        std::istringstream in(body);
        for (std::string t; in >> t;) out += (out.empty() ? "" : ",") + t;
        out = kw_fixedFromFree(out, width);
    } else {
        bool right = true;
        for (const std::string& t : cells) {
            out += std::string(width - t.size(), ' ') + t;
            right = right && (t.empty() || (body.size() >= out.size() && body[out.size() - 1] == t.back()));
        }
        if (right) return line;
    }
    if (out.size() < body.size()) out.resize(body.size(), ' ');
    return out + line.substr(body.size());
}

// Set a fixed-width field at [pos, pos+width) in a line (right-aligned)
// ⚠ 자유 형식(쉼표) 줄이면 먼저 고정폭으로 바꾼다 — 칸 위치에 그대로 쓰면 쉼표 줄이 깨진다.
inline std::string kw_setField(const std::string& line, int pos, int width,
                                const std::string& val) {
    std::string r = KooRemapper::cards::commaCard(line) ? kw_fixedFromFree(line, width) : line;
    while ((int)r.size() < pos + width) r += ' ';
    std::string v = val;
    if ((int)v.size() > width) v = v.substr(v.size() - width);
    r.replace(pos, width, std::string(width - (int)v.size(), ' ') + v);
    return r;
}

// 카드의 k 째(0 부터) 칸을 val 로 — 고정폭 카드는 칸에 맞춰 놓고 그 칸만, 쉼표 카드는 쉼표 카드 그대로 그 토막만(다른 칸 · `$` 뒤의 글은 남는다)
inline std::string kw_setCell(const std::string& line, int k, int width, const std::string& val) {
    if (!KooRemapper::cards::commaCard(line)) return kw_setField(kw_aligned(line, width), k * width, width, val);
    const size_t note = std::min(line.find('$'), line.size());
    std::vector<std::string> cells(1);
    for (char c : line.substr(0, note)) {
        if (c == ',') cells.emplace_back();
        else cells.back() += c;
    }
    const std::string last = cells.back(), gap = last.substr(last.find_last_not_of(" \t") + 1);   // `$` 앞의 빈칸
    cells.back() = last.substr(0, last.size() - gap.size());
    if (static_cast<int>(cells.size()) <= k) cells.resize(k + 1);
    cells[k] = val;
    std::string out;
    for (size_t q = 0; q < cells.size(); ++q) out += (q ? "," : "") + cells[q];
    return out + gap + line.substr(note);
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

// Insert content lines before the first *END (or append if *END not found) — 공용 첫 *END 찾기(1열 규칙 · `deckscan::firstEndLine`).
// 예전엔 들여쓴 「  *END」(`*COMMENT` 글 속)도 끝으로 보아 그 앞에 넣었다 — 그 줄이 넣은 블록의 데이터가 됐다(2026-11-08)
inline void kw_insertBeforeEnd(std::vector<std::string>& lines,
                                const std::string& content, bool widen = true) {
    KooRemapper::deckscan::insertBeforeFirstEnd(lines, {content}, widen);
}

// ---------------------------------------------------------------------------
// CONTROL card readers / modifiers
// ---------------------------------------------------------------------------

// 키워드 블록의 카드 자리 — 키워드 아래의 주석 아닌 첫 줄이 Card 1 이고 **빈 줄도 카드다**(칸이 모두 기본값 · 접촉 카드와 같은 규칙).
// ⚠ 예전엔 저마다 빈 줄을 건너뛰어, 빈 *CONTROL 카드에 값을 쓰지 못하고 「고쳤다 · OK」 라 말하거나(implicit · modal · optimize · stabilize) 다음 키워드의
//   카드에 썼다(assemble control) — 둘 다 rc 0(2026-12-22)
struct kw_CardSlot {
    int kwLine = -1;   // `keyword` 로 시작하는 첫 블록의 키워드 줄 · -1 = 그 키워드가 없다
    int line = -1;     // cardIdx 번째 카드 줄 · -1 = 카드가 없다(바로 다음 키워드나 덱 끝)
    int next = -1;     // line 이 -1 일 때 카드를 넣을 자리
    int w = 10;        // 이 블록의 칸 폭(10 · LONG 이면 20)
};
inline kw_CardSlot kw_findCard(const std::vector<std::string>& lines, const std::string& keyword, int cardIdx = 0) {
    kw_CardSlot s;
    for (int i = 0; i < (int)lines.size(); ++i) {
        if (!kw_isKeyword(lines[i])) continue;
        const std::string up = kw_upper(kw_trim(lines[i]));
        if (up.rfind(keyword, 0) != 0) continue;
        s.kwLine = i;
        s.next = i + 1;
        s.w = kw_cardWidth(lines[i], KooRemapper::deckFieldWidth(lines));
        int left = cardIdx + (up.find("_TITLE") != std::string::npos ? 1 : 0);
        for (int j = i + 1; j < (int)lines.size() && !kw_isKeyword(lines[j]); ++j) {
            const std::string tr = kw_trim(lines[j]);
            if (!tr.empty() && tr[0] == '$') continue;
            if (left-- == 0) { s.line = j; break; }
            s.next = j + 1;
        }
        break;
    }
    return s;
}

// 고칠 카드 줄 — 카드가 없으면 빈 카드를 넣는다(cardIdx 앞의 카드가 모자라도). 그 키워드가 없으면 -1
inline int kw_ensureCard(std::vector<std::string>& lines, const std::string& keyword, int& w, int cardIdx = 0) {
    for (;;) {
        const kw_CardSlot s = kw_findCard(lines, keyword, cardIdx);
        w = s.w;
        if (s.kwLine < 0 || s.line >= 0) return s.line;
        lines.insert(lines.begin() + s.next, std::string());
    }
}

// 카드의 idx(0 부터) 번째 칸 글 — 쉼표 줄 · LONG 도. 없는 칸은 빈 글
inline std::string kw_cardCell(const std::string& line, int w, int idx) {
    const auto toks = kw_tok10(line, w);
    return idx < (int)toks.size() ? toks[idx] : std::string();
}

// Read endtim from *CONTROL_TERMINATION first data line.
// Returns -1.0 if keyword not found, 0.0 if found but field empty, else the value.
inline double kw_readEndtime(const std::vector<std::string>& lines) {
    const kw_CardSlot s = kw_findCard(lines, "*CONTROL_TERMINATION");
    if (s.kwLine < 0) return -1.0;
    if (s.line < 0) return 0.0;
    double v = 0.0;
    KooRemapper::cards::leadReal(kw_cardCell(lines[s.line], s.w, 0), v);
    return v;
}

// Update *CONTROL_TERMINATION endtim field (칸 1)
inline bool kw_modifyTermination(std::vector<std::string>& lines, double endtime) {
    int w = 10;
    const int c = kw_ensureCard(lines, "*CONTROL_TERMINATION", w);
    if (c < 0) return false;
    lines[c] = kw_setField(lines[c], 0, w, kw_trim(kw_realKeep(endtime, w == 20 ? "%20g" : "%10g", w)));   // 예전 "%g" 는 1.23457e-05(열한 자)의 앞을 잘랐다
    return true;
}

// 종료 시간을 덱에 적고 한 일을 돌려준다 — *CONTROL_TERMINATION 이 덱에도 인클루드에도 없으면 새로 넣는다(2026-12-26 — 예전엔 준 endtime 을 말없이 버렸다. ENDTIM 은 꼭 있어야
//   하는 카드다 — Vol_I *CONTROL_TERMINATION). 카드가 인클루드에만 있으면 두고 빈 글을 준다(부르는 쪽이 이미 말했다 — `unreadCardWarning`)
inline std::string kw_applyEndtime(std::vector<std::string>& lines, const std::string& modelPath, double endtime) {
    char buf[128];
    const double oldEnd = kw_readEndtime(lines);
    if (kw_modifyTermination(lines, endtime)) {
        snprintf(buf, sizeof(buf), "*CONTROL_TERMINATION (endtim: %g -> %g)", oldEnd, endtime);
        return buf;
    }
    if (!KooRemapper::include_closure::unreadCardWarning(modelPath, {"*CONTROL_TERMINATION"}).empty()) return "";
    kw_insertBeforeEnd(lines, "*CONTROL_TERMINATION\n$#  endtim    endcyc     dtmin    endeng    endmas     nosol\n" + kw_realKeep(endtime, "%10g") + "\n");
    snprintf(buf, sizeof(buf), "*CONTROL_TERMINATION (새로 넣음 · endtim: %g)", endtime);
    return buf;
}

// Modify *CONTROL_TIMESTEP: set TSSFAC (칸 2) and DT2MS (칸 5)
inline bool kw_modifyTimestep(std::vector<std::string>& lines,
                               const std::string& tssfac = "0.900000",
                               const std::string& dt2ms  = "0.0") {
    int w = 10;
    const int c = kw_ensureCard(lines, "*CONTROL_TIMESTEP", w);
    if (c < 0) return false;
    lines[c] = kw_setField(lines[c], w, w, tssfac);
    lines[c] = kw_setField(lines[c], 4 * w, w, dt2ms);
    return true;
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
                warnings.push_back("[WARN] *SECTION_SHELL SECID=" + toks[0] +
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

// Returns 0=not found, 1=already has value, 2=modified. `stdPos` · `stdWidth` 는 10 칸 카드의 자리다 — LONG 블록이면 두 배로 옮긴다.
// `cardIdx` — 몇째 카드인가(0 = 첫 데이터 카드)
inline int kw_patchControlField(std::vector<std::string>& lines,
                                  const std::string& keyword,
                                  int stdPos, int stdWidth,
                                  const std::string& newVal, int cardIdx = 0) {
    int w = 10;
    const int c = kw_ensureCard(lines, keyword, w, cardIdx);
    if (c < 0) return 0;
    if (kw_cardCell(lines[c], w, stdPos / 10) == kw_trim(newVal)) return 1;
    lines[c] = kw_setField(lines[c], stdPos / 10 * w, stdWidth / 10 * w, newVal);
    return 2;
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
