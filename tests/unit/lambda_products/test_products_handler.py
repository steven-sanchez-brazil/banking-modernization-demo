"""TDD Red: tests written before products_handler.py implementation."""
import json
from pathlib import Path
from unittest.mock import patch, AsyncMock

import pytest

from lambda_products.handler.products_handler import handle


FIXTURE_DIR = Path(__file__).parent.parent.parent / "fixtures" / "products"


def _load_fixture(filename: str) -> dict:
    return json.loads((FIXTURE_DIR / filename).read_text())


VALID_REQUEST = {
    "HeaderRequest": {
        "MessageId": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
        "Channel": "MOBILE",
        "RequestDate": "2026-05-15T10:00:00Z",
    },
    "CustId": {
        "DocumentType": "CC",
        "DocumentNumber": "12345678",
    },
    "IncludeBalances": True,
    "IncludePendingActivation": False,
}


def test_handle_returns_success_for_known_customer():
    result = handle(VALID_REQUEST)
    assert result["HeaderResponse"]["Status"]["Code"] == "SUCCESS"
    assert len(result["Products"]) > 0
    assert result["Summary"]["TotalProducts"] == 4


def test_handle_returns_not_found_for_unknown_customer():
    request = {**VALID_REQUEST, "CustId": {"DocumentType": "CC", "DocumentNumber": "00000000"}}
    result = handle(request)
    assert result["HeaderResponse"]["Status"]["Code"] == "NOT_FOUND"


def test_handle_returns_validation_error_for_invalid_document_type():
    request = {**VALID_REQUEST, "CustId": {"DocumentType": "XX", "DocumentNumber": "12345678"}}
    result = handle(request)
    assert result["HeaderResponse"]["Status"]["Code"] == "VALIDATION_ERROR"


def test_handle_returns_validation_error_for_missing_document_number():
    request = {**VALID_REQUEST, "CustId": {"DocumentType": "CC"}}
    result = handle(request)
    assert result["HeaderResponse"]["Status"]["Code"] == "VALIDATION_ERROR"
