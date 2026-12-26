# Display Bent Prestress

Compute initial stress on a detail flat mesh by mapping it onto a 3D bent
reference shape.

## Inputs (you provide these)

| File | Content |
|------|---------|
| `simple_bent_display.k` | 3D HEX8 reference geometry of the bent shape |
| `detail_flat_display.k` | 3D HEX8 fine flat mesh **with** `*MAT_*` + `*PART` + `*SECTION_SOLID` |

## Outputs

| File | Content |
|------|---------|
| `detail_bent_display.k` | bent mesh + detail_flat's material/part/section + `*INCLUDE detail_bent_display.dynain` |
| `detail_bent_display.dynain` | `*INITIAL_STRESS_SOLID` from Kirchhoff plate prestress |

The output deck is self-contained — feed `detail_bent_display.k` directly to LS-DYNA.

## Two ways to run

### Path A — single YAML (`assemble`, default)

`replace` op accepts a 3D HEX8 reference directly via the `simple_bent:` key.
KooRemapper auto-extracts the top free-face shell in memory, maps detail_flat
onto it, and computes prestress — all in one pass. The bottom (z = 0) of
detail_flat lies on that top face, so the detail sits on the reference solid.

```bash
run.bat              # Windows
./run.sh             # Linux / macOS
```

Underlying YAML: [`prestress.yaml`](prestress.yaml)
```yaml
base_model: detail_flat_display.k
output: detail_bent_display

operations:
  - type: replace
    target_pid: 1
    detail_flat: detail_flat_display.k
    simple_bent: simple_bent_display.k   # 3D HEX8 directly
    prestress: true
```

### Path B — standalone 2-command chain (`map` + `prestress`)

The classic path, no assemble involved. Here the detail fills the space of the
reference solid itself instead of lying on its top face.

```bash
run_standalone.bat   # Windows
./run_standalone.sh  # Linux / macOS
```

Under the hood:
```bash
KooRemapper map       simple_bent_display.k detail_flat_display.k detail_bent_map.k
KooRemapper prestress detail_flat_display.k detail_bent_map.k     detail_bent_display.dynain
```
`prestress` also writes the deck that goes with the dynain — `detail_bent_display.k`, the bent mesh plus
`*INCLUDE detail_bent_display.dynain`. The mapped mesh therefore needs a name of its own (`detail_bent_map.k`, an
intermediate file); with the same name `prestress` stops instead of overwriting its input.

Both paths write the same file names, but not the same shape: the panels sit one
reference thickness apart (see above), so their radii and stresses differ. If the flat
length of the detail differs from the length of the face it is mapped to, path A says
so in a `[WARN] replace: 정합이 디테일을 늘렸습니다` line; the difference goes into the stress.

## What happens inside (Path A)

1. `assemble` loads `detail_flat_display.k` as base_model. Its
   `*MAT_*`/`*PART`/`*SECTION_SOLID` cards (plus any `*CONTROL_*`,
   `*BOUNDARY_*`, `*INCLUDE`) are held in `rawLines_`.
2. The `replace` op sees `simple_bent:`. It loads
   `simple_bent_display.k` as a 3D mesh, walks every HEX8 face,
   keeps only those that appear in exactly one element (free faces),
   filters to the top side by outward normal, and builds an in-memory
   `ShellMesh` from them. If that shell is not one connected sheet the
   op stops with an error.
3. `ShellMapper` consumes that shell, builds the parametric bent-shell
   map, projects `detail_flat_display.k`'s nodes onto it, and produces
   the bent mesh. With `prestress: true` it also runs Kirchhoff plate
   prestress and accumulates the per-element stress tensors.
4. `writeOutput` emits the bent geometry into the surviving rawLines_
   (so MAT/PART/SECTION pass through verbatim) and writes the
   accumulated stresses to `detail_bent_display.dynain` as
   `*INITIAL_STRESS_SOLID`.

## Variants

### Multi-layer panel (display stack)

`replace` puts the whole detail file in place of one part. Do not list one
`replace` per PID with the same multi-PID file — that writes the whole stack
once per PID, on top of itself. Two ways work:

- **Path B** takes the stack as it is. Every PID stays, and neighbouring layers
  keep sharing their interface nodes.
- **Path A** needs one detail file per layer, each at its own z range. The layers
  get their own nodes, so they are no longer joined — add a tied contact.
  ```yaml
  operations:
    - type: replace
      target_pid: 1
      detail_flat: layer1_flat.k
      simple_bent: simple_bent_display.k
      prestress: true
    - type: replace
      target_pid: 2
      detail_flat: layer2_flat.k
      simple_bent: simple_bent_display.k
      prestress: true
  ```

### Embed dynain inline (single file output)

Add `dynain_embed: true` at the top of `prestress.yaml` — skips the
separate `.dynain` and inlines `*INITIAL_STRESS_SOLID` directly into the
`.k` output.

### Material override (when detail_flat has no MAT cards)

```yaml
material:
  E:  70000
  nu: 0.33
```

This is used for stress calculation only — the output still inherits
whatever `*MAT_*` cards exist in base_model.

### Pre-extracted shell (legacy, mutually exclusive with `simple_bent:`)

```bash
KooRemapper extract-surface simple_bent_display.k bent_shell.k --face top --output-pid 1001 --thickness 0.5
```
`--output-pid` must be a PID the solid deck does not use yet and `--thickness` is required — the shell part is
written with its own `*PART` and `*SECTION_SHELL` (since 2026-11-22).
Then in YAML:
```yaml
shell_bent: bent_shell.k         # instead of simple_bent:
```
Useful if you want to inspect or hand-edit the shell before mapping.

## Troubleshooting

- **"X nodes could not be mapped (outside shell domain)"** — detail_flat's
  XY extent reaches outside the projected shell. Trim detail_flat or use
  a wider simple_bent. A small percentage is usually harmless.
- **"only N/8 corner nodes found"** — the 3D bent reference's
  StructuredGridIndexer collapsed two axes. Fixed in commit `e15dbea`
  (REQ-003). If it still happens, the mesh may be too irregular to be
  treated as structured.
- **All-zero stress in the dynain** — base_model lacks `*MAT_*` cards.
  Check the console: `Part 1 -> Material 1: E=..., nu=...` confirms
  the material was found. Add `material:` override in the YAML if needed.
- **"셸 요소 N 개 가운데 M 개만 펼쳤다"** (exit 1) — the top face of the reference is
  not one sheet connected by edges: it has separate pieces, or nodes along a seam are
  not merged. A tet reference (or wedges in several layers) stops here too; extract the shell with
  `extract-surface` and give it as `shell_bent:`.
- **`replace cannot use both shell_bent and simple_bent`** — pick one.
  `simple_bent:` is the newer single-step path.

## Cleanup

```bash
run.bat clean
run_standalone.bat clean
```
