#include "validation/ReferenceIntegrity.h"
#include "assembly/MergeMaterial.h"    // 옛 꼴 열팽창 카드 — merge 와 같은 자
#include "assembly/ModelAssembler.h"
#include "parser/AxisRefs.h"           // 좌표계 · 벡터 · 스프링 방향을 가리키는 칸
#include "parser/CaseScope.h"          // 케이스(*CASE)마다 읽히는 카드
#include "parser/PartCards.h"          // *PART 카드의 PID
#include "parser/FoamReference.h"   // 기준 형상 카드가 산출의 메시와 맞나
#include "parser/DeckWriter.h"
#include "core_ops.h"
#include "util/YamlComment.h"
#include "util/YamlUnknownKey.h"   // 모르는 키 경고 한 줄(D12)
#include "util/FigureSvg.h"          // secondOrderSolidPids — 그림 op·modelmeta 와 **같은 판정**
#include "util/MidNodeOrder.h"       // 10 절점 사면체의 중간절점 차례 경고
#include "core/Platform.h"
#include <cstdio>
#include <cmath>
#include "core/Mesh.h"
#include "core/ShellMesh.h"
#include "parser/KFileReader.h"
#include "parser/KFileWriter.h"
#include "parser/OrthoRotation.h"     // `_ORTHO` A · D 를 요소의 국소 회전으로(map · unfold · 2026-12-04)
#include "parser/ElementCardLayout.h"   // hasKeywordCard — 첫 카드 판정 정본
#include "parser/DeckScan.h"            // 덧붙이는 자리 — 주 덱의 첫 *END(firstEndLine)
#include "parser/IncludeClosure.h"     // info 가 주 덱을 인클루드까지 읽어 판정한다
#include "parser/IncludeScan.h"        // emptyMeshWhy — strain 이 빈 메시를 거절하는 까닭 글
#include "parser/NodeRefs.h"           // 세트·경계조건이 가리키는 절점 — 칸 자리 정본
#include "parser/DeckScan.h"
#include "parser/DynainWriter.h"
#include "parser/InitialStressCard.h"
#include "parser/ShellReader.h"
#include "mapper/MeshRemapper.h"
#include "mapper/FlatMeshGenerator.h"
#include "mapper/ShellMapper.h"
#include "mapper/ShellUnfolder.h"
#include "example/ExampleMeshGenerator.h"
#include "generator/VariableDensityConfig.h"
#include "generator/YamlConfigReader.h"
#include "generator/VariableDensityMeshGenerator.h"
#include "generator/CurvedMeshGenerator.h"
#include "analysis/StrainCalculator.h"
#include "analysis/ElementAnalyzer.h"
#include "analysis/MaterialModel.h"
#include "cli/ConsoleOutput.h"
#include "util/Timer.h"
#include "util/SolidWinding.h"       // 거울 · 매핑 부호 맞추기의 절점 차례 바꿈
#include "mapper/SegmentFlip.h"      // 비친 솔리드의 면 묶음 절점 차례
#include "util/Validator.h"
#include <iostream>
#include <filesystem>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>
#include <memory>
#include <limits>
#include <iomanip>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]

using namespace KooRemapper;

namespace {

// =============================================================================
// bbox-align preprocessor
//
// Detail flat (CAD source) and simple_bent (target) often have small but
// non-zero bbox mismatches per axis -- e.g. detail width 44.5 vs bent k 44.897
// (0.9% drift). The mapper normalizes detail XYZ to [0,1]^3 and replays into
// bent ijk parametric coords, so any bbox ratio mismatch is silently injected
// as a uniform stretch on top of the genuine bending strain. That stretch
// shows up as an axial bias in the post-map prestress, breaking the otherwise
// symmetric ±κz bending stress distribution.
//
// This helper rescales ONE of the two meshes (per `mode`) so their bboxes line
// up before mapping. After rescaling, the only strain left in the prestress
// step is the actual bending term.
//
//   mode = "source": rescale flat (detail) so flat XYZ axes match the bent
//                    ijk neutral lengths. Detail geometry is mildly stretched
//                    by the per-axis ratios. The prestress reference must use
//                    the SAME scaled flat (caller writes a temp file).
//   mode = "target": rescale bent (target) so bent ijk neutral lengths match
//                    flat XYZ. Detail stays untouched. The prestress reference
//                    is the original flat (no temp file needed).
//   mode = "none":   no rescaling.
//
// Axis matching uses RANK by sorted length: smallest detail axis ↔ smallest
// bent axis, etc. This survives axis permutations (e.g. detail ZYX ↔ bent IJK)
// without depending on auto-axis-mapping running first.
// =============================================================================

struct BboxAlignResult {
    bool   applied = false;
    bool   rejected = false;             // drift exceeded max allowed
    std::string rejectionReason;
    std::string mode;                    // "source" / "target"
    double scale[3] = {1.0, 1.0, 1.0};   // scale applied to MODIFIED mesh's XYZ
    double maxDriftPct = 0.0;            // largest |1 - scale| in percent
    std::string axisMatch;               // "detailX↔bentK, detailY↔bentJ, detailZ↔bentI"
};

// Sort indices by ascending value; returns idx such that arr[idx[0]] <= ... <= arr[idx[2]]
void rankIndices(const double a[3], int idx[3]) {
    idx[0] = 0; idx[1] = 1; idx[2] = 2;
    auto cmp = [&](int x, int y){ return a[x] < a[y]; };
    if (cmp(idx[1], idx[0])) std::swap(idx[0], idx[1]);
    if (cmp(idx[2], idx[1])) std::swap(idx[1], idx[2]);
    if (cmp(idx[1], idx[0])) std::swap(idx[0], idx[1]);
}

void applyAffineScaleAboutCenter(Mesh& m, double sx, double sy, double sz) {
    if (sx == 1.0 && sy == 1.0 && sz == 1.0) return;
    Vector3D mn, mx;
    m.calculateBoundingBox(mn, mx);
    Vector3D c((mn.x + mx.x) * 0.5, (mn.y + mx.y) * 0.5, (mn.z + mx.z) * 0.5);
    for (auto& kv : m.nodes) {
        Vector3D& p = kv.second.position;
        p.x = c.x + (p.x - c.x) * sx;
        p.y = c.y + (p.y - c.y) * sy;
        p.z = c.z + (p.z - c.z) * sz;
        // Mirror to mappedPosition if it tracks original — matters only for
        // result writing later, but this is a pre-map mesh so the mapped
        // position is meaningless here. Leave it untouched.
    }
}

// Compute scale factors for `mode` given bent ijk neutral lengths and detail
// XYZ bbox lengths. axisMatch tags out which detail axis pairs with which
// bent axis (rank-based).
BboxAlignResult computeBboxAlign(const std::string& mode,
                                 const double bentIJK[3],
                                 const double detailXYZ[3],
                                 double maxDriftPct) {
    BboxAlignResult res;
    res.mode = mode;
    if (mode == "none" || mode.empty()) return res;

    int rb[3], rd[3];
    rankIndices(bentIJK, rb);
    rankIndices(detailXYZ, rd);
    // detailToBent[d] = bent axis paired with detail axis d (by rank).
    int detailToBent[3];
    for (int r = 0; r < 3; ++r) detailToBent[rd[r]] = rb[r];

    static const char* IJK[3] = {"i", "j", "k"};
    static const char* XYZ[3] = {"X", "Y", "Z"};
    {
        std::ostringstream am;
        for (int d = 0; d < 3; ++d) {
            if (d) am << ", ";
            am << "detail" << XYZ[d] << "↔bent" << IJK[detailToBent[d]];
        }
        res.axisMatch = am.str();
    }

    // Per-detail-axis ratio = bent_paired_length / detail_length.
    //   source mode: scale detail XYZ by this ratio (detail grows toward bent).
    //   target mode: scale bent (in detail XYZ frame) by reciprocal.
    // We always express the result as the scale APPLIED to whichever mesh is
    // being modified, indexed in that mesh's own XYZ frame.
    double sx[3];
    double maxAbsDelta = 0.0;
    for (int d = 0; d < 3; ++d) {
        double rd_len = detailXYZ[d];
        double rb_len = bentIJK[detailToBent[d]];
        if (rd_len < 1e-12 || rb_len < 1e-12) {
            res.rejected = true;
            res.rejectionReason = "degenerate axis length (one mesh is flat in some axis)";
            return res;
        }
        double ratio = rb_len / rd_len;       // detail -> bent
        if (mode == "source") {
            sx[d] = ratio;                     // grow detail toward bent
        } else {  // target
            // bent gets scaled in its own XYZ frame, but we want bent_x scale
            // to come from detail rank-paired with bent_x. That requires
            // inverting the detailToBent mapping below.
            sx[d] = 1.0;  // placeholder, fill in next loop
        }
        double drift = std::fabs(ratio - 1.0);
        if (drift > maxAbsDelta) maxAbsDelta = drift;
    }

    if (mode == "target") {
        // bentToDetail[b] = detail axis paired with bent axis b.
        int bentToDetail[3];
        for (int d = 0; d < 3; ++d) bentToDetail[detailToBent[d]] = d;
        for (int b = 0; b < 3; ++b) {
            double rd_len = detailXYZ[bentToDetail[b]];
            double rb_len = bentIJK[b];
            // Note: bent ijk lengths come from neutral arc length, but the
            // bent mesh's actual XYZ bbox length is what we'll be scaling.
            // For target rescale we still use detail/bent ratio in PARAMETRIC
            // (ijk) frame because that's what the mapper consumes -- the user
            // sees this as the fraction by which we shrink/expand the bent
            // mesh in its own physical XYZ. We approximate this as the same
            // ratio (1.0/ratio) since for moderate scales the PARAMETRIC arc
            // and the PHYSICAL extent move proportionally for slim bend
            // shapes. This is the operating point of the bbox-align feature.
            sx[b] = rd_len / rb_len;          // shrink bent toward detail
        }
    }

    // Always populate scale[] (even when rejected) so the diagnostic line
    // shows the would-be ratios. maxAbsDelta was computed in source-mode
    // form; recompute as max |1 - sx[i]| over all axes so target mode also
    // reflects what would be applied.
    double driftFromScales = 0.0;
    for (int i = 0; i < 3; ++i) {
        driftFromScales = std::max(driftFromScales, std::fabs(sx[i] - 1.0));
    }
    res.maxDriftPct = driftFromScales * 100.0;
    res.scale[0] = sx[0];
    res.scale[1] = sx[1];
    res.scale[2] = sx[2];

    if (res.maxDriftPct > maxDriftPct) {
        res.rejected = true;
        std::ostringstream rr;
        rr << "drift " << std::fixed << std::setprecision(3) << res.maxDriftPct
           << "% exceeds max " << maxDriftPct << "%";
        res.rejectionReason = rr.str();
        return res;
    }

    res.applied = (sx[0] != 1.0 || sx[1] != 1.0 || sx[2] != 1.0);
    return res;
}

}  // anonymous namespace

