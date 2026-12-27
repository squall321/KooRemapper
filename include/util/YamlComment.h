// YAML 미니 파서 공용 함수 — 인라인 주석 제거·BOM 제거·들여쓰기(탭) 검사·상대 경로 해석을 한곳에 모아,
// 명령마다 따로 짠 파서가 같은 규칙을 쓰게 한다
#pragma once

#include <fstream>
#include <cctype>
#include <climits>
#include <cmath>
#include <cstdlib>
#include <istream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace KooRemapper {

// 'key: value   # 주석' 의 value 부분에서 주석을 뗀다. YAML 규칙대로 따옴표 밖에서 공백 뒤(또는 맨 앞)의 '#'
// 부터가 주석이다 — "Part #1" 같은 따옴표 안 #, 공백 없이 붙은 #(예: A#1)은 값으로 둔다.
// 예전엔 파서 대부분이 주석까지 값으로 읽어 'box.k   # 모델' 파일을 찾거나, 'vrh  # 평균' 을 모르는 값으로 보고
// 조용히 기본값으로 계산했다.
// 따옴표는 값 맨 앞과 '[' '{' ',' 뒤(사이 공백 허용)에서 열린다 — 예전엔 맨 앞 따옴표만 봐
// 'keywords: ["*NODE # x", "*ELEMENT_SOLID"]' 가 '#' 에서 잘려 '"*NODE' 하나만 남았다.
// 평문 스칼라 중간의 따옴표(it's)는 인용을 열지 않는다(YAML 규칙) — 뒤의 주석을 값으로 남기지 않으려는 것.
// 닫는 따옴표는 YAML 이스케이프를 건너뛰고 찾는다 — 작은따옴표 안 '' 와 큰따옴표 안 역슬래시 이스케이프(\" 포함)는
// 따옴표를 닫지 않는다(yamlFlowListItems · yamlJoinQuotedScalar 와 같은 규칙). 예전엔 첫 ' 에서 닫아
// "part_titles: ['it''s #1']" 이 ' #' 에서 잘려 "['it''s" 가 됐다(2026-12-03).
inline size_t yamlQuoteClose(const std::string& s, size_t open) {
    const char q = s[open];
    for (size_t j = open + 1; j < s.size(); ++j) {
        if (q == '"' && s[j] == '\\') { ++j; continue; }
        if (s[j] != q) continue;
        if (q == '\'' && j + 1 < s.size() && s[j + 1] == '\'') { ++j; continue; }
        return j;
    }
    return std::string::npos;
}

inline std::string yamlStripComment(const std::string& s) {
    size_t start = s.find_first_not_of(" \t");
    if (start == std::string::npos) return s;
    for (size_t i = start; i < s.size(); ++i) {
        bool afterSpace = (i == 0 || s[i - 1] == ' ' || s[i - 1] == '\t');
        // 앞의 비공백 글자가 없거나 '[' '{' ',' 일 때만 인용 시작으로 본다
        size_t prev = s.find_last_not_of(" \t", i == 0 ? 0 : i - 1);
        bool quoteStart = (i == start) ||
                          (prev != std::string::npos && prev < i &&
                           (s[prev] == '[' || s[prev] == '{' || s[prev] == ','));
        if ((s[i] == '"' || s[i] == '\'') && quoteStart) {
            size_t close = yamlQuoteClose(s, i);
            if (close == std::string::npos) {
                if (i == start) return s;  // 닫히지 않은 맨 앞 따옴표 — 통째로 값
                continue;                  // 중간의 짝 없는 따옴표는 글자로 본다
            }
            i = close;
            continue;
        }
        if (s[i] == '#' && afterSpace) {
            size_t e = i;
            while (e > 0 && (s[e - 1] == ' ' || s[e - 1] == '\t')) --e;
            return s.substr(0, e);
        }
    }
    return s;
}

// 앞뒤 공백·탭을 뗀다 — 파서마다 따로 있는 trim 과 같은 규칙.
inline std::string yamlTrimEdges(const std::string& s) {
    size_t a = s.find_first_not_of(" \t");
    if (a == std::string::npos) return "";
    size_t b = s.find_last_not_of(" \t");
    return s.substr(a, b - a + 1);
}

// UTF-8 BOM(EF BB BF) — 윈도우 편집기가 기본으로 붙이는 세 바이트다. 그대로 두면 첫 키가 'model' 이
// 아니라 '<BOM>model' 이 되어 어떤 파서도 매칭하지 못하고, op 이 통째로 "model not specified"(assemble 은
// base_model) 로 끝났다. 에러 메시지엔 힌트가 없었다. YAML 을 읽는 모든 자리에서 이 둘 중 하나를 쓴다.
inline void yamlStripBOM(std::string& s) {
    if (s.size() >= 3 && (unsigned char)s[0] == 0xEF && (unsigned char)s[1] == 0xBB &&
        (unsigned char)s[2] == 0xBF)
        s.erase(0, 3);
}

// 막 연 스트림 앞의 BOM 을 건너뛴다. BOM 이 아니면 위치를 되돌린다.
inline void yamlSkipBOM(std::istream& in) {
    if (in.peek() != 0xEF) return;
    char b[3] = {0, 0, 0};
    in.read(b, 3);
    if (in.gcount() == 3 && (unsigned char)b[1] == 0xBB && (unsigned char)b[2] == 0xBF) return;
    in.clear();
    in.seekg(0);
}

