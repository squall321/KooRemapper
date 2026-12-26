// 파트 카드 걸음 · 재질 밀도 · 층 파트(*PART_COMPOSITE) · 파트마다의 상자와 질량 — 덱 줄만 보고 한 규칙으로 잰다
#pragma once
// 왜 있나 (2026-12-24). modelmeta 의 밀도 · 층 파트 읽기를 조각을 넣는 op(place_fragment)도 쓰게 되어 여기로 옮겼다.
//   상자는 **두께까지** 센다 — 셸은 절점면이 아니라 두께를 가진 판이고, 기준면이 절점에서 비켜난 셸(NLOC · 요소 OFFSET)은 그만큼 옮긴다.
//   부품을 자리에 맞출 때 보는 것은 절점이 아니라 겉이다.

#include "parser/ElementCardLayout.h"

#include <map>
#include <set>
#include <string>
#include <vector>

namespace KooRemapper {
class Mesh;
namespace include_closure { struct File; }
namespace part_cards {

// 재질 밀도 — 구조 재질은 Card 1 의 둘째 칸이 RO 다(Vol II R16 의 카드 표 전수). rho 가 0 이면 why 가 까닭이다
struct Density { double rho = 0; std::string why; };
std::map<int, Density> densities(const std::vector<std::string>& lines);

// *MAT_ADD_COHESIVE 의 ROFLG 가 1 인 파트(Vol II 2-50) — 그 파트의 재질 밀도는 넓이당이라 부피를 곱하면 틀린다
std::set<int> areaDensityParts(const std::vector<std::string>& lines);

// 층 파트(*PART_COMPOSITE) — 섹션 · 재질을 층마다 적는다(SECID · MID 칸이 없다). marea — 넓이당 비구조 질량(셸만 · 수로 읽지 못하면 NaN)
struct Layered { std::string title; std::vector<CompositePly> plies; double nloc = 0, marea = 0; };
std::map<int, Layered> layeredParts(const std::vector<std::string>& lines, int deckFw = 0);   // deckFw — 아래 parts 와 같다

// 파트 정의 하나 — title ~ last 가 그 파트의 줄이다(같은 키워드 아래 쌓인 이웃은 따로)
struct Part {
    int pid = 0, secid = 0, mid = 0, eosid = 0, hgid = 0, tmid = 0;
    bool layered = false;
    size_t kwLine = 0, title = 0, card = 0, last = 0;
    std::string name;
};
// deckFw — 그 줄들의 덱 칸 폭. 머리(*KEYWORD) 없는 인클루드는 주 덱의 폭을 준다. 0 이면 줄에서 읽는다
std::vector<Part> parts(const std::vector<std::string>& lines, int deckFw = 0);

// 파트들이 가리키는 SECID · MID · HGID 를 u 에 더한다 — except 의 파트는 뺀다. 옵션 꼴(_CONTACT · _INERTIA …) · 층 파트(_COMPOSITE · _STACKED_ELEMENTS)의
// 층 · 요소마다 적은 층(*ELEMENT_…_COMPOSITE)까지 본다. 「이 재질 · 섹션 · 모래시계를 다른 파트도 쓰나」 를 묻고 지우거나 고치는 op 이 함께 쓴다(2026-12-26 —
// op 마다 맨 *PART 만 세어, *PART_CONTACT 파트가 쓰는 재질 · 섹션을 지웠다 · rc 0)
struct Uses {
    std::set<int> secids, mids, hgids;
    bool variable = false;   // 그 칸이 `&변수` 인 파트가 있다 — 어느 번호인지 모른다(지우지 않는 쪽으로 쓴다)
    bool secid(int id) const { return variable || secids.count(id) > 0; }
    bool mid(int id) const { return variable || mids.count(id) > 0; }
    bool hgid(int id) const { return variable || hgids.count(id) > 0; }
};
void addUses(const std::vector<std::string>& lines, const std::set<int>& except, Uses& u, int deckFw = 0);

// 이 덱의 파트와 이름 — 리더가 파트로 담는 것(맨 *PART)에, 요소는 있는데 거기 없는 파트를 더한다(옵션 꼴 _CONTACT · _INERTIA … · 층 파트 · 인클루드에 적은 카드.
// 카드를 찾지 못하면 이름만 빈다). 이름이나 전체로 파트를 고르는 op 이 쓴다
std::map<int, std::string> titled(const Mesh& mesh, const std::vector<std::string>& lines, const std::vector<include_closure::File>& includes);

// 셸 섹션(SECID) — t 는 네 모서리(T1 ~ T4)의 평균(0 은 T1), tapered 는 모서리가 다른가, nloc 은 기준면, marea 는 넓이당 비구조 질량(수로 읽지 못하면 NaN)
struct ShellSection { double t = 0, nloc = 0, marea = 0; bool tapered = false; };
std::map<int, ShellSection> shellSections(const std::vector<std::string>& lines);

struct Box {
    double lo[3] = {0, 0, 0}, hi[3] = {0, 0, 0};
    bool any = false;
    void add(const double p[3]);
    double size(int k) const { return hi[k] - lo[k]; }
    double mid(int k) const { return 0.5 * (lo[k] + hi[k]); }
};

// 파트 하나의 몸 — 상자(셸 두께 포함) · 질량. massWhy 가 비었으면 질량을 다 쟀다
struct Body {
    Box box;
    size_t elems = 0;
    double mass = 0;
    std::string massWhy;
};
std::map<int, Body> bodies(const std::vector<std::string>& lines, const std::set<int>& pids = {});

}  // namespace part_cards
}  // namespace KooRemapper
