#pragma once
// =============================================================
// BatteryConfig.h — Configuration structs for battery command
// =============================================================
// All physical units: t/mm/s  (stress = MPa, force = N, mass = ton)
// =============================================================

#include <string>
#include <vector>

// Knowledge graph (lat.md):
//   @lat: [[modules/battery]]

// ── Layer type indices (used for PID calculation) ──────────────
enum BatteryLayerType {
    LT_AL   = 1,   // Al current collector (SHELL)
    LT_CAT  = 2,   // NMC cathode         (SOLID Phase1, TSHELL Phase2)
    LT_SEP  = 3,   // PE separator        (SHELL)
    LT_ANO  = 4,   // Graphite anode      (SOLID Phase1, TSHELL Phase2)
    LT_CU   = 5,   // Cu current collector (SHELL)
    LT_CUAL = 6    // Cu+Al composite CC  (SOLID, merge_cc mode only)
};

// ── Cell geometry ──────────────────────────────────────────────
struct BatteryCellGeometry {
    double cellWidth    = 66.4;   // mm (x-direction)
    double cellHeight   = 89.8;   // mm (y-direction)
    int    nUnitCells   = 11;     // number of unit cells stacked in Z
    double capacity     = 0.0;    // Ah → auto-compute nUnitCells if > 0
    double arealCap     = 3.0;    // mAh/cm² per side (used with capacity)
};

// ── Layer thicknesses ──────────────────────────────────────────
struct BatteryLayerThickness {
    double alCC       = 0.012;   // mm  Al current collector foil
    double cathode    = 0.065;   // mm  NMC half-coating (×2 = solid height 0.130)
    double separator  = 0.020;   // mm  PE separator
    double anode      = 0.070;   // mm  Graphite half-coating (×2 = solid height 0.140)
    double cuCC       = 0.008;   // mm  Cu current collector foil
    double sepOverhang = 0.3;    // mm  Separator overhang beyond electrode edges (each side)
    double pouch      = 0.153;   // mm  Pouch laminate (each face)
    double buffer     = 0.200;   // mm  Electrolyte buffer between pouch and jellyroll
};

// ── Material: Al / Cu current collectors (MAT_JOHNSON_COOK, MID 1/5) ──
struct BatteryMatCC {
    std::string name = "Al1050";  // written to *MAT_XXX_TITLE
    double rho    = 2.70e-9;   // ton/mm³
    double G      = 26923.0;   // shear modulus MPa
    double E      = 69000.0;   // Young's modulus MPa
    double nu     = 0.33;
    double A      = 70.0;      // JC yield stress MPa
    double B      = 110.0;
    double N      = 0.18;      // hardening exponent
    double C      = 0.014;     // strain rate
    double M      = 1.0;       // thermal softening
    double TM     = 933.0;     // melt temp K
    double TR     = 298.15;    // room temp K
    double CP     = 903.0e6;   // specific heat mJ/ton·K
    double cond   = 237.0;     // W/m·K (thermal, Phase 2)
    bool elasticGiven = false; // YAML 이 E 나 nu 를 주었다 — 그러면 G 는 E / 2(1 + nu) 다(설정을 다 읽은 뒤)
};

struct BatteryMatCu : public BatteryMatCC {
    BatteryMatCu() {
        name = "Cu_Foil";
        rho  = 8.96e-9;
        G    = 41791.0;
        E    = 110000.0;
        nu   = 0.34;
        A    = 90.0;
        B    = 292.0;
        N    = 0.31;
        C    = 0.025;
        M    = 1.09;
        TM   = 1357.0;
        CP   = 385.0e6;
        cond = 401.0;
    }
};

