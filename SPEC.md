# CTSP/1 — Canonical Serialization, Frozen v1

Status: **frozen serialization v1**, December 13, 2026. Operator Pages LLC.
Vectors in `vectors/` are real, computed, and verified locally by two
independent implementations (Python and Go, standard library only).
CI workflow is prepared but has not run in the public repo yet
(README-only as of 2026-12-16; upload blocked).

CTSP/1 answers one question: given the same logical JSON value, what are
the exact bytes, and what is their SHA-256? Bytes are truth. Nothing is
silently normalized, repaired, or inferred.

## Profiles

| Profile | Required | Unicode normalization |
|---|---|---|
| `CORE-NONE` | yes — the core | **none, ever.** Byte-exact. |
| `PROFILE-NFC` | optional, depends on CORE-NONE | NFC, applied to every string (keys and values) before duplicate checking, sorting, and serialization |

Rules that do not bend:

- The profile is selected by the caller, explicitly, by name. It is
  **never inferred** from the input, the locale, the runtime, or library
  defaults.
- Passing `PROFILE-NFC` never substitutes for passing `CORE-NONE`.
  Claims are scoped: "CTSP/1 CORE-NONE" and
  "CTSP/1 CORE-NONE + PROFILE-NFC" are different claims.
- Unicode version is frozen at **15.0.0** for PROFILE-NFC. A Unicode
  version change is a spec revision, not a library upgrade.

## Input: the JSON subset

Input is exact JSON text, UTF-8, no BOM. Accepted values, recursively:

- object (string keys), array, string, **integer**, `true`, `false`, `null`
- Nesting depth at most 512.

Rejected — never repaired, never rounded, never merged:

- Non-integer numbers: fractions, exponents, `NaN`, `Infinity`
  (`1.5`, `1e3`, `2.0` are all rejected; write integers as integers)
- Integer literals with leading zeros (`01`), and `-0`
- Duplicate object keys — including keys that become duplicates only
  after NFC normalization under PROFILE-NFC
- Lone surrogates (`\ud800` without its pair), invalid escapes,
  unescaped control characters in strings
- Invalid UTF-8, UTF-8 BOM, trailing data after the top-level value,
  comments, single-quoted strings, unquoted keys

Integers are arbitrary precision. The exact literal is preserved
(`123456789012345678901234567890` round-trips byte for byte); no
implementation may route them through a float.

## Canonical serialization

Given a value in the subset and an explicit profile, canonical bytes are:

1. **Normalize (PROFILE-NFC only).** Apply NFC (Unicode 15.0.0) to every
   string, keys and values. Under CORE-NONE this step does not exist:
   composed `café` (U+00E9) and decomposed `café` (e + U+0301) are
   different strings and stay different.
2. **Objects:** keys sorted by the **UTF-8 bytes** of the (possibly
   normalized) key, lexicographic byte order. That is code point order —
   not locale order, not UTF-16 code unit order. Duplicate keys after
   step 1 are rejected. Serialized as `{"key":value,...}`.
3. **Arrays:** order preserved exactly. Serialized as `[value,...]`.
4. **Strings:** double-quoted. Escaped, and only these:
   `"` → `\"`, `\` → `\\`, U+0008 → `\b`, U+0009 → `\t`, U+000A → `\n`,
   U+000C → `\f`, U+000D → `\r`, other control characters below U+0020 →
   `\u00xx` with lowercase hex. Everything else — including `/`, DEL,
   and all non-ASCII — is emitted raw.
5. **Integers:** the exact literal. **Literals:** `true`, `false`, `null`.
6. **No whitespace anywhere.** The output is encoded as UTF-8.

## Digest

`SHA-256(canonical bytes)`, lowercase hex. That is the whole digest
definition. No prefix, no domain separator, no salt in v1.

## Worked example

Input (CORE-NONE): `{ "word": "café" }` with composed é (U+00E9)

Canonical bytes (hex): `7b22776f7264223a22636166c3a9227d`
SHA-256: `53d99aaba44d80c5f8ae784bccd5927c817523d828b55e174b6b2d6a69aafd7b`

The decomposed spelling (e + U+0301) under CORE-NONE has different
canonical bytes and a different digest (`vectors/core-none/VEC-003.json`).
Under PROFILE-NFC both spellings collapse to the composed form
(`vectors/profile-nfc/VEC-001.json`). Same inputs, opposite verdicts,
selected only by the named profile. That boundary is the point of CTSP/1.

## Vectors

`vectors/core-none/VEC-001..008.json` and
`vectors/profile-nfc/VEC-001..008.json`. Each vector names its profile,
gives exact input JSON text per case, the expected canonical bytes
(hex and UTF-8), the expected SHA-256, `equal` / `not_equal` assertions
between cases, and rejection cases (`expected_error`) that must be
refused, not repaired.

Vectors are frozen. Changing a vector is a spec change and must be
reviewed like one. `tools/generate_vectors.py` regenerates them with
real computed digests; it exists for deliberate revisions, not routine use.

## Implementations

- `harness/python/` — Python 3 standard library only.
  `python3 harness/python/run_vectors.py`
- `harness/go/` — Go standard library only, independent parser and
  serializer. Go's standard library has no Unicode normalization, so
  NFC is implemented in `nfc.go` over frozen Unicode 15.0.0 tables
  (`nfc_tables.go`, generated by `tools/generate_nfc_tables.py`).
  `go run ./harness/go vectors`

Both print PASS/FAIL per vector and exit nonzero on any failure.
`.github/workflows/ctsp1.yml` runs both on every push and pull request.

## Non-claims

- Not RFC 8785 (JCS) conformance. CTSP/1 deliberately differs: integers
  only, UTF-8 byte key order instead of UTF-16, no float serialization.
- Not a signature scheme. A digest proves bytes match; it does not prove
  who produced them.
- PROFILE-NFC is not case folding, trimming, or compatibility
  normalization. `A` ≠ `a`, `" a "` ≠ `"a"`, and compatibility characters
  are untouched unless NFC itself maps them.
