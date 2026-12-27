# relaxbundle — cut the small deck for a relaxation run (§58)

Source: [relaxbundle.cpp](../../src/commands/relaxbundle.cpp), [relax_kit.cpp](../../src/commands/relax_kit.cpp)
Manual: [`KooRemapper_Manual.md`](../../docs/KooRemapper_Manual.md) §58

## Synopsis

```
KooRemapper relaxbundle <config.yaml>
```

## What it does

Cuts pressed parts and their neighbours out of a full deck into `bundle.k`, with a record in `bundle.json`. It does not solve. [[commands/relax#relax — Dynamic Relaxation setup (§31)]] is a different op: it inserts or strips relaxation cards in a whole deck.

1. Read the deck flattened, with parameters resolved.
2. Grow rings from `core`: shared nodes, constraints, tied contacts, faces within `neighbors.gap` that overlap by area (`auto` = min(0.05, 0.3 × thinnest layer around the core), so a part behind a thin tape does not count).
3. Sort every contact: both sides inside is kept, a tied contact between core and neighbour becomes sliding, the rest is dropped with a reason.
4. Fix the cut: nodes shared with removed parts, nodes of cut constraints, the outer face of the last ring, rigid parts through `*MAT_RIGID`.
5. Stop (exit 4) on a part that nothing joins, touches or fixes.
6. Keep original lines by a line mask, add solver cards, read the result back and compare.

## Key references

- [[commands/relaxjudge#relaxjudge — did the relaxation settle (§59)]] reads `bundle.json`.
- [[commands/statetransfer#statetransfer — settled state into the drop deck (§60)]] carries the result back.
- [[modules/parser#Module: src/parser/]]

## Gotchas

- `*CONTROL_IMPLICIT_STABILIZATION` removes its springs only at TEND, so TEND is half the end time and a `DTMAX` curve makes the solver land on it.
- Explicit relaxation uses IDRFLG -1; without it the history files hold nothing from the relaxation phase.
- `ct_existingContacts` counts only contacts that hold two sides. Force transducers and `*CONTACT_ADD_*` cards are listed as dropped.
- A contact without an id gets one, because `rcforc` numbers it by order and the order changes in the bundle.
- Not run with LS-DYNA yet (2026-12-27).