// 줄 앞 여백(첫 비공백 글자 앞)에 탭이 있는가 — 들여쓰기만 본다. 값 안의 탭(따옴표 문자열,
// '|' 블록 카드 줄)은 보지 않는다.
// ★참/거짓 키(2026-10-17 — `flatten_includes`) — true·yes·1 은 참, false·no·0 은 거짓(대소문자 무관). 그 밖이면 `ok` 가
//   거짓이다 — 부르는 쪽이 「참으로 읽지 못했다」고 말한다(오타를 조용히 거짓으로 읽으면 사용자는 펼쳤다고 믿는다).
//   2026-12-04 — YAML 1.1(PyYAML)이 참 · 거짓으로 읽는 on · off 도 받는다(True · TRUE · On 은 대소문자 무관이라 원래 받았다).
inline bool yamlBoolValue(const std::string& raw, bool& ok) {
    std::string v;
    for (char c : raw) v += static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    ok = true;
    if (v == "true" || v == "yes" || v == "on" || v == "1") return true;
    if (v == "false" || v == "no" || v == "off" || v == "0") return false;
    ok = false;
    return false;
}

// ★수 키(2026-12-12 · 10차 재검토 R3 · 사용자 결정 J7) — 값 **전체**가 유한한 수(앞뒤 빈칸만 둘 수 있다)일 때만 `ok` 가 참이다. 앞머리만 수인 값
//   (「1,000」 · 「1000mm」 · 「1.0e3x」)과 inf · nan 은 거짓 — 부르는 쪽이 「수로 읽지 못했다」고 말한다. std::stod 는 앞머리 수만 읽고 나머지를
//   버려 「1,000」 을 1 로 받았다(접촉 VC 가 1000 의 그것과 400 배 넘게 달랐다 · rc 0)
inline double yamlNumberValue(const std::string& raw, bool& ok) {
    ok = false;
    const size_t a = raw.find_first_not_of(" \t\r\n");
    if (a == std::string::npos) return 0.0;
    const std::string t = raw.substr(a, raw.find_last_not_of(" \t\r\n") - a + 1);
    char* end = nullptr;
    const double v = std::strtod(t.c_str(), &end);
    if (end == t.c_str() || *end != '\0' || !std::isfinite(v)) return 0.0;
    ok = true;
    return v;
}

inline bool yamlTabIndent(const std::string& s) {
    for (char c : s) {
        if (c == '\t') return true;
        if (c != ' ') return false;
    }
    return false;
}

// 들여쓰기 칸 수 — 공백만 센다. 탭이 섞이면 0 이 나와 블록 구조가 통째로 무너지므로,
// 파서는 이 값을 쓰기 전에 탭 들여쓰기를 걸러야 한다.
inline int yamlCountIndent(const std::string& s) {
    int n = 0;
    while (n < (int)s.size() && s[n] == ' ') ++n;
    return n;
}

// ── 블록 스칼라 머리표 ───────────────────────────────────────────────────────
// YAML 블록 스칼라는 '|'(줄바꿈 보존)·'>'(접기)에 잘라내기 지시자(-, +)와 명시 들여쓰기 숫자(1..9)가
// 어느 순서로든 붙을 수 있다('|-', '|+', '|2', '|2-', '|-2', '>', '>-' …).
// 예전엔 파서들이 val == "|" 로 정확 비교해 '|-' 같은 정상 표기를 '값' 으로 읽었고, 그 두 글자가
// 그대로 *MAT 카드가 되어 덱에 쓰레기 한 줄이 찍히고 MID 가 0 이 됐다.
struct YamlBlockHeader {
    bool isBlock = false;   // '|' 또는 '>' 로 여는 블록 스칼라인가
    bool folded  = false;   // '>' 계열 — 줄을 접는다(카드에는 사실상 오류)
    char chomp   = ' ';     // '-' = strip, '+' = keep, ' ' = clip(기본)
    int  indent  = 0;       // 명시 들여쓰기 지시자(0 = 없음)
};

// 값 부분(주석을 뗀 뒤)이 블록 머리표인지 본다. 머리표 문법이 아니면 isBlock=false —
// 그 값은 평문/따옴표 스칼라로 다뤄야 한다.
inline YamlBlockHeader yamlParseBlockHeader(const std::string& v) {
    YamlBlockHeader h;
    if (v.empty() || (v[0] != '|' && v[0] != '>')) return h;
    bool sawChomp = false, sawIndent = false;
    for (size_t i = 1; i < v.size(); ++i) {
        char c = v[i];
        if ((c == '-' || c == '+') && !sawChomp) { h.chomp = c; sawChomp = true; }
        else if (c >= '1' && c <= '9' && !sawIndent) { h.indent = c - '0'; sawIndent = true; }
        else return YamlBlockHeader();   // 머리표가 아니다 (예: '|foo')
    }
    h.isBlock = true;
    h.folded  = (v[0] == '>');
    return h;
}

// 탭 들여쓰기 거부 메시지 — 모든 YAML 파서가 load 가 쓰던 문구 그대로 쓴다.
// 검사는 파일 전체를 훑으므로 op 이 읽지도 않는 구역(주석 대신 쓴 메모, 미사용 키 블록)의 탭도 걸린다.
// 어느 줄인지 바로 찾도록 yamlScanTabIndent 가 badLine 을 '5번째 줄: <내용>' 꼴로 채워 준다.
// 2026-12-04 — 앞선 검사(yamlScanTabIndent 경로판)가 논리 줄 잇기(YamlLogicalLines.h)의 거절도 내므로, 'YAML ' 로 시작하는
// 까닭은 그 글 그대로 「[tag] YAML …」 로 낸다(탭 까닭은 늘 「N번째 줄: …」 로 시작한다).
inline std::string yamlTabIndentMessage(const std::string& tag, const std::string& trimmedLine) {
    if (trimmedLine.rfind("YAML ", 0) == 0) return "[" + tag + "] " + trimmedLine;
    return "[" + tag + "] YAML 들여쓰기에 탭을 쓸 수 없습니다 (공백을 쓰세요): " + trimmedLine;
}

