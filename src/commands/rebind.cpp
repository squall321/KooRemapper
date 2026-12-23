// 재메시 뒤 덧붙인 블록의 절점 번호를 (파트 이름, 좌표)로 새 덱 번호에 다시 묶는다 — StepForge 경계 11행 · Q12
//
// 왜 (2026-10-16). StepForge 덱은 메시 잡마다 파트 순서대로 **전역 재번호**해 통째로 다시 쓴다. 우리가 그 덱 위에
// 덧붙인 세트·SPC·이력·CNRB 는 다음 메시 잡에서 번호가 어긋난다(저쪽 `BOUNDARY-DYNAFORGE.md` §3-6). 재결속은 우리
// 몫으로 확정됐고 입력 꼴은 저쪽 답이 정했다 — 구간 표(`range_diff`) + 좌표 기준, `coord_sha` 는 검증 관문(Q12).
//
// v1 의 규율(추천안 — `docs/01-plan/features/rebind-after-remesh.plan.md`).
//   · 짝은 옛 절점의 (그 절점을 쓰는 파트 **이름**, 좌표 `%16.9e`×3)와 **정확히** 같은 새 절점이다. 공차를 두지 않는다 —
//     다시 굽지 않은 파트는 좌표가 바이트 그대로이고(저쪽 `coords.same`), 가장 가까운 절점으로 옮기면 물리가 조용히 바뀐다.
//     맞닿은 두 파트는 같은 자리에 절점을 따로 두므로(저쪽 덱은 파트마다 절점이 따로다) 파트 이름으로 가른다.
//   · 칸 자리는 정본 하나(`parser/NodeRefs`)다. 정본이 칸 뜻을 단정하지 못한 자리 · 요소나 파트를 가리키는 카드가
//     있으면 **거절**한다(「모르는 칸은 거절」).
//   · 블록이 스스로 정의한 번호가 새 덱과 겹치면 거절한다. 못 푼 것이 하나라도 있으면 쓰지 않는다(rc 1).
#include "commands/rebind.h"

#include "cli/ConsoleOutput.h"
#include "util/MidNodeOrder.h"   // 옛 차례 10 절점 사면체 경고
#include "core/Mesh.h"
#include "parser/CardFields.h"
#include "parser/DeckNewline.h"
#include "parser/DeckScan.h"
#include "parser/DeckWriter.h"
#include "parser/ElemRefScan.h"     // familyName — 족 이름(K7)
#include "parser/ElementCardLayout.h"
#include "parser/FragmentMap.h"    // coordSha — 저쪽 `coord_sha` 와 같은 값(실물 조각 4/4 로 확인)
#include "parser/IdRefs.h"         // 파트·요소를 가리키는 칸 — 정본(v2)
#include "parser/IncludeClosure.h" // old_deck·new_deck 의 인클루드 닫힘 — 정본(2026-10-17)
#include "parser/IncludeScan.h"
#include "parser/KFileReader.h"
#include "parser/NodeRefs.h"
#include "util/StrictJson.h"
#include "util/YamlComment.h"      // yamlSkipBOM — 덱 맨 앞의 BOM

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <iterator>
#include <map>
#include <set>
#include <sstream>
#include <unordered_map>
#include <vector>

