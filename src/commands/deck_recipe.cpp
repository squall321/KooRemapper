// 모델링 레시피의 덱 반쪽(포털 계약 §3 · DF-RL3) — PID 마다 섹션 · 두께 · 재질 · 접촉 · 연결을 덱에서 읽는다(deck_recipe.h)
#include "deck_recipe.h"

#include "contact_helpers.h"
#include "core/Mesh.h"
#include "parser/CardCut.h"
#include "parser/CardFields.h"
#include "parser/CarryoverPlan.h"      // integralField · realField — 덱 정수 · 실수 칸 한 규칙
#include "parser/DeckScan.h"
#include "parser/ElementCardLayout.h"
#include "parser/GridCardWalk.h"
#include "parser/MaterialIds.h"
#include "util/StrictJson.h"
#include "util/Sha256.h"
#include "util/Utf8.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <functional>
#include <set>
#include <sstream>
#include <unordered_map>

namespace KooRemapper {
namespace recipe {
namespace {

using cards::has;
using cards::starts;

std::string num(double v) {
    if (!std::isfinite(v)) return "null";
    char buf[64];
    for (int prec = 15; prec <= 17; ++prec) {
        std::snprintf(buf, sizeof(buf), "%.*g", prec, v);
        if (std::strtod(buf, nullptr) == v) break;
    }
    return buf;
}

std::string q(const std::string& s) { return json::quote(util::validUtf8(s)); }   // 덱 글자(제목)는 비 UTF-8 일 수 있다 — 이월 보고와 같은 꼴

// 블록의 데이터 줄(주석 뺌 · 빈 줄은 카드 · 끝 빈 줄 뺌)
std::vector<size_t> dataOf(const std::vector<std::string>& L, size_t kw) {
    std::vector<size_t> d;
    for (size_t j = kw + 1; j < L.size() && !cardcut::isKeywordLine(L[j]); ++j)
        if (!cardcut::isCommentLine(L[j])) d.push_back(j);
    while (!d.empty() && cardcut::isBlank(L[d.back()])) d.pop_back();
    return d;
}

long long intField(const std::string& line, int w, size_t i, bool& ok) {
    const auto f = cardcut::cut(line, w).f;
    long long v = 0;
    ok = i < f.size() && carryover::integralField(f[i], v);
    return ok ? v : 0;
}

// 키워드 줄 i 가 놓인 블록의 키워드 줄(card1 에서 거꾸로)
size_t keywordAbove(const std::vector<std::string>& L, size_t i) {
    while (i > 0 && !cardcut::isKeywordLine(L[i])) --i;
    return i;
}

std::string sectionWord(const std::string& kw) {
    if (!starts(kw, "*SECTION_")) return "other";
    std::string rest = kw.substr(9);
    const size_t u = rest.find('_');
    const std::string head = u == std::string::npos ? rest : rest.substr(0, u);
    for (const char* w : {"SHELL", "SOLID", "TSHELL", "BEAM", "DISCRETE", "SEATBELT", "SPH"})
        if (head == w) {
            std::string out = head;
            for (char& c : out) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
            return out;
        }
    return "other";
}

const char* viaOf(int styp) {
    switch (styp) {
        case 0: return "segment_set";
        case 1: return "shell_set";
        case 2: return "part_set";
        case 3: return "part";
        case 4: return "node_set";
        case 5: return "all";
        case 6: return "part_set_exempt";
        default: return nullptr;
    }
}

bool isSpotweldMat(const std::string& mat) {
    return mat == "MAT_SPOTWELD" || mat == "MAT_100" || starts(mat, "MAT_SPOTWELD_") || starts(mat, "MAT_100_");
}

}  // namespace

const std::map<std::string, std::string>& nullWhyWords() {
    static const std::map<std::string, std::string> w = {
        {"no_part_card", "요소는 있는데 그 PID 의 *PART(· _TITLE · 아는 변형) 카드가 없다"},
        {"composite", "*PART_COMPOSITE — 섹션 · 재질을 층마다 따로 적는다(SECID · MID 칸이 없다)"},
        {"no_section", "*PART 의 SECID 를 정의한 *SECTION_* 가 덱에 없다"},
        {"duplicate_section", "그 SECID 를 두 묶음 이상이 정의한다(LS-DYNA 는 둘째 정의에서 멈춘다)"},
        {"no_material", "*PART 의 MID 를 정의한 구조 재질이 덱에 없다"},
        {"duplicate_material", "그 MID 를 두 묶음 이상이 정의한다"},
        {"not_shell", "셸 섹션이 아니다 — t_mm 은 셸 섹션 두께다"},
        {"no_thickness", "셸 섹션의 T1 이 비었거나 0 이다"},
        {"varying_thickness", "셸 섹션의 T1 ~ T4 가 다르다(절점마다 두께)"},
        {"element_thickness", "그 PID 의 셸 요소가 요소마다 두께(*ELEMENT_SHELL_THICKNESS · _BETA · _MCID 의 THIC)를 싣는다 — 섹션 두께를 덮는다"},
    };
    return w;
}

DeckHalf build(const std::vector<std::string>& L, const Mesh& mesh, const std::map<int, std::vector<size_t>>& secDefs) {
    DeckHalf out;
    const int deckFw = deckFieldWidth(L);
    auto w10 = [&](size_t kwLine) { return keywordFieldWidth(L[kwLine], deckFw) >= 20 ? 20 : 10; };

    // ── 파트 — *PART · _TITLE(제목 · 카드 짝 — 빈 줄도 카드다: 제목은 비워 둘 수 있다 · 이월 적용 indexParts · extract-parts 와 같은 규칙) ·
    //    아는 변형 · *PART_COMPOSITE. 리더(KFileReader)의 파트 표는 쓰지 않는다 — 빈 제목 줄을 건너뛰어 그 파트를 잃는다(12-19 실측 · DropSet PID 23)
    struct PartInfo { std::string title; long long secid = 0, mid = 0; bool card = false, composite = false; };
    std::map<long long, PartInfo> parts;
    // 짝 읽기 — 제목(빈 줄도 제목) 다음의 첫 「PID 가 양수인 줄」 이 카드다(리더 parsePartSection 과 같은 규칙 — 카드 뒤 떠돌이 빈 줄 · 글 줄은
    //   건너뛴다 · 검토 D15 — 예전엔 줄 둘씩 잘라 modelmeta parts[] 와 레시피가 한 JSON 안에서 갈렸다). 변형은 카드 뒤에 옵션 카드가 붙는다
    //   (Vol_I *PART Card 3 ~ 11 — INERTIA 셋(IRCS = 1 이면 넷) · REPOSITION · CONTACT · PRINT · ATTACHMENT_NODES · FIELD 하나씩 · AVERAGED 없음)
    auto isCard = [&](size_t li, int w) {
        bool ok = false;
        return intField(L[li], w, 0, ok) > 0 && ok;
    };
    auto readParts = [&](const std::vector<size_t>& d, int w, const std::string& kw) {
        const bool inertia = has(kw, "_INERTIA");
        const int fixedExtra = (has(kw, "_REPOSITION") ? 1 : 0) + (has(kw, "_CONTACT") ? 1 : 0) + (has(kw, "_PRINT") ? 1 : 0) +
                               (has(kw, "_ATTACHMENT_NODES") ? 1 : 0) + (has(kw, "_FIELD") ? 1 : 0);
        std::vector<std::pair<size_t, size_t>> got;   // (제목 줄 · 카드 줄)
        size_t k = 0;
        while (k < d.size()) {
            size_t j = k + 1;
            while (j < d.size() && !isCard(d[j], w)) ++j;
            if (j >= d.size()) break;
            got.push_back({d[k], d[j]});
            int extra = fixedExtra;
            if (inertia) {
                extra += 3;
                bool ok = false;
                if (j + 1 < d.size() && intField(L[d[j + 1]], w, 4, ok) == 1 && ok) ++extra;   // Card 3 의 IRCS = 1 이면 Card 6 이 따른다
            }
            k = j + 1 + static_cast<size_t>(extra);
        }
        // INERTIA 의 Card 6 은 IRCS = 0 이어도 올 수 있다(Vol_I 「optional unless IRCS = 1」) — 셈이 블록 끝에 딱 맞지 않으면 첫 파트만 믿는다
        if (inertia && got.size() > 1 && k != d.size()) got.resize(1);
        return got;
    };
    for (size_t i = 0; i < L.size(); ++i) {
        if (!cardcut::isKeywordLine(L[i])) continue;
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(L[i]));
        const bool plain = kw == "*PART" || kw == "*PART_TITLE";
        const bool composite = starts(kw, "*PART_COMPOSITE");
        const bool variant = !composite && (starts(kw, "*PART_INERTIA") || starts(kw, "*PART_CONTACT") || starts(kw, "*PART_AVERAGED") ||
                                            starts(kw, "*PART_PRINT") || starts(kw, "*PART_REPOSITION") || starts(kw, "*PART_ATTACHMENT_NODES") ||
                                            starts(kw, "*PART_FIELD"));
        if (!plain && !composite && !variant) continue;
        const auto d = dataOf(L, i);
        const int w = w10(i);
        std::vector<std::pair<size_t, size_t>> pairs;
        if (composite) {   // 층 카드가 블록 끝까지 — 첫 파트만(그 뒤 줄은 층이다)
            const size_t c = d.size() >= 3 && deckscan::upper(deckscan::trim(L[d[1]])).rfind("OPTCARD", 0) == 0 ? 2 : 1;   // OPTCARD 줄은 제목과 PID 줄 사이에 온다
            if (d.size() > c && isCard(d[c], w)) pairs.push_back({d[0], d[c]});
        } else {
            pairs = readParts(d, w, kw);
        }
        for (const auto& [tl, cl] : pairs) {
            bool ok = false;
            const long long pid = intField(L[cl], w, 0, ok);
            PartInfo& pi = parts[pid];
            pi.title = deckscan::trim(L[tl]);
            pi.card = true;
            pi.composite = composite;
            if (!composite) {
                bool o1 = false, o2 = false;
                pi.secid = intField(L[cl], w, 1, o1);
                pi.mid = intField(L[cl], w, 2, o2);
            }
        }
    }
    // 요소의 PID(격자 · 격자 밖) — *PART 카드가 없는 PID 도 줄을 낸다
    // 절점 → 그 절점을 쓰는 **격자** 요소(솔리드 · 셸 · 두께 셸)의 PID(같은 PID 는 한 번). 격자 밖 요소(보 · 이산 · 질량)는 연결 그 자체라 주인으로
    // 세지 않는다 — 접촉 면 · CNRB 고리 · 제약 절점이 「어느 파트의 것인가」 를 물을 때 볼트 보 · 용접 보가 끼지 않게
    std::unordered_map<int, std::vector<int>> nodeOwners;
    auto own = [&](int n, int pid) {
        auto& v = nodeOwners[n];
        if (std::find(v.begin(), v.end(), pid) == v.end()) v.push_back(pid);
    };
    for (const auto& [eid, e] : mesh.elements) {
        (void)eid;
        parts.emplace(e.partId, PartInfo{});
        mesh.forEachElementNode(e, [&](int n) { own(n, e.partId); });
    }
    std::vector<NonGridElementCard> aux;
    forEachNonGridElementCard(L, [&](const NonGridElementCard& c) {
        if (!c.known) return;
        aux.push_back(c);
        if (c.pid > 0) parts.emplace(c.pid, PartInfo{});
    });
    auto ownersOf = [&](const std::vector<int>& ns) {
        std::set<long long> s;
        for (int n : ns)
            if (auto it = nodeOwners.find(n); it != nodeOwners.end()) s.insert(it->second.begin(), it->second.end());
        return s;
    };