// ── Material: CuAl composite CC (MID=9, merge_cc mode) ───────
// Weighted average by volume — 섞은 솔리드의 두께가 cu_cc + al_cc 라 구리의 몫 f 는 두께의 비다(기본 두께 0.008 · 0.012 면 Cu 40% + Al 60%)
struct BatteryMatCuAl : public BatteryMatCC {
    BatteryMatCuAl() { mix(BatteryMatCu(), BatteryMatCC(), 0.4); }
    // 설정을 다 읽은 뒤 준 물성과 두께로 다시 섞는다 — 예전엔 materials.al_cc · cu_cc 의 값(2026-12-23)도, 준 두께(2026-12-26 — 늘 0.4 : 0.6)도 닿지 않았다
    void mix(const BatteryMatCC& cu, const BatteryMatCC& al, double f) {
        const double g = 1.0 - f;
        rho  = f*cu.rho  + g*al.rho;    // ~5.206e-9 ton/mm³ (f 0.4 일 때 — 아래도)
        E    = f*cu.E    + g*al.E;      // 85400 MPa
        nu   = f*cu.nu   + g*al.nu;     // 0.334
        G    = E / (2.0*(1.0+nu));
        A    = f*cu.A    + g*al.A;      // 78 MPa
        B    = f*cu.B    + g*al.B;      // 182.8 MPa
        N    = f*cu.N    + g*al.N;      // 0.232
        C    = f*cu.C    + g*al.C;      // 0.0184
        M    = f*cu.M    + g*al.M;      // 1.036
        TM   = std::min(cu.TM, al.TM);  // lower melt point (Al limited)
        CP   = f*cu.CP   + g*al.CP;     // 695.8e6 mJ/ton·K
        cond = f*cu.cond + g*al.cond;   // 302.6 W/m·K
    }
};

// ── Material: NMC Cathode (MID=2) ─────────────────────────────
struct BatteryMatCathode {
    std::string name  = "NMC_Cathode";
    double rho        = 2.50e-9;
    // Phase 1: MAT_VISCOELASTIC (MAT_076)
    double G0         = 307.7;     // MPa
    double Ginf       = 269.2;     // MPa
    double beta       = 1000.0;    // decay constant 1/s
    double bulk       = 666.0;     // bulk modulus MPa
    // Phase 2: MAT_ELASTIC (TSHELL constraint)
    double E_elas     = 800.0;
    double nu_elas    = 0.30;
    // Thermal (Phase 2)
    double cond       = 1.0;       // W/m·K
    double CP         = 1040.0e6;  // mJ/ton·K
    double cte        = 0.015;     // intercalation strain per unit SOC
};

// ── Material: Graphite Anode (MID=4) ──────────────────────────
struct BatteryMatAnode {
    std::string name  = "Graphite_Anode";
    double rho        = 1.60e-9;
    // Phase 1: MAT_VISCOELASTIC
    double G0         = 192.3;
    double Ginf       = 168.3;
    double beta       = 800.0;
    double bulk       = 416.0;
    // Phase 2: MAT_ELASTIC
    double E_elas     = 500.0;
    double nu_elas    = 0.25;
    // Thermal (Phase 2)
    double cond       = 5.0;
    double CP         = 700.0e6;
    double cte        = 0.035;     // intercalation strain per unit SOC
};

// ── Material: PE Separator (MID=3, MAT_024 PLP) ───────────────
struct BatteryMatSep {
    std::string name = "PE_Separator";
    double rho  = 0.90e-9;
    double E    = 3000.0;
    double nu   = 0.35;
    double cond = 0.16;
    double CP   = 1700.0e6;
};

// ── Material: Pouch (MID=6, MAT_024 PLP) ─────────────────────
struct BatteryMatPouch {
    std::string name = "Al_Pouch_Laminate";
    double rho  = 2.70e-9;
    double E    = 69000.0;
    double nu   = 0.33;
    double cond = 1.0;
    double CP   = 903.0e6;
};

// ── Material: Electrolyte (MID=8) ─────────────────────────────
struct BatteryMatElectrolyte {
    double rho          = 1.20e-9;
    double bulkStacked  = 1.0;     // MPa
    double bulkWound    = 600.0;
};

// ── Contact parameters ─────────────────────────────────────────
struct BatteryContactParams {
    int    soft        = 1;       // 읽기만 — 쓰개는 SOFT 를 접촉마다 정한다(면 대 면 1 · 셀 자기 접촉 2 · L-17). 적으면 [WARN](3차 6판)
    bool   softGiven   = false;   // 설정에 soft 를 적었나 — [WARN] 을 낸다
    double sofscl_base = 0.001;   // base for tier -1 (5mm mesh)
    double sofscl_pow  = 2.0;     // scaling power
    double sst_ext     = 0.05;    // mm  external contact shell thickness
    double sst_self    = 0.01;    // mm  self-contact shell thickness
    int    depth       = 5;       // 자동 접촉 Card A 의 DEPTH(3차 6판 · 사용자 결정 — 예전엔 읽기만 하고 늘 5)
    std::string depthText;        // 설정에 적은 글자 그대로 — 정수 0 이상인지 buildBatteryDeck 이 잰다(비면 안 적은 것)
    double maxpar      = 1.025;
    double sbopt       = 2.0;
};

