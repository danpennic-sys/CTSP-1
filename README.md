# CTSP/1

Canonical serialization for a JSON subset, frozen v1, with real conformance vectors run by two independent implementations.

**Bytes are truth. Nothing is silently normalized, repaired, or inferred.**

- `CORE-NONE` (required core): byte-exact. No Unicode normalization, ever. Composed `café` and decomposed `café` are different strings with different digests.
- `PROFILE-NFC` (optional, depends on the core): NFC-normalize every string before checking, sorting, and serializing. The same two spellings collapse to one.

The profile is selected by the caller, by name, only. Never inferred from input, locale, or runtime. Full rules: [SPEC.md](SPEC.md).

## Run the vectors

Python (standard library only):

```sh
python3 harness/python/run_vectors.py
```

Node (standard library only):

```sh
node harness/node/run_vectors.mjs ../../vectors
```

Go (standard library only; NFC implemented over frozen Unicode 15.0.0
tables in `harness/go/`, because Go's standard library has none):

```sh
cd harness/go && go run . ../../vectors
```

Both print PASS/FAIL per vector and exit nonzero on any failure.
16 vectors: 8 CORE-NONE + 8 PROFILE-NFC, including rejection cases
(floats, duplicate keys, lone surrogates, `-0`) that must be refused,
not repaired.

## Status

Frozen serialization v1 (December 13, 2026). Vectors are real and
computed — every expected digest was produced by running the
canonicalizer, and both harnesses verify them independently.
Not RFC 8785 conformance, not a signature scheme; see non-claims in
[SPEC.md](SPEC.md).

## License

Dual-licensed under the **MIT License OR the Apache License, Version
2.0**, at your option. This dual license is mandatory for this
repository. Full texts: [LICENSE-MIT](LICENSE-MIT) and
[LICENSE-APACHE](LICENSE-APACHE).

Copyright 2026 Operator Pages LLC / Daniel Pennick.

## Links

- Site: [Operator Pages](https://muse-operator-pages.github.io/)
- Mirror: [muse-operator-pages/operator-pages-mirror](https://github.com/muse-operator-pages/operator-pages-mirror)
