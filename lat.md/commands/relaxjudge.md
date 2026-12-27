# relaxjudge — did the relaxation settle (§57)

Source: [relaxjudge.cpp](../../src/commands/relaxjudge.cpp), [relax_kit.cpp](../../src/commands/relax_kit.cpp)
Manual: [`KooRemapper_Manual.md`](../../docs/KooRemapper_Manual.md) §57

## Synopsis

```
KooRemapper relaxjudge <config.yaml>
```

## What it does

Reads the solver's text output in a folder and gives pass (0), fail (5) or undetermined (3). Missing output is never a pass.

Checks: why the run ended, kinetic over internal energy, a rebound of the distortional kinetic energy, node movement and contact force change over the last 20 %, and with a manifest the pressure and thickness against the pressing step.

## Key references

- [[commands/relaxbundle#relaxbundle — cut the small deck for a relaxation run (§56)]] writes the deck and the `bundle.json` it reads.
- [[commands/statetransfer#statetransfer — settled state into the drop deck (§58)]] is the next step.

## Gotchas

- `relax` holds one row per check: current and peak distortional energy, their ratio, total. Its last ratio against the tolerance tells convergence from a time stop.
- A normal termination line appears in both cases.
- History time restarts after dynamic relaxation, so the series is split where time falls back.
- `matsum` kinetic energy includes rigid motion; it is taken off with the momentum before looking for a rebound.
- `binout` and `d3plot` are not read. A folder with only `binout` is undetermined.
- `slave` / `master` in old `rcforc` files and the error termination text are assumed spellings.
