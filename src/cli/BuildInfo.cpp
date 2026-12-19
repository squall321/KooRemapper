// 바이너리를 지은 커밋(git HEAD 앞 12자) — 짓기마다 cmake/BuildCommit.cmake 가 쓴 헤더에서 읽는다(레시피 source.deck_by · 검토 Q8)
#include "cli/Version.h"

#include "BuildCommit.h"

namespace KooRemapper {
const char* buildCommit() { return KOOREMAPPER_BUILD_COMMIT; }
}  // namespace KooRemapper