int runMapping(const std::string& bentFile, const std::string& flatFile,
               const std::string& outputFile, const ConsoleOutput& console,
               bool useParallel, bool forcePositive,
               bool flipX, bool flipY, bool flipZ,
               const std::string& bboxAlignMode,
               double bboxAlignMaxDriftPct,
               std::string* outScaledFlatPath,
               bool flipInputX, bool flipInputY, bool flipInputZ,
               const std::set<int>& targetPids) {
    Timer timer;

    // Load bent mesh
    console.info("Loading bent mesh: " + bentFile);
    KFileReader reader;
    Mesh bentMesh;
    try {
        bentMesh = reader.readFile(bentFile);
    } catch (const std::exception& e) {
        console.error("Failed to load bent mesh: " + std::string(e.what()));
        return 1;
    }
    console.success("Loaded " + std::to_string(bentMesh.getNodeCount()) + " nodes, " +
                   std::to_string(bentMesh.getElementCount()) + " elements");

    // Validate bent mesh
    auto bentValidation = Validator::validateBentMesh(bentMesh);
    if (!bentValidation.isValid) {
        for (const auto& err : bentValidation.errors) {
            console.error(err);
        }
        return 1;
    }
    for (const auto& warn : bentValidation.warnings) {
        console.warning(warn);
    }

    // Load flat mesh
    console.info("Loading flat mesh: " + flatFile);
    Mesh flatMesh;
    try {
        flatMesh = reader.readFile(flatFile);
    } catch (const std::exception& e) {
        console.error("Failed to load flat mesh: " + std::string(e.what()));
        return 1;
    }
    console.success("Loaded " + std::to_string(flatMesh.getNodeCount()) + " nodes, " +
                   std::to_string(flatMesh.getElementCount()) + " elements");

    for (const std::string& f : {bentFile, flatFile})
        if (const std::string w = KooRemapper::include_closure::unreadMeshWarning(f); !w.empty()) console.warning(w);

    // ★없는 파트 번호면 멈춘다(2026-12-22 · 사용자 결정 「모두 멈춘다」 — 예전엔 옮긴 절점 0 개로 rc 0 이거나 섞인 번호를 말없이 건너뛰었다)
    if (const std::string why = ModelAssembler::missingPartsWhy("map", std::vector<int>(targetPids.begin(), targetPids.end()), flatFile, &flatMesh); !why.empty()) {
        console.error(why);
        return 1;
    }

    // Validate flat mesh
    auto flatValidation = Validator::validateFlatMesh(flatMesh);
    if (!flatValidation.isValid) {
        for (const auto& err : flatValidation.errors) {
            console.error(err);
        }
        return 1;
    }

    // -----------------------------------------------------------------
    // bbox-align preprocessor (optional)
    // -----------------------------------------------------------------
    std::string scaledFlatTmpPath;
    bool flatScaled = false;   // source 모드가 평판의 크기를 실제로 바꿨다 — 아래에서 임시 파일로 남긴다(고리 prestress 의 기준)
    {
        std::string mode = bboxAlignMode;
        for (auto& c : mode) c = (char)std::tolower((unsigned char)c);
        if (mode != "none" && mode != "" && mode != "source" && mode != "target") {
            console.error("bbox_align: unknown mode '" + bboxAlignMode +
                          "' (expected: none | source | target)");
            return 1;
        }
        if (mode == "source" || mode == "target") {
            // Probe bent neutral arc lengths via a throwaway analyze.
            MeshRemapper probe;
            probe.setBentMesh(&bentMesh);
            probe.setFlatMesh(&flatMesh);
            if (!probe.analyzeBentOnly()) {
                console.error("bbox_align: bent analysis failed: " + probe.getErrorMessage());
                return 1;
            }
            double bentIJK[3] = {
                probe.getNeutralSizeI(),
                probe.getNeutralSizeJ(),
                probe.getNeutralSizeK()
            };

            Vector3D fMin0, fMax0;
            flatMesh.calculateBoundingBox(fMin0, fMax0);
            double detailXYZ[3] = {
                fMax0.x - fMin0.x,
                fMax0.y - fMin0.y,
                fMax0.z - fMin0.z
            };

            BboxAlignResult ba = computeBboxAlign(mode, bentIJK, detailXYZ,
                                                   bboxAlignMaxDriftPct);

            std::cout << "\n";
            console.header("bbox-align preprocessor");
            console.keyValue("Mode", mode);
            console.keyValue("Axis match", ba.axisMatch);
            {
                std::ostringstream s;
                s << std::fixed << std::setprecision(6)
                  << ba.scale[0] << " / " << ba.scale[1] << " / " << ba.scale[2]
                  << "  (drift " << std::setprecision(3) << ba.maxDriftPct << "%)";
                console.keyValue("Scale (X/Y/Z)", s.str());
            }

            if (ba.rejected) {
                console.error("bbox_align rejected: " + ba.rejectionReason);
                console.info("Raise bbox_align_max_drift if intentional, or fix the input "
                             "mesh sizing.");
                return 1;
            }
            if (ba.applied) {
                if (mode == "source") {
                    applyAffineScaleAboutCenter(flatMesh,
                                                ba.scale[0], ba.scale[1], ba.scale[2]);
                    flatScaled = true;
                } else {  // target
                    applyAffineScaleAboutCenter(bentMesh,
                                                ba.scale[0], ba.scale[1], ba.scale[2]);
                }
                console.success(std::string("Applied scale to ") +
                                (mode == "source" ? "detail flat" : "bent target"));
            } else {
                console.info("Bboxes already aligned within tolerance — no scaling needed.");
            }
        }
    }

    // -----------------------------------------------------------------
    // flip-input preprocessor (optional)
    //
    // Mirror the detail flat IN PLACE before mapping, so the resulting
    // mapped mesh has its features (slits, holes, asymmetric thickness
    // patterns) on the opposite face of the bent target -- WITHOUT
    // moving the mapped mesh's global coordinates the way output flip
    // (--flip-x/y/z) would. Useful when:
    //   * detail CAD has a slit on +Z face but the model needs it on -Z
    //     face of the bent target (e.g. inner vs outer surface swap)
    //   * detail handedness needs adjusting independent of bent location
    //
    // The node order of every solid is also rewound on odd-parity flips
    // (winding::flipAll) so the detail's Jacobian sign is preserved
    // through the mirror; the mapper's downstream sign-preservation logic
    // then matches the mirrored-detail's signs to the bent's Jacobian.
    //
    // Composition with bbox_align=source: BOTH transforms write into the
    // same temp .k file (path stored in scaledFlatTmpPath -- name kept
    // for back-compat though it now means "preprocessed flat") so chain
    // prestress sees the already-mirrored-AND-scaled flat as F's
    // reference.
    //
    // Composition with output flip (--flip-x/y/z): orthogonal. flip_input
    // mirrors detail BEFORE mapping; output flip mirrors result AFTER.
    // Both can be combined; main.cpp's chain prestress wraps the second
    // step's mirror around the same flat ref.
    // -----------------------------------------------------------------
    std::unordered_map<int, std::vector<std::string>> orthoExtra;   // `_ORTHO` 의 고친 덧카드(A · D) — 산출을 쓸 때 원문 대신 쓴다
    if (flipInputX || flipInputY || flipInputZ) {
        Vector3D fMin, fMax;
        flatMesh.calculateBoundingBox(fMin, fMax);
        double cx = (fMin.x + fMax.x) * 0.5;
        double cy = (fMin.y + fMax.y) * 0.5;
        double cz = (fMin.z + fMax.z) * 0.5;
        for (auto& kv : flatMesh.nodes) {
            Vector3D& p = kv.second.position;
            if (flipInputX) p.x = 2.0 * cx - p.x;
            if (flipInputY) p.y = 2.0 * cy - p.y;
            if (flipInputZ) p.z = 2.0 * cz - p.z;
        }
        // 홀수 축 거울은 모든 솔리드의 감김을 뒤집는다 — 절점 차례를 바꿔 되돌린다(2026-12-22 전엔 8 절점 육면체만)
        int parity = (flipInputX ? 1 : 0) + (flipInputY ? 1 : 0) + (flipInputZ ? 1 : 0);
        if ((parity % 2) != 0) {
            const std::string why = winding::flipAll(flatMesh);
            if (!why.empty()) {
                console.error("flip_input: " + why + " — 출력 파일을 쓰지 않았습니다");
                return 1;
            }
        }
        // `_ORTHO` 의 A · D(전역 벡터)도 거울 — 매핑이 잰 국소 회전은 뒤집은 평판부터라 이 거울을 모른다(2026-12-22)
        const double R[3][3] = {{flipInputX ? -1.0 : 1.0, 0, 0}, {0, flipInputY ? -1.0 : 1.0, 0}, {0, 0, flipInputZ ? -1.0 : 1.0}};
        for (auto& [eid, v] : flatMesh.elementVariants)
            if (v.kw >= 0 && v.extra.size() >= 2 && ortho_rot::isOrthoKeyword(flatMesh.variantKeywords[static_cast<size_t>(v.kw)]) &&
                ortho_rot::rotatePair(v.extra[0], v.extra[1], R, v.fw))
                orthoExtra[eid] = v.extra;
        std::string axes;
        if (flipInputX) axes += "X";
        if (flipInputY) axes += "Y";
        if (flipInputZ) axes += "Z";
        console.info("Input mirror: detail flat " + axes +
                     " axis flipped before mapping" +
                     ((parity % 2) != 0 ? " (solid connectivity swapped, parity restored)" : ""));
    }

    // If detail flat got pre-processed (bbox_align=source and/or
    // flip_input), persist it as a temp .k so chain prestress can use
    // the SAME pre-processed mesh as F's reference. Otherwise F would
    // compute against the un-pre-processed flat and reintroduce the
    // injected stretch / mirror as spurious residual strain.
    // ★예전엔 이 판정이 `scaledFlatTmpPath` 가 이미 찼는지를 보았는데 위 source 갈래가 그것을 한 번도 채우지 않아, source 만 주면
    //   임시 파일을 쓰지 않았고 고리 prestress 가 크기를 맞추기 **전** 평판을 기준으로 썼다(2026-11-07 — 카탈로그 · 코드 머리말은
    //   「source 는 임시 파일을 쓴다」). 이제 크기를 실제로 바꿨으면 쓴다.
    bool flatWasPreprocessed = flatScaled || flipInputX || flipInputY || flipInputZ;
    if (flatWasPreprocessed) {
        if (scaledFlatTmpPath.empty()) {
            scaledFlatTmpPath = outputFile + ".kr_tmp_preproc_flat.k";   // `.kr_tmp_` 표지 — 플랫폼이 산출로 올리지 않는다(2026-11-08)
        }
        KFileWriter w;
        // 앞처리한 기준은 평판의 카드(*PART · *SECTION · *MAT …)를 그대로 옮긴다 — 고리가 원래 평판과 같은 K-파일 재료를 본다.
        // ★뒤집어도(flip_input) 싣는다(2026-11-07 · 사용자 결정 「뒤집어도 재질을 싣는다」) — 예전엔 메시만 써서 E · nu 를 주지 않은
        //   고리가 조용히 변형률만 냈다. 절점 · 솔리드 요소는 뒤집은 메시에서(절점 차례 바꿈 포함), 나머지 카드는 평판 그대로다
        std::error_code tec;
        const bool tempExisted = std::filesystem::exists(scaledFlatTmpPath, tec);
        // 쓰기 실패는 아래 [WARN] 으로 견딘다(고리 prestress 가 원래 평판을 쓴다 · 산출과 무관) — 공용 쓰기 실패 기록에 남기지 않는다
        // (main 이 그것으로 rc 1 · 「잘렸을 수 있다」 를 내지 않게 · 마지막 검토)
        const bool wrote = [&] {
            KooRemapper::deck_write::Tolerated tolerated;
            return w.writeFileWithSource(scaledFlatTmpPath, flatMesh, flatFile, false);
        }();
        if (!wrote) {
            console.warning("Failed to write pre-processed flat temp: "
                            + w.getErrorMessage()
                            + " (chain prestress may report residual strain)");
            if (!tempExisted) std::remove(scaledFlatTmpPath.c_str());   // 이번에 쓰다 만 것만 지운다(2026-11-07)
            scaledFlatTmpPath.clear();
        } else if (outScaledFlatPath) {
            *outScaledFlatPath = scaledFlatTmpPath;
        }
    }

    // Perform mapping
    std::string modeStr = useParallel ? "parallel" : "single-threaded";
    console.info("Performing mesh mapping (" + modeStr + " mode)...");
    MeshRemapper remapper;
    remapper.setBentMesh(&bentMesh);
    remapper.setFlatMesh(&flatMesh);
    remapper.setForcePositive(forcePositive);
    if (forcePositive) {
        console.info("Force-positive mode: result solid Jacobians will be made positive "
                     "regardless of source winding.");
    }
    remapper.setOutputFlip(flipX, flipY, flipZ);
    if (flipX || flipY || flipZ) {
        std::string axes;
        if (flipX) axes += "X";
        if (flipY) axes += "Y";
        if (flipZ) axes += "Z";
        console.info("Output mirror: " + axes +
                     " axis flipped (solid connectivity swapped to preserve handedness if needed).");
    }
    if (!targetPids.empty()) {
        remapper.setTargetPids(targetPids);
        std::string pidList;
        for (int p : targetPids) {
            if (!pidList.empty()) pidList += ", ";
            pidList += std::to_string(p);
        }
        console.info("Target PIDs: " + pidList +
                     " — only nodes referenced by elements in these parts will be mapped; "
                     "everything else (other PIDs + orphans) passes through unchanged.");
    }

    // Set progress callback
    remapper.setProgressCallback([&console](int percent) {
        console.progressBar(percent);
    });

    if (!remapper.performMapping(useParallel)) {
        console.clearLine();
        console.error("Mapping failed: " + remapper.getErrorMessage());
        return 1;
    }
    console.clearLine();
    console.success("Mapping completed successfully");

    // Report auto-detected axis mapping
    int axisMap[3];
    remapper.getAxisMap(axisMap);
    auto ijkName = [](int v) -> std::string {
        return (v == 0) ? "i" : (v == 1) ? "j" : "k";
    };
    bool isIdentity = (axisMap[0] == 0 && axisMap[1] == 1 && axisMap[2] == 2);
    std::cout << "\n";
    console.header("Auto Axis Mapping (detail XYZ -> bent ijk)");

    // Source lengths used for ranking (for diagnostic clarity)
    double bentI = remapper.getNeutralSizeI();
    double bentJ = remapper.getNeutralSizeJ();
    double bentK = remapper.getNeutralSizeK();
    // 평판 bbox 는 step3 이 잰 값을 받는다 — 매핑 뒤 같은 평판으로 다시 재던 것.
    Vector3D fMin, fMax;
    remapper.getFlatBounds(fMin, fMax);
    double dX = fMax.x - fMin.x, dY = fMax.y - fMin.y, dZ = fMax.z - fMin.z;

    auto fmt3 = [](double a, double b, double c) {
        std::ostringstream ss;
        ss << std::fixed << std::setprecision(3)
           << a << " / " << b << " / " << c;
        return ss.str();
    };
    console.keyValue("Bent ijk lengths",  fmt3(bentI, bentJ, bentK));
    console.keyValue("Detail XYZ lengths", fmt3(dX, dY, dZ));
    console.keyValue("Detail X -> bent", ijkName(axisMap[0]));
    console.keyValue("Detail Y -> bent", ijkName(axisMap[1]));
    console.keyValue("Detail Z -> bent", ijkName(axisMap[2]));
    if (!isIdentity) {
        console.info("Detail axes were reordered to match bent ijk arc lengths.");
    }
    const std::string& topo = remapper.getTopologyDiagnostic();
    if (!topo.empty()) {
        console.info("Topology: " + topo);
    }
    {
        long long filled = remapper.getGridFilledCount();
        long long total  = remapper.getGridTotalCount();
        bool active = remapper.isGridLookupActive();
        if (total > 0) {
            double pct = 100.0 * (double)filled / (double)total;
            char buf[128];
            std::snprintf(buf, sizeof(buf),
                "%lld / %lld grid nodes (%.2f%%)  active=%s",
                filled, total, pct, active ? "yes" : "no");
            console.keyValue("Interior grid lookup", std::string(buf));
        }
    }

    // Print statistics
    const auto& stats = remapper.getStats();

    // Format helper: scientific notation for small magnitudes, fixed for
    // values in a "human" range. std::to_string truncates anything below
    // ~1e-6 to "0.000000" which is highly misleading when the actual value
    // is 1e-19 (genuine collapse) vs 1e-7 (just small but valid).
    auto fmtJac = [](double v) -> std::string {
        char buf[32];
        double a = std::fabs(v);
        if (a == 0.0) return "0";
        if (a < 1e-3 || a >= 1e7) {
            std::snprintf(buf, sizeof(buf), "%+.6e", v);
        } else {
            std::snprintf(buf, sizeof(buf), "%.6f", v);
        }
        return std::string(buf);
    };

    // Source mesh diagnostic (pre-map). Helps separate source-side bugs
    // from mapping-side bugs.
    if (stats.sourceHex8Count > 0) {
        std::cout << "\n";
        console.header("Source Mesh Diagnostic (pre-map jacFlat)");
        console.keyValue("HEX8 elements analyzed", std::to_string(stats.sourceHex8Count));
        console.keyValue("Positive jacFlat (right-handed)",
                         std::to_string(stats.sourcePosJacCount));
        if (stats.sourceNegJacCount > 0) {
            console.warning("Negative jacFlat (left-handed CW winding): " +
                            std::to_string(stats.sourceNegJacCount));
        }
        if (stats.sourceDegenerateCount > 0) {
            console.warning("Degenerate (|jacFlat| < 1e-15): " +
                            std::to_string(stats.sourceDegenerateCount));
        }
        console.keyValue("Source jacFlat range",
                         fmtJac(stats.sourceMinJac) + " to " +
                         fmtJac(stats.sourceMaxJac));
        if (stats.sourceNegJacCount > 0 && stats.sourcePosJacCount > 0) {
            console.warning("Source mesh has MIXED orientation. "
                            "Per-element correction will preserve each element's source sign. "
                            "Use --force-positive if you want all output positive.");
        }
    }

    std::cout << "\n";
    console.header("Mapping Statistics");
    console.keyValue("Nodes processed", std::to_string(stats.nodesProcessed));
    console.keyValue("Elements processed", std::to_string(stats.elementsProcessed));
    console.keyValue("Min Jacobian", fmtJac(stats.minJacobian));
    console.keyValue("Max Jacobian", fmtJac(stats.maxJacobian));
    console.keyValue("Avg Jacobian", fmtJac(stats.avgJacobian));
    if (stats.invalidElements > 0) {
        console.warning("Invalid elements (negative Jacobian): " +
                       std::to_string(stats.invalidElements));
    }
    if (stats.reorientedElements > 0) {
        console.info("Reoriented elements (connectivity swap for sign match): " +
                     std::to_string(stats.reorientedElements));
    }
    console.keyValue("Processing time", std::to_string(stats.processingTimeMs) + " ms");
    std::cout << "\n";

    // Write output (use mapped positions).
    //
    // Preserve the flat input's non-geometry cards (*PART, *SECTION_*, *MAT_*,
    // *CONTROL_*, *CONTACT_*, *BOUNDARY_*, *INCLUDE, …) so the result is a
    // self-contained LS-DYNA deck rather than a NODE+ELEMENT_SOLID stub.
    // The flat file is the canonical source for material/part definitions in
    // the standard workflow (CAD-derived geometry + material assignment); the
    // bent reference contributes only the target shape.
    console.info("Writing output: " + outputFile);
    KFileWriter writer;
    // ★`_ORTHO` 의 재질 방향(A · D — 전역 벡터)을 형상과 함께 돌린다(2026-12-04 · 사용자 결정 「형상과 함께 돌린다」) — 요소마다 평판 · 굽은
    //   요소 틀(평판 요소의 절점 1 · 2 · 4 — 같은 절점 번호)로 국소 회전 R = T_후 · T_전ᵀ 을 재 덧카드의 A · D 줄만 R 로. d 가 0(A1 = BETA)
    //   이면 그대로. 예전엔 원문 그대로 두어 굽은 판의 재질 축이 평판의 전역 방향에 남았다
    //   거울(뒤집기)이 끼면 R 에 거울도 담긴다(2026-12-22) — 입력 거울만으로 바뀐 A · D 는 위에서 이미 담았다
    {
        const Mesh& res = remapper.getResult();
        std::vector<int> failed;
        const size_t n = ortho_rot::rotateOrthoElements(res, flatMesh,
            [&](int nid, Vector3D& p) { const Node* nd = flatMesh.getNode(nid); if (!nd) return false; p = nd->position; return true; },
            [&](int nid, Vector3D& p) { const Node* nd = res.getNode(nid); if (!nd) return false; p = nd->getEffectivePosition(); return true; },
            orthoExtra, &failed);
        if (n > 0) console.info("_ORTHO 재질 방향(A · D) — 요소 " + std::to_string(n) + " 개를 요소의 국소 회전으로 돌렸다");
        if (!failed.empty())
            console.warning("_ORTHO 요소 " + std::to_string(failed.size()) + " 개(첫 EID " + std::to_string(failed.front()) +
                            ")는 요소 틀(절점 1 · 2 · 4)을 세울 수 없어 A · D 를 그대로 두었다");
        writer.setVariantExtraOverride(&orthoExtra);
    }
    // ★형상이 비친 솔리드의 면(`*SET_SEGMENT` · `*LOAD_SEGMENT` …)은 절점 차례도 뒤집어 법선이 요소의 바깥(안)을 그대로 보게 한다(2026-12-22 ·
    //   사용자 결정 「면 차례도 같이 뒤집는다」) — 예전엔 그 면에 건 압력이 반대로 작용했다
    SegmentFlip segments;
    writer.setSourceEdit([&](const std::vector<std::string>& lines, std::unordered_map<size_t, std::string>& newLine, std::string& why) {
        const bool inputMirrored = ((flipInputX ? 1 : 0) + (flipInputY ? 1 : 0) + (flipInputZ ? 1 : 0)) % 2 == 1;
        segments = flipSegments(flatFile, lines, flatMesh, remapper.getResult(), inputMirrored, newLine);
        why = segments.refusal;
        return why.empty();
    });
    if (!writer.writeFileWithSource(outputFile, remapper.getResult(), flatFile, true)) {
        console.error("Failed to write output: " + writer.getErrorMessage());
        return 1;
    }
    if (const std::string w = foamref::check("map", flatFile, outputFile); !w.empty()) console.warning(w);
    if (!segments.reversed.empty()) console.info(segments.reversed);
    if (!segments.warning.empty()) console.warning(segments.warning);
    console.success("Output written successfully");

    timer.stop();
    console.info("Total time: " + timer.elapsedString());

    return 0;
}

/**
 * Run shell-based mapping operation
 */
