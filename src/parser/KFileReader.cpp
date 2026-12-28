#include "parser/CardCut.h"    // cardcut::cut — 파트 카드를 칸으로 가른다
#include "parser/DeckScan.h"   // isKeywordLine — 리더와 같은 1열 키워드 규칙(들여 쓴 `*` 줄은 데이터 · 3차 7판)
#include "parser/KFileReader.h"
#include "assembly/MergeMaterial.h"   // elasticCard — 재질 Card 1 의 밀도 · E · PR 칸
#include "parser/DeckWriter.h"   // 쓰기 실패를 공용 기록에(3차 4판 L-18)
#include "parser/ElementCardLayout.h"
#include "parser/IncludeClosure.h"   // readFileWithIncludes — 닫힘을 펼치는 정본
#include "parser/PartWalk.h"         // 파트 카드 걸음(제목 · SECID)
#include "util/TempDeck.h"
#include "cli/ConsoleOutput.h"      // 값을 정하지 못한 절점 · 요소 줄을 말한다
#include <set>
#include <filesystem>
#include "core/Platform.h"
#include <sstream>
#include <algorithm>
#include <cctype>
#include <stdexcept>
#include <cstdlib>
#include <cstring>
#include <cerrno>
#include <climits>
#include <cmath>
#include <iostream>

// Knowledge graph (lat.md):
//   @lat: [[modules/parser]]

