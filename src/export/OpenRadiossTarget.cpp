// OpenRadioss 대상 — 자리만 있다(아직 짓지 않았다). 다듬은 .k 를 쓰는 쪽은 가지 solver-export-rad-1222 가 짓는다
#include "export/ExportTarget.h"

namespace KooRemapper {
namespace solver_export {

const Target& openradiossTarget() {
    static const Target t{"openradioss", "OpenRadioss", ".k", "아직 짓지 않았다", RuleTable{}, nullptr};
    return t;
}

}  // namespace solver_export
}  // namespace KooRemapper
