# place_fragment — part-app fragment into a part's place (§55)

Source: [place_fragment.cpp](../../src/commands/place_fragment.cpp), [FragmentCards.cpp](../../src/parser/FragmentCards.cpp), [PartCards.cpp](../../src/parser/PartCards.cpp)
Manual: [`KooRemapper_Manual.md`](../../docs/KooRemapper_Manual.md) §55

## Synopsis

```
KooRemapper place_fragment <config.yaml>
```

## What it does

Takes a deck fragment a part app exported (ThermalForge, MagneticsForge, PackageForge, PCBForge) and writes its cards inline into a deck, in place of a target part.

1. Read the deck with its include closure and the fragment (one file, or two through `fragment_extra`).
2. Refuse any fragment card outside the closed list, by name.
3. Vacate the target: elements, `*PART`, nodes nobody else uses. Nodes shared with a neighbour stay and are reported.
4. Per id category, keep the fragment's numbers when none collides, else shift the whole category above the deck's largest.
5. Units (both keys or neither), rotation about the fragment origin, then `at` or `align`.
6. `ModelAssembler::processPlacedReferences` moves part references to the new PIDs; what cannot be moved follows `pid_refs`.
7. Run the reference checks `info` uses on input and result; new findings stop the run.

With `pid_refs: strict` an unmovable reference means nothing is written (rc 1).

## Key references

- [[modules/parser#Module: src/parser/]]
- [[modules/assembly#Module: src/assembly/]]
- [[commands/restack#restack — layer restacking (§12)]] — the other op that vacates a PID

## Gotchas

- Initial stress cards are in the global frame (Vol_I), so a rotated fragment rotates the tensor.
- `*PART_COMPOSITE_TSHELL` layer thicknesses are scaled to the element, so box and mass come from the element.
- A structural `*MAT` whose fields are unknown is renumbered only; it stops the run when it would have to turn, change units or follow a shifted curve.
