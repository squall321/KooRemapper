// pressmap 의 셈 — 두께 방향 절점 줄을 세우고, 줄마다 자리 높이를 재고, 층이 나눠 지는 압력을 풀어 절점의 새 자리를 정한다
#pragma once

#include "core/Mesh.h"
#include "parser/Prestress.h"

#include <map>
#include <set>
#include <string>
#include <vector>

namespace KooRemapper {
namespace pressmap {

// 두께 방향 압축 법칙 — 탄성계수 하나(직선) 또는 압축률 → 압력 곡선(꺾은선). 곡선은 (0, 0) 에서 시작해 두 칸 모두 늘기만 한다
struct Law {
    double modulus = 0;
    std::vector<double> strain, pressure;
    std::string file, sha;
    double strainAt(double p) const;
    double pressureAt(double e) const;
    double endPressure() const { return strain.empty() ? modulus : pressure.back(); }   // 직선은 압축률 1
};

struct Layer {
    int pid = 0;
    bool thin = false;       // 두께가 그대로인 층
    Law law;
    std::string partUid;     // 부품 앱의 번호(이력에 그대로 남긴다)
    std::string method;      // stress · refgeom(thin 은 빈 글)
    double freeThickness = 0;   // drawn: installed 일 때(thin 은 0 — 그려진 두께)
    bool shell = false;         // 셸 파트(thin 만)
};

struct Seat {
    std::string name;
    std::set<int> below, above;
    std::vector<size_t> order;   // 층의 차례(layers 의 색인) — 아래 → 위. 비면 푼 뒤 채워진다
    bool orderGiven = false, hasNormal = false;
    Vector3D normal;
};

struct Limits { double maxPressure = 5.0, minThicknessRatio = 0.3, minJacobian = 0.3; };

// setinstall 의 columns.csv 를 덱의 파트로 옮긴 것
struct Column {
    Vector3D p, n;
    struct Row { std::set<int> pids; std::string part; double lo = 0, hi = 0; };
    std::vector<Row> rows;   // 아래 → 위
};

struct ShellInfo { double half = 0, offset = 0; };   // 두께의 반 · 중간면이 절점면에서 요소 법선 쪽으로 비켜난 거리

struct Problem {
    const Mesh* mesh = nullptr;
    std::vector<Layer> layers;
    std::vector<Seat> seats;
    std::map<int, ShellInfo> shells;    // 셸 파트의 두께
    bool installed = false, fromColumns = false;
    double extraGap = 0, blend = 0;
    Limits limits;
    std::vector<Column> columns;
    double columnGrid = 0;
};

enum class State { Uncovered, Gap, Pressed, Blended };

// 절점 줄 하나 — 한 층의 아래 절점부터 위 절점까지. 거리는 모두 base 에서 dir 을 따라 잰다
struct Station {
    size_t layer = 0;
    int seat = -1;
    std::vector<int> nodes;          // 아래 → 위(방향을 정한 뒤)
    std::vector<double> at;          // 절점마다의 거리
    Vector3D base, dir, normal;      // normal — 겉면의 법선(아래 → 위)
    double lo = 0, hi = 0;           // 그려진 층의 두 면
    State state = State::Uncovered;
    double height = 0, press = 0, pressure = 0, strain = 0, freeT = 0, newT = 0;   // 두께 · 높이는 면에 수직으로 잰 값
    double newLo = 0, newHi = 0;     // 옮긴 뒤의 두 면
    double cosine = 1;               // |normal · dir|
};

struct Refusal { std::string code, message; size_t count = 0; int exit = 4; };

struct Stats { size_t n = 0; double lo = 0, mid = 0, hi = 0; };   // 최소 · 중앙 · 최대
Stats statsOf(std::vector<double> v);

struct SeatResult {
    size_t pressed = 0, gap = 0, uncovered = 0;
    std::string orderFrom;                 // given · deck · setinstall
    Stats height, press, pressure;
    size_t compared = 0;                   // 덱에서 잰 자리 높이와 설치 정보를 견준 줄
    Stats difference;                      // |덱 − 설치 정보|
};

struct Result {
    std::vector<Station> stations;
    std::map<int, Vector3D> moved;         // 산출 메시(free 면 누른 메시, installed 면 자유 메시)에서 자리가 바뀐 절점
    std::vector<SeatResult> seats;
    std::vector<Refusal> refusals;         // 비었으면 됐다
    std::vector<std::string> warnings;
    double residualOverlap = 0;            // 옮긴 뒤 다시 잰 최대 겹침
    size_t residualCount = 0;
    double minJacobian = 1;                // 옮긴 요소 가운데 가장 작은 스케일드 야코비안
    int minJacobianElement = 0;
    std::map<int, size_t> unlisted;        // 자리 안에 있지만 적지 않은 파트 → 걸린 줄 수
};

Result solve(Problem& pr);

double scaledJacobian(const Mesh& mesh, const Element& e, const std::map<int, Vector3D>& moved);
// 요소의 면마다 서로 다른 절점(바깥에서 보아 반시계) — 셋이 안 되는 면은 뺀다
std::vector<std::vector<int>> facesOf(const Element& e);
// 그 면의 넓이 벡터(바깥쪽)
Vector3D faceArea(const std::vector<Vector3D>& p);

}  // namespace pressmap
}  // namespace KooRemapper
