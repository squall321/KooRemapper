// 솔버 내보내기 — 어느 파트가 유리 · 흐르는 것인가, 못 받는 재질을 무엇으로 대신하나(밀도 · E · 푸아송비), 유리의 같은 자리 절점 합치기. 네 대상이 함께 쓴다
#pragma once

#include "export/ExportModel.h"

#include <functional>
#include <set>
#include <string>
#include <vector>

namespace KooRemapper {
namespace solver_export {

// 사용자 결정(2026-12-22) — 대상이 받지 못하는 재질은 그 카드의 밀도 · E · 푸아송비로 탄성 재질을 넣고 「못 옮김」 으로 보고한다. 유리(페리다이나믹스)는 같은
// 자리 절점을 합쳐 이어진 메시로 내고 푸아송비 0.25 를 쓴다. 흐르는 파트는 메시만 남긴다. 값을 읽을 수 없으면 파일을 쓰지 않는다.
// 사용자 결정(2026-12-23) — ANSYS 가 받지 못하는 시험 곡선 고무(027 · 077 · 181) · 폼(057)은 곡선의 처음 기울기나 카드의 값에서 셈한 탄성을 넣고(Physics::small),
// 셈한 값과 까닭 · 재질을 ANSYS 에서 직접 넣어야 한다는 말을 적는다
constexpr double kGlassPoisson = 0.25;

// 재질 이름 하나로 — 숫자 이름(*MAT_024 · *MAT_024_TITLE)을 이름(*MAT_PIECEWISE_LINEAR_PLASTICITY · …_TITLE)으로. 표에 없거나 재질이 아니면 그대로
std::string materialName(const std::string& keyword);
// 그 재질(이름 · _TITLE 뗌)의 첫 카드에서 밀도 · E · 푸아송비가 있는 칸(0 부터) — 셋 중 하나라도 첫 카드에 없거나 표에 없는 재질이면 거짓
bool elasticCells(const std::string& name, int& ro, int& e, int& pr);
// 흐르는 것으로만 쓰는 재질인가 — *MAT_NULL · HIGH_EXPLOSIVE_BURN · VACUUM · GAS_MIXTURE · ALE_*(이름으로 준다)
bool fluidMaterial(const std::string& name);

// 파트가 쓰는 재질 번호(층이면 층마다 · 겹침 없음)
std::set<int> materialsOf(const Part& p);

// 덱을 읽은 뒤 — buildModel 이 차례로 부른다
void readMaterials(Model& m);        // Model::materials
void classifyParts(Model& m);        // Part::kind
void joinGlassNodes(Model& m);       // Part::joinedNodes · joinTolerance · Model::joined …

// 요소가 있는 파트를 훑어 재질을 어떻게 낼지 정한다 — takes(MID)는 대상이 그 재질을 제 카드로 옮기는가. 카드가 덱에 없는 재질은 묻지 않는다(대상이 말한다).
// springs 는 대상이 이산 · 안전띠 요소를 내는가 — 내지 않으면 그 요소만 쓰는 재질은 읽지 못해도 멈출 까닭이 아니다.
// cannot 은 그 재질을 탄성으로 대신할 수 없는 까닭(빈 글자 = 있다) — 주지 않으면 Material::noElastic 이다. more 는 모델의 요소 말고도 재질을 쓰는 파트
struct MaterialPlan {
    std::set<int> elastic;       // 탄성 재질로 대신할 재질 번호
    std::set<int> meshOnly;      // 재질 없이 메시만 내는 파트(흐르는 것)
    std::string refuse;          // 빈 글자가 아니면 쓰지 않는다 — 대신할 값을 읽지 못한 재질을 쓰는 파트가 있다
};
MaterialPlan planMaterials(const Model& m, const std::function<bool(int)>& takes, bool springs = true, const std::function<std::string(int)>& cannot = nullptr, const std::set<int>& more = {});

std::string elasticNote(const Material& mat);   // 대장에 적는 말 — 「대신 탄성 재질(밀도 … · E … · 푸아송비 …)을 넣었다」(셈한 값이면 그 말도)
extern const char* const kFlowNote;             // 대장에 적는 말 — 흐르는 파트는 메시만 남겼다

}  // namespace solver_export
}  // namespace KooRemapper
