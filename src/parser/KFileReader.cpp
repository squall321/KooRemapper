#include "parser/DeckScan.h"   // isKeywordLine — 리더와 같은 1열 키워드 규칙(들여 쓴 `*` 줄은 데이터 · 3차 7판)
#include "parser/KFileReader.h"
#include "parser/DeckWriter.h"   // 쓰기 실패를 공용 기록에(3차 4판 L-18)
#include "parser/ElementCardLayout.h"
#include "parser/IncludeClosure.h"   // readFileWithIncludes — 닫힘을 펼치는 정본
#include "util/TempDeck.h"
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
//   n — 코너(N1..N4 · 사본 N5..N8 자리 포함), mid — 카드의 N5..N8. 고쳤으면 true
static bool normalizeOldTria6(std::array<int, 8>& n, std::array<int, 4>& mid) {
    if (!(n[3] > 0 && n[3] != n[2] && mid[0] > 0 && mid[1] > 0 && mid[2] == 0 && mid[3] == 0)) return false;
    mid = {n[3], mid[0], mid[1], mid[1]};
    n[3] = n[2];
    n[7] = n[6];
    return true;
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
    const auto clo = include_closure::read(at, mainLines);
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
                if (seenKeyword) continue;   // 인클루드 안의 *KEYWORD — 폭은 주 덱이 정한다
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
        m = readFile(tmp.string());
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

Mesh KFileReader::readFile(const std::string& filename) {
    std::ifstream file(filename, std::ios::binary);
    if (!file.is_open()) {
        errorMessage_ = "Cannot open file: " + filename;
        throw std::runtime_error(errorMessage_);
    }
    return readStream(file, filename);
}

Mesh KFileReader::readLines(const std::vector<std::string>& lines, const std::string& name) {
    std::stringstream file;
    for (const auto& l : lines) file << l << '\n';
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
        prescanPartSections(file);
        file.clear();
        file.seekg(elemStart);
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

    return std::move(mesh_);
}

// 2차 솔리드 하나를 담는다 — 코너는 위상 표 자리에, 덱 순서 전체 절점은 `Mesh::solidAllNodes` 에.
//   · ELFORM 16·17(10절점 사면체) — 코너는 N1..N4 다(매뉴얼 Fig 19-31 · 중간절점 N5..N10). TET4 와 같은 꼴
//     `[n1,n2,n3,n4,n4,n4,n4,n4]` 로 담고 종류를 `TET10` 으로 둔다 — 위상 정본(`topo::facesOf(TET10)`)이 사면체 면을 준다.
//     절점 카드의 N9 · N10 이 찬 요소는 섹션이 다른 정식(10 · 13 …)이거나 없어도 10 절점 사면체다(2026-12-23 — 절점이 8 개 이하인 꼴은 두 칸이
//     비고 20 개 이상은 절점 줄이 더 온다). 예전엔 앞 8칸을 육면체로 읽어 음의 야코비안 · 틀린 부피 · 틀린 면을 냈다.
//   · 23·24·29(20·27·64절점 육면체) — 앞 8칸이 코너다(예전과 같다 — 실측으로 1차와 단면이 같았다).
//   · 25·26·27·28 — 매뉴얼 본문에 코너 차례가 없다(「그림을 보라」뿐 · `*SECTION_SOLID` Remark 16 「개발 중」). 예전처럼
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

// *PART 와 *SECTION_SOLID 만 훑어 '이 파트 요소는 절점이 몇 개인가' 를 채운다.
// 요소·노드 줄은 건너뛰기만 하므로 파일을 한 번 더 읽는 비용뿐이다.
void KFileReader::prescanPartSections(std::istream& file) {
    std::map<int, int> secElform;   // SECID → ELFORM
    std::map<int, int> partSec;     // PID → SECID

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
        if (body.find(',') == std::string::npos && body.size() > idx * static_cast<size_t>(fw)) {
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
        if (body.find(',') == std::string::npos && body.size() > idx * static_cast<size_t>(fw)) {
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

    std::string line;
    int mode = 0;          // 0 = 관심 없음, 1 = *PART, 2 = *SECTION_SOLID
    int deckFw = 8;
    bool kwSeen = false;
    while (std::getline(file, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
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
            std::string up = line.substr(g);
            for (auto& c : up) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
            if (up.rfind("*PART", 0) == 0 && up.rfind("*PART_ADAPTIVE", 0) != 0) mode = 1;
            else if (up.rfind("*SECTION_SOLID", 0) == 0) mode = 2;
            else mode = 0;
            continue;
        }
        if (mode == 1) {
            // *PART 는 '제목 줄 + 카드 2' 가 반복된다. 제목 줄은 비어 있을 수 있으므로
            // PID·SECID 가 모두 양수인 줄만 카드 2 로 본다.
            int pid = field(line, 0), sec = field(line, 1);
            if (pid > 0 && sec > 0 && !partSec.count(pid)) partSec[pid] = sec;
        } else if (mode == 2) {
            // ELFORM 은 음수도 있다(−1 · −2 — 완전 적분 S/R, Vol_I *SECTION_SOLID). 예전엔 숫자만 받아 음수 ELFORM 파트를 몰랐다 —
            //   warpage 가 그 파트의 한 층 요소를 적분점마다 쓰려면 ELFORM 을 알아야 한다(2026-12-04 · 사용자 결정 「D17 에 넣는다」)
            int sid = field(line, 0), ef = field(line, 1);
            if (ef == 0) ef = negativeField(line, 1);
            if (sid > 0 && ef != 0 && !secElform.count(sid)) secElform[sid] = ef;
        }
    }

    for (const auto& ps : partSec) {
        auto it = secElform.find(ps.second);
        if (it == secElform.end()) continue;
        // ELFORM 자체를 메시에 남긴다 — 리더가 코너를 제자리에 놓고(`addSecondOrderSolid`), 그림 op 이 거절 판단에도 쓴다.
        mesh_.partSolidElform[ps.first] = it->second;
        int n = solidNodesFromElform(it->second);
        if (n > 0) pidHighOrderNodes_[ps.first] = n;
    }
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
                if (!parseMatViscoelasticSection(file)) {
                    return false;
                }
            }
            else if (currentKeyword_ == "MAT_MOONEY-RIVLIN_RUBBER" ||
                     currentKeyword_ == "MAT_MOONEY-RIVLIN_RUBBER_TITLE" ||
                     currentKeyword_ == "MAT_027" || currentKeyword_ == "MAT_027_TITLE") {
                if (!parseMatMooneyRivlinSection(file)) {
                    return false;
                }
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

// 토큰 하나가 숫자 **여러 개**를 품고 있나 — 고정형식 칸이 부호로 붙어 버린 흔적이다.
//
// 판정은 좁게 한다. 부호(`+`/`-`)가 **토큰 맨 앞도 아니고 지수 표기(`E`/`D` 바로 뒤)도 아닌**
// 자리에 나오면 그 토큰은 숫자 두 개가 붙은 것이다.
//   `-1.5`            → 맨 앞 부호, 정상
//   `1.0E-3`·`1.0D+3` → 지수 부호, 정상
//   `1.23E+01-2.34E+01` → 붙었다
// (범위 토큰에서 본다 — B16)
bool nd_hasGluedNumbers(const RdTok* toks, size_t n, size_t from, size_t to) {
    for (size_t i = from; i < to && i < n; ++i) {
        for (const char* c = toks[i].b + 1; c < toks[i].e; ++c) {
            if (*c != '+' && *c != '-') continue;
            const char prev = c[-1];
            if (prev == 'e' || prev == 'E' || prev == 'd' || prev == 'D') continue;
            return true;
        }
    }
    return false;
}


}  // namespace

bool KFileReader::parseNodeSection(std::istream& file) {
    std::string line;
    std::streampos lastPos;
    std::streamoff pos = file.tellg();   // 다음 줄의 자리 — 줄마다 tellg 하지 않는다(getlineTracked)
    int nodeCount = 0;
    int skippedLines = 0;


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

        // Parse node data
        // LS-DYNA format: nid, x, y, z [, tc, rc] (can be fixed or free format)
        // Fixed format: I8, 3E16.0, [2I8] (nid=8chars, x/y/z=16chars each, tc/rc=8chars each optional)
        // Minimum length for fixed format: 8 + 16 + 16 + 16 = 56 chars (without tc/rc)
        // With tc/rc: 56 + 8 + 8 = 72 chars
        bool parsed = false;
        try {
            // Try free format first (comma or space separated)
            // This handles most real-world k-files where data is space-separated
            RdTok tokens[6];
            const size_t ntok = tokenizeRanges(line, tokens, 6);   // tokenize 와 같은 가르기 — 줄마다 벡터를 짓지 않는다(B16)
            // ⚠ 토큰이 4개여도 자유형식이 아닐 수 있다 — 칸이 꽉 찬 고정형식 줄에서 좌표가
            // 부호로 **붙어 버리면** 한 토큰이 숫자 여러 개를 품는다. 그런데 TC/RC 칸의 `0` 두
            // 개가 토큰 수를 4로 만들어 이 자유형식 가지가 이겼다(2026-09-25 실측).
            //
            //   `       2 1.234567890E+01-2.345678900E+01-3.456789000E+01       0       0`
            //   → 토큰 ['2', '1.23…E+01-2.34…E+01-3.45…E+01', '0', '0']
            //   → x=12.345679 · y=0 · z=0   (참값 y=-23.456789 · z=-34.567890)
            //
            // **rc=0 이고 아무 말도 안 했다.** 표준 Vol_I 카드인데 기하가 조용히 뭉개진다.
            // 그래서 '붙은 숫자' 가 보이면 자유형식 결과를 채택하지 않고 고정폭으로 넘긴다.
            // 자유형식 우선 자체는 그대로 둔다 — 리포의 자체 산출 덱들이 그 순서에 기대고 있다.
            // ★번호 칸도 본다(2026-12-19 · 12차 K23 · deck_variants 두 갈래가 따로 잡음) — 음수 x 가 칸을 꽉 채우면 번호 칸에 붙는다
            //   (`      16-1.599999960e-03 …` · `       1-1.084202172E-19 …       1       0`). 예전엔 좌표 칸만 보아 그 토큰을 번호(앞머리 읽기)로 · y 를 x 로
            //   읽었다 — 다른 칸이 띄어 있으면 토큰 수가 맞아 자유형식이 이겼다(rc 0 · LS-PrePost 덱의 절점을 옮겨 다시 쓰면 생긴다 · 말뭉치 /data
            //   drop_attitude/taylor_A.k 의 info bbox 최대 (0.0212, 3.0, 3.0) · applyfold 도 같은 덱에서 「요구한 변환과 다르다」 로 멈췄다).
            //   NID · TC · RC 토큰 안의 부호는 숫자 둘이 붙은 흔적이다
            if (ntok >= 4 && !nd_hasGluedNumbers(tokens, std::min<size_t>(ntok, 6), 0, 6)) {
                int nid = parseIntRange(tokens[0].b, tokens[0].e);
                double x = parseDoubleRange(tokens[1].b, tokens[1].e);
                double y = parseDoubleRange(tokens[2].b, tokens[2].e);
                double z = parseDoubleRange(tokens[3].b, tokens[3].e);
                // TC/RC — 예전에는 버렸다. 그러면 `KFileWriter` 경로가 구속을 지운 덱을 낸다.
                const int tc = ntok >= 5 ? parseIntRange(tokens[4].b, tokens[4].e) : 0;
                const int rc = ntok >= 6 ? parseIntRange(tokens[5].b, tokens[5].e) : 0;

                if (nid > 0) {
                    mesh_.addNode(nid, x, y, z, tc, rc);
                    nodeCount++;
                    parsed = true;

                    continue;
                }
            }

            // Fallback to strict fixed format (for packed data without spaces)
            // Fixed format has 8-char ID, then 16-char coordinate fields
            // Coordinates may not have spaces between them (e.g., "-1.0e+00-2.0e+00")
            // 칸이 붙어 있는 줄은 섹션이 선언한 폭 그대로 잘라야 한다 — 8 칸으로 자르면
            // i10 덱의 NID 칸(1-10)이 좌표 첫 글자를 물어 22 가 220 이 된다.
            const int nfw = sectionFieldWidth();
            const int rfw = realFieldWidth(nfw);
            if (!parsed && line.length() >= (size_t)(nfw + rfw * 3)) {
                int nid = parseInt(line.substr(0, nfw));
                double x = parseDouble(line.substr(nfw, rfw));
                double y = parseDouble(line.substr(nfw + rfw, rfw));
                double z = parseDouble(line.substr(nfw + rfw * 2, rfw));
                // TC/RC 는 좌표 뒤에 정수 칸 둘로 온다. **칸 폭은 섹션이 정한 것**을 쓴다 —
                // 56/64 로 못 박으면 i10 덱에서 자리가 어긋난다.
                int tc = 0, rc = 0;
                {
                    const size_t base = (size_t)(nfw + rfw * 3);
                    if (line.length() >= base + (size_t)nfw) tc = parseInt(line.substr(base, nfw));
                    if (line.length() >= base + (size_t)nfw * 2) rc = parseInt(line.substr(base + nfw, nfw));
                }

                if (nid > 0) {
                    mesh_.addNode(nid, x, y, z, tc, rc);
                    nodeCount++;
                    parsed = true;
                }
            }

            if (!parsed) {
                skippedLines++;
            }
        }
        catch (const std::exception& e) {
            errorMessage_ = "Error parsing node at line " + std::to_string(currentLine_) +
                          ": " + e.what();
            return false;
        }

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

        const bool uncounted = uncountedNext;
        uncountedNext = false;
        const bool afterIds = tshellIds;
        tshellIds = false;
        if (afterIds) {   // 앞 줄이 「EID PID」 — 이 줄이 절점 줄(「N1 … N8」 · 뒤에 0 둘을 단 솔리드의 둘째 줄 꼴)이면 두 줄로 적은 두께 셸이다
            const auto t = tokenize(line);
            if (t.size() < 4 ? line.size() > static_cast<size_t>(sectionFieldWidth()) * 7 : t.size() < 10 || (t[8] == "0" && t[9] == "0"))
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
                int minLen = fw * 10;  // eid + pid + 8 nodes
                if (line.length() >= (size_t)minLen && !commaBefore(line, (size_t)minLen)) {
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
                            const bool fixed = ln.find(',') == std::string::npos &&
                                               ln.length() > static_cast<size_t>(fwN * (want - 1));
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
                    if (nodeLine.length() >= (size_t)(fw * 8) && !commaBefore(nodeLine, (size_t)(fw * 8))) {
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
            if (line.length() >= (size_t)(fw * 6) && !commaBefore(line, (size_t)(fw * 6))) {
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
                    normalizeOldTria6(nodeIds, mid);   // 옛 6 절점 삼각형 꼴 → 삼각형(G3)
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
                normalizeOldTria6(nodeIds, mid);   // 옛 6 절점 삼각형 꼴 → 삼각형(G3)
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
                normalizeOldTria6(c, mid);   // 옛 6 절점 삼각형 꼴 → 삼각형(G3)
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
    std::string line;
    std::streampos lastPos;
    bool hasTitle = (currentKeyword_.find("TITLE") != std::string::npos);

    // Skip title line if _TITLE variant
    if (hasTitle) {
        while (true) {
            lastPos = file.tellg();
            if (!std::getline(file, line)) return true;
            currentLine_++;
            linesProcessed_++;
            if (!line.empty() && line.back() == '\r') line.pop_back();
            if (line.empty() || isCommentLine(line)) continue;
            if (isKeywordLine(line)) { file.seekg(lastPos); currentLine_--; linesProcessed_--; return true; }
            break; // consumed title line
        }
    }

    // Card 1: read SECID
    int secId = 0;
    while (true) {
        lastPos = file.tellg();
        if (!std::getline(file, line)) return true;
        currentLine_++;
        linesProcessed_++;
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty() || isCommentLine(line)) continue;
        if (isKeywordLine(line)) { file.seekg(lastPos); currentLine_--; linesProcessed_--; return true; }
        try {
            const int cw = cardFieldWidth();   // LONG 이면 20
            if ((int)line.length() >= cw) {
                secId = parseInt(line.substr(0, cw));
            } else {
                auto tokens = tokenize(line);
                if (!tokens.empty()) secId = parseInt(tokens[0]);
            }
        } catch (...) {}
        break;
    }

    // Card 2: read T1 (first field)
    double thickness = 0.0;
    while (true) {
        lastPos = file.tellg();
        if (!std::getline(file, line)) break;
        currentLine_++;
        linesProcessed_++;
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty() || isCommentLine(line)) continue;
        if (isKeywordLine(line)) { file.seekg(lastPos); currentLine_--; linesProcessed_--; break; }
        try {
            const int cw = cardFieldWidth();
            if ((int)line.length() >= cw) {
                thickness = parseDouble(line.substr(0, cw));
            } else {
                auto tokens = tokenize(line);
                if (!tokens.empty()) thickness = parseDouble(tokens[0]);
            }
        } catch (...) {}
        break;
    }

    if (secId > 0 && thickness > 0) {
        mesh_.shellSections[secId] = SectionShellData(secId, thickness);
    }

    // Skip remaining cards
    skipToNextKeyword(file);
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

    int mid = 0;
    double density = 0, E = 0, nu = 0;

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
            try {
                // LS-DYNA default: fixed format (10-character fields)
                auto tokens = tokenizeFixed(line, cardFieldWidth());
                if (tokens.size() >= 4) {
                    mid = parseInt(tokens[0]);
                    density = parseDouble(tokens[1]);
                    E = parseDouble(tokens[2]);
                    nu = parseDouble(tokens[3]);
                }

                if (mid > 0 && E > 0) {
                    mesh_.addMaterial(mid, E, nu, density);
                }
            }
            catch (const std::exception& e) {
                // Non-fatal, just skip
            }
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

    int mid = 0;
    double density = 0, E = 0, nu = 0, sigy = 0;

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
            try {
                // LS-DYNA default: fixed format (10-character fields)
                auto tokens = tokenizeFixed(line, cardFieldWidth());
                if (tokens.size() >= 4) {
                    mid = parseInt(tokens[0]);
                    density = parseDouble(tokens[1]);
                    E = parseDouble(tokens[2]);
                    nu = parseDouble(tokens[3]);
                }
                if (tokens.size() >= 5) {
                    sigy = parseDouble(tokens[4]);
                }

                if (mid > 0 && E > 0) {
                    mesh_.addMaterial(mid, E, nu, density);
                    if (sigy > 0) {
                        mesh_.materials[mid].sigy = sigy;
                    }
                }
            }
            catch (const std::exception& e) {
                // Non-fatal, just skip
            }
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

    int mid = 0;
    double density = 0, E = 0, nu = 0;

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
            try {
                // LS-DYNA default: fixed format (10-character fields)
                auto tokens = tokenizeFixed(line, cardFieldWidth());
                if (tokens.size() >= 4) {
                    mid = parseInt(tokens[0]);
                    density = parseDouble(tokens[1]);
                    E = parseDouble(tokens[2]);
                    nu = parseDouble(tokens[3]);
                }

                if (mid > 0 && E > 0) {
                    mesh_.addMaterial(mid, E, nu, density);
                }
            }
            catch (const std::exception& e) {
                // Non-fatal, just skip
            }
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

        if (line.empty()) {
            continue;
        }

        if (isCommentLine(line)) {
            continue;
        }

        if (isKeywordLine(line)) {
            file.seekg(lastPos);
            currentLine_--;
            return true;
        }

        // Skip title line for _TITLE variants
        if (hasTitle && !titleSkipped) {
            titleSkipped = true;
            continue;
        }

        if (dataLineCount == 0) {
            try {
                // LS-DYNA default: fixed format (10-character fields)
                auto tokens = tokenizeFixed(line, cardFieldWidth());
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
    // 쉼표 줄은 자유 형식(Vol_I) — 재질 카드가 이 길로 온다. 첫 쉼표 앞에 칸이 둘 이상이면 고정 칸 카드 뒤에 붙은 글(`… 0.3  $ steel, mild`)의 쉼표다
    if (const size_t c = line.find(','); c != std::string::npos && trim(line.substr(0, c)).find_first_of(" \t") == std::string::npos)
        return deckscan::cardFields(line, fieldWidth);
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

// std::stod 와 같은 규칙 — 숫자를 하나도 못 읽으면(invalid_argument) · strtod 가 ERANGE 면(out_of_range — 넘침 · 아래넘침 모두) 0.0.
// 'D' · 'd' 지수는 'E' · 'e' 로 읽는다(LS-DYNA). 예전엔 칸마다 trim · 바꾼 글 두 벌을 지었다(B16 · 2026-12-04)
double KFileReader::parseDoubleRange(const char* b, const char* e) const {
    rdTrimRange(b, e);
    if (b == e) return 0.0;
    char buf[128];
    const size_t n = static_cast<size_t>(e - b);
    std::string longText;
    char* text = buf;
    if (n >= sizeof(buf)) { longText.assign(b, e); text = &longText[0]; }
    else { std::memcpy(buf, b, n); buf[n] = '\0'; }
    for (char* c = text; *c; ++c) {
        if (*c == 'D') *c = 'E';
        else if (*c == 'd') *c = 'e';
    }
    const int savedErrno = errno;
    errno = 0;
    char* end = nullptr;
    const double v = std::strtod(text, &end);
    const bool range = (errno == ERANGE);
    errno = savedErrno;
    if (end == text || range) return 0.0;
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

bool KFileReader::isSupportedMaterial(const std::string& keyword) const {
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
    bool foundData = false;
    bool readTitle = false;
    std::string matTitle;

    // *MAT_MOONEY-RIVLIN_RUBBER format:
    // Line 0 (optional): title
    // Line 1: MID, RHO, PR, A, B, REF
    // Line 2 (optional): SGL, SW, ST, LCID
    //
    // For prestress calculation, we need:
    // - PR (Poisson's ratio)
    // - A, B (Mooney-Rivlin constants)
    //
    // Equivalent linear elastic moduli:
    // G0 = 2(A + B)  (initial shear modulus)
    // E = 2*G0*(1 + PR)
    // nu = PR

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

        // Skip empty lines and comments
        if (line.empty() || isCommentLine(line)) {
            continue;
        }

        // Check for new keyword
        if (isKeywordLine(line)) {
            file.seekg(lastPos);
            file.clear();
            currentLine_--;
            return true;
        }

        // Check if this is title line (for _TITLE variant)
        if (currentKeyword_.find("_TITLE") != std::string::npos && !readTitle) {
            matTitle = line;
            readTitle = true;
            continue;
        }

        if (!foundData) {
            // Parse first data line using fixed-width format (10 chars per field — LONG 이면 20)
            auto tokens = tokenizeFixed(line, cardFieldWidth());

            // Minimum required: MID, RHO, PR, A (B and REF are optional)
            if (tokens.size() >= 4) {
                mid = parseInt(tokens[0]);
                rho = parseDouble(tokens[1]);
                pr = parseDouble(tokens[2]);
                a = parseDouble(tokens[3]);
                b = (tokens.size() >= 5) ? parseDouble(tokens[4]) : 0.0;
                // ref = (tokens.size() >= 6) ? parseDouble(tokens[5]) : 0.0;  // Not needed

                foundData = true;

                // Calculate equivalent linear elastic properties
                // Initial shear modulus: G0 = 2(A + B)
                double G = 2.0 * (a + b);

                // Young's modulus: E = 2*G*(1 + nu)
                double E = 2.0 * G * (1.0 + pr);

                // Create material
                MaterialData mat;
                mat.id = mid;
                mat.density = rho;
                mat.E = E;
                mat.nu = pr;

                if (!matTitle.empty()) {
                    mat.name = matTitle;
                } else {
                    mat.name = "MAT_" + std::to_string(mid);
                }

                mesh_.addMaterial(mat);

                // Only need first data line for *MAT_MOONEY-RIVLIN_RUBBER
                return true;
            }
        }

        reportProgress(file.tellg());
    }

    return true;
}

} // namespace KooRemapper
