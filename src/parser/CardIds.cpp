// 세트 · 곡선 · 섹션 · 재질 · 모래시계 · 열 재질의 정의와 가리키는 칸 구현 — 칸 자리는 표(아래 kRows · 내보내기의 표)와 접촉 · 파트 카드의 정본이 정한다
#include "parser/CardIds.h"

#include "assembly/CarryoverContacts.h"  // eachParam — *PARAMETER 의 이름
#include "assembly/ModelAssembler.h"     // sectionDefinitionLines
#include "battery/BatteryIdShift.h"      // curveCells — 카드마다 곡선 번호 칸의 자리
#include "commands/contact_helpers.h"    // ct_parseContacts
#include "parser/ElementCardLayout.h"
#include "parser/IdRefs.h"
#include "parser/MaterialIds.h"
#include "parser/PartCards.h"

#include <algorithm>
#include <cstdlib>
#include <cstring>
#include <map>
#include <memory>
#include <set>

namespace KooRemapper {
namespace cardids {

namespace {

// 가리키는 칸 — 키워드(_TITLE · _ID 뗌 · 끝 `*` 는 머리 맞춤) · 벌의 몇째 줄(-1 은 둘째 줄부터, -2 는 셋째 줄부터 끝까지) · 칸(-1 은 여덟 칸 모두) · 갈래 · 벌의 줄 수(0 은 블록이 한 벌)
struct Row { const char* key; int row, col; char kind; int period; };
const Row kShared[] = {
#include "export/rules/openradioss_refs.inc"
};
// 위 표에 없는 카드(Vol_I R16 의 카드 표). 갈래에 따라 달라지는 칸 —
//   A 에어백의 SIDTYP 대로 · L 유체 결합의 면 종류대로 · E 센서의 ETYPE 대로 · W 힘 센서의 FTYPE 대로 · Y 센서 제어의 TYPE 대로 · D 두 칸 뒤가 PSET 이면 파트 세트 ·
//   U 다음 칸이 1 이면 파트 세트 · X 앞 칸이 PSET 이면 파트 세트 · r 동적 이완의 IDRFLG 대로 · 음수일 때만 — `-` 곡선 · `=` 파트 세트 · `+` 절점 세트
const Row kRows[] = {
    {"*BOUNDARY_FLUX_SET", 0, 0, 's', 2}, {"*BOUNDARY_FLUX_SET", 0, 1, 'p', 2}, {"*BOUNDARY_FLUX_*", 1, 0, 'f', 2},
    {"*BOUNDARY_CONVECTION_SET", 0, 0, 's', 2}, {"*BOUNDARY_CONVECTION_SET", 0, 1, 'p', 2}, {"*BOUNDARY_CONVECTION_*", 1, 0, 'f', 2}, {"*BOUNDARY_CONVECTION_*", 1, 2, 'f', 2},
    {"*BOUNDARY_RADIATION_SET*", 0, 0, 's', 2}, {"*BOUNDARY_RADIATION_SET", 0, 6, 'p', 2}, {"*BOUNDARY_RADIATION_SET", 1, 0, 'f', 2}, {"*BOUNDARY_RADIATION_SET", 1, 2, 'f', 2},
    {"*BOUNDARY_RADIATION_SEGMENT", 1, 0, 'f', 2}, {"*BOUNDARY_RADIATION_SEGMENT", 1, 2, 'f', 2}, {"*BOUNDARY_RADIATION_SET_VF*", 1, 0, 'f', 2}, {"*BOUNDARY_RADIATION_SEGMENT_VF*", 1, 0, 'f', 2},
    {"*BOUNDARY_TEMPERATURE_SET", 0, 0, 'n', 1}, {"*BOUNDARY_TEMPERATURE_*", 0, 1, 'f', 1}, {"*BOUNDARY_SPC_SYMMETRY_PLANE_SET", 0, 1, 'p', 2},
    {"*BOUNDARY_NON_REFLECTING", 0, 0, 's', 1}, {"*BOUNDARY_PRESCRIBED_MOTION_SET_BOX", 0, 0, 'n', 2}, {"*BOUNDARY_PRESCRIBED_MOTION_SET_BOX", 0, 3, 'f', 2}, {"*BOUNDARY_PRESCRIBED_MOTION_SET_BOX", 1, 2, 'f', 2},
    {"*BOUNDARY_PRESCRIBED_MOTION_SET_SEGMENT", 0, 0, 's', 1},
    {"*INITIAL_TEMPERATURE_SET", 0, 0, 'n', 1}, {"*INITIAL_AXIAL_FORCE_BEAM", 0, 0, 'x', 1}, {"*INITIAL_CONTACT_WEAR", 0, 0, 'K', 1},
    {"*INITIAL_STRESS_DEPTH_SET", 0, 0, 'p', 1}, {"*INITIAL_STRESS_DEPTH*", 0, 4, 'f', 1}, {"*INITIAL_STRESS_DEPTH*", 0, 5, 'f', 1}, {"*INITIAL_STRESS_DEPTH*", 0, 6, 'f', 1}, {"*INITIAL_STRESS_SECTION", 0, 3, 'p', 1},
    {"*LOAD_THERMAL_VARIABLE", 0, 0, 'n', 2}, {"*LOAD_THERMAL_VARIABLE", 0, 1, 'n', 2}, {"*LOAD_THERMAL_VARIABLE", 1, 2, 'f', 2}, {"*LOAD_THERMAL_VARIABLE", 1, 5, 'f', 2},
    {"*LOAD_THERMAL_VARIABLE", 1, 6, 'f', 2}, {"*LOAD_THERMAL_VARIABLE", 1, 7, 'f', 2},
    {"*LOAD_THERMAL_CONSTANT", 0, 0, 'n', 2}, {"*LOAD_THERMAL_CONSTANT", 0, 1, 'n', 2},
    {"*LOAD_HEAT_GENERATION_SET_SOLID", 0, 0, 'h', 1}, {"*LOAD_HEAT_GENERATION_SET_SHELL", 0, 0, 'e', 1}, {"*LOAD_HEAT_GENERATION_*", 0, 1, 'f', 1},
    {"*LOAD_HEAT_GENERATION_*", 0, 3, 'f', 1}, {"*LOAD_HEAT_GENERATION_*", 0, 4, 'f', 1}, {"*LOAD_HEAT_GENERATION_*", 0, 5, 'f', 1},
    {"*LOAD_BLAST_SEGMENT_SET", 0, 1, 's', 1}, {"*LOAD_GRAVITY_PART_SET", 0, 0, 'p', 1}, {"*LOAD_NODE_SET_ONCE", 0, 0, 'n', 2}, {"*LOAD_NODE_SET_ONCE", 1, 0, 'f', 2},
    {"*LOAD_BODY_GENERALIZED_SET_NODE", 0, 0, 'n', 2}, {"*LOAD_BODY_GENERALIZED_SET_PART", 0, 0, 'p', 2}, {"*LOAD_BEAM_SET", 0, 0, 'x', 1},
    {"*LOAD_SEGMENT_SET_ANGLE", 0, 1, 's', 1}, {"*LOAD_SEGMENT_SET_ANGLE", 0, 2, 'f', 1}, {"*LOAD_SEGMENT_SET_NONUNIFORM", 0, 0, 's', 0}, {"*LOAD_SEGMENT_SET_NONUNIFORM", 0, 1, 'f', 0},
    {"*LOAD_SEGMENT_NONUNIFORM", 0, 0, 'f', 0},
    {"*DATABASE_CROSS_SECTION_SET", 0, 0, 'n', 1}, {"*DATABASE_CROSS_SECTION_SET", 0, 1, 'h', 1}, {"*DATABASE_CROSS_SECTION_SET", 0, 2, 'x', 1}, {"*DATABASE_CROSS_SECTION_SET", 0, 3, 'e', 1},
    {"*DATABASE_CROSS_SECTION_SET", 0, 4, 't', 1}, {"*DATABASE_CROSS_SECTION_SET", 0, 5, 'x', 1}, {"*DATABASE_CROSS_SECTION_PLANE", 0, 0, 'p', 2},
    {"*DATABASE_NODAL_FORCE_GROUP", 0, 0, 'n', 1}, {"*DATABASE_MASSOUT", 0, 0, 'n', 0}, {"*DATABASE_RECOVER_NODE", 0, 0, 'p', 1}, {"*DATABASE_EXTENT_SSSTAT", 0, -1, 'p', 1},
    {"*DATABASE_BINARY_D3PLOT", 0, 1, 'f', 0}, {"*DATABASE_BINARY_D3PLOT", 0, 4, 'p', 0}, {"*DATABASE_BINARY_D3PLOT", 1, 5, 'p', 0}, {"*DATABASE_BINARY_D3PART", 0, 1, 'f', 0},
    {"*DATABASE_BINARY_D3PART", 0, 4, 'p', 0}, {"*DATABASE_BINARY_D3PART", 1, 0, 'h', 0}, {"*DATABASE_BINARY_D3PART", 1, 1, 'x', 0}, {"*DATABASE_BINARY_D3PART", 1, 2, 'e', 0},
    {"*DATABASE_BINARY_D3PART", 1, 3, 't', 0}, {"*DATABASE_BINARY_D3DRLF", 0, 1, 'f', 0},
    {"*DATABASE_HISTORY_NODE_SET", 0, -1, 'n', 1}, {"*DATABASE_HISTORY_PART_SET", 0, -1, 'p', 1}, {"*DATABASE_HISTORY_SHELL_SET", 0, -1, 'e', 1}, {"*DATABASE_HISTORY_SOLID_SET", 0, -1, 'h', 1},
    {"*DATABASE_HISTORY_TSHELL_SET", 0, -1, 't', 1}, {"*DATABASE_HISTORY_BEAM_SET", 0, -1, 'x', 1}, {"*DATABASE_HISTORY_DISCRETE_SET", 0, -1, 'x', 1}, {"*DATABASE_HISTORY_NODE_SET_LOCAL", 0, 0, 'n', 1},
    {"*SENSOR_DEFINE_NODE_SET", 0, 1, 'n', 1}, {"*SENSOR_DEFINE_NODE_SET", 0, 2, 'n', 1}, {"*SENSOR_DEFINE_ELEMENT_SET", 0, 2, 'E', 1},
    {"*SENSOR_DEFINE_FORCE", 0, 2, 'W', 1}, {"*SENSOR_DEFINE_FORCE_UPDATE", 0, 2, 'W', 2}, {"*SENSOR_CONTROL", 0, 2, 'Y', 0},
    {"*CONTACT_ADD_WEAR", 0, 0, 'K', 0}, {"*CONTACT_AUTO_MOVE", 0, 1, 'K', 1}, {"*CONTACT_AUTO_MOVE", 0, 3, 'f', 1}, {"*CONTACT_EXCLUDE_INTERACTION", 0, 1, 'K', 0},
    {"*DEFINE_FRICTION_SCALING", 0, 1, 'K', 1}, {"*DEFINE_FRICTION_SCALING", 0, 2, 'p', 1}, {"*TERMINATION_CONTACT", 0, 0, 'K', 1},
    {"*TERMINATION_CURVE", 0, 0, 'f', 1}, {"*TERMINATION_DELETED_SHELLS_SET", 0, 0, 'p', 1}, {"*TERMINATION_DELETED_SOLIDS_SET", 0, 0, 'p', 1},
    {"*AIRBAG_*", 0, 0, 'A', 0}, {"*INTERFACE_COMPONENT_SEGMENT", 0, 0, 's', 1}, {"*INTERFACE_COMPONENT_NODE", 0, 0, 'n', 1}, {"*INTERFACE_SPRINGBACK_*", 0, 0, 'p', 0},
    {"*DAMPING_RELATIVE", 0, 3, 'p', 1}, {"*DAMPING_RELATIVE", 0, 5, 'f', 1}, {"*DAMPING_STRUCTURAL", 0, 1, 'f', 1}, {"*DAMPING_PART_MASS_SET", 0, 0, 'p', 0}, {"*DAMPING_PART_STRUCTURAL_SET", 0, 0, 'p', 1},
    {"*CONSTRAINED_SHELL_TO_SOLID", 0, 1, 'n', 1}, {"*CONSTRAINED_LAGRANGE_IN_SOLID*", 0, 0, 'L', 0}, {"*CONSTRAINED_LAGRANGE_IN_SOLID*", 0, 1, 'L', 0},
    {"*DEFORMABLE_TO_RIGID", 0, 0, 'D', 1}, {"*PART_DUPLICATE*", 0, 1, 'X', 1}, {"*PART_ANNEAL_SET", 0, 0, 'p', 1}, {"*PART_MODES", 0, 3, 'n', 0}, {"*SECTION_SHELL", 1, 7, 'n', 0},
    {"*NODE_MERGE_SET", 0, 0, 'n', 1}, {"*NODE_THICKNESS_SET*", 0, 0, 'n', 1}, {"*NODE_THICKNESS_SET*", 0, 2, 'n', 1}, {"*ELEMENT_BLANKING", 0, 0, 'p', 1},
    {"*ELEMENT_SEATBELT_RETRACTOR", 1, 2, 'f', 2}, {"*ELEMENT_SEATBELT_RETRACTOR", 1, 3, 'f', 2}, {"*ELEMENT_SEATBELT_RETRACTOR", 1, 5, 'f', 2}, {"*ELEMENT_SEATBELT_PRETENSIONER", 1, 2, 'f', 2},
    {"*ELEMENT_SEATBELT_SLIPRING", 1, 1, 'f', 0}, {"*ELEMENT_SEATBELT_SLIPRING", 1, 5, 'f', 0}, {"*ELEMENT_SEATBELT_SLIPRING", 1, 6, 'f', 0},
    {"*CONTROL_ACCURACY", 0, 2, 'p', 0}, {"*CONTROL_ADAPTIVE", 0, 6, 'f', 0}, {"*CONTROL_ADAPTIVE", 1, 2, '-', 0}, {"*CONTROL_ADAPTIVE", 2, 7, 'f', 0}, {"*CONTROL_CHECK_SHELL", 0, 0, 'p', 1},
    {"*CONTROL_COARSEN", 0, 3, 'p', 0}, {"*CONTROL_CONTACT", 4, 0, '+', 0}, {"*CONTROL_DYNAMIC_RELAXATION", 1, 0, 'r', 0}, {"*CONTROL_DYNAMIC_RELAXATION", 2, 0, 'r', 0},
    {"*CONTROL_IMPLICIT_AUTO*", 0, 0, '-', 0}, {"*CONTROL_IMPLICIT_AUTO*", 0, 4, '-', 0}, {"*CONTROL_IMPLICIT_BUCKLE", 0, 0, '-', 0}, {"*CONTROL_IMPLICIT_DYNAMICS*", 0, 0, '-', 0},
    {"*CONTROL_IMPLICIT_DYNAMICS*", 1, 0, 'p', 0}, {"*CONTROL_IMPLICIT_EIGENVALUE", 0, 0, '-', 0}, {"*CONTROL_IMPLICIT_GENERAL*", 0, 0, '-', 0}, {"*CONTROL_IMPLICIT_GENERAL*", 0, 4, '=', 0},
    {"*CONTROL_IMPLICIT_MODES*", 0, 0, 'n', 0}, {"*CONTROL_IMPLICIT_MODES*", 0, 1, 'n', 0}, {"*CONTROL_IMPLICIT_MODAL_DYNAMIC", 0, 5, 'n', 0}, {"*CONTROL_IMPLICIT_ROTATIONAL_DYNAMICS", 0, 0, 'U', 0},
    {"*CONTROL_IMPLICIT_ROTATIONAL_DYNAMICS", 0, 2, '-', 0}, {"*CONTROL_IMPLICIT_ROTATIONAL_DYNAMICS", 0, 6, '-', 0}, {"*CONTROL_IMPLICIT_SOLUTION*", 1, 2, '-', 0},
    {"*CONTROL_IMPLICIT_STABILIZATION*", 0, 1, '-', 0}, {"*CONTROL_IMPLICIT_STATIC_CONDENSATION*", 0, 1, 'n', 0}, {"*CONTROL_IMPLICIT_STATIC_CONDENSATION*", 0, 2, 'p', 0},
    {"*CONTROL_MPP_DECOMPOSITION_PARTSET_DISTRIBUTE*", 0, -1, 'p', 1}, {"*CONTROL_SHELL", 2, 0, 'p', 0}, {"*CONTROL_SHELL", 2, 1, 'p', 0}, {"*CONTROL_SHELL", 3, 2, 'p', 0}, {"*CONTROL_SHELL", 3, 5, 'p', 0},
    {"*CONTROL_SHELL", 4, 1, 'p', 0}, {"*CONTROL_SOLID", 0, 4, 'p', 0}, {"*CONTROL_SPOTWELD_BEAM", 0, 0, 'f', 0}, {"*CONTROL_SPOTWELD_BEAM", 0, 1, 'f', 0}, {"*CONTROL_SPOTWELD_BEAM", 0, 2, 'f', 0},
    {"*CONTROL_SPOTWELD_BEAM", 0, 4, 'f', 0}, {"*CONTROL_SPOTWELD_BEAM", 0, 6, 'x', 0}, {"*CONTROL_STEADY_STATE_ROLLING", 0, 1, 'f', 0}, {"*CONTROL_STEADY_STATE_ROLLING", 0, 2, 'f', 0},
    {"*CONTROL_TERMINATION", 0, 4, '-', 0}, {"*CONTROL_THERMAL_SOLVER", 0, 4, '-', 0}, {"*CONTROL_THERMAL_TIMESTEP", 0, 3, '-', 0}, {"*CONTROL_THERMAL_TIMESTEP", 0, 4, '-', 0},
    {"*CONTROL_THERMAL_TIMESTEP", 0, 7, 'f', 0}, {"*CONTROL_TIMESTEP", 0, 1, '-', 0}, {"*CONTROL_TIMESTEP", 0, 5, 'f', 0}, {"*CONTROL_TIMESTEP", 1, 1, 'f', 0}, {"*CONTROL_TIMESTEP", 1, 2, '=', 0},
    {"*RIGIDWALL_FORCE_TRANSDUCER", -2, 0, 'n', 0},
    {"*RIGIDWALL_PLANAR", 0, 0, 'n', 2}, {"*RIGIDWALL_PLANAR", 0, 1, 'n', 2},
    {"*MAT_ELASTIC", 0, 2, '-', 0}, {"*MAT_001", 0, 2, '-', 0}, {"*MAT_VISCOELASTIC", 0, 2, '-', 0}, {"*MAT_VISCOELASTIC", 0, 3, '-', 0}, {"*MAT_VISCOELASTIC", 0, 4, '-', 0}, {"*MAT_VISCOELASTIC", 0, 5, '-', 0},
    {"*MAT_006", 0, 2, '-', 0}, {"*MAT_006", 0, 3, '-', 0}, {"*MAT_006", 0, 4, '-', 0}, {"*MAT_006", 0, 5, '-', 0},
    {"*MAT_THERMAL_*", 0, 2, 'F', 0}, {"*MAT_THERMAL_ISOTROPIC_TD_LC", 1, 0, 'F', 0}, {"*MAT_THERMAL_ISOTROPIC_TD_LC", 1, 1, 'F', 0}, {"*MAT_THERMAL_ORTHOTROPIC_TD_LC", 1, 0, 'F', 0},
    {"*MAT_THERMAL_ORTHOTROPIC_TD_LC", 1, 1, 'F', 0}, {"*MAT_THERMAL_ORTHOTROPIC_TD_LC", 1, 2, 'F', 0}, {"*MAT_THERMAL_ORTHOTROPIC_TD_LC", 1, 3, 'F', 0},
    // 좌표계 · 벡터(axes 로 물을 때만 말한다) — Z 다음 칸(ITYPE)이 2 면 · B 앞 줄의 ELFORM 이 6 이면 · C 첫 칸(CMO)이 음수면 · O 뒤 다섯 칸이 비면(LCO)
    {"*DATABASE_CROSS_SECTION_SET", 0, 6, 'Z', 1}, {"*DATABASE_CROSS_SECTION_PLANE", 1, 5, 'Z', 2}, {"*DATABASE_NODAL_FORCE_GROUP", 0, 1, 'c', 1},
    {"*CONTROL_IMPLICIT_ROTATIONAL_DYNAMICS", 0, 3, 'v', 0}, {"*SECTION_BEAM", 1, 2, 'B', 2},
    {"*MAT_RIGID", 1, 1, 'C', 0}, {"*MAT_RIGID", 2, 0, 'O', 0}, {"*MAT_020", 1, 1, 'C', 0}, {"*MAT_020", 2, 0, 'O', 0},
    {"*MAT_024", 1, 2, 'F', 0}, {"*MAT_024", 1, 3, 'F', 0}, {"*MAT_057", 0, 3, 'F', 0}, {"*MAT_LOW_DENSITY_FOAM", 0, 3, 'F', 0}, {"*MAT_063", 0, 4, 'F', 0}, {"*MAT_CRUSHABLE_FOAM", 0, 4, 'F', 0},
};

bool startsAny(const std::string& kw, const std::vector<const char*>& heads) {
    return std::any_of(heads.begin(), heads.end(), [&](const char* h) { return kw.compare(0, std::strlen(h), h) == 0; });
}
// 세트 · 곡선 번호를 적지 않거나, 적는 칸을 위 표(와 아래 걸음)가 다 읽는 카드(Vol_I R16 에서 칸 설명까지 확인했다) — 나머지는 「모르는 카드」 로도 말한다
bool wholly(const std::string& kw) {
    static const std::vector<const char*> heads = {
        "*KEYWORD", "*TITLE", "*COMMENT", "*PARAMETER", "*INCLUDE", "*END", "*NODE", "*HOURGLASS", "*SET_", "*DEFINE_COORDINATE", "*DEFINE_VECTOR", "*DEFINE_SD_ORIENTATION", "*DEFINE_FUNCTION", "*DEFINE_TABLE",
        "*DEFINE_ELEMENT_DEATH", "*BOUNDARY_SPC_", "*BOUNDARY_FLUX_SE", "*BOUNDARY_CONVECTION_", "*BOUNDARY_RADIATION_SE", "*CONSTRAINED_NODAL_RIGID_BODY", "*CONSTRAINED_EXTRA_NODES_", "*DAMPING_",
        "*DATABASE_HISTORY_", "*DATABASE_CROSS_SECTION_", "*DATABASE_BINARY_D3", "*DATABASE_BINARY_RUNRSF", "*DATABASE_BINARY_INTFOR", "*DATABASE_EXTENT_BINARY", "*DATABASE_EXTENT_INTFOR", "*DATABASE_EXTENT_SSSTAT",
        "*INITIAL_STRESS_", "*INITIAL_STRAIN_", "*INITIAL_FOAM", "*INITIAL_VELOCITY", "*INTERFACE_COMPONENT_", "*INTERFACE_SPRINGBACK_LSDYNA", "*LOAD_BODY_X", "*LOAD_BODY_Y", "*LOAD_BODY_Z", "*LOAD_BODY_R", "*LOAD_BODY_VECTOR", "*LOAD_BODY_PARTS", "*LOAD_BODY_GENERALIZED", "*LOAD_HEAT_GENERATION_", "*SENSOR_SWITCH",
        "*CONTROL_IMPLICIT_AUTO", "*CONTROL_IMPLICIT_DYNAMICS", "*CONTROL_IMPLICIT_GENERAL", "*CONTROL_IMPLICIT_SOLUTION", "*CONTROL_IMPLICIT_STABILIZATION", "*CONTROL_IMPLICIT_STATIC_CONDENSATION",
        "*CONTROL_IMPLICIT_SOLVER", "*CONTROL_IMPLICIT_MODES", "*CONTROL_MPP_IO"};
    static const std::vector<std::string> names = {
        "*DEFINE_BOX", "*DEFINE_BOX_LOCAL", "*DEFINE_CURVE", "*DEFINE_CURVE_DUPLICATE", "*DEFINE_FRICTION", "*DEFINE_FRICTION_SCALING", "*PART", "*PART_INERTIA", "*PART_MOVE", "*PART_ANNEAL_SET", "*PART_ANNEAL", "*PART_MODES",
        "*SECTION_SOLID", "*SECTION_SHELL", "*SECTION_TSHELL", "*SECTION_BEAM", "*SECTION_DISCRETE", "*SECTION_SEATBELT", "*BOUNDARY_TEMPERATURE_SET", "*BOUNDARY_TEMPERATURE_NODE",
        "*BOUNDARY_NON_REFLECTING", "*BOUNDARY_PRESCRIBED_MOTION_NODE", "*BOUNDARY_PRESCRIBED_MOTION_SET", "*BOUNDARY_PRESCRIBED_MOTION_SET_BOX", "*BOUNDARY_PRESCRIBED_MOTION_SET_SEGMENT",
        "*BOUNDARY_PRESCRIBED_MOTION_RIGID", "*BOUNDARY_PRESCRIBED_MOTION_RIGID_LOCAL", "*CONSTRAINED_GENERALIZED_WELD_SPOT", "*CONSTRAINED_RIGID_BODIES", "*CONSTRAINED_NODE_SET", "*CONSTRAINED_INTERPOLATION",
        "*CONSTRAINED_TIED_NODES_FAILURE", "*CONSTRAINED_SHELL_TO_SOLID", "*CONSTRAINED_JOINT_REVOLUTE", "*CONSTRAINED_JOINT_SPHERICAL", "*CONSTRAINED_JOINT_CYLINDRICAL", "*CONSTRAINED_JOINT_PLANAR",
        "*CONSTRAINED_JOINT_UNIVERSAL", "*CONSTRAINED_JOINT_TRANSLATIONAL", "*CONSTRAINED_JOINT_LOCKING", "*DEFORMABLE_TO_RIGID", "*DEFORMABLE_TO_RIGID_AUTOMATIC", "*DEFORMABLE_TO_RIGID_INERTIA",
        "*DATABASE_NODAL_FORCE_GROUP", "*DATABASE_MASSOUT", "*DATABASE_RECOVER_NODE", "*DATABASE_FORMAT", "*INITIAL_TEMPERATURE_SET", "*INITIAL_TEMPERATURE_NODE", "*INITIAL_AXIAL_FORCE_BEAM", "*INITIAL_CONTACT_WEAR",
        "*LOAD_NODE_SET", "*LOAD_NODE_POINT", "*LOAD_NODE_SET_ONCE", "*LOAD_SEGMENT", "*LOAD_SEGMENT_SET", "*LOAD_SEGMENT_SET_ANGLE", "*LOAD_SHELL_SET", "*LOAD_SHELL_ELEMENT", "*LOAD_BEAM_SET", "*LOAD_BEAM_ELEMENT",
        "*LOAD_RIGID_BODY", "*LOAD_GRAVITY_PART", "*LOAD_GRAVITY_PART_SET", "*LOAD_THERMAL_VARIABLE", "*LOAD_THERMAL_CONSTANT", "*LOAD_THERMAL_LOAD_CURVE", "*LOAD_BLAST_SEGMENT_SET", "*LOAD_BLAST_ENHANCED",
        "*RIGIDWALL_PLANAR", "*RIGIDWALL_PLANAR_FINITE", "*RIGIDWALL_PLANAR_MOVING", "*RIGIDWALL_PLANAR_MOVING_FINITE", "*RIGIDWALL_PLANAR_FINITE_MOVING", "*RIGIDWALL_FORCE_TRANSDUCER",
        "*RIGIDWALL_GEOMETRIC_FLAT", "*RIGIDWALL_GEOMETRIC_SPHERE", "*RIGIDWALL_GEOMETRIC_CYLINDER", "*RIGIDWALL_GEOMETRIC_PRISM",
        "*SENSOR_DEFINE_NODE", "*SENSOR_DEFINE_NODE_SET", "*SENSOR_DEFINE_ELEMENT", "*SENSOR_DEFINE_ELEMENT_SET", "*SENSOR_DEFINE_FORCE", "*SENSOR_DEFINE_FORCE_UPDATE", "*SENSOR_DEFINE_CALC-MATH",
        "*TERMINATION_CURVE", "*TERMINATION_CONTACT", "*TERMINATION_NODE", "*TERMINATION_BODY", "*TERMINATION_DELETED_SHELLS", "*TERMINATION_DELETED_SHELLS_SET", "*TERMINATION_DELETED_SOLIDS", "*TERMINATION_DELETED_SOLIDS_SET",
        "*CONTROL_ACCURACY", "*CONTROL_ADAPTIVE", "*CONTROL_BULK_VISCOSITY", "*CONTROL_CHECK_SHELL", "*CONTROL_COARSEN", "*CONTROL_CONTACT", "*CONTROL_CPU", "*CONTROL_DYNAMIC_RELAXATION", "*CONTROL_ENERGY",
        "*CONTROL_HOURGLASS", "*CONTROL_IMPLICIT_BUCKLE", "*CONTROL_IMPLICIT_ROTATIONAL_DYNAMICS", "*CONTROL_IMPLICIT_MODAL_DYNAMIC", "*CONTROL_OUTPUT", "*CONTROL_PARALLEL", "*CONTROL_RIGID", "*CONTROL_SHELL",
        "*CONTROL_SOLID", "*CONTROL_SOLUTION", "*CONTROL_SPOTWELD_BEAM", "*CONTROL_START", "*CONTROL_STEADY_STATE_ROLLING", "*CONTROL_STRUCTURED", "*CONTROL_STRUCTURED_TERM", "*CONTROL_TERMINATION", "*CONTROL_THERMAL_NONLINEAR",
        "*CONTROL_THERMAL_SOLVER", "*CONTROL_THERMAL_TIMESTEP", "*CONTROL_TIMESTEP", "*CONTROL_UNITS", "*CONTROL_MPP_DECOMPOSITION_METHOD", "*CONTROL_MPP_DECOMPOSITION_NUMPROC", "*CONTROL_MPP_DECOMPOSITION_SHOW",
        "*CONTROL_MPP_DECOMPOSITION_AUTOMATIC", "*CONTROL_MPP_DECOMPOSITION_TRANSFORMATION", "*CONTROL_MPP_DECOMPOSITION_PARTSET_DISTRIBUTE"};
    static const std::vector<std::string> mats = {"*MAT_ELASTIC", "*MAT_001", "*MAT_RIGID", "*MAT_020", "*MAT_PLASTIC_KINEMATIC", "*MAT_003", "*MAT_NULL", "*MAT_009", "*MAT_VISCOELASTIC", "*MAT_006",
                                                  "*MAT_ORTHOTROPIC_ELASTIC", "*MAT_002", "*MAT_ANISOTROPIC_ELASTIC", "*MAT_COMPOSITE_DAMAGE", "*MAT_022", "*MAT_JOHNSON_COOK", "*MAT_015", "*MAT_BLATZ-KO_RUBBER", "*MAT_007"};
    if (kw.rfind("*PART_COMPOSITE", 0) == 0) return true;
    return startsAny(kw, heads) || std::find(names.begin(), names.end(), kw) != names.end() || std::find(mats.begin(), mats.end(), kw) != mats.end();
}

bool ends(const std::string& s, const char* t) { const size_t n = std::strlen(t); return s.size() > n && s.compare(s.size() - n, n, t) == 0; }
bool matches(const Row& r, const std::string& kw) { const size_t n = std::strlen(r.key); return r.key[n - 1] == '*' ? kw.compare(0, n - 1, r.key, n - 1) == 0 : kw == r.key; }

// `*SET_NODE_LIST_TITLE` · 옵션 `SET_SHELL` 의 종류
char setKind(const std::string& word) {
    static const std::pair<const char*, char> k[] = {{"NODE", 'n'}, {"PART", 'p'}, {"SEGMENT", 's'}, {"SHELL", 'e'}, {"SOLID", 'h'}, {"TSHELL", 't'}};
    const std::string w = word.substr(0, word.find('_'));
    for (const auto& x : k) if (w == x.first) return x.second;
    return w.rfind("SLD", 0) == 0 ? 'h' : w.rfind("TSH", 0) == 0 ? 't' : 'x';   // SET_SLDIO · SET_SLDF1 … · SET_TSHIO
}
int cellWidth(const std::vector<std::string>& L, size_t kwLine, int fw) { return keywordFieldWidth(L[kwLine], fw) >= 20 ? 20 : 10; }
int whole(const std::vector<std::string>& f, size_t k) { int v = 0; return k < f.size() && cards::flagInt(f[k], v) ? v : 0; }

}  // namespace

bool isSet(char kind) { return std::strchr("npsehtx", kind) != nullptr; }
const char* label(char kind) {
    switch (kind) {
        case 'n': return "절점 세트";
        case 'p': return "파트 세트";
        case 's': return "세그먼트 세트";
        case 'e': return "셸 세트";
        case 'h': return "솔리드 세트";
        case 't': return "두께 셸 세트";
        case 'f': return "곡선";
        case 'S': return "섹션";
        case 'M': return "재질";
        case 'H': return "모래시계";
        case 'T': return "열 재질";
        case 'K': return "접촉";
        default: return "세트";
    }
}

std::vector<Id> defined(const std::vector<std::string>& L, int fw) {
    std::vector<Id> out;
    auto titleAbove = [&](size_t card) {                  // `_TITLE` 블록이면 카드 1 바로 앞의 데이터 줄
        size_t k = card, name = 0;
        while (k > 0 && !cardcut::isKeywordLine(L[--k])) if (!name && !cardcut::isCommentLine(L[k])) name = k;
        return name && cards::titleLines(deckscan::kwBare(deckscan::keywordToken(L[k]))) > 0 ? deckscan::trim(L[name]) : std::string();
    };
    auto above = [&](size_t line) {                       // 그 줄이 든 키워드(_TITLE 을 뗀다)
        while (line > 0 && !cardcut::isKeywordLine(L[line])) --line;
        std::string kw = deckscan::kwBare(deckscan::keywordToken(L[line]));
        if (ends(kw, "_TITLE")) kw.resize(kw.size() - 6);
        return kw;
    };
    for (const auto& [id, at] : ModelAssembler::sectionDefinitionLines(L)) for (size_t line : at) out.push_back({'S', id, line, titleAbove(line), above(line)});
    for (const auto& b : matids::scan(L).blocks) for (const auto& s : b.sets) if (s.mid > 0) out.push_back({'M', s.mid, s.card1, s.first < s.card1 ? deckscan::trim(L[s.first]) : std::string(), above(s.card1)});
    for (const auto& c : ct_parseContacts(L, fw)) if (c.idCid > 0) out.push_back({'K', c.idCid, static_cast<size_t>(std::max(0, c.idLine)), deckscan::trim(c.idTitle), {}});
    for (const auto& b : cardcut::blocks(L)) {
        const size_t first = cards::titleLines(b.kw) > 0 ? 1 : 0;
        const int w = cellWidth(L, b.kwLine, fw);
        auto add = [&](char kind, size_t k, bool named) {
            if (k >= b.data.size()) return;
            const auto f = cardcut::cut(L[b.data[k]], w).f;
            if (kind == 'T' && !named && (f.empty() || f[0].find_first_not_of("0123456789") != std::string::npos)) return;   // 둘째 줄부터는 물성 값(3.8e8)일 수 있다 — 숫자만 적은 칸만 번호로 본다
            const int id = whole(f, 0);
            if (id > 0) out.push_back({kind, id, b.data[k], named && first ? deckscan::trim(L[b.data[k - 1]]) : std::string(), kind == 'f' ? above(b.data[k]) : std::string()});
        };
        if (b.kw.rfind("*SET_", 0) == 0) add(setKind(b.kw.substr(5)), first, true);
        else if (b.kw.rfind("*DEFINE_CURVE", 0) == 0 || b.kw.rfind("*DEFINE_TABLE", 0) == 0 || b.kw.rfind("*DEFINE_FUNCTION", 0) == 0) add('f', first, true);
        else if (b.kw.rfind("*HOURGLASS", 0) == 0) for (size_t k = first; k < b.data.size(); k += first + 1) add('H', k, true);
        else if (cards::isThermalMaterialKeyword(first ? b.kw.substr(0, b.kw.size() - 6) : b.kw)) for (size_t k = first; k < b.data.size(); ++k) add('T', k, k == first);   // 줄 수가 재질마다 달라 줄마다 본다
    }
    return out;
}

void references(const std::vector<std::string>& L, int fw, const std::function<void(const Id&)>& ref, const std::function<void(const cardcut::Block&, bool)>& unknown, bool axes) {
    auto say = [&](char kind, int id, size_t line) { if (id != 0) ref({kind, std::abs(id), line, {}, {}}); };
    // 파트 · 층 파트의 섹션 · 재질 · 모래시계 · 열 재질
    for (const auto& p : part_cards::parts(L)) {
        say('S', p.secid, p.card);
        say('M', p.mid, p.card);
        say('H', p.hgid, p.card);
        say('T', p.tmid, p.card);
        const int w = cellWidth(L, p.kwLine, fw);
        if (!p.layered) {                                 // ADPOPT 가 음수면 요소 크기의 곡선이다
            if (const int v = whole(cardcut::cut(L[p.card], w).f, 6); v < 0) say('f', v, p.card);
            continue;
        }
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(L[p.kwLine]));
        const bool one = kw.find("_LONG") != std::string::npos;   // 한 줄에 한 층 — 다섯째 칸은 PLYID 다
        bool friction = kw.find("_CONTACT") != std::string::npos;  // PID 줄 다음은 FS FD DC VC OPTT … 이다
        for (size_t i = p.card + 1; i <= p.last && i < L.size(); ++i) {
            if (cardcut::isCommentLine(L[i])) continue;
            if (friction) { friction = false; continue; }
            const auto f = cardcut::cut(L[i], w).f;
            for (size_t k = 0; k < (one ? 4u : 8u); k += 4) { say('M', whole(f, k), i); say('T', whole(f, k + 3), i); }
        }
    }
    // 접촉 — 면의 세트 · 마찰 표(FS 2 면 FD) · 켜고 끄는 때의 곡선(DT -9999 면 BT) · 모르타르의 눌림 곡선(SFSA 음수) · Card A 의 LCIDAB
    auto plain = [](const std::string& kw) { return kw.rfind("*CONTACT_ADD_", 0) != 0 && kw.rfind("*CONTACT_AUTO_MOVE", 0) != 0 && kw.rfind("*CONTACT_EXCLUDE_", 0) != 0; };
    for (const auto& c : ct_parseContacts(L, fw)) {
        const std::string kw = c.startLine >= 0 ? deckscan::kwBare(deckscan::keywordToken(L[static_cast<size_t>(c.startLine)])) : std::string();
        if (c.cardLine[0] < 0 || !plain(kw)) continue;
        if (c.cardLine[1] >= 0) {
            const auto two = cardcut::cut(L[static_cast<size_t>(c.cardLine[1])], cellWidth(L, static_cast<size_t>(c.startLine), fw)).f;
            if (whole(two, 0) == 2 && kw.find("_FAILURE") == std::string::npos) say('f', whole(two, 1), static_cast<size_t>(c.cardLine[1]));
            if (whole(two, 7) == -9999) say('f', whole(two, 6), static_cast<size_t>(c.cardLine[1]));
        }
        if (c.cardLine[2] >= 0 && kw.find("_MORTAR") != std::string::npos)
            if (const int v = whole(cardcut::cut(L[static_cast<size_t>(c.cardLine[2])], cellWidth(L, static_cast<size_t>(c.startLine), fw)).f, 0); v < 0) say('f', v, static_cast<size_t>(c.cardLine[2]));
        auto side = [&](int id, int type) { if (const char k = type == 0 ? 's' : type == 1 ? 'e' : type == 2 || type == 6 ? 'p' : type == 4 ? 'n' : '\0') say(k, id, static_cast<size_t>(c.cardLine[0])); };
        side(c.ssid, c.sstyp);
        side(c.msid, c.mstyp);
        if (!c.optLines.empty() && c.optLines[0] >= 0) say('f', whole(cardcut::cut(L[static_cast<size_t>(c.optLines[0])], cellWidth(L, static_cast<size_t>(c.startLine), fw)).f, 2), static_cast<size_t>(c.optLines[0]));
    }
    std::unique_ptr<std::set<std::string>> named;         // 덱이 정의한 변수의 이름 — 쓸 때 한 번 모은다
    const auto params = [&]() -> const std::set<std::string>& {
        if (!named) {
            named = std::make_unique<std::set<std::string>>();
            for (const auto& b : cardcut::blocks(L)) if (b.kw.rfind("*PARAMETER", 0) == 0) newcontacts::eachParam(L, b, [&](const std::string& n, const std::string&) { named->insert(deckscan::upper(n)); });
        }
        return *named;
    };
    std::map<size_t, std::vector<size_t>> stacked;        // 재질 키워드 줄 → 쌓인 재질마다의 카드 1 줄
    for (const auto& b : matids::scan(L).blocks) for (const auto& s : b.sets) stacked[b.keyword].push_back(s.card1);

