// 솔버 내보내기 — 덱의 구속 · 강제 운동 · 초기 속도 · 하중 · 강체 · 묶음 · 접촉 · 해석 설정 카드를 대상과 무관한 계획(LS-DYNA 의 뜻 그대로)으로 푼다. Abaqus · ANSYS 의 쓰는 쪽이 제 카드로 바꾼다
#pragma once

#include "export/ExportCards.h"
#include "export/ExportPhysics.h"
#include "export/ExportTarget.h"

#include <array>
#include <map>
#include <memory>
#include <set>
#include <string>
#include <tuple>
#include <unordered_map>
#include <unordered_set>
#include <utility>
#include <vector>

namespace KooRemapper {
namespace solver_export {

using Vec3 = std::array<double, 3>;
using Frame = std::array<Vec3, 3>;                                        // 줄마다 국소 x · y · z 축(전역 성분)
inline double dot(const Vec3& a, const Vec3& b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
inline Vec3 cross(const Vec3& a, const Vec3& b) { return {{a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]}}; }
inline Vec3 minus(const Vec3& a, const Vec3& b) { return {{a[0] - b[0], a[1] - b[1], a[2] - b[2]}}; }

// 절점 열쇠 — 양수는 덱의 절점 번호, 음수는 새로 짓는 절점(-1 = added[0] — 강체의 기준 절점). 자유도는 0 ~ 5(x y z · 회전 x y z)
struct LoadPlan {
    using Dofs = std::array<bool, 6>;
    using Six = std::array<double, 6>;
    // 시간 → 값. 곡선의 배율 · 어긋남 · 늦춤(BIRTH · AT)을 걸고, LS-DYNA 처럼 곡선 밖이 0 이 되게 끝 시각까지 0 점을 붙였다
    struct Table { std::string name; Points p; };
    struct Term { int node = 0, dof = 0; double c = 0; };
    using Equation = std::vector<Term>;                                   // Σ c·u = 0 — 첫 항이 지워지는 자유도다
    struct Motion { std::vector<int> nodes; int dof = 0, vad = 0; double size = 0; int table = -1; };   // vad 0 속도 · 1 가속도 · 2 변위
    struct Force { std::vector<int> nodes; int dof = 0; double size = 0; int table = -1; };
    // 면 하나 — 솔리드 · 두께 셸은 shapeFaces 의 차례, 셸은 0 = 양의 쪽(SPOS) · 1 = 음의 쪽 · -1 = 양쪽
    struct Facet { uint32_t elem = 0; int face = 0; bool operator<(const Facet& o) const { return std::tie(elem, face) < std::tie(o.elem, o.face); } };
    struct Surface { std::string name; std::vector<Facet> faces; std::vector<int> nodes; };             // 면이거나 절점 묶음이다
    struct Push { Facet at; bool inward = false; std::array<int, 4> ring{{0, 0, 0, 0}}; };              // inward — 세그먼트의 감김이 면의 바깥 법선과 반대다. ring 은 덱의 감김
    struct Pressure { std::string name; std::vector<Push> faces; double size = 0; int table = -1; };    // + 는 세그먼트 법선의 반대쪽으로 민다
    struct Gravity { Vec3 accel{{0, 0, 0}}; int table = -1; bool whole = true; std::vector<int> parts; };   // 기준틀의 가속(LS-DYNA 의 부호)
    struct Rigid { int id = 0, ref = 0; std::vector<int> parts, nodes, extra; bool centre = true; };    // parts 가 있으면 *MAT_RIGID(합친 것 모두), 없으면 CNRB. nodes 는 그 절점 모두 · extra 는 그 가운데 요소 밖에서 더한 것(*CONSTRAINED_EXTRA_NODES)
    // 묶음 — nodes 는 LS-DYNA 의 거리 규칙으로 고른 묶일 절점, master 는 주 면, slave 는 절점이 모두 묶인 종속 쪽 면(surfaces 의 차례 · -1 없음), reach 는 묶인 가장 먼 거리, body 는 주 면이 모두 한 강체의 것이면 그 차례
    struct Tie { std::string name; std::vector<int> nodes; int master = -1, slave = -1; bool move = false, rotation = false; double reach = 0; size_t asked = 0; int body = -1; };
    // 접촉 — b 가 -1 이면 제 안의 접촉, a 가 -1 이면 모형 전체의 면이다(surfaces 의 차례)
    struct Contact { std::string name; int a = -1, b = -1; double fs = 0, fd = 0, dc = 0; std::array<double, 2> thick{{0, 0}}, scale{{1, 1}}; };