namespace KooRemapper {

// ★리더가 요소를 담는 한 자리(2026-11-17 · DF-14) — 같은 번호가 이미 있으면 덮이는 앞 정의를 `Mesh::readerLostElements` 에 PID 별로
//   적는다(솔리드 1 · 셸 1 처럼 족을 건넌 번호도 — 요소 표가 하나다). 앞 요소의 곁표(2차 솔리드 전체 절점 · 두께 셸 번호)도 지운다 —
//   남기면 뒤 요소(예: 셸)가 앞 솔리드의 절점 목록이나 두께 셸 표지를 물려받는다. 부르는 쪽이 곁표를 새로 채우는 것은 이 뒤다.
//   turn — 쐐기를 표준 꼴로 돌려 담은 칸 수(`Mesh::wedgeTurns`)
static void addReadElement(Mesh& mesh, const Element& e, int turn = 0) {
    // 오름차순으로 오는 번호는 앞 정의가 있을 수 없다 — 찾지 않고 맨 끝에(B16 · 2026-12-04)
    if (!mesh.elements.empty() && mesh.elements.rbegin()->first < e.id) {
        mesh.addElement(e);
        if (turn) mesh.wedgeTurns[e.id] = turn;
        return;
    }
    const auto it = mesh.elements.find(e.id);
    if (it != mesh.elements.end()) {
        if (e.id > 0) ++mesh.readerLostElements[it->second.partId];   // 번호 0 은 요소가 아니다(세 줄 꼴의 셋째 줄 「0 0 …」 을 이 리더가 한 줄 꼴로 읽는다)
        mesh.solidAllNodes.erase(e.id);
        mesh.shellMidNodes.erase(e.id);
        mesh.thickShellIds.erase(e.id);
        mesh.elementVariants.erase(e.id);   // 옵션 변형의 덧카드도 앞 요소 것이다(D17)
        mesh.wedgeTurns.erase(e.id);
    }
    mesh.addElement(e);
    if (turn) mesh.wedgeTurns[e.id] = turn;
}

// ★절점 칸이 모자라 담지 못하는 요소 카드(2026-12-23) — 잃은 요소로 센다(`Mesh::readerLostElements` — 덱을 쓰는 op 은 거절한다). 예전엔 말없이
//   버려 그 요소가 산출에서 빠지고, 새 요소가 그 번호를 다시 썼다. 첫 두 칸이 번호(숫자뿐)인 줄만 센다 — 제목 줄 · 두께 같은 실수 줄은 요소가 아니다
//   uncounted — `_TITLE` 블록의 첫 줄(제목이 숫자로 시작해도 카드가 아니다) · 두 줄로 적은 두께 셸의 둘째 줄(첫 줄에서 이미 셌다 — 아래 F4)
//   센 줄이면 참
static bool countShortElement(Mesh& mesh, const std::vector<std::string>& tokens, bool uncounted) {
    if (uncounted) return false;
    auto id = [](const std::string& t) {
        return !t.empty() && t.size() <= 10 && t.find_first_not_of("0123456789") == std::string::npos ? std::stoll(t) : 0LL;
    };
    if (tokens.size() < 2) return false;
    const long long eid = id(tokens[0]), pid = id(tokens[1]);
    if (eid <= 0 || pid <= 0 || eid > INT_MAX || pid > INT_MAX) return false;
    if (mesh.readerShortElements++ == 0) mesh.readerShortFirstEid = static_cast<int>(eid);
    ++mesh.readerLostElements[static_cast<int>(pid)];
    return true;
}

// ★6 절점 삼각형 셸의 옛 꼴(2026-12-05 · 사용자 결정 G3) — 이 도구가 2026-12-05 전에 쓴 「N1 N2 N3 m12 m23 m31 0 0」(N4 ≠ N3 이고 N5 · N6 은 양수 ·
//   N7 = N8 = 0 — 유효한 8 절점 사각형 · Vol_I 꼴 삼각형과 겹치지 않는다)을 Vol_I 꼴(N1 N2 N3 N3 m12 m23 m31 m31)과 같은 삼각형으로 고쳐 담는다.
//   n — 코너(N1..N4 · 사본 N5..N8 자리 포함), mid — 카드의 N5..N8
// N4 가 0 인 삼각형도 여기서 N4 = N3 으로 담는다(2026-12-28 · LS-DYNA 가 같게 읽는다) — 예전엔 0 을 절점 번호로 넘겨 info 가 「없는 절점 0」 이라
//   하고, warpage 의 응력이 틀리고, section 이 단면 조각을 잃고, offset 이 쓰이지 않는 절점을 더 지었다(rc 0)
static void normalizeTriangleShell(std::array<int, 8>& n, std::array<int, 4>& mid) {
    if (n[3] == 0 && n[0] > 0 && n[1] > 0 && n[2] > 0) {
        n[3] = n[7] = n[2];
        return;
    }
    if (!(n[3] > 0 && n[3] != n[2] && mid[0] > 0 && mid[1] > 0 && mid[2] == 0 && mid[3] == 0)) return;
    mid = {n[3], mid[0], mid[1], mid[1]};
    n[3] = n[2];
    n[7] = n[6];
}

// Detect PENTA6 from any degenerate HEX8 node pattern and normalize
// to standard form: n[2]=n[3], n[6]=n[7].
// Returns true if element is PENTA6 (nodeIds may be reordered).
// turn — 돌린 칸 수(담은 k 째 = 카드의 (k + turn) % 4 째 · 안 돌렸으면 0 · `Mesh::wedgeTurns`)
static bool detectAndNormalizePenta6(std::array<int, 8>& n, int& turn) {
    turn = 0;
    // Count unique nodes — PENTA6 has exactly 6
    int unique = 0;
    int seen[8]; // max 8
    for (int i = 0; i < 8; ++i) {
        bool dup = false;
        for (int j = 0; j < i; ++j)
            if (n[i] == n[j]) { dup = true; break; }
        if (!dup) seen[unique++] = n[i];
    }
    if (unique != 6) return false;

    // Standard: n[2]=n[3] && n[6]=n[7]
    if (n[2] == n[3] && n[6] == n[7]) return true;

    // Cyclic-rotate bottom face {0,1,2,3} and top face {4,5,6,7}
    // so that the degenerate pair lands at positions [2]=[3] and [6]=[7].
    // Rotation preserves face winding order and vertical edge connectivity.

    // Pattern: n[0]=n[1] && n[4]=n[5]  →  rotate by 2
    //   bottom {0,1,2,3} → {2,3,0,1}, top {4,5,6,7} → {6,7,4,5}
    if (n[0] == n[1] && n[4] == n[5]) {
        std::array<int, 8> r = {n[2], n[3], n[0], n[1], n[6], n[7], n[4], n[5]};
        n = r;
        turn = 2;
        return true;
    }

    // Pattern: n[0]=n[3] && n[4]=n[7]  →  rotate by 1
    //   bottom {0,1,2,3} → {1,2,3,0}, top {4,5,6,7} → {5,6,7,4}
    //   new[2]=old[3], new[3]=old[0], old[0]=old[3] → new[2]=new[3] ✓
    if (n[0] == n[3] && n[4] == n[7]) {
        std::array<int, 8> r = {n[1], n[2], n[3], n[0], n[5], n[6], n[7], n[4]};
        n = r;
        turn = 1;
        return true;
    }

    // Pattern: n[1]=n[2] && n[5]=n[6]  →  rotate by 3 (= reverse by 1)
    //   bottom {0,1,2,3} → {3,0,1,2}, top {4,5,6,7} → {7,4,5,6}
    //   new[2]=old[1], new[3]=old[2], old[1]=old[2] → new[2]=new[3] ✓
    if (n[1] == n[2] && n[5] == n[6]) {
        std::array<int, 8> r = {n[3], n[0], n[1], n[2], n[7], n[4], n[5], n[6]};
        n = r;
        turn = 3;
        return true;
    }

    // ── Vertical edge collapse patterns (prism axis ≠ k) ──
    // These collapse edges connecting bottom and top faces.
    // No normalization (node reorder) — just detect as PENTA6.
    // The split code dynamically finds the correct face pair direction.

    // n[0]=n[4] && n[1]=n[5]  → front face degenerate, prism axis = i
    if (n[0] == n[4] && n[1] == n[5]) return true;
    // n[2]=n[6] && n[3]=n[7]  → back face degenerate, prism axis = i
    if (n[2] == n[6] && n[3] == n[7]) return true;
    // n[0]=n[4] && n[3]=n[7]  → left face degenerate, prism axis = j
    if (n[0] == n[4] && n[3] == n[7]) return true;
    // n[1]=n[5] && n[2]=n[6]  → right face degenerate, prism axis = j
    if (n[1] == n[5] && n[2] == n[6]) return true;

    // ── Same-face opposite-edge collapse (prism axis ≠ k) ──
    // Both collapsed edges on bottom or top face.

    // n[0]=n[1] && n[2]=n[3]  → bottom i-edges collapse, prism axis = j
    if (n[0] == n[1] && n[2] == n[3]) return true;
    // n[4]=n[5] && n[6]=n[7]  → top i-edges collapse, prism axis = j
    if (n[4] == n[5] && n[6] == n[7]) return true;
    // n[0]=n[3] && n[1]=n[2]  → bottom j-edges collapse, prism axis = i
    if (n[0] == n[3] && n[1] == n[2]) return true;
    // n[4]=n[7] && n[5]=n[6]  → top j-edges collapse, prism axis = i
    if (n[4] == n[7] && n[5] == n[6]) return true;

    return false;
}


KFileReader::KFileReader()
    : currentLine_(0)
    , linesProcessed_(0)
    , fileSize_(0)
    , progressCallback_(nullptr)
{}

Mesh KFileReader::readFileWithIncludes(const std::string& filename, std::string* note, bool* complete, const std::string& resolveAs) {
    if (note) note->clear();
    if (complete) *complete = true;
    std::vector<std::string> mainLines;
    {
        std::ifstream f(filename, std::ios::binary);
        if (!f.is_open()) return readFile(filename);   // 여는 실패는 readFile 이 같은 말로 던진다
        for (std::string ln; std::getline(f, ln);) {
            if (!ln.empty() && ln.back() == '\r') ln.pop_back();
            if (mainLines.empty() && ln.size() >= 3 && ln.compare(0, 3, "\xEF\xBB\xBF") == 0) ln.erase(0, 3);
            mainLines.push_back(ln);
        }
    }
    const std::string& at = resolveAs.empty() ? filename : resolveAs;   // `*INCLUDE` 이름을 푸는 자리(주 덱의 폴더)
    // 제 `*KEYWORD` 로 폭이 주 덱과 다른 인클루드는 키워드 줄마다 폭 부호를 달아 받는다(2026-12-26 — 예전엔 주 덱의 폭으로 읽어 LONG 인클루드의 파트 제목 · MID 가 비었다)
    const auto clo = include_closure::readScan(at, mainLines);
    if (complete) *complete = clo.complete();
    if (clo.files.empty()) {
        if (note && !clo.complete())
            *note = "*INCLUDE 를 하나도 읽지 못했다 — 주 덱만 읽었다";
        return readFile(filename);
    }
    auto flat = include_closure::flatten(mainLines, at, clo);
    namespace fs = std::filesystem;
    std::error_code ec;
    const fs::path tmp = reserveTempDeck("closure");   // 2026-12-23 — 예전엔 0644 · 이름에 프로세스 번호가 없었다
    {
        std::ofstream o(tmp, std::ios::binary);
        if (tmp.empty() || !o.is_open()) {
            if (note) *note = "펼친 덱을 임시 파일에 쓰지 못해 주 덱만 읽었다";
            if (complete) *complete = false;
            return readFile(filename);
        }
        bool seenKeyword = false;
        for (const auto& l : flat) {
            // `*KEYWORD` 카드(1 칸 · `_ID` · `_JOBID` 포함 — 리더 · `deckFieldWidth` 와 같은 판정)
            if (isKeywordCardLine(l)) {
                if (seenKeyword) continue;   // 인클루드 안의 *KEYWORD — 그 파일의 폭은 키워드 줄마다 단 부호가 말한다
                seenKeyword = true;
            }
            o << l << "\n";
        }
        if (!deck_write::finish(o, tmp.string())) {   // 잘린 임시 덱을 읽지 않는다(3차 4판 L-18) — 주 덱만
            deck_write::failures().pop_back();          // 산출이 아니다 — 견딘다(주 덱만 읽었다고 말한다)
            fs::remove(tmp, ec);
            if (note) *note = "펼친 덱을 임시 파일에 다 쓰지 못해(디스크 · 파일 크기 상한) 주 덱만 읽었다";
            if (complete) *complete = false;
            return readFile(filename);
        }
    }
    Mesh m;
    try {
        m = openDeck(tmp.string(), "");   // 인클루드의 줄이 이미 들어 있다
    } catch (...) {
        fs::remove(tmp, ec);
        throw;
    }
    fs::remove(tmp, ec);
    if (note) {
        *note = "인클루드 " + std::to_string(clo.files.size()) + "개를 함께 읽었다";
        if (!clo.complete()) *note += " — 다만 일부를 못 읽었다(그 안의 기하는 빠졌다)";
    }
    return m;
}

Mesh KFileReader::readFile(const std::string& filename) { return openDeck(filename, filename); }

Mesh KFileReader::openDeck(const std::string& filename, const std::string& includesOf) {
    std::ifstream file(filename, std::ios::binary);
    if (!file.is_open()) {
        errorMessage_ = "Cannot open file: " + filename;
        throw std::runtime_error(errorMessage_);
    }
    includesOf_ = includesOf;
    return readStream(file, filename);
}

Mesh KFileReader::readLines(const std::vector<std::string>& lines, const std::string& name) {
    std::stringstream file;
    for (const auto& l : lines) file << l << '\n';
    includesOf_.clear();
    return readStream(file, name);
}

Mesh KFileReader::readStream(std::istream& file, const std::string& filename) {
    mesh_.clear();
    errorMessage_.clear();
    currentLine_ = 0;
    linesProcessed_ = 0;
    i10_ = false;
    deckFw_ = 8;
    keywordCardSeen_ = false;
    intOverflow_.clear();
    currentKeywordLine_.clear();
    variableMaterial_ = false;

    // Get file size for progress reporting
    file.seekg(0, std::ios::end);
    fileSize_ = file.tellg();
    file.seekg(0, std::ios::beg);

    // Skip UTF-8 BOM if present (0xEF 0xBB 0xBF)
    char bom[3];
    file.read(bom, 3);
    if (!(bom[0] == '\xEF' && bom[1] == '\xBB' && bom[2] == '\xBF')) {
        // No BOM, seek back to beginning
        file.seekg(0, std::ios::beg);
    }

    // 요소를 읽기 전에 *PART·*SECTION_SOLID 만 먼저 훑는다 — 고차 정식(ELFORM 23-29) 파트는
    // 요소 카드가 세 줄 이상이고, 그 사실은 요소 줄 안에 없다(Vol_I 228671-228677).
    // 미리 알지 못하면 Card 3(N11..N20)을 새 요소 줄로 읽어 유령 요소가 생기고,
    // 그 유령이 같은 EID 의 진짜 요소를 덮어써 파트가 통째로 사라진다.
    pidHighOrderNodes_.clear();
    {
        std::streampos elemStart = file.tellg();
        variableMesh_ = false;
        prescanPartSections(file);
        file.clear();
        file.seekg(elemStart);
        if (variableMesh_ && !meshSolved_) {
            std::vector<std::string> lines;
            for (std::string l; std::getline(file, l);) {
                if (!l.empty() && l.back() == '\r') l.pop_back();
                lines.push_back(l);
            }
            file.clear();
            file.seekg(elemStart);
            std::string why;
            const bool found = include_closure::solveMeshCards(lines, includesOf_, why);
            static std::set<std::string> said;   // 한 명령이 같은 덱을 여러 번 읽는다
            if (!why.empty() && said.insert(why).second) ConsoleOutput().warning(why + " — 그 절점 · 요소는 읽지 못했다");
            if (found) {
                std::stringstream solved;
                for (const auto& l : lines) solved << l << '\n';
                meshSolved_ = true;
                try {
                    Mesh m = readStream(solved, filename);
                    meshSolved_ = false;
                    return m;
                } catch (...) {
                    meshSolved_ = false;
                    throw;
                }
            }
        }
    }

    if (!parseFile(file)) {
        throw std::runtime_error(errorMessage_);
    }
    // 정수 상한을 넘는 정수를 만났다 — 예전엔 0 으로 읽어 그 절점 · 요소를 조용히 버렸다(squeeze · tetremesh 가 rc 0 으로 하나 빠진
    // 덱을 · map · unfold 가 「non-existent node 0」 을 냈다 · 2026-11-22 · 3차 2판). 덱 전체를 거절한다
    if (!intOverflow_.empty()) {
        errorMessage_ = filename + " — " + intOverflow_ + " 가 LS-DYNA 정수 상한 2147483647 을 넘는다. 그 번호의 절점 · 요소를 읽을 수 "
                        "없어 덱을 읽지 않는다 — 덱의 번호를 낮춘 뒤 다시 돌린다";
        throw std::runtime_error(errorMessage_);
    }
    if (variableMaterial_) solveVariableMaterials(file);
    findCubicTets();

    return std::move(mesh_);
}

// 2차 솔리드 하나를 담는다 — 코너는 위상 표 자리에, 덱 순서 전체 절점은 `Mesh::solidAllNodes` 에.
//   · ELFORM 16·17(10절점 사면체) — 코너는 N1..N4 다(매뉴얼 Fig 19-31 · 중간절점 N5..N10). TET4 와 같은 꼴
//     `[n1,n2,n3,n4,n4,n4,n4,n4]` 로 담고 종류를 `TET10` 으로 둔다 — 위상 정본(`topo::facesOf(TET10)`)이 사면체 면을 준다.
//     절점 카드의 N9 · N10 이 찬 요소는 섹션이 다른 정식(10 · 13 …)이거나 없어도 10 절점 사면체다(2026-12-23 — 절점이 8 개 이하인 꼴은 두 칸이
//     비고 20 개 이상은 절점 줄이 더 온다). 예전엔 앞 8칸을 육면체로 읽어 음의 야코비안 · 틀린 부피 · 틀린 면을 냈다.
//   · 23·24·29(20·27·64절점 육면체) — 앞 8칸이 코너다(예전과 같다 — 실측으로 1차와 단면이 같았다).
//   · 25·26·27·28(섹션이 없는 20 절점은 `findCubicTets` 가 가른다) — 매뉴얼 본문에 코너 차례가 없다(「그림을 보라」뿐 · `*SECTION_SOLID` Remark 16 「개발 중」). 예전처럼
//     앞 8칸을 담고 기하는 거절한다(`figure::secondOrderSolidPids`). 짐작한 코너로 그럴듯한 값을 내는 것이 가장 나쁘다.
// 칸이 하나라도 0 이면 모자란 카드다 — `partIncompleteSolids` 에 센다(그 파트의 기하도 거절된다).
void KFileReader::addSecondOrderSolid(int eid, int pid, const std::vector<int>& all, int count) {
    const auto efIt = mesh_.partSolidElform.find(pid);
    const int ef = efIt == mesh_.partSolidElform.end() ? 0 : efIt->second;
    const auto hoIt = pidHighOrderNodes_.find(pid);
    // 절점 수 — 부르는 쪽이 정했으면 그것(옵션 변형의 `_H20` … 은 키워드가 정한다 · D17), 아니면 그 파트의 ELFORM, 그도 없으면 읽은 칸 수
    const size_t want = count > 0 ? static_cast<size_t>(count)
                      : hoIt == pidHighOrderNodes_.end() ? all.size() : static_cast<size_t>(hoIt->second);
    std::vector<int> full = all;
    full.resize(want, 0);
    bool complete = full.size() >= 4;
    for (int v : full) if (v <= 0) { complete = false; break; }

    std::array<int, 8> c{};
    for (size_t i = 0; i < 8 && i < full.size(); ++i) c[i] = full[i];
    Element elem(eid, pid, c);
    int turn = 0;
    if (full.size() == 10) {                           // 10 절점 솔리드는 사면체뿐이다(16 · 17 · 아래 「N9 · N10 이 찬 카드」)
        elem.nodeIds = {full[0], full[1], full[2], full[3], full[3], full[3], full[3], full[3]};
        elem.type = ElementType::TET10;
    } else if (c[4] == c[3] && c[5] == c[3] && c[6] == c[3] && c[7] == c[3]) {
        elem.type = ElementType::TET4;                 // 앞 8칸 판정은 예전과 같다(코너 차례를 모르는 ELFORM)
    } else if (detectAndNormalizePenta6(c, turn)) {
        elem.nodeIds = c;
        elem.type = ElementType::PENTA6;
    }
    addReadElement(mesh_, elem, turn);
    mesh_.solidAllNodes[eid] = std::move(full);
    if (!complete) mesh_.partIncompleteSolids[pid]++;
}

// 섹션이 이 덱에 없는 20 절점 솔리드 — 카드의 꼴은 육면체(ELFORM 23)와 사면체(ELFORM 27)가 같다. 육면체는 N9 ~ N20 이 저마다 어느 모서리의 가운데 둘레(모서리 길이의
// 0.35 배 안 — 90 도로 휜 모서리가 0.21 배다)에 있고 열두 모서리가 모두 그런 절점을 갖는다. 중간절점의 차례는 묻지 않는다(아래 · 옆 · 위로 적는 도구가 있고, 코너로 재는
// 값은 그 차례와 상관없다). 사면체의 스무 절점은 그렇지 않다. 요소마다 재어 파트마다 많은 쪽을 따른다. 절점 수 옵션(`_H20` · `_T20`)은 이름이 말하고, 절점이 이 덱에
// 없는 요소는 세지 않는다
void KFileReader::findCubicTets() {
    std::map<int, long> votes;   // PID → 사면체 − 육면체
    for (const auto& [eid, all] : mesh_.solidAllNodes) {
        const Element* e = all.size() == 20 ? mesh_.getElement(eid) : nullptr;
        if (!e || mesh_.partSolidElform.count(e->partId)) continue;
        const auto* v = mesh_.variantOf(eid);
        const std::string kw = v && v->kw >= 0 ? mesh_.variantKeywords[static_cast<size_t>(v->kw)] : std::string();
        bool tet = kw.find("_T20") != std::string::npos, known = true;
        if (!tet && kw.find("_H20") == std::string::npos) {
            std::array<Vector3D, 20> p;
            for (size_t i = 0; i < p.size() && known; ++i) {
                const Node* n = mesh_.getNode(all[i]);
                if (n) p[i] = n->position;
                known = n != nullptr;
            }
            std::set<size_t> placed;   // 모서리 가운데 둘레에 있는 절점
            for (const auto& [a, b] : topo::midEdgesOf(ElementType::HEX20)) {
                const Vector3D from = p[static_cast<size_t>(a)], to = p[static_cast<size_t>(b)];
                bool met = false;
                for (size_t i = 8; i < p.size(); ++i)
                    if (((from + to) * 0.5 - p[i]).magnitude() <= 0.35 * (to - from).magnitude()) { placed.insert(i); met = true; }
                tet = tet || !met;
            }
            tet = tet || placed.size() < 12;
        }
        if (known) votes[e->partId] += tet ? 1 : -1;
    }
    for (const auto& [pid, n] : votes) if (n > 0) mesh_.cubicTetParts.insert(pid);
}

// *PART 와 *SECTION_SOLID 를 훑어 '이 파트 요소는 절점이 몇 개인가' 를 채운다. 섹션이 이 파일에 없는 파트는 옵션 없는 `*ELEMENT_SOLID` 카드의 꼴로
// 센다(`SolidCardNodeCounter`). 파일을 한 번 더 읽는다.
void KFileReader::prescanPartSections(std::istream& file) {
    std::map<int, int> secElform;   // SECID → ELFORM
    std::map<int, int> partSec;     // PID → SECID
    std::set<int> sections;         // 이 파일에 있는 SECID — ELFORM 이 빈 칸(기본 정식)이어도
    SolidCardNodeCounter cardNodes; // 섹션이 이 파일에 없는 파트의 카드가 적은 절점 수

    // ★칸 폭은 덱 선언(첫 `*KEYWORD` 카드)과 키워드 접미사를 따른다(2026-11-22 · 3차 3판 L-12) — 예전엔 늘 10 칸이라 LONG=Y 덱에서 2차 솔리드
    //   파트를 못 알아봐 두 줄 꼴 요소를 한 줄 꼴로 읽었다(HEX20 100 요소가 200 · 정의 안 된 카드 100 · 음의 야코비안 — rc 0)
    int fw = 10;
    auto field = [&fw](const std::string& l, size_t idx) -> int {
        // *PART·*SECTION 카드는 고정폭이다(fw). 칸이 어긋난 덱은 공백 토큰으로 되돌린다.
        std::string body = l;
        size_t cm = body.find('$');
        if (cm != std::string::npos) body = body.substr(0, cm);
        while (!body.empty() && (body.back() == '\r' || body.back() == '\n')) body.pop_back();
        std::string f;
        if (!cards::commaCard(body) && body.size() > idx * static_cast<size_t>(fw)) {
            f = body.substr(idx * static_cast<size_t>(fw), static_cast<size_t>(fw));
        } else {
            std::vector<std::string> toks;
            std::string tok;
            for (char c : body) {
                if (c == ' ' || c == '\t' || c == ',') { if (!tok.empty()) { toks.push_back(tok); tok.clear(); } }
                else tok += c;
            }
            if (!tok.empty()) toks.push_back(tok);
            if (idx >= toks.size()) return 0;
            f = toks[idx];
        }
        size_t a = f.find_first_not_of(" \t");
        if (a == std::string::npos) return 0;
        size_t b = f.find_last_not_of(" \t");
        f = f.substr(a, b - a + 1);
        for (char c : f) if (!std::isdigit(static_cast<unsigned char>(c))) return 0;
        try { return std::stoi(f); } catch (...) { return 0; }
    };

    // 음의 정수 칸(`-1` · `-2`) — 위 `field` 는 숫자만 받는다(PID · SECID 는 양수다). ELFORM 칸에만 쓴다
    auto negativeField = [&fw](const std::string& l, size_t idx) -> int {
        std::string body = l;
        const size_t cm = body.find('$');
        if (cm != std::string::npos) body = body.substr(0, cm);
        std::string f;
        if (!cards::commaCard(body) && body.size() > idx * static_cast<size_t>(fw)) {
            f = body.substr(idx * static_cast<size_t>(fw), static_cast<size_t>(fw));
        } else {
            std::vector<std::string> toks;
            std::string tok;
            for (char c : body) {
                if (c == ' ' || c == '\t' || c == ',') { if (!tok.empty()) { toks.push_back(tok); tok.clear(); } }
                else tok += c;
            }
            if (!tok.empty()) toks.push_back(tok);
            if (idx >= toks.size()) return 0;
            f = toks[idx];
        }
        const size_t a = f.find_first_not_of(" \t\r");
        if (a == std::string::npos) return 0;
        f = f.substr(a, f.find_last_not_of(" \t\r") - a + 1);
        if (f.size() < 2 || f[0] != '-' || f.find_first_not_of("0123456789", 1) != std::string::npos || f.size() > 10) return 0;
        return -std::stoi(f.substr(1));
    };

    // *PART 블록은 모아서 정본 걸음(`part_cards::walkParts`)이 읽는다(2026-12-26) — 예전엔 두 칸이 양수인 줄을 다 카드로 보아 「2         1」 같은 제목이 그 파트의
    //   카드를 가렸다(20 절점 파트의 섹션을 잘못 짚어 요소 하나를 셋으로 읽었다)
    std::vector<std::string> partBlock;   // 폭을 말하는 *KEYWORD 줄부터
    auto endParts = [&]() {
        part_cards::walkParts(partBlock, 0, [&](const part_cards::Part& p, const std::vector<std::string>&) {
            if (p.pid > 0 && !p.layered && p.secid > 0) partSec.emplace(p.pid, p.secid);
        });
        partBlock.clear();
    };

    std::string line;
    int mode = 0;          // 0 = 관심 없음, 1 = *PART, 2 = *SECTION_SOLID
    int deckFw = 8;
    bool kwSeen = false;
    bool mesh = false;     // *NODE · *ELEMENT 블록
    while (std::getline(file, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (mode == 1 && !deckscan::isKeywordLine(line)) { partBlock.push_back(line); continue; }   // 빈 줄도 제목이다
        size_t g = line.find_first_not_of(" \t");
        if (g == std::string::npos) continue;
        if (line[g] == '$') continue;
        if (deckscan::isKeywordLine(line)) {
            if (!kwSeen && isKeywordCardLine(line)) {   // 첫 `*KEYWORD` 카드만 덱 폭을 정한다(리더 · `deckFieldWidth` 와 같다)
                kwSeen = true;
                const int w = keywordCardDeckWidth(line);
                if (w > 0) deckFw = w;
            }
            fw = keywordFieldWidth(line, deckFw) >= 20 ? 20 : 10;
            cardNodes.keyword(line, deckFw);
            std::string up = line.substr(g);
            for (auto& c : up) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
            endParts();
            if (up.rfind("*PART", 0) == 0) { mode = 1; partBlock = {deckFw >= 20 ? "*KEYWORD LONG=Y" : "*KEYWORD", line}; }
            else if (up.rfind("*SECTION_SOLID", 0) == 0) mode = 2;
            else mode = 0;
            mesh = up.rfind("*NODE", 0) == 0 || up.rfind("*ELEMENT_", 0) == 0;
            continue;
        }
        if (mode == 2) {
            // ELFORM 은 음수도 있다(−1 · −2 — 완전 적분 S/R, Vol_I *SECTION_SOLID). 예전엔 숫자만 받아 음수 ELFORM 파트를 몰랐다 —
            //   warpage 가 그 파트의 한 층 요소를 적분점마다 쓰려면 ELFORM 을 알아야 한다(2026-12-04 · 사용자 결정 「D17 에 넣는다」)
            int sid = field(line, 0), ef = field(line, 1);
            if (ef == 0) ef = negativeField(line, 1);
            if (sid > 0 && ef != 0 && !secElform.count(sid)) secElform[sid] = ef;
            if (sid > 0 && line.find('&') == std::string::npos) sections.insert(sid);   // ELFORM 칸이 `&변수` 면 모르는 섹션이다
        } else {
            if (mesh && !variableMesh_) variableMesh_ = line.find('&') != std::string::npos || line.find('<') != std::string::npos;
            cardNodes.data(line);
        }
    }
    endParts();

    for (const auto& ps : partSec) {
        auto it = secElform.find(ps.second);
        if (it == secElform.end()) {
            if (sections.count(ps.second)) mesh_.partBlankSolidElform.insert(ps.first);
            continue;
        }
        // ELFORM 자체를 메시에 남긴다 — 리더가 코너를 제자리에 놓고(`addSecondOrderSolid`), 그림 op 이 거절 판단에도 쓴다.
        mesh_.partSolidElform[ps.first] = it->second;
        int n = solidNodesFromElform(it->second);
        if (n > 0) pidHighOrderNodes_[ps.first] = n;
    }
    for (const auto& [pid, n] : cardNodes.counts()) {   // 섹션이 이 파일에 없다(나눈 덱) — 카드 꼴이 말한다
        const auto ps = partSec.find(pid);
        if (ps == partSec.end() || !sections.count(ps->second)) pidHighOrderNodes_[pid] = n;
    }
    mesh_.partSolidCardNodes = pidHighOrderNodes_;
}

bool KFileReader::parseFile(std::istream& file) {
    std::string line;

    while (true) {
        if (!std::getline(file, line)) break;
        currentLine_++;
        linesProcessed_++;

        // Normalize line endings
        if (!line.empty() && line.back() == '\r') {
            line.pop_back();
        }

        // Skip empty lines and comments
        if (line.empty() || isCommentLine(line)) {
            continue;
        }

        // Check for keyword
        if (isKeywordLine(line)) {
            currentKeyword_ = extractKeyword(line);
            currentKeywordLine_ = line;

            // Support both regular and _TITLE variants (e.g., *NODE, *PART_TITLE)
            // Skip metadata keywords that don't need processing
            if (isKeywordCardLine(line) || currentKeyword_ == "TITLE") {
                // Detect i10=y on *KEYWORD line (10-char integer fields)
                // 칸 폭은 매뉴얼 한 곳에서만 정한다(Vol_I 19305-19360) — 8 / 10(i10) / 20(long). **첫** `*KEYWORD` 카드만 정한다 —
                // `*KEYWORD_ID` · `*KEYWORD_JOBID` 도 그 카드다(Vol_I 201990 · 뒤따르는 ID 카드는 읽지 않고 지나간다). 예전엔 둘째
                // 카드가 덮어쓰고 `*KEYWORD_ID I10=Y` 는 폭 선언이 아니었다 — 쓰기(`deckFieldWidth`)와 폭이 갈렸다(2026-11-22)
                if (isKeywordCardLine(line) && !keywordCardSeen_) {
                    int w = keywordCardDeckWidth(line);
                    if (w > 0) deckFw_ = w;
                    i10_ = (deckFw_ == 10);
                    keywordCardSeen_ = true;
                }
                continue;
            }
            else if (currentKeyword_ == "NODE") {
                if (!parseNodeSection(file)) {
                    return false;
                }
            }
            else if (gridVariantKeyword(currentKeywordLine_)) {
                // ★옵션 변형(2026-12-04 · D17 사용자 결정 「리더 전체 확장」) — 예전엔 아래 「모르는 키워드」 로 건너뛰어 그 파트가 메시에
                //   없었다(3D 뷰어 · info · modelmeta 가 그 요소를 몰랐다). 맨 이름 · 셸의 줄 수 변형은 예전 갈래 그대로다
                if (!parseElementVariantSection(file)) {
                    return false;
                }
            }
            else if (currentKeyword_ == "ELEMENT_SOLID" || currentKeyword_ == "ELEMENT_SOLID_TITLE" ||
                     currentKeyword_ == "ELEMENT_TSHELL" || currentKeyword_ == "ELEMENT_TSHELL_TITLE") {
                if (!parseElementSolidSection(file)) {
                    return false;
                }
            }
            else if (currentKeyword_.rfind("ELEMENT_SHELL", 0) == 0) {
                // *ELEMENT_SHELL_THICKNESS·_BETA·_MCID·_OFFSET·_DOF 도 읽는다 — 예전엔 키워드
                // 분기에서 빠져 셸이 통째로 모델에 없었다(조용한 누락). 요소마다 따라오는
                // 둘째·셋째 카드는 매뉴얼 표대로 세어 건너뛴다(Vol_I 162168-162169, 162567-162571).
                // 줄 수를 확정할 수 없는 COMPOSITE 계열만 읽지 않고 그대로 둔다.
                if (!parseElementShellSection(file)) {
                    return false;
                }
            }
            else if (currentKeyword_ == "PART" || currentKeyword_ == "PART_TITLE") {
                if (!parsePartSection(file)) {
                    return false;
                }
            }
            else if (currentKeyword_ == "MAT_ELASTIC" || currentKeyword_ == "MAT_ELASTIC_TITLE" ||
                     currentKeyword_ == "MAT_001" || currentKeyword_ == "MAT_001_TITLE") {
                // 한 키워드 아래 쌓인 재질(묶음)을 다 읽는다(3차 3판 L-12 — 예전엔 첫 묶음만 읽어 둘째 재질이 메시에 없었다)
                do {
                    if (!parseMatElasticSection(file)) {
                        return false;
                    }
                } while (moreSetData(file));
            }
            else if (currentKeyword_ == "MAT_PIECEWISE_LINEAR_PLASTICITY" ||
                     currentKeyword_ == "MAT_PIECEWISE_LINEAR_PLASTICITY_TITLE" ||
                     currentKeyword_ == "MAT_024" || currentKeyword_ == "MAT_024_TITLE") {
                // 한 키워드 아래 쌓인 재질(묶음)을 다 읽는다(3차 3판 L-12 — 예전엔 첫 묶음만 읽어 둘째 재질이 메시에 없었다)
                do {
                    if (!parseMatPlasticSection(file)) {
                        return false;
                    }
                } while (moreSetData(file));
            }
            else if (currentKeyword_ == "MAT_RIGID" || currentKeyword_ == "MAT_RIGID_TITLE" ||
                     currentKeyword_ == "MAT_020" || currentKeyword_ == "MAT_020_TITLE") {
                // 한 키워드 아래 쌓인 재질(묶음)을 다 읽는다(3차 3판 L-12 — 예전엔 첫 묶음만 읽어 둘째 재질이 메시에 없었다)
                do {
                    if (!parseMatRigidSection(file)) {
                        return false;
                    }
                } while (moreSetData(file));
            }
            else if (currentKeyword_ == "MAT_VISCOELASTIC" || currentKeyword_ == "MAT_VISCOELASTIC_TITLE" ||
                     currentKeyword_ == "MAT_006" || currentKeyword_ == "MAT_006_TITLE") {
                // 한 키워드 아래 쌓인 재질(묶음)을 다 읽는다(2026-12-26 — 예전엔 첫 묶음만 읽어 둘째 재질의 E · nu 가 없었다)
                do {
                    if (!parseMatViscoelasticSection(file)) {
                        return false;
                    }
                } while (moreSetData(file));
            }
            else if (currentKeyword_ == "MAT_MOONEY-RIVLIN_RUBBER" ||
                     currentKeyword_ == "MAT_MOONEY-RIVLIN_RUBBER_TITLE" ||
                     currentKeyword_ == "MAT_027" || currentKeyword_ == "MAT_027_TITLE") {
                do {   // 쌓인 재질을 다 읽는다(위와 같다)
                    if (!parseMatMooneyRivlinSection(file)) {
                        return false;
                    }
                } while (moreSetData(file));
            }
            else if (currentKeyword_ == "SECTION_SOLID" || currentKeyword_ == "SECTION_SOLID_TITLE" ||
                     currentKeyword_ == "SECTION_TSHELL" || currentKeyword_ == "SECTION_TSHELL_TITLE") {
                skipToNextKeyword(file);
            }
            else if (currentKeyword_ == "SECTION_SHELL" || currentKeyword_ == "SECTION_SHELL_TITLE") {
                if (!parseSectionShellSection(file)) {
                    return false;
                }
            }
            else if (currentKeyword_ == "END") {
                break;  // End of file
            }
            else {
                // Check if this is an unsupported material
                if (isMaterialKeyword(currentKeyword_) && !isSupportedMaterial(currentKeyword_)) {
                    // Read MID from the next line and record
                    std::streampos matPos = file.tellg();
                    std::string dataLine;
                    if (std::getline(file, dataLine)) {
                        auto tokens = tokenize(dataLine);
                        if (!tokens.empty()) {
                            try {
                                int mid = parseInt(tokens[0]);
                                unsupportedMaterials_.push_back({mid, currentKeyword_});
                            } catch (...) {
                                // Failed to parse MID, just record with MID=0
                                unsupportedMaterials_.push_back({0, currentKeyword_});
                            }
                        }
                    }
                    // Restore position and skip
                    file.seekg(matPos);
                    file.clear();
                }
                // Unknown keyword - skip until next keyword
                // This handles *SET_SEGMENT, *DEFINE_CURVE, *BOUNDARY_*, etc.
                skipToNextKeyword(file);
            }
        }

        reportProgress(file.tellg());
    }

    // Unsupported materials are non-fatal — log but do not fail
    // (assemble mode uses raw-line processing for all keyword types)

    return true;
}

// 지금 섹션의 정수 칸 폭 — 덱 기본값(*KEYWORD i10/long)을 키워드 접미사가 덮어쓴다.
// Vol_I 19342-19348: "*NODE +" 는 (I20,3F20,2I20), "*NODE -" 는 (I8,3F16,2I8),
// 19356-19360: "*NODE %" 는 (I10,3F16,2I10).
int KFileReader::sectionFieldWidth() const {
    return keywordFieldWidth(currentKeywordLine_, deckFw_);
}

// 지금 키워드의 10 칸 카드(*PART · *SECTION · *MAT …) 칸 폭 — 표준 · I10 은 10, LONG(덱 `LONG=Y` · 접미사 `+`)은 20(Vol_I 19315-19316).
// 예전엔 늘 10 이라 LONG 덱의 재질 E 를 못 읽어 stackwrap · neutralaxis 가 「E 를 못 읽었다」 로 멈췄다(2026-11-22)
int KFileReader::cardFieldWidth() const {
    return sectionFieldWidth() >= 20 ? 20 : 10;
}

namespace {

// 줄 하나를 읽고 다음 줄이 시작하는 자리(`pos`)를 센다 — `tellg()` 는 부를 때마다 lseek 을 한 번 한다. 절점 · 요소 줄마다 두 번 불러
// 160만 요소 덱 읽기에 lseek 466만 번이었다(2026-12-04 · B16). 읽은 바이트(줄 + 떼어 낸 '\n')를 더하면 `tellg()` 와 같은 값이다 —
// '\r' 은 줄에 남아 있어 함께 센다. 마지막 줄에 '\n' 이 없으면(eof) 더하지 않는다
bool getlineTracked(std::istream& f, std::string& line, std::streamoff& pos) {
    if (!std::getline(f, line)) return false;
    pos += static_cast<std::streamoff>(line.size()) + (f.eof() ? 0 : 1);
    return true;
}

// `KFileReader::tokenize` 와 같은 가르기(',' · ' ' · '\t' 사이의 글자 덩어리)를 글자 범위로 — 처음 `maxOut` 개만 담고(앞뒤 공백은 뺀다 ·
// tokenize 의 trim 과 같다) 덩어리 수 전부를 돌려준다(B16 — 절점 줄마다 문자열 벡터를 지었다)
struct RdTok { const char* b; const char* e; };
size_t tokenizeRanges(const std::string& line, RdTok* out, size_t maxOut) {
    size_t count = 0;
    const char* p = line.data();
    const char* end = p + line.size();
    while (p < end) {
        while (p < end && (*p == ',' || *p == ' ' || *p == '\t')) ++p;
        if (p >= end) break;
        const char* b = p;
        while (p < end && !(*p == ',' || *p == ' ' || *p == '\t')) ++p;
        if (count < maxOut) {
            const char* tb = b;
            const char* te = p;
            while (tb < te && std::isspace(static_cast<unsigned char>(*tb))) ++tb;
            while (te > tb && std::isspace(static_cast<unsigned char>(te[-1]))) --te;
            out[count] = {tb, te};
        }
        ++count;
    }
    return count;
}

// 처음 width 글자에 쉼표가 있나 — 있으면 자유 형식 줄이다(Vol_I 19183 · 한 카드 안에서 섞지 못한다). 요소 줄의 고정폭 갈래는 길이만 보아, 번호가
// 길거나 80 칸까지 빈칸을 채운 쉼표 줄을 칸으로 잘라 다른 번호의 요소로 읽었다(rc 0 · 2026-12-23). 그 뒤의 쉼표는 `$` 글의 것이다
bool commaBefore(const std::string& line, size_t width) { return line.find(',') < width; }

// 요소 줄에서 카드 뒤의 글(`$` · 80 칸 뒤)을 뗀다. 예전엔 그 글까지 칸으로 세어, 두 줄 꼴의 첫 줄 「       1       1  $ 판, 위」 를 절점 칸이 모자란
// 카드로 보고 그 요소를 잃었다(2026-12-26)
void dropTrailingText(std::string& line, int fw) { line.resize(cards::cardLength(line, fw)); }

// 고정 칸으로 읽을 요소 줄인가 — 앞 need 칸을 채울 만큼 길고 그 안에 쉼표가 없다(cells 는 그 카드의 칸 수). 칸보다 좁게 띄어 쓴 줄(`     5    1    5    6 …`)은
// 뒤에 빈칸이 80 칸까지 붙거나 뒤 칸을 0 으로 채우면 길이로는 고정 칸과 같다. 한 칸에 낱말이 둘이면 띄어쓰기로 읽는다 — 예전엔 칸으로 잘라 다른 절점을
// 이은 요소로 읽었다(rc 0 · 2026-12-26). 찬 글이 need 칸이나 cells 칸에서 끝나는 보통의 줄은 더 보지 않는다
bool fixedCard(const std::string& line, int fw, int need, int cells) {
    const size_t w = static_cast<size_t>(fw), n = static_cast<size_t>(need);
    if (line.size() < n * w || commaBefore(line, n * w)) return false;
    const size_t end = line.find_last_not_of(" \t") + 1;
    if (end > (static_cast<size_t>(cells) - 1) * w || (end > (n - 1) * w && end <= n * w)) return true;
    for (size_t p = 1, word = 0; p < end; ++p)                    // word — 이 칸에서 끝난 낱말이 있다
        if (p % w == 0) word = 0;
        else if (line[p] == ' ' || line[p] == '\t') word = word || (line[p - 1] != ' ' && line[p - 1] != '\t');
        else if (word) return false;
    return true;
}

}  // namespace

bool KFileReader::parseNodeSection(std::istream& file) {
    std::string line;
    std::streampos lastPos;
    std::streamoff pos = file.tellg();   // 다음 줄의 자리 — 줄마다 tellg 하지 않는다(getlineTracked)
    // 번호 칸 폭은 섹션이 선언한 것이다 — 8 칸으로 자르면 i10 덱의 NID 칸(1-10)이 좌표 첫 글자를 물어 22 가 220 이 된다
    const int nfw = sectionFieldWidth();

    while (true) {
        lastPos = pos;  // Save position BEFORE reading line
        if (!getlineTracked(file, line, pos)) break;

        currentLine_++;
        linesProcessed_++;

        // Normalize line endings
        if (!line.empty() && line.back() == '\r') {
            line.pop_back();
        }

        // Skip empty lines and comments
        if (line.empty() || isCommentLine(line)) {
            continue;
        }

        // Check for new keyword (end of NODE section)
        if (isKeywordLine(line)) {
            file.seekg(lastPos);  // Go back to re-read keyword (lastPos is position BEFORE this line)
            currentLine_--;
            return true;
        }

        // 칸 가르기는 공용 자(`deckscan::splitNodeLine` — 쉼표 줄 · 칸 · 낱말) 하나다. 여기서 값을 치른 규율 둘 —
        //   · 칸이 꽉 차 좌표가 부호로 붙은 줄(`2 1.234567890E+01-2.345678900E+01-3.456789000E+01       0       0`)에 TC/RC 의 `0` 둘이 있으면 낱말
        //     수가 넷이 되어, 낱말 차례로 읽으면 y · z 가 0 이 된다(rc 0 · 2026-09-25). 번호 칸에 음수 x 가 붙은 줄(`       1-1.084202172E-19 …`)도
        //     같다(2026-12-19 · 12차 K23 — 한 칸씩 밀렸다). 그런 줄은 칸대로 읽는다.
        //   · 칸에 맞춰 쓰지 않은 줄(좌표를 10 · 20 칸으로 적은 리포의 예제 · 자체 산출)은 낱말 차례로 읽는다.
        std::string_view f[6];
        const auto as = deckscan::splitNodeLine(line, nfw, f);
        const auto intOf = [&](std::string_view t) { return t.empty() ? 0 : parseIntRange(t.data(), t.data() + t.size()); };
        const auto realOf = [&](std::string_view t) { return t.empty() ? 0.0 : parseDoubleRange(t.data(), t.data() + t.size()); };
        const int nid = as == deckscan::NodeLineAs::None || as == deckscan::NodeLineAs::Short ? 0 : intOf(f[0]);
        // TC/RC — 예전에는 버렸다. 그러면 `KFileWriter` 경로가 구속을 지운 덱을 낸다.
        if (nid > 0) mesh_.addNode(nid, realOf(f[1]), realOf(f[2]), realOf(f[3]), intOf(f[4]), intOf(f[5]));

        reportProgress(pos);
    }

    return true;
}

bool KFileReader::parseElementSolidSection(std::istream& file) {
    // 두께 셸(`*ELEMENT_TSHELL`)도 이 칸으로 읽는다 — 그 번호를 적어 둔다(원본 없는 쓰기가 `*ELEMENT_TSHELL` 로 쓴다 · 2026-11-08)
    const bool tshell = currentKeyword_.rfind("ELEMENT_TSHELL", 0) == 0;
    auto addSolid = [&](const Element& e, int turn) {
        addReadElement(mesh_, e, turn);
        if (tshell) mesh_.thickShellIds.insert(e.id);
    };
    std::string line;
    std::streampos lastPos;
    std::streamoff pos = file.tellg();   // 다음 줄의 자리 — 줄마다 tellg 하지 않는다(getlineTracked)
    int elementCount = 0;
    bool uncountedNext = currentKeyword_.find("_TITLE") != std::string::npos;   // 다음 줄은 모자란 카드로 세지 않는다
    bool tshellIds = false;   // 앞 줄이 「EID PID」 뿐인 두께 셸 카드였다

    while (true) {
        lastPos = pos;  // Save position BEFORE reading line
        if (!getlineTracked(file, line, pos)) break;

        currentLine_++;
        linesProcessed_++;

        // Normalize line endings
        if (!line.empty() && line.back() == '\r') {
            line.pop_back();
        }

        // Skip empty lines and comments
        if (line.empty() || isCommentLine(line)) {
            continue;
        }

        // Check for new keyword
        if (isKeywordLine(line)) {
            file.seekg(lastPos);  // lastPos is position BEFORE this line
            file.clear();  // Clear any stream state flags
            currentLine_--;
            return true;
        }

        dropTrailingText(line, sectionFieldWidth());

        const bool uncounted = uncountedNext;
        uncountedNext = false;
        const bool afterIds = tshellIds;
        tshellIds = false;
        if (afterIds) {   // 앞 줄이 「EID PID」 — 이 줄이 절점 줄(「N1 … N8」 · 뒤에 0 둘을 단 솔리드의 둘째 줄 꼴)이면 두 줄로 적은 두께 셸이다
            const auto t = tokenize(line);
            if (t.size() < 4 ? line.find_last_not_of(" \t") + 1 > static_cast<size_t>(sectionFieldWidth()) * 7 : t.size() < 10 || (t[8] == "0" && t[9] == "0"))
                ++mesh_.readerTwoLineTshells;
        }

        // Parse element data
        // LS-DYNA supports two formats:
        // Format 1 (single line): eid, pid, n1, n2, n3, n4, n5, n6, n7, n8
        // Format 2 (two lines, 10-node):
        //   Line 1: eid, pid
        //   Line 2: n1, n2, n3, n4, n5, n6, n7, n8, n9, n10
        //   For HEX8: n9=n10=0
        //
        // IMPORTANT: Try fixed-width format FIRST before tokenizing,
        // because packed node IDs (no spaces) will be incorrectly parsed as 2-line format
        try {
            // Try fixed format single line first
            // i10=y: eid(10)+pid(10)+n1-n8(10*8) = 100 chars
            // normal: eid(8)+pid(8)+n1-n8(8*8) = 80 chars
            {
                int fw = sectionFieldWidth();
                if (fixedCard(line, fw, 10, 10)) {
                    int eid = parseIntAt(line, 0, fw);
                    int pid = parseIntAt(line, fw, fw);
                    std::array<int, 8> nodeIds;
                    for (int i = 0; i < 8; ++i) {
                        nodeIds[i] = parseIntAt(line, fw * 2 + i * fw, fw);
                    }

                    if (eid > 0 && nodeIds[0] > 0 && pidHighOrderNodes_.count(pid)) {
                        // 2차 파트에 옛 한 줄 꼴(EID PID N1..N8) — 그 꼴은 4-8절점 요소만 받는다(Vol_I 163995 Remark 4).
                        // 칸이 모자란 2차 카드로 담는다(기하는 거절된다 · 짐작해 잇지 않는다).
                        addSecondOrderSolid(eid, pid, std::vector<int>(nodeIds.begin(), nodeIds.end()));
                        elementCount++;
                        continue;
                    }
                    if (eid > 0 && nodeIds[0] > 0) {
                        Element elem(eid, pid, nodeIds);
                        int turn = 0;
                        // Detect TET4: n5=n6=n7=n8=n4 (LS-DYNA convention)
                        if (nodeIds[4] == nodeIds[3] && nodeIds[5] == nodeIds[3] &&
                            nodeIds[6] == nodeIds[3] && nodeIds[7] == nodeIds[3]) {
                            elem.type = ElementType::TET4;
                        }
                        // Detect PENTA6 (wedge): any degenerate pair → normalize to n[2]=n[3], n[6]=n[7]
                        else if (detectAndNormalizePenta6(nodeIds, turn)) {
                            elem.nodeIds = nodeIds;
                            elem.type = ElementType::PENTA6;
                        }
                        addSolid(elem, turn);
                        elementCount++;
                        continue;  // Successfully parsed, move to next line
                    }
                    // else: fall through to free format
                }
            }

            // Now try free format (space/comma separated)
            auto tokens = tokenize(line);

            // Check if this is Format 1 (single line with 10+ tokens)
            if (tokens.size() >= 10) {
                int eid = parseInt(tokens[0]);
                int pid = parseInt(tokens[1]);
                std::array<int, 8> nodeIds;
                for (int i = 0; i < 8; ++i) {
                    nodeIds[i] = parseInt(tokens[2 + i]);
                }
                if (pidHighOrderNodes_.count(pid)) {
                    // 2차 파트에 한 줄 꼴 — 위 고정폭 갈래와 같은 규칙(칸이 모자란 2차 카드)
                    addSecondOrderSolid(eid, pid, std::vector<int>(nodeIds.begin(), nodeIds.end()));
                    elementCount++;
                    continue;
                }

                Element elem(eid, pid, nodeIds);
                int turn = 0;
                // Detect TET4: n5=n6=n7=n8=n4 (LS-DYNA convention)
                if (nodeIds[4] == nodeIds[3] && nodeIds[5] == nodeIds[3] &&
                    nodeIds[6] == nodeIds[3] && nodeIds[7] == nodeIds[3]) {
                    elem.type = ElementType::TET4;
                }
                // Detect PENTA6 (wedge): any degenerate pair → normalize to n[2]=n[3], n[6]=n[7]
                else if (detectAndNormalizePenta6(nodeIds, turn)) {
                    elem.nodeIds = nodeIds;
                    elem.type = ElementType::PENTA6;
                }
                addSolid(elem, turn);
                elementCount++;
            }
            // ★두께 셸은 두 줄 꼴이 없다 — Card 1 은 언제나 한 줄(EID PID N1-N8 · Vol_I *ELEMENT_TSHELL 「Card 1」 하나 · long 꼴도 「the number
            //   of input lines … is unchanged」). 칸이 모자란 줄(EID PID 뿐)은 절점이 빈 카드다 — 다음 줄을 절점으로 끌어오지 않는다(그 줄은 제
            //   카드다 — LS-DYNA 와 정본 카드 걸음(elementCardSpan)이 그렇게 읽는다). 예전엔 솔리드처럼 두 줄로 읽어 리더만 요소를 보고
            //   걸음 · LS-DYNA 와 갈렸다(2026-12-04 · 사용자 결정 「열셋 모두 고친다」 F4 — info --strict 는 그 줄을 「파트 N 이 정의되지
            //   않았다」 로 냈는데 op 은 그 요소를 고쳐 썼다)
            //   ★그 요소는 잃은 요소로 센다(2026-12-23 · 사용자 결정 「멈추고 말한다 — 다른 『못 읽은 요소』 와 같이 종료 코드 1로 멈추고, 몇 줄이
            //   그런 꼴인지 말합니다. info는 경고만 냅니다」) — 전엔 12-04 부터 말없이 버렸다. 뒤에 절점 줄(네 칸에서 아홉 칸)이 오면 「두 줄로 적은 꼴」 이다
            else if (tshell && tokens.size() >= 2 && tokens.size() <= 3) {
                tshellIds = countShortElement(mesh_, tokens, uncounted && !afterIds);
                uncountedNext = true;
                continue;
            }
            // Check if this is Format 2 (two lines: eid/pid on first line)
            // First line has only 2-3 tokens (eid, pid, [optional])
            else if (tokens.size() >= 2 && tokens.size() <= 3) {
                // First line: eid, pid (may be free or fixed format)
                int eid = parseInt(tokens[0]);
                int pid = parseInt(tokens[1]);

                if (eid <= 0) {
                    continue;
                }

                // Read second line for node IDs
                std::string nodeLine;
                std::streampos nodeLinePos;

                while (true) {
                    nodeLinePos = pos;  // Save position BEFORE reading
                    if (!getlineTracked(file, nodeLine, pos)) break;
                    currentLine_++;
                    linesProcessed_++;

                    // Normalize line endings
                    if (!nodeLine.empty() && nodeLine.back() == '\r') {
                        nodeLine.pop_back();
                    }

                    // Skip comment lines and empty lines
                    if (isCommentLine(nodeLine) || nodeLine.empty()) {
                        continue;
                    }

                    // Got a non-comment, non-empty line
                    if (!isKeywordLine(nodeLine)) dropTrailingText(nodeLine, sectionFieldWidth());
                    break;
                }

                // Check if we hit a keyword instead of node data
                if (isKeywordLine(nodeLine)) {
                    countShortElement(mesh_, tokens, uncounted);   // 절점 줄이 없는 요소
                    // nodeLinePos points to position BEFORE nodeLine was read
                    file.seekg(nodeLinePos);
                    currentLine_--;
                    return true;
                }

                if (nodeLine.empty()) {
                    // EOF reached
                    countShortElement(mesh_, tokens, uncounted);   // 절점 줄이 없는 요소
                    continue;
                }

                // ★2차 솔리드(그 파트의 ELFORM 이 고차) — 절점 카드를 **다** 읽는다(2026-10-17).
                //   예전에는 Card 2 의 앞 8칸만 담고 나머지 카드는 건너뛰었다 — TET10 의 중간절점 넷이 코너 자리로 들어와
                //   육면체로 읽혔다(그림 셋 거절 · modelmeta null · info 고아 상한 · 재결속 거절의 뿌리).
                //   Card 2 = N1..N10 · Card 3 은 「필요한 만큼」 열 칸씩(Vol_I 163632-163634, 163787-163790).
                {
                    auto hoIt = pidHighOrderNodes_.find(pid);
                    if (hoIt != pidHighOrderNodes_.end()) {
                        const int n = hoIt->second;
                        const int fwN = sectionFieldWidth();
                        std::vector<int> all;
                        all.reserve(static_cast<size_t>(n));
                        auto take = [&](const std::string& ln) {
                            const int want = std::min(10, n - static_cast<int>(all.size()));
                            if (want <= 0) return;
                            // 고정폭을 먼저 본다(붙은 절점 번호는 공백으로 가를 수 없다) — 쉼표가 없고 그 카드의 마지막 칸이
                            // 시작하는 길이면 고정폭이다. 모자란 칸은 0 으로 둔다(카드가 모자랐다는 표시).
                            const bool fixed = !cards::commaCard(ln) &&
                                               ln.find_last_not_of(" \t") + 1 > static_cast<size_t>(fwN * (want - 1));
                            if (fixed) {
                                for (int q = 0; q < want; ++q) {
                                    const size_t off = static_cast<size_t>(q * fwN);
                                    all.push_back(off < ln.length() ? parseInt(ln.substr(off, static_cast<size_t>(fwN))) : 0);
                                }
                            } else {
                                const auto toks = tokenize(ln);
                                for (int q = 0; q < want; ++q)
                                    all.push_back(q < static_cast<int>(toks.size()) ? parseInt(toks[static_cast<size_t>(q)]) : 0);
                            }
                        };
                        take(nodeLine);
                        bool sectionEnded = false;
                        const int cards = (n + 9) / 10;
                        for (int ec = 1; ec < cards; ++ec) {
                            std::string more;
                            std::streampos morePos;
                            while (true) {
                                morePos = pos;
                                if (!getlineTracked(file, more, pos)) { more.clear(); break; }
                                currentLine_++;
                                linesProcessed_++;
                                if (!more.empty() && more.back() == '\r') more.pop_back();
                                if (isCommentLine(more) || more.empty()) continue;
                                break;
                            }
                            if (more.empty()) break;                 // 파일 끝
                            if (isKeywordLine(more)) {               // 섹션이 끝났다 — 되돌린다(카드가 모자란 요소다)
                                file.seekg(morePos);
                                file.clear();
                                currentLine_--;
                                sectionEnded = true;
                                break;
                            }
                            dropTrailingText(more, fwN);
                            take(more);
                        }
                        while (static_cast<int>(all.size()) < n) all.push_back(0);
                        addSecondOrderSolid(eid, pid, all);
                        elementCount++;
                        if (sectionEnded) return true;
                        continue;
                    }
                }

                // ★N9 · N10 이 찬 절점 카드 — 섹션이 고차가 아니거나 없어도 10 절점 사면체다(addSecondOrderSolid 머리말). 절점 줄이 하나 더 오면(20 절점
                //   이상인데 섹션을 모르는 덱) 단정하지 않는다 — 다음 줄이 Card 1(EID PID — 셋째 칸부터 빈다)이나 키워드 · 파일 끝일 때만
                {
                    const int fwN = sectionFieldWidth();
                    // 아홉째 · 열째 칸에 0 아닌 숫자가 있는 줄만 칸으로 가른다(흔한 꼴은 두 칸이 비거나 0 이다 — 요소 천만 개의 걸음이다)
                    RdTok t[10];
                    auto digit = [](const char* b, const char* e) { return std::any_of(b, e, [](char c) { return c >= '1' && c <= '9'; }); };
                    const size_t tail = static_cast<size_t>(9 * fwN);
                    const bool full = tokenizeRanges(nodeLine, t, 10) >= 10 ? digit(t[8].b, t[8].e) && digit(t[9].b, t[9].e)
                                                                             : nodeLine.size() > tail && digit(nodeLine.data() + tail, nodeLine.data() + nodeLine.size());
                    std::vector<int> ten;
                    if (full)
                        for (const auto& f : deckscan::cardFields(nodeLine, fwN)) if (ten.size() < 10) ten.push_back(parseInt(f));
                    if (ten.size() == 10 && std::all_of(ten.begin(), ten.end(), [](int v) { return v > 0; })) {
                        std::string next;
                        bool more = false;
                        while (std::getline(file, next)) {
                            if (!next.empty() && next.back() == '\r') next.pop_back();
                            if (isCommentLine(next) || next.empty()) continue;
                            if (!isKeywordLine(next)) {
                                const auto c1 = deckscan::cardFields(next, fwN);
                                more = c1.size() > 2 && parseInt(c1[2]) > 0;
                            }
                            break;
                        }
                        file.clear();
                        file.seekg(pos);
                        if (!more) {
                            addSecondOrderSolid(eid, pid, ten, 10);
                            elementCount++;
                            continue;
                        }
                    }
                }

                // Try fixed format first (nodes may be packed without spaces)
                // i10=y: 10-char fields, otherwise 8-char fields
                bool parsedNodeLine = false;
                {
                    int fw = sectionFieldWidth();
                    if (fixedCard(nodeLine, fw, 8, 10)) {
                        std::array<int, 8> nodeIds;
                        for (int i = 0; i < 8; ++i) {
                            nodeIds[i] = parseInt(nodeLine.substr(i * fw, fw));
                        }

                        if (nodeIds[0] > 0) {
                            Element elem(eid, pid, nodeIds);
                            int turn = 0;
                            // Detect TET4: n5=n6=n7=n8=n4 (LS-DYNA convention)
                            if (nodeIds[4] == nodeIds[3] && nodeIds[5] == nodeIds[3] &&
                                nodeIds[6] == nodeIds[3] && nodeIds[7] == nodeIds[3]) {
                                elem.type = ElementType::TET4;
                            }
                            // Detect PENTA6 (wedge): any degenerate pair → normalize to n[2]=n[3], n[6]=n[7]
                            else if (detectAndNormalizePenta6(nodeIds, turn)) {
                                elem.nodeIds = nodeIds;
                                elem.type = ElementType::PENTA6;
                            }
                            addSolid(elem, turn);
                            elementCount++;
                            parsedNodeLine = true;
                        }
                    }
                }
                if (!parsedNodeLine) {
                    // Try free format
                    auto nodeTokens = tokenize(nodeLine);
                    if (nodeTokens.size() >= 8) {
                        std::array<int, 8> nodeIds;
                        for (int i = 0; i < 8; ++i) {
                            nodeIds[i] = parseInt(nodeTokens[i]);
                        }

                        Element elem(eid, pid, nodeIds);
                        int turn = 0;
                        if (nodeIds[4] == nodeIds[3] && nodeIds[5] == nodeIds[3] &&
                            nodeIds[6] == nodeIds[3] && nodeIds[7] == nodeIds[3]) {
                            elem.type = ElementType::TET4;
                        }
                        // Detect PENTA6 (wedge): any degenerate pair → normalize to n[2]=n[3], n[6]=n[7]
                        else if (detectAndNormalizePenta6(nodeIds, turn)) {
                            elem.nodeIds = nodeIds;
                            elem.type = ElementType::PENTA6;
                        }
                        addSolid(elem, turn);
                        elementCount++;
                    } else {
                        countShortElement(mesh_, tokens, uncounted);   // 절점 줄의 칸이 모자란다
                    }
                }
                // After reading two-line element, continue to next iteration
                // This ensures we don't fall through to other parsing cases
                continue;
            }
            // 네 칸 ~ 아홉 칸 — 한 줄 꼴도 두 줄 꼴도 아니다(절점 칸이 모자란 카드)
            else {
                countShortElement(mesh_, tokens, uncounted);
            }
            // Note: Fixed-width format is now handled at the beginning of this try block
        }
        catch (const std::exception& e) {
            errorMessage_ = "Error parsing element at line " + std::to_string(currentLine_) +
                          ": " + e.what();
            return false;
        }

        reportProgress(pos);
    }

    return true;
}

bool KFileReader::parseElementShellSection(std::istream& file) {
    // Parse *ELEMENT_SHELL section
    // Format: EID PID N1 N2 N3 N4 (4-node shell, sometimes N5-N8 on same line)
    // Store as 8-node Element with N5-N8 = N1-N4 for compatibility
    std::string line;
    std::streampos lastPos;
    std::streamoff tpos = file.tellg();   // 다음 줄의 자리 — 줄마다 tellg 하지 않는다(getlineTracked)
    int elementCount = 0;

    bool hasTitle = (currentKeyword_.find("TITLE") != std::string::npos);
    bool uncountedNext = hasTitle;   // 제목 줄은 모자란 카드로 세지 않는다

    // 이 섹션의 요소 한 장이 몇 줄인지 — 키워드 옵션으로 정해진다.
    // 접미사('%','+','-')는 extractKeyword 가 떼어 버리므로 키워드 줄 원문을 푼다.
    const ElementKeywordInfo kwInfo = parseElementKeyword(currentKeywordLine_);
    const int fw = sectionFieldWidth();
    if (!kwInfo.supported) {
        // COMPOSITE 계열은 적층점 수에 따라 카드 수가 달라 요소 경계를 확정할 수 없다.
        // 반쯤 읽어 유령 요소를 만드는 대신 통째로 두고 지나간다 — 쓰기 쪽이 손대지 않고
        // 그대로 내보내며, 그 섹션의 요소를 지워야 하는 op 는 rc=1 로 멈춘다.
        return true;
    }

    // 요소 뒤에 따라오는 카드를 그 개수만큼 먹는다. 섹션이 끝나면 되돌리고 false 를 돌려준다.
    // 마지막으로 먹은 카드(`lastExtra`)와 다 먹었나(`eatenAll`)를 남긴다 — `_DOF` 의 NS 카드는 덧카드의 마지막이다(Card 5)
    bool sectionEnded = false;
    std::string lastExtra;
    bool eatenAll = false;
    auto eatExtraCards = [&](int count) {
        eatenAll = false;
        lastExtra.clear();
        for (int c = 0; c < count; ++c) {
            std::string extra;
            std::streampos pos;
            while (true) {
                pos = tpos;
                if (!getlineTracked(file, extra, tpos)) { sectionEnded = true; return; }
                currentLine_++;
                linesProcessed_++;
                if (!extra.empty() && extra.back() == '\r') extra.pop_back();
                // 빈 줄도 카드 한 장이다 — Vol_I 162567-162571:
                //   "If mid-side nodes are defined (N5 - N8), then a second line of thickness
                //    values will be read. This line may be left blank, but cannot be omitted."
                // 빈 줄을 건너뛰면 다음 요소의 Card 1 을 연결 카드로 먹어 요소가 조용히 사라진다.
                if (isCommentLine(extra)) continue;
                break;
            }
            if (isKeywordLine(extra)) {
                file.seekg(pos);
                file.clear();
                currentLine_--;
                linesProcessed_--;
                sectionEnded = true;
                return;
            }
            lastExtra = extra;
        }
        eatenAll = true;
    };
    // ★셸 `_DOF` 의 스칼라 절점 — Card 5 의 칸 3-6(NS1-NS4 · 칸 1 · 2 는 빈칸, Vol_I 162243-162261)을 메시에 담는다(2026-12-04 · 사용자
    //   결정 「_DOF 스칼라 절점 읽기」 — 예전엔 먹고 버려 이월 적용이 그 블록을 「다 읽지 못한 블록」 으로 거절했다)
    auto keepShellScalarNodes = [&](int eid) {
        if (!kwInfo.dof || !eatenAll || lastExtra.empty()) return;
        const auto nf = deckscan::cardFields(lastExtra, fw);
        std::vector<int> ns;
        for (size_t q = 2; q < 6 && q < nf.size(); ++q) {
            const int v = parseInt(nf[q]);
            if (v != 0) ns.push_back(v);
        }
        if (!ns.empty()) mesh_.elementScalarNodes[eid] = std::move(ns);
    };
    // Card 3(THIC5-8)은 중간절점 N5-N8 이 정의됐을 때만 온다(Vol_I 162168-162169, 162567-162571).
    auto shellExtraCards = [&](const std::string& card1) {
        int n = kwInfo.extraCards;
        if (kwInfo.thicknessCard) {
            n += 1;
            bool midside = false;
            for (int q = 6; q < 10; ++q) {
                size_t off = (size_t)q * (size_t)fw;
                if (card1.length() < off + 1) break;
                int v = parseInt(card1.substr(off, (size_t)fw));
                if (v > 0) midside = true;
            }
            if (midside) n += 1;
        }
        return n;
    };

    while (true) {
        lastPos = tpos;
        if (!getlineTracked(file, line, tpos)) break;
        currentLine_++;
        linesProcessed_++;

        // Normalize line endings
        if (!line.empty() && line.back() == '\r') {
            line.pop_back();
        }

        // Skip empty lines and comments
        if (line.empty() || isCommentLine(line)) continue;

        // Check for next keyword
        if (isKeywordLine(line)) {
            file.seekg(lastPos);
            file.clear();
            currentLine_--;
            linesProcessed_--;
            break;
        }

        dropTrailingText(line, fw);

        const bool uncounted = uncountedNext;
        uncountedNext = false;

        // Skip title line for _TITLE variant (first data line per element is title)
        if (hasTitle && elementCount == 0) {
            // Title lines in ELEMENT_SHELL_TITLE appear before each element group
            // Just check: if it doesn't start with digits, it's a title
            auto tokens = tokenize(line);
            if (tokens.empty()) continue;
            bool isTitle = false;
            try { parseInt(tokens[0]); } catch (...) { isTitle = true; }
            if (isTitle) continue;
        }

        try {
            // 고정 칸: EID PID N1..N4 = 칸 6 개. 폭은 섹션이 선언한 값이다(8 / 10 / 20).
            // 8 칸으로 못박으면 i10 덱에서 "      7001         4" 를 eid=70, pid=1 로 읽어
            // 덱에 없던 유령 요소가 실제 파트에 들어간다.
            if (fixedCard(line, fw, 6, 10)) {
                int eid = parseInt(line.substr(0, (size_t)fw));
                int pid = parseInt(line.substr((size_t)fw, (size_t)fw));
                if (eid > 0 && pid > 0) {
                    std::array<int, 8> nodeIds;
                    nodeIds[0] = parseInt(line.substr((size_t)fw * 2, (size_t)fw));
                    nodeIds[1] = parseInt(line.substr((size_t)fw * 3, (size_t)fw));
                    nodeIds[2] = parseInt(line.substr((size_t)fw * 4, (size_t)fw));
                    nodeIds[3] = parseInt(line.substr((size_t)fw * 5, (size_t)fw));
                    // Duplicate for 8-node compatibility
                    nodeIds[4] = nodeIds[0];
                    nodeIds[5] = nodeIds[1];
                    nodeIds[6] = nodeIds[2];
                    nodeIds[7] = nodeIds[3];

                    // 2차 셸의 N5-N8(칸 7-10) — 양수가 있으면 중간절점으로 담는다(δ8a N8 · 참조 셈이 본다)
                    std::array<int, 4> mid{0, 0, 0, 0};
                    bool any = false;
                    for (int q = 0; q < 4; ++q) {
                        const size_t off = (size_t)(6 + q) * (size_t)fw;
                        if (line.length() < off + 1) break;
                        try { mid[(size_t)q] = parseInt(line.substr(off, (size_t)fw)); } catch (...) { mid[(size_t)q] = 0; }
                        any = any || mid[(size_t)q] > 0;
                    }
                    normalizeTriangleShell(nodeIds, mid);
                    Element elem(eid, pid, nodeIds);
                    elem.type = ElementType::QUAD4;
                    addReadElement(mesh_, elem);
                    if (any) mesh_.shellMidNodes[eid] = mid;
                    elementCount++;
                    int extra = shellExtraCards(line);
                    if (extra > 0) { eatExtraCards(extra); keepShellScalarNodes(eid); }
                    if (sectionEnded) break;
                    continue;
                }
            }

            // Fallback: free format
            auto tokens = tokenize(line);
            if (tokens.size() >= 6) {
                int eid = parseInt(tokens[0]);
                int pid = parseInt(tokens[1]);
                std::array<int, 8> nodeIds;
                nodeIds[0] = parseInt(tokens[2]);
                nodeIds[1] = parseInt(tokens[3]);
                nodeIds[2] = parseInt(tokens[4]);
                nodeIds[3] = parseInt(tokens[5]);
                nodeIds[4] = nodeIds[0];
                nodeIds[5] = nodeIds[1];
                nodeIds[6] = nodeIds[2];
                nodeIds[7] = nodeIds[3];

                std::array<int, 4> mid{0, 0, 0, 0};   // 자유형식 — 토큰 7-10 이 N5-N8(δ8a N8)
                bool any = false;
                for (size_t q = 0; q < 4 && 6 + q < tokens.size(); ++q) {
                    try { mid[q] = parseInt(tokens[6 + q]); } catch (...) { mid[q] = 0; }
                    any = any || mid[q] > 0;
                }
                normalizeTriangleShell(nodeIds, mid);
                Element elem(eid, pid, nodeIds);
                elem.type = ElementType::QUAD4;
                addReadElement(mesh_, elem);
                if (any) mesh_.shellMidNodes[eid] = mid;
                elementCount++;
                int extra = kwInfo.extraCards + (kwInfo.thicknessCard ? 1 : 0);
                if (extra > 0) { eatExtraCards(extra); keepShellScalarNodes(eid); }
            } else if (tokens.size() >= 3) {
                countShortElement(mesh_, tokens, uncounted);   // 절점 칸이 모자란 셸 카드
            }
        }
        catch (const std::exception& e) {
            // Skip unparseable lines
            continue;
        }
        if (sectionEnded) break;

        reportProgress(tpos);
    }

    return true;
}

// 옵션 변형 블록 하나를 읽는다(2026-12-04 · D17). 카드 경계는 정본이 정한다 — 솔리드 · 두께 셸 BETA 는 `elementCardSpan`(Card 1 의 칸 ·
// 그 파트의 ELFORM 이 말하는 절점 수 — 변환 옵션은 원래 절점), COMPOSITE 는 Card 1 뒤 층 카드(`compositePlyLine`)가 이어지는 데까지.
// 카드 안의 빈 줄은 카드 한 줄이고(격자 색인 `ecWalk` 와 같다) 주석은 건너뛴다. 절점은 정본의 절점 줄 · 칸에서 읽는다 —
//   솔리드: 절점 수 옵션(`_H20` …)이나 그 파트의 고차 ELFORM 이면 2차 솔리드(`addSecondOrderSolid` — 코너 자리 + 전체 절점), 아니면 앞 8 칸
//           (사면체 · 쐐기는 맨 `*ELEMENT_SOLID` 와 같은 판정) · 두께 셸: N1..N8(`thickShellIds`) · 셸: N1..N4(QUAD4 — 맨 셸과 같은 꼴)
// 절점 카드 뒤의 덧카드(ORTHO 의 A · D · DOF 의 NS · BETA · 층)는 원문 그대로 `Mesh::elementVariants` 에 — 쓰는 쪽이 키워드째 되쓴다.
// 카드가 모자라게 끝나면(키워드 · 파일 끝) 있는 것만 담는다(빈 절점 칸은 0 — 2차 솔리드는 `partIncompleteSolids` 에 센다)
bool KFileReader::parseElementVariantSection(std::istream& file) {
    const ElementKeywordInfo info = parseElementKeyword(currentKeywordLine_);
    const int fw = sectionFieldWidth();
    const int kwIdx = mesh_.variantKeywordIndex(info.keyword);
    const bool composite = info.dataDependent;
    std::streampos lastPos;
    // 다음 줄을 읽는다 — 주석은 건너뛴다. 키워드 줄이면 되돌리고 false
    auto nextLine = [&](std::string& out) -> bool {
        while (true) {
            lastPos = file.tellg();
            if (!std::getline(file, out)) return false;
            currentLine_++;
            linesProcessed_++;
            if (!out.empty() && out.back() == '\r') out.pop_back();
            if (isCommentLine(out)) continue;
            if (isKeywordLine(out)) {
                file.clear();
                file.seekg(lastPos);
                currentLine_--;
                linesProcessed_--;
                return false;
            }
            return true;
        }
    };
    std::string pending;   // COMPOSITE — 층 카드를 엿보다 읽은 다음 요소의 Card 1
    bool havePending = false;
    while (true) {
        std::string card1;
        if (havePending) { card1 = pending; havePending = false; }
        else if (!nextLine(card1)) break;
        if (card1.find_first_not_of(" \t") == std::string::npos) continue;   // 카드 밖의 빈 줄
        const std::vector<std::string> f = deckscan::cardFields(card1, fw);
        const int eid = parseInt(f.empty() ? std::string() : f[0]);
        const int pid = f.size() > 1 ? parseInt(f[1]) : 0;
        int pidN = 0;   // 그 파트의 고차 ELFORM 이 말하는 절점 수(솔리드 · 변환 옵션 아님 — 변환 옵션 카드는 원래 절점이다)
        if (info.family == ElemFamily::SOLID && !info.conversion) {
            auto it = pidHighOrderNodes_.find(pid);
            if (it != pidHighOrderNodes_.end()) pidN = it->second;
        }
        std::vector<std::string> card{card1};
        ElementCardSpan span;
        bool ended = false;
        if (composite) {
            span.lines = 1; span.nodeFirst = 0; span.nodeLines = 1; span.nodeFieldSkip = 2;
            std::string more;
            while (nextLine(more)) {
                if (more.find_first_not_of(" \t") == std::string::npos) continue;   // 층 카드 사이 빈 줄은 건너뛴다
                if (!compositePlyLine(more, fw)) { pending = more; havePending = true; break; }
                card.push_back(more);
            }
        } else {
            span = elementCardSpan(info, f, pidN);
            while (static_cast<int>(card.size()) < span.lines) {
                std::string more;
                if (!nextLine(more)) { ended = true; break; }
                card.push_back(more);   // 카드 안의 빈 줄도 한 줄이다
            }
        }
        if (eid > 0) {
            // 절점 — 정본의 절점 줄(카드 안 차례)과 칸. 한 줄에 열 칸(8칸 표)까지
            std::vector<int> nodes;
            for (int k = span.nodeFirst; k < span.nodeFirst + span.nodeLines; ++k) {
                const size_t from = (k == span.nodeFirst) ? static_cast<size_t>(span.nodeFieldSkip) : 0u;
                if (k >= static_cast<int>(card.size())) {   // 카드가 모자랐다 — 그 줄의 칸은 0
                    for (size_t q = from; q < 10; ++q) nodes.push_back(0);
                    continue;
                }
                const auto nf = deckscan::cardFields(card[static_cast<size_t>(k)], fw);
                for (size_t q = from; q < 10; ++q) nodes.push_back(q < nf.size() ? parseInt(nf[q]) : 0);
            }
            if (info.family == ElemFamily::SOLID) {
                int want = info.optionNodes > 0 ? info.optionNodes : pidN;
                if (want == 0 && mesh_.partSolidElform.count(pid) && nodes.size() >= 10 &&
                    std::all_of(nodes.begin(), nodes.begin() + 10, [](int v) { return v > 0; })) want = 10;   // 맨 카드와 같다 — 섹션이 고차가 아닌데 N9 · N10 이 찼다
                if (want > 0) {
                    // 2차 솔리드 — 절점 수 옵션 · 그 파트의 고차 ELFORM. 칸 수를 그 절점 수로 맞춘다(모자란 칸은 0)
                    nodes.resize(static_cast<size_t>(want), 0);
                    addSecondOrderSolid(eid, pid, nodes, want);
                } else {
                    std::array<int, 8> c{};
                    for (size_t q = 0; q < 8 && q < nodes.size(); ++q) c[q] = nodes[q];
                    Element elem(eid, pid, c);
                    int turn = 0;
                    if (c[4] == c[3] && c[5] == c[3] && c[6] == c[3] && c[7] == c[3]) elem.type = ElementType::TET4;
                    else if (detectAndNormalizePenta6(c, turn)) { elem.nodeIds = c; elem.type = ElementType::PENTA6; }
                    addReadElement(mesh_, elem, turn);
                }
            } else if (info.family == ElemFamily::TSHELL) {
                std::array<int, 8> c{};
                for (size_t q = 0; q < 8 && q < nodes.size(); ++q) c[q] = nodes[q];
                addReadElement(mesh_, Element(eid, pid, c));
                mesh_.thickShellIds.insert(eid);
            } else {   // 셸 COMPOSITE — 맨 셸과 같은 꼴(N1..N4, n5..n8 = n1..n4)
                std::array<int, 8> c{};
                for (size_t q = 0; q < 4 && q < nodes.size(); ++q) c[q] = c[q + 4] = nodes[q];
                std::array<int, 4> mid{0, 0, 0, 0};   // 2차 셸의 N5-N8(δ8a N8)
                bool any = false;
                for (size_t q = 0; q < 4 && 4 + q < nodes.size(); ++q) { mid[q] = nodes[4 + q]; any = any || mid[q] > 0; }
                normalizeTriangleShell(c, mid);
                Element elem(eid, pid, c);
                elem.type = ElementType::QUAD4;
                addReadElement(mesh_, elem);
                if (any) mesh_.shellMidNodes[eid] = mid;
            }
            // 덧카드 — 절점 줄 뒤(ORTHO A · D · DOF NS · BETA · 층). 원문 그대로
            Mesh::ElementVariant v;
            v.kw = kwIdx;
            v.fw = fw;
            for (size_t k = static_cast<size_t>(span.nodeFirst + span.nodeLines); k < card.size(); ++k) v.extra.push_back(card[k]);
            // ★솔리드 `_DOF` 의 스칼라 절점 — 덧카드의 마지막(Card 6) 칸 3-10(NS1-NS8 · 칸 1 · 2 는 빈칸, Vol_I 163957-163990)을 메시에
            //   담는다(2026-12-04 · 사용자 결정 「_DOF 스칼라 절점 읽기」). 카드가 모자라게 끝났으면 읽지 않는다(그 줄이 NS 카드가 아니다)
            if (info.dof && !v.extra.empty() && static_cast<int>(v.extra.size()) == info.extraCards) {
                const auto nf = deckscan::cardFields(v.extra.back(), fw);
                std::vector<int> ns;
                for (size_t q = 2; q < 10 && q < nf.size(); ++q) {
                    const int s2 = parseInt(nf[q]);
                    if (s2 != 0) ns.push_back(s2);
                }
                if (!ns.empty()) mesh_.elementScalarNodes[eid] = std::move(ns);
            }
            mesh_.elementVariants[eid] = std::move(v);
        }
        if (ended) break;
        reportProgress(file.tellg());
    }
    return true;
}

bool KFileReader::parseSectionShellSection(std::istream& file) {
    // *SECTION_SHELL format (LS-DYNA):
    // Card 1: SECID(10) ELFORM(10) SHRF(10) NIP(10) PROPT(10) QR/IRID(10) ICOMP(10) SETYP(10)
    // Card 2: T1(10) T2(10) T3(10) T4(10) NLOC(10) MAREA(10) IDOF(10) EDGSET(10)
    // We extract SECID from card 1 and T1 from card 2.
    // ★한 키워드 아래 쌓인 묶음마다(2026-12-26) — 묶음의 줄 수는 번호 훑기와 같은 셈이다(sectionSetRows). 예전엔 첫 묶음만 읽어 둘째 섹션을 쓰는 셸의 두께를 몰랐고
    //   (formstrain 은 그 파트를 말없이 건너뛰었다 · rc 0), 빈 제목 줄을 건너뛰어 Card 1 을 제목으로 읽었다
    const int cw = cardFieldWidth();   // LONG 이면 20
    const size_t title = currentKeyword_.find("TITLE") != std::string::npos ? 1 : 0;
    std::vector<std::string> rows;   // 블록의 데이터 줄 — 빈 줄도 카드다
    std::string line;
    for (std::streampos at = file.tellg(); std::getline(file, line); at = file.tellg()) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (isKeywordLine(line)) { file.seekg(at); break; }
        currentLine_++;
        linesProcessed_++;
        if (!isCommentLine(line)) rows.push_back(line);
    }
    auto first = [&](const std::string& l) {   // 첫 칸 — 칸보다 짧은 줄은 첫 낱말
        if ((int)l.length() >= cw) return l.substr(0, cw);
        const auto words = tokenize(l);
        return words.empty() ? std::string() : words[0];
    };
    auto keep = [&](size_t card1) {   // 그 묶음의 섹션을 담는다 — 번호나 두께를 못 읽으면 false
        int id = 0;
        double t = 0.0;
        try { id = parseInt(first(rows[card1])); } catch (...) {}
        try { t = parseDouble(first(rows[card1 + 1])); } catch (...) {}
        if (id > 0 && t > 0) mesh_.shellSections[id] = SectionShellData(id, t);
        return id > 0 && t > 0;
    };
    bool any = false;
    for (size_t a = 0; a + title + 1 < rows.size();) {
        any = keep(a + title) || any;
        const int n = sectionSetRows("*SECTION_SHELL", rows[a + title], cw);
        if (n < 0) break;
        a += title + static_cast<size_t>(n);
    }
    if (!any) {   // 카드 사이에 빈 줄이 낀 덱 — 예전처럼 빈 줄을 건너 첫 묶음만
        rows.erase(std::remove(rows.begin(), rows.end(), std::string()), rows.end());
        if (rows.size() > title + 1) keep(title);
    }
    return true;
}

bool KFileReader::parsePartSection(std::istream& file) {
    std::string line;
    std::streampos lastPos;
    bool foundData = false;
    bool readTitle = false;
    std::string partTitle;

    // *PART format (with title):
    // Line 1: title (text, e.g., "Flex-Dummy")
    // Line 2: pid, secid, mid, eosid, hgid, grav, adpopt, tmid

    int pid = 0, secid = 0, mid = 0;

    while (true) {
        lastPos = file.tellg();  // Save position BEFORE reading line
        if (!std::getline(file, line)) break;

        currentLine_++;
        linesProcessed_++;

        // Normalize line endings
        if (!line.empty() && line.back() == '\r') {
            line.pop_back();
        }

        // ★빈 줄도 카드다 — 제목 자리의 빈 줄은 빈 제목이다(Vol_I *PART Card 1 HEADING · 이월 적용 indexParts · extract-parts 와 같은 규칙 ·
        //   2026-12-19). 예전엔 빈 줄을 건너뛰어 다음 줄(카드)을 제목으로 삼고 그 파트를 잃었다 — `info` 의 Parts · modelmeta 의 재질이 모자랐다
        //   (저장소 · /data 말뭉치 888 덱 가운데 69 — KooCAE 낙하 덱이 빈 제목으로 쓴다). 카드 자리의 빈 줄은 예전처럼 건너뛴다
        if (line.empty()) {
            if (!readTitle) {
                partTitle.clear();
                readTitle = true;
            }
            continue;
        }

        // Skip comment lines
        if (isCommentLine(line)) {
            continue;
        }

        // Check for new keyword (end of PART section)
        if (isKeywordLine(line)) {
            file.seekg(lastPos);
            currentLine_--;
            return true;
        }

        // First non-comment line is the title - read it
        if (!readTitle) {
            partTitle = trim(line);
            readTitle = true;
            continue;
        }

        // Parse part data (second non-comment line)
        try {
            auto tokens = tokenize(line);
            if (tokens.size() >= 3) tokens = cardcut::partCells(line, cardFieldWidth());   // 칸으로 읽는다(낱말로만 읽으면 맞붙은 두 칸이 한 번호가 된다)
            if (tokens.size() >= 3) {
                pid = parseInt(tokens[0]);
                secid = parseInt(tokens[1]);
                mid = parseInt(tokens[2]);
            }
            else if (line.length() >= 30) {
                // ⚠ `*PART` 의 데이터 카드는 **10칸**이다. 매뉴얼 룰러가
                // `$---+--PID----+SECID----+--MID----` 로 10자 단위다(Vol_I, 각 그룹 정확히 10자).
                // 예전에는 여기서 8칸으로 읽었다 — 칸을 꽉 채운 10칸 덱(공백이 없어 자유형식
                // 분해가 실패해 이 폴백으로 오는 덱)에서 PID/SECID/MID 를 어긋나게 읽는다.
                const int cw = cardFieldWidth();   // LONG 이면 20(이 갈래는 칸이 꽉 차 낱말로 못 가른 줄)
                pid = parseInt(line.substr(0, cw));
                secid = parseInt(line.substr(cw, cw));
                mid = parseInt(line.substr(2 * cw, cw));
            }
            else if (line.length() >= 24) {
                // 8칸으로 쓴 덱을 위한 2차 폴백 — 이 리포가 쓰는 "고정폭 우선 → 폴백" 규율이다.
                pid = parseInt(line.substr(0, 8));
                secid = parseInt(line.substr(8, 8));
                mid = parseInt(line.substr(16, 8));
            }

            if (pid > 0) {
                mesh_.addPart(pid, secid, mid, partTitle);
                foundData = true;

                // Reset for next part
                readTitle = false;
                partTitle.clear();
                pid = 0;
                secid = 0;
                mid = 0;
            }
        }
        catch (const std::exception& e) {
            // Non-fatal, just skip
        }

        // Continue reading next part (don't break!)
        if (foundData) {
            foundData = false;  // Reset for next part
        }
    }

    return true;
}

// `&변수` 로 적은 재질 카드 — *PARAMETER 의 값으로 적은 줄을 새 리더로 읽어 그 재질을 갈아 끼운다(2026-12-26 — 예전엔 PR 이 `&pr` 이면 0 으로 실어 assemble 의
// replace 가 nu 0 의 응력을 쓰고 modelmeta 가 nu 0 을 냈다). 정의는 카드 뒤에 올 수도 있어 다 읽은 뒤에 한다. 못 푼 칸은 아래 `addElasticMaterial` 의 규칙이다
void KFileReader::solveVariableMaterials(std::istream& file) {
    std::vector<std::string> mats{"*KEYWORD"}, rest, params;
    std::vector<std::string>* to = nullptr;
    bool includes = false;
    file.clear();
    file.seekg(0, std::ios::beg);
    for (std::string l; std::getline(file, l);) {
        if (!l.empty() && l.back() == '\r') l.pop_back();
        if (isKeywordLine(l)) {
            const std::string kw = extractKeyword(l);
            if (kw == "END") break;
            includes = includes || kw.rfind("INCLUDE", 0) == 0;
            to = kw.rfind("PARAMETER", 0) == 0 ? &rest : isSupportedMaterial(kw) ? &mats : nullptr;
            if (to == &mats) l = "*" + kw + (keywordFieldWidth(l, deckFw_) >= 20 ? "+" : "-");   // 폭을 키워드 줄에 옮긴다
        }
        if (to) to->push_back(l);
    }
    mergemat::parameterBlocks(rest, deckFw_, params);
    // 인클루드의 *PARAMETER 도 본다(2026-12-26) — 먼저 끌어온 파일의 정의가 이기므로(Vol_I 36-6) 주 덱의 값만 보고 정하면 틀린 E 다. 갈리면 풀지 않는다
    if (includes && !includesOf_.empty()) {
        try { mergemat::includedParameterBlocks(includesOf_, deckFw_, params); } catch (const include_closure::TooLarge&) { return; }
    }
    const auto solved = mergemat::withParameterValues(mats, params);
    if (solved == mats) return;
    const Mesh m = KFileReader().readLines(solved, "*MAT");
    for (const auto& [mid, mat] : m.materials) mesh_.materials[mid] = mat;
}

// 재질 Card 1(MID RO E PR …)을 메시에 싣고 E 를 돌려준다(음수면 곡선 번호라 카드가 하나 더 온다). 칸은 응력 op · modelmeta 와 같은 자(`mergemat::elasticCard`)가
// 읽는다(2026-12-26 — 예전엔 네 칸이 다 있는 줄만 읽어 PR 칸 앞에서 끝난 재질이 메시에 없었다 · neutralaxis rc 1 「E 를 못 읽었다」). 빈 PR 은 0 이고(Vol_II
// *MAT_ELASTIC Card 1 의 Default) 수가 아닌 E(`&E` · `2.1x5`)는 싣지 않는다. 수가 아닌 PR 은 NaN 이다 — 「모른다」(E 만 쓰는 op 은 그대로 돌고 `isValid` 는 거짓이다)
double KFileReader::addElasticMaterial(const std::string& card1) {
    const auto c = mergemat::elasticCard("*" + currentKeyword_, card1, cardFieldWidth());
    const double E = c.E.kind == mergemat::Cell::Kind::Number ? c.E.v : 0;
    const int mid = parseInt(deckscan::firstField(card1, cardFieldWidth()));
    const bool noPr = c.nu.kind == mergemat::Cell::Kind::Variable || c.nu.kind == mergemat::Cell::Kind::Text;
    if (mid > 0 && E > 0) mesh_.addMaterial(mid, E, noPr ? std::nan("") : c.nu.v, c.rho.v);
    variableMaterial_ = variableMaterial_ || card1.find_first_of("&<") != std::string::npos;
    return E;
}

bool KFileReader::parseMatElasticSection(std::istream& file) {
    std::string line;
    std::streampos lastPos;
    int dataLineCount = 0;

    // Check if this is a _TITLE variant (has an extra title line to skip)
    bool hasTitle = (currentKeyword_.find("_TITLE") != std::string::npos);
    bool titleSkipped = false;

    // *MAT_ELASTIC format:
    // Card 1: mid, ro, e, pr, da, db, not used, not used
    // (mid=material ID, ro=density, e=Young's modulus, pr=Poisson's ratio)

    double E = 0;

    while (true) {
        lastPos = file.tellg();
        if (!std::getline(file, line)) break;

        currentLine_++;
        linesProcessed_++;

        // Normalize line endings
        if (!line.empty() && line.back() == '\r') {
            line.pop_back();
        }

        // Skip comment lines
        if (isCommentLine(line)) {
            continue;
        }

        // Check for new keyword
        if (isKeywordLine(line)) {
            file.seekg(lastPos);
            currentLine_--;
            return true;
        }

        // Skip title line for _TITLE variants — 빈 제목 줄도 제목이다(예전엔 빈 줄을 먼저 건너 Card 1 을 제목으로 버렸다 · 3차 3판 L-12)
        if (hasTitle && !titleSkipped) {
            titleSkipped = true;
            continue;
        }

        // 묶음 앞의 빈 줄은 여백이다. Card 1 뒤의 빈 줄은 카드다(비어 있어도 와야 하는 카드 — `*MAT_RIGID` 의 Card 2 · 3) — 예전엔 건너
        // 다음 묶음의 줄을 이 묶음의 카드로 셌다
        if (dataLineCount == 0 && line.find_first_not_of(" \t") == std::string::npos) {
            continue;
        }

        // Parse material data (first data line contains the essential info)
        if (dataLineCount == 0) {
            E = addElasticMaterial(line);
        }

        dataLineCount++;

        // 묶음 한 벌은 Card 1 — E < 0 이면 Card 1.1 이 하나 더 온다(Vol II *MAT_ELASTIC · 공용 재질 훑기 `matids` 와 같다)
        if (dataLineCount >= (E < 0 ? 2 : 1)) {
            break;
        }
    }

    return true;
}

bool KFileReader::parseMatPlasticSection(std::istream& file) {
    std::string line;
    std::streampos lastPos;
    int dataLineCount = 0;

    // Check if this is a _TITLE variant (has an extra title line to skip)
    bool hasTitle = (currentKeyword_.find("_TITLE") != std::string::npos);
    bool titleSkipped = false;

    // *MAT_PIECEWISE_LINEAR_PLASTICITY format (4 cards):
    // Card 1: mid, ro, e, pr, sigy, etan, fail, tdel
    // Card 2: c, p, lcss, lcsr, vp, lcf, (not used), (not used)
    // Card 3: eps1, eps2, eps3, eps4, eps5, eps6, eps7, eps8
    // Card 4: es1, es2, es3, es4, es5, es6, es7, es8

    while (true) {
        lastPos = file.tellg();
        if (!std::getline(file, line)) break;

        currentLine_++;
        linesProcessed_++;

        // Normalize line endings
        if (!line.empty() && line.back() == '\r') {
            line.pop_back();
        }

        // Skip comment lines
        if (isCommentLine(line)) {
            continue;
        }

        // Check for new keyword
        if (isKeywordLine(line)) {
            file.seekg(lastPos);
            currentLine_--;
            return true;
        }

        // Skip title line for _TITLE variants — 빈 제목 줄도 제목이다(예전엔 빈 줄을 먼저 건너 Card 1 을 제목으로 버렸다 · 3차 3판 L-12)
        if (hasTitle && !titleSkipped) {
            titleSkipped = true;
            continue;
        }

        // 묶음 앞의 빈 줄은 여백이다. Card 1 뒤의 빈 줄은 카드다(비어 있어도 와야 하는 카드 — `*MAT_RIGID` 의 Card 2 · 3) — 예전엔 건너
        // 다음 묶음의 줄을 이 묶음의 카드로 셌다
        if (dataLineCount == 0 && line.find_first_not_of(" \t") == std::string::npos) {
            continue;
        }

        // Parse first card (contains mid, ro, e, pr, sigy)
        if (dataLineCount == 0) {
            const auto f = deckscan::cardFields(line, cardFieldWidth());
            const int mid = f.empty() ? 0 : parseInt(f[0]);
            const double sigy = f.size() >= 5 ? parseDouble(f[4]) : 0;
            if (addElasticMaterial(line) > 0 && mid > 0 && sigy > 0) mesh_.materials[mid].sigy = sigy;
        }

        dataLineCount++;

        // Read all 4 data lines for MAT_PIECEWISE_LINEAR_PLASTICITY
        if (dataLineCount >= 4) {
            break;
        }
    }

    return true;
}

bool KFileReader::parseMatRigidSection(std::istream& file) {
    std::string line;
    std::streampos lastPos;
    int dataLineCount = 0;

    // Check if this is a _TITLE variant (has an extra title line to skip)
    bool hasTitle = (currentKeyword_.find("_TITLE") != std::string::npos);
    bool titleSkipped = false;

    // *MAT_RIGID format (3 cards):
    // Card 1: mid, ro, e, pr, n, couple, m, alias
    // Card 2: cmo, con1, con2
    // Card 3: lco or a1, a2, a3, v1, v2, v3
    // We only need Card 1 for basic material properties

    while (true) {
        lastPos = file.tellg();
        if (!std::getline(file, line)) break;

        currentLine_++;
        linesProcessed_++;

        // Normalize line endings
        if (!line.empty() && line.back() == '\r') {
            line.pop_back();
        }

        // Skip comment lines
        if (isCommentLine(line)) {
            continue;
        }

        // Check for new keyword
        if (isKeywordLine(line)) {
            file.seekg(lastPos);
            currentLine_--;
            return true;
        }

        // Skip title line for _TITLE variants — 빈 제목 줄도 제목이다(예전엔 빈 줄을 먼저 건너 Card 1 을 제목으로 버렸다 · 3차 3판 L-12)
        if (hasTitle && !titleSkipped) {
            titleSkipped = true;
            continue;
        }

        // 묶음 앞의 빈 줄은 여백이다. Card 1 뒤의 빈 줄은 카드다(비어 있어도 와야 하는 카드 — `*MAT_RIGID` 의 Card 2 · 3) — 예전엔 건너
        // 다음 묶음의 줄을 이 묶음의 카드로 셌다
        if (dataLineCount == 0 && line.find_first_not_of(" \t") == std::string::npos) {
            continue;
        }

        // Parse first card (contains mid, ro, e, pr)
        if (dataLineCount == 0) {
            addElasticMaterial(line);
        }

        dataLineCount++;

        // Read all 3 data lines for MAT_RIGID
        if (dataLineCount >= 3) {
            break;
        }
    }

    return true;
}

bool KFileReader::parseMatViscoelasticSection(std::istream& file) {
    std::string line;
    std::streampos lastPos;
    int dataLineCount = 0;

    // Check if this is a _TITLE variant (has an extra title line to skip)
    bool hasTitle = (currentKeyword_.find("_TITLE") != std::string::npos);
    bool titleSkipped = false;

    // *MAT_VISCOELASTIC format (1 card):
    // Card 1: mid, ro, bulk, g0, gi, beta
    // mid = material ID
    // ro = density
    // bulk = bulk modulus (K)
    // g0 = short-time shear modulus
    // gi = long-time shear modulus (equilibrium, t->infinity)
    // beta = decay constant
    //
    // For prestress calculation, use gi (long-time/equilibrium shear modulus)
    // Convert to E and nu:
    //   E = 9*K*G / (3*K + G)
    //   nu = (3*K - 2*G) / (2*(3*K + G))

    int mid = 0;
    double density = 0, bulk = 0, g0 = 0, gi = 0;

    while (true) {
        lastPos = file.tellg();
        if (!std::getline(file, line)) break;

        currentLine_++;
        linesProcessed_++;

        if (!line.empty() && line.back() == '\r') {
            line.pop_back();
        }

        if (isCommentLine(line)) {
            continue;
        }

        if (isKeywordLine(line)) {
            file.seekg(lastPos);
            currentLine_--;
            return true;
        }

        // Skip title line for _TITLE variants — 빈 제목 줄도 제목이다
        if (hasTitle && !titleSkipped) {
            titleSkipped = true;
            continue;
        }

        if (line.find_first_not_of(" \t") == std::string::npos) {   // 묶음 앞의 빈 줄은 여백이다
            continue;
        }

        if (dataLineCount == 0) {
            try {
                // LS-DYNA default: fixed format (10-character fields)
                variableMaterial_ = variableMaterial_ || line.find_first_of("&<") != std::string::npos;
                auto tokens = deckscan::cardFields(line, cardFieldWidth());   // 줄 끝의 `$` 글은 칸이 아니다
                if (tokens.size() >= 5) {
                    mid = parseInt(tokens[0]);
                    density = parseDouble(tokens[1]);
                    bulk = parseDouble(tokens[2]);
                    g0 = parseDouble(tokens[3]);
                    gi = parseDouble(tokens[4]);
                }

                if (mid > 0 && bulk > 0 && gi > 0) {
                    // Use gi (long-time shear modulus) for equilibrium state
                    double G = gi;
                    double K = bulk;
                    double E = 9.0 * K * G / (3.0 * K + G);
                    double nu = (3.0 * K - 2.0 * G) / (2.0 * (3.0 * K + G));
                    mesh_.addMaterial(mid, E, nu, density);
                }
                // BULK 나 GI 를 수로 읽지 못했다(못 푼 `&변수` · 글) — *MAT_027 과 같이 「모른다」 로 싣는다. 예전엔 말없이 빠졌고 글이 섞인 수(`1000x`)는
                // 앞머리만 읽었다(2026-12-28). 둘 다 읽었는데 0 이하면 예전처럼 싣지 않는다
                const auto unread = [](const std::string& t) { double v = 0; return !deckscan::trim(t).empty() && !cards::wholeReal(t, v); };
                if (mid > 0 && tokens.size() >= 5 && (unread(tokens[2]) || unread(tokens[4]))) mesh_.addMaterial(mid, 0.0, std::nan(""), density);
            }
            catch (const std::exception& e) {
                // Non-fatal, just skip
            }
        }

        dataLineCount++;

        if (dataLineCount >= 1) {
            break;
        }
    }

    return true;
}

void KFileReader::skipToNextKeyword(std::istream& file) {
    std::string line;
    std::streampos lastPos;

    while (true) {
        lastPos = file.tellg();
        if (!std::getline(file, line)) break;

        currentLine_++;

        // Normalize line endings (critical for cross-platform compatibility)
        if (!line.empty() && line.back() == '\r') {
            line.pop_back();
        }

        // Skip empty lines and comments
        if (line.empty() || isCommentLine(line)) {
            continue;
        }

        if (isKeywordLine(line)) {
            // Seek back to re-read the keyword line
            file.seekg(lastPos);
            currentLine_--;
            break;
        }
    }
}

void KFileReader::skipDataLines(std::istream& file, int count) {
    std::string line;
    std::streampos lastPos;
    int skipped = 0;

    while (skipped < count) {
        lastPos = file.tellg();
        if (!std::getline(file, line)) break;

        currentLine_++;

        // Normalize line endings
        if (!line.empty() && line.back() == '\r') {
            line.pop_back();
        }

        // Skip empty lines and comments (don't count them)
        if (line.empty() || isCommentLine(line)) {
            continue;
        }

        // Check for new keyword (end of section)
        if (isKeywordLine(line)) {
            file.seekg(lastPos);
            currentLine_--;
            return;
        }

        skipped++;
    }
}

bool KFileReader::isKeywordLine(const std::string& line) const {
    if (line.empty()) return false;
    return line[0] == '*' && line.length() > 1 && std::isalpha(line[1]);
}

// 다음 키워드 전에 데이터 줄(빈 줄 · 주석 말고)이 더 있나 — 같은 키워드 아래 쌓인 다음 묶음을 읽으려고 엿본다. 읽은 자리는 되돌린다
bool KFileReader::moreSetData(std::istream& file) {
    const std::streampos pos = file.tellg();
    std::string line;
    bool more = false;
    while (std::getline(file, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.find_first_not_of(" \t") == std::string::npos || isCommentLine(line)) continue;
        more = !isKeywordLine(line);
        break;
    }
    file.clear();
    file.seekg(pos);
    return more;
}

bool KFileReader::isCommentLine(const std::string& line) const {
    if (line.empty()) return false;
    return line[0] == '$';
}

std::string KFileReader::extractKeyword(const std::string& line) const {
    // 이름 뽑기는 한 자리(`gridReaderKeywordName`) — 원본을 따라 쓰는 쓰기도 그것으로 블록을 가른다
    return gridReaderKeywordName(line);
}

std::vector<std::string> KFileReader::tokenize(const std::string& line) const {
    std::vector<std::string> tokens;
    std::string token;

    for (char c : line) {
        if (c == ',' || c == ' ' || c == '\t') {
            if (!token.empty()) {
                tokens.push_back(trim(token));
                token.clear();
            }
        } else {
            token += c;
        }
    }

    if (!token.empty()) {
        tokens.push_back(trim(token));
    }

    return tokens;
}

std::vector<std::string> KFileReader::tokenizeFixed(const std::string& line, int fieldWidth) const {
    if (cards::commaCard(line)) return deckscan::cardFields(line, fieldWidth);   // 쉼표 줄은 자유 형식(Vol_I) — 재질 카드가 이 길로 온다
    std::vector<std::string> tokens;

    for (size_t i = 0; i < line.length(); i += fieldWidth) {
        size_t len = std::min(static_cast<size_t>(fieldWidth), line.length() - i);
        std::string field = line.substr(i, len);
        tokens.push_back(trim(field));
    }

    return tokens;
}

std::string KFileReader::trim(const std::string& str) const {
    size_t start = 0;
    size_t end = str.length();

    while (start < end && std::isspace(str[start])) {
        start++;
    }
    while (end > start && std::isspace(str[end - 1])) {
        end--;
    }

    return str.substr(start, end - start);
}

double KFileReader::parseDouble(const std::string& str) const {
    return parseDoubleRange(str.data(), str.data() + str.size());
}

int KFileReader::parseInt(const std::string& str) const {
    return parseIntRange(str.data(), str.data() + str.size());
}

// 앞뒤 공백(`trim` 과 같은 isspace)을 뺀 범위
static void rdTrimRange(const char*& b, const char*& e) {
    while (b < e && std::isspace(static_cast<unsigned char>(*b))) ++b;
    while (e > b && std::isspace(static_cast<unsigned char>(e[-1]))) --e;
}

// 앞머리 실수(`cards::leadReal` — std::stod 규칙에 D 지수 · 지수 글자를 뺀 `2.1+5`). 못 읽거나 넘치면 0.0
double KFileReader::parseDoubleRange(const char* b, const char* e) const {
    double v = 0.0;
    cards::leadReal(b, e, v);
    return v;
}

// std::stoi 와 같은 규칙 — 숫자를 하나도 못 읽으면 0 · long 이나 int 를 넘으면 0 과 처음 자리를 적어 둔다(읽기 끝에 거절한다)
int KFileReader::parseIntRange(const char* b, const char* e) const {
    rdTrimRange(b, e);
    if (b == e) return 0;
    char buf[64];
    const size_t n = static_cast<size_t>(e - b);
    std::string longText;
    const char* text = buf;
    if (n >= sizeof(buf)) { longText.assign(b, e); text = longText.c_str(); }
    else { std::memcpy(buf, b, n); buf[n] = '\0'; }
    const int savedErrno = errno;
    errno = 0;
    char* end = nullptr;
    const long v = std::strtol(text, &end, 10);
    const bool range = (errno == ERANGE);
    errno = savedErrno;
    if (end == text) return 0;
    if (range || v < static_cast<long>(INT_MIN) || v > static_cast<long>(INT_MAX)) {
        // 정수 꼴인데 int 를 넘는다 — 0 으로 읽으면 그 번호의 절점 · 요소가 조용히 빠진다. 처음 것을 적어 두고 읽기 끝에 거절한다
        if (intOverflow_.empty())
            intOverflow_ = std::to_string(currentLine_) + "째 줄의 정수 " + std::string(b, e);
        return 0;
    }
    return static_cast<int>(v);
}

int KFileReader::parseIntAt(const std::string& s, size_t pos, size_t n) const {
    if (pos > s.size()) (void)s.substr(pos, n);   // substr 와 같은 예외(std::out_of_range · 같은 글)
    const size_t m = std::min(n, s.size() - pos);
    return parseIntRange(s.data() + pos, s.data() + pos + m);
}

void KFileReader::reportProgress(std::streampos currentPos) {
    if (progressCallback_ && fileSize_ > 0) {
        int percent = static_cast<int>((static_cast<long>(currentPos) * 100) / fileSize_);
        progressCallback_(percent);
    }
}

bool KFileReader::isMaterialKeyword(const std::string& keyword) const {
    // Check if keyword starts with "MAT_" but exclude auxiliary cards
    if (keyword.find("MAT_") != 0) return false;
    // MAT_ADD_* are auxiliary cards, not material definitions
    if (keyword.find("MAT_ADD_") == 0) return false;
    return true;
}

bool KFileReader::isSupportedMaterial(const std::string& keyword) {
    // List of supported material keywords
    if (keyword.find("MAT_ELASTIC") == 0 || keyword.find("MAT_001") == 0) return true;
    if (keyword.find("MAT_PIECEWISE_LINEAR_PLASTICITY") == 0 || keyword.find("MAT_024") == 0) return true;
    if (keyword.find("MAT_RIGID") == 0 || keyword.find("MAT_020") == 0) return true;
    if (keyword.find("MAT_VISCOELASTIC") == 0 || keyword.find("MAT_006") == 0) return true;
    if (keyword.find("MAT_GENERAL_VISCOELASTIC") == 0 || keyword.find("MAT_076") == 0) return true;
    if (keyword.find("MAT_MOONEY-RIVLIN_RUBBER") == 0 || keyword.find("MAT_027") == 0) return true;
    return false;
}

bool KFileReader::parseMatMooneyRivlinSection(std::istream& file) {
    std::string line;
    std::streampos lastPos;
    int dataLineCount = 0;
    bool readTitle = false;
    std::string matTitle;

    // *MAT_MOONEY-RIVLIN_RUBBER format:
    // Line 0 (optional): title
    // Line 1: MID, RHO, PR, A, B, REF
    // Line 2: SGL, SW, ST, LCID — 비어 있어도 오는 카드다(Vol_II *MAT_027 · 쌓인 다음 재질은 그 뒤부터)
    //
    // For prestress calculation, we need:
    // - PR (Poisson's ratio)
    // - A, B (Mooney-Rivlin constants)
    //
    // Equivalent linear elastic moduli:
    // G0 = 2(A + B)  (initial shear modulus)
    // E = 2*G0*(1 + PR)
    // nu = PR
    // 곡선(Card 2 의 LCID)을 주면 A · B 는 쓰이지 않는다(Vol_II 2-279) — E 를 셈하지 않고 0(모른다)으로 둔다(2026-12-26)

    int mid = 0;
    double rho = 0.0, pr = 0.0, a = 0.0, b = 0.0;

    while (true) {
        lastPos = file.tellg();
        if (!std::getline(file, line)) break;

        currentLine_++;
        linesProcessed_++;

        // Normalize line endings
        if (!line.empty() && line.back() == '\r') {
            line.pop_back();
        }

        // Skip comments
        if (isCommentLine(line)) {
            continue;
        }

        // Check for new keyword
        if (isKeywordLine(line)) {
            file.seekg(lastPos);
            file.clear();
            currentLine_--;
            return true;
        }

        // Check if this is title line (for _TITLE variant) — 빈 제목 줄도 제목이다
        if (currentKeyword_.find("_TITLE") != std::string::npos && !readTitle) {
            matTitle = line;
            readTitle = true;
            continue;
        }

        if (dataLineCount == 0 && line.find_first_not_of(" \t") == std::string::npos) {   // 묶음 앞의 빈 줄은 여백이다
            continue;
        }

        if (++dataLineCount == 1) {
            // Parse first data line using fixed-width format (10 chars per field — LONG 이면 20)
            auto tokens = deckscan::cardFields(line, cardFieldWidth());   // 줄 끝의 `$` 글은 칸이 아니다
            variableMaterial_ = variableMaterial_ || line.find_first_of("&<") != std::string::npos;
            // 빈 칸은 0. 못 푼 변수와 글은 「모른다」 — 예전엔 글을 0 으로 읽어 PR `abc` 인 고무에 nu 0 · E 4(A + B) 를 냈다(2026-12-28)
            const auto num = [&](size_t k) { double v = 0; return deckscan::trim(tokens[k]).empty() || cards::wholeReal(tokens[k], v) ? v : std::nan(""); };

            // Minimum required: MID, RHO, PR, A (B and REF are optional)
            if (tokens.size() >= 4) {
                mid = parseInt(tokens[0]);
                rho = parseDouble(tokens[1]);
                pr = num(2);
                a = num(3);
                b = (tokens.size() >= 5) ? num(4) : 0.0;
                // ref = (tokens.size() >= 6) ? parseDouble(tokens[5]) : 0.0;  // Not needed

                // Calculate equivalent linear elastic properties
                // Initial shear modulus: G0 = 2(A + B)
                double G = 2.0 * (a + b);

                // Young's modulus: E = 2*G*(1 + nu)
                double E = 2.0 * G * (1.0 + pr);

                // Create material
                MaterialData mat;
                mat.id = mid;
                mat.density = rho;
                mat.E = std::isnan(E) ? 0.0 : E;
                mat.nu = pr;

                if (!matTitle.empty()) {
                    mat.name = matTitle;
                } else {
                    mat.name = "MAT_" + std::to_string(mid);
                }

                mesh_.addMaterial(mat);
            }
        } else {
            variableMaterial_ = variableMaterial_ || line.find_first_of("&<") != std::string::npos;   // LCID 가 `&변수` 면 푼 값으로 다시 본다(0 이면 곡선이 없다)
            const auto it = mesh_.materials.find(mid);
            if (it != mesh_.materials.end() && !mergemat::rubberCurve(line, cardFieldWidth()).empty()) it->second.E = 0;
            return true;   // Card 2 까지가 묶음 한 벌이다
        }

        reportProgress(file.tellg());
    }

    return true;
}

} // namespace KooRemapper
