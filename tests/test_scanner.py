"""
tests/test_scanner.py — Unit tests for food_pantry/scanner.py

Each test is named to describe the exact scenario being checked. This makes
the test output readable as documentation — if a test fails, the name tells
you immediately what broke and under what conditions.

If you add a new input format or change parsing behavior in scanner.py,
add corresponding tests here before merging.
"""

import pytest
from food_pantry.scanner import (
    InvalidBarcodeError,
    MAX_CASE_DIGITS,
    MIN_CASE_DIGITS,
    SCANNER_PREFIX,
    format_invalid_barcode_banner,
    parse_barcode,
)


# ---------------------------------------------------------------------------
# Scanner input — the Tera scanner sends input in the format {[C]01052089}
# ---------------------------------------------------------------------------

class TestScannerInput:
    def test_typical_case_number(self):
        """Standard scanner input with leading zeros strips correctly."""
        assert parse_barcode("{[C]01052089}") == "C1052089"

    def test_multiple_leading_zeros(self):
        """Multiple leading zeros are all stripped."""
        assert parse_barcode("{[C]00012345}") == "C12345"

    def test_single_leading_zero(self):
        """A single leading zero is stripped."""
        assert parse_barcode("{[C]0123456}") == "C123456"

    def test_no_leading_zeros(self):
        """A case number with no leading zeros passes through unchanged."""
        assert parse_barcode("{[C]1052089}") == "C1052089"

    def test_large_case_number(self):
        """A larger case number is handled without truncation."""
        assert parse_barcode("{[C]9999999}") == "C9999999"

    def test_input_with_trailing_newline(self):
        """Input ending with a newline (as read from stdin) is handled."""
        assert parse_barcode("{[C]01052089}\n") == "C1052089"

    def test_input_with_surrounding_whitespace(self):
        """Leading/trailing whitespace is stripped before parsing."""
        assert parse_barcode("  {[C]01052089}  ") == "C1052089"

    def test_four_digit_zero_padded_case_number(self):
        """Real 4-digit zero-padded Oasis case numbers (e.g. C0020) are accepted."""
        assert parse_barcode("{[C]0020}") == "C20"
        assert parse_barcode("{[C]00000020}") == "C20"

    def test_twelve_digit_case_number(self):
        """Upper-bound 12-digit scanner payloads are accepted."""
        assert parse_barcode("{[C]123456789012}") == "C123456789012"


# ---------------------------------------------------------------------------
# Manual entry — volunteer types the case number without the C prefix
# ---------------------------------------------------------------------------

class TestManualInput:
    def test_numeric_only(self):
        """Volunteer types the number without C — C is prepended."""
        assert parse_barcode("1052089") == "C1052089"

    def test_with_uppercase_c_prefix(self):
        """Volunteer typed the C anyway — it is stripped and re-added."""
        assert parse_barcode("C1052089") == "C1052089"

    def test_with_lowercase_c_prefix(self):
        """Lowercase c is also handled defensively."""
        assert parse_barcode("c1052089") == "C1052089"

    def test_with_leading_zeros(self):
        """Leading zeros in manual entry are stripped, same as scanner."""
        assert parse_barcode("0012345") == "C12345"

    def test_with_trailing_newline(self):
        """Input ending with a newline (as read from stdin) is handled."""
        assert parse_barcode("1052089\n") == "C1052089"

    def test_with_surrounding_whitespace(self):
        """Whitespace around a manually typed number is stripped."""
        assert parse_barcode("  1052089  ") == "C1052089"

    def test_four_digit_zero_padded_manual_case_number(self):
        """Real 4-digit zero-padded Oasis case numbers (e.g. C0020 / 0020) are accepted."""
        assert parse_barcode("0020") == "C20"
        assert parse_barcode("C0020") == "C20"
        assert parse_barcode("c0020") == "C20"

    def test_twelve_digit_manual_case_number(self):
        """Upper-bound 12-digit manual case numbers are accepted."""
        assert parse_barcode("123456789012") == "C123456789012"
        assert parse_barcode("C123456789012") == "C123456789012"


