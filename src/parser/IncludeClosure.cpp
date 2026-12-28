// 주 덱의 *INCLUDE 닫힘을 매뉴얼 규칙대로 읽는 구현 — 규칙과 그 근거는 헤더에 적었다
#include "parser/IncludeClosure.h"

#include "assembly/MergeMaterial.h"     // solvedCards — 번호를 `&변수` 로 적은 카드의 값 판
#include "parser/CaseScope.h"           // 카드의 `CID = n` — 끌어온 파일의 부분 케이스
#include "parser/DeckScan.h"
#include "parser/ElementCardLayout.h"   // deckFieldWidth — 폭이 주 덱과 갈리는지
#include "parser/KFileReader.h"         // 주 덱과 같은 리더로 센다
#include "parser/DeckNewline.h"         // 펼친 덱은 주 덱의 개행을 따른다
#include "parser/DeckWriter.h"
#include "util/TempDeck.h"

#include <algorithm>
#include <cctype>
#include <filesystem>
#include <fstream>
#include <set>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <system_error>
#include <sstream>
#include <unordered_map>
#include <utility>

namespace KooRemapper {
namespace include_closure {
namespace {

namespace fs = std::filesystem;

std::string trimBoth(const std::string& s) {
    const size_t a = s.find_first_not_of(" \t\r\n");
    if (a == std::string::npos) return "";
    const size_t b = s.find_last_not_of(" \t\r\n");
    return s.substr(a, b - a + 1);
}

bool hasPathPart(const std::string& name) {
    return name.find('/') != std::string::npos || name.find('\\') != std::string::npos;
}

bool isFile(const std::string& p) {
    std::error_code ec;
    return fs::is_regular_file(p, ec);
}

// 남은 메모리(바이트) — `/proc/meminfo` 의 MemAvailable. 못 읽으면 0(크기 관문을 끈다)
uint64_t memAvailable() {
    std::ifstream in("/proc/meminfo");
    for (std::string l; std::getline(in, l);)
        if (l.rfind("MemAvailable:", 0) == 0) {
            try {
                return static_cast<uint64_t>(std::stoull(l.substr(13))) * 1024u;   // kB
            } catch (...) {
                return 0;
            }
        }
    return 0;
}

uint64_t fileBytes(const std::string& p) {
    std::error_code ec;
    const auto n = fs::file_size(p, ec);
    return ec ? 0 : static_cast<uint64_t>(n);
}

std::string gib(uint64_t b) {
    char buf[32];
    std::snprintf(buf, sizeof buf, "%.1f GB", static_cast<double>(b) / 1e9);
    return buf;
}

constexpr uint64_t kLineReaderFactor = 9;   // 줄로 가르는 리더가 바이트의 몇 배를 쓰나(어림 — StepForge D-684 와 같은 값)
// 흘려 읽는 걸음은 파일 하나가 남은 메모리의 1/4 을 넘으면 — 줄바꿈이 없는 파일은 한 줄로 읽히고 문자열은 두 배로 자란다(절반을 넘지 않게)
constexpr uint64_t kStreamFactor = 4;

// 순환 감지용 열쇠. 실제 파일이면 정규 경로, 아니면 적힌 그대로.
std::string keyOf(const std::string& p) {
    std::error_code ec;
    const auto c = fs::weakly_canonical(p, ec);
    return ec ? p : c.string();
}


struct Walker {
    static constexpr size_t kMain = static_cast<size_t>(-1);
    std::string mainPath;
    std::string mainDir;
    const std::vector<std::string>* mainLines = nullptr;
    size_t maxDepth = 16;
    bool keepLines = true;                 // false = 차례와 경로만(`readPaths`) — 파일을 흘려 읽고 줄은 담지 않는다
    Closure out;
    std::vector<std::string> searchDirs;   // `*INCLUDE_PATH` — 읽은 차례로 쌓인다
    std::set<std::string> visited;
    uint64_t bytes = 0;                    // 줄로 담은 바이트(주 덱 포함) — 크기 관문
    uint64_t avail = memAvailable();       // 0 이면 관문을 끈다

    // ★크기 관문(L-01 · 헤더의 `TooLarge`) — 열기 전에 본다
    void sizeGate(const std::string& p) {
        if (avail == 0) return;
        const uint64_t s = fileBytes(p);
        if (keepLines) {
            bytes += s;
            if (bytes > avail / kLineReaderFactor)
                throw TooLarge("인클루드 닫힘이 너무 크다 — " + p + " 까지 " + gib(bytes) + "(주 덱 포함)이고 줄로 읽으면 그 " +
                               std::to_string(kLineReaderFactor) + " 배쯤의 메모리를 쓰는데 남은 메모리는 " + gib(avail) +
                               " 다. 열지 않고 멈췄다(덱이 아닌 큰 파일 · 희소 파일을 끌어오지 않았나 본다)");
        } else if (s > avail / kStreamFactor) {
            throw TooLarge("인클루드 파일이 너무 크다 — " + p + " 가 " + gib(s) + " 로 남은 메모리 " + gib(avail) + " 의 1/" +
                           std::to_string(kStreamFactor) + " 을 넘는다(줄바꿈이 없으면 한 줄로 읽힌다). 열지 않고 멈췄다");
        }
    }

    // ⚠ `out.files` 는 재귀에서 늘어나 재할당된다 — 줄을 **참조로 잡고 재귀를 건너면 안 된다.**
    //   줄을 복사해 돌면 큰 인클루드에서 메모리가 두 배가 되므로(이 단위를 세운 까닭 중 하나다)
    //   색인으로 매번 다시 집는다.
    const std::vector<std::string>& linesOf(size_t idx) const {
        return idx == kMain ? *mainLines : out.files[idx].lines;
    }

