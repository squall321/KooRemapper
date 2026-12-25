// 번호 범위로 적은 세트(*SET_…_GENERATE) — 새 번호가 뜻하지 않게 들어가는지, 지운 번호가 들어 있는지 견준다(place_fragment · 2026-12-25)
#pragma once

#include <array>
#include <cstddef>
#include <string>
#include <vector>

namespace KooRemapper {
namespace rangesets {

struct RangeSet {
    enum class Of { Part, Node, Solid, Shell, TShell, Beam, Other };
    Of of = Of::Other;
    std::string kw;                           // 대문자 · 접미사 뗌
    int sid = 0;
    size_t kwLine = 0, line = 0;              // 키워드 줄 · 첫 범위 줄(0 부터)
    std::vector<std::array<int, 3>> spans;    // 처음 · 끝 · 걸음(_INCREMENT 가 아니면 1)
    bool has(int v) const {
        for (const auto& s : spans) if (v >= s[0] && v <= s[1] && (v - s[0]) % s[2] == 0) return true;
        return false;
    }
};
std::vector<RangeSet> find(const std::vector<std::string>& lines, int deckFw);

}  // namespace rangesets
}  // namespace KooRemapper
