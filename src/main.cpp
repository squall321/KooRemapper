#include "core/Platform.h"

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[architecture]]
#ifdef _WIN32
#  define WIN32_LEAN_AND_MEAN
#  define NOMINMAX
#  include <windows.h>
// windows.h defines ERROR, BOOL, etc. as macros — undefine to avoid conflicts
#  ifdef ERROR
#    undef ERROR
#  endif
#  ifdef BOOL
#    undef BOOL
#  endif
#endif
#include "core/Mesh.h"
#include "core/ShellMesh.h"
#include "parser/KFileReader.h"
#include "parser/KFileWriter.h"
#include "parser/IncludeClosure.h"   // include_closure::TooLarge — 크기 관문
#include "parser/DeckWriter.h"   // deck_write::failures — 잘린 덱을 rc 0 으로 내지 않는다
#include "parser/DynainWriter.h"
#include "parser/ShellReader.h"
#include "mapper/MeshRemapper.h"
#include "mapper/FlatMeshGenerator.h"
#include "mapper/ShellMapper.h"
#include "example/ExampleMeshGenerator.h"
#include "generator/VariableDensityConfig.h"
#include "generator/YamlConfigReader.h"
#include "generator/VariableDensityMeshGenerator.h"
#include "generator/CurvedMeshGenerator.h"
#include "analysis/StrainCalculator.h"
#include "analysis/ElementAnalyzer.h"
#include "analysis/MaterialModel.h"
#include "cli/Version.h"
#include "cli/ArgumentParser.h"
#include "cli/ConsoleOutput.h"
#include "util/MidNodeOrder.h"   // 옛 차례 10 절점 사면체 경고
#include "cli/HelpCatalog.h"
#include "squeeze/SqueezeConfig.h"
#include "squeeze/SqueezeConfigReader.h"
#include "util/YamlComment.h"
#include "assembly/AssemblyConfig.h"
#include "assembly/AssemblyConfigReader.h"
#include "assembly/ModelAssembler.h"
#include "util/Logger.h"
#include "util/Timer.h"
#include "util/SolidWinding.h"       // 거울 · 매핑 부호 맞추기의 절점 차례 바꿈
#include "util/Validator.h"
#include "commands/kw_util.h"
#include "commands/modal.h"
#include "commands/relax.h"
#include "commands/implicit.h"
#include "commands/database.h"
#include "commands/matdb.h"
#include "commands/contact_defs.h"
#include "commands/contact_helpers.h"
#include "commands/stabilize.h"
#include "commands/ale.h"
#include "commands/optimize.h"
#include "commands/matswap.h"
#include "commands/contact.h"
#include "commands/load_boundary.h"
#include "commands/standalone_ops.h"
#include "commands/core_ops.h"
#include "commands/squeeze_assemble.h"
#include "commands/cnrb2solid.h"
#include "commands/cnrb2spring.h"
#include "commands/place_fragment.h"
#include "commands/pressmap.h"
#include "commands/prestressgate.h"
#include "commands/relaxbundle.h"
#include "commands/relaxjudge.h"
#include "commands/statetransfer.h"
#include "commands/hfdamp.h"
#include "commands/battery.h"
#include "commands/strip.h"
#include "commands/merge.h"
#include "commands/tetremesh.h"
#include "commands/meshfix.h"
#include "commands/surface_extract.h"
#include "commands/cclip.h"
#include "commands/modelmeta.h"
#include "commands/neutralaxis.h"
#include "commands/foldsurface.h"
#include "commands/refshell.h"
#include "commands/stackwrap.h"
#include "commands/linkage_fit.h"
#include "commands/applyfold.h"
#include "commands/deck_variants.h"
#include "commands/section.h"
#include "commands/surfview.h"
#include "commands/surfmesh.h"
#include "commands/deck_tables.h"
#include "commands/mesh_tables.h"
#include "commands/stackdiagram.h"
#include "commands/cleanup_nodes.h"
#include "commands/extract_parts.h"
#include "commands/export_solver.h"
#include "parser/OutputGuard.h"

#include <iostream>
#include <fstream>
#include <filesystem>
#include <cctype>
#include <cstdio>
#include <system_error>
#include <memory>
#include <limits>
#include <climits>
#include <cmath>
#include <cstdlib>
#include <sstream>
#include <iomanip>
#include <set>
#include <unordered_map>

using namespace KooRemapper;

// Version info — 판 글자는 한 곳(cli/Version.h · modelmeta 레시피의 source.deck_by 도 쓴다)
constexpr const char* VERSION = KooRemapper::kVersion;

/**
 * Display program banner
 */
void printBanner(const ConsoleOutput& console) {
    console.separator('=', 60);
    console.println("  KooRemapper - Mesh Mapping Tool for LS-DYNA", ConsoleOutput::Color::BRIGHT_CYAN);
    console.println("  Version " + std::string(VERSION), ConsoleOutput::Color::CYAN);
    console.separator('=', 60);
    std::cout << "\n";
}

/**
 * Apply the same mirror+swap that MeshRemapper::applyOutputFlip does, but to
 * an arbitrary k-file on disk. Produces a transformed copy at outFile.
 *
 * Why this exists: the map -> prestress YAML chain uses the FLAT mesh as
 * prestress reference and the MAPPED mesh as deformed configuration. When
 * any flip is active, the mapped mesh has odd-parity solid connectivity
 * swapped (winding::flip) to keep positive Jacobians, so its element-
 * local node order no longer matches the original FLAT reference. Computing
 * F = dx_def/dx_ref then dereferences mismatched physical points and
 * yields garbage strain. The fix: apply the SAME flip+swap to the flat
 * mesh before handing it to runPrestress; both ref and def are then
 * mirrored consistently and strain becomes reflection-invariant
 * (E' = R E R^T, von Mises identical).
 */
static int applyMeshFlipFile(const std::string& inFile,
                              const std::string& outFile,
                              bool fx, bool fy, bool fz,
                              const ConsoleOutput& console) {
    KFileReader reader;
    Mesh mesh;
    try {
        mesh = reader.readFile(inFile);
    } catch (const std::exception& e) {
        console.error(std::string("flip-helper: cannot load ") + inFile + ": " + e.what());
        return 1;
    }
    // negate node coords on selected axes
    for (auto& kv : mesh.nodes) {
        Vector3D p = kv.second.position;
        if (fx) p.x = -p.x;
        if (fy) p.y = -p.y;
        if (fz) p.z = -p.z;
        kv.second.position = p;
        kv.second.setMappedPosition(p);
    }
    // odd-parity flip count flips local handedness; restore by swapping
    // the node order of every solid (same rule as MeshRemapper::applyOutputFlip).
    int parity = (int)fx + (int)fy + (int)fz;
    if (parity % 2 == 1) {
        const std::string why = winding::flipAll(mesh);
        if (!why.empty()) {
            console.error("flip-helper: " + inFile + " — " + why);
            return 1;
        }
    }
    // ★뒤집은 기준도 입력 덱의 카드(*PART · *SECTION · *MAT …)를 그대로 싣는다(2026-11-07 · 사용자 결정 「뒤집어도 재질을 싣는다」) —
    //   예전엔 메시만 써서 E · nu 를 주지 않은 고리가 K-파일 재료를 잃고 변형률만 냈다. 절점 · 솔리드 요소는 뒤집은 메시에서 쓴다
    KFileWriter writer;
    if (!writer.writeFileWithSource(outFile, mesh, inFile, /*useMappedPositions=*/false)) {
        console.error(std::string("flip-helper: cannot write ") + outFile +
                      ": " + writer.getErrorMessage());
        return 1;
    }
    return 0;
}


