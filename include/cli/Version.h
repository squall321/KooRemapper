// 바이너리 판 글자 한 곳 — 머리글(main)과 산출 JSON 의 판 칸(modelmeta 레시피 source.deck_by)이 같이 쓴다
#pragma once

namespace KooRemapper {
inline constexpr const char* kVersion = "1.8.0";
// 이 바이너리를 지은 커밋(git HEAD 앞 12자 · 모르면 "unknown") — src/cli/BuildInfo.cpp(짓기마다 cmake/BuildCommit.cmake 가 헤더를 쓴다).
// 레시피 source.deck_by 가 「dynaforge@<판>+<커밋>」 으로 싣는다(사용자 결정 12-19 RB 검토 Q8 — 판 글자만으로는 어느 빌드인지 못 가른다 · 꼴은 임시)
const char* buildCommit();
}  // namespace KooRemapper
