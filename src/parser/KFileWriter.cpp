#include "parser/DeckScan.h"   // isKeywordLine — 리더와 같은 1열 키워드 규칙
#include "parser/ElementCardLayout.h"
#include "parser/KFileWriter.h"
#include "util/YamlComment.h"   // yamlSkipBOM — 원본 덱 맨 앞의 BOM
#include <sstream>
#include <iomanip>
#include <ctime>
#include <algorithm>
#include <fstream>
#include <iterator>
#include <map>

// Knowledge graph (lat.md):
//   @lat: [[modules/parser]]

namespace KooRemapper {

namespace {
// 키워드 줄은 리더와 같은 규칙(`deckscan::isKeywordLine` — 1열 `*` + 글자 · Vol_I 17940). 들여쓴 `*` 줄은 앞 블록의 데이터다 —
// 예전엔 들여쓴 `  *END` 를 끝으로 보아 거기서 `*END` 를 쓰고 원본의 `*END` 를 또 베꼈다(`*END` 가 둘 · 2026-11-08 재검토)
using deckscan::isKeywordLine;

}  // namespace

KFileWriter::KFileWriter()
    : precision_(9)
    , includeHeader_(true)
{}

// 2차 솔리드를 쓸 수 있나 — TET10 인데 덱 순서 전체 절점(`Mesh::solidAllNodes`)이 없으면 쓸 수 없다. 코너 넷만 쓰면
// ELFORM 16·17 파트에 TET4 카드가 들어간다(중간절점이 조용히 사라진다). 리더가 읽은 요소는 늘 전체 절점을 갖는다 —
// 요소를 하나씩 옮겨 담은 새 메시에서만 생긴다. 파일을 열기 **전에** 본다(반쯤 쓴 산출을 남기지 않는다).
// 절점 수 옵션 변형(`*ELEMENT_SOLID_H20` · `_H27` … — D17 · 2026-12-04)도 같다 — 코너 여덟만 쓰면 그 키워드의 카드가 모자란다(unfold 가
// 2차 변형을 펴서 `_H20` 아래 여덟 절점을 썼다). 변환 옵션(`_H8TOH20` …)은 덱에 원래 코너만 들어 해당하지 않는다.
static bool secondOrderWritable(const Mesh& mesh, std::string& why) {
    for (const auto& [id, e] : mesh.elements) {
        if (mesh.allNodesOf(id)) continue;
        if (e.type == ElementType::TET10) {
            why = "요소 " + std::to_string(id) + " 는 10절점 사면체인데 중간절점 목록이 없다 — 코너만 쓰면 2차 요소가 사라진다";
            return false;
        }
        const auto* v = mesh.variantOf(id);
        if (!v || v->kw < 0 || static_cast<size_t>(v->kw) >= mesh.variantKeywords.size() || mesh.thickShellIds.count(id)) continue;
        const ElementKeywordInfo info = parseElementKeyword(mesh.variantKeywords[static_cast<size_t>(v->kw)]);
        if (info.family != ElemFamily::SOLID || info.conversion || info.optionNodes <= 8) continue;
        why = "요소 " + std::to_string(id) + " 는 " + info.keyword + " 인데 중간절점 목록이 없다 — 코너만 쓰면 그 키워드의 절점 카드가 " +
              "모자란다(2차 변형의 중간절점을 다시 짓지 못한다)";
        return false;
    }
    return true;
}

// ★리더가 같은 번호의 뒤 카드에 덮여 잃은 요소가 있으면 쓰지 않는다(2026-11-17 · DF-14 · 사용자 결정 「감지 · 경고 · 쓰기 거절」).
//   요소 표가 번호 하나로 열쇠를 잡아, 솔리드 1 과 셸 1 처럼 족을 건넌 번호(LS-DYNA 는 족마다 따로 받는다)도 앞 정의를 잃는다. 그대로
//   쓰면 잃은 요소가 산출 덱에서 말없이 빠진다 — 원본을 베끼는 쓰기도 원본 셸 블록과 번호가 같은 솔리드를 건너뛰므로 같다.
//   표는 리더만 채우고(`Mesh::readerLostElements`), 새로 짓는 메시는 원본 것을 옮겨 받는다. 파일을 열기 **전에** 본다
static bool readerLossWritable(const Mesh& mesh, std::string& why) {
    if (mesh.readerLostElements.empty()) return true;
    why = "입력 덱의 " + mesh.readerLossText() + " — 이대로 쓰면 그 요소가 산출 덱에서 빠진다. " + mesh.readerLossAdvice();
    return false;
}

// 번호가 덱의 정수 칸에 들어가나 — 8칸 덱(맨 `*KEYWORD`)에 9자리 번호를 쓰면 칸이 붙은 깨진 덱이 rc 0 으로 나갔다(2026-11-21). 원본이
// `*NODE %` 처럼 블록마다 폭을 넓혀 그 번호를 담았더라도 이 쓰기는 덱이 선언한 폭 하나로만 쓴다 — 못 담으면 쓰지 않는다. 10칸
// 이상은 LS-DYNA 정수 상한(2147483647 — 열 자리 · Vol_I 19325)이 다 들어간다. 셸 · 두께 셸은 메시에서 쓸 때만 본다(원본 블록을
// 그대로 옮기면 그 줄은 원본의 폭이다). 파일을 열기 **전에** 본다
static bool idsFitField(const Mesh& mesh, int fw, bool shellsFromMesh, std::string& why) {
    if (fw >= 10) return true;
    long long limit = 1;
    for (int i = 0; i < fw; ++i) limit *= 10;
    auto fits = [&](long long v, const char* what) {
        if (v < limit) return true;
        why = std::to_string(fw) + "칸에 들어가지 않는 번호가 있다 — " + what + " " + std::to_string(v) + ". 이 쓰기는 덱이 선언한 칸 폭(" +
              std::to_string(fw) + ") 하나로 쓴다 — 번호를 낮추거나 `*KEYWORD I10=Y` 로 선언한 덱으로 다시 돌린다";
        return false;
    };
    for (const auto& [id, node] : mesh.nodes)
        if (!fits(node.id, "절점 번호")) return false;
    for (const auto& [id, e] : mesh.elements) {
        if (!shellsFromMesh && (e.type == ElementType::QUAD4 || mesh.thickShellIds.count(id))) continue;
        // 옵션 변형은 원본 블록을 그대로 옮기거나(원본을 따라 쓰는 쓰기) 그 블록의 폭으로 쓴다(`writeVariantSections`) — 그 폭에 든다
        if (const auto* v = mesh.variantOf(id)) {
            if (!shellsFromMesh || v->fw >= 10) continue;
        }
        if (!fits(e.id, "요소 번호") || !fits(e.partId, "요소의 파트 번호")) return false;
        if (const auto* all = mesh.allNodesOf(id)) {
            for (int n : *all)
                if (!fits(n, "요소가 가리키는 절점 번호")) return false;
        } else {
            for (int n : e.nodeIds)
                if (!fits(n, "요소가 가리키는 절점 번호")) return false;
        }
    }
    return true;
}

// 절점 줄의 칸 from 부터를 nodes[at…] 로 바꾼 줄 — 다른 칸(EID · PID)은 그대로. 콤마 줄은 콤마로 잇는다
static std::string withNodes(const std::string& line, int fw, int from, int at, const std::vector<int>& nodes) {
    auto f = deckscan::cardFields(line, fw);
    const bool comma = line.find(',') != std::string::npos;
    std::ostringstream out;
    for (size_t q = 0; q < f.size(); ++q) {
        const size_t n = static_cast<size_t>(at) + q - static_cast<size_t>(from);
        if (q >= static_cast<size_t>(from) && n < nodes.size() && deckscan::fieldInt(f, q) != nodes[n]) f[q] = std::to_string(nodes[n]);
        if (comma) out << (q ? "," : "") << f[q];
        else out << std::setw(fw) << f[q];
    }
    return out.str();
}

bool KFileWriter::writeFileWithSource(const std::string& filename, const Mesh& mesh,
                                      const std::string& sourceFile,
                                      bool useMappedPositions) {
    errorMessage_.clear();
    if (!secondOrderWritable(mesh, errorMessage_)) return false;
    if (!readerLossWritable(mesh, errorMessage_)) return false;

    // Slurp source so we can stream it out while substituting NODE/ELEMENT
    // blocks. Reading first guards against the case where filename and
    // sourceFile point at the same path.
    std::ifstream src(sourceFile);
    if (!src.is_open()) {
        errorMessage_ = "Cannot open source file for preservation: " + sourceFile;
        return false;
    }
    yamlSkipBOM(src);   // 맨 앞 BOM 은 건너뛴다(리더와 같다) — 안 떼면 원본 `*KEYWORD` 줄이 키워드로 안 읽혀 한 번 더 실린다
    std::vector<std::string> srcLines;
    srcLines.reserve(1024);
    {
        std::string line;
        while (std::getline(src, line)) {
            if (!line.empty() && line.back() == '\r') line.pop_back();
            srcLines.push_back(std::move(line));
        }
    }
    src.close();

    // 원본의 개행을 그대로 따른다. 위 루프가 CR 을 떼므로(그 자체는 옳다 — 남기면 뒤의 파싱이
    // 깨진다) 여기서 되붙이지 않으면 CRLF 덱이 조용히 LF 로 바뀐다. 호출부는 고칠 것이 없다.
    newline_ = deck_newline::detect(sourceFile);

    // ★원본의 **첫** `*END` 앞만 본다(LS-DYNA · 리더가 거기서 멈춘다). 그 뒤 줄은 아래 걸음이 그대로 베낀다. 예전엔 `*KEYWORD` 찾기 · 폭 ·
    //   셸 번호 미리 훑기가 덱 끝까지 읽어, 첫 `*END` 뒤의 읽히지 않는 셸 블록에 산 솔리드와 같은 번호가 있으면 그 솔리드를 쓰지 않았다
    //   (map rc 0 · 2026-11-08 여섯째 검토)
    //   첫 `*END` 뒤 줄은 따로 옮겨 두고(보통 없거나 몇 줄) 앞 줄들을 그대로 「살아 있는 줄」 로 쓴다 — 예전엔 앞 줄 전부를 새 벡터로
    //   베꼈다(160만 요소 덱에서 337만 줄 · B16 · 2026-12-04). 쓰는 걸음은 앞 줄 다음 뒤 줄을 이어 본다
    std::vector<std::string> tailLines;
    {
        const size_t firstEnd = deckscan::firstEndLine(srcLines);
        tailLines.assign(std::make_move_iterator(srcLines.begin() + static_cast<std::ptrdiff_t>(firstEnd)),
                         std::make_move_iterator(srcLines.end()));
        srcLines.resize(firstEnd);
    }
    const std::vector<std::string>& liveLines = srcLines;
    // ★덧카드 바꿔 쓰기(setVariantExtraOverride — map 의 `_ORTHO` A · D 돌리기 · 2026-12-04) — 원본 변형 블록에서 그 요소 카드의 덧카드 줄
    //   자리를 정본 줄 수(elementCardSpan — 리더 · 색인과 같은 판정)로 찾는다. 원본 줄 번호 → 새 줄
    // ★절점 차례를 바꾼 요소(`Mesh::rewoundIds` — 거울 · 2026-12-22)의 절점 줄도 여기서 바꾼다 — 변형 · 두께 셸 블록은 줄째 베끼므로 예전엔
    //   메시에서 바꾼 차례가 산출에 나가지 않았다(음수 부피 · rc 0)
    std::unordered_map<size_t, std::string> newLine;
    const bool anyExtra = variantExtraOverride_ && !variantExtraOverride_->empty();
    if (anyExtra || !mesh.rewoundIds.empty()) {
        const int deckFw = deckFieldWidth(liveLines);
        ElementKeywordInfo info;
        bool in = false, title = false;
        int fw = deckFw, remaining = 0, k = 0;
        ElementCardSpan span;
        const std::vector<std::string>* ex = nullptr;
        std::vector<int> nodes;   // 바꿔 쓸 절점(카드 차례) — 비었으면 그대로
        for (size_t i = 0; i < liveLines.size(); ++i) {
            const std::string& l = liveLines[i];
            if (isKeywordLine(l)) {
                const std::string name = gridReaderKeywordName(l);
                title = name == "ELEMENT_TSHELL_TITLE";
                in = gridVariantKeyword(l) || name == "ELEMENT_TSHELL" || title;
                if (in) info = parseElementKeyword(l);
                in = in && !info.dataDependent && info.supported;
                fw = keywordFieldWidth(l, deckFw);
                remaining = 0;
                continue;
            }
            if (!in) continue;
            const size_t g = l.find_first_not_of(" \t");
            if (g != std::string::npos && l[g] == '$') continue;
            if (g == std::string::npos && remaining == 0) continue;
            if (title) { title = false; continue; }
            if (remaining == 0) {
                const auto f = deckscan::cardFields(l, fw);
                int pidN = 0;
                if (info.family == ElemFamily::SOLID && !info.conversion)
                    if (auto it = mesh.partSolidElform.find(deckscan::fieldInt(f, 1)); it != mesh.partSolidElform.end())
                        pidN = solidNodesFromElform(it->second);
                span = elementCardSpan(info, f, pidN);
                remaining = span.lines;
                k = 0;
                const int eid = deckscan::fieldInt(f, 0);
                ex = nullptr;
                if (anyExtra)
                    if (auto ov = variantExtraOverride_->find(eid); ov != variantExtraOverride_->end()) ex = &ov->second;
                nodes.clear();
                if (mesh.rewoundIds.count(eid)) {
                    if (const auto* all = mesh.allNodesOf(eid)) nodes = *all;
                    else if (const Element* el = mesh.getElement(eid)) nodes.assign(el->nodeIds.begin(), el->nodeIds.end());
                }
            }
            const int e = k - (span.nodeFirst + span.nodeLines);
            if (ex && e >= 0 && static_cast<size_t>(e) < ex->size()) newLine[i] = (*ex)[static_cast<size_t>(e)];
            if (!nodes.empty() && k >= span.nodeFirst && e < 0) newLine[i] = withNodes(l, fw, k == span.nodeFirst ? span.nodeFieldSkip : 0,
                                                                                    k == span.nodeFirst ? 0 : 10 * (k - span.nodeFirst) - span.nodeFieldSkip, nodes);
            ++k;
            --remaining;
        }
    }
    if (sourceEdit_ && !sourceEdit_(liveLines, newLine, errorMessage_)) return false;
    // 원본 덱이 선언한 칸 폭을 따른다. 원본의 `*KEYWORD I10=Y` 는 그대로 베껴 나가므로
    // 이것을 안 하면 **선언은 10칸인데 본문은 8칸인 덱**이 나간다(그 상태로 rc=0 이었다).
    idFieldWidth_ = KooRemapper::deckFieldWidth(liveLines);
    // 번호가 그 칸에 안 들어가면 산출을 만들기 전에 멈춘다(셸 · 두께 셸 블록은 원본 줄을 그대로 옮기므로 보지 않는다)
    if (!idsFitField(mesh, idFieldWidth_, /*shellsFromMesh=*/false, errorMessage_)) return false;

    DeckWriter writer(filename, newline_);
    if (!writer.ok()) {
        errorMessage_ = "Cannot create file: " + filename;
        return false;
    }
    std::ostream& out = writer.stream();

    try {
        // ★원본에 `*KEYWORD` 가 **없을 때만** 넣는다. 있는 덱 앞에 맨 `*KEYWORD` 를 끼우면
        //   `deckFieldWidth` 가 **첫 번째** 것에서 멈추므로 `*KEYWORD I10=Y` 덱이 8칸으로
        //   읽힌다 — 선언 10칸·본문 8칸이라는 cnrb2 의 그 결함을 쓰는 쪽에서 되살리는 꼴이다.
        //   없는 덱은 지금도 8 이므로(`deckFieldWidth` 의 마지막 `return 8`) 폭은 안 움직인다.
        //   `includeHeader_` 밖에 둔다 — 이건 머리말 장식이 아니라 **있어야 읽히는 카드**다.
        if (!KooRemapper::hasKeywordCard(liveLines)) out << "*KEYWORD\n";
        if (includeHeader_) writeHeader(out);

        // Block-skipping state machine. When we enter a NODE or ELEMENT_SOLID
        // block, we drop the source content (the keyword line itself and all
        // subsequent data lines) until the next *KEYWORD. The replacement
        // block is emitted once, at the first time we see the corresponding
        // keyword. `*END` is emitted by writeEnd() at the very bottom, so we
        // skip any `*END` line we find in the source.
        bool inSkipBlock = false;
        bool nodeEmitted = false;
        bool elemEmitted = false;
        bool endSuppressed = false;  // we'll emit our own *END

        // 셸 · 두께 셸 블록은 원본 줄을 그대로 옮긴다. 리더가 그 요소도 메시에 담았지만 `writeElementSection` 이 메시의 사실(QUAD4 ·
        // 두께 셸 표지)로 `*ELEMENT_SOLID` 에서 뺀다. 예전엔 여기서 원본의 셸 블록 줄을 8칸으로 다시 읽어 번호를 모았다 — 10칸 줄 ·
        // 두께 카드 · 리더가 안 읽는 변형(`_BETA` · `_COMPOSITE`)의 줄에서 나온 수와 번호가 같은 솔리드가 산출에서 빠졌다(rc 0 ·
        // 2026-11-21)

        auto emitOurNodes = [&]() {
            if (nodeEmitted) return;
            writeNodeSection(out, mesh, useMappedPositions);
            nodeEmitted = true;
        };
        auto emitOurElems = [&]() {
            if (elemEmitted) return;
            writeElementSection(out, mesh);
            elemEmitted = true;
        };

        // ★원본의 **첫** `*END` 에서 끝낸다 — 못 쓴 블록을 그 앞에 쓰고 `*END` 를 쓴 뒤, 남은 원본 줄은 그대로 베낀다(LS-DYNA 는 첫
        //   `*END` 에서 멈추고 리더도 거기서 멈춘다). 예전엔 원본의 `*END` 를 모두 지우고 맨 끝에 하나만 써, 첫 `*END` 뒤에 있던 카드
        //   (읽히지 않던 것)가 산출에서 **살아났다** — map 이 덱 끝의 죽은 `*PART` 를 첫 `*END` 앞으로 옮겼다(셋째 묶음)
        bool afterEnd = false;
        auto emitLine = [&](const std::string& line) {
            if (afterEnd) { out << line << "\n"; return; }
            // Detect start of a new keyword block — 리더와 같은 키워드 줄(1열 `*` + 글자)만
            const bool isKeyword = isKeywordLine(line);

            if (isKeyword) {
                // Exiting the previous skip block (if any).
                inSkipBlock = false;

                // 블록 이름은 리더가 뽑는 그 이름으로 가른다(`*NODE%` 처럼 접미사를 붙여 쓴 줄도 리더는 `NODE` 로 읽는다)
                const std::string name = gridReaderKeywordName(line);
                if (name == "NODE") {
                    // *NODE family — match exact *NODE only, not *NODE_*
                    // variants like *NODE_RIGID_SURFACE.
                    emitOurNodes();
                    inSkipBlock = true;
                    return;
                }
                if (name == "ELEMENT_SOLID" || name == "ELEMENT_SOLID_TITLE") {
                    // 맨 이름만 건너뛴다 — 옵션 변형 블록(`*ELEMENT_SOLID_ORTHO` …)은 2026-12-04(D17)부터 리더가 메시에 담지만
                    // `writeElementSection` 이 그 요소를 빼므로 원본 블록을 그대로 옮긴다(덧카드까지 바이트 그대로)
                    emitOurElems();
                    inSkipBlock = true;
                    return;
                }
                // 끝도 리더가 뽑는 이름으로 — `*END-` 를 리더 · `firstEndLine` 은 끝으로 읽는데 여기만 지나쳐 `*END-` 를 베끼고
                // `*END` 를 또 썼다(끝이 둘 · 2026-11-21 검토). `*END_X` 는 리더에게도 끝이 아니다
                if (name == "END") {
                    emitOurNodes();
                    emitOurElems();
                    writeEnd(out);
                    endSuppressed = true;
                    afterEnd = true;
                    return;
                }
                // Other keyword — fall through to verbatim emit
            }

            if (inSkipBlock) return;
            out << line << "\n";
        };
        for (size_t i = 0; i < srcLines.size(); ++i) {
            auto rp = newLine.find(i);   // 덧카드 · 절점 줄 바꿔 쓰기(위) — 변형 · 두께 셸 블록은 건너뛰는 블록이 아니다
            emitLine(rp == newLine.end() ? srcLines[i] : rp->second);
        }
        for (const std::string& line : tailLines) emitLine(line);

        // If the source somehow lacked the keyword we were planning to
        // substitute, emit it now so the output is still well-formed.
        if (!afterEnd) {   // 원본에 *END 가 없었다 — 끝에 쓴다
            if (!nodeEmitted) writeNodeSection(out, mesh, useMappedPositions);
            if (!elemEmitted) writeElementSection(out, mesh);
            writeEnd(out);
        }
        (void)endSuppressed;

        // 쓰기 · 닫기 실패(디스크 참 · 파일 크기 상한)면 잘린 덱이다 — 성공이라 하지 않는다(여섯째 검토 S2)
        if (!writer.close()) {
            errorMessage_ = "덱을 쓰다 멈췄다: " + writer.error();
            return false;
        }
        return true;
    }
    catch (const std::exception& e) {
        errorMessage_ = std::string("Error writing file: ") + e.what();
        writer.close();
        return false;
    }
}

bool KFileWriter::writeFile(const std::string& filename, const Mesh& mesh,
                            bool useMappedPositions) {
    errorMessage_.clear();
    if (!secondOrderWritable(mesh, errorMessage_)) return false;
    if (!readerLossWritable(mesh, errorMessage_)) return false;

    if (!idsFitField(mesh, idFieldWidth_, /*shellsFromMesh=*/verbatimShellSource_.empty(), errorMessage_)) return false;
    // 셸 블록을 옮겨 올 덱은 산출을 만들기 전에 연다 — 못 열면 빈 산출을 남기지 않는다
    std::ifstream shellSrc;
    if (!verbatimShellSource_.empty()) {
        shellSrc.open(verbatimShellSource_);
        if (!shellSrc.is_open()) {
            errorMessage_ = "셸 블록을 옮겨 올 덱을 열 수 없다: " + verbatimShellSource_;
            return false;
        }
    }

    // 원본 덱이 없는 경로 — 호출자가 setNewline 으로 정해 준 개행을 쓴다(기본 LF).
    DeckWriter writer(filename, newline_);
    if (!writer.ok()) {
        errorMessage_ = "Cannot create file: " + filename;
        return false;
    }
    std::ostream& file = writer.stream();

    try {
        // ★이 경로는 메시 하나로 **덱 전체를 지어낸다** — 원본이 없으니 `*KEYWORD` 도
        //   아무도 안 준다. 빠지면 LS-DYNA 가 키워드 덱으로 안 읽는다.
        //   `includeHeader_` 밖에 둔다(위와 같은 이유). DynainWriter·IGA·surface_extract 와
        //   같은 차례 — 카드가 먼저, `$` 머리말이 뒤다.
        //   본문을 쓰는 그 폭을 선언한다 — 10칸 · 20칸 본문 위에 맨 `*KEYWORD` 를 쓰면 LS-DYNA 가 8칸으로 읽는다(2026-11-21)
        file << (idFieldWidth_ >= 20 ? "*KEYWORD LONG=Y\n" : idFieldWidth_ == 10 ? "*KEYWORD I10=Y\n" : "*KEYWORD\n");
        if (includeHeader_) {
            writeHeader(file);
        }

        writeNodeSection(file, mesh, useMappedPositions);
        writeElementSection(file, mesh);
        // 셸 · 두께 셸은 제 키워드로(예전엔 `*ELEMENT_SOLID` 에 섞였다) — 옮겨 올 덱이 있으면 그 블록을 줄째 옮긴다
        if (verbatimShellSource_.empty()) writeShellSections(file, mesh);
        else copyShellBlocks(file, shellSrc);
        // 옵션 변형은 메시에서 그 키워드 · 덧카드째(옮겨 올 덱이 있어도 — op 이 지운 변형 요소를 되살리지 않는다 · D17)
        writeVariantSections(file, mesh);
        writeEnd(file);

        if (!writer.close()) {   // 쓰기 · 닫기 실패면 잘린 덱이다(여섯째 검토 S2)
            errorMessage_ = "덱을 쓰다 멈췄다: " + writer.error();
            return false;
        }
        return true;
    }
    catch (const std::exception& e) {
        errorMessage_ = std::string("Error writing file: ") + e.what();
        writer.close();
        return false;
    }
}

void KFileWriter::writeHeader(std::ostream& file) {
    // Get current time
    std::time_t now = std::time(nullptr);
    char timeStr[64];
    std::strftime(timeStr, sizeof(timeStr), "%Y-%m-%d %H:%M:%S", std::localtime(&now));

    file << "$" << '\n';
    file << "$ LS-DYNA Keyword File" << '\n';
    file << "$ Generated by KooRemapper" << '\n';
    file << "$ Date: " << timeStr << '\n';
    file << "$" << '\n';
}

void KFileWriter::writeNodeSection(std::ostream& file, const Mesh& mesh,
                                   bool useMappedPositions) {
    file << "*NODE" << '\n';
    file << "$#   nid               x               y               z" << '\n';

    // Sort nodes by ID for consistent output
    std::vector<std::pair<int, const Node*>> sortedNodes;
    for (const auto& [id, node] : mesh.nodes) {
        sortedNodes.push_back({id, &node});
    }
    std::sort(sortedNodes.begin(), sortedNodes.end(),
              [](const auto& a, const auto& b) { return a.first < b.first; });

    for (const auto& [id, nodePtr] : sortedNodes) {
        const Node& node = *nodePtr;
        const Vector3D& pos = useMappedPositions && node.isMapped
                            ? node.mappedPosition
                            : node.position;

        file << std::setw(idFieldWidth_) << node.id
             << formatDouble(pos.x)
             << formatDouble(pos.y)
             << formatDouble(pos.z);
        // TC/RC 는 **둘 중 하나라도 0 이 아닐 때만** 낸다. 그래야 구속이 없는 덱의 출력
        // 바이트가 그대로 남는다(전 op sha256 불변 관문을 깨지 않는다).
        if (node.tc != 0 || node.rc != 0)
            file << std::setw(idFieldWidth_) << node.tc << std::setw(idFieldWidth_) << node.rc;
        file << '\n';
    }
}

void KFileWriter::writeElementSection(std::ostream& file, const Mesh& mesh) {
    // Sort elements by ID
    std::vector<std::pair<int, const Element*>> sortedElements;
    for (const auto& [id, elem] : mesh.elements) {
        // 셸(QUAD4) · 두께 셸은 솔리드 블록에 쓰지 않는다 — 원본이 있으면 그 블록을 그대로 베끼고, 없으면 `writeShellSections` 가 제
        // 키워드로 쓴다(2026-11-08 — 셸은 n5-n8 = n1-n4 인 겹친 육면체로, 두께 셸은 솔리드로 나갔다)
        if (elem.type == ElementType::QUAD4 || mesh.thickShellIds.count(id)) continue;
        // 옵션 변형(`*ELEMENT_SOLID_ORTHO` …)도 맨 솔리드 블록에 쓰지 않는다 — 원본 블록을 그대로 베끼거나 `writeVariantSections` 가 그
        // 키워드 · 덧카드째 쓴다(맨 솔리드로 쓰면 ORTHO 방향 · DOF 스칼라 절점이 사라진다 · D17)
        if (mesh.variantOf(id)) continue;
        sortedElements.push_back({id, &elem});
    }
    // 쉘만 있는 덱이면 쓸 솔리드가 하나도 없다 — 빈 *ELEMENT_SOLID 블록을 남기지 않는다
    if (sortedElements.empty()) return;
    std::sort(sortedElements.begin(), sortedElements.end(),
              [](const auto& a, const auto& b) { return a.first < b.first; });

    // ★20 절점 육면체는 `*ELEMENT_SOLID_H20` 블록으로 가른다(2026-12-23 · 사용자 결정 — Vol_I 의 옵션 이름 · 카드 줄은 아래 두 카드 꼴과 같다).
    //   20 절점 사면체(ELFORM 27)는 육면체가 아니라 맨 블록에 남는다
    std::vector<std::pair<int, const Element*>> plain, hex20;
    for (const auto& se : sortedElements) {
        const auto* all = mesh.allNodesOf(se.first);
        const auto ef = mesh.partSolidElform.find(se.second->partId);
        const bool cubicTet = ef != mesh.partSolidElform.end() && ef->second == 27;
        (all && all->size() == 20 && !cubicTet ? hex20 : plain).push_back(se);
    }
    if (!plain.empty()) writeSolidBlock(file, mesh, plain, "*ELEMENT_SOLID");
    if (!hex20.empty()) writeSolidBlock(file, mesh, hex20, "*ELEMENT_SOLID_H20");
}

void KFileWriter::writeSolidBlock(std::ostream& file, const Mesh& mesh, const std::vector<std::pair<int, const Element*>>& sortedElements,
                                  const char* keyword) {
    file << keyword << '\n';

    // ★2차 솔리드가 하나라도 있으면 블록 전체를 **표준 두 카드 꼴**로 쓴다 — Card 1 = EID PID · Card 2 이후 = 절점 열 칸씩
    //   (Vol_I 163572-163667). 아래 한 줄 꼴(EID PID N1..N8)은 4-8절점 요소만 받는 옛 꼴이다(Remark 4) — 2차 요소를 그
    //   꼴로 쓰면 중간절점이 사라진다(2026-10-17 전에는 TET10 이 앞 8칸만 써졌다). 한 블록에 두 꼴을 섞지 않는다.
    bool anySecond = false;
    for (const auto& [id, elemPtr] : sortedElements)
        if (mesh.allNodesOf(id) || elemPtr->type == ElementType::TET10) { anySecond = true; break; }
    if (anySecond) {
        file << "$#" << std::setw(idFieldWidth_ - 2) << "eid" << std::setw(idFieldWidth_) << "pid" << '\n';
        for (const auto& [id, elemPtr] : sortedElements) {
            const Element& elem = *elemPtr;
            file << std::setw(idFieldWidth_) << elem.id << std::setw(idFieldWidth_) << elem.partId << '\n';
            std::vector<int> nodes;
            if (const auto* all = mesh.allNodesOf(id)) nodes = *all;
            else if (elem.type == ElementType::TET4)
                nodes = {elem.nodeIds[0], elem.nodeIds[1], elem.nodeIds[2], elem.nodeIds[3],
                         elem.nodeIds[3], elem.nodeIds[3], elem.nodeIds[3], elem.nodeIds[3]};
            else nodes.assign(elem.nodeIds.begin(), elem.nodeIds.end());
            for (size_t k = 0; k < nodes.size(); ++k) {
                file << std::setw(idFieldWidth_) << nodes[k];
                if (k % 10 == 9 || k + 1 == nodes.size()) file << '\n';
            }
        }
        return;
    }

    // 주석 눈금도 칸 폭을 따라야 한다 — 10칸 덱에 8칸 눈금을 달면 사람이 칸을 잘못 센다.
    {
        static const char* const kCols[10] = {"eid", "pid", "n1", "n2", "n3",
                                              "n4", "n5", "n6", "n7", "n8"};
        std::ostringstream hdr;
        hdr << "$#";
        for (int c = 0; c < 10; ++c)
            hdr << std::setw(c == 0 ? idFieldWidth_ - 2 : idFieldWidth_) << kCols[c];
        file << hdr.str() << '\n';
    }

    for (const auto& [id, elemPtr] : sortedElements) {
        const Element& elem = *elemPtr;

        file << std::setw(idFieldWidth_) << elem.id
             << std::setw(idFieldWidth_) << elem.partId;

        if (elem.type == ElementType::TET4) {
            // TET4: write 4 nodes, then repeat n4 for n5-n8 (LS-DYNA convention)
            for (int i = 0; i < 4; ++i) {
                file << std::setw(idFieldWidth_) << elem.nodeIds[i];
            }
            for (int i = 4; i < 8; ++i) {
                file << std::setw(idFieldWidth_) << elem.nodeIds[3];  // Repeat n4
            }
        } else {
            // HEX8 and others: write all 8 nodes
            for (int i = 0; i < Element::NUM_NODES; ++i) {
                file << std::setw(idFieldWidth_) << elem.nodeIds[i];
            }
        }
        file << '\n';
    }
}

void KFileWriter::writeShellSections(std::ostream& file, const Mesh& mesh) {
    std::vector<const Element*> shells, tshells;
    for (const auto& [id, elem] : mesh.elements) {
        if (mesh.variantOf(id)) continue;   // 옵션 변형(COMPOSITE · TSHELL_BETA)은 `writeVariantSections` 가 그 키워드로
        if (elem.type == ElementType::QUAD4) shells.push_back(&elem);
        else if (mesh.thickShellIds.count(id)) tshells.push_back(&elem);
    }
    if (!shells.empty()) {
        file << "*ELEMENT_SHELL" << '\n';
        for (const Element* e : shells) {
            file << std::setw(idFieldWidth_) << e->id << std::setw(idFieldWidth_) << e->partId;
            for (int i = 0; i < 4; ++i) file << std::setw(idFieldWidth_) << e->nodeIds[i];
            file << '\n';
        }
    }
    if (!tshells.empty()) {
        file << "*ELEMENT_TSHELL" << '\n';
        for (const Element* e : tshells) {
            file << std::setw(idFieldWidth_) << e->id << std::setw(idFieldWidth_) << e->partId;
            for (int i = 0; i < Element::NUM_NODES; ++i) file << std::setw(idFieldWidth_) << e->nodeIds[i];
            file << '\n';
        }
    }
}

void KFileWriter::copyShellBlocks(std::ostream& file, std::istream& src) {
    skippedGrid_.clear();
    bool copying = false;
    int skipped = -1;   // 옮기지 않는 변형 블록 안이면 `skippedGrid_` 의 그 자리
    std::string line;
    while (std::getline(src, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (isKeywordLine(line)) {
            const std::string name = gridReaderKeywordName(line);
            if (name == "END") break;   // 리더도 첫 `*END` 에서 멈춘다
            const bool shellFamily = name.rfind("ELEMENT_SHELL", 0) == 0 || name.rfind("ELEMENT_TSHELL", 0) == 0;
            const bool reads = gridReaderReadsKeyword(line);
            // 스칼라 절점(`*NODE_SCALAR` · `_VALUE`)도 줄째 옮긴다 — 리더가 담지 않아 메시에 없고, 예전엔 산출에서 말없이 빠졌다
            //   (2026-12-03 D16 ① 사용자 결정 「그대로 옮긴다」). 새 절점 번호는 부르는 쪽이 그 번호 위로 낸다(`scalarNodeMaxIdFile`)
            // 옵션 변형(`*ELEMENT_TSHELL_BETA` · COMPOSITE …)은 옮기지 않는다 — 메시에서 그 키워드 · 덧카드째 쓴다(`writeVariantSections` · D17)
            copying = (shellFamily && reads && !gridVariantKeyword(line)) || isScalarNodeKeyword("*" + name);
            skipped = -1;
            if ((shellFamily || name.rfind("ELEMENT_SOLID", 0) == 0) && !reads) {
                // 리더가 읽지 않는 격자 변형 — 메시에 없어 산출에도 없다. 무엇이 빠졌는지 부르는 쪽이 알리게 센다
                for (size_t i = 0; i < skippedGrid_.size(); ++i)
                    if (skippedGrid_[i].keyword == name) skipped = static_cast<int>(i);
                if (skipped < 0) {
                    skippedGrid_.push_back({name, 0, 0});
                    skipped = static_cast<int>(skippedGrid_.size()) - 1;
                }
                ++skippedGrid_[skipped].blocks;
            }
        } else if (skipped >= 0 && line.find_first_not_of(" \t") != std::string::npos && line[0] != '$') {
            ++skippedGrid_[skipped].lines;
        }
        if (copying) file << line << "\n";
    }
}

// 옵션 변형 요소를 그 블록 키워드로 — 키워드 · 칸 폭마다 한 블록(번호 차례). 칸 폭이 이 덱의 폭과 다르면 키워드 줄에 폭 접미사(`%` 10 ·
// `+` 20 · `-` 8 — Vol_I 19342-19360)를 달아 그 폭으로 쓴다 — 덧카드 원문(ORTHO 의 실수 칸 · DOF 의 정수 칸 · 층 카드)이 그 폭이다.
//   솔리드 — Card 1(EID PID) + 절점 카드(열 칸씩 — 2차는 전체 절점, 사면체는 N1..N4 + N4 넷) · 두께 셸 — EID PID N1..N8 한 줄 ·
//   셸(COMPOSITE) — EID PID N1..N4 한 줄. 그 뒤 덧카드 원문 그대로(D17 · 2026-12-04)
void KFileWriter::writeVariantSections(std::ostream& file, const Mesh& mesh) {
    if (mesh.elementVariants.empty()) return;
    std::map<std::pair<int, int>, std::vector<int>> groups;   // (키워드 차례, 폭) → 요소 번호
    for (const auto& [id, elem] : mesh.elements)
        if (const auto* v = mesh.variantOf(id)) groups[{v->kw, v->fw}].push_back(id);
    for (auto& [key, ids] : groups) {
        const int fw = key.second;
        if (key.first < 0 || static_cast<size_t>(key.first) >= mesh.variantKeywords.size()) continue;
        std::sort(ids.begin(), ids.end());
        file << mesh.variantKeywords[static_cast<size_t>(key.first)];
        if (fw != idFieldWidth_) file << (fw >= 20 ? " +" : fw == 10 ? " %" : " -");
        file << '\n';
        for (int id : ids) {
            const Element& e = mesh.elements.at(id);
            const auto* v = mesh.variantOf(id);
            if (mesh.thickShellIds.count(id)) {
                file << std::setw(fw) << e.id << std::setw(fw) << e.partId;
                for (int i = 0; i < Element::NUM_NODES; ++i) file << std::setw(fw) << e.nodeIds[i];
                file << '\n';
            } else if (e.type == ElementType::QUAD4) {
                file << std::setw(fw) << e.id << std::setw(fw) << e.partId;
                for (int i = 0; i < 4; ++i) file << std::setw(fw) << e.nodeIds[i];
                file << '\n';
            } else {
                file << std::setw(fw) << e.id << std::setw(fw) << e.partId << '\n';
                std::vector<int> nodes;
                if (const auto* all = mesh.allNodesOf(id)) nodes = *all;
                else if (e.type == ElementType::TET4)
                    nodes = {e.nodeIds[0], e.nodeIds[1], e.nodeIds[2], e.nodeIds[3], e.nodeIds[3], e.nodeIds[3], e.nodeIds[3], e.nodeIds[3]};
                else nodes.assign(e.nodeIds.begin(), e.nodeIds.end());
                for (size_t k = 0; k < nodes.size(); ++k) {
                    file << std::setw(fw) << nodes[k];
                    if (k % 10 == 9 || k + 1 == nodes.size()) file << '\n';
                }
            }
            for (const auto& x : v->extra) file << x << '\n';
        }
    }
}

void KFileWriter::writeEnd(std::ostream& file) {
    file << "*END" << '\n';
}

std::string KFileWriter::formatDouble(double value) const {
    // 실수 칸도 덱 폭을 따른다 — 20칸 덱은 20, 그 밖은 16. 칸을 넘는 값(음수 · 세 자리 지수)은 자릿수를 줄여 칸에 넣는다
    return formatRealField(value, realFieldWidth(idFieldWidth_), precision_);
}

std::string KFileWriter::formatInt(int value, int width) const {
    std::ostringstream oss;
    oss << std::setw(width) << value;
    return oss.str();
}

} // namespace KooRemapper
