#pragma once

#include <map>

#include "core/Mesh.h"
#include <string>
#include <fstream>
#include <vector>
#include <functional>

// Knowledge graph (lat.md):
//   @lat: [[modules/parser]]

namespace KooRemapper {

/**
 * Parser for LS-DYNA keyword (.k) files
 *
 * Supports:
 *   - *NODE
 *   - *ELEMENT_SOLID / *ELEMENT_TSHELL / *ELEMENT_SHELL
 *   - *PART (with material ID mapping)
 *   - *MAT_ELASTIC (001)
 *   - *MAT_PIECEWISE_LINEAR_PLASTICITY (024)
 *   - *MAT_RIGID (020)
 *   - *MAT_VISCOELASTIC (006) - uses gi (long-time shear modulus)
 *   - *END
 */
class KFileReader {
public:
    using ProgressCallback = std::function<void(int percent)>;

    KFileReader();
    ~KFileReader() = default;

    /**
     * Read a k-file and return the mesh
     * @param filename Path to the k-file
     * @return Parsed mesh
     * @throws std::runtime_error on parse errors
     */
    Mesh readFile(const std::string& filename);
    // 메모리에 든 덱 줄을 `readFile` 과 같은 파서로 읽는다(assemble 의 strip 이 남긴 줄 — 2026-12-23). `name` 은 오류 글에 적을 이름이다
    Mesh readLines(const std::vector<std::string>& lines, const std::string& name);

    // 인클루드 닫힘까지 읽는다 — **분석 전용**(info · modelmeta · 그림 셋). 덱을 고쳐 쓰는 op 은 주 덱만 읽는
    // `readFile` 을 쓴다(인클루드 안의 카드를 고쳐 쓸 길이 없다). 닫힘은 정본(`include_closure`)으로 LS-DYNA 가 읽는
    // 차례대로 펼치고, 펼친 줄을 임시 파일에 써 **같은 파서로** 읽는다(파서를 둘로 두지 않는다).
    //   · 인클루드가 없으면 `readFile` 과 똑같다.
    //   · 정수 칸 폭은 주 덱 `*KEYWORD` 가 정한다 — 인클루드 파일 안의 `*KEYWORD` 줄은 뺀다(LS-DYNA 규칙 · 실사용 88장에서
    //     갈린 덱 0). `*INCLUDE +`·`*INCLUDE -` 로 끌어온 파일은 그 폭으로 읽는다(닫힘이 키워드 줄마다 부호를 달아 준다 —
    //     2026-12-23 · 예전엔 펼치지 않고 주 덱만 읽었다).
    // `note` 에는 사람이 읽을 한 줄(무엇을 읽었나 · 왜 주 덱만 읽었나)을, `complete` 에는 닫힘을 다 읽었는지를 돌려준다.
    // `resolveAs` 를 주면 `*INCLUDE` 이름을 그 경로의 폴더에서 푼다 — 줄은 `filename` 에서 읽는다(쓴 덱을 바꿔 넣기 전 임시 파일로 되읽을 때
    // 덱이 놓일 자리 기준으로 · `apply_carryover_plan` 11-08 S6)
    Mesh readFileWithIncludes(const std::string& filename, std::string* note = nullptr, bool* complete = nullptr,
                              const std::string& resolveAs = std::string());

    /**
     * Set progress callback
     */
    void setProgressCallback(ProgressCallback callback) {
        progressCallback_ = callback;
    }

    /**
     * Get last error message
     */
    const std::string& getErrorMessage() const { return errorMessage_; }

    // 마지막으로 읽은 덱이 `*KEYWORD` 로 선언한 정수 칸 폭(8 · 10 · 20). 원본 없이 메시를 다시 쓰는 op(tetremesh · unfold)이 같은 폭으로
    // 쓰려고 본다 — 예전엔 `I10=Y` · `LONG=Y` 덱을 맨 `*KEYWORD` 아래 8칸으로 썼다(2026-11-21)
    int deckFieldWidth() const { return deckFw_; }

    // 메시에 싣는 재질의 키워드인가(맨 앞 `*` 없이) — modelmeta 가 「값을 못 읽었다」 를 싣지 않는 재질에 말하지 않으려고 본다
    static bool isSupportedMaterial(const std::string& keyword);

