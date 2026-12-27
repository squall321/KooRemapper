# statetransfer — settled state into the drop deck (§58)

Source: [statetransfer.cpp](../../src/commands/statetransfer.cpp), [relax_kit.cpp](../../src/commands/relax_kit.cpp)
Manual: [`KooRemapper_Manual.md`](../../docs/KooRemapper_Manual.md) §58

## Synopsis

```
KooRemapper statetransfer <config.yaml>
```

## What it does

Takes coordinates, stress with history variables, and foam reference rows of the listed parts from a dynain and writes them into a deck by node and element number.

1. Read deck and dynain as written, by column.
2. Decide per part: stress, or reference geometry when every element has its rows. A mix within one part is refused.
3. Match elements by number, part and nodes. Refuse missing partners unless `unmatched: allow`.
4. Change only the coordinate cells of `*NODE`, drop the old stress cards of those elements, add the new ones before `*END`.
5. Read the result back and compare; replace the output only when it matches.

## Key references

- [[commands/relaxjudge#relaxjudge — did the relaxation settle (§57)]] comes before it.
- [[modules/parser#Module: src/parser/]]

## Gotchas

- New cards go before the first `*END`; text after it is copied as it was.
- `readAsWritten` does not read materials, so rigid parts are found with `rigidMids`.
- A rotation turns the stress tensor too. History variables may hold tensors whose layout depends on the material, so a rotated card with them is refused unless `history: keep`.
- `*INITIAL_STRESS_SOLID_SET` in the deck is refused: which elements would change is not known.
- How many cards the solver accepted is not known here; `read_by_solver` stays null.
