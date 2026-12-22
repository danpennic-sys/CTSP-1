// CTSP/1 vector harness, Go standard library only.
//
// Independent implementation of SPEC.md: its own JSON-subset parser and
// canonical serializer, plus NFC from frozen Unicode 15.0.0 tables
// (nfc.go, nfc_tables.go) because the standard library has none.
//
// Usage: go run ./harness/go [vectors-dir]   (default: vectors)
// Prints PASS/FAIL per vector; exits nonzero on any failure.
package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"unicode/utf8"
)

const maxDepth = 512

// ---- value model ----

type integer string // exact literal, arbitrary precision

type pair struct {
	key string
	val interface{}
}

type object []pair

// ---- parser for the CTSP/1 JSON subset ----

type parser struct {
	data []byte
	pos  int
}

func (p *parser) errf(format string, args ...interface{}) error {
	return fmt.Errorf("parse error at byte %d: %s", p.pos, fmt.Sprintf(format, args...))
}

func (p *parser) skipWS() {
	for p.pos < len(p.data) {
		switch p.data[p.pos] {
		case ' ', '\t', '\n', '\r':
			p.pos++
		default:
			return
		}
	}
}

func (p *parser) parseValue(depth int) (interface{}, error) {
	if depth > maxDepth {
		return nil, p.errf("nesting deeper than %d rejected", maxDepth)
	}
	p.skipWS()
	if p.pos >= len(p.data) {
		return nil, p.errf("unexpected end of input")
	}
	switch c := p.data[p.pos]; {
	case c == '{':
		return p.parseObject(depth)
	case c == '[':
		return p.parseArray(depth)
	case c == '"':
		return p.parseString()
	case c == 't':
		return p.parseLiteral("true", true)
	case c == 'f':
		return p.parseLiteral("false", false)
	case c == 'n':
		return p.parseLiteral("null", nil)
	case c == '-' || (c >= '0' && c <= '9'):
		return p.parseNumber()
	default:
		return nil, p.errf("unexpected byte %q", c)
	}
}

func (p *parser) parseLiteral(word string, value interface{}) (interface{}, error) {
	if !bytes.HasPrefix(p.data[p.pos:], []byte(word)) {
		return nil, p.errf("invalid literal")
	}
	p.pos += len(word)
	return value, nil
}

func (p *parser) parseObject(depth int) (interface{}, error) {
	p.pos++ // {
	obj := object{}
	p.skipWS()
	if p.pos < len(p.data) && p.data[p.pos] == '}' {
		p.pos++
		return obj, nil
	}
	for {
		p.skipWS()
		if p.pos >= len(p.data) || p.data[p.pos] != '"' {
			return nil, p.errf("object key must be a string")
		}
		key, err := p.parseString()
		if err != nil {
			return nil, err
		}
		p.skipWS()
		if p.pos >= len(p.data) || p.data[p.pos] != ':' {
			return nil, p.errf("expected ':' in object")
		}
		p.pos++
		val, err := p.parseValue(depth + 1)
		if err != nil {
			return nil, err
		}
		obj = append(obj, pair{key, val})
		p.skipWS()
		if p.pos >= len(p.data) {
			return nil, p.errf("unterminated object")
		}
		if p.data[p.pos] == ',' {
			p.pos++
			continue
		}
		if p.data[p.pos] == '}' {
			p.pos++
			return obj, nil
		}
		return nil, p.errf("expected ',' or '}' in object")
	}
}

func (p *parser) parseArray(depth int) (interface{}, error) {
	p.pos++ // [
	arr := []interface{}{}
	p.skipWS()
	if p.pos < len(p.data) && p.data[p.pos] == ']' {
		p.pos++
		return arr, nil
	}
	for {
		val, err := p.parseValue(depth + 1)
		if err != nil {
			return nil, err
		}
		arr = append(arr, val)
		p.skipWS()
		if p.pos >= len(p.data) {
			return nil, p.errf("unterminated array")
		}
		if p.data[p.pos] == ',' {
			p.pos++
			continue
		}
		if p.data[p.pos] == ']' {
			p.pos++
			return arr, nil
		}
		return nil, p.errf("expected ',' or ']' in array")
	}
}