// ── Swelling parameters (Phase 2) ─────────────────────────────
struct BatterySwellingParams {
    bool   enabled      = false;
    bool   enabledSet   = false;   // 설정에 swelling.enabled 를 적었나 — 적었으면 그 값이 이긴다(phase 2 · swell 의 자동 켜기보다 · 2026-12-03)
    double soc          = 0.8;     // state of charge snapshot (0–1)
    double graphiteCte  = 0.035;   // override mat anode cte
    double nmcCte       = 0.015;   // override mat cathode cte
    bool   seiEnabled   = false;
    double seiPreExp    = 1.5e-6;
    double seiEa        = 40000.0;
};

// ── Pouch geometry (fillet + side buffer) ─────────────────────
struct BatteryPouchParams {
    double rFillet     = 2.0;   // mm  vertical corner fillet radius
    int    nFilletSegs = 3;     // arc segments per fillet quadrant
    double bufX        = 0.5;   // mm  side electrolyte buffer in X
    double bufY        = 0.5;   // mm  side electrolyte buffer in Y
    bool   domeCap     = false; // curved top/bottom fill (flat otherwise)
};

// ── Tab geometry ───────────────────────────────────────────────
struct BatteryTabParams {
    double width      = 10.0;   // mm  X extent
    double height     = 8.0;    // mm  Y protrusion from cell edge
    double posXCenter = 17.5;   // mm  positive (Al) tab X center
    double negXCenter = 52.5;   // mm  negative (Cu) tab X center
};

// ── PCM board geometry ─────────────────────────────────────────
struct BatteryPcmParams {
    double width     = 20.0;   // mm  X extent (auto: neg_center+w/2 - pos_center+w/2)
    double height    = 3.0;    // mm  Y protrusion beyond tab tip
    double thickness = 1.0;    // mm  Z thickness
};

// ── Indenter geometry ──────────────────────────────────────────
struct BatteryIndenterParams {
    // mode=dent (flat disk punch, hits top face from above)
    double radius  = 4.0;   // mm  punch radius (Ø8mm)
    double height  = 3.0;   // mm  punch thickness in Z
    double offset  = 0.0;   // mm  처음 틈 — offsetGiven 일 때만 쓴다(batteryIndenterGap)
    bool   offsetGiven = false;
    double cx      = -1.0;  // mm  punch center X (-1 = auto: cell center)
    double cy      = -1.0;  // mm  punch center Y (-1 = auto: cell center)
    int    nCirc   = 16;    // circumferential segments
    int    nRadial = 3;     // radial layers

    // mode=side (cylinder or nail hits +X face along Y-axis)
    std::string type         = "cylinder"; // "cylinder" | "nail"
    double length            = 80.0;   // mm  cylinder/nail axial length (Y-dir)
    double nailTipLength     = 3.0;    // mm  cone section length
    double nailTipRadius     = 0.5;    // mm  tip radius (sharp end)
    double nailShaftRadius   = 1.5;    // mm  shaft radius
};

// ── Ground plate ───────────────────────────────────────────────
struct BatteryGroundPlate {
    double thickness = 5.0;    // mm
    double gap       = 0.1;    // mm  gap between the outer face of the pouch and plate top(2026-12-28 · 사용자 결정 — 전엔 1.0 이라 기본 압입이 바닥판에 닿기 전에 끝났다)
    double margin    = 10.0;   // mm  extra beyond cell edge
    int    nX        = 4;      // element count in X
    int    nY        = 4;      // element count in Y
};

// ── Batch generation ───────────────────────────────────────────
struct BatteryBatch {
    std::vector<double> tiers;       // empty → single tier from cfg.tier
    std::vector<std::string> modelTypes;  // "stacked","wound"
    std::vector<int>    phases;      // 1, 2
    // Per-phase mode overrides (parallel to phases list)
    // e.g. phase_modes: [swell, dent]  →  phase 1 uses "swell", phase 2 uses "dent"
    // 그 판의 고정구는 그 판의 mode 와 사용자가 적은 값에서 다시 셈한다(generateBatch · 3차 6판) — swell · bare 판은 압입자 · 바닥판만 뺀다
    std::vector<std::string> phaseModes;
};

