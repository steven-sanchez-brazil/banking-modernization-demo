"""TDD Red: tests written before products_service.py implementation."""
import asyncio
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from lambda_products.business.interfaces import CustomerNotFoundError, ProductRepositoryError
from lambda_products.business.models import (
    CustId,
    HeaderRequest,
    ProductsQueryRequest,
    StatusCode,
)
from lambda_products.business.products_service import query_products


FIXTURE_DIR = Path(__file__).parent.parent.parent / "fixtures" / "products"


def _load_fixture(filename: str) -> dict:
    return json.loads((FIXTURE_DIR / filename).read_text())


@pytest.fixture
def mock_repo():
    return AsyncMock()


def _make_request(doc_number="12345678", doc_type="CC", **kwargs) -> ProductsQueryRequest:
    return ProductsQueryRequest(
        HeaderRequest=HeaderRequest(
            MessageId="f47ac10b-58cc-4372-a567-0e02b2c3d479",
            Channel="MOBILE",
            RequestDate="2026-05-15T10:00:00Z",
        ),
        CustId=CustId(DocumentType=doc_type, DocumentNumber=doc_number),
        **kwargs,
    )


@pytest.mark.asyncio
async def test_sp_result_maps_to_products_query_response(mock_repo):
    fixture = _load_fixture("cc_12345678.json")
    mock_repo.get_customer_products.return_value = fixture

    response = await query_products(_make_request(), mock_repo)

    assert response.HeaderResponse.Status.Code == StatusCode.SUCCESS
    assert response.Summary is not None
    assert response.Summary.TotalProducts == 4
    assert response.Summary.DocumentNumber == "12345678"
    assert len(response.Products) == 4
    product_types = {p.ProductType for p in response.Products}
    assert product_types == {"CREDIT_CARD", "SAVINGS_ACCOUNT", "LOAN", "LOYALTY_PROGRAM"}


@pytest.mark.asyncio
async def test_customer_not_found_raises_not_found_status(mock_repo):
    mock_repo.get_customer_products.side_effect = CustomerNotFoundError("P0002")

    response = await query_products(_make_request(doc_number="99999999"), mock_repo)

    assert response.HeaderResponse.Status.Code == StatusCode.NOT_FOUND
    assert response.Summary is None
    assert response.Products == []


@pytest.mark.asyncio
async def test_repository_error_returns_system_error(mock_repo):
    mock_repo.get_customer_products.side_effect = ProductRepositoryError("connection refused")

    response = await query_products(_make_request(), mock_repo)

    assert response.HeaderResponse.Status.Code == StatusCode.SYSTEM_ERROR


@pytest.mark.asyncio
async def test_global_timeout_returns_timeout_status(mock_repo):
    async def slow_call(*args, **kwargs):
        await asyncio.sleep(10)
        return {}

    mock_repo.get_customer_products.side_effect = slow_call

    response = await query_products(_make_request(), mock_repo, global_timeout_s=0.01)

    assert response.HeaderResponse.Status.Code == StatusCode.TIMEOUT


@pytest.mark.asyncio
async def test_filter_product_types_forwarded_to_repo(mock_repo):
    fixture = _load_fixture("cc_12345678.json")
    mock_repo.get_customer_products.return_value = fixture

    request = _make_request(ProductTypes=["CREDIT_CARD", "LOAN"])
    await query_products(request, mock_repo)

    call_kwargs = mock_repo.get_customer_products.call_args
    assert call_kwargs.kwargs.get("product_types") == ["CREDIT_CARD", "LOAN"] or \
        call_kwargs.args[1] == ["CREDIT_CARD", "LOAN"]


@pytest.mark.asyncio
async def test_empty_products_list_maps_correctly(mock_repo):
    fixture = _load_fixture("cc_55555555_empty.json")
    mock_repo.get_customer_products.return_value = fixture

    response = await query_products(_make_request(doc_number="55555555"), mock_repo)

    assert response.HeaderResponse.Status.Code == StatusCode.SUCCESS
    assert response.Summary.TotalProducts == 0
    assert response.Products == []


# ── US3: filtros y enriquecimiento selectivo ──────────────────────────────────

_MONETARY_FIELDS = {
    "CreditLimit", "UsedBalance", "Balance", "AvailableBalance",
    "OverdraftLimit", "OutstandingBalance", "DepositAmount", "MilesValueCop",
}


@pytest.mark.asyncio
async def test_include_balances_false_strips_monetary_fields(mock_repo):
    """Service must zero-out monetary fields when IncludeBalances=False,
    regardless of what the repo returns."""
    fixture = _load_fixture("cc_12345678.json")
    mock_repo.get_customer_products.return_value = fixture  # full data including balances

    request = _make_request(IncludeBalances=False)
    response = await query_products(request, mock_repo)

    assert response.HeaderResponse.Status.Code == StatusCode.SUCCESS
    for product in response.Products:
        for field in _MONETARY_FIELDS:
            assert getattr(product, field) is None, (
                f"{field} should be None when IncludeBalances=False, "
                f"got {getattr(product, field)} on {product.ProductId}"
            )


@pytest.mark.asyncio
async def test_include_balances_true_preserves_monetary_fields(mock_repo):
    fixture = _load_fixture("cc_12345678.json")
    mock_repo.get_customer_products.return_value = fixture

    request = _make_request(IncludeBalances=True)
    response = await query_products(request, mock_repo)

    credit_card = next(p for p in response.Products if p.ProductType == "CREDIT_CARD")
    assert credit_card.CreditLimit is not None
    assert credit_card.UsedBalance is not None


@pytest.mark.asyncio
async def test_product_status_forwarded_to_repo(mock_repo):
    fixture = _load_fixture("cc_12345678.json")
    mock_repo.get_customer_products.return_value = fixture

    request = _make_request(ProductStatus="ACTIVE")
    await query_products(request, mock_repo)

    call_kwargs = mock_repo.get_customer_products.call_args
    status_arg = call_kwargs.kwargs.get("status") or call_kwargs.args[2]
    assert status_arg == "ACTIVE"


@pytest.mark.asyncio
async def test_include_pending_and_status_active_forwarded(mock_repo):
    fixture = _load_fixture("cc_12345678.json")
    mock_repo.get_customer_products.return_value = fixture

    request = _make_request(ProductStatus="ACTIVE", IncludePendingActivation=True)
    await query_products(request, mock_repo)

    call_kwargs = mock_repo.get_customer_products.call_args
    include_pending = call_kwargs.kwargs.get("include_pending")
    assert include_pending is True


@pytest.mark.asyncio
async def test_currency_filter_does_not_exclude_products(mock_repo):
    """Products are not excluded by Currency — the field is preserved as-is."""
    fixture = _load_fixture("cc_12345678.json")
    mock_repo.get_customer_products.return_value = fixture

    request = _make_request(Currency="USD")
    response = await query_products(request, mock_repo)

    assert response.HeaderResponse.Status.Code == StatusCode.SUCCESS
    assert len(response.Products) == 4
    for product in response.Products:
        assert product.Currency == "COP"  # original value preserved, not filtered out
