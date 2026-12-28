// 파트 · 파트 세트 · 절점 세트로 파트를 담는 카드의 칸 표 — 닮은 옛 파트는 담는데 새 파트는 빠진 카드 찾기와 파트 세트를 쓰는 카드 찾기(DF-RL3 (e))
#pragma once

#include "parser/CardCut.h"

#include <functional>
#include <map>
#include <set>
#include <string>
#include <vector>

namespace KooRemapper {
namespace newcontacts {

// 왜 이 표가 있나 (2026-12-22 · 사용자 결정 「모두 말한다」).
//
//   접촉만 물려받은 새 파트는 옛 파트가 들던 초기 속도 · 강체 벽 · 몸 하중 · 감쇠 카드에서 빠진 채 풀린다 — 낙하 덱이면 새 파트만 멈춰 있다. 덱은 고치지
//   않고 빠진 카드를 목록으로 낸다. 자리는 매뉴얼 Vol_I(R16)의 카드 표에서 옮겼다 — 이 표에 없는 카드는 모른다고 말한다(`partSetNumbers`).
//   출력만 정하는 카드(`*DATABASE_*`)와 연결(`*CONSTRAINED_*` — 레시피가 낸다) · 접촉은 여기서 다루지 않는다.

struct CardRef {
    enum class By { All, Part, PartSet, NodeSet, Node, Unread };   // All — 번호 0 이 「모두」 인 칸 · Unread — 칸 글자를 번호로 읽지 못했다
    By by = By::Unread;
    long long id = 0;
    long long box = 0;          // 상자 안의 절점만(0 이면 없음)
    bool except = false;        // 빼는 세트(NSIDEX)
    size_t card = 0;            // 이 칸이 든 카드 묶음의 첫 줄(블록의 데이터 줄 차례) — 파트를 바로 가리키는 카드에서만 믿는다(세트를 가리키는 카드는 옮기지 않는 것이 있다)
    size_t field = 0;           // 그 줄의 몇째 칸 — 위와 같이 파트를 바로 가리키는 카드에서만 믿는다
    bool still = false;         // *PART_INERTIA 의 초기 속도가 모두 0 이다
};
// 세 값 셈(1 든다 · 0 안 든다 · -1 모른다)
inline int both(int a, int b) { return a == 0 || b == 0 ? 0 : a < 0 || b < 0 ? -1 : 1; }
inline int either(int a, int b) { return a == 1 || b == 1 ? 1 : a < 0 || b < 0 ? -1 : 0; }
// 블록 b 가 표에 있는 카드면 true 이고, 파트를 담는 칸마다 fn 을 부른다(카드 묶음이 되풀이되면 묶음마다)
bool cardRefs(const std::vector<std::string>& lines, const cardcut::Block& b, int deckFw, const std::function<void(const CardRef&)>& fn);
// 그 키워드가 초기 속도를 거나(빠지면 따로 경고한다)
bool isInitialVelocity(const std::string& kw);

// 칸 뜻을 모르는 카드 b 에 그 번호(파트 세트)가 있으면 번호마다 한 번 — 파트 세트 칸이 없다고 아는 카드 · 자리를 아는 카드 · 접촉이면 부르지 않는다
void partSetNumbers(const std::vector<std::string>& lines, const cardcut::Block& b, int deckFw, const std::set<int>& sids, const std::function<void(int)>& fn);

// 카드가 Card 1 = SURFA SURFB SURFATYP SURFBTYP 꼴이 아닌 접촉(`*CONTACT_` 뒤 이름)
bool otherContactLayout(const std::string& type);

// 줄 하나에 그 번호가 있나 — 10 칸(20 칸 꼴이면 20) · 8 칸 · 빈칸으로 가른 토막을 다 본다(칸 폭을 모르는 카드)
void looseNumbers(const std::string& line, int width, const std::function<void(long long)>& fn);

// ★파트 세트 sid 를 접촉이 아닌 카드가 쓰나(규칙 3) — 쓰면(또는 칸 뜻을 몰라 쓴다고 봐야 하면) 그 키워드. 파트 세트 칸이 없는 카드(매뉴얼 Vol_I 를 훑은
// 표)는 건너고, 자리를 아는 카드는 그 칸만, 나머지는 어느 칸이든 그 번호가 있으면 쓴다고 본다(넘쳐도 세트를 베낄 뿐 접촉의 뜻은 같다)
std::map<int, std::string> otherSetUsers(const std::vector<std::string>& lines, int deckFw, const std::set<int>& sids);

}  // namespace newcontacts
}  // namespace KooRemapper
