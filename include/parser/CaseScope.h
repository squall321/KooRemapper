// 카드가 어느 케이스(*CASE)에서 읽히나 — 서로 다른 케이스에서만 읽히는 두 정의를 겹침으로 세지 않으려고 본다
#pragma once

#include <cstddef>
#include <map>
#include <set>
#include <string>
#include <utility>
#include <vector>

namespace KooRemapper {

// 왜 이 단위가 있나(2026-12-26). `*CASE_BEGIN_1` 과 `*CASE_BEGIN_2` 안에 같은 번호의 파트를 하나씩 적은 덱은 케이스마다 한 벌만 읽힌다. 그것을 「같은 번호를 두 번
// 정의했다」 고 했다(`info --strict` rc 1 · modelmeta 의 `duplicate_parts`). 규칙은 Vol_I 7-1 ~ 7-4 그대로다.
//   · `*CASE_BEGIN_n` 과 `*CASE_END_n` 사이의 키워드는 부분 케이스 n 의 것이다. 부분 케이스는 겹치거나 걸칠 수 있다
//   · 키워드 줄 끝에 `CID = n` 을 달아도 같다. `*CASE` 가 없는 덱에서는 오류라 보지 않는다(Remark 2)
//   · 부분 케이스에 들지 않은 키워드는 모든 케이스에서 읽힌다
//   · `*CASE` 카드가 케이스마다 읽을 부분 케이스를 고른다. `*CASE` 가 없으면 부분 케이스 하나하나가 케이스다(Remark 1)
class CaseScope {
public:
    // joined — 합친 줄에서 인클루드 파일의 첫 줄 → 그 파일을 끌어온 `*INCLUDE` 카드의 줄(0-기반). 인클루드를 제자리에 펼친 줄이면 비운다
    explicit CaseScope(const std::vector<std::string>& lines, const std::map<size_t, size_t>& joined = {});

    // 두 줄의 카드가 함께 읽히는 케이스가 있나. 케이스가 없는 덱은 늘 참이다
    bool together(size_t a, size_t b) const;
    // at(정의한 줄들)의 k 번째와 함께 읽히는 첫 앞 정의의 차례 — 없으면 k
    size_t firstTogether(const std::vector<size_t>& at, size_t k) const;

private:
    size_t scopeAt(size_t line) const;

    std::vector<std::pair<size_t, size_t>> from_;   // (키워드 줄, 그 줄부터의 범위)
    std::vector<std::set<int>> subcases_;           // 범위 → 든 부분 케이스(비면 모든 케이스)
    std::vector<std::vector<bool>> read_;           // 범위 → 케이스마다 읽히나
};

}  // namespace KooRemapper