    // ── 섹션 — SECID → (족 낱말 · ELFORM · 셸 두께 T1 ~ T4) ──
    struct Sec { std::string word; long long elform = 0; bool hasElform = false; double t[4] = {0, 0, 0, 0}; bool tRead[4] = {false, false, false, false}; int defs = 0; };
    std::map<long long, Sec> secs;
    for (const auto& [sid, card1s] : secDefs) {
        if (card1s.empty()) continue;
        Sec& s = secs[sid];
        s.defs = static_cast<int>(card1s.size());
        const size_t c1 = card1s.front();
        const size_t kwl = keywordAbove(L, c1);
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(L[kwl]));
        s.word = sectionWord(kw);
        const int w = w10(kwl);
        s.elform = intField(L[c1], w, 1, s.hasElform);
        if (s.word == "shell") {
            size_t c2 = c1 + 1;
            while (c2 < L.size() && cardcut::isCommentLine(L[c2])) ++c2;
            if (c2 < L.size() && !cardcut::isKeywordLine(L[c2])) {
                const auto f = cardcut::cut(L[c2], w).f;
                for (size_t k = 0; k < 4 && k < f.size(); ++k) {
                    const std::string t = deckscan::trim(f[k]);
                    if (t.empty()) continue;
                    double v = 0;
                    if (carryover::realField(t, v)) { s.t[k] = v; s.tRead[k] = true; }
                }
            }
        }
    }
    // ── 재질 — MID → 키워드(`*` · `_TITLE` 뗌) · 정의 수 ──
    std::map<long long, std::pair<std::string, int>> mats;
    {
        const auto ms = matids::scan(L);
        for (const auto& [mid, defs] : ms.defs) {
            const auto& blk = ms.blocks[defs.front().first];
            std::string kw = deckscan::kwBare(deckscan::keywordToken(L[blk.keyword]));
            if (kw.size() > 6 && kw.compare(kw.size() - 6, 6, "_TITLE") == 0) kw.resize(kw.size() - 6);
            if (!kw.empty() && kw[0] == '*') kw.erase(0, 1);
            mats[mid] = {kw, static_cast<int>(defs.size())};
        }
    }
    // 요소마다 두께를 싣는 셸의 PID
    std::set<long long> elemThick;
    forEachGridCard(L, mesh, [&](const GridCard& c) {
        if (c.family != ElemFamily::SHELL || !c.thicknessCard) return;
        for (const double t : shellCardThickness(L, c))
            if (t != 0.0) { elemThick.insert(deckscan::fieldInt(c.f, 1)); break; }
    });

