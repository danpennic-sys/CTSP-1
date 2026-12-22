#!/usr/bin/env python3
"""Generate the frozen CTSP/1 vectors with real computed digests.

Vectors are frozen once written. Regenerating rewrites them; do that only
for a deliberate spec revision, and review the diff like a spec change.
Standard library only.
"""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "harness" / "python"))
from ctsp1 import canonicalize  # noqa: E402

CAFE_COMPOSED = "caf\u00e9"      # e-acute as one code point U+00E9
CAFE_DECOMPOSED = "cafe\u0301"   # e + combining acute U+0301
ANGSTROM = "\u212b"              # ANGSTROM SIGN, NFC -> U+00C5
A_RING = "\u00c5"
OHM = "\u2126"                   # OHM SIGN, NFC -> U+03A9
OMEGA = "\u03a9"
HANGUL_JAMO = "\u1100\u1161"     # NFC -> U+AC00
HANGUL = "\uac00"


def case(name, input_json):
    return {"name": name, "input_json": input_json}


def reject(name, input_json):
    return {"name": name, "input_json": input_json, "expected_error": True}


def assertion(kind, left, right):
    return {"type": kind, "left": left, "right": right}


# (batch dir, profile, id, title, description, cases, assertions)
VECTORS = [
    ("core-none", "CORE-NONE", "VEC-001", "Key sorting, nested objects",
     "Object keys sort by UTF-8 bytes at every level; input order is irrelevant.",
     [case("unsorted", '{"b":1,"a":{"d":4,"c":3},"A":2}'),
      case("sorted", '{"A":2,"a":{"c":3,"d":4},"b":1}')],
     [assertion("equal", "unsorted", "sorted")]),
    ("core-none", "CORE-NONE", "VEC-002", "Whitespace and escape spelling",
     "Input whitespace and \\u escapes do not survive; one canonical spelling.",
     [case("spaced", '{ "x" : [ 1 , 2 ] , "y" : "a\\u0062c" }'),
      case("tight", '{"x":[1,2],"y":"abc"}')],
     [assertion("equal", "spaced", "tight")]),
    ("core-none", "CORE-NONE", "VEC-003", "Cafe composed vs decomposed",
     "CORE-NONE is byte-exact: U+00E9 and e+U+0301 are different strings "
     "with different canonical bytes and digests. No normalization, ever.",
     [case("composed", json.dumps({"word": CAFE_COMPOSED}, ensure_ascii=False)),
      case("decomposed", json.dumps({"word": CAFE_DECOMPOSED}, ensure_ascii=False))],
     [assertion("not_equal", "composed", "decomposed")]),
    ("core-none", "CORE-NONE", "VEC-004", "Integers, arbitrary precision",
     "Integers keep their exact literal: zero, negatives, beyond 64-bit.",
     [case("ints", '{"zero":0,"neg":-17,"big":123456789012345678901234567890}')],
     []),
    ("core-none", "CORE-NONE", "VEC-005", "Arrays, empties, literals",
     "Array order is preserved; empty object/array, true, false, null.",
     [case("mixed", '{"arr":[3,1,2],"empty_obj":{},"empty_arr":[],'
                     '"t":true,"f":false,"n":null}')],
     []),
    ("core-none", "CORE-NONE", "VEC-006", "String escaping",
     "Quote and backslash escape; control chars use short escapes or "
     "\\u00xx lowercase; slash and non-ASCII are emitted raw as UTF-8.",
     [case("escapes", json.dumps(
         {"s": 'a"b\\c/d\be\tf\ng\fh\r' + "\x01\x1f" + CAFE_COMPOSED},
         ensure_ascii=False))],
     []),
    ("core-none", "CORE-NONE", "VEC-007", "Key order is UTF-8 byte order",
     "Keys sort by UTF-8 bytes (code point order), not locale, not UTF-16.",
     [case("keys", json.dumps(
         {"z": 1, "\u00e9": 2, "e": 3, "\u4e2d": 4, "": 5},
         ensure_ascii=False))],
     []),
    ("core-none", "CORE-NONE", "VEC-008", "Rejections",
     "Floats, exponents, -0, leading zeros, duplicate keys, lone "
     "surrogates, and trailing data are rejected, never repaired.",
     [reject("float", '{"x":1.5}'),
      reject("exponent", '{"x":1e3}'),
      reject("minus_zero", '{"x":-0}'),
      reject("leading_zero", '{"x":01}'),
      reject("duplicate_key", '{"x":1,"x":2}'),
      reject("lone_surrogate", '{"x":"\\ud800"}'),
      reject("trailing", '{"x":1} {"y":2}'),
      reject("nan", '{"x":NaN}')],
     []),
    ("profile-nfc", "PROFILE-NFC", "VEC-001", "Cafe composed vs decomposed",
     "PROFILE-NFC normalizes first: U+00E9 and e+U+0301 collapse to the "
     "same canonical bytes. Same inputs as CORE-NONE VEC-003, opposite verdict.",
     [case("composed", json.dumps({"word": CAFE_COMPOSED}, ensure_ascii=False)),
      case("decomposed", json.dumps({"word": CAFE_DECOMPOSED}, ensure_ascii=False))],
     [assertion("equal", "composed", "decomposed")]),
    ("profile-nfc", "PROFILE-NFC", "VEC-002", "Keys normalized before sorting",
     "Object keys are NFC-normalized, then sorted by UTF-8 bytes.",
     [case("decomposed_key", json.dumps(
         {CAFE_DECOMPOSED: 1, "cafe": 2}, ensure_ascii=False)),
      case("composed_key", json.dumps(
         {CAFE_COMPOSED: 1, "cafe": 2}, ensure_ascii=False))],
     [assertion("equal", "decomposed_key", "composed_key")]),
    ("profile-nfc", "PROFILE-NFC", "VEC-003", "Angstrom sign folds to A-ring",
     "U+212B has a canonical decomposition; NFC maps it to U+00C5.",
     [case("angstrom", json.dumps({"unit": ANGSTROM}, ensure_ascii=False)),
      case("a_ring", json.dumps({"unit": A_RING}, ensure_ascii=False))],
     [assertion("equal", "angstrom", "a_ring")]),
    ("profile-nfc", "PROFILE-NFC", "VEC-004", "Ohm sign folds to Omega",
     "U+2126 has a canonical decomposition; NFC maps it to U+03A9.",
     [case("ohm", json.dumps({"unit": OHM}, ensure_ascii=False)),
      case("omega", json.dumps({"unit": OMEGA}, ensure_ascii=False))],
     [assertion("equal", "ohm", "omega")]),
    ("profile-nfc", "PROFILE-NFC", "VEC-005", "Hangul jamo compose",
     "Conjoining jamo U+1100 U+1161 compose to U+AC00 under NFC.",
     [case("jamo", json.dumps({"syllable": HANGUL_JAMO}, ensure_ascii=False)),
      case("composed", json.dumps({"syllable": HANGUL}, ensure_ascii=False))],
     [assertion("equal", "jamo", "composed")]),
    ("profile-nfc", "PROFILE-NFC", "VEC-006", "Already-NFC input is unchanged",
     "NFC is idempotent and the rest of the core rules still apply: "
     "sorting, escaping, integers, array order.",
     [case("stable", json.dumps(
         {"b": [3, 1], "a": CAFE_COMPOSED, "n": -5}, ensure_ascii=False))],
     []),
    ("profile-nfc", "PROFILE-NFC", "VEC-007", "No case folding, no trimming",
     "NFC is not case folding and not trimming: A vs a and padded "
     "strings stay different.",
     [case("upper", '{"s":"A"}'),
      case("lower", '{"s":"a"}'),
      case("padded", '{"s":" a "}')],
     [assertion("not_equal", "upper", "lower"),
      assertion("not_equal", "lower", "padded")]),
    ("profile-nfc", "PROFILE-NFC", "VEC-008", "Rejections under NFC",
     "Core rejections still apply, and keys that become duplicates only "
     "after NFC normalization are rejected, never merged.",
     [reject("duplicate_after_nfc", json.dumps(
         {CAFE_COMPOSED: 1, CAFE_DECOMPOSED: 2}, ensure_ascii=False)),
      reject("float", '{"x":2.0}'),
      reject("duplicate_key", '{"x":1,"x":2}')],
     []),
]


def main():
    for batch, profile, vec_id, title, description, cases, assertions in VECTORS:
        out_cases = []
        for entry in cases:
            if entry.get("expected_error"):
                out_cases.append(entry)
                continue
            canonical = canonicalize(entry["input_json"], profile)
            out_cases.append({
                "name": entry["name"],
                "input_json": entry["input_json"],
                "expected_canonical_hex": canonical.hex(),
                "expected_canonical_utf8": canonical.decode("utf-8"),
                "expected_sha256": hashlib.sha256(canonical).hexdigest(),
            })
        vector = {
            "id": vec_id,
            "batch": batch,
            "profile": profile,
            "title": title,
            "description": description,
            "cases": out_cases,
            "assertions": assertions,
        }
        path = ROOT / "vectors" / batch / f"{vec_id}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(vector, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"wrote {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
