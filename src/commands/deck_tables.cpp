// 덱의 파트 카드 · 재질 · 섹션 · 접촉 · 세트를 표(JSON 줄 목록)로 내는 op — 플랫폼의 덱 표(OData)가 읽는다
//
// 왜 새 op 인가 (deck-odata-1222 설계 §3). `modelmeta` 는 파트마다의 요지라 파트가 쓰지 않는 재질 · 섹션 · 세트가 없고, 접촉도 파트 쌍으로만
// 낸다. 표는 「덱에 적힌 카드가 한 줄」 이어야 거르고 셀 수 있다. 카드를 가르는 일은 모두 정본이 한다 — 파트 `recipe::build` · 재질
// `matids::scan` · 섹션 `ModelAssembler::sectionDefinitionLines` · 접촉 `ct_parseContacts` · 세트 `ct_parseSets` + `ct_setMembers`.
//
// 규칙
//   · 카드 칸은 매뉴얼 칸 이름의 소문자다. 빈 칸 · 읽지 못한 칸은 null, 값이 없는 까닭이 따로 있으면 *_reason · null_why 에 적는다.
//   · 같은 번호를 두 번 정의한 덱도 줄마다 그대로 낸다(n_defs) — 그래서 표의 열쇠는 번호가 아니라 덱 차례(row)다.
//   · 주 덱은 첫 `*END` 앞까지 · 인클루드 닫힘까지 읽는다. 다 못 읽었으면 complete false 와 notes(못 담은 것).
#include "deck_tables.h"

#include "assembly/MergeMaterial.h"    // parameterBlocks · withParameterValues
#include "assembly/ModelAssembler.h"
#include "cli/ConsoleOutput.h"
#include "contact_helpers.h"
#include "core/Mesh.h"
#include "deck_recipe.h"
#include "parser/CardCut.h"
#include "parser/CardFields.h"
#include "parser/CarryoverPlan.h"      // integralField · realField — 덱 정수 · 실수 칸 한 규칙
#include "parser/DeckScan.h"
#include "parser/DeckWriter.h"
#include "parser/ElementCardLayout.h"
#include "parser/IncludeClosure.h"
#include "parser/KFileReader.h"
#include "parser/MaterialIds.h"
#include "parser/OutputGuard.h"
#include "util/MidNodeOrder.h"          // 옛 차례 10 절점 사면체 경고 한 줄
#include "util/StrictJson.h"
#include "util/Utf8.h"
#include "util/YamlComment.h"
#include "util/YamlUnknownKey.h"       // 파트를 고르는 칸은 받지 않는다

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <map>
#include <set>
#include <string>
#include <utility>
#include <vector>

using namespace KooRemapper;