    // ── 줄 — 섹션 · 두께 · 재질 · null 까닭 ──
    std::map<long long, PartDeck> rows;
    for (const auto& [pid, pi] : parts) {
        PartDeck& r = rows[pid];
        r.pid = pid;
        r.title = pi.title;
        if (!pi.card) {
            for (const char* k : {"secid", "section", "t_mm", "mid", "mat"}) r.nullWhy[k] = "no_part_card";
            continue;
        }
        if (pi.composite) {
            for (const char* k : {"secid", "section", "t_mm", "mid", "mat"}) r.nullWhy[k] = "composite";
            continue;
        }
        r.hasSecid = pi.secid > 0;
        r.secid = pi.secid;
        r.hasMid = pi.mid > 0;
        r.mid = pi.mid;
        if (!r.hasSecid) r.nullWhy["secid"] = "no_section";
        if (!r.hasMid) r.nullWhy["mid"] = "no_material";
        auto si = secs.find(pi.secid);
        if (si == secs.end()) {
            r.nullWhy["section"] = "no_section";
            r.nullWhy["t_mm"] = "no_section";
        } else if (si->second.defs > 1) {
            r.nullWhy["section"] = "duplicate_section";
            r.nullWhy["t_mm"] = "duplicate_section";
        } else {
            const Sec& s = si->second;
            r.section = s.word;
            if (s.word != "shell") r.nullWhy["t_mm"] = "not_shell";
            else if (!s.tRead[0] || s.t[0] == 0) r.nullWhy["t_mm"] = "no_thickness";
            else {
                bool same = true;
                for (int k = 1; k < 4; ++k)
                    if (s.tRead[k] && s.t[k] != 0 && s.t[k] != s.t[0]) same = false;   // 0 · 빈 칸은 T1(Vol_I *SECTION_SHELL)
                if (!same) r.nullWhy["t_mm"] = "varying_thickness";
                else if (elemThick.count(pid)) r.nullWhy["t_mm"] = "element_thickness";
                else { r.hasT = true; r.t = s.t[0]; }
            }
        }
        auto mi = mats.find(pi.mid);
        if (mi == mats.end()) r.nullWhy["mat"] = "no_material";
        else if (mi->second.second > 1) r.nullWhy["mat"] = "duplicate_material";
        else r.mat = mi->second.first;
    }

