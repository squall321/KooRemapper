// 파트 카드 걸음 · 재질 밀도 · 층 파트 · 파트마다의 상자와 질량 구현
#include "parser/PartCards.h"

#include "assembly/ModelAssembler.h"   // forEachElementCard · sectionDefinitionLines — 요소 카드 걸음 · 섹션 묶음 정본
#include "core/Mesh.h"
#include "parser/CardCut.h"
#include "parser/DeckScan.h"
#include "parser/IncludeClosure.h"
#include "parser/MaterialIds.h"

#include <algorithm>
#include <cmath>
#include <functional>
#include <unordered_map>

namespace KooRemapper {
namespace part_cards {

namespace {

// 칸을 끝까지 실수로 읽는다(빈 칸 · &변수 · 글자는 거짓)
bool realAt(const std::vector<std::string>& f, size_t k, double& v) { return k < f.size() && cards::wholeReal(f[k], v); }

double cell(const std::vector<std::string>& f, size_t k) {
    double v = 0;
    return realAt(f, k, v) ? v : 0.0;
}

// 넓이당 비구조 질량 칸(MAREA) — 빈 칸은 0, 수가 아니면 NaN(질량을 모른다)
double massPerArea(const std::vector<std::string>& f, size_t k) {
    double v = 0;
    if (k >= f.size() || deckscan::trim(f[k]).empty()) return 0;
    return realAt(f, k, v) ? v : std::nan("");
}

struct V { double x = 0, y = 0, z = 0; };
V sub(const V& a, const V& b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
V cross(const V& a, const V& b) { return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x}; }
double dot(const V& a, const V& b) { return a.x * b.x + a.y * b.y + a.z * b.z; }

// 부피 — 8 절점(축퇴 꼴 포함)은 면마다 가운데로 가른 피라미드의 합(삼선형 육면체의 정확한 부피), 4 · 10 절점은 사면체. 그 밖은 -1
double volumeOf(const std::vector<V>& p) {
    if (p.size() == 4 || p.size() == 10) return std::fabs(dot(cross(sub(p[1], p[0]), sub(p[2], p[0])), sub(p[3], p[0]))) / 6.0;
    if (p.size() < 8) return -1;
    static const int F[6][4] = {{0, 3, 2, 1}, {4, 5, 6, 7}, {0, 1, 5, 4}, {1, 2, 6, 5}, {2, 3, 7, 6}, {3, 0, 4, 7}};
    double vol = 0;
    for (const auto& f : F) {
        V c;
        for (int k : f) { c.x += p[k].x / 4; c.y += p[k].y / 4; c.z += p[k].z / 4; }
        for (int k = 0; k < 4; ++k) vol += dot(cross(sub(p[f[k]], p[0]), sub(p[f[(k + 1) % 4]], p[0])), sub(c, p[0])) / 6.0;
    }
    return std::fabs(vol);
}

}  // namespace

void Box::add(const double p[3]) {
    for (int k = 0; k < 3; ++k) {
        lo[k] = any ? std::min(lo[k], p[k]) : p[k];
        hi[k] = any ? std::max(hi[k], p[k]) : p[k];
    }
    any = true;
}

// 리더가 물성을 읽는 재질은 몇 가지뿐이라 나머지는 질량이 비었다(2026-12-24). 구조 재질은 Card 1 의 둘째 칸이 RO 다
// (Vol II R16 의 카드 표 전수). 그렇지 않은 것만 뺀다 — 스프링 · 댐퍼 · 안전띠 · 가스 혼합 · 비국소 · 콘크리트 보강 · 복소 음향 · 밀도가 다른 자리에 있는 것(아래 kElsewhere).
std::map<int, Density> densities(const std::vector<std::string>& lines) {
    static const char* kNoRo[] = {"*MAT_SPRING", "*MAT_DAMPER", "*MAT_S0", "*MAT_S1", "*MAT_SEATBELT", "*MAT_B01", "*MAT_GAS_MIXTURE", "*MAT_148",
                                  "*MAT_ALE_GAS_MIXTURE", "*MAT_ALE_02", "*MAT_NONLOCAL", "*MAT_WINFRITH_CONCRETE_REINFORCEMENT",
                                  "*MAT_ACOUSTIC_COMPLEX"};
    // 밀도가 다른 카드에 있거나(섬유 · 기지 따로) 기본값에서 온다 — 둘째 칸은 다른 값이다(4A 의 MMOPT · 네브래스카 흙의 시간 환산)
    static const char* kElsewhere[] = {"*MAT_DMN_COMPOSITE_FRC", "*MAT_303", "*MAT_4A_MICROMEC", "*MAT_215", "*MAT_FHWA_SOIL_NEBRASKA", "*MAT_147_N"};
    // 셋째 칸이 ROFLG 인 코히시브 — 1 이면 RO 가 넓이당 밀도다(부피를 곱하면 틀린다)
    static const char* kRoFlag[] = {"*MAT_COHESIVE_", "*MAT_138", "*MAT_184", "*MAT_185", "*MAT_186", "*MAT_240", "*MAT_279", "*MAT_326"};
    auto any = [](const std::string& kw, const auto& list) {
        for (const char* k : list) if (kw.rfind(k, 0) == 0) return true;
        return false;
    };
    std::map<int, Density> out;
    for (const auto& b : matids::scan(lines).blocks) {
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(lines[b.keyword]));
        for (const auto& set : b.sets) {
            const auto ins = out.emplace(set.mid, Density{});
            if (set.mid <= 0 || !ins.second) continue;
            Density& d = ins.first->second;
            const auto f = cardcut::cut(lines[set.card1], b.width).f;
            double flag = 0;
            if (any(kw, kNoRo)) d.why = kw + " 에는 밀도 칸이 없다";
            else if (any(kw, kElsewhere)) d.why = kw + " 은 첫 카드의 둘째 칸이 밀도가 아니다";
            else if (!realAt(f, 1, d.rho)) { d.rho = 0; d.why = kw + " 의 RO 칸을 수로 읽지 못했다"; }
            else if (any(kw, kRoFlag) && realAt(f, 2, flag) && flag == 1) { d.rho = 0; d.why = kw + " 의 RO 가 넓이당 밀도다(ROFLG 1)"; }
        }
    }
    return out;
}

std::set<int> areaDensityParts(const std::vector<std::string>& lines) {
    std::set<int> out;
    const int deckFw = deckFieldWidth(lines);
    int w = 0, skip = 0;                                       // w — 카드 칸 폭(0 이면 그 블록이 아니다) · skip — 남은 제목 줄
    for (const auto& l : lines) {
        if (deckscan::isKeywordLine(l)) {
            const std::string kw = deckscan::kwBare(deckscan::keywordToken(l));
            skip = kw == "*MAT_ADD_COHESIVE_TITLE" ? 1 : 0;
            w = kw == "*MAT_ADD_COHESIVE" || skip ? (keywordFieldWidth(l, deckFw) >= 20 ? 20 : 10) : 0;
            continue;
        }
        if (!w || l.empty() || l[0] == '$') continue;
        if (skip) { --skip; continue; }
        const auto f = cardcut::cut(l, w).f;                   // PID ROFLG INTFAIL THICK UNIAX
        const int pid = deckscan::fieldInt(f, 0);
        if (pid > 0 && cell(f, 1) == 1) out.insert(pid);
    }
    return out;
}

// 카드 차례 — 제목 · (OPTCARD) · PID… · (_CONTACT 한 줄) · 층 줄이 다음 키워드까지(Vol_I *PART_COMPOSITE)
std::map<int, Layered> layeredParts(const std::vector<std::string>& lines, int deckWidth) {
    std::map<int, Layered> out;
    const int deckFw = deckWidth > 0 ? deckWidth : deckFieldWidth(lines);
    for (size_t i = 0; i < lines.size(); ++i) {
        if (!deckscan::isKeywordLine(lines[i])) continue;
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(lines[i]));
        if (kw.rfind("*PART_COMPOSITE", 0) != 0) continue;
        const int fw = keywordFieldWidth(lines[i], deckFw);
        std::vector<size_t> d;
        for (size_t j = i + 1; j < lines.size() && !deckscan::isKeywordLine(lines[j]); ++j)
            if (lines[j].empty() || lines[j][0] != '$') d.push_back(j);
        size_t c = 1;
        if (c < d.size() && deckscan::upper(deckscan::trim(lines[d[c]])).rfind("OPTCARD", 0) == 0) ++c;
        if (c >= d.size()) continue;
        const auto f = cardcut::cut(lines[d[c]], fw >= 20 ? 20 : 10).f;
        const int pid = deckscan::fieldInt(f, 0);
        if (pid <= 0 || out.count(pid)) continue;
        Layered& p = out[pid];
        p.title = deckscan::trim(lines[d[0]]);
        if (kw.find("_TSHELL") == std::string::npos) {   // 두께 셸은 두 칸이 비어 있다(Vol_I Card 3b)
            p.nloc = cell(f, 3);
            p.marea = massPerArea(f, 4);
        }
        if (kw.find("_CONTACT") != std::string::npos) ++c;
        for (size_t k = c + 1; k < d.size(); ++k)
            for (const auto& ply : compositePlies(lines[d[k]], fw, kw.find("_LONG") != std::string::npos)) p.plies.push_back(ply);
    }
    return out;
}

