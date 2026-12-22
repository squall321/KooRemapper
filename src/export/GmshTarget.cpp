// Gmsh 대상 — 자리만 있다(아직 짓지 않았다)
#include "export/ExportTarget.h"

namespace KooRemapper {
namespace solver_export {

const Target& gmshTarget() {
    static const Target t{"gmsh", "Gmsh", ".msh", "아직 짓지 않았다", RuleTable{}, nullptr};
    return t;
}

}  // namespace solver_export
}  // namespace KooRemapper
