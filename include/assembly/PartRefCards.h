// 파트 번호를 적는 카드의 줄마다 그 번호 — 쌓인 묶음까지 본다(비운 파트를 가리키는 자리 찾기 · 2026-12-25)
#pragma once

#include "parser/CardCut.h"

#include <functional>
#include <set>
#include <string>
#include <vector>

namespace KooRemapper {
namespace partrefs {

// 칸 자리를 아는 카드면 true 이고, 파트 번호가 pids 에 드는 줄마다 한 번 fn(줄 번호 · 그 번호). 접촉 · 파트 세트 · 이력은 부르는 쪽이 따로 본다.
//   카드 칸은 Vol_I(R16) — 강체 묶기 · 강체 강제 운동 · 파트 이동 · 강체 전환(자동 포함) · 강체의 더한 절점 · 초기 속도 · 감쇠 · 중력 · 종료 조건 …
//   leaders 가 거짓이면 기준 강체(LRB — 합쳐 들어갈 강체 · 상대 변위의 기준) 칸은 빼고 본다. 그 파트가 덱에 남는 op 에서는 카드가 그대로 맞다
bool lines(const std::vector<std::string>& deck, const cardcut::Block& b, int deckFw, const std::set<int>& pids, const std::function<void(size_t, int)>& fn, bool leaders = true);

// 같은 표의 칸 하나하나 — 고쳐 쓰는 쪽(merge)이 파트 번호인 칸만 바꾼다. 칸 차례만 보고 고치면 세트 번호 · 스위치 번호 · 시각을 파트로 바꾼다(2026-12-28 검토)
struct Cell {
    size_t line = 0;
    size_t field = 0;      // 그 줄의 몇째 칸(콤마 줄이면 낱말 차례)
    int col = -1;          // 고정 칸의 시작 열 — 콤마 줄이거나 칸이 어긋난 줄이면 -1
    int width = 0;
    int pid = 0;
};
bool cells(const std::vector<std::string>& deck, const cardcut::Block& b, int deckFw, const std::set<int>& pids, const std::function<void(const Cell&)>& fn, bool leaders = true);

// 어느 칸도 파트 번호가 아닌 하중 · 경계 카드인가(Vol_I R16 5 장 · 33 장의 카드 표를 훑었다) — 곡선 · 세트 번호가 비운 파트와 같은 수여도 그 파트를 가리키는
// 것이 아니다. 파트 **세트** 칸(PSID · PSEROD)만 있는 카드도 든다. 파트 칸이 있는 것(_BLAST_SEGMENT · _MASK · _PWP · _SPH_FLOW …)과 매뉴얼에 없는 이름은 아니다
bool noPartCell(const std::string& kw);

// 면 둘(SURFA · SURFB) 대신 파트 번호를 바로 적는 접촉인가 — *CONTACT_ENTITY · _GEBOD_… · _SPG · _GUIDED_CABLE(파트 세트로 적는 _SET 은 아니다). 칸은 `lines` 가 안다
bool partContact(const std::string& kw);

// `*SET_…_GENERAL` 의 한 줄이 파트를 담거나 빼는 줄인가 — 파트 번호가 드는 칸 수(없으면 0). 세그먼트의 담는 옵션은 앞 셋만 파트고 뒤 넷은 속성이다
size_t generalPartCells(const std::string& setKeyword, const std::string& option);

}  // namespace partrefs
}  // namespace KooRemapper
