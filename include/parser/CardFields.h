#pragma once
// LS-DYNA 카드 줄에서 칸을 읽는 공용 보조 — 고정폭/자유형식 둘 다, 그리고 그 함정들
//
// 왜 한 곳인가 (2026-10-11). 이 지식은 `ReferenceIntegrity.cpp` 의 익명 네임스페이스에만
// 있었고, 절점 참조를 추적해야 하는 `cleanup-nodes` 가 그것을 **베껴 쓸 수밖에** 없었다.
// 이 리포는 같은 지식의 사본이 갈려 생긴 결함을 이미 여러 번 치렀다(요소 위상 표 여섯 벌이
// 서로 달라 11개 소비자가 틀린 답을 받았다 — 매뉴얼 §46). 그래서 베끼지 않고 옮겼다.
//
// ★여기 담긴 것은 편의 함수가 아니라 **실측으로 값을 치른 규율**이다. 주석을 지우지 말라.
//
// @lat: [[modules/parser]]

#include <algorithm>
#include <cctype>
#include <cerrno>
#include <cstdlib>
#include <cstring>
#include <sstream>
#include <string>
#include <string_view>
#include <vector>

namespace KooRemapper {
namespace cards {

inline std::string upper(std::string s) {
    for (auto& c : s) c = (char)std::toupper((unsigned char)c);
    return s;
}

inline std::string trim(const std::string& s) {
    size_t b = s.find_first_not_of(" \t\r\n");
    if (b == std::string::npos) return "";
    size_t e = s.find_last_not_of(" \t\r\n");
    return s.substr(b, e - b + 1);
}

inline bool isComment(const std::string& t) { return !t.empty() && t[0] == '$'; }
inline bool isKeyword(const std::string& t) { return !t.empty() && t[0] == '*'; }

// 카드 줄을 10칸 고정폭으로 자른다. 칸이 공백으로 갈려 있으면 자유형식으로도 읽는다.
// ⚠ 둘 다 보는 이유 — 운영 덱은 칸을 꽉 채우기도 하고(공백 없음) 느슨하게 쓰기도 한다.
inline std::vector<std::string> fields10(const std::string& line) {
    std::vector<std::string> out;
    for (size_t i = 0; i < line.size(); i += 10) out.push_back(trim(line.substr(i, 10)));
    // 자유형식이 더 그럴듯하면(고정폭 첫 칸이 통째로 숫자가 아닌데 공백 분해는 숫자면) 그쪽을 쓴다.
    std::vector<std::string> ws;
    size_t i = 0;
    while (i < line.size()) {
        while (i < line.size() && std::isspace((unsigned char)line[i])) ++i;
        size_t b = i;
        while (i < line.size() && !std::isspace((unsigned char)line[i])) ++i;
        if (i > b) ws.push_back(line.substr(b, i - b));
    }
    if (!ws.empty() && (out.empty() || out[0].empty())) return ws;
    return out;
}

// 임의 폭(8·10·20)으로 카드 줄을 자른다. `*ELEMENT_*`·`*NODE` 는 10칸이 아니다.
// ⚠ 공백으로 되돌리지 **않는다** — 절점 ID 8자리가 칸을 꽉 채우면 공백이 사라져
//   `split()` 이 두 토큰으로 읽고, 그것을 2줄 포맷으로 오판해 **연결성이 통째로 뒤섞인**
//   사고가 현장에서 있었다(요청서 §6). 폭을 아는 자리에서는 폭만 믿는다.
inline std::vector<std::string> fieldsFixed(const std::string& line, int fw) {
    std::vector<std::string> out;
    if (fw <= 0) return out;
    for (size_t i = 0; i < line.size(); i += (size_t)fw)
        out.push_back(trim(line.substr(i, (size_t)fw)));
    return out;
}

// 쉼표로 가른 자유 형식의 카드 줄인가 — 덱의 카드를 읽고 고쳐 쓰는 자리는 모두 이것으로 가른다(2026-12-26).
// 한 카드 안에서 고정 칸과 쉼표를 섞지 못하고 80 칸 뒤는 읽히지 않는다(Vol_I 2-27). 그래서 쉼표 줄은 **첫 쉼표 앞이 낱말 하나(또는 빈 칸)**인 줄이다.
// 고정 칸 카드 뒤에 붙은 글(`… 0.3  $ 강철, 상온` · 80 칸 뒤의 메모)의 쉼표는 표지가 아니다. 예전엔 자리마다 `find(',')` 로 보아 그런 줄을 쉼표로
// 갈랐다 — 첫 칸이 「1  7.85E-9 …  $ 강철」 이 되어 재질 · 파트 · 섹션을 못 찾거나(rc 1) 새 번호가 있는 번호와 겹쳤다(rc 0).
// `*PARAMETER` 의 이름 칸만 낱말이 둘이다 — 「R   SHLTHK, 2.0」(형 글자와 이름을 띄어 적어도 같은 이름이다 · Vol_I 36-3)
inline bool commaCard(const std::string& line) {
    const size_t c = line.find(',');
    if (c == std::string::npos || line.find('$') < c) return false;
    const auto next = [&](size_t p) { return line.find_first_not_of(" \t", std::min(line.find_first_of(" \t", p), c)); };   // p 의 낱말 뒤 첫 글자
    const size_t a = line.find_first_not_of(" \t"), b = next(a);
    if (b == c) return true;
    const bool parameter = std::string("RrIiCc").find(line[a]) != std::string::npos && (line[a + 1] == ' ' || line[a + 1] == '\t');
    return parameter && next(b) == c;
}

// 고정폭으로 자른 칸 안에 빈칸이 남았나 — 칸이 어긋난 줄이다. 80 칸(20 칸 카드는 여덟 칸)에서 시작하는 칸부터는 LS-DYNA 가 읽지 않아 보지 않는다
inline bool misalignedCells(const std::vector<std::string>& f, int fw) {
    const size_t read = static_cast<size_t>(std::max(80, 8 * fw));
    for (size_t k = 0; k < f.size() && k * static_cast<size_t>(fw) < read; ++k)
        if (f[k].find_first_of(" \t") != std::string::npos) return true;
    return false;
}

inline bool toInt(const std::string& s, int& v) {
    if (s.empty()) return false;
    size_t i = 0;
    if (s[0] == '+' || s[0] == '-') i = 1;
    if (i >= s.size()) return false;
    for (size_t k = i; k < s.size(); ++k)
        if (!std::isdigit((unsigned char)s[k])) return false;
    try { v = std::stoi(s); } catch (...) { return false; }
    return true;
}

// 깃발 칸(카드의 갈래 · 줄 수를 정하는 칸 — CMO · DOF · IOP · IRCS …)의 정수 — 실수 꼴로 적은 정수(「2.0」 · 「-2.」 · 「2.0E+00」)도 그 정수다. CNRB
// `_SPC` 의 CMO 는 매뉴얼 표의 형부터 F 다(Vol_I *CONSTRAINED_NODAL_RIGID_BODY Card 3). 정수가 아닌 수 · 글이면 false
inline bool flagInt(const std::string& s, int& v) {
    if (toInt(s, v)) return true;
    if (s.empty()) return false;
    char* end = nullptr;
    const double d = std::strtod(s.c_str(), &end);
    if (*end != '\0' || !(d > -2147483648.0 && d < 2147483648.0) || d != static_cast<double>(static_cast<int>(d))) return false;
    v = static_cast<int>(d);
    return true;
}

// ── 실수 칸 ─────────────────────────────────────────────────────────────────
//
// LS-DYNA 가 받는 실수의 글은 std::stod 보다 넓다 — 지수 글자 D(`1.0D+3`)와 **지수 글자를 뺀 꼴**(`2.1+5` = 2.1E+05 · `7.85-9`)이 있다. 뒤의 것은
// 매뉴얼에 적혀 있지 않지만 솔버가 받는다(실제 풀이 기록이 입력 「 7.00000-4」 를 0.7000E-03 으로 · 밀도 「 7.73300-4」 를 7.73300E-04 로 되적었다).
// 예전엔 읽는 자리마다 std::stod · strtod 를 따로 불러 `2.1+5` 를 2.1 로 읽었다(rc 0 · 2026-12-26). 덱의 실수는 아래 셋으로 읽는다.
//
// ★지수 글자를 뺀 꼴은 **가수에 소수점이 있고** 부호 뒤 숫자 1 ~ 3 자리로 글이 끝날 때만이다 — `1-2` · `12-34`(번호 둘 · 이름표)와 `1.0-2.5` ·
//   `1.0E+00-2.0E+00`(칸을 꽉 채워 붙은 두 수)은 예전처럼 앞머리만 수다.

// [b, e) 가 통째로 실수 하나의 글인가(값을 셈하지 않는다 — 절점 줄마다 부른다). 앞뒤 공백 · inf · nan 은 아니다
inline bool realText(const char* b, const char* e) {
    auto digits = [&] { const char* a = b; while (b < e && *b >= '0' && *b <= '9') ++b; return b - a; };
    if (b < e && (*b == '+' || *b == '-')) ++b;
    auto n = digits();
    const bool dot = b < e && *b == '.';
    if (dot) { ++b; n += digits(); }
    if (n == 0) return false;
    if (b == e) return true;
    const bool letter = *b == 'e' || *b == 'E' || *b == 'd' || *b == 'D';
    if (letter) ++b;
    const bool sign = b < e && (*b == '+' || *b == '-');
    if (sign) ++b;
    const auto power = digits();
    return power > 0 && b == e && (letter || (sign && dot && power <= 3));
}
inline bool realText(const std::string& s) { return realText(s.data(), s.data() + s.size()); }

// 줄에서 카드로 읽는 앞부분의 길이 — `$` 뒤는 글이다. 쉼표 줄이 아니면 columns 뒤에서 **수가 아닌 낱말**부터도 글이다. 수는 남긴다 — 칸보다 넓게 띄어 쓴 줄
// (리포의 예제 · 자체 산출)과 I10 덱의 요소 줄(열 칸 = 100 칸)의 값이다
inline size_t readLength(const std::string& line, size_t columns) {
    const size_t end = std::min(line.find('$'), line.size());
    if (end <= columns || commaCard(line)) return end;
    const auto gap = [&](size_t p) { return line[p] == ' ' || line[p] == '\t' || line[p] == '\r' || line[p] == '\n'; };
    size_t a = columns;
    if (!gap(a - 1))                                         // 끝 칸에 걸친 낱말 — 붙여 쓴 번호면 남기고, 끝 칸에 바로 붙은 글이면 그 칸까지다
        for (; a < end && !gap(a); ++a)
            if (std::string_view("0123456789+-.eEdD").find(line[a]) == std::string_view::npos) return columns;
    while ((a = line.find_first_not_of(" \t\r\n", a)) < end) {
        const size_t b = std::min(line.find_first_of(" \t\r\n", a), end);
        if (!realText(line.data() + a, line.data() + b)) return a;
        a = b;
    }
    return end;
}
// 보통의 카드는 80 칸(20 칸 카드는 여덟 칸 = 160 칸)까지 읽힌다(Vol_I 2-27)
inline size_t cardLength(const std::string& line, int fw) { return readLength(line, static_cast<size_t>(std::max(80, 8 * fw))); }

// 글의 앞머리 실수 — std::stod 와 같은 규칙(앞 공백은 넘기고, 수가 없거나 넘치면 false 이고 v 는 그대로)에 위의 두 꼴을 더한다
inline bool leadReal(const char* b, const char* e, double& v) {
    while (b < e && std::isspace(static_cast<unsigned char>(*b))) ++b;
    while (e > b && std::isspace(static_cast<unsigned char>(e[-1]))) --e;
    if (b == e) return false;
    char buf[128];
    const size_t n = static_cast<size_t>(e - b);
    std::string longText;
    char* text = buf;
    if (n + 1 < sizeof(buf)) { std::memcpy(buf, b, n); buf[n] = '\0'; }     // 한 글자(지수 E)를 끼울 자리를 남긴다
    else { longText.assign(b, e); longText += '\0'; text = &longText[0]; }
    const int savedErrno = errno;
    errno = 0;
    char* end = nullptr;
    double x = std::strtod(text, &end);
    if (end != text && (*end == 'D' || *end == 'd')) {
        *end = 'E';
        errno = 0;
        x = std::strtod(text, &end);
    } else if (end != text && (*end == '+' || *end == '-') && realText(text, text + n)) {
        std::memmove(end + 1, end, n - static_cast<size_t>(end - text) + 1);
        *end = 'E';
        errno = 0;
        x = std::strtod(text, &end);
    }
    const bool range = errno == ERANGE;
    errno = savedErrno;
    if (end == text || range) return false;
    v = x;
    return true;
}
inline bool leadReal(const std::string& s, double& v) { return leadReal(s.data(), s.data() + s.size(), v); }

// 글 전체(앞뒤 공백 빼고)가 실수 하나일 때만 — 빈 글 · 글자가 섞인 글 · `&변수` · inf · nan 은 false 이고 v 는 그대로
inline bool wholeReal(const std::string& s, double& v) {
    const std::string t = trim(s);
    return realText(t) && leadReal(t, v);
}

inline bool starts(const std::string& kw, const char* p) { return kw.rfind(p, 0) == 0; }
inline bool has(const std::string& kw, const char* p) { return kw.find(p) != std::string::npos; }

// 열 재질 키워드인가 — `*MAT_THERMAL_*` 과 그 번호 이름 `*MAT_T<숫자>`(번호 뒤는 끝 · `_` · 공백 · 폭 접미사 — 아래 ★). 대문자 키워드
// (앞 `*` 포함 · 줄째 받아도 된다). 첫 칸이 **TMID** 다 — 구조 MID 와 독립된 번호이고 같은 수가 있어도 된다(Vol II *MAT_THERMAL ·
// 2-9 의 번호 표). MID 를 세는 · 찾는 · 지우는 · 견주는 훑기는 다 이 한 판정으로 열 재질을 뺀다(2026-11-08 — 번호 이름을 빼먹은 훑기가
// 여럿이었다: 참조 무결성 · matdb · merge · 조각 넣기 · hfdamp)
// ★`*MAT_T` 뒤에 숫자가 오는 이름은 다 열 재질 번호 꼴로 본다(2026-11-22 · 3차 3판 L-15) — 구조 재질의 번호 이름은 `*MAT_0xx`(숫자 바로)이고
//   이름 꼴은 `*MAT_T` + 글자(`_TABULATED` …)라 겹치지 않는다. 매뉴얼의 번호는 T01 ~ T18 둘째 자리지만, 예전엔 `*MAT_T1` · `T19` · `T001` 을
//   구조 재질로 세어 그 TMID 를 MID 로 읽었다(MID 정의 · 커서 · 지우기가 열 카드를 건드렸다). LS-DYNA 가 그 철자를 받는지는 못 쟀다
inline bool isThermalMaterialKeyword(const std::string& kw) {
    if (kw.rfind("*MAT_THERMAL_", 0) == 0) return true;
    if (kw.size() < 7 || kw.compare(0, 6, "*MAT_T") != 0 || !std::isdigit(static_cast<unsigned char>(kw[6])))
        return false;
    size_t k = 6;
    while (k < kw.size() && std::isdigit(static_cast<unsigned char>(kw[k]))) ++k;
    const char next = k == kw.size() ? ' ' : kw[k];
    return next == '_' || next == ' ' || next == '\t' || next == '\r' || next == '%' || next == '+' || next == '-';
}

// 카드 첫 칸의 ID. **10칸 → 자유형식** 순서로 읽는다.
//
// ⚠ `fields10` 만으로는 안 된다. 그 함수는 첫 칸이 **비었을 때만** 자유형식으로 되돌리므로,
// `       9 7.85E-9  210000     0.3` 같은 자유형식 줄에서 첫 칸이 `"9 7"` 이 되어 정수가 아니고
// 조용히 아무 값도 내지 않는다. 실측으로 이 때문에 `*MAT` 중복 검사가 **통째로 죽어 있었다**
// (10칸 정렬된 `*MAT_THERMAL_` 만 우연히 잡혀 오탐으로 보였다).
inline bool firstFieldId(const std::string& line, int& out) {
    auto f = fields10(line);
    if (!f.empty() && toInt(f[0], out)) return true;
    std::istringstream iss(line);
    std::string tok;
    if (iss >> tok && toInt(tok, out)) return true;
    return false;
}

// `&name` — *PARAMETER 참조가 있는 줄은 값이 기호라 숫자로 읽으면 안 된다.
inline bool hasParameterRef(const std::string& line) { return line.find('&') != std::string::npos; }

// `*SET_*` 정의의 제목줄 수. `_TITLE` 이면 SID 줄 앞에 제목이 한 줄 더 있다.
inline int titleLines(const std::string& kw) { return has(kw, "_TITLE") ? 1 : 0; }

// 정수 칸에 **실수**가 들어 있는가 — `0.33`, `1.0E+20` 같은 표기. LS-DYNA 는 정수 칸의
// 그런 글자를 우리와 다르게 읽는다(대개 앞자리만, 또는 0 으로).
inline bool looksReal(const std::string& s) {
    bool digit = false, mark = false;
    for (char c : s) {
        if (std::isdigit((unsigned char)c)) { digit = true; continue; }
        if (c == '.') { mark = true; continue; }
        if ((c == 'e' || c == 'E' || c == 'd' || c == 'D') && digit) { mark = true; continue; }
        if (c == '+' || c == '-') continue;
        return false;                       // 그 밖의 글자는 우리가 아는 수가 아니다
    }
    return digit && mark;
}

}  // namespace cards
}  // namespace KooRemapper
