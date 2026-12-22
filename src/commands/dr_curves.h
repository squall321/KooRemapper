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

// 이완 단계를 꺼 둔 덱인가 — *CONTROL_DYNAMIC_RELAXATION 의 IDRFLG 가 -999(주 덱과 인클루드 · 여러 장이면 모두). 맞으면 한 줄로 말한다(2026-12-22 · 사용자
// 지적 「일부러 해석 뒤에 이완을 넣는 경우」). 이 카드를 지우면 SIDR 1 · 2 곡선이 이완을 켠다(Vol_I Remark 3) — 부르는 쪽은 이완 카드와 곡선을 그대로 둔다
bool drSwitchedOff(const std::vector<std::string>& lines, const std::string& modelPath, const std::string& op, const KooRemapper::ConsoleOutput& console);
