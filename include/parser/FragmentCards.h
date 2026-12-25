// 부품 앱이 낸 조각 덱을 닫힌 카드 목록으로 읽어 번호 · 단위 · 자리를 바꿔 다시 쓴다 — place_fragment 가 쓴다
#pragma once
// 왜 있나 (2026-12-24). 부품 앱은 조각을 `*INCLUDE_TRANSFORM` 으로 끼우라고 하는데 그 카드를 펴는 도구가 없다(이 도구의 닫힘 읽기도 따라가지
//   않는다). 조각을 한 덱 안에 적으려면 번호 · 자리 · 단위를 카드마다 알아야 한다 — 한 칸이라도 뜻을 모르면 그럴듯하게 틀린 덱이 나간다.
//
// 규칙
//   · **닫힌 목록이다.** 뜻을 아는 카드만 받고 나머지는 이름을 대고 거절한다. 칸의 뜻은 카드마다 글 한 줄(아래 Schema)로 적는다.
//   · 번호는 **종류째** 민다 — 겹친 번호만 바꾸면 앱이 정한 번호 차례가 섞인다.
//   · 바꾸지 않은 줄은 **글자 그대로** 나간다(주석은 뺀다).
//   · 가리킨 번호는 모두 조각 안에 있어야 한다. 없으면 덱의 다른 것을 가리키게 된다.
//   · 초기 응력은 전역 성분이다(Vol_I *INITIAL_STRESS_SOLID · _SHELL 「GLOBAL Cartesian」) — 돌리면 텐서도 돌린다.

#include <algorithm>
#include <array>
#include <map>
#include <set>
#include <string>
#include <unordered_set>
#include <vector>

namespace KooRemapper {
namespace fragment {

// 번호의 종류. 새 번호로 밀 때 세트는 종류를 가리지 않고 한 통으로 센다(IdAllocator 의 Ns::Set 과 같은 규약) · 곡선 · 표 · 함수는 번호를 나눈다(Vol_I 17-98)
// 물려받는 번호는 세트의 종류(p 파트 · n 절점 · s 세그먼트 · e 셸 · h 솔리드 — cardids 의 갈래와 같다)마다 따로다. 앱이 *SET_NODE 1 과 *SET_SEGMENT 1 을 함께 쓴다
enum Cat { kNode, kElem, kPart, kSection, kMaterial, kThermal, kHourglass, kSet, kCurve, kContact, kCats };
const char* catKey(int cat);     // JSON 이름(node · element …)
const char* catLabel(int cat);   // 사람이 읽는 말

// 조각을 어디에 어떻게 놓나 — x' = R · (L · x) + at
struct Placement {
    std::array<double, 9> R{{1, 0, 0, 0, 1, 0, 0, 0, 1}};
    bool turn = false;
    std::array<double, 3> at{{0, 0, 0}};
    bool convert = false;                 // 단위를 바꾼다 — M · L · T 는 조각의 단위 하나가 덱의 단위로 얼마인가
    double M = 1, L = 1, T = 1;
    std::array<int, kCats> shift{};       // 종류마다 더할 값(0 이면 그대로)
    std::map<std::pair<int, char>, std::map<int, int>> keep;   // 전에 넣은 조각에서 물려받는 번호((종류 · 세트의 종류) → 조각의 번호 → 덱의 번호) — shift 보다 먼저 본다
    long long id(int cat, int v, char kind = 0) const {        // kind 는 세트일 때만
        const auto k = keep.find({cat, cat == kSet ? kind : '\0'});
        if (k != keep.end()) if (const auto it = k->second.find(v); it != k->second.end()) return it->second;
        return static_cast<long long>(v) + shift[static_cast<size_t>(cat)];
    }
};

// 조각에 담을 수 없는 키워드(대문자)면 까닭, 담을 수 있으면 빈 글
std::string refusal(const std::string& kw);

class Fragment {
public:
    struct File { std::string name; std::vector<std::string> lines; };
    // 덱 줄을 읽는다(파일마다 첫 *END 앞까지). 여러 파일이면 한 조각으로 읽는다 — 기판 앱은 휜 모양을 다른 파일로 낸다
    // (*INITIAL_FOAM_REFERENCE_GEOMETRY). 받지 못하는 카드 · 칸이 있으면 false 와 까닭
    bool read(const std::vector<File>& files, std::string& why);
    // 그 종류로 정의한 번호
    const std::unordered_set<int>& defined(int cat) const { return defs_[static_cast<size_t>(cat)]; }
    const std::set<std::pair<char, int>>& sets() const { return sets_; }    // 정의한 세트의 (종류 · 번호)
    bool layered(bool thick) const { return thick ? layeredThick_ : layered_; }   // *PART_COMPOSITE(얇은 셸 · _TSHELL)가 있다
    bool curvesFixed() const { return std::any_of(blocks_.begin(), blocks_.end(), [](const Block& b) { return !b.noCurveShift.empty(); }); }   // 곡선 번호를 바꿀 수 없는 카드가 있다
    const std::vector<std::string>& notes() const { return notes_; }        // 부르는 쪽이 콘솔에 낼 말
    // 칸 뜻을 모르는 재질 — 자리의 글과 그 카드의 정수 칸들. 덱의 곡선과 같은 번호면 덱의 곡선에 걸릴 수 있다(부르는 쪽이 말한다)
    struct Loose { std::string where; std::vector<int> ints; };
    const std::vector<Loose>& loose() const { return loose_; }
    // 자리 · 번호 · 단위를 바꾼 줄(덱의 정수 칸 폭 deckFw). 못 하면 false 와 까닭
    bool place(const Placement& p, int deckFw, std::vector<std::string>& out, std::string& why) const;

    struct Schema;   // 줄 하나의 칸 뜻(FragmentCards.cpp)

private:
    static constexpr size_t kBlank = static_cast<size_t>(-1);
    struct Row { size_t line; const Schema* schema; };                      // line == kBlank 는 매뉴얼이 요구하는데 덱에 없던 빈 카드
    struct Block {
        size_t kwLine = 0;
        std::string kw;
        int fw = 8;
        std::vector<Row> rows;
        std::string noTurn, noMove, noUnits, noCurveShift;                  // 비어 있지 않으면 그 일을 못 하는 까닭
    };
    struct Reader;
    std::vector<std::string> lines_;
    std::vector<Block> blocks_;
    std::array<std::unordered_set<int>, kCats> defs_;
    std::set<std::pair<char, int>> sets_;
    std::vector<std::string> notes_;
    std::vector<Loose> loose_;
    std::vector<std::pair<size_t, std::string>> files_;                     // (lines_ 에서 시작하는 줄 · 이름)
    bool layered_ = false, layeredThick_ = false;
    std::string at(size_t line) const;                                      // 「파일 line N」
};

// 실수를 칸 폭에 맞춰 쓴다 — 유효 숫자 digits 자리에서 들어갈 때까지 줄인다(다섯 자리도 안 들어가면 빈 글)
std::string fitReal(double v, int width, int digits);

}  // namespace fragment
}  // namespace KooRemapper