    // `*INCLUDE` 계열 카드 하나 — `lines[at]` 이 키워드 줄이고 그 파일에서의 줄 번호는 `base + 색인`(0-기반)이다.
    // 이름을 먼저 다 뽑고 나서 따라간다(따라가면 `out.files` 가 늘어 `lines` 가 무효가 될 수 있다).
    // `sign` 은 이 카드가 든 파일이 받은 폭 부호 — 카드에 제 부호가 없으면 물려준다.
    void card(const std::string& file, const std::vector<std::string>& lines, size_t at, size_t base,
              size_t depth, const std::string& kw, char sign) {
        if (const char own = includeSign(lines[at])) sign = own;
        const auto names = namesFrom(lines, at + 1);
        if (kw.rfind("*INCLUDE_PATH", 0) == 0) {
            // 탐색 경로 — 카드를 끌어오지 않는다. `_RELATIVE` 는 입력 파일 위치 기준이고 맨
            // `_PATH` 의 상대경로도 로컬 디렉터리 기준이라 둘 다 주 덱 폴더에 붙는다.
            for (const auto& n : names) searchDirs.push_back(deckscan::joinPath(mainDir, n.name));
            return;
        }
        if (!isPlainInclude(kw)) {
            const std::string nm = names.empty() ? "" : names[0].name;
            out.notFollowed.push_back({file, base + at + 1, kw, nm, nm.empty() ? "" : resolvePath(nm, mainDir, searchDirs)});
            return;
        }
        for (const auto& n : names) {
            ++out.cards;
            NameRef ref;
            ref.file = file;
            ref.firstLine = base + n.line + 1;
            ref.lastLine = base + n.last + 1;
            ref.name = n.name;
            const std::string p = resolvePath(n.name, mainDir, searchDirs);
            if (p.empty()) {
                out.unresolved.push_back({file, base + n.line + 1, n.name, "없다"});
                ref.what = NameRef::What::Unresolved;
                out.refs.push_back(std::move(ref));
                continue;
            }
            ref.path = p;
            if (depth + 1 > maxDepth) {
                out.depthCut = true;
                ref.what = NameRef::What::DepthCut;
                out.refs.push_back(std::move(ref));
                continue;
            }
            const std::string k = keyOf(p);
            if (visited.count(k)) {
                out.cycles.push_back(p);
                ref.what = NameRef::What::Cycle;
                out.refs.push_back(std::move(ref));
                continue;
            }
            sizeGate(p);
            std::ifstream in(p);
            if (!in.is_open()) {
                out.unresolved.push_back({file, base + n.line + 1, n.name, "열 수 없다"});
                ref.what = NameRef::What::Unresolved;
                out.refs.push_back(std::move(ref));
                continue;
            }
            out.refs.push_back(ref);
            visited.insert(k);
            File f;
            f.path = p;
            f.depth = depth + 1;
            f.from = file;
            f.fromLine = base + at + 1;
            f.sign = sign;
            f.afterLine = base + n.last + 1;
            if (!keepLines) {
                out.files.push_back(std::move(f));
                walkStream(in, p, depth + 1, sign);
                continue;
            }
            std::string l;
            while (std::getline(in, l)) {
                if (!l.empty() && l.back() == '\r') l.pop_back();
                // 파일 맨 앞 UTF-8 BOM 은 뗀다 — 흘려 읽기(`walkStream`) · 주 덱 리더 · StepForge(utf-8-sig)와 같다. 안 떼면 첫 키워드가
                // 데이터 줄로 보여 그 블록(세트 · 접촉 …)을 닫힘 검사가 통째로 못 보았다(2026-11-07 적대적 검토 #2)
                if (f.lines.empty() && l.size() >= 3 && l.compare(0, 3, "\xEF\xBB\xBF") == 0) l.erase(0, 3);
                if (!deckscan::isDataLine(l) && deckscan::keywordToken(l) == "*END") break;
                if (sign) l = signedKeyword(l, sign);
                f.lines.push_back(std::move(l));
            }
            out.files.push_back(std::move(f));
            walk(out.files.size() - 1, depth + 1);
        }
    }

    // 첫 `*END` 앞까지 훑으며 인클루드를 따라간다(깊이 우선 — LS-DYNA 가 읽는 차례).
    void walk(size_t idx, size_t depth) {
        const std::string file = idx == kMain ? mainPath : out.files[idx].path;
        for (size_t i = 0; i < linesOf(idx).size(); ++i) {
            const std::string kw = [&] {
                const std::string& l = linesOf(idx)[i];
                return deckscan::isDataLine(l) ? std::string() : deckscan::keywordToken(l);
            }();
            if (kw.empty() || kw[0] != '*') continue;
            if (kw == "*END") return;                       // 이 파일은 여기서 끝난다(179654)
            if (kw.rfind("*INCLUDE", 0) != 0) continue;
            card(file, linesOf(idx), i, 0, depth, kw, idx == kMain ? '\0' : out.files[idx].sign);
        }
    }

