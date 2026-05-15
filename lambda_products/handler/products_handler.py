import asyncio
from datetime import datetime, timezone
from typing import Optional

from lambda_products.business.interfaces import IProductRepository
from lambda_products.business.models import (
    CustId,
    HeaderRequest,
    ProductsQueryRequest,
    ProductsQueryResponse,
    StatusCode,
)
from lambda_products.business.products_service import query_products

_VALID_DOCUMENT_TYPES = {"CC", "CE", "NIT", "PAS"}


def _validation_error(message_id: str, description: str) -> dict:
    return {
        "HeaderResponse": {
            "MessageId": message_id,
            "ResponseDate": datetime.now(timezone.utc).isoformat(),
            "Status": {"Code": StatusCode.VALIDATION_ERROR, "Description": description},
        },
        "Summary": None,
        "Products": [],
    }


def _response_to_dict(response: ProductsQueryResponse) -> dict:
    result: dict = {
        "HeaderResponse": {
            "MessageId": response.HeaderResponse.MessageId,
            "ResponseDate": response.HeaderResponse.ResponseDate,
            "Status": {
                "Code": response.HeaderResponse.Status.Code,
                "Description": response.HeaderResponse.Status.Description,
            },
        },
        "Summary": None,
        "Products": [],
    }
    if response.Summary:
        result["Summary"] = {
            "DocumentNumber": response.Summary.DocumentNumber,
            "CustomerName": response.Summary.CustomerName,
            "TotalProducts": response.Summary.TotalProducts,
            "Segment": response.Summary.Segment,
            "ByType": response.Summary.ByType,
        }
    if response.Products:
        result["Products"] = [
            {k: v for k, v in p.__dict__.items() if v is not None}
            for p in response.Products
        ]
    return result


def handle(event: dict, repo: Optional[IProductRepository] = None) -> dict:
    header_raw = event.get("HeaderRequest", {})
    cust_id_raw = event.get("CustId", {})

    message_id = header_raw.get("MessageId", "unknown")

    doc_type = cust_id_raw.get("DocumentType")
    doc_number = cust_id_raw.get("DocumentNumber")

    if not doc_type or doc_type not in _VALID_DOCUMENT_TYPES:
        return _validation_error(
            message_id,
            f"DocumentType '{doc_type}' no soportado. Valores válidos: {', '.join(sorted(_VALID_DOCUMENT_TYPES))}",
        )
    if not doc_number:
        return _validation_error(message_id, "DocumentNumber es requerido")

    request = ProductsQueryRequest(
        HeaderRequest=HeaderRequest(
            MessageId=message_id,
            Channel=header_raw.get("Channel", "UNKNOWN"),
            RequestDate=header_raw.get("RequestDate", ""),
            ConsumerApp=header_raw.get("ConsumerApp"),
        ),
        CustId=CustId(DocumentType=doc_type, DocumentNumber=doc_number),
        CustomerType=event.get("CustomerType"),
        ProductTypes=event.get("ProductTypes") or [],
        ProductStatus=event.get("ProductStatus"),
        IncludePendingActivation=event.get("IncludePendingActivation", False),
        IncludeBalances=event.get("IncludeBalances", True),
        Currency=event.get("Currency"),
    )

    if repo is None:
        from lambda_products.service.mock_repository import MockProductRepository
        repo = MockProductRepository()

    response = asyncio.run(query_products(request, repo))
    result = _response_to_dict(response)
    if correlation_id := event.get("correlationId"):
        result["correlationId"] = correlation_id
    return result
