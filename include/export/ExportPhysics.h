// 솔버 내보내기 — 덱의 곡선 · 재질 · 셸 단면 · 모래시계 카드를 대상과 무관한 값(LS-DYNA 의 뜻 그대로)으로 읽는다. Abaqus · ANSYS 의 쓰는 쪽이 제 카드로 바꾼다
#pragma once

#include "export/ExportLedger.h"
#include "export/ExportMaterials.h"
#include "export/ExportModel.h"

#include <array>
#include <functional>
#include <map>
#include <set>
#include <string>
#include <utility>
#include <vector>

namespace KooRemapper {
namespace solver_export {

using Points = std::vector<std::pair<double, double>>;

struct Note { int block = -1; Cls cls = Cls::Approx; std::string why; };   // 대장에 적을 말 하나

// *DEFINE_CURVE 하나 — 배율과 어긋남을 먹인 점(가로축 오름차순)
struct Curve {
    int id = 0, block = -1;
    Points p;
    std::string bad;                                               // 쓸 수 없는 까닭
    std::vector<Note> notes;                                       // 쓰면 대장에 적을 말
    bool relaxes = false;                                          // SIDR 2 — 동적 이완에도 쓴다
    double starts = 0;                                             // 양수면 그 시각의 0.999 배까지 0 이다(OFFA — Vol_I 130884)
};

// 재질 하나의 거동. ro · e · nu 는 작은 변형률의 탄성이다(점탄성은 순간 탄성 · 고무는 이완 항을 뺀 몫)
struct Law {
    enum class Kind : uint8_t { Elastic, Rigid, Plastic, Rubber, Visco, Crack, Foam };
    struct Rate { double rate = 0; Points p; };                    // 변형률 속도 하나의 (소성 변형률, 진응력) — 0 에서 시작하고 끝을 늘렸다
    struct Term { double g = 0, beta = 0; };                       // 이완 항 하나 — 전단 탄성 계수 · 감쇠 상수(1/시간)
    Kind kind = Kind::Elastic;
    int block = -1;
    double ro = 0, e = 0, nu = 0;
    double g() const { return e / (2 * (1 + nu)); }
    // 소성(024 · 003)
    std::vector<Rate> yield;                                       // 속도 오름차순
    bool logRate = false;                                          // 속도 사이를 로그로 보간한다
    double iso = 1;                                                // 003 의 BETA — 1 등방 · 0 이동
    double cowperC = 0, cowperP = 0;                               // 1 + (속도/C)^(1/P)
    bool viscoplastic = false;                                     // VP = 1 — 속도가 소성 변형률 속도다
    Points rateFactor;                                             // LCSR — (속도, 배율)
    double fail = 0;                                               // 소성 변형률이 이 값이면 요소를 지운다(0 = 없다)
    // 고무(027 · 077 · 181)
    double bulk = 0;                                               // 0 = 비압축(PR 0.5)
    std::array<double, 6> c{{0, 0, 0, 0, 0, 0}};                   // C10 C01 C20 C11 C02 C30
    Points ogden;                                                  // (MU, ALPHA) — W = Σ MU/ALPHA (…)
    std::array<double, 3> d{{0, 0, 0}};                            // D1 ~ D3 — Σ (J-1)^2i / Di
    Points test;                                                   // 단축 시험의 (공칭 변형률, 공칭 응력) — 상수 대신 곡선을 준 고무
    std::string fit;                                               // 그 곡선에 맞출 식(Abaqus 의 *HYPERELASTIC 옵션) — 빈 글자면 곡선 그대로(MARLOW)
    // 폼(057 · 181 의 0 < PR < 0.49) — test 가 시험 곡선이다. 057 은 압축 쪽만 있고(음수로 적는다) 인장은 E 의 직선이다
    bool lowDensity = false;                                       // 057
    double cutoff = 0;                                             // 인장을 끊는 응력(TC, 0 = 없다)
    bool tear = false;                                             // FAIL 1 — 끊은 뒤 인장 응력이 0 이 된다
    // 이완(006 · 076 — ro · e · nu 가 순간 탄성 · 고무는 그 위에 얹은 몫)
    std::vector<Term> prony;
    // 강체(020)
    std::array<bool, 6> fixed{{false, false, false, false, false, false}};   // 전역 x y z · 회전 x y z
    bool atPoint = false;                                          // 구속이 질량 중심이 아니라 point 에 걸린다(|CMO| = 2)
    std::array<double, 3> point{{0, 0, 0}};
    // 균열(017)
    double crack = 0;                                              // 균열 응력(FS)
    std::set<int> curves;                                          // 이 거동이 쓴 곡선 · 표의 블록
    std::vector<Note> notes;                                       // 어느 대상에도 자리가 없는 칸 · 곡선을 다듬은 말
};

struct ShellCard {
    double shrf = 1, marea = 0, nloc = 0, tshear = 0;
    int points = 2;                       // 두께 방향 적분점 수(층 파트는 층마다)
    bool lobatto = false;                 // *CONTROL_SHELL INTGRD = 1(점 3 ~ 10)
    bool shear = true;                    // SHRF 를 읽었는가 — 읽지 못했으면 가로 전단을 적지 않고 대상의 규칙에 맡긴다
    std::string unread;                   // 읽지 못한 칸이 있다는 말
    std::vector<std::string> lost;        // 옮길 자리가 없는 칸
};

// 시험 곡선으로 준 고무(027 · 077 · 181) · 폼(057 · 181)을 대신할 작은 변형의 탄성(사용자 결정 2026-12-23) — as 의 ro · e · pr · noElastic · how 와 그 셈이 쓴 곡선 · 표의 블록
struct SmallStrain { Material as; std::set<int> curves; };

struct Hourglass { int block = -1, ihq = 0; double qm = 0, q1 = 0, q2 = 0; };

struct Physics {
    std::map<int, Curve> curves;          // LCID → 곡선(두 번 정의하면 앞의 것)
    std::map<int, std::string> again;     // 앞에서 이미 정의한 번호의 곡선 · 표 블록 → 그 말(앞의 것을 쓴다)
    std::map<int, std::string> formulas;  // LCID → 점으로 적지 않은 곡선 · 함수의 키워드(*DEFINE_CURVE_FUNCTION · _SMOOTH · *DEFINE_FUNCTION …)
    std::string noCurve(int lcid) const;  // curves 에 없는 번호의 까닭 — 다른 꼴로 정의했거나 덱에 없다(덱 결함)
    std::map<int, Law> laws;              // MID → 거동
    std::map<int, std::string> unread;    // MID → 이 판이 아는 재질인데 이 카드는 옮길 수 없는 까닭
    std::map<int, SmallStrain> small;     // MID → 그 고무 · 폼을 대신할 탄성(거동을 읽지 못한 카드도)
    std::map<int, ShellCard> shells;      // SECID → *SECTION_SHELL · *SECTION_TSHELL
    std::map<int, ShellCard> composites;  // PID → *PART_COMPOSITE
    std::map<int, Hourglass> hourglass;   // HGID
    Hourglass hourglassDefault;           // *CONTROL_HOURGLASS(block = -1 이면 없다)
    std::vector<Note> notes;              // 재질 밖의 카드에 적을 말
    bool implicit = false;                // *CONTROL_IMPLICIT_GENERAL IMFLAG ≠ 0
};
Physics readPhysics(const Model& m);

// 대상 하나가 재질마다 어떻게 냈나. cannot 은 거동을 읽었어도 그 대상에 자리가 없는 까닭(빈 글자 = 있다)
struct Materials {
    std::map<int, const Law*> written;            // MID → 제 카드로 쓴 거동
    std::map<int, Law> elastic;                   // MID → 대신 넣은 탄성(사용자 결정 2026-12-22 · 23)
    std::map<int, const SmallStrain*> small;      // 쓰지 못한 MID → 카드 대신 이 값을 쓴다
    std::map<int, std::string> why;               // 쓰지 못한 MID → 까닭
    MaterialPlan plan;
    std::set<int> bare;                           // 재질 카드가 덱에 없어 재질 없이 낸 파트
    const Law* of(int mid) const;                 // 쓴 거동(대신 넣은 탄성도) — 없으면 nullptr
    const Material& substitute(const Model& m, int mid) const;   // 대신할 탄성의 값
};
// small 은 시험 곡선으로 준 고무 · 폼을 받지 못하는 대상이 Physics::small 로 대신하는가
Materials chooseMaterials(const Model& m, const Physics& ph, const std::function<std::string(const Law&)>& cannot, bool small = false);
// 재질 · 곡선 · 상태식 · 파트 카드의 판정을 적는다. targetNotes 는 쓰는 쪽이 재질마다 낸 말이고 otherCurves 는 재질 밖의 카드(하중 · 구속)가 옮겨 쓴 곡선 블록이다
void ledgerMaterials(Ledger& led, const Model& m, const Physics& ph, const Materials& k, const std::vector<Note>& targetNotes, const std::set<int>& otherCurves);
std::string materialsJson(const Model& m, const Materials& k);   // [{"mid": 1, "card": "*MAT_ELASTIC", "as": "elastic"} …]

// 셸 하나의 두께 하나 — 절점마다 다르면 평균(even 이 거짓). 두께를 모르면 0
double meanThickness(const Model& m, uint32_t elem, bool& even);

// 재질 하나의 카드 글 — 이름(또는 번호)을 받아 줄을 돌려주고 근사 · 못 옮김을 notes 에 적는다. size 는 균열 재질을 쓰는 가장 짧은 요소 변이다
std::vector<std::string> abaqusMaterial(const Law& k, const std::string& name, double size, bool implicit, std::vector<Note>& notes);   // AbaqusMaterial.cpp
std::string abaqusCannot(const Law& k, bool implicit);
std::vector<std::string> ansysMaterial(const Law& k, int number, std::vector<Note>& notes);                               // AnsysMaterial.cpp
std::string ansysCannot(const Law& k);
void ansysProperty(std::vector<std::string>& out, const char* label, int number, double v);                               // 상수 하나 — CDWRITE 의 꼴(MPTEMP · MPDATA). Mechanical 은 MP 줄의 재질을 가져오지 않는다

}  // namespace solver_export
}  // namespace KooRemapper