int runShellMapping(const std::string& bentShellFile, const std::string& flatFile,
                    const std::string& outputFile, double thickness,
                    const ConsoleOutput& console) {
    Timer timer;
    // ★쓰기 관문(2026-11-07 · output_guard) — 산출이 읽는 메시(그 인클루드까지)와 같은 파일이면 읽기 · 쓰기 전에 거절한다
    {
        auto reads = KooRemapper::output_guard::modelInputs(bentShellFile, "bent_shell");
        for (auto& r : KooRemapper::output_guard::modelInputs(flatFile, "flat_detail")) reads.push_back(std::move(r));
        if (KooRemapper::output_guard::refuse("shellmap", {outputFile}, reads, console)) return 1;
    }

    // Load bent shell mesh
    console.info("Loading bent shell mesh: " + bentShellFile);
    ShellReader shellReader;
    ShellMesh bentShell;
    try {
        bentShell = shellReader.readFile(bentShellFile);
    } catch (const std::exception& e) {
        console.error("Failed to load bent shell mesh: " + std::string(e.what()));
        return 1;
    }
    console.success("Loaded " + std::to_string(bentShell.getNodeCount()) + " nodes, " +
                   std::to_string(bentShell.getElementCount()) + " shell elements");

    // Validate
    std::string validationError;
    if (!bentShell.validate(validationError)) {
        console.error("Shell mesh validation failed: " + validationError);
        return 1;
    }

    // Load flat detail mesh
    console.info("Loading flat detail mesh: " + flatFile);
    KFileReader reader;
    Mesh flatMesh;
    try {
        flatMesh = reader.readFile(flatFile);
    } catch (const std::exception& e) {
        console.error("Failed to load flat mesh: " + std::string(e.what()));
        return 1;
    }
    console.success("Loaded " + std::to_string(flatMesh.getNodeCount()) + " nodes, " +
                   std::to_string(flatMesh.getElementCount()) + " elements");
    // ★평면 덱 요소의 절점이 인클루드에 있으면 멈춘다(2026-12-19 · 12차 RD 검토 결정 Q3 (가) 「shellmap — 평면 덱 절점이 인클루드에 있으면 rc 1(B3 글
    //   꼴)」) — 이 명령은 평면 덱의 주 덱만 읽고 쓴다. 예전엔 그 절점을 못 읽어 「0 nodes mapped」 로 rc 0 이었다(경고 없음)
    {
        std::set<int> missing, present;
        for (const auto& [eid, e] : flatMesh.getElements()) {
            (void)eid;
            flatMesh.forEachElementNode(e, [&](int nid) { if (nid > 0) (flatMesh.getNode(nid) ? present : missing).insert(nid); });
        }
        // 겹친 번호(Q4 — B4 글) · 인클루드에만 있는 절점(B3 글) — 주 덱만 읽고 쓰는 단독 op 의 공용 관문
        const std::string why = KooRemapper::include_closure::mainOnlyNodesRefusal("shellmap", flatFile, present, missing, "닫힘을 펼친 한 파일을 주십시오(strip 의 flatten_includes: true 로 펼친다)");
        if (!why.empty()) { console.error(why); return 1; }
    }
    for (const std::string& f : {bentShellFile, flatFile})
        if (const std::string w = KooRemapper::include_closure::unreadMeshWarning(f); !w.empty()) console.warning(w);

    // Auto-detect thickness from flat mesh Z-range if not specified
    if (thickness <= 0.0) {
        auto [bbMin, bbMax] = flatMesh.getBoundingBox();
        thickness = bbMax.z - bbMin.z;
        if (thickness < 1e-15) {
            // Shell detail (no Z extent) - set thickness to 0
            thickness = 0.0;
            console.info("Detail mesh appears to be a shell (no Z extent)");
        } else {
            console.info("Auto-detected thickness from Z-range: " + std::to_string(thickness));
        }
    } else {
        console.info("Using specified thickness: " + std::to_string(thickness));
    }

    // Build shell mapper
    console.info("Unfolding shell mesh and building mapper...");
    ShellMapper mapper;
    if (!mapper.build(bentShell)) {
        console.error("Failed to build shell mapper: " + mapper.getErrorMessage());
        return 1;
    }

    // Perform mapping (auto-aligns flat detail BB to unfolded shell BB)
    console.info("Mapping flat mesh onto bent shell...");
    Mesh resultMesh;
    if (!mapper.mapMesh(flatMesh, resultMesh, thickness)) {
        console.error("Mapping failed: " + mapper.getErrorMessage());
        return 1;
    }

    // Report unfolding results(매핑 뒤에 — 펼 수 없는 셸이면 mapMesh 가 펼친 판을 고른다)
    const auto& unfolder = mapper.getUnfolder();
    std::cout << "\n";
    console.header("Shell Unfolding Results");
    console.keyValue("Flat extent X", std::to_string(unfolder.getTotalLengthX()));
    console.keyValue("Flat extent Y", std::to_string(unfolder.getTotalLengthY()));
    console.keyValue("Max distortion", std::to_string(unfolder.getMaxDistortion() * 100.0) + "%");
    console.keyValue("Avg distortion", std::to_string(unfolder.getAvgDistortion() * 100.0) + "%");

    if (unfolder.getMaxDistortion() > 0.05) {
        console.warning("High area distortion detected (>" + std::to_string(5.0) +
                       "%). Surface may not be developable.");
    }
    std::cout << "\n";

    // ── 정합이 **조용히 틀리는** 세 자리를 소리 내어 말한다 (2026-10-02 현장 보고 §1-4·1-5·1-6).
    //    거동은 바꾸지 않는다 — 바꾸면 기존 산출물이 전부 달라진다. 대신 "정상처럼 보이는" 상태를
    //    없앤다. 그 보고의 증상이 전부 `Max distortion 0.000000%` 와 함께 나왔다.
    if (mapper.isAxesSwapped()) {
        // ⚠ 반사가 아니다 — 야코비 행렬 `[[0,-sy],[sx,0]]`, 행렬식 `+sx*sy > 0` 인 **90° 회전**이다.
        //    다만 **flat Y 의 방향이 뒤집힌다.** 그 사실을 말하지 않으면 Y 비대칭 요소(카메라 홀·
        //    끝단 캡)가 반대쪽에 놓여도 로그가 조용하다.
        console.info("Auto-alignment: axes swapped (flat X -> unfold Y, flat Y -> unfold X) — "
                     "90도 회전입니다(반사 아님). ⚠ flat Y 의 **방향이 뒤집힙니다** — Y 비대칭 "
                     "형상은 좌우가 바뀝니다(대칭이면 보이지 않습니다).");
    }

    // §1-4 — bbox 정합은 디테일을 셸의 펴진 길이에 **맞춰 늘린다.** 길이가 어긋나면 그 차이가
    //        그대로 가짜 변형률이 된다. 임계는 0.05%(보고가 제안한 값).
    if (const std::string w = mapper.stretchText(); !w.empty()) {
        console.warning(w);
        console.info("  → 기준 셸의 펴진 길이를 디테일 실측 길이에 맞추면 0 에 가까워집니다.");
    }

    // §1-6 — `flat_detail` 의 z 가 **그대로 법선 오프셋**이다(`mapPoint`: surfacePos + normal*z).
    //        그래서 중립축이 z=0 에 있어야 한다. 공식 예제 `arc_flat.k` 가 Z -0.1~+0.1 인 이유다.
    //        보고 실측: 적층이 z≈-6.3 에 있어 그대로 넣으니 X 폭 17.75mm(정답 5.30)·음수 야코비안
    //        4,125개가 나왔는데 로그는 "미매핑 0 · Max distortion 0.000000%" 였다.
    {
        double zmin = 0.0, zmax = 0.0; bool first = true;
        for (const auto& [nid, nd] : flatMesh.getNodes()) {
            const double z = nd.z();
            if (first) { zmin = zmax = z; first = false; }
            else { if (z < zmin) zmin = z; if (z > zmax) zmax = z; }
        }
        if (!first) {
            const double zc = 0.5 * (zmin + zmax);
            const double zspan = zmax - zmin;
            char buf[256];
            snprintf(buf, sizeof(buf), "flat_detail z 범위 %.4f ~ %.4f (중심 %+.4f, 두께 %.4f)",
                     zmin, zmax, zc, zspan);
            console.keyValue("중립축 위치", buf);
            // 중심이 자기 두께의 절반을 넘게 벗어나 있으면 z=0 전제를 깬 것이다.
            const double ref = (zspan > 1e-12) ? zspan : ((thickness > 1e-12) ? thickness : 1.0);
            if (std::abs(zc) > 0.5 * ref) {
                snprintf(buf, sizeof(buf),
                         "flat_detail 의 중립축이 z=0 에서 %+.4f 벗어나 있습니다(두께 %.4f의 %.1f배) — "
                         "z 는 **그대로 법선 오프셋**으로 쓰입니다. 기준면에서 그만큼 밀려 매핑되고, "
                         "음수 야코비안이 생길 수 있습니다.", zc, ref, std::abs(zc) / ref);
                console.warning(buf);
                console.info("  → 디테일을 중립축이 z=0 이 되도록 옮긴 뒤 넣으세요.");
            }
        }
    }

    console.success("Mapping completed: " + std::to_string(static_cast<int>(flatMesh.getNodeCount()) - mapper.getUnmappedCount()) + " nodes mapped");

    // Write output — preserve flat's non-geometry cards (see runMapping for rationale).
    console.info("Writing output: " + outputFile);
    KFileWriter writer;
    // ★`_ORTHO` 의 재질 방향(A · D)을 형상과 함께 돌린다(2026-12-04 · δ6a 설계 「권고대로 모두」 — map 과 같은 셈: 평판 · 매핑된 요소 틀의
    //   국소 회전 R = T_후 · T_전ᵀ · d 가 0(A1 = BETA)이면 그대로). 예전엔 원문 그대로 두어 셸 위에 감긴 판의 재질 축이 평판의 전역 방향에 남았다
    std::unordered_map<int, std::vector<std::string>> orthoExtra;
    {
        std::vector<int> failed;
        const size_t n = ortho_rot::rotateOrthoElements(resultMesh, flatMesh,
            [&](int nid, Vector3D& p) { const Node* nd = flatMesh.getNode(nid); if (!nd) return false; p = nd->position; return true; },
            [&](int nid, Vector3D& p) { const Node* nd = resultMesh.getNode(nid); if (!nd) return false; p = nd->getEffectivePosition(); return true; },
            orthoExtra, &failed);
        if (n > 0) console.info("_ORTHO 재질 방향(A · D) — 요소 " + std::to_string(n) + " 개를 요소의 국소 회전으로 돌렸다");
        if (!failed.empty())
            console.warning("_ORTHO 요소 " + std::to_string(failed.size()) + " 개(첫 EID " + std::to_string(failed.front()) +
                            ")는 요소 틀(절점 1 · 2 · 4)을 세울 수 없어 A · D 를 그대로 두었다");
        writer.setVariantExtraOverride(&orthoExtra);
    }
    if (!writer.writeFileWithSource(outputFile, resultMesh, flatFile, true)) {
        console.error("Failed to write output: " + writer.getErrorMessage());
        return 1;
    }
    if (const std::string w = foamref::check("shellmap", flatFile, outputFile); !w.empty()) console.warning(w);
    console.success("Output written successfully");

    timer.stop();
    console.info("Total time: " + timer.elapsedString());

    return 0;
}

/**
 * Generate example meshes
 */
int runGenerate(const std::string& type, const std::string& outputPrefix,
                int dimI, int dimJ, int dimK, const ConsoleOutput& console) {
    console.info("Generating example meshes...");

    ExampleMeshConfig config;
    config.dimI = dimI;
    config.dimJ = dimJ;
    config.dimK = dimK;

    // Parse type
    if (type == "teardrop") {
        config.bentType = BentMeshType::TEARDROP;
    } else if (type == "arc") {
        config.bentType = BentMeshType::ARC;
    } else if (type == "scurve") {
        config.bentType = BentMeshType::S_CURVE;
    } else if (type == "helix") {
        config.bentType = BentMeshType::HELIX;
    } else if (type == "torus") {
        config.bentType = BentMeshType::TORUS;
    } else if (type == "twist") {
        config.bentType = BentMeshType::TWIST;
    } else if (type == "bendtwist") {
        config.bentType = BentMeshType::BEND_TWIST;
    } else if (type == "wave") {
        config.bentType = BentMeshType::WAVE;
    } else if (type == "bulge") {
        config.bentType = BentMeshType::BULGE;
    } else if (type == "taper") {
        config.bentType = BentMeshType::TAPER;
    } else if (type == "waterdrop") {
        config.bentType = BentMeshType::WATERDROP;
        // 폴더블 디스플레이 치수: 길이 160mm, 폭 70mm, 두께 1mm
        config.lengthI = 160.0;  // 길이 (접히는 방향)
        config.lengthJ = 70.0;   // 폭 (넓은 방향)
        config.lengthK = 1.0;    // 두께 (얇음)
        config.waterdropFoldRadius = 2.0;  // U자 반경 2mm
        config.waterdropFlatRatio = 0.45;  // 양쪽 45%씩 평평, 중간 10%가 U자
    } else {
        console.error("Unknown mesh type: " + type);
        console.info("Valid types: teardrop, arc, scurve, helix, torus, twist, bendtwist, wave, bulge, taper, waterdrop");
        return 1;
    }

    ExampleMeshGenerator generator;

    // Generate bent mesh
    std::string bentFile = outputPrefix + "_bent.k";
    console.info("Generating bent mesh (" + type + ")...");
    Mesh bentMesh = generator.generateBentMesh(config);
    console.success("Generated " + std::to_string(bentMesh.getNodeCount()) + " nodes, " +
                   std::to_string(bentMesh.getElementCount()) + " elements");

    KFileWriter writer;
    if (!writer.writeFile(bentFile, bentMesh)) {
        console.error("Failed to write bent mesh: " + writer.getErrorMessage());
        return 1;
    }
    console.success("Written: " + bentFile);

    // Generate flat mesh
    std::string flatFile = outputPrefix + "_flat.k";
    console.info("Generating flat mesh...");
    Mesh flatMesh = generator.generateFlatMesh(config);
    console.success("Generated " + std::to_string(flatMesh.getNodeCount()) + " nodes, " +
                   std::to_string(flatMesh.getElementCount()) + " elements");

    if (!writer.writeFile(flatFile, flatMesh)) {
        console.error("Failed to write flat mesh: " + writer.getErrorMessage());
        return 1;
    }
    console.success("Written: " + flatFile);

    // Generate fine flat mesh for mapping test
    std::string fineFile = outputPrefix + "_flat_fine.k";
    console.info("Generating refined flat mesh for mapping test...");
    Mesh fineMesh = generator.generateFlatUnstructuredMesh(config, 2);
    console.success("Generated " + std::to_string(fineMesh.getNodeCount()) + " nodes, " +
                   std::to_string(fineMesh.getElementCount()) + " elements");

    if (!writer.writeFile(fineFile, fineMesh)) {
        console.error("Failed to write fine mesh: " + writer.getErrorMessage());
        return 1;
    }
    console.success("Written: " + fineFile);

    // Generate tetrahedral flat mesh for mapping test
    std::string tetFile = outputPrefix + "_flat_tet.k";
    console.info("Generating tetrahedral flat mesh for mapping test...");
    Mesh tetMesh = generator.generateFlatTetMesh(config);
    console.success("Generated " + std::to_string(tetMesh.getNodeCount()) + " nodes, " +
                   std::to_string(tetMesh.getElementCount()) + " elements (TET4)");

    if (!writer.writeFile(tetFile, tetMesh)) {
        console.error("Failed to write tet mesh: " + writer.getErrorMessage());
        return 1;
    }
    console.success("Written: " + tetFile);

    std::cout << "\n";
    console.info("Example usage for mapping:");
    console.println("  KooRemapper map " + bentFile + " " + fineFile + " " +
                   outputPrefix + "_mapped.k");
    console.println("  KooRemapper map " + bentFile + " " + tetFile + " " +
                   outputPrefix + "_mapped_tet.k");

    return 0;
}

/**
 * Calculate strain between two meshes
 */
int runStrain(const std::string& refFile, const std::string& defFile,
              const std::string& outputFile, const std::string& strainType,
              const ConsoleOutput& console) {
    Timer timer;
    // ★쓰기 관문(2026-11-07 · output_guard) — 산출이 읽는 메시(그 인클루드까지)와 같은 파일이면 읽기 · 쓰기 전에 거절한다
    {
        auto reads = KooRemapper::output_guard::modelInputs(refFile, "기준 메시");
        for (auto& r : KooRemapper::output_guard::modelInputs(defFile, "변형 메시")) reads.push_back(std::move(r));
        if (KooRemapper::output_guard::refuse("strain", {outputFile}, reads, console)) return 1;
    }

    // Load reference mesh
    console.info("Loading reference mesh: " + refFile);
    KFileReader reader;
    Mesh refMesh;
    try {
        refMesh = reader.readFile(refFile);
    } catch (const std::exception& e) {
        console.error("Failed to load reference mesh: " + std::string(e.what()));
        return 1;
    }
    console.success("Loaded " + std::to_string(refMesh.getNodeCount()) + " nodes, " +
                   std::to_string(refMesh.getElementCount()) + " elements");

    // Load deformed mesh
    console.info("Loading deformed mesh: " + defFile);
    Mesh defMesh;
    try {
        defMesh = reader.readFile(defFile);
    } catch (const std::exception& e) {
        console.error("Failed to load deformed mesh: " + std::string(e.what()));
        return 1;
    }
    console.success("Loaded " + std::to_string(defMesh.getNodeCount()) + " nodes, " +
                   std::to_string(defMesh.getElementCount()) + " elements");
    for (const auto& [name, m] : {std::make_pair(refFile, &refMesh), std::make_pair(defFile, &defMesh)})
        if (const std::string w = KooRemapper::midorder::tet10OrderWarning(*m); !w.empty()) console.warning(name + " — " + w);
    for (const std::string& f : {refFile, defFile})
        if (const std::string w = KooRemapper::include_closure::unreadMeshWarning(f); !w.empty()) console.warning(w);
    // 빈 메시는 잴 것이 없다 — 예전엔 rc 0 으로 머리 한 줄뿐인 CSV 를 썼다(주 덱이 `*INCLUDE` 뿐일 때 · 2026-11-21)
    for (const auto& why : {KooRemapper::include_scan::emptyMeshWhy(refFile, refMesh.getNodeCount(), refMesh.getElementCount()),
                            KooRemapper::include_scan::emptyMeshWhy(defFile, defMesh.getNodeCount(), defMesh.getElementCount())}) {
        if (!why.empty()) { console.error(why); return 1; }
    }

    // Setup strain calculator
    StrainCalculator calc;
    calc.setReferenceMesh(&refMesh);
    calc.setDeformedMesh(&defMesh);

    // Set strain type
    if (strainType == "engineering") {
        calc.setStrainType(StrainCalculator::StrainType::ENGINEERING);
    } else if (strainType == "green") {
        calc.setStrainType(StrainCalculator::StrainType::GREEN_LAGRANGE);
    } else if (strainType == "log") {
        calc.setStrainType(StrainCalculator::StrainType::LOGARITHMIC);
    }

    // Calculate strains
    console.info("Calculating strains...");
    if (!calc.calculate()) {
        console.error("Strain calculation failed: " + calc.getErrorMessage());
        return 1;
    }
    console.success("Strain calculation completed");

    // Get statistics
    const auto& stats = calc.getStatistics();
    std::cout << "\n";
    console.header("Strain Statistics");
    console.keyValue("Max Von Mises", std::to_string(stats.maxVonMises));
    console.keyValue("Avg Von Mises", std::to_string(stats.avgVonMises));
    console.keyValue("Max Volumetric", std::to_string(stats.maxVolumetric));
    console.keyValue("Min Volumetric", std::to_string(stats.minVolumetric));
    console.keyValue("Max Principal", std::to_string(stats.maxPrincipal));
    console.keyValue("Min Principal", std::to_string(stats.minPrincipal));
    std::cout << "\n";

    // Export to CSV
    console.info("Exporting results: " + outputFile);
    if (!calc.exportToCSV(outputFile)) {
        const auto& wf = KooRemapper::deck_write::failures();   // 쓰다 멈췄으면 그 까닭(3차 4판 L-18)
        console.error("Failed to export results" + (wf.empty() ? std::string() : " — CSV 쓰기가 멈췄다: " + wf.back()));
        return 1;
    }
    console.success("Results exported successfully");

    timer.stop();
    console.info("Total time: " + timer.elapsedString());

    return 0;
}

/**
 * Unfold a bent mesh to generate flat mesh
 */