func (p *parser) parseHex4() (rune, error) {
	if p.pos+4 > len(p.data) {
		return 0, p.errf("truncated \\u escape")
	}
	var v rune
	for i := 0; i < 4; i++ {
		c := p.data[p.pos+i]
		v <<= 4
		switch {
		case c >= '0' && c <= '9':
			v |= rune(c - '0')
		case c >= 'a' && c <= 'f':
			v |= rune(c-'a') + 10
		case c >= 'A' && c <= 'F':
			v |= rune(c-'A') + 10
		default:
			return 0, p.errf("invalid hex in \\u escape")
		}
	}
	p.pos += 4
	return v, nil
}

func (p *parser) parseString() (string, error) {
	p.pos++ // opening quote
	var sb strings.Builder
	for {
		if p.pos >= len(p.data) {
			return "", p.errf("unterminated string")
		}
		c := p.data[p.pos]
		if c == '"' {
			p.pos++
			return sb.String(), nil
		}
		if c < 0x20 {
			return "", p.errf("unescaped control character in string")
		}
		if c == '\\' {
			p.pos++
			if p.pos >= len(p.data) {
				return "", p.errf("unterminated escape")
			}
			esc := p.data[p.pos]
			p.pos++
			switch esc {
			case '"':
				sb.WriteByte('"')
			case '\\':
				sb.WriteByte('\\')
			case '/':
				sb.WriteByte('/')
			case 'b':
				sb.WriteByte('\b')
			case 'f':
				sb.WriteByte('\f')
			case 'n':
				sb.WriteByte('\n')
			case 'r':
				sb.WriteByte('\r')
			case 't':
				sb.WriteByte('\t')
			case 'u':
				r, err := p.parseHex4()
				if err != nil {
					return "", err
				}
				if r >= 0xD800 && r <= 0xDBFF {
					// High surrogate: a low surrogate escape must follow.
					if p.pos+2 > len(p.data) || p.data[p.pos] != '\\' || p.data[p.pos+1] != 'u' {
						return "", p.errf("lone high surrogate rejected")
					}
					p.pos += 2
					lo, err := p.parseHex4()
					if err != nil {
						return "", err
					}
					if lo < 0xDC00 || lo > 0xDFFF {
						return "", p.errf("lone high surrogate rejected")
					}
					r = 0x10000 + (r-0xD800)*0x400 + (lo - 0xDC00)
				} else if r >= 0xDC00 && r <= 0xDFFF {
					return "", p.errf("lone low surrogate rejected")
				}
				sb.WriteRune(r)
			default:
				return "", p.errf("invalid escape %q", esc)
			}
			continue
		}
		r, size := utf8.DecodeRune(p.data[p.pos:])
		if r == utf8.RuneError && size <= 1 {
			return "", p.errf("invalid UTF-8 in string")
		}
		sb.Write(p.data[p.pos : p.pos+size])
		p.pos += size
	}
}

func (p *parser) parseNumber() (interface{}, error) {
	start := p.pos
	if p.data[p.pos] == '-' {
		p.pos++
		if p.pos >= len(p.data) {
			return nil, p.errf("truncated number")
		}
	}
	if p.data[p.pos] == '0' {
		p.pos++
	} else if p.data[p.pos] >= '1' && p.data[p.pos] <= '9' {
		for p.pos < len(p.data) && p.data[p.pos] >= '0' && p.data[p.pos] <= '9' {
			p.pos++
		}
	} else {
		return nil, p.errf("invalid number")
	}
	if p.pos < len(p.data) {
		switch p.data[p.pos] {
		case '.', 'e', 'E':
			return nil, p.errf("non-integer number rejected")
		case '0', '1', '2', '3', '4', '5', '6', '7', '8', '9':
			return nil, p.errf("leading zero in number rejected")
		}
	}
	literal := string(p.data[start:p.pos])
	if literal == "-0" {
		return nil, p.errf("integer literal -0 rejected")
	}
	return integer(literal), nil
}

