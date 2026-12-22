package main

// NFC normalization (Unicode 15.0.0), implemented from the frozen tables
// in nfc_tables.go because Go's standard library has no normalization.
// Algorithm: canonical decomposition (Hangul algorithmic), canonical
// ordering by combining class, then primary composition with the
// standard blocking rule. Validated against Python unicodedata before
// porting: every code point singly, plus randomized combining sequences.

const (
	hangulSBase = 0xAC00
	hangulLBase = 0x1100
	hangulVBase = 0x1161
	hangulTBase = 0x11A7
	hangulLCount = 19
	hangulVCount = 21
	hangulTCount = 28
	hangulNCount = hangulVCount * hangulTCount // 588
)

func nfcDecomposeRune(r rune, out *[]rune) {
	if r >= hangulSBase && r < hangulSBase+hangulLCount*hangulNCount {
		idx := r - hangulSBase
		*out = append(*out, hangulLBase+idx/hangulNCount)
		*out = append(*out, hangulVBase+(idx%hangulNCount)/hangulTCount)
		if t := idx % hangulTCount; t != 0 {
			*out = append(*out, hangulTBase+t)
		}
		return
	}
	if parts, ok := nfcDecomp[r]; ok {
		for _, p := range parts {
			nfcDecomposeRune(p, out)
		}
		return
	}
	*out = append(*out, r)
}

func nfcComposePair(a, b rune) (rune, bool) {
	if a >= hangulLBase && a < hangulLBase+hangulLCount &&
		b >= hangulVBase && b < hangulVBase+hangulVCount {
		return hangulSBase + ((a-hangulLBase)*hangulVCount+(b-hangulVBase))*hangulTCount, true
	}
	if a >= hangulSBase && a < hangulSBase+hangulLCount*hangulNCount &&
		(a-hangulSBase)%hangulTCount == 0 &&
		b > hangulTBase && b < hangulTBase+hangulTCount {
		return a + (b - hangulTBase), true
	}
	merged, ok := nfcCompose[[2]rune{a, b}]
	return merged, ok
}

// normalizeNFC returns the NFC form of s. Input must be valid UTF-8 with
// no lone surrogates (the parser guarantees this).
func normalizeNFC(s string) string {
	var seq []rune
	for _, r := range s {
		nfcDecomposeRune(r, &seq)
	}
	// Canonical ordering: stable bubble by combining class.
	for i := 1; i < len(seq); i++ {
		for j := i; j > 0; j-- {
			cj := nfcCCC[seq[j]]
			if cj == 0 || nfcCCC[seq[j-1]] <= cj {
				break
			}
			seq[j], seq[j-1] = seq[j-1], seq[j]
		}
	}
	out := make([]rune, 0, len(seq))
	starter := -1
	var lastCCC uint8
	for _, r := range seq {
		c := nfcCCC[r]
		if starter >= 0 && (lastCCC < c || lastCCC == 0) {
			if merged, ok := nfcComposePair(out[starter], r); ok {
				out[starter] = merged
				continue
			}
		}
		out = append(out, r)
		if c == 0 {
			starter = len(out) - 1
		}
		lastCCC = c
	}
	return string(out)
}