// YAML 파일 전체에서 들여쓰기 탭을 찾는다(찾으면 true + 그 줄). 파서마다 흩어져 있던 countIndent 는
// 공백만 세서, 탭으로 들여쓴 YAML 은 모든 줄이 indent 0 이 되어 블록이 통째로 무너지고도 rc=0 으로
// '아무 일도 안 한' 덱을 냈다 — 파싱 전에 한 번 걸러 rc=1 로 알린다.
// '|'/'>' 리터럴 블록 안의 줄은 구조가 아니라 값이므로 보지 않는다(LS-DYNA 카드 줄) — 단 블록 안이라는
// 판정은 파서(countIndent)와 똑같이 '공백 들여쓰기' 만으로 한다. 예전엔 여기서 탭으로 시작한 카드 줄도
// 블록 안으로 봐 통과시켰는데, 파서는 공백만 세어 그 줄을 블록 밖으로 튕겨 조용히 버렸다 —
// *MAT 카드가 데이터 줄 없이 덱에 실리고도 rc=0 이었다. 이제 그 줄은 구조 줄로 보아 rc=1 로 막는다.
inline bool yamlScanTabIndent(std::istream& f, std::string& badLine) {
    yamlSkipBOM(f);
    int literalIndent = -1;  // '|' 블록을 연 키의 들여쓰기 (-1 = 블록 밖)
    std::string ln;
    int lineNo = 0;
    while (std::getline(f, ln)) {
        ++lineNo;
        if (!ln.empty() && ln.back() == '\r') ln.pop_back();
        size_t ns = ln.find_first_not_of(" \t");
        std::string tr = (ns == std::string::npos) ? "" : ln.substr(ns);
        while (!tr.empty() && (tr.back() == ' ' || tr.back() == '\t')) tr.pop_back();
        int width = (ns == std::string::npos) ? -1 : (int)ns;
        if (literalIndent >= 0) {
            // 블록은 파서와 같은 규칙으로 닫는다 — 들여쓰기는 공백만 센다(yamlCountIndent).
            if (tr.empty() || yamlCountIndent(ln) > literalIndent) continue;
            literalIndent = -1;
        }
        if (tr.empty() || tr[0] == '#') continue;
        if (yamlTabIndent(ln)) { badLine = std::to_string(lineNo) + "번째 줄: " + tr; return true; }
        // 블록을 여는 줄 — standalone_ops 의 countOperations 와 같은 판정.
        // 목록 항목 '- |' 는 대시 열이, 'key: |'(항목 안의 '- key: |' 포함)은 키 열이 기준이다.
        std::string item = yamlStripComment(tr);
        while (!item.empty() && (item.back() == ' ' || item.back() == '\t')) item.pop_back();
        if (item.size() >= 1 && item[0] == '-' &&
            yamlParseBlockHeader(yamlTrimEdges(item.substr(1))).isBlock) { literalIndent = width; continue; }
        std::string body = tr;
        int keyCol = width;
        if (body.substr(0, 2) == "- ") {
            size_t i = 1;
            while (i < body.size() && body[i] == ' ') ++i;
            keyCol += (int)i;
            body = body.substr(i);
        }
        size_t cp = body.find(':');
        if (cp == std::string::npos) continue;
        std::string val = yamlStripComment(body.substr(cp + 1));
        size_t a = val.find_first_not_of(" \t");
        val = (a == std::string::npos) ? "" : val.substr(a);
        while (!val.empty() && (val.back() == ' ' || val.back() == '\t')) val.pop_back();
        if (yamlParseBlockHeader(val).isBlock) literalIndent = keyCol;
    }
    return false;
}

// 경로판(파일을 여는 op 모두가 파싱 전에 부르는 공용 앞선 검사)은 YamlLogicalLines.h 에 있다 — 탭 들여쓰기에 더해
// 논리 줄 잇기(여러 줄 값)를 못 하는 꼴 · 경로 키의 제어 문자도 여기서 rc 1 로 멈춘다(2026-12-04).

// YAML 안의 상대 경로는 그 YAML 파일이 있는 폴더(configDir, 끝 슬래시 없음) 기준으로 푼다.
// 절대 경로는 그대로 두고, 작업 폴더(CWD)로 되돌아가지 않는다. 예전엔 일부 op 이 '/' 없는
// 이름만 붙여 '../data/box.k' 같은 상대 경로를 실행 폴더에서 찾다 열지 못했다.
inline std::string yamlResolvePath(const std::string& configDir, const std::string& p) {
    if (configDir.empty() || p.empty()) return p;
    if (p.size() >= 2 && p[1] == ':') return p;      // Windows 절대 경로(X:\...)
    if (p[0] == '/' || p[0] == '\\') return p;       // POSIX 절대 경로 / UNC
    return configDir + "/" + p;
}

// 산출 파일명에 확장자가 없으면 **그 사실을 알린다 — 이름은 바꾸지 않는다.**
//
// ⚠ 몰래 `.k` 를 붙이면 사용자가 적은 파일명이 도구 때문에 달라지고, 그 사람의 스크립트가 조용히
// 어긋난다. 그래서 고치는 쪽이 아니라 **말하는 쪽**을 택했다. 실사고(2026-10-02 현장 보고):
// `output: Q8-Arm90-relax-c` 로 두니 확장자 없는 파일이 나오고 다음 op 이 `.k` 를 찾아 실패했다 —
// 문제는 확장자가 없다는 것이 아니라 그때 **아무 말도 없었다**는 것이다.
//
// 빈 문자열이면 알릴 것이 없다.
inline std::string yamlOutputExtNote(const std::string& outPath) {
    const size_t slash = outPath.find_last_of("/\\");
    const std::string base = (slash == std::string::npos) ? outPath : outPath.substr(slash + 1);
    if (base.empty() || base.find('.') != std::string::npos) return "";
    return "산출 파일명에 확장자가 없습니다: " + base +
           " — 다음 op 이 `.k` 를 찾으면 못 찾습니다(이름은 적으신 대로 둡니다)";
}