    std::vector<Vec3> added;                      // 새 절점의 자리
    std::vector<Table> tables;
    std::map<int, Dofs> fixed;                    // 0 으로 붙잡은 자유도
    std::vector<Equation> equations;
    std::vector<Motion> motions;
    std::map<Six, std::vector<int>> velocity;     // 시작할 때의 속도 → 절점
    std::vector<Force> forces;
    std::vector<Surface> surfaces;
    std::vector<Pressure> pressures;
    std::vector<Gravity> gravity;
    std::vector<Rigid> rigids;
    std::vector<Tie> ties;
    std::vector<Contact> contacts;
    bool pairs = false;                           // 접촉을 쌍으로 적는다(명시 해석이 아니다)
    std::unordered_set<int> rotating;             // 회전 자유도가 있는 덱 절점(셸 · 보에 붙은 절점)
    std::set<int> curves;                         // 쓴 곡선 블록 — ledgerMaterials 에 넘긴다

    // 스텝 — step 이 거짓이면 해석 설정과 끝 시각을 적지 않는다. end 는 덱의 끝 시각이다(0 = 모른다)
    bool step = false;
    Analysis kind = Analysis::None;
    double end = 0, dt0 = 0, dtMin = 0, dtMax = 0, gamma = 0.5, beta = 0.25;
    bool autoStep = false, linear = false;
    int modes = 0;

    bool hasRotation(int node) const { return node < 0 || rotating.count(node) > 0; }
};

struct LoadTarget {
    bool ansys = false;
    bool step = false;                            // 이 대상이 덱의 해석을 푼다(modelOnly 가 아니다)
};

// 카드를 찾고 까닭을 모으는 표 — 구속 · 하중 쪽(ExportLoads.cpp)과 접촉 쪽(ExportContact.cpp)이 함께 쓴다
struct DeckRefs {
    DeckRefs(const Model& model, Ledger& ledger);
    const Model& m;
    Ledger& led;
    std::vector<cardcut::Block> cards;                             // Deck::blocks 와 같은 차례

