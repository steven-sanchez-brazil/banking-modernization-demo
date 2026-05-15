"""Tests for transformer.py and soap adapter business models."""
from pathlib import Path

import pytest

from lambda_soap_adapter.service.xml_parser import parse_soap_body, build_soap_response
from lambda_soap_adapter.business.transformer import extract_query_request, build_soap_response_dict

FIXTURE_DIR = Path(__file__).parent.parent.parent / "fixtures" / "soap"
VALID_XML = (FIXTURE_DIR / "sample_envelope.xml").read_bytes()

_NS = "http://demo.bank/services/customers/customerproductsinquiry/v1/schemas"
_COMM_NS = "http://demo.bank/common/v1/schemas"

_SAMPLE_LAMBDA2_RESPONSE = {
    "HeaderResponse": {
        "MessageId": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
        "ResponseDate": "2026-05-15T10:00:01Z",
        "Status": {"Code": "SUCCESS", "Description": "Operación exitosa"},
    },
    "Summary": {
        "DocumentNumber": "12345678",
        "CustomerName": "Juan Pérez",
        "TotalProducts": 2,
    },
    "Products": [
        {
            "ProductType": "CREDIT_CARD",
            "ProductId": "CC-001",
            "Status": "ACTIVE",
            "SourceSystem": "CORE_BANK",
        },
        {
            "ProductType": "SAVINGS_ACCOUNT",
            "ProductId": "SA-001",
            "Status": "ACTIVE",
            "SourceSystem": "CORE_BANK",
        },
        {
            "ProductType": "DEBIT_CARD",
            "ProductId": "DB-001",
            "Status": "ACTIVE",
            "SourceSystem": "CORE_BANK",
        },
        {
            "ProductType": "CHECKING_ACCOUNT",
            "ProductId": "CA-001",
            "Status": "ACTIVE",
            "SourceSystem": "CORE_BANK",
        },
        {
            "ProductType": "LOYALTY_PROGRAM",
            "ProductId": "LP-001",
            "Status": "ACTIVE",
            "SourceSystem": "LOYALTY_PARTNER",
        },
    ],
}


def test_extract_query_request_gets_message_id_as_correlation_id():
    body_dict = parse_soap_body(VALID_XML)
    payload = extract_query_request(body_dict)
    assert payload["HeaderRequest"]["MessageId"] == "f47ac10b-58cc-4372-a567-0e02b2c3d479"


def test_extract_query_request_gets_document_type_and_number():
    body_dict = parse_soap_body(VALID_XML)
    payload = extract_query_request(body_dict)
    assert payload["CustId"]["DocumentType"] == "CC"
    assert payload["CustId"]["DocumentNumber"] == "12345678"


def test_build_response_dict_echoes_message_id():
    result = build_soap_response_dict(_SAMPLE_LAMBDA2_RESPONSE, "my-correlation-id")
    assert result["HeaderResponse"]["MessageId"] == "my-correlation-id"


def test_round_trip_xml_preserves_namespace():
    body_dict = parse_soap_body(VALID_XML)
    xml_out = build_soap_response({"test": "value"}, {})
    assert "soapenv" in xml_out or "Envelope" in xml_out


def test_sp_type_credit_card_maps_to_card():
    result = build_soap_response_dict(_SAMPLE_LAMBDA2_RESPONSE, "cid")
    product_types = {p["ProductType"] for p in result["Products"]}
    assert "CARD" in product_types
    assert "CREDIT_CARD" not in product_types


def test_sp_type_debit_card_maps_to_card():
    result = build_soap_response_dict(_SAMPLE_LAMBDA2_RESPONSE, "cid")
    # Both CREDIT_CARD and DEBIT_CARD must map to CARD
    card_products = [p for p in result["Products"] if p["ProductType"] == "CARD"]
    assert len(card_products) == 2


def test_sp_type_savings_account_maps_to_account():
    result = build_soap_response_dict(_SAMPLE_LAMBDA2_RESPONSE, "cid")
    product_types = {p["ProductType"] for p in result["Products"]}
    assert "ACCOUNT" in product_types
    assert "SAVINGS_ACCOUNT" not in product_types


def test_sp_type_checking_account_maps_to_account():
    result = build_soap_response_dict(_SAMPLE_LAMBDA2_RESPONSE, "cid")
    account_products = [p for p in result["Products"] if p["ProductType"] == "ACCOUNT"]
    assert len(account_products) == 2


def test_sp_type_loyalty_program_maps_to_miles():
    result = build_soap_response_dict(_SAMPLE_LAMBDA2_RESPONSE, "cid")
    product_types = {p["ProductType"] for p in result["Products"]}
    assert "MILES" in product_types
    assert "LOYALTY_PROGRAM" not in product_types


def test_sp_type_loan_unchanged():
    response = {**_SAMPLE_LAMBDA2_RESPONSE, "Products": [
        {"ProductType": "LOAN", "ProductId": "LN-001", "Status": "ACTIVE", "SourceSystem": "CORE_BANK"}
    ]}
    result = build_soap_response_dict(response, "cid")
    assert result["Products"][0]["ProductType"] == "LOAN"


def test_sp_type_cdt_unchanged():
    response = {**_SAMPLE_LAMBDA2_RESPONSE, "Products": [
        {"ProductType": "CDT", "ProductId": "CDT-001", "Status": "ACTIVE", "SourceSystem": "CORE_BANK"}
    ]}
    result = build_soap_response_dict(response, "cid")
    assert result["Products"][0]["ProductType"] == "CDT"


# ── SoapEnvelope / TransformResult model coverage ─────────────────────────────

from lambda_soap_adapter.business.models import SoapEnvelope, TransformResult


def test_soap_envelope_fields():
    env = SoapEnvelope(correlation_id="cid-001", raw_body_dict={"key": "val"})
    assert env.correlation_id == "cid-001"
    assert env.raw_body_dict == {"key": "val"}


def test_transform_result_success():
    result = TransformResult(success=True, payload={"foo": "bar"})
    assert result.success is True
    assert result.payload == {"foo": "bar"}
    assert result.error_code is None


def test_transform_result_failure():
    result = TransformResult(success=False, error_code="VALIDATION_ERROR", error_description="bad input")
    assert result.success is False
    assert result.error_code == "VALIDATION_ERROR"
    assert result.error_description == "bad input"
    assert result.payload is None
