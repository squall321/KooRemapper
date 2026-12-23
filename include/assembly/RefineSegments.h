// refine 이 쪼갠 요소의 면을 절점으로 적은 줄(세그먼트)을 자식 면의 줄로 바꾼다 — 면 줄은 noderefs 의 정본에서, 새 절점은 부르는 쪽이 찾아 준다
#pragma once

#include "core/Mesh.h"
#include "parser/NewNodeRefs.h"

#include <array>
#include <functional>
#include <map>
#include <set>
#include <string>
#include <utility>
#include <vector>

namespace KooRemapper {
namespace refinesegs {

// 왜 이 단위가 있나 (2026-12-23 · 사용자 결정 「면도 같이 나눈다 — 면 하나를 자식 면 4개나 9개 줄로 바꿉니다. 묶음은 번호를 그대로 두고 줄만 바꾸고,
//   *LOAD_SEGMENT는 같은 압력으로 줄을 늘립니다. 바꾼 면 수를 한 줄로 말합니다」).
//
//   refine 은 요소만 쪼개고 *SET_SEGMENT · *LOAD_SEGMENT … 의 면은 부모의 꼭짓점 그대로 두었다 — 압력이 새 절점에 걸리지 않고, 접촉 면은 쪼갠
//   메시보다 성겼다. 자식 면은 절점 차례(법선 · N1 → N2 방향)와 나머지 칸(A1 ~ A4 · LCID · SF · AT …)을 부모에게서 그대로 받는다.
//   설계는 docs/02-design/features/refine-split-1222.design.md §10.

// 쪼갠 부모 요소 — layer 는 응집 솔리드(두께 방향 모서리가 나뉘지 않았다)
struct Cut { int eid = 0; int ratio = 2; bool layer = false; };

// 쪼갤 때 지은 절점 찾기 — 없으면 0
struct NewNodes {
    std::function<int(int a, int b, int k, int n)> edge;                             // a 에서 b 로 k/n
    std::function<int(const std::array<int, 4>& ring, int i, int j, int n)> quad;    // 사각 면 안의 (i/n, j/n) — ring[0] → ring[1] 이 i
    std::function<int(int a, int b, int c)> tri;                                     // 삼각 면의 무게중심(1:3)
};

// 한 줄 묶음의 고침 — 줄 번호는 고치기 전의 것
struct Edit {
    std::map<size_t, std::string> replace;                     // 줄 → 새 글(첫 자식)
    std::map<size_t, std::vector<std::string>> insertAfter;    // 그 줄 뒤에 넣을 줄(나머지 자식)
};

// 끝에 말할 것 — 파트마다 부르므로 쌓아 두었다가 한 번만 낸다
struct Report {
    std::vector<std::pair<std::string, std::pair<size_t, size_t>>> done;   // 「*SET_SEGMENT 3」 → 부모 줄 · 자식 줄(나온 차례)
    std::set<int> sets;                                                    // 나눈 *SET_SEGMENT 의 SID
    std::map<std::string, std::set<size_t>> left;                          // 인클루드 파일 → 그대로 둔 줄
    std::set<std::vector<int>> kept;                                       // 나누지 못한 면(적힌 절점) — 주 덱 · 덧붙인 블록
    std::string keptFirst;
    std::set<std::string> byNumber, unread;
    std::vector<std::string> messages() const;
};

// sources 의 면 가운데 cuts 의 면을 나눈다. 고칠 수 있는 묶음(editable)은 돌려준 Edit(sources 와 같은 차례)대로 부르는 쪽이 고치고, 인클루드는 세기만
//   한다. deckFw — 주 덱의 칸 폭(덧붙인 블록은 표준 폭으로 지어 쓰기가 넓힌다)
std::vector<Edit> split(const std::vector<newnoderefs::Source>& sources, int deckFw, const Mesh& mesh, const std::vector<Cut>& cuts,
                        const NewNodes& nodes, Report& report);

}  // namespace refinesegs
}  // namespace KooRemapper