// ── Top-level config ───────────────────────────────────────────
struct BatteryConfig {
    // ── Output ──────────────────────────────────────────────
    std::string output     = "battery";   // output prefix
    std::vector<std::string> warnings;    // 읽다 본 모르는 키(D12 — 경고 한 줄씩 · rc 그대로) — 부르는 쪽이 낸다
    std::string modelType  = "stacked";   // stacked | wound
    // batch 에 모델 종류가 둘 이상이면 종류를 덱 이름에 넣는다 — <output>_<model_type><tier>_phase{1|2}.k(2026-11-07 · 사용자 결정).
    // 하나뿐이면(배치가 아니어도) 예전 이름 <output><tier>_phase{1|2}.k 그대로다
    bool        nameWithModelType = false;
    double      tier       = 0.0;         // -1, 0, 0.5, 1, 2
    int         phase      = 1;           // 1 | 2
    std::string mode       = "dent";      // dent | side | bare | swell

    // ── Cell ────────────────────────────────────────────────
    BatteryCellGeometry     geo;
    BatteryLayerThickness   thick;

    // ── Materials ───────────────────────────────────────────
    BatteryMatCC            matAl;
    BatteryMatCu            matCu;
    BatteryMatCuAl          matCuAl;   // merge_cc composite
    BatteryMatCathode       matCat;
    BatteryMatAnode         matAno;
    BatteryMatSep           matSep;
    BatteryMatPouch         matPouch;
    BatteryMatElectrolyte   matElyte;

    // ── Contact ─────────────────────────────────────────────
    BatteryContactParams    contact;

    // ── Loading ─────────────────────────────────────────────
    double  displacement    = -1.1;    // mm (negative = indentation)
    double  rampTime        = 0.005;   // s
    bool    hold            = true;    // maintain peak displacement
    double  plateGap        = 0.1;     // mm 셀 바깥 면과 압입자의 처음 틈(indenter.offset 을 적으면 그 값이 이긴다 — batteryIndenterGap)
    bool    plateGapGiven   = false;

    // ── Pouch / Tab / PCM ────────────────────────────────────
    BatteryPouchParams      pouch;
    BatteryTabParams        tabs;
    BatteryPcmParams        pcm;
    bool                    noPcm       = false;   // skip tabs + PCM
    bool                    noImpactor  = false;   // skip impactor + ground plate

    // ── Indenter / plate ─────────────────────────────────────
    BatteryIndenterParams   indenter;
    BatteryGroundPlate      plate;

    // ── Phase 2 swelling ─────────────────────────────────────
    BatterySwellingParams   swelling;

    // ── Element type modes ───────────────────────────────────
    bool  allShell       = false;  // electrodes as SHELL (no TSHELL)
    bool  solidElectrode = false;  // electrodes as ELEMENT_SOLID (Phase 3 EM)
    int   solidElform    = 1;     // wound solid electrode ELFORM (1=reduced, 2=full)
    bool  mergeCc        = false;  // Cu+Al composite CC at UC boundaries

    // ── Fixture control ──────────────────────────────────────
    bool  coreFill       = false;  // fill inner core void with electrolyte solid
    bool  noThermal      = false;  // force TMID=0 (pure mechanical)
    bool  noFixture      = false;  // skip PCM + impactor + ground + tabs
    // 설정에 사용자가 적은 no_fixture · no_pcm · no_impactor — mode 에서 셈한 값을 더하기 전(3차 6판). batch.phase_modes 가 정한 판은
    // 이것과 그 판의 mode 에서 고정구를 다시 셈한다
    bool  userNoFixture  = false;
    bool  userNoPcm      = false;
    bool  userNoImpactor = false;

    // ── Pouch pre-tension ────────────────────────────────────
    double pouchExpandRatio = 0.0; // biaxial strain → INITIAL_STRESS_SHELL

    // ── EM RANDLES isopotential node sets ────────────────────
    bool  emRandles = false;  // write SID 201/202 (Al_CC outer / Cu_CC outer)