int runUnfold(const std::string& bentFile, const std::string& outputFile,
              const ConsoleOutput& console) {
    Timer timer;
    // ★쓰기 관문(2026-11-07 · output_guard) — 산출이 읽는 메시(그 인클루드까지)와 같은 파일이면 읽기 · 쓰기 전에 거절한다
    if (KooRemapper::output_guard::refuse("unfold", {outputFile}, KooRemapper::output_guard::modelInputs(bentFile, "bent"), console)) return 1;

    // Load bent mesh
    console.info("Loading bent mesh: " + bentFile);
    KFileReader reader;
    Mesh bentMesh;
    try {
        bentMesh = reader.readFile(bentFile);
    } catch (const std::exception& e) {
        console.error("Failed to load bent mesh: " + std::string(e.what()));
        return 1;
    }
    console.success("Loaded " + std::to_string(bentMesh.getNodeCount()) + " nodes, " +
                   std::to_string(bentMesh.getElementCount()) + " elements");
    if (const std::string w = KooRemapper::include_closure::unreadMeshWarning(bentFile); !w.empty()) console.warning(w);

    // Validate bent mesh
    auto bentValidation = Validator::validateBentMesh(bentMesh);
    if (!bentValidation.isValid) {
        for (const auto& err : bentValidation.errors) {
            console.error(err);
        }
        return 1;
    }
    for (const auto& warn : bentValidation.warnings) {
        console.warning(warn);
    }

    // Generate flat mesh
    console.info("Generating flat mesh from bent mesh...");
    FlatMeshGenerator generator;
    Mesh flatMesh = generator.generateFlatMesh(bentMesh);
    flatMesh.inheritReaderLoss(bentMesh);   // DF-14 — 새로 지은 메시라 굽은 덱이 잃은 요소를 옮겨 받는다(쓰기가 거절한다)
    // 두께 셸(`*ELEMENT_TSHELL` — 리더가 육면체 칸으로 읽는다)은 펼쳐도 두께 셸이다 — 같은 번호의 요소를 그 키워드로 쓴다(2026-11-08 —
    // 원본 없는 쓰기가 `*ELEMENT_SOLID` 로 써서 두께 셸이 솔리드가 됐다)
    for (int eid : bentMesh.thickShellIds)
        if (flatMesh.elements.count(eid)) flatMesh.thickShellIds.insert(eid);
    // 옵션 변형(`*ELEMENT_SOLID_ORTHO` …)도 펼쳐도 그 변형이다 — 같은 번호의 요소를 그 키워드 · 덧카드째 쓴다(D17 · 2026-12-04)
    flatMesh.inheritVariants(bentMesh);
    // ★`_ORTHO` 의 A · D 도 형상과 함께 돌린다(2026-12-04 · 「형상과 함께 돌린다」) — 굽은 → 펼친 코너 좌표(같은 절점 번호 — 펼친 메시는
    //   격자 차례로 절점을 다시 늘어놓지만 번호는 그대로다)로 잰 국소 회전. 예전엔 A · D 를 원문 그대로 썼다
    {
        std::unordered_map<int, std::vector<std::string>> orthoExtra;
        std::vector<int> failed;
        const size_t n = ortho_rot::rotateOrthoElements(flatMesh, bentMesh,
            [&](int nid, Vector3D& p) { const Node* nd = bentMesh.getNode(nid); if (!nd) return false; p = nd->position; return true; },
            [&](int nid, Vector3D& p) { const Node* nd = flatMesh.getNode(nid); if (!nd) return false; p = nd->position; return true; },
            orthoExtra, &failed);
        for (auto& [eid, ex] : orthoExtra) flatMesh.elementVariants[eid].extra = std::move(ex);
        if (n > 0) console.info("_ORTHO 재질 방향(A · D) — 요소 " + std::to_string(n) + " 개를 요소의 국소 회전으로 돌렸다");
        if (!failed.empty())
            console.warning("_ORTHO 요소 " + std::to_string(failed.size()) + " 개(첫 EID " + std::to_string(failed.front()) +
                            ")는 요소 틀(절점 1 · 2 · 4)을 세울 수 없어 A · D 를 그대로 두었다");
    }
    // ★2차 솔리드(맨 카드의 ELFORM 23 · `_H20` 변형 — 20 절점 육면체) — 펼친 뒤 **모서리 가운데에 중간절점을 다시 둔다**(2026-12-04 · 사용자 결정
    //   「권고 없던 셋 — 셋 다 짓는다」). 펼친 메시는 격자 절점(코너)만 지으므로, 굽은 요소의 모서리(코너 번호 짝) → 중간절점 번호를 찾아 펼친
    //   요소의 코너 차례(격자 차례로 다시 놓였을 수 있다)로 N9-N20(topo::midEdgesOf 차례 — convert hex20 과 같다)을 다시 매기고, 그 절점을 펼친
    //   두 코너의 가운데에 놓는다(같은 번호의 중간절점은 이웃 요소와 같은 모서리라 같은 자리). 모서리에 놓이지 않는 절점이 있는 2차(27 · 64 절점
    //   …)는 예전처럼 쓰지 않고 rc 1. 12-04 앞 판은 그 요소를 거절했고, 그 앞은 맨 카드를 코너 여덟의 한 줄로 써(rc 0) 카드가 모자랐다
    {
        const auto& E = topo::midEdgesOf(ElementType::HEX20);
        int first = 0;
        size_t count = 0, firstN = 0, rebuilt = 0;
        std::set<int> placed;
        for (const auto& [eid, all] : bentMesh.solidAllNodes) {
            auto fe = flatMesh.elements.find(eid);
            if (fe == flatMesh.elements.end() || flatMesh.allNodesOf(eid)) continue;
            bool ok = all.size() == 20 && bentMesh.elements.at(eid).type == ElementType::HEX8;
            std::map<std::pair<int, int>, int> midOf;   // 굽은 요소의 모서리(코너 번호 짝) → 중간절점
            for (size_t e = 0; ok && e < E.size(); ++e) {
                const int a = all[static_cast<size_t>(E[e].first)], b = all[static_cast<size_t>(E[e].second)];
                midOf[{std::min(a, b), std::max(a, b)}] = all[8 + e];
            }
            std::vector<int> nn(20, 0);
            for (size_t q = 0; ok && q < 8; ++q) nn[q] = fe->second.nodeIds[q];
            for (size_t e = 0; ok && e < E.size(); ++e) {
                const int a = nn[static_cast<size_t>(E[e].first)], b = nn[static_cast<size_t>(E[e].second)];
                auto it = midOf.find({std::min(a, b), std::max(a, b)});
                const Node* na = flatMesh.getNode(a);
                const Node* nb = flatMesh.getNode(b);
                if (it == midOf.end() || it->second <= 0 || !na || !nb) { ok = false; break; }
                nn[8 + e] = it->second;
                if (placed.insert(it->second).second)
                    flatMesh.addNode(Node(it->second, Vector3D((na->position.x + nb->position.x) * 0.5, (na->position.y + nb->position.y) * 0.5,
                                                               (na->position.z + nb->position.z) * 0.5)));
            }
            if (!ok) {
                ++count;
                if (first == 0 || eid < first) { first = eid; firstN = all.size(); }
                continue;
            }
            flatMesh.solidAllNodes[eid] = nn;
            ++rebuilt;
        }
        if (count > 0) {
            console.error("요소 " + std::to_string(first) + " 는 2차 솔리드(절점 " + std::to_string(firstN) + " 개 · PID " +
                          std::to_string(bentMesh.elements.at(first).partId) + ")인데 펼친 메시에 중간절점 목록이 없다 — 모서리 가운데에 다시 둘 수 "
                          "있는 것은 20 절점 육면체뿐이다(면 · 몸 가운데 절점 · 2차 요소 " + std::to_string(count) + " 개) — 출력 파일을 쓰지 않았습니다");
            return 1;
        }
        if (rebuilt > 0)
            console.info("2차 솔리드 " + std::to_string(rebuilt) + " 개 — 펼친 모서리 가운데에 중간절점 " + std::to_string(placed.size()) +
                         " 개를 다시 두었다");
    }

    if (flatMesh.getNodeCount() == 0) {
        console.error("Failed to generate flat mesh: " + generator.getErrorMessage());
        return 1;
    }

    // 펼친 메시는 굽은 메시와 요소 수가 같아야 한다 — 칸마다 요소를 다시 짓다가 빠뜨린 것이 있으면 쓰지 않는다(2026-11-20 — 색인이 겹친
    // 덱에서 100 요소 가운데 53 만 rc 0 으로 썼다. 색인기가 먼저 거절하고, 이 검사는 그 뒤를 받친다)
    if (flatMesh.getElementCount() != bentMesh.getElementCount()) {
        console.error("Unfold lost elements: generated " + std::to_string(flatMesh.getElementCount()) + " of " +
                      std::to_string(bentMesh.getElementCount()) + " - refusing to write an incomplete mesh");
        return 1;
    }

    // Print dimensions
    std::cout << "\n";
    console.header("Unfolded Mesh Dimensions");
    console.keyValue("Grid size", std::to_string(generator.getDimI()) + " x " +
                                  std::to_string(generator.getDimJ()) + " x " +
                                  std::to_string(generator.getDimK()));
    console.keyValue("Flat length (I)", std::to_string(generator.getFlatLengthI()) + " (arc-length)");
    console.keyValue("Flat length (J)", std::to_string(generator.getFlatLengthJ()));
    console.keyValue("Flat length (K)", std::to_string(generator.getFlatLengthK()));
    std::cout << "\n";

    console.success("Generated " + std::to_string(flatMesh.getNodeCount()) + " nodes, " +
                   std::to_string(flatMesh.getElementCount()) + " elements");

    // Write output
    console.info("Writing output: " + outputFile);
    KFileWriter writer;
    writer.setNewline(deck_newline::detect(bentFile));   // 원본 덱의 개행을 따른다
    writer.setIdFieldWidth(reader.deckFieldWidth());     // 칸 폭도 — `I10=Y` · `LONG=Y` 덱을 맨 `*KEYWORD` 아래 8칸으로 썼다(2026-11-21)
    if (!writer.writeFile(outputFile, flatMesh)) {
        console.error("Failed to write output: " + writer.getErrorMessage());
        return 1;
    }
    if (const std::string w = foamref::check("unfold", bentFile, outputFile); !w.empty()) console.warning(w);
    console.success("Output written successfully");

    timer.stop();
    console.info("Total time: " + timer.elapsedString());

    std::cout << "\n";
    console.info("Usage hint:");
    console.println("  Use this flat mesh as reference for mapping a detailed flat mesh:");
    console.println("  KooRemapper map " + bentFile + " <detailed_flat.k> <output_bent.k>");

    return 0;
}

// prestress 가 쓸 파일 이름(헤더 주석) — 쓰기 관문과 아래 쓰기가 같은 규칙을 쓰도록 한 곳에 둔다(2026-11-07)
PrestressOutputs prestressOutputs(const std::string& outputFile, bool hasMaterial) {
    PrestressOutputs o;
    // output 이 .k 로 끝나면 아래 변형 메시 사본(<stem>.k)과 같은 파일이 된다 — 사본이 dynain 을 덮어쓰고
    // 자기 자신을 *INCLUDE 했다. 이때 dynain 은 <stem>.dynain 으로 쓴다.
    o.dynain = outputFile;
    if (o.dynain.size() >= 2 && o.dynain.substr(o.dynain.size() - 2) == ".k")
        o.dynain = o.dynain.substr(0, o.dynain.size() - 2) + ".dynain";
    // ★메시 사본 · CSV 는 **파일 이름의 확장자**만 바꾼다(2026-11-07). 예전엔 경로 전체의 마지막 `.` 을 보아 `./pre` 가 `.k`,
    //   `../pre` 가 `..k`, `a.d/pre` 가 `a.k` 를 썼다. 이름 첫 글자의 점(`.pre`)은 확장자가 아니다(std::filesystem 과 같다)
    auto swapExt = [&](const std::string& ext) {
        const size_t slash = outputFile.find_last_of("/\\");
        const size_t base = (slash == std::string::npos) ? 0 : slash + 1;
        const size_t dot = outputFile.rfind('.');
        if (dot == std::string::npos || dot <= base) return outputFile + ext;
        return outputFile.substr(0, dot) + ext;
    };
    o.mesh = swapExt(".k");
    o.csv = hasMaterial ? swapExt(".csv") : outputFile;
    return o;
}

/**
 * Calculate prestress from deformed configuration
 */
