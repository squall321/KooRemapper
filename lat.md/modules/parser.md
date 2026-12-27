# Module: src/parser/

LS-DYNA keyword file I/O. The parser is **streaming + line-preserving**: known
keywords parse into typed structs (`Mesh`, `ShellMesh`, MAT tables, …); unknown
keywords are kept in a `rawLines_` buffer for verbatim emit.

## Components

| File | Role |
|------|------|
| [KFileReader.cpp](../../src/parser/KFileReader.cpp) | reads `.k` → mesh + section/material tables + raw lines |
| [KFileWriter.cpp](../../src/parser/KFileWriter.cpp) | writes `.k` (with `useMappedPositions` flag) |
| [DynainWriter.cpp](../../src/parser/DynainWriter.cpp) | emits `*INITIAL_STRESS_SOLID` dynain |
| [ShellReader.cpp](../../src/parser/ShellReader.cpp) | shell-specific parsing helpers |
| [ElemRefScan.cpp](../../src/parser/ElemRefScan.cpp) | cards pointing at removed elements (canonical IdRefs, per element family, main deck + includes) — tetremesh warn · meshfix / refine refuse |
| [PartCards.cpp](../../src/parser/PartCards.cpp) | walks `*PART` / `*PART_COMPOSITE…`, material densities, layer stacks, per-part box and mass (shell thickness and NLOC counted) — modelmeta · place_fragment |
| [FragmentCards.cpp](../../src/parser/FragmentCards.cpp) | closed list of cards an app fragment may hold; one text schema per card row (id category · reference · unit dimension · point / vector / tensor) drives renumber, unit conversion and rotation — [[commands/place_fragment#place_fragment — part-app fragment into a part's place (§55)]] |
| [CardIds.cpp](../../src/parser/CardIds.cpp) | which cards define a set / curve / section / material / hourglass / thermal id (with its title), and which cells use one — place_fragment checks the cards outside a replaced fragment |
| [FoamReference.cpp](../../src/parser/FoamReference.cpp) | keeps `*INITIAL_FOAM_REFERENCE_GEOMETRY` in step with the mesh: rigid moves carry the rows, new nodes get interpolated rows, anything else is counted and warned (manual §55.7) |
| [Prestress.cpp](../../src/parser/Prestress.cpp) | deck view with its include files, material and mesh fingerprints, integration points per solid formulation, the prestress manifest check, `setinstall/1` bundle reading — pressmap · prestressgate |

## Tokenization

- `tokenizeFixed(line, 10)` — 10-char fixed-width fields, used for `*MAT_*` cards.
- For node/element IDs, use `parseNodeIdFromLine` from [[modules/assembly#Module: src/assembly/]] — field
  widths vary (8 or 10) across keyword variants.
- `*PART` always has a title line preceding the data line — even without
  `_TITLE` suffix. Skip the title line as non-comment-non-data.

## Material/section tables

The reader populates:
- per-PID material/section indirection.
- `*SECTION_SOLID` ELFORM → `solidSectionElforms_` map (in [[modules/assembly#Module: src/assembly/]]).
- `*SECTION_SHELL` ELFORM + T1 thickness → `shellSectionElforms_`.

YAML `shell_thickness` overrides the K-file `*SECTION_SHELL` value where present.

## Dynain output

`*INITIAL_STRESS_SOLID` (8-int point integration). For shells,
`*INITIAL_STRESS_SHELL` uses `NPLANE=1, NTHICK=2, T=-1/+1`.

See [[lsdyna/initial#LS-DYNA INITIAL cards in KooRemapper]] for format and [[commands/prestress#prestress — reference → deformed strain/stress + dynain (§6)]] for emission rules.

## Format pitfalls

- `*MAT_ELASTIC` fields are 10-char fixed-width. `7.8500e-09` is 10 chars but a
  separator space breaks alignment — use `  7.85E-09` (10-char padded form).
- PART title lines: `$# comment` is *skipped as comment*. Use a plain string
  ("Inner block") as title.