# ---------------------------------------------------------------------------
# Exit signal — blank input tells the program to stop
# ---------------------------------------------------------------------------

class TestExitSignal:
    def test_empty_string_returns_none(self):
        """Empty string is the exit signal — returns None."""
        assert parse_barcode("") is None

    def test_newline_only_returns_none(self):
        """A bare newline (volunteer just pressed Enter) returns None."""
        assert parse_barcode("\n") is None

    def test_whitespace_only_returns_none(self):
        """Whitespace-only input (spaces/tabs) returns None."""
        assert parse_barcode("   ") is None
        assert parse_barcode("\t") is None


# ---------------------------------------------------------------------------
# Invalid manual input validation (Issue #34)
# ---------------------------------------------------------------------------

class TestInvalidManualInput:
    @pytest.mark.parametrize("raw", ["1", "20", "123", "C1", "C20", "C123", "c999"])
    def test_too_short_digits_rejected(self, raw):
        """Manual entries shorter than MIN_CASE_DIGITS digits are rejected."""
        with pytest.raises(InvalidBarcodeError, match=f"{MIN_CASE_DIGITS} to {MAX_CASE_DIGITS} digits"):
            parse_barcode(raw)

    @pytest.mark.parametrize("raw", ["1234567890123", "C1234567890123", "c12345678901234"])
    def test_too_long_digits_rejected(self, raw):
        """Manual entries longer than MAX_CASE_DIGITS digits are rejected."""
        with pytest.raises(InvalidBarcodeError, match=f"{MIN_CASE_DIGITS} to {MAX_CASE_DIGITS} digits"):
            parse_barcode(raw)

    @pytest.mark.parametrize(
        "raw",
        [
            "abc",
            "Cabc",
            "C1052O89",
            "105-2089",
            "1052.089",
            "1052,.089",
            "1052 089",
            "C 1052089",
            "-1052089",
            "+1052089",
        ],
    )
    def test_non_numeric_characters_rejected(self, raw):
        """Manual entries containing letters, punctuation, or spaces are rejected."""
        with pytest.raises(InvalidBarcodeError, match="only digits"):
            parse_barcode(raw)

    @pytest.mark.parametrize("raw", ["C", "c"])
    def test_prefix_only_rejected(self, raw):
        """A bare 'C' or 'c' with no digits is rejected."""
        with pytest.raises(InvalidBarcodeError, match="no digits"):
            parse_barcode(raw)

    @pytest.mark.parametrize("raw", ["CC1052089", "cc1052089", "Cc1052089"])
    def test_multiple_leading_c_rejected(self, raw):
        """More than one leading 'C' is treated as malformed and rejected."""
        with pytest.raises(InvalidBarcodeError, match="only digits"):
            parse_barcode(raw)

    @pytest.mark.parametrize("raw", ["0000", "C0000", "0000000", "c00000000"])
    def test_all_zeros_rejected(self, raw):
        """All-zero case numbers are rejected."""
        with pytest.raises(InvalidBarcodeError, match="cannot be zero"):
            parse_barcode(raw)

    @pytest.mark.parametrize("raw", ["\u0661\u0662\u0663\u0664\u0665", "\u00b9\u00b2\u00b3\u00b4\u00b5"])
    def test_non_ascii_digits_rejected(self, raw):
        """Non-ASCII Unicode digits are rejected."""
        with pytest.raises(InvalidBarcodeError, match="only digits"):
            parse_barcode(raw)

    @pytest.mark.parametrize("raw", ["{[c]01052089}", "[C]01052089}", "1052089}", "{01052089}"])
    def test_malformed_scanner_wrappers_rejected(self, raw):
        """Partial or malformed scanner wrappers are rejected."""
        with pytest.raises(InvalidBarcodeError):
            parse_barcode(raw)


