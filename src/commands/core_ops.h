#pragma once
#include "analysis/StrainTensor.h"
#include "parser/OutputGuard.h"
#include <set>
#include <string>
#include <vector>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]

namespace KooRemapper { class ConsoleOutput; }

// runMapping
//   bboxAlignMode: "" / "none" / "source" / "target"
//     - "source": rescale detail flat XYZ to match bent ijk neutral lengths
//                 (writes scaled flat to a temp file; *outScaledFlatPath
//                  receives the path so the caller's prestress chain can
//                  use it as reference). Detail mesh modified in memory too.
//     - "target": rescale bent XYZ to match detail XYZ (in memory only).
//                 Detail flat untouched, prestress reference is original flat.
//     - "none"/"" (default): no rescaling.
//   bboxAlignMaxDriftPct: reject scaling and abort if any axis ratio drifts
//                         beyond this percent. Safety net against accidentally
//                         applying bbox_align on grossly mismatched meshes.
//   outScaledFlatPath: (optional, source mode only) receives the temp file
//                      path the caller should use as prestress reference.
// flipInputX/Y/Z: PRE-MAP detail flat mirror. The detail mesh is
//   mirrored about its bbox center BEFORE mapping; solid connectivity is
//   swapped on odd-parity flips so source winding stays right-handed.
//   Use to put detail's slits/holes/asymmetric features on the OPPOSITE
//   face of the bent target without moving the mapped result's global
//   coordinates the way --flip-x/y/z (post-map output mirror) would.
//   Composes with bbox_align=source: both transforms write into the same
//   preprocessed-flat temp file used as the prestress reference.
int runMapping(const std::string& bentFile, const std::string& flatFile,
               const std::string& outputFile,
               const KooRemapper::ConsoleOutput& console,
               bool useParallel = true,
               bool forcePositive = false,
               bool flipX = false, bool flipY = false, bool flipZ = false,
               const std::string& bboxAlignMode = "none",
               double bboxAlignMaxDriftPct = 2.0,
               std::string* outScaledFlatPath = nullptr,
               bool flipInputX = false, bool flipInputY = false, bool flipInputZ = false,
               const std::set<int>& targetPids = {});

int runShellMapping(const std::string& bentShellFile, const std::string& flatFile,
                    const std::string& outputFile, double thickness,
                    const KooRemapper::ConsoleOutput& console);

int runGenerate(const std::string& type, const std::string& outputPrefix,
                int dimI, int dimJ, int dimK,
                const KooRemapper::ConsoleOutput& console);

int runStrain(const std::string& refFile, const std::string& defFile,
              const std::string& outputFile, const std::string& strainType,
              const KooRemapper::ConsoleOutput& console);

int runUnfold(const std::string& bentFile, const std::string& outputFile,
              const KooRemapper::ConsoleOutput& console);

// prestress 가 쓸 파일 이름 — 쓰기 관문과 쓰기가 **같은 규칙**을 쓴다(2026-11-07)
//   dynain : output 그대로(`.k` 로 끝나면 `<줄기>.dynain` — 아래 메시 사본과 겹치지 않게)
//   mesh   : output 의 마지막 `.` 앞 + `.k`(변형 메시 사본 + dynain `*INCLUDE`) — 재료가 있을 때만 쓴다
//   csv    : 재료가 있으면 마지막 `.` 앞 + `.csv`(`--csv` 일 때만), 없으면 output 그대로(dynain 대신)
struct PrestressOutputs { std::string dynain, mesh, csv; };
PrestressOutputs prestressOutputs(const std::string& outputFile, bool hasMaterial);

// ★쓰기 관문(2026-11-07) — dynain · 메시 사본 · CSV 가 기준 · 변형 메시(그 인클루드까지) · 설정과 같은 파일이면 쓰기 전에 거절한다.
//   `chainReads` 가 있으면 map 의 prestress 고리다 — defFile 은 그 실행이 막 쓴 산출이라 메시 사본이 그 자리에 쓰는 것은 막지
//   않고(`output: foo.k` + `prestress.output: foo.dynain` — 문서의 쓰임), dynain · CSV 가 그것을 덮는 것은 막는다. `chainReads` 는
//   map 의 입력(bent · flat 과 그 인클루드)이다.
// ★재질(2026-12-23) — E · nu 를 안 주면 솔리드가 있는 파트마다 `materialDeck`(비면 refFile — 고리는 임시 사본이 아니라 원래 평판)과 그 인클루드에서
//   찾는다. 한 파트라도 재질이 없거나 값이 깨졌으면 rc 1, 응력을 세지 않는 종류(고무 · 폼 …)의 파트는 0 과 [WARN](2026-12-24), 닫힘 어디에도 *MAT 가 하나도 없을 때만 변형률 CSV 다
int runPrestress(const std::string& refFile, const std::string& defFile,
                 const std::string& outputFile,
                 double E, double nu,
                 KooRemapper::StrainType strainType,
                 bool outputCSV,
                 const KooRemapper::ConsoleOutput& console,
                 const std::vector<KooRemapper::output_guard::Input>* chainReads = nullptr,
                 const std::string& refLabel = "",   // dynain 머리줄의 기준 이름(비면 refFile — 고리가 임시 사본을 읽을 때 원래 이름)
                 const std::string& materialDeck = "");

// `strict=true` 면 **LS-DYNA 가 키워드 단계에서 죽을 것**을 찾으면 rc=1 을 낸다.
// ⚠ 기본값 false 를 바꾸면 안 된다 — `info` 의 rc=0 은 계약이다(플랫폼의 업로드 검사와
// pyKooCAE REMAP 체인이 그 값을 기대한다. `test_reference_integrity.py` 가 일부러 단언한다).
int runInfo(const std::string& meshFile, const KooRemapper::ConsoleOutput& console,
            bool strict = false);

int runGenerateBox(const std::string& yamlFile, KooRemapper::ConsoleOutput& console);

int runGenerateVar(const std::string& configFile, const std::string& outputFile,
                   const std::string& refFile, bool noScale,
                   const KooRemapper::ConsoleOutput& console);