namespace {

using Lines = std::vector<std::string>;

// 글자 — UTF-8 이 아니면 바이트 값 그대로의 U+00XX 로(modelmeta 의 `mm_jsonEsc` 와 같은 꼴 — latin-1 로 되돌리면 원래 바이트)
std::string jstr(const std::string& s) {
    if (util::validUtf8(s) == s) return json::quote(s);
    std::string o;
    for (const char ch : s) {
        const unsigned char u = static_cast<unsigned char>(ch);
        if (u < 0x80) { o += ch; continue; }
        o += static_cast<char>(0xC0 | (u >> 6));
        o += static_cast<char>(0x80 | (u & 0x3F));
    }
    return json::quote(o);
}

std::string jnum(double v) {
    if (!std::isfinite(v)) return "null";
    char b[64];
    for (int prec = 15; prec <= 17; ++prec) {
        std::snprintf(b, sizeof(b), "%.*g", prec, v);
        if (std::strtod(b, nullptr) == v) break;
    }
    return b;
}

// 표의 한 줄 — 칸 이름과 JSON 값
struct Row {
    std::string o;
    Row& raw(const char* k, const std::string& v) {
        o += (o.empty() ? "\"" : ", \"") + std::string(k) + "\": " + v;
        return *this;
    }
    Row& num(const char* k, long long v) { return raw(k, std::to_string(v)); }
    Row& numIf(const char* k, bool has, long long v) { return raw(k, has ? std::to_string(v) : "null"); }
    Row& real(const char* k, double v) { return raw(k, jnum(v)); }
    Row& realIf(const char* k, bool has, double v) { return raw(k, has ? jnum(v) : "null"); }
    Row& text(const char* k, const std::string& v) { return raw(k, v.empty() ? "null" : jstr(v)); }
};

struct Table {
    bool numbered = true;            // 덱 차례(row)를 앞 칸으로 단다
    std::vector<std::string> rows;
    void add(const Row& r) { rows.push_back((numbered ? "{\"row\": " + std::to_string(rows.size() + 1) + ", " : "{") + r.o + "}"); }
};

std::string stripTail(std::string s, const char* tail) {
    const std::string t(tail);
    if (s.size() > t.size() && s.compare(s.size() - t.size(), t.size(), t) == 0) s.resize(s.size() - t.size());
    return s;
}

std::string keywordAt(const Lines& L, size_t i) { return deckscan::kwBare(deckscan::keywordToken(L[i])); }

size_t keywordAbove(const Lines& L, size_t i) {
    while (i > 0 && !cardcut::isKeywordLine(L[i])) --i;
    return i;
}

// 앞 · 뒤의 주석이 아닌 줄 — 키워드 줄을 만나면 없다
bool dataNear(const Lines& L, size_t from, int step, size_t& out) {
    for (long long k = static_cast<long long>(from) + step; k >= 0 && k < static_cast<long long>(L.size()); k += step) {
        const size_t i = static_cast<size_t>(k);
        if (cardcut::isKeywordLine(L[i])) return false;
        if (cardcut::isCommentLine(L[i])) continue;
        out = i;
        return true;
    }
    return false;
}

// 카드 한 줄의 칸 — 빈 칸 · 수가 아닌 칸은 null
struct Card {
    std::vector<std::string> f;
    std::string cell(size_t i) const { return i < f.size() ? deckscan::trim(f[i]) : std::string(); }
    std::string integer(size_t i) const {
        long long v = 0;
        const std::string s = cell(i);
        return !s.empty() && carryover::integralField(s, v) ? std::to_string(v) : "null";
    }
    std::string real(size_t i) const {
        double v = 0;
        return carryover::realField(cell(i), v) ? jnum(v) : "null";
    }
};

int cardWidth(const Lines& L, size_t kw, int deckFw) { return keywordFieldWidth(L[kw], deckFw) >= 20 ? 20 : 10; }

Table partTable(const recipe::DeckHalf& half) {
    Table t;
    t.numbered = false;              // 파트는 PID 가 열쇠다
    for (const auto& p : half.parts) {
        std::string why;
        for (const auto& [k, w] : p.nullWhy)   // 레시피 칸 이름(t_mm · mat)을 이 표의 칸 이름으로
            why += (why.empty() ? "" : " · ") + (k == "t_mm" ? "t" : k == "mat" ? "material" : k) + "=" + w;
        t.add(Row().num("pid", p.pid).text("title", p.title).numIf("secid", p.hasSecid, p.secid).text("section", p.section)
                  .realIf("t", p.hasT, p.t).numIf("mid", p.hasMid, p.mid).text("material", p.mat)
                  .num("n_contacts", static_cast<long long>(p.contacts.size())).text("null_why", why));
    }
    return t;
}

// 재질 — 구조 재질(`matids` 의 묶음마다) · 열 재질 · 덧붙임(`*MAT_ADD_*`). 뒤 둘은 묶음 길이를 몰라 키워드 블록의 첫 카드만 본다.
Table materialTable(const Lines& L, const Mesh& mesh, const std::map<long long, long long>& partsOfMid, int deckFw) {
    std::map<size_t, Row> byLine;   // Card 1 줄 → 줄(덱 차례)
    const auto scan = matids::scan(L);
    for (const auto& b : scan.blocks)
        for (const auto& s : b.sets) {
            const std::string kw = keywordAt(L, b.keyword);
            const auto n = scan.defs.count(s.mid) ? scan.defs.at(s.mid).size() : 1;
            const auto m = mesh.getMaterials().find(s.mid);
            const bool known = n == 1 && m != mesh.getMaterials().end();   // 리더가 칸 자리를 아는 꼴만 값을 낸다
            const auto used = partsOfMid.find(s.mid);
            const auto card = deckscan::cardFields(L[s.card1], b.width);
            const std::string ro = card.size() > 1 ? deckscan::trim(card[1]) : "";
            double v = 0;
            bool noRo = known && m->second.density == 0 && !ro.empty() && !carryover::realField(ro, v);   // 못 읽은 밀도를 0 으로 적지 않는다(2026-12-26)
            const bool noE = n == 1 && (!known || (m->second.E == 0 && std::isnan(m->second.nu)));
            std::string card1 = L[s.card1];
            if ((noRo || noE) && card1.find_first_of("&<") != std::string::npos) {   // `&변수` 의 값이 0 이면 읽은 0 이다
                Lines params;
                mergemat::parameterBlocks(L, deckFw, params);
                card1 = mergemat::withParameterValues({std::string("*MAT") + (b.width >= 20 ? "+" : "-"), card1}, params)[1];
            }
            // 칸 자리를 아는 재질인데 E 가 나오지 않는다 — 「읽지 않는 꼴」 이 아니다. 밀도 · PR 은 읽은 대로 낸다(2026-12-28)
            const std::string why = noE ? mergemat::noElasticReason(kw, card1, b.width) : std::string();
            const auto cells = deckscan::cardFields(card1, b.width);
            v = 0;
            noRo = (noRo || !why.empty()) && cells.size() > 1 && !deckscan::trim(cells[1]).empty() && !carryover::realField(deckscan::trim(cells[1]), v);
            const auto pr = mergemat::elasticCard(kw, card1, b.width).nu;
            const bool prOnly = !known && !why.empty() && pr.kind == mergemat::Cell::Kind::Number;
            Row r;
            r.raw("kind", "\"structural\"").num("mid", s.mid).raw("tmid", "null").raw("pid", "null")
                .text("keyword", stripTail(kw, "_TITLE")).text("title", s.first < s.card1 ? deckscan::trim(L[s.first]) : "")
                .realIf("ro", (known || !why.empty()) && !noRo, known ? m->second.density : v).realIf("e", known && m->second.E != 0, known ? m->second.E : 0)   // 0 · NaN 은 「모른다」 다(리더)
                .realIf("pr", prOnly || (known && !std::isnan(m->second.nu)), known ? m->second.nu : pr.v)
                .realIf("sigy", known && m->second.sigy > 0, known ? m->second.sigy : 0)
                .text("values_reason", noRo ? "value_not_read" : !why.empty() ? why.c_str() : known ? (std::isnan(m->second.nu) ? "value_not_read" : m->second.E == 0 ? "e_not_known" : "") : n > 1 ? "duplicate_material" : "keyword_not_read")
                .num("n_defs", static_cast<long long>(n)).num("n_parts", used == partsOfMid.end() ? 0 : used->second);
            byLine.emplace(s.card1, r);
        }
    // 재질 번호 칸을 정수로 읽지 못한 카드(이름표 번호 · 칸이 밀린 줄)도 줄은 낸다 — 표에서 말없이 빠지지 않게(번호 · 값은 null)
    for (const auto& b : scan.blocks) {
        if (!b.remainder || (!b.sets.empty() && !b.sets.back().exact)) continue;
        Row r;
        r.raw("kind", "\"structural\"").raw("mid", "null").raw("tmid", "null").raw("pid", "null").text("keyword", stripTail(keywordAt(L, b.keyword), "_TITLE"))
            .raw("title", "null").raw("ro", "null").raw("e", "null").raw("pr", "null").raw("sigy", "null").text("values_reason", "id_not_read")
            .raw("n_defs", "null").raw("n_parts", "null");
        byLine.emplace(b.sets.empty() ? b.keyword : b.sets.back().last + 1, r);
    }
    for (const auto& b : cardcut::blocks(L)) {
        if (b.kw.rfind("*MAT_", 0) != 0 || matids::isStructuralKeyword(b.kw)) continue;
        const bool titled = stripTail(b.kw, "_TITLE") != b.kw;
        const size_t at = titled ? 1 : 0;
        if (b.data.size() <= at) continue;
        const std::string kw = stripTail(b.kw, "_TITLE");
        const std::string id = Card{cardcut::cut(L[b.data[at]], cardWidth(L, b.kwLine, deckFw)).f}.integer(0);
        const bool addOn = kw.rfind("*MAT_ADD_", 0) == 0;
        const bool byMid = addOn && matids::isMidKeyedAddOn(kw);
        Row r;
        r.raw("kind", addOn ? "\"add_on\"" : "\"thermal\"").raw("mid", byMid ? id : "null").raw("tmid", addOn ? "null" : id)
            .raw("pid", addOn && !byMid ? id : "null").text("keyword", kw).text("title", titled ? deckscan::trim(L[b.data[0]]) : "")
            .raw("ro", "null").raw("e", "null").raw("pr", "null").raw("sigy", "null").text("values_reason", "keyword_not_read")
            .raw("n_defs", "null").raw("n_parts", "null");
        byLine.emplace(b.data[at], r);
    }
    Table t;
    for (const auto& kv : byLine) t.add(kv.second);
    return t;
}

// 섹션 — Card 1 의 칸 자리는 족마다 다르다. ELFORM 은 SHELL · TSHELL · SOLID · BEAM 만(둘째 칸 — Vol_I 226046 · 229429 · 225486 · 222585),
// DISCRETE 의 둘째 칸은 DRO 다. SHRF(셋째)는 SHELL · TSHELL · BEAM, NIP(넷째)는 SHELL · TSHELL(BEAM 은 QR/IRID), T1 ~ T4 는 SHELL Card 2.
Table sectionTable(const Lines& L, const std::map<int, std::vector<size_t>>& defs, const std::map<long long, long long>& partsOfSec, int deckFw) {
    std::map<size_t, int> byLine;
    std::set<size_t> seen;                        // 묶음을 하나라도 읽은 블록의 키워드 줄
    for (const auto& [sid, card1s] : defs)
        for (const size_t c : card1s) {
            byLine.emplace(c, sid);
            seen.insert(keywordAbove(L, c));
        }
    for (const auto& b : cardcut::blocks(L))      // SECID 를 정수로 읽지 못한 카드(`&` 매개변수 · 이름표)도 줄은 낸다
        if (b.kw.rfind("*SECTION_", 0) == 0 && !b.data.empty() && !seen.count(b.kwLine)) byLine.emplace(b.kwLine, 0);
    Table t;
    for (const auto& [c1, sid] : byLine) {
        if (cardcut::isKeywordLine(L[c1])) {
            Row r;
            r.raw("secid", "null").text("keyword", stripTail(keywordAt(L, c1), "_TITLE"));
            for (const char* k : {"title", "elform", "shrf", "nip", "t1", "t2", "t3", "t4"}) r.raw(k, "null");
            t.add(r.text("values_reason", "id_not_read").raw("n_defs", "null").raw("n_parts", "null"));
            continue;
        }
        const size_t kwl = keywordAbove(L, c1);
        const std::string kw = keywordAt(L, kwl);
        const int w = cardWidth(L, kwl, deckFw);
        const std::string tail = kw.rfind("*SECTION_", 0) == 0 ? kw.substr(9) : "";
        const std::string head = tail.substr(0, tail.find('_'));
        const bool shell = head == "SHELL", tshell = head == "TSHELL", beam = head == "BEAM";
        const Card one{cardcut::cut(L[c1], w).f};
        Card two;
        size_t at = 0;
        if (shell && dataNear(L, c1, +1, at)) two.f = cardcut::cut(L[at], w).f;
        std::string title;
        if (stripTail(kw, "_TITLE") != kw && dataNear(L, c1, -1, at)) title = deckscan::trim(L[at]);
        const auto used = partsOfSec.find(sid);
        t.add(Row().num("secid", sid).text("keyword", stripTail(kw, "_TITLE"))
                  .text("title", title).raw("elform", shell || tshell || beam || head == "SOLID" ? one.integer(1) : "null")
                  .raw("shrf", shell || tshell || beam ? one.real(2) : "null").raw("nip", shell || tshell ? one.integer(3) : "null")
                  .raw("t1", two.real(0)).raw("t2", two.real(1)).raw("t3", two.real(2)).raw("t4", two.real(3)).raw("values_reason", "null")
                  .num("n_defs", static_cast<long long>(defs.at(sid).size())).num("n_parts", used == partsOfSec.end() ? 0 : used->second));
    }
    return t;
}

std::string sideOf(const std::string& styp) {   // SSTYP · MSTYP — Vol_I *CONTACT Card 1
    static const std::map<std::string, std::string> w = {{"0", "segment_set"}, {"1", "shell_set"}, {"2", "part_set"}, {"3", "part"},
                                                         {"4", "node_set"}, {"5", "all"}, {"6", "part_set_exempt"}, {"7", "branch"}};
    const auto it = w.find(styp);
    return it == w.end() ? "" : it->second;
}

// LONG(20 칸) 덱의 `*SET_` · `*CONTACT_` 데이터 줄을 쉼표 꼴로 바꾼다 — 두 정본 파서(`ct_parseSets` · `ct_parseContacts`)는 10 칸으로 잘라 LONG 덱의
// 세트 번호를 0 으로 읽는다(2026-12-22 실측). 쉼표 줄은 폭과 무관하게 읽는다. 제목 · ID 카드(글이 든 첫 줄)는 그대로 둔다.
void commaLongCards(Lines& L, int deckFw) {
    for (size_t i = 0; i < L.size(); ++i) {
        if (!cardcut::isKeywordLine(L[i])) continue;
        const std::string kw = keywordAt(L, i);
        const bool set = kw.rfind("*SET_", 0) == 0, contact = kw.rfind("*CONTACT_", 0) == 0;
        if ((!set && !contact) || cardWidth(L, i, deckFw) != 20) continue;
        bool words = kw.find("_TITLE") != std::string::npos || (contact && (stripTail(kw, "_ID") != kw || kw.find("_ID_") != std::string::npos));
        for (size_t j = i + 1; j < L.size() && !cardcut::isKeywordLine(L[j]); ++j) {
            if (cardcut::isCommentLine(L[j]) || (set && cardcut::isBlank(L[j]))) continue;
            if (words) { words = false; continue; }
            if (cards::commaCard(L[j]) || cardcut::isBlank(L[j])) continue;
            std::string o;
            for (const auto& f : cards::fieldsFixed(L[j], 20)) o += (o.empty() ? "" : ",") + (f.empty() ? std::string(" ") : f);
            L[j] = o;
        }
    }
}

// Card 1 ~ 3 이 표준 접촉(SURFA SURFB … · FS FD … · SFSA …)과 다른 형 — Vol_I *CONTACT 뒤의 따로 선 키워드들. 표준 자리로 읽으면 엉뚱한 칸이 된다
bool otherLayout(const std::string& type) {
    for (const char* p : {"1D", "2D_", "ADD_WEAR", "AUTO_MOVE", "COUPLING", "ENTITY", "EXCLUDE_INTERACTION", "FEM_PERI_TIE_BREAK", "GEBOD_",
                          "GUIDED_CABLE", "INTERIOR", "RIGID_SURFACE", "SPG"})
        if (type.rfind(p, 0) == 0) return true;
    return false;
}

// 접촉 — 카드 자리(ID · Card 1 ~ 3 · 선택 카드 A)는 정본 파서가 정하고 칸은 덱 폭으로 다시 자른다. 빈 칸은 LS-DYNA 기본값(`ContactDef` 의 처음 값),
// 수가 아닌 칸(`&` 매개변수)은 null — 기본값으로 적으면 덱이 말하지 않은 값이 된다.
Table contactTable(const Lines& L, const std::vector<ContactDef>& contacts, int deckFw) {
    const ContactDef dflt;
    Table t;
    for (const auto& c : contacts) {
        const int w = cardWidth(L, static_cast<size_t>(c.startLine), deckFw);
        const auto card = [&](int line) { return line >= 0 ? Card{cardcut::cut(L[static_cast<size_t>(line)], w).f} : Card{}; };
        const Card one = card(c.cardLine[0]), two = card(c.cardLine[1]), three = card(c.cardLine[2]);
        const Card a = card(c.optLines.empty() ? -1 : c.optLines[0]);
        const auto whole = [](bool has, const Card& k, size_t i, int d) {
            return !has ? std::string("null") : k.cell(i).empty() ? std::to_string(d) : k.integer(i);
        };
        const auto real = [](bool has, const Card& k, size_t i, double d) {
            return !has ? std::string("null") : k.cell(i).empty() ? jnum(d) : k.real(i);
        };
        const bool std3 = !otherLayout(c.type);
        const bool h1 = std3 && c.cardLine[0] >= 0, h2 = std3 && c.cardLine[1] >= 0, h3 = std3 && c.cardLine[2] >= 0;
        std::string title = c.title, cid = "null";
        if (c.hasId && c.idLine >= 0) {   // ID 카드 — CID 한 칸 · 나머지가 제목(쉼표가 첫 칸 안에 있으면 자유 형식)
            const std::string& l = L[static_cast<size_t>(c.idLine)];
            const size_t comma = l.find(','), n = static_cast<size_t>(w);
            const bool free = comma != std::string::npos && comma < n;
            const size_t cut = std::min(free ? comma : n, l.size());
            cid = Card{{l.substr(0, cut)}}.integer(0);
            title = deckscan::trim(l.substr(std::min(cut + (free ? 1 : 0), l.size())));
        }
        const std::string ss = whole(h1, one, 2, dflt.sstyp), ms = whole(h1, one, 3, dflt.mstyp);
        t.add(Row().raw("cid", cid).text("type", c.type).text("title", title)
                  .raw("ssid", whole(h1, one, 0, dflt.ssid)).raw("sstyp", ss).text("ss_kind", sideOf(ss))
                  .raw("msid", whole(h1, one, 1, dflt.msid)).raw("mstyp", ms).text("ms_kind", sideOf(ms))
                  .raw("fs", real(h2, two, 0, dflt.fs)).raw("fd", real(h2, two, 1, dflt.fd)).raw("dc", real(h2, two, 2, dflt.dc))
                  .raw("vc", real(h2, two, 3, dflt.vc)).raw("vdc", real(h2, two, 4, dflt.vdc)).raw("penchk", whole(h2, two, 5, dflt.penchk))
                  .raw("bt", real(h2, two, 6, dflt.bt)).raw("dt", real(h2, two, 7, dflt.dt))
                  .raw("sfsa", real(h3, three, 0, dflt.sfsa)).raw("sfsb", real(h3, three, 1, dflt.sfsb)).raw("sast", real(h3, three, 2, dflt.sast))
                  .raw("sbst", real(h3, three, 3, dflt.sbst)).raw("sfsat", real(h3, three, 4, dflt.sfsat)).raw("sfsbt", real(h3, three, 5, dflt.sfsbt))
                  .raw("fsf", real(h3, three, 6, dflt.fsf)).raw("vsf", real(h3, three, 7, dflt.vsf))
                  .raw("soft", whole(std3 && c.hasCardA, a, 0, dflt.soft)).text("values_reason", std3 ? "" : "keyword_not_read"));
    }
    return t;
}

// 세트 — 정본 파서는 정수가 아닌 칸(`&` 매개변수)을 말없이 건너뛴다. 그런 세트의 번호 · 멤버 수는 null 과 까닭으로 둔다(0 · 모자란 수로 적지 않는다)
Table setTable(const Lines& L, const std::vector<SetDef>& sets, int deckFw) {
    std::map<std::pair<std::string, int>, int> defs;
    std::set<std::string> paramTypes;             // 매개변수가 든 세트가 있는 종류 — 세트를 모으는 옵션(ADD …)은 그 세트를 못 볼 수 있다
    std::vector<bool> param(sets.size(), false), idRead(sets.size(), true);
    for (size_t k = 0; k < sets.size(); ++k) {
        const SetDef& s = sets[k];
        bool title = s.hasTitle, head = true;
        for (size_t i = static_cast<size_t>(s.startLine) + 1; i < static_cast<size_t>(s.endLine); ++i) {
            if (cardcut::isBlank(L[i]) || cardcut::isCommentLine(L[i])) continue;
            if (title) { title = false; continue; }
            if (L[i].find('&') != std::string::npos) param[k] = true;
            if (head) idRead[k] = Card{cardcut::cut(L[i], cardWidth(L, static_cast<size_t>(s.startLine), deckFw)).f}.integer(0) != "null";
            head = false;
        }
        if (param[k]) paramTypes.insert(s.type);
        if (idRead[k]) ++defs[{s.type, s.id}];
    }
    Table t;
    for (size_t k = 0; k < sets.size(); ++k) {
        const SetDef& s = sets[k];
        const bool blindTo = param[k] || (!s.memberSets.empty() && paramTypes.count(s.type));
        const SetMembers m = blindTo ? SetMembers{} : ct_setMembers(sets, s.id, s.type);
        const size_t n = s.type == "SEGMENT" ? m.segments.size() : m.ids.size();
        t.add(Row().numIf("sid", idRead[k], s.id).text("type", s.type).text("option", s.dialect)
                  .text("title", s.title).numIf("n_members", m.resolved, static_cast<long long>(n))
                  .text("members_reason", blindTo ? "매개변수(&)가 든 세트라 번호 · 멤버를 다 읽지 못한다" : m.resolved ? m.note : m.why)
                  .numIf("n_defs", idRead[k], idRead[k] ? defs[{s.type, s.id}] : 0));
    }
    return t;
}

// 표가 덱을 다 담지 못한 까닭 — 못 본 인클루드 · PID 를 정수로 읽지 못한 *PART(열쇠가 없어 줄이 되지 못한다) · 파트가 쓰는데 정의를 못 찾은 재질 ·
// 섹션(덱에 없거나, 묶음 길이를 모르는 키워드 아래 둘째로 쌓였다 — 그런 묶음은 첫 것만 가른다)
Table noteTable(const Lines& L, const include_closure::Closure& c, const recipe::DeckHalf& half, int deckFw) {
    Table t;
    const auto note = [&](const char* kind, const std::string& text) { t.add(Row().text("kind", kind).text("text", text)); };
    for (const auto& u : c.unresolved) note("include", "*INCLUDE " + u.name + " — " + u.why + ". 그 안의 카드는 표에 없다");
    for (const auto& n : c.notFollowed) note("include", n.keyword + (n.name.empty() ? "" : " " + n.name) + " — 따라가지 않는다. 그 안의 카드는 표에 없다");
    if (c.depthCut) note("include", "인클루드 깊이 상한에 걸려 더 따라가지 않았다");
    int parts = 0;
    for (const auto& b : cardcut::blocks(L)) {
        if (b.kw != "*PART" && b.kw.rfind("*PART_", 0) != 0) continue;
        for (size_t k = 1; k < b.data.size(); ++k)
            parts += Card{cardcut::cut(L[b.data[k]], cardWidth(L, b.kwLine, deckFw)).f}.cell(0).rfind('&', 0) == 0;
    }
    if (parts > 0) note("part", "PID 가 매개변수(&)인 *PART 카드 " + std::to_string(parts) + "개 — 파트 표에 없다");
    std::set<long long> mids, secids;
    for (const auto& p : half.parts) {
        const auto why = [&](const char* k) { const auto it = p.nullWhy.find(k); return it == p.nullWhy.end() ? std::string() : it->second; };
        if (p.hasMid && why("mat") == "no_material") mids.insert(p.mid);
        if (p.hasSecid && why("section") == "no_section") secids.insert(p.secid);
    }
    const auto missing = [&](const char* kind, const char* what, const std::set<long long>& ids) {
        if (ids.empty()) return;
        std::string list;
        size_t n = 0;
        for (const long long id : ids) {
            if (++n > 20) { list += " …(모두 " + std::to_string(ids.size()) + "개)"; break; }
            list += (list.empty() ? "" : ", ") + std::to_string(id);
        }
        note(kind, std::string("파트가 쓰는 ") + what + " " + list + " 의 정의를 찾지 못했다 — 덱에 없거나, 한 키워드 아래 둘째로 쌓여 가르지 못했다");
    };
    missing("material", "재질", mids);
    missing("section", "섹션", secids);
    return t;
}

}  // namespace