    Row row(size_t block, size_t line, std::string* bad) const;    // line = 블록의 자료 줄 차례
    const Set* set(Set::Kind kind, int id, std::string& why) const;
    int node(int id) const;                                        // 덱의 절점(유리로 합친 것은 남은 절점) — 없으면 0
    std::vector<int> nodes(const Set& s, int block);               // 세트의 절점(덱에 없는 것은 빼고 말한다)
    bool frame(int cid, Frame& f, std::string& why, Vec3* origin = nullptr, int depth = 0);      // 붙박이 좌표계(축 · 원점). 쓰면 그 카드를 옮긴 것으로 적는다. depth 는 CIDL 을 따라간 깊이
    bool box(int id, std::array<double, 6>& b, std::string& why);  // XMN XMX YMN YMX ZMN ZMX
    // 같은 블록의 같은 까닭은 수를 세어 한 줄로 낸다(flush)
    void say(int block, Cls c, const std::string& why, size_t n = 1);
    void lost(int block, const std::string& why, size_t n = 1) { say(block, Cls::Dropped, why, n); }
    void near(int block, const std::string& why, size_t n = 1) { say(block, Cls::Approx, why, n); }
    void used(int block);                                          // 옮겼다(뜻 없음으로 둔 규칙이면 그대로로 올린다)
    void flush();

private:
    std::map<std::tuple<int, Cls, std::string>, size_t> tally_;
    std::set<int> used_;
    int find(const char* head, int id) const;                      // 그 이름의 블록 가운데 첫 칸이 id 인 것(-1 없음)
};

// 카드를 읽어 계획을 짓고 대장에 적는다
LoadPlan planLoads(const Model& m, const Physics& ph, const Materials& mats, const LoadTarget& t, Ledger& led);
// 묶음 · 접촉(ExportContact.cpp — planLoads 가 부른다). rigidOf 는 절점 → 강체 차례, gone 은 구속식이 지운 (절점, 자유도)
void planContacts(DeckRefs& d, const LoadTarget& t, const std::unordered_map<int, int>& rigidOf, const std::set<std::pair<int, int>>& gone, LoadPlan& plan);
// 묶는 접촉(TIED · TIEBREAK) 가운데 파트 pids 에 닿는데 그 파트를 묶을 절점이 하나도 없는 것 — 계획을 짓지 않고 같은 거리 규칙으로 재기만 한다(place_fragment 가 조각을
// 놓은 뒤 본다). asked 는 묶일 쪽의 절점 수, gap 은 두 면 사이 가장 가까운 거리, reach 는 그 자리의 묶임 거리다. why 가 있으면 재지 못한 것이다. others 는 pids 가 든 면에 다른 파트도 있는 것이다.
// glue 는 AUTOMATIC 의 TIEBREAK 다 — reach 는 MPP, smp 는 SMP 의 거리(Vol_I 11-41 주석 5), option 은 그 응답 번호(±1 · ±3 은 나중에 닿아도 붙는다), both 는 두 쪽의 절점을 다 보는 꼴이다
struct ApartTie { int block = -1, id = 0; size_t asked = 0; double gap = 0, reach = 0; std::string why; bool others = false, glue = false, both = false; double smp = 0; int option = 0; };
std::vector<ApartTie> apartTies(const Model& m, const std::set<int>& pids);
Vec3 facetRing(const Model& m, const LoadPlan::Facet& f, std::vector<int>& ring);   // 면의 코너(바깥에서 볼 때 반시계 — 셸의 -1 은 양의 쪽)와 단위 법선
double solidVolume(const Model& m, const Elem& e);                                 // 부피 요소의 부피
std::string loadsJson(const LoadPlan& plan);                                       // 보고의 target_detail.loads

// 쓰는 쪽(AbaqusLoads.cpp · 아래 ansysLoads) — nsets 는 이미 짓는 절점 세트(이름 · 대상 번호 오름차순), elsets 는 모든 요소를 덮는 요소 세트의 이름, partName 은 파트의 요소 세트 이름
class LoadWriter {
public:
    virtual ~LoadWriter() = default;
    virtual void model(std::ostream& o) const = 0;                // 모형 자료
    virtual void step(std::ostream& o) const = 0;                 // 해석 설정과 시간에 따른 것
};
struct WriterContext {
    const Model& m;
    const LoadPlan& plan;
    const Numbering& num;
    std::vector<std::pair<std::string, std::vector<int>>> nsets;
    std::vector<std::string> elsets;
    std::function<std::string(int)> partName;
    int type = 1, real = 1, mat = 1;                              // ANSYS — 아직 쓰지 않은 첫 번호
    int maxNumber = 0;                                            // 대상의 번호 상한
};
// 덱에 없는 번호를 하나씩 — 가장 큰 번호의 다음부터, 상한에 닿은 뒤에는 아래의 빈 번호(used 는 그때 채운다)
struct FreeNumber {
    long long top;
    int max, hole = 0;
    std::unordered_set<int> used;
    int next(const std::vector<int>& taken) {
        if (top < max) return static_cast<int>(++top);
        if (!hole) used.insert(taken.begin(), taken.end());
        while (used.count(++hole)) {}
        return hole;
    }
};
std::string abaqusFace(const Elem& e, int face);                 // Abaqus 의 면 이름 — S1 ~ S6 · 셸은 SPOS · SNEG(-1 이면 빈 글자 — 양면)
std::string abaqusLine(const std::string& line);                 // 256 글자를 넘는 키워드 줄은 쉼표 뒤에서 잇는다(UG 1.2.1) — 자료 줄 · 짧은 줄은 그대로
std::unique_ptr<LoadWriter> abaqusLoads(const WriterContext& c);

// ANSYS(AnsysLoads.cpp) — 모형 자료는 .cdb 의 덩이(NBLOCK · EBLOCK · CMBLOCK · RLBLOCK …)마다 나눠 주고, 시간에 따른 것과 초기 속도는 하중 파일의 줄로 준다
struct AnsysComponent { std::string name; bool nodes = true; std::vector<int> ids; };                       // ids 는 오름차순
struct AnsysElement { int mat = 1, type = 1, real = 1, shape = 0, id = 0; std::vector<int> nodes; };          // shape — EBLOCK 여덟째 칸(표적 요소의 꼴)
struct AnsysParts {
    std::vector<std::string> comments;                            // 실상수 번호가 무엇의 짝인지
    std::vector<std::string> types, properties, constraints;      // ET · KEYOP / 마찰 계수 / D · CE
    std::vector<std::pair<int, std::vector<double>>> reals;       // 실상수
    std::vector<std::pair<int, Vec3>> nodes;                      // 새 절점(강체의 파일럿)
    std::vector<AnsysElement> elements;                           // 표적 · 접촉 요소
    std::vector<AnsysComponent> comps;
    std::vector<std::string> loads;                               // 시간 표 · D · F · SF · SFE · ACEL · CMACEL · IC — 모두 컴포넌트 이름으로 건다(비면 하중이 없다)
};
AnsysParts ansysLoads(const WriterContext& c);
std::vector<std::string> ansysSettings(const LoadPlan& plan);     // /SOLU 안의 해석 설정(step 이 거짓이면 빈 목록)

}  // namespace solver_export
}  // namespace KooRemapper
