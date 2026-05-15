import logging
from typing import Any

import structlog

from app.middleware.correlation import correlation_id_var

_SENSITIVE_KEYS = frozenset({
    "DocumentNumber", "document_number",
    "CustomerName", "customer_name",
    "AccountNumber", "account_number",
    "ProductId", "product_id",
    "Last4", "last4",
    "LinkedAccount", "linked_account",
    "LinkedCardLast4", "linked_card_last4",
    "StatementDate", "statement_date",
    "NextDueDate", "next_due_date",
    "MaturityDate", "maturity_date",
    "OpenedAt", "opened_at",
    "LastAccrualDate", "last_accrual_date",
    "CreditLimit", "credit_limit",
    "UsedBalance", "used_balance",
    "Balance", "balance",
    "AvailableBalance", "available_balance",
    "OverdraftLimit", "overdraft_limit",
    "OutstandingBalance", "outstanding_balance",
    "DepositAmount", "deposit_amount",
    "MilesBalance", "miles_balance",
    "MilesValueCop", "miles_value_cop",
})


def _mask_event(event: dict[str, Any]) -> dict[str, Any]:
    return {k: "***" if k in _SENSITIVE_KEYS else v for k, v in event.items()}


class MaskSensitiveFields:
    def __call__(self, logger: Any, method: str, event_dict: dict) -> dict:
        return _mask_event(event_dict)


def add_correlation_id(logger: Any, method: str, event_dict: dict) -> dict:
    event_dict["correlationId"] = correlation_id_var.get("")
    return event_dict


def configure(log_level: str = "INFO") -> None:
    shared_processors = [
        structlog.stdlib.add_log_level,
        add_correlation_id,
        MaskSensitiveFields(),
        structlog.processors.TimeStamper(fmt="iso"),
    ]

    structlog.configure(
        processors=shared_processors + [
            structlog.stdlib.PositionalArgumentsFormatter(),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

    logging.basicConfig(
        format="%(message)s",
        level=getattr(logging, log_level.upper(), logging.INFO),
    )


def get_logger(service: str) -> structlog.stdlib.BoundLogger:
    return structlog.get_logger(service=service)
