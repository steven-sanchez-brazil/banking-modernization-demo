"""TDD Red: integration tests for POST /soap/legacy — written before implementation."""
from pathlib import Path

import pytest
import xmltodict
from httpx import AsyncClient

FIXTURE_DIR = Path(__file__).parent.parent / "fixtures" / "soap"
SAMPLE_ENVELOPE = (FIXTURE_DIR / "sample_envelope.xml").read_bytes()

_DEMO_TOKEN = "demo-token-local"
_SOAP_URL = "/soap/legacy"


@pytest.fixture
def auth_headers():
    return {"Authorization": f"Bearer {_DEMO_TOKEN}"}


@pytest.mark.asyncio
async def test_soap_endpoint_returns_text_xml(test_client: AsyncClient, auth_headers):
    response = await test_client.post(
        _SOAP_URL,
        content=SAMPLE_ENVELOPE,
        headers={**auth_headers, "Content-Type": "text/xml"},
    )
    assert "text/xml" in response.headers.get("content-type", "")


@pytest.mark.asyncio
async def test_soap_endpoint_echoes_message_id(test_client: AsyncClient, auth_headers):
    response = await test_client.post(
        _SOAP_URL,
        content=SAMPLE_ENVELOPE,
        headers={**auth_headers, "Content-Type": "text/xml"},
    )
    parsed = xmltodict.parse(response.text)
    envelope = parsed.get("soapenv:Envelope", parsed.get("Envelope", {}))
    body = envelope.get("soapenv:Body", envelope.get("Body", {}))
    rs = None
    for key, val in body.items():
        if "getCustomerProductsInquiryRs" in key:
            rs = val
            break
    assert rs is not None, "Response element not found in SOAP body"
    header = rs.get("sch:HeaderResponse", rs.get("comm:HeaderResponse", rs.get("HeaderResponse", {})))
    message_id = header.get("comm:MessageId", header.get("MessageId"))
    assert message_id == "f47ac10b-58cc-4372-a567-0e02b2c3d479"


@pytest.mark.asyncio
async def test_soap_endpoint_returns_success_status(test_client: AsyncClient, auth_headers):
    response = await test_client.post(
        _SOAP_URL,
        content=SAMPLE_ENVELOPE,
        headers={**auth_headers, "Content-Type": "text/xml"},
    )
    parsed = xmltodict.parse(response.text)
    envelope = parsed.get("soapenv:Envelope", parsed.get("Envelope", {}))
    body = envelope.get("soapenv:Body", envelope.get("Body", {}))
    rs = None
    for key, val in body.items():
        if "getCustomerProductsInquiryRs" in key:
            rs = val
            break
    assert rs is not None
    header = rs.get("sch:HeaderResponse", rs.get("comm:HeaderResponse", rs.get("HeaderResponse", {})))
    status = header.get("comm:Status", header.get("Status", {}))
    code = status.get("comm:Code", status.get("Code"))
    assert code == "SUCCESS"


@pytest.mark.asyncio
async def test_soap_endpoint_returns_products_for_cc_12345678(test_client: AsyncClient, auth_headers):
    response = await test_client.post(
        _SOAP_URL,
        content=SAMPLE_ENVELOPE,
        headers={**auth_headers, "Content-Type": "text/xml"},
    )
    parsed = xmltodict.parse(response.text, force_list=("sch:Products",))
    envelope = parsed.get("soapenv:Envelope", parsed.get("Envelope", {}))
    body = envelope.get("soapenv:Body", envelope.get("Body", {}))
    rs = None
    for key, val in body.items():
        if "getCustomerProductsInquiryRs" in key:
            rs = val
            break
    assert rs is not None
    products = rs.get("sch:Products", rs.get("Products", []))
    if isinstance(products, dict):
        products = [products]
    assert len(products) >= 1


@pytest.mark.asyncio
async def test_soap_endpoint_unauthorized_without_token(test_client: AsyncClient):
    response = await test_client.post(
        _SOAP_URL,
        content=SAMPLE_ENVELOPE,
        headers={"Content-Type": "text/xml"},
    )
    assert response.status_code == 401
