// 솔버 내보내기의 키워드 대장 — 덱의 카드 블록마다 「그대로 · 근사 · 못 옮김 · 뜻 없음」 을 정확히 한 번 정하고 까닭을 모은다
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace KooRemapper {
namespace solver_export {

// 나쁜 차례 — 한 블록에 여러 판정이 모이면 큰 쪽이 이긴다
enum class Cls : uint8_t { Ignored = 0, Exact = 1, Approx = 2, Dropped = 3 };

// 규칙 한 줄 — 키워드(대문자 · 칸 폭 접미사 뗌) → 분류 · 까닭 · 출처. 대상마다 제 표(src/export/rules/<대상>.inc)를 갖고, 대상이 말하지 않은 것은
// 공용 표(rules/common.inc)가 말한다. key 끝이 '*' 이면 머리 맞춤(`*MAT_*`)이다. 가장 긴 규칙이 이기고, 길이가 같으면 대상의 것이 이긴다.
//   Exact · Approx 는 「쓰는 쪽이 옮긴다」 는 약속이다 — 쓰는 쪽이 `Ledger::wrote` 로 옮긴 수를 적지 않으면 대장이 Dropped 로 바꾼다(말없이 빠지는
//   길을 막는다). 아무 규칙에도 안 맞는 키워드는 Dropped 다(`Entry::inTable` 이 거짓)
struct Rule {
    const char* key;
    Cls cls;
    const char* why;      // 사람이 읽는 한 문장(Exact 면 비워도 된다)
    const char* source;   // 근거 — 설명서 줄 · 문서 자리 · 「확인 안 함」
};
struct RuleTable {
    const Rule* rows = nullptr;
    size_t size = 0;
};
const RuleTable& commonRules();

// 덱의 키워드 블록 하나
struct Block {
    std::string keyword;    // 대문자 · 칸 폭 접미사 뗌(_TITLE 은 남는다)
    size_t begin = 0;       // Deck::lines 의 키워드 줄
    size_t end = 0;         // 다음 키워드 줄(또는 끝) — *INCLUDE 처럼 펼쳐 없어진 카드는 begin == end
    std::string file;       // 그 카드가 적힌 파일
    int line = 0;           // 그 파일의 줄(1-기반)
    size_t items = 0;       // 이 블록이 정의하는 것의 수(절점 · 요소 · 파트 …) — 0 이면 세지 않는다(블록째 하나로 본다)
    bool empty = false;     // 데이터 줄이 없다(주석 · 빈 줄뿐) — 옮길 것이 없다
};

// 블록 하나에 붙이는 판정
struct Mark {
    int block = -1;
    Cls cls = Cls::Approx;
    std::string why;
    bool mesh = false;      // 메시를 가운데 모델에서 다시 적는 대상에만 맞는 말이다 — 덱의 카드를 그대로 남기는 대상(Target::keepsCards)은 제 규칙이 말한다
    bool value = false;     // 메시가 아니라 거기 딸린 값(구속 · 재질축 · 두께 …)의 말이다 — 메시만 담는 대상(Target::meshOnly)에는 뜻이 없다
    bool text = false;      // 덱의 글 자체에 대한 말이다(암호문이 끼어 있다) — 덱의 카드를 그대로 남기는 대상에도 맞다
};

class Ledger {
public:
    struct Entry {
        Cls cls = Cls::Dropped;
        bool inTable = false;               // 규칙이 말한 키워드인가
        const Rule* rule = nullptr;
        size_t items = 0, wrote = 0;        // 블록이 정의한 수 · 옮긴 수
        size_t left = 0;                    // 옮기지 않았고 그 까닭을 말한 수(leave)
        std::vector<std::string> why;       // 중복 없음 · 붙은 차례
    };

    Ledger(const std::vector<Block>& blocks, const RuleTable& target, const std::vector<Mark>& marks);

    void mark(int block, Cls cls, const std::string& why);        // 나빠지기만 한다. Ignored 로 정한 블록에도 붙는다(그때는 준 분류가 되고 뜻이 없다던 까닭은 거둔다)
    void wrote(int block, size_t n = 1);                          // 이 블록의 것을 n 개 옮겼다
    void leave(int block, Cls cls, const std::string& why, size_t n = 1);   // 이 블록의 것 n 개를 옮기지 않았고 까닭은 why 다 — close 가 모자란다고 다시 말하지 않는다
    void drop(int block, const std::string& why);                 // 규칙이 옮긴다고 한 카드를 이 덱에서는 뺀다 — 규칙의 까닭을 지우고 이 까닭만 남긴다
    void unused(int block, const std::string& why);               // 뜻 없음으로 둔 카드의 까닭이 이 덱에서는 다르다 — 규칙의 까닭을 이 까닭으로 바꾼다(다른 판정이 붙은 블록은 그대로다)
    void close();                                                 // 다 정했다 — 약속만 하고 옮기지 않은 블록을 Dropped 로 바꾼다(한 번 부른다)

    const std::vector<Entry>& entries() const { return entries_; }   // 블록 차례
    const std::vector<Block>& blocks() const { return blocks_; }
    size_t count(Cls c) const;                                    // 블록 수
    size_t outsideTable() const;                                  // 규칙이 없던 블록 수
    bool lossless() const { return count(Cls::Approx) == 0 && count(Cls::Dropped) == 0; }

private:
    const std::vector<Block>& blocks_;
    std::vector<Entry> entries_;
};

const char* clsName(Cls c);   // exact · approx · dropped · ignored — 보고 · 파일 머리에 나가는 낱말은 여기 한 곳

}  // namespace solver_export
}  // namespace KooRemapper
