cmake_minimum_required(VERSION 3.16)
project(KooRemapper VERSION 1.4.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# Output directories
set(CMAKE_RUNTIME_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR}/bin)
set(CMAKE_LIBRARY_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR}/lib)
set(CMAKE_ARCHIVE_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR}/lib)

# Cross-platform compiler settings
if(MSVC)
    add_compile_options(/W4 /utf-8 /bigobj)   # /bigobj — ModelAssembler.cpp 는 함수 조각이 많아 보통 목적 파일의 상한(65,279 조각)에 걸릴 수 있다(C1128)
    add_definitions(-D_CRT_SECURE_NO_WARNINGS)
    # Use static runtime for easier distribution
    set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
else()
    add_compile_options(-Wall -Wextra -Wpedantic)
endif()

# Platform definitions
if(WIN32)
    add_definitions(-DPLATFORM_WINDOWS)
elseif(APPLE)
    add_definitions(-DPLATFORM_MACOS)
else()
    add_definitions(-DPLATFORM_LINUX)
endif()

# OpenMP support for parallel processing
find_package(OpenMP)
if(OpenMP_CXX_FOUND)
    message(STATUS "OpenMP: Found (version ${OpenMP_CXX_VERSION})")
else()
    message(STATUS "OpenMP: Not found - parallel processing disabled")
endif()

# Include directories
include_directories(${CMAKE_SOURCE_DIR}/include)

# Source files - Core
set(CORE_SOURCES
    src/core/Vector3D.cpp
    src/core/Node.cpp
    src/core/Element.cpp
    src/core/Mesh.cpp
    src/core/Platform.cpp
    src/core/ShellMesh.cpp
)

# Source files - Parser
set(PARSER_SOURCES
    src/parser/ElementCardLayout.cpp
    src/parser/GridCardWalk.cpp
    src/parser/FragmentMap.cpp
    src/parser/CarryoverPlan.cpp
    src/parser/DeckVariants.cpp
    src/parser/IncludeClosure.cpp
    src/parser/OutputGuard.cpp
    src/parser/NodeRefs.cpp
    src/parser/NewNodeRefs.cpp
    src/parser/IdRefs.cpp
    src/parser/InitialStressCard.cpp
    src/parser/ElemRefScan.cpp
    src/parser/MaterialIds.cpp
    src/parser/PartCards.cpp
    src/parser/CaseScope.cpp
    src/parser/CardIds.cpp
    src/parser/AxisRefs.cpp
    src/parser/FragmentCards.cpp
    src/parser/RangeSets.cpp
    src/parser/FoamReference.cpp
    src/parser/Prestress.cpp
    src/parser/KFileReader.cpp
    src/parser/MidNodeOrder.cpp
    src/parser/KFileWriter.cpp
    src/parser/DynainWriter.cpp
    src/parser/ShellReader.cpp
)

# Source files - Grid
set(GRID_SOURCES
    src/grid/ConnectivityAnalyzer.cpp
    src/grid/StructuredGridIndexer.cpp
    src/grid/BoundaryExtractor.cpp
    src/grid/EdgeCalculator.cpp
    src/grid/NeutralGridGenerator.cpp
)

# Source files - Mapper
set(MAPPER_SOURCES
    src/mapper/EdgeInterpolator.cpp
    src/mapper/FaceInterpolator.cpp
    src/mapper/ParametricMapper.cpp
    src/mapper/UnstructuredMeshAnalyzer.cpp
    src/mapper/MeshRemapper.cpp
    src/mapper/SegmentFlip.cpp
    src/mapper/FlatMeshGenerator.cpp
    src/mapper/ShellUnfolder.cpp
    src/mapper/ShellMapper.cpp
)

# Source files - Example
set(EXAMPLE_SOURCES
    src/example/ExampleMeshGenerator.cpp
)

# Source files - Generator
set(GENERATOR_SOURCES
    src/generator/YamlConfigReader.cpp
    src/generator/VariableDensityMeshGenerator.cpp
    src/generator/CurveInterpolator.cpp
    src/generator/CurvedMeshGenerator.cpp
)

# Source files - Analysis
set(ANALYSIS_SOURCES
    src/analysis/StrainCalculator.cpp
    src/analysis/DeformationGradient.cpp
    src/analysis/StrainTensor.cpp
    src/analysis/StressTensor.cpp
    src/analysis/MaterialModel.cpp
    src/analysis/ElementAnalyzer.cpp
)

# Source files - Squeeze
set(SQUEEZE_SOURCES
    src/squeeze/SqueezeConfigReader.cpp
)