// ── 블록 내용 줄 판정 ────────────────────────────────────────────────────────
// 블록 스칼라 안의 한 줄이 내용인지·블록 끝인지·YAML 오류인지는 들여쓰기 하나로 갈린다.
// 예전엔 단독(standalone_ops)은 '키 열보다 깊으면 내용' 으로만 보고 명시 들여쓰기 지시자를
// 사실상 무시했고, assemble 은 'base 열보다 얕으면 블록 끝' 으로 통째로 버렸다 —
// 같은 '|4' YAML 이 단독은 rc=0 덱, assemble 은 rc=1 'has no material_card' 로 갈렸다.
// PyYAML 기준은 이렇다.
//   빈 줄                        → 블록 안(카드에서는 버린다 — 아래 주석 참고)
//   indent <= 키 열              → 블록 끝(다음 키)
//   base 미정                    → 이 줄이 첫 내용 줄이다(여기서 base 가 정해진다)
//   indent < base 이고 '#' 로 시작 → 주석이라 블록을 닫는다
//   indent < base                → YAML 오류(지시자나 첫 내용 줄보다 얕다)
//   그 밖                        → 내용
// 카드 안 빈 줄(BLANK)은 양쪽 경로 모두 버린다. LS-DYNA 는 빈 줄을 '칸이 모두 빈 데이터 카드'
// (전부 0)로 읽으므로 *MAT 제목 바로 뒤에 남은 빈 줄 하나가 물성을 통째로 0 으로 만든다 —
// 예전엔 단독은 버리고 assemble 은 남겨 같은 YAML 이 한 줄 다른 덱을 냈다.
enum class YamlBlockLineKind { BLANK, CONTENT, END, TOO_SHALLOW };

// 블록 안 빈 줄이 *MAT_..._TITLE 카드의 '제목 줄' 자리인지 본다. 그 자리면 남겨야 하고
// (버리면 데이터 줄이 한 줄 밀려 읽혀 MID 칸을 잘못 잡는다), 그 밖의 빈 줄은 버린다
// (남기면 LS-DYNA 가 칸이 모두 0 인 데이터 줄로 읽는다). 두 파서가 같은 규칙을 쓰도록 여기에 둔다.
inline bool yamlCardBlankIsTitleSlot(const std::string& card) {
    if (card.empty()) return false;
    size_t end = card.size();
    if (card[end - 1] == '\n') --end;          // 마지막 줄바꿈 제외
    if (end == 0) return false;
    size_t nl = card.rfind('\n', end - 1);
    size_t start = (nl == std::string::npos) ? 0 : nl + 1;
    std::string last = card.substr(start, end - start);
    size_t b = last.find_first_not_of(" \t");
    if (b == std::string::npos) return false;   // 직전 줄도 빈 줄이면 제목 자리가 아니다
    if (b != 0) return false;                   // 1열 규칙 — 들여 쓴 「  *MAT…_TITLE」 글(제목 줄)은 키워드 줄이 아니다
    size_t e = last.find_last_not_of(" \t\r");
    last = last.substr(b, e - b + 1);
    for (auto& c : last) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
    return last.rfind("*MAT", 0) == 0 && last.find("_TITLE") != std::string::npos;
}

inline YamlBlockLineKind yamlClassifyBlockLine(const std::string& trimmed, int indent,
                                               int keyIndent, int baseIndent) {
    if (trimmed.empty()) return YamlBlockLineKind::BLANK;
    if (indent <= keyIndent) return YamlBlockLineKind::END;
    if (baseIndent >= 0 && indent < baseIndent)
        return (trimmed[0] == '#') ? YamlBlockLineKind::END : YamlBlockLineKind::TOO_SHALLOW;
    return YamlBlockLineKind::CONTENT;
}

// 얕은 내용 줄 거절 메시지 — 예전 assemble 의 'has no material_card' 는 원인을 가렸다.
inline std::string yamlShallowBlockMessage(const std::string& key, int indent, int baseIndent) {
    return key + ": 블록 내용이 " + std::to_string(baseIndent + 1) + "열보다 얕습니다(" +
           std::to_string(indent + 1) + "열) — '|N' 지시자나 첫 내용 줄의 들여쓰기를 확인하세요 / "
           "block content is indented less than the block requires";
}

// 블록 끝의 빈 줄 처리(chomping). strip('-')·clip(기본)은 끝 줄바꿈을 버리고, keep('+')은 남긴다.
// 카드는 줄 단위라 끝 빈 줄이 덱에 그대로 찍히면 assemble 과 단독 결과가 갈렸다.
inline void yamlChompBlock(std::string& block, char chomp) {
    if (chomp == '+') return;
    while (!block.empty() && (block.back() == '\n' || block.back() == '\r')) block.pop_back();
}

// ── 따옴표 스칼라 ────────────────────────────────────────────────────────────
// 플랫폼(argbuild)·pyKooCAE(yaml.safe_dump)는 조건에 따라 카드를 따옴표 스칼라 한 값으로 내보낸다
// ("*MAT_ELASTIC_TITLE\nSubstrate\n…"). 이스케이프를 풀지 않으면 그 한 줄이 통째로 카드가 되어
// 덱이 깨졌다 — 웹·MCP·체인 경로로 들어온 정상 카드가 조용히 망가지는 자리다.
inline bool yamlIsQuotedScalar(const std::string& v) {
    return v.size() >= 2 && ((v.front() == '"' && v.back() == '"') ||
                             (v.front() == '\'' && v.back() == '\''));
}

