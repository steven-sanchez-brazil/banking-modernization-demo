"""Parity test: SOAP and REST endpoints must return the same portfolio for the same input."""
from pathlib import Path

import pytest
import xmltodict
from httpx import AsyncClient

FIXTURE_DIR = Path(__file__).parent.parent / "fixtures" / "soap"
SAMPLE_ENVELOPE = (FIXTURE_DIR / "sample_envelope.xml").read_bytes()

_TOKEN = "demo-token-local"
_AUTH = {"Authorization": f"Bearer {_TOKEN}"}

_REST_BODY = {
    "HeaderRequest": {
        "MessageId": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
        "Channel": "LEGACY_CHANNEL",
        "RequestDate": "2026-05-15T10:00:00Z",
    },
    "CustId": {
        "DocumentType": "CC",
        "DocumentNumber": "12345678",
    },
    "IncludeBalances": True,
    "IncludePendingActivation": False,
}


def _parse_soap_products(xml_text: str) -> list[dict]:
    parsed = xmltodict.parse(xml_text, force_list=("sch:Products",))
    envelope = parsed.get("soapenv:Envelope", parsed.get("Envelope", {}))
    body = envelope.get("soapenv:Body", envelope.get("Body", {}))
    rs = None
    for key, val in body.items():
        if "getCustomerProductsInquiryRs" in key:
            rs = val
            break
    if rs is None:
        return []
    products = rs.get("sch:Products", rs.get("Products", []))
    if isinstance(products, dict):
        products = [products]
    return products or []


def _parse_soap_total(xml_text: str) -> int:
    parsed = xmltodict.parse(xml_text)
    envelope = parsed.get("soapenv:Envelope", parsed.get("Envelope", {}))
    body = envelope.get("soapenv:Body", envelope.get("Body", {}))
    rs = None
    for key, val in body.items():
        if "getCustomerProductsInquiryRs" in key:
            rs = val
            break
    if rs is None:
        return 0
    summary = rs.get("sch:Summary", rs.get("Summary", {}))
    total = summary.get("sch:TotalProducts", summary.get("TotalProducts", 0))
    return int(total)


@pytest.mark.asyncio
async def test_soap_rest_total_products_equal(test_client: AsyncClient):
    soap_resp = await test_client.post(
        "/soap/legacy",
        content=SAMPLE_ENVELOPE,
        headers={**_AUTH, "Content-Type": "text/xml"},
    )
    rest_resp = await test_client.post(
        "/api/v1/customers/products/inquiry",
        json=_REST_BODY,
        headers=_AUTH,
    )

    assert soap_resp.status_code == 200
    assert rest_resp.status_code == 200

    soap_total = _parse_soap_total(soap_resp.text)
    rest_total = rest_resp.json()["Summary"]["TotalProducts"]

    assert soap_total == rest_total, (
        f"TotalProducts mismatch: SOAP={soap_total}, REST={rest_total}"
    )


@pytest.mark.asyncio
async def test_soap_rest_same_product_ids(test_client: AsyncClient):
    soap_resp = await test_client.post(
        "/soap/legacy",
        content=SAMPLE_ENVELOPE,
        headers={**_AUTH, "Content-Type": "text/xml"},
    )
    rest_resp = await test_client.post(
        "/api/v1/customers/products/inquiry",
        json=_REST_BODY,
        headers=_AUTH,
    )

    soap_products = _parse_soap_products(soap_resp.text)
    rest_products = rest_resp.json().get("Products", [])

    soap_ids = sorted(p.get("sch:ProductId", p.get("ProductId", "")) for p in soap_products)
    rest_ids = sorted(p.get("ProductId", "") for p in rest_products)

    assert soap_ids == rest_ids, (
        f"ProductId sets differ:\n  SOAP: {soap_ids}\n  REST: {rest_ids}"
    )


@pytest.mark.asyncio
async def test_soap_no_duplicate_product_ids(test_client: AsyncClient):
    soap_resp = await test_client.post(
        "/soap/legacy",
        content=SAMPLE_ENVELOPE,
        headers={**_AUTH, "Content-Type": "text/xml"},
    )
    soap_products = _parse_soap_products(soap_resp.text)
    ids = [p.get("sch:ProductId", p.get("ProductId", "")) for p in soap_products]
    assert len(ids) == len(set(ids)), f"Duplicate ProductId in SOAP response: {ids}"


@pytest.mark.asyncio
async def test_rest_no_duplicate_product_ids(test_client: AsyncClient):
    rest_resp = await test_client.post(
        "/api/v1/customers/products/inquiry",
        json=_REST_BODY,
        headers=_AUTH,
    )
    rest_products = rest_resp.json().get("Products", [])
    ids = [p.get("ProductId", "") for p in rest_products]
    assert len(ids) == len(set(ids)), f"Duplicate ProductId in REST response: {ids}"
