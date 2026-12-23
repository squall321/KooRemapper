// 이월 적용의 새 파트가 맞닿은 이웃 파트의 초기 속도를 물려받는 셈(new_part_velocity) — 파트의 초기 속도 읽기 · 새 카드 · 되읽기 대조
#pragma once

#include "assembly/CarryoverCards.h"

#include <functional>
#include <map>
#include <string>
#include <vector>

struct SetDef;
struct SetMembers;

namespace KooRemapper {
namespace newcontacts {

// 왜 이 단위가 있나 (2026-12-23 · 사용자 결정 「선택 칸을 더한다」).
//
//   새 파트는 덱의 초기 속도 카드에 들지 않아 낙하 해석에서 그 파트만 멈춘 채 풀린다. `new_part_velocity: inherit` 면 맞닿은 이웃 파트의 초기 속도를
//   새 카드로 건다. 원래 카드 · 묶음은 그대로 둔다. 이웃이 여럿이고 속도가 다르거나 하나라도 정하지 못하면 고르지 않고 까닭을 말한다.
//   파트의 초기 속도는 매뉴얼 Vol_I(R16) *INITIAL_VELOCITY 의 규칙으로 셈한다.
//     · 표준 카드(*INITIAL_VELOCITY · _NODE · _RIGID_BODY)와 _GENERATION 은 한 덱에 섞지 못한다 — 섞였으면 모른다고 한다
//     · 여러 카드가 걸리면 뒤의 것 · _NODE 는 *INITIAL_VELOCITY 를 · _RIGID_BODY 는 모두를 이긴다
//     · *PART_INERTIA 의 속도(0 도)는 IRIGID 로 덮는다고 적은 카드가 없으면 절점의 것을 이긴다
//     · 강체의 회전 속도는 그 강체의 무게중심 둘레라 다른 파트로 옮기지 않는다

// 속도 값 하나 — text 는 덱의 글자(VX VY VZ VXR VYR VZR ICID, 회전축이 있으면 OMEGA XC YC ZC NX NY NZ 가 잇는다) · key 는 견주는 값(모두 0 이면 빈 목록)
struct Motion {
    int phase = 0;                      // _GENERATION 의 PHASE
    std::vector<std::string> text, key;
};
struct PartVelocity {
    std::string why;                    // 정하지 못한 까닭(빈 글자면 정했다)
    std::vector<Motion> v;              // PHASE 마다 하나 · 비었으면 초기 속도가 없다
    bool same(const PartVelocity& o) const;
    std::string say() const;            // 「(0, 0, -5000)」 · 「없음」
};

class InitialVelocities {
public:
    // body — 첫 *END 앞의 덱 줄 · localParam — 그 줄이 인클루드의 지역 매개변수를 쓰나(그 값은 주 덱으로 옮기지 못한다)
    InitialVelocities(const std::vector<std::string>& body, int deckFw, const std::vector<SetDef>& sets, const std::function<bool(size_t)>& localParam);
    ~InitialVelocities();

    bool any() const { return any_; }                 // 초기 속도 카드가 있나
    bool generation() const { return generation_; }   // _GENERATION 갈래의 덱인가
    PartVelocity of(int pid, const std::vector<int>& nodes);
    // 절점 번호 lo ~ hi 의 새 파트에 이미 걸리나(1 · 0 · -1 모른다 — why)
    int covers(int pid, int lo, int hi, std::string& why) const;

private:
    struct Value { Motion m; std::string bad; };
    struct Entry {
        CardRef::By by = CardRef::By::Unread;
        long long id = 0, box = 0, except = 0, irigid = 0;   // except — 빼는 절점 세트(NSIDEX)
        int phase = 0;
        size_t value = 0, exceptValue = 0;
        std::string kw;
    };
    const std::vector<SetDef>& sets_;
    bool any_ = false, generation_ = false;
    std::string problem_;                             // 덱 전체의 셈을 막는 까닭
    std::vector<Value> values_;
    std::vector<Entry> entries_;                      // 덱 차례
    std::map<int, size_t> node_, rigid_, inertia_;    // _NODE 절점 · _RIGID_BODY · *PART_INERTIA PID → 값
    std::map<int, std::string> variants_;             // 카드 수가 다른 *PART_…_INERTIA 가 정의한 PID → 키워드
    std::map<int, SetMembers> nodeSets_;

    int overrides(const Entry& e, int pid) const;     // 그 카드가 이 강체의 *PART_INERTIA 속도를 덮나
};

// 새 파트에 거는 카드 — _GENERATION 갈래면 파트 번호로 한 블록, 아니면 새 절점 세트(sid)와 *INITIAL_VELOCITY 두 블록
struct VelocityGiven {
    long long pid = 0;
    std::vector<int> nodes;             // 번호 오름차순
    bool generation = false;
    int sid = 0;
    PartVelocity v;
};
std::string velocityBlocks(const VelocityGiven& g);
// 쓴 주 덱의 끝에 붙은 그 카드들을 되읽어 새 파트마다 준 속도로 읽히나 — 다르면 까닭
std::vector<std::string> verifyVelocity(const std::vector<std::string>& outLines, int deckFw, const std::vector<VelocityGiven>& given);

}  // namespace newcontacts
}  // namespace KooRemapper
