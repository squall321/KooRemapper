// refine 이 쪼갤 솔리드의 꼴 가르기와 쐐기 · 피라미드 · 사면체의 자식 격자(덱을 모르는 순수 함수)
#pragma once

#include "assembly/CarryoverRebind.h"

#include <array>
#include <utility>
#include <vector>

namespace KooRemapper {
namespace refineforms {

// 왜 이 단위가 있나 (2026-12-22 · 사용자 결정 「쐐기 1:2 · 1:3, 사면체 1:3, 피라미드를 제대로 나누는 법을 새로 짓는다」).
//
//   refine 은 쐐기(ratio 2 · 3)와 사면체 1:3 을 말 없이 건너뛰었고(이웃 육면체만 쪼개져 매달린 절점), 피라미드는 육면체로 쪼개 겹친 절점을 만들었다.
//   여기는 격자만 정한다 — 격자점마다 부모 코너의 가중 · 자식마다 격자점의 차례. 절점 번호 · 나눠 쓰기 · 카드는 `ModelAssembler::applyRefine` 이 한다.
//   설계는 docs/02-design/features/refine-split-1222.design.md.
using rebind::Form;

// 8칸 절점 번호의 꼴. 육면체 여섯 면의 고리에서 이어진 같은 절점을 걷어 **닫힌 다면체**가 되는지로 가른다 — 삼각 넷이면 사면체 · 삼각 넷 + 사각 하나면
//   피라미드 · 삼각 둘 + 사각 셋이면 쐐기(매뉴얼 표준 사면체 `1 2 3 4 4 4 4 4` 는 약속으로 안다 · `rebind::formOf` 와 달리 `1 2 3 3 4 4 4 4` 같은 다른 접힘도 안다). 여덟이 다 다르면 육면체 · 그 밖
//   (고유 일곱 · 납작하거나 꼬인 꼴)은 Unknown
struct Shape {
    Form form = Form::Unknown;
    // 고유 코너의 절점 번호 — 부피가 양수인 차례다. 사면체 0 1 2 3(0 1 2 의 오른손 법선이 3 쪽) · 피라미드 밑면 0 1 2 3(법선이 꼭대기 쪽) + 꼭대기 4 ·
    //   쐐기 삼각 0 1 2(법선이 맞은편 쪽) + 짝 3 4 5 · 육면체는 여덟 칸 그대로
    std::vector<int> corner;
    std::array<int, 8> slot{};   // 카드의 칸마다 코너 번호 — 같은 꼴의 자식을 부모의 접힘 꼴 그대로 쓴다
};
Shape classify(const std::array<int, 8>& n);
// 솔리드 카드 여덟 칸의 모서리(절점 번호 짝 — 작은 번호 앞) — 접혀 없어진 모서리는 뺀다. Unknown 은 육면체 열두 모서리에서 길이가 있는 것
std::vector<std::pair<int, int>> cornerEdges(const std::array<int, 8>& n);

// 격자점 하나 — 부모 코너와 가중(0 이 아닌 것만 · 합 1). 코너 수가 그 점이 선 자리다 — 하나면 코너 · 둘이면 모서리 · 셋이면 삼각 면 · 넷이면 사각 면
//   (고리 차례 — 가중은 쌍선형) · 다섯 이상이면 몸 안. 면 위의 점은 그 면의 코너만으로 정해져 이웃 요소가 같은 점을 얻는다
using Point = std::vector<std::pair<int, double>>;
struct Child {
    Form form = Form::Unknown;
    std::vector<int> pts;        // 격자점 번호 — Shape::corner 와 같은 차례
};
struct Pattern {
    std::vector<Point> points;   // 코너 · 모서리 · 면 · 몸 안 차례
    std::vector<Child> children;
};
// ratio 는 2 · 3. 쐐기 → 쐐기 ratio³ · 사면체 → 사면체 ratio³ · 피라미드 → 피라미드 6 + 사면체 4(1:2) · 피라미드 19 + 사면체 16(1:3).
//   사면체 안의 팔면체는 (01 가운데 …) 대각선 03 – 12 로 넷으로 나눈다. 육면체 · Unknown 이면 빈 것
Pattern pattern(Form form, int ratio);

}  // namespace refineforms
}  // namespace KooRemapper
