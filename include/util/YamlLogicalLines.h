// YAML 논리 줄 앞단 — 여러 줄에 걸친 값(흐름 목록 · 접힌 평문 · 접힌 따옴표 · 블록 스칼라)을 한 줄로 모아 줄 단위 파서 모두가 같은 값을 읽게 한다
#pragma once

#include "util/YamlComment.h"

#include <algorithm>
#include <cctype>
#include <cstdio>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

namespace KooRemapper {

// 왜 있나 (2026-12-04 · 사용자 결정 「쓰는 쪽은 안 접고 읽는 쪽은 이어 읽는다」).
//   op 파서 마흔여 개는 저마다 파일을 열고 std::getline 으로 줄마다 'key: value' 를 읽는다. PyYAML(기본 폭 80)은 긴 값을 접어 쓴다 —
//   흐름 목록 'target_pids: [2,\n  3]' · 접힌 평문 'expression: … +\n  0.05 * x1/L1' · 끝 '\' 로 잇는 큰따옴표 "아…\\\n  다…".
//   예전엔 첫 줄만 값으로 읽고 이어진 줄은 버리거나(조용히 다른 값) 키로 읽었다('QA team, status' 라는 모르는 키).
//   블록 스칼라('notes: |')의 내용 줄도 카드 키가 아닌 op 은 진짜 키로 읽었다 — 'notes: |' 안의 'model: other.k' 가 모델을 바꿨다.
//   그래서 파서가 줄을 읽기 전에 한 번, YAML 이 정한 대로 논리 줄을 만든다.
//     흐름 목록 · 매핑   → 괄호가 닫힐 때까지 이어 한 줄(줄 사이 주석은 뗀다)
//     따옴표 스칼라      → 닫는 따옴표까지 이어 한 줄(줄바꿈은 공백 하나 · 빈 줄은 \n · 큰따옴표 끝 '\' 는 그냥 잇는다)
//     평문 스칼라        → 키 열(목록 항목 값이면 대시 열)보다 깊은 다음 줄들을 공백 하나로 잇는다(빈 줄은 \n)
//     블록 스칼라 '|' '>' → 카드 키(keepBlockKeys — material_card 등)는 줄째 그대로 두고(파서가 카드 규칙으로 읽는다),
//                          그 밖의 키는 값을 YAML 대로 풀어 한 줄 큰따옴표 값으로 바꾼다
//     홑 값 블록 목록   → 접을 키(foldListKeys — op 마다 준다)의 「- 값」 줄들을 한 줄 목록 `키: [a, b]` 로(2026-12-23) — 한 줄 꼴만 읽던 칸이
//                          여러 줄 꼴을 말없이 버리거나 빈 목록으로 읽었다. 항목이 홑 값이 아니면 거절한다
//     키와 같은 열의 대시 → 키보다 두 칸 들여 쓴 꼴로 민다(2026-12-23 · 목록에 든 줄 모두) — 뜻은 같고, 대시가 더 깊을 때만 읽던 리더가 있었다
//     따옴표로 감싼 키   → 맨 키로(2026-12-26 · 흐름 매핑 안도) — YAML 에서는 같은 키인데 리더들이 따옴표째 견줘 모르는 키로 보고 값을 버렸다
//   이을 수 없는 꼴(닫히지 않은 따옴표 · 괄호, 이어지는 줄에 ': ' 가 있는 평문, 주석 뒤에 더 깊은 줄, 얕은 블록 내용)은 거절한다 —
//   조용히 버리지 않는다(rc 1).
//   이어 만든 값은 다시 YAML 한 줄 꼴로 적으므로(큰따옴표는 이스케이프 그대로, 작은따옴표는 '' 그대로) 파서의 값 풀기
//   (yamlDecodeQuotedScalar)가 예전과 같은 규칙으로 푼다.

// 블록 스칼라를 줄째 두는 카드 키 — assemble · 단독 restack · offset 파서가 카드 규칙(제목 자리 빈 줄 · 얕은 줄 · '>' 거절)으로 읽는다
inline const std::vector<std::string>& yamlCardBlockKeys() {
    static const std::vector<std::string> k = {"material_card", "czm_material_card", "material_cards"};
    return k;
}

// 문자열을 YAML 큰따옴표 한 줄 값으로 적는다 — 역슬래시 · 큰따옴표 · 제어 문자는 이스케이프, 나머지(UTF-8 포함)는 그대로
inline std::string yamlDoubleQuote(const std::string& s) {
    std::string o = "\"";
    for (unsigned char c : s) {
        switch (c) {
            case '\\': o += "\\\\"; break;
            case '"':  o += "\\\""; break;
            case '\n': o += "\\n"; break;
            case '\t': o += "\\t"; break;
            case '\r': o += "\\r"; break;
            default:
                if (c < 0x20 || c == 0x7f) {
                    char b[8];
                    std::snprintf(b, sizeof(b), "\\x%02X", (unsigned)c);
                    o += b;
                } else {
                    o += (char)c;
                }
        }
    }
    return o + "\"";
}

// 제어 문자(C0 · DEL)가 들었는가 — 파일 이름 · 경로 · 카드 글에 쓰면 안 되는 글자
inline bool yamlHasControlChar(const std::string& s) {
    for (unsigned char c : s)
        if (c < 0x20 || c == 0x7f) return true;
    return false;
}

// 값이 파일 이름 · 경로 · 카드 글(제목 · 키워드)로 쓰이는 키인가 — 모든 op 이 같은 이름을 같은 뜻으로 쓴다.
// 이름 그대로 든 것과 꼬리(_file · _path · _dir · _deck · _mesh · _title · _prefix)로 가린다
inline bool yamlIsPathOrTextKey(const std::string& key) {
    static const char* const names[] = {
        // 경로 · 파일 이름
        "model", "base_model", "output", "input", "mesh", "file", "deck", "plan", "report", "fragment", "fragment_map",
        "range_diff", "entities", "old_deck", "new_deck", "reference", "ref", "curve", "groups", "folded", "material_db",
        "dynain", "dat", "flat_detail", "detail_flat", "flat_stack", "bent", "bent_shell", "shell_bent", "compare",
        "free_output", "include",
        // 카드 글 — 파트 · 층 · 접촉 제목, 키워드 줄
        "title", "part_title", "name", "title_prefix", "heading", "keyword", "keywords"};
    for (const char* n : names)
        if (key == n) return true;
    static const char* const tails[] = {"_file", "_path", "_dir", "_deck", "_mesh", "_title", "_prefix"};
    for (const char* t : tails) {
        const std::string ts(t);
        if (key.size() > ts.size() && key.compare(key.size() - ts.size(), ts.size(), ts) == 0) return true;
    }
    return false;
}

// 흐름 꼴 `{…}` 로 적어도 줄 꼴로 펴서 넘기는 구역(2026-12-26) — 이 구역을 읽는 리더는 줄 꼴만 읽어, 흐름 꼴로 적은 값을 말없이 버리거나(rc 0) 켜고 끄는 값으로 읽어
//   껐다(meshfix `adaptive` · tetremesh `iterate`). 맨 위의 이 이름과 두 겹 구역(materials · reference · variable_density)의 바로 아래 키만 편다 — 그 밖의 `{…}` 값은
//   리더가 제 꼴로 읽거나 거절한다. warpage 의 data_bbox 는 operations[] 항목 안에도 온다
inline bool yamlIsBlockSection(const std::string& key, int keyCol, const std::string& parent, int parentCol) {
    static const char* const names[] = {
        "material", "relax", "prestress",                       // 단독 op · assemble · squeeze · map
        "gmsh", "adaptive", "boundary", "quality",              // meshfix(quality 는 tetremesh 도)
        "selection", "iterate", "patch", "improve", "tetgen",   // tetremesh
        "geometry", "layer_thickness", "materials", "pouch", "wound", "tabs", "pcm", "indenter", "ground_plate", "contact", "swelling", "batch",   // battery
        "ascii", "binary", "extent", "detonation",              // database · ale
        "reference", "variable_density", "cross_section", "options"};   // generate-var
    if (key == "data_bbox") return true;
    if (keyCol > 0) return parentCol == 0 && (parent == "materials" || parent == "reference" || parent == "variable_density");
    for (const char* n : names)
        if (key == n) return true;
    return false;
}

// 제어 문자 거절 글 — 끝은 늘 「Windows 경로는 작은따옴표로」(사용자 결정 2026-12-04)
inline std::string yamlControlCharMessage(const std::string& key, int lineNo) {
    return "YAML " + std::to_string(lineNo) + "번째 줄: " + key +
           " 값에 제어 문자(줄바꿈 · 탭 · CR 등)가 있다 — 파일 이름 · 경로 · 카드 글에 쓸 수 없다. 큰따옴표 안의 역슬래시는 "
           "이스케이프로 풀린다(\\n · \\t · \\r · \\b · \\a …) — Windows 경로는 작은따옴표로";
}

namespace yaml_logical_detail {

// 한 줄의 구조 — 들여쓰기 · 대시 · 키 · 값 자리
struct LineShape {
    int indent = 0;
    int dashCol = -1;       // 마지막 '- ' 의 열(없으면 -1)
    int keyCol = -1;        // 매핑 키가 시작하는 열(없으면 -1)
    std::string key;        // 매핑 키(따옴표 키는 푼 값)
    size_t valueAt = 0;     // 값이 시작하는 글자 자리(앞 공백 뒤)
    bool hasKey = false;
    int nodeCol() const {   // 값이 기대는 부모 열 — 이어지는 줄은 이보다 깊어야 한다
        if (hasKey) return keyCol;
        if (dashCol >= 0) return dashCol;
        return indent;
    }
};

inline LineShape shapeOf(const std::string& ln) {
    LineShape s;
    size_t p = 0;
    while (p < ln.size() && ln[p] == ' ') ++p;
    s.indent = (int)p;
    // '- ' 대시(여러 겹 '- - ' 도)
    while (p < ln.size() && ln[p] == '-' && (p + 1 == ln.size() || ln[p + 1] == ' ')) {
        s.dashCol = (int)p;
        ++p;
        while (p < ln.size() && ln[p] == ' ') ++p;
    }
    s.valueAt = p;
    if (p >= ln.size()) return s;
    // 키 — 따옴표 키는 닫는 따옴표 뒤의 ':' , 평문 키는 ': ' 또는 줄 끝 ':' (YAML 규칙)
    const char c0 = ln[p];
    if (c0 == '"' || c0 == '\'') {
        size_t close = yamlQuoteClose(ln, p);
        if (close != std::string::npos) {
            size_t q = close + 1;
            while (q < ln.size() && ln[q] == ' ') ++q;
            if (q < ln.size() && ln[q] == ':' && (q + 1 == ln.size() || ln[q + 1] == ' ')) {
                s.hasKey = true;
                s.keyCol = (int)p;
                s.key = yamlDecodeQuotedScalar(ln.substr(p, close - p + 1));
                size_t v = q + 1;
                while (v < ln.size() && ln[v] == ' ') ++v;
                s.valueAt = v;
            }
        }
        return s;
    }
    if (c0 == '[' || c0 == '{' || c0 == '#' || c0 == '|' || c0 == '>') return s;   // 값(흐름 · 주석 · 블록)
    for (size_t i = p; i < ln.size(); ++i) {
        if (ln[i] == '#' && i > p && (ln[i - 1] == ' ' || ln[i - 1] == '\t')) break;   // 주석부터는 키가 없다
        if (ln[i] == ':' && (i + 1 == ln.size() || ln[i + 1] == ' ' || ln[i + 1] == '\t')) {
            s.hasKey = true;
            s.keyCol = (int)p;
            s.key = yamlTrimEdges(ln.substr(p, i - p));
            size_t v = i + 1;
            while (v < ln.size() && (ln[v] == ' ' || ln[v] == '\t')) ++v;
            s.valueAt = v;
            return s;
        }
    }
    return s;
}

inline bool blankLine(const std::string& ln) { return ln.find_first_not_of(" \t") == std::string::npos; }

// 큰따옴표 몸에서 줄 끝 '\' 가 줄바꿈 이스케이프인가(홀수 개)
inline bool endsWithEscapedBreak(const std::string& t) {
    size_t bs = 0;
    while (bs < t.size() && t[t.size() - 1 - bs] == '\\') ++bs;
    return (bs % 2) == 1;
}

// 끝 공백을 뗀다 — 큰따옴표 안에서 '\ ' 로 이스케이프한 공백은 남긴다
inline void rstripUnescaped(std::string& t, bool dq) {
    while (!t.empty() && (t.back() == ' ' || t.back() == '\t')) {
        if (dq) {
            size_t bs = 0;
            while (bs + 1 < t.size() && t[t.size() - 2 - bs] == '\\') ++bs;
            if (bs % 2 == 1) break;
        }
        t.pop_back();
    }
}

// 따옴표로 감싼 키를 맨 키로 적어도 되나 — 영문자 · 숫자 · 밑줄 · 점 · 빼기뿐일 때만(op 의 키가 모두 이 꼴이다). 다른 글자가 든 키는 따옴표째 둔다
inline bool plainKey(const std::string& k) {
    if (k.empty() || k[0] == '-') return false;
    for (unsigned char c : k)
        if (!std::isalnum(c) && c != '_' && c != '.' && c != '-') return false;
    return true;
}

// 줄 ln 의 at 에서 시작하는 따옴표 키(「"pid"」)를 맨 키로 고쳐 적는다. 키가 아니거나 맨 키로 적을 수 없으면 그대로
inline void bareKeyAt(std::string& ln, size_t at) {
    if (at >= ln.size() || (ln[at] != '"' && ln[at] != '\'')) return;
    const size_t close = yamlQuoteClose(ln, at);
    if (close == std::string::npos) return;
    const std::string k = yamlDecodeQuotedScalar(ln.substr(at, close - at + 1));
    if (plainKey(k)) ln.replace(at, close - at + 1, k);
}

// 한 줄로 이은 흐름 매핑 · 목록(at 부터)의 따옴표 키를 맨 키로 — 「{ "pid": 1 }」 · JSON 꼴 「{"pid":1}」. 뒤의 것은 쌍점 뒤에 빈칸도 넣는다(맨 키는 「pid:1」 이
// 한 글자열이다). 값의 따옴표는 건드리지 않는다
inline void bareFlowKeys(std::string& ln, size_t at) {
    std::string open;   // 열린 괄호의 차례
    char prev = 0;      // 따옴표 밖의 앞 글자(빈칸 빼고)
    for (size_t p = at; p < ln.size(); ++p) {
        const char c = ln[p];
        if (c == ' ') continue;
        if ((c == '"' || c == '\'') && (prev == '[' || prev == '{' || prev == ',' || prev == ':')) {
            size_t close = yamlQuoteClose(ln, p);
            if (close == std::string::npos) return;
            const size_t colon = ln.find_first_not_of(' ', close + 1);
            if (open.back() == '{' && prev != ':' && colon != std::string::npos && ln[colon] == ':') {
                const size_t was = ln.size();
                bareKeyAt(ln, p);
                close = colon - (was - ln.size());   // 이제 쌍점 자리
                if (was != ln.size() && close + 1 < ln.size() && ln[close + 1] != ' ') ln.insert(close + 1, " ");
            }
            p = close;
            prev = ln[p];
            continue;
        }
        if (c == '[' || c == '{') open += c;
        if ((c == ']' || c == '}') && !open.empty()) open.pop_back();
        if (open.empty()) return;   // 괄호가 닫혔다 — 뒤는 주석이다
        prev = c;
    }
}

// 여러 줄 따옴표 스칼라를 이어 한 줄 꼴(따옴표째)로 만든다. lines[li] 의 valueAt 부터 시작한다.
// 성공하면 joined(따옴표째) · rest(닫는 따옴표 뒤 그 줄의 나머지) · endLine.
inline bool joinQuoted(const std::vector<std::string>& lines, size_t li, size_t at, std::string& joined,
                       std::string& rest, size_t& endLine, std::string& err) {
    const char q = lines[li][at];
    const bool dq = (q == '"');
    std::string body;        // 큰따옴표: 이스케이프를 그대로 둔 몸 · 작은따옴표: '' 를 그대로 둔 몸
    bool needNewline = false;   // 작은따옴표 안에 빈 줄(\n) — 한 줄 작은따옴표로 못 적어 큰따옴표로 바꾼다
    std::string sqDecoded;      // 작은따옴표를 큰따옴표로 바꿀 때 쓸 푼 값
    std::string cur = lines[li].substr(at + 1);
    size_t i = li;
    for (;;) {
        size_t p = 0, closeAt = std::string::npos;
        while (p < cur.size()) {
            if (dq) {
                if (cur[p] == '\\') { p += 2; continue; }
                if (cur[p] == '"') { closeAt = p; break; }
            } else if (cur[p] == '\'') {
                if (p + 1 < cur.size() && cur[p + 1] == '\'') { p += 2; continue; }
                closeAt = p;
                break;
            }
            ++p;
        }
        if (closeAt != std::string::npos) {
            const std::string piece = cur.substr(0, closeAt);
            body += piece;
            if (!dq) {
                for (size_t k = 0; k < piece.size(); ++k) {
                    if (piece[k] == '\'' && k + 1 < piece.size() && piece[k + 1] == '\'') { sqDecoded += '\''; ++k; }
                    else sqDecoded += piece[k];
                }
            }
            rest = cur.substr(closeAt + 1);
            endLine = i;
            if (dq) joined = "\"" + body + "\"";
            else if (needNewline) joined = yamlDoubleQuote(sqDecoded);
            else joined = "'" + body + "'";
            return true;
        }
        // 줄이 끝났다 — 다음 줄로 이어진다
        bool escapedBreak = dq && endsWithEscapedBreak(cur);
        if (escapedBreak) {
            cur.pop_back();
            body += cur;
        } else {
            rstripUnescaped(cur, dq);
            body += cur;
            if (!dq) {
                for (size_t k = 0; k < cur.size(); ++k) {
                    if (cur[k] == '\'' && k + 1 < cur.size() && cur[k + 1] == '\'') { sqDecoded += '\''; ++k; }
                    else sqDecoded += cur[k];
                }
            }
        }
        // 빈 줄 수 — 줄바꿈 하나씩(YAML 접기). 빈 줄이 없으면 공백 하나
        size_t blanks = 0;
        size_t j = i + 1;
        while (j < lines.size() && blankLine(lines[j])) { ++blanks; ++j; }
        if (j >= lines.size()) {
            err = "YAML " + std::to_string(li + 1) + "번째 줄: 따옴표가 닫히지 않았습니다(파일 끝까지 — 여는 따옴표 " +
                  std::string(1, q) + " 의 짝을 확인하라) / unterminated quoted scalar";
            return false;
        }
        if (!escapedBreak) {
            if (blanks == 0) {
                body += ' ';
                if (!dq) sqDecoded += ' ';
            } else {
                for (size_t b = 0; b < blanks; ++b) {
                    if (dq) body += "\\n";
                    else { sqDecoded += '\n'; needNewline = true; }
                }
            }
        } else if (blanks > 0) {
            // '\' 로 이은 뒤의 빈 줄은 줄바꿈이다(YAML)
            for (size_t b = 0; b < blanks; ++b) body += "\\n";
        }
        i = j;
        cur = lines[i];
        size_t a = cur.find_first_not_of(" \t");
        cur = (a == std::string::npos) ? "" : cur.substr(a);
    }
}

// 흐름 매핑 `{…}` 의 항목 — 안쪽 괄호와 따옴표(칸 맨 앞 · 쌍점 뒤에서만 열린다 — `joinFlow` 와 같다) 밖의 쉼표에서만 가른다
inline std::vector<std::string> flowMapItems(const std::string& body) {
    std::vector<std::string> out;
    std::string cur;
    int depth = 0;
    char prev = ',';   // 앞의 비공백 글자
    for (size_t i = 1; i + 1 < body.size(); ++i) {
        const char c = body[i];
        if ((c == '"' || c == '\'') && (prev == '[' || prev == '{' || prev == ',' || prev == ':')) {
            const size_t q = yamlQuoteClose(body, i);
            if (q != std::string::npos) { cur += body.substr(i, q - i + 1); i = q; prev = c; continue; }
        }
        if (c == '[' || c == '{') ++depth;
        if (c == ']' || c == '}') --depth;
        if (c == ',' && depth == 0) { out.push_back(yamlTrimEdges(cur)); cur.clear(); prev = c; continue; }
        cur += c;
        if (c != ' ' && c != '\t') prev = c;
    }
    out.push_back(yamlTrimEdges(cur));
    return out;
}

// 여러 줄 흐름 목록 · 매핑을 괄호가 닫힐 때까지 이어 한 줄로. lines[li] 의 at 부터.
inline bool joinFlow(const std::vector<std::string>& lines, size_t li, size_t at, std::string& joined,
                     size_t& endLine, std::string& err) {
    std::string out;
    int depth = 0;
    char inQ = 0;
    size_t i = li;
    std::string cur = lines[li].substr(at);
    for (;;) {
        char prevSig = 0;   // 따옴표 바깥 마지막 비공백 글자 — 따옴표는 칸 맨 앞에서만 열린다
        if (!out.empty()) {
            size_t k = out.find_last_not_of(' ');
            if (k != std::string::npos) prevSig = out[k];
        }
        for (size_t p = 0; p < cur.size(); ++p) {
            const char c = cur[p];
            if (inQ == '"') {
                out += c;
                if (c == '\\' && p + 1 < cur.size()) { out += cur[++p]; continue; }
                if (c == '"') inQ = 0;
                continue;
            }
            if (inQ == '\'') {
                out += c;
                if (c == '\'' && p + 1 < cur.size() && cur[p + 1] == '\'') { out += cur[++p]; continue; }
                if (c == '\'') inQ = 0;
                continue;
            }
            if (c == '#' && (p == 0 || cur[p - 1] == ' ' || cur[p - 1] == '\t')) break;   // 주석 — 줄 나머지를 뗀다
            if ((c == '"' || c == '\'') &&
                (prevSig == 0 || prevSig == '[' || prevSig == '{' || prevSig == ',' || prevSig == ':')) {
                inQ = c;
                out += c;
                prevSig = c;
                continue;
            }
            if (c == '[' || c == '{') ++depth;
            if (c == ']' || c == '}') --depth;
            out += c;
            if (c != ' ' && c != '\t') prevSig = c;
            if (depth == 0) {
                out += cur.substr(p + 1);   // 닫은 뒤 그 줄 나머지(주석 등)는 그대로
                joined = out;
                endLine = i;
                return true;
            }
        }
        // 줄 끝 — 이어진다
        size_t blanks = 0;
        size_t j = i + 1;
        while (j < lines.size() && blankLine(lines[j])) { ++blanks; ++j; }
        if (j >= lines.size()) {
            err = "YAML " + std::to_string(li + 1) + "번째 줄: 흐름 목록 · 매핑의 괄호가 닫히지 않았다(파일 끝까지)";
            return false;
        }
        if (inQ == '"' && endsWithEscapedBreak(out)) {
            out.pop_back();
        } else {
            rstripUnescaped(out, inQ == '"');
            if (inQ != 0 && blanks > 0) {
                if (inQ == '\'') {
                    err = "YAML " + std::to_string(li + 1) + "번째 줄: 흐름 목록 안 작은따옴표 값에 빈 줄 — 한 줄로 이을 수 없다";
                    return false;
                }
                for (size_t b = 0; b < blanks; ++b) out += "\\n";
            } else {
                out += ' ';
            }
        }
        i = j;
        cur = lines[i];
        size_t a = cur.find_first_not_of(" \t");
        cur = (a == std::string::npos) ? "" : cur.substr(a);
    }
}

// ★따옴표 안 · 블록 글 몸 · 주석 안이 아닌 탭(2026-12-05 · 사용자 결정 G6 「자리가 어디든 rc 1 — PyYAML 과 같은 한 규칙」). 줄 ln 에서 그런 탭의
//   자리(없으면 npos)를 돌려준다. quote — 줄을 넘는 따옴표 상태(0 밖 · 1 작은따옴표 · 2 큰따옴표 — 여러 줄 따옴표 값이 다음 줄로 들고 간다).
//   따옴표는 값 · 키의 첫 글자일 때만 연다(줄 머리 · 빈칸 · '[' · '{' · ',' 뒤 — `it's` 같은 평문 안 따옴표는 글자다). '#' 은 줄 머리이거나
//   빈칸 뒤일 때 주석이다(그 뒤는 보지 않는다). 블록 글(`|` · `>`)의 몸은 부르는 쪽이 넘긴다
inline size_t strayTab(const std::string& ln, int& quote) {
    for (size_t k = 0; k < ln.size(); ++k) {
        const char c = ln[k];
        if (quote == 1) {
            if (c == '\'') {
                if (k + 1 < ln.size() && ln[k + 1] == '\'') { ++k; continue; }   // '' — 작은따옴표 하나
                quote = 0;
            }
            continue;
        }
        if (quote == 2) {
            if (c == '\\') { ++k; continue; }
            if (c == '"') quote = 0;
            continue;
        }
        if (c == '\t') return k;
        const bool boundary = (k == 0 || ln[k - 1] == ' ' || ln[k - 1] == '[' || ln[k - 1] == '{' || ln[k - 1] == ',');
        if (c == '#' && (k == 0 || ln[k - 1] == ' ')) return std::string::npos;
        if ((c == '\'' || c == '"') && boundary) quote = (c == '\'') ? 1 : 2;
    }
    return std::string::npos;
}

inline std::string strayTabMessage(size_t lineNo, const std::string& ln) {
    return "YAML " + std::to_string(lineNo) + "번째 줄: 따옴표 · 블록 글 · 주석 밖에 탭이 있다 — 탭 대신 빈칸을 쓰라(YAML 은 그 자리에 탭을 받지 "
           "않는다 · 키 안 · 흐름 꼴 [ ] { } 안 · 탭만 든 빈 줄 · 여러 줄 값의 이음 줄도 같다): " + yamlTrimEdges(ln);
}

// 블록 스칼라 값을 YAML 대로 푼다(바꾸어 적을 블록). lines[li] 가 머리 줄 · n 은 부모 열.
// 성공하면 value · endLine(블록 마지막 줄 — 내용이 없으면 li).
inline bool decodeBlock(const std::vector<std::string>& lines, size_t li, int n, const YamlBlockHeader& h,
                        const std::string& keyName, std::string& value, size_t& endLine, std::string& err) {
    int base = (h.indent > 0) ? n + h.indent : -1;
    std::vector<std::string> body;   // 내용 줄(빈 줄은 "")
    size_t last = li;                // 블록의 마지막 내용 줄
    for (size_t j = li + 1; j < lines.size(); ++j) {
        const std::string& L = lines[j];
        if (blankLine(L)) {
            // 빈 줄 — 다음 내용 줄이 오면 블록 안이다(아직 모른다)
            body.push_back((base >= 0 && (int)L.size() > base) ? L.substr(base) : "");
            continue;
        }
        const int ind = yamlCountIndent(L);
        if (ind <= n) break;
        if (base < 0) base = ind;
        if (ind < base) {
            const std::string tr = yamlTrimEdges(L);
            if (tr[0] == '#') break;   // 얕은 주석 줄은 블록을 닫는다(파서들과 같은 규칙)
            err = "YAML " + std::to_string(j + 1) + "번째 줄: " + yamlShallowBlockMessage(keyName, ind, base);
            return false;
        }
        body.push_back(L.substr(base));
        last = j;
    }
    // 마지막 내용 줄 뒤의 빈 줄 — keep('+')이면 값의 끝 줄바꿈이고 블록에 든다, 아니면 블록 밖 빈 줄로 남긴다
    const size_t contentCount = (last > li) ? (last - li) : 0;
    const size_t trailingBlank = body.size() - contentCount;
    body.resize(contentCount);
    const size_t endBlank = (h.chomp == '+') ? trailingBlank : 0;
    const std::vector<std::string>& content = body;
    std::string v;
    if (!h.folded) {
        for (size_t k = 0; k < content.size(); ++k) {
            if (k) v += '\n';
            v += content[k];
        }
    } else {
        // 접기 — 이웃한 보통 줄은 공백 하나로, 빈 줄은 줄바꿈 하나로. 더 들여쓴 줄(공백으로 시작)은 줄바꿈을 지킨다
        bool prevNormal = false;
        size_t pendingBlank = 0;
        for (size_t k = 0; k < content.size(); ++k) {
            const std::string& c = content[k];
            if (c.empty()) { ++pendingBlank; continue; }
            const bool normal = (c[0] != ' ' && c[0] != '\t');
            if (k > 0) {
                if (pendingBlank > 0) {
                    v += std::string(pendingBlank + ((!prevNormal || !normal) ? 1 : 0), '\n');
                } else if (prevNormal && normal) {
                    v += ' ';
                } else {
                    v += '\n';
                }
            }
            pendingBlank = 0;
            v += c;
            prevNormal = normal;
        }
    }
    if (!content.empty()) {
        if (h.chomp == '+') v += std::string(1 + endBlank, '\n');
        else if (h.chomp != '-') v += '\n';
    }
    value = v;
    endLine = ((last > li) ? last : li) + endBlank;
    return true;
}

}  // namespace yaml_logical_detail

namespace yaml_logical_detail {

// 값이 빈 키(lines[at] — 키 열 keyCol) 아래의 「- 홑 값」 줄들을 한 줄 목록 `[a, b]` 로. 대시는 키와 같은 열에도 온다(YAML). 목록이 아니면(다음 줄이 대시가
// 아니다) list 가 비고 참, 항목이 홑 값이 아니면(빈 항목 · 키 · 괄호 · 다음 줄로 이어진다) 거짓 + err. last 는 마지막 항목의 줄
inline bool foldScalarList(const std::vector<std::string>& lines, size_t at, int keyCol, const std::string& key, std::string& list, size_t& last, std::string& err) {
    int dash = -1;
    last = at;
    for (size_t j = at + 1; j < lines.size(); ++j) {
        const std::string tr = yamlTrimEdges(lines[j]);
        if (tr.empty() || tr[0] == '#') continue;
        const LineShape d = shapeOf(lines[j]);
        const bool item = tr[0] == '-' && (tr.size() == 1 || tr[1] == ' ' || tr[1] == '\t');
        if (d.indent < keyCol || (d.indent == keyCol && !item)) break;   // 목록이 끝났다
        if (dash < 0 && !item) return true;                              // 목록이 아니다
        const std::string v = yamlTrimEdges(yamlStripComment(lines[j].substr(d.valueAt)));
        const bool quoted = !v.empty() && (v[0] == '"' || v[0] == '\'');
        if (!item || (dash >= 0 && d.indent != dash) || d.dashCol != d.indent || d.hasKey || v.empty() || std::string("[{|>").find(v[0]) != std::string::npos ||
            (quoted && yamlQuoteClose(v, 0) + 1 != v.size()) || lines[j].find('\t') != std::string::npos) {
            err = "YAML " + std::to_string(j + 1) + "번째 줄: " + key + " 목록의 항목을 홑 값으로 읽지 못했다 — 「- 값」 한 줄에 값 하나씩 적으라: " + tr;
            return false;
        }
        dash = d.indent;
        const std::string one = quoted ? yamlDecodeQuotedScalar(v) : v;
        list += (list.empty() ? "[" : ", ") + (one.empty() || one.find_first_of(",[]{}\"'#:\\\n\t") != std::string::npos ? yamlDoubleQuote(one) : one);
        last = j;
    }
    if (!list.empty()) list += "]";
    return true;
}

// ★operations 항목의 `type` 을 대시 줄로 올린다(2026-12-23) — 매핑의 키 차례는 뜻이 없는데 리더들은 항목의 첫 줄에서 op 을 정한다. assemble 은 `type` 이
//   첫 키가 아니면 rc 1 이었고 단독 indent 는 `shape:` 뒤의 `type` 을 모양 이름으로 읽었다. 줄째 둔 카드 블록의 내용은 항목의 키보다 깊어 걸리지 않는다
inline void typeFirst(std::vector<std::string>& out, std::vector<int>& lineOf) {
    int opsCol = -1, dash = -1;      // operations 키의 열 · 항목 대시의 열
    size_t item = 0;                 // 지금 항목의 첫 줄
    int keyCol = -1;                 // 그 항목 키의 열(-1 = 볼 것 없음)
    for (size_t k = 0; k < out.size(); ++k) {
        if (blankLine(out[k])) continue;
        const LineShape s = shapeOf(out[k]);
        if (out[k][(size_t)s.indent] == '#') continue;
        if (opsCol >= 0 && s.indent <= opsCol) { opsCol = dash = keyCol = -1; }
        if (opsCol < 0) {
            if (s.hasKey && s.dashCol < 0 && s.key == "operations") opsCol = s.indent;
            continue;
        }
        if (s.dashCol >= 0 && dash < 0) dash = s.indent;
        if (s.dashCol >= 0 && s.indent == dash) {
            item = k;
            keyCol = (s.hasKey && s.key != "type") ? s.keyCol : -1;
            continue;
        }
        if (keyCol < 0 || !s.hasKey || s.dashCol >= 0 || s.keyCol != keyCol || s.key != "type") continue;
        const std::string head = out[item].substr(0, (size_t)keyCol) + out[k].substr((size_t)keyCol);
        out[item].replace(0, (size_t)keyCol, std::string((size_t)keyCol, ' '));
        std::rotate(out.begin() + item, out.begin() + k, out.begin() + k + 1);
        std::rotate(lineOf.begin() + item, lineOf.begin() + k, lineOf.begin() + k + 1);
        out[item] = head;
        keyCol = -1;
    }
}

}  // namespace yaml_logical_detail

// 원문 줄(BOM · CR 을 뗀 줄)을 논리 줄로. lineOf[k] 는 논리 줄 k 가 시작한 원문 줄 번호(1부터).
// keepBlockKeys 의 블록 스칼라는 줄째 그대로, 그 밖의 블록은 한 줄 큰따옴표 값으로. 이을 수 없으면 false + err.
// foldListKeys 는 홑 값 블록 목록을 한 줄 목록으로 접을 키 — 「부모/키」 로 적으면 그 부모 바로 아래의 키만.
// checkControl 이면 경로 · 이름 · 카드 글 키(yamlIsPathOrTextKey)의 푼 값에 제어 문자가 있을 때도 거절한다.
inline bool yamlLogicalLines(const std::vector<std::string>& lines, std::vector<std::string>& out,
                             std::vector<int>& lineOf, std::string& err,
                             const std::vector<std::string>& keepBlockKeys = {}, bool checkControl = true,
                             const std::vector<std::string>& foldListKeys = {}) {
    using namespace yaml_logical_detail;
    out.clear();
    lineOf.clear();
    // 값이 빈 키(하위 목록 · 매핑을 여는 키)의 열과 이름 — '- |' 목록 항목이 어느 키 밑인지 본다
    std::vector<std::pair<int, std::string>> openers;
    // ★대시가 키와 같은 열에 온 목록(PyYAML 의 기본 꼴 · 2026-12-23)은 두 칸 들여 쓴 꼴로 고쳐 넘긴다 — 뜻은 같은데 op 의 리더 여럿이 대시가 키보다 깊을
    //   때만 항목으로 읽어, 단독 boundary · rbe 는 목록을 통째로 버리고 rc 0 이었다. ownCols 는 지금 줄을 품은 그런 목록들의 열
    std::vector<int> ownCols;
    // ★대시만 있는 줄(「-」 다음 줄부터 키 · 2026-12-23)은 다음 키 줄과 한 줄로 합쳐 넘긴다 — 리더 여럿이 「- 키: 값」 만 항목으로 읽어 단독 boundary · rbe ·
    //   matdb 는 그 항목을 버리고 rc 0 이었다. bareAt 은 대시를 옮겨 적을 줄, bareCol 은 그 열
    size_t bareAt = std::string::npos;
    int bareCol = -1;
    auto keepKey = [&](const std::string& k) {
        for (const auto& kk : keepBlockKeys)
            if (k == kk) return true;
        return false;
    };
    for (size_t i = 0; i < lines.size(); ++i) {
        std::string ln = lines[i];
        if (i == bareAt) ln[(size_t)bareCol] = '-';
        if (blankLine(ln)) {
            if (ln.find('\t') != std::string::npos) { err = strayTabMessage(i + 1, ln); return false; }   // 탭만 든 빈 줄(G6 · PyYAML 도 거절)
            out.push_back(ln);
            lineOf.push_back((int)i + 1);
            continue;
        }
        // 목록 대시 뒤 탭('-<TAB>x') — YAML 은 대시 뒤에 공백만 받는다(PyYAML 도 거절). 예전엔 그 줄을 항목으로도 키로도 못 읽어
        // 말없이 버렸다(restack 층 하나가 빠졌다) — 들여쓰기 탭과 같이 거절한다.
        // ★빈칸 뒤 탭('- <TAB>x' · '-  <TAB>x')도 같다(2026-12-04 사용자 결정 「이것도 rc 1」 — PyYAML 5.4.1 · 6 도 거절). 대시와 값 사이의
        //   공백 줄기에 탭이 하나라도 있으면 거절한다. 예전엔 그 탭을 빈칸처럼 읽어 rc 0 으로 지나갔다(같은 YAML 을 PyYAML 쪽은 거절 — 두 읽기가 갈렸다)
        {
            const size_t nsp = ln.find_first_not_of(' ');
            const size_t val = (nsp == std::string::npos) ? std::string::npos : ln.find_first_not_of(" \t", nsp + 1);
            const size_t gapEnd = (val == std::string::npos) ? ln.size() : val;
            if (nsp != std::string::npos && ln[nsp] == '-' && nsp + 1 < ln.size() &&
                (ln[nsp + 1] == ' ' || ln[nsp + 1] == '\t') && ln.find('\t', nsp + 1) < gapEnd) {
                err = "YAML " + std::to_string(i + 1) + "번째 줄: 목록 대시 '-' 뒤에 탭이 있다 — 공백을 쓰라(YAML 은 대시 뒤에 탭을 받지 "
                      "않는다): " + yamlTrimEdges(ln);
                return false;
            }
        }
        const LineShape s = shapeOf(ln);
        const std::string after = ln.substr(s.valueAt);
        if (!after.empty() && after[0] == '#' && !s.hasKey && s.dashCol < 0) {   // 주석 줄
            out.push_back(ln);
            lineOf.push_back((int)i + 1);
            continue;
        }
        if (!s.hasKey && s.dashCol == s.indent && (after.empty() || after[0] == '#')) {
            size_t j = i + 1;
            while (j < lines.size() && (blankLine(lines[j]) || yamlTrimEdges(lines[j])[0] == '#')) ++j;
            if (j < lines.size()) {
                const LineShape k = shapeOf(lines[j]);
                if (k.hasKey && k.dashCol < 0 && k.indent > s.dashCol) {
                    if (k.indent == s.dashCol + 1) {
                        err = "YAML " + std::to_string(j + 1) + "번째 줄: 대시만 있는 줄 다음의 키는 대시보다 두 칸 넘게 들여 쓰라: " + yamlTrimEdges(lines[j]);
                        return false;
                    }
                    bareAt = j;
                    bareCol = s.dashCol;
                    out.push_back(after);   // 빈 줄(또는 그 줄의 주석)
                    lineOf.push_back((int)i + 1);
                    continue;
                }
            }
        }
        while (!ownCols.empty() && (s.indent < ownCols.back() || (s.indent == ownCols.back() && s.dashCol < 0))) ownCols.pop_back();
        const std::string pad(2 * ownCols.size(), ' ');
        // ★쌍점 뒤 탭('c:<TAB>2') · 값 뒤 탭('- x<TAB>' · 'c: 2<TAB>' · 'c: 2<TAB># 주석')(2026-12-04 사용자 결정 「말뭉치를 재고 rc 1」 —
        //   PyYAML 5.4.1 · 6 도 ScannerError). 예전엔 둘 다 빈칸처럼 읽어 rc 0 이었다(같은 YAML 을 PyYAML 쪽은 거절 — 두 읽기가 갈렸다).
        //   저장소 1,536 · /data 6,365 YAML 에 이 꼴은 0(탭 바이트가 든 55 는 모두 따옴표 · 블록 · 주석 안 — PyYAML 도 읽는다).
        //   이 줄의 값만 본다 — 따옴표 · 흐름 · 블록이 다음 줄로 이어지는 몸과 줄 끝 주석 안의 탭은 보지 않는다
        if (s.hasKey) {
            size_t c = s.valueAt;
            while (c > 0 && (ln[c - 1] == ' ' || ln[c - 1] == '\t')) --c;
            if (c > 0 && ln[c - 1] == ':' && ln.find('\t', c) < s.valueAt) {
                err = "YAML " + std::to_string(i + 1) + "번째 줄: 쌍점 ':' 뒤에 탭이 있다 — 탭 대신 빈칸을 쓰라(YAML 은 쌍점 뒤에 탭을 "
                      "받지 않는다): " + yamlTrimEdges(ln);
                return false;
            }
        }
        if (!after.empty() && after[0] != '#') {
            const bool openQuote = (after[0] == '"' || after[0] == '\'') && yamlQuoteClose(ln, s.valueAt) == std::string::npos;
            if (!openQuote) {
                const std::string body = yamlStripComment(after);   // 주석 앞 빈칸 · 탭을 뗀 값(주석이 없으면 그대로)
                size_t e = body.find_last_not_of(" \t");
                e = (e == std::string::npos) ? 0 : e + 1;
                size_t tailEnd = after.size();
                if (body.size() < after.size()) {   // 주석이 있다 — 값 끝부터 '#' 앞까지
                    tailEnd = after.find('#', body.size());
                    if (tailEnd == std::string::npos) tailEnd = after.size();
                }
                if (after.find('\t', e) < tailEnd) {
                    err = "YAML " + std::to_string(i + 1) + "번째 줄: 값 뒤에 탭이 있다 — 탭 대신 빈칸을 쓰라(YAML 은 값 뒤에 탭을 받지 "
                          "않는다): " + yamlTrimEdges(ln);
                    return false;
                }
            }
        }
        // 여는 키 스택 — 이 줄의 키 열 · 대시 열보다 깊은 여는 키는 닫혔다
        {
            const int col = s.hasKey ? s.keyCol : (s.dashCol >= 0 ? s.dashCol : s.indent);
            const bool dashOnly = !s.hasKey && s.dashCol >= 0;
            while (!openers.empty() && (dashOnly ? openers.back().first > col : openers.back().first >= col))
                openers.pop_back();
        }
        const std::string value = yamlTrimEdges(yamlStripComment(after));
        const int n = s.nodeCol();
        const std::string prefix = ln.substr(0, s.valueAt);
        std::string logical = ln;
        size_t endLine = i;

        if (s.hasKey && value.empty()) {
            const std::string under = (openers.empty() ? std::string() : openers.back().second) + "/" + s.key;
            for (const auto& fk : foldListKeys) {
                if (fk != s.key && fk != under) continue;
                std::string list;
                if (!foldScalarList(lines, i, s.keyCol, s.key, list, endLine, err)) return false;
                if (!list.empty()) logical = prefix + (prefix.back() == ' ' ? "" : " ") + list;
                break;
            }
            if (endLine == i) {
                openers.emplace_back(s.keyCol, s.key);
                size_t j = i + 1;
                while (j < lines.size() && (blankLine(lines[j]) || yamlTrimEdges(lines[j])[0] == '#')) ++j;
                if (j < lines.size() && yamlCountIndent(lines[j]) == s.keyCol && shapeOf(lines[j]).dashCol >= 0) ownCols.push_back(s.keyCol);
            }
        } else if (YamlBlockHeader h = yamlParseBlockHeader(value); h.isBlock) {
            {
                int q = 0;   // 블록 머리 줄(키 · 표지 · 주석) — 몸은 블록 글이라 보지 않는다(G6)
                if (strayTab(ln, q) != std::string::npos) { err = strayTabMessage(i + 1, ln); return false; }
            }
            const std::string owner = s.hasKey ? s.key : (openers.empty() ? std::string() : openers.back().second);
            if (keepKey(owner)) {
                // 카드 블록 — 줄째 그대로(내용 줄을 구조로 읽지 않도록 범위만 건너뛴다)
                size_t j = i + 1;
                size_t last = i;
                while (j < lines.size()) {
                    if (!blankLine(lines[j]) && yamlCountIndent(lines[j]) <= n) break;
                    if (!blankLine(lines[j])) last = j;
                    ++j;
                }
                if (s.hasKey) bareKeyAt(ln, (size_t)s.keyCol);
                for (size_t k = i; k <= last; ++k) {
                    out.push_back(blankLine(lines[k]) ? lines[k] : pad + (k == i ? ln : lines[k]));
                    lineOf.push_back((int)k + 1);
                }
                i = last;
                continue;
            }
            std::string v;
            if (!decodeBlock(lines, i, n, h, owner.empty() ? std::string("block") : owner, v, endLine, err)) return false;
            std::string pre = prefix;
            while (!pre.empty() && pre.back() == ' ') pre.pop_back();
            logical = pre + " " + yamlDoubleQuote(v);
        } else if (!value.empty() && (value[0] == '"' || value[0] == '\'') &&
                   yamlQuoteClose(ln, s.valueAt) == std::string::npos) {
            std::string joined, rest;
            if (!joinQuoted(lines, i, s.valueAt, joined, rest, endLine, err)) return false;
            logical = prefix + joined + rest;
        } else if (!value.empty() && (value[0] == '[' || value[0] == '{')) {
            // 그 줄에서 괄호가 닫히는지 본다(따옴표 · 주석 밖)
            std::string joined;
            if (!joinFlow(lines, i, s.valueAt, joined, endLine, err)) return false;
            bareFlowKeys(joined, 0);   // JSON 꼴의 붙은 쌍점(「{"E":210000}」)도 — 아래에서 줄 꼴로 펴는 구역은 이 키를 못 알아보고 버렸다(rc 0 · 2026-12-26)
            logical = prefix + joined;
            // ★`material: {E: …, nu: …}` 같은 구역은 줄 꼴로 편다(2026-12-26 — `yamlIsBlockSection` 의 이름들) — 흐름 꼴로 적은 값을 말없이 버리고 덱의 재질로 셈했다
            const std::string body = yamlTrimEdges(yamlStripComment(joined));
            if (s.hasKey && s.dashCol < 0 && body.size() >= 2 && body.front() == '{' && body.back() == '}' &&
                yamlIsBlockSection(s.key, s.keyCol, openers.empty() ? std::string() : openers.back().second, openers.empty() ? -1 : openers.back().first)) {
                std::vector<std::string> block = {s.key + ":"}, unfolded;
                std::vector<int> at;
                for (const std::string& item : flowMapItems(body)) if (!item.empty()) block.push_back("  " + item);
                if (!yamlLogicalLines(block, unfolded, at, err, keepBlockKeys, checkControl, foldListKeys)) return false;
                for (const auto& l : unfolded) { out.push_back(pad + std::string((size_t)s.keyCol, ' ') + l); lineOf.push_back((int)i + 1); }
                i = endLine;
                continue;
            }
        } else if (!value.empty()) {
            // 평문 — 부모 열보다 깊은 다음 줄들을 잇는다
            const bool hadComment = (yamlTrimEdges(after) != value);
            std::string acc = value;
            size_t j = i + 1, lastUsed = i;
            size_t blanks = 0;
            bool any = false;
            while (j < lines.size()) {
                const std::string& L = lines[j];
                if (blankLine(L)) { ++blanks; ++j; continue; }
                const int ind = yamlCountIndent(L);
                if (ind <= n) break;
                const std::string tr = yamlTrimEdges(L);
                if (tr[0] == '#') {
                    // 주석 줄은 평문을 끝낸다 — 그 뒤에 더 깊은 줄이 또 오면 어디에도 이을 수 없다(PyYAML 도 거절)
                    size_t k = j + 1;
                    while (k < lines.size() &&
                           (blankLine(lines[k]) || yamlTrimEdges(lines[k])[0] == '#')) ++k;
                    if (k < lines.size() && yamlCountIndent(lines[k]) > n) {
                        err = "YAML " + std::to_string(k + 1) + "번째 줄: 주석 줄 뒤에 더 깊게 들여쓴 줄 — 앞 줄 값" +
                              (s.hasKey ? " " + s.key : std::string()) + " 에 이을 수 없다(들여쓰기를 확인하라)";
                        return false;
                    }
                    break;
                }
                if (hadComment) {
                    err = "YAML " + std::to_string(j + 1) + "번째 줄: 주석 뒤에 더 깊게 들여쓴 줄 — 앞 줄 값" +
                          (s.hasKey ? " " + s.key : std::string()) + " 에 이을 수 없다(들여쓰기를 확인하라)";
                    return false;
                }
                const std::string piece = yamlTrimEdges(yamlStripComment(tr));
                if (piece.find(": ") != std::string::npos || piece.find(":\t") != std::string::npos ||
                    (!piece.empty() && piece.back() == ':')) {
                    err = "YAML " + std::to_string(j + 1) + "번째 줄: 앞 줄 값" + (s.hasKey ? " " + s.key : std::string()) +
                          " 보다 깊게 들여썼는데 ': ' 가 있다 — 값으로 이을 수도 키로 읽을 수도 없다(들여쓰기를 확인하라): " + tr;
                    return false;
                }
                acc += (blanks == 0) ? std::string(" ") : std::string(blanks, '\n');
                acc += piece;
                blanks = 0;
                any = true;
                lastUsed = j;
                ++j;
                if (piece != tr) break;   // 줄 끝 주석 — 평문이 끝났다
            }
            if (any) {
                endLine = lastUsed;
                std::string pre = prefix;
                while (!pre.empty() && pre.back() == ' ') pre.pop_back();
                const bool needQuote = acc.find('\n') != std::string::npos;
                logical = pre + " " + (needQuote ? yamlDoubleQuote(acc) : acc);
            }
        }

        if (!(yamlParseBlockHeader(value).isBlock)) {
            int q = 0;   // 따옴표 안 · 주석 안이 아닌 탭은 자리가 어디든 거절(G6) — 앞의 꼴별 검사(대시 · 쌍점 · 값 뒤)가 먼저 제 글로 말한다
            for (size_t k = i; k <= endLine && k < lines.size(); ++k)
                if (strayTab(lines[k], q) != std::string::npos) { err = strayTabMessage(k + 1, lines[k]); return false; }
        }
        if (checkControl && s.hasKey && yamlIsPathOrTextKey(s.key)) {
            const LineShape ls = shapeOf(logical);
            const std::string v = yamlTrimEdges(yamlStripComment(logical.substr(ls.valueAt)));
            std::vector<std::string> vals;
            if (v.size() >= 2 && v.front() == '[' && v.back() == ']') vals = yamlFlowListItems(v.substr(1, v.size() - 2));
            else vals.push_back(yamlDecodeQuotedScalar(v));
            for (const auto& one : vals) {
                if (yamlHasControlChar(one)) {
                    err = yamlControlCharMessage(s.key, (int)i + 1);
                    return false;
                }
            }
        }
        if (s.hasKey) bareKeyAt(logical, (size_t)s.keyCol);
        if (!value.empty() && (value[0] == '[' || value[0] == '{')) bareFlowKeys(logical, shapeOf(logical).valueAt);
        out.push_back(pad + logical);
        lineOf.push_back((int)i + 1);
        i = endLine;
    }
    typeFirst(out, lineOf);
    return true;
}

// 글 전체판 — BOM · CR 을 떼고 논리 줄을 '\n' 으로 이은 글을 돌려준다
inline bool yamlLogicalText(const std::string& raw, std::string& text, std::string& err,
                            const std::vector<std::string>& keepBlockKeys = {}, const std::vector<std::string>& foldListKeys = {}) {
    std::vector<std::string> lines;
    {
        std::istringstream in(raw);
        std::string ln;
        while (std::getline(in, ln)) {
            if (!ln.empty() && ln.back() == '\r') ln.pop_back();
            lines.push_back(ln);
        }
        if (!lines.empty()) yamlStripBOM(lines[0]);
    }
    std::vector<std::string> out;
    std::vector<int> lineOf;
    if (!yamlLogicalLines(lines, out, lineOf, err, keepBlockKeys, true, foldListKeys)) return false;
    text.clear();
    for (const auto& l : out) { text += l; text += '\n'; }
    return true;
}

// ── 공용 앞선 검사(경로판) ─────────────────────────────────────────────────
// 파일을 여는 op 모두가 파싱 전에 부른다. 찾으면 true + badLine 에 까닭 — 탭이면 「N번째 줄: <줄>」, 논리 줄 잇기 ·
// 제어 문자 거절이면 「YAML …」(yamlTabIndentMessage 가 그대로 낸다). 블록 스칼라는 카드 키만 줄째 둔다고 보고 잰다.
// 검사를 위해 설정 파일을 '한 번 더' 여는 것이므로, 되감을 수 없는 입력(파이프, 프로세스 치환 <(...), /dev/stdin)이면
// 그 한 번이 전부다. 그런 입력은 검사가 스트림을 먹어 뒤따르는 파서가 빈 설정을 보고 "'model' not specified" 로 끝나므로,
// 아예 훑지 않고 통과시킨다 — 검사는 되감을 수 있는 보통 파일에서만 돈다(그때 잇기 거절은 YamlIn 이 낸다).
inline bool yamlScanTabIndent(const std::string& path, std::string& badLine) {
    std::ifstream f(path, std::ios::binary);
    if (!f.is_open()) return false;
    if (!f.seekg(0)) return false;  // seek 불가 = 되감을 수 없는 스트림 (아직 한 글자도 읽지 않았다)
    std::stringstream buf;
    buf << f.rdbuf();
    const std::string raw = buf.str();
    {
        std::istringstream tabIn(raw);
        if (yamlScanTabIndent(tabIn, badLine)) return true;
    }
    std::string text, err;
    if (!yamlLogicalText(raw, text, err, yamlCardBlockKeys())) { badLine = err; return true; }
    return false;
}

// 파서가 std::ifstream 대신 여는 스트림 — 파일을 읽어 논리 줄로 고친 글을 담는다. is_open() · close() 는 ifstream 과 같은 뜻.
// 고칠 수 없는 꼴이면 is_open() 이 거짓이고 error() 에 까닭이 있다 — 여는 자리가 「Cannot open」 대신 그 까닭을 낸다
// (보통은 앞선 yamlScanTabIndent 가 같은 까닭으로 먼저 멈춘다 — 앞선 검사가 없는 op · 되감을 수 없는 입력(파이프)만 여기서 걸린다).
class YamlIn : public std::istringstream {
public:
    explicit YamlIn(const std::string& path, const std::vector<std::string>& keepBlockKeys = {}, const std::vector<std::string>& foldListKeys = {}) {
        std::ifstream f(path, std::ios::binary);
        if (!f.is_open()) return;
        std::stringstream buf;
        buf << f.rdbuf();
        std::string text;
        if (!yamlLogicalText(buf.str(), text, err_, keepBlockKeys, foldListKeys)) return;
        str(text);
        open_ = true;
    }
    bool is_open() const { return open_; }
    void close() {}
    const std::string& error() const { return err_; }

private:
    bool open_ = false;
    std::string err_;
};

}  // namespace KooRemapper
