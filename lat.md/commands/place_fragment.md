# place_fragment — part-app fragment into a part's place (§55)

Source: [place_fragment.cpp](../../src/commands/place_fragment.cpp), [FragmentCards.cpp](../../src/parser/FragmentCards.cpp), [CardIds.cpp](../../src/parser/CardIds.cpp), [PartCards.cpp](../../src/parser/PartCards.cpp)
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
4. Per id category, keep the fragment's numbers when none collides, else shift the whole category above the deck's largest. [RangeSets.cpp](../../src/parser/RangeSets.cpp) lists the deck's id-range sets; new ids stay out of a range that holds no vacated id. Node, element and (on first placement) part ids a card names without a definition are avoided too: the card would otherwise catch the new fragment.
5. Units (both keys or neither), rotation about the fragment origin, then `at` or `align`.
6. `ModelAssembler::processPlacedReferences` moves part references to the new PIDs; what cannot be moved follows `pid_refs`.
7. Run the reference checks `info` uses on input and result; new findings stop the run.

`target_fragment: <name>` replaces a fragment this op placed earlier. The marker comments around the inserted cards bound the block; a JSON comment line after the start marker records origin, rotation, units, box, three probe nodes, card counts and a hash per keyword. The whole block goes, and omitted position / angle / units come from the record.

Parts, sections, materials, sets and curves with the same title and type keep their old ids (`Placement::keep`, keyed by category and set kind; `PlacedRefs::kept`), so outside cards stay valid untouched. Set ids are one namespace per set kind. `cardids::references` lists what the cards outside the block use; an id that would dangle stops the run and names what the revision offers. The row-to-part table is shared with the OpenRadioss export ([openradioss_refs.inc](../../src/export/rules/openradioss_refs.inc)).

With `pid_refs: strict` an unmovable reference means nothing is written (rc 1). With `warn` dead members leave sets, and cards whose meaning would change keep the dead id with a warning.

[PartRefCards.cpp](../../src/assembly/PartRefCards.cpp) knows the part-id cell of every stacked row; the other PID-vacating ops use it only for their existing keyword table.

## Key references

- [[modules/parser#Module: src/parser/]]
- [[modules/assembly#Module: src/assembly/]]
- [[commands/restack#restack — layer restacking (§12)]] — the other op that vacates a PID

## Gotchas

- Initial stress cards are in the global frame (Vol_I), so a rotated fragment rotates the tensor.
- The recorded position is reused only while the three probe nodes still sit where they were recorded. A box check alone misses a half turn.
- Cards a person added between the markers stop the run: they would go with the block.
- Same-title parts whose count changed stop the run when a card names only some of them.
- When no title matches, only places that named every old part move; a place naming some of them stops the run.
- A part that was rigid and is not any more stops the run while a rigid-only card names it (`PlacedRefs::softened`).
- The per-keyword hash tells which cards were edited after placing. Those edits are lost with the block, so a warning names them.
- An outside number that dangled before and now hits a new id is reported: the new fragment would otherwise catch it silently.
- [CardIds.cpp](../../src/parser/CardIds.cpp) is a table of id cells read from the manual. A card missing there only gets a "same number" note.
- `*INITIAL_STRESS_TSHELL` card 1 has five fields (LARGE is the fifth), unlike the shell card.
- `*PART_COMPOSITE_TSHELL` layer thicknesses are scaled to the element, so box and mass come from the element.
- A structural `*MAT` whose fields are unknown is renumbered only; it stops the run when it would have to turn, change units, follow a shifted curve, or move an AOPT 1/4 reference point.
- An unread include (missing file, `*INCLUDE_TRANSFORM`) stops the run: its ids could collide and its references to the vacated part stay unseen.
- An undefined id is skipped only on collision (`Used::spot`). It must not raise the category maximum: a stray 99999999 would push every new id out of an I8 field.
- `&name` ids are resolved through `wholeParams`. An expression or a name with differing definitions has no known value, so its line is listed as `maybe`, not guessed.
- An include with its own `*KEYWORD` is read at its own width; otherwise it inherits the main deck's.
- The manual's card tables leave a blank cell as a line holding one space. Text extraction that drops it shifts every later cell by one; check cell positions against the default row.
- The report's `ids.<category>.shift` is `null` when every number of that category was inherited: nothing was added to them.
- `*PART_MOVE` has an I8 first field followed by three E16 fields, unlike the other 10-column cards.