// 코드포인트를 UTF-8 로 붙인다(\uXXXX 복원용 — safe_dump 는 한글 제목을 이 꼴로 내보낸다).
inline void yamlAppendUtf8(std::string& out, unsigned long cp) {
    if (cp < 0x80) out += (char)cp;
    else if (cp < 0x800) { out += (char)(0xC0 | (cp >> 6)); out += (char)(0x80 | (cp & 0x3F)); }
    else if (cp < 0x10000) {
        out += (char)(0xE0 | (cp >> 12));
        out += (char)(0x80 | ((cp >> 6) & 0x3F));
        out += (char)(0x80 | (cp & 0x3F));
    } else {
        out += (char)(0xF0 | (cp >> 18));
        out += (char)(0x80 | ((cp >> 12) & 0x3F));
        out += (char)(0x80 | ((cp >> 6) & 0x3F));
        out += (char)(0x80 | (cp & 0x3F));
    }
}

// 따옴표 스칼라를 YAML 규격대로 푼다. 큰따옴표는 \n \t \r \\ \" \/ \0 \a \b \f \v \e \<공백>
// \xHH \uHHHH \UHHHHHHHH 를, 작은따옴표는 '' 만 이스케이프로 본다. 따옴표가 아니면 그대로 돌려준다.
// ★YAML 이 정하지 않은 이스케이프는 역슬래시째 둔다(2026-12-04 사용자 결정 「모르는 이스케이프는 그대로 + 제어 문자는 거절」) —
//   큰따옴표 안 Windows 경로 "C:\Users\x" 의 \U(16진 8자리가 아니다) · \d 같은 글자를 예전엔 역슬래시를 떼고 읽어 'C:Usersx' 를 찾았다.
//   자릿수가 모자란 \x \u \U 도 역슬래시 · 글자 · 읽은 자리 그대로 둔다. 정한 이스케이프(\n \t \uXXXX …)는 예전처럼 푼다 —
//   그래서 "res\dir\new.k" 는 \n 이 줄바꿈으로 풀리고, 그 값을 경로 · 제목에 쓰면 앞단(YamlLogicalLines.h)이 거절한다.
inline std::string yamlDecodeQuotedScalar(const std::string& v) {
    if (!yamlIsQuotedScalar(v)) return v;
    std::string body = v.substr(1, v.size() - 2);
    std::string out;
    if (v.front() == '\'') {
        for (size_t i = 0; i < body.size(); ++i) {
            if (body[i] == '\'' && i + 1 < body.size() && body[i + 1] == '\'') { out += '\''; ++i; }
            else out += body[i];
        }
        return out;
    }
    for (size_t i = 0; i < body.size(); ++i) {
        if (body[i] != '\\') { out += body[i]; continue; }
        if (++i >= body.size()) { out += '\\'; break; }   // 끝에 홀로 남은 역슬래시는 글자
        char c = body[i];
        int hex = (c == 'x') ? 2 : (c == 'u') ? 4 : (c == 'U') ? 8 : 0;
        if (hex > 0) {
            unsigned long cp = 0; int got = 0;
            while (got < hex && i + 1 < body.size() && std::isxdigit((unsigned char)body[i + 1])) {
                char d = body[++i];
                cp = cp * 16 + (unsigned long)(d <= '9' ? d - '0' : (d | 0x20) - 'a' + 10);
                ++got;
            }
            if (got == hex) yamlAppendUtf8(out, cp);
            else {                       // 자릿수가 모자라면 이스케이프가 아니다 — 역슬래시 · 글자 · 읽은 자리 그대로
                out += '\\';
                out += c;
                for (int k = got; k > 0; --k) out += body[i - k + 1];
            }
            continue;
        }
        switch (c) {
            case 'n':  out += '\n'; break;
            case 't':  out += '\t'; break;
            case 'r':  out += '\r'; break;
            case '0':  out += '\0'; break;
            case 'a':  out += '\a'; break;
            case 'b':  out += '\b'; break;
            case 'f':  out += '\f'; break;
            case 'v':  out += '\v'; break;
            case 'e':  out += '\x1b'; break;
            case 'N':  yamlAppendUtf8(out, 0x85); break;
            case '_':  yamlAppendUtf8(out, 0xA0); break;
            case 'L':  yamlAppendUtf8(out, 0x2028); break;
            case 'P':  yamlAppendUtf8(out, 0x2029); break;
            case '"': case '\\': case '/': case ' ': case '\t':
                out += c; break;         // \" \\ \/ \<공백> \<탭> 은 그 글자
            default:   out += '\\'; out += c; break;   // YAML 이 정하지 않은 이스케이프 — 역슬래시째 둔다
        }
    }
    return out;
}