int runPrestress(const std::string& refFile, const std::string& defFile,
                 const std::string& outputFile, 
                 double E, double nu,
                 StrainType strainType,
                 bool outputCSV,
                 const ConsoleOutput& console,
                 const std::vector<KooRemapper::output_guard::Input>* chainReads,
                 const std::string& refLabel,
                 const std::string& materialDeck) {
    Timer timer;

    // Load reference mesh
    console.info("Loading reference mesh: " + refFile);
    KFileReader reader;
    Mesh refMesh;
    try {
        refMesh = reader.readFile(refFile);
    } catch (const std::exception& e) {
        console.error("Failed to load reference mesh: " + std::string(e.what()));
        return 1;
    }
    const int refDeckFw = reader.deckFieldWidth();   // dynain 은 기준 메시 덱의 폭으로(LONG 이면 LONG=Y)
    console.success("Loaded " + std::to_string(refMesh.getNodeCount()) + " nodes, " +
                   std::to_string(refMesh.getElementCount()) + " elements");
    
    // 파트의 재질 — 주 덱 · 인클루드(assemble · squeeze 와 같은 읽기). 솔리드가 있는 파트 하나라도 재질이 없거나 값이 깨졌으면 멈춘다(2026-12-23 — 예전엔 인클루드의
    //   재질을 안 읽고 그 파트에 0 응력을 썼다 · [WARN] · rc 0). 정의는 있고 우리가 응력을 세지 않는 종류(고무 · 폼 · NULL · 접착 …)의 파트는 0 으로 두고 [WARN]
    //   한 줄로 댄다 — 이 명령은 파트를 고를 수 없다. 셀 파트가 하나도 없으면 멈춘다(2026-12-24). 응력은 -1 < nu < 0.5 일 때만 센다(ElementAnalyzer)
    if (const std::string bad = ModelAssembler::givenMaterialRefusal("prestress", E, nu, chainReads ? "`prestress:` 아래" : "--E · --nu"); !bad.empty()) { console.error(bad); return 1; }
    const bool hasCmdLineMaterial = E > 0;
    bool hasKFileMaterial = (refMesh.getMaterialCount() > 0);
    std::map<int, std::string> uncounted;
    if (!hasCmdLineMaterial) {
        std::set<int> need;
        for (const auto& [eid, el] : refMesh.elements) if (el.type != ElementType::QUAD4) need.insert(el.partId);
        std::map<int, std::string> why;
        auto found = ModelAssembler::partMaterialsOf(materialDeck.empty() ? refFile : materialDeck, need, why, hasKFileMaterial, &uncounted);
        ModelAssembler::dropBadPoisson(found, why);
        for (const auto& [pid, m] : found) {
            refMesh.materials[m.id] = m;
            refMesh.parts[pid].id = pid;
            refMesh.parts[pid].materialId = m.id;
        }
        if (why.empty() && found.empty())   // 셀 파트가 하나도 없다 — 0 만 든 dynain 을 내지 않는다
            for (const auto& [pid, m] : uncounted) why[pid] = m + "에서 E · nu 를 셀 수 없다";
        if (hasKFileMaterial && !why.empty()) {
            console.error(ModelAssembler::noMaterialText("prestress", why, chainReads ? "`prestress:` 아래 E · nu(E > 0 · -1 < nu < 0.5)를 주거나"
                                                                                      : "--E · --nu(E > 0 · -1 < nu < 0.5)를 주거나"));
            return 1;
        }
        if (hasKFileMaterial && !uncounted.empty()) {
            std::map<std::string, std::string> by;   // 재질 → 그것을 쓰는 파트들
            for (const auto& [pid, m] : uncounted) by[m] += (by[m].empty() ? "PID " : ", ") + std::to_string(pid);
            std::string s;
            for (const auto& [m, who] : by) s += (s.empty() ? "" : " / ") + who + ": " + m;
            console.warning("prestress: 솔리드 파트 " + std::to_string(uncounted.size()) + " 개는 재질에서 E · nu 를 셀 수 없어 초기 응력이 0 이다 — " + s);
        }
    }

    // Report materials found in K-file (per-part)
    const auto& parts = refMesh.getParts();
    const auto& materials = refMesh.getMaterials();
    const auto value = [](double v, bool known, const char* format) {   // 못 읽은 값(E 0 · nu NaN — 리더)을 수로 찍지 않는다
        char b[48];
        snprintf(b, sizeof(b), format, v);
        return known ? std::string(b) : std::string("모름(카드에서 값을 정하지 못했다)");
    };
    const auto elastic = [&](const MaterialData& m) { return "E=" + value(m.E, m.E != 0, "%.4e") + ", nu=" + value(m.nu, !std::isnan(m.nu), "%.4f"); };

    if (!parts.empty()) {
        console.info("Part-Material mapping:");
        for (const auto& [partId, part] : parts) {
            if (uncounted.count(partId)) continue;   // 위의 한 줄이 댔다
            auto matIt = materials.find(part.materialId);
            if (matIt != materials.end()) {
                console.println("  Part " + std::to_string(partId) + " -> Material " + std::to_string(part.materialId) + ": " + elastic(matIt->second));
            } else {
                console.warning("  Part " + std::to_string(partId) + " -> Material " +
                              std::to_string(part.materialId) + ": NOT FOUND");
            }
        }
        // ⚠ **층별 강성비가 극단이면 말한다.** 운동학적 지정(절점 위치로 변형률을 박는 것)은
        //   **완전접착 보**를 강제한다 — 층간 전단으로 풀릴 여지가 없다. 그래서 강성층의 응력이
        //   **상한**으로 나온다. 현장 실측(2026-10-02, Q8 폴더블): PSA 단기 E 3.99 MPa 대 UTG
        //   77,000 = **19,000배**. 그 결과 UTG 가 5043 MPa · 변형률 -8.0% 로 나왔는데 유리 파괴
        //   변형률은 ~1% 다. 손계산도 일치했으므로 버그가 아니라 **지정의 결과**다. PSA 응력이
        //   0.01~0.25 MPa 로 거의 0 인데 축방향 변형률이 6.3% 인 것이 증거다 — 전단으로 풀려야
        //   할 것이 축방향으로 늘어나고 있었다. 그런데 **경고가 한 줄도 없었다.**
        {
            double eMin = 0.0, eMax = 0.0; bool first = true;
            for (const auto& [partId, part] : parts) {
                auto it = materials.find(part.materialId);
                if (it == materials.end() || !(it->second.E > 0.0)) continue;
                const double e = it->second.E;
                if (first) { eMin = eMax = e; first = false; }
                else { if (e < eMin) eMin = e; if (e > eMax) eMax = e; }
            }
            if (!first && eMin > 0.0) {
                const double ratio = eMax / eMin;
                if (ratio > 100.0) {
                    char buf[320];
                    snprintf(buf, sizeof(buf),
                             "층별 탄성계수 비가 %.0f배입니다 (최소 %.4g / 최대 %.4g) — 운동학적"
                             " 지정은 층간 전단을 금지하므로 **강성층의 응력은 상한**입니다.",
                             ratio, eMin, eMax);
                    console.warning(buf);
                    console.info("  → 층간 미끄러짐이 본질인 문제(폴딩 등)라면 이 응력을 그대로 쓰지"
                                 " 마세요. 경계를 고정한 채 `relax`(동적 완화)로 평형화하면 분배가"
                                 " 바로잡힙니다 — 처방변위로 다시 성형할 필요는 없습니다.");
                }
            }
        }
    } else if (refMesh.getMaterialCount() > 0) {
        // No parts but have materials (unusual case)
        console.info("Found " + std::to_string(refMesh.getMaterialCount()) + " material(s) in K-file:");
        for (const auto& [matId, mat] : materials) {
            console.println("  Material " + std::to_string(matId) + ": " + elastic(mat));
        }
    }

    // Load deformed mesh
    console.info("Loading deformed mesh: " + defFile);
    Mesh defMesh;
    try {
        defMesh = reader.readFile(defFile);
    } catch (const std::exception& e) {
        console.error("Failed to load deformed mesh: " + std::string(e.what()));
        return 1;
    }
    console.success("Loaded " + std::to_string(defMesh.getNodeCount()) + " nodes, " +
                   std::to_string(defMesh.getElementCount()) + " elements");
    for (const auto& [name, m] : {std::make_pair(refFile, &refMesh), std::make_pair(defFile, &defMesh)})
        if (const std::string w = KooRemapper::midorder::tet10OrderWarning(*m); !w.empty()) console.warning(name + " — " + w);
    if (!chainReads)   // map 의 고리면 map 이 두 덱을 이미 말했다
        for (const std::string& f : {refFile, defFile})
            if (const std::string w = KooRemapper::include_closure::unreadMeshWarning(f); !w.empty()) console.warning(w);

    // Validate mesh pair
    std::string validationError;
    if (!ElementAnalyzer::validateMeshPair(refMesh, defMesh, validationError)) {
        console.error("Mesh pair validation failed: " + validationError);
        return 1;
    }

    // Setup analyzer
    console.info("Analyzing strain/stress...");
    ElementAnalyzer analyzer;
    analyzer.setStrainType(strainType);
    analyzer.setUsePartMaterials(true);  // Enable per-part material lookup

    // Check if we have materials from command line or K-file
    bool hasMaterial = hasCmdLineMaterial || hasKFileMaterial;

    // ★쓰기 관문(2026-11-07 · 헤더 주석) — 계산 · 쓰기 전에. dynain 은 변형 메시를 다시 읽기 **전에** 쓰므로 예전엔
    //   `prestress ref def.key def.key` 가 변형 메시를 덮고 그것을 다시 읽었다. 쓰는 이름은 아래 쓰기와 같은 `prestressOutputs`
    const PrestressOutputs names = prestressOutputs(outputFile, hasMaterial);
    {
        auto reads = KooRemapper::output_guard::modelInputs(refFile, "기준 메시");
        if (chainReads) {
            reads.push_back({defFile, "map 의 산출(변형 메시)"});
            reads.insert(reads.end(), chainReads->begin(), chainReads->end());
        } else {
            for (auto& r : KooRemapper::output_guard::modelInputs(defFile, "변형 메시")) reads.push_back(std::move(r));
        }
        std::vector<std::string> writes;
        if (hasMaterial) {
            writes.push_back(names.dynain);
            if (!(chainReads && KooRemapper::include_closure::sameFile(names.mesh, defFile))) writes.push_back(names.mesh);
        }
        if (outputCSV || !hasMaterial) writes.push_back(names.csv);
        if (KooRemapper::output_guard::refuse("prestress", writes, reads, console)) return 1;
    }
    
    if (hasCmdLineMaterial) {
        // Command line material overrides K-file materials completely
        MaterialModel material = MaterialModel::isotropicElastic(E, nu);
        analyzer.setMaterial(material);
        analyzer.setUsePartMaterials(false);  // Disable per-part lookup
        console.info("Using command-line material: E=" + std::to_string(E) + ", nu=" + std::to_string(nu));
        if (hasKFileMaterial) {
            console.info("(K-file materials are overridden)");
        }
    } else if (hasKFileMaterial) {
        analyzer.setUsePartMaterials(true);  // Enable per-part lookup
        console.info("Using materials from K-file (per-part)");
    } else {
        console.info("No material specified, computing strain only");
    }

    // Run analysis with progress
    MeshAnalysisResult results = analyzer.analyzeMesh(refMesh, defMesh, 
        [&console](int percent) {
            console.progressBar(percent);
        });
    console.clearLine();
    console.success("Analysis completed");

    // Print statistics
    std::cout << "\n";
    console.header("Analysis Results");
    console.keyValue("Valid elements", std::to_string(results.validElements));
    if (results.invalidElements > 0) {
        console.warning("Invalid elements: " + std::to_string(results.invalidElements));
        if (const auto* er = results.invalidToReport()) console.info("  → 응력 · 변형률이 없는 첫 요소 " + std::to_string(er->elementId) + ": " + er->errorMessage);
    }

    // ⚠ **유효 요소가 0이면 여기서 끊는다.** 예전엔 rc=0 으로 끝나며 요약을 찍고 **빈
    // `*INITIAL_STRESS_SOLID` 블록**을 쓰고, 동반 `.k` 가 그것을 `*INCLUDE` 했다 — 셸 전용 덱
    // (`*ELEMENT_SHELL` 만)에 돌렸을 때 실제로 그렇게 나왔다(2026-10-02 검증 중 발견).
    // `prestress` 는 솔리드 네이티브다(`*INITIAL_STRESS_SOLID`). 셸은 `ElementAnalyzer` 가
    // 전부 무효 처리하므로, 그 덱은 애초에 이 op 의 대상이 아니다.
    // 성공처럼 생긴 실패를 내보내지 않는다.
    if (results.validElements == 0) {
        const auto* er = results.invalidToReport();
        if (er && er->errorMessage.find("det F") != std::string::npos) {   // 솔리드인데 뒤집혔다 — 「솔리드 전용」 은 까닭이 아니다
            console.error("초기응력을 계산할 수 있는 요소가 하나도 없습니다(유효 0 / 무효 " + std::to_string(results.invalidElements) +
                          ") — 요소 " + std::to_string(er->elementId) + ": " + er->errorMessage);
            console.info("  → 두 메시를 `info` 로 보아 음수 부피(Negative Jacobian)가 있는 쪽을 바로 만든 뒤 다시 돌리세요.");
            return 1;
        }
        for (const auto& [eid, e] : refMesh.elements) {   // 솔리드인데 2차다 — 「솔리드 전용」 은 까닭이 아니다(2026-12-26)
            if (e.type != ElementType::TET10) continue;
            console.error("초기응력을 계산할 수 있는 요소가 하나도 없습니다(유효 0 / 무효 " + std::to_string(results.invalidElements) +
                          ") — 요소 " + std::to_string(eid) + ": 10 절점 사면체는 셈하지 않습니다(8 절점 육면체 · 6 절점 쐐기 · 4 절점 사면체만).");
            console.info("  → 두 메시를 `elform`(target_elform: 10)으로 4 절점 사면체로 내린 뒤 다시 돌리세요 — 요소 번호는 그대로입니다.");
            return 1;
        }
        console.error("초기응력을 계산할 수 있는 요소가 하나도 없습니다(유효 0 / 무효 " +
                      std::to_string(results.invalidElements) + ") — `prestress` 는 솔리드 전용"
                      "입니다(*INITIAL_STRESS_SOLID). 셸만 있는 덱은 대상이 아닙니다.");
        console.info("  → 솔리드 덱을 주거나, 셸 적층이라면 restack 으로 솔리드 층을 만든 뒤 쓰세요.");
        return 1;
    }
    
    console.keyValue("Strain type", 
        strainType == StrainType::ENGINEERING ? "Engineering" : "Green-Lagrange");
    console.keyValue("Min von Mises strain", std::to_string(results.minVonMisesStrain));
    console.keyValue("Max von Mises strain", std::to_string(results.maxVonMisesStrain));
    console.keyValue("Avg von Mises strain", std::to_string(results.avgVonMisesStrain));

    if (hasMaterial) {
        std::cout << "\n";
        std::ostringstream ossMin, ossMax, ossAvg;
        ossMin << std::scientific << std::setprecision(6) << results.minVonMisesStress;
        ossMax << std::scientific << std::setprecision(6) << results.maxVonMisesStress;
        ossAvg << std::scientific << std::setprecision(6) << results.avgVonMisesStress;
        console.keyValue("Min von Mises stress", ossMin.str());
        console.keyValue("Max von Mises stress", ossMax.str());
        console.keyValue("Avg von Mises stress", ossAvg.str());
    }
    std::cout << "\n";

    // Write output
    DynainWriter writer;
    writer.setLargeDeformation(strainType == StrainType::GREEN_LAGRANGE);
    writer.setFieldWidth(refDeckFw);

    if (hasMaterial) {
        // 이름 규칙은 `prestressOutputs` 하나다(쓰기 관문이 같은 이름으로 견줬다)
        const std::string& dynainFile = names.dynain;
        console.info("Writing dynain file: " + dynainFile);
        if (!writer.writeFile(dynainFile, results, strainType, refLabel.empty() ? refFile : refLabel, defFile)) {
            console.error("Failed to write dynain: " + writer.getErrorMessage());
            return 1;
        }
        console.success("Dynain file written successfully");
        {   // 변형 메시가 이미 가진 초기 응력과 겹친 요소를 말한다(덱은 그대로 · 2026-12-23)
            std::set<int> solids;
            for (const auto& er : results.elementResults) if (er.isValid) solids.insert(er.elementId);
            const std::string w = KooRemapper::initial_stress::doubledInDeck(defFile, solids,
                "한 벌로 쓰려면 변형 메시의 옛 카드를 strip 으로 지우고(keywords: [\"*INITIAL_STRESS_SOLID\"] · 인클루드에 있으면 flatten_includes: true) 다시 돌린다 — "
                "prestress 는 ref 에서 def 까지의 변형만 셈하므로, 앞 단계의 변형까지 담으려면 그 앞의 메시를 ref 로 준다");
            if (!w.empty()) console.warning(w);
        }

        // Create a copy of deformed mesh with *INCLUDE for dynain
        // The dynain contains stress-only data, meant to be used with deformed mesh
        const std::string& meshOutputFile = names.mesh;

        // Get just the dynain filename (not full path) for *INCLUDE
        std::string dynainFilename = dynainFile;
        size_t slashPos = dynainFilename.find_last_of("/\\");
        if (slashPos != std::string::npos) {
            dynainFilename = dynainFilename.substr(slashPos + 1);
        }

        // Read the deformed mesh entirely INTO MEMORY first, then write the
        // augmented copy. Buffering up front (rather than streaming src->dst)
        // makes the operation safe even when meshOutputFile and defFile refer
        // to the same file -- a real hazard when the user picks `output:` and
        // `prestress.output:` with matching prefixes (e.g. foo.k + foo.dynain
        // both auto-derive foo.k). Streaming src->dst in that case truncates
        // the source on dst-open and produces a .k with only *INCLUDE/*END
        // (no mesh content), the exact symptom users hit.
        std::vector<std::string> defLines;
        {
            std::ifstream srcFile(defFile, std::ios::binary);
            if (!srcFile.is_open()) {
                console.error("Failed to read deformed mesh for copy");
                return 1;
            }
            KooRemapper::yamlSkipBOM(srcFile);   // 맨 앞 BOM 은 건너뛴다(주 덱 리더와 같다) — 산출에 싣지 않는다
            std::string line;
            defLines.reserve(1024);
            while (std::getline(srcFile, line)) defLines.push_back(std::move(line));
        }
        if (defLines.empty()) {
            console.error("Deformed mesh file is empty: " + defFile);
            return 1;
        }

        // ⚠ 위 루프가 CR 을 **떼지 않아** 원본 줄은 `...\r` + `"\n"` 으로 CRLF 가 되는데,
        // 아래에서 새로 넣는 `*INCLUDE` 두 줄만 LF 가 됐다 — **한 파일 안에서 개행이 갈렸다**.
        // DeckWriter 는 홀로 선 `\n` 앞에만 CR 을 넣으므로 양쪽이 같은 개행으로 맞는다.
        KooRemapper::DeckWriter dst_w(meshOutputFile, deck_newline::detect(defFile));
        if (!dst_w.ok()) {
            console.error("Failed to create mesh output file: " + meshOutputFile);
            return 1;
        }
        std::ostream& dstFile = dst_w.stream();

        // ★변형 메시에 `*KEYWORD` 가 없으면 넣는다. 이 동반 `.k` 는 사용자가 LS-DYNA 에
        //   **그대로 던지는 덱**이다(dynain 을 *INCLUDE 한다) — 첫 카드가 아니면 옛
        //   structured 입력으로 읽힌다(Vol_I 18086-18087). 있으면 앞세우지 않는다:
        //   `deckFieldWidth` 가 첫 `*KEYWORD` 에서 멈추므로 i10 덱이 8칸으로 읽힌다.
        if (!KooRemapper::hasKeywordCard(defLines)) dstFile << "*KEYWORD\n";

        // Copy original content, inserting *INCLUDE before the first *END — 한 번만(LS-DYNA 는 첫 *END 에서 멈춘다). 예전엔 *END 마다
        // 넣어, 첫 *END 뒤를 그대로 두는 메시 쓰기(KFileWriter · 854b383) 뒤로는 *END 가 둘인 덱에 *INCLUDE 가 두 벌 나갔다
        const size_t endAt = deckscan::firstEndLine(defLines);
        const bool endFound = endAt < defLines.size();
        for (size_t i = 0; i < defLines.size(); ++i) {
            if (i == endAt) {
                dstFile << "*INCLUDE\n";
                dstFile << dynainFilename << "\n";
            }
            dstFile << defLines[i] << "\n";
        }

        if (!endFound) {
            dstFile << "*INCLUDE\n";
            dstFile << dynainFilename << "\n";
            dstFile << "*END\n";
        }

        dst_w.close();

        console.success("Deformed mesh with prestress: " + meshOutputFile);
    }

    // Write CSV if requested or if no material
    if (outputCSV || !hasMaterial) {
        const std::string& csvFile = names.csv;

        console.info("Writing CSV file: " + csvFile);
        if (!writer.writeStrainCSV(csvFile, results)) {
            console.error("Failed to write CSV: " + writer.getErrorMessage());
            return 1;
        }
        console.success("CSV file written successfully");
    }

    timer.stop();
    console.info("Total time: " + timer.elapsedString());

    return 0;
}

/**
 * Display mesh info
 */