    // ── Airbag fill ──────────────────────────────────────────
    bool  airbagFill  = false;    // AIRBAG_LINEAR_FLUID cavity

    // ── Control ──────────────────────────────────────────────
    double terminationTime  = 0.005;   // s
    double tssfac           = 0.90;
    double dt2ms            = 0.0;

    // ── Bare mode (DR + external pressure) ───────────────────
    double externalPressure = 5.0;    // MPa  pouch face load
    double drTolerance      = 1.0e-4; // KE/IE convergence criterion
    double drEndtim         = 100.0;  // DR pseudo-time (arbitrary units)
    double drFactor         = 0.95;   // per-cycle KE damping (0.95 = 5%/cycle)
    int    drNrcyck         = 5000;   // convergence check interval
    double pouchGap         = 0.0;    // mm initial gap pouch↔jellyroll (bare)
    bool   coreVoid         = false;  // wound: leave mandrel core empty

    // ── Output ──────────────────────────────────────────────
    double outputInterval   = 2.5e-4;  // s

    // ── Phase chaining ──────────────────────────────────────
    bool        useDynain   = false;   // phase 2: *INCLUDE_DYNAIN from phase 1 output
    std::string dynainFile  = "";      // explicit dynain path (auto if empty)
    bool        swellHeld   = false;   // batch 사슬의 앞 판이 이미 부풀렸다 — 온도를 1 로 붙들고 다시 올리지 않는다(generateBatch 가 정한다)

    // ── Batch ───────────────────────────────────────────────
    BatteryBatch  batch;

    // ── Wound-only ──────────────────────────────────────────
    bool   woundFlat        = true;   // flat (non-conformal) vs Archimedean spiral
    double woundFlatRatio   = 1.0;    // arc x-radius = h * ratio (1.0=semicircle, 0.3=flat)
    int    woundNWinds      = 15;     // number of windings
    double woundMandrel     = 1.5;    // mandrel inner radius mm (spiral mode only)
    double woundMeshSizePath = 0.0;   // 0 = auto (meshSize * 0.8)

    // ── Auto-sizing ─────────────────────────────────────────
    double targetThickness  = 0.0;   // mm → auto-compute n_winds (wound) or n_unit_cells (stacked)

    // ── Debug / contact ─────────────────────────────────────
    double layerGapFrac     = 0.0;   // inter-winding gap = unitCell * frac (flat wound only)
};

// Helper: mesh size for a given tier
inline double batteryMeshSize(double tier) {
    if (tier <= -1.0) return 5.0;
    if (tier <   0.3) return 2.5;
    if (tier <   0.8) return 1.5;
    if (tier <   1.3) return 1.0;
    return 0.5;  // tier 2
}

// Helper: SOFSCL for a given mesh size
inline double batterySofscl(double meshSize,
                             double base = 0.001, double refSize = 5.0,
                             double power = 2.0) {
    double ratio = refSize / meshSize;
    double result = base;
    for (int i = 0; i < (int)power; ++i) result *= ratio;
    return result;
}

// Helper: output filename suffix for tier
inline std::string batteryTierSuffix(double tier) {
    if (tier <= -1.0) return "_tier-1";
    if (tier <   0.3) return "_tier0";
    if (tier <   0.8) return "_tier0_5";
    if (tier <   1.3) return "_tier1";
    return "_tier2";
}

// 압입자 · 바닥판을 짓는가(2026-12-03 · B11) — mode 가 dent · side 이고 no_impactor 가 아닐 때(bare · swell 은 no_fixture 를 거쳐 늘
// no_impactor). 짓지 않으면 그 PART · 압입자 접촉 · 세트를 쓰지 않는다 — 예전 적층 no_impactor 덱은 요소 없는 Impactor · Ground_Plate
// PART 와 그 PID 를 가리키는 Indenter_to_Cell 접촉을 썼다
inline bool batteryBuildsImpactor(const BatteryConfig& c) {
    return !c.noImpactor && (c.mode == "dent" || c.mode == "side");
}

