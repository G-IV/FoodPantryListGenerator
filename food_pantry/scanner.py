"""
scanner.py — Barcode input parsing

This module is responsible for turning raw input into a normalized case
number, regardless of whether the input came from the Tera barcode scanner
or was typed manually by a volunteer.

Background
----------
The Tera scanner sends keystrokes to the computer as if the volunteer had
typed them. The raw string it produces wraps the case number in a specific
format that includes bracket and brace characters. This module strips that
formatting and normalizes the result.

Manual entry is needed when a barcode will not scan, or when the customer
presents a "Forgot Card" slip. In that case, the volunteer types the numeric
case number directly. They are instructed to type it WITHOUT the leading C,
but this module handles the case where they include it anyway.

Input formats
-------------
Scanner:  {[C]01052089}
  - Starts with the literal characters {[C]
  - Followed by the case number digits, possibly with leading zeros
  - Ends with }

Manual:   1052089
  - Just the numeric case number
  - No brackets, braces, or prefix

Normalized output
-----------------
Both formats produce the same result: C1052089
  - Always prefixed with a capital C
  - Leading zeros stripped
  - No brackets, braces, or other characters

If this ever needs to change (e.g. a new scanner model with a different
output format), only this module needs to be updated. The rest of the
application works with normalized case numbers exclusively.
"""

import re
from typing import Optional

# The character sequence the Tera scanner places before and after every case
# number. Defined as constants so they are easy to find and update if the
# scanner firmware or model ever changes.
SCANNER_PREFIX = "{[C]"
SCANNER_SUFFIX = "}"

# Valid raw digit length bounds (before stripping leading zeros).
# Oasis displays short case numbers zero-padded to 4 digits (e.g. C0020),
# current production case numbers are up to 7-8 digits, and payloads up to
# 12 digits are permitted.
MIN_CASE_DIGITS = 4
MAX_CASE_DIGITS = 12

_ASCII_DIGITS_RE = re.compile(r"^[0-9]+$")
_YELLOW = "\033[1;33m"
_RESET = "\033[0m"


class InvalidBarcodeError(ValueError):
    """Raised when a scanned or manually entered barcode fails validation."""


def format_invalid_barcode_banner(reason: str) -> list[str]:
    """
    Return the lines to print when scanned or manually entered input is invalid.

    Uses bold yellow ANSI styling so volunteers can distinguish an input error
    from red admin-flagged alerts and green consecutive-duplicate messages.

    Args:
        reason: A short description of why the input was rejected.

    Returns:
        A list of strings to print, one per line.
    """
    return [
        "",
        f"{_YELLOW}  Invalid barcode or case number: {reason}  {_RESET}",
        f"{_YELLOW}  Entry was not saved. Please re-scan or re-enter the case number.  {_RESET}",
        "",
    ]


def parse_barcode(raw_input: str) -> Optional[str]:
    """
    Parse and validate a raw line of input into a normalized case number.

    This is the main public function of this module. It detects whether
    the input came from the scanner or was typed manually, delegates to
    the appropriate internal parser, validates the format and digit length,
    and returns a consistent result.

    Args:
        raw_input: The raw string as received from stdin, including any
                   surrounding whitespace or newline characters.

    Returns:
        A normalized case number string such as "C1052089", or None if
        the input is blank. Blank input is the signal the volunteer uses
        to exit the program (pressing Enter on an empty prompt).

    Raises:
        InvalidBarcodeError: If the non-blank input is malformed (non-numeric
            characters, missing closing scanner brace, digit count outside
            MIN_CASE_DIGITS..MAX_CASE_DIGITS, or all zeros).

    Examples:
        >>> parse_barcode("{[C]01052089}")
        'C1052089'
        >>> parse_barcode("{[C]00012345}")
        'C12345'
        >>> parse_barcode("1052089")
        'C1052089'
        >>> parse_barcode("  1052089  ")
        'C1052089'
        >>> parse_barcode("") is None
        True
        >>> parse_barcode("\\n") is None
        True
    """
    stripped = raw_input.strip()

    if not stripped:
        # Blank input is the exit signal — the volunteer pressed Enter
        # on an empty scan prompt to close the program.
        return None

    if stripped.startswith(SCANNER_PREFIX):
        return _parse_scanner_input(stripped)
    else:
        return _parse_manual_input(stripped)


def _validate_and_normalize_digits(raw_digits: str, *, is_scanner: bool) -> str:
    """
    Validate raw case-number digits and return the normalized C-prefixed value.

    Validation runs on the raw digit string before stripping leading zeros so
    zero-padded short Oasis case numbers (such as C0020 -> 0020) pass the
    minimum length check while genuinely truncated inputs (such as 123) fail.
    """
    if not raw_digits:
        if is_scanner:
            raise InvalidBarcodeError("scanned barcode has no case number digits.")
        raise InvalidBarcodeError("case number has no digits.")

    if not _ASCII_DIGITS_RE.fullmatch(raw_digits):
        if is_scanner:
            raise InvalidBarcodeError(
                f"scanned value must contain only digits after '{SCANNER_PREFIX}'."
            )
        raise InvalidBarcodeError(
            "must contain only digits (with an optional single leading 'C')."
        )

    if not (MIN_CASE_DIGITS <= len(raw_digits) <= MAX_CASE_DIGITS):
        raise InvalidBarcodeError(
            f"expected {MIN_CASE_DIGITS} to {MAX_CASE_DIGITS} digits, got {len(raw_digits)}."
        )

    digits = raw_digits.lstrip("0")
    if not digits:
        raise InvalidBarcodeError("case number cannot be zero.")

    return f"C{digits}"


def _parse_scanner_input(raw: str) -> str:
    """
    Parse and validate scanner-format input into a normalized case number.

    Scanner format: {[C]01052089} -> C1052089

    The approach:
      1. Require the trailing }
      2. Extract the payload between {[C] and the single trailing }
      3. Validate ASCII digits only, length bounds, and non-zero value
      4. Strip leading zeros and prepend C

    Args:
        raw: A stripped string that begins with SCANNER_PREFIX.

    Returns:
        Normalized case number, e.g. "C1052089".
    """
    if not raw.endswith(SCANNER_SUFFIX):
        raise InvalidBarcodeError(
            f"incomplete scanner input (missing closing '{SCANNER_SUFFIX}')."
        )

    inner = raw[len(SCANNER_PREFIX):-len(SCANNER_SUFFIX)]
    return _validate_and_normalize_digits(inner, is_scanner=True)


def _parse_manual_input(raw: str) -> str:
    """
    Parse and validate manually typed input into a normalized case number.

    Manual format: 1052089 -> C1052089

    Volunteers are instructed to type the case number WITHOUT the C prefix,
    but some may include a single leading C or c anyway. Both are handled here.

    Args:
        raw: A stripped string that does not begin with SCANNER_PREFIX.

    Returns:
        Normalized case number, e.g. "C1052089".
    """
    # Strip at most one leading C or c in case the volunteer typed it.
    number = raw[1:] if raw[0] in ("C", "c") else raw
    return _validate_and_normalize_digits(number, is_scanner=False)
