// 사면체 산출이 패치를 그대로 채우는지 재는 공용 검사 — TetGen 산출 가르기 · 패치마다 검증이 같이 쓴다
#pragma once

#include "remesh/RemeshTask.h"

#include <array>
#include <cstddef>
#include <string>

// Knowledge graph (lat.md):
//   @lat: [[modules/remesh]]

namespace KooRemapper {
namespace remesh {

// 면 = 절점 번호 셋의 모임(작은 것부터). 회귀 시험의 `stats`(tools/regress/test_tetremesh_localimprove.py)와 같은 뜻이다 —
// 「셋 넘게 쓰인 면」 은 이 열쇠를 사면체 셋 이상이 쓰는 것, 「겉면」 은 꼭 한 번 쓰인 것
using TriKey = std::array<int, 3>;
TriKey triKey(int a, int b, int c);
struct TriKeyHash {
    std::size_t operator()(const TriKey& k) const noexcept;
};

// TET4 의 면 f(꼭짓점 f 의 맞은편) — PatchExtractor · LocalImprove 와 같은 표. 부피가 양인 사면체에서 감김의 법선이 바깥을 본다
extern const int TET_LOCAL_FACE[4][3];

// -----------------------------------------------------------------------------
// ★백엔드 산출에서 **패치 쪽** 사면체만 남긴다(2026-12-05 · δ8b · 사용자 결정 「고친다」).
//
//   TetGen 은 겉면 삼각형만 받아 그 삼각형들이 두른 곳을 **모두** 채운다 — 패치가 덮지 않은 곳까지. 패치가 다른 파트(개재물)나 패치에
//   안 든 요소를 감싸면 그 자리에도 새 사면체가 생겨 밖의 요소와 겹쳤다(실측 — Kuhn 6³ 가운데 2×2×2 칸이 다른 파트인 덱에서 rc 0 ·
//   부피 216 → 224 · 셋 넘게 쓰인 면 84, 안쪽만 흔든 Kuhn 6³ 의 face 고리에서 216 → 216.704 · 15).
//
//   가르는 법 — 산출 사면체를 「겉면 삼각형이 아닌 면을 나눠 쓰는 이웃」 끼리 영역으로 묶고, 영역이 닿은 겉면 삼각형마다 그 삼각형의
//   **원래 감김**(패치 사면체가 준 절점 차례 — 바깥을 본다)으로 영역이 어느 쪽인지 표를 받는다. 「패치 쪽」 표만 받은 영역은 남기고
//   「건너편」 표만 받은 영역은 버린다. 한 영역이 두 가지 표를 받거나(겉면이 스스로 엇갈린 엉킨 패치) 남는 것이 없으면(뒤집힌 사면체뿐인
//   패치) 가를 수 없다 — `ok == false` 로 돌려주고 `result` 는 손대지 않는다(부른 쪽이 그 패치를 실패로 다룬다).
//   버린 사면체만 쓰던 새 절점은 같이 뗀다(입력 절점은 제자리 — 번호가 바뀌지 않는다).
// -----------------------------------------------------------------------------
struct SideFilter {
    bool ok = false;
    int regions = 0;        // 겉면 삼각형으로 갈린 영역 수
    int droppedTets = 0;    // 겉면 건너편이라 버린 사면체
    int droppedNodes = 0;   // 버린 사면체만 쓰던 새 절점
    std::string why;        // ok == false 의 까닭
};
SideFilter keepPatchSide(const RemeshTask& task, RemeshResult& result);

// -----------------------------------------------------------------------------
// ★패치마다 검증(2026-12-05 · δ8b) — 백엔드가 「됐다」 고 낸 산출을 메시에 끼우기 전에 잰다.
//   ① 부호 부피 합이 패치와 같다(상대 1e-7 · 기준 크기는 패치의 Σ|V| — 부호 합이 0 에 가까운 엉킨 패치에서도 서게)
//   ② 산출 안에서 셋 넘게 쓰인 면이 없다
//   ③ 산출의 겉면(한 번 쓰인 면)이 패치 겉면과 같다
//   ④ 새로 지은 안쪽 면이 패치 밖 솔리드의 면과 같지 않다(`RemeshTask::outsideFaces` — 엉킨 덱에서 TetGen 이 그런 면을 지었다)
// -----------------------------------------------------------------------------
struct PatchCheck {
    bool ok = true;
    double volBefore = 0.0;   // 패치 사면체의 부호 부피 합
    double volAfter = 0.0;    // 산출의 부호 부피 합
    double volScale = 0.0;    // 패치의 Σ|V|
    bool volumeOk = true;
    int overFaces = 0;        // ②
    int skinAdded = 0;        // ③ 산출 겉면에만 있는 면
    int skinMissing = 0;      // ③ 패치 겉면에만 있는 면
    int outsideShared = 0;    // ④
    std::string describe() const;
};
PatchCheck checkPatchResult(const RemeshTask& task, const RemeshResult& result);

}  // namespace remesh
}  // namespace KooRemapper