std::string deckTablesText(const std::string& s) { return jstr(s); }

bool deckTablesConfig(const char* op, const std::string& path, std::string& model, std::string& output, ConsoleOutput& console) {
    std::string tabLine;
    if (yamlScanTabIndent(path, tabLine)) {
        console.error(yamlTabIndentMessage(op, tabLine));
        return false;
    }
    YamlIn f(path);
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + path) : f.error()); return false; }
    yamlSkipBOM(f);
    std::string ln;
    while (std::getline(f, ln)) {
        const std::string t = deckscan::trim(ln);
        const size_t cp = t.find(':');
        if (t.empty() || t[0] == '#' || cp == std::string::npos) continue;
        const std::string key = deckscan::trim(t.substr(0, cp));
        const std::string val = yamlDecodeQuotedScalar(deckscan::trim(yamlStripComment(t.substr(cp + 1))));
        yamlRefusePidKey(op, key);   // 파트를 고르는 칸은 받지 않는다 — rc 1(다른 단독 명령과 같은 규칙)
        if (key == "model") model = val;
        else if (key == "output") output = val;
        else console.warning("[" + std::string(op) + "] 모르는 키 " + key);
    }
    if (model.empty())  { console.error("model: 이 필요하다"); return false; }
    if (output.empty()) { console.error("output: 이 필요하다"); return false; }
    const size_t cut = path.find_last_of("/\\");
    const std::string dir = cut == std::string::npos ? std::string() : path.substr(0, cut);
    model = yamlResolvePath(dir, model);
    output = yamlResolvePath(dir, output);
    return true;
}

