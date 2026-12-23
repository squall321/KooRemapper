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
// ★응집 솔리드(*SECTION_SOLID ELFORM ±19 ~ ±22)의 꼴(2026-12-23 · 사용자 결정 「면 방향으로만 나눈다 — 두께 방향은 한 겹」) — 두께 방향은 칸이 정한다:
//   N1 ~ N4 가 아래 면 · N5 ~ N8 이 위 면이고 짝은 1-5 · 2-6 · 3-7 · 4-8(Vol_I *SECTION_SOLID Remark 7 · 8 · 9), 6 절점은 N1 N2 N3 N3 N5 N6 N7 N7. 좌표도
//   부피도 보지 않는다(두께 0 이 흔하다). 아래 네 칸이 다 다르면 Hex(코너 = 여덟 칸 그대로), 아래와 위가 같은 자리의 이웃한 한 짝만 접혔으면
//   Wedge(코너 0 1 2 = 아래 · 3 4 5 = 위), 그 밖은 Unknown. 위아래 짝이 같은 절점인 칸(균열 끝)은 받는다
Shape layerShape(const std::array<int, 8>& n);
// 꼴의 면마다 코너 번호의 고리(셋이면 삼각 · 넷이면 사각 — 감김은 뜻이 없다). Unknown 이면 빈 것
const std::vector<std::vector<int>>& faces(Form form);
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
// 응집 솔리드의 자식 ratio² 개 — 격자점은 아래 면과 위 면에만 있고(두께 방향 모서리를 나누지 않는다) 자식마다 아래에서 위까지 한 겹이다. Hex · Wedge 만
Pattern layerPattern(Form form, int ratio);
// 삼각형을 ratio² 칸으로 — 칸마다 세 꼭짓점의 정수 무게중심 좌표(합 ratio). 칸의 변은 부모의 변과 나란하다(뒤집힌 칸은 부호만 반대)
std::vector<std::array<std::array<int, 3>, 3>> triangleCells(int ratio);

}  // namespace refineforms
}  // namespace KooRemapper
