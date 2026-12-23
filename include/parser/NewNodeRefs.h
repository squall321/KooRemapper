// 새 절점을 부모 절점 규칙(사용자 결정 K23 · 2026-12-14)으로 목록 절점 세트 · 초기 속도 · SPC 절점 줄에 넣는 정본 — 덱 줄을 읽고 넣을 줄을 낸다
#pragma once

#include <cstddef>
#include <functional>
#include <map>
#include <set>
#include <string>
#include <utility>
#include <vector>

namespace KooRemapper {
namespace newnoderefs {

// ★사용자 결정 K23(2026-12-14) — 「새 절점을 낳은 부모(모서리 두 끝 · refine · split 은 그 면 · 요소의 꼭짓점)가 모두 든 목록 절점 세트에 새 절점을 넣고,
//   *INITIAL_VELOCITY_NODE 는 부모 값의 평균으로 · *BOUNDARY_SPC_NODE 는 부모가 함께 막은 자유도로 줄을 더한다. 그 세트를 *LOAD_NODE_SET 이 쓰면(총 힘이
//   커진다) 그 세트는 두고 경고, 그 밖의 절점 줄 카드(하중 점 · 이력 · 구속)와 범위 꼴 세트(GENERATE)는 그대로 두고 경고 한 줄.」
//   부모는 새 절점이 선 가장 작은 꼴의 꼭짓점이다(모서리 위면 두 끝 · 면 안이면 그 면 · 요소 안이면 그 요소 — 결정의 잰 사실 「refine 16/57」 과 같은 읽기).
//   op 이 절점을 지을 때 Born 을 적고, 그 처리가 끝날 때 expand 가 넣을 줄을 낸다(그때 덱에 있는 세트 · 앞 op 이 덧붙인 블록까지 — 뒤 op 이 지을
//   세트는 보지 않는다 · 앞 산출을 다음 base_model 로 돌린 두 걸음과 같다).
//   ★IV 값은 부모 안 보간(사용자 결정 B4 · 12-19) — 「부모 안 보간(모서리는 선형 · 면은 쌍선형 · 요소는 삼선형 가중) — 가운데 절점은 산술 평균과
//   같고 1/3 자리에서 강체 회전도 맞는다.」 weights 는 parents 와 같은 차례(비면 고르게). 절점 하나를 베낀 사본(disconnect · restack 셸 층 —
//   결정 A1)은 부모 하나 · 가중 1 이다.
struct Born {
    int id = 0;
    std::vector<int> parents;     // 겹치지 않는 부모 절점(하나 · 둘 · 셋 · 넷 · 여덟)
    std::string op;               // 지은 op 이름 — 글의 말머리
    std::vector<double> weights;  // 부모마다 보간 가중(parents 와 같은 차례 · 합 1 — 비면 고르게)
    // ★부모 꼴을 담는 겉면(사용자 결정 Q1 · 12-20) — 부모 절점이 다 든 겉면(파트마다 한 번만 나온 면 · 셸은 그 요소)의 꼭짓점들. 세트에 넣을 때
    //   그 세트 절점만으로 이룬 겉면이 하나도 없으면 경고 한 줄에 센다. facesKnown 이 거짓이면(부모가 앞 op 의 새 절점 · 겉면을 모름) 세지 않는다
    std::vector<std::vector<int>> faces;
    bool facesKnown = false;
    std::vector<int> parts;       // 부모를 다 품은 파트(덩어리 세트 판정 — 사용자 결정 G2 · 12-20)
};

// 덱 줄 묶음 하나 — 주 덱 · 같은 실행이 덧붙인 블록(고칠 수 있다) · 펼치지 않은 인클루드(읽기만)
struct Source {
    const std::vector<std::string>* lines = nullptr;
    bool editable = false;
    std::string label;            // 글에 쓰는 이름(인클루드는 파일 이름)
};

// 그 묶음의 after 줄(0-기반) 바로 뒤에 lines 를 넣는다 — 한 자리에 하나(같은 자리의 줄은 합쳐 낸다)
struct Insert { size_t source = 0; size_t after = 0; std::vector<std::string> lines; };

// 주 덱에 그 카드 블록이 없어 새로 지을 블록(결정 B2 — 부모의 IV · SPC 절점 줄이 인클루드에만 있을 때) — 부르는 쪽이 *END 앞에 덧붙인다
struct NewBlock { std::string keyword; std::vector<std::string> lines; };

struct Result {
    std::vector<Insert> inserts;
    std::vector<NewBlock> newBlocks;
    std::vector<std::string> messages;      // op 마다 요약 한 줄 · 경고 줄(콘솔 그대로)
    size_t setMembers = 0;                  // 세트에 넣은 멤버 수(모든 세트 합)
    std::vector<std::pair<int, size_t>> setAdds;   // 세트 SID → 넣은 멤버 수(덱 차례)
    size_t ivLines = 0, spcLines = 0;       // 더한 *INITIAL_VELOCITY_NODE · *BOUNDARY_SPC_NODE 줄
    size_t warnings = 0;                    // 경고 줄 수
    std::vector<int> opaqueSids;            // 부모가 읽힌 멤버에 걸린 매개변수(&) 세트 — 경고는 부르는 쪽이 실행에 한 번(opaqueWarning · 12-20 D3)
};

// deckFw — 덱 기본 정수 칸 폭(`deckFieldWidth`). alive — 그 번호의 절점이 쓸 덱에 있나(같은 실행의 뒤 op 이 지운 새 절점은 넣지 않는다).
// lumpParts — 안쪽 꼭짓점(겉면에 없는 꼭짓점)이 있는 파트 → 그 파트의 꼭짓점 절점. 세트가 새 절점의 파트(Born::parts)의 꼭짓점을 모두 품으면
//   덩어리 세트라 Q1 겉면 경고에서 뺀다(사용자 결정 G2 · 12-20 — 안쪽 절점이 드는 것이 뜻대로다). 안쪽 꼭짓점이 없는 파트(한 겹 판)는 덩어리로 보지
//   않는다 — 그 세트는 윗면 · 바닥 세트와 같은 꼴이라 말한다
Result expand(const std::vector<Source>& sources, int deckFw, const std::vector<Born>& born,
              const std::function<bool(int)>& alive, const std::map<int, std::vector<int>>* lumpParts = nullptr);

// ★원천 절점이 목록 절점 세트 · *INITIAL_VELOCITY_NODE · *BOUNDARY_SPC_NODE 에 있나(사용자 결정 A4 · A5 · 12-19) — 새 형상 op(offset · replace ·
//   cnrb2solid · cclip · meshfix · tetremesh tetgen)과 fillet 의 `_TET4TOTET10` 자식이 경고 한 줄을 낼지 본다. 세트는 LIST · _SMOOTH · _TITLE ·
//   COLUMN 의 멤버와 GENERAL 의 NODE 줄(범위 꼴 · _ADD 는 보지 않는다)
struct SourceRefs {
    std::set<int> sets;            // 원천 절점이 하나라도 든 세트 SID
    size_t ivNodes = 0, spcNodes = 0;   // 줄이 있는 원천 절점 수
    bool any() const { return !sets.empty() || ivNodes || spcNodes; }
};
SourceRefs sourceRefs(const std::vector<Source>& sources, int deckFw, const std::vector<int>& nodes);
// 같은 셈을 파일에서 — 세트 · 초기 속도 · SPC 절점 블록만 담는다(덱 원문을 들지 않는 op · tetremesh)
SourceRefs sourceRefsFile(const std::string& path, const std::vector<int>& nodes);
// ★산출이 메시만인 op(tetremesh localimprove)의 나눔 절점(사용자 결정 A3-2 · 12-19) — 「localimprove 의 나눔 절점마다 부모(모서리 두 끝)가 모두 든
//   원본 덱의 목록 세트 · IV · SPC 줄을 셈해, 원본 카드를 옮겨 붙일 때 더할 것(세트 SID · 새 절점 수 · IV · SPC 줄 수)을 [WARN] 한 줄씩 말한다(H3 와
//   같은 꼴 · 산출은 그대로 메시만).」 K23 규칙(expand)으로 셈만 하고 덱은 고치지 않는다 — 머리 한 줄 + 「  · …」 줄들(부르는 쪽이 경고로 찍는다) ·
//   더할 것도 경고도 없으면 빈 목록
std::vector<std::string> pendingWarnings(const std::string& path, const std::vector<Born>& born, const std::function<bool(int)>& alive);
// 그 세트 · 줄을 말하는 꼴(「목록 세트(SID 1, 2) · *INITIAL_VELOCITY_NODE 줄 3 곳 · *BOUNDARY_SPC_NODE 줄 2 곳」 — 0 인 칸은 뺀다)
std::string describe(const SourceRefs& r, bool withIv = true);
// 매개변수(&) 칸이 든 절점 세트의 경고 한 줄(말머리 빈칸 둘) — 부모가 그 세트의 읽힌 멤버에 걸릴 때만 · 실행에 한 번(부르는 쪽이 이미 말한 SID 를 뺀다)
std::string opaqueWarning(const std::string& op, const std::vector<int>& sids);
// 새 형상 op 의 경고 한 줄(결정 A4 · 말머리 빈칸 둘 · `[WARN] <op>: …`) — 새 절점이 없거나 원천 참조가 없으면 빈 글
std::string newGeometryWarning(const std::string& op, size_t newNodes, const SourceRefs& r);

// ★지운 절점을 정본(`noderefs::find`)이 읽는 카드가 가리키면 멈추는 글(replace · cnrb2solid) — 「지운 절점이 이 카드에 남으면 자동으로 고치지 않고
//   rc 1 과 목록으로 말한다」(사용자 결정 12-21) · 세트 · SPC · 하중 같은 기존 카드도 같은 규칙(12-22 「같이 막는다」 — A4 경고와 겹치면 rc 1). 카드 · 줄 · 절점 목록(스무 줄까지) · 남은 자리가 없으면 빈 글
//   절점 칸을 읽지 못한 줄이 있으면 `warning` 에 [WARN] 한 줄(멈출 때는 멈추는 글 끝에 붙인다). flatOf — 첫 묶음이 `flatten_includes` 로 펼친 덱이면
//   주 덱 경로(줄 번호를 원래 파일의 것으로 말한다), 아니면 빈 글
std::string deadNodeLineRefusal(const std::string& op, const std::vector<Source>& sources, int deckFw, const std::function<bool(int)>& dead,
                                const std::string& flatOf, std::string& warning);

// ★*NODE 의 TC · RC(2026-12-23) — 새 절점은 부모가 함께 막은 자유도를 제 *NODE 줄에 받는다(*BOUNDARY_SPC_NODE 와 같은 규칙 · K23). 예전엔 새 절점이
//   빈칸으로 나가, 대칭면을 TC 로 막은 덱을 refine 하면 그 면의 새 절점이 풀렸다. 코드 — 0 없음 · 1 x · 2 y · 3 z · 4 xy · 5 yz · 6 zx · 7 xyz
//   (Vol_I *NODE). 그 밖의 값은 막은 것으로 보지 않는다
struct NodeDofs { int tc = 0, rc = 0; };
NodeDofs commonDofs(const std::vector<int>& parents, const std::function<NodeDofs(int)>& of);

// 실수 하나를 width 칸에 — 가장 짧게 되살아나는 글(소수점이 없으면 「.0」)이 들면 그것, 아니면 지수 꼴(`formatRealField`)
std::string realField(double v, int width);

}  // namespace newnoderefs
}  // namespace KooRemapper
