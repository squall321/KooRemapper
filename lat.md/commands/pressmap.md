# pressmap — press layers into their seat, write initial stress (§56)

Source: [pressmap.cpp](../../src/commands/pressmap.cpp), [pressmap_solve.cpp](../../src/commands/pressmap_solve.cpp), [Prestress.cpp](../../src/parser/Prestress.cpp)
Manual: [`KooRemapper_Manual.md`](../../docs/KooRemapper_Manual.md) §56

## Synopsis

```
KooRemapper pressmap <config.yaml>
```

## What it does

CAD draws foam and tape at their free thickness, overlapping the hard parts. This op presses each layer to the local seat height and writes the matching pressure.

1. [pressmap.cpp](../../src/commands/pressmap.cpp) reads the YAML tree ([YamlTree.h](../../include/util/YamlTree.h)), the deck with its include closure, the compression curves and the optional `setinstall/1` bundle ([ZipRead.cpp](../../src/util/ZipRead.cpp)).
2. `pressmap::solve` builds through-thickness node columns per layer (`columnsOf`, shells use `shellStations`), finds the seat per column by ray casting on the hard faces (or from `columns.csv`), and settles the layer order.
3. One pressure per column: `Σ t·ε(p) = Σ t − H`. Nodes move only along their column; ids stay.
4. Checks: limits, shared nodes, scaled Jacobian, remaining overlap.
5. Stress `−p n⊗n` goes to `*INITIAL_STRESS_SOLID` with the integration points of the element formulation, or the free coordinates go to `*INITIAL_FOAM_REFERENCE_GEOMETRY` and the material's REF cell is switched on.
6. The manifest `prestress.manifest/1` is written and checked with the same function [[commands/prestressgate#prestressgate — is the prestress still valid (§57)]] uses.

`drawn: installed` keeps the deck mesh and also writes the inflated free mesh.

## Key references

- [[modules/parser#Module: src/parser/]]
- [[commands/squeeze#squeeze — interference-fit compression + reverse prestress (§7)]] — one ratio per part; pressmap shares no code with it

## Gotchas

- Compression is negative here. The sign is pinned by `test_pressmap.py` A and B.
- Exit codes 0 to 5 mean different things (manual §56.8). Refusals go to stderr as `[ERROR]` lines.
- Thickness and height are measured normal to the face; nodes move along the column direction, so a slanted column divides by the cosine.
- A gap column is not pressed. A layer drawn into the hard face there is only pushed out of it.
- One-point solids get one stress row, fully integrated ones eight, wedges and tets by their own rule (`prestress::solidPoints`). An unknown formulation is refused.
- The material fingerprint covers the `*MAT` card text, not the `*DEFINE_CURVE` it names.
- `verified: false` is always written: nobody has compared the law in the YAML with the material card in a solver.