// 기존 영문 상세 help (op 별 인자·YAML 형식). 모르는 op 면 false
static bool printLegacyHelp(ConsoleOutput& console, const std::string& helpCmd) {
    if (helpCmd == "map") {
        console.println("Usage: KooRemapper map [--single] <bent_mesh> <flat_mesh> <output>");
        std::cout << "\n";
        console.println("Map a flat unstructured mesh onto a bent structured mesh.");
        std::cout << "\n";
        console.println("Arguments:");
        console.println("  bent_mesh   The bent structured reference mesh (k-file)");
        console.println("  flat_mesh   The flat mesh to be mapped (k-file)");
        console.println("  output      Output file path for the mapped mesh");
        std::cout << "\n";
        console.println("Options:");
        console.println("  --single, -s  Use single-threaded mode (default: parallel)");
        std::cout << "\n";
        console.println("By default, parallel processing is used for faster mapping.");
        console.println("Use --single for debugging or when OpenMP is not available.");
    } else if (helpCmd == "generate") {
        console.println("Usage: KooRemapper generate [options] <type> <output_prefix>");
        console.println("       KooRemapper generate box <config.yaml>");
        std::cout << "\n";
        console.println("Generate example meshes for testing.");
        std::cout << "\n";
        console.println("Sub-commands:");
        console.println("  box <config.yaml>  Generate a box (rectangular solid) mesh from YAML");
        std::cout << "\n";
        console.println("Arguments:");
        console.println("  type           Mesh type:");
        console.println("                   teardrop, arc, scurve, helix");
        console.println("                   torus, twist, bendtwist, wave, bulge, taper");
        console.println("                   waterdrop (foldable display)");
        console.println("  output_prefix  Prefix for output files");
        std::cout << "\n";
        console.println("Options:");
        console.println("  --dim-i <n>    Number of elements in I direction (default: 10)");
        console.println("  --dim-j <n>    Number of elements in J direction (default: 5)");
        console.println("  --dim-k <n>    Number of elements in K direction (default: 5)");
        std::cout << "\n";
        console.println("Box YAML parameters:");
        console.println("  output: box.k      # output file path");
        console.println("  lx: 100.0          # length X [mm]");
        console.println("  ly: 20.0           # length Y [mm]");
        console.println("  lz: 5.0            # length Z [mm]");
        console.println("  nx: 10             # elements in X");
        console.println("  ny: 4              # elements in Y");
        console.println("  nz: 1              # elements in Z");
        console.println("  rho: 7.85e-9       # density [t/mm3]");
        console.println("  E: 210000.0        # Young's modulus [MPa]");
        console.println("  nu: 0.3            # Poisson's ratio");
        console.println("  mid: 1             # material ID");
        console.println("  secid: 1           # section ID");
        console.println("  pid: 1             # part ID");
        console.println("  part_title: Box    # part title");
    } else if (helpCmd == "strain") {
        console.println("Usage: KooRemapper strain [options] <ref_mesh> <def_mesh> <output.csv>");
        std::cout << "\n";
        console.println("Calculate strain tensor between reference and deformed meshes.");
        std::cout << "\n";
        console.println("Arguments:");
        console.println("  ref_mesh   Reference (undeformed) mesh (k-file)");
        console.println("  def_mesh   Deformed mesh (k-file)");
        console.println("  output     Output CSV file for strain data");
        std::cout << "\n";
        console.println("Options:");
        console.println("  --type <t>  Strain type: engineering (default), green, log");
    } else if (helpCmd == "info") {
        console.println("Usage: KooRemapper info <mesh_file> [--strict]");
        std::cout << "\n";
        console.println("Display information about a mesh file.");
        std::cout << "\n";
        console.println("Options:");
        console.println("  --strict  LS-DYNA 가 키워드 단계에서 멈출 것을 찾으면 rc=1 로 끝낸다");
        console.println("            (미정의 참조 · 망가진 카드 · 없는 노드를 가리키는 요소).");
        console.println("            플래그가 없으면 rc 는 항상 0 이다 — 그것이 기존 계약이다.");
        console.println("            *INCLUDE 는 주 덱 폴더에서 찾아 끝까지 읽고 정의를 모아 판정한다.");
        console.println("            하나라도 못 읽으면(없는 파일 · *INCLUDE_TRANSFORM 등) 참조는 단정하지");
        console.println("            않고 그 파일만 이름으로 말한다. 인클루드 조각을 혼자 넣으면 주 덱의");
        console.println("            정의를 모르므로 미정의로 보일 수 있다 — 주 덱을 넣어라.");
        std::cout << "\n";
        console.println("  자재만 있는 덱의 'no nodes' 와 음수 자코비안은 관문에 넣지 않는다 —");
        console.println("  전수 실측에서 정상 덱 86장·111장이 걸렸다(키워드 단계에서 죽지 않는다).");
    } else if (helpCmd == "unfold") {
        console.println("Usage: KooRemapper unfold <bent_mesh> <output_flat>");
        std::cout << "\n";
        console.println("Generate a flat (unfolded) mesh from a bent structured mesh.");
        std::cout << "\n";
        console.println("Arguments:");
        console.println("  bent_mesh    The bent structured mesh (k-file)");
        console.println("  output_flat  Output file path for the flat mesh");
        std::cout << "\n";
        console.println("Description:");
        console.println("  This command analyzes a bent structured HEX8 mesh and");
        console.println("  generates a corresponding flat mesh by:");
        console.println("  1. Computing arc-length along the centerline for X dimension");
        console.println("  2. Preserving cross-section size for Y and Z dimensions");
        std::cout << "\n";
        console.println("  The generated flat mesh can be used as a reference for mapping");
        console.println("  detailed flat meshes back to the bent shape.");
    } else if (helpCmd == "prestress") {
        console.println("Usage: KooRemapper prestress [options] <ref_mesh> <def_mesh> <output>");
        std::cout << "\n";
        console.println("Calculate prestress from reference and deformed mesh configurations.");
        std::cout << "\n";
        console.println("Arguments:");
        console.println("  ref_mesh   Reference (undeformed) mesh (k-file)");
        console.println("  def_mesh   Deformed mesh (k-file, same topology)");
        console.println("  output     Output file (dynain format or CSV)");
        std::cout << "\n";
        console.println("Options:");
        console.println("  --E <value>      Young's modulus (overrides K-file materials)");
        console.println("  --nu <value>     Poisson's ratio (overrides K-file materials)");
        console.println("  --strain <type>  Strain type: engineering, green (default)");
        console.println("  --csv            Also output strain/stress CSV file");
        std::cout << "\n";
        console.println("Material Properties:");
        console.println("  The tool automatically reads *PART and *MAT_ELASTIC cards from");
        console.println("  the reference K-file. Each element uses its part's material.");
        console.println("  If --E and --nu are specified, they override K-file materials.");
        std::cout << "\n";
        console.println("Description:");
        console.println("  Computes strain tensor from mesh deformation.");
        console.println("  If materials are available (from K-file or command line),");
        console.println("  computes stress using Hooke's law and outputs *INITIAL_STRESS_SOLID");
        console.println("  cards in dynain format.");
    } else if (helpCmd == "generate-var") {
        console.println("Usage: KooRemapper generate-var [options] <config.yaml> <output.k>");
        std::cout << "\n";
        console.println("Generate mesh from YAML configuration (flat or curved).");
        std::cout << "\n";
        console.println("Arguments:");
        console.println("  config.yaml  YAML configuration file");
        console.println("  output.k     Output K-file");
        std::cout << "\n";
        console.println("Options:");
        console.println("  --ref <file>   Reference flat mesh for scaling");
        console.println("  --no-scale     Ignore the reference MESH FILE (--ref / reference.flat_mesh)");
        console.println("                 reference.dimensions written in the YAML still apply");
        std::cout << "\n";
        console.println("YAML Format (Flat Variable Density):");
        console.println("  type: flat  # Optional, default is flat");
        console.println("  reference:");
        console.println("    flat_mesh: \"ref_flat.k\"  # Reference for auto-scaling (relative to this YAML)");
        console.println("  elements_j: 50");
        console.println("  elements_k: 10");
        console.println("  variable_density:");
        console.println("    zone1_dense_start:");
        console.println("      length: 10.0");
        console.println("      num_elements: 50");
        console.println("    ...");
        std::cout << "\n";
        console.println("YAML Format (Curved from Centerline):");
        console.println("  type: curved");
        console.println("  reference:");
        console.println("    flat_mesh: \"ref_flat.k\"  # For scaling (optional, relative to this YAML)");
        console.println("  centerline_points:");
        console.println("    - [0, 0]");
        console.println("    - [50, 0]");
        console.println("    - [100, 50]");
        console.println("    - [150, 50]");
        console.println("  interpolation: catmull_rom  # linear, catmull_rom, bspline");
        console.println("  cross_section:  # Only if no reference");
        console.println("    width: 10.0");
        console.println("    thickness: 2.0");
        console.println("  elements_along_curve: 100");
        console.println("  elements_j: 20");
        console.println("  elements_k: 5");
    } else if (helpCmd == "shellmap") {
        console.println("Usage: KooRemapper shellmap [options] <bent_shell> <flat_detail> <output>");
        std::cout << "\n";
        console.println("Map a flat detail mesh onto a bent QUAD4 shell reference mesh.");
        std::cout << "\n";
        console.println("Arguments:");
        console.println("  bent_shell   Bent shell reference mesh (QUAD4 elements, k-file)");
        console.println("  flat_detail  Flat detail mesh to be mapped (solid or shell, k-file)");
        console.println("  output       Output file path for the mapped mesh");
        std::cout << "\n";
        console.println("Options:");
        console.println("  --thickness <t>  Shell thickness for Z-offset mapping");
        console.println("                   Default: auto-detect from flat mesh Z-range");
        std::cout << "\n";
        console.println("Description:");
        console.println("  Unlike 'map' (which requires a structured HEX8 reference),");
        console.println("  'shellmap' uses an unstructured QUAD4 shell as reference.");
        console.println("  The shell is unfolded to a flat plane (edge-length preserving),");
        console.println("  then flat detail nodes are mapped onto the bent shell surface.");
        std::cout << "\n";
        console.println("  Best for: developable surfaces (single curvature, e.g. cylinders).");
        console.println("  Non-developable surfaces will show a distortion warning.");
    } else if (helpCmd == "squeeze") {
        console.println("Usage: KooRemapper squeeze <mesh.k> <config.yaml> <output_prefix>");
        std::cout << "\n";
        console.println("Compress parts for interference fit modeling.");
        std::cout << "\n";
        console.println("Arguments:");
        console.println("  mesh.k         Input mesh with multiple parts (k-file)");
        console.println("  config.yaml    YAML config specifying per-part strain conditions");
        console.println("  output_prefix  Output prefix (generates .k and .dynain)");
        std::cout << "\n";
        console.println("Output:");
        console.println("  <prefix>.k          Compressed mesh with *INCLUDE dynain");
        console.println("  <prefix>.dynain     Reverse prestress (*INITIAL_STRESS_SOLID)");
        std::cout << "\n";
        console.println("YAML Config Format:");
        console.println("  parts:");
        console.println("    - pid: 1");
        console.println("      eps_x: 0.0");
        console.println("      eps_y: 0.0");
        console.println("      eps_z: -0.02      # 2% compression in Z");
        console.println("    - pid: 3");
        console.println("      eps_x: -0.01");
        console.println("      eps_y: -0.01");
        console.println("  material:              # Optional (overrides K-file)");
        console.println("    E: 210000.0");
        console.println("    nu: 0.3");
        std::cout << "\n";
        console.println("Description:");
        console.println("  For each specified part:");
        console.println("  1. Computes bounding box center (neutral plane)");
        console.println("  2. Compresses nodes by specified strain relative to center");
        console.println("  3. Writes the stress of that strain via Hooke's law (compressed part = compressive stress)");
        console.println("  Use with LS-DYNA dynamic relaxation to model interference fits.");
    } else if (helpCmd == "assemble") {
        console.println("Usage: KooRemapper assemble <config.yaml> [--strict-no-write]");
        std::cout << "\n";
        console.println("Assemble a full model with sequential part operations.");
        std::cout << "\n";
        console.println("Arguments:");
        console.println("  config.yaml  YAML config specifying base model, operations, and material");
        std::cout << "\n";
        console.println("Output:");
        console.println("  <output>.k          Assembled model (all keywords preserved)");
        console.println("  <output>.dynain     Accumulated prestress (*INITIAL_STRESS_SOLID)");
        std::cout << "\n";
        console.println("YAML Top-level Keys:");
        console.println("  base_model: model.k          # Input K-file");
        console.println("  output: result               # Output prefix (no extension)");
        console.println("  dynamic_relaxation: true     # Insert *CONTROL_DYNAMIC_RELAXATION (a deck card with DR off gets IDRFLG 1)");
        console.println("  dynain_embed: true           # Embed dynain inline (no .dynain file)");
        console.println("  strict_no_write: true        # = --strict-no-write: leftover restack/merge refs (pid_refs: strict)");
        console.println("                               #   -> write nothing (deck/.dynain/IGA), list to console, exit 1");
        console.println("  material:");
        console.println("    E: 210000.0                # Global Young's modulus");
        console.println("    nu: 0.3                    # Global Poisson's ratio");
        std::cout << "\n";
        console.println("Operation Types:");
        std::cout << "\n";
        console.println("  replace      Replace part with mapped detail mesh");
        console.println("    target_pid: 3              # Part to replace");
        console.println("    detail_flat: detail.k      # Flat detail mesh");
        console.println("    shell_bent:  ref.k         # Bent QUAD4 shell reference");
        console.println("    prestress: true            # Compute bending prestress");
        std::cout << "\n";
        console.println("  squeeze      Interference fit - compress part nodes");
        console.println("    target_pid: 5");
        console.println("    eps_x: -0.02  eps_y: 0.0  eps_z: 0.0");
        std::cout << "\n";
        console.println("  restack      Extrude/restack layers (solid rebuild)");
        console.println("    target_pid: 1              # Source part to extrude from");
        console.println("    direction: z               # Extrude axis (x/y/z)");
        console.println("    element_type: solid        # solid | tshell | shell");
        console.println("    layers:                    # Each layer: thickness + material_card");
        console.println("      - thickness: 0.5");
        console.println("        material_card: |");
        console.println("          *MAT_ELASTIC");
        console.println("              MID001  7.85E-09  2.10E+05       0.3");
        std::cout << "\n";
        console.println("  bend         Apply bending deformation + prestress");
        console.println("    target_pid: 1");
        console.println("    plane: xy                  # Bending plane (xy, yz, or zx)");
        console.println("    mode: deform               # deform | stress");
        console.println("    source: formula            # formula | dat (dat_file) | dat_pair");
        console.println("    expression: \"0.5 * sin(pi*x1/L1) * sin(pi*x2/L2)\"");
        std::cout << "\n";
        console.println("  indent       Apply indentation/embossing deformation + prestress");
        console.println("    target_pid: 1");
        console.println("    plane: xy                  # Shape plane (xy, yz, or zx)");
        console.println("    direction: -z              # Indent axis (+x/-x/+y/-y/+z/-z)");
        console.println("    depth: 0.5                 # Indent depth (negative = emboss)");
        console.println("    r1: 0.5                    # Top fillet radius");
        console.println("    r2: 1.0                    # Bottom fillet radius");
        console.println("    shape:");
        console.println("      type: polygon            # polygon | spline");
        console.println("      points:                  # 3 points or more");
        console.println("        - [6, 3]");
        console.println("        - [12, 3]");
        console.println("        - [12, 7]");
        console.println("        - [6, 7]");
        std::cout << "\n";
        console.println("  formstrain   Compute plastic strain from shell dihedral angles");
        console.println("    target_pid: 3");
        console.println("    shell_thickness: 0.5");
        std::cout << "\n";
        console.println("  refine       Mesh refinement (1:2 or 1:3 subdivision)");
        console.println("    target_pid: 3");
        console.println("    ratio: 2                   # 2 or 3");
        std::cout << "\n";
        console.println("  elform       Change element formulation (ELFORM)");
        console.println("    target_pid: 3");
        console.println("    target_elform: hex20       # tet4/hex8/hex20/tet10/quad8/tria6");
        std::cout << "\n";
        console.println("  disconnect   Decohere conformal mesh (full/czm/mefem)");
        console.println("    target_pid: 3");
        console.println("    mode: czm                  # full / czm / mefem");
        console.println("    cohesive_part_id: 99       # CZM/MEFEM: new cohesive part ID");
        console.println("    failure_strain: 0.1        # CZM: failure strain");
        std::cout << "\n";
        console.println("  iga          Embed FE part in IGA (NURBS) trivariate box");
        console.println("    targets:");
        console.println("      - target_pid: 3");
        console.println("        element_size: 0.6      # NURBS box voxel size");
        console.println("        pr: 1  ps: 1  pt: 1    # Polynomial order");
        console.println("        ir: 0                  # Integration: 0=reduced, 1=full");
        std::cout << "\n";
        console.println("  offset       Extrude surface elements to solid layer(s)");
        console.println("    source_pid: 3");
        console.println("    thickness: 1.0");
        console.println("    offset_direction: +normal  # +normal/-normal/both/+x/-x/+y/-y/+z/-z");
        console.println("    num_layers: 1");
        console.println("    connection_mode: tied      # tied / czm / contact");
        console.println("    use_local_normals: true    # Per-node normal averaging");
        console.println("    swap_all: false            # Region filter: bbox/node_id/element_id");
        std::cout << "\n";
        console.println("  warpage      Apply warpage (out-of-plane deflection) to shell");
        console.println("    dat_file: warp.dat         # Warpage measurement data");
        console.println("    plane: xy                  # Shell plane");
        console.println("    deflection_axis: z");
        console.println("    target_pid: 3");
        std::cout << "\n";
        console.println("  matswap      Replace material bundle (MAT+HG+CURVE+SECTION)");
        console.println("    bundle: rubber.k           # Bundle file with *PARAMETER block");
        console.println("    pid: 1                     # Single PID");
        console.println("    pids: [1, 2, 3]            # Multiple PIDs");
        console.println("    swap_all: true             # All parts in model");
        std::cout << "\n";
        console.println("  identity     Read the deck and write it back unchanged (no-edit entry)");
        console.println("    # 읽기→쓰기 왕복을 그대로 태운다 — 산출이 입력과 바이트로 같아야 한다");
        console.println("    # (개행 종류 · 말미 개행 · 칸 폭을 원본대로). 왕복 검증용 — cat 복사와 달리");
        console.println("    # 리더가 떼고 되붙이는 것을 시험한다");
        std::cout << "\n";
        console.println("Examples: see examples/ directory");
        console.println("  examples/offset/   examples/iga/   examples/matswap/");
        console.println("  examples/disconnect/   examples/formstrain/");
    } else if (helpCmd == "matswap") {
        console.println("Usage: KooRemapper matswap <config.yaml>");
        console.println("       KooRemapper matswap <model.k> <bundle.k> <pid> <output.k>");
        std::cout << "\n";
        console.println("Replace material bundle for one or more parts.");
        console.println("Replaces MAT + HOURGLASS + DEFINE_CURVE + SECTION as a complete unit.");
        std::cout << "\n";
        console.println("YAML Config Format:");
        console.println("  model: model.k");
        console.println("  output: result.k");
        console.println("  swaps:");
        console.println("    - bundle: rubber.k         # Bundle file (with *PARAMETER block)");
        console.println("      pid: 1                   # Single PID");
        console.println("    - bundle: foam.k");
        console.println("      pids: [2, 3, 5]          # Multiple PIDs");
        console.println("    - bundle: rubber.k");
        console.println("      swap_all: true           # All parts in model");
        std::cout << "\n";
        console.println("Bundle File Format (*.k with *PARAMETER):");
        console.println("  *PARAMETER");
        console.println("  I HGID1            1I LCID1            1");
        console.println("  I MID1             1I SECID1           1");
        console.println("  I PID1             1");
        console.println("  *HOURGLASS_TITLE");
        console.println("  ...   &HGID1 ...");
        console.println("  *DEFINE_CURVE_TITLE");
        console.println("  ...   &LCID1 ...");
        console.println("  *MAT_...");
        console.println("  ... &MID1 ... &LCID1 ...");
        console.println("  *SECTION_SOLID_TITLE");
        console.println("  ...   &SECID1 ...");
        console.println("  *PART");
        console.println("  ...   &PID1   &SECID1   &MID1   ...   &HGID1 ...");
        console.println("  *END");
        std::cout << "\n";
        console.println("Parameter name prefix convention:");
        console.println("  HGID*  -> Hourglass ID  (always new ID = model max + 1)");
        console.println("  LCID*  -> Curve ID      (always new ID = model max + 1)");
        console.println("  SECID* -> Section ID    (always new ID = model max + 1)");
        console.println("  MID*   -> Material ID   (reuse orphan ID if possible)");
        console.println("  PID*   -> Part ID       (skipped - PART card not inserted)");
        std::cout << "\n";
        console.println("Note: Output file has no *PARAMETER block (resolved to numbers).");
        console.println("      Orphaned old MAT/SECTION/HOURGLASS cards are auto-removed.");
        console.println("      Shared cards (used by non-target parts) are preserved.");
        std::cout << "\n";
        console.println("Examples: see examples/matswap/");
    } else if (helpCmd == "relax") {
        console.println("Usage: KooRemapper relax <config.yaml>");
        std::cout << "\n";
        console.println("Set up Dynamic Relaxation for initial stress equilibrium.");
        console.println("Inserts *CONTROL_DYNAMIC_RELAXATION with 5-level preset system.");
        std::cout << "\n";
        console.println("YAML Config Format:");
        console.println("  model: wrapped_model.k");
        console.println("  output: relaxed_model.k");
        console.println("  level: 2               # 1(fast)~5(max conservative), default=2");
        console.println("  mode: explicit         # explicit(IDRFLG=1) | implicit(IDRFLG=5, then an explicit run), default=explicit");
        console.println("  drterm: 100.0          # DR termination time (0=convergence only)");
        console.println("  endtime: 1.0           # Post-DR analysis endtime (optional)");
        console.println("");
        console.println("  # Overrides (level defaults used if omitted):");
        console.println("  nrcyck:                # Convergence check interval");
        console.println("  drtol:                 # Convergence tolerance");
        console.println("  drfctr:                # Velocity damping factor");
        console.println("  tssfdr:                # DR timestep scale factor");
        console.println("  irelal:                # Auto control (0=off, 1=Papadrakakis)");
        console.println("  edttl:                 # Auto control convergence tolerance");
        console.println("");
        console.println("  d3drlf: true           # DATABASE_BINARY_D3DRLF output (default: true)");
        console.println("  fix_shell_elform: false");
        console.println("  strip: false           # true: only REMOVE DR keywords (no insertion)");
        std::cout << "\n";
        console.println("Level Presets:");
        console.println("  Lv  Name   NRCYCK  DRTOL    DRFCTR   TSSFDR  IRELAL  EDTTL");
        console.println("  --  -----  ------  -------  -------  ------  ------  ------");
        console.println("   1  빠름     500    0.010    0.990    0.95    0       0.04");
        console.println("   2  표준     250    0.001    0.995    0.90    0       0.04");
        console.println("   3  안정     100    0.001    0.998    0.80    0       0.04");
        console.println("   4  보수      50    0.0001   0.999    0.67    1       0.01");
        console.println("   5  최대      25    0.00001  0.999    0.50    1       0.001");
        std::cout << "\n";
        console.println("Examples: see examples/wrap/relax_test.yaml");

    } else if (helpCmd == "explicit") {
        console.println("Usage: KooRemapper explicit <config.yaml>");
        std::cout << "\n";
        console.println("Revert a K-file to pure explicit by stripping implicit/DR/modal keywords.");
        console.println("Removes *CONTROL_IMPLICIT_*, *CONTROL_DYNAMIC_RELAXATION, *DATABASE_BINARY_D3DRLF,");
        console.println("and SIDR=1 load curves that no remaining card refers to.");
        console.println("A deck with IDRFLG=-999 (DR switched off) keeps its DR card, D3DRLF and SIDR=1 curves.");
        console.println("Removing an active DR card prints one WARN with how to put it back.");
        std::cout << "\n";
        console.println("YAML Config Format:");
        console.println("  model: implicit_model.k");
        console.println("  output: explicit_model.k");
        console.println("  keep_dr_curves: false    # true: keep SIDR=1 DEFINE_CURVEs (default: remove; a curve a card refers to is kept)");
        std::cout << "\n";
        console.println("Note: implicit/modal/relax commands also support 'strip: true' for");
        console.println("removing only their specific keywords without adding new ones.");

    } else if (helpCmd == "implicit") {
        console.println("Usage: KooRemapper implicit <config.yaml>");
        std::cout << "\n";
        console.println("Convert an explicit LS-DYNA K-file to implicit solver settings.");
        console.println("Removes explicit-only cards and inserts CONTROL_IMPLICIT_* blocks.");
        std::cout << "\n";
        console.println("YAML Config Format:");
        console.println("  model: explicit.k");
        console.println("  output: implicit.k");
        console.println("  mode: static           # static(IMASS=0) | dynamic(IMASS=1), default=static");
        console.println("  level: 2               # 1(aggressive)~7(max stability), default=2");
        console.println("  endtime: 1.0           # optional: update *CONTROL_TERMINATION + DT base");
        console.println("");
        console.println("  # Fine-grained overrides (level defaults used if omitted):");
        console.println("  dctol:                 # Displacement convergence tolerance");
        console.println("  ectol:                 # Energy convergence tolerance");
        console.println("  dt0:                   # Initial timestep");
        console.println("  dtmax:                 # Maximum timestep");
        console.println("  nsolvr:                # Nonlinear solver (12=BFGS, -2=BFGS+line search)");
        console.println("  kfail:                 # Step cuts before stiffness reform (0=none)");
        console.println("  rctol:                 # Residual force tolerance (1e10=disabled default)");
        console.println("  lsolvr:                # Linear solver (7=default sparse, 30=MUMPS)");
        console.println("  stab: false            # *CONTROL_IMPLICIT_STABILIZATION on/off override");
        console.println("  stab_scale: 1.0        # Stabilization SCALE factor (smaller=more stabilization)");
        console.println("  arc_length: false      # Arc-length method on/off (auto-sets NSOLVR=7 if needed)");
        console.println("");
        console.println("  # Cleanup options:");
        console.println("  fix_shell_elform: false  # true: ELFORM=16->2 auto-fix (default: warn only)");
        console.println("  keep_dr_curves: false    # true: keep SIDR=1 DEFINE_CURVEs (default: remove; a curve a card refers to is kept)");
        console.println("  strip: false             # true: only REMOVE *CONTROL_IMPLICIT_* (no insertion)");
        std::cout << "\n";
        console.println("Level Spectrum --- Table 1: Nonlinear solver & convergence tolerances");
        console.println("  Lv  Name           NSOLVR  ILIM  MXREF  ITOPT  KFAIL   DCTOL   ECTOL   LSTOL   RCTOL");
        console.println("  --  -------------  ------  ----  -----  -----  -----  ------  ------  ------  ------");
        console.println("   1  공격적           12     11    10     11      0    0.0050  0.0500  0.90    (off)");
        console.println("   2  표준             12     11    15     11      0    0.0010  0.0100  0.90    (off)");
        console.println("   3  안정             12     15    20     11      0    0.0010  0.0100  0.95    (off)");
        console.println("   4  수렴우선         -2     20    25     11      3    0.0010  0.0100  0.95    (off)");
        console.println("   5  강건             -2     25    30     15      5    0.0010  0.0050  0.99    (off)");
        console.println("   6  고강건           -2     30    40     15      8    0.0005  0.0020  0.99    0.1");
        console.println("   7  최대안정         -2     40    50     20     15    0.0001  0.0010  0.99    0.01");
        console.println("   8  좌굴/스냅스루     7*     40    50     20     15    0.0001  0.0010  0.99    0.01");
        console.println("  * NSOLVR=7 (Full Newton): arc-length requires NSOLVR in [6..9]");
        console.println("  ILIM=ILIMIT, MXREF=MAXREF, ITOPT=ITEOPT, RCTOL off = 1E+10 (disabled)");
        std::cout << "\n";
        console.println("Level Spectrum --- Table 2: Time stepping & activated features");
        console.println("  Lv  DT0         DTMAX       DTMIN         LSOLVR        STAB    ARC-LEN");
        console.println("  --  ----------  ----------  ------------  ------------  ------  -------");
        console.println("   1  T/100       T/20        -T/1000       7 (default)   off     off");
        console.println("   2  T/500       T/100       -T/10000      7 (default)   off     off");
        console.println("   3  T/1000      T/200       -T/10000      7 (default)   off     off");
        console.println("   4  T/2000      T/500       -T/100000     7 (default)   off     off");
        console.println("   5  T/5000      T/1000      -T/100000     7 (default)   ON      off");
        console.println("   6  T/10000     T/2000      -T/100000     30 (MUMPS)    ON      off");
        console.println("   7  T/50000     T/10000     -T/1000000    30 (MUMPS)    ON      off");
        console.println("   8  T/50000     T/10000     -T/1000000    30 (MUMPS)    ON      ON(Crisfield)");
        std::cout << "\n";
        console.println("Feature notes:");
        console.println("  KFAIL     : reform tangent stiffness after N consecutive step bisections");
        console.println("  LSTOL     : line search convergence tolerance (NSOLVR=-2 only)");
        console.println("  RCTOL     : residual force norm tolerance (off=1e10; try 0.1 to activate)");
        console.println("  STAB(IAS) : *CONTROL_IMPLICIT_STABILIZATION IAS=1 - artificial stiffness");
        console.println("              prevents singular K from rigid body modes / springback unloading");
        console.println("  MUMPS(30) : *CONTROL_IMPLICIT_SOLVER LSOLVR=30 - parallel direct solver");
        console.println("              more robust for ill-conditioned/contact-heavy stiffness matrices");
        console.println("  ARC-LEN   : *CONTROL_IMPLICIT_SOLUTION Card3 - Crisfield arc-length method");
        console.println("              ARCCTL=0(generalized), ARCMTH=1(Crisfield), ARCDMP=2(off)");
        console.println("              use when load-displacement path has negative slope (snap-through)");
        std::cout << "\n";
        console.println("Removed cards:");
        console.println("  *CONTROL_DYNAMIC_RELAXATION  (always - WARN when it was active; kept with IDRFLG=-999 - removing it would switch DR on)");
        console.println("  *CONTROL_BULK_VISCOSITY       (always)");
        console.println("  *DATABASE_BINARY_D3DRLF       (always; kept with IDRFLG=-999)");
        console.println("  *DEFINE_CURVE with SIDR=1     (unless keep_dr_curves: true, or a remaining card refers to it - WARN)");
        std::cout << "\n";
        console.println("Inserted cards (always):");
        console.println("  *CONTROL_IMPLICIT_GENERAL / DYNAMICS / SOLUTION / AUTO");
        console.println("Inserted cards (level 5+):");
        console.println("  *CONTROL_IMPLICIT_STABILIZATION");
        console.println("Inserted cards (level 6+):");
        console.println("  *CONTROL_IMPLICIT_SOLVER (MUMPS)");
        console.println("Inserted cards (level 8 / arc_length:true):");
        console.println("  *CONTROL_IMPLICIT_SOLUTION Card 3 (arc-length parameters)");
        std::cout << "\n";
        console.println("Mode: static vs dynamic");
        console.println("  static   IMASS=0, GAMMA=0.5, BETA=0.25  (quasi-static loading)");
        console.println("  dynamic  IMASS=1, GAMMA=0.6, BETA=0.30  (structural dynamics, num. damping)");
    } else if (helpCmd == "modal") {
        console.println("Usage: KooRemapper modal <config.yaml>");
        std::cout << "\n";
        console.println("Convert an explicit LS-DYNA K-file for natural frequency (modal) analysis.");
        console.println("Removes explicit-only cards and inserts *CONTROL_IMPLICIT_EIGENVALUE.");
        std::cout << "\n";
        console.println("YAML Config Format:");
        console.println("  model: explicit.k          # Input explicit K-file");
        console.println("  output: modal.k            # Output file");
        console.println("");
        console.println("  # Key parameters (all have defaults):");
        console.println("  nmode:  10                 # Number of modes to extract (default: 10)");
        console.println("  fmin:   0.0                # Lower frequency bound Hz (default: 0 = no limit)");
        console.println("  fmax:   2000.0             # Upper frequency bound Hz (default: 0 = no limit)");
        console.println("");
        console.println("  # Advanced (optional):");
        console.println("  center: 0.0                # Frequency shift center Hz (default: 0.0)");
        console.println("  eigmth: 2                  # Eigensolver method (see below)");
        console.println("  solver: 7                  # Linear solver (7=default sparse, 30=MUMPS)");
        console.println("  fix_shell_elform: false    # true: ELFORM=16->2 auto-fix (default: warn)");
        console.println("  keep_dr_curves:  false     # true: keep SIDR=1 DEFINE_CURVEs (default: remove; a curve a card refers to is kept)");
        console.println("  strip: false               # true: only REMOVE modal keywords (no insertion)");
        std::cout << "\n";
        console.println("Eigenvalue method (eigmth):");
        console.println("  2   Block Shift Lanczos   -- general purpose (default)");
        console.println("  101 MCMS                  -- NVH, thousands of modes");
        console.println("  102 LOBPCG                -- large models, iterative");
        console.println("  103 Fast Lanczos          -- MPP parallel");
        std::cout << "\n";
        console.println("Frequency limits:");
        console.println("  fmin=0 (default) -> LFLAG=0 (no lower bound, searches from -inf)");
        console.println("  fmin>0           -> LFLAG=1, LFTEND=fmin Hz");
        console.println("  fmax=0 (default) -> RFLAG=0 (no upper bound)");
        console.println("  fmax>0           -> RFLAG=1, RHTEND=fmax Hz");
        std::cout << "\n";
        console.println("Output files (automatic, no DATABASE card needed):");
        console.println("  eigout   ASCII frequency list (natural frequencies in Hz)");
        console.println("  d3eigv   Binary mode shapes (view in LS-PrePost)");
        std::cout << "\n";
        console.println("Removed cards:");
        console.println("  *CONTROL_DYNAMIC_RELAXATION  (always - WARN when it was active; kept with IDRFLG=-999 - removing it would switch DR on)");
        console.println("  *CONTROL_BULK_VISCOSITY       (always)");
        console.println("  *DATABASE_BINARY_D3DRLF       (always; kept with IDRFLG=-999)");
        console.println("  *DEFINE_CURVE with SIDR=1     (unless keep_dr_curves: true, or a remaining card refers to it - WARN)");
        std::cout << "\n";
        console.println("Inserted cards:");
        console.println("  *CONTROL_IMPLICIT_GENERAL   (IMFLAG=1, DT0=1.0, IMFORM=2, IGS=2)");
        console.println("  *CONTROL_IMPLICIT_EIGENVALUE (NEIG, LFLAG/RFLAG, EIGMTH)");
        console.println("  *CONTROL_IMPLICIT_SOLUTION  (NSOLVR=12, standard tolerances)");
        console.println("  *CONTROL_IMPLICIT_SOLVER    (only when solver: 30)");
        std::cout << "\n";
        console.println("Examples: see examples/modal/");
    } else if (helpCmd == "ale") {
        console.println("Usage: KooRemapper ale <config.yaml>");
        std::cout << "\n";
        console.println("Convert parts to ALE (Arbitrary Lagrangian-Eulerian) with material presets.");
        console.println("Changes ELFORM, inserts CONTROL_ALE, AMMG, material cards, and FSI coupling.");
        std::cout << "\n";
        console.println("YAML Config Format:");
        console.println("  model:   explicit.k");
        console.println("  output:  ale.k");
        console.println("");
        console.println("  ale_parts:                  # Parts to convert (required)");
        console.println("    - pid: 3");
        console.println("      material: air           # Preset name or custom .k bundle path");
        console.println("    - pid: 4");
        console.println("      material: water");
        console.println("");
        console.println("  fsi_pids: [1, 2]            # Lagrangian parts for FSI coupling (optional)");
        console.println("  elform: 11                  # ALE ELFORM (11=multi-mat, 12=single, default: 11)");
        console.println("");
        console.println("  # *CONTROL_ALE options (optional):");
        console.println("  dct:  1       # Advection logic (1=default, -1=improved)");
        console.println("  nadv: 1       # Advection cycles (default: 1)");
        console.println("  meth: 2       # Advection method (2=Van Leer, default)");
        console.println("");
        console.println("  # FSI options (*CONSTRAINED_LAGRANGE_IN_SOLID, optional):");
        console.println("  ctype: 2      # Coupling type (2=accel+vel, default)");
        console.println("  pfac:  0.1    # Penalty factor");
        console.println("");
        console.println("  # Detonation point (for he/c4 presets, optional):");
        console.println("  detonation:");
        console.println("    pid: 5");
        console.println("    x: 100.0");
        console.println("    y: 50.0");
        console.println("    z: 0.0");
        console.println("    lt: 0.0     # Detonation time");
        std::cout << "\n";
        console.println("Material presets (unit: t/mm/s -> MPa):");
        console.println("  Gas (MAT_NULL + EOS_LINEAR_POLYNOMIAL):");
        console.println("    air        rho=1.293e-12  gamma=1.40");
        console.println("    nitrogen   rho=1.165e-12  gamma=1.40");
        console.println("    argon      rho=1.661e-12  gamma=1.67");
        console.println("  Liquid (MAT_NULL + EOS_GRUNEISEN):");
        console.println("    water       rho=1.00e-9   C=1484   S1=1.979");
        console.println("    electrolyte rho=1.18e-9   C=1200   S1=1.58   (battery)");
        console.println("    gasoline    rho=7.50e-10  C=1250   S1=1.60   (fuel tank)");
        console.println("    oil         rho=8.70e-10  C=1350   S1=1.80   (hydraulic)");
        console.println("    coolant     rho=1.08e-9   C=1600   S1=1.85   (50% EG)");
        console.println("    resin       rho=1.15e-9   C=1700   S1=1.70   MU=1e-5 (epoxy)");
        console.println("    tim         rho=2.80e-9   C=1800   S1=1.60   MU=5e-4 (gap filler)");
        console.println("    silicone    rho=1.05e-9   C=1050   S1=1.50   MU=1e-4 (gel/oil)");
        console.println("  Explosive (MAT_HIGH_EXPLOSIVE_BURN + EOS_JWL):");
        console.println("    tnt        rho=1.63e-9  D=6.93e6  PCJ=21000");
        console.println("    c4         rho=1.60e-9  D=8.19e6  PCJ=28000");
        console.println("  Special:");
        console.println("    vacuum     MAT_VACUUM (rho~1e-18, void filler)");
        std::cout << "\n";
        console.println("Auto-inserted cards:");
        console.println("  *SECTION_SOLID     ELFORM modified (or new section if shared)");
        console.println("  *MAT_* + *EOS_*    Per-part material replacement");
        console.println("  *HOURGLASS         IHQ=3 Flanagan-Belytschko for ALE");
        console.println("  *CONTROL_ALE       Advection control");
        console.println("  *ALE_MULTI-MATERIAL_GROUP    Material group definition");
        console.println("  *ALE_REFERENCE_SYSTEM_GROUP  Mesh smoothing (PRTYPE=4)");
        console.println("  *CONSTRAINED_LAGRANGE_IN_SOLID  FSI coupling (if fsi_pids)");
        console.println("  *INITIAL_DETONATION             Detonation point (if he/c4)");
        std::cout << "\n";
        console.println("Examples: see examples/ale/");
    } else if (helpCmd == "optimize") {
        console.println("Usage: KooRemapper optimize <config.yaml>");
        std::cout << "\n";
        console.println("Apply material-specific global card optimization.");
        console.println("Can also be used with 'optimize: rubber' inside matswap YAML.");
        std::cout << "\n";
        console.println("Standalone YAML Format:");
        console.println("  model: model.k");
        console.println("  output: optimized.k");
        console.println("  optimize: rubber              # optimization mode");
        console.println("  pids: [3, 5]                  # target PIDs (for contact scope)");
        console.println("  tssfac: 0.67                  # optional, default 0.67");
        std::cout << "\n";
        console.println("Matswap Integration:");
        console.println("  model: model.k");
        console.println("  output: result.k");
        console.println("  swaps:");
        console.println("    - bundle: rubber.k");
        console.println("      pid: 3");
        console.println("  optimize: rubber              # applied after matswap");
        console.println("  tssfac: 0.67                  # optional");
        std::cout << "\n";
        console.println("Rubber Mode Actions:");
        console.println("  Forced modify + notice:");
        console.println("    *CONTROL_ACCURACY    INN=4 (invariant node numbering)");
        console.println("    *CONTROL_ENERGY      HGEN=2,RWEN=2,SLNTEN=2,RYLEN=2");
        console.println("    *CONTROL_TIMESTEP    TSSFAC (default 0.67)");
        console.println("    *CONTACT_*           SOFT=0, SBOPT=2.0 (for target PIDs)");
        std::cout << "\n";
        console.println("  Warning only:");
        console.println("    *CONTROL_TIMESTEP         DT2MS != 0 warning");
        console.println("    *CONTROL_BULK_VISCOSITY   Q1/Q2 deviation warning");
    } else if (helpCmd == "stabilize") {
        console.println("Usage: KooRemapper stabilize <config.yaml>");
        std::cout << "\n";
        console.println("Apply explicit solver stabilization measures (12-level cumulative system).");
        console.println("Each level includes all measures from lower levels.");
        std::cout << "\n";
        console.println("YAML Format (level preset):");
        console.println("  model:     model.k");
        console.println("  output:    stabilized.k");
        console.println("  stabilize: explicit");
        console.println("  level:     6           # preset level 1-12");
        std::cout << "\n";
        console.println("YAML Format (manual — set specific options):");
        console.println("  model:     model.k");
        console.println("  output:    stabilized.k");
        console.println("  stabilize: explicit");
        console.println("  tssfac:    0.80        # *CONTROL_TIMESTEP TSSFAC");
        console.println("  ihq:       4           # *CONTROL_HOURGLASS type");
        console.println("  soft:      1           # *CONTACT_* Card A SOFT");
        std::cout << "\n";
        console.println("Level Presets:");
        console.println("  Lv 1  Energy diagnostics: HGEN=RWEN=SLNTEN=RYLEN=2");
        console.println("  Lv 2  Accuracy: OSU=1, INN=4, ESORT=1 (solid+shell)");
        console.println("  Lv 3  Time step 1: TSSFAC=0.80");
        console.println("  Lv 4  Hourglass stiffness: IHQ=4, QH=0.10");
        console.println("  Lv 5  Shell stabilization: BWC=1, MITER=2, IRNXX=-2, WRPANG=10");
        console.println("          (auto-skipped if no *ELEMENT_SHELL in model)");
        console.println("  Lv 6  Contact stage 1: ORIEN=2, SHLTHK=1, XPENE=2, ISLCHK=2");
        console.println("          per-contact: SOFT=1, SBOPT=2, DEPTH=3");
        console.println("  Lv 7  Time step 2: TSSFAC=0.67 + BULK Q1=1.5, Q2=0.06 (forced)");
        console.println("  Lv 8  Contact stage 2 (pinball): SOFT=2, SBOPT=3, DEPTH=5");
        console.println("          SHLTHK=2, NSBCS=5, ENMASS=1, IGNORE=1, MAXPAR=1.15");
        console.println("  Lv 9  Best hourglass: IHQ=6 (Belytschko-Bindeman), QH=1.0");
        console.println("  Lv10  Time step 3: TSSFAC=0.60, NSBCS=2");
        console.println("  Lv11  Erosion: ERODE=11, ENMASS=2, NSBCS=1, TSSFAC=0.55");
        console.println("          (requires confirm_erosion: true or interactive y/N prompt)");
        console.println("  Lv12  Maximum conservative: TSSFAC=0.50, Q1=2.0, Q2=0.10");
        std::cout << "\n";
        console.println("All YAML options (manual mode):");
        console.println("  tssfac esort_solid esort_shell osu inn ihq qh");
        console.println("  bwc miter irnxx wrpang");
        console.println("  orien shlthk xpene islchk enmass nsbcs");
        console.println("  soft sbopt depth maxpar ignore");
        console.println("  bulk_q1 bulk_q2 erode confirm_erosion");
        console.println("  hgen rwen slnten rylen");
        std::cout << "\n";
        console.println("Examples: see examples/explicit/");
    } else if (helpCmd == "contact") {
        console.println("Usage: KooRemapper contact <config.yaml>");
        std::cout << "\n";
        console.println("Analyze, create, modify, convert, remove, or detect contact definitions.");
        console.println("Manages *CONTACT_*, *SET_SEGMENT, *SET_PART, *SET_NODE keywords.");
        std::cout << "\n";
        console.println("YAML Config Format:");
        console.println("  model:  model.k");
        console.println("  output: model_contact.k      # optional for analyze-only");
        console.println("");
        console.println("  contacts:");
        console.println("    # Analyze (report only, no modification)");
        console.println("    - action: analyze");
        console.println("");
        console.println("    # Create: part ID direct (SSTYP=3)");
        console.println("    - action: create");
        console.println("      type: automatic_surface_to_surface");
        console.println("      slave:  { pid: 1 }");
        console.println("      master: { pid: 2 }");
        console.println("      friction: 0.3");
        console.println("      soft: 2");
        console.println("      title: Case_to_Board");
        console.println("");
        console.println("    # Create: multiple PIDs -> auto SET_PART (SSTYP=2)");
        console.println("    - action: create");
        console.println("      type: automatic_surface_to_surface");
        console.println("      slave:  { pids: [1, 2, 3] }");
        console.println("      master: { pids: [4, 5] }");
        console.println("");
        console.println("    # Create: extract surface segments (SSTYP=0)");
        console.println("    - action: create");
        console.println("      type: automatic_surface_to_surface");
        console.println("      slave:  { pid: 1, as_segment: true }");
        console.println("      master: { pid: 2, as_segment: true }");
        console.println("");
        console.println("    # Create: single surface self-contact");
        console.println("    - action: create");
        console.println("      type: automatic_single_surface");
        console.println("      slave:  { pids: [1, 2, 3, 4] }");
        console.println("      soft: 2");
        console.println("");
        console.println("    # Convert: part -> segment (extract outer surface)");
        console.println("    - action: convert");
        console.println("      contact_index: 0          # from analyze report");
        console.println("      slave_to: segment");
        console.println("      master_to: segment");
        console.println("");
        console.println("    # Modify: change friction / SOFT");
        console.println("    - action: modify");
        console.println("      contact_index: 0");
        console.println("      friction: 0.5");
        console.println("      soft: 2");
        console.println("");
        console.println("    # Remove a contact definition");
        console.println("    - action: remove");
        console.println("      contact_index: 0");
        console.println("");
        console.println("    # Detect: auto-find contacting segments between two PIDs");
        console.println("    - action: detect");
        console.println("      slave:  { pid: 1 }");
        console.println("      master: { pid: 2 }");
        console.println("      tolerance: 0.1");
        console.println("      auto_create: true");
        console.println("      contact_type: auto         # auto/tied/mortar/tied_mortar/single/eroding/forming");
        console.println("");
        console.println("    # Detect: all parts (scope: all)");
        console.println("    - action: detect");
        console.println("      scope: all");
        console.println("      exclude: [rigid, null]");
        console.println("      tolerance: 0.1");
        console.println("      auto_create: true");
        console.println("");
        console.println("    # Detect: keyword-based part selection");
        console.println("    - action: detect");
        console.println("      include: [bolt, plate]");
        console.println("      exclude: [rigid]");
        console.println("      tolerance: 0.05");
        console.println("      auto_create: true");
        console.println("      contact_type: tied");
        std::cout << "\n";
        console.println("SSTYP/MSTYP values:");
        console.println("  0  Segment set (*SET_SEGMENT)");
        console.println("  1  Shell element set (*SET_SHELL)");
        console.println("  2  Part set (*SET_PART)");
        console.println("  3  Part ID (direct)");
        console.println("  4  Node set (*SET_NODE)");
        console.println("  5  All parts (entire model)");
        std::cout << "\n";
        console.println("Workflow:");
        console.println("  1. Run with 'analyze' action to see contacts and indices");
        console.println("  2. Use contact_index from report for convert/modify/remove");
        console.println("  3. Multiple actions processed in order");
    } else if (helpCmd == "database") {
        console.println("Usage: KooRemapper database <config.yaml>");
        std::cout << "\n";
        console.println("Insert *DATABASE_* output control keywords into a K-file.");
        console.println("Uses presets for common analysis types or individual keyword toggles.");
        console.println("Existing keywords are detected and skipped automatically.");
        std::cout << "\n";
        console.println("YAML Format (preset):");
        console.println("  model:  model.k");
        console.println("  output: model_db.k");
        console.println("  preset: all            # all/drop/crash/static/thermal/forming/modal/minimal");
        console.println("  dt:     0.001          # global ASCII output interval (default 0.001)");
        console.println("  dt_plot: 0.01          # D3PLOT interval (default 0.01)");
        std::cout << "\n";
        console.println("YAML Format (custom):");
        console.println("  model:  model.k");
        console.println("  output: model_db.k");
        console.println("  ascii:");
        console.println("    glstat: true");
        console.println("    matsum: true");
        console.println("    nodout: true");
        console.println("    rcforc: true");
        console.println("  binary:");
        console.println("    d3plot: true");
        console.println("    d3thdt: true");
        console.println("  extent:");
        console.println("    neiph: 6             # extra integration point history vars");
        console.println("    strflg: 1            # strain tensor output");
        console.println("    sigflg: 1            # stress tensor output");
        console.println("    epsflg: 1            # effective plastic strain output");
        std::cout << "\n";
        console.println("Presets:");
        console.println("  all      All 20 ASCII + D3PLOT/D3THDT/D3DUMP (comprehensive)");
        console.println("  drop     glstat matsum rcforc nodout elout sleout jntforc d3plot");
        console.println("  crash    glstat matsum rcforc sleout spcforc rwforc abstat d3plot d3thdt");
        console.println("  static   glstat matsum nodout elout spcforc bndout d3plot");
        console.println("  thermal  glstat matsum nodout elout tprint d3plot d3thdt");
        console.println("  forming  glstat matsum rcforc sleout rwforc swforc d3plot");
        console.println("  modal    glstat matsum nodout elout d3plot");
        console.println("  minimal  glstat matsum d3plot");
        std::cout << "\n";
        console.println("ASCII keywords: glstat matsum nodout elout rcforc sleout spcforc");
        console.println("  nodfor rwforc secforc jntforc bndout abstat swforc ssstat");
        console.println("  deforc disbout ncforc tprint massout");
        console.println("Binary keywords: d3plot d3thdt d3dump runrsf intfor d3drlf");
    } else if (helpCmd == "update") {
        console.println("Usage: KooRemapper update <config.yaml>");
        std::cout << "\n";
        console.println("Update node coordinates from a dynain or K-file.");
        console.println("Reads *NODE block from the source file and overwrites matching");
        console.println("node positions in the model. Unmatched nodes are left unchanged.");
        std::cout << "\n";
        console.println("YAML Config Format:");
        console.println("  model:  original.k");
        console.println("  output: updated.k");
        console.println("  dynain: dr_result.dynain   # Any file with *NODE block");
        std::cout << "\n";
        console.println("Assemble operation:");
        console.println("  - type: update");
        console.println("    dynain: dr_result.dynain");
        std::cout << "\n";
        console.println("Notes:");
        console.println("  - Only nodes present in both model and dynain are updated");
        console.println("  - Nodes in dynain but not in model are silently skipped");
        console.println("  - Works with any file containing *NODE (dynain, K-file, etc.)");
        console.println("  - Can be chained with other assemble operations");
    } else if (helpCmd == "iga") {
        console.println("Usage: KooRemapper iga <config.yaml>");
        std::cout << "\n";
        console.println("Embed FE parts in IGA (Isogeometric Analysis) NURBS trivariate box.");
        console.println("Generates *IGA_DEV_VOLUME_XYZ patch wrapping each target FE part.");
        std::cout << "\n";
        console.println("YAML Config Format:");
        console.println("  base_model: model.k");
        console.println("  output: result");
        console.println("  operations:");
        console.println("    - type: iga");
        console.println("      targets:");
        console.println("        - target_pid: 1        # Single part");
        console.println("          element_size: 4.0    # NURBS box resolution");
        console.println("          ir: 0                # Integration type (0=Gauss)");
        console.println("          pr: 2                # Degree after refinement, r (min 2)");
        console.println("          ps: 2                # Degree after refinement, s");
        console.println("          pt: 2                # Degree after refinement, t");
        console.println("          bbox_scale: 1.4      # Bounding box expansion factor");
        console.println("        - target_pids: [2, 3]  # Multiple parts same settings");
        console.println("          element_size: 3.0");
        console.println("      scan_element_size: [1.0, 1.5]   # Optional: one deck per size x offset pair");
        console.println("      scan_offset: [0.95, 1.1]");
        std::cout << "\n";
        console.println("Output:");
        console.println("  <output>.k             Main file with *INCLUDE for each IGA part");
        console.println("  <output>_iga_p<N>.k    Per-part IGA keyword file");
        std::cout << "\n";
        console.println("Notes:");
        console.println("  - The box is always 2x2x2 control points, degree 1; pr/ps/pt go to *IGA_REFINE_SOLID");
        console.println("  - With scan_*: decks <output>_cNN.k and the table <output>_candidates.csv");
        console.println("  - Put iga last: exit 1 when a later operation moves the wrapped part");
        console.println("  - IGA and FE parts use separate MID (LS-DYNA requirement)");
        console.println("  - Requires LS-DYNA R12 or later");
        console.println("  - See examples/iga/iga_guide.md for full documentation");
    } else if (helpCmd == "matdb") {
        console.println("Usage: KooRemapper matdb <config.yaml>");
        std::cout << "\n";
        console.println("Replace *MAT cards from a JSON material database.");
        console.println("Supports structural and thermal material insertion.");
        std::cout << "\n";
        console.println("YAML Config Format:");
        console.println("  model: model.k");
        console.println("  output: result.k");
        console.println("  database: materials/material_db.json");
        console.println("  mat_type: MAT_ELASTIC       # Default structural card type");
        console.println("  thermal: false               # Insert thermal cards by default");
        console.println("  materials:");
        console.println("    - match: \"steel\"          # Match by title substring");
        console.println("      mat_type: MAT_024        # Override per-material");
        console.println("      thermal: true");
        console.println("    - mid: 3                   # Deck MID 3 ...");
        console.println("      match: \"rubber\"         # ... takes the DB material of this name (exit 1 when the DB has none)");
        console.println("    - mid: 5                   # Without match: deck MID 5 takes DB material 5");
        console.println("    - match: \"*\"              # Catch-all auto-match");
        std::cout << "\n";
        console.println("Notes:");
        console.println("  - DB path (database omitted): ./materials/material_db.json, then <exe>/materials or <exe>/../materials");
        console.println("  - Match: title->name/tag substring, case-insensitive");
        console.println("  - match equal to a DB name or tag (case-insensitive): every titled *MAT card takes that material");
        console.println("  - Thermal inserts: *MAT_THERMAL_ISOTROPIC + *MAT_ADD_THERMAL_EXPANSION");
    } else if (helpCmd == "load") {
        console.println("Usage: KooRemapper load <config.yaml>");
        std::cout << "\n";
        console.println("Apply loads (pressure/normal_pressure/force) to parts from YAML config.");
        console.println("Inserts *LOAD_*, *DEFINE_CURVE, *SET_* keywords.");
        std::cout << "\n";
        console.println("YAML Config Format:");
        console.println("  model: mesh.k");
        console.println("  output: mesh_loaded.k");
        console.println("  loads:");
        console.println("    - part: 1");
        console.println("      mode: pressure          # pressure | normal_pressure | force");
        console.println("      value: 1.0              # Load magnitude ([MPa], force mode: [N])");
        console.println("      direction: [0, 0, 1]    # Picks the faces whose outward normal points this way (normal_pressure 외 필수)");
        console.println("      select: direction        # direction | tied | set");
        console.println("      angle: 45.0             # Face selection angle tolerance");
        console.println("      curve:                   # Optional time-load curve");
        console.println("        - [0.0, 0.0]");
        console.println("        - [0.001, 1.0]");
        console.println("        - [0.01, 1.0]");
        std::cout << "\n";
        console.println("Load modes:");
        console.println("  pressure         *LOAD_SEGMENT_SET with value as pressure");
        console.println("  normal_pressure  Same, but no direction needed (all exposed faces)");
        console.println("  force            Total force [N] spread over projected area");
        std::cout << "\n";
        console.println("Select modes:");
        console.println("  direction  Outward face normals within angle of direction vector (default; shells: either side)");
        console.println("  tied       Faces participating in tied contact (contact_id: CID, optional)");
        console.println("  set        Existing *SET_SEGMENT (set_id: required)");
    } else if (helpCmd == "boundary") {
        console.println("Usage: KooRemapper boundary <config.yaml>");
        std::cout << "\n";
        console.println("Apply boundary conditions (SPC) from YAML config.");
        console.println("Inserts *SET_NODE_LIST + *BOUNDARY_SPC_SET keywords.");
        std::cout << "\n";
        console.println("YAML Config Format:");
        console.println("  model: mesh.k");
        console.println("  output: mesh_bc.k");
        console.println("  boundaries:");
        console.println("    - part: 9");
        console.println("      dof: all                 # all | x | y | z | xy | xz | yz");
        console.println("      direction: [0, 0, -1]    # Face selection direction");
        console.println("      select: direction         # direction | all | set");
        console.println("      angle: 45.0              # Face selection angle tolerance");
        console.println("      set_id: 0                # select: set only — existing *SET_NODE ID (required)");
        std::cout << "\n";
        console.println("Select modes:");
        console.println("  direction  Outward face normals within angle of direction vector (default; shells: either side)");
        console.println("  all        All exposed faces of the part (direction is ignored)");
        console.println("  set        Existing *SET_NODE (set_id: required)");
        console.println("  (rbe accepts direction | all only — set exists for boundary)");
        std::cout << "\n";
        console.println("DOF options:");
        console.println("  all  Fix all 6 DOF (tx,ty,tz,rx,ry,rz)");
        console.println("  x/y/z  Fix single translational DOF");
        console.println("  xy/xz/yz  Fix two translational DOFs");
    } else if (helpCmd == "rbe") {
        console.println("Usage: KooRemapper rbe <config.yaml>");
        std::cout << "\n";
        console.println("Create RBE2/RBE3 rigid body element constraints from YAML config.");
        console.println("Inserts *CONSTRAINED_NODAL_RIGID_BODY or *CONSTRAINED_INTERPOLATION.");
        std::cout << "\n";
        console.println("YAML Config Format:");
        console.println("  model: mesh.k");
        console.println("  output: mesh_rbe.k");
        console.println("  rbe:");
        console.println("    - part: 9");
        console.println("      select: direction        # direction | all");
        console.println("      direction: [0, 0, -1]");
        console.println("      angle: 45.0");
        console.println("      type: rbe3               # rbe2 | rbe3");
        console.println("      mode: spider             # spider | face");
        std::cout << "\n";
        console.println("Types:");
        console.println("  rbe2  Rigid: slave nodes move exactly with master");
        console.println("  rbe3  Interpolation: master motion is weighted average of slaves");
        std::cout << "\n";
        console.println("Modes:");
        console.println("  spider  One centroid master node for the whole selection");
        console.println("  face    One centroid master node per selected face");
    } else if (helpCmd == "restack") {
        console.println("Usage: KooRemapper restack <config.yaml> [--strict-no-write]");
        std::cout << "\n";
        console.println("Re-divide an extruded solid part into stacked layers.");
        console.println("In-plane mesh is kept; only the thickness direction is rebuilt.");
        std::cout << "\n";
        console.println("YAML Config Format:");
        console.println("  base_model: extruded_solid.k");
        console.println("  output: solid_stack");
        console.println("  operations:");
        console.println("    - type: restack");
        console.println("      target_pid: 1            # Extruded solid part ID (HEX8)");
        console.println("      direction: z             # auto | x | y | z");
        console.println("      element_type: solid      # solid | tshell | shell");
        console.println("      pid_start: 9000          # optional: auto PIDs start here (default: max PID + 1)");
        console.println("      layers:                  # first layer = lowest side");
        console.println("        - thickness: 0.5");
        console.println("          num_elements: 2      # elements through this layer");
        console.println("          pid: 9001            # optional: this layer's PID (default: automatic)");
        console.println("          material_card: |");
        console.println("            *MAT_ELASTIC");
        console.println("            $#     mid        ro         e        pr");
        console.println("                    10       2.0      1000      0.35");
        console.println("        - thickness: 0.2");
        console.println("          material_card: |");
        console.println("            *MAT_ELASTIC");
        console.println("            ...");
        std::cout << "\n";
        console.println("Notes:");
        console.println("  - Input must be an extrusion: same node count in every thickness column");
        console.println("  - thickness values act as ratios, scaled to the part's real thickness");
        console.println("  - Each layer gets a new PID/MID; the old PID stays as an empty part");
        console.println("  - PID: layers[].pid pins one layer, pid_start moves the automatic run to a free band");
        console.println("    (default = max PID + 1). A pid already used by the model exits 1 — nothing is renumbered");
        console.println("  - References to that empty PID are migrated where possible; leftovers exit 1 (pid_refs: warn)");
        console.println("    --strict-no-write (or strict_no_write: true): leftovers write nothing and go to the console");
        console.println("  - disconnect op can follow restack for CZM/Peri separation");
        console.println("  - See examples/assemble_display/restack_guide.md for full docs");
    } else if (helpCmd == "bend") {
        console.println("Usage: KooRemapper bend <config.yaml>");
        std::cout << "\n";
        console.println("Apply bending deformation and optional prestress to a part.");
        console.println("Supports formula-based or dat-file curvature input.");
        std::cout << "\n";
        console.println("YAML Config Format:");
        console.println("  base_model: flat.k");
        console.println("  output: bent");
        console.println("  material:                  # optional E, nu (default: each part's own *MAT; exit 1 when none)");
        console.println("    E: 210000");
        console.println("    nu: 0.3");
        console.println("  operations:");
        console.println("    - type: bend");
        console.println("      target_pid: 1            # 0 or omitted = all parts");
        console.println("      plane: xy                # xy | yz | zx  (x1,x2 = X,Y | Y,Z | Z,X)");
        console.println("      mode: deform             # deform: move nodes + the stress of that bending | stress: nodes stay, opposite sign");
        console.println("      source: formula          # formula | dat | dat_pair");
        console.println("      expression: \"0.001*x1\"   # source: formula -> deflection w(x1, x2)");
        console.println("      # source: dat      -> dat_file: deflection.dat");
        console.println("      # source: dat_pair -> dat_top: top.dat  +  dat_bottom: bottom.dat");
        std::cout << "\n";
        console.println("Formula variables:");
        console.println("  x1, x2  Coordinates relative to bounding box min");
        console.println("  L1, L2  Bounding box dimensions");
        console.println("  pi      3.14159...");
        std::cout << "\n";
        console.println("Deflection grid file (dat):");
        console.println("  Whitespace-separated matrix mapped onto the part's in-plane bounding box.");
        console.println("  Column 0 = x1 min, last column = x1 max; row 0 = x2 MAX, last row = x2 min.");
        console.println("  Values are deflections in model length units.");
    } else if (helpCmd == "indent") {
        console.println("Usage: KooRemapper indent <config.yaml>");
        std::cout << "\n";
        console.println("Apply indentation or embossing deformation and prestress.");
        console.println("Punch outline: polygon or spline (closed loop of >= 3 points).");
        std::cout << "\n";
        console.println("YAML Config Format:");
        console.println("  base_model: flat.k");
        console.println("  output: indented");
        console.println("  operations:");
        console.println("    - type: indent");
        console.println("      target_pid: 1");
        console.println("      plane: xy                # xy | yz | zx");
        console.println("      direction: -z            # +z | -z | +x | -x | +y | -y (punch direction)");
        console.println("      depth: 0.5               # > 0 indent, < 0 emboss (must be non-zero)");
        console.println("      r1: 2.0                  # bottom-side transition arc radius (> 0)");
        console.println("      r2: 0.5                  # surface-side transition arc radius (> 0)");
        console.println("      stress: true             # compute prestress");
        console.println("      shape:");
        console.println("        type: polygon          # polygon | spline");
        console.println("        points:                # flat-bottom outline, model coordinates (x1, x2) of the plane");
        console.println("          - [0, 0]");
        console.println("          - [5, 0]");
        console.println("          - [5, 5]");
        console.println("          - [0, 5]");
        std::cout << "\n";
        console.println("Notes:");
        console.println("  Inside the outline the part is pushed flat by depth; outside it returns to the");
        console.println("  surface through an r1 arc then an r2 arc (transition width r1 + r2).");
        console.println("  shell_thickness  Shell stress thickness (0 = from *SECTION_SHELL)");
    } else if (helpCmd == "formstrain") {
        console.println("Usage: KooRemapper formstrain <config.yaml>");
        std::cout << "\n";
        console.println("Compute plastic strain from shell mesh dihedral angles.");
        console.println("Uses curvature kappa=theta/L to estimate forming EPS.");
        std::cout << "\n";
        console.println("YAML Config Format:");
        console.println("  base_model: bent_shell.k");
        console.println("  output: formstrain_result");
        console.println("  dynain_embed: true          # Embed *INITIAL_STRESS_SHELL (EPS columns) in output");
        console.println("  operations:");
        console.println("    - type: formstrain");
        console.println("      target_pid: 1            # Omit to auto-detect all shell parts");
        console.println("      shell_thickness: 0.3     # Override thickness (optional)");
        console.println("      min_curvature: 0.001     # Ignore flat regions below threshold");
        std::cout << "\n";
        console.println("Notes:");
        console.println("  - Requires bent shell mesh with *ELEMENT_SHELL");
        console.println("  - Reads material sigy from *MAT_024 for EPS scaling");
        console.println("  - EPS merge: max() across overlapping operations (not sum)");
    } else if (helpCmd == "convert") {
        console.println("Usage: KooRemapper convert <config.yaml>");
        std::cout << "\n";
        console.println("Convert element type to quadratic (TET10/HEX20/QUAD8/TRIA6).");
        console.println("Adds mid-side nodes to existing linear elements.");
        std::cout << "\n";
        console.println("YAML Config Format:");
        console.println("  base_model: model.k");
        console.println("  output: result");
        console.println("  operations:");
        console.println("    - type: hex20               # hex20 | tet10 | quad8 | tria6");
        console.println("      target_pid: 1             # Omit to convert all parts");
        console.println("      elform: 23                # Target ELFORM (optional)");
        std::cout << "\n";
        console.println("Supported conversions:");
        console.println("  tet10   TET4  -> TET10 (quadratic tetrahedron)");
        console.println("  hex20   HEX8  -> HEX20 (quadratic hexahedron)");
        console.println("  quad8   QUAD4 -> QUAD8 (quadratic shell)");
        console.println("  tria6   TRIA3 -> TRIA6 (quadratic triangle)");
    } else if (helpCmd == "refine") {
        console.println("Usage: KooRemapper refine <config.yaml>");
        std::cout << "\n";
        console.println("Mesh refinement by subdivision (1:2 or 1:3 split).");
        std::cout << "\n";
        console.println("YAML Config Format:");
        console.println("  base_model: model.k");
        console.println("  output: refined");
        console.println("  operations:");
        console.println("    - type: refine");
        console.println("      target_pid: 1             # Omit to refine all parts");
        console.println("      ratio: 2                  # 2 = 1:2 split, 3 = 1:3 split");
        std::cout << "\n";
        console.println("Supported element types:");
        console.println("  HEX8   ratio 2 -> 8 hexes, ratio 3 -> 27 hexes");
        console.println("  QUAD4  ratio 2 -> 4 quads, ratio 3 -> 9 quads");
        console.println("  TRIA3  ratio 2 -> 4 triangles");
        console.println("  TET4   ratio 2 -> 8 tetrahedra");
    } else if (helpCmd == "elform") {
        console.println("Usage: KooRemapper elform <config.yaml>");
        std::cout << "\n";
        console.println("Change element formulation (ELFORM) in *SECTION_* cards.");
        std::cout << "\n";
        console.println("YAML Config Format:");
        console.println("  base_model: model.k");
        console.println("  output: result");
        console.println("  operations:");
        console.println("    - type: elform");
        console.println("      target_pid: 1             # Omit to change all matching parts");
        console.println("      target_elform: 23         # Target ELFORM value");
        std::cout << "\n";
        console.println("Common ELFORM values (solid):");
        console.println("  1   1-point reduced integration (default HEX8)");
        console.println("  2   Full integration (2x2x2)");
        console.println(" 10   1-point tetrahedron");
        console.println(" 13   1-point nodal pressure tetrahedron");
        console.println(" 16   5-point tet (improved)");
        console.println(" 23   HEX20 quadratic");
        std::cout << "\n";
        console.println("Common ELFORM values (shell):");
        console.println("  2   Belytschko-Tsay (default)");
        console.println(" 16   Fully integrated (reduced membrane hourglass)");
    } else if (helpCmd == "disconnect") {
        console.println("Usage: KooRemapper disconnect <config.yaml>");
        std::cout << "\n";
        console.println("Decohere conformal mesh interface for fracture modeling.");
        console.println("Splits shared nodes at part boundaries.");
        std::cout << "\n";
        console.println("YAML Config Format:");
        console.println("  base_model: model.k");
        console.println("  output: result");
        console.println("  operations:");
        console.println("    - type: disconnect");
        console.println("      mode: czm                 # czm | full | mefem");
        console.println("      target_pid: 1             # Interface part (czm/mefem) or 0=all");
        console.println("      cohesive_part_id: 99      # CZM cohesive part ID (czm mode)");
        console.println("      failure_strain: 0.5       # CZM failure strain");
        std::cout << "\n";
        console.println("Modes:");
        console.println("  full    Split all shared nodes -> independent parts");
        console.println("  czm     Insert cohesive zone elements at interface");
        console.println("  mefem   Insert MEFEM (mesh-free) peridynamic elements");
    } else if (helpCmd == "warpage") {
        console.println("Usage: KooRemapper warpage <config.yaml>");
        std::cout << "\n";
        console.println("Apply warpage deflection field to shell or solid parts.");
        console.println("Reads a measured warpage grid (dat) and deforms the mesh or writes prestress.");
        std::cout << "\n";
        console.println("YAML Config Format:");
        console.println("  base_model: flat.k");
        console.println("  output: warped");
        console.println("  operations:");
        console.println("    - type: warpage");
        console.println("      target_pid: 1");
        console.println("      dat_file: warpage.dat     # measured deflection grid (relative to the YAML folder)");
        console.println("      plane: xy                 # xy | yz | zx");
        console.println("      deflection_axis: +z       # +z | -z | +x | -x | +y | -y");
        console.println("      unit: um                  # um (default) | mm | m  (unit of the grid values)");
        console.println("      mode: prestress           # prestress (default, initial stress) | deform (move nodes)");
        console.println("      morph_factor: 1.0         # deflection scale (> 0)");
        console.println("      finite_strain: true       # true: von Karman (default) | false: Kirchhoff");
        console.println("      outside_behavior: zero    # zero (default) | clamp | extrapolate");
        console.println("      mask_value: 9999          # grid value treated as missing (interpolated)");
        console.println("      # data_bbox:              # grid extent in plane coordinates (default: part bbox)");
        console.println("      #   x_min: 0.0");
        console.println("      #   x_max: 100.0");
        console.println("      #   y_min: 0.0");
        console.println("      #   y_max: 100.0");
        std::cout << "\n";
        console.println("Notes:");
        console.println("  - dat file: whitespace-separated matrix (rows x columns of deflection values),");
        console.println("    column 0 = plane axis-1 min, row 0 = plane axis-2 MIN (bend dat uses row 0 = max)");
        console.println("  - Bilinear interpolation between grid points");
    } else if (helpCmd == "offset") {
        console.println("Usage: KooRemapper offset <config.yaml>");
        std::cout << "\n";
        console.println("Extrude surface elements to solid HEX8 layer(s).");
        console.println("Supports tied, CZM, and contact connection modes.");
        std::cout << "\n";
        console.println("YAML Config Format:");
        console.println("  base_model: model.k");
        console.println("  output: result");
        console.println("  operations:");
        console.println("    - type: offset");
        console.println("      source_pid: 1             # Source surface part");
        console.println("      element_type: solid       # solid | tshell | shell");
        console.println("      thickness: 1.0            # Offset distance");
        console.println("      num_layers: 1             # Number of layers");
        console.println("      offset_direction: +z      # +x|-x|+y|-y|+z|-z|+normal|-normal");
        console.println("      connection_mode: tied     # tied | czm | contact | none");
        console.println("      new_pid: 10               # New part ID");
        console.println("      use_local_normals: false  # Per-node averaged normals");
        console.println("      thickness_formula: \"1.0+0.01*x\"  # Variable thickness");
        console.println("      material_card: |          # Inline material definition");
        console.println("        *MAT_ELASTIC");
        console.println("        $#     mid        ro         e        pr");
        console.println("             @MID@       2.0      1000      0.35");
        std::cout << "\n";
        console.println("Notes:");
        console.println("  - The MID field (@MID@, a number or any label) is replaced with the assigned material ID");
        console.println("  - Keep each card value inside its 10-column field (LS-DYNA fixed format)");
        console.println("  - use_local_normals improves quality on curved surfaces");
        console.println("  - region: bbox/nodeId/elementId filters source surface");
        console.println("  - See examples/offset/README.md for full examples");
    } else if (helpCmd == "wrap") {
        console.println("Usage: KooRemapper wrap <config.yaml>");
        std::cout << "\n";
        console.println("Apply winding tension prestress (hoop + radial stress).");
        console.println("Models wire/fiber winding or press-fit cylindrical tension.");
        std::cout << "\n";
        console.println("YAML Config Format:");
        console.println("  model: cylinder.k");
        console.println("  output: cylinder_wrapped");
        console.println("  target_pid: [1, 2]           # One or more part IDs");
        console.println("  axis: z                      # Winding axis: x | y | z");
        console.println("  tension: 100.0               # Winding tension [force/length]");
        console.println("  center: [0.0, 0.0]           # Axis center (optional, auto-detect)");
        console.println("  material:");
        console.println("    E: 210000.0");
        console.println("    nu: 0.3");
        std::cout << "\n";
        console.println("Notes:");
        console.println("  - Generates hoop (circumferential) + radial prestress dynain");
        console.println("  - Use with 'relax' command or dynamic_relaxation: true for");
        console.println("    equilibration before main analysis");
    } else if (helpCmd == "cclip") {
        console.println("Usage: KooRemapper cclip <config.yaml>");
        std::cout << "\n";
        console.println("Replace hex box parts (smartphone spring contacts) with C-shaped");
        console.println("shell-strip clips calibrated to measured force-deflection data,");
        console.println("written in the pressed state with *INITIAL_STRESS_SHELL.");
        std::cout << "\n";
        console.println("Config format:");
        console.println("  model: pba.k");
        console.println("  output: pba_cclip            # writes .k + _cclip_report.json");
        console.println("  mode: analytic               # analytic | deck (LS-DYNA press deck)");
        console.println("  attach: none                 # none | cnrb (foot tied to board)");
        console.println("  stress_output: embed         # embed | include (.dynain + *INCLUDE)");
        console.println("  free_output: false           # also write <output>_free.k (un-pressed)");
        console.println("  element: shell               # shell | solid (through-thickness HEX8)");
        console.println("  axis: auto                   # auto | [+|-]x|y|z (press-from side)");
        console.println("  open: \"+\"                    # C bulge direction along length axis");
        console.println("  calibration:");
        console.println("    point: {deflection: 0.15, force: 1.2}   # or curve: [[d,F],...]");
        console.println("    tolerance: 0.05");
        console.println("  clips:");
        console.println("    - pid: 2                   # or match_part: \"CCLIP_*\" or auto: true");
        console.println("      overtravel: 0.15         # free height = installed + overtravel");
        std::cout << "\n";
        console.println("Notes:");
        console.println("  - Original PID is kept (SET/CONTACT references survive)");
        console.println("  - Stiffness solved in closed form; fails if error > tolerance");
        console.println("  - Prestress moment field equilibrates the working contact force");
        console.println("  - Verify outputs with tools/cclip_check.py (no solver needed)");
    } else {
        return false;
    }
    return true;
}