    // 같은 걸음을 **흘려 읽기**로 — 파일을 담지 않고 `*INCLUDE` 계열 카드 줄만 잠깐 모아 `card` 에 넘긴다.
    // 규칙(이름 · 찾는 차례 · `*END` · 깊이 · 순환)은 `walk` 와 하나다(`card` 를 같이 쓴다).
    void walkStream(std::istream& in, const std::string& file, size_t depth, char sign) {
        std::vector<std::string> blk;    // [키워드 줄, 그 뒤 줄들…] — 다음 키워드에서 넘긴다
        std::string blkKw;
        size_t blkAt = 0, ln = 0;
        auto flush = [&]() {
            if (!blk.empty()) card(file, blk, 0, blkAt, depth, blkKw, sign);
            blk.clear();
        };
        std::string l;
        while (std::getline(in, l)) {
            if (!l.empty() && l.back() == '\r') l.pop_back();
            if (ln == 0 && l.size() >= 3 && l.compare(0, 3, "\xEF\xBB\xBF") == 0) l.erase(0, 3);
            const std::string kw = deckscan::isDataLine(l) ? std::string() : deckscan::keywordToken(l);
            if (!kw.empty() && kw[0] == '*') {
                flush();
                if (kw == "*END") return;                   // 이 파일은 여기서 끝난다(179654)
                if (kw.rfind("*INCLUDE", 0) == 0) { blk.push_back(l); blkKw = kw; blkAt = ln; }
            } else if (!blk.empty()) {
                blk.push_back(l);                           // 이름 줄 · 주석 · 빈 줄(`namesFrom` 이 가른다)
            }
            ++ln;
        }
        flush();
    }
};

}  // namespace

bool isPlainInclude(const std::string& token) { return token == "*INCLUDE" || token == "*INCLUDE+" || token == "*INCLUDE-"; }

char includeSign(const std::string& line) {
    if (!deckscan::isKeywordLine(line)) return '\0';
    const std::string tok = deckscan::keywordToken(line);
    if (!isPlainInclude(tok)) return '\0';
    if (tok.size() > 8) return tok.back();
    const size_t b = line.find_first_not_of(" \t", 8);   // 1열의 "*INCLUDE" 뒤
    return b != std::string::npos && (line[b] == '+' || line[b] == '-') ? line[b] : '\0';
}

std::string signedKeyword(const std::string& line, char sign) {
    if (!sign || !deckscan::isKeywordLine(line) || isKeywordCardLine(line)) return line;
    if (keywordFieldWidth(line, 8) == keywordFieldWidth(line, 20)) return line;   // 제 접미사가 폭을 정했다
    return line.substr(0, line.find_first_of(" \t")) + " " + sign;
}

// Vol_I 181591 — 로컬 디렉터리(= 주 덱 폴더) 먼저. 못 찾고 이름에 경로가 없을 때만
// `*INCLUDE_PATH` 디렉터리를 적힌 차례로 본다.
std::string resolvePath(const std::string& name, const std::string& mainDir,
                        const std::vector<std::string>& searchDirs) {
    const std::string local = deckscan::joinPath(mainDir, name);
    if (isFile(local)) return local;
    if (hasPathPart(name)) return "";
    for (const auto& d : searchDirs) {
        const std::string c = deckscan::joinPath(d, name);
        if (isFile(c)) return c;
    }
    return "";
}

std::vector<NameAt> namesFrom(const std::vector<std::string>& lines, size_t i) {
    std::vector<NameAt> out;
    while (i < lines.size()) {
        const std::string t = trimBoth(lines[i]);
        if (deckscan::isKeywordLine(lines[i])) break;       // 다음 키워드가 끝낸다(179253 · 1열 규칙 — 들여쓴 `*` 줄은 이름 줄이다)
        if (t.empty() || t[0] == '$') { ++i; continue; }
        NameAt n;
        n.line = i;
        std::string part = t;
        // `␣+` 로 끝나면 다음 줄이 이어진다 — 세 줄까지(Vol_I 179670: 78 + 78 + 80 = 236자).
        for (int k = 1; k < 3 && part.size() >= 2 && part.compare(part.size() - 2, 2, " +") == 0
                        && i + 1 < lines.size(); ++k) {
            const std::string next = trimBoth(lines[i + 1]);
            if (deckscan::isKeywordLine(lines[i + 1])) break;
            n.name += part.substr(0, part.size() - 2);
            part = next;
            ++i;
        }
        n.name += part;
        n.last = i;
        out.push_back(std::move(n));
        ++i;
    }
    return out;
}

Closure read(const std::string& mainPath, const std::vector<std::string>& mainLines,
             size_t maxDepth) {
    Walker w;
    w.mainPath = mainPath;
    w.mainDir = deckscan::dirOf(mainPath);
    w.mainLines = &mainLines;
    w.maxDepth = maxDepth;
    w.bytes = fileBytes(mainPath);   // 주 덱은 부르는 쪽이 이미 담았다 — 합에 넣는다
    w.visited.insert(keyOf(mainPath));
    w.walk(Walker::kMain, 0);
    return std::move(w.out);
}

std::string scanLine(const std::string& line, char given) {
    if (!given || !deckscan::isKeywordLine(line) || deckscan::keywordToken(line).rfind("*INCLUDE", 0) == 0) return line;
    return signedKeyword(line, given);
}

Closure readScan(const std::string& mainPath, const std::vector<std::string>& mainLines) {
    Closure c = read(mainPath, mainLines);
    const int mainFw = deckFieldWidth(mainLines);
    for (auto& f : c.files) {
        if (f.sign || deckFieldWidth(f.lines) == mainFw) continue;   // 제 `*KEYWORD` 가 없으면 deckFieldWidth 는 표준(8)이다
        const int own = hasKeywordCard(f.lines) ? deckFieldWidth(f.lines) : mainFw;
        f.given = own >= 20 ? '+' : own == 10 ? '%' : '-';
        for (auto& l : f.lines) l = scanLine(l, f.given);
    }
    c.solved = mergemat::solvedCards(mainLines, c.files);
    return c;
}

Closure readPaths(const std::string& mainPath, size_t maxDepth) {
    Walker w;
    w.mainPath = mainPath;
    w.mainDir = deckscan::dirOf(mainPath);
    w.maxDepth = maxDepth;
    w.keepLines = false;
    w.visited.insert(keyOf(mainPath));
    std::ifstream in(mainPath);
    if (!in.is_open()) {
        w.out.unresolved.push_back({mainPath, 0, mainPath, "열 수 없다"});
        return std::move(w.out);
    }
    w.walkStream(in, mainPath, 0, '\0');
    return std::move(w.out);
}

namespace {

void spliceInto(std::vector<std::string>& out, const std::vector<std::string>& lines,
                const std::string& path, const Closure& c, size_t depth, std::vector<IncludedLines>* included) {
    // 이 파일에서 끌어온 파일들 — 이름의 마지막 줄 뒤에 넣는다.
    std::vector<const File*> kids;
    for (const auto& f : c.files)
        if (f.depth == depth + 1 && f.from == path) kids.push_back(&f);
    size_t k = 0, card = 0;
    for (size_t i = 0; i < lines.size(); ++i) {
        if (deckscan::isKeywordLine(lines[i])) card = out.size();
        out.push_back(lines[i]);
        while (k < kids.size() && kids[k]->afterLine == i + 1) {
            const size_t at = included ? included->size() : 0;
            if (included) included->push_back({out.size(), out.size(), card});   // 바깥 파일이 먼저 — first 차례
            spliceInto(out, kids[k]->lines, kids[k]->path, c, depth + 1, included);
            if (included) (*included)[at].end = out.size();
            ++k;
        }
    }
}

}  // namespace

std::vector<std::string> flatten(const std::vector<std::string>& mainLines, const std::string& mainPath,
                                 const Closure& c, std::vector<IncludedLines>* included) {
    std::vector<std::string> out;
    out.reserve(mainLines.size());
    spliceInto(out, mainLines, mainPath, c, 0, included);
    return out;
}

namespace {

// 이 파일의 줄을 펼쳐 담는다 — 맨 `*INCLUDE` 카드는 지우고 그 자리에 끌어온 파일들을(이 카드에서 끌어온 차례로) 넣는다.
// `origin` 이 있으면 담은 줄마다 그 자리(이 파일의 색인 `fileIdx` · 줄)를 함께 담는다. `open` 은 이 자리에서 열려 있는 부분 케이스 — 케이스(`*CASE`)가 없는 덱이면
// nullptr 이다(카드의 `CID = n` 에 뜻이 없다). 이미 열린 번호로는 다시 감싸지 않는다(안쪽 `*CASE_END_n` 이 바깥 구간까지 닫는다).
void inlineInto(std::vector<std::string>& out, const std::vector<std::string>& lines, const std::string& path,
                const Closure& c, size_t depth, bool isMain, size_t fileIdx, std::vector<LineOrigin>* origin, const std::set<int>* open) {
    std::set<int> now = open ? *open : std::set<int>();
    std::vector<const File*> kids;
    for (const auto& f : c.files)
        if (f.depth == depth + 1 && f.from == path) kids.push_back(&f);
    size_t i = 0;
    while (i < lines.size()) {
        const std::string& l = lines[i];
        const std::string kw = deckscan::isDataLine(l) ? std::string() : deckscan::keywordToken(l);
        if (isPlainInclude(kw)) {
            const size_t card = i + 1;            // 1-기반 — `File::fromLine` 과 같은 자리
            size_t j = i + 1;
            while (j < lines.size()) {
                const std::string k2 = deckscan::isDataLine(lines[j]) ? std::string() : deckscan::keywordToken(lines[j]);
                if (!k2.empty() && k2[0] == '*') break;
                ++j;
            }
            const int cid = open ? subcaseTag(l) : 0;
            const bool wrap = cid > 0 && now.insert(cid).second;
            const auto bracket = [&](const char* kw2) {
                if (!wrap) return;
                out.push_back(kw2 + std::to_string(cid));
                if (origin) origin->push_back({fileIdx, i});
            };
            bracket("*CASE_BEGIN_");
            for (const File* f : kids)
                if (f->fromLine == card)
                    inlineInto(out, f->lines, f->path, c, depth + 1, false, static_cast<size_t>(f - c.files.data()), origin, open ? &now : nullptr);
            bracket("*CASE_END_");
            if (wrap) now.erase(cid);
            // 마지막 이름 뒤의 주석은 이 카드 것이 아니라 **다음 블록의 머리**다 — 남긴다. 조각의 시작 표시 줄(place_fragment)이 여기 오면 표시가
            // 하나만 남아 갈아 끼우기가 멈췄다(2026-12-26). 빈 줄은 넣지 않는다(앞 파일의 마지막 카드가 데이터 줄로 읽는다)
            const auto names = namesFrom(lines, i + 1);
            for (size_t m = names.empty() ? j : names.back().last + 1; m < j; ++m) {
                if (lines[m].empty() || lines[m][0] != '$') continue;
                out.push_back(lines[m]);
                if (origin) origin->push_back({fileIdx, m});
            }
            i = j;
            continue;
        }
        if (!isMain && !kw.empty() && kw.rfind("*KEYWORD", 0) == 0) { ++i; continue; }   // 폭은 주 덱이 정한다
        if (!kw.empty()) stepSubcases(l, now);
        out.push_back(l);
        if (origin) origin->push_back({fileIdx, i});
        ++i;
    }
}

}  // namespace

void WidthMarks::feed(const std::string& l) {
    if (!deckscan::isKeywordLine(l)) return;
    if (!widthSet_) {   // `deckFieldWidth` 와 같은 걸음 — 폭을 말한 첫 `*KEYWORD`, 말이 없으면 표준
        const int w = keywordCardDeckWidth(l);
        if (w > 0) { width = w; widthSet_ = true; }
        else if (isKeywordCardLine(l)) widthSet_ = true;   // 1 칸 · `_ID` · `_JOBID` 포함 — 들여쓴 줄은 카드가 아니다
    }
    if (!deckscan::isKeywordLine(l)) return;   // 아래 둘은 1열 규칙(닫힘의 걸음과 같다)
    const std::string kw = deckscan::keywordToken(l);
    if (kw.rfind("*KEYWORD", 0) == 0) hasKeyword = true;
    if (!includeSign) includeSign = include_closure::includeSign(l);
}

std::string widthMixWhy(const WidthMarks& main, const std::vector<std::pair<std::string, WidthMarks>>& files) {
    if (main.includeSign) return "*INCLUDE + / *INCLUDE - (그 파일의 칸 폭을 바꾼다)가 있다 — 한 폭으로 펼칠 수 없다";
    for (const auto& f : files) {
        if (f.second.includeSign) return f.first + " 에 *INCLUDE + / - 가 있다 — 한 폭으로 펼칠 수 없다";
        if (f.second.hasKeyword && f.second.width != main.width)
            return f.first + " 의 *KEYWORD 폭(" + std::to_string(f.second.width) + ")이 주 덱(" + std::to_string(main.width) +
                   ")과 다르다 — 펼치면 그 파일의 칸을 다른 폭으로 읽는다";
    }
    return std::string();
}

std::string widthMixWhy(const std::string& mainPath, const Closure& c) {
    if (c.files.empty() && c.refs.empty()) return std::string();
    auto scan = [](const std::string& path) {
        WidthMarks m;
        std::ifstream in(path);
        std::string l;
        bool first = true;
        while (std::getline(in, l)) {
            if (!l.empty() && l.back() == '\r') l.pop_back();
            if (first && l.size() >= 3 && l.compare(0, 3, "\xEF\xBB\xBF") == 0) l.erase(0, 3);
            first = false;
            if (deckscan::isKeywordLine(l) && deckscan::keywordToken(l) == "*END") break;   // 닫힘의 걸음과 같다
            m.feed(l);
        }
        return m;
    };
    std::vector<std::pair<std::string, WidthMarks>> marks;
    marks.reserve(c.files.size());
    for (const auto& f : c.files) marks.emplace_back(f.path, scan(f.path));
    return widthMixWhy(scan(mainPath), marks);
}

bool inlined(const std::vector<std::string>& mainLines, const std::string& mainPath, const Closure& c,
             std::vector<std::string>& out, std::string& why, std::vector<LineOrigin>* origin) {
    out.clear();
    if (origin) origin->clear();
    if (!c.complete()) {
        if (!c.unresolved.empty())
            why = "*INCLUDE 를 찾지 못했다 — " + c.unresolved[0].file + ":" + std::to_string(c.unresolved[0].line) + " '" +
                  c.unresolved[0].name + "' (" + c.unresolved[0].why + ")";
        else if (!c.notFollowed.empty())
            why = c.notFollowed[0].keyword + " 는 따라가지 않는다(" + c.notFollowed[0].file + ":" +
                  std::to_string(c.notFollowed[0].line) + ") — 오프셋·변환을 모른 채 펼치면 번호가 그럴듯하게 틀린다";
        else why = "*INCLUDE 중첩이 깊이 상한을 넘었다";
        return false;
    }
    if (!c.cycles.empty()) { why = "*INCLUDE 가 이미 읽은 파일로 돌아온다(순환): " + c.cycles[0]; return false; }
    {
        WidthMarks mainMarks;
        for (const auto& l : mainLines) mainMarks.feed(l);
        std::vector<std::pair<std::string, WidthMarks>> marks;
        marks.reserve(c.files.size());
        for (const auto& f : c.files) {
            marks.emplace_back(f.path, WidthMarks());
            for (const auto& l : f.lines) marks.back().second.feed(l);
        }
        why = widthMixWhy(mainMarks, marks);
        if (!why.empty()) return false;
    }
    // `CID = n` 은 `*CASE` 가 있는 덱에서만 뜻이 있다(Vol_I 7-3 Remark 2 · `*CASE` 는 주 덱에만 온다 — Remark 4). 끌어온 파일 안의 다른 `CID = m` 은 둘을 다 고른
    // 케이스에서 읽히는데 구간으로 감싸면 하나만 골라도 읽힌다
    const bool cases = std::any_of(mainLines.begin(), mainLines.end(), [](const std::string& l) {
        return deckscan::isKeywordLine(l) && deckscan::kwBare(deckscan::keywordToken(l)) == "*CASE"; });
    if (cases) {
        std::map<std::string, std::pair<const std::vector<std::string>*, int>> known = {{mainPath, {&mainLines, 0}}};   // 파일 → (줄, 그 파일을 끌어온 부분 케이스)
        for (const auto& f : c.files) {
            const auto from = known.find(f.from);
            if (from == known.end() || f.fromLine == 0 || f.fromLine > from->second.first->size()) continue;
            const int own = subcaseTag((*from->second.first)[f.fromLine - 1]), cid = own ? own : from->second.second;
            known[f.path] = {&f.lines, cid};
            for (size_t i = 0; cid && i < f.lines.size(); ++i) {
                const int other = deckscan::isKeywordLine(f.lines[i]) ? subcaseTag(f.lines[i]) : 0;
                if (!other || other == cid) continue;
                why = "부분 케이스 " + std::to_string(cid) + " 에서만 읽는 파일(*INCLUDE 의 CID = " + std::to_string(cid) + ") 안에 다른 부분 케이스의 카드가 있다 — " + f.path + ":" +
                      std::to_string(i + 1) + " CID = " + std::to_string(other) + ". 펼치면 둘 가운데 하나만 골라도 읽힌다";
                return false;
            }
        }
    }
    out.reserve(mainLines.size());
    if (origin) origin->reserve(mainLines.size());
    const std::set<int> none;
    inlineInto(out, mainLines, mainPath, c, 0, true, LineOrigin::kMain, origin, cases ? &none : nullptr);
    return true;
}

bool sameFile(const std::string& a, const std::string& b) {
    if (a.empty() || b.empty()) return false;
    std::error_code ec;
    if (fs::exists(a, ec) && fs::exists(b, ec) && fs::equivalent(a, b, ec) && !ec) return true;
#ifdef _WIN32
    // 윈도 파일 시스템은 대소문자를 가리지 않는다 — 아직 없는 `pre.K`(prestress output)와 `pre.k`(메시 사본)는 같은 파일이 된다
    // (3차 4판 L-13 · Windows 에서 못 쟀다). ASCII 만 낮춘다
    auto low = [](std::string s) {
        for (auto& c : s) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
        return s;
    };
    return low(keyOf(a)) == low(keyOf(b));
#else
    return keyOf(a) == keyOf(b);
#endif
}

bool clobberPair(const std::vector<std::string>& writes, const std::vector<std::string>& reads,
                 std::string& write, std::string& read) {
    for (size_t i = 0; i < writes.size(); ++i) {
        if (writes[i].empty()) continue;
        for (const auto& r : reads)
            if (sameFile(writes[i], r)) { write = writes[i]; read = r; return true; }
        for (size_t j = i + 1; j < writes.size(); ++j)
            if (sameFile(writes[i], writes[j])) { write = writes[i]; read = writes[j]; return true; }
    }
    return false;
}

std::string partFile(const Closure& c, int pid) {
    for (const auto& f : c.files) {
        bool inPart = false;
        for (const auto& l : f.lines) {
            if (!deckscan::isDataLine(l)) {
                const std::string kw = deckscan::keywordToken(l);
                if (!kw.empty() && kw[0] == '*')
                    inPart = kw.rfind("*PART", 0) == 0 && kw.rfind("*PART_ADAPTIVE", 0) != 0;
                continue;
            }
            if (!inPart) continue;
            const auto fl = deckscan::cardFields(l, 10);
            if (deckscan::fieldInt(fl, 0) == pid && deckscan::fieldInt(fl, 1) > 0) return f.path;
        }
    }
    return std::string();
}

FlatDeck::~FlatDeck() {
    if (tmp_.empty()) return;
    std::error_code ec;
    fs::remove(tmp_, ec);
}

namespace {
// 펼칠 주 덱의 줄 — `\r` 과 맨 앞 BOM 을 뗀다(`FlatDeck` 과 `flatPlaces` 가 같은 줄을 본다)
bool mainDeckLines(const std::string& mainPath, std::vector<std::string>& L) {
    std::ifstream in(mainPath, std::ios::binary);
    if (!in.is_open()) return false;
    for (std::string l; std::getline(in, l);) {
        if (!l.empty() && l.back() == '\r') l.pop_back();
        if (L.empty() && l.size() >= 3 && l.compare(0, 3, "\xEF\xBB\xBF") == 0) l.erase(0, 3);
        L.push_back(std::move(l));
    }
    return true;
}
}  // namespace

std::vector<std::pair<std::string, size_t>> flatPlaces(const std::string& mainPath, const std::vector<std::string>& flat, const std::vector<size_t>& at) {
    std::vector<std::string> L, now;
    std::string why;
    std::vector<LineOrigin> origin;
    if (!mainDeckLines(mainPath, L)) return {};
    const Closure c = read(mainPath, L);
    if (!inlined(L, mainPath, c, now, why, &origin) || flat.size() > now.size()) return {};
    for (size_t i = 0; i < flat.size(); ++i)
        if (flat[i] != now[i] && flat[i] != "$") return {};
    std::vector<std::pair<std::string, size_t>> out;
    for (size_t i : at) {
        const LineOrigin& o = origin[i];
        out.emplace_back(o.file == LineOrigin::kMain ? std::string() : fs::path(c.files[o.file].path).filename().string(), o.line + 1);
    }
    return out;
}

bool FlatDeck::make(const std::string& mainPath, std::string& why) {
    main_ = mainPath;
    std::vector<std::string> L;
    if (!mainDeckLines(mainPath, L)) { why = "덱을 열 수 없다: " + mainPath; return false; }
    const Closure c = read(mainPath, L);
    if (c.files.empty() && c.complete()) return true;          // 펼칠 것이 없다 — 주 덱 그대로
    std::vector<std::string> flat;
    if (!inlined(L, mainPath, c, flat, why) || !write(flat, "펼친 덱", why)) return false;
    files_ = c.files.size();
    return true;
}

namespace {
bool openCard(const std::string& l) { return l.find_first_of("&<") != std::string::npos && l[0] != '$'; }
bool meshBlock(const std::string& kwLine) {
    const std::string kw = deckscan::kwBare(deckscan::keywordToken(kwLine));
    return kw.rfind("*NODE", 0) == 0 || kw.rfind("*ELEMENT_", 0) == 0;
}
}  // namespace

bool solveMeshCards(std::vector<std::string>& L, const std::string& mainPath, std::string& why, std::vector<std::pair<std::string, std::string>>* was) {
    why.clear();
    std::vector<std::string> cards, params;
    std::vector<size_t> at;                                    // cards 의 줄 → 덱의 줄
    bool mesh = false, any = false;
    const size_t end = std::min(deckscan::firstEndLine(L), L.size());
    for (size_t i = 0; i < end && !any; ++i) {
        if (deckscan::isKeywordLine(L[i])) mesh = meshBlock(L[i]);
        else any = mesh && openCard(L[i]);
    }
    if (!any) return false;
    const int fw = deckFieldWidth(L);
    mesh = false;
    for (size_t i = 0; i < end; ++i) {
        if (deckscan::isKeywordLine(L[i])) mesh = meshBlock(L[i]);
        if (mesh || isKeywordCardLine(L[i])) { cards.push_back(L[i]); at.push_back(i); }   // *KEYWORD 는 폭을 말한다
    }
    mergemat::parameterBlocks(L, fw, params);
    try {
        if (!mainPath.empty()) mergemat::includedParameterBlocks(mainPath, fw, params);   // 정의는 인클루드에 있을 수 있다
    } catch (const TooLarge&) {}
    const auto solved = mergemat::withParameterValues(cards, params, true);
    for (size_t k = 0; k < solved.size(); ++k) {
        if (why.empty() && openCard(solved[k]) && !deckscan::isKeywordLine(solved[k]))
            why = "절점 · 요소를 `&변수` 나 `<식>` 으로 적은 줄의 값을 정할 수 없다 — 줄 " + std::to_string(at[k] + 1) + " 「" + trimBoth(solved[k]) +
                  "」(*PARAMETER 에 정의가 없거나 · 정의마다 값이 다르거나 · _LOCAL 이거나 · 칸에 들어가지 않는다). 그 칸을 수로 적어 주십시오";
        if (was && L[at[k]] != solved[k]) was->emplace_back(solved[k], L[at[k]]);
        L[at[k]] = solved[k];
    }
    return true;
}

void restoreMeshCards(std::string& body, const std::string& mainPath, const std::vector<std::pair<std::string, std::string>>& was) {
    if (was.empty()) return;
    const std::unordered_map<std::string, std::string> back(was.begin(), was.end());
    std::vector<std::string> now;
    std::istringstream in(body);
    for (std::string l; std::getline(in, l);) now.push_back(l);
    auto old = now;
    bool mesh = false;
    for (auto& l : old) {
        if (deckscan::isKeywordLine(l)) mesh = meshBlock(l);
        else if (const auto it = mesh ? back.find(l) : back.end(); it != back.end()) l = it->second;
    }
    auto again = old;
    std::string why, out;
    if (old == now || !solveMeshCards(again, mainPath, why) || again != now) return;
    for (const auto& l : old) out += l + "\n";
    if (!body.empty() && body.back() != '\n') out.pop_back();
    body = std::move(out);
}

bool FlatDeck::makeSolvedMesh(const std::string& mainPath, std::string& why) {
    main_ = mainPath;
    bool mesh = false, any = false;
    std::ifstream in(mainPath, std::ios::binary);
    for (std::string l; !any && std::getline(in, l);) {
        if (!deckscan::isKeywordLine(l)) any = mesh && openCard(l);
        else if (deckscan::kwBare(deckscan::keywordToken(l)) == "*END") break;
        else mesh = meshBlock(l);
    }
    std::vector<std::string> L;
    if (!any || !mainDeckLines(mainPath, L) || !solveMeshCards(L, mainPath, why, &was_)) return true;
    return why.empty() && write(L, "매개변수를 값으로 적은 덱", why);
}

void FlatDeck::restoreInto(const std::string& outPath) const {
    if (was_.empty()) return;
    std::ifstream in(outPath, std::ios::binary);
    std::stringstream all;
    all << in.rdbuf();
    in.close();
    std::string body = all.str();
    const DeckNewline nl = deck_newline::detect(main_);
    if (nl == DeckNewline::CRLF) body.erase(std::remove(body.begin(), body.end(), '\r'), body.end());   // DeckWriter 가 되붙인다
    const std::string before = body;
    restoreMeshCards(body, main_, was_);
    if (body == before) return;
    DeckWriter w(outPath, nl);
    w.stream() << body;
    w.close();
}

bool FlatDeck::write(const std::vector<std::string>& lines, const std::string& what, std::string& why) {
    const fs::path mp(main_);
    std::string stem = mp.stem().string();
    // 이름이 겹치지 않게 — 같은 폴더에서 잡이 겹쳐도(플랫폼 잡 폴더) 갈리도록 시각과 이 객체의 주소를 붙인다(Windows 도 같다)
    const auto tick = static_cast<unsigned long long>(std::chrono::steady_clock::now().time_since_epoch().count());
    const fs::path tmp = mp.parent_path() /
        ("." + stem + ".kr_tmp_flat_" + std::to_string(tick % 1000000007ULL) + "_" +   // `.kr_tmp_` 표지 — 플랫폼이 산출로 올리지 않는다
         std::to_string(reinterpret_cast<std::uintptr_t>(this) % 100000ULL) + ".k");
    {
        DeckWriter w(tmp.string(), deck_newline::detect(main_));
        if (!w.ok()) { why = what + "을 쓸 수 없다: " + tmp.string(); return false; }
        for (const auto& l : lines) w.stream() << l << "\n";
        if (!w.close()) {   // 잘린 펼친 덱을 읽게 두지 않는다(여섯째 검토 S2)
            std::error_code ec;
            fs::remove(tmp, ec);
            why = what + "을 쓰다 멈췄다: " + w.error();
            return false;
        }
    }
    tmp_ = tmp.string();
    return true;
}

Mesh fileMesh(const std::vector<std::string>& mainLines, const File& f, int* width) {
    const int mainFw = deckFieldWidth(mainLines);
    // ★제 `*KEYWORD` 가 없는 인클루드는 주 덱 폭을 물려받는다(2026-12-19 · 12차 RD 검토 결정 Q2 (가) — FlatDeck(`inlined` · `widthMixWhy`)와 한 규칙 ·
    //   LS-DYNA 는 폭을 주 덱 `*KEYWORD` 로 전체에 정한다). 리더는 파일마다 제 `*KEYWORD` 를 보므로 그런 파일은 주 덱의 `*KEYWORD` 줄을 앞에 붙인
    //   임시 사본으로 읽는다(주 덱이 표준 폭이면 그대로). 예전엔 표준 폭으로 읽어 I10 · LONG 주 덱 아래에서 「폭이 다르다」 로 건너뛰었다
    std::string mainKw;
    for (const auto& l : mainLines)
        if (isKeywordCardLine(l)) { mainKw = l; break; }
    const bool ownKw = hasKeywordCard(f.lines);
    if (width) *width = ownKw && !f.sign ? deckFieldWidth(f.lines) : mainFw;   // 부호를 받은 파일은 키워드 줄마다 폭이 적혀 있다
    KFileReader reader;
    if (!f.sign && (ownKw || mainFw == 8 || mainKw.empty())) return reader.readFile(f.path);
    // 임시 사본은 나만 읽게 만든다(2026-12-20 · 12차 RD 고침 RD-2 — 예전엔 공용 temp 에 0644 로 덱 본문을 썼다)
    const fs::path tmp = reserveTempDeck("incw");
    if (tmp.empty()) throw std::runtime_error("폭을 물려받아 읽을 임시 사본을 만들 수 없다");
    struct Gone { fs::path p; ~Gone() { std::error_code ec; fs::remove(p, ec); } } gone{tmp};
    {
        std::ofstream o(tmp, std::ios::binary | std::ios::trunc);
        o << mainKw << "\n";
        for (const auto& l : f.lines) o << l << "\n";
        o << "*END\n";
        if (!o) throw std::runtime_error("폭을 물려받아 읽을 임시 사본을 쓸 수 없다: " + tmp.string());
    }
    return reader.readFile(tmp.string());
}

ReaderMax readerMax(const std::vector<std::string>& mainLines, const Closure& c, IncludeNodes* nodes) {
    ReaderMax r;
    const int mainFw = deckFieldWidth(mainLines);
    const auto grid = [](const std::string& l) { return deckscan::isKeywordLine(l) && (l.compare(1, 4, "NODE") == 0 || l.compare(1, 7, "ELEMENT") == 0); };
    if (std::any_of(c.solved.begin(), c.solved.end(), grid)) {   // 절점 · 요소 번호를 `&변수` 로 적은 카드 — 주 덱의 것도 든다. 자리(nodes)와 파일(elemPidFile)은 말하지 않는다
        File f;
        f.lines = c.solved;
        f.sign = '-';                       // 폭은 키워드 줄마다 적혀 있다
        try {
            const Mesh m = fileMesh(mainLines, f);
            r.node = m.getMaxNodeId();
            r.elem = m.getMaxElementId();
            for (const auto& [eid, e] : m.getElements()) { (void)eid; r.part = std::max(r.part, e.partId); }
        } catch (const std::exception& e) {
            r.unsure.push_back(std::string("번호를 매개변수로 적은 *NODE · *ELEMENT 카드 — 메시로 읽지 못해 세지 못했다: ") + e.what());
        }
    }
    for (size_t fi = 0; fi < c.files.size(); ++fi) {
        const auto& f = c.files[fi];
        const int fw = hasKeywordCard(f.lines) && !f.sign ? deckFieldWidth(f.lines) : mainFw;   // `fileMesh` 가 읽는 폭
        if (fw != mainFw)
            r.unsure.push_back(f.path + " — `*KEYWORD` 의 폭(" + std::to_string(fw) + ")이 주 덱(" +
                               std::to_string(mainFw) + ")과 다르다");
        try {
            const Mesh m = fileMesh(mainLines, f);
            if (nodes) {   // 절점 자리(B1 · B2 · B4) — 폭을 단정할 수 있는 파일만
                if (fw != mainFw) nodes->skipped.push_back({f.path, "폭이 주 덱과 달라 읽지 않는다"});
                else
                    for (const auto& [nid, nd] : m.getNodes()) {
                        auto code = [](int c) { return static_cast<int8_t>(c > 0 && c < 8 ? c : 0); };
                        auto [it, fresh] = nodes->pos.try_emplace(nid, IncludeNodes::P{nd.position.x, nd.position.y, nd.position.z,
                                                                                       static_cast<uint32_t>(fi), code(nd.tc), code(nd.rc)});
                        if (!fresh) nodes->dupFile.try_emplace(nid, static_cast<uint32_t>(fi));
                    }
            }
            r.node = std::max(r.node, m.getMaxNodeId());
            // 스칼라 절점(`*NODE_SCALAR` · `_VALUE` — 보 `_WARPAGE` 의 SN)도 절점 번호다 — 리더는 `*NODE` 만 담는다(셋째 묶음)
            r.node = std::max(r.node, scalarNodeMaxId(f.lines));
            r.elem = std::max(r.elem, m.getMaxElementId());
            for (const auto& [pid, part] : m.parts) {
                r.part = std::max(r.part, pid);
                r.partSection = std::max(r.partSection, part.sectionId);
            }
            for (const auto& [mid, mat] : m.materials) {
                (void)mat;
                r.material = std::max(r.material, mid);
            }
            for (const auto& [eid, e] : m.getElements()) {
                (void)eid;
                r.elemPidFile.emplace(e.partId, f.path);
                r.part = std::max(r.part, e.partId);   // `*PART` 카드가 이 파일에 없어도 쓰이는 번호다(2026-12-23)
            }
            for (const auto& [pid, n] : m.readerLostElements) {   // 뒤 정의에 덮인 요소(족을 건넌 같은 번호 — 셸 1 · 솔리드 1)의 파트도 이 파일에 있다
                (void)n;
                r.elemPidFile.emplace(pid, f.path);
                r.part = std::max(r.part, pid);
            }
        } catch (const std::exception& e) {
            r.unsure.push_back(f.path + " — 메시로 읽지 못해 노드·요소·파트·재질 번호를 세지 못했다: " + e.what());
            if (nodes) nodes->skipped.push_back({f.path, std::string("메시로 읽지 못했다(") + e.what() + ")"});
        }
    }
    // ★같은 파일을 두 번 인클루드한 꼴(닫힘은 한 번만 읽고 cycles 에 적는다) — LS-DYNA 에선 그 파일의 절점이 모두 두 번 정의된다(12차 RD 검토 결정
    //   Q4 (가) 「같은 파일을 두 번 인클루드한 꼴도 겹침으로」). 그 파일의 절점을 겹친 번호로 적는다(둘째 파일 = 같은 파일)
    if (nodes && !c.cycles.empty())
        for (const auto& cyc : c.cycles)
            for (size_t fi = 0; fi < c.files.size(); ++fi) {
                if (!sameFile(c.files[fi].path, cyc)) continue;
                for (const auto& [nid, p] : nodes->pos)
                    if (p.file == fi) nodes->dupFile.try_emplace(nid, static_cast<uint32_t>(fi));
            }
    return r;
}

IncludeHit nodesInIncludes(const std::string& mainPath, const std::vector<int>& ids) {
    IncludeHit h;
    if (ids.empty()) return h;
    std::vector<std::string> mainLines;
    {
        std::ifstream mf(mainPath);
        for (std::string l; std::getline(mf, l);) { if (!l.empty() && l.back() == '\r') l.pop_back(); mainLines.push_back(l); }
    }
    const Closure clo = read(mainPath, mainLines);
    IncludeNodes inc;
    if (!clo.files.empty()) (void)readerMax(mainLines, clo, &inc);
    h.gaps = unreadText(clo, &inc);
    for (int nid : ids) {
        auto it = inc.pos.find(nid);
        if (it == inc.pos.end()) continue;
        if (h.n++ == 0) { h.first = nid; h.file = it->second.file < clo.files.size() ? clo.files[it->second.file].path : std::string(); }
        h.hits.push_back(nid);
        h.hitFiles.push_back(it->second.file < clo.files.size() ? clo.files[it->second.file].path : std::string());
    }
    return h;
}

std::string mainOnlyNodesRefusal(const std::string& op, const std::string& mainPath, const std::set<int>& present,
                                 const std::set<int>& missing, const std::string& tail, IncludeHit* rest, const std::string& why) {
    std::vector<int> ask(missing.begin(), missing.end());
    ask.insert(ask.end(), present.begin(), present.end());
    const IncludeHit hit = nodesInIncludes(mainPath, ask);
    if (rest) *rest = hit;
    size_t dupN = 0, onlyN = 0;
    int dupFirst = 0, onlyFirst = 0;
    std::string dupFile, onlyFile;
    for (size_t k = 0; k < hit.hits.size(); ++k) {
        if (present.count(hit.hits[k])) { if (dupN++ == 0) { dupFirst = hit.hits[k]; dupFile = hit.hitFiles[k]; } }
        else if (onlyN++ == 0) { onlyFirst = hit.hits[k]; onlyFile = hit.hitFiles[k]; }
    }
    if (dupN > 0)
        return op + ": 절점 " + std::to_string(dupFirst) + " 이 주 덱과 인클루드 「" + dupFile + "」 에 둘 다 정의돼 있다(겹친 " + std::to_string(dupN) +
               " 개) — 어느 자리인지 정하지 않는다(LS-DYNA 는 번호가 겹친 덱을 멈춘다) — 출력 파일을 쓰지 않았습니다";
    if (onlyN > 0)
        return op + (why.empty() ? ": 옮길 절점 " : ": 절점 ") + std::to_string(onlyN) + " 개가 인클루드 「" + onlyFile + "」 안에 정의돼 있다(첫째 절점 " +
               std::to_string(onlyFirst) + ") — " + (why.empty() ? std::string("주 덱만 고쳐 쓰므로 옮기지 못한다") : why) + " · " + tail +
               " — 출력 파일을 쓰지 않았습니다";
    return std::string();
}

std::string unreadText(const Closure& c, const IncludeNodes* nodes) {
    std::vector<std::string> gaps;
    for (const auto& u : c.unresolved) gaps.push_back("인클루드 「" + u.name + "」 를 찾지 못했다");
    for (const auto& n : c.notFollowed) gaps.push_back("`" + n.keyword + "` 「" + n.name + "」 는 따라가지 않는다");
    if (nodes)
        for (const auto& [path, why] : nodes->skipped) gaps.push_back("「" + path + "」 는 " + why);
    if (c.depthCut) gaps.push_back("인클루드 깊이 상한에 걸려 더 따라가지 않았다");
    std::string t;
    for (size_t g = 0; g < gaps.size() && g < 4; ++g) t += (g ? " · " : "") + gaps[g];
    if (gaps.size() > 4) t += " 외 " + std::to_string(gaps.size() - 4) + " 곳";
    return t;
}

std::string unreadWarning(const std::string& mainPath, const std::string& tail, const std::vector<std::string>& cards) {
    const Closure c = readPaths(mainPath);
    std::string why = unreadText(c, nullptr);
    size_t over = 0, said = 0;
    for (const auto& f : c.files) {
        if (cards.empty()) break;
        std::set<std::string> found;
        std::ifstream in(f.path);
        for (std::string l; std::getline(in, l);) {
            if (!deckscan::isKeywordLine(l)) continue;
            const std::string kw = deckscan::kwBare(deckscan::keywordToken(l));
            if (kw == "*END") break;
            for (const auto& k : cards)
                if (kw == k || kw.rfind(k + "_", 0) == 0) found.insert(kw);
        }
        if (found.empty()) continue;
        if (said == 4) { ++over; continue; }
        ++said;
        std::string names;
        size_t n = 0;
        for (const auto& k : found) if (++n <= 5) names += (n > 1 ? " · " : "") + k;
        if (n > 5) names += " 외 " + std::to_string(n - 5) + " 가지";
        why += (why.empty() ? "" : " · ") + ("인클루드 「" + f.path + "」 의 카드(" + names + ")를 읽지 않는다");
    }
    if (over) why += " 외 " + std::to_string(over) + " 곳";
    return why.empty() ? std::string() : "「" + mainPath + "」 — " + why + ". " + tail;
}

std::string unreadMeshWarning(const std::string& mainPath) {
    return unreadWarning(mainPath, "그 안의 절점 · 요소는 옮기지도 셈하지도 않았다 — 함께 다루려면 닫힘을 펼친 한 파일을 주십시오(맨 *INCLUDE 는 strip 의 "
                                   "flatten_includes: true 로 펼친다)",
                         {"*NODE", "*ELEMENT_SOLID", "*ELEMENT_SHELL", "*ELEMENT_TSHELL", "*ELEMENT_BEAM"});
}

std::string unreadCardWarning(const std::string& mainPath, const std::vector<std::string>& cards) {
    return unreadWarning(mainPath, "이 명령은 주 덱의 카드만 본다 — 같은 카드가 그 안에 있으면 두 장이 되거나 옛 값이 남는다", cards);
}

}  // namespace include_closure
}  // namespace KooRemapper