    // ── 접촉 — 면마다 PID 로 푼다(세트는 정본 해석기) ──
    auto sets = ct_parseSets(L);
    ct_resolveSetRanges(sets, mesh);
    std::vector<long long> allPids;
    for (const auto& kv : rows) allPids.push_back(kv.first);
    const auto contacts = ct_parseContacts(L);
    // 접촉 번호 — `_ID` 의 CID, 없으면 가장 큰 CID 뒤로 덱 차례(1-기반 — CID 가 없는 덱은 덱 차례 그대로). 예전엔 덱 차례가 다른 접촉의 CID 와
    //   부딪혀 두 접촉이 한 번호였다(tie 연결의 열쇠도 겹쳤다 — 검토 D15)
    long long maxCid = 0;
    std::vector<long long> noCidRank(contacts.size(), 0);
    {
        long long rank = 0;
        for (const auto& c : contacts)
            if (c.hasId && c.idCid > 0) maxCid = std::max<long long>(maxCid, c.idCid);
        for (size_t k = 0; k < contacts.size(); ++k)
            if (!(contacts[k].hasId && contacts[k].idCid > 0)) noCidRank[k] = ++rank;
    }
    std::map<long long, std::vector<long long>> tiedContactPids;   // TIED 접촉 → 두 면의 PID(연결 tie)
    for (size_t k = 0; k < contacts.size(); ++k) {
        const ContactDef& c = contacts[k];
        const long long id = c.hasId && c.idCid > 0 ? c.idCid : maxCid + noCidRank[k];
        std::string type = c.type;
        for (const char* suf : {"_MPP", "_ID", "_TITLE"})
            if (type.size() > std::string(suf).size() && type.compare(type.size() - std::string(suf).size(), std::string::npos, suf) == 0)
                type.resize(type.size() - std::string(suf).size());
        const bool single = has(type, "SINGLE_SURFACE") || type == "AUTOMATIC_GENERAL" || starts(type, "AUTOMATIC_GENERAL_");
        const bool tied = has(type, "TIED");
        if (c.cardLine[0] < 0) {
            out.unresolved.push_back({"contact", c.fullKeyword, id, "", "Card 1 이 없다", c.index});
            continue;
        }
        std::set<long long> both;
        for (int sd = 0; sd < 2; ++sd) {
            const int sid = sd == 0 ? c.ssid : c.msid, st = sd == 0 ? c.sstyp : c.mstyp;
            const char* side = sd == 0 ? "slave" : "master";
            if (sd == 1 && (single || (sid == 0 && st != 5))) continue;   // 단일면 · 빈 SURFB
            std::set<long long> pids;
            const char* via = viaOf(st);
            bool hasSet = false;
            if (!via) {
                out.unresolved.push_back({"contact", c.fullKeyword, id, side, "STYP " + std::to_string(st) + " 은 파트로 풀지 않는다", c.index});
                continue;
            }
            if (st == 5 || (sd == 0 && sid == 0 && single)) {   // 모든 파트(단일면의 SURFA 0 도 — Vol_I *CONTACT SURFA)
                via = "all";
                pids.insert(allPids.begin(), allPids.end());
            } else if (st == 3) {
                if (sid > 0 && !rows.count(sid)) {   // 접촉 쌍 표는 그 번호를 제목 없는 파트로 적을 뿐이라 여기서 말한다(2026-12-25)
                    out.unresolved.push_back({"contact", c.fullKeyword, id, side, "덱에 없는 파트 " + std::to_string(sid), c.index});
                    continue;
                }
                pids.insert(sid);
            } else {
                hasSet = true;
                const char* tname = st == 0 ? "SEGMENT" : st == 1 ? "SHELL" : st == 4 ? "NODE" : "PART";
                const SetMembers m = ct_setMembers(sets, sid, tname);
                if (!m.found || !m.resolved) {
                    out.unresolved.push_back({"contact", c.fullKeyword, id, side,
                                              std::string(tname) + " 세트 " + std::to_string(sid) + " — " + (m.found ? m.why : std::string("덱에 없다")), c.index});
                    continue;
                }
                if (st == 2) pids.insert(m.ids.begin(), m.ids.end());
                else if (st == 6) {
                    pids.insert(allPids.begin(), allPids.end());
                    for (int v : m.ids) pids.erase(v);
                } else if (st == 1) {
                    for (int e : m.ids)
                        if (auto it = mesh.elements.find(e); it != mesh.elements.end()) pids.insert(it->second.partId);
                } else if (st == 4) {
                    const auto o = ownersOf(std::vector<int>(m.ids.begin(), m.ids.end()));
                    pids.insert(o.begin(), o.end());
                } else {   // 세그먼트 — 네 절점을 모두 쓰는 격자 요소의 PID(그 면을 가진 파트 · 여럿이면 모두)
                    for (const auto& g : m.segments) {
                        std::set<long long> common;
                        bool first = true;
                        for (int n : g) {
                            if (n <= 0) continue;
                            const auto o = ownersOf({n});
                            if (first) { common = o; first = false; continue; }
                            std::set<long long> keep;
                            for (long long p : common)
                                if (o.count(p)) keep.insert(p);
                            common.swap(keep);
                        }
                        pids.insert(common.begin(), common.end());
                    }
                }
            }
            for (long long p : pids) {
                auto it = rows.find(p);
                if (it == rows.end()) continue;
                Contact ct;
                ct.id = id;
                ct.type = type;
                ct.side = side;
                ct.via = via;
                ct.hasSet = hasSet;
                ct.set = hasSet ? sid : 0;
                ct.index = c.index;
                it->second.contacts.push_back(ct);
                both.insert(p);
            }
        }
        if (tied) tiedContactPids[id].assign(both.begin(), both.end());
    }