// 제목(빈 줄도 제목) 다음의 첫 「PID 가 양수인 줄」 이 카드다(리더 · 레시피 · 솔버 내보내기와 같은 규칙). 옵션 카드 수는 Vol_I *PART Card 3 ~ 11 —
// INERTIA 셋(IRCS = 1 이면 넷) · REPOSITION · CONTACT · PRINT · ATTACHMENT_NODES · FIELD 하나씩. fn(파트, 그 카드의 칸) — PID 가 `&변수` 면 pid 0 이다
static void walkParts(const std::vector<std::string>& lines, int deckWidth, const std::function<void(const Part&, const std::vector<std::string>&)>& fn) {
    const int deckFw = deckWidth > 0 ? deckWidth : deckFieldWidth(lines);
    for (size_t i = 0; i < lines.size(); ++i) {
        if (!deckscan::isKeywordLine(lines[i])) continue;
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(lines[i]));
        const bool layered = kw.rfind("*PART_COMPOSITE", 0) == 0;
        bool known = kw == "*PART" || kw == "*PART_TITLE" || layered;
        for (const char* o : {"*PART_INERTIA", "*PART_CONTACT", "*PART_AVERAGED", "*PART_PRINT", "*PART_REPOSITION", "*PART_ATTACHMENT_NODES", "*PART_FIELD"})
            known = known || kw.rfind(o, 0) == 0;
        if (!known) continue;
        const int w = keywordFieldWidth(lines[i], deckFw) >= 20 ? 20 : 10;
        std::vector<size_t> d;
        for (size_t j = i + 1; j < lines.size() && !deckscan::isKeywordLine(lines[j]); ++j)
            if (lines[j].empty() || lines[j][0] != '$') d.push_back(j);
        auto fields = [&](size_t li) { return cardcut::cut(lines[li], w).f; };
        Part p;
        p.kwLine = i;
        p.layered = layered;
        if (layered) {
            size_t c = 1;
            if (c < d.size() && deckscan::upper(deckscan::trim(lines[d[c]])).rfind("OPTCARD", 0) == 0) ++c;
            if (c >= d.size()) continue;
            const auto f = fields(d[c]);
            p.pid = deckscan::fieldInt(f, 0);
            p.hgid = deckscan::fieldInt(f, 5);
            p.title = d[0];
            p.card = d[c];
            p.last = d.back();
            p.name = deckscan::trim(lines[d[0]]);
            fn(p, f);
            continue;
        }
        size_t extra = 0;
        for (const char* o : {"_REPOSITION", "_CONTACT", "_PRINT", "_ATTACHMENT_NODES", "_FIELD"}) extra += cards::has(kw, o) ? 1 : 0;
        for (size_t k = 0; k < d.size();) {
            size_t j = k + 1;
            auto variable = [&](size_t q) { const auto f = fields(d[q]); return !f.empty() && deckscan::trim(f[0]).rfind('&', 0) == 0; };
            while (j < d.size() && deckscan::fieldInt(fields(d[j]), 0) <= 0 && !variable(j)) ++j;
            if (j >= d.size()) break;
            const auto f = fields(d[j]);
            p.pid = deckscan::fieldInt(f, 0);
            p.secid = deckscan::fieldInt(f, 1);
            p.mid = deckscan::fieldInt(f, 2);
            p.eosid = deckscan::fieldInt(f, 3);
            p.hgid = deckscan::fieldInt(f, 4);
            p.tmid = deckscan::fieldInt(f, 7);
            p.title = d[k];
            p.card = d[j];
            p.name = deckscan::trim(lines[d[k]]);
            size_t n = extra;
            if (cards::has(kw, "_INERTIA")) n += 3 + (j + 1 < d.size() && deckscan::fieldInt(fields(d[j + 1]), 4) == 1 ? 1 : 0);
            k = j + 1 + n;
            p.last = d[std::min(k, d.size()) - 1];
            fn(p, f);
        }
    }
}

