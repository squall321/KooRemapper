#pragma once
// LS-DYNA 덱을 **스트리밍으로 훑는** 공용 보조 — 키워드 토큰·카드 칸·`*NODE` 줄·`*SET_NODE` 변종
//
// 왜 한 곳인가 (2026-10-11). 이 지식은 `cleanup-nodes` 안에만 있었고, `extract-parts` 가
// **같은 것을 전부** 필요로 했다(같은 덱을 같은 폭으로 읽어 같은 줄을 가려내야 한다).
// 이 리포는 같은 지식의 사본이 갈려 생긴 결함을 이미 여러 번 치렀다 — 요소 위상 표 여섯 벌
// (매뉴얼 §46) · 카드 칸 읽기(`parser/CardFields.h`) · 요소 카드 줄 수 사다리
// (`elementCardSpan`). 그래서 베끼지 않고 옮겼다.
//
// `CardFields.h` 와 무엇이 다른가 — 그쪽은 **한 줄을 칸으로 자르는 규칙**이고, 여기는
// **덱을 블록으로 걸어가는 규칙**이다(어느 줄이 데이터인가, `*NODE` 줄의 좌표는 어디인가,
// 어느 `*SET_NODE` 변종을 멤버로 읽을 수 있나).
//
// ★여기 담긴 것은 편의 함수가 아니라 **실측으로 값을 치른 규율**이다. 주석을 지우지 말라.
//
// @lat: [[modules/parser]]

#include "parser/CardFields.h"
#include "parser/ElementCardLayout.h"

#include <algorithm>
#include <cctype>
#include <sstream>
#include <string>
#include <string_view>
#include <vector>

