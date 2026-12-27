# prestressgate — is the prestress still valid (§57)

Source: [prestressgate.cpp](../../src/commands/prestressgate.cpp), [Prestress.cpp](../../src/parser/Prestress.cpp)
Manual: [`KooRemapper_Manual.md`](../../docs/KooRemapper_Manual.md) §57

## Synopsis

```
KooRemapper prestressgate <config.yaml>
```

## What it does

Reads the run deck with its includes and the manifest a prestress op wrote, and compares them. The deck is never changed. Exit 0 when they agree, 5 when something blocks, 1 when the input cannot be read.

`prestress::check` in [Prestress.cpp](../../src/parser/Prestress.cpp) does the work: element counts per part, stress written twice, stress together with reference geometry, integration point count, material card fingerprint, mesh fingerprint (1e-6 mm), bundle fingerprint, missing assumptions.

## Key references

- [[commands/pressmap#pressmap — press layers into their seat, write initial stress (§56)]] — writes the manifest
- [[modules/parser#Module: src/parser/]]

## Gotchas

- `*INITIAL_STRESS_SOLID_SET` rows cannot be tied to elements; they only give a warning.
- When the element count differs, the mesh fingerprint is not compared: the element set itself differs.
- An edited stress value keeps the counts. The file fingerprint notices it, as a warning only.