# Source files - Assembly
set(ASSEMBLY_SOURCES
    src/assembly/CadSolidMerge.cpp
    src/assembly/CarryoverApply.cpp
    src/assembly/CarryoverRebind.cpp
    src/assembly/MergeMaterial.cpp
    src/assembly/RefineForms.cpp
    src/assembly/RefineSegments.cpp
    src/assembly/CarryoverCards.cpp
    src/assembly/PartRefCards.cpp
    src/assembly/CarryoverContacts.cpp
    src/assembly/CarryoverVelocity.cpp
    src/assembly/DeckVariantsApply.cpp
    src/assembly/AssemblyConfigReader.cpp
    src/assembly/ModelAssembler.cpp
    src/assembly/DeflectionGrid.cpp
    src/assembly/FormulaEvaluator.cpp
    src/assembly/ClosedLoop.cpp
    src/assembly/IndentProfile.cpp
    src/assembly/ShellCurvature.cpp
    src/assembly/WarpageGrid.cpp
)

# Source files - CLI
set(CLI_SOURCES
    src/cli/ArgumentParser.cpp
    src/cli/ConsoleOutput.cpp
    src/cli/HelpCatalog.cpp
)

# Source files - Utility
set(UTIL_SOURCES
    src/util/Logger.cpp
    src/util/Timer.cpp
    src/util/Validator.cpp
    src/util/SpatialHash2D.cpp
    src/util/Sha256.cpp
    src/util/StrictJson.cpp
    src/util/RelPath.cpp
    src/util/StagedWrite.cpp
    src/util/Utf8.cpp
    src/util/ZipRead.cpp
)

# Source files - Validation
set(VALIDATION_SOURCES
    src/validation/MaterialCardValidator.cpp
    src/validation/ElementQualityChecker.cpp
    src/validation/IntersectionDetector.cpp
    src/validation/ReferenceIntegrity.cpp
)

# 솔버 내보내기(export_solver) — 가운데 모델 · 키워드 대장 · 대상마다 쓰는 쪽
set(EXPORT_SOURCES
    src/export/DeckParameters.cpp
    src/export/ExportLedger.cpp
    src/export/ExportMaterials.cpp
    src/export/ExportModel.cpp
    src/export/ExportModelBuild.cpp
    src/export/ExportPhysics.cpp
    src/export/ExportLoads.cpp
    src/export/ExportContact.cpp
    src/export/Targets.cpp
    src/export/AbaqusTarget.cpp
    src/export/AbaqusMaterial.cpp
    src/export/AbaqusLoads.cpp
    src/export/AnsysTarget.cpp
    src/export/AnsysMaterial.cpp
    src/export/AnsysLoads.cpp
    src/export/GmshTarget.cpp
    src/export/OpenRadiossTarget.cpp
    src/export/OpenRadiossRefs.cpp
)

# Local TET remesh module (Phase A self-contained; Phase B TetGen optional).
set(REMESH_SOURCES
    src/remesh/PatchExtractor.cpp
    src/remesh/LocalImproveRemesher.cpp
    src/remesh/TetGenRemesher.cpp
    src/remesh/RemeshOrchestrator.cpp
    src/remesh/TetCheck.cpp
)

# TetGen integration is OPT-IN due to AGPL v3 license. Default OFF.
# Enable with:  cmake -DKOOREMAPPER_BUILD_TETGEN=ON ..
option(KOOREMAPPER_BUILD_TETGEN
       "Build the TetGen-backed remesher (third_party/tetgen, AGPL v3)" OFF)
if(KOOREMAPPER_BUILD_TETGEN)
    list(APPEND REMESH_SOURCES
        third_party/tetgen/predicates.cxx
        third_party/tetgen/tetgen.cxx
    )
    add_definitions(-DKOOREMAPPER_BUILD_TETGEN -DTETLIBRARY)
    include_directories(${CMAKE_SOURCE_DIR}/third_party/tetgen)
    message(STATUS "TetGen backend: ENABLED (AGPL v3 -- check distribution policy)")
else()
    message(STATUS "TetGen backend: disabled (Phase A only). "
                   "Pass -DKOOREMAPPER_BUILD_TETGEN=ON to enable.")
endif()

# Create library
add_library(kooremapper_lib STATIC
    ${CORE_SOURCES}
    ${PARSER_SOURCES}
    ${GRID_SOURCES}
    ${MAPPER_SOURCES}
    ${EXAMPLE_SOURCES}
    ${GENERATOR_SOURCES}
    ${ANALYSIS_SOURCES}
    ${SQUEEZE_SOURCES}
    ${ASSEMBLY_SOURCES}
    ${CLI_SOURCES}
    ${UTIL_SOURCES}
    ${VALIDATION_SOURCES}
    ${REMESH_SOURCES}
    ${EXPORT_SOURCES}
)

