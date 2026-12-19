// 이월 적용의 자리 셈 — geometric 재결속(가장 가까운 절점 · 겉면 투영 · 요소 안 거리 · 격자 색인)과 follow 이웃 관문의 모서리 사면체 몫(덱을 모르는 순수 함수)
#pragma once

#include "core/Vector3D.h"

#include <array>
#include <cstdint>
#include <unordered_map>
#include <utility>
#include <vector>

namespace KooRemapper {
class Mesh;
class Element;
namespace rebind {

// 왜 이 단위가 있나 (2026-12-19 · DF-RL2).
//
//   이월 적용(`apply_carryover_plan`)은 바꿔 넣는 PID 를 절점 · 세그먼트 · 요소로 가리키는 카드를 거절했다(11-07 결정 — 기본값으로 남는다).
//   옵트인 `rebind: geometric` 은 그 참조를 **자리로** 새 조각에 다시 잇는다(사용자 결정 12-12 묻는 것 2 — 절점은 새 변 길이 p50 × 1.0 안의 가장
//   가까운 새 절점 · 세그먼트 · 요소는 겉면 투영 · 중심 거리가 max(0.05 mm, 새 변 p50 × 0.1) 안(법선 45° 안) · 세트는 영역 덮기).
//   `shared_nodes: follow` 는 나눠 쓴 절점을 움직이는 쪽으로 옮기고 이웃 요소에 관문을 건다(결정 7) — 그 몫(뒤 ÷ 앞의 가장 작아진 값)은
//   계약 §2 의 `min_ratio` 이고 StepForge `core/carryover_build.py` check_elements 와 같은 셈이다(같은 낱말은 같은 뜻 — 12-15 결정의 원칙).
//   덱 · 카드를 고치는 일은 `CarryoverApply.cpp` 가 하고, 여기는 자리만 잰다(단위 시험이 따로 묶는다).

// 면 하나(삼각 · 사각) — 꼭짓점 차례가 법선의 방향이다(오른손).
struct Face {
    int n = 0;                       // 3 · 4
    std::array<Vector3D, 4> p{};
};
Vector3D centroid(const Face& f);
Vector3D normal(const Face& f);      // 단위 — 넓이가 0 이면 0 벡터(사각은 두 대각선의 외적)
double distance(const Vector3D& q, const Face& f);                      // 면(사각은 삼각 둘)까지 가장 가까운 거리
double distanceToSegment(const Vector3D& q, const Vector3D& a, const Vector3D& b);

// 솔리드 요소의 꼴 — 8칸 절점 번호(LS-DYNA 축퇴 꼴)로 가른다 — 육면체 여덟 절점이 다 다름 · 사면체 n4 = n5 = … = n8(앞 넷 다름) · 피라미드
//   고유 다섯이고 n5 = … = n8 · 쐐기 고유 여섯 — 리더(`detectAndNormalizePenta6`)가 PENTA6 로 아는 열두 꼴(한 면의 맞선 두 모서리가 접힌 꼴 —
//   정규 꼴 n3 = n4 · n7 = n8 과 매뉴얼 표준 `N1 N2 N3 N4 N5 N5 N6 N6` 포함) 전부(사용자 결정 12-19 검토 Q1). ★쐐기는 `n` 을 정규 꼴
//   (n3 = n4 · n7 = n8 — 앞 삼각의 오른손 법선이 뒤 삼각 쪽)로 **제자리에서 다시 놓는다**(그래서 `n` 은 비-const 다 — cornerSlots · faceSlots 는
//   다시 놓은 `n` 에 쓴다). 접은 면 고리가 닫힌 다면체(모서리마다 면 둘)이고 삼각 둘 · 사각 셋일 때만이다(StepForge `_general_form` 과 같은 판정).
//   그 밖의 축퇴 꼴은 Unknown(지어내지 않는다 — 부르는 쪽이 「못 잰 요소」 로 센다)
enum class Form { Unknown, Tet, Pyramid, Wedge, Hex };
Form formOf(std::array<long long, 8>& n);
// 그 꼴의 고유 꼭짓점 자리(8칸 안) — 사면체 0 1 2 3 · 피라미드 0 1 2 3 4 · 쐐기 0 1 2 4 5 6 · 육면체 0 … 7
const std::vector<int>& cornerSlots(Form f);

// 그 꼴의 면 · 모서리(고유 꼭짓점 자리 차례) — 면은 바깥 감김(육면체는 `topo::facesOf(HEX8)` · 사면체 · 쐐기는 같은 표를 고유 차례로 옮긴 것 ·
// 피라미드는 밑(육면체 k- 와 같은 감김) + 옆 넷). 조각의 자유면 · 변 길이 p50 을 절점 번호로 셀 때 쓴다
const std::vector<std::vector<int>>& faceSlots(Form f);
const std::vector<std::pair<int, int>>& edgeSlots(Form f);

struct Solid {
    Form form = Form::Unknown;
    std::vector<Vector3D> c;         // 고유 꼭짓점(cornerSlots 차례)
};
Vector3D centroid(const Solid& s);
std::vector<Face> faces(const Solid& s);                    // 바깥 감김(우리 위상 정본 `topo::facesOf` 와 같은 꼴)
double distance(const Vector3D& q, const Solid& s);         // 안이면 0 · 밖이면 겉면까지(사면체로 쪼개 안을 본다)

// 모서리 사면체 부피(꼭짓점, 이웃 셋) — StepForge `_CORNERS` 와 같은 차례 · 같은 셈(dot(pi − pc, (pj − pc) × (pk − pc))).
// 옮기기 전 · 뒤 두 값의 몫(뒤 ÷ 앞)이 `min_ratio` 의 재료다
std::vector<double> cornerVolumes(const Solid& s);
// 잡음 모서리의 문턱(사용자 결정 12-19) — 앞 모서리 부피가 그 요소의 가장 큰 |앞 모서리 부피| 의 이 배 안이면 몫 셈에서 건넌다(강체 이동 · 변형
//   모두 — 겹친 꼭짓점의 −2.78e-17 같은 부피는 평행 이동만으로 부호가 바뀐다). 진짜 뒤집힘은 다른 모서리가 잡는다(follow 이웃 관문에는 야코비안
//   검사가 따로 없다 — 다 건넌 요소는 못 잰 요소로 거절한다)
constexpr double kCornerNoise = 1e-9;
// 앞 · 뒤 솔리드(같은 꼴)의 가장 작아진 몫 — 잡음 모서리(kCornerNoise)는 건넌다. 잴 모서리가 없으면(다 건넜으면) false
bool solidRatio(const Solid& before, const Solid& after, double& minRatio);
// 셸(고유 꼭짓점 셋 · 넷 — 고리 차례) — 꼭짓점마다 이웃 두 변의 외적(c_k = (p_{k+1} − p_k) × (p_{k−1} − p_k))을 뒤 · 앞으로 재어 (뒤 · 앞) ÷ (앞 · 앞)
//   의 가장 작은 값(사용자 결정 12-19 검토 Q2 — 나비넥타이(자기 교차)는 두 꼭짓점이 음수다. 앞 셋 법선 하나만 보던 StepForge check_elements 와 갈린다).
//   잡음 규칙은 솔리드와 같다 — |앞 c_k| 가 그 요소의 가장 큰 |앞 c_j| 의 kCornerNoise 배 안이면 그 꼭짓점을 건너고, 다 건너면 false
bool shellRatio(const std::vector<Vector3D>& before, const std::vector<Vector3D>& after, double& ratio);

// ★min_ratio 의 정본 — 메시 요소 하나의 가장 작아진 몫(앞 메시의 요소 → 뒤 메시의 같은 요소). 셸(QUAD4 — 삼각 포함)은 shellRatio(고유
//   꼭짓점 고리) · 솔리드는 formOf(8칸 절점 번호 — 쐐기 열두 꼴은 정규 꼴로 다시 놓는다)로 가른 꼴의 solidRatio. 꼴을 모르거나 절점이 없거나
//   잡음 모서리만 있으면 false — 부르는 쪽은 그 요소를 「못 잰 요소」(unchecked)로 세고 **거절한다**(사용자 결정 12-19 검토 Q1 — 셈 밖은 못 본
//   것이다). StepForge check_elements 와 다른 점 — 잡음 모서리(kCornerNoise) · 쐐기 열두 꼴 · 셸 꼭짓점 넷.
//   follow 이웃 관문(이 갈래)과 deck_variants 후보 관문(VA 갈래)이 같은 셈 · 같은 문턱을 쓴다(사용자 결정 12-19 물음 2 — 합칠 때 이 자리로 모은다)
bool elementMinRatio(const Mesh& before, const Element& eb, const Mesh& after, const Element& ea, double& ratio);
// 그 문턱 — 뒤집힘(몫 ≤ 0)에 더해 몫이 이 아래인 요소가 하나라도 있으면 그 줄 · 후보를 거절한다(min_ratio 는 보고에 싣는다)
constexpr double kMinRatioFloor = 0.2;

// 격자 색인 — 상자(최소 · 최대)를 칸에 넣고, 점 둘레 반지름 r 안에 걸칠 수 있는 상자 번호를 한 번씩 준다(거리는 부르는 쪽이 잰다).
class BoxGrid {
public:
    void build(const std::vector<std::pair<Vector3D, Vector3D>>& boxes, double cell);
    std::vector<int> near(const Vector3D& q, double r) const;
    bool empty() const { return count_ == 0; }

private:
    double cell_ = 1.0;
    int count_ = 0;
    std::unordered_map<int64_t, std::vector<int>> cells_;
    int64_t key(long long i, long long j, long long k) const;
    long long index(double v) const;
};

}  // namespace rebind
}  // namespace KooRemapper
