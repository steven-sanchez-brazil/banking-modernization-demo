"""TDD Red: tests written before US4 observability implementation."""
import io
import json

import structlog

from app.middleware.correlation import correlation_id_var
from app.middleware.logging_setup import (
    MaskSensitiveFields,
    add_correlation_id,
    configure,
    get_logger,
)


def _capture_log(message: str, service: str = "test-service", **kw) -> dict:
    """Configure structlog to write to StringIO, emit one log line, return parsed JSON."""
    stream = io.StringIO()
    structlog.configure(
        processors=[
            structlog.stdlib.add_log_level,
            add_correlation_id,
            MaskSensitiveFields(),
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(file=stream),
        cache_logger_on_first_use=False,
    )
    logger = get_logger(service)
    logger.info(message, **kw)
    raw = stream.getvalue().strip()
    return json.loads(raw)


def test_log_entry_contains_correlation_id():
    """correlationId must appear in every log entry even when contextvar is unset."""
    # Explicitly clear the contextvar so nothing is set from prior tests
    token = correlation_id_var.set("")
    try:
        entry = _capture_log("hello")
        assert "correlationId" in entry, (
            "correlationId must always be present; currently omitted when contextvar is empty"
        )
    finally:
        correlation_id_var.reset(token)


def test_log_entry_contains_required_keys():
    """Full log entry must have timestamp, level, event, service, correlationId."""
    token = correlation_id_var.set("test-cid-001")
    try:
        entry = _capture_log("test message")
        assert "timestamp" in entry
        assert "level" in entry
        assert "event" in entry
        assert entry.get("service") == "test-service"
        assert entry.get("correlationId") == "test-cid-001"
    finally:
        correlation_id_var.reset(token)


# ── Masking tests (MaskSensitiveFields processor) ─────────────────────────────

def test_mask_document_number():
    processor = MaskSensitiveFields()
    result = processor(None, "info", {"event": "x", "DocumentNumber": "12345678"})
    assert result["DocumentNumber"] == "***"


def test_mask_product_id():
    processor = MaskSensitiveFields()
    result = processor(None, "info", {"event": "x", "ProductId": "PROD-001"})
    assert result["ProductId"] == "***"


def test_mask_balance():
    processor = MaskSensitiveFields()
    result = processor(None, "info", {"event": "x", "Balance": 1500000})
    assert result["Balance"] == "***"


def test_mask_credit_limit():
    processor = MaskSensitiveFields()
    result = processor(None, "info", {"event": "x", "CreditLimit": 5000000.0})
    assert result["CreditLimit"] == "***"


def test_mask_customer_name():
    processor = MaskSensitiveFields()
    result = processor(None, "info", {"event": "x", "CustomerName": "Juan Pérez"})
    assert result["CustomerName"] == "***"


def test_non_sensitive_fields_not_masked():
    processor = MaskSensitiveFields()
    result = processor(None, "info", {"event": "user_login", "service": "banco-demo", "channel": "MOBILE"})
    assert result["service"] == "banco-demo"
    assert result["channel"] == "MOBILE"


def test_correlation_id_propagated_when_contextvar_set():
    token = correlation_id_var.set("propagated-cid")
    try:
        event_dict: dict = {}
        result = add_correlation_id(None, "info", event_dict)
        assert result.get("correlationId") == "propagated-cid"
    finally:
        correlation_id_var.reset(token)