int runInfo(const std::string& meshFile, const ConsoleOutput& console, bool strict) {
    // `--strict` 가 rc 를 올릴 사유들. 무엇을 넣고 무엇을 뺐는지는 **실측으로** 정했다
    // (추적 덱 489장 전수, 2026-09-26).
    //   넣은 것 — 미정의 참조 39장(단정 등급만) · 망가진 카드 0장 · 없는 노드를 가리키는 요소 1장.
    //             셋 다 LS-DYNA 가 **키워드 단계에서** 죽는 부류다.
    //   뺀 것   — `Mesh has no nodes` 86장: 자재만 있는 덱·IGA 덱에서 **정상**이다. 결함이 아니다.
    //             음수 자코비안 111장: 품질 경고이고 키워드 단계에서 죽지 않는다. 관문에 넣으면
    //             정상 픽스처 111장이 막힌다 — 오탐 한 번에 아무도 이 관문을 안 쓴다.
    std::vector<std::string> strictFails;
    bool strictUnreadIncludes = false;
    console.info("Loading mesh: " + meshFile);

    KFileReader reader;
    Mesh mesh;
    // ★인클루드 닫힘까지 읽는다(2026-10-16) — 예전에는 주 덱만 읽어 마스터 덱의 절점·요소·파트가 0 으로 나왔다
    //   (실사용: 마스터가 737바이트에 INCLUDE 7 · PART 0 · NODE 0). 인클루드가 없으면 예전과 같다.
    std::string closureNote;
    bool closureComplete = true;
    try {
        mesh = reader.readFileWithIncludes(meshFile, &closureNote, &closureComplete);
    } catch (const std::exception& e) {
        console.error("Failed to load mesh: " + std::string(e.what()));
        return 1;
    }
    if (!closureNote.empty()) console.info(closureNote);

    console.header("Mesh Information: " + Platform::getFilename(meshFile));

    console.keyValue("Name", mesh.getName());
    console.keyValue("Nodes", std::to_string(mesh.getNodeCount()));
    console.keyValue("Elements", std::to_string(mesh.getElementCount()));
    // 파트 수 — 요소가 쓰는 PID 의 수(modelmeta 의 parts 와 같은 기준 · 2026-12-26). 예전엔 리더가 읽은 맨 *PART 카드의 수라 *PART_COMPOSITE · *PART_INERTIA 를
    //   빼고 요소 없는 파트를 넣었다. 카드만 있는 파트는 아래(참조 무결성 뒤)에서 따로 말한다
    std::set<int> usedParts;
    for (const auto& [eid, e] : mesh.getElements()) { (void)eid; usedParts.insert(e.partId); }
    console.keyValue("Parts", std::to_string(usedParts.size()));

    // Bounding box
    auto [minBound, maxBound] = mesh.getBoundingBox();
    console.keyValue("Min bound", minBound.toString());
    console.keyValue("Max bound", maxBound.toString());

    Vector3D size = maxBound - minBound;
    console.keyValue("Size", size.toString());

    // ★위 세 줄이 **어느 기준**인지 말한다.
    //
    // 왜 (현장 보고 2026-10-10). "기기 두께가 14.55mm 인데 bbox 가 67.50mm" 로 낙하판이 기기에서
    // 53mm 밖에 생겨 **충돌이 아예 없던** 사고가 있었다. 그 67.50 은 **이 도구가 낸 값이 아니다** —
    // `Mesh::calculateBoundingBox()` 는 고아 절점을 이미 뺀다(그래야 `map`·`shellmap` 의 파라메트릭
    // 비율이 안 틀어진다). 하류가 `*NODE` 에서 직접 뽑은 값이었다.
    // 즉 이 도구는 함정을 피하는데 **그 사실을 말하지 않아서** 자기 bbox 를 계산하는 하류가
    // 그대로 빠졌다. 그래서 기준을 적고, 다르면 **차이를 보인다.**
    //
    // ⚠ 위 세 라벨(`Min bound`·`Max bound`·`Size`)은 **바꾸지 않는다** —
    //   `platform/backend/app/runner/kfile_inspect.py:22-24` 와
    //   `tools/regress/test_packed_node.py:51` 이 정규식으로 파싱한다. 추가만 한다.
    //
    // ★2차 솔리드 — 리더가 절점 칸을 다 읽고 코너를 제자리에 놓는다(2026-10-17). 고아 수는 중간절점까지 세어 **정확**하고
    //   야코비안은 코너로 잰다. 2026-10-16 까지는 앞 8칸만 담아 TET10 의 n9·n10 을 고아로 셌고(예제
    //   `examples/tet10/tet10_result.k` — 고아 0 인데 4), 중간절점이 코너 자리로 들어온 육면체의 야코비안을 쟀다(「음수 2」).
    //   기하를 믿을 수 없는 파트(코너 차례를 모르는 ELFORM 25-28 · 칸이 모자란 카드)만 따로 말한다.
    const auto bad2nd = KooRemapper::figure::secondOrderSolidPids(mesh);
    const bool incomplete2nd = !mesh.getPartIncompleteSolids().empty();
    if (!bad2nd.empty())
        console.warning(KooRemapper::figure::secondOrderSolidWhy(bad2nd, mesh) +
                        " — 그 파트는 야코비안을 재지 않는다" +
                        (incomplete2nd ? std::string(" · 고아 수는 상한이다(모자란 칸의 절점을 고아로 센다)") : std::string()));
    {
        const auto corner2nd = KooRemapper::figure::secondOrderCornerPids(mesh);
        if (!corner2nd.empty())
            console.info(KooRemapper::figure::secondOrderCornerNote(corner2nd) +
                         " — 야코비안도 코너로 잰다 · 고아 수는 중간절점까지 센다");
    }
    if (const std::string w = KooRemapper::midorder::tet10OrderWarning(mesh); !w.empty()) console.warning(w);   // rc · --strict 는 그대로다
    {
        const auto br = mesh.bboxReport();
        console.keyValue("bbox basis", br.hasElements
            ? "요소가 쓰는 절점만 (고아 제외) — 낙하판·접촉면은 이 기준을 쓰라"
            : "요소가 없어 *NODE 전체 (고아를 가릴 수 없다)");

        // 고아가 없으면 더 적지 않는다 — 정상 덱 출력에 네 줄을 더하면 정작 비정상 신호가 묻힌다.
        if (br.orphanNodes > 0) {
            const Vector3D allSize = br.allMax - br.allMin;
            console.keyValue("All-node min", br.allMin.toString());
            console.keyValue("All-node max", br.allMax.toString());
            console.keyValue("All-node size", allSize.toString());
            char ob[96];
            const double pct = mesh.getNodeCount()
                ? 100.0 * (double)br.orphanNodes / (double)mesh.getNodeCount() : 0.0;
            std::snprintf(ob, sizeof(ob), "%zu  (%.2f %%)", br.orphanNodes, pct);
            // 잘라 읽기는 참조를 줄이기만 하므로 센 값은 **상한**이다(0 이면 0 이 참이다).
            console.keyValue("Orphan nodes", std::string(ob) + (!incomplete2nd ? "" :
                             "  ⚠ 상한 — 칸이 모자란 2차 카드의 절점을 고아로 센다"));

            // 문턱은 **최대 요소 범위의 1%** 다 — 축척에 상대적이고, 범위가 0 인 평면 메시에서
            // 0 으로 나누지 않는다.
            const Vector3D used = br.usedMax - br.usedMin;
            const double scale = std::max({used.x, used.y, used.z});
            const double d[3] = {allSize.x - used.x, allSize.y - used.y, allSize.z - used.z};
            const char* ax[3] = {"x", "y", "z"};
            std::string worst;
            double worstD = 0;
            for (int i = 0; i < 3; ++i) if (d[i] > worstD) { worstD = d[i]; worst = ax[i]; }
            if (worstD > 0.01 * std::max(scale, 1e-12)) {
                char wb[256];
                std::snprintf(wb, sizeof(wb),
                    "두 bbox 가 %s 로 %.4g 다르다 — 고아 절점이 %s 를 %.4g 에서 %.4g 로 부풀린다. "
                    "bbox 로 낙하판·접촉면을 놓는 도구는 **요소 사용 절점 기준**을 쓰라"
                    "(`Min bound`/`Max bound` 가 그 값이다).",
                    worst.c_str(), worstD, worst.c_str(),
                    worst == "x" ? used.x : worst == "y" ? used.y : used.z,
                    worst == "x" ? allSize.x : worst == "y" ? allSize.y : allSize.z);
                console.warning(wb);
            }
        }
    }

    // 참조 무결성 — **정의돼 있나** 를 본다(기존 스캐너는 '이번 op 이 지웠나' 만 보는 델타 검사다).
    // 미정의 세트를 가리키는 덱은 LS-DYNA 가 Error 10144 로 키워드 단계에서 즉사한다.
    // rc 는 건드리지 않는다 — 상위 파이프라인(플랫폼 워커·pyKooCAE 체인)이 info 의 rc=0 을 기대한다.
    {
        std::vector<std::string> rawLines;
        std::ifstream rf(meshFile);
        if (rf.is_open()) {
            std::string ln;
            while (std::getline(rf, ln)) {
                if (!ln.empty() && ln.back() == '\r') ln.pop_back();
                rawLines.push_back(ln);
            }
        }
        // 첫 `*END` 뒤는 LS-DYNA 가 읽지 않는다(Vol_I 179654) — 어느 축도 보지 않는다(2026-12-23 — 예전엔 그 뒤 카드의 참조 · 겹침으로 멈추고, 그
        //   뒤에서만 정의한 것을 정의로 쳤다). 닫힘은 인클루드 파일도 이 규칙으로 읽는다
        rawLines.resize(std::min(rawLines.size(), KooRemapper::deckscan::firstEndLine(rawLines) + 1));
        // ★인클루드 닫힘을 읽는다 — 주 덱을 **실제로** 판정하려고(2026-10-15).
        //   예전에는 `*INCLUDE` 가 하나라도 있으면 「단정 불가」로 끝냈다. 그래서 `--strict` 가 인클루드
        //   조각은 막으면서 **주 덱은 한 장도 안 봤다**(실사용 study 덱 1,683장 실측 — 인클루드를 가진
        //   83장 전부가 「단정 불가」였다). 닫힘을 다 읽었으면 정의를 모두 모아 **단정한다.** 못 읽은
        //   것이 있으면 **그것만** 이름으로 말하고 예전처럼 단정하지 않는다.
        //   ⚠ 인클루드가 없으면 아래는 예전 그대로다(출력 바이트 동일 — 합친 줄을 만들지 않는다).
        auto inclClosure = include_closure::readScan(meshFile, rawLines);   // 폭이 다른 인클루드도 주 덱과 한 줄로 이어 읽는다
        const bool deckHasIncludes = inclClosure.cards > 0 || !inclClosure.notFollowed.empty();
        // 합친 줄 — 주 덱 다음에 인클루드 파일을 **읽는 차례**로 붙인다(같은 종류 ID 가 파일을 건너
        // 겹치는 것도 LS-DYNA 는 거절하므로 한 덩어리로 봐야 잡힌다). 줄 번호를 되돌리려고 구간을 적는다.
        struct InclSeg { size_t start; std::string file; };
        std::vector<InclSeg> inclSegs;
        std::vector<std::string> combined;
        if (!inclClosure.files.empty()) {
            combined = rawLines;
            for (auto& f : inclClosure.files) {
                // 보이는 이름은 주 덱 폴더에 대한 상대경로 — 하위 폴더를 잃지 않으려고(이름만 쓰면 잃는다).
                const std::string mdir = KooRemapper::deckscan::dirOf(meshFile) + "/";
                const std::string shown = f.path.compare(0, mdir.size(), mdir) == 0
                                          ? f.path.substr(mdir.size()) : f.path;
                inclSegs.push_back({combined.size(), shown});
                combined.insert(combined.end(), std::make_move_iterator(f.lines.begin()),
                                std::make_move_iterator(f.lines.end()));
            }
        }
        const std::vector<std::string>& refLines = inclSegs.empty() ? rawLines : combined;
        // 합친 줄의 1-기반 번호 → (그 파일 안의 줄, 파일 이름). 주 덱이면 파일 이름이 빈다.
        auto inclWhere = [&](int line1) -> std::pair<int, std::string> {
            for (size_t k = inclSegs.size(); k-- > 0;)
                if (static_cast<size_t>(line1) > inclSegs[k].start)
                    return {line1 - static_cast<int>(inclSegs[k].start), inclSegs[k].file};
            return {line1, ""};
        };
        // 케이스(*CASE)마다 읽히는 카드 — 인클루드는 주 덱 뒤에 붙였으니 그 파일을 끌어온 카드의 자리로 되돌려 본다(2026-12-26)
        std::vector<IncludedLines> included;
        std::map<std::string, size_t> startOf = {{meshFile, 0}};
        for (size_t k = 0; k < inclSegs.size(); ++k) {
            const auto& f = inclClosure.files[k];
            included.push_back({inclSegs[k].start, k + 1 < inclSegs.size() ? inclSegs[k + 1].start : combined.size(), startOf[f.from] + f.fromLine - 1});
            startOf[f.path] = inclSegs[k].start;
        }
        const CaseScope scope(refLines, included);
        auto ref = checkSetReferences(refLines, &scope);
        // 요소→파트 · 파트→섹션·재질 도 함께 본다(P1-6). 카드 경계 판정이 있는 자리에
        // 구현이 있어 거기서 부른다 — 베끼면 판정이 둘이 되고 갈린다.
        {
            const auto ep = checkElementPartReferences(refLines, inclClosure.solved);
            ref.dangling.insert(ref.dangling.end(), ep.dangling.begin(), ep.dangling.end());
            ref.suspect.insert(ref.suspect.end(), ep.suspect.begin(), ep.suspect.end());   // 없는 TMID(단정하지 않는다 · L-15)
            ref.damaged.insert(ref.damaged.end(), ep.damaged.begin(), ep.damaged.end());   // 셸 _DOF 의 Card 5 빠짐(2026-12-04 · F5)
            ref.notChecked += ep.notChecked;
            // 접촉의 파트 면이 덱에 없는 파트를 가리킨다(2026-12-25 — 예전엔 세트 면만 보고 「미정의 참조 0건」 이라 했다). 솔버가 멈추는지
            //   재지 못해 단정하지 않는다(의심 — rc · --strict 와 무관)
            if (!ep.definedParts.empty())
                for (const auto& f : ref.partFaces)
                    if (!ep.definedParts.count(f.id))
                        ref.suspect.push_back({f.line, f.keyword, f.what + " 면이 가리키는 파트 " + std::to_string(f.id) + " 의 *PART 를 덱에서 못 찾았습니다 — " +
                            (inclClosure.complete() ? "그 면이 비어 접촉이 걸리지 않습니다" : "읽지 못한 *INCLUDE 안에도 없으면 그 면이 비어 접촉이 걸리지 않습니다")});
            if (ep.hasUnreadIncludes) ref.hasUnreadIncludes = true;
            if (ref.includeNames.empty()) ref.includeNames = ep.includeNames;
        }
        // ★절점 · 요소 번호를 두 번 정의했나(2026-11-08 · 사용자 결정) — 같은 종류 안의 겹침은 SECID · MID 겹침처럼 망가진 카드다
        //   (LS-DYNA 가 키워드 단계에서 멈춘다 · --strict). 리더는 뒤 정의로 덮어 앞 정의를 말없이 잃으므로 위 Nodes · Elements 는
        //   겹침을 뺀 수다 — 예전엔 그 사실도 겹침도 말하지 않았다(상자 198 절점이 battery 덱의 절점과 다 겹친 덱이 「망가진 카드 2건」
        //   (SECID · MID)뿐이었다). 판정은 요소 카드 경계 정본 곁(`checkNodeElementDuplicates` · ModelAssembler.cpp)에 있다
        const auto idDup = checkNodeElementDuplicates(refLines, &scope);
        ref.damaged.insert(ref.damaged.end(), idDup.damaged.begin(), idDup.damaged.end());
        ref.notChecked += idDup.notChecked;
        // 세트·경계조건·이력이 가리키는 **절점**이 정의돼 있나(2026-10-16). 요소→절점은 검증기가 보지만 이쪽은
        // 아무도 안 봤다 — meshfix 가 다시 짠 파트의 옛 절점을 `*SET_NODE_LIST`·`*BOUNDARY_SPC_NODE`·
        // `*DATABASE_HISTORY_NODE` 가 그대로 가리킨 덱이 「참조 무결성 OK」 · rc 0 으로 지나갔다(실측). LS-DYNA 는
        // 세트가 없는 절점을 가리키면 키워드 단계에서 멈춘다(현장 실측 Error 10233). 칸 자리는 `parser/NodeRefs` 하나다.
        // ⚠ 맨 `*NODE` 가 하나도 없는 덱은 경계조건만 든 **조각**이다 — 그 덱의 절점 참조는 단정하지 않는다.
        // 한 줄에 없는 절점이 여럿이어도 **한 건**으로 센다(「카드 N건」이 부풀지 않게) — 첫 번호와 개수를 적는다.
        bool nodeRefsChecked = false;
        std::vector<int> defNodes;
        {
            bool anyNode = false;
            defNodes = noderefs::defined(refLines, deckFieldWidth(rawLines), &anyNode);
            const auto byValue = noderefs::defined(inclClosure.solved, deckFieldWidth(rawLines));   // 번호를 `&변수` · `<식>` 으로 적은 *NODE
            defNodes.insert(defNodes.end(), byValue.begin(), byValue.end());
            deckscan::sortUnique(defNodes);
            if (anyNode) {
                nodeRefsChecked = true;
                const auto nr = noderefs::find(refLines, deckFieldWidth(rawLines), [&defNodes](int v) {
                    return !std::binary_search(defNodes.begin(), defNodes.end(), v);
                });
                for (size_t k = 0; k < nr.refs.size();) {
                    size_t e = k;
                    while (e < nr.refs.size() && nr.refs[e].line == nr.refs[k].line) ++e;
                    const size_t n = e - k;
                    ref.dangling.push_back({(int)nr.refs[k].line + 1, noderefs::keywordOf(refLines, nr.refs[k]),
                                            n > 1 ? "절점 " + std::to_string(n) + "개 — 첫째" : std::string("절점"),
                                            nr.refs[k].value});
                    k = e;
                }
                ref.notChecked += nr.notChecked;
            }
        }
        // ★요소 번호 참조(2026-12-12 · δ8b · 사용자 결정 K5-i (나)) — 번호 참조 정본(`parser/IdRefs`)의 요소 칸(세트 멤버 · 이력 · 초기응력 ·
        //   요소 죽임)이 그 족에 정의가 없는 요소를 가리키면 미정의 참조다. 예전엔 요소 번호를 아무도 보지 않아 `*SET_SOLID` 가 없는 요소
        //   9999 를 가리킨 덱이 「참조 무결성 OK」 · rc 0 이었다(meshfix · refine 이 지운 요소를 가리키는 카드를 싣던 덱도 못 잡았다). 정의는
        //   족마다 모으고 다 못 읽은 족의 칸은 단정하지 않는다 · 요소 정의가 하나도 없는 조각은 보지 않는다(`checkElementReferences`)
        bool elemRefsChecked = false;
        {
            const auto er = checkElementReferences(refLines);
            elemRefsChecked = er.checked;
            ref.dangling.insert(ref.dangling.end(), er.dangling.begin(), er.dangling.end());
            ref.notChecked += er.notChecked;
        }
        // 좌표계 · 벡터 · 스프링 방향(2026-12-28 — 예전엔 이 번호들을 보지 않아 정의가 없어도 「미정의 참조 0건」 이라 했다). 솔버가 멈추는지 재지
        //   못해 단정하지 않는다(의심 — rc · --strict 와 무관). 절점이 없는 조각은 정의가 다른 덱에 있을 수 있어 보지 않는다
        if (nodeRefsChecked) {
            const int fw = deckFieldWidth(rawLines);
            std::vector<std::string> params;
            mergemat::parameterBlocks(refLines, fw, params);
            axisrefs::Scan axes(fw, [&](const std::vector<std::string>& l) { return mergemat::withParameterValues(l, params); });
            // *PART_INERTIA 의 NODEID(질량 중심을 잡는 절점 · Vol_I 37-4 · 37-7)도 같은 줄에서 모은다(2026-12-28 — 예전엔 보지 않았다)
            std::vector<std::string> inertia{fw >= 20 ? "*KEYWORD LONG=Y" : fw == 10 ? "*KEYWORD I10=Y" : "*KEYWORD"};
            std::vector<size_t> inertiaAt{0};
            bool inInertia = false;
            bool ended = false;   // *END 뒤는 그 파일의 끝까지 읽히지 않는다
            size_t seg = 0;
            for (size_t i = 0; i < refLines.size(); ++i) {
                if (seg < inclSegs.size() && inclSegs[seg].start == i) { ended = false; ++seg; }
                if (deckscan::isKeywordLine(refLines[i]) && deckscan::kwBare(deckscan::keywordToken(refLines[i])) == "*END") ended = true;
                axes.add(ended ? std::string("$") : refLines[i]);
                if (deckscan::isKeywordLine(refLines[i])) {
                    const std::string kw = deckscan::kwBare(deckscan::keywordToken(refLines[i]));
                    inInertia = kw.rfind("*PART", 0) == 0 && kw.find("_INERTIA") != std::string::npos;
                }
                if (inInertia && !ended) { inertia.push_back(refLines[i]); inertiaAt.push_back(i); }
            }
            axes.finish();
            for (const auto& r : axes.undefined())
                if (r.kind != 'b' && r.kind != 'w')   // 상자 · 점용접 연결은 extract-parts 만 본다
                    ref.suspect.push_back({(int)r.line + 1, r.kw, std::string("가리키는 ") + axisrefs::label(r.kind) + " " + std::to_string(r.id) + " 의 *DEFINE 을 덱에서 못 찾았습니다 — " +
                        (inclClosure.complete() ? "" : "읽지 못한 *INCLUDE 안에도 없으면 ") + "그 방향이 정해지지 않습니다"});
            if (inertia.size() > 1)
                for (const auto& r : noderefs::findLoose(mergemat::withParameterValues(inertia, params), fw, [&](int v) {
                         return !std::binary_search(defNodes.begin(), defNodes.end(), v); }).refs)
                    ref.suspect.push_back({(int)inertiaAt[r.line] + 1, noderefs::keywordOf(inertia, r), "NODEID 가 가리키는 절점 " + std::to_string(r.value) +
                        " 의 *NODE 를 덱에서 못 찾았습니다 — " + (inclClosure.complete() ? "" : "읽지 못한 *INCLUDE 안에도 없으면 ") + "질량 중심의 자리가 정해지지 않습니다"});
        }
        // 옛 merge 가 쓴 열팽창 카드(2026-12-23 전) — LS-DYNA 는 첫 칸을 PID 로, MULT 1.0 을 계수로 읽는다. 표기로만 알아보니 단정하지 않는다
        for (const auto& e : mergemat::expansions(refLines, deckFieldWidth(rawLines)))
            if (e.old)
                ref.suspect.push_back({(int)e.first + 1, "*MAT_ADD_THERMAL_EXPANSION",
                    "2026-12-23 전의 merge 가 쓴 꼴입니다(첫 칸에 MID · LCID 0 · MULT 1.0, 계수는 다음 줄) — LS-DYNA 는 첫 칸을 PID 로, MULT 1.0 을 "
                    "계수로 읽습니다. 첫 칸에 PID 를, MULT 에 계수를 적고 둘째 줄을 지우세요"});
        if (deckHasIncludes) {
            // 검사기는 합친 줄 안의 `*INCLUDE` 카드를 보고 「못 읽었다」고 한다 — 우리는 **읽었다.**
            // 단정 여부는 닫힘이 정한다. 못 본 것만 이름으로 남긴다.
            ref.hasUnreadIncludes = !inclClosure.complete();
            ref.includeNames.clear();
            for (const auto& u : inclClosure.unresolved) ref.includeNames.push_back(u.name + "(" + u.why + ")");
            for (const auto& n : inclClosure.notFollowed)
                ref.includeNames.push_back(n.keyword + (n.name.empty() ? "" : " " + n.name) + "(따라가지 않았다)");
            if (inclClosure.depthCut) ref.includeNames.push_back("(깊이 상한)");
        }
        const std::string doubt = ref.suspect.empty() ? "" : " · 의심 " + std::to_string(ref.suspect.size()) + "건은 아래";
        std::cout << "\n";
        if (!ref.dangling.empty()) {
            // ⚠ 등급을 나눈다. `*INCLUDE` 가 있으면 그 안에 정의됐을 수 있으므로 **단정하면 오탐**이다.
            // 오탐을 한 번 내면 사람은 이 보고를 통째로 무시하게 된다 — 그러면 진짜를 놓친다.
            const bool certain = !ref.hasUnreadIncludes;
            if (certain)
                console.error("정의되지 않은 것을 가리키는 카드 " + std::to_string(ref.dangling.size()) +
                              "건 — LS-DYNA 가 키워드 단계에서 멈춥니다");
            else
                console.warning("이 덱 안에서 정의를 못 찾은 참조 " + std::to_string(ref.dangling.size()) +
                                "건 — *INCLUDE 안에 있을 수 있어 단정하지 않습니다");
            if (certain)
                strictFails.push_back("정의되지 않은 것을 가리키는 카드 " +
                                      std::to_string(ref.dangling.size()) + "건");
            size_t shown = 0;
            for (const auto& d : ref.dangling) {
                if (shown++ >= 20) { console.println("  … 외 " +
                    std::to_string(ref.dangling.size() - 20) + "건"); break; }
                // ⚠ 줄 꼴(`  line N *KW: …`)은 플랫폼이 정규식으로 읽는 계약이다(`kfile_inspect.py`).
                //   인클루드 파일 안의 항목은 그 꼴을 지키고 **끝에** 파일 이름을 붙인다.
                const auto w = inclWhere(d.line);
                console.println("  line " + std::to_string(w.first) + " " + d.keyword +
                                ": " + d.what + " " + std::to_string(d.id) +
                                (certain ? " 이 정의되지 않았습니다" : " 의 정의를 이 덱에서 못 찾았습니다") +
                                (w.second.empty() ? "" : " — 인클루드 " + w.second),
                                certain ? ConsoleOutput::Color::RED : ConsoleOutput::Color::YELLOW);
            }
        } else if (ref.hasUnreadIncludes) {
            console.warning(deckHasIncludes && !inclClosure.files.empty()
                ? "미정의 참조 0건 — 다만 *INCLUDE 일부를 읽지 못해 단정할 수 없습니다"
                : "미정의 참조 0건 — 다만 *INCLUDE 를 읽지 못해 단정할 수 없습니다");
        } else if (!inclSegs.empty()) {
            console.success(std::string("참조 무결성 OK (세트·파트·섹션·재질") + (elemRefsChecked ? "·요소" : "") +
                            (nodeRefsChecked ? "·절점" : "") + " 미정의 참조 0건" + doubt + " — 인클루드 " + std::to_string(inclSegs.size()) +
                            "개를 함께 읽었습니다)");
        } else {
            console.success(std::string("참조 무결성 OK (세트·파트·섹션·재질") + (elemRefsChecked ? "·요소" : "") +
                            (nodeRefsChecked ? "·절점" : "") + " 미정의 참조 0건" + doubt + ")");
        }
        // 손상된 카드는 **참조와 다른 축**이다 — 가리킨 대상이 없는 것이 아니라 카드가 깨졌다.
        // `*INCLUDE` 와 무관하게 단정할 수 있다(이 덱 안에서 본 것이 전부다).
        if (!ref.damaged.empty()) {
            strictFails.push_back("망가진 카드 " + std::to_string(ref.damaged.size()) + "건");
            console.error("망가진 카드 " + std::to_string(ref.damaged.size()) +
                          "건 — LS-DYNA 가 이 칸을 우리와 다르게 읽습니다");
            size_t shown = 0;
            for (const auto& d : ref.damaged) {
                if (shown++ >= 20) { console.println("  … 외 " +
                    std::to_string(ref.damaged.size() - 20) + "건"); break; }
                const auto w = inclWhere(d.line);
                std::string what = d.what;
                if (!inclSegs.empty()) {
                    // 설명 속 「line N」(겹친 상대 줄)도 합친 번호다 — 그 파일 안의 번호로 바꾼다.
                    const std::string tag = "line ";
                    size_t at = what.find(tag);
                    if (at != std::string::npos) {
                        size_t e = at + tag.size();
                        while (e < what.size() && std::isdigit(static_cast<unsigned char>(what[e]))) ++e;
                        if (e > at + tag.size()) {
                            const auto o = inclWhere(std::stoi(what.substr(at + tag.size(), e - at - tag.size())));
                            // 상대가 주 덱이면 그렇다고 적는다 — 이 카드가 인클루드 안이면 「line 3」만으론
                            // 어느 파일인지 모른다.
                            what = what.substr(0, at) + tag + std::to_string(o.first) +
                                   (o.second.empty() ? (w.second.empty() ? "" : "(주 덱)")
                                                     : "(인클루드 " + o.second + ")") + what.substr(e);
                        }
                    }
                }
                console.println("  line " + std::to_string(w.first) + " " + d.keyword + ": " + what +
                                (w.second.empty() ? "" : " — 인클루드 " + w.second),
                                ConsoleOutput::Color::RED);
            }
        }
        if (idDup.nodeMerged + idDup.elemMerged > 0)
            console.println("  (리더는 겹친 번호를 뒤 정의 하나로 읽는다 — 위 Nodes · Elements 는 덮인 절점 " +
                            std::to_string(idDup.nodeMerged) + "개 · 요소 " + std::to_string(idDup.elemMerged) +
                            "개(족을 건넌 겹침 포함)를 뺀 수다)");
        // 절점 칸이 모자란 요소 카드(2026-12-23) — 리더가 담지 못한다. 위 Elements 에서 빠지고, 덱을 쓰는 op 은 이 덱을 거절한다(DF-14)
        if (mesh.readerShortElements > 0)
            console.warning("절점 칸이 모자란 요소 카드 " + std::to_string(mesh.readerShortElements) + "개를 리더가 담지 못했다(첫 요소 " +
                            std::to_string(mesh.readerShortFirstEid) + ")" + mesh.twoLineTshellText() + " — 위 Elements 에서 빠진 수다 · 덱을 쓰는 op 은 이 덱을 거절한다");
        // 족을 건너 같은 요소 번호(셸 1 · 솔리드 1) — LS-DYNA 는 족마다 번호를 따로 두어 받으므로 단정하지 않는다(rc · --strict 와 무관).
        // 이 도구의 리더는 한 표로 합쳐 뒤 정의만 남긴다 — 위 Elements 가 적고, 덱을 쓰는 op 은 이 덱을 거절한다(DF-14). ⚠ 항목 줄은 플랫폼이 미정의
        // 참조로 집어 가지 않게 `  알림 line N …` 꼴이다(`kfile_inspect._RE_REF_ITEM` 은 `  line` 으로 시작하는 줄을 읽는다)
        if (!idDup.crossFamily.empty()) {
            console.warning("요소 번호가 족을 건너 겹친다 " + std::to_string(idDup.crossFamily.size()) +
                            "건 — LS-DYNA 는 족마다 번호를 따로 두지만 이 도구의 리더는 한 표로 합친다(단정하지 않는다) — "
                            "덱을 쓰는 op 은 이 덱을 거절한다");
            for (const auto& d : idDup.crossFamily) {
                const auto w = inclWhere(d.line);
                console.println("  알림 line " + std::to_string(w.first) + " " + d.keyword + ": " + d.what +
                                (w.second.empty() ? "" : " — 인클루드 " + w.second),
                                ConsoleOutput::Color::YELLOW);
            }
        }
        // 의심(단정하지 않음) — rc·--strict 와 무관하다. ⚠ 항목 줄을 `  line N …` 꼴로 쓰면 플랫폼이 미정의
        // 참조로 집어 간다(`kfile_inspect._RE_REF_ITEM`) — 그래서 `  의심 line N …` 으로 쓴다.
        if (!ref.suspect.empty()) {
            console.warning("손상이 의심되는 카드 " + std::to_string(ref.suspect.size()) +
                            "건 — 표기로만 알아본 것이라 단정하지 않습니다");
            size_t shown = 0;
            for (const auto& d : ref.suspect) {
                if (shown++ >= 20) { console.println("  … 외 " +
                    std::to_string(ref.suspect.size() - 20) + "건"); break; }
                const auto w = inclWhere(d.line);
                console.println("  의심 line " + std::to_string(w.first) + " " + d.keyword + ": " + d.what +
                                (w.second.empty() ? "" : " — 인클루드 " + w.second),
                                ConsoleOutput::Color::YELLOW);
            }
        }
        if (ref.hasUnreadIncludes) {
            std::string names;
            for (size_t k = 0; k < ref.includeNames.size(); ++k)
                names += (k ? ", " : "") + ref.includeNames[k];
            console.println("  *INCLUDE 안은 보지 않았습니다: " + names);
        }
        // 솔리드 · 셸 · 두께 셸인데 리더가 담지 않는 블록(COMPOSITE 와 변환 옵션을 쌓은 꼴 · 모르는 옵션) — 위 요소 수에 없다고 말한다(2026-12-28 — 예전엔 말없이 적게 셌다)
        {
            std::map<std::string, std::pair<int, size_t>> unread;   // 키워드 → (첫 줄, 데이터 줄 수)
            forEachNonGridElementCard(refLines, [&](const NonGridElementCard& c) {
                if (parseElementKeyword(c.keyword).family == ElemFamily::NONE) return;
                auto& u = unread.emplace(c.keyword, std::make_pair(static_cast<int>(c.line) + 1, size_t(0))).first->second;
                ++u.second;
            });
            for (const auto& u : unread) {
                const auto w = inclWhere(u.second.first);
                console.warning(u.first + " 블록은 읽지 않는 꼴이다(첫 카드 줄 " + std::to_string(w.first) + (w.second.empty() ? "" : " — 인클루드 " + w.second) + " · 데이터 줄 " +
                                std::to_string(u.second.second) + "개) — 위 Elements · Parts · 치수에 들지 않았다");
            }
        }
        // 위 Parts 는 요소가 쓰는 파트 수다 — 카드만 있는 파트와 카드가 없는 덱을 따로 말한다(2026-12-26)
        {
            std::set<int> cards;
            for (const auto& p : part_cards::parts(refLines)) cards.insert(p.pid);
            std::string idle;
            size_t n = 0;
            for (int pid : cards)
                if (!usedParts.count(pid) && ++n <= 8) idle += (n > 1 ? ", " : "") + std::to_string(pid);
            const std::string unread = ref.hasUnreadIncludes ? " · 읽지 못한 *INCLUDE 안은 모른다" : "";
            if (n > 0)
                console.info("솔리드 · 셸 요소가 없는 *PART 카드 " + std::to_string(n) + "개(PID " + idle + (n > 8 ? " …" : "") + ") — 위 Parts 에 들지 않는다" + unread);
            if (cards.empty() && !usedParts.empty()) console.info("*PART 카드가 없다 — 위 Parts 는 요소가 적은 PID 의 수다" + unread);
        }
        if (ref.notChecked > 0)
            console.println("  칸 뜻을 확신하지 못해 검사하지 않은 자리 " +
                            std::to_string(ref.notChecked) + "곳(오탐을 내지 않으려고 건너뜁니다)");
        // 아래 「없는 노드를 가리키는 요소」 검사는 `KFileReader` 의 메시를 쓴다. 그 메시가 인클루드 닫힘까지 읽혔으면
        // (2026-10-16) 단정할 수 있다 — 다 못 읽었을 때만 미룬다(노드가 못 읽은 인클루드에 있으면 오탐이 된다)
        strictUnreadIncludes = (deckHasIncludes && !closureComplete) || ref.hasUnreadIncludes;
    }

    // Validation
    std::cout << "\n";
    console.info("Running validation...");
    auto result = Validator::validateMesh(mesh);

    if (result.isValid) {
        console.success("Mesh is valid");
    } else {
        console.error("Mesh has validation errors:");
        for (const auto& err : result.errors) {
            console.println("  - " + err, ConsoleOutput::Color::RED);
        }
        // ⚠ 검증 오류 중 관문에 넣는 것은 **'없는 노드를 가리키는 요소'** 하나다.
        // 노드가 `*INCLUDE` 안에 있을 수 있으므로 인클루드를 못 읽었으면 단정하지 않는다 —
        // 참조 축과 같은 규율이다. (실측: 이 조합의 덱은 489장 중 1장이고 인클루드가 없었다.)
        if (!strictUnreadIncludes) {
            int missingNodeRefs = 0;
            for (const auto& err : result.errors)
                if (err.find("references non-existent node") != std::string::npos) ++missingNodeRefs;
            if (missingNodeRefs > 0)
                strictFails.push_back("없는 노드를 가리키는 요소 " +
                                      std::to_string(missingNodeRefs) + "건");
        }
    }

    for (const auto& warn : result.warnings) {
        console.warning(warn);
    }

    // Element quality check
    std::cout << "\n";
    console.info("Checking element quality...");
    double minJ = std::numeric_limits<double>::max();
    double maxJ = std::numeric_limits<double>::lowest();
    int negativeCount = 0;

    // ⚠ 야코비안은 **솔리드에만** 적용한다. 셸을 같이 세면 셸 덱이 전부 "음수 야코비안" 으로
    // 나오고(실측: 공식 예제 `arc_shell.k` 8요소가 Min=Max=0 · 음수 8건), 그 노이즈가 정작
    // **진짜** 음수 야코비안(솔리드)을 가린다 — 2026-10-02 현장 보고.
    int solidCount = 0, shellSkipped = 0, secondSkipped = 0;
    std::set<int> bad2ndPids;
    for (const auto& pe : bad2nd) bad2ndPids.insert(pe.first);
    for (const auto& [id, elem] : mesh.getElements()) {
        if (!Validator::jacobianApplies(elem)) { ++shellSkipped; continue; }
        // 기하를 믿을 수 없는 2차 솔리드는 셸과 같은 까닭으로 뺀다 — 잴 기하가 없다(코너 차례를 모르거나 칸이 모자라다).
        if (bad2ndPids.count(elem.partId)) { ++secondSkipped; continue; }
        ++solidCount;
        double j = Validator::calculateJacobian(mesh, elem);
        if (j < minJ) minJ = j;
        if (j > maxJ) maxJ = j;
        if (j <= 0) negativeCount++;
    }

    console.header("Element Quality");
    const std::string secondNote = secondSkipped > 0
        ? "기하를 믿을 수 없는 2차 솔리드 " + std::to_string(secondSkipped) + "개 — 잴 수 없습니다" : "";
    if (solidCount == 0) {
        // 센 것이 없으면 숫자를 내지 않는다 — 앞선 판은 셸의 0.0 을 그대로 찍어 "Min=Max=0" 이
        // 나왔고, 그것을 품질 수치로 읽을 수 있었다.
        std::string why = "셸 " + std::to_string(shellSkipped) + "개 — 체적 야코비안이 정의되지 않습니다";
        if (!secondNote.empty()) why = shellSkipped > 0 ? why + " · " + secondNote : secondNote;
        console.keyValue("Jacobian", "해당 없음 (" + why + ")");
    } else {
        console.keyValue("Min Jacobian", std::to_string(minJ));
        console.keyValue("Max Jacobian", std::to_string(maxJ));
        if (shellSkipped > 0 || secondSkipped > 0)
            console.keyValue("Jacobian 대상", std::to_string(solidCount) + "개 솔리드 (" +
                             (shellSkipped > 0 ? "셸 " + std::to_string(shellSkipped) + "개 제외" : std::string()) +
                             (shellSkipped > 0 && secondSkipped > 0 ? " · " : "") +
                             (secondSkipped > 0 ? secondNote + " — 제외" : std::string()) + ")");
        if (negativeCount > 0) {
            console.warning("Negative Jacobian elements: " + std::to_string(negativeCount));
        } else {
            console.success("All elements have positive Jacobian");
        }
    }

    if (strict && !strictFails.empty()) {
        std::cout << "\n";
        std::string why;
        for (size_t k = 0; k < strictFails.size(); ++k) why += (k ? " · " : "") + strictFails[k];
        console.error("--strict: " + why + " — LS-DYNA 가 키워드 단계에서 멈춥니다");
        return 1;
    }
    // ★사유가 있는데 `--strict` 를 안 줬으면 **그 길이 있다고 말한다.**
    //   여기 적힌 것들은 LS-DYNA 가 키워드 단계에서 멈추는 사유인데, 기본 rc 는 0 이다
    //   (기본을 1 로 바꾸면 이 op 을 부르는 플랫폼·pyKooCAE 체인 전부가 영향을 받는다).
    //   그래서 기본값은 두고, **스크립트로 거를 길**을 한 줄로 알린다 — 안 알리면 화면을 보는
    //   사람만 알고 자동화는 모르는 상태가 된다.
    if (!strict && !strictFails.empty()) {
        std::cout << "\n";
        std::string why;
        for (size_t k = 0; k < strictFails.size(); ++k) why += (k ? " · " : "") + strictFails[k];
        console.warning("위 사유로 LS-DYNA 가 멈출 수 있습니다(" + why + "). "
                        "스크립트에서 거르려면 `--strict` 를 주면 rc=1 이 됩니다.");
    }
    return 0;
}

