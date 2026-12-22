// 솔버 내보내기의 대상 하나(Abaqus · ANSYS · Gmsh · OpenRadioss) — 규칙표와 쓰는 쪽을 묶는 틀. 대상을 더할 때는 제 파일과 Targets.cpp 한 줄만 고친다
#pragma once

#include <memory>
#include <ostream>
#include <string>
#include <vector>

#include "export/ExportModel.h"

namespace KooRemapper {
namespace solver_export {

// 쓰는 쪽. op 이 부르는 차례는 plan → (대장 닫기 · strict 판정) → emit 이다.
class Writer {
public:
    virtual ~Writer() = default;
    // 무엇을 어떻게 옮길지 정한다 — 이름 · 번호 · 묶음을 짓고 블록마다 `wrote` · `mark` 를 적는다. 파일에는 쓰지 않는다(strict 면 여기서 멈춘다).
    // 이 대상으로 쓸 수 없으면(옮길 요소가 하나도 없다 …) 까닭을 돌려준다 — 빈 글자면 된다
    virtual std::string plan(Ledger& led) = 0;
    // 정한 대로 쓴다. head 는 파일 머리에 주석으로 넣을 줄(UTF-8 · 줄바꿈 없음 — 근사 · 못 옮김 수가 든다)
    virtual void emit(std::ostream& out, const std::vector<std::string>& head) = 0;
    // 보고 JSON 의 `target_detail` 에 넣을 객체 글(없으면 빈 글자 → null)
    virtual std::string detailJson() const { return std::string(); }
};

struct Target {
    const char* name;       // 설정의 target 값
    const char* label;      // 사람이 읽는 이름
    const char* ext;        // 산출 확장자(".inp")
    const char* checked;    // 이 대상을 무엇으로 확인했나 — 파일 머리와 보고에 그대로 적는다
    RuleTable rules;
    std::unique_ptr<Writer> (*make)(const Model&);   // nullptr = 아직 짓지 않았다(op 이 rc 1 로 말한다)
};

const Target& abaqusTarget();        // AbaqusTarget.cpp
const Target& ansysTarget();         // AnsysTarget.cpp
const Target& gmshTarget();          // GmshTarget.cpp
const Target& openradiossTarget();   // OpenRadiossTarget.cpp

const std::vector<const Target*>& targets();             // Targets.cpp — 여기 한 줄이 등록이다
const Target* findTarget(const std::string& name);       // 없으면 nullptr

// 이름 짓기 — 대상이 받는 꼴의 이름을 번호로 유일하게 짓는다. `P12_battery_top` 처럼 머리(prefix + 번호) 뒤에 제목에서 영문자 · 숫자만 남긴 글을 붙이고
// maxLen 에서 자른다. 머리가 번호라 빈 제목 · 한글 제목 · 겹친 제목도 유일하다
std::string safeName(const std::string& prefix, int id, const std::string& title, size_t maxLen);

}  // namespace solver_export
}  // namespace KooRemapper