func parse(text string) (interface{}, error) {
	data := []byte(text)
	if bytes.HasPrefix(data, []byte{0xEF, 0xBB, 0xBF}) {
		return nil, fmt.Errorf("UTF-8 BOM rejected")
	}
	if !utf8.Valid(data) {
		return nil, fmt.Errorf("input is not valid UTF-8")
	}
	p := &parser{data: data}
	value, err := p.parseValue(0)
	if err != nil {
		return nil, err
	}
	p.skipWS()
	if p.pos != len(p.data) {
		return nil, p.errf("trailing data after top-level value")
	}
	return value, nil
}

// ---- canonical serializer (SPEC.md, frozen v1) ----

func normalize(s, profile string) string {
	if profile == "PROFILE-NFC" {
		return normalizeNFC(s)
	}
	return s
}

func escapeString(s string, buf *bytes.Buffer) {
	buf.WriteByte('"')
	for _, r := range s {
		switch r {
		case '"':
			buf.WriteString(`\"`)
		case '\\':
			buf.WriteString(`\\`)
		case '\b':
			buf.WriteString(`\b`)
		case '\t':
			buf.WriteString(`\t`)
		case '\n':
			buf.WriteString(`\n`)
		case '\f':
			buf.WriteString(`\f`)
		case '\r':
			buf.WriteString(`\r`)
		default:
			if r < 0x20 {
				fmt.Fprintf(buf, `\u%04x`, r)
			} else {
				buf.WriteRune(r)
			}
		}
	}
	buf.WriteByte('"')
}

func serialize(value interface{}, profile string, depth int, buf *bytes.Buffer) error {
	if depth > maxDepth {
		return fmt.Errorf("nesting deeper than %d rejected", maxDepth)
	}
	switch v := value.(type) {
	case nil:
		buf.WriteString("null")
	case bool:
		if v {
			buf.WriteString("true")
		} else {
			buf.WriteString("false")
		}
	case integer:
		buf.WriteString(string(v))
	case string:
		escapeString(normalize(v, profile), buf)
	case []interface{}:
		buf.WriteByte('[')
		for i, item := range v {
			if i > 0 {
				buf.WriteByte(',')
			}
			if err := serialize(item, profile, depth+1, buf); err != nil {
				return err
			}
		}
		buf.WriteByte(']')
	case object:
		type entry struct {
			key string
			val interface{}
		}
		seen := map[string]bool{}
		entries := make([]entry, 0, len(v))
		for _, pr := range v {
			nkey := normalize(pr.key, profile)
			if seen[nkey] {
				return fmt.Errorf("duplicate object key rejected: %q", nkey)
			}
			seen[nkey] = true
			entries = append(entries, entry{nkey, pr.val})
		}
		// Go string comparison is byte-wise: UTF-8 byte order, per spec.
		sort.Slice(entries, func(i, j int) bool { return entries[i].key < entries[j].key })
		buf.WriteByte('{')
		for i, e := range entries {
			if i > 0 {
				buf.WriteByte(',')
			}
			escapeString(e.key, buf)
			buf.WriteByte(':')
			if err := serialize(e.val, profile, depth+1, buf); err != nil {
				return err
			}
		}
		buf.WriteByte('}')
	default:
		return fmt.Errorf("value outside CTSP/1 subset: %T", value)
	}
	return nil
}