# Add src/ to lib include path so ModelAssembler can reach commands/ headers
target_include_directories(kooremapper_lib PRIVATE ${CMAKE_SOURCE_DIR}/src)

# Define M_PI for MSVC (apply to both lib and executable)
if(MSVC)
    target_compile_definitions(kooremapper_lib PRIVATE _USE_MATH_DEFINES)
endif()

# TetGen library mode -- ensure TETLIBRARY (causes terminatetetgen to throw
# instead of exit()) is defined for BOTH the tetgen .cxx files and our
# wrapper TetGenRemesher.cpp. add_definitions() above applies post-config
# but we re-apply via target_compile_definitions to be unambiguous.
if(KOOREMAPPER_BUILD_TETGEN)
    target_compile_definitions(kooremapper_lib PRIVATE
        TETLIBRARY
        KOOREMAPPER_BUILD_TETGEN
    )
endif()

# Link OpenMP to library
if(OpenMP_CXX_FOUND)
    target_link_libraries(kooremapper_lib PUBLIC OpenMP::OpenMP_CXX)
    target_compile_definitions(kooremapper_lib PUBLIC USE_OPENMP)
endif()

# Command source files (split from main.cpp one by one)
set(COMMAND_SOURCES
    src/commands/modal.cpp
    src/commands/relax.cpp
    src/commands/implicit.cpp
    src/commands/dr_curves.cpp
    src/commands/database.cpp
    src/commands/matdb.cpp
    src/commands/stabilize.cpp
    src/commands/ale.cpp
    src/commands/matswap.cpp
    src/commands/optimize.cpp
    src/commands/contact_helpers.cpp
    src/commands/set_members.cpp
    src/commands/contact.cpp
    src/commands/load_boundary.cpp
    src/commands/standalone_ops.cpp
    src/commands/core_ops.cpp
    src/commands/squeeze_assemble.cpp
    src/commands/cnrb2solid.cpp
    src/commands/cnrb2spring.cpp
    src/commands/hfdamp.cpp
    src/commands/battery.cpp
    src/commands/strip.cpp
    src/commands/merge.cpp
    src/commands/tetremesh.cpp
    src/commands/meshfix.cpp
    src/commands/rebind.cpp
    src/commands/surface_extract.cpp
    src/commands/cclip.cpp
    src/commands/modelmeta.cpp
    src/commands/deck_recipe.cpp
    src/commands/neutralaxis.cpp
    src/commands/foldsurface.cpp
    src/commands/refshell.cpp
    src/commands/stackwrap.cpp
    src/commands/linkage_fit.cpp
    src/commands/applyfold.cpp
    src/commands/section.cpp
    src/commands/surfview.cpp
    src/commands/surfmesh.cpp
    src/commands/deck_tables.cpp
    src/commands/mesh_tables.cpp
    src/commands/stackdiagram.cpp
    src/commands/cleanup_nodes.cpp
    src/commands/extract_parts.cpp
    src/commands/deck_variants.cpp
    src/commands/export_solver.cpp
    src/commands/place_fragment.cpp
    src/commands/pressmap.cpp
    src/commands/pressmap_solve.cpp
    src/commands/prestressgate.cpp
    src/commands/relax_kit.cpp
    src/commands/relaxbundle.cpp
    src/commands/relaxjudge.cpp
    src/commands/statetransfer.cpp
    src/battery/BatteryWriter.cpp
    src/battery/BatteryMaterials.cpp
    src/battery/BatteryContacts.cpp
    src/battery/BatteryControl.cpp
    src/battery/BatteryMeshStacked.cpp
    src/battery/BatteryMeshWound.cpp
    src/battery/BatterySwelling.cpp
    src/battery/BatteryIdShift.cpp
)

# 빌드 커밋 헤더 — 짓기마다 git HEAD 를 읽어 바뀌었을 때만 쓴다(레시피 source.deck_by · 사용자 결정 12-19 RB 검토 Q8)
add_custom_target(kooremapper_build_commit
    COMMAND ${CMAKE_COMMAND} -DSRC=${CMAKE_SOURCE_DIR} -DOUT=${CMAKE_BINARY_DIR}/generated/BuildCommit.h
            -P ${CMAKE_SOURCE_DIR}/cmake/BuildCommit.cmake
    BYPRODUCTS ${CMAKE_BINARY_DIR}/generated/BuildCommit.h
    VERBATIM)