/**
 * Generate variable density mesh from YAML config
 */
int runGenerateBox(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("generate", tabLine));
            return 1;
        }
    }
    // Parse YAML
    KooRemapper::YamlIn f(yamlFile);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + yamlFile) : f.error()); return 1; }
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다

    std::string configDir;
    {
        size_t sp = yamlFile.find_last_of("/\\");
        if (sp != std::string::npos) configDir = yamlFile.substr(0, sp);
    }

    auto trim = [](const std::string& s) -> std::string {
        size_t a = s.find_first_not_of(" \t\r\n\"'");
        size_t b = s.find_last_not_of(" \t\r\n\"'");
        return (a == std::string::npos) ? "" : s.substr(a, b - a + 1);
    };
    auto resolvePath = [&](const std::string& p) -> std::string {
        return KooRemapper::yamlResolvePath(configDir, p);   // YAML 폴더 기준(절대 경로는 그대로)
    };

    // Parameters with defaults
    double lx = 100.0, ly = 20.0, lz = 20.0;
    int nx = 4, ny = 4, nz = 2;
    double rho = 7.85e-9, E = 210000.0, nu = 0.3;
    int mid = 1, secid = 1, pid = 1;
    std::string partTitle = "Box";
    std::string outputPath;
    // D12(2026-12-03) — 아는 키 표(아래 분기가 읽는 그대로). 모르는 키는 경고 한 줄 · rc 그대로
    KooRemapper::YamlKeyGuard keyGuard("generate", {"output", "lx", "ly", "lz", "nx", "ny", "nz", "rho", "E", "nu", "mid", "secid",
                                                    "pid", "part_title"});

    std::string ln;
    while (std::getline(f, ln)) {
        if (!ln.empty() && ln.back() == '\r') ln.pop_back();
        std::string tr = trim(ln);
        if (tr.empty() || tr[0] == '#') continue;
        size_t cp = tr.find(':');
        if (cp == std::string::npos) continue;
        std::string key = trim(tr.substr(0, cp));
        if (auto m = keyGuard.check(key); !m.empty()) console.warning(m);   // D12
        std::string val = trim(KooRemapper::yamlStripComment(tr.substr(cp + 1)));
        // 따옴표 값은 공통 규칙으로 푼다(util/YamlComment.h · 큰따옴표 안 이스케이프 \uXXXX 도). tr 은 줄 끝 따옴표 글자까지 깎인 꼴이라
        //   값은 공백만 뗀 줄에서 다시 읽는다 — 2026-12-03 전엔 따옴표 글자만 깎아 "\uD55C…" 경로를 그 글자 그대로 썼다
        {
            const std::string full = KooRemapper::yamlTrimEdges(ln);
            const std::string q = KooRemapper::yamlTrimEdges(KooRemapper::yamlStripComment(full.substr(full.find(':') + 1)));
            if (KooRemapper::yamlIsQuotedScalar(q)) val = KooRemapper::yamlDecodeQuotedScalar(q);
        }

        // 수 칸은 값 전체가 수일 때만(사용자 결정 Q3 · U4 — 못 읽으면 「<키> 를 수로 읽지 못했다」 rc 1 · 예전엔 try { std::stod · std::stoi }
        //   catch(...) {} 가 앞머리 수만 읽거나 못 읽은 값을 기본값으로 떨어뜨렸다)
        if      (key == "output")     outputPath = resolvePath(val);
        else if (key == "lx")         { lx = KooRemapper::yamlReal("lx", val); }
        else if (key == "ly")         { ly = KooRemapper::yamlReal("ly", val); }
        else if (key == "lz")         { lz = KooRemapper::yamlReal("lz", val); }
        else if (key == "nx")         { nx = KooRemapper::yamlInt("nx", val); }
        else if (key == "ny")         { ny = KooRemapper::yamlInt("ny", val); }
        else if (key == "nz")         { nz = KooRemapper::yamlInt("nz", val); }
        else if (key == "rho")        { rho = KooRemapper::yamlReal("rho", val); }
        else if (key == "E")          { E = KooRemapper::yamlReal("E", val); }
        else if (key == "nu")         { nu = KooRemapper::yamlReal("nu", val); }
        else if (key == "mid")        { mid = KooRemapper::yamlInt("mid", val); }
        else if (key == "secid")      { secid = KooRemapper::yamlInt("secid", val); }
        else if (key == "pid")        { pid = KooRemapper::yamlInt("pid", val); }
        else if (key == "part_title") partTitle = val;
    }
    f.close();

    if (outputPath.empty()) { console.error("[box] output not specified"); return 1; }
    if (nx < 1 || ny < 1 || nz < 1) { console.error("[box] nx/ny/nz must be >= 1"); return 1; }

    // Ensure .k extension
    if (outputPath.size() < 2 || outputPath.substr(outputPath.size() - 2) != ".k")
        outputPath += ".k";
    // ★쓰기 관문(2026-11-07 · output_guard) — 산출이 설정 파일이면 쓰기 전에 거절한다
    if (KooRemapper::output_guard::refuse("generate", {outputPath}, {{yamlFile, "설정 YAML"}}, console)) return 1;

    int npx = nx + 1, npy = ny + 1, npz = nz + 1;
    int nodeCount = npx * npy * npz;
    int elemCount = nx * ny * nz;

    // Node index: (ix, iy, iz) → NID (1-based)
    auto nid = [&](int ix, int iy, int iz) -> int {
        return iz * (npx * npy) + iy * npx + ix + 1;
    };

    std::ofstream out(outputPath);
    if (!out.is_open()) { console.error("[box] Cannot write: " + outputPath); return 1; }

    out << "*KEYWORD\n";
    out << "$\n$ Box mesh: " << lx << "x" << ly << "x" << lz
        << " mm, " << nx << "x" << ny << "x" << nz << " elements\n$\n";

    // MAT_ELASTIC
    char buf[128];
    out << "*MAT_ELASTIC\n";
    out << "$#     mid        ro         e        pr\n";
    snprintf(buf, sizeof(buf), "%10d%10.4g%10.4g%10.4g\n", mid, rho, E, nu);
    out << buf;

    // SECTION_SOLID
    out << "*SECTION_SOLID\n";
    out << "$#   secid    elform\n";
    snprintf(buf, sizeof(buf), "%10d%10d\n", secid, 1);
    out << buf;

    // PART
    out << "*PART\n";
    out << partTitle << "\n";
    out << "$#     pid     secid       mid\n";
    snprintf(buf, sizeof(buf), "%10d%10d%10d\n", pid, secid, mid);
    out << buf;

    // NODE
    out << "*NODE\n";
    out << "$#   nid               x               y               z\n";
    for (int iz = 0; iz < npz; ++iz) {
        double z = lz * iz / nz;
        for (int iy = 0; iy < npy; ++iy) {
            double y = ly * iy / ny;
            for (int ix = 0; ix < npx; ++ix) {
                double x = lx * ix / nx;
                snprintf(buf, sizeof(buf), "%8d%16.9e%16.9e%16.9e\n",
                         nid(ix, iy, iz), x, y, z);
                out << buf;
            }
        }
    }

    // ELEMENT_SOLID (HEX8)
    out << "*ELEMENT_SOLID\n";
    out << "$#   eid     pid      n1      n2      n3      n4      n5      n6      n7      n8\n";
    int eid = 1;
    for (int iz = 0; iz < nz; ++iz) {
        for (int iy = 0; iy < ny; ++iy) {
            for (int ix = 0; ix < nx; ++ix) {
                // HEX8 node ordering: bottom face (CCW from outside) then top face
                int n1 = nid(ix,   iy,   iz);
                int n2 = nid(ix+1, iy,   iz);
                int n3 = nid(ix+1, iy+1, iz);
                int n4 = nid(ix,   iy+1, iz);
                int n5 = nid(ix,   iy,   iz+1);
                int n6 = nid(ix+1, iy,   iz+1);
                int n7 = nid(ix+1, iy+1, iz+1);
                int n8 = nid(ix,   iy+1, iz+1);
                snprintf(buf, sizeof(buf),
                         "%8d%8d%8d%8d%8d%8d%8d%8d%8d%8d\n",
                         eid++, pid, n1, n2, n3, n4, n5, n6, n7, n8);
                out << buf;
            }
        }
    }

    out << "*END\n";
    if (std::string why; !KooRemapper::deck_write::finish(out, outputPath, &why)) {   // 디스크가 차면 잘린 파일을 rc 0 으로 냈다(L-18)
        console.error("[box] 덱 쓰기가 멈췄다: " + why);
        return 1;
    }

    console.success("[box] " + std::to_string(nodeCount) + " nodes, "
                    + std::to_string(elemCount) + " elements → " + outputPath);
    return 0;
}