func canonicalize(text, profile string) ([]byte, error) {
	if profile != "CORE-NONE" && profile != "PROFILE-NFC" {
		return nil, fmt.Errorf("unknown profile: %q", profile)
	}
	value, err := parse(text)
	if err != nil {
		return nil, err
	}
	var buf bytes.Buffer
	if err := serialize(value, profile, 0, &buf); err != nil {
		return nil, err
	}
	return buf.Bytes(), nil
}

// ---- vector runner ----

type vectorCase struct {
	Name                 string `json:"name"`
	InputJSON            string `json:"input_json"`
	ExpectedCanonicalHex string `json:"expected_canonical_hex"`
	ExpectedSHA256       string `json:"expected_sha256"`
	ExpectedError        bool   `json:"expected_error"`
}

type assertion struct {
	Type  string `json:"type"`
	Left  string `json:"left"`
	Right string `json:"right"`
}

type vector struct {
	Profile    string       `json:"profile"`
	Cases      []vectorCase `json:"cases"`
	Assertions []assertion  `json:"assertions"`
}

func runVector(path string) string {
	raw, err := os.ReadFile(path)
	if err != nil {
		return err.Error()
	}
	var vec vector
	if err := json.Unmarshal(raw, &vec); err != nil {
		return "vector file error: " + err.Error()
	}
	canonicalByCase := map[string][]byte{}
	for _, c := range vec.Cases {
		canonical, err := canonicalize(c.InputJSON, vec.Profile)
		if c.ExpectedError {
			if err == nil {
				return fmt.Sprintf("case %s: expected rejection, input was accepted", c.Name)
			}
			continue
		}
		if err != nil {
			return fmt.Sprintf("case %s: unexpected rejection: %v", c.Name, err)
		}
		canonicalByCase[c.Name] = canonical
		if hex.EncodeToString(canonical) != c.ExpectedCanonicalHex {
			return fmt.Sprintf("case %s: canonical bytes differ\n  got      %s\n  expected %s",
				c.Name, hex.EncodeToString(canonical), c.ExpectedCanonicalHex)
		}
		sum := sha256.Sum256(canonical)
		if hex.EncodeToString(sum[:]) != c.ExpectedSHA256 {
			return fmt.Sprintf("case %s: sha256 %s != %s",
				c.Name, hex.EncodeToString(sum[:]), c.ExpectedSHA256)
		}
	}
	for _, a := range vec.Assertions {
		equal := bytes.Equal(canonicalByCase[a.Left], canonicalByCase[a.Right])
		if a.Type == "equal" && !equal {
			return fmt.Sprintf("assertion equal(%s,%s) failed", a.Left, a.Right)
		}
		if a.Type == "not_equal" && equal {
			return fmt.Sprintf("assertion not_equal(%s,%s) failed", a.Left, a.Right)
		}
	}
	return ""
}

func main() {
	vectorsDir := "vectors"
	if len(os.Args) > 1 {
		vectorsDir = os.Args[1]
	}
	var paths []string
	err := filepath.WalkDir(vectorsDir, func(path string, d os.DirEntry, err error) error {
		if err != nil {
			return err
		}
		if !d.IsDir() && strings.HasPrefix(d.Name(), "VEC-") && strings.HasSuffix(d.Name(), ".json") {
			paths = append(paths, path)
		}
		return nil
	})
	if err != nil || len(paths) == 0 {
		fmt.Printf("FAIL no vectors found under %s\n", vectorsDir)
		os.Exit(1)
	}
	sort.Strings(paths)
	failures := 0
	for _, path := range paths {
		label := filepath.Join(filepath.Base(filepath.Dir(path)), filepath.Base(path))
		if problem := runVector(path); problem != "" {
			failures++
			fmt.Printf("FAIL %s: %s\n", label, problem)
		} else {
			fmt.Printf("PASS %s\n", label)
		}
	}
	fmt.Printf("%d/%d vectors PASS\n", len(paths)-failures, len(paths))
	if failures > 0 {
		os.Exit(1)
	}
}
