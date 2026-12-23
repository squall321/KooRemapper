#pragma once
// =============================================================
// merge.h — KooRemapper merge command
// =============================================================
// Merge multiple stacked solid layers into one homogenized layer.
// Supports Voigt/Reuss/VRH rule-of-mixtures for material properties.
//
// Materials and *MAT_ADD_THERMAL_EXPANSION: include/assembly/MergeMaterial.h (shared with assemble).
//
// CTE: mixed via volume-weighted average if MAT_ADD_THERMAL_EXPANSION present.
//
// Usage:
//   KooRemapper merge config.yaml
//
// YAML:
//   model: input.k
//   output: merged.k
//   direction: z              # stacking direction (x/y/z, default z)
//   method: vrh               # voigt / reuss / vrh (default)
//   merge:
//     - pids: [1, 2, 3]
//       name: "Homogenized_Stack_A"
//     - pids: [4, 5]
//       name: "Stack_B"
// =============================================================

#include "cli/ConsoleOutput.h"
#include <string>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]

// strictNoWrite — 명령줄 `--strict-no-write`(YAML `strict_no_write: true` 와 같다)
int runMerge(const std::string& yamlFile,
             KooRemapper::ConsoleOutput& console, bool strictNoWrite = false);