// op 상세 = 한글 요약·사용법 + 영문 상세(있으면) + 검증된 사례·주의
static void printOpHelp(ConsoleOutput& console, const help::OpHelp& op) {
    help::printHeader(std::cout, op);
    std::cout << "\n";
    std::cout.flush();
    printLegacyHelp(console, op.name);
    std::cout.flush();
    help::printExample(std::cout, op);
    std::cout.flush();
}

// KooRemapper help [<op> | <검색어...> | all]
static int runHelp(ConsoleOutput& console, int argc, char* argv[]) {
    if (argc <= 2) {
        help::printOverview(std::cout, VERSION);
        return 0;
    }
    std::string query;
    for (int i = 2; i < argc; ++i) {
        if (i > 2) query += " ";
        query += argv[i];
    }
    if (query == "all") {
        help::printOverview(std::cout, VERSION);
        for (const auto& op : help::catalog()) {
            std::cout << "\n";
            printOpHelp(console, op);
        }
        return 0;
    }
    if (const auto* op = help::find(query)) {
        printOpHelp(console, *op);
        return 0;
    }
    auto hits = help::search(query);
    if (hits.size() == 1) {
        printOpHelp(console, *hits[0]);
        return 0;
    }
    if (hits.empty()) {
        console.error("No op matches '" + query + "'. Run 'KooRemapper help' for the list.");
        return 1;
    }
    std::cout << "'" << query << "' 검색 결과 " << hits.size() << "건 — KooRemapper help <op> 로 상세\n\n";
    for (const auto* op : hits) {
        std::string n = op->name;
        n.resize(std::max<size_t>(n.size(), 16), ' ');
        std::cout << "  " << n << " " << op->summary << "   [" << op->category << "]\n";
    }
    return 0;
}