    // ── 연결 — 덱 키워드 족마다 그 연결이 닿은 PID 를 센다(사용자 결정 12-12 묻는 것 3) ──
    std::map<long long, std::map<std::string, std::pair<long long, std::set<std::string>>>> conn;   // PID → 낱말 → (수, rule)
    auto add = [&](long long pid, const std::string& type, const std::string& rule, long long n = 1) {
        if (!rows.count(pid)) return;
        auto& c = conn[pid][type];
        c.first += n;
        c.second.insert(rule);
    };
    auto partOfSec = [&](long long pid) -> const Sec* {
        auto r = rows.find(pid);
        if (r == rows.end() || !r->second.hasSecid) return nullptr;
        auto s = secs.find(r->second.secid);
        return s == secs.end() ? nullptr : &s->second;
    };
    auto matOf = [&](long long pid) {
        auto r = rows.find(pid);
        return r == rows.end() ? std::string() : r->second.mat;
    };
    // CNRB — 맨 키워드는 줄마다 정의 하나(PID CID NSID PNODE … — Vol_I 61032). 옵션(_SPC · _INERTIA · _TITLE …)은 카드 수가 달라 PID 로 나누지 않는다
    struct Cnrb { size_t line = 0; std::vector<int> nodes; };
    std::vector<Cnrb> cnrbs;
    std::unordered_map<int, std::vector<size_t>> cnrbOfNode;   // 절점 → 그 절점을 담은 CNRB(차례)
    for (size_t i = 0; i < L.size(); ++i) {
        if (!cardcut::isKeywordLine(L[i])) continue;
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(L[i]));
        if (!starts(kw, "*CONSTRAINED_NODAL_RIGID_BODY")) continue;
        if (kw != "*CONSTRAINED_NODAL_RIGID_BODY") {
            out.unresolved.push_back({"connection", kw, 0, "", "옵션이 붙은 CNRB 는 카드 세트 길이가 달라 정의를 가르지 않는다"});
            continue;
        }
        const int w = w10(i);
        for (size_t d : dataOf(L, i)) {
            bool ok = false;
            const long long nsid = intField(L[d], w, 2, ok);
            Cnrb cn;
            cn.line = d;
            if (ok && nsid > 0) {
                const SetMembers m = ct_setMembers(sets, static_cast<int>(nsid), "NODE");
                if (!m.found || !m.resolved) {
                    out.unresolved.push_back({"connection", kw, 0, "", "CNRB 의 절점 세트 " + std::to_string(nsid) + " — " + (m.found ? m.why : std::string("덱에 없다"))});
                    continue;
                }
                cn.nodes.assign(m.ids.begin(), m.ids.end());
            }
            bool okp = false;
            const long long pnode = intField(L[d], w, 3, okp);
            if (okp && pnode != 0) cn.nodes.push_back(static_cast<int>(std::llabs(pnode)));   // 음수로 적은 PNODE 도 그 절점이다
            for (int n : cn.nodes) cnrbOfNode[n].push_back(cnrbs.size());
            cnrbs.push_back(cn);
        }
    }
    std::set<size_t> boltCnrbs;
    // 격자 밖 요소 — 보(점용접 보 · 스프링 보 · 볼트) · 이산 · 질량
    for (const auto& c : aux) {
        if (starts(c.keyword, "*ELEMENT_BEAM")) {
            if (c.nodes.size() < 2 || c.pid <= 0) continue;
            const Sec* s = partOfSec(c.pid);
            const std::string mat = matOf(c.pid);
            if ((s && s->word == "beam" && s->hasElform && s->elform == 9) || isSpotweldMat(mat)) {
                add(c.pid, "spotweld_beam", "보 요소(*ELEMENT_BEAM) — 보 섹션 ELFORM 9 · 재질 *MAT_SPOTWELD(*MAT_100)");
                continue;
            }
            if (s && s->word == "beam" && s->hasElform && s->elform == 6) {
                add(c.pid, "discrete", "스프링 보(보 섹션 ELFORM 6) — 그 요소와 두 끝 절점의 파트");
                for (long long p : ownersOf({c.nodes[0], c.nodes[1]}))
                    if (p != c.pid) add(p, "discrete", "스프링 보(보 섹션 ELFORM 6) — 그 요소와 두 끝 절점의 파트");
                continue;
            }
            auto a = cnrbOfNode.find(c.nodes[0]), b = cnrbOfNode.find(c.nodes[1]);
            if (a != cnrbOfNode.end() && b != cnrbOfNode.end()) {
                const size_t ca = a->second.front(), cb = b->second.front();
                if (ca == cb) continue;   // 한 CNRB 안의 보 — 잇는 것이 아니다
                boltCnrbs.insert(ca);
                boltCnrbs.insert(cb);
                const std::string rule = "보 요소의 두 끝이 각각 *CONSTRAINED_NODAL_RIGID_BODY 에 든다(볼트 — 보 + CNRB 둘)";
                add(c.pid, "bolt_beam_cnrb", rule);
                std::vector<int> ring = cnrbs[ca].nodes;
                ring.insert(ring.end(), cnrbs[cb].nodes.begin(), cnrbs[cb].nodes.end());
                for (long long p : ownersOf(ring))
                    if (p != c.pid) add(p, "bolt_beam_cnrb", rule);
            }
        } else if (starts(c.keyword, "*ELEMENT_DISCRETE")) {
            const std::string rule = "*ELEMENT_DISCRETE — 그 요소와 두 끝 절점의 파트";
            if (c.pid > 0) add(c.pid, "discrete", rule);
            for (long long p : ownersOf(c.nodes))
                if (p != c.pid) add(p, "discrete", rule);
        } else if (starts(c.keyword, "*ELEMENT_MASS")) {
            for (long long p : ownersOf(c.nodes))
                if (p != c.pid) add(p, "mass", "*ELEMENT_MASS — 절점 질량(그 절점의 파트)");
        }
    }
    for (size_t k = 0; k < cnrbs.size(); ++k) {
        if (boltCnrbs.count(k)) continue;
        for (long long p : ownersOf(cnrbs[k].nodes)) add(p, "cnrb", "*CONSTRAINED_NODAL_RIGID_BODY — 절점 세트 · PNODE 가 이 PID 절점을 담는다");
    }
    // 솔리드 점용접 덩어리 · 점착 요소 — 섹션 · 재질로 가른 PID 의 솔리드
    {
        std::map<long long, std::vector<const Element*>> weldSolids, cohesive;
        for (const auto& [eid, e] : mesh.elements) {
            (void)eid;
            if (e.type == ElementType::QUAD4 || mesh.thickShellIds.count(e.id)) continue;
            const Sec* s = partOfSec(e.partId);
            if (isSpotweldMat(matOf(e.partId))) weldSolids[e.partId].push_back(&e);
            else if (s && s->word == "solid" && s->hasElform && (s->elform == 19 || s->elform == 20)) cohesive[e.partId].push_back(&e);
        }
        for (const auto& [pid, es] : weldSolids) {   // 이어진 묶음(절점을 나눠 쓰는 솔리드끼리) 하나가 용접 하나
            std::unordered_map<int, size_t> root;
            std::vector<size_t> parent(es.size());
            for (size_t k = 0; k < es.size(); ++k) parent[k] = k;
            std::function<size_t(size_t)> find = [&](size_t x) { return parent[x] == x ? x : parent[x] = find(parent[x]); };
            for (size_t k = 0; k < es.size(); ++k)
                mesh.forEachElementNode(*es[k], [&](int n) {
                    auto it = root.find(n);
                    if (it == root.end()) root.emplace(n, k);
                    else parent[find(k)] = find(it->second);
                });
            std::set<size_t> groups;
            for (size_t k = 0; k < es.size(); ++k) groups.insert(find(k));
            add(pid, "spotweld_solid", "솔리드 점용접 덩어리 — 재질 *MAT_SPOTWELD(*MAT_100) 인 솔리드를 이어진 묶음으로 셈", static_cast<long long>(groups.size()));
        }
        for (const auto& [pid, es] : cohesive) {
            const std::string rule = "점착 요소(솔리드 섹션 ELFORM 19 · 20) — 그 요소와 절점을 나눠 쓰는 파트";
            add(pid, "adhesive", rule, static_cast<long long>(es.size()));
            std::map<long long, long long> touch;
            for (const Element* e : es) {
                std::set<long long> ps;
                mesh.forEachElementNode(*e, [&](int n) {
                    if (auto it = nodeOwners.find(n); it != nodeOwners.end())
                        for (int p : it->second)
                            if (p != pid) ps.insert(p);
                });
                for (long long p : ps) ++touch[p];
            }
            for (const auto& [p, n] : touch) add(p, "adhesive", rule, n);
        }
    }
    // 제약 카드 — 맨 키워드만 칸 자리를 안다(옵션이 붙으면 카드 세트가 달라 목록 unresolved 로)
    for (size_t i = 0; i < L.size(); ++i) {
        if (!cardcut::isKeywordLine(L[i])) continue;
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(L[i]));
        if (!starts(kw, "*CONSTRAINED_") || starts(kw, "*CONSTRAINED_NODAL_RIGID_BODY")) continue;
        const int w = w10(i);
        const auto data = dataOf(L, i);
        auto ints = [&](size_t d, std::initializer_list<size_t> idx) {
            std::vector<int> v;
            for (size_t q : idx) {
                bool ok = false;
                const long long x = intField(L[d], w, q, ok);
                if (ok && x > 0) v.push_back(static_cast<int>(x));
            }
            return v;
        };
        auto setNodes = [&](long long nsid, std::vector<int>& ns) {
            const SetMembers m = ct_setMembers(sets, static_cast<int>(nsid), "NODE");
            if (!m.found || !m.resolved) {
                out.unresolved.push_back({"connection", kw, 0, "", "절점 세트 " + std::to_string(nsid) + " — " + (m.found ? m.why : std::string("덱에 없다"))});
                return false;
            }
            ns.insert(ns.end(), m.ids.begin(), m.ids.end());
            return true;
        };
        if (kw == "*CONSTRAINED_SPOTWELD") {   // N1 N2 SN SS N M TF EP — 줄마다 하나(Vol_I *CONSTRAINED_SPOTWELD)
            for (size_t d : data)
                for (long long p : ownersOf(ints(d, {0, 1})))
                    add(p, "spotweld_constraint", "*CONSTRAINED_SPOTWELD — 두 절점이 이 PID 요소에 있다");
        } else if (kw == "*CONSTRAINED_GENERALIZED_WELD_SPOT") {   // Card 1 NSID … · Card 2 — 둘씩
            for (size_t k = 0; k + 1 < data.size(); k += 2) {
                bool ok = false;
                const long long nsid = intField(L[data[k]], w, 0, ok);
                std::vector<int> ns;
                if (ok && nsid > 0 && setNodes(nsid, ns))
                    for (long long p : ownersOf(ns)) add(p, "spotweld_constraint", "*CONSTRAINED_GENERALIZED_WELD_SPOT — 절점 세트가 이 PID 요소에 있다");
            }
        } else if (kw == "*CONSTRAINED_RIGID_BODIES") {   // PIDL PIDC IFLAG — 줄마다 하나
            for (size_t d : data)
                for (int p : ints(d, {0, 1})) add(p, "rigid_merge", "*CONSTRAINED_RIGID_BODIES — 주 · 종 강체 파트");
        } else if (kw == "*CONSTRAINED_EXTRA_NODES_NODE" || kw == "*CONSTRAINED_EXTRA_NODES_SET") {   // PID NID(NSID) IFLAG
            const bool set = kw == "*CONSTRAINED_EXTRA_NODES_SET";
            for (size_t d : data) {
                const auto v = ints(d, {0, 1});
                if (v.size() < 2) continue;
                std::vector<int> ns;
                if (set) { if (!setNodes(v[1], ns)) continue; }
                else ns.push_back(v[1]);
                const std::string rule = "*CONSTRAINED_EXTRA_NODES — 강체 파트와 그에 더한 절점의 파트";
                add(v[0], "extra_nodes", rule);
                for (long long p : ownersOf(ns))
                    if (p != v[0]) add(p, "extra_nodes", rule);
            }
        } else if (kw == "*CONSTRAINED_TIED_NODES_FAILURE") {   // NSID ETA EPS — 줄마다 하나
            for (size_t d : data) {
                const auto v = ints(d, {0});
                std::vector<int> ns;
                if (!v.empty() && setNodes(v[0], ns))
                    for (long long p : ownersOf(ns)) add(p, "tie", "*CONSTRAINED_TIED_NODES_FAILURE — 절점 세트가 이 PID 절점을 묶는다");
            }
        } else if (starts(kw, "*CONSTRAINED_JOINT_") && !has(kw, "_ID") && !has(kw, "_LOCAL") && !has(kw, "_FAILURE") && !has(kw, "STIFFNESS")) {
            for (size_t d : data)   // N1 ~ N6 RPS DAMP — 맨 키워드는 줄마다 하나(Vol_I *CONSTRAINED_JOINT)
                for (long long p : ownersOf(ints(d, {0, 1, 2, 3, 4, 5}))) add(p, "other", kw + " — 관절 절점이 이 PID 요소에 있다");
        } else {   // 그 밖의 *CONSTRAINED_* — PID 로 나누지 못한다고 말한다(검토 D11 — 예전엔 아는 아홉 꼴 밖은 connections 에도 unresolved 에도 없었다)
            out.unresolved.push_back({"connection", kw, 0, "", "그 꼴의 칸 자리를 PID 로 나누지 않는다(옵션 · 카드 세트 길이 · 읽지 않는 꼴)"});
        }
    }
    for (const auto& [id, pids] : tiedContactPids) {
        (void)id;
        for (long long p : pids) add(p, "tie", "*CONTACT_*TIED* — 묶는 접촉의 두 면");
    }
    // 질량 얹기(파트 · 파트 세트) — ID ADDMASS FINMASS LCID MWD(Vol_I 160154 · 요소가 아니어서 걸음이 넘긴다)
    for (size_t i = 0; i < L.size(); ++i) {
        if (!cardcut::isKeywordLine(L[i])) continue;
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(L[i]));
        if (!starts(kw, "*ELEMENT_MASS_PART")) continue;
        const bool set = has(kw, "_SET");
        const size_t iw = static_cast<size_t>(keywordFieldWidth(L[i], deckFw));   // ID 는 정수 칸 하나(표준 8 · i10 10)
        for (size_t d : dataOf(L, i)) {
            const size_t comma = L[d].find(',');
            long long id = 0;
            if (!carryover::integralField(deckscan::trim(comma != std::string::npos ? L[d].substr(0, comma) : L[d].substr(0, std::min(iw, L[d].size()))), id) ||
                id <= 0)
                continue;
            const std::string rule = "*ELEMENT_MASS_PART — 파트(세트)에 질량을 얹는다";
            if (!set) { add(id, "mass", rule); continue; }
            const SetMembers m = ct_setMembers(sets, static_cast<int>(id), "PART");
            if (!m.found || !m.resolved) {
                out.unresolved.push_back({"connection", kw, 0, "", "파트 세트 " + std::to_string(id) + " — " + (m.found ? m.why : std::string("덱에 없다"))});
                continue;
            }
            for (int p : m.ids) add(p, "mass", rule);
        }
    }
    for (auto& [pid, types] : conn) {
        for (auto& [type, cr] : types) {
            Connection c;
            c.type = type;
            c.count = cr.first;
            for (const auto& r : cr.second) c.rule += (c.rule.empty() ? "" : " · ") + r;
            rows[pid].connections.push_back(c);
        }
    }
    for (auto& kv : rows) out.parts.push_back(std::move(kv.second));
    return out;
}

