#!/usr/bin/env python3
"""Run every CTSP/1 vector. Prints PASS/FAIL per vector; exit 1 on failure.

Usage: python3 harness/python/run_vectors.py [vectors-dir]
Default vectors dir: <repo>/vectors (relative to this file).
Standard library only.
"""

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ctsp1 import CanonicalError, canonicalize  # noqa: E402


def run_vector(path):
    vector = json.loads(path.read_bytes().decode("utf-8"))
    profile = vector["profile"]
    canonical_by_case = {}
    for case in vector["cases"]:
        name = case["name"]
        if case.get("expected_error"):
            try:
                canonicalize(case["input_json"], profile)
            except CanonicalError:
                continue
            return f"case {name}: expected rejection, input was accepted"
        try:
            canonical = canonicalize(case["input_json"], profile)
        except CanonicalError as exc:
            return f"case {name}: unexpected rejection: {exc}"
        canonical_by_case[name] = canonical
        if canonical.hex() != case["expected_canonical_hex"]:
            return (
                f"case {name}: canonical bytes differ\n"
                f"  got      {canonical.hex()}\n"
                f"  expected {case['expected_canonical_hex']}"
            )
        actual = hashlib.sha256(canonical).hexdigest()
        if actual != case["expected_sha256"]:
            return f"case {name}: sha256 {actual} != {case['expected_sha256']}"
    for assertion in vector.get("assertions", []):
        left = canonical_by_case[assertion["left"]]
        right = canonical_by_case[assertion["right"]]
        if assertion["type"] == "equal" and left != right:
            return f"assertion equal({assertion['left']},{assertion['right']}) failed"
        if assertion["type"] == "not_equal" and left == right:
            return (
                f"assertion not_equal({assertion['left']},"
                f"{assertion['right']}) failed"
            )
    return None


def main(argv):
    if len(argv) > 1:
        vectors_dir = Path(argv[1])
    else:
        vectors_dir = Path(__file__).resolve().parents[2] / "vectors"
    paths = sorted(vectors_dir.rglob("VEC-*.json"))
    if not paths:
        print(f"FAIL no vectors found under {vectors_dir}")
        return 1
    failures = 0
    for path in paths:
        label = f"{path.parent.name}/{path.name}"
        try:
            problem = run_vector(path)
        except Exception as exc:  # malformed vector file is a failure, loudly
            problem = f"vector file error: {exc!r}"
        if problem is None:
            print(f"PASS {label}")
        else:
            failures += 1
            print(f"FAIL {label}: {problem}")
    print(f"{len(paths) - failures}/{len(paths)} vectors PASS")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