// `--strict-no-write`(2026-12-03 D18 — 플래그로만 켠다) — restack · merge · assemble · cnrb2spring. pid_refs: strict 에서 못 옮긴 자리가
// 남으면 덱 · dynain · IGA 를 하나도 쓰지 않고 목록을 콘솔로 낸다(YAML `strict_no_write: true` 와 같다). 설정 경로는 플래그가 아닌 첫 인자다
// ★모르는 플래그(「-」 로 시작 — `--strict-nowrite` 같은 오타)는 badOpt 에 담는다(2026-12-04 · 리뷰) — 부르는 쪽이 다른 플래그 명령
//   (extract-surface · neutralaxis …)과 같이 「Unknown option: X」 rc 1 로 멈춘다. 예전엔 설정 경로 뒤의 오타를 말없이 버려 플래그 없이 돌았다
static std::string configArgWithStrictNoWrite(int argc, char* argv[], bool& strictNoWrite, std::string& badOpt) {
    strictNoWrite = false;
    badOpt.clear();
    std::string cfg;
    for (int i = 2; i < argc; ++i) {
        const std::string a = argv[i];
        if (a == "--strict-no-write") strictNoWrite = true;
        else if (a.size() > 1 && a[0] == '-') { if (badOpt.empty()) badOpt = a; }
        else if (cfg.empty()) cfg = a;
    }
    return cfg;
}