    for (const auto& b : cardcut::blocks(L)) {
        if (b.data.empty() || b.kw == "*NODE" || (b.kw.rfind("*ELEMENT_", 0) == 0 && b.kw.find("_MASS") == std::string::npos && b.kw.find("_SEATBELT_") == std::string::npos && b.kw != "*ELEMENT_BLANKING")) continue;
        const int w = cellWidth(L, b.kwLine, fw);
        std::string kw = b.kw;
        // 출력 목록의 _ID 는 줄마다 「번호 · 제목」 이다 — 다른 카드의 _ID 처럼 번호 줄이 앞서지 않는다
        const bool listId = ends(kw, "_ID") && (kw.rfind("*DATABASE_HISTORY_", 0) == 0 || kw.rfind("*DATABASE_EXTENT_", 0) == 0);
        const bool titled = cards::titleLines(kw) > 0, withId = ends(kw, "_ID") && !listId;
        if (listId) kw.resize(kw.size() - 3);
        if (titled && ends(kw, "_TITLE")) kw.resize(kw.size() - 6);
        if (withId) kw.resize(kw.size() - 3);
        auto cells = [&](size_t k) { return cardcut::cut(L[b.data[k]], w).f; };
        if (kw.rfind("*SET_", 0) == 0) {                  // 세트를 모으거나 겹치는 세트 · 옵션 SET_… 줄
            const bool add = kw.find("_ADD") != std::string::npos || kw.find("_INTERSECT") != std::string::npos, general = kw.find("_GENERAL") != std::string::npos;
            static const char advanced[] = {'x', 'n', 'e', 'x', 'h', 's', 'x', 't'};   // *SET_NODE_ADD_ADVANCED 의 TYPE — 절점 · 셸 · 보 · 솔리드 · 세그먼트 · 이산 · 두께 셸
            for (size_t k = (titled ? 2 : 1); (add || general) && k < b.data.size(); ++k) {
                const auto f = cells(k);
                std::string opt = general && !f.empty() ? deckscan::upper(f[0]) : std::string();
                if (opt.rfind("DSET_", 0) == 0) opt.erase(0, 1);
                if (general && opt.rfind("SET_", 0) != 0) continue;
                const bool pairs = ends(kw, "_ADVANCED");
                for (size_t q = general ? 1 : 0; q < f.size(); q += pairs ? 2 : 1) {
                    const int type = pairs ? whole(f, q + 1) : 0;
                    say(general ? setKind(opt.substr(4)) : pairs ? advanced[type > 0 && type < 8 ? type : 0] : setKind(kw.substr(5)), whole(f, q), b.data[k]);
                }
            }
            continue;
        }
        if (kw.rfind("*DEFINE_TABLE_", 0) == 0 && kw.back() == 'D') {   // VALUE · 번호 — 스무 칸씩(Vol_I *DEFINE_TABLE_2D). 첫 칸은 값이다
            for (size_t k = titled ? 2 : 1; k < b.data.size(); ++k) say('f', whole(cardcut::cut(L[b.data[k]], 20).f, 1), b.data[k]);
            continue;
        }
        if (kw.rfind("*INITIAL_STR", 0) == 0 && ends(kw, "_SET")) {     // 요소 번호 대신 세트 번호 — 벌의 길이는 요소를 적는 꼴의 정본이 센다
            std::vector<std::string> one{fw >= 20 ? "*KEYWORD LONG=Y" : fw == 10 ? "*KEYWORD I10=Y" : "*KEYWORD", L[b.kwLine]};
            if (const size_t at = deckscan::upper(one[1]).find("_SET"); at != std::string::npos) one[1].erase(at, 4);
            for (size_t li : b.data) one.push_back(L[li]);
            const char kind = kw.find("_SOLID") != std::string::npos ? 'h' : kw.find("_TSHELL") != std::string::npos ? 't' : kw.find("_SHELL") != std::string::npos ? 'e' : 'x';
            std::set<size_t> seen;
            for (const auto& x : idrefs::find(one, fw, [](idrefs::Axis a, int) { return a == idrefs::Axis::Elem; }).refs) if (x.line >= 2 && seen.insert(x.line).second) say(kind, x.value, b.data[x.line - 2]);
            if (seen.empty()) say(kind, whole(cells(0), 0), b.data[0]);
            continue;
        }
        if (kw.rfind("*ELEMENT_MASS_", 0) == 0) {         // 요소 카드의 폭이다 — 번호는 정수 칸(8), 질량은 실수 칸(16)
            const size_t i = static_cast<size_t>(keywordFieldWidth(L[b.kwLine], fw)), r = static_cast<size_t>(realFieldWidth(static_cast<int>(i)));
            for (size_t li : b.data) {
                const auto comma = cards::commaCard(L[li]) ? cardcut::cut(L[li], w).f : std::vector<std::string>();
                auto cell = [&](size_t at, size_t q) { return comma.empty() ? whole({at < L[li].size() ? deckscan::trim(L[li].substr(at, i)) : std::string()}, 0) : whole(comma, q); };
                if (kw == "*ELEMENT_MASS_NODE_SET") say('n', cell(i, 1), li);
                if (kw.rfind("*ELEMENT_MASS_PART", 0) == 0) say('f', cell(i + 2 * r, 3), li);
                if (kw == "*ELEMENT_MASS_PART_SET") say('p', cell(0, 0), li);
            }
            continue;
        }
        if (kw == "*PART_MOVE") {                         // PID(8) XMOV YMOV ZMOV(16) CID IFSET(8) — IFSET 1 이면 PID 가 파트 세트다
            for (size_t li : b.data) {
                std::vector<std::string> f;
                if (cards::commaCard(L[li])) f = cells(static_cast<size_t>(std::find(b.data.begin(), b.data.end(), li) - b.data.begin()));
                else for (const auto& [at, n] : {std::pair<size_t, size_t>{0, 8}, {8, 16}, {24, 16}, {40, 16}, {56, 8}, {64, 8}}) f.push_back(at < L[li].size() ? deckscan::trim(L[li].substr(at, n)) : std::string());
                if (whole(f, 5) == 1) say('p', whole(f, 0), li);
            }
            continue;
        }
        if (kw == "*DEFORMABLE_TO_RIGID_AUTOMATIC") {     // 카드 둘 뒤에 D2R 줄(PID LRB PTYPE) · R2D 줄(PID PTYPE)
            const auto two = b.data.size() > 1 ? cells(1) : std::vector<std::string>();
            const size_t d2r = static_cast<size_t>(std::max(0, whole(two, 4)));
            for (size_t k = 2; k < b.data.size(); ++k) { const auto f = cells(k); const size_t q = k - 2 < d2r ? 2 : 1; if (q < f.size() && deckscan::upper(f[q]) == "PSET") say('p', whole(f, 0), b.data[k]); }
            continue;
        }
        if (matids::isMidKeyedAddOn(b.kw)) say('M', whole(cells(titled && b.data.size() > 1 ? 1 : 0), 0), b.data[titled && b.data.size() > 1 ? 1 : 0]);
        bool known = wholly(kw), matched = false;
        if (kw.rfind("*CONTACT", 0) == 0 && plain(kw)) {  // 위에서 읽은 칸 밖에 곡선을 적는 덧카드가 있는 꼴 · 카드 차례가 다른 꼴
            static const std::vector<const char*> usual = {"*CONTACT_AUTOMATIC_", "*CONTACT_TIED_", "*CONTACT_SURFACE_TO_SURFACE", "*CONTACT_NODES_TO_SURFACE", "*CONTACT_SINGLE_SURFACE", "*CONTACT_ERODING_", "*CONTACT_FORCE_TRANSDUCER", "*CONTACT_TIEBREAK_", "*CONTACT_SPOTWELD", "*CONTACT_ONE_WAY_"};
            known = startsAny(kw, usual);
            const bool more = [&] { for (const char* o : {"INTERFERENCE", "DRAWBEAD", "THERMAL", "FRICTION", "TIEBREAK", "DAMPING", "LUBRICATION", "USER", "WELD", "COMPOSITE"}) if (kw.find(o) != std::string::npos) return true; return false; }();
            if (unknown && (!known || more)) unknown(b, known);
            continue;
        }
        // 곡선 칸을 이미 아는 카드(하중 · 감쇠 · 출력 …)
        std::vector<std::vector<std::string>> text;
        for (size_t k = 0; k < b.data.size(); ++k) text.push_back(cells(k));
        const auto cellKind = [&](size_t row, size_t k) {   // 번호 줄을 가릴 때의 칸 갈래
            const std::string s = k < text[row].size() ? text[row][k] : std::string();
            double v = 0;
            if (s.empty()) return IdCell::Blank;
            if (cards::wholeReal(s, v)) return IdCell::Number;
            const size_t at = s[0] == '-' || s[0] == '+' ? 1 : 0;
            if (at < s.size() && s[at] == '<') return IdCell::Known;
            if (at >= s.size() || s[at] != '&' || s.find(' ') != std::string::npos) return IdCell::Text;
            return params().count(deckscan::upper(s.substr(at + 1))) ? IdCell::Known : IdCell::Unknown;
        };
        std::vector<std::string> curves;
        const bool counted = bat::curveCells(b.kw, text, curves);
        if (counted) {
            known = known || kw.rfind("*DATABASE_", 0) == 0;
            for (const auto& c : curves) {
                int v = 0;
                if (!cards::flagInt(c, v) || v == 0) continue;
                for (size_t k = 0; k < text.size(); ++k) if (std::find(text[k].begin(), text[k].end(), c) != text[k].end()) { say('f', v, b.data[k]); break; }
            }
        }
        const bool spc = kw.rfind("*BOUNDARY_SPC_", 0) == 0, motion = kw.rfind("*BOUNDARY_PRESCRIBED_MOTION", 0) == 0, nodal = kw.rfind("*CONSTRAINED_NODAL_RIGID_BODY", 0) == 0;
        const bool birth = ends(kw, "_BIRTH_DEATH");
        if (birth) kw.resize(kw.size() - 12);
        auto rows = [&](const Row* from, const Row* to, bool shared) {
            for (const Row* r = from; r != to; ++r) {
                if (!matches(*r, kw)) continue;
                matched = true;
                if (shared && counted && (r->kind == 'f' || r->kind == 'F')) continue;   // 덧카드까지 세는 위 표가 이미 읽었다
                auto cell = [&](size_t k, const std::vector<std::string>& f, size_t q) {
                    const int v = whole(f, q);
                    char kind = r->kind == 'F' ? 'f' : r->kind;
                    if (kind == 'g') { const int t = whole(f, 1); kind = t == 1 ? 'p' : t == 3 ? 'n' : 0; }                                          // 초기 속도의 STYP
                    else if (kind == 'i') kind = whole(text[titled ? 1 : 0], 4) == 1 ? 'n' : 0;                                                     // 보간 구속의 ITYP
                    else if (kind == 'y') kind = r->col + 6 < static_cast<int>(f.size()) && deckscan::upper(f[static_cast<size_t>(r->col) + 6]) == "PSET" ? 'p' : 0;   // 마찰표의 PTYPE
                    else if (kind == 'A') kind = whole(f, 1) == 0 ? 's' : 'p';
                    else if (kind == 'L') { const int t = whole(f, q + 2); kind = t == 0 ? 'p' : t == 2 ? 's' : 0; }
                    else if (kind == 'E') { const std::string t = f.size() > 1 ? deckscan::upper(f[1]) : std::string(); kind = t == "SHELL" ? 'e' : t == "SOLID" ? 'h' : t == "TSHELL" ? 't' : 'x'; }
                    else if (kind == '-') kind = v < 0 ? 'f' : 0;
                    else if (kind == '=') kind = v < 0 ? 'p' : 0;
                    else if (kind == '+') kind = v < 0 ? 'n' : 0;
                    else if (kind == 'D') kind = q + 2 < f.size() && deckscan::upper(f[q + 2]) == "PSET" ? 'p' : 0;
                    else if (kind == 'X') kind = q > 0 && deckscan::upper(f[q - 1]) == "PSET" ? 'p' : 0;
                    else if (kind == 'U') kind = whole(f, q + 1) == 1 ? 'p' : 0;
                    else if (kind == 'r') { const int how = std::abs(whole(text[0], 7)); kind = (r->row == 1 && (how == 3 || how == 6)) || (r->row == 2 && how == 2) ? 'p' : 0; }
                    else if (kind == 'W') kind = f.size() > 1 && deckscan::upper(f[1]) == "CONTACT" ? 'K' : 0;
                    else if (kind == 'Y') { const std::string t = f.size() > 1 ? deckscan::upper(f[1]) : std::string(); kind = t == "CONTACT" ? 'K' : t == "CURVE" ? 'f' : 0; }
                    else if (kind == 'Z') kind = whole(f, q + 1) == 2 ? 'c' : 0;
                    else if (kind == 'B') kind = k > 0 && whole(text[k - 1], 1) == 6 ? 'c' : 0;
                    else if (kind == 'C') kind = whole(f, 0) < 0 ? 'c' : 0;
                    else if (kind == 'O') { kind = 'c'; for (size_t o = 1; o < 6; ++o) if (double x = 0; o < f.size() && !f[o].empty() && !(cards::wholeReal(f[o], x) && x == 0)) kind = 0; }
                    // 벡터는 DOF 4 · 8 일 때만 쓴다 · 아래 둘은 표의 줄이 아닌 카드다
                    if (kind == 'v' && motion && std::abs(whole(f, 1)) != 4 && std::abs(whole(f, 1)) != 8) kind = 0;
                    if (kind == 'c' && (kw.find("_SYMMETRY_PLANE") != std::string::npos || ends(kw, "_ONCE"))) kind = 0;
                    if (kind && (isSet(kind) || kind == 'f' || kind == 'K' || (axes && (kind == 'c' || kind == 'v')))) say(kind, v == 0 && nodal && kind == 'n' ? whole(f, 0) : v, b.data[k]);                 // NSID 0 은 PID 가 세트 번호다
                };
                auto line = [&](size_t k) {
                    if (k >= text.size()) return;
                    const auto& f = text[k];
                    if (r->col >= 0) cell(k, f, static_cast<size_t>(r->col));
                    else for (size_t q = 0; q < (listId ? std::min<size_t>(1, f.size()) : f.size()); ++q) cell(k, f, q);
                };
                const auto sets = stacked.find(b.kwLine);
                if (sets != stacked.end()) {              // 쌓인 재질마다
                    for (size_t card1 : sets->second) line(static_cast<size_t>(std::find(b.data.begin(), b.data.end(), card1) - b.data.begin()) + static_cast<size_t>(std::max(0, r->row)));
                    continue;
                }
                size_t k = titled ? 1 : 0;
                if (r->period == 0) {
                    if (withId) ++k;
                    if (r->row < 0) for (k += static_cast<size_t>(-r->row); k < text.size(); ++k) line(k);
                    else line(k + static_cast<size_t>(r->row));
                    continue;
                }
                if (nodal && b.kw != "*CONSTRAINED_NODAL_RIGID_BODY") {   // 옵션이 붙으면 줄 수가 달라 첫 정의만 본다 — 쌓은 나머지는 모르는 줄로 말한다
                    k += withId ? 1 : 0;
                    line(k);
                    if (text.size() > k + 1 + (kw.find("_SPC") != std::string::npos ? 1 : 0) + (kw.find("_OVERRIDE") != std::string::npos ? 1 : 0) + (kw.find("_INERTIA") != std::string::npos ? 4 : 0)) known = false;
                    continue;
                }
                const auto span = [&](size_t at) {
                    const auto& f = text[at];
                    return static_cast<size_t>(r->period) + (spc && birth ? 1 : 0) + (motion && ((std::abs(whole(f, 1)) >= 9 && std::abs(whole(f, 1)) <= 11) || whole(f, 2) == 4) ? 1 : 0);
                };
                const auto ids = withId ? idRows(b.kw, text, cellKind, span) : std::set<size_t>();   // 벌마다 하나거나 블록에 하나다 — 하나뿐인 블록의 둘째 카드를 번호 줄로 건너뛰었다(2026-12-26)
                while (k < text.size()) {
                    if (ids.count(k) && ++k == text.size()) break;
                    line(k + static_cast<size_t>(std::max(0, r->row)));
                    k += span(k);
                }
            }
        };
        rows(std::begin(kShared), std::end(kShared), true);
        rows(std::begin(kRows), std::end(kRows), false);
        const bool material = kw.rfind("*MAT_", 0) == 0;
        if (!known && !(material && matched) && unknown) unknown(b, material);
    }
}

}  // namespace cardids
}  // namespace KooRemapper