int runGenerateVar(const std::string& configFile, const std::string& outputFile,
                   const std::string& refFile, bool noScale,
                   const ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(configFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("generate-var", tabLine));
            return 1;
        }
    }
    Timer timer;
    
    // Read YAML config (extended version)
    console.info("Reading configuration: " + configFile);
    YamlConfigReader yamlReader;
    ExtendedMeshConfig extConfig;
    try {
        extConfig = yamlReader.readExtendedFile(configFile);
    } catch (const std::exception& e) {
        console.error("Failed to read config: " + std::string(e.what()));
        return 1;
    }
    for (const auto& w : yamlReader.warnings()) console.warning(w);   // D12 — 모르는 키(rc 그대로)
    // reference.flat_mesh 의 상대 경로는 설정 파일이 있는 폴더 기준이다(모든 op 의 규칙 · 사용자 결정 2026-12-23 — 예전엔 작업 폴더에서 찾았다). 명령행 --ref 는 작업 폴더 기준
    if (const size_t slash = configFile.find_last_of("/\\"); slash != std::string::npos)
        extConfig.reference.flatMeshFile = KooRemapper::yamlResolvePath(configFile.substr(0, slash), extConfig.reference.flatMeshFile);
    // ★쓰기 관문(2026-11-07 · output_guard) — 산출이 설정 · 기준 메시(그 인클루드까지)와 같은 파일이면 쓰기 전에 거절한다
    {
        std::vector<KooRemapper::output_guard::Input> reads{{configFile, "설정 YAML"}};
        const std::string ref = !refFile.empty() ? refFile : extConfig.reference.flatMeshFile;
        if (!noScale) for (auto& r : KooRemapper::output_guard::modelInputs(ref, "reference")) reads.push_back(std::move(r));
        if (KooRemapper::output_guard::refuse("generate-var", {outputFile}, reads, console)) return 1;
    }
    
    // Determine reference dimensions
    double refLengthI = 0, refLengthJ = 0, refLengthK = 0;
    
    if (!refFile.empty() && !noScale) {   // --no-scale 이면 명령행 기준 파일도 쓰지 않는다(설정 기준과 같은 규칙)
        // Load from command line reference file
        console.info("Loading reference mesh: " + refFile);
        KFileReader reader;
        try {
            Mesh refMesh = reader.readFile(refFile);
            if (const std::string w = KooRemapper::include_closure::unreadMeshWarning(refFile); !w.empty()) console.warning(w);
            auto [minB, maxB] = refMesh.getBoundingBox();
            refLengthI = maxB.x - minB.x;
            refLengthJ = maxB.y - minB.y;
            refLengthK = maxB.z - minB.z;
            console.success("Reference dimensions: " + 
                std::to_string(refLengthI) + " x " +
                std::to_string(refLengthJ) + " x " +
                std::to_string(refLengthK));
        } catch (const std::exception& e) {
            console.error("Failed to load reference: " + std::string(e.what()));
            return 1;
        }
    } else if (!extConfig.reference.flatMeshFile.empty() && !noScale) {
        // Load from config's reference file
        console.info("Loading reference mesh: " + extConfig.reference.flatMeshFile);
        KFileReader reader;
        try {
            Mesh refMesh = reader.readFile(extConfig.reference.flatMeshFile);
            if (const std::string w = KooRemapper::include_closure::unreadMeshWarning(extConfig.reference.flatMeshFile); !w.empty()) console.warning(w);
            auto [minB, maxB] = refMesh.getBoundingBox();
            refLengthI = maxB.x - minB.x;
            refLengthJ = maxB.y - minB.y;
            refLengthK = maxB.z - minB.z;
            console.success("Reference dimensions: " + 
                std::to_string(refLengthI) + " x " +
                std::to_string(refLengthJ) + " x " +
                std::to_string(refLengthK));
        } catch (const std::exception& e) {
            console.error("Failed to load reference: " + std::string(e.what()));
            return 1;
        }
    } else if (extConfig.reference.hasDimensions()) {
        // Use config's direct dimensions
        // --no-scale 은 '기준 모델에 맞춘 자동 스케일' 만 끈다 — 사용자가 적어 준 dimensions 는
        // 예전엔 --no-scale 에서 무시돼 length_j/length_k 가 1.0 으로 뭉개졌다
        refLengthI = extConfig.reference.lengthI;
        refLengthJ = extConfig.reference.lengthJ;
        refLengthK = extConfig.reference.lengthK;
        console.info("Using config dimensions: " + 
            std::to_string(refLengthI) + " x " +
            std::to_string(refLengthJ) + " x " +
            std::to_string(refLengthK));
    }
    
    Mesh mesh;
    
    // Handle based on mesh type
    if (extConfig.isCurved()) {
        // Curved mesh generation
        console.info("Generating curved mesh from centerline...");
        
        CurvedMeshConfig& curvedConfig = extConfig.curvedConfig;
        
        // Validate
        std::string validationError;
        if (!curvedConfig.validate(validationError)) {
            console.error("Invalid configuration: " + validationError);
            return 1;
        }
        
        console.success("Configuration loaded (CURVED)");
        console.keyValue("Centerline points", std::to_string(curvedConfig.centerlinePoints.size()));
        console.keyValue("Elements along curve", std::to_string(curvedConfig.elementsAlongCurve));
        console.keyValue("Elements J (width)", std::to_string(curvedConfig.elementsWidth));
        console.keyValue("Elements K (thickness)", std::to_string(curvedConfig.elementsThickness));
        console.keyValue("Total elements", std::to_string(curvedConfig.getTotalElements()));
        
        CurvedMeshGenerator generator;
        generator.setProgressCallback([&console](int percent) {
            console.progressBar(percent);
        });
        
        try {
            if (refLengthI > 0) {
                mesh = generator.generate(curvedConfig, refLengthI, refLengthJ, refLengthK);
            } else {
                mesh = generator.generate(curvedConfig);
            }
        } catch (const std::exception& e) {
            console.clearLine();
            console.error("Generation failed: " + std::string(e.what()));
            return 1;
        }
        console.clearLine();
        console.success("Generated " + std::to_string(mesh.getNodeCount()) + " nodes, " +
                       std::to_string(mesh.getElementCount()) + " elements");
        
        // Print curved mesh statistics
        const auto& stats = generator.getStats();
        std::cout << "\n";
        console.header("Curved Mesh Statistics");
        console.keyValue("Arc length", std::to_string(stats.arcLength));
        console.keyValue("Scale factor", std::to_string(stats.scaleFactor));
        console.keyValue("Width", std::to_string(stats.width));
        console.keyValue("Thickness", std::to_string(stats.thickness));
        console.keyValue("Max curvature", std::to_string(stats.maxCurvature));
        console.keyValue("Min radius", std::to_string(stats.minRadius));
        std::cout << "\n";
    } else {
        // Flat variable density mesh generation
        VariableDensityConfig& config = extConfig.flatConfig;
        
        // Validate config
        std::string validationError;
        if (!config.validate(validationError)) {
            console.error("Invalid configuration: " + validationError);
            return 1;
        }
        
        console.success("Configuration loaded (FLAT)");
        console.keyValue("Total I elements", std::to_string(config.getTotalElementsI()));
        console.keyValue("J elements", std::to_string(config.elementsJ));
        console.keyValue("K elements", std::to_string(config.elementsK));
        console.keyValue("Total elements", std::to_string(config.getTotalElements()));
        
        // 예전엔 '&& !noScale' 조건 탓에 --no-scale 이면 기준 길이 0 으로 생성해 모든 노드가 원점에 모였다
        if (refLengthI <= 0) {
            // No reference (or --no-scale) - use zone lengths as-is
            refLengthI = config.getTotalLength();
            refLengthJ = 1.0;  // Default
            refLengthK = 1.0;  // Default
            console.info("No scaling - using zone lengths directly");
        }
        
        // Generate mesh
        console.info("Generating variable density mesh...");
        VariableDensityMeshGenerator generator;
        generator.setProgressCallback([&console](int percent) {
            console.progressBar(percent);
        });
        
        try {
            mesh = generator.generate(config, refLengthI, refLengthJ, refLengthK);
        } catch (const std::exception& e) {
            console.clearLine();
            console.error("Generation failed: " + std::string(e.what()));
            return 1;
        }
        console.clearLine();
        console.success("Generated " + std::to_string(mesh.getNodeCount()) + " nodes, " +
                       std::to_string(mesh.getElementCount()) + " elements");
        
        // Print statistics
        const auto& stats = generator.getStats();
        std::cout << "\n";
        console.header("Generation Statistics");
        console.keyValue("Scale factor", std::to_string(stats.scaleFactor));
        std::cout << "\n";
        console.println("Zone lengths (after scaling):");
        console.keyValue("  Zone 1 (Dense Start)", std::to_string(stats.zone1Length) + 
            " (" + std::to_string(config.zone1_denseStart.numElements) + " elements)");
        console.keyValue("  Zone 2 (Increasing)", std::to_string(stats.zone2Length) +
            " (" + std::to_string(config.zone2_increasing.numElements) + " elements)");
        console.keyValue("  Zone 3 (Sparse)", std::to_string(stats.zone3Length) +
            " (" + std::to_string(config.zone3_sparse.numElements) + " elements)");
        console.keyValue("  Zone 4 (Decreasing)", std::to_string(stats.zone4Length) +
            " (" + std::to_string(config.zone4_decreasing.numElements) + " elements)");
        console.keyValue("  Zone 5 (Dense End)", std::to_string(stats.zone5Length) +
            " (" + std::to_string(config.zone5_denseEnd.numElements) + " elements)");
        std::cout << "\n";
        console.keyValue("Total length I", std::to_string(stats.totalLengthI));
        console.keyValue("Length J", std::to_string(stats.totalLengthJ));
        console.keyValue("Length K", std::to_string(stats.totalLengthK));
        std::cout << "\n";
        console.keyValue("Dense element size", std::to_string(stats.denseElementSize));
        console.keyValue("Sparse element size", std::to_string(stats.sparseElementSize));
        console.keyValue("Size ratio", std::to_string(stats.sizeRatio) + ":1");
        std::cout << "\n";
    }
    
    // Write output
    console.info("Writing output: " + outputFile);
    KFileWriter writer;
    if (!writer.writeFile(outputFile, mesh)) {
        console.error("Failed to write output: " + writer.getErrorMessage());
        return 1;
    }
    console.success("Output written successfully");
    
    timer.stop();
    console.info("Total time: " + timer.elapsedString());
    
    return 0;
}
