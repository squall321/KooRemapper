// 국부 좌표계 · 방향 벡터 · 스프링 방향 · 상자 · 점용접 연결의 정의와 그 번호를 적은 카드 칸을 덱 줄을 흘려 읽으며 모은다
#pragma once
// 왜 있나 (2026-12-28). extract-parts 가 재질(AOPT 음수) · 스프링(VID) · 셸(MCID)이 가리키는 정의를 버리고도 「미정의 참조 0」 이라 했고 `info --strict` 도 이
//   번호들을 몰랐다. 두 자리가 같은 읽기를 쓴다. 큰 덱을 담지 않도록 줄 하나씩 받고, 볼 것이 있는 블록만 잠깐 모은다.
//
// 갈래 — c 좌표계(*DEFINE_COORDINATE_NODES · _SYSTEM · _VECTOR) · v 벡터(*DEFINE_VECTOR · _NODES) · o 스프링 방향(*DEFINE_SD_ORIENTATION) ·
//   b 상자(*DEFINE_BOX · _LOCAL) · w 점용접 연결(*DEFINE_CONNECTION_PROPERTIES · _ADD). 번호는 갈래마다 따로다.
//   b · w 는 extract-parts 가 싣는 카드가 가리키는 칸만 안다(하중 · 접촉 · 강체벽의 상자 칸은 읽지 않는다)

#include "parser/ElementCardLayout.h"

#include <cstddef>
#include <functional>
#include <set>
#include <string>
#include <utility>
#include <vector>

namespace KooRemapper {
namespace axisrefs {

const char* label(char kind);
bool defines(const std::string& kw);   // 위 정의의 키워드인가(대문자 · 칸폭 접미사를 뗀 이름)

struct Ref {
    char kind = 0;
    int id = 0;
    size_t line = 0;      // 0-기반 — 넣은 줄의 차례
    std::string kw;
    bool sure = true;     // false — 재질의 음수 칸(AOPT 자리를 모르는 재질). 좌표계일 수도 곡선일 수도 있다
    int upto = 0;         // 번호 범위(id ~ upto)를 적은 칸이면 그 끝 — *DATABASE_ALE_MAT 의 상자. 빠진 번호가 있어도 되므로 sure 는 false
};
struct Def {
    char kind = 0;
    int id = 0;
    size_t first = 0, last = 0;                  // 이 정의의 줄(제목째) — 넣은 줄의 차례
    int base = 0;                                // 이 정의가 다시 가리키는 좌표계(CIDL · CID)
    std::vector<std::pair<size_t, int>> cells;   // 절점 번호 칸 — 줄 · 칸 차례
    std::vector<int> nodes;                      // 그 번호(cells 와 같은 차례)
    std::vector<std::pair<size_t, int>> mats;    // *DEFINE_CONNECTION_PROPERTIES_ADD 의 재질 묶음(두 줄씩) — 첫 줄 · MID(못 읽으면 0)
};

// 줄을 차례대로 넣고 finish 를 부른다. values — `&변수` 칸을 값으로 적은 줄을 돌려준다(없으면 그런 칸은 보지 않는다)
class Scan {
public:
    using Values = std::function<std::vector<std::string>(const std::vector<std::string>&)>;
    explicit Scan(int deckFw, Values values = nullptr) : deckFw_(deckFw), values_(std::move(values)) {}
    void add(const std::string& line);
    void finish() { flush(); }
    std::vector<Ref> refs;                       // 갈래 · 번호 · 확실한가마다 처음 한 자리
    std::vector<Def> defs;
    std::vector<std::string> unreadIds;          // 값을 정하지 못한 정의의 번호 칸(`&변수`)
    std::vector<Ref> undefined() const;          // 확실한 가리킴 가운데 정의가 없는 것 — 번호를 못 읽은 정의가 있는 갈래는 단정하지 않는다

private:
    void flush();
    void say(char kind, int id, size_t line, bool sure);
    int number(const std::vector<std::string>& f, size_t k) const;
    int deckFw_;
    Values values_;
    size_t n_ = 0;                               // 다음 줄의 차례
    std::string kw_;
    std::vector<std::string> block_;             // 모으는 블록(키워드 줄부터) · 비었으면 모으지 않는다
    size_t blockAt_ = 0;
    // 요소 카드 — 번호 칸이 든 줄만 읽고 지나간다
    char elemKind_ = 0;                          // 0 이면 그런 칸이 없는 블록
    ElementKeywordInfo shell_;                   // 셸이면 카드의 줄 수를 Card 1 에서 센다
    int cardLines_ = 0, at_ = 0, row_ = 0, fw_ = 0, w_ = 0;
    std::vector<size_t> cells_;
    std::set<std::pair<std::pair<char, int>, bool>> seen_;
    std::set<char> unread_;                      // 번호를 값으로 정하지 못한 정의(`&변수`)가 있는 갈래
};

}  // namespace axisrefs
}  // namespace KooRemapper
