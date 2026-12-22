"""CTSP/1 canonical serialization, frozen v1. Python standard library only.

Implements SPEC.md exactly. Two profiles:
  CORE-NONE    byte-exact, no Unicode normalization ever (required core)
  PROFILE-NFC  optional; NFC-normalize every string (keys and values)
               before duplicate checking, sorting, and serialization.
The profile is selected by the caller only. It is never inferred from
the input, locale, or runtime.
"""

import hashlib
import json
import re
import unicodedata

PROFILES = ("CORE-NONE", "PROFILE-NFC")
FROZEN_UNICODE_VERSION = "15.0.0"
MAX_DEPTH = 512
_INTEGER_RE = re.compile(r"-?(0|[1-9][0-9]*)\Z")


class CanonicalError(ValueError):
    """Input is outside the CTSP/1 JSON subset or violates a frozen rule."""


class _Object:
    """JSON object kept as ordered pairs so duplicates stay visible."""

    __slots__ = ("pairs",)

    def __init__(self, pairs):
        self.pairs = pairs


class _Integer:
    """Integer kept as its literal text (arbitrary precision, no float)."""

    __slots__ = ("literal",)

    def __init__(self, literal):
        self.literal = literal


def _reject_float(text):
    raise CanonicalError(f"non-integer number rejected: {text!r}")


def _reject_constant(text):
    raise CanonicalError(f"constant rejected: {text!r}")


def _parse_integer(text):
    if not _INTEGER_RE.match(text) or text == "-0":
        raise CanonicalError(f"integer literal rejected: {text!r}")
    return _Integer(text)


def _check_string(value):
    for ch in value:
        if 0xD800 <= ord(ch) <= 0xDFFF:
            raise CanonicalError("lone surrogate in string rejected")
    return value


def parse(text):
    """Parse exact JSON text (str) into the CTSP/1 subset, or raise."""
    if isinstance(text, (bytes, bytearray)):
        raw = bytes(text)
        if raw.startswith(b"\xef\xbb\xbf"):
            raise CanonicalError("UTF-8 BOM rejected")
        try:
            text = raw.decode("utf-8", "strict")
        except UnicodeDecodeError as exc:
            raise CanonicalError(f"input is not valid UTF-8: {exc}") from exc
    if text.startswith("\ufeff"):
        raise CanonicalError("UTF-8 BOM rejected")
    try:
        value = json.loads(
            text,
            object_pairs_hook=_Object,
            parse_int=_parse_integer,
            parse_float=_reject_float,
            parse_constant=_reject_constant,
        )
    except CanonicalError:
        raise
    except (json.JSONDecodeError, RecursionError) as exc:
        raise CanonicalError(f"invalid JSON: {exc}") from exc
    _validate_strings(value, 0)
    return value


def _validate_strings(value, depth):
    stack = [(value, depth)]
    while stack:
        item, item_depth = stack.pop()
        if item_depth > MAX_DEPTH:
            raise CanonicalError(f"nesting deeper than {MAX_DEPTH} rejected")
        if isinstance(item, str):
            _check_string(item)
        elif isinstance(item, _Object):
            for key, sub in item.pairs:
                _check_string(key)
                stack.append((sub, item_depth + 1))
        elif isinstance(item, list):
            for sub in item:
                stack.append((sub, item_depth + 1))


_SHORT_ESCAPES = {
    0x08: "\\b",
    0x09: "\\t",
    0x0A: "\\n",
    0x0C: "\\f",
    0x0D: "\\r",
    0x22: '\\"',
    0x5C: "\\\\",
}


def _escape(value):
    out = ['"']
    for ch in value:
        code = ord(ch)
        if code in _SHORT_ESCAPES:
            out.append(_SHORT_ESCAPES[code])
        elif code < 0x20:
            out.append("\\u%04x" % code)
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def _normalize(value, profile):
    if profile == "PROFILE-NFC":
        # Frozen tables: refuse silent drift on a newer runtime Unicode.
        # CORE-NONE never normalizes, so it is unaffected.
        if unicodedata.unidata_version != FROZEN_UNICODE_VERSION:
            raise CanonicalError(
                f"PROFILE-NFC requires Unicode {FROZEN_UNICODE_VERSION}, "
                f"runtime is {unicodedata.unidata_version}")
        return unicodedata.normalize("NFC", value)
    return value


def _serialize(value, profile, depth):
    # Iterative, so the frozen depth limit (512) is the only limit,
    # never Python's recursion limit.
    out = []
    stack = [("value", value, depth)]
    while stack:
        kind, item, item_depth = stack.pop()
        if kind == "text":
            out.append(item)
            continue
        if item_depth > MAX_DEPTH:
            raise CanonicalError(f"nesting deeper than {MAX_DEPTH} rejected")
        if item is None:
            out.append("null")
        elif item is True:
            out.append("true")
        elif item is False:
            out.append("false")
        elif isinstance(item, _Integer):
            out.append(item.literal)
        elif isinstance(item, str):
            out.append(_escape(_normalize(item, profile)))
        elif isinstance(item, list):
            stack.append(("text", "]", 0))
            for index in range(len(item) - 1, -1, -1):
                stack.append(("value", item[index], item_depth + 1))
                if index > 0:
                    stack.append(("text", ",", 0))
            stack.append(("text", "[", 0))
        elif isinstance(item, _Object):
            seen = set()
            entries = []
            for key, sub in item.pairs:
                nkey = _normalize(key, profile)
                if nkey in seen:
                    raise CanonicalError(
                        f"duplicate object key rejected: {nkey!r}")
                seen.add(nkey)
                entries.append((nkey.encode("utf-8"), nkey, sub))
            # Sort by the UTF-8 bytes of the (possibly normalized) key.
            entries.sort(key=lambda entry: entry[0])
            stack.append(("text", "}", 0))
            for index in range(len(entries) - 1, -1, -1):
                _, nkey, sub = entries[index]
                stack.append(("value", sub, item_depth + 1))
                stack.append(("text", _escape(nkey) + ":", 0))
                if index > 0:
                    stack.append(("text", ",", 0))
            stack.append(("text", "{", 0))
        else:
            raise CanonicalError(
                f"value outside CTSP/1 subset: {type(item).__name__}")
    return "".join(out)


def canonicalize(text, profile):
    """Return canonical bytes for exact JSON text under an explicit profile."""
    if profile not in PROFILES:
        raise CanonicalError(f"unknown profile: {profile!r}")
    value = parse(text)
    return _serialize(value, profile, 0).encode("utf-8")


def digest(text, profile):
    """Return (canonical_bytes, sha256_hex) for exact JSON text."""
    canonical = canonicalize(text, profile)
    return canonical, hashlib.sha256(canonical).hexdigest()
