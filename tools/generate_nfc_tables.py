#!/usr/bin/env python3
"""Generate harness/go/nfc_tables.go from Unicode data (stdlib unicodedata).

Go's standard library has no Unicode normalization, so the Go harness
carries frozen tables derived from Unicode 15.0.0 (Python 3.12
unicodedata) plus the NFC algorithm in nfc.go. Regenerate only for a
deliberate Unicode-version revision of the spec.
"""

import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "harness" / "go" / "nfc_tables.go"


def main():
    decomp, ccc, comp = {}, {}, {}
    for i in range(0x110000):
        if 0xD800 <= i <= 0xDFFF:
            continue
        ch = chr(i)
        d = unicodedata.decomposition(ch)
        if d and not d.startswith("<"):
            parts = tuple(int(x, 16) for x in d.split())
            decomp[i] = parts
            if len(parts) == 2 and unicodedata.normalize(
                "NFC", "".join(map(chr, parts))
            ) == ch:
                comp[parts] = i
        c = unicodedata.combining(ch)
        if c:
            ccc[i] = c

    lines = [
        "package main",
        "",
        f"// Code generated from Unicode {unicodedata.unidata_version} data by",
        "// tools/generate_nfc_tables.py. DO NOT EDIT BY HAND.",
        "",
        "// Canonical decomposition mapping (compatibility decompositions excluded).",
        "var nfcDecomp = map[rune][]rune{",
    ]
    for i in sorted(decomp):
        parts = ", ".join(f"0x{p:X}" for p in decomp[i])
        lines.append(f"\t0x{i:X}: {{{parts}}},")
    lines += ["}", "", "// Canonical combining class (non-zero only).",
              "var nfcCCC = map[rune]uint8{"]
    for i in sorted(ccc):
        lines.append(f"\t0x{i:X}: {ccc[i]},")
    lines += ["}", "",
              "// Primary composition pairs (starter, combining) -> composite.",
              "// Hangul composition is algorithmic, in nfc.go.",
              "var nfcCompose = map[[2]rune]rune{"]
    for pair in sorted(comp):
        lines.append(f"\t{{0x{pair[0]:X}, 0x{pair[1]:X}}}: 0x{comp[pair]:X},")
    lines += ["}", ""]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT} decomp={len(decomp)} ccc={len(ccc)} compose={len(comp)}")


if __name__ == "__main__":
    main()
