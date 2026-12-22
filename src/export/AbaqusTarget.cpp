// Abaqus 대상 — 자리만 있다(아직 짓지 않았다)
#include "export/ExportTarget.h"

namespace KooRemapper {
namespace solver_export {

const Target& abaqusTarget() {
    static const Target t{"abaqus", "Abaqus", ".inp", "아직 짓지 않았다", RuleTable{}, nullptr};
    return t;
}

}  // namespace solver_export
}  // namespace KooRemapper