std::string toJson(const DeckHalf& d, const std::string& deckSha256, const std::string& deckBy,
                   const std::function<std::string(const std::string&)>& quote) {
    const auto q = [&](const std::string& s) { return quote ? quote(s) : recipe::q(s); };
    std::ostringstream o;
    o << "{\"format\": \"hwax-modeling-recipe\", \"version\": 1, \"deck_sha256\": " << (deckSha256.empty() ? std::string("null") : q(deckSha256)) << ",\n";
    o << " \"deck\": {\"from\": \"own_deck\", \"always_null\": {}, \"unresolved\": [";
    for (size_t k = 0; k < d.unresolved.size(); ++k) {
        const auto& u = d.unresolved[k];
        o << (k ? ", " : "") << "{\"what\": " << q(u.what) << ", \"keyword\": " << q(u.keyword);
        if (u.what == "contact") o << ", \"id\": " << u.id << ", \"side\": " << (u.side.empty() ? "null" : q(u.side));
        o << ", \"why\": " << q(u.why) << "}";
    }
    o << "]},\n \"parts\": [";
    for (size_t k = 0; k < d.parts.size(); ++k) {
        const auto& p = d.parts[k];
        o << (k ? ",\n  " : "\n  ") << "{\"pid\": " << p.pid << ", \"title\": " << q(p.title) << ", \"deck\": {";
        o << "\"secid\": " << (p.hasSecid ? std::to_string(p.secid) : "null") << ", \"section\": " << (p.section.empty() ? "null" : q(p.section))
          << ", \"t_mm\": " << (p.hasT ? num(p.t) : "null") << ", \"mid\": " << (p.hasMid ? std::to_string(p.mid) : "null")
          << ", \"mat\": " << (p.mat.empty() ? "null" : q(p.mat)) << ", \"contacts\": [";
        for (size_t c = 0; c < p.contacts.size(); ++c) {
            const auto& x = p.contacts[c];
            o << (c ? ", " : "") << "{\"id\": " << x.id << ", \"type\": " << q(x.type) << ", \"side\": " << q(x.side) << ", \"via\": " << q(x.via)
              << ", \"set\": " << (x.hasSet ? std::to_string(x.set) : "null") << "}";
        }
        o << "], \"connections\": [";
        for (size_t c = 0; c < p.connections.size(); ++c) {
            const auto& x = p.connections[c];
            o << (c ? ", " : "") << "{\"type\": " << q(x.type) << ", \"count\": " << x.count << ", \"rule\": " << q(x.rule) << "}";
        }
        o << "], \"origin\": \"machine\", \"null_why\": {";
        size_t n = 0;
        for (const auto& [f, w] : p.nullWhy) o << (n++ ? ", " : "") << q(f) << ": " << q(w);
        o << "}}}";
    }
    o << (d.parts.empty() ? "]" : "\n ]") << ",\n \"source\": {\"deck_by\": " << q(deckBy) << "}}\n";
    return o.str();
}

