// 기준 형상 카드(*INITIAL_FOAM_REFERENCE_GEOMETRY)를 메시와 맞춘다 — 강체로 옮기면 줄도 옮기고, 새 절점은 부모로 보간하고, 못 맞춘 것은 수와 까닭을 말한다
#pragma once

#include "core/Mesh.h"
#include "parser/NewNodeRefs.h"

#include <cstddef>
#include <functional>
#include <set>
#include <string>
#include <unordered_map>
#include <vector>

namespace KooRemapper {
namespace foamref {

// 왜 있나 (2026-12-25). 이 카드는 절점마다 **응력이 없을 때의 자리**를 적는다(NID I8 · X Y Z E16 셋, `_RAMP` 는 NDTRRG 한 줄이 먼저 — Vol_I *INITIAL).
//   LS-DYNA 는 지금 자리와의 차이를 처음 변형으로 본다. 부품 앱이 굽은 회로 기판을 이 카드로 낸다. 메시만 옮기고 줄을 두면 덱은 멀쩡해 보이고
//   그 부품이 없던 응력을 안고 시작한다.
bool isCard(const std::string& kw);   // kw — `cardcut::Block::kw`(대문자 · 폭 접미사 뗌)

struct Row { size_t line = 0; int nid = 0; Vector3D x; int width = 8; };   // width — 그 블록의 정수 칸 폭(8 · 10 · 20)
struct Rows {
    std::vector<Row> rows;
    size_t last = 0;      // 마지막 줄 — 새 줄은 그 뒤에 넣는다
};
Rows rows(const std::vector<std::string>& lines, int deckFw);
std::string rowLine(int nid, const Vector3D& x, int width);

using At = std::function<bool(int, Vector3D&)>;   // 절점의 자리(모르면 false)

// 절점이 모두 줄을 가진 요소들이 이어진 덩어리마다 — 통째로 강체로 움직였으면 줄도 같은 이동 · 회전을 받는다. 변형됐으면 그대로 둔다(`changes` 가 센다).
// 옮긴 줄 수를 돌려준다
size_t moveWithMesh(std::vector<std::string>& lines, int deckFw, const Mesh& mesh, const At& before, const At& after);
// 새 절점의 줄 — 부모가 모두 줄을 가지면 부모의 기준 자리를 새 절점의 가중으로 보간해 마지막 줄 뒤에 넣는다. 더한 줄 수를 돌려준다
size_t addForBorn(std::vector<std::string>& lines, int deckFw, const std::vector<newnoderefs::Born>& born, const std::function<bool(int)>& alive);

// 덱 하나(인클루드까지)의 기준 형상과 절점 자리 — 카드가 없으면 비어 있고 메시를 읽지 않는다
struct Snapshot {
    std::unordered_map<int, Vector3D> ref, pos;
    std::unordered_map<int, bool> elems;   // 요소 → 절점이 모두 줄을 가졌나
    std::set<int> parts, plain;            // 절점이 모두 줄을 가진 요소가 있는 파트 · 그런 요소가 없는 파트
    std::set<std::string> forms;           // 줄이 있는 요소의 꼴 가운데 매뉴얼이 이 카드를 받는다고 적지 않은 것
    bool empty() const { return ref.empty(); }
};
Snapshot read(const std::string& path);
// 고친 덱에서 카드가 메시와 어긋난 것 — 없으면 빈 글. 부르는 쪽이 경고로 찍는다
std::string changes(const std::string& op, const Snapshot& before, const std::string& outPath);
inline std::string check(const std::string& op, const std::string& inPath, const std::string& outPath) { return changes(op, read(inPath), outPath); }

}  // namespace foamref
}  // namespace KooRemapper
