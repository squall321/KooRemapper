// 겹친 구역이 있는 YAML(자리 · 층 목록)을 나무로 읽는다 — 줄 꼴과 흐름 꼴 `{…}` · `[…]` 을 같은 뜻으로 받는다
#pragma once

#include "util/StrictJson.h"
#include "util/YamlComment.h"
#include "util/YamlLogicalLines.h"

#include <string>
#include <vector>

namespace KooRemapper {
namespace yamltree {

// 왜 있나 (2026-12-27). 줄마다 'key: value' 를 읽는 op 파서로는 자리 안의 파트 목록, 층 안의 법칙처럼 세 겹인 값을 읽을 수 없다. 사람은 흐름 꼴로,
// 플랫폼은 줄 꼴로 적으므로 둘 다 받는다. 이어 쓴 값 · 주석 · 따옴표는 앞단(YamlIn)이 정한 대로다. 값은 글자 그대로 String 에 담고(수로 읽는 것은
// 부르는 쪽 — yamlReal), 빈 값 · null · ~ 는 Null 이다. 못 읽는 꼴 · 같은 키 두 번은 YamlNumberError 로 멈춘다.
using json::Value;

namespace detail {

struct Line { int indent; std::string text; };

inline Value scalar(const std::string& raw) {
    Value v;
    const std::string t = yamlTrimEdges(raw);
    if (yamlBlank(t)) return v;
    v.type = Value::Type::String;
    v.s = yamlDecodeQuotedScalar(t);
    return v;
}

inline void put(Value& map, const std::string& key, Value v) {
    if (map.get(key)) throw YamlNumberError(key + " 를 한 구역에 두 번 적었다 — 하나만 적는다");
    map.obj.emplace_back(key, std::move(v));
}

// 키 뒤의 쌍점 자리(없으면 npos) — 따옴표 안은 건너뛴다
inline size_t colonOf(const std::string& s, size_t from, size_t to) {
    for (size_t p = from; p < to; ++p) {
        if ((s[p] == '"' || s[p] == '\'') && yamlTrimEdges(s.substr(from, p - from)).empty()) {
            const size_t q = yamlQuoteClose(s, p);
            if (q == std::string::npos) return q;
            p = q;
            continue;
        }
        if (s[p] == ':' && (p + 1 >= to || s[p + 1] == ' ')) return p;
    }
    return std::string::npos;
}

inline Value flow(const std::string& s, size_t& p) {
    const auto skip = [&] { while (p < s.size() && (s[p] == ' ' || s[p] == '\t')) ++p; };
    const auto bad = [&] { return YamlNumberError("흐름 꼴을 읽지 못했다 — '" + s + "'"); };
    skip();
    if (p >= s.size()) throw bad();
    if (s[p] == '[' || s[p] == '{') {
        const bool map = s[p] == '{';
        const char close = map ? '}' : ']';
        Value v;
        v.type = map ? Value::Type::Object : Value::Type::Array;
        for (++p;;) {
            skip();
            if (p >= s.size()) throw bad();
            if (s[p] == close) { ++p; return v; }
            if (map) {
                const size_t end = s.find_first_of(",}", p), c = colonOf(s, p, s.size());
                if (c == std::string::npos || (s[p] != '"' && s[p] != '\'' && end < c)) throw bad();
                const std::string key = yamlDecodeQuotedScalar(yamlTrimEdges(s.substr(p, c - p)));
                p = c + 1;
                skip();
                if (p < s.size() && (s[p] == ',' || s[p] == '}')) put(v, key, Value());
                else put(v, key, flow(s, p));
            } else {
                v.arr.push_back(flow(s, p));
            }
            skip();
            if (p < s.size() && s[p] == ',') { ++p; continue; }
            if (p >= s.size() || s[p] != close) throw bad();
        }
    }
    const size_t b = p;
    if (s[p] == '"' || s[p] == '\'') {
        const size_t q = yamlQuoteClose(s, p);
        if (q == std::string::npos) throw bad();
        p = q + 1;
    } else {
        while (p < s.size() && s[p] != ',' && s[p] != ']' && s[p] != '}') ++p;
    }
    return scalar(s.substr(b, p - b));
}

inline Value inlineValue(const std::string& t) {
    if (t.empty() || (t[0] != '[' && t[0] != '{')) return scalar(t);
    size_t p = 0;
    Value v = flow(t, p);
    if (!yamlTrimEdges(t.substr(p)).empty()) throw YamlNumberError("흐름 꼴 뒤에 글이 남았다 — '" + t + "'");
    return v;
}

inline Value block(std::vector<Line>& L, size_t& i, int indent) {
    Value v;
    const bool list = L[i].text == "-" || L[i].text.rfind("- ", 0) == 0;
    v.type = list ? Value::Type::Array : Value::Type::Object;
    while (i < L.size() && L[i].indent == indent) {
        const std::string t = L[i].text;
        const bool dash = t == "-" || t.rfind("- ", 0) == 0;
        if (dash != list) throw YamlNumberError("목록과 키가 한 구역에 섞였다 — '" + t + "'");
        if (list) {
            const size_t at = t.find_first_not_of(' ', 1);
            if (at == std::string::npos) {
                ++i;
                v.arr.push_back(i < L.size() && L[i].indent > indent ? block(L, i, L[i].indent) : Value());
                continue;
            }
            const std::string rest = t.substr(at);
            const bool nested = rest[0] != '[' && rest[0] != '{' && (rest.rfind("- ", 0) == 0 || colonOf(rest, 0, rest.size()) != std::string::npos);
            if (!nested) { v.arr.push_back(inlineValue(rest)); ++i; continue; }
            L[i] = {indent + static_cast<int>(at), rest};   // 「- 키: 값」 — 그 키의 열에서 시작하는 구역이다
            v.arr.push_back(block(L, i, L[i].indent));
            continue;
        }
        const size_t c = colonOf(t, 0, t.size());
        if (c == std::string::npos) throw YamlNumberError("키가 없는 줄이다 — '" + t + "'");
        const std::string key = yamlDecodeQuotedScalar(yamlTrimEdges(t.substr(0, c))), val = yamlTrimEdges(t.substr(c + 1));
        ++i;
        if (val.empty() && i < L.size() && L[i].indent > indent) put(v, key, block(L, i, L[i].indent));
        else put(v, key, inlineValue(val));
    }
    if (i < L.size() && L[i].indent > indent) throw YamlNumberError("들여쓰기가 맞지 않는 줄이다 — '" + L[i].text + "'");
    return v;
}

}  // namespace detail

// 파일 하나를 나무로 — 빈 파일은 빈 Object. 열 수 없거나 못 읽으면 YamlNumberError
inline Value read(const std::string& path) {
    YamlIn f(path);
    if (!f.is_open()) throw YamlNumberError(f.error().empty() ? "설정 파일을 열 수 없다: " + path : f.error());
    yamlSkipBOM(f);
    std::vector<detail::Line> L;
    for (std::string ln; std::getline(f, ln);) {
        const std::string t = yamlTrimEdges(yamlStripComment(ln));
        if (t.empty() || t == "---") continue;
        L.push_back({yamlCountIndent(ln), t});
    }
    Value root;
    root.type = Value::Type::Object;
    if (L.empty()) return root;
    size_t i = 0;
    root = detail::block(L, i, L[0].indent);
    if (i != L.size()) throw YamlNumberError("들여쓰기가 맞지 않는 줄이다 — '" + L[i].text + "'");
    return root;
}

}  // namespace yamltree
}  // namespace KooRemapper