// 온도 하중(*MAT_ADD_THERMAL_EXPANSION · *LOAD_THERMAL_VARIABLE)으로 부풀리는 덱인가 — mode: swell 과, dynain 을 받지 않는 phase 2(mode 넷 다 ·
// 2026-12-24 사용자 결정 — 예전엔 후처리에만 쓰이는 *INITIAL_STRAIN_* 뿐이었다 · Vol_I 28-73). 그 하중은 구조 해석에서만 걸리고 열 · 연성 해석에서는
// 무시된다(Vol_I 33-151). battery 덱은 어떤 꼴도 열 해석을 켜지 않는다(2026-12-24)
inline bool batterySwellsByTemperature(const BatteryConfig& c) {
    return c.swelling.enabled && (c.mode == "swell" || (c.phase == 2 && !c.useDynain));
}

// 압입자와 셀 바깥 면(파우치 두께까지)의 처음 틈 — plate_gap 이고 indenter.offset 을 적으면 그 값이다(2026-12-24 · 사용자 결정 — 전엔 plate_gap 을
// 읽기만 하고 offset 의 기본값 1.0 을 썼다)
inline double batteryIndenterGap(const BatteryConfig& c) { return c.indenter.offsetGiven ? c.indenter.offset : c.plateGap; }

// 해석 끝 시간(ENDTIM)과 그것을 적는 설정 키 — bare · swell 은 dr_endtim, dent · side 는 termination_time
inline bool batteryUsesDrEndtim(const BatteryConfig& c) { return c.mode == "bare" || c.mode == "swell"; }
inline double batteryEndTime(const BatteryConfig& c) { return batteryUsesDrEndtim(c) ? c.drEndtim : c.terminationTime; }
inline const char* batteryEndTimeKey(const BatteryConfig& c) { return batteryUsesDrEndtim(c) ? "dr_endtim" : "termination_time"; }

// 압입(dent · side)의 시작 시각과 걸리는 시간 — 온도로 부풀리는 덱은 앞 절반에 부풀고 뒤 절반에 누른다(2026-12-24 · 사용자 결정). ramp_time 이 뒤
// 절반보다 길면 뒤 절반에 맞춰 줄인다(buildBatteryDeck 이 말한다)
inline double batteryPressStart(const BatteryConfig& c) { return batterySwellsByTemperature(c) ? 0.5 * c.terminationTime : 0.0; }
inline double batteryPressTime(const BatteryConfig& c) {
    const double rest = c.terminationTime - batteryPressStart(c);
    return batterySwellsByTemperature(c) && c.rampTime > rest ? rest : c.rampTime;
}

// 강체(압입자 · 바닥판 · PCM)를 하나라도 짓는가 — 없으면 그 몸만 쓰는 강체 섹션(SECID 11) · 재질(MID 7)도 쓰지 않는다(B11)
inline bool batteryHasRigidBody(const BatteryConfig& c) {
    return !c.noPcm || batteryBuildsImpactor(c);
}

// 섞은 집전체를 짓는가 — 단위셀 사이의 집전체다. 권취(2026-12-26)와 단위셀 하나(2026-12-28)에는 쓰는 파트가 없다(예전엔 쓰이지 않는 재질 카드를 적었다)
inline bool batteryMergesCc(const BatteryConfig& c) {
    return c.mergeCc && c.modelType != "wound" && c.geo.nUnitCells > 1;
}

// 적층의 셀 둘레에 전해질 기둥을 짓는가 — 분리막이 전극 밖으로 나온 만큼은 둘레의 틈이 저절로 생긴다
inline bool batteryHasSideBuffer(const BatteryConfig& c) {
    return c.pouch.bufX > 0.0 || c.pouch.bufY > 0.0 || c.thick.sepOverhang > 0.0;
}

// 전해질을 요소로 채우는가 — 납작한 권취는 core_fill 일 때, 적층과 나선 권취는 공기주머니가 아니고 틈(위 · 아래의 electrolyte_buffer · 적층은 둘레까지)이 있을 때. 채우지 않으면 그 재질(MID 15)을 쓰는 파트가
// 없다(2026-12-28 — 예전엔 쓰이지 않는 카드를 적었다). 공기주머니는 재질 없이 제 카드에 밀도 · 부피 탄성 계수를 적는다
inline bool batteryFillsElectrolyte(const BatteryConfig& c) {
    if (c.modelType == "wound" && c.woundFlat) return c.coreFill;
    return !c.airbagFill && (c.thick.buffer > 0.0 || (c.modelType != "wound" && batteryHasSideBuffer(c)));
}