    /**
     * Get number of lines processed
     */
    int getLinesProcessed() const { return linesProcessed_; }

private:
    Mesh mesh_;
    std::string errorMessage_;
    std::string currentKeyword_;
    // 지금 섹션의 키워드 줄 원문 — 칸 폭 접미사('%','+','-')가 여기에만 남는다.
    // currentKeyword_ 는 extractKeyword 가 접미사를 떼어 버려 폭 판정에 쓸 수 없다.
    std::string currentKeywordLine_;
    int currentLine_;
    int linesProcessed_;
    long fileSize_;
    bool i10_ = false;  // i10=y flag: use 10-char integer fields
    int  deckFw_ = 8;   // *KEYWORD 가 정한 덱 기본 정수 칸 폭(8/10/20) — Vol_I 19305-19360
    bool keywordCardSeen_ = false;   // 첫 `*KEYWORD` 카드를 읽었다 — 그 뒤 카드는 폭을 정하지 않는다(2026-11-22)
    mutable std::string intOverflow_;  // 정수 상한을 넘는 정수의 첫 자리(「N째 줄의 정수 …」) — 있으면 읽기 끝에 거절한다
    bool variableMaterial_ = false;    // 읽은 재질 카드에 `&변수` 나 `<식>` 이 있다 — 다 읽은 뒤 *PARAMETER 의 값으로 한 번 더 읽는다
    void solveVariableMaterials(std::istream& file);
    bool variableMesh_ = false;        // *NODE · *ELEMENT 줄에 `&변수` 나 `<식>` 이 있다 — *PARAMETER 의 값으로 적은 줄을 읽는다(2026-12-28 — 예전엔 그 절점 · 요소를 잃거나 0 으로 읽었다)
    bool meshSolved_ = false;          // 지금 읽는 줄이 그 값으로 적은 줄이다
    std::string includesOf_;           // 읽는 줄의 *INCLUDE 를 풀 주 덱의 경로 — 비면 따라가지 않는다(줄로 받은 덱 · 이미 펼친 덱)
    Mesh openDeck(const std::string& filename, const std::string& includesOf);
    // 지금 섹션의 정수 칸 폭. 키워드 접미사가 덱 기본값을 덮어쓴다(19342-19360).
    int sectionFieldWidth() const;
    int cardFieldWidth() const;   // 10 칸 카드의 칸 폭 — LONG 이면 20
    // PID → 그 파트 요소의 절점 수(고차 정식일 때만 채운다). *PART 의 SECID 를 풀어
    // *SECTION_SOLID 의 ELFORM 23-29 를 본다(Vol_I 228671-228677). 요소 줄만 보고는
    // 카드가 몇 줄인지 알 수 없어서, 요소를 읽기 전에 미리 훑어 둔다.
    std::map<int, int> pidHighOrderNodes_;
    // 2차 솔리드 하나 — 코너를 위상 표 자리에, 전체 절점을 `Mesh::solidAllNodes` 에 담는다(정의의 주석 참조).
    void addSecondOrderSolid(int eid, int pid, const std::vector<int>& all, int count = 0);
    void findCubicTets();   // 섹션이 없는 20 절점 솔리드 파트를 절점의 자리로 육면체와 사면체로 가른다(다 읽은 뒤 한 번)
    // *PART·*SECTION_SOLID(없으면 요소 카드의 꼴)를 훑어 pidHighOrderNodes_ 를 채운다(요소를 읽기 전에 한 번).
    void prescanPartSections(std::istream& file);
    ProgressCallback progressCallback_;
    std::vector<std::pair<int, std::string>> unsupportedMaterials_;  // (MID, keyword)

    // Parse methods
    Mesh readStream(std::istream& file, const std::string& name);
    bool parseFile(std::istream& file);
    bool parseNodeSection(std::istream& file);
    bool parseElementSolidSection(std::istream& file);
    bool parseElementShellSection(std::istream& file);
    // 옵션 변형 블록(`gridVariantKeyword` — `*ELEMENT_SOLID_ORTHO` · `_DOF` · `_H20` … · `*ELEMENT_TSHELL_BETA` · `_COMPOSITE` ·
    // `*ELEMENT_SHELL_COMPOSITE(_LONG)`) — 카드 줄 수는 정본(`elementCardSpan` · COMPOSITE 는 `compositePlyLine`)이 정하고 요소를 메시에,
    // 블록 키워드 · 덧카드 원문을 `Mesh::elementVariants` 에 담는다(2026-12-04 · D17)
    bool parseElementVariantSection(std::istream& file);
    bool parsePartSection(std::istream& file);
    double addElasticMaterial(const std::string& card1);   // 재질 Card 1 의 밀도 · E · PR 을 메시에 — E 를 돌려준다
    bool parseMatElasticSection(std::istream& file);
    bool parseMatPlasticSection(std::istream& file);
    bool parseMatRigidSection(std::istream& file);
    bool moreSetData(std::istream& file);   // 같은 키워드 아래 묶음이 더 있나(엿보기 — 자리를 되돌린다)
    bool parseMatViscoelasticSection(std::istream& file);
    bool parseMatMooneyRivlinSection(std::istream& file);
    bool parseSectionShellSection(std::istream& file);
    void skipToNextKeyword(std::istream& file);
    void skipDataLines(std::istream& file, int count);
    bool isMaterialKeyword(const std::string& keyword) const;

    // Helper methods
    bool isKeywordLine(const std::string& line) const;
    bool isCommentLine(const std::string& line) const;
    std::string extractKeyword(const std::string& line) const;
    std::vector<std::string> tokenize(const std::string& line) const;
    std::vector<std::string> tokenizeFixed(const std::string& line, int fieldWidth = 10) const;
    std::string trim(const std::string& str) const;

    // Fixed-format parsing (LS-DYNA uses fixed column widths)
    double parseDouble(const std::string& str) const;
    int parseInt(const std::string& str) const;
    // 같은 뜻(앞뒤 공백을 빼고 std::stod · std::stoi 와 같은 규칙)을 글자 범위에서 힙 없이 — 절점 · 요소 줄마다 부른다(B16 · 2026-12-04)
    double parseDoubleRange(const char* b, const char* e) const;
    int parseIntRange(const char* b, const char* e) const;
    // `parseInt(s.substr(pos, n))` 과 같다(pos 가 길이를 넘으면 substr 처럼 std::out_of_range) — 칸 글자를 베끼지 않는다
    int parseIntAt(const std::string& s, size_t pos, size_t n) const;

    // Report progress
    void reportProgress(std::streampos currentPos);
};

} // namespace KooRemapper
