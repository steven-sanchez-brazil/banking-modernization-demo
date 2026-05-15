"""TDD Red: tests written before xml_validator.py implementation."""
from pathlib import Path

import pytest

from lambda_soap_adapter.service.xml_validator import validate_soap_request

FIXTURE_DIR = Path(__file__).parent.parent.parent / "fixtures" / "soap"

VALID_ENVELOPE = (FIXTURE_DIR / "sample_envelope.xml").read_bytes()

MISSING_CUST_ID = b"""<?xml version="1.0" encoding="UTF-8"?>
<soapenv:Envelope
  xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/"
  xmlns:sch="http://demo.bank/services/customers/customerproductsinquiry/v1/schemas"
  xmlns:comm="http://demo.bank/common/v1/schemas">
  <soapenv:Header/>
  <soapenv:Body>
    <sch:getCustomerProductsInquiryRq>
      <comm:HeaderRequest>
        <comm:MessageId>test-id</comm:MessageId>
        <comm:Channel>LEGACY</comm:Channel>
        <comm:RequestDate>2026-05-15T10:00:00Z</comm:RequestDate>
      </comm:HeaderRequest>
    </sch:getCustomerProductsInquiryRq>
  </soapenv:Body>
</soapenv:Envelope>"""

MALFORMED_XML = b"<not valid xml"


def test_valid_xml_passes_validation():
    ok, error = validate_soap_request(VALID_ENVELOPE)
    assert ok is True
    assert error == ""


def test_missing_cust_id_fails_validation():
    ok, error = validate_soap_request(MISSING_CUST_ID)
    assert ok is False
    assert error != ""


def test_malformed_xml_fails_validation():
    ok, error = validate_soap_request(MALFORMED_XML)
    assert ok is False
    assert error != ""


def test_validator_never_raises_exception():
    ok, error = validate_soap_request(b"")
    assert isinstance(ok, bool)
    assert isinstance(error, str)
