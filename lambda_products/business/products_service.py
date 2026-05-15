import asyncio
import dataclasses
from contextlib import nullcontext
from datetime import datetime, timezone

from lambda_products.business.interfaces import (
    CustomerNotFoundError,
    IProductRepository,
    ProductRepositoryError,
)
from lambda_products.business.models import (
    HeaderResponse,
    Product,
    ProductsQueryRequest,
    ProductsQueryResponse,
    Status,
    StatusCode,
    Summary,
)

_DEFAULT_GLOBAL_TIMEOUT_S = 1.5

_MONETARY_FIELDS = (
    "CreditLimit", "UsedBalance", "Balance", "AvailableBalance",
    "OverdraftLimit", "OutstandingBalance", "DepositAmount", "MilesValueCop",
)


def _map_product(raw: dict) -> Product:
    return Product(
        ProductType=raw["product_type"],
        ProductId=raw["product_id"],
        Status=raw["status"],
        SourceSystem=raw["source_system"],
        Currency=raw.get("currency"),
        Brand=raw.get("brand"),
        Last4=raw.get("last4"),
        CreditLimit=raw.get("credit_limit"),
        UsedBalance=raw.get("used_balance"),
        StatementDate=raw.get("statement_date"),
        LinkedAccount=raw.get("linked_account"),
        AccountNumber=raw.get("account_number"),
        Balance=raw.get("balance"),
        AvailableBalance=raw.get("available_balance"),
        OverdraftLimit=raw.get("overdraft_limit"),
        OriginalAmount=raw.get("original_amount"),
        OutstandingBalance=raw.get("outstanding_balance"),
        InstallmentsTotal=raw.get("installments_total"),
        InstallmentsPaid=raw.get("installments_paid"),
        NextDueDate=raw.get("next_due_date"),
        DepositAmount=raw.get("deposit_amount"),
        AnnualRate=raw.get("annual_rate"),
        OpenedAt=raw.get("opened_at"),
        MaturityDate=raw.get("maturity_date"),
        ProgramName=raw.get("program_name"),
        MilesBalance=raw.get("miles_balance"),
        MilesValueCop=raw.get("miles_value_cop"),
        LinkedCardLast4=raw.get("linked_card_last4"),
        LastAccrualDate=raw.get("last_accrual_date"),
    )


def _error_response(message_id: str, code: StatusCode, description: str) -> ProductsQueryResponse:
    return ProductsQueryResponse(
        HeaderResponse=HeaderResponse(
            MessageId=message_id,
            ResponseDate=datetime.now(timezone.utc).isoformat(),
            Status=Status(Code=code, Description=description),
        ),
    )


def _otel_span(correlation_id: str):
    try:
        from opentelemetry import trace
        tracer = trace.get_tracer(__name__)
        ctx = tracer.start_as_current_span("query_products")
        # Set attribute after entering — done inside the with block
        return ctx, True
    except Exception:
        return nullcontext(), False


async def query_products(
    request: ProductsQueryRequest,
    repo: IProductRepository,
    global_timeout_s: float = _DEFAULT_GLOBAL_TIMEOUT_S,
) -> ProductsQueryResponse:
    message_id = request.HeaderRequest.MessageId
    doc_number = request.CustId.DocumentNumber
    product_types = request.ProductTypes or None
    status = request.ProductStatus or "ALL"

    span_ctx, has_otel = _otel_span(message_id)
    with span_ctx as span:
        if has_otel and span is not None:
            try:
                span.set_attribute("correlation.id", message_id)
            except Exception:
                pass

        try:
            raw = await asyncio.wait_for(
                repo.get_customer_products(
                    document_number=doc_number,
                    product_types=product_types,
                    status=status,
                    include_pending=request.IncludePendingActivation,
                    include_balances=request.IncludeBalances,
                    currency=request.Currency,
                ),
                timeout=global_timeout_s,
            )
        except asyncio.TimeoutError:
            return _error_response(message_id, StatusCode.TIMEOUT, "Timeout global excedido")
        except CustomerNotFoundError:
            return _error_response(
                message_id, StatusCode.NOT_FOUND,
                "Cliente no encontrado para el documento proporcionado",
            )
        except ProductRepositoryError as e:
            return _error_response(message_id, StatusCode.SYSTEM_ERROR, f"Error de sistema: {e}")

        summary = Summary(
            DocumentNumber=raw["documentNumber"],
            CustomerName=raw["customerName"],
            TotalProducts=raw["totalProducts"],
            Segment=raw.get("segment"),
            ByType=raw.get("byType"),
        )
        products = [_map_product(p) for p in raw.get("products", [])]

        if not request.IncludeBalances:
            products = [
                dataclasses.replace(p, **{f: None for f in _MONETARY_FIELDS})
                for p in products
            ]

        return ProductsQueryResponse(
            HeaderResponse=HeaderResponse(
                MessageId=message_id,
                ResponseDate=datetime.now(timezone.utc).isoformat(),
                Status=Status(Code=StatusCode.SUCCESS, Description="Operación exitosa"),
            ),
            Summary=summary,
            Products=products,
        )
