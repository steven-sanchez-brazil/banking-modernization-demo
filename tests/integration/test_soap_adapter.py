"""TDD Red: integration tests for POST /soap/legacy — written before implementation."""
from pathlib import Path

import pytest
from httpx import AsyncClient
from lxml import etree

FIXTURE_DIR = Path(__file__).parent.parent / "fixtures" / "soap"
SAMPLE_ENVELOPE = (FIXTURE_DIR / "sample_envelope.xml").read_bytes()

_DEMO_TOKEN = "demo-token-local"
_SOAP_URL = "/soap/legacy"

_NS = {
    "env": "http://schemas.xmlsoap.org/soap/envelope/",
    "sch": "http://demo.bank/services/customers/customerproductsinquiry/v1/schemas",
    "comm": "http://demo.bank/common/v1/schemas",
}


def _parse_rs(xml_text: str):
    root = etree.fromstring(xml_text.encode())
    matches = root.xpath("//sch:getCustomerProductsInquiryRs", namespaces=_NS)
    return matches[0] if matches else None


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
    rs = _parse_rs(response.text)
    assert rs is not None, "Response element not found in SOAP body"
    message_id = rs.xpath("string(sch:HeaderResponse/comm:MessageId)", namespaces=_NS)
    assert message_id == "f47ac10b-58cc-4372-a567-0e02b2c3d479"


@pytest.mark.asyncio
async def test_soap_endpoint_returns_success_status(test_client: AsyncClient, auth_headers):
    response = await test_client.post(
        _SOAP_URL,
        content=SAMPLE_ENVELOPE,
        headers={**auth_headers, "Content-Type": "text/xml"},
    )
    rs = _parse_rs(response.text)
    assert rs is not None
    code = rs.xpath("string(sch:HeaderResponse/comm:Status/comm:Code)", namespaces=_NS)
    assert code == "OK"


@pytest.mark.asyncio
async def test_soap_endpoint_returns_products_for_cc_12345678(test_client: AsyncClient, auth_headers):
    response = await test_client.post(
        _SOAP_URL,
        content=SAMPLE_ENVELOPE,
        headers={**auth_headers, "Content-Type": "text/xml"},
    )
    rs = _parse_rs(response.text)
    assert rs is not None
    products = rs.xpath("sch:Products", namespaces=_NS)
    assert len(products) >= 1


@pytest.mark.asyncio
async def test_soap_endpoint_unauthorized_without_token(test_client: AsyncClient):
    response = await test_client.post(
        _SOAP_URL,
        content=SAMPLE_ENVELOPE,
        headers={"Content-Type": "text/xml"},
    )
    assert response.status_code == 401
