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
        "Segment": "PREMIUM",
        "ByType": "CREDIT_CARD:1,SAVINGS_ACCOUNT:1",
    },
    "Products": [
        {
            "ProductType": "CREDIT_CARD",
            "ProductId": "CC-001",
            "Status": "ACTIVE",
            "SourceSystem": "CORE_BANK",
            "CreditLimit": 10000000.0,
        },
        {
            "ProductType": "SAVINGS_ACCOUNT",
            "ProductId": "SA-001",
            "Status": "ACTIVE",
            "SourceSystem": "CORE_BANK",
            "Balance": 5000000.5,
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


# ── Namespace / wire format ────────────────────────────────────────────────────

def test_response_xml_uses_soap_env_prefix():
    xml_out = build_soap_response({"HeaderResponse": {}}, {})
    assert "SOAP-ENV:Envelope" in xml_out


def test_response_xml_uses_ns3_for_schema_elements():
    result = build_soap_response_dict(_SAMPLE_LAMBDA2_RESPONSE, "cid")
    xml_out = build_soap_response(result, {})
    assert "ns3:getCustomerProductsInquiryRs" in xml_out
    assert "ns3:HeaderResponse" in xml_out


def test_response_xml_uses_ns2_for_common_elements():
    result = build_soap_response_dict(_SAMPLE_LAMBDA2_RESPONSE, "cid")
    xml_out = build_soap_response(result, {})
    assert "ns2:MessageId" in xml_out
    assert "ns2:Status" in xml_out


def test_response_xml_ns2_declared_on_inner_element():
    result = build_soap_response_dict(_SAMPLE_LAMBDA2_RESPONSE, "cid")
    xml_out = build_soap_response(result, {})
    assert 'xmlns:ns2="http://demo.bank/common/v1/schemas"' in xml_out
    assert 'xmlns:ns3="http://demo.bank/services/customers/customerproductsinquiry/v1/schemas"' in xml_out


# ── Status mapping ─────────────────────────────────────────────────────────────

def test_success_status_maps_to_ok():
    result = build_soap_response_dict(_SAMPLE_LAMBDA2_RESPONSE, "cid")
    assert result["HeaderResponse"]["Status"]["Code"] == "OK"


def test_success_status_description_includes_count_and_doc():
    result = build_soap_response_dict(_SAMPLE_LAMBDA2_RESPONSE, "cid")
    desc = result["HeaderResponse"]["Status"]["Description"]
    assert "2" in desc
    assert "12345678" in desc


def test_error_status_passes_through():
    error_response = {
        **_SAMPLE_LAMBDA2_RESPONSE,
        "HeaderResponse": {
            **_SAMPLE_LAMBDA2_RESPONSE["HeaderResponse"],
            "Status": {"Code": "NOT_FOUND", "Description": "Cliente no encontrado"},
        },
    }
    result = build_soap_response_dict(error_response, "cid")
    assert result["HeaderResponse"]["Status"]["Code"] == "NOT_FOUND"


# ── ProductType pass-through (legacy SOAP types preserved) ────────────────────

def test_product_types_passed_through_unchanged():
    result = build_soap_response_dict(_SAMPLE_LAMBDA2_RESPONSE, "cid")
    product_types = [p["ProductType"] for p in result["Products"]]
    assert "CREDIT_CARD" in product_types
    assert "SAVINGS_ACCOUNT" in product_types
    assert "DEBIT_CARD" in product_types
    assert "CHECKING_ACCOUNT" in product_types
    assert "LOYALTY_PROGRAM" in product_types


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


# ── Monetary formatting ────────────────────────────────────────────────────────

def test_monetary_fields_formatted_two_decimals():
    result = build_soap_response_dict(_SAMPLE_LAMBDA2_RESPONSE, "cid")
    xml_out = build_soap_response(result, {})
    assert "10000000.00" in xml_out
    assert "5000000.50" in xml_out


def test_non_monetary_fields_not_formatted():
    result = build_soap_response_dict(_SAMPLE_LAMBDA2_RESPONSE, "cid")
    xml_out = build_soap_response(result, {})
    assert "ACTIVE" in xml_out


# ── Summary element order ──────────────────────────────────────────────────────

def test_summary_segment_appears_before_total_products():
    result = build_soap_response_dict(_SAMPLE_LAMBDA2_RESPONSE, "cid")
    xml_out = build_soap_response(result, {})
    seg_pos = xml_out.index("Segment")
    total_pos = xml_out.index("TotalProducts")
    assert seg_pos < total_pos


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