static int runMain(int argc, char* argv[]) {
#ifdef _WIN32
    // Set console output to UTF-8 so Korean/Unicode help text renders correctly
    SetConsoleOutputCP(65001);
    SetConsoleCP(65001);
#endif
    ConsoleOutput console;

    // Check for subcommand
    if (argc < 2) {
        help::printOverview(std::cout, VERSION);
        return 1;
    }

    std::string command = argv[1];

    // Version command
    if (command == "version" || command == "--version" || command == "-v") {
        console.println("KooRemapper version " + std::string(VERSION));
        return 0;
    }

    // Help command
    if (command == "help" || command == "--help" || command == "-h") {
        return runHelp(console, argc, argv);
    }

    // <op> --help / -h
    if (argc == 3 && (std::string(argv[2]) == "--help" || std::string(argv[2]) == "-h")) {
        if (const auto* op = help::find(command)) {
            printOpHelp(console, *op);
            return 0;
        }
    }

    // ★명령줄의 설정 YAML 을 「이 실행이 읽는 파일」로 적어 둔다(2026-11-07) — 모든 op 의 쓰기 관문(`output_guard`)이 쓸 파일을
    //   이것과도 견준다. output 이 설정 파일이면 쓰기가 설정을 지운다(다시 돌릴 수도 없다). 산출을 명령줄의 .yaml 로 받는 op 은 없다
    for (int i = 2; i < argc; ++i) {
        std::string a = argv[i];
        std::string low = a;
        for (auto& c : low) c = (char)std::tolower((unsigned char)c);
        const bool yamlName = (low.size() > 5 && low.compare(low.size() - 5, 5, ".yaml") == 0) ||
                              (low.size() > 4 && low.compare(low.size() - 4, 4, ".yml") == 0);
        std::error_code ec;
        if (yamlName && std::filesystem::is_regular_file(a, ec)) KooRemapper::output_guard::noteConfig(a);
    }

    // Map command
    // @lat: [[commands/map]]
    if (command == "map") {
        // Parse options
        bool useParallel = true;  // Default: parallel mode
        bool forcePositive = false;
        bool flipX = false, flipY = false, flipZ = false;
        bool flipInX = false, flipInY = false, flipInZ = false;
        std::string bboxAlignMode = "none";   // none | source | target
        double bboxAlignMaxDrift = 2.0;       // percent
        bool sawBboxAlignCli = false;
        bool sawBboxDriftCli = false;
        std::set<int> targetPids;             // empty = all parts (default)
        std::vector<std::string> positionalArgs;

        auto parseIntList = [](const std::string& s, std::set<int>& out) {
            // Accept "1", "1,2,3", "1 2 3" — 수가 아닌 값(`x` · `1-3` · 빈 값)은 rc 1(2026-12-23 · 예전엔 그 칸을 버려 모든 파트를 매핑했다)
            std::string buf;
            int n = 0;
            for (char c : s + ",") {
                if (c == ',' || c == ' ' || c == '\t') {
                    if (!buf.empty()) { out.insert(KooRemapper::yamlInt("--target-pids", buf)); buf.clear(); ++n; }
                } else {
                    buf.push_back(c);
                }
            }
            if (n == 0) throw KooRemapper::YamlNumberError("--target-pids 값이 비었다 — 1,2 처럼 파트 번호를 적어라");
        };

        for (int i = 2; i < argc; ++i) {
            std::string arg = argv[i];
            if (arg == "--single" || arg == "-s") {
                useParallel = false;
            } else if (arg == "--force-positive" || arg == "--fp") {
                forcePositive = true;
            } else if (arg == "--flip-x") {
                flipX = true;
            } else if (arg == "--flip-y") {
                flipY = true;
            } else if (arg == "--flip-z") {
                flipZ = true;
            } else if (arg == "--flip-input-x") {
                flipInX = true;
            } else if (arg == "--flip-input-y") {
                flipInY = true;
            } else if (arg == "--flip-input-z") {
                flipInZ = true;
            } else if (arg == "--bbox-align" && i + 1 < argc) {
                bboxAlignMode = argv[++i];
                sawBboxAlignCli = true;
            } else if (arg == "--bbox-align-max-drift" && i + 1 < argc) {
                try { bboxAlignMaxDrift = std::stod(argv[++i]); sawBboxDriftCli = true; }
                catch (...) {
                    console.error("Invalid value for --bbox-align-max-drift");
                    return 1;
                }
            } else if ((arg == "--target-pid" || arg == "--target-pids") && i + 1 < argc) {
                parseIntList(argv[++i], targetPids);
            } else if (arg.rfind("--target-pid", 0) == 0) {   // 값이 없거나 `--target-pids=1` — 예전엔 말없이 건너뛰어 모든 파트를 매핑했다
                console.error("[map] " + arg + " — 파트 번호는 한 칸 띄어 --target-pids 1,2 로 준다");
                return 1;
            } else if (arg[0] != '-') {
                positionalArgs.push_back(arg);
            } else {   // 다른 명령과 같다(2026-12-23 — 예전엔 말없이 건너뛰어 `--flipx` 가 뒤집지 않은 산출을 rc 0 으로 냈다)
                console.error("Unknown option: " + arg + (arg == "--bbox-align" || arg == "--bbox-align-max-drift" ? " — 값이 없다" : ""));
                return 1;
            }
        }
        if (positionalArgs.size() > 3) {   // 예전엔 넷째부터 말없이 버리고 셋째를 산출로 덮어썼다(2026-12-23)
            console.error("[map] 인자가 " + std::to_string(positionalArgs.size()) + " 개다 — <bent> <flat> <output> 셋만 받는다(넘친 첫 인자: " + positionalArgs[3] + ")");
            return 1;
        }

        // YAML mode: single positional arg ending in .yaml/.yml replaces the
        // 3-positional + flag form. All options (including bent/flat/output
        // paths and flip flags) come from the YAML. CLI flags act as
        // overrides (CLI takes precedence over YAML).
        auto endsWith = [](const std::string& s, const std::string& suf) {
            return s.size() >= suf.size() &&
                   s.compare(s.size() - suf.size(), suf.size(), suf) == 0;
        };
        bool yamlMode = (positionalArgs.size() == 1 &&
                         (endsWith(positionalArgs[0], ".yaml") ||
                          endsWith(positionalArgs[0], ".yml")));

        std::string bentPath, flatPath, outputPath;

        // Optional prestress chaining state populated by YAML reader.
        bool   pre_enabled = false;
        std::string pre_output;
        std::string pre_strainType = "green";  // green | engineering | log
        double pre_E = 0.0;
        double pre_nu = std::nan("");   // 안 적음 — 0 은 적은 값이다
        bool   pre_csv = false;

        if (yamlMode) {
            // Minimal flat YAML reader for the map config schema.
            //   bent: <path>
            //   flat: <path>
            //   output: <path>
            //   parallel: true|false       (optional, default true)
            //   force_positive: true|false (optional, default false)
            //   flip_x: true|false         (optional, default false)
            //   flip_y: true|false         (optional, default false)
            //   flip_z: true|false         (optional, default false)
            //
            //   prestress:                 (optional; when present + enabled,
            //     enabled: true             generates a dynain from the mapped
            //     output: detail_stress.dynain
            //     strain_type: green       # green | engineering
            //     E:  210000.0             # MPa, optional (omit -> K-file *MAT of the reference; strain only if none)
            //     nu: 0.3                  # optional
            //     csv: false               # optional, write CSV instead of dynain
            //   )
            // Comments start with '#'. Unknown keys are ignored with a warning.
            {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
                std::string tabLine;
                if (KooRemapper::yamlScanTabIndent(positionalArgs[0], tabLine)) {
                    console.error(KooRemapper::yamlTabIndentMessage("map", tabLine));
                    return 1;
                }
            }
            KooRemapper::YamlIn yf(positionalArgs[0]);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
            if (!yf.is_open()) {
                console.error(yf.error().empty() ? "Cannot open YAML config: " + positionalArgs[0] : yf.error());
                return 1;
            }
            KooRemapper::yamlSkipBOM(yf);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다
            auto trim = [](std::string s) {
                size_t a = s.find_first_not_of(" \t\r\n");
                size_t b = s.find_last_not_of(" \t\r\n");
                if (a == std::string::npos) return std::string();
                return s.substr(a, b - a + 1);
            };
            // 값을 감싼 따옴표를 푼다 — 공통 규칙(util/YamlComment.h · 큰따옴표 안 이스케이프 \uXXXX 도 · 작은따옴표 안 '' 는 ' 하나).
            //   예전엔 바깥 따옴표만 벗겨 pyKooCAE 가 비 ASCII 경로를 큰따옴표 "\uD55C…" 로 쓰면 그 글자 그대로인 파일을 찾았다(2026-12-03)
            auto stripQuotes = [](std::string s) {
                return KooRemapper::yamlDecodeQuotedScalar(s);
            };
            // Track which keys were set in YAML so CLI flags can override.
            bool yamlForce = false, yamlFlipX = false, yamlFlipY = false, yamlFlipZ = false;
            bool yamlFlipInX = false, yamlFlipInY = false, yamlFlipInZ = false;
            bool yamlParallel = useParallel;
            bool sawForce = false, sawFlipX = false, sawFlipY = false, sawFlipZ = false, sawParallel = false;
            bool sawFlipInX = false, sawFlipInY = false, sawFlipInZ = false;
            std::string yamlBboxAlign;
            double yamlBboxDrift = 2.0;
            bool sawBboxAlignYaml = false, sawBboxDriftYaml = false;

            std::string line;
            std::string section;       // "" or "prestress"
            int sectionIndent = -1;    // tracks the prestress block's indent
            while (std::getline(yf, line)) {
                // 예전엔 줄의 첫 '#' 에서 잘라 'output: "map # kept.k"' 가 '"map' 파일이 되고 'map#1.k' 가 'map' 이 됐다
                std::string body = trim(line);
                if (body.empty() || body[0] == '#') continue;
                int indent = 0;
                while (indent < (int)line.size() &&
                       (line[indent] == ' ' || line[indent] == '\t')) ++indent;
                size_t colon = yamlStripComment(body).find(':');
                if (colon == std::string::npos) continue;
                std::string key = trim(body.substr(0, colon));
                std::string val = stripQuotes(trim(yamlStripComment(body.substr(colon + 1))));
                if (key == "target_pid" || key == "target_pids") {   // 예전엔 모르는 키 경고 뒤 모든 파트를 매핑했다(2026-12-23 · rc 1)
                    console.error("[map] map 설정은 " + key + " 를 읽지 않는다 — 대상 파트는 명령 인자 --target-pids 1,2 로 준다");
                    return 1;
                }

                // Section bookkeeping
                if (indent == 0) {
                    section.clear();
                    sectionIndent = -1;
                    if (val.empty() && key == "prestress") {
                        section = "prestress";
                        sectionIndent = 0;
                        pre_enabled = true;  // presence of section enables it by default
                        continue;
                    }
                } else if (sectionIndent < 0 || indent <= sectionIndent) {
                    section.clear();
                }

                if (section == "prestress") {
                    if      (key == "enabled")     pre_enabled = KooRemapper::yamlBool(key, val, pre_enabled);
                    else if (key == "output")      pre_output = val;
                    else if (key == "strain_type") pre_strainType = val;
                    // 수 칸은 값 전체가 수일 때만(사용자 결정 Q3 · U4 — 못 읽으면 「<키> 를 수로 읽지 못했다」 rc 1 · 예전엔 「1,5」 를 1 로 ·
                    //   못 읽으면 기본값으로 떨어뜨렸다)
                    else if (key == "E")        { pre_E = KooRemapper::yamlReal("E", val); }
                    else if (key == "nu")       { pre_nu = KooRemapper::yamlReal("nu", val); }
                    else if (key == "csv")         pre_csv = KooRemapper::yamlBool(key, val, pre_csv);
                    continue;
                }

                if      (key == "bent")           bentPath = val;
                else if (key == "flat")           flatPath = val;
                else if (key == "output")         outputPath = val;
                else if (key == "parallel")     { yamlParallel = KooRemapper::yamlBool(key, val, yamlParallel); sawParallel = true; }
                else if (key == "force_positive"){ yamlForce = KooRemapper::yamlBool(key, val, yamlForce); sawForce = true; }
                else if (key == "flip_x")       { yamlFlipX = KooRemapper::yamlBool(key, val, yamlFlipX); sawFlipX = true; }
                else if (key == "flip_y")       { yamlFlipY = KooRemapper::yamlBool(key, val, yamlFlipY); sawFlipY = true; }
                else if (key == "flip_z")       { yamlFlipZ = KooRemapper::yamlBool(key, val, yamlFlipZ); sawFlipZ = true; }
                else if (key == "flip_input_x") { yamlFlipInX = KooRemapper::yamlBool(key, val, yamlFlipInX); sawFlipInX = true; }
                else if (key == "flip_input_y") { yamlFlipInY = KooRemapper::yamlBool(key, val, yamlFlipInY); sawFlipInY = true; }
                else if (key == "flip_input_z") { yamlFlipInZ = KooRemapper::yamlBool(key, val, yamlFlipInZ); sawFlipInZ = true; }
                else if (key == "bbox_align")   { yamlBboxAlign = val; sawBboxAlignYaml = true; }
                else if (key == "bbox_align_max_drift") {   // 값 전체가 수(Q3 · U4 — 예전엔 못 읽으면 경고 뒤 기본값 2 % 로 돌았다 · rc 0)
                    yamlBboxDrift = KooRemapper::yamlReal("bbox_align_max_drift", val);
                    sawBboxDriftYaml = true;
                }
                else if (key == "prestress")    { /* handled above as section */ }
                else {
                    console.warning("Unknown YAML key in map config: " + key);
                }
            }
            if (bentPath.empty() || flatPath.empty() || outputPath.empty()) {
                console.error("YAML config missing required keys (bent, flat, output)");
                return 1;
            }
            // CLI flags override YAML values when explicitly passed.
            if (sawParallel && useParallel) useParallel = yamlParallel;  // CLI --single sets useParallel=false; respect that
            if (sawForce  && !forcePositive) forcePositive = yamlForce;
            if (sawFlipX  && !flipX)         flipX         = yamlFlipX;
            if (sawFlipY  && !flipY)         flipY         = yamlFlipY;
            if (sawFlipZ  && !flipZ)         flipZ         = yamlFlipZ;
            if (sawFlipInX && !flipInX)      flipInX       = yamlFlipInX;
            if (sawFlipInY && !flipInY)      flipInY       = yamlFlipInY;
            if (sawFlipInZ && !flipInZ)      flipInZ       = yamlFlipInZ;
            if (sawBboxAlignYaml && !sawBboxAlignCli) bboxAlignMode = yamlBboxAlign;
            if (sawBboxDriftYaml && !sawBboxDriftCli) bboxAlignMaxDrift = yamlBboxDrift;
        } else {
            if (positionalArgs.size() < 3) {
                console.error("Usage: KooRemapper map [--single] [--force-positive] "
                              "[--flip-x|y|z] <bent_mesh> <flat_mesh> <output>");
                console.println("       KooRemapper map <config.yaml>");
                console.println("Options:");
                console.println("  --single, -s         Use single-threaded mode (default: parallel)");
                console.println("  --force-positive,    Force every mapped solid Jacobian positive by");
                console.println("    --fp               swapping connectivity (overrides source sign).");
                console.println("                       Use when source mesh has unreliable winding.");
                console.println("  --flip-x             Mirror output along global X (negate node X).");
                console.println("  --flip-y             Mirror output along global Y.");
                console.println("  --flip-z             Mirror output along global Z. Combine multiple");
                console.println("                       (e.g. --flip-x --flip-z) to compose reflections.");
                console.println("                       Solid connectivity is swapped automatically when");
                console.println("                       odd-parity flips would otherwise invert Jacobian");
                console.println("                       (every shape; a shape whose node order is unknown");
                console.println("                       stops the run with exit code 1 and no output).");
                console.println("  --flip-input-x|y|z   PRE-map detail flat mirror. Mirrors detail BEFORE");
                console.println("                       mapping so its features land on the OPPOSITE face");
                console.println("                       of the bent target while keeping the result's");
                console.println("                       global coordinates unchanged. Use for slit/hole");
                console.println("                       face swap independent of bent location.");
                console.println("  --bbox-align <mode>  Auto-rescale to remove uniform stretch in mapping.");
                console.println("                       mode = source: rescale detail flat to bent ijk lengths");
                console.println("                              target: rescale bent to detail XYZ lengths");
                console.println("                              none  : default, no rescaling");
                console.println("                       Eliminates axial-bias bending stress asymmetry caused");
                console.println("                       by detail/target bbox mismatch.");
                console.println("  --bbox-align-max-drift <pct>");
                console.println("                       Reject scaling if any axis ratio drifts beyond this");
                console.println("                       percent. Default 2.0%. Safety guard for big mismatches.");
                console.println("YAML config (alternative to positional args):");
                console.println("  bent: <bent.k>");
                console.println("  flat: <flat.k>");
                console.println("  output: <out.k>");
                console.println("  parallel: true            # optional");
                console.println("  force_positive: false     # optional");
                console.println("  flip_x: false             # optional, output mirror");
                console.println("  flip_y: false             # optional");
                console.println("  flip_z: true              # optional");
                console.println("  flip_input_x: false       # optional, PRE-map detail flat mirror");
                console.println("  flip_input_y: false       # (slit/hole face swap; result coords unchanged)");
                console.println("  flip_input_z: true        # ");
                console.println("  bbox_align: source        # optional: source|target|none");
                console.println("  bbox_align_max_drift: 2.0 # optional, percent (reject above)");
                console.println("  prestress:                # optional, chain prestress after map");
                console.println("    enabled: true");
                console.println("    output: detail_stress.dynain");
                console.println("    strain_type: green      # green | engineering");
                console.println("    E:  210000.0            # MPa, optional (omit = K-file *MAT of the reference; strain only if none)");
                console.println("    nu: 0.3                 # optional");
                console.println("    csv: false              # optional");
                console.println("Diagnostics:");
                console.println("  Set KOO_MAP_DEBUG=1 to print orientation correction internals.");
                return 1;
            }
            bentPath = positionalArgs[0];
            flatPath = positionalArgs[1];
            outputPath = positionalArgs[2];
        }

        // ★쓰기 관문(2026-11-07 · output_guard) — 무엇이든 쓰기 전에, 이 실행이 쓸 파일 전부(산출 · 임시 평판 · 고리 prestress 의
        //   dynain · 메시 사본 · CSV)를 읽는 파일(bent · flat 과 그 인클루드 · 설정)과 견준다. 예전엔 prestress.output 이 flat 이면
        //   메시 사본이 기준 메시를 덮었고, output 이 flat 이면 고리가 덮인 flat 을 기준으로 0 응력을 rc 0 으로 냈다
        std::vector<KooRemapper::output_guard::Input> mapReads = KooRemapper::output_guard::modelInputs(bentPath, "bent");
        for (auto& r : KooRemapper::output_guard::modelInputs(flatPath, "flat")) mapReads.push_back(std::move(r));
        {
            std::vector<std::string> writes{outputPath};
            std::string alignLow = bboxAlignMode;
            for (auto& c : alignLow) c = (char)std::tolower((unsigned char)c);
            // 앞처리 평판 임시 파일 — flip_input 이나 bbox_align: source 가 평판을 바꾸면 runMapping 이 쓴다
            if (flipInX || flipInY || flipInZ || alignLow == "source") writes.push_back(outputPath + ".kr_tmp_preproc_flat.k");
            const bool chain = yamlMode && pre_enabled && !pre_output.empty();
            if (chain) {
                if (const std::string bad = ModelAssembler::givenMaterialRefusal("prestress", pre_E, pre_nu, "`prestress:` 아래"); !bad.empty()) { console.error(bad); return 1; }
                if (flipX || flipY || flipZ) writes.push_back(outputPath + ".kr_tmp_flipped_ref.k");
                // ★고리 prestress 가 쓸 이름은 재료가 있는지에 달렸다 — runPrestress 와 같은 판정을 map 이 쓰기 **전에** 한다(2026-11-07).
                //   예전엔 재료가 없을 때 CSV(prestress.output 그 자리)가 map 산출을 덮는 것을 map 이 산출을 쓴 뒤에야 보았다.
                //   재료가 있으면 메시 사본이 map 산출 그 자리인 것은 문서의 쓰임이다(foo.k + foo.dynain)
                auto chainWrites = [&](bool hasMaterial) {
                    const PrestressOutputs po = prestressOutputs(pre_output, hasMaterial);
                    std::vector<std::string> w;
                    if (hasMaterial) {
                        w.push_back(po.dynain);
                        if (!KooRemapper::include_closure::sameFile(po.mesh, outputPath)) w.push_back(po.mesh);
                    }
                    if (pre_csv || !hasMaterial) w.push_back(po.csv);
                    return w;
                };
                auto withChain = [&](bool hasMaterial) {
                    auto w = writes;
                    const auto c = chainWrites(hasMaterial);
                    w.insert(w.end(), c.begin(), c.end());
                    return w;
                };
                // 재료 — E · nu 를 주면 있다. 아니면 평판(과 그 인클루드)의 *MAT 다 — 하나라도 있으면 dynain 을 쓰거나 멈춘다(runPrestress 와 같다 · 2026-12-23).
                // 두 경우의 판정이 갈릴 때만 평판을 읽어 정한다(큰 평판을 한 번 더 읽지 않게)
                bool hasMaterial = true;
                if (!(pre_E > 0)) {
                    std::string why;
                    const bool clashWith = KooRemapper::output_guard::findClash(withChain(true), mapReads, why);
                    const bool clashWithout = KooRemapper::output_guard::findClash(withChain(false), mapReads, why);
                    if (clashWith != clashWithout) {
                        std::map<int, std::string> none;   // 못 읽는 평판이면 runMapping 이 아무것도 쓰기 전에 멈춘다
                        ModelAssembler::partMaterialsOf(flatPath, {}, none, hasMaterial);
                    }
                }
                writes = withChain(hasMaterial);
            }
            if (KooRemapper::output_guard::refuse("map", writes, mapReads, console)) return 1;
        }

        printBanner(console);
        // ★이 실행이 만든 임시 파일(앞처리 평판 · 뒤집은 기준)은 성공이든 실패든 이 블록을 나갈 때 지운다(2026-11-07) — 예전엔
        //   runMapping 이 앞처리 평판을 쓴 뒤 실패하거나 고리가 앞에서 멈추면(strain_type · 뒤집기 실패) 남았다. 이 실행이 쓴 것만 —
        //   쓰기 관문이 이 이름들을 입력과 견줬으니 입력은 아니다
        struct RunTemps {
            std::vector<std::string> paths;
            ~RunTemps() { for (const auto& p : paths) std::remove(p.c_str()); }
        } runTemps;
        std::string scaledFlatPath;  // populated by runMapping when flat is preprocessed
        int mapRc = runMapping(bentPath, flatPath, outputPath,
                               console, useParallel, forcePositive, flipX, flipY, flipZ,
                               bboxAlignMode, bboxAlignMaxDrift, &scaledFlatPath,
                               flipInX, flipInY, flipInZ, targetPids);
        if (!scaledFlatPath.empty()) runTemps.paths.push_back(scaledFlatPath);
        if (mapRc != 0) return mapRc;

        // Optional prestress chaining: configured only via YAML (CLI form
        // does not accept it). After mapping, treat the original FLAT mesh
        // as the reference and the just-written MAPPED file as the deformed
        // configuration, computing strain/stress per the chosen option.
        if (yamlMode && pre_enabled) {
            if (pre_output.empty()) {
                console.error("Prestress section requested but 'output:' "
                              "(dynain/csv path) not set");
                return 1;
            }
            StrainType strainType = StrainType::GREEN_LAGRANGE;
            std::string st = pre_strainType;
            for (auto& c : st) c = (char)std::tolower((unsigned char)c);
            if      (st == "engineering") strainType = StrainType::ENGINEERING;
            else if (!st.empty() && st != "green") {
                // prestress 경로는 engineering 외에는 모두 Green-Lagrange 로 계산한다
                // (StrainTensor::fromDeformationGradient 에 대수 변형률 갈래가 없다).
                // 조용히 다른 변형률로 계산해 내보내지 않는다.
                console.error("Unknown prestress strain_type '" + pre_strainType +
                              "' (allowed: engineering, green)");
                return 1;
            }

            // Reference selection priority:
            //   1. bbox_align=source: use the bbox-scaled flat written by
            //      runMapping (otherwise the un-scaled flat would inject
            //      the same uniform stretch we just removed back as residual
            //      stress in F = ∂x_def/∂X_ref).
            //   2. flip_x/y/z: apply the same flip to the flat reference so
            //      element-local node orderings match between ref and def.
            //      Both 1 and 2 may apply; flip is composed on top of the
            //      scaled flat in that case.
            //   3. Otherwise: use the original flat as-is.
            std::string refFileForPrestress = flatPath;
            std::string tempRefPath;
            if (!scaledFlatPath.empty()) {
                refFileForPrestress = scaledFlatPath;
            }
            bool needFlipRef = (flipX || flipY || flipZ);
            if (needFlipRef) {
                tempRefPath = outputPath + ".kr_tmp_flipped_ref.k";   // `.kr_tmp_` 표지 — 플랫폼이 산출로 올리지 않는다(2026-11-08)
                std::cout << "\n";
                console.info("Generating flip-aligned reference for prestress: "
                             + tempRefPath);
                std::error_code tec;
                const bool tempExisted = std::filesystem::exists(tempRefPath, tec);
                int frc = applyMeshFlipFile(refFileForPrestress, tempRefPath,
                                             flipX, flipY, flipZ, console);
                if (frc == 0 || !tempExisted) runTemps.paths.push_back(tempRefPath);   // 썼거나 쓰다 만 이번 실행의 것
                if (frc != 0) return frc;
                refFileForPrestress = tempRefPath;
            }

            std::cout << "\n";
            console.header("Chained Prestress");
            console.info("Reference (flat): " + refFileForPrestress);
            console.info("Deformed (mapped): " + outputPath);
            console.info("Output: " + pre_output);
            // dynain 머리줄의 기준 이름 — 임시 사본(끝나면 지운다) 대신 원래 평판 이름과 그 사본이 무엇인지(마지막 검토 — 지운
            // 임시 이름 `…kr_tmp_…` 을 댔다 · 표지 앞 판도 `…__preproc_flat.k` 를 댔다)
            std::string refLabel = flatPath;
            if (refFileForPrestress != flatPath) {
                std::string how;
                if (!scaledFlatPath.empty()) how = "pre-processed: bbox_align source / flip_input";
                if (needFlipRef) how += std::string(how.empty() ? "" : ", ") + "mirrored like the output: flip_x/y/z";
                refLabel += " (" + how + " - a temporary copy, removed after the run)";
            }
            int prc = runPrestress(refFileForPrestress, outputPath, pre_output,
                                    pre_E, pre_nu, strainType, pre_csv, console, &mapReads, refLabel, flatPath);
            return prc;   // 임시 파일은 runTemps 가 지운다(성공 · 실패 모두)
        }
        return 0;   // 고리가 없으면 앞처리 평판은 더 쓸 데가 없다 — runTemps 가 지운다
    }

    // Shell-based mapping command
    // @lat: [[commands/shellmap]]
    if (command == "shellmap") {
        double thickness = -1.0;  // Auto-detect
        std::vector<std::string> positionalArgs;

        for (int i = 2; i < argc; ++i) {
            std::string arg = argv[i];
            if (arg == "--thickness" && i + 1 < argc) {
                try {
                    thickness = std::stod(argv[++i]);
                } catch (...) {
                    console.error("Invalid thickness value");
                    return 1;
                }
            } else if (arg[0] != '-') {
                positionalArgs.push_back(arg);
            }
        }

        if (positionalArgs.size() < 3) {
            console.error("Usage: KooRemapper shellmap [--thickness <t>] <bent_shell> <flat_detail> <output>");
            return 1;
        }
        printBanner(console);
        if (const std::string w = KooRemapper::midorder::tet10OrderWarning(positionalArgs[1]); !w.empty()) console.warning(w);   // stackwrap 은 제 자리에서 말한다
        return runShellMapping(positionalArgs[0], positionalArgs[1], positionalArgs[2],
                              thickness, console);
    }

    // Unfold command
    // @lat: [[commands/unfold]]
    if (command == "unfold") {
        if (argc < 4) {
            console.error("Usage: KooRemapper unfold <bent_mesh> <output_flat>");
            return 1;
        }
        printBanner(console);
        return runUnfold(argv[2], argv[3], console);
    }

    // Extract-surface command (REQ-002)
    // @lat: [[commands/extract-surface]]
    if (command == "extract-surface") {
        if (argc < 4) {
            console.error(
                "Usage: KooRemapper extract-surface <solid.k> <output_shell.k> "
                "[--pid N] [--face top|bottom|all] [--output-pid N] [--thickness T]");
            return 1;
        }
        ExtractSurfaceOptions opts;
        std::string solidFile = argv[2];
        std::string outputFile = argv[3];
        for (int i = 4; i < argc; ++i) {
            std::string a = argv[i];
            auto need = [&](const char* name) -> const char* {
                if (i + 1 >= argc) {
                    console.error(std::string("Missing value for ") + name);
                    std::exit(1);
                }
                return argv[++i];
            };
            if (a == "--pid") {
                opts.filterPid = KooRemapper::yamlInt("--pid", need("--pid"));   // 값 전체가 정수(2026-12-23 · 예전엔 「1x」 를 1 로 읽었다)
                if (opts.filterPid < 0) {   // 2026-12-22 — 예전엔 음수가 모든 파트였다
                    console.error("--pid 의 " + std::to_string(opts.filterPid) + " 은 파트 번호가 아니다(1 이상 · 0 = 모든 파트)");
                    return 1;
                }
            }
            else if (a == "--face")      opts.face      = need("--face");
            else if (a == "--output-pid") opts.outputPid = KooRemapper::yamlInt("--output-pid", need("--output-pid"));
            else if (a == "--thickness") {
                const std::string v = need("--thickness");
                char* end = nullptr;
                const double t = std::strtod(v.c_str(), &end);
                if (end == v.c_str() || *end != '\0' || !std::isfinite(t) || t <= 0.0) {
                    console.error("--thickness 는 0 보다 큰 수다(받은 값 '" + v + "')");
                    return 1;
                }
                opts.thickness = t;
            } else if (a == "--mid-surface") {
                opts.midSurface = true;
            } else {
                console.error("Unknown option: " + a);
                return 1;
            }
        }
        if (opts.face != "top" && opts.face != "bottom" && opts.face != "all") {
            console.error("--face must be one of: top, bottom, all (got '" +
                          opts.face + "')");
            return 1;
        }
        printBanner(console);
        return runExtractSurface(solidFile, outputFile, opts, console);
    }

    // Generate command
    // @lat: [[commands/generate]]
    if (command == "generate") {
        // Sub-command: generate box <yaml>
        if (argc >= 3 && std::string(argv[2]) == "box") {
            if (argc < 4) {
                console.error("Usage: KooRemapper generate box <config.yaml>");
                return 1;
            }
            printBanner(console);
            return runGenerateBox(argv[3], console);
        }

        ArgumentParser parser("KooRemapper generate", "Generate example meshes");
        parser.addPositional("type", "Mesh type: teardrop, arc, scurve, helix");
        parser.addPositional("output_prefix", "Prefix for output files");
        parser.addOption("", "dim-i", "Elements in I direction", "10");
        parser.addOption("", "dim-j", "Elements in J direction", "5");
        parser.addOption("", "dim-k", "Elements in K direction", "5");

        // Repack arguments for parser
        int subArgc = argc - 1;
        char** subArgv = argv + 1;

        if (!parser.parse(subArgc, subArgv)) {
            console.error(parser.getError());
            return 1;
        }

        std::string type = parser.getPositional("type");
        std::string prefix = parser.getPositional("output_prefix");

        if (type.empty() || prefix.empty()) {
            console.error("Usage: KooRemapper generate [options] <type> <output_prefix>");
            console.info("Types: teardrop, arc, scurve, helix");
            return 1;
        }

        int dimI = parser.getInt("dim-i").value_or(10);
        int dimJ = parser.getInt("dim-j").value_or(5);
        int dimK = parser.getInt("dim-k").value_or(5);

        printBanner(console);
        return runGenerate(type, prefix, dimI, dimJ, dimK, console);
    }

    // Generate-var command
    // @lat: [[commands/generate]]
    if (command == "generate-var") {
        ArgumentParser parser("KooRemapper generate-var", "Generate variable density mesh");
        parser.addPositional("config", "YAML configuration file");
        parser.addPositional("output", "Output K-file");
        parser.addOption("", "ref", "Reference flat mesh for scaling", "");
        parser.addFlag("", "no-scale", "Ignore the reference mesh file (reference.dimensions still apply)");

        int subArgc = argc - 1;
        char** subArgv = argv + 1;

        if (!parser.parse(subArgc, subArgv)) {
            console.error(parser.getError());
            return 1;
        }

        std::string configFile = parser.getPositional("config");
        std::string outputFile = parser.getPositional("output");
        std::string refFile = parser.getOption("ref");
        bool noScale = parser.hasFlag("no-scale");

        if (configFile.empty() || outputFile.empty()) {
            console.error("Usage: KooRemapper generate-var [options] <config.yaml> <output.k>");
            return 1;
        }

        printBanner(console);
        return runGenerateVar(configFile, outputFile, refFile, noScale, console);
    }

    // Strain command
    // @lat: [[commands/strain]]
    if (command == "strain") {
        ArgumentParser parser("KooRemapper strain", "Calculate strain between meshes");
        parser.addPositional("ref_mesh", "Reference mesh (k-file)");
        parser.addPositional("def_mesh", "Deformed mesh (k-file)");
        parser.addPositional("output", "Output CSV file");
        parser.addOption("", "type", "Strain type: engineering, green, log", "engineering");

        int subArgc = argc - 1;
        char** subArgv = argv + 1;

        if (!parser.parse(subArgc, subArgv)) {
            console.error(parser.getError());
            return 1;
        }

        std::string refFile = parser.getPositional("ref_mesh");
        std::string defFile = parser.getPositional("def_mesh");
        std::string output = parser.getPositional("output");
        std::string strainType = parser.getOption("type");
        if (strainType.empty()) strainType = "engineering";
        // 모르는 값을 조용히 기본값으로 삼키지 않는다 — 오타가 다른 변형률로 계산되어 나갔다
        if (strainType != "engineering" && strainType != "green" && strainType != "log") {
            console.error("Unknown --type '" + strainType + "' (allowed: engineering, green, log)");
            return 1;
        }

        if (refFile.empty() || defFile.empty() || output.empty()) {
            console.error("Usage: KooRemapper strain [options] <ref_mesh> <def_mesh> <output.csv>");
            return 1;
        }

        printBanner(console);
        return runStrain(refFile, defFile, output, strainType, console);
    }

    // Prestress command
    // @lat: [[commands/prestress]]
    if (command == "prestress") {
        ArgumentParser parser("KooRemapper prestress", "Calculate prestress");
        parser.addPositional("ref_mesh", "Reference mesh (k-file)");
        parser.addPositional("def_mesh", "Deformed mesh (k-file)");
        parser.addPositional("output", "Output file (dynain or csv)");
        parser.addOption("", "E", "Young's modulus", "0");
        parser.addOption("", "nu", "Poisson's ratio (-1 < nu < 0.5)", "", true, true);
        parser.addOption("", "strain", "Strain type: engineering, green, log", "green");
        parser.addFlag("", "csv", "Output CSV file");

        int subArgc = argc - 1;
        char** subArgv = argv + 1;

        if (!parser.parse(subArgc, subArgv)) {
            console.error(parser.getError());
            return 1;
        }

        std::string refFile = parser.getPositional("ref_mesh");
        std::string defFile = parser.getPositional("def_mesh");
        std::string output = parser.getPositional("output");

        if (refFile.empty() || defFile.empty() || output.empty()) {
            console.error("Usage: KooRemapper prestress [options] <ref_mesh> <def_mesh> <output>");
            return 1;
        }

        double E = parser.getDouble("E").value_or(0.0);
        double nu = parser.getDouble("nu").value_or(std::nan(""));
        std::string strainTypeStr = parser.getOption("strain");
        bool outputCSV = parser.hasFlag("csv");

        if (strainTypeStr.empty()) strainTypeStr = "green";
        StrainType strainType = StrainType::GREEN_LAGRANGE;
        if (strainTypeStr == "engineering") {
            strainType = StrainType::ENGINEERING;
        } else if (strainTypeStr != "green") {
            // 모르는 값을 조용히 Green-Lagrange 로 삼키지 않는다.
            // log 는 prestress 경로에서 green 과 바이트 동일한 결과를 내므로(요약도 'Green-Lagrange')
            // 매뉴얼·플랫폼 카탈로그와 같이 engineering/green 만 받는다.
            console.error("Unknown --strain '" + strainTypeStr + "' (allowed: engineering, green)");
            return 1;
        }

        printBanner(console);
        return runPrestress(refFile, defFile, output, E, nu, strainType, outputCSV, console);
    }

    // Squeeze command
    // @lat: [[commands/squeeze]]
    if (command == "squeeze") {
        std::vector<std::string> positionalArgs;

        for (int i = 2; i < argc; ++i) {
            std::string arg = argv[i];
            if (arg[0] != '-') {
                positionalArgs.push_back(arg);
            }
        }

        if (positionalArgs.size() < 3) {
            console.error("Usage: KooRemapper squeeze <mesh.k> <config.yaml> <output_prefix>");
            return 1;
        }
        printBanner(console);
        return runSqueeze(positionalArgs[0], positionalArgs[1], positionalArgs[2], console);
    }

    // Assemble command
    // @lat: [[commands/assemble]]
    if (command == "assemble") {
        bool strictNoWrite = false;
        std::string badOpt;
        const std::string cfgPath = configArgWithStrictNoWrite(argc, argv, strictNoWrite, badOpt);
        if (!badOpt.empty()) {
            console.error("Unknown option: " + badOpt + " — KooRemapper assemble <config.yaml> [--strict-no-write]");
            return 1;
        }
        if (cfgPath.empty()) {
            console.error("Usage: KooRemapper assemble <config.yaml> [--strict-no-write]");
            return 1;
        }
        printBanner(console);
        return runAssemble(cfgPath, console, strictNoWrite);
    }

    // Matswap command
    // @lat: [[commands/matswap]]
    if (command == "matswap") {
        // YAML mode: single argument ending in .yaml/.yml
        if (argc == 3) {
            std::string arg = argv[2];
            if (arg.size() >= 5 &&
                (arg.substr(arg.size()-5) == ".yaml" || arg.substr(arg.size()-4) == ".yml")) {
                printBanner(console);
                return runMatswapYaml(arg, console);
            }
        }
        // Legacy positional mode
        if (argc < 6) {
            console.error("Usage (YAML):    KooRemapper matswap <config.yaml>");
            console.error("Usage (legacy):  KooRemapper matswap <model.k> <bundle.k> <target_pid> <output.k>");
            console.println("  config.yaml: YAML with model/output/swaps (supports multiple PIDs, swap_all)");
            return 1;
        }
        std::string modelFile  = argv[2];
        std::string bundleFile = argv[3];
        int targetPid = KooRemapper::yamlInt("target_pid", argv[4]);   // 값 전체가 정수(2026-12-23 · 예전엔 「1x」 를 1 로 읽었다)
        std::string outputFile = argv[5];
        printBanner(console);
        return runMatswap(modelFile, bundleFile, targetPid, outputFile, console);
    }

    // Matdb command
    // @lat: [[commands/matdb]]
    if (command == "matdb") {
        if (argc < 3) {
            console.error("Usage: KooRemapper matdb <config.yaml>");
            console.error("       KooRemapper matdb list [database.json]");
            console.println("  Material database-driven swap: replace structural materials from JSON DB");
            console.println("  Options: mat_type (MAT_ELASTIC/MAT_024/MAT_RIGID), thermal (true/false)");
            return 1;
        }
        std::string subcmd(argv[2]);
        if (subcmd == "list") {
            printBanner(console);
            std::string dbPath = (argc >= 4) ? argv[3] : "materials/material_db.json";
            return runMatdbList(dbPath, console);
        }
        printBanner(console);
        return runMatdb(argv[2], console);
    }

    // Load command
    // @lat: [[commands/load]]
    if (command == "load") {
        if (argc < 3) {
            console.error("Usage: KooRemapper load <config.yaml>");
            console.println("  Apply segment-based loads (pressure/force) to model");
            console.println("  Modes: force, pressure, normal_pressure");
            console.println("  Select: direction, set, tied");
            return 1;
        }
        printBanner(console);
        return runLoad(argv[2], console);
    }

    // Boundary command
    // @lat: [[commands/boundary]]
    if (command == "boundary") {
        if (argc < 3) {
            console.error("Usage: KooRemapper boundary <config.yaml>");
            console.println("  Apply nodal SPC boundary conditions");
            console.println("  DOF: all, xyz, x, y, z, xy, xz, yz, custom");
            console.println("  Select: direction, set");
            return 1;
        }
        printBanner(console);
        return runBoundary(argv[2], console);
    }

    // RBE command
    // @lat: [[commands/rbe]]
    if (command == "rbe") {
        if (argc < 3) {
            console.error("Usage: KooRemapper rbe <config.yaml>");
            console.println("  Create RBE constraints (CNRB/CONSTRAINED_INTERPOLATION)");
            console.println("  Type: rbe2 (rigid), rbe3 (interpolation)");
            console.println("  Mode: spider (one centroid), face (per-face centroid)");
            return 1;
        }
        printBanner(console);
        return runRbe(argv[2], console);
    }

    // Relax command (Dynamic Relaxation)
    // @lat: [[commands/relax]]
    if (command == "relax") {
        if (argc < 3) {
            console.error("Usage: KooRemapper relax <config.yaml>");
            return 1;
        }
        printBanner(console);
        return runRelax(argv[2], console);
    }

    // Explicit command (revert to pure explicit)
    // @lat: [[commands/explicit]]
    if (command == "explicit") {
        if (argc < 3) {
            console.error("Usage: KooRemapper explicit <config.yaml>");
            return 1;
        }
        printBanner(console);
        return runExplicit(argv[2], console);
    }

    // Implicit command
    // @lat: [[commands/implicit]]
    if (command == "implicit") {
        if (argc < 3) {
            console.error("Usage: KooRemapper implicit <config.yaml>");
            return 1;
        }
        printBanner(console);
        return runImplicit(argv[2], console);
    }

    // Modal command
    // @lat: [[commands/modal]]
    if (command == "modal") {
        if (argc < 3) {
            console.error("Usage: KooRemapper modal <config.yaml>");
            return 1;
        }
        printBanner(console);
        return runModal(argv[2], console);
    }

    // ALE command
    // @lat: [[commands/ale]]
    if (command == "ale") {
        if (argc < 3) {
            console.error("Usage: KooRemapper ale <config.yaml>");
            return 1;
        }
        printBanner(console);
        return runAle(argv[2], console);
    }

    // Contact command
    // @lat: [[commands/contact]]
    if (command == "contact") {
        if (argc < 3) {
            console.error("Usage: KooRemapper contact <config.yaml>");
            return 1;
        }
        printBanner(console);
        return runContact(argv[2], console);
    }

    // Optimize command
    // @lat: [[commands/optimize]]
    if (command == "optimize") {
        if (argc < 3) {
            console.error("Usage: KooRemapper optimize <config.yaml>");
            return 1;
        }
        printBanner(console);
        return runOptimize(argv[2], console);
    }

    // Stabilize command
    // @lat: [[commands/stabilize]]
    if (command == "stabilize") {
        if (argc < 3) {
            console.error("Usage: KooRemapper stabilize <config.yaml>");
            return 1;
        }
        printBanner(console);
        return runStabilize(argv[2], console);
    }

    // Database command
    // @lat: [[commands/database]]
    if (command == "database") {
        if (argc < 3) {
            console.error("Usage: KooRemapper database <config.yaml>");
            return 1;
        }
        printBanner(console);
        return runDatabase(argv[2], console);
    }

    // TET local remesh command
    if (command == "tetremesh") {
        if (argc < 3) {
            console.error("Usage: KooRemapper tetremesh <config.yaml>");
            console.println("");
            console.println("YAML schema:");
            console.println("  model:        input.k");
            console.println("  output:       output.k");
            console.println("  backend:      localimprove | tetgen   # default localimprove");
            console.println("  fallback:     localimprove | tetgen   # optional, used when");
            console.println("                                        # primary backend fails per patch");
            console.println("  report_only:  false                   # true = scan + report only");
            console.println("  target_pids:  [1, 2, 3]               # optional; empty = all parts");
            console.println("");
            console.println("  quality:");
            console.println("    # SCALED JACOBIAN: 1.0 = perfect equilateral tet, 0 = degenerate,");
            console.println("    # <0 = inverted. Suggested thresholds:");
            console.println("    #   <0.1   very poor    0.2~0.5  acceptable    >0.7  excellent");
            console.println("    min_jacobian:     0.2");
            console.println("    max_aspect_ratio: 8.0");
            console.println("");
            console.println("  patch:");
            console.println("    ring_expand:           2");
            console.println("    surface_flatness_deg:  5.0");
            console.println("    surface_move_tolerance: 0.0   # >0 = flat-surface tangential motion");
            console.println("    preserve_multi_material: true");
            console.println("");
            console.println("  improve:                  # Phase A backend tuning");
            console.println("    laplacian_iters: 5");
            console.println("    max_outer_iters: 3");
            console.println("    allow_subdivide: true");
            console.println("");
            console.println("  tetgen:                   # Phase B backend tuning");
            console.println("    quality_ratio:    1.4   # TetGen -q<ratio>/<deg>: radius/edge ratio");
            console.println("    min_dihedral_deg: 10.0  #   and minimum dihedral angle (0 = no bound)");
            console.println("");
            console.println("Backends:");
            console.println("  localimprove   smoothing + 2-3 / 3-2 flips + interior edge split, each kept");
            console.println("                 only when the worst scaled Jacobian it touches rises.");
            console.println("                 No external lib. Always available.");
            console.println("  tetgen         constrained Delaunay tetrahedralization via");
            console.println("                 third_party/tetgen. Build flag KOOREMAPPER_BUILD_TETGEN");
            console.println("                 must be ON (TetGen is AGPL v3). A build without it warns");
            console.println("                 once and runs localimprove instead.");
            return 1;
        }
        printBanner(console);
        return runTetRemesh(argv[2], console);
    }

    // MeshFix command — whole-part TET4 remesh via Gmsh subprocess
    // @lat: [[commands/meshfix]]
    if (command == "meshfix") {
        if (argc < 3) {
            console.error("Usage: KooRemapper meshfix <config.yaml>");
            console.println("");
            console.println("Gmsh: $KOOREMAPPER_GMSH > gmsh/ or gmsh-<ver>/[bin/] next to KooRemapper > PATH > /opt/gmsh-*/bin (Linux).");
            console.println("");
            console.println("YAML schema:");
            console.println("  model:          input.k");
            console.println("  output:         output.k");
            console.println("  pid:            3                 # part to remesh");
            console.println("");
            console.println("  lc_target:      1.0               # target avg element size");
            console.println("  lc_min:         0.3               # min size (or auto from min_dt)");
            console.println("  lc_max:         2.0               # max size (default: lc_target*2)");
            console.println("");
            console.println("  # min_dt-based lc_min (alternative to lc_min):");
            console.println("  min_dt:         1.0e-4            # LS-DYNA explicit dt lower bound");
            console.println("  density:        7.85e-9           # rho (t/mm^3)");
            console.println("  E:              210000.0          # MPa");
            console.println("  nu:             0.3");
            console.println("");
            console.println("  min_layers_thin: 2               # layers through thin dimension");
            console.println("  adaptive:       false            # bbox-corner attractor size field");
            console.println("                                   # (false is safe default; true adds");
            console.println("                                   #  Distance/Threshold fields around");
            console.println("                                   #  bbox corners; may slow HXT on");
            console.println("                                   #  complex surfaces)");
            console.println("  attractor_ratio: 0.4            # edge < lc_target*ratio -> attractor");
            console.println("  decay_factor:   8.0             # size ramp distance = lc_min*factor");
            console.println("");
            console.println("  boundary_nodes: free             # free | fixed | snap");
            console.println("  snap_tolerance: 0.001");
            console.println("");
            console.println("  algorithm:      hxt              # hxt | frontal3d | del3d");
            console.println("  optimize_netgen: true");
            console.println("  gmsh_timeout_s: 900              # per gmsh run, s (Linux) -> rc 1");
            console.println("  gmsh_log_max_mb: 64              # gmsh stdout+stderr, MB -> rc 1");
            console.println("  warn_min_jac:   0.15");
            console.println("");
            console.println("  refine_surface: 0                # 0=off; 1-3 = conforming feature");
            console.println("                                   # bisection on boundary STL edges");
            console.println("                                   # with dihedral > 40 deg");
            console.println("");
            console.println("  # Post-remesh patch polish (experimental):");
            console.println("  polish:         false            # enable local bad-element re-mesh");
            console.println("  polish_jac:     0.10             # polish elements below this Jac");
            console.println("  polish_max_iter: 2               # max polish iterations");
            return 1;
        }
        printBanner(console);
        return runMeshFix(argv[2], console);
    }

    // Info command
    // @lat: [[commands/info]]
    if (command == "info") {
        // `--strict` 는 **옵션**이다. 없으면 rc 는 예전처럼 항상 0 이다(계약).
        bool strict = false;
        std::string infoFile;
        for (int i = 2; i < argc; ++i) {
            const std::string a = argv[i];
            if (a == "--strict") strict = true;
            else if (infoFile.empty()) infoFile = a;
        }
        if (infoFile.empty()) {
            console.error("Usage: KooRemapper info <mesh_file> [--strict]");
            return 1;
        }
        printBanner(console);
        return runInfo(infoFile, console, strict);
    }

    // Restack command
    // @lat: [[commands/restack]]
    if (command == "restack") {
        bool strictNoWrite = false;
        std::string badOpt;
        const std::string cfgPath = configArgWithStrictNoWrite(argc, argv, strictNoWrite, badOpt);
        if (!badOpt.empty()) {
            console.error("Unknown option: " + badOpt + " — KooRemapper restack <config.yaml> [--strict-no-write]");
            return 1;
        }
        if (cfgPath.empty()) {
            console.error("Usage: KooRemapper restack <config.yaml> [--strict-no-write]");
            return 1;
        }
        printBanner(console);
        return runRestack(cfgPath, console, strictNoWrite);
    }

    // Bend command
    // @lat: [[commands/bend]]
    if (command == "bend") {
        if (argc < 3) {
            console.error("Usage: KooRemapper bend <config.yaml>");
            return 1;
        }
        printBanner(console);
        return runBend(argv[2], console);
    }

    // Indent command
    // @lat: [[commands/indent]]
    if (command == "indent") {
        if (argc < 3) {
            console.error("Usage: KooRemapper indent <config.yaml>");
            return 1;
        }
        printBanner(console);
        return runIndent(argv[2], console);
    }

    // Formstrain command
    // @lat: [[commands/formstrain]]
    if (command == "formstrain") {
        if (argc < 3) {
            console.error("Usage: KooRemapper formstrain <config.yaml>");
            return 1;
        }
        printBanner(console);
        return runFormstrain(argv[2], console);
    }

    // Convert command (tet10/hex20/quad8/tria6)
    // @lat: [[commands/convert]]
    if (command == "convert") {
        if (argc < 3) {
            console.error("Usage: KooRemapper convert <config.yaml>");
            return 1;
        }
        printBanner(console);
        return runConvert(argv[2], console);
    }

    // Refine command
    // @lat: [[commands/refine]]
    if (command == "refine") {
        if (argc < 3) {
            console.error("Usage: KooRemapper refine <config.yaml>");
            return 1;
        }
        printBanner(console);
        return runRefine(argv[2], console);
    }

    // Elform command
    // @lat: [[commands/elform]]
    if (command == "elform") {
        if (argc < 3) {
            console.error("Usage: KooRemapper elform <config.yaml>");
            return 1;
        }
        printBanner(console);
        return runElform(argv[2], console);
    }

    // StepForge 조각을 기존 덱에 넣는다(경계 합의 §3-3 — 조각을 쓰는 것은 StepForge, 넣는 것은 우리)
    if (command == "id_floor") {
        if (argc < 3) {
            console.error("Usage: KooRemapper id_floor <config.yaml>");
            console.info("Issues the start numbers for a StepForge part fragment: the deck's maxima (include closure");
            console.info("counted) plus one, named exactly like export_part_fragment's arguments (node_start, elem_start,");
            console.info("pid_start, sid_start). A fragment written from these numbers is inserted by");
            console.info("cad_solid_merge_to_deck without renumbering. With fragment_map, its ranges are checked");
            console.info("against the floor (rc 1 if any range starts below it).");
            console.info("Minimal config:");
            console.info("  model: deck.k");
            console.info("  output: floor.json");
            return 1;
        }
        return runIdFloor(argv[2], console);
    }
    if (command == "rebind_entities_after_remesh") {
        if (argc < 3) {
            console.error("Usage: KooRemapper rebind_entities_after_remesh <config.yaml>");
            console.info("Re-binds the node, part and element IDs in blocks we added on top of a deck (sets, SPC,");
            console.info("loads, history, CNRB PNODE, contacts, part damping, initial stress ...) to a re-meshed deck:");
            console.info("each old node is matched to the new node of the same part (by *PART title) at exactly the");
            console.info("same coordinates (%16.9e, like coord_sha); 'tolerance: <d>' allows a single match within d.");
            console.info("Unmatched references, undecidable fields and ID clashes are refused (rc 1, nothing written).");
            console.info("Both decks may *INCLUDE other files. With range_diff, both decks are checked against its coord_sha.");
            console.info("Minimal config:");
            console.info("  old_deck: v1.k");
            console.info("  new_deck: v2.k");
            console.info("  entities: ours.k");
            console.info("  output: ours_rebound.k");
            return 1;
        }
        return runRebindAfterRemesh(argv[2], console);
    }
    if (command == "cad_solid_merge_to_deck") {
        if (argc < 3) {
            console.error("Usage: KooRemapper cad_solid_merge_to_deck <config.yaml>");
            console.info("Inserts a StepForge part fragment (.k + map JSON) into an existing deck. The map is read");
            console.info("exactly as the boundary contract defines it (unknown fields are refused), the fragment is");
            console.info("checked against it (ID ranges, parts, per-part element/node ranges, coord_sha), and the");
            console.info("fragment is renumbered above the deck's IDs (include closure counted) and placed before");
            console.info("*END. Coordinates stay byte-identical; the inserted block is re-read and its coord_sha");
            console.info("re-checked. Writes <output>.k and <output>_fragment_map.json (the map in deck numbers).");
            console.info("Minimal config:");
            console.info("  model: deck.k");
            console.info("  output: merged.k");
            console.info("  fragment: fragment_abc.k");
            console.info("  fragment_map: fragment_abc.json");
            return 1;
        }
        printBanner(console);
        return runCadSolidMerge(argv[2], console);
    }
    // StepForge 이월 계획을 덱에 적용한다(2026-11-07 — 계획 · 변위장 · 조각을 내는 것은 StepForge, 덱을 고치는 것은 우리)
    if (command == "apply_carryover_plan") {
        if (argc < 3) {
            console.error("Usage: KooRemapper apply_carryover_plan <config.yaml>");
            console.info("Applies a StepForge carry-over plan (plan.json v1 with field_<PID>.bin and fragment_<PID>.k next");
            console.info("to it) to the deck it was made for: per deck PID keep / transform (rigid 4x4) / morph (add the");
            console.info("displacement field) / remesh (replace the PID's elements and nodes with the fragment) / delete,");
            console.info("and insert new parts. The plan is read strictly (unknown keys refused), the deck must match");
            console.info("deck.sha256 and every companion file its sha256 and size. Pre-checks are all-or-nothing: every");
            console.info("problem (shared nodes, node/element/segment references to a remeshed or deleted PID, ...) is");
            console.info("listed and no deck is written. The written deck is re-read and checked, and a new inverted solid");
            console.info("or flipped shell refuses it. A JSON report is always written.");
            console.info("Minimal config:");
            console.info("  model: deck.k");
            console.info("  plan: plan.json");
            console.info("  output: deck_applied.k");
            return 1;
        }
        printBanner(console);
        return runApplyCarryoverPlan(argv[2], console);
    }
    // 설계 변수 후보 N 개를 덱 N 개로(2026-12-19 · DF-RL4 + DF-RL5 — 모프 기저의 선형 합과 덱 변수를 한 op 으로 · 번호 그대로)
    if (command == "deck_variants") {
        if (argc < 3) {
            console.error("Usage: KooRemapper deck_variants <config.yaml>");
            console.info("Builds one deck per design candidate from a base deck read once: morph bases (StepForge hwax-morph-basis");
            console.info("head + displacement field, value outside `valid` refused) and deck parameters (shell section thickness,");
            console.info("rigid move / rotate, gap to another part, contact FS, *ELEMENT_MASS_PART, bundled-DB material, one numeric");
            console.info("field of a number-preserving assemble operation). Node and element numbers stay");
            console.info("the same; each deck is re-read, checked and quality-gated before it replaces <output>/<batch key>/<value");
            console.info("fingerprint>.k (the fingerprint is the pyKooCAE candidate id). An existing fingerprint is not rebuilt.");
            console.info("A JSON report is always written.");
            console.info("Minimal config:");
            console.info("  model: base.k");
            console.info("  variables: variables.json");
            console.info("  candidates: candidates.json");
            console.info("  bases: [basis_rib_t.json]");
            console.info("  output: variants");
            return 1;
        }
        printBanner(console);
        return runDeckVariants(argv[2], console);
    }

    // Disconnect command
    // @lat: [[commands/disconnect]]
    if (command == "disconnect") {
        if (argc < 3) {
            console.error("Usage: KooRemapper disconnect <config.yaml>");
            return 1;
        }
        printBanner(console);
        return runDisconnect(argv[2], console);
    }

    // IGA command
    // @lat: [[commands/iga]]
    if (command == "iga") {
        if (argc < 3) {
            console.error("Usage: KooRemapper iga <config.yaml>");
            return 1;
        }
        printBanner(console);
        return runIga(argv[2], console);
    }

    // Warpage command
    // @lat: [[commands/warpage]]
    if (command == "warpage") {
        if (argc < 3) {
            console.error("Usage: KooRemapper warpage <config.yaml>");
            return 1;
        }
        printBanner(console);
        return runWarpage(argv[2], console);
    }

    // Offset command
    // @lat: [[commands/offset]]
    if (command == "offset") {
        if (argc < 3) {
            console.error("Usage: KooRemapper offset <config.yaml>");
            return 1;
        }
        printBanner(console);
        return runOffset(argv[2], console);
    }

    // Wrap command
    // @lat: [[commands/wrap]]
    if (command == "wrap") {
        if (argc < 3) {
            console.error("Usage: KooRemapper wrap <config.yaml>");
            return 1;
        }
        printBanner(console);
        return runWrap(argv[2], console);
    }

    // Update command
    if (command == "update") {
        if (argc < 3) {
            console.error("Usage: KooRemapper update <config.yaml>");
            return 1;
        }
        printBanner(console);
        return runUpdate(argv[2], console);
    }

    // Cnrb2Solid command
    // @lat: [[commands/cnrb2solid]]
    if (command == "cnrb2solid") {
        if (argc < 3) {
            console.error("Usage: KooRemapper cnrb2solid <config.yaml>");
            return 1;
        }
        printBanner(console);
        return runCnrb2Solid(argv[2], console);
    }

    // Cnrb2Spring command
    // @lat: [[commands/cnrb2spring]]
    if (command == "cnrb2spring") {
        bool strictNoWrite = false;
        std::string badOpt;
        const std::string cfgPath = configArgWithStrictNoWrite(argc, argv, strictNoWrite, badOpt);
        if (!badOpt.empty()) {
            console.error("Unknown option: " + badOpt + " — KooRemapper cnrb2spring <config.yaml> [--strict-no-write]");
            return 1;
        }
        if (cfgPath.empty()) {
            console.error("Usage: KooRemapper cnrb2spring <config.yaml> [--strict-no-write]");
            return 1;
        }
        printBanner(console);
        return runCnrb2Spring(cfgPath, console, strictNoWrite);
    }

    // 부품 앱이 낸 조각 덱을 파트 자리에 넣는다(2026-12-24)
    // @lat: [[commands/place_fragment]]
    if (command == "place_fragment") {
        bool strictNoWrite = false;
        std::string badOpt;
        const std::string cfgPath = configArgWithStrictNoWrite(argc, argv, strictNoWrite, badOpt);
        if (!badOpt.empty()) {
            console.error("Unknown option: " + badOpt + " — KooRemapper place_fragment <config.yaml>");
            return 1;
        }
        if (cfgPath.empty()) {
            console.error("Usage: KooRemapper place_fragment <config.yaml>");
            console.info("Puts a part-app fragment (ThermalForge, MagneticsForge, PackageForge, PCBForge export) into a deck");
            console.info("in place of a part, renumbered and written inline. References to the vacated part move to the new parts.");
            console.info("Minimal config:");
            console.info("  model: phone.k");
            console.info("  output: phone_vc");
            console.info("  fragment: vc_part.k");
            console.info("  target_pid: 40");
            console.info("  align: bottom          # or at: [x, y, z]");
            return 1;
        }
        printBanner(console);
        return runPlaceFragment(cfgPath, console, strictNoWrite);
    }

    // 자리에 맞춰 무른 층을 누르고 초기응력을 적는다 · 그 초기응력이 빠지거나 낡은 덱을 막는다(2026-12-27)
    // @lat: [[commands/pressmap]] [[commands/prestressgate]]
    if (command == "pressmap" || command == "prestressgate") {
        const bool press = command == "pressmap";
        if (argc != 3) {
            console.error("Usage: KooRemapper " + command + " <config.yaml>");
            console.info(press ? "Presses soft layers (foam, tape) into the gap between hard parts and writes the initial stress (-p n*n)."
                               : "Checks a run deck against the prestress manifest and stops it when the initial stress is missing or stale (exit 5).");
            return 1;
        }
        printBanner(console);
        return press ? runPressMap(argv[2], console) : runPrestressGate(argv[2], console);
    }

    // 누른 뒤 이완 — 잘라 풀 덱 · 풀렸는지 판정 · 풀린 상태를 낙하 덱으로(2026-12-27)
    // @lat: [[commands/relaxbundle]]
    if (command == "relaxbundle") {
        if (argc != 3) {
            console.error("Usage: KooRemapper relaxbundle <config.yaml>");
            return 1;
        }
        printBanner(console);
        return runRelaxBundle(argv[2], console);
    }
    // @lat: [[commands/relaxjudge]]
    if (command == "relaxjudge") {
        if (argc != 3) {
            console.error("Usage: KooRemapper relaxjudge <config.yaml>");
            return 1;
        }
        printBanner(console);
        return runRelaxJudge(argv[2], console);
    }
    // @lat: [[commands/statetransfer]]
    if (command == "statetransfer") {
        if (argc != 3) {
            console.error("Usage: KooRemapper statetransfer <config.yaml>");
            return 1;
        }
        printBanner(console);
        return runStateTransfer(argv[2], console);
    }

    // HFDamp command
    if (command == "hfdamp") {
        if (argc < 3) {
            console.error("Usage: KooRemapper hfdamp <config.yaml>");
            return 1;
        }
        printBanner(console);
        return runHFDamp(argv[2], console);
    }

    // Battery command
    // @lat: [[commands/battery]]
    if (command == "battery") {
        if (argc < 3) {
            console.error("Usage: KooRemapper battery <config.yaml>");
            return 1;
        }
        printBanner(console);
        return runBattery(argv[2], console);
    }

    // Merge command
    if (command == "merge") {
        bool strictNoWrite = false;
        std::string badOpt;
        const std::string cfgPath = configArgWithStrictNoWrite(argc, argv, strictNoWrite, badOpt);
        if (!badOpt.empty()) {
            console.error("Unknown option: " + badOpt + " — KooRemapper merge <config.yaml> [--strict-no-write]");
            return 1;
        }
        if (cfgPath.empty()) {
            console.error("Usage: KooRemapper merge <config.yaml> [--strict-no-write]");
            return 1;
        }
        printBanner(console);
        return runMerge(cfgPath, console, strictNoWrite);
    }

    // Strip command
    // @lat: [[commands/strip]]
    if (command == "strip") {
        if (argc < 3) {
            console.error("Usage: KooRemapper strip <config.yaml>");
            return 1;
        }
        printBanner(console);
        return runStrip(argv[2], console);
    }

    // Model metadata extraction (per-part metrics + materials + connectivity)
    // @lat: [[commands/modelmeta]]
    if (command == "modelmeta") {
        if (argc < 3) {
            console.error("Usage: KooRemapper modelmeta <config.yaml>");
            console.info("Extracts structured model metadata to <output>_modelmeta.json:");
            console.info("  per-part free-surface area, volume, x/y/z projected areas,");
            console.info("  material (K-file card + bundled DB lookup), and part-to-part");
            console.info("  connectivity from *CONTACT (optional geometric detection).");
            console.info("Minimal config:");
            console.info("  model: model.k");
            console.info("  detect: false        # true = geometric contact pair detection");
            return 1;
        }
        printBanner(console);
        return runModelmeta(argv[2], console);
    }

    // C-clip command (spring-contact simplification)
    // @lat: [[commands/cclip]]
    if (command == "cclip") {
        if (argc < 3) {
            console.error("Usage: KooRemapper cclip <config.yaml>");
            console.info("Replaces hex box parts with calibrated C-clip shell strips");
            console.info("(pressed state + *INITIAL_STRESS_SHELL). Minimal config:");
            console.info("  model: pba.k");
            console.info("  output: pba_cclip");
            console.info("  calibration:");
            console.info("    point: {deflection: 0.35, force: 1.2}");
            console.info("  clips:");
            console.info("    - pid: 2");
            return 1;
        }
        printBanner(console);
        return runCclip(argv[2], console);
    }

    // Neutral axis of a layered stack
    // @lat: [[commands/neutralaxis]]
    if (command == "neutralaxis") {
        if (argc < 3) {
            console.error("Usage: KooRemapper neutralaxis <mesh_file> [--axis x|y|z]");
            console.info("Reports the EI-weighted neutral axis of a layered stack.");
            console.info("One layer = one *PART. Solid thickness comes from the mesh,");
            console.info("shell thickness from *SECTION_SHELL. Parts whose thickness or E");
            console.info("cannot be read are excluded and reported, never treated as zero.");
            return 1;
        }
        int axis = 2;  // 기본 z — 이 리포의 적층(shellmap·restack)은 z 로 쌓는다
        for (int i = 3; i < argc; ++i) {
            std::string a = argv[i];
            if (a == "--axis" && i + 1 < argc) {
                std::string v = argv[++i];
                if (v == "x") axis = 0;
                else if (v == "y") axis = 1;
                else if (v == "z") axis = 2;
                else {
                    console.error("--axis must be x, y or z (got: " + v + ")");
                    return 1;
                }
            } else {
                console.error("Unknown option: " + a);
                return 1;
            }
        }
        printBanner(console);
        return runNeutralAxis(argv[2], axis, console);
    }

    // Fold surface (planar elastica centerline)
    // @lat: [[commands/foldsurface]]
    if (command == "foldsurface") {
        if (argc < 3) {
            console.error("Usage: KooRemapper foldsurface <config.yaml>");
            console.info("Solves the planar elastica centerline of a symmetric fold.");
            console.info("Writes <output>_curve.csv (s, x, y, theta_deg, curvature, radius).");
            console.info("Minimal config:");
            console.info("  output: fold");
            console.info("  arc_length: 10.0      # bending region arc length L");
            console.info("  fold_angle: 90.0      # total tangent turn [deg] (= 180 - panel angle)");
            console.info("  min_radius: 3.0       # target minimum radius of curvature");
            return 1;
        }
        printBanner(console);
        return runFoldSurface(argv[2], console);
    }

    // Reference shell from a 2D curve
    // @lat: [[commands/refshell]]
    if (command == "refshell") {
        if (argc < 3) {
            console.error("Usage: KooRemapper refshell <config.yaml>");
            console.info("Sweeps a 2D curve (CSV with x,y columns) across a width into a");
            console.info("QUAD4 reference shell deck — the surface `shellmap` maps onto.");
            console.info("Minimal config:");
            console.info("  curve: fold_curve.csv");
            console.info("  output: refshell.k");
            console.info("  width: 70.0");
            console.info("  thickness: 0.05");
            console.info("  divisions: 0          # 0 = use the CSV points as given");
            console.info("  width_divisions: 0    # 0 = pick for a 1:1 aspect ratio");
            return 1;
        }
        printBanner(console);
        return runRefShell(argv[2], console);
    }

    // Stack wrap (neutral-axis aligned shell mapping)
    // @lat: [[commands/stackwrap]]
    if (command == "stackwrap") {
        if (argc < 3) {
            console.error("Usage: KooRemapper stackwrap <config.yaml>");
            console.info("Shifts a layered flat stack so its EI neutral axis sits at axis=0,");
            console.info("then maps it onto a bent QUAD4 reference shell. The mapping itself is");
            console.info("`shellmap`'s path — this op fixes the neutral-plane assumption it makes.");
            console.info("Minimal config:");
            console.info("  bent_shell: refshell.k");
            console.info("  flat_stack: stack.k");
            console.info("  output: wrapped        # writes wrapped.k + wrapped_neutral.k");
            return 1;
        }
        printBanner(console);
        return runStackWrap(argv[2], console);
    }

    // Linkage fit (recover per-part rigid transforms from a folded deck)
    // @lat: [[commands/linkage-fit]]
    if (command == "linkage-fit") {
        if (argc < 3) {
            console.error("Usage: KooRemapper linkage-fit <config.yaml>");
            console.info("Recovers the per-part rigid transform (axis, angle, pivot, axial");
            console.info("slide) between a reference deck and a folded one, groups the parts");
            console.info("that share a transform, and reports the PIVOT SCATTER of each group.");
            console.info("Writes <output>.yaml for `applyfold`.");
            console.info("Minimal config:");
            console.info("  reference: flat.k");
            console.info("  folded: folded.k");
            console.info("  output: fold_groups");
            return 1;
        }
        printBanner(console);
        return runLinkageFit(argv[2], console);
    }

    // Apply fold (stamp linkage-fit's per-group transforms onto a deck)
    // @lat: [[commands/applyfold]]
    if (command == "applyfold") {
        if (argc < 3) {
            console.error("Usage: KooRemapper applyfold <config.yaml>");
            console.info("Stamps the per-group rigid transforms written by `linkage-fit` onto a");
            console.info("deck. Refuses rather than dropping anything: every part named in the");
            console.info("groups file must exist, no two groups may share a node, every node of a");
            console.info("group must move, and the result is read back and checked.");
            console.info("Minimal config:");
            console.info("  model: big.k");
            console.info("  groups: fold_groups.yaml");
            console.info("  output: big_folded");
            return 1;
        }
        printBanner(console);
        return runApplyFold(argv[2], console);
    }

    // Plane section of a mesh (figure engine)
    // @lat: [[commands/section]]
    if (command == "section") {
        if (argc < 3) {
            console.error("Usage: KooRemapper section <config.yaml>");
            console.info("Cuts the mesh with an axis-aligned plane and writes the element");
            console.info("polygons plus a manifest to <output>_section.json.");
            console.info("Edge-based, so TET4 (stored as a degenerate hex) is handled right.");
            console.info("Minimal config:");
            console.info("  model: stack.k");
            console.info("  output: stack          # writes stack_section.json");
            console.info("  axis: auto             # auto | x | y | z  (auto picks the axis");
            console.info("                         #   that meets the most parts)");
            console.info("  at: 0.5                # omit for the bbox centre");
            return 1;
        }
        printBanner(console);
        return runSection(argv[2], console);
    }

    // Free-surface view (orthographic, depth-sorted)
    // @lat: [[commands/surfview]]
    if (command == "surfview") {
        if (argc < 3) {
            console.error("Usage: KooRemapper surfview <config.yaml>");
            console.info("Extracts the free faces and draws them orthographically with");
            console.info("depth sorting into <output>_surface.svg. Free faces are ~5% of all");
            console.info("faces on a real stack, so the other 95% is buried and not worth drawing.");
            console.info("Minimal config:");
            console.info("  model: stack.k");
            console.info("  output: stack");
            console.info("  azimuth: 35        # view direction, degrees");
            console.info("  elevation: 25");
            console.info("  wire: false        # true = edges only (warns when saturated)");
            return 1;
        }
        printBanner(console);
        return runSurfView(argv[2], console);
    }

    // Per-part boundary surface mesh (binary + JSON) for the 3D viewer
    // @lat: [[commands/surfmesh]]
    if (command == "surfmesh") {
        if (argc < 3) {
            console.error("Usage: KooRemapper surfmesh <config.yaml>");
            console.info("Writes each part's boundary faces as triangles for a 3D viewer:");
            console.info("<output>_surfmesh.bin (vertices, node ids, indices, element ids) and");
            console.info("<output>_surfmesh.json (part ranges, face counts, what was skipped).");
            console.info("A face shared by two parts is kept once per part, so layer interfaces");
            console.info("stay visible when the mesh is cut by a plane.");
            console.info("Minimal config:");
            console.info("  model: stack.k");
            console.info("  output: stack");
            console.info("  max_triangles: 8000000   # refuse (rc 1, nothing written) above this");
            return 1;
        }
        printBanner(console);
        return runSurfMesh(argv[2], console);
    }

    // Deck cards as tables (parts, materials, sections, contacts, sets) for the platform's OData feed
    if (command == "decktables") {
        if (argc < 3) {
            console.error("Usage: KooRemapper decktables <config.yaml>");
            console.info("Writes <output>_decktables.json: one row per card for parts, materials,");
            console.info("sections, contacts and sets, read through the *INCLUDE closure.");
            console.info("Minimal config:");
            console.info("  model: deck.k");
            console.info("  output: deck");
            return 1;
        }
        printBanner(console);
        return runDeckTables(argv[2], console);
    }

    // Nodes, elements and set members as tables (TSV) for the platform's OData feed — built on first request
    if (command == "meshtables") {
        if (argc < 3) {
            console.error("Usage: KooRemapper meshtables <config.yaml>");
            console.info("Writes <output>_nodes.tsv, _elements.tsv, _set_members.tsv and _meshtables.json:");
            console.info("one row per node, element and set member, as written in the deck.");
            console.info("Minimal config:");
            console.info("  model: deck.k");
            console.info("  output: deck");
            return 1;
        }
        printBanner(console);
        return runMeshTables(argv[2], console);
    }

    // Layer stack diagram (schematic, with the neutral axis drawn on it)
    // @lat: [[commands/stackdiagram]]
    if (command == "stackdiagram") {
        if (argc < 3) {
            console.error("Usage: KooRemapper stackdiagram <config.yaml>");
            console.info("Draws the layer stack as a schematic with the EI neutral axis, the");
            console.info("geometric mid-plane and axis=0 marked, into <output>_stackdiagram.svg.");
            console.info("No cut plane to choose — only the stacking axis.");
            console.info("Refuses when the parts' axis ranges overlap (a wound or folded stack");
            console.info("cannot be separated by bounding boxes); use `section` for real geometry.");
            console.info("Minimal config:");
            console.info("  model: stack.k");
            console.info("  output: stack");
            console.info("  axis: z");
            return 1;
        }
        printBanner(console);
        return runStackDiagram(argv[2], console);
    }

    // Delete nodes that nothing references — keyword-aware, reports before it writes
    // @lat: [[commands/cleanup-nodes]]
    if (command == "cleanup-nodes") {
        if (argc < 3) {
            console.error("Usage: KooRemapper cleanup-nodes <config.yaml>");
            console.info("Finds nodes that nothing references and reports them (default) or");
            console.info("deletes them, reading each keyword's fields instead of scraping numbers.");
            console.info("*SET_NODE_* membership does NOT count as a reference (a deck's");
            console.info("all-node set would make every orphan look used) — those sets are pruned");
            console.info("instead, and a card naming such a set keeps its members transitively.");
            console.info("*INCLUDE files are read for references; `mode: safe` refuses to write");
            console.info("when one could not be read.");
            console.info("Minimal config:");
            console.info("  model: deck.k");
            console.info("  report: cleanup_report.json");
            console.info("  # mode: report | safe | force   (default report — writes no deck)");
            return 1;
        }
        printBanner(console);
        return runCleanupNodes(argv[2], console);
    }

    // Pull selected parts out into a deck that still runs
    // @lat: [[commands/extract-parts]]
    if (command == "extract-parts") {
        if (argc < 3) {
            console.error("Usage: KooRemapper extract-parts <config.yaml>");
            console.info("Writes a deck holding only the chosen parts, keeping every ID, the");
            console.info("deck's field width and its newlines. *INCLUDE files are inlined, so the");
            console.info("output is one self-contained deck. It then reads that deck back and");
            console.info("reports whether anything it references is missing (nodes, parts,");
            console.info("sections, materials) — non-zero exit if so. Element families it cannot");
            console.info("size are refused rather than silently dropped.");
            console.info("Minimal config:");
            console.info("  model: deck.k");
            console.info("  output: extracted.k");
            console.info("  parts: [1, 5, 9]        # or part_titles: [\"batt*\"]");
            return 1;
        }
        printBanner(console);
        return runExtractParts(argv[2], console);
    }

    // Export the deck for another solver (Abaqus / ANSYS / Gmsh / OpenRadioss) with a per-card ledger
    // @lat: [[commands/export_solver]]
    if (command == kExportSolverOp) {
        if (argc < 3) {
            console.error(std::string("Usage: KooRemapper ") + kExportSolverOp + " <config.yaml>");
            console.info("Writes the deck as a file another solver reads, and a report that puts every");
            console.info("card block into exact / approx / dropped / ignored with the reason.");
            console.info("Exit code: 0 everything moved, 3 written but something is approx or dropped,");
            console.info("1 nothing written. With strict: true a 3 becomes 1 and no file is written.");
            console.info("Minimal config:");
            console.info("  model: deck.k");
            console.info("  target: abaqus         # abaqus | ansys | gmsh | openradioss");
            console.info("  output: deck.inp       # default <model>_<target>.<ext>");
            console.info("  strict: false");
            return 1;
        }
        printBanner(console);
        return runExportSolver(argv[2], console);
    }

    // Unknown command
    console.error("Unknown command: " + command);
    console.info("Use 'KooRemapper help' for a list of commands.");
    return 1;
}

