// 리더가 메시에 담는 격자 요소 카드(솔리드 · 셸 · 티쉘)를 덱 줄에서 카드마다 걷는 공용 도우미와 셸 요소 두께 카드 읽기
#pragma once
// 왜 한 곳인가 (2026-12-03). 이 걸음은 이월 적용(`CarryoverApply.cpp` — 중간절점 · 요소 두께 · 격자 카드 세기)에만 있었고, warpage 가
// 셸 요소마다 두께(`*ELEMENT_SHELL_THICKNESS` 의 THIC1-4)를 읽어야 해서 두 번째 쓰는 곳이 생겼다 — 베끼지 않고 옮겼다. 리더
// (`KFileReader`)는 그 카드를 건너뛰고 담지 않는다(다른 가지가 리더를 고치므로 리더는 건드리지 않는다).
//
// @lat: [[modules/parser]]

#include "core/Mesh.h"
#include "parser/ElementCardLayout.h"

#include <functional>
#include <map>
#include <string>
#include <vector>

namespace KooRemapper {

// 리더가 담는 격자 요소 카드 한 장 — Card 1 줄과 그 칸
struct GridCard {
    size_t line = 0;
    ElemFamily family = ElemFamily::NONE;
    const std::string* keyword = nullptr;
    std::vector<std::string> f;
    int fw = 8;                     // 그 블록의 정수 칸 폭(키워드 접미사까지)
    bool thicknessCard = false;     // 셸 THICKNESS · BETA · MCID — Card 2(중간절점이면 Card 3 도)가 두께다
};

// 리더가 담는 격자 요소 카드를 카드마다 한 번 — Card 1 줄과 그 칸. 카드 경계는 정본(`elementCardSpan`)이 정하고, 2차 솔리드의 절점
// 수는 리더가 담은 PID → ELFORM(`Mesh::partSolidElform`)에서 온다. 주석은 건너뛰고 빈 줄은 카드 안에서만 카드다.
void forEachGridCard(const std::vector<std::string>& L, const Mesh& m, const std::function<void(const GridCard&)>& fn);

// 같은 걸음을 덱 글(한 문자열) 위에서 — 줄 묶음을 만들지 않는다(GridCard::line 은 글의 줄 번호). battery 가 지은 덱을 다시 걸을 때
// 덱 크기만 한 줄 묶음 사본을 들지 않으려고(2026-12-04 — 줄 묶음으로 걸으니 battery 둘을 얹은 assemble 의 최고 RSS 가 덱 하나만큼 올랐다)
void forEachGridCardInText(const std::string& text, const Mesh& m, const std::function<void(const GridCard&)>& fn);

// 셸 카드(`thicknessCard` — THICKNESS · BETA · MCID 옵션)의 두께 칸 — THIC1-4, 중간절점(N5-N8)이 있으면 THIC5-8 까지(Vol_I
// *ELEMENT_SHELL Card 2 · 3 — 실수 칸 폭은 `realFieldWidth`). 빈 칸은 0(설명서 주석 1 — 0 이면 *SECTION_SHELL 두께), 못 읽은 칸은 NaN.
// 카드가 모자라면(키워드 · 덱 끝) 있는 것만 — 두께 카드가 없는 셸이면 빈 목록
std::vector<double> shellCardThickness(const std::vector<std::string>& L, const GridCard& c);

// 그 셸 카드(`thicknessCard`)의 요소 두께 하나 — 코너 두께의 평균(삼각형 N3 == N4 는 THIC1-3). 0 · 빈 칸은 `sectionT`(*SECTION_SHELL T1 — 설명서
// 주석 6)로 채운다. 못 읽은 칸 · 음수가 있으면 NaN, 섹션 두께가 필요한데 sectionT 가 양수가 아니면 0 — warpage · modelmeta 가 같이 쓴다
double shellCardMeanThickness(const std::vector<std::string>& L, const GridCard& c, double sectionT);

// 셸 요소가 제 카드로 실은 층(`*ELEMENT_SHELL_COMPOSITE` · `_LONG`) — 층 두께의 합이 요소 두께이고 섹션 T1 · 파트 MID 를 덮는다(Vol_I). 그 꼴이
// 아닌 요소면 빈 목록. 층 줄은 리더가 담은 덧카드 원문이다 — modelmeta · 이월 적용이 같이 쓴다
std::vector<CompositePly> shellElementPlies(const Mesh& m, int eid);
// 요소가 제 두께를 가진 셸 — EID → 두께(2026-12-22 — warpage · modelmeta · formstrain · indent · neutralaxis · stackwrap · stackdiagram · section 이 같이
// 쓴다). THICKNESS · BETA · MCID 는 위의 코너 평균, COMPOSITE(`_LONG`)는 층 두께의 합(Vol_I 「The thickness of each shell is the summation of the
// integration point thicknesses」 — 섹션 T1 을 덮는다). NaN = 못 읽은 칸 · 음수, 0 = 섹션 T1 이 필요한데 없다. 제 두께가 없는 셸은 싣지 않는다 —
// 쓰는 쪽이 *SECTION_SHELL T1 을 쓴다. 옵션 셸 블록이 없는 덱은 요소 카드를 걷지 않는다
std::map<int, double> shellElementThickness(const std::vector<std::string>& L, const Mesh& m);
// 덱 줄을 들지 않는 op 용 — 그 덱(withIncludes 면 `readFileWithIncludes` 처럼 인클루드 닫힘을 펼친 줄)에서 읽는다
std::map<int, double> shellElementThicknessOfDeck(const std::string& path, const Mesh& m, bool withIncludes);

}  // namespace KooRemapper