// 흐름 목록 '[a, 'b, c', "d"]' 의 괄호 안(inner)을 칸으로 가르고 칸마다 공통 규칙으로 푼다(yamlDecodeQuotedScalar).
// YAML 규칙대로 따옴표 안 쉼표는 칸의 글자다 — 작은따옴표 안 '' 와 큰따옴표 안 \x 는 따옴표를 닫지 않는다.
// 따옴표는 칸 맨 앞(앞 공백 뒤)에서만 열린다 — 평문 칸 중간의 따옴표(it's)는 글자다. 닫히지 않은 따옴표도 글자로 보고
// 예전처럼 쉼표에서 가른다. 칸 나누기는 std::getline(…, ',') 과 같다(빈 칸도 돌려준다 · 끝 쉼표 뒤 빈 칸은 없다) —
// 빈 칸을 버리는 것은 부르는 쪽이다. 주석은 부르는 쪽이 줄 값에서 이미 뗐다(yamlStripComment).
// 예전엔 op 마다 쉼표마다 갈라 PyYAML 이 쓰는 "['a, b', x]" 가 "'a" · "b'" · "x" 세 칸이 됐다(2026-12-03).
inline std::vector<std::string> yamlFlowListItems(const std::string& inner) {
    std::vector<std::string> pieces;
    std::string cur;
    bool atStart = true;   // 칸 첫 글자 자리(앞 공백만 지났다)
    for (size_t i = 0; i < inner.size(); ++i) {
        const char c = inner[i];
        if (c == ',') { pieces.push_back(cur); cur.clear(); atStart = true; continue; }
        if (atStart && (c == ' ' || c == '\t')) { cur += c; continue; }
        if (atStart && (c == '"' || c == '\'')) {
            size_t j = i + 1;
            bool closed = false;
            while (j < inner.size()) {
                if (c == '"' && inner[j] == '\\') { j += 2; continue; }
                if (inner[j] == c) {
                    if (c == '\'' && j + 1 < inner.size() && inner[j + 1] == '\'') { j += 2; continue; }
                    closed = true;
                    break;
                }
                ++j;
            }
            if (closed) {
                cur.append(inner, i, j - i + 1);
                i = j;
                atStart = false;
                continue;
            }
        }
        atStart = false;
        cur += c;
    }
    if (!cur.empty()) pieces.push_back(cur);
    std::vector<std::string> out;
    out.reserve(pieces.size());
    for (const auto& p : pieces) out.push_back(yamlDecodeQuotedScalar(yamlTrimEdges(p)));
    return out;
}

// ★수 칸 한 규칙(2026-12-12 · 사용자 결정 Q3) — assemble · 단독 설정 리더(AssemblyConfigReader · standalone_ops)의 수 칸은 값 **전체**가
//   수일 때만 받는다. 정수 칸은 정수 전체(앞뒤 빈칸 · 부호 · 숫자만 · int 범위), 실수 칸은 유한한 실수 전체(yamlNumberValue). 따옴표 스칼라는
//   푼 값으로 본다(맥락마다 따옴표를 풀기도 안 풀기도 했다 — 같은 글자는 같게 읽는다). 못 읽으면 YamlNumberError 「<키> 를 수로 읽지
//   못했다 — '<값>'」(rc 1). 예전엔 std::stoi · std::stod 가 앞머리 수만 읽고(「5,0」 → 5 · 「10abc」 → 10 · 「1.5」 → 1) 둘레의 말없는
//   catch(...) 가 못 읽은 값을 기본값으로 떨어뜨렸다(rc 0)
struct YamlNumberError : std::runtime_error {
    using std::runtime_error::runtime_error;
};

inline long long yamlIntegerValue(const std::string& raw, bool& ok) {
    ok = false;
    const size_t a = raw.find_first_not_of(" \t\r\n");
    if (a == std::string::npos) return 0;
    const std::string t = raw.substr(a, raw.find_last_not_of(" \t\r\n") - a + 1);
    size_t i = (t[0] == '+' || t[0] == '-') ? 1 : 0;
    if (i >= t.size() || t.size() - i > 18) return 0;   // 숫자 열여덟 자리까지(long long 안) — 그보다 길면 int 범위 밖이다
    for (size_t k = i; k < t.size(); ++k)
        if (!std::isdigit(static_cast<unsigned char>(t[k]))) return 0;
    ok = true;
    return std::strtoll(t.c_str(), nullptr, 10);
}

inline int yamlInt(const std::string& key, const std::string& raw) {
    bool ok = false;
    const long long v = yamlIntegerValue(yamlDecodeQuotedScalar(raw), ok);
    if (!ok || v < INT_MIN || v > INT_MAX)
        throw YamlNumberError(key + " 를 수로 읽지 못했다 — '" + raw + "'(정수 칸 — 값 전체가 정수여야 한다)");
    return static_cast<int>(v);
}

inline double yamlReal(const std::string& key, const std::string& raw) {
    bool ok = false;
    const double v = yamlNumberValue(yamlDecodeQuotedScalar(raw), ok);
    if (!ok) throw YamlNumberError(key + " 를 수로 읽지 못했다 — '" + raw + "'(값 전체가 유한한 수여야 한다)");
    return v;
}

// 값을 적지 않은 칸인가 — `key:` · `key: ~` · `key: null`
inline bool yamlBlank(const std::string& raw) {
    std::string v;
    for (char c : raw) if (c != ' ' && c != '\t') v += static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return v.empty() || v == "~" || v == "null";
}

// 참 · 거짓 칸(2026-12-26) — true · yes · on · 1 과 false · no · off · 0(대소문자 무관). 값을 적지 않았으면 「안 준 것」 이라 now(지금 값)를 그대로 돌려주고, 그 밖이면 수 칸처럼
//   멈춘다. 예전엔 op 마다 소문자 true · yes · 1 만 참으로 보고 나머지를 말없이 거짓으로 읽어, 「strip: True」 · 「energy: on」 이 꺼진 채 rc 0 으로 돌았다
inline bool yamlBool(const std::string& key, const std::string& raw, bool now) {
    if (yamlBlank(raw)) return now;
    bool ok = false;
    const bool v = yamlBoolValue(yamlDecodeQuotedScalar(raw), ok);
    if (!ok) throw YamlNumberError(key + " 를 참 · 거짓으로 읽지 못했다 — '" + raw + "'(true 나 false 로 적는다)");
    return v;
}

// 파트 칸(loads · boundaries · constraints 의 part — assemble 과 단독 load · boundary · rbe) — 값 전체가 정수면 PID, 아니면 파트 이름(사용자 결정
//   Q3 의 정수 규칙 · 예전엔 std::stoi 가 앞머리 수만 읽어 「10abc」 를 PID 10 으로 읽었다). 2026-12-19 — 두 리더가 같이 쓰게 여기로 옮겼다(U4)
inline void yamlPartRef(const std::string& val, int& pid, std::string& name) {
    bool ok = false;
    const long long n = yamlIntegerValue(yamlDecodeQuotedScalar(val), ok);
    if (ok && n >= INT_MIN && n <= INT_MAX) pid = static_cast<int>(n);
    else name = val;
}

