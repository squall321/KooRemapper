// 동적 이완 곡선(SIDR 1 인 *DEFINE_CURVE) 지우기 — implicit · modal · explicit 이 같이 쓴다
#pragma once

#include <string>
#include <vector>

namespace KooRemapper { class ConsoleOutput; }

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]

// lines(주 덱)에서 SIDR 1 곡선을 지운다. 덱에 남는 카드가 가리키는 곡선은 남기고 그 카드와 곡선 번호를 경고 한 줄로 말한다(2026-12-22 · 사용자
// 결정). 예전엔 모두 지워 *LOAD_BODY 의 LCIDDR 같은 칸이 없는 곡선을 가리키는 덱을 rc 0 으로 냈고, *DEFINE_TABLE 뒤에 차례로 놓인 곡선을 지우면
// 표가 다른 곡선을 물었다.
//   가리키는 카드 — 곡선 번호 칸은 번호 옮기기 표(`bat::curveCells`)와 접촉 정본(`ct_parseContacts`)이 안다. *DEFINE_TABLE 은 뒤따르는 곡선을
//     차례로 문다. 곡선 함수(*DEFINE_CURVE_FUNCTION)의 글 속 LCn 도 참조다(그 함수가 남을 때만). 인클루드 닫힘 안의 카드도 본다(modelPath 기준)
//   표가 모르는 카드 — 곡선은 지우고, 같은 수가 그 카드에 있으면 경고 한 줄로 말한다(남기면 이완 단계가 돈다 — Vol_I *CONTROL_DYNAMIC_RELAXATION)
//   모르는 자리 — 읽지 못한 인클루드 · &이름으로 적은 칸(글이 같은 곡선만 짝짓고 값은 풀지 않는다). 지운 곡선이 있으면 경고 한 줄
// 부르는 op 이 뒤에 지우고 다시 쓰는 *CONTROL_IMPLICIT_* 는 보지 않는다. op 은 글머리(implicit …)
void dropDrCurves(std::vector<std::string>& lines, const std::string& modelPath, const std::string& op, const KooRemapper::ConsoleOutput& console);

// 지우기 앞에 본 이완 카드(*CONTROL_DYNAMIC_RELAXATION)
struct DrCards {
    bool off = false;              // 이완 단계를 꺼 둔 덱 — IDRFLG 가 -999(주 덱과 인클루드 · 여러 장이면 모두)
    std::vector<std::string> on;   // 주 덱의 켜진 카드의 IDRFLG(적은 글 그대로) — 0 · 빈 칸(돌지 않음) · -999 가 아닌 것. `&이름` 은 값을 풀지 않으므로 든다
};
// 이완 카드를 읽는다. 꺼 둔 덱이면 한 줄로 말한다(2026-12-22 · 사용자 지적 「일부러 해석 뒤에 이완을 넣는 경우」). 그 카드를 지우면 SIDR 1 · 2 곡선이
// 이완을 켠다(Vol_I Remark 3) — 부르는 쪽은 이완 카드와 곡선을 그대로 둔다
DrCards readDrCards(const std::vector<std::string>& lines, const std::string& modelPath, const std::string& op, const KooRemapper::ConsoleOutput& console);

// 닫힘의 인클루드 파일에 있는 이완 카드(*CONTROL_DYNAMIC_RELAXATION · *DATABASE_BINARY_D3DRLF)를 말하는 글 — 「지울 카드 … 가 인클루드 「f」 안에 남아 있다 — 주 덱만
// 고친다(인클루드 파일은 고치지 않는다)」. 없으면 빈 글. explicit 은 이 글로 멈추고(펼쳐 지우는 길이 있다) implicit · modal · relax strip 은 경고한다
std::string drLeftInIncludes(const std::vector<std::string>& lines, const std::string& modelPath);

// implicit · modal 이 주 덱에서 지우고 다시 넣는 *CONTROL_IMPLICIT_* 가 인클루드에 남아 있으면 경고 한 줄로 말한다(2026-12-23) — 새 카드와 두 벌이 된 덱을 말없이 냈다.
// kws 는 그 op 이 지우는 키워드(앞머리)
void warnImplicitLeft(const std::vector<std::string>& lines, const std::string& modelPath, const std::string& op, const std::vector<std::string>& kws,
                      const KooRemapper::ConsoleOutput& console);

// 이완 카드와 곡선을 지운 뒤에 부른다(꺼 둔 덱이면 부르지 않는다) — 켜진 이완을 지웠다는 사실(2026-12-23 · 사용자 결정 「경고를 낸다」)과 다시 넣는 법 ·
// 인클루드에 남은 이완 카드 · 남아서 이완 단계를 돌리는 SIDR 곡선을 경고로 말한다. lines 는 지운 뒤의 주 덱
//   curves — 남은 곡선 가운데 말할 것: 0 없음(keep_dr_curves: true — 남기라고 한 덱) · 1 주 덱의 SIDR 2 와 인클루드의 SIDR 1 · 2(주 덱의 SIDR 1 은 dropDrCurves 가 말했다) ·
//            2 주 덱의 SIDR 1 도(relax strip — 곡선을 지우지 않는다)
void warnDrLeft(const std::vector<std::string>& lines, const std::string& modelPath, const std::string& op, const DrCards& cards, int curves,
                const KooRemapper::ConsoleOutput& console);
