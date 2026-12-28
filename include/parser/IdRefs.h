// 파트·요소를 가리키는 카드 칸 — 정본(재결속이 PID·EID 를 옮길 때 쓴다). 칸 뜻이 확실한 갈래만 보고 나머지는 세어만 둔다
#pragma once

#include "parser/CardCut.h"

#include <cstddef>
#include <functional>
#include <map>
#include <string>
#include <vector>

namespace KooRemapper {
class Mesh;
namespace idrefs {

enum class Axis { Part, Elem };

// 파트(PID) 또는 요소(EID) 하나를 가리키는 칸 하나 — 꼴은 `noderefs::Ref` 와 같다.
struct Ref {
    size_t line = 0;        // 0-기반 줄
    size_t kwLine = 0;      // 그 카드의 키워드 줄
    Axis axis = Axis::Part;
    int value = 0;          // 양수만
    int col = -1;           // 고정폭 칸이 시작하는 열 · 자유형식·어긋난 줄이면 -1
    int width = 0;
};

struct Scan {
    std::vector<Ref> refs;
    int notChecked = 0;                            // PID·EID 를 가리키는 줄 알지만 칸 뜻을 단정하지 못한 자리
    std::vector<std::string> notCheckedKeywords;
    std::map<std::string, int> notCheckedByKeyword;   // 키워드마다 그 자리 수(2026-12-05 — 요소 족으로 갈라 세려고)
};

// 덱 줄에서 파트·요소를 가리키는 칸을 모은다. `keep(axis, value)` 가 있으면 참인 것만 담는다.
//   파트 — `*SET_PART`(목록 · `_COLUMN` 칸 1) · `*CONTACT_*` Card 1 의 SSID/MSID(SSTYP/MSTYP = 3 일 때만 —
//          서명 STYP 0..6 이 맞을 때) · `*CONSTRAINED_RIGID_BODIES`(PIDL PIDC)
//          `*DAMPING_PART_MASS`·`*DAMPING_PART_STIFFNESS`(Card 1 칸 1 · MASS 의 FLAG=1 Card 2 는 건넌다 · 2026-10-17)
//   요소 — `*SET_SOLID`·`*SET_SHELL`·`*SET_BEAM`·`*SET_TSHELL`(목록 · `_COLUMN` 칸 1) ·
//          `*DATABASE_HISTORY_SOLID`·`_SHELL`·`_BEAM`·`_TSHELL`(맨 키워드 · 칸 1-8) ·
//          `*INITIAL_STRESS_SOLID`·`*INITIAL_STRESS_SHELL`(카드 세트마다 Card 1 칸 1 — 세트 길이는 NINT·NHISV·LARGE…가
//          정한다 · 블록과 맞지 않으면 단정하지 않는다 · 2026-10-17) ·
//          `*DEFINE_ELEMENT_DEATH_SOLID`·`_SHELL`·`_BEAM`·`_THICK_SHELL`(맨 키워드 · `_TITLE` — Card 1 칸 1 · 2026-12-11 · 사용자 결정 K5 (가)).
//          위의 `_SET` 은 세트 번호라 옮기지 않는다
//   세어만 둔다 — `_GENERATE`·`_GENERAL` 세트 · 이력 `_ID`·`_LOCAL` · 초기변형률 · 강체 강제운동 ·
//          `*ELEMENT_MASS`(·`_NODE_SET`)의 0 아닌 PID(33-40열 — MASS 가 E16 이다) · `*ELEMENT_MASS_PART` 의 PID ·
//          모르는 `*ELEMENT_MASS_*` 꼬리 · 서명이 안 맞는 접촉 · 제목 뒤 줄이 둘 이상인 `*DEFINE_ELEMENT_DEATH_*_TITLE` · 모르는 꼬리
// `pidExists` — 질량 줄을 다른 읽기로 읽은 PID(넓은 칸 뒤 — 설명서 칸 · 정수 폭이 갈린다)를 셀지 정한다. 그 PID 가 덱에 있는
// 파트일 때만 센다(지어낸 번호로 거절하지 않는다). 주지 않으면 다른 읽기의 PID 는 세지 않는다(2026-11-07).
Scan find(const std::vector<std::string>& lines, int deckFw,
          const std::function<bool(Axis, int)>& keep = nullptr,
          const std::function<bool(int)>& pidExists = nullptr);

// 초기 응력(솔리드 · 셸 · 두께 셸) · 솔리드 초기 변형률 블록에서 카드 묶음의 머리 줄(첫 칸이 EID · `_SET` 이면 세트 번호) — b.data 의 차례. 뒤따르는 줄의 첫 칸은
// 응력 · 변형률 값이다. 칸이 그 꼴이 아니거나(정수 아님 · 음수 · LARGE 가 0 · 1 이 아님) 묶음을 다 걸었는데 줄이 남거나 모자라면 false — 어느 줄이 머리인지
// 모른다. realForm 이면 실수 꼴로 적은 정수(`40.0`)도 번호로 읽는다
bool elementHeads(const std::vector<std::string>& lines, const cardcut::Block& b, int w10, std::vector<size_t>& heads, bool realForm = true);

// 이 키워드(대문자 · 접미사 뗌) 블록이 `find` 가 칸을 읽거나 세어 두는 갈래인가.
bool mayReference(const std::string& kw);

// 요소를 가리키는 키워드(대문자 · 접미사 그대로)가 가리키는 요소의 족 — LS-DYNA 는 요소 번호를 족마다 따로 받으므로(솔리드 1 과 셸 1 은 다른
// 요소) 지운 요소의 족과 같은 족의 칸만 그 요소를 가리킨다(2026-12-05 · δ8b). 요소를 가리키지 않는 키워드 · 모르는 키워드는 None
enum class ElemFamily { None, Solid, Shell, TShell, Beam };
ElemFamily elemFamily(const std::string& kw);

// 메시의 요소 하나의 족 — 두께 셸 표(`thickShellIds`) · 셸(QUAD4 — 리더가 삼각 셸도 그 꼴로 담는다) · 그 밖은 솔리드. 리더가 담지 않는 보 ·
// 없는 번호는 None. 지운 요소의 족(refine)과 짝지을 요소의 족(rebind)을 같은 판정으로 가른다(2026-12-12 · δ8b K7 — 둘째 소비자)
ElemFamily elemFamilyOf(const Mesh& mesh, int eid);

std::string keywordOf(const std::vector<std::string>& lines, const Ref& r);

}  // namespace idrefs
}  // namespace KooRemapper