# Main executable
add_executable(KooRemapper src/main.cpp src/cli/BuildInfo.cpp ${COMMAND_SOURCES})
target_include_directories(KooRemapper PRIVATE ${CMAKE_SOURCE_DIR}/src ${CMAKE_BINARY_DIR}/generated)
target_link_libraries(KooRemapper PRIVATE kooremapper_lib)
add_dependencies(KooRemapper kooremapper_build_commit)
if(MSVC)
    target_compile_definitions(KooRemapper PRIVATE _USE_MATH_DEFINES)
endif()

# Install targets
install(TARGETS KooRemapper DESTINATION bin)

# ============================================================
# Platform backend integration (opt-in; ZERO impact when unset)
# ------------------------------------------------------------
# When -DKOOREMAPPER_PLATFORM_BIN=<dir> is passed, the freshly built
# binary and its runtime material DB are copied into that directory
# after every build, so the FastAPI backend always runs the current
# binary. Leaving the cache var empty (the default) makes this a no-op,
# so existing build/CI workflows are completely unaffected.
#   cmake -DKOOREMAPPER_PLATFORM_BIN=$PWD/platform/backend/bin -S . -B build/linux
# ============================================================
set(KOOREMAPPER_PLATFORM_BIN "" CACHE PATH
    "If set, copy the built KooRemapper binary + materials/ here for the FastAPI backend")
if(KOOREMAPPER_PLATFORM_BIN)
    add_custom_command(TARGET KooRemapper POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E make_directory "${KOOREMAPPER_PLATFORM_BIN}"
        COMMAND ${CMAKE_COMMAND} -E copy
            "$<TARGET_FILE:KooRemapper>"
            "${KOOREMAPPER_PLATFORM_BIN}/$<TARGET_FILE_NAME:KooRemapper>"
        COMMAND ${CMAKE_COMMAND} -E copy_directory
            "${CMAKE_SOURCE_DIR}/dist/materials"
            "${KOOREMAPPER_PLATFORM_BIN}/materials"
        COMMENT "Copying KooRemapper binary + materials -> ${KOOREMAPPER_PLATFORM_BIN}"
        VERBATIM)
    # ⚠ 이 복사는 **배포용 자리**를 덮어쓴다. 호스트 glibc 가 컨테이너보다 신형이면 그 순간
    # 그 바이너리는 컨테이너에서 실행 자체가 안 된다 — 09-24 와 09-25 에 두 번, 두 번 다
    # 아무 말 없이 일어났다. 빌드를 실패시키지는 않는다(순수 CLI 개발은 호스트 빌드로 해도
    # 된다). 진짜 관문은 게시 쪽이다 — 여기서는 **시끄럽게 말하기만** 한다.
    if(UNIX)
        add_custom_command(TARGET KooRemapper POST_BUILD
            COMMAND "${CMAKE_SOURCE_DIR}/scripts/warn_platform_bin_glibc.sh"
                    "${KOOREMAPPER_PLATFORM_BIN}/$<TARGET_FILE_NAME:KooRemapper>" "2.35"
            VERBATIM)
    endif()
endif()

# ============================================================
# Testing
# ============================================================
option(BUILD_TESTS "Build test suite" ON)

if(BUILD_TESTS)
    enable_testing()

    # Test executable
    # 세트 해석 정본(`set_members.cpp`)은 의존이 없는 순수 함수라 명령 소스지만 시험에 직접 넣는다.
    add_executable(KooRemapper_tests tests/test_main.cpp src/commands/set_members.cpp src/commands/contact_helpers.cpp
                   src/battery/BatteryIdShift.cpp src/commands/deck_recipe.cpp)
    target_link_libraries(KooRemapper_tests PRIVATE kooremapper_lib)
    target_include_directories(KooRemapper_tests PRIVATE ${CMAKE_SOURCE_DIR}/tests ${CMAKE_SOURCE_DIR}/src)

    # Define M_PI for MSVC
    if(MSVC)
        target_compile_definitions(KooRemapper_tests PRIVATE _USE_MATH_DEFINES)
    endif()

    # Register test
    add_test(NAME KooRemapper_tests COMMAND KooRemapper_tests)

    message(STATUS "Tests: Enabled")
endif()

# Print configuration summary
message(STATUS "")
message(STATUS "KooRemapper Configuration Summary")
message(STATUS "==================================")
message(STATUS "Version: ${PROJECT_VERSION}")
message(STATUS "Platform: ${CMAKE_SYSTEM_NAME}")
message(STATUS "Compiler: ${CMAKE_CXX_COMPILER_ID} ${CMAKE_CXX_COMPILER_VERSION}")
message(STATUS "Build type: ${CMAKE_BUILD_TYPE}")
message(STATUS "")
