// 이월 적용의 자리 셈 — geometric 재결속(가장 가까운 절점 · 겉면 투영 · 요소 안 거리 · 격자 색인)과 follow 이웃 관문의 모서리 사면체 몫(덱을 모르는 순수 함수)
#pragma once

#include "core/Vector3D.h"

#include <array>
#include <cstdint>
#include <functional>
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
//   계약 §2 의 `min_ratio` 다 — StepForge `core/carryover_build.py` check_elements 의 셈에서 갈라진 점은 아래 정본(elementMinRatio) 머리에 적었다.
//   덱 · 카드를 고치는 일은 `CarryoverApply.cpp` 가 하고, 여기는 자리만 잰다(단위 시험이 따로 묶는다).

// 면 하나(삼각 · 사각) — 꼭짓점 차례가 법선의 방향이다(오른손).
struct Face {
    int n = 0;                       // 3 · 4
    std::array<Vector3D, 4> p{};
    double half = 0;                 // 셸 두께의 절반 — 면 사이 거리에서 뺀다(솔리드의 면 · 두께를 안 보는 자리는 0)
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
//   검사가 따로 없다)
constexpr double kCornerNoise = 1e-9;
// 덱 반올림 몫(사용자 결정 12-20 RB-Q1 = VA-Q1 「덱 반올림을 넣음」) — 길이 잣대 tol = max(kCornerNoise × L, kDeckRound × (|X|max + L))(L 은 그 요소 꼭짓점
//   사이 가장 긴 앞 거리 · |X|max 는 그 요소 좌표 절댓값의 최댓값). 16 칸 덱의 유효 숫자 열(먼 자리 300 의 반올림 1.5e-7)과 8 자리 덱(5e-8)을 덮는다 —
//   1e-9 L³ 잣대는 원점에서만 섰다(자리 300 에서 기운 납작 육면체 12 가운데 10 이 거절 · 강체 셸 79° 이상이 거절)
constexpr double kDeckRound = 1e-7;
double deckTolerance(double L, double absMax);

// 몫 셈의 돌림(사용자 결정 12-19 VA 물음 6 — RB follow · VA 후보 둘 다) — 「처음부터 모서리가 다 잡음인(부피 0 — 납작한) 요소는 셈 밖에서 빼고
//   보고에 그 수만 싣는다 — 꼴을 모르는 요소만 거절한다.」
//   Measured — 쟀다(ratio 를 채운다). Flat — 처음부터 납작(솔리드는 가장 큰 |앞 모서리 부피| ≤ L² × tol · 셸은 가장 큰 |앞 c_k| ≤ L × tol — tol 은
//   deckTolerance · 두께 0 CZM · 세 점 한 줄 셸 · 기운 평면에 누운 납작 층) — 거절하지 않고 수만 센다. FlatInverted — 처음부터 납작한 솔리드가 뒤에 크게
//   뒤집혔다(어느 뒤 모서리 부피가 음수이고 그 크기가 납작 잣대 L² × tol 을 넘는다 — 사용자 결정 12-20 RB-Q2) — 거절한다(follow 는 quality_neighbour 의
//   뒤집힌 것 · deck_variants 는 새로 뒤집힌 솔리드와 같은 줄 · min_ratio 에는 넣지 않는다). Unchecked — 셈 밖(꼴을 모름 · 절점 없음 · 앞뒤 꼴이 다름) —
//   거절한다(검토 Q1)
enum class Ratio { Measured, Flat, FlatInverted, Unchecked };

// 앞 · 뒤 솔리드(같은 꼴)의 가장 작아진 몫 — 처음부터 납작하면 Flat(뒤에 크게 뒤집혔으면 FlatInverted), 아니면 잡음 모서리(kCornerNoise)를 건너 Measured.
//   꼴 · 코너 수가 안 맞으면 Unchecked
Ratio solidRatio(const Solid& before, const Solid& after, double& minRatio);
// 셸(고유 꼭짓점 셋 · 넷 — 고리 차례) — 처음부터 납작하면 Flat. 강체(뒤 꼭짓점 사이 거리가 모두 앞과 tol 안으로 같고 넓이 법선 크기 차가 L × tol 안 —
//   tol 은 앞 · 뒤 좌표로 잰 deckTolerance · 넓이 조건은 사용자 결정 12-20 RB-F1 「넓이도 같아야 강체」)이고 앞뒤 넓이 법선(사각은 두 대각선 외적
//   (c2 − c0) × (c3 − c1) · 삼각은 두 변 외적)의 내적 > 0 이면 몫 1(VA 검토 결정 Q-b 「강체 셸 몫 1 은
//   법선이 같은 쪽일 때만」 — 꼭짓점 외적 셈은 강체로 돌린 셸에도 cos θ 를 낸다). 그 밖은 꼭짓점마다 이웃 두 변의 외적(c_k = (p_{k+1} − p_k) × (p_{k−1} − p_k))을
//   뒤 · 앞으로 재어 (뒤 · 앞) ÷ (앞 · 앞) 의 가장 작은 값(검토 Q2 — 나비넥타이는 두 꼭짓점이 음수 · 잡음 꼭짓점은 건넌다). 꼭짓점 수가 다르면 Unchecked
Ratio shellRatio(const std::vector<Vector3D>& before, const std::vector<Vector3D>& after, double& ratio);

// ★min_ratio 의 정본 — 요소 하나의 가장 작아진 몫(follow 이웃 관문 · deck_variants 후보 관문이 이 함수 하나를 부른다 — 사용자 결정 12-19 물음 2 · 통합
//   12-19 에 VA 사본을 걷었다). 셸(QUAD4 — 삼각 포함)은 shellRatio(고유 꼭짓점 고리) · 솔리드는 formOf(8칸 절점 번호 — 쐐기 열두 꼴은 정규 꼴로 다시 놓는다)로
//   가른 꼴의 solidRatio. 돌림은 Ratio — 부르는 쪽은 Unchecked(꼴 모름 · 절점 없음 · 앞뒤 꼴 다름) · FlatInverted 를 거절하고(검토 Q1 · RB-Q2),
//   Flat(처음부터 납작)은 거절하지 않고 수만 센다(VA 물음 6).
//   StepForge `core/carryover_build.py` check_elements 와 다른 점 — 쐐기 열두 꼴 · 셸 꼭짓점 넷(그쪽은 앞 셋 법선 하나) · 강체 셸 몫 1 · 잡음 모서리(그쪽은
//   앞 부피가 정확히 0 인 모서리만 건넌다) · 처음부터 납작 · 덱 반올림 잣대 · 납작한 요소의 큰 뒤집힘 · 셈 밖 거절(그쪽은 꼴을 모르는 요소를 센다).
//   자리 수준 입구 — 요소 하나(앞뒤 같은 절점 번호)와 절점 번호 → 앞 · 뒤 자리 조회 둘(VA 는 뒤 메시 없이 posAfter 로 잰다). 조회가 false 면 Unchecked
using PosLookup = std::function<bool(int, Vector3D&)>;
Ratio elementMinRatio(const Element& e, const PosLookup& posBefore, const PosLookup& posAfter, double& ratio);
// 메시 판 — 위 입구를 감싼다(앞뒤 요소의 종류 · 절점 번호가 다르면 Unchecked)
Ratio elementMinRatio(const Mesh& before, const Element& eb, const Mesh& after, const Element& ea, double& ratio);

// 2차 요소의 중간절점(사용자 결정 12-19 D10 「코너가 움직였는데 중간절점이 모서리의 1/4 ~ 3/4 밖에 남으면 그 후보를 거절하고 까닭을 말한다.」 · 12-20 RB-Q3 —
//   follow 이웃도 같은 문장) — 10 절점 사면체(N5 ~ N10) · 20 절점 육면체(N9 ~ N20 — convert hex20 과 같은 차례) · 8 절점 사각 셸(N5 ~ N8 · 두꺼운 셸이
//   아닌 것)에서 코너가 움직인(moved) 모서리의 중간절점이 뒤 자리 모서리의 1/4 ~ 3/4 밖이면 true · t 에 그 모서리 위 자리(0 ~ 1). 2차 요소가 아니거나 다
//   안이면 false. 중간절점 차례는 정본(topo::midEdgesOf)이고 그 표에 없는 2차 꼴은 건넌다
bool midNodeOutside(const Mesh& before, const Element& e, const PosLookup& posAfter, const std::function<bool(int)>& moved, double& t);
// 코너가 움직인 10 절점 사면체의 중간절점이 매뉴얼 차례가 아니면 true(앞 자리로 가린다 · midorder::tet10Kind) — 위 셈이 엉뚱한 모서리를 보므로 두 관문이
//   먼저 거절한다(사용자 결정 12-22 (라)). 좌표로 못 가리는 요소는 매뉴얼 차례로 본다
bool midOrderWrong(const Mesh& before, const Element& e, const std::function<bool(int)>& moved);
// 그 문턱 — 뒤집힘(몫 ≤ 0)에 더해 몫이 이 아래인 요소가 하나라도 있으면 그 줄 · 후보를 거절한다(min_ratio 는 보고에 싣는다)
constexpr double kMinRatioFloor = 0.2;

// 면과 면 사이 가장 가까운 거리(사각은 삼각 둘 · 서로 꿰뚫으면 0) — 새 파트의 겉면이 상대에 닿는지 잰다(DF-RL3 (e) · 2026-12-22).
//   셸 면은 두께의 절반(`Face::half`)을 빼고 잰다 — 그러고도 겹치면 0(사용자 결정 12-22)
double distance(const Face& a, const Face& b);
// 면 묶음의 상자 나무 — 면 하나에서 이 묶음까지 가장 가까운 거리. best 보다 먼 가지는 보지 않는다(best 는 이미 아는 위 한계 · 넘으면 best 를 돌려준다)
class FaceTree {
public:
    explicit FaceTree(std::vector<Face> faces);
    bool empty() const { return faces_.empty(); }
    const std::vector<Face>& faces() const { return faces_; }
    double distance(const Face& q, double best) const;
    // 다른 면 묶음까지 — 어느 쪽이 비면 best
    double distance(const std::vector<Face>& a, double best) const;

private:
    struct Box { Vector3D lo, hi; int left = -1, right = -1; size_t from = 0, to = 0; double half = 0; };   // left < 0 이면 잎(faces_[from, to)) · half 는 그 안의 최대
    std::vector<Face> faces_;
    std::vector<Box> boxes_;
    int build(size_t from, size_t to);
};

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