# ---------------------------------------------------------------------------
# Invalid scanner input validation (Issue #34 & volunteer misread report)
# ---------------------------------------------------------------------------

class TestInvalidScannerInput:
    @pytest.mark.parametrize(
        "raw",
        [
            "{[C]0105,.2089}",
            "{[C]0105;;2089}",
            "{[C]0105--2089}",
            "{[C]0105/!2089}",
            "{[C]0105A089}",
            "{[C]0105 2089}",
        ],
    )
    def test_embedded_punctuation_or_non_digits_rejected(self, raw):
        """Scanner misreads with punctuation, letters, or spaces after {[C] are rejected."""
        with pytest.raises(InvalidBarcodeError, match="only digits"):
            parse_barcode(raw)

    @pytest.mark.parametrize("raw", ["{[C]01052089", "{[C]"])
    def test_missing_closing_brace_rejected(self, raw):
        """Truncated scanner input without closing '}' is rejected."""
        with pytest.raises(InvalidBarcodeError, match="missing closing"):
            parse_barcode(raw)

    def test_extra_closing_brace_rejected(self):
        """Scanner input with an extra trailing '}' is rejected."""
        with pytest.raises(InvalidBarcodeError, match="only digits"):
            parse_barcode("{[C]01052089}}")

    def test_empty_scanner_payload_rejected(self):
        """An empty scanner wrapper {[C]} is rejected."""
        with pytest.raises(InvalidBarcodeError, match="no case number digits"):
            parse_barcode("{[C]}")

    def test_concatenated_double_scan_rejected(self):
        """Two scanner reads concatenated on a single line are rejected."""
        with pytest.raises(InvalidBarcodeError, match="only digits"):
            parse_barcode("{[C]01052089}{[C]01052090}")

    @pytest.mark.parametrize("raw", ["{[C]1}", "{[C]20}", "{[C]123}"])
    def test_too_short_scanner_payload_rejected(self, raw):
        """Scanner payloads shorter than MIN_CASE_DIGITS digits are rejected."""
        with pytest.raises(InvalidBarcodeError, match=f"{MIN_CASE_DIGITS} to {MAX_CASE_DIGITS} digits"):
            parse_barcode(raw)

    def test_too_long_scanner_payload_rejected(self):
        """Scanner payloads longer than MAX_CASE_DIGITS digits are rejected."""
        with pytest.raises(InvalidBarcodeError, match=f"{MIN_CASE_DIGITS} to {MAX_CASE_DIGITS} digits"):
            parse_barcode("{[C]1234567890123}")

    @pytest.mark.parametrize("raw", ["{[C]0000}", "{[C]00000000}"])
    def test_all_zeros_scanner_payload_rejected(self, raw):
        """All-zero scanner payloads are rejected."""
        with pytest.raises(InvalidBarcodeError, match="cannot be zero"):
            parse_barcode(raw)


# ---------------------------------------------------------------------------
# Error type and user-facing invalid-barcode banner
# ---------------------------------------------------------------------------

class TestInvalidBarcodeBanner:
    def test_invalid_barcode_error_is_value_error(self):
        """InvalidBarcodeError subclasses ValueError for standard exception handling."""
        assert issubclass(InvalidBarcodeError, ValueError)

    def test_banner_includes_reason_and_retry_guidance(self):
        """Banner clearly states the reason and that the entry was not saved."""
        lines = format_invalid_barcode_banner("expected 4 to 12 digits, got 3.")
        combined = "\n".join(lines)
        assert "Invalid barcode or case number" in combined
        assert "expected 4 to 12 digits, got 3." in combined
        assert "Entry was not saved" in combined

    def test_banner_uses_yellow_ansi_styling(self):
        """Banner uses bold yellow ANSI escape codes, distinct from red/green banners."""
        lines = format_invalid_barcode_banner("case number cannot be zero.")
        colored = [line for line in lines if "Invalid barcode" in line]
        assert len(colored) == 1
        assert "\033[1;33m" in colored[0]
        assert "\033[0m" in colored[0]