int runDeckTables(const std::string& yamlFile, ConsoleOutput& console) {
    std::string model, output;
    if (!deckTablesConfig("decktables", yamlFile, model, output, console)) return 1;
    const std::string outPath = output + "_decktables.json";
    if (output_guard::refuse("decktables", {outPath}, output_guard::configAndModel(yamlFile, model), console)) return 1;

    KFileReader reader;
    Mesh mesh;
    try {
        mesh = reader.readFileWithIncludes(model);
    } catch (const std::exception& e) {
        console.error("[decktables] read failed: " + std::string(e.what()));
        return 1;
    }
    Lines mainLines;
    {
        std::ifstream in(model);
        std::string l;
        while (std::getline(in, l)) {
            if (mainLines.empty() && l.compare(0, 3, "\xEF\xBB\xBF") == 0) l.erase(0, 3);
            mainLines.push_back(l);
        }
    }
    mainLines.resize(deckscan::firstEndLine(mainLines));   // LS-DYNA 는 첫 `*END` 에서 멈춘다
    // 폭이 주 덱과 다른 인클루드는 폭 부호를 달아 받는다(2026-12-26 — 예전엔 주 덱의 폭으로 읽어 접촉의 FS 0.7 을 0 으로 냈고 재질 · 섹션은 「못 읽음」 이었다)
    const auto closure = include_closure::readScan(model, mainLines);
    Lines L = include_closure::flatten(mainLines, model, closure);
    const int deckFw = deckFieldWidth(L);
    commaLongCards(L, deckFw);

    const auto secDefs = ModelAssembler::sectionDefinitionLines(L);
    const auto half = recipe::build(L, mesh, secDefs);
    std::map<long long, long long> partsOfMid, partsOfSec;
    for (const auto& p : half.parts) {
        if (p.hasMid) ++partsOfMid[p.mid];
        if (p.hasSecid) ++partsOfSec[p.secid];
    }
    auto sets = ct_parseSets(L);
    // 범위 세트(_GENERATE)는 덱에 정의된 번호로 좁힌다 — 절점이 하나도 없는 조각 덱이면 두지 않아 「못 셌다」 로 남긴다(0 이라 하지 않는다)
    if (!mesh.getNodes().empty()) ct_resolveSetRanges(sets, mesh);

    const std::vector<std::pair<const char*, Table>> tables = {
        {"parts", partTable(half)}, {"materials", materialTable(L, mesh, partsOfMid, deckFw)},
        {"sections", sectionTable(L, secDefs, partsOfSec, deckFw)}, {"contacts", contactTable(L, ct_parseContacts(L), deckFw)}, {"sets", setTable(L, sets, deckFw)},
        {"notes", noteTable(L, closure, half, deckFw)}};

    std::ofstream o(outPath, std::ios::binary);
    if (!o.is_open()) { console.error("Cannot write: " + outPath); return 1; }
    o << "{\"format\": \"koorm-deck-tables\", \"version\": 1, \"complete\": " << (closure.complete() ? "true" : "false");
    std::string counts;
    for (const auto& [name, t] : tables) {
        o << ",\n \"" << name << "\": [";
        for (size_t i = 0; i < t.rows.size(); ++i) o << (i ? ",\n  " : "\n  ") << t.rows[i];
        o << "]";
        counts += (counts.empty() ? "" : " · ") + std::string(name) + " " + std::to_string(t.rows.size());
    }
    o << "}\n";
    if (std::string why; !deck_write::finish(o, outPath, &why)) {
        console.error("[decktables] JSON 쓰기가 멈췄다: " + why);
        return 1;
    }
    if (!closure.complete()) console.warning("[decktables] 인클루드를 다 읽지 못했다 — 그 안의 카드는 표에 없다(notes)");
    if (const std::string w = midorder::tet10OrderWarning(model); !w.empty()) console.warning("[decktables] " + w);
    console.info("[decktables] " + counts);
    console.success("[decktables] Tables -> " + outPath);
    return 0;
}
