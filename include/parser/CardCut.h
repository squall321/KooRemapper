// 카드 줄을 칸으로 쪼개고 블록 줄을 가르는 보조 — 절점·파트·요소 참조 정본(NodeRefs·IdRefs)이 같이 쓴다
#pragma once

#include "parser/CardFields.h"
#include "parser/DeckScan.h"

#include <algorithm>
#include <sstream>
#include <string>
#include <vector>

namespace KooRemapper {
namespace cardcut {

// 키워드 줄 — 공용 1열 규칙(`deckscan::isKeywordLine` · 리더와 같다 · 2026-11-08). 들여쓴 `*` 줄은 앞 블록의 데이터다
inline bool isKeywordLine(const std::string& l) { return deckscan::isKeywordLine(l); }
inline bool isCommentLine(const std::string& l) {
    const size_t g = l.find_first_not_of(" \t");
    return g != std::string::npos && l[g] == '$';
}
inline bool isBlank(const std::string& l) { return l.find_first_not_of(" \t\r\n") == std::string::npos; }

// 카드 줄을 칸으로 — 쉼표 줄이면 자유형식, 아니면 **고정폭**(칸 안에 공백이 남으면 어긋난 줄이라 공백 토큰).
// 규율은 `deckscan::cardFields` 와 같다. `fixed` 가 참일 때만 칸 자리(열)가 뜻을 가진다.
struct Cut { std::vector<std::string> f; bool fixed = false; };
inline Cut cut(const std::string& line, int w) {
    std::string body = line.substr(0, cards::cardLength(line, w));
    while (!body.empty() && (body.back() == '\r' || body.back() == '\n')) body.pop_back();
    Cut c;
    c.fixed = !cards::commaCard(body);
    if (c.fixed) {
        c.f = cards::fieldsFixed(body, w);
        c.fixed = !cards::misalignedCells(c.f, w);
    }
    if (!c.fixed) c.f = deckscan::cardFields(body, w);
    return c;
}

// *PART 카드의 칸 — 칸으로 가른다(낱말로만 읽으면 왼쪽으로 붙여 적은 칸 옆에 오른쪽으로 붙여 적은 번호가 맞붙어 「2」 와 「0」 을 20 으로 읽는다 · 2026-12-26). 칸으로 읽어
// SECID 가 빈 줄은 칸이 어긋난 카드로 보고 전처럼 낱말로 되돌린다. 리더(`KFileReader::parsePartSection`)와 `info --strict` 의 참조 검사가 같이 쓴다
inline std::vector<std::string> partCells(const std::string& line, int w) {
    std::vector<std::string> f = cut(line, w).f;
    if (f.size() < 2 || !f[1].empty() || cards::commaCard(line)) return f;
    f.clear();
    std::istringstream in(line.substr(0, cards::cardLength(line, w)));
    for (std::string t; in >> t;) f.push_back(t);
    return f;
}

// 줄이 '데이터 줄 모양' 인가 — `$` 앞의 여덟 칸(10칸 고정폭 · 쉼표 줄은 쉼표마다)에서 빈 칸을 뺀 모든 칸이 수이고 둘 이상이면 데이터 줄이다.
// `_TITLE` 카드에서 제목 줄이 빠졌는지 가리는 자리가 쓴다. 제목은 글자가 섞이므로(`7075-T6 aluminum` · `2024 T3`) 걸리지 않는다
inline bool looksLikeData(const std::string& raw) {
    const std::string line = raw.substr(0, raw.find('$'));
    int numeric = 0;
    for (const auto& f : cards::commaCard(line) ? deckscan::cardFields(line, 10) : cards::fieldsFixed(line.substr(0, 80), 10)) {
        if (f.empty()) continue;              // 빈 칸은 LS-DYNA 에서 0 이다
        if (!cards::realText(f)) return false;
        ++numeric;
    }
    return numeric >= 2;
}

// 줄의 칸 하나를 바꿔 쓴다 — 칸은 `cut` 이 읽는 그 자리(콤마 줄의 토큰 · 고정폭 칸 · 어긋난 줄의 공백 토큰)이고 다른 칸 · `$` 뒤 글은 그대로다.
inline void setField(std::string& line, int w, size_t q, const std::string& text) {
    const size_t cm = std::min(line.find('$'), line.size());
    std::string body = line.substr(0, cm);
    const std::string tail = line.substr(cm);
    size_t b = 0, e = 0;   // 바꿀 자리 [b, e)
    if (cards::commaCard(body)) {
        for (size_t k = 0; k < q; ++k) {
            b = body.find(',', b);
            if (b == std::string::npos) { body += ','; b = body.size() - 1; }
            ++b;
        }
        e = std::min(body.find(',', b), body.size());
    } else if (cut(body, w).fixed) {
        b = q * static_cast<size_t>(w);
        e = b + static_cast<size_t>(w);
        if (body.size() < e) body.resize(e, ' ');
    } else {
        for (size_t k = 0; k <= q; ++k) {
            b = std::min(body.find_first_not_of(" \t", e), body.size());
            e = std::min(body.find_first_of(" \t", b), body.size());
        }
    }
    const std::string pad(e - b > text.size() ? e - b - text.size() : 0, ' ');   // 오른쪽 맞춤
    line = body.substr(0, b) + pad + text + body.substr(e) + tail;
}

// 키워드 블록 하나 — 키워드 줄과 데이터 줄(주석을 뺀다 · 빈 줄은 카드다 · 끝의 빈 줄은 여백이라 뗀다).
struct Block { size_t kwLine = 0; std::string kw; std::vector<size_t> data; };
inline std::vector<Block> blocks(const std::vector<std::string>& L) {
    std::vector<Block> out;
    for (size_t i = 0; i < L.size();) {
        if (!isKeywordLine(L[i])) { ++i; continue; }
        Block b;
        b.kwLine = i;
        b.kw = deckscan::kwBare(deckscan::keywordToken(L[i]));
        size_t j = i + 1;
        for (; j < L.size() && !isKeywordLine(L[j]); ++j)
            if (!isCommentLine(L[j])) b.data.push_back(j);
        while (!b.data.empty() && isBlank(L[b.data.back()])) b.data.pop_back();
        out.push_back(std::move(b));
        i = j;
    }
    return out;
}

}  // namespace cardcut
}  // namespace KooRemapper