std::vector<Part> parts(const std::vector<std::string>& lines, int deckFw) {
    std::vector<Part> out;
    walkParts(lines, deckFw, [&](const Part& p, const std::vector<std::string>&) { if (p.pid > 0) out.push_back(p); });
    return out;   // PID 가 `&변수` 인 카드는 번호를 모른다 — 그 카드의 자리만 건넌다(다음 파트의 제목을 번호로 읽지 않게)
}

void addUses(const std::vector<std::string>& lines, const std::set<int>& except, Uses& u, int deckWidth) {
    const int deckFw = deckWidth > 0 ? deckWidth : deckFieldWidth(lines);
    auto put = [&](std::set<int>& to, const std::vector<std::string>& f, size_t k) {
        if (const int v = deckscan::fieldInt(f, k); v > 0) to.insert(v);
        else if (k < f.size() && f[k].find('&') != std::string::npos) u.variable = true;
    };
    walkParts(lines, deckFw, [&](const Part& p, const std::vector<std::string>& f) {
        if (p.pid > 0 && except.count(p.pid)) return;
        if (!p.layered) { put(u.secids, f, 1); put(u.mids, f, 2); put(u.hgids, f, 4); return; }
        put(u.hgids, f, 5);
        for (size_t i = p.card + 1; i <= p.last; ++i)   // 층의 MID 가 변수다
            if (deckscan::isDataLine(lines[i]) && lines[i].find('&') != std::string::npos) u.variable = true;
    });
    for (const auto& [pid, l] : layeredParts(lines, deckFw)) {
        if (except.count(pid)) continue;
        for (const auto& ply : l.plies) if (ply.mid > 0) u.mids.insert(ply.mid);
    }
    for (int m : compositePlyMids(lines, deckFw)) u.mids.insert(m);
    for (size_t i = 0; i < lines.size(); ++i) {   // 제목 · PIDREF 카드 다음의 층마다 새 파트 — PIDi SIDi MIDi HGIDi(Vol_I 37-43)
        if (!deckscan::isKeywordLine(lines[i]) || deckscan::kwBare(deckscan::keywordToken(lines[i])) != "*PART_STACKED_ELEMENTS") continue;
        const int w = keywordFieldWidth(lines[i], deckFw) >= 20 ? 20 : 10;
        int seen = 0;
        for (size_t j = i + 1; j < lines.size() && !deckscan::isKeywordLine(lines[j]); ++j) {
            if ((!lines[j].empty() && lines[j][0] == '$') || ++seen <= 2) continue;
            const auto f = cardcut::cut(lines[j], w).f;
            if (except.count(deckscan::fieldInt(f, 0))) continue;
            put(u.secids, f, 1);
            put(u.mids, f, 2);
            put(u.hgids, f, 3);
        }
    }
}