// Python json.dumps(ensure_ascii=False) 의 글자 꼴 — `"` · `\` · 제어 글자만 벗기고 나머지 바이트는 그대로
static std::string pyQuote(const std::string& s) {
    std::string o = "\"";
    for (const char ch : s) {
        const unsigned char c = static_cast<unsigned char>(ch);
        switch (c) {
            case '"': o += "\\\""; break;
            case '\\': o += "\\\\"; break;
            case '\n': o += "\\n"; break;
            case '\r': o += "\\r"; break;
            case '\t': o += "\\t"; break;
            case '\b': o += "\\b"; break;
            case '\f': o += "\\f"; break;
            default:
                if (c < 0x20) {
                    char b[8];
                    std::snprintf(b, sizeof b, "\\u%04x", c);
                    o += b;
                } else {
                    o += ch;
                }
        }
    }
    return o + "\"";
}

std::string closureFingerprint(const std::string& mainName, const std::string& mainSha256, const std::vector<ClosureFile>& includes) {
    std::string doc = "{\"includes\":[";
    for (size_t k = 0; k < includes.size(); ++k)
        doc += (k ? "," : "") + std::string("{\"relpath\":") + pyQuote(includes[k].relpath) + ",\"sha256\":" + pyQuote(includes[k].sha256) + "}";
    doc += "],\"main\":{\"name\":" + pyQuote(mainName) + ",\"sha256\":" + pyQuote(mainSha256) + "}}";
    return util::sha256Hex(doc);
}

}  // namespace recipe
}  // namespace KooRemapper