namespace KooRemapper {
namespace rebind {
namespace {

using cards::has;
using cards::starts;
using cards::toInt;

bool readLines(const std::string& path, std::vector<std::string>& L) {
    std::ifstream f(path);
    if (!f.is_open()) return false;
    yamlSkipBOM(f);   // 맨 앞 BOM 은 건너뛴다(주 덱 리더와 같다) — 산출에 싣지 않는다
    for (std::string ln; std::getline(f, ln);) {
        if (!ln.empty() && ln.back() == '\r') ln.pop_back();
        L.push_back(ln);
    }
    return true;
}

// 키워드 · 데이터 줄 — 공용 1열 규칙(리더와 같다 · 2026-11-23 3차 7판). 예전엔 첫 비공백이 `*` 면 키워드로 보아 들여 쓴 `*` 제목에서 블록을 닫았다
bool isKeywordLine(const std::string& l) { return deckscan::isKeywordLine(l); }
bool isDataLine(const std::string& l) { return deckscan::isDataLine(l); }
std::string kwOf(const std::string& line) { return deckscan::kwBare(deckscan::keywordToken(line)); }

// 좌표 열쇠 — `coord_sha` 의 표기(`%16.9e`)와 같다. 그래야 「좌표가 그대로인가」를 저쪽과 같은 뜻으로 묻는다.
std::string coordKey(const Vector3D& p) {
    char b[80];
    std::snprintf(b, sizeof(b), "%16.9e%16.9e%16.9e", p.x, p.y, p.z);
    return b;
}

// 덱 하나 — 절점의 소속 파트 이름과 좌표, 파트별 절점, 블록이 겹치면 안 되는 번호들.
struct Deck {
    std::string path;
    std::vector<std::string> lines;
    int fw = 8;
    Mesh mesh;
    std::unordered_map<int, std::string> qualifier;   // 절점 → 그것을 쓰는 파트 제목들(정렬 · \x1f 로 잇는다)
    std::map<int, std::set<int>> partNodes;           // PID → 절점
    std::map<std::string, int> pidByTitle;            // 제목 → PID(겹치면 -1)
    std::set<int> elemIds, pids, curveIds, coordIds;
    std::map<std::string, std::set<int>> setIds;      // 종류(NODE·SEGMENT·PART …) → SID
    size_t includes = 0;                              // 함께 읽은 인클루드 파일 수
};

// `*SET_<종류>…` 에서 종류만 — `ReferenceIntegrity` 의 네임스페이스와 같은 뜻(옵션 접미사를 뗀다).
std::string setKind(const std::string& kw) {
    std::string ns = kw.substr(5);
    for (const char* suf : {"_TITLE", "_COLLECT", "_GENERATE_INCREMENT", "_GENERATE", "_GENERAL", "_INTERSECT",
                            "_ADD", "_COLUMN", "_LIST_SMOOTH", "_LIST"}) {
        const std::string s(suf);
        for (size_t at = ns.find(s); at != std::string::npos; at = ns.find(s)) ns.erase(at, s.size());
    }
    return ns;
}

// 블록의 첫 정의 카드(제목 줄 다음) 첫 칸 — SID·LCID·CID 를 모으는 데 쓴다.
bool firstCardFirstField(const std::vector<std::string>& L, size_t kwLine, int titleLines, int& id) {
    int skip = titleLines;
    for (size_t j = kwLine + 1; j < L.size() && !isKeywordLine(L[j]); ++j) {
        if (!isDataLine(L[j]) && L[j].find_first_not_of(" \t") != std::string::npos) continue;   // 주석
        if (skip > 0) { --skip; continue; }
        return cards::firstFieldId(L[j], id);
    }
    return false;
}

void collectDefinedIds(const std::vector<std::string>& L, std::map<std::string, std::set<int>>& sets,
                       std::set<int>& curves, std::set<int>& coords) {
    for (size_t i = 0; i < L.size(); ++i) {
        if (!isKeywordLine(L[i])) continue;
        const std::string kw = kwOf(L[i]);
        int id = 0;
        if (starts(kw, "*SET_")) {
            if (firstCardFirstField(L, i, cards::titleLines(kw), id) && id > 0) sets[setKind(kw)].insert(id);
        } else if (starts(kw, "*DEFINE_CURVE")) {
            if (firstCardFirstField(L, i, cards::titleLines(kw), id) && id > 0) curves.insert(id);
        } else if (starts(kw, "*DEFINE_COORDINATE_")) {
            if (firstCardFirstField(L, i, cards::titleLines(kw), id) && id > 0) coords.insert(id);
        } else if (starts(kw, "*CONTACT_") && ((kw.size() >= 3 && kw.compare(kw.size() - 3, 3, "_ID") == 0) ||
                                               has(kw, "_ID_"))) {
            if (firstCardFirstField(L, i, 0, id) && id > 0) sets["#CONTACT"].insert(id);   // 접촉 ID 도 겹치면 안 된다
        } else if (starts(kw, "*CONSTRAINED_INTERPOLATION") || starts(kw, "*CONSTRAINED_LINEAR_")) {   // 구속 번호(ICID · LCID) — 블록이 가져올 수 있다(12-21)
            const bool interp = starts(kw, "*CONSTRAINED_INTERPOLATION");
            if (firstCardFirstField(L, i, 0, id) && id > 0) sets[interp ? "#INTERPOLATION(ICID)" : "#LINEAR(LCID)"].insert(id);
        } else if (kw == "*DEFINE_BOX") {
            if (firstCardFirstField(L, i, 0, id) && id > 0) sets["#BOX"].insert(id);
        }
    }
}

bool loadDeck(const std::string& path, const char* role, Deck& d, std::string& err) {
    d.path = path;
    if (!readLines(path, d.lines)) { err = std::string(role) + " 를 열 수 없다: " + path; return false; }
    d.fw = deckFieldWidth(d.lines);
    // ★인클루드로 쪼갠 덱(2026-10-17) — 닫힘을 **다** 읽어야 받는다. 절점·요소·파트는 닫힘 전체에서, 블록과 겹치면 안 되는
    //   번호(세트·곡선·좌표계 …)도 닫힘 전체에서 모은다. 하나라도 못 읽으면 거절한다 — 못 본 파일의 절점을 「없다」로 읽으면
    //   엉뚱한 짝을 짓거나 번호 충돌을 놓친다. (v1 은 한 파일 덱만 받았다 — 저쪽 덱은 한 파일이지만 우리 덱은 아니다.)
    const auto clo = include_closure::read(path, d.lines);
    if (!clo.complete()) {
        std::string why;
        if (!clo.unresolved.empty())
            why = clo.unresolved[0].file + ":" + std::to_string(clo.unresolved[0].line) + " '" + clo.unresolved[0].name +
                  "' — " + clo.unresolved[0].why;
        else if (!clo.notFollowed.empty())
            why = clo.notFollowed[0].keyword + " 는 따라가지 않는다(" + clo.notFollowed[0].file + ":" +
                  std::to_string(clo.notFollowed[0].line) + ")";
        else why = "깊이 상한을 넘었다";
        err = std::string(role) + " 의 *INCLUDE 닫힘을 다 읽지 못했다 — " + why + ": " + path;
        return false;
    }
    KFileReader reader;
    if (clo.files.empty()) {
        d.mesh = reader.readFile(path);
    } else {
        std::string note;
        bool complete = true;
        d.mesh = reader.readFileWithIncludes(path, &note, &complete);
        if (!complete) { err = std::string(role) + " — " + note + ": " + path; return false; }
        d.lines = include_closure::flatten(d.lines, path, clo);   // 번호 모으기도 닫힘 전체에서
        d.includes = clo.files.size();
    }
    if (d.mesh.getNodeCount() == 0) { err = std::string(role) + " 에서 절점을 읽지 못했다: " + path; return false; }
    // ★리더가 같은 번호의 뒤 카드에 덮여 잃은 요소가 있으면 받지 않는다(2026-12-12 · δ8b K6 — DF-14 「감지 · 경고 · 쓰기 거절」 과 같은 규칙).
    //   요소 표가 번호 하나로 열쇠를 잡아 솔리드 1 과 셸 1 처럼 족을 건넌 번호(LS-DYNA 는 족마다 따로 받는다)도 앞 정의를 잃는다. 그 표로 짝을
    //   지으면 잃은 요소를 가리키는 카드가 남은 다른 족 요소의 새 번호로 옮겨지고(`*SET_SOLID` 의 1 → 셸의 새 번호) 잃은 요소의 절점 소속도
    //   빠진다 — 예전엔 그 산출을 rc 0 · 「다 묶었다」 로 냈다. 덱을 쓰는 op 은 KFileWriter 가 막지만 이 op 은 제 줄로 써서 빠져 있었다
    if (!d.mesh.readerLostElements.empty()) {
        size_t total = 0, shown = 0;
        std::string pids;
        for (const auto& [pid, n] : d.mesh.readerLostElements) {
            total += n;
            if (shown++ < 5) pids += (pids.empty() ? "" : ", ") + std::to_string(pid);
        }
        if (d.mesh.readerLostElements.size() > 5) pids += " 외 " + std::to_string(d.mesh.readerLostElements.size() - 5) + "개";
        err = std::string(role) + " 의 요소 번호가 겹쳐 리더가 앞 정의 " + std::to_string(total) + "개를 잃었다(잃은 요소의 PID " + pids +
              ") — 요소 짝과 절점 소속을 믿을 수 없다. 솔리드 · 셸처럼 족을 건넌 겹침은 LS-DYNA 는 받지만 이 도구는 한 표로 읽는다 — 겹친 번호를"
              " 옮긴 덱으로 다시 돌린다(info 가 겹친 블록을 짚는다): " + path;
        return false;
    }
    // 2차 솔리드 — 리더가 절점 칸을 다 읽는다(2026-10-17) · 소속은 중간절점까지 본다. 칸이 모자란 카드가 든 덱만
    // 소속을 다 못 본다(2026-10-16 까지는 리더가 앞 8칸만 담아 2차 덱을 전부 거절했다).
    if (!d.mesh.getPartIncompleteSolids().empty()) {
        std::string pids;
        for (const auto& [pid, n] : d.mesh.getPartIncompleteSolids())
            pids += (pids.empty() ? "" : ", ") + std::string("PID ") + std::to_string(pid) + " " + std::to_string(n) + "개";
        err = std::string(role) + " — 절점 칸이 모자란 2차 요소가 있다(" + pids + ") — 그 요소의 절점 소속을 다 못 본다";
        return false;
    }
    std::map<int, std::string> title;
    for (const auto& [pid, p] : d.mesh.getParts()) {
        title[pid] = cards::trim(p.name);
        d.pids.insert(pid);
        auto it = d.pidByTitle.find(title[pid]);
        if (it == d.pidByTitle.end()) d.pidByTitle[title[pid]] = pid;
        else it->second = -1;                                     // 같은 제목이 둘 — 이름으로 가를 수 없다
    }
    std::unordered_map<int, std::set<std::string>> owners;
    for (const auto& [eid, e] : d.mesh.getElements()) {
        d.elemIds.insert(eid);
        d.pids.insert(e.partId);
        d.mesh.forEachElementNode(e, [&](int n) {          // 2차 솔리드는 중간절점까지
            d.partNodes[e.partId].insert(n);
            auto t = title.find(e.partId);
            owners[n].insert(t == title.end() ? "#" + std::to_string(e.partId) : t->second);
        });
    }
    for (auto& [n, s] : owners) {
        std::string q;
        for (const auto& t : s) { if (!q.empty()) q += '\x1f'; q += t; }
        d.qualifier[n] = q;
    }
    collectDefinedIds(d.lines, d.setIds, d.curveIds, d.coordIds);
    return true;
}

std::string partShaOf(const Deck& d, int pid) {
    std::vector<std::array<double, 3>> xyz;
    auto it = d.partNodes.find(pid);
    if (it == d.partNodes.end()) return std::string();
    for (int n : it->second) {
        auto nt = d.mesh.getNodes().find(n);
        if (nt == d.mesh.getNodes().end()) continue;
        xyz.push_back({nt->second.position.x, nt->second.position.y, nt->second.position.z});
    }
    return fragment::coordSha(xyz);
}

// 블록이 가져도 되는 카드 — 절점 참조를 정본이 읽는 갈래(바꿔 쓴다) · 우리 세트만 가리키는 갈래 · 메시 번호가 없는 정의.
// 그 밖(접촉 · `*SET_PART`·`*SET_SHELL` · 요소 · 파트 …)은 요소·파트 번호를 가리켜 v1 이 옮기지 못한다.
bool allowedKeyword(const std::string& kw, std::string& why) {
    if (kw == "*KEYWORD" || kw == "*END" || kw == "*TITLE" || kw == "*COMMENT" || kw == "*NODE") return true;
    if (starts(kw, "*SET_NODE")) {
        const auto kind = deckscan::classifySetNode(kw);
        if (kind != deckscan::SetKind::OPAQUE || has(kw, "_ADD")) return true;
        if (has(kw, "_GENERAL")) return true;    // 줄마다 OPTION 을 따로 본다(아래)
        why = "옛 번호의 범위·교집합이라 절점마다 옮길 수 없다";
        return false;
    }
    if (starts(kw, "*SET_SEGMENT")) {
        if (has(kw, "_GENERAL") || has(kw, "_INTERSECT")) { why = "옵션 줄이 파트·상자를 가리킨다"; return false; }
        return true;
    }
    // v2 — 파트·요소 세트(목록 · 칸 · ADD). 범위(_GENERATE)·옵션(_GENERAL)은 옛 번호의 꼴이라 옮길 수 없다
    for (const char* p : {"*SET_PART", "*SET_SOLID", "*SET_SHELL", "*SET_BEAM", "*SET_TSHELL"})
        if (starts(kw, p)) {
            if (has(kw, "_GENERATE") || has(kw, "_GENERAL") || has(kw, "_INTERSECT")) {
                why = "옛 번호의 범위·옵션이라 하나씩 옮길 수 없다";
                return false;
            }
            return true;
        }
    // v2 — 요소 이력(맨 키워드 · _SET) · 강체 묶음 · 접촉(Card 1 의 PID 칸만 메시 번호다 — 정본이 서명으로 확인한다)
    for (const char* p : {"*DATABASE_HISTORY_SOLID", "*DATABASE_HISTORY_SHELL", "*DATABASE_HISTORY_BEAM",
                          "*DATABASE_HISTORY_TSHELL"})
        if (kw == p || kw == std::string(p) + "_SET") return true;
    if (kw == "*CONSTRAINED_RIGID_BODIES" || starts(kw, "*CONTACT_") || kw == "*DEFINE_BOX") return true;
    // (2026-10-17) 파트 감쇠(Card 1 칸 1 = PID) · 초기응력(카드 세트마다 Card 1 칸 1 = EID) — 칸 자리는 정본 `IdRefs`.
    //   `_SET` 은 블록의 세트 번호를 가리켜 그대로 둔다(그 `*SET_PART`·`*SET_SOLID` 가 위에서 옮겨진다).
    for (const char* p : {"*DAMPING_PART_MASS", "*DAMPING_PART_STIFFNESS", "*INITIAL_STRESS_SOLID", "*INITIAL_STRESS_SHELL"})
        if (kw == p || kw == std::string(p) + "_SET") return true;
    // (2026-12-11 · 사용자 결정 K5 (가)) 요소 죽임 — 맨 · `_TITLE` 은 Card 1 칸 1 = EID(정본 `IdRefs` 가 옮긴다 · 제목 뒤 줄이 둘 이상이면 정본이
    //   단정하지 않아 아래에서 거절한다) · `_SET` 은 블록의 세트 번호다. 나머지 칸(TIME · BOXID · INOUT · IDGRP · CID · PERCENT)에 메시 번호가
    //   없다(Vol_I 139544-139600). 예전엔 이 표에 없어 그 카드가 든 블록을 통째로 거절했다
    for (const char* p : {"*DEFINE_ELEMENT_DEATH_SOLID", "*DEFINE_ELEMENT_DEATH_SHELL", "*DEFINE_ELEMENT_DEATH_BEAM",
                          "*DEFINE_ELEMENT_DEATH_THICK_SHELL"})
        for (const char* t : {"", "_TITLE", "_SET", "_SET_TITLE"})
            if (kw == std::string(p) + t) return true;
    static const char* const kExact[] = {
        "*BOUNDARY_SPC_NODE", "*LOAD_NODE_POINT", "*INITIAL_VELOCITY_NODE", "*CONSTRAINED_EXTRA_NODES_NODE",
        "*ELEMENT_MASS", "*BOUNDARY_PRESCRIBED_MOTION_NODE", "*DATABASE_HISTORY_NODE",
        "*CONSTRAINED_NODAL_RIGID_BODY", "*DEFINE_COORDINATE_NODES",
        // 우리 세트만 가리킨다(NSID) — 세트 번호는 우리 것이라 그대로다
        "*BOUNDARY_SPC_SET", "*LOAD_NODE_SET", "*DATABASE_HISTORY_NODE_SET", "*INITIAL_VELOCITY",
        "*DEFINE_CURVE", "*DEFINE_CURVE_TITLE",
    };
    for (const char* k : kExact)
        if (kw == k) return true;
    // (2026-12-21 · 사용자 결정) 줄마다 절점 칸이 있는 카드(정본 표 ④ — 온도 · 열 하중 · 이력 _ID · _LOCAL · 선형 구속 · 점용접)와 보간 구속 — 정본이
    //   절점 칸을 읽어 제자리에 번호만 바꾼다. 보간 ITYP 1 의 INID 는 블록의 세트 번호라 그대로 둔다
    if (noderefs::isNodeLineCard(kw)) return true;
    why = "요소·파트 번호나 v1 이 모르는 칸을 가질 수 있다";
    return false;
}

struct Unresolved { size_t line; std::string kw; int node; std::string why; const char* what = "절점"; };

}  // namespace

int run(const Input& in, ConsoleOutput& console) {
    const std::string tag = "[rebind_entities_after_remesh] ";
    std::string err;

    Deck oldD, newD;
    if (!loadDeck(in.oldDeck, "old_deck", oldD, err) || !loadDeck(in.newDeck, "new_deck", newD, err)) {
        console.error(tag + err);
        return 1;
    }
    for (const auto& [name, d] : {std::make_pair("old_deck", &oldD), std::make_pair("new_deck", &newD)})
        if (const std::string w = KooRemapper::midorder::tet10OrderWarning(d->mesh); !w.empty()) console.warning(tag + name + " — " + w);
    if (oldD.fw != newD.fw) {
        console.error(tag + "두 덱의 정수 칸 폭이 다르다(old " + std::to_string(oldD.fw) + " · new " +
                      std::to_string(newD.fw) + ") — 블록을 어느 폭으로 쓸지 정할 수 없다");
        return 1;
    }
    std::vector<std::string> E;
    if (!readLines(in.entities, E)) { console.error(tag + "entities 를 열 수 없다: " + in.entities); return 1; }
    if (include_scan::scan(E).count > 0) { console.error(tag + "entities 에 `*INCLUDE` 가 있다 — 블록만 든 파일을 달라"); return 1; }
    {
        bool hasKw = false;
        for (const auto& l : E) if (isKeywordLine(l) && kwOf(l) == "*KEYWORD") { hasKw = true; break; }
        if (hasKw && deckFieldWidth(E) != newD.fw) {
            console.error(tag + "entities 의 `*KEYWORD` 폭(" + std::to_string(deckFieldWidth(E)) + ")이 덱(" +
                          std::to_string(newD.fw) + ")과 다르다");
            return 1;
        }
    }
    const int fw = newD.fw;

    // ── 1. 블록이 가져도 되는 카드인가 ────────────────────────────────────────
    std::vector<std::string> refused;
    for (size_t i = 0; i < E.size(); ++i) {
        if (!isKeywordLine(E[i])) continue;
        const std::string kw = kwOf(E[i]);
        std::string why;
        if (!allowedKeyword(kw, why)) {
            refused.push_back("line " + std::to_string(i + 1) + " " + kw + " — " + why);
            continue;
        }
        if (starts(kw, "*SET_NODE") && has(kw, "_GENERAL")) {
            // OPTION 이 NODE·DNODE 인 줄만 받는다 — PART·BOX·SET 등은 메시 파트·상자를 가리킨다
            size_t k = 0;
            const size_t skip = static_cast<size_t>(cards::titleLines(kw)) + 1;
            for (size_t j = i + 1; j < E.size() && !isKeywordLine(E[j]); ++j) {
                if (!isDataLine(E[j])) continue;
                if (k++ < skip) continue;
                const auto f = deckscan::cardFields(E[j], 10);
                const std::string opt = f.empty() ? std::string() : cards::upper(f[0]);
                if (opt != "NODE" && opt != "DNODE")
                    refused.push_back("line " + std::to_string(j + 1) + " " + kw + " — OPTION " + opt +
                                      " 은 절점이 아닌 것을 가리킨다");
            }
        }
    }

    // ── 2. 블록이 스스로 정의한 번호 — 새 덱과 겹치면 안 된다 ──────────────────
    std::map<int, Vector3D> ownNodes;          // 블록의 `*NODE`
    std::set<int> ownMassEids, ownCnrbPids;
    std::map<std::string, std::set<int>> ownSets;
    std::set<int> ownCurves, ownCoords;
    collectDefinedIds(E, ownSets, ownCurves, ownCoords);
    for (size_t i = 0; i < E.size(); ++i) {
        if (!isKeywordLine(E[i])) continue;
        const std::string kw = kwOf(E[i]);
        const int kfw = keywordFieldWidth(E[i], fw);
        for (size_t j = i + 1; j < E.size() && !isKeywordLine(E[j]); ++j) {
            if (!isDataLine(E[j])) continue;
            if (kw == "*NODE") {
                int nid = 0;
                double xyz[3];
                if (deckscan::readNodeLine(E[j], kfw, nid, xyz) && nid > 0) ownNodes[nid] = Vector3D(xyz[0], xyz[1], xyz[2]);
            } else if (kw == "*ELEMENT_MASS") {
                const auto f = deckscan::cardFields(E[j], kfw);
                int eid = 0;
                if (!f.empty() && toInt(f[0], eid) && eid > 0) ownMassEids.insert(eid);
            } else if (kw == "*CONSTRAINED_NODAL_RIGID_BODY") {
                const auto f = deckscan::cardFields(E[j], fw >= 20 ? 20 : 10);
                int pid = 0;
                if (!f.empty() && toInt(f[0], pid) && pid > 0) ownCnrbPids.insert(pid);
            }
        }
    }
    std::vector<std::string> clashes;
    auto clash = [&clashes](const std::string& what, const std::set<int>& own, const std::set<int>& deck) {
        std::vector<int> hit;
        std::set_intersection(own.begin(), own.end(), deck.begin(), deck.end(), std::back_inserter(hit));
        if (hit.empty()) return;
        std::string s = what + " " + std::to_string(hit.size()) + "개 — ";
        for (size_t k = 0; k < hit.size() && k < 5; ++k) s += (k ? ", " : "") + std::to_string(hit[k]);
        clashes.push_back(s);
    };
    {
        std::set<int> ownNodeIds, newNodeIds;
        for (const auto& [n, p] : ownNodes) { (void)p; ownNodeIds.insert(n); }
        for (const auto& [n, nd] : newD.mesh.getNodes()) { (void)nd; newNodeIds.insert(n); }
        clash("절점(블록의 `*NODE`)", ownNodeIds, newNodeIds);
    }
    clash("요소(`*ELEMENT_MASS` EID)", ownMassEids, newD.elemIds);
    clash("파트(CNRB PID)", ownCnrbPids, newD.pids);
    clash("곡선(LCID)", ownCurves, newD.curveIds);
    clash("좌표계(CID)", ownCoords, newD.coordIds);
    for (const auto& [kind, sids] : ownSets) {
        auto it = newD.setIds.find(kind);
        if (it != newD.setIds.end()) clash(kind.rfind("#", 0) == 0 && has(kind, "(") ? "구속(*CONSTRAINED_" + kind.substr(1) + ")" : "세트(*SET_" + kind + " SID)", sids, it->second);
    }

    // ── 3. 구간 표 — 두 덱이 그 표의 이전·이후인가(`coord_sha` 를 다시 잰다) ──────────
    std::set<std::string> resizedParts;
    std::vector<std::string> tableBad;
    if (!in.rangeDiff.empty()) {
        std::ifstream jf(in.rangeDiff, std::ios::binary);
        if (!jf.is_open()) { console.error(tag + "range_diff 를 열 수 없다: " + in.rangeDiff); return 1; }
        std::stringstream ss;
        ss << jf.rdbuf();
        std::string diffText = ss.str();
        if (json::stripBom(diffText))   // 윈도우 편집기의 BOM — 떼고 읽는다(2026-12-03 · B12)
            console.warning(tag + "range_diff " + json::bomWarning(in.rangeDiff));
        json::Value root;
        if (!json::parse(diffText, root, err)) { console.error(tag + "range_diff JSON — " + err); return 1; }
        const json::Value* parts = root.get("parts");
        if (root.type != json::Value::Type::Object || !parts || parts->type != json::Value::Type::Array) {
            console.error(tag + "range_diff 에 `parts` 배열이 없다 — 저쪽 구간 표(§3-6)의 꼴이 아니다");
            return 1;
        }
        int checked = 0;
        for (const auto& row : parts->arr) {
            const json::Value* name = row.get("part");
            const json::Value* co = row.get("coords");
            if (!name || name->type != json::Value::Type::String || !co || co->type != json::Value::Type::Object) {
                console.error(tag + "range_diff 의 행에 `part`·`coords` 가 없다");
                return 1;
            }
            const json::Value* rz = row.get("resized");
            if (rz && rz->type == json::Value::Type::Bool && rz->b) resizedParts.insert(name->s);
            for (const auto& side : {std::make_pair("before", &oldD), std::make_pair("after", &newD)}) {
                const json::Value* sha = co->get(side.first);
                if (!sha || sha->type != json::Value::Type::String) continue;   // null — 그쪽 판에 없다
                const Deck& d = *side.second;
                auto pt = d.pidByTitle.find(name->s);
                if (pt == d.pidByTitle.end() || pt->second < 0) {
                    tableBad.push_back(std::string(side.first) + " — 파트 「" + name->s + "」 를 " +
                                       (side.second == &oldD ? "old_deck" : "new_deck") + " 에서 " +
                                       (pt == d.pidByTitle.end() ? "못 찾았다" : "가를 수 없다(제목이 둘)"));
                    continue;
                }
                const std::string got = partShaOf(d, pt->second);
                ++checked;
                if (got != sha->s)
                    tableBad.push_back(std::string(side.first) + " — 파트 「" + name->s + "」 coord_sha 표 " + sha->s +
                                       " · 덱 " + got);
            }
        }
        console.info(tag + "구간 표 대조 — coord_sha " + std::to_string(checked) + "개를 두 덱에서 다시 쟀다" +
                     (resizedParts.empty() ? "" : " · 다시 구운 파트 " + std::to_string(resizedParts.size()) + "개"));
    }

    // ── 4. 절점 참조 — 정본이 읽는 칸 · 단정하지 못한 자리가 있으면 거절 ─────────────
    const auto sc = noderefs::find(E, fw);
    if (sc.notChecked > 0) {
        std::string ks;
        for (const auto& k : sc.notCheckedKeywords) ks += (ks.empty() ? "" : ", ") + k;
        refused.push_back("칸 뜻을 단정하지 못한 절점 자리 " + std::to_string(sc.notChecked) + "곳(" + ks + ")");
    }

    // 새 덱 색인 — (파트 제목들, 좌표) → 절점. 겹치면 -1(여럿).
    std::unordered_map<std::string, int> newIdx;
    for (const auto& [n, nd] : newD.mesh.getNodes()) {
        auto q = newD.qualifier.find(n);
        const std::string k = (q == newD.qualifier.end() ? std::string() : q->second) + '\x1e' + coordKey(nd.position);
        auto it = newIdx.find(k);
        if (it == newIdx.end()) newIdx[k] = n;
        else it->second = -1;
    }

    // ★공차(선택 · 2026-10-17) — 정확히 같은 자리가 없을 때만, **같은 파트 제목** 안에서 거리 `tolerance` 안의 새 절점이
    //   **하나**일 때 짝짓는다(둘 이상이면 못 푼다). 기본은 0(정확 일치) — 가장 가까운 절점으로 옮기면 물리가 조용히 바뀐다.
    //   격자 칸 = 공차라 이웃 27칸만 본다.
    const double tol = in.tolerance;
    std::unordered_map<std::string, std::vector<std::pair<int, Vector3D>>> tolCells;
    auto cellOf = [&](const std::string& qual, const Vector3D& p, long long dx, long long dy, long long dz) {
        const long long ix = static_cast<long long>(std::floor(p.x / tol)) + dx;
        const long long iy = static_cast<long long>(std::floor(p.y / tol)) + dy;
        const long long iz = static_cast<long long>(std::floor(p.z / tol)) + dz;
        return qual + '\x1e' + std::to_string(ix) + ',' + std::to_string(iy) + ',' + std::to_string(iz);
    };
    if (tol > 0)
        for (const auto& [n, nd] : newD.mesh.getNodes()) {
            auto q = newD.qualifier.find(n);
            tolCells[cellOf(q == newD.qualifier.end() ? std::string() : q->second, nd.position, 0, 0, 0)].push_back({n, nd.position});
        }
    // 옛 절점 하나의 새 짝 — 정확 일치 먼저, 그다음 공차. `moved` 는 짝까지의 거리(정확 일치면 0).
    auto matchNode = [&](int oldId, int& target, double& moved, std::string& why) -> bool {
        auto on = oldD.mesh.getNodes().find(oldId);
        if (on == oldD.mesh.getNodes().end()) { why = "old_deck 에도 블록에도 없는 절점이다"; return false; }
        auto q = oldD.qualifier.find(oldId);
        const std::string qual = q == oldD.qualifier.end() ? std::string() : q->second;
        const std::string first = qual.substr(0, qual.find('\x1f'));
        const std::string partNote = qual.empty() ? std::string()
            : " (파트 「" + first + "」" + (resizedParts.count(first) ? " — 구간 표: 다시 구웠다(resized)" : "") + ")";
        auto it = newIdx.find(qual + '\x1e' + coordKey(on->second.position));
        if (it != newIdx.end() && it->second > 0) { target = it->second; moved = 0; return true; }
        if (it != newIdx.end()) { why = "new_deck 에 같은 파트·같은 자리 절점이 여럿이다" + partNote; return false; }
        if (tol <= 0) { why = "new_deck 에 같은 파트·같은 자리 절점이 없다" + partNote; return false; }
        int hit = 0, hitId = 0;
        double hitD = 0;
        for (long long dx = -1; dx <= 1; ++dx)
            for (long long dy = -1; dy <= 1; ++dy)
                for (long long dz = -1; dz <= 1; ++dz) {
                    auto c = tolCells.find(cellOf(qual, on->second.position, dx, dy, dz));
                    if (c == tolCells.end()) continue;
                    for (const auto& [nid, np] : c->second) {
                        const Vector3D dv = np - on->second.position;
                        const double dd = std::sqrt(dv.x * dv.x + dv.y * dv.y + dv.z * dv.z);
                        if (dd <= tol) { ++hit; hitId = nid; hitD = dd; }
                    }
                }
        if (hit == 1) { target = hitId; moved = hitD; return true; }
        char b[48];
        std::snprintf(b, sizeof(b), "%g", tol);
        why = (hit == 0 ? std::string("new_deck 에 같은 파트 · 공차 ") + b + " 안 절점이 없다"
                        : std::string("new_deck 에 같은 파트 · 공차 ") + b + " 안 절점이 " + std::to_string(hit) + "개다") + partNote;
        return false;
    };

    std::vector<Unresolved> unresolved;
    // 줄 → {열, 폭, 새 번호} — 절점·파트·요소 칸을 한 곳에 모은다
    std::map<size_t, std::vector<std::array<int, 3>>> edits;
    std::map<std::string, int> movedBy;    // 키워드 → 바꾼 칸 수
    int unchanged = 0, own = 0;
    // 공차로 짝지은 것 — 새 절점 하나에 옛 절점 둘 이상이 몰리면 못 푼다(공차가 격자보다 크다는 뜻이다)
    struct NodeHit { const noderefs::Ref* r; std::string kw; int target; double moved; };
    std::vector<NodeHit> hits;
    std::map<int, std::set<int>> tolInto;
    int tolMatched = 0;
    double tolMax = 0;
    for (const auto& r : sc.refs) {
        const std::string kw = noderefs::keywordOf(E, r);
        if (ownNodes.count(r.value)) { ++own; continue; }            // 블록이 스스로 정의한 절점
        int target = 0;
        double moved = 0;
        std::string why;
        if (!matchNode(r.value, target, moved, why)) {
            unresolved.push_back({r.line, kw, r.value, why});
            continue;
        }
        if (moved > 0) tolInto[target].insert(r.value);
        hits.push_back({&r, kw, target, moved});
    }
    for (const auto& h : hits) {
        const auto& r = *h.r;
        if (h.moved > 0 && tolInto[h.target].size() > 1) {
            unresolved.push_back({r.line, h.kw, r.value, "공차 안 짝이 겹친다 — 옛 절점 " +
                                  std::to_string(tolInto[h.target].size()) + "개가 새 절점 " + std::to_string(h.target) + " 하나로 간다"});
            continue;
        }
        if (r.col < 0) {
            unresolved.push_back({r.line, h.kw, r.value, "자유형식·칸이 어긋난 줄이라 제자리에 바꿔 쓸 수 없다"});
            continue;
        }
        const int written = r.written(h.target);   // 음수로 적은 PNODE 는 음수로 바꿔 쓴다
        if (static_cast<int>(std::to_string(written).size()) > r.width) {
            unresolved.push_back({r.line, h.kw, r.value, "새 번호 " + std::to_string(written) + " 가 칸 폭 " +
                                  std::to_string(r.width) + " 을 넘는다"});
            continue;
        }
        if (h.moved > 0) { ++tolMatched; tolMax = std::max(tolMax, h.moved); }
        if (h.target == r.value) ++unchanged;
        else { edits[r.line].push_back({r.col, r.width, written}); ++movedBy[h.kw]; }
    }

    // ── 4b. 파트·요소 참조(v2) — 파트는 `*PART` 제목, 요소는 (파트 제목, 요소 절점들의 좌표 집합) 정확 일치 ─────
    // 질량 줄을 다른 읽기로 읽은 PID 는 옛 덱의 파트일 때만 「단정하지 못한 자리」로 센다(넓은 칸 뒤 — 2026-11-07)
    const auto ir = idrefs::find(E, fw, nullptr, [&](int p) { return oldD.pids.count(p) != 0; });
    if (ir.notChecked > 0) {
        std::string ks;
        for (const auto& k : ir.notCheckedKeywords) ks += (ks.empty() ? "" : ", ") + k;
        refused.push_back("칸 뜻을 단정하지 못한 파트·요소 자리 " + std::to_string(ir.notChecked) + "곳(" + ks + ")");
    }
    auto elemKey = [](const Deck& d, const Element& e) {
        std::set<std::string> ks;
        bool missing = false;
        d.mesh.forEachElementNode(e, [&](int n) {          // 2차 솔리드는 중간절점까지 — 같은 코너의 다른 요소와 가른다
            auto nt = d.mesh.getNodes().find(n);
            if (nt == d.mesh.getNodes().end()) { missing = true; return; }
            ks.insert(coordKey(nt->second.position));
        });
        if (missing) return std::string();
        auto pt = d.mesh.getParts().find(e.partId);
        std::string k = (pt == d.mesh.getParts().end() ? "#" + std::to_string(e.partId) : cards::trim(pt->second.name));
        for (const auto& c : ks) { k += '\x1e'; k += c; }
        return k;
    };
    // 공차를 주면 요소는 (파트 제목, **짝지은 새 절점 번호 집합**)으로 찾는다 — 좌표가 조금 움직였으므로 좌표 집합은 못 쓴다.
    auto elemKeyTol = [&](const Element& e, bool isOld) {
        std::set<int> ids;
        bool fail = false;
        const Deck& dk = isOld ? oldD : newD;
        dk.mesh.forEachElementNode(e, [&](int n) {
            if (!isOld) { ids.insert(n); return; }
            int t = 0;
            double mv = 0;
            std::string w;
            if (matchNode(n, t, mv, w)) ids.insert(t); else fail = true;
        });
        if (fail) return std::string();
        auto pt = dk.mesh.getParts().find(e.partId);
        std::string k = (pt == dk.mesh.getParts().end() ? "#" + std::to_string(e.partId) : cards::trim(pt->second.name));
        for (int i : ids) { k += '\x1e'; k += std::to_string(i); }
        return k;
    };
    std::unordered_map<std::string, int> newElemIdx;
    bool elemIndexed = false;
    for (const auto& r : ir.refs) {
        const std::string kw = idrefs::keywordOf(E, r);
        int target = 0;
        std::string why;
        if (r.axis == idrefs::Axis::Part) {
            auto op = oldD.mesh.getParts().find(r.value);
            if (op == oldD.mesh.getParts().end()) why = "old_deck 에 없는 PID 다";
            else {
                auto np = newD.pidByTitle.find(cards::trim(op->second.name));
                if (np == newD.pidByTitle.end()) why = "new_deck 에 같은 제목(「" + cards::trim(op->second.name) + "」)의 파트가 없다";
                else if (np->second < 0) why = "new_deck 에 같은 제목의 파트가 여럿이다";
                else target = np->second;
            }
        } else {
            if (!elemIndexed) {
                for (const auto& [eid, e] : newD.mesh.getElements()) {
                    const std::string k = tol > 0 ? elemKeyTol(e, false) : elemKey(newD, e);
                    if (k.empty()) continue;
                    auto it = newElemIdx.find(k);
                    if (it == newElemIdx.end()) newElemIdx[k] = eid;
                    else it->second = -1;
                }
                elemIndexed = true;
            }
            auto oe = oldD.mesh.getElements().find(r.value);
            // 족 — LS-DYNA 는 요소 번호를 족마다 따로 받는다. 이 카드의 족과 다른 족의 같은 번호는 다른 요소다(2026-12-12 · δ8b K7 — 예전엔
            //   셸 세트가 옛 덱에 없는 셸 1 을 가리키면 같은 번호의 솔리드 1 의 새 번호로 옮기고 rc 0 이었다)
            const idrefs::ElemFamily want = idrefs::elemFamily(kw);
            const idrefs::ElemFamily have = idrefs::elemFamilyOf(oldD.mesh, r.value);
            if (oe == oldD.mesh.getElements().end()) why = "old_deck 에 없는 요소다(격자 리더가 읽는 솔리드·셸만 옮긴다)";
            else if (want != idrefs::ElemFamily::None && have != want)
                why = std::string("old_deck 에 이 번호의 「") + elemrefs::familyName(want) + "」 요소가 없다(같은 번호는 「" +
                      elemrefs::familyName(have) + "」 요소 — LS-DYNA 는 족마다 번호를 따로 받는다)";
            else {
                const std::string k = tol > 0 ? elemKeyTol(oe->second, true) : elemKey(oldD, oe->second);
                auto it = k.empty() ? newElemIdx.end() : newElemIdx.find(k);
                if (it == newElemIdx.end()) {
                    auto pt = oldD.mesh.getParts().find(oe->second.partId);
                    const std::string title = pt == oldD.mesh.getParts().end() ? std::string() : cards::trim(pt->second.name);
                    why = "new_deck 에 같은 파트·같은 절점 자리의 요소가 없다" +
                          (title.empty() ? std::string() : " (파트 「" + title + "」" +
                           (resizedParts.count(title) ? " — 구간 표: 다시 구웠다(resized)" : "") + ")");
                } else if (it->second < 0) why = "new_deck 에 같은 자리의 요소가 여럿이다";
                else target = it->second;
            }
        }
        const char* what = r.axis == idrefs::Axis::Part ? "파트" : "요소";
        if (!why.empty()) {
            unresolved.push_back({r.line, kw, r.value, why, what});
            continue;
        }
        if (r.col < 0) {
            unresolved.push_back({r.line, kw, r.value, "자유형식·칸이 어긋난 줄이라 제자리에 바꿔 쓸 수 없다", what});
            continue;
        }
        if (static_cast<int>(std::to_string(target).size()) > r.width) {
            unresolved.push_back({r.line, kw, r.value, "새 번호 " + std::to_string(target) + " 가 칸 폭을 넘는다", what});
            continue;
        }
        if (target == r.value) ++unchanged;
        else { edits[r.line].push_back({r.col, r.width, target}); ++movedBy[kw]; }
    }

    // ── 5. 하나라도 거절·충돌·불일치·못 풂이면 쓰지 않는다 ─────────────────────
    bool fail = false;
    auto list = [&](const std::string& head, const std::vector<std::string>& items) {
        if (items.empty()) return;
        fail = true;
        console.error(tag + head + " " + std::to_string(items.size()) + "건");
        for (size_t k = 0; k < items.size() && k < 20; ++k) console.println("  " + items[k]);
        if (items.size() > 20) console.println("  … 외 " + std::to_string(items.size() - 20) + "건");
    };
    list("블록에 v1 이 옮기지 못하는 카드가 있다 — 거절", refused);
    list("블록이 정의한 번호가 new_deck 과 겹친다 — 거절", clashes);
    list("구간 표가 두 덱과 맞지 않는다 — 이 표의 이전·이후 덱이 아니다", tableBad);
    {
        std::vector<std::string> items;
        for (const auto& u : unresolved)
            items.push_back("line " + std::to_string(u.line + 1) + " " + u.kw + ": " + u.what + " " +
                            std::to_string(u.node) + " — " + u.why);
        list("못 푼 참조(절점·파트·요소)", items);
    }
    if (fail) {
        console.println("  산출을 쓰지 않았다. 위치로 짝을 찾는 재결속이라 다시 구운 파트의 절점은 옮길 수 없다 —");
        console.println("  그 카드는 남는 파트의 절점·세트로 옮기거나, 그 파트를 다시 굽지 않는 메시 잡으로 다시 받는다");
        return 1;
    }

    // ── 6. 제자리에 바꿔 쓴다 — 칸 폭 그대로 · 번호 칸 말고는 한 바이트도 안 바꾼다 ──────
    std::vector<std::string> out = E;
    for (auto& [li, es] : edits) {
        std::string& s = out[li];
        for (const auto& e : es) {
            const size_t col = static_cast<size_t>(e[0]), w = static_cast<size_t>(e[1]);
            if (s.size() < col + w) s.resize(col + w, ' ');
            char b[32];
            std::snprintf(b, sizeof(b), "%*d", e[1], e[2]);
            s.replace(col, w, b);
        }
    }
    // 쓰기 전 재검사 — 바꾼 덱의 절점 참조가 전부 새 덱이나 블록 자신에 있는가(같은 정본으로)
    {
        const auto chk = noderefs::find(out, fw, [&](int v) {
            return !ownNodes.count(v) && !newD.mesh.getNodes().count(v);
        });
        const auto chk2 = idrefs::find(out, fw, [&](idrefs::Axis ax, int v) {
            return ax == idrefs::Axis::Part ? !newD.pids.count(v) : !newD.elemIds.count(v);
        });
        if (!chk.refs.empty() || !chk2.refs.empty()) {
            console.error(tag + "바꿔 쓴 블록을 다시 보니 new_deck 에 없는 번호 " +
                          std::to_string(chk.refs.size() + chk2.refs.size()) + "곳 — 쓰지 않는다(이 op 의 결함이다)");
            return 1;
        }
    }
    {
        DeckWriter w(in.output, deck_newline::detect(in.entities));
        if (!w.ok()) { console.error(tag + "산출을 열 수 없다: " + in.output); return 1; }
        for (const auto& l : out) w.stream() << l << "\n";
    }

    int moved = 0;
    for (const auto& [k, n] : movedBy) moved += n;
    console.success(tag + "다 묶었다 — 절점·파트·요소 칸 " + std::to_string(moved) + "곳을 새 번호로 · 번호가 그대로인 칸 " +
                    std::to_string(unchanged) + " · 블록 자신의 절점 " + std::to_string(own));
    for (const auto& [k, n] : movedBy) console.println("  " + k + " " + std::to_string(n) + "곳");
    if (tolMatched > 0) {
        char b[96];
        std::snprintf(b, sizeof(b), "%d곳 · 가장 큰 거리 %.6g (공차 %g)", tolMatched, tolMax, tol);
        console.warning(tag + "공차로 짝지은 절점 " + b + " — 그 절점은 자리가 조금 다르다(물리가 그만큼 바뀐다)");
    }
    if (oldD.includes || newD.includes)
        console.println("  인클루드 닫힘을 함께 읽었다 — old " + std::to_string(oldD.includes) + "개 · new " +
                        std::to_string(newD.includes) + "개");
    console.println("  → " + in.output + " — new_deck 과 함께 `*INCLUDE` 해 쓴다");
    return 0;
}

}  // namespace rebind
}  // namespace KooRemapper
