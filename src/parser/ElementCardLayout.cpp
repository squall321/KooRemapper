// *ELEMENT_* 키워드 옵션을 매뉴얼 표대로 카드 줄 수로 바꾸는 판정기 (헤더의 인용 참조)
#include "parser/ElementCardLayout.h"

#include "parser/CarryoverPlan.h"   // integralField — 실수 꼴로 적은 정수 칸
#include "parser/DeckScan.h"   // 카드 칸 읽기(cardFields · fieldInt) — 격자 밖 요소 걸음이 쓴다
#include "util/YamlComment.h"  // yamlSkipBOM — 덱 맨 앞의 BOM

#include <algorithm>
#include <charconv>
#include <cctype>
#include <cstdlib>
#include <fstream>
#include <iomanip>
#include <iterator>
#include <limits>
#include <sstream>
#include <vector>

namespace KooRemapper {

namespace {

// 키워드 줄에서 칸 폭 접미사를 떼어 내고 키워드 토큰만 돌려준다.
// 매뉴얼이 정한 접미사는 '%'(i10) '+'(long) '-'(standard) 셋뿐이고, 매뉴얼 예시는
// "*NODE %" 처럼 공백을 두고 쓴다(19342-19348, 19356-19360) — 붙여 쓴 형태도 같이 받는다.
// 그 밖의 꼬리글(LS-PrePost 의 "(ten nodes format)" 같은 주석)은 매뉴얼에 없다 —
// 공백에서 잘라 버리고 줄 수·칸 폭 판정에는 절대 쓰지 않는다.
std::string stripKeyword(const std::string& line, bool* i10, bool* lng, bool* stdw) {
    size_t s = line.find_first_not_of(" \t");
    if (s == std::string::npos) return std::string();
    std::string kw = line.substr(s);
    while (!kw.empty() && (kw.back() == '\r' || kw.back() == '\n' || kw.back() == ' ' || kw.back() == '\t'))
        kw.pop_back();
    // 접미사는 줄 맨 끝에만 온다. 떼어 낸 나머지에 공백이 남으면 그건 꼬리글이지 접미사가 아니다.
    while (!kw.empty() && (kw.back() == '%' || kw.back() == '+' || kw.back() == '-')) {
        char suf = kw.back();
        std::string head = kw.substr(0, kw.size() - 1);
        while (!head.empty() && (head.back() == ' ' || head.back() == '\t')) head.pop_back();
        if (head.find_first_of(" \t") != std::string::npos) break;   // 꼬리글이 붙은 줄
        if (suf == '%' && i10)  *i10 = true;
        if (suf == '+' && lng)  *lng = true;
        if (suf == '-' && stdw) *stdw = true;
        kw = head;
    }
    size_t sp = kw.find_first_of(" \t");
    if (sp != std::string::npos) kw = kw.substr(0, sp);
    for (auto& c : kw) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
    return kw;
}

std::string normalizeKeyword(const std::string& line, ElementKeywordInfo& info) {
    return stripKeyword(line, &info.i10Suffix, &info.longSuffix, &info.stdSuffix);
}

// '_' 로 나눈 옵션 토큰들(키워드 본체 뒤)
std::vector<std::string> splitOptions(const std::string& kw, const std::string& base) {
    std::vector<std::string> out;
    if (kw.size() <= base.size()) return out;
    std::string rest = kw.substr(base.size());
    if (rest.empty() || rest[0] != '_') {
        out.push_back("<BAD>");    // *ELEMENT_SOLIDXYZ 처럼 붙어 있으면 옵션이 아니다
        return out;
    }
    size_t i = 1;
    while (i <= rest.size()) {
        size_t j = rest.find('_', i);
        if (j == std::string::npos) j = rest.size();
        if (j > i) out.push_back(rest.substr(i, j - i));
        i = j + 1;
    }
    return out;
}

}  // namespace

int solidNodesFromElform(int elform) {
    // Vol_I 228671-228677
    switch (elform) {
        // 10절점 사면체. 표에 없어서 `0`(= 모름) 으로 떨어졌는데 **사실과 다르다** —
        // 그래서 `restack` 이 TET10 파트를 '고차라 못 한다' 가 아니라 '유효한 압출이 아니다' 라는
        // **엉뚱한 까닭**으로 거절했다. 카드 폭은 그대로다: solidCardLines(10,·) = 2 + extra 이고
        // 등록 전 폴백도 2 + extra 였다(실측으로 덱 바이트가 바뀌지 않는다).
        case 16: return 10;   // 10-node tetrahedron
        case 17: return 10;   // 10-node composite tetrahedron
        case 23: return 20;   // 20-node solid
        case 24: return 27;   // 27-node solid
        case 25: return 21;   // 21-noded quadratic pentahedron
        case 26: return 15;   // 15-noded quadratic tetrahedron
        case 27: return 20;   // 20-noded cubic tetrahedron
        case 28: return 40;   // 40-noded cubic pentahedron
        case 29: return 64;   // 64-noded cubic hexahedron
        default: return 0;
    }
}

bool isKeywordCardName(const std::string& kwUpper) {
    return kwUpper == "*KEYWORD" || kwUpper == "*KEYWORD_ID" || kwUpper == "*KEYWORD_JOBID";
}

bool isKeywordCardLine(const std::string& line) {
    if (!deckscan::isKeywordLine(line)) return false;          // 1 칸의 `*` — 들여쓴 줄은 키워드가 아니다(Vol_I 17940)
    return isKeywordCardName(deckscan::keywordToken(line));
}

// *KEYWORD 줄의 i10 / long 옵션 (Vol_I 19305-19312, 19356-19360).
// "long=s" 는 표준을 읽고 long 으로 쓰라는 뜻이라 읽기 폭은 표준(8)이다(19308).
int keywordCardDeckWidth(const std::string& keywordLine) {
    if (!isKeywordCardLine(keywordLine)) return 0;
    // 선택지는 이름 뒤의 낱말이다 — `LONG=Y` · `long = s` · `I10=Y` · 값 없이 쓴 `LONG`(켠 것). 예전엔 줄에서 글자 「LONG」 을
    // 찾아 `JOBID=LONGRUN` · `memory=belong` 을 `LONG=Y` 로 읽었다(2026-11-22 · 3차 2판 — 표준 덱이 20 칸으로 나갔다).
    std::string up = keywordLine;
    for (auto& c : up) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
    std::string norm;                                            // `=` 둘레의 공백을 지운다 — 「LONG = Y」 를 낱말 하나로
    for (size_t i = 0; i < up.size(); ++i) {
        const char c = up[i];
        if (c == ' ' || c == '\t' || c == '\r') {
            size_t j = up.find_first_not_of(" \t", i);
            const bool beforeEq = j != std::string::npos && up[j] == '=';
            const bool afterEq = !norm.empty() && norm.back() == '=';
            if (beforeEq || afterEq) continue;
            norm += ' ';
            continue;
        }
        norm += (c == ',') ? ' ' : c;
    }
    char lv = 0, iv = 0;
    std::istringstream words(norm);
    std::string w;
    words >> w;                                                  // 키워드 이름
    while (words >> w) {
        const size_t eq = w.find('=');
        const std::string name = w.substr(0, eq);
        const char val = (eq == std::string::npos || eq + 1 >= w.size()) ? 'Y' : w[eq + 1];
        if (name == "LONG") lv = val;
        else if (name == "I10") iv = val;
    }
    if (lv == 'Y' || lv == 'K') return 20;
    if (iv && iv != 'N') return 10;
    if (lv == 'S') return 8;
    return 0;
}

int deckFieldWidth(const std::vector<std::string>& lines) {
    // 첫 `*KEYWORD` 카드(1 칸 · `*KEYWORD_ID` · `*KEYWORD_JOBID` 포함)가 정한다 — 매뉴얼은 그것이 첫 카드라 한다(Vol_I 18086).
    // 둘째 `*KEYWORD` · 들여쓴 줄은 폭을 정하지 않는다(리더 · 쓰기가 같은 규칙 — 예전엔 리더는 마지막, 쓰기는 들여쓴 첫 줄을 셌다)
    for (const auto& l : lines) {
        if (!isKeywordCardLine(l)) continue;
        const int w = keywordCardDeckWidth(l);
        return w > 0 ? w : 8;
    }
    return 8;
}

bool hasKeywordCard(const std::vector<std::string>& lines) {
    for (const auto& l : lines)
        if (isKeywordCardLine(l)) return true;
    return false;
}

int keywordFieldWidth(const std::string& keywordLine, int deckFw) {
    bool i10 = false, lng = false, stdw = false;
    stripKeyword(keywordLine, &i10, &lng, &stdw);
    if (lng)  return 20;
    if (i10)  return 10;
    if (stdw) return 8;
    return deckFw > 0 ? deckFw : 8;
}

int realFieldWidth(int intFw) { return intFw >= 20 ? 20 : 16; }

void widenGeneratedCards(std::vector<std::string>& lines, int deckFw) {
    if (deckFw < 20) return;
    auto trim = [](const std::string& x) {
        const size_t a = x.find_first_not_of(" \t\r"), b = x.find_last_not_of(" \t\r");
        return a == std::string::npos ? std::string() : x.substr(a, b - a + 1);
    };
    std::string kw;
    int nline = 0;
    for (auto& l : lines) {
        if (deckscan::isKeywordLine(l)) { kw = deckscan::kwBare(deckscan::keywordToken(l)); nline = 0; continue; }
        const std::string tr = trim(l);
        if (tr.empty() || tr[0] == '$') continue;
        ++nline;
        const bool titleKw = kw.find("_TITLE") != std::string::npos;
        if (kw == "*TITLE" || (titleKw && nline == 1) || (kw.rfind("*PART", 0) == 0 && nline % 2 == 1)) continue;
        if (kw.rfind("*NODE", 0) == 0 || kw.rfind("*ELEMENT_", 0) == 0) continue;
        if (kw.rfind("*INCLUDE", 0) == 0) continue;            // 파일 이름 줄은 칸이 아니다
        if (kw.rfind("*DEFINE_CURVE", 0) == 0 && nline > (titleKw ? 2 : 1)) continue;
        if (kw.rfind("*CONTACT_", 0) == 0 && kw.size() > 3 && kw.compare(kw.size() - 3, 3, "_ID") == 0 && nline == 1) {
            const std::string cid = trim(l.substr(0, std::min<size_t>(10, l.size())));
            const std::string head = l.size() > 10 ? l.substr(10) : std::string();   // 제목 칸은 글 그대로(앞 공백 포함)
            l = std::string(20 - std::min<size_t>(20, cid.size()), ' ') + cid + head;
            continue;
        }
        std::string out;
        for (size_t c = 0; c < l.size(); c += 10) {
            const std::string f = trim(l.substr(c, 10));
            out += std::string(20 - std::min<size_t>(20, f.size()), ' ') + f;
        }
        while (!out.empty() && out.back() == ' ') out.pop_back();
        l = out;
    }
}

std::string widenGeneratedDeck(const std::string& text, int deckFw) {
    if (deckFw < 20) return text;
    std::vector<std::string> lines;
    size_t a = 0;
    while (a < text.size()) {
        const size_t b = text.find('\n', a);
        lines.push_back(text.substr(a, b == std::string::npos ? std::string::npos : b - a));
        if (b == std::string::npos) break;
        a = b + 1;
    }
    for (auto& l : lines) {
        if (!deckscan::isKeywordLine(l)) continue;
        if (deckscan::keywordToken(l) == "*KEYWORD" && l.find_first_not_of(" \t\r", l.find_first_of("Kk") + 7) == std::string::npos)
            l = "*KEYWORD LONG=Y";
        break;
    }
    widenGeneratedCards(lines, deckFw);
    std::string out;
    for (size_t i = 0; i < lines.size(); ++i) out += lines[i] + (i + 1 < lines.size() || (!text.empty() && text.back() == '\n') ? "\n" : "");
    return out;
}

bool toDeckWidth(const std::string& text, int deckFw, std::string& out, std::string& why) {
    if (deckFw != 10 && deckFw < 20) { out = text; return true; }
    const size_t iw = deckFw >= 20 ? 20 : 10, rw = deckFw >= 20 ? 20 : 16;
    auto trim = [](const std::string& x) {
        const size_t a = x.find_first_not_of(" \t\r"), b = x.find_last_not_of(" \t\r");
        return a == std::string::npos ? std::string() : x.substr(a, b - a + 1);
    };
    auto pad = [](const std::string& v, size_t w) { return std::string(w > v.size() ? w - v.size() : 0, ' ') + v; };
    std::vector<std::string> lines;
    size_t a = 0;
    while (a < text.size()) {
        const size_t b = text.find('\n', a);
        lines.push_back(text.substr(a, b == std::string::npos ? std::string::npos : b - a));
        if (b == std::string::npos) break;
        a = b + 1;
    }
    std::string kw;
    bool header = false;
    for (size_t i = 0; i < lines.size(); ++i) {
        std::string& l = lines[i];
        if (deckscan::isKeywordLine(l)) {
            kw = deckscan::kwBare(deckscan::keywordToken(l));
            if (!header && kw == "*KEYWORD") { l = deckFw >= 20 ? "*KEYWORD LONG=Y" : "*KEYWORD I10=Y"; header = true; }
            continue;
        }
        const std::string tr = trim(l);
        if (tr.empty() || tr[0] == '$') continue;
        const bool node = kw.rfind("*NODE", 0) == 0, elem = kw.rfind("*ELEMENT_", 0) == 0;
        if (!node && !elem) continue;
        if (kw != "*NODE" && kw != "*ELEMENT_SHELL" && kw != "*ELEMENT_SOLID" && kw != "*ELEMENT_TSHELL") {
            why = kw + " — 칸 폭을 옮길 줄 모르는 꼴이다";
            return false;
        }
        static const size_t nodeCut[] = {0, 8, 24, 40, 56, 64, 72};
        std::vector<std::string> f;
        if (node) for (int k = 0; k < 6 && nodeCut[k] < l.size(); ++k) f.push_back(trim(l.substr(nodeCut[k], nodeCut[k + 1] - nodeCut[k])));
        else for (size_t c = 0; c < l.size(); c += 8) f.push_back(trim(l.substr(c, 8)));
        if ((node && l.size() > 72) || std::any_of(f.begin(), f.end(), [](const std::string& x) { return x.find_first_of(" \t") != std::string::npos; })) {
            why = kw + " 의 " + std::to_string(i + 1) + " 째 줄 — 칸이 어긋났다";
            return false;
        }
        std::string o;
        for (size_t k = 0; k < f.size(); ++k) o += pad(f[k], node && k >= 1 && k <= 3 ? rw : iw);
        while (!o.empty() && o.back() == ' ') o.pop_back();
        l = o;
    }
    widenGeneratedCards(lines, deckFw);   // LONG 이면 10 칸 카드도(절점 · 요소 · 제목 · 곡선 점 줄은 건드리지 않는다)
    out.clear();
    for (size_t i = 0; i < lines.size(); ++i) out += lines[i] + (i + 1 < lines.size() || (!text.empty() && text.back() == '\n') ? "\n" : "");
    return true;
}

std::string formatRealField(double value, int width, int precision) {
    // 수마다 ostringstream 을 지어 찍던 것을 std::to_chars(scientific · 정밀도)로 — 같은 글이다. libstdc++ 의 scientific · setprecision 은
    // C 로캘의 "%.*e" 로 찍고(이 프로그램은 로캘을 바꾸지 않는다) to_chars 는 표준이 「C 로캘 printf 와 같다」 고 정한다 — 무작위 비트 ·
    // 반올림 경계 · inf · nan · 아래넘침 690만 개를 snprintf 와 바이트 대조해 다른 것이 없었다. 160만 요소 덱 쓰기에서 스트림 531만 개를
    // 지었다(B16 · 2026-12-04)
    char buf[128];
    int len = 0;
    for (int p = std::max(precision, 0); p >= 0; --p) {
        const auto r = std::to_chars(buf, buf + sizeof(buf), value, std::chars_format::scientific, p);
        len = r.ec == std::errc() ? static_cast<int>(r.ptr - buf) : -1;
        if (len < 0) {   // 글이 버퍼를 넘는 정밀도 — 예전 길 그대로
            std::ostringstream oss;
            oss << std::scientific << std::setprecision(p) << value;
            const std::string t = oss.str();
            if ((int)t.size() <= width || p == 0) return (int)t.size() < width ? std::string(width - t.size(), ' ') + t : t;
            continue;
        }
        if (len <= width) break;
    }
    std::string s;
    if (len < width) s.assign(static_cast<size_t>(width - len), ' ');
    s.append(buf, static_cast<size_t>(len));
    return s;
}

int solidCardLines(int nodes, int extraCards) {
    if (nodes < 1) nodes = 8;
    int nodeCards = (nodes + 9) / 10;          // Card 2 + Card 3 반복 (163632-163634)
    if (nodeCards < 1) nodeCards = 1;
    return 1 + nodeCards + extraCards;
}

ElementKeywordInfo parseElementKeyword(const std::string& keywordLine) {
    ElementKeywordInfo info;
    std::string kw = normalizeKeyword(keywordLine, info);
    info.keyword = kw;
    if (kw.rfind("*ELEMENT_SOLID", 0) == 0)       info.family = ElemFamily::SOLID;
    else if (kw.rfind("*ELEMENT_TSHELL", 0) == 0) info.family = ElemFamily::TSHELL;
    else if (kw.rfind("*ELEMENT_SHELL", 0) == 0)  info.family = ElemFamily::SHELL;
    else { info.family = ElemFamily::NONE; return info; }

    const char* base = (info.family == ElemFamily::SOLID)  ? "*ELEMENT_SOLID"
                     : (info.family == ElemFamily::TSHELL) ? "*ELEMENT_TSHELL"
                                                           : "*ELEMENT_SHELL";
    auto opts = splitOptions(kw, base);

    auto unsupported = [&](const std::string& why) {
        info.supported = false;
        if (info.reason.empty()) info.reason = why;
    };

    for (const auto& o : opts) {
        if (o == "TITLE") continue;   // 이 저장소가 예전부터 받아 온 변형 — 카드 줄 수를 바꾸지 않는다
        if (info.family == ElemFamily::SOLID) {
            // 절점 수를 정하는 옵션 (163574-163587, 164055-164057)
            if      (o == "H20" || o == "T20") info.optionNodes = 20;
            else if (o == "T15")               info.optionNodes = 15;
            else if (o == "P21")               info.optionNodes = 21;
            else if (o == "H27")               info.optionNodes = 27;
            else if (o == "P40")               info.optionNodes = 40;
            else if (o == "H64")               info.optionNodes = 64;
            // 변환 옵션 — 덱에는 원래 4·8 절점 그대로다(Remark 1, 164017-164034)
            else if (o == "TET4TOTET10" || o == "H8TOH20" || o == "H8TOH27" || o == "H8TOH64") info.conversion = true;
            else if (o == "ORTHO") info.extraCards += 2;   // Card 4, Card 5 (163645-163656)
            else if (o == "DOF")   { info.extraCards += 1; info.dof = true; }   // Card 6 (163657-163667)
            else unsupported("*ELEMENT_SOLID 의 옵션 '" + o + "' 은 카드 줄 수를 확정할 수 없습니다");
        } else if (info.family == ElemFamily::SHELL) {
            if      (o == "THICKNESS" || o == "BETA" || o == "MCID") info.thicknessCard = true;
            else if (o == "OFFSET") info.extraCards += 1;  // Card 4 (162206-162219)
            else if (o == "DOF")    { info.extraCards += 1; info.dof = true; }  // Card 5 (162243-162261)
            else if (o == "COMPOSITE" || o == "LONG") info.dataDependent = true;
            // 변환 옵션 `_SHL4_TO_SHL8` — 덱에는 원래 3 · 4 절점 그대로다(Remark 9 · 줄 수는 바꾸지 않는다)
            else if (o == "SHL4TOSHL8" || o == "SHL4" || o == "TO" || o == "SHL8") info.conversion = true;
            else unsupported("*ELEMENT_SHELL 의 옵션 '" + o + "' 은 카드 줄 수를 확정할 수 없습니다");
        } else {   // TSHELL — 옵션은 셋뿐이다(165153-165157)
            if      (o == "BETA")      info.extraCards += 1;   // Card 2a (165185-165189)
            else if (o == "COMPOSITE") info.dataDependent = true;
            else unsupported("*ELEMENT_TSHELL 의 옵션 '" + o + "' 은 카드 줄 수를 확정할 수 없습니다");
        }
    }

    if (info.dataDependent) {
        // 매뉴얼이 주는 종료 규칙은 '칸 4 가 0 이거나 빈칸'(162317/162354/165336-165337) 뿐이고
        // 그 규칙이 깨지는 경우를 말하지 않는다. 틀린 덱을 조용히 내보내는 대신 거절한다.
        unsupported("COMPOSITE 계열은 적층점 수에 따라 카드 줄 수가 달라집니다 —"
                    " 요소를 지우거나 새로 만드는 op 는 이 덱을 다루지 않습니다");
    }
    return info;
}

std::string withoutShellConversion(const std::string& keywordLine) {
    std::string up = keywordLine;
    for (char& c : up) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
    for (const std::string o : {"_SHL4_TO_SHL8", "_SHL4TOSHL8"})
        if (const size_t p = up.find(o); p != std::string::npos) return keywordLine.substr(0, p) + keywordLine.substr(p + o.size());
    return keywordLine;
}

namespace {

int ecsInt(const std::vector<std::string>& f, size_t i) {
    if (i >= f.size() || f[i].empty()) return 0;
    const std::string& t = f[i];
    size_t p = (t[0] == '-' || t[0] == '+') ? 1u : 0u;
    if (p >= t.size()) return 0;
    for (size_t q = p; q < t.size(); ++q)
        if (!std::isdigit(static_cast<unsigned char>(t[q]))) return 0;
    try { return std::stoi(t); } catch (...) { return 0; }
}

// Card 1 의 칸 3-10 에 절점이 들어 있는가 — 구 포맷(164121-164158) 한 줄 카드의 표시다.
bool ecsLegacyOneLine(const std::vector<std::string>& f) {
    if (f.size() < 3) return false;
    for (size_t q = 2; q < f.size() && q < 10; ++q)
        if (ecsInt(f, q) > 0) return true;
    return false;
}

// 「EID PID」 뿐인 줄인가 — 앞의 두 칸이 양의 정수이고 뒤는 비었거나 0 이다. limit 이 있으면 PID 가 그 열 안에서 끝나야 한다(ORTHO 의 A · D 줄을 가른다)
bool ecsIdsOnly(const std::string& line, int fw, size_t limit, int& pid) {
    if (cards::commaCard(line)) {
        const auto f = deckscan::cardFields(line, fw);
        pid = ecsInt(f, 1);
        return ecsInt(f, 0) > 0 && pid > 0 &&
               std::all_of(f.begin() + 2, f.end(), [](const std::string& t) { return t.find_first_not_of('0') == std::string::npos; });
    }
    size_t e = 0;
    for (int k = 0; k < 2; ++k) {
        const size_t a = line.find_first_not_of(" \t", e);
        if (a == std::string::npos) return false;
        e = std::min(line.find_first_of(" \t\r$", a), line.size());
        const auto r = std::from_chars(line.data() + a, line.data() + e, pid);
        if (r.ec != std::errc() || r.ptr != line.data() + e || pid <= 0) return false;
    }
    const size_t rest = line.find_first_not_of(" \t\r0", e);
    return (rest == std::string::npos || line[rest] == '$') && (limit == 0 || e <= limit);
}

// 절점 줄의 찬 칸 수 — 앞에서부터 이어진 양의 정수. 그 뒤에 빈 칸 · 0 말고 다른 것이 있거나 열 칸을 넘으면 -1
int ecsFilled(const std::string& line, int fw) {
    const auto f = deckscan::cardFields(line, fw);
    size_t n = 0;
    while (n < f.size() && ecsInt(f, n) > 0) ++n;
    for (size_t q = n; q < f.size(); ++q)
        if (f[q].find_first_not_of('0') != std::string::npos) return -1;
    return n <= 10 ? static_cast<int>(n) : -1;
}

}  // namespace

void SolidCardNodeCounter::keyword(const std::string& line, int deckFw) {
    close();
    const ElementKeywordInfo info = parseElementKeyword(line);
    on_ = info.family == ElemFamily::SOLID && info.supported && info.optionNodes == 0 && !info.conversion;
    fw_ = keywordFieldWidth(line, deckFw);
    extra_ = info.extraCards;
}

void SolidCardNodeCounter::data(const std::string& line) {
    if (!on_) return;
    int pid = 0;
    if (ecsIdsOnly(line, fw_, extra_ > 0 ? static_cast<size_t>(2 * fw_) : 0, pid)) {
        close();
        pid_ = pid;
        return;
    }
    if (pid_ == 0 || used_ > 10) return;                 // 한 줄 꼴(EID PID N1 … N8) · 64 절점의 일곱 줄 + 덧카드 셋보다 긴 카드(세지 않는다)
    if (used_ == rows_.size()) rows_.emplace_back();
    rows_[used_++] = line;
}

void SolidCardNodeCounter::close() {
    const size_t rows = used_ > static_cast<size_t>(extra_) ? used_ - static_cast<size_t>(extra_) : 0;
    const int pid = pid_;
    used_ = 0;
    pid_ = 0;
    if (pid == 0 || rows == 0) return;
    int& have = nodes_[pid];
    if (have < 0) return;
    if (rows == 1) { have = -1; return; }
    const int full = 10 * static_cast<int>(rows - 1), last = ecsFilled(rows_[rows - 1], fw_);
    if (last < 0 || full + last == have) return;
    for (size_t k = 0; k + 1 < rows; ++k) if (ecsFilled(rows_[k], fw_) != 10) return;   // 칸이 모자란 카드는 아무 말도 하지 않는다
    for (int ef = 23; ef <= 29; ++ef)
        if (solidNodesFromElform(ef) == full + last) { have = have == 0 ? full + last : -1; return; }
}

std::map<int, int> SolidCardNodeCounter::counts() const {
    SolidCardNodeCounter done = *this;
    done.close();
    std::map<int, int> out;
    for (const auto& [pid, n] : done.nodes_) if (n > 0) out[pid] = n;
    return out;
}

ElementCardSpan elementCardSpan(const ElementKeywordInfo& info,
                                const std::vector<std::string>& f,
                                int pidNodeCount) {
    ElementCardSpan s;
    if (info.family == ElemFamily::SOLID) {
        int nodes = info.optionNodes;
        if (nodes == 0 && !info.conversion) nodes = pidNodeCount;   // 변환 옵션 카드는 원래 절점 그대로다(ELFORM 이 말하는 수가 아니다)
        if (nodes >= 11) {
            s.lines = solidCardLines(nodes, info.extraCards);   // Card 1 + 노드 카드 + 추가
            s.nodeFirst = 1;
            s.nodeLines = s.lines - 1 - info.extraCards;
            s.nodeFieldSkip = 0;
        } else if (nodes == 0 && ecsLegacyOneLine(f)) {
            s.lines = 1 + info.extraCards;                      // 구 포맷 — 절점이 Card 1 에 있다
            s.nodeFirst = 0;
            s.nodeLines = 1;
            s.nodeFieldSkip = 2;
        } else {
            s.lines = 2 + info.extraCards;                      // Card 1(EID·PID) + Card 2(절점)
            s.nodeFirst = 1;
            s.nodeLines = 1;
            s.nodeFieldSkip = 0;
        }
    } else if (info.family == ElemFamily::SHELL) {
        // 절점은 Card 1 에만 있다(EID,PID,N1..N4 와 중간절점 N5..N8). Card 2·3 은 두께다.
        s.lines = 1;
        if (info.thicknessCard) {
            s.lines += 1;
            bool midside = false;
            for (size_t q = 6; q < f.size() && q < 10; ++q)
                if (ecsInt(f, q) > 0) midside = true;
            if (midside) s.lines += 1;
        }
        s.lines += info.extraCards;
        s.nodeFirst = 0;
        s.nodeLines = 1;
        s.nodeFieldSkip = 2;
    } else {
        s.lines = 1 + info.extraCards;   // TSHELL — Card 1 은 언제나 N1..N8 한 줄(165174-165184)
        s.nodeFirst = 0;
        s.nodeLines = 1;
        s.nodeFieldSkip = 2;
    }
    if (s.nodeLines < 1) s.nodeLines = 1;
    return s;
}

// ── 보·질량·이산 족 (헤더의 인용 참조) ───────────────────────────────────────
//
// ★여기서 `supported=false` 를 내는 것은 "읽을 수 없다" 가 아니라 **"추측하지 않는다"** 다.
//   부르는 쪽(`cleanup-nodes`·`extract-parts`)은 그때 보수적으로 남기거나 거절한다.
AuxElementCard auxElementCard(const std::string& keywordLine) {
    AuxElementCard a;
    ElementKeywordInfo dummy;
    const std::string kw = normalizeKeyword(keywordLine, dummy);
    a.keyword = kw;
    if (kw.rfind("*ELEMENT_", 0) != 0) return a;
    // 격자 족은 `parseElementKeyword` 소관이다 — 두 판정기는 배타적이다.
    if (kw.rfind("*ELEMENT_SOLID", 0) == 0 || kw.rfind("*ELEMENT_SHELL", 0) == 0 ||
        kw.rfind("*ELEMENT_TSHELL", 0) == 0)
        return a;

    const char* base = nullptr;
    if      (kw.rfind("*ELEMENT_BEAM", 0) == 0)     { a.family = AuxFamily::BEAM;     base = "*ELEMENT_BEAM"; }
    else if (kw.rfind("*ELEMENT_DISCRETE", 0) == 0) { a.family = AuxFamily::DISCRETE; base = "*ELEMENT_DISCRETE"; }
    else if (kw.rfind("*ELEMENT_MASS", 0) == 0)     { a.family = AuxFamily::MASS;     base = "*ELEMENT_MASS"; }
    else if (kw.rfind("*ELEMENT_SEATBELT", 0) == 0) { a.family = AuxFamily::SEATBELT; base = "*ELEMENT_SEATBELT"; }
    else if (kw.rfind("*ELEMENT_PLOTEL", 0) == 0)   { a.family = AuxFamily::PLOTEL;   base = "*ELEMENT_PLOTEL"; }
    else return a;                                  // 그 밖 변형은 이 축도 모른다

    const auto opts = splitOptions(kw, base);
    auto unsupported = [&](const std::string& why) {
        a.supported = false;
        if (a.reason.empty()) a.reason = why;
    };
    a.supported = true;

    switch (a.family) {
        case AuxFamily::BEAM:
            // Card 1 = EID PID N1 N2 N3 RT1 RR1 RT2 RR2 LOCAL — 절점은 셋**만**이다.
            a.nodeSkip = 2; a.nodeCount = 3;
            for (const auto& o : opts) {
                if (o == "TITLE") continue;
                if (o == "PULLEY" || o == "SOURCE") {
                    // 보 요소가 아니라 **다른 키워드**다 — 8칸 표(I10)이고 PID 칸이 없다(156795 PUID BID1 BID2 PNID FD FS LMIN DC ·
                    // 156905 BSID BSNID BSEID NELE …). 칸 1(BID1 · BSNID)을 PID 로 읽지 않는다 — 보 요소 번호 칸만 적는다
                    a.hasPart = false;
                    a.partField = -1;
                    a.nodeCount = 0;
                    a.elemRefFields = (o == "PULLEY") ? std::vector<int>{1, 2} : std::vector<int>{2};
                    unsupported("*ELEMENT_BEAM_" + o + " 은 별개 키워드이고 PID 칸이 없습니다");
                    break;
                }
                if (o == "THICKNESS" || o == "SCALAR" || o == "SCALR" || o == "SECTION" ||
                    o == "PID" || o == "OFFSET" || o == "ORIENTATION" || o == "WARPAGE" ||
                    o == "ELBOW")
                    a.lines += 1;                   // 옵션마다 카드 한 장
                else
                    unsupported("*ELEMENT_BEAM 의 옵션 '" + o + "' 은 카드 줄 수를 확정할 수 없습니다");
            }
            // 옵션 카드는 설명서 차례(Card 2 … 10)로 온다 — `_ELBOW` 의 Card 10(MN · 가운데 절점)은 늘 마지막 줄, `_WARPAGE` 의
            // Card 9(SN1 · SN2 — 스칼라 절점)는 그 앞(ELBOW 가 없으면 마지막) 줄이다
            if (a.supported && a.hasPart) {
                const bool elbow = std::find(opts.begin(), opts.end(), "ELBOW") != opts.end();
                const bool warp = std::find(opts.begin(), opts.end(), "WARPAGE") != opts.end();
                if (warp) a.optNodes.push_back({a.lines - 1 - (elbow ? 1 : 0), {0, 1}});
                if (elbow) a.optNodes.push_back({a.lines - 1, {0}});
            }
            break;
        case AuxFamily::DISCRETE:
            // Card 1 = EID PID N1 N2 VID S PF OFFSET
            a.nodeSkip = 2; a.nodeCount = 2;
            for (const auto& o : opts) {
                if (o == "TITLE") continue;
                if (o == "LCO") a.lines += 1;       // "If the LCO option is active, a second card is read"
                else unsupported("*ELEMENT_DISCRETE 의 옵션 '" + o + "' 은 카드 줄 수를 확정할 수 없습니다");
            }
            break;
        case AuxFamily::MASS: {
            // Card 1 = EID(I8) ID(I8) MASS(E16) PID(I8) (159866-159930). ⚠ PID 는 칸 차례 **3** 이다(칸 1 이 아니다) —
            // MASS 가 넓은 칸이라 8칸으로 자르면 33-40열(칸 4)이다. 그 차례는 `auxCardReadings` 가 자른다.
            a.nodeSkip = 1; a.nodeCount = 1;
            a.partField = 3;
            a.wideFields = {2};
            a.card1Fields = 4;
            const bool part = std::find(opts.begin(), opts.end(), "PART") != opts.end();
            if (part) {
                // `_PART(_SET)` — 파트(세트)에 질량을 얹는 카드다. Card 1 = ID(I8) ADDMASS(F16) FINMASS(F16) LCID(I8) MWD(I8)
                // (160135-160207) — 칸 0 이 PID(`_SET` 이면 파트 세트 ID)이고 요소 번호 · 절점 칸이 없다
                a.nodeSkip = -1; a.nodeCount = 0;
                a.partField = 0;
                a.wideFields = {1, 2};
                a.card1Fields = 5;
                a.hasEid = false;
            }
            for (const auto& o : opts) {
                if (o == "TITLE") continue;
                if (part && o == "PART") continue;
                if (part && o == "SET") { a.partIsSet = true; continue; }
                // `_NODE_SET` 은 칸 1 이 **절점 세트 ID** 다 — 절점으로 읽으면 엉뚱한 절점을
                // 지키고 세트 멤버는 놓친다. 추측하지 않는다.
                if (o == "NODE" || o == "SET")
                    unsupported("*ELEMENT_MASS_NODE_SET 은 칸 1 이 절점이 아니라 **절점 세트 ID** 입니다");
                else
                    unsupported("*ELEMENT_MASS 의 옵션 '" + o + "' 은 칸 뜻을 확정할 수 없습니다");
            }
            break;
        }
        case AuxFamily::SEATBELT:
            // Card 1 = EID PID N1 N2 SBRID(I8 다섯) SLEN(F16) N3 N4(I8) (160311-160353) — 절점이 **두 구간**이다(칸 차례 2·3 · 6·7).
            // SLEN 이 넓은 칸이라 N3 · N4 는 57-64 · 65-72열이다(8칸으로 자르면 칸 7·8). 그 차례는 `auxCardReadings` 가 자른다.
            a.nodeSkip = 2; a.nodeCount = 2;
            a.nodeSkip2 = 6; a.nodeCount2 = 2;
            a.wideFields = {5};
            a.card1Fields = 8;
            for (const auto& o : opts) {
                if (o == "TITLE") continue;
                // `_ACCELEROMETER`·`_PRETENSIONER`·`_RETRACTOR`·`_SENSOR`·`_SLIPRING` 은 변형이 아니라 **다른 키워드**다 —
                // 10칸 폭 표이고 PID 칸이 없다(160482 · 160602 · 160931 · 161342 · 161725). 칸 자리를 짐작하지 않는다.
                a.hasPart = false;
                a.partField = -1;
                a.nodeCount = 0; a.nodeSkip2 = -1; a.nodeCount2 = 0;
                a.wideFields.clear();
                a.card1Fields = 0;
                unsupported("*ELEMENT_SEATBELT_" + o + " 은 별개 키워드이고 칸 배치가 다릅니다");
            }
            break;
        case AuxFamily::PLOTEL:
            // Card 1 = EID N1 N2 — **PID 칸이 없다**.
            a.nodeSkip = 1; a.nodeCount = 2;
            a.hasPart = false;
            a.partField = -1;
            for (const auto& o : opts) {
                if (o == "TITLE") continue;
                unsupported("*ELEMENT_PLOTEL 의 옵션 '" + o + "' 은 확정할 수 없습니다");
            }
            break;
        default:
            break;
    }
    return a;
}

namespace {

// 정수 칸 글자 — 부호와 숫자뿐(자리 수는 보지 않는다 · i10 의 열 자리 번호도 꼴로는 정수다)
bool isIntText(const std::string& s) {
    size_t i = (!s.empty() && (s[0] == '+' || s[0] == '-')) ? 1 : 0;
    if (i >= s.size()) return false;
    for (; i < s.size(); ++i)
        if (!std::isdigit(static_cast<unsigned char>(s[i]))) return false;
    return true;
}

bool hasInnerBlank(const std::string& s) { return s.find_first_of(" \t") != std::string::npos; }

// 소비자가 쓰는 칸(EID · PID · 절점 칸 — 카드 안) — 이 칸만 깨끗하면 manual 이 깨끗하다(헤더 「읽기들」)
bool usedFieldsClean(const AuxElementCard& a, const std::vector<std::string>& f) {
    auto bad = [&](int k) { return k >= 0 && static_cast<size_t>(k) < f.size() && hasInnerBlank(f[static_cast<size_t>(k)]); };
    if (a.hasEid && bad(0)) return false;
    if (a.hasPart && bad(a.partField)) return false;
    for (int q = 0; a.nodeSkip >= 0 && q < a.nodeCount; ++q)
        if (bad(a.nodeSkip + q)) return false;
    for (int q = 0; a.nodeSkip2 >= 0 && q < a.nodeCount2; ++q)
        if (bad(a.nodeSkip2 + q)) return false;
    return true;
}

// 설명서 카드 폭 — Card 1 칸 폭의 합(넓은 칸은 실수 폭 — 안전띠 72 · 질량 40열, i10 86 · 46열). LS-DYNA 는 그 뒤 글자를 읽지 않는다
size_t manualCardWidth(const AuxElementCard& a, int fw) {
    size_t w = 0;
    for (int k = 0; k < a.card1Fields; ++k) {
        const bool wide = std::find(a.wideFields.begin(), a.wideFields.end(), k) != a.wideFields.end();
        w += static_cast<size_t>(wide ? realFieldWidth(fw) : fw);
    }
    return w;
}

// 다른 읽기(정수 폭) 가 「그 줄을 그렇게 썼을 수 있는」 읽기인가 — 헤더의 규칙 (a)-(d). `manualDoubtful` 이면(설명서 칸 하나에 빈칸이
// 낀다 — 설명서 꼴로 쓴 줄이 아닐 수 있다) (c) 는 보지 않는다(정수 폭으로 쓴 N3 만 있는 줄도 그 N3 을 지킨다). `cardEnd` 는 설명서 카드
// 폭(`manualWidth`) 안 글자의 끝 — 그 뒤 꼬리 글은 설명서 꼴의 증거가 아니다(LS-DYNA 가 읽지 않는다 · 2026-11-08 「지키는 쪽은 잃지 않는다」)
bool altReadingValid(const AuxElementCard& a, const std::vector<std::string>& f, size_t cardEnd, size_t manualWidth, int fw,
                     bool manualDoubtful) {
    if (a.card1Fields <= 0 || fw <= 0) return false;
    const size_t n = static_cast<size_t>(a.card1Fields);
    if (cardEnd > n * static_cast<size_t>(fw)) return false;                            // (b)
    for (size_t k = n; k < f.size(); ++k)
        if (k * static_cast<size_t>(fw) < manualWidth && !f[k].empty()) return false;   // 설명서 카드 안 · 정수 폭 카드 밖에 글자
    // (a) — 그 읽기가 쓰는 칸(EID · PID · 절점)이 깨끗한 정수(또는 빈 칸)다. 쓰지 않는 칸(SBRID · SLEN · MASS)의 글자는 보지 않는다 —
    //   정수 폭으로 쓴 줄의 SLEN 「- 1.5」 · 「1.0 E-3」 · SBRID 「1 2」 가 그 읽기를 버려 safe 가 진짜 N3 을 지웠다(2026-11-08 「지키는
    //   쪽은 잃지 않는다」). 설명서 꼴 줄은 쓰는 칸이 거른다 — 설명서 SLEN 의 뒤 절반이 정수 폭 N3 자리라 실수(「0.0」 · 「1.5」)면 여기서,
    //   정수꼴(「10」)이면 (b) · (c) 가 막는다
    auto usedBad = [&](int k) {
        if (k < 0 || static_cast<size_t>(k) >= f.size()) return false;
        const std::string& t = f[static_cast<size_t>(k)];
        return !t.empty() && (hasInnerBlank(t) || !isIntText(t));
    };
    if (a.hasEid && usedBad(0)) return false;
    if (a.hasPart && usedBad(a.partField)) return false;
    for (int q = 0; a.nodeSkip >= 0 && q < a.nodeCount; ++q)
        if (usedBad(a.nodeSkip + q)) return false;
    for (int q = 0; a.nodeSkip2 >= 0 && q < a.nodeCount2; ++q)
        if (usedBad(a.nodeSkip2 + q)) return false;
    if (!manualDoubtful && a.family == AuxFamily::SEATBELT && a.nodeSkip2 >= 0 && a.nodeCount2 == 2) {     // (c)
        const int n3 = deckscan::fieldInt(f, static_cast<size_t>(a.nodeSkip2));
        const int n4 = deckscan::fieldInt(f, static_cast<size_t>(a.nodeSkip2 + 1));
        if ((n3 > 0) != (n4 > 0)) return false;
    }
    if (a.family == AuxFamily::MASS && a.hasEid && (f.size() <= 2 || f[2].empty())) return false;   // (d)
    return true;
}

// manual 과 든 다른 읽기 — 차례대로(manual 먼저)
std::vector<const std::vector<std::string>*> usedReadings(const AuxCardReadings& r) {
    std::vector<const std::vector<std::string>*> out{&r.manual.f};
    if (r.plainAlt) out.push_back(&r.plain.f);
    return out;
}

}  // namespace

AuxCardReadings auxCardReadings(const AuxElementCard& a, const std::string& line, int fw) {
    AuxCardReadings r;
    std::string body = line;
    while (!body.empty() && (body.back() == '\r' || body.back() == '\n')) body.pop_back();
    // 줄의 끝 — 꼬리 `$…` 주석과 꼬리 공백을 뺀다(주석이 칸을 더럽히거나 줄을 카드 폭 밖으로 늘리지 않게 · 재검토 결정 (b))
    const size_t cmt = body.find('$');
    r.commentAt = cmt;
    if (cmt != std::string::npos) body.erase(cmt);
    while (!body.empty() && (body.back() == ' ' || body.back() == '\t')) body.pop_back();
    r.contentLen = body.size();
    if (cards::commaCard(body)) {               // 자유형식 — 콤마 토큰이 곧 칸 차례 · 열 자리 없음
        r.comma = true;
        r.manual.f = deckscan::cardFields(body, fw);
        r.manualClean = std::none_of(r.manual.f.begin(), r.manual.f.end(), hasInnerBlank);
        r.plain = r.manual;
        return r;
    }
    // 고정폭 — 열로 자른다(LS-DYNA 가 읽는 칸 — 카드 폭 뒤 글자는 읽지 않는다). 칸 안에 공백이 끼어도 자르기는 그대로 둔다
    const size_t rw = static_cast<size_t>(realFieldWidth(fw));
    auto cut = [&](bool wideAware, AuxCardCut& t) {
        for (size_t pos = 0, q = 0; pos < body.size(); ++q) {
            const bool wide = wideAware &&
                              std::find(a.wideFields.begin(), a.wideFields.end(), static_cast<int>(q)) != a.wideFields.end();
            const size_t w = wide ? rw : static_cast<size_t>(fw);
            t.f.push_back(deckscan::trim(body.substr(pos, w)));
            t.col.push_back(pos);
            t.width.push_back(w);
            pos += w;
        }
    };
    cut(true, r.manual);
    // 깨끗함은 소비자가 쓰는 칸만 — 카드 폭 뒤 글자(「belt left 1」) · 쓰지 않는 칸의 빈칸(SLEN 「- 1.5」 · MASS 「1.0 E-03」)은
    // manual 을 흐리지 않는다(예전엔 줄 전체를 보아 공백 토큰이 manual 을 갈음했다 — 절점 103 · 질량을 버렸다, 2026-11-08)
    r.manualClean = usedFieldsClean(a, r.manual.f);
    if (a.wideFields.empty()) {
        r.plain = r.manual;
        return r;
    }
    cut(false, r.plain);
    // 다른 읽기 — 정수 폭이 규칙 (a)-(d)를 지킬 때만 든다. 넓은 칸이 없는 족은 plain 이 manual 이라 다른 읽기가 없다
    // 설명서 꼴이 아닐 수 있다 — 넓은 칸(SLEN · MASS)에 빈칸이 끼었다(정수 폭 두 칸 — 「0.5」 와 N3 — 이 그 자리에 함께 든다). 두 읽기가
    // 같은 열인 칸(SBRID 「1 2」)의 빈칸은 쓴 꼴을 말하지 않는다 — 그 빈칸으로 (c) 를 끄면 설명서 꼴 두 절점 띠의 정수꼴 SLEN 이 유령 N3 이
    // 됐다(2026-11-08 퍼즈 — (a) 가 쓰는 칸만 보게 된 뒤)
    bool doubtful = false;
    for (int k : a.wideFields)
        if (k >= 0 && static_cast<size_t>(k) < r.manual.f.size()) doubtful = doubtful || hasInnerBlank(r.manual.f[static_cast<size_t>(k)]);
    // (b) 는 설명서 카드 폭 안의 글자만 본다 — 정수 폭으로 쓴 줄 뒤 꼬리 글(「        belt left 1」 · 「mass on lid」)이 그 읽기를 버려
    // safe 가 진짜 N3 을 지우고(rc 0) 고른 PID 의 질량을 버렸다(2026-11-08 — 규칙 (e) 를 뺀 같은 원칙)
    const size_t mw = manualCardWidth(a, fw);
    size_t cardEnd = std::min(body.size(), mw);
    while (cardEnd > 0 && (body[cardEnd - 1] == ' ' || body[cardEnd - 1] == '\t')) --cardEnd;
    r.plainAlt = altReadingValid(a, r.plain.f, cardEnd, mw, fw, doubtful);
    return r;
}

const std::vector<std::string>& auxPrimaryFields(const AuxCardReadings& r) { return r.manual.f; }

std::vector<int> auxLineInts(const AuxCardReadings& r, const std::string& line) {
    std::string body = line;
    const size_t cm = body.find('$');
    if (cm != std::string::npos) body.erase(cm);
    std::vector<int> out;
    deckscan::harvestInts(body, out);
    auto inFields = [&](const std::vector<std::string>& f) {
        for (const auto& s : f) {
            std::istringstream is(s);
            std::string t;
            while (is >> t) {
                int v = 0;
                if (!deckscan::looksReal(t) && deckscan::toInt(t, v) && v > 0) out.push_back(v);
            }
        }
    };
    inFields(r.manual.f);
    inFields(r.plain.f);
    deckscan::sortUnique(out);
    return out;
}

std::vector<int> auxNodesOf(const AuxElementCard& a, const std::vector<std::string>& f) {
    std::vector<int> out;
    auto take = [&](int from, int cnt) {
        for (int q = 0; from >= 0 && q < cnt; ++q) {
            const int v = deckscan::fieldInt(f, static_cast<size_t>(from + q));
            if (v > 0) out.push_back(v);
        }
    };
    take(a.nodeSkip, a.nodeCount);
    take(a.nodeSkip2, a.nodeCount2);
    return out;
}

std::vector<int> auxNodesUnion(const AuxElementCard& a, const AuxCardReadings& r) {
    std::vector<int> out;
    for (const auto* f : usedReadings(r))
        for (int v : auxNodesOf(a, *f)) out.push_back(v);
    std::sort(out.begin(), out.end());
    out.erase(std::unique(out.begin(), out.end()), out.end());
    return out;
}

std::vector<int> auxNodesAlt(const AuxElementCard& a, const AuxCardReadings& r, const std::vector<std::string>& base) {
    std::vector<int> b = auxNodesOf(a, base);
    std::sort(b.begin(), b.end());
    std::vector<int> out;
    for (int v : auxNodesUnion(a, r))
        if (!std::binary_search(b.begin(), b.end(), v)) out.push_back(v);
    return out;
}

std::vector<int> auxNodesDisputed(const AuxElementCard& a, const AuxCardReadings& r) {
    return auxNodesAlt(a, r, r.manual.f);
}

std::vector<int> auxNodesSure(const AuxElementCard& a, const AuxCardReadings& r) {
    // 칸으로 읽지 못한 줄은 확실한 절점이 없다 — 열 자리의 값은 공백으로 가른 번호의 조각일 수 있다(「21634837」 의 「634837」). 다 한 읽기만
    // 말하는 절점으로 친다(덱에 있으면 남기고 · 되읽기는 입력에 있던 것만 잰다). 예전엔 그 조각을 쓰는 절점으로 세어 되읽기가 「미정의」 로
    // cleanup-nodes 를 rc 1 로 끝냈다(2026-11-08 여섯째 검토 퍼즈 fz_space — 표준 보 40 줄 가운데 10)
    if (auxLineUnreadable(r)) return {};
    auto sorted = [&](const std::vector<std::string>& f) {
        std::vector<int> v = auxNodesOf(a, f);
        std::sort(v.begin(), v.end());
        v.erase(std::unique(v.begin(), v.end()), v.end());
        return v;
    };
    const std::vector<int> m = sorted(r.manual.f);
    if (!r.plainAlt) return m;
    const std::vector<int> p = sorted(r.plain.f);
    std::vector<int> out;
    std::set_intersection(m.begin(), m.end(), p.begin(), p.end(), std::back_inserter(out));
    return out;
}

std::vector<int> auxNodesUnsure(const AuxElementCard& a, const AuxCardReadings& r) {
    const std::vector<int> s = auxNodesSure(a, r);
    std::vector<int> out;
    for (int v : auxNodesUnion(a, r))
        if (!std::binary_search(s.begin(), s.end(), v)) out.push_back(v);
    return out;
}

bool auxManualNodesPlaceable(const AuxElementCard& a, const AuxCardReadings& r) {
    if (r.comma || !r.manualClean) return false;   // manual 이 깨끗하지 않으면 LS-DYNA 가 읽는 칸 자체가 쓴 꼴과 다르다
    auto ok = [&](int from, int cnt) {
        for (int q = 0; from >= 0 && q < cnt; ++q) {
            const size_t k = static_cast<size_t>(from + q);
            if (k >= r.manual.f.size() || r.manual.f[k].empty()) continue;
            int v = 0;
            if (!cards::toInt(r.manual.f[k], v)) return false;
            if (v <= 0) continue;   // 번호가 아니다(0) — 바꿔 쓰지 않으니 주석과 겹쳐도 된다
            if (r.commentAt != std::string::npos && r.manual.col[k] + r.manual.width[k] > r.commentAt) return false;   // 주석과 겹친다
        }
        return true;
    };
    return ok(a.nodeSkip, a.nodeCount) && ok(a.nodeSkip2, a.nodeCount2);
}

int auxOptTableWidth(int fw) { return fw >= 20 ? 20 : 10; }

const std::vector<int>* auxOptNodeFields(const AuxElementCard& a, int cardLine) {
    if (cardLine <= 0) return nullptr;
    for (const auto& o : a.optNodes)
        if (o.line == cardLine) return &o.fields;
    return nullptr;
}

bool auxOptNodesPlaceable(const AuxElementCard& a, int cardLine, const std::string& line, int fw) {
    const std::vector<int>* fields = auxOptNodeFields(a, cardLine);
    if (!fields) return true;
    std::string body = line;
    while (!body.empty() && (body.back() == '\r' || body.back() == '\n')) body.pop_back();
    const size_t cmt = body.find('$');
    if (cmt != std::string::npos) body.erase(cmt);
    if (cards::commaCard(body)) return false;   // 콤마 자유형식 — 칸 자리가 없다
    const size_t w = static_cast<size_t>(auxOptTableWidth(fw));
    for (int q : *fields) {
        const size_t c0 = static_cast<size_t>(q) * w;
        std::string t = c0 < body.size() ? body.substr(c0, w) : std::string();
        const size_t b0 = t.find_first_not_of(" \t");
        if (b0 == std::string::npos) continue;
        t = t.substr(b0, t.find_last_not_of(" \t") - b0 + 1);
        int v = 0;
        if (t.find_first_of(" \t") != std::string::npos || !cards::toInt(t, v)) return false;   // 칸 안에 빈칸 · 정수가 아니다
        if (v <= 0) continue;
        if (cmt != std::string::npos && c0 + w > cmt) return false;   // `$` 주석이 그 칸 안에서 시작한다 — 새 번호가 주석 머리를 덮는다
    }
    return true;
}

AuxOptNodeReadings auxOptNodeReadings(const AuxElementCard& a, int cardLine, const std::string& line, int fw) {
    AuxOptNodeReadings r;
    const std::vector<int>* fields = auxOptNodeFields(a, cardLine);
    if (!fields) return r;
    std::string body = line;
    while (!body.empty() && (body.back() == '\r' || body.back() == '\n')) body.pop_back();
    const size_t cmt = body.find('$');
    if (cmt != std::string::npos) body.erase(cmt);
    const int w = auxOptTableWidth(fw);
    const bool comma = cards::commaCard(body);
    const auto fx = comma ? deckscan::cardFields(body, w) : cards::fieldsFixed(body, w);
    for (int q : *fields) {
        const size_t k = static_cast<size_t>(q);
        if (k >= fx.size() || fx[k].empty()) continue;
        int v = 0;
        if (!comma && (fx[k].find_first_of(" \t") != std::string::npos || !cards::toInt(fx[k], v))) { r.unreadable = true; continue; }
        if (comma && !cards::toInt(fx[k], v)) continue;
        if (v > 0) r.sure.push_back(v);
    }
    deckscan::sortUnique(r.sure);
    if (comma) return r;
    std::vector<int> alt;
    const auto tk = deckscan::cardFields(body, w);   // 칸이 어긋난 줄이면 공백 토큰 — 예전 읽기
    for (int q : *fields) {
        const int v = deckscan::fieldInt(tk, static_cast<size_t>(q));
        if (v > 0) alt.push_back(v);
    }
    if (r.unreadable) deckscan::harvestInts(body, alt);
    deckscan::sortUnique(alt);
    std::set_difference(alt.begin(), alt.end(), r.sure.begin(), r.sure.end(), std::back_inserter(r.alt));
    return r;
}

std::vector<int> auxOptNodesOf(const AuxElementCard& a, int cardLine, const std::string& line, int fw) {
    const AuxOptNodeReadings r = auxOptNodeReadings(a, cardLine, line, fw);
    std::vector<int> out = r.sure;
    out.insert(out.end(), r.alt.begin(), r.alt.end());
    deckscan::sortUnique(out);
    return out;
}

std::vector<int> auxPidsOf(const AuxElementCard& a, const AuxCardReadings& r) {
    std::vector<int> out;
    if (!a.hasPart || a.partField < 0) return out;
    const size_t pf = static_cast<size_t>(a.partField);
    for (const auto* f : usedReadings(r)) {   // primary 먼저 — 언제나 든다(예전엔 primary 가 plain 이면 건너뛰었다)
        const int v = deckscan::fieldInt(*f, pf);
        if (v > 0 && std::find(out.begin(), out.end(), v) == out.end()) out.push_back(v);
    }
    return out;
}

std::string gridReaderKeywordName(const std::string& keywordLine) {
    // 리더의 키워드 줄 규칙 그대로 — 0열이 `*` 이고 그다음이 글자인 줄만(`KFileReader::isKeywordLine`). 들여쓴 `*` 줄은 리더에게
    // 키워드가 아니라 앞 블록의 데이터다 — 여기서 너그러우면 그 블록을 「리더가 담았다」 고 보고 아무도 안 본다(11-07).
    if (keywordLine.size() < 2 || keywordLine[0] != '*' ||
        !std::isalpha(static_cast<unsigned char>(keywordLine[1]))) return "";
    std::string k;
    for (size_t i = 1; i < keywordLine.size(); ++i) {
        const unsigned char ch = static_cast<unsigned char>(keywordLine[i]);
        if (!std::isalnum(ch) && ch != '_' && ch != '-') break;
        k += static_cast<char>(std::toupper(ch));
    }
    // 이름 **끝**의 `-` 는 이름 글자가 아니라 표준 폭 접미사다(Vol_I 19342-19348 — 예는 `*NODE -`, 붙여 쓴 `*NODE-` 도 같이 받는다).
    // 가운데 `-`(`*MAT_BLATZ-KO_RUBBER`)는 이름이다. 폭은 `keywordFieldWidth` 가 같은 줄에서 읽는다 — 예전엔 `NODE-` 로 남아
    // 리더가 그 블록을 건너뛰었다(squeeze 는 rc 0 으로 아무것도 안 눌렀고 tetremesh 는 rc 0 으로 절점 없는 덱을 썼다 · 2026-11-21)
    while (!k.empty() && k.back() == '-') k.pop_back();
    return k;
}

namespace {

// COMPOSITE 를 (TITLE · 셸의 LONG 말고는) 다른 옵션과 쌓지 않은 키워드인가 — 리더가 층 카드 규칙(`compositePlyLine`)으로 읽는 꼴
bool compositeOnly(const ElementKeywordInfo& info) {
    if (!info.dataDependent || info.family == ElemFamily::SOLID || info.family == ElemFamily::NONE) return false;
    const char* base = info.family == ElemFamily::TSHELL ? "*ELEMENT_TSHELL" : "*ELEMENT_SHELL";
    bool comp = false;
    for (const auto& o : splitOptions(info.keyword, base)) {
        if (o == "COMPOSITE") comp = true;
        else if (o == "TITLE") continue;
        else if (o == "LONG" && info.family == ElemFamily::SHELL) continue;
        else return false;
    }
    return comp;
}

}  // namespace

bool gridVariantKeyword(const std::string& keywordLine) {
    const std::string k = gridReaderKeywordName(keywordLine);
    if (k.empty()) return false;
    const ElementKeywordInfo info = parseElementKeyword(keywordLine);
    if (info.family == ElemFamily::SOLID || info.family == ElemFamily::TSHELL) {
        if (compositeOnly(info)) return true;   // 두께 셸 COMPOSITE
        if (!info.supported) return false;
        const char* base = info.family == ElemFamily::SOLID ? "*ELEMENT_SOLID" : "*ELEMENT_TSHELL";
        for (const auto& o : splitOptions(info.keyword, base))
            if (o != "TITLE") return true;   // `_TITLE` 말고 옵션이 하나라도 있다
        return false;
    }
    if (info.family == ElemFamily::SHELL) return compositeOnly(info);
    return false;
}

bool gridReaderReadsKeyword(const std::string& keywordLine) {
    const std::string k = gridReaderKeywordName(keywordLine);
    if (k.empty()) return false;
    if (k == "ELEMENT_SOLID" || k == "ELEMENT_SOLID_TITLE" || k == "ELEMENT_TSHELL" || k == "ELEMENT_TSHELL_TITLE")
        return true;
    if (gridVariantKeyword(keywordLine)) return true;   // 옵션 변형(2026-12-04 · D17)
    // 셸 분기는 줄 수를 확정하는 변형(`_THICKNESS` · `_OFFSET` …)을 읽는다(`parseElementShellSection`)
    if (k.rfind("ELEMENT_SHELL", 0) == 0) return parseElementKeyword(keywordLine).supported;
    return false;
}

std::set<int> compositePlyMids(const std::vector<std::string>& lines, int deckWidth) {
    std::set<int> out;
    const int deckFw = deckWidth > 0 ? deckWidth : deckFieldWidth(lines);
    bool comp = false, lng = false, card1 = false;
    int fw = deckFw;
    for (const auto& l : lines) {
        if (deckscan::isKeywordLine(l)) {
            const ElementKeywordInfo info = parseElementKeyword(l);
            comp = info.dataDependent && gridVariantKeyword(l);
            lng = comp && info.keyword.find("_LONG") != std::string::npos;
            fw = keywordFieldWidth(l, deckFw);
            card1 = false;
            continue;
        }
        if (!comp || !deckscan::isDataLine(l)) continue;
        if (!card1 || !compositePlyLine(l, fw)) { card1 = true; continue; }   // Card 1
        for (const auto& ply : compositePlies(l, fw, lng))
            if (ply.mid > 0) out.insert(ply.mid);
    }
    return out;
}

std::vector<CompositePly> compositePlies(const std::string& plyLine, int intFw, bool longForm) {
    std::vector<CompositePly> out;
    const auto f = deckscan::cardFields(plyLine, intFw >= 20 ? 20 : 10);
    for (size_t q : {static_cast<size_t>(0), static_cast<size_t>(4)}) {
        if (longForm && q == 4) continue;
        CompositePly p;
        p.mid = deckscan::fieldInt(f, q);
        if (p.mid <= 0) {
            const std::string m = q < f.size() ? deckscan::trim(f[q]) : std::string();
            double v = 0;
            if (m.empty() || (cards::wholeReal(m, v) && v <= 0)) continue;   // 빈 칸 · 0 · -1
            p.mid = 0;
        }
        const std::string t = q + 1 < f.size() ? f[q + 1] : std::string();
        p.thick = 0.0;
        if (!t.empty() && !cards::wholeReal(t, p.thick)) p.thick = std::numeric_limits<double>::quiet_NaN();
        if (const std::string b = q + 2 < f.size() ? f[q + 2] : std::string(); !b.empty() && !cards::wholeReal(b, p.angle))
            p.angle = std::numeric_limits<double>::quiet_NaN();
        out.push_back(p);
    }
    return out;
}

bool compositePlyLine(const std::string& line, int intFw) {
    std::string body = line;
    while (!body.empty() && (body.back() == '\r' || body.back() == '\n')) body.pop_back();
    const size_t cm = body.find('$');   // 꼬리 주석은 칸이 아니다
    if (cm != std::string::npos) body.erase(cm);
    std::string f4;
    if (cards::commaCard(body)) {
        size_t a = 0;
        for (int k = 0; k < 3 && a != std::string::npos; ++k) {
            a = body.find(',', a);
            if (a != std::string::npos) ++a;
        }
        if (a == std::string::npos) return true;   // 넷째 토큰이 없다 — 비었다
        const size_t b = body.find(',', a);
        f4 = body.substr(a, b == std::string::npos ? std::string::npos : b - a);
    } else {
        const size_t w = intFw >= 20 ? 20u : 10u;   // 층 카드는 10 칸 표(long 이면 20 — Vol_I 19315-19316)
        if (body.size() <= 3 * w) return true;
        f4 = body.substr(3 * w, w);
    }
    const size_t a = f4.find_first_not_of(" \t");
    if (a == std::string::npos) return true;
    f4 = f4.substr(a, f4.find_last_not_of(" \t") - a + 1);
    if (double v = 0; cards::wholeReal(f4, v) && v == 0.0) return true;
    // 넷째 칸이 0 이 아니다 — 설명서대로면 다음 요소의 Card 1 이다. 다만 Card 1 꼴(정수 칸 폭으로 자른 EID · PID · N1-N4 가 모두 양의
    // 정수)이 아닌 줄은 층 카드로 읽는다 — 넷째 칸에 MID2 를 둔 덱(설명서 밖 · 「MID1 THICK1 B1 MID2 …」 를 칸마다 붙여 쓴 것)에서 층 줄을
    // EID = MID · PID = 두께인 요소로 읽어 진짜 요소를 덮었다(2026-12-04 · D17 시험 덱)
    // N4 가 0 이거나 (고정 칸에서) 빈 셸은 삼각형이다 — 그런 Card 1 을 앞 요소의 층 카드로 삼켜 요소를 잃었다(2026-12-26). 세 절점이 서로 다를 때만 그렇게 읽는다
    const std::vector<std::string> f = deckscan::cardFields(body, intFw);
    if (f.size() < (cards::commaCard(body) ? 6u : 5u)) return true;
    for (size_t q = 0; q < 5; ++q) {
        const std::string& t = f[q];
        if (t.empty() || t.find_first_not_of("0123456789+") != std::string::npos) return true;
        if (deckscan::fieldInt(f, q) <= 0) return true;
    }
    const std::string n4 = f.size() > 5 ? f[5] : std::string();
    if (n4.find_first_not_of("0123456789+") != std::string::npos || (n4.empty() && cards::commaCard(body))) return true;
    const int a1 = deckscan::fieldInt(f, 2), a2 = deckscan::fieldInt(f, 3), a3 = deckscan::fieldInt(f, 4);
    return deckscan::fieldInt(f, 5) <= 0 && (a1 == a2 || a2 == a3 || a1 == a3);
}

void forEachNonGridElementCard(const std::vector<std::string>& lines,
                               const std::function<void(const NonGridElementCard&)>& f) {
    const int deckFw = deckFieldWidth(lines);
    bool in = false;            // 격자 리더가 담지 않는 *ELEMENT_ 블록 안
    AuxElementCard aux;         // 격자 밖 족(보 · 질량 …) — 격자 변형이면 기본값(supported=false)
    ElementKeywordInfo grid;    // 리더가 안 읽는 격자 변형
    bool gridKnown = false;     // 그 변형의 카드 줄 수가 PID 에 달리지 않는다(헤더 참조)
    std::string kw;
    int fw = deckFw;
    int remaining = 0;          // 칸 자리를 아는 카드의 남은 줄
    // 격자 변형 카드는 절점이 여러 줄에 있어 카드가 끝날 때 넘긴다(카드가 모자라게 끝나도 넘긴다 — EID 를 잃지 않는다)
    NonGridElementCard pend;
    bool pending = false;
    ElementCardSpan span;
    int lineIdx = 0;
    auto flush = [&]() {
        if (pending) f(pend);
        pending = false;
    };
    for (size_t i = 0; i < lines.size(); ++i) {
        const std::string& l = lines[i];
        const size_t g = l.find_first_not_of(" \t");
        if (deckscan::isKeywordLine(l)) {   // 1열 규칙(리더와 같다) — 들여쓴 `*` 줄은 앞 블록의 데이터다
            flush();
            in = false;
            remaining = 0;
            const ElementKeywordInfo info = parseElementKeyword(l);
            if (info.keyword.rfind("*ELEMENT_", 0) != 0) continue;
            if (info.family != ElemFamily::NONE && gridReaderReadsKeyword(l)) continue;   // 리더가 메시에 담는다
            in = true;
            grid = info;
            aux = info.family == ElemFamily::NONE ? auxElementCard(l) : AuxElementCard();
            gridKnown = info.family != ElemFamily::NONE && info.supported &&
                        (info.family != ElemFamily::SOLID || info.optionNodes > 0);
            kw = info.keyword;
            fw = keywordFieldWidth(l, deckFw);
            continue;
        }
        if (!in) continue;
        if (g != std::string::npos && l[g] == '$') continue;
        if (g == std::string::npos && remaining == 0) continue;   // 카드 밖의 빈 줄
        if (gridKnown) {
            const auto fs = deckscan::cardFields(l, fw);
            if (remaining == 0) {
                flush();
                span = elementCardSpan(grid, fs, 0);   // 줄 수가 PID 에 달리지 않는 변형만 여기 온다
                remaining = span.lines;
                lineIdx = 0;
                pend = NonGridElementCard();
                pend.keyword = kw;
                pend.line = i;
                pend.known = true;
                pend.eid = deckscan::fieldInt(fs, 0);
                pend.pid = deckscan::fieldInt(fs, 1);
                if (pend.pid > 0) pend.pids = {pend.pid};
                pending = true;
            }
            if (lineIdx >= span.nodeFirst && lineIdx < span.nodeFirst + span.nodeLines) {
                const size_t from = lineIdx == span.nodeFirst ? static_cast<size_t>(span.nodeFieldSkip) : 0u;
                for (size_t q = from; q < fs.size(); ++q) {
                    const int v = deckscan::fieldInt(fs, q);
                    if (v > 0) pend.nodes.push_back(v);
                }
            }
            ++lineIdx;
            if (--remaining == 0) flush();
            continue;
        }
        NonGridElementCard c;
        c.keyword = kw;
        c.line = i;
        if (aux.supported) {
            if (!aux.hasEid) continue;   // 요소가 아니다(`*ELEMENT_MASS_PART(_SET)` — EID · 절점 칸이 없다 · PID 는 IdRefs 가 본다)
            if (remaining > 0 && pending && auxOptNodeFields(aux, lineIdx)) {   // 옵션 카드의 절점(보 `_WARPAGE` 의 SN · `_ELBOW` 의 MN)
                for (int v : auxOptNodesOf(aux, lineIdx, l, fw)) pend.nodes.push_back(v);
                std::sort(pend.nodes.begin(), pend.nodes.end());
                pend.nodes.erase(std::unique(pend.nodes.begin(), pend.nodes.end()), pend.nodes.end());
            }
            if (remaining == 0) {
                remaining = aux.lines;
                lineIdx = 0;
                // 절점은 읽기 전부의 합집합 · PID 는 후보 전부(헤더 「읽기들」 — 이월 적용의 나눠 쓴 절점 · aux_in_part 가 본다)
                const AuxCardReadings rd = auxCardReadings(aux, l, fw);
                const auto& fs = auxPrimaryFields(rd);
                c.known = true;
                c.eid = deckscan::fieldInt(fs, 0);
                c.pid = (aux.hasPart && aux.partField >= 0) ? deckscan::fieldInt(fs, static_cast<size_t>(aux.partField)) : 0;
                c.pids = auxPidsOf(aux, rd);
                c.nodes = auxNodesUnion(aux, rd);
                // 칸으로 읽지 못한 줄(쓰는 칸에 빈칸 — 공백으로 가른 줄)은 칸으로 EID · PID · 절점을 모른다 — 그 줄의 정수 전부를 절점 · PID
                // 후보로 넘치게 센다(이월 적용의 나눠 쓴 절점 · aux_in_part) · 바닥은 그 최대까지(`nonGridElementMaxId`). 예전엔 그 칸이 비어
                // 이월 적용이 지운 절점을 무는 띠를 rc 0 으로 냈고 바닥이 그 EID 를 몰랐다(2026-11-08 여섯째 검토 S1)
                if (auxLineUnreadable(rd)) {
                    c.unreadable = true;
                    c.ints = auxLineInts(rd, l);
                    c.nodes.insert(c.nodes.end(), c.ints.begin(), c.ints.end());
                    deckscan::sortUnique(c.nodes);
                    if (aux.hasPart)   // PID 칸이 없는 족(플롯)은 PID 후보가 없다
                        for (int v : c.ints)
                            if (std::find(c.pids.begin(), c.pids.end(), v) == c.pids.end()) c.pids.push_back(v);
                }
                if (!aux.optNodes.empty()) { pend = c; pending = true; }   // 옵션 카드의 절점까지 읽고 넘긴다
                else f(c);
            }
            ++lineIdx;
            if (--remaining == 0) flush();
            continue;
        }
        if (g == std::string::npos) continue;
        c.eid = deckscan::fieldInt(deckscan::cardFields(l, fw), 0);   // 넘치게 센다 — 바닥은 높아질 뿐이다
        f(c);
    }
    flush();
}

int nonGridElementMaxId(const std::vector<std::string>& lines) {
    int m = 0;
    forEachNonGridElementCard(lines, [&](const NonGridElementCard& c) {
        m = std::max(m, c.eid);
        for (int v : c.ints) m = std::max(m, v);   // 칸으로 읽지 못한 줄 — EID 를 모르니 그 줄의 정수 최대까지(바닥은 높아질 뿐이다)
    });
    return m;
}

int nonGridElementMaxPid(const std::vector<std::string>& lines) {
    int m = 0;
    forEachNonGridElementCard(lines, [&](const NonGridElementCard& c) {
        if (c.known && !c.unreadable) m = std::max(m, c.pid);
    });
    return m;
}

bool isScalarNodeKeyword(const std::string& kw) { return kw == "*NODE_SCALAR" || kw == "*NODE_SCALAR_VALUE"; }

int sectionSetRows(const std::string& base, const std::string& card1, int w) {
    if (base != "*SECTION_SOLID" && base != "*SECTION_SHELL" && base != "*SECTION_TSHELL") return -1;
    // 쉼표 Card 1 은 칸으로 읽는다(2026-12-26 — 예전엔 모른다고 해 쌓인 둘째 묶음부터 읽지 못했다)
    const std::vector<std::string> cells = cards::commaCard(card1) ? deckscan::cardFields(card1, w) : std::vector<std::string>();
    auto at = [&](size_t k, long long& v) {
        const size_t from = k * static_cast<size_t>(w);
        const std::string f = !cells.empty() ? (k < cells.size() ? cells[k] : "") : card1.size() > from ? card1.substr(from, static_cast<size_t>(w)) : "";
        return carryover::integralField(f, v);              // 빈 칸은 0
    };
    long long elform = 0, nip = 0, icomp = 0;
    if (!at(1, elform)) return -1;
    if (base != "*SECTION_TSHELL" && elform >= 101 && elform <= 105) return -1;   // 사용자 정의 요소 — 딸린 카드 수를 그 카드의 값이 정한다
    if (base == "*SECTION_SOLID") return 1;
    if (!at(3, nip) || !at(6, icomp) || (icomp != 0 && icomp != 1)) return -1;
    const long long angles = icomp == 1 ? ((nip > 0 ? nip : 2) + 7) / 8 : 0;
    if (angles > 1000000) return -1;
    return (base == "*SECTION_SHELL" ? 2 : 1) + static_cast<int>(angles);
}

NodeRows nodeRows(const std::string& kw) {
    if (kw == "*NODE" || kw == "*NODE_MERGE") return NodeRows::Define;
    if (isScalarNodeKeyword(kw) || kw == "*NODE_RIGID_SURFACE" || kw == "*NODE_THICKNESS" || kw == "*NODE_REFERENCE") return NodeRows::ById;
    return NodeRows::Other;
}

int scalarNodeMaxIdFile(const std::string& path) {
    std::ifstream in(path);
    if (!in.is_open()) return 0;
    yamlSkipBOM(in);   // 맨 앞 BOM 은 건너뛴다 — 안 떼면 `*KEYWORD I10=Y` 줄을 못 알아봐 스칼라 절점 번호를 8칸으로 읽었다
    // 덱 폭은 첫 `*KEYWORD` 카드가 정한다(`deckFieldWidth` 와 같다) — 흘려 읽으니 그 줄에서 정한다
    int deckFw = 8, fw = 8, m = 0;
    bool kwSeen = false, inScalar = false;
    std::string l;
    while (std::getline(in, l)) {
        if (!l.empty() && l.back() == '\r') l.pop_back();
        const size_t g = l.find_first_not_of(" \t");
        if (g == std::string::npos) continue;
        if (deckscan::isKeywordLine(l)) {   // 1열 규칙(리더와 같다)
            const std::string kw = deckscan::kwBare(deckscan::keywordToken(l));
            if (!kwSeen && isKeywordCardName(kw)) {
                const int w = keywordCardDeckWidth(l);
                deckFw = w > 0 ? w : 8;
                kwSeen = true;
            }
            inScalar = isScalarNodeKeyword(kw);
            fw = keywordFieldWidth(l, deckFw);
            continue;
        }
        if (!inScalar || l[g] == '$') continue;
        std::string body = l;
        const size_t cmt = body.find('$');
        if (cmt != std::string::npos) body.erase(cmt);
        m = std::max(m, deckscan::fieldInt(deckscan::cardFields(body, fw), 0));
    }
    return m;
}

int scalarNodeMaxId(const std::vector<std::string>& lines) {
    const int deckFw = deckFieldWidth(lines);
    int fw = deckFw, m = 0;
    bool in = false;
    for (const auto& l : lines) {
        const size_t g = l.find_first_not_of(" \t");
        if (g == std::string::npos) continue;
        if (deckscan::isKeywordLine(l)) {   // 1열 규칙(리더와 같다)
            in = isScalarNodeKeyword(deckscan::kwBare(deckscan::keywordToken(l)));
            fw = keywordFieldWidth(l, deckFw);
            continue;
        }
        if (!in || l[g] == '$') continue;
        std::string body = l;
        const size_t cmt = body.find('$');
        if (cmt != std::string::npos) body.erase(cmt);
        m = std::max(m, deckscan::fieldInt(deckscan::cardFields(body, fw), 0));
    }
    return m;
}

}  // namespace KooRemapper