// ★수 목록 칸(2026-12-13 · 사용자 결정 Q5) — load · boundary · rbe 의 direction(수 셋) · load curve 항목 · wrap center · indent points 항목
//   (수 둘)은 괄호 목록 꼴 `[a, b(, c)]` 에 수가 정해진 만큼 있어야 한다. 괄호가 아니거나(`z` · `5` · `0.0 1.0` · `2, 9`) 빈 목록 · 빈 칸 ·
//   원소 수가 틀리면 「<키> 를 수 목록으로 읽지 못했다 — '<값>'(…)」(YamlNumberError · rc 1). 원소마다는 수 칸 한 규칙(Q3 · yamlReal —
//   수가 아닌 원소는 「<키> 를 수로 읽지 못했다」). 예전엔 그 꼴이 아니면 말없이 버렸다 — boundary 의 `direction: z` 가 방향 영벡터로 면을
//   골랐고 곡선 점 · center(자동 중심으로) · points 항목이 빠졌으며 `[0, 1]` 은 남은 칸을 0 으로 채웠다.
//   값이 YAML null(빈 값 · `~` · `null` — 값 없는 대시 줄 포함)이어도 같은 글로 rc 1 이다(2026-12-13 사용자 결정 「플랫폼(argbuild)이 값이 None
//   인 인자를 YAML 에 쓰지 않는다 … C++ 의 엄격 읽기는 그대로 두어, 사람이 손으로 쓴 YAML 의 `key:`(값 빠뜨림)는 rc 1 로 알린다」 — Q3 스칼라와 한 규칙)
inline std::vector<double> yamlRealList(const std::string& key, const std::string& raw, size_t n) {
    const std::string v = yamlTrimEdges(yamlDecodeQuotedScalar(yamlTrimEdges(raw)));
    const auto bad = [&]() {
        return YamlNumberError(key + " 를 수 목록으로 읽지 못했다 — '" + raw + "'(괄호 목록 꼴로 수 " + std::to_string(n) + " 개 — " +
                               (n == 3 ? "[x, y, z]" : "[a, b]") + ")");
    };
    if (v.size() < 2 || v.front() != '[' || v.back() != ']') throw bad();
    const std::vector<std::string> items = yamlFlowListItems(v.substr(1, v.size() - 2));
    if (items.size() != n) throw bad();
    std::vector<double> out;
    out.reserve(n);
    for (const auto& it : items) {
        if (yamlTrimEdges(it).empty()) throw bad();
        out.push_back(yamlReal(key, it));
    }
    return out;
}

// 개수를 정하지 않은 수 목록 — `[1.0, 1.5]` 또는 수 하나
inline std::vector<double> yamlRealSeries(const std::string& key, const std::string& raw) {
    const std::string v = yamlTrimEdges(yamlDecodeQuotedScalar(yamlTrimEdges(raw)));
    if (v.empty() || v.front() != '[') return {yamlReal(key, v)};
    const size_t n = v.back() == ']' ? yamlFlowListItems(v.substr(1, v.size() - 2)).size() : 0;
    if (n == 0) throw YamlNumberError(key + " 를 수 목록으로 읽지 못했다 — '" + raw + "'(예 — [1.0, 1.5])");
    return yamlRealList(key, v, n);
}

// 값이 따옴표로 열렸는데 그 줄에서 닫히지 않으면 YAML 은 다음 줄로 이어 읽는다.
// PyYAML(yaml.safe_dump)은 80칸이 넘는 카드를 '\' + 줄바꿈으로 접어 내보내므로, 이어 읽지 않으면
// 체인·웹에서 온 긴 카드가 통째로 깨진다. lines[li] 의 값이 firstVal 일 때 닫는 따옴표까지 이어 붙여
// 따옴표째로 joined 에 담고, 마지막으로 소비한 줄 번호를 endLine 에 준다. 닫히지 않으면 false.
inline bool yamlJoinQuotedScalar(const std::vector<std::string>& lines, size_t li,
                                 const std::string& firstVal, std::string& joined, size_t& endLine) {
    if (firstVal.empty() || (firstVal[0] != '"' && firstVal[0] != '\'')) return false;
    const char q = firstVal[0];
    std::string acc, cur = firstVal.substr(1);
    size_t i = li;
    for (;;) {
        size_t p = 0, closeAt = std::string::npos;
        while (p < cur.size()) {
            if (q == '"') {
                if (cur[p] == '\\') { p += 2; continue; }
                if (cur[p] == '"') { closeAt = p; break; }
            } else if (cur[p] == '\'') {
                if (p + 1 < cur.size() && cur[p + 1] == '\'') { p += 2; continue; }
                closeAt = p; break;
            }
            ++p;
        }
        if (closeAt != std::string::npos) {
            acc += cur.substr(0, closeAt);
            endLine = i;
            joined = std::string(1, q) + acc + std::string(1, q);
            return true;
        }
        // 줄이 끝났다 — 다음 줄로 이어진다. 끝 공백은 버리고, 홀수 개 '\' 로 끝나면
        // 줄바꿈 자체가 이스케이프된 것이라 아무것도 넣지 않는다(아니면 공백 하나로 접힌다).
        while (!cur.empty() && (cur.back() == ' ' || cur.back() == '\t')) cur.pop_back();
        bool escapedBreak = false;
        if (q == '"') {
            size_t bs = 0;
            while (bs < cur.size() && cur[cur.size() - 1 - bs] == '\\') ++bs;
            escapedBreak = (bs % 2) == 1;
        }
        if (escapedBreak) { cur.pop_back(); acc += cur; }
        else { acc += cur; acc += ' '; }
        if (++i >= lines.size()) return false;
        cur = lines[i];
        if (!cur.empty() && cur.back() == '\r') cur.pop_back();
        size_t a = cur.find_first_not_of(" \t");
        cur = (a == std::string::npos) ? "" : cur.substr(a);
    }
}