int main(int argc, char* argv[]) {
    // 명령이 던진 예외를 잡지 않아 terminate → abort(rc 134)로 죽던 것(예: indent 의 points 누락)을
    // 오류 메시지 + rc 1 로 바꾼다
    int rc = 1;
    try {
        rc = runMain(argc, argv);
    } catch (const KooRemapper::include_closure::TooLarge& e) {
        ConsoleOutput console;
        console.error(e.what());   // 인클루드 크기 관문(L-01) — 까닭 글 그대로
        return 1;
    } catch (const KooRemapper::YamlNumberError& e) {
        // 단독 op 설정의 수 칸을 못 읽었다(사용자 결정 Q3 · util/YamlComment.h yamlInt · yamlReal) — 「<키> 를 수로 읽지 못했다」 그대로(rc 1).
        //   assemble 은 설정 리더를 부른 자리가 「Failed to read config」 로 먼저 말한다
        ConsoleOutput console;
        console.error(std::string("[") + (argc > 1 ? argv[1] : "") + "] " + e.what());
        return 1;
    } catch (const std::exception& e) {
        ConsoleOutput console;
        console.error(std::string("Unhandled error: ") + e.what());
        return 1;
    }
    // ★덱 쓰기가 실패했는데(디스크 참 · 파일 크기 상한 · EIO — 잘린 덱) op 이 rc 0 을 돌려준 길 — 찍고 rc 1(여섯째 검토 S2).
    //   op 이 스스로 다뤘으면(rc≠0) 이미 말했다
    if (rc == 0 && !KooRemapper::deck_write::failures().empty()) {
        ConsoleOutput console;
        for (const auto& f : KooRemapper::deck_write::failures())
            console.error("파일을 쓰다 멈췄다 — " + f + " — 그 파일은 잘렸을 수 있다(rc 1)");   // 덱 · 곁 파일 · CSV · JSON …(L-18)
        rc = 1;
    }
    return rc;
}