std::map<int, std::string> titled(const Mesh& mesh, const std::vector<std::string>& lines, const std::vector<include_closure::File>& includes) {
    std::map<int, std::string> out;
    for (const auto& [pid, p] : mesh.getParts()) out[pid] = p.name;
    std::set<int> more;
    for (const auto& [eid, e] : mesh.getElements()) {
        (void)eid;
        if (out.emplace(e.partId, "").second) more.insert(e.partId);
    }
    auto names = [&](const std::vector<std::string>& L, int deckFw) {
        for (const Part& p : parts(L, deckFw)) if (more.erase(p.pid)) out[p.pid] = p.name;
    };
    if (!more.empty()) names(lines, 0);
    for (const auto& f : includes) {
        if (more.empty()) break;
        names(f.lines, hasKeywordCard(f.lines) ? 0 : deckFieldWidth(lines));
    }
    return out;
}

std::map<int, ShellSection> shellSections(const std::vector<std::string>& lines) {
    std::map<int, ShellSection> out;
    const int deckFw = deckFieldWidth(lines);
    const auto secs = ModelAssembler::sectionDefinitionLines(lines);
    auto widthAt = [&](size_t li) {   // 그 줄이 든 블록의 카드 칸 폭
        while (li > 0 && !deckscan::isKeywordLine(lines[li])) --li;
        return keywordFieldWidth(lines[li], deckFw) >= 20 ? 20 : 10;
    };
    auto keywordAt = [&](size_t li) {
        while (li > 0 && !deckscan::isKeywordLine(lines[li])) --li;
        return deckscan::kwBare(deckscan::keywordToken(lines[li]));
    };
    for (const auto& [sid, at] : secs) {
        if (keywordAt(at.front()).rfind("*SECTION_SHELL", 0) != 0) continue;
        size_t j = at.front() + 1;
        while (j < lines.size() && !lines[j].empty() && lines[j][0] == '$') ++j;
        if (j >= lines.size() || deckscan::isKeywordLine(lines[j])) continue;
        const auto f = cardcut::cut(lines[j], widthAt(at.front())).f;
        ShellSection s;
        const double t1 = cell(f, 0);
        for (size_t q = 0; q < 4; ++q) s.t += (cell(f, q) > 0 ? cell(f, q) : t1) / 4;   // T2 ~ T4 의 0 은 T1
        for (size_t q = 1; q < 4; ++q) s.tapered = s.tapered || (cell(f, q) > 0 && cell(f, q) != t1);
        s.nloc = cell(f, 4);
        s.marea = massPerArea(f, 5);
        out[sid] = s;
    }
    return out;
}

