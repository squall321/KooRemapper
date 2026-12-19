// 새 절점을 부모 절점 규칙(사용자 결정 K23 · 2026-12-14)으로 목록 절점 세트 · 초기 속도 · SPC 절점 줄에 넣는 정본 — 덱 줄을 읽고 넣을 줄을 낸다
#pragma once

#include <cstddef>
#include <functional>
#include <string>
#include <vector>

namespace KooRemapper {
namespace newnoderefs {

// ★사용자 결정 K23(2026-12-14) — 「새 절점을 낳은 부모(모서리 두 끝 · refine · split 은 그 면 · 요소의 꼭짓점)가 모두 든 목록 절점 세트에 새 절점을 넣고,
//   *INITIAL_VELOCITY_NODE 는 부모 값의 평균으로 · *BOUNDARY_SPC_NODE 는 부모가 함께 막은 자유도로 줄을 더한다. 그 세트를 *LOAD_NODE_SET 이 쓰면(총 힘이
//   커진다) 그 세트는 두고 경고, 그 밖의 절점 줄 카드(하중 점 · 이력 · 구속)와 범위 꼴 세트(GENERATE)는 그대로 두고 경고 한 줄.」
//   부모는 새 절점이 선 가장 작은 꼴의 꼭짓점이다(모서리 위면 두 끝 · 면 안이면 그 면 · 요소 안이면 그 요소 — 결정의 잰 사실 「refine 16/57」 과 같은 읽기).
//   op 이 절점을 지을 때 Born 을 적고, 그 처리가 끝날 때 expand 가 넣을 줄을 낸다(그때 덱에 있는 세트 · 앞 op 이 덧붙인 블록까지 — 뒤 op 이 지을
//   세트는 보지 않는다 · 앞 산출을 다음 base_model 로 돌린 두 걸음과 같다).
struct Born {
    int id = 0;
    std::vector<int> parents;     // 겹치지 않는 부모 절점(둘 · 셋 · 넷 · 여덟)
    std::string op;               // 지은 op 이름 — 글의 말머리
};

// 덱 줄 묶음 하나 — 주 덱 · 같은 실행이 덧붙인 블록(고칠 수 있다) · 펼치지 않은 인클루드(읽기만)
struct Source {
    const std::vector<std::string>* lines = nullptr;
    bool editable = false;
    std::string label;            // 글에 쓰는 이름(인클루드는 파일 이름)
};

// 그 묶음의 after 줄(0-기반) 바로 뒤에 lines 를 넣는다 — 한 자리에 하나(같은 자리의 줄은 합쳐 낸다)
struct Insert { size_t source = 0; size_t after = 0; std::vector<std::string> lines; };

struct Result {
    std::vector<Insert> inserts;
    std::vector<std::string> messages;      // op 마다 요약 한 줄 · 경고 줄(콘솔 그대로)
    size_t setMembers = 0;                  // 세트에 넣은 멤버 수(모든 세트 합)
    size_t ivLines = 0, spcLines = 0;       // 더한 *INITIAL_VELOCITY_NODE · *BOUNDARY_SPC_NODE 줄
    size_t warnings = 0;                    // 경고 줄 수
};

// deckFw — 덱 기본 정수 칸 폭(`deckFieldWidth`). alive — 그 번호의 절점이 쓸 덱에 있나(같은 실행의 뒤 op 이 지운 새 절점은 넣지 않는다)
Result expand(const std::vector<Source>& sources, int deckFw, const std::vector<Born>& born,
              const std::function<bool(int)>& alive);

// 실수 하나를 width 칸에 — 가장 짧게 되살아나는 글(소수점이 없으면 「.0」)이 들면 그것, 아니면 지수 꼴(`formatRealField`)
std::string realField(double v, int width);

}  // namespace newnoderefs
}  // namespace KooRemapper
