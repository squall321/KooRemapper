// 매핑 · 거울이 형상을 비춘 솔리드의 면(세그먼트) 절점 차례를 뒤집어 압력 방향을 지킨다 — map 이 산출을 쓸 때 부른다
#pragma once
// 왜 있나 (2026-12-22 · 사용자 결정 「면 차례도 같이 뒤집는다」). 세그먼트의 법선은 N1 ~ N4 의 차례가 정한다(양의 압력은 −법선으로 —
// Vol_I 그림 33-12). 형상을 비추면(홀수 축 거울 · 매핑이 요소를 뒤집어 놓은 곳) 같은 차례의 법선이 요소의 안쪽으로 돌아, 그 면에 건 압력이 반대로
// 작용했다. 요소의 감김은 `winding::flip` 이 고치고 면은 여기서 고친다.
//   · 뒤집을지는 **형상**으로 정한다 — 면의 절점을 모두 가진 솔리드의 부호 있는 부피를 같은 절점 차례로 원래 평판과 산출에서 재, 부호가
//     갈리면 뒤집는다. 입력 · 출력 거울을 같이 준 것(둘 다 비쳐 제자리)과 `--force-positive` 가 감김만 고친 요소는 그대로 둔다
//   · 그런 솔리드가 없는 면(셸 · 다른 파일의 요소 · 요소 여럿에 걸친 면)은 그 절점을 쓰는 솔리드가 모두 비쳤을 때만 뒤집는다
//   · 세트로 거는 하중(`*LOAD_SEGMENT_SET` …)은 세트가 뒤집히므로 손대지 않는다

#include <string>
#include <unordered_map>
#include <vector>

#include "core/Mesh.h"

namespace KooRemapper {

struct SegmentFlip {
    std::string refusal;    // 따라 뒤집을 수 없는 까닭(비었으면 쓴다) — 산출을 쓰지 않는다
    std::string reversed;   // 뒤집은 묶음 번호와 면 수 한 줄(없으면 빈 글)
    std::string warning;    // 비친 매핑에서 뒤집을지 정하지 못해 그대로 둔 면(없으면 빈 글)
};

// lines — 평판 덱의 줄(첫 `*END` 앞) · flat — 매핑에 준 평판(입력 거울을 이미 먹었으면 inputMirrored) · mapped — 산출 메시.
// 새 줄은 newLine(줄 번호 → 줄)에 담는다
SegmentFlip flipSegments(const std::string& deckPath, const std::vector<std::string>& lines, const Mesh& flat, const Mesh& mapped,
                         bool inputMirrored, std::unordered_map<size_t, std::string>& newLine);

}  // namespace KooRemapper