std::map<int, Body> bodies(const std::vector<std::string>& lines, const std::set<int>& pids) {
    std::map<int, Body> out;
    const int deckFw = deckFieldWidth(lines);
    const auto layered = layeredParts(lines);
    const auto rho = densities(lines);
    const auto shells = shellSections(lines);
    const auto areaRho = areaDensityParts(lines);
    std::map<int, Part> def;
    for (const auto& p : parts(lines)) def.emplace(p.pid, p);
    struct Card { int pid; ElemFamily fam; std::vector<int> n; double t, off; bool hasOff; };
    std::vector<Card> cs;
    std::unordered_map<int, V> pos;
    forEachElementCard(lines, [&](const ElementCardView& c) {
        if (!pids.empty() && !pids.count(c.pid)) return;
        Card k{c.pid, c.family, c.nodes, 0, 0, false};
        if (c.family == ElemFamily::SHELL) {
            const std::string& kw = *c.keyword;
            const auto& own = *c.own;
            if (c.composite) {
                for (size_t i = 1; i < own.size(); ++i)
                    for (const auto& ply : compositePlies(lines[own[i]], c.fw, c.compositeLong)) k.t += ply.thick;
            } else {
                const int rw = realFieldWidth(c.fw);
                const ElementKeywordInfo info = parseElementKeyword(kw);
                if (info.thicknessCard && own.size() > 1) {
                    const auto f = cardcut::cut(lines[own[1]], rw).f;
                    int n = 0;
                    for (size_t q = 0; q < 4; ++q) if (cell(f, q) > 0) { k.t += cell(f, q); ++n; }
                    if (n) k.t /= n;
                }
                if (kw.find("_OFFSET") != std::string::npos && own.size() > 1) {
                    k.off = cell(cardcut::cut(lines[own.back()], rw).f, 0);
                    k.hasOff = true;
                }
            }
        }
        for (int n : k.n) pos.emplace(n, V{std::nan(""), 0, 0});
        cs.push_back(std::move(k));
    });
    bool in = false;
    int fw = deckFw;
    for (const auto& l : lines) {
        if (deckscan::isKeywordLine(l)) {
            in = deckscan::kwBare(deckscan::keywordToken(l)) == "*NODE";
            fw = keywordFieldWidth(l, deckFw);
            continue;
        }
        if (!in || l.empty() || l[0] == '$') continue;
        int nid = 0;
        double p[3];
        if (!deckscan::readNodeLine(l, fw, nid, p)) continue;
        const auto it = pos.find(nid);
        if (it != pos.end()) it->second = {p[0], p[1], p[2]};
    }
    auto rhoOf = [&](int mid, std::string& why) {
        const auto d = rho.find(mid);
        if (d != rho.end() && d->second.rho > 0) return d->second.rho;
        why = "MID " + std::to_string(mid) + " 의 밀도를 모른다";
        return 0.0;
    };
    for (const auto& c : cs) {
        Body& b = out[c.pid];
        ++b.elems;
        std::vector<V> p;
        for (int n : c.n) {
            const V q = pos[n];
            if (std::isnan(q.x)) { b.massWhy = "절점 " + std::to_string(n) + " 의 자리를 찾지 못했다"; continue; }
            p.push_back(q);
        }
        const auto lay = layered.find(c.pid);
        const auto d = def.find(c.pid);
        if (c.fam != ElemFamily::SHELL) {
            for (const V& q : p) { const double x[3] = {q.x, q.y, q.z}; b.box.add(x); }
            const double vol = volumeOf(p);
            if (vol < 0) b.massWhy = "부피를 모르는 요소 꼴이 있다";
            else if (lay != layered.end()) {   // 두께 셸의 층 두께는 몫이다 — 요소 두께가 형상에서 온다(Vol_I *PART_COMPOSITE THICKi)
                double sum = 0, weigh = 0;
                for (const auto& ply : lay->second.plies) { sum += ply.thick; if (ply.thick != 0) weigh += ply.thick * rhoOf(ply.mid, b.massWhy); }
                if (sum > 0) b.mass += vol * weigh / sum;
                else b.massWhy = "층 두께가 모두 0 이다";
            }
            else if (d == def.end()) b.massWhy = "*PART 카드가 없다";
            else if (areaRho.count(c.pid)) b.massWhy = "*MAT_ADD_COHESIVE 의 ROFLG 가 1 이라 밀도가 넓이당이다";
            else b.mass += vol * rhoOf(d->second.mid, b.massWhy);
            continue;
        }
        if (p.size() < 3) continue;
        double t = c.t, nloc = 0, perArea = 0, marea = 0;
        if (lay != layered.end()) {
            double sum = 0;
            for (const auto& ply : lay->second.plies) { sum += ply.thick; if (ply.thick != 0) perArea += ply.thick * rhoOf(ply.mid, b.massWhy); }
            nloc = lay->second.nloc;
            marea = lay->second.marea;
            if (t > 0 && sum > 0) perArea *= t / sum;   // 요소 두께가 있으면 층을 그 두께로 늘린다(Vol_I)
            else t = sum;
        } else {
            const auto s = d == def.end() ? shells.end() : shells.find(d->second.secid);
            if (s != shells.end()) { nloc = s->second.nloc; marea = s->second.marea; if (!(t > 0)) t = s->second.t; }
            if (d == def.end()) b.massWhy = "*PART 카드가 없다";
            else perArea = t * rhoOf(d->second.mid, b.massWhy);
        }
        if (!std::isfinite(t)) t = 0;
        const size_t nc = std::min<size_t>(p.size(), 4);   // 중간절점은 뺀다
        const V nv = nc == 3 ? cross(sub(p[1], p[0]), sub(p[2], p[0])) : cross(sub(p[2], p[0]), sub(p[3], p[1]));
        const double len = std::sqrt(dot(nv, nv));
        b.mass += 0.5 * len * perArea;
        if (areaRho.count(c.pid)) b.massWhy = "*MAT_ADD_COHESIVE 의 ROFLG 가 1 이라 밀도가 넓이당이다";
        if (std::isnan(marea)) b.massWhy = "넓이당 비구조 질량(MAREA) 칸을 수로 읽지 못했다";
        else if (marea != 0) b.mass += 0.5 * len * marea;
        const double at = c.hasOff ? c.off : -0.5 * nloc * t;   // 기준면이 절점면에서 비켜난 만큼(Vol_I NLOC)
        for (const V& q : p)
            for (double s : {-0.5, 0.5}) {
                const double h = len > 0 ? (at + s * t) / len : 0.0;
                const double x[3] = {q.x + nv.x * h, q.y + nv.y * h, q.z + nv.z * h};
                b.box.add(x);
            }
    }
    return out;
}

}  // namespace part_cards
}  // namespace KooRemapper