namespace KooRemapper {
namespace deckscan {

using KooRemapper::cards::fieldsFixed;
using KooRemapper::cards::has;
using KooRemapper::cards::looksReal;
using KooRemapper::cards::toInt;
using KooRemapper::cards::trim;
using KooRemapper::cards::upper;

// ── 키워드 줄 ────────────────────────────────────────────────────────────────

// 키워드 줄 — 리더(`KFileReader::isKeywordLine`)와 LS-DYNA 의 규칙 그대로: **1열이 `*`** 이고 그다음이 글자다(「키워드 앞 `*` 는 1열」 ·
// Vol_I 17940). 들여쓴 `*` 줄 · `*` 뒤가 글자가 아닌 줄은 키워드가 아니라 앞 블록의 데이터다 — `*COMMENT` 글 속의 「  *END」 가 덱을
// 끝내지 않고 「  *NODE」 가 블록을 열지 않는다. 덱을 걷는 공용 걸음(닫힘 · 훑기 · 덧붙이는 자리 · 메시 쓰기)은 이것 하나를 쓴다(2026-11-08)
inline bool isKeywordLine(const std::string& l) {
    return l.size() > 1 && l[0] == '*' && std::isalpha(static_cast<unsigned char>(l[1])) != 0;
}

inline std::string keywordToken(const std::string& line) {
    size_t a = line.find_first_not_of(" \t");
    if (a == std::string::npos) return "";
    size_t b = line.find_first_of(" \t\r\n", a);
    return upper(line.substr(a, b == std::string::npos ? std::string::npos : b - a));
}

// 키워드 토큰에서 칸폭 접미사(`%` `+` `-`)를 뗀다 — `*ELEMENT_SOLID%` 도 솔리드다.
inline std::string kwBare(const std::string& tok) {
    std::string t = tok;
    while (!t.empty() && (t.back() == '%' || t.back() == '+' || t.back() == '-')) t.pop_back();
    return t;
}

// 데이터 줄 — 빈 줄 · `$` 주석 · 키워드 줄(`isKeywordLine` — 1열 규칙)이 아닌 줄. 들여쓴 `*` 줄은 데이터다(리더와 같다)
inline bool isDataLine(const std::string& l) {
    size_t g = l.find_first_not_of(" \t\r\n");
    if (g == std::string::npos) return false;
    return l[g] != '$' && !isKeywordLine(l);
}

// ── 덧붙이는 자리 — 주 덱의 첫 `*END` ──────────────────────────────────────────
// LS-DYNA 는 첫 `*END` 에서 읽기를 멈춘다(그 뒤 줄은 해석에 들지 않는다). 덱을 고쳐 쓰는 op 이 덧붙이는 카드는 **첫** `*END` 앞에
// **한 번** 넣는다 — `*END` 마다 넣으면 `*END` 가 둘인 덱에 같은 카드가 두 벌 나가고(둘째 벌은 읽히지 않는다), 마지막 `*END` 앞에
// 넣으면 읽히지 않으며, `*END` 가 없는데 넣지 않으면 카드가 조용히 빠진다(셋째 묶음 — contact · boundary · rbe · battery · database ·
// cnrb2solid · hfdamp · 11-08 squeeze 의 덧붙임 · map prestress 훅). 쓰기(`ModelAssembler::writeOutput` 의 `endInsertsDone`)와 같은 규칙이다.

// 첫 `*END` 줄의 차례(**1열이 `*`** 인 키워드 줄이고 토큰이 `*END` — 대소문자 · 칸폭 접미사 무관) · 없으면 줄 수. 들여쓴 `  *END` 는
// 키워드가 아니다 — LS-DYNA(「키워드 앞 `*` 는 1열」 · Vol_I 17940)와 `KFileReader::isKeywordLine` 이 앞 블록의 데이터로 읽는다. 예전엔
// 들여쓴 줄도 `*END` 로 보아 `*COMMENT` 글 속의 「  *END」 앞에 카드를 넣었다 — 그 줄이 넣은 블록의 데이터가 됐다(2026-11-08 재검토)
inline size_t firstEndLine(const std::vector<std::string>& lines) {
    for (size_t i = 0; i < lines.size(); ++i)
        if (isKeywordLine(lines[i]) && kwBare(keywordToken(lines[i])) == "*END") return i;
    return lines.size();
}

// 블록(여러 줄 글자)을 첫 `*END` 앞에 한 번 넣는다 — `*END` 가 없으면 끝에 붙인다
inline void insertBeforeFirstEnd(std::vector<std::string>& lines, const std::vector<std::string>& blocks, bool widen = true) {
    std::vector<std::string> add;
    for (const auto& block : blocks) {
        std::istringstream bs(block);
        std::string bl;
        while (std::getline(bs, bl)) add.push_back(bl);
    }
    // ★덱이 LONG(20 칸)이면 표준 폭으로 지은 새 카드를 20 칸으로 넓혀 넣는다(2026-11-22 · 3차 2판 — 예전엔 10 칸 카드가 rc 0 으로
    //   섞여 LS-DYNA 가 칸을 잘못 읽는 덱이 나갔다 · load · boundary · contact · relax · stabilize · database …). 덱 폭으로 지은
    //   절점 · 요소 줄과 제목 · 곡선 점 · 인클루드 이름은 그대로다(`widenGeneratedCards`)
    //   덱에서 베낀 줄(이미 20 칸)을 섞어 넣는 쪽은 `widen` 을 끄고 제가 지은 줄만 넓혀 넘긴다(ale 의 섹션 사본)
    if (widen) widenGeneratedCards(add, deckFieldWidth(lines));
    lines.insert(lines.begin() + static_cast<std::ptrdiff_t>(firstEndLine(lines)), add.begin(), add.end());
}

// ── 카드 칸 ──────────────────────────────────────────────────────────────────

// 카드 줄을 칸으로 나눈다 — 콤마가 있으면 자유형식, 아니면 **고정폭**.
//
// ⚠ 공백 토큰으로 되돌리는 것은 고정폭 칸 하나에 두 수가 들어 있을 때(= 덱이 실제로 어긋나
// 있을 때)뿐이다. 되돌림을 먼저 하면 요청서 §6 의 사고가 그대로 재현된다 — 절점 ID 8자리가
// 8칸을 꽉 채워 공백이 사라지고, `split()` 이 두 토큰으로 읽어 그 줄을 2줄 포맷으로 오판하며
// **연결성이 통째로 뒤섞인다**. 폭을 아는 자리에서는 폭만 믿는다.
inline std::vector<std::string> cardFields(const std::string& line, int fw) {
    std::string body = line;
    while (!body.empty() && (body.back() == '\r' || body.back() == '\n')) body.pop_back();
    if (body.find(',') != std::string::npos) {
        std::vector<std::string> out;
        std::string tok;
        for (char c : body) {
            if (c == ',') { out.push_back(trim(tok)); tok.clear(); }
            else tok += c;
        }
        out.push_back(trim(tok));
        return out;
    }
    std::vector<std::string> out = fieldsFixed(body, fw);
    bool misaligned = false;
    for (const auto& f : out)
        if (f.find(' ') != std::string::npos || f.find('\t') != std::string::npos) misaligned = true;
    if (!misaligned) return out;
    // 칸이 어긋난 덱 — 여기서만 공백 토큰으로 읽는다
    out.clear();
    std::istringstream iss(body);
    std::string t;
    while (iss >> t) out.push_back(t);
    return out;
}

inline int fieldInt(const std::vector<std::string>& f, size_t i) {
    int v = 0;
    if (i >= f.size()) return 0;
    if (!toInt(f[i], v)) return 0;
    return v;
}

// 줄의 첫 칸 글자(고정폭 w · 쉼표 줄은 첫 쉼표 앞 · 앞뒤 공백 뺌)
inline std::string firstField(const std::string& l, int w) {
    const size_t comma = l.find(',');
    return trim(comma != std::string::npos ? l.substr(0, comma) : l.substr(0, std::min(l.size(), static_cast<size_t>(w))));
}

// 줄의 첫 칸(`firstField`)이 정수 글자면 그 값(0 보다 크고 int 안) — 부호 `+` · 앞의 0 · 칸 폭을 다 채운 수(10 칸의 `1000000006` ·
// `0000000006` · long 20 칸)도 받는다(리더 `KFileReader::parseInt` · LS-DYNA 가 정수 칸에서 받는 꼴). 예전엔 숫자만 9 자리까지 받아(StepForge 리더의
// `raw[:10].strip().isdigit()`) 쌓인 묶음의 `+6` · `0000000006` · 10 자리 SECID 를 놓쳤다 — offset 이 SECID 6 을 다시 냈고 이월 적용이 「+9」 옆에
// 새 섹션 9 를 썼다(적대적 검토 11-08 S8). 카드 묶음을 못 가른 자리부터 행마다 첫 칸을 넉넉히 셀 때도 쓴다(섹션 SECID · 재질 MID — 그 블록에 쌓인
// 다른 번호일 수 있다). 실수 · 글자 · `-` 는 세지 않는다(제목 `12 mm plate` · 두께 `2.0` 은 번호가 아니다) — 자리를 아는 번호 칸(묶음의 Card 1)의
// 실수 꼴 정수(`6.0`)는 소비자가 `carryover::integralField` 로 따로 읽는다(섹션 묶음 훑기 · `matids`)
inline bool digitsField(const std::string& l, int w, int& v) {
    const std::string f = firstField(l, w);
    size_t p = (!f.empty() && f[0] == '+') ? 1u : 0u;
    if (p >= f.size() || !std::all_of(f.begin() + static_cast<std::ptrdiff_t>(p), f.end(),
                                      [](char c) { return std::isdigit(static_cast<unsigned char>(c)) != 0; }))
        return false;
    while (p + 1 < f.size() && f[p] == '0') ++p;   // 앞의 0
    if (f.size() - p > 10) return false;            // int 밖
    const long long x = std::stoll(f.substr(p));
    if (x <= 0 || x > 2147483647LL) return false;
    v = static_cast<int>(x);
    return true;
}

// 우리가 모델링하지 않은 키워드에서 정수를 **최대한 많이** 긁는다 — 8칸·10칸·공백 토큰의
// 합집합이고 실수 표기는 버린다. 과포함은 '남기는' 쪽이라 안전한 방향이다.
//
// ⚠ `*SET_NODE_*` 블록을 여기 보내면 안 된다 — 운영 덱의 '전체 절점' 세트가 모든 절점 ID 를
// 글자 그대로 담고 있어서, 그것을 참조로 세면 고아가 **전부** 가려진다(실측으로 재현했다:
// 13.4M 절점 덱에서 고아 118,568개가 '전부 참조됨' 으로 나온 원인이 이것이다).
inline void harvestInts(const std::string& line, std::vector<int>& out, bool minusToo = false) {   // minusToo — 음수로 적은 번호도 그 절댓값으로
    auto take = [&out, minusToo](const std::vector<std::string>& f, size_t from) {
        for (size_t q = from; q < f.size(); ++q) {
            if (f[q].empty() || looksReal(f[q])) continue;
            int v = 0;
            if (toInt(f[q], v) && (v > 0 || (minusToo && v < 0))) out.push_back(v < 0 ? -v : v);
        }
    };
    take(fieldsFixed(line, 8), 0);
    take(fieldsFixed(line, 10), 0);
    std::vector<std::string> ws;
    {
        std::string cur;
        for (char c : line) {
            if (c == ',' || c == ' ' || c == '\t' || c == '\r') {
                if (!cur.empty()) { ws.push_back(cur); cur.clear(); }
            } else cur += c;
        }
        if (!cur.empty()) ws.push_back(cur);
    }
    take(ws, 0);
}

// ── 정렬 집합 ────────────────────────────────────────────────────────────────

inline void sortUnique(std::vector<int>& v) {
    std::sort(v.begin(), v.end());
    v.erase(std::unique(v.begin(), v.end()), v.end());
}

inline bool inSorted(const std::vector<int>& v, int x) {
    return std::binary_search(v.begin(), v.end(), x);
}

// ── 경로 ─────────────────────────────────────────────────────────────────────

inline std::string dirOf(const std::string& path) {
    size_t s = path.find_last_of("/\\");
    return s == std::string::npos ? std::string(".") : path.substr(0, s);
}

inline std::string joinPath(const std::string& dir, const std::string& rel) {
    if (rel.empty()) return rel;
    if (rel[0] == '/' || (rel.size() > 1 && rel[1] == ':')) return rel;   // 절대 경로
    if (dir.empty() || dir == ".") return rel;
    return dir + "/" + rel;
}

// ── `*NODE` 줄 ───────────────────────────────────────────────────────────────

// 표준 포맷은 (I8,3F16,2I8), i10 은 (I10,3F16,2I10), long 은 (I20,3F20,2I20) — 정수 칸 폭이
// 바뀌면 실수 칸 폭도 같이 바뀐다(`ElementCardLayout::realFieldWidth`).
//
// 한 줄을 NID · X · Y · Z · TC · RC 여섯 칸의 글로 — **빈 칸은 빈 글**이다(기본값 0 · Vol_I 35-2). 덱 리더(`KFileReader` · `ShellReader`)와
// 줄을 훑는 op 이 모두 이것으로 읽는다(2026-12-26 — 예전엔 읽는 자리마다 규칙이 달랐다. 리더는 쉼표 · 빈칸으로 가른 낱말을 먼저 보아 빈 칸이 든
// 줄의 뒤 값을 앞 칸으로 당기거나(`…  1.0  (빈 칸)  3.0  0  0` 의 y 가 3.0 · rc 0) 절점을 통째로 버렸고(`5,,1.0,` · 줄 끝의 빈 칸), 쉼표 줄의
// `1.0+1` 을 붙은 두 수로 보아 버렸다).
//   · 쉼표 줄(첫 쉼표 앞의 글이 하나)은 쉼표마다 한 칸이다.
//   · 그 밖의 줄은 **칸대로** — 칸이 모두 수이거나 비었으면 LS-DYNA 가 읽는 그 읽기다. 좌표가 부호로 붙은 줄(`12345678-1.0E+01-2.0E+01`)도 여기다.
//   · 칸에 맞춰 쓰지 않은 줄(8 칸 덱에 번호를 10 칸 · 좌표를 20 칸으로 적은 것 — 리포의 예제 · 자체 산출에 많다)은 빈칸으로 가른 낱말 차례다.
//   · 둘 다 아니면(칸에 글자가 섞였다) 낱말이 넷 이상이고 붙은 수가 없으면 낱말, 아니면 칸 — 값은 앞머리만 수로 읽힌다.
// `$` 뒤는 보지 않는다. 절점 줄로 볼 수 없으면 None · 낱말이 넷이 안 되는 줄은 Short(번호는 읽힌다 — 덱 리더는 담지 않는다)
enum class NodeLineAs { None, Short, Cells, Words, Comma };
inline NodeLineAs splitNodeLine(std::string_view s, int fw, std::string_view (&f)[6]) {
    s = s.substr(0, s.find('$'));
    for (auto& c : f) c = std::string_view();
    const auto gap = [](char c) { return c == ' ' || c == '\t' || c == '\r' || c == '\n'; };
    // 낱말(쉼표 · 빈칸으로 가름)과 그 자리 — 여섯 칸 뒤의 글은 하나만 더 센다
    size_t at[7], to[7], n = 0, comma = std::string_view::npos;
    bool commaLine = false;
    for (size_t i = 0; i < s.size() && n < 7;) {
        if (s[i] == ',' && comma == std::string_view::npos) { comma = i; commaLine = n <= 1; }
        if (gap(s[i]) || s[i] == ',') { ++i; continue; }
        size_t j = i + 1;
        while (j < s.size() && !gap(s[j]) && s[j] != ',') ++j;
        at[n] = i; to[n++] = j; i = j;
    }
    if (n == 0) return NodeLineAs::None;
    const auto word = [&](size_t k) { return k < n ? s.substr(at[k], to[k] - at[k]) : std::string_view(); };
    const auto words = [&](NodeLineAs as) { for (size_t k = 0; k < 6; ++k) f[k] = word(k); return as; };
    const auto trimmed = [&](std::string_view t) {
        while (!t.empty() && gap(t.front())) t.remove_prefix(1);
        while (!t.empty() && gap(t.back())) t.remove_suffix(1);
        return t;
    };
    const auto real = [](std::string_view t) { return cards::realText(t.data(), t.data() + t.size()); };
    const auto whole = [](std::string_view t) {   // 정수 글
        if (!t.empty() && (t.front() == '+' || t.front() == '-')) t.remove_prefix(1);
        return !t.empty() && std::all_of(t.begin(), t.end(), [](char c) { return c >= '0' && c <= '9'; });
    };
    if (commaLine) {
        bool mixed = false;                                  // 쉼표 사이에 낱말이 둘 — `1, 0.0 0.0 0.0`(예전처럼 낱말 차례)
        for (size_t k = 0, p = 0; k < 6 && p <= s.size(); ++k) {
            const size_t e = std::min(s.find(',', p), s.size());
            f[k] = trimmed(s.substr(p, e - p));
            mixed = mixed || std::any_of(f[k].begin(), f[k].end(), gap);
            p = e + 1;
        }
        return mixed ? words(n >= 4 ? NodeLineAs::Words : NodeLineAs::Short) : NodeLineAs::Comma;
    }
    const size_t iw = static_cast<size_t>(fw), rw = static_cast<size_t>(KooRemapper::realFieldWidth(fw));
    const size_t from[7] = {0, iw, iw + rw, iw + 2 * rw, iw + 3 * rw, 2 * iw + 3 * rw, 3 * iw + 3 * rw};
    bool aligned = n >= 4;                                   // 낱말이 저마다 제 칸 안 — 보통의 줄. 두 읽기가 같다
    for (size_t k = 0; aligned && k < n && k < 6; ++k) aligned = at[k] >= from[k] && to[k] <= from[k + 1];
    if (aligned) return words(NodeLineAs::Cells);
    const auto cells = [&] {
        for (size_t k = 0; k < 6; ++k) f[k] = from[k] < s.size() ? trimmed(s.substr(from[k], from[k + 1] - from[k])) : std::string_view();
        return NodeLineAs::Cells;
    };
    const bool byWord = n >= 4 && whole(word(0)) && real(word(1)) && real(word(2)) && real(word(3));
    bool shares = false;                                     // 한 칸에 낱말이 둘 — 칸대로 쓴 줄이 아니다(값을 보지 않고 안다)
    for (size_t k = 1, c = 0; !shares && k < n && k < 6; ++k) {
        while (c < 6 && from[c + 1] < to[k - 1]) ++c;
        shares = c < 6 && at[k] < from[c + 1];
    }
    if (!(shares && byWord)) {
        cells();
        const auto realOrBlank = [&](std::string_view t) { return t.empty() || real(t); };
        const bool coords = whole(f[0]) && realOrBlank(f[1]) && realOrBlank(f[2]) && realOrBlank(f[3]);
        const bool holds = (f[4].empty() || whole(f[4])) && (f[5].empty() || whole(f[5]));
        size_t filled = 0, inside = 0;                       // 찬 칸과 낱말의 수가 다르면 낱말 하나가 두 칸에 걸쳤다
        for (const auto& c : f) filled += c.empty() ? 0 : 1;
        for (size_t k = 0; k < n; ++k) inside += at[k] < from[6] ? 1 : 0;
        if (coords && (!byWord || (holds && filled == inside))) return NodeLineAs::Cells;
    }
    if (byWord) return words(NodeLineAs::Words);
    // 어느 쪽으로도 수가 아닌 칸이 있다 — 예전처럼 낱말 넷 이상이고 붙은 수가 없으면 낱말, 아니면 칸
    const auto glued = [&](std::string_view t) {             // 맨 앞도 지수 표기 뒤도 아닌 부호 — 수 두 개가 붙었다
        for (size_t c = 1; c < t.size(); ++c)
            if ((t[c] == '+' || t[c] == '-') && t[c - 1] != 'e' && t[c - 1] != 'E' && t[c - 1] != 'd' && t[c - 1] != 'D') return !real(t);
        return false;
    };
    bool stuck = false;
    for (size_t k = 0; k < n && k < 6; ++k) stuck = stuck || glued(word(k));
    if (n >= 4 && !stuck) return words(NodeLineAs::Words);
    if (s.size() >= from[4]) return cells();
    return words(NodeLineAs::Short);
}

// *NODE 한 줄의 번호와 좌표 — 좌표를 못 읽은 칸은 0. 번호가 양의 정수가 아니면 false
inline bool readNodeLine(const std::string& line, int fw, int& nid, double xyz[3]) {
    nid = 0;
    xyz[0] = xyz[1] = xyz[2] = 0.0;
    std::string_view f[6];
    if (splitNodeLine(line, fw, f) == NodeLineAs::None || !toInt(std::string(f[0]), nid) || nid <= 0) return false;
    for (size_t k = 0; k < 3; ++k) cards::leadReal(f[k + 1].data(), f[k + 1].data() + f[k + 1].size(), xyz[k]);
    return true;
}

// *NODE 한 줄의 번호만(좌표를 셈하지 않는다) — 양의 정수가 아니면 0
inline int nodeLineId(std::string_view line, int fw) {
    std::string_view f[6];
    int nid = 0;
    return splitNodeLine(line, fw, f) != NodeLineAs::None && toInt(std::string(f[0]), nid) && nid > 0 ? nid : 0;
}

// ── `*SET_NODE_*` 변종 ───────────────────────────────────────────────────────

// 멤버를 ID 로 **읽을 수 있는** 변종만 정리(prune) 대상이다.
//   LIST   : `*SET_NODE` · `*SET_NODE_LIST` — 멤버 ID 8개/줄
//   COLUMN : `*SET_NODE_COLUMN` — 한 줄에 NID 하나 + 실수 4개
//   OPAQUE : `_GENERATE`(범위) · `_GENERAL`(옵션 코드) · `_ADD`/`_INTERSECT`(세트 ID)
//            → **정리하지 않고**, 이름하는 절점을 전부 남긴다(범위는 펼친다).
enum class SetKind { LIST, COLUMN, OPAQUE };

inline SetKind classifySetNode(const std::string& kw) {
    if (has(kw, "_GENERATE") || has(kw, "_GENERAL") || has(kw, "_INTERSECT") ||
        has(kw, "_ADD") || has(kw, "_INTERVAL"))
        return SetKind::OPAQUE;
    if (has(kw, "_COLUMN")) return SetKind::COLUMN;
    return SetKind::LIST;
}


}  // namespace deckscan
}  // namespace KooRemapper