// ── 카드 값 판정 ─────────────────────────────────────────────────────────────
// 카드로 쓸 수 없는 값을 걸러 낸다. 이유를 why 에 한국어+영어로 담는다.
//  (1) *MAT 키워드 줄이 없는 값(예: '|-', 'Substrate') — MID 를 쓸 자리가 아예 없다.
//  (2) 키워드 줄이 1열에서 시작하지 않는 값 — LS-DYNA 는 1열의 '*' 만 키워드로 읽는다.
//      '|1'·'|2' 지시자나 앞 공백이 든 따옴표 값(argbuild·pyKooCAE 경로)이 그대로 들어오면
//      덱에 ' *MAT_ELASTIC_TITLE' 이 찍혀 앞 카드의 데이터 줄처럼 붙고, *PART 의 mid 는
//      정의되지 않은 MID 를 가리킨다 — 예전엔 rc=0, 경고 0줄이었다.
//  (3) 키워드 줄 뒤에 데이터 줄이 없는 값 — MID 를 쓸 자리가 없어 *PART 의 mid 가 0 이 된다.
// '*MAT_..._TITLE' 은 제목 줄이 데이터 줄이 아니므로 따로 센다. 제목 줄 판정은 추측하지 않는다
// ('제목처럼 보이는지' 로 나누면 '7075-T6 aluminum' 같은 실제 제목에서 틀린다):
//   내용 줄('$' 주석·빈 줄 제외)이 두 줄 이상이면 첫 줄이 제목, 나머지가 데이터 줄이다.
//   한 줄뿐이면 그 줄이 제목인지 데이터인지로 결과가 갈리는데, 카드를 덱에 싣는 쪽
//   (ModelAssembler 의 matCardFindMidFields)은 제목으로 먹어 MID 칸을 못 찾는다 —
//   *PART 의 mid 가 0 이 되고 2층부터 카드가 '이미 씀' 으로 버려진다. 그래서 여기서 rc=1 로 멈추고
//   제목 줄이 없다는 사실을 알린다(조용히 틀린 덱을 내지 않는다).
// 카드로 볼 수 있으면 true.
inline bool yamlCardLooksUsable(const std::string& card, std::string& why) {
    std::vector<std::string> raw;   // 빈 줄만 버린 줄들 — 앞 공백은 1열 판정에 쓰므로 지우지 않는다
    {
        std::istringstream iss(card);
        std::string ln;
        while (std::getline(iss, ln)) {
            if (!ln.empty() && ln.back() == '\r') ln.pop_back();
            if (ln.find_first_not_of(" \t") == std::string::npos) continue;   // 빈 줄
            raw.push_back(ln);
        }
    }
    size_t kw = raw.size();
    for (size_t i = 0; i < raw.size(); ++i)
        if (yamlTrimEdges(raw[i])[0] == '*') { kw = i; break; }
    if (kw == raw.size()) {
        why = "*MAT 키워드 줄이 없습니다 / no '*MAT...' keyword line";
        return false;
    }
    if (raw[kw][0] != '*') {
        why = "키워드 줄이 1열에서 시작하지 않습니다 ('" + yamlTrimEdges(raw[kw]) +
              "' 앞에 공백이 있습니다) — '|N' 지시자나 따옴표 값의 앞 공백을 확인하세요 / "
              "the keyword line must start at column 1";
        return false;
    }
    std::vector<size_t> content;    // 키워드 줄 뒤의 '$' 주석이 아닌 줄
    for (size_t i = kw + 1; i < raw.size(); ++i)
        if (yamlTrimEdges(raw[i])[0] != '$') content.push_back(i);
    if (content.empty()) {
        why = "키워드 줄 뒤에 데이터 줄이 없습니다 — MID 를 쓸 자리가 없어 mid 0 덱이 됩니다 / "
              "no data line after the keyword line";
        return false;
    }
    // *MAT_..._TITLE 인데 내용 줄이 하나뿐이면 제목 줄이 빠진 것이다. 여기서 막지 않는다 —
    // 사용자가 실제로 이렇게 쓰고, 어셈블러가 그 줄을 데이터 줄로 읽은 뒤 [WARN] 을 내고
    // 빠진 제목 줄을 채워 덱을 내보낸다(그래야 LS-DYNA·자체 리더가 그 재질을 읽는다).
    // 여기서 거절하면 예전에 mid 0 덱을 받던 사용자가 이번엔 아예 못 돌린다.
    return true;
}

// '>' 블록은 줄을 접어 카드를 한 줄로 만든다 — LS-DYNA 카드는 줄 단위라 접힌 카드는 반드시 깨진다.
// 받아들여 경고만 내면 '조용히 틀린 덱' 이 되므로 거절한다('|' 로 바꾸라고 알린다).
inline std::string yamlFoldedCardMessage(const std::string& key) {
    return key + ": '>' 블록은 카드를 한 줄로 접어 덱이 깨집니다 — '|' 를 쓰세요 / "
                 "folded ('>') block scalars join the card into one line; use '|'";
}

}  // namespace KooRemapper

// 논리 줄 앞단(YamlIn · 경로판 yamlScanTabIndent) — 이 머리를 쓰는 파서 모두가 같이 받는다
#include "util/YamlLogicalLines.h"
